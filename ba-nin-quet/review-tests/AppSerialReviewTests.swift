import AppKit
import CoreText
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera.
///
/// Đối chiếu seri chỉ để xem. Vùng cắt chỉ hiện khi lần đọc mới nói về đúng đề xuất đang lưu, trên đúng bìa.
/// Sheet thật gắn vào cửa sổ ẩn; bấm bằng `sendEvent` thẳng vào cửa sổ của tiến trình test.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var startupFinished = false

private func coverImage(_ lines: [(String, CGPoint)]) -> CGImage {
    let c = CGContext(data: nil, width: 1800, height: 1200, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.setFillColor(gray: 0.97, alpha: 1)
    c.fill(CGRect(x: 0, y: 0, width: 1800, height: 1200))
    for (text, point) in lines {
        let attrs = [NSAttributedString.Key.font: CTFontCreateWithName("Helvetica" as CFString, 40, nil), .foregroundColor: NSColor.black]
        c.textPosition = point
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attrs)), c)
    }
    return c.makeImage()!
}

private func jpeg(_ image: CGImage) -> Data {
    let out = NSMutableData()
    let d = CGImageDestinationCreateWithData(out, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(d, image, [kCGImageDestinationLossyCompressionQuality: 0.95] as CFDictionary)
    CGImageDestinationFinalize(d)
    return out as Data
}

enum ReviewChange: CaseIterable, Sendable {
    case suggestion, rotation, otherCase, namedElsewhere
}

@Suite(.serialized) struct AppSerialReviewTests {
    private static let printed = "AB 12345678", spot = CGPoint(x: 1220, y: 170), draft = "XZ 34567891"

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    /// Hồ sơ có bìa, trạng thái và đề xuất đặt thẳng trong store. OCR nền không chạy vì không đi qua đường nhận trang.
    @MainActor private func addCase(_ model: AppModel, batch: UUID, cover: CGImage, status: SerialStatus, suggestion: String?, serial: String? = nil) async throws -> UUID {
        let page = PagePayload(jpeg: jpeg(cover), width: cover.width, height: cover.height)
        let id = try await model.store.commit(pages: [page, page], to: .newCase(batchID: batch)).caseID
        _ = try await model.store.setSerial(batchID: batch, caseID: id, serial: serial.flatMap(Serial.init), status: status, suggestion: suggestion.flatMap(Serial.init))
        return id
    }

    @MainActor private func batch(_ model: AppModel, _ name: String) async throws -> UUID {
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        model.selection = .batch(batch.id)
        return batch.id
    }

    @MainActor private func openWindow(_ model: AppModel) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1180, height: 672)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                  backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        return window
    }

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 20) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    /// Khung theo nhãn trong một cửa sổ, gốc dưới trái như `sendEvent`.
    @MainActor private func nodes(_ window: NSWindow) throws -> [String: CGRect] {
        var out: [String: CGRect] = [:]
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            if let screen = node.accessibilityFrame?() as NSRect?, !screen.isEmpty {
                let box = screen.offsetBy(dx: -window.frame.minX, dy: -window.frame.minY)
                for name in [(node.accessibilityLabel?() as String?), value].compactMap({ $0 }) where !name.isEmpty && out[name] == nil { out[name] = box }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        for view in [content] + subviews(of: content) where String(describing: type(of: view)).contains("HostingView") { walk(view, 0) }
        return out
    }

    @MainActor private func click(_ box: CGRect, _ window: NSWindow) async throws {
        let point = CGPoint(x: box.midX, y: box.midY)
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            let event = try #require(NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                        windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
                                                        pressure: type == .leftMouseDown ? 1 : 0))
            window.sendEvent(event)
        }
    }

    @MainActor private func field(_ window: NSWindow) throws -> NSTextField {
        let content = try #require(window.contentView)
        let fields = subviews(of: content).compactMap { $0 as? NSTextField }
        return try #require(fields.first { $0.placeholderString?.contains("Số seri") == true })
    }

    @MainActor private func enter(_ text: String, _ window: NSWindow) async throws {
        let box = try field(window)
        box.stringValue = text
        box.delegate?.controlTextDidChange?(Notification(name: NSControl.textDidChangeNotification, object: box))
        try await pump(window)
    }

    /// Bấm nút và đợi sheet thật hiện ra, kết quả đọc xong.
    @MainActor private func openSheet(_ window: NSWindow) async throws -> NSWindow {
        let button = try #require(try nodes(window)["Đối chiếu seri"], "Thiếu nút Đối chiếu seri")
        try await click(button, window)
        for _ in 0..<100 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
        let sheet = try #require(window.attachedSheet, "Bấm nút mà sheet không mở")
        sheet.alphaValue = 0
        for _ in 0..<400 {
            try await pump(sheet, ticks: 1)
            let found = try nodes(sheet)
            if found["Vùng seri trên bìa"] != nil || found["Toàn bìa GCN"] != nil || found["Thử lại"] != nil { break }
        }
        return sheet
    }

    @MainActor private func hasText(_ prefix: String, _ window: NSWindow) throws -> Bool {
        try nodes(window).keys.contains { $0.hasPrefix(prefix) }
    }

    private func manifest(_ id: UUID, _ root: String) throws -> Data {
        try Data(contentsOf: URL(fileURLWithPath: root).appendingPathComponent("Batches/\(id.uuidString)/manifest.json"))
    }

    @MainActor private func root() throws -> String { try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"]) }

    @MainActor private func output(_ model: AppModel) async throws -> SerialReviewOutput {
        let target = try #require(model.serialReviewTarget)
        let result = try #require(await model.serialReview(of: target))
        return try result.get()
    }

    private func reads(_ image: CGImage, _ code: String) throws -> Bool {
        let serial = try #require(Serial(code))
        let plain = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
        return try #require(SerialReader().recognize(image: image, variant: plain)).found[serial] != nil
    }

    // MARK: Nơi có nút

    @MainActor @Test func theActionAppearsOnlyForACoverAwaitingAName() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-nut")
        let cover = coverImage([(Self.printed, Self.spot)])
        let suggested = try await addCase(model, batch: id, cover: cover, status: .suggested, suggestion: Self.printed)
        let missing = try await addCase(model, batch: id, cover: cover, status: .missing, suggestion: nil)
        let named = try await addCase(model, batch: id, cover: cover, status: .confirmed, suggestion: nil, serial: "CD 11112222")
        let auto = try await addCase(model, batch: id, cover: cover, status: .auto, suggestion: nil, serial: "CD 11113333")
        let reading = try await addCase(model, batch: id, cover: cover, status: .pending, suggestion: nil)
        let page = PagePayload(jpeg: jpeg(cover), width: cover.width, height: cover.height)
        let noCover = try await model.store.commit(pages: [page], to: .newCaseFromGT(batchID: id)).caseID
        await model.reload()
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        for (name, caseID, shown) in [("đề xuất", suggested, true), ("thiếu", missing, true), ("đã xác nhận", named, false),
                                      ("tự đặt", auto, false), ("đang đọc", reading, false), ("chưa có bìa", noCover, false)] {
            model.selectedCase = caseID
            try await pump(window)
            #expect((try nodes(window)["Đối chiếu seri"] != nil) == shown, "Hồ sơ \(name)")
            if shown {
                let width = try field(window).frame.width
                #expect(width > 150, "Ô seri chỉ còn \(width) pt ở cửa sổ nhỏ nhất")
            }
        }
        model.selection = nil
    }

    @MainActor @Test func changingTabsNeverOpensTheSheet() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-khong-doc-truoc")
        let file = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        model.selectedCase = file
        try await pump(window)
        model.viewedKind = .gt
        try await pump(window)
        #expect(window.attachedSheet == nil, "Đổi tab không được tự mở hay tự đọc")
        model.selection = nil
    }

    // MARK: Cổng an toàn

    @MainActor @Test func aUniqueStoredSuggestionShowsAnUprightCrop() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-duy-nhat")
        for rotation in [0, 90, 180, 270] {
            // Trang lưu đang lệch: xoay ảnh ngược lại, độ xoay của trang đưa nó về đúng chiều.
            let stored = try #require(ImageTools.rotated(coverImage([(Self.printed, Self.spot)]), degrees: (360 - rotation) % 360))
            let caseID = try await addCase(model, batch: id, cover: stored, status: .suggested, suggestion: Self.printed)
            var turned = try await model.store.batch(id)
            for _ in 0..<(rotation / 90) {
                let page = try #require(turned.cases.first { $0.id == caseID }?.gcnPages.first)
                turned = try await model.store.rotatePage(batchID: id, caseID: caseID, kind: .gcn, pageID: page.id)
            }
            await model.reload()
            model.selectedCase = caseID
            let result = try await output(model)
            let crop = try #require(result.crop, "Xoay \(rotation)")
            #expect(result.fallback == nil)
            #expect(crop.width < result.cover.width / 2, "Xoay \(rotation): phải là vùng nhỏ")
            #expect(try reads(crop, Self.printed), "Xoay \(rotation): ảnh cắt phải đọc xuôi được mã")
            #expect(try reads(result.cover, Self.printed), "Xoay \(rotation): bìa phải đúng chiều đang xem")
            try await model.store.setSerial(batchID: id, caseID: caseID, serial: Serial("ZZ 0000000\(rotation / 90)"), status: .confirmed)
            await model.reload()
        }
        model.selection = nil
    }

    @MainActor @Test func aDifferentFreshReadingNeverShowsItsRegion() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-khac-so")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: "XY 99999999")
        await model.reload()
        model.selectedCase = caseID
        let result = try await output(model)
        #expect(result.crop == nil)
        #expect(result.fallback == .otherSerial(try #require(Serial(Self.printed))))
        model.selection = nil
    }

    @MainActor @Test func aCodePrintedTwiceFallsBackToTheCover() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-hai-cho")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot), (Self.printed, CGPoint(x: 200, y: 900))]),
                                       status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let result = try await output(model)
        #expect(result.crop == nil)
        #expect(result.fallback == .noUniqueRegion)
        model.selection = nil
    }

    @MainActor @Test func twoCodesOnALineFallBackToTheCover() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-hai-ma")
        let caseID = try await addCase(model, batch: id, cover: coverImage([("\(Self.printed)   CD 87654321", CGPoint(x: 900, y: 170))]),
                                       status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let result = try await output(model)
        #expect(result.crop == nil)
        #expect(result.fallback == .noUniqueRegion)
        model.selection = nil
    }

    @MainActor @Test func noSuggestionShowsTheCover() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-thieu")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .missing, suggestion: nil)
        await model.reload()
        model.selectedCase = caseID
        let result = try await output(model)
        #expect(result.crop == nil)
        #expect(result.fallback == .noSuggestion)
        model.selection = nil
    }

    /// Cổng so cả nguồn: vùng của file khác hoặc độ xoay khác không được dùng dù đúng số.
    @MainActor @Test func theGateRejectsARegionFromAnotherSource() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-nguon")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let target = try #require(model.serialReviewTarget)
        let url = await model.store.pageURL(batchID: id, page: target.cover)
        let reading = SerialReader().read(files: [url], rotation: 0)
        #expect(target.gate(reading, file: url).region != nil)
        #expect(target.gate(reading, file: url.deletingLastPathComponent().appendingPathComponent("khac.jpg")).fallback == .noUniqueRegion)
        #expect(target.gate(SerialReader().read(files: [url], rotation: 90), file: url).region == nil)
        model.selection = nil
    }

    /// Khoảng nghỉ dài nhất của luồng chính trong lúc đọc. Đọc trên luồng chính thì nghỉ cả lượt OCR.
    @MainActor @Test func readingLeavesTheMainThreadFree() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-luong")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let target = try #require(model.serialReviewTarget)
        let work = Task { await model.serialReview(of: target) }
        let start = Date()
        var last = start, longest: TimeInterval = 0
        var finished = false
        Task { _ = await work.value; finished = true }
        while !finished {
            try await Task.sleep(for: .milliseconds(5))
            let now = Date()
            longest = max(longest, now.timeIntervalSince(last))
            last = now
        }
        let total = Date().timeIntervalSince(start)
        print("MAIN tong", total, "nghi dai nhat", longest)
        #expect(total > 0.2, "Lượt đọc quá ngắn, phép đo không có nghĩa")
        #expect(longest < total / 2, "Luồng chính nghỉ \(longest) giây trong lượt đọc \(total) giây")
        model.selection = nil
    }

    @MainActor @Test func aCancelledReadingReturnsNothing() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-huy")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let target = try #require(model.serialReviewTarget)
        let work = Task { await model.serialReview(of: target) }
        work.cancel()
        #expect(await work.value == nil)
        model.selection = nil
    }

    // MARK: Nguồn hỏng

    @MainActor @Test func aBrokenCoverIsRecoverable() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-hong")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let target = try #require(model.serialReviewTarget)
        let url = await model.store.pageURL(batchID: id, page: target.cover)
        let good = try Data(contentsOf: url)
        for broken in [Data(), Data("khong phai anh".utf8)] {
            try broken.write(to: url)
            let result = await model.serialReview(of: target)
            #expect(result.map { if case .failure(.unreadableCover) = $0 { true } else { false } } == true)
        }
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        let sheet = try await openSheet(window)
        sheet.alphaValue = 0
        #expect(try hasText("Không mở được bìa GCN", sheet))
        // Trả file lại rồi bấm Thử lại: không phải đóng mở lại.
        try good.write(to: url)
        let retry = try #require(try nodes(sheet)["Thử lại"])
        try await click(retry, sheet)
        for _ in 0..<400 where try nodes(sheet)["Vùng seri trên bìa"] == nil { try await pump(sheet, ticks: 1) }
        #expect(try nodes(sheet)["Vùng seri trên bìa"] != nil, "Thử lại phải đọc được sau khi file có lại")
        window.endSheet(sheet)
        try await pump(window)
        model.selection = nil
    }

    // MARK: Sheet thật

    @MainActor @Test func theSheetShowsTheCropAndTheWholeCoverAndChangesNothing() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-chi-doc")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        _ = try await model.store.markExported(id, revision: try await model.store.batch(id).revision)
        await model.reload()
        model.selectedCase = caseID
        let before = try manifest(id, try root())
        let revision = model.currentBatch?.revision, export = model.currentBatch?.changedSinceExport
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        try await enter(Self.draft, window)
        let sheet = try await openSheet(window)
        #expect(try nodes(sheet)["Vùng seri trên bìa"] != nil)
        #expect(try hasText("Đề xuất: \(Self.printed)", sheet))
        let whole = try #require(try nodes(sheet)["Toàn bìa"])
        try await click(whole, sheet)
        try await pump(sheet)
        #expect(try nodes(sheet)["Toàn bìa GCN"] != nil, "Phải xem được toàn bìa")
        let close = try #require(try nodes(sheet)["Đóng"])
        try await click(close, sheet)
        for _ in 0..<100 where window.attachedSheet != nil { try await pump(window, ticks: 1) }
        #expect(window.attachedSheet == nil)
        try await pump(window)
        #expect(try field(window).stringValue == Self.draft, "Bản nháp phải còn nguyên")
        #expect(try manifest(id, try root()) == before, "Mở sheet không được ghi gì vào lô")
        #expect(model.currentBatch?.revision == revision)
        #expect(model.currentBatch?.changedSinceExport == export)
        #expect(model.currentCase?.serialStatus == .suggested)
        #expect(model.currentCase?.serial == nil)
        #expect(model.currentCase?.suggestion == Serial(Self.printed))
        #expect(model.currentCase?.gcnPages.first?.keepsFullPage == nil)
        model.selection = nil
    }

    @MainActor @Test func aFallbackSheetExplainsItselfAndShowsTheCover() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-du-phong")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .missing, suggestion: nil)
        await model.reload()
        model.selectedCase = caseID
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        let sheet = try await openSheet(window)
        #expect(try nodes(sheet)["Toàn bìa GCN"] != nil)
        #expect(try nodes(sheet)["Vùng seri trên bìa"] == nil)
        #expect(try hasText("Chưa có đề xuất seri", sheet))
        window.endSheet(sheet)
        try await pump(window)
        model.selection = nil
    }

    // MARK: Kết quả cũ

    @MainActor @Test func aFinishedReadingForAnOldTargetIsDropped() async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-cu")
        let caseID = try await addCase(model, batch: id, cover: coverImage([(Self.printed, Self.spot)]), status: .suggested, suggestion: Self.printed)
        await model.reload()
        model.selectedCase = caseID
        let target = try #require(model.serialReviewTarget)
        _ = try await model.store.setSerial(batchID: id, caseID: caseID, serial: nil, status: .suggested, suggestion: Serial("CD 87654321"))
        await model.reload()
        #expect(model.serialReviewTarget != target)
        #expect(await model.serialReview(of: target) == nil, "Đề xuất đã đổi thì không được trả kết quả cũ")
        model.selection = nil
    }

    @MainActor @Test(arguments: ReviewChange.allCases)
    func theSheetClosesWhenWhatItShowsIsNoLongerCurrent(_ change: ReviewChange) async throws {
        let model = try await prepare()
        let id = try await batch(model, "doi-chieu-doi-\(change)")
        let cover = coverImage([(Self.printed, Self.spot)])
        let caseID = try await addCase(model, batch: id, cover: cover, status: .suggested, suggestion: Self.printed)
        let other = try await addCase(model, batch: id, cover: cover, status: .missing, suggestion: nil)
        await model.reload()
        model.selectedCase = caseID
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        _ = try await openSheet(window)
        switch change {
        case .suggestion:
            _ = try await model.store.setSerial(batchID: id, caseID: caseID, serial: nil, status: .suggested, suggestion: Serial("CD 87654321"))
        case .rotation:
            let page = try #require(model.currentCase?.gcnPages.first)
            _ = try await model.store.rotatePage(batchID: id, caseID: caseID, kind: .gcn, pageID: page.id)
        case .otherCase:
            model.selectedCase = other
        case .namedElsewhere:
            _ = try await model.store.setSerial(batchID: id, caseID: caseID, serial: Serial("CD 87654321"), status: .confirmed)
        }
        await model.reload()
        for _ in 0..<100 where window.attachedSheet != nil { try await pump(window, ticks: 1) }
        #expect(window.attachedSheet == nil, "\(change): sheet còn mở với nội dung cũ")
        model.selection = nil
    }
}
