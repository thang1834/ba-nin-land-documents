import Foundation

/// Mọi thứ để tra cứu bản đồ của một thư mục gốc: danh mục file, các tờ đã dựng thửa, tờ đọc lỗi, sổ cấp giấy.
///
/// Tra theo tờ/thửa ("100/25", "100 25", "tờ 100 thửa 25", "t100 t25", "tờ 100", "thửa 25", "25"), theo seri GCN
/// ("DA 335796", "da335796") và theo tên chủ (có dấu hay không, một phần tên, "van tuan"). Dòng sổ và thửa trên bản đồ
/// cùng xã + tờ + thửa gộp thành một kết quả.
///
/// Bảng tra (thửa theo tờ, tên đã bỏ dấu) dựng một lần ở lần tìm đầu rồi dùng lại; `MapIndexer` dựng sẵn trước khi trả.
public struct MapSearchIndex: Sendable, Codable {
    public var files: [MapSheetFile] { didSet { box = LookupBox() } }
    /// Theo `MapSheetFile.id`.
    public var sheets: [String: CadastralSheetIndex] { didSet { box = LookupBox() } }
    /// Tờ đọc lỗi: id → lý do. Sổ Excel đọc lỗi cũng ghi ở đây, khoá là tên file Excel ("Cẩm Lý.xlsx"); không mở được
    /// thư mục gốc thì khoá là "".
    public var failures: [String: String]
    public var registers: [ParcelRegisterEntry] { didSet { box = LookupBox() } }

    private var box = LookupBox()

    private enum CodingKeys: String, CodingKey {
        case files, sheets, failures, registers
    }

    public init(files: [MapSheetFile] = [], sheets: [String: CadastralSheetIndex] = [:], failures: [String: String] = [:],
                registers: [ParcelRegisterEntry] = []) {
        self.files = files
        self.sheets = sheets
        self.failures = failures
        self.registers = registers
    }

    /// Thửa trên bản đồ: tờ chính (file nằm thẳng trong thư mục xã) trước, rồi file sửa sau cùng. Tờ chính không có thửa
    /// này thì lấy ở file khác cùng số tờ.
    public func parcel(commune: String, sheet: Int, number: Int) -> (MapSheetFile, CadastralParcel)? {
        let lookup = self.lookup
        guard let group = lookup.groupIndex[Lookup.GroupKey(commune: MapText.communeKey(commune), sheet: sheet)],
              let ref = lookup.find(number, in: group) else { return nil }
        return place(ref)
    }

    /// Kết quả theo thứ tự: khớp tờ/thửa chính xác, rồi seri, rồi tên (khớp đầu tên trước). Có `commune` thì số trần
    /// ("25") là thửa 25 ở mọi tờ của xã đó và tờ/thửa chỉ tìm trong xã đó; seri và tên vẫn tìm mọi xã, xã đang chọn trước.
    ///
    /// Có `merged` (cách xem tờ 2 cấp): số tờ gõ vào là số tờ 2 cấp ("140/5" là thửa 5 tờ 11 Vũ Xá cũ, tìm trong cả xã mới
    /// dù đang chọn xã nào), kết quả ghi số tờ 2 cấp kèm nguồn.
    public func search(_ query: String, commune: String? = nil, limit: Int = 200, merged: MapMergedCatalog? = nil) -> [MapSearchHit] {
        guard limit > 0 else { return [] }
        let lookup = self.lookup
        let selected = commune.map(MapText.communeKey).flatMap { $0.isEmpty ? nil : $0 }
        var found = Candidates(lookup: lookup, selected: selected.map { lookup.communeOrder[$0] ?? -1 })
        let communes = selected.map { [$0] } ?? lookup.communes

        switch MapQuery(query) {
        case .empty:
            return []
        case .place(let sheet?, nil):
            if let merged { mergedSheetFiles(sheet, merged, into: &found) } else { sheetFiles(sheet, communes: communes, into: &found) }
        case .place(let sheet, let parcel?):
            if let merged, let sheet {
                // Bộ của lớp chính trước: hạng theo thứ tự bộ, không theo tên thư mục.
                for (rank, place) in merged.places(of: sheet).enumerated() {
                    places(sheet: place.sheet, parcel: parcel, communes: [place.commune], rank: rank, into: &found)
                }
            } else {
                places(sheet: sheet, parcel: parcel, communes: communes, rank: 0, into: &found)
            }
        case .place(nil, nil):
            return []
        case .bare(let number, let digits):
            // Tờ cùng số đứng trên cùng, rồi thửa cùng số ở mọi tờ của xã đang chọn.
            if let merged { mergedSheetFiles(number, merged, into: &found) } else { sheetFiles(number, communes: communes, into: &found) }
            if selected != nil { places(sheet: nil, parcel: number, communes: communes, rank: 1, into: &found) }
            if digits.count >= 6 {
                for (i, key) in lookup.registerSerials.enumerated() where key?.digits == digits {
                    registerRows(i, tier: 1, rank: 0, into: &found)
                }
            }
        case .serial(let compact):
            for (i, key) in lookup.registerSerials.enumerated() where key?.compact == compact {
                registerRows(i, tier: 1, rank: 0, into: &found)
            }
        case .name(let terms):
            names(terms, keep: { _ in true }, into: &found)
        case .nameAndPlace(let terms, let sheet, let parcel, let either):
            // "thực 73": tên, chỉ giữ thửa ở tờ 73 hay thửa số 73; có từ khoá thì đúng vai. Tờ 2 cấp: so theo số tờ 2 cấp.
            names(terms, keep: { key in
                var keySheet = key.sheet
                if let merged, keySheet != Int.max, lookup.communes.indices.contains(key.commune) {
                    keySheet = merged.number(commune: lookup.communes[key.commune], sheet: keySheet) ?? keySheet
                }
                return (sheet == nil || keySheet == sheet!) && (parcel == nil || key.parcel == parcel!)
                    && (either == nil || keySheet == either! || key.parcel == either!)
            }, into: &found)
        case .area(let value, let decimals):
            areas(value, decimals: decimals, communes: communes, into: &found)
        }

        // Dựng kết quả chỉ cho những mục được giữ: tìm một chữ phổ biến có thể khớp hàng trăm nghìn tên.
        found.items.sort { $0.key < $1.key }
        var seen: Set<Source> = []
        var hits: [MapSearchHit] = []
        for item in found.items where seen.insert(item.source).inserted {
            hits.append(hit(item))
            if hits.count == limit { break }
        }
        return merged.map { merged in hits.map(merged.relabel) } ?? hits
    }

