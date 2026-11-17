import CoreGraphics
import Foundation
import Network

/// Máy chủ đồng bộ lô đơn và lô quét trên Mac (xem `FormSync`), kèm bản đồ của giao diện Bá Nin cho iPhone tải về
/// (`MapShare`). iPhone đã ghép gọi vào đây; mọi việc gộp do iPhone làm, Mac chỉ trả dữ liệu và ghi bản gộp khi lô chưa đổi
/// từ lúc iPhone đọc.
@MainActor
public final class FormSyncHub: ObservableObject {
    /// Những gì hub cần từ app Mac.
    public struct Backend {
        /// Gọi trước khi trả lời iPhone: ghi nốt những gì đang gõ dở trên Mac, để iPhone thấy đúng bản mới nhất.
        public var prepare: @MainActor () async -> Void
        /// Lô vừa được đồng bộ ghi hay xóa trên Mac: app đọc lại để danh sách và đơn đang mở theo kịp.
        public var changed: @MainActor (Set<UUID>) async -> Void
        /// Kết nối Google của Mac cho iPhone đăng nhập Drive (`FormSyncGoogleClient`); nil là Mac chưa kết nối.
        public var googleClient: @MainActor () -> FormSyncGoogleClient?
        /// Nơi lấy bản đồ cho iPhone (`MapShare`): thư mục Bá Nin, thư mục sổ cấp giấy.
        public var maps: @MainActor () -> MapShareSource
        /// Bản app iPhone mới nhất Mac đang giữ (`FormSyncAppUpdate`); nil là chưa có.
        public var appUpdate: @MainActor () -> FormSyncAppUpdate?
        /// iPhone nhờ cài bản mới: nil là Mac đã nhận việc (cài ở nền), còn không là câu báo vì sao không cài được.
        public var installUpdate: @MainActor (FormSyncInstallRequest) -> String?

        public init(prepare: @escaping @MainActor () async -> Void = {},
                    changed: @escaping @MainActor (Set<UUID>) async -> Void = { _ in },
                    googleClient: @escaping @MainActor () -> FormSyncGoogleClient? = { nil },
                    maps: @escaping @MainActor () -> MapShareSource = { MapShareSource() },
                    appUpdate: @escaping @MainActor () -> FormSyncAppUpdate? = { nil },
                    installUpdate: @escaping @MainActor (FormSyncInstallRequest) -> String? = { _ in
                        "Mac này không cài được bản iPhone."
                    }) {
            self.prepare = prepare
            self.changed = changed
            self.googleClient = googleClient
            self.maps = maps
            self.appUpdate = appUpdate
            self.installUpdate = installUpdate
        }
    }

    /// Máy vừa đồng bộ với Mac (tên do iPhone gửi kèm).
    public struct Visitor: Equatable, Sendable {
        public let name: String
        public let at: Date
    }

    public let store: BatchStore
    public let device: UUID
    public let name: String
    public let token: String
    public private(set) var port: UInt16 = 0
    @Published public private(set) var lastVisitor: Visitor?
    /// Lần cuối iPhone ghi hay xóa gì trên Mac.
    @Published public private(set) var lastChange: Date?

    private var server: PhoneLinkServer?
    private let backend: Backend
    private var tail: Task<Void, Never>?
    /// Danh sách bản đồ đưa iPhone lần gần nhất: `/sync/map` chỉ đọc file có trong đây.
    private var mapCatalog: MapShareCatalog?

    init(store: BatchStore, device: UUID, name: String, token: String, backend: Backend) {
        self.store = store
        self.device = device
        self.name = name
        self.token = token
        self.backend = backend
    }

    /// Hub chưa mở cổng, cho test gọi thẳng `handle`.
    public static func detached(store: BatchStore, device: UUID, name: String, token: String,
                                backend: Backend = Backend()) -> FormSyncHub {
        FormSyncHub(store: store, device: device, name: name, token: token, backend: backend)
    }

    /// Mở cổng trên mọi giao diện (`host` nil) và quảng bá Bonjour (`advertise`). Cổng quen bận thì lấy cổng bất kỳ: mã QR và
    /// Bonjour mang cổng thật. `token` không dùng được thì tạo mã mới; người gọi lưu `hub.token` để lần mở sau giữ nguyên ghép.
    public static func start(store: BatchStore, device: UUID, name: String, token: String?,
                             port: UInt16 = FormSync.preferredPort, host: String? = nil, advertise: Bool = true,
                             backend: Backend = Backend()) async throws -> FormSyncHub {
        let kept = token.flatMap { FormLinkHub.isUsableToken($0) ? $0 : nil }
        let hub = FormSyncHub(store: store, device: device, name: name, token: kept ?? PhoneLinkID.random(16), backend: backend)
        let service = advertise
            ? NWListener.Service(name: name, type: FormSync.serviceType, domain: nil,
                                 txtRecord: NWTXTRecord(["d": device.uuidString]))
            : nil
        let handler: PhoneLinkServer.Handler = { [weak hub] request in
            guard let hub else { return .text("Bá Nin Quét đã dừng đồng bộ.", status: 503) }
            return await hub.handle(request)
        }
        let server: PhoneLinkServer
        do {
            server = try await PhoneLinkServer.start(host: host, port: port, service: service, handler: handler)
        } catch {
            server = try await PhoneLinkServer.start(host: host, port: 0, service: service, handler: handler)
        }
        hub.server = server
        hub.port = server.port
        await store.purgeSyncLeftovers()
        return hub
    }

