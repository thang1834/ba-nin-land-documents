import Foundation
import zlib

/// Bộ đọc bản vẽ MicroStation V8 (.dgn dạng file ghép OLE2), viết thẳng bằng Swift: không có thư viện mã nguồn mở nào
/// đọc được V8 (GDAL cần ODA SDK). Định dạng tự giải mã trên bản đồ địa chính thật, đối chiếu với bản V7 cùng tờ đọc
/// bằng GDAL; tóm tắt bố cục nằm ở `DgnV8Format`.
///
/// Chỉ đọc model mặc định ("#000000"). Phần tử ra theo thứ tự trong file, toạ độ mét (đã chia UOR và trừ gốc toạ độ
/// toàn cục); cell thường và shared cell đã bung thành phần, complex chain/shape đã nối, cung và elip đã xấp xỉ đoạn
/// thẳng sai lệch không quá 1 cm. Bỏ qua: kích thước (33), tag (37), phần tử ẩn, phần tử 3D của elip/cung/chữ.
public enum DgnV8Reader {
    /// File có chữ ký OLE2 `D0 CF 11 E0 A1 B1 1A E1`. Chỉ xem chữ ký; `read` mới biết có đúng là bản vẽ hay không.
    public static func isV8(_ data: Data) -> Bool {
        DgnCompoundFile.isCompoundFile(data)
    }

    public static func read(data: Data) throws -> DgnDrawing {
        try readDetailed(data: data).drawing
    }

    /// Như `read` nhưng kèm số đếm phần tử bỏ qua, để đo và chẩn đoán.
    static func readDetailed(data: Data) throws -> (drawing: DgnDrawing, report: DgnV8ReadReport) {
        guard isV8(data) else { throw DgnReadError.notDgn }
        let file: DgnCompoundFile
        do {
            file = try DgnCompoundFile(data: data)
        } catch let error as DgnCompoundFile.ReadError {
            throw DgnReadError.corrupted(error.errorDescription ?? "file ghép OLE2 hỏng")
        }
        guard file.entry("/Dgn~H") != nil else { throw DgnReadError.notDgn }
        let models = file.children(of: "/Dgn-Md").filter { !$0.isStream }.map(\.path).sorted()
        guard let model = models.first(where: { $0 == "/Dgn-Md/#000000" }) ?? models.first else {
            throw DgnReadError.unsupported("bản vẽ V8 không có model nào")
        }

        // Thông số model: UOR mỗi đơn vị lưu (mét) và gốc toạ độ toàn cục.
        let header = try inflateStream(file, path: model + "/Dgn~Mh")
        let units = try DgnV8Units(modelHeader: header)

        var buffer: [UInt8] = []
        let dictionary = try appendElements(file, prefix: "/Dgn^Nm/", into: &buffer)
        let graphics = try appendElements(file, prefix: model + "/Dgn^G/", into: &buffer)

        return buffer.withUnsafeBytes { raw in
            var decoder = DgnV8Decoder(view: DgnV8View(raw: raw), units: units, dictionary: dictionary)
            decoder.decode(graphics)
            var report = decoder.report
            report.models = models.count
            let drawing = DgnDrawing(version: 8, elements: decoder.elements, bounds: decoder.bounds,
                                     levelNames: decoder.levelNames, colorTable: decoder.colorTable,
                                     hiddenLevels: decoder.hiddenLevels)
            return (drawing, report)
        }
    }

    // MARK: - Luồng nén

    /// Các luồng "$1", "$2", ... dưới `prefix` theo thứ tự số, giải nén nối vào `buffer`; trả vị trí từng phần tử.
    /// Mỗi luồng: 16 byte đầu (u32 số phần tử, u32, u32, u32) rồi một khối zlib; luồng chỉ 16 byte là rỗng.
    private static func appendElements(_ file: DgnCompoundFile, prefix: String, into buffer: inout [UInt8]) throws -> [DgnV8Element] {
        let numbered: [(Int, String)] = file.streamPaths.compactMap { path in
            guard path.hasPrefix(prefix) else { return nil }
            let tail = path.dropFirst(prefix.count)
            guard tail.first == "$", let number = Int(tail.dropFirst()) else { return nil }
            return (number, path)
        }.sorted { $0.0 < $1.0 }
        var elements: [DgnV8Element] = []
        for (_, path) in numbered {
            let raw = try file.streamBytes(path)
            guard raw.count > 16 else { continue }
            let start = buffer.count
            try inflate(raw, from: 16, into: &buffer, path: path)
            var offset = start
            while offset < buffer.count {
                guard offset + 12 <= buffer.count else { throw DgnReadError.corrupted("phần tử cụt ở cuối \(path)") }
                let words = Int(DgnCompoundFile.u32(buffer, offset + 8))
                let size = 4 + 2 * words
                guard size >= 12, offset + size <= buffer.count else { throw DgnReadError.corrupted("phần tử dài quá luồng \(path)") }
                elements.append(DgnV8Element(start: offset, size: size, type: buffer[offset + 4]))
                offset += size
            }
        }
        return elements
    }

