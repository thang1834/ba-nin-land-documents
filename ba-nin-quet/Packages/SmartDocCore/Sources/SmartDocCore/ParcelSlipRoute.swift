import Foundation
import Network

/// Đường gửi của iPhone khi đọc phiếu kê bằng AI. Máy in phát Wi-Fi riêng (Kết nối trực tiếp) và tự nhận là cổng ra
/// Internet, nên khi iPhone nối Wi-Fi đó để in thì iOS đẩy mọi yêu cầu vào Wi-Fi máy in: AI không gọi được dù máy vẫn có
/// 4G. Đường này mở kết nối theo mạng mặc định trước; mạng mặc định hỏng ngay hoặc chưa thông sau `headStart` thì mở thêm
/// một kết nối bắt buộc qua dữ liệu di động, đường nào thông trước thì dùng đường đó. Mạng mặc định thông (có Internet bình
/// thường) thì gửi bằng `URLSession` y như trước; qua 4G thì gửi HTTP/1.1 trên chính kết nối vừa mở (`URLSession` không
/// chọn được giao diện mạng).
public struct ParcelSlipRoutedTransport: ParcelSlipTransport {
    /// Đường đã dùng cho một yêu cầu.
    public enum Lane: String, Sendable, Equatable {
        /// Mạng mặc định của máy (Wi-Fi có Internet, hay 4G khi không nối Wi-Fi).
        case system
        /// Bắt buộc qua dữ liệu di động vì mạng mặc định không ra được Internet.
        case cellular
    }

    typealias Opener = @Sendable (Lane, URL) async throws -> any ParcelSlipLink

    private let open: Opener
    private let system: any ParcelSlipTransport
    private let headStart: Duration
    private let deadline: Duration
    private let onLane: (@Sendable (Lane) -> Void)?

    /// `onLane` báo đường đã chọn ngay khi kết nối thông, trước lúc gửi ảnh, trên một luồng bất kỳ.
    public init(onLane: (@Sendable (Lane) -> Void)? = nil) {
        self.init(open: { lane, url in try await ParcelSlipNetworkLink.open(lane: lane, url: url) },
                  system: ParcelSlipSession(), headStart: .seconds(3), deadline: .seconds(20), onLane: onLane)
    }

    init(open: @escaping Opener, system: any ParcelSlipTransport, headStart: Duration, deadline: Duration,
         onLane: (@Sendable (Lane) -> Void)? = nil) {
        self.open = open
        self.system = system
        self.headStart = headStart
        self.deadline = deadline
        self.onLane = onLane
    }

    /// Câu báo khi Wi-Fi đang nối không ra Internet và 4G cũng không dùng được.
    static let wifiWithoutInternet =
        "Wi-Fi đang nối (như Wi-Fi của máy in) không ra được Internet, 4G cũng không dùng được. "
        + "Bật Dữ liệu di động cho Bá Nin Quét rồi thử lại."

