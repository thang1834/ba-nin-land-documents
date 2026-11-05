import Compression
import Foundation

public struct ZipLimits: Sendable {
    public var maxEntries = 2_000
    public var maxEntryBytes: UInt64 = 200 * 1024 * 1024
    public var maxTotalBytes: UInt64 = 8 * 1024 * 1024 * 1024

    public init() {}
}

public enum ZipError: LocalizedError, Equatable {
    case notAZip
    case zip64Unsupported
    case encrypted
    case unsupportedMethod
    case unsafePath
    case symlink
    case duplicateEntry
    case crcMismatch
    case sizeMismatch
    case tooManyEntries
    case tooLarge
    case corrupted

    public var errorDescription: String? {
        switch self {
        case .notAZip: return "File không phải ZIP hợp lệ."
        case .zip64Unsupported: return "ZIP quá lớn, chưa hỗ trợ."
        case .encrypted: return "ZIP có mật khẩu."
        case .unsupportedMethod: return "ZIP dùng kiểu nén chưa hỗ trợ."
        case .unsafePath: return "ZIP có đường dẫn không an toàn."
        case .symlink: return "ZIP có liên kết tượng trưng."
        case .duplicateEntry: return "ZIP có hai file trùng tên."
        case .crcMismatch: return "Dữ liệu trong ZIP bị hỏng."
        case .sizeMismatch: return "Kích thước dữ liệu trong ZIP không khớp."
        case .tooManyEntries: return "ZIP có quá nhiều file."
        case .tooLarge: return "ZIP giải nén ra quá lớn."
        case .corrupted: return "ZIP bị hỏng."
        }
    }
}

public struct ZipExtraction: Sendable {
    public let folder: URL
    public let pdfFiles: [URL]
    public let ignored: Int
}

/// Đọc ZIP theo hợp đồng riêng, tách khỏi `ZipWriter`.
///
/// Nhận store và deflate để mở được ZIP cũ. Chỉ lấy file `.pdf`. Mọi điều kiện kiểm tra xong
/// mới tạo thư mục đích; dữ liệu giải nén vào thư mục tạm, từ chối thì không để lại gì.
public enum ZipReader {
    private struct Entry {
        let name: String
        let method: UInt16
        let crc: UInt32
        let compressedSize: UInt64
        let size: UInt64
        let localOffset: UInt64
    }

    private static func u16(_ d: Data, _ i: Int) -> UInt16 {
        UInt16(d[d.startIndex + i]) | UInt16(d[d.startIndex + i + 1]) << 8
    }

    private static func u32(_ d: Data, _ i: Int) -> UInt32 {
        UInt32(u16(d, i)) | UInt32(u16(d, i + 2)) << 16
    }

    private static func u64(_ d: Data, _ i: Int) -> UInt64 {
        UInt64(u32(d, i)) | UInt64(u32(d, i + 4)) << 32
    }

    /// Đọc kích thước thật từ extra ZIP64 `0x0001`. Chỉ trường đang là sentinel mới có mặt, theo thứ tự chuẩn.
    private static func zip64Sizes(_ data: Data, extraStart: Int, extraLength: Int, size: inout UInt64,
                                   compressed: inout UInt64, offset: inout UInt64, sizeIs64: Bool,
                                   compressedIs64: Bool, offsetIs64: Bool) throws {
        var p = extraStart
        let end = extraStart + extraLength
        while p + 4 <= end {
            let id = u16(data, p)
            let length = Int(u16(data, p + 2))
            guard p + 4 + length <= end else { throw ZipError.corrupted }
            if id == 0x0001 {
                var q = p + 4
                let stop = q + length
                func next() throws -> UInt64 {
                    guard q + 8 <= stop else { throw ZipError.corrupted }
                    defer { q += 8 }
                    return u64(data, q)
                }
                if sizeIs64 { size = try next() }
                if compressedIs64 { compressed = try next() }
                if offsetIs64 { offset = try next() }
                return
            }
            p += 4 + length
        }
        throw ZipError.corrupted
    }

    private static func isSafe(_ name: String) -> Bool {
        if name.isEmpty || name.hasPrefix("/") || name.contains("\\") || name.contains("\0") { return false }
        return !name.split(separator: "/", omittingEmptySubsequences: false).contains("..")
    }

    private static func isJunk(_ name: String) -> Bool {
        let base = (name as NSString).lastPathComponent
        return name.hasPrefix("__MACOSX/") || base == ".DS_Store" || base.hasPrefix("._")
    }

