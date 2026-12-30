"""Trang Nhập đơn đăng ký, phần lõi (ui/core/don_dang_ky.py — 10/11/2026): điền ba mẫu Word của Bước 3 từ ô nhập (ô trống thành dòng
chấm, dòng Kính gửi và giấy tờ nộp kèm theo ô nhập), HTML in khổ A4 dựng từ file Word đã điền, mẫu nhiều thửa, loại đất nhiều mã
"ODT+CLN", thời điểm chỉ năm / ngày tháng năm. Trang (AppTest) bỏ cùng giao diện Streamlit — tests/api/test_api_nhap_don.py kiểm ở
tầng API. Chỉ dữ liệu giả."""



import sys
from datetime import date
from pathlib import Path

import pytest
from docx.shared import RGBColor


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from conftest import load_script  # noqa: E402
from core import don_dang_ky as DD  # noqa: E402

NGAY = date(2026, 11, 10)
DC = 'Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh'


def _chu(doc):
    return [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]


def _du(**kw):
    """Ô nhập giả của một đơn đủ thông tin."""
    return {'kinh_gui': 'Ủy ban nhân dân xã Cẩm Lý', 'dia_danh': 'Cẩm Lý', 'ngay': NGAY, 'ho_ten': 'nguyễn  văn thử',
            'cccd': '001234567890', 'dia_chi': DC, 'dien_thoai': '0912345678', 'email': '', 'thua': '67', 'to': '23',
            'dia_chi_thua': DC, 'dien_tich': '150,5', 'loai_dat': 'ont', 'thoi_diem': '1993', 'thoi_han': 'Lâu dài',
            'nguon_goc': 'Nhà nước giao đất không thu tiền sử dụng đất', 'giay_to': ['CCCD', 'Giấy xác nhận của thôn', ''], **kw}


def test_mau_dat_o_dien_theo_o_nhap():
    chu = _chu(DD.create_form('dat_o', _du()))
    assert 'Kính gửi: Ủy ban nhân dân xã Cẩm Lý' in chu                         # mẫu ghi cứng "phường Việt Yên"
    assert f'a) Họ và tên (2): NGUYỄN VĂN THỬ, năm sinh: {DD.BLANK_BIRTH_YEAR}.' in chu   # in hoa như Bước 3; năm sinh trống → chấm (PL01)
    assert 'b) Giấy tờ nhân thân/pháp nhân (3): CCCD 001234567890.' in chu
    assert f'c) Địa chỉ (4): {DC}.' in chu and f'b) Địa chỉ (5): {DC}.' in chu
    assert 'a) Thửa đất số: 67; Tờ bản đồ số: 23' in chu
    assert f'c) Diện tích (6): 150,5 m²: sử dụng chung: {DD.BLANK_SHARED} m²; sử dụng riêng: 150,5 m².' in chu   # PL01 (16/11/2026)
    assert f'    Diện tích quản lý: {DD.BLANK_NARROW} m²' in chu                    # chỉ người quản lý đất ghi — người kê khai là người sử dụng
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất ở (ONT), từ thời điểm: 1993' in chu     # mã gõ thường → chữ hoa
    assert 'đ) Thời hạn đề nghị được sử dụng đất (8): Lâu dài' in chu              # mẫu ghi "d) … để nghị"
    assert '(1) CCCD' in chu and '(2) Giấy xác nhận của thôn' in chu and f'(3){DD.DOTTED_LINE}' in chu
    assert any(x.startswith('Cẩm Lý, ngày 10 tháng 11 năm 2026') for x in chu)
    assert not any('{{' in x or 'Việt Yên' in x for x in chu)


def test_o_trong_in_dong_cham_de_viet_tay():
    chu = _chu(DD.create_form('nn1', {'ngay': NGAY, 'giay_to': ['', '', '']}))
    assert f'a) Họ và tên (2): {DD.BLANK_NAME}, năm sinh: {DD.BLANK_BIRTH_YEAR}.' in chu
    assert f'b) Giấy tờ nhân thân/pháp nhân (3): CCCD {DD.BLANK_ID_CARD}.' in chu
    assert f'a) Thửa đất số: {DD.BLANK_SHORT}; Tờ bản đồ số: {DD.BLANK_SHORT}' in chu
    assert f'd) Điện thoại liên hệ (nếu có): {DD.BLANK_PHONE} Hộp thư điện tử (nếu có): {DD.BLANK_EMAIL}' in chu
    assert f'(1){DD.DOTTED_LINE}' in chu                                         # xóa chữ CCCD ở ô (1) → dòng chấm
    assert not any('{{' in x for x in chu)


def test_mau_nhieu_thua_dem_thua_bang_va_dia_danh():
    thua = [{'thua': '1', 'to': '201', 'dia_chi': DC, 'dien_tich': '300', 'loai_dat': 'luc', 'thoi_han': '50 năm', 'nguon_goc': ''},
            {'thua': '5', 'to': '202', 'dia_chi': None, 'dien_tich': float('nan'), 'loai_dat': None, 'thoi_han': None,
             'nguon_goc': None},
            dict.fromkeys(('thua', 'to', 'dia_chi', 'dien_tich', 'loai_dat', 'thoi_han', 'nguon_goc'))]     # dòng trống của bảng: bỏ
    doc = DD.create_form('nnN', _du(cac_thua=thua))
    assert '    Tổng số thửa đất: 2.' in _chu(doc)
    bang = doc.tables[-1]
    assert [c.text for c in bang.rows[2].cells] == ['1', '1', '201', DC, '300,0', 'LUC', '50 năm', '']   # diện tích một chữ số thập phân (PL01 (6))
    assert [c.text for c in bang.rows[3].cells][:6] == ['2', '5', '202', '', '', '']
    assert bang.rows[-1].cells[0].text.startswith('Cẩm Lý, ngày 10 tháng 11 năm 2026')       # theo ô Địa danh
    assert bang.rows[2].cells[3].paragraphs[0].runs[0].font.color.rgb is None                 # in cho dân ký: địa chỉ không tô đỏ
    assert DD.form_filename('nnN', _du(cac_thua=thua)) == 'Don_nguyễn_văn_thử_2_thua.docx'
    assert DD.form_filename('dat_o', _du()) == 'Don_nguyễn_văn_thử_To23_Thua67.docx'
    assert DD.form_filename('dat_o', {}) == 'Don_dang_ky.docx'


