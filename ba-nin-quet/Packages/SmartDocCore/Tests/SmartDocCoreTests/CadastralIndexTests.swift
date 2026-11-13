import Foundation
import Testing
@testable import SmartDocCore

/// Bản vẽ giả dựng ngay trong test; tờ thật chỉ đo khi có biến SMARTDOC_MAP_GEOJSON (thư mục GeoJSON xuất bằng ogr2ogr),
/// và chỉ khẳng định số thống kê.
@Suite struct CadastralIndexTests {
    // MARK: Bản vẽ giả

    /// Dựng bản vẽ V7 giả; toạ độ cộng gốc cỡ VN-2000 để kiểm cả độ chính xác.
    struct Sheet {
        static let origin = MapPoint(500_000, 2_300_000)
        var elements: [DgnElement] = []
        var version = 7

        func point(_ x: Double, _ y: Double) -> MapPoint { MapPoint(Self.origin.x + x, Self.origin.y + y) }

        mutating func line(_ level: Int, _ points: (Double, Double)...) {
            elements.append(DgnElement(type: points.count == 2 ? 3 : 4, level: level, color: 0, weight: 0, style: 0,
                                       geometry: .polyline(points.map { point($0.0, $0.1) })))
        }

        mutating func shape(_ level: Int, _ points: (Double, Double)...) {
            elements.append(DgnElement(type: 6, level: level, color: 0, weight: 0, style: 0,
                                       geometry: .polygon(points.map { point($0.0, $0.1) })))
        }

        mutating func text(_ level: Int, _ x: Double, _ y: Double, _ bytes: [UInt8], height: Double = 2) {
            let text = DgnText(origin: point(x, y), height: height, width: height, rotation: 0, justification: 2,
                               font: 1, bytes: bytes, unicode: nil)
            elements.append(DgnElement(type: 17, level: level, color: 0, weight: 0, style: 0, geometry: .text(text)))
        }

        mutating func text(_ level: Int, _ x: Double, _ y: Double, _ string: String, height: Double = 2) {
            text(level, x, y, Array(string.utf8), height: height)
        }

        /// Nhãn kiểu phân số trên level 13: số thửa, diện tích ngay dưới, mã loại đất bên trái.
        mutating func label(_ number: Int, _ area: String?, _ code: String?, at x: Double, _ y: Double) {
            text(13, x, y, "\(number)")
            if let area { text(13, x - 1, y - 3, area) }
            if let code { text(13, x - 8, y - 1, code) }
        }

        var drawing: DgnDrawing {
            var bounds = MapRect.empty
            for element in elements {
                switch element.geometry {
                case .polyline(let points), .polygon(let points): for point in points { bounds.include(point) }
                case .text(let text): bounds.include(text.origin)
                case .point(let point): bounds.include(point)
                }
            }
            return DgnDrawing(version: version, elements: elements, bounds: bounds)
        }
    }

