import Combine
import Foundation
import SmartDocCore

// Bản nháp của đơn đang mở, như `LandFormDraft` của bản Mac: ô nhập gắn vào bản nháp; bản nháp ghi xuống kho sau khi ngừng
// gõ một nhịp, và ghi ngay khi rời đơn, trước khi in, khi app xuống nền. Kho là nơi giữ đơn: bản nháp chỉ là phần chưa ghi.

/// Ba cột số liệu của bảng nhiều thửa, theo thứ tự trên đơn và trên phiếu kê.
enum FormColumn: Int, CaseIterable, Hashable {
    case sheet, number, area

    var name: String {
        switch self {
        case .sheet: return "Tờ"
        case .number: return "Thửa"
        case .area: return "Diện tích"
        }
    }
}

/// Phép tính của bảng nhiều thửa (như `LandFormParcels` của bản Mac).
enum FormParcels {
    static let placeWord = "Xứ đồng"

    /// Dòng đã có số liệu của thửa (tờ, thửa hoặc diện tích).
    static func hasFigures(_ parcel: LandParcel) -> Bool {
        [parcel.sheet, parcel.number, parcel.area].contains { !LandForm.tidy($0).isEmpty }
    }

    static func address(place: String, base: String) -> String {
        guard !place.isEmpty else { return base }
        let named = "\(placeWord) \(place)"
        return base.isEmpty ? named : "\(named), \(base)"
    }

    /// Phần xứ đồng của một địa chỉ ghép theo `base`; "" khi địa chỉ chính là `base`. Nil khi là địa chỉ riêng của thửa.
    static func place(of address: String, base: String) -> String? {
        if address.isEmpty || address == base { return "" }
        let prefix = placeWord + " "
        guard address.hasPrefix(prefix) else { return nil }
        var rest = String(address.dropFirst(prefix.count))
        if !base.isEmpty {
            let suffix = ", " + base
            guard rest.hasSuffix(suffix) else { return nil }
            rest.removeLast(suffix.count)
        }
        return rest
    }

    private static func baseAddress(of address: String) -> String {
        guard address.hasPrefix(placeWord + " ") else { return address }
        guard let comma = address.range(of: ", ") else { return "" }
        return String(address[comma.upperBound...])
    }

    private static func common(_ values: [String]) -> String {
        var counts: [String: Int] = [:]
        var order: [String] = []
        for value in values where !value.isEmpty {
            if counts[value] == nil { order.append(value) }
            counts[value, default: 0] += 1
        }
        return order.max { counts[$0]! < counts[$1]! } ?? ""
    }

    /// Dòng mẫu suy từ các thửa đang có. Nil khi chưa có thửa.
    static func defaults(from parcels: [LandParcel]) -> LandParcel? {
        let used = parcels.filter(hasFigures)
        guard !used.isEmpty else { return nil }
        return LandParcel(address: common(used.map { baseAddress(of: $0.address) }), landUse: common(used.map(\.landUse)),
                          term: common(used.map(\.term)), origin: common(used.map(\.origin)))
    }

    /// Thửa có ô khác dòng mẫu.
    static func isCustom(_ parcel: LandParcel, defaults: LandParcel) -> Bool {
        guard !parcel.isBlank else { return false }
        return parcel.address != defaults.address || parcel.landUse != defaults.landUse
            || parcel.term != defaults.term || parcel.origin != defaults.origin
    }

    /// Luôn có đúng một dòng trống ở cuối để gõ tiếp, và ít nhất `minimum` dòng.
    static func withTrailingBlank(_ parcels: [LandParcel], minimum: Int = 1) -> [LandParcel] {
        var rows = parcels
        while rows.count > max(minimum, 1), rows[rows.count - 1].isBlank, rows[rows.count - 2].isBlank { rows.removeLast() }
        if rows.last?.isBlank != true { rows.append(LandParcel()) }
        while rows.count < minimum { rows.append(LandParcel()) }
        return rows
    }

