import Foundation

/// Hai loại tài liệu của một hồ sơ. `rawValue` là hậu tố trong tên file.
public enum DocumentKind: String, Codable, CaseIterable, Sendable {
    case gcn = "GCN"
    case gt = "GT"
}

/// Số seri GCN: 1–2 chữ cái (có thể là Đ) + 6–8 chữ số.
public struct Serial: Hashable, Codable, Sendable, CustomStringConvertible {
    public let letters: String
    public let digits: String

    private static let pattern = try! NSRegularExpression(pattern: #"^([A-ZĐ]{1,2})[ .\-:]*(\d{6,8})$"#)

    public init?(letters: String, digits: String) {
        self.init("\(letters) \(digits)")
    }

    /// Chuẩn hóa về chữ HOA; nhận `ab123456`, `AB 123456`, `AB-123456`.
    public init?(_ raw: String) {
        let text = raw.precomposedStringWithCanonicalMapping
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .uppercased()
        let ns = text as NSString
        guard let m = Self.pattern.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)) else {
            return nil
        }
        letters = ns.substring(with: m.range(at: 1))
        digits = ns.substring(with: m.range(at: 2))
    }

    public var description: String { "\(letters) \(digits)" }
    public var compact: String { letters + digits }

    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        let text = try c.decode(String.self)
        guard let s = Serial(text) else {
            throw DecodingError.dataCorruptedError(in: c, debugDescription: "Seri không hợp lệ")
        }
        self = s
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        try c.encode(description)
    }
}

public struct ParsedFileName: Hashable, Sendable {
    public let serial: Serial?
    /// Phần trước hậu tố, đã chuẩn hóa khoảng trắng; dùng ghép cặp khi seri không hợp lệ.
    public let rawKey: String
    public let kind: DocumentKind
    /// Đúng mẫu `<CHỮ> <SỐ>-<LOẠI>.pdf`.
    public let isCanonical: Bool
}

public enum Naming {
    public static func fileName(serial: Serial, kind: DocumentKind) -> String {
        "\(serial.description)-\(kind.rawValue).pdf"
    }

    private static let namePattern = try! NSRegularExpression(
        pattern: #"^(.*?)\s*-\s*(GCN|GT)$"#, options: [.caseInsensitive])

    /// Tên file của một hồ sơ đơn: `CHUACOGIAY_<mã xã>_<tờ>_<thửa>_GCN.pdf` (và `_GT`).
    private static let formNamePattern = try! NSRegularExpression(
        pattern: #"^(CHUACOGIAY_.+)_(GCN|GT)$"#, options: [.caseInsensitive])

    /// Đọc tên file theo cả kiểu chuẩn lẫn kiểu cũ ` - `. Trả nil nếu không phải GCN/GT.
    public static func parse(fileName: String) -> ParsedFileName? {
        let name = fileName.precomposedStringWithCanonicalMapping
        guard name.lowercased().hasSuffix(".pdf") else { return nil }
        let stem = String(name.dropLast(4))
        let ns = stem as NSString
        // Hồ sơ đơn mang mã thay cho số seri và nối loại giấy bằng gạch dưới. Chỉ nhận khi phần trước đúng là một mã đơn,
        // để tên lạ có chữ "_GCN" ở cuối không bị coi là đơn.
        if let m = formNamePattern.firstMatch(in: stem, range: NSRange(location: 0, length: ns.length)),
           let kind = DocumentKind(rawValue: ns.substring(with: m.range(at: 2)).uppercased()) {
            let code = ns.substring(with: m.range(at: 1)).uppercased()
            if LandForm.isCaseCode(code) { return ParsedFileName(serial: nil, rawKey: code, kind: kind, isCanonical: false) }
        }
        guard let m = namePattern.firstMatch(in: stem, range: NSRange(location: 0, length: ns.length)),
              let kind = DocumentKind(rawValue: ns.substring(with: m.range(at: 2)).uppercased())
        else { return nil }
        let raw = ns.substring(with: m.range(at: 1)).trimmingCharacters(in: .whitespaces)
        let serial = Serial(raw)
        let canonical = serial.map { Self.fileName(serial: $0, kind: kind) == name } ?? false
        return ParsedFileName(serial: serial, rawKey: raw.uppercased().replacingOccurrences(of: " ", with: ""),
                              kind: kind, isCanonical: canonical)
    }

    /// Lô tự động dùng chung một tên trong cả ngày, dạng `04.11.26`. Lô cũ tên `4.11.26` vẫn đọc được qua `batchDate`.
    public static func batchName(for date: Date, calendar: Calendar = Calendar(identifier: .gregorian)) -> String {
        let c = calendar.dateComponents([.day, .month, .year], from: date)
        return String(format: "%02d.%02d.%02d", c.day!, c.month!, c.year! % 100)
    }

    private static let batchDatePattern = try! NSRegularExpression(
        pattern: #"^([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{2}|[0-9]{4})(am|pm)?(?:-[0-9]+)?$"#, options: [.caseInsensitive])

    public enum BatchSession: String { case am, pm }

    public static func batchSession(from name: String) -> BatchSession? {
        let text = name.trimmingCharacters(in: .whitespacesAndNewlines) as NSString
        guard let match = batchDatePattern.firstMatch(in: text as String, range: NSRange(location: 0, length: text.length)),
              match.range(at: 4).location != NSNotFound else { return nil }
        return BatchSession(rawValue: text.substring(with: match.range(at: 4)).lowercased())
    }

    /// Đọc ngày ghi trong tên lô, kể cả lô sáng/chiều và lô đánh số từ bản cũ.
    public static func batchDate(from name: String, calendar: Calendar = Calendar(identifier: .gregorian)) -> Date? {
        let text = name.trimmingCharacters(in: .whitespacesAndNewlines) as NSString
        guard let match = batchDatePattern.firstMatch(in: text as String, range: NSRange(location: 0, length: text.length)),
              let day = Int(text.substring(with: match.range(at: 1))),
              let month = Int(text.substring(with: match.range(at: 2))),
              let year = Int(text.substring(with: match.range(at: 3))) else { return nil }
        let fullYear = match.range(at: 3).length == 2 ? 2000 + year : year
        let parts = DateComponents(year: fullYear, month: month, day: day)
        guard parts.isValidDate(in: calendar) else { return nil }
        return calendar.date(from: parts)
    }

    /// Bỏ ký tự làm tên lô không dùng được làm tên thư mục.
    public static func sanitizedBatchName(_ raw: String) -> String {
        var s = raw.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines)
        s = s.replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: ":", with: "-")
        while s.hasPrefix(".") { s.removeFirst() }
        return s.isEmpty ? "lo-chua-dat-ten" : s
    }
}
