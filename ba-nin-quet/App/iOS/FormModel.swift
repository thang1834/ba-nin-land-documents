import Combine
import Foundation
import SmartDocCore
import UIKit

/// Một đơn mở trong khu Đơn.
struct FormRoute: Hashable {
    let batchID: UUID
    let caseID: UUID
}

/// Một màn trong ngăn điều hướng của khu Đơn: một lô đơn, hay một đơn.
enum FormNav: Hashable {
    case lot(UUID)
    case form(FormRoute)

    var form: FormRoute? {
        if case .form(let route) = self { return route }
        return nil
    }

    var lot: UUID? {
        if case .lot(let id) = self { return id }
        return nil
    }
}

/// Mặt thẻ căn cước của đơn: hai trang GT đầu của hồ sơ.
enum FormCardSide: String, CaseIterable, Hashable {
    case front, back

    var title: String { self == .front ? "Mặt trước" : "Mặt sau" }
}

/// Trạng thái khu Đơn đăng ký đất đai trên iPhone: lô đơn mỗi ngày, tạo và nhân bản đơn, khóa đơn (Sửa / Lưu), bản nháp,
/// đọc thẻ, chữ ký, dựng PDF và in. Kho là kho chung của `PhoneModel`; mỗi lần ghi xong thì đưa lô mới về `PhoneModel` để
/// hai bên luôn cùng một bản.
@MainActor
final class FormModel: ObservableObject {
    static let shared = FormModel()

    let memory = FormMemory.shared

    /// Ngăn điều hướng của khu Đơn: lô đang mở, rồi đơn đang mở. Đơn rời khỏi đây thì được ghi, khóa lại, và bị dọn nếu
    /// còn trống.
    @Published var path: [FormNav] = [] {
        didSet {
            let open = openForms
            let removed = oldValue.compactMap(\.form).filter { !open.contains($0) }
            for route in removed { Task { await left(route) } }
        }
    }

    /// Các đơn đang mở (trong `path`).
    var openForms: [FormRoute] { path.compactMap(\.form) }

    /// Mở một đơn từ lô của nó: quay lại là về lô, thấy đơn nằm giữa các đơn khác của lô.
    func open(_ route: FormRoute) {
        path = [.lot(route.batchID), .form(route)]
    }
    /// Các đơn đang mở khóa để sửa. Chỉ sống trong phiên chạy app: mở lại app thì mọi đơn đã có chữ đều khóa.
    @Published private(set) var editing: Set<UUID> = []
    /// Số việc đang làm với ảnh thẻ của từng đơn (nhận ảnh, đọc thẻ).
    @Published private(set) var receiving: [UUID: Int] = [:]
    @Published private(set) var printing = false
    @Published private(set) var creating = false

    /// Ô nhận con trỏ khi đơn vừa tạo hiện ra.
    enum Focus { case name, phone, parcel }

    /// Đơn vừa tạo hay vừa nhân bản và ô nhận con trỏ; màn đơn đọc một lần rồi đặt lại nil.
    var justCreated: (id: UUID, focus: Focus)?
    /// Đơn vừa tạo bằng nút chụp thẻ: màn đơn mở camera ngay khi hiện.
    var pendingCamera: UUID?

    private var snapshots: [UUID: LandFormRecord] = [:]
    private var drafts: [UUID: FormDraft] = [:]
    private var creatingLot: Task<Batch, Error>?
    /// Trang GT mà người dùng chọn cho từng mặt thẻ trong phiên này.
    private var sent: [UUID: [FormCardSide: UUID]] = [:]
    /// Thẻ đã đọc gần nhất của từng đơn, để không điền đè chữ người dùng tự sửa.
    private var cardInfo: [UUID: CitizenCardInfo] = [:]
    /// File trang GT đã biết của từng đơn: file mới xuất hiện (chụp, chọn ảnh, chụp lại) là đọc thẻ.
    private var knownCards: [UUID: Set<String>] = [:]
    /// Đơn có GT chép từ đơn khác (nhân bản): không đọc lại thẻ.
    private var skipCardRead: Set<UUID> = []
    private var cardReads: [UUID: Task<Void, Never>] = [:]
    /// Đơn đang bị xóa: rời đơn thì không dọn hay ghi gì thêm.
    private var deleting: Set<UUID> = []
    private var watcher: AnyCancellable?

    private init() {
        // `PhoneModel` ghi lô trên luồng chính; theo dõi mọi bản, không bỏ bản nào.
        watcher = PhoneModel.shared.$batches.sink { [weak self] batches in
            MainActor.assumeIsolated { self?.batchesChanged(batches) }
        }
    }