    /// Diện tích kiểu Việt Nam thành số; nil khi không phải số.
    static func area(_ text: String) -> Double? {
        var plain = LandForm.tidy(text).replacingOccurrences(of: " ", with: "")
        guard !plain.isEmpty else { return nil }
        if plain.contains(",") {
            plain = plain.replacingOccurrences(of: ".", with: "").replacingOccurrences(of: ",", with: ".")
        } else {
            let parts = plain.split(separator: ".", omittingEmptySubsequences: false)
            if parts.count > 1, parts.dropFirst().allSatisfy({ $0.count == 3 }) { plain = parts.joined() }
        }
        guard plain.allSatisfy({ $0.isASCII && ($0.isNumber || $0 == ".") }), let value = Double(plain) else { return nil }
        return value
    }

    private static let areaFormat: NumberFormatter = {
        let format = NumberFormatter()
        format.locale = Locale(identifier: "vi_VN")
        format.numberStyle = .decimal
        format.maximumFractionDigits = 2
        return format
    }()

    /// "7 thửa · 3.456,7 m²" để đối chiếu với dòng tổng trên phiếu.
    static func summary(_ parcels: [LandParcel]) -> String {
        let used = parcels.filter(hasFigures)
        guard !used.isEmpty else { return "" }
        let areas = used.map { area($0.area) }
        guard !areas.contains(where: { $0 == nil }),
              let total = areaFormat.string(from: NSNumber(value: areas.compactMap { $0 }.reduce(0, +))) else {
            return "\(used.count) thửa"
        }
        return "\(used.count) thửa · \(total) m²"
    }

    /// Thửa còn thiếu số tờ hoặc số thửa.
    static func isIncomplete(_ parcel: LandParcel) -> Bool {
        hasFigures(parcel) && (LandForm.tidy(parcel.sheet).isEmpty || LandForm.tidy(parcel.number).isEmpty)
    }
}

/// Bản nháp của một hồ sơ đơn.
@MainActor
final class FormDraft: ObservableObject {
    let batchID: UUID
    let caseID: UUID

    /// Các ô đang hiện. Chữ ký không nằm ở đây: kho giữ file chữ ký.
    @Published var record: LandFormRecord {
        didSet {
            guard !settling, record != oldValue else { return }
            settle(from: oldValue)
            scheduleSave()
            scheduleMapCheck()
        }
    }
    /// Thửa có ô khác bản đồ (theo `LandParcel.id`; mẫu một thửa là `form.parcel.id`): số, mã của bản đồ để lấy.
    @Published private(set) var mapMarks: [UUID: MapParcelReview] = [:]
    /// Dòng mẫu của bảng nhiều thửa: địa chỉ chung, loại đất, thời hạn, nguồn gốc áp cho mọi dòng.
    @Published private(set) var defaults = LandParcel()

    /// Lần bỏ thửa hay dán thửa gần nhất: bảng hiện dòng "Hoàn tác" vài giây.
    struct ParcelUndo: Identifiable, Equatable {
        let id = UUID()
        let title: String
        static func == (a: ParcelUndo, b: ParcelUndo) -> Bool { a.id == b.id }
    }

    @Published private(set) var parcelUndo: ParcelUndo?
    private var pendingUndo: ((FormDraft) -> Void)?

    private(set) var base: LandFormRecord
    let memory: FormMemory
    private var settling = false
    private var hamletChosen = false
    private var debounce: Task<Void, Never>?
    private var writing: Task<Void, Never>?
    private var reportedFailure = false
    private(set) var isGone = false
    /// Chữ máy điền từ bản đồ lần gần nhất vào từng thửa: còn đúng chữ ấy thì đổi tờ, thửa là tra lại; người dùng sửa thì
    /// thôi.
    private var mapFilled: [UUID: (area: String?, landUse: String?)] = [:]
    private var mapCheck: Task<Void, Never>?
    private var mapWatch: AnyCancellable?

    static let saveDelay: Duration = .milliseconds(700)
    /// Ngừng gõ tờ, thửa bao lâu thì tra bản đồ (như trang Nhập đơn của web).
    static let mapDelay: Duration = .milliseconds(250)

    /// Dạng ghi xuống kho: không kèm chữ ký, bỏ các dòng thửa trống.
    static func stored(_ record: LandFormRecord) -> LandFormRecord {
        var plain = record
        plain.signature = nil
        plain.form.parcels.removeAll(where: \.isBlank)
        return plain
    }