    /// Dựng sẵn bảng tra để lần tìm đầu không phải chờ.
    func prepareSearch() {
        _ = lookup
    }

    // MARK: - Tìm theo tờ, thửa, seri, tên

    /// Một kết quả trước khi dựng chữ: cái gì (để bỏ trùng) và xếp ở đâu.
    private enum Source: Hashable {
        /// Cả tờ: chỉ số file.
        case sheet(Int)
        /// Thửa trên bản đồ không có dòng sổ: file, thửa.
        case parcel(Int32, Int32)
        /// Một thửa của dòng sổ (nil khi dòng không ghi thửa), kèm thửa trên bản đồ nếu thấy.
        case register(Int, Int?)
    }

    private struct Candidate {
        var key: SortKey
        var source: Source
        var ref: Lookup.Ref?
    }

    private struct Candidates {
        let lookup: Lookup
        /// Thứ tự của xã đang chọn; -1 khi xã chọn không có trong danh mục.
        let selected: Int?
        var items: [Candidate] = []

        mutating func add(_ source: Source, ref: Lookup.Ref?, commune: Int, tier: Int, rank: Int, sheet: Int?, parcel: Int?,
                          order: Int) {
            let other = selected == nil || selected == commune ? 0 : 1
            items.append(Candidate(key: SortKey(tier: tier, rank: rank, otherCommune: other, commune: commune,
                                                sheet: sheet ?? Int.max, parcel: parcel ?? Int.max, order: order),
                                   source: source, ref: ref))
        }
    }

    private struct SortKey: Comparable {
        var tier: Int
        var rank: Int
        var otherCommune: Int
        var commune: Int
        var sheet: Int
        var parcel: Int
        var order: Int

        static func < (a: SortKey, b: SortKey) -> Bool {
            if a.tier != b.tier { return a.tier < b.tier }
            if a.rank != b.rank { return a.rank < b.rank }
            if a.otherCommune != b.otherCommune { return a.otherCommune < b.otherCommune }
            if a.commune != b.commune { return a.commune < b.commune }
            if a.sheet != b.sheet { return a.sheet < b.sheet }
            if a.parcel != b.parcel { return a.parcel < b.parcel }
            return a.order < b.order
        }
    }

    /// Thửa `parcel` của tờ `sheet` (nil là mọi tờ) trong các xã `communes`, kể cả dòng sổ chưa thấy trên bản đồ.
    private func places(sheet: Int?, parcel: Int, communes: [String], rank: Int, into found: inout Candidates) {
        let lookup = found.lookup
        for commune in communes {
            var groups = lookup.communeGroups[commune] ?? []
            if let sheet { groups = groups.filter { lookup.groups[$0].key.sheet == sheet } }
            var matched: Set<Int> = []
            for group in groups {
                guard let ref = lookup.find(parcel, in: group) else { continue }
                matched.formUnion(mapParcel(ref, group: group, tier: 0, rank: rank, into: &found))
            }
            for (i, entry) in registers.enumerated() where !matched.contains(i) && lookup.registerCommunes[i] == commune
                && entry.parcels.contains(parcel) && (sheet == nil || entry.sheet == sheet) {
                found.add(.register(i, parcel), ref: nil, commune: lookup.registerCommuneIndex[i], tier: 0, rank: rank,
                          sheet: entry.sheet, parcel: parcel, order: lookup.files.count + i)
            }
        }
    }

