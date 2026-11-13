import Foundation
import Network

public enum PhoneLinkError: LocalizedError, Equatable {
    case cannotListen
    case noNetwork

    public var errorDescription: String? {
        switch self {
        case .cannotListen: "Không mở được cổng nhận từ iPhone."
        case .noNetwork: "Mac chưa nối Wi-Fi hay mạng nội bộ."
        }
    }
}

/// Máy chủ HTTP/1.1 tối giản trên NWListener. Mỗi kết nối: đọc phần đầu, đọc thân theo Content-Length, gọi handler,
/// trả lời rồi đóng (Connection: close). Không hỗ trợ chunked (trả 411). Thân quá `maxBodyBytes` → 413 và đóng.
/// Kết nối im quá 30 giây → đóng. Handler chạy trong Task riêng, không chặn queue mạng.
public final class PhoneLinkServer: @unchecked Sendable {
    public typealias Handler = @Sendable (HTTPRequest) async -> HTTPResponse
    public static let maxBodyBytes = 40 * 1024 * 1024
    static let idleTimeout: TimeInterval = 30

    private let listener: NWListener
    private let handler: Handler
    // Mọi trạng thái bên dưới chỉ đụng tới trên queue này.
    private let queue = DispatchQueue(label: "smartdoc.phonelink.server")
    private var exchanges: [ObjectIdentifier: Exchange] = [:]
    private var stopped = false
    private var startWaiter: CheckedContinuation<Void, Error>?
    public private(set) var port: UInt16 = 0

    private init(listener: NWListener, handler: @escaping Handler) {
        self.listener = listener
        self.handler = handler
    }

    /// `host` nil → lắng nghe mọi giao diện (0.0.0.0); test dùng "127.0.0.1". `port` 0 → hệ thống chọn.
    /// Cổng bận (port ≠ 0) → ném `cannotListen`; người gọi tự thử lại với 0.
    /// `service`: quảng bá Bonjour (đồng bộ đơn: iPhone tìm lại Mac khi Mac đổi địa chỉ).
    public static func start(host: String? = nil, port: UInt16 = 0, service: NWListener.Service? = nil,
                             handler: @escaping Handler) async throws -> PhoneLinkServer {
        let parameters = NWParameters.tcp
        let endpointPort: NWEndpoint.Port = port == 0 ? .any : (NWEndpoint.Port(rawValue: port) ?? .any)
        let listener: NWListener
        do {
            if let host {
                parameters.requiredLocalEndpoint = .hostPort(host: NWEndpoint.Host(host), port: endpointPort)
                listener = try NWListener(using: parameters)
            } else {
                listener = try NWListener(using: parameters, on: endpointPort)
            }
        } catch {
            throw PhoneLinkError.cannotListen
        }
        listener.service = service
        let server = PhoneLinkServer(listener: listener, handler: handler)
        try await server.begin()
        return server
    }

