"""Quy định nhập cachnhap.txt (05/11/2026): mỗi quy tắc cột của phần OCR một test — dữ liệu giả lập, không dùng hồ sơ thật."""

from datetime import date

import pytest

import config
from ocr import dia_chi, extract, validate
from test_ocr_modules import CCCD_FRONT, page_from_text

FILES = {'GCN': ['a'], 'GT': [], '_gt_pages': 0}


def _gt(*the):
    """Thẻ GT giả: [(họ tên in hoa, số CCCD, ngày sinh dd/mm/yyyy, giới tính, thường trú)] → persons."""
    cards = []
    for i, (ten, so, ns, gt, tt) in enumerate(the, 1):
        text = (CCCD_FRONT.replace('NGUYỄN VĂN GIẢ Ã', ten).replace('012345678901', so).replace('02/11/1974', ns)
                .replace('Sex: Nam', f'Sex: {gt}').replace('Thôn C\nXã D, Tỉnh E', tt))
        cards += extract.parse_id_doc_page(page_from_text(text, page=i, file='HS-GT.pdf'))
    return extract.merge_cards(cards)[0]


def _rows(text, gt=(), files=None):
    cert = extract.parse_gcn_pages([page_from_text(text, file='HS-GCN.pdf')], 'HS')
    return validate.build_rows('HS', list(gt), [], cert, files or FILES)


@pytest.fixture
def cam_ly(monkeypatch, tmp_path):
    """Địa bàn Cẩm Lý (bảng quy đổi tờ, địa chỉ 2 cấp) với danh sách thôn giả."""
    monkeypatch.setattr(config, 'LOCALITY', 'bac_ninh/cam_ly')
    monkeypatch.setattr(config, 'read_villages', lambda *a, **k: ['An Đức', 'Chợ Sa', 'Vũ Xá', 'Đan Hội'])
    monkeypatch.setattr(config, 'read_old_villages', lambda *a, **k: {})


# ---------------------------------------------------------------- THÔNG TIN GCN: C, D, E
def test_c_so_phat_hanh_chu_cai_dau_cach_so():
    assert extract._normalize_serial('Đ700024') == 'Đ 700024' and extract._normalize_serial('aa000025') == 'AA 000025'
    cert = extract.parse_gcn_pages([page_from_text('Số phát hành: Đ 700024\n', file='x')], 'Đ 700024')
    assert [f['value'] for f in cert['so_phat_hanh']] == ['Đ 700024'] and cert['so_phat_hanh'][0]['khop_ma_ho_so']


@pytest.mark.parametrize('raw, want', [('CH 00010', 'CH 00010'), ('CH00010', 'CH 00010'), ('00006 QSDĐ', '00006'),
                                       ('H00011 / 4654 / QĐ-UBND', 'H 00011'), ('CH 00002/QSDĐ', 'CH 00002'), ('CN 1012', 'CN 1012'),
                                       ('', '')])
def test_e_so_vao_so_bo_tu_qs(raw, want):
    assert validate.normalize_register_number(raw) == want


# ---------------------------------------------------------------- CHỦ SỬ DỤNG: H … N
MAU_2006 = ('I- Tên người sử dụng đất\nHộ ông: | Ngô Văn Thử | Sinh năm: 1962\nSố CMTND: | 120000031 | Cấp ngày: | 15/9/1999\n'
            'Bà: | Trương Thị Khoan | Năm sinh: 1964\nSố CMTND: | 121000032 | Cấp ngày: | 03/5/2005\n'
            'Địa chỉ thường trú: Thôn Triệu - Đan Hội - Huyện Lục Nam - Tỉnh Bắc Giang\nII- Thửa đất được quyền sử dụng\n'
            '1. Thửa đất số: 00 2. Tờ bản đồ số: 00\n3. Địa chỉ thửa đất: Thôn Bưởi, Xã Đan Hội, Huyện Lục Nam - Tỉnh Bắc Giang\n'
            '4. Diện tích: 740,0 m²\n6. Mục đích sử dụng đất: Đất ở tại nông thôn "ONT"\nNgày 25 Tháng 12 năm 2006\n'
            'Số vào sổ cấp giấy chứng nhận quyền sử dụng đất: H00011 / 4654 / QĐ-UBND\n')


def test_mau_2006_bang_ho_ong_ba_dia_chi_thuong_tru_va_to_thua_00():
    """GCN 2006 LLM chép dạng bảng "Hộ ông: | Ngô Văn Thử |": vẫn đọc ra chủ; "Năm sinh"; L = địa chỉ thường trú như GCN; M/N theo hộ;
    T/U "00" → trống; X giữ như GCN; E bỏ phần sau số."""
    rows, _ = _rows(MAU_2006)
    got = [(r['H'], r['I'], r['J'], r['K'], r['M'], r['N'], r['AZ']) for r in rows]
    assert got == [('Ngô Văn Thử', '120000031', '1962', 'Nam', 'Hộ gia đình', 'Chủ hộ', '120000031'),
                   ('Trương Thị Khoan', '121000032', '1964', 'Nữ', 'Hộ gia đình', 'Vợ', '121000032')]
    assert {r['L'] for r in rows} == {'Thôn Triệu - Đan Hội - Huyện Lục Nam - Tỉnh Bắc Giang'}
    r = rows[0]
    assert (r['T'], r['U'], r['V'], r['W'], r['E']) == ('', '', '', '', 'H 00011')
    assert r['X'] == 'Thôn Bưởi, Xã Đan Hội, Huyện Lục Nam - Tỉnh Bắc Giang'
    assert any('Cột T: GCN ghi "00"' in i for i in r['_issues']) and any('Cột U: GCN ghi "00"' in i for i in r['_issues'])


def test_trang_doi_bia_sau_iv_roi_bia_truoc_van_doc_chu():
    """GCN mẫu 2009 quét trang đôi: LLM chép "IV. Những thay đổi …" (bìa sau) rồi bìa trước "I. Tên người sử dụng đất: Bà …" trên cùng
    một trang — phần Những thay đổi hết ở dòng "Người được cấp … không được sửa chữa…" / quốc hiệu, chủ ở bìa trước vẫn là H."""
    text = ('IV. Những thay đổi sau khi cấp giấy chứng nhận\nNội dung thay đổi và cơ sở pháp lý | Xác nhận của cơ quan có thẩm quyền\n'
            'Người sử dụng đất: Ông Nguyễn Văn Giả thay đổi giấy tờ nhân thân từ CMND: 121000001 thành CCCD: 024071000001 theo hồ sơ số 1.\n'
            '05/5/2025\nPHÓ GIÁM ĐỐC\nNGUYỄN VĂN KÝ\n'
            'Người được cấp Giấy chứng nhận không được sửa chữa, tẩy xóa hoặc bổ sung bất kỳ nội dung nào trong Giấy chứng nhận; khi bị '
            'mất hoặc hư hỏng Giấy chứng nhận phải khai báo ngay với cơ quan cấp Giấy.\n'
            'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\nGIẤY CHỨNG NHẬN\n'
            'I. Tên người sử dụng đất, chủ sở hữu nhà ở và tài sản khác gắn liền với đất:\nÔng: Nguyễn Văn Giả, sinh năm: 1971\n'
            'Số CMND: 121000001\nBà: Lê Thị Giả, sinh năm: 1972\nĐịa chỉ thường trú: thôn Triệu, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang,\n'
            'II. Thửa đất\na) Thửa đất số: 278 , tờ bản đồ số: 58\nngày 12 tháng 3 năm 2012\n')
    cert = extract.parse_gcn_pages([page_from_text(text, file='HS-GCN.pdf')], 'HS')
    assert [(o['value'], o['trong_bien_dong']) for o in cert['chu']] == [
        ('Nguyễn Văn Giả', True), ('Nguyễn Văn Giả', False), ('Lê Thị Giả', False)]
    rows, _ = validate.build_rows('HS', [], [], cert, FILES)
    assert [(r['H'], r['M'], r['N'], r['AZ'], r['O']) for r in rows] == [
        ('Nguyễn Văn Giả', 'Vợ chồng', 'Chồng', '121000001', ''), ('Lê Thị Giả', 'Vợ chồng', 'Vợ', '', '')]
    assert rows[0]['L'] == 'thôn Triệu, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang' and rows[0]['D'] == date(2012, 3, 12)