    private static func entries(_ data: Data, limits: ZipLimits) throws -> [Entry] {
        guard data.count >= 22 else { throw ZipError.notAZip }
        var eocd: Int?
        var i = data.count - 22
        let floor = max(0, data.count - 22 - 65_535)
        while i >= floor {
            if u32(data, i) == 0x0605_4B50 {
                eocd = i
                break
            }
            i -= 1
        }
        guard let end = eocd else { throw ZipError.notAZip }
        let count = Int(u16(data, end + 10))
        let dirOffset = u32(data, end + 16)
        if count == 0xFFFF || dirOffset == 0xFFFF_FFFF { throw ZipError.zip64Unsupported }
        guard count <= limits.maxEntries else { throw ZipError.tooManyEntries }
        var p = Int(dirOffset)
        var list: [Entry] = []
        for _ in 0..<count {
            guard p + 46 <= data.count, u32(data, p) == 0x0201_4B50 else { throw ZipError.corrupted }
            let madeBy = u16(data, p + 4)
            let flags = u16(data, p + 8)
            let method = u16(data, p + 10)
            let crc = u32(data, p + 16)
            let compressed = u32(data, p + 20)
            let size = u32(data, p + 24)
            let nameLen = Int(u16(data, p + 28))
            let extraLen = Int(u16(data, p + 30))
            let commentLen = Int(u16(data, p + 32))
            let external = u32(data, p + 38)
            let offset = u32(data, p + 42)
            guard p + 46 + nameLen <= data.count else { throw ZipError.corrupted }
            if flags & 1 != 0 { throw ZipError.encrypted }
            let nameData = data.subdata(in: (data.startIndex + p + 46)..<(data.startIndex + p + 46 + nameLen))
            let name = String(decoding: nameData, as: UTF8.self).precomposedStringWithCanonicalMapping
            guard isSafe(name) else { throw ZipError.unsafePath }
            // Máy tạo là Unix: 4 bit cao của external attributes là kiểu file.
            if madeBy >> 8 == 3, (external >> 16) & 0o170000 == 0o120000 { throw ZipError.symlink }
            var realSize = UInt64(size), realCompressed = UInt64(compressed), realOffset = UInt64(offset)
            let sizeIs64 = size == 0xFFFF_FFFF, compressedIs64 = compressed == 0xFFFF_FFFF, offsetIs64 = offset == 0xFFFF_FFFF
            if sizeIs64 || compressedIs64 || offsetIs64 {
                guard p + 46 + nameLen + extraLen <= data.count else { throw ZipError.corrupted }
                try zip64Sizes(data, extraStart: p + 46 + nameLen, extraLength: extraLen, size: &realSize,
                               compressed: &realCompressed, offset: &realOffset, sizeIs64: sizeIs64,
                               compressedIs64: compressedIs64, offsetIs64: offsetIs64)
            }
            // Giữ trong miền Int trước khi tính vị trí, tránh tràn số với giá trị giả.
            guard realCompressed <= UInt64(data.count), realOffset <= UInt64(data.count) else { throw ZipError.corrupted }
            list.append(Entry(name: name, method: method, crc: crc, compressedSize: realCompressed,
                              size: realSize, localOffset: realOffset))
            p += 46 + nameLen + extraLen + commentLen
        }
        return list
    }

    private static func dataRange(_ data: Data, entry: Entry) throws -> Range<Int> {
        let start = Int(entry.localOffset)
        guard start + 30 <= data.count, u32(data, start) == 0x0403_4B50 else { throw ZipError.corrupted }
        let body = start + 30 + Int(u16(data, start + 26)) + Int(u16(data, start + 28))
        guard body + Int(entry.compressedSize) <= data.count else { throw ZipError.corrupted }
        return body..<(body + Int(entry.compressedSize))
    }