    /// Các file của tờ `sheet`: file ưu tiên trước.
    private func sheetFiles(_ sheet: Int, communes: [String], into found: inout Candidates) {
        let lookup = found.lookup
        for commune in communes {
            for (order, at) in (lookup.sheetFiles[Lookup.GroupKey(commune: commune, sheet: sheet)] ?? []).enumerated() {
                found.add(.sheet(at), ref: nil, commune: lookup.communeOrder[commune] ?? Int.max, tier: 0, rank: 0, sheet: sheet,
                          parcel: -1, order: order)
            }
        }
    }

    /// Các bản vẽ của tờ 2 cấp `number`: lớp chính trước, như danh sách tờ 2 cấp.
    private func mergedSheetFiles(_ number: Int, _ merged: MapMergedCatalog, into found: inout Candidates) {
        let lookup = found.lookup
        guard let sheet = merged.sheet(number: number) else { return }
        // Mọi bản vẽ mang xã của lớp chính: xếp theo thứ tự bộ, không theo tên thư mục ("Đan hội-NN" đứng trước "Đan Hội-Ở").
        let commune = lookup.communeOrder[MapText.communeKey(sheet.main.file.commune)] ?? Int.max
        for (order, source) in sheet.sources.enumerated() {
            guard let at = lookup.fileIndex[source.file.id] else { continue }
            found.add(.sheet(at), ref: nil, commune: commune, tier: 0, rank: 0, sheet: number, parcel: -1, order: order)
        }
    }

    /// Một thửa trên bản đồ: gộp với từng dòng sổ của thửa đó, không có dòng nào thì đứng riêng. Trả các dòng sổ đã gộp.
    @discardableResult
    private func mapParcel(_ ref: Lookup.Ref, group: Int, tier: Int, rank: Int, into found: inout Candidates) -> [Int] {
        let lookup = found.lookup
        let key = lookup.groups[group].key
        let number = Int(ref.number)
        let rows = lookup.registersByParcel[Lookup.ParcelKey(commune: key.commune, sheet: key.sheet, number: number)] ?? []
        for i in rows {
            found.add(.register(i, number), ref: ref, commune: lookup.groups[group].commune, tier: tier, rank: rank,
                      sheet: key.sheet, parcel: number, order: lookup.files.count + i)
        }
        if rows.isEmpty {
            found.add(.parcel(ref.file, ref.parcel), ref: ref, commune: lookup.groups[group].commune, tier: tier, rank: rank,
                      sheet: key.sheet, parcel: number, order: Int(ref.file))
        }
        return rows
    }

    /// Một dòng sổ: mỗi thửa của dòng một kết quả, ghép với thửa trên bản đồ nếu thấy.
    private func registerRows(_ i: Int, tier: Int, rank: Int, into found: inout Candidates) {
        let lookup = found.lookup
        let entry = registers[i]
        let commune = lookup.registerCommuneIndex[i]
        let numbers: [Int?] = entry.parcels.isEmpty ? [nil] : entry.parcels
        for number in numbers {
            var ref: Lookup.Ref?
            if let number, let sheet = entry.sheet,
               let group = lookup.groupIndex[Lookup.GroupKey(commune: lookup.registerCommunes[i], sheet: sheet)] {
                ref = lookup.find(number, in: group)
            }
            found.add(.register(i, number), ref: ref, commune: commune, tier: tier, rank: rank, sheet: entry.sheet,
                      parcel: number, order: lookup.files.count + i)
        }
    }

    /// Bậc của kết quả gần giống, sau mọi bậc khớp đúng.
    private static let approximateTier = 3

    /// Tên khớp `terms` (tên chủ trên bản đồ và hộ trong sổ), chỉ giữ kết quả `keep` nhận. Không tên nào khớp đúng thì đưa
    /// tên gần giống, sai một chữ cái ("Phan" với "Phạm"): bản đồ hay ghi sai dấu, người tra cũng hay nhớ lệch họ; trả rỗng
    /// thì người dùng tưởng ô tìm hỏng.
    private func names(_ terms: [[UInt8]], keep: (SortKey) -> Bool, into found: inout Candidates) {
        let lookup = found.lookup
        let joined = Array(terms.joined())
        var pass = Candidates(lookup: lookup, selected: found.selected)
        func add(_ entry: Int, tier: Int, rank: Int) {
            switch lookup.nameOwners[entry] {
            case .register(let i):
                registerRows(i, tier: tier, rank: rank, into: &pass)
            case .parcel(let group, let at):
                mapParcel(lookup.groups[group].refs[at], group: group, tier: tier, rank: rank, into: &pass)
            }
        }
        for entry in lookup.names.indices {
            guard let rank = lookup.names.rank(entry, terms: terms, joined: joined) else { continue }
            add(entry, tier: 2, rank: rank)
        }
        pass.items.removeAll { !keep($0.key) }
        if pass.items.isEmpty {
            for entry in lookup.names.indices {
                guard let rank = lookup.names.fuzzyRank(entry, terms: terms) else { continue }
                add(entry, tier: Self.approximateTier, rank: rank)
            }
            pass.items.removeAll { !keep($0.key) }
        }
        found.items += pass.items
    }

