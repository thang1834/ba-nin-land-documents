import Foundation

// Tờ 2 cấp: số tờ bản đồ sau sáp nhập xã, như cách xem "Tờ 2 cấp" của trang Bản đồ trên giao diện Bá Nin (web:
// `ui/core/ban_do.py` to_hai_cap, bảng `QUY_DOI_TO` trong `scripts/config.py`). Xã mới gộp vài xã cũ, mỗi xã cũ một dãy tờ
// riêng; sau sáp nhập đánh một dãy chung: tờ cũ nằm trong [đầu, cuối] của xã cũ thì cộng `offset` (Cẩm Lý giữ số, Vũ Xá +129,
// Đan Hội +176), ngoài khoảng giữ nguyên.
//
// Mỗi bộ bản đồ là một thư mục xã trong kho bản đồ của app và thuộc một xã cũ. Một tờ 2 cấp có thể có bản vẽ ở nhiều bộ
// (Đan Hội-Ở và Đan Hội-NN cùng vẽ tờ 60 cũ): bộ đứng trước trong bảng là lớp chính, bộ sau để so — đúng thứ tự bộ của web.
// Chỉ tờ nằm thẳng trong thư mục bộ được tính (web không có thư mục con); bản sửa trong thư mục con vẫn xem ở cách xem theo
// thư mục.

/// Bảng quy đổi tờ của một xã mới và các bộ bản đồ thuộc xã ấy.
public struct MapMergePlan: Sendable, Equatable {
    public struct OldCommune: Sendable, Equatable {
        public var name: String
        public var first: Int
        public var last: Int
        public var offset: Int

        public init(name: String, first: Int, last: Int, offset: Int) {
            self.name = name
            self.first = first
            self.last = last
            self.offset = offset
        }
    }

    /// Một bộ bản đồ: tên như web gọi, xã cũ, các tên thư mục xã nhận là bộ này, màu viền khi đem ra so.
    public struct Layer: Sendable, Equatable {
        public var name: String
        public var oldCommune: String
        public var folders: [String]
        /// 0xRRGGBB.
        public var color: UInt32

        public init(name: String, oldCommune: String, folders: [String], color: UInt32) {
            self.name = name
            self.oldCommune = oldCommune
            self.folders = folders
            self.color = color
        }
    }

    /// Tên xã mới.
    public var commune: String
    public var oldCommunes: [OldCommune]
    /// Theo thứ tự ưu tiên: tờ có ở nhiều bộ thì bộ đứng trước là lớp chính.
    public var layers: [Layer]

    public init(commune: String, oldCommunes: [OldCommune], layers: [Layer]) {
        self.commune = commune
        self.oldCommunes = oldCommunes
        self.layers = layers
    }

    /// Xã Cẩm Lý (Bắc Ninh) như `QUY_DOI_TO['bac_ninh/cam_ly']` của web. Bộ: tên trong `bo_ban_do.json` của web (iPhone lấy bản
    /// đồ từ Mac theo đúng tên ấy) và tên thư mục trong thư mục bản đồ của Mac ("Đan Hội", "đất ruộng đh"). Thứ tự và màu như
    /// web: Đan Hội-Ở trước Đan Hội-NN.
    public static let camLy = MapMergePlan(
        commune: "Cẩm Lý",
        oldCommunes: [
            OldCommune(name: "Cẩm Lý", first: 1, last: 250, offset: 0),
            OldCommune(name: "Vũ Xá", first: 1, last: 47, offset: 129),
            OldCommune(name: "Đan Hội", first: 1, last: 74, offset: 176),
        ],
        layers: [
            Layer(name: "Đan Hội-Ở", oldCommune: "Đan Hội", folders: ["Đan Hội-Ở", "Đan Hội"], color: 0xE53935),
            Layer(name: "Đan Hội-NN", oldCommune: "Đan Hội", folders: ["Đan Hội-NN", "đất ruộng đh"], color: 0x1E88E5),
            Layer(name: "Cẩm Lý", oldCommune: "Cẩm Lý", folders: ["Cẩm Lý"], color: 0x000000),
            Layer(name: "Vũ Xá", oldCommune: "Vũ Xá", folders: ["Vũ Xá"], color: 0xA37575),
        ])

    public static let builtIn: [MapMergePlan] = [camLy]

