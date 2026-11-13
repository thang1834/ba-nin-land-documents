import AppKit
import SmartDocCore
import SwiftUI

// Bản nháp của hồ sơ đơn đang sửa. Ô nhập gắn vào bản nháp trong bộ nhớ; bản nháp ghi xuống kho sau khi người dùng ngừng gõ
// một nhịp, và ghi ngay khi rời hồ sơ, trước khi xuất hay in, lúc app thoát. Kho là nơi giữ đơn: bản nháp chỉ là phần chưa
// kịp ghi.

/// Bản nháp của một hồ sơ đơn.
@MainActor
final class LandFormDraft: ObservableObject {
    let batchID: UUID
    let caseID: UUID

    /// Các ô đang hiện. Chữ ký không nằm ở đây: kho giữ file chữ ký và tự bảo toàn nó qua mọi lần ghi.
    @Published var record: LandFormRecord {
        didSet {
            guard !settling, record != oldValue else { return }
            settle(from: oldValue)
            scheduleSave()
        }
    }
    /// Dòng mẫu của bảng nhiều thửa: địa chỉ chung, loại đất, thời hạn, nguồn gốc áp cho mọi dòng. Không lưu riêng: suy
    /// lại từ các dòng mỗi lần mở đơn.
    @Published private(set) var defaults = LandParcel()

    /// Bản của kho mà nháp đang dựa vào: bản vừa gửi đi, hoặc bản kho vừa báo về.
    private(set) var base: LandFormRecord
    /// Những gì khu Đăng ký nhớ giữa các đơn; bảng thửa đọc thứ tự cột ở đây.
    let memory: LandFormMemory
    /// Đang tự chỉnh `record` (nhận bản từ kho, áp luật đổi mẫu): không tính là người dùng gõ.
    private var settling = false
    /// Đã có thôn do người dùng chọn (hoặc tự bỏ), hay thôn chọn lần trước điền sẵn: thôi đoán theo địa chỉ.
    private var hamletChosen = false
    private var debounce: Task<Void, Never>?
    private var writing: Task<Void, Never>?
    /// Lỗi ghi đã báo, để một đĩa đầy không bật hộp báo sau mỗi nhịp gõ.
    private var reportedFailure = false
    /// Hồ sơ đã bị xóa khỏi kho: không còn gì để ghi.
    private(set) var isGone = false
    /// Số dòng ít nhất của bảng thửa: đơn mở ra chưa có thửa nào thì bảng có sẵn `LandFormParcels.startingRows` dòng
    /// trống, đơn đã có thửa thì vừa số thửa cộng một dòng trống. Chốt lúc mở đơn, để bảng không co lại khi đang gõ.
    private let rowFloor: Int

    /// Dạng ghi xuống kho: không kèm chữ ký (kho tự giữ), bỏ các dòng thửa trống mà lưới thêm sẵn để gõ.
    static func stored(_ record: LandFormRecord) -> LandFormRecord {
        var plain = record
        plain.signature = nil
        plain.form.parcels.removeAll(where: \.isBlank)
        return plain
    }

    /// Đơn trống cho hồ sơ mới: mẫu và địa bàn vừa dùng, ngày hôm nay, mã loại đất cố định của mẫu đất ở (ONT), thôn chọn
    /// lần trước kèm địa chỉ theo thôn.
    static func blank(memory: LandFormMemory) -> LandFormRecord {
        var form = LandForm(template: memory.template)
        form.parcel.landUse = form.template.fixedLandCode ?? ""
        return prefilled(LandFormRecord(form: form, locality: memory.locality), memory: memory)
    }

