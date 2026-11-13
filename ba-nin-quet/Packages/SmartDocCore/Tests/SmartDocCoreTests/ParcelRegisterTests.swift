import Foundation
import Testing
@testable import SmartDocCore

/// Sổ cấp giấy giả dựng trong bộ nhớ, tên giả. Không đọc hồ sơ thật (trừ phép đo chỉ chạy khi có `SMARTDOC_MAP_ROOT`).
enum FakeWorkbook {
    enum Cell {
        /// Chữ trong bảng chuỗi chung.
        case shared(String)
        /// Chữ ghi ngay trong ô.
        case inline(String)
        case number(Double)
        /// Công thức trả chữ.
        case formula(String)
        case empty
    }

    struct Sheet {
        var name: String
        /// Dòng bắt đầu từ `firstRow`; mỗi phần tử một ô từ cột A.
        var rows: [[Cell]]
        var firstRow = 1
    }

    /// Gói xlsx tối thiểu như Excel ghi: trang tính theo thứ tự trong workbook.xml, file trang tính đặt tên ngược thứ tự
    /// để chắc bộ đọc đi theo quan hệ chứ không theo tên file. `absoluteTargets` ghi đích quan hệ dạng "/xl/…".
    static func data(_ sheets: [Sheet], date1904: Bool = false, absoluteTargets: Bool = false) throws -> Data {
        var archive = DocxArchive()
        var shared: [String] = []
        func sharedIndex(_ text: String) -> Int {
            if let at = shared.firstIndex(of: text) { return at }
            shared.append(text)
            return shared.count - 1
        }
        var sheetEntries = "", relations = "", overrides = ""
        for (i, sheet) in sheets.enumerated() {
            let part = "sheet\(sheets.count - i).xml"
            var rows = ""
            for (r, cells) in sheet.rows.enumerated() {
                let number = sheet.firstRow + r
                var xml = ""
                for (c, cell) in cells.enumerated() {
                    let ref = column(c) + "\(number)"
                    switch cell {
                    case .shared(let text): xml += "<c r=\"\(ref)\" t=\"s\"><v>\(sharedIndex(text))</v></c>"
                    case .inline(let text): xml += "<c r=\"\(ref)\" t=\"inlineStr\"><is><t>\(escape(text))</t></is></c>"
                    case .number(let value): xml += "<c r=\"\(ref)\" s=\"1\"><v>\(value)</v></c>"
                    case .formula(let text): xml += "<c r=\"\(ref)\" t=\"str\"><f>A1&amp;\"\"</f><v>\(escape(text))</v></c>"
                    case .empty: xml += "<c r=\"\(ref)\" s=\"2\"/>"
                    }
                }
                rows += "<row r=\"\(number)\">\(xml)</row>"
            }
            archive["xl/worksheets/\(part)"] = Data("""
                <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
                <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>\(rows)</sheetData></worksheet>
                """.utf8)
            sheetEntries += "<sheet name=\"\(escape(sheet.name))\" sheetId=\"\(i + 1)\" r:id=\"rId\(i + 1)\"/>"
            let target = absoluteTargets ? "/xl/worksheets/\(part)" : "worksheets/\(part)"
            relations += "<Relationship Id=\"rId\(i + 1)\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"\(target)\"/>"
            overrides += "<Override PartName=\"/xl/worksheets/\(part)\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>"
        }
        relations += "<Relationship Id=\"rIdS\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings\" Target=\"sharedStrings.xml\"/>"
        archive["[Content_Types].xml"] = Data("""
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>\(overrides)</Types>
            """.utf8)
        archive["_rels/.rels"] = Data("""
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>
            """.utf8)
        archive["xl/workbook.xml"] = Data("""
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><workbookPr\(date1904 ? " date1904=\"1\"" : "")/><sheets>\(sheetEntries)</sheets></workbook>
            """.utf8)
        archive["xl/_rels/workbook.xml.rels"] = Data("""
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\(relations)</Relationships>
            """.utf8)
        // Chuỗi chung có run định dạng và phiên âm, như Excel ghi khi gõ có định dạng.
        let items = shared.map { text -> String in
            "<si><r><rPr><b/></rPr><t xml:space=\"preserve\">\(escape(text))</t></r><rPh sb=\"0\" eb=\"1\"><t>PHIENAM</t></rPh></si>"
        }.joined()
        archive["xl/sharedStrings.xml"] = Data("""
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="\(shared.count)" uniqueCount="\(shared.count)">\(items)</sst>
            """.utf8)
        return try archive.data()
    }

