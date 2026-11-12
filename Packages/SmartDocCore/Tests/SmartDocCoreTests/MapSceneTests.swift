import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Cảnh vẽ dùng chung cho bản Mac và iPhone, cách ghi số và đỉnh thửa: kiểm trên tờ giả của `CadastralIndexTests`.
@Suite struct MapSceneTests {
    @Test func buildsTheSceneOfTheSampleSheet() {
        let drawing = CadastralIndexTests.sampleSheet().drawing
        let scene = MapScene(drawing: drawing)
        #expect(scene.elementCount == drawing.elements.count)
        #expect(!scene.strokes.isEmpty)
        let texts = drawing.elements.filter { if case .text = $0.geometry { true } else { false } }.count
        #expect(scene.labels.count == texts)
        #expect(scene.levels.map(\.number) == Set(drawing.elements.map(\.level)).sorted())
        #expect(scene.levels.reduce(0) { $0 + $1.count } == drawing.elements.count)
        #expect(scene.bounds.origin == .zero)
        // Toạ độ cảnh nhỏ (trừ gốc của tờ), đổi qua lại không lệch.
        let point = MapPoint(scene.origin.x + 12.5, scene.origin.y + 7.25)
        let local = scene.local(point)
        #expect(abs(local.x - 12.5) < 1e-6 && abs(local.y - 7.25) < 1e-6)
        #expect(scene.world(local).distance(to: point) < 1e-6)
        // Mỗi nét nằm trong khung của nó; khung tờ (level 63) có trong cảnh.
        for stroke in scene.strokes {
            #expect(stroke.box.insetBy(dx: -0.01, dy: -0.01).contains(stroke.path.boundingBoxOfPath))
        }
        #expect(scene.strokes.contains { $0.level == 63 })
    }

    @Test func contentBoundsLeavesOutStrayElements() {
        var sheet = CadastralIndexTests.sampleSheet()
        sheet.line(10, (1_000_000, 0), (1_000_001, 0))
        let drawing = sheet.drawing
        let content = MapScene.contentBounds(drawing)
        let stray = sheet.point(1_000_000, 0)
        #expect(drawing.bounds.contains(stray))
        #expect(!content.contains(stray))
        #expect(content.contains(sheet.point(0, 0)) && content.contains(sheet.point(120, 80)))
    }

    @Test func cornersGoClockwiseFromTheNorthWest() {
        // Vòng ngược chiều kim đồng hồ, có một đỉnh thẳng hàng giữa cạnh phải.
        let ring = [MapPoint(0, 0), MapPoint(10, 0), MapPoint(10, 5), MapPoint(10, 10), MapPoint(0, 10)]
        let corners = ParcelCorners(ring: ring)
        #expect(corners.points == [MapPoint(0, 10), MapPoint(10, 10), MapPoint(10, 0), MapPoint(0, 0)])
        #expect(corners.edges == [10, 10, 10, 10])
        #expect(corners.table.split(separator: "\n").dropFirst().first == "1\t10,00\t0,00\t10,00")
        #expect(ParcelCorners(ring: [MapPoint(0, 0), MapPoint(1, 1)]).points.isEmpty)
    }

    @Test func formatsNumbersLikeCadastralRecords() {
        #expect(MapFormat.coordinate(2_345_678.123) == "2 345 678,12")
        #expect(MapFormat.area(1_240.84) == "1.240,8 m²")
        #expect(MapFormat.area(300) == "300 m²")
        #expect(MapFormat.length(12.5) == "12,50")
    }

    /// iPhone: kho bản đồ của app đổi đường dẫn sau lần cài lại; cùng khoá đệm thì không đọc lại tờ nào.
    @Test(.timeLimit(.minutes(1))) func cacheKeyKeepsTheIndexWhenTheRootMoves() async throws {
        let first = try FakeMapFolder()
        let second = try FakeMapFolder()
        let caches = try FakeMapFolder()
        defer { first.remove(); second.remove(); caches.remove() }
        try first.write("Xã Thử/DC 1.dgn", "1,2,3")
        try first.write("Xã Thử/DC 2.dgn", "4,5")
        let log = SheetReadLog()
        let built = await MapIndexer(root: first.root, cacheFolder: caches.root, cacheKey: "kho", readSheet: log.reader).load()
        #expect(log.count == 2 && built.sheets.count == 2)

        let moved = second.root.appendingPathComponent("Maps", isDirectory: true)
        try FileManager.default.moveItem(at: first.root, to: moved)
        let indexer = MapIndexer(root: moved, cacheFolder: caches.root, cacheKey: "kho", readSheet: log.reader)
        let cached = await indexer.load()
        #expect(log.count == 2)
        #expect(cached.sheets == built.sheets)
        #expect(indexer.cacheFile.lastPathComponent == MapIndexCache.file(key: "kho", in: caches.root).lastPathComponent)
        // Không đặt khoá: như bản Mac, mỗi đường dẫn gốc một bộ nhớ đệm.
        _ = await MapIndexer(root: moved, cacheFolder: caches.root, readSheet: log.reader).load()
        #expect(log.count == 4)
    }

    @Test func paletteDarkensLightColoursOnPaper() {
        let white = MapPalette.color(0, in: MapPalette.microStation, darkBackground: false)
        #expect(white.components?.prefix(3).allSatisfy { $0 < 0.2 } == true)
        let onDark = MapPalette.color(0, in: MapPalette.microStation, darkBackground: true)
        #expect(onDark.components?.prefix(3).allSatisfy { $0 > 0.9 } == true)
        #expect(MapPalette.microStation.count == 256)
        #expect(MapPalette.dashes(0) == nil && MapPalette.dashes(2) == [6, 3])
    }
}