def test_h_lay_ten_da_dinh_chinh():
    text = ('Ông: Trịnh Văn Giả, sinh năm 1941, CMND số 120111222\nThửa đất số: 5\nTờ bản đồ số: 3\nDiện tích: 100,0 m2\n'
            'IV. NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '3/2/2023 | Nội dung tên đệm của chủ sử dụng đất thể hiện trên giấy chứng nhận QSD đất này là: ông Trịnh Văn Giả có sai '
            'sót. Nay đính chính lại là: ông Trịnh Xuân Giả (sinh năm 1941, số CCCD 024041000025)\n')
    rows, issues = _rows(text)
    assert [r['H'] for r in rows] == ['Trịnh Xuân Giả'] and any('"Trịnh Văn Giả" → "Trịnh Xuân Giả"' in i for i in issues)
    assert rows[0]['O'] == '' and rows[0]['AZ'] == '120111222'          # đính chính không phải chuyển quyền
    # "từ … thành …"; thẻ GT mang tên mới vẫn khớp chủ → I/J theo thẻ
    text2 = ('Bà: Trần Thị Thủy, sinh năm 1960\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
             '06/10/2022 Đính chính nội dung tên họ của bà Thủy từ bà Trần Thị Thủy thành bà Trần Thị Thúy theo hồ sơ số 1\n')
    rows2, _ = _rows(text2, _gt(('TRẦN THỊ THÚY', '024160000001', '05/05/1960', 'Nữ', 'Thôn C\nXã D, Tỉnh E')))
    assert [(r['H'], r['I'], r['J'], r['_rel']) for r in rows2] == [('Trần Thị Thúy', '024160000001', date(1960, 5, 5), 'Chủ trên GCN')]
    # Đính chính năm sinh (không có nhãn tên) không đổi H
    text3 = text2.replace('Đính chính nội dung tên họ của bà Thủy từ bà Trần Thị Thủy thành bà Trần Thị Thúy',
                          'Đính chính nội dung năm sinh của bà Trần Thị Thủy từ năm 1963 thành sinh năm 1960')
    assert [r['H'] for r in _rows(text3)[0]] == ['Trần Thị Thủy']


def test_k_theo_danh_xung_gcn_khong_theo_the():
    """K: "Ông" → Nam, "Bà" → Nữ theo GCN, kể cả khi thẻ GT ghi khác; "Hộ ông (bà)" không rõ → theo thẻ GT + ghi chú."""
    rows, _ = _rows('Bà: Nguyễn Thị Giả, sinh năm 1970\nThửa đất số: 1\n',
                    _gt(('NGUYỄN THỊ GIẢ', '024170000001', '01/01/1970', 'Nam', 'Thôn C\nXã D, Tỉnh E')))
    assert rows[0]['K'] == 'Nữ'
    rows2, _ = _rows('Hộ ông (bà): Tống Văn Xong\nThửa đất số: 1\n',
                     _gt(('TỐNG VĂN XONG', '024170000002', '01/01/1970', 'Nam', 'Thôn C\nXã D, Tỉnh E')))
    assert rows2[0]['K'] == 'Nam' and any('Cột K theo thẻ GT' in i for i in rows2[0]['_issues'])


@pytest.mark.parametrize('chu, m, n', [
    ('Ông: Nguyễn Văn An, sinh năm 1960', 'Cá nhân', ['Cá nhân']),
    ('Ông: Nguyễn Văn An, sinh năm 1960\nVà vợ: Bà Lê Thị Bình, sinh năm 1962', 'Vợ chồng', ['Chồng', 'Vợ']),
    ('Bà: Lê Thị Bình, sinh năm 1962\nÔng: Nguyễn Văn An, sinh năm 1960', 'Vợ chồng', ['Vợ', 'Chồng']),
    ('Hộ bà: Lê Thị Bình, sinh năm 1962\nÔng: Nguyễn Văn An, sinh năm 1960', 'Hộ gia đình', ['Chủ hộ', 'Chồng']),
    ('Hộ ông: Nguyễn Văn An, sinh năm 1960\nBà: Lê Thị Bình, sinh năm 1962\nÔng: Nguyễn Văn Cường, sinh năm 1985\n'
     'Bà: Nguyễn Thị Thay, sinh năm 1988', 'Hộ gia đình', ['Chủ hộ', 'Vợ', 'Thành viên', 'Thành viên']),
    ('Hộ gia đình: Ông Nguyễn Văn An, sinh năm 1960\nBà Lê Thị Bình, sinh năm 1962', 'Hộ gia đình', ['Chủ hộ', 'Vợ']),
    ('Hộ ông: Nguyễn Văn An, sinh năm 1960', 'Hộ gia đình', ['Chủ hộ']),
])
def test_m_n_phap_nhan_vai_tro(chu, m, n):
    rows, _ = _rows(chu + '\nThửa đất số: 1\nTờ bản đồ số: 2\n')
    assert [(r['M'], r['N']) for r in rows] == [(m, x) for x in n]


def test_m_chu_ho_trong_ghi_chu_nguon_goc_bien_dong_khong_tinh():
    text = ('Ông: Nguyễn Văn An, sinh năm 1960\nVà vợ: Bà Lê Thị Bình, sinh năm 1962\nThửa đất số: 1\n'
            'Nguồn gốc sử dụng: Thoả thuận phân chia tài sản chung hộ gia đình đất được Công nhận QSDĐ\nGhi chú: tách hộ, hộ khẩu số 12\n'
            'NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n25/05/2023 Đính chính địa chỉ hộ gia đình tại hồ sơ số 1\n')
    assert {r['M'] for r in _rows(text)[0]} == {'Vợ chồng'}


# ---------------------------------------------------------------- CHUYỂN QUYỀN: người nhận vào H–N, O/P/Q/R để trống (10/11/2026)
BIEN_DONG = ('Ông: Nguyễn Văn Dụ, CCCD: 024071000026\nVà vợ: Bà Ngô Thị Thay, CCCD: 024179000027\na. Thửa đất số: 1009; tờ bản đồ số: 56,\n'
             'e. Địa chỉ: Thôn Triệu, Xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang.\nLục Nam, ngày 27 tháng 5 năm 2025\n'
             'NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
             '04/4/2025 | Tặng cho bà Vũ Thị Ví, sinh năm 1962, Số CMND: 120 000 033, Địa chỉ thường trú: thôn Bưởi, xã Đan Hội, huyện '
             'Lục Nam, tỉnh Bắc Giang; tại mã hồ sơ: 008.07\n'
             '10/6/2025 | Chuyển nhượng cho Ông Ngô Minh Giả, năm sinh 1982, CCCD: 024082000028. Địa chỉ thường trú: thôn Triệu, xã Đan '
             'Hội, huyện Lục Nam, tỉnh Bắc Giang; tại mã hồ sơ: 008.08\n')


def test_chuyen_quyen_nguoi_nhan_vao_h_den_l_o_den_r_trong(cam_ly):
    """GCN có chuyển nhượng / tặng cho… → H/I/J/K/L là người nhận ở lần thay đổi CUỐI (người nhận lần trước không lập dòng), chủ cũ
    không lập dòng (ghi chú), M/N theo người nhận, O/P/Q/R để trống."""
    rows, issues = _rows(BIEN_DONG)
    r, = rows
    assert (r['H'], r['I'], r['J'], r['K']) == ('Ngô Minh Giả', '024082000028', '1982', 'Nam')
    assert r['L'] == 'thôn Triệu, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang'          # địa chỉ người nhận ghi trong dòng biến động
    assert (r['M'], r['N'], r['AZ']) == ('Cá nhân', 'Cá nhân', '')                   # không theo chủ cũ (vợ chồng)
    assert (r['O'], r['P'], r['Q'], r['R']) == ('', '', '', '')
    assert any('GCN có chuyển quyền (Chuyển nhượng)' in i and 'chủ cũ không lập dòng: Nguyễn Văn Dụ, Ngô Thị Thay' in i for i in issues)
    # Thẻ GT cùng tên người nhận → I = CCCD, J = ngày sinh trên thẻ; số CMND ghi trong dòng biến động vào AZ
    rows2, issues2 = _rows(BIEN_DONG.replace('CCCD: 024082000028', 'CMND: 121000001'),
                           _gt(('NGÔ MINH GIẢ', '024082099999', '10/11/1982', 'Nam', 'TDP Hai Mươi\nThị trấn Đồi Ngô, Lục Nam, Bắc Giang')))
    r2, = rows2
    assert (r2['H'], r2['I'], r2['J'], r2['AZ'], r2['_rel']) == ('Ngô Minh Giả', '024082099999', date(1982, 11, 10), '121000001', 'Chủ trên GCN')
    assert (r2['O'], r2['P']) == ('', '') and not any('không khớp' in i for i in issues2)
    # Thẻ GT của chủ cũ: không lập dòng, ghi chú riêng (không báo "không khớp người nào")
    _, issues3 = _rows(BIEN_DONG, _gt(('NGUYỄN VĂN DỤ', '024071000026', '01/02/1971', 'Nam', 'Thôn C\nXã D, Tỉnh E')))
    assert any('Thẻ GT của chủ cũ' in i and 'NGUYỄN VĂN DỤ' in i for i in issues3) and not any('không khớp' in i for i in issues3)


