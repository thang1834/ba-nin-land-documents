import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Đổi VN-2000 ↔ WGS84 và lưới ô ảnh nền. Số mẫu lấy từ giao diện web (`scripts/ban_do/toa_do.py`, pyproj) để ảnh nền của
/// app nằm đúng chỗ như trang Bản đồ của web.
@Suite struct MapGeodesyTests {
    /// (x Đông, y Bắc) VN-2000 kinh tuyến trục 107° → (vĩ độ, kinh độ) theo pyproj.
    static let samples: [(MapPoint, Double, Double)] = [
        (MapPoint(406_000, 2_355_000), 21.2870264565, 106.0959631237),
        (MapPoint(410_523.37, 2_360_123.91), 21.3335320496, 106.1392830763),
        (MapPoint(395_000, 2_340_000), 21.1509540144, 105.9908854305),
        (MapPoint(500_000, 2_300_000), 20.7926426260, 107.0018696126),
        (MapPoint(430_000, 2_380_000), 21.5139073493, 106.3262118355),
    ]

    @Test func matchesPyprojWithinACentimetre() {
        for (point, lat, lon) in Self.samples {
            let geo = VN2000.wgs84(point)
            // 1e-7 độ ≈ 1 cm.
            #expect(abs(geo.latitude - lat) < 1e-7, "\(point)")
            #expect(abs(geo.longitude - lon) < 1e-7, "\(point)")
        }
        let other = VN2000.wgs84(MapPoint(560_000, 2_340_000), centralMeridian: 105.5)
        #expect(abs(other.latitude - 21.1529865957) < 1e-7)
        #expect(abs(other.longitude - 106.0796090322) < 1e-7)
    }

    @Test func gridIsTheInverseOfWGS84() {
        for (point, _, _) in Self.samples {
            #expect(VN2000.grid(VN2000.wgs84(point)).distance(to: point) < 0.001)
        }
        let back = VN2000.grid(GeoCoordinate(latitude: 21.2870264565, longitude: 106.0959631237))
        #expect(back.distance(to: MapPoint(406_000, 2_355_000)) < 0.01)
    }

    @Test func webMercatorRoundTrips() {
        let geo = GeoCoordinate(latitude: 21.2870264565, longitude: 106.0959631237)
        let unit = WebMercator.unit(geo)
        #expect(unit.x > 0.79 && unit.x < 0.80 && unit.y > 0.43 && unit.y < 0.45)
        let back = WebMercator.coordinate(unit: unit)
        #expect(abs(back.latitude - geo.latitude) < 1e-9 && abs(back.longitude - geo.longitude) < 1e-9)
        #expect(WebMercator.unit(GeoCoordinate(latitude: 0, longitude: 0)) == CGPoint(x: 0.5, y: 0.5))
    }

    @Test func neighbouringTilesShareCorners() {
        let key = MapTileKey(z: 17, x: 104_284, y: 57_340)
        let tile = MapBasemapTile(key: key)
        let right = MapBasemapTile(key: MapTileKey(z: 17, x: key.x + 1, y: key.y))
        let below = MapBasemapTile(key: MapTileKey(z: 17, x: key.x, y: key.y + 1))
        #expect(right.topLeft.distance(to: tile.topRight) < 1e-6)
        #expect(below.topLeft.distance(to: tile.bottomLeft) < 1e-6)
        // Hình bình hành lệch góc thứ tư theo bình phương cỡ ô: chừng 5 mm ở ô 285 m (dưới một điểm ảnh khi phóng to nhất).
        #expect(below.topRight.distance(to: tile.bottomRight) < 0.01)
        // Ô mức 17 ở vĩ độ 21° rộng chừng 285 m, hướng Bắc của lưới lệch kinh tuyến dưới nửa độ.
        let width = tile.topRight.distance(to: tile.topLeft)
        #expect(width > 270 && width < 300)
        let skew = atan2(tile.topRight.y - tile.topLeft.y, tile.topRight.x - tile.topLeft.x) * 180 / .pi
        #expect(abs(skew) < 0.5)
        #expect(key.parent == MapTileKey(z: 16, x: 52_142, y: 28_670))
    }

