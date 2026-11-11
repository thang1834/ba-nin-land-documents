"""Trang Nhập đơn đăng ký (ui/views/12_nhap_don.py, ui/core/don_dang_ky.py — 10/11/2026): điền ba mẫu Word của Bước 3 từ ô nhập (ô trống
thành dòng chấm, giấy tờ nộp kèm theo ô nhập; Kính gửi / địa danh theo địa bàn, ngày hôm nay — trang không có ô cho ba thứ này), HTML in
khổ A4 dựng từ file Word đã điền; trang khói thử bằng AppTest (xem trước, In đơn vẽ khung tự in, Đơn mới, Khác — gõ tay…, mẫu nhiều
thửa, loại đất nhiều mã "ODT+CLN", thời điểm chỉ năm / ngày tháng năm). Chỉ dữ liệu giả."""

import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest
from docx.shared import RGBColor

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from conftest import load_script  # noqa: E402
from core import don_dang_ky as DD  # noqa: E402

TRANG = ROOT / 'ui' / 'views' / '12_nhap_don.py'
NGAY = date(2026, 11, 10)
DC = 'Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh'


def _chu(doc):
    return [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]


def _du(**kw):
    """Ô nhập giả của một đơn đủ thông tin."""
    return {'kinh_gui': 'Ủy ban nhân dân xã Cẩm Lý', 'dia_danh': 'Cẩm Lý', 'ngay': NGAY, 'ho_ten': 'nguyễn  văn thử',
            'cccd': '001234567890', 'dia_chi': DC, 'dien_thoai': '0912345678', 'email': '', 'thua': '67', 'to': '23',
            'dia_chi_thua': DC, 'dien_tich': '150,5', 'loai_dat': 'ont', 'thoi_diem': '1993', 'thoi_han': 'Lâu dài',
            'nguon_goc': 'Nhà nước giao đất không thu tiền sử dụng đất', 'giay_to': ['CCCD', 'Giấy xác nhận của thôn', ''], **kw}


def test_mau_dat_o_dien_theo_o_nhap():
    chu = _chu(DD.tao_don('dat_o', _du()))
    assert 'Kính gửi: Ủy ban nhân dân xã Cẩm Lý' in chu                         # mẫu ghi cứng "phường Việt Yên"
    assert 'a) Họ và tên (2): NGUYỄN VĂN THỬ.' in chu                           # in hoa, gộp khoảng trắng như Bước 3
    assert 'b) Giấy tờ nhân thân/pháp nhân (3): CCCD 001234567890.' in chu
    assert f'c) Địa chỉ (4): {DC}.' in chu and f'b) Địa chỉ (5): {DC}.' in chu
    assert 'a) Thửa đất số: 67; Tờ bản đồ số: 23' in chu
    assert 'c) Diện tích (6): 150,5 m²; sử dụng chung: ....... m²; sử dụng riêng: 150,5 m².' in chu
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất ở (ONT), từ thời điểm 1993' in chu      # mã gõ thường → chữ hoa
    assert '(1) CCCD' in chu and '(2) Giấy xác nhận của thôn' in chu and f'(3){DD.DONG_CHAM}' in chu
    assert any(x.startswith('Cẩm Lý, ngày 10 tháng 11 năm 2026') for x in chu)
    assert not any('{{' in x or 'Việt Yên' in x for x in chu)


def test_o_trong_in_dong_cham_de_viet_tay():
    chu = _chu(DD.tao_don('nn1', {'ngay': NGAY, 'giay_to': ['', '', '']}))
    assert f'a) Họ và tên (2): {DD.CHO_DAI}.' in chu
    assert f'b) Giấy tờ nhân thân/pháp nhân (3): CCCD {DD.CHO_DAI}.' in chu
    assert f'a) Thửa đất số: {DD.CHO_NGAN}; Tờ bản đồ số: {DD.CHO_NGAN}' in chu
    assert any(x.startswith(f'd) Điện thoại liên hệ (nếu có): {DD.CHO_DAI} Hộp thư') for x in chu)
    assert f'(1){DD.DONG_CHAM}' in chu                                         # xóa chữ CCCD ở ô (1) → dòng chấm
    assert not any('{{' in x for x in chu)


