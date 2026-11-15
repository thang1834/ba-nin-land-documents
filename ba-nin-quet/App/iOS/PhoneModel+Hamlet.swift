import Foundation
import SmartDocCore

/// Thôn đã đọc trên GCN của từng hồ sơ quét, lưu cạnh kho trên máy này (không đi theo đồng bộ).
struct HamletBook: Codable, Equatable {
    struct Note: Codable, Equatable {
        /// `gcnVersion` của hồ sơ lúc đọc: trang GCN đổi (thêm, xóa, chụp lại) thì đọc lại.
        var gcnVersion: Int
        /// Thôn đúng như trong Cài đặt › Địa bàn; nil khi không chắc.
        var hamlet: String?
    }

    /// Mã hồ sơ → thôn đã đọc.
    var notes: [String: Note] = [:]
    /// Thôn đọc được gần nhất và tên lô của ngày đọc nó (`15.11.26`), để nút chụp vào đúng lô thôn ấy trong ngày.
    var current: String?
    var currentDay: String?

    @MainActor static var url: URL { PhoneModel.supportRoot.appendingPathComponent("LotHamlets.json") }

    @MainActor static func load() -> HamletBook {
        guard let data = try? Data(contentsOf: url), let book = try? JSONDecoder().decode(HamletBook.self, from: data) else {
            return HamletBook()
        }
        return book
    }

    @MainActor func save() {
        guard let data = try? JSONEncoder().encode(self) else { return }
        try? data.write(to: Self.url, options: .atomic)
    }
}

/// Lô quét theo thôn: mỗi hồ sơ chụp hay nhập vào lô hôm nay được đọc thôn trên GCN (`HamletReader`, Vision trên máy), rồi
/// nằm trong lô `dd.MM.yy_<Thôn>` của hôm nay (`Naming.batchName(for:hamlet:)`), để tải Drive vào đúng thư mục thôn mà khỏi
/// hỏi. Người dùng muốn từ 14/11/2026.
///
/// - Đọc: hồ sơ có trang GCN trong lô tự đặt tên của hôm nay (`dd.MM.yy`, `dd.MM.yy_<Thôn>`), chưa lên Mac, không phải hồ sơ
///   camera đang chụp dở (trang 2 có địa chỉ thửa thường chụp sau bìa). Đọc lại khi trang GCN đổi.
/// - Xếp (chỉ khi camera đã đóng, không có lượt đồng bộ đang chạy): lô của ngày mà mọi hồ sơ GCN cùng một thôn thì đổi tên
///   thành lô thôn ấy (khi chưa có lô tên đó); hồ sơ mang thôn khác lô của nó thì sang lô thôn của nó (tạo khi chưa có).
///   Hồ sơ đã lên Mac thì để nguyên: Mac là kho chính, xóa hồ sơ quét trên iPhone không xóa trên Mac, chuyển là nhân đôi.
/// - Không chắc thôn (thôn cũ chưa có trong bảng, hai thôn, không đọc được) thì hồ sơ ở nguyên lô; lô của ngày còn hồ sơ
///   như thế thì không đổi tên, Drive vẫn hỏi thôn như trước.
/// - Lô ngày khác, lô đặt tên tay, lô đánh số (`-2`), lô thôn lạ và lô Đơn không bao giờ bị đụng.
/// - Nút chụp, Nhập ảnh / tệp (`todayLot`) vào lô của thôn vừa đọc gần nhất trong ngày.
///
/// `hamletReadsPending` báo đồng bộ chờ khi còn hồ sơ chưa đọc thôn hay chưa sang lô thôn; kẹt quá `hamletPatience` (tính
/// từ lúc camera đóng) thì thôi chờ những hồ sơ ấy.
extension PhoneModel {
    static let hamletPatience: TimeInterval = 180

    /// Thôn của Cài đặt › Địa bàn (mọi địa bàn), mỗi thôn một lần.
    var hamletChoices: [String] {
        var seen = Set<String>()
        return FormMemory.shared.localities.flatMap(\.hamlets).filter {
            let key = Self.hamletKey($0)
            return !key.isEmpty && seen.insert(key).inserted
        }
    }

    nonisolated static func hamletKey(_ text: String) -> String { Naming.hamletTag(text).lowercased() }

    /// Thôn vừa đọc gần nhất trong ngày `date`.
    func currentHamlet(on date: Date) -> String? {
        guard hamletBook.currentDay == Naming.batchName(for: date) else { return nil }
        return hamletBook.current
    }

    /// Lô có kèm thôn trong tên không, và thôn ấy trong danh sách (nil khi lô không kèm thôn hay thôn lạ).
    private func lotHamlet(_ lot: Batch, among choices: [String]) -> (tagged: Bool, hamlet: String?) {
        guard let tag = Naming.batchHamletTag(from: lot.name) else { return (false, nil) }
        let key = Self.hamletKey(tag)
        return (true, choices.first { Self.hamletKey($0) == key })
    }

