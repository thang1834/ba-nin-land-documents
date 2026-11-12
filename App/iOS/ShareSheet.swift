import SwiftUI
import UIKit

extension View {
    /// Mở bảng chia sẻ của hệ thống cho `url` khi nó khác nil; đóng bảng (chia sẻ xong hay bỏ) thì đặt lại nil.
    func shareSheet(url: Binding<URL?>) -> some View {
        background(ShareSheet(url: url).frame(width: 0, height: 0).accessibilityHidden(true))
    }
}

/// Bảng chia sẻ của hệ thống (UIActivityViewController) do UIKit trình bày, nên trông đúng như mọi app khác.
///
/// Trình bày từ controller trên cùng của cửa sổ. Hộp hỏi vừa bấm (ví dụ "Vẫn xuất") có thể còn đang đóng, lúc ấy UIKit bỏ
/// qua lệnh trình bày, nên chờ đóng xong rồi mới mở.
struct ShareSheet: UIViewControllerRepresentable {
    @Binding var url: URL?

    func makeCoordinator() -> Coordinator { Coordinator(url: $url) }

    func makeUIViewController(context: Context) -> UIViewController {
        let host = UIViewController()
        host.view.isUserInteractionEnabled = false
        return host
    }

    func updateUIViewController(_ host: UIViewController, context: Context) {
        let coordinator = context.coordinator
        coordinator.url = $url
        guard let url, coordinator.shown != url else { return }
        coordinator.shown = url
        let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        sheet.completionWithItemsHandler = { [weak coordinator] _, _, _, _ in coordinator?.finish() }
        sheet.popoverPresentationController?.sourceView = host.view
        coordinator.present(sheet, from: host, attempts: 20)
    }

    @MainActor
    final class Coordinator {
        var url: Binding<URL?>
        /// File đang có bảng mở (hay đang chờ mở), để lần cập nhật sau không mở thêm bảng thứ hai.
        var shown: URL?

        init(url: Binding<URL?>) { self.url = url }

        func present(_ sheet: UIViewController, from host: UIViewController, attempts: Int) {
            guard let window = host.view.window, var top = window.rootViewController else {
                finish()
                return
            }
            while let next = top.presentedViewController, !next.isBeingDismissed { top = next }
            let busy = top.presentedViewController != nil || top.transitionCoordinator != nil
            guard busy else {
                top.present(sheet, animated: true)
                return
            }
            guard attempts > 0 else {
                finish()
                return
            }
            Task { @MainActor [weak self, weak host] in
                try? await Task.sleep(for: .milliseconds(150))
                guard let self, let host else { return }
                present(sheet, from: host, attempts: attempts - 1)
            }
        }

        func finish() {
            shown = nil
            if url.wrappedValue != nil { url.wrappedValue = nil }
        }
    }
}
