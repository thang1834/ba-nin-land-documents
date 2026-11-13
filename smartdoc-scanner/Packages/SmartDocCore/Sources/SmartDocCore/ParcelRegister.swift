import Foundation

// Sổ theo dõi cấp GCN của một xã: file Excel (.xlsx) mỗi trang tính một thôn, mỗi dòng một hộ: STT, Số tờ, Số thửa, Hộ,
// Số phát hành, Số vào sổ, Ngày vào sổ, Ghi chú. Các file không giống hệt nhau: có file thiếu cột seri, có file ghi
// "Tờ số"/"Thửa số", "Số ban hành", dòng tiêu đề có thể không ở dòng 1, có thể có dòng tên bảng ở trên và dòng đánh số
// cột (1, 2, 3…) ở dưới. Cột được nhận theo chữ ở dòng tiêu đề chứ không theo vị trí.
//
// Đọc gói ZIP bằng `DocxArchive`, XML bằng `XMLParser`, không cần thư viện ngoài.

public enum ParcelRegister {
    public enum Failure: LocalizedError, Equatable {
        case notWorkbook
        case corrupted
        case tooLarge

        public var errorDescription: String? {
            switch self {
            case .notWorkbook: return "File không phải bảng tính Excel (.xlsx)."
            case .corrupted: return "File Excel bị hỏng."
            case .tooLarge: return "File Excel quá lớn."
            }
        }
    }

    /// Mọi dòng có hộ hoặc có thửa của mọi trang tính. `commune` là tên file bỏ đuôi, `hamlet` là tên trang tính.
    public static func read(xlsx url: URL) throws -> [ParcelRegisterEntry] {
        let data = try Data(contentsOf: url)
        return try read(data: data, commune: MapCatalog.commune(ofRegister: url))
    }

    static func read(data: Data, commune: String) throws -> [ParcelRegisterEntry] {
        let archive: DocxArchive
        do {
            archive = try DocxArchive(data: data)
        } catch DocxArchive.Failure.notAnArchive {
            throw Failure.notWorkbook
        } catch DocxArchive.Failure.tooLarge {
            throw Failure.tooLarge
        } catch {
            throw Failure.corrupted
        }
        let workbook = try Workbook(archive: archive)
        let commune = commune.precomposedStringWithCanonicalMapping
        var entries: [ParcelRegisterEntry] = []
        for sheet in workbook.sheets {
            guard let xml = archive[sheet.part] else { continue }
            let rows = try WorksheetParser.rows(xml, shared: workbook.sharedStrings)
            entries += Self.entries(rows: rows, commune: commune, hamlet: sheet.name, date1904: workbook.date1904)
        }
        return entries
    }

    // MARK: - Cột

    enum Role: Hashable {
        case index, sheet, parcel, holder, serial, bookNumber, bookDate, note
    }

    /// Vai trò của một ô tiêu đề, theo chữ đã bỏ dấu. Thứ tự kiểm tra quan trọng: "Ngày vào sổ" có cả "vao so".
    static func role(ofHeader text: String) -> Role? {
        let folded = MapText.fold(text)
        guard folded.count <= 40 else { return nil }
        let words = folded.split { !$0.isLetter && !$0.isNumber }.map(String.init)
        guard !words.isEmpty else { return nil }
        let joined = words.joined(separator: " ")
        if joined.contains("ghi chu") { return .note }
        if joined.contains("phat hanh") || joined.contains("ban hanh") || words.contains("seri") || words.contains("serial") {
            return .serial
        }
        if words.contains("ngay") { return .bookDate }
        if joined.contains("vao so") { return .bookNumber }
        if words.contains("gcn") || joined.contains("giay chung nhan") { return .serial }
        if words.contains("thua") { return .parcel }
        if words.contains("to") { return .sheet }
        if words == ["stt"] || words == ["tt"] || joined.hasPrefix("so thu tu") { return .index }
        if words.first == "ho" || joined.contains("chu su dung") || joined.contains("ten chu") || joined.contains("nguoi su dung")
            || words == ["ten"] || words == ["chu"] {
            return .holder
        }
        return nil
    }

