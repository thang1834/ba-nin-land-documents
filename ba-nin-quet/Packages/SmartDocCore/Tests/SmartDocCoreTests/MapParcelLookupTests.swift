import Foundation
import Testing
@testable import SmartDocCore

/// Tra thửa của đơn trên bản đồ: bảng quy đổi giả của `MapMergeTests` (Xã Thử giữ số, Ấp Giả +50 cho tờ 1–20, Ấp Giả có
/// hai bộ cùng vẽ tờ 3 cũ), dữ liệu giả.
@Suite struct MapParcelLookupTests {
    static func index() -> MapSearchIndex {
        let files = [
            FakeMap.file("Xã Thử/DC 1.dgn"),
            FakeMap.file("Xã Thử/DC 53.dgn"),
            FakeMap.file("Ấp Giả/dc 3.dgn"),
            FakeMap.file("ruộng ag/dc3in.dgn"),
            FakeMap.file("Nơi Khác/DC 7.dgn"),
        ]
        let sheets: [String: CadastralSheetIndex] = [
            "Xã Thử/DC 1.dgn": FakeMap.sheet([FakeMap.parcel(12, area: 300.5, landUse: "ONT"),
                                               FakeMap.parcel(13, area: 1250, landUse: "ONT+CLN")]),
            // Tờ 53 cũ của Xã Thử trùng số tờ 2 cấp của tờ 3 Ấp Giả.
            "Xã Thử/DC 53.dgn": FakeMap.sheet([FakeMap.parcel(8, area: 99, landUse: "LUC")]),
            "Ấp Giả/dc 3.dgn": FakeMap.sheet([FakeMap.parcel(5, area: 210.4, landUse: "LUC"),
                                              FakeMap.parcel(6, area: 88, landUse: nil),
                                              FakeMap.parcel(8, area: 77, landUse: "LUC")]),
            // Bộ NN vẽ lại tờ 3 cũ: thửa 5 ghi giống, thửa 6 thêm mã.
            "ruộng ag/dc3in.dgn": FakeMap.sheet([FakeMap.parcel(5, area: 210.4, landUse: "luc"),
                                                 FakeMap.parcel(6, area: nil, landUse: "BHK")]),
            "Nơi Khác/DC 7.dgn": FakeMap.sheet([FakeMap.parcel(4, area: 512.25, landUse: "CLN")]),
        ]
        let index = MapSearchIndex(files: files, sheets: sheets)
        index.prepareSearch()
        return index
    }

    static let catalog = MapMergedCatalog(plan: MapMergeTests.plan, files: index().files)

    static func facts(_ locality: String?, _ sheet: Int, _ number: Int) -> MapParcelFacts? {
        let index = index()
        guard let scope = MapParcelLookup.scope(locality: locality, files: index.files, merged: catalog) else { return nil }
        return MapParcelLookup.facts(in: index, scope: scope, sheet: sheet, number: number)
    }

    @Test func mergedCommuneReadsSecondLevelSheetNumbers() {
        // Tờ 2 cấp 53 = tờ 3 Ấp Giả (hai bộ ghi giống nhau) và tờ 53 Xã Thử.
        #expect(Self.facts("Xã Mới", 53, 5) == MapParcelFacts(area: 210.4, landUse: "LUC"))
        // Bộ này không ghi mã, bộ kia không ghi diện tích: ghép lại.
        #expect(Self.facts("xa moi", 53, 6) == MapParcelFacts(area: 88, landUse: "BHK"))
        #expect(Self.facts("Xã Mới", 1, 13) == MapParcelFacts(area: 1250, landUse: "ONT+CLN"))
        // Tờ cũ 3 của Ấp Giả không phải tờ 2 cấp 3.
        #expect(Self.facts("Xã Mới", 3, 5) == nil)
    }

    @Test func conflictingDrawingsGiveNothing() {
        // Thửa 8 có ở tờ 53 Xã Thử (99 m²) và tờ 3 Ấp Giả (77 m²): không chắc thửa nào.
        #expect(Self.facts("Xã Mới", 53, 8) == nil)
    }

    @Test func otherCommunesUseTheirFolderAndUnknownOnesNothing() {
        #expect(Self.facts("Nơi khác", 7, 4) == MapParcelFacts(area: 512.25, landUse: "CLN"))
        #expect(Self.facts("Nơi Khác", 7, 5) == nil)
        #expect(Self.facts("Không Có", 7, 4) == nil)
        #expect(Self.facts(nil, 1, 12) == nil)
        #expect(Self.facts("  ", 1, 12) == nil)
        #expect(MapParcelLookup.scope(locality: "Xã Mới", files: [], merged: nil) == nil)
    }

