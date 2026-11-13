import Foundation

// Bộ đọc bản vẽ MicroStation V7 (định dạng ISFF của Intergraph), thuần Swift.
//
// File là chuỗi phần tử nối tiếp, phần tử nào cũng mở đầu bằng 4 byte: byte 0 là level (6 bit thấp) và bit "thành phần
// của phần tử phức" (0x80), byte 1 là loại (7 bit thấp) và bit "đã xoá" (0x80), byte 2-3 là số từ 16 bit còn lại.
// Phần tử đồ hoạ có thêm phần đầu tới byte 36: khung bao, graphic group (28), chỉ số thuộc tính (30), thuộc tính (32),
// kiểu nét và độ dày (34), màu (35). Hết file là hai byte FF FF.
//
// Phần tử đầu là TCB (loại 9): đơn vị (số UOR mỗi đơn vị phụ, số đơn vị phụ mỗi đơn vị chính, tên đơn vị chính), gốc
// toạ độ toàn cục và cờ 3D. Toạ độ ra mét = (UOR / (UOR mỗi đơn vị chính) − gốc) × số mét của đơn vị chính, cùng cách
// dgnlib của GDAL tính ra đơn vị chính rồi nhân thêm đơn vị.
//
// Phần tử phức (cell, complex chain/shape, text node, shared cell definition, B-spline) có độ dài toàn bộ ghi trong
// phần đầu; các thành phần theo ngay sau và có bit 0x80 ở byte 0.
//
// Cách đổi sang `DgnDrawing`:
// - line, line string, shape, curve, cung, elip, chữ đọc thẳng; cung/elip/curve/B-spline chia đoạn lệch không quá 1 cm.
// - complex chain/shape (12/14) nối thành phần thành một đường, mang loại và symbology của phần đầu.
// - text node (7): mỗi dòng chữ con thành một phần tử loại 7 (chữ đơn là 17).
// - cell (2): thành phần giữ loại của mình, `cell` là tên cell gần nhất bao nó (cell lồng lấy tên cell trong cùng).
// - shared cell: định nghĩa (34) không vẽ; mỗi phần tử đặt (35) vẽ lại thành phần của định nghĩa theo ma trận và gốc
//   đặt, `cell` là tên shared cell. GDAL không đọc shared cell (bản đồ thật dùng nhiều cho ký hiệu).
// - phần tử đã xoá và mọi thành phần của phần tử phức đã xoá bị bỏ.
// - liên kết 0x51A9 (phần lẻ dưới một UOR của đỉnh) được cộng vào toạ độ như GDAL.
// - đơn vị chính "cm", "mm"... đổi ra mét; gốc toàn cục đặt nhầm (đẩy bản đồ ra ngoài Việt Nam) bị bỏ.
// - `hiddenLevels` lấy từ mặt nạ level của các view đang mở trong TCB; phần tử trên level ẩn vẫn được đọc ra.

public enum DgnV7Reader {
    /// File bắt đầu bằng TCB của V7: `08 09 FE 02` (2D) hay `C8 09 FE 02` (3D).
    public static func isV7(_ data: Data) -> Bool {
        guard data.count >= 4 else { return false }
        let start = data.startIndex
        let first = data[start]
        return (first == 0x08 || first == 0xC8) && data[start + 1] == 0x09 && data[start + 2] == 0xFE
            && data[start + 3] == 0x02
    }

    /// Đọc cả bản vẽ. Ném `DgnReadError.notDgn` khi không phải DGN, `.unsupported` với file V8 (OLE), `.corrupted` khi
    /// TCB hỏng; phần tử cuối bị cắt cụt thì dừng ở đó và giữ những gì đã đọc.
    public static func read(data: Data) throws -> DgnDrawing {
        try parse(data: data).drawing
    }

    // MARK: Kết quả chi tiết (cho kiểm chứng)

    /// Một phần tử đã đọc kèm chỗ nó đến từ đâu trong file.
    struct Item {
        enum Origin: Equatable {
            /// Phần tử đơn (kể cả thành phần của cell).
            case element
            /// Complex chain/shape đã gộp thành phần.
            case complex
            /// Dòng chữ con của text node.
            case textNode
            /// B-spline đã tính thành đường.
            case spline
            /// Thành phần của shared cell, đã đặt theo phần tử 35.
            case sharedCell
        }

        var element: DgnElement
        /// Số thứ tự (từ 0) của phần tử gốc trong file, đếm cả phần tử không đồ hoạ và phần tử đã xoá; thành phần của
        /// shared cell mang số của phần tử đặt cell (35).
        var source: Int
        var origin: Origin
    }