    private func begin() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            // Giữ continuation trên đối tượng (chỉ đụng trên queue) để chỉ resume một lần.
            startWaiter = continuation
            listener.newConnectionHandler = { [weak self] connection in
                guard let self else {
                    connection.cancel()
                    return
                }
                self.serve(connection)
            }
            listener.stateUpdateHandler = { [weak self] state in
                guard let self, let waiter = self.startWaiter else { return }
                switch state {
                case .ready:
                    self.startWaiter = nil
                    self.port = self.listener.port?.rawValue ?? 0
                    waiter.resume()
                case .failed, .waiting, .cancelled:
                    // Cổng bận báo qua .failed hoặc .waiting tùy phiên bản; cả hai đều là không nghe được.
                    self.startWaiter = nil
                    self.listener.cancel()
                    waiter.resume(throwing: PhoneLinkError.cannotListen)
                default:
                    break
                }
            }
            listener.start(queue: queue)
        }
    }

    public func stop() {
        listener.cancel()
        queue.async {
            self.stopped = true
            let open = self.exchanges.values
            self.exchanges.removeAll()
            for exchange in open { exchange.close() }
        }
    }

    // MARK: - Kết nối

    /// Trạng thái của một kết nối; chỉ dùng trên queue của máy chủ.
    private final class Exchange: @unchecked Sendable {
        let connection: NWConnection
        var buffer = Data()
        var request: HTTPRequest?
        var expected = 0
        var finished = false
        var dispatched = false
        var idle: DispatchWorkItem?

        init(_ connection: NWConnection) { self.connection = connection }

        func close() {
            finished = true
            idle?.cancel()
            idle = nil
            connection.cancel()
        }
    }

    private func serve(_ connection: NWConnection) {
        guard !stopped else {
            connection.cancel()
            return
        }
        let exchange = Exchange(connection)
        let key = ObjectIdentifier(exchange)
        exchanges[key] = exchange
        connection.stateUpdateHandler = { [weak self] state in
            switch state {
            case .failed, .cancelled:
                exchange.finished = true
                exchange.idle?.cancel()
                self?.exchanges[key] = nil
            default:
                break
            }
        }
        connection.start(queue: queue)
        armIdle(exchange)
        receive(exchange)
    }

    private func receive(_ exchange: Exchange) {
        exchange.connection.receive(minimumIncompleteLength: 1, maximumLength: 64 * 1024) {
            [weak self] data, _, isComplete, error in
            guard let self, !exchange.finished else { return }
            if let data, !data.isEmpty { self.feed(data, into: exchange) }
            guard !exchange.finished else { return }
            // Đã gọi handler thì chờ trả lời, không đọc tiếp; phía kia đóng giữa chừng thì bỏ.
            if exchange.dispatched { return }
            if error != nil || isComplete {
                exchange.close()
                return
            }
            self.receive(exchange)
        }
    }

    private func feed(_ data: Data, into exchange: Exchange) {
        armIdle(exchange)
        if exchange.request == nil {
            exchange.buffer.append(data)
            let parsed: (request: HTTPRequest, headEnd: Int)?
            do {
                parsed = try HTTPParser.parseHead(exchange.buffer)
            } catch {
                respond(.text("Yêu cầu không hợp lệ.", status: 400), on: exchange)
                return
            }
            guard let (request, headEnd) = parsed else { return }
            if let encoding = request.headers["transfer-encoding"], encoding.lowercased().contains("chunked") {
                respond(.text("Cần Content-Length.", status: 411), on: exchange)
                return
            }
            if let raw = request.headers["content-length"], Int(raw).map({ $0 < 0 }) ?? true {
                respond(.text("Content-Length không hợp lệ.", status: 400), on: exchange)
                return
            }
            // Từ chối theo header, không chờ nhận hết 40 MB rồi mới báo.
            if request.contentLength > Self.maxBodyBytes {
                respond(.text("Ảnh quá lớn.", status: 413), on: exchange)
                return
            }
            var started = request
            exchange.expected = request.contentLength
            started.body.reserveCapacity(exchange.expected)
            started.body.append(exchange.buffer.subdata(in: (exchange.buffer.startIndex + headEnd)..<exchange.buffer.endIndex))
            exchange.buffer = Data()
            exchange.request = started
            if started.body.count < exchange.expected,
               request.headers["expect"]?.lowercased() == "100-continue" {
                exchange.connection.send(content: Data("HTTP/1.1 100 Continue\r\n\r\n".utf8), completion: .idempotent)
            }
        } else {
            exchange.request?.body.append(data)
        }
        guard var request = exchange.request, request.body.count >= exchange.expected else { return }
        // Thừa byte (pipelining) thì bỏ: mỗi kết nối chỉ một yêu cầu.
        if request.body.count > exchange.expected { request.body = request.body.prefix(exchange.expected) }
        exchange.request = request
        exchange.dispatched = true
        exchange.idle?.cancel()
        exchange.idle = nil
        let handler = handler
        Task {
            let response = await handler(request)
            self.queue.async { self.respond(response, on: exchange) }
        }
    }

    private func respond(_ response: HTTPResponse, on exchange: Exchange) {
        guard !exchange.finished else { return }
        exchange.finished = true
        exchange.idle?.cancel()
        exchange.idle = nil
        let connection = exchange.connection
        connection.send(content: response.serialized(), contentContext: .finalMessage, isComplete: true,
                        completion: .contentProcessed { _ in connection.cancel() })
    }

    private func armIdle(_ exchange: Exchange) {
        exchange.idle?.cancel()
        let work = DispatchWorkItem { [weak exchange] in
            guard let exchange, !exchange.finished else { return }
            exchange.close()
        }
        exchange.idle = work
        queue.asyncAfter(deadline: .now() + Self.idleTimeout, execute: work)
    }
}

public enum LANAddress {
    public struct Interface: Equatable, Sendable {
        public let name: String
        public let address: String
        public init(name: String, address: String) {
            self.name = name
            self.address = address
        }
    }

    /// Mọi IPv4 của giao diện đang lên, bỏ loopback và 169.254/16 (tự gán khi không có DHCP, iPhone không tới được).
    public static func ipv4Interfaces() -> [Interface] {
        var head: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&head) == 0, let first = head else { return [] }
        defer { freeifaddrs(head) }
        var result: [Interface] = []
        for pointer in sequence(first: first, next: { $0.pointee.ifa_next }) {
            let entry = pointer.pointee
            let flags = Int32(entry.ifa_flags)
            guard flags & IFF_UP != 0, flags & IFF_LOOPBACK == 0,
                  let addr = entry.ifa_addr, addr.pointee.sa_family == UInt8(AF_INET) else { continue }
            var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            guard getnameinfo(addr, socklen_t(addr.pointee.sa_len), &host, socklen_t(host.count), nil, 0,
                              NI_NUMERICHOST) == 0 else { continue }
            let address = String(cString: host)
            guard !address.isEmpty, !address.hasPrefix("169.254."), !address.hasPrefix("127.") else { continue }
            result.append(Interface(name: String(cString: entry.ifa_name), address: address))
        }
        return result
    }

    /// Chọn một địa chỉ để in lên QR: ưu tiên en0 (Wi-Fi/Ethernet chính), rồi en1…, rồi bất kỳ.
    public static func choose(_ interfaces: [Interface]) -> String? {
        let usable = interfaces.filter { !$0.address.isEmpty }
        func enNumber(_ name: String) -> Int? {
            guard name.hasPrefix("en") else { return nil }
            return Int(name.dropFirst(2))
        }
        let ethernet = usable.compactMap { item in enNumber(item.name).map { ($0, item) } }
        if let best = ethernet.min(by: { $0.0 < $1.0 }) { return best.1.address }
        return usable.first?.address
    }

    public static func primaryIPv4() -> String? { choose(ipv4Interfaces()) }
}
