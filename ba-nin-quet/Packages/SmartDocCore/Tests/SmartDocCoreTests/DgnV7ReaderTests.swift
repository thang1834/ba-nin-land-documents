import Foundation
import Testing
@testable import SmartDocCore

// Bộ đọc DGN V7 kiểm trên một file nhỏ dựng từng byte trong code (không dùng bản đồ thật), cộng một phép đo trên thư
// mục bản đồ thật khi có `SMARTDOC_MAP_ROOT`.

/// Ghi byte theo định dạng V7: số nguyên 32 bit kiểu VAX, số thực VAX D-float, phần tử và phần đầu phần tử đồ hoạ.
private enum V7 {
    static func u16(_ value: Int) -> [UInt8] { [UInt8(value & 0xFF), UInt8((value >> 8) & 0xFF)] }

    static func int32(_ value: Int) -> [UInt8] {
        let raw = UInt32(bitPattern: Int32(value))
        return [UInt8((raw >> 16) & 0xFF), UInt8(raw >> 24), UInt8(raw & 0xFF), UInt8((raw >> 8) & 0xFF)]
    }

    static func int32LE(_ value: Int) -> [UInt8] {
        let raw = UInt32(bitPattern: Int32(value))
        return [UInt8(raw & 0xFF), UInt8((raw >> 8) & 0xFF), UInt8((raw >> 16) & 0xFF), UInt8(raw >> 24)]
    }

    static func double(_ value: Double) -> [UInt8] {
        guard value != 0 else { return Array(repeating: 0, count: 8) }
        let bits = value.bitPattern
        let raw = bits & (1 << 63) | (((bits >> 52) & 0x7FF) + 129 - 1023) << 55 | (bits & ((1 << 52) - 1)) << 3
        return [48, 32, 16, 0].flatMap { u16(Int((raw >> UInt64($0)) & 0xFFFF)) }
    }

    /// Góc theo 1/360000 độ.
    static func angle(_ degrees: Double) -> [UInt8] { int32(Int((degrees * 360_000).rounded())) }

    static func rad50(_ name: String) -> [UInt8] {
        let alphabet = Array(" ABCDEFGHIJKLMNOPQRSTUVWXYZ$. 0123456789")
        let padded = Array(name.uppercased().padding(toLength: 6, withPad: " ", startingAt: 0))
        func word(_ chars: ArraySlice<Character>) -> [UInt8] {
            u16(chars.reduce(0) { $0 * 40 + (alphabet.firstIndex(of: $1) ?? 0) })
        }
        return word(padded[0..<3]) + word(padded[3..<6])
    }

    static func element(type: Int, level: Int = 0, complex: Bool = false, deleted: Bool = false,
                        body: [UInt8]) -> [UInt8] {
        precondition(body.count % 2 == 0)
        return [UInt8(level) | (complex ? 0x80 : 0), UInt8(type) | (deleted ? 0x80 : 0)] + u16(body.count / 2) + body
    }

    static func graphic(type: Int, level: Int = 1, color: Int = 0, weight: Int = 0, style: Int = 0, group: Int = 0,
                        complex: Bool = false, deleted: Bool = false, payload: [UInt8],
                        linkage: [UInt8] = []) -> [UInt8] {
        var payload = payload
        if payload.count % 2 == 1 { payload.append(0) }
        var body = [UInt8](repeating: 0, count: 24)
        body += u16(group)
        body += u16(linkage.isEmpty ? 0 : (4 + payload.count) / 2)
        body += u16(linkage.isEmpty ? 0 : 0x0800)
        body += [UInt8(style | weight << 3), UInt8(color)]
        return element(type: type, level: level, complex: complex, deleted: deleted, body: body + payload + linkage)
    }

    /// Phần tử phức có độ dài toàn bộ (số từ sau byte 38) ở byte 36, các thành phần theo sau.
    static func complex(type: Int, level: Int = 1, color: Int = 0, complex isComponent: Bool = false,
                        deleted: Bool = false, rest: [UInt8], children: [[UInt8]]) -> [UInt8] {
        let childBytes = children.reduce(0) { $0 + $1.count }
        let headerLength = 38 + rest.count + rest.count % 2
        let total = (headerLength - 38 + childBytes) / 2
        return graphic(type: type, level: level, color: color, complex: isComponent, deleted: deleted,
                       payload: u16(total) + rest) + children.joined()
    }