    struct Parsed {
        var drawing: DgnDrawing
        var items: [Item]
        var is3D: Bool
        /// Số mét của một đơn vị chính của file (1 với "m", 0,01 với "cm").
        var metersPerMasterUnit: Double
        /// File dừng giữa chừng (phần tử cuối dài quá cuối file) thay vì kết thúc bằng FF FF.
        var truncated: Bool
        /// Phần tử đặt shared cell không đọc được (thiếu định nghĩa, bản vẽ 3D).
        var skippedSharedCells: Int
        /// Đã bỏ gốc toạ độ toàn cục của TCB vì nó đẩy bản đồ VN-2000 ra ngoài Việt Nam (xem
        /// `DgnV7Parser.dropMisplacedGlobalOrigin`).
        var ignoredGlobalOrigin: Bool
    }

    static func parse(data: Data) throws -> Parsed {
        guard isV7(data) else {
            if data.count >= 4, data.prefix(4).elementsEqual([0xD0, 0xCF, 0x11, 0xE0]) {
                throw DgnReadError.unsupported("bản vẽ MicroStation V8, bộ đọc này chỉ đọc V7")
            }
            throw DgnReadError.notDgn
        }
        return try data.withUnsafeBytes { raw -> Parsed in
            guard let base = raw.bindMemory(to: UInt8.self).baseAddress else { throw DgnReadError.notDgn }
            let parser = try DgnV7Parser(bytes: DgnV7Bytes(base: base, count: raw.count))
            parser.run()
            let elements = parser.items.map(\.element)
            let drawing = DgnDrawing(version: 7, elements: elements, bounds: parser.bounds, colorTable: parser.colorTable,
                                     hiddenLevels: parser.hiddenLevels)
            return Parsed(drawing: drawing, items: parser.items, is3D: parser.is3D,
                          metersPerMasterUnit: parser.metersPerMasterUnit, truncated: parser.truncated,
                          skippedSharedCells: parser.skippedSharedCells,
                          ignoredGlobalOrigin: parser.ignoredGlobalOrigin)
        }
    }
}

// MARK: - Bộ đọc

final class DgnV7Parser {
    let bytes: DgnV7Bytes
    let is3D: Bool
    /// UOR của file → mét.
    let transform: DgnV7Affine
    let metersPerMasterUnit: Double
    /// Level tắt trong mọi view đang mở của TCB.
    let hiddenLevels: Set<Int>
    /// Mép mặt phẳng thiết kế (UOR ±2³¹) đổi ra mét: điểm nằm đúng mép là giá trị chặn, không tính vào khung.
    private let planeLow: MapPoint, planeHigh: MapPoint

    private(set) var items: [DgnV7Reader.Item] = []
    private(set) var bounds = MapRect.empty
    private(set) var colorTable: [UInt32]?
    private(set) var truncated = false
    private(set) var skippedSharedCells = 0
    private(set) var ignoredGlobalOrigin = false
    /// Định nghĩa shared cell (loại 34) theo tên: khoảng byte chứa các thành phần.
    private var definitions: [String: Range<Int>] = [:]
    /// Điểm cuối của các phần tử ở cấp ngoài cùng (hết file hoặc FF FF).
    private var end = 0

    init(bytes: DgnV7Bytes) throws {
        self.bytes = bytes
        // TCB: phần tử đầu, loại 9, dài 1536 byte. Cần tới byte 1264 (gốc toạ độ z).
        let length = bytes.u16(2) * 2 + 4
        guard length >= 1264, length <= bytes.count else { throw DgnReadError.corrupted("phần đầu (TCB) bị cắt cụt") }
        is3D = bytes.u8(1214) & 0x40 != 0
        let subunitsPerMaster = Double(bytes.int32(1112))
        let uorPerSubunit = Double(bytes.int32(1116))
        var scale = 1.0, originX = bytes.double(1240), originY = bytes.double(1248)
        if subunitsPerMaster != 0, uorPerSubunit != 0 {
            scale = 1 / (uorPerSubunit * subunitsPerMaster)
            originX *= scale
            originY *= scale
        }
        let unitName = String(decoding: [bytes.u8(1120), bytes.u8(1121)].filter { $0 != 0 }, as: UTF8.self)
        metersPerMasterUnit = Self.meters(perMasterUnit: unitName)
        let factor = metersPerMasterUnit
        guard scale.isFinite, originX.isFinite, originY.isFinite else {
            throw DgnReadError.corrupted("đơn vị hoặc gốc toạ độ trong TCB không hợp lệ")
        }
        transform = DgnV7Affine(a: scale * factor, b: 0, c: 0, d: scale * factor,
                                tx: -originX * factor, ty: -originY * factor)
        planeLow = transform.apply(Double(Int32.min), Double(Int32.min))
        planeHigh = transform.apply(Double(Int32.max), Double(Int32.max))
        hiddenLevels = Self.hiddenLevels(bytes)
    }

