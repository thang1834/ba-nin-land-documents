"""Tiền xử lý ảnh điện thoại có điều kiện trước RapidOCR (scripts/ocr/tien_xu_ly.py, CN-10) — ảnh giả dựng trong test."""
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ocr import tien_xu_ly  # noqa: E402


def _trang(rong=1400, cao=1000, nen=(250, 250, 250), chu=(20, 20, 20)):
    """Trang giả: nền sáng, 14 dòng "chữ" là các vạch đậm ngắt quãng (đủ để dò nghiêng / đo nét)."""
    img = Image.new('RGB', (rong, cao), nen)
    d = ImageDraw.Draw(img)
    for i in range(14):
        y = 60 + i * 65
        for x in range(80, rong - 120, 46):
            d.rectangle([x, y, x + 30, y + 18], fill=chu)
    return img


def test_anh_tot_khong_co_ly_do_va_khong_bi_dung():
    img = _trang()
    cs = tien_xu_ly.chi_so(img)
    assert tien_xu_ly.ly_do_xau(cs) == []
    assert tien_xu_ly.tien_xu_ly(img, []) is img


def test_anh_toi_va_sang_len():
    img = _trang(nen=(70, 70, 70), chu=(10, 10, 10))
    cs = tien_xu_ly.chi_so(img)
    assert 'toi' in tien_xu_ly.ly_do_xau(cs)
    sau = tien_xu_ly.tien_xu_ly(img, ['toi'], cs)
    assert tien_xu_ly.chi_so(sau)['sang'] > cs['sang'] + 40


def test_tuong_phan_thap():
    img = _trang(nen=(170, 170, 170), chu=(130, 130, 130))
    cs = tien_xu_ly.chi_so(img)
    assert 'tuong_phan' in tien_xu_ly.ly_do_xau(cs)
    assert tien_xu_ly.chi_so(tien_xu_ly.ap_dung(img, 'clahe'))['tuong_phan'] > cs['tuong_phan']


def test_anh_mo():
    img = _trang().filter(ImageFilter.GaussianBlur(4))
    cs = tien_xu_ly.chi_so(img)
    assert 'mo' in tien_xu_ly.ly_do_xau(cs)
    assert tien_xu_ly.chi_so(tien_xu_ly.ap_dung(img, 'lam_net'))['mo'] > cs['mo']


@pytest.mark.parametrize('goc', [4.0, -3.0])
def test_do_nghieng_va_xoay_thang(goc):
    img = _trang().rotate(goc, resample=Image.BICUBIC, expand=True, fillcolor=(250, 250, 250))
    cs = tien_xu_ly.chi_so(img)
    assert abs(cs['nghieng'] - goc) <= 0.5
    assert 'nghieng' in tien_xu_ly.ly_do_xau(cs)
    thang = tien_xu_ly.tien_xu_ly(img, ['nghieng'], cs)
    assert abs(tien_xu_ly.chi_so(thang)['nghieng']) <= 0.5


def test_anh_thang_khong_xoay():
    img = _trang()
    assert abs(tien_xu_ly.chi_so(img)['nghieng']) <= 0.25
    assert tien_xu_ly.ap_dung(img, 'xoay_thang', angle=0.25).size == img.size


def test_anh_nho_phong_to_anh_lon_giu_nguyen():
    nho = _trang(700, 500)
    assert 'nho' in tien_xu_ly.ly_do_xau(tien_xu_ly.chi_so(nho))
    assert tien_xu_ly.ap_dung(nho, 'phong_to').size == (1400, 1000)
    lon = _trang(3000, 2000)
    assert tien_xu_ly.ap_dung(lon, 'phong_to').size == lon.size


def test_nguong_rieng_va_phep_la():
    cs = tien_xu_ly.chi_so(_trang())
    assert tien_xu_ly.ly_do_xau(cs, {'toi': 255}) == ['toi']
    with pytest.raises(ValueError):
        tien_xu_ly.ap_dung(_trang(), 'khong_co')


