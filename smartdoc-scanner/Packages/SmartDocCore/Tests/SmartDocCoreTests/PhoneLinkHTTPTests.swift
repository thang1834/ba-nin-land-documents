import Foundation
import Network
import Testing
@testable import SmartDocCore

@Suite struct HTTPParserTests {
    private func parse(_ text: String) throws -> (request: HTTPRequest, headEnd: Int)? {
        try HTTPParser.parseHead(Data(text.utf8))
    }

    @Test func incompleteHeadReturnsNil() throws {
        #expect(try parse("GET / HTTP/1.1\r\nHost: a\r\n") == nil)
        #expect(try parse("") == nil)
    }

    @Test func completeHeadGivesRequestAndHeadEnd() throws {
        let head = "POST /upload HTTP/1.1\r\nHost: mac\r\nContent-Length: 5\r\n\r\n"
        let parsed = try #require(try parse(head + "hello"))
        #expect(parsed.headEnd == head.utf8.count)
        #expect(parsed.request.method == "POST")
        #expect(parsed.request.path == "/upload")
        #expect(parsed.request.body.isEmpty)
        #expect(parsed.request.contentLength == 5)
    }

    @Test func headEndCountsFromSliceStart() throws {
        let data = Data("xxGET / HTTP/1.1\r\n\r\n".utf8).dropFirst(2)
        let parsed = try #require(try HTTPParser.parseHead(data))
        #expect(parsed.headEnd == data.count)
    }

    @Test func decodesQuery() throws {
        let parsed = try #require(try parse("GET /join?name=L%C3%A2n%20Anh&b=a+b&c=1%2B1&b=second&flag HTTP/1.1\r\n\r\n"))
        #expect(parsed.request.path == "/join")
        #expect(parsed.request.query["name"] == "Lân Anh")
        #expect(parsed.request.query["b"] == "a b")
        #expect(parsed.request.query["c"] == "1+1")
        #expect(parsed.request.query["flag"] == "")
    }

    @Test func rawVietnameseInQueryStaysIntact() throws {
        let parsed = try #require(try parse("GET /join?name=Nguyễn+Văn HTTP/1.1\r\n\r\n"))
        #expect(parsed.request.query["name"] == "Nguyễn Văn")
    }

    @Test func headerKeysAreLowercasedAndValuesTrimmed() throws {
        let parsed = try #require(try parse("POST /u HTTP/1.1\r\nContent-Type:  image/jpeg \r\nX-Thing:a:b\r\n\r\n"))
        #expect(parsed.request.headers["content-type"] == "image/jpeg")
        #expect(parsed.request.contentType == "image/jpeg")
        #expect(parsed.request.headers["x-thing"] == "a:b")
        #expect(parsed.request.contentLength == 0)
    }

    @Test func badContentLengthIsZero() throws {
        let parsed = try #require(try parse("POST / HTTP/1.1\r\nContent-Length: abc\r\n\r\n"))
        #expect(parsed.request.contentLength == 0)
        let negative = try #require(try parse("POST / HTTP/1.1\r\nContent-Length: -4\r\n\r\n"))
        #expect(negative.request.contentLength == 0)
    }

    @Test func absoluteURLTargetKeepsOnlyPath() throws {
        let parsed = try #require(try parse("GET http://192.168.1.5:8787/state?lane=ab HTTP/1.1\r\n\r\n"))
        #expect(parsed.request.path == "/state")
        #expect(parsed.request.query == ["lane": "ab"])
        let bare = try #require(try parse("GET http://192.168.1.5:8787 HTTP/1.1\r\n\r\n"))
        #expect(bare.request.path == "/")
    }

    @Test func malformedRequestLineThrows() {
        for line in ["GET /\r\n\r\n", " / HTTP/1.1\r\n\r\n", "GET  / HTTP/1.1\r\n\r\n", "GET / FTP\r\n\r\n", "\r\n\r\n"] {
            #expect(throws: HTTPParseError.malformedRequestLine) { try parse(line) }
        }
    }

    @Test func headerWithoutColonThrows() {
        #expect(throws: HTTPParseError.malformedHeader) { try parse("GET / HTTP/1.1\r\nHost a\r\n\r\n") }
        #expect(throws: HTTPParseError.malformedHeader) { try parse("GET / HTTP/1.1\r\n: x\r\n\r\n") }
    }

