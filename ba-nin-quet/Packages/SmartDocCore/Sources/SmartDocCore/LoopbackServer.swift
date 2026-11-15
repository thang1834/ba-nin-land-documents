import Foundation
import Network

/// Nhận chuyển hướng OAuth trên `127.0.0.1`, cổng ngẫu nhiên, theo hướng dẫn của Google cho app Mac.
/// Chỉ chấp nhận yêu cầu mang đúng `state`, nên trang khác không thể giả kết quả đăng nhập.
public final class LoopbackServer: @unchecked Sendable {
    private let listener: NWListener
    private let queue = DispatchQueue(label: "smartdoc.oauth.loopback")
    private let expectedState: String
    private var result: [URLQueryItem]?
    private var waiter: CheckedContinuation<[URLQueryItem], Error>?
    private var cancelled = false
    public private(set) var redirectURI = ""

    private init(listener: NWListener, expectedState: String) {
        self.listener = listener
        self.expectedState = expectedState
    }

    public static func start(expectedState: String) async throws -> LoopbackServer {
        let parameters = NWParameters.tcp
        parameters.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: .any)
        guard let listener = try? NWListener(using: parameters) else { throw DriveError.signInFailed("không mở được cổng cục bộ") }
        let server = LoopbackServer(listener: listener, expectedState: expectedState)
        try await server.begin()
        return server
    }

    private func begin() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            var resumed = false
            listener.newConnectionHandler = { [weak self] connection in self?.serve(connection) }
            listener.stateUpdateHandler = { [weak self] state in
                guard let self, !resumed else { return }
                switch state {
                case .ready:
                    resumed = true
                    self.redirectURI = "http://127.0.0.1:\(self.listener.port?.rawValue ?? 0)"
                    continuation.resume()
                case .failed, .cancelled:
                    resumed = true
                    continuation.resume(throwing: DriveError.signInFailed("không mở được cổng cục bộ"))
                default:
                    break
                }
            }
            listener.start(queue: queue)
        }
    }

    private func serve(_ connection: NWConnection) {
        connection.start(queue: queue)
        read(connection, buffer: Data())
    }

    /// Đọc tới hết phần đầu của yêu cầu (`\r\n\r\n`). Trình duyệt có thể gửi dòng `GET` thành nhiều gói: chỉ đọc gói đầu
    /// thì mã đăng nhập bị cắt cụt và Google từ chối khi đổi mã (`invalid_grant`). Không phải yêu cầu HTTP (trình duyệt thử
    /// HTTPS trước) thì trả lời ngay để nó quay về HTTP, không chờ.
    private func read(_ connection: NWConnection, buffer: Data) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 16 * 1024) { [weak self] data, _, isComplete, error in
            guard let self else {
                connection.cancel()
                return
            }
            var buffer = buffer
            if let data { buffer.append(data) }
            let headersEnded = buffer.range(of: Data("\r\n\r\n".utf8)) != nil
            let notHTTP = buffer.count >= 4 && !buffer.starts(with: Data("GET ".utf8))
            if headersEnded || notHTTP || isComplete || error != nil || buffer.count > 64 * 1024 {
                guard !buffer.isEmpty else {
                    connection.cancel()
                    return
                }
                self.answer(String(decoding: buffer, as: UTF8.self), on: connection)
            } else {
                self.read(connection, buffer: buffer)
            }
        }
    }

    private func answer(_ request: String, on connection: NWConnection) {
        let parts = request.split(separator: "\r\n", maxSplits: 1).first?.split(separator: " ") ?? []
        let target = parts.count >= 2 ? String(parts[1]) : ""
        let components = URLComponents(string: "http://127.0.0.1\(target)")
        let items = components?.queryItems ?? []
        let status: String
        let body: String
        if parts.first != "GET" || components?.path != "/" {
            (status, body) = ("404 Not Found", "")
        } else if items.first(where: { $0.name == "state" })?.value != expectedState {
            (status, body) = ("400 Bad Request", "Yêu cầu không hợp lệ.")
        } else {
            (status, body) = ("200 OK", "Xong. Bạn có thể đóng trang này và quay lại Bá Nin Quét.")
            result = items
        }
        let html = "<!doctype html><meta charset=utf-8><title>Bá Nin Quét</title><p>\(body)</p>"
        let reply = "HTTP/1.1 \(status)\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: \(html.utf8.count)\r\nConnection: close\r\n\r\n\(html)"
        connection.send(content: Data(reply.utf8), completion: .contentProcessed { _ in connection.cancel() })
        if let result, let waiter {
            self.waiter = nil
            waiter.resume(returning: result)
        }
    }

    /// Hủy Task thì dừng chờ ngay, người dùng không phải đợi hết thời gian khi đã đóng trình duyệt.
    public func waitForCallback(timeout: TimeInterval) async throws -> [URLQueryItem] {
        try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                queue.async {
                    if self.cancelled {
                        continuation.resume(throwing: CancellationError())
                        return
                    }
                    if let result = self.result {
                        continuation.resume(returning: result)
                        return
                    }
                    self.waiter = continuation
                    self.queue.asyncAfter(deadline: .now() + timeout) {
                        guard let waiter = self.waiter else { return }
                        self.waiter = nil
                        waiter.resume(throwing: DriveError.signInTimedOut)
                    }
                }
            }
        } onCancel: {
            queue.async {
                self.cancelled = true
                self.waiter?.resume(throwing: CancellationError())
                self.waiter = nil
            }
        }
    }

    public func stop() { listener.cancel() }
}