    private static func inflateStream(_ file: DgnCompoundFile, path: String) throws -> [UInt8] {
        guard file.entry(path) != nil else { throw DgnReadError.unsupported("thiếu thông tin model (\(path))") }
        let raw = try file.streamBytes(path)
        var out: [UInt8] = []
        // Luồng thông số model là zlib trần; phòng khi có 16 byte đầu như luồng phần tử.
        let start = raw.count > 1 && raw[0] == 0x78 && (UInt16(raw[0]) << 8 | UInt16(raw[1])) % 31 == 0 ? 0 : 16
        try inflate(raw, from: start, into: &out, path: path)
        return out
    }

    private static func inflate(_ raw: [UInt8], from start: Int, into out: inout [UInt8], path: String) throws {
        guard start < raw.count else { throw DgnReadError.corrupted("luồng \(path) rỗng") }
        var stream = z_stream()
        guard inflateInit_(&stream, ZLIB_VERSION, Int32(MemoryLayout<z_stream>.size)) == Z_OK else {
            throw DgnReadError.corrupted("không khởi tạo được zlib")
        }
        defer { inflateEnd(&stream) }
        var chunk = [UInt8](repeating: 0, count: 1 << 18)
        var status: Int32 = Z_OK
        raw.withUnsafeBufferPointer { input in
            stream.next_in = UnsafeMutablePointer(mutating: input.baseAddress! + start)
            stream.avail_in = uInt(input.count - start)
            repeat {
                let produced: Int = chunk.withUnsafeMutableBufferPointer { output in
                    stream.next_out = output.baseAddress
                    stream.avail_out = uInt(output.count)
                    status = zlib.inflate(&stream, Z_NO_FLUSH)
                    return output.count - Int(stream.avail_out)
                }
                out.append(contentsOf: chunk[0..<produced])
            } while status == Z_OK && (stream.avail_in > 0 || stream.avail_out == 0)
        }
        guard status == Z_STREAM_END else { throw DgnReadError.corrupted("không giải nén được luồng \(path) (zlib \(status))") }
    }
}

/// Số đếm của một lần đọc: phần tử đồ hoạ đã ra theo loại và phần tử bỏ qua theo lý do.
struct DgnV8ReadReport: Sendable {
    var models = 1
    var emitted: [Int: Int] = [:]
    var skipped: [String: Int] = [:]

    mutating func skip(_ reason: String) { skipped[reason, default: 0] += 1 }
}

// MARK: - Bố cục

/// Bố cục bản ghi V8 đã giải mã (offset tính từ đầu phần tử, số little-endian):
///
/// Phần đầu chung (36 byte): +4 u8 loại; +6 u16 cờ (0x2000 có thành phần theo sau, 0x4000 là thành phần, 0x1000 phần tử
/// đồ hoạ); +8 u32 số word theo sau, cả phần tử dài 4 + 2·word byte; +12 u32 vị trí linkage, linkage bắt đầu ở
/// 4 + 2·giá trị; +16 u32 mã level nội bộ; +20 u64 mã phần tử; +28 double thời điểm sửa (ms từ 1970).
///
/// Phần hiển thị (đồ hoạ): +36 u32 graphic group; +44 u16 thuộc tính kiểu V7 (4 bit thấp là class, 0x80 ẩn, 0x8000
/// lỗ); +48 i32 kiểu nét (0...7, 0x7FFFFFFF theo level, 0x7FFFFFFE theo cell, khác là kiểu nét riêng); +52 u32 độ dày
/// (0xFFFFFFFF theo level); +56 u32 màu (0...255 chỉ số bảng màu, 0xFFFFFFFF theo level, 0xFFFFFFFE theo cell, lớn hơn
/// 255 là màu mở rộng); +60 khung bao 48 byte (số nguyên UOR); dữ liệu riêng từ +108.
enum DgnV8Format {
    static let headerSize = 36
    static let bodyStart = 108
    static let flagHasChildren: UInt16 = 0x2000
    static let flagComponent: UInt16 = 0x4000
    static let propsInvisible: UInt16 = 0x0080
    static let stringLinkage: UInt16 = 0x56D2
    /// Linkage mặt nạ level của view: mỗi level `bits` bit, 0 là tắt.
    static let levelMaskLinkage: UInt16 = 0x5710
    /// Cờ view đang mở (u32 ở +252 của phần tử view loại 98).
    static let viewOpen: UInt32 = 0x1_0000
    static let colorByLevel: UInt32 = 0xFFFF_FFFF
    static let colorByCell: UInt32 = 0xFFFF_FFFE
    static let styleByLevel: Int32 = 0x7FFF_FFFF
    static let styleByCell: Int32 = 0x7FFF_FFFE
}

struct DgnV8Element: Sendable {
    var start: Int
    var size: Int
    var type: UInt8
}