    /// Lô quét tự đặt tên của hôm nay mà việc xếp theo thôn được đụng tới: lô của ngày, lô của một thôn trong danh sách.
    private func hamletLots(on date: Date, among choices: [String]) -> [Batch] {
        scanLots.filter { lot in
            guard Naming.isAutoBatchName(lot.name, on: date) else { return false }
            let own = lotHamlet(lot, among: choices)
            return !own.tagged || own.hamlet != nil
        }
    }

    private func hamletNote(for record: CaseRecord) -> HamletBook.Note? {
        guard let note = hamletBook.notes[record.id.uuidString], note.gcnVersion == record.gcnVersion else { return nil }
        return note
    }

    private func isCapturing(_ lotID: UUID, _ caseID: UUID) -> Bool {
        guard let desk else { return false }
        return desk.plan.batchID == lotID && desk.plan.caseID == caseID
    }

    private static func hasGCN(_ record: CaseRecord) -> Bool { !record.isForm && !record.gcnPages.isEmpty }

    // MARK: Chạy

    /// Xin một lượt đọc thôn và xếp lô. Đang chạy thì chạy thêm một lượt ngay sau.
    func considerHamlets() {
        guard loaded else { return }
        if hamletRun != nil {
            hamletAgain = true
            return
        }
        hamletRun = Task {
            repeat {
                hamletAgain = false
                await sortHamlets()
            } while hamletAgain
            hamletRun = nil
            refreshHamletPending()
        }
    }

    /// Bỏ ghi nhớ của hồ sơ không còn trên máy.
    func forgetGoneHamlets() {
        let present = Set(batches.flatMap(\.cases).map(\.id.uuidString))
        let kept = hamletBook.notes.filter { present.contains($0.key) }
        guard kept.count != hamletBook.notes.count else { return }
        hamletBook.notes = kept
        hamletBook.save()
    }

    private func sortHamlets() async {
        let choices = hamletChoices
        guard !choices.isEmpty else {
            refreshHamletPending()
            return
        }
        let now = Date()
        var onMac = FormSyncBase.onPeers(in: PhoneSync.ledgerDirectory)
        refreshHamletPending(onMac: onMac)
        // Đọc từng hồ sơ một, theo thứ tự lô rồi thứ tự chụp.
        while let next = nextHamletRead(on: now, among: choices, onMac: onMac) {
            let hamlet = await readHamlet(batchID: next.batchID, record: next.record, among: choices)
            hamletBook.notes[next.record.id.uuidString] = .init(gcnVersion: next.record.gcnVersion, hamlet: hamlet)
            if let hamlet {
                hamletBook.current = hamlet
                hamletBook.currentDay = Naming.batchName(for: now)
            }
            hamletBook.save()
            refreshHamletPending(onMac: onMac)
        }
        // Xếp lô: camera đang mở thì chờ đóng (`closeCamera`); đồng bộ đang chạy thì chờ nó xong, kẻo hồ sơ vừa gửi lên Mac
        // ở lô cũ lại bị chuyển (Mac giữ cả hai bản).
        guard desk == nil else { return }
        guard !PhoneSync.shared.syncing else {
            retryHamletsSoon()
            return
        }
        onMac = FormSyncBase.onPeers(in: PhoneSync.ledgerDirectory)
        for lot in hamletLots(on: now, among: choices) {
            guard desk == nil else { return }
            guard !PhoneSync.shared.syncing else {
                retryHamletsSoon()
                return
            }
            await sortLot(lot.id, on: now, among: choices, onMac: onMac)
        }
    }

    private func nextHamletRead(on date: Date, among choices: [String],
                                onMac: (batches: Set<UUID>, cases: Set<UUID>)) -> (batchID: UUID, record: CaseRecord)? {
        for lot in hamletLots(on: date, among: choices) {
            for record in lot.cases where Self.hasGCN(record) && hamletNote(for: record) == nil {
                guard !onMac.cases.contains(record.id), !isCapturing(lot.id, record.id) else { continue }
                return (lot.id, record)
            }
        }
        return nil
    }

    /// Đọc chữ bìa và trang thửa đất (tối đa bốn trang GCN đầu) trên hàng đọc thôn.
    private func readHamlet(batchID: UUID, record: CaseRecord, among choices: [String]) async -> String? {
        var files: [(url: URL, rotation: Int)] = []
        for page in record.gcnPages.prefix(4) {
            files.append((await store.pageURL(batchID: batchID, page: page), page.rotation))
        }
        let queue = hamletQueue
        return await withCheckedContinuation { continuation in
            queue.addOperation { continuation.resume(returning: HamletReader.read(files: files, among: choices)) }
        }
    }