# ---------------------------------------------------------------- goi_y_ma.doc_ma: lượt thứ hai trên ảnh đã tiền xử lý (config.TIEN_XU_LY_ANH_MA)
def _doc_gia(monkeypatch, *kq, che_do='theo_chi_so'):
    """_doc_ma_mot_luot giả: lần gọi thứ i trả kq[i]; ghi lại ảnh nhận được."""
    import config
    from may_chu import goi_y_ma as G
    anh = []

    def mot(img, luong=2, *, dong=None):
        anh.append(img)
        return dict(kq[len(anh) - 1])
    monkeypatch.setattr(G, '_doc_ma_mot_luot', mot)
    monkeypatch.setattr(config, 'TIEN_XU_LY_ANH_MA', che_do)
    return G, anh


CHUA_CHAC = {'ma': 'AA 00305474', 'can_kiem': True, 'ung_vien': ['AA 00305474'], 'ly_do': 'mot_phieu', 'phieu': {}, 'khung': [0, 0, 1, 1]}
CHAC = {'ma': 'AA 00305474', 'can_kiem': False, 'ung_vien': ['AA 00305474'], 'ly_do': '', 'phieu': {}, 'khung': [0, 0, 1, 1]}
KHONG_RA = {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'khong_doc_duoc', 'phieu': {}, 'khung': None}
TOI = dict(nen=(70, 70, 70), chu=(10, 10, 10))


def test_doc_ma_anh_toi_chua_chac_thi_doc_lai_tren_anh_da_sua(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC)
    toi = _trang(**TOI)
    kq = G.doc_ma(toi)
    assert len(anh) == 2 and anh[0] is toi and anh[1] is not toi
    assert kq['can_kiem'] is False and 'toi' in kq['tien_xu_ly']


def test_doc_ma_luot_sau_van_chua_chac_giu_luot_thuong(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, KHONG_RA)
    assert G.doc_ma(_trang(**TOI)) == CHUA_CHAC and len(anh) == 2


def test_doc_ma_luot_thuong_khong_ra_ma_lay_goi_y_cua_luot_sau(monkeypatch):
    G, _ = _doc_gia(monkeypatch, KHONG_RA, CHUA_CHAC)
    nghieng = _trang().rotate(4, resample=Image.BICUBIC, expand=True, fillcolor=(250, 250, 250))
    kq = G.doc_ma(nghieng)
    assert kq['ma'] == 'AA 00305474' and kq['can_kiem'] and kq['tien_xu_ly'] == ['nghieng'] and kq['khung'] is None


def test_doc_ma_anh_tot_hoac_da_chac_hoac_tat_thi_mot_luot(monkeypatch):
    import config
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC, CHAC, CHAC)
    assert G.doc_ma(_trang()) == CHUA_CHAC                         # ảnh tốt: không đọc lại
    assert G.doc_ma(_trang(**TOI)) == CHAC                         # lượt thường đã chắc
    monkeypatch.setattr(config, 'TIEN_XU_LY_ANH_MA', '')
    G.doc_ma(_trang(**TOI))                                        # tắt (mặc định)
    assert len(anh) == 3


def test_doc_ma_che_do_mot_phep_ap_ca_anh_tot_khi_chua_chac(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC, CHUA_CHAC, che_do='khu_nhieu')
    tot = _trang()
    kq = G.doc_ma(tot)                                             # ảnh tốt theo chỉ số vẫn đọc lại với lọc trung vị
    assert len(anh) == 2 and anh[1] is not tot and anh[1].size == tot.size
    assert kq['can_kiem'] is False and kq['tien_xu_ly'] == ['khu_nhieu'] and kq['khung'] == [0, 0, 1, 1]
    import config
    monkeypatch.setattr(config, 'TIEN_XU_LY_ANH_MA', 'khong_co_phep_nay')
    assert G.doc_ma(tot) == CHUA_CHAC and len(anh) == 3            # giá trị lạ: như tắt