    /// Cột theo vai trò của một dòng, nếu dòng đó trông như dòng tiêu đề: ít nhất hai vai trò dữ liệu, trong đó có thửa
    /// hoặc hộ, và không có ô số (dòng dữ liệu nào cũng có STT hay số tờ, số thửa là số).
    static func headerRoles(_ row: Row) -> [Int: Role]? {
        guard !row.cells.values.contains(where: \.isNumber) else { return nil }
        let roles = labelRoles(row)
        let found = Set(roles.values).subtracting([.index])
        guard found.count >= 2, found.contains(.parcel) || found.contains(.holder) else { return nil }
        return roles
    }

    private static func labelRoles(_ row: Row) -> [Int: Role] {
        var roles: [Int: Role] = [:]
        var taken: Set<Role> = []
        for (column, cell) in row.cells.sorted(by: { $0.key < $1.key }) {
            guard case .text(let text) = cell, let role = role(ofHeader: text), !taken.contains(role) else { continue }
            roles[column] = role
            taken.insert(role)
        }
        return roles
    }

    // MARK: - Dòng

    static func entries(rows: [Row], commune: String, hamlet: String, date1904: Bool) -> [ParcelRegisterEntry] {
        // Tìm dòng tiêu đề trong mấy chục dòng đầu.
        guard let headerAt = rows.prefix(40).firstIndex(where: { headerRoles($0) != nil }),
              var columns = headerRoles(rows[headerAt]) else { return [] }
        var start = headerAt + 1
        // Tiêu đề hai tầng: dòng liền trên hoặc liền dưới không có ô số mà có nhãn ở cột còn trống.
        func merge(_ row: Row) -> Bool {
            guard !row.cells.values.contains(where: \.isNumber) else { return false }
            let extra = labelRoles(row).filter { columns[$0.key] == nil && !columns.values.contains($0.value) }
            guard !extra.isEmpty else { return false }
            columns.merge(extra) { old, _ in old }
            return true
        }
        if headerAt > 0, rows[headerAt - 1].number == rows[headerAt].number - 1 { _ = merge(rows[headerAt - 1]) }
        if start < rows.count, rows[start].number == rows[headerAt].number + 1, merge(rows[start]) { start += 1 }

        let byRole = Dictionary(columns.map { ($0.value, $0.key) }, uniquingKeysWith: { first, _ in first })
        let hamlet = hamlet.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines)
        var entries: [ParcelRegisterEntry] = []
        for row in rows[start...] {
            if isColumnNumbering(row) || headerRoles(row) != nil { continue }
            func cell(_ role: Role) -> Cell? { byRole[role].flatMap { row.cells[$0] } }

            let parcelText = cell(.parcel).map(\.plainText) ?? ""
            let parcels = integers(in: parcelText)
            let holder = cell(.holder).map { collapse($0.plainText) } ?? ""
            guard !holder.isEmpty || !parcels.isEmpty else { continue }
            // Dòng cộng cuối bảng.
            if parcels.isEmpty, ["tong", "tong cong", "cong"].contains(MapText.fold(holder)) { continue }

            let sheet: Int?
            switch cell(.sheet) {
            case .number(let value)?: sheet = value > 0 && value < 100_000 && value == value.rounded() ? Int(value) : nil
            case .text(let text)?: sheet = integers(in: text).first
            case nil: sheet = nil
            }
            let serial = cell(.serial).map(\.plainText).flatMap(nonEmpty).map { Serial($0)?.description ?? $0 }
            let bookNumber = cell(.bookNumber).map(\.plainText).flatMap(nonEmpty)
            let bookDate: String?
            switch cell(.bookDate) {
            case .number(let value)?: bookDate = excelDate(value, date1904: date1904) ?? Cell.number(value).plainText
            case let other?: bookDate = nonEmpty(other.plainText)
            case nil: bookDate = nil
            }
            let note = cell(.note).map { collapse($0.plainText) }.flatMap(nonEmpty)
            entries.append(ParcelRegisterEntry(commune: commune, hamlet: hamlet, row: row.number, sheet: sheet,
                                               parcels: parcels, parcelText: parcelText, holder: holder, serial: serial,
                                               bookNumber: bookNumber, bookDate: bookDate, note: note))
        }
        return entries
    }

    /// Dòng đánh số cột dưới tiêu đề: "1 2 3 4 …" hoặc "(1) (2) (3) …", tăng đều từng một.
    static func isColumnNumbering(_ row: Row) -> Bool {
        let values = row.cells.sorted { $0.key < $1.key }.map(\.value.plainText)
            .map { $0.trimmingCharacters(in: CharacterSet(charactersIn: "() ")) }
            .filter { !$0.isEmpty }
        guard values.count >= 3 else { return false }
        let numbers = values.compactMap { Int($0) }
        guard numbers.count == values.count else { return false }
        return zip(numbers, numbers.dropFirst()).allSatisfy { $1 == $0 + 1 }
    }

    /// Mọi số nguyên trong ô số thửa: "12, 13", "12+13", "12-13", "12 và 13" đều là [12, 13]. Bỏ trùng, giữ thứ tự.
    static func integers(in text: String) -> [Int] {
        var result: [Int] = []
        var digits = ""
        func flush() {
            if let value = Int(digits), value > 0, value < 1_000_000, !result.contains(value) { result.append(value) }
            digits = ""
        }
        for character in text {
            if let ascii = character.asciiValue, (48...57).contains(ascii) {
                digits.append(character)
            } else {
                flush()
            }
        }
        flush()
        return result
    }

    private static func nonEmpty(_ text: String) -> String? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    /// Gộp khoảng trắng và xuống dòng trong ô thành một dấu cách.
    static func collapse(_ text: String) -> String {
        text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// Ngày kiểu số của Excel → "dd/MM/yyyy". Hệ 1900 tính cả ngày 29/02/1900 không có thật (lỗi giữ lại từ Lotus).
    static func excelDate(_ serial: Double, date1904: Bool) -> String? {
        guard serial >= 1, serial < 2_958_466 else { return nil }
        var days = Int(serial.rounded(.down))
        var components = DateComponents(year: 1899, month: 12, day: 30)
        if date1904 {
            components = DateComponents(year: 1904, month: 1, day: 1)
        } else if days < 61 {
            days += 1
        }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        guard let base = calendar.date(from: components),
              let date = calendar.date(byAdding: .day, value: days, to: base) else { return nil }
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        guard let year = parts.year, let month = parts.month, let day = parts.day else { return nil }
        return String(format: "%02d/%02d/%04d", day, month, year)
    }

    // MARK: - Ô và dòng

    enum Cell: Equatable {
        case text(String)
        case number(Double)

        var isNumber: Bool {
            if case .number = self { return true }
            return false
        }

        /// Chữ của ô: số nguyên không kèm ".0".
        var plainText: String {
            switch self {
            case .text(let text): return text.trimmingCharacters(in: .whitespacesAndNewlines)
            case .number(let value):
                if value == value.rounded(), abs(value) < 1e15 { return String(Int64(value)) }
                return String(value)
            }
        }
    }

    struct Row: Equatable {
        /// Số dòng trong trang tính, 1 là dòng đầu.
        var number: Int
        /// Theo cột, 0 là cột A. Chỉ có ô có giá trị.
        var cells: [Int: Cell]
    }

    // MARK: - Gói xlsx

    struct Workbook {
        struct Sheet {
            var name: String
            var part: String
        }

        var sheets: [Sheet] = []
        var sharedStrings: [String] = []
        var date1904 = false

        init(archive: DocxArchive) throws {
            // Gói trỏ tới workbook qua _rels/.rels; thiếu thì theo chỗ quen thuộc.
            var workbookPart = "xl/workbook.xml"
            if let rels = archive["_rels/.rels"],
               let main = Relationships.parse(rels, base: "").first(where: { $0.type.hasSuffix("/officeDocument") }) {
                workbookPart = main.target
            }
            guard let workbookXML = archive[workbookPart] else { throw Failure.notWorkbook }
            let folder = (workbookPart as NSString).deletingLastPathComponent
            let relsPart = (folder.isEmpty ? "" : folder + "/") + "_rels/" + (workbookPart as NSString).lastPathComponent + ".rels"
            let relationships = archive[relsPart].map { Relationships.parse($0, base: folder) } ?? []
            let targets = Dictionary(relationships.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })

            let listing = WorkbookParser()
            guard listing.parse(workbookXML) else { throw Failure.corrupted }
            date1904 = listing.date1904
            for entry in listing.sheets {
                // Chỉ trang tính; trang biểu đồ không có dòng.
                guard let target = targets[entry.relationship], target.type.hasSuffix("/worksheet") else { continue }
                sheets.append(Sheet(name: entry.name, part: target.target))
            }
            let sharedPart = relationships.first(where: { $0.type.hasSuffix("/sharedStrings") })?.target ?? "xl/sharedStrings.xml"
            if let shared = archive[sharedPart] {
                let parser = SharedStringsParser()
                guard parser.parse(shared) else { throw Failure.corrupted }
                sharedStrings = parser.strings
            }
        }
    }

    struct Relationship {
        var id: String
        var type: String
        var target: String
    }

    /// Tên phần tử bỏ tiền tố không gian tên ("x:row" → "row"): vài phần mềm xuất xlsx có tiền tố.
    static func local(_ name: String) -> Substring {
        name.split(separator: ":").last ?? Substring(name)
    }

    final class Relationships: NSObject, XMLParserDelegate {
        private var items: [Relationship] = []
        private var base = ""

        static func parse(_ data: Data, base: String) -> [Relationship] {
            let delegate = Relationships()
            delegate.base = base
            let parser = XMLParser(data: data)
            parser.shouldResolveExternalEntities = false
            parser.delegate = delegate
            _ = parser.parse()
            return delegate.items
        }

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?,
                    qualifiedName qName: String?, attributes: [String: String] = [:]) {
            guard ParcelRegister.local(elementName) == "Relationship", attributes["TargetMode"] != "External",
                  let id = attributes["Id"], let target = attributes["Target"] else { return }
            items.append(Relationship(id: id, type: attributes["Type"] ?? "", target: resolve(target)))
        }

        /// Đường dẫn trong gói: "/xl/…" tính từ gốc, còn lại tính từ thư mục của phần chứa quan hệ.
        private func resolve(_ target: String) -> String {
            var parts: [Substring] = target.hasPrefix("/") ? [] : base.split(separator: "/")
            for part in target.split(separator: "/") {
                if part == ".." { _ = parts.popLast() } else if part != "." { parts.append(part) }
            }
            return parts.joined(separator: "/")
        }
    }

    final class WorkbookParser: NSObject, XMLParserDelegate {
        var sheets: [(name: String, relationship: String)] = []
        var date1904 = false

        func parse(_ data: Data) -> Bool {
            let parser = XMLParser(data: data)
            parser.shouldResolveExternalEntities = false
            parser.delegate = self
            return parser.parse()
        }

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?,
                    qualifiedName qName: String?, attributes: [String: String] = [:]) {
            switch ParcelRegister.local(elementName) {
            case "workbookPr":
                date1904 = ["1", "true"].contains(attributes["date1904"] ?? "")
            case "sheet":
                // Thuộc tính quan hệ thường là "r:id" nhưng tiền tố tuỳ file.
                guard let name = attributes["name"],
                      let id = attributes.first(where: { $0.key == "id" || $0.key.hasSuffix(":id") })?.value else { return }
                sheets.append((name, id))
            default:
                break
            }
        }
    }

    /// `<si>` gồm một `<t>` hoặc nhiều run `<r><t>`; bỏ phiên âm `<rPh>`.
    final class SharedStringsParser: NSObject, XMLParserDelegate {
        var strings: [String] = []
        private var current: String?
        private var inText = false
        private var phonetic = 0

        func parse(_ data: Data) -> Bool {
            let parser = XMLParser(data: data)
            parser.shouldResolveExternalEntities = false
            parser.delegate = self
            return parser.parse()
        }

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?,
                    qualifiedName qName: String?, attributes: [String: String] = [:]) {
            switch ParcelRegister.local(elementName) {
            case "si": current = ""
            case "rPh": phonetic += 1
            case "t": inText = current != nil && phonetic == 0
            default: break
            }
        }

        func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName qName: String?) {
            switch ParcelRegister.local(elementName) {
            case "si":
                strings.append((current ?? "").precomposedStringWithCanonicalMapping)
                current = nil
            case "rPh": phonetic -= 1
            case "t": inText = false
            default: break
            }
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) {
            if inText { current?.append(string) }
        }
    }

    /// Dòng của một trang tính: ô chữ (bảng chung, chữ trong ô, chữ của công thức), ô số, ô ngày ISO, ô đúng/sai.
    final class WorksheetParser: NSObject, XMLParserDelegate {
        private let shared: [String]
        private(set) var rows: [Row] = []
        private var row: Row?
        private var nextRow = 1
        private var column = 0
        private var cellType = ""
        private var value: String?
        private var inline: String?
        private var collecting: Collecting = .none
        private var phonetic = 0
        private var bad = false

        private enum Collecting { case none, value, inline }

        init(shared: [String]) {
            self.shared = shared
        }

        static func rows(_ data: Data, shared: [String]) throws -> [Row] {
            let delegate = WorksheetParser(shared: shared)
            let parser = XMLParser(data: data)
            parser.shouldResolveExternalEntities = false
            parser.delegate = delegate
            guard parser.parse(), !delegate.bad else { throw Failure.corrupted }
            return delegate.rows
        }

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?,
                    qualifiedName qName: String?, attributes: [String: String] = [:]) {
            switch ParcelRegister.local(elementName) {
            case "row":
                let number = attributes["r"].flatMap(Int.init) ?? nextRow
                row = Row(number: number, cells: [:])
                nextRow = number + 1
                column = 0
            case "c":
                if let reference = attributes["r"], let at = Self.column(of: reference) { column = at }
                cellType = attributes["t"] ?? "n"
                value = nil
                inline = nil
            case "v":
                collecting = .value
                value = ""
            case "is":
                inline = ""
            case "rPh":
                phonetic += 1
            case "t":
                if inline != nil, phonetic == 0 { collecting = .inline }
            default:
                break
            }
        }

        func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName qName: String?) {
            switch ParcelRegister.local(elementName) {
            case "v", "t":
                collecting = .none
            case "rPh":
                phonetic -= 1
            case "c":
                if let cell = makeCell() { row?.cells[column] = cell }
                column += 1
            case "row":
                if let row, !row.cells.isEmpty { rows.append(row) }
                row = nil
            default:
                break
            }
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) {
            switch collecting {
            case .value: value?.append(string)
            case .inline: inline?.append(string)
            case .none: break
            }
        }

        private func makeCell() -> Cell? {
            let text: String?
            switch cellType {
            case "s":
                guard let index = value.flatMap({ Int($0.trimmingCharacters(in: .whitespaces)) }) else { return nil }
                guard shared.indices.contains(index) else { bad = true; return nil }
                text = shared[index]
            case "inlineStr":
                text = inline
            case "str", "b":
                text = value
            case "e":
                return nil
            case "d":
                // Ngày ISO 8601 ("2015-03-12T00:00:00"): đổi về dd/MM/yyyy.
                guard let value else { return nil }
                let parts = value.prefix(10).split(separator: "-").compactMap { Int($0) }
                text = parts.count == 3 ? String(format: "%02d/%02d/%04d", parts[2], parts[1], parts[0]) : value
            default:
                guard let raw = value?.trimmingCharacters(in: .whitespaces), !raw.isEmpty else { return nil }
                guard let number = Double(raw) else { return .text(raw) }
                return .number(number)
            }
            guard let text = text?.precomposedStringWithCanonicalMapping,
                  !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
            return .text(text)
        }

        /// "AB12" → 27 (cột 0 là A).
        static func column(of reference: String) -> Int? {
            var result = 0
            var seen = false
            for scalar in reference.unicodeScalars {
                guard let ascii = scalar.properties.uppercaseMapping.unicodeScalars.first?.value, (65...90).contains(ascii) else { break }
                result = result * 26 + Int(ascii - 64)
                seen = true
            }
            return seen ? result - 1 : nil
        }
    }
}
