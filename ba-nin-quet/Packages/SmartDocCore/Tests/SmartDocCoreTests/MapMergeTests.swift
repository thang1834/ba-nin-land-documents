import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Tờ 2 cấp: bảng giả hai xã cũ (Xã Thử giữ số, Ấp Giả +50 cho tờ 1–20), Ấp Giả có hai bộ cùng vẽ tờ cũ.
@Suite struct MapMergeTests {
    static let plan = MapMergePlan(
        commune: "Xã Mới",
        oldCommunes: [
            .init(name: "Xã Thử", first: 1, last: 200, offset: 0),
            .init(name: "Ấp Giả", first: 1, last: 20, offset: 50),
        ],
        layers: [
            .init(name: "Ấp Giả-Ở", oldCommune: "Ấp Giả", folders: ["Ấp Giả-Ở", "Ấp Giả"], color: 0xE53935),
            .init(name: "Ấp Giả-NN", oldCommune: "Ấp Giả", folders: ["ruộng ag"], color: 0x1E88E5),
            .init(name: "Xã Thử", oldCommune: "Xã Thử", folders: ["Xã Thử"], color: 0),
        ])

    static func files() -> [MapSheetFile] {
        [
            FakeMap.file("Xã Thử/DC 1.dgn"),
            FakeMap.file("Xã Thử/DC 100.dgn"),
            FakeMap.file("Xã Thử/sửa/DC 100.dgn"),
            FakeMap.file("Ấp Giả/dc 3.dgn"),
            FakeMap.file("Ấp Giả/to 3.dgn"),
            FakeMap.file("Ấp Giả/tong.dgn"),
            FakeMap.file("ruộng ag/dc3in.dgn"),
            FakeMap.file("ruộng ag/dc4.dgn"),
            FakeMap.file("Ấp Giả 2/DC 25.dgn"),
            FakeMap.file("Nơi Khác/DC 7.dgn"),
            FakeMap.file("khung.dgn"),
        ]
    }

    @Test func numbersFollowOldCommuneRanges() {
        #expect(Self.plan.merged(sheet: 3, oldCommune: "Ấp Giả") == 53)
        #expect(Self.plan.merged(sheet: 20, oldCommune: "ap gia") == 70)
        // Ngoài khoảng của xã cũ: giữ số như web.
        #expect(Self.plan.merged(sheet: 25, oldCommune: "Ấp Giả") == 25)
        #expect(Self.plan.merged(sheet: 100, oldCommune: "Xã Thử") == 100)
        #expect(Self.plan.merged(sheet: 9, oldCommune: "Không Có") == 9)
    }

    @Test func foldersMatchLayersByNameAliasOrOldCommunePrefix() {
        #expect(Self.plan.layer(forFolder: "Ấp Giả")?.layer.name == "Ấp Giả-Ở")
        #expect(Self.plan.layer(forFolder: "ấp giả-ở")?.layer.name == "Ấp Giả-Ở")
        #expect(Self.plan.layer(forFolder: "Ruộng AG")?.layer.name == "Ấp Giả-NN")
        // Không có trong bảng, bắt đầu bằng tên xã cũ: bộ mang tên thư mục, xếp sau các bộ trong bảng.
        let extra = Self.plan.layer(forFolder: "Ấp Giả 2")
        #expect(extra?.layer.name == "Ấp Giả 2")
        #expect(extra?.layer.oldCommune == "Ấp Giả")
        #expect(extra?.rank == Self.plan.layers.count)
        #expect(Self.plan.layer(forFolder: "Ấp Giảng") == nil)
        #expect(Self.plan.layer(forFolder: "Nơi Khác") == nil)
        #expect(Self.plan.layer(forFolder: "") == nil)
    }

