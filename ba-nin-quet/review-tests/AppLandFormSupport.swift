import AppKit
import CoreGraphics
import Foundation
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

// Đồ dùng chung của các bộ test `AppLandForm*`: kho tạm, cài đặt riêng, kho khóa giả, ảnh giả. Mọi tên, số, ảnh đều hư cấu.
// Chạy trong harness AppModelReview với SMARTDOC_ROOT=.../CodexDeskApp-..., mỗi bộ một tiến trình.

/// Kho khóa trong bộ nhớ thay cho Keychain.
final class LandFormFakeVault: TokenVault, @unchecked Sendable {
    private let lock = NSLock()
    private var value: String?

    func load() -> String? { lock.withLock { value } }
    func save(_ refreshToken: String) throws { lock.withLock { value = refreshToken } }
    func clear() { lock.withLock { value = nil } }
}

/// `UserDefaults` chỉ nằm trong bộ nhớ, cho các cài đặt của khu Đăng ký trong test: không ghi gì vào thư mục Preferences
/// của máy, không để lại miền cài đặt nào sau khi chạy.
final class LandFormMemoryDefaults: UserDefaults, @unchecked Sendable {
    private let lock = NSLock()
    private var values: [String: Any] = [:]

    init() { super.init(suiteName: nil)! }

    override func object(forKey defaultName: String) -> Any? { lock.withLock { values[defaultName] } }
    override func set(_ value: Any?, forKey defaultName: String) { lock.withLock { values[defaultName] = value } }
    override func set(_ value: Bool, forKey defaultName: String) { set(value as Any?, forKey: defaultName) }
    override func removeObject(forKey defaultName: String) { lock.withLock { values[defaultName] = nil } }
    override func string(forKey defaultName: String) -> String? { object(forKey: defaultName) as? String }
    override func data(forKey defaultName: String) -> Data? { object(forKey: defaultName) as? Data }
    override func bool(forKey defaultName: String) -> Bool { object(forKey: defaultName) as? Bool ?? false }
    override func dictionaryRepresentation() -> [String: Any] { lock.withLock { values } }
}

/// Cửa sổ ẩn để dựng giao diện mà không chiếm màn hình: trong suốt, không nhận chuột, không lên trước.
final class LandFormHiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor
enum LandFormBed {
    static var vaults: [ParcelSlipProvider: LandFormFakeVault] = [:]
    private static var started = false