    /// TCB; `views` là các view từ view 1: đang mở hay không và các level tắt (level khác bật).
    static func tcb(threeD: Bool = false, subunitsPerMaster: Int, uorPerSubunit: Int, master: String = "m",
                    sub: String = "mm", origin: (Double, Double) = (0, 0),
                    views: [(open: Bool, off: [Int])] = []) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: 1536)
        bytes[0] = threeD ? 0xC8 : 0x08
        bytes[1] = 0x09
        bytes[2] = 0xFE
        bytes[3] = 0x02
        func put(_ value: [UInt8], _ offset: Int) { bytes.replaceSubrange(offset..<(offset + value.count), with: value) }
        put(int32(subunitsPerMaster), 1112)
        put(int32(uorPerSubunit), 1116)
        put(Array(master.utf8.prefix(2)), 1120)
        put(Array(sub.utf8.prefix(2)), 1122)
        if threeD { bytes[1214] = 0x40 }
        put(double(origin.0), 1240)
        put(double(origin.1), 1248)
        for (index, view) in views.enumerated() {
            let start = 46 + index * 118
            put(u16(view.open ? 0xB0DC : 0xB27C), start)
            var mask = UInt64.max
            for level in view.off { mask &= ~(1 << UInt64(level - 1)) }
            put((0..<8).map { UInt8((mask >> UInt64($0 * 8)) & 0xFF) }, start + 2)
        }
        return bytes
    }

    static let end: [UInt8] = [0xFF, 0xFF]
}

/// File mẫu 2D: 1000 UOR một mét, gốc toàn cục đặt để toạ độ ra kiểu VN-2000 (x quanh 500 000, y quanh 2 345 000).
private enum Sample {
    static let originX = 500_000.0, originY = 2_000_000.0

    /// Toạ độ mét → UOR của file mẫu.
    static func uor(_ x: Double, _ y: Double) -> [UInt8] {
        V7.int32(Int(((x - originX) * 1000).rounded())) + V7.int32(Int(((y - originY) * 1000).rounded()))
    }

    static func line(_ a: (Double, Double), _ b: (Double, Double), level: Int = 1, color: Int = 0, weight: Int = 0,
                     style: Int = 0, group: Int = 0, complex: Bool = false, deleted: Bool = false) -> [UInt8] {
        V7.graphic(type: 3, level: level, color: color, weight: weight, style: style, group: group, complex: complex,
                   deleted: deleted, payload: uor(a.0, a.1) + uor(b.0, b.1))
    }

    static func multi(_ type: Int, _ points: [(Double, Double)], level: Int = 1, color: Int = 0, complex: Bool = false,
                      linkage: [UInt8] = []) -> [UInt8] {
        V7.graphic(type: type, level: level, color: color, complex: complex,
                   payload: V7.u16(points.count) + points.flatMap { uor($0.0, $0.1) }, linkage: linkage)
    }

    static func text(_ bytes: [UInt8], at origin: (Double, Double), height: Double, width: Double, degrees: Double,
                     font: Int = 3, justification: Int = 2, complex: Bool = false, level: Int = 1) -> [UInt8] {
        // Bội số chiều cao/rộng theo UOR·1000/6.
        let multiple = { (meters: Double) in V7.int32(Int((meters * 1000 * 1000 / 6).rounded())) }
        let payload = [UInt8(font), UInt8(justification)] + multiple(width) + multiple(height) + V7.angle(degrees)
            + uor(origin.0, origin.1) + [UInt8(bytes.count), 0] + bytes
        return V7.graphic(type: 17, level: level, color: 2, complex: complex, payload: payload)
    }

    static func arc(center: (Double, Double), radius: Double, start: Double, sweep: Double, complex: Bool = false,
                    color: Int = 0) -> [UInt8] {
        var sweepBytes = V7.angle(abs(sweep))
        if sweep < 0 { sweepBytes[1] |= 0x80 }  // dấu-độ lớn: bit cao của byte 41
        let payload = V7.angle(start) + sweepBytes + V7.double(radius * 1000) + V7.double(radius * 1000)
            + V7.angle(0) + V7.double((center.0 - originX) * 1000) + V7.double((center.1 - originY) * 1000)
        return V7.graphic(type: 16, color: color, complex: complex, payload: payload)
    }

    static func ellipse(center: (Double, Double), primary: Double, secondary: Double, degrees: Double,
                        complex: Bool = false, level: Int = 1) -> [UInt8] {
        let payload = V7.double(primary * 1000) + V7.double(secondary * 1000) + V7.angle(degrees)
            + V7.double((center.0 - originX) * 1000) + V7.double((center.1 - originY) * 1000)
        return V7.graphic(type: 15, level: level, complex: complex, payload: payload)
    }

    static func cell(_ name: String, level: Int = 1, deleted: Bool = false, children: [[UInt8]]) -> [UInt8] {
        // Tên, lớp, 4 từ level, khung thấp/cao, ma trận 2×2, gốc: 54 byte sau độ dài.
        let rest = V7.rad50(name) + V7.u16(0) + [UInt8](repeating: 0, count: 8 + 16 + 16) + uor(0, 0).map { _ in 0 }
        return V7.complex(type: 2, level: level, deleted: deleted, rest: rest, children: children)
    }

