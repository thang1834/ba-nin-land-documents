"""Đọc mã GCN từ dòng chữ RapidOCR (scripts/may_chu/goi_y_ma.py) — khung_dong giả, không chạy model."""

from may_chu import goi_y_ma as G


def dong(*cac):
    """[(text, y0, conf)] → dạng khung_dong: [text, x0, y0, x1, y1, conf]."""
    return [[t, 0.1, y, 0.9, y + 0.03, c] for t, y, c in cac]


def test_doc_ma_sua_chu_so_va_uu_tien_mep_duoi():
    ma, can_kiem, uv = G.goi_y_ma(b'', dong=dong(('GIẤY CHỨNG NHẬN', 0.1, 0.99), ('Số: AA 0O118474', 0.9, 0.95)))
    assert (ma, can_kiem, uv) == ('AA 00118474', False, ['AA 00118474'])
    ma, can_kiem, uv = G.goi_y_ma(b'', dong=dong(('CV318011', 0.8, 0.9),))
    assert (ma, can_kiem) == ('CV 318011', False)


def test_hai_ma_khac_nhau_hoac_diem_thap_thi_can_kiem():
    ma, can_kiem, uv = G.goi_y_ma(b'', dong=dong(('AA 00118474', 0.9, 0.9), ('AA 00118475', 0.9, 0.85)))
    assert ma == 'AA 00118474' and can_kiem and uv == ['AA 00118474', 'AA 00118475']
    ma, can_kiem, _ = G.goi_y_ma(b'', dong=dong(('AA 00118474', 0.2, 0.5),))
    assert ma == 'AA 00118474' and can_kiem
    ma, can_kiem, _ = G.goi_y_ma(b'', dong=dong(('AA 00118474', 0.2, 0.5), ('AA 00118474', 0.9, 0.5)))      # hai lần cùng mã → chắc
    assert ma == 'AA 00118474' and not can_kiem


def test_bo_cccd_so_khong_va_khong_doc_duoc():
    assert G.goi_y_ma(b'', dong=dong(('Số CCCD 012345678901', 0.5, 0.99), ('AA 00000000', 0.9, 0.99))) == (None, True, [])
    assert G.goi_y_ma(b'', dong=[]) == (None, True, [])
    assert G.goi_y_ma(b'', dong=dong(('ABC 123456', 0.9, 0.99),)) == (None, True, [])        # 3 chữ cái: không phải mã GCN


def test_khong_co_rapidocr_tra_none(monkeypatch):
    assert G.goi_y_ma(b'anh') == (None, True, [])                      # conftest tắt co_rapidocr
    monkeypatch.setattr(G.toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(G.toa_do, 'khung_dong', lambda anh, luong=None: (_ for _ in ()).throw(RuntimeError('model lỗi')))
    assert G.goi_y_ma(b'anh') == (None, True, [])
    monkeypatch.setattr(G.toa_do, 'khung_dong', lambda anh, luong=None: dong(('AA 00118474', 0.9, 0.9)))
    assert G.goi_y_ma(b'anh')[0] == 'AA 00118474'
