import AppKit
import SwiftUI

/// Ô tìm của khu Bản đồ, tự viết bằng `NSSearchField` thay cho `.searchable` của SwiftUI.
///
/// Với bộ gõ tiếng Việt Telex của macOS, chữ đang gõ là chữ đánh dấu (gạch chân) cho tới khi bấm cách; `.searchable` không
/// đưa chữ đánh dấu ra ngoài, và đúng lúc bấm cách chốt từ thì ô bị xoá trắng ("gõ Phan, cách phát là mất", 12/11/2026).
/// Ô này:
/// - không bao giờ ghi đè chữ trong ô khi ô đang được gõ: chữ trong ô (cả chữ đánh dấu) là chữ đúng, model đi theo nó
///   mỗi lần chữ đã chốt đổi (macOS không báo khi chữ đánh dấu đổi, nên kết quả cập nhật theo từng từ đã chốt);
/// - Enter mở kết quả đầu, ↓ xuống danh sách kết quả, Esc xoá chữ. Phím bộ gõ đang giữ (khi còn chữ đánh dấu) để bộ gõ xử lý.
struct MapSearchField: NSViewRepresentable {
    @Binding var text: String
    var prompt: String
    var focus: MapSearchFocus
    var onSubmit: () -> Void
    var onMoveDown: () -> Void

    final class Coordinator: NSObject, NSSearchFieldDelegate {
        var parent: MapSearchField

        init(_ parent: MapSearchField) { self.parent = parent }

        /// Chữ trong ô đổi (gõ, chữ đánh dấu của bộ gõ, dán, xoá): model lấy đúng chữ trong ô.
        func controlTextDidChange(_ notification: Notification) {
            guard let field = notification.object as? NSSearchField else { return }
            push(field.stringValue)
        }

        /// Nút xoá trong ô và Esc gửi action, không qua `controlTextDidChange`.
        @objc func changed(_ sender: NSSearchField) { push(sender.stringValue) }

        private func push(_ value: String) {
            if parent.text != value { parent.text = value }
        }

        func control(_ control: NSControl, textView: NSTextView, doCommandBy selector: Selector) -> Bool {
            // Bộ gõ còn giữ chữ: Enter, mũi tên là của bộ gõ (chốt từ, chọn gợi ý).
            guard !textView.hasMarkedText() else { return false }
            switch selector {
            case #selector(NSResponder.insertNewline(_:)):
                parent.onSubmit()
                return true
            case #selector(NSResponder.moveDown(_:)):
                parent.onMoveDown()
                return true
            default:
                return false
            }
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeNSView(context: Context) -> NSSearchField {
        let field = NSSearchField()
        field.placeholderString = prompt
        // Cỡ như ô tìm của thanh bên hệ thống.
        field.controlSize = .large
        field.font = .systemFont(ofSize: NSFont.systemFontSize(for: .large))
        field.delegate = context.coordinator
        field.target = context.coordinator
        field.action = #selector(Coordinator.changed(_:))
        field.sendsWholeSearchString = false
        field.sendsSearchStringImmediately = true
        field.stringValue = text
        field.setAccessibilityLabel(prompt)
        focus.field = field
        return field
    }

    func updateNSView(_ field: NSSearchField, context: Context) {
        context.coordinator.parent = self
        focus.field = field
        // Đang gõ trong ô: không đụng vào chữ, kể cả khi model chưa theo kịp (chữ đánh dấu của bộ gõ chưa chốt).
        if field.currentEditor() == nil, field.stringValue != text { field.stringValue = text }
    }
}

/// Đưa con trỏ vào ô tìm (⌘F) từ ngoài SwiftUI.
@MainActor
final class MapSearchFocus {
    fileprivate(set) weak var field: NSSearchField?

    func focus() {
        guard let field, let window = field.window else { return }
        window.makeFirstResponder(field)
        field.currentEditor()?.selectAll(nil)
    }
}
