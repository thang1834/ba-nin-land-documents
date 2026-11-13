import Foundation
import JavaScriptCore
import Testing
@testable import SmartDocCore

/// App giả: giữ trạng thái đơn đang mở và ghi lại hub đã giao gì, theo thứ tự nào.
@MainActor
private final class FakeForm {
    var state = FormLinkState(form: "don-a1")
    var received: [(item: FormLinkItem, bytes: Data)] = []
    var removed: [FormLinkItem] = []
    /// "vào truoc", "ra truoc"…: hai việc chồng nhau sẽ lộ ra ở thứ tự.
    var log: [String] = []
    /// Mục bị giữ lại giữa chừng `receive` cho tới khi test gọi `release`: dựng cảnh "Mac đang xử lý" mà không dựa đồng hồ.
    var held: Set<FormLinkItem> = []
    private var waiters: [FormLinkItem: CheckedContinuation<Void, Never>] = [:]
    var repliesWithState = true

    func release(_ item: FormLinkItem) {
        held.remove(item)
        waiters.removeValue(forKey: item)?.resume()
    }

    var backend: FormLinkHub.Backend {
        FormLinkHub.Backend(
            receive: { [self] item, data in
                log.append("vào \(item.rawValue)")
                if held.contains(item) { await withCheckedContinuation { waiters[item] = $0 } }
                received.append((item, data))
                state.revision += 1
                state.items[item.rawValue] = .init(cropped: true)
                log.append("ra \(item.rawValue)")
                return FormLinkReply(ok: true, message: "Đã nhận \(item.title.lowercased()).", state: repliesWithState ? state : nil)
            },
            remove: { [self] item in
                log.append("bỏ \(item.rawValue)")
                removed.append(item)
                state.revision += 1
                state.items[item.rawValue] = nil
                return FormLinkReply(ok: true, message: "Đã bỏ \(item.title.lowercased()).", state: state)
            },
            state: { [self] in state })
    }
}

@Suite struct FormLinkRouterTests {
    private let token = "k7m2p9q4"
    private let image = Data([0xFF, 0xD8, 0xFF])

    private func route(_ method: String, _ path: String, _ query: [String: String] = [:], body: Data = Data()) -> FormLinkRoute {
        FormLinkRouter.route(HTTPRequest(method: method, path: path, query: query, body: body), token: token)
    }

    private func authed(_ extra: [String: String]) -> [String: String] { extra.merging(["t": token]) { a, _ in a } }

    private func isBadRequest(_ route: FormLinkRoute) -> Bool {
        if case .badRequest(let reason) = route { return !reason.isEmpty }
        return false
    }

    @Test func pageIsNeverForbidden() {
        #expect(route("GET", "/", ["t": token]) == .page(authorized: true))
        #expect(route("GET", "/") == .page(authorized: false))
        #expect(route("GET", "/", ["t": "wrong"]) == .page(authorized: false))
        #expect(route("POST", "/", ["t": token]) == .methodNotAllowed)
    }

    @Test func stateNeedsOnlyTheToken() {
        #expect(route("GET", "/state", authed([:])) == .state)
        #expect(route("POST", "/state", authed([:])) == .methodNotAllowed)
        #expect(route("GET", "/state") == .forbidden)
    }

    @Test func uploadCarriesItemAndForm() {
        for item in FormLinkItem.allCases {
            let query = authed(["item": item.rawValue, "form": "don-a1"])
            #expect(route("POST", "/upload", query, body: image) == .upload(item: item, form: "don-a1"))
            #expect(route("POST", "/remove", query) == .remove(item: item, form: "don-a1"))
        }
        #expect(route("GET", "/upload", authed(["item": "truoc", "form": "don-a1"]), body: image) == .methodNotAllowed)
        #expect(route("GET", "/remove", authed(["item": "truoc", "form": "don-a1"])) == .methodNotAllowed)
    }

    @Test func itemKeysAreTheOnesInTheContract() {
        #expect(FormLinkItem.allCases.map(\.rawValue) == ["truoc", "sau", "chu_ky", "phieu"])
        #expect(FormLinkItem.allCases.map(\.title) == ["Mặt trước", "Mặt sau", "Chữ ký", "Phiếu kê thửa"])
    }

    @Test func uploadRejectsBadParameters() {
        // Thiếu item, item lạ, item viết hoa, thiếu form, form rỗng.
        for query in [["form": "don-a1"], ["item": "GCN", "form": "don-a1"], ["item": "TRUOC", "form": "don-a1"],
                      ["item": "truoc"], ["item": "truoc", "form": ""]] {
            #expect(isBadRequest(route("POST", "/upload", authed(query), body: image)), "\(query) phải là badRequest")
            #expect(isBadRequest(route("POST", "/remove", authed(query))), "\(query) phải là badRequest")
        }
        #expect(isBadRequest(route("POST", "/upload", authed(["item": "sau", "form": "don-a1"]))), "thân rỗng phải là badRequest")
    }

    @Test func uploadOverTheLimitIsTooLarge() {
        let query = authed(["item": "truoc", "form": "don-a1"])
        #expect(route("POST", "/upload", query, body: Data(count: FormLinkHub.maxUpload)) == .upload(item: .front, form: "don-a1"))
        #expect(route("POST", "/upload", query, body: Data(count: FormLinkHub.maxUpload + 1)) == .tooLarge)
        #expect(FormLinkHub.maxUpload == 25 * 1024 * 1024)
        // Trần của hub phải nằm dưới trần của máy chủ, kẻo máy chủ cắt trước khi hub kịp trả lời bằng JSON.
        #expect(FormLinkHub.maxUpload < PhoneLinkServer.maxBodyBytes)
    }

    @Test func apiNeedsTheExactToken() {
        #expect(route("GET", "/state", ["t": "K7M2P9Q4"]) == .forbidden)
        #expect(route("GET", "/state", ["t": token + " "]) == .forbidden)
        #expect(route("POST", "/upload", ["item": "truoc", "form": "don-a1"], body: image) == .forbidden)
        #expect(route("POST", "/remove", ["t": "wrong", "item": "truoc", "form": "don-a1"]) == .forbidden)
        // Kiểm token trước tham số: không lộ cho người lạ biết tham số nào thiếu.
        #expect(route("POST", "/upload", ["t": "wrong"]) == .forbidden)
    }

    @Test func emptyTokenNeverMatches() {
        func bare(_ method: String, _ path: String, _ query: [String: String]) -> FormLinkRoute {
            FormLinkRouter.route(HTTPRequest(method: method, path: path, query: query, body: image), token: "")
        }
        #expect(bare("GET", "/", ["t": ""]) == .page(authorized: false))
        #expect(bare("GET", "/", [:]) == .page(authorized: false))
        #expect(bare("GET", "/state", ["t": ""]) == .forbidden)
        #expect(bare("POST", "/upload", ["t": "", "item": "truoc", "form": "don-a1"]) == .forbidden)
    }

    @Test func unknownPathsAreNotFound() {
        #expect(route("GET", "/favicon.ico", ["t": token]) == .notFound)
        #expect(route("POST", "/upload/x", ["t": token]) == .notFound)
        #expect(route("POST", "/join", ["t": token]) == .notFound)     // tuyến của hub cũ không có ở đây
        #expect(route("DELETE", "/nothing") == .notFound)
    }
}

@MainActor
@Suite struct FormLinkHubTests {
    private let token = "abcdefghjk"

    private func makeHub(_ form: FakeForm, token: String? = nil) -> FormLinkHub {
        FormLinkHub(token: token ?? self.token, address: "192.168.1.5", backend: form.backend)
    }

    private func get(_ path: String, _ query: [String: String] = [:]) -> HTTPRequest {
        HTTPRequest(method: "GET", path: path, query: query)
    }

    private func post(_ path: String, item: String?, form: String? = "don-a1", token: String? = nil, body: Data = Data())
        -> HTTPRequest {
        var query = ["t": token ?? self.token]
        if let item { query["item"] = item }
        if let form { query["form"] = form }
        return HTTPRequest(method: "POST", path: path, query: query, headers: ["content-type": "image/jpeg"], body: body)
    }

    private func reply(_ response: HTTPResponse) throws -> FormLinkReply {
        try JSONDecoder().decode(FormLinkReply.self, from: response.body)
    }

    private func header(_ response: HTTPResponse, _ name: String) -> String? {
        response.headers.first { $0.name.lowercased() == name.lowercased() }?.value
    }

    /// Nhường lượt tới khi điều kiện đúng. Hub, app giả và test cùng chạy trên MainActor nên không cần chờ theo đồng hồ.
    private func until(_ condition: () -> Bool) async {
        for _ in 0..<100_000 where !condition() { await Task.yield() }
    }

    /// Nhường đủ nhiều lượt để việc nào chạy được thì đã chạy tới chỗ phải chờ.
    private func settle() async {
        for _ in 0..<500 { await Task.yield() }
    }

    @Test func pageOnlyWorksWithTheToken() async throws {
        let hub = makeHub(FakeForm())
        for query in [[:], ["t": "nope"], ["t": ""]] {
            let bare = await hub.handle(get("/", query))
            let html = String(decoding: bare.body, as: UTF8.self)
            #expect(bare.status == 200)
            #expect(html.contains("Quét mã QR trên màn hình Mac để bắt đầu."))
            #expect(!html.contains("<script"))
        }
        let armed = await hub.handle(get("/", ["t": token]))
        let html = String(decoding: armed.body, as: UTF8.self)
        #expect(armed.status == 200)
        #expect(header(armed, "Content-Type") == "text/html; charset=utf-8")
        #expect(html.contains("/upload") && html.contains("\"\(token)\""))
    }

