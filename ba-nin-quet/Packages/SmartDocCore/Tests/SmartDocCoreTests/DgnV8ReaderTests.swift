import Foundation
import Testing
import zlib
@testable import SmartDocCore

/// Bộ đọc file ghép OLE2 và bản vẽ MicroStation V8. Test chính dựng file tổng hợp ngay trong code (không có dữ liệu
/// thật); test cuối đọc thư mục bản đồ thật khi có biến môi trường `SMARTDOC_MAP_ROOT` và chỉ khẳng định số thống kê.
@Suite struct DgnV8ReaderTests {
    // MARK: - File ghép OLE2

    @Test func compoundFileListsNestedStreamsAndReadsSmallAndLargeOnes() throws {
        let big = (0..<9000).map { UInt8(truncatingIfNeeded: $0 &* 7 &+ 3) }
        let small = Array("xin chao".utf8)
        let data = DgnV8TestCompound.build([
            ("/Dgn~H", [1, 2, 3]),
            ("/Dgn-Md/#000000/Dgn^G/$1", big),
            ("/Dgn-Md/#000000/Dgn~Mh", small),
            ("/\u{05}SummaryInformation", []),
        ])
        #expect(DgnCompoundFile.isCompoundFile(data))
        let file = try DgnCompoundFile(data: data)
        #expect(Set(file.streamPaths) == ["/Dgn~H", "/Dgn-Md/#000000/Dgn^G/$1", "/Dgn-Md/#000000/Dgn~Mh", "/\u{05}SummaryInformation"])
        #expect(file.entry("/Dgn-Md")?.isStream == false)
        #expect(file.entry("/Dgn-Md/#000000/Dgn^G")?.isStream == false)
        let bigRead = try file.streamBytes("/Dgn-Md/#000000/Dgn^G/$1")
        #expect(bigRead == big)
        let smallRead = try file.stream("/Dgn-Md/#000000/Dgn~Mh")
        #expect(smallRead == Data(small))
        let header = try file.streamBytes("/Dgn~H")
        #expect(header == [1, 2, 3])
        let empty = try file.streamBytes("/\u{05}SummaryInformation")
        #expect(empty.isEmpty)
        #expect(file.children(of: "/Dgn-Md/#000000").map(\.name).sorted() == ["Dgn^G", "Dgn~Mh"])
        #expect(file.children(of: "/").map(\.name).contains("Dgn-Md"))
        #expect(throws: DgnCompoundFile.ReadError.missingStream("/khong-co")) { try file.streamBytes("/khong-co") }
    }

    @Test func compoundFileReads4096ByteSectors() throws {
        let big = (0..<20000).map { UInt8(truncatingIfNeeded: $0 &* 13) }
        let small = (0..<300).map { UInt8(truncatingIfNeeded: $0) }
        let data = DgnV8TestCompound.build([("/A/B", big), ("/A/C", small), ("/D", [9])], sectorShift: 12)
        let file = try DgnCompoundFile(data: data)
        let readBig = try file.streamBytes("/A/B")
        let readSmall = try file.streamBytes("/A/C")
        let readTiny = try file.streamBytes("/D")
        #expect(readBig == big)
        #expect(readSmall == small)
        #expect(readTiny == [9])
    }

    @Test func compoundFileFollowsTheDifatChain() throws {
        // Hơn 128 sector nên cần hai sector FAT; sector FAT thứ hai chỉ được ghi trong sector DIFAT.
        let big = (0..<80000).map { UInt8(truncatingIfNeeded: $0 &* 31 &+ 1) }
        let data = DgnV8TestCompound.build([("/X", big), ("/Y", [1, 2])], forceDifat: true)
        let file = try DgnCompoundFile(data: data)
        let readBig = try file.streamBytes("/X")
        #expect(readBig == big)
        let readY = try file.streamBytes("/Y")
        #expect(readY == [1, 2])
    }

    @Test func compoundFileRejectsGarbageAndLoops() throws {
        #expect(throws: DgnCompoundFile.ReadError.notCompoundFile) { try DgnCompoundFile(data: Data(repeating: 0, count: 1024)) }
        #expect(!DgnCompoundFile.isCompoundFile(Data([0x08, 0x09, 0xFE, 0x02])))
        // Chuỗi sector của thư mục tự trỏ vào chính nó.
        var bytes = [UInt8](DgnV8TestCompound.build([("/X", Array(repeating: 1, count: 5000))]))
        let firstDirectory = Int(DgnCompoundFile.u32(bytes, 48))
        let fatSector = Int(DgnCompoundFile.u32(bytes, 76))
        let slot = 512 * (fatSector + 1) + 4 * firstDirectory
        bytes.replaceSubrange(slot..<(slot + 4), with: DgnV8TestBytes.u32(UInt32(firstDirectory)))
        #expect(throws: DgnCompoundFile.ReadError.self) { try DgnCompoundFile(data: Data(bytes)) }
    }

    // MARK: - Bản vẽ V8

    @Test func signatureAndNonDrawings() throws {
        let drawing = DgnV8TestFile().build()
        #expect(DgnV8Reader.isV8(drawing))
        #expect(!DgnV8Reader.isV8(Data([0x08, 0x09, 0xFE, 0x02, 0, 0, 0, 0])))
        #expect(throws: DgnReadError.notDgn) { try DgnV8Reader.read(data: Data("khong phai dgn".utf8)) }
        // File OLE2 khác (như .xls) không có luồng Dgn~H.
        let workbook = DgnV8TestCompound.build([("/Workbook", [1, 2, 3, 4])])
        #expect(throws: DgnReadError.notDgn) { try DgnV8Reader.read(data: workbook) }
        // Luồng phần tử hỏng zlib.
        var broken = DgnV8TestFile()
        broken.rawGraphics = [Array(repeating: 0, count: 16) + [0x78, 0x5E, 1, 2, 3, 4, 5]]
        #expect(throws: DgnReadError.self) { try DgnV8Reader.read(data: broken.build()) }
    }