    /// Thửa có diện tích ghi trên nhãn (hạng 0) hay tính theo ranh (hạng 1) bằng `value` khi làm tròn tới `decimals` chữ số
    /// lẻ đã gõ: "1240,8" ra thửa ghi 1240,8 m²; "300 m2" ra thửa 300 m² (299,6 tính theo ranh cũng ra).
    private func areas(_ value: Double, decimals: Int, communes: [String], into found: inout Candidates) {
        let lookup = found.lookup
        let scale = pow(10, Double(min(decimals, 2)))
        let wanted = (value * scale).rounded()
        func same(_ area: Double?) -> Bool { area.map { ($0 * scale).rounded() == wanted } ?? false }
        for commune in communes {
            for group in lookup.communeGroups[commune] ?? [] {
                for ref in lookup.groups[group].refs {
                    let (_, parcel) = place(ref)
                    if same(parcel.area) {
                        mapParcel(ref, group: group, tier: 1, rank: 0, into: &found)
                    } else if parcel.area == nil || decimals == 0, same(parcel.ringArea) {
                        mapParcel(ref, group: group, tier: 1, rank: 1, into: &found)
                    }
                }
            }
        }
    }

    private func hit(_ item: Candidate) -> MapSearchHit {
        var hit = exactHit(item)
        hit.approximate = item.key.tier == Self.approximateTier
        return hit
    }

    private func exactHit(_ item: Candidate) -> MapSearchHit {
        switch item.source {
        case .sheet(let at):
            let file = files[at]
            let place = [file.commune, file.folder].filter { !$0.isEmpty }.joined(separator: " › ")
            let subtitle = [place, file.title].filter { !$0.isEmpty }.joined(separator: " · ")
            return MapSearchHit(id: "s:\(file.id)", file: file, parcel: nil, register: nil,
                                title: file.sheet.map { "Tờ \($0)" } ?? file.title, subtitle: subtitle)
        case .parcel(_, let at):
            let (file, parcel) = place(item.ref!)
            return makeHit(id: "p:\(file.id)#\(at)", file: file, parcel: parcel, register: nil, number: parcel.number)
        case .register(let i, let number):
            let entry = registers[i]
            let placed = item.ref.map(place)
            return makeHit(id: "r:\(entry.commune)/\(entry.hamlet)#\(entry.row):\(number ?? 0)", file: placed?.0,
                           parcel: placed?.1, register: entry, number: number)
        }
    }

    private func place(_ ref: Lookup.Ref) -> (MapSheetFile, CadastralParcel) {
        let file = files[Int(ref.file)]
        return (file, sheets[file.id]!.parcels[Int(ref.parcel)])
    }

    private func makeHit(id: String, file: MapSheetFile?, parcel: CadastralParcel?, register: ParcelRegisterEntry?,
                         number: Int?) -> MapSearchHit {
        let sheet = file?.sheet ?? register?.sheet
        var title = [sheet.map { "Tờ \($0)" }, number.map { "Thửa \($0)" }].compactMap { $0 }.joined(separator: " · ")
        var owner = register.map(\.holder).flatMap { $0.isEmpty ? nil : $0 } ?? parcel?.owner
        var extra: String?
        if title.isEmpty {
            // Dòng sổ không ghi tờ, thửa: tên hộ làm dòng chính, thôn ở dòng phụ.
            title = owner ?? file?.title ?? ""
            owner = nil
            extra = register?.hamlet
        }
        var area: String?
        if let value = parcel?.area {
            area = "\(Self.format(area: value)) m²"
        } else if let value = parcel?.ringArea {
            area = "≈ \(Self.format(area: value)) m²"
        }
        let subtitle = [owner, area, parcel?.landUse, register?.serial, extra]
            .compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
        return MapSearchHit(id: id, file: file, parcel: parcel, register: register, title: title, subtitle: subtitle)
    }

    /// "245,6", "1.245,65", "300": tối đa hai chữ số thập phân, dấu phẩy thập phân, dấu chấm nhóm nghìn.
    static func format(area: Double) -> String {
        guard area.isFinite else { return "?" }
        let cents = Int64((abs(area) * 100).rounded())
        var whole = String(cents / 100)
        var groups: [Substring] = []
        while whole.count > 3 {
            groups.insert(whole.suffix(3), at: 0)
            whole.removeLast(3)
        }
        groups.insert(Substring(whole), at: 0)
        var text = (area < 0 && cents > 0 ? "-" : "") + groups.joined(separator: ".")
        var fraction = String(format: "%02d", cents % 100)
        while fraction.hasSuffix("0") { fraction.removeLast() }
        if !fraction.isEmpty { text += "," + fraction }
        return text
    }

    // MARK: - Bảng tra

    private var lookup: Lookup {
        box.get { Lookup(self) }
    }

    final class LookupBox: @unchecked Sendable {
        private let lock = NSLock()
        private var value: Lookup?

        func get(_ build: () -> Lookup) -> Lookup {
            lock.lock()
            defer { lock.unlock() }
            if let value { return value }
            let built = build()
            value = built
            return built
        }
    }

    struct Lookup: Sendable {
        struct GroupKey: Hashable, Sendable {
            var commune: String
            var sheet: Int
        }