def test_mau_nhieu_thua_dem_thua_bang_va_dia_danh():
    thua = [{'thua': '1', 'to': '201', 'dia_chi': DC, 'dien_tich': '300', 'loai_dat': 'luc', 'thoi_han': '50 năm', 'nguon_goc': ''},
            {'thua': '5', 'to': '202', 'dia_chi': None, 'dien_tich': float('nan'), 'loai_dat': None, 'thoi_han': None,
             'nguon_goc': None},
            dict.fromkeys(('thua', 'to', 'dia_chi', 'dien_tich', 'loai_dat', 'thoi_han', 'nguon_goc'))]     # dòng trống của bảng: bỏ
    doc = DD.tao_don('nnN', _du(cac_thua=thua))
    assert '    Tổng số thửa đất: 2.' in _chu(doc)
    bang = doc.tables[-1]
    assert [c.text for c in bang.rows[2].cells] == ['1', '1', '201', DC, '300', 'LUC', '50 năm', '']
    assert [c.text for c in bang.rows[3].cells][:6] == ['2', '5', '202', '', '', '']
    assert bang.rows[-1].cells[0].text.startswith('Cẩm Lý, ngày 10 tháng 11 năm 2026')       # theo ô Địa danh
    assert bang.rows[2].cells[3].paragraphs[0].runs[0].font.color.rgb is None                 # in cho dân ký: địa chỉ không tô đỏ
    assert DD.ten_file('nnN', _du(cac_thua=thua)) == 'Don_nguyễn_văn_thử_2_thua.docx'
    assert DD.ten_file('dat_o', _du()) == 'Don_nguyễn_văn_thử_To23_Thua67.docx'
    assert DD.ten_file('dat_o', {}) == 'Don_dang_ky.docx'


def test_buoc3_bang_thua_mac_dinh_to_do_va_dia_danh_theo_dia_ban():
    """create_land_table thêm dia_danh / mau_dia_chi cho trang Nhập đơn; mặc định như Bước 3: địa chỉ tô đỏ, địa danh theo địa bàn
    (dia_danh_mac_dinh)."""
    import config
    from docx import Document
    b3 = load_script('3_generate_forms.py')
    doc = Document(config.WORD_NN_NHIEU_THUA)
    b3.create_land_table(doc, [{'so_thua': '1', 'so_to': '2', 'dia_chi': 'TDP X', 'dien_tich': '10', 'loai_dat': 'LUC'}], 1, 2, 2026)
    bang = doc.tables[-1]
    assert bang.rows[2].cells[3].paragraphs[0].runs[0].font.color.rgb == RGBColor(255, 0, 0)
    assert bang.rows[-1].cells[0].text.startswith(f'{b3.dia_danh_mac_dinh()}, ngày 1 tháng 2 năm 2026')


def test_html_in_kho_a4_tach_trang_va_thoat_chu():
    doc = DD.tao_don('nnN', _du(ho_ten='<b>Lê</b> & co', cac_thua=[{'thua': '1', 'to': '2'}]))
    h = DD.html_don(doc, 'Don_<x>')
    assert '@page { size: A4; margin: 0; }' in h                          # lề 0: trình duyệt không in đầu / chân trang
    assert 'padding: 20.1mm 20.1mm 20.1mm 30mm' in h                      # lề của mẫu: trái 3 cm, còn lại 2 cm
    assert h.count('<div class="to">') == 2                               # trang đơn + trang Danh sách các thửa đất (ngắt trang)
    assert '&lt;B&gt;LÊ&lt;/B&gt; &amp; CO' in h and '<B>' not in h      # chữ người gõ không thành thẻ HTML
    assert '<title>Don_&lt;x&gt;</title>' in h
    assert 'window.print()' not in h and 'window.print()' in DD.html_don(doc, tu_in=True)
    assert DD.html_don(DD.tao_don('dat_o', _du())).count('<div class="to">') == 1