    @Test func convertsUnitsAndGlobalOriginToMeters() throws {
        // Hai kiểu đơn vị gặp trên bản đồ thật: 1000 UOR/m gốc (-500 km, -1000 km) và 100 UOR/m gốc 0.
        var thousand = DgnV8TestFile(uorPerMeter: 1000, origin: (-5e8, -1e9))
        thousand.graphics = [DgnV8TestElement.line(level: 10, from: (-65_747_245, 1_344_092_532), to: (-65_747_267, 1_344_092_221))]
        let first = try DgnV8Reader.read(data: thousand.build())
        #expect(first.version == 8)
        let line = try #require(first.elements.first)
        guard case .polyline(let points) = line.geometry else { Issue.record("cần polyline"); return }
        #expect(abs(points[0].x - 434_252.755) < 1e-6)
        #expect(abs(points[0].y - 2_344_092.532) < 1e-6)
        #expect(abs(points[1].y - 2_344_092.221) < 1e-6)

        var hundred = DgnV8TestFile(uorPerMeter: 100, origin: (0, 0))
        hundred.graphics = [DgnV8TestElement.line(level: 10, from: (43_439_000, 234_779_400), to: (43_439_100, 234_779_400))]
        let second = try DgnV8Reader.read(data: hundred.build())
        guard case .polyline(let cm) = second.elements[0].geometry else { Issue.record("cần polyline"); return }
        #expect(cm == [MapPoint(434_390, 2_347_794), MapPoint(434_391, 2_347_794)])
        #expect(second.bounds == MapRect(minX: 434_390, minY: 2_347_794, maxX: 434_391, maxY: 2_347_794))
    }