    /// Những gì app điền sẵn cho đơn chưa gõ gì, như lúc cột nhập mở nó: địa bàn và mẫu vừa dùng (đơn sinh ra từ lượt quét
    /// chưa có địa bàn), thôn chọn lần trước ở địa bàn đó, địa chỉ người kê khai và địa chỉ thửa theo thôn (bảng nhiều thửa:
    /// dòng mẫu tự lấy địa chỉ của thôn; ô địa chỉ thửa của mẫu một thửa vẫn điền, để đổi sang Đất ở hay NN 1 thửa là có
    /// sẵn). Đơn đã có chữ thì trả nguyên. Thôn và địa chỉ theo thôn không làm đơn hết trống.
    /// Cần ở đây chứ không chỉ ở cột nhập: họ tên đọc từ thẻ có thể ghi xuống kho trước khi cột nhập kịp mở đơn (cột hẹp
    /// đang ở tab GT, đơn do điện thoại tự mở), và đơn đã có họ tên thì cột nhập không điền sẵn nữa.
    static func prefilled(_ record: LandFormRecord, memory: LandFormMemory) -> LandFormRecord {
        guard record.isBlank else { return record }
        var next = record
        if next.locality == nil, let remembered = memory.locality {
            next.locality = remembered
            next.form.template = memory.template
            next.form.parcel.landUse = next.form.template.fixedLandCode ?? ""
        } else if let filled = memory.completed(next.locality) {
            next.locality = filled
        }
        guard next.tidyHamlet.isEmpty, let locality = next.locality, let hamlet = memory.hamlet(for: locality) else { return next }
        next.hamlet = hamlet
        let address = locality.address(hamlet: hamlet)
        if LandForm.tidy(next.form.address).isEmpty { next.form.address = address }
        if LandForm.tidy(next.form.parcel.address).isEmpty { next.form.parcel.address = address }
        return next
    }

    init(batchID: UUID, record: CaseRecord, memory given: LandFormMemory? = nil) {
        let memory = given ?? LandFormMemory.shared
        self.batchID = batchID
        caseID = record.id
        self.memory = memory
        let saved = Self.stored(record.form ?? LandFormRecord())
        base = saved
        var opened = saved
        if opened.locality == nil, let remembered = memory.locality {
            // Đơn mở lần đầu (hồ sơ tạo ra khi quét thẻ trước): lấy địa bàn và mẫu vừa dùng.
            opened.locality = remembered
            if opened.form.isBlank {
                opened.form.template = memory.template
                opened.form.parcel.landUse = opened.form.template.fixedLandCode ?? ""
            }
        } else if let filled = memory.completed(opened.locality) {
            opened.locality = filled
        }
        self.record = opened
        rowFloor = opened.form.filledParcels.isEmpty ? LandFormParcels.startingRows : 1
        settling = true
        prepareRows()
        guessHamlet()
        // Đơn mới, chưa gõ gì: lấy thôn chọn lần trước ở địa bàn này.
        if saved.isBlank {
            prefillHamlet()
            // Đơn trống làm ở bản cũ bằng mẫu nhiều thửa rồi đổi sang mẫu một thửa: ô địa chỉ thửa còn trống dù đã có thôn.
            if !self.record.form.template.hasParcelTable, LandForm.tidy(self.record.form.parcel.address).isEmpty,
               !hamletAddress.isEmpty {
                self.record.form.parcel.address = hamletAddress
            }
        }
        settling = false
        if isDirty { scheduleSave() }
    }

    var isDirty: Bool { Self.stored(record) != base }

    /// Các dòng của bảng thửa kèm dòng trống để gõ tiếp.
    private func padded(_ parcels: [LandParcel]) -> [LandParcel] {
        LandFormParcels.withTrailingBlank(parcels, minimum: rowFloor)
    }

    // MARK: Nhận bản từ kho

    /// Kho báo bản mới của hồ sơ (sau lần ghi của chính nháp này, hoặc do việc khác như đọc thẻ, quét trang). Chỉ nhận
    /// khi nháp không có gì chưa gửi; đang gõ dở thì giữ chữ đang gõ, lần ghi tới sẽ đưa nó xuống kho.
    func sync(with stored: LandFormRecord?) {
        guard let stored else { return }
        let incoming = Self.stored(stored)
        guard incoming != base else { return }
        let clean = !isDirty
        base = incoming
        if clean {
            settling = true
            record = incoming
            prepareRows()
            settling = false
        } else {
            scheduleSave()
        }
    }

    /// Hủy sửa: các ô về đúng bản lúc bấm Sửa (không áp luật đổi mẫu hay đổi địa bàn lên bản đó), rồi ghi ngay.
    func revert(to saved: LandFormRecord) async {
        debounce?.cancel()
        debounce = nil
        settling = true
        record = Self.stored(saved)
        prepareRows()
        settling = false
        await flush()
    }

    /// Dòng trống ở cuối bảng và dòng mẫu cho đơn vừa mở / vừa nhận từ kho.
    private func prepareRows() {
        if record.form.template.hasParcelTable {
            record.form.parcels = padded(record.form.parcels)
        }
        if let derived = LandFormParcels.defaults(from: record.form.parcels) {
            defaults = derived
        } else if !LandFormParcels.hasFigures(defaults) && defaults.isBlank {
            var fresh = memory.parcelDefaults
            fresh.address = hamletAddress
            defaults = fresh
        }
    }