def test_loai_dat_theo_mau():
    nn = [m for m, _ in DD.loai_dat('nn1')]
    assert {'LUC', 'LUK', 'HNK', 'CLN', 'NTS'} <= set(nn) and not {'ONT', 'ODT', 'NNP'} & set(nn)
    assert [m for m, _ in DD.loai_dat('dat_o')] == ['ONT', 'ODT', *nn]       # đất ở trước, rồi mã NNP để ghép đất ở + vườn
    assert DD.loai_dat('nnN') == DD.loai_dat('nn1')


def test_loai_dat_ghep_va_thoi_diem_ngay():
    """Ô Mục đích sử dụng chọn nhiều mã → 'ODT+CLN' như GCN (mã gõ thường, khoảng trắng quanh + đều chuẩn lại); chữ gõ tay không
    phải mã giữ nguyên. Thời điểm chọn trên lịch (date) in dd/mm/yyyy, năm gõ tay giữ nguyên (10/11/2026, người dùng yêu cầu)."""
    chu = _chu(DD.tao_don('dat_o', _du(loai_dat='odt + cln', thoi_diem=date(1993, 10, 5))))
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất ở (ODT+CLN), từ thời điểm 05/10/1993' in chu
    chu = _chu(DD.tao_don('nn1', _du(loai_dat='Đất trồng cây + ao', thoi_diem='trước 1980')))
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất trồng cây + ao, từ thời điểm: trước 1980' in chu
    chu = _chu(DD.tao_don('nn1', _du(loai_dat='', thoi_diem=None)))
    assert f'd) Đang sử dụng/quản lý vào mục đích (7): {DD.CHO_NGAN}, từ thời điểm: {DD.CHO_NGAN}' in chu


def test_mac_dinh_theo_dia_ban(dia_ban_tam, monkeypatch):
    assert DD.kinh_gui_mac_dinh() == 'Ủy ban nhân dân phường Việt Yên'      # địa bàn không cấu hình: chữ sẵn trong mẫu
    assert DD.loai_dat_mac_dinh('dat_o') is None and DD.dia_danh_mac_dinh() == 'p'
    monkeypatch.setitem(dia_ban_tam.DIA_CHI_2_CAP, 't/p', {'xa_moi': 'Xã Thử Nghiệm', 'tinh_moi': 'Tỉnh Thử'})
    assert DD.kinh_gui_mac_dinh() == 'Ủy ban nhân dân xã Thử Nghiệm'
    assert DD.loai_dat_mac_dinh('dat_o') == 'ONT' and DD.loai_dat_mac_dinh('nn1') is None


def test_khong_truyen_kinh_gui_dia_danh_ngay_thi_theo_dia_ban_va_hom_nay(dia_ban_tam, monkeypatch):
    """Trang không có ô Kính gửi / Địa danh / Ngày (bỏ 10/11/2026): tao_don lấy theo địa bàn đang chọn và hôm nay."""
    monkeypatch.setitem(dia_ban_tam.DIA_CHI_2_CAP, 't/p', {'xa_moi': 'Xã Thử Nghiệm', 'tinh_moi': 'Tỉnh Thử'})
    h = date.today()
    for mau in DD.MAU:
        d = {k: v for k, v in _du(cac_thua=[{'thua': '1', 'to': '2'}]).items() if k not in ('kinh_gui', 'dia_danh', 'ngay')}
        doc = DD.tao_don(mau, d)
        chu = _chu(doc)
        assert 'Kính gửi: Ủy ban nhân dân xã Thử Nghiệm' in chu
        assert any(x.startswith(f'p, ngày {h.day} tháng {h.month} năm {h.year}') for x in chu), mau