    @Test func decodesLinesShapesArcsAndSymbology() throws {
        var file = DgnV8TestFile(uorPerMeter: 1000, origin: (0, 0))
        file.graphics = [
            DgnV8TestElement.line(level: 10, from: (1000, 2000), to: (3000, 2000), color: 3, weight: 2, style: 1, group: 7),
            DgnV8TestElement.line(level: 10, from: (5000, 5000), to: (5000, 5000)),
            DgnV8TestElement.points(type: 4, level: 11, [(0, 0), (1000, 0), (1000, 1000)]),
            DgnV8TestElement.points(type: 6, level: 11, [(0, 0), (2000, 0), (2000, 2000), (0, 0)]),
            DgnV8TestElement.ellipse(level: 12, center: (10_000, 10_000), a: 2000, b: 1000, rotation: .pi / 2),
            DgnV8TestElement.arc(level: 12, center: (0, 0), radius: 1000, start: 0, sweep: .pi / 2),
            DgnV8TestElement.arc(level: 12, center: (0, 0), radius: 1000, start: .pi, sweep: -.pi / 2),
            // Màu theo level, màu mở rộng, kiểu nét riêng, độ dày theo level.
            DgnV8TestElement.line(level: 20, from: (0, 0), to: (1, 1), color: 0xFFFF_FFFF, weight: 0xFFFF_FFFF, style: 0x7FFF_FFFF),
            DgnV8TestElement.line(level: 20, from: (0, 0), to: (1, 1), color: 0x1F9, style: -46),
            // Phần tử ẩn và kích thước bị bỏ qua.
            DgnV8TestElement.line(level: 10, from: (0, 0), to: (9, 9), props: 0x0680),
            DgnV8TestElement.graphic(type: 33, level: 10, body: Array(repeating: 0, count: 40)),
        ]
        let (drawing, report) = try DgnV8Reader.readDetailed(data: file.build())
        let e = drawing.elements
        #expect(e.count == 9)
        #expect(report.skipped["ẩn"] == 1)
        #expect(report.skipped["loại 33"] == 1)

        #expect(e[0] == DgnElement(type: 3, level: 10, color: 3, weight: 2, style: 1,
                                   geometry: .polyline([MapPoint(1, 2), MapPoint(3, 2)]), group: 7))
        #expect(e[1].geometry == .point(MapPoint(5, 5)))
        #expect(e[2].geometry == .polyline([MapPoint(0, 0), MapPoint(1, 0), MapPoint(1, 1)]))
        // Shape: vòng kín không lặp điểm đầu ở cuối.
        #expect(e[3].type == 6)
        #expect(e[3].geometry == .polygon([MapPoint(0, 0), MapPoint(2, 0), MapPoint(2, 2)]))

        // Elip xoay 90°: bán trục dài nằm dọc; mọi điểm nằm trên elip, dây cung lệch không quá 1 cm.
        guard case .polygon(let ring) = e[4].geometry else { Issue.record("elip phải là polygon"); return }
        #expect(e[4].type == 15)
        let ringBox = MapRect(points: ring)
        #expect(abs(ringBox.width - 2) < 0.011 && abs(ringBox.height - 4) < 0.011)
        for point in ring {
            let u = (point.y - 10) / 2, v = (point.x - 10) / 1
            #expect(abs(u * u + v * v - 1) < 1e-9)
        }
        #expect(ring.count >= 8 && ring.first != ring.last)

        guard case .polyline(let ccw) = e[5].geometry, case .polyline(let cw) = e[6].geometry else {
            Issue.record("cung phải là polyline")
            return
        }
        #expect(ccw.first!.distance(to: MapPoint(1, 0)) < 1e-9)
        #expect(ccw.last!.distance(to: MapPoint(0, 1)) < 1e-9)
        #expect(ccw.allSatisfy { abs($0.distance(to: MapPoint(0, 0)) - 1) < 1e-9 && $0.x >= -1e-9 && $0.y >= -1e-9 })
        // Quét âm: từ 180° đi theo chiều kim đồng hồ lên 90°.
        #expect(cw.first!.distance(to: MapPoint(-1, 0)) < 1e-9)
        #expect(cw.last!.distance(to: MapPoint(0, 1)) < 1e-9)
        #expect(cw.allSatisfy { $0.x <= 1e-9 && $0.y >= -1e-9 })
        // Sagitta của mỗi dây cung không quá 1 cm.
        let step = ccw[0].distance(to: ccw[1])
        #expect(1 - sqrt(1 - step * step / 4) <= 0.0100001)

        // Level 20 có màu 5 trong bảng level; màu mở rộng lấy 8 bit thấp; kiểu nét riêng và "theo level" quy về 0.
        #expect(e[7].color == 5 && e[7].weight == 0 && e[7].style == 0)
        #expect(e[8].color == 0xF9 && e[8].style == 0)
        #expect(drawing.colorTable?.count == 256)
        #expect(drawing.colorTable?[0] == 0xFFFFFF && drawing.colorTable?[3] == 0xFF0000 && drawing.colorTable?[255] == 0x9E9E9E)
    }

    @Test func decodesTextInEveryEncoding() throws {
        var file = DgnV8TestFile(uorPerMeter: 1000, origin: (-5e8, -1e9))
        let tcvn: [UInt8] = [0x54, 0xB8, 0x6E, 0x67]
        file.graphics = [
            DgnV8TestElement.text(level: 13, origin: (-5e8 + 1500, -1e9 + 2500), bytes: tcvn, height: 1.5, width: 1.25, rotation: 0.25,
                        justification: 7, font: 150),
            DgnV8TestElement.text(level: 13, origin: (-5e8, -1e9), bytes: [0xFF, 0xFE, 0x01, 0x00, 0x31, 0x30, 0xC0], height: 1, width: 1),
            DgnV8TestElement.text(level: 13, origin: (-5e8, -1e9), bytes: [0xFF, 0xFE] + Array("Đất".utf16).flatMap { [UInt8($0 & 0xFF), UInt8($0 >> 8)] },
                        height: 1, width: 1),
        ]
        let drawing = try DgnV8Reader.read(data: file.build())
        #expect(drawing.elements.count == 3)
        guard case .text(let plain) = drawing.elements[0].geometry else { Issue.record("cần chữ"); return }
        #expect(drawing.elements[0].type == 17 && drawing.elements[0].level == 13)
        #expect(plain.bytes == tcvn && plain.unicode == nil)
        #expect(plain.origin == MapPoint(1.5, 2.5))
        #expect(abs(plain.height - 1.5) < 1e-9 && abs(plain.width - 1.25) < 1e-9)
        #expect(plain.rotation == 0.25 && plain.justification == 7 && plain.font == 150)
        guard case .text(let latin) = drawing.elements[1].geometry, case .text(let wide) = drawing.elements[2].geometry else {
            Issue.record("cần chữ")
            return
        }
        #expect(latin.unicode == "10À")
        #expect(latin.bytes.prefix(2) == [0xFF, 0xFE])
        #expect(wide.unicode == "Đất")
    }

    @Test func expandsCellsComplexesTextNodesAndSharedCells() throws {
        var file = DgnV8TestFile(uorPerMeter: 1000, origin: (0, 0))
        // Định nghĩa shared cell "MOC": một line từ (-1000, 0) tới (1000, 0) quanh gốc (0, 0).
        file.sharedCells = [("MOC", [DgnV8TestElement.line(level: 4, from: (-1000, 0), to: (1000, 0), component: true)])]
        let cell = DgnV8TestElement.cell(name: "NHA", total: 3)
        file.graphics = [
            // Complex chain: line rồi cung nối tiếp.
            DgnV8TestElement.complex(type: 12, level: 10, children: 2),
            DgnV8TestElement.line(level: 10, from: (0, 0), to: (1000, 0), component: true),
            DgnV8TestElement.arc(level: 10, center: (1000, 1000), radius: 1000, start: -.pi / 2, sweep: .pi / 2, component: true),
            // Complex shape từ hai line string.
            DgnV8TestElement.complex(type: 14, level: 11, children: 2),
            DgnV8TestElement.points(type: 4, level: 11, [(0, 0), (4000, 0), (4000, 4000)], component: true),
            DgnV8TestElement.points(type: 4, level: 11, [(4000, 4000), (0, 4000), (0, 0)], component: true),
            // Text node hai dòng.
            DgnV8TestElement.textNode(children: 2),
            DgnV8TestElement.text(level: 13, origin: (0, 0), bytes: Array("12".utf8), height: 1, width: 1, component: true),
            DgnV8TestElement.text(level: 13, origin: (0, -1500), bytes: Array("LUC".utf8), height: 1, width: 1, component: true),
            // Cell "NHA": một shape và một cell con "CUA" (một line) — tổng 3 phần tử con.
            cell,
            DgnV8TestElement.points(type: 6, level: 7, [(0, 0), (1000, 0), (1000, 1000)], component: true, color: 0xFFFF_FFFE),
            DgnV8TestElement.cell(name: "CUA", total: 1, component: true),
            DgnV8TestElement.line(level: 7, from: (0, 0), to: (500, 0), component: true),
            // Shared cell xoay 90°, phóng 2 lần, đặt ở (10 m, 20 m).
            DgnV8TestElement.sharedCell(name: "MOC", origin: (10_000, 20_000), scale: 2, rotation: .pi / 2, level: 4),
            DgnV8TestElement.sharedCell(name: "KHONG_CO", origin: (0, 0), scale: 1, rotation: 0, level: 4),
        ]
        // Chia hai luồng: cell "NHA" nằm vắt qua ranh giới luồng $1/$2.
        file.splitGraphicsAt = 11
        let (drawing, report) = try DgnV8Reader.readDetailed(data: file.build())
        let e = drawing.elements
        #expect(e.map(\.type) == [12, 14, 17, 17, 6, 3, 3])
        #expect(report.skipped["shared cell thiếu định nghĩa"] == 1)

        guard case .polyline(let chain) = e[0].geometry else { Issue.record("chain phải là polyline"); return }
        #expect(chain.first == MapPoint(0, 0))
        #expect(chain.last!.distance(to: MapPoint(2, 1)) < 1e-9)
        #expect(chain.filter { $0 == MapPoint(1, 0) }.count == 1)
        #expect(e[1].geometry == .polygon([MapPoint(0, 0), MapPoint(4, 0), MapPoint(4, 4), MapPoint(0, 4)]))

        guard case .text(let first) = e[2].geometry, case .text(let second) = e[3].geometry else { Issue.record("cần chữ"); return }
        #expect(first.bytes == Array("12".utf8) && second.bytes == Array("LUC".utf8))
        #expect(second.origin == MapPoint(0, -1.5))
        #expect(e[2].cell == nil)

        // Thành phần cell mang tên cell gần nhất; màu "theo cell" lấy màu của đầu cell (6).
        #expect(e[4].cell == "NHA" && e[4].color == 6)
        #expect(e[5].cell == "CUA")

        // Shared cell: (-1, 0)…(1, 0) quay 90° phóng 2 → (10, 18)…(10, 22).
        #expect(e[6].cell == "MOC" && e[6].level == 4)
        guard case .polyline(let placed) = e[6].geometry else { Issue.record("cần polyline"); return }
        #expect(placed[0].distance(to: MapPoint(10, 18)) < 1e-9)
        #expect(placed[1].distance(to: MapPoint(10, 22)) < 1e-9)
    }

    @Test func stopsOnSelfContainingSharedCellsAndBrokenElements() throws {
        var file = DgnV8TestFile()
        let selfInstance = DgnV8TestElement.graphic(type: 35, level: 4, body: DgnV8TestElement.sharedBody(count: 0, origin: (0, 0), scale: 1, rotation: 0),
                                                    component: true, linkages: DgnV8TestElement.name("VONG"))
        file.sharedCells = [("VONG", [DgnV8TestElement.line(level: 4, from: (0, 0), to: (1000, 0), component: true), selfInstance])]
        file.graphics = [DgnV8TestElement.sharedCell(name: "VONG", origin: (0, 0), scale: 1, rotation: 0, level: 4)]
        let (drawing, report) = try DgnV8Reader.readDetailed(data: file.build())
        #expect(drawing.elements.count == 1)
        #expect(report.skipped["shared cell tự chứa"] == 1)

        // Phần tử khai dài hơn cả luồng.
        var line = DgnV8TestElement.line(level: 10, from: (0, 0), to: (1, 1))
        line.replaceSubrange(8..<12, with: DgnV8TestBytes.u32(5000))
        var broken = DgnV8TestFile()
        broken.graphics = [line]
        #expect(throws: DgnReadError.self) { try DgnV8Reader.read(data: broken.build()) }
    }

    @Test func hidesLevelsSwitchedOffInEveryOpenView() throws {
        var file = DgnV8TestFile()
        file.levels = [(10, 10, "Level 10", 0), (11, 11, "Level 11", 0), (20, 20, "Level 20", 0), (30, 30, "Level 30", 0),
                       (65, 64, "10", 0), (70, 69, "NHA", 0)]
        var twoBit = [UInt8](repeating: 1, count: 80)
        for id in [11, 30, 65, 70] { twoBit[id] = 0 }
        twoBit[10] = 2
        file.views = [
            // View 1 mở, mặt nạ 64 bit kiểu V7: tắt 11, 20, 30 (mã trên 64 không có trong mặt nạ → coi như bật).
            .init(index: 0, isOpen: true, mask64: DgnV8TestFile.mask(off: [11, 20, 30]), twoBit: nil),
            // View 2 mở, mặt nạ 2 bit: 20 bật nên không ẩn; 11 và 30 tắt ở cả hai view.
            .init(index: 1, isOpen: true, mask64: nil, twoBit: twoBit),
            // View 3 đóng: tắt hết nhưng không tính.
            .init(index: 2, isOpen: false, mask64: 0, twoBit: nil),
        ]
        let drawing = try DgnV8Reader.read(data: file.build())
        #expect(drawing.hiddenLevels == [11, 30])

        // Một view mở dùng mặt nạ 2 bit: mã 70 (số 69) tắt → ẩn; mã 65 (tên "10") tắt nhưng mã 10 bật → số 10 vẫn hiện.
        file.views = [.init(index: 0, isOpen: true, mask64: nil, twoBit: twoBit), .init(index: 1, isOpen: false, mask64: 0, twoBit: nil)]
        let second = try DgnV8Reader.read(data: file.build())
        #expect(second.hiddenLevels == [11, 30, 69])

        // Không view nào mở: xét view 1.
        file.views = [.init(index: 0, isOpen: false, mask64: DgnV8TestFile.mask(off: [11]), twoBit: nil),
                      .init(index: 1, isOpen: false, mask64: DgnV8TestFile.mask(off: [20]), twoBit: nil)]
        let third = try DgnV8Reader.read(data: file.build())
        #expect(third.hiddenLevels == [11])

        // File không lưu view: không ẩn level nào.
        file.views = []
        let fourth = try DgnV8Reader.read(data: file.build())
        #expect(fourth.hiddenLevels.isEmpty)
    }

    @Test func mapsLevelIdsToLevelNumbersAndNames() throws {
        var file = DgnV8TestFile()
        // Mã nội bộ 65 có số 64 nhưng tên "10" (level nhập từ DWG) → quy về 10; mã 70 tên "NHA" số 69 giữ 69;
        // mã 64 "Default" là level 0.
        file.levels = [(10, 10, "Level 10", 0), (64, 0, "Default", 0), (65, 64, "10", 0), (70, 69, "NHA", 0), (20, 20, "Level 20", 5)]
        file.graphics = [
            DgnV8TestElement.line(level: 65, from: (0, 0), to: (1, 0)),
            DgnV8TestElement.line(level: 70, from: (0, 0), to: (1, 0)),
            DgnV8TestElement.line(level: 64, from: (0, 0), to: (1, 0)),
            DgnV8TestElement.line(level: 33, from: (0, 0), to: (1, 0)),
        ]
        let drawing = try DgnV8Reader.read(data: file.build())
        #expect(drawing.elements.map(\.level) == [10, 69, 0, 33])
        #expect(drawing.levelNames[10] == "Level 10")
        #expect(drawing.levelNames[69] == "NHA")
        #expect(drawing.levelNames[0] == "Default")
    }

    // MARK: - Dữ liệu thật

    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_ROOT"] != nil))
    func readsEveryRealV8Sheet() throws {
        let root = URL(fileURLWithPath: ProcessInfo.processInfo.environment["SMARTDOC_MAP_ROOT"]!)
        let walker = FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil)
        var files = 0, failures = 0, elements = 0, outside = 0, empty = 0, withHidden = 0
        var seconds = 0.0
        while let url = walker?.nextObject() as? URL {
            guard url.pathExtension.lowercased() == "dgn", let data = try? Data(contentsOf: url), DgnV8Reader.isV8(data) else { continue }
            files += 1
            let start = Date()
            do {
                let drawing = try DgnV8Reader.read(data: data)
                seconds = max(seconds, Date().timeIntervalSince(start))
                elements += drawing.elements.count
                if drawing.elements.isEmpty { empty += 1 }
                if !drawing.hiddenLevels.isEmpty { withHidden += 1 }
                for element in drawing.elements {
                    let point: MapPoint
                    switch element.geometry {
                    case .polyline(let points), .polygon(let points): point = points[0]
                    case .point(let p): point = p
                    case .text(let text): point = text.origin
                    }
                    // VN-2000 vùng Bắc Ninh.
                    if !(300_000...700_000).contains(point.x) || !(2_200_000...2_500_000).contains(point.y) { outside += 1 }
                }
            } catch {
                failures += 1
            }
        }
        print("DgnV8 thật: \(files) file, \(failures) lỗi, \(elements) phần tử, \(outside) ngoài vùng, \(withHidden) tờ có level tắt, tờ chậm nhất \(seconds) s")
        #expect(files > 0)
        #expect(failures == 0)
        #expect(empty == 0)
        #expect(Double(outside) < Double(elements) * 0.001)
    }
}

