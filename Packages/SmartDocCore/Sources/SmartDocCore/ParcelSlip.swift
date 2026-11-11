import Foundation

/// Một dòng của phiếu kê thửa (viết tay hay gõ nhanh): đủ để điền một dòng của bảng thửa trên đơn.
public struct ParcelSlipRow: Codable, Equatable, Sendable, Identifiable {
    public var id: UUID
    /// Số tờ bản đồ, số thửa, diện tích: chữ như trên phiếu ("773,4").
    public var sheet: String
    public var number: String
    public var area: String
    /// Xứ đồng hay tên khu ruộng ghi trên phiếu; rỗng khi phiếu không có.
    public var place: String
    public var note: String
    /// Dòng có chỗ đọc chưa chắc: giao diện tô lên để người dùng đối chiếu với ảnh.
    public var unsure: Bool

    public init(id: UUID = UUID(), sheet: String = "", number: String = "", area: String = "", place: String = "",
                note: String = "", unsure: Bool = false) {
        self.id = id
        self.sheet = sheet
        self.number = number
        self.area = area
        self.place = place
        self.note = note
        self.unsure = unsure
    }
}

/// Kết quả đọc một phiếu kê.
public struct ParcelSlipReading: Equatable, Sendable {
    public var rows: [ParcelSlipRow]
    /// Họ tên ghi trên phiếu, nếu đọc được.
    public var holderName: String
    /// Lời nhắn của bộ đọc cho người dùng (ví dụ "dòng 6 bị mờ"); rỗng khi không có gì.
    public var remarks: String

    public init(rows: [ParcelSlipRow], holderName: String = "", remarks: String = "") {
        self.rows = rows
        self.holderName = holderName
        self.remarks = remarks
    }
}

/// Gõ hoặc dán nhanh nhiều thửa: mỗi dòng một thửa.
public enum ParcelQuickEntry {
    /// Gõ nhanh: mỗi dòng một thửa "tờ thửa diện tích [xứ đồng]", ngăn bằng dấu cách, tab, dấu chấm phẩy hoặc dấu "|".
    ///
    /// - Số thứ tự đầu dòng ("1.", "1)", "1,", hoặc cột số đứng trước tờ, thửa, diện tích) bị bỏ.
    /// - Diện tích nhận "773,4", "773.4", "520"; dấu chấm thập phân đổi thành dấu phẩy. Xứ đồng gõ trước hay sau diện
    ///   tích đều được.
    /// - Dán từ Excel có dòng tiêu đề ("STT / Số tờ / Số thửa / …") thì cột xếp theo tiêu đề, dòng tiêu đề bị bỏ.
    /// - Dòng thiếu tờ, thửa hay diện tích vẫn ra một dòng, `unsure = true`, `note` nói thiếu gì.
    public static func parse(_ text: String) -> [ParcelSlipRow] {
        var rows: [ParcelSlipRow] = []
        var columns: [Column]?
        var lines: [[String]] = []
        for raw in text.precomposedStringWithCanonicalMapping.components(separatedBy: .newlines) {
            guard !LandForm.tidy(raw).isEmpty else { continue }
            var fields = split(raw)
            if isHeader(fields) {
                // Tiêu đề của bảng dán vào: nhớ thứ tự cột. Tiêu đề gõ bằng dấu cách thì không tách được cột, chỉ bỏ dòng.
                columns = raw.contains(where: { delimiters.contains($0) }) ? fields.map(Column.init(heading:)) : nil
                continue
            }
            if isColumnNumbers(fields) { continue }
            if let first = fields.first(where: { !$0.isEmpty }), isSummary(first) { continue }
            if let columns {
                if let row = row(fields, columns: columns) { rows.append(row) }
                continue
            }
            // "1." hay "1)" đứng riêng ở đầu dòng là số thứ tự.
            if let first = fields.first, first.range(of: #"^\d+[.),]$"#, options: .regularExpression) != nil {
                fields.removeFirst()
            }
            lines.append(fields)
        }
        let numbered = hasIndexColumn(lines)
        for fields in lines { rows.append(row(fields, numbered: numbered)) }
        return rows
    }

    // MARK: Tách dòng

    private static let delimiters: [Character] = ["\t", ";", "|"]

