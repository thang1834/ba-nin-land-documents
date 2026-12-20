"""Backend DGN thử nghiệm không MicroStation, dựa trên gói ``pycadkit`` (import ``cadkit``).

Chỉ dùng để đối chiếu song song với MicroStation; chưa phải mặc định và chưa thêm vào
``requirements.txt`` vì metadata giấy phép của bản 0.5.8 trên PyPI đang trống. Cài riêng khi thử:

    pip install pycadkit==0.5.8

Kết quả giữ đúng schema raw hiện tại: ``{'doan': [...], 'texts': [...]}``. Chữ được yêu cầu
giải mã cp1252 để byte TCVN3 đi qua như đường MicroStation -> DXF. Điểm chữ lấy
``props['dgn.origin']`` (gốc gốc trong DGN), không lấy ``position`` đã chỉnh theo căn lề.
"""

from collections import Counter
import math


class LoiCadkit(RuntimeError):
    pass


def _diem(p):
    return float(p['x']), float(p['y'])


def _diem_text(entity):
    origin = (entity.get('props') or {}).get('dgn.origin')
    if origin and len(origin) >= 2:
        return float(origin[0]), float(origin[1])
    return _diem(entity['kind']['position'])


def _dau_cung(kind):
    c, r = kind['center'], float(kind['radius'])
    return [(float(c['x']) + r * math.cos(float(kind[a])),
             float(c['y']) + r * math.sin(float(kind[a])))
            for a in ('start_angle', 'end_angle')]


def chuyen_entities(entities):
    """Chuyển entity cadkit (dict) sang schema raw; trả ``(raw, bo_qua)``.

    Quy tắc bám ``doc_dgn.doc_com``: cell trải tối đa 3 lớp, complex string/shape nối đỉnh
    các đường con và hai đầu cung, text node thành một nhãn nhiều dòng. Kiểu ngoài phạm vi
    raw hiện tại (point/circle/ellipse/spline/unknown...) được đếm trong ``bo_qua`` để báo
    cáo đối chiếu không giấu phần bị bỏ.
    """
    doan, texts, bo_qua = [], [], Counter()

    def pts_cua(entity):
        kind = entity['kind']
        t = kind['type']
        if t == 'line':
            return [_diem(kind['start']), _diem(kind['end'])]
        if t == 'polyline':
            if any(v.get('bulge') for v in kind['vertices']):
                bo_qua['polyline_bulge'] += 1
            return [_diem(v['position']) for v in kind['vertices']]
        if t == 'arc':
            return _dau_cung(kind)
        return []

    def xet(entity, level_cha='', sau=0):
        kind = entity.get('kind') or {}
        t = kind.get('type')
        level = entity.get('layer') or level_cha or ''
        if t == 'group':
            group_kind = kind.get('group_kind')
            children = kind.get('children') or []
            if group_kind == 'text_node':
                lines = [str(c['kind'].get('value', '')) for c in children
                         if (c.get('kind') or {}).get('type') == 'text']
                origin = kind.get('origin')
                if origin and (origin.get('x') or origin.get('y')):
                    x, y = _diem(origin)
                elif children:
                    x, y = _diem_text(children[0])
                else:
                    x = y = 0.0
                texts.append({'level': level, 'lines': lines, 'x': x, 'y': y})
            elif group_kind in ('complex_chain', 'complex_shape'):
                pts = []
                for child in children:
                    pts += pts_cua(child)
                if len(pts) >= 2:
                    doan.append({'level': level,
                                 'kind': 'shape' if group_kind == 'complex_shape' else 'line',
                                 'pts': pts})
                else:
                    bo_qua[group_kind] += 1
            elif sau < 3:  # cell và group khác: trải con như doc_com
                for child in children:
                    xet(child, level, sau + 1)
            else:
                bo_qua['group_qua_sau'] += 1
        elif t == 'text':
            x, y = _diem_text(entity)
            texts.append({'level': level,
                          'lines': str(kind.get('value', '')).splitlines() or [''],
                          'x': x, 'y': y})
        elif t in ('line', 'polyline'):
            pts = pts_cua(entity)
            if len(pts) >= 2:
                doan.append({'level': level,
                             'kind': 'shape' if kind.get('closed') else 'line',
                             'pts': pts})
            else:
                bo_qua[t] += 1
        else:
            bo_qua[str(t)] += 1

    for entity in entities:
        xet(entity)
    return {'doan': doan, 'texts': texts}, dict(bo_qua)


def doc_cadkit(path, log=print, tra_meta=False):
    """Đọc một .dgn bằng pycadkit; không cần Windows/MicroStation."""
    try:
        import cadkit
    except ImportError as e:
        raise LoiCadkit('Thiếu pycadkit thử nghiệm (pip install pycadkit==0.5.8)') from e
    try:
        doc = cadkit.read(str(path), codepage='cp1252')
        try:
            doc = doc.explode_inserts()
        except Exception:
            pass
        raw, bo_qua = chuyen_entities(list(doc.entities()))
    except LoiCadkit:
        raise
    except Exception as e:
        raise LoiCadkit(f'pycadkit không đọc được {path}: {e}') from e
    meta = {'format': doc.format, 'version': doc.version, 'units': doc.units,
            'warnings': doc.warnings, 'bo_qua': bo_qua}
    log(f"  pycadkit {doc.format}: đọc {len(raw['doan'])} đoạn/đa giác, "
        f"{len(raw['texts'])} nhãn" + (f", bỏ qua {bo_qua}" if bo_qua else ''))
    if doc.warnings:
        log(f"  ! cảnh báo pycadkit: {doc.warnings}")
    return (raw, meta) if tra_meta else raw