def test_dong_chi_co_dia_chi_la_dong_chua_nhap():
    """Lưới nhiều thửa điền sẵn địa chỉ thôn cho mọi dòng (người dùng 11/11/2026: "sao cột địa chỉ vẫn chưa tự fill vào vậy"; mở sẵn 10
    dòng) → dòng chỉ có địa chỉ là dòng chưa nhập: không vào bảng, không tính tổng số thửa, không vào tên file. Dòng có thêm bất kỳ ô
    nào khác (kể cả chỉ diện tích) vẫn là một thửa."""
    thua = [{'thua': '1', 'to': '201', 'dia_chi': DC}, {'thua': '', 'to': ' ', 'dia_chi': DC, 'dien_tich': None},
            {'dia_chi': DC}, {'dia_chi': DC, 'dien_tich': '120'}] + [{'thua': '', 'to': '', 'dia_chi': DC}] * 6
    assert [t.get('thua', '') + '|' + str(t.get('dien_tich') or '') for t in DD.entered_parcels({'cac_thua': thua})] == ['1|', '|120']
    doc = DD.create_form('nnN', _du(cac_thua=thua))
    assert '    Tổng số thửa đất: 2.' in _chu(doc)
    assert len(doc.tables[-1].rows) == 2 + 2 + 1                         # tiêu đề + dòng số cột, hai thửa, khối ký
    assert DD.form_filename('nnN', _du(cac_thua=thua)) == 'Don_nguyễn_văn_thử_2_thua.docx'
    assert DD.entered_parcels({'cac_thua': [{'dia_chi': DC}] * 10}) == []
    # thời hạn + nguồn gốc mặc định trang điền sẵn cho mọi dòng (20/11/2026): dòng chỉ có các ô đó vẫn là dòng chưa nhập
    dien_san = {'dia_chi': DC, 'thoi_han': 'Lâu dài', 'nguon_goc': 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền'}
    assert DD.entered_parcels({'cac_thua': [{**dien_san, 'thua': '5', 'to': '7'}] + [dien_san] * 9}) == [{**dien_san, 'thua': '5', 'to': '7'}]


def test_buoc3_bang_thua_mac_dinh_to_do_va_dia_danh_theo_dia_ban():
    """create_land_table thêm dia_danh / mau_dia_chi cho trang Nhập đơn; mặc định như Bước 3: địa chỉ tô đỏ, địa danh theo địa bàn
    (locality_list_default)."""
    import config
    from docx import Document
    b3 = load_script('don_word.py')
    doc = Document(config.WORD_NN_MANY_PARCELS)
    b3.create_land_table(doc, [{'so_thua': '1', 'so_to': '2', 'dia_chi': 'TDP X', 'dien_tich': '10', 'loai_dat': 'LUC'}], 1, 2, 2026)
    bang = doc.tables[-1]
    assert bang.rows[2].cells[3].paragraphs[0].runs[0].font.color.rgb == RGBColor(255, 0, 0)
    assert bang.rows[-1].cells[0].text.startswith(f'{b3.locality_list_default()}, ngày 01 tháng 02 năm 2026')


def test_html_in_kho_a4_tach_trang_va_thoat_chu():
    doc = DD.create_form('nnN', _du(ho_ten='<b>Lê</b> & co', cac_thua=[{'thua': '1', 'to': '2'}]))
    h = DD.form_html(doc, 'Don_<x>')
    assert '@page { size: A4; margin: 0; }' in h                          # lề 0: trình duyệt không in đầu / chân trang
    assert 'padding: 20.1mm 20.1mm 20.1mm 30mm' in h                      # lề của mẫu: trái 3 cm, còn lại 2 cm
    assert h.count('<div class="to">') == 1                               # trang đơn
    # trang Danh sách các thửa đất: phần khổ ngang riêng (27/11/2026), lề LE_NGANG_MM
    le = DD.LANDSCAPE_MARGIN_MM
    assert h.count(f'<div class="to ngang" style="padding:{le}mm {le}mm {le}mm {le}mm">') == 1
    assert '&lt;B&gt;LÊ&lt;/B&gt; &amp; CO' in h and '<B>' not in h      # chữ người gõ không thành thẻ HTML
    assert '<title>Don_&lt;x&gt;</title>' in h
    assert 'window.print()' not in h and 'window.print()' in DD.form_html(doc, auto_print=True)
    assert DD.form_html(DD.create_form('dat_o', _du())).count('<div class="to">') == 1


def test_loai_dat_theo_mau():
    nn = [m for m, _ in DD.land_types('nn1')]
    assert {'LUC', 'LUK', 'HNK', 'CLN', 'NTS'} <= set(nn) and not {'ONT', 'ODT', 'NNP'} & set(nn)
    assert [m for m, _ in DD.land_types('dat_o')] == ['ONT', 'ODT', *nn]       # đất ở trước, rồi mã NNP để ghép đất ở + vườn
    assert DD.land_types('nnN') == DD.land_types('nn1')


def test_loai_dat_ghep_va_thoi_diem_ngay():
    """Ô Mục đích sử dụng chọn nhiều mã → 'ODT+CLN' như GCN (mã gõ thường, khoảng trắng quanh + đều chuẩn lại); chữ gõ tay không
    phải mã giữ nguyên. Thời điểm chọn trên lịch (date) in dd/mm/yyyy, năm gõ tay giữ nguyên (10/11/2026, người dùng yêu cầu)."""
    chu = _chu(DD.create_form('dat_o', _du(loai_dat='odt + cln', thoi_diem=date(1993, 10, 5))))
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất ở (ODT+CLN), từ thời điểm: 05/10/1993' in chu
    chu = _chu(DD.create_form('nn1', _du(loai_dat='Đất trồng cây + ao', thoi_diem='trước 1980')))
    assert 'd) Đang sử dụng/quản lý vào mục đích (7): Đất trồng cây + ao, từ thời điểm: trước 1980' in chu
    chu = _chu(DD.create_form('nn1', _du(loai_dat='', thoi_diem=None)))
    assert f'd) Đang sử dụng/quản lý vào mục đích (7): {DD.BLANK_NARROW}, từ thời điểm: {DD.BLANK_NARROW}' in chu


def test_mac_dinh_theo_dia_ban(dia_ban_tam, monkeypatch):
    assert DD.default_addressee() == 'Ủy ban nhân dân phường Việt Yên'      # địa bàn không cấu hình: chữ sẵn trong mẫu
    assert DD.default_land_type('dat_o') is None and DD.default_place() == 'p'
    monkeypatch.setitem(dia_ban_tam.ADDRESS_2_LEVEL, 't/p', {'xa_moi': 'Xã Thử Nghiệm', 'tinh_moi': 'Tỉnh Thử'})
    assert DD.default_addressee() == 'Ủy ban nhân dân xã Thử Nghiệm'
    assert DD.default_land_type('dat_o') == 'ONT' and DD.default_land_type('nn1') is None


def test_ngay_thang_theo_nghi_dinh_30():
    """Dòng ký theo Nghị định 30/2020/NĐ-CP: ngày < 10 và tháng 1, 2 ghi thêm số 0; tháng 3–12 giữ nguyên."""
    b3 = DD._word_form_module()
    assert [b3.number_date(n) for n in (1, 9, 10, 31)] == ['01', '09', '10', '31']
    assert [b3.number_month(n) for n in (1, 2, 3, 10, 12)] == ['01', '02', '3', '10', '12']
    for mau in DD.FORM_TYPES:
        doc = DD.create_form(mau, _du(ngay=date(2026, 2, 5), cac_thua=[{'thua': '1', 'to': '2'}]))
        assert any('ngày 05 tháng 02 năm 2026' in x for x in _chu(doc)), mau
        doc = DD.create_form(mau, _du(ngay=date(2026, 11, 5), cac_thua=[{'thua': '1', 'to': '2'}]))
        assert any('ngày 05 tháng 11 năm 2026' in x for x in _chu(doc)), mau


def test_khong_truyen_kinh_gui_dia_danh_ngay_thi_theo_dia_ban_va_hom_nay(dia_ban_tam, monkeypatch):
    """Trang không có ô Kính gửi / Địa danh / Ngày (bỏ 10/11/2026): create_form lấy theo địa bàn đang chọn và hôm nay."""
    monkeypatch.setitem(dia_ban_tam.ADDRESS_2_LEVEL, 't/p', {'xa_moi': 'Xã Thử Nghiệm', 'tinh_moi': 'Tỉnh Thử'})
    h = DD.today()
    for mau in DD.FORM_TYPES:
        d = {k: v for k, v in _du(cac_thua=[{'thua': '1', 'to': '2'}]).items() if k not in ('kinh_gui', 'dia_danh', 'ngay')}
        doc = DD.create_form(mau, d)
        chu = _chu(doc)
        assert 'Kính gửi: Ủy ban nhân dân xã Thử Nghiệm' in chu
        thang = f'{h.month:02d}' if h.month < 3 else str(h.month)
        assert any(x.startswith(f'p, ngày {h.day:02d} tháng {thang} năm {h.year}') for x in chu), mau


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
    doc = DD.create_form('dat_o', _du(chu_ky=ky, anh_cccd=(the, the)))
    h = DD.form_html(doc)
    assert h.count('<img') == 3 and h.count('<div class="to">') == 2             # chữ ký + hai mặt thẻ; trang CCCD riêng
    assert 'width:85.60mm' in h                                                   # thẻ đúng cỡ thật
    chu = _chu(doc)
    assert any(x.endswith('\nNGUYỄN VĂN THỬ') for x in chu)                       # họ tên in hoa dưới chữ ký (cuối ô ký)
    trong = sum(1 for p in DD.create_form('dat_o', _du()).paragraphs if not p.text.strip())
    assert sum(1 for p in doc.paragraphs if not p.text.strip()) < trong + 3        # bớt dòng trống đầu đơn để khối ký vừa trang
    nhieu = DD.form_html(DD.create_form('nnN', _du(chu_ky=ky, cac_thua=[{'thua': '1', 'to': '2'}])))
    assert nhieu.count('<img') == 2                                               # khối ký trang đơn + cuối Danh sách các thửa
    assert DD.form_html(DD.create_form('nn1', _du())).count('<img') == 0              # không có ảnh: đơn như cũ


def test_ma_ho_so_va_tach_pdf(tmp_path):
    import io
    from pypdf import PdfReader
    assert DD.dossier_code('dat_o', _du(), '07519') == 'CHUACOGIAY_07519_23_67'
    assert DD.dossier_code('nnN', _du(cac_thua=[{'thua': '5', 'to': '9'}]), '07519') == 'CHUACOGIAY_07519_9_5'
    assert DD.dossier_code('dat_o', _du(), '') == '' and DD.dossier_code('nn1', _du(thua=''), '07519') == ''
    from conftest import pdf_gia
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=3).read_bytes()
    don, gt = DD.split_pdf(pdf)
    assert len(PdfReader(io.BytesIO(don)).pages) == 2 and len(PdfReader(io.BytesIO(gt)).pages) == 1
    assert DD.split_pdf(pdf_gia(tmp_path / 'b.pdf').read_bytes())[1] is None