    /// Màu cho bộ không có trong bảng mà nhận được theo tên xã cũ (như màu gợi ý bộ của web).
    static let spareColors: [UInt32] = [0x43A047, 0xFB8C00, 0x8E24AA]

    /// Số tờ 2 cấp của tờ `sheet` thuộc xã cũ `oldCommune`.
    public func merged(sheet: Int, oldCommune: String) -> Int {
        let key = Self.key(oldCommune)
        guard let old = oldCommunes.first(where: { Self.key($0.name) == key }), (old.first...old.last).contains(sheet) else {
            return sheet
        }
        return sheet + old.offset
    }

    /// Bộ của một thư mục xã. Tên thư mục là một tên của bộ trong bảng; không thì tên thư mục (bỏ dấu) là tên một xã cũ hay
    /// bắt đầu bằng tên xã cũ ("Đan Hội 2" → Đan Hội) như web nhận bộ chưa ghi xã cũ — bộ ấy mang tên thư mục, xếp sau các
    /// bộ trong bảng. nil: thư mục không thuộc xã mới này.
    public func layer(forFolder folder: String) -> (rank: Int, layer: Layer)? {
        let key = Self.key(folder)
        guard !key.isEmpty else { return nil }
        for (rank, layer) in layers.enumerated() where layer.folders.contains(where: { Self.key($0) == key }) {
            return (rank, layer)
        }
        let olds = oldCommunes.map { (Self.key($0.name), $0.name) }.sorted { $0.0.count > $1.0.count }
        guard let match = olds.first(where: { key == $0.0 || key.hasPrefix($0.0 + "_") }) else { return nil }
        let spare = Self.spareColors[key.unicodeScalars.reduce(0) { $0 + Int($1.value) } % Self.spareColors.count]
        return (layers.count, Layer(name: folder.precomposedStringWithCanonicalMapping, oldCommune: match.1, folders: [folder],
                                    color: spare))
    }

    /// Khoá so tên như `chuan_hoa_ten` của web: bỏ dấu, chữ thường, mỗi cụm ký tự không phải chữ/số thành một "_".
    static func key(_ name: String) -> String {
        var out = ""
        var gap = false
        for scalar in MapText.fold(name).unicodeScalars {
            if scalar.properties.isAlphabetic || scalar.properties.numericType != nil {
                if gap, !out.isEmpty { out.append("_") }
                out.unicodeScalars.append(scalar)
                gap = false
            } else {
                gap = true
            }
        }
        return out
    }
}

/// Một bản vẽ của tờ 2 cấp: file trong một bộ, xã cũ và số tờ cũ.
public struct MapMergedSource: Sendable, Hashable {
    public var file: MapSheetFile
    /// Tên bộ ("Đan Hội-Ở").
    public var layer: String
    public var color: UInt32
    public var oldCommune: String
    public var oldSheet: Int
}

/// Chỗ của một tờ cũ trong dãy tờ 2 cấp.
public struct MapMergedPlace: Sendable, Hashable {
    public var number: Int
    public var oldCommune: String
    public var oldSheet: Int
    /// Tên bộ.
    public var layer: String

    /// Nguồn như nhãn web: "Đan Hội 60", tờ cũ cùng số thì chỉ tên xã cũ ("Cẩm Lý").
    public var origin: String { oldSheet == number ? oldCommune : "\(oldCommune) \(oldSheet)" }
    /// Tên bộ khi khác tên xã cũ ("Đan Hội-Ở"); nil khi bộ mang đúng tên xã cũ.
    public var layerNote: String? { layer == oldCommune ? nil : layer }
}

/// Một tờ sau sáp nhập: số tờ 2 cấp và các bản vẽ của nó (bản đầu là lớp chính).
public struct MapMergedSheet: Sendable, Hashable, Identifiable {
    public var id: Int { number }
    public var number: Int
    public var sources: [MapMergedSource]

    public var main: MapMergedSource { sources[0] }

    /// Nguồn của tờ như nhãn web: "Đan Hội 60", tờ cũ cùng số thì chỉ tên xã cũ ("Cẩm Lý").
    public var origin: String {
        main.oldSheet == number ? main.oldCommune : "\(main.oldCommune) \(main.oldSheet)"
    }