/// Đơn vị của model, đọc từ phần tử loại 66 nằm sau 4096 byte đầu của luồng "Dgn~Mh": +100 double UOR mỗi đơn vị lưu
/// (bản đồ địa chính lưu theo mét: 1000 hoặc 100), +116/+124/+132 double gốc toạ độ toàn cục (UOR).
struct DgnV8Units: Sendable {
    var uorPerMeter: Double
    var originX: Double
    var originY: Double

    init(uorPerMeter: Double, originX: Double, originY: Double) {
        self.uorPerMeter = uorPerMeter
        self.originX = originX
        self.originY = originY
    }

    init(modelHeader bytes: [UInt8]) throws {
        var offset: Int?
        if bytes.count >= 4096 + 140, bytes[4096 + 4] == 66 { offset = 4096 }
        if offset == nil, bytes.count >= 140, bytes[4] == 66 { offset = 0 }
        guard let base = offset else { throw DgnReadError.unsupported("không nhận ra thông tin model") }
        func double(_ at: Int) -> Double {
            Double(bitPattern: DgnCompoundFile.u64(bytes, base + at))
        }
        let uor = double(100)
        let x = double(116), y = double(124)
        guard uor.isFinite, uor > 0, x.isFinite, y.isFinite else { throw DgnReadError.corrupted("đơn vị model không hợp lệ") }
        self.init(uorPerMeter: uor, originX: x, originY: y)
    }

    func point(_ x: Double, _ y: Double) -> MapPoint {
        MapPoint((x - originX) / uorPerMeter, (y - originY) / uorPerMeter)
    }
}

/// Đọc số không căn hàng trên bộ đệm đã giải nén (máy Apple đều little-endian).
struct DgnV8View {
    let raw: UnsafeRawBufferPointer

    @inline(__always) func u8(_ o: Int) -> UInt8 { raw[o] }
    @inline(__always) func u16(_ o: Int) -> UInt16 { UInt16(littleEndian: raw.loadUnaligned(fromByteOffset: o, as: UInt16.self)) }
    @inline(__always) func u32(_ o: Int) -> UInt32 { UInt32(littleEndian: raw.loadUnaligned(fromByteOffset: o, as: UInt32.self)) }
    @inline(__always) func i32(_ o: Int) -> Int32 { Int32(bitPattern: u32(o)) }
    @inline(__always) func u64(_ o: Int) -> UInt64 { UInt64(littleEndian: raw.loadUnaligned(fromByteOffset: o, as: UInt64.self)) }
    @inline(__always) func f64(_ o: Int) -> Double { Double(bitPattern: u64(o)) }
    func bytes(_ o: Int, _ count: Int) -> [UInt8] { Array(raw[o..<(o + count)]) }
}

/// Phép biến đổi affine 2D trong không gian UOR: x' = a·x + b·y + tx, y' = c·x + d·y + ty.
struct DgnV8Affine {
    var a = 1.0, b = 0.0, c = 0.0, d = 1.0, tx = 0.0, ty = 0.0

    func apply(_ x: Double, _ y: Double) -> (Double, Double) { (a * x + b * y + tx, c * x + d * y + ty) }

    /// self ∘ inner: áp `inner` trước rồi tới self.
    func after(_ inner: DgnV8Affine) -> DgnV8Affine {
        DgnV8Affine(a: a * inner.a + b * inner.c, b: a * inner.b + b * inner.d,
                    c: c * inner.a + d * inner.c, d: c * inner.b + d * inner.d,
                    tx: a * inner.tx + b * inner.ty + tx, ty: c * inner.tx + d * inner.ty + ty)
    }

    var scale: Double { sqrt(abs(a * d - b * c)) }
    var rotation: Double { atan2(c, a) }
}

// MARK: - Giải mã

private struct DgnV8Level {
    var code: Int
    var name: String?
    var color: UInt32
}

private struct DgnV8Frame {
    var transform: DgnV8Affine?
    var cell: String?
    /// Shared cell đang bung, chặn định nghĩa chứa (gián tiếp) chính nó.
    var expanding: Set<String> = []
    var color = 0
    var weight = 0
    var style = 0
}

/// View đã lưu (phần tử 98) và mặt nạ level của nó (phần tử 99 ngay sau).
private struct DgnV8View98 {
    var index: Int
    var isOpen: Bool
    /// Trạng thái theo mã level nội bộ: false là tắt. Mã không có trong mặt nạ coi như bật.
    var displayed: [UInt32: Bool] = [:]
}

private struct DgnV8SharedCell {
    var range: Range<Int>
    var originX: Double
    var originY: Double
}

struct DgnV8Decoder {
    let view: DgnV8View
    let units: DgnV8Units
    private let dictionary: [DgnV8Element]
    private var levels: [UInt32: DgnV8Level] = [:]
    private var levelNumbers: [UInt32: Int] = [:]
    private var sharedCells: [String: DgnV8SharedCell] = [:]
    private(set) var colorTable: [UInt32]?
    private(set) var levelNames: [Int: String] = [:]
    private(set) var hiddenLevels: Set<Int> = []
    private(set) var elements: [DgnElement] = []
    private(set) var bounds = MapRect.empty
    private(set) var report = DgnV8ReadReport()