def test_goi_y_quy_doi_to():
    """11/11/2026: câu ở dấu ? cạnh ô Tờ bản đồ số — theo config.SHEET_CONVERSION của địa bàn (Cẩm Lý: xã cũ + thôn mặc định; Việt Yên: khoảng
    cộng 100), không có bảng → câu tờ cũ giữ số."""
    import config
    cl = DD.sheet_conversion_hint(config.SHEET_CONVERSION['bac_ninh/cam_ly']).split('\n')
    assert cl[0].startswith('Ghi số tờ bản đồ địa chính hiện hành') and cl[1] == 'Quy đổi từ tờ cũ:'
    assert cl[2] == '• Cẩm Lý cũ: tờ 1–250 giữ số'
    assert cl[3] == '• Vũ Xá cũ: tờ 1–47 cộng 129 (thành 130–176)' and cl[4] == '   (tờ 130–138, 147 đã đánh lại số thửa — kiểm số thửa trên bản đồ)'
    assert cl[5] == '• Đan Hội cũ: tờ 1–74 cộng 176 (thành 177–250)' and cl[6].startswith('   (tờ 226–228, 230–232, 234 đã')
    assert cl[7] == '• Thôn An Đức thuộc Đan Hội cũ.' and len(cl) == 8
    vy = DD.sheet_conversion_hint(config.SHEET_CONVERSION['bac_ninh/viet_yen']).split('\n')
    assert vy[2:] == ['• tờ 1–54 cộng 100 (thành 101–154)', '• tờ 55 trở lên giữ số']
    assert DD.sheet_conversion_hint(None).split('\n')[1] == 'Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.'
    assert DD._number_ranges([5, 3, 4, 9, 11, 12]) == '3–5, 9, 11, 12'


