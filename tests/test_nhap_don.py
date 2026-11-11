"""Trang Nhập đơn đăng ký, phần lõi (ui/core/don_dang_ky.py — 10/11/2026): điền ba mẫu Word của Bước 3 từ ô nhập (ô trống thành dòng
chấm, dòng Kính gửi và giấy tờ nộp kèm theo ô nhập), HTML in khổ A4 dựng từ file Word đã điền, mẫu nhiều thửa, loại đất nhiều mã
"ODT+CLN", thời điểm chỉ năm / ngày tháng năm. Trang (AppTest) bỏ cùng giao diện Streamlit — tests/api/test_api_nhap_don.py kiểm ở
tầng API. Chỉ dữ liệu giả."""



import sys
from datetime import date
from pathlib import Path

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