    public func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        guard let url = request.url else { throw URLError(.badURL) }
        let (lane, link) = try await Self.race(open: open, url: url, headStart: headStart, deadline: deadline)
        onLane?(lane)
        switch lane {
        case .system:
            link.close()
            return try await system.send(request)
        case .cellular:
            defer { link.close() }
            return try await link.exchange(request, timeout: ParcelSlipReader.timeout)
        }
    }

    /// Chạy đua hai đường. Kết nối thông muộn (đã có đường thắng) thì đóng ngay. Cả hai hỏng: Wi-Fi không ra Internet thì nói
    /// thẳng như vậy, còn lại ném lỗi của mạng mặc định để người dùng thấy câu quen ("máy đang không có mạng").
    static func race(open: @escaping Opener, url: URL, headStart: Duration,
                     deadline: Duration) async throws -> (Lane, any ParcelSlipLink) {
        enum Event: Sendable {
            case opened(Lane, Result<any ParcelSlipLink, Error>)
            case headStartOver
            case deadlineOver
        }
        @Sendable func attempt(_ lane: Lane) async -> Event {
            do { return .opened(lane, .success(try await open(lane, url))) } catch { return .opened(lane, .failure(error)) }
        }
        let outcome: Result<(Lane, any ParcelSlipLink), Error> = await withTaskGroup(of: Event.self) { group in
            group.addTask { await attempt(.system) }
            group.addTask {
                try? await Task.sleep(for: headStart)
                return .headStartOver
            }
            group.addTask {
                try? await Task.sleep(for: deadline)
                return .deadlineOver
            }
            var cellularStarted = false
            var systemError: Error?
            var cellularError: Error?
            var outcome: Result<(Lane, any ParcelSlipLink), Error>?
            while outcome == nil, let event = await group.next() {
                if Task.isCancelled {
                    outcome = .failure(CancellationError())
                    if case .opened(_, .success(let link)) = event { link.close() }
                    break
                }
                var startCellular = false
                switch event {
                case .opened(let lane, .success(let link)):
                    outcome = .success((lane, link))
                case .opened(.system, .failure(let error)):
                    systemError = error
                    if cellularError != nil { outcome = .failure(bothFailed(system: error)) } else { startCellular = true }
                case .opened(.cellular, .failure(let error)):
                    cellularError = error
                    if let systemError { outcome = .failure(bothFailed(system: systemError)) }
                case .headStartOver:
                    startCellular = true
                case .deadlineOver:
                    outcome = .failure(URLError(.timedOut))
                }
                if startCellular, !cellularStarted {
                    cellularStarted = true
                    group.addTask { await attempt(.cellular) }
                }
            }
            group.cancelAll()
            // Đường thua mà vẫn kịp thông thì đóng, kẻo kết nối treo lại.
            while let event = await group.next() {
                if case .opened(_, .success(let link)) = event { link.close() }
            }
            return outcome ?? .failure(CancellationError())
        }
        return try outcome.get()
    }

    private static func bothFailed(system error: Error) -> Error {
        if let failure = error as? ParcelSlipLinkFailure {
            return failure.overWiFi ? ParcelSlipReader.Failure.network(wifiWithoutInternet) : failure.error
        }
        return error
    }
}

/// Một kết nối đã thông tới máy chủ AI, gửi được đúng một yêu cầu.
protocol ParcelSlipLink: Sendable {
    func exchange(_ request: URLRequest, timeout: TimeInterval) async throws -> (Data, HTTPURLResponse)
    func close()
}

/// Kết nối không mở được: lỗi kiểu `URLError` để `ParcelSlipReader` nói thành câu, kèm việc mạng đó có phải Wi-Fi không.
struct ParcelSlipLinkFailure: Error {
    let error: URLError
    let overWiFi: Bool
}

/// Kết nối thật bằng Network framework: TLS khi địa chỉ là https, ép giao diện mạng khi cần (4G).
final class ParcelSlipNetworkLink: ParcelSlipLink, @unchecked Sendable {
    /// Trả lời lớn hơn thế này là bất thường (kết quả đọc phiếu chỉ vài KB).
    static let maxResponse = 8 << 20

    private let connection: NWConnection

    private init(_ connection: NWConnection) { self.connection = connection }

    static func open(lane: ParcelSlipRoutedTransport.Lane, url: URL) async throws -> ParcelSlipNetworkLink {
        guard let host = url.host, !host.isEmpty else { throw URLError(.badURL) }
        let secure = url.scheme?.lowercased() == "https"
        let port = url.port ?? (secure ? 443 : 80)
        // 4G có thể phải được bật dậy khi máy đang nối Wi-Fi: cho nó vài giây ở trạng thái chờ trước khi coi là hỏng.
        return try await open(host: host, port: port, secure: secure, interface: lane == .cellular ? .cellular : nil,
                              patience: lane == .cellular ? .seconds(6) : nil)
    }

