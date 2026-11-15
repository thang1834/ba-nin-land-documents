import Combine
import Foundation
import SmartDocCore

/// Tra thửa của đơn trên bản đồ của khu Bản đồ (`MapLibrary`, `MapParcelLookup` của lõi): tờ + thửa của đơn ra diện tích,
/// mã loại đất ghi trên nhãn thửa.
///
/// Đơn mở ra mà khu Bản đồ chưa mở lần nào trong lần chạy app này thì đọc chỉ mục bản đồ (bộ nhớ đệm trên đĩa; tờ mới hay tờ
/// đổi đọc ở nền như khi mở khu Bản đồ). Chưa có bản đồ hay chỉ mục chưa đọc xong thì không trả gì; chỉ mục đổi thì
/// `revision` tăng để đơn đang mở tra lại. Tra chạy ở luồng nền, kết quả nhớ tới khi chỉ mục đổi.
@MainActor
final class FormMapLookup: ObservableObject {
    static let shared = FormMapLookup()

    /// Một thửa cần tra: xã của đơn (tên địa bàn), tờ, thửa.
    struct Query: Hashable, Sendable {
        var locality: String
        var sheet: Int
        var number: Int

        /// Nil khi đơn chưa có địa bàn hay tờ / thửa chưa phải số.
        init?(locality: String?, sheet: String, number: String) {
            guard let locality, !LandForm.tidy(locality).isEmpty, let sheet = MapParcelLookup.number(sheet),
                  let number = MapParcelLookup.number(number) else { return nil }
            self.locality = LandForm.tidy(locality)
            self.sheet = sheet
            self.number = number
        }
    }

    /// Tăng mỗi lần chỉ mục hay danh mục bản đồ đổi.
    @Published private(set) var revision = 0

    private var found: [Query: MapParcelFacts] = [:]
    private var absent: Set<Query> = []
    private var watch: AnyCancellable?
    private var bumpPending = false

    private init() {}

    /// Đọc chỉ mục bản đồ nếu chưa đọc, và theo dõi khi nó đổi.
    func prepare() {
        let map = MapLibrary.shared
        if watch == nil {
            // `@Published` báo trước khi giá trị mới được gán: tra lại ở nhịp sau, khi chỉ mục và danh mục đã là bản mới.
            watch = Publishers.Merge(map.$indexRevision.dropFirst().map { _ in () }, map.$files.dropFirst().map { _ in () })
                .sink { [weak self] in self?.scheduleBump() }
        }
        if !map.isStarted { map.start() }
    }

    private func scheduleBump() {
        guard !bumpPending else { return }
        bumpPending = true
        Task { @MainActor in
            self.bumpPending = false
            self.found = [:]
            self.absent = []
            self.revision += 1
        }
    }

    /// Tra các thửa; nil khi chưa có chỉ mục (chưa biết gì, đơn để yên). Thửa không có trên bản đồ hay không chắc thì không
    /// có trong kết quả.
    func facts(_ queries: [Query]) async -> [Query: MapParcelFacts]? {
        prepare()
        let map = MapLibrary.shared
        guard let index = map.index, !index.files.isEmpty else { return nil }
        let merged = map.merged
        let started = revision
        let missing = Set(queries).subtracting(absent).subtracting(found.keys)
        if !missing.isEmpty {
            let looked = await Task.detached(priority: .userInitiated) { () -> [Query: MapParcelFacts] in
                var scopes: [String: MapParcelLookup.Scope] = [:]
                var noScope: Set<String> = []
                var result: [Query: MapParcelFacts] = [:]
                for query in missing {
                    if noScope.contains(query.locality) { continue }
                    let scope: MapParcelLookup.Scope
                    if let known = scopes[query.locality] {
                        scope = known
                    } else if let made = MapParcelLookup.scope(locality: query.locality, files: index.files, merged: merged) {
                        scopes[query.locality] = made
                        scope = made
                    } else {
                        noScope.insert(query.locality)
                        continue
                    }
                    if let facts = MapParcelLookup.facts(in: index, scope: scope, sheet: query.sheet, number: query.number) {
                        result[query] = facts
                    }
                }
                return result
            }.value
            // Chỉ mục đổi trong lúc tra: kết quả là của bản cũ, lần tra theo `revision` mới sẽ làm lại.
            guard started == revision else { return nil }
            for query in missing {
                if let facts = looked[query] { found[query] = facts } else { absent.insert(query) }
            }
        }
        var result: [Query: MapParcelFacts] = [:]
        for query in queries { if let facts = found[query] { result[query] = facts } }
        return result
    }
}