    /// Level tắt hiển thị theo 8 view của TCB, mỗi view 118 byte từ byte 46: cờ 16 bit (bit 0x80 là view đang mở) rồi
    /// mặt nạ level 8 byte, bit k (byte k/8, bit k%8) là level k+1, 1 là bật, như dgnlib. Level bị ẩn khi tắt trong mọi
    /// view đang mở; không view nào mở thì theo view 1. Mặt nạ tắt hết cả 63 level coi như không có thông tin view.
    static func hiddenLevels(_ bytes: DgnV7Bytes) -> Set<Int> {
        let views = (0..<8).map { 46 + $0 * 118 }
        let open = views.filter { bytes.u8($0) & 0x80 != 0 }
        var hidden: Set<Int>?
        for view in open.isEmpty ? [views[0]] : open {
            var off = Set<Int>()
            for level in 1...63 where bytes.u8(view + 2 + (level - 1) / 8) & (1 << ((level - 1) % 8)) == 0 {
                off.insert(level)
            }
            hidden = hidden.map { $0.intersection(off) } ?? off
        }
        guard let hidden, hidden.count < 63 else { return [] }
        return hidden
    }

    /// Số mét của đơn vị chính theo tên hai ký tự trong TCB; tên lạ coi là mét như bản đồ địa chính.
    static func meters(perMasterUnit name: String) -> Double {
        switch name.trimmingCharacters(in: .whitespaces).lowercased() {
        case "cm": return 0.01
        case "mm": return 0.001
        case "dm": return 0.1
        case "km": return 1000
        case "um", "mu": return 0.000_001
        case "ft", "'": return 0.3048
        case "in", "\"": return 0.0254
        case "yd": return 0.9144
        case "mi": return 1609.344
        default: return 1
        }
    }

    func run() {
        end = scanTopLevel()
        walk(0..<end, transform: transform, cell: nil, shared: nil, depth: 0)
        dropMisplacedGlobalOrigin()
    }

    /// Một số tờ trích lục lưu toạ độ UOR tuyệt đối nhưng TCB lại mang gốc toàn cục của file mẫu (−500 000 m,
    /// −1 000 000 m), nên MicroStation và GDAL đều vẽ chúng lệch đúng chừng ấy, ra ngoài Việt Nam, không ghép được với
    /// các tờ khác. Khi điểm giữa (trung vị) của bản vẽ nằm ngoài vùng VN-2000 của Việt Nam mà bỏ gốc toàn cục thì nằm
    /// trong, bỏ gốc ấy: dời mọi phần tử đúng bằng phần gốc đã cộng.
    private func dropMisplacedGlobalOrigin() {
        let shift = MapPoint(transform.tx, transform.ty)
        guard shift.x != 0 || shift.y != 0, !items.isEmpty else { return }
        var xs: [Double] = [], ys: [Double] = []
        for index in stride(from: 0, to: items.count, by: max(1, items.count / 4096)) {
            let anchor: MapPoint
            switch items[index].element.geometry {
            case .polyline(let points), .polygon(let points):
                guard let first = points.first else { continue }
                anchor = first
            case .point(let point): anchor = point
            case .text(let text): anchor = text.origin
            }
            xs.append(anchor.x)
            ys.append(anchor.y)
        }
        guard !xs.isEmpty else { return }
        xs.sort()
        ys.sort()
        let center = MapPoint(xs[xs.count / 2], ys[ys.count / 2])
        guard !Self.isVN2000(center), Self.isVN2000(center - shift) else { return }
        ignoredGlobalOrigin = true
        for index in items.indices {
            items[index].element.geometry = Self.translate(items[index].element.geometry, by: MapPoint(-shift.x, -shift.y))
        }
        if !bounds.isEmpty {
            bounds = MapRect(minX: bounds.minX - shift.x, minY: bounds.minY - shift.y, maxX: bounds.maxX - shift.x,
                             maxY: bounds.maxY - shift.y)
        }
    }

    /// Toạ độ VN-2000 (múi chiếu 3° hay 6°, dời 500 km về phía Đông) trên đất liền và biển gần bờ Việt Nam.
    static func isVN2000(_ point: MapPoint) -> Bool {
        (100_000...900_000).contains(point.x) && (900_000...2_700_000).contains(point.y)
    }