        struct ParcelKey: Hashable, Sendable {
            var commune: String
            var sheet: Int
            var number: Int
        }

        /// Một thửa trên bản đồ: số thửa, file (chỉ số trong `files`), thửa (chỉ số trong tờ).
        struct Ref: Sendable {
            var number: Int32
            var file: Int32
            var parcel: Int32
        }

        /// Các thửa của một tờ (xã + số tờ), gộp mọi file cùng số tờ theo thứ tự ưu tiên: mỗi số thửa lấy ở file ưu tiên
        /// nhất có nó. Sắp theo số thửa để tìm nhị phân.
        struct Group: Sendable {
            var key: GroupKey
            /// Thứ tự của xã trong `communes`.
            var commune: Int
            var refs: [Ref]
        }

        struct SerialKey: Sendable {
            /// Chữ hoa liền số, đã bỏ dấu: "DA335796".
            var compact: String
            var digits: String
        }

        enum NameOwner: Sendable {
            case register(Int)
            case parcel(group: Int, ref: Int)
        }

        let files: [MapSheetFile]
        /// Xã theo thứ tự danh mục, rồi xã chỉ có trong sổ.
        var communes: [String] = []
        var communeOrder: [String: Int] = [:]
        /// Mọi file có số tờ, kể cả tờ đọc lỗi, theo thứ tự ưu tiên.
        var sheetFiles: [GroupKey: [Int]] = [:]
        /// `MapSheetFile.id` → chỉ số trong `files`.
        var fileIndex: [String: Int] = [:]
        var groups: [Group] = []
        var groupIndex: [GroupKey: Int] = [:]
        /// Theo xã, sắp theo số tờ.
        var communeGroups: [String: [Int]] = [:]
        var registerCommunes: [String] = []
        var registerCommuneIndex: [Int] = []
        var registerSerials: [SerialKey?] = []
        var registersByParcel: [ParcelKey: [Int]] = [:]
        var names = MapNameTable()
        var nameOwners: [NameOwner] = []

        init(_ index: MapSearchIndex) {
            files = index.files
            func addCommune(_ key: String) {
                if communeOrder[key] == nil {
                    communeOrder[key] = communes.count
                    communes.append(key)
                }
            }
            for (i, file) in files.enumerated() {
                fileIndex[file.id] = i
                let commune = MapText.communeKey(file.commune)
                addCommune(commune)
                if let sheet = file.sheet { sheetFiles[GroupKey(commune: commune, sheet: sheet), default: []].append(i) }
            }
            // Tờ chính trước, rồi file sửa sau cùng, rồi theo đường dẫn.
            for (key, list) in sheetFiles {
                sheetFiles[key] = list.sorted { a, b in
                    let x = files[a], y = files[b]
                    if x.folder.isEmpty != y.folder.isEmpty { return x.folder.isEmpty }
                    if x.modified != y.modified { return x.modified > y.modified }
                    return x.relativePath < y.relativePath
                }
            }
            for key in sheetFiles.keys.sorted(by: { ($0.commune, $0.sheet) < ($1.commune, $1.sheet) }) {
                var seen: Set<Int> = []
                var refs: [Ref] = []
                for at in sheetFiles[key]! {
                    guard let sheet = index.sheets[files[at].id] else { continue }
                    for (k, parcel) in sheet.parcels.enumerated() where seen.insert(parcel.number).inserted {
                        refs.append(Ref(number: Int32(clamping: parcel.number), file: Int32(at), parcel: Int32(k)))
                    }
                }
                guard !refs.isEmpty else { continue }
                refs.sort { $0.number < $1.number }
                groupIndex[key] = groups.count
                communeGroups[key.commune, default: []].append(groups.count)
                groups.append(Group(key: key, commune: communeOrder[key.commune]!, refs: refs))
            }

            for entry in index.registers {
                let commune = MapText.communeKey(entry.commune)
                addCommune(commune)
                registerCommunes.append(commune)
                registerCommuneIndex.append(communeOrder[commune]!)
                registerSerials.append(entry.serial.flatMap(Self.serialKey))
            }
            for (i, entry) in index.registers.enumerated() {
                if let sheet = entry.sheet {
                    for number in entry.parcels {
                        registersByParcel[ParcelKey(commune: registerCommunes[i], sheet: sheet, number: number), default: []].append(i)
                    }
                }
                // Mỗi người một tên: tìm "Phan Trung" không được khớp "Phần" của người này với "Trung" của người kia.
                for person in Self.people(entry.holder) {
                    if names.append(person) { nameOwners.append(.register(i)) }
                }
            }
            for (g, group) in groups.enumerated() {
                for (k, ref) in group.refs.enumerated() {
                    guard let owner = index.sheets[files[Int(ref.file)].id]?.parcels[Int(ref.parcel)].owner else { continue }
                    for person in Self.people(owner) {
                        if names.append(person) { nameOwners.append(.parcel(group: g, ref: k)) }
                    }
                }
            }
        }

