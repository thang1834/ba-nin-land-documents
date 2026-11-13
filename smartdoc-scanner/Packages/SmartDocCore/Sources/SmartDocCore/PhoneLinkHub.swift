import CoreGraphics
import Foundation

/// Trả lời cho /upload: điện thoại chỉ cần biết đã nhận chưa và câu tiếp theo nên làm gì; trang vừa lưu nằm trong `lane.page`.
public struct PhoneLinkReply: Codable, Equatable, Sendable {
    public var ok: Bool
    public var message: String
    public var lane: PhoneLaneSnapshot?

    public init(ok: Bool, message: String, lane: PhoneLaneSnapshot? = nil) {
        self.ok = ok
        self.message = message
        self.lane = lane
    }
}

/// Nối máy chủ với hàng đợi: nhận yêu cầu từ trang web trên iPhone, đưa ảnh qua `process` rồi `save`, trả phản hồi.
/// Ảnh của cùng một máy đi theo một chuỗi để vào đúng thứ tự chụp; các máy khác nhau không chờ nhau ở bước xử lý,
/// chỉ xếp hàng ở bước ghi manifest như mọi bản quét khác.
@MainActor
public final class PhoneLinkHub: ObservableObject {
    public typealias Process = @Sendable (Data) async throws -> PagePayload
    public typealias Save = @MainActor (PagePayload, ScanTarget, PhoneLane) async throws -> ScanCommit
    public typealias Delete = @MainActor (_ batchID: UUID, _ caseID: UUID, _ kind: DocumentKind, _ pageID: UUID) async throws -> Batch
    /// File ảnh của một trang đã lưu, để dựng ảnh xem trước.
    public typealias PageFile = @MainActor (_ batchID: UUID, _ page: PageRecord) async -> URL
    /// Lô nhận ảnh lúc này; nil khi app không mở được lô (đang cập nhật chẳng hạn).
    public typealias BatchProvider = @MainActor () async -> UUID?
    /// Hồ sơ hiện có trong bộ nhớ của app, để trả tên đọc được cho điện thoại dù đọc xong sau lúc lưu.
    public typealias Lookup = @MainActor (_ batchID: UUID, _ caseID: UUID) -> CaseRecord?
    /// Các hồ sơ của một lô như app đang có trong bộ nhớ, cũ trước mới sau, để điện thoại chọn hồ sơ cần bổ sung.
    public typealias Cases = @MainActor (_ batchID: UUID) -> [CaseRecord]
    /// Gọi sau khi một máy ghim vào hồ sơ đã có, để Mac chọn đúng hồ sơ ấy cho người ngồi máy thấy.
    public typealias Focus = @MainActor (_ batchID: UUID, _ caseID: UUID, _ lane: PhoneLane) -> Void

    /// Những gì hub cần từ app, gom một chỗ để test thay từng phần.
    public struct Backend {
        public var process: Process
        public var save: Save
        public var delete: Delete
        public var pageFile: PageFile
        public var batch: BatchProvider
        public var lookup: Lookup
        public var cases: Cases
        public var focus: Focus

        /// `cases` và `focus` có mặc định để nơi chưa dùng bổ sung hồ sơ cũ không phải sửa.
        public init(process: @escaping Process, save: @escaping Save, delete: @escaping Delete, pageFile: @escaping PageFile,
                    batch: @escaping BatchProvider, lookup: @escaping Lookup, cases: @escaping Cases = { _ in [] },
                    focus: @escaping Focus = { _, _, _ in }) {
            self.process = process
            self.save = save
            self.delete = delete
            self.pageFile = pageFile
            self.batch = batch
            self.lookup = lookup
            self.cases = cases
            self.focus = focus
        }
    }

    public nonisolated static let preferredPort: UInt16 = 8787
    /// Máy không gọi gì lâu hơn mức này coi là đã rời; trang web gọi /state mỗi 3 giây khi đang mở.
    public nonisolated static let activeWindow: TimeInterval = 120

