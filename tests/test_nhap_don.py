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


def test_goi_y_quy_doi_to():
    """11/11/2026: câu ở dấu ? cạnh ô Tờ bản đồ số — theo config.QUY_DOI_TO của địa bàn (Cẩm Lý: xã cũ + thôn mặc định; Việt Yên: khoảng
    cộng 100), không có bảng → câu tờ cũ giữ số."""
    import config
    cl = DD.goi_y_quy_doi_to(config.QUY_DOI_TO['bac_ninh/cam_ly']).split('\n')
    assert cl[0].startswith('Ghi số tờ bản đồ địa chính hiện hành') and cl[1] == 'Quy đổi từ tờ cũ:'
    assert cl[2] == '• Cẩm Lý cũ: tờ 1–250 giữ số'
    assert cl[3] == '• Vũ Xá cũ: tờ 1–47 cộng 129 (thành 130–176)' and cl[4] == '   (tờ 130–138, 147 đã đánh lại số thửa — kiểm số thửa trên bản đồ)'
    assert cl[5] == '• Đan Hội cũ: tờ 1–74 cộng 176 (thành 177–250)' and cl[6].startswith('   (tờ 226–228, 230–232, 234 đã')
    assert cl[7] == '• Thôn An Đức thuộc Đan Hội cũ.' and len(cl) == 8
    vy = DD.goi_y_quy_doi_to(config.QUY_DOI_TO['bac_ninh/viet_yen']).split('\n')
    assert vy[2:] == ['• tờ 1–54 cộng 100 (thành 101–154)', '• tờ 55 trở lên giữ số']
    assert DD.goi_y_quy_doi_to(None).split('\n')[1] == 'Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.'
    assert DD._day_so([5, 3, 4, 9, 11, 12]) == '3–5, 9, 11, 12'