    public func stop() {
        server?.stop()
        server = nil
    }

    /// Thông tin ghép in vào mã QR: địa chỉ lấy lúc gọi, vì Mac có thể đã đổi mạng từ lúc mở cổng.
    public func peer(hosts: [String]? = nil) -> FormSyncPeer {
        var addresses = hosts ?? LANAddress.ipv4Interfaces().map(\.address)
        if hosts == nil, let primary = LANAddress.primaryIPv4() {
            addresses.removeAll { $0 == primary }
            addresses.insert(primary, at: 0)
        }
        return FormSyncPeer(device: device, name: name, hosts: addresses, port: port, token: token)
    }

    public func pairingQR(side: Int = 512) -> CGImage? {
        QRCode.image(peer().pairURL.absoluteString, side: side)
    }

    // MARK: Yêu cầu

    /// Một yêu cầu từ iPhone; tách khỏi mạng để test gọi thẳng.
    public func handle(_ request: HTTPRequest) async -> HTTPResponse {
        guard (request.headers[FormSync.tokenHeader] ?? request.query["t"]) == token else {
            return Self.reply(FormSyncReply(ok: false, message: FormSyncError.forbidden.errorDescription), status: 403)
        }
        if let visitor = request.headers[FormSync.deviceNameHeader], !visitor.isEmpty {
            lastVisitor = Visitor(name: visitor.removingPercentEncoding ?? visitor, at: Date())
        }
        switch (request.method, request.path) {
        case ("GET", "/sync/hello"):
            return Self.reply(FormSyncHello(device: device, name: name))
        case ("GET", "/sync/google"):
            guard let client = backend.googleClient() else { return .text("Mac chưa kết nối Google Drive.", status: 404) }
            return Self.reply(client)
        case ("GET", "/sync/app-update"):
            guard let update = backend.appUpdate() else { return .text(Self.noPhoneBuild, status: 404) }
            return Self.reply(update)
        case ("POST", "/sync/app-update"):
            guard let body = try? FormSync.decoder.decode(FormSyncInstallRequest.self, from: request.body),
                  FormSyncInstallRequest.isDeviceID(body.device) else { return Self.bad("Yêu cầu cập nhật không đọc được.") }
            guard let update = backend.appUpdate() else {
                return Self.reply(FormSyncReply(ok: false, message: Self.noPhoneBuild), status: 404)
            }
            // Mac đã có bản khác bản iPhone vừa thấy: không cài thứ người dùng chưa xem.
            guard update.version == body.version, update.build == body.build else {
                return Self.reply(FormSyncReply(ok: false, message: "Mac vừa có bản khác. Mở lại Cập nhật phần mềm để xem bản mới."),
                                  status: 412)
            }
            if let problem = backend.installUpdate(body) {
                return Self.reply(FormSyncReply(ok: false, message: problem), status: 503)
            }
            return Self.reply(FormSyncReply(ok: true), status: 202)
        case ("GET", "/sync/state"):
            // `from`: mốc cửa sổ lô quét do iPhone tính (`FormSync.scanCutoff`). Thiếu thì chỉ lô đơn.
            let from = request.query["from"].flatMap { FormSync.isoFormatter.date(from: $0) } ?? .distantFuture
            await backend.prepare()
            let summaries = await store.syncSummaries().filter { $0.inScope(from: from) }
            let tag = FormSyncState.tag(of: summaries)
            return Self.reply(FormSyncState(tag: tag, batches: request.query["since"] == tag ? nil : summaries))
        case ("GET", "/sync/batch"):
            guard let id = request.query["id"].flatMap(UUID.init(uuidString:)) else { return Self.bad("Thiếu mã lô.") }
            guard let reply = try? await store.syncBatch(id) else { return .text("Không có lô này.", status: 404) }
            return Self.reply(reply)
        case ("GET", "/sync/file"):
            guard let id = request.query["batch"].flatMap(UUID.init(uuidString:)), let name = request.query["name"],
                  let url = await store.syncFileURL(batchID: id, name: name),
                  let data = try? Data(contentsOf: url) else { return .text("Không có file này.", status: 404) }
            return HTTPResponse(status: 200, headers: [("Content-Type", "application/octet-stream")], body: data)
        case ("PUT", "/sync/file"):
            guard let id = request.query["batch"].flatMap(UUID.init(uuidString:)), let name = request.query["name"] else {
                return Self.bad("Thiếu mã lô hay tên file.")
            }
            do {
                try await store.receiveSyncFile(batchID: id, name: name, data: request.body)
                return HTTPResponse(status: 204)
            } catch {
                return Self.reply(FormSyncReply(ok: false, message: error.localizedDescription), status: 500)
            }
        case ("GET", "/sync/incoming"):
            guard let id = request.query["batch"].flatMap(UUID.init(uuidString:)) else { return Self.bad("Thiếu mã lô.") }
            return Self.reply(FormSyncIncoming(files: await store.syncIncomingFiles(batchID: id)))
        case ("GET", "/sync/maps"):
            let catalog = await freshMapCatalog()
            return Self.reply(catalog.list)
        case ("GET", "/sync/map"):
            guard let path = request.query["path"] else { return Self.bad("Thiếu đường dẫn bản đồ.") }
            var url = mapCatalog?.url(for: path)
            if url == nil { url = await freshMapCatalog().url(for: path) }
            guard let url, let data = await Task.detached(operation: { try? Data(contentsOf: url) }).value else {
                return .text("Mac không còn file bản đồ này.", status: 404)
            }
            return HTTPResponse(status: 200, headers: [("Content-Type", "application/octet-stream")], body: data)
        case ("POST", "/sync/apply"):
            guard let body = try? FormSync.decoder.decode(FormSyncApplyRequest.self, from: request.body) else {
                return Self.bad("Dữ liệu đồng bộ không đọc được.")
            }
            // Mac đọc thiếu trường của bản iPhone gửi thì băm ra khác: ghi vào là mất dữ liệu, nên từ chối.
            let mine = body.content.cases.map { FormSyncCaseDigest(id: $0.id, hash: FormSync.digest($0)) }
            guard mine == body.digests else {
                return Self.reply(FormSyncReply(ok: false, message: FormSyncError.versionMismatch.errorDescription), status: 422)
            }
            return await enqueue { await self.apply(body) }
        case ("POST", "/sync/delete"):
            guard let id = request.query["id"].flatMap(UUID.init(uuidString:)),
                  let revision = request.query["rev"].flatMap(Int.init) else { return Self.bad("Thiếu mã lô.") }
            return await enqueue { await self.delete(id, revision: revision) }
        default:
            return .text("Không có yêu cầu này.", status: 404)
        }
    }

