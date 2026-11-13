import Foundation

/// Gói tin IPP 2.0 (RFC 8010) tối thiểu cho "In qua Mac": đủ hỏi máy in đang chia sẻ (CUPS-Get-Printers) và gửi lệnh in
/// PDF (Print-Job, Validate-Job) tới CUPS của Mac. Chỉ dùng Foundation để thử được ngoài app.
struct IPPMessage {
    enum Operation: UInt16 {
        case printJob = 0x0002
        case validateJob = 0x0004
        case getPrinterAttributes = 0x000B
        case cupsGetPrinters = 0x4002
    }

    enum Group: UInt8 {
        case operation = 0x01
        case job = 0x02
        case end = 0x03
        case printer = 0x04
    }

    enum Value {
        case charset(String)
        case language(String)
        case uri(String)
        case name(String)
        case text(String)
        case keyword(String)
        case keywords([String])
        case mimeType(String)
        case integer(Int32)
        case boolean(Bool)

        fileprivate var tag: UInt8 {
            switch self {
            case .integer: 0x21
            case .boolean: 0x22
            case .text: 0x41
            case .name: 0x42
            case .keyword, .keywords: 0x44
            case .uri: 0x45
            case .charset: 0x47
            case .language: 0x48
            case .mimeType: 0x49
            }
        }

        fileprivate var payloads: [Data] {
            switch self {
            case .charset(let s), .language(let s), .uri(let s), .name(let s), .text(let s), .keyword(let s), .mimeType(let s):
                [Data(s.utf8)]
            case .keywords(let list):
                list.map { Data($0.utf8) }
            case .integer(let n):
                withUnsafeBytes(of: n.bigEndian) { [Data($0)] }
            case .boolean(let b):
                [Data([b ? 1 : 0])]
            }
        }
    }

    /// Mở đầu mọi yêu cầu: bộ chữ, ngôn ngữ, địa chỉ máy in (nếu có) và tên người gửi.
    static func request(_ operation: Operation, id: Int32 = 1, printerURI: String?, user: String = "SmartDoc",
                        operationAttributes extra: [(String, Value)] = [], jobAttributes: [(String, Value)] = []) -> Data {
        var data = Data([0x02, 0x00])
        append(operation.rawValue, to: &data)
        append(UInt32(bitPattern: id), to: &data)
        data.append(Group.operation.rawValue)
        var attributes: [(String, Value)] = [("attributes-charset", .charset("utf-8")), ("attributes-natural-language", .language("vi"))]
        if let printerURI { attributes.append(("printer-uri", .uri(printerURI))) }
        attributes.append(("requesting-user-name", .name(user)))
        for (name, value) in attributes + extra { encode(name, value, into: &data) }
        if !jobAttributes.isEmpty {
            data.append(Group.job.rawValue)
            for (name, value) in jobAttributes { encode(name, value, into: &data) }
        }
        data.append(Group.end.rawValue)
        return data
    }

    private static func encode(_ name: String, _ value: Value, into data: inout Data) {
        for (index, payload) in value.payloads.enumerated() {
            data.append(value.tag)
            // Giá trị thứ hai trở đi của một tập (1setOf) mang tên rỗng.
            let label = index == 0 ? Data(name.utf8) : Data()
            append(UInt16(label.count), to: &data)
            data.append(label)
            append(UInt16(payload.count), to: &data)
            data.append(payload)
        }
    }

    private static func append<T: FixedWidthInteger>(_ value: T, to data: inout Data) {
        withUnsafeBytes(of: value.bigEndian) { data.append(contentsOf: $0) }
    }

    // MARK: Trả lời

    struct Response {
        /// Mã trạng thái IPP: 0x0000–0x00FF là được.
        let status: UInt16
        /// Mỗi nhóm thuộc tính một từ điển, theo thứ tự trong gói (nhiều máy in thì nhiều nhóm `printer`).
        let groups: [(group: UInt8, attributes: [String: [String]])]

        var succeeded: Bool { status < 0x0100 }
        var operationAttributes: [String: [String]] { groups.first { $0.group == Group.operation.rawValue }?.attributes ?? [:] }
        var printers: [[String: [String]]] { groups.filter { $0.group == Group.printer.rawValue }.map(\.attributes) }
        var statusMessage: String? { operationAttributes["status-message"]?.first }
    }

    /// Đọc gói trả lời. Giá trị chữ giữ nguyên, số nguyên/enum đổi ra chữ số, boolean ra "true"/"false".
    static func parse(_ data: Data) -> Response? {
        let bytes = [UInt8](data)
        guard bytes.count >= 8 else { return nil }
        let status = UInt16(bytes[2]) << 8 | UInt16(bytes[3])
        var groups: [(group: UInt8, attributes: [String: [String]])] = []
        var index = 8
        var lastName = ""
        func u16(_ at: Int) -> Int { Int(bytes[at]) << 8 | Int(bytes[at + 1]) }
        while index < bytes.count {
            let tag = bytes[index]
            index += 1
            if tag == Group.end.rawValue { break }
            if tag < 0x10 {
                groups.append((tag, [:]))
                continue
            }
            guard index + 2 <= bytes.count else { return nil }
            let nameLength = u16(index)
            index += 2
            guard index + nameLength + 2 <= bytes.count else { return nil }
            let name = nameLength > 0 ? String(decoding: bytes[index..<index + nameLength], as: UTF8.self) : lastName
            index += nameLength
            let valueLength = u16(index)
            index += 2
            guard index + valueLength <= bytes.count else { return nil }
            let raw = bytes[index..<index + valueLength]
            index += valueLength
            lastName = name
            let value: String
            switch tag {
            case 0x21 where valueLength == 4, 0x23 where valueLength == 4:
                value = String(raw.reduce(Int32(0)) { $0 << 8 | Int32($1) })
            case 0x22:
                value = raw.first == 1 ? "true" : "false"
            case 0x30...0x3F:
                continue
            default:
                value = String(decoding: raw, as: UTF8.self)
            }
            if groups.isEmpty { groups.append((Group.operation.rawValue, [:])) }
            groups[groups.count - 1].attributes[name, default: []].append(value)
        }
        return Response(status: status, groups: groups)
    }
}
