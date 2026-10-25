"""Xuất một tờ (JSON đã xuất) thành KML để mở bằng Google Earth."""

from xml.sax.saxutils import escape


def tao_kml(to_json, mo_ta_thua=None):
    """to_json: dict như xuat_ban_do.py ghi; mo_ta_thua(thua) → chuỗi mô tả (mặc định: loại đất, diện tích, chủ)."""
    ten = f'Tờ {to_json.get("to")}'
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>', f'<name>{escape(ten)}</name>',
             '<Style id="thua"><LineStyle><color>ff00ffff</color><width>2</width></LineStyle>'
             '<PolyStyle><color>3300ffff</color></PolyStyle></Style>']
    for t in to_json.get('thua', []):
        if not t.get('wgs84'):
            continue
        if mo_ta_thua:
            mo_ta = mo_ta_thua(t)
        else:
            dt = f'{t.get("dien_tich")} m2' if t.get('dien_tich') else ''
            mo_ta = ' | '.join(filter(None, [t.get('ma_loai_dat'), dt, t.get('chu')]))
        toa_do = ' '.join(f'{lon},{lat},0' for lon, lat in t['wgs84'] + t['wgs84'][:1])
        parts.append(f'<Placemark><name>{escape(str(t.get("so_thua") or "?"))}</name>'
                     f'<description>{escape(mo_ta)}</description><styleUrl>#thua</styleUrl>'
                     f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{toa_do}</coordinates></LinearRing>'
                     f'</outerBoundaryIs></Polygon></Placemark>')
    parts.append('</Document></kml>')
    return '\n'.join(parts)