    /// Đọc lại danh sách bản đồ (ở luồng nền) và nhớ cho `/sync/map`.
    private func freshMapCatalog() async -> MapShareCatalog {
        let source = backend.maps()
        let catalog = await Task.detached(priority: .userInitiated) { MapShare.catalog(source) }.value
        mapCatalog = catalog
        return catalog
    }

    private func apply(_ body: FormSyncApplyRequest) async -> HTTPResponse {
        await backend.prepare()
        do {
            let batch = try await store.applySync(body.content, expectedRevision: body.expectedRevision)
            lastChange = Date()
            await backend.changed([batch.id])
            return Self.reply(FormSyncReply(ok: true, summary: FormSyncBatchSummary(batch: batch)))
        } catch FormSyncError.changedDuringSync {
            return Self.reply(FormSyncReply(ok: false, message: FormSyncError.changedDuringSync.errorDescription), status: 409)
        } catch FormSyncError.missingFile(let name) {
            return Self.reply(FormSyncReply(ok: false, message: FormSyncError.missingFile(name).errorDescription,
                                            missing: [name]), status: 400)
        } catch {
            return Self.reply(FormSyncReply(ok: false, message: error.localizedDescription), status: 500)
        }
    }

    private func delete(_ id: UUID, revision: Int) async -> HTTPResponse {
        await backend.prepare()
        do {
            try await store.deleteSyncedBatch(id, expectedRevision: revision)
            lastChange = Date()
            await backend.changed([id])
            return Self.reply(FormSyncReply(ok: true))
        } catch FormSyncError.changedDuringSync {
            return Self.reply(FormSyncReply(ok: false, message: FormSyncError.changedDuringSync.errorDescription), status: 409)
        } catch SmartDocError.batchNotFound {
            // Lô đã không còn: đúng điều iPhone muốn.
            return Self.reply(FormSyncReply(ok: true))
        } catch {
            return Self.reply(FormSyncReply(ok: false, message: error.localizedDescription), status: 500)
        }
    }

    /// Ghi và xóa đi lần lượt, không chen nhau.
    private func enqueue(_ work: @escaping @MainActor () async -> HTTPResponse) async -> HTTPResponse {
        let previous = tail
        let task = Task { () -> HTTPResponse in
            await previous?.value
            return await work()
        }
        tail = Task { _ = await task.value }
        return await task.value
    }

    nonisolated static func reply<T: Encodable>(_ value: T, status: Int = 200) -> HTTPResponse {
        guard let body = try? FormSync.encoder.encode(value) else { return .text("Không tạo được phản hồi.", status: 500) }
        return HTTPResponse(status: status, headers: [("Content-Type", "application/json; charset=utf-8"),
                                                      ("Cache-Control", "no-store")], body: body)
    }

    nonisolated static let noPhoneBuild = "Mac chưa có bản iPhone nào để cập nhật."

    nonisolated static func bad(_ message: String) -> HTTPResponse {
        reply(FormSyncReply(ok: false, message: message), status: 400)
    }
}
