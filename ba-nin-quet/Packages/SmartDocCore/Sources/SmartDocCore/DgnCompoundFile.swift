import Foundation

/// File ghép OLE2 (Compound File Binary, chữ ký `D0 CF 11 E0 A1 B1 1A E1`): một "hệ thống file" nhỏ trong một file,
/// gồm thư mục (storage) và luồng (stream). MicroStation V8 lưu bản vẽ .dgn theo dạng này; Excel 97–2003 (.xls) và Word
/// .doc cũng vậy, nên phần đọc ở đây không gắn gì với DGN.
///
/// Đọc trọn trong bộ nhớ: bảng FAT (cả phần mở rộng DIFAT khi file có hơn 109 sector FAT), mini stream cho luồng nhỏ
/// hơn ngưỡng (thường 4096 byte), sector 512 byte (phiên bản 3) và 4096 byte (phiên bản 4). Đường dẫn dùng "/" và bắt
/// đầu bằng "/", ví dụ "/Dgn-Md/#000000/Dgn^G/$2"; tên giữ nguyên như file ghi (kể cả ký tự điều khiển đầu tên như
/// "\u{05}SummaryInformation").
public struct DgnCompoundFile: Sendable {
    public enum ReadError: LocalizedError, Equatable {
        case notCompoundFile
        case corrupted(String)
        case missingStream(String)

        public var errorDescription: String? {
            switch self {
            case .notCompoundFile: return "File không phải dạng ghép OLE2."
            case .corrupted(let detail): return "File ghép OLE2 bị hỏng: \(detail)."
            case .missingStream(let path): return "Không có luồng \(path) trong file."
            }
        }
    }

    public struct Entry: Sendable, Hashable {
        /// Đường dẫn đầy đủ, ví dụ "/Dgn-Md/#000000/Dgn~Mh".
        public var path: String
        public var name: String
        /// true là luồng dữ liệu, false là thư mục (storage).
        public var isStream: Bool
        /// Số byte của luồng; 0 với thư mục.
        public var size: Int
        fileprivate var start: UInt32
    }

    public static let signature: [UInt8] = [0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1]

    public static func isCompoundFile(_ data: Data) -> Bool {
        data.count >= 8 && data.prefix(8).elementsEqual(signature)
    }

    /// Mọi mục trong file theo thứ tự cây: thư mục đứng trước các mục con của nó.
    public let entries: [Entry]

    private let bytes: [UInt8]
    private let sectorSize: Int
    private let miniSectorSize: Int
    private let miniCutoff: Int
    private let fat: [UInt32]
    private let miniFat: [UInt32]
    private let miniStream: [UInt8]
    private let index: [String: Int]

    private static let endOfChain: UInt32 = 0xFFFF_FFFE
    private static let freeSector: UInt32 = 0xFFFF_FFFF
    /// Mã sector từ 0xFFFFFFFA trở lên là mã đặc biệt (hết chuỗi, sector FAT, sector DIFAT, trống).
    private static let maxRegular: UInt32 = 0xFFFF_FFFA
    private static let noStream: UInt32 = 0xFFFF_FFFF