    /// Mở kết nối, chờ tới khi thông. Mạng báo chờ (`waiting`: không có đường, DNS hỏng) là hỏng luôn, hoặc sau `patience`
    /// nếu có mà vẫn chưa thông.
    static func open(host: String, port: Int, secure: Bool, interface: NWInterface.InterfaceType?,
                     patience: Duration? = nil) async throws -> ParcelSlipNetworkLink {
        guard let endpointPort = NWEndpoint.Port(rawValue: UInt16(clamping: port)), port > 0 else { throw URLError(.badURL) }
        let parameters: NWParameters
        if secure {
            let tls = NWProtocolTLS.Options()
            sec_protocol_options_add_tls_application_protocol(tls.securityProtocolOptions, "http/1.1")
            parameters = NWParameters(tls: tls, tcp: NWProtocolTCP.Options())
        } else {
            parameters = .tcp
        }
        if let interface { parameters.requiredInterfaceType = interface }
        let connection = NWConnection(host: NWEndpoint.Host(host), port: endpointPort, using: parameters)
        let queue = DispatchQueue(label: "SmartDoc.slip-link")
        let shot = OneShot<ParcelSlipNetworkLink>()
        @Sendable func fail(_ error: NWError) {
            let overWiFi = connection.currentPath?.usesInterfaceType(.wifi) ?? false
            if shot.finish(.failure(ParcelSlipLinkFailure(error: urlError(error), overWiFi: overWiFi))) { connection.cancel() }
        }
        // Chỉ đụng tới trên `queue`.
        let waiting = QueueFlag()
        connection.stateUpdateHandler = { state in
            switch state {
            case .ready:
                if !shot.finish(.success(ParcelSlipNetworkLink(connection))) { connection.cancel() }
            case .waiting(let error):
                guard let patience else { return fail(error) }
                guard !waiting.isSet else { return }
                waiting.isSet = true
                let components = patience.components
                let delay = Double(components.seconds) + Double(components.attoseconds) / 1e18
                queue.asyncAfter(deadline: .now() + delay) {
                    // Đã thông thì `fail` không làm gì.
                    if case .waiting(let latest) = connection.state { fail(latest) } else { fail(error) }
                }
            case .failed(let error):
                fail(error)
            case .cancelled:
                shot.finish(.failure(CancellationError()))
            default:
                break
            }
        }
        connection.start(queue: queue)
        return try await withTaskCancellationHandler {
            try await shot.wait()
        } onCancel: {
            shot.finish(.failure(CancellationError()))
            connection.cancel()
        }
    }

    func close() {
        connection.stateUpdateHandler = nil
        connection.cancel()
    }

    func exchange(_ request: URLRequest, timeout: TimeInterval) async throws -> (Data, HTTPURLResponse) {
        let bytes = try HTTPWire.encode(request)
        guard let url = request.url else { throw URLError(.badURL) }
        return try await withThrowingTaskGroup(of: (Data, HTTPURLResponse).self) { group in
            group.addTask { try await self.talk(bytes, url: url) }
            group.addTask {
                try await Task.sleep(for: .seconds(timeout))
                throw URLError(.timedOut)
            }
            defer { group.cancelAll() }
            guard let first = try await group.next() else { throw URLError(.unknown) }
            return first
        }
    }

    private func talk(_ bytes: Data, url: URL) async throws -> (Data, HTTPURLResponse) {
        let connection = connection
        do {
            return try await withTaskCancellationHandler {
                try await send(bytes)
                var buffer = Data()
                while true {
                    let (chunk, complete) = try await receive()
                    buffer.append(chunk)
                    guard buffer.count <= Self.maxResponse else { throw URLError(.dataLengthExceedsMaximum) }
                    if let response = try HTTPWire.response(from: buffer, url: url, closed: complete) { return response }
                }
            } onCancel: {
                connection.cancel()
            }
        } catch {
            if Task.isCancelled { throw CancellationError() }
            throw error
        }
    }

    private func send(_ data: Data) async throws {
        let shot = OneShot<Void>()
        connection.send(content: data, completion: .contentProcessed { error in
            shot.finish(error.map { .failure(Self.urlError($0)) } ?? .success(()))
        })
        try await shot.wait()
    }

    /// Một mẩu dữ liệu; `true` khi máy chủ đã đóng chiều gửi.
    private func receive() async throws -> (Data, Bool) {
        let shot = OneShot<(Data, Bool)>()
        connection.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { data, _, complete, error in
            if let error {
                shot.finish(.failure(Self.urlError(error)))
            } else {
                shot.finish(.success((data ?? Data(), complete)))
            }
        }
        return try await shot.wait()
    }