// MARK: - Dựng file tổng hợp

private enum DgnV8TestBytes {
    static func u16(_ v: UInt16) -> [UInt8] { [UInt8(v & 0xFF), UInt8(v >> 8)] }
    static func u32(_ v: UInt32) -> [UInt8] { (0..<4).map { UInt8(truncatingIfNeeded: v >> (8 * $0)) } }
    static func i32(_ v: Int32) -> [UInt8] { u32(UInt32(bitPattern: v)) }
    static func u64(_ v: UInt64) -> [UInt8] { (0..<8).map { UInt8(truncatingIfNeeded: v >> (8 * $0)) } }
    static func f64(_ v: Double) -> [UInt8] { u64(v.bitPattern) }

    static func deflated(_ raw: [UInt8]) -> [UInt8] {
        var size = compressBound(uLong(raw.count))
        var out = [UInt8](repeating: 0, count: Int(size))
        let status = out.withUnsafeMutableBufferPointer { target in
            raw.withUnsafeBufferPointer { source in compress2(target.baseAddress, &size, source.baseAddress, uLong(raw.count), 6) }
        }
        precondition(status == Z_OK)
        return Array(out[0..<Int(size)])
    }
}

/// Ghi file ghép OLE2 tối giản: thư mục suy từ đường dẫn, luồng dưới 4096 byte vào mini stream.
private enum DgnV8TestCompound {
    static func build(_ streams: [(String, [UInt8])], sectorShift: Int = 9, forceDifat: Bool = false) -> Data {
        let sectorSize = 1 << sectorShift
        final class Node {
            var name: String; var isStream: Bool; var data: [UInt8] = []; var children: [Node] = []; var index = 0
            var start: UInt32 = 0xFFFF_FFFE
            init(_ name: String, _ isStream: Bool) { self.name = name; self.isStream = isStream }
        }
        let root = Node("Root Entry", false)
        for (path, data) in streams {
            var node = root
            let parts = path.split(separator: "/").map(String.init)
            for (i, part) in parts.enumerated() {
                let last = i == parts.count - 1
                if let existing = node.children.first(where: { $0.name == part }) {
                    node = existing
                } else {
                    let child = Node(part, last)
                    node.children.append(child)
                    node = child
                }
                if last { node.data = data }
            }
        }
        var nodes: [Node] = []
        func number(_ node: Node) { node.index = nodes.count; nodes.append(node); node.children.forEach(number) }
        number(root)

        // Mini stream cho luồng nhỏ.
        var mini: [UInt8] = []
        var miniFat: [UInt32] = []
        for node in nodes where node.isStream && !node.data.isEmpty && node.data.count < 4096 {
            node.start = UInt32(mini.count / 64)
            let count = (node.data.count + 63) / 64
            for k in 0..<count { miniFat.append(k == count - 1 ? 0xFFFF_FFFE : UInt32(mini.count / 64 + k + 1)) }
            mini += node.data + [UInt8](repeating: 0, count: count * 64 - node.data.count)
        }
        func sectors(_ n: Int) -> Int { (n + sectorSize - 1) / sectorSize }
        let directoryBytes = nodes.count * 128
        let directorySectors = sectors(directoryBytes)
        let miniFatSectors = sectors(miniFat.count * 4)
        let miniSectors = sectors(mini.count)
        let bigNodes = nodes.filter { $0.isStream && $0.data.count >= 4096 }
        let bigSectors = bigNodes.map { sectors($0.data.count) }.reduce(0, +)
        let content = directorySectors + miniFatSectors + miniSectors + bigSectors
        let difatSectors = forceDifat ? 1 : 0
        var fatSectors = 1
        while fatSectors * sectorSize / 4 < content + fatSectors + difatSectors { fatSectors += 1 }
        precondition(!forceDifat || fatSectors >= 2, "cần ít nhất hai sector FAT để thử DIFAT")
        let total = fatSectors + difatSectors + content
        var fat = [UInt32](repeating: 0xFFFF_FFFF, count: fatSectors * sectorSize / 4)
        for k in 0..<fatSectors { fat[k] = 0xFFFF_FFFD }
        if forceDifat { fat[fatSectors] = 0xFFFF_FFFC }
        var next = fatSectors + difatSectors
        func allocate(_ count: Int) -> UInt32 {
            guard count > 0 else { return 0xFFFF_FFFE }
            let start = next
            for k in 0..<count { fat[start + k] = k == count - 1 ? 0xFFFF_FFFE : UInt32(start + k + 1) }
            next += count
            return UInt32(start)
        }
        let directoryStart = allocate(directorySectors)
        let miniFatStart = allocate(miniFatSectors)
        let miniStart = allocate(miniSectors)
        for node in bigNodes { node.start = allocate(sectors(node.data.count)) }
        precondition(next == total)

        var file = [UInt8](repeating: 0, count: sectorSize * (total + 1))
        func put(_ bytes: [UInt8], at offset: Int) { file.replaceSubrange(offset..<(offset + bytes.count), with: bytes) }
        func sectorOffset(_ s: Int) -> Int { (s + 1) * sectorSize }
        put(DgnCompoundFile.signature, at: 0)
        put(DgnV8TestBytes.u16(0x3E), at: 24)
        put(DgnV8TestBytes.u16(sectorShift == 12 ? 4 : 3), at: 26)
        put(DgnV8TestBytes.u16(0xFFFE), at: 28)
        put(DgnV8TestBytes.u16(UInt16(sectorShift)), at: 30)
        put(DgnV8TestBytes.u16(6), at: 32)
        put(DgnV8TestBytes.u32(sectorShift == 12 ? UInt32(directorySectors) : 0), at: 40)
        put(DgnV8TestBytes.u32(UInt32(fatSectors)), at: 44)
        put(DgnV8TestBytes.u32(directoryStart), at: 48)
        put(DgnV8TestBytes.u32(4096), at: 56)
        put(DgnV8TestBytes.u32(miniFat.isEmpty ? 0xFFFF_FFFE : miniFatStart), at: 60)
        put(DgnV8TestBytes.u32(UInt32(miniFatSectors)), at: 64)
        put(DgnV8TestBytes.u32(forceDifat ? UInt32(fatSectors) : 0xFFFF_FFFE), at: 68)
        put(DgnV8TestBytes.u32(UInt32(difatSectors)), at: 72)
        for slot in 0..<109 {
            let value: UInt32 = slot < fatSectors && (!forceDifat || slot == 0) ? UInt32(slot) : 0xFFFF_FFFF
            put(DgnV8TestBytes.u32(value), at: 76 + 4 * slot)
        }
        if forceDifat {
            var difat = [UInt32](repeating: 0xFFFF_FFFF, count: sectorSize / 4)
            for k in 1..<fatSectors { difat[k - 1] = UInt32(k) }
            difat[sectorSize / 4 - 1] = 0xFFFF_FFFE
            put(difat.flatMap(DgnV8TestBytes.u32), at: sectorOffset(fatSectors))
        }
        put(fat.flatMap(DgnV8TestBytes.u32), at: sectorOffset(0))

        var directory = [UInt8](repeating: 0, count: directorySectors * sectorSize)
        for node in nodes {
            var entry = [UInt8](repeating: 0, count: 128)
            let units = Array(node.name.utf16)
            for (k, unit) in units.enumerated() { entry.replaceSubrange((2 * k)..<(2 * k + 2), with: DgnV8TestBytes.u16(unit)) }
            entry.replaceSubrange(64..<66, with: DgnV8TestBytes.u16(UInt16((units.count + 1) * 2)))
            entry[66] = node === root ? 5 : (node.isStream ? 2 : 1)
            entry[67] = 1
            // Anh em nối qua con phải; con đầu tiên là nút con của thư mục.
            entry.replaceSubrange(68..<72, with: DgnV8TestBytes.u32(0xFFFF_FFFF))
            entry.replaceSubrange(72..<76, with: DgnV8TestBytes.u32(0xFFFF_FFFF))
            entry.replaceSubrange(76..<80, with: DgnV8TestBytes.u32(node.children.first.map { UInt32($0.index) } ?? 0xFFFF_FFFF))
            let start: UInt32 = node === root ? (mini.isEmpty ? 0xFFFF_FFFE : miniStart) : (node.isStream ? node.start : 0)
            entry.replaceSubrange(116..<120, with: DgnV8TestBytes.u32(start))
            let size = node === root ? mini.count : (node.isStream ? node.data.count : 0)
            entry.replaceSubrange(120..<128, with: DgnV8TestBytes.u64(UInt64(size)))
            directory.replaceSubrange((node.index * 128)..<(node.index * 128 + 128), with: entry)
        }
        for node in nodes {
            for (k, child) in node.children.enumerated() where k + 1 < node.children.count {
                let slot = child.index * 128 + 72
                directory.replaceSubrange(slot..<(slot + 4), with: DgnV8TestBytes.u32(UInt32(node.children[k + 1].index)))
            }
        }
        for k in 0..<directorySectors {
            put(Array(directory[(k * sectorSize)..<((k + 1) * sectorSize)]), at: sectorOffset(Int(directoryStart) + k))
        }
        if !miniFat.isEmpty {
            var raw = miniFat.flatMap(DgnV8TestBytes.u32)
            raw += [UInt8](repeating: 0xFF, count: miniFatSectors * sectorSize - raw.count)
            for k in 0..<miniFatSectors { put(Array(raw[(k * sectorSize)..<((k + 1) * sectorSize)]), at: sectorOffset(Int(miniFatStart) + k)) }
        }
        for k in 0..<miniSectors {
            let chunk = Array(mini[(k * sectorSize)..<min(mini.count, (k + 1) * sectorSize)])
            put(chunk, at: sectorOffset(Int(miniStart) + k))
        }
        for node in bigNodes {
            for k in 0..<sectors(node.data.count) {
                let chunk = Array(node.data[(k * sectorSize)..<min(node.data.count, (k + 1) * sectorSize)])
                put(chunk, at: sectorOffset(Int(node.start) + k))
            }
        }
        return Data(file)
    }
}

