"""Xứ đồng: trích tên + ranh vùng từ level xứ đồng (ghep.field_lines) và nối vào JSON tờ (xu_ly) — dữ liệu giả, không cần MicroStation."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'ui'))
sys.path.insert(0, str(ROOT))  # `from trung_tam import …`

from ban_do import ghep  # noqa: E402
from core import ban_do as BD  # noqa: E402
from trung_tam import ban_do as BDT  # noqa: E402

MA = {'ODT', 'ONT', 'CLN', 'LUC', 'DGT', 'NTS'}
# Level xứ đồng dùng trong dữ liệu giả (không phải level thật của Việt Yên — bảng thật ở docs/phan-tich-level-ban-do-viet-yen.md).
LV = {'45'}


def _vuong(x0, y0, r=10):
    return [[(x0, y0), (x0 + r, y0)], [(x0 + r, y0), (x0 + r, y0 + r)],
            [(x0 + r, y0 + r), (x0, y0 + r)], [(x0, y0 + r), (x0, y0)]]


def test_xu_dong_ten_va_ranh():
    texts = [
        {'level': 'Level 45', 'lines': ['Khu Sau Làng'], 'x': 5, 'y': 5},
        {'level': '45', 'lines': ['Cống Đá'], 'x': 25, 'y': 5},
        {'level': 'Level 45', 'lines': ['12'], 'x': 5, 'y': 25},          # số → bỏ
        {'level': 'Level 45', 'lines': ['LUC'], 'x': 25, 'y': 25},        # mã đất → bỏ
        {'level': 'Level 45', 'lines': ['Thôn Đông'], 'x': 5, 'y': 45},   # tên thôn → bỏ
        {'level': 'Level 10', 'lines': ['Khu Ngoài'], 'x': 5, 'y': 65},   # level khác → bỏ
    ]
    doan = [{'level': 'Level 45', 'kind': 'line', 'pts': p} for p in _vuong(0, 0)]
    kq = ghep.field_lines(texts, doan, MA, LV)
    assert [(e['ten'], e['ranh'] is not None) for e in kq] == [('Cống Đá', False), ('Khu Sau Làng', True)]
    assert kq[1]['tam'] == (5, 5)
    assert sorted(kq[1]['ranh']) == sorted([(0, 0), (10, 0), (10, 10), (0, 10)])


def test_xu_dong_gom_trung_ten_va_hai_vung():
    texts = [
        {'level': '45', 'lines': ['Đồng Lầy'], 'x': 5, 'y': 5},
        {'level': '45', 'lines': ['Đồng Lầy'], 'x': 6, 'y': 6},   # cùng tên, cùng vùng → gom một
        {'level': '45', 'lines': ['Đồng Lầy'], 'x': 25, 'y': 5},  # cùng tên, vùng khác → mục riêng
    ]
    doan = [{'level': '45', 'kind': 'line', 'pts': p} for p in _vuong(0, 0) + _vuong(20, 0)]
    kq = ghep.field_lines(texts, doan, MA, LV)
    assert len(kq) == 2 and all(e['ten'] == 'Đồng Lầy' for e in kq)
    assert kq[0]['tam'] == (5, 5) and kq[1]['tam'] == (25, 5)


def test_xu_dong_khong_level_thi_rong():
    texts = [{'level': '45', 'lines': ['Đồng Lầy'], 'x': 5, 'y': 5}]
    assert ghep.field_lines(texts, [], MA, set()) == []
    assert ghep.field_lines([], [], MA, LV) == []


def test_xu_ly_co_xu_dong(monkeypatch):
    import xuat_ban_do as X
    # hằng LEVEL_XU_DONG thật (theo bảng phân tích 4 bộ) chưa chắc chứa '45' — test tự chứa bằng monkeypatch
    monkeypatch.setattr(ghep, 'FIELD_LINE_LEVELS', frozenset({'45'}))
    # một thửa vuông (Level 10) + vùng xứ đồng (Level 45) ôm thửa, tên trong vùng
    raw = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': p} for p in
                    [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]]
           + [{'level': 'Level 45', 'kind': 'line', 'pts': p} for p in _vuong(-5, -5, 20)],
           'texts': [{'level': 'L1', 'lines': ['5', '100', 'ODT'], 'x': 5, 'y': 5},
                     {'level': 'Level 45', 'lines': ['Khu Sau Làng'], 'x': 2, 'y': 2}]}
    for d in raw['doan']:
        d['pts'] = [(x + 406503, y + 2351807) for x, y in d['pts']]
    for t in raw['texts']:
        t['x'] += 406503
        t['y'] += 2351807
    kq = X.process(raw, 81, MA)
    assert len(kq['thua']) == 1 and not kq['loi']
    assert [e['ten'] for e in kq['xu_dong']] == ['Khu Sau Làng']
    e = kq['xu_dong'][0]
    assert 106.0 < e['tam'][0] < 106.2 and 21.2 < e['tam'][1] < 21.3
    assert len(e['ranh']) == 4 and all(106.0 < x < 106.2 and 21.2 < y < 21.3 for x, y in e['ranh'])


def test_to_gon_giu_xu_dong():
    tj = {'to': 81, 'loi': '', 'thua': [{'so_thua': 5, 'wgs84': [[106.05, 21.25]], 'tam': (106.05, 21.25), 'chu': 'X'}],
          'xu_dong': [{'ten': 'Khu Sau Làng', 'tam': (106.05, 21.25), 'ranh': None}]}
    gon = BDT.compact_sheet(tj)
    assert gon['xu_dong'] == tj['xu_dong']
    assert gon['thua'] == [{'so_thua': 5, 'wgs84': [[106.05, 21.25]], 'tam': (106.05, 21.25), 'chu': 'X'}]
    assert BDT.compact_sheet({'to': 81, 'loi': '', 'thua': []})['xu_dong'] == []


# ---------------------------------------------------------------- xứ đồng tính từ thửa (tờ cũ, chưa xuất lại)
def _thua_xd(so, tam, dt, ghi_chu='', chu='', dia_chi=''):
    return {'so_thua': so, 'tam': tam, 'dien_tich_tinh': dt, 'ghi_chu': ghi_chu, 'chu': chu, 'dia_chi': dia_chi}


def test_xu_dong_tu_thua_gom_theo_ten():
    thua = [
        _thua_xd(1, (106.05, 21.25), 100, ghi_chu='xứ đồng Năm Sống'),
        _thua_xd(2, (106.06, 21.26), 200, ghi_chu='xứ đồng Năm Sống; BHK'),
        _thua_xd(3, (106.07, 21.27), 300, chu='Đồng Cửa'),
        _thua_xd(4, (106.08, 21.28), 400, chu='Nguyễn Văn A', dia_chi='Thôn Trại Đồi'),
        _thua_xd(5, (106.09, 21.29), 500, ghi_chu='BHK'),
    ]
    kq = BD.field_name_of_parcel(thua)
    assert [e['ten'] for e in kq] == ['Đồng Cửa', 'xứ đồng Năm Sống']
    assert all(e['ranh'] is None for e in kq)
    # tâm có trọng số diện tích của nhóm Năm Sống (100 + 200 m²)
    e = kq[1]
    assert e['tam'] == (round((106.05 * 100 + 106.06 * 200) / 300, 7), round((21.25 * 100 + 21.26 * 200) / 300, 7))


def test_xu_dong_tu_thua_chuan_hoa_hoa_thuong_va_tien_to():
    thua = [
        _thua_xd(1, (106.05, 21.25), 100, ghi_chu='Đồng Thóc'),
        _thua_xd(2, (106.06, 21.26), 100, ghi_chu='Đồng Thóc'),
        _thua_xd(3, (106.07, 21.27), 100, ghi_chu='ĐỒNG THÓC'),
        _thua_xd(4, (106.08, 21.28), 100, ghi_chu='ĐỒNG THÓC'),
        _thua_xd(5, (106.09, 21.29), 100, ghi_chu='ĐỒNG THÓC'),
        _thua_xd(6, (106.10, 21.30), 100, ghi_chu='Xứ đồng Bãi Cháy'),
        _thua_xd(7, (106.11, 21.31), 100, ghi_chu='Đồng Bãi Cháy'),
    ]
    kq = BD.field_name_of_parcel(thua)
    assert len(kq) == 2
    assert kq[0]['ten'] == 'Xứ đồng Bãi Cháy' and kq[1]['ten'] == 'ĐỒNG THÓC'  # dạng viết thường gặp nhất; hòa thì xếp theo mã điểm
    assert [e['ten'] for e in kq] == sorted([e['ten'] for e in kq], key=BD._field_key)


def test_xu_dong_tu_thua_bo_thua_khong_tam_va_rong():
    assert BD.field_name_of_parcel([]) == []
    assert BD.field_name_of_parcel([{'so_thua': 1, 'ghi_chu': 'Đồng Cửa'}]) == []
    assert BD.field_name_of_parcel(None) == []


def test_tim_xu_dong_khong_dau_va_trung():
    cac_to = [('25', [{'ten': 'Đồng Cửa', 'tam': (106.1, 21.23)}, {'ten': 'Đồng Thóc', 'tam': (106.2, 21.24)}]),
              ('25', [{'ten': 'ĐỒNG CỬA', 'tam': (106.3, 21.25)}]),
              ('11', [{'ten': 'Xứ đồng Cửa Làng', 'tam': (106.4, 21.26)}])]
    kq = BD.search_field_names(cac_to, 'dong cua')
    assert [(e['ten'], e['to']) for e in kq] == [('Xứ đồng Cửa Làng', '11'), ('Đồng Cửa', '25')]
    assert kq[1]['tam'] == [106.1, 21.23]
    assert BD.search_field_names(cac_to, '') == []
