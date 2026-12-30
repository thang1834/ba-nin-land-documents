"""Tiền xử lý ảnh điện thoại có điều kiện trước RapidOCR (scripts/ocr/tien_xu_ly.py, CN-10) — ảnh giả dựng trong test."""
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ocr import tien_xu_ly  # noqa: E402


def _page(width=1400, height=1000, background=(250, 250, 250), ink=(20, 20, 20)):
    """Trang giả: nền sáng, 14 dòng "chữ" là các vạch đậm ngắt quãng (đủ để dò nghiêng / đo nét)."""
    img = Image.new('RGB', (width, height), background)
    d = ImageDraw.Draw(img)
    for i in range(14):
        y = 60 + i * 65
        for x in range(80, width - 120, 46):
            d.rectangle([x, y, x + 30, y + 18], fill=ink)
    return img


def test_good_image_has_no_reasons_and_is_untouched():
    img = _page()
    metrics = tien_xu_ly.image_metrics(img)
    assert tien_xu_ly.quality_reasons(metrics) == []
    assert tien_xu_ly.preprocess_image(img, []) is img


def test_dark_image_is_brightened():
    img = _page(background=(70, 70, 70), ink=(10, 10, 10))
    metrics = tien_xu_ly.image_metrics(img)
    assert 'toi' in tien_xu_ly.quality_reasons(metrics)
    after = tien_xu_ly.preprocess_image(img, ['toi'], metrics)
    assert tien_xu_ly.image_metrics(after)['sang'] > metrics['sang'] + 40


def test_low_contrast():
    img = _page(background=(170, 170, 170), ink=(130, 130, 130))
    metrics = tien_xu_ly.image_metrics(img)
    assert 'tuong_phan' in tien_xu_ly.quality_reasons(metrics)
    assert tien_xu_ly.image_metrics(tien_xu_ly.apply_operation(img, 'clahe'))['tuong_phan'] > metrics['tuong_phan']


def test_blurry_image():
    img = _page().filter(ImageFilter.GaussianBlur(4))
    metrics = tien_xu_ly.image_metrics(img)
    assert 'mo' in tien_xu_ly.quality_reasons(metrics)
    assert tien_xu_ly.image_metrics(tien_xu_ly.apply_operation(img, 'lam_net'))['mo'] > metrics['mo']


@pytest.mark.parametrize('angle', [4.0, -3.0])
def test_skew_is_measured_and_straightened(angle):
    img = _page().rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(250, 250, 250))
    metrics = tien_xu_ly.image_metrics(img)
    assert abs(metrics['nghieng'] - angle) <= 0.5
    assert 'nghieng' in tien_xu_ly.quality_reasons(metrics)
    straightened = tien_xu_ly.preprocess_image(img, ['nghieng'], metrics)
    assert abs(tien_xu_ly.image_metrics(straightened)['nghieng']) <= 0.5


def test_straight_image_is_not_rotated():
    img = _page()
    assert abs(tien_xu_ly.image_metrics(img)['nghieng']) <= 0.25
    assert tien_xu_ly.apply_operation(img, 'xoay_thang', angle=0.25).size == img.size


def test_small_image_is_upscaled_large_image_kept():
    small = _page(700, 500)
    assert 'nho' in tien_xu_ly.quality_reasons(tien_xu_ly.image_metrics(small))
    assert tien_xu_ly.apply_operation(small, 'phong_to').size == (1400, 1000)
    large = _page(3000, 2000)
    assert tien_xu_ly.apply_operation(large, 'phong_to').size == large.size


def test_custom_thresholds_and_unknown_operation():
    metrics = tien_xu_ly.image_metrics(_page())
    assert tien_xu_ly.quality_reasons(metrics, {'toi': 255}) == ['toi']
    with pytest.raises(ValueError):
        tien_xu_ly.apply_operation(_page(), 'khong_co')


