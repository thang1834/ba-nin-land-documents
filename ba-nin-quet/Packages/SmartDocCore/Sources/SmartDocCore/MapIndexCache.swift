import CryptoKit
import Foundation

// File bộ nhớ đệm của `MapIndexer`: các tờ đã đọc (kèm kích thước và ngày sửa của file để biết khi nào phải đọc lại),
// lỗi của tờ đọc hỏng, và các dòng sổ Excel.
//
// Đo với dữ liệu giả cỡ thật (500 tờ × 1500 thửa × 8 điểm ranh): ghi thẳng `CadastralSheetIndex` ra JSON được 362 MB,
// ghi 14 s, nạp 8,5 s; PropertyListEncoder nhị phân 354 MB, nạp 21 s (mỗi điểm là một đối tượng). Nên mỗi tờ được nén
// thành một khối byte (`MapPackedSheet`): toạ độ làm tròn tới 0,1 mm, ghi theo hiệu số so với điểm trước bằng số nguyên
// độ dài thay đổi; chữ (loại đất, tên chủ) để trong bảng riêng. Vỏ ngoài là plist nhị phân, chỉ vài đối tượng mỗi tờ.

struct MapIndexCache: Codable {
    /// Đổi khi đổi cách ghi; file khác phiên bản thì dựng lại từ đầu.
    static let currentFormat = 1

    struct Sheet: Codable {
        var size: Int64
        var modified: Date
        /// Lý do khi đọc lỗi; nil là đọc được.
        var failure: String?
        var packed: MapPackedSheet?
    }

    struct Register: Codable {
        var size: Int64
        var modified: Date
        var failure: String?
        var entries: [ParcelRegisterEntry]
    }

    var format = MapIndexCache.currentFormat
    /// Phiên bản bộ đọc tờ (`MapIndexer.readerVersion`): bộ đọc hay bộ dựng thửa đổi thì các tờ cũ trong đệm không còn
    /// đúng dù file chưa đổi, nên đọc lại hết.
    var reader = 0
    /// Đường dẫn thư mục gốc, để chắc file đúng là của thư mục này.
    var root: String
    /// Theo `MapSheetFile.id`.
    var sheets: [String: Sheet] = [:]
    /// Theo tên file Excel (NFC).
    var registers: [String: Register] = [:]

    init(root: String) {
        self.root = root
    }

    /// Khoá của thư mục gốc: đường dẫn chuẩn, NFC.
    static func rootKey(_ root: URL) -> String {
        root.standardizedFileURL.path.precomposedStringWithCanonicalMapping
    }

    /// Tên file bộ nhớ đệm theo băm đường dẫn gốc: mỗi thư mục bản đồ một file.
    static func file(root: URL, in folder: URL) -> URL {
        file(key: rootKey(root), in: folder)
    }

    /// Tên file bộ nhớ đệm theo băm của khoá (`MapIndexer.cacheKey`).
    static func file(key: String, in folder: URL) -> URL {
        let digest = SHA256.hash(data: Data(key.utf8)).prefix(12).map { String(format: "%02x", $0) }.joined()
        return folder.appendingPathComponent("MapIndex-\(digest).plist")
    }

    /// nil khi không có file, file hỏng, khác phiên bản (cách ghi hay bộ đọc) hay của thư mục khác.
    static func read(_ url: URL, root: String, reader: Int = 0) -> MapIndexCache? {
        guard let data = try? Data(contentsOf: url, options: .mappedIfSafe),
              let cache = try? PropertyListDecoder().decode(MapIndexCache.self, from: data),
              cache.format == currentFormat, cache.reader == reader, cache.root == root else { return nil }
        return cache
    }

    /// Ghi nguyên tử: file cũ còn nguyên nếu ghi dở.
    func write(to url: URL) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        let encoder = PropertyListEncoder()
        encoder.outputFormat = .binary
        try encoder.encode(self).write(to: url, options: .atomic)
    }

    static func sameStamp(_ a: Date, _ b: Date) -> Bool {
        abs(a.timeIntervalSince(b)) < 0.001
    }
}

/// Một tờ đã đọc, nén thành khối byte. Toạ độ làm tròn tới 0,1 mm quanh một gốc của tờ; diện tích nhãn giữ nguyên
/// (thường đúng tới 0,01 m² nên ghi gọn, không thì ghi đủ 8 byte), diện tích tính từ ranh giữ nguyên 8 byte.
struct MapPackedSheet: Codable, Equatable {
    static let quantum = 10_000.0

    var count: Int
    var body: Data
    var landUses: [String]
    var owners: [String]