    /// Địa chỉ của thôn đã chọn theo địa bàn của đơn; "" khi chưa chọn thôn.
    private var hamletAddress: String {
        guard let locality = record.locality, !record.tidyHamlet.isEmpty else { return "" }
        return locality.address(hamlet: record.hamlet)
    }

    // MARK: Luật khi người dùng sửa

    private func settle(from old: LandFormRecord) {
        settling = true
        defer { settling = false }
        if record.form.template != old.form.template { templateChanged(from: old.form.template) }
        // Đơn đất ở luôn là ONT. Đơn làm trước luật này (đổi từ mẫu nông nghiệp còn "CLN", đơn ba-nin ghi "ONT+CLN") về
        // ONT ở lần sửa kế tiếp, không ghi lại lúc vừa mở; cột nhập và bản in đã đọc mã cố định của mẫu.
        if let code = record.form.template.fixedLandCode, record.form.parcel.landUse != code {
            record.form.parcel.landUse = code
        }
        if record.form.template.hasParcelTable {
            let rows = padded(record.form.parcels)
            if rows != record.form.parcels { record.form.parcels = rows }
        }
        guessHamlet()
    }

    /// Đổi mẫu giữ các ô đã gõ. Mẫu đất ở luôn là ONT (`settle` đặt): sang mẫu đất ở thì mã nông nghiệp đã chọn thôi
    /// dùng, sang mẫu nông nghiệp thì ONT không theo sang. Thửa đã gõ ở mẫu một thửa thành dòng đầu của bảng nhiều thửa
    /// (và ngược lại) khi bên kia còn trống.
    private func templateChanged(from old: LandFormTemplate) {
        let now = record.form.template
        memory.template = now
        if old.fixedLandCode != nil, now.fixedLandCode == nil { record.form.parcel.landUse = "" }
        if now.hasParcelTable, !old.hasParcelTable, record.form.filledParcels.isEmpty,
           LandFormParcels.hasFigures(record.form.parcel) {
            var first = record.form.parcel
            first.id = UUID()
            record.form.parcels = [first]
            if let derived = LandFormParcels.defaults(from: [first]) { defaults = derived }
        } else if !now.hasParcelTable, old.hasParcelTable, !LandFormParcels.hasFigures(record.form.parcel),
                  let first = record.form.filledParcels.first {
            let code = now.fixedLandCode ?? first.landUse
            record.form.parcel = LandParcel(id: record.form.parcel.id, number: first.number, sheet: first.sheet,
                                            address: first.address, area: first.area, landUse: code, term: first.term,
                                            origin: first.origin)
        }
        // Sang mẫu một thửa mà ô địa chỉ thửa còn trống (đơn làm bằng mẫu nhiều thửa ở bản cũ): lấy địa chỉ chung của bảng
        // thửa, bảng chưa có thì địa chỉ của thôn, như đơn mở bằng mẫu một thửa.
        if !now.hasParcelTable, old.hasParcelTable, LandForm.tidy(record.form.parcel.address).isEmpty {
            let shared = LandForm.tidy(defaults.address).isEmpty ? hamletAddress : defaults.address
            if !shared.isEmpty { record.form.parcel.address = shared }
        }
    }

    /// Thôn mặc định khi người dùng chưa chọn: đoán theo địa chỉ thửa đất đã gõ, không thì địa chỉ người kê khai. Dòng
    /// mẫu của bảng thửa không tính: nó chưa phải chữ của đơn, và đơn chưa gõ gì phải còn là đơn trống.
    private func guessHamlet() {
        guard !hamletChosen, record.tidyHamlet.isEmpty, let guess = LandFormCases.guessedHamlet(for: record) else { return }
        record.hamlet = guess
    }