    /// Tầng lồng tối đa của cell/shared cell, chặn định nghĩa tự chứa chính nó.
    private static let maxDepth = 12
    /// Sai lệch tối đa khi xấp xỉ cung bằng đoạn thẳng, mét.
    private static let chordTolerance = 0.01

    init(view: DgnV8View, units: DgnV8Units, dictionary: [DgnV8Element]) {
        self.view = view
        self.units = units
        self.dictionary = dictionary
        readDictionary()
    }

    // MARK: Từ điển: bảng level, bảng màu, định nghĩa shared cell

    private mutating func readDictionary() {
        var tableOwner: UInt64 = 0
        var views: [DgnV8View98] = []
        var index = 0
        while index < dictionary.count {
            let element = dictionary[index]
            let s = element.start
            switch element.type {
            case 98 where element.size >= 272:
                // View: +252 u32 cờ (0x10000 đang mở), +268 u32 số thứ tự view (0 là view 1).
                views.append(DgnV8View98(index: Int(view.u32(s + 268)), isOpen: view.u32(s + 252) & DgnV8Format.viewOpen != 0))
            case 99 where index > 0 && dictionary[index - 1].type == 98 && dictionary[index - 1].size >= 272 && !views.isEmpty:
                views[views.count - 1].displayed = levelMask(element)
            case 96 where element.size >= 52:
                // Đầu bảng: +16 mã bảng, +44 u64 mã phần tử sở hữu (0 là của chính file, khác là của file tham chiếu).
                if view.u32(s + 16) == 1 { tableOwner = view.u64(s + 44) }
            case 95 where element.size >= 100 && view.u32(s + 16) == 1 && tableOwner == 0:
                // Mục bảng level: +36 mã nội bộ, +60 màu, +96 số level người dùng thấy; tên ở linkage chuỗi số 1.
                let id = view.u32(s + 36)
                if levels[id] == nil {
                    levels[id] = DgnV8Level(code: Int(view.u32(s + 96)), name: stringLinkage(element, id: 1), color: view.u32(s + 60))
                }
            case 5 where element.size >= 38 + 768 && view.u32(s + 16) == 1 && colorTable == nil:
                // Bảng màu như V7: +36 u16 cờ, +38 bộ RGB của màu 255 (nền), rồi màu 0...254.
                var table = [UInt32](repeating: 0, count: 256)
                func rgb(_ o: Int) -> UInt32 { UInt32(view.u8(o)) << 16 | UInt32(view.u8(o + 1)) << 8 | UInt32(view.u8(o + 2)) }
                table[255] = rgb(s + 38)
                for color in 0..<255 { table[color] = rgb(s + 41 + 3 * color) }
                colorTable = table
            case 34 where element.size >= 260:
                // Định nghĩa shared cell: +108 u32 tổng số phần tử con (mọi tầng) theo ngay sau; gốc ở +236.
                let count = Int(view.u32(s + 108))
                let end = min(dictionary.count, index + 1 + count)
                if let name = stringLinkage(element, id: 1), sharedCells[name] == nil {
                    sharedCells[name] = DgnV8SharedCell(range: (index + 1)..<end, originX: view.f64(s + 236), originY: view.f64(s + 244))
                }
                index = end
                continue
            default:
                break
            }
            index += 1
        }
        for id in levels.keys { levelNumbers[id] = levelNumber(id) }
        hiddenLevels = Self.hidden(levels: Array(levels.keys), numbers: levelNumbers, views: views)
        for (id, level) in levels {
            guard let name = level.name else { continue }
            let number = levelNumber(id)
            if levelNames[number] == nil || level.code == number { levelNames[number] = name }
        }
    }

    /// Level MicroStation không vẽ: tắt trong mọi view đang mở (không view nào mở thì xét view 1). Một số level chỉ
    /// coi là tắt khi mọi mã nội bộ quy về số đó đều tắt.
    private static func hidden(levels: [UInt32], numbers: [UInt32: Int], views: [DgnV8View98]) -> Set<Int> {
        var shown = views.filter(\.isOpen)
        if shown.isEmpty { shown = views.filter { $0.index == 0 }.prefix(1).map { $0 } }
        guard !shown.isEmpty else { return [] }
        var state: [Int: Bool] = [:]
        for id in levels where id != 0 {
            let off = shown.allSatisfy { $0.displayed[id] == false }
            let number = numbers[id] ?? Int(id)
            state[number] = (state[number] ?? true) && off
        }
        return Set(state.filter(\.value).map(\.key))
    }