def test_nguoi_nhan_cung_la_chu_trang_cap_va_khong_chuyen_quyen(cam_ly):
    """Người nhận cũng là một chủ ở trang cấp (vợ chồng → tặng cho chồng): chỉ còn dòng người nhận, giữ số giấy tờ trang cấp, M/N theo
    người nhận (Cá nhân). Không có chuyển quyền → mỗi chủ ở trang cấp một dòng. O/P/Q/R luôn trống."""
    text = BIEN_DONG.replace('Chuyển nhượng cho Ông Ngô Minh Giả, năm sinh 1982, CCCD: 024082000028',
                             'Tặng cho Ông Nguyễn Văn Dụ, năm sinh 1971, CCCD: 024071000026')
    rows, issues = _rows(text)
    r, = rows
    assert (r['H'], r['I'], r['J'], r['M'], r['N']) == ('Nguyễn Văn Dụ', '024071000026', '1971', 'Cá nhân', 'Cá nhân')
    assert (r['O'], r['P'], r['Q'], r['R']) == ('', '', '', '')
    assert any('GCN có chuyển quyền (Tặng cho)' in i and 'chủ cũ không lập dòng: Ngô Thị Thay' in i for i in issues)
    khong, issues_k = _rows(BIEN_DONG.split('NHỮNG THAY ĐỔI')[0])
    assert [(x['H'], x['M'], x['N']) for x in khong] == [('Nguyễn Văn Dụ', 'Vợ chồng', 'Chồng'), ('Ngô Thị Thay', 'Vợ chồng', 'Vợ')]
    assert all((x['O'], x['P'], x['Q'], x['R']) == ('', '', '', '') for x in khong) and not any('chuyển quyền' in i for i in issues_k)


# ---------------------------------------------------------------- GT LÀ NGƯỜI KHÁC: O/P/Q theo thẻ (14/11/2026)
KHONG_CHUYEN = BIEN_DONG.split('NHỮNG THAY ĐỔI')[0]          # hai chủ Nguyễn Văn Dụ, Ngô Thị Thay; không có trang Những thay đổi
THE_CON = ('TRƯƠNG VĂN CON', '024089000041', '15/04/1989', 'Nam', 'Thôn Triệu\nXã Đan Hội, Lục Nam, Bắc Giang')
THE_DAU = ('NGUYỄN THỊ DÂU', '024199000042', '22/02/1999', 'Nữ', 'Thôn Chợ Sa\nXã Cẩm Lý, Lục Nam, Bắc Giang')
THE_CHAU = ('TRƯƠNG VĂN CHÁU', '024010000043', '01/01/2010', 'Nam', 'Thôn Chợ Sa\nXã Cẩm Lý, Lục Nam, Bắc Giang')


def test_gt_nguoi_khac_khong_chuyen_quyen_o_p_q_theo_the(cam_ly):
    """Người dùng chốt 14/11/2026: GCN không có sang tên / cho / nhượng mà file GT là giấy tờ của người khác (không thẻ nào khớp chủ trên
    GCN) → H–N theo GCN, O/P/Q theo thẻ GT (tên, số CCCD, nơi thường trú đổi 2 cấp); R trống; hàng tô xanh. Hai chủ, hai thẻ → ghép
    theo thứ tự."""
    from ocr import review
    rows, issues = _rows(KHONG_CHUYEN, _gt(THE_CON, THE_DAU), {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 2})
    assert [(r['H'], r['M'], r['N'], r['O'], r['P'], r['Q'], r['R']) for r in rows] == [
        ('Nguyễn Văn Dụ', 'Vợ chồng', 'Chồng', 'Trương Văn Con', '024089000041', 'Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh', ''),
        ('Ngô Thị Thay', 'Vợ chồng', 'Vợ', 'Nguyễn Thị Dâu', '024199000042', 'Thôn Chợ Sa, Xã Cẩm Lý, Thành phố Bắc Ninh', '')]
    assert [r['I'] for r in rows] == ['024071000026', '024179000027']        # I/J vẫn theo GCN (thẻ không phải của chủ)
    assert all(r['_rel'] == validate.REL_ID_DOC_OTHER_PERSON and review.warning_level(r) == 'xanh' for r in rows)
    assert any(i.startswith('GT là giấy tờ của người khác') and 'TRƯƠNG VĂN CON' in i for i in issues)
    assert not any('không khớp người nào' in i for i in issues)
    # Nhiều thẻ hơn chủ: thẻ thừa chỉ ghi chú; ít thẻ hơn chủ: chủ thứ hai để trống O/P/Q (dòng thiếu GT như cũ)
    rows3, issues3 = _rows(KHONG_CHUYEN, _gt(THE_CON, THE_DAU, THE_CHAU))
    assert [r['O'] for r in rows3] == ['Trương Văn Con', 'Nguyễn Thị Dâu']
    assert any('Thẻ GT không khớp người nào trên GCN' in i and 'TRƯƠNG VĂN CHÁU' in i for i in issues3)
    rows1, _ = _rows(KHONG_CHUYEN, _gt(THE_CON))
    assert [(r['O'], r['P'], r['_rel']) for r in rows1] == [('Trương Văn Con', '024089000041', validate.REL_ID_DOC_OTHER_PERSON),
                                                            ('', '', 'Trên GCN, thiếu GT')]


def test_gt_nguoi_khac_khi_co_the_khop_hoac_chuyen_quyen_o_p_q_trong(cam_ly):
    """Có thẻ khớp một chủ trên GCN (người dùng chốt 14/11/2026: chỉ ghi chú thẻ lạ), hoặc GCN có chuyển quyền (người nhận vào H–N),
    hoặc chuyển một phần thửa → O/P/Q trống, thẻ lạ chỉ ghi chú."""
    chu = ('NGUYỄN VĂN DỤ', '024071000026', '01/02/1971', 'Nam', 'Thôn Triệu\nXã Đan Hội, Lục Nam, Bắc Giang')
    rows, issues = _rows(KHONG_CHUYEN, _gt(chu, THE_CON))
    assert all((r['O'], r['P'], r['Q']) == ('', '', '') for r in rows)
    assert any('Thẻ GT không khớp người nào trên GCN' in i and 'TRƯƠNG VĂN CON' in i for i in issues)
    for text in (BIEN_DONG, BIEN_DONG.replace('Chuyển nhượng cho', 'Giảm diện tích 50 m2 do chuyển nhượng cho')):
        rows_c, issues_c = _rows(text, _gt(THE_CON))
        assert all((r['O'], r['P'], r['Q']) == ('', '', '') for r in rows_c)
        assert not any(i.startswith('GT là giấy tờ của người khác') for i in issues_c)


def test_gt_nguoi_khac_q_khong_doi_duoc_2_cap_giu_nhu_the(cam_ly):
    """Nơi thường trú trên thẻ ngoài địa bàn: Q giữ nguyên văn thẻ, ô Q tô vàng + ghi chú lý do."""
    from ocr import review
    ngoai = ('TRƯƠNG VĂN CON', '024089000041', '15/04/1989', 'Nam', 'TDP Hai Mươi\nThị trấn Đồi Ngô, Lục Nam, Bắc Giang')
    r = _rows(KHONG_CHUYEN, _gt(ngoai))[0][0]
    assert r['Q'] == 'TDP Hai Mươi, Thị trấn Đồi Ngô, Lục Nam, Bắc Giang' and review._low_conf(r, 'Q')
    assert any(i.startswith('Cột Q giữ địa chỉ thường trú như thẻ GT') for i in r['_issues'])


