import Foundation

// Danh mục file bản đồ dưới một thư mục gốc, như người làm hồ sơ vẫn xếp: mỗi xã một thư mục ("Cẩm Lý", "Vũ Xá"), tờ
// chính nằm thẳng trong thư mục xã ("DC 100.dgn", "dc129.dgn", "to 48.dgn"), bản sửa và bản trích thửa nằm trong thư mục
// con ("to 1-vt/thua-121/…"). Sổ cấp giấy của mỗi xã là file Excel cùng tên nằm ở thư mục gốc ("Cẩm Lý.xlsx").
//
// Tên trên đĩa thường ở dạng NFD (macOS giữ nguyên cách gõ khi tạo); mọi tên trả ra đều đã chuẩn hoá NFC.

public enum MapCatalog {
    public enum Failure: LocalizedError, Equatable {
        case notFolder(String)

        public var errorDescription: String? {
            switch self {
            case .notFolder(let path): return "Không mở được thư mục bản đồ \(path)."
            }
        }
    }

    /// Mọi file `.dgn` và tờ máy chủ trung tâm `.bnto` (`ServerMapSheet`) dưới `root` (đệ quy, đuôi không phân biệt hoa thường),
    /// bỏ file và thư mục ẩn, bỏ file 0 byte.
    /// Sắp theo xã (file nằm thẳng ở gốc xếp cuối), thư mục (tờ chính trước, rồi thư mục con), số tờ (file không ra số
    /// tờ xếp sau), tên; so chữ kiểu Finder ("DC 2" trước "DC 10").
    public static func scan(root: URL) throws -> [MapSheetFile] {
        try scanEntries(root: root).map(\.file)
    }

    /// Như `scan`, kèm URL đúng như trên đĩa (tên có thể là NFD) để đọc file.
    static func scanEntries(root: URL) throws -> [(file: MapSheetFile, url: URL)] {
        var isFolder: ObjCBool = false
        guard FileManager.default.fileExists(atPath: root.path, isDirectory: &isFolder), isFolder.boolValue,
              let walker = FileManager.default.enumerator(atPath: root.path) else {
            throw Failure.notFolder(root.lastPathComponent)
        }
        var files: [(file: MapSheetFile, url: URL)] = []
        while let path = walker.nextObject() as? String {
            let name = (path as NSString).lastPathComponent
            let attributes = walker.fileAttributes
            let type = attributes?[.type] as? FileAttributeType
            if name.hasPrefix(".") {
                if type == .typeDirectory { walker.skipDescendants() }
                continue
            }
            let isServerSheet = ServerMapSheet.isSheetFile(name)
            guard type == .typeRegular, name.lowercased().hasSuffix(".dgn") || isServerSheet else { continue }
            let size = (attributes?[.size] as? NSNumber)?.int64Value ?? 0
            guard size > 0 else { continue }
            let modified = attributes?[.modificationDate] as? Date ?? .distantPast

            let relative = path.precomposedStringWithCanonicalMapping
            var parts = relative.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
            let fileName = parts.removeLast()
            let commune = parts.first ?? ""
            let folder = parts.dropFirst().joined(separator: "/")
            let file = MapSheetFile(relativePath: relative, commune: commune, folder: folder,
                                    sheet: isServerSheet ? ServerMapSheet.sheetNumber(fromFileName: fileName)
                                                         : sheetNumber(fromFileName: fileName),
                                    title: (fileName as NSString).deletingPathExtension,
                                    size: size, modified: modified)
            files.append((file, root.appendingPathComponent(path)))
        }
        return files.sorted { catalogOrder($0.file, $1.file) }
    }

    /// Số tờ đọc từ tên file: tiền tố "DC" hoặc "to"/"tờ" (có thể kèm "số"), rồi số tờ, sau đó có thể có đuôi bất kỳ.
    /// "DC 100" → 100, "dc129" → 129, "To 07" → 7, "DC 117-kx" → 117, "DC 12 KB" → 12, "dc59 in" → 59, "to52-cd" → 52,
    /// "Thua 83 To 10 (Vu Xa)" → 10. Tên chỉ có số ("286", "83") là bản trích một thửa nên không coi là số tờ; "tong",
    /// "khung", "thua-112", "3. XaCamLy_BDHT_10-9" → nil.
    public static func sheetNumber(fromFileName name: String) -> Int? {
        var stem = name.precomposedStringWithCanonicalMapping
        if stem.lowercased().hasSuffix(".dgn") { stem = String(stem.dropLast(4)) }
        let folded = MapText.fold(stem)
        let range = NSRange(folded.startIndex..., in: folded)
        guard let match = sheetPattern.firstMatch(in: folded, range: range),
              let digits = Range(match.range(at: 1), in: folded), let number = Int(folded[digits]), number > 0 else { return nil }
        return number
    }

