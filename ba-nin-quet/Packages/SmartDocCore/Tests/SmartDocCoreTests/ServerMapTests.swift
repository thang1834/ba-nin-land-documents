import Foundation
import Testing
@testable import SmartDocCore

/// Tờ bản đồ của máy chủ trung tâm (`dien-thoai`, `dien-thoai/to`): đọc, dựng bản vẽ / thửa, kế hoạch tải, tên file, mã ghép.
@Suite struct ServerMapTests {
    /// Một tờ như máy chủ trả: thửa vuông 10 × 10 m có số, đa giác không số, thửa thiếu đỉnh.
    static let sheetJSON = """
    {"to": "25", "nhan": "25 · Nam Giả 5", "bo": "cam_ly", "to_cu": "5", "loi": "", "phien_ban": "abc",
     "thua": [
      {"so_thua": 7, "so_khac": "", "ma_loai_dat": "ONT", "dien_tich": 100.5, "chu": "Nguyễn Văn A", "chu_ban_do": "Ng V A",
       "dia_chi": "Thôn 1", "vn2000": [[438450.0, 2348750.0], [438460.0, 2348750.0], [438460.0, 2348760.0], [438450.0, 2348760.0],
                                       [438450.0, 2348750.0]], "wgs84": []},
      {"so_thua": null, "ma_loai_dat": "", "dien_tich": null, "chu": "",
       "vn2000": [[438470.0, 2348750.0], [438480.0, 2348750.0], [438480.0, 2348760.0]]},
      {"so_thua": 9, "vn2000": [[438490.0, 2348750.0], [438495.0, 2348750.0]]}
     ]}
    """

    @Test func readsSheet() throws {
        let sheet = try ServerMapSheet.read(Data(Self.sheetJSON.utf8))
        #expect(sheet.sheet == "25")
        #expect(sheet.label == "25 · Nam Giả 5")
        #expect(sheet.parcels.count == 2)
        let first = sheet.parcels[0]
        #expect(first.number == 7)
        #expect(first.landUse == "ONT")
        #expect(first.area == 100.5)
        #expect(first.owner == "Nguyễn Văn A")
        #expect(first.mapOwner == "Ng V A")
        // Điểm cuối trùng điểm đầu bị bỏ; trục giữ nguyên: x Đông, y Bắc.
        #expect(first.ring.count == 4)
        #expect(first.ring[0] == MapPoint(438450, 2348750))
        #expect(sheet.parcels[1].number == nil)
    }

    @Test func indexAndDrawing() throws {
        let sheet = try ServerMapSheet.read(Data(Self.sheetJSON.utf8))
        let index = sheet.index
        #expect(index.parcels.count == 1)
        let parcel = try #require(index.parcels.first)
        #expect(parcel.number == 7)
        #expect(parcel.owner == "Nguyễn Văn A")
        #expect(abs((parcel.ringArea ?? 0) - 100) < 0.001)
        #expect(abs(parcel.label.x - 438455) < 0.001 && abs(parcel.label.y - 2348755) < 0.001)

        let drawing = sheet.drawing
        let polygons = drawing.elements.filter { element -> Bool in
            if case .polygon = element.geometry { return true }
            return false
        }
        let texts = drawing.elements.compactMap { element -> DgnText? in
            if case .text(let text) = element.geometry { return text }
            return nil
        }
        #expect(polygons.count == 2)
        #expect(texts.map { VietnameseLegacyText.text(of: $0) } == ["7"])
        #expect(drawing.bounds.minX == 438450 && drawing.bounds.maxX == 438480)
        // Vẽ được bằng MapScene như tờ .dgn.
        let scene = MapScene(drawing: drawing)
        #expect(scene.elementCount == 3)
    }