        /// Các tên trong một ô chủ: bộ dựng thửa nối vợ chồng bằng ", ", sổ có khi ghi "A; B".
        static func people(_ text: String) -> [String] {
            text.split(whereSeparator: { $0 == "," || $0 == ";" }).map { $0.trimmingCharacters(in: .whitespaces) }
                .filter { !$0.isEmpty }
        }

        func find(_ number: Int, in group: Int) -> Ref? {
            let refs = groups[group].refs
            var low = 0, high = refs.count
            while low < high {
                let mid = (low + high) / 2
                if Int(refs[mid].number) < number { low = mid + 1 } else { high = mid }
            }
            return low < refs.count && Int(refs[low].number) == number ? refs[low] : nil
        }

        /// "DA 335796", "da-335796" → "DA335796"; nil khi không có chữ số.
        static func serialKey(_ text: String) -> SerialKey? {
            let folded = MapText.fold(text).uppercased()
            let compact = String(String.UnicodeScalarView(folded.unicodeScalars.filter(CharacterSet.alphanumerics.contains)))
            let digits = String(compact.filter(\.isNumber))
            return digits.isEmpty ? nil : SerialKey(compact: compact, digits: digits)
        }
    }
}

/// Câu tìm đã phân loại.
enum MapQuery: Equatable {
    case empty
    /// Tờ và/hoặc thửa có từ khoá hay đủ hai số: "100/25", "tờ 100", "thửa 25".
    case place(sheet: Int?, parcel: Int?)
    /// Một số trần: "25".
    case bare(Int, digits: String)
    /// Seri: chữ hoa liền số, "DA335796".
    case serial(String)
    /// Các chữ của tên, đã bỏ dấu.
    case name([[UInt8]])
    /// Tên kèm số: "thực 73", "Phạm Trung Thực tờ 73", "nguyen van a thua 12". Số có từ khoá tờ/thửa thì đúng vai; số
    /// không từ khoá là tờ hay thửa đều được (`either`).
    case nameAndPlace([[UInt8]], sheet: Int?, parcel: Int?, either: Int?)
    /// Diện tích: số có phần lẻ ("1240,8", "1240.8", "1.240,8") hoặc kèm "m2"/"m²" ("300 m2"). `decimals`: số chữ số lẻ đã gõ.
    case area(Double, decimals: Int)