    /// Tờ giả có đủ thứ phải xử lý: chữ T lệch vài mm, đường vượt quá viền, đường cắt nhau, đường đi chia thửa, gai cụt,
    /// cạnh vẽ lặp ở level khác, thửa hở, khung tờ, lưới toạ độ có số, điểm đo có số hiệu và độ cao, bảng kê thửa ngoài
    /// khung, tên chủ TCVN3 và tên thôn lặp ở mọi thửa.
    static func sampleSheet() -> Sheet {
        var sheet = Sheet()
        sheet.shape(10, (0, 0), (120, 0), (120, 80), (0, 80))
        sheet.line(10, (40, -0.003), (40, 80.004))
        sheet.line(10, (80, 0), (80, 80))
        sheet.line(10, (-10, 40), (130, 40))
        sheet.line(10, (0, 18), (40, 18))
        sheet.line(10, (0, 22), (40, 22))
        sheet.line(10, (110, 30), (115, 35))
        sheet.line(31, (80, 30), (80, 90))
        sheet.line(10, (150, 0), (190, 0), (190, 40), (150, 40), (150, 0.5))
        sheet.shape(63, (-30, -30), (220, -30), (220, 110), (-30, 110))
        sheet.line(61, (100, -30), (100, 110))
        for (x, y) in [(50.0, 50.0), (150.0, 50.0), (50.0, 0.0)] {
            sheet.line(62, (x - 1, y), (x + 1, y))
            sheet.line(62, (x, y - 1), (x, y + 1))
        }
        sheet.text(63, -28, 50, "2300050", height: 2)
        sheet.text(63, 50, -28, "500050", height: 2)
        sheet.text(63, 90, 95, "26", height: 10)

        sheet.label(1, "720.0", "LUC", at: 18, 9)
        sheet.text(13, 19, 19, "2")
        sheet.text(13, 22, 19, "160.0")
        sheet.text(13, 11, 19, "DGT")
        sheet.label(3, "720.0", "LUC", at: 18, 31)
        sheet.label(4, "1600.0", "ONT", at: 58, 20)
        sheet.label(5, "1600.0", "LUC", at: 98, 20)
        sheet.label(6, nil, nil, at: 18, 60)
        sheet.label(7, "1600.0", "BHK", at: 58, 60)
        sheet.label(8, "1600.0", "LUC", at: 98, 60)
        sheet.label(9, "1600.0", "LUC", at: 168, 20)

        sheet.text(20, 52, 12, [0x4E, 0x67, 0x75, 0x79, 0xD4, 0x6E, 0x20, 0x56, 0xA8, 0x6E, 0x20, 0x41, 0x6E], height: 1)
        sheet.text(20, 92, 12, [0x54, 0x72, 0xC7, 0x6E, 0x20, 0x54, 0x68, 0xDE, 0x20, 0x42, 0xD7, 0x6E, 0x68], height: 1)
        sheet.text(20, 12, 52, [0x55, 0x42, 0x4E, 0x44, 0x20, 0x78, 0xB7], height: 1)
        for (x, y) in [(18.0, 3.0), (18.0, 25.0), (58.0, 5.0), (98.0, 5.0), (18.0, 45.0), (58.0, 45.0), (98.0, 45.0)] {
            sheet.text(42, x, y, [0x54, 0x68, 0xAB, 0x6E, 0x20, 0x48, 0xB5], height: 0.5)
        }
        for (index, (x, y)) in [(40.5, 40.5), (80.5, 40.5), (40.5, 0.5), (80.5, 0.5), (120.5, 40.5)].enumerated() {
            sheet.text(5, x, y, "\(201 + index)", height: 1)
            sheet.text(60, x, y + 1.5, "5.2\(index)", height: 1)
        }
        for (column, (number, code)) in [(6, "CLN"), (4, "ONT"), (5, "LUC"), (7, "BHK"), (8, "LUC")].enumerated() {
            let x = Double(column) * 20
            sheet.text(13, x, -60, "\(number)")
            sheet.text(13, x, -64, "1600.0")
            sheet.text(13, x, -68, code)
        }
        return sheet
    }

    @Test func buildsParcelsFromSampleSheet() throws {
        let drawing = Self.sampleSheet().drawing
        let analysis = CadastralIndex.analyze(drawing)
        let parcels = analysis.index.parcels
        #expect(analysis.labelLevels == [13])
        #expect(analysis.boundaryLevels.contains(10))
        #expect(!analysis.boundaryLevels.contains(61))
        #expect(!analysis.boundaryLevels.contains(62))
        #expect(analysis.ownerLevel == 20)
        #expect(parcels.map(\.number) == [1, 2, 3, 4, 5, 6, 7, 8, 9])
        #expect(analysis.index.bounds == drawing.bounds)

        let expected: [Int: Double] = [1: 720, 2: 160, 3: 720, 4: 1600, 5: 1600, 6: 1600, 7: 1600, 8: 1600]
        for parcel in parcels {
            if let area = expected[parcel.number] {
                let ringArea = try #require(parcel.ringArea, "thửa \(parcel.number) phải có ranh")
                #expect(abs(ringArea - area) < 0.2, "thửa \(parcel.number): \(ringArea)")
                #expect(abs(Self.area(of: parcel.ring) - ringArea) < 1e-3)
                #expect(parcel.bounds.contains(parcel.label))
                #expect(parcel.bounds == MapRect(points: parcel.ring))
            }
        }
        let byNumber = Dictionary(uniqueKeysWithValues: parcels.map { ($0.number, $0) })
        #expect(byNumber[2]?.landUse == "DGT")
        #expect(byNumber[2]?.area == 160)
        #expect(byNumber[4]?.ring.count == 4)
        // Thửa 6 chỉ ghi số trên bản đồ: diện tích và mã lấy từ bảng kê.
        #expect(byNumber[6]?.area == 1600)
        #expect(byNumber[6]?.landUse == "CLN")
        // Thửa hở: không ranh, khung nhỏ quanh nhãn.
        let open = try #require(byNumber[9])
        #expect(open.ring.isEmpty)
        #expect(open.ringArea == nil)
        #expect(open.bounds.contains(open.label))
        #expect(open.bounds.width <= 10)
        // Tên chủ TCVN3 đã sang Unicode; tên thôn lặp ở mọi thửa không bị nhận là tên chủ.
        #expect(byNumber[4]?.owner == "Nguyễn Văn An")
        #expect(byNumber[5]?.owner == "Trần Thị Bình")
        #expect(byNumber[6]?.owner == "UBND xã")
        #expect(byNumber[7]?.owner == nil)
    }

