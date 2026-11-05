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

    /// Đọc tên file theo cả kiểu chuẩn lẫn kiểu cũ ` - `. Trả nil nếu không phải GCN/GT.
    public static func parse(fileName: String) -> ParsedFileName? {
        let name = fileName.precomposedStringWithCanonicalMapping
        guard name.lowercased().hasSuffix(".pdf") else { return nil }
        let stem = String(name.dropLast(4))
        let ns = stem as NSString
        guard let m = namePattern.firstMatch(in: stem, range: NSRange(location: 0, length: ns.length)),
              let kind = DocumentKind(rawValue: ns.substring(with: m.range(at: 2)).uppercased())
        else { return nil }
        let raw = ns.substring(with: m.range(at: 1)).trimmingCharacters(in: .whitespaces)
        let serial = Serial(raw)
        let canonical = serial.map { Self.fileName(serial: $0, kind: kind) == name } ?? false
        return ParsedFileName(serial: serial, rawKey: raw.uppercased().replacingOccurrences(of: " ", with: ""),
                              kind: kind, isCanonical: canonical)
    }

    /// Tên lô theo ngày và buổi: `6.11.26am`. Trước 12:00 là `am`.
    public static func batchName(for date: Date, calendar: Calendar = Calendar(identifier: .gregorian)) -> String {
        let c = calendar.dateComponents([.day, .month, .year, .hour], from: date)
        let session = (c.hour ?? 0) < 12 ? "am" : "pm"
        return String(format: "%d.%d.%02d%@", c.day ?? 0, c.month ?? 0, (c.year ?? 0) % 100, session)
    }

    /// Bỏ ký tự làm tên lô không dùng được làm tên thư mục.
    public static func sanitizedBatchName(_ raw: String) -> String {
        var s = raw.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines)
        s = s.replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: ":", with: "-")
        while s.hasPrefix(".") { s.removeFirst() }
        return s.isEmpty ? "lo-chua-dat-ten" : s
    }
}