    @Test func numbersAndAreasReadLikeTheForm() {
        #expect(MapParcelLookup.number(" 012 ") == 12)
        #expect(MapParcelLookup.number("12a") == nil)
        #expect(MapParcelLookup.number("12-13") == nil)
        #expect(MapParcelLookup.number("") == nil)
        #expect(MapParcelLookup.areaValue("1.250,5") == 1250.5)
        #expect(MapParcelLookup.areaValue("670.1") == 670.1)
        #expect(MapParcelLookup.areaValue("300 m²") == 300)
        #expect(MapParcelLookup.areaValue("ba trăm") == nil)
        #expect(MapParcelLookup.areaText(1250.5) == "1.250,5")
        #expect(MapParcelLookup.areaText(300) == "300")
        #expect(MapParcelLookup.areaText(512.25) == "512,25")
        #expect(MapParcelLookup.areaText(88.1) == "88,1")
        #expect(MapParcelLookup.sameLandUse("cln + ont", "ONT+CLN"))
        #expect(!MapParcelLookup.sameLandUse("ONT", "ONT+CLN"))
    }

    @Test func emptyCellsTakeTheMap() {
        let facts = MapParcelFacts(area: 1250.5, landUse: "LUC")
        let review = MapParcelLookup.review(area: "", landUse: "", facts: facts)
        #expect(review == MapParcelReview(area: "1.250,5", landUse: "LUC"))
    }

    @Test func typedCellsStayAndDifferencesAreFlagged() {
        let facts = MapParcelFacts(area: 300.5, landUse: "LUC")
        #expect(MapParcelLookup.review(area: "300,5", landUse: "luc", facts: facts) == MapParcelReview())
        // Cùng số viết khác: không đánh dấu, không sửa.
        #expect(MapParcelLookup.review(area: "300.5", landUse: "LUC", facts: facts) == MapParcelReview())
        #expect(MapParcelLookup.review(area: "310", landUse: "CLN", facts: facts)
            == MapParcelReview(mapArea: "300,5", mapLandUse: "LUC"))
    }

    @Test func machineValuesFollowTheParcel() {
        // Máy điền lần trước, người dùng đổi thửa: lấy số của thửa mới.
        let next = MapParcelFacts(area: 88, landUse: "BHK")
        #expect(MapParcelLookup.review(area: "210,4", landUse: "LUC", facts: next, filledArea: "210,4", filledLandUse: "LUC")
            == MapParcelReview(area: "88", landUse: "BHK"))
        // Thửa mới không có trên bản đồ: ô của máy về trống, loại đất về dòng mẫu.
        #expect(MapParcelLookup.review(area: "210,4", landUse: "LUC", facts: nil, filledArea: "210,4", filledLandUse: "LUC",
                                       fallbackLandUse: "CLN")
            == MapParcelReview(area: "", landUse: "CLN"))
        // Người dùng đã sửa ô sau khi máy điền: giữ.
        #expect(MapParcelLookup.review(area: "211", landUse: "LUC", facts: nil, filledArea: "210,4") == MapParcelReview())
    }

    @Test func tableRowsFollowingTheTemplateTakeTheMapCode() {
        let facts = MapParcelFacts(area: 88, landUse: "CLN")
        #expect(MapParcelLookup.review(area: "88", landUse: "LUC", facts: facts, landUseFollows: true)
            == MapParcelReview(landUse: "CLN"))
        #expect(MapParcelLookup.review(area: "88", landUse: "LUC", facts: facts) == MapParcelReview(mapLandUse: "CLN"))
    }

    @Test func fixedTemplatesAndForeignCodesAreNotFilled() {
        let facts = MapParcelFacts(area: 120, landUse: "LUC")
        #expect(MapParcelLookup.review(area: "", landUse: "ONT", facts: facts, fixedLandUse: "ONT")
            == MapParcelReview(area: "120"))
        // Mã đất ở trên đơn nông nghiệp: không điền, chỉ đánh dấu.
        let home = MapParcelFacts(area: 120, landUse: "ONT")
        #expect(MapParcelLookup.review(area: "120", landUse: "", facts: home, allowedCodes: ["LUC", "CLN"])
            == MapParcelReview(mapLandUse: "ONT"))
    }

    @Test func freeTextLandUseIsNeverTheSameAsACode() {
        #expect(MapParcelLookup.landCodes("đất trồng lúa") == nil)
        #expect(MapParcelLookup.review(area: "88", landUse: "đất lúa", facts: MapParcelFacts(landUse: "LUC"))
            == MapParcelReview(mapLandUse: "LUC"))
    }
}