    public init(data: Data) throws {
        let bytes = [UInt8](data)
        guard bytes.count >= 512, bytes.prefix(8).elementsEqual(Self.signature) else { throw ReadError.notCompoundFile }
        self.bytes = bytes
        guard Self.u16(bytes, 28) == 0xFFFE else { throw ReadError.corrupted("thứ tự byte không phải little-endian") }
        let major = Self.u16(bytes, 26)
        let sectorShift = Int(Self.u16(bytes, 30))
        let miniShift = Int(Self.u16(bytes, 32))
        guard sectorShift == 9 || sectorShift == 12 else { throw ReadError.corrupted("cỡ sector 2^\(sectorShift) không hợp lệ") }
        guard miniShift >= 4, miniShift < sectorShift else { throw ReadError.corrupted("cỡ mini sector 2^\(miniShift) không hợp lệ") }
        sectorSize = 1 << sectorShift
        miniSectorSize = 1 << miniShift
        let fatCount = Int(Self.u32(bytes, 44))
        let firstDirectory = Self.u32(bytes, 48)
        miniCutoff = Int(Self.u32(bytes, 56))
        let firstMiniFat = Self.u32(bytes, 60)
        let miniFatCount = Int(Self.u32(bytes, 64))
        var difatSector = Self.u32(bytes, 68)
        let difatCount = Int(Self.u32(bytes, 72))
        let sectorsInFile = max(0, (bytes.count + sectorSize - 1) / sectorSize - 1)
        guard fatCount <= sectorsInFile + 1 else { throw ReadError.corrupted("số sector FAT (\(fatCount)) lớn hơn cả file") }

        // Danh sách sector FAT: 109 mục ở đầu file rồi đến các sector DIFAT nối nhau. Bỏ qua mục trống (một số bộ ghi để
        // trống phần còn lại của 109 mục đầu rồi mới dùng DIFAT).
        var fatSectors: [UInt32] = []
        fatSectors.reserveCapacity(fatCount)
        for slot in 0..<109 where fatSectors.count < fatCount {
            let sector = Self.u32(bytes, 76 + slot * 4)
            if sector < Self.maxRegular { fatSectors.append(sector) }
        }
        var difatSeen = 0
        let perDifat = sectorSize / 4 - 1
        while fatSectors.count < fatCount, difatSector < Self.maxRegular {
            difatSeen += 1
            guard difatSeen <= max(difatCount, 1) + sectorsInFile else { throw ReadError.corrupted("chuỗi DIFAT lặp vòng") }
            let offset = (Int(difatSector) + 1) * sectorSize
            guard offset + sectorSize <= bytes.count else { throw ReadError.corrupted("sector DIFAT \(difatSector) nằm ngoài file") }
            for slot in 0..<perDifat where fatSectors.count < fatCount {
                let sector = Self.u32(bytes, offset + slot * 4)
                if sector < Self.maxRegular { fatSectors.append(sector) }
            }
            difatSector = Self.u32(bytes, offset + perDifat * 4)
        }
        guard fatSectors.count == fatCount else { throw ReadError.corrupted("thiếu sector FAT (\(fatSectors.count)/\(fatCount))") }

        var fat: [UInt32] = []
        fat.reserveCapacity(fatCount * sectorSize / 4)
        for sector in fatSectors {
            let offset = (Int(sector) + 1) * sectorSize
            guard offset + sectorSize <= bytes.count else { throw ReadError.corrupted("sector FAT \(sector) nằm ngoài file") }
            for slot in 0..<(sectorSize / 4) { fat.append(Self.u32(bytes, offset + slot * 4)) }
        }
        self.fat = fat

        let directory = try Self.chain(bytes, fat: fat, start: firstDirectory, sectorSize: sectorSize, limit: nil)
        let entrySize = 128
        let rawCount = directory.count / entrySize
        guard rawCount > 0 else { throw ReadError.corrupted("thư mục rỗng") }
        struct Raw { var name: String; var type: UInt8; var left: UInt32; var right: UInt32; var child: UInt32; var start: UInt32; var size: Int }
        var raws: [Raw] = []
        raws.reserveCapacity(rawCount)
        for index in 0..<rawCount {
            let base = index * entrySize
            let nameBytes = min(64, Int(Self.u16(directory, base + 64)))
            var units: [UInt16] = []
            var position = 0
            while position + 1 < nameBytes {
                let unit = Self.u16(directory, base + position)
                if unit == 0 { break }
                units.append(unit)
                position += 2
            }
            let size64 = Self.u64(directory, base + 120)
            // Phiên bản 3 chỉ dùng 32 bit thấp của kích thước; 32 bit cao có thể là rác.
            let size = major == 3 ? Int(size64 & 0xFFFF_FFFF) : Int(clamping: size64)
            raws.append(Raw(name: String(decoding: units, as: UTF16.self), type: directory[base + 66],
                            left: Self.u32(directory, base + 68), right: Self.u32(directory, base + 72),
                            child: Self.u32(directory, base + 76), start: Self.u32(directory, base + 116), size: size))
        }
        guard raws[0].type == 5 else { throw ReadError.corrupted("mục đầu thư mục không phải Root Entry") }

        // Mini stream là luồng của Root Entry, nằm trong sector thường; bảng mini FAT là một chuỗi sector thường.
        let root = raws[0]
        if root.size > 0, root.start < Self.maxRegular {
            miniStream = try Self.chain(bytes, fat: fat, start: root.start, sectorSize: sectorSize, limit: root.size)
        } else {
            miniStream = []
        }
        if miniFatCount > 0, firstMiniFat < Self.maxRegular {
            let raw = try Self.chain(bytes, fat: fat, start: firstMiniFat, sectorSize: sectorSize, limit: nil)
            miniFat = (0..<(raw.count / 4)).map { Self.u32(raw, $0 * 4) }
        } else {
            miniFat = []
        }

        // Cây đỏ-đen: mỗi thư mục trỏ tới một nút con, các anh em nối qua trái/phải. Duyệt giữa (trái, nút, phải) cho thứ
        // tự file ghi; chặn vòng lặp bằng tập đã thăm.
        var entries: [Entry] = []
        var visited = Set<UInt32>()
        func visitSiblings(_ start: UInt32, parent: String, depth: Int) throws {
            guard depth < 64 else { throw ReadError.corrupted("cây thư mục quá sâu") }
            var stack: [UInt32] = []
            var node = start
            while node != Self.noStream || !stack.isEmpty {
                while node != Self.noStream {
                    guard Int(node) < raws.count else { throw ReadError.corrupted("mục thư mục \(node) không tồn tại") }
                    guard visited.insert(node).inserted else { throw ReadError.corrupted("cây thư mục lặp vòng") }
                    stack.append(node)
                    node = raws[Int(node)].left
                }
                let current = stack.removeLast()
                let raw = raws[Int(current)]
                if raw.type == 1 || raw.type == 2 {
                    let path = parent + "/" + raw.name
                    entries.append(Entry(path: path, name: raw.name, isStream: raw.type == 2, size: raw.type == 2 ? raw.size : 0,
                                         start: raw.start))
                    if raw.type == 1, raw.child != Self.noStream { try visitSiblings(raw.child, parent: path, depth: depth + 1) }
                }
                node = raw.right
            }
        }
        visited.insert(0)
        if root.child != Self.noStream { try visitSiblings(root.child, parent: "", depth: 0) }
        self.entries = entries
        var index: [String: Int] = [:]
        for (position, entry) in entries.enumerated() where index[entry.path] == nil { index[entry.path] = position }
        self.index = index
    }