    static let locality = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "01234",
                                       hamlets: ["Đồng Mẫu", "Bãi Mẫu"])
    static let address = "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"

    /// Cài đặt và kho khóa mới tinh cho một ca: không đụng `UserDefaults` chuẩn, không đụng Keychain, không ghi ra đĩa.
    static func freshSettings() {
        let defaults = LandFormMemoryDefaults()
        LandFormMemory.shared = LandFormMemory(defaults: defaults)
        LandFormAISettings.defaults = defaults
        vaults = Dictionary(uniqueKeysWithValues: ParcelSlipProvider.allCases.map { ($0, LandFormFakeVault()) })
        LandFormAIKeys.vault = { provider in vaults[provider]! }
    }

    /// `AppModel.shared` trên kho tạm, nhịp ghi nháp rút ngắn. Khu lúc mở đặt ở miền tham số (chỉ sống trong tiến trình
    /// này), như bộ test của cửa sổ chính: khu đã nhớ của lần chạy khác không quyết định khu ở đây, và không ghi gì lại.
    static func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/Export"
        settings["workMode"] = "scan"
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        freshSettings()
        LandFormDrafts.saveDelay = .milliseconds(120)
        let model = AppModel.shared
        if !started {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            started = true
        }
        return model
    }

    static func wait(_ what: String, seconds: Double = 8, until done: () async -> Bool) async throws {
        let end = Date().addingTimeInterval(seconds)
        while Date() < end {
            if await done() { return }
            try await Task.sleep(for: .milliseconds(15))
        }
        Issue.record("Hết giờ chờ: \(what)")
    }

    /// Lô đơn mới của riêng một ca, đã có trong model và đang chọn. Không gọi `setMode`: đổi khu ở cửa sổ chính còn tự
    /// chọn (hoặc tạo, ở một tác vụ riêng) lô hôm nay của khu đó, làm lựa chọn của ca bị đổi giữa chừng. Khu đi theo lô
    /// đang chọn.
    static func formBatch(_ model: AppModel, name: String) async throws -> Batch {
        let batch = try await model.store.createBatch(name: name, kind: .landForm)
        await model.reload()
        model.selection = .batch(batch.id)
        return batch
    }

    /// Một hồ sơ đơn trong lô, đưa vào model.
    static func addCase(_ model: AppModel, batch: UUID, form: LandFormRecord = LandFormRecord()) async throws -> UUID {
        let (updated, id) = try await model.store.addFormCase(batchID: batch, form: form)
        model.replace(updated)
        return id
    }

    /// Bản của model.
    static func record(_ model: AppModel, _ batch: UUID, _ id: UUID) throws -> CaseRecord {
        try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
    }

    /// Bản trên đĩa của kho.
    static func stored(_ model: AppModel, _ batch: UUID, _ id: UUID) async throws -> CaseRecord {
        try #require(try await model.store.batch(batch).cases.first { $0.id == id })
    }

    /// Chọn hồ sơ như người dùng bấm vào dòng, rồi mở bản nháp như cột nhập sẽ làm.
    static func open(_ model: AppModel, batch: UUID, id: UUID) throws -> LandFormDraft {
        model.selection = .batch(batch)
        model.selectedCase = id
        return LandFormDrafts.shared.draft(batchID: batch, record: try record(model, batch, id))
    }

    /// Đơn mẫu đất ở đã đủ mã.
    static func filledForm() -> LandFormRecord {
        var form = LandForm(template: .residential)
        form.fullName = "Nguyễn Văn Mẫu"
        form.idNumber = "001099000001"
        form.address = address
        form.phone = "0900000000"
        form.parcel = LandParcel(number: "123", sheet: "45", address: address, area: "250,5", landUse: "ONT", term: "Lâu dài",
                                 origin: "Nhận chuyển nhượng")
        form.since = "1993"
        return LandFormRecord(form: form, locality: locality, hamlet: "Đồng Mẫu")
    }

    /// Đơn mẫu nhiều thửa với `count` thửa cùng dòng mẫu.
    static func tableForm(count: Int) -> LandFormRecord {
        var form = LandForm(template: .farmMulti)
        form.fullName = "Trần Thị Mẫu"
        form.idNumber = "001099000002"
        form.address = address
        form.parcels = (0..<count).map {
            LandParcel(number: "\(10 + $0)", sheet: "7", address: address, area: "30\($0),5", landUse: "LUC", term: "50 năm",
                       origin: "Nhà nước giao đất không thu tiền sử dụng đất")
        }
        return LandFormRecord(form: form, locality: locality, hamlet: "Đồng Mẫu")
    }

    // MARK: Ảnh giả

    static func encode(_ image: CGImage, as type: UTType) -> Data {
        let data = NSMutableData()
        let dest = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(dest, image, nil)
        CGImageDestinationFinalize(dest)
        return data as Data
    }

    /// Chữ ký giả: một nét gấp khúc đen trên nền trong suốt.
    static func signature() -> Data {
        let c = CGContext(data: nil, width: 600, height: 240, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.setStrokeColor(CGColor(gray: 0, alpha: 1))
        c.setLineWidth(6)
        c.setLineCap(.round)
        c.setLineJoin(.round)
        c.move(to: CGPoint(x: 30, y: 60))
        c.addCurve(to: CGPoint(x: 300, y: 180), control1: CGPoint(x: 120, y: 260), control2: CGPoint(x: 200, y: -20))
        c.addCurve(to: CGPoint(x: 560, y: 120), control1: CGPoint(x: 380, y: 300), control2: CGPoint(x: 460, y: 20))
        c.strokePath()
        return encode(c.makeImage()!, as: .png)
    }

    private static func write(_ lines: [String], in c: CGContext, x: CGFloat, top: CGFloat, size: CGFloat, step: CGFloat,
                              gray: CGFloat = 0.1) {
        let font = CTFontCreateWithName("Helvetica" as CFString, size, nil)
        for (index, line) in lines.enumerated() {
            c.textPosition = CGPoint(x: x, y: top - CGFloat(index) * step)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: line, attributes: [
                .font: font, .foregroundColor: CGColor(gray: gray, alpha: 1),
            ])), c)
        }
    }

    /// Ảnh chụp giả một mặt thẻ: thẻ sáng có vài dòng chữ, nằm trên nền tối.
    static func cardPhoto(_ caption: String, tint: CGFloat = 0.93) -> Data {
        let c = CGContext(data: nil, width: 1600, height: 1200, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(red: 0.16, green: 0.17, blue: 0.2, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 1600, height: 1200))
        c.setFillColor(CGColor(red: tint, green: 0.95, blue: 0.97, alpha: 1))
        c.fill(CGRect(x: 294, y: 281, width: 1012, height: 638))
        write([caption, "CAN CUOC MAU", "Du lieu hu cau"], in: c, x: 340, top: 820, size: 40, step: 90)
        return encode(c.makeImage()!, as: .jpeg)
    }

    /// Ảnh giả một phiếu kê thửa: tờ giấy có kẻ bảng và vài dòng số, chỉ để có ảnh hiện trong sheet và gửi cho bộ đọc giả.
    static func slipPhoto() -> Data {
        let c = CGContext(data: nil, width: 1000, height: 1300, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(red: 0.97, green: 0.96, blue: 0.92, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 1000, height: 1300))
        c.setStrokeColor(CGColor(gray: 0.35, alpha: 1))
        c.setLineWidth(2)
        for row in 0...8 {
            let y = 1050 - CGFloat(row) * 90
            c.move(to: CGPoint(x: 60, y: y)); c.addLine(to: CGPoint(x: 940, y: y))
        }
        for x in [60, 150, 300, 450, 720, 940] as [CGFloat] {
            c.move(to: CGPoint(x: x, y: 1050)); c.addLine(to: CGPoint(x: x, y: 330))
        }
        c.strokePath()
        write(["PHIEU KE THUA DAT (MAU)"], in: c, x: 250, top: 1180, size: 40, step: 0)
        write(["STT   To      Thua       Xu dong            Dien tich"], in: c, x: 75, top: 1075, size: 30, step: 0, gray: 0.25)
        for (index, line) in ["1     7       12         Dong Cua           300,5", "2     7       15         Dong Cua           250",
                              "3     9       3          Bai Mau            1.120,4"].enumerated() {
            write([line], in: c, x: 75, top: 985 - CGFloat(index) * 90, size: 34, step: 0, gray: 0.15)
        }
        return encode(c.makeImage()!, as: .jpeg)
    }

    // MARK: Cửa sổ ẩn

    /// Dựng một view trong cửa sổ ẩn cỡ `size` và chờ SwiftUI bày xong.
    static func host<Content: View>(_ view: Content, size: NSSize, sheetStyle: Bool = false) async throws -> NSWindow {
        // Nền cửa sổ đặt ngay trong view: mảnh giao diện dựng rời (sheet, bảng) không tự có nền như khi nằm trong cửa sổ thật.
        let host = NSHostingView(rootView: view.frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Color(nsColor: .windowBackgroundColor)))
        let frame = NSRect(x: 80, y: 80, width: size.width, height: size.height)
        let window = LandFormHiddenWindow(contentRect: frame, styleMask: sheetStyle ? [.titled] : [.titled, .resizable, .fullSizeContentView],
                                          backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.contentView = host
        window.setContentSize(size)
        window.orderBack(nil)
        try await settle(window)
        return window
    }

    static func settle(_ window: NSWindow, ticks: Int = 25) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    /// Chụp nội dung cửa sổ ẩn ra PNG (ghép lên nền cửa sổ vì nền vật liệu chụp ra trong suốt).
    static func snapshot(_ window: NSWindow, to url: URL) throws {
        let view = try #require(window.contentView)
        let rep = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: rep)
        let flat = NSImage(size: view.bounds.size)
        flat.lockFocus()
        // Nền theo đúng giao diện sáng/tối của cửa sổ, không theo mặc định của ngữ cảnh vẽ.
        window.effectiveAppearance.performAsCurrentDrawingAppearance {
            NSColor.windowBackgroundColor.setFill()
            NSRect(origin: .zero, size: view.bounds.size).fill()
        }
        rep.draw(in: NSRect(origin: .zero, size: view.bounds.size))
        flat.unlockFocus()
        let tiff = try #require(flat.tiffRepresentation)
        let png = try #require(NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]))
        try png.write(to: url)
    }

    /// Mọi view con (đệ quy), để đo bố cục trong test.
    static func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }
}