/// Phần tử V8 tổng hợp theo bố cục đã giải mã (xem `DgnV8Format`). Toạ độ tính bằng UOR.
private enum DgnV8TestElement {
    /// Phần tử hoàn chỉnh từ phần thân (sau 36 byte đầu) và linkage.
    static func element(type: UInt8, flags: UInt16, level: UInt32, payload: [UInt8], linkages: [UInt8] = []) -> [UInt8] {
        var fixed = payload
        if fixed.count % 2 == 1 { fixed.append(0) }
        let linkageStart = 36 + fixed.count
        var total = linkageStart + linkages.count
        if total % 2 == 1 { total += 1 }
        var out: [UInt8] = DgnV8TestBytes.u32(0) + [type, 0] + DgnV8TestBytes.u16(flags)
        out += DgnV8TestBytes.u32(UInt32((total - 4) / 2)) + DgnV8TestBytes.u32(UInt32((linkageStart - 4) / 2)) + DgnV8TestBytes.u32(level)
        out += DgnV8TestBytes.u64(0x1000) + DgnV8TestBytes.f64(1.7e12)
        out += fixed + linkages
        out += [UInt8](repeating: 0, count: total - out.count)
        return out
    }

    /// Phần tử đồ hoạ: phần hiển thị và khung bao (để 0) rồi thân từ +108.
    static func graphic(type: UInt8, level: UInt32, body: [UInt8], component: Bool = false, hasChildren: Bool = false,
                        color: UInt32 = 0, weight: UInt32 = 0, style: Int32 = 0, group: UInt32 = 0, props: UInt16 = 0x0600,
                        linkages: [UInt8] = []) -> [UInt8] {
        var flags: UInt16 = 0x1000
        if component { flags |= 0x4000 }
        if hasChildren { flags |= 0x2000 }
        var display = DgnV8TestBytes.u32(group) + DgnV8TestBytes.u16(0) + DgnV8TestBytes.u16(0x8000) + DgnV8TestBytes.u16(props) + DgnV8TestBytes.u16(0)
        display += DgnV8TestBytes.i32(style) + DgnV8TestBytes.u32(weight) + DgnV8TestBytes.u32(color) + [UInt8](repeating: 0, count: 48)
        return element(type: type, flags: flags, level: level, payload: display + body, linkages: linkages)
    }