def test_ghi_phien_ddk_tu_du_lieu_go_khong_ocr(dia_ban_tam, monkeypatch, capsys, tmp_path):
    """11/11/2026: Lưu vào hồ sơ ghi thẳng JSON + dòng Biểu 01 vào phiên ddk_<thôn> (Đã kiểm, ghi chú Nhập đơn), manifest loai DDK;
    Bước 4 ddk thấy hồ sơ đã OCR (tinh_trang_ddk); hồ sơ thứ hai nối thêm dòng; Bước 5 xuất BIEU 01 không cần rà soát."""
    import json
    import sys
    from conftest import pdf_gia
    from core import don_phien
    from ocr import review
    import config
    cfg = dia_ban_tam
    dd = cfg.can_dia_ban()
    (cfg.DIA_BAN_DIR / 'dia_ban.json').write_text(json.dumps({'ma_xa': '07519'}), encoding='utf-8')
    hen = []
    monkeypatch.setattr(don_phien.so_nen, 'bo', lambda: type('B', (), {'hen': lambda s, *a, **k: hen.append(a)})())   # không hẹn ghi sổ thật
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=2).read_bytes()
    gt = pdf_gia(tmp_path / 'b.pdf').read_bytes()
    d = _du(ho_ten='nguyễn văn thử', cccd='001234567890', dien_tich='1436,3', loai_dat='ONT+CLN', nguon_goc='Nhận thừa kế')
    cccd = {'so': '001234567890', 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '15/10/1980', 'gioi_tinh': 'Nam',
            'dia_chi': 'Thôn An Đức, Cẩm Lý, Bắc Ninh', 'nguon': 'qr'}
    ma = 'CHUACOGIAY_07519_23_67'
    DD.luu_ho_so(pdf, gt, ma, 'An Đức', dd)
    kq = don_phien.ghi_phien(ma, 'An Đức', dd, 'dat_o', d, cccd)
    td = cfg.thu_muc_dot('ddk_an_duc')
    assert kq == {'phien': 'ddk_an_duc', 'so_dong': 1, 'ra_soat': 'ra_soat.xlsx', 'json': f'dot/ddk_an_duc/ho_so/{ma}/{ma}.json'}
    hs = json.loads((td['HO_SO'] / ma / f'{ma}.json').read_text(encoding='utf-8'))
    assert hs['loai_ho_so'] == 'DDK' and hs['nguon'] == 'nhap_don' and hs['ma_xa'] == '07519' and len(hs['documents']) == 2
    assert sorted(p.name for p in (td['HO_SO'] / ma).iterdir()) == [f'{ma} - GCN.pdf', f'{ma} - GT.pdf', f'{ma}.json']   # bản sao PDF
    r = hs['rows'][0]
    assert (r['C'], r['T'], r['U'], r['H'], r['I'], r['J'], r['K'], r['L']) == (ma, '23', '67', 'Nguyễn Văn Thử', '001234567890', '1980-10-15',
                                                                             'Nam', 'Thôn An Đức, Cẩm Lý, Bắc Ninh')
    assert (r['Z'], r['AA'], r['AB'], r['AY'], r['_rel'], r['_id']) == ('ONT+CLN', 1436.3, 'Nhận thừa kế', 'Loại 5', 'Đơn ĐKĐĐ + CCCD cùng người', f'{ma}#1')
    assert hs['people'][0]['nguon'] == 'qr' and hs['don']['thua'][0]['so_to']['src'] is None
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    assert mf['loai'] == 'DDK' and mf['don_vi'] == 'An Đức' and mf['lan_chay'][0]['nguon'] == 'nhap_don' and len(mf['files']) == 2
    bang = {x['_id']: x for x in review.read_review(td['RA_SOAT'], full=True)}
    assert bang[f'{ma}#1']['_trang_thai'] == review.STATUS_DA and bang[f'{ma}#1']['_ghi_chu_kiem'] == don_phien.GHI_CHU_NHAP_DON
    assert hen and hen[0][0] == 'ddk_an_duc'
    tt = cfg.tinh_trang_ddk('An Đức')
    assert tt['da_ocr'] == {ma: ['ddk_an_duc']} and tt['chua_ocr'] == []
    # hồ sơ thứ hai (mẫu nhiều thửa, không có thẻ): nối thêm 2 dòng vào bảng đang có, dòng cũ giữ
    ma2 = 'CHUACOGIAY_07519_9_5'
    DD.luu_ho_so(pdf, None, ma2, 'An Đức', dd)
    d2 = _du(cac_thua=[{'thua': '5', 'to': '9', 'dien_tich': '300', 'loai_dat': 'LUC'}, {'thua': '6', 'to': '9', 'dien_tich': '200', 'loai_dat': 'BHK'}])
    kq2 = don_phien.ghi_phien(ma2, 'An Đức', dd, 'nnN', d2, {})
    assert kq2['so_dong'] == 2
    bang = {x['_id']: x for x in review.read_review(td['RA_SOAT'], full=True)}
    assert sorted(bang) == [f'{ma}#1', f'{ma2}#1', f'{ma2}#2'] and all(x['_trang_thai'] == review.STATUS_DA for x in bang.values())
    assert bang[f'{ma2}#2']['U'] == '6' and bang[f'{ma2}#2']['H'] == 'NGUYỄN VĂN THỬ'                   # không thẻ: H theo đơn
    hs2 = json.loads((td['HO_SO'] / ma2 / f'{ma2}.json').read_text(encoding='utf-8'))
    assert any('thiếu CCCD' in x for x in hs2['rows'][0]['_issues'])
    # Bước 5 xuất luôn, không cần rà soát: dòng có thẻ đạt chuẩn; hai dòng không thẻ thiếu J (ngày sinh) → sheet Chưa đạt chuẩn
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)                      # không chạy LibreOffice
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'ddk_an_duc', '--dia-ban', 't/p', '--khong-cap-nhat-so', '--tach-chua-dat'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert 'BIEU 01 1 dòng' in out and 'chưa kiểm 0, thiếu C/D/I/J 2' in out, out[-1500:]
    assert list(td['BAO_CAO'].glob('*_ddk*.xlsx')), list(td['BAO_CAO'].iterdir())