    private var phone: PhoneModel { PhoneModel.shared }

    /// Nhận bản mới của một lô sau khi kho đã ghi. Bản cũ hơn bản đang giữ thì `PhoneModel.replace` bỏ, nên ô đơn không bao
    /// giờ lùi về bản cũ (và bản nháp không ghi bản cũ ấy trở lại kho).
    func adopt(_ batch: Batch) {
        phone.replace(batch)
    }

    func record(_ route: FormRoute) -> CaseRecord? { phone.record(route.batchID, route.caseID) }

    // MARK: Lô đơn

    /// Lô đơn hôm nay (tên `dd.MM.yy`, loại `.landForm`); tạo khi chưa có. Hai nơi cùng cần thì nơi sau chờ nơi trước.
    func todayLot() async throws -> Batch {
        var waited = 0
        while !phone.loaded, waited < 100 {
            try await Task.sleep(for: .milliseconds(50))
            waited += 1
        }
        let name = Naming.batchName(for: Date())
        let day = Naming.batchDate(from: name)
        if let lot = phone.formLots.first(where: { $0.name == name })
            ?? phone.formLots.first(where: { day != nil && Naming.batchDate(from: $0.name) == day }) {
            return lot
        }
        if let running = creatingLot { return try await running.value }
        let store = phone.store
        let task = Task { try await store.createBatch(name: name, kind: .landForm) }
        creatingLot = task
        defer { creatingLot = nil }
        let lot = try await task.value
        phone.replace(lot)
        return lot
    }

    /// Lô mà nút tạo đơn ở ngoài lô sẽ dùng (`todayLot`), khi đã có: để đánh dấu "Hôm nay" đúng lô ấy.
    var todayLotID: UUID? {
        let name = Naming.batchName(for: Date())
        let day = Naming.batchDate(from: name)
        return (phone.formLots.first { $0.name == name }
            ?? phone.formLots.first { day != nil && Naming.batchDate(from: $0.name) == day })?.id
    }

    /// Tên gợi ý cho lô mới: ngày hôm nay, thêm "-2", "-3"… khi ngày đó đã có lô đơn (như Lô mới của bản Mac).
    func suggestedLotName(now: Date = Date()) -> String {
        let name = Naming.batchName(for: now)
        let day = Naming.batchDate(from: name)
        // So theo ngày: lô cũ "4.11.26" đã chiếm tên "04.11.26", và "4.11.26-2" đã chiếm số 2.
        let sameDay = phone.formLots.map(\.name).filter { day != nil && Naming.batchDate(from: $0) == day }
        guard !sameDay.isEmpty else { return name }
        var n = 2
        while sameDay.contains(where: { $0.hasSuffix("-\(n)") }) { n += 1 }
        return "\(name)-\(n)"
    }

    /// Tên chưa lô đơn nào dùng (không kể hoa thường, dấu): trùng thì thêm "-2", "-3"…. Hai lô cùng tên sẽ bị đồng bộ gộp
    /// làm một ở Mac.
    private func uniqueLotName(_ name: String) -> String {
        let taken = Set(phone.formLots.map { SearchText.fold($0.name) })
        guard taken.contains(SearchText.fold(name)) else { return name }
        var n = 2
        while taken.contains(SearchText.fold("\(name)-\(n)")) { n += 1 }
        return "\(name)-\(n)"
    }

    /// Lô đơn mới mang tên đã gõ (trống thì tên gợi ý); tên đã có lô dùng thì thêm số.
    func createLot(named raw: String) async -> Batch? {
        let clean = Naming.sanitizedBatchName(raw)
        let name = clean.isEmpty ? suggestedLotName() : uniqueLotName(clean)
        do {
            let lot = try await phone.store.createBatch(name: name, kind: .landForm)
            phone.replace(lot)
            return lot
        } catch {
            phone.show(error)
            return nil
        }
    }

    /// Xóa các lô đơn cùng mọi đơn: đơn của lô đang mở thì đóng, bản nháp bỏ đi.
    func deleteLots(_ ids: Set<UUID>) {
        guard !ids.isEmpty else { return }
        for (caseID, draft) in drafts where ids.contains(draft.batchID) { discard(caseID) }
        if let cut = path.firstIndex(where: { $0.lot.map(ids.contains) ?? $0.form.map { ids.contains($0.batchID) } ?? false }) {
            path = Array(path.prefix(cut))
        }
        phone.deleteLots(ids)
    }

    // MARK: Đơn mới, nhân bản

