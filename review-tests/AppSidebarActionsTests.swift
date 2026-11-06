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
/// Trong tiến trình test SwiftUI không dựng cây trợ năng, nên trạng thái nút đọc từ pixel và hành vi.
///
/// Chỉ bấm các đường dừng ở alert hoặc feed không tồn tại. Không bấm Mở lô (mở NSOpenPanel), không
/// xuất thành công (Finder nhảy lên trước), không tới bước tải của Drive.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

private enum Row: Int, CaseIterable {
    case newBatch, open, importOld, export, upload, update
}

@Suite(.serialized) struct AppSidebarActionsTests {
    private static let moved = ["Mở lô", "Xuất lô", "Tải lên Drive", "Cập nhật"]
    private static let toggle = "toggleSidebar"
    private static let bottomPadding: CGFloat = 10
    private static let spacing: CGFloat = 6

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<300 { if !model.isReceiving { break }; try await Task.sleep(for: .milliseconds(10)) }
        return model
    }

    @MainActor private func openWindow(_ model: AppModel, sidebar: CGFloat? = nil, width: CGFloat = 1180) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: width, height: 620)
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

    @MainActor private func list(_ window: NSWindow) throws -> NSScrollView {
        let content = try #require(window.contentView)
        let width = try sidebarWidth(window)
        return try #require(views(NSScrollView.self, in: content).first { scroll in
            scroll.convert(scroll.bounds, to: nil).midX < width && String(describing: type(of: scroll)).contains("List")
        })
    }

    /// Kích thước lý tưởng: hẹp hơn mức này thì chữ bị cắt.
    @MainActor private func idealSize(_ model: AppModel) -> NSSize {
        let view = SidebarActions().fixedSize()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
        return NSHostingController(rootView: view).sizeThatFits(in: NSSize(width: 4000, height: 4000))
    }

    @MainActor private func rowHeight(_ model: AppModel) -> CGFloat {
        let count = CGFloat(Row.allCases.count)
        return (idealSize(model).height - 2 * Self.bottomPadding - (count - 1) * Self.spacing) / count
    }

    /// Khung của một nút trong cửa sổ, gốc dưới trái. Các hàng cao bằng nhau, sát đáy cột.
    @MainActor private func frame(of row: Row, _ window: NSWindow, _ model: AppModel) throws -> CGRect {
        let height = rowHeight(model)
        let fromBottom = CGFloat(Row.allCases.count - 1 - row.rawValue)
        return CGRect(x: Self.bottomPadding, y: Self.bottomPadding + fromBottom * (height + Self.spacing),
                      width: try sidebarWidth(window) - 2 * Self.bottomPadding, height: height)
    }

    @MainActor private func click(_ row: Row, _ window: NSWindow, _ model: AppModel) async throws {
        let target = try frame(of: row, window, model)
        let point = CGPoint(x: target.midX, y: target.midY)
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            let event = try #require(NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                        windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
                                                        pressure: type == .leftMouseDown ? 1 : 0))
            window.sendEvent(event)
        }
        try await pump(window, ticks: 10)
    }

    @MainActor private func bitmap(_ window: NSWindow) throws -> NSBitmapImageRep {
        let view = try #require(window.contentView)
        let image = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: image)
        return image
    }

    /// Độ tối nhất của chữ trong nút, 0 là đen, 1 là trắng. Nút tắt có chữ xám nhạt.
    @MainActor private func ink(_ row: Row, _ window: NSWindow, _ model: AppModel, _ image: NSBitmapImageRep) throws -> CGFloat {
        let target = try frame(of: row, window, model)
        let scaleX = CGFloat(image.pixelsWide) / window.frame.width, scaleY = CGFloat(image.pixelsHigh) / window.frame.height
        var darkest: CGFloat = 1
        for x in stride(from: Int(target.minX * scaleX) + 8, to: Int(target.maxX * scaleX) - 8, by: 1) {
            for y in stride(from: Int((window.frame.height - target.maxY) * scaleY) + 4, to: Int((window.frame.height - target.minY) * scaleY) - 4, by: 1) {
                if let color = image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) { darkest = min(darkest, color.brightnessComponent) }
            }
        }
        return darkest
    }

    @MainActor private func enabledRows(_ window: NSWindow, _ model: AppModel) throws -> Set<Row> {
        let image = try bitmap(window)
        return Set(try Row.allCases.filter { try ink($0, window, model, image) < 0.45 })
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

    /// Có SMARTDOC_SHOT_DIR thì lưu ảnh để đối chiếu. `cacheDisplay` không chụp hàng của danh sách
    /// trong thanh bên, cả ở bản cũ, nên ảnh thấy danh sách trống dù bảng có đủ hàng.
    @MainActor private func save(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        let view = try #require(window.contentView?.superview)
        let image = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: image)
        try #require(image.representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }

    @MainActor @Test(arguments: [(CGFloat(1180), CGFloat(170)), (1180, 200), (1280, 170), (1280, 200), (1600, 170), (1600, 200)])
    func toolbarShowsTheSidebarToggleAndNothingOverflows(width: CGFloat, sidebar: CGFloat) async throws {
        let model = try await prepare()
        let window = try await openWindow(model, sidebar: sidebar, width: width)
        defer { window.orderOut(nil) }
        try save(window, "cua-so-\(Int(width))-thanh-ben-\(Int(sidebar))")
        let toolbar = try #require(window.toolbar)
        let frameView = try #require(window.contentView?.superview)
        #expect(toolbar.items.contains { $0.itemIdentifier.rawValue.hasSuffix(Self.toggle) }, "Mất nút hệ thống mở lại thanh bên")
        #expect(toolbar.visibleItems?.contains { $0.itemIdentifier.rawValue.hasSuffix(Self.toggle) } == true, "Nút thanh bên bị đẩy vào »")
        for title in Self.moved {
            #expect(!toolbar.items.contains { $0.label == title }, "Toolbar còn \(title)")
        }
        #expect(!hasClass("NSToolbarClippedItemsIndicator", in: frameView), "Toolbar vẫn có nút »")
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

    @MainActor @Test(arguments: [CGFloat(170), 185, 200])
    func actionsFitAndStayOutOfTheListAtMinimumHeight(width: CGFloat) async throws {
        let model = try await prepare()
        // Danh sách phải dài hơn cột để chứng minh nút không cuộn theo.
        if model.batches.count < 40 {
            for index in model.batches.count..<40 { _ = try await model.store.createBatch(name: "lo-gia-\(index)") }
            await model.reload()
        }
        model.selection = model.batches.first.map { .batch($0.id) }
        let window = try await openWindow(model, sidebar: width)
        defer { window.orderOut(nil) }
        let actual = try sidebarWidth(window)
        #expect(abs(actual - width) <= 1, "Cột trái đang rộng \(actual)")
        #expect(window.frame.height == 620)

        let ideal = idealSize(model)
        #expect(ideal.width <= width, "Cần \(ideal.width) pt, chữ sẽ bị cắt ở \(width) pt")
        #expect(rowHeight(model) >= 24, "Nút cao \(rowHeight(model)), khó bấm")

        let scroll = try list(window)
        let listFrame = scroll.convert(scroll.bounds, to: nil)
        #expect(abs(listFrame.minY - ideal.height) <= 1.5, "Vùng nút và danh sách phải nối tiếp nhau, list \(listFrame.minY), nút \(ideal.height)")
        let usable = listFrame.height - scroll.contentInsets.top
        #expect(usable >= 300, "Còn \(usable) pt cho danh sách ở chiều cao tối thiểu")

        let table = try #require(scroll.documentView as? NSTableView)
        #expect(table.frame.height > scroll.contentView.bounds.height, "Danh sách chưa đủ dài để thử cuộn")
        let image = try bitmap(window)
        let before = try Row.allCases.map { try ink($0, window, model, image) }
        table.scrollRowToVisible(table.numberOfRows - 1)
        try await pump(window)
        #expect(scroll.convert(scroll.bounds, to: nil) == listFrame, "Danh sách đổi khung khi cuộn")
        // Hàng cuối đọc được trọn vẹn phía trên vùng nút.
        let last = table.rect(ofRow: table.numberOfRows - 1)
        #expect(table.visibleRect.contains(last))
        let scrolled = try bitmap(window)
        #expect(try Row.allCases.map { try ink($0, window, model, scrolled) } == before, "Nút đổi khi cuộn danh sách")
    }

    @MainActor @Test func guardsMatchTheOldToolbar() async throws {
        let model = try await prepare()
        let drive = DriveManager.shared
        let batch = try await model.store.createBatch(name: "lo-gia-guard")
        await model.reload()
        model.selection = nil
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }

        let always: Set<Row> = [.newBatch, .open, .importOld, .update]
        func expectEnabled(_ extra: Set<Row>, _ note: Comment) async throws {
            try await pump(window)
            #expect(try enabledRows(window, model) == always.union(extra), note)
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
        #expect(try enabledRows(window, model) == [.newBatch, .open, .update, .export, .upload], "Đang nhập dữ liệu cũ")
        model.isImporting = false
        model.updateInProgress = true
        try await pump(window)
        #expect(try enabledRows(window, model) == [.newBatch, .open, .update, .export, .upload], "Đang cập nhật")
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
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)

        // Không để nút chạm Keychain hay mạng: kết nối giả báo chưa cấu hình.
        drive.backend = DriveBackend(isConfigured: { false }, isSignedIn: { false }, account: { nil },
                                     verify: { _, _ in throw DriveError.network }, pick: { _ in throw DriveError.network },
                                     signIn: { throw DriveError.network }, clearSession: {}, upload: { _, _ in throw DriveError.network })
        // Thiếu tên là lý do thật: báo ngay, không đòi xuất.
        try await click(.upload, window, model)
        #expect(model.alert?.title.hasPrefix("Chưa tải được lô") == true)
        model.alert = nil
        try await pump(window)

        // Nút tắt không chạy lệnh: nếu chạy, lệnh sẽ báo lỗi bằng alert.
        model.isExporting = true
        try await pump(window)
        try await click(.export, window, model)
        #expect(model.alert == nil, "Xuất lô chạy dù đang xuất")
        model.isExporting = false
        drive.isUploading = true
        try await pump(window)
        try await click(.export, window, model)
        #expect(model.alert == nil, "Xuất lô chạy dù đang tải lên")
        drive.isUploading = false
        try await pump(window)

        // Xuất lô bị chặn vì thiếu tên: tới đúng lệnh, không ghi gì, không mở Finder.
        try await click(.export, window, model)
        #expect(model.alert?.title.hasPrefix("Chưa xuất được lô") == true)
        #expect(model.selection == selected)
        #expect(model.currentBatch?.exportedAt == nil)
        model.alert = nil

        // Lô hợp lệ đi tới bước kết nối, không cần xuất trước.
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 01234567"), status: .confirmed)
        await model.reload()
        try await pump(window)
        try await click(.upload, window, model)
        #expect(model.alert?.title == "Chưa kết nối Google Drive")
        #expect(!drive.isUploading)
        #expect(model.selection == selected)
        model.alert = nil
        // Alert là sheet của cửa sổ, chưa đóng xong thì cửa sổ còn chặn chuột.
        try await pump(window)

        try await click(.update, window, model)
        #expect(updater.sheet != nil)
        #expect(model.selection == selected)
        updater.sheet = nil
        try await pump(window)

        let count = model.batches.count
        try await click(.newBatch, window, model)
        for _ in 0..<100 where model.batches.count == count { try await Task.sleep(for: .milliseconds(10)) }
        #expect(model.batches.count == count + 1)
        #expect(model.selection != selected, "Lô mới vẫn tự chọn lô vừa tạo")
    }
}
