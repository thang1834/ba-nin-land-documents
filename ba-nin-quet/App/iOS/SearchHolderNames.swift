import Combine
import Foundation
import SmartDocCore
import UIKit

/// Tên người trên giấy tờ, chỉ để tìm hồ sơ theo tên (khu Quét, cửa sổ chọn GT dùng lại). Cách làm như bản Mac
/// (`HolderNameCatalog`): đọc dần ở nền, mỗi lần một giấy tờ (GT trước, rồi trang đầu GCN; lô mới trước), lưu trong
/// `Names.json` riêng cạnh kho lô (`HolderNameIndex`), khóa theo nội dung trang, nên giấy tờ cũ chỉ đọc một lần còn trang
/// chụp lại hay xoay thì tự đọc lại. Không ghi tên vào manifest lô, không ghi log.
///
/// Chỉ đọc khi app đang mở và rảnh: camera đóng, không đọc seri, không nhập hay xuất, để không chen việc của bản vừa chụp.
@MainActor
final class PhoneHolderNames: ObservableObject {
    static let shared = PhoneHolderNames()

    /// Đổi khi có tên mới, để kết quả tìm đang hiện tự thêm hồ sơ vừa đọc xong.
    @Published private(set) var revision = 0
    /// Số giấy tờ còn chờ đọc tên.
    @Published private(set) var pending = 0

    private struct Job {
        let key: String
        let batchID: UUID
        let pages: [PageRecord]
    }

    private let index: HolderNameIndex
    /// Một hàng, mức ưu tiên thấp: đọc tên không được chen trước đọc số seri hay lưu trang.
    private let queue = DispatchQueue(label: "SmartDocPhone.holder-names", qos: .utility)
    private weak var model: PhoneModel?
    private var subscription: AnyCancellable?
    private var jobs: [Job] = []
    private var running = false
    /// Giấy tờ không đọc được trong lần chạy này (file mất, bộ đọc chữ lỗi): đọc lại khi mở app lần sau.
    private var failed: Set<String> = []
    private var cache: [String: [PersonNameKey]] = [:]
    private var refreshScheduled = false
    private var pendingShownAt = Date.distantPast
    private var savedAt = Date.distantPast
    /// Bảng tìm dựng từ đúng mảng lô và lượt tên này. So mảng lô gần như không tốn gì khi nó chưa đổi (cùng bộ nhớ).
    private var built: (batches: [Batch], revision: Int, lots: [CaseSearchLot])?

    private init() {
        index = HolderNameIndex(url: PhoneModel.supportRoot.appendingPathComponent("Names.json"))
    }

    /// Theo dõi kho lô: có hồ sơ mới hay trang đổi là xếp hàng đọc phần chưa có tên. Gọi nhiều lần cũng chỉ theo một lần.
    func follow(_ model: PhoneModel) {
        guard subscription == nil else { return }
        self.model = model
        PhoneGTAutoReuse.shared.follow(model, names: self)
        subscription = model.$batches
            .debounce(for: .milliseconds(400), scheduler: DispatchQueue.main)
            .sink { [weak self] batches in
                MainActor.assumeIsolated { self?.plan(batches) }
            }
    }

    // MARK: Tra

    /// Tên đã đọc theo khóa của `HolderNameIndex`; mảng rỗng khi chưa đọc hay không có tên.
    private func persons(key: String) -> [PersonNameKey] {
        if let cached = cache[key] { return cached }
        let found = (index.names(for: key) ?? []).map(PersonNameKey.init)
        cache[key] = found
        return found
    }

    /// Tên của một hồ sơ: tên trên GT trước, rồi tên chủ sử dụng trên GCN. Hồ sơ đơn: họ tên đã gõ trên đơn trước, rồi
    /// tên trên GT; ô GCN của nó là tờ đơn, không có "chủ sử dụng" nào để đọc.
    func persons(for record: CaseRecord) -> [PersonNameKey] {
        let typed = record.form.map { LandForm.tidy($0.form.fullName) }.flatMap { $0.isEmpty ? nil : [PersonNameKey($0)] } ?? []
        return PersonNameKey.merged([typed] + Self.readKinds(of: record).map { kind in
            persons(key: HolderNameIndex.key(pages: record.pages(kind), kind: kind))
        })
    }