    /// Đơn trống cho hồ sơ mới: mẫu và địa bàn vừa dùng, ngày hôm nay, ONT cho mẫu đất ở, thôn chọn lần trước.
    static func blank(memory: FormMemory) -> LandFormRecord {
        var form = LandForm(template: memory.template)
        form.parcel.landUse = form.template.fixedLandCode ?? ""
        return prefilled(LandFormRecord(form: form, locality: memory.locality), memory: memory)
    }

    /// Những gì app điền sẵn cho đơn chưa gõ gì: địa bàn và mẫu vừa dùng, thôn chọn lần trước, địa chỉ theo thôn.
    static func prefilled(_ record: LandFormRecord, memory: FormMemory) -> LandFormRecord {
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
        if !next.form.template.hasParcelTable, LandForm.tidy(next.form.parcel.address).isEmpty {
            next.form.parcel.address = address
        }
        return next
    }

    init(batchID: UUID, record: CaseRecord, memory: FormMemory) {
        self.batchID = batchID
        caseID = record.id
        self.memory = memory
        let saved = Self.stored(record.form ?? LandFormRecord())
        base = saved
        var opened = saved
        if opened.locality == nil, let remembered = memory.locality {
            opened.locality = remembered
            if opened.form.isBlank {
                opened.form.template = memory.template
                opened.form.parcel.landUse = opened.form.template.fixedLandCode ?? ""
            }
        } else if let filled = memory.completed(opened.locality) {
            opened.locality = filled
        }
        self.record = opened
        settling = true
        prepareRows()
        guessHamlet()
        if saved.isBlank {
            prefillHamlet()
            // Đơn trống làm bằng mẫu nhiều thửa rồi đổi sang mẫu một thửa: ô địa chỉ thửa còn trống dù đã có thôn.
            self.record.fillParcelAddress()
        }
        settling = false
        if isDirty { scheduleSave() }
        // Chỉ mục bản đồ đọc xong hay đổi khi đơn đang mở: tra lại.
        mapWatch = FormMapLookup.shared.$revision.dropFirst().sink { [weak self] _ in self?.scheduleMapCheck(after: .zero) }
        scheduleMapCheck(after: .zero)
    }

    var isDirty: Bool { Self.stored(record) != base }

    private func padded(_ parcels: [LandParcel]) -> [LandParcel] { FormParcels.withTrailingBlank(parcels) }

    // MARK: Nhận bản từ kho