    /// File `.xlsx` nằm thẳng ở thư mục gốc (bỏ file ẩn và file khoá "~$…" của Excel đang mở), sắp kiểu Finder. Sổ
    /// "Cẩm Lý.xlsx" thuộc thư mục xã "Cẩm Lý": `ParcelRegisterEntry.commune` là tên file bỏ đuôi, so với
    /// `MapSheetFile.commune` theo NFC, không phân biệt hoa thường.
    public static func registers(root: URL) -> [URL] {
        guard let names = try? FileManager.default.contentsOfDirectory(atPath: root.path) else { return [] }
        return names
            .filter { name in
                !name.hasPrefix(".") && !name.hasPrefix("~$") && name.lowercased().hasSuffix(".xlsx")
            }
            .filter { name in
                var isFolder: ObjCBool = false
                return FileManager.default.fileExists(atPath: root.appendingPathComponent(name).path, isDirectory: &isFolder)
                    && !isFolder.boolValue
            }
            .sorted { $0.precomposedStringWithCanonicalMapping.localizedStandardCompare($1.precomposedStringWithCanonicalMapping) == .orderedAscending }
            .map { root.appendingPathComponent($0) }
    }

    /// Tên xã của một sổ Excel: tên file bỏ đuôi, NFC.
    public static func commune(ofRegister url: URL) -> String {
        url.deletingPathExtension().lastPathComponent.precomposedStringWithCanonicalMapping
    }

    // MARK: - Nội bộ

    /// "dc"/"to" đứng đầu một chữ (trước nó không phải chữ hay số), có thể kèm "so", rồi tối đa bốn chữ số không liền số
    /// khác. Chạy trên chữ đã bỏ dấu, chữ thường.
    private static let sheetPattern = try! NSRegularExpression(
        pattern: #"(?<![a-z0-9])(?:dc|to)(?:[\s._-]*so)?[\s._-]*0*(\d{1,4})(?!\d)"#)

    static func catalogOrder(_ a: MapSheetFile, _ b: MapSheetFile) -> Bool {
        if a.commune != b.commune {
            if a.commune.isEmpty || b.commune.isEmpty { return b.commune.isEmpty }
            return finderOrder(a.commune, b.commune)
        }
        if a.folder != b.folder {
            if a.folder.isEmpty || b.folder.isEmpty { return a.folder.isEmpty }
            return finderOrder(a.folder, b.folder)
        }
        switch (a.sheet, b.sheet) {
        case let (x?, y?) where x != y: return x < y
        case (_?, nil): return true
        case (nil, _?): return false
        default: break
        }
        let byTitle = a.title.localizedStandardCompare(b.title)
        if byTitle != .orderedSame { return byTitle == .orderedAscending }
        return a.relativePath < b.relativePath
    }

    private static func finderOrder(_ a: String, _ b: String) -> Bool {
        let order = a.localizedStandardCompare(b)
        return order == .orderedSame ? a < b : order == .orderedAscending
    }
}

/// Chữ để so trong chế độ Bản đồ: NFC, chữ thường, bỏ dấu, `đ` thành `d`; giữ nguyên dấu câu và khoảng trắng để còn
/// tách từ. Khác `SearchText.fold` (bỏ hết mọi thứ không phải chữ, số).
enum MapText {
    static func fold(_ text: String) -> String {
        var scalars = String.UnicodeScalarView()
        for scalar in text.lowercased().decomposedStringWithCanonicalMapping.unicodeScalars {
            switch scalar.value {
            case 0x0300...0x036F: continue
            case 0x0111: scalars.append("d")
            default: scalars.append(scalar)
            }
        }
        return String(scalars)
    }

    /// Các chữ (dãy chữ cái/chữ số liền nhau) của chữ đã `fold`, dạng UTF-8.
    static func words(_ folded: String) -> [[UInt8]] {
        var result: [[UInt8]] = []
        var word: [UInt8] = []
        for scalar in folded.unicodeScalars {
            if scalar.properties.isAlphabetic || scalar.properties.numericType != nil {
                word.append(contentsOf: String(scalar).utf8)
            } else if !word.isEmpty {
                result.append(word)
                word = []
            }
        }
        if !word.isEmpty { result.append(word) }
        return result
    }

    /// Khoá so tên xã: NFC, chữ thường (giữ dấu, để "Cẩm Lý.xlsx" khớp thư mục "Cẩm Lý" mà không lẫn hai xã chỉ khác dấu).
    static func communeKey(_ name: String) -> String {
        name.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }
}