    static func urlError(_ error: NWError) -> URLError {
        switch error {
        case .dns: return URLError(.cannotFindHost)
        case .tls: return URLError(.secureConnectionFailed)
        case .posix(let code):
            switch code {
            case .ETIMEDOUT: return URLError(.timedOut)
            case .ECONNREFUSED: return URLError(.cannotConnectToHost)
            case .ENETDOWN, .ENETUNREACH, .EHOSTUNREACH, .ENOTCONN: return URLError(.notConnectedToInternet)
            case .ECANCELED: return URLError(.cancelled)
            default: return URLError(.networkConnectionLost)
            }
        default: return URLError(.networkConnectionLost)
        }
    }
}

/// Cờ chỉ đọc ghi trên một hàng đợi tuần tự.
private final class QueueFlag: @unchecked Sendable {
    var isSet = false
}

/// Chờ một kết quả do callback trả về, đúng một lần, bất kể callback về trước hay sau lúc bắt đầu chờ.
final class OneShot<Value>: @unchecked Sendable {
    private let lock = NSLock()
    private var continuation: CheckedContinuation<Value, Error>?
    private var outcome: Result<Value, Error>?

    /// False khi đã có kết quả từ trước (kết quả này bị bỏ).
    @discardableResult
    func finish(_ result: Result<Value, Error>) -> Bool {
        lock.lock()
        guard outcome == nil else {
            lock.unlock()
            return false
        }
        outcome = result
        let waiting = continuation
        continuation = nil
        lock.unlock()
        waiting?.resume(with: result)
        return true
    }

    func wait() async throws -> Value {
        try await withCheckedThrowingContinuation { continuation in
            lock.lock()
            if let outcome {
                lock.unlock()
                continuation.resume(with: outcome)
            } else {
                self.continuation = continuation
                lock.unlock()
            }
        }
    }
}

/// HTTP/1.1 tối giản cho đường 4G: một yêu cầu trên một kết nối, `Connection: close`, không nén.
enum HTTPWire {
    private static let lineEnd = Data("\r\n".utf8)
    private static let headEnd = Data("\r\n\r\n".utf8)
    /// Phần đầu trả lời dài hơn thế này là hỏng.
    private static let maxHead = 64 << 10
    /// Các trường do chính lớp này đặt.
    private static let reserved: Set<String> = ["host", "content-length", "connection", "accept-encoding",
                                                "transfer-encoding"]

    static func encode(_ request: URLRequest) throws -> Data {
        guard let url = request.url, let host = url.host, !host.isEmpty,
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { throw URLError(.badURL) }
        let secure = url.scheme?.lowercased() == "https"
        var target = parts.percentEncodedPath.isEmpty ? "/" : parts.percentEncodedPath
        if let query = parts.percentEncodedQuery { target += "?" + query }
        let body = request.httpBody ?? Data()
        let method = request.httpMethod ?? "GET"
        var fields: [(String, String)] = []
        let hostField = url.port.map { $0 == (secure ? 443 : 80) ? host : "\(host):\($0)" } ?? host
        fields.append(("Host", hostField))
        let given = (request.allHTTPHeaderFields ?? [:]).sorted { $0.key.lowercased() < $1.key.lowercased() }
        for (name, value) in given where !reserved.contains(name.lowercased()) { fields.append((name, value)) }
        if !given.contains(where: { $0.key.lowercased() == "user-agent" }) { fields.append(("User-Agent", "SmartDoc")) }
        if !body.isEmpty || method != "GET" { fields.append(("Content-Length", String(body.count))) }
        fields.append(("Accept-Encoding", "identity"))
        fields.append(("Connection", "close"))
        var head = "\(method) \(target) HTTP/1.1\r\n"
        for (name, value) in fields {
            guard !name.isEmpty, !(name + value).contains(where: { $0 == "\r" || $0 == "\n" }) else { throw URLError(.badURL) }
            head += "\(name): \(value)\r\n"
        }
        head += "\r\n"
        return Data(head.utf8) + body
    }

