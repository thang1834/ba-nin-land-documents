import Combine
import Foundation
import SmartDocCore

/// Tên người trên giấy tờ, để tìm hồ sơ theo tên. Đọc dần ở nền, mỗi lần một giấy tờ: hồ sơ đang làm (lô mới trước),
/// lô đã mở, rồi thư viện đã nhập. Tên lưu trong `Names.json` cạnh dữ liệu của app (`HolderNameIndex`), khóa theo nội
/// dung, nên hồ sơ cũ chỉ đọc một lần, còn giấy tờ chụp lại, xoay hay nhập bản khác thì tự đọc lại.
@MainActor
final class HolderNameCatalog: ObservableObject {
    /// Đổi khi có tên mới, để kết quả tìm đang hiện tự thêm hồ sơ vừa đọc xong.
    @Published private(set) var revision = 0
    /// Số giấy tờ còn chờ đọc tên.
    @Published private(set) var pending = 0

    private enum Job {
        case pages(key: String, batchID: UUID, pages: [PageRecord])
        case imported(key: String, lotID: UUID, file: String, kind: DocumentKind?)
        case opened(URL, kind: DocumentKind?)
    }

    /// File trong lô đã mở không có mã nội dung sẵn như thư viện: băm khi đọc, đổi cỡ hay giờ sửa thì băm lại.
    private struct Stamp: Equatable, Sendable {
        let size: Int?
        let modified: Date?

        init(_ url: URL) {
            let values = try? url.resourceValues(forKeys: [.fileSizeKey, .contentModificationDateKey])
            size = values?.fileSize
            modified = values?.contentModificationDate
        }
    }

    let index: HolderNameIndex
    private let store: BatchStore
    private let library: ImportLibrary
    /// Một hàng, mức ưu tiên thấp: đọc tên không được chen trước đọc số seri của bản vừa quét.
    private let queue = DispatchQueue(label: "SmartDocScanner.holder-names", qos: .utility)
    private var jobs: [Job] = []
    private var running = false
    /// Giấy tờ không đọc được trong lần chạy này (bộ đọc chữ hỏng, file mất): đọc lại khi mở app lần sau.
    private var failed: Set<String> = []
    private var openedFiles: [URL: (stamp: Stamp, sha256: String)] = [:]
    private var cache: [String: [PersonNameKey]] = [:]
    private var refreshScheduled = false
    private var pendingShownAt = Date.distantPast
    private var savedAt = Date.distantPast
    private var subscription: AnyCancellable?

    init(index: HolderNameIndex, store: BatchStore, library: ImportLibrary) {
        self.index = index
        self.store = store
        self.library = library
    }

    /// Theo dõi dữ liệu của app: có hồ sơ, lô hay file mới là xếp hàng đọc phần chưa có tên.
    func follow(_ model: AppModel) {
        subscription = Publishers.CombineLatest3(model.$batches, model.$lots, model.$importedLots)
            .debounce(for: .milliseconds(400), scheduler: DispatchQueue.main)
            .sink { [weak self] batches, lots, imported in
                MainActor.assumeIsolated { self?.plan(batches: batches, lots: lots, imported: imported) }
            }
    }

    // MARK: Tra

    /// Tên đã đọc theo khóa của `HolderNameIndex`; mảng rỗng khi chưa đọc hay không có tên.
    func persons(key: String) -> [PersonNameKey] {
        if let cached = cache[key] { return cached }
        let found = (index.names(for: key) ?? []).map(PersonNameKey.init)
        cache[key] = found
        return found
    }

    /// Tên của một hồ sơ đang làm: tên trên GT trước, rồi tên chủ sử dụng trên GCN. Hồ sơ đơn: họ tên đã gõ trên đơn
    /// trước, rồi tên trên GT; ô GCN của nó là tờ đơn, không có "chủ sử dụng" nào để đọc.
    func persons(for record: CaseRecord) -> [PersonNameKey] {
        let typed = record.formHolderName.map { [PersonNameKey($0)] } ?? []
        return PersonNameKey.merged([typed] + Self.readKinds(of: record).map { kind in
            persons(key: HolderNameIndex.key(pages: record.pages(kind), kind: kind))
        })
    }

    /// Loại giấy của hồ sơ có trang để đọc tên người. Tờ đơn (ô GCN của hồ sơ đơn) không đọc: tên đã có trong thông tin gõ.
    static func readKinds(of record: CaseRecord) -> [DocumentKind] {
        [DocumentKind.gt, .gcn].filter { !record.pages($0).isEmpty && !(record.isForm && $0 == .gcn) }
    }

    func persons(openedFile url: URL) -> [PersonNameKey] {
        openedFiles[url].map { persons(key: HolderNameIndex.key(sha256: $0.sha256)) } ?? []
    }

    // MARK: Đọc

    static func files(of lot: OpenedLot) -> [URL] {
        (lot.report.cases.flatMap(\.fileNames) + lot.report.otherFiles).map { lot.folder.appendingPathComponent($0) }
    }