    /// Tên đọc được trên một loại giấy của hồ sơ, như in trên giấy; nil khi chưa đọc tới. Không có trang, hay đọc lỗi
    /// trong lần chạy này, là mảng rỗng: không có gì để chờ.
    func readNames(of record: CaseRecord, kind: DocumentKind) -> [String]? {
        guard !record.pages(kind).isEmpty else { return [] }
        let key = HolderNameIndex.key(pages: record.pages(kind), kind: kind)
        if failed.contains(key) { return [] }
        return index.names(for: key)
    }

    /// Loại giấy của hồ sơ có trang để đọc tên người. Tờ đơn (ô GCN của hồ sơ đơn) không đọc: tên đã có trong ô đã gõ.
    static func readKinds(of record: CaseRecord) -> [DocumentKind] {
        [DocumentKind.gt, .gcn].filter { !record.pages($0).isEmpty && !(record.isForm && $0 == .gcn) }
    }

    /// Mọi lô với tên đã chuẩn hóa sẵn, theo thứ tự của `batches`. Chỉ dựng lại khi lô hay tên đã đọc đổi.
    func searchLots(_ batches: [Batch]) -> [CaseSearchLot] {
        if let built, built.revision == revision, built.batches == batches { return built.lots }
        let lots = batches.map { batch in
            CaseSearchLot(batchID: batch.id, name: batch.name, isFormLot: batch.isLandForm, entries: batch.cases.map { record in
                CaseSearchEntry(record: record, keys: CaseSearchEntry.keys(of: record), persons: persons(for: record))
            })
        }
        built = (batches, revision, lots)
        return lots
    }

    // MARK: Đọc

    private func plan(_ batches: [Batch]) {
        var list: [Job] = []
        var seen: Set<String> = []
        for batch in batches.sorted(by: { $0.createdAt > $1.createdAt }) {
            for record in batch.cases.reversed() {
                for kind in Self.readKinds(of: record) {
                    let key = HolderNameIndex.key(pages: record.pages(kind), kind: kind)
                    guard index.names(for: key) == nil, !failed.contains(key), seen.insert(key).inserted else { continue }
                    list.append(Job(key: key, batchID: batch.id,
                                    pages: Array(record.pages(kind).prefix(HolderNameReader.pageLimit(for: kind)))))
                }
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
            await waitUntilIdle()
            guard !jobs.isEmpty else { break }
            await perform(jobs.removeFirst())
            showPending()
        }
        running = false
        showPending(force: true)
        save(force: true)
    }

    /// App đang mở và không làm việc gì nặng hơn.
    private var idle: Bool {
        guard let model, UIApplication.shared.applicationState == .active else { return false }
        return model.desk == nil && model.readingCases.isEmpty && model.importing == 0 && model.exporting == nil
    }

    private func waitUntilIdle() async {
        while !idle {
            try? await Task.sleep(for: .seconds(2))
        }
    }

    private func perform(_ job: Job) async {
        guard index.names(for: job.key) == nil, let model else { return }
        var refs: [NamePage] = []
        for page in job.pages { refs.append(NamePage(url: await model.pageURL(batchID: job.batchID, page: page), rotation: page.rotation)) }
        let read = refs
        let names = await withCheckedContinuation { continuation in
            queue.async { continuation.resume(returning: HolderNameReader.read(pages: read)) }
        }
        guard let names else {
            // Rời app giữa chừng thì iOS không cho đọc chữ nữa: đọc lại khi quay lại, đừng coi là giấy tờ hỏng.
            if UIApplication.shared.applicationState == .active { failed.insert(job.key) } else { jobs.insert(job, at: 0) }
            return
        }
        if index.names(for: job.key) != names {
            index.set(names, for: job.key)
            cache[job.key] = nil
            save()
        }
        if !names.isEmpty { refresh() }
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

    /// Mỗi giây tối đa một lần, để dòng "đang đọc" không làm vẽ lại kết quả tìm sau từng giấy tờ.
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
