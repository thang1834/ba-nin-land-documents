"""Học CamScan (14/11/2026): chỉnh 4 góc trang (may_chu/nan.py + KhoTam.nan_trang — nắn lúc xem / ghép PDF, ảnh gốc giữ nguyên) và
khoanh vùng đọc mã trên ảnh bìa (goi_y_ma.doc_ma_vung — chỉ nhận dòng có tâm trong vùng khoanh)."""

import hashlib
import io
from datetime import datetime

import pytest
from PIL import Image, ImageDraw

from may_chu import anh as ANH
from may_chu import chuyen, goi_y_ma, kho_tam, nan

LUC = datetime(2026, 11, 2, 8, 0, 0)
TB = {'id': 'tb1a2b3c', 'ten': 'Máy A'}
VUONG = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]


@pytest.fixture
def kho(dia_ban_tam):
    dia_ban_tam.luu_thon(['An Đức'])
    return kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)


def _anh_o_do(size=(800, 600)):
    """Nền trắng, ô đỏ ở giữa (1/4 → 3/4 mỗi chiều) — nắn theo 4 góc ô đỏ thì ảnh ra gần như đỏ hết."""
    im = Image.new('RGB', size, 'white')
    w, h = size
    ImageDraw.Draw(im).rectangle([w // 4, h // 4, 3 * w // 4, 3 * h // 4], fill='red')
    ra = io.BytesIO()
    im.save(ra, 'JPEG', quality=95)
    return ra.getvalue()


# ---------------------------------------------------------------- kiểm góc, đổi khung
def test_kiem_goc_lam_tron_va_tu_choi_sai():
    assert nan.kiem_goc([[0.123456, 0.1], [0.9, 0.1], [0.9, 0.9], [-0.005, 0.9]])[0] == [0.1235, 0.1]
    assert nan.kiem_goc([[0.123456, 0.1], [0.9, 0.1], [0.9, 0.9], [-0.005, 0.9]])[3] == [0.0, 0.9]       # sát mép: kéo về trong ảnh
    with pytest.raises(ValueError, match='trái trên, phải trên'):
        nan.kiem_goc([[0.1, 0.1], [0.1, 0.9], [0.9, 0.9], [0.9, 0.1]])                   # ngược chiều
    with pytest.raises(ValueError, match='trái trên, phải trên'):
        nan.kiem_goc([[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]])                   # bắt chéo (không lồi)
    with pytest.raises(ValueError, match='quá nhỏ'):
        nan.kiem_goc([[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]])                   # 1 % ảnh
    with pytest.raises(ValueError, match='ngoài ảnh'):
        nan.kiem_goc([[0.1, 0.1], [1.5, 0.1], [0.9, 0.9], [0.1, 0.9]])
    for sai in ([[0.1, 0.1]] * 3, [[0.1, 'x']] * 4, None, [[0.1, float('nan')]] * 4):
        with pytest.raises(ValueError):
            nan.kiem_goc(sai)


@pytest.mark.parametrize('xoay', [0, 90, 180, 270])
def test_doi_khung_qua_lai_va_goc_dau_la_trai_tren(xoay):
    goc = [[0.1, 0.2], [0.8, 0.15], [0.9, 0.85], [0.2, 0.9]]
    hien = nan.doi_khung(goc, xoay, ve_goc=False)
    assert nan.doi_khung(hien, xoay, ve_goc=True) == goc
    nan.kiem_goc(hien)                                                     # vẫn đúng thứ tự trái trên → trái dưới trên ảnh đã xoay
    if xoay == 90:                                                         # góc trái dưới của ảnh gốc thành trái trên ảnh xoay phải
        assert hien[0] == [round(1 - 0.9, 4), 0.2]


def test_anh_trang_nan_rong_cao_va_mau():
    goc = nan.kiem_goc([[200 / 799, 150 / 599], [600 / 799, 150 / 599], [600 / 799, 450 / 599], [200 / 799, 450 / 599]])
    ra = Image.open(io.BytesIO(nan.anh_trang(_anh_o_do(), {'goc': goc})))
    assert abs(ra.width - 400) <= 2 and abs(ra.height - 300) <= 2
    r, g, b = ra.convert('RGB').resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    assert r > 200 and g < 60 and b < 60                                    # gần như toàn ô đỏ
    xoay = Image.open(io.BytesIO(nan.anh_trang(_anh_o_do(), {'goc': goc, 'xoay': 90})))
    assert (xoay.width, xoay.height) == (ra.height, ra.width)              # nắn rồi mới xoay
    du = _anh_o_do()
    assert nan.anh_trang(du, {}) is du and nan.anh_trang(du, {'xoay': 360}) is du
    with pytest.raises(ValueError, match='quá hẹp'):
        nan.nan(Image.new('RGB', (60, 40)), VUONG)


# ---------------------------------------------------------------- KhoTam.nan_trang, ghép PDF
def _ho_so(kho, ma_may=True):
    hs = kho.tao_ho_so('An Đức', TB, 't/p', luc=LUC)
    jpeg, w, h = ANH.chuan_hoa_anh(_anh_o_do())
    for i, loai in enumerate(('GCN', 'GCN', 'GT')):
        kho.them_trang(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{i}', luc=LUC)
    if ma_may:
        kho.ghi_goi_y(hs['id'], 'AA 00305474', False, ['AA 00305474'])
    return kho.hoan_tat(hs['id'])


def test_nan_trang_ghi_goc_giu_anh_goc_va_bia_doi(kho):
    hs = _ho_so(kho)
    bia, g2 = [t for t in hs['trang'] if t['loai'] == 'GCN']
    sha = hashlib.sha256(kho.duong_dan_anh(hs, bia).read_bytes()).hexdigest()
    rev_bia = hs['bia_rev']
    hs = kho.nan_trang(hs['id'], g2['id'], VUONG, rev=hs['rev'])                # trang 2: bìa không đổi
    assert kho.trang_cua(hs, g2['id'])['goc'] == VUONG and hs['bia_rev'] == rev_bia and not hs['can_kiem']
    hs = kho.nan_trang(hs['id'], bia['id'], VUONG)                              # bìa đổi hình: mã máy đọc thành cần kiểm
    assert hs['bia_rev'] == rev_bia + 1 and hs['can_kiem'] and hs['ly_do_kiem'] == 'bia_doi'
    assert hashlib.sha256(kho.duong_dan_anh(hs, bia).read_bytes()).hexdigest() == sha                # ảnh gốc không đổi
    assert hs['su_kien'][-1]['loai'] == 'nan_trang' and hs['su_kien'][-1]['chi_tiet']['goc'] == VUONG
    hs = kho.nan_trang(hs['id'], bia['id'], None)                               # Lấy lại ảnh gốc
    assert 'goc' not in kho.trang_cua(hs, bia['id'])
    with pytest.raises(kho_tam.RevCu):
        kho.nan_trang(hs['id'], bia['id'], VUONG, rev=hs['rev'] - 1)
    with pytest.raises(ValueError, match='trái trên'):
        kho.nan_trang(hs['id'], bia['id'], VUONG[::-1])
    kho.dat_trang_thai(hs['id'], kho_tam.DA_CHUYEN, 'chuyen')
    with pytest.raises(kho_tam.SaiTrangThai):
        kho.nan_trang(hs['id'], bia['id'], VUONG)


def test_nan_trang_ma_go_tay_khong_thanh_can_kiem(kho):
    hs = _ho_so(kho, ma_may=False)
    kho.dat_ma(hs['id'], 'AB 123456', 'giao_dien')
    bia = next(t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1)
    assert not kho.nan_trang(hs['id'], bia['id'], VUONG)['can_kiem']


def test_ghep_pdf_dung_anh_da_nan(kho, dia_ban_tam):
    hs = _ho_so(kho)
    bia = next(t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1)
    # nắn theo một dải đứng hẹp (1/4 rộng × cả cao): trang PDF đầu thành khổ dọc
    kho.nan_trang(hs['id'], bia['id'], [[0.3, 0.0], [0.55, 0.0], [0.55, 1.0], [0.3, 1.0]])
    kho.dat_ma(hs['id'], 'AA 00305474', 'giao_dien')
    kq = chuyen.chuyen_vao_ho_so_quet(kho, hs['id'], dia_ban_tam.can_dia_ban())
    assert kq['trang_thai'] == kho_tam.DA_CHUYEN, kq
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(dia_ban_tam.thu_muc_nguon_ocr('An Đức') / 'AA 00305474' / 'AA 00305474 - GCN.pdf'))
    assert pdf[0].get_width() < pdf[0].get_height() and pdf[1].get_width() > pdf[1].get_height()
    assert not (kho.root / kho_tam.THU_MUC_CHUYEN / hs['id']).exists()


# ---------------------------------------------------------------- khoanh vùng đọc mã
def test_cua_so_vung_toi_thieu_va_sat_mep():
    cua_so, khoanh = goi_y_ma.cua_so_vung([0.7, 0.85, 0.9, 0.9])               # vùng sát chữ ở góc dưới phải
    assert cua_so == pytest.approx([0.55, 0.74, 1.0, 1.0])                      # nới đủ 45 % × 26 %, không ra ngoài ảnh
    assert khoanh == pytest.approx([(0.7 - 0.55) / 0.45, (0.85 - 0.74) / 0.26, (0.9 - 0.55) / 0.45, (0.9 - 0.74) / 0.26])
    cua_so, khoanh = goi_y_ma.cua_so_vung([0.9, 0.6, 0.1, 0.1])                 # kéo ngược, vùng lớn hơn tối thiểu
    assert cua_so == pytest.approx([0.1, 0.1, 0.9, 0.6]) and khoanh == pytest.approx([0, 0, 1, 1])


def test_doc_ma_vung_chi_nhan_dong_trong_vung():
    cua_so, khoanh = goi_y_ma.cua_so_vung([0.6, 0.8, 0.9, 0.86])
    x0, y0, x1, y1 = khoanh
    trong = ['Số: AB 123456', x0 + 0.01, y0 + 0.01, x1 - 0.01, y1 - 0.01, 0.95]
    ngoai = ['CD 654321', 0.0, 0.0, 0.2, 0.05, 0.99]                             # mã khác ngoài vùng khoanh: không tính
    kq = goi_y_ma.doc_ma_vung(None, [0.6, 0.8, 0.9, 0.86], dong={'toan': [trong, ngoai], 'do': [trong]})
    assert kq == {'ma': 'AB 123456', 'ung_vien': ['AB 123456']}
    assert goi_y_ma.doc_ma_vung(None, [0.6, 0.8, 0.9, 0.86], dong=[ngoai]) == {'ma': None, 'ung_vien': []}


def test_doc_ma_vung_cat_dung_cua_so_va_bao_khi_thieu_rapidocr(monkeypatch):
    from ocr import toa_do
    co = []
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda im, luong=None: co.append(im.size) or [['AB 123456', 0.3, 0.4, 0.7, 0.6, 0.9]])
    kq = goi_y_ma.doc_ma_vung(Image.new('RGB', (1000, 1000), 'white'), [0.7, 0.8, 0.8, 0.82])
    assert kq['ma'] == 'AB 123456' and co == [(450, 260), (450, 260)]           # hai biến thể: ảnh thường + kênh đỏ
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: False)
    with pytest.raises(RuntimeError, match='RapidOCR'):
        goi_y_ma.doc_ma_vung(b'', [0, 0, 1, 1])