    @Test func readsListAndSplitsBatch() throws {
        let list = try ServerMapList.read(Data("""
        {"xem": {"cach": "hai_cap", "bo": "", "ten": "Tờ 2 cấp"}, "hai_cap": true, "chinh": "cam_ly", "bo": [],
         "to": [{"to": "1", "nhan": "1", "phien_ban": "v1"}, {"to": 25, "nhan": "25 · Nam Giả 5", "phien_ban": "v2"}]}
        """.utf8))
        #expect(list.viewName == "Tờ 2 cấp")
        #expect(list.sheets.map(\.sheet) == ["1", "25"])
        #expect(list.sheets[1].version == "v2")

        let parts = try ServerMapList.splitSheets(Data("{\"to\": [\(Self.sheetJSON)]}".utf8))
        let one = try #require(parts["25"])
        #expect(try ServerMapSheet.read(one).parcels.count == 2)
        #expect(throws: ServerMapError.self) { try ServerMapList.splitSheets(Data("[]".utf8)) }
    }

    @Test func plan() {
        let list = ServerMapList(viewName: "", sheets: [
            .init(sheet: "1", label: "", version: "a"), .init(sheet: "2", label: "", version: "b"),
            .init(sheet: "3", label: "", version: "c"), .init(sheet: "x/y", label: "", version: "d"),
        ])
        let plan = ServerMapPlan.make(list: list, held: ["1": "a", "2": "old", "3": "c", "9": "z"]) { $0 != "3" }
        // 1 không đổi; 2 đổi phiên bản; 3 mất file; 9 máy chủ thôi có; "x/y" không làm tên file được.
        #expect(plan.download == ["2", "3"])
        #expect(plan.remove == ["9"])
        #expect(plan.skipped == ["x/y"])
        #expect(ServerMapPlan.make(list: list, held: ["1": "a", "2": "b", "3": "c"]) { _ in true }.isEmpty)
    }

    @Test func fileNamesAndCatalog() throws {
        #expect(ServerMapSheet.fileName(forSheet: "25") == "25.bnto")
        #expect(ServerMapSheet.fileName(forSheet: "../x") == nil)
        #expect(ServerMapSheet.fileName(forSheet: ".an") == nil)
        #expect(ServerMapSheet.sheetNumber(fromFileName: "25.bnto") == 25)
        #expect(ServerMapSheet.sheetNumber(fromFileName: "25a.bnto") == nil)

        let root = FileManager.default.temporaryDirectory.appendingPathComponent("ServerMapTests-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        let folder = root.appendingPathComponent("Cẩm Lý · máy chủ")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data(Self.sheetJSON.utf8).write(to: folder.appendingPathComponent("25.bnto"))
        try Data("{}".utf8).write(to: folder.appendingPathComponent(".phien_ban.json"))
        let files = try MapCatalog.scan(root: root)
        #expect(files.count == 1)
        let file = try #require(files.first)
        #expect(file.sheet == 25)
        #expect(file.title == "25")
        #expect(file.commune == "Cẩm Lý · máy chủ")

        let read = try MapSheetReader.read(url: root.appendingPathComponent(file.relativePath), index: true)
        #expect(read.index?.parcels.count == 1)
        #expect(try MapSheetReader.index(url: root.appendingPathComponent(file.relativePath)).parcels.first?.number == 7)
    }

    @Test func pairLink() {
        let code = "AbCdEfGhIjKlMnOpQrStUvWxYz012345"
        let link = CentralPairLink("https://banin.id.vn/?ghep=\(code)")
        #expect(link?.code == code)
        #expect(link?.server?.absoluteString == "https://banin.id.vn")
        #expect(CentralPairLink("https://banin.id.vn/lam-viec/chup?ghep=\(code)")?.code == code)
        #expect(CentralPairLink("  \(code)\n")?.server == nil)
        #expect(CentralPairLink(code)?.code == code)
        #expect(CentralPairLink("https://banin.id.vn/") == nil)
        #expect(CentralPairLink("ngắn") == nil)
        #expect(CentralPairLink("smartdoc://pair?x=1") == nil)
    }
}
