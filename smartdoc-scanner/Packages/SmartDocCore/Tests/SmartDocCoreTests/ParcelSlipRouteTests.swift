import CoreGraphics
import Foundation
import ImageIO
import Network
import Testing
@testable import SmartDocCore

/// Đường gửi của iPhone: Wi-Fi máy in không ra Internet thì đọc phiếu qua 4G. Không test nào gọi mạng thật: HTTP chạy trên
/// máy chủ giả ở 127.0.0.1, "4G" là một đường giả do test mở.
@Suite struct ParcelSlipRouteTests {
    private static let url = URL(string: "https://api.anthropic.com/v1/messages")!

    private static func request(_ body: String = #"{"a":1}"#) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "content-type")
        request.setValue("khoa", forHTTPHeaderField: "x-api-key")
        request.httpBody = Data(body.utf8)
        return request
    }

    // MARK: HTTP/1.1

    @Test func theRequestIsPlainHTTP11WithItsHeadersAndBody() throws {
        let text = String(decoding: try HTTPWire.encode(Self.request()), as: UTF8.self)
        let (head, body) = try #require(text.split(separator: "\r\n\r\n", maxSplits: 1).map(String.init).pair)
        let lines = head.components(separatedBy: "\r\n")
        #expect(lines[0] == "POST /v1/messages HTTP/1.1")
        #expect(lines.contains("Host: api.anthropic.com"))
        #expect(lines.contains("x-api-key: khoa"))
        #expect(lines.contains("Content-Type: application/json"))
        #expect(lines.contains("Content-Length: 7"))
        #expect(lines.contains("Connection: close"))
        #expect(lines.contains("Accept-Encoding: identity"))
        #expect(lines.contains("User-Agent: SmartDoc"))
        #expect(body == #"{"a":1}"#)

        // Cổng lạ và truy vấn giữ nguyên; trường do lớp này lo thì không lặp.
        var other = URLRequest(url: URL(string: "http://127.0.0.1:8123/a%20b?x=1&y=%C4%91")!)
        other.setValue("sai", forHTTPHeaderField: "Content-Length")
        other.setValue("gzip", forHTTPHeaderField: "Accept-Encoding")
        let otherText = String(decoding: try HTTPWire.encode(other), as: UTF8.self)
        #expect(otherText.hasPrefix("GET /a%20b?x=1&y=%C4%91 HTTP/1.1\r\nHost: 127.0.0.1:8123\r\n"))
        #expect(!otherText.contains("sai"))
        #expect(!otherText.contains("gzip"))
        #expect(!otherText.contains("Content-Length"))

        // Xuống dòng trong giá trị là chèn trường: không bao giờ thành một dòng riêng.
        var injected = Self.request()
        injected.setValue("khoa\r\nX-Khac: 1", forHTTPHeaderField: "x-api-key")
        let injectedText = String(decoding: try HTTPWire.encode(injected), as: UTF8.self)
        #expect(!injectedText.contains("\r\nX-Khac"))
    }