    @Published public private(set) var board = PhoneLinkBoard()
    public let token: String
    public let address: String
    public private(set) var port: UInt16 = 0
    public private(set) var qr: CGImage?
    /// Tự xếp thẻ bấm nhầm GCN sang GT và ngược lại, như Camera trên bàn.
    public var autoSort = true
    /// Nhãn ô GCN trên trang web và trong lời nhắc: "GCN" khi quét hồ sơ; app đặt `PhoneLinkBoard.formTitle` ("Đơn") khi
    /// mở cổng ở khu Đăng ký đất đai, để trang và lời chào đầu tiên gọi đúng tên. Sau đó hub tự theo loại hồ sơ vừa
    /// nhận trang (xem `follow`). Trang đã mở trên điện thoại giữ nhãn lúc tải, tải lại (quét lại mã QR) mới đổi nút.
    public var gcnTitle: String {
        get { board.gcnTitle }
        set { if board.gcnTitle != newValue { board.gcnTitle = newValue } }
    }

    /// Lời nhắc gọi ô GCN theo đúng loại hồ sơ vừa đụng tới, để người cầm điện thoại biết trang vừa gửi vào một đơn hay
    /// vào hồ sơ quét, kể cả khi Mac đã đổi khu giữa chừng mà nhãn chưa kịp đặt lại.
    private func follow(_ record: CaseRecord?) {
        guard let record else { return }
        gcnTitle = record.form == nil ? DocumentKind.gcn.rawValue : PhoneLinkBoard.formTitle
    }

    private var server: PhoneLinkServer?
    private let backend: Backend
    private var chains: [String: Task<Void, Never>] = [:]
    /// Số bản của ảnh xem trước theo trang: thay trang thì tăng, để trình duyệt không dùng ảnh cũ đã cache.
    private var thumbVersions: [UUID: Int] = [:]

    init(token: String, address: String, backend: Backend) {
        self.token = token
        self.address = address
        self.backend = backend
    }

    public var url: String { "http://\(address):\(port)/?t=\(token)" }

    /// Mở máy chủ trên mọi giao diện. Cổng quen bận thì lấy cổng bất kỳ: QR mang cổng thật nên người quét không cần biết.
    public static func start(port: UInt16 = preferredPort, backend: Backend) async throws -> PhoneLinkHub {
        guard let address = LANAddress.primaryIPv4() else { throw PhoneLinkError.noNetwork }
        let hub = PhoneLinkHub(token: PhoneLinkID.random(10), address: address, backend: backend)
        // Handler chỉ giữ tham chiếu yếu: hub đã dừng thì yêu cầu tới muộn được trả lời rõ, không giữ hub sống thêm.
        let handler: PhoneLinkServer.Handler = { [weak hub] request in
            guard let hub else { return .text("SmartDoc Scanner đã dừng nhận.", status: 503) }
            return await hub.handle(request)
        }
        let server: PhoneLinkServer
        do {
            server = try await PhoneLinkServer.start(port: port, handler: handler)
        } catch {
            server = try await PhoneLinkServer.start(port: 0, handler: handler)
        }
        hub.attach(server)
        return hub
    }

    func attach(_ server: PhoneLinkServer) {
        self.server = server
        port = server.port
        qr = QRCode.image(url, side: 512)
    }

    /// Đóng cổng. Ảnh đang lưu vẫn đi hết hàng đợi của app, chỉ không nhận thêm.
    public func stop() {
        server?.stop()
        server = nil
    }

    public var lanes: [PhoneLane] { board.lanes }

    public func activeLanes(now: Date = Date()) -> [PhoneLane] {
        board.lanes.filter { now.timeIntervalSince($0.lastSeen) < Self.activeWindow }
    }