    /// Tờ V8: điểm gốc chữ là điểm căn lề. Nhãn phân số lớn đặt mã loại đất căn phải sát trái vạch phân số (tâm mã cách
    /// tâm số quá 5 lần cỡ chữ); thửa dải dài có mã đặt xa số nhưng vẫn trong thửa; bộ nhãn nhỏ ba dòng kèm tên thôn;
    /// tên chủ hai dòng (vợ chồng) dưới nhãn, một dòng viết tắt họ.
    @Test func v8LabelLayoutsAndOwners() throws {
        var sheet = Sheet()
        sheet.version = 8
        func text(_ level: Int, _ x: Double, _ y: Double, _ value: String, height: Double = 2, justification: Int,
                  unicode: Bool = false) {
            let text = DgnText(origin: sheet.point(x, y), height: height, width: height, rotation: 0,
                               justification: justification, font: 1, bytes: unicode ? [] : Array(value.utf8),
                               unicode: unicode ? value : nil)
            sheet.elements.append(DgnElement(type: 17, level: level, color: 0, weight: 0, style: 0, geometry: .text(text)))
        }
        // Ba thửa 60 × 40 và một dải 100 × 10.
        sheet.shape(10, (0, 0), (180, 0), (180, 40), (0, 40))
        sheet.line(10, (60, 0), (60, 40))
        sheet.line(10, (120, 0), (120, 40))
        sheet.shape(10, (0, 50), (100, 50), (100, 60), (0, 60))
        // Thửa 1: nhãn phân số lớn, mã căn phải (j13) cách vạch 6 m, số và diện tích căn trái giữa (j1).
        text(13, 30, 22, "1", justification: 1)
        text(13, 29.2, 18.6, "2400.0", justification: 1)
        text(13, 23, 20.3, "ONT", justification: 13)
        // Tên chủ hai dòng dưới nhãn, tên thôn dòng thứ ba (bị bỏ).
        text(20, 30, 12, "Nguyễn Văn An", height: 1.3, justification: 7, unicode: true)
        text(21, 30, 8.5, "Trần Thị Bình", height: 1.3, justification: 7, unicode: true)
        text(22, 30, 5, "Thôn Đông", height: 1.6, justification: 7, unicode: true)
        // Thửa 2: chỉ có nhãn phân số, không mã; bộ nhãn nhỏ ba dòng kèm hai dòng tên thôn ở góc thửa bù mã.
        text(13, 90, 22, "2", justification: 1)
        text(13, 89.2, 18.6, "2400.0", justification: 1)
        text(1, 70, 36, "2", height: 1.04, justification: 7, unicode: true)
        text(1, 70, 34.65, "2400.0", height: 1.04, justification: 7, unicode: true)
        text(1, 70, 33.3, "LUC", height: 1.04, justification: 7, unicode: true)
        text(1, 70, 31.95, "Thôn Đông", height: 1.04, justification: 7, unicode: true)
        text(1, 70, 30.6, "Xã Mới", height: 1.04, justification: 7, unicode: true)
        text(20, 90, 12, "Ng Văn Cường", height: 1.3, justification: 7, unicode: true)
        // Bộ nhãn nhỏ ở thửa 1 và 3 nữa để level 1 cũng là level nhãn (level phụ).
        for (number, x, code) in [(1, 10.0, "ONT"), (3, 130.0, "CLN")] {
            text(1, x, 36, "\(number)", height: 1.04, justification: 7, unicode: true)
            text(1, x, 34.65, "2400.0", height: 1.04, justification: 7, unicode: true)
            text(1, x, 33.3, code, height: 1.04, justification: 7, unicode: true)
            text(1, x, 31.95, "Thôn Đông", height: 1.04, justification: 7, unicode: true)
        }
        // Thửa 3 giống thửa 1.
        text(13, 150, 22, "3", justification: 1)
        text(13, 149.2, 18.6, "2400.0", justification: 1)
        text(13, 143, 20.3, "CLN", justification: 13)
        text(20, 150, 12, "Lê Văn Dũng", height: 1.3, justification: 7, unicode: true)
        // Dải ruộng: số và diện tích ở giữa, mã ở đầu dải xa 40 m.
        text(13, 50, 55, "4", justification: 1)
        text(13, 49.2, 51.6, "1000.0", justification: 1)
        text(13, 12, 55, "LUK", justification: 13)
        let parcels = CadastralIndex.build(sheet.drawing).parcels
        let byNumber = Dictionary(uniqueKeysWithValues: parcels.map { ($0.number, $0) })
        #expect(parcels.map(\.number) == [1, 2, 3, 4])
        #expect(byNumber[1]?.landUse == "ONT")
        #expect(byNumber[2]?.landUse == "LUC")
        #expect(byNumber[3]?.landUse == "CLN")
        #expect(byNumber[4]?.landUse == "LUK")
        #expect(byNumber[1]?.owner == "Nguyễn Văn An, Trần Thị Bình")
        #expect(byNumber[2]?.owner == "Ng Văn Cường")
        #expect(byNumber[3]?.owner == "Lê Văn Dũng")
        #expect(parcels.allSatisfy { $0.ringArea != nil })
    }