    /// Trả lời đầy đủ trong `data`, hoặc nil khi còn thiếu và máy chủ chưa đóng. `closed`: không còn gì gửi tới nữa.
    static func response(from data: Data, url: URL, closed: Bool) throws -> (Data, HTTPURLResponse)? {
        var start = data.startIndex
        while true {
            guard let end = data.range(of: headEnd, in: start..<data.endIndex) else {
                if closed || data.endIndex - start > maxHead { throw URLError(.badServerResponse) }
                return nil
            }
            let head = String(decoding: data[start..<end.lowerBound], as: UTF8.self)
            var lines = head.components(separatedBy: "\r\n")
            let statusLine = lines.removeFirst().split(separator: " ", maxSplits: 2)
            guard statusLine.count >= 2, statusLine[0].hasPrefix("HTTP/"), let status = Int(statusLine[1]),
                  (100...599).contains(status) else { throw URLError(.badServerResponse) }
            var fields: [String: String] = [:]
            for line in lines where !line.isEmpty {
                guard let colon = line.firstIndex(of: ":") else { throw URLError(.badServerResponse) }
                let name = line[..<colon].trimmingCharacters(in: .whitespaces)
                let value = line[line.index(after: colon)...].trimmingCharacters(in: .whitespaces)
                if let known = fields.keys.first(where: { $0.caseInsensitiveCompare(name) == .orderedSame }) {
                    fields[known, default: ""] += ", " + value
                } else {
                    fields[name] = value
                }
            }
            func field(_ name: String) -> String? {
                fields.first { $0.key.caseInsensitiveCompare(name) == .orderedSame }?.value
            }
            let bodyStart = end.upperBound
            // 100 Continue và các trả lời tạm khác: bỏ qua, đọc trả lời thật phía sau.
            if status < 200 {
                start = bodyStart
                continue
            }
            let body: Data
            if status == 204 || status == 304 {
                body = Data()
            } else if field("Transfer-Encoding")?.lowercased().contains("chunked") == true {
                guard let joined = try dechunk(data[bodyStart...]) else {
                    if closed { throw URLError(.networkConnectionLost) }
                    return nil
                }
                body = joined
            } else if let text = field("Content-Length") {
                guard let length = Int(text), length >= 0 else { throw URLError(.badServerResponse) }
                guard data.endIndex - bodyStart >= length else {
                    if closed { throw URLError(.networkConnectionLost) }
                    return nil
                }
                body = Data(data[bodyStart..<(bodyStart + length)])
            } else {
                guard closed else { return nil }
                body = Data(data[bodyStart...])
            }
            guard let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: String(statusLine[0]),
                                                 headerFields: fields) else { throw URLError(.badServerResponse) }
            return (body, response)
        }
    }

    /// Ghép thân kiểu chunked; nil khi chưa nhận đủ.
    private static func dechunk(_ data: Data) throws -> Data? {
        var index = data.startIndex
        var joined = Data()
        while true {
            guard let sizeEnd = data.range(of: lineEnd, in: index..<data.endIndex) else { return nil }
            let sizeText = String(decoding: data[index..<sizeEnd.lowerBound], as: UTF8.self)
            let hex = sizeText.split(separator: ";", maxSplits: 1, omittingEmptySubsequences: false).first
                .map { $0.trimmingCharacters(in: .whitespaces) } ?? ""
            guard let size = Int(hex, radix: 16), size >= 0 else { throw URLError(.badServerResponse) }
            let chunkStart = sizeEnd.upperBound
            if size == 0 {
                // Các trường đuôi (nếu có) tới dòng trống.
                var cursor = chunkStart
                while true {
                    guard let end = data.range(of: lineEnd, in: cursor..<data.endIndex) else { return nil }
                    if end.lowerBound == cursor { return joined }
                    cursor = end.upperBound
                }
            }
            guard data.endIndex - chunkStart >= size + 2 else { return nil }
            joined.append(data[chunkStart..<(chunkStart + size)])
            guard data[(chunkStart + size)..<(chunkStart + size + 2)] == lineEnd else { throw URLError(.badServerResponse) }
            index = chunkStart + size + 2
        }
    }
}