    /// Giải nén ra file, đếm dữ liệu thực và dừng ngay khi vượt giới hạn; không tin kích thước trong header.
    private static func extract(_ data: Data, entry: Entry, to url: URL, limits: ZipLimits, written: inout UInt64) throws {
        let range = try dataRange(data, entry: entry)
        FileManager.default.createFile(atPath: url.path, contents: nil, attributes: [.posixPermissions: 0o600])
        let out = try FileHandle(forWritingTo: url)
        defer { try? out.close() }
        var crc: UInt32 = 0xFFFF_FFFF
        var produced: UInt64 = 0

        func emit(_ chunk: Data) throws {
            produced += UInt64(chunk.count)
            written += UInt64(chunk.count)
            guard produced <= limits.maxEntryBytes, written <= limits.maxTotalBytes else { throw ZipError.tooLarge }
            crc = ZipWriter.crc32(crc, chunk)
            try out.write(contentsOf: chunk)
        }

        let slice = data.subdata(in: (data.startIndex + range.lowerBound)..<(data.startIndex + range.upperBound))
        switch entry.method {
        case 0:
            var offset = 0
            while offset < slice.count {
                let next = min(offset + (1 << 20), slice.count)
                try emit(slice.subdata(in: (slice.startIndex + offset)..<(slice.startIndex + next)))
                offset = next
            }
        case 8:
            try inflate(slice, emit: emit)
        default:
            throw ZipError.unsupportedMethod
        }
        guard produced == entry.size else { throw ZipError.sizeMismatch }
        guard crc ^ 0xFFFF_FFFF == entry.crc else { throw ZipError.crcMismatch }
    }

    private static func inflate(_ input: Data, emit: (Data) throws -> Void) throws {
        let capacity = 1 << 20
        let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: capacity)
        defer { buffer.deallocate() }
        let stream = UnsafeMutablePointer<compression_stream>.allocate(capacity: 1)
        defer { stream.deallocate() }
        guard compression_stream_init(stream, COMPRESSION_STREAM_DECODE, COMPRESSION_ZLIB) == COMPRESSION_STATUS_OK else {
            throw ZipError.corrupted
        }
        defer { compression_stream_destroy(stream) }
        try input.withUnsafeBytes { (raw: UnsafeRawBufferPointer) in
            guard let base = raw.bindMemory(to: UInt8.self).baseAddress else { return }
            stream.pointee.src_ptr = base
            stream.pointee.src_size = raw.count
            var status = COMPRESSION_STATUS_OK
            repeat {
                stream.pointee.dst_ptr = buffer
                stream.pointee.dst_size = capacity
                status = compression_stream_process(stream, Int32(COMPRESSION_STREAM_FINALIZE.rawValue))
                guard status != COMPRESSION_STATUS_ERROR else { throw ZipError.corrupted }
                let made = capacity - stream.pointee.dst_size
                if made > 0 { try emit(Data(bytes: buffer, count: made)) }
            } while status == COMPRESSION_STATUS_OK
        }
    }

    /// Giải nén mọi PDF trong `zip` vào `destination/<tên ZIP>`. Không đổi file nguồn.
    public static func extractPDFs(zip: URL, into destination: URL, limits: ZipLimits = ZipLimits()) throws -> ZipExtraction {
        let data = try Data(contentsOf: zip, options: .mappedIfSafe)
        let all = try entries(data, limits: limits)
        var chosen: [(String, Entry)] = []
        var seen = Set<String>()
        var ignored = 0
        var declared: UInt64 = 0
        for entry in all where !entry.name.hasSuffix("/") && !isJunk(entry.name) {
            let base = (entry.name as NSString).lastPathComponent
            guard base.lowercased().hasSuffix(".pdf") else {
                ignored += 1
                continue
            }
            guard seen.insert(base.lowercased()).inserted else { throw ZipError.duplicateEntry }
            guard isSafe(base), !base.hasPrefix(".") else { throw ZipError.unsafePath }
            declared += entry.size
            guard entry.size <= limits.maxEntryBytes, declared <= limits.maxTotalBytes else { throw ZipError.tooLarge }
            chosen.append((base, entry))
        }

        let fm = FileManager.default
        try fm.createDirectory(at: destination, withIntermediateDirectories: true)
        let name = zip.deletingPathExtension().lastPathComponent
        let working = destination.appendingPathComponent(".unzip-\(UUID().uuidString)")
        try fm.createDirectory(at: working, withIntermediateDirectories: true)
        var finished = false
        defer { if !finished { try? fm.removeItem(at: working) } }

        var written: UInt64 = 0
        for (base, entry) in chosen {
            try autoreleasepool {
                try extract(data, entry: entry, to: working.appendingPathComponent(base), limits: limits, written: &written)
            }
        }
        var folder = destination.appendingPathComponent(Naming.sanitizedBatchName(name))
        var suffix = 2
        while fm.fileExists(atPath: folder.path) {
            folder = destination.appendingPathComponent("\(Naming.sanitizedBatchName(name)) (\(suffix))")
            suffix += 1
        }
        try fm.moveItem(at: working, to: folder)
        finished = true
        let files = chosen.map { folder.appendingPathComponent($0.0) }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        return ZipExtraction(folder: folder, pdfFiles: files, ignored: ignored)
    }
}