    /// Đơn mới, mở ngay: vào lô `lotID` (nút trong màn một lô), không thì lô đơn hôm nay. `camera`: mở luôn camera chụp
    /// căn cước (người kế tiếp). Quay lại từ đơn là về lô của nó.
    func create(camera: Bool = false, in lotID: UUID? = nil) {
        guard !creating else { return }
        creating = true
        Task {
            defer { creating = false }
            do {
                let lot: Batch
                if let lotID, let chosen = phone.batch(lotID), chosen.isLandForm {
                    lot = chosen
                } else {
                    lot = try await todayLot()
                }
                let blank = FormDraft.blank(memory: memory)
                let (updated, caseID) = try await phone.store.addFormCase(batchID: lot.id, form: blank)
                adopt(updated)
                begin(caseID, from: blank)
                justCreated = (caseID, camera ? .phone : .name)
                if camera { pendingCamera = caseID }
                open(FormRoute(batchID: lot.id, caseID: caseID))
            } catch {
                phone.show(error)
            }
        }
    }

    // MARK: Chuyển đơn sang lô khác

    /// Các lô đơn khác để chuyển đơn sang, mới nhất trước.
    func otherLots(than lotID: UUID, limit: Int = 12) -> [Batch] {
        Array(phone.formLots.filter { $0.id != lotID }.prefix(limit))
    }

    /// Chuyển đơn sang lô khác (làm nhầm vào lô hôm qua): chữ đang gõ ghi trước, đơn giữ nguyên mã, trang, chữ ký. Đơn đang
    /// mở thì mở tiếp ở lô mới, vẫn đang sửa. Đơn đang nhận ảnh thẻ thì chờ xong đã.
    func move(_ caseIDs: Set<UUID>, from source: UUID, to target: UUID) async {
        guard source != target, !caseIDs.isEmpty else { return }
        guard !caseIDs.contains(where: isReceiving) else {
            phone.say("Đơn đang nhận ảnh thẻ. Chờ xong rồi chuyển.", tone: .problem)
            return
        }
        for id in caseIDs { if let draft = existing(id) { await draft.flush() } }
        do {
            let moved = try await phone.store.moveCases(fromBatch: source, caseIDs: caseIDs, toBatch: target)
            // Bản nháp gắn mã lô cũ: bỏ đi, màn đơn tạo bản mới theo lô mới. Khóa đơn và bản để Hủy sửa giữ nguyên.
            for id in caseIDs { drafts[id] = nil }
            adopt(moved.source)
            adopt(moved.target)
            let routes = path.map { nav -> FormNav in
                guard let route = nav.form, route.batchID == source, caseIDs.contains(route.caseID) else { return nav }
                return .form(FormRoute(batchID: target, caseID: route.caseID))
            }
            if routes != path {
                // Đơn đang mở: lô phía sau nó là lô mới, quay lại thấy đơn ở đó.
                path = routes.map { $0.lot == source && routes.contains { $0.form?.batchID == target } ? .lot(target) : $0 }
            }
        } catch {
            phone.show(error)
        }
    }

    /// Đơn mới cho cùng người kê khai: giữ người, địa bàn, thôn, mẫu, giấy tờ nộp kèm, địa chỉ thửa, loại đất, thời hạn,
    /// nguồn gốc, sử dụng từ; bỏ tờ, thửa, diện tích (mã hồ sơ đặt theo tờ, thửa). Ngày là hôm nay.
    static func copied(_ source: LandFormRecord, date: Date = Date()) -> LandFormRecord {
        let old = source.form
        var form = LandForm(template: old.template, date: date)
        form.fullName = old.fullName
        form.idNumber = old.idNumber
        form.address = old.address
        form.phone = old.phone
        form.email = old.email
        form.attachments = old.attachments
        form.recipient = old.recipient
        form.place = old.place
        form.since = old.since
        form.parcel = LandParcel(address: old.parcel.address, landUse: old.template.fixedLandCode ?? old.parcel.landUse,
                                 term: old.parcel.term, origin: old.parcel.origin)
        return LandFormRecord(form: form, locality: source.locality, hamlet: source.hamlet)
    }

    func canDuplicate(_ record: CaseRecord?) -> Bool {
        guard let record, record.form != nil, !record.isBlankForm else { return false }
        return !creating && phone.desk == nil
    }