    private static let serialPattern = try! NSRegularExpression(pattern: #"^[a-z]{1,2}[\s.:-]*\d{6,8}$"#)

    init(_ query: String) {
        let folded = MapText.fold(query.precomposedStringWithCanonicalMapping).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !folded.isEmpty else { self = .empty; return }
        if Self.serialPattern.firstMatch(in: folded, range: NSRange(folded.startIndex..., in: folded)) != nil {
            self = .serial(String(folded.uppercased().unicodeScalars.filter(CharacterSet.alphanumerics.contains).map(Character.init)))
            return
        }
        if let area = Self.area(folded) {
            self = area
            return
        }
        if let place = Self.place(folded) {
            self = place
            return
        }
        if let mixed = Self.nameAndPlace(folded) {
            self = mixed
            return
        }
        let words = MapText.words(folded)
        self = words.isEmpty ? .empty : .name(words)
    }

    /// Diện tích: số có phần lẻ hay số kèm đơn vị. Phẩy là phần lẻ ("1240,8", "1.240,8"); chấm với một chữ số lẻ cũng là
    /// phần lẻ như nhãn bản đồ ghi ("1240.8"), còn chấm với hai chữ số là tờ/thửa ("100.25"); số nguyên trần là tờ hay thửa,
    /// trừ khi kèm "m2"/"m²"/"m" ("300 m2").
    private static func area(_ folded: String) -> MapQuery? {
        var text = folded.trimmingCharacters(in: .whitespaces)
        var unit = false
        for suffix in ["m2", "m²", "m"] where text.hasSuffix(suffix) {
            let head = text.dropLast(suffix.count).trimmingCharacters(in: .whitespaces)
            if let last = head.last, last.isASCII, last.isNumber {
                text = head
                unit = true
                break
            }
        }
        guard let first = text.first, let last = text.last, first.isASCII, first.isNumber, last.isASCII, last.isNumber,
              text.allSatisfy({ $0.isASCII && ($0.isNumber || $0 == "." || $0 == ",") }) else { return nil }
        func grouped(_ part: Substring) -> Bool {
            let groups = part.split(separator: ".", omittingEmptySubsequences: false)
            return groups.count > 1 && (1...3).contains(groups[0].count) && groups.dropFirst().allSatisfy { $0.count == 3 }
        }
        let parts = text.split(separator: ",", omittingEmptySubsequences: false)
        var number: String
        var decimals = 0
        switch parts.count {
        case 2:
            guard (1...2).contains(parts[1].count), !parts[0].contains(".") || grouped(parts[0]) else { return nil }
            number = parts[0].replacingOccurrences(of: ".", with: "") + "." + parts[1]
            decimals = parts[1].count
        case 1:
            let dots = text.split(separator: ".", omittingEmptySubsequences: false)
            if dots.count == 1 {
                guard unit else { return nil }
                number = text
            } else if dots.count == 2, dots[1].count == 1 || (unit && dots[1].count == 2) {
                number = text
                decimals = dots[1].count
            } else if grouped(Substring(text)), unit {
                number = text.replacingOccurrences(of: ".", with: "")
            } else {
                return nil
            }
        default:
            return nil
        }
        return Double(number).map { .area($0, decimals: decimals) }
    }

    /// Chữ và số lẫn nhau: số đứng sau "tờ"/"thửa" mang vai đó; "tô", "t" chỉ là từ khoá khi ngay sau là số (họ Tô vẫn là
    /// tên). Nhiều hơn hai số, hay không còn chữ nào của tên, thì không phải kiểu này.
    private static func nameAndPlace(_ folded: String) -> MapQuery? {
        let tokens = MapText.words(folded).map { String(decoding: $0, as: UTF8.self) }
        func isNumber(_ token: String) -> Bool { !token.isEmpty && token.allSatisfy { $0.isASCII && $0.isNumber } }
        guard tokens.contains(where: isNumber) else { return nil }
        var words: [[UInt8]] = []
        var sheet: Int?, parcel: Int?
        var loose: [Int] = []
        var index = 0
        while index < tokens.count {
            let token = tokens[index]
            let next = index + 1 < tokens.count ? tokens[index + 1] : nil
            if isNumber(token) {
                guard token.count <= 6, let value = Int(token) else { return nil }
                loose.append(value)
            } else if let next, isNumber(next), let value = Int(next), next.count <= 6,
                      ["to", "tbd", "thua", "th", "t"].contains(token) {
                if token == "thua" || token == "th" { parcel = value } else if token == "t" { loose.append(value) } else { sheet = value }
                index += 1
            } else if token != "so" {
                words.append(Array(token.utf8))
            }
            index += 1
        }
        guard !words.isEmpty, loose.count + (sheet == nil ? 0 : 1) + (parcel == nil ? 0 : 1) <= 2 else { return nil }
        var either: Int?
        switch loose.count {
        case 0: break
        case 1: either = loose[0]
        default:
            // Hai số trần sau tên: tờ rồi thửa, như "100 25".
            guard sheet == nil, parcel == nil else { return nil }
            sheet = loose[0]
            parcel = loose[1]
        }
        return .nameAndPlace(words, sheet: sheet, parcel: parcel, either: either)
    }

    private enum Role { case sheet, parcel, either }

    /// Chỉ gồm số và các từ khoá tờ/thửa; một hoặc hai số.
    private static func place(_ folded: String) -> MapQuery? {
        var tokens: [String] = []
        var current = ""
        var currentIsDigit = false
        for character in folded {
            let isDigit = character.isASCII && character.isNumber
            let isLetter = character.isLetter
            if (isDigit || isLetter) && !current.isEmpty && isDigit == currentIsDigit {
                current.append(character)
                continue
            }
            if !current.isEmpty { tokens.append(current) }
            current = isDigit || isLetter ? String(character) : ""
            currentIsDigit = isDigit
        }
        if !current.isEmpty { tokens.append(current) }

        var numbers: [(value: Int, digits: String, role: Role?)] = []
        var pending: Role?
        for token in tokens {
            if let first = token.first, first.isASCII, first.isNumber {
                guard token.count <= 9, let value = Int(token) else { return nil }
                numbers.append((value, token, pending))
                pending = nil
                continue
            }
            switch token {
            case "to", "tbd": pending = .sheet
            case "thua", "th": pending = .parcel
            case "t": pending = .either
            case "so": continue
            default: return nil
            }
        }
        switch numbers.count {
        case 1:
            let only = numbers[0]
            guard only.value > 0 else { return .empty }
            switch only.role {
            case .sheet?: return .place(sheet: only.value, parcel: nil)
            case .parcel?: return .place(sheet: nil, parcel: only.value)
            default: return .bare(only.value, digits: only.digits)
            }
        case 2:
            let (a, b) = (numbers[0], numbers[1])
            if a.role == .sheet && b.role == .sheet || a.role == .parcel && b.role == .parcel { return .empty }
            if a.role == .parcel || b.role == .sheet { return .place(sheet: b.value, parcel: a.value) }
            return .place(sheet: a.value, parcel: b.value)
        default:
            return nil
        }
    }
}

/// Tên người đã bỏ dấu, xếp liền trong một mảng byte để không tốn một mảng riêng cho mỗi tên (bản đồ có thể có hàng
/// trăm nghìn thửa ghi tên chủ). Khớp như `PersonNameKey`: mỗi từ gõ vào phải bắt đầu đúng ở đầu một chữ của tên, có thể
/// viết liền qua nhiều chữ.
struct MapNameTable: Sendable {
    private var bytes: [UInt8] = []
    /// Đầu mỗi chữ, tính từ đầu tên.
    private var starts: [Int32] = []
    private var entries: [Entry] = []

    private struct Entry: Sendable {
        var byte: Int32
        var count: Int32
        var start: Int32
        var words: Int32
    }

    var indices: Range<Int> { entries.indices }