def test_q_thon_cu_gop_theo_thon_json(cam_ly, monkeypatch):
    """14/11/2026: thôn cũ đã gộp ghi ở khóa "old_village" của thon.json (Mỹ Sơn → Liên Phong) cũng đổi sang 2 cấp; thôn cũ "(một phần)"
    ở hai thôn mới thì không tự đổi."""
    monkeypatch.setattr(config, 'read_old_villages', lambda *a, **k: {
        'Liên Phong': {'Liên Phong': [], 'Mỹ Sơn': ['1']}, 'Vũ Xá': {'Hoàng Lạt (một phần)': []}, 'Hoàng Lạt': {'Hoàng Lạt (một phần)': []}})
    assert dia_chi.two_levels('Mỹ Sơn, Cẩm Lý, Lục Nam, Bắc Giang')['X'] == 'Thôn Liên Phong, Xã Cẩm Lý, Thành phố Bắc Ninh'
    tach = dia_chi.two_levels('Thôn Hoàng Lạt, xã Vũ Xá, huyện Lục Nam')
    assert not tach['ok'] and 'Vũ Xá, Hoàng Lạt' in tach['ly_do']


# ---------------------------------------------------------------- TÊN CHỦ: không dính chữ sau tên, tên đọc cụt (14/11/2026)
THUA = 'Thửa đất số: 32\nTờ bản đồ số: 3\nSố phát hành: AB 123456\n'
CO_GT = {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1}


def test_ten_khong_dinh_sinh_nam_mau_ho_ong_ba():
    """Bìa đỏ cũ chép liền "Hộ ông (bà): Dương Văn Bình Sinh năm: 1954" (kể cả "… | Sinh năm", "Hộ ông(bà)"): H chỉ là tên, năm sinh vào
    J; thẻ GT cùng tên khớp chủ (I/J theo thẻ) — trước đó H = "Dương Văn Bình Sinh năm: 1954", thẻ báo không khớp."""
    for dong in ('Hộ ông (bà): Dương Văn Bình Sinh năm: 1954', 'Hộ ông(bà): Dương Văn Bình | Sinh năm: 1954',
                 'Hộ ông (bà): Dương Văn Bình Sinh năm: [không đọc được]'):
        r, = _rows(dong + '\n' + THUA)[0]
        assert (r['H'], r['M'], r['N'], r['K']) == ('Dương Văn Bình', 'Hộ gia đình', 'Chủ hộ', ''), dong
        assert r['J'] == ('' if 'không đọc' in dong else '1954'), dong
    r, = _rows('Hộ ông (bà): Dương Văn Bình Sinh năm: 1954\n' + THUA,
               _gt(('DƯƠNG VĂN BÌNH', '024054000051', '03/04/1954', 'Nam', 'Thôn C\nXã D, Tỉnh E')), CO_GT)[0]
    assert (r['H'], r['I'], r['J'], r['K'], r['O'], r['_rel']) == ('Dương Văn Bình', '024054000051', date(1954, 4, 3), 'Nam', '', 'Chủ trên GCN')
    # tên thật "Sinh" / "Năm" không bị cắt; "A+B" vẫn tách hai người
    assert [x['H'] for x in _rows('Hộ ông (bà): Dương Văn Sinh Năm sinh: 1960\n' + THUA)[0]] == ['Dương Văn Sinh']
    assert [x['H'] for x in _rows('Hộ ông (bà): Dương Văn Sinh\n' + THUA)[0]] == ['Dương Văn Sinh']
    # tên kết thúc bằng "Nam" / "Năm" ngay trước "Sinh năm": không cắt mất chữ cuối ("nam sinh" ở đây không phải nhãn "Năm sinh")
    for dong, ten in (('Hộ ông (bà): Giáp Văn Nam Sinh năm: 1960', 'Giáp Văn Nam'), ('Hộ ông (bà): Phạm Thị Năm Sinh năm: 1962', 'Phạm Thị Năm'),
                      ('Hộ ông bà: Bùi Đức Nam Sinh năm: 1967', 'Bùi Đức Nam'), ('Hộ ông (bà): Vũ Trí Nam | Sinh năm: 1962', 'Vũ Trí Nam'),
                      ('Hộ ông Đào Đăng Nam Sinh năm: 1969', 'Đào Đăng Nam')):
        assert [(x['H'], x['J']) for x in _rows(dong + '\n' + THUA)[0]] == [(ten, dong[-4:])], dong
    assert [x['H'] for x in _rows('Hộ ông (bà) : Tống Văn Xong+Đỗ Thị Khuyết\n' + THUA)[0]] == ['Tống Văn Xong', 'Đỗ Thị Khuyết']


def test_ho_ong_ba_dang_gach_cheo_khong_thanh_ba():
    """"Hộ ông/bà: A", "Hộ ông bà: A": một người, là hộ, danh xưng không rõ giới tính (K theo thẻ GT, không có thì trống) — trước đó máy
    nhận "bà: A" nên K = Nữ, M = Cá nhân."""
    for dong in ('Hộ ông/bà: Dương Văn Hậu Sinh năm: 1950', 'Hộ ông bà: Dương Văn Hậu Sinh năm: 1950'):
        rows, _ = _rows(dong + '\n' + THUA)
        assert [(r['H'], r['J'], r['K'], r['M'], r['N']) for r in rows] == [('Dương Văn Hậu', '1950', '', 'Hộ gia đình', 'Chủ hộ')], dong
    r, = _rows('Hộ ông/bà: Dương Văn Hậu Sinh năm: 1950\n' + THUA,
               _gt(('DƯƠNG VĂN HẬU', '024050000052', '05/06/1950', 'Nam', 'Thôn C\nXã D, Tỉnh E')), CO_GT)[0]
    assert (r['K'], r['I'], r['_rel']) == ('Nam', '024050000052', 'Chủ trên GCN')


def test_ten_khong_dinh_chu_viet_hoa_sau_ten():
    """Chữ viết hoa ngay sau tên trên cùng dòng không thuộc tên: "Sinh năm", "Năm sinh", "Mất", "Thường trú", "Số CMND"; tên thật
    "Sinh", "Năm", "Thường" giữ nguyên."""
    rows, _ = _rows('Hộ ông Nguyễn Văn Sinh Sinh năm: 1962\nSố CMTND: 120351842\nBà Nguyễn Thị Ban Sinh năm: 1964\n' + THUA)
    assert [(r['H'], r['J'], r['AZ']) for r in rows] == [('Nguyễn Văn Sinh', '1962', '120351842'), ('Nguyễn Thị Ban', '1964', '')]
    for dong, ten in (('Bà: Nguyễn Thị Khuyên Năm sinh: 1963', 'Nguyễn Thị Khuyên'), ('Bà: Hoàng Thị Năm Mất', 'Hoàng Thị Năm'),
                      ('Ông: Vũ Trí Hòa Thường trú: thôn Triệu', 'Vũ Trí Hòa'), ('Ông Trương Công Vinh Số CMND: 122 343 679', 'Trương Công Vinh'),
                      ('Hộ ông: Phạm Hữu Sinh', 'Phạm Hữu Sinh'), ('Hộ bà: Đinh Thị Năm', 'Đinh Thị Năm'),
                      ('Bà: Vũ Thị Thường', 'Vũ Thị Thường'), ('Ông: Phạm Hữu Sinh sinh năm 1959', 'Phạm Hữu Sinh')):
        assert [r['H'] for r in _rows(dong + '\n' + THUA)[0]] == [ten], dong