def test_luu_ho_so_vao_bieu_mau_da_ky_va_tu_choi_trung(dia_ban_tam):
    """11/11/2026: ghi vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (thư mục Bước 4 --loai ddk đọc), KHÔNG vào ho_so_quet/ (Bước 4 thường
    sẽ nhận nhầm là GCN); kiểm trùng ở bieu_mau_da_ky và ở phiên ddk_<thôn> đã OCR."""
    dd = dia_ban_tam.can_dia_ban()
    rel = DD.luu_ho_so(b'%PDF-don', b'%PDF-gt', 'CHUACOGIAY_07519_23_67', 'An Đức', dd)
    goc = dia_ban_tam.thu_muc_nguon_ddk('An Đức', dd['INPUT_BIEU_MAU_DA_KY']) / 'CHUACOGIAY_07519_23_67'
    assert goc.parent.parent == dd['INPUT_BIEU_MAU_DA_KY']
    assert (goc / 'CHUACOGIAY_07519_23_67 - GCN.pdf').read_bytes() == b'%PDF-don'
    assert (goc / 'CHUACOGIAY_07519_23_67 - GT.pdf').read_bytes() == b'%PDF-gt'
    assert rel == 'dau_vao/bieu_mau_da_ky/An Đức/CHUACOGIAY_07519_23_67'
    assert not any(p.name.startswith('.') for p in goc.parent.iterdir())
    assert not (dd['INPUT_HO_SO'] / 'An Đức').exists()                             # không đụng thư mục quét GCN
    with pytest.raises(ValueError, match='Đã có thư mục .* trong thư mục đơn đã ký'):
        DD.luu_ho_so(b'x', b'y', 'chuacogiay_07519_23_67', 'An Đức', dd)          # trùng không phân biệt hoa/thường
    assert dia_ban_tam.tinh_trang_ddk('An Đức')['chua_ocr'] == ['CHUACOGIAY_07519_23_67']   # Bước 4 ddk thấy hồ sơ chờ OCR
    # mã đã OCR ở phiên ddk_<thôn> → từ chối; trùng mã trong ho_so_quet/ (hồ sơ GCN) không tính
    hs = dd['DOT_DIR'] / 'ddk_an_duc' / 'ho_so' / 'CHUACOGIAY_07519_23_68'
    hs.mkdir(parents=True)
    (hs / 'CHUACOGIAY_07519_23_68 - GCN.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='đã OCR ở phiên ddk_an_duc'):
        DD.luu_ho_so(b'x', b'y', 'CHUACOGIAY_07519_23_68', 'An Đức', dd)
    (dia_ban_tam.thu_muc_nguon_ocr('An Đức', dd['INPUT_HO_SO']) / 'CHUACOGIAY_07519_23_69').mkdir(parents=True)
    assert DD.luu_ho_so(b'x', b'y', 'CHUACOGIAY_07519_23_69', 'An Đức', dd).endswith('/CHUACOGIAY_07519_23_69')


@pytest.mark.skipif(not DD.tim_trinh_duyet(), reason='máy không có Edge / Chrome')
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
    assert DD._cho_file_xong(f, time.monotonic() + 5, nhip=0.05)
    t.join()
    assert f.stat().st_size == 509
    t0 = time.monotonic()
    assert not DD._cho_file_xong(tmp_path / 'khong_co.pdf', time.monotonic() + 0.3, nhip=0.05)
    assert time.monotonic() - t0 < 2


def test_pdf_tu_html_don_va_trang_cccd():
    import io
    from pypdf import PdfReader
    doc = DD.tao_don('dat_o', _du(chu_ky=_chu_ky_gia(), anh_cccd=(_the_gia(qr=None), _the_gia(qr=None))))
    don, gt = DD.tach_pdf(DD.pdf_tu_html(DD.html_don(doc)))
    assert len(PdfReader(io.BytesIO(don)).pages) == 1                            # vừa một trang A4 (thu vừa trang khi dư ít)
    assert len(PdfReader(io.BytesIO(gt)).pages) == 1


def test_hop_thu_trong_in_dong_cham():
    """Ô hộp thư điện tử bỏ trống in dòng chấm như các ô khác (người dùng 10/11/2026: "phần hộp thư thiếu ...."); có thì in đúng chữ."""
    chu = _chu(DD.tao_don('dat_o', _du(email='')))
    assert any(x.startswith('d) Điện thoại liên hệ (nếu có):') and x.rstrip(' .').endswith(f'Hộp thư điện tử (nếu có): {DD.CHO_DAI}'.rstrip(' .'))
               for x in chu)
    assert any('Hộp thư điện tử (nếu có): a@b.vn' in x for x in _chu(DD.tao_don('dat_o', _du(email='a@b.vn'))))


def test_ban_in_kinh_gui_dam_tieu_ngu_khong_gach_chan():
    """11/11/2026 (người dùng xem bản in): nơi nhận sau "Kính gửi:" in đậm (run riêng, text đoạn vẫn liền); tiêu ngữ ba mẫu không gạch
    chân (hai mẫu nông nghiệp từng có w:u trong file Word); bản xem trước phóng bằng lăn chuột không cần Ctrl."""
    for mau in ('dat_o', 'nn1', 'nnN'):
        doc = DD.tao_don(mau, _du(cac_thua=[{'thua': '1', 'to': '2'}]))
        assert 'Kính gửi: Ủy ban nhân dân xã Cẩm Lý' in _chu(doc), mau
        h = DD.html_don(doc)
        assert '<span style="font-weight:700;">Ủy ban nhân dân xã Cẩm Lý' in h, mau
        assert 'text-decoration:underline' not in h, mau
    assert 'e.ctrlKey || e.metaKey)) return' not in DD._JS                       # lăn thường cũng phóng (như khung ảnh Rà soát OCR)