    /// Các ô của một dòng. Có tab (dán từ Excel), dấu chấm phẩy hay dấu "|" thì tách theo dấu đó và giữ ô trống; không
    /// thì tách theo khoảng trắng.
    private static func split(_ line: String) -> [String] {
        guard let delimiter = delimiters.first(where: { line.contains($0) }) else {
            return line.split(whereSeparator: \.isWhitespace).map(String.init)
        }
        var fields = line.split(separator: delimiter, omittingEmptySubsequences: false).map { LandForm.tidy(String($0)) }
        // "| 7 | 12 |" kiểu bảng Markdown: bỏ ô rỗng ngoài cùng; ô rỗng cuối dòng của Excel cũng bỏ.
        if delimiter == "|", fields.first?.isEmpty == true { fields.removeFirst() }
        while fields.last?.isEmpty == true { fields.removeLast() }
        return fields
    }

    private static func folded(_ text: String) -> String { LandForm.tidy(text).lowercased() }

    /// Dòng tiêu đề: không có chữ số nào (trừ đơn vị "m2") và có tên cột quen thuộc.
    private static func isHeader(_ fields: [String]) -> Bool {
        let line = folded(fields.joined(separator: " ")).replacingOccurrences(of: "m2", with: "m")
            .replacingOccurrences(of: "m²", with: "m")
        guard !line.contains(where: \.isNumber) else { return false }
        return ["stt", "số tờ", "tờ bản đồ", "số thửa", "thửa đất", "diện tích"].contains { line.contains($0) }
            || fields.map(folded).contains { ["tờ", "thửa"].contains($0) }
    }