    static func name(_ text: String) -> [UInt8] {
        let bytes = Array(text.utf8)
        let total = (12 + bytes.count + 7) / 8 * 8
        var out = DgnV8TestBytes.u16(0x1000 | UInt16(total / 2 - 1)) + DgnV8TestBytes.u16(0x56D2) + DgnV8TestBytes.u32(1) + DgnV8TestBytes.u32(UInt32(bytes.count)) + bytes
        out += [UInt8](repeating: 0, count: total - out.count)
        return out
    }

    static func line(level: UInt32, from a: (Double, Double), to b: (Double, Double), component: Bool = false, color: UInt32 = 0,
                     weight: UInt32 = 0, style: Int32 = 0, group: UInt32 = 0, props: UInt16 = 0x0600) -> [UInt8] {
        graphic(type: 3, level: level, body: [a.0, a.1, b.0, b.1].flatMap(DgnV8TestBytes.f64), component: component, color: color,
                weight: weight, style: style, group: group, props: props)
    }

    static func points(type: UInt8, level: UInt32, _ points: [(Double, Double)], component: Bool = false, color: UInt32 = 0) -> [UInt8] {
        let body = DgnV8TestBytes.u32(UInt32(points.count)) + DgnV8TestBytes.u32(0) + points.flatMap { DgnV8TestBytes.f64($0.0) + DgnV8TestBytes.f64($0.1) }
        return graphic(type: type, level: level, body: body, component: component, color: color)
    }