    /// Nhân bản đơn trong cùng lô, kèm trang GT và chữ ký, rồi mở đơn mới thay đơn đang xem. Lỗi giữa chừng thì gỡ đơn dở.
    func duplicate(_ route: FormRoute) {
        guard !creating else { return }
        creating = true
        Task {
            defer { creating = false }
            if let draft = existing(route.caseID) { await draft.flush() }
            let store = phone.store
            var made: UUID?
            do {
                let batch = try await store.batch(route.batchID)
                guard let source = batch.cases.first(where: { $0.id == route.caseID }), let form = source.form else {
                    throw SmartDocError.caseNotFound
                }
                let copy = Self.copied(form)
                let (added, copyID) = try await store.addFormCase(batchID: route.batchID, form: copy)
                var updated = added
                made = copyID
                skipCardRead.insert(copyID)
                if !source.gtPages.isEmpty {
                    updated = try await store.copyGT(fromBatch: route.batchID, fromCase: route.caseID, toBatch: route.batchID,
                                                     toCase: copyID, expectedPages: source.gtPages)
                }
                if let url = await store.signatureURL(batchID: route.batchID, record: source) {
                    let png = try Data(contentsOf: url)
                    updated = try await store.setSignature(batchID: route.batchID, caseID: copyID, png: png)
                }
                adopt(updated)
                begin(copyID, from: copy)
                justCreated = form.form.template.hasParcelTable ? nil : (copyID, .parcel)
                path = Array(path.dropLast()) + [.form(FormRoute(batchID: route.batchID, caseID: copyID))]
                // Đơn mới trông y như đơn gốc: báo đã sang đơn mới.
                phone.say("Đã nhân bản đơn.")
            } catch {
                if let made, let cleaned = try? await store.deleteCase(batchID: route.batchID, caseID: made) { adopt(cleaned) }
                phone.show(error)
            }
        }
    }

    /// Xóa hẳn một đơn (trang, chữ ký) khỏi lô.
    func delete(_ route: FormRoute) {
        deleting.insert(route.caseID)
        discard(route.caseID)
        path.removeAll { $0 == .form(route) }
        Task {
            defer { deleting.remove(route.caseID) }
            do {
                adopt(try await phone.store.deleteCase(batchID: route.batchID, caseID: route.caseID))
            } catch SmartDocError.caseNotFound {
                return
            } catch {
                phone.show(error)
            }
        }
    }

    // MARK: Bản nháp

    func draft(batchID: UUID, record: CaseRecord) -> FormDraft {
        if let found = drafts[record.id], !found.isGone, found.batchID == batchID { return found }
        let made = FormDraft(batchID: batchID, record: record, memory: memory)
        drafts[record.id] = made
        return made
    }

    func existing(_ caseID: UUID) -> FormDraft? { drafts[caseID].flatMap { $0.isGone ? nil : $0 } }

    private func discard(_ caseID: UUID) {
        drafts[caseID] = nil
        editing.remove(caseID)
        snapshots[caseID] = nil
    }

    /// Ghi ngay mọi bản nháp (app xuống nền, trước khi xuất). Khóa máy ngay lúc ấy thì iOS vẫn cho ghi xong.
    func flushAll() async {
        let hold = BackgroundHold("Lưu đơn")
        defer { hold.end() }
        for draft in Array(drafts.values) { await draft.flush() }
    }

    /// Sửa đơn từ ngoài ô nhập (điền họ tên đọc từ thẻ, bổ sung mã xã): qua bản nháp nếu đơn đang mở, không thì ghi thẳng.
    func edit(batchID: UUID, caseID: UUID, _ change: (inout LandFormRecord) -> Void) async {
        if let draft = existing(caseID) {
            var next = draft.record
            change(&next)
            draft.record = next
            return
        }
        guard let batch = try? await phone.store.batch(batchID),
              var form = batch.cases.first(where: { $0.id == caseID })?.form else { return }
        let before = form
        form = FormDraft.prefilled(form, memory: memory)
        change(&form)
        guard form != before, let updated = try? await phone.store.setForm(batchID: batchID, caseID: caseID, form: form) else {
            return
        }
        adopt(updated)
    }

    /// Rời một đơn: ghi nháp, khóa lại, dọn nếu là đơn trống.
    private func left(_ route: FormRoute) async {
        guard !deleting.contains(route.caseID) else { return }
        // Đồng bộ chuyển đơn sang lô cùng tên của Mac (cùng mã đơn, mã lô mới): đơn vẫn đang mở, giữ khóa và bản nháp.
        guard !openForms.contains(where: { $0.caseID == route.caseID }) else { return }
        let draft = existing(route.caseID)
        if let draft { await draft.flush() }
        guard !openForms.contains(route) else { return }
        if draft?.isDirty != true { finish(route.caseID) }
        await removeIfAbandoned(route)
        if let draft, !draft.isDirty, !openForms.contains(route) { drafts[route.caseID] = nil }
    }

