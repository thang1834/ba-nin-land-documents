import AppKit
import PencilKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Ảnh chữ ký trong một pasteboard: bản phác thảo iPhone gửi về qua Continuity, ảnh hay PDF kéo thả, chép rồi dán.
enum SignaturePasteboard {
    /// Kiểu dữ liệu đọc thẳng, theo thứ tự ưu tiên: PDF trước (bản phác thảo dạng vector, dựng lại nét mịn), rồi ảnh.
    static let types: [NSPasteboard.PasteboardType] = [
        .pdf, .png, .tiff,
        NSPasteboard.PasteboardType(UTType.jpeg.identifier),
        NSPasteboard.PasteboardType(UTType.heic.identifier),
    ]

    /// Kéo thả nhận cả file từ Finder.
    static let dragTypes: [NSPasteboard.PasteboardType] = [.fileURL] + types

    private static let fileOptions: [NSPasteboard.ReadingOptionKey: Any] = [
        .urlReadingFileURLsOnly: true,
        .urlReadingContentsConformToTypes: [UTType.image.identifier, UTType.pdf.identifier],
    ]

    /// Bản phác thảo của iPhone gửi kèm các nét (PencilKit) bên cạnh ảnh PNG.
    static let drawing = NSPasteboard.PasteboardType(PKAppleDrawingTypeIdentifier as String)

    /// Bản phác thảo có nét thì dựng từ nét, đã quay về đúng chiều giấy (người ký cầm iPhone ngang hay dọc đều được). File
    /// ảnh hay PDF đứng trước dữ liệu ảnh: chép một file trong Finder thì pasteboard có cả biểu tượng của file dạng TIFF,
    /// đọc nhầm là ký thành biểu tượng.
    static func data(from pasteboard: NSPasteboard) -> Data? {
        if let ink = pasteboard.data(forType: drawing), let png = upright(drawing: ink) { return png }
        if let url = (pasteboard.readObjects(forClasses: [NSURL.self], options: fileOptions) as? [URL])?.first {
            return try? Data(contentsOf: url)
        }
        for type in types {
            if let data = pasteboard.data(forType: type), !data.isEmpty { return data }
        }
        return nil
    }

    /// Cạnh dài của ảnh dựng từ nét: như canvas trên điện thoại mật độ 3, đủ cho bản chuẩn hóa rộng 1200 px.
    static let drawingPixels: CGFloat = 2400

    /// Nét PencilKit (toạ độ y hướng xuống như iPhone) ra PNG nền trong suốt, quay theo hướng viết. nil khi không đọc
    /// được hay không có nét: dùng ảnh PNG đi kèm.
    static func upright(drawing data: Data) -> Data? {
        guard let drawing = try? PKDrawing(data: data), !drawing.strokes.isEmpty else { return nil }
        let strokes = drawing.strokes.map { stroke in
            stroke.path.interpolatedPoints(by: .distance(2)).map { $0.location.applying(stroke.transform) }
        }
        let turns = SignatureOrientation.quarterTurns(strokes: strokes)
        let turned = drawing.transformed(using: CGAffineTransform(rotationAngle: CGFloat(turns) * .pi / 2))
        let bounds = turned.bounds.insetBy(dx: -8, dy: -8)
        guard bounds.width > 0, bounds.height > 0 else { return nil }
        let scale = min(8, drawingPixels / max(bounds.width, bounds.height))
        let image = turned.image(from: bounds, scale: scale)
        guard let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff) else { return nil }
        return rep.representation(using: .png, properties: [:])
    }

    static func canRead(_ pasteboard: NSPasteboard) -> Bool {
        pasteboard.canReadObject(forClasses: [NSURL.self], options: fileOptions) || pasteboard.availableType(from: types) != nil
    }

    /// Mục "Thêm bản phác thảo" chỉ hiện khi responder nhận được ảnh hay PDF.
    static func accepts(_ type: NSPasteboard.PasteboardType) -> Bool {
        types.contains(type) || NSImage.imageTypes.contains(type.rawValue) || ScanImport.pasteboardTypes.contains(type)
    }
}

/// Vùng bấm phủ trên ô chữ ký của đơn. Ô trống: bấm là iPhone mở khung "Thêm bản phác thảo" (Continuity, không cần mã
/// QR hay chung mạng), ký xong bấm Xong là chữ ký vào đơn; giữ ⌥ khi bấm để chọn máy hay cách khác. Ô đã có chữ ký: bấm
/// hiện menu Ký lại / Chọn file / Dán / Bỏ. Chuột phải luôn có menu đó. Kéo thả hay dán ảnh, PDF chữ ký vào ô cũng được.
///
/// AppKit hỏi responder đang giữ bàn phím có nhận được ảnh không rồi gọi `readSelection(from:)` khi iPhone gửi về, nên
/// vùng này tự làm responder lúc bấm, như `ContinuityButton`.
final class SignatureTargetView: NSView, NSServicesMenuRequestor {
    var isEnabled = true
    var filled = false
    var onReceive: ((NSPasteboard) -> Bool)?
    var onPickFile: (() -> Void)?
    var onRemove: (() -> Void)?
    var onRotate: (() -> Void)?
    var onTargeted: ((Bool) -> Void)?

    // Nút × của ô đã có chữ ký là nút AppKit SwiftUI đặt trên vùng này nên tự nhận bấm (đo trên macOS 27); không cần
    // `hitTest` nhường góc.

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        registerForDraggedTypes(SignaturePasteboard.dragTypes)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    // Menu Continuity bật ra dưới ô như dưới nút quét.
    override var isFlipped: Bool { true }
    override var acceptsFirstResponder: Bool { true }

