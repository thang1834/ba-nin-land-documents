import Foundation
import Network

/// Đường gửi yêu cầu tới máy chủ đồng bộ: HTTP thật (`FormSyncHTTPTransport`) hay gọi thẳng hub trong test.
public protocol FormSyncTransport: Sendable {
    func send(_ method: String, _ path: String, query: [String: String], body: Data?) async throws -> (status: Int, data: Data)
}

/// HTTP tới Mac trong mạng nội bộ.
public struct FormSyncHTTPTransport: FormSyncTransport {
    public let host: String
    public let port: UInt16
    let token: String
    let deviceName: String
    let session: URLSession

    public init(host: String, port: UInt16, token: String, deviceName: String, timeout: TimeInterval = 30) {
        self.host = host
        self.port = port
        self.token = token
        self.deviceName = deviceName
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = timeout
        configuration.timeoutIntervalForResource = max(timeout, 300)
        configuration.waitsForConnectivity = false
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        session = URLSession(configuration: configuration)
    }

    public func send(_ method: String, _ path: String, query: [String: String], body: Data?) async throws
        -> (status: Int, data: Data) {
        var parts = URLComponents()
        parts.scheme = "http"
        parts.host = host
        parts.port = Int(port)
        parts.path = path
        if !query.isEmpty { parts.queryItems = query.sorted { $0.key < $1.key }.map { URLQueryItem(name: $0.key, value: $0.value) } }
        guard let url = parts.url else { throw FormSyncError.unreachable }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue(token, forHTTPHeaderField: FormSync.tokenHeader)
        request.setValue(Self.headerValue(deviceName), forHTTPHeaderField: FormSync.deviceNameHeader)
        if let body {
            request.httpBody = body
            request.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        }
        do {
            let (data, response) = try await session.data(for: request)
            return ((response as? HTTPURLResponse)?.statusCode ?? 0, data)
        } catch is CancellationError {
            throw CancellationError()
        } catch {
            throw FormSyncError.unreachable
        }
    }

    /// Tên máy có dấu, emoji: mã hóa phần trăm để header chỉ còn ASCII; Mac giải lại.
    static func headerValue(_ name: String) -> String {
        name.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "iPhone"
    }
}

/// Gọi thẳng hub, không qua mạng (test, hay khi cả hai ở cùng tiến trình).
public struct FormSyncDirectTransport: FormSyncTransport {
    let token: String
    let deviceName: String
    let handle: @Sendable (HTTPRequest) async -> HTTPResponse

    public init(token: String, deviceName: String = "iPhone", handle: @escaping @Sendable (HTTPRequest) async -> HTTPResponse) {
        self.token = token
        self.deviceName = deviceName
        self.handle = handle
    }

    public func send(_ method: String, _ path: String, query: [String: String], body: Data?) async throws
        -> (status: Int, data: Data) {
        let headers = [FormSync.tokenHeader: token,
                       FormSync.deviceNameHeader: FormSyncHTTPTransport.headerValue(deviceName),
                       "content-length": String(body?.count ?? 0)]
        let response = await handle(HTTPRequest(method: method, path: path, query: query, headers: headers, body: body ?? Data()))
        return (response.status, response.body)
    }
}

/// Kết quả một lần đồng bộ, nhìn từ iPhone.
public struct FormSyncReport: Equatable, Sendable {
    /// Số đơn mới hay đã sửa nhận về máy này.
    public var receivedForms = 0
    /// Số đơn mới hay đã sửa gửi lên Mac.
    public var sentForms = 0
    /// Lô trên máy này vừa được ghi.
    public var changedHere: Set<UUID> = []
    /// Lô trên máy này vừa bị xóa (theo Mac, hay vì đã gộp vào lô cùng tên của Mac).
    public var removedHere: Set<UUID> = []
    /// Lô đã gộp vào lô cùng tên của Mac: mã cũ → mã mới, để giao diện chọn theo.
    public var moved: [UUID: UUID] = [:]
    /// Số lô Mac vừa ghi hay xóa theo máy này.
    public var changedThere = 0
    /// Số ảnh toàn khung vừa bỏ khỏi máy này vì Mac đã giữ (lô quét).
    public var releasedOriginals = 0

    public init() {}

    public var touchedHere: Bool { !changedHere.isEmpty || !removedHere.isEmpty }
    public var isEmpty: Bool { !touchedHere && changedThere == 0 }
}