# --------------------------------------------------------------------------------------------------------------------------------
# Trang (AppTest)
# --------------------------------------------------------------------------------------------------------------------------------
def _trang(dia_ban_tam, thon=('An Đức', 'Chợ Sa')):
    if thon:
        (dia_ban_tam.DIA_BAN_DIR / 'thon.json').write_text(json.dumps({'thon': list(thon)}, ensure_ascii=False), encoding='utf-8')
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _xem(at, i=0):
    """HTML của khung thứ i (0 = bản xem trước, 1 = khung tự in sau khi bấm In đơn)."""
    return at.get('iframe')[i].proto.srcdoc


def test_trang_xem_truoc_in_don_va_don_moi(dia_ban_tam):
    at = _trang(dia_ban_tam)
    dc = at.selectbox(key='nd_dia_chi')
    assert dc.options == ['—', 'Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t', 'Khác — gõ tay…']      # theo thon.json, mục trống đầu
    assert at.text_input(key='nd_gt1').value == 'CCCD'
    assert not at.date_input and not {'Kính gửi', 'Địa danh (dòng ký)'} & {o.label for o in at.text_input}     # theo địa bàn, hôm nay
    at.text_input(key='nd_ho_ten').input('nguyễn văn thử')
    dc.set_value('Thôn Chợ Sa, p, t')
    at.text_input(key='nd_thua').input('67')
    at.run()
    assert 'NGUYỄN VĂN THỬ' in _xem(at) and 'Thôn Chợ Sa, p, t' in _xem(at) and 'window.print()' not in _xem(at)
    h = date.today()
    assert f'p, ngày {h.day} tháng {h.month} năm {h.year}' in re.sub(r'<[^>]+>', '', _xem(at))     # địa danh theo địa bàn, hôm nay
    assert len(at.get('iframe')) == 1
    at.button(key='nd_in').click().run()                                   # lượt của cú bấm: thêm khung tự mở hộp in
    assert len(at.get('iframe')) == 2 and 'window.print()' in _xem(at, 1) and 'NGUYỄN VĂN THỬ' in _xem(at, 1)
    at.run()
    assert len(at.get('iframe')) == 1                                      # lượt sau không bấm: không in lại
    at.button(key='nd_moi').click().run()
    assert at.text_input(key='nd_ho_ten').value == '' and at.text_input(key='nd_thua').value == ''
    assert at.text_input(key='nd_gt1').value == 'CCCD'
    assert at.selectbox(key='nd_dia_chi').value == 'Thôn Chợ Sa, p, t'     # giữ địa chỉ thôn: đơn thường thu theo thôn
    assert 'NGUYỄN VĂN THỬ' not in _xem(at) and not at.warning
    at.selectbox(key='nd_dia_chi').set_value('Khác — gõ tay…').run()
    at.text_input(key='nd_dia_chi_go').input('Số 5, phường Kinh Bắc, tỉnh Bắc Ninh').run()
    assert 'Số 5, phường Kinh Bắc, tỉnh Bắc Ninh' in _xem(at)
    at.selectbox(key='nd_mau').set_value('nnN').run()
    assert not at.exception, at.exception
    assert at.dataframe and _xem(at).count('<div class="to">') == 2       # bảng thửa; đơn + Danh sách các thửa đất