    @Test func aResponseIsReadOnlyOnceItIsWhole() throws {
        func parse(_ text: String, closed: Bool = false) throws -> (Data, HTTPURLResponse)? {
            try HTTPWire.response(from: Data(text.utf8), url: Self.url, closed: closed)
        }
        // Theo Content-Length.
        let whole = "HTTP/1.1 401 Unauthorized\r\nContent-Type: application/json\r\nContent-Length: 11\r\n\r\n{\"e\":\"sai\"}"
        let (body, response) = try #require(try parse(whole))
        #expect(response.statusCode == 401)
        #expect(response.value(forHTTPHeaderField: "content-type") == "application/json")
        #expect(String(decoding: body, as: UTF8.self) == #"{"e":"sai"}"#)
        // Thiếu đuôi: chờ thêm; máy chủ đã đóng mà vẫn thiếu là đứt kết nối.
        #expect(try parse(String(whole.dropLast(3))) == nil)
        #expect(throws: URLError(.networkConnectionLost)) { try parse(String(whole.dropLast(3)), closed: true) }
        #expect(try parse("HTTP/1.1 200 OK\r\nContent-Le") == nil)

        // Chunked, có phần mở rộng sau cỡ và trường đuôi.
        let chunked = "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4;x=y\r\nxin \r\n6\r\nchào!\r\n0\r\nX-Duoi: 1\r\n\r\n"
        let (joined, ok) = try #require(try parse(chunked))
        #expect(ok.statusCode == 200)
        #expect(String(decoding: joined, as: UTF8.self) == "xin chào!")
        for cut in [1, 3, 8, 20] { #expect(try parse(String(chunked.dropLast(cut))) == nil) }
        #expect(throws: URLError.self) { try parse("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabcXY") }

        // Không có độ dài: hết khi máy chủ đóng.
        #expect(try parse("HTTP/1.1 200 OK\r\n\r\nabc") == nil)
        #expect(try parse("HTTP/1.1 200 OK\r\n\r\nabc", closed: true).map { String(decoding: $0.0, as: UTF8.self) } == "abc")

        // 100 Continue bỏ qua, đọc trả lời phía sau.
        let continued = try parse("HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        #expect(continued?.1.statusCode == 200)

        // Rác thì không phải trả lời HTTP.
        #expect(throws: URLError(.badServerResponse)) { try parse("SSH-2.0-OpenSSH\r\n\r\n") }
        #expect(throws: URLError(.badServerResponse)) { try parse("xin chào", closed: true) }
    }

    // MARK: Chạy đua hai đường

    /// Đường giả: mở sau một lúc, thành công hoặc hỏng; ghi lại việc đóng và gửi.
    private final class FakeLink: ParcelSlipLink, @unchecked Sendable {
        let lane: ParcelSlipRoutedTransport.Lane
        private let lock = NSLock()
        private var closedFlag = false
        private var sentCount = 0

        init(_ lane: ParcelSlipRoutedTransport.Lane) { self.lane = lane }

        var closed: Bool { lock.withLock { closedFlag } }
        var sent: Int { lock.withLock { sentCount } }

        func exchange(_ request: URLRequest, timeout: TimeInterval) async throws -> (Data, HTTPURLResponse) {
            lock.withLock { sentCount += 1 }
            return (Data("qua-4g".utf8), HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: nil)!)
        }

        func close() { lock.withLock { closedFlag = true } }
    }

    private final class Lanes: @unchecked Sendable {
        enum Plan {
            case open(after: Duration)
            /// Mở xong mới để ý tới việc bị hủy, như kết nối thông đúng lúc đường kia vừa thắng.
            case stubborn(after: Duration)
            case fail(after: Duration, Error)
            case never
        }
        private let lock = NSLock()
        private var plans: [ParcelSlipRoutedTransport.Lane: Plan]
        private var started: [ParcelSlipRoutedTransport.Lane] = []
        private var links: [FakeLink] = []

        init(system: Plan, cellular: Plan) { plans = [.system: system, .cellular: cellular] }

        var order: [ParcelSlipRoutedTransport.Lane] { lock.withLock { started } }
        func link(_ lane: ParcelSlipRoutedTransport.Lane) -> FakeLink? { lock.withLock { links.first { $0.lane == lane } } }

        func open(_ lane: ParcelSlipRoutedTransport.Lane) async throws -> any ParcelSlipLink {
            let plan = lock.withLock {
                started.append(lane)
                return plans[lane]!
            }
            switch plan {
            case .open(let after):
                try await Task.sleep(for: after)
                let link = FakeLink(lane)
                lock.withLock { links.append(link) }
                return link
            case .stubborn(let after):
                let clock = ContinuousClock()
                let until = clock.now + after
                while clock.now < until { try? await Task.sleep(for: .milliseconds(10)) }
                let link = FakeLink(lane)
                lock.withLock { links.append(link) }
                return link
            case .fail(let after, let error):
                try await Task.sleep(for: after)
                throw error
            case .never:
                try await Task.sleep(for: .seconds(60))
                throw URLError(.timedOut)
            }
        }
    }

    /// Đường mặc định giả (thay cho `URLSession`).
    private final class SystemWire: ParcelSlipTransport, @unchecked Sendable {
        private let lock = NSLock()
        private var count = 0
        var sent: Int { lock.withLock { count } }

        func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
            lock.withLock { count += 1 }
            return (Data("qua-wifi".utf8), HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: nil)!)
        }
    }

    private final class Seen: @unchecked Sendable {
        private let lock = NSLock()
        private var lanes: [ParcelSlipRoutedTransport.Lane] = []
        var all: [ParcelSlipRoutedTransport.Lane] { lock.withLock { lanes } }
        func add(_ lane: ParcelSlipRoutedTransport.Lane) { lock.withLock { lanes.append(lane) } }
    }

    private static func route(_ lanes: Lanes, _ system: SystemWire, seen: Seen? = nil,
                              headStart: Duration = .milliseconds(300), deadline: Duration = .seconds(3)) -> ParcelSlipRoutedTransport {
        ParcelSlipRoutedTransport(open: { lane, _ in try await lanes.open(lane) }, system: system,
                                  headStart: headStart, deadline: deadline, onLane: { seen?.add($0) })
    }

    private static let wifiDead = ParcelSlipLinkFailure(error: URLError(.cannotFindHost), overWiFi: true)

    @Test func withInternetTheRequestGoesTheUsualWayAndFourGIsNeverOpened() async throws {
        let lanes = Lanes(system: .open(after: .milliseconds(20)), cellular: .open(after: .zero))
        let system = SystemWire()
        let seen = Seen()
        let (body, _) = try await Self.route(lanes, system, seen: seen).send(Self.request())
        #expect(String(decoding: body, as: UTF8.self) == "qua-wifi")
        #expect(system.sent == 1)
        #expect(lanes.order == [.system])
        #expect(seen.all == [.system])
        // Kết nối dò đường đã đóng; yêu cầu thật đi bằng URLSession.
        #expect(lanes.link(.system)?.closed == true)
        #expect(lanes.link(.system)?.sent == 0)
    }

    @Test func printerWiFiWithoutInternetSendsOverFourGAtOnce() async throws {
        // Wi-Fi máy in: DNS hỏng ngay, nên không phải chờ hết nhịp đầu mới thử 4G.
        let lanes = Lanes(system: .fail(after: .milliseconds(10), Self.wifiDead), cellular: .open(after: .milliseconds(10)))
        let system = SystemWire()
        let seen = Seen()
        let clock = ContinuousClock()
        let started = clock.now
        let (body, _) = try await Self.route(lanes, system, seen: seen, headStart: .seconds(2)).send(Self.request())
        #expect(clock.now - started < .seconds(1))
        #expect(String(decoding: body, as: UTF8.self) == "qua-4g")
        #expect(system.sent == 0)
        #expect(lanes.order == [.system, .cellular])
        #expect(seen.all == [.cellular])
        #expect(lanes.link(.cellular)?.sent == 1)
        #expect(lanes.link(.cellular)?.closed == true)
    }

    @Test func aWiFiThatHangsGivesWayToFourGAfterTheHeadStart() async throws {
        // Wi-Fi im lặng (DNS không trả lời): sau nhịp đầu thì 4G vào; Wi-Fi có thông muộn cũng bị đóng.
        let lanes = Lanes(system: .open(after: .milliseconds(900)), cellular: .open(after: .milliseconds(50)))
        let system = SystemWire()
        let (body, _) = try await Self.route(lanes, system, headStart: .milliseconds(200)).send(Self.request())
        #expect(String(decoding: body, as: UTF8.self) == "qua-4g")
        #expect(system.sent == 0)
        #expect(lanes.order == [.system, .cellular])
        // Đường thua đã được chờ cho xong và đóng trước khi trả kết quả.
        #expect(lanes.link(.system).map(\.closed) ?? true)

        // Đường thua thông muộn dù đã bị hủy: vẫn bị đóng, không treo kết nối.
        let late = Lanes(system: .stubborn(after: .milliseconds(400)), cellular: .open(after: .milliseconds(20)))
        let (lateBody, _) = try await Self.route(late, system, headStart: .milliseconds(100)).send(Self.request())
        #expect(String(decoding: lateBody, as: UTF8.self) == "qua-4g")
        #expect(late.link(.system)?.closed == true)
        #expect(late.link(.system)?.sent == 0)
    }

    @Test func whenNeitherWayWorksTheUserIsToldWhatToDo() async throws {
        func failure(system: Lanes.Plan, cellular: Lanes.Plan, deadline: Duration = .seconds(3)) async -> Error? {
            do {
                _ = try await Self.route(Lanes(system: system, cellular: cellular), SystemWire(), deadline: deadline).send(Self.request())
                return nil
            } catch { return error }
        }
        let noCellular = ParcelSlipLinkFailure(error: URLError(.notConnectedToInternet), overWiFi: false)
        // Wi-Fi máy in và 4G tắt: nói thẳng là bật dữ liệu di động.
        let printer = await failure(system: .fail(after: .zero, Self.wifiDead), cellular: .fail(after: .milliseconds(20), noCellular))
        #expect(printer as? ParcelSlipReader.Failure == .network(ParcelSlipRoutedTransport.wifiWithoutInternet))
        // Thứ tự về của hai lỗi không đổi câu báo.
        let later = await failure(system: .fail(after: .milliseconds(500), Self.wifiDead), cellular: .fail(after: .zero, noCellular))
        #expect(later as? ParcelSlipReader.Failure == .network(ParcelSlipRoutedTransport.wifiWithoutInternet))
        // Không có mạng nào: lỗi mạng thường để `ParcelSlipReader` nói "máy đang không có mạng".
        let offline = await failure(system: .fail(after: .zero, noCellular), cellular: .fail(after: .zero, noCellular))
        #expect(offline as? URLError == URLError(.notConnectedToInternet))
        // Cả hai treo: hết hạn thì thôi, không chờ mãi.
        let hung = await failure(system: .never, cellular: .never, deadline: .milliseconds(600))
        #expect(hung as? URLError == URLError(.timedOut))

        // Qua bộ đọc phiếu: câu tiếng Việt làm được ngay.
        let reader = ParcelSlipRoutedTransport(open: { lane, _ in
            throw lane == .system ? Self.wifiDead : noCellular
        }, system: SystemWire(), headStart: .seconds(1), deadline: .seconds(3))
        await #expect(throws: ParcelSlipReader.Failure.network(ParcelSlipRoutedTransport.wifiWithoutInternet)) {
            try await ParcelSlipReader.read(image: try Self.tinyImage(), provider: .claude, apiKey: "k", transport: reader)
        }
    }

    @Test func stoppingTheReadStopsBothWays() async throws {
        let lanes = Lanes(system: .never, cellular: .never)
        let task = Task { try await Self.route(lanes, SystemWire(), headStart: .milliseconds(50), deadline: .seconds(30)).send(Self.request()) }
        try await Task.sleep(for: .milliseconds(200))
        let clock = ContinuousClock()
        let started = clock.now
        task.cancel()
        let result = await task.result
        #expect(clock.now - started < .seconds(2))
        #expect(throws: CancellationError.self) { try result.get() }
        #expect(lanes.order == [.system, .cellular])

        // Kết nối không để ý việc hủy: hủy vẫn là hủy (không thành "chờ quá lâu"), và kết nối thông muộn bị đóng.
        let deaf = Lanes(system: .stubborn(after: .milliseconds(700)), cellular: .stubborn(after: .milliseconds(700)))
        let deafTask = Task { try await Self.route(deaf, SystemWire(), headStart: .milliseconds(50), deadline: .seconds(30)).send(Self.request()) }
        try await Task.sleep(for: .milliseconds(200))
        deafTask.cancel()
        await #expect(throws: CancellationError.self) { try await deafTask.value }
        #expect(deaf.link(.system)?.closed == true)
        #expect(deaf.link(.cellular)?.closed == true)
    }

    // MARK: Kết nối thật trên 127.0.0.1

    /// Máy chủ HTTP giả: đọc hết yêu cầu (theo Content-Length) rồi gửi các mẩu trả lời, mỗi mẩu cách nhau một chút.
    private final class FakeServer: @unchecked Sendable {
        private let listener: NWListener
        private let queue = DispatchQueue(label: "test.fake-server")
        private let lock = NSLock()
        private var received = Data()
        let reply: [Data]
        let closeAfter: Bool

        init(reply: [String], closeAfter: Bool = true) throws {
            self.reply = reply.map { Data($0.utf8) }
            self.closeAfter = closeAfter
            let parameters = NWParameters.tcp
            parameters.requiredInterfaceType = .loopback
            listener = try NWListener(using: parameters, on: .any)
        }

        var request: String { lock.withLock { String(decoding: received, as: UTF8.self) } }

        func start() async throws -> Int {
            let ready = OneShot<Int>()
            listener.stateUpdateHandler = { [listener] state in
                switch state {
                case .ready: ready.finish(.success(Int(listener.port?.rawValue ?? 0)))
                case .failed(let error): ready.finish(.failure(error))
                default: break
                }
            }
            listener.newConnectionHandler = { [weak self] connection in
                guard let self else { return }
                connection.start(queue: self.queue)
                self.read(connection)
            }
            listener.start(queue: queue)
            return try await ready.wait()
        }

        func stop() { listener.cancel() }

        private func read(_ connection: NWConnection) {
            connection.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { [weak self] data, _, complete, error in
                guard let self else { return }
                let whole: Bool = self.lock.withLock {
                    if let data { self.received.append(data) }
                    let text = String(decoding: self.received, as: UTF8.self)
                    guard let split = text.range(of: "\r\n\r\n") else { return false }
                    let head = text[..<split.lowerBound].lowercased()
                    let length = head.components(separatedBy: "\r\n").first { $0.hasPrefix("content-length:") }
                        .flatMap { Int($0.dropFirst("content-length:".count).trimmingCharacters(in: .whitespaces)) } ?? 0
                    return self.received.count - text[..<split.upperBound].utf8.count >= length
                }
                if whole { self.answer(connection, 0) } else if !complete, error == nil { self.read(connection) }
            }
        }

        private func answer(_ connection: NWConnection, _ index: Int) {
            guard index < reply.count else {
                if closeAfter { connection.send(content: nil, contentContext: .finalMessage, isComplete: true, completion: .idempotent) }
                return
            }
            connection.send(content: reply[index], completion: .contentProcessed { [weak self] _ in
                self?.queue.asyncAfter(deadline: .now() + 0.05) { self?.answer(connection, index + 1) }
            })
        }
    }

    private static func loopbackRequest(port: Int) -> URLRequest {
        var request = Self.request(#"{"anh":"..."}"#)
        request.url = URL(string: "http://127.0.0.1:\(port)/v1/messages")
        return request
    }

    @Test func aRealConnectionCarriesTheRequestAndAChunkedAnswerInPieces() async throws {
        let server = try FakeServer(reply: ["HTTP/1.1 200 OK\r\nTransfer-", "Encoding: chunked\r\n\r\n6\r\n{\"ok\":", "\r\n5\r\ntrue}\r\n0\r\n\r\n"],
                                    closeAfter: false)
        let port = try await server.start()
        defer { server.stop() }
        let link = try await ParcelSlipNetworkLink.open(host: "127.0.0.1", port: port, secure: false, interface: .loopback)
        defer { link.close() }
        let (body, response) = try await link.exchange(Self.loopbackRequest(port: port), timeout: 5)
        #expect(response.statusCode == 200)
        #expect(String(decoding: body, as: UTF8.self) == #"{"ok":true}"#)
        // Trả lời đủ là xong, không đợi máy chủ đóng.
        #expect(server.request.hasPrefix("POST /v1/messages HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\n"))
        #expect(server.request.hasSuffix("\r\n\r\n" + #"{"anh":"..."}"#))
    }

    @Test func aRealConnectionReportsACutAnswerAndASilentServer() async throws {
        // Máy chủ đóng giữa chừng.
        let cut = try FakeServer(reply: ["HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{\"ok\""])
        let cutPort = try await cut.start()
        defer { cut.stop() }
        let link = try await ParcelSlipNetworkLink.open(host: "127.0.0.1", port: cutPort, secure: false, interface: .loopback)
        await #expect(throws: URLError(.networkConnectionLost)) {
            try await link.exchange(Self.loopbackRequest(port: cutPort), timeout: 5)
        }
        link.close()

        // Máy chủ nhận rồi im: hết giờ thì báo, không treo.
        let silent = try FakeServer(reply: [], closeAfter: false)
        let silentPort = try await silent.start()
        defer { silent.stop() }
        let quiet = try await ParcelSlipNetworkLink.open(host: "127.0.0.1", port: silentPort, secure: false, interface: .loopback)
        defer { quiet.close() }
        await #expect(throws: URLError(.timedOut)) {
            try await quiet.exchange(Self.loopbackRequest(port: silentPort), timeout: 0.5)
        }
    }

    @Test func aRealConnectionThatCannotOpenSaysSoQuickly() async throws {
        // Cổng không ai nghe: kết nối báo chờ (bị từ chối) và hỏng ngay, không ngồi chờ hết hạn.
        let server = try FakeServer(reply: [])
        let port = try await server.start()
        server.stop()
        try await Task.sleep(for: .milliseconds(100))
        let clock = ContinuousClock()
        let started = clock.now
        await #expect(throws: ParcelSlipLinkFailure.self) {
            _ = try await ParcelSlipNetworkLink.open(host: "127.0.0.1", port: port, secure: false, interface: .loopback)
        }
        #expect(clock.now - started < .seconds(3))
        // Có kiên nhẫn (đường 4G) thì chờ đủ rồi mới hỏng.
        let patientStart = clock.now
        await #expect(throws: ParcelSlipLinkFailure.self) {
            _ = try await ParcelSlipNetworkLink.open(host: "127.0.0.1", port: port, secure: false, interface: .loopback,
                                                    patience: .milliseconds(400))
        }
        #expect(clock.now - patientStart >= .milliseconds(380))
    }

    @Test func networkErrorsBecomeURLErrorsTheReaderKnows() {
        #expect(ParcelSlipNetworkLink.urlError(.posix(.ENETDOWN)) == URLError(.notConnectedToInternet))
        #expect(ParcelSlipNetworkLink.urlError(.posix(.ETIMEDOUT)) == URLError(.timedOut))
        #expect(ParcelSlipNetworkLink.urlError(.posix(.ECONNREFUSED)) == URLError(.cannotConnectToHost))
        #expect(ParcelSlipNetworkLink.urlError(.posix(.ECANCELED)) == URLError(.cancelled))
        #expect(ParcelSlipNetworkLink.urlError(.dns(-65554)) == URLError(.cannotFindHost))
        #expect(ParcelSlipNetworkLink.urlError(.tls(-9808)) == URLError(.secureConnectionFailed))
    }

    // MARK: Ảnh

    /// Ảnh nhỏ nhất bộ đọc nhận được.
    private static func tinyImage() throws -> Data {
        let context = try #require(CGContext(data: nil, width: 8, height: 8, bitsPerComponent: 8, bytesPerRow: 0,
                                             space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 8, height: 8))
        let image = try #require(context.makeImage())
        let output = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(output, "public.png" as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, nil)
        #expect(CGImageDestinationFinalize(destination))
        return output as Data
    }
}

private extension Array where Element == String {
    var pair: (String, String)? { count == 2 ? (self[0], self[1]) : nil }
}