# ---------------------------------------------------------------- code_suggestion.read_code: lượt thứ hai trên ảnh đã tiền xử lý (config.CODE_IMAGE_PREPROCESS)
def _doc_gia(monkeypatch, *kq, che_do='theo_chi_so'):
    """_read_code_one_pass giả: lần gọi thứ i trả kq[i]; ghi lại ảnh nhận được."""
    import config
    from may_chu import goi_y_ma as G
    anh = []

    def mot(img, flow=2, *, row=None):
        anh.append(img)
        return dict(kq[len(anh) - 1])
    monkeypatch.setattr(G, '_read_code_one_pass', mot)
    monkeypatch.setattr(config, 'CODE_IMAGE_PREPROCESS', che_do)
    return G, anh


CHUA_CHAC = {'ma': 'AA 00305474', 'can_kiem': True, 'ung_vien': ['AA 00305474'], 'ly_do': 'mot_phieu', 'phieu': {}, 'khung': [0, 0, 1, 1]}
CHAC = {'ma': 'AA 00305474', 'can_kiem': False, 'ung_vien': ['AA 00305474'], 'ly_do': '', 'phieu': {}, 'khung': [0, 0, 1, 1]}
KHONG_RA = {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'khong_doc_duoc', 'phieu': {}, 'khung': None}
TOI = dict(background=(70, 70, 70), ink=(10, 10, 10))


def test_doc_ma_anh_toi_chua_chac_thi_doc_lai_tren_anh_da_sua(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC)
    toi = _page(**TOI)
    kq = G.read_code(toi)
    assert len(anh) == 2 and anh[0] is toi and anh[1] is not toi
    assert kq['can_kiem'] is False and 'toi' in kq['tien_xu_ly']


def test_doc_ma_luot_sau_van_chua_chac_giu_luot_thuong(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, KHONG_RA)
    assert G.read_code(_page(**TOI)) == CHUA_CHAC and len(anh) == 2


def test_doc_ma_luot_thuong_khong_ra_ma_lay_goi_y_cua_luot_sau(monkeypatch):
    G, _ = _doc_gia(monkeypatch, KHONG_RA, CHUA_CHAC)
    nghieng = _page().rotate(4, resample=Image.BICUBIC, expand=True, fillcolor=(250, 250, 250))
    kq = G.read_code(nghieng)
    assert kq['ma'] == 'AA 00305474' and kq['can_kiem'] and kq['tien_xu_ly'] == ['nghieng'] and kq['khung'] is None


def test_doc_ma_anh_tot_hoac_da_chac_hoac_tat_thi_mot_luot(monkeypatch):
    import config
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC, CHAC, CHAC)
    assert G.read_code(_page()) == CHUA_CHAC                         # ảnh tốt: không đọc lại
    assert G.read_code(_page(**TOI)) == CHAC                         # lượt thường đã chắc
    monkeypatch.setattr(config, 'CODE_IMAGE_PREPROCESS', '')
    G.read_code(_page(**TOI))                                        # tắt (mặc định)
    assert len(anh) == 3


def test_doc_ma_che_do_mot_phep_ap_ca_anh_tot_khi_chua_chac(monkeypatch):
    G, anh = _doc_gia(monkeypatch, CHUA_CHAC, CHAC, CHUA_CHAC, che_do='khu_nhieu')
    tot = _page()
    kq = G.read_code(tot)                                             # ảnh tốt theo chỉ số vẫn đọc lại với lọc trung vị
    assert len(anh) == 2 and anh[1] is not tot and anh[1].size == tot.size
    assert kq['can_kiem'] is False and kq['tien_xu_ly'] == ['khu_nhieu'] and kq['khung'] == [0, 0, 1, 1]
    import config
    monkeypatch.setattr(config, 'CODE_IMAGE_PREPROCESS', 'khong_co_phep_nay')
    assert G.read_code(tot) == CHUA_CHAC and len(anh) == 3            # giá trị lạ: như tắt