    /// Đơn mở ra rồi để đó (chưa gõ ô nào, chưa thẻ, chưa ký) thì xóa, không để lại dòng "Đơn chưa có tên".
    private func removeIfAbandoned(_ route: FormRoute) async {
        func busy() -> Bool {
            openForms.contains(route) || phone.desk != nil || (receiving[route.caseID] ?? 0) > 0 || deleting.contains(route.caseID)
        }
        guard !busy(), let fresh = try? await phone.store.batch(route.batchID),
              fresh.cases.first(where: { $0.id == route.caseID })?.isBlankForm == true, !busy(),
              let updated = try? await phone.store.deleteCase(batchID: route.batchID, caseID: route.caseID) else { return }
        discard(route.caseID)
        adopt(updated)
    }

    // MARK: Đồng bộ với Mac

    /// Đồng bộ vừa ghi kho và danh sách đã đọc lại. `moved`: lô cũ trên máy này đã gộp vào lô cùng tên của Mac (mã lô của
    /// Mac, đơn giữ nguyên mã): đơn đang mở và bản nháp đi theo mã mới, chữ chưa ghi đi theo. Đơn không còn (Mac đã xóa đơn
    /// hay lô) thì đóng. Lô cũ còn trên đĩa (đổi trong lúc gộp nên kho không xóa) thì đơn ở lại lô cũ, nơi có chữ mới nhất.
    func followSync(moved: [UUID: UUID]) {
        func home(_ batchID: UUID) -> UUID? {
            if phone.batch(batchID) != nil { return batchID }
            guard let next = moved[batchID], phone.batch(next) != nil else { return nil }
            return next
        }
        for (caseID, draft) in drafts where !draft.isGone && phone.batch(draft.batchID) == nil {
            guard let next = home(draft.batchID), let record = phone.record(next, caseID), record.form != nil else { continue }
            let fresh = FormDraft(batchID: next, record: record, memory: memory)
            if draft.isDirty { fresh.record = draft.record }
            drafts[caseID] = fresh
        }
        // Lô đang mở đi theo mã mới hay đóng; đơn đang mở cũng vậy. Một màn đóng thì các màn đẩy sau nó đóng theo.
        var routes: [FormNav] = []
        screens: for nav in path {
            switch nav {
            case .lot(let id):
                guard let next = home(id) else { break screens }
                routes.append(.lot(next))
            case .form(let route):
                guard let next = home(route.batchID), phone.record(next, route.caseID) != nil else { break screens }
                routes.append(.form(FormRoute(batchID: next, caseID: route.caseID)))
            }
        }
        if routes != path { path = routes }
    }

    // MARK: Khóa đơn

    func isEditing(_ caseID: UUID) -> Bool { editing.contains(caseID) }

    /// Mở khóa để sửa. `from`: bản để Hủy sửa trả về; mặc định là bản đang hiện.
    func begin(_ caseID: UUID, from record: LandFormRecord? = nil) {
        let current = record ?? existing(caseID)?.record ?? phone.batches.lazy.flatMap(\.cases).first { $0.id == caseID }?.form
        snapshots[caseID] = current.map(FormDraft.stored)
        editing.insert(caseID)
        // Đơn đang khóa chỉ được đánh dấu chỗ lệch bản đồ: mở khóa thì ô còn trống nhận số của bản đồ.
        existing(caseID)?.recheckMap()
    }

    /// Lưu: ghi nháp rồi khóa. Ghi không được thì để mở. Trả về đã khóa hay chưa.
    @discardableResult
    func save(_ caseID: UUID) async -> Bool {
        Self.endTyping()
        if let draft = existing(caseID) {
            draft.tidyNumbers()
            await draft.flush()
            guard !draft.isDirty || draft.isGone else { return false }
        }
        finish(caseID)
        return true
    }

    /// Hủy sửa có bản để trả về: đơn vừa tạo thì bản lúc bấm Sửa là đơn trống, Hủy sửa chỉ là xóa sạch các ô (cả họ tên,
    /// số căn cước vừa đọc từ thẻ), nên không có.
    func canCancel(_ caseID: UUID) -> Bool {
        guard let snapshot = snapshots[caseID] else { return false }
        return !snapshot.isBlank
    }

    /// Các ô đã khác lúc bấm Sửa: Hủy sửa thì mất, phải hỏi lại.
    func hasEdits(_ caseID: UUID) -> Bool {
        guard let snapshot = snapshots[caseID], let draft = existing(caseID) else { return false }
        return FormDraft.stored(draft.record) != snapshot
    }

    /// Hủy sửa: các ô về như lúc bấm Sửa, ghi lại bản đó, rồi khóa.
    func cancel(_ caseID: UUID) async {
        Self.endTyping()
        if let snapshot = snapshots[caseID], let draft = existing(caseID) {
            await draft.revert(to: snapshot)
            guard !draft.isDirty || draft.isGone else { return }
        }
        finish(caseID)
    }

