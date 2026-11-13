import AppKit
import SmartDocCore
import SwiftUI

/// Nút quét. iPhone chỉ làm camera; không cần cài app.
///
/// AppKit hỏi responder này có nhận được ảnh không, rồi gọi `readSelection(from:)` khi người dùng
/// nhấn Lưu trên iPhone.
final class ContinuityButton: NSButton, NSServicesMenuRequestor {
    var onReceive: ((NSPasteboard) -> Bool)?
    var onOpen: (() -> Void)?
    /// Gọi khi menu đóng: true khi đã vào thẳng cách chụp trên iPhone duy nhất (camera iPhone đang mở), false khi menu để
    /// người dùng tự chọn hay không có iPhone nào.
    var onPresented: ((Bool) -> Void)?
    var capture = ContinuityCapture.preferred

    override var acceptsFirstResponder: Bool { true }

    override func validRequestor(forSendType sendType: NSPasteboard.PasteboardType?,
                                 returnType: NSPasteboard.PasteboardType?) -> Any? {
        if sendType == nil, let returnType,
           ScanImport.pasteboardTypes.contains(returnType) || NSImage.imageTypes.contains(returnType.rawValue) {
            return self
        }
        return super.validRequestor(forSendType: sendType, returnType: returnType)
    }

    func readSelection(from pasteboard: NSPasteboard) -> Bool {
        ContinuityMenu.note("nhan ban quet, kieu=\(pasteboard.types?.map(\.rawValue) ?? [])")
        return onReceive?(pasteboard) ?? false
    }

    @objc func showDeviceMenu() { open(auto: false) }

    /// `auto`: app tự mở, không phải người dùng bấm. Không thấy iPhone nào thì menu tự đóng, không để lại một menu người
    /// dùng không gọi; ⌥ đang giữ (từ việc khác) không đổi cách chụp.
    func open(auto: Bool) {
        onOpen?()
        window?.makeFirstResponder(self)
        // Giữ Option để xem đủ danh sách thay vì vào thẳng cách chụp của nút.
        let pick = !auto && NSEvent.modifierFlags.contains(.option)
        let entered = ContinuityMenu.shared.present(from: self, entry: pick ? nil : capture, quiet: auto)
        onPresented?(entered)
    }
}

/// Cách chụp của Continuity Camera mà nút vào thẳng. Quét tài liệu: iPhone tự tìm mép giấy, nắn thẳng, trả PDF (có thể
/// nhiều trang). Chụp ảnh: một tấm ảnh từ camera iPhone, không chờ iPhone nhận ra giấy; app tự cắt như ảnh Camera trên bàn.
/// Phác thảo: iPhone mở khung vẽ, người dân ký bằng ngón tay (iPad thì bút), bấm Xong là bản vẽ về Mac (ô chữ ký của đơn).
enum ContinuityCapture: String {
    case scan, photo, sketch

    /// Mọi nút iPhone dùng Chụp ảnh: người dùng chụp mọi giấy bằng Take Photo. Quét tài liệu vẫn chọn được bằng ⌥ khi bấm
    /// (menu đủ của Apple); bản Quét tài liệu là PDF nên đi luồng nhiều trang cũ.
    static let preferred = ContinuityCapture.photo

    /// Động từ đầu nhãn nút: "Quét GCN" hay "Chụp GCN".
    var verb: String {
        switch self {
        case .scan: "Quét"
        case .photo: "Chụp"
        case .sketch: "Ký"
        }
    }

    /// Chữ có trong tên mục của macOS, tiếng Anh hay tiếng Việt: "Take Photo"/"Chụp ảnh", "Scan Documents"/"Quét tài liệu",
    /// "Add Sketch"/"Thêm bản phác thảo" (đọc từ bảng chữ của SidecarCore trên macOS 27).
    var entryWords: [String] {
        switch self {
        case .scan: ["scan", "quét"]
        case .photo: ["photo", "chụp ảnh"]
        case .sketch: ["sketch", "phác thảo"]
        }
    }

    var logLine: String {
        switch self {
        case .scan: "vao thang quet tai lieu"
        case .photo: "vao thang chup anh"
        case .sketch: "vao thang phac thao"
        }
    }
}