def test_ghi_phien_ddk_tu_du_lieu_go_khong_ocr(dia_ban_tam, monkeypatch, capsys, tmp_path):
    """11/11/2026: Lưu vào hồ sơ ghi thẳng JSON + dòng Biểu 01 vào phiên ddk_<thôn> (Đã kiểm, ghi chú Nhập đơn), manifest loai DDK;
    Bước 4 ddk thấy hồ sơ đã OCR (dkdd_status); hồ sơ thứ hai nối thêm dòng; Bước 5 xuất BIEU 01 không cần rà soát."""
    import json
    import sys
    from conftest import pdf_gia
    from core import don_phien
    from ocr import review
    import config
    cfg = dia_ban_tam
    dd = cfg.require_locality()
    (cfg.LOCALITY_DIR / 'dia_ban.json').write_text(json.dumps({'ma_xa': '07519'}), encoding='utf-8')
    hen = []
    monkeypatch.setattr(don_phien.so_nen, 'scheduler', lambda: type('B', (), {'schedule': lambda s, *a, **k: hen.append(a)})())   # không hẹn ghi sổ thật
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=2).read_bytes()
    gt = pdf_gia(tmp_path / 'b.pdf').read_bytes()
    d = _du(ho_ten='nguyễn văn thử', cccd='001234567890', dien_tich='1436,3', loai_dat='ONT+CLN', nguon_goc='Nhận thừa kế')
    cccd = {'so': '001234567890', 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '15/10/1980', 'gioi_tinh': 'Nam',
            'dia_chi': 'Thôn An Đức, Cẩm Lý, Bắc Ninh', 'nguon': 'qr'}
    ma = 'CHUACOGIAY_07519_23_67'
    DD.save_dossier(pdf, gt, ma, 'An Đức', dd)
    kq = don_phien.write_session(ma, 'An Đức', dd, 'dat_o', d, cccd)
    td = cfg.batch_folder('ddk_an_duc')
    assert kq == {'phien': 'ddk_an_duc', 'so_dong': 1, 'ra_soat': 'ra_soat.xlsx', 'json': f'dot/ddk_an_duc/ho_so/{ma}/{ma}.json'}
    hs = json.loads((td['DOSSIER'] / ma / f'{ma}.json').read_text(encoding='utf-8'))
    assert hs['loai_ho_so'] == 'DDK' and hs['nguon'] == 'nhap_don' and hs['ma_xa'] == '07519' and len(hs['documents']) == 2
    assert sorted(p.name for p in (td['DOSSIER'] / ma).iterdir()) == [f'{ma} - GCN.pdf', f'{ma} - GT.pdf', f'{ma}.json']   # bản sao PDF
    r = hs['rows'][0]
    assert (r['C'], r['T'], r['U'], r['H'], r['I'], r['J'], r['K'], r['L']) == (ma, '23', '67', 'Nguyễn Văn Thử', '001234567890', '1980-10-15',
                                                                             'Nam', 'Thôn An Đức, Cẩm Lý, Bắc Ninh')
    assert (r['Z'], r['AA'], r['AB'], r['AY'], r['_rel'], r['_id']) == ('ONT+CLN', 1436.3, 'Nhận thừa kế', 'Loại 5', 'Đơn ĐKĐĐ + CCCD cùng người', f'{ma}#1')
    assert hs['people'][0]['nguon'] == 'qr' and hs['don']['thua'][0]['so_to']['src'] is None
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    assert mf['loai'] == 'DDK' and mf['don_vi'] == 'An Đức' and mf['lan_chay'][0]['nguon'] == 'nhap_don' and len(mf['files']) == 2
    bang = {x['_id']: x for x in review.read_review(td['REVIEW'], full=True)}
    assert bang[f'{ma}#1']['_trang_thai'] == review.STATUS_DONE and bang[f'{ma}#1']['_ghi_chu_kiem'] == don_phien.TYPED_FORM_NOTE
    assert hen and hen[0][0] == 'ddk_an_duc'
    tt = cfg.dkdd_status('An Đức')
    assert tt['da_ocr'] == {ma: ['ddk_an_duc']} and tt['chua_ocr'] == []
    # hồ sơ thứ hai (mẫu nhiều thửa, không có thẻ): nối thêm 2 dòng vào bảng đang có, dòng cũ giữ
    ma2 = 'CHUACOGIAY_07519_9_5'
    DD.save_dossier(pdf, None, ma2, 'An Đức', dd)
    d2 = _du(cac_thua=[{'thua': '5', 'to': '9', 'dien_tich': '300', 'loai_dat': 'LUC'}, {'thua': '6', 'to': '9', 'dien_tich': '200', 'loai_dat': 'BHK'}])
    kq2 = don_phien.write_session(ma2, 'An Đức', dd, 'nnN', d2, {})
    assert kq2['so_dong'] == 2
    bang = {x['_id']: x for x in review.read_review(td['REVIEW'], full=True)}
    assert sorted(bang) == [f'{ma}#1', f'{ma2}#1', f'{ma2}#2'] and all(x['_trang_thai'] == review.STATUS_DONE for x in bang.values())
    assert bang[f'{ma2}#2']['U'] == '6' and bang[f'{ma2}#2']['H'] == 'NGUYỄN VĂN THỬ'                   # không thẻ: H theo đơn
    hs2 = json.loads((td['DOSSIER'] / ma2 / f'{ma2}.json').read_text(encoding='utf-8'))
    assert any('thiếu CCCD' in x for x in hs2['rows'][0]['_issues'])
    # Bước 5 xuất luôn, không cần rà soát: dòng có thẻ đạt chuẩn; hai dòng không thẻ thiếu J (ngày sinh) → sheet Chưa đạt chuẩn
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)                      # không chạy LibreOffice
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'ddk_an_duc', '--dia-ban', 't/p', '--khong-cap-nhat-so', '--tach-chua-dat'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert 'BIEU 01 1 dòng' in out and 'chưa kiểm 0, thiếu C/D/I/J 2' in out, out[-1500:]
    assert list(td['REPORT'].glob('*_ddk*.xlsx')), list(td['REPORT'].iterdir())