    static func translate(_ geometry: DgnGeometry, by offset: MapPoint) -> DgnGeometry {
        switch geometry {
        case .polyline(let points): return .polyline(points.map { $0 + offset })
        case .polygon(let points): return .polygon(points.map { $0 + offset })
        case .point(let point): return .point(point + offset)
        case .text(var text):
            text.origin = text.origin + offset
            return .text(text)
        }
    }

    /// Lượt nhanh qua các phần tử cấp ngoài: tìm điểm hết file và ghi lại định nghĩa shared cell, vì phần tử đặt cell
    /// (35) cần định nghĩa của nó.
    private func scanTopLevel() -> Int {
        var offset = 0
        while offset + 4 <= bytes.count {
            if bytes.u8(offset) == 0xFF && bytes.u8(offset + 1) == 0xFF { return offset }
            let length = bytes.u16(offset + 2) * 2 + 4
            guard offset + length <= bytes.count else {
                truncated = true
                return offset
            }
            let type = Int(bytes.u8(offset + 1) & 0x7F), deleted = bytes.u8(offset + 1) & 0x80 != 0
            if type == 34, !deleted, length >= 38, let name = sharedCellName(offset, length) {
                let stop = min(offset + 38 + bytes.u16(offset + 36) * 2, bytes.count)
                if definitions[name] == nil, stop > offset + length { definitions[name] = (offset + length)..<stop }
            }
            offset += length
        }
        return offset
    }

    // MARK: Duyệt phần tử

    private struct Symbology {
        var level = 0, color = 0, weight = 0, style = 0, group = 0
    }

    /// Phần tử phức đang mở và các thành phần đã gom.
    private struct Container {
        enum Kind { case skip, cell, textNode, complex, spline }
        var kind: Kind
        /// Byte ngay sau thành phần cuối.
        var end: Int
        var name = ""
        var type = 0
        var symbology = Symbology()
        var source = 0
        var parts: [[MapPoint]] = []
        var order = 0
        var closed = false
        var poles: [MapPoint] = []
        var knots: [Double] = []
    }

