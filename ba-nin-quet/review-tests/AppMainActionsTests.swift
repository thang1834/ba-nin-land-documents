import AppKit
import CoreGraphics
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process.
///
/// Toolbar chỉ layout thật khi cửa sổ có màn hình, nên cửa sổ thử nằm trên màn hình nhưng trong suốt,
/// bỏ qua chuột, xếp sau mọi cửa sổ và không thể thành key: người dùng không thấy, không mất focus.
/// Bấm bằng `sendEvent` thẳng vào cửa sổ của tiến trình test, không đi qua luồng chuột hệ thống.
///
/// Chỉ bấm các đường dừng ở alert hoặc feed không tồn tại. Không bấm Mở lô (mở NSOpenPanel), không
/// xuất thành công (Finder nhảy lên trước), không tới bước tải của Drive.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

private enum Action: String, CaseIterable {
    case newBatch = "Lô mới", open = "Mở lô", importOld = "Nhập dữ liệu cũ", export = "Xuất lô", upload = "Tải lên Drive", update = "Cập nhật"
}

@Suite(.serialized) struct AppMainActionsTests {
    private static let toggle = "toggleSidebar"
    /// Nút có chữ rộng hơn nhiều; "Tải lên Drive" có thêm mũi tên.
    private static let iconWidth: CGFloat = 40, menuWidth: CGFloat = 80

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<300 { if model.selection != nil && !model.isReceiving { break }; try await Task.sleep(for: .milliseconds(10)) }
        return model
    }

    @MainActor private func openWindow(_ model: AppModel, sidebar: CGFloat? = nil, width: CGFloat = 1180, height: CGFloat = 620) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: width, height: height)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                  backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.appearance = NSAppearance(named: .aqua)
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        if let sidebar {
            try splitView(window).setPosition(sidebar, ofDividerAt: 0)
            try await pump(window)
        }
        return window
    }

    /// Titlebar là view anh em của contentView, phải layout từ khung cửa sổ.
    @MainActor private func pump(_ window: NSWindow, ticks: Int = 25) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func views<T: NSView>(_ type: T.Type, in root: NSView) -> [T] {
        root.subviews.flatMap { ($0 as? T).map { [$0] } ?? [] } + root.subviews.flatMap { views(type, in: $0) }
    }

    private func hasClass(_ text: String, in root: NSView) -> Bool {
        String(describing: Swift.type(of: root)).contains(text) || root.subviews.contains { hasClass(text, in: $0) }
    }

    @MainActor private func splitView(_ window: NSWindow) throws -> NSSplitView {
        let content = try #require(window.contentView)
        return try #require(views(NSSplitView.self, in: content).first)
    }

    @MainActor private func sidebarWidth(_ window: NSWindow) throws -> CGFloat {
        try #require(try splitView(window).arrangedSubviews.first).frame.width
    }

    @MainActor private func item(_ action: Action, _ window: NSWindow) throws -> NSToolbarItem {
        try #require(window.toolbar?.items.first { $0.label == action.rawValue }, "Toolbar thiếu \(action.rawValue)")
    }

    /// Khung nút trong cửa sổ, gốc dưới trái.
    @MainActor private func frame(of action: Action, _ window: NSWindow) throws -> CGRect {
        let view = try #require(try item(action, window).view)
        return view.convert(view.bounds, to: nil)
    }

    @MainActor private func click(_ action: Action, _ window: NSWindow) async throws {
        let target = try frame(of: action, window)
        // Nút tải tách đôi: nửa trái là lệnh chính, mũi tên chỉ mở menu.
        let point = CGPoint(x: action == .upload ? target.minX + 16 : target.midX, y: target.midY)
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            let event = try #require(NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                        windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
                                                        pressure: type == .leftMouseDown ? 1 : 0))
            window.sendEvent(event)
        }
        try await pump(window, ticks: 10)
    }

    @MainActor private func bitmap(_ window: NSWindow) throws -> NSBitmapImageRep {
        let view = try #require(window.contentView?.superview)
        let image = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: image)
        return image
    }

    /// `cacheDisplay` để trong suốt phần nền vật liệu, phải ghép lên nền trắng mới so được độ sáng.
    private func gray(_ image: NSBitmapImageRep, x: Int, y: Int) throws -> CGFloat {
        let color = try #require(image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB))
        return color.alphaComponent * (color.redComponent + color.greenComponent + color.blueComponent) / 3 + 1 - color.alphaComponent
    }

    /// Độ tối nhất của icon trong nút. Trong cửa sổ không active, icon bật khoảng 0,61, icon tắt khoảng 0,84.
    @MainActor private func ink(_ action: Action, _ window: NSWindow, _ image: NSBitmapImageRep) throws -> CGFloat {
        var target = try frame(of: action, window)
        // Vạch ngăn của nút tách đôi không mờ theo trạng thái, chỉ đo phần icon.
        if action == .upload { target.size.width = 36 }
        let scaleX = CGFloat(image.pixelsWide) / window.frame.width, scaleY = CGFloat(image.pixelsHigh) / window.frame.height
        var darkest: CGFloat = 1
        for x in stride(from: Int(target.minX * scaleX) + 8, to: Int(target.maxX * scaleX) - 8, by: 1) {
            for y in stride(from: Int((window.frame.height - target.maxY) * scaleY) + 8, to: Int((window.frame.height - target.minY) * scaleY) - 8, by: 1) {
                darkest = min(darkest, try gray(image, x: x, y: y))
            }
        }
        return darkest
    }

    private static func pdfData() -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let context = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 0.5, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    @MainActor private func enabled(_ window: NSWindow) throws -> Set<Action> {
        let image = try bitmap(window)
        return Set(try Action.allCases.filter { try ink($0, window, image) < 0.72 })
    }

    private func photo() -> Data {
        let c = CGContext(data: nil, width: 600, height: 420, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.95, green: 0.88, blue: 0.9, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 600, height: 420))
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, c.makeImage()!, nil)
        CGImageDestinationFinalize(out)
        return data as Data
    }

    /// Có SMARTDOC_SHOT_DIR thì lưu ảnh để đối chiếu.
    @MainActor private func save(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        try #require(try bitmap(window).representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }

    @MainActor @Test(arguments: [(CGFloat(1180), CGFloat(170)), (1180, 200), (1280, 170), (1280, 200), (1600, 170), (1600, 200)])
    func commandsSitTopRightAsIconsAndNothingOverflows(width: CGFloat, sidebar: CGFloat) async throws {
        let model = try await prepare()
        let window = try await openWindow(model, sidebar: sidebar, width: width)
        defer { window.orderOut(nil) }
        try save(window, "cua-so-\(Int(width))-thanh-ben-\(Int(sidebar))")
        let toolbar = try #require(window.toolbar)
        let frameView = try #require(window.contentView?.superview)
        #expect(toolbar.visibleItems?.contains { $0.itemIdentifier.rawValue.hasSuffix(Self.toggle) } == true, "Nút thanh bên bị đẩy vào »")
        #expect(!hasClass("NSToolbarClippedItemsIndicator", in: frameView), "Toolbar có nút »")

        let frames = try Action.allCases.map { try frame(of: $0, window) }
        for (action, rect) in zip(Action.allCases, frames) {
            let toolbarItem = try item(action, window)
            #expect(toolbar.visibleItems?.contains(toolbarItem) == true, "\(action.rawValue) bị đẩy vào »")
            #expect(toolbarItem.toolTip == action.rawValue, "Chỉ có icon thì phải còn tên khi rê chuột")
            #expect(rect.width <= (action == .upload ? Self.menuWidth : Self.iconWidth), "\(action.rawValue) rộng \(rect.width), còn chữ")
            #expect(rect.minY > window.frame.height - 52, "\(action.rawValue) không ở hàng trên cùng")
        }
        #expect(zip(frames, frames.dropFirst()).allSatisfy { $0.maxX <= $1.minX + 1 }, "Sai thứ tự nút")
        let detail = try #require(try splitView(window).arrangedSubviews.last)
        #expect(frames[0].minX >= detail.convert(detail.bounds, to: nil).minX, "Nhóm nút lấn sang cột giữa")
        #expect(frames[frames.count - 1].maxX >= width - 12, "Nhóm nút không sát góc phải")
    }

    @MainActor @Test func hiddenSidebarCanBeOpenedAgain() async throws {
        let model = try await prepare()
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        let split = try splitView(window)
        let controller = try #require(split.delegate as? NSSplitViewController)
        let sidebar = try #require(controller.splitViewItems.first)
        let frameView = try #require(window.contentView?.superview)

        controller.toggleSidebar(nil)
        try await pump(window, ticks: 40)
        #expect(sidebar.isCollapsed)
        #expect(window.toolbar?.visibleItems?.contains { $0.itemIdentifier.rawValue.hasSuffix(Self.toggle) } == true, "Thanh bên ẩn mà không còn nút mở lại")
        #expect(!hasClass("NSToolbarClippedItemsIndicator", in: frameView))

        controller.toggleSidebar(nil)
        try await pump(window, ticks: 40)
        #expect(!sidebar.isCollapsed)
        #expect(try sidebarWidth(window) >= 170)
    }

    @MainActor @Test func theListUsesTheWholeSidebar() async throws {
        let model = try await prepare()
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        let content = try #require(window.contentView)
        let width = try sidebarWidth(window)
        let list = try #require(views(NSScrollView.self, in: content).first { scroll in
            scroll.convert(scroll.bounds, to: nil).midX < width && String(describing: type(of: scroll)).contains("List")
        })
        #expect(list.convert(list.bounds, to: nil).minY <= 1, "Dưới danh sách còn vùng nút")
    }

    @MainActor @Test func guardsMatchTheOldToolbar() async throws {
        let model = try await prepare()
        let drive = DriveManager.shared
        let created = try await model.store.createBatch(name: "lo-gia-guard")
        // Xuất, Tải lên chỉ hiện khi lô có hồ sơ: thêm một hồ sơ (một trang GT) để thử điều kiện mờ của hai nút.
        let page = PagePayload(data: Self.pdfData(), fileExtension: "pdf", width: 100, height: 140)
        let batch = try await model.store.addPages(batchID: created.id, caseID: nil, kind: .gt, images: [page]).0
        await model.reload()
        model.selection = nil
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }

        let always: Set<Action> = [.newBatch, .open, .importOld, .update]
        func expectEnabled(_ extra: Set<Action>, _ note: Comment) async throws {
            try await pump(window)
            let actions = try enabled(window)
            #expect(actions == always.union(extra), note)
        }

        try await expectEnabled([], "Chưa chọn lô")
        model.selection = .report(URL(fileURLWithPath: "/tmp/lo-gia-kiem-tra"))
        try await expectEnabled([], "Đang xem lô kiểm tra")
        model.selection = .batch(batch.id)
        try await expectEnabled([.export, .upload], "Lô chưa xuất vẫn tải được")

        _ = try await model.store.markExported(batch.id, revision: batch.revision)
        await model.reload()
        try await expectEnabled([.export, .upload], "Lô đã xuất")

        model.isExporting = true
        try await expectEnabled([], "Đang xuất")
        model.isExporting = false
        drive.isUploading = true
        try await expectEnabled([], "Đang tải lên")
        drive.isUploading = false
        try await expectEnabled([.export, .upload], "Trở lại sau khi xong")

        model.isImporting = true
        try await pump(window)
        #expect(try enabled(window) == [.newBatch, .open, .update, .export, .upload], "Đang nhập dữ liệu cũ")
        model.isImporting = false
        model.updateInProgress = true
        try await pump(window)
        #expect(try enabled(window) == [.newBatch, .open, .update, .export, .upload], "Đang cập nhật")
        model.updateInProgress = false
    }

    @MainActor @Test func buttonsRunTheSameCommandsAndKeepTheSelection() async throws {
        let model = try await prepare()
        let drive = DriveManager.shared
        let updater = UpdateManager.shared
        // Miền UserDefaults của test helper dùng chung với test Codex nên không ghi đè. Chỉ bấm Cập nhật
        // khi feed rỗng hoặc trỏ tới file không tồn tại, lúc đó lượt kiểm dừng ngay, không đọc gói nào.
        let feed = updater.feedText.trimmingCharacters(in: .whitespaces)
        let feedIsHarmless = feed.isEmpty || URL(string: feed).map { $0.isFileURL && !FileManager.default.fileExists(atPath: $0.path) } ?? false
        try #require(feedIsHarmless)

        let batch = try await model.store.createBatch(name: "lo-gia-lenh")
        let page = PagePayload(jpeg: photo(), width: 600, height: 420)
        let caseID = try await model.store.commit(pages: [page], to: .newCase(batchID: batch.id)).caseID
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: nil, status: .missing)
        await model.reload()
        let selected = SidebarItem.batch(batch.id)
        model.selection = selected
        // Không để nút chạm Keychain hay mạng: kết nối giả báo chưa cấu hình.
        var connectionChecks = 0
        drive.backend = DriveBackend(isConfigured: { connectionChecks += 1; return false }, isSignedIn: { false }, account: { nil },
                                     verify: { _, _ in throw DriveError.network }, pick: { _ in throw DriveError.network },
                                     signIn: { throw DriveError.network }, clearSession: {}, upload: { _, _ in throw DriveError.network })
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        // Thiếu tên là lý do thật: báo ngay, không đòi xuất.
        try await click(.upload, window)
        #expect(model.alert?.title.hasPrefix("Chưa tải được lô") == true)
        let beforeReview = try await model.store.batch(batch.id)
        let sheet = try #require(window.attachedSheet?.contentView)
        let review = try #require(views(NSButton.self, in: sheet).first { $0.title == "Mở hồ sơ cần xử lý" })
        review.performClick(nil)
        try await pump(window)
        #expect(model.selectedCase == caseID && model.viewedKind == .gcn)
        #expect(model.alert == nil && !drive.isUploading && drive.draft == nil)
        #expect(connectionChecks == 0 && !model.isExporting)
        #expect(try await model.store.batch(batch.id) == beforeReview)

        // Nút tắt không chạy lệnh: nếu chạy, lệnh sẽ báo lỗi bằng alert.
        model.isExporting = true
        try await pump(window)
        try await click(.export, window)
        #expect(model.alert == nil, "Xuất lô chạy dù đang xuất")
        model.isExporting = false
        drive.isUploading = true
        try await pump(window)
        try await click(.export, window)
        #expect(model.alert == nil, "Xuất lô chạy dù đang tải lên")
        drive.isUploading = false
        try await pump(window)

        // Xuất lô bị chặn vì thiếu tên: tới đúng lệnh, không ghi gì, không mở Finder.
        try await click(.export, window)
        #expect(model.alert?.title.hasPrefix("Chưa xuất được lô") == true)
        #expect(model.selection == selected)
        #expect(model.currentBatch?.exportedAt == nil)
        model.alert = nil

        // Lô hợp lệ đi tới bước kết nối, không cần xuất trước.
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 01234567"), status: .confirmed)
        await model.reload()
        try await pump(window)
        try await click(.upload, window)
        #expect(model.alert?.title == "Chưa kết nối Google Drive")
        #expect(connectionChecks == 1)
        #expect(!drive.isUploading)
        #expect(model.selection == selected)
        model.alert = nil
        // Alert là sheet của cửa sổ, chưa đóng xong thì cửa sổ còn chặn chuột.
        try await pump(window)

        try await click(.update, window)
        #expect(updater.sheet != nil)
        #expect(model.selection == selected)
        updater.sheet = nil
        try await pump(window)

        let count = model.batches.count
        try await click(.newBatch, window)
        for _ in 0..<100 where model.batches.count == count { try await Task.sleep(for: .milliseconds(10)) }
        #expect(model.batches.count == count + 1)
        #expect(model.selection != selected, "Lô mới vẫn tự chọn lô vừa tạo")
    }

    /// Đường kẻ trên thanh đáy của một cột, tính bằng pt từ đáy cửa sổ. Sát mép cột không có nút hay chữ,
    /// nên điểm đổi màu đầu tiên tính từ đáy chính là đường kẻ.
    @MainActor private func bottomLine(column: Int, _ window: NSWindow, _ image: NSBitmapImageRep) throws -> CGFloat {
        // Thanh bên nổi đè lên cột giữa: cột giữa bắt đầu từ 0, phần thấy được bắt đầu sau thanh bên.
        let view = try splitView(window).arrangedSubviews[column]
        let left = max(view.convert(view.bounds, to: nil).minX, try sidebarWidth(window))
        let x = Int((left + 4) * CGFloat(image.pixelsWide) / window.frame.width)
        let scale = CGFloat(image.pixelsHigh) / window.frame.height
        let base = try gray(image, x: x, y: image.pixelsHigh - 6)
        for fromBottom in 6..<Int(160 * scale) {
            if abs(try gray(image, x: x, y: image.pixelsHigh - 1 - fromBottom) - base) > 0.03 { return CGFloat(fromBottom) / scale }
        }
        struct NoLine: Error {}
        throw NoLine()
    }

    @MainActor private func expectBottomBarsLineUp(_ window: NSWindow, _ note: String) async throws {
        for _ in 0..<100 {
            try await pump(window, ticks: 5)
            if hasClass("PDFView", in: try #require(window.contentView)) { break }
        }
        try await pump(window)
        try save(window, note)
        let image = try bitmap(window)
        let middle = try bottomLine(column: 1, window, image), detail = try bottomLine(column: 2, window, image)
        #expect(abs(middle - detail) < 1, "\(note): cột giữa \(middle), cột xem \(detail)")
    }

    @MainActor @Test(arguments: [(CGFloat(1180), CGFloat(620)), (1280, 780), (1600, 900)])
    func bottomBarsLineUpOnOneBatch(width: CGFloat, height: CGFloat) async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "lo-gia-day-\(Int(width))")
        let page = PagePayload(jpeg: photo(), width: 600, height: 420)
        var caseID: UUID?
        for number in 1...3 {
            let id = try await model.store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
            _ = try await model.store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 0000000\(number)"), status: .confirmed)
            caseID = id
        }
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = caseID
        let window = try await openWindow(model, width: width, height: height)
        defer { window.orderOut(nil) }
        try await expectBottomBarsLineUp(window, "day-mot-lo-\(Int(width))")
    }

    @MainActor @Test func bottomBarsLineUpWhenADayHasTwoBatches() async throws {
        let model = try await prepare()
        let morning = try await model.store.createBatch(name: "2.3.26am")
        _ = try await model.store.createBatch(name: "2.3.26pm")
        let page = PagePayload(jpeg: photo(), width: 600, height: 420)
        let caseID = try await model.store.commit(pages: [page], to: .newCase(batchID: morning.id)).caseID
        await model.reload()
        model.selection = .batch(morning.id)
        model.selectedCase = caseID
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await expectBottomBarsLineUp(window, "day-hai-lo")
    }

    @MainActor @Test func bottomBarsLineUpOnAnOpenedLot() async throws {
        let model = try await prepare()
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let folder = URL(fileURLWithPath: root).appendingPathComponent("lo-gia-mo")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        // Hai trang để có thanh chuyển trang.
        let url = folder.appendingPathComponent("AB01234567-GCN.pdf") as CFURL
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        let pdf = try #require(CGContext(url, mediaBox: &box, nil))
        for _ in 0..<2 { pdf.beginPDFPage(nil); pdf.endPDFPage() }
        pdf.closePDF()
        model.open([folder])
        for _ in 0..<300 where model.selection != .report(folder) { try await Task.sleep(for: .milliseconds(10)) }
        model.selectedReportCase = try #require(model.currentLot?.report.cases.first?.id)
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await expectBottomBarsLineUp(window, "day-lo-da-mo")
    }
}