    /// false khi tên không có chữ nào.
    mutating func append(_ name: String) -> Bool {
        let words = MapText.words(MapText.fold(name))
        guard !words.isEmpty else { return false }
        let entry = Entry(byte: Int32(bytes.count), count: 0, start: Int32(starts.count), words: Int32(words.count))
        var length = 0
        for word in words {
            starts.append(Int32(length))
            bytes.append(contentsOf: word)
            length += word.count
        }
        entries.append(Entry(byte: entry.byte, count: Int32(length), start: entry.start, words: entry.words))
        return true
    }

    /// 0: tên bắt đầu bằng cụm đã gõ. 1: cụm đã gõ liền nhau từ đầu một chữ. 2: đủ các từ, mỗi từ ở đầu một chữ. nil:
    /// không khớp.
    func rank(_ index: Int, terms: [[UInt8]], joined: [UInt8]) -> Int? {
        guard !terms.isEmpty else { return nil }
        let entry = entries[index]
        let base = Int(entry.byte), count = Int(entry.count)
        let wordStarts = starts[Int(entry.start)..<Int(entry.start + entry.words)]
        func occurs(_ term: [UInt8], at start: Int) -> Bool {
            guard start + term.count <= count else { return false }
            for k in 0..<term.count where bytes[base + start + k] != term[k] { return false }
            return true
        }
        for term in terms where !wordStarts.contains(where: { occurs(term, at: Int($0)) }) { return nil }
        if occurs(joined, at: 0) { return 0 }
        return wordStarts.contains { occurs(joined, at: Int($0)) } ? 1 : 2
    }

    /// Như `rank` nhưng cho mỗi từ gõ vào (từ ba chữ cái trở lên) sai một chữ cái so với một chữ của tên: thay, thêm hay
    /// bớt một chữ ("phan" với "pham", "thuc" với "thuoc"), trừ chữ cái đầu (gõ "guyen" không ra "Nguyễn"). Từ gõ cuối có thể
    /// mới là đầu một chữ. Mỗi chữ của tên dùng cho một từ gõ. nil khi không khớp hay phải sửa quá nhiều (hơn một từ, hoặc
    /// hơn hai khi gõ từ bốn từ). Hạng nhỏ là tốt: số từ phải sửa trước, rồi các chữ khớp đúng thứ tự và liền nhau từ đầu
    /// tên (0), liền nhau ở giữa (1), rời rạc (2) — "phan trung" xếp "Phạm Trung Thực" trên "Phạm Đình Trung".
    func fuzzyRank(_ index: Int, terms: [[UInt8]]) -> Int? {
        guard !terms.isEmpty else { return nil }
        let entry = entries[index]
        let base = Int(entry.byte), count = Int(entry.count)
        let first = Int(entry.start), wordCount = Int(entry.words)
        guard wordCount >= terms.count else { return nil }
        var words: [ArraySlice<UInt8>] = []
        words.reserveCapacity(wordCount)
        for w in 0..<wordCount {
            let start = Int(starts[first + w])
            let end = w + 1 < wordCount ? Int(starts[first + w + 1]) : count
            words.append(bytes[(base + start)..<(base + end)])
        }
        let allowed = terms.count >= 4 ? 2 : 1
        var used = [Bool](repeating: false, count: wordCount)
        var matched: [Int] = []
        var edits = 0
        for (t, term) in terms.enumerated() {
            let last = t == terms.count - 1
            var best: (word: Int, edits: Int)?
            for (w, word) in words.enumerated() where !used[w] {
                if word.elementsEqual(term) || (last && word.starts(with: term)) {
                    best = (w, 0)
                    break
                }
                if best == nil, term.count >= 3, word.first == term.first, Self.oneEdit(term, word, prefix: last) {
                    best = (w, 1)
                }
            }
            guard let best else { return nil }
            used[best.word] = true
            matched.append(best.word)
            edits += best.edits
            if edits > allowed { return nil }
        }
        let consecutive = zip(matched, matched.dropFirst()).allSatisfy { $1 == $0 + 1 }
        let layout = consecutive ? (matched.first == 0 ? 0 : 1) : 2
        return edits * 3 + layout
    }

    /// `a` và `b` khác nhau đúng một chữ cái (thay, thêm, bớt) hoặc trùng; `prefix`: so `a` với đầu của `b`.
    static func oneEdit(_ a: [UInt8], _ b: ArraySlice<UInt8>, prefix: Bool) -> Bool {
        if prefix {
            for length in max(1, a.count - 1)...(a.count + 1) where length <= b.count {
                if oneEdit(a, b.prefix(length), prefix: false) { return true }
            }
            return false
        }
        let y = Array(b)
        guard abs(a.count - y.count) <= 1 else { return false }
        var i = 0, j = 0, edits = 0
        while i < a.count && j < y.count {
            if a[i] == y[j] {
                i += 1
                j += 1
                continue
            }
            edits += 1
            if edits > 1 { return false }
            if a.count > y.count { i += 1 } else if a.count < y.count { j += 1 } else { i += 1; j += 1 }
        }
        return edits + (a.count - i) + (y.count - j) <= 1
    }
}