    /// Đường dẫn mọi luồng (không gồm thư mục).
    public var streamPaths: [String] { entries.filter(\.isStream).map(\.path) }

    public func entry(_ path: String) -> Entry? {
        index[path].map { entries[$0] }
    }

    /// Các mục nằm ngay dưới thư mục `path` ("" hoặc "/" là gốc).
    public func children(of path: String) -> [Entry] {
        let prefix = path == "/" ? "/" : path + "/"
        return entries.filter { $0.path.hasPrefix(prefix) && !$0.path.dropFirst(prefix.count).contains("/") }
    }

    /// Nội dung một luồng. Ném lỗi khi không có luồng hoặc chuỗi sector của nó hỏng.
    public func stream(_ path: String) throws -> Data {
        Data(try streamBytes(path))
    }

    /// Như `stream(_:)` nhưng trả mảng byte, tránh một lần chép khi bên gọi cần mảng.
    public func streamBytes(_ path: String) throws -> [UInt8] {
        guard let entry = entry(path), entry.isStream else { throw ReadError.missingStream(path) }
        if entry.size == 0 { return [] }
        if entry.size < miniCutoff {
            return try miniChain(start: entry.start, size: entry.size)
        }
        let data = try Self.chain(bytes, fat: fat, start: entry.start, sectorSize: sectorSize, limit: entry.size)
        guard data.count == entry.size else { throw ReadError.corrupted("luồng \(path) ngắn hơn kích thước ghi") }
        return data
    }

    // MARK: - Chuỗi sector

    private func miniChain(start: UInt32, size: Int) throws -> [UInt8] {
        var out: [UInt8] = []
        out.reserveCapacity(size)
        var sector = start
        var steps = 0
        while out.count < size {
            guard sector < Self.maxRegular, Int(sector) < miniFat.count else { throw ReadError.corrupted("chuỗi mini sector đứt") }
            steps += 1
            guard steps <= miniFat.count else { throw ReadError.corrupted("chuỗi mini sector lặp vòng") }
            let offset = Int(sector) * miniSectorSize
            guard offset < miniStream.count else { throw ReadError.corrupted("mini sector \(sector) nằm ngoài mini stream") }
            let take = min(miniSectorSize, size - out.count, miniStream.count - offset)
            out.append(contentsOf: miniStream[offset..<(offset + take)])
            if take < miniSectorSize, out.count < size { throw ReadError.corrupted("mini stream ngắn") }
            sector = miniFat[Int(sector)]
        }
        return out
    }

    /// Đọc chuỗi sector thường từ `start` tới hết chuỗi (hoặc tới khi đủ `limit` byte). Sector cuối file có thể bị cắt
    /// ngắn (vài bộ ghi không độn đủ), phần thiếu coi như không có.
    private static func chain(_ bytes: [UInt8], fat: [UInt32], start: UInt32, sectorSize: Int, limit: Int?) throws -> [UInt8] {
        var out: [UInt8] = []
        if let limit { out.reserveCapacity(limit) }
        var sector = start
        var steps = 0
        while sector != endOfChain {
            if let limit, out.count >= limit { break }
            guard sector < maxRegular, Int(sector) < fat.count else { throw ReadError.corrupted("chuỗi sector đứt ở \(sector)") }
            steps += 1
            guard steps <= fat.count else { throw ReadError.corrupted("chuỗi sector lặp vòng") }
            let offset = (Int(sector) + 1) * sectorSize
            guard offset < bytes.count else { throw ReadError.corrupted("sector \(sector) nằm ngoài file") }
            var take = min(sectorSize, bytes.count - offset)
            if let limit { take = min(take, limit - out.count) }
            out.append(contentsOf: bytes[offset..<(offset + take)])
            sector = fat[Int(sector)]
        }
        return out
    }

    // MARK: - Số little-endian

    static func u16(_ b: [UInt8], _ o: Int) -> UInt16 { UInt16(b[o]) | UInt16(b[o + 1]) << 8 }
    static func u32(_ b: [UInt8], _ o: Int) -> UInt32 {
        UInt32(b[o]) | UInt32(b[o + 1]) << 8 | UInt32(b[o + 2]) << 16 | UInt32(b[o + 3]) << 24
    }
    static func u64(_ b: [UInt8], _ o: Int) -> UInt64 { UInt64(u32(b, o)) | UInt64(u32(b, o + 4)) << 32 }
}
