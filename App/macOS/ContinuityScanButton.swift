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

    @objc func showDeviceMenu() {
        onOpen?()
        window?.makeFirstResponder(self)
        // Giữ Option để xem đủ danh sách thay vì vào thẳng máy quét.
        ContinuityMenu.shared.present(from: self, autoScan: !NSEvent.modifierFlags.contains(.option))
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

    /// Các mục AppKit sinh ra cho từng thiết bị, theo thứ tự Take Photo, Scan Documents, Add Sketch.
    private func scanEntry() -> (NSMenu, Int)? {
        guard let sub = menu.items.first?.submenu else { return nil }
        let actions = sub.items.enumerated().filter { $0.element.action == NSSelectorFromString("importFromDevice:") }
        // Nhiều thiết bị thì để người dùng tự chọn.
        guard actions.count == 3 else { return nil }
        let (index, item) = actions[1]
        let title = item.title.lowercased()
        guard title.contains("scan") || title.contains("quét") else { return nil }
        return (sub, index)
    }

    /// Một thiết bị thì vào thẳng máy quét; không thì để menu mở cho người dùng chọn.
    func present(from view: NSView, autoScan: Bool) {
        var chosen: (NSMenu, Int)?
        if autoScan {
            var ticks = 0
            let timer = Timer(timeInterval: 0.05, repeats: true) { timer in
                MainActor.assumeIsolated {
                    ticks += 1
                    if let entry = self.scanEntry() {
                        chosen = entry
                        timer.invalidate()
                        self.menu.cancelTracking()
                    } else if ticks > 30 {
                        timer.invalidate()
                    }
                }
            }
            RunLoop.main.add(timer, forMode: .common)
        }
        menu.popUp(positioning: nil, at: NSPoint(x: 0, y: view.bounds.height + 6), in: view)
        Self.log("dong menu", menu)
        if let (sub, index) = chosen {
            Self.note("vao thang quet tai lieu")
            sub.performActionForItem(at: index)
        }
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
    /// Chỉ biểu tượng, cỡ theo `controlSize` của SwiftUI, đứng cùng hàng với nút SwiftUI thường (sheet Đọc phiếu). `title`
    /// thành nhãn trợ năng.
    var iconOnly = false

    func makeNSView(context: Context) -> ContinuityButton {
        let button = ContinuityButton(frame: .zero)
        ScanButtonStyle.apply(to: button)
        button.target = button
        button.action = #selector(ContinuityButton.showDeviceMenu)
        update(button)
        return button
    }

    func updateNSView(_ button: ContinuityButton, context: Context) {
        update(button)
        button.isEnabled = context.environment.isEnabled
        if iconOnly { button.controlSize = Self.appKitSize(context.environment.controlSize) }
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
        if iconOnly { button.imagePosition = .imageOnly }
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: title)
        button.keyEquivalent = prominent ? "\r" : ""
        button.onReceive = onReceive
        button.onOpen = onOpen
        button.setAccessibilityLabel(title)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView: ContinuityButton, context: Context) -> CGSize? {
        if iconOnly {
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