    private enum Flag {
        static let area: UInt8 = 1
        static let areaRaw: UInt8 = 2
        static let ringArea: UInt8 = 4
        static let landUse: UInt8 = 8
        static let owner: UInt8 = 16
        /// Khung không trùng khung của ranh (hoặc không có ranh): ghi riêng.
        static let bounds: UInt8 = 32
    }

    init(_ sheet: CadastralSheetIndex) {
        var out = MapByteWriter()
        let origin = Self.origin(sheet)
        // Toạ độ lạ (vô cực, quá xa gốc) thì ghi đủ 8 byte cho cả tờ. Khung thửa ghi riêng thì luôn đủ 8 byte.
        let limit = 9e14 / Self.quantum
        func odd(_ p: MapPoint) -> Bool {
            !p.x.isFinite || !p.y.isFinite || abs(p.x - origin.x) > limit || abs(p.y - origin.y) > limit
        }
        let raw = sheet.parcels.contains { parcel in odd(parcel.label) || parcel.ring.contains(where: odd) }
        out.byte(raw ? 1 : 0)
        for value in [sheet.bounds.minX, sheet.bounds.minY, sheet.bounds.maxX, sheet.bounds.maxY, origin.x, origin.y] {
            out.double(value)
        }

        var landUses: [String] = [], landUseCodes: [String: Int] = [:]
        var owners: [String] = [], ownerCodes: [String: Int] = [:]
        func code(_ text: String, _ table: inout [String], _ codes: inout [String: Int]) -> Int {
            if let known = codes[text] { return known }
            table.append(text)
            codes[text] = table.count - 1
            return table.count - 1
        }

        var previous = (x: Int64(0), y: Int64(0))
        func point(_ p: MapPoint) {
            if raw {
                out.double(p.x)
                out.double(p.y)
                return
            }
            let q = (x: Int64(((p.x - origin.x) * Self.quantum).rounded()), y: Int64(((p.y - origin.y) * Self.quantum).rounded()))
            out.signed(q.x &- previous.x)
            out.signed(q.y &- previous.y)
            previous = q
        }

        for parcel in sheet.parcels {
            var flags: UInt8 = 0
            var centi: Int64?
            if let area = parcel.area {
                flags |= Flag.area
                let scaled = (area * 100).rounded()
                if area.isFinite, abs(scaled) < 1e15, Double(Int64(scaled)) / 100 == area {
                    centi = Int64(scaled)
                } else {
                    flags |= Flag.areaRaw
                }
            }
            if parcel.ringArea != nil { flags |= Flag.ringArea }
            if parcel.landUse != nil { flags |= Flag.landUse }
            if parcel.owner != nil { flags |= Flag.owner }
            if parcel.ring.isEmpty || MapRect(points: parcel.ring) != parcel.bounds { flags |= Flag.bounds }

            out.signed(Int64(parcel.number))
            out.byte(flags)
            if let area = parcel.area {
                if let centi { out.signed(centi) } else { out.double(area) }
            }
            if let ringArea = parcel.ringArea { out.double(ringArea) }
            if let landUse = parcel.landUse { out.unsigned(UInt64(code(landUse, &landUses, &landUseCodes))) }
            if let owner = parcel.owner { out.unsigned(UInt64(code(owner, &owners, &ownerCodes))) }
            point(parcel.label)
            let afterLabel = previous
            out.unsigned(UInt64(parcel.ring.count))
            for p in parcel.ring { point(p) }
            if flags & Flag.bounds != 0 {
                for value in [parcel.bounds.minX, parcel.bounds.minY, parcel.bounds.maxX, parcel.bounds.maxY] { out.double(value) }
            }
            // Nhãn kế tiếp tính hiệu số so với nhãn này, không so với điểm cuối của ranh.
            previous = afterLabel
        }
        count = sheet.parcels.count
        body = Data(out.bytes)
        self.landUses = landUses
        self.owners = owners
    }