    /// Đọc các phần tử trong `range`. `cell` là tên cell bao ngoài (khi mở shared cell), `shared` là số thứ tự của phần
    /// tử đặt shared cell (mọi phần tử đọc ra mang số này).
    private func walk(_ range: Range<Int>, transform: DgnV7Affine, cell: String?, shared: Int?, depth: Int) {
        var stack: [Container] = []
        var ordinal = 0

        func currentCell() -> String? {
            for container in stack.reversed() where container.kind == .cell { return container.name }
            return cell
        }

        /// Đưa một hình đã đọc vào đúng chỗ: gom vào complex chain/shape đang mở, hoặc ghi thành phần tử.
        func deliver(_ geometry: DgnGeometry, type: Int, symbology: Symbology, source: Int, origin: DgnV7Reader.Item.Origin) {
            if let top = stack.last, top.kind == .complex, let points = Self.linePoints(geometry) {
                stack[stack.count - 1].parts.append(points)
                return
            }
            var type = type, origin = origin
            if case .text = geometry, let top = stack.last, top.kind == .textNode {
                type = 7
                origin = .textNode
            }
            if shared != nil { origin = .sharedCell }
            let element = DgnElement(type: type, level: symbology.level, color: symbology.color,
                                     weight: symbology.weight, style: symbology.style, geometry: geometry,
                                     cell: currentCell(), group: symbology.group)
            include(geometry)
            items.append(DgnV7Reader.Item(element: element, source: shared ?? source, origin: origin))
        }

        func finish(_ container: Container) {
            switch container.kind {
            case .complex:
                let joined = DgnV7Stroke.join(container.parts)
                guard let geometry = Self.shape(joined, closed: container.type == 14) else { return }
                deliver(geometry, type: container.type, symbology: container.symbology, source: container.source,
                        origin: .complex)
            case .spline:
                let points = DgnV7Stroke.bspline(poles: container.poles, order: container.order,
                                                 closed: container.closed, interior: container.knots)
                guard let geometry = Self.shape(points, closed: container.closed) else { return }
                deliver(geometry, type: 27, symbology: container.symbology, source: container.source, origin: .spline)
            case .skip, .cell, .textNode:
                break
            }
        }

        var offset = range.lowerBound
        while offset + 4 <= range.upperBound {
            let byte0 = bytes.u8(offset), byte1 = bytes.u8(offset + 1)
            if byte0 == 0xFF && byte1 == 0xFF { break }
            let length = bytes.u16(offset + 2) * 2 + 4
            guard offset + length <= range.upperBound else { break }
            defer {
                offset += length
                ordinal += 1
            }
            // Thành phần có bit 0x80 và nằm trong độ dài của phần tử phức; phần tử thiếu bit đóng mọi phần tử phức.
            let isComponent = byte0 & 0x80 != 0
            while let top = stack.last, offset >= top.end || !isComponent {
                stack.removeLast()
                finish(top)
            }
            let type = Int(byte1 & 0x7F)
            let source = shared ?? ordinal
            if byte1 & 0x80 != 0 {
                // Phần tử đã xoá; phần tử phức đã xoá kéo theo mọi thành phần của nó.
                if let stop = complexEnd(offset, length, type: type) { stack.append(Container(kind: .skip, end: stop)) }
                continue
            }
            if let top = stack.last, top.kind == .skip { continue }

            switch type {
            case 5:
                if byte0 & 0x3F == 1, colorTable == nil, length >= 806 { colorTable = readColorTable(offset) }
                continue
            case 2:
                guard let stop = complexEnd(offset, length, type: type) else { continue }
                let name = length >= 42 ? Self.rad50(bytes.u16(offset + 38)) + Self.rad50(bytes.u16(offset + 40)) : ""
                var container = Container(kind: .cell, end: stop)
                container.name = String(name.reversed().drop(while: { $0 == " " }).reversed())
                stack.append(container)
                continue
            case 7:
                guard let stop = complexEnd(offset, length, type: type) else { continue }
                stack.append(Container(kind: .textNode, end: stop))
                continue
            case 12, 14:
                guard length >= 38, let stop = complexEnd(offset, length, type: type) else { continue }
                var container = Container(kind: .complex, end: stop)
                container.type = type
                container.symbology = symbology(offset, byte0)
                container.source = source
                stack.append(container)
                continue
            case 34:
                // Định nghĩa shared cell: chỉ đọc khi có phần tử đặt nó.
                if let stop = complexEnd(offset, length, type: type) { stack.append(Container(kind: .skip, end: stop)) }
                continue
            case 27:
                guard length >= 46, let stop = complexEnd(offset, length, type: type) else { continue }
                var container = Container(kind: .spline, end: stop)
                container.symbology = symbology(offset, byte0)
                container.source = source
                container.order = Int(bytes.u8(offset + 40) & 0x0F) + 2
                container.closed = bytes.u8(offset + 40) & 0x80 != 0
                stack.append(container)
                continue
            case 21, 26:
                // Cực và nút của B-spline: chỉ có nghĩa trong phần tử 27 đang mở.
                guard let top = stack.last, top.kind == .spline else { continue }
                if type == 21 {
                    let poles = points(offset, length, transform: transform)
                    stack[stack.count - 1].poles += poles
                } else {
                    var knots: [Double] = []
                    var at = offset + 36
                    while at + 4 <= offset + length {
                        knots.append(Double(bytes.int32(at)) / 2_147_483_647)
                        at += 4
                    }
                    stack[stack.count - 1].knots += knots
                }
                continue
            case 35:
                expandSharedCell(offset, length, transform: transform, cell: currentCell(), source: source,
                                 depth: depth)
                continue
            default:
                break
            }

            guard length >= 36, let geometry = primitive(offset, length, type: type, transform: transform) else { continue }
            deliver(geometry, type: type, symbology: symbology(offset, byte0), source: source, origin: .element)
        }
        while let top = stack.popLast() { finish(top) }
    }

    /// Byte ngay sau thành phần cuối của phần tử phức, nil nếu loại này không phải phần tử phức hay độ dài hỏng.
    private func complexEnd(_ offset: Int, _ length: Int, type: Int) -> Int? {
        switch type {
        case 2, 7, 12, 14, 34:
            guard length >= 38 else { return nil }
            return min(offset + 38 + bytes.u16(offset + 36) * 2, bytes.count)
        case 27:
            guard length >= 40 else { return nil }
            let words = Int(bytes.int32(offset + 36))
            guard words >= 0 else { return nil }
            return min(offset + 40 + words * 2, bytes.count)
        default:
            return nil
        }
    }

    private func symbology(_ offset: Int, _ byte0: UInt8) -> Symbology {
        let pen = bytes.u8(offset + 34)
        return Symbology(level: Int(byte0 & 0x3F), color: Int(bytes.u8(offset + 35)), weight: Int(pen >> 3),
                         style: Int(pen & 0x07), group: bytes.u16(offset + 28))
    }