    /// Người dùng chọn thôn của hồ sơ. `fillsAddress` (chọn trong danh sách; đang gõ tên thôn từng chữ thì không): ô Địa
    /// chỉ của người kê khai, ô địa chỉ thửa và dòng mẫu của bảng nhiều thửa lấy địa chỉ của thôn đó khi ô còn trống hoặc
    /// vẫn là địa chỉ của thôn chọn trước, để đổi thôn thì địa chỉ đổi theo. Cả hai kiểu thửa cùng đi theo, dù đơn đang ở
    /// mẫu nào, để đổi mẫu không ra một ô địa chỉ trống hay của thôn cũ. Ô đã gõ một địa chỉ khác giữ nguyên. Thôn chọn
    /// trong danh sách được nhớ: đơn mới của địa bàn này lấy sẵn thôn đó.
    func chooseHamlet(_ hamlet: String, fillsAddress: Bool = true) {
        hamletChosen = true
        if fillsAddress { memory.remember(hamlet: hamlet, for: record.locality) }
        place(hamlet, fillsAddress: fillsAddress && !LandForm.tidy(hamlet).isEmpty, previous: hamletAddress)
    }

    /// Đơn chưa có thôn lấy thôn chọn lần trước ở địa bàn của nó, kèm địa chỉ theo thôn như khi chọn trong danh sách.
    /// `stale`: địa chỉ app đã điền theo thôn của địa bàn trước; ô còn là địa chỉ đó đổi theo thôn mới, hoặc về trống khi
    /// địa bàn này chưa có thôn nào được nhớ.
    private func prefillHamlet(replacing stale: String = "") {
        guard record.tidyHamlet.isEmpty else { return }
        let remembered = memory.hamlet(for: record.locality)
        if remembered != nil { hamletChosen = true }
        guard remembered != nil || !stale.isEmpty else { return }
        place(remembered ?? "", fillsAddress: true, previous: stale)
    }

    /// Đặt thôn của đơn. `fillsAddress`: các ô địa chỉ còn trống hoặc vẫn là `previous` (địa chỉ app điền theo thôn trước)
    /// lấy địa chỉ của thôn mới; thôn mới rỗng thì các ô đó về trống. Ô đã gõ một địa chỉ khác giữ nguyên.
    private func place(_ hamlet: String, fillsAddress: Bool, previous: String) {
        let named = !LandForm.tidy(hamlet).isEmpty
        let address = named ? record.locality?.address(hamlet: hamlet) ?? "" : ""
        let moves = fillsAddress && (!address.isEmpty || !named)
        func follows(_ text: String) -> Bool {
            let text = LandForm.tidy(text)
            return text.isEmpty || text == previous
        }
        var next = record
        next.hamlet = hamlet
        if moves {
            if follows(next.form.address) { next.form.address = address }
            if follows(next.form.parcel.address) { next.form.parcel.address = address }
        }
        record = next
        if moves, follows(defaults.address) { setDefault(\.address, to: address) }
    }

    /// Chọn địa bàn cho đơn (bản chụp của địa bàn lúc này) và nhớ làm địa bàn của đơn kế tiếp. Đơn chưa có thôn (hoặc thôn
    /// không có ở địa bàn mới) lấy thôn chọn lần trước ở địa bàn mới.
    func chooseLocality(_ locality: LandLocality?) {
        if let locality { memory.choose(locality.id) }
        guard record.locality != locality else { return }
        var next = record
        next.locality = locality
        var stale = ""
        // Thôn của địa bàn cũ không còn nghĩa ở địa bàn mới; ô địa chỉ app điền theo thôn đó đổi theo.
        if let locality, !next.tidyHamlet.isEmpty, !locality.hamlets.isEmpty, !locality.hamlets.contains(next.hamlet) {
            stale = hamletAddress
            next.hamlet = ""
            hamletChosen = false
        }
        record = next
        prefillHamlet(replacing: stale)
    }

    // MARK: Bảng nhiều thửa

    var rows: [LandParcel] { record.form.parcels }

    /// Chữ hiện ở một ô của lưới.
    func text(_ parcel: LandParcel, _ column: ParcelCell.Column) -> String {
        switch column {
        case .sheet: return parcel.sheet
        case .number: return parcel.number
        case .area: return parcel.area
        }
    }

    /// Số tờ của dòng gần nhất phía trên, hiện mờ ở ô Tờ còn trống: bỏ trống thì dòng này lấy số tờ đó.
    func sheetAbove(_ id: UUID) -> String {
        guard let index = rows.firstIndex(where: { $0.id == id }), LandForm.tidy(rows[index].sheet).isEmpty else { return "" }
        return rows[..<index].last { !LandForm.tidy($0.sheet).isEmpty }.map { LandForm.tidy($0.sheet) } ?? ""
    }

    private func update(_ id: UUID, _ change: (inout LandParcel) -> Void) {
        guard let index = rows.firstIndex(where: { $0.id == id }) else { return }
        var parcels = rows
        let before = parcels[index]
        change(&parcels[index])
        parcels[index] = settled(parcels[index], from: before)
        record.form.parcels = padded(parcels)
    }

