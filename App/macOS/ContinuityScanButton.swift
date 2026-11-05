import AppKit
import SmartDocCore
import SwiftUI

/// Nút mở menu Continuity Camera. iPhone chỉ làm camera; không cần cài app.
///
/// AppKit thay `importFromDeviceIdentifier` bằng các lựa chọn của iPhone và gọi
/// `readSelection(from:)` trên responder này khi người dùng nhấn Lưu trên iPhone.
final class ContinuityButton: NSButton, NSServicesMenuRequestor {
    var onReceive: ((NSPasteboard) -> Bool)?

    override var acceptsFirstResponder: Bool { true }

    override func validRequestor(forSendType sendType: NSPasteboard.PasteboardType?,
                                 returnType: NSPasteboard.PasteboardType?) -> Any? {
        if let returnType, ScanImport.pasteboardTypes.contains(returnType) || NSImage.imageTypes.contains(returnType.rawValue) {
            return self
        }
        return super.validRequestor(forSendType: sendType, returnType: returnType)
    }

    func readSelection(from pasteboard: NSPasteboard) -> Bool {
        onReceive?(pasteboard) ?? false
    }

    @objc func showDeviceMenu() {
        window?.makeFirstResponder(self)
        let menu = NSMenu()
        let item = NSMenuItem(title: "Quét từ iPhone", action: nil, keyEquivalent: "")
        item.identifier = NSMenuItem.importFromDeviceIdentifier
        menu.addItem(item)
        menu.delegate = ContinuityMenu.shared
        if let event = NSApp.currentEvent {
            NSMenu.popUpContextMenu(menu, with: event, for: self)
        }
        ContinuityMenu.log("sau-popup", menu)
    }
}

/// Mục Continuity Camera trong menu chính. AppKit mở rộng mục này lúc menu được mở.
final class ContinuityMenu: NSObject, NSMenuDelegate {
    static let shared = ContinuityMenu()

    static func log(_ tag: String, _ menu: NSMenu) {
        guard ProcessInfo.processInfo.environment["SMARTDOC_DIAG"] != nil else { return }
        let items = menu.items.map { item -> String in
            let subs = item.submenu?.items.map { "\($0.title)[\($0.isEnabled),\($0.action.map { NSStringFromSelector($0) } ?? "-")]" } ?? []
            return "\(item.title)|id=\(item.identifier?.rawValue ?? "-")|on=\(item.isEnabled)|subs=\(subs)"
        }
        FileHandle.standardError.write(Data("[diag] \(tag): \(items)\n".utf8))
    }

    func menuWillOpen(_ menu: NSMenu) { Self.log("mo-menu", menu) }
    func menuNeedsUpdate(_ menu: NSMenu) { Self.log("cap-nhat", menu) }

    /// SwiftUI dựng lại menu chính nhiều lần, nên kiểm tra lại mỗi khi app cập nhật.
    static func keepInstalled() {
        NotificationCenter.default.addObserver(forName: NSApplication.didUpdateNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { install() }
        }
    }

    @MainActor private static func install() {
        guard let file = NSApp.mainMenu?.items.compactMap(\.submenu).first(where: { $0.items.contains { $0.title == "Lô mới" } }) else { return }
        guard file.item(withIdentifier: NSMenuItem.importFromDeviceIdentifier) == nil else { return }
        let item = NSMenuItem(title: "Quét từ iPhone", action: nil, keyEquivalent: "")
        item.identifier = NSMenuItem.importFromDeviceIdentifier
        file.insertItem(item, at: 3)
        file.delegate = shared
        log("cai-menu-chinh", file)
    }
}

extension NSMenu {
    func item(withIdentifier identifier: NSUserInterfaceItemIdentifier) -> NSMenuItem? {
        items.first { $0.identifier == identifier }
    }
}

struct ContinuityScanButton: NSViewRepresentable {
    let title: String
    let symbol: String
    let prominent: Bool
    let onReceive: (NSPasteboard) -> Bool

    func makeNSView(context: Context) -> ContinuityButton {
        let button = ContinuityButton()
        button.bezelStyle = .push
        button.controlSize = .large
        button.imagePosition = .imageLeading
        button.target = button
        button.action = #selector(ContinuityButton.showDeviceMenu)
        update(button)
        return button
    }

    func updateNSView(_ button: ContinuityButton, context: Context) { update(button) }

    private func update(_ button: ContinuityButton) {
        button.title = title
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: title)
        button.keyEquivalent = prominent ? "\r" : ""
        button.onReceive = onReceive
        button.setAccessibilityLabel(title)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView: ContinuityButton, context: Context) -> CGSize? {
        nsView.intrinsicContentSize
    }
}
