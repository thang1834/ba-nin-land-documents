import AuthenticationServices
import SmartDocCore
import UIKit

/// Trang đăng nhập Google trong trình duyệt của hệ thống (ASWebAuthenticationSession), không phải WebView: Google chặn
/// đăng nhập trong WebView nhúng.
///
/// Hai cách nhận kết quả, theo loại OAuth client:
/// - Client **iOS** (không có secret): Google chuyển về `com.googleusercontent.apps.<số>:/oauth2redirect`, phiên trình
///   duyệt tự bắt địa chỉ này rồi đóng. Đây là cách Google hướng dẫn cho app iPhone.
/// - Client **Desktop** dùng chung với bản Mac (có secret): Google chuyển về `http://127.0.0.1:<cổng>`. App mở cổng đó
///   trong lúc trang đăng nhập đang hiện (app vẫn ở trước), nhận mã bằng `LoopbackServer` như bản Mac rồi tự đóng trang.
@MainActor
enum DriveSignIn {
    /// Đúng một trang đăng nhập tại một thời điểm.
    private static var current: WebPage?

    /// Mở `url(redirectURI)` và chờ Google chuyển về. Trả các tham số trên địa chỉ chuyển về và chính địa chỉ đó (để đổi
    /// mã lấy token). Người dùng đóng trang thì ném `CancellationError`.
    static func authorize(oauth: GoogleOAuth, state: String,
                          url: (_ redirectURI: String) -> URL) async throws -> (items: [URLQueryItem], redirectURI: String) {
        current?.cancel()
        if oauth.clientSecret == nil {
            let scheme = reversedScheme(oauth.clientID)
            let redirect = scheme + ":/oauth2redirect"
            let page = WebPage()
            current = page
            defer { if current === page { current = nil } }
            let back = try await page.open(url(redirect), scheme: scheme)
            return (URLComponents(url: back, resolvingAgainstBaseURL: false)?.queryItems ?? [], redirect)
        }
        let server = try await LoopbackServer.start(expectedState: state)
        defer { server.stop() }
        let redirect = server.redirectURI
        let page = WebPage()
        current = page
        defer { if current === page { current = nil } }
        let target = url(redirect)
        let items = try await withThrowingTaskGroup(of: [URLQueryItem]?.self) { group in
            group.addTask { try await server.waitForCallback(timeout: 300) }
            group.addTask { @MainActor in
                // Không bao giờ có địa chỉ mang scheme này: trang chỉ đóng khi người dùng bấm Hủy hoặc app tự đóng.
                _ = try await page.open(target, scheme: "smartdoc-loopback")
                return nil
            }
            defer { group.cancelAll() }
            guard let first = try await group.next(), let items = first else { throw CancellationError() }
            return items
        }
        page.cancel()
        return (items, redirect)
    }

    /// Client iOS `123-abc.apps.googleusercontent.com` nhận kết quả ở scheme `com.googleusercontent.apps.123-abc`.
    static func reversedScheme(_ clientID: String) -> String {
        let suffix = ".apps.googleusercontent.com"
        let prefix = clientID.hasSuffix(suffix) ? String(clientID.dropLast(suffix.count)) : clientID
        return "com.googleusercontent.apps." + prefix
    }

    static func cancel() { current?.cancel() }
}

/// Một lần mở trang đăng nhập. Hủy Task cũng đóng trang.
@MainActor
private final class WebPage: NSObject, ASWebAuthenticationPresentationContextProviding {
    private var session: ASWebAuthenticationSession?
    private var continuation: CheckedContinuation<URL, Error>?

    func open(_ url: URL, scheme: String) async throws -> URL {
        try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                self.continuation = continuation
                let session = ASWebAuthenticationSession(url: url, callback: .customScheme(scheme)) { [weak self] url, error in
                    Task { @MainActor in self?.finish(url, error) }
                }
                session.presentationContextProvider = self
                // Dùng chung đăng nhập Google của Safari: người đã đăng nhập chỉ cần bấm Cho phép.
                session.prefersEphemeralWebBrowserSession = false
                self.session = session
                if !session.start() { finish(nil, DriveError.signInFailed("không mở được trang đăng nhập")) }
            }
        } onCancel: {
            Task { @MainActor in self.cancel() }
        }
    }

    private func finish(_ url: URL?, _ error: Error?) {
        guard let continuation else { return }
        self.continuation = nil
        session = nil
        if let url {
            continuation.resume(returning: url)
        } else if let error = error as? ASWebAuthenticationSessionError, error.code == .canceledLogin {
            continuation.resume(throwing: CancellationError())
        } else if let error = error as? DriveError {
            continuation.resume(throwing: error)
        } else {
            continuation.resume(throwing: DriveError.signInFailed(error?.localizedDescription ?? "trang đăng nhập đóng giữa chừng"))
        }
    }

    func cancel() {
        session?.cancel()
        finish(nil, ASWebAuthenticationSessionError(.canceledLogin))
    }

    nonisolated func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        MainActor.assumeIsolated {
            let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            let active = scenes.first { $0.activationState == .foregroundActive } ?? scenes.first
            if let window = active?.windows.first(where: \.isKeyWindow) ?? active?.windows.first { return window }
            return active.map(UIWindow.init(windowScene:)) ?? UIWindow()
        }
    }
}