    /// Ném lỗi khi khối byte hỏng.
    func unpack() throws -> CadastralSheetIndex {
        var input = MapByteReader(body)
        let raw = try input.byte() == 1
        let bounds = MapRect(minX: try input.double(), minY: try input.double(), maxX: try input.double(), maxY: try input.double())
        let origin = MapPoint(try input.double(), try input.double())

        var previous = (x: Int64(0), y: Int64(0))
        func point() throws -> MapPoint {
            if raw { return MapPoint(try input.double(), try input.double()) }
            let q = (x: previous.x &+ (try input.signed()), y: previous.y &+ (try input.signed()))
            previous = q
            return MapPoint(origin.x + Double(q.x) / Self.quantum, origin.y + Double(q.y) / Self.quantum)
        }

        var parcels: [CadastralParcel] = []
        parcels.reserveCapacity(count)
        for _ in 0..<count {
            let number = try input.signed()
            let flags = try input.byte()
            var area: Double?
            if flags & Flag.area != 0 {
                area = flags & Flag.areaRaw != 0 ? try input.double() : Double(try input.signed()) / 100
            }
            let ringArea = flags & Flag.ringArea != 0 ? try input.double() : nil
            var landUse: String?
            if flags & Flag.landUse != 0 {
                let at = Int(try input.unsigned())
                guard landUses.indices.contains(at) else { throw MapByteReader.Failure.corrupted }
                landUse = landUses[at]
            }
            var owner: String?
            if flags & Flag.owner != 0 {
                let at = Int(try input.unsigned())
                guard owners.indices.contains(at) else { throw MapByteReader.Failure.corrupted }
                owner = owners[at]
            }
            let label = try point()
            let afterLabel = previous
            let ringCount = Int(try input.unsigned())
            guard ringCount <= input.remaining else { throw MapByteReader.Failure.corrupted }
            var ring: [MapPoint] = []
            ring.reserveCapacity(ringCount)
            for _ in 0..<ringCount { ring.append(try point()) }
            let box = flags & Flag.bounds != 0
                ? MapRect(minX: try input.double(), minY: try input.double(), maxX: try input.double(), maxY: try input.double())
                : MapRect(points: ring)
            previous = afterLabel
            guard number >= Int64(Int.min), number <= Int64(Int.max) else { throw MapByteReader.Failure.corrupted }
            parcels.append(CadastralParcel(number: Int(number), area: area, landUse: landUse, owner: owner, label: label,
                                           ring: ring, ringArea: ringArea, bounds: box))
        }
        guard input.remaining == 0 else { throw MapByteReader.Failure.corrupted }
        return CadastralSheetIndex(parcels: parcels, bounds: bounds)
    }

    /// Gốc làm tròn của tờ: góc dưới trái của khung tờ (hoặc nhãn đầu tiên), lấy phần nguyên mét.
    private static func origin(_ sheet: CadastralSheetIndex) -> MapPoint {
        if !sheet.bounds.isEmpty, sheet.bounds.minX.isFinite, sheet.bounds.minY.isFinite {
            return MapPoint(sheet.bounds.minX.rounded(.down), sheet.bounds.minY.rounded(.down))
        }
        if let first = sheet.parcels.first?.label, first.x.isFinite, first.y.isFinite {
            return MapPoint(first.x.rounded(.down), first.y.rounded(.down))
        }
        return MapPoint(0, 0)
    }
}

/// Ghi số nguyên độ dài thay đổi (LEB128; số có dấu đổi zigzag) và số thực 8 byte little-endian.
struct MapByteWriter {
    var bytes: [UInt8] = []

    mutating func byte(_ value: UInt8) { bytes.append(value) }

    mutating func unsigned(_ value: UInt64) {
        var rest = value
        while rest >= 0x80 {
            bytes.append(UInt8(rest & 0x7F) | 0x80)
            rest >>= 7
        }
        bytes.append(UInt8(rest))
    }

    mutating func signed(_ value: Int64) {
        unsigned(UInt64(bitPattern: (value << 1) ^ (value >> 63)))
    }

    mutating func double(_ value: Double) {
        var bits = value.bitPattern
        for _ in 0..<8 {
            bytes.append(UInt8(bits & 0xFF))
            bits >>= 8
        }
    }
}

struct MapByteReader {
    enum Failure: Error { case corrupted }

    private let bytes: [UInt8]
    private var at = 0

    init(_ data: Data) { bytes = [UInt8](data) }

    var remaining: Int { bytes.count - at }

    mutating func byte() throws -> UInt8 {
        guard at < bytes.count else { throw Failure.corrupted }
        defer { at += 1 }
        return bytes[at]
    }

    mutating func unsigned() throws -> UInt64 {
        var result: UInt64 = 0
        var shift: UInt64 = 0
        while true {
            let next = try byte()
            guard shift < 64 else { throw Failure.corrupted }
            result |= UInt64(next & 0x7F) << shift
            if next < 0x80 { return result }
            shift += 7
        }
    }

    mutating func signed() throws -> Int64 {
        let raw = try unsigned()
        return Int64(bitPattern: raw >> 1) ^ -Int64(bitPattern: raw & 1)
    }

    mutating func double() throws -> Double {
        guard at + 8 <= bytes.count else { throw Failure.corrupted }
        var bits: UInt64 = 0
        for k in 0..<8 { bits |= UInt64(bytes[at + k]) << (UInt64(k) * 8) }
        at += 8
        return Double(bitPattern: bits)
    }
}