    @Test func headTooLargeThrows() throws {
        let big = "GET / HTTP/1.1\r\nX: " + String(repeating: "a", count: HTTPParser.maxHeadBytes)
        #expect(throws: HTTPParseError.headTooLarge) { try parse(big) }
        #expect(throws: HTTPParseError.headTooLarge) { try parse(big + "\r\n\r\n") }
        // Vừa dưới giới hạn mà chưa xong thì còn chờ.
        #expect(try parse(String(repeating: "a", count: HTTPParser.maxHeadBytes)) == nil)
    }
}

@Suite struct HTTPResponseTests {
    private func text(_ response: HTTPResponse) -> String { String(decoding: response.serialized(), as: UTF8.self) }

    @Test func serializedCountsUTF8BytesAndCloses() {
        let response = HTTPResponse.text("Đã nhận", status: 200)
        let wire = text(response)
        #expect(wire.hasPrefix("HTTP/1.1 200 OK\r\n"))
        #expect(wire.contains("Content-Type: text/plain; charset=utf-8\r\n"))
        #expect(wire.contains("Content-Length: \("Đã nhận".utf8.count)\r\n"))
        #expect(wire.contains("Connection: close\r\n"))
        #expect(wire.hasSuffix("\r\n\r\nĐã nhận"))
    }

    @Test func reasonPhrases() {
        let table = [200: "OK", 204: "No Content", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                     405: "Method Not Allowed", 411: "Length Required", 413: "Payload Too Large",
                     500: "Internal Server Error", 418: "Status"]
        for (status, reason) in table {
            #expect(text(HTTPResponse(status: status)).hasPrefix("HTTP/1.1 \(status) \(reason)\r\n"))
        }
    }

    @Test func callerLengthHeadersDoNotDuplicate() {
        let wire = text(HTTPResponse(status: 200, headers: [("Content-Length", "99"), ("Connection", "keep-alive")],
                                     body: Data("ab".utf8)))
        #expect(wire.components(separatedBy: "Content-Length").count == 2)
        #expect(wire.contains("Content-Length: 2\r\n"))
        #expect(!wire.contains("keep-alive"))
    }

    @Test func htmlHasNoStore() {
        let wire = text(.html("<p>xin chào</p>"))
        #expect(wire.contains("Content-Type: text/html; charset=utf-8\r\n"))
        #expect(wire.contains("Cache-Control: no-store\r\n"))
    }

    @Test func jsonEncodesStruct() throws {
        struct Reply: Codable, Equatable { let ok: Bool; let message: String }
        let response = HTTPResponse.json(Reply(ok: true, message: "Đã nhận GCN"), status: 200)
        #expect(response.status == 200)
        #expect(response.headers.contains { $0.name == "Content-Type" && $0.value == "application/json; charset=utf-8" })
        #expect(response.headers.contains { $0.name == "Cache-Control" && $0.value == "no-store" })
        #expect(try JSONDecoder().decode(Reply.self, from: response.body) == Reply(ok: true, message: "Đã nhận GCN"))
    }
}

@Suite struct LANAddressTests {
    private typealias I = LANAddress.Interface

    @Test func prefersEn0ThenLowestEn() {
        #expect(LANAddress.choose([I(name: "utun3", address: "10.0.0.2"), I(name: "en1", address: "192.168.1.9"),
                                   I(name: "en0", address: "192.168.1.5")]) == "192.168.1.5")
        #expect(LANAddress.choose([I(name: "en10", address: "10.1.1.10"), I(name: "en2", address: "10.1.1.2"),
                                   I(name: "bridge0", address: "10.1.1.1")]) == "10.1.1.2")
        #expect(LANAddress.choose([I(name: "bridge0", address: "10.1.1.1")]) == "10.1.1.1")
    }

    @Test func emptyGivesNil() {
        #expect(LANAddress.choose([]) == nil)
        #expect(LANAddress.choose([I(name: "en0", address: "")]) == nil)
    }

    @Test func listingDoesNotThrowAndSkipsLoopback() {
        let interfaces = LANAddress.ipv4Interfaces()
        #expect(!interfaces.contains { $0.address.hasPrefix("127.") || $0.address.hasPrefix("169.254.") })
        #expect(LANAddress.primaryIPv4() == LANAddress.choose(interfaces))
    }
}

