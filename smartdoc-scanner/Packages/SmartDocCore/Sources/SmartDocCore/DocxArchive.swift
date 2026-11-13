import Compression
import Foundation
import zlib

/// Gói Office Open XML (.docx) nằm trọn trong bộ nhớ: đọc mọi phần của file ZIP (store hoặc deflate), ghi lại có nén.
/// Mẫu đơn chỉ vài chục KB nên không cần ghi theo luồng. Phần XML được nén deflate (riêng `styles.xml` của mẫu đã 350 KB),
/// ảnh đã nén sẵn thì để nguyên.
/// Khác `ZipReader`/`ZipWriter` (làm việc với file PDF trên đĩa, có ZIP64): ở đây chỉ nhận gói nhỏ, và từ chối sớm khi lạ.
public struct DocxArchive: Sendable {
    public enum Failure: LocalizedError, Equatable {
        case notAnArchive
        case corrupted
        case tooLarge
        case unsupported(String)

        public var errorDescription: String? {
            switch self {
            case .notAnArchive: return "File không phải là tài liệu Word (.docx)."
            case .corrupted: return "File Word bị hỏng."
            case .tooLarge: return "File Word quá lớn."
            case .unsupported(let name): return "Không đọc được phần \(name) của file Word."
            }
        }
    }

    /// Trần cho một gói: mẫu đơn kèm chữ ký và hai mặt thẻ chưa tới vài MB.
    public static let maxParts = 500
    public static let maxBytes = 64 * 1024 * 1024

    /// Tên các phần theo thứ tự trong file gốc; phần thêm mới nằm cuối. Ghi lại giữ đúng thứ tự này, nên
    /// `[Content_Types].xml` vẫn đứng đầu như Word mong đợi.
    public private(set) var names: [String] = []
    private var parts: [String: Data] = [:]

    public init() {}

    public init(data: Data) throws {
        let bytes = [UInt8](data)
        guard bytes.count >= 22 else { throw Failure.notAnArchive }
        // Bản ghi kết thúc nằm cuối file, sau nó chỉ có thể là chú thích dài tối đa 65 535 byte.
        var end: Int?
        var i = bytes.count - 22
        let floor = max(0, bytes.count - 22 - 65_535)
        while i >= floor {
            if Self.u32(bytes, i) == 0x0605_4B50 { end = i; break }
            i -= 1
        }
        guard let end else { throw Failure.notAnArchive }
        let count = Int(Self.u16(bytes, end + 10))
        let directorySize = Int(Self.u32(bytes, end + 12))
        var p = Int(Self.u32(bytes, end + 16))
        guard count <= Self.maxParts else { throw Failure.tooLarge }
        guard p + directorySize <= end else { throw Failure.corrupted }

        var total = 0
        for _ in 0..<count {
            guard p + 46 <= end, Self.u32(bytes, p) == 0x0201_4B50 else { throw Failure.corrupted }
            let method = Self.u16(bytes, p + 10)
            let crc = Self.u32(bytes, p + 16)
            let packed = Int(Self.u32(bytes, p + 20))
            let size = Int(Self.u32(bytes, p + 24))
            let nameLength = Int(Self.u16(bytes, p + 28))
            let extraLength = Int(Self.u16(bytes, p + 30))
            let commentLength = Int(Self.u16(bytes, p + 32))
            let local = Int(Self.u32(bytes, p + 42))
            guard p + 46 + nameLength <= end else { throw Failure.corrupted }
            let name = String(decoding: bytes[(p + 46)..<(p + 46 + nameLength)], as: UTF8.self)
            p += 46 + nameLength + extraLength + commentLength

            // Mục thư mục (tên kết thúc bằng "/") không mang dữ liệu.
            if name.hasSuffix("/") { continue }
            guard !name.isEmpty, !name.hasPrefix("/"), !name.contains("\\"),
                  !name.split(separator: "/", omittingEmptySubsequences: false).contains("..") else { throw Failure.corrupted }
            total += size
            guard size <= Self.maxBytes, total <= Self.maxBytes else { throw Failure.tooLarge }
            guard local + 30 <= bytes.count, Self.u32(bytes, local) == 0x0403_4B50 else { throw Failure.corrupted }
            let start = local + 30 + Int(Self.u16(bytes, local + 26)) + Int(Self.u16(bytes, local + 28))
            guard start + packed <= bytes.count else { throw Failure.corrupted }
            let raw = Array(bytes[start..<(start + packed)])
            let content: [UInt8]
            switch method {
            case 0:
                guard packed == size else { throw Failure.corrupted }
                content = raw
            case 8:
                content = try Self.inflate(raw, size: size)
            default:
                throw Failure.unsupported(name)
            }
            guard Self.crc(content) == crc else { throw Failure.corrupted }
            guard parts[name] == nil else { throw Failure.corrupted }
            names.append(name)
            parts[name] = Data(content)
        }
        guard parts["[Content_Types].xml"] != nil else { throw Failure.notAnArchive }
    }

    /// Đọc hay thay một phần; gán nil là bỏ phần đó.
    public subscript(name: String) -> Data? {
        get { parts[name] }
        set {
            if let newValue {
                if parts[name] == nil { names.append(name) }
                parts[name] = newValue
            } else if parts.removeValue(forKey: name) != nil {
                names.removeAll { $0 == name }
            }
        }
    }