    /// Mặt nạ level của một view (phần tử 99). Linkage 0x5710 (bản V8, đủ mọi level): u32, u32 số bit mỗi level, u32 số
    /// level, u32 số word, rồi dãy giá trị theo mã level 0, 1, 2… (2 bit: 0 tắt, khác 0 bật). Không có linkage thì dùng
    /// mặt nạ 64 bit kiểu V7 ở +56 (+52 u32 số level): bit k là level k + 1, 1 là bật.
    private func levelMask(_ element: DgnV8Element) -> [UInt32: Bool] {
        let s = element.start
        let end = s + element.size
        var p = s + 4 + 2 * Int(view.u32(s + 12))
        while element.size >= 16, p + 20 <= end {
            let head = view.u16(p)
            guard head & 0x0F00 == 0 else { break }
            let length = (Int(head & 0xFF) + 1) * 2
            if view.u16(p + 2) == DgnV8Format.levelMaskLinkage {
                let bits = Int(view.u32(p + 8)), count = Int(view.u32(p + 12))
                guard [1, 2, 4, 8].contains(bits), count <= 1 << 20, p + 20 + (count * bits + 7) / 8 <= end else { break }
                var mask: [UInt32: Bool] = [:]
                for level in 0..<count {
                    let bit = level * bits
                    let value = (Int(view.u8(p + 20 + bit / 8)) >> (bit % 8)) & ((1 << bits) - 1)
                    mask[UInt32(level)] = value != 0
                }
                return mask
            }
            p += length
        }
        guard element.size >= 64 else { return [:] }
        let bits = view.u64(s + 56)
        var mask: [UInt32: Bool] = [:]
        for k in 0..<min(64, Int(view.u32(s + 52))) { mask[UInt32(k + 1)] = (bits >> UInt64(k)) & 1 == 1 }
        return mask
    }

    /// Số level người dùng thấy. File chuyển từ V7 giữ mã = số 1...63. Level tạo thêm trong V8 (số từ 64) mà tên là
    /// một số 1...63 (thường do nhập từ DWG: level "10", "13") được quy về số ấy để khớp quy ước level của bản đồ V7.
    private func levelNumber(_ id: UInt32) -> Int {
        guard let level = levels[id] else { return Int(id) }
        if level.code >= 64, let name = level.name, !name.isEmpty, name.allSatisfy(\.isASCII),
           let number = Int(name), (1...63).contains(number) {
            return number
        }
        return level.code
    }

    /// Linkage chuỗi (mã 0x56D2): u16 đầu (8 bit thấp + 1 là số word), u16 mã, u32 số thứ tự chuỗi, u32 số byte, chuỗi.
    private func stringLinkage(_ element: DgnV8Element, id: UInt32) -> String? {
        let end = element.start + element.size
        guard element.size >= 16 else { return nil }
        var p = element.start + 4 + 2 * Int(view.u32(element.start + 12))
        while p + 4 <= end {
            let head = view.u16(p)
            guard head & 0x0F00 == 0 else { return nil }
            let length = (Int(head & 0xFF) + 1) * 2
            if view.u16(p + 2) == DgnV8Format.stringLinkage, p + 12 <= end, view.u32(p + 4) == id {
                let count = min(Int(view.u32(p + 8)), end - (p + 12))
                return Self.decodeString(view.bytes(p + 12, max(0, count)))
            }
            p += length
        }
        return nil
    }

    /// Chuỗi V8: "FF FE 01 00" rồi byte Latin-1, "FF FE"/"FF FD" rồi UTF-16LE, còn lại là byte 8 bit.
    static func decodeString(_ bytes: [UInt8]) -> String {
        if let unicode = unicodeText(bytes) { return unicode }
        let body = Array(bytes.prefix { $0 != 0 })
        return String(bytes: body, encoding: .utf8) ?? String(decoding: body.map { UInt16($0) }, as: UTF16.self)
    }

    static func unicodeText(_ bytes: [UInt8]) -> String? {
        guard bytes.count >= 2, bytes[0] == 0xFF, bytes[1] == 0xFE || bytes[1] == 0xFD else { return nil }
        if bytes.count >= 4, bytes[2] == 0x01, bytes[3] == 0x00 {
            return String(decoding: bytes[4...].prefix { $0 != 0 }.map { UInt16($0) }, as: UTF16.self)
        }
        var units: [UInt16] = []
        var i = 2
        while i + 1 < bytes.count {
            let unit = UInt16(bytes[i]) | UInt16(bytes[i + 1]) << 8
            if unit == 0 { break }
            units.append(unit)
            i += 2
        }
        return String(decoding: units, as: UTF16.self)
    }

    // MARK: Phần tử đồ hoạ

    mutating func decode(_ graphics: [DgnV8Element]) {
        elements.reserveCapacity(graphics.count)
        var index = 0
        while index < graphics.count {
            index = walk(graphics, index, limit: graphics.count, frame: DgnV8Frame(), depth: 0)
        }
    }

    private func flags(_ e: DgnV8Element) -> UInt16 { view.u16(e.start + 6) }