    static func column(_ index: Int) -> String {
        var index = index + 1
        var name = ""
        while index > 0 {
            let rest = (index - 1) % 26
            name = String(UnicodeScalar(65 + rest)!) + name
            index = (index - 1) / 26
        }
        return name
    }

    private static func escape(_ text: String) -> String {
        text.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;").replacingOccurrences(of: "\"", with: "&quot;")
    }

    /// Bảng đủ tám cột như sổ của Vũ Xá, tên giả.
    static let standardHeader: [Cell] = ["STT", "Số tờ", "Số thửa", "Hộ", "Số phát hành", "Số vào sổ", "Ngày vào sổ", "Ghi chú"]
        .map { .shared($0) }
}

/// Thư mục gốc dữ liệu thật, chỉ để đo; không có thì các phép đo bỏ qua.
enum RealMapData {
    static let root: URL? = ProcessInfo.processInfo.environment["SMARTDOC_MAP_ROOT"].flatMap { path in
        FileManager.default.fileExists(atPath: path) ? URL(fileURLWithPath: path, isDirectory: true) : nil
    }
}

@Suite struct ParcelRegisterTests {
    @Test func readsTheStandardTableWithSharedStringsNumbersAndDates() throws {
        let sheet = FakeWorkbook.Sheet(name: "Thôn Thử", rows: [
            FakeWorkbook.standardHeader,
            [.number(1), .number(100), .number(25), .shared("Nguyễn Văn Thử"), .shared("da335796"), .shared("CH 00123"),
             .number(42000), .shared("Đã trả")],
            [.number(2), .number(101), .shared("12, 13"), .inline("Trần  Thị\nGiả"), .inline("AB 123456"), .number(456),
             .shared("05/06/2015"), .empty],
            [.number(3), .empty, .empty, .empty, .empty, .empty, .empty, .empty],
            [.number(4), .number(102), .number(7), .empty, .shared("X-12"), .empty, .empty, .empty],
        ])
        let entries = try ParcelRegister.read(data: FakeWorkbook.data([sheet]), commune: "Xã Thử")
        #expect(entries.count == 3)

        let first = try #require(entries.first)
        #expect(first.commune == "Xã Thử")
        #expect(first.hamlet == "Thôn Thử")
        #expect(first.row == 2)
        #expect(first.sheet == 100)
        #expect(first.parcels == [25])
        #expect(first.parcelText == "25")
        #expect(first.holder == "Nguyễn Văn Thử")
        #expect(first.serial == "DA 335796")
        #expect(first.bookNumber == "CH 00123")
        #expect(first.bookDate == "27/12/2014")
        #expect(first.note == "Đã trả")

        let second = entries[1]
        #expect(second.parcels == [12, 13])
        #expect(second.parcelText == "12, 13")
        #expect(second.holder == "Trần Thị Giả")
        #expect(second.serial == "AB 123456")
        #expect(second.bookNumber == "456")
        #expect(second.bookDate == "05/06/2015")
        #expect(second.note == nil)

        // Dòng chỉ có STT bị bỏ; dòng có thửa mà không có hộ vẫn giữ, seri lạ giữ nguyên chữ.
        let third = entries[2]
        #expect(third.row == 5)
        #expect(third.holder == "")
        #expect(third.parcels == [7])
        #expect(third.serial == "X-12")
    }

    @Test func findsTheHeaderBelowATitleInAnyOrderAndSkipsColumnNumbers() throws {
        let sheet = FakeWorkbook.Sheet(name: "Xóm Giả", rows: [
            [.shared("SỔ THEO DÕI CẤP GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT THÔN XÓM GIẢ NĂM 2015")],
            [],
            [.shared("Họ và tên chủ sử dụng"), .shared("Tờ số"), .shared("THỬA SỐ"), .shared("Số ban hành"), .shared("TT")],
            [.number(1), .number(2), .number(3), .number(4), .number(5)],
            [.inline("Lê Văn Mẫu"), .number(8), .inline("12+13"), .empty, .number(1)],
            [.inline("Phạm Thị Ví Dụ"), .inline("Tờ 9"), .inline("40-41"), .formula("cd 654321"), .number(2)],
            [.inline("Tổng cộng"), .empty, .empty, .empty, .empty],
            [.shared("Họ và tên chủ sử dụng"), .shared("Tờ số"), .shared("THỬA SỐ"), .shared("Số ban hành"), .shared("TT")],
            [.inline("Đỗ Văn Cuối"), .number(10), .number(1), .empty, .number(3)],
        ], firstRow: 1)
        let entries = try ParcelRegister.read(data: FakeWorkbook.data([sheet]), commune: "Xã Thử")
        #expect(entries.map(\.holder) == ["Lê Văn Mẫu", "Phạm Thị Ví Dụ", "Đỗ Văn Cuối"])
        #expect(entries.map(\.sheet) == [8, 9, 10])
        #expect(entries.map(\.parcels) == [[12, 13], [40, 41], [1]])
        #expect(entries.map(\.serial) == [nil, "CD 654321", nil])
        // Không có cột vào sổ, ghi chú.
        #expect(entries.allSatisfy { $0.bookNumber == nil && $0.bookDate == nil && $0.note == nil })
        #expect(entries.map(\.row) == [5, 6, 9])
    }