    /// Dòng vừa có chữ đầu tiên thì nhận dòng mẫu; dòng bị xóa hết chữ của riêng nó thì trở lại trống hẳn, để không in ra
    /// một dòng chỉ có địa chỉ chung.
    private func settled(_ parcel: LandParcel, from before: LandParcel) -> LandParcel {
        var row = parcel
        let ownAddress = !row.address.isEmpty && row.address != defaults.address
        let ownOthers = (row.landUse != defaults.landUse && !row.landUse.isEmpty) || (row.term != defaults.term && !row.term.isEmpty)
            || (row.origin != defaults.origin && !row.origin.isEmpty)
        guard LandFormParcels.hasFigures(row) || ownAddress || ownOthers else { return LandParcel(id: row.id) }
        if before.isBlank {
            if row.address.isEmpty { row.address = defaults.address }
            if row.landUse.isEmpty { row.landUse = defaults.landUse }
            if row.term.isEmpty { row.term = defaults.term }
            if row.origin.isEmpty { row.origin = defaults.origin }
        }
        return row
    }

    func setCell(_ id: UUID, _ column: ParcelCell.Column, to text: String) {
        update(id) { row in
            switch column {
            case .sheet: row.sheet = text
            case .number: row.number = text
            case .area: row.area = text
            }
        }
    }

    /// Ô diện tích vừa rời: viết lại theo cách viết số trên đơn ("670.1" → "670,1", "1250" → "1.250"). Không đổi gì thì
    /// không ghi, để khỏi thêm một bước Hoàn tác.
    func tidyArea(_ id: UUID) {
        guard let row = rows.first(where: { $0.id == id }) else { return }
        let tidied = LandForm.areaText(row.area)
        guard tidied != row.area else { return }
        update(id) { $0.area = tidied }
    }

    /// Sửa riêng một ô của một thửa (phần mở rộng của dòng).
    func setField(_ id: UUID, _ field: WritableKeyPath<LandParcel, String>, to text: String) {
        update(id) { $0[keyPath: field] = text }
    }

    /// Đưa địa chỉ riêng của một thửa về lại dòng mẫu.
    func followDefaults(_ id: UUID) {
        update(id) { row in
            row.address = defaults.address
            row.landUse = defaults.landUse
            row.term = defaults.term
            row.origin = defaults.origin
        }
    }

    func removeRow(_ id: UUID) {
        guard let index = rows.firstIndex(where: { $0.id == id }) else { return }
        let removed = rows[index]
        record.form.parcels = padded(rows.filter { $0.id != id })
        guard !removed.isBlank else { return }
        let numbers = [LandForm.tidy(removed.number), LandForm.tidy(removed.sheet)]
        let title = numbers[0].isEmpty ? "Đã bỏ một thửa"
            : "Đã bỏ thửa \(numbers[0])" + (numbers[1].isEmpty ? "" : " tờ \(numbers[1])")
        offerUndo(title) { $0.restoreRow(removed, at: index, title: title) }
    }

    /// Trả lại thửa vừa bỏ về đúng chỗ cũ (các dòng đã sửa sau đó giữ nguyên).
    private func restoreRow(_ parcel: LandParcel, at index: Int, title: String) {
        var parcels = rows.filter { !$0.isBlank }
        guard !parcels.contains(where: { $0.id == parcel.id }) else { return }
        parcels.insert(parcel, at: min(index, parcels.count))
        record.form.parcels = padded(parcels)
        parcelUndo = nil
        // Làm lại (⌘⇧Z) thì bỏ lần nữa.
        registerUndo(title) { $0.removeRow(parcel.id) }
    }

    // MARK: Hoàn tác bỏ thửa, dán thửa

    /// Lần bỏ thửa hay dán thửa gần nhất: bảng hiện dòng "Đã bỏ thửa … · Hoàn tác" ngay dưới vài giây.
    struct ParcelUndo: Identifiable, Equatable {
        let id = UUID()
        let title: String

        static func == (a: ParcelUndo, b: ParcelUndo) -> Bool { a.id == b.id }
    }