/// Mở Continuity Camera.
///
/// Đo bằng app AppKit tối giản: AppKit chỉ nhận mục `importFromDeviceIdentifier` nếu mục đó nằm
/// trong menu lúc gán `NSApp.mainMenu`. Chèn sau đó, hoặc tạo riêng cho pop-up, mục sẽ bị xám.
/// Nên gán tạm một menu chính chứa mục rồi trả lại menu của SwiftUI; mục đã nhận vẫn dùng được khi tách ra.
@MainActor
final class ContinuityMenu: NSObject, NSMenuDelegate {
    static let shared = ContinuityMenu()

    private let menu = NSMenu(title: "Quét")
    private var registered = false

    /// Menu đã gắn được mục Continuity Camera (app thật, sau lúc mở). Tiến trình test không có: nút không tự mở menu.
    var isReady: Bool { registered }

    /// Gọi một lần sau khi SwiftUI đã dựng menu chính.
    func register() {
        guard !registered, let saved = NSApp.mainMenu else { return }
        registered = true
        let item = NSMenuItem(title: "Quét từ iPhone", action: nil, keyEquivalent: "")
        item.identifier = NSMenuItem.importFromDeviceIdentifier
        menu.addItem(item)
        menu.delegate = self
        let holder = NSMenu()
        let top = NSMenuItem(title: "Quét", action: nil, keyEquivalent: "")
        top.submenu = menu
        holder.addItem(top)
        NSApp.mainMenu = holder
        NSApp.mainMenu = saved
        top.submenu = nil
        Self.note("dang ky menu: \(item.title)")
    }

    /// Mục "Take Photo" (Chụp ảnh) hay "Scan Documents" (Quét tài liệu) trong "Import from iPhone" của macOS, tìm theo tên
    /// chứ không theo vị trí, để Apple thêm bớt mục (Add Sketch…) vẫn đúng. Nhiều thiết bị thì mỗi máy một mục cùng tên: để
    /// người dùng tự chọn máy.
    private func entries(_ capture: ContinuityCapture) -> (NSMenu, [Int])? {
        guard let sub = menu.items.first?.submenu else { return nil }
        let matches = sub.items.indices.filter { index in
            let item = sub.items[index]
            let title = item.title.lowercased()
            return item.action == NSSelectorFromString("importFromDevice:") && capture.entryWords.contains { title.contains($0) }
        }
        return (sub, matches)
    }

    private func entry(_ capture: ContinuityCapture) -> (NSMenu, Int)? {
        guard let (sub, matches) = entries(capture), matches.count == 1, let index = matches.first else { return nil }
        return (sub, index)
    }

    /// Một thiết bị thì vào thẳng cách chụp `entry`; nhiều thiết bị hay `entry` nil (giữ ⌥) thì để menu mở cho người dùng
    /// chọn. `quiet` (app tự mở): hết giờ chờ mà không thấy thiết bị nào thì đóng menu. True khi đã vào thẳng cách chụp.
    @discardableResult
    func present(from view: NSView, entry capture: ContinuityCapture?, quiet: Bool = false) -> Bool {
        var chosen: (NSMenu, Int)?
        var poll: Timer?
        if let capture {
            var ticks = 0
            var closeAskedAt: Int?
            let timer = Timer(timeInterval: 0.05, repeats: true) { timer in
                MainActor.assumeIsolated {
                    ticks += 1
                    if let closeAskedAt {
                        // Đã xin đóng mà 2 s sau menu vẫn mở: đóng hẳn, không để người dùng kẹt trong một menu không đóng.
                        if ticks - closeAskedAt >= 40 {
                            timer.invalidate()
                            Self.note("menu khong dong sau 2 s, dong han")
                            self.menu.cancelTrackingWithoutAnimation()
                        }
                        return
                    }
                    if let entry = self.entry(capture) {
                        chosen = entry
                        closeAskedAt = ticks
                        self.menu.cancelTracking()
                    } else if ticks > 30 {
                        if quiet, self.entries(capture)?.1.isEmpty ?? true {
                            Self.note("tu mo: khong thay iphone, dong menu")
                            closeAskedAt = ticks
                            self.menu.cancelTracking()
                        } else {
                            timer.invalidate()
                        }
                    }
                }
            }
            RunLoop.main.add(timer, forMode: .common)
            poll = timer
        }
        menu.popUp(positioning: nil, at: NSPoint(x: 0, y: view.bounds.height + 6), in: view)
        poll?.invalidate()
        Self.log("dong menu", menu)
        guard let (sub, index) = chosen, let capture else { return false }
        Self.note(capture.logLine)
        sub.performActionForItem(at: index)
        return true
    }

