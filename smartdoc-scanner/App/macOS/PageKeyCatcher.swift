import AppKit
import SmartDocCore
import SwiftUI

/// Phím mũi tên lật trang ở cửa sổ chính, liền cả hồ sơ như ‹ ›: trái/phải luôn, lên/xuống trừ khi danh sách hồ sơ
/// đang nhận phím (lên/xuống của nó là đổi hồ sơ). Không nhận khi đang gõ (ô seri, ô tìm), có phím bổ trợ, hay cửa sổ
/// có sheet. Cách làm giống `DeskKeyCatcher`; bảng quyết định là `PageKey` để kiểm được mọi nhánh.
struct PageKeyCatcher: NSViewRepresentable {
    let onStep: (Int) -> Void

    final class Coordinator {
        var monitor: Any?
        var onStep: (Int) -> Void = { _ in }
        deinit { if let monitor { NSEvent.removeMonitor(monitor) } }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        let coordinator = context.coordinator
        coordinator.onStep = onStep
        coordinator.monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak view, weak coordinator] event in
            guard let view, let coordinator, let window = view.window else { return event }
            let active = event.window === window && window.isKeyWindow && window.attachedSheet == nil && NSApp.isActive
            let modifiers = event.modifierFlags.intersection([.command, .control, .option, .shift])
            let responder = window.firstResponder
            switch PageKey.decide(keyCode: event.keyCode, hasModifiers: !modifiers.isEmpty, windowActive: active,
                                  isEnteringText: responder is NSText, inList: responder is NSTableView) {
            case .previous:
                coordinator.onStep(-1)
                return nil
            case .next:
                coordinator.onStep(1)
                return nil
            case .pass:
                return event
            }
        }
        return view
    }

    func updateNSView(_ view: NSView, context: Context) { context.coordinator.onStep = onStep }
}