    // MARK: Phần tử đơn

    private func primitive(_ offset: Int, _ length: Int, type: Int, transform: DgnV7Affine) -> DgnGeometry? {
        switch type {
        case 3:
            guard length >= (is3D ? 60 : 52) else { return nil }
            return Self.shape(vertices(offset, length, at: offset + 36, count: 2, transform: transform), closed: false)
        case 4:
            return Self.shape(points(offset, length, transform: transform), closed: false)
        case 6:
            return Self.shape(points(offset, length, transform: transform), closed: true)
        case 11:
            return Self.shape(DgnV7Stroke.curve(points(offset, length, transform: transform)), closed: false)
        case 15, 16:
            return arc(offset, length, ellipse: type == 15, transform: transform)
        case 17:
            return text(offset, length, transform: transform).map(DgnGeometry.text)
        default:
            return nil
        }
    }

    /// Đỉnh của line string, shape, curve, cực B-spline: số đỉnh ở byte 36, đỉnh từ byte 38; số đỉnh vượt độ dài phần
    /// tử thì cắt theo độ dài như dgnlib.
    private func points(_ offset: Int, _ length: Int, transform: DgnV7Affine) -> [MapPoint] {
        guard length >= 38 else { return [] }
        let count = min(bytes.u16(offset + 36), (length - 38) / (is3D ? 12 : 8))
        return vertices(offset, length, at: offset + 38, count: count, transform: transform)
    }

    /// `count` đỉnh số nguyên liền nhau từ byte `start`, cộng phần lẻ dưới một UOR nếu phần tử có liên kết độ chính xác.
    private func vertices(_ offset: Int, _ length: Int, at start: Int, count: Int, transform: DgnV7Affine) -> [MapPoint] {
        let step = is3D ? 12 : 8
        let fractions = precisionFractions(offset, length, values: count * (is3D ? 3 : 2))
        var result: [MapPoint] = []
        result.reserveCapacity(count)
        var at = start
        for index in 0..<count {
            var x = Double(bytes.int32(at)), y = Double(bytes.int32(at + 4))
            if let fractions {
                let stride = is3D ? 6 : 4
                x += Double(Int16(truncatingIfNeeded: bytes.u16(fractions + index * stride))) / 32767
                y += Double(Int16(truncatingIfNeeded: bytes.u16(fractions + index * stride + 2))) / 32767
            }
            result.append(transform.apply(x, y))
            at += step
        }
        return result
    }

    /// Liên kết người dùng mã 0x51A9 (20905) mà phần mềm đo đạc ghi kèm line, line string, shape: số giá trị, một từ
    /// kiểm tra, rồi phần lẻ của từng toạ độ đỉnh, số 16 bit có dấu theo 1/32767 UOR. Bản đồ lưu UOR theo cm vẫn giữ
    /// được toạ độ đo tới mm nhờ phần lẻ này; GDAL cũng cộng nó. Trả byte của giá trị đầu khi số giá trị khớp số đỉnh.
    private func precisionFractions(_ offset: Int, _ length: Int, values: Int) -> Int? {
        guard values > 0, length >= 36, bytes.u16(offset + 32) & 0x0800 != 0 else { return nil }
        let stop = offset + length
        var at = offset + 32 + bytes.u16(offset + 30) * 2
        // Liên kết người dùng có cờ 0x10 ở byte cao của từ đầu và dài (byte thấp + 1) từ; liên kết khác (DMRS, kể cả
        // liên kết rỗng toàn số 0 đứng trước) dài 4 từ.
        while at + 4 <= stop {
            let low = bytes.u8(at), high = bytes.u8(at + 1)
            let user = high & 0x10 != 0
            if user, at + 8 <= stop, bytes.u16(at + 2) == 0x51A9, bytes.u16(at + 4) == values,
               at + 8 + values * 2 <= stop {
                return at + 8
            }
            at += user ? Int(low) * 2 + 2 : 8
        }
        return nil
    }

