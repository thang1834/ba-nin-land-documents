package com.stephhoang.smartdoc.core.map

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Lớp nền: năm lựa chọn như app máy tính, Web Mercator + ô ảnh z/x/y như Leaflet, mặt phẳng vẽ của tờ (WGS84 → Mercator, chạm thửa). */
class BasemapTest {
    @Test fun sameChoicesAsDesktop() {
        assertEquals(listOf("Vệ tinh (Google)", "Vệ tinh (Esri)", "Đường phố (Google)", "Đường phố (OpenStreetMap)", "Không nền"), Basemap.ALL.map { it.name })
        assertEquals("https://mt1.google.com/vt/lyrs=s&x=3&y=5&z=7", Basemap.ALL[0].tileUrl(7, 3, 5))
        assertEquals("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/7/5/3", Basemap.ALL[1].tileUrl(7, 3, 5))
        assertEquals("https://tile.openstreetmap.org/7/3/5.png", Basemap.ALL[3].tileUrl(7, 3, 5))
        assertEquals("Vệ tinh (Google)", Basemap.named(null).name)          // mặc định như máy tính
        assertEquals("Vệ tinh (Google)", Basemap.named("Lớp đã bỏ").name)
        assertEquals("Không nền", Basemap.named("Không nền").name)
    }

    @Test fun tileOfKnownPointMatchesSlippyMap() {
        // Hà Nội (105.85, 21.03) ở z=15 là ô x=26018, y=14425 theo công thức ô OSM / Google
        val n = WebMercator.north(21.03); val e = WebMercator.east(105.85)
        val t = WebMercator.tiles(MapBox(n, e, n, e), 15).single()
        assertEquals(WebMercator.Tile(15, 26018, 14425), t)
        assertTrue(t.box.contains(n, e))
        assertEquals(WebMercator.Tile(14, 13009, 7212), t.parent)
        assertEquals(21.03, WebMercator.lat(n), 1e-9)
    }

    @Test fun zoomFollowsScaleWithinNativeLimit() {
        // 1 px / mét Mercator trên màn hình mật độ 1 → ô 256 px ≈ 256 m → z ≈ log2(40075016 / 256) ≈ 17,3
        assertEquals(17, WebMercator.zoom(1.0, 1f, 20))
        assertEquals(18, WebMercator.zoom(2.0, 1f, 20))
        assertEquals(17, WebMercator.zoom(2.75, 2.75f, 20))                 // cùng cỡ ô theo dp
        assertEquals(18, WebMercator.zoom(100.0, 1f, 18))                   // không quá mức có ảnh của Esri
        assertTrue(WebMercator.tiles(MapBox(-1e7, -1e7, 1e7, 1e7), 18).isEmpty())   // quá nhiều ô: không vẽ nền
    }

    private fun parcel(n: Int, lon0: Double, lat0: Double, d: Double, wgs: Boolean = true) = MapParcel(n, "", "ODT", null, d * d * 1e10, "", "", "", "",
        doubleArrayOf(0.0, 0.0, 10.0, 0.0, 10.0, 10.0, 0.0, 10.0),
        wgs = if (wgs) doubleArrayOf(lon0, lat0, lon0 + d, lat0, lon0 + d, lat0 + d, lon0, lat0 + d) else null)

    @Test fun planeUsesMercatorWhenEveryParcelHasWgs() {
        val s = MapSheet("1", listOf(parcel(1, 106.1, 21.2, 0.001), parcel(2, 106.102, 21.2, 0.001)), "")
        val p = MapPlane(s)
        assertTrue(p.mercator)
        assertEquals(kotlin.math.cos(Math.toRadians(21.2005)), p.metersPerUnit, 1e-4)
        assertEquals(2, p.parcelAt(WebMercator.north(21.2005), WebMercator.east(106.1025))?.number)
        assertEquals(null, p.parcelAt(WebMercator.north(21.2005), WebMercator.east(106.1015)))
        // thiếu WGS84 ở một thửa: vẽ theo VN-2000, không có ảnh nền
        val v = MapPlane(MapSheet("1", listOf(parcel(1, 106.1, 21.2, 0.001), parcel(2, 0.0, 0.0, 0.0, wgs = false)), ""))
        assertFalse(v.mercator)
        assertEquals(1.0, v.metersPerUnit, 0.0)
    }

    @Test fun readsWgsAndStatusColorFromServerSheet() {
        val t = """{"to": "25", "thua": [{"so_thua": 3, "vn2000": [[40, 0], [50, 0], [50, 10]], "wgs84": [[106.1, 21.2], [106.2, 21.2], [106.2, 21.3]],
            "trang_thai": "Chưa có chủ", "mau": "#ff9100", "chu": "", "chu_ban_do": ""}]}"""
        val p = MapSheet.read(t, "25").parcels.single()
        assertEquals(listOf(106.1, 21.2, 106.2, 21.2, 106.2, 21.3), p.wgs!!.toList())
        assertEquals("#ff9100", p.color)
        assertEquals("Chưa có chủ", p.status)
    }
}