/// Máy khách đồng bộ (iPhone): đọc lô đơn của Mac, gộp với lô trên máy, ghi bản gộp về cả hai bên.
/// Mỗi Mac đã ghép có một file ghi nhớ riêng (`FormSyncBase`) trong `ledgerDirectory`.
public actor FormSyncClient {
    public let store: BatchStore
    let ledgerDirectory: URL
    private var tail: Task<Void, Never>?

    public init(store: BatchStore, ledgerDirectory: URL) {
        self.store = store
        self.ledgerDirectory = ledgerDirectory
    }

    // MARK: Ghi nhớ

    private func baseURL(_ peer: UUID) -> URL { ledgerDirectory.appendingPathComponent("base-\(peer.uuidString).json") }

    func loadBase(_ peer: UUID) -> FormSyncBase {
        guard let data = try? Data(contentsOf: baseURL(peer)),
              let base = try? FormSync.decoder.decode(FormSyncBase.self, from: data), base.peer == peer else {
            return FormSyncBase(peer: peer)
        }
        return base
    }

    private func saveBase(_ base: FormSyncBase) throws {
        try FileManager.default.createDirectory(at: ledgerDirectory, withIntermediateDirectories: true)
        try AtomicFile.write(try FormSync.encoder.encode(base), to: baseURL(base.peer))
    }

    /// Bỏ ghép: lần ghép sau coi như chưa đồng bộ lần nào (gộp, không xóa gì).
    public func forget(peer: UUID) {
        try? FileManager.default.removeItem(at: baseURL(peer))
    }

    // MARK: Hồ sơ quét Mac xóa theo

    private var removalsURL: URL { ledgerDirectory.appendingPathComponent("mac-removals.json") }

    /// Hồ sơ quét máy này bỏ mà Mac phải xóa theo, theo mã lô. Khác xóa thường (Mac giữ, lô hôm nay tải về lại): chỉ nút
    /// giữ một bản của hồ sơ trùng seri (`SerialDuplicates`) ghi vào đây. Không theo Mac nào: Mac đang ghép xóa theo.
    func loadRemovals() -> [UUID: Set<UUID>] {
        guard let data = try? Data(contentsOf: removalsURL),
              let raw = try? FormSync.decoder.decode([String: [String]].self, from: data) else { return [:] }
        var result: [UUID: Set<UUID>] = [:]
        for (batch, cases) in raw {
            guard let id = UUID(uuidString: batch) else { continue }
            let ids = Set(cases.compactMap(UUID.init(uuidString:)))
            if !ids.isEmpty { result[id] = ids }
        }
        return result
    }

    private func saveRemovals(_ removals: [UUID: Set<UUID>]) throws {
        let kept = removals.filter { !$0.value.isEmpty }
        guard !kept.isEmpty else {
            try? FileManager.default.removeItem(at: removalsURL)
            return
        }
        let raw = Dictionary(uniqueKeysWithValues: kept.map { ($0.key.uuidString, $0.value.map(\.uuidString).sorted()) })
        try FileManager.default.createDirectory(at: ledgerDirectory, withIntermediateDirectories: true)
        try AtomicFile.write(try FormSync.encoder.encode(raw), to: removalsURL)
    }

    /// Ghi các hồ sơ quét sắp xóa trên máy này để Mac xóa theo (cất vào `.sync-trash` của Mac) ở lần đồng bộ sau. Gọi
    /// trước khi xóa trên máy này; xóa không được thì `cancelMacRemoval`. Mac đã sửa hồ sơ đó sau lần đồng bộ trước thì Mac
    /// giữ và hồ sơ về lại máy này, như mọi lần hai bên cùng đổi. Thôi nhớ khi Mac không còn hồ sơ, hay lô không còn trên
    /// máy này.
    public func removeOnMac(batchID: UUID, caseIDs: Set<UUID>) throws {
        guard !caseIDs.isEmpty else { return }
        var removals = loadRemovals()
        removals[batchID, default: []].formUnion(caseIDs)
        try saveRemovals(removals)
    }

    public func cancelMacRemoval(batchID: UUID, caseIDs: Set<UUID>) {
        var removals = loadRemovals()
        guard let ids = removals[batchID] else { return }
        removals[batchID] = ids.subtracting(caseIDs)
        try? saveRemovals(removals)
    }

    /// Sau một lượt: bỏ lời nhắc của lô không còn trên máy này, và hồ sơ Mac không còn (đã xóa theo, hay chưa từng có).
    private func pruneRemovals(_ base: FormSyncBase, localBatches: Set<UUID>) {
        let removals = loadRemovals()
        guard !removals.isEmpty else { return }
        var kept: [UUID: Set<UUID>] = [:]
        for (batch, ids) in removals where localBatches.contains(batch) {
            guard let entry = base[batch] else { continue }
            kept[batch] = ids.filter { entry.remote($0) != nil }
        }
        if kept != removals { try? saveRemovals(kept) }
    }

    // MARK: Đồng bộ

    /// Một lần đồng bộ trọn vẹn. Gọi chồng nhau thì lần sau chờ lần trước xong rồi mới chạy. `now` quyết cửa sổ lô quét
    /// (`FormSync.scanCutoff`); test đặt để thử lô ra khỏi cửa sổ.
    public func sync(peer: UUID, transport: FormSyncTransport, now: Date = Date()) async throws -> FormSyncReport {
        let previous = tail
        let work = Task { () -> Result<FormSyncReport, Error> in
            await previous?.value
            do { return .success(try await self.run(peer: peer, transport: transport, now: now)) } catch { return .failure(error) }
        }
        tail = Task { _ = await work.value }
        return try await work.value.get()
    }

    private func run(peer: UUID, transport: FormSyncTransport, now: Date) async throws -> FormSyncReport {
        let hello: FormSyncHello = try await get(transport, "/sync/hello")
        guard hello.protocolVersion == FormSync.protocolVersion else { throw FormSyncError.versionMismatch }
        guard hello.device == peer else { throw FormSyncError.otherMac(hello.name) }

        let from = FormSync.scanCutoff(now: now)
        let keepFrom = FormSync.phoneScanCutoff(now: now)
        let fromText = FormSync.isoFormatter.string(from: from)
        var base = loadBase(peer)
        // Lô quét vừa ra khỏi cửa sổ: thôi theo dõi, không xóa ở đâu cả.
        let kept = base.batches.filter { $0.value.inScope(from: from) }
        if kept.count != base.batches.count {
            base.batches = kept
            base.remoteTag = nil
            try saveBase(base)
        }
        // Lô quét hôm nay phải đúng như Mac: hồ sơ hay lô máy này đã xóa mà Mac còn (ghi nhớ của bản trước 16/11/2026 giữ
        // chúng là ẩn / đã bỏ) thì quên dấu đó để tải về lại. Lô đã bỏ thì coi như chưa có trên máy này.
        var revived = false
        for (key, entry) in base.batches where entry.kind == nil {
            guard let createdAt = entry.createdAt, FormSync.mirrorsMac(createdAt: createdAt, now: now),
                  entry.isDropped || !(entry.hidden ?? []).isEmpty else { continue }
            if entry.isDropped {
                base.batches[key] = nil
            } else {
                var shown = entry
                shown.hidden = nil
                base.batches[key] = shown
            }
            revived = true
        }
        if revived {
            base.remoteTag = nil
            try saveBase(base)
        }
        var report = FormSyncReport()
        var localSummaries = await store.syncSummaries().filter { $0.inScope(from: from) }
        // Lô quét ngày cũ mà máy này không đổi gì từ lần đồng bộ trước (Mac đã có đúng bản này): bỏ khỏi máy này, Mac giữ.
        // Lô chưa đồng bộ lần nào hay còn thay đổi chưa gửi thì giữ tới khi Mac nhận đủ.
        for summary in localSummaries where summary.kind == nil && summary.createdAt < keepFrom {
            guard var entry = base[summary.id], !entry.isDropped, entry.matchesLocal(summary) else { continue }
            guard (try? await store.dropSyncedBatch(summary.id, expectedRevision: summary.revision)) != nil else { continue }
            entry.drop()
            base[summary.id] = entry
            report.removedHere.insert(summary.id)
        }
        if !report.removedHere.isEmpty {
            localSummaries.removeAll { report.removedHere.contains($0.id) }
            try saveBase(base)
        }
        var state: FormSyncState = try await get(transport, "/sync/state", ["since": base.remoteTag ?? "", "from": fromText])
        if state.batches == nil {
            // Mac không đổi gì: chỉ còn việc khi máy này đổi.
            if Self.unchanged(localSummaries, base) {
                await releaseOriginals(base, report: &report)
                return report
            }
            state = try await get(transport, "/sync/state", ["from": fromText])
        }
        guard let remoteSummaries = state.batches?.filter({ $0.inScope(from: from) }) else {
            throw FormSyncError.server("Mac trả lời thiếu danh sách lô.")
        }

        let local = Dictionary(localSummaries.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        let remote = Dictionary(remoteSummaries.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })

        // Lô trên máy này chưa đồng bộ lần nào mà Mac có lô cùng tên, cùng loại (hai máy tự tạo lô hôm nay, hay lần gộp trước
        // chưa xóa được lô cũ): gộp vào lô của Mac, giữ mã lô của Mac. Lô quét và lô đơn cùng ngày trùng tên nhưng khác loại.
        var folds: [UUID: [UUID]] = [:]  // mã lô Mac → các lô trên máy này gộp vào nó
        for summary in localSummaries.sorted(by: { $0.id.uuidString < $1.id.uuidString })
        where remote[summary.id] == nil && base[summary.id] == nil {
            if let match = remoteSummaries.first(where: { $0.name == summary.name && $0.kind == summary.kind }) {
                folds[match.id, default: []].append(summary.id)
            }
        }

        var ids = Set(remote.keys).union(local.keys).union(base.batches.keys.compactMap(UUID.init(uuidString:)))
        ids.subtract(folds.values.joined())
        for id in ids.sorted(by: { $0.uuidString < $1.uuidString }) {
            var settled: Set<UUID> = []
            try await syncBatch(id, folds: folds[id] ?? [], local: local[id], remote: remote[id], keepFrom: keepFrom,
                                base: &base, transport: transport, settled: &settled, report: &report)
            try saveBase(base)
            if !settled.isEmpty { cancelMacRemoval(batchID: id, caseIDs: settled) }
        }
        // Mac vừa ghi theo máy này thì mã của nó đã đổi: lần sau hỏi lại đủ danh sách một lần.
        base.remoteTag = report.changedThere == 0 ? state.tag : nil
        try saveBase(base)
        pruneRemovals(base, localBatches: Set(await store.syncSummaries().map(\.id)))
        await releaseOriginals(base, report: &report)
        return report
    }

    /// Lô quét: hồ sơ không đổi từ lần gộp gần nhất mà Mac cũng có (lúc gộp hai bên giữ đúng một bản, kể cả file) thì ảnh
    /// toàn khung của nó trên máy này là bản thừa: bỏ, Mac giữ. Sổ ghi của lô không đổi nên Mac không thấy gì khác. Hồ sơ
    /// vừa chụp hay vừa sửa chưa gửi đi thì giữ đủ. Lô đơn không bỏ.
    private func releaseOriginals(_ base: FormSyncBase, report: inout FormSyncReport) async {
        for summary in await store.syncSummaries() where summary.kind == nil {
            guard let entry = base[summary.id], !entry.isDropped else { continue }
            let synced = Set(summary.cases.filter { entry.local($0.id) == $0.hash && entry.remote($0.id) != nil }.map(\.id))
            guard !synced.isEmpty else { continue }
            let freed = try? await store.releaseOriginals(batchID: summary.id, cases: synced, expectedRevision: summary.revision)
            report.releasedOriginals += freed ?? 0
        }
    }

    /// Lô quét đã bỏ khỏi máy này (`dropped`) không tính: máy này không còn lô đó.
    static func unchanged(_ local: [FormSyncBatchSummary], _ base: FormSyncBase) -> Bool {
        guard local.count == base.batches.values.filter({ !$0.isDropped }).count else { return false }
        return local.allSatisfy { summary in base[summary.id].map { !$0.isDropped && $0.matchesLocal(summary) } == true }
    }

    /// Đồng bộ một lô. `folds`: lô khác trên máy này phải gộp vào lô này (mang mã của Mac) rồi bỏ đi. `keepFrom`: lô quét
    /// của Mac tạo trước mốc này không tải về máy này.
    ///
    /// Lô quét: Mac là kho chính, không bao giờ xóa theo máy này. Lô hôm nay (`FormSync.mirrorsMac`) máy này giữ đúng như
    /// Mac: hồ sơ hay cả lô máy này đã xóa mà Mac còn thì tải về lại. Lô ngày cũ còn trên máy này mà máy này xóa bớt thì
    /// nhớ để không tải lại (`dropped`, `hidden`); ghi lô lên Mac thì chen lại các hồ sơ ẩn. Hồ sơ trong `removeOnMac` thì
    /// Mac xóa theo như lô đơn. Lô đơn đồng bộ hai chiều, kể cả xóa. `settled`: hồ sơ của `removeOnMac` lượt này đã gộp
    /// xong (Mac đã xóa, hay Mac đã sửa nên giữ), để quên lời nhắc khi lượt ghi xong.
    private func syncBatch(_ id: UUID, folds: [UUID], local: FormSyncBatchSummary?, remote: FormSyncBatchSummary?,
                           keepFrom: Date, base: inout FormSyncBase, transport: FormSyncTransport,
                           settled: inout Set<UUID>, report: inout FormSyncReport) async throws {
        var entry = base[id]
        let moving = !folds.isEmpty
        guard local != nil || remote != nil || moving else {
            base[id] = nil
            return
        }
        let isScan: Bool
        if let summary = local ?? remote { isScan = summary.kind == nil } else { isScan = entry?.kind == nil && entry?.createdAt != nil }
        let created = (remote ?? local)?.createdAt ?? entry?.createdAt
        let mirrored = isScan && created.map { $0 >= keepFrom } == true
        if isScan, local == nil, !moving {
            if var known = entry {
                // Mac cũng không còn lô: thôi nhớ.
                guard let remote else {
                    base[id] = nil
                    return
                }
                if mirrored {
                    // Lô hôm nay máy này vừa xóa cả lô: Mac giữ, tải về lại như lô chưa có trên máy này.
                    entry = nil
                } else {
                    // Lô ngày cũ máy này vừa xóa: Mac giữ, máy này không tải lại.
                    if !known.isDropped {
                        known.drop(also: remote.cases.map(\.id))
                        base[id] = known
                    }
                    return
                }
            } else if let remote, remote.createdAt < keepFrom {
                // Lô quét của Mac chưa có trên máy này: chỉ tải lô của những ngày máy này giữ.
                return
            }
        }
        let localChanged = local.map { summary in entry.map { !$0.matchesLocal(summary) } ?? true } ?? (entry != nil)
        let remoteChanged = remote.map { summary in entry.map { !$0.matchesRemote(summary) } ?? true } ?? (entry != nil)
        guard localChanged || remoteChanged || moving else { return }

        var localBatch: Batch?
        var folded: [Batch] = []
        do {
            if local != nil { localBatch = try await store.batch(id) }
            for other in folds { folded.append(try await store.batch(other)) }
        } catch {
            throw FormSyncError.changedDuringSync
        }
        var remoteBatch: Batch?
        var remoteHashes: [UUID: String] = [:]
        if remote != nil {
            let (status, data) = try await transport.send("GET", "/sync/batch", query: ["id": id.uuidString], body: nil)
            if status == 404 { throw FormSyncError.changedDuringSync }
            let reply: FormSyncBatchReply = try Self.decode(status, data)
            // Máy này đọc thiếu trường của Mac thì băm ra khác: gộp rồi gửi lại sẽ làm mất dữ liệu trên Mac.
            guard reply.batch.cases.map(FormSync.digest) == reply.summary.cases.map(\.hash) else {
                throw FormSyncError.versionMismatch
            }
            remoteBatch = reply.batch
            remoteHashes = reply.summary.hashes
        }
        // Bản của máy này đem gộp: lô cùng mã, cộng đơn của các lô gộp vào (trùng mã đơn thì giữ bản sửa sau).
        var mergeLocal = localBatch
        if moving, let first = localBatch ?? folded.first {
            var view = Batch(id: id, name: first.name, createdAt: remoteBatch?.createdAt ?? first.createdAt, kind: first.kind)
            var order: [UUID] = []
            var newest: [UUID: CaseRecord] = [:]
            for record in (localBatch?.cases ?? []) + folded.flatMap(\.cases) {
                guard let kept = newest[record.id] else {
                    order.append(record.id)
                    newest[record.id] = record
                    continue
                }
                newest[record.id] = FormSyncMerge.newer(record, kept)
            }
            view.cases = order.compactMap { newest[$0] }
            mergeLocal = view
        }
        let localHashes = mergeLocal.map { FormSyncBatchSummary(batch: $0).hashes } ?? [:]
        let localFiles = Set(([localBatch].compactMap { $0 } + folded).flatMap { $0.cases.flatMap(\.allFiles) })

        // Lô quét: hồ sơ có ở máy này lần trước mà nay không còn là máy này đã xóa. Mac giữ cả hai trường hợp.
        // Lô hôm nay: gộp như thể máy này chưa từng có chúng, nên hồ sơ Mac còn giữ về lại máy này.
        // Lô ngày cũ: gộp như thể Mac không có chúng (không xóa trên Mac, không tải lại), rồi chen lại khi ghi lên Mac. Mac
        // đã xóa hồ sơ ẩn thì thôi nhớ.
        // Trừ hồ sơ bỏ bằng nút giữ một bản của hồ sơ trùng seri (`removeOnMac`): để nguyên trong ghi nhớ, gộp thấy máy này
        // đã xóa mà Mac chưa sửa, nên Mac xóa theo.
        let asked = isScan ? loadRemovals()[id] ?? [] : []
        let removing = Self.honored(asked, remote: remoteBatch, local: mergeLocal)
        var hidden = mirrored ? [] : entry?.hiddenIDs ?? []
        var remoteView = remoteBatch
        var mergeBase = entry
        if mirrored, var view = mergeBase, let mergeLocal {
            let present = Set(mergeLocal.cases.map(\.id.uuidString))
            let gone = Set(view.local.keys).subtracting(present).subtracting(removing.map(\.uuidString))
            if !gone.isEmpty {
                view.local = view.local.filter { !gone.contains($0.key) }
                view.remote = view.remote.filter { !gone.contains($0.key) }
                mergeBase = view
            }
        } else if isScan {
            if let entry, let mergeLocal {
                let present = Set(mergeLocal.cases.map(\.id))
                hidden.formUnion(entry.local.keys.compactMap(UUID.init(uuidString:))
                    .filter { !present.contains($0) && !removing.contains($0) })
            }
            hidden = remoteBatch.map { hidden.intersection($0.cases.map(\.id)) } ?? []
            if !hidden.isEmpty {
                remoteView?.cases.removeAll { hidden.contains($0.id) }
                remoteHashes = remoteHashes.filter { !hidden.contains($0.key) }
                let keys = Set(hidden.map(\.uuidString))
                if var view = mergeBase {
                    view.local = view.local.filter { !keys.contains($0.key) }
                    view.remote = view.remote.filter { !keys.contains($0.key) }
                    mergeBase = view
                }
            }
        }

        var outcome = FormSyncMerge.outcome(local: mergeLocal, localHashes: localHashes, remote: remoteView,
                                            remoteHashes: remoteHashes, base: mergeBase)
        // Lượt này gộp xong thì các hồ sơ Mac phải xóa theo đã có kết quả: Mac đã xóa, hay Mac đã sửa nên giữ và gửi về lại.
        let localIDs = Set(mergeLocal?.cases.map(\.id) ?? [])
        settled = asked.filter { entry?.local($0) != nil && !localIDs.contains($0) }
        if moving {
            // Lô gộp vào phải được ghi dưới mã của Mac dù nội dung đã khớp.
            switch outcome {
            case .write(let content, _, let toRemote): outcome = .write(content, local: true, remote: toRemote)
            default: if let remoteBatch { outcome = .write(FormSyncContent(batch: remoteBatch), local: true, remote: false) }
            }
        }

        // Ảnh toàn khung máy này đã bỏ vì Mac giữ (BatchStore+Originals): sổ ghi còn nhắc tới, file thì không còn ở đây.
        var released: Set<String> = []
        for owner in [localBatch].compactMap({ $0 }) + folded {
            released.formUnion(await store.releasedOriginals(batchID: owner.id))
        }
        if !released.isEmpty, case .write(let content, let toLocal, true) = outcome {
            // Bản sắp gửi nhắc tới ảnh toàn khung mà Mac cũng không còn (Mac đã xóa hồ sơ, máy này sửa nó sau đó): không máy
            // nào còn file, nên bỏ lời nhắc ở cả hai bên thay vì kẹt vì thiếu file.
            let have = Set(remoteBatch?.cases.flatMap(\.allFiles) ?? [])
            let gone = released.intersection(content.cases.flatMap(\.originalFiles)).subtracting(have)
            if !gone.isEmpty {
                outcome = .write(content.droppingOriginals(gone), local: toLocal || localBatch != nil, remote: true)
            }
        }

        switch outcome {
        case .keep:
            // Băm của đúng bản vừa đọc ra để gộp, không phải bản tóm tắt lúc đầu (có thể đã cũ).
            if localBatch != nil, let remoteBatch {
                base[id] = .init(name: remoteBatch.name, kind: remoteBatch.kind, createdAt: remoteBatch.createdAt,
                                 local: localHashes, remote: remoteHashes, hidden: hidden)
            }
        case .deleteLocal:
            guard let localBatch else { return }
            try await store.deleteSyncedBatch(localBatch.id, expectedRevision: localBatch.revision)
            report.removedHere.insert(localBatch.id)
            base[id] = nil
        case .deleteRemote:
            guard let remote else { return }
            // Lô quét: Mac giữ, máy này chỉ thôi đồng bộ lô đó.
            if isScan, var entry {
                entry.drop(also: remote.cases.map(\.id))
                base[id] = entry
                return
            }
            let (status, data) = try await transport.send("POST", "/sync/delete",
                                                          query: ["id": id.uuidString, "rev": String(remote.revision)], body: nil)
            let _: FormSyncReply = try Self.decode(status, data)
            report.changedThere += 1
            base[id] = nil
        case .write(let content, let toLocal, let toRemote):
            var localAfter = localHashes
            var remoteAfter = remoteHashes
            var name = content.name
            let owners = [localBatch].compactMap { $0 } + folded
            // Bản ghi lên Mac mang lại hồ sơ ẩn đúng chỗ cũ: Mac giữ thứ máy này đã xóa.
            let remoteContent = isScan ? Self.restoring(hidden, into: content, from: remoteBatch) : content
            if toRemote {
                let have = Set(remoteBatch?.cases.flatMap(\.allFiles) ?? [])
                let pending = remoteContent.files.filter { !have.contains($0) }
                // Lượt trước đứt giữa chừng (mạng chập chờn, app xuống nền) hay Mac từ chối vì lô vừa đổi: file Mac đã nhận
                // trọn thì không gửi lại. Tên file trang không bao giờ được ghi lại nội dung khác, nên khớp số byte là đủ.
                let received = pending.isEmpty ? [:] : try await Self.received(batch: id, transport: transport)
                for file in pending {
                    var url: URL?
                    for owner in owners where url == nil { url = await store.syncFileURL(batchID: owner.id, name: file) }
                    guard let url else { throw FormSyncError.missingFile(file) }
                    if let size = received[file],
                       (try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize == size { continue }
                    guard let data = try? Data(contentsOf: url) else { throw FormSyncError.missingFile(file) }
                    let (status, reply) = try await transport.send("PUT", "/sync/file",
                                                                   query: ["batch": id.uuidString, "name": file], body: data)
                    guard (200..<300).contains(status) else { try Self.fail(status, reply) }
                }
                let request = FormSyncApplyRequest(content: remoteContent, expectedRevision: remoteBatch?.revision)
                let (status, data) = try await transport.send("POST", "/sync/apply", query: [:],
                                                              body: try FormSync.encoder.encode(request))
                let reply: FormSyncReply = try Self.decode(status, data)
                guard let summary = reply.summary else { throw FormSyncError.server("Mac trả lời thiếu bản đã ghi.") }
                remoteAfter = summary.hashes
                name = summary.name
                report.changedThere += 1
                report.sentForms += Self.differing(content.cases, from: remoteView?.cases ?? [])
            }
            if toLocal {
                let incoming = store.syncIncomingDir(batchID: id)
                // File máy này đã bỏ lúc còn là ảnh toàn khung, nay là trang (Mac đưa trang về ảnh gốc): tải lại.
                let originals = Set(content.cases.flatMap(\.originalFiles))
                let wanted = released.subtracting(originals)
                // Lô quét: ảnh toàn khung của Mac ở lại Mac, không tải về rồi lại bỏ.
                let skipped = isScan ? originals : []
                for file in content.files where (!localFiles.contains(file) && !skipped.contains(file)) || wanted.contains(file) {
                    // Lần trước tải dở (app bị đưa xuống nền): file đã nhận đủ thì không tải lại.
                    if FileManager.default.fileExists(atPath: incoming.appendingPathComponent(file).path) { continue }
                    let (status, data) = try await transport.send("GET", "/sync/file",
                                                                  query: ["batch": id.uuidString, "name": file], body: nil)
                    guard status == 200 else {
                        if status == 404 { throw FormSyncError.changedDuringSync }
                        try Self.fail(status, data)
                    }
                    try await store.receiveSyncFile(batchID: id, name: file, data: data)
                }
                let written = try await store.applySync(content, expectedRevision: localBatch?.revision,
                                                        sources: folded.map { store.syncPagesDir($0.id) },
                                                        withoutOriginals: isScan)
                localAfter = FormSyncBatchSummary(batch: written).hashes
                report.changedHere.insert(id)
                report.receivedForms += Self.differing(content.cases, from: owners.flatMap(\.cases))
                for other in folded {
                    // Lô gộp vào vừa đổi trong lúc gộp thì để nguyên: lần sau nó lại được gộp vào lô này, không mất gì.
                    guard (try? await store.deleteSyncedBatch(other.id, expectedRevision: other.revision)) != nil else { continue }
                    report.moved[other.id] = id
                    report.removedHere.insert(other.id)
                }
            }
            base[id] = .init(name: name, kind: content.kind, createdAt: content.createdAt, local: localAfter, remote: remoteAfter,
                             hidden: hidden)
        }
    }

    /// Hồ sơ của `removeOnMac` được xóa trên Mac: chỉ khi Mac còn một bản khác cùng seri mà máy này cũng giữ (bản được
    /// giữ). Hai máy cùng bấm giữ hai bản khác nhau thì máy về sau không xóa nốt bản cuối cùng trên Mac: bản ấy về lại.
    /// Seri so như nhóm trùng (`SerialDuplicates.serial(of:)`): bản có số gợi ý chờ xác nhận cũng là một bản của nhóm.
    static func honored(_ asked: Set<UUID>, remote: Batch?, local: Batch?) -> Set<UUID> {
        guard !asked.isEmpty, let remote, let local else { return [] }
        let kept = Set(local.cases.map(\.id))
        return asked.filter { id in
            guard let serial = remote.cases.first(where: { $0.id == id }).flatMap(SerialDuplicates.serial(of:)) else { return false }
            return remote.cases.contains {
                $0.id != id && !asked.contains($0.id) && SerialDuplicates.serial(of: $0) == serial && kept.contains($0.id)
            }
        }
    }

    /// Chen hồ sơ ẩn (máy này đã xóa, Mac giữ) vào bản gộp trước khi ghi lên Mac, mỗi hồ sơ ngay sau hồ sơ đứng trước nó
    /// trên Mac; đứng đầu lô thì vào đầu.
    static func restoring(_ hidden: Set<UUID>, into content: FormSyncContent, from remote: Batch?) -> FormSyncContent {
        guard let remote, !hidden.isEmpty else { return content }
        var result = content
        var present = Set(result.cases.map(\.id))
        var previous: UUID?
        for record in remote.cases {
            if hidden.contains(record.id), !present.contains(record.id) {
                let at = previous.flatMap { id in result.cases.firstIndex { $0.id == id } }.map { $0 + 1 } ?? 0
                result.cases.insert(record, at: at)
                present.insert(record.id)
            }
            if present.contains(record.id) { previous = record.id }
        }
        return result
    }

    /// Số đơn trong `cases` mới hay khác bản ở `old`.
    static func differing(_ cases: [CaseRecord], from old: [CaseRecord]) -> Int {
        let previous = Dictionary(old.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        return cases.filter { previous[$0.id] != $0 }.count
    }

    // MARK: Kết nối Google

    /// Kết nối Google của Mac đã ghép (`FormSyncGoogleClient`). Nil khi Mac chưa kết nối Google, hay là bản cũ chưa có
    /// đường này (cả hai trả 404).
    public static func googleClient(transport: FormSyncTransport) async throws -> FormSyncGoogleClient? {
        let (status, data) = try await transport.send("GET", "/sync/google", query: [:], body: nil)
        if status == 404 { return nil }
        let client: FormSyncGoogleClient = try decode(status, data)
        return FormSyncGoogleClient(validID: client.clientID, clientSecret: client.clientSecret)
    }

    // MARK: Cập nhật phần mềm

    /// Bản app iPhone mới nhất Mac đang giữ. Nil khi Mac chưa có bản nào, hay là bản cũ chưa có đường này (cả hai trả 404).
    public static func appUpdate(transport: FormSyncTransport) async throws -> FormSyncAppUpdate? {
        let (status, data) = try await transport.send("GET", "/sync/app-update", query: [:], body: nil)
        if status == 404 { return nil }
        return try decode(status, data)
    }

    /// Nhờ Mac cài bản `request.build` lên máy này. Mac nhận việc thì trả ngay (cài ở nền, app sẽ bị đóng khi cài); không
    /// cài được thì ném `FormSyncError.server` với câu Mac báo.
    public static func requestInstall(_ request: FormSyncInstallRequest, transport: FormSyncTransport) async throws {
        let body = try FormSync.encoder.encode(request)
        let (status, data) = try await transport.send("POST", "/sync/app-update", query: [:], body: body)
        if status == 404, (try? FormSync.decoder.decode(FormSyncReply.self, from: data)) == nil {
            throw FormSyncError.server("Bá Nin Quét trên Mac là bản cũ, chưa cài được cho iPhone. Cập nhật app Mac trước.")
        }
        let _: FormSyncReply = try decode(status, data)
    }

    // MARK: HTTP

    private func get<T: Decodable>(_ transport: FormSyncTransport, _ path: String, _ query: [String: String] = [:])
        async throws -> T {
        let (status, data) = try await transport.send("GET", path, query: query, body: nil)
        return try Self.decode(status, data)
    }

    /// File trang Mac đã nhận cho lô `id` mà chưa ghi vào lô (`FormSyncIncoming`). Mac bản cũ không biết yêu cầu này (404)
    /// hay trả lời không đọc được: coi như chưa nhận gì, gửi đủ như trước.
    static func received(batch id: UUID, transport: FormSyncTransport) async throws -> [String: Int] {
        let (status, data) = try await transport.send("GET", "/sync/incoming", query: ["batch": id.uuidString], body: nil)
        if status == 403 { throw FormSyncError.forbidden }
        guard status == 200, let reply = try? FormSync.decoder.decode(FormSyncIncoming.self, from: data) else { return [:] }
        return reply.files
    }

    static func decode<T: Decodable>(_ status: Int, _ data: Data) throws -> T {
        guard (200..<300).contains(status) else { try fail(status, data) }
        do { return try FormSync.decoder.decode(T.self, from: data) } catch { throw FormSyncError.versionMismatch }
    }

    static func fail(_ status: Int, _ data: Data) throws -> Never {
        switch status {
        case 403: throw FormSyncError.forbidden
        case 409: throw FormSyncError.changedDuringSync
        case 422: throw FormSyncError.versionMismatch
        case 0: throw FormSyncError.unreachable
        default:
            let message = (try? FormSync.decoder.decode(FormSyncReply.self, from: data))?.message
                ?? String(data: data, encoding: .utf8).flatMap { $0.isEmpty ? nil : $0 }
            if let missing = (try? FormSync.decoder.decode(FormSyncReply.self, from: data))?.missing?.first {
                throw FormSyncError.missingFile(missing)
            }
            throw FormSyncError.server(message ?? "Mac báo lỗi \(status) khi đồng bộ.")
        }
    }
}

extension BatchStore {
    /// Thư mục trang của một lô, để gộp lô cùng tên lấy file từ lô cũ.
    public nonisolated func syncPagesDir(_ id: UUID) -> URL {
        root.appendingPathComponent(id.uuidString, isDirectory: true).appendingPathComponent("pages", isDirectory: true)
    }
}

// MARK: - Tìm Mac

/// Nối tới Mac đã ghép: thử các địa chỉ đã biết, không được thì tìm qua Bonjour theo mã máy.
public enum FormSyncConnector {
    /// Trả đường gửi tới Mac đã trả lời đúng mã máy; `host` là địa chỉ dùng được, nên lưu lại đứng đầu cho lần sau.
    public static func connect(to peer: FormSyncPeer, deviceName: String, probeTimeout: TimeInterval = 3)
        async throws -> FormSyncHTTPTransport {
        var tried = Set<String>()
        var failure: FormSyncError = .unreachable
        for host in peer.hosts where tried.insert(host).inserted {
            switch await probe(host: host, port: peer.port, peer: peer, deviceName: deviceName, timeout: probeTimeout) {
            case .success(let transport): return transport
            case .failure(let error): if error != .unreachable { failure = error }
            }
        }
        if let found = await FormSyncLocator.find(device: peer.device), tried.insert("\(found.host):\(found.port)").inserted {
            switch await probe(host: found.host, port: found.port, peer: peer, deviceName: deviceName, timeout: probeTimeout) {
            case .success(let transport): return transport
            case .failure(let error): failure = error
            }
        }
        throw failure
    }

    private static func probe(host: String, port: UInt16, peer: FormSyncPeer, deviceName: String, timeout: TimeInterval)
        async -> Result<FormSyncHTTPTransport, FormSyncError> {
        let quick = FormSyncHTTPTransport(host: host, port: port, token: peer.token, deviceName: deviceName, timeout: timeout)
        do {
            let (status, data) = try await quick.send("GET", "/sync/hello", query: [:], body: nil)
            let hello: FormSyncHello = try FormSyncClient.decode(status, data)
            guard hello.device == peer.device else { return .failure(.otherMac(hello.name)) }
            return .success(FormSyncHTTPTransport(host: host, port: port, token: peer.token, deviceName: deviceName))
        } catch let error as FormSyncError {
            return .failure(error)
        } catch {
            return .failure(.unreachable)
        }
    }
}

/// Tìm Mac qua Bonjour (`FormSync.serviceType`, bản ghi TXT `d` = mã máy) rồi lấy địa chỉ IPv4 của nó.
public enum FormSyncLocator {
    public static func find(device: UUID, timeout: TimeInterval = 4) async -> (host: String, port: UInt16)? {
        await withCheckedContinuation { continuation in
            Lookup(device: device, timeout: timeout) { continuation.resume(returning: $0) }.start()
        }
    }

    /// Mọi trạng thái chỉ đụng trên `queue`; `finish` gọi đúng một lần.
    private final class Lookup: @unchecked Sendable {
        let device: UUID
        let timeout: TimeInterval
        let queue = DispatchQueue(label: "smartdoc.formsync.lookup")
        var done: (((host: String, port: UInt16)?) -> Void)?
        var browser: NWBrowser?
        var connections: [NWConnection] = []

        init(device: UUID, timeout: TimeInterval, done: @escaping ((host: String, port: UInt16)?) -> Void) {
            self.device = device
            self.timeout = timeout
            self.done = done
        }

        func start() {
            queue.async {
                let browser = NWBrowser(for: .bonjourWithTXTRecord(type: FormSync.serviceType, domain: nil), using: .tcp)
                self.browser = browser
                browser.browseResultsChangedHandler = { [self] results, _ in
                    for result in results {
                        guard case .bonjour(let txt) = result.metadata, txt["d"] == device.uuidString else { continue }
                        resolve(result.endpoint)
                    }
                }
                browser.stateUpdateHandler = { [self] state in
                    if case .failed = state { finish(nil) }
                }
                browser.start(queue: self.queue)
                self.queue.asyncAfter(deadline: .now() + self.timeout) { [self] in finish(nil) }
            }
        }

        private func resolve(_ endpoint: NWEndpoint) {
            let parameters = NWParameters.tcp
            if let ip = parameters.defaultProtocolStack.internetProtocol as? NWProtocolIP.Options { ip.version = .v4 }
            let connection = NWConnection(to: endpoint, using: parameters)
            connections.append(connection)
            connection.stateUpdateHandler = { [self, weak connection] state in
                guard case .ready = state, let connection,
                      case .hostPort(let host, let port)? = connection.currentPath?.remoteEndpoint else { return }
                var address = "\(host)"
                if let scope = address.firstIndex(of: "%") { address = String(address[..<scope]) }
                finish((address, port.rawValue))
            }
            connection.start(queue: queue)
        }

        private func finish(_ result: (host: String, port: UInt16)?) {
            guard let done else { return }
            self.done = nil
            browser?.cancel()
            browser = nil
            connections.forEach { $0.cancel() }
            connections = []
            done(result)
        }
    }
}