    /// Hàng đánh số cột "(1) (2) (3) …" của bảng trên đơn.
    private static func isColumnNumbers(_ fields: [String]) -> Bool {
        let filled = fields.filter { !$0.isEmpty }
        return !filled.isEmpty && filled.allSatisfy { $0.range(of: #"^\(\d+\)$"#, options: .regularExpression) != nil }
    }

    /// Dòng "Tổng", "Cộng" cuối bảng không phải một thửa.
    private static func isSummary(_ first: String) -> Bool {
        let text = folded(first)
        return text.hasPrefix("tổng") || text.hasPrefix("cộng")
    }

    private enum Column {
        case index, sheet, number, area, place, note, other

        init(heading: String) {
            let text = ParcelQuickEntry.folded(heading)
            // "Địa chỉ thửa đất", "Diện tích thửa" có chữ "thửa" mà không phải cột số thửa: xét các cột đó trước.
            if text.contains("stt") || text.contains("thứ tự") || text == "tt" {
                self = .index
            } else if text.contains("diện tích") || text.contains("m2") || text.contains("m²") || text == "dt" {
                self = .area
            } else if ["xứ đồng", "địa danh", "địa chỉ", "cánh đồng", "khu vực", "vị trí"].contains(where: text.contains) {
                self = .place
            } else if text.contains("ghi chú") {
                self = .note
            } else if text.contains("thửa") {
                self = .number
            } else if text.contains("tờ") {
                self = .sheet
            } else {
                self = .other
            }
        }
    }

    // MARK: Nhận dạng ô

    /// Số tờ, số thửa: tối đa 5 chữ số, thêm được một chữ cái ("12", "45a"), như mã hồ sơ đơn chấp nhận.
    private static func isIdentifier(_ text: String) -> Bool {
        text.range(of: #"^\d{1,5}[A-Za-z]?$"#, options: .regularExpression) != nil
    }

    /// Diện tích: số nguyên hay số thập phân, có thể kèm "m2".
    private static func isArea(_ text: String) -> Bool {
        text.range(of: #"^\d+(?:[.,]\d+)*(?:\s*m[2²])?$"#, options: [.regularExpression, .caseInsensitive]) != nil
    }

    /// Giữ chữ người gõ; bỏ đơn vị, và một dấu chấm thập phân duy nhất thì đổi thành dấu phẩy như cách ghi trên đơn.
    private static func area(_ text: String) -> String {
        var value = LandForm.tidy(text)
        if let unit = value.range(of: #"\s*m[2²]$"#, options: [.regularExpression, .caseInsensitive]) {
            value.removeSubrange(unit)
        }
        if !value.contains(","), value.filter({ $0 == "." }).count == 1 {
            value = value.replacingOccurrences(of: ".", with: ",")
        }
        return value
    }

    /// Cột đầu của các dòng là số thứ tự chứ không phải số tờ: sau nó còn đủ tờ, thửa và một ô diện tích, và hoặc ô diện
    /// tích đứng ngay sau thửa (bốn số liền nhau), hoặc cột đầu đếm liên tiếp qua các dòng.
    private static func hasIndexColumn(_ lines: [[String]]) -> Bool {
        guard !lines.isEmpty else { return false }
        let shaped = lines.allSatisfy { fields in
            fields.count >= 4 && fields[0].allSatisfy(\.isNumber) && !fields[0].isEmpty && isIdentifier(fields[1])
                && isIdentifier(fields[2]) && fields[3...].contains(where: isArea)
        }
        guard shaped else { return false }
        if lines.allSatisfy({ isArea($0[3]) }) { return true }
        let indexes = lines.compactMap { Int($0[0]) }
        return indexes.count >= 2 && zip(indexes, indexes.dropFirst()).allSatisfy { $1 == $0 + 1 }
    }

    // MARK: Dựng dòng

    private static func finished(sheet: String, number: String, area: String, place: String, note: String) -> ParcelSlipRow {
        var missing: [String] = []
        if sheet.isEmpty { missing.append("số tờ") }
        if number.isEmpty { missing.append("số thửa") }
        if area.isEmpty { missing.append("diện tích") }
        var doubts: [String] = []
        if !missing.isEmpty { doubts.append("Thiếu " + missing.joined(separator: ", ")) }
        if (!sheet.isEmpty && !isIdentifier(sheet)) || (!number.isEmpty && !isIdentifier(number)) {
            doubts.append("Số tờ hoặc số thửa không đúng dạng số")
        }
        let remark = ([note] + doubts).filter { !$0.isEmpty }.joined(separator: ". ")
        return ParcelSlipRow(sheet: sheet, number: number, area: area, place: place, note: remark, unsure: !doubts.isEmpty)
    }

    /// Dòng không có tiêu đề: tờ, thửa rồi tới diện tích và xứ đồng.
    private static func row(_ fields: [String], numbered: Bool) -> ParcelSlipRow {
        var fields = numbered ? Array(fields.dropFirst()) : fields
        // Hai ô mà ô sau là số thập phân: người dùng bỏ số tờ, gõ "thửa diện tích".
        if fields.count == 2, isArea(fields[1]), !isIdentifier(fields[1]) { fields.insert("", at: 0) }
        if fields.count == 1 { fields.insert("", at: 0) }
        let sheet = fields.first ?? "", number = fields.count > 1 ? fields[1] : ""
        var rest = Array(fields.dropFirst(2))
        var found = ""
        if let first = rest.first, isArea(first) {
            found = rest.removeFirst()
        } else if let last = rest.lastIndex(where: isArea) {
            found = rest.remove(at: last)
        }
        let place = LandForm.tidy(rest.filter { !$0.isEmpty }.joined(separator: " "))
        return finished(sheet: LandForm.tidy(sheet), number: LandForm.tidy(number), area: area(found), place: place,
                        note: "")
    }

    /// Dòng của bảng có tiêu đề: mỗi ô vào đúng cột của nó. Dòng không có gì ở các cột đã biết thì bỏ (nil).
    private static func row(_ fields: [String], columns: [Column]) -> ParcelSlipRow? {
        var sheet = "", number = "", found = "", places: [String] = [], notes: [String] = []
        for (column, field) in zip(columns, fields) where !field.isEmpty {
            switch column {
            case .sheet: sheet = field
            case .number: number = field
            case .area: found = field
            case .place: places.append(field)
            case .note: notes.append(field)
            case .index, .other: break
            }
        }
        guard !(sheet.isEmpty && number.isEmpty && found.isEmpty && places.isEmpty) else { return nil }
        return finished(sheet: sheet, number: number, area: area(found), place: places.joined(separator: ", "),
                        note: notes.joined(separator: ". "))
    }
}

extension LandParcel {
    /// Một dòng phiếu thành một thửa của đơn; địa chỉ, loại đất, thời hạn, nguồn gốc lấy từ `defaults` (dòng mẫu).
    public init(row: ParcelSlipRow, defaults: LandParcel = LandParcel()) {
        self.init(row: row, defaults: defaults, placePrefix: false)
    }

    /// Như trên, và khi `placePrefix` thì ghép xứ đồng của dòng vào đầu địa chỉ ("Xứ đồng Cửa Mẫu, Thôn Đồng Mẫu, …").
    public init(row: ParcelSlipRow, defaults: LandParcel = LandParcel(), placePrefix: Bool) {
        var address = defaults.address
        let place = LandForm.tidy(row.place)
        if placePrefix, !place.isEmpty {
            // Phiếu ghi sẵn "Xứ đồng …" thì không thêm chữ đó lần nữa.
            let named = place.lowercased().hasPrefix("xứ đồng") ? place : "Xứ đồng \(place)"
            let rest = LandForm.tidy(defaults.address)
            address = rest.isEmpty ? named : "\(named), \(rest)"
        }
        self.init(number: row.number, sheet: row.sheet, address: address, area: row.area,
                  landUse: defaults.landUse, term: defaults.term, origin: defaults.origin)
    }
}