    private func plan(batches: [Batch], lots: [OpenedLot], imported: [ImportedLot]) {
        var list: [Job] = []
        var seen: Set<String> = []
        func wanted(_ key: String) -> Bool {
            index.names(for: key) == nil && !failed.contains(key) && seen.insert(key).inserted
        }
        for batch in batches.sorted(by: { $0.createdAt > $1.createdAt }) {
            for record in batch.cases.reversed() {
                for kind in Self.readKinds(of: record) {
                    let key = HolderNameIndex.key(pages: record.pages(kind), kind: kind)
                    guard wanted(key) else { continue }
                    list.append(.pages(key: key, batchID: batch.id, pages: Array(record.pages(kind).prefix(HolderNameReader.pageLimit(for: kind)))))
                }
            }
        }
        for lot in lots {
            for url in Self.files(of: lot) {
                if let known = openedFiles[url], known.stamp == Stamp(url),
                   index.names(for: HolderNameIndex.key(sha256: known.sha256)) != nil { continue }
                guard !failed.contains(url.path), seen.insert(url.path).inserted else { continue }
                list.append(.opened(url, kind: Naming.parse(fileName: url.lastPathComponent)?.kind))
            }
        }
        for lot in imported.sorted(by: { $0.createdAt > $1.createdAt }) {
            for file in lot.files {
                let key = HolderNameIndex.key(sha256: file.sha256)
                guard wanted(key) else { continue }
                list.append(.imported(key: key, lotID: lot.id, file: file.name, kind: Naming.parse(fileName: file.name)?.kind))
            }
        }
        jobs = list
        showPending(force: true)
        guard !running, !jobs.isEmpty else { return }
        running = true
        Task { await run() }
    }

    private func run() async {
        while !jobs.isEmpty {
            await perform(jobs.removeFirst())
            showPending()
        }
        running = false
        showPending(force: true)
        save(force: true)
    }

    private func work<T: Sendable>(_ body: @escaping @Sendable () -> T) async -> T {
        await withCheckedContinuation { continuation in
            queue.async { continuation.resume(returning: body()) }
        }
    }

    private func perform(_ job: Job) async {
        switch job {
        case .pages(let key, let batchID, let pages):
            guard index.names(for: key) == nil else { return }
            var refs: [NamePage] = []
            for page in pages { refs.append(NamePage(url: await store.pageURL(batchID: batchID, page: page), rotation: page.rotation)) }
            let read = refs
            note(await work { HolderNameReader.read(pages: read) }, for: key)
        case .imported(let key, let lotID, let file, let kind):
            guard index.names(for: key) == nil else { return }
            let url = await library.filesFolder(lotID: lotID).appendingPathComponent(file)
            note(await work { HolderNameReader.read(pdf: url, limit: HolderNameReader.pageLimit(for: kind)) }, for: key)
        case .opened(let url, let kind):
            let index = index
            let found = await work { () -> (stamp: Stamp, sha256: String, names: [String]?)? in
                let stamp = Stamp(url)
                guard let sha256 = try? AppUpdater.sha256(of: url) else { return nil }
                let names = index.names(for: HolderNameIndex.key(sha256: sha256))
                    ?? HolderNameReader.read(pdf: url, limit: HolderNameReader.pageLimit(for: kind))
                return (stamp, sha256, names)
            }
            guard let found else {
                failed.insert(url.path)
                return
            }
            openedFiles[url] = (found.stamp, found.sha256)
            note(found.names, for: HolderNameIndex.key(sha256: found.sha256), linked: true)
        }
    }

    /// `linked`: file vừa được nối với tên đã có, kết quả tìm cũng phải cập nhật.
    private func note(_ names: [String]?, for key: String, linked: Bool = false) {
        guard let names else {
            failed.insert(key)
            return
        }
        if index.names(for: key) != names {
            index.set(names, for: key)
            cache[key] = nil
            save()
        }
        if !names.isEmpty || linked { refresh() }
    }

    /// Gộp các tên đọc xong gần nhau thành một lần vẽ lại kết quả tìm.
    private func refresh() {
        guard !refreshScheduled else { return }
        refreshScheduled = true
        Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(300))
            guard let self else { return }
            refreshScheduled = false
            revision += 1
        }
    }

    /// Mỗi giây tối đa một lần, để dòng "đang đọc" không làm vẽ lại cả kết quả tìm sau từng giấy tờ.
    private func showPending(force: Bool = false) {
        guard pending != jobs.count, force || jobs.isEmpty || Date().timeIntervalSince(pendingShownAt) >= 1 else { return }
        pendingShownAt = Date()
        pending = jobs.count
    }

    private func save(force: Bool = false) {
        guard force || Date().timeIntervalSince(savedAt) >= 5 else { return }
        savedAt = Date()
        let index = index
        queue.async { index.save() }
    }
}