    /// Dãy nhãn xếp sát nhau: mã của nhãn bên phải nằm gần số của nhãn bên trái hơn mã của chính nó. Mẫu bố cục học
    /// từ các nhãn đứng riêng giữ mỗi mã ở đúng thửa.
    @Test func denseLabelRowKeepsCodesInPlace() {
        var sheet = Sheet()
        sheet.version = 8
        func text(_ x: Double, _ y: Double, _ value: String, justification: Int) {
            let text = DgnText(origin: sheet.point(x, y), height: 2, width: 2, rotation: 0, justification: justification,
                               font: 1, bytes: Array(value.utf8), unicode: nil)
            sheet.elements.append(DgnElement(type: 17, level: 13, color: 0, weight: 0, style: 0, geometry: .text(text)))
        }
        // Nhãn: mã căn phải cách số 2 m bên trái, diện tích dưới số.
        func label(_ number: Int, _ area: String, _ code: String, numberAt x: Double, _ y: Double) {
            text(x, y, "\(number)", justification: 1)
            text(x, y - 3.4, area, justification: 1)
            text(x - 2, y, code, justification: 13)
        }
        let codes = ["LUC", "LUK", "BHK", "NTS", "CLN"]
        // Dãy năm ô 13 × 30 sát nhau.
        sheet.shape(10, (0, 0), (65, 0), (65, 30), (0, 30))
        for k in 1..<5 { sheet.line(10, (Double(k) * 13, 0), (Double(k) * 13, 30)) }
        for k in 0..<5 { label(10 + k, "390.0", codes[k], numberAt: Double(k) * 13 + 7.5, 15) }
        // Sáu thửa đứng riêng cùng kiểu nhãn.
        for k in 0..<6 {
            let x = 100 + Double(k) * 40
            sheet.shape(10, (x, 0), (x + 30, 0), (x + 30, 30), (x, 30))
            label(20 + k, "900.0", "ONT", numberAt: x + 18, 15)
        }
        let byNumber = Dictionary(uniqueKeysWithValues: CadastralIndex.build(sheet.drawing).parcels.map { ($0.number, $0) })
        for k in 0..<5 { #expect(byNumber[10 + k]?.landUse == codes[k], "thửa \(10 + k)") }
        for k in 0..<6 { #expect(byNumber[20 + k]?.landUse == "ONT") }
    }

    @Test func forcedBoundaryLevelsAreUsed() {
        let drawing = Self.sampleSheet().drawing
        let analysis = CadastralIndex.analyze(drawing, boundaryLevels: [10, 61])
        #expect(analysis.boundaryLevels == [10, 61])
        // Đường lưới x = 100 chia đôi thửa 5 và 8: ranh của hai thửa ấy không còn là cả thửa.
        let byNumber = Dictionary(uniqueKeysWithValues: analysis.index.parcels.map { ($0.number, $0) })
        for number in [5, 8] {
            let ringArea = byNumber[number]?.ringArea
            #expect(ringArea == nil || abs(ringArea! - 1600) > 1)
        }
        #expect(byNumber[4]?.ringArea.map { abs($0 - 1600) < 0.2 } == true)
    }

    @Test func brokenElementsAreIgnored() {
        var sheet = Self.sampleSheet()
        sheet.elements.append(DgnElement(type: 4, level: 10, color: 0, weight: 0, style: 0,
                                         geometry: .polyline([MapPoint(.nan, 0), MapPoint(1, 1), MapPoint(1e300, 5)])))
        sheet.elements.append(DgnElement(type: 6, level: 10, color: 0, weight: 0, style: 0,
                                         geometry: .polygon([MapPoint(0, 0), MapPoint(.infinity, 0), MapPoint(0, 1)])))
        let broken = DgnText(origin: MapPoint(.nan, .nan), height: .nan, width: 1, rotation: 0, justification: 2, font: 0,
                             bytes: Array("12".utf8), unicode: nil)
        sheet.elements.append(DgnElement(type: 17, level: 13, color: 0, weight: 0, style: 0, geometry: .text(broken)))
        let index = CadastralIndex.build(sheet.drawing)
        #expect(index.parcels.map(\.number) == [1, 2, 3, 4, 5, 6, 7, 8, 9])
    }

    @Test func drawingWithoutLabelsGivesNoParcels() {
        var sheet = Sheet()
        sheet.shape(10, (0, 0), (10, 0), (10, 10), (0, 10))
        sheet.text(63, 5, 5, "2300050")
        let drawing = sheet.drawing
        let index = CadastralIndex.build(drawing)
        #expect(index.parcels.isEmpty)
        #expect(index.bounds == drawing.bounds)
    }

    /// Tờ đồn điền: lưới 30 × 30 thửa đều nhau, đường kẻ suốt tờ cắt nhau, nhãn thẳng hàng (không phải bảng kê).
    @Test func regularGridOfParcels() {
        var sheet = Sheet()
        let count = 30, size = 20.0
        for k in 0...count {
            let offset = Double(k) * size
            sheet.line(10, (0, offset), (Double(count) * size, offset))
            sheet.line(10, (offset, 0), (offset, Double(count) * size))
        }
        for row in 0..<count {
            for column in 0..<count {
                sheet.label(row * count + column + 1, "400.0", "LUC", at: Double(column) * size + 9,
                            Double(row) * size + 10)
            }
        }
        let start = Date()
        let index = CadastralIndex.build(sheet.drawing)
        print("CADASTRAL lưới \(count)×\(count): \(Int(Date().timeIntervalSince(start) * 1000)) ms")
        #expect(index.parcels.count == count * count)
        #expect(index.parcels.allSatisfy { abs(($0.ringArea ?? 0) - 400) < 1e-6 })
    }

    @Test func v8TextCenterFollowsJustification() {
        let text = DgnText(origin: MapPoint(100, 200), height: 2, width: 2, rotation: 0, justification: 7, font: 0,
                           bytes: Array("12".utf8), unicode: nil)
        #expect(CadastralIndex.textCenter(text, count: 2, height: 2, version: 8) == MapPoint(100, 200))
        #expect(CadastralIndex.textCenter(text, count: 2, height: 2, version: 7) == MapPoint(102, 201))
        var rotated = text
        rotated.rotation = .pi / 2
        let center = CadastralIndex.textCenter(rotated, count: 2, height: 2, version: 7)
        #expect(abs(center.x - 99) < 1e-9 && abs(center.y - 202) < 1e-9)
    }

    // MARK: Đồ thị phẳng

    private func faces(_ segments: [((Double, Double), (Double, Double), UInt64)], mask: UInt64 = .max)
        -> CadastralFaces {
        let graph = CadastralPlanarGraph(segments: segments.map {
            .init(a: MapPoint($0.0.0, $0.0.1), b: MapPoint($0.1.0, $0.1.1), mask: $0.2)
        }, origin: MapPoint(0, 0), tolerance: 0.01)
        return graph.faces(mask: mask)
    }

    private func square(_ x: Double, _ y: Double, _ side: Double, mask: UInt64 = 1)
        -> [((Double, Double), (Double, Double), UInt64)] {
        [((x, y), (x + side, y), mask), ((x + side, y), (x + side, y + side), mask),
         ((x + side, y + side), (x, y + side), mask), ((x, y + side), (x, y), mask)]
    }

    @Test func crossingDiagonalsSplitSquare() {
        let result = faces(square(0, 0, 10) + [((0, 0), (10, 10), 1), ((10, 0), (0, 10), 1)])
        #expect(result.count == 4)
        #expect(result.areas.allSatisfy { abs($0 - 25) < 1e-9 })
    }

    @Test func tJunctionAndOvershootAreSplit() {
        // Đường giữa chạm hai cạnh kiểu chữ T, đầu dưới thiếu 4 mm, đầu trên vượt 30 cm (đoạn thừa bị tỉa).
        let result = faces(square(0, 0, 10) + [((5, 0.004), (5, 10.3), 1)])
        #expect(result.count == 2)
        #expect(result.areas.allSatisfy { abs($0 - 50) < 0.03 })
    }

    @Test func overlappingCollinearEdgesMerge() {
        let result = faces(square(0, 0, 10) + square(10, 0, 10) + [((10, -5), (10, 5), 2)])
        #expect(result.count == 2)
        #expect(result.areas.allSatisfy { abs($0 - 100) < 1e-9 })
    }

    @Test func endpointsWithinToleranceJoin() {
        let result = faces([((0, 0), (10, 0), 1), ((10, 0.005), (10, 10), 1), ((10, 10), (0, 10.004), 1),
                            ((0, 10), (0, 0.006), 1)])
        #expect(result.count == 1)
        #expect(abs(result.areas[0] - 100) < 0.2)
    }

    @Test func levelMaskSelectsEdges() {
        let segments = square(0, 0, 10, mask: 1) + [((0, 0), (10, 10), 2)]
        #expect(faces(segments, mask: 1).count == 1)
        #expect(faces(segments, mask: 2).count == 0)
        #expect(faces(segments, mask: 3).count == 2)
    }

    @Test func smallestFaceFindsIslands() throws {
        let result = faces(square(0, 0, 10) + square(3, 3, 4))
        let inner = try #require(result.smallestFace(containing: MapPoint(5, 5)))
        let outer = try #require(result.smallestFace(containing: MapPoint(1, 1)))
        #expect(result.areas[inner] == 16)
        #expect(result.areas[outer] == 100)
        #expect(result.smallestFace(containing: MapPoint(20, 20)) == nil)
    }

    /// Mặt nạ của chữ để in khi soi dữ liệu thật: chữ hoa → A, thường → a, số → 9; giữ từ đầu nếu là địa danh.
    static func mask(_ text: String) -> String {
        let word = CadastralWord(level: 0, text: text, origin: MapPoint(0, 0), center: MapPoint(0, 0), halfLength: 0,
                                 height: 1, rotation: 0, kind: .other)
        let shape = String(text.map { $0.isNumber ? "9" : $0.isUppercase ? "A" : $0.isLetter ? "a" : $0 })
        return (word.isPlaceName ? "[địa danh] " : word.isPersonName ? "[người] " : "") + shape
    }

    private static func area(of ring: [MapPoint]) -> Double {
        guard let first = ring.first else { return 0 }
        var total = 0.0
        for index in ring.indices {
            let a = ring[index] - first, b = ring[(index + 1) % ring.count] - first
            total += a.x * b.y - b.x * a.y
        }
        return abs(total) / 2
    }

    // MARK: Tờ thật

    /// Soi các chữ quanh một số thửa của một file .dgn (SMARTDOC_MAP_DGN_FILE, SMARTDOC_MAP_DGN_PARCEL). Chữ không phải
    /// số/diện tích/mã chỉ in dạng mặt nạ.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_DGN_FILE"] != nil))
    func inspectDgnParcel() throws {
        let environment = ProcessInfo.processInfo.environment
        let drawing = try DgnReader.read(url: URL(fileURLWithPath: environment["SMARTDOC_MAP_DGN_FILE"]!))
        let number = Int(environment["SMARTDOC_MAP_DGN_PARCEL"] ?? "") ?? 1
        let analysis = CadastralIndex.analyze(drawing)
        print("INSPECT nhãn \(analysis.labelLevels) ranh \(analysis.boundaryLevels) chủ \(analysis.ownerLevel.map { "\($0)" } ?? "-")")
        for parcel in analysis.index.parcels where parcel.number == number {
            print("INSPECT thửa \(number) DT \(parcel.area.map { "\($0)" } ?? "-") mã \(parcel.landUse ?? "-") "
                  + "ranh \(parcel.ringArea.map { "\(Int($0))" } ?? "-") chủ \(parcel.owner.map(Self.mask) ?? "-")")
        }
        if environment["SMARTDOC_MAP_DGN_NAMES"] != nil {
            let words = CadastralIndex.collectWords(drawing, origin: MapPoint(0, 0))
            var byLevel: [Int: [CadastralWord]] = [:]
            for word in words where word.isNameLike { byLevel[word.level, default: []].append(word) }
            for (level, list) in byLevel.sorted(by: { $0.key < $1.key }) {
                print("INSPECT tên L\(level): \(list.count) dòng, \(Set(list.map(\.text)).count) khác nhau, "
                      + "địa danh \(list.filter(\.isPlaceName).count), tổ chức \(list.filter(\.isOrganization).count), "
                      + "họ người \(list.filter(\.isPersonName).count), cỡ \(list.map(\.height).sorted()[list.count / 2]), "
                      + "lặp >10: \(Dictionary(grouping: list, by: \.text).values.filter { $0.count > 10 }.map(\.count).sorted())")
                let others = list.filter { !$0.isPersonName && !$0.isPlaceName && !$0.isOrganization }
                let firsts = Dictionary(grouping: others, by: \.firstWord).mapValues(\.count).sorted { $0.value > $1.value }
                print("INSPECT   từ đầu khác L\(level): \(firsts.prefix(12).map { "\($0.key):\($0.value)" })")
                let next = Dictionary(grouping: others, by: { word in
                    word.text.dropFirst(word.firstWord.count).first.map { $0.unicodeScalars.map { String($0.value, radix: 16) }.joined(separator: "+") } ?? "-"
                }).mapValues(\.count)
                print("INSPECT   ký tự sau từ đầu L\(level): \(next)")
            }
        }
        func shown(_ text: String) -> String {
            if case .other = CadastralWord.classify(text) {
                return String(text.map { $0.isNumber ? "9" : $0.isUppercase ? "A" : $0.isLetter ? "a" : $0 })
            }
            return text
        }
        var anchors: [MapPoint] = []
        if environment["SMARTDOC_MAP_DGN_PARCEL"] == "auto" {
            // Vài thửa có ranh, có diện tích mà thiếu mã loại đất.
            for parcel in analysis.index.parcels where parcel.landUse == nil && parcel.area != nil && !parcel.ring.isEmpty {
                anchors.append(parcel.label)
                if anchors.count == 4 { break }
            }
        } else {
            for element in drawing.elements {
                guard case .text(let text) = element.geometry, VietnameseLegacyText.text(of: text) == "\(number)" else {
                    continue
                }
                anchors.append(text.origin)
            }
        }
        for anchor in anchors {
            print("INSPECT --- số \(number) ở level/loại:")
            for element in drawing.elements {
                let radius = Double(environment["SMARTDOC_MAP_DGN_RADIUS"] ?? "") ?? 40
                guard case .text(let text) = element.geometry, text.origin.distance(to: anchor) < radius else { continue }
                let value = VietnameseLegacyText.text(of: text)
                let center = CadastralIndex.textCenter(text, count: value.count, height: text.height, version: drawing.version)
                print(String(format: "INSPECT L%d t%d '%@' h%.2f w%.2f j%d rot%.0f gốc(%.1f,%.1f) tâm(%.1f,%.1f) uni%@",
                             element.level, element.type, shown(value), text.height, text.width, text.justification,
                             text.rotation * 180 / .pi, text.origin.x - anchor.x, text.origin.y - anchor.y,
                             center.x - anchor.x, center.y - anchor.y, text.unicode == nil ? "-" : "+"))
            }
        }
    }

    /// Đo trên file .dgn thật: SMARTDOC_MAP_DGN_ROOT là thư mục "Bản đồ"; lấy các file nằm thẳng trong thư mục mỗi xã
    /// (tờ chính), gộp số theo xã và bản DGN. Chỉ in và khẳng định số thống kê.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_DGN_ROOT"] != nil))
    func realDgnSheetsStatistics() throws {
        let environment = ProcessInfo.processInfo.environment
        let root = URL(fileURLWithPath: environment["SMARTDOC_MAP_DGN_ROOT"]!)
        let verbose = environment["SMARTDOC_MAP_DGN_VERBOSE"] != nil
        let manager = FileManager.default
        struct Tally {
            var files = 0, parcels = 0, rings = 0, areas = 0, codes = 0, owners = 0, duplicates = 0
            var withArea = 0, over5 = 0, slowest = 0.0
        }
        var tallies: [String: Tally] = [:]
        let communes = try manager.contentsOfDirectory(at: root, includingPropertiesForKeys: [.isDirectoryKey])
            .filter { (try? $0.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true }
        for commune in communes.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            let files = try manager.contentsOfDirectory(at: commune, includingPropertiesForKeys: [.fileSizeKey])
                .filter { $0.pathExtension.lowercased() == "dgn" }
                .filter { ((try? $0.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) <= 20 << 20 }
                .sorted { $0.lastPathComponent < $1.lastPathComponent }
            for file in files {
                guard let drawing = try? DgnReader.read(url: file) else { continue }
                let start = Date()
                let analysis = CadastralIndex.analyze(drawing)
                let elapsed = Date().timeIntervalSince(start)
                let parcels = analysis.index.parcels
                var seen: [Int: Int] = [:]
                for parcel in parcels { seen[parcel.number, default: 0] += 1 }
                let key = "\(commune.lastPathComponent) V\(drawing.version)"
                var tally = tallies[key] ?? Tally()
                tally.files += 1
                tally.parcels += parcels.count
                tally.rings += parcels.filter { !$0.ring.isEmpty }.count
                tally.areas += parcels.filter { $0.area != nil }.count
                tally.codes += parcels.filter { $0.landUse != nil }.count
                tally.owners += parcels.filter { $0.owner != nil }.count
                tally.duplicates += seen.values.filter { $0 > 1 }.count
                for parcel in parcels {
                    guard let area = parcel.area, let ringArea = parcel.ringArea, area > 0 else { continue }
                    tally.withArea += 1
                    if abs(ringArea / area - 1) > 0.05 { tally.over5 += 1 }
                }
                tally.slowest = max(tally.slowest, elapsed)
                tallies[key] = tally
                if verbose {
                    let count = max(parcels.count, 1)
                    print(String(format: "DGN %@ V%d thửa %d ranh %.0f%% DT %.0f%% mã %.0f%% chủ %.0f%% %.0f ms nhãn %@ ranh %@ chủ %@",
                                 file.deletingPathExtension().lastPathComponent, drawing.version, parcels.count,
                                 Double(parcels.filter { !$0.ring.isEmpty }.count) * 100 / Double(count),
                                 Double(parcels.filter { $0.area != nil }.count) * 100 / Double(count),
                                 Double(parcels.filter { $0.landUse != nil }.count) * 100 / Double(count),
                                 Double(parcels.filter { $0.owner != nil }.count) * 100 / Double(count),
                                 elapsed * 1000, "\(analysis.labelLevels)", "\(analysis.boundaryLevels)",
                                 analysis.ownerLevel.map { "\($0)" } ?? "-"))
                }
            }
        }
        for (key, tally) in tallies.sorted(by: { $0.key < $1.key }) {
            let count = Double(max(tally.parcels, 1))
            print(String(format: "DGN TỔNG %@: %d tờ, %d thửa | ranh %.1f%% | DT %.1f%% | mã %.1f%% | chủ %.1f%% | "
                         + "lệch>5%% %.1f%% | trùng số %d | chậm nhất %.0f ms",
                         key, tally.files, tally.parcels, Double(tally.rings) * 100 / count,
                         Double(tally.areas) * 100 / count, Double(tally.codes) * 100 / count,
                         Double(tally.owners) * 100 / count,
                         Double(tally.over5) * 100 / Double(max(tally.withArea, 1)), tally.duplicates,
                         tally.slowest * 1000))
        }
        // Mốc đo trên 216 tờ chính (V7 và V8) của bốn thư mục xã, 55 984 thửa: 85,7% có ranh, 89,2% có diện tích, 88,6%
        // có mã loại đất, 65,7% có tên chủ.
        let total = tallies.values.reduce(into: Tally()) { sum, tally in
            sum.parcels += tally.parcels
            sum.rings += tally.rings
            sum.areas += tally.areas
            sum.codes += tally.codes
        }
        #expect(total.parcels > 0)
        #expect(Double(total.rings) >= Double(total.parcels) * 0.75)
        #expect(Double(total.areas) >= Double(total.parcels) * 0.8)
        #expect(Double(total.codes) >= Double(total.parcels) * 0.8)
    }
}