    /// Một yêu cầu từ trang web. Tách khỏi mạng để test gọi thẳng.
    public func handle(_ request: HTTPRequest) async -> HTTPResponse {
        switch PhoneLinkRouter.route(request, token: token) {
        case .page(let authorized):
            return .html(PhoneLinkPage.html(token: authorized ? token : nil, gcnTitle: board.gcnTitle))
        case .join(let name):
            return .json(board.join(name: name).snapshot)
        case .state(let id):
            board.touch(id)
            refreshSerial(id)
            return snapshot(id)
        case .newCase(let id):
            guard board.lane(id) != nil else { return Self.gone }
            board.touch(id)
            board.startNewCase(id)
            return snapshot(id)
        case .upload(let id, let kind):
            guard board.lane(id) != nil else { return Self.gone }
            board.touch(id)
            board.setBusy(id, true)
            return .json(await enqueue(id) { await self.store(request.body, lane: id, kind: kind) })
        case .thumb(let id, let pageID):
            guard let lane = board.lane(id) else { return Self.gone }
            board.touch(id)
            guard let info = lane.page, info.id.uuidString.caseInsensitiveCompare(pageID) == .orderedSame,
                  let data = await thumbnail(of: info, lane: lane) else { return .text("Không có ảnh này.", status: 404) }
            return HTTPResponse(status: 200, headers: [("Content-Type", "image/jpeg"), ("Cache-Control", "private, max-age=86400")],
                                body: data)
        case .retake(let id, let cancel):
            guard board.lane(id) != nil else { return Self.gone }
            board.touch(id)
            if cancel {
                board.cancelRetake(id)
            } else if !armRetake(id) {
                return .json(PhoneLinkReply(ok: false, message: "Chưa có trang để chụp lại.", lane: board.lane(id)?.snapshot), status: 400)
            }
            return snapshot(id)
        case .delete(let id, let pageID):
            guard let lane = board.lane(id) else { return Self.gone }
            board.touch(id)
            guard let info = lane.page, info.id.uuidString.caseInsensitiveCompare(pageID) == .orderedSame,
                  let batchID = lane.batchID, let caseID = lane.caseID else {
                return .json(PhoneLinkReply(ok: false, message: "Chỉ bỏ được trang vừa gửi.", lane: lane.snapshot), status: 400)
            }
            // Cùng chuỗi với ảnh đang lưu của máy này, để không bỏ nhầm trang vừa bị thay.
            return await enqueue(id) { await self.remove(info, lane: id, batchID: batchID, caseID: caseID) }
        case .cases(let id):
            guard board.lane(id) != nil else { return Self.gone }
            board.touch(id)
            guard let batchID = await backend.batch() else { return .json(PhoneCaseList(cases: [])) }
            return .json(PhoneCaseList(cases: PhoneCaseInfo.list(backend.cases(batchID))))
        case .attach(let id, let raw):
            guard board.lane(id) != nil else { return Self.gone }
            board.touch(id)
            guard let caseID = UUID(uuidString: raw) else {
                return .json(PhoneLinkReply(ok: false, message: "Mã hồ sơ không đúng."), status: 400)
            }
            // Cùng chuỗi với ảnh đang lưu của máy này: ảnh bấm trước lúc chọn vẫn vào hồ sơ cũ của máy.
            return await enqueue(id) {
                if await self.pin(id, batchID: nil, caseID: caseID) { return self.snapshot(id) }
                // 409 chứ không phải 404: trang web coi 404 là Mac đã quên máy và bắt tham gia lại.
                return .json(PhoneLinkReply(ok: false, message: "Hồ sơ này không còn trên Mac. Chọn hồ sơ khác.",
                                            lane: self.board.lane(id)?.snapshot), status: 409)
            }
        case .forbidden:
            return .json(PhoneLinkReply(ok: false, message: "Mã phiên không còn đúng. Quét lại mã QR trên Mac."), status: 403)
        case .methodNotAllowed:
            return .text("", status: 405)
        case .badRequest(let reason):
            return .json(PhoneLinkReply(ok: false, message: reason), status: 400)
        case .notFound:
            return .text("Không có trang này.", status: 404)
        }
    }

    /// Trang sắp thay thuộc hồ sơ nào thì lời nhắc gọi ô GCN theo hồ sơ ấy.
    private func armRetake(_ id: String) -> Bool {
        if let lane = board.lane(id), let batchID = lane.batchID, let caseID = lane.caseID {
            follow(backend.lookup(batchID, caseID))
        }
        return board.armRetake(id)
    }

    private static var gone: HTTPResponse {
        .json(PhoneLinkReply(ok: false, message: "Mac không còn nhớ máy này. Tham gia lại."), status: 404)
    }

    private func snapshot(_ id: String) -> HTTPResponse {
        guard let lane = board.lane(id) else { return Self.gone }
        return .json(lane.snapshot)
    }

    /// Mỗi máy một chuỗi: việc sau chờ việc trước, để trang vào hồ sơ đúng thứ tự người ta bấm.
    private func enqueue<T: Sendable>(_ id: String, _ work: @escaping @MainActor () async -> T) async -> T {
        let previous = chains[id]
        let task = Task { () -> T in
            await previous?.value
            return await work()
        }
        chains[id] = Task { _ = await task.value }
        return await task.value
    }