    /// Chỉ số ngay sau phần tử `index` và mọi thành phần của nó.
    private func subtreeEnd(_ list: [DgnV8Element], _ index: Int, limit: Int) -> Int {
        let element = list[index]
        switch element.type {
        case 2, 34:
            guard element.size >= 112 else { return index + 1 }
            return min(limit, index + 1 + Int(view.u32(element.start + 108)))
        case 7, 12, 14:
            guard element.size >= 112 else { return index + 1 }
            var next = index + 1
            var remaining = Int(view.u32(element.start + 108))
            while remaining > 0, next < limit {
                next = subtreeEnd(list, next, limit: limit)
                remaining -= 1
            }
            return next
        default:
            guard flags(element) & DgnV8Format.flagHasChildren != 0 else { return index + 1 }
            // Đầu phức loại khác: thành phần là các phần tử có cờ "thành phần" theo sau.
            var next = index + 1
            while next < limit, flags(list[next]) & DgnV8Format.flagComponent != 0 { next += 1 }
            return next
        }
    }

    private mutating func walk(_ list: [DgnV8Element], _ index: Int, limit: Int, frame: DgnV8Frame, depth: Int) -> Int {
        let element = list[index]
        let end = subtreeEnd(list, index, limit: limit)
        guard element.size >= DgnV8Format.bodyStart else {
            report.skip("ngắn")
            return end
        }
        if view.u16(element.start + 44) & DgnV8Format.propsInvisible != 0 {
            report.skip("ẩn")
            return end
        }
        switch element.type {
        case 2:
            guard depth < Self.maxDepth else { report.skip("lồng quá sâu"); return end }
            var inner = frame
            inner.cell = stringLinkage(element, id: 1) ?? frame.cell
            let symbology = resolve(element, frame: frame)
            (inner.color, inner.weight, inner.style) = (symbology.color, symbology.weight, symbology.style)
            var next = index + 1
            while next < end { next = walk(list, next, limit: end, frame: inner, depth: depth + 1) }
        case 35:
            expandSharedCell(element, frame: frame, depth: depth)
        case 12, 14:
            emitComplex(list, index, end: end, frame: frame)
        case 7:
            var next = index + 1
            while next < end {
                let child = list[next]
                if child.type != 17 {
                    report.skip("loại \(child.type) trong text node")
                } else if child.size < DgnV8Format.bodyStart || view.u16(child.start + 44) & DgnV8Format.propsInvisible != 0 {
                    report.skip("ẩn")
                } else {
                    emitText(child, frame: frame, type: 17)
                }
                next = subtreeEnd(list, next, limit: end)
            }
        case 3, 4, 6, 11, 15, 16:
            emitShape(element, frame: frame)
        case 17:
            emitText(element, frame: frame, type: 17)
        default:
            report.skip("loại \(element.type)")
        }
        return end
    }

    private mutating func expandSharedCell(_ element: DgnV8Element, frame: DgnV8Frame, depth: Int) {
        let s = element.start
        guard depth < Self.maxDepth else { report.skip("lồng quá sâu"); return }
        guard element.size >= 260 else { report.skip("shared cell ngắn"); return }
        guard let name = stringLinkage(element, id: 1), let definition = sharedCells[name] else {
            report.skip("shared cell thiếu định nghĩa")
            return
        }
        guard !frame.expanding.contains(name) else { report.skip("shared cell tự chứa"); return }
        // Ma trận 3×3 theo hàng ở +164, gốc đặt ở +236; thành phần định nghĩa tính quanh gốc của định nghĩa.
        let m = (0..<9).map { view.f64(s + 164 + 8 * $0) }
        let ox = view.f64(s + 236), oy = view.f64(s + 244)
        guard (m + [ox, oy]).allSatisfy(\.isFinite) else { report.skip("shared cell hỏng"); return }
        var placement = DgnV8Affine(a: m[0], b: m[1], c: m[3], d: m[4], tx: ox, ty: oy)
        placement = placement.after(DgnV8Affine(tx: -definition.originX, ty: -definition.originY))
        var inner = frame
        inner.transform = (frame.transform ?? DgnV8Affine()).after(placement)
        inner.cell = name
        inner.expanding.insert(name)
        let symbology = resolve(element, frame: frame)
        (inner.color, inner.weight, inner.style) = (symbology.color, symbology.weight, symbology.style)
        var next = definition.range.lowerBound
        while next < definition.range.upperBound {
            next = walk(dictionary, next, limit: definition.range.upperBound, frame: inner, depth: depth + 1)
        }
    }

    // MARK: Ký hiệu