    /// Chuỗi UTF-8 của một phần XML.
    public func text(_ name: String) -> String? {
        parts[name].map { String(decoding: $0, as: UTF8.self) }
    }

    /// Ghi lại thành file ZIP. Cùng nội dung thì cùng byte trên cùng máy: ngày giờ của mọi phần đặt cố định.
    public func data() throws -> Data {
        var out = Data()
        var directory = Data()
        var written = 0
        for name in names {
            guard let content = parts[name] else { continue }
            let nameBytes = Data(name.utf8)
            guard content.count <= Self.maxBytes, out.count <= Self.maxBytes, nameBytes.count <= 0xFFFF else { throw Failure.tooLarge }
            let offset = UInt32(out.count)
            let raw = [UInt8](content)
            let crc = Self.crc(raw)
            let size = UInt32(raw.count)
            // Chỉ nén khi thật sự nhỏ đi: ảnh JPEG, PNG đã nén sẵn thì để nguyên (store).
            let packed = Self.deflate(raw)
            let method: UInt16 = packed == nil ? 0 : 8
            let stored = packed ?? raw
            let storedSize = UInt32(stored.count)
            // Cờ 0x0800: tên UTF-8. Ngày 01/01/1980, giờ 0.
            Self.put(&out, UInt32(0x0403_4B50)); Self.put(&out, UInt16(20)); Self.put(&out, UInt16(0x0800))
            Self.put(&out, method); Self.put(&out, UInt16(0)); Self.put(&out, UInt16(0x0021))
            Self.put(&out, crc); Self.put(&out, storedSize); Self.put(&out, size)
            Self.put(&out, UInt16(nameBytes.count)); Self.put(&out, UInt16(0))
            out.append(nameBytes)
            out.append(contentsOf: stored)

            Self.put(&directory, UInt32(0x0201_4B50)); Self.put(&directory, UInt16(20)); Self.put(&directory, UInt16(20))
            Self.put(&directory, UInt16(0x0800)); Self.put(&directory, method); Self.put(&directory, UInt16(0))
            Self.put(&directory, UInt16(0x0021)); Self.put(&directory, crc); Self.put(&directory, storedSize); Self.put(&directory, size)
            Self.put(&directory, UInt16(nameBytes.count)); Self.put(&directory, UInt16(0)); Self.put(&directory, UInt16(0))
            Self.put(&directory, UInt16(0)); Self.put(&directory, UInt16(0)); Self.put(&directory, UInt32(0))
            Self.put(&directory, offset)
            directory.append(nameBytes)
            written += 1
        }
        let count = UInt16(written)
        let start = UInt32(out.count)
        out.append(directory)
        Self.put(&out, UInt32(0x0605_4B50)); Self.put(&out, UInt16(0)); Self.put(&out, UInt16(0))
        Self.put(&out, count); Self.put(&out, count); Self.put(&out, UInt32(directory.count)); Self.put(&out, start)
        Self.put(&out, UInt16(0))
        return out
    }

    private static func u16(_ b: [UInt8], _ i: Int) -> UInt16 { UInt16(b[i]) | UInt16(b[i + 1]) << 8 }

    private static func u32(_ b: [UInt8], _ i: Int) -> UInt32 { UInt32(u16(b, i)) | UInt32(u16(b, i + 2)) << 16 }

    private static func put(_ data: inout Data, _ v: UInt16) {
        data.append(contentsOf: [UInt8(v & 0xFF), UInt8(v >> 8)])
    }

    private static func put(_ data: inout Data, _ v: UInt32) {
        for shift in stride(from: 0, to: 32, by: 8) { data.append(UInt8((v >> UInt32(shift)) & 0xFF)) }
    }

    private static func crc(_ bytes: [UInt8]) -> UInt32 {
        bytes.withUnsafeBufferPointer { UInt32(crc32(0, $0.baseAddress, uInt($0.count))) }
    }

    /// Deflate thô của ZIP. nil khi nén không nhỏ hơn bản gốc (hoặc phần quá nhỏ để đáng nén).
    private static func deflate(_ raw: [UInt8]) -> [UInt8]? {
        guard raw.count >= 64 else { return nil }
        var out = [UInt8](repeating: 0, count: raw.count)
        let written = raw.withUnsafeBufferPointer { source in
            out.withUnsafeMutableBufferPointer { target in
                compression_encode_buffer(target.baseAddress!, target.count, source.baseAddress!, source.count, nil, COMPRESSION_ZLIB)
            }
        }
        // 0 là không vừa chỗ, tức không nhỏ đi.
        guard written > 0, written < raw.count else { return nil }
        return Array(out[0..<written])
    }

    /// Deflate thô của ZIP; kích thước sau giải nén đã biết từ mục lục nên giải một lần vào đúng chỗ.
    private static func inflate(_ raw: [UInt8], size: Int) throws -> [UInt8] {
        if size == 0 { return [] }
        guard !raw.isEmpty else { throw Failure.corrupted }
        var out = [UInt8](repeating: 0, count: size)
        let written = raw.withUnsafeBufferPointer { source in
            out.withUnsafeMutableBufferPointer { target in
                compression_decode_buffer(target.baseAddress!, size, source.baseAddress!, source.count, nil, COMPRESSION_ZLIB)
            }
        }
        guard written == size else { throw Failure.corrupted }
        return out
    }
}