    /// Elip (15) và cung (16). Bán trục và tâm là số thực VAX theo UOR, góc là số nguyên theo 1/360000 độ; chiều quét
    /// của cung lưu dấu-độ lớn (bit cao của byte 41 là dấu). Bản 3D thay góc xoay bằng quaternion.
    private func arc(_ offset: Int, _ length: Int, ellipse: Bool, transform: DgnV7Affine) -> DgnGeometry? {
        let base = ellipse ? 36 : 44
        guard length >= base + (is3D ? 56 : 36) else { return nil }
        let primary = bytes.double(offset + base), secondary = bytes.double(offset + base + 8)
        var start = 0.0, sweep = 2 * Double.pi
        if !ellipse {
            start = Double(bytes.int32(offset + 36)) / 360_000 * .pi / 180
            let high = bytes.u8(offset + 41)
            let magnitude = Int32(bitPattern: UInt32(bytes.u8(offset + 42)) | UInt32(bytes.u8(offset + 43)) << 8
                | UInt32(bytes.u8(offset + 40)) << 16 | UInt32(high & 0x7F) << 24)
            let degrees = Double(high & 0x80 != 0 ? -magnitude : magnitude) / 360_000
            if degrees != 0 { sweep = degrees * .pi / 180 }
        }
        let axisX: (Double, Double), axisY: (Double, Double), center: (Double, Double)
        if is3D {
            let rows = quaternionRows(offset + base + 16)
            axisX = rows.0
            axisY = rows.1
            center = (bytes.double(offset + base + 32), bytes.double(offset + base + 40))
        } else {
            let rotation = Double(bytes.int32(offset + base + 16)) / 360_000 * .pi / 180
            axisX = (cos(rotation), sin(rotation))
            axisY = (-sin(rotation), cos(rotation))
            center = (bytes.double(offset + base + 20), bytes.double(offset + base + 28))
        }
        if primary == 0 && secondary == 0 {
            guard center.0.isFinite, center.1.isFinite else { return nil }
            return .point(transform.apply(center.0, center.1))
        }
        let closed = ellipse || abs(sweep) >= 2 * .pi - 1e-12
        let points = DgnV7Stroke.ellipse(center: center, u: (primary * axisX.0, primary * axisX.1),
                                         v: (secondary * axisY.0, secondary * axisY.1), start: start, sweep: sweep,
                                         transform: transform, closed: closed)
        guard !points.isEmpty else { return nil }
        return ellipse ? .polygon(points) : (closed ? .polygon(points) : .polyline(points))
    }

    /// Hai hàng đầu (phần x, y) của ma trận xoay từ quaternion 4 số nguyên (w, x, y, z theo 1/2³¹), theo dgnlib.
    private func quaternionRows(_ offset: Int) -> ((Double, Double), (Double, Double)) {
        let scale = Double(1 << 31)
        let w = Double(bytes.int32(offset)) / scale, x = Double(bytes.int32(offset + 4)) / scale
        let y = Double(bytes.int32(offset + 8)) / scale, z = Double(bytes.int32(offset + 12)) / scale
        let row0 = (x * x - y * y - z * z + w * w, 2 * (z * w + x * y))
        let row1 = (2 * (x * y - z * w), -x * x + y * y - z * z + w * w)
        return (row0, row1)
    }

    /// Chữ (17): phông (36), justification (37), bội số chiều rộng (38) và chiều cao (42) theo UOR·1000/6, góc, gốc,
    /// số byte và các byte chữ.
    private func text(_ offset: Int, _ length: Int, transform: DgnV7Affine) -> DgnText? {
        let originAt = is3D ? 62 : 50, countAt = is3D ? 74 : 58
        guard length >= countAt + 2 else { return nil }
        let rotation: Double
        if is3D {
            let rows = quaternionRows(offset + 46)
            rotation = atan2(rows.0.1, rows.0.0)
        } else {
            rotation = Double(bytes.int32(offset + 46)) / 360_000 * .pi / 180
        }
        let origin = transform.apply(Double(bytes.int32(offset + originAt)), Double(bytes.int32(offset + originAt + 4)))
        let size = transform.scale * 6 / 1000
        let count = min(Int(bytes.u8(offset + countAt)), length - countAt - 2)
        let textStart = offset + countAt + 2
        let characters = Array(UnsafeBufferPointer(start: bytes.base + textStart, count: max(0, count)))
        var angle = rotation + transform.rotation
        if angle > .pi { angle -= 2 * .pi } else if angle <= -.pi { angle += 2 * .pi }
        return DgnText(origin: origin, height: Double(bytes.int32(offset + 42)) * size,
                       width: Double(bytes.int32(offset + 38)) * size, rotation: angle,
                       justification: Int(bytes.u8(offset + 37)), font: Int(bytes.u8(offset + 36)),
                       bytes: characters, unicode: nil)
    }

    /// Bảng màu (loại 5, level 1): 256 bộ RGB từ byte 38, bộ đầu là màu nền (chỉ số 255) rồi tới màu 0...254.
    private func readColorTable(_ offset: Int) -> [UInt32] {
        func rgb(_ at: Int) -> UInt32 {
            UInt32(bytes.u8(at)) << 16 | UInt32(bytes.u8(at + 1)) << 8 | UInt32(bytes.u8(at + 2))
        }
        var table = (0..<255).map { rgb(offset + 41 + $0 * 3) }
        table.append(rgb(offset + 38))
        return table
    }