    @Test func stateIsTheAppsStateAsJSON() async throws {
        let form = FakeForm()
        form.state = FormLinkState(form: "don-a1", revision: 3,
                                   items: ["truoc": .init(cropped: true),
                                           "sau": .init(cropped: false, warnings: ["Chụp lại cho đủ bốn góc."])],
                                   name: "Nguyễn Văn Mẫu", number: "001099000001")
        let response = await makeHub(form).handle(get("/state", ["t": token]))
        #expect(response.status == 200)
        #expect(header(response, "Content-Type") == "application/json; charset=utf-8")
        #expect(header(response, "Cache-Control") == "no-store")
        let decoded = try JSONDecoder().decode(FormLinkState.self, from: response.body)
        #expect(decoded == form.state)
        // Đúng những khóa trang web đọc.
        let json = try #require(try JSONSerialization.jsonObject(with: response.body) as? [String: Any])
        #expect(Set(json.keys) == ["form", "revision", "items", "name", "number", "slip", "sheet", "next"])
        #expect(json["slip"] as? Bool == false)
        #expect(json["sheet"] as? Bool == false && json["next"] as? Bool == false)
        let back = try #require((json["items"] as? [String: Any])?["sau"] as? [String: Any])
        #expect(back["cropped"] as? Bool == false)
        #expect(back["warnings"] as? [String] == ["Chụp lại cho đủ bốn góc."])
        #expect((json["items"] as? [String: Any])?["chu_ky"] == nil)
    }

    @Test func uploadHandsTheItemAndTheBytesToTheApp() async throws {
        let form = FakeForm()
        let hub = makeHub(form)
        for (index, item) in FormLinkItem.allCases.enumerated() {
            let bytes = Data([UInt8(index), 7, 7])
            let response = await hub.handle(post("/upload", item: item.rawValue, body: bytes))
            let answer = try reply(response)
            #expect(response.status == 200)
            #expect(header(response, "Cache-Control") == "no-store")
            #expect(answer.ok)
            #expect(answer.message == "Đã nhận \(item.title.lowercased()).")
            #expect(answer.state?.items[item.rawValue] == .init(cropped: true))
            #expect(answer.state?.revision == index + 1)
            #expect(form.received.last?.item == item)
            #expect(form.received.last?.bytes == bytes)
        }
        #expect(form.received.map(\.item) == FormLinkItem.allCases)
        #expect(form.removed.isEmpty)
    }

    @Test func removeHandsTheItemToTheApp() async throws {
        let form = FakeForm()
        let hub = makeHub(form)
        _ = await hub.handle(post("/upload", item: "sau", body: Data([1])))
        let response = await hub.handle(post("/remove", item: "sau"))
        let answer = try reply(response)
        #expect(response.status == 200)
        #expect(answer.ok && answer.message == "Đã bỏ mặt sau.")
        #expect(answer.state?.items.isEmpty == true)
        #expect(form.removed == [.back])
        #expect(form.received.count == 1)
    }

    @Test func replyWithoutStateGetsTheCurrentOne() async throws {
        let form = FakeForm()
        form.repliesWithState = false
        let answer = try reply(await makeHub(form).handle(post("/upload", item: "truoc", body: Data([1]))))
        #expect(answer.state == form.state)
        #expect(answer.state?.items["truoc"] != nil)
    }

    @Test func anotherFormIs409WithTheNewStateAndNothingIsDelivered() async throws {
        let form = FakeForm()
        form.state = FormLinkState(form: "don-b2", revision: 0)
        let hub = makeHub(form)
        for path in ["/upload", "/remove"] {
            let response = await hub.handle(post(path, item: "truoc", form: "don-a1", body: path == "/upload" ? Data([1]) : Data()))
            let answer = try reply(response)
            #expect(response.status == 409)
            #expect(header(response, "Cache-Control") == "no-store")
            #expect(!answer.ok)
            #expect(answer.message == "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp.")
            #expect(answer.state == form.state)
        }
        #expect(form.received.isEmpty && form.removed.isEmpty && form.log.isEmpty)
    }

    @Test func noOpenFormAcceptsNothing() async throws {
        // Mac chưa mở đơn (mã rỗng): điện thoại gửi mã rỗng cũng không khớp.
        let form = FakeForm()
        form.state = FormLinkState(form: "")
        let hub = makeHub(form)
        let empty = await hub.handle(post("/upload", item: "truoc", form: "", body: Data([1])))
        #expect(empty.status == 400)
        let stale = await hub.handle(post("/upload", item: "truoc", form: "don-a1", body: Data([1])))
        #expect(stale.status == 409)
        #expect(form.received.isEmpty)
    }

    @Test func badRequestsAnswerWithAReason() async throws {
        let form = FakeForm()
        let hub = makeHub(form)
        let cases: [(HTTPRequest, Int)] = [
            (post("/upload", item: nil, body: Data([1])), 400),                 // thiếu item
            (post("/upload", item: "gcn", body: Data([1])), 400),               // item lạ
            (post("/upload", item: "truoc", form: nil, body: Data([1])), 400),  // thiếu form
            (post("/upload", item: "truoc"), 400),                              // thân trống
            (post("/remove", item: nil), 400),
            (post("/upload", item: "truoc", body: Data(count: FormLinkHub.maxUpload + 1)), 413)
        ]
        for (request, status) in cases {
            let response = await hub.handle(request)
            let answer = try reply(response)
            #expect(response.status == status, "\(request.path) \(request.query)")
            #expect(!answer.ok && !answer.message.isEmpty)
            #expect(header(response, "Cache-Control") == "no-store")
        }
        #expect(form.log.isEmpty)
    }

    @Test func wrongTokenIsForbiddenAndWrongMethodOrPathIsRefused() async throws {
        let form = FakeForm()
        let hub = makeHub(form)
        let forbidden = [get("/state", ["t": "nope"]), get("/state"),
                         post("/upload", item: "truoc", token: "nope", body: Data([1])),
                         post("/remove", item: "truoc", token: "")]
        for request in forbidden {
            let response = await hub.handle(request)
            let answer = try reply(response)
            #expect(response.status == 403, "\(request.path)")
            #expect(answer.ok == false)
            #expect(header(response, "Cache-Control") == "no-store")
        }
        let refused: [(HTTPRequest, Int)] = [
            (get("/upload", ["t": token, "item": "truoc", "form": "don-a1"]), 405),
            (HTTPRequest(method: "POST", path: "/state", query: ["t": token]), 405),
            (HTTPRequest(method: "POST", path: "/", query: ["t": token]), 405),
            (get("/thumb", ["t": token]), 404),
            (get("/favicon.ico"), 404)
        ]
        for (request, status) in refused {
            let response = await hub.handle(request)
            #expect(response.status == status, "\(request.method) \(request.path)")
        }
        #expect(form.log.isEmpty)
    }

    @Test func hubWithoutATokenLetsNobodyIn() async throws {
        let form = FakeForm()
        let hub = makeHub(form, token: "")
        let state = await hub.handle(get("/state", ["t": ""]))
        let upload = await hub.handle(post("/upload", item: "truoc", token: "", body: Data([1])))
        #expect(state.status == 403 && upload.status == 403)
        let page = await hub.handle(get("/", ["t": ""]))
        #expect(!String(decoding: page.body, as: UTF8.self).contains("<script"))
        #expect(form.log.isEmpty)
    }

    @Test func twoUploadsAtOnceRunOneAfterTheOther() async throws {
        let form = FakeForm()
        // Mac còn đang xử lý mặt trước; mặt sau tới ngay sau đó phải đợi mặt trước xong hẳn.
        form.held = [.front]
        let hub = makeHub(form)
        async let first = hub.handle(post("/upload", item: "truoc", body: Data([1])))
        await until { form.log == ["vào truoc"] }
        async let second = hub.handle(post("/upload", item: "sau", body: Data([2])))
        await settle()
        #expect(form.log == ["vào truoc"])
        form.release(.front)
        let (a, b) = await (first, second)
        #expect(a.status == 200 && b.status == 200)
        #expect(form.log == ["vào truoc", "ra truoc", "vào sau", "ra sau"])
        #expect(form.received.map(\.bytes) == [Data([1]), Data([2])])
        let (firstReply, secondReply) = (try reply(a), try reply(b))
        #expect(firstReply.state?.revision == 1)
        #expect(secondReply.state?.revision == 2)
    }

    @Test func removeWaitsBehindTheUploadBeforeIt() async throws {
        let form = FakeForm()
        form.held = [.signature]
        let hub = makeHub(form)
        async let upload = hub.handle(post("/upload", item: "chu_ky", body: Data([9])))
        await until { form.log == ["vào chu_ky"] }
        async let remove = hub.handle(post("/remove", item: "chu_ky"))
        await settle()
        #expect(form.log == ["vào chu_ky"])
        form.release(.signature)
        let (a, b) = await (upload, remove)
        #expect(a.status == 200 && b.status == 200)
        #expect(form.log == ["vào chu_ky", "ra chu_ky", "bỏ chu_ky"])
        #expect(form.state.items.isEmpty)
    }

    @Test func uploadQueuedBeforeANewFormIsRefused() async throws {
        let form = FakeForm()
        form.held = [.front]
        let hub = makeHub(form)
        async let first = hub.handle(post("/upload", item: "truoc", body: Data([1])))
        await until { form.log == ["vào truoc"] }
        async let second = hub.handle(post("/upload", item: "sau", body: Data([2])))
        await settle()
        // Mac bấm "Đơn mới" khi ảnh thứ hai còn chờ trong hàng: ảnh ấy không được vào đơn của người kế tiếp.
        form.state = FormLinkState(form: "don-b2")
        form.release(.front)
        let (a, b) = await (first, second)
        #expect(a.status == 200)
        #expect(b.status == 409)
        let refusal = try reply(b)
        #expect(refusal.state?.form == "don-b2")
        #expect(form.received.map(\.item) == [.front])
        #expect(form.log == ["vào truoc", "ra truoc"])
    }