    @Published private(set) var parcelUndo: ParcelUndo?
    /// Việc hoàn tác của `parcelUndo`.
    private var pendingUndo: ((LandFormDraft) -> Void)?
    /// Bộ hoàn tác của cửa sổ chứa bảng thửa, để ⌘Z (Sửa › Hoàn tác) cũng hoàn tác được. Bảng thửa gắn vào khi hiện.
    weak var undoManager: UndoManager?

    private func registerUndo(_ title: String, _ action: @escaping (LandFormDraft) -> Void) {
        guard let undoManager else { return }
        undoManager.registerUndo(withTarget: self) { draft in
            guard !draft.isGone else { return }
            action(draft)
        }
        undoManager.setActionName(title)
    }

    private func offerUndo(_ title: String, _ action: @escaping (LandFormDraft) -> Void) {
        registerUndo(title, action)
        pendingUndo = action
        parcelUndo = ParcelUndo(title: title)
    }

    /// Nút Hoàn tác dưới bảng: đi qua bộ hoàn tác của cửa sổ khi việc này nằm trên cùng, để ⌘Z và nút không làm hai lần.
    func undoParcelChange() {
        guard let undo = parcelUndo, let action = pendingUndo else { return }
        if let undoManager, undoManager.canUndo, undoManager.undoActionName == undo.title {
            undoManager.undo()
        } else {
            // Việc khác đã chồng lên trên (gõ chữ…): hoàn tác thẳng, và bỏ các việc cũ của bảng này khỏi ⌘Z để không áp
            // lại bảng cũ đè lên.
            undoManager?.removeAllActions(withTarget: self)
            action(self)
            undoManager?.removeAllActions(withTarget: self)
        }
        if parcelUndo == undo { parcelUndo = nil }
        pendingUndo = nil
    }

    /// Đơn vừa khóa lại (Lưu, Hủy sửa, rời đơn): bỏ các việc hoàn tác của bảng thửa, để ⌘Z không đổi đơn đang khóa.
    func forgetUndo() {
        undoManager?.removeAllActions(withTarget: self)
        parcelUndo = nil
        pendingUndo = nil
    }

    /// Dòng "Đã bỏ thửa … · Hoàn tác" hết hạn. ⌘Z vẫn hoàn tác được.
    func dismissParcelUndo(_ undo: ParcelUndo) {
        guard parcelUndo == undo else { return }
        parcelUndo = nil
        pendingUndo = nil
    }

    /// Đặt lại mẫu và cả bảng thửa (hoàn tác một lần dán), rồi cho làm lại.
    private func restoreTable(template: LandFormTemplate, parcels: [LandParcel], title: String) {
        let before = (record.form.template, record.form.parcels)
        var next = record
        next.form.template = template
        next.form.parcels = parcels
        record = next
        parcelUndo = nil
        registerUndo(title) { $0.restoreTable(template: before.0, parcels: before.1, title: title) }
    }

    /// Sửa một ô của dòng mẫu: mọi thửa đang theo giá trị cũ đổi theo; thửa đã sửa riêng thì giữ. Địa chỉ "Xứ đồng …, <địa
    /// chỉ chung>" của đơn làm từ bản trước đổi phần địa chỉ chung, giữ xứ đồng.
    func setDefault(_ field: WritableKeyPath<LandParcel, String>, to value: String) {
        let old = defaults
        guard old[keyPath: field] != value else { return }
        defaults[keyPath: field] = value
        var parcels = rows
        for index in parcels.indices where !parcels[index].isBlank {
            if field == \LandParcel.address {
                if let place = LandFormParcels.place(of: parcels[index].address, base: old.address) {
                    parcels[index].address = LandFormParcels.address(place: place, base: value)
                }
            } else if parcels[index][keyPath: field] == old[keyPath: field] || parcels[index][keyPath: field].isEmpty {
                parcels[index][keyPath: field] = value
            }
        }
        if parcels != rows { record.form.parcels = parcels }
        memory.parcelDefaults = defaults
    }

    /// Rời một dòng: ô Tờ bỏ trống lấy số tờ của dòng trên (phiếu kê hay ghi "nt").
    func commitRow(_ id: UUID) {
        guard let row = rows.first(where: { $0.id == id }), LandFormParcels.hasFigures(row) else { return }
        let above = sheetAbove(id)
        guard !above.isEmpty else { return }
        update(id) { $0.sheet = above }
    }

