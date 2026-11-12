import SwiftUI
import UIKit

extension View {
    /// Mở bảng chia sẻ của hệ thống cho `url` khi nó khác nil; đóng bảng (chia sẻ xong hay bỏ) thì đặt lại nil.
    func shareSheet(url: Binding<URL?>) -> some View {
        background(ShareSheet(url: url).frame(width: 0, height: 0).accessibilityHidden(true))
    }
}

/// Đưa `url` cho `SharePresenter`. Bảng mở từ cửa sổ đang hiện chứ không từ màn gắn nó, nên vẫn mở khi người dùng đã sang
/// tab khác hay màn khác trong lúc xuất.
struct ShareSheet: UIViewRepresentable {
    @Binding var url: URL?

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.isUserInteractionEnabled = false
        return view
    }

    func updateUIView(_ view: UIView, context: Context) {
        let coordinator = context.coordinator
        guard let url else {
            coordinator.asked = nil
            return
        }
        guard coordinator.asked != url else { return }
        coordinator.asked = url
        let binding = $url
        SharePresenter.shared.share(url) { [weak coordinator] in
            if coordinator?.asked == url { coordinator?.asked = nil }
            if binding.wrappedValue == url { binding.wrappedValue = nil }
        }
    }

    final class Coordinator {
        /// File đã đưa đi chia sẻ, để lần cập nhật sau không xin mở thêm bảng thứ hai.
        var asked: URL?
    }
}

/// Bảng chia sẻ của hệ thống (UIActivityViewController) do UIKit trình bày từ controller trên cùng của cửa sổ đang hiện, nên
/// trông đúng như mọi app khác. Mỗi lúc một bảng; file xin sau chờ bảng trước đóng.
///
/// Hộp hỏi vừa bấm (ví dụ "Vẫn xuất") có thể còn đang đóng, lúc ấy UIKit bỏ qua lệnh trình bày, nên chờ đóng xong rồi mới mở.
/// App đang ở nền (khóa máy lúc xuất) thì mở khi app hiện lại. Không mở được thì nói bản xuất nằm đâu, không lặng lẽ bỏ.
@MainActor
final class SharePresenter {
    static let shared = SharePresenter()

    private struct Request {
        let url: URL
        var whenDone: [() -> Void]
    }

    /// Bảng đang mở hay đang chờ mở, rồi các file xin sau.
    private var queue: [Request] = []
    /// File vừa xuất mà chưa màn nào xin chia sẻ.
    private var expected: Set<URL> = []
    /// File đã tự mở bảng vì không màn nào xin: màn xin muộn (tab hiện lại) thì chỉ đặt lại, không mở lần hai.
    private var openedUnasked: Set<URL> = []
    private var activeObserver: NSObjectProtocol?

    /// Bản xuất vừa xong. Màn bấm Xuất thường xin chia sẻ ngay; màn ấy đã đóng (người dùng rời đi trong lúc xuất) thì sau
    /// một nhịp tự mở bảng.
    func expect(_ url: URL) {
        expected.insert(url)
        openedUnasked.remove(url)
        Task {
            try? await Task.sleep(for: .seconds(1))
            guard expected.remove(url) != nil else { return }
            openedUnasked.insert(url)
            share(url, done: nil)
        }
    }

    func share(_ url: URL, done: (() -> Void)?) {
        expected.remove(url)
        if let index = queue.firstIndex(where: { $0.url == url }) {
            if let done { queue[index].whenDone.append(done) }
            return
        }
        if done != nil, openedUnasked.remove(url) != nil {
            done?()
            return
        }
        queue.append(Request(url: url, whenDone: done.map { [$0] } ?? []))
        if queue.count == 1 { present(url, attempt: 0) }
    }

    private func present(_ url: URL, attempt: Int) {
        guard queue.first?.url == url else { return }
        guard UIApplication.shared.applicationState == .active else {
            presentWhenActive(url)
            return
        }
        // Controller trên cùng còn đang đóng một hộp, hay đang chuyển cảnh: UIKit sẽ bỏ qua lệnh trình bày.
        guard let top = Self.topController(), top.presentedViewController == nil, top.transitionCoordinator == nil else {
            guard attempt < 40 else {
                PhoneModel.shared.say("\(url.lastPathComponent) đã nằm trong app Tệp.")
                finish(url)
                return
            }
            Task {
                try? await Task.sleep(for: .milliseconds(150))
                present(url, attempt: attempt + 1)
            }
            return
        }
        let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        sheet.completionWithItemsHandler = { [weak self] _, _, _, _ in self?.finish(url) }
        if let popover = sheet.popoverPresentationController {
            popover.sourceView = top.view
            popover.sourceRect = CGRect(x: top.view.bounds.midX, y: top.view.bounds.midY, width: 0, height: 0)
            popover.permittedArrowDirections = []
        }
        top.present(sheet, animated: true)
    }

    private func presentWhenActive(_ url: URL) {
        guard activeObserver == nil else { return }
        activeObserver = NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification,
                                                                object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                if let observer = self.activeObserver { NotificationCenter.default.removeObserver(observer) }
                self.activeObserver = nil
                // Chờ cửa sổ hiện xong rồi mới mở.
                Task {
                    try? await Task.sleep(for: .milliseconds(300))
                    self.present(url, attempt: 0)
                }
            }
        }
    }

    private func finish(_ url: URL) {
        guard let index = queue.firstIndex(where: { $0.url == url }) else { return }
        let request = queue.remove(at: index)
        request.whenDone.forEach { $0() }
        if index == 0, let next = queue.first { present(next.url, attempt: 0) }
    }

    /// Controller trên cùng của cửa sổ đang hiện.
    private static func topController() -> UIViewController? {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        guard let scene = scenes.first(where: { $0.activationState == .foregroundActive }) ?? scenes.first,
              let window = scene.keyWindow ?? scene.windows.first,
              var top = window.rootViewController else { return nil }
        while let next = top.presentedViewController, !next.isBeingDismissed { top = next }
        return top
    }
}