def test_ten_gcn_doc_cut_khong_coi_the_la_nguoi_khac(cam_ly):
    """Tên GCN máy đọc cụt ("Hộ ông Phạm Đình [không đọc được]") mà thẻ GT trùng phần đầu ("PHẠM ĐÌNH THỌ"): không đủ căn cứ coi là
    người khác → O/P/Q trống, không tự ghép thẻ (cha con thường chung họ, đệm), ghi chú để người kiểm xem ảnh. Hai chủ, hai thẻ mà một
    cặp như vậy thì cả hồ sơ không điền O/P/Q."""
    the = ('PHẠM ĐÌNH THỌ', '024060000053', '01/02/1960', 'Nam', 'Thôn Chợ Sa\nXã Cẩm Lý, Lục Nam, Bắc Giang')
    rows, issues = _rows('Hộ ông Phạm Đình [không đọc được]\n' + THUA, _gt(the), CO_GT)
    r, = rows
    assert (r['H'], r['I'], r['O'], r['P'], r['Q'], r['_rel']) == ('Phạm Đình', '', '', '', '', 'Trên GCN, thiếu GT')
    assert any('Thẻ GT không khớp người nào trên GCN' in i and 'trùng phần đầu tên chủ GCN máy đọc là "Phạm Đình"' in i for i in issues)
    rows2, issues2 = _rows('Ông: Phạm Đình [không đọc được]\nBà: Ngô Thị Thay\n' + THUA, _gt(THE_DAU, the), CO_GT)
    assert all((x['O'], x['P'], x['Q']) == ('', '', '') for x in rows2) and not any(i.startswith('GT là giấy tờ của người khác') for i in issues2)
    # Thẻ không đọc được họ tên (CMND cũ): không coi là người khác — trước đó ra P/Q mà O trống
    khong_ten = [dict(x, ho_ten=dict(x['ho_ten'], value='')) for x in _gt(the)]
    rows3, issues3 = _rows('Ông: Ngô Minh Giả\n' + THUA, khong_ten, CO_GT)
    assert [(x['O'], x['P'], x['Q'], x['_rel']) for x in rows3] == [('', '', '', 'Trên GCN, thiếu GT')]
    assert any('Thẻ GT không khớp người nào trên GCN' in i and 'thẻ không đọc được họ tên' in i for i in issues3)
    # … nhưng chỉ loại riêng thẻ đó: thẻ có tên trong cùng hồ sơ vẫn vào O/P/Q theo thứ tự (dù thẻ không tên đứng trước)
    rows4, issues4 = _rows('Ông: Ngô Minh Giả\nBà: Ngô Thị Thay\n' + THUA, khong_ten + _gt(THE_DAU), CO_GT)
    assert [(x['H'], x['O'], x['P']) for x in rows4] == [('Ngô Minh Giả', 'Nguyễn Thị Dâu', '024199000042'), ('Ngô Thị Thay', '', '')]
    assert any(i.startswith('GT là giấy tờ của người khác') and 'NGUYỄN THỊ DÂU' in i for i in issues4)
    assert any('Thẻ GT không khớp người nào trên GCN' in i and 'thẻ không đọc được họ tên' in i for i in issues4)
    assert validate._truncated_name('Nguyễn Hữu', 'NGUYỄN HỮU CHÀO') and validate._truncated_name('Trần Văn Vận', 'Trần Văn')
    assert not validate._truncated_name('Nguyễn Hữu Chào', 'Nguyễn Hữu Chào') and not validate._truncated_name('Nguyễn', 'Nguyễn Hữu Chào')