    /// Mac ghim một máy vào hồ sơ đã có (người ngồi máy chọn hồ sơ rồi nhờ người cầm điện thoại chụp bổ sung).
    /// Xếp sau ảnh đang lưu của máy ấy. false khi không còn máy hoặc hồ sơ.
    @discardableResult
    public func attach(lane id: String, batchID: UUID, caseID: UUID) async -> Bool {
        guard board.lane(id) != nil else { return false }
        return await enqueue(id) { await self.pin(id, batchID: batchID, caseID: caseID) }
    }

    /// "Xong bổ sung" bấm từ Mac: máy ấy rời hồ sơ đang bổ sung, ảnh sau vào hồ sơ mới. Máy lạ thì không làm gì.
    public func release(lane id: String) {
        board.startNewCase(id)
    }

    /// Phần chung của /attach và `attach(lane:batchID:caseID:)`, chạy trong chuỗi của máy.
    /// `batchID` nil là lô đang nhận ảnh. Số trang và tên lấy từ hồ sơ lúc ghim.
    private func pin(_ id: String, batchID: UUID?, caseID: UUID) async -> Bool {
        var resolved = batchID
        if resolved == nil { resolved = await backend.batch() }
        guard let batchID = resolved, let record = backend.lookup(batchID, caseID), board.lane(id) != nil else { return false }
        follow(record)
        board.attach(id, batchID: batchID, caseID: caseID, gcnCount: record.gcnPages.count, gtCount: record.gtPages.count,
                     serial: Self.name(of: record), gcnWanted: record.gcnPagesWanted)
        if let lane = board.lane(id) { backend.focus(batchID, caseID, lane) }
        return true
    }

    private func store(_ data: Data, lane id: String, kind requested: DocumentKind) async -> PhoneLinkReply {
        let page: PagePayload
        do {
            page = try await backend.process(data)
        } catch {
            return fail(id, "Mac không đọc được ảnh này, chụp lại giúp.")
        }
        guard let lane = board.lane(id) else { return Self.goneReply }
        var kind = requested
        var autoSorted: DocumentKind?
        let target: ScanTarget
        if lane.retake, let armed = board.target(for: id, kind: requested, batchID: lane.batchID ?? UUID()) {
            // Thay trang: loại giấy theo trang đang thay, không tự xếp lại.
            target = armed
            kind = armed.kind
        } else {
            if autoSort, let guess = DocumentKindGuess.guess(page), guess.kind != requested {
                kind = guess.kind
                autoSorted = kind
            }
            let batchID: UUID
            if lane.pinned, let laneBatch = lane.batchID {
                // Đang bổ sung: đích là hồ sơ đã ghim trong lô của máy, không phụ thuộc Mac đang mở lô nào.
                batchID = laneBatch
            } else {
                guard let current = await backend.batch() else { return fail(id, "Mac chưa mở được lô để lưu. Thử lại sau giây lát.") }
                batchID = current
            }
            guard let chosen = board.target(for: id, kind: kind, batchID: batchID) else { return Self.goneReply }
            target = chosen
        }
        do {
            // Thẻ vào GT làm rõ bằng công thức cho thẻ, như mọi đường nhận khác.
            let result = try await backend.save(page.suited(to: kind), target, lane)
            let record = result.batch.cases.first { $0.id == result.caseID }
            let pages = record?.pages(kind) ?? []
            // Trang vừa gửi theo mã trang: mặt trước chụp sau mặt sau đã được đưa lên trước, nên không còn là trang cuối,
            // và "Bỏ trang vừa gửi" phải bỏ đúng nó.
            let savedID: UUID?
            if case .recapture(_, _, _, let pageID, _) = target { savedID = pageID } else { savedID = result.pageIDs.last }
            let saved = savedID.flatMap { id in pages.first { $0.id == id } } ?? pages.last
            var info: PhonePageInfo?
            if let saved, let index = pages.firstIndex(where: { $0.id == saved.id }) {
                thumbVersions[saved.id, default: 0] += 1
                let verdict = PhoneVerdict.make(crop: page.crop, width: page.width, height: page.height, kind: kind)
                info = PhonePageInfo(id: saved.id, kind: kind, number: index + 1, level: verdict.level, verdict: verdict.text,
                                     thumb: thumbPath(lane: id, page: saved.id, version: thumbVersions[saved.id] ?? 1))
            }
            follow(record)
            board.didSave(id, target: target, caseID: result.caseID, pageCount: pages.count, serial: Self.name(of: record),
                          autoSorted: autoSorted, page: info, frontMovedUp: result.frontsMovedUp > 0)
            return PhoneLinkReply(ok: true, message: board.lane(id)?.message ?? "", lane: board.lane(id)?.snapshot)
        } catch {
            // Hồ sơ đang bổ sung đã bị bỏ trên Mac: thả ghim, kẻo ảnh nào gửi tiếp cũng lỗi mà không có lối ra.
            if let now = board.lane(id), now.pinned, let laneBatch = now.batchID, let caseID = now.caseID,
               backend.lookup(laneBatch, caseID) == nil {
                board.startNewCase(id)
                return fail(id, "Hồ sơ đang bổ sung không còn trên Mac. Chọn hồ sơ khác hoặc chụp hồ sơ mới.")
            }
            return fail(id, "Mac chưa lưu được trang này. \(error.localizedDescription)")
        }
    }