    /// Kho báo bản mới của hồ sơ. Chỉ nhận khi nháp không có gì chưa gửi.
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
            scheduleMapCheck()
        } else {
            scheduleSave()
        }
    }

    /// Hủy sửa: các ô về đúng bản lúc bấm Sửa, rồi ghi ngay.
    func revert(to saved: LandFormRecord) async {
        debounce?.cancel()
        debounce = nil
        settling = true
        record = Self.stored(saved)
        prepareRows()
        settling = false
        mapFilled = [:]
        scheduleMapCheck()
        await flush()
    }

    private func prepareRows() {
        if record.form.template.hasParcelTable {
            record.form.parcels = padded(record.form.parcels)
        }
        if let derived = FormParcels.defaults(from: record.form.parcels) {
            defaults = derived
        } else if !FormParcels.hasFigures(defaults) && defaults.isBlank {
            var fresh = memory.parcelDefaults
            fresh.address = hamletAddress
            defaults = fresh
        }
    }

    private var hamletAddress: String { record.hamletAddress }

    /// Diện tích và số điện thoại viết lại theo cách viết số trên đơn (lúc Lưu, In: ô đang gõ chưa kịp rời).
    func tidyNumbers() {
        var next = record
        next.form.phone = LandForm.phoneText(next.form.phone)
        next.form.parcel.area = LandForm.areaText(next.form.parcel.area)
        for index in next.form.parcels.indices where !next.form.parcels[index].area.isEmpty {
            next.form.parcels[index].area = LandForm.areaText(next.form.parcels[index].area)
        }
        if next != record { record = next }
    }

    // MARK: Luật khi người dùng sửa

    private func settle(from old: LandFormRecord) {
        settling = true
        defer { settling = false }
        if record.form.template != old.form.template { templateChanged(from: old.form.template) }
        if record.form.address != old.form.address { holderAddressChanged(from: old.form.address) }
        if let code = record.form.template.fixedLandCode, record.form.parcel.landUse != code {
            record.form.parcel.landUse = code
        }
        if record.form.template.hasParcelTable {
            let rows = padded(record.form.parcels)
            if rows != record.form.parcels { record.form.parcels = rows }
        }
        record.followSiteAddress(from: old.form.siteAddress)
        guessHamlet()
    }

    private func templateChanged(from old: LandFormTemplate) {
        let now = record.form.template
        memory.template = now
        if old.fixedLandCode != nil, now.fixedLandCode == nil { record.form.parcel.landUse = "" }
        if now.hasParcelTable, !old.hasParcelTable, record.form.filledParcels.isEmpty, FormParcels.hasFigures(record.form.parcel) {
            var first = record.form.parcel
            first.id = UUID()
            record.form.parcels = [first]
            if let derived = FormParcels.defaults(from: [first]) { defaults = derived }
        } else if !now.hasParcelTable, old.hasParcelTable, !FormParcels.hasFigures(record.form.parcel),
                  let first = record.form.filledParcels.first {
            let code = now.fixedLandCode ?? first.landUse
            record.form.parcel = LandParcel(id: record.form.parcel.id, number: first.number, sheet: first.sheet,
                                            address: first.address, area: first.area, landUse: code, term: first.term,
                                            origin: first.origin)
        }
        // Sang NN nhiều thửa mà bảng còn trống: địa chỉ chung lấy địa chỉ thửa đang có; còn địa chỉ thôn cũ thì dòng thửa gõ
        // sau kéo thôn về.
        if now.hasParcelTable, !old.hasParcelTable, record.form.filledParcels.isEmpty,
           !LandForm.tidy(record.form.parcel.address).isEmpty { defaults.address = record.form.parcel.address }
        // Sang Đất ở / NN 1 thửa mà ô Địa chỉ thửa đất còn trống (đơn mới mở bằng mẫu nhiều thửa chỉ điền địa chỉ chung của
        // bảng): lấy địa chỉ chung đó, không có thì Địa chỉ mục 1, rồi địa chỉ của thôn.
        if !now.hasParcelTable, old.hasParcelTable { record.fillParcelAddress(shared: defaults.address) }
    }

    /// Ô Địa chỉ mục 1 vừa đổi (người dùng chốt 14/11/2026: địa chỉ thửa đất "theo Địa chỉ mục 1", có chọn thôn hay không):
    /// ô Địa chỉ thửa đất của mẫu một thửa và địa chỉ chung của bảng nhiều thửa còn trống hay còn đúng chữ cũ của ô mục 1 thì
    /// chép theo; ô đã sửa tay giữ nguyên.
    private func holderAddressChanged(from old: String) {
        record.followHolderAddress(from: old)
        if defaults.address != record.form.address, LandForm.isCopy(defaults.address, of: old) {
            setDefault(\.address, to: record.form.address)
        }
    }

    private func guessHamlet() {
        guard !hamletChosen, record.tidyHamlet.isEmpty, let guess = FormModel.guessedHamlet(for: record) else { return }
        record.hamlet = guess
    }

    /// Người dùng chọn thôn. `fillsAddress` (chọn trong danh sách): ô địa chỉ còn trống hay còn là địa chỉ của thôn trước
    /// lấy địa chỉ của thôn mới. Thôn chọn được nhớ cho đơn mới của địa bàn này.
    func chooseHamlet(_ hamlet: String, fillsAddress: Bool = true) {
        hamletChosen = true
        if fillsAddress { memory.remember(hamlet: hamlet, for: record.locality) }
        place(hamlet, fillsAddress: fillsAddress && !LandForm.tidy(hamlet).isEmpty, previous: hamletAddress)
    }

    private func prefillHamlet(replacing stale: String = "") {
        guard record.tidyHamlet.isEmpty else { return }
        let remembered = memory.hamlet(for: record.locality)
        if remembered != nil { hamletChosen = true }
        guard remembered != nil || !stale.isEmpty else { return }
        place(remembered ?? "", fillsAddress: true, previous: stale)
    }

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
            // Đang ở mẫu nhiều thửa: ô một thửa còn địa chỉ của thôn trước cũng dời, để đổi mẫu không kéo thôn về.
            if !next.form.template.hasParcelTable || !LandForm.tidy(next.form.parcel.address).isEmpty,
               follows(next.form.parcel.address) { next.form.parcel.address = address }
        }
        record = next
        if moves, record.form.template.hasParcelTable, follows(defaults.address) {
            setDefault(\.address, to: address)
        }
    }

    /// Chọn địa bàn cho đơn và nhớ làm địa bàn của đơn kế tiếp.
    func chooseLocality(_ locality: LandLocality?) {
        if let locality { memory.choose(locality.id) }
        guard record.locality != locality else { return }
        var next = record
        next.locality = locality
        var stale = ""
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

    func text(_ parcel: LandParcel, _ column: FormColumn) -> String {
        switch column {
        case .sheet: return parcel.sheet
        case .number: return parcel.number
        case .area: return parcel.area
        }
    }

    /// Số tờ của dòng gần nhất phía trên, hiện mờ ở ô Tờ còn trống.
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

    private func settled(_ parcel: LandParcel, from before: LandParcel) -> LandParcel {
        var row = parcel
        let ownAddress = !row.address.isEmpty && row.address != defaults.address
        let ownOthers = (row.landUse != defaults.landUse && !row.landUse.isEmpty)
            || (row.term != defaults.term && !row.term.isEmpty) || (row.origin != defaults.origin && !row.origin.isEmpty)
        guard FormParcels.hasFigures(row) || ownAddress || ownOthers else { return LandParcel(id: row.id) }
        if before.isBlank {
            if row.address.isEmpty { row.address = defaults.address }
            if row.landUse.isEmpty { row.landUse = defaults.landUse }
            if row.term.isEmpty { row.term = defaults.term }
            if row.origin.isEmpty { row.origin = defaults.origin }
        }
        return row
    }

    func setCell(_ id: UUID, _ column: FormColumn, to text: String) {
        update(id) { row in
            switch column {
            case .sheet: row.sheet = text
            case .number: row.number = text
            case .area: row.area = text
            }
        }
    }

    /// Ô diện tích vừa rời: "670.1" → "670,1", "1250" → "1.250".
    func tidyArea(_ id: UUID) {
        guard let row = rows.first(where: { $0.id == id }) else { return }
        let tidied = LandForm.areaText(row.area)
        guard tidied != row.area else { return }
        update(id) { $0.area = tidied }
    }

    func setField(_ id: UUID, _ field: WritableKeyPath<LandParcel, String>, to text: String) {
        update(id) { $0[keyPath: field] = text }
    }

    /// Đưa thửa về lại dòng mẫu.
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
        offerUndo(title) { $0.restoreRow(removed, at: index) }
    }

    private func restoreRow(_ parcel: LandParcel, at index: Int) {
        var parcels = rows.filter { !$0.isBlank }
        guard !parcels.contains(where: { $0.id == parcel.id }) else { return }
        parcels.insert(parcel, at: min(index, parcels.count))
        record.form.parcels = padded(parcels)
    }

    private func offerUndo(_ title: String, _ action: @escaping (FormDraft) -> Void) {
        pendingUndo = action
        parcelUndo = ParcelUndo(title: title)
    }

    func undoParcelChange() {
        guard parcelUndo != nil, let action = pendingUndo else { return }
        action(self)
        parcelUndo = nil
        pendingUndo = nil
    }

    func dismissParcelUndo(_ undo: ParcelUndo) {
        guard parcelUndo == undo else { return }
        parcelUndo = nil
        pendingUndo = nil
    }

    func forgetUndo() {
        parcelUndo = nil
        pendingUndo = nil
    }

    private func restoreTable(template: LandFormTemplate, parcels: [LandParcel]) {
        var next = record
        next.form.template = template
        next.form.parcels = parcels
        record = next
    }

    /// Sửa một ô của dòng mẫu: mọi thửa đang theo giá trị cũ đổi theo; thửa đã sửa riêng thì giữ.
    func setDefault(_ field: WritableKeyPath<LandParcel, String>, to value: String) {
        let old = defaults
        guard old[keyPath: field] != value else { return }
        defaults[keyPath: field] = value
        var parcels = rows
        for index in parcels.indices where !parcels[index].isBlank {
            if field == \LandParcel.address {
                if let place = FormParcels.place(of: parcels[index].address, base: old.address) {
                    parcels[index].address = FormParcels.address(place: place, base: value)
                }
            } else if parcels[index][keyPath: field] == old[keyPath: field] || parcels[index][keyPath: field].isEmpty {
                parcels[index][keyPath: field] = value
            }
        }
        if parcels != rows { record.form.parcels = parcels }
        memory.parcelDefaults = defaults
    }

    /// Rời một dòng: ô Tờ bỏ trống lấy số tờ của dòng trên.
    func commitRow(_ id: UUID) {
        guard let row = rows.first(where: { $0.id == id }), FormParcels.hasFigures(row) else { return }
        let above = sheetAbove(id)
        guard !above.isEmpty else { return }
        update(id) { $0.sheet = above }
    }

    /// Xong một dòng: dòng kế (dòng trống cuối bảng luôn có). Nil khi dòng này còn trống.
    func rowAfter(_ id: UUID) -> UUID? {
        commitRow(id)
        guard let index = rows.firstIndex(where: { $0.id == id }), !rows[index].isBlank, index + 1 < rows.count else { return nil }
        return rows[index + 1].id
    }

    /// Đưa các dòng đọc từ phiếu (gõ nhanh hoặc AI) vào bảng. `replacing` thì thay các dòng đang có. Trả số dòng đã đưa vào.
    @discardableResult
    func insert(_ slip: [ParcelSlipRow], replacing: Bool) -> Int {
        let made: [LandParcel] = slip.compactMap { row in
            let parcel = LandParcel(number: LandForm.tidy(row.number), sheet: LandForm.tidy(row.sheet),
                                    address: defaults.address, area: LandForm.areaText(row.area), landUse: defaults.landUse,
                                    term: defaults.term, origin: defaults.origin)
            return FormParcels.hasFigures(parcel) ? parcel : nil
        }
        guard !made.isEmpty else { return 0 }
        var next = record
        if !next.form.template.hasParcelTable { next.form.template = .farmMulti }
        let kept = replacing ? [] : next.form.parcels.filter { !$0.isBlank }
        next.form.parcels = padded(kept + made)
        let before = (record.form.template, record.form.parcels)
        record = next
        let replaced = before.1.filter { !$0.isBlank }.count
        let title = replacing && replaced > 0 ? "Đã thay \(replaced) thửa bằng \(made.count) thửa" : "Đã thêm \(made.count) thửa"
        offerUndo(title) { $0.restoreTable(template: before.0, parcels: before.1) }
        return made.count
    }

    // MARK: Tra bản đồ

    /// Tra lại ngay (đơn vừa mở khóa để sửa).
    func recheckMap() { scheduleMapCheck(after: .zero) }

    /// Tờ, thửa vừa đổi (hay chỉ mục bản đồ đổi): tra lại sau một nhịp ngừng gõ.
    private func scheduleMapCheck(after delay: Duration = FormDraft.mapDelay) {
        mapCheck?.cancel()
        mapCheck = Task { [weak self] in
            if delay > .zero { try? await Task.sleep(for: delay) }
            guard !Task.isCancelled, let self else { return }
            await self.checkMap()
        }
    }

    /// Các thửa của đơn và chỗ tra của từng thửa. Bảng nhiều thửa: ô Tờ trống lấy số tờ của dòng trên (như khi rời dòng).
    private func mapQueries() -> [(id: UUID, query: FormMapLookup.Query?)] {
        let locality = record.locality?.name
        guard record.form.template.hasParcelTable else {
            let parcel = record.form.parcel
            return [(parcel.id, FormMapLookup.Query(locality: locality, sheet: parcel.sheet, number: parcel.number))]
        }
        var above = ""
        return rows.filter { !$0.isBlank }.map { row in
            let sheet = LandForm.tidy(row.sheet).isEmpty ? above : row.sheet
            if !LandForm.tidy(row.sheet).isEmpty { above = row.sheet }
            return (row.id, FormMapLookup.Query(locality: locality, sheet: sheet, number: row.number))
        }
    }

    /// Ô diện tích, loại đất còn trống (hay còn đúng chữ máy điền) nhận số của bản đồ khi đơn đang sửa; ô người dùng gõ khác
    /// bản đồ thì đánh dấu. Đơn đang khóa chỉ đánh dấu.
    private func checkMap() async {
        guard !isGone else { return }
        let asked = mapQueries()
        guard let found = await FormMapLookup.shared.facts(asked.compactMap(\.query)), !Task.isCancelled, !isGone else { return }
        // Lúc chờ tra, ô có thể đã đổi: chỉ xét thửa còn đúng tờ, thửa đã tra (lượt tra sau lo phần còn lại).
        let before = Dictionary(asked.map { ($0.id, $0.query) }, uniquingKeysWith: { a, _ in a })
        let current = Dictionary(mapQueries().filter { item in before[item.id].map { $0 == item.query } ?? false }
            .map { ($0.id, $0.query) }, uniquingKeysWith: { a, _ in a })
        let fills = FormModel.shared.isEditing(caseID)
        let template = record.form.template
        let codes = Set(LandUseCatalog.codes(for: template).map(\.code))
        var next = record
        var marks: [UUID: MapParcelReview] = [:]

        func review(_ parcel: inout LandParcel, follows: Bool, fallback: String) {
            guard let query = current[parcel.id] else {
                if let kept = mapMarks[parcel.id] { marks[parcel.id] = kept }
                return
            }
            let filled = mapFilled[parcel.id]
            let result = MapParcelLookup.review(
                area: parcel.area, landUse: parcel.landUse, facts: query.flatMap { found[$0] },
                filledArea: filled?.area, filledLandUse: filled?.landUse, landUseFollows: follows, fallbackLandUse: fallback,
                fixedLandUse: template.fixedLandCode, allowedCodes: codes)
            if result.flagged { marks[parcel.id] = MapParcelReview(mapArea: result.mapArea, mapLandUse: result.mapLandUse) }
            guard fills, result.changes else { return }
            var memo = filled ?? (nil, nil)
            if let area = result.area {
                parcel.area = area
                memo.area = area.isEmpty ? nil : area
            }
            if let code = result.landUse {
                parcel.landUse = code
                memo.landUse = code == fallback ? nil : code
            }
            mapFilled[parcel.id] = memo.area == nil && memo.landUse == nil ? nil : memo
        }

        if template.hasParcelTable {
            for index in next.form.parcels.indices where !next.form.parcels[index].isBlank {
                let follows = !defaults.landUse.isEmpty && next.form.parcels[index].landUse == defaults.landUse
                review(&next.form.parcels[index], follows: follows, fallback: defaults.landUse)
            }
        } else {
            review(&next.form.parcel, follows: false, fallback: "")
        }
        if marks != mapMarks { mapMarks = marks }
        if next != record { record = next }
    }

    /// Lấy số / mã của bản đồ cho ô đang đánh dấu.
    func takeMapValue(_ id: UUID, landUse: Bool) {
        guard let mark = mapMarks[id], let value = landUse ? mark.mapLandUse : mark.mapArea else { return }
        var memo = mapFilled[id] ?? (nil, nil)
        if landUse { memo.landUse = value } else { memo.area = value }
        mapFilled[id] = memo
        var cleared = mark
        if landUse { cleared.mapLandUse = nil } else { cleared.mapArea = nil }
        mapMarks[id] = cleared.flagged ? cleared : nil
        var next = record
        if !next.form.template.hasParcelTable, next.form.parcel.id == id {
            if landUse { next.form.parcel.landUse = value } else { next.form.parcel.area = value }
        } else if let index = next.form.parcels.firstIndex(where: { $0.id == id }) {
            if landUse { next.form.parcels[index].landUse = value } else { next.form.parcels[index].area = value }
        }
        record = next
    }

    // MARK: Ghi xuống kho

    private func scheduleSave() {
        debounce?.cancel()
        debounce = nil
        guard isDirty, !isGone else { return }
        debounce = Task { [weak self] in
            try? await Task.sleep(for: FormDraft.saveDelay)
            guard !Task.isCancelled, let self else { return }
            self.debounce = nil
            await self.flush()
        }
    }

    /// Ghi ngay những gì chưa ghi. Các lần ghi nối đuôi nhau.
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
        let phone = PhoneModel.shared
        do {
            let batch = try await phone.store.setForm(batchID: batchID, caseID: caseID, form: sending)
            base = sending
            reportedFailure = false
            FormModel.shared.adopt(batch)
        } catch SmartDocError.caseNotFound, SmartDocError.batchNotFound {
            isGone = true
        } catch {
            if !reportedFailure { phone.say("Chưa lưu được đơn. \(error.localizedDescription)", tone: .problem) }
            reportedFailure = true
        }
    }
}