    /// Nhật ký chẩn đoán Continuity Camera. Chỉ có kiểu dữ liệu và số lượng, không có nội dung hồ sơ.
    private static let logURL: URL = {
        // Bản thử chạy với SMARTDOC_ROOT ghi vào thư mục thử: các bộ test từng ghi hàng trăm dòng "camera tren ban" giả
        // vào nhật ký thật, làm rối đúng lúc cần đọc nó để chẩn đoán.
        let dir = ProcessInfo.processInfo.environment["SMARTDOC_ROOT"].map { URL(fileURLWithPath: $0).appendingPathComponent("Logs") }
            ?? FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0].appendingPathComponent("Logs/SmartDocScanner")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("continuity.log")
    }()

    nonisolated static func note(_ text: String) {
        let line = Data("\(ISO8601DateFormatter().string(from: Date())) \(text)\n".utf8)
        if let handle = try? FileHandle(forWritingTo: logURL) {
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: line)
            try? handle.close()
        } else {
            try? line.write(to: logURL)
        }
    }

    /// Không ghi tên thiết bị, vì đó là tên người dùng đặt.
    static func log(_ tag: String, _ menu: NSMenu) {
        let items = menu.items.map { "on=\($0.isEnabled)|muc-con=\($0.submenu?.numberOfItems ?? 0)" }
        note("\(tag): \(items)")
    }

    func menuWillOpen(_ menu: NSMenu) { Self.log("mo menu", menu) }
}

struct ContinuityScanButton: NSViewRepresentable {
    let title: String
    let symbol: String
    let prominent: Bool
    let onReceive: (NSPasteboard) -> Bool
    let onOpen: () -> Void
    /// Xem `ContinuityButton.onPresented`.
    var onPresented: ((Bool) -> Void)? = nil
    /// Chỉ biểu tượng, cỡ theo `controlSize` của SwiftUI, đứng cùng hàng với nút SwiftUI thường (sheet Đọc phiếu). `title`
    /// thành nhãn trợ năng.
    var iconOnly = false
    /// Cỡ theo `controlSize` của SwiftUI như `iconOnly`, nhưng giữ chữ cạnh biểu tượng.
    var compact = false
    var capture = ContinuityCapture.preferred
    /// Có thì nút tự mở camera iPhone một lần, nếu `autoOpen()` còn trả true lúc đó (lượt chụp liền, xem `ScanBanner`; sheet
    /// Đọc phiếu mở ra là chụp phiếu, xem `LandFormSlipSheet`).
    var autoOpen: (() -> Bool)? = nil

    func makeNSView(context: Context) -> ContinuityButton {
        let button = ContinuityButton(frame: .zero)
        ScanButtonStyle.apply(to: button)
        button.target = button
        button.action = #selector(ContinuityButton.showDeviceMenu)
        update(button)
        scheduleAutoOpen(button)
        return button
    }

    func updateNSView(_ button: ContinuityButton, context: Context) {
        update(button)
        button.isEnabled = context.environment.isEnabled
        if iconOnly || compact { button.controlSize = Self.appKitSize(context.environment.controlSize) }
        scheduleAutoOpen(button)
    }