    @Test func mergesATwoRowHeader() throws {
        let sheet = FakeWorkbook.Sheet(name: "Thôn Hai Tầng", rows: [
            [.shared("STT"), .shared("Số hiệu"), .empty, .shared("Chủ sử dụng"), .shared("Ghi chú")],
            [.empty, .shared("Tờ"), .shared("Thửa"), .empty, .empty],
            [.number(1), .number(3), .number(30), .shared("Vũ Thị Mẫu"), .shared("tách thửa")],
        ])
        let entries = try ParcelRegister.read(data: FakeWorkbook.data([sheet]), commune: "Xã Thử")
        #expect(entries.count == 1)
        #expect(entries.first?.holder == "Vũ Thị Mẫu")
        #expect(entries.first?.sheet == 3)
        #expect(entries.first?.parcels == [30])
        #expect(entries.first?.note == "tách thửa")
    }

    @Test func eachWorksheetIsAHamletInWorkbookOrder() throws {
        let sheets = ["Thôn Đông", "Thôn Tây", "Biểu đồ trống"].enumerated().map { i, name in
            FakeWorkbook.Sheet(name: name, rows: i == 2 ? [[.shared("không có bảng")]] : [
                FakeWorkbook.standardHeader,
                [.number(1), .number(Double(i + 1)), .number(5), .shared("Hộ Giả \(i)")],
            ])
        }
        for absolute in [false, true] {
            let entries = try ParcelRegister.read(data: FakeWorkbook.data(sheets, absoluteTargets: absolute), commune: "Xã Thử")
            #expect(entries.map(\.hamlet) == ["Thôn Đông", "Thôn Tây"])
            #expect(entries.map(\.sheet) == [1, 2])
        }
    }

    @Test func dateSystemsAndColumnLetters() throws {
        #expect(ParcelRegister.excelDate(42000, date1904: false) == "27/12/2014")
        #expect(ParcelRegister.excelDate(36526, date1904: false) == "01/01/2000")
        #expect(ParcelRegister.excelDate(59, date1904: false) == "28/02/1900")
        #expect(ParcelRegister.excelDate(40000, date1904: true) == "07/07/2013")
        #expect(ParcelRegister.excelDate(0, date1904: false) == nil)
        #expect(ParcelRegister.WorksheetParser.column(of: "A1") == 0)
        #expect(ParcelRegister.WorksheetParser.column(of: "Z9") == 25)
        #expect(ParcelRegister.WorksheetParser.column(of: "AB12") == 27)
        #expect(FakeWorkbook.column(27) == "AB")

        let sheet = FakeWorkbook.Sheet(name: "Thôn 1904", rows: [
            FakeWorkbook.standardHeader,
            [.number(1), .number(1), .number(1), .shared("Hộ Giả"), .empty, .empty, .number(40000)],
        ])
        let entries = try ParcelRegister.read(data: FakeWorkbook.data([sheet], date1904: true), commune: "Xã Thử")
        #expect(entries.first?.bookDate == "07/07/2013")
    }

    @Test func headerLabelsAreRecognisedWithoutMarksOrCase() {
        #expect(ParcelRegister.role(ofHeader: "STT") == .index)
        #expect(ParcelRegister.role(ofHeader: "Số tờ") == .sheet)
        #expect(ParcelRegister.role(ofHeader: "TO SO") == .sheet)
        #expect(ParcelRegister.role(ofHeader: "số thửa") == .parcel)
        #expect(ParcelRegister.role(ofHeader: "Hộ") == .holder)
        #expect(ParcelRegister.role(ofHeader: "Tên chủ sử dụng") == .holder)
        #expect(ParcelRegister.role(ofHeader: "Số phát hành") == .serial)
        #expect(ParcelRegister.role(ofHeader: "So ban hanh") == .serial)
        #expect(ParcelRegister.role(ofHeader: "Số vào sổ") == .bookNumber)
        #expect(ParcelRegister.role(ofHeader: "Ngày vào sổ") == .bookDate)
        #expect(ParcelRegister.role(ofHeader: "Ghi chú") == .note)
        #expect(ParcelRegister.role(ofHeader: "Diện tích") == nil)
        #expect(ParcelRegister.integers(in: "12, 13") == [12, 13])
        #expect(ParcelRegister.integers(in: "12+13+12") == [12, 13])
        #expect(ParcelRegister.integers(in: "12 và 13") == [12, 13])
        #expect(ParcelRegister.integers(in: "") == [])
    }