    private func sortLot(_ id: UUID, on date: Date, among choices: [String],
                         onMac: (batches: Set<UUID>, cases: Set<UUID>)) async {
        guard let lot = batch(id), Naming.isAutoBatchName(lot.name, on: date) else { return }
        let own = lotHamlet(lot, among: choices)
        guard !own.tagged || own.hamlet != nil else { return }
        let gcn = lot.cases.filter(Self.hasGCN)
        guard !gcn.isEmpty else { return }
        let notes = gcn.map(hamletNote(for:))

        // Lô của ngày, mọi hồ sơ GCN cùng một thôn: đổi tên lô (giữ mã lô, đồng bộ đổi theo trên Mac).
        if !own.tagged, notes.allSatisfy({ $0 != nil }) {
            let read = notes.map { $0?.hamlet }
            if let first = read.first ?? nil, read.allSatisfy({ $0.map(Self.hamletKey) == Self.hamletKey(first) }) {
                let name = Naming.batchName(for: date, hamlet: first)
                if !batches.contains(where: { !$0.isLandForm && $0.name == name }), creatingLots[name] == nil {
                    if await edit({ try await $0.renameBatch(id, name: name) }).value { return }
                }
            }
        }

        // Hồ sơ mang thôn khác lô: sang lô thôn của nó, khi chưa lên Mac.
        var groups: [String: [UUID]] = [:]
        for (record, note) in zip(gcn, notes) {
            guard let hamlet = note?.hamlet, Self.hamletKey(hamlet) != own.hamlet.map(Self.hamletKey),
                  !onMac.cases.contains(record.id), !hamletStuck.contains(record.id), !isCapturing(id, record.id) else {
                continue
            }
            groups[hamlet, default: []].append(record.id)
        }
        for (hamlet, ids) in groups.sorted(by: { $0.key < $1.key }) {
            do {
                let target = try await scanLot(named: Naming.batchName(for: date, hamlet: hamlet))
                guard target.id != id else { continue }
                let moved = try await store.moveCases(fromBatch: id, caseIDs: Set(ids), toBatch: target.id)
                replace(moved.source)
                replace(moved.target)
                // Bìa còn chờ đọc số seri: đọc ở lô mới (lượt đang chạy thì đọc thêm một lượt ở lô mới ngay sau nó).
                for record in moved.target.cases where ids.contains(record.id) && record.serialStatus == .pending
                    && !record.gcnPages.isEmpty {
                    startReading(batchID: target.id, caseID: record.id)
                }
            } catch {
                // Trùng seri ở lô thôn, hay không chép được trang: để nguyên ở lô cũ, không thử lại.
                hamletStuck.formUnion(ids)
            }
        }

        // Lô của ngày vừa hết hồ sơ, chưa từng lên Mac: bỏ lô trống.
        if !own.tagged, !groups.isEmpty, let after = batch(id), after.cases.isEmpty, !onMac.batches.contains(id), desk == nil {
            deleteLot(id)
        }
    }

    private func retryHamletsSoon() {
        hamletRetry?.cancel()
        hamletRetry = Task {
            try? await Task.sleep(for: .seconds(2))
            guard !Task.isCancelled else { return }
            considerHamlets()
        }
    }

    // MARK: Chờ

    /// Tính lại `hamletReadsPending`: còn hồ sơ (chưa lên Mac) chưa đọc thôn, hay đã đọc mà chưa nằm ở lô thôn của nó.
    func refreshHamletPending(onMac given: (batches: Set<UUID>, cases: Set<UUID>)? = nil) {
        let choices = hamletChoices
        let now = Date()
        var waiting: [UUID] = []
        if !choices.isEmpty {
            let onMac = given ?? FormSyncBase.onPeers(in: PhoneSync.ledgerDirectory)
            for lot in hamletLots(on: now, among: choices) {
                let own = lotHamlet(lot, among: choices).hamlet.map(Self.hamletKey)
                for record in lot.cases where Self.hasGCN(record) && !onMac.cases.contains(record.id)
                    && !hamletStuck.contains(record.id) {
                    guard let note = hamletNote(for: record) else {
                        waiting.append(record.id)
                        continue
                    }
                    if let hamlet = note.hamlet, Self.hamletKey(hamlet) != own { waiting.append(record.id) }
                }
            }
        }
        if waiting.isEmpty || desk != nil {
            // Camera đang mở: đồng bộ vốn đã chờ camera; chỉ tính giờ chờ từ lúc đóng.
            hamletPendingSince = nil
        } else if let since = hamletPendingSince {
            if now.timeIntervalSince(since) > Self.hamletPatience {
                // Kẹt (đọc mãi không xong, lô không đổi được): thôi giữ đồng bộ vì những hồ sơ này.
                hamletStuck.formUnion(waiting)
                waiting = []
                hamletPendingSince = nil
            }
        } else {
            hamletPendingSince = now
            hamletWatch?.cancel()
            hamletWatch = Task {
                try? await Task.sleep(for: .seconds(Self.hamletPatience + 1))
                guard !Task.isCancelled else { return }
                refreshHamletPending()
                considerHamlets()
            }
        }
        let pending = !waiting.isEmpty
        if hamletReadsPending != pending { hamletReadsPending = pending }
    }
}