    @Test func stateAnswersWhileAnUploadIsBeingProcessed() async throws {
        let form = FakeForm()
        form.held = [.front]
        let hub = makeHub(form)
        async let upload = hub.handle(post("/upload", item: "truoc", body: Data([1])))
        await until { form.log == ["vào truoc"] }
        // Trang hỏi /state mỗi 3 giây: câu hỏi ấy không xếp hàng sau ảnh đang xử lý.
        let asked = Task { @MainActor in
            let response = await hub.handle(get("/state", ["t": token]))
            form.log.append("đã trả lời state")
            return response
        }
        await settle()
        #expect(form.log == ["vào truoc", "đã trả lời state"])
        form.release(.front)
        let state = await asked.value
        #expect(state.status == 200)
        _ = await upload
        #expect(form.log == ["vào truoc", "đã trả lời state", "ra truoc"])
    }

    @Test func urlCarriesAddressPortAndToken() {
        let hub = makeHub(FakeForm())
        #expect(hub.url == "http://192.168.1.5:0/?t=abcdefghjk")
        #expect(FormLinkHub.preferredPort == 8788)
        #expect(FormLinkHub.preferredPort != PhoneLinkHub.preferredPort)
    }
}

/// Máy chủ thật trên 127.0.0.1 (không mở ra mạng, không hỏi tường lửa), gọi bằng URLSession như điện thoại gọi.
@MainActor
@Suite(.serialized) struct FormLinkNetworkTests {
    private let token = "k7m2p9q4ab"

