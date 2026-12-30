"""
Chuyển VN-2000 (múi 3°, kinh tuyến trục theo tỉnh — Bắc Giang 107°00') ↔ WGS84 bằng pyproj.
Tham số 7 chuyển đổi VN-2000 → WGS84 theo Quyết định 05/2007/QĐ-BTNMT (EPSG:4756 towgs84).
"""

from functools import lru_cache

TOWGS84 = '-191.90441429,-39.30318279,-111.45032835,-0.00928836,0.01975479,-0.00427372,0.252906278'


def proj_string(central_meridian):
    return (f'+proj=tmerc +lat_0=0 +lon_0={central_meridian} +k=0.9999 +x_0=500000 +y_0=0 '
            f'+ellps=WGS84 +towgs84={TOWGS84} +units=m +no_defs')


@lru_cache(maxsize=None)
def _transformer(central_meridian):
    from pyproj import CRS, Transformer
    src = CRS.from_proj4(proj_string(central_meridian))
    return Transformer.from_crs(src, CRS.from_epsg(4326), always_xy=True)


def vn2000_to_wgs84(xs, ys, central_meridian):
    """xs, ys: dãy tọa độ (Đông, Bắc) VN-2000 → (lons, lats)."""
    lons, lats = _transformer(float(central_meridian)).transform(list(xs), list(ys))
    return list(lons), list(lats)


def check_bounds(large, lat, bounds):
    """khung = (lon_min, lat_min, lon_max, lat_max); sai kinh tuyến trục thì điểm rơi ra ngoài."""
    return bounds[0] <= large <= bounds[2] and bounds[1] <= lat <= bounds[3]