    /// Phần đầu 180 byte của shared cell (34 định nghĩa, 35 phần tử đặt): ma trận ở byte 76, gốc little-endian ở 148,
    /// tên ở 164.
    static func sharedHeader(matrix: [Double], origin: (Int, Int), name: String) -> [UInt8] {
        var payload = [UInt8](repeating: 0, count: 144)
        func put(_ value: [UInt8], _ offset: Int) {
            payload.replaceSubrange((offset - 36)..<(offset - 36 + value.count), with: value)
        }
        for (index, value) in matrix.enumerated() { put(V7.double(value), 76 + index * 8) }
        put(V7.int32LE(origin.0) + V7.int32LE(origin.1), 148)
        put(Array(name.utf8), 164)
        return payload
    }

    static func sharedDefinition(_ name: String, children: [[UInt8]]) -> [UInt8] {
        let childBytes = children.reduce(0) { $0 + $1.count }
        var payload = sharedHeader(matrix: [1, 0, 0, 1], origin: (0, 0), name: name)
        payload.replaceSubrange(0..<2, with: V7.u16((180 - 38 + childBytes) / 2))
        return V7.graphic(type: 34, level: 4, payload: payload) + children.joined()
    }

    static func sharedInstance(_ name: String, matrix: [Double], at origin: (Double, Double)) -> [UInt8] {
        let x = Int(((origin.0 - originX) * 1000).rounded()), y = Int(((origin.1 - originY) * 1000).rounded())
        return V7.graphic(type: 35, level: 6, payload: sharedHeader(matrix: matrix, origin: (x, y), name: name))
    }

    static func bspline(poles: [(Double, Double)]) -> [UInt8] {
        let pole = multi(21, poles, complex: true)
        let header = V7.int32((46 - 40 + pole.count) / 2) + [0x12, 0] + V7.u16(poles.count) + V7.u16(0)
        return V7.graphic(type: 27, level: 7, color: 5, payload: header) + pole
    }

    /// Liên kết độ chính xác 0x51A9: số giá trị, từ kiểm tra, phần lẻ từng toạ độ theo 1/32767 UOR. Đứng sau một liên
    /// kết DMRS rỗng như file thật.
    static func precisionLinkage(_ fractions: [Int]) -> [UInt8] {
        let words = [0x51A9, fractions.count, 0x1234] + fractions
        return [UInt8](repeating: 0, count: 8) + V7.u16(0x1000 | words.count) + words.flatMap { V7.u16($0 & 0xFFFF) }
    }

