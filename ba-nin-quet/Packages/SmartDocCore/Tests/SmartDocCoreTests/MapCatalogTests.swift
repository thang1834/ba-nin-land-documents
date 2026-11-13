import Foundation
import Testing
@testable import SmartDocCore

/// Thư mục bản đồ giả trên đĩa: tên thư mục, tên file như người làm hồ sơ vẫn đặt, nội dung tuỳ ý.
struct FakeMapFolder {
    let root: URL

    init() throws {
        root = FileManager.default.temporaryDirectory.appendingPathComponent("map-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    }

    /// Ghi file; tên ghi ở dạng NFD như macOS thường giữ khi người dùng gõ.
    @discardableResult
    func write(_ path: String, _ contents: String = "dgn", modified: Date? = nil) throws -> URL {
        let url = root.appendingPathComponent(path.decomposedStringWithCanonicalMapping)
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data(contents.utf8).write(to: url)
        if let modified { try FileManager.default.setAttributes([.modificationDate: modified], ofItemAtPath: url.path) }
        return url
    }

    func remove() {
        try? FileManager.default.removeItem(at: root)
    }
}

@Suite struct MapCatalogTests {
    @Test func readsTheSheetNumberFromRealLookingFileNames() {
        let cases: [(String, Int?)] = [
            ("DC 100.dgn", 100), ("dc129", 129), ("to 48", 48), ("To 07", 7), ("DC 117-kx", 117), ("DC 12 KB", 12),
            ("dc59 in", 59), ("to52-cd", 52), ("tong", nil), ("3. XaCamLy_BDHT_10-9", nil), ("DC06.dgn", 6),
            ("DC08-hk.DGN", 8), ("DC 13 HD-KĐ", 13), ("dc70-v7", 70), ("to56 capgiay", 56), ("tờ 5", 5), ("Tờ số 12", 12),
            ("Thua 83 To 10 (Vu Xa)", 10), ("555(xx-xx)to8vuxa1", 8), ("DC 103-CU BO", 103),
            // Tên chỉ có số là bản trích một thửa; tên khác không có tiền tố tờ.
            ("286", nil), ("83", nil), ("1111", nil), ("552020", nil), ("thua-112", nil), ("thua-97(166-169", nil),
            ("kq111", nil), ("khung1", nil), ("tongchien", nil), ("bandotong", nil), ("kp-357", nil), ("template", nil),
            ("photo 5", nil), ("DC 0", nil), ("DC 12345", nil), ("", nil),
        ]
        for (name, expected) in cases {
            #expect(MapCatalog.sheetNumber(fromFileName: name) == expected, "\(name)")
        }
    }

    @Test func scansCommunesFoldersAndSheetsInFinderOrder() throws {
        let folder = try FakeMapFolder()
        defer { folder.remove() }
        let old = Date(timeIntervalSince1970: 1_600_000_000)
        try folder.write("Xã Thử/DC 10.dgn", modified: old)
        try folder.write("Xã Thử/DC 2.DGN")
        try folder.write("Xã Thử/khung.dgn")
        try folder.write("Xã Thử/sửa/tờ 5/thua-12.dgn")
        try folder.write("Xã Thử/sửa/DC 2.dgn")
        try folder.write("Xã Thử/ghi chú.txt")
        try folder.write("Xã Thử/.DC 3.dgn")
        try folder.write("Xã Thử/.cũ/DC 4.dgn")
        try folder.write("Xã Thử/rỗng.dgn", "")
        try folder.write("Ấp Giả/to 1.dgn")
        try folder.write("bản đồ xã.dgn")

        let files = try MapCatalog.scan(root: folder.root)
        #expect(files.map(\.relativePath) == [
            "Ấp Giả/to 1.dgn",
            "Xã Thử/DC 2.DGN", "Xã Thử/DC 10.dgn", "Xã Thử/khung.dgn",
            "Xã Thử/sửa/DC 2.dgn", "Xã Thử/sửa/tờ 5/thua-12.dgn",
            "bản đồ xã.dgn",
        ])
        // Mọi tên đã NFC dù trên đĩa là NFD.
        for file in files {
            for text in [file.relativePath, file.commune, file.folder, file.title] {
                #expect(text.unicodeScalars.elementsEqual(text.precomposedStringWithCanonicalMapping.unicodeScalars))
            }
        }
        let ten = try #require(files.first { $0.title == "DC 10" })
        #expect(ten.commune == "Xã Thử")
        #expect(ten.folder == "")
        #expect(ten.sheet == 10)
        #expect(ten.size == 3)
        #expect(abs(ten.modified.timeIntervalSince(old)) < 1)
        #expect(ten.id == "Xã Thử/DC 10.dgn")
        let nested = try #require(files.first { $0.title == "thua-12" })
        #expect(nested.folder == "sửa/tờ 5")
        #expect(nested.sheet == nil)
        let loose = try #require(files.last)
        #expect(loose.commune == "")
        #expect(loose.folder == "")

        // URL để đọc trỏ đúng file trên đĩa.
        for (file, url) in try MapCatalog.scanEntries(root: folder.root) {
            #expect(FileManager.default.fileExists(atPath: url.path), "\(file.id)")
        }
    }