    /// Enter ở một ô: xong dòng này, sang ô đầu (cột bên trái nhất, mặc định là Tờ) của dòng kế; dòng trống cuối bảng luôn
    /// có sẵn. Dòng còn trống thì ở yên.
    func submit(_ cell: ParcelCell) -> ParcelCell {
        commitRow(cell.row)
        guard let index = rows.firstIndex(where: { $0.id == cell.row }), !rows[index].isBlank, index + 1 < rows.count else {
            return cell
        }
        return ParcelCell(row: rows[index + 1].id, column: memory.parcelColumns.first ?? .sheet)
    }

    /// Đưa các dòng đọc từ phiếu (gõ nhanh hoặc AI) vào bảng: tờ, thửa, diện tích của dòng, còn địa chỉ, loại đất, thời
    /// hạn, nguồn gốc theo dòng mẫu. `replacing` thì thay các dòng đang có, không thì nối vào cuối. Trả số dòng đã đưa vào.
    @discardableResult
    func insert(_ slip: [ParcelSlipRow], replacing: Bool) -> Int {
        let made: [LandParcel] = slip.compactMap { row in
            let parcel = LandParcel(number: LandForm.tidy(row.number), sheet: LandForm.tidy(row.sheet),
                                    address: defaults.address, area: LandForm.areaText(row.area), landUse: defaults.landUse,
                                    term: defaults.term, origin: defaults.origin)
            return LandFormParcels.hasFigures(parcel) ? parcel : nil
        }
        guard !made.isEmpty else { return 0 }
        var next = record
        if !next.form.template.hasParcelTable { next.form.template = .farmMulti }
        let kept = replacing ? [] : next.form.parcels.filter { !$0.isBlank }
        next.form.parcels = padded(kept + made)
        let before = (record.form.template, record.form.parcels)
        record = next
        // Dán nhầm hồ sơ hay bấm nhầm "Thay các dòng đang có": hoàn tác trả lại bảng cũ.
        let replaced = before.1.filter { !$0.isBlank }.count
        let title = replacing && replaced > 0 ? "Đã thay \(replaced) thửa bằng \(made.count) thửa dán vào" : "Đã thêm \(made.count) thửa"
        offerUndo(title) { $0.restoreTable(template: before.0, parcels: before.1, title: title) }
        return made.count
    }

    // MARK: Ghi xuống kho

    private func scheduleSave() {
        debounce?.cancel()
        debounce = nil
        guard isDirty, !isGone else { return }
        debounce = Task { [weak self] in
            try? await Task.sleep(for: LandFormDrafts.saveDelay)
            guard !Task.isCancelled, let self else { return }
            self.debounce = nil
            await self.flush()
        }
    }

    /// Ghi ngay những gì chưa ghi. Các lần ghi của một nháp nối đuôi nhau, nên gọi lúc đang ghi dở vẫn đúng thứ tự.
    func flush() async {
        debounce?.cancel()
        debounce = nil
        let previous = writing
        let task = Task { [weak self] in
            await previous?.value
            await self?.write()
        }
        writing = task
        await task.value
        if writing == task { writing = nil }
    }

    private func write() async {
        let sending = Self.stored(record)
        guard sending != base, !isGone else { return }
        let model = AppModel.shared
        do {
            let batch = try await model.store.setForm(batchID: batchID, caseID: caseID, form: sending)
            base = sending
            reportedFailure = false
            LandFormCases.adopt(batch, in: model)
        } catch SmartDocError.caseNotFound, SmartDocError.batchNotFound {
            // Hồ sơ đã bị xóa trong lúc còn chữ chưa ghi: không còn nơi nào để ghi.
            isGone = true
        } catch {
            if !reportedFailure { model.alert = AppAlert(title: "Chưa lưu được đơn", message: error.localizedDescription) }
            reportedFailure = true
        }
    }
}

/// Mọi bản nháp đang mở. Gói giao diện chính gọi `LandFormDrafts.flush()` trước khi xuất, in, hay đọc `record.form` của một
/// hồ sơ mà người dùng có thể vừa gõ.
@MainActor
final class LandFormDrafts {
    static let shared = LandFormDrafts()

    /// Nhịp chờ sau lần gõ cuối rồi mới ghi. Test rút ngắn để không phải chờ.
    static var saveDelay: Duration = .milliseconds(700)

    private var drafts: [UUID: LandFormDraft] = [:]
    /// Hồ sơ đang hiện trong cột nhập.
    private(set) var activeID: UUID?
    private var exitObserver: NSObjectProtocol?