    func finish(_ caseID: UUID) {
        snapshots[caseID] = nil
        existing(caseID)?.forgetUndo()
        if editing.contains(caseID) { editing.remove(caseID) }
    }

    static func endTyping() {
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
    }

    // MARK: Địa bàn, thôn

    /// Thôn có tên nằm trong địa chỉ thửa đầu, không thì trong địa chỉ người kê khai; tên dài nhất thắng.
    static func guessedHamlet(for record: LandFormRecord) -> String? {
        guard let hamlets = record.locality?.hamlets, !hamlets.isEmpty else { return nil }
        let form = record.form
        let parcelAddress = form.template.hasParcelTable ? (form.filledParcels.first?.address ?? "") : form.parcel.address
        for text in [parcelAddress, form.address] where !text.isEmpty {
            let matches = hamlets.filter { !LandForm.tidy($0).isEmpty && text.localizedCaseInsensitiveContains($0) }
            if let best = matches.max(by: { $0.count < $1.count }) { return best }
        }
        return nil
    }

    /// Thôn của đơn viết đúng như trong danh sách thôn của địa bàn; chưa có thì đoán theo địa chỉ.
    static func settleHamlet(_ record: inout LandFormRecord) {
        guard let hamlets = record.locality?.hamlets, !hamlets.isEmpty else { return }
        let hamlet = record.tidyHamlet
        if let same = hamlets.first(where: { LandForm.tidy($0).compare(hamlet, options: [.caseInsensitive]) == .orderedSame }) {
            record.hamlet = same
        } else if hamlet.isEmpty {
            record.hamlet = guessedHamlet(for: record) ?? ""
        }
    }

    /// Mã xã vừa khai cho một địa bàn: các đơn của địa bàn đó còn thiếu mã nhận luôn mã xã và danh sách thôn.
    func spread(_ locality: LandLocality) async {
        guard !LandForm.tidy(locality.communeCode).isEmpty else { return }
        for batch in phone.formLots {
            for record in batch.cases {
                guard let filled = memory.completed(record.form?.locality), filled.id == locality.id else { continue }
                await edit(batchID: batch.id, caseID: record.id) { form in
                    form.locality = filled
                    Self.settleHamlet(&form)
                }
            }
        }
    }

    // MARK: Thẻ căn cước

    /// Trang GT của mặt trước và mặt sau: trang người dùng đã chọn cho từng mặt trong phiên này; còn lại hai trang GT đầu,
    /// đặt theo mặt đã đo (`cardSide`), chưa đo thì theo thứ tự trang.
    func cards(of record: CaseRecord) -> [FormCardSide: PageRecord] {
        var found: [FormCardSide: PageRecord] = [:]
        for (side, id) in sent[record.id] ?? [:] {
            if let page = record.gtPages.first(where: { $0.id == id }) { found[side] = page }
        }
        var rest = record.gtPages.prefix(2).filter { page in !found.values.contains { $0.id == page.id } }
        if rest.count == 2, rest[0].cardSide == .back, rest[1].cardSide == .front { rest.swapAt(0, 1) }
        for page in rest {
            let wanted: FormCardSide = page.cardSide == .back ? .back : .front
            let other: FormCardSide = wanted == .front ? .back : .front
            if found[wanted] == nil { found[wanted] = page } else if found[other] == nil { found[other] = page }
        }
        return found
    }

    func isReceiving(_ caseID: UUID) -> Bool { (receiving[caseID] ?? 0) > 0 }

    /// Camera chụp căn cước cho đơn: đợt chụp GT của hồ sơ, chụp liền mặt trước rồi mặt sau. `page`: chụp lại đúng trang đó.
    func startCardCamera(_ route: FormRoute, replacing page: PageRecord? = nil) {
        if !isEditing(route.caseID) { begin(route.caseID) }
        if let page {
            phone.retake(batchID: route.batchID, caseID: route.caseID, kind: .gt, page: page)
        } else {
            phone.continueScanning(batchID: route.batchID, caseID: route.caseID, kind: .gt)
        }
    }

    /// Lời nhắc chụp lại theo kết quả cắt thẻ.
    static func cardWarnings(_ page: PagePayload) -> [String] {
        guard page.crop == .cropped, page.width > 0, page.height > 0 else { return [CitizenCardPhoto.unclearEdgesWarning] }
        var result: [String] = []
        if max(page.width, page.height) < 800 { result.append(CitizenCardPhoto.smallCardWarning) }
        let aspect = Double(max(page.width, page.height)) / Double(min(page.width, page.height))
        if abs(aspect / (85.6 / 54) - 1) > 0.12 { result.append(CitizenCardPhoto.partialCardWarning) }
        return result
    }