    @Test func listsRegistersAtTheRootOnly() throws {
        let folder = try FakeMapFolder()
        defer { folder.remove() }
        try folder.write("Xã Thử.xlsx")
        try folder.write("Ấp Giả.XLSX")
        try folder.write("~$Xã Thử.xlsx")
        try folder.write(".ẩn.xlsx")
        try folder.write("cũ.xls")
        try folder.write("Xã Thử/sổ con.xlsx")
        try FileManager.default.createDirectory(at: folder.root.appendingPathComponent("thư mục.xlsx"), withIntermediateDirectories: true)

        let urls = MapCatalog.registers(root: folder.root)
        #expect(urls.map { MapCatalog.commune(ofRegister: $0) } == ["Ấp Giả", "Xã Thử"])
        #expect(urls.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })
        #expect(MapCatalog.registers(root: folder.root.appendingPathComponent("không có")) == [])
    }

    @Test func missingRootThrows() {
        let missing = FileManager.default.temporaryDirectory.appendingPathComponent("không-có-\(UUID().uuidString)")
        #expect(throws: MapCatalog.Failure.self) { try MapCatalog.scan(root: missing) }
    }

    /// Đo trên thư mục bản đồ thật; chỉ in số thống kê.
    @Test(.enabled(if: RealMapData.root != nil)) func measuresTheRealCatalog() throws {
        let root = try #require(RealMapData.root)
        let started = Date()
        let files = try MapCatalog.scan(root: root)
        let elapsed = Date().timeIntervalSince(started)
        let numbered = files.filter { $0.sheet != nil }
        let primary = files.filter { !$0.commune.isEmpty && $0.folder.isEmpty }
        let primaryNumbered = primary.filter { $0.sheet != nil }
        let communes = Dictionary(grouping: files, by: \.commune).mapValues(\.count)
        // Tên không ra số tờ, gom theo kiểu (chữ thay bằng a, số bằng 9) để không in tên thật.
        let shapes = Dictionary(grouping: files.filter { $0.sheet == nil }) { file in
            String(MapText.fold(file.title).map { $0.isLetter ? "a" : $0.isNumber ? "9" : $0 })
                .replacingOccurrences(of: #"a+"#, with: "a", options: .regularExpression)
                .replacingOccurrences(of: #"9+"#, with: "9", options: .regularExpression)
        }.mapValues(\.count).sorted { $0.value > $1.value }
        print("[catalog] \(files.count) file .dgn trong \(String(format: "%.2f", elapsed)) s; có số tờ \(numbered.count); tờ chính \(primary.count) (có số \(primaryNumbered.count)); số file theo xã \(communes.values.sorted()); tên không ra số \(files.count - numbered.count), theo kiểu \(shapes.prefix(12))")
        #expect(files.count > 0)
        #expect(files.allSatisfy { $0.size > 0 })
    }
}