    @Test func transformPlacesTheImageOnItsCorners() {
        let tile = MapBasemapTile(key: MapTileKey(z: 18, x: 208_568, y: 114_680))
        let origin = MapPoint(tile.bottomLeft.x - 50, tile.bottomLeft.y - 80)
        let t = tile.transform(origin: origin)
        func scene(_ p: MapPoint) -> CGPoint { CGPoint(x: p.x - origin.x, y: p.y - origin.y) }
        func near(_ a: CGPoint, _ b: CGPoint) -> Bool { hypot(a.x - b.x, a.y - b.y) < 1e-6 }
        #expect(near(CGPoint(x: 0, y: 0).applying(t), scene(tile.bottomLeft)))
        #expect(near(CGPoint(x: 0, y: 1).applying(t), scene(tile.topLeft)))
        #expect(near(CGPoint(x: 1, y: 1).applying(t), scene(tile.topRight)))
    }

    @Test func plansTilesForTheView() {
        // Một tờ 600 × 400 m ở Việt Yên, xem 1 m mỗi điểm: ô Apple 512 điểm mức 16, vài ô.
        let rect = MapRect(minX: 406_000, minY: 2_355_000, maxX: 406_600, maxY: 2_355_400)
        let apple = MapBasemapPlan.tiles(covering: rect, metersPerPoint: 1)
        #expect(!apple.isEmpty && apple.count <= 9)
        #expect(Set(apple.map(\.z)) == [16])
        // Ô bao trọn khung.
        let box = apple.map { MapBasemapTile(key: $0).box }.reduce(MapRect.empty) { $0.union($1) }
        #expect(box.contains(MapPoint(rect.minX, rect.minY)) && box.contains(MapPoint(rect.maxX, rect.maxY)))
        // Google ô 256 điểm: một mức cao hơn.
        let google = MapBasemapPlan.tiles(covering: rect, metersPerPoint: 1, tilePoints: MapBasemap.googleSatellite.tilePoints,
                                          maxZoom: MapBasemap.googleSatellite.maxZoom)
        #expect(Set(google.map(\.z)) == [17])
        // Phóng rất to vẫn chỉ xin tới mức cao nhất; thu rất nhỏ thì lùi mức cho đủ ít ô.
        #expect(MapBasemapPlan.zoom(metersPerPoint: 0.001, latitude: 21) == MapBasemapPlan.maxZoom)
        let wide = MapRect(minX: 380_000, minY: 2_330_000, maxX: 440_000, maxY: 2_380_000)
        #expect(MapBasemapPlan.tiles(covering: wide, metersPerPoint: 0.5, limit: 48).count <= 48)
        // Toạ độ không phải VN-2000 (tờ vẽ quanh gốc 0): không có nền.
        #expect(MapBasemapPlan.tiles(covering: MapRect(minX: 0, minY: 0, maxX: 500, maxY: 500), metersPerPoint: 1).isEmpty)
    }

    @Test func basemapChoices() {
        #expect(MapBasemap.allCases.count == 7)
        #expect(MapBasemap.apple.allSatisfy { $0.source == .apple })
        #expect(MapBasemap.google.allSatisfy { $0.source == .google })
        #expect(MapBasemap.none.source == nil && !MapBasemap.none.isImagery)
        #expect(MapBasemap.googleHybrid.isImagery && !MapBasemap.googleRoad.isImagery && !MapBasemap.standard.isImagery)
        #expect(MapBasemap.googleSatellite.fullTitle == "Google · Vệ tinh")
        let url = MapBasemap.googleHybrid.googleURL(MapTileKey(z: 18, x: 208_568, y: 114_680))?.absoluteString
        #expect(url == "https://mt0.google.com/vt/lyrs=y&hl=vi&x=208568&y=114680&z=18&scale=2")
        #expect(MapBasemap.standard.googleURL(MapTileKey(z: 1, x: 0, y: 0)) == nil)
    }
}