    static func ellipse(level: UInt32, center: (Double, Double), a: Double, b: Double, rotation: Double) -> [UInt8] {
        graphic(type: 15, level: level, body: [a, b, rotation, center.0, center.1].flatMap(DgnV8TestBytes.f64))
    }

    static func arc(level: UInt32, center: (Double, Double), radius: Double, start: Double, sweep: Double, component: Bool = false) -> [UInt8] {
        graphic(type: 16, level: level, body: [start, sweep, radius, radius, 0, center.0, center.1].flatMap(DgnV8TestBytes.f64), component: component)
    }

    /// Chữ: chiều cao/rộng tính bằng mét ở 1000 UOR/m (hệ số lưu = mét · 1000 · 1000 / 6).
    static func text(level: UInt32, origin: (Double, Double), bytes: [UInt8], height: Double, width: Double, rotation: Double = 0,
                     justification: UInt8 = 2, font: UInt32 = 0, component: Bool = false) -> [UInt8] {
        var body = DgnV8TestBytes.u32(font) + [justification, 0] + DgnV8TestBytes.u16(UInt16(bytes.count))
        body += [width * 1e6 / 6, height * 1e6 / 6, 0, 0, rotation, origin.0, origin.1].flatMap(DgnV8TestBytes.f64)
        body += DgnV8TestBytes.u16(0) + bytes
        return graphic(type: 17, level: level, body: body, component: component)
    }

    static func textNode(children: Int) -> [UInt8] {
        var body = DgnV8TestBytes.u32(UInt32(children)) + DgnV8TestBytes.u32(1) + DgnV8TestBytes.u32(0) + [255, 0] + DgnV8TestBytes.u16(2)
        body += [1500, 1e6 / 6, 1e6 / 6, 0, 0, 0].flatMap(DgnV8TestBytes.f64)
        return graphic(type: 7, level: 13, body: body, hasChildren: true)
    }

    static func complex(type: UInt8, level: UInt32, children: Int) -> [UInt8] {
        graphic(type: type, level: level, body: DgnV8TestBytes.u32(UInt32(children)) + DgnV8TestBytes.u32(0), hasChildren: true)
    }

    static func cell(name: String, total: Int, component: Bool = false) -> [UInt8] {
        var body = DgnV8TestBytes.u32(UInt32(total)) + DgnV8TestBytes.u32(1)
        body += [-1, -1, 1, 1, 1, 0, 0, 1, 0, 0].flatMap(DgnV8TestBytes.f64)
        return graphic(type: 2, level: 0, body: body, component: component, hasChildren: true, color: 6, linkages: Self.name(name))
    }

    /// Thân chung của định nghĩa (34) và bản đặt (35) shared cell: khung 3D, ma trận 3×3 theo hàng, gốc 3D.
    static func sharedBody(count: Int, origin: (Double, Double), scale: Double, rotation: Double) -> [UInt8] {
        let c = cos(rotation) * scale, s = sin(rotation) * scale
        var body = DgnV8TestBytes.u32(UInt32(count)) + DgnV8TestBytes.u32(0x10000)
        body += [Double](repeating: 0, count: 6).flatMap(DgnV8TestBytes.f64)
        body += [c, -s, 0, s, c, 0, 0, 0, 1].flatMap(DgnV8TestBytes.f64)
        body += [origin.0, origin.1, 0].flatMap(DgnV8TestBytes.f64)
        return body
    }

    static func sharedCell(name: String, origin: (Double, Double), scale: Double, rotation: Double, level: UInt32) -> [UInt8] {
        graphic(type: 35, level: level, body: sharedBody(count: 0, origin: origin, scale: scale, rotation: rotation), linkages: Self.name(name))
    }
}

/// Bản vẽ V8 tổng hợp: luồng Dgn~H, thông số model, từ điển (bảng level, bảng màu, shared cell) và luồng đồ hoạ.
private struct DgnV8TestFile {
    var uorPerMeter = 1000.0
    var origin = (0.0, 0.0)
    var graphics: [[UInt8]] = []
    /// Chia phần tử đồ hoạ thành hai luồng $1/$2 tại chỉ số này.
    var splitGraphicsAt: Int?
    /// Luồng đồ hoạ thô (đã có 16 byte đầu), thay cho `graphics` khi cần thử dữ liệu hỏng.
    var rawGraphics: [[UInt8]]?
    /// (mã nội bộ, số level, tên, màu).
    var levels: [(UInt32, UInt32, String, UInt32)] = [(10, 10, "Level 10", 0), (20, 20, "Level 20", 5)]
    var sharedCells: [(String, [[UInt8]])] = []
    /// View đã lưu (phần tử 98) kèm mặt nạ level (phần tử 99: 64 bit kiểu V7 và/hoặc linkage 2 bit theo mã level).
    struct SavedView {
        var index: UInt32
        var isOpen: Bool
        var mask64: UInt64?
        var twoBit: [UInt8]?
    }
    var views: [SavedView] = []

    /// Mặt nạ 64 bit: bit k là level k + 1, 1 là bật.
    static func mask(off levels: [Int]) -> UInt64 {
        levels.reduce(UInt64.max) { $0 & ~(UInt64(1) << UInt64($1 - 1)) }
    }

    init(uorPerMeter: Double = 1000, origin: (Double, Double) = (0, 0)) {
        self.uorPerMeter = uorPerMeter
        self.origin = origin
    }

    static func stream(_ elements: [[UInt8]]) -> [UInt8] {
        DgnV8TestBytes.u32(UInt32(elements.count)) + DgnV8TestBytes.u32(2) + DgnV8TestBytes.u32(0) + DgnV8TestBytes.u32(0) + DgnV8TestBytes.deflated(elements.flatMap { $0 })
    }