    @Test func catalogMergesFlatSheetsByNumber() throws {
        let catalog = MapMergedCatalog(plan: Self.plan, files: Self.files())
        #expect(catalog.sheets.map(\.number) == [1, 25, 53, 54, 100])
        let shared = try #require(catalog.sheet(number: 53))
        // Bộ Ở trước bộ NN; trong một bộ theo thứ tự danh mục ("dc 3" trước "to 3").
        #expect(shared.sources.map(\.file.relativePath) == ["Ấp Giả/dc 3.dgn", "Ấp Giả/to 3.dgn", "ruộng ag/dc3in.dgn"])
        #expect(shared.sources.map(\.layer) == ["Ấp Giả-Ở", "Ấp Giả-Ở", "Ấp Giả-NN"])
        #expect(shared.origin == "Ấp Giả 3")
        #expect(shared.layerCount == 2)
        #expect(catalog.sheet(number: 1)?.origin == "Xã Thử")
        // Tờ ngoài khoảng giữ số; bộ ngoài bảng mang tên thư mục.
        #expect(catalog.sheet(number: 25)?.main.layer == "Ấp Giả 2")
        // Thư mục con, file không ra số tờ, thư mục không thuộc xã mới, file ở gốc: không vào tờ 2 cấp.
        #expect(catalog.sheet(number: 100)?.sources.count == 1)
        #expect(catalog.sheet(number: 7) == nil)
        #expect(catalog.sheet(for: FakeMap.file("ruộng ag/dc3in.dgn"))?.number == 53)
        #expect(catalog.sheet(for: FakeMap.file("Xã Thử/sửa/DC 100.dgn")) == nil)
        #expect(catalog.sections.map(\.title) == ["Xã Thử cũ · tờ 1–100", "Ấp Giả cũ · tờ 25–54"])
    }

    @Test func catalogPicksPlanThatMatchesFolders() {
        #expect(MapMergedCatalog(files: Self.files(), plans: [Self.plan])?.plan == Self.plan)
        #expect(MapMergedCatalog(files: [FakeMap.file("Nơi Khác/DC 7.dgn")], plans: [Self.plan]) == nil)
        #expect(MapMergedCatalog(files: [], plans: [Self.plan]) == nil)
    }

    /// Bảng có sẵn của Cẩm Lý nhận cả tên bộ của web (iPhone lấy từ Mac) lẫn tên thư mục bản đồ của Mac.
    @Test func camLyPlanMatchesWebSetsAndMacFolders() {
        let plan = MapMergePlan.camLy
        #expect(plan.layer(forFolder: "Đan Hội-Ở")?.layer.name == "Đan Hội-Ở")
        #expect(plan.layer(forFolder: "Đan Hội")?.layer.name == "Đan Hội-Ở")
        #expect(plan.layer(forFolder: "Đan hội-NN")?.layer.name == "Đan Hội-NN")
        #expect(plan.layer(forFolder: "đất ruộng đh")?.layer.name == "Đan Hội-NN")
        #expect(plan.layer(forFolder: "Cẩm Lý")?.layer.name == "Cẩm Lý")
        #expect(plan.layer(forFolder: "Vũ Xá")?.layer.name == "Vũ Xá")
        #expect(plan.layer(forFolder: "Symb") == nil)
        // Như nhãn của web: tờ 60 Đan Hội cũ là tờ 236, tờ 11 Vũ Xá cũ là tờ 140, Cẩm Lý giữ số.
        #expect(plan.merged(sheet: 60, oldCommune: "Đan Hội") == 236)
        #expect(plan.merged(sheet: 11, oldCommune: "Vũ Xá") == 140)
        #expect(plan.merged(sheet: 129, oldCommune: "Cẩm Lý") == 129)
    }

    // MARK: Tìm theo tờ 2 cấp