def test_luu_ho_so_vao_bieu_mau_da_ky_va_tu_choi_trung(dia_ban_tam):
    """11/11/2026: ghi vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (thư mục Bước 4 --loai ddk đọc), KHÔNG vào ho_so_quet/ (Bước 4 thường
    sẽ nhận nhầm là GCN); kiểm trùng ở bieu_mau_da_ky và ở phiên ddk_<thôn> đã OCR."""
    dd = dia_ban_tam.require_locality()
    rel = DD.save_dossier(b'%PDF-don', b'%PDF-gt', 'CHUACOGIAY_07519_23_67', 'An Đức', dd)
    goc = dia_ban_tam.dkdd_source_folder('An Đức', dd['INPUT_SIGNED_FORMS']) / 'CHUACOGIAY_07519_23_67'
    assert goc.parent.parent == dd['INPUT_SIGNED_FORMS']
    assert (goc / 'CHUACOGIAY_07519_23_67 - GCN.pdf').read_bytes() == b'%PDF-don'
    assert (goc / 'CHUACOGIAY_07519_23_67 - GT.pdf').read_bytes() == b'%PDF-gt'
    assert rel == 'dau_vao/bieu_mau_da_ky/An Đức/CHUACOGIAY_07519_23_67'
    assert not any(p.name.startswith('.') for p in goc.parent.iterdir())
    assert not (dd['INPUT_DOSSIER'] / 'An Đức').exists()                             # không đụng thư mục quét GCN
    with pytest.raises(ValueError, match='Đã có thư mục .* trong thư mục đơn đã ký'):
        DD.save_dossier(b'x', b'y', 'chuacogiay_07519_23_67', 'An Đức', dd)          # trùng không phân biệt hoa/thường
    assert dia_ban_tam.dkdd_status('An Đức')['chua_ocr'] == ['CHUACOGIAY_07519_23_67']   # Bước 4 ddk thấy hồ sơ chờ OCR
    # mã đã OCR ở phiên ddk_<thôn> → từ chối; trùng mã trong ho_so_quet/ (hồ sơ GCN) không tính
    hs = dd['BATCH_DIR'] / 'ddk_an_duc' / 'ho_so' / 'CHUACOGIAY_07519_23_68'
    hs.mkdir(parents=True)
    (hs / 'CHUACOGIAY_07519_23_68 - GCN.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='đã OCR ở phiên ddk_an_duc'):
        DD.save_dossier(b'x', b'y', 'CHUACOGIAY_07519_23_68', 'An Đức', dd)
    (dia_ban_tam.ocr_source_folder('An Đức', dd['INPUT_DOSSIER']) / 'CHUACOGIAY_07519_23_69').mkdir(parents=True)
    assert DD.save_dossier(b'x', b'y', 'CHUACOGIAY_07519_23_69', 'An Đức', dd).endswith('/CHUACOGIAY_07519_23_69')


@pytest.mark.skipif(not DD.find_browser(), reason='máy không có Edge / Chrome')
def test_cho_file_pdf_ghi_sau_khi_trinh_duyet_thoat(tmp_path):
    """msedge.exe thoát ngay (mã 0) rồi tiến trình con mới ghi PDF (~1 s sau, đo 11/11/2026): phải chờ file có và cỡ đứng yên;
    không có file thì trả False sau hạn, không treo."""
    import threading
    import time
    f = tmp_path / 'don.pdf'

    def ghi():
        time.sleep(0.4)
        f.write_bytes(b'%PDF-1.4 ' + b'x' * 50)
        time.sleep(0.2)
        f.write_bytes(b'%PDF-1.4 ' + b'x' * 500)              # ghi thêm: cỡ đổi — chưa coi là xong
    t = threading.Thread(target=ghi)
    t.start()
    assert DD._wait_for_file(f, time.monotonic() + 5, interval=0.05)
    t.join()
    assert f.stat().st_size == 509
    t0 = time.monotonic()
    assert not DD._wait_for_file(tmp_path / 'khong_co.pdf', time.monotonic() + 0.3, interval=0.05)
    assert time.monotonic() - t0 < 2


def test_pdf_tu_html_don_va_trang_cccd():
    import io
    from pypdf import PdfReader
    doc = DD.create_form('dat_o', _du(chu_ky=_chu_ky_gia(), anh_cccd=(_the_gia(qr=None), _the_gia(qr=None))))
    don, gt = DD.split_pdf(DD.pdf_from_html(DD.form_html(doc)))
    assert len(PdfReader(io.BytesIO(don)).pages) == 1                            # vừa một trang A4 (thu vừa trang khi dư ít)
    assert len(PdfReader(io.BytesIO(gt)).pages) == 1


def test_hop_thu_trong_in_dong_cham():
    """Ô hộp thư điện tử bỏ trống in dòng chấm như các ô khác (người dùng 10/11/2026: "phần hộp thư thiếu ...."); có thì in đúng chữ."""
    chu = _chu(DD.create_form('dat_o', _du(email='')))
    assert any(x.startswith('d) Điện thoại liên hệ (nếu có):') and x.endswith(f'Hộp thư điện tử (nếu có): {DD.BLANK_EMAIL}') for x in chu)
    assert any('Hộp thư điện tử (nếu có): a@b.vn' in x for x in _chu(DD.create_form('dat_o', _du(email='a@b.vn'))))


def _phong_times():
    """(thường, đậm) Times New Roman cỡ 11 pt × 100 — phông trình duyệt dùng khi máy không có Cambria; không có file phông → None."""
    from PIL import ImageFont
    for thu_muc, thuong, dam in (('/System/Library/Fonts/Supplemental', 'Times New Roman.ttf', 'Times New Roman Bold.ttf'),
                                  ('C:/Windows/Fonts', 'times.ttf', 'timesbd.ttf')):
        if (Path(thu_muc) / thuong).is_file() and (Path(thu_muc) / dam).is_file():
            return ImageFont.truetype(str(Path(thu_muc) / thuong), 1100), ImageFont.truetype(str(Path(thu_muc) / dam), 1100)
    return None


def test_dong_dien_thoai_hop_thu_vua_mot_dong():
    """Người dùng 11/11/2026: "thu gọn 1 line thôi" — dòng Điện thoại / Hộp thư để trống in đúng một đoạn với hai ô chấm ngắn (trước là
    2 × 24 dấu, tràn sang dòng hai)."""
    assert len(DD.BLANK_PHONE) + len(DD.BLANK_EMAIL) <= 17
    dong = [x for x in _chu(DD.create_form('nn1', {'ngay': NGAY})) if x.startswith('d) Điện thoại liên hệ')]
    assert dong == [f'd) Điện thoại liên hệ (nếu có): {DD.BLANK_PHONE} Hộp thư điện tử (nếu có): {DD.BLANK_EMAIL}']


@pytest.mark.parametrize('mau', ['dat_o', 'nn1', 'nnN'])
def test_dong_co_o_trong_vua_mot_dong(mau):
    """Đơn để trống mọi ô: từng dòng a) … e) của ba mẫu vừa một dòng của bản in khổ A4 (210 mm − lề mẫu) khi trình duyệt dựng bằng Times
    New Roman thay Cambria (máy Mac) — đo bằng phông thật, chừa 8 pt. Trước 11/11/2026 bốn dòng tràn: số CCCD, Điện thoại + Hộp thư,
    Diện tích, mục đích + thời điểm của mẫu đất ở. Máy không có file phông Times New Roman thì bỏ qua."""
    phong = _phong_times()
    if phong is None:
        pytest.skip('máy không có phông Times New Roman')
    thuong, dam = phong
    doc = DD.create_form(mau, {'ngay': NGAY, 'giay_to': ['', '', ''], 'loai_dat': ''})
    le = DD._margins_mm(doc.sections[0])
    rong = (210 - le['left'] - le['right']) / 25.4 * 72
    dai = {p.text: sum((dam if r.bold else thuong).getlength(r.text) for r in p.runs) / 100
           for p in doc.paragraphs if p.text[:2] in ('a)', 'b)', 'c)', 'd)', 'e)') and '…' in p.text}
    assert len(dai) >= 4                                                # mẫu nhiều thửa chỉ có bốn dòng của mục 1
    tran = {t: round(w) for t, w in dai.items() if w > rong - 8}
    assert not tran, f'vùng chữ {rong:.0f} pt: {tran}'


def test_khoi_ky_cuoi_bang_thua_khong_ke_khung():
    """Người dùng 11/11/2026 (bản in mẫu nhiều thửa): "phần này k có border nhé" — ô ký gộp cuối bảng Danh sách các thửa đất tắt viền
    trái / dưới / phải trong Word (giữ cạnh trên là đường kẻ dưới dòng thửa cuối); bản xem trước bỏ viền đúng các cạnh đó, các ô
    thửa vẫn kẻ."""
    from docx.oxml.ns import qn
    doc = DD.create_form('nnN', {'ngay': NGAY, 'cac_thua': [{'thua': '1', 'to': '2'}]})
    o = doc.tables[-1].rows[-1].cells[0]
    assert 'Người kê khai' in o.text
    vien = o._tc.tcPr.find(qn('w:tcBorders'))
    assert {c.tag.split('}')[1]: c.get(qn('w:val')) for c in vien} == {'left': 'nil', 'bottom': 'nil', 'right': 'nil'}
    assert doc.tables[-1].rows[2].cells[0]._tc.tcPr.find(qn('w:tcBorders')) is None
    h = DD.form_html(doc)
    assert h.count('border-bottom:none;border-left:none;border-right:none;') == 1
    assert '<td colspan="8" style="border-bottom:none;border-left:none;border-right:none;">' in h


def test_bang_thua_tieu_de_giua_o_va_khoi_ky_thang_tam():
    """Người dùng 11/11/2026 (bản in mẫu nhiều thửa): tiêu đề bảng "align center đi" — ô tiêu đề / dòng (1)…(8) / dòng thửa canh giữa theo
    chiều dọc (w:vAlign center → vertical-align:middle ở bản xem trước); "center người kê khai đi" — khối ký canh giữa + thụt trái
    BLOCK_SIGN_THUT_MM (nửa phải trang, bốn dòng thẳng tâm; trước là canh phải). Chữ ký + họ tên chèn sau cũng canh giữa, cùng thụt."""
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm
    b3 = load_script('don_word.py')
    doc = DD.create_form('nnN', _du(cac_thua=[{'thua': '1', 'to': '2'}], chu_ky=_chu_ky_gia()))
    bang = doc.tables[-1]
    assert all(o.vertical_alignment == WD_CELL_VERTICAL_ALIGNMENT.CENTER for r in bang.rows[:-1] for o in r.cells)
    ky = bang.rows[-1].cells[0]
    assert ky.vertical_alignment is None
    doan = [p for p in ky.paragraphs if p.text.strip() or p._p.findall('.//' + qn_drawing())]
    assert len(doan) == 3                                               # khối chữ, ảnh chữ ký, họ tên
    s = doc.sections[-1]                                                # trang danh sách khổ ngang (27/11/2026): khối ký ở nửa phải trang
    nua = (s.page_width - s.left_margin - s.right_margin) / 2
    assert all(p.alignment == WD_ALIGN_PARAGRAPH.CENTER and abs(p.paragraph_format.left_indent - nua) < Mm(0.1)
               for p in doan)                                           # Word lưu thụt lề theo twip nên lệch vài phần nghìn mm
    h = DD.form_html(doc)
    assert h.count('<td style="vertical-align:middle;">') == 8 * 3      # tiêu đề + dòng số cột + một dòng thửa
    assert f'text-align:center;margin:{b3.BLOCK_SIGN_WAY_PT:g}pt 0 0pt {doan[0].paragraph_format.left_indent.pt:g}pt' in h


def test_khoi_ky_theo_the_thuc_van_ban_hanh_chinh():
    """Người dùng 11/11/2026: khối ký cuối bảng thửa "hơi sát vs table, format chuẩn giấy tờ hành chính nhà nước nhé" — cách bảng
    BLOCK_SIGN_WAY_PT; dòng "<địa danh>, ngày … tháng … năm …" nghiêng cả dòng, không đậm (Nghị định 30/2020/NĐ-CP, Phụ lục I) ở CẢ khối
    ký trang đơn (mẫu Word để số in đậm, chữ ngày / tháng / năm đứng — standard_row_date sửa sau khi điền) lẫn khối ký cuối bảng thửa;
    "Người kê khai" vẫn đậm, dòng chú thích vẫn nghiêng."""
    from docx.shared import Pt
    b3 = load_script('don_word.py')

    def dong_dau(o):
        p = next(p for p in o.paragraphs if 'ngày' in p.text)
        dau, con = [], []
        for r in p.runs:
            (con if con or '\n' in r.text else dau).append(r)
        return p, dau, con

    for mau in ('dat_o', 'nn1', 'nnN'):
        doc = DD.create_form(mau, _du(cac_thua=[{'thua': '1', 'to': '2'}]))
        cac_o = [o for t in doc.tables for r in t.rows for o in r.cells if 'Người kê khai' in o.text]
        assert len({id(o._tc) for o in cac_o}) == (2 if mau == 'nnN' else 1)
        for o in cac_o:
            p, dau, con = dong_dau(o)
            assert ''.join(r.text for r in dau) == 'Cẩm Lý, ngày 10 tháng 11 năm 2026'
            assert all(r.italic and not r.bold for r in dau), mau
            ke_khai = next(r for r in con if r.text == 'Người kê khai')
            assert ke_khai.bold and not ke_khai.italic
            assert all(r.italic for r in con if r.text.startswith('('))
    ky = doc.tables[-1].rows[-1].cells[0].paragraphs[0]                   # khối ký cuối bảng thửa (mẫu nhiều thửa)
    assert ky.paragraph_format.space_before == Pt(b3.BLOCK_SIGN_WAY_PT)
    h = DD.form_html(doc)
    assert h.count('<span style="font-style:italic;">Cẩm Lý, ngày 10 tháng 11 năm 2026</span>') == 1      # khối cuối bảng: một run
    assert 'font-weight:700;">10</span>' not in h and 'font-weight:700;">2026</span>' not in h


def qn_drawing():
    from docx.oxml.ns import qn
    return qn('w:drawing')


def test_ban_in_kinh_gui_dam_tieu_ngu_khong_gach_chan():
    """11/11/2026 (người dùng xem bản in): nơi nhận sau "Kính gửi:" in đậm (run riêng, text đoạn vẫn liền); tiêu ngữ ba mẫu không gạch
    chân (hai mẫu nông nghiệp từng có w:u trong file Word); bản xem trước phóng bằng lăn chuột không cần Ctrl."""
    for mau in ('dat_o', 'nn1', 'nnN'):
        doc = DD.create_form(mau, _du(cac_thua=[{'thua': '1', 'to': '2'}]))
        assert 'Kính gửi: Ủy ban nhân dân xã Cẩm Lý' in _chu(doc), mau
        h = DD.form_html(doc)
        assert '<span style="font-weight:700;">Ủy ban nhân dân xã Cẩm Lý' in h, mau
        assert 'text-decoration:underline' not in h, mau
    assert 'e.ctrlKey || e.metaKey)) return' not in DD._JS                       # lăn thường cũng phóng (như khung ảnh Rà soát OCR)


# ---- Phụ lục 01 (16/11/2026): mẫu đơn đăng ký + Thông báo kết quả đăng ký đất đai
def test_pl01_nam_sinh_dien_tich_chung_thoi_han():
    chu = _chu(DD.create_form('nn1', _du(nam_sinh='12/03/1970', dien_tich='1436.35', dt_chung='36', thoi_han='15/10/2043', loai_dat='luc')))
    assert 'a) Họ và tên (2): NGUYỄN VĂN THỬ, năm sinh: 1970.' in chu            # ngày sinh đủ (mã QR thẻ) → năm
    assert 'c) Diện tích (6): 1436,4 m²: sử dụng chung: 36,0 m²; sử dụng riêng: 1400,4 m².' in chu    # làm tròn một chữ số thập phân
    assert 'đ) Thời hạn đề nghị được sử dụng đất (8): đến ngày 15/10/2043' in chu
    assert not any('{{' in x for x in chu)


@pytest.mark.parametrize('tong, chung, ra', [
    ('150', '', (DD.BLANK_SHARED, '150,0')), ('150', '200', ('200,0', DD.BLANK_NARROW)), ('', '10', ('10,0', DD.BLANK_NARROW)),
    ('1.436,3', '0', ('0,0', '1436,3')), ('khoảng 100', '', (DD.BLANK_SHARED, 'khoảng 100'))])
def test_chung_rieng(tong, chung, ra):
    assert DD._shared_private_areas(tong, chung) == ra


@pytest.mark.parametrize('vao, ra', [('Lâu dài', 'Lâu dài'), ('-/-', '-/-'), ('5/1/2050', 'đến ngày 05/01/2050'),
                                     ('đến ngày 31/12/2043', 'đến ngày 31/12/2043'), ('50 năm', '50 năm'), ('', '')])
def test_thoi_han_theo_pl01(vao, ra):
    assert DD._term_text(vao) == ra


def test_thong_bao_mot_thua():
    doc = DD.create_notice('dat_o', _du(nam_sinh='1970', dt_chung='10,5'), {'so': '12', 'ngay': date(2026, 11, 16)})
    chu = _chu(doc)
    dau = doc.tables[0].rows[0].cells
    assert dau[0].text.split('\n')[:2] == ['ỦY BAN NHÂN DÂN', 'XÃ CẨM LÝ'] and 'Số: 12/TB-ĐKĐĐ' in dau[0].text
    assert 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM' in dau[1].text and 'Cẩm Lý, ngày 16 tháng 11 năm 2026' in dau[1].text
    assert 'THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI' in chu
    assert 'a) Tên: NGUYỄN VĂN THỬ, năm sinh: 1970' in chu
    assert 'b) Giấy tờ nhân thân/pháp nhân: CCCD 001234567890' in chu
    assert 'a) Thửa đất số: 67; b) Tờ bản đồ số: 23' in chu
    assert 'd) Diện tích: 150,5 m²: sử dụng chung: 10,5 m²; sử dụng riêng: 140,0 m²' in chu
    assert 'đ) Đang sử dụng/quản lý vào mục đích: Đất ở (ONT), từ thời điểm: 1993' in chu
    assert 'e) Thời hạn đề nghị được sử dụng đất (3): Lâu dài' in chu
    assert '- CCCD' in chu and '- Giấy xác nhận của thôn' in chu                 # giấy tờ đã nộp = mục 3 của đơn
    assert '- Thời điểm đăng ký đất đai: ngày 16/11/2026.' in chu                 # nội dung xác nhận mặc định
    assert any(x.startswith('5. Thông báo này chỉ ghi nhận') for x in chu)
    ky = doc.tables[-1].rows[0].cells
    assert ky[0].text.startswith('Nơi nhận:') and ky[1].text.split('\n')[0] == 'ỦY BAN NHÂN DÂN XÃ CẨM LÝ'
    h = DD.form_html(doc, 'tb', font='Times New Roman')
    assert "font-family: 'Times New Roman', serif" in h and 'THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI' in h


def test_thong_bao_xac_nhan_go_tay_va_so_trong():
    doc = DD.create_notice('nn1', _du(), {'xac_nhan': '- Dòng một\n\n  - Dòng hai ', 'noi_nhan': '- Ông A;\n- Lưu: VT, ĐC.'})
    chu = _chu(doc)
    assert '- Dòng một' in chu and '- Dòng hai' in chu and not any(x.startswith('- Thời điểm đăng ký') for x in chu)
    assert 'Số:       /TB-ĐKĐĐ' in doc.tables[0].rows[0].cells[0].text      # số trống → chừa chỗ viết tay
    assert '- Lưu: VT, ĐC.' in doc.tables[-1].rows[0].cells[0].text


def test_thong_bao_nhieu_thua_co_bang():
    d = _du(cac_thua=[{'thua': '1', 'to': '201', 'dia_chi': DC, 'dien_tich': '300', 'loai_dat': 'luc', 'thoi_han': '-/-', 'nguon_goc': ''},
                      {'thua': '', 'to': '', 'dia_chi': DC, 'dien_tich': '', 'loai_dat': '', 'thoi_han': '', 'nguon_goc': ''}])
    doc = DD.create_notice('nnN', d)
    assert 'Tổng số thửa đất: 1; thông tin từng thửa như sau:' in _chu(doc)   # dòng chỉ có địa chỉ không tính
    assert [c.text for c in doc.tables[1].rows[1].cells] == ['1', '1', '201', DC, '300,0', 'LUC', '-/-', '']
    assert DD.notice_filename('nnN', d).startswith('ThongBao_') and DD.notice_filename('nnN', d).endswith('_1_thua.docx')


def test_thong_bao_co_vua_mot_trang_va_khoi_ky_di_cung():
    """18/11/2026: thông báo co chữ dần (MUC_TB) cho vừa một trang A4; bảng quá dài thì mức lớn nhất vừa hai trang; khối ký đi cùng đoạn 5,
    hàng tiêu đề bảng thửa in lại ở trang sau."""
    ng = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất'

    def don(n):
        return _du(cac_thua=[{'thua': str(i + 1), 'to': '125', 'dia_chi': DC, 'dien_tich': '1016,5', 'loai_dat': 'LUC',
                              'thoi_han': '15/10/2063', 'nguon_goc': ng} for i in range(n)])
    cao = DD.PAGE_TEXT_HEIGHT_MM * DD.PAGE_FIT_THRESHOLD
    it = DD.create_notice('nnN', don(2))
    assert DD._estimated_height_mm(it) <= cao and it.paragraphs[2].runs[0].font.size.pt == DD.NOTICE_LAYOUTS[0][0]     # ít thửa: giữ cỡ 13
    nhieu = DD.create_notice('nnN', don(8))
    assert DD._estimated_height_mm(nhieu) <= cao                                                                # co lại vẫn một trang
    assert DD._estimated_height_mm(DD._build_notice('nnN', don(8), {}, DD.NOTICE_LAYOUTS[0])) > cao                    # mức đầu thì tràn
    rat_nhieu = DD.create_notice('nnN', don(19))
    assert cao < DD._estimated_height_mm(rat_nhieu) <= 2 * cao
    xml = rat_nhieu.element.body.xml
    assert '<w:keepNext/>' in xml and '<w:cantSplit/>' in xml and '<w:tblHeader/>' in xml


def test_co_quan_xa():
    assert DD.authority_lines('Ủy ban nhân dân phường Việt Yên') == ('ỦY BAN NHÂN DÂN', 'PHƯỜNG VIỆT YÊN')
    assert DD.authority_lines('UBND xã A') == ('UBND XÃ A', '')