def test_ho_phan_chia_cho_chu_ho_giu_thong_tin_trang_cap():
    """Hộ gia đình phân chia QSD đất chung cho chủ hộ (dòng biến động không nhắc lại năm sinh / số giấy tờ / địa chỉ): dòng người nhận
    giữ năm sinh, CMND, địa chỉ thường trú của trang cấp; M thành Cá nhân (không còn Hộ gia đình); thành viên khác không lập dòng."""
    text = ('Hộ ông: Nguyễn Văn An, sinh năm 1960, CMND số 120111222\nBà: Lê Thị Bình, sinh năm 1962\n'
            'Địa chỉ thường trú: Thôn C, xã D, huyện E\nThửa đất số: 5\nTờ bản đồ số: 3\n'
            'NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '12/3/2024 | Thỏa thuận phân chia quyền sử dụng đất chung của hộ gia đình cho ông Nguyễn Văn An theo hồ sơ số 5\n')
    rows, issues = _rows(text)
    r, = rows
    assert (r['H'], r['I'], r['J'], r['K'], r['L']) == ('Nguyễn Văn An', '120111222', '1960', 'Nam', 'Thôn C, xã D, huyện E')
    assert (r['M'], r['N'], r['AZ'], r['O'], r['R']) == ('Cá nhân', 'Cá nhân', '120111222', '', '')
    assert any('Phân chia quyền sử dụng đất chung của hộ gia đình' in i and 'chủ cũ không lập dòng: Lê Thị Bình' in i for i in issues)


CHU_HO_3_NGUOI = ('Hộ ông: Vũ Trí Khống, sinh năm 1960\nBà: Nguyễn Thị Nháp, sinh năm 1962\nÔng: Vũ Trí Giả, sinh năm 1985\n'
                  'Thửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n')


def test_nguoi_nhan_truoc_chu_nhan_chuyen_nhuong_cua_chu_cu():
    """GCN bìa đỏ cũ: "… nay thuộc quyền sử dụng của ông A (SN …) và bà B … do nhận chuyển nhượng … của hộ ông C" — người nhận là A, B
    (đứng TRƯỚC chữ "nhận"), C là chủ cũ (trước đó máy lấy tên sau từ khóa: C). Năm sinh "(SN 1972)"; địa chỉ dừng trước "do nhận"."""
    text = ('Hộ ông: Trần Văn Quý, sinh năm 1950\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '12/3/2008 | Xác nhận, thửa đất trong giấy chứng nhận quyền sử dụng đất này nay thuộc quyền sử dụng của ông Trần Văn Tám '
            '(SN 1972) và bà Nguyễn Thị Xuân (SN 1973), địa chỉ tại thôn Bưởi, xã Đan Hội, huyện Lục Nam do nhận chuyển nhượng quyền sử '
            'dụng đất của hộ ông Trần Văn Quý theo hợp đồng chuyển nhượng được UBND xã Đan Hội xác nhận ngày\n')
    rows, issues = _rows(text)
    assert [(r['H'], r['J'], r['K'], r['M'], r['N']) for r in rows] == [
        ('Trần Văn Tám', '1972', 'Nam', 'Vợ chồng', 'Chồng'), ('Nguyễn Thị Xuân', '1973', 'Nữ', 'Vợ chồng', 'Vợ')]
    assert {r['L'] for r in rows} == {'thôn Bưởi, xã Đan Hội, huyện Lục Nam'}
    assert any('GCN có chuyển quyền (Chuyển nhượng)' in i and 'chủ cũ không lập dòng: Trần Văn Quý' in i for i in issues)
    # Dòng chỉ ghi "nhận chuyển nhượng của hộ ông C" (không đọc được người nhận): không đoán — giữ chủ ở trang cấp + nhắc xác minh
    rows2, issues2 = _rows(text.replace('nay thuộc quyền sử dụng của ông Trần Văn Tám (SN 1972) và bà Nguyễn Thị Xuân (SN 1973), địa chỉ tại '
                                        'thôn Bưởi, xã Đan Hội, huyện Lục Nam do', 'do'))
    assert [r['H'] for r in rows2] == ['Trần Văn Quý'] and any('không nhận ra chuyển quyền' in i for i in issues2)


def test_tu_ho_thanh_cua_rieng_do_nhan_phan_chia():
    """"Chuyển QSD đất từ hộ bà X thành QSD đất của riêng ông Y và bà X; do nhận thỏa thuận phân chia …": người nhận là các tên sau
    "thành" (Y và X là cá nhân → Vợ chồng, không còn Hộ gia đình); số giấy tờ lấy ở lần nhắc có ghi số."""
    text = ('Hộ bà: Nguyễn Thị Lan, sinh năm 1963\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '15/6/2021 | Chuyển QSD đất từ hộ bà Nguyễn Thị Lan thành QSD đất của riêng ông Đỗ Văn Tân, sinh năm 1963, số CCCD 024063000001 '
            'và bà Nguyễn Thị Lan, sinh năm 1963, số CCCD 024163000002 địa chỉ thôn Kiệu Bắc, xã Cẩm Lý, huyện Lục Nam, tỉnh Bắc Giang; do '
            'nhận thoả thuận phân chia QSD đất chung của hộ gia đình; theo mã hồ sơ số 008.07\n')
    rows, issues = _rows(text)
    assert [(r['H'], r['I'], r['K'], r['M'], r['N']) for r in rows] == [
        ('Đỗ Văn Tân', '024063000001', 'Nam', 'Vợ chồng', 'Chồng'), ('Nguyễn Thị Lan', '024163000002', 'Nữ', 'Vợ chồng', 'Vợ')]
    assert {r['L'] for r in rows} == {'thôn Kiệu Bắc, xã Cẩm Lý, huyện Lục Nam, tỉnh Bắc Giang'}
    assert any('Phân chia quyền sử dụng đất chung của hộ gia đình' in i and 'chủ cũ' not in i for i in issues if 'GCN có chuyển quyền' in i)


def test_chuyen_quyen_mot_phan_giu_chu_trang_cap():
    """"Giảm diện tích … do chuyển nhượng thửa … cho ông D …. Diện tích còn lại của hộ ông B là …": chỉ chuyển một phần → chủ ở trang cấp
    vẫn là người của dòng (không lập dòng cho người mua phần tách ra), kèm ghi chú xác minh."""
    rows, issues = _rows(CHU_HO_3_NGUOI + '12/01/2024 | Giảm diện tích 845,2 m2 do chuyển nhượng thửa 11, tờ bản đồ 61 cho ông Dương Văn '
                         'Thử, sinh năm 1978 và bà Vũ Thị Dụ, sinh năm 1980, địa chỉ tại thôn Vườn, xã Đan Hội. Diện tích còn lại của hộ '
                         'Ông Vũ Trí Khống, bà Nguyễn Thị Nháp là 4288,5 m2, theo mã hồ sơ số 008.07\n')
    assert [(r['H'], r['M']) for r in rows] == [('Vũ Trí Khống', 'Hộ gia đình'), ('Nguyễn Thị Nháp', 'Hộ gia đình'), ('Vũ Trí Giả', 'Hộ gia đình')]
    assert any('chuyển quyền MỘT PHẦN' in i for i in issues) and not any('GCN có chuyển quyền' in i for i in issues)


def test_doan_can_chu_y_in_san_khong_phai_chuyen_quyen():
    """GCN bìa đỏ cũ in sẵn dưới bảng Những thay đổi "NGƯỜI ĐƯỢC CẤP GIẤY CHỨNG NHẬN … CẦN CHÚ Ý: … chuyển nhượng, thừa kế, tặng cho …":
    không thuộc phần biến động — dòng đổi ngày cấp CMND của hai trong ba chủ không thành "chuyển quyền" (trước đó: chủ thứ ba mất dòng)."""
    text = (CHU_HO_3_NGUOI + '09/12/2016 | Nội dung ngày cấp CMND của chủ sử dụng đất trên trang 2 GCN QSD đất có thay đổi nay của ông Vũ '
            'Trí Khống là ngày 09.12.2016, của bà Nguyễn Thị Nháp là ngày 09.12.2016 | PHÓ GIÁM ĐỐC\n'
            'NGƯỜI ĐƯỢC CẤP GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT CẦN CHÚ Ý :\n1. Được hưởng quyền và phải thực hiện nghĩa vụ của người sử '
            'dụng đất.\n2. Phải mang Giấy chứng nhận này đến đăng ký tại cơ quan có thẩm quyền khi: chuyển đổi, chuyển nhượng, cho thuê, '
            'thừa kế, tặng cho quyền sử dụng đất, thế chấp.\n')
    cert = extract.parse_gcn_pages([page_from_text(text, file='HS-GCN.pdf')], 'HS')
    assert len(cert['bien_dong']) == 1 and 'CẦN CHÚ Ý' not in cert['bien_dong'][0]['noi_dung']
    rows, issues = validate.build_rows('HS', [], [], cert, FILES)
    assert [(r['H'], r['M']) for r in rows] == [('Vũ Trí Khống', 'Hộ gia đình'), ('Nguyễn Thị Nháp', 'Hộ gia đình'), ('Vũ Trí Giả', 'Hộ gia đình')]
    assert not any('GCN có chuyển quyền' in i for i in issues)


def test_mot_moc_gom_hai_lan_chuyen_quyen_lay_lan_cuoi():
    """Bản chép hai cột lẫn dòng gom hai lần chuyển quyền vào một mốc: người nhận là các tên từ cụm "… cho" CUỐI CÙNG ("Chuyển nhượng
    QSD đất cho ông …" — có chữ chen giữa "chuyển nhượng" và "cho"), không lấy người nhận của lần tặng cho trước đó."""
    text = ('Ông: Nguyễn Văn An, sinh năm 1960\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '05/5/2020 | Tặng cho quyền sử dụng đất cho bà Nguyễn Thị Tra, sinh năm 1989, số CMND 030000035; địa chỉ tại thôn Giữa, xã Cẩm '
            'Lý theo mã hồ sơ số 109. | PHÓ GIÁM ĐỐC Chuyển nhượng QSD đất cho ông Dương Văn Thử, sinh năm 1978, CMND số 121000034, địa '
            'chỉ thường trú thôn Mỹ Sơn, xã Cẩm Lý; theo hồ sơ mã số 008\n')
    rows, issues = _rows(text)
    r, = rows
    assert (r['H'], r['I'], r['J'], r['L'], r['AZ']) == ('Dương Văn Thử', '121000034', '1978', 'thôn Mỹ Sơn, xã Cẩm Lý', '121000034')
    assert any('GCN có chuyển quyền (Chuyển nhượng)' in i and 'chủ cũ không lập dòng: Nguyễn Văn An' in i for i in issues)


def test_cccd_in_cach_quang_va_moi_nguoi_nhan_mot_dia_chi():
    """CCCD 12 số in cách quãng "0240 8900 0023" / "024 062 000 024" đọc đủ 12 số (trước đó dạng 3-3-3-3 bị cắt còn 9 số đầu → vào I như
    một số CMND). "… địa chỉ tại thôn A … và vợ: Bà …, địa chỉ tại thôn B …": mỗi người nhận lấy địa chỉ đứng sau tên mình."""
    text = ('Ông: Nguyễn Văn An, sinh năm 1960\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '05/5/2025 | Chuyển nhượng cho Ông Trần Văn Tạm, năm sinh 1989, CCCD: 0240 8900 0023, địa chỉ tại thôn Bưởi, xã Cẩm Lý, tỉnh Bắc '
            'Ninh và vợ: Bà Ngô Thị Gia, năm sinh 1999, số CCCD 024 199 000 029, địa chỉ tại thôn Hố Cao, xã Cẩm Lý, tỉnh Bắc Ninh. Hình '
            'thức sử dụng: Sử dụng chung của vợ và chồng, theo hồ sơ số 001.CN.001\n')
    rows, _ = _rows(text)
    assert [(r['H'], r['I'], r['L'], r['AZ']) for r in rows] == [
        ('Trần Văn Tạm', '024089000023', 'thôn Bưởi, xã Cẩm Lý, tỉnh Bắc Ninh', ''),
        ('Ngô Thị Gia', '024199000029', 'thôn Hố Cao, xã Cẩm Lý, tỉnh Bắc Ninh', '')]


def test_o_chu_ky_chen_giua_cau_bang_hai_cot():
    """Bản chép bảng hai cột chen ô cột phải (chức danh, tên người ký viết hoa, ô trống) vào giữa câu: tên người nhận, câu "do nhận …
    phân chia" và địa chỉ vẫn đọc liền (trước đó: tên cụt / lẫn "PHÓ GIÁM ĐỐC", địa chỉ đứt ở dấu |, vợ cũ vẫn bị coi là người nhận)."""
    dau = 'Ông: Trần Văn Cường, sinh năm 1950\nThửa đất số: 5\nTờ bản đồ số: 3\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
    rows, _ = _rows(dau + '05/5/2020 | Để thừa kế quyền sử dụng đất cho bà Nguyễn Thị | PHÓ GIÁM ĐỐC  | Gia, sinh năm: 1964, số CMND: 120 000 036 '
                    'địa chỉ | NGUYỄN ĐỨC GIẢ  | tại thôn Bưởi, xã Đan Hội, huyện Lục Nam, tỉnh Bắc |  | Giang theo mã hồ sơ: 109 |\n')
    r, = rows
    assert (r['H'], r['I'], r['J'], r['L']) == ('Nguyễn Thị Gia', '120000036', '1964', 'thôn Bưởi, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang')
    rows2, issues2 = _rows(dau + '05/8/2019 | Chuyển quyền sử dụng đất: từ của ông Trần Văn Tạm, |  | sinh năm 1986 và bà Nguyễn Thị Lan, sinh '
                           'năm 1989 thành |  | quyền sử dụng đất của riêng ông Trần Văn Tạm, sinh |  | năm 1986, số CMND 121000002, địa chỉ '
                           'thường trú thôn | GIÁM ĐỐC  | Bưởi, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang do nhận | NGUYỄN VĂN GIẢ  | phân '
                           'chia tài sản chung khi ly hôn theo Quyết định số |  | 001/2019/QĐST-HNGĐ |\n')
    r2, = rows2
    assert (r2['H'], r2['I'], r2['J'], r2['M']) == ('Trần Văn Tạm', '121000002', '1986', 'Cá nhân')
    assert r2['L'] == 'thôn Bưởi, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang'
    assert validate._remove_signature_cell('a | PHÓ GIÁM ĐỐC Đỗ Thị Hà | b') == 'a                Đỗ Thị Hà   b'      # giữ nguyên độ dài


def test_q_dia_chi_2_cap(cam_ly):
    """Tỉnh mới của Cẩm Lý là "Thành phố Bắc Ninh" (người dùng 11/11/2026: "Bắc Ninh giờ là thành phố rồi"); địa chỉ kiểu cũ ghi "Tỉnh Bắc
    Ninh" / "Bắc Ninh" / "Bắc Giang" vẫn nhận ra theo xã và về chuỗi mới; địa chỉ đã đúng chuỗi mới giữ nguyên."""
    moi = 'Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh'
    assert dia_chi.two_levels('Thôn Triệu, Đan Hội, Lục Nam, Bắc Giang')['X'] == moi
    assert dia_chi.two_levels('Thôn: Chợ Sa - Cẩm Lý - Huyện Lục Nam - Tỉnh Bắc Giang')['X'] == 'Thôn Chợ Sa, Xã Cẩm Lý, Thành phố Bắc Ninh'
    for cu in ('Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh', 'thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh', 'Thôn An Đức, Cẩm Lý, Bắc Ninh',
               'Thôn An Đức, Xã Cẩm Lý, TP. Bắc Ninh', moi):
        assert dia_chi.two_levels(cu) == {'X': moi, 'ok': True, 'ly_do': ''}, cu
    la = dia_chi.two_levels('Thôn Lạ, xã Vũ Xá, huyện Lục Nam')
    assert not la['ok'] and la['X'] == 'Thôn Lạ, xã Vũ Xá, huyện Lục Nam' and 'Lạ' in la['ly_do']
    ngoai = dia_chi.two_levels('TDP Hai Mươi, Thị trấn Đồi Ngô, Lục Nam, Bắc Giang')
    assert not ngoai['ok'] and ngoai['X'] == 'TDP Hai Mươi, Thị trấn Đồi Ngô, Lục Nam, Bắc Giang'
    assert dia_chi.commune_code('bất kỳ') == '07519'


def test_q_thon_cu_tach_khong_tu_doi(cam_ly, monkeypatch):
    """Thôn cũ tách về nhiều thôn mới ('thon_doi' ghi danh sách — Hoàng Lạt cũ → Vũ Xá + Hoàng Lạt, 13/11/2026): địa chỉ không nói phần
    nào nên không tự đổi dù tên trùng một thôn mới; danh sách một phần tử thì đổi như chuỗi."""
    cfg = {**config.ADDRESS_2_LEVEL['bac_ninh/cam_ly'], 'thon_doi': {'Hoàng Lạt': ['Vũ Xá', 'Hoàng Lạt'], 'Dăm': ['Vũ Xá']}}
    monkeypatch.setattr(dia_chi, '_config', lambda: cfg)
    tach = dia_chi.two_levels('Thôn Hoàng Lạt, xã Vũ Xá, huyện Lục Nam')
    assert tach == {'X': 'Thôn Hoàng Lạt, xã Vũ Xá, huyện Lục Nam', 'ok': False,
                    'ly_do': 'thôn "Hoàng Lạt" cũ đã tách về Vũ Xá, Hoàng Lạt — chọn thôn mới bằng tay'}
    assert dia_chi.two_levels('Thôn Dăm, xã Vũ Xá')['X'] == 'Thôn Vũ Xá, Xã Cẩm Lý, Thành phố Bắc Ninh'


# ---------------------------------------------------------------- THỬA ĐẤT: T … X
@pytest.mark.parametrize('v, want', [('70', '70'), ('02', '02'), ('152a', '152a'), ('0', ''), ('00', ''), ('—', ''), ('Triệu', ''),
                                     ('Thôn Bưởi', ''), ('', ''), (None, '')])
def test_t_u_chi_nhan_so(v, want):
    assert validate.sheet_parcel_number(v) == want


def test_t_trong_khi_manh_trich_do():
    rows, issues = _rows('Ông: Nguyễn Văn An, sinh năm 1960\na) Thửa đất số: 3 Mảnh trích đo: 09-2016\nb) Diện tích: 100,0 m2\n')
    assert (rows[0]['T'], rows[0]['U'], rows[0]['V'], rows[0]['W']) == ('', '3', '', '3')
    assert any('Mảnh trích đo' in i for i in issues)


@pytest.mark.parametrize('t, xa, v', [('70', 'Thôn Triệu, xã Đan Hội, huyện Lục Nam', '246'),
                                      ('47', 'Xóm Bến, xã Vũ Xá, huyện Lục Nam', '176'),
                                      ('129', 'thôn Hố Mỵ, xã Cẩm Lý, huyện Lục Nam', '129'),
                                      ('231', 'Thôn Triệu, xã Đan Hội, huyện Lục Nam', '231'),      # GCN mẫu mới: số tờ mới, giữ
                                      ('75', 'Thôn Triệu, xã Đan Hội, huyện Lục Nam', '75'),        # ngoài khoảng 1–74: giữ
                                      ('', 'Thôn Triệu, xã Đan Hội, huyện Lục Nam', '')])
def test_v_quy_doi_to_cam_ly_w_bang_u(cam_ly, t, xa, v):
    row = validate.apply_bddc_address({'T': t, 'U': '152', 'X': xa})
    assert (row['V'], row['W'], row['B']) == (v, '152', '07519')


def test_x_giu_dia_chi_nhu_gcn(cam_ly):
    rows, _ = _rows(BIEN_DONG)
    assert rows[0]['X'] == 'Thôn Triệu, Xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang' and rows[0]['V'] == '232' and rows[0]['W'] == '1009'


def test_gcn_nhieu_thua_so_thua_nhan_so_nguoi():
    text = ('Ông: Nguyễn Văn An, sinh năm 1960\nVà vợ: Bà Lê Thị Bình, sinh năm 1962\n'
            'Tờ bản đồ số | Thửa đất số | Diện tích (m²) | Hình thức sử dụng | Mục đích sử dụng | Thời hạn sử dụng | Nguồn gốc sử dụng\n'
            '73 | 9 | 193.1 | Sử dụng riêng | Đất chuyên trồng lúa nước | Đến ngày 15/10/2063 | NTC\n'
            '73 | 15 | 1415.6 | Sử dụng riêng | Đất chuyên trồng lúa nước | Đến ngày 15/10/2063 | NTC\n'
            '73 | 45 | 1946.3 | Sử dụng riêng | Đất trồng cây lâu năm | Lâu dài | NTC\nNgày 25 tháng 10 năm 2016\n')
    rows, _ = _rows(text)
    assert len(rows) == 6 and sorted({(r['H'], r['U']) for r in rows}) == sorted(
        (h, u) for h in ('Nguyễn Văn An', 'Lê Thị Bình') for u in ('9', '15', '45'))


# ---------------------------------------------------------------- LOẠI ĐẤT, NGUỒN GỐC: Z … AL
def test_ba_loai_dat_va_nguon_goc_so_hong():
    text = ('Ông: Nguyễn Văn An, CCCD: 024060000001\na. Thửa đất số: 10; tờ bản đồ số: 5, | b. Diện tích: 300,0m²,\n'
            'c. Loại đất: Đất ở tại nông thôn 100,0m²; Đất trồng cây lâu năm 150,0m²; Đất nuôi trồng thủy sản 50,0m²,\n'
            'Lục Nam, ngày 27 tháng 5 năm 2025\n')
    r, = _rows(text)[0]
    assert (r['Z'], r['AA'], r['AE'], r['AF'], r['AJ'], r['AK']) == ('ONT', 100.0, 'CLN', 150.0, 'NTS', 50.0)
    assert (r['AB'], r['AG'], r['AL']) == (
        'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
        'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất',
        'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất')
    assert all(x in validate.ORIGIN_LIST for x in (r['AB'], r['AG'], r['AL']))


@pytest.mark.parametrize('ma, ngay, want', [
    ('ONT', date(2009, 12, 9), 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'),
    ('LUC', date(2006, 12, 25), 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất'),
    ('ONT', date(2009, 12, 10), 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'),
    ('CLN', '29/10/2019', 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất'),
    ('ONT', '', ''), ('', date(2019, 1, 1), '')])
def test_nguon_goc_so_do_so_hong_theo_ngay_cap(ma, ngay, want):
    assert validate.origin(ma, ngay) == want


def test_nguon_goc_don_dkdd_luon_so_hong():
    """21/11/2026, người dùng: đơn ĐKĐĐ mặc định nguồn gốc theo sổ hồng × loại đất (ONT / ODT có thu tiền, loại khác không thu
    tiền); GCN vẫn theo ngày cấp. Bước 5 / Bước 4 (giu_trong_danh_sach): ô trống / ngoài danh sách điền, ô đúng danh sách giữ."""
    co, khong = validate.SAMPLE_ORIGIN[('hong', True)], validate.SAMPLE_ORIGIN[('hong', False)]
    assert (validate.origin('ODT', '', is_application=True), validate.origin('LUC', None, is_application=True)) == (co, khong)
    assert validate.origin('ONT', date(2005, 1, 1), is_application=True) == co and validate.origin('', '', is_application=True) == ''
    row = {'C': 'CHUACOGIAY_07519_232_197', 'D': '', 'Z': 'ONT', 'AB': '', 'AE': 'CLN', 'AG': 'Cha mẹ để lại',
           'AJ': 'LUC', 'AL': 'Nhà nước giao đất có thu tiền sử dụng đất', '_ma_ho_so': 'CHUACOGIAY_07519_232_197'}
    validate.apply_origin(row, keep_in_list=True)
    assert (row['AB'], row['AG'], row['AL']) == (co, khong, 'Nhà nước giao đất có thu tiền sử dụng đất')


def test_ky_hieu_cu_t_vuon_va_ma_ngoai_danh_sach():
    text = ('Hộ ông (bà): Trần Văn A + Lê Thị B\n'
            'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n'
            '9 | 108 | 400 | T | Lâu dài |\n9 | 108 | 536 | Vườn | 12/2053 |\n9 | 108 | 20 | Màu | 12/2053 |\nNgày 22 tháng 12 năm 2003\n')
    r = _rows(text)[0][0]
    assert (r['Z'], r['AE'], r['AJ']) == ('ONT', 'CLN', 'HNK')
    assert any('AJ = HNK không có trong danh sách chọn' in i for i in r['_issues'])
    assert r['AB'] == 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'          # sổ đỏ (2003), đất ở


def test_buoc5_tinh_lai_nguon_goc_ngoai_danh_sach():
    row = {'D': date(2019, 10, 29), 'Z': 'LUC', 'AB': 'Nhà nước công nhận quyền sử dụng đất', 'AE': 'ONT',
           'AG': 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'AJ': '', 'AL': ''}
    doi = validate.apply_origin(row, keep_in_list=True)
    assert doi == [('AB', 'Nhà nước công nhận quyền sử dụng đất',
                    'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất')]
    assert row['AG'] == 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'   # người kiểm chọn đúng danh sách: giữ


# ---------------------------------------------------------------- GIẤY TỜ: AZ, BB, BE
def test_az_bb_be():
    assert validate.document_column({'AZ': '120000031', 'I': '024058000030'}) == {'BB': '1', 'BE': '2'}
    assert validate.document_column({'AZ': '', 'I': '120000031'}) == {'BB': '', 'BE': ''}
    chet = {'C': 'AB 1', 'D': date(2019, 10, 29), 'I': validate.DEAD_I, 'J': date(1950, 1, 1)}      # người đã chết (22/11/2026)
    assert validate.document_column({'AZ': '120000031', **chet}) == {'BB': '1', 'BE': ''} and validate.classify(chet) == 'Đủ C, D, I, J'
    rows, _ = _rows('Ông: Nguyễn Văn An, CCCD: 024060000001\nThửa đất số: 1\n')
    assert rows[0]['AZ'] == '' and rows[0]['I'] == '024060000001'                # GCN ghi CCCD → không phải CMND
    text = ('Ông: Vũ Văn Kiểm, sinh năm 1975\nThửa đất số: 1\nNHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
            '15/11/2017 | Đính chính năm sinh của chủ sử dụng đất, nay là ông Vũ Văn Kiểm, sinh năm 1975, theo CMND số 120 000 037\n')
    assert _rows(text)[0][0]['AZ'] == '120000037'                                 # CMND trong trang Những thay đổi


def test_bang_ra_soat_cu_them_cot_moi_khi_luu(tmp_path):
    """Bảng rà soát tạo trước 05/11/2026 không có cột AJ/AK/AL/AZ: lưu từ form có giá trị ở các ô đó → thêm cột vào cuối bảng, không bỏ
    lặng lẽ; ô trống thì không thêm cột."""
    import openpyxl
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': 'HS#1', '_ma_ho_so': 'HS', '_issues': [], 'C': 'AA 1', 'H': 'Nguyễn Văn Giả'})
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [r], [], {'HS': (1, 0)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    for c in ('AZ', 'AL', 'AK', 'AJ'):                                        # bảng kiểu cũ: xóa bốn cột mới
        hm = {ws.cell(1, i).value: i for i in range(1, ws.max_column + 1)}
        ws.delete_cols(hm[review.data_header(c, dict(review.DATA_COLUMNS)[c])])
    wb.save(p)
    review.update_review(p, {'HS#1': {'H': 'Nguyễn Văn Giả', 'AJ': '', 'AZ': '120000001', 'AK': 12.5}})
    doc = {x['_id']: x for x in review.read_review(p)}['HS#1']
    assert (doc['AZ'], doc['AK'], doc.get('AJ', '')) == ('120000001', 12.5, '')
    tieu_de = [c.value for c in openpyxl.load_workbook(p)[review.SHEET][1]]
    assert review.data_header('AZ', 'Số CMND trên GCN') in tieu_de and review.data_header('AJ', 'Loại đất 3') not in tieu_de


# ---------------------------------------------------------------- Skill OCR Việt Yên (16/12/2026)
def test_ky_hieu_drm_ra_luk_va_t_theo_tdp(monkeypatch):
    """ĐRM → LUK; T (đất ở cũ): TDP Dục Quang → ODT, TDP khác → ONT (phân loại địa bàn 9)."""
    assert extract.OLD_SYMBOL_CODE['drm'] == 'LUK'
    mau = ('I- Tên người sử dụng đất\nÔng: Nguyễn Văn Giả Sinh năm: 1960\n'
           'II- Thửa đất\nSố tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng\n'
           '9 | 108 | 300 | T | Lâu dài\nĐịa chỉ thửa đất: TDP Dục Quang, Phường Việt Yên\n'
           'Ngày 25 Tháng 12 năm 2006\n')
    rows, _ = _rows(mau)
    assert rows[0]['Z'] == 'ODT'
    monkeypatch.setenv(validate.UNIT_ENV, 'Mỏ Thổ')
    rows, _ = _rows(mau.replace('TDP Dục Quang', 'TDP Mỏ Thổ'))
    assert rows[0]['Z'] == 'ONT'


def test_dong_chu_thieu_gt_loai_ca_ho_so():
    """GCN hai người, GT chỉ có một người → cả hồ sơ chưa đạt, nhãn THIEU_GIAY_TO_DONG_CHU."""
    gt = _gt(('NGUYỄN VĂN GIẢ', '012345678901', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    rows, issues = _rows(MAU_2006.replace('Ngô Văn Thử', 'Nguyễn Văn Giả'), gt)
    assert len(rows) == 2 and all(r['_loai_ca_ho_so'] for r in rows)
    assert all('THIEU_GIAY_TO_DONG_CHU' in r['_nhan_loi'] for r in rows)
    assert validate.classify(rows[0]) == 'Thiếu GT đồng chủ (loại cả hồ sơ)'
    assert any('THIEU_GIAY_TO_DONG_CHU' in i for i in issues)


def test_chu_da_mat_thua_ke_can_xac_minh():
    """Biến động ghi chủ đã chết, chưa đăng ký thừa kế → I = Chết, nhãn THUA_KE_CAN_XAC_MINH, CẦN SOÁT."""
    text = MAU_2006 + ('IV- Những thay đổi sau khi cấp giấy chứng nhận\n'
                       '05/5/2025: Ông Ngô Văn Thử đã chết, gia đình chưa đăng ký thừa kế.\n')
    rows, _ = _rows(text)
    assert rows[0]['I'] == validate.DEAD_I
    assert 'THUA_KE_CAN_XAC_MINH' in rows[0]['_nhan_loi']
    assert any('CẦN SOÁT' in i for i in rows[0]['_issues'])


def test_ma_xa_viet_yen_07777():
    assert config.DEFAULT_COMMUNE_CODE['bac_ninh/viet_yen'] == '07777'
    assert config.read_commune_code(locality='bac_ninh/viet_yen') == '07777'