    private func remove(_ info: PhonePageInfo, lane id: String, batchID: UUID, caseID: UUID) async -> HTTPResponse {
        // Trang có thể vừa bị thay hay bỏ bởi việc đứng trước trong chuỗi.
        guard board.lane(id)?.page == info else {
            return .json(PhoneLinkReply(ok: false, message: "Chỉ bỏ được trang vừa gửi.", lane: board.lane(id)?.snapshot), status: 400)
        }
        do {
            let batch = try await backend.delete(batchID, caseID, info.kind, info.id)
            follow(batch.cases.first { $0.id == caseID })
            let count = batch.cases.first { $0.id == caseID }?.pages(info.kind).count ?? 0
            board.didDelete(id, pageCount: count)
            return snapshot(id)
        } catch {
            return .json(PhoneLinkReply(ok: false, message: "Mac chưa bỏ được trang này. \(error.localizedDescription)",
                                        lane: board.lane(id)?.snapshot), status: 500)
        }
    }

    private func thumbPath(lane: String, page: UUID, version: Int) -> String {
        "/thumb?t=\(token)&lane=\(lane)&page=\(page.uuidString)&v=\(version)"
    }

    /// Ảnh xem trước dựng từ file trang hiện có, ngoài luồng chính.
    private func thumbnail(of info: PhonePageInfo, lane: PhoneLane) async -> Data? {
        guard let batchID = lane.batchID, let caseID = lane.caseID, let record = backend.lookup(batchID, caseID),
              let page = record.pages(info.kind).first(where: { $0.id == info.id }) else { return nil }
        let url = await backend.pageFile(batchID, page)
        let rotation = page.rotation, enhancement = page.enhancement
        return await Task.detached(priority: .userInitiated) {
            PhoneLinkThumbnail.jpeg(fileURL: url, rotation: rotation, enhancement: enhancement)
        }.value
    }

    private static var goneReply: PhoneLinkReply { PhoneLinkReply(ok: false, message: "Mac không còn nhớ máy này. Tham gia lại.") }

    private func fail(_ id: String, _ message: String) -> PhoneLinkReply {
        board.didFail(id, message: message)
        return PhoneLinkReply(ok: false, message: message, lane: board.lane(id)?.snapshot)
    }

    /// Tên chỉ báo khi đã dùng được để xuất; đề xuất chưa chắc không gửi xuống điện thoại. Hồ sơ đơn không có seri: tên
    /// là mã của đơn, chưa đủ mã thì họ tên người kê khai.
    static func name(of record: CaseRecord?) -> String? {
        guard let record else { return nil }
        if let form = record.form { return form.title }
        guard record.serialStatus.isNamed, let serial = record.serial else { return nil }
        return serial.description
    }

    /// Seri đọc xong sau lúc lưu: lấy từ hồ sơ hiện tại mỗi khi điện thoại hỏi.
    private func refreshSerial(_ id: String) {
        guard let lane = board.lane(id), let batchID = lane.batchID, let caseID = lane.caseID else { return }
        board.setSerial(id, Self.name(of: backend.lookup(batchID, caseID)))
    }
}
