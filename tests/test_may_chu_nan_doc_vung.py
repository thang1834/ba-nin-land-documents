"""Học CamScan (14/11/2026): chỉnh 4 góc trang (may_chu/nan.py + KhoTam.straighten_page — nắn lúc xem / ghép PDF, ảnh gốc giữ nguyên) và
khoanh vùng đọc mã trên ảnh bìa (code_suggestion.read_code_region — chỉ nhận dòng có tâm trong vùng khoanh)."""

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
    dia_ban_tam.save_villages(['An Đức'])
    return kho_tam.TempStore(dia_ban_tam.INTAKE_DIR)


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
    assert nan.check_root([[0.123456, 0.1], [0.9, 0.1], [0.9, 0.9], [-0.005, 0.9]])[0] == [0.1235, 0.1]
    assert nan.check_root([[0.123456, 0.1], [0.9, 0.1], [0.9, 0.9], [-0.005, 0.9]])[3] == [0.0, 0.9]       # sát mép: kéo về trong ảnh
    with pytest.raises(ValueError, match='trái trên, phải trên'):
        nan.check_root([[0.1, 0.1], [0.1, 0.9], [0.9, 0.9], [0.9, 0.1]])                   # ngược chiều
    with pytest.raises(ValueError, match='trái trên, phải trên'):
        nan.check_root([[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]])                   # bắt chéo (không lồi)
    with pytest.raises(ValueError, match='quá nhỏ'):
        nan.check_root([[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]])                   # 1 % ảnh
    with pytest.raises(ValueError, match='ngoài ảnh'):
        nan.check_root([[0.1, 0.1], [1.5, 0.1], [0.9, 0.9], [0.1, 0.9]])
    for sai in ([[0.1, 0.1]] * 3, [[0.1, 'x']] * 4, None, [[0.1, float('nan')]] * 4):
        with pytest.raises(ValueError):
            nan.check_root(sai)


@pytest.mark.parametrize('xoay', [0, 90, 180, 270])
def test_doi_khung_qua_lai_va_goc_dau_la_trai_tren(xoay):
    goc = [[0.1, 0.2], [0.8, 0.15], [0.9, 0.85], [0.2, 0.9]]
    hien = nan.change_frame(goc, xoay, draw_root=False)
    assert nan.change_frame(hien, xoay, draw_root=True) == goc
    nan.check_root(hien)                                                     # vẫn đúng thứ tự trái trên → trái dưới trên ảnh đã xoay
    if xoay == 90:                                                         # góc trái dưới của ảnh gốc thành trái trên ảnh xoay phải
        assert hien[0] == [round(1 - 0.9, 4), 0.2]


def test_anh_trang_nan_rong_cao_va_mau():
    goc = nan.check_root([[200 / 799, 150 / 599], [600 / 799, 150 / 599], [600 / 799, 450 / 599], [200 / 799, 450 / 599]])
    ra = Image.open(io.BytesIO(nan.image_page(_anh_o_do(), {'goc': goc})))
    assert abs(ra.width - 400) <= 2 and abs(ra.height - 300) <= 2
    r, g, b = ra.convert('RGB').resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    assert r > 200 and g < 60 and b < 60                                    # gần như toàn ô đỏ
    xoay = Image.open(io.BytesIO(nan.image_page(_anh_o_do(), {'goc': goc, 'xoay': 90})))
    assert (xoay.width, xoay.height) == (ra.height, ra.width)              # nắn rồi mới xoay
    du = _anh_o_do()
    assert nan.image_page(du, {}) is du and nan.image_page(du, {'xoay': 360}) is du
    with pytest.raises(ValueError, match='quá hẹp'):
        nan.straighten(Image.new('RGB', (60, 40)), VUONG)