    private func resolve(_ element: DgnV8Element, frame: DgnV8Frame) -> (level: Int, color: Int, weight: Int, style: Int, group: Int) {
        let s = element.start
        let id = view.u32(s + 16)
        let rawColor = view.u32(s + 56)
        let color: Int
        switch rawColor {
        case 0...255: color = Int(rawColor)
        case DgnV8Format.colorByLevel:
            let levelColor = levels[id]?.color ?? 0
            color = levelColor <= 255 ? Int(levelColor) : Int(levelColor & 0xFF)
        case DgnV8Format.colorByCell: color = frame.color
        // Màu mở rộng: 8 bit thấp là chỉ số bảng màu gần nhất (bảng RGB mở rộng chưa giải mã được).
        default: color = Int(rawColor & 0xFF)
        }
        let rawWeight = view.u32(s + 52)
        let weight = rawWeight <= 31 ? Int(rawWeight) : (rawWeight == DgnV8Format.colorByCell ? frame.weight : 0)
        let rawStyle = view.i32(s + 48)
        let style: Int
        switch rawStyle {
        case 0...7: style = Int(rawStyle)
        case DgnV8Format.styleByCell: style = frame.style
        default: style = 0
        }
        return (levelNumbers[id] ?? Int(id), color, weight, style, Int(view.u32(s + 36)))
    }

    private mutating func append(_ element: DgnV8Element, type: Int, geometry: DgnGeometry, frame: DgnV8Frame) {
        let symbology = resolve(element, frame: frame)
        switch geometry {
        case .polyline(let points), .polygon(let points):
            for point in points { bounds.include(point) }
        case .point(let point):
            bounds.include(point)
        case .text(let text):
            bounds.include(text.origin)
        }
        elements.append(DgnElement(type: type, level: symbology.level, color: symbology.color, weight: symbology.weight,
                                   style: symbology.style, geometry: geometry, cell: frame.cell, group: symbology.group))
        report.emitted[type, default: 0] += 1
    }

    // MARK: Hình

    private func linkageStart(_ element: DgnV8Element) -> Int {
        min(element.size, 4 + 2 * Int(view.u32(element.start + 12)))
    }

    /// Đỉnh (UOR, chưa biến đổi) của line, line string, shape, curve, cung, elip; nil khi không đọc được.
    private func vertices(_ element: DgnV8Element, frame: DgnV8Frame) -> [(Double, Double)]? {
        let s = element.start
        let body = linkageStart(element) - DgnV8Format.bodyStart
        let scale = (frame.transform?.scale ?? 1) / units.uorPerMeter
        switch element.type {
        case 3:
            if body == 48 {
                // Line 3D: hai điểm x, y, z.
                return [(view.f64(s + 108), view.f64(s + 116)), (view.f64(s + 132), view.f64(s + 140))]
            }
            guard body >= 32 else { return nil }
            return [(view.f64(s + 108), view.f64(s + 116)), (view.f64(s + 124), view.f64(s + 132))]
        case 4, 6, 11:
            guard body >= 8 else { return nil }
            let count = Int(view.u32(s + 108))
            let stride: Int
            if body - 8 == count * 16 { stride = 16 } else if body - 8 == count * 24 { stride = 24 } else { return nil }
            return (0..<count).map { (view.f64(s + 116 + stride * $0), view.f64(s + 124 + stride * $0)) }
        case 15:
            guard body == 40 else { return nil }
            let a = view.f64(s + 108), b = view.f64(s + 116), rotation = view.f64(s + 124)
            return Self.arc(cx: view.f64(s + 132), cy: view.f64(s + 140), a: a, b: b, rotation: rotation,
                            start: 0, sweep: 2 * .pi, closed: true, metersPerUnit: scale)
        case 16:
            guard body == 56 else { return nil }
            return Self.arc(cx: view.f64(s + 148), cy: view.f64(s + 156), a: view.f64(s + 124), b: view.f64(s + 132),
                            rotation: view.f64(s + 140), start: view.f64(s + 108), sweep: view.f64(s + 116), closed: false,
                            metersPerUnit: scale)
        default:
            return nil
        }
    }

    /// Điểm trên elip tâm (cx, cy), bán trục a, b, xoay `rotation` (radian), từ góc `start` quét `sweep` (radian, dương
    /// là ngược chiều kim đồng hồ). Số đoạn đủ để dây cung lệch không quá 1 cm.
    static func arc(cx: Double, cy: Double, a: Double, b: Double, rotation: Double, start: Double, sweep: Double,
                    closed: Bool, metersPerUnit: Double) -> [(Double, Double)]? {
        guard [cx, cy, a, b, rotation, start, sweep].allSatisfy(\.isFinite) else { return nil }
        let radius = max(abs(a), abs(b)) * metersPerUnit
        let span = closed ? 2 * Double.pi : min(abs(sweep), 2 * .pi)
        var segments: Int
        if radius <= chordTolerance / 2 {
            segments = 1
        } else {
            let step = 2 * acos(1 - chordTolerance / radius)
            segments = Int((span / step).rounded(.up))
        }
        segments = max(segments, closed ? 8 : max(1, Int((span / (Double.pi / 4)).rounded(.up))))
        segments = min(segments, 4096)
        let direction: Double = closed ? 1 : (sweep < 0 ? -1 : 1)
        let cr = cos(rotation), sr = sin(rotation)
        let count = closed ? segments : segments + 1
        var points: [(Double, Double)] = []
        points.reserveCapacity(count)
        for i in 0..<count {
            let t = start + direction * span * Double(i) / Double(segments)
            let x = a * cos(t), y = b * sin(t)
            points.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
        }
        return points
    }