    /// Ảnh một mặt thẻ chọn từ Ảnh: cắt, đo chiều chữ, làm rõ như ảnh GT; mặt đã có trang thì thay đúng trang đó.
    func receiveCard(_ side: FormCardSide, data: Data, route: FormRoute) async {
        receiving[route.caseID, default: 0] += 1
        defer { receiving[route.caseID] = max((receiving[route.caseID] ?? 1) - 1, 0) }
        let enhance = phone.autoEnhance
        let store = phone.store
        do {
            let page = try await Task.detached(priority: .userInitiated) { () -> PagePayload in
                let oriented = try ScanImport.payload(fromImage: data).autoOriented()
                return (enhance ? oriented.enhanced().page : oriented).suited(to: .gt)
            }.value
            let fresh = try await store.batch(route.batchID)
            guard let record = fresh.cases.first(where: { $0.id == route.caseID }) else { throw SmartDocError.caseNotFound }
            let destination: ScanTarget = cards(of: record)[side].map {
                .recapture(batchID: route.batchID, caseID: route.caseID, kind: .gt, pageID: $0.id)
            } ?? .gt(batchID: route.batchID, caseID: route.caseID)
            let saved = try await store.commit(pages: [page], to: destination)
            if let pageID = saved.pageIDs.first { sent[route.caseID, default: [:]][side] = pageID }
            adopt(saved.batch)
            let notes = Self.cardWarnings(page)
            if !notes.isEmpty { phone.say(notes.joined(separator: " "), tone: .problem) }
        } catch SmartDocError.gtAlreadyExists {
            phone.say("Đơn này đang dùng lại GT của hồ sơ khác. Bỏ GT đó rồi chụp.", tone: .problem)
        } catch {
            phone.say("Ảnh không đọc được. Chụp lại.", tone: .problem)
        }
    }

    /// Xóa trang GT của một mặt thẻ. Họ tên và số đã điền vẫn ở trên đơn.
    func removeCard(_ side: FormCardSide, route: FormRoute) {
        guard let record = record(route), let page = cards(of: record)[side] else { return }
        sent[route.caseID]?[side] = nil
        cardInfo[route.caseID] = nil
        Task {
            do {
                adopt(try await phone.store.deletePage(batchID: route.batchID, caseID: route.caseID, kind: .gt, pageID: page.id))
            } catch { phone.show(error) }
        }
    }

    /// Lô vừa đổi: trang GT mới của một đơn (chụp, chọn ảnh, chụp lại) thì đọc thẻ để điền họ tên và số CCCD.
    private func batchesChanged(_ batches: [Batch]) {
        guard phone.loaded else { return }
        for batch in batches where batch.isLandForm {
            for record in batch.cases where record.form != nil {
                let files = Set(record.gtPages.prefix(2).map(\.file))
                let known = knownCards[record.id]
                knownCards[record.id] = files
                // Đơn mới thấy lần đầu: chỉ đọc khi nó vừa sinh ra cùng trang GT (lượt chụp mở hồ sơ mới).
                let fresh = known == nil && Date().timeIntervalSince(record.createdAt) < 120
                guard !files.isEmpty, known.map({ !files.subtracting($0).isEmpty }) ?? fresh else { continue }
                if skipCardRead.remove(record.id) != nil { continue }
                readCard(route: FormRoute(batchID: batch.id, caseID: record.id))
            }
        }
    }

    /// Đọc họ tên và số trên thẻ rồi điền vào đơn. Kết quả từ mã QR không bị chữ in đọc sau ghi đè. Chỉ điền ô còn trống
    /// hoặc còn đúng chữ lần đọc trước: chữ người dùng tự sửa thì giữ. Các lần đọc của một đơn nối đuôi nhau.
    func readCard(route: FormRoute) {
        let previous = cardReads[route.caseID]
        receiving[route.caseID, default: 0] += 1
        cardReads[route.caseID] = Task {
            await previous?.value
            await runCardRead(route)
            receiving[route.caseID] = max((receiving[route.caseID] ?? 1) - 1, 0)
        }
    }