# ---------------------------------------------------------------- KhoTam.straighten_page, ghép PDF
def _ho_so(kho, ma_may=True):
    hs = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    jpeg, w, h = ANH.normalize_image(_anh_o_do())
    for i, loai in enumerate(('GCN', 'GCN', 'GT')):
        kho.add_page(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{i}', time=LUC)
    if ma_may:
        kho.write_suggestion(hs['id'], 'AA 00305474', False, ['AA 00305474'])
    return kho.complete(hs['id'])


def test_nan_trang_ghi_goc_giu_anh_goc_va_bia_doi(kho):
    hs = _ho_so(kho)
    bia, g2 = [t for t in hs['trang'] if t['loai'] == 'GCN']
    sha = hashlib.sha256(kho.path_image(hs, bia).read_bytes()).hexdigest()
    rev_bia = hs['bia_rev']
    hs = kho.straighten_page(hs['id'], g2['id'], VUONG, rev=hs['rev'])                # trang 2: bìa không đổi
    assert kho.page_of(hs, g2['id'])['goc'] == VUONG and hs['bia_rev'] == rev_bia and not hs['can_kiem']
    hs = kho.straighten_page(hs['id'], bia['id'], VUONG)                              # bìa đổi hình: mã máy đọc thành cần kiểm
    assert hs['bia_rev'] == rev_bia + 1 and hs['can_kiem'] and hs['ly_do_kiem'] == 'bia_doi'
    assert hashlib.sha256(kho.path_image(hs, bia).read_bytes()).hexdigest() == sha                # ảnh gốc không đổi
    assert hs['su_kien'][-1]['loai'] == 'nan_trang' and hs['su_kien'][-1]['chi_tiet']['goc'] == VUONG
    hs = kho.straighten_page(hs['id'], bia['id'], None)                               # Lấy lại ảnh gốc
    assert 'goc' not in kho.page_of(hs, bia['id'])
    with pytest.raises(kho_tam.StaleRevision):
        kho.straighten_page(hs['id'], bia['id'], VUONG, rev=hs['rev'] - 1)
    with pytest.raises(ValueError, match='trái trên'):
        kho.straighten_page(hs['id'], bia['id'], VUONG[::-1])
    kho.set_status(hs['id'], kho_tam.CONVERTED, 'chuyen')
    with pytest.raises(kho_tam.WrongStatus):
        kho.straighten_page(hs['id'], bia['id'], VUONG)


def test_nan_trang_ma_go_tay_khong_thanh_can_kiem(kho):
    hs = _ho_so(kho, ma_may=False)
    kho.set_code(hs['id'], 'AB 123456', 'giao_dien')
    bia = next(t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1)
    assert not kho.straighten_page(hs['id'], bia['id'], VUONG)['can_kiem']


def test_ghep_pdf_dung_anh_da_nan(kho, dia_ban_tam):
    hs = _ho_so(kho)
    bia = next(t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1)
    # nắn theo một dải đứng hẹp (1/4 rộng × cả cao): trang PDF đầu thành khổ dọc
    kho.straighten_page(hs['id'], bia['id'], [[0.3, 0.0], [0.55, 0.0], [0.55, 1.0], [0.3, 1.0]])
    kho.set_code(hs['id'], 'AA 00305474', 'giao_dien')
    kq = chuyen.convert_in_dossier_scan(kho, hs['id'], dia_ban_tam.require_locality())
    assert kq['trang_thai'] == kho_tam.CONVERTED, kq
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(dia_ban_tam.ocr_source_folder('An Đức') / 'AA 00305474' / 'AA 00305474 - GCN.pdf'))
    assert pdf[0].get_width() < pdf[0].get_height() and pdf[1].get_width() > pdf[1].get_height()
    assert not (kho.root / kho_tam.CONVERT_DIR / hs['id']).exists()


# ---------------------------------------------------------------- khoanh vùng đọc mã
def test_cua_so_vung_toi_thieu_va_sat_mep():
    cua_so, khoanh = goi_y_ma.of_number_region([0.7, 0.85, 0.9, 0.9])               # vùng sát chữ ở góc dưới phải
    assert cua_so == pytest.approx([0.55, 0.74, 1.0, 1.0])                      # nới đủ 45 % × 26 %, không ra ngoài ảnh
    assert khoanh == pytest.approx([(0.7 - 0.55) / 0.45, (0.85 - 0.74) / 0.26, (0.9 - 0.55) / 0.45, (0.9 - 0.74) / 0.26])
    cua_so, khoanh = goi_y_ma.of_number_region([0.9, 0.6, 0.1, 0.1])                 # kéo ngược, vùng lớn hơn tối thiểu
    assert cua_so == pytest.approx([0.1, 0.1, 0.9, 0.6]) and khoanh == pytest.approx([0, 0, 1, 1])


def test_doc_ma_vung_chi_nhan_dong_trong_vung():
    cua_so, khoanh = goi_y_ma.of_number_region([0.6, 0.8, 0.9, 0.86])
    x0, y0, x1, y1 = khoanh
    trong = ['Số: AB 123456', x0 + 0.01, y0 + 0.01, x1 - 0.01, y1 - 0.01, 0.95]
    ngoai = ['CD 654321', 0.0, 0.0, 0.2, 0.05, 0.99]                             # mã khác ngoài vùng khoanh: không tính
    kq = goi_y_ma.read_code_region(None, [0.6, 0.8, 0.9, 0.86], row={'toan': [trong, ngoai], 'do': [trong]})
    assert kq == {'ma': 'AB 123456', 'ung_vien': ['AB 123456']}
    assert goi_y_ma.read_code_region(None, [0.6, 0.8, 0.9, 0.86], row=[ngoai]) == {'ma': None, 'ung_vien': []}


def test_doc_ma_vung_cat_dung_cua_so_va_bao_khi_thieu_rapidocr(monkeypatch):
    from ocr import toa_do
    co = []
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda im, luong=None: co.append(im.size) or [['AB 123456', 0.3, 0.4, 0.7, 0.6, 0.9]])
    kq = goi_y_ma.read_code_region(Image.new('RGB', (1000, 1000), 'white'), [0.7, 0.8, 0.8, 0.82])
    assert kq['ma'] == 'AB 123456' and co == [(450, 260), (450, 260)]           # hai biến thể: ảnh thường + kênh đỏ
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: False)
    with pytest.raises(RuntimeError, match='RapidOCR'):
        goi_y_ma.read_code_region(b'', [0, 0, 1, 1])