    @Test func rejectsFilesThatAreNotWorkbooks() throws {
        #expect(throws: ParcelRegister.Failure.notWorkbook) {
            try ParcelRegister.read(data: Data("không phải zip".utf8), commune: "X")
        }
        var archive = DocxArchive()
        archive["[Content_Types].xml"] = Data("<Types/>".utf8)
        archive["word/document.xml"] = Data("<w:document/>".utf8)
        let word = try archive.data()
        #expect(throws: ParcelRegister.Failure.notWorkbook) {
            try ParcelRegister.read(data: word, commune: "X")
        }
        // Đọc từ file: xã là tên file bỏ đuôi, NFC.
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("register-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("Xã Thử".decomposedStringWithCanonicalMapping + ".xlsx")
        try FakeWorkbook.data([FakeWorkbook.Sheet(name: "T", rows: [FakeWorkbook.standardHeader,
                                                                    [.number(1), .number(1), .number(2), .shared("Hộ Giả")]])])
            .write(to: file)
        let entries = try ParcelRegister.read(xlsx: file)
        #expect(entries.first?.commune == "Xã Thử")
        #expect(entries.first?.commune.unicodeScalars.count == "Xã Thử".precomposedStringWithCanonicalMapping.unicodeScalars.count)
    }

    /// Đo trên ba sổ thật ở thư mục gốc; chỉ in số thống kê.
    @Test(.enabled(if: RealMapData.root != nil)) func measuresTheRealRegisters() throws {
        let root = try #require(RealMapData.root)
        let urls = MapCatalog.registers(root: root)
        #expect(urls.count >= 3)
        // Tờ có file trong danh mục, theo xã.
        let mapped = Set(try MapCatalog.scan(root: root).compactMap { file in
            file.sheet.map { "\(MapText.communeKey(file.commune))#\($0)" }
        })
        for (n, url) in urls.enumerated() {
            let data = try Data(contentsOf: url)
            let entries = try ParcelRegister.read(xlsx: url)
            // Cột nhận được ở từng trang tính.
            let archive = try DocxArchive(data: data)
            let workbook = try ParcelRegister.Workbook(archive: archive)
            var columns: [String] = []
            for sheet in workbook.sheets {
                let rows = try ParcelRegister.WorksheetParser.rows(archive[sheet.part]!, shared: workbook.sharedStrings)
                let header = rows.prefix(40).compactMap(ParcelRegister.headerRoles).first ?? [:]
                let roles = header.sorted { $0.key < $1.key }.map { "\($0.value)" }.joined(separator: ",")
                if !columns.contains(roles) { columns.append(roles) }
            }
            let hamlets = Dictionary(grouping: entries, by: \.hamlet).values.map(\.count).sorted()
            let withSheet = entries.filter { $0.sheet != nil }.count
            let withParcel = entries.filter { !$0.parcels.isEmpty }.count
            let withSerial = entries.filter { $0.serial.flatMap(Serial.init) != nil }.count
            let withHolder = entries.filter { !$0.holder.isEmpty }.count
            let multi = entries.filter { $0.parcels.count > 1 }.count
            let onMap = entries.filter { entry in
                entry.sheet.map { mapped.contains("\(MapText.communeKey(entry.commune))#\($0)") } ?? false
            }.count
            func pct(_ k: Int) -> String { entries.isEmpty ? "-" : String(format: "%.1f%%", Double(k) * 100 / Double(entries.count)) }
            print("[register \(n + 1)] trang tính \(workbook.sheets.count), dòng \(entries.count), dòng/thôn \(hamlets), có tờ \(pct(withSheet)), có thửa \(pct(withParcel)), nhiều thửa \(multi), có hộ \(pct(withHolder)), seri hợp lệ \(pct(withSerial)), tờ có file bản đồ \(pct(onMap)), cột \(columns)")
            #expect(entries.allSatisfy { !$0.holder.isEmpty || !$0.parcels.isEmpty })
        }
    }
}
