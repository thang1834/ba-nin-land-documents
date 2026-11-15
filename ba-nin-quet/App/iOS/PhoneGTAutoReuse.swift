import Combine
import Foundation
import SmartDocCore

/// Tự dùng lại GT trên iPhone (`GTAutoReuse` của lõi): hồ sơ quét hôm nay chỉ có GCN, chủ GCN là người vừa chụp căn cước
/// ở hồ sơ trước (hay sau) trong vòng mười phút, thì chép GT của hồ sơ ấy sang, như bấm Dùng GT của hồ sơ khác.
///
/// Chỉ chạy khi camera đã đóng và không còn hồ sơ đang đọc seri: lúc chụp, hồ sơ chưa có GT có thể là người làm sắp chụp
/// thẻ. Tên người do `PhoneHolderNames` đọc ở nền; chưa đọc xong tên GCN của hồ sơ, hay tên GT của một hồ sơ gần đó, thì
/// chờ. GT chép tự động mang dấu `gtAutoCopied`: chụp thẻ thật vào hồ sơ ấy thì thẻ thật thay chỗ. Mỗi hồ sơ chỉ được tự
/// chép một lần: người dùng bỏ GT ấy đi thì app không chép lại (`done`, nhớ qua các lần mở app).
@MainActor
final class PhoneGTAutoReuse {
    static let shared = PhoneGTAutoReuse()

    private weak var model: PhoneModel?
    private weak var names: PhoneHolderNames?
    private var subscription: AnyCancellable?
    private var running = false
    private var again = false
    private var done: Set<UUID>
    private static let doneKey = "GTAutoReuse.done"

    private init() {
        done = Set((UserDefaults.standard.stringArray(forKey: Self.doneKey) ?? []).compactMap(UUID.init(uuidString:)))
    }

    /// Theo dõi kho lô, camera và tên vừa đọc. Gọi nhiều lần cũng chỉ theo một lần.
    func follow(_ model: PhoneModel, names: PhoneHolderNames) {
        guard subscription == nil else { return }
        self.model = model
        self.names = names
        subscription = model.$batches.map { _ in () }
            .merge(with: model.$desk.map { _ in () }, model.$readingCases.map { _ in () }, names.$revision.map { _ in () })
            .debounce(for: .seconds(1), scheduler: DispatchQueue.main)
            .sink { [weak self] in MainActor.assumeIsolated { self?.request() } }
    }

    private func request() {
        guard !running else {
            again = true
            return
        }
        running = true
        Task {
            repeat {
                again = false
                await run()
            } while again
            running = false
        }
    }

    private func run() async {
        guard let model, let names, model.loaded, model.desk == nil, model.readingCases.isEmpty else { return }
        let calendar = Calendar(identifier: .gregorian)
        let today = calendar.startOfDay(for: Date())
        let lots = model.scanLots.filter { lot in
            Naming.batchDate(from: lot.name, calendar: calendar).map { calendar.isDate($0, inSameDayAs: today) } ?? false
        }
        forget(keeping: lots)
        var cases: [GTAutoReuse.Case] = []
        var home: [UUID: Batch] = [:]
        for lot in lots {
            for record in lot.cases where !record.isForm {
                home[record.id] = lot
                cases.append(GTAutoReuse.Case(id: record.id, createdAt: record.createdAt, hasGT: !record.gtPages.isEmpty,
                                              gcnNames: names.readNames(of: record, kind: .gcn) ?? [],
                                              gtNames: names.readNames(of: record, kind: .gt) ?? []))
            }
        }
        for lot in lots {
            for record in lot.cases where !record.isForm && !record.gcnPages.isEmpty && record.gtPages.isEmpty
                && record.gtCopiedFrom == nil && !done.contains(record.id) {
                // Tên GCN chưa đọc tới thì chờ lượt sau.
                guard names.readNames(of: record, kind: .gcn) != nil,
                      let target = cases.first(where: { $0.id == record.id }),
                      !GTAutoReuse.waitsForNames(target, among: cases),
                      let sourceID = GTAutoReuse.source(for: target, among: cases),
                      let sourceLot = home[sourceID],
                      let source = sourceLot.cases.first(where: { $0.id == sourceID }) else { continue }
                // Người dùng vừa mở camera hay đổi hồ sơ trong lúc xét: để lượt sau xét lại trên bản mới.
                guard model.desk == nil else { return }
                do {
                    let updated = try await model.store.copyGT(fromBatch: sourceLot.id, fromCase: sourceID,
                                                               toBatch: lot.id, toCase: record.id,
                                                               expectedPages: source.gtPages, automatic: true)
                    model.replace(updated)
                    done.insert(record.id)
                    save()
                } catch {
                    // Hồ sơ vừa có GT, nguồn vừa đổi hay bị xóa: kho đổi sẽ gọi lượt mới, xét lại từ đầu.
                    return
                }
                // Lô vừa đổi: lượt sau xét tiếp trên bản mới của kho.
                again = true
                return
            }
        }
    }

    /// Chỉ nhớ hồ sơ còn trong các lô hôm nay; lô ngày trước iPhone không giữ.
    private func forget(keeping lots: [Batch]) {
        let present = Set(lots.flatMap { $0.cases.map(\.id) })
        let kept = done.intersection(present)
        guard kept.count != done.count else { return }
        done = kept
        save()
    }

    private func save() {
        UserDefaults.standard.set(done.map(\.uuidString), forKey: Self.doneKey)
    }
}