    private func runCardRead(_ route: FormRoute) async {
        guard let record = record(route) else { return }
        let store = phone.store
        var files: [(url: URL, page: PageRecord)] = []
        for page in record.gtPages.prefix(2) {
            // Ảnh chụp toàn khung trước: mã QR dày cần đủ điểm ảnh, bản đã cắt có khi không đủ.
            if page.originalFile != nil { files.append((await store.baseURL(batchID: route.batchID, page: page), page)) }
            files.append((await store.pageURL(batchID: route.batchID, page: page), page))
        }
        let list = files
        let reading = await Task.detached(priority: .userInitiated) { () -> CitizenCardInfo? in
            let images = list.compactMap { item -> Data? in
                item.url.pathExtension.lowercased() == "pdf"
                    ? CitizenCardPhoto.rendered(fileURL: item.url, rotation: item.page.rotation, enhancement: nil)
                    : try? Data(contentsOf: item.url)
            }
            return CitizenCard.read(data: images)
        }.value
        guard var read = reading else { return }
        // Chữ in trên thẻ viết hoa toàn bộ; đơn nhận họ tên hoa chữ cái đầu mỗi tiếng.
        read.fullName = PersonName.capitalized(read.fullName)
        let known = cardInfo[route.caseID]
        if let known, known.source == .qr, read.source != .qr { return }
        guard read != known else { return }
        cardInfo[route.caseID] = read
        await edit(batchID: route.batchID, caseID: route.caseID) { record in
            let name = record.form.fullName, number = record.form.idNumber
            if !read.fullName.isEmpty, name != read.fullName, LandForm.tidy(name).isEmpty || name == known?.fullName {
                record.form.fullName = read.fullName
            }
            if !read.number.isEmpty, number != read.number, LandForm.tidy(number).isEmpty || number == known?.number {
                record.form.idNumber = read.number
            }
        }
    }

    // MARK: Chữ ký

    /// Đặt chữ ký vẽ trên màn hình (PNG nền trong suốt): chuẩn hóa nét đen, cắt sát nét, rồi lưu vào kho. Trả lời vì sao
    /// chưa lưu được (nil là đã lưu): khung ký phủ cả màn hình nên dòng báo của app bị che, khung tự báo.
    func setSignature(_ png: Data, route: FormRoute) async -> String? {
        do {
            let ink = try await Task.detached(priority: .userInitiated) { try SignatureInk.normalized(png) }.value
            adopt(try await phone.store.setSignature(batchID: route.batchID, caseID: route.caseID, png: ink))
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    func removeSignature(_ route: FormRoute) {
        Task {
            do { adopt(try await phone.store.setSignature(batchID: route.batchID, caseID: route.caseID, png: nil)) }
            catch { phone.show(error) }
        }
    }

    // MARK: Dựng PDF, in

    /// Tên của đơn khi in hay chia sẻ: mã hồ sơ, chưa có mã thì "Don_<tên>…".
    static func title(of record: CaseRecord) -> String {
        guard let form = record.form else { return "Don" }
        return form.code ?? form.form.fileStem
    }

    /// Tờ đơn dựng từ các ô đã lưu, kèm chữ ký và trang căn cước (hai mặt thẻ). Dựng ở nền.
    func composePDF(_ route: FormRoute) async -> Result<Data, Error> {
        if let draft = existing(route.caseID) { await draft.flush() }
        guard let record = record(route), let form = record.form else { return .failure(SmartDocError.caseNotFound) }
        let store = phone.store
        let signature = await store.signatureURL(batchID: route.batchID, record: record)
        let slots = cards(of: record)
        var pages: [PageRecord] = []
        for side in FormCardSide.allCases { if let page = slots[side] { pages.append(page) } }
        var urls: [(URL, PageRecord)] = []
        for page in pages { urls.append((await store.pageURL(batchID: route.batchID, page: page), page)) }
        let list = urls
        return await Task.detached(priority: .userInitiated) { () -> Result<Data, Error> in
            let ink = signature.flatMap { try? Data(contentsOf: $0) }
            let cards = list.compactMap { url, page in
                CitizenCardPhoto.rendered(fileURL: url, rotation: page.rotation, enhancement: page.enhancement)
            }
            return Result { try LandFormComposer.compose(form, signature: ink, cards: cards).pdf }
        }.value
    }

    /// In = Lưu: đơn đang sửa được lưu và khóa lại, rồi dựng tờ đơn và mở màn xem lại để in (giấy A4).
    func print(_ route: FormRoute) {
        guard !printing else { return }
        printing = true
        Task {
            defer { printing = false }
            if isEditing(route.caseID) {
                guard await save(route.caseID) else { return }
            }
            guard let record = record(route) else { return }
            switch await composePDF(route) {
            case .success(let data): FormPrinter.shared.print(data, title: Self.title(of: record))
            case .failure(let error): phone.say("Chưa dựng được tờ đơn. \(error.localizedDescription)", tone: .problem)
            }
        }
    }
}