    // MARK: Shared cell

    /// Tên shared cell (loại 34, 35): chuỗi ASCII từ byte 164, hết ở byte 0 hay ở phần thuộc tính.
    private func sharedCellName(_ offset: Int, _ length: Int) -> String? {
        let attributes = bytes.u16(offset + 30) * 2 + 32
        let stop = min(length, attributes >= 164 ? attributes : length, 164 + 64)
        guard stop > 164 else { return nil }
        var characters: [UInt8] = []
        for index in 164..<stop {
            let byte = bytes.u8(offset + index)
            if byte == 0 { break }
            characters.append(byte)
        }
        return characters.isEmpty ? nil : String(decoding: characters, as: UTF8.self)
    }

    /// Phần tử đặt shared cell (35, bản 2D): ma trận 2×2 số thực VAX ở byte 76, 84, 92, 100 và gốc đặt là số nguyên
    /// little-endian ở byte 148, 152; thành phần của định nghĩa lưu toạ độ quanh gốc của cell.
    private func expandSharedCell(_ offset: Int, _ length: Int, transform: DgnV7Affine, cell: String?, source: Int,
                                  depth: Int) {
        guard !is3D, depth < 8, length >= 165, let name = sharedCellName(offset, length),
              let range = definitions[name] else {
            skippedSharedCells += 1
            return
        }
        let placement = DgnV7Affine(a: bytes.double(offset + 76), b: bytes.double(offset + 84),
                                    c: bytes.double(offset + 92), d: bytes.double(offset + 100),
                                    tx: Double(bytes.int32LE(offset + 148)), ty: Double(bytes.int32LE(offset + 152)))
        guard [placement.a, placement.b, placement.c, placement.d].allSatisfy(\.isFinite) else {
            skippedSharedCells += 1
            return
        }
        walk(range, transform: transform.after(placement), cell: name, shared: source, depth: depth + 1)
    }

    // MARK: Tiện ích

    /// Đổi dãy điểm thành hình: đường hở (bỏ trùng toàn bộ thì thành điểm), vùng kín (bỏ điểm cuối lặp điểm đầu).
    static func shape(_ points: [MapPoint], closed: Bool) -> DgnGeometry? {
        guard let first = points.first else { return nil }
        if points.allSatisfy({ $0 == first }) { return .point(first) }
        if closed {
            var ring = points
            if ring.count > 1, ring[ring.count - 1].distance(to: first) <= 1e-6 { ring.removeLast() }
            return ring.count >= 3 ? .polygon(ring) : .polyline(ring)
        }
        return .polyline(points)
    }

    /// Điểm của một hình để nối vào complex chain/shape; vùng kín thêm lại điểm đầu ở cuối.
    static func linePoints(_ geometry: DgnGeometry) -> [MapPoint]? {
        switch geometry {
        case .polyline(let points): return points
        case .polygon(let points): return points + points.prefix(1)
        case .point(let point): return [point]
        case .text: return nil
        }
    }

    private func include(_ geometry: DgnGeometry) {
        switch geometry {
        case .polyline(let points), .polygon(let points):
            for point in points { include(point) }
        case .point(let point):
            include(point)
        case .text(let text):
            // Gốc và góc đối diện ước lượng của dòng chữ (rộng mỗi ký tự × số ký tự, cao một dòng).
            include(text.origin)
            let along = text.width * Double(text.bytes.count)
            let cosR = cos(text.rotation), sinR = sin(text.rotation)
            include(MapPoint(text.origin.x + along * cosR - text.height * sinR,
                             text.origin.y + along * sinR + text.height * cosR))
        }
    }

    private func include(_ point: MapPoint) {
        let margin = abs(transform.a) / 2
        guard point.x.isFinite, point.y.isFinite, point.x > planeLow.x + margin, point.y > planeLow.y + margin,
              point.x < planeHigh.x - margin, point.y < planeHigh.y - margin else { return }
        bounds.include(point)
    }

    /// Ba ký tự RAD-50 trong một số 16 bit (tên cell).
    static func rad50(_ value: Int) -> String {
        let alphabet = Array(" ABCDEFGHIJKLMNOPQRSTUVWXYZ$. 0123456789")
        return String([alphabet[(value / 1600) % 40], alphabet[(value / 40) % 40], alphabet[value % 40]])
    }
}