    private func toMeters(_ points: [(Double, Double)], frame: DgnV8Frame) -> [MapPoint] {
        if let transform = frame.transform {
            return points.map { let (x, y) = transform.apply($0.0, $0.1); return units.point(x, y) }
        }
        return points.map { units.point($0.0, $0.1) }
    }

    private mutating func emitShape(_ element: DgnV8Element, frame: DgnV8Frame) {
        guard var raw = vertices(element, frame: frame) else {
            report.skip("loại \(element.type) không đọc được")
            return
        }
        // Curve: hai đỉnh đầu và hai đỉnh cuối chỉ định hướng tiếp tuyến, không vẽ.
        if element.type == 11 { raw = raw.count >= 6 ? Array(raw[2..<(raw.count - 2)]) : raw }
        guard raw.allSatisfy({ $0.0.isFinite && $0.1.isFinite }), !raw.isEmpty else {
            report.skip("toạ độ hỏng")
            return
        }
        let points = toMeters(raw, frame: frame)
        let type = Int(element.type)
        let geometry: DgnGeometry
        switch element.type {
        case _ where points.dropFirst().allSatisfy({ $0 == points[0] }):
            geometry = .point(points[0])
        case 6, 15:
            geometry = .polygon(Self.openRing(points))
        default:
            geometry = .polyline(points)
        }
        append(element, type: type, geometry: geometry, frame: frame)
    }

    private static func openRing(_ points: [MapPoint]) -> [MapPoint] {
        if points.count > 1, points.first == points.last { return Array(points.dropLast()) }
        return points
    }

    private mutating func emitComplex(_ list: [DgnV8Element], _ index: Int, end: Int, frame: DgnV8Frame) {
        let header = list[index]
        var raw: [(Double, Double)] = []
        var next = index + 1
        while next < end {
            let child = list[next]
            next = subtreeEnd(list, next, limit: end)
            guard var part = vertices(child, frame: frame) else {
                report.skip("thành phần loại \(child.type) của complex")
                continue
            }
            if child.type == 11 { part = part.count >= 6 ? Array(part[2..<(part.count - 2)]) : part }
            if let last = raw.last, let first = part.first, same(last, first) { part.removeFirst() }
            raw.append(contentsOf: part)
        }
        guard !raw.isEmpty, raw.allSatisfy({ $0.0.isFinite && $0.1.isFinite }) else {
            report.skip("complex rỗng")
            return
        }
        let points = toMeters(raw, frame: frame)
        let geometry: DgnGeometry = header.type == 14 ? .polygon(Self.openRing(points)) : .polyline(points)
        append(header, type: Int(header.type), geometry: geometry, frame: frame)
    }

    /// Hai đầu nối của thành phần complex trùng nhau (lệch dưới 0,01 mm).
    private func same(_ p: (Double, Double), _ q: (Double, Double)) -> Bool {
        let tolerance = units.uorPerMeter * 1e-5
        return abs(p.0 - q.0) <= tolerance && abs(p.1 - q.1) <= tolerance
    }

    /// Chữ 2D: +108 u32 phông, +112 u8 justification, +114 u16 số byte chữ, +116/+124 double hệ số rộng/cao (đơn vị
    /// 1000/6 UOR như V7), +148 double góc xoay (radian), +156/+164 double điểm gốc, +172 u16, chữ từ +174.
    private mutating func emitText(_ element: DgnV8Element, frame: DgnV8Frame, type: Int) {
        let s = element.start
        let limit = linkageStart(element)
        guard limit >= 174 else { report.skip("chữ ngắn"); return }
        let count = min(Int(view.u16(s + 114)), limit - 174)
        let bytes = view.bytes(s + 174, max(0, count))
        var x = view.f64(s + 156), y = view.f64(s + 164)
        var width = view.f64(s + 116) * 6 / 1000 / units.uorPerMeter
        var height = view.f64(s + 124) * 6 / 1000 / units.uorPerMeter
        var rotation = view.f64(s + 148)
        guard [x, y, width, height, rotation].allSatisfy(\.isFinite) else { report.skip("chữ hỏng"); return }
        if let transform = frame.transform {
            (x, y) = transform.apply(x, y)
            width *= hypot(transform.a, transform.c)
            height *= hypot(transform.b, transform.d)
            rotation += transform.rotation
        }
        let text = DgnText(origin: units.point(x, y), height: height, width: width, rotation: rotation,
                           justification: Int(view.u8(s + 112)), font: Int(view.u32(s + 108)), bytes: bytes,
                           unicode: Self.unicodeText(bytes))
        append(element, type: type, geometry: .text(text), frame: frame)
    }
}