/// Ghi lại các yêu cầu handler nhận được, an toàn giữa các Task.
private actor Recorder {
    var requests: [HTTPRequest] = []
    func add(_ request: HTTPRequest) { requests.append(request) }
}

/// Kết nối TCP thô để gửi những thứ URLSession không cho (Content-Length giả, chunked, rác).
private final class RawClient: @unchecked Sendable {
    let connection: NWConnection
    private let queue = DispatchQueue(label: "smartdoc.test.raw")

    init(port: UInt16) {
        connection = NWConnection(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!, using: .tcp)
    }

    private var opening: CheckedContinuation<Void, Error>?

    func open() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            opening = continuation
            connection.stateUpdateHandler = { [self] state in
                guard let waiter = opening else { return }
                switch state {
                case .ready:
                    opening = nil
                    waiter.resume()
                case .failed(let error), .waiting(let error):
                    opening = nil
                    waiter.resume(throwing: error)
                default:
                    break
                }
            }
            connection.start(queue: queue)
        }
    }

    func send(_ text: String) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            connection.send(content: Data(text.utf8), completion: .contentProcessed { error in
                if let error { continuation.resume(throwing: error) } else { continuation.resume() }
            })
        }
    }

    /// Đọc tới khi chuỗi nhận được chứa `marker`, hoặc tới khi máy chủ đóng nếu `marker` nil.
    func read(until marker: String? = nil) async -> String {
        var collected = Data()
        while true {
            let (data, done) = await withCheckedContinuation { (continuation: CheckedContinuation<(Data?, Bool), Never>) in
                connection.receive(minimumIncompleteLength: 1, maximumLength: 64 * 1024) { data, _, isComplete, error in
                    continuation.resume(returning: (data, isComplete || error != nil))
                }
            }
            if let data { collected.append(data) }
            let text = String(decoding: collected, as: UTF8.self)
            if let marker, text.contains(marker) { return text }
            if done { return text }
        }
    }

    func close() { connection.cancel() }
}