    static var file: Data {
        var colors = [UInt8](repeating: 0, count: 768)
        colors.replaceSubrange(0..<3, with: [1, 2, 3])  // màu nền, chỉ số 255
        colors.replaceSubrange(3..<6, with: [255, 0, 0])  // màu 0
        colors.replaceSubrange(6..<9, with: [0, 200, 0])  // màu 1
        let colorTable = V7.element(type: 5, level: 1, body: [UInt8](repeating: 0, count: 32) + V7.u16(0) + colors)

        let base = (500_500.0, 2_346_000.0)
        let chain = V7.complex(type: 12, level: 11, color: 6, rest: V7.u16(2), children: [
            line(base, (base.0 + 10, base.1), color: 99, complex: true),
            line((base.0 + 20, base.1), (base.0 + 10, base.1), color: 99, complex: true),  // lưu ngược chiều
        ])
        let shape = V7.complex(type: 14, level: 9, color: 4, rest: V7.u16(2), children: [
            multi(4, [(500_100, 2_345_700), (500_100, 2_345_690), (500_110, 2_345_690), (500_110, 2_345_700)],
                  color: 99, complex: true),
            arc(center: (500_105, 2_345_700), radius: 5, start: 0, sweep: 180, complex: true, color: 99),
        ])
        let textNode = V7.complex(type: 7, rest: [UInt8](repeating: 0, count: 32), children: [
            text([0x31], at: (500_050, 2_345_750), height: 1, width: 0.8, degrees: 0, complex: true),
            text([0x32, 0x33], at: (500_050, 2_345_748), height: 1, width: 0.8, degrees: 0, complex: true),
        ])
        let cell = cell("PHUONG", level: 10, children: [
            line((500_195, 2_345_800), (500_205, 2_345_800), level: 10, complex: true),
            ellipse(center: (500_200, 2_345_800), primary: 5, secondary: 5, degrees: 0, complex: true, level: 10),
            line((500_000, 2_345_000), (500_001, 2_345_001), complex: true, deleted: true),
        ])
        let deletedCell = Sample.cell("XOA", deleted: true, children: [
            line((500_000, 2_345_000), (500_009, 2_345_009), complex: true, deleted: true),
        ])
        let definition = sharedDefinition("KH1", children: [
            V7.graphic(type: 3, level: 4, color: 3, complex: true, payload: V7.int32(0) + V7.int32(0)
                + V7.int32(1000) + V7.int32(0)),
        ])

        var bytes = V7.tcb(subunitsPerMaster: 1000, uorPerSubunit: 1, master: "m", sub: "mm",
                           origin: (-originX * 1000, -originY * 1000))
        bytes += colorTable
        bytes += line((500_010, 2_345_678.9), (500_020.5, 2_345_680), level: 5, color: 1, weight: 2, style: 1, group: 7)
        bytes += line((500_011, 2_345_679), (500_012, 2_345_679), deleted: true)
        bytes += multi(4, [(500_030, 2_345_600), (500_031, 2_345_601), (500_032, 2_345_600)], level: 6,
                       linkage: precisionLinkage([16383, -16383, 0, 0, 32767, 0]))
        bytes += multi(6, [(500_000, 2_345_000), (500_010, 2_345_000), (500_010, 2_345_010), (500_000, 2_345_010),
                           (500_000, 2_345_000)], level: 8)
        bytes += line((500_040, 2_345_640), (500_040, 2_345_640))
        bytes += text([0x41, 0xB8, 0x43], at: (500_060, 2_345_660), height: 1.8, width: 1.2, degrees: 30)
        bytes += textNode + shape + chain + cell + deletedCell
        bytes += arc(center: (500_300, 2_345_900), radius: 10, start: 90, sweep: -90)
        bytes += definition
        bytes += sharedInstance("KH1", matrix: [0, -2, 2, 0], at: (500_400, 2_346_000))
        bytes += bspline(poles: [(500_600, 2_346_100), (500_610, 2_346_120), (500_620, 2_346_080), (500_630, 2_346_100)])
        bytes += V7.end
        bytes += [0x01, 0x02, 0x03, 0x04]  // rác sau dấu hết file
        return Data(bytes)
    }
}

@Suite struct DgnV7ReaderTests {
    private static func near(_ a: MapPoint, _ b: MapPoint, _ tolerance: Double = 1e-6) -> Bool {
        a.distance(to: b) <= tolerance
    }

    private static func points(_ geometry: DgnGeometry) -> [MapPoint] {
        switch geometry {
        case .polyline(let points), .polygon(let points): return points
        case .point(let point): return [point]
        case .text(let text): return [text.origin]
        }
    }

    private func drawing() throws -> DgnDrawing { try DgnV7Reader.read(data: Sample.file) }

    @Test func recognisesTheV7Header() {
        #expect(DgnV7Reader.isV7(Sample.file))
        #expect(DgnV7Reader.isV7(Data(V7.tcb(threeD: true, subunitsPerMaster: 1, uorPerSubunit: 1))))
        #expect(!DgnV7Reader.isV7(Data([0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1])))
        #expect(!DgnV7Reader.isV7(Data([0x08, 0x09])))
        #expect(!DgnV7Reader.isV7(Data("hello world".utf8)))
        // Data là lát cắt giữa một khối lớn hơn vẫn nhận ra.
        let padded = Data([0, 0]) + Sample.file
        #expect(DgnV7Reader.isV7(padded.dropFirst(2)))
    }

