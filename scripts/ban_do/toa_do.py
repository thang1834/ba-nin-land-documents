"""
Chuyển VN-2000 (múi 3°, kinh tuyến trục theo tỉnh — Bắc Giang 107°00') ↔ WGS84 bằng pyproj.
Tham số 7 chuyển đổi VN-2000 → WGS84 theo Quyết định 05/2007/QĐ-BTNMT (EPSG:4756 towgs84).
"""

from functools import lru_cache

TOWGS84 = '-191.90441429,-39.30318279,-111.45032835,-0.00928836,0.01975479,-0.00427372,0.252906278'


def chuoi_proj(kinh_tuyen_truc):
    return (f'+proj=tmerc +lat_0=0 +lon_0={kinh_tuyen_truc} +k=0.9999 +x_0=500000 +y_0=0 '
            f'+ellps=WGS84 +towgs84={TOWGS84} +units=m +no_defs')


@lru_cache(maxsize=None)
def _bo_chuyen(kinh_tuyen_truc):
    from pyproj import CRS, Transformer
    src = CRS.from_proj4(chuoi_proj(kinh_tuyen_truc))
    return Transformer.from_crs(src, CRS.from_epsg(4326), always_xy=True)


def vn2000_sang_wgs84(xs, ys, kinh_tuyen_truc):
    """xs, ys: dãy tọa độ (Đông, Bắc) VN-2000 → (lons, lats)."""
    lons, lats = _bo_chuyen(float(kinh_tuyen_truc)).transform(list(xs), list(ys))
    return list(lons), list(lats)


def kiem_tra_khung(lon, lat, khung):
    """khung = (lon_min, lat_min, lon_max, lat_max); sai kinh tuyến trục thì điểm rơi ra ngoài."""
    return khung[0] <= lon <= khung[2] and khung[1] <= lat <= khung[3]