    private init() {
        exitObserver = NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil,
                                                              queue: .main) { _ in
            MainActor.assumeIsolated { LandFormDrafts.shared.flushBeforeExit() }
        }
    }

    /// Ghi ngay mọi bản nháp chưa ghi, chờ tới khi kho ghi xong. Gọi trước khi xuất, in, đổi khu.
    static func flush() async { await shared.flushAll() }

    func flushAll() async {
        for draft in Array(drafts.values) { await draft.flush() }
        for (id, draft) in drafts where id != activeID && !draft.isDirty { drafts[id] = nil }
    }

    /// Bản nháp của hồ sơ đang hiện (tạo khi chưa có). Sang hồ sơ khác thì nháp của hồ sơ trước được ghi ngay.
    func draft(batchID: UUID, record: CaseRecord) -> LandFormDraft {
        LandFormCases.watch(AppModel.shared)
        let found = drafts[record.id].flatMap { $0.isGone || $0.batchID != batchID ? nil : $0 }
        let draft = found ?? LandFormDraft(batchID: batchID, record: record)
        drafts[record.id] = draft
        if activeID != record.id {
            let previous = activeID.flatMap { drafts[$0] }
            activeID = record.id
            if let previous { Task { await self.retire(previous) } }
        }
        return draft
    }

    /// Bản nháp đang có của một hồ sơ; nil khi hồ sơ không mở trong cột nhập.
    func existing(_ caseID: UUID) -> LandFormDraft? {
        drafts[caseID].flatMap { $0.isGone ? nil : $0 }
    }

    /// Ghi rồi bỏ bản nháp của hồ sơ không còn hiện. Còn chữ chưa ghi được (lỗi đĩa) thì giữ lại để lần sau ghi tiếp.
    func retire(_ draft: LandFormDraft) async {
        await draft.flush()
        if activeID != draft.caseID, !draft.isDirty, drafts[draft.caseID] === draft { drafts[draft.caseID] = nil }
    }

    /// Cột nhập không còn hiện hồ sơ nào (đổi khu, bỏ chọn): ghi nháp đang mở.
    func deactivate(_ caseID: UUID) {
        guard activeID == caseID else { return }
        activeID = nil
        if let draft = drafts[caseID] { Task { await self.retire(draft) } }
    }

    /// Hồ sơ đã bị xóa: bỏ nháp, không ghi.
    func discard(_ caseID: UUID) {
        drafts[caseID] = nil
        if activeID == caseID { activeID = nil }
    }

    /// Sửa đơn của một hồ sơ từ ngoài ô nhập (điền họ tên đọc từ thẻ, bổ sung mã xã): qua bản nháp nếu hồ sơ đang mở, để
    /// không giẫm lên chữ đang gõ; không thì ghi thẳng xuống kho.
    func edit(batchID: UUID, caseID: UUID, _ change: (inout LandFormRecord) -> Void) async {
        if let draft = existing(caseID) {
            var next = draft.record
            change(&next)
            draft.record = next
            return
        }
        let model = AppModel.shared
        guard let batch = try? await model.store.batch(batchID),
              var form = batch.cases.first(where: { $0.id == caseID })?.form else { return }
        let before = form
        // Đơn chưa gõ gì mà cột nhập chưa mở (họ tên từ thẻ về trước): điền sẵn thôn, địa chỉ, mẫu như cột nhập sẽ làm,
        // vì sau lần ghi này đơn đã có chữ và cột nhập thôi điền sẵn.
        form = LandFormDraft.prefilled(form, memory: LandFormMemory.shared)
        change(&form)
        guard form != before,
              let updated = try? await model.store.setForm(batchID: batchID, caseID: caseID, form: form) else { return }
        LandFormCases.adopt(updated, in: model)
    }

    /// App sắp thoát: ghi nốt chữ chưa ghi, xong mới trả về. Kho chạy ở hàng đợi riêng nên luồng chính chờ được mà không kẹt.
    func flushBeforeExit() {
        let pending = drafts.values.filter { $0.isDirty && !$0.isGone }
            .map { (batchID: $0.batchID, caseID: $0.caseID, form: LandFormDraft.stored($0.record)) }
        guard !pending.isEmpty else { return }
        let store = AppModel.shared.store
        let done = DispatchSemaphore(value: 0)
        Task.detached(priority: .userInitiated) {
            for item in pending { _ = try? await store.setForm(batchID: item.batchID, caseID: item.caseID, form: item.form) }
            done.signal()
        }
        _ = done.wait(timeout: .now() + 3)
    }
}
