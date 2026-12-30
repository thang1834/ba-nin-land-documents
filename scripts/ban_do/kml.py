"""Xuất một tờ (JSON đã xuất) thành KML để mở bằng Google Earth."""

from xml.sax.saxutils import escape


def build_kml(sheet_json, parcel_description=None):
    """to_json: dict như xuat_ban_do.py ghi; mo_ta_thua(thua) → chuỗi mô tả (mặc định: loại đất, diện tích, chủ)."""
    name = f'Tờ {sheet_json.get("to")}'
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>', f'<name>{escape(name)}</name>',
             '<Style id="thua"><LineStyle><color>ff00ffff</color><width>2</width></LineStyle>'
             '<PolyStyle><color>3300ffff</color></PolyStyle></Style>']
    for t in sheet_json.get('thua', []):
        if not t.get('wgs84'):
            continue
        if parcel_description:
            description = parcel_description(t)
        else:
            area = f'{t.get("dien_tich")} m2' if t.get('dien_tich') else ''
            description = ' | '.join(filter(None, [t.get('ma_loai_dat'), area, t.get('chu')]))
        coordinates = ' '.join(f'{large},{lat},0' for large, lat in t['wgs84'] + t['wgs84'][:1])
        parts.append(f'<Placemark><name>{escape(str(t.get("so_thua") or "?"))}</name>'
                     f'<description>{escape(description)}</description><styleUrl>#thua</styleUrl>'
                     f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{coordinates}</coordinates></LinearRing>'
                     f'</outerBoundaryIs></Polygon></Placemark>')
    parts.append('</Document></kml>')
    return '\n'.join(parts)