    private func session() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 10
        configuration.connectionProxyDictionary = [:]
        return URLSession(configuration: configuration)
    }

    private func serve(_ form: FakeForm) async throws -> FormLinkHub {
        let hub = FormLinkHub(token: token, address: "127.0.0.1", backend: form.backend)
        let server = try await PhoneLinkServer.start(host: "127.0.0.1", handler: FormLinkHub.handler(for: hub))
        hub.attach(server)
        return hub
    }

    private func endpoint(_ hub: FormLinkHub, _ path: String, _ query: [String: String]) throws -> URL {
        var parts = try #require(URLComponents(string: "http://127.0.0.1:\(hub.port)\(path)"))
        parts.queryItems = query.sorted { $0.key < $1.key }.map { URLQueryItem(name: $0.key, value: $0.value) }
        return try #require(parts.url)
    }

    @Test func pageStateUploadAndRemoveOverRealHTTP() async throws {
        let form = FakeForm()
        let hub = try await serve(form)
        defer { hub.stop() }
        #expect(hub.port != 0)
        #expect(hub.url == "http://127.0.0.1:\(hub.port)/?t=\(token)")
        #expect(hub.qr?.width == 512)

        let (page, pageResponse) = try await session().data(from: try #require(URL(string: hub.url)))
        let html = String(decoding: page, as: UTF8.self)
        #expect((pageResponse as? HTTPURLResponse)?.statusCode == 200)
        #expect((pageResponse as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Type") == "text/html; charset=utf-8")
        #expect(html.contains("Đơn đăng ký đất đai") && html.contains("<canvas") && html.contains("\"\(token)\""))

        let (idle, idleResponse) = try await session().data(from: try endpoint(hub, "/", ["t": "khac"]))
        #expect((idleResponse as? HTTPURLResponse)?.statusCode == 200)
        #expect(String(decoding: idle, as: UTF8.self).contains("Quét mã QR trên màn hình Mac để bắt đầu."))

        // Chữ ký là PNG; thân đi nguyên vẹn tới app.
        let png = Data([0x89, 0x50, 0x4E, 0x47]) + Data((0..<50_000).map { UInt8(truncatingIfNeeded: $0 &* 7) })
        var upload = URLRequest(url: try endpoint(hub, "/upload", ["t": token, "item": "chu_ky", "form": "don-a1"]))
        upload.httpMethod = "POST"
        upload.setValue("image/png", forHTTPHeaderField: "Content-Type")
        let (uploaded, uploadResponse) = try await session().upload(for: upload, from: png)
        let http = try #require(uploadResponse as? HTTPURLResponse)
        #expect(http.statusCode == 200)
        #expect(http.value(forHTTPHeaderField: "Cache-Control") == "no-store")
        let answer = try JSONDecoder().decode(FormLinkReply.self, from: uploaded)
        #expect(answer.ok && answer.message == "Đã nhận chữ ký.")
        #expect(form.received.count == 1 && form.received.first?.item == .signature && form.received.first?.bytes == png)

        let (stateData, stateResponse) = try await session().data(from: try endpoint(hub, "/state", ["t": token]))
        #expect((stateResponse as? HTTPURLResponse)?.value(forHTTPHeaderField: "Cache-Control") == "no-store")
        let polled = try JSONDecoder().decode(FormLinkState.self, from: stateData)
        #expect(polled == form.state)
        #expect(form.state.items["chu_ky"] != nil)

        var remove = URLRequest(url: try endpoint(hub, "/remove", ["t": token, "item": "chu_ky", "form": "don-a1"]))
        remove.httpMethod = "POST"
        let (removed, removeResponse) = try await session().data(for: remove)
        #expect((removeResponse as? HTTPURLResponse)?.statusCode == 200)
        let removal = try JSONDecoder().decode(FormLinkReply.self, from: removed)
        #expect(removal.state?.items.isEmpty == true)
        #expect(form.removed == [.signature])
    }

    @Test func refusalsOverRealHTTP() async throws {
        let form = FakeForm()
        let hub = try await serve(form)
        defer { hub.stop() }
        func send(_ path: String, _ query: [String: String], method: String = "POST", body: Data = Data([1, 2, 3])) async throws
            -> (Int, FormLinkReply?) {
            var request = URLRequest(url: try endpoint(hub, path, query))
            request.httpMethod = method
            let (data, response) = method == "POST" ? try await session().upload(for: request, from: body)
                : try await session().data(for: request)
            return ((response as? HTTPURLResponse)?.statusCode ?? 0, try? JSONDecoder().decode(FormLinkReply.self, from: data))
        }
        let stale = try await send("/upload", ["t": token, "item": "truoc", "form": "don-cu"])
        #expect(stale.0 == 409)
        #expect(stale.1?.message == "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp.")
        #expect(stale.1?.state?.form == "don-a1")
        let wrongToken = try await send("/upload", ["t": "sai", "item": "truoc", "form": "don-a1"])
        let noItem = try await send("/upload", ["t": token, "form": "don-a1"])
        let noBody = try await send("/upload", ["t": token, "item": "truoc", "form": "don-a1"], body: Data())
        let wrongMethod = try await send("/state", ["t": token], method: "POST")
        let unknown = try await send("/nothing", ["t": token], method: "GET")
        #expect(wrongToken.0 == 403)
        #expect(noItem.0 == 400)
        #expect(noBody.0 == 400)
        #expect(wrongMethod.0 == 405)
        #expect(unknown.0 == 404)
        // Quá trần của hub nhưng dưới trần 40 MB của máy chủ: hub nhận đủ rồi trả 413 kèm câu cho người dùng.
        let big = try await send("/upload", ["t": token, "item": "truoc", "form": "don-a1"],
                                 body: Data(count: FormLinkHub.maxUpload + 1))
        #expect(big.0 == 413)
        #expect(big.1?.ok == false)
        #expect(form.log.isEmpty)
    }

    @Test func stoppedHubNoLongerAnswers() async throws {
        let form = FakeForm()
        let hub = try await serve(form)
        let state = try endpoint(hub, "/state", ["t": token])
        _ = try await session().data(from: state)
        hub.stop()
        try await Task.sleep(for: .milliseconds(100))
        await #expect(throws: (any Error).self) { _ = try await session().data(from: state) }
    }

    @Test func handlerOutlivingTheHubSaysItStopped() async throws {
        var hub: FormLinkHub? = FormLinkHub(token: token, address: "127.0.0.1", backend: FakeForm().backend)
        let handler = FormLinkHub.handler(for: try #require(hub))
        let alive = await handler(HTTPRequest(method: "GET", path: "/state", query: ["t": token]))
        #expect(alive.status == 200)
        hub = nil
        let gone = await handler(HTTPRequest(method: "GET", path: "/state", query: ["t": token]))
        #expect(gone.status == 503)
    }
}

@Suite struct FormLinkPageTests {
    private let token = "k7m2p9q4"

    private func script(_ html: String) throws -> String {
        let start = try #require(html.range(of: "<script>"))
        let end = try #require(html.range(of: "</script>"))
        return String(html[start.upperBound..<end.lowerBound])
    }

    @Test func embedsTheTokenOnceAsAJSString() {
        let html = FormLinkPage.html(token: token)
        #expect(html.components(separatedBy: token).count == 2)
        #expect(html.contains("var T=\"\(token)\""))
    }

    @Test func escapesHostileTokens() {
        let html = FormLinkPage.html(token: "a\"</script><b>'\\\n")
        #expect(!html.contains("</script><b>"))
        #expect(html.components(separatedBy: "</script>").count == 2)
        #expect(html.contains("var T=\"a\\\"\\u003c/script\\u003e\\u003cb\\u003e\\u0027\\\\\\u000a\""))
    }

    @Test func withoutTokenOnlyAsksToScan() {
        let html = FormLinkPage.html(token: nil)
        #expect(html.contains("Quét mã QR trên màn hình Mac để bắt đầu."))
        #expect(html.contains("Đơn đăng ký đất đai"))
        for needle in ["<script", "/upload", "/state", "<canvas", "<button"] { #expect(!html.contains(needle), "thừa \(needle)") }
    }

    @Test func loadsNothingFromOutside() {
        for html in [FormLinkPage.html(token: token), FormLinkPage.html(token: nil)] {
            for needle in ["http://", "https://", "//cdn", "src=", "@import", "url(", "<iframe", "rel=\"stylesheet\"", "@font-face"] {
                #expect(!html.contains(needle), "trang có \(needle)")
            }
            #expect(html.utf8.count < 40_000)
        }
    }

    @Test func neverBuildsHTMLFromStrings() throws {
        let html = FormLinkPage.html(token: token)
        for needle in ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"] {
            #expect(!html.contains(needle), "trang dùng \(needle)")
        }
        #expect(html.contains("textContent"))
    }

    @Test func hasTheItemsInOrderEachWithItsControls() throws {
        let html = FormLinkPage.html(token: token)
        #expect(html.contains("<h1>Đơn đăng ký đất đai</h1>"))
        var last = html.startIndex
        // Theo thứ tự làm một đơn: hai mặt thẻ, phiếu kê thửa (chỉ hiện ở đơn nhiều thửa), rồi ký.
        for item in [FormLinkItem.front, .back, .slip, .signature] {
            let key = item.rawValue
            let heading = try #require(html.range(of: "<h2>\(item.title)</h2>"), "thiếu thẻ \(item.title)")
            #expect(heading.lowerBound > last, "\(item.title) sai thứ tự")
            last = heading.lowerBound
            for id in ["c_", "s_", "w_", "n_", "b_", "d_"] {
                #expect(html.components(separatedBy: "id=\"\(id)\(key)\"").count == 2, "thiếu \(id)\(key)")
            }
        }
        #expect(html.contains("ITEMS=[\"truoc\",\"sau\",\"chu_ky\"]"))
        #expect(html.contains("SIG=\"chu_ky\""))
        #expect(html.contains("SLIP=\"phieu\""))
        #expect(html.contains("LABEL={\"truoc\":\"mặt trước\",\"sau\":\"mặt sau\",\"chu_ky\":\"chữ ký\",\"phieu\":\"phiếu kê thửa\"}"))
        // Thẻ phiếu ẩn sẵn, các thẻ khác không.
        #expect(html.contains("<div class=\"card\" id=\"c_phieu\" hidden>"))
        #expect(html.contains("<div class=\"card\" id=\"c_truoc\">"))
        for needle in ["Chưa có", "Đã gửi ✓", "Cần chụp lại", "Đang gửi…", "Bỏ ảnh", "Chụp mặt trước", "Chụp mặt sau", "Ký tên",
                       "\"Đã đọc: \"", "Đơn mới — chụp cho người kế tiếp.", "Mất kết nối với Mac. Đang thử lại…"] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
    }

    @Test func opensTheRearCameraAndTalksToEveryEndpoint() {
        let html = FormLinkPage.html(token: token)
        for needle in ["type=\"file\"", "accept=\"image/*\"", "capture=\"environment\"", "\"/state\"", "\"/upload\"", "\"/remove\"",
                       "setInterval(refresh,3000)", "\"visibilitychange\"", "MAX=\(FormLinkHub.maxUpload)", "blob.size>MAX",
                       "AbortController", "role=\"status\" aria-live=\"polite\"", "prefers-color-scheme", "viewport-fit=cover",
                       "lang=\"vi\""] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
    }

    @Test func signingPadIsFullScreenWhiteAndTouchSafe() {
        let html = FormLinkPage.html(token: token)
        for needle in [
            "<canvas id=\"ink\"",
            "#pad{position:fixed;top:0;left:0;right:0;bottom:0;",      // toàn màn hình
            "background:#fff;color:#1c1c1e;",                           // nền trắng kể cả giao diện tối
            "touch-action:none",                                        // ký không làm cuộn trang
            "\"pointerdown\"", "\"pointermove\"", "\"pointerup\"", "\"pointercancel\"", "setPointerCapture",
            "getCoalescedEvents",                                       // lấy đủ điểm khi ngón tay đi nhanh
            "\"touchstart\"",                                           // Safari cũ không có pointer events
            "ctx.lineWidth=3", "ctx.lineCap=\"round\"", "ctx.lineJoin=\"round\"", "quadraticCurveTo",
            "id=\"base\"",                                              // đường kẻ mờ làm chuẩn
            ">Hủy</button>", ">Ký lại</button>", ">Xong</button>",
            "JSON.stringify({w:W,h:H,s:s})",                           // gửi nét, không gửi ảnh
            "Chưa có nét ký",
            "rotate(90deg)",                                            // máy cầm dọc: khung quay ngang
            "history.pushState"                                         // nút lùi đóng khung, không rời trang
        ] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
        // Khung ký không tô nền lên canvas: nền trắng và đường kẻ là của trang.
        #expect(!html.contains("fillRect"))
    }

    @Test func buttonsAreTallEnoughForAThumb() {
        let html = FormLinkPage.html(token: token)
        #expect(html.contains("button{font:inherit;font-size:20px;font-weight:600;border:0;border-radius:16px;min-height:60px;"))
        #expect(html.contains("#pbar button{flex:1;min-height:56px;"))
    }

    @Test func scriptParsesAndStaysES5() throws {
        let code = try script(FormLinkPage.html(token: token))
        let context = try #require(JSContext())
        var problems: [String] = []
        context.exceptionHandler = { _, value in problems.append(value?.toString() ?? "?") }
        // Chỉ phân tích cú pháp, không chạy: dựng thành thân hàm.
        context.setObject(code, forKeyedSubscript: "__code" as NSString)
        context.evaluateScript("new Function(__code)")
        #expect(problems.isEmpty, "script lỗi cú pháp: \(problems)")
        // Safari cũ: không hàm mũi tên, let/const, chuỗi mẫu, class, async.
        for pattern in ["=>", "`", #"\blet\s"#, #"\bconst\s"#, #"\bclass\s"#, #"\basync\s"#, #"\bawait\s"#, #"\.\.\."#] {
            #expect(code.range(of: pattern, options: .regularExpression) == nil, "script dùng \(pattern)")
        }
    }
}

/// Chạy script của trang trong JavaScriptCore với một DOM giả vừa đủ, để kiểm hành vi của trang mà không cần trình duyệt.
private final class PageRig {
    let context: JSContext
    private(set) var problems: [String] = []

    /// DOM giả: phần tử nhớ textContent/hidden/className, canvas ghi lại lệnh vẽ, fetch treo tới khi test trả lời.
    private static let dom = #"""
    var window=this,__els={},__timers=[],__req=[],__bad=[],__hist=[],__confirm=true,__asked="";
    function El(id){this.id=id;this.hidden=false;this._t="";this.className="";this.disabled=false;this.style={};this.kids=[];
    this.value="";this.on={};this.clientWidth=0;this.clientHeight=0;this.clicks=0;this.rect=null;this.calls=[];}
    Object.defineProperty(El.prototype,"textContent",{
    get:function(){return this.kids.length?this.kids.map(function(k){return k.textContent;}).join("\n"):this._t;},
    set:function(v){this._t=String(v);this.kids=[];}});
    Object.defineProperty(El.prototype,"innerHTML",{set:function(){__bad.push("innerHTML");}});
    El.prototype.appendChild=function(c){this.kids.push(c);return c;};
    El.prototype.addEventListener=function(t,f){this.on[t]=f;};
    El.prototype.click=function(){this.clicks++;};
    El.prototype.getBoundingClientRect=function(){return this.rect||{left:0,top:0,right:this.clientWidth,bottom:this.clientHeight};};
    El.prototype.setPointerCapture=function(){};
    El.prototype.getContext=function(){var c=this.calls;return {save:function(){},restore:function(){},beginPath:function(){},
    stroke:function(){},fill:function(){},setTransform:function(a){if(a!==1)c.push(["scale",a]);},
    clearRect:function(){c.push(["clear"]);},arc:function(x,y,r){c.push(["dot",x,y,r]);},
    moveTo:function(x,y){c.push(["move",x,y]);},lineTo:function(x,y){c.push(["line",x,y]);},
    quadraticCurveTo:function(a,b,x,y){c.push(["curve",a,b,x,y]);}};};
    El.prototype.toBlob=function(done,type){done({size:2048,type:type,png:true});};
    var document={visibilityState:"visible",hidden:false,on:{},
    getElementById:function(id){return __els[id]||(__els[id]=new El(id));},
    createElement:function(t){return new El(t);},
    addEventListener:function(t,f){this.on[t]=f;}};
    window.on={};window.addEventListener=function(t,f){window.on[t]=f;};
    window.PointerEvent=function(){};window.devicePixelRatio=2;window.pageYOffset=0;window.scrollTo=function(){};
    function setInterval(f,ms){__timers.push({f:f,ms:ms,on:true});return __timers.length;}
    function clearInterval(i){if(__timers[i-1])__timers[i-1].on=false;}
    function setTimeout(){return 0;}
    function clearTimeout(){}
    function confirm(t){__asked=t;return __confirm;}
    var history={pushState:function(){__hist.push("push");},back:function(){__hist.push("back");}};
    function fetch(u,o){var r={url:u,o:o||{},done:false};r.p=new Promise(function(a,b){r.yes=a;r.no=b;});__req.push(r);return r.p;}
    function __next(){for(var i=0;i<__req.length;i++)if(!__req[i].done)return __req[i];throw new Error("không có yêu cầu nào đang chờ");}
    function __answer(status,body){var r=__next();r.done=true;
    r.yes({ok:status>=200&&status<300,status:status,json:function(){return Promise.resolve(JSON.parse(body));}});}
    function __drop(){var r=__next();r.done=true;r.no(new TypeError("Load failed"));}
    function __waiting(){return __req.filter(function(r){return !r.done;}).map(function(r){return (r.o.method||"GET")+" "+r.url;});}
    function __tick(){for(var i=0;i<__timers.length;i++)if(__timers[i].on)__timers[i].f();}
    function __el(id){return document.getElementById(id);}
    function __pointer(type,id,x,y){__el("ink").on[type]({pointerId:id,pointerType:"touch",button:0,clientX:x,clientY:y,
    preventDefault:function(){}});}
    """#

    init(token: String = "k7m2p9q4") throws {
        context = try #require(JSContext())
        context.exceptionHandler = { [weak self] _, value in self?.problems.append(value?.toString() ?? "?") }
        let html = FormLinkPage.html(token: token)
        let start = try #require(html.range(of: "<script>"))
        let end = try #require(html.range(of: "</script>"))
        context.evaluateScript(Self.dom)
        // Trạng thái ban đầu của phần tử lấy từ chính HTML của trang: thuộc tính hidden và disabled.
        for (attribute, property) in [("hidden", "hidden"), ("disabled", "disabled")] {
            let pattern = try NSRegularExpression(pattern: "<[^>]*\\bid=\"([^\"]+)\"[^>]*\\s\(attribute)[\\s>]")
            for match in pattern.matches(in: html, range: NSRange(html.startIndex..., in: html)) {
                let id = try #require(Range(match.range(at: 1), in: html).map { String(html[$0]) })
                context.evaluateScript("__el(\(PhoneLinkPage.jsString(id))).\(property)=true")
            }
        }
        context.evaluateScript(String(html[start.upperBound..<end.lowerBound]))
    }

    @discardableResult
    func js(_ code: String) -> JSValue { context.evaluateScript(code) }

    func text(_ id: String) -> String { js("__el('\(id)').textContent").toString() }
    func hidden(_ id: String) -> Bool { js("__el('\(id)').hidden").toBool() }
    func disabled(_ id: String) -> Bool { js("__el('\(id)').disabled").toBool() }
    func className(_ id: String) -> String { js("__el('\(id)').className").toString() }
    func press(_ id: String) { js("__el('\(id)').onclick()") }
    /// Các yêu cầu trang đang chờ Mac trả lời, dạng "POST /upload?t=…".
    var waiting: [String] { js("__waiting()").toArray() as? [String] ?? [] }
    var inkCalls: [[Any]] { js("__el('ink').calls").toArray() as? [[Any]] ?? [] }
    /// Tới giờ hỏi lại (3 giây một lần trên máy thật).
    func tick() { js("__tick()") }

    private func literal<T: Encodable>(_ value: T) throws -> String {
        PhoneLinkPage.jsString(String(decoding: try JSONEncoder().encode(value), as: UTF8.self))
    }

    /// Trả lời yêu cầu đang chờ cũ nhất bằng đúng JSON mà hub gửi.
    func answer<T: Encodable>(_ value: T, status: Int = 200) throws { js("__answer(\(status),\(try literal(value)))") }
    /// Yêu cầu đang chờ cũ nhất không tới được Mac.
    func dropConnection() { js("__drop()") }

    /// Chọn xong ảnh từ camera.
    func takePhoto(size: Int = 5000) { js("__el('cam').files=[{size:\(size),type:'image/jpeg'}];__el('cam').onchange()") }

    /// Bố trí khung ký: `portrait` → máy cầm dọc 360 × 800, khung quay 90°; canvas 776 × 250 điểm CSS.
    func layoutPad(portrait: Bool) {
        if portrait {
            js("__el('pad').clientWidth=360;__el('pad').clientHeight=800;__el('ink').rect={left:60,top:12,right:310,bottom:788}")
        } else {
            js("__el('pad').clientWidth=800;__el('pad').clientHeight=360;__el('ink').rect={left:12,top:40,right:788,bottom:290}")
        }
        js("__el('ink').clientWidth=776;__el('ink').clientHeight=250")
    }

    func pointer(_ type: String, id: Int = 1, x: Double, y: Double) { js("__pointer('pointer\(type)',\(id),\(x),\(y))") }
}

@Suite struct FormLinkPageBehaviourTests {
    private func state(_ form: String = "don-a1", revision: Int = 0, items: [FormLinkItem: FormLinkState.Entry] = [:],
                       name: String = "", number: String = "") -> FormLinkState {
        FormLinkState(form: form, revision: revision,
                      items: Dictionary(uniqueKeysWithValues: items.map { ($0.key.rawValue, $0.value) }), name: name, number: number)
    }

    /// Trang đã nạp xong và biết đơn đang mở.
    private func ready(_ first: FormLinkState? = nil) throws -> PageRig {
        let rig = try PageRig()
        #expect(rig.waiting == ["GET /state?t=k7m2p9q4"])
        try rig.answer(first ?? state())
        #expect(rig.problems.isEmpty, "\(rig.problems)")
        return rig
    }

    @Test func startsByAskingTheMacAndShowsThreeEmptyItems() throws {
        let rig = try PageRig()
        #expect(rig.text("msg") == "Đang kết nối với Mac…")
        #expect(rig.hidden("items"))
        #expect(rig.waiting == ["GET /state?t=k7m2p9q4"])
        try rig.answer(state())
        #expect(!rig.hidden("items"))
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        for key in ["truoc", "sau", "chu_ky"] {
            #expect(rig.text("s_\(key)") == "Chưa có")
            #expect(!rig.disabled("b_\(key)"))
            #expect(rig.hidden("d_\(key)"))
        }
        #expect(rig.text("b_truoc") == "Chụp mặt trước" && rig.text("b_sau") == "Chụp mặt sau" && rig.text("b_chu_ky") == "Ký tên")
        #expect(rig.hidden("c_phieu"), "Mac chưa mở Đọc phiếu: không có thẻ phiếu")
        #expect(rig.hidden("read"))
        #expect(rig.js("__timers.length===1&&__timers[0].ms===3000&&__timers[0].on").toBool())
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func showsSentRetakeAndWhatWasRead() throws {
        let rig = try ready(state(revision: 2, items: [
            .front: .init(cropped: true),
            .back: .init(cropped: false, warnings: ["Chưa thấy rõ mép thẻ — chụp thẳng từ trên xuống.", "Thẻ hơi nhỏ trong ảnh."])
        ], name: "Nguyễn Văn Mẫu", number: "001099000001"))
        #expect(rig.text("s_truoc") == "Đã gửi ✓" && rig.className("s_truoc") == "chip ok")
        #expect(rig.text("b_truoc") == "Chụp lại mặt trước" && rig.className("b_truoc") == "go done")
        #expect(!rig.hidden("d_truoc") && rig.text("d_truoc") == "Bỏ ảnh")
        #expect(rig.text("s_sau") == "Cần chụp lại" && rig.className("s_sau") == "chip warn")
        #expect(rig.text("w_sau") == "Chưa thấy rõ mép thẻ — chụp thẳng từ trên xuống.\nThẻ hơi nhỏ trong ảnh.")
        #expect(!rig.hidden("w_sau") && rig.hidden("w_truoc"))
        #expect(rig.className("b_sau") == "go")                 // còn việc phải làm thì nút vẫn nổi
        #expect(rig.text("s_chu_ky") == "Chưa có")
        #expect(rig.text("read") == "Đã đọc: Nguyễn Văn Mẫu · 001099000001")
        #expect(rig.text("msg") == "Có ảnh nên chụp lại. Xem lời nhắc ở dưới.")
    }

    @Test func uncroppedCardWithoutAHintStillAsksForARetake() throws {
        let rig = try ready(state(items: [.front: .init(cropped: false)]))
        #expect(rig.text("s_truoc") == "Cần chụp lại")
        #expect(rig.text("w_truoc") == "Mac chưa cắt được thẻ. Chụp lại cho thấy đủ bốn mép thẻ.")
    }

    @Test func everythingSentSaysSo() throws {
        let done = FormLinkState.Entry(cropped: true)
        let rig = try ready(state(items: [.front: done, .back: done, .signature: done], number: "001099000001"))
        #expect(rig.text("msg") == "Đã đủ hai mặt thẻ và chữ ký. Xem lại đơn trên Mac.")
        #expect(rig.text("read") == "Đã đọc: 001099000001")
        #expect(rig.text("b_chu_ky") == "Ký lại" && rig.text("d_chu_ky") == "Bỏ chữ ký")
    }

    @Test func textFromTheMacIsNeverTreatedAsHTML() throws {
        let hostile = "<img src=x onerror=alert(1)>"
        let rig = try ready(state(items: [.front: .init(cropped: false, warnings: [hostile])], name: hostile, number: "1"))
        #expect(rig.text("w_truoc") == hostile)
        #expect(rig.text("read") == "Đã đọc: \(hostile) · 1")
        rig.press("b_sau")
        rig.takePhoto()
        try rig.answer(FormLinkReply(ok: false, message: hostile, state: nil))
        #expect(rig.text("n_sau") == hostile)
        #expect(rig.js("__bad.length").toInt32() == 0)
    }

    @Test func takingAPhotoUploadsItForTheOpenForm() throws {
        let rig = try ready()
        rig.press("b_truoc")
        #expect(rig.js("__el('cam').clicks").toInt32() == 1)      // mở camera
        #expect(rig.waiting.isEmpty)
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=don-a1"])
        #expect(rig.js("__next().o.body.size===5000&&__next().o.headers['Content-Type']==='image/jpeg'").toBool())
        #expect(rig.text("s_truoc") == "Đang gửi…")
        #expect(rig.disabled("b_truoc") && rig.disabled("b_sau") && rig.disabled("b_chu_ky"))
        // Đang gửi thì không hỏi /state chen vào.
        rig.tick()
        #expect(rig.waiting.count == 1)
        try rig.answer(FormLinkReply(ok: true, message: "Đã nhận mặt trước.",
                                     state: state(revision: 1, items: [.front: .init(cropped: true)], name: "Nguyễn Văn Mẫu")))
        #expect(rig.text("s_truoc") == "Đã gửi ✓")
        #expect(rig.text("n_truoc") == "Đã nhận mặt trước." && rig.className("n_truoc") == "note")
        #expect(rig.text("read") == "Đã đọc: Nguyễn Văn Mẫu")
        #expect(!rig.disabled("b_sau"))
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func photoTheMacCannotUseShowsItsReason() throws {
        let rig = try ready()
        rig.press("b_sau")
        rig.takePhoto()
        try rig.answer(FormLinkReply(ok: false, message: "Mac không đọc được ảnh này, chụp lại giúp.", state: state()))
        #expect(rig.text("s_sau") == "Chưa có")
        #expect(rig.text("n_sau") == "Mac không đọc được ảnh này, chụp lại giúp." && rig.className("n_sau") == "note bad")
        #expect(rig.hidden("d_sau"))                               // Mac đã trả lời: không có gì để gửi lại
        // Lần hỏi sau không xóa câu báo lỗi.
        rig.tick()
        try rig.answer(state())
        #expect(rig.text("n_sau") == "Mac không đọc được ảnh này, chụp lại giúp.")
    }

    @Test func oversizedPhotoIsNotSent() throws {
        let rig = try ready()
        rig.press("b_truoc")
        rig.takePhoto(size: FormLinkHub.maxUpload + 1)
        #expect(rig.waiting.isEmpty)
        #expect(rig.text("n_truoc") == "Ảnh quá lớn (trên 25 MB). Chụp lại bằng camera của điện thoại.")
        rig.press("b_truoc")
        rig.takePhoto(size: FormLinkHub.maxUpload)
        #expect(rig.waiting.count == 1)
    }

    @Test func photoThatNeverReachedTheMacCanBeSentAgain() throws {
        let rig = try ready()
        rig.press("b_truoc")
        rig.takePhoto(size: 4321)
        rig.dropConnection()
        #expect(rig.text("s_truoc") == "Chưa gửi được" && rig.className("s_truoc") == "chip bad")
        #expect(rig.text("n_truoc") == "Không gửi được sang Mac. Kiểm tra Wi-Fi và Bá Nin Quét trên Mac còn mở.")
        #expect(!rig.hidden("d_truoc") && rig.text("d_truoc") == "Gửi lại")
        // Gửi lại là việc nên làm tiếp: nút ấy nổi, nút chụp lùi xuống.
        #expect(rig.className("d_truoc") == "drop again" && rig.className("b_truoc") == "go done")
        rig.press("d_truoc")
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=don-a1"])
        #expect(rig.js("__next().o.body.size").toInt32() == 4321)  // đúng ảnh đã chụp, không phải chụp lại
        try rig.answer(FormLinkReply(ok: true, message: "Đã nhận mặt trước.", state: state(revision: 1, items: [.front: .init(cropped: true)])))
        #expect(rig.text("s_truoc") == "Đã gửi ✓" && rig.text("d_truoc") == "Bỏ ảnh")
        #expect(rig.className("d_truoc") == "drop")
    }

    @Test func removingAsksFirstThenTellsTheMac() throws {
        let rig = try ready(state(revision: 1, items: [.front: .init(cropped: true)]))
        rig.js("__confirm=false")
        rig.press("d_truoc")
        #expect(rig.js("__asked").toString() == "Bỏ ảnh mặt trước khỏi đơn?")
        #expect(rig.waiting.isEmpty)
        rig.js("__confirm=true")
        rig.press("d_truoc")
        #expect(rig.waiting == ["POST /remove?t=k7m2p9q4&item=truoc&form=don-a1"])
        #expect(rig.text("s_truoc") == "Đang bỏ…")
        try rig.answer(FormLinkReply(ok: true, message: "Đã bỏ mặt trước.", state: state(revision: 2)))
        #expect(rig.text("s_truoc") == "Chưa có" && rig.hidden("d_truoc"))
        #expect(rig.text("msg") == "Đã bỏ mặt trước.")
    }

    @Test func newFormOnTheMacClearsThePageAndSaysSo() throws {
        let rig = try ready(state(revision: 4, items: [.front: .init(cropped: true), .signature: .init(cropped: true)],
                                  name: "Nguyễn Văn Mẫu", number: "001099000001"))
        rig.tick()
        #expect(rig.waiting == ["GET /state?t=k7m2p9q4"])
        try rig.answer(state("don-b2"))
        #expect(rig.text("msg") == "Đơn mới — chụp cho người kế tiếp.")
        #expect(rig.text("s_truoc") == "Chưa có" && rig.text("s_chu_ky") == "Chưa có")
        #expect(rig.hidden("read"))
        // Ảnh chụp sau đó đi vào đơn mới.
        rig.press("b_truoc")
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=don-b2"])
    }

    @Test func photoTakenForTheOldFormIsExplained() throws {
        let rig = try ready()
        rig.press("b_truoc")
        rig.takePhoto()
        try rig.answer(FormLinkReply(ok: false, message: "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp.", state: state("don-b2")),
                       status: 409)
        #expect(rig.text("n_truoc") == "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp.")
        #expect(rig.text("msg") == "Đơn mới — chụp cho người kế tiếp.")
        #expect(rig.hidden("d_truoc"))                             // không mời gửi lại ảnh của người trước
        rig.press("b_truoc")
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=don-b2"])
    }

    @Test func photoCarriesTheFormThatWasOpenWhenTheCameraWasOpened() throws {
        // Bấm chụp cho người này, Mac sang đơn mới trong lúc camera còn mở: ảnh mang mã đơn cũ để Mac từ chối,
        // không rơi vào đơn của người kế tiếp.
        let rig = try ready()
        rig.press("b_truoc")
        rig.tick()
        try rig.answer(state("don-b2"))
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=don-a1"])
    }

    @Test func noOpenFormDisablesTheButtons() throws {
        let rig = try ready(state(""))
        #expect(rig.text("msg") == "Mac chưa mở đơn nào. Mở Đơn đăng ký trên Mac rồi chụp.")
        #expect(rig.disabled("b_truoc") && rig.disabled("b_chu_ky"))
        rig.press("b_truoc")
        #expect(rig.js("__el('cam').clicks").toInt32() == 0)
    }

    @Test func lostConnectionIsOneLineAndRecoversByItself() throws {
        let rig = try ready()
        rig.tick()
        rig.dropConnection()
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")   // một lần hụt chưa báo
        rig.tick()
        rig.dropConnection()
        #expect(rig.text("msg") == "Mất kết nối với Mac. Đang thử lại…")
        #expect(rig.className("top") == "card err")
        rig.tick()                                                                           // vẫn tự hỏi tiếp
        #expect(rig.waiting == ["GET /state?t=k7m2p9q4"])
        try rig.answer(state())
        #expect(rig.text("msg") == "Đã nối lại với Mac.")
        #expect(rig.className("top") == "card")
    }

    @Test func staleQRStopsThePage() throws {
        let rig = try ready(state(items: [.front: .init(cropped: true)]))
        rig.tick()
        try rig.answer(FormLinkReply(ok: false, message: "Mã phiên không còn đúng. Quét lại mã QR trên Mac."), status: 403)
        #expect(rig.text("msg") == "Mã QR này đã cũ. Quét lại mã QR trên màn hình Mac.")
        #expect(rig.hidden("items"))
        #expect(rig.js("__timers[0].on").toBool() == false)
        rig.tick()
        #expect(rig.waiting.isEmpty)
    }

    @Test func hiddenTabStopsAskingAndVisibleTabAsksAtOnce() throws {
        let rig = try ready()
        rig.js("document.visibilityState='hidden';document.on.visibilitychange()")
        #expect(rig.js("__timers[0].on").toBool() == false)
        #expect(rig.waiting.isEmpty)
        rig.js("document.visibilityState='visible';document.on.visibilitychange()")
        #expect(rig.js("__timers.length===2&&__timers[1].on&&__timers[1].ms===3000").toBool())
        #expect(rig.waiting == ["GET /state?t=k7m2p9q4"])
    }

    // MARK: Khung ký

    /// Một chữ ký ngắn trong khung nằm ngang (không quay): ba điểm, dài hơn mức tối thiểu.
    private func sign(_ rig: PageRig) {
        rig.pointer("down", x: 112, y: 140)
        rig.pointer("move", x: 172, y: 100)
        rig.pointer("move", x: 232, y: 160)
        rig.pointer("up", x: 232, y: 160)
    }

    @Test func signingOpensTheFullScreenPadAndHidesThePage() throws {
        let rig = try ready(state(name: "Nguyễn Văn Mẫu"))
        rig.layoutPad(portrait: false)
        #expect(rig.hidden("pad"))
        rig.press("b_chu_ky")
        #expect(!rig.hidden("pad") && rig.hidden("main"))
        #expect(rig.text("ptitle") == "Người ký: Nguyễn Văn Mẫu")
        #expect(rig.text("hint") == "Ký tên trên đường kẻ" && !rig.hidden("hint"))
        #expect(rig.js("__el('sheet').style.transform").toString() == "none")
        #expect(rig.js("__el('sheet').style.width+' '+__el('sheet').style.height").toString() == "800px 360px")
        // Canvas theo mật độ điểm ảnh của máy để nét mịn.
        #expect(rig.js("__el('ink').width+'x'+__el('ink').height").toString() == "1552x500")
        #expect(rig.waiting.isEmpty)
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func doneWithoutInkOnlyReminds() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        rig.press("pDone")
        #expect(rig.text("ptitle") == "Chưa có nét ký — ký vào khung rồi bấm Xong." && rig.className("ptitle") == "bad")
        #expect(rig.waiting.isEmpty && !rig.hidden("pad"))
        // Một chấm lỡ tay chưa phải chữ ký.
        rig.pointer("down", x: 200, y: 100)
        rig.pointer("up", x: 200, y: 100)
        #expect(rig.text("ptitle") == "Ký tên vào khung")           // bắt đầu ký thì lời nhắc tắt
        rig.press("pDone")
        #expect(rig.text("ptitle") == "Chưa có nét ký — ký vào khung rồi bấm Xong.")
        #expect(rig.waiting.isEmpty)
    }

    @Test func strokesFollowTheFingerAsSmoothCurves() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        rig.js("__el('ink').calls.length=0")
        rig.pointer("down", x: 112, y: 140)          // canvas bắt đầu ở (12, 40)
        #expect(rig.hidden("hint"))
        rig.pointer("move", x: 172, y: 100)
        rig.pointer("move", id: 2, x: 500, y: 200)   // ngón thứ hai (bàn tay tì) không vẽ
        rig.pointer("move", x: 232, y: 160)
        rig.pointer("up", x: 232, y: 160)
        let calls = rig.inkCalls.map { $0.map { "\($0)" }.joined(separator: " ") }
        #expect(calls == [
            "dot 100 100 1.5",                       // chạm xuống: một chấm tròn
            "move 100 100", "line 130 80",           // tới trung điểm đoạn đầu
            "move 130 80", "curve 160 60 190 90",    // cong qua điểm giữa, tới trung điểm kế
            "move 190 90", "line 220 120"            // nhấc tay: nối tới điểm cuối
        ])
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func portraitPhoneGetsALandscapePad() throws {
        let rig = try ready()
        rig.layoutPad(portrait: true)
        rig.press("b_chu_ky")
        #expect(rig.js("__el('sheet').style.transform").toString() == "translateX(360px) rotate(90deg)")
        #expect(rig.js("__el('sheet').style.width+' '+__el('sheet').style.height").toString() == "800px 360px")
        #expect(rig.className("sheet") == "rot")
        #expect(rig.text("hint") == "Xoay ngang điện thoại cho rộng, rồi ký trên đường kẻ")
        // Khung quay 90° theo chiều kim đồng hồ: dọc màn hình là ngang khung, mép phải màn hình là mép trên khung.
        rig.js("__el('ink').calls.length=0")
        rig.pointer("down", x: 270, y: 112)
        rig.pointer("move", x: 250, y: 172)
        rig.pointer("up", x: 250, y: 172)
        let calls = rig.inkCalls.map { $0.map { "\($0)" }.joined(separator: " ") }
        #expect(calls == ["dot 100 40 1.5", "move 100 40", "line 130 50", "move 130 50", "line 160 60"])
    }

    @Test func turningThePhoneKeepsTheSignature() throws {
        let rig = try ready()
        rig.layoutPad(portrait: true)
        rig.press("b_chu_ky")
        rig.pointer("down", x: 270, y: 112)          // (100, 40) trong khung
        rig.pointer("move", x: 250, y: 172)          // (160, 60)
        rig.pointer("up", x: 250, y: 172)
        // Máy xoay ngang: khung hết quay, canvas đổi cỡ 776 × 250 → 760 × 240.
        rig.js("__el('pad').clientWidth=800;__el('pad').clientHeight=360;__el('ink').rect={left:20,top:40,right:780,bottom:280};"
               + "__el('ink').clientWidth=760;__el('ink').clientHeight=240;__el('ink').calls.length=0;window.on.resize()")
        #expect(rig.js("__el('sheet').style.transform").toString() == "none")
        let calls = rig.inkCalls
        #expect(calls.first?.first as? String == "scale")
        #expect((calls.dropFirst().first?.first as? String) == "clear")
        // Nét vẽ lại nguyên cỡ (60 × 20), chỉ dời theo vị trí tương đối trong khung mới.
        let move = try #require(calls.first { $0.first as? String == "move" })
        let end = try #require(calls.last { $0.first as? String == "line" })
        let x0 = try #require(move[1] as? Double), y0 = try #require(move[2] as? Double)
        let x1 = try #require(end[1] as? Double), y1 = try #require(end[2] as? Double)
        #expect(abs((x1 - x0) - 60) < 0.001 && abs((y1 - y0) - 20) < 0.001)
        #expect(abs((x0 + x1) / 2 - 130.0 / 776 * 760) < 0.001)
        #expect(abs((y0 + y1) / 2 - 50.0 / 250 * 240) < 0.001)
        // Xoay qua lại nhiều lần chữ ký không nhỏ dần.
        for _ in 0..<3 {
            rig.js("__el('ink').clientWidth=776;__el('ink').clientHeight=250;window.on.resize();"
                   + "__el('ink').clientWidth=760;__el('ink').clientHeight=240;__el('ink').calls.length=0;window.on.resize()")
        }
        let again = try #require(rig.inkCalls.first { $0.first as? String == "move" })
        let last = try #require(rig.inkCalls.last { $0.first as? String == "line" })
        let againX = try #require(again[1] as? Double), lastX = try #require(last[1] as? Double)
        #expect(abs(lastX - againX - 60) < 0.001)
    }

    @Test func doneSendsTheStrokesForTheFormThatWasOpen() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        sign(rig)
        rig.press("pDone")
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=chu_ky&form=don-a1"])
        // Gửi các nét theo thứ tự ký (toạ độ trong khung 776 × 250), không gửi ảnh: Mac biết người ký viết theo hướng nào.
        #expect(rig.js("__next().o.headers['Content-Type']").toString() == "application/json")
        let body = rig.js("__next().o.body").toString() ?? ""
        #expect(body == "{\"w\":776,\"h\":250,\"s\":[[100,100,160,60,220,120]]}")
        #expect(SignatureStrokes(json: Data(body.utf8))?.points.first?.count == 3)
        #expect(!rig.hidden("pveil") && rig.disabled("pDone") && rig.disabled("pClear") && rig.disabled("pCancel"))
        #expect(!rig.hidden("pad"))                                // chờ Mac nhận xong mới đóng
        try rig.answer(FormLinkReply(ok: true, message: "Đã nhận chữ ký.", state: state(revision: 1, items: [.signature: .init(cropped: true)])))
        #expect(rig.hidden("pad") && !rig.hidden("main"))
        #expect(rig.text("s_chu_ky") == "Đã gửi ✓" && rig.text("n_chu_ky") == "Đã nhận chữ ký.")
        #expect(rig.text("b_chu_ky") == "Ký lại" && rig.text("d_chu_ky") == "Bỏ chữ ký")
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func failedSendKeepsThePadAndTheInk() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        sign(rig)
        rig.press("pDone")
        rig.dropConnection()
        #expect(!rig.hidden("pad"))
        #expect(rig.text("ptitle") == "Không gửi được sang Mac. Kiểm tra Wi-Fi và Bá Nin Quét trên Mac còn mở.")
        #expect(rig.hidden("pveil") && !rig.disabled("pDone"))
        // Bấm Xong lần nữa gửi lại chính chữ ký ấy, không phải ký lại.
        rig.press("pDone")
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=chu_ky&form=don-a1"])
        try rig.answer(FormLinkReply(ok: false, message: "Chưa có nét ký — ký vào khung rồi gửi lại.", state: state()))
        #expect(!rig.hidden("pad") && rig.text("ptitle") == "Chưa có nét ký — ký vào khung rồi gửi lại.")
    }

    @Test func clearAndCancelThrowTheInkAway() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        sign(rig)
        rig.js("__el('ink').calls.length=0")
        rig.press("pClear")
        #expect(rig.inkCalls.map { $0.first as? String } == ["clear"])
        #expect(!rig.hidden("hint"))
        rig.press("pDone")
        #expect(rig.text("ptitle") == "Chưa có nét ký — ký vào khung rồi bấm Xong.")
        sign(rig)
        rig.press("pCancel")
        #expect(rig.hidden("pad") && !rig.hidden("main"))
        #expect(rig.waiting.isEmpty)
        #expect(rig.text("s_chu_ky") == "Chưa có")
        // Mở lại là khung trắng.
        rig.press("b_chu_ky")
        rig.press("pDone")
        #expect(rig.text("ptitle") == "Chưa có nét ký — ký vào khung rồi bấm Xong.")
    }

    @Test func backButtonClosesThePadInsteadOfLeavingThePage() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        #expect(rig.js("__hist.join()").toString() == "push")
        rig.js("window.on.popstate()")
        #expect(rig.hidden("pad") && !rig.hidden("main"))
        #expect(rig.js("__hist.join()").toString() == "push")      // máy đã tự lùi, trang không lùi thêm
        rig.press("b_chu_ky")
        rig.press("pCancel")
        #expect(rig.js("__hist.join()").toString() == "push,push,back")
        // Tiếng vọng popstate của chính lần lùi ấy không đóng nhầm khung vừa mở lại.
        rig.press("b_chu_ky")
        rig.js("window.on.popstate()")
        #expect(!rig.hidden("pad"))
    }

    @Test func newFormWhileSigningClosesThePadSoTheInkCannotLandOnTheNextForm() throws {
        let rig = try ready()
        rig.layoutPad(portrait: false)
        rig.press("b_chu_ky")
        sign(rig)
        rig.tick()
        try rig.answer(state("don-b2"))
        #expect(rig.hidden("pad") && !rig.hidden("main"))
        #expect(rig.text("msg") == "Đơn mới — chụp cho người kế tiếp.")
        rig.press("b_chu_ky")
        rig.press("pDone")
        #expect(rig.waiting.isEmpty)                               // nét của người trước đã bỏ
    }
}

/// Thẻ "Phiếu kê thửa" của trang điện thoại: chỉ hiện khi Mac đang mở "Đọc phiếu bằng AI" cho đơn đó, ảnh đi thẳng sang sheet
/// trên Mac, không có nút bỏ trên điện thoại.
@Suite struct FormLinkSlipPageTests {
    private func state(_ form: String = "don-a1", items: [FormLinkItem: FormLinkState.Entry] = [:], slip: Bool,
                       sheet: Bool? = nil) -> FormLinkState {
        FormLinkState(form: form, items: Dictionary(uniqueKeysWithValues: items.map { ($0.key.rawValue, $0.value) }), slip: slip,
                      sheet: sheet ?? slip)
    }

    private func ready(_ first: FormLinkState) throws -> PageRig {
        let rig = try PageRig()
        try rig.answer(first)
        #expect(rig.problems.isEmpty, "\(rig.problems)")
        return rig
    }

    @Test func slipCardShowsOnlyWhileTheMacWaitsForIt() throws {
        let rig = try ready(state(slip: false))
        #expect(rig.hidden("c_phieu"))
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        // Mac mở sheet Đọc phiếu: lần hỏi sau thẻ phiếu hiện, câu trên cùng mời chụp phiếu.
        rig.tick()
        try rig.answer(state(slip: true))
        #expect(!rig.hidden("c_phieu"))
        #expect(rig.text("msg") == "Mac đang mở Đọc phiếu bằng AI: chụp phiếu kê thửa.")
        #expect(rig.text("s_phieu") == "Chưa có")
        #expect(rig.text("b_phieu") == "Chụp phiếu kê thửa" && !rig.disabled("b_phieu"))
        #expect(rig.hidden("d_phieu"))
        // Ba mục của hồ sơ vẫn như cũ.
        #expect(!rig.hidden("c_truoc") && rig.text("b_truoc") == "Chụp mặt trước")
        // Mac đóng sheet: thẻ phiếu ẩn lại.
        rig.tick()
        try rig.answer(state(slip: false))
        #expect(rig.hidden("c_phieu"))
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func multiParcelFormTakesTheSlipWithoutTheSheetOpen() throws {
        // Đơn nhiều thửa đang sửa: thẻ phiếu luôn có, sau hai mặt thẻ; câu trên cùng mời chụp thẻ trước, đủ thẻ thì mời
        // chụp phiếu. Ảnh gửi lên thì Mac tự mở sheet.
        let rig = try ready(state(slip: true, sheet: false))
        #expect(!rig.hidden("c_phieu"))
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        let done = FormLinkState.Entry(cropped: true)
        rig.tick()
        try rig.answer(state(items: [.front: done, .back: done], slip: true, sheet: false))
        #expect(rig.text("msg") == "Đã đủ hai mặt thẻ. Chụp phiếu kê thửa để AI đọc.")
        rig.press("b_phieu")
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=phieu&form=don-a1"])
        try rig.answer(FormLinkReply(ok: true, message: "Đã gửi phiếu sang Mac. AI đang đọc, xem kết quả trên Mac.",
                                     state: state(items: [.front: done, .back: done, .slip: done], slip: true, sheet: false)))
        #expect(rig.text("s_phieu") == "Đã gửi ✓")
        #expect(rig.text("n_phieu") == "Đã gửi phiếu sang Mac. AI đang đọc, xem kết quả trên Mac.")
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func slipPhotoGoesToTheOpenFormAndCannotBeDroppedFromThePhone() throws {
        let rig = try ready(state(slip: true))
        rig.press("b_phieu")
        #expect(rig.js("__el('cam').clicks").toInt32() == 1)
        rig.takePhoto(size: 6000)
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=phieu&form=don-a1"])
        #expect(rig.text("s_phieu") == "Đang gửi…")
        try rig.answer(FormLinkReply(ok: true, message: "Đã gửi phiếu sang Mac. Bấm Đọc trên Mac để AI đọc.",
                                     state: state(items: [.slip: .init(cropped: true)], slip: true)))
        #expect(rig.text("s_phieu") == "Đã gửi ✓")
        #expect(rig.text("b_phieu") == "Chụp lại phiếu kê thửa")
        #expect(rig.text("n_phieu") == "Đã gửi phiếu sang Mac. Bấm Đọc trên Mac để AI đọc.")
        #expect(rig.hidden("d_phieu"), "ảnh phiếu thay hay bỏ trên Mac, không có nút bỏ trên điện thoại")
        // Phiếu đã gửi thì câu trên cùng về lại việc của hồ sơ; phiếu không tính vào "Đã đủ…".
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        let done = FormLinkState.Entry(cropped: true)
        rig.tick()
        try rig.answer(state(items: [.front: done, .back: done, .signature: done, .slip: done], slip: true))
        #expect(rig.text("msg") == "Đã đủ hai mặt thẻ và chữ ký. Xem lại đơn trên Mac.")
        // Bấm vào ô bỏ (dù ẩn) cũng không gửi lệnh bỏ nào.
        rig.press("d_phieu")
        #expect(rig.waiting.isEmpty)
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func slipThatNeverReachedTheMacCanBeSentAgain() throws {
        let rig = try ready(state(slip: true))
        rig.press("b_phieu")
        rig.takePhoto(size: 4321)
        rig.dropConnection()
        #expect(rig.text("s_phieu") == "Chưa gửi được")
        #expect(!rig.hidden("d_phieu") && rig.text("d_phieu") == "Gửi lại")
        rig.press("d_phieu")
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=phieu&form=don-a1"])
        #expect(rig.js("__next().o.body.size").toInt32() == 4321)
    }

    @Test func refusalStaysReadableEvenWhenTheSheetClosed() throws {
        let rig = try ready(state(slip: true))
        rig.press("b_phieu")
        rig.takePhoto()
        // Mac đóng sheet trước khi ảnh tới: Mac từ chối, trạng thái mới không còn chờ phiếu. Câu báo vẫn đọc được.
        try rig.answer(FormLinkReply(ok: false, message: "Mac chưa mở Đọc phiếu bằng AI cho đơn này. Mở trên Mac rồi chụp lại.",
                                     state: state(slip: false)))
        #expect(!rig.hidden("c_phieu"))
        #expect(rig.text("n_phieu") == "Mac chưa mở Đọc phiếu bằng AI cho đơn này. Mở trên Mac rồi chụp lại.")
        #expect(rig.className("n_phieu") == "note bad")
        // Đơn khác trên Mac: việc dở của đơn cũ bỏ, thẻ phiếu ẩn.
        rig.tick()
        try rig.answer(state("don-b2", slip: false))
        #expect(rig.hidden("c_phieu"))
    }

    @Test func stateWithoutTheSlipKeyMeansNoSheet() throws {
        let old = Data(#"{"form":"don-a1","revision":2,"items":{},"name":"","number":""}"#.utf8)
        let decoded = try JSONDecoder().decode(FormLinkState.self, from: old)
        #expect(decoded == FormLinkState(form: "don-a1", revision: 2))
        #expect(!decoded.slip && !decoded.sheet && !decoded.next)
        let full = FormLinkState(form: "x", slip: true, sheet: true, next: true)
        let round = try JSONDecoder().decode(FormLinkState.self, from: try JSONEncoder().encode(full))
        #expect(round == full)
        #expect(FormLinkState.waitingForNext(revision: 3) == FormLinkState(form: FormLinkState.nextForm, revision: 3, next: true))
    }
}

/// Đơn trên Mac đã xong (đã lưu, đã in) hay chưa mở đơn nào: trang điện thoại mời chụp người kế tiếp, ảnh đầu tiên mang mã
/// `FormLinkState.nextForm` và Mac mở đơn mới cho nó.
@Suite struct FormLinkNextFormPageTests {
    private let done = FormLinkState.Entry(cropped: true)

    private func ready(_ first: FormLinkState) throws -> PageRig {
        let rig = try PageRig()
        try rig.answer(first)
        #expect(rig.problems.isEmpty, "\(rig.problems)")
        return rig
    }

    @Test func savedFormOnTheMacTurnsThePageToTheNextPerson() throws {
        let rig = try ready(FormLinkState(form: "don-a1", items: ["truoc": done, "sau": done], name: "Nguyễn Văn Mẫu"))
        #expect(rig.text("s_truoc") == "Đã gửi ✓")
        // Mac in (hay lưu) đơn: trang thôi hiện thẻ của người trước, không báo "Đơn mới", câu trên cùng nói việc tiếp theo.
        rig.tick()
        try rig.answer(FormLinkState.waitingForNext(revision: 2))
        #expect(rig.text("msg") == "Chụp mặt trước căn cước của người kế tiếp: Mac tự mở đơn mới.")
        #expect(rig.text("s_truoc") == "Chưa có" && rig.text("s_sau") == "Chưa có")
        #expect(rig.text("b_truoc") == "Chụp mặt trước" && !rig.disabled("b_truoc"))
        #expect(rig.hidden("read") && rig.hidden("d_truoc") && rig.hidden("c_phieu"))
        // Ảnh mang mã của trạng thái này.
        rig.press("b_truoc")
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=truoc&form=\(FormLinkState.nextForm)"])
        // Mac mở đơn mới cho ảnh: trang sang đơn đó mà không báo "Đơn mới — chụp cho người kế tiếp." (chính là người này).
        try rig.answer(FormLinkReply(ok: true, message: "Đã mở đơn mới trên Mac. Đã nhận mặt trước.",
                                     state: FormLinkState(form: "don-b2", revision: 1, items: ["truoc": done])))
        #expect(rig.text("s_truoc") == "Đã gửi ✓")
        #expect(rig.text("n_truoc") == "Đã mở đơn mới trên Mac. Đã nhận mặt trước.")
        #expect(rig.text("msg") == "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.")
        // Mặt sau đi vào đúng đơn mới.
        rig.press("b_sau")
        rig.takePhoto()
        #expect(rig.waiting == ["POST /upload?t=k7m2p9q4&item=sau&form=don-b2"])
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func signingCanAlsoStartTheNextForm() throws {
        let rig = try ready(FormLinkState.waitingForNext())
        #expect(!rig.disabled("b_chu_ky") && rig.text("b_chu_ky") == "Ký tên")
        #expect(!rig.disabled("b_sau"))
        #expect(rig.problems.isEmpty, "\(rig.problems)")
    }

    @Test func onlyAUsableTokenIsKeptAcrossLaunches() {
        #expect(FormLinkHub.isUsableToken("k7m2p9q4ab"))
        #expect(FormLinkHub.isUsableToken(PhoneLinkID.random(10)))
        #expect(!FormLinkHub.isUsableToken("ngan"))
        #expect(!FormLinkHub.isUsableToken("có-dấu-và-gạch"))
        #expect(!FormLinkHub.isUsableToken("a b c d e f g h"))
        #expect(!FormLinkHub.isUsableToken(String(repeating: "x", count: 65)))
    }
}