    // MARK: Continuity

    override func validRequestor(forSendType sendType: NSPasteboard.PasteboardType?,
                                 returnType: NSPasteboard.PasteboardType?) -> Any? {
        if sendType == nil, let returnType, SignaturePasteboard.accepts(returnType) { return self }
        return super.validRequestor(forSendType: sendType, returnType: returnType)
    }

    func readSelection(from pasteboard: NSPasteboard) -> Bool {
        // Kiểu dữ liệu iPhone trả cho bản phác thảo chưa thử trên máy thật: ghi lại để đọc khi cần.
        ContinuityMenu.note("nhan chu ky, kieu=\(pasteboard.types?.map(\.rawValue) ?? [])")
        return onReceive?(pasteboard) ?? false
    }

    /// `pick` (giữ ⌥): để menu mở cho người dùng chọn máy hay cách khác thay vì vào thẳng khung phác thảo.
    func sketch(pick: Bool = false) {
        guard isEnabled else { return }
        window?.makeFirstResponder(self)
        ContinuityMenu.shared.present(from: self, entry: pick ? nil : .sketch)
    }

    // MARK: Chuột

    override func mouseDown(with event: NSEvent) {
        guard isEnabled else { return }
        if filled {
            NSMenu.popUpContextMenu(actions(), with: event, for: self)
        } else {
            sketch(pick: event.modifierFlags.contains(.option))
        }
    }

    override func menu(for event: NSEvent) -> NSMenu? { isEnabled ? actions() : nil }

    /// Các cách lấy chữ ký cho ô này.
    func actions() -> NSMenu {
        let menu = NSMenu()
        menu.autoenablesItems = false
        menu.addItem(ClosureMenuItem(filled ? "Ký lại trên iPhone" : "Ký trên iPhone", symbol: "signature") { [weak self] in
            self?.sketch()
        })
        menu.addItem(ClosureMenuItem("Chọn file ảnh…", symbol: "folder") { [weak self] in self?.onPickFile?() })
        let paste = ClosureMenuItem("Dán ảnh chữ ký", symbol: "doc.on.clipboard") { [weak self] in
            _ = self?.onReceive?(.general)
        }
        paste.isEnabled = SignaturePasteboard.canRead(.general)
        menu.addItem(paste)
        if filled {
            menu.addItem(.separator())
            // Chữ ký vào nằm nghiêng (ảnh chọn từ file, ký ngắn quá không đoán được hướng): quay tay.
            menu.addItem(ClosureMenuItem("Xoay chữ ký 90°", symbol: "rotate.right") { [weak self] in self?.onRotate?() })
            menu.addItem(ClosureMenuItem("Bỏ chữ ký", symbol: "xmark.circle") { [weak self] in self?.onRemove?() })
        }
        return menu
    }

    // MARK: Kéo thả

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard isEnabled, SignaturePasteboard.canRead(sender.draggingPasteboard) else { return [] }
        onTargeted?(true)
        return .copy
    }

    override func draggingExited(_ sender: NSDraggingInfo?) { onTargeted?(false) }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        onTargeted?(false)
        guard isEnabled else { return false }
        return onReceive?(sender.draggingPasteboard) ?? false
    }

    override func concludeDragOperation(_ sender: NSDraggingInfo?) { onTargeted?(false) }

    // MARK: Trợ năng

    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .button }
    override func isAccessibilityEnabled() -> Bool { isEnabled }

    override func accessibilityPerformPress() -> Bool {
        guard isEnabled else { return false }
        if filled {
            actions().popUp(positioning: nil, at: NSPoint(x: 0, y: bounds.height + 6), in: self)
        } else {
            sketch()
        }
        return true
    }
}

/// Món menu chạy một closure, có biểu tượng SF Symbols.
final class ClosureMenuItem: NSMenuItem {
    private let handler: () -> Void

    init(_ title: String, symbol: String, handler: @escaping () -> Void) {
        self.handler = handler
        super.init(title: title, action: #selector(run), keyEquivalent: "")
        target = self
        image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
    }

    @available(*, unavailable)
    required init(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    @objc private func run() { handler() }
}

struct SignatureTarget: NSViewRepresentable {
    let filled: Bool
    let help: String
    let onReceive: (NSPasteboard) -> Bool
    let onPickFile: () -> Void
    let onRemove: () -> Void
    let onRotate: () -> Void
    /// Đang có ảnh kéo ngang qua ô: ô viền màu nhấn.
    @Binding var targeted: Bool

    func makeNSView(context: Context) -> SignatureTargetView {
        let view = SignatureTargetView(frame: .zero)
        update(view, context: context)
        return view
    }

    func updateNSView(_ view: SignatureTargetView, context: Context) { update(view, context: context) }

    private func update(_ view: SignatureTargetView, context: Context) {
        view.isEnabled = context.environment.isEnabled
        view.filled = filled
        view.toolTip = help
        view.setAccessibilityLabel(filled ? "Chữ ký" : "Ký tên")
        view.setAccessibilityHelp(help)
        view.onReceive = onReceive
        view.onPickFile = onPickFile
        view.onRemove = onRemove
        view.onRotate = onRotate
        let binding = $targeted
        view.onTargeted = { value in if binding.wrappedValue != value { binding.wrappedValue = value } }
    }
}
