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


class CadkitError(RuntimeError):
    pass


def _point(p):
    return float(p['x']), float(p['y'])


def _text_point(entity):
    origin = (entity.get('props') or {}).get('dgn.origin')
    if origin and len(origin) >= 2:
        return float(origin[0]), float(origin[1])
    return _point(entity['kind']['position'])


def _arc_endpoint(kind):
    c, r = kind['center'], float(kind['radius'])
    return [(float(c['x']) + r * math.cos(float(kind[a])),
             float(c['y']) + r * math.sin(float(kind[a])))
            for a in ('start_angle', 'end_angle')]


def convert_entities(entities):
    """Chuyển entity cadkit (dict) sang schema raw; trả ``(raw, bo_qua)``.

    Quy tắc bám ``doc_dgn.read_com``: cell trải tối đa 3 lớp, complex string/shape nối đỉnh
    các đường con và hai đầu cung, text node thành một nhãn nhiều dòng. Kiểu ngoài phạm vi
    raw hiện tại (point/circle/ellipse/spline/unknown...) được đếm trong ``bo_qua`` để báo
    cáo đối chiếu không giấu phần bị bỏ.
    """
    segment, texts, skipped = [], [], Counter()

    def pts_cua(entity):
        kind = entity['kind']
        t = kind['type']
        if t == 'line':
            return [_point(kind['start']), _point(kind['end'])]
        if t == 'polyline':
            if any(v.get('bulge') for v in kind['vertices']):
                skipped['polyline_bulge'] += 1
            return [_point(v['position']) for v in kind['vertices']]
        if t == 'arc':
            return _arc_endpoint(kind)
        return []

    def xet(entity, level_cha='', after=0):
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
                    x, y = _point(origin)
                elif children:
                    x, y = _text_point(children[0])
                else:
                    x = y = 0.0
                texts.append({'level': level, 'lines': lines, 'x': x, 'y': y})
            elif group_kind in ('complex_chain', 'complex_shape'):
                pts = []
                for child in children:
                    pts += pts_cua(child)
                if len(pts) >= 2:
                    segment.append({'level': level,
                                 'kind': 'shape' if group_kind == 'complex_shape' else 'line',
                                 'pts': pts})
                else:
                    skipped[group_kind] += 1
            elif after < 3:  # cell và group khác: trải con như doc_com
                for child in children:
                    xet(child, level, after + 1)
            else:
                skipped['group_qua_sau'] += 1
        elif t == 'text':
            x, y = _text_point(entity)
            texts.append({'level': level,
                          'lines': str(kind.get('value', '')).splitlines() or [''],
                          'x': x, 'y': y})
        elif t in ('line', 'polyline'):
            pts = pts_cua(entity)
            if len(pts) >= 2:
                segment.append({'level': level,
                             'kind': 'shape' if kind.get('closed') else 'line',
                             'pts': pts})
            else:
                skipped[t] += 1
        else:
            skipped[str(t)] += 1

    for entity in entities:
        xet(entity)
    return {'doan': segment, 'texts': texts}, dict(skipped)


def read_cadkit(path, log=print, return_meta=False):
    """Đọc một .dgn bằng pycadkit; không cần Windows/MicroStation."""
    try:
        import cadkit
    except ImportError as e:
        raise CadkitError('Thiếu pycadkit thử nghiệm (pip install pycadkit==0.5.8)') from e
    try:
        read = cadkit.read(str(path), codepage='cp1252')
        try:
            read = read.explode_inserts()
        except Exception:
            pass
        raw, skipped = convert_entities(list(read.entities()))
    except CadkitError:
        raise
    except Exception as e:
        raise CadkitError(f'pycadkit không đọc được {path}: {e}') from e
    meta = {'format': read.format, 'version': read.version, 'units': read.units,
            'warnings': read.warnings, 'bo_qua': skipped}
    log(f"  pycadkit {read.format}: đọc {len(raw['doan'])} đoạn/đa giác, "
        f"{len(raw['texts'])} nhãn" + (f", bỏ qua {skipped}" if skipped else ''))
    if read.warnings:
        log(f"  ! cảnh báo pycadkit: {read.warnings}")
    return (raw, meta) if return_meta else raw