    /// Số bộ khác nhau có bản vẽ tờ này.
    public var layerCount: Int { Set(sources.map(\.layer)).count }

    /// Các bản vẽ khác của tờ, đem so được khi đang xem `file`.
    public func others(than file: MapSheetFile) -> [MapMergedSource] { sources.filter { $0.file.id != file.id } }

    /// Bản vẽ đem so mặc định khi đang xem `file`, như web: bản đầu tiên ở bộ khác bộ của `file` (bản cùng bộ chỉ so khi
    /// chọn tay); nil khi tờ chỉ có ở một bộ.
    public func defaultCompare(for file: MapSheetFile) -> MapMergedSource? {
        let current = sources.first { $0.file.id == file.id }?.layer
        return others(than: file).first { $0.layer != current }
    }
}

/// Danh mục tờ 2 cấp dựng từ danh mục file của kho bản đồ.
public struct MapMergedCatalog: Sendable {
    public struct Section: Sendable, Identifiable {
        public var id: String { oldCommune }
        public var oldCommune: String
        public var sheets: [MapMergedSheet]

        /// "Vũ Xá cũ · tờ 130–176".
        public var title: String {
            guard let first = sheets.first?.number, let last = sheets.last?.number else { return "\(oldCommune) cũ" }
            return first == last ? "\(oldCommune) cũ · tờ \(first)" : "\(oldCommune) cũ · tờ \(first)–\(last)"
        }
    }

    public let plan: MapMergePlan
    /// Theo số tờ 2 cấp.
    public let sheets: [MapMergedSheet]
    /// Theo xã cũ của lớp chính, thứ tự xã cũ trong bảng.
    public let sections: [Section]
    private let byNumber: [Int: Int]
    private let byFile: [String: Int]

    /// Chọn bảng có nhiều thư mục xã khớp nhất trong `plans`; nil khi không thư mục nào thuộc bảng nào.
    public init?(files: [MapSheetFile], plans: [MapMergePlan] = MapMergePlan.builtIn) {
        let folders = Set(files.map(\.commune).filter { !$0.isEmpty })
        let scored = plans.map { plan in (plan, folders.filter { plan.layer(forFolder: $0) != nil }.count) }
        guard let best = scored.max(by: { $0.1 < $1.1 }), best.1 > 0 else { return nil }
        self.init(plan: best.0, files: files)
    }

    public init(plan: MapMergePlan, files: [MapSheetFile]) {
        self.plan = plan
        var layers: [String: (rank: Int, layer: MapMergePlan.Layer)] = [:]
        var found: [(rank: Int, order: Int, number: Int, source: MapMergedSource)] = []
        for (order, file) in files.enumerated() where file.folder.isEmpty && !file.commune.isEmpty {
            guard let sheet = file.sheet else { continue }
            if layers[file.commune] == nil, let match = plan.layer(forFolder: file.commune) { layers[file.commune] = match }
            guard let (rank, layer) = layers[file.commune] else { continue }
            let number = plan.merged(sheet: sheet, oldCommune: layer.oldCommune)
            found.append((rank, order, number, MapMergedSource(file: file, layer: layer.name, color: layer.color,
                                                                oldCommune: layer.oldCommune, oldSheet: sheet)))
        }
        // Bộ trước, trong một bộ giữ thứ tự danh mục (tên kiểu Finder: "dc63" trước "to 63").
        found.sort { ($0.number, $0.rank, $0.order) < ($1.number, $1.rank, $1.order) }
        var sheets: [MapMergedSheet] = []
        for item in found {
            if sheets.last?.number == item.number { sheets[sheets.count - 1].sources.append(item.source) }
            else { sheets.append(MapMergedSheet(number: item.number, sources: [item.source])) }
        }
        self.sheets = sheets
        byNumber = Dictionary(uniqueKeysWithValues: sheets.enumerated().map { ($1.number, $0) })
        var byFile: [String: Int] = [:]
        for (i, sheet) in sheets.enumerated() { for source in sheet.sources { byFile[source.file.id] = i } }
        self.byFile = byFile
        let order = Dictionary(plan.oldCommunes.enumerated().map { (MapMergePlan.key($1.name), $0) }, uniquingKeysWith: { a, _ in a })
        let grouped = Dictionary(grouping: sheets, by: \.main.oldCommune)
        sections = grouped.keys.sorted { (order[MapMergePlan.key($0)] ?? .max, $0) < (order[MapMergePlan.key($1)] ?? .max, $1) }
            .map { Section(oldCommune: $0, sheets: grouped[$0] ?? []) }
    }