@Suite(.serialized) struct PhoneLinkServerTests {
    private func session() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 5
        configuration.connectionProxyDictionary = [:]
        return URLSession(configuration: configuration)
    }

    private func url(_ server: PhoneLinkServer, _ path: String) -> URL {
        URL(string: "http://127.0.0.1:\(server.port)\(path)")!
    }

    @Test func postDeliversMethodPathQueryAndBody() async throws {
        let recorder = Recorder()
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { request in
            await recorder.add(request)
            return .json(["got": request.body.count])
        }
        defer { server.stop() }
        #expect(server.port != 0)

        let body = Data((0..<(3 * 1024 * 1024)).map { UInt8(truncatingIfNeeded: $0 &* 31) })
        var request = URLRequest(url: url(server, "/upload?lane=ab12&kind=GCN"))
        request.httpMethod = "POST"
        request.setValue("image/jpeg", forHTTPHeaderField: "Content-Type")
        let (data, response) = try await session().upload(for: request, from: body)
        #expect((response as? HTTPURLResponse)?.statusCode == 200)
        #expect(try JSONDecoder().decode([String: Int].self, from: data) == ["got": body.count])

        let received = try #require(await recorder.requests.first)
        #expect(received.method == "POST")
        #expect(received.path == "/upload")
        #expect(received.query == ["lane": "ab12", "kind": "GCN"])
        #expect(received.body.count == body.count)
        #expect(received.body == body)
        #expect(received.contentType == "image/jpeg")
    }

    @Test func getReturnsHTML() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { _ in .html("<p>Xin chào</p>") }
        defer { server.stop() }
        let (data, response) = try await session().data(from: url(server, "/"))
        let http = try #require(response as? HTTPURLResponse)
        #expect(http.statusCode == 200)
        #expect(http.value(forHTTPHeaderField: "Content-Type") == "text/html; charset=utf-8")
        #expect(String(decoding: data, as: UTF8.self) == "<p>Xin chào</p>")
    }

    @Test func oversizedContentLengthGets413WithoutHandler() async throws {
        let recorder = Recorder()
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { request in
            await recorder.add(request)
            return .text("ok", status: 200)
        }
        defer { server.stop() }
        let client = RawClient(port: server.port)
        defer { client.close() }
        try await client.open()
        try await client.send("POST /upload?lane=ab HTTP/1.1\r\nHost: mac\r\n"
                              + "Content-Length: \(PhoneLinkServer.maxBodyBytes + 1)\r\n\r\nabc")
        let reply = await client.read()
        #expect(reply.hasPrefix("HTTP/1.1 413 Payload Too Large\r\n"))
        #expect(await recorder.requests.isEmpty)
    }

    @Test func chunkedGets411AndGarbageGets400() async throws {
        let recorder = Recorder()
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { request in
            await recorder.add(request)
            return .text("ok", status: 200)
        }
        defer { server.stop() }

        let chunked = RawClient(port: server.port)
        defer { chunked.close() }
        try await chunked.open()
        try await chunked.send("POST /upload HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n0\r\n\r\n")
        #expect(await chunked.read().hasPrefix("HTTP/1.1 411 Length Required\r\n"))

        let garbage = RawClient(port: server.port)
        defer { garbage.close() }
        try await garbage.open()
        try await garbage.send("HELLO\r\n\r\n")
        #expect(await garbage.read().hasPrefix("HTTP/1.1 400 Bad Request\r\n"))
        #expect(await recorder.requests.isEmpty)
    }

    @Test func expectContinueGets100BeforeBody() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { request in
            .text(String(decoding: request.body, as: UTF8.self), status: 200)
        }
        defer { server.stop() }
        let client = RawClient(port: server.port)
        defer { client.close() }
        try await client.open()
        try await client.send("POST /upload HTTP/1.1\r\nContent-Length: 5\r\nExpect: 100-continue\r\n\r\n")
        #expect(await client.read(until: "\r\n\r\n") == "HTTP/1.1 100 Continue\r\n\r\n")
        try await client.send("hello")
        let reply = await client.read()
        #expect(reply.hasPrefix("HTTP/1.1 200 OK\r\n"))
        #expect(reply.hasSuffix("\r\n\r\nhello"))
    }

    @Test func twoParallelRequestsBothAnswered() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { request in
            // Handler chậm: nếu máy chủ xử lý tuần tự thì vẫn đúng, nhưng hai yêu cầu phải cùng được trả lời.
            try? await Task.sleep(for: .milliseconds(150))
            return .text(request.query["n"] ?? "", status: 200)
        }
        defer { server.stop() }
        let urls = session()
        async let first = urls.data(from: url(server, "/state?n=1"))
        async let second = urls.data(from: url(server, "/state?n=2"))
        let (a, b) = try await (first, second)
        #expect(String(decoding: a.0, as: UTF8.self) == "1")
        #expect(String(decoding: b.0, as: UTF8.self) == "2")
    }

    @Test func busyPortThrowsCannotListen() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { _ in .text("", status: 204) }
        defer { server.stop() }
        await #expect(throws: PhoneLinkError.cannotListen) {
            let second = try await PhoneLinkServer.start(host: "127.0.0.1", port: server.port) { _ in .text("", status: 204) }
            second.stop()
        }
    }

    @Test func stoppedServerRefusesNewConnections() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { _ in .text("ok", status: 200) }
        let target = url(server, "/")
        _ = try await session().data(from: target)
        server.stop()
        try await Task.sleep(for: .milliseconds(100))
        await #expect(throws: (any Error).self) { _ = try await session().data(from: target) }
    }

    @Test func stopClosesOpenConnections() async throws {
        let server = try await PhoneLinkServer.start(host: "127.0.0.1") { _ in .text("ok", status: 200) }
        let client = RawClient(port: server.port)
        defer { client.close() }
        try await client.open()
        try await client.send("POST /upload HTTP/1.1\r\nContent-Length: 10\r\n\r\nab")
        try await Task.sleep(for: .milliseconds(100))
        server.stop()
        // Máy chủ đóng giữa chừng: không có câu trả lời nào, đọc kết thúc thay vì treo 30 giây.
        #expect(await client.read() == "")
    }
}