    static func index() -> MapSearchIndex {
        let files = Self.files()
        func file(_ path: String) -> MapSheetFile { files.first { $0.relativePath == path }! }
        return MapSearchIndex(
            files: files,
            sheets: [
                file("Ấp Giả/dc 3.dgn").id: FakeMap.sheet([FakeMap.parcel(5, owner: "Nguyễn Văn Giả"), FakeMap.parcel(6)]),
                file("ruộng ag/dc3in.dgn").id: FakeMap.sheet([FakeMap.parcel(5), FakeMap.parcel(7)]),
                file("Xã Thử/DC 1.dgn").id: FakeMap.sheet([FakeMap.parcel(5, owner: "Trần Văn Thử")]),
            ],
            registers: [FakeMap.entry(2, sheet: 3, parcels: [6], holder: "Lê Thị Sổ", commune: "Ấp Giả")])
    }

    @Test func searchReadsSheetNumbersAsMerged() {
        let index = Self.index()
        let merged = MapMergedCatalog(plan: Self.plan, files: index.files)
        // "53/5": thửa 5 tờ 3 cũ của cả hai bộ Ấp Giả, dù đang chọn Xã Thử; ghi số tờ 2 cấp kèm nguồn.
        let hits = index.search("53/5", commune: "Xã Thử", merged: merged)
        #expect(hits.map(\.file?.relativePath) == ["Ấp Giả/dc 3.dgn", "ruộng ag/dc3in.dgn"])
        #expect(hits.map(\.title) == ["Tờ 53 · Thửa 5", "Tờ 53 · Thửa 5"])
        // Hai bộ cùng có thửa: dòng phụ ghi bộ để phân biệt.
        #expect(hits.map { $0.subtitle.components(separatedBy: " · ").prefix(2).joined(separator: " · ") }
                == ["Ấp Giả 3 · Ấp Giả-Ở", "Ấp Giả 3 · Ấp Giả-NN"])
        // Số tờ cũ không còn là tờ 2 cấp: "3/5" không ra thửa của Ấp Giả.
        #expect(index.search("3/5", merged: merged).isEmpty)
        // Cả tờ: các bản vẽ của tờ 53, lớp chính trước.
        let sheets = index.search("tờ 53", merged: merged)
        #expect(sheets.map(\.file?.relativePath) == ["Ấp Giả/dc 3.dgn", "Ấp Giả/to 3.dgn", "ruộng ag/dc3in.dgn"])
        #expect(sheets.first?.title == "Tờ 53")
        #expect(sheets.first?.subtitle == "Ấp Giả 3 · Ấp Giả-Ở · dc 3")
        // Thư mục bộ phụ đứng trước trong danh mục (tên "Đan hội-NN" trước "Đan Hội-Ở"): lớp chính vẫn đứng đầu.
        let reversed = MapSearchIndex(files: index.files.reversed(), sheets: index.sheets)
        #expect(reversed.search("tờ 53", merged: merged).first?.file?.relativePath == "Ấp Giả/dc 3.dgn")
        #expect(reversed.search("53/5", merged: merged).first?.file?.relativePath == "Ấp Giả/dc 3.dgn")
        // Không có tờ 2 cấp: tìm như cũ, số tờ cũ.
        #expect(index.search("3/5").first?.title == "Tờ 3 · Thửa 5")
    }

    @Test func searchRelabelsNamesAndRegisters() {
        let index = Self.index()
        let merged = MapMergedCatalog(plan: Self.plan, files: index.files)
        #expect(index.search("Nguyễn Văn Giả", merged: merged).first?.title == "Tờ 53 · Thửa 5")
        // Dòng sổ của Ấp Giả ghi tờ cũ 3.
        let register = index.search("Lê Thị Sổ", merged: merged).first
        #expect(register?.title == "Tờ 53 · Thửa 6")
        #expect(register?.subtitle.hasPrefix("Ấp Giả 3") == true)
        // Xã Thử giữ số: dòng phụ chỉ thêm tên xã cũ.
        let kept = index.search("Trần Văn Thử", merged: merged).first
        #expect(kept?.title == "Tờ 1 · Thửa 5")
        #expect(kept?.subtitle.hasPrefix("Xã Thử") == true)
        // Tên kèm số tờ: số tờ 2 cấp.
        #expect(index.search("giả 53", merged: merged).first?.title == "Tờ 53 · Thửa 5")
        #expect(index.search("giả 3", merged: merged).allSatisfy { $0.title != "Tờ 53 · Thửa 5" })
    }

    /// Lớp so sánh: ranh thửa nét đứt màu bộ, theo toạ độ cảnh của tờ đang xem.
    @Test func overlayDrawsTheOtherSetInItsColour() throws {
        let frame = [MapPoint(580_000, 2_340_000), MapPoint(580_200, 2_340_000), MapPoint(580_200, 2_340_040), MapPoint(580_000, 2_340_040)]
        let drawing = DgnDrawing(version: 8, elements: [DgnElement(type: 6, level: 1, color: 0, weight: 0, style: 0, geometry: .polygon(frame))],
                                 bounds: MapRect(points: frame))
        let scene = MapScene(drawing: drawing)
        let overlay = MapOverlay(sheet: FakeMap.sheet([FakeMap.parcel(1), FakeMap.parcel(2)]), scene: scene, name: "Ấp Giả-NN",
                                 color: 0x1E88E5)
        #expect(overlay.numbers.count == 2)
        #expect(overlay.box.minX >= 0 && overlay.box.maxX < 200)
        #expect(overlay.numbers[0].at == scene.local(FakeMap.parcel(1).label))

        // Bộ màu xanh lam, đen, xám, nâu nhạt vẽ cam (lẫn với nét ranh của bản vẽ); đỏ giữ màu.
        #expect(overlay.ink == MapOverlay.fallbackInk)
        #expect(MapOverlay.ink(for: 0x000000) == MapOverlay.fallbackInk)
        #expect(MapOverlay.ink(for: 0xA37575) == MapOverlay.fallbackInk)
        #expect(MapOverlay.ink(for: 0xE53935) == 0xE53935)

        // Vẽ cả tờ ở 4 điểm/mét lên nền trắng: có điểm ảnh màu cam, cả ở số thửa.
        let width = 840, height = 200
        let context = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                             space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                             bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.scaleBy(x: 4, y: 4)
        overlay.draw(in: context, pointsPerMeter: 4, visible: scene.bounds, darkBackground: false)
        let pixels = try #require(context.data).bindMemory(to: UInt8.self, capacity: width * height * 4)
        var orange = 0, dark = 0
        for i in stride(from: 0, to: width * height * 4, by: 4) {
            if pixels[i] > 200 && pixels[i + 1] > 70 && pixels[i + 1] < 160 && pixels[i + 2] < 80 { orange += 1 }
            if pixels[i] < 60 && pixels[i + 1] < 60 && pixels[i + 2] < 60 { dark += 1 }
        }
        #expect(orange > 50)
        // Số thửa tô màu bộ, không đen.
        #expect(dark == 0)
        let empty = MapOverlay(sheet: FakeMap.sheet([]), scene: scene, name: "Xã Thử", color: 0)
        #expect(empty.box.isNull)
        // Nền tối: màu quá tối sáng lên.
        #expect(MapOverlay.color(0x000000, darkBackground: true).components?.first ?? 0 > 0.5)
    }

    @Test func relabelLeavesOtherCommunesAndKeepsSheetPrefixBoundary() {
        let merged = MapMergedCatalog(plan: Self.plan, files: Self.files())
        let outside = MapSearchHit(id: "x", file: FakeMap.file("Nơi Khác/DC 7.dgn"), parcel: FakeMap.parcel(1), register: nil,
                                   title: "Tờ 7 · Thửa 1", subtitle: "")
        #expect(merged.relabel(outside) == outside)
        // "Tờ 1" không được thay trong "Tờ 12".
        var odd = outside
        odd.file = FakeMap.file("Ấp Giả/dc 1.dgn")
        odd.title = "Tờ 12 · Thửa 1"
        #expect(merged.relabel(odd).title == "Tờ 12 · Thửa 1")
        odd.title = "Tờ 1 · Thửa 1"
        #expect(merged.relabel(odd).title == "Tờ 51 · Thửa 1")
    }
}
