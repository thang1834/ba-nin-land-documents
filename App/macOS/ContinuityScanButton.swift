import AppKit
import SmartDocCore
import SwiftUI

/// Bộ nhận bản quét. AppKit chỉ bật Continuity Camera cho `NSTextView`, nên dùng một text view
/// ẩn làm responder. App không hiển thị nội dung của nó; bản quét được lấy ra ngay.
final class ScanReceiverTextView: NSTextView, NSTextStorageDelegate {
    var onReceive: ((NSPasteboard) -> Bool)?
    var onFile: ((Data, String) -> Void)?

    override func validRequestor(forSendType sendType: NSPasteboard.PasteboardType?,
                                 returnType: NSPasteboard.PasteboardType?) -> Any? {
        if sendType == nil, let returnType, ScanImport.pasteboardTypes.contains(returnType) || NSImage.imageTypes.contains(returnType.rawValue) {
            return self
        }
        return super.validRequestor(forSendType: sendType, returnType: returnType)
    }

    func prepare() {
        isRichText = true
        importsGraphics = true
        allowsImageEditing = false
        isEditable = true
        isSelectable = true
        drawsBackground = false
        textStorage?.delegate = self
        setAccessibilityElement(false)
    }

    override func readSelection(from pboard: NSPasteboard) -> Bool {
        ContinuityMenu.note("readSelection types=\(pboard.types?.map(\.rawValue) ?? [])")
        return onReceive?(pboard) ?? false
    }

    override func readSelection(from pboard: NSPasteboard, type: NSPasteboard.PasteboardType) -> Bool {
        ContinuityMenu.note("readSelection type=\(type.rawValue)")
        return onReceive?(pboard) ?? false
    }

    /// Đường dự phòng: bản quét được chèn thành attachment.
    func textStorage(_ textStorage: NSTextStorage, didProcessEditing editedMask: NSTextStorageEditActions,
                     range editedRange: NSRange, changeInLength delta: Int) {
        guard editedMask.contains(.editedAttributes) || editedMask.contains(.editedCharacters), textStorage.length > 0 else { return }
        var found: [(Data, String)] = []
        textStorage.enumerateAttribute(.attachment, in: NSRange(location: 0, length: textStorage.length)) { value, _, _ in
            guard let attachment = value as? NSTextAttachment else { return }
            if let wrapper = attachment.fileWrapper, let data = wrapper.regularFileContents {
                found.append((data, wrapper.preferredFilename ?? "scan"))
            } else if let data = attachment.image?.tiffRepresentation {
                found.append((data, "scan.tiff"))
            }
        }
        ContinuityMenu.note("attachment \(found.map(\.0.count))")
        guard !found.isEmpty else { return }
        DispatchQueue.main.async { [weak self] in
            self?.textStorage?.setAttributedString(NSAttributedString())
            found.forEach { self?.onFile?($0.0, $0.1) }
        }
    }
}

/// Nút mở menu Continuity Camera. iPhone chỉ làm camera; không cần cài app.
final class ContinuityButton: NSButton {
    let receiver = ScanReceiverTextView(frame: NSRect(x: 0, y: 0, width: 4, height: 4))

    override init(frame: NSRect) {
        super.init(frame: frame)
        receiver.prepare()
        receiver.alphaValue = 0.01
        addSubview(receiver)
    }

    required init?(coder: NSCoder) { fatalError("Không dùng") }

    var onOpen: (() -> Void)?

    @objc func showDeviceMenu() {
        onOpen?()
        window?.makeFirstResponder(receiver)
        let menu = NSMenu()
        let item = NSMenuItem(title: "Quét từ iPhone", action: nil, keyEquivalent: "")
        item.identifier = NSMenuItem.importFromDeviceIdentifier
        menu.addItem(item)
        menu.delegate = ContinuityMenu.shared
        if let event = NSApp.currentEvent, event.type == .leftMouseUp || event.type == .leftMouseDown {
            NSMenu.popUpContextMenu(menu, with: event, for: receiver)
        } else {
            menu.popUp(positioning: nil, at: NSPoint(x: 0, y: bounds.height + 6), in: self)
        }
        ContinuityMenu.log("sau-popup", menu)
    }
}

/// Mục Continuity Camera trong menu chính. AppKit mở rộng mục này lúc menu được mở.
final class ContinuityMenu: NSObject, NSMenuDelegate {
    static let shared = ContinuityMenu()

    /// Nhật ký chẩn đoán Continuity Camera. Chỉ có kiểu dữ liệu và số lượng, không có nội dung hồ sơ.
    private static let logURL: URL = {
        let dir = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Logs/SmartDocScanner")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("continuity.log")
    }()

    static func note(_ text: String) {
        let line = Data("\(ISO8601DateFormatter().string(from: Date())) \(text)\n".utf8)
        if let handle = try? FileHandle(forWritingTo: logURL) {
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: line)
            try? handle.close()
        } else {
            try? line.write(to: logURL)
        }
    }

    static func log(_ tag: String, _ menu: NSMenu) {
        let items = menu.items.map { item in "\(item.identifier?.rawValue ?? "-")|on=\(item.isEnabled)|sub=\(item.submenu?.items.count ?? 0)" }
        note("\(tag): \(items)")
    }

    func menuWillOpen(_ menu: NSMenu) { Self.log("mo-menu", menu) }
    /// Thêm vào menu Tệp. SwiftUI có thể dựng lại menu, nên gọi lại mỗi khi app được kích hoạt.
    @MainActor static func install() {
        guard let file = NSApp.mainMenu?.items.compactMap(\.submenu).first(where: { $0.items.contains { $0.title == "Lô mới" } }) else { return }
        guard file.item(withIdentifier: NSMenuItem.importFromDeviceIdentifier) == nil else { return }
        let item = NSMenuItem(title: "Quét từ iPhone", action: nil, keyEquivalent: "")
        item.identifier = NSMenuItem.importFromDeviceIdentifier
        file.insertItem(item, at: min(3, file.numberOfItems))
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
    let onFile: (Data, String) -> Void
    let onOpen: () -> Void

    func makeNSView(context: Context) -> ContinuityButton {
        let button = ContinuityButton(frame: .zero)
        button.bezelStyle = .push
        button.controlSize = .large
        button.imagePosition = .imageLeading
        button.target = button
        button.action = #selector(ContinuityButton.showDeviceMenu)
        update(button)
        return button
    }

    func updateNSView(_ button: ContinuityButton, context: Context) {
        update(button)
        button.isEnabled = context.environment.isEnabled
    }

    private func update(_ button: ContinuityButton) {
        button.title = title
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: title)
        button.keyEquivalent = prominent ? "\r" : ""
        button.receiver.onReceive = onReceive
        button.receiver.onFile = onFile
        button.onOpen = onOpen
        button.setAccessibilityLabel(title)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView: ContinuityButton, context: Context) -> CGSize? {
        nsView.intrinsicContentSize
    }
}
