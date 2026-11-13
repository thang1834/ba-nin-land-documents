import Foundation

/// Ghi ZIP, phương thức store: PDF đã nén sẵn nên không cần deflate.
/// Tên file UTF-8 dạng NFC. Lô quét ra ZIP phẳng, không thư mục con, giống ZIP trong `cds_bn`; lô đơn ra ZIP có đường
/// dẫn con `<thôn>/<mã>/…`.
public enum ZipWriter {
    private static let crcTable: [UInt32] = (0..<256).map { i -> UInt32 in
        var c = UInt32(i)
        for _ in 0..<8 { c = c & 1 != 0 ? 0xEDB8_8320 ^ (c >> 1) : c >> 1 }
        return c
    }

    static func crc32(_ crc: UInt32, _ data: Data) -> UInt32 {
        var c = crc
        data.withUnsafeBytes { (buf: UnsafeRawBufferPointer) in
            for byte in buf { c = crcTable[Int((c ^ UInt32(byte)) & 0xFF)] ^ (c >> 8) }
        }
        return c
    }

    private static func dosDateTime(_ date: Date) -> (time: UInt16, date: UInt16) {
        let c = Calendar(identifier: .gregorian).dateComponents([.year, .month, .day, .hour, .minute, .second], from: date)
        let time = UInt16((c.hour ?? 0) << 11 | (c.minute ?? 0) << 5 | (c.second ?? 0) / 2)
        let day = UInt16(max((c.year ?? 1980) - 1980, 0) << 9 | (c.month ?? 1) << 5 | (c.day ?? 1))
        return (time, day)
    }

    private struct Entry {
        let name: Data
        let crc: UInt32
        let size: UInt32
        let offset: UInt32
        let time: UInt16
        let date: UInt16
    }

    private static func append(_ data: inout Data, _ v: UInt16) {
        data.append(contentsOf: [UInt8(v & 0xFF), UInt8(v >> 8)])
    }

    private static func append(_ data: inout Data, _ v: UInt32) {
        for shift in stride(from: 0, to: 32, by: 8) { data.append(UInt8((v >> UInt32(shift)) & 0xFF)) }
    }

    private static let chunk = 1 << 20

    /// Ghi các file vào `url`; tên trong ZIP là tên file gốc đã chuẩn hóa NFC.
    /// `outputName` là tên người dùng thấy khi lỗi ghi, nếu `url` chỉ là chỗ dựng tạm.
    public static func write(files: [URL], to url: URL, outputName: String? = nil) throws {
        try write(entries: files.map { ($0.lastPathComponent, $0) }, to: url, outputName: outputName)
    }

    /// Tên entry do người gọi đặt, phân cách thư mục bằng "/": cây thư mục của lô đơn, và ZIP xấu dựng trong test.
    /// Không ghi entry riêng cho thư mục; trình giải nén tạo thư mục theo đường dẫn của file.
    static func write(entries files: [(name: String, file: URL)], to url: URL, outputName: String? = nil) throws {
        // Chỉ bọc bước ghi file đích. Lỗi đọc file nguồn và ZIP quá lớn giữ nguyên nghĩa.
        func writing<Result>(_ step: () throws -> Result) throws -> Result {
            do { return try step() } catch {
                throw ImportLibrary.isOutOfSpace(error) ? SmartDocError.storageFull : SmartDocError.outputNotWritten(outputName ?? url.lastPathComponent)
            }
        }
        let tmp = url.deletingLastPathComponent().appendingPathComponent(".\(UUID().uuidString).zip")
        FileManager.default.createFile(atPath: tmp.path, contents: nil, attributes: [.posixPermissions: 0o600])
        let out = try writing { try FileHandle(forWritingTo: tmp) }
        do {
            var entries: [Entry] = []
            var offset: UInt64 = 0
            for (entryName, file) in files {
                try autoreleasepool {
                    let attrs = try FileManager.default.attributesOfItem(atPath: file.path)
                    let size = (attrs[.size] as? NSNumber)?.uint64Value ?? 0
                    guard offset + size < UInt64(UInt32.max) / 2 else { throw SmartDocError.zipTooLarge }
                    let stamp = dosDateTime((attrs[.modificationDate] as? Date) ?? Date())
                    let name = Data(entryName.precomposedStringWithCanonicalMapping.utf8)

                    let input = try FileHandle(forReadingFrom: file)
                    defer { try? input.close() }
                    var crc: UInt32 = 0xFFFF_FFFF
                    while let part = try input.read(upToCount: chunk), !part.isEmpty { crc = crc32(crc, part) }
                    crc ^= 0xFFFF_FFFF

                    var header = Data()
                    append(&header, UInt32(0x0403_4B50))
                    append(&header, UInt16(20))
                    append(&header, UInt16(1 << 11)) // cờ UTF-8
                    append(&header, UInt16(0))       // store
                    append(&header, stamp.time)
                    append(&header, stamp.date)
                    append(&header, crc)
                    append(&header, UInt32(size))
                    append(&header, UInt32(size))
                    append(&header, UInt16(name.count))
                    append(&header, UInt16(0))
                    header.append(name)
                    try writing { try out.write(contentsOf: header) }

                    try input.seek(toOffset: 0)
                    while let part = try input.read(upToCount: chunk), !part.isEmpty { try writing { try out.write(contentsOf: part) } }

                    entries.append(Entry(name: name, crc: crc, size: UInt32(size), offset: UInt32(offset),
                                         time: stamp.time, date: stamp.date))
                    offset += UInt64(header.count) + size
                }
            }

            var directory = Data()
            for e in entries {
                append(&directory, UInt32(0x0201_4B50))
                append(&directory, UInt16(20))
                append(&directory, UInt16(20))
                append(&directory, UInt16(1 << 11))
                append(&directory, UInt16(0))
                append(&directory, e.time)
                append(&directory, e.date)
                append(&directory, e.crc)
                append(&directory, e.size)
                append(&directory, e.size)
                append(&directory, UInt16(e.name.count))
                append(&directory, UInt16(0))
                append(&directory, UInt16(0))
                append(&directory, UInt16(0))
                append(&directory, UInt16(0))
                append(&directory, UInt32(0))
                append(&directory, e.offset)
                directory.append(e.name)
            }
            try writing { try out.write(contentsOf: directory) }

            var end = Data()
            append(&end, UInt32(0x0605_4B50))
            append(&end, UInt16(0))
            append(&end, UInt16(0))
            append(&end, UInt16(entries.count))
            append(&end, UInt16(entries.count))
            append(&end, UInt32(directory.count))
            append(&end, UInt32(offset))
            append(&end, UInt16(0))
            try writing {
                try out.write(contentsOf: end)
                try out.synchronize()
                try out.close()
                if FileManager.default.fileExists(atPath: url.path) { try FileManager.default.removeItem(at: url) }
                try FileManager.default.moveItem(at: tmp, to: url)
            }
        } catch {
            try? out.close()
            try? FileManager.default.removeItem(at: tmp)
            throw error
        }
    }
}