    /// Chờ một nhịp cho iPhone đóng lượt chụp vừa xong rồi mới mở lại. Nhiều lần cập nhật cùng hẹn thì chỉ lần đầu nhận được
    /// `autoOpen()` là true; nút đã rời cửa sổ hay bị tắt thì thôi.
    ///
    /// Hẹn bằng timer của run loop, không bằng `DispatchQueue.main`: `open` bật menu, tức một vòng run loop lồng. Chạy trong
    /// một khối của hàng đợi chính thì hàng đợi bị giữ suốt lúc menu mở, Continuity Camera không đóng được menu khi iPhone còn
    /// đang đóng lượt chụp trước, mọi `Task` trên main actor đứng, app treo và ⌘Q cũng không thoát (13/11/2026: ba lần trong
    /// mười phút, đều ngay sau "tu mo lai camera iphone"). Chế độ `.default`: đang có menu hay hộp thoại khác thì chờ nó xong.
    private func scheduleAutoOpen(_ button: ContinuityButton) {
        guard let claim = autoOpen else { return }
        let timer = Timer(timeInterval: 0.8, repeats: false) { [weak button] _ in
            MainActor.assumeIsolated {
                guard let button, button.window != nil, button.isEnabled, claim() else { return }
                // Tiến trình test không gắn menu Continuity: không bật menu lên màn hình của người đang dùng máy.
                guard ContinuityMenu.shared.isReady else { return }
                ContinuityMenu.note("tu mo lai camera iphone")
                button.open(auto: true)
            }
        }
        RunLoop.main.add(timer, forMode: .default)
    }

    static func appKitSize(_ size: ControlSize) -> NSControl.ControlSize {
        switch size {
        case .mini: .mini
        case .small: .small
        case .regular: .regular
        case .large, .extraLarge: .large
        @unknown default: .regular
        }
    }

    private func update(_ button: ContinuityButton) {
        button.title = title
        // Đặt sau `title`: AppKit đặt lại vị trí ảnh mỗi khi đổi chữ của nút.
        if iconOnly { button.imagePosition = .imageOnly } else if compact { button.imagePosition = .imageLeading }
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: title)
        button.keyEquivalent = prominent ? "\r" : ""
        button.onReceive = onReceive
        button.onOpen = onOpen
        button.onPresented = onPresented
        button.capture = capture
        button.setAccessibilityLabel(title)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView: ContinuityButton, context: Context) -> CGSize? {
        if iconOnly || compact {
            nsView.controlSize = Self.appKitSize(context.environment.controlSize)
            return nsView.intrinsicContentSize
        }
        return ScanButtonStyle.size(for: nsView, proposal: proposal)
    }
}

/// Kiểu chung của các nút trên khung quét: bezel push cỡ lớn của AppKit, biểu tượng trước chữ, nên ba nút chụp bo góc giống
/// nhau từng nét. `Button` của SwiftUI cỡ lớn trên macOS 26 bo tròn kiểu viên thuốc và rộng theo chữ, lạc giữa hai nút kia.
enum ScanButtonStyle {
    static func apply(to button: NSButton) {
        button.bezelStyle = .push
        button.controlSize = .large
        button.imagePosition = .imageLeading
        // Nút rộng hơn chữ (chia đều hàng) thì biểu tượng vẫn đứng cạnh chữ, không dạt ra mép trái.
        button.imageHugsTitle = true
    }

    /// Rộng theo chỗ được chia (các nút cùng hàng bằng nhau qua `frame(maxWidth:)`), không hẹp hơn nội dung.
    static func size(for button: NSButton, proposal: ProposedViewSize) -> CGSize {
        let fit = button.intrinsicContentSize
        guard let width = proposal.width, width.isFinite else { return fit }
        return CGSize(width: max(width, fit.width), height: fit.height)
    }
}

/// Nút bấm thường cùng kiểu với nút quét; `prominent` là nút mặc định (Enter), tô màu nhấn.
struct PushButton: NSViewRepresentable {
    let title: String
    let symbol: String
    var prominent = false
    let action: () -> Void

    final class Coordinator: NSObject {
        var action: () -> Void = {}
        @objc func press() { action() }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> NSButton {
        let button = NSButton(frame: .zero)
        ScanButtonStyle.apply(to: button)
        button.target = context.coordinator
        button.action = #selector(Coordinator.press)
        update(button, context: context)
        return button
    }

    func updateNSView(_ button: NSButton, context: Context) { update(button, context: context) }

    private func update(_ button: NSButton, context: Context) {
        context.coordinator.action = action
        button.title = title
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: title)
        button.keyEquivalent = prominent ? "\r" : ""
        button.isEnabled = context.environment.isEnabled
        button.setAccessibilityLabel(title)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView: NSButton, context: Context) -> CGSize? {
        ScanButtonStyle.size(for: nsView, proposal: proposal)
    }
}