    @Test func rejectsOtherFiles() {
        #expect(throws: DgnReadError.notDgn) { try DgnV7Reader.read(data: Data("hello world".utf8)) }
        #expect(throws: DgnReadError.self) {
            try DgnV7Reader.read(data: Data([0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1] + [UInt8](repeating: 0, count: 600)))
        }
        // TCB bị cắt cụt.
        let short = Data(V7.tcb(subunitsPerMaster: 1000, uorPerSubunit: 1).prefix(900))
        #expect(throws: DgnReadError.self) { try DgnV7Reader.read(data: short) }
    }

    @Test func readsUnitsOriginAndColourTable() throws {
        let parsed = try DgnV7Reader.parse(data: Sample.file)
        #expect(parsed.drawing.version == 7)
        #expect(!parsed.is3D)
        #expect(parsed.metersPerMasterUnit == 1)
        #expect(!parsed.truncated)
        let colors = try #require(parsed.drawing.colorTable)
        #expect(colors.count == 256)
        #expect(colors[0] == 0xFF0000)
        #expect(colors[1] == 0x00C800)
        #expect(colors[255] == 0x010203)
        #expect(parsed.drawing.levelNames.isEmpty)
    }

    @Test func readsLinesWithSymbologyAndSkipsDeleted() throws {
        let elements = try drawing().elements
        let line = elements[0]
        #expect(line.type == 3)
        #expect(line.level == 5)
        #expect(line.color == 1)
        #expect(line.weight == 2)
        #expect(line.style == 1)
        #expect(line.group == 7)
        #expect(line.cell == nil)
        #expect(line.geometry == .polyline([MapPoint(500_010, 2_345_678.9), MapPoint(500_020.5, 2_345_680)]))
        // Đường bị xoá (500 011 → 500 012) không có mặt.
        #expect(!elements.contains { Self.points($0.geometry).contains { Self.near($0, MapPoint(500_011, 2_345_679)) } })
    }

    @Test func addsSubUnitFractionsFromThePrecisionLinkage() throws {
        let element = try drawing().elements[1]
        #expect(element.type == 4)
        #expect(element.level == 6)
        guard case .polyline(let points) = element.geometry else {
            Issue.record("line string phải là đường hở")
            return
        }
        #expect(points.count == 3)
        // Phần lẻ ±16383/32767 UOR, mỗi UOR là 1 mm.
        #expect(Self.near(points[0], MapPoint(500_030 + 16383.0 / 32767 / 1000, 2_345_600 - 16383.0 / 32767 / 1000), 1e-9))
        #expect(Self.near(points[1], MapPoint(500_031, 2_345_601), 1e-9))
        #expect(Self.near(points[2], MapPoint(500_032.001, 2_345_600), 1e-9))
    }

    @Test func readsShapesAndPoints() throws {
        let elements = try drawing().elements
        #expect(elements[2].type == 6)
        #expect(elements[2].level == 8)
        #expect(elements[2].geometry == .polygon([MapPoint(500_000, 2_345_000), MapPoint(500_010, 2_345_000),
                                                  MapPoint(500_010, 2_345_010), MapPoint(500_000, 2_345_010)]))
        #expect(elements[3].type == 3)
        #expect(elements[3].geometry == .point(MapPoint(500_040, 2_345_640)))
    }

    @Test func readsTextWithSizeRotationAndRawBytes() throws {
        let element = try drawing().elements[4]
        #expect(element.type == 17)
        guard case .text(let text) = element.geometry else {
            Issue.record("phần tử 17 phải là chữ")
            return
        }
        #expect(Self.near(text.origin, MapPoint(500_060, 2_345_660)))
        #expect(abs(text.height - 1.8) < 1e-5)
        #expect(abs(text.width - 1.2) < 1e-5)
        #expect(abs(text.rotation - .pi / 6) < 1e-9)
        #expect(text.font == 3)
        #expect(text.justification == 2)
        #expect(text.bytes == [0x41, 0xB8, 0x43])
        #expect(text.unicode == nil)
    }

    @Test func expandsTextNodesIntoTheirLines() throws {
        let elements = try drawing().elements
        let lines = elements[5...6].compactMap { element -> DgnText? in
            guard element.type == 7, case .text(let text) = element.geometry else { return nil }
            return text
        }
        #expect(lines.map(\.bytes) == [[0x31], [0x32, 0x33]])
        #expect(Self.near(lines[1].origin, MapPoint(500_050, 2_345_748)))
    }

    @Test func joinsComplexShapeComponentsIntoOnePolygon() throws {
        let element = try drawing().elements[7]
        #expect(element.type == 14)
        // Symbology của phần đầu, không phải của thành phần.
        #expect(element.level == 9)
        #expect(element.color == 4)
        guard case .polygon(let ring) = element.geometry else {
            Issue.record("complex shape phải là vùng kín")
            return
        }
        #expect(Self.near(ring[0], MapPoint(500_100, 2_345_700)))
        #expect(ring.last.map { !Self.near($0, ring[0]) } == true)
        #expect(abs(MapRect(points: ring).maxY - 2_345_705) < 0.01)
        // Mọi điểm của nửa cung nằm trên đường tròn bán kính 5 m, dây cung lệch không quá 1 cm.
        let center = MapPoint(500_105, 2_345_700)
        let arcPoints = ring.filter { $0.y > 2_345_700 + 1e-9 }
        #expect(arcPoints.count >= 8)
        #expect(arcPoints.allSatisfy { abs($0.distance(to: center) - 5) < 1e-6 })
        let fullArc = [MapPoint(500_110, 2_345_700)] + arcPoints + [MapPoint(500_100, 2_345_700)]
        let sagitta = zip(fullArc, fullArc.dropFirst()).map { 5 - MapPoint(($0.x + $1.x) / 2, ($0.y + $1.y) / 2).distance(to: center) }
        #expect(sagitta.allSatisfy { $0 <= 0.01 })
    }

    @Test func joinsComplexChainEvenWhenAComponentIsStoredBackwards() throws {
        let element = try drawing().elements[8]
        #expect(element.type == 12)
        #expect(element.level == 11)
        #expect(element.color == 6)
        #expect(element.geometry == .polyline([MapPoint(500_500, 2_346_000), MapPoint(500_510, 2_346_000),
                                               MapPoint(500_520, 2_346_000)]))
    }

    @Test func namesCellComponentsAndStrokesEllipses() throws {
        let elements = try drawing().elements
        let components = elements.filter { $0.cell == "PHUONG" }
        #expect(components.map(\.type) == [3, 15])
        #expect(components.allSatisfy { $0.level == 10 })
        guard case .polygon(let ring) = components[1].geometry else {
            Issue.record("elip đủ vòng phải là vùng kín")
            return
        }
        let center = MapPoint(500_200, 2_345_800)
        #expect(ring.count >= 32)
        #expect(ring.allSatisfy { abs($0.distance(to: center) - 5) < 1e-6 })
        #expect(!Self.near(ring[0], ring[ring.count - 1]))
        // Thành phần bị xoá của cell và cell bị xoá cùng thành phần không có mặt.
        #expect(!elements.contains { $0.cell == "XOA" })
        #expect(!elements.contains { Self.points($0.geometry).contains { Self.near($0, MapPoint(500_001, 2_345_001)) } })
        #expect(!elements.contains { Self.points($0.geometry).contains { Self.near($0, MapPoint(500_009, 2_345_009)) } })
    }

    @Test func readsArcsWithSignMagnitudeSweep() throws {
        let element = try drawing().elements[11]
        #expect(element.type == 16)
        guard case .polyline(let points) = element.geometry else {
            Issue.record("cung phải là đường hở")
            return
        }
        // Bắt đầu ở 90°, quét −90° theo chiều kim đồng hồ.
        #expect(Self.near(points[0], MapPoint(500_300, 2_345_910)))
        #expect(Self.near(points[points.count - 1], MapPoint(500_310, 2_345_900)))
        #expect(points.allSatisfy { $0.x >= 500_300 - 1e-6 && $0.y >= 2_345_900 - 1e-6 })
    }

    @Test func placesSharedCellComponents() throws {
        let elements = try drawing().elements
        let placed = elements.filter { $0.cell == "KH1" }
        #expect(placed.count == 1)
        // Đoạn 1 m theo trục x của định nghĩa, xoay 90° và phóng 2 lần quanh gốc đặt.
        #expect(placed.first?.geometry == .polyline([MapPoint(500_400, 2_346_000), MapPoint(500_400, 2_346_002)]))
        #expect(placed.first?.level == 4)
        #expect(placed.first?.color == 3)
    }

    @Test func evaluatesBSplineCurves() throws {
        let element = try #require(try drawing().elements.first { $0.type == 27 })
        #expect(element.level == 7)
        #expect(element.color == 5)
        guard case .polyline(let points) = element.geometry else {
            Issue.record("B-spline hở phải là đường hở")
            return
        }
        #expect(points.count > 10)
        #expect(Self.near(points[0], MapPoint(500_600, 2_346_100)))
        #expect(Self.near(points[points.count - 1], MapPoint(500_630, 2_346_100)))
        #expect(points.allSatisfy { $0.x >= 500_600 - 1e-6 && $0.x <= 500_630 + 1e-6 })
    }

    @Test func keepsFileOrderAndBounds() throws {
        let drawing = try drawing()
        #expect(drawing.elements.map(\.type) == [3, 4, 6, 3, 17, 7, 7, 14, 12, 3, 15, 16, 3, 27])
        #expect(drawing.bounds.minX == 500_000)
        #expect(drawing.bounds.minY == 2_345_000)
        #expect(abs(drawing.bounds.maxX - 500_630) < 1e-6)
        #expect(drawing.bounds.maxY > 2_346_100)
        #expect(drawing.bounds.maxY < 2_346_120)
    }

    @Test func stopsAtATruncatedElement() throws {
        var bytes = [UInt8](Sample.file)
        bytes.removeLast(6)  // dấu hết file và rác
        bytes += V7.element(type: 3, level: 1, body: [UInt8](repeating: 0, count: 48)).prefix(20)
        let parsed = try DgnV7Reader.parse(data: Data(bytes))
        #expect(parsed.truncated)
        #expect(parsed.drawing.elements.count == 14)
    }

    @Test func convertsMasterUnitsToMeters() throws {
        // Bản vẽ khổ giấy tính bằng cm: 10 mm một cm, 10 UOR một mm.
        let bytes = V7.tcb(subunitsPerMaster: 10, uorPerSubunit: 10, master: "cm", sub: "mm")
            + V7.graphic(type: 3, payload: V7.int32(0) + V7.int32(0) + V7.int32(2100) + V7.int32(2970)) + V7.end
        let parsed = try DgnV7Reader.parse(data: Data(bytes))
        #expect(parsed.metersPerMasterUnit == 0.01)
        let line = try #require(parsed.drawing.elements.first)
        guard case .polyline(let points) = line.geometry else {
            Issue.record("line phải là đường hở")
            return
        }
        #expect(Self.near(points[1], MapPoint(0.21, 0.297), 1e-12))
    }

    @Test func dropsAGlobalOriginThatPushesTheMapOutOfVietnam() throws {
        // Tờ trích lục: UOR tuyệt đối theo cm nhưng TCB mang gốc (−500 000 m, −1 000 000 m) của file mẫu.
        let tcb = V7.tcb(subunitsPerMaster: 100, uorPerSubunit: 1, master: "m", sub: "cm",
                         origin: (-50_000_000, -100_000_000))
        let line = V7.graphic(type: 3, payload: V7.int32(43_400_000) + V7.int32(234_700_000) + V7.int32(43_401_000)
            + V7.int32(234_700_000))
        let parsed = try DgnV7Reader.parse(data: Data(tcb + line + V7.end))
        #expect(parsed.ignoredGlobalOrigin)
        guard case .polyline(let points) = parsed.drawing.elements.first?.geometry else {
            Issue.record("line phải là đường hở")
            return
        }
        #expect(Self.near(points[0], MapPoint(434_000, 2_347_000)))
        #expect(Self.near(points[1], MapPoint(434_010, 2_347_000)))
        #expect(abs(parsed.drawing.bounds.minX - 434_000) < 1e-6)
        // Gốc toàn cục khớp với toạ độ (file mẫu) giữ nguyên.
        let sample = try DgnV7Reader.parse(data: Sample.file)
        #expect(!sample.ignoredGlobalOrigin)
    }

    @Test func hidesLevelsSwitchedOffInEveryOpenView() throws {
        func hidden(_ views: [(open: Bool, off: [Int])]) throws -> Set<Int> {
            let bytes = V7.tcb(subunitsPerMaster: 1000, uorPerSubunit: 1, views: views) + V7.end
            return try DgnV7Reader.read(data: Data(bytes)).hiddenLevels
        }
        // Hai view mở: chỉ level tắt ở cả hai mới ẩn; view đóng không tính.
        let both = try hidden([(true, [3, 10, 63]), (true, [3, 20, 63]), (false, [7])])
        #expect(both == [3, 63])
        // Một view mở thì theo đúng view đó, kể cả level đầu và cuối của mặt nạ.
        let single = try hidden([(true, [1, 8, 9, 62]), (false, [])])
        #expect(single == [1, 8, 9, 62])
        // Không view nào mở: theo view 1.
        let closed = try hidden([(false, [5]), (false, [6])])
        #expect(closed == [5])
        // TCB không có thông tin view (mặt nạ toàn 0) và file mẫu: không ẩn gì.
        let empty = try DgnV7Reader.read(data: Data(V7.tcb(subunitsPerMaster: 1000, uorPerSubunit: 1) + V7.end))
        #expect(empty.hiddenLevels.isEmpty)
        let sample = try drawing()
        #expect(sample.hiddenLevels.isEmpty)
    }

    @Test func readsThreeDimensionalFiles() throws {
        // Quaternion xoay 90° quanh trục z: w = z = cos 45°, theo 1/2³¹.
        let half = Int((cos(Double.pi / 4) * 2_147_483_648).rounded())
        let quarter = V7.int32(half) + V7.int32(0) + V7.int32(0) + V7.int32(half)
        let identity = V7.int32(2_147_483_647) + V7.int32(0) + V7.int32(0) + V7.int32(0)
        let line = V7.graphic(type: 3, level: 2, payload: V7.int32(1000) + V7.int32(2000) + V7.int32(5)
            + V7.int32(3000) + V7.int32(4000) + V7.int32(-5))
        let text = V7.graphic(type: 17, payload: [1, 0] + V7.int32(1000) + V7.int32(2000) + quarter
            + V7.int32(7000) + V7.int32(8000) + V7.int32(0) + [2, 0, 0x48, 0x49])
        let ellipse = V7.graphic(type: 15, payload: V7.double(2000) + V7.double(1000) + identity
            + V7.double(10_000) + V7.double(20_000) + V7.double(0))
        let bytes = V7.tcb(threeD: true, subunitsPerMaster: 1000, uorPerSubunit: 1) + line + text + ellipse + V7.end
        #expect(DgnV7Reader.isV7(Data(bytes)))
        let parsed = try DgnV7Reader.parse(data: Data(bytes))
        #expect(parsed.is3D)
        let elements = parsed.drawing.elements
        #expect(elements.count == 3)
        #expect(elements[0].geometry == .polyline([MapPoint(1, 2), MapPoint(3, 4)]))
        guard case .text(let label) = elements[1].geometry, case .polygon(let ring) = elements[2].geometry else {
            Issue.record("chữ và elip 3D phải đọc được")
            return
        }
        #expect(Self.near(label.origin, MapPoint(7, 8)))
        #expect(abs(label.rotation - .pi / 2) < 1e-6)
        #expect(abs(label.height - 0.012) < 1e-9)
        #expect(label.bytes == [0x48, 0x49])
        let box = MapRect(points: ring)
        #expect(abs(box.minX - 8) < 1e-3 && abs(box.maxX - 12) < 1e-3)
        #expect(abs(box.minY - 19) < 1e-3 && abs(box.maxY - 21) < 1e-3)
    }

    @Test func readsVaxNumbers() {
        let samples: [Double] = [1, -1, 0.5, 0.0123, 123_456.789, -50_000_000, 2_147_483_648, 1e-20]
        for value in samples {
            let bytes = V7.double(value)
            let read = bytes.withUnsafeBufferPointer { DgnV7Bytes(base: $0.baseAddress!, count: 8).double(0) }
            #expect(read == value)
        }
        let ints = V7.int32(-1_234_567) + V7.int32(98_765_432)
        ints.withUnsafeBufferPointer { buffer in
            let bytes = DgnV7Bytes(base: buffer.baseAddress!, count: 8)
            #expect(bytes.int32(0) == -1_234_567)
            #expect(bytes.int32(4) == 98_765_432)
        }
        #expect(DgnV7Parser.rad50(25941) == "PHU")
    }

    // MARK: Đo trên bản đồ thật

    /// Đọc mọi file V7 dưới `SMARTDOC_MAP_ROOT`: chỉ khẳng định và in số thống kê, không in nội dung bản đồ.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_ROOT"] != nil))
    func measureOnRealMaps() throws {
        let path = ProcessInfo.processInfo.environment["SMARTDOC_MAP_ROOT"] ?? ""
        let root = URL(fileURLWithPath: NSString(string: path).expandingTildeInPath)
        var files: [URL] = []
        if let enumerator = FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil) {
            for case let url as URL in enumerator where url.pathExtension.lowercased() == "dgn" { files.append(url) }
        }
        var read = 0, elements = 0, texts = 0, cells = 0, complexes = 0, meterFiles = 0, vn2000 = 0, shifted = 0
        var slowest = 0.0, withHidden = 0, onHidden = 0
        var seconds = 0.0
        for url in files {
            let data = try Data(contentsOf: url)
            guard DgnV7Reader.isV7(data) else { continue }
            let start = Date()
            let parsed = try DgnV7Reader.parse(data: data)
            let elapsed = Date().timeIntervalSince(start)
            seconds += elapsed
            slowest = max(slowest, elapsed)
            read += 1
            elements += parsed.items.count
            texts += parsed.items.filter { if case .text = $0.element.geometry { return true } else { return false } }.count
            cells += parsed.items.filter { $0.element.cell != nil }.count
            complexes += parsed.items.filter { $0.origin == .complex }.count
            if parsed.ignoredGlobalOrigin { shifted += 1 }
            if !parsed.drawing.hiddenLevels.isEmpty { withHidden += 1 }
            onHidden += parsed.drawing.elements.filter { parsed.drawing.hiddenLevels.contains($0.level) }.count
            #expect(parsed.items.allSatisfy { Self.points($0.element.geometry).allSatisfy { $0.x.isFinite && $0.y.isFinite } })
            if parsed.metersPerMasterUnit == 1, !parsed.drawing.bounds.isEmpty {
                meterFiles += 1
                let center = parsed.drawing.bounds.center
                if (300_000...700_000).contains(center.x), (2_000_000...2_600_000).contains(center.y) { vn2000 += 1 }
            }
        }
        print("DGN V7: \(read) file, \(elements) phần tử (\(texts) chữ, \(cells) trong cell, \(complexes) complex),",
              "\(vn2000)/\(meterFiles) tờ tính bằng mét nằm trong vùng VN-2000 Bắc Ninh (\(shifted) tờ bỏ gốc toàn cục đặt nhầm),",
              "\(withHidden) file có level ẩn (\(onHidden) phần tử trên level ẩn),",
              String(format: "đọc hết %.2f s, chậm nhất %.3f s", seconds, slowest))
        #expect(read > 0)
        #expect(elements > 0)
        // Còn ngoài vùng: bản vẽ toạ độ cục bộ và tờ có chữ đặt lạc xa làm lệch khung.
        #expect(vn2000 * 100 >= meterFiles * 85)
    }
}