    public func sheet(number: Int) -> MapMergedSheet? { byNumber[number].map { sheets[$0] } }

    /// Tờ 2 cấp có `file` là một bản vẽ (file nằm thẳng trong thư mục bộ).
    public func sheet(for file: MapSheetFile) -> MapMergedSheet? { byFile[file.id].map { sheets[$0] } }

    /// Số tờ 2 cấp của tờ `sheet` trong thư mục xã (hay sổ cấp giấy) `commune`; nil khi thư mục không thuộc xã mới.
    public func number(commune: String, sheet: Int) -> Int? { place(commune: commune, sheet: sheet)?.number }

    /// Chỗ cần tìm của tờ 2 cấp `number`: thư mục xã (khoá so của `MapText.communeKey`) và số tờ cũ, mỗi cặp một lần.
    func places(of number: Int) -> [(commune: String, sheet: Int)] {
        var seen: Set<String> = []
        return (sheet(number: number)?.sources ?? []).compactMap { source in
            let commune = MapText.communeKey(source.file.commune)
            return seen.insert("\(commune)#\(source.oldSheet)").inserted ? (commune, source.oldSheet) : nil
        }
    }

    /// Tờ cũ `sheet` của thư mục xã (hay sổ) `commune` theo tờ 2 cấp: số tờ 2 cấp, nguồn như nhãn web ("Đan Hội 60", tờ cũ
    /// cùng số thì "Cẩm Lý"), tên bộ. nil khi thư mục không thuộc xã mới.
    public func place(commune: String, sheet: Int) -> MapMergedPlace? {
        guard let (_, layer) = plan.layer(forFolder: commune) else { return nil }
        let number = plan.merged(sheet: sheet, oldCommune: layer.oldCommune)
        return MapMergedPlace(number: number, oldCommune: layer.oldCommune, oldSheet: sheet, layer: layer.name)
    }

    /// `place` của một file (kể cả file trong thư mục con của bộ); nil khi file không ra số tờ.
    public func place(of file: MapSheetFile) -> MapMergedPlace? {
        file.sheet.flatMap { place(commune: file.commune, sheet: $0) }
    }

    /// Dòng mô tả file theo tờ 2 cấp: nguồn, bộ (khi khác tên xã cũ), thư mục con, tên file — "Đan Hội 60 · Đan Hội-Ở · dc60in".
    public func caption(of file: MapSheetFile) -> String? {
        guard let place = place(of: file) else { return nil }
        return [place.origin, place.layerNote ?? "", file.folder, file.title].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Kết quả tìm đổi sang số tờ 2 cấp: "Tờ 11 · Thửa 5" của Vũ Xá thành "Tờ 140 · Thửa 5", dòng phụ thêm nguồn
    /// ("Vũ Xá 11") và bộ khi bộ khác tên xã cũ ("Đan Hội 60 · Đan Hội-NN": hai bộ cùng có thửa ấy thì phân biệt được). Kết
    /// quả không thuộc xã mới thì giữ nguyên.
    public func relabel(_ hit: MapSearchHit) -> MapSearchHit {
        guard let commune = hit.file?.commune ?? hit.register?.commune, let old = hit.file?.sheet ?? hit.register?.sheet,
              let place = place(commune: commune, sheet: old) else { return hit }
        var hit = hit
        if hit.parcel == nil, hit.register == nil, let file = hit.file, let caption = caption(of: file) {
            // Cả tờ: dòng phụ là nguồn, bộ, thư mục con, tên file.
            hit.title = "Tờ \(place.number)"
            hit.subtitle = caption
            return hit
        }
        let prefix = "Tờ \(old)"
        if hit.title == prefix || hit.title.hasPrefix(prefix + " ") {
            hit.title = "Tờ \(place.number)" + hit.title.dropFirst(prefix.count)
        }
        hit.subtitle = [place.origin, place.layerNote ?? "", hit.subtitle].filter { !$0.isEmpty }.joined(separator: " · ")
        return hit
    }
}