def test_trang_loai_dat_nhieu_ma_va_thoi_diem(dia_ban_tam, monkeypatch):
    """Mẫu đất ở của xã: ô Mục đích sử dụng chọn sẵn ONT, chọn thêm CLN → "Đất ở (ONT+CLN)"; Khác — gõ tay… mở ô mã, ghép sau. Ô thời
    điểm: Chỉ năm (ô chữ) ↔ Ngày tháng năm (ô lịch, đơn in dd/mm/yyyy). Đơn mới: loại đất về mã chọn sẵn, ngày trống, giữ kiểu."""
    monkeypatch.setitem(dia_ban_tam.DIA_CHI_2_CAP, 't/p', {'xa_moi': 'Xã Thử Nghiệm', 'tinh_moi': 'Tỉnh Thử'})
    at = _trang(dia_ban_tam)
    ms = at.multiselect(key='nd_loai_ds_dat_o')
    assert ms.value == ['ONT'] and ms.options[:2] == ['ONT — Đất ở tại nông thôn', 'ODT — Đất ở tại đô thị']
    assert 'CLN — Đất trồng cây lâu năm' in ms.options and ms.options[-1] == 'Khác — gõ tay…'
    ms.select('CLN').run()
    assert '>Đất ở (ONT+CLN)<' in _xem(at)                                 # ô đã điền là chữ đậm (thẻ span riêng) trong bản xem trước
    assert 'nd_loai_ds_dat_o_go' not in [t.key for t in at.text_input]
    at.multiselect(key='nd_loai_ds_dat_o').select('Khác — gõ tay…').run()
    at.text_input(key='nd_loai_ds_dat_o_go').input('tmd').run()
    assert '>Đất ở (ONT+CLN+TMD)<' in _xem(at)                             # mã gõ tay ghép sau, chữ hoa
    assert at.radio(key='nd_thoi_diem_kieu').value == 'Chỉ năm'
    at.text_input(key='nd_thoi_diem').input('1993').run()
    assert '>1993<' in _xem(at)
    at.radio(key='nd_thoi_diem_kieu').set_value('Ngày tháng năm').run()
    assert 'nd_thoi_diem' not in [t.key for t in at.text_input] and at.date_input(key='nd_thoi_diem_ngay').value is None
    at.date_input(key='nd_thoi_diem_ngay').set_value(date(1993, 10, 5)).run()
    assert '>05/10/1993<' in _xem(at)
    at.button(key='nd_moi').click().run()
    assert at.multiselect(key='nd_loai_ds_dat_o').value == ['ONT'] and at.date_input(key='nd_thoi_diem_ngay').value is None
    assert at.radio(key='nd_thoi_diem_kieu').value == 'Ngày tháng năm' and not at.warning
    assert '>Đất ở (ONT)<' in _xem(at) and 'TMD' not in _xem(at) and '05/10/1993' not in _xem(at)
    at.selectbox(key='nd_mau').set_value('nn1').run()                        # mẫu nông nghiệp: ô riêng, mã NNP, không chọn sẵn
    ms = at.multiselect(key='nd_loai_ds_nn1')
    assert ms.value == [] and ms.options[0] == 'CHN — Đất trồng cây hàng năm' and not at.exception


def test_trang_chua_co_danh_sach_thon(dia_ban_tam):
    at = _trang(dia_ban_tam, thon=())
    assert at.selectbox(key='nd_dia_chi').options == ['—', 'Khác — gõ tay…']
    assert any('chưa có danh sách thôn' in c.value for c in at.caption)


def test_trang_bao_loi_khi_thieu_mau(dia_ban_tam, monkeypatch, tmp_path):
    monkeypatch.setattr(dia_ban_tam, 'WORD_DAT_O', tmp_path / 'khong_co.docx')
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('Không điền được mẫu đơn' in e.value and 'khong_co.docx' in e.value for e in at.error)
    assert not at.get('iframe')


# --------------------------------------------------------------------------------------------------------------------------------
# CCCD + chữ ký từ điện thoại, PDF, lưu vào hồ sơ quét (10/11/2026) — ảnh giả, mã QR giả
# --------------------------------------------------------------------------------------------------------------------------------
QR_GIA = '001234567890|123456789|Nguyễn Văn Thử|01011990|Nam|Thôn An Đức, Xã Cẩm Lý|15082021'