    func build() -> Data {
        // Thông số model: 4096 byte đầu rồi phần tử loại 66 dài 580 byte.
        var model = [UInt8](repeating: 0, count: 580 - 36)
        func set(_ bytes: [UInt8], at offset: Int) { model.replaceSubrange((offset - 36)..<(offset - 36 + bytes.count), with: bytes) }
        set(DgnV8TestBytes.f64(1), at: 84)
        set(DgnV8TestBytes.f64(1), at: 92)
        set(DgnV8TestBytes.f64(uorPerMeter), at: 100)
        set(DgnV8TestBytes.f64(origin.0), at: 116)
        set(DgnV8TestBytes.f64(origin.1), at: 124)
        let header = [UInt8](repeating: 0, count: 4096) + DgnV8TestElement.element(type: 66, flags: 0, level: 0, payload: model)

        // Từ điển: bảng màu, shared cell, bảng level (đầu bảng 96 + các mục 95).
        var dictionary: [[UInt8]] = []
        var palette = DgnV8TestBytes.u16(0) + [0x9E, 0x9E, 0x9E]
        let defaults: [[UInt8]] = [[255, 255, 255], [0, 0, 255], [0, 255, 0], [255, 0, 0], [255, 255, 0], [255, 0, 255], [255, 127, 0]]
        for color in 0..<255 { palette += color < defaults.count ? defaults[color] : [UInt8(color), UInt8(color), UInt8(color)] }
        dictionary.append(DgnV8TestElement.element(type: 5, flags: 0x0400, level: 1, payload: palette))
        for (name, children) in sharedCells {
            dictionary.append(DgnV8TestElement.graphic(type: 34, level: 0, body: DgnV8TestElement.sharedBody(count: children.count, origin: (0, 0), scale: 1, rotation: 0),
                                             hasChildren: true, linkages: DgnV8TestElement.name(name)))
            dictionary += children
        }
        var table = [UInt8](repeating: 0, count: 68 - 36)
        table.replaceSubrange(0..<4, with: DgnV8TestBytes.u32(64))
        dictionary.append(DgnV8TestElement.element(type: 96, flags: 0x2480, level: 1, payload: table))
        // Bảng level của file tham chiếu (mã sở hữu khác 0) phải bị bỏ qua.
        for (id, code, name, color) in levels {
            var entry = [UInt8](repeating: 0, count: 244 - 36)
            entry.replaceSubrange(0..<4, with: DgnV8TestBytes.u32(id))
            entry.replaceSubrange(4..<8, with: DgnV8TestBytes.u32(0xFFFF_FFFF))
            entry.replaceSubrange(24..<28, with: DgnV8TestBytes.u32(color))
            entry.replaceSubrange(60..<64, with: DgnV8TestBytes.u32(code))
            dictionary.append(DgnV8TestElement.element(type: 95, flags: 0x4480, level: 1, payload: entry, linkages: DgnV8TestElement.name(name)))
        }
        var foreign = table
        foreign.replaceSubrange(8..<16, with: DgnV8TestBytes.u64(0x47E04))
        dictionary.append(DgnV8TestElement.element(type: 96, flags: 0x24C0, level: 1, payload: foreign))
        for id in levels.map(\.0) + [33] {
            var entry = [UInt8](repeating: 0, count: 244 - 36)
            entry.replaceSubrange(0..<4, with: DgnV8TestBytes.u32(id))
            entry.replaceSubrange(60..<64, with: DgnV8TestBytes.u32(99))
            dictionary.append(DgnV8TestElement.element(type: 95, flags: 0x4480, level: 1, payload: entry, linkages: DgnV8TestElement.name("ngoai")))
        }

        for saved in views {
            var payload = [UInt8](repeating: 0, count: 272 - 36)
            payload.replaceSubrange((252 - 36)..<(256 - 36), with: DgnV8TestBytes.u32(saved.isOpen ? 0x1_B0D9 : 0xB079))
            payload.replaceSubrange((268 - 36)..<(272 - 36), with: DgnV8TestBytes.u32(saved.index))
            dictionary.append(DgnV8TestElement.element(type: 98, flags: 0x6C40, level: 1, payload: payload))
            var mask = DgnV8TestBytes.u32(0) + DgnV8TestBytes.u32(1) + [UInt8](repeating: 0, count: 8)
            mask += DgnV8TestBytes.u32(saved.mask64 == nil ? 0 : 64) + DgnV8TestBytes.u64(saved.mask64 ?? 0)
            var linkage: [UInt8] = []
            if let values = saved.twoBit {
                var data = [UInt8](repeating: 0, count: (values.count * 2 + 7) / 8)
                for (level, value) in values.enumerated() { data[level / 4] |= (value & 3) << UInt8(2 * (level % 4)) }
                if data.count % 2 == 1 { data.append(0) }
                let total = (20 + data.count + 7) / 8 * 8
                linkage = DgnV8TestBytes.u16(0x1000 | UInt16(total / 2 - 1)) + DgnV8TestBytes.u16(0x5710) + DgnV8TestBytes.u32(0x2_0001)
                linkage += DgnV8TestBytes.u32(2) + DgnV8TestBytes.u32(UInt32(values.count)) + DgnV8TestBytes.u32(UInt32(data.count / 2)) + data
                linkage += [UInt8](repeating: 0, count: total - linkage.count)
            }
            dictionary.append(DgnV8TestElement.element(type: 99, flags: 0x4440, level: 0, payload: mask, linkages: linkage))
        }

        var streams: [(String, [UInt8])] = [
            ("/Dgn~H", [UInt8](repeating: 0, count: 20) + DgnV8TestBytes.deflated([UInt8](repeating: 0, count: 64))),
            ("/Dgn-Md/#000000/Dgn~Mh", DgnV8TestBytes.deflated(header)),
            ("/Dgn^Nm/$1", Self.stream(dictionary)),
        ]
        if let rawGraphics {
            for (k, raw) in rawGraphics.enumerated() { streams.append(("/Dgn-Md/#000000/Dgn^G/$\(k + 1)", raw)) }
        } else if let split = splitGraphicsAt {
            streams.append(("/Dgn-Md/#000000/Dgn^G/$1", Self.stream(Array(graphics[..<split]))))
            streams.append(("/Dgn-Md/#000000/Dgn^G/$2", Self.stream(Array(graphics[split...]))))
            streams.append(("/Dgn-Md/#000000/Dgn^G/$3", Self.stream([]).prefix(16).map { $0 }))
        } else {
            streams.append(("/Dgn-Md/#000000/Dgn^G/$1", Self.stream(graphics)))
        }
        return DgnV8TestCompound.build(streams)
    }
}