def _the_gia(qr=QR_GIA):
    """JPEG thẻ giả 856 × 540 có mã QR kiểu CCCD gắn chip (dữ liệu giả)."""
    import io
    segno = pytest.importorskip('segno')
    from PIL import Image, ImageDraw
    the = Image.new('RGB', (856, 540), (225, 235, 245))
    ImageDraw.Draw(the).rectangle([0, 0, 855, 539], outline=(90, 90, 90), width=3)
    if qr:
        b = io.BytesIO()
        segno.make(qr, error='m').save(b, kind='png', scale=5, border=1)
        the.paste(Image.open(b).convert('RGB').resize((170, 170)), (650, 40))
    b = io.BytesIO()
    the.save(b, 'JPEG', quality=92)
    return b.getvalue()


def _chu_ky_gia():
    import io
    from PIL import Image, ImageDraw
    k = Image.new('RGBA', (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(k).line([(30, 150), (200, 40), (380, 170), (560, 60)], fill=(0, 0, 0, 255), width=7)
    b = io.BytesIO()
    k.save(b, 'PNG')
    return b.getvalue()


def test_don_co_chu_ky_va_trang_cccd():
    the, ky = _the_gia(qr=None), _chu_ky_gia()
    doc = DD.tao_don('dat_o', _du(chu_ky=ky, anh_cccd=(the, the)))
    h = DD.html_don(doc)
    assert h.count('<img') == 3 and h.count('<div class="to">') == 2             # chữ ký + hai mặt thẻ; trang CCCD riêng
    assert 'width:85.60mm' in h                                                   # thẻ đúng cỡ thật
    chu = _chu(doc)
    assert any(x.endswith('\nNGUYỄN VĂN THỬ') for x in chu)                       # họ tên in hoa dưới chữ ký (cuối ô ký)
    trong = sum(1 for p in DD.tao_don('dat_o', _du()).paragraphs if not p.text.strip())
    assert sum(1 for p in doc.paragraphs if not p.text.strip()) < trong + 3        # bớt dòng trống đầu đơn để khối ký vừa trang
    nhieu = DD.html_don(DD.tao_don('nnN', _du(chu_ky=ky, cac_thua=[{'thua': '1', 'to': '2'}])))
    assert nhieu.count('<img') == 2                                               # khối ký trang đơn + cuối Danh sách các thửa
    assert DD.html_don(DD.tao_don('nn1', _du())).count('<img') == 0              # không có ảnh: đơn như cũ


def test_ma_ho_so_va_tach_pdf(tmp_path):
    import io
    from pypdf import PdfReader
    assert DD.ma_ho_so('dat_o', _du(), '07519') == 'CHUACOGIAY_07519_23_67'
    assert DD.ma_ho_so('nnN', _du(cac_thua=[{'thua': '5', 'to': '9'}]), '07519') == 'CHUACOGIAY_07519_9_5'
    assert DD.ma_ho_so('dat_o', _du(), '') == '' and DD.ma_ho_so('nn1', _du(thua=''), '07519') == ''
    from conftest import pdf_gia
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=3).read_bytes()
    don, gt = DD.tach_pdf(pdf)
    assert len(PdfReader(io.BytesIO(don)).pages) == 2 and len(PdfReader(io.BytesIO(gt)).pages) == 1
    assert DD.tach_pdf(pdf_gia(tmp_path / 'b.pdf').read_bytes())[1] is None


def test_luu_ho_so_vao_thu_muc_quet_va_tu_choi_trung(dia_ban_tam):
    dd = dia_ban_tam.can_dia_ban()
    rel = DD.luu_ho_so(b'%PDF-don', b'%PDF-gt', 'CHUACOGIAY_07519_23_67', 'An Đức', dd)
    goc = dia_ban_tam.thu_muc_nguon_ocr('An Đức', dd['INPUT_HO_SO']) / 'CHUACOGIAY_07519_23_67'
    assert (goc / 'CHUACOGIAY_07519_23_67 - GCN.pdf').read_bytes() == b'%PDF-don'
    assert (goc / 'CHUACOGIAY_07519_23_67 - GT.pdf').read_bytes() == b'%PDF-gt'
    assert rel.endswith('/CHUACOGIAY_07519_23_67') and not any(p.name.startswith('.') for p in goc.parent.iterdir())
    with pytest.raises(ValueError, match='Đã có thư mục'):
        DD.luu_ho_so(b'x', b'y', 'CHUACOGIAY_07519_23_67', 'An Đức', dd)


@pytest.mark.skipif(not DD.tim_trinh_duyet(), reason='máy không có Edge / Chrome')
def test_pdf_tu_html_don_va_trang_cccd():
    import io
    from pypdf import PdfReader
    doc = DD.tao_don('dat_o', _du(chu_ky=_chu_ky_gia(), anh_cccd=(_the_gia(qr=None), _the_gia(qr=None))))
    don, gt = DD.tach_pdf(DD.pdf_tu_html(DD.html_don(doc)))
    assert len(PdfReader(io.BytesIO(don)).pages) == 1                            # vừa một trang A4 (thu vừa trang khi dư ít)
    assert len(PdfReader(io.BytesIO(gt)).pages) == 1


def test_trang_nhan_anh_dien_thoai_tu_dien_va_don_moi(dia_ban_tam):
    pytest.importorskip('cv2')
    from may_chu import don as DON
    at = _trang(dia_ban_tam)
    kd = DON.KhoDon(dia_ban_tam.HE_THONG_TIEP_NHAN)
    id_ = at.session_state['nd_don_id']
    assert kd.hien_tai() == id_                                                   # trang mở là đơn đang mở của máy
    assert not [b for b in at.button if b.key == 'nd_luu']                        # chưa có chữ ký + thẻ: chưa có nút Lưu
    for loai, anh in (('truoc', _the_gia()), ('sau', _the_gia(qr=None)), ('chu_ky', _chu_ky_gia())):
        kd.luu_anh(id_, loai, anh)                                                # như máy chủ nhận ảnh điện thoại gửi
    at.run()
    assert not at.exception, at.exception
    assert at.text_input(key='nd_ho_ten').value == 'Nguyễn Văn Thử' and at.text_input(key='nd_cccd').value == '001234567890'
    h = _xem(at)
    assert h.count('<img') == 3 and h.count('<div class="to">') == 2 and 'NGUYỄN VĂN THỬ' in h
    assert [b for b in at.button if b.key == 'nd_luu']
    at.text_input(key='nd_ho_ten').input('Nguyễn Văn Sửa').run()                  # sửa tay sau khi tự điền: lượt sau không ghi đè
    assert at.text_input(key='nd_ho_ten').value == 'Nguyễn Văn Sửa'
    at.button(key='nd_moi').click().run()
    assert at.session_state['nd_don_id'] != id_ and kd.hien_tai() == at.session_state['nd_don_id']
    assert '<img' not in _xem(at)                                                 # đơn mới: không còn ảnh người trước


def test_hop_thu_trong_in_dong_cham():
    """Ô hộp thư điện tử bỏ trống in dòng chấm như các ô khác (người dùng 10/11/2026: "phần hộp thư thiếu ...."); có thì in đúng chữ."""
    chu = _chu(DD.tao_don('dat_o', _du(email='')))
    assert any(x.startswith('d) Điện thoại liên hệ (nếu có):') and x.rstrip(' .').endswith(f'Hộp thư điện tử (nếu có): {DD.CHO_DAI}'.rstrip(' .'))
               for x in chu)
    assert any('Hộp thư điện tử (nếu có): a@b.vn' in x for x in _chu(DD.tao_don('dat_o', _du(email='a@b.vn'))))
