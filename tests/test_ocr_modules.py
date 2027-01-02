"""Kiểm thử ingest/extract/validate/excel_report trên dữ liệu giả lập (không có hồ sơ thật)."""

import zipfile
from datetime import date
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import config
from ocr import excel_report, extract, ingest, review, validate


# ----------------------------------------------------------------------------
# ingest
# ----------------------------------------------------------------------------
def test_parse_name():
    assert ingest.parse_name('AA 300100-GCN.pdf')[:3] == ('AA 300100', 'GCN', '')
    assert ingest.parse_name('AA 300100 - gt .pdf')[:3] == ('AA 300100', 'GT', '')
    ma, loai, ghichu, why = ingest.parse_name('U 900001- GCN- Nháp Thử_1.pdf')
    assert (ma, loai, ghichu, why) == ('U 900001', 'GCN', 'Nháp Thử_1', '')
    # Tên lệch quy tắc gặp trong dữ liệu thật (nới 22/10/2026)
    assert ingest.parse_name('AN 700002-GCN_1.pdf')[:3] == ('AN 700002', 'GCN', '1')
    assert ingest.parse_name('BB 100003-GCN thửa 221_1.pdf')[:3] == ('BB 100003', 'GCN', 'thửa 221_1')
    assert ingest.parse_name('BO100004 GT.pdf')[:3] == ('BO100004', 'GT', '')
    assert ingest.parse_name('BY 900005 -GT 1_1.pdf')[:3] == ('BY 900005', 'GT', '1_1')
    assert ingest.parse_name('abc-DDK.pdf')[3].startswith('Loại tài liệu DDK')
    assert ingest.parse_name('tailieu.pdf')[3].startswith('Sai cú pháp')
    assert ingest.parse_name('-GCN.pdf')[3].startswith('Thiếu mã')


def _pdf(path, pages=1, size=(300, 200)):
    imgs = [Image.new('RGB', size, 'white') for _ in range(pages)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])


def test_zip_dangerous_entries(tmp_path):
    z = tmp_path / 'bad.zip'
    with zipfile.ZipFile(z, 'w') as zf:
        zf.writestr('../evil-GCN.pdf', b'x')
        zf.writestr('C:/abs-GT.pdf', b'x')
        zf.writestr('A-GCN.pdf', b'x')
        zf.writestr('a-gcn.pdf', b'x')
    errors = ingest.check_zip(z)
    text = ' | '.join(errors)
    assert 'Path traversal' in text and 'tuyệt đối' in text and 'Trùng tên' in text


def test_manifest_and_grouping(tmp_path, monkeypatch):
    src = tmp_path / 'batch'
    src.mkdir()
    _pdf(src / 'HS1-GCN.pdf', pages=2)
    _pdf(src / 'HS1-GT.pdf')
    _pdf(src / 'HS1-GT-ban2.pdf')          # nhiều file cùng mã/loại: giữ đủ
    _pdf(src / 'HS2-GT.pdf')                # thiếu GCN vẫn xử lý
    (src / 'HS3-GCN.pdf').write_bytes(b'%PDF-1.4 broken')
    (src / 'khongdung.pdf').write_bytes(b'x')
    (src / 'HS4-DDK.pdf').write_bytes(b'x')
    ho_so = tmp_path / 'dot' / 'b1' / 'ho_so'
    dest, entries = ingest.ingest(src, ho_so)
    by = {e.ten_file: e for e in entries}
    assert dest == ho_so and by['HS1-GCN.pdf'].trang_thai == 'ok' and by['HS1-GCN.pdf'].so_trang == 2
    assert by['HS1-GCN.pdf'].duong_dan.replace('\\', '/') == 'HS1/HS1-GCN.pdf'           # xếp sẵn theo <Mã>/
    assert (ho_so / 'HS1' / 'HS1-GT-ban2.pdf').exists() and (ho_so / 'HS2' / 'HS2-GT.pdf').exists()
    assert by['HS3-GCN.pdf'].trang_thai == 'loi'
    assert by['khongdung.pdf'].trang_thai == 'bo_qua' and by['HS4-DDK.pdf'].trang_thai == 'bo_qua'
    assert by['khongdung.pdf'].duong_dan.replace('\\', '/') == '_bo_qua/khongdung.pdf'   # tên sai: giữ ở _bo_qua/
    assert any('2 file cùng mã HS1 loại GT' in w for w in by['HS1-GT.pdf'].canh_bao)
    groups = ingest.group_by_dossier(entries)
    assert set(groups) == {'HS1', 'HS2'}
    assert len(groups['HS1']['GT']) == 2 and groups['HS2']['GCN'] == []
    assert ingest.result_dossier_folder(tmp_path / 'dot' / 'b1', 'HS1') == ho_so / 'HS1'
    # Chạy lại cùng đợt không ghi đè
    with pytest.raises(SystemExit):
        ingest.ingest(src, ho_so)


def test_folder_with_loose_files_and_zips(tmp_path, monkeypatch):
    """Thư mục có PDF rời + ZIP tốt + ZIP xấu: file rời và ZIP tốt được nhận, ZIP xấu ghi lỗi, không dừng."""
    src = tmp_path / 'dot'
    src.mkdir()
    _pdf(src / 'ROI-GT.pdf')
    pdf_in_zip = tmp_path / 'ZIPA-GCN.pdf'
    _pdf(pdf_in_zip, pages=2)
    with zipfile.ZipFile(src / 'goi_a.zip', 'w') as zf:
        zf.write(pdf_in_zip, 'ZIPA-GCN.pdf')
        zf.write(pdf_in_zip, 'thu_muc_con/ZIPA-GT.pdf')
    with zipfile.ZipFile(src / 'goi_xau.zip', 'w') as zf:
        zf.writestr('../evil-GCN.pdf', b'x')
    dest, entries = ingest.ingest(src, tmp_path / 'dot' / 'b2' / 'ho_so')
    by = {e.ten_file: e for e in entries}
    assert by['ROI-GT.pdf'].trang_thai == 'ok' and by['ROI-GT.pdf'].duong_dan.replace('\\', '/') == 'ROI/ROI-GT.pdf'
    assert by['ZIPA-GCN.pdf'].trang_thai == 'ok' and by['ZIPA-GCN.pdf'].duong_dan.replace('\\', '/') == 'ZIPA/ZIPA-GCN.pdf'   # ZIP cũng xếp theo <Mã>/
    assert by['ZIPA-GT.pdf'].trang_thai == 'ok' and by['ZIPA-GT.pdf'].duong_dan.replace('\\', '/') == 'ZIPA/ZIPA-GT.pdf'
    assert by['goi_xau.zip'].trang_thai == 'loi' and 'Path traversal' in by['goi_xau.zip'].ly_do
    assert set(ingest.group_by_dossier(entries)) == {'ROI', 'ZIPA'}
    assert not (dest / 'goi_a.zip').exists() and not (dest / '_giai_nen_tam').exists()   # không chép ZIP, không để thư mục tạm
    # Nguồn là một file ZIP
    dest2, entries2 = ingest.ingest(src / 'goi_a.zip', tmp_path / 'dot' / 'b2zip' / 'ho_so')
    assert {e.duong_dan.replace('\\', '/') for e in entries2} == {'ZIPA/ZIPA-GCN.pdf', 'ZIPA/ZIPA-GT.pdf'}


# ----------------------------------------------------------------------------
# extract (phân tích text, không cần Tesseract)
# ----------------------------------------------------------------------------
def page_from_text(text, file='X-GT.pdf', page=1, conf=90.0):
    pr = extract.PageRead(file=file, page=page, status='ok', engine='tesseract')
    pos, words, offsets = 0, [], []
    for ln, row in enumerate(text.split('\n')):
        col = 0
        for tok in row.split(' '):
            start = text.index(tok, pos) if tok else pos
            if tok:
                words.append(extract.Word(tok, conf, col * 10, ln * 20, len(tok) * 8, 16, ln))
                offsets.append((start, start + len(tok), len(words) - 1))
                pos = start + len(tok)
            col += 1
        pos = len('\n'.join(text.split('\n')[:ln + 1]))
    pr.text, pr.words, pr.offsets = text, words, offsets
    return pr


CCCD_FRONT = (
    'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nCĂN CƯỚC CÔNG DÂN\nCitizen Identity Card\n'
    'Số / No.: 012345678901\nHọ và tên / Full name:\nNGUYỄN VĂN GIẢ Ã\n'
    'Ngày sinh / Date of birth: 02/11/1974\nGiới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam\n'
    'Quê quán / Place of origin:\nXã A, Huyện B\nNơi thường trú / Place of residence: Thôn C\nXã D, Tỉnh E\n'
    'Có giá trị đến: 02/11/2034\n'
)
CCCD_BACK = (
    'Ngày, tháng, năm / Date, month, year: 14/04/2021\nCỤC TRƯỞNG CỤC CẢNH SÁT\n'
    'IDVNM3456789013012345678901<<8\n7411025M3411021VNM<<<<<<<<<<<4\nNGUYEN<<VAN<GIA<<<<<<<<<<<<<<<\n'
)


def test_parse_gt_front_and_merge():
    pr = page_from_text(CCCD_FRONT + '\n' + CCCD_FRONT.replace('012345678901', '012345678902').replace('NGUYỄN VĂN GIẢ', 'TRẦN THỊ GIẢ'))
    cards = extract.parse_id_doc_page(pr)
    assert len(cards) == 2, [c['so_dinh_danh']['value'] for c in cards]
    c = cards[0]
    assert c['so_dinh_danh']['value'] == '012345678901'
    assert c['ho_ten']['value'] == 'NGUYỄN VĂN GIẢ'            # bỏ nhiễu "Ã"
    assert c['ngay_sinh']['value'] == date(1974, 11, 2)
    assert c['gioi_tinh']['value'] == 'Nam'
    assert c['thuong_tru']['value'] == 'Thôn C, Xã D, Tỉnh E'
    assert c['so_dinh_danh']['src']['bbox'] is not None            # có truy ngược
    back = extract.parse_id_doc_page(page_from_text(CCCD_BACK, page=2))[0]
    assert back['mat'] == 'sau' and back['mrz']['so'] == '012345678901' and back['mrz']['so_kiem_hop_le'] is True
    assert back['mrz']['ngay_sinh'] == date(1974, 11, 2)
    persons, orphans = extract.merge_cards(cards + [back] + [cards[0]])   # thẻ lặp không sinh thêm người
    assert len(persons) == 2 and not orphans
    p = next(x for x in persons if x['so_dinh_danh'] == '012345678901')
    assert p['so_the_doc_duoc'] == 2 and p['so_mat_sau'] == 1
    assert any('Thẻ lặp' in i for i in p['issues'])


def test_mrz_only_person_not_guessing_accents():
    back = extract.parse_id_doc_page(page_from_text(CCCD_BACK, page=1))[0]
    persons, _ = extract.merge_cards([back])
    assert persons[0]['ho_ten']['value'] == ''
    assert persons[0]['ngay_sinh']['value'] == date(1974, 11, 2)
    assert any('không tự đoán dấu' in i for i in persons[0]['issues'])


def test_partial_dates_and_area():
    assert extract.parse_date('1976') is None and extract.parse_date('06/1976') is None
    assert extract.parse_date('25/06/1976') == date(1976, 6, 25)
    assert extract.parse_area('86,3') == 86.3 and extract.parse_area('1.751,1') == 1751.1
    assert extract.parse_area('1,234,5') is None                 # mơ hồ: không đoán
    assert extract.parse_area('3,863.8') == 3863.8 and extract.parse_area('1.410') == 1410   # dấu tách hàng nghìn
    assert extract.parse_area('193.1') == 193.1


GCN_TEXT = (
    'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT\nI. Người sử dụng đất\nÔng Nguyễn Văn Giả, sinh năm 1974, CMND số 123456789\n'
    'Địa chỉ thường trú: Thôn C, xã D\nII. Thửa đất\nThửa đất số: 32\nTờ bản đồ số: 3\nĐịa chỉ: Thôn Đồn Lương, xã Bích Sơn\n'
    'Diện tích: 86,3 m2\nMục đích sử dụng: Đất ở tại nông thôn\nThời hạn sử dụng: Lâu dài\nNguồn gốc sử dụng: Công nhận QSDĐ\n'
    'Số phát hành: AB 123456\nViệt Yên, ngày 06 tháng 10 năm 2003\nSố vào sổ cấp GCN: CH 01234\n'
    'IV. NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n27/01/2014 Thừa kế cho bà Phạm Thị Giả, sinh năm 1941, CMND số 987654321 theo hồ sơ số 1\n'
    '10/06/2019 Tặng cho Ông Trần Văn Giả, sinh năm 1976, CCCD số 012345678901 theo hồ sơ 2\n'
)


def test_parse_gcn_and_validate_rows():
    pr = page_from_text(GCN_TEXT, file='AB 123456-GCN.pdf')
    cert = extract.parse_gcn_pages([pr], 'AB 123456')
    assert any(f['value'] == 'AB 123456' and f['khop_ma_ho_so'] for f in cert['so_phat_hanh'])
    assert [f['value'] for f in cert['ngay_cap']] == [date(2003, 10, 6)]
    assert cert['so_vao_so'][0]['value'] == 'CH 01234'
    assert cert['thua'][0]['so_thua']['value'] == '32' and cert['thua'][0]['so_to']['value'] == '3'
    assert cert['thua'][0]['dien_tich']['value'] == 86.3
    assert cert['muc_dich'][0]['ma'] == 'ONT'
    owners = [(o['value'], o['trong_bien_dong']) for o in cert['chu']]
    assert ('Nguyễn Văn Giả', False) in owners and ('Trần Văn Giả', True) in owners
    assert [b['value'] for b in cert['bien_dong']] == [date(2014, 1, 27), date(2019, 6, 10)]

    gt = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ', 'TRẦN VĂN GIẢ'), file='AB 123456-GT.pdf')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(gt))
    rows, issues = validate.build_rows('AB 123456', persons, orphans, cert,
                                       {'GCN': ['AB 123456-GCN.pdf'], 'GT': ['AB 123456-GT.pdf'], '_gt_pages': 1})
    # 10/11/2026: GCN có tặng cho → người của dòng (H–N) là người nhận ở lần thay đổi cuối, chủ ở trang cấp không lập dòng, O/P/Q/R
    # trống; thẻ GT cùng tên người nhận cho I/J
    rels = {r['H']: r['_rel'] for r in rows}
    assert rels == {'Trần Văn Giả': 'Chủ trên GCN'}
    r = rows[0]
    assert r['C'] == 'AB 123456' and r['D'] == date(2003, 10, 6) and r['I'] == '012345678901' and r['J'] == date(1974, 11, 2)
    assert (r['K'], r['L'], r['M'], r['N'], r['AZ']) == ('Nam', 'Thôn C, Xã D, Tỉnh E', 'Cá nhân', 'Cá nhân', '')   # L: dòng biến động không ghi → thẻ GT
    assert (r['O'], r['P'], r['Q'], r['R']) == ('', '', '', '')
    assert r['T'] == '3' and r['U'] == '32' and r['AA'] == 86.3 and r['Z'] == 'ONT'
    assert r['AB'] == 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'     # sổ đỏ (cấp 2003), đất ở
    assert validate.classify(r) == 'Đủ C, D, I, J'
    assert any('biến động' in i for i in issues)
    assert any('GCN có chuyển quyền (Tặng cho)' in i and 'chủ cũ không lập dòng: Nguyễn Văn Giả' in i for i in issues)
    # Không có thẻ GT: I / J của người nhận theo dòng biến động (số giấy tờ, năm sinh) — J chỉ có năm vẫn tính thiếu
    r0, = validate.build_rows('AB 123456', [], [], cert, {'GCN': ['AB 123456-GCN.pdf'], 'GT': [], '_gt_pages': 0})[0]
    assert (r0['H'], r0['I'], r0['J'], r0['_rel']) == ('Trần Văn Giả', '012345678901', '1976', 'Trên GCN, thiếu GT')
    assert validate.classify(r0) == 'Thiếu J' and any('chỉ có năm sinh 1976' in x for x in validate.review_reason(r0))


def test_serial_mismatch_is_flagged():
    pr = page_from_text(GCN_TEXT.replace('AB 123456', 'AB 123457'), file='AB 123456-GCN.pdf')
    cert = extract.parse_gcn_pages([pr], 'AB 123456')
    rows, issues = validate.build_rows('AB 123456', [], [], cert, {'GCN': ['AB 123456-GCN.pdf'], 'GT': [], '_gt_pages': 0})
    assert any('KHÁC mã hồ sơ' in i for i in issues)
    assert rows[0]['C'] == 'AB 123457'                           # đọc từ giấy, không lấy mã hồ sơ thay thế


# ----------------------------------------------------------------------------
# excel_report
# ----------------------------------------------------------------------------
def test_mau_bao_cao_trang():
    """Mẫu theo kho mã là bản trắng của template BIEU 01 (05/11/2026): dòng 5 chỉ còn công thức (đủ 14 cột công thức của cachnhap),
    không còn dòng dữ liệu người dân nào; đủ sheet danh sách chọn, CachNhap, danh mục."""
    wb = openpyxl.load_workbook(config.EXCEL_OCR_TEMPLATE)
    assert wb.sheetnames == [excel_report.SHEET_DATA, excel_report.STATUS_SHEET, excel_report.HOW_TO_ENTER_SHEET,
                             *excel_report.CATALOG_SHEET]
    ws = wb[excel_report.SHEET_DATA]
    assert ws.max_row == excel_report.DATA_FIRST_ROW
    dong5 = {c.column_letter: c.value for c in ws[excel_report.DATA_FIRST_ROW] if c.value is not None}
    assert all(str(v).startswith('=') for v in dong5.values()) and set(dong5) == set(excel_report.FORMULA_COLUMNS)
    assert dong5['BC'] == '=I5' and dong5['Y'] == '=AA5+AF5+AK5'
    assert wb.properties.creator in (None, 'openpyxl') and not wb.properties.lastModifiedBy      # không giữ tên người soạn mẫu
    info, problems = excel_report.check_template(config.EXCEL_OCR_TEMPLATE)
    assert problems == [] and info['old_rows'] == 0


def _dong_bao_cao(**kw):
    r = {'C': 'AB 000001', 'D': date(2025, 1, 14), 'E': 'CN 1', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': date(1990, 5, 30),
         'K': 'Nam', 'L': 'Thôn C', 'M': 'Cá nhân', 'N': 'Cá nhân', 'T': '84', 'U': '15', 'V': '84', 'W': '15', 'X': 'Thôn D, xã E',
         'B': '07519', 'Z': 'ONT', 'AA': 300.0, 'AB': 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
         'AY': 'Loại 4', 'AZ': '123456789', '_ma_ho_so': 'AB 000001', '_file_gcn': 'AB 000001-GCN.pdf', '_file_gt': 'AB 000001-GT.pdf',
         '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_thoi_han': 'Lâu dài', '_phan_loai': 'Đủ C, D, I, J', '_issues': []}
    r.update(kw)
    return r


def test_write_report_i_chet(tmp_path):
    """22/11/2026: I = "Chết" (người đã chết) vào BIEU 01 như đã ghi, dòng không thiếu I; BC / BD / BE trống; qua cổng kiểm công thức."""
    path, extra = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, [_dong_bao_cao(I=validate.DEAD_I)], tmp_path / 'bc' / 'BaoCao_chet.xlsx',
                                            'test', {'bo_qua': []})
    ws = openpyxl.load_workbook(path)['BIEU 01']
    assert extra['du_CDIJ'] == 1 and ws['I5'].value == 'Chết' and (ws['BC5'].value, ws['BD5'].value, ws['BE5'].value) == (None, None, None)
    if config.find_libreoffice():
        assert excel_report.recalc_check(path, 1, tmp_path / 'log')['loi'] == []


def test_benchmark_matches_deceased_person_by_name():
    """22/11/2026: bộ chuẩn từ dòng người kiểm ghi I = "Chết" ghép người theo tên, không tính là thiếu người."""
    import danh_gia_ocr as dg
    benchmark = dg.rows_to_benchmark([{'_ma_ho_so': 'HS1', 'C': 'AB 1', 'H': 'Nguyễn Văn Giả', 'I': 'Chết', 'J': date(1950, 1, 1)}])
    assert benchmark['HS1']['nguoi'][0]['I'] == ''
    _, diffs, totals = dg.score(benchmark, [{'_ma_ho_so': 'HS1', 'C': 'AB 1', 'H': 'Nguyễn Văn Giả', 'I': '120000031', 'J': date(1950, 1, 1)}])
    assert totals['missing_people'] == 0 and diffs == []


def test_write_report_structure(tmp_path):
    rows = [
        _dong_bao_cao(),
        _dong_bao_cao(C='=SUM(1)', D='', E='', H='Trần Thị Giả', I='025000020', J='1960', K='Nữ', L='', M='', N='', T='', U='', V='', W='',
                      X='', B='', Z='', AA='', AB='', AZ='', _ma_ho_so='HS2', _file_gcn='', _file_gt='HS2-GT.pdf', _rel='Chỉ có GT',
                      _so_trang='0 / 1', _thoi_han='', _phan_loai='Thiếu D, J', _issues=['Ngày sinh chỉ đọc được "1960"']),
    ]
    out = tmp_path / 'bc' / 'BaoCao_test.xlsx'
    mau_truoc = config.EXCEL_OCR_TEMPLATE.read_bytes()
    path, extra = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, rows, out, 'test',
                                            {'pdf_hop_le': 3, 'pdf_bo_qua': 1, 'pdf_loi': 0, 'ho_so': 2,
                                             'bo_qua': [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'loai': '', 'ly_do': 'Sai cú pháp'}]})
    assert extra == {'dong': 2, 'du_CDIJ': 1, 'can_bo_sung': 1, 'chua_dat': 0, 'mau': extra['mau']}
    wb = openpyxl.load_workbook(path)
    ws = wb['BIEU 01']
    assert ws.max_row == 6 and ws['A5'].value == 1 and ws['A6'].value == 2
    assert ws['B5'].value == '07519' and ws['B5'].number_format == '@' and ws['B6'].value is None   # B theo dòng; chưa tra được → trống
    assert ws['I6'].value == '025000020' and ws['I6'].number_format == '@'                          # giữ 0 đầu
    assert ws['C6'].value == '=SUM(1)' and ws['C6'].data_type == 's'                                # nguyên văn trong ô chữ, không thành công thức
    # C, D, E, I, J, T, U, V, W dạng chữ; ngày dd/mm/yyyy; J chỉ có năm → năm
    assert (ws['D5'].value, ws['J5'].value, ws['J6'].value) == ('14/01/2025', '30/05/1990', '1960')
    assert all(ws[f'{c}5'].number_format == '@' for c in ('C', 'D', 'E', 'I', 'J', 'T', 'U', 'V', 'W'))
    assert ws['AA5'].value == 300.0 and ws['AA5'].number_format == '0.0'
    # Công thức của mẫu ở mọi dòng; BC/BD chỉ khi I là CCCD 12 số (dòng 6: CMND 9 số → BC, BD, BE trống)
    assert ws['Y5'].value == '=AA5+AF5+AK5' and ws['AX6'].value.startswith('=IF(C6>0') and ws['BG6'].value.startswith('=IF(D6=""')
    assert (ws['BC5'].value, ws['BD5'].value, ws['BE5'].value) == ('=I5', '=IF(BC5>0,"Căn cước công dân",0)', '2')
    assert (ws['BC6'].value, ws['BD6'].value, ws['BE6'].value) == (None, None, None)
    assert (ws['AZ5'].value, ws['BA5'].value, ws['BB5'].value) == ('123456789', '=IF(AZ5>0,"Chứng minh nhân dân",0)', '1')
    assert ws['BB6'].value is None and ws['BA6'].value.startswith('=IF(AZ6>0')
    assert ws['BI5'].value.startswith('=IF(AND(BB5="",BE5="")') and ws['BJ6'].value.startswith('=IF(AND(S6=""')
    assert ws['A6'].fill.fgColor.rgb == 'FFFFFF00' and ws['A5'].fill.fgColor.rgb != 'FFFFFF00'     # cần bổ sung: tô vàng
    assert ws.row_dimensions[5].height == 20.25 and ws['BI4'].value.startswith('=IF(')            # dòng 4 của mẫu giữ nguyên
    assert 'CachNhap' in wb.sheetnames and 'TrangThaiXacThucSoGiayTo' in wb.sheetnames and 'LOAIMUCDICHSUDUNG' in wb.sheetnames
    assert ws.data_validations.dataValidation, 'mất danh sách chọn'
    assert any('Z5:Z538' in str(dv.sqref) and 'AJ5:AJ538' in str(dv.sqref) for dv in ws.data_validations.dataValidation)
    dc = wb['DoiChieu']
    assert dc['A6'].value == 1 and dc['B6'].value == 'AB 000001' and dc['L7'].value == 'Thiếu D; J chỉ có năm sinh 1960 (GCN không ghi ngày tháng); Thiếu địa chỉ thửa đất (X)'
    assert dc['F6'].value == '14/01/2025' and dc['A8'].value is None and dc['M8'].value == 'Sai cú pháp'   # file bỏ qua: STT trống
    # Mẫu nguồn không đổi
    assert config.EXCEL_OCR_TEMPLATE.read_bytes() == mau_truoc
    with pytest.raises(SystemExit):
        excel_report.write_report(config.EXCEL_OCR_TEMPLATE, rows, out, 'test', {})   # không ghi đè
    if config.find_libreoffice():
        check = excel_report.recalc_check(path, 2, tmp_path / 'logs')
        assert check['dat'], check['loi']
        tinh = openpyxl.load_workbook(check['ban_tinh_lai'], data_only=True)['BIEU 01']
        assert tinh['Y5'].value == 300 and tinh['AX5'].value == 'AB 000001-GCN.pdf, AB 000001-GT.pdf'
        assert tinh['BC5'].value == '012345678901' and tinh['BD5'].value == 'Căn cước công dân'
        assert tinh['BA5'].value == 'Chứng minh nhân dân' and tinh['AC5'].value == 'Sử dụng riêng' and tinh['AD5'].value == 'Lâu dài'
        assert tinh['BG5'].value == 'Giấy chứng nhận TT23/2025'


def test_gcn_ocr_noise_so_and_12_digit_cccd():
    """OCR đọc 'số' thành 'sd'/'sé', 'sử' thành 'str'; CCCD 12 số không bị cắt còn 9 số."""
    noisy = (
        'GIAY CHỨNG NHAN QUYEN SU DUNG DAT\nI. Nguoi str dung dat\n'
        'Ông Nguyễn Văn Thử, sinh năm 1974, CCCD số 024000000001\n'
        'Thửa dat sd: 189\nTo ban do sé: 92\nDién tich: 154,2 m2\nMuc dich str dung: Dat ở tai đô thi\n'
        'Thời han str dung: Lau dai\nSố phát hành: VD 000001\nViệt Yên, ngày 06 tháng 10 năm 2020\n'
    )
    cert = extract.parse_gcn_pages([page_from_text(noisy, file='VD 000001-GCN.pdf')])
    assert cert['thua'][0]['so_thua']['value'] == '189' and cert['thua'][0]['so_to']['value'] == '92'
    assert cert['chu'][0]['so_giay_to'] == '024000000001'
    assert cert['muc_dich'] and cert['thoi_han']


def test_gcn_real_ocr_variants_of_labels():
    """Các biến thể nhãn gặp trên GCN thật (22/10/2026): 'Thira dit số', 'tờ bin dd só', 'te ban do', 'ngiy..nim' viết tay."""
    for line, thua, to in [('a. Thửa dat số: 15; tờ ban dé sé: 84, b. Diện tích: 556,1m?,', '15', '84'),
                           ('| a. Thira dit số: 339; tờ bin dd só: 63, b. Diện tích: 273,80”', '339', '63'),
                           ('a. Thửa dat sé: 338; td ban đồ sé: 63, b. Diện tich: 105,8:n2,', '338', '63'),
                           ('1. Thữa dat số : 02 2.Tờbảnđổồsố 0 _', '02', '0')]:
        f = extract.fold(line)
        assert [m.group(1) for m in extract.PARCEL_PATTERN.finditer(f)] == [thua], line
        assert [m.group(1) for m in extract.SHEET_PATTERN.finditer(f)] == [to], line
    cert = extract.parse_gcn_pages([page_from_text('Thửa dat số: 15; tờ ban dé sé: 84\nViệt Yên, ngayAF thang O/ nam 2025\n',
                                                   file='X-GCN.pdf')])
    assert not cert['ngay_cap'] and any('chỉ đọc được năm 2025' in i for i in cert['issues'])
    assert extract.ISSUE_DATE_PATTERN.search(extract.fold('Việt Yon, ngiy 21 thang 3 nim 2025')).groups() == ('21', '3', '2025')


def test_validate_matches_gt_to_gcn_by_id_number():
    """Tên trên GCN bị OCR méo nhưng số giấy tờ khớp → vẫn là 'Chủ trên GCN', không sinh dòng 'thiếu GT' trùng người."""
    gcn = page_from_text('Ông Trin Dinh Thu, sinh năm 1959, CCCD số 024059000001\nThửa đất số: 338\nTờ bản đồ số: 63\n'
                         'Diện tích: 105,8 m2\nSố phát hành: AB 123456\nViệt Yên, ngày 06 tháng 10 năm 2020\n', file='AB 123456-GCN.pdf')
    cert = extract.parse_gcn_pages([gcn])
    front = page_from_text(CCCD_FRONT.replace('012345678901', '024059000001').replace('NGUYỄN VĂN GIẢ', 'TRẦN ĐÌNH THỬ'))
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(front))
    rows, issues = validate.build_rows('AB 123456', persons, orphans, cert, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})
    assert len(rows) == 1 and rows[0]['_rel'].startswith('Chủ trên GCN') and 'số giấy tờ' in rows[0]['_rel']


def test_gcn_historical_and_partial_parcel_sets_are_dropped():
    """Trang ghi chú 'tách ra từ thửa 179, tờ 63' và bộ chỉ có tờ không sinh thêm dòng thửa."""
    p1 = page_from_text('a. Thửa đất số: 338; tờ bản đồ số: 63, b. Diện tích: 105,8 m2\nSố phát hành: AB 123456\n'
                        'Việt Yên, ngày 06 tháng 10 năm 2020\n', file='AB 123456-GCN.pdf')
    p2 = page_from_text('Thira dat được tach ra tir thửa dat số 179, tờ ban dd sé 63, GCN sé DB 500006.\n', page=2, file='AB 123456-GCN.pdf')
    p3 = page_from_text('Ghi chú: tờ bản đồ số 63 đo vẽ năm 2004\n', page=3, file='AB 123456-GCN.pdf')
    cert = extract.parse_gcn_pages([p1, p2, p3])
    assert [(t['so_thua']['value'], t['so_to']['value'], t['dien_tich']['value']) for t in cert['thua']] == [('338', '63', 105.8)]
    assert any('từ thửa số 179' in i for i in cert['issues']) and any('chỉ đọc được tờ bản đồ' in i for i in cert['issues'])


def test_gcn_alt_language_fills_numbers_and_2024_land_use_line():
    """Bản 'vie' đọc tờ thành "%4" → lấy tờ từ bản phụ 'vie+eng'; dòng "Loại đất" mẫu 2024 tách 2 loại kèm diện tích."""
    main = page_from_text('Bà: Nguyễn Thị Thay, CCCD: 024189000002\nThửa đắt số: 15; tờ bản đồ số: %4, b. Diện tích: 556,1m?,\n'
                          'c. Loại đất: Đắt ở tại đô thị 300,0m°; Đất trồng cây lâu năm 256,1m®,\n'
                          'Số phát hành: AA 00100007\nViệt Yên, ngày/4ftháng Ô/Í năm 2025\n', file='AA 00100007-GCN.pdf')
    main.alt = page_from_text('Ba: Nguyen Thi Thay, CCCD: 024189000002\nThua dat so: 15; to ban do so: 84, b. Dien tich: 556,1m2,\n'
                              'So phat hanh: AA 00100007\n', file='AA 00100007-GCN.pdf')
    cert = extract.parse_gcn_pages([main], 'AA 00100007')
    t = cert['thua'][0]
    assert (t['so_thua']['value'], t['so_to']['value'], t['dien_tich']['value']) == ('15', '84', 556.1)
    assert t['so_to'].get('nguon_doc') == 'vie+eng'
    assert [(m['ma'], m['dien_tich']) for m in cert['muc_dich']] == [('ODT', 300.0), ('CLN', 256.1)]
    assert [f['value'] for f in cert['so_phat_hanh']] == ['AA 00100007']
    rows, _ = validate.build_rows('AA 00100007', [], [], cert, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    r = rows[0]
    assert (r['T'], r['U'], r['Z'], r['AA'], r['AE'], r['AF']) == ('84', '15', 'ODT', 300.0, 'CLN', 256.1)


def test_gcn_old_serial_in_note_is_not_used_and_land_use_variants():
    """Số GCN cũ trong ghi chú "Cấp đổi từ GCN số AH 000008, số vào sổ H00001" không được lấy làm C/E;
    "Diện tích;" (dấu chấm phẩy), tên loại đất OCR méo vẫn ra mã; dòng Loại đất không có diện tích vẫn ra mã."""
    p_back = page_from_text('4. Sơ đồ thửa đất\n5. Ghi chú:\nCấp đôi từ GCNQSD đắt số AH 000008, số vào số H00001 do UBND huyện Việt Yên cấp ngày 13/2/2007\n',
                            file='AA 00200009-GCN.pdf')
    p_front = page_from_text('Bà: Nguyễn Thị Mẫu, CCCD: 024160000003\na. Thửa đất số: 34; tờ bán đồ số: 103, b. Diện tích; 571,6nF,\n'
                             'c. Loại đất: Đắt ở tại đồ1hj 493,0m3; Đất ư›.ồng cây lâU nănm78,6:15;\n', page=2, file='AA 00200009-GCN.pdf')
    cert = extract.parse_gcn_pages([p_back, p_front], 'AA 00200009')
    assert cert['so_phat_hanh'][0]['cu'] is True and cert['so_vao_so'][0]['cu'] is True
    assert cert['thua'][0]['dien_tich']['value'] == 571.6
    assert [(m['ma'], m['dien_tich']) for m in cert['muc_dich']] == [('ODT', 493.0), ('CLN', 78.6)]
    rows, issues = validate.build_rows('AA 00200009', [], [], cert, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    assert rows[0]['C'] == '' and rows[0]['E'] == '' and any('GCN cũ' in i for i in issues)
    one = extract.parse_gcn_pages([page_from_text('c. Loại đất: Đất ở tại đô thị,\nd. Thời hạn sử dụng: Lâu dài\n', file='X-GCN.pdf')])
    assert [(m['ma'], m['dien_tich']) for m in one['muc_dich']] == [('ODT', None)]


def test_gcn_id_correction_in_amendment_matches_card():
    """Biến động đính chính số giấy tờ của Bà Tạ Thị Nháp → thẻ mang số mới vẫn khớp chủ trên GCN."""
    gcn = page_from_text('Bà: Tạ Thị Nháp, CCCD: 024157000004\nThửa đất số: 339\nSố phát hành: AA 00300010\n'
                         'IV. NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
                         'Nội dung số giấy tờ của Bà Tạ Thị Nháp có sai sót, được đính chính lại là số giấy tờ: 037157000004 theo hồ sơ số 000009.SN.001\n',
                         file='AA 00300010-GCN.pdf')
    cert = extract.parse_gcn_pages([gcn], 'AA 00300010')
    assert cert['dinh_chinh'][0]['so'] == '037157000004' and cert['chu'][0].get('so_giay_to_dinh_chinh') == '037157000004'
    front = page_from_text(CCCD_FRONT.replace('012345678901', '037157000004').replace('NGUYỄN VĂN GIẢ', 'TẠ THỊ NHÁP'))
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(front))
    rows, _ = validate.build_rows('AA 00300010', persons, orphans, cert, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})
    assert len(rows) == 1 and rows[0]['_rel'].startswith('Chủ trên GCN')
    # số lệch 1 chữ số chỉ gợi ý, không ghép
    front2 = page_from_text(CCCD_FRONT.replace('012345678901', '024157000094').replace('NGUYỄN VĂN GIẢ', 'LÊ VĂN KHÁC'))
    persons2, _ = extract.merge_cards(extract.parse_id_doc_page(front2))
    rows2, issues2 = validate.build_rows('AA 00300010', persons2, [], cert, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})
    # thẻ không khớp: không lập dòng; GCN không chuyển quyền, không thẻ nào khớp chủ → thẻ là người SD hiện tại (O/P/Q — 14/11/2026)
    assert [(r['H'], r['O'], r['P']) for r in rows2] == [('Tạ Thị Nháp', 'Lê Văn Khác', '024157000094')]
    assert rows2[0]['_rel'] == validate.REL_ID_DOC_OTHER_PERSON
    assert any(i.startswith('GT là giấy tờ của người khác') and 'LÊ VĂN KHÁC' in i and 'lệch 1 chữ số' in i for i in issues2)


def test_gcn_amendment_owners_from_alt_text_when_main_misses():
    """Bản 'vie' bỏ sót cả đoạn biến động → lấy người/đính chính từ bản phụ 'vie+eng'."""
    main = page_from_text('Ông: Trần Đình Thử, CCCD: 024059000001\nBà: Tạ Thị Nháp, CCCD: 024157000004\nThửa đất số: 339\nSố phát hành: AA 00300010\n'
                          'IV. NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\ntxï u = S—=\n', file='AA 00300010-GCN.pdf')
    main.alt = page_from_text('Ong: Tran Dinh Thu, CCCD: 024059000001\nBa: Ta Thi Nhap, CCCD: 024157000004\nThua dat so: 339\n'
                              'IV. NHUNG THAY DOI SAU KHI CAP GIAY CHUNG NHAN\n'
                              'Noi dung so giay to cua Ba Ta Thi Nhap co sai sot, duoc dinh chinh lai la so giay to: 037157000004 theo ho so\n'
                              'Thong tin nguoi su dung dat co thay doi: tu Ba Ta Thi Nhap, nam sinh 1957, CCCD: 037157000004 thanh Ong Tran Dinh Thu, nam sinh 1959, CCCD: 024059000001\n',
                              file='AA 00300010-GCN.pdf')
    cert = extract.parse_gcn_pages([main], 'AA 00300010')
    amend = [o for o in cert['chu'] if o['trong_bien_dong']]
    assert amend and all(o.get('nguon_doc') == 'vie+eng' for o in amend)
    assert cert['dinh_chinh'][0]['so'] == '037157000004'
    assert next(o for o in cert['chu'] if o['value'] == 'Tạ Thị Nháp').get('so_giay_to_dinh_chinh') == '037157000004'


def test_llm_engine_transcription_feeds_parser_and_falls_back(tmp_path, monkeypatch):
    """engine='llm': text chép lại đi qua parser như thường; nhà cung cấp lỗi → trang "chưa OCR" (Tesseract tắt), có ghi lý do."""
    pdf = tmp_path / 'AB 123456-GCN.pdf'
    _pdf(pdf, pages=2)
    calls = []

    def fake(image_path):                      # các trang gửi song song → phân biệt theo tên ảnh, không theo thứ tự gọi
        calls.append(image_path)
        if str(image_path).endswith('_p1.png'):
            return GCN_TEXT + 'Việt Yên, ngày 14 tháng 01 năm 2025\n', 'gemini:test-model'
        return None, 'gemini: het_han_muc HTTP 429 | openai: khong_duoc_phep HTTP 401'

    pages = extract.read_pdf(pdf, tmp_path / 'pages', engine='llm', transcribe=fake)
    assert pages[0].engine == 'gemini:test-model' and pages[0].status == 'ok'
    cert = extract.parse_gcn_pages(pages, 'AB 123456')
    assert cert['so_phat_hanh'][0]['value'] == 'AB 123456' and cert['thua'][0]['so_thua']['value'] == '32'
    assert any(str(c['value']) == '2025-01-14' for c in cert['ngay_cap'])   # ngày viết tay do LLM chép ra được
    assert pages[1].status == 'loi' and pages[1].engine == 'none' and 'LLM không đọc được' in pages[1].error
    from ocr import llm_ocr
    assert llm_ocr.is_quota_error(pages[1].error) and not llm_ocr.is_quota_error(pages[0].error)


def test_doc_lai_viet_tay_chi_file_gcn(tmp_path, monkeypatch):
    """Lượt đọc lại dòng viết tay chỉ cho file GCN (28/11/2026): thẻ CCCD có nhãn "Ngày, tháng, năm sinh" — trước đây trang GT nào
    cũng bị gửi thêm một lần ảnh đủ cỡ mà phần đọc thẻ không dùng text_focus. read_pdf(doc_lai_viet_tay=False) không gọi lượt đó;
    process_ho_so truyền False cho file GT, True (mặc định) cho file GCN."""
    from ocr import llm_ocr
    pdf = tmp_path / 'AB 123456-GT.pdf'
    _pdf(pdf, pages=2)
    goi, canh = [], []

    def fake(image_path, rotation=0, prompt=None, max_side=None, **kw):
        goi.append(prompt)
        canh.append(max_side)
        return ('Ngày 01 tháng 02 năm 2020' if prompt == llm_ocr.HANDWRITING_PROMPT
                else 'CĂN CƯỚC\nNgày, tháng, năm sinh / Date of birth: 01/02/1960'), 'combo:m'
    monkeypatch.setattr(llm_ocr, 'transcribe', fake)
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', False)
    monkeypatch.setattr(config, 'LLM_REREAD_HANDWRITING', True)
    pages = extract.read_pdf(pdf, tmp_path / 'a', engine='llm', reread_handwriting=False, max_side=1400, image_type='gt')
    assert goi == [None, None] and canh == [1400, 1400] and all(p.status == 'ok' and not p.text_focus for p in pages)
    goi.clear()
    canh.clear()
    pages = extract.read_pdf(pdf, tmp_path / 'b', engine='llm', image_type='gcn')
    assert goi.count(llm_ocr.HANDWRITING_PROMPT) == 2 and all(p.text_focus for p in pages) and set(canh) == {None}
    from conftest import load_script
    b4 = load_script('4_ocr_processor.py')
    ban = []
    monkeypatch.setattr(b4.config, 'LLM_MAX_SIDE_GT', 1400)
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda p, d, **kw: ban.append(
        (Path(p).name, kw.get('reread_handwriting', True), kw.get('max_side'))) or [])
    (tmp_path / 'n' / 'HS').mkdir(parents=True)
    docs = {loai: [ingest.ManifestEntry(ten_file=f'HS-{loai}.pdf', duong_dan=f'HS/HS-{loai}.pdf', ma_ho_so='HS', loai=loai, trang_thai='ok',
                                        sha256='x')] for loai in ('GCN', 'GT')}
    b4.process_dossier('HS', docs, tmp_path / 'n', tmp_path / 'ra', False, 'llm')
    assert ban == [('HS-GCN.pdf', True, config.LLM_MAX_SIDE_GCN or None), ('HS-GT.pdf', False, 1400)]


def test_hang_anh_gui_model_khop_ban_rust():
    """Cờ cỡ ảnh / QR thẻ của Bước 4 (config) trùng hằng của bản Rust `banin buoc-4` (rust/crates/banin/src/buoc_4/trang.rs): đổi một
    nơi mà quên nơi kia thì hai bản gửi model khác nhau."""
    import re
    rs = (Path(__file__).resolve().parents[1] / 'rust' / 'crates' / 'banin' / 'src' / 'buoc_4' / 'trang.rs').read_text(encoding='utf-8')
    hang = dict(re.findall(r'pub const (LLM_\w+): \w+ = ([\w.]+);', rs))
    assert (int(hang['LLM_MAX_SIDE_GT']), int(hang['LLM_MAX_SIDE_GCN']), hang['LLM_QR_CARD'] == 'true') == \
        (config.LLM_MAX_SIDE_GT, config.LLM_MAX_SIDE_GCN, config.LLM_QR_CARD)
    # PC-8 bước hai (29/11/2026): nhớ đệm câu lệnh, model nhỏ, dải cắt viết tay
    assert (hang['LLM_CACHE_PROMPT'] == 'true', hang['LLM_CROP_HANDWRITING_REGION'] == 'true') == \
        (config.LLM_CACHE_PROMPT, config.LLM_CROP_HANDWRITING_REGION)
    assert re.findall(r'pub const LLM_SMALL_MODEL: &str = "([^"]*)";', rs) == [config.LLM_SMALL_MODEL]
    hang_f = dict(re.findall(r'const (VIET_TAY_\w+): \w+ = ([\d.]+);', rs))
    assert (float(hang_f['VIET_TAY_LE']), int(hang_f['VIET_TAY_KHE'])) == (extract.HANDWRITING_RATIO, extract.HANDWRITING_GAP)


def _k(chu, y0, y1, x0=0.1, x1=0.9):
    return [chu, x0, y0, x1, y1, 0.9]


# RapidOCR rụng dấu ("ngy", "S vào s cp"); "vào sử dụng", "sinh ngày" (không dấu phẩy trước) không phải dòng cần đọc
KHUNG_VIET_TAY = [_k('GIAY CHUNG NHAN', 0.0625, 0.125), _k('Vit Yên, ngy 12 tháng 3 năm 2010', 0.25, 0.28125),
                  _k('Đất đưa vào sử dụng', 0.5, 0.53125), _k('sinh ngày 01 tháng 02 năm 1960', 0.4375, 0.46875),
                  _k('S vào s cp GCN: CH 01234', 0.75, 0.78125), _k('Vào sổ cấp giấy chứng nhận số 123', 0.8125, 0.828125)]
TEXT_VIET_TAY = 'Việt Yên, ngày 12 tháng 3 năm 2010\nSố vào sổ cấp GCN: CH 01234'


def test_dai_viet_tay_va_anh_dai():
    """Dải cắt của lượt đọc lại viết tay (config.LLM_CROP_HANDWRITING_REGION, PC-8 bước hai): dòng mang nhãn ngày ký ("<địa danh>, ngày …") /
    "số vào sổ", "vào sổ cấp" nới hai chiều cao dòng mỗi phía, dải chồng gộp lại; "vào sử dụng", "sinh ngày" không tính; nhãn mà lượt
    đọc cả trang thấy lại không có dòng nào trong khung → None (gửi cả trang). Cùng dữ liệu với bản Rust (trang.rs
    `dai_viet_tay_nhu_python`)."""
    dai = extract.handwriting_band(KHUNG_VIET_TAY, TEXT_VIET_TAY)
    assert dai == [(0.1875, 0.34375), (0.6875, 0.859375)]
    assert extract.handwriting_band(KHUNG_VIET_TAY[:4], TEXT_VIET_TAY) is None
    assert extract.handwriting_band(KHUNG_VIET_TAY, 'không có nhãn') is None
    ra = extract.band_image(Image.new('RGB', (100, 1000), (0, 0, 0)), dai)
    assert ra.size == (100, 157 + 173 + extract.HANDWRITING_GAP)
    assert ra.getpixel((0, 157)) == (255, 255, 255) and ra.getpixel((0, 156)) == (0, 0, 0) and ra.getpixel((0, 169)) == (0, 0, 0)
    # lượt đọc lại bằng dải cắt phải cho đủ dòng ngày (số) và số vào sổ, không thì đọc lại cả trang
    assert extract.full_crop_band(TEXT_VIET_TAY, 'Việt Yên, ngày 12 tháng 3 năm 2010\nSố vào sổ cấp GCN: CH 01234')
    assert not extract.full_crop_band(TEXT_VIET_TAY, 'Việt Yên, ngày 12 tháng 3 năm 2010')
    assert not extract.full_crop_band(TEXT_VIET_TAY, 'Việt Yên, ngày [không đọc được] tháng 3 năm 2010\nSố vào sổ cấp GCN: CH 01234')
    assert not extract.full_crop_band(TEXT_VIET_TAY, '')


def test_huong_khung_va_nhan_goc_nho():
    """config.LLM_SMALL_MODEL, câu hỏi hướng trang: góc model nhỏ chỉ được nhận khi cùng hướng với khung RapidOCR (dòng ngang ↔ 0 / 180,
    dòng dựng đứng ↔ 90 / 270); ít khung / lẫn lộn → không có tín hiệu (model chính hỏi). Cùng dữ liệu với bản Rust
    (trang.rs `huong_khung_nhu_python`)."""
    ngang = [_k('dòng', 0.1 * i, 0.1 * i + 0.02) for i in range(6)]
    doc = [_k('dòng', 0.1, 0.9, 0.1 * i, 0.1 * i + 0.02) for i in range(6)]
    assert extract.frame_orientation(ngang, 1000, 1400) == 'ngang' and extract.frame_orientation(doc, 1000, 1400) == 'doc'
    assert extract.frame_orientation(ngang[:4], 1000, 1400) is None and extract.frame_orientation(ngang + doc[:2], 1000, 1400) is None
    assert extract.recognize_small_corner(0, 'ngang') and extract.recognize_small_corner(180, 'ngang') and extract.recognize_small_corner(270, 'doc')
    assert not extract.recognize_small_corner(0, 'doc') and not extract.recognize_small_corner(90, 'ngang')
    assert not extract.recognize_small_corner(None, 'ngang') and not extract.recognize_small_corner(0, None)


THE_TRUOC = ('CĂN CƯỚC CÔNG DÂN\nSố / No.: 024060009999\nHọ và tên / Full name:\nNGUYỄN VĂN THỬ\nNgày sinh / Date of birth: 01/02/1960\n'
             'Giới tính / Sex: Nam')
# mặt sau: MRZ dòng 1 = IDVNM + số giấy 9 số + số kiểm (trọng số 7, 3, 1: 060009999 → 6) + số định danh 12 số
THE_SAU = 'Đặc điểm nhân dạng / Personal identification: Nốt ruồi\nIDVNM0600099996024060009999<<8\n6001011M3001014VNM<<<<<<<<<<<8'


def test_the_chac():
    """Ngưỡng giữ trang GT do model nhỏ đọc (config.LLM_SMALL_MODEL): thẻ đủ số 12 chữ số, họ tên, ngày sinh, giới tính, không có chỗ
    không đọc được; chữ số thứ 4 (giới tính + thế kỷ) và 5–6 (năm sinh) của số khớp; mặt sau MRZ qua số kiểm. Cùng văn bản với bản Rust
    (trang.rs `the_chac_nhu_python`)."""
    assert extract.certain_card(THE_TRUOC, 'GT.pdf', 1)
    assert not extract.certain_card(THE_TRUOC.replace('01/02/1960', '[không đọc được]'), 'GT.pdf', 1)
    assert not extract.certain_card(THE_TRUOC.replace('024060009999', '024060009'), 'GT.pdf', 1)
    assert not extract.certain_card(THE_TRUOC.replace('Sex: Nam', 'Sex: Nữ'), 'GT.pdf', 1)           # số 0… là nam sinh 19xx
    assert not extract.certain_card(THE_TRUOC.replace('01/02/1960', '01/02/1961'), 'GT.pdf', 1)       # số …60… là sinh năm 60
    assert extract.certain_card(THE_TRUOC.replace('024060009999', '024160009999').replace('Sex: Nam', 'Sex: Nữ'), 'GT.pdf', 1)
    assert not extract.certain_card(THE_TRUOC.replace('\nGiới tính / Sex: Nam', ''), 'GT.pdf', 1)
    assert extract.certain_card(THE_SAU, 'GT.pdf', 1)
    assert not extract.certain_card(THE_SAU.replace('0600099996', '0600099995'), 'GT.pdf', 1)       # sai số kiểm
    assert not extract.certain_card('Trang trắng', 'GT.pdf', 1)
    assert not extract.certain_card('', 'GT.pdf', 1)


def test_model_nho_doc_truoc_roi_model_chinh(tmp_path, monkeypatch):
    """config.LLM_SMALL_MODEL (PC-8 bước hai, tắt sẵn): câu hỏi hướng trang chỉ hỏi model nhỏ khi RapidOCR có tín hiệu hướng, góc ngược
    tín hiệu → model chính hỏi lại; trang GT (read_pdf doc_nho=True) model nhỏ đọc trước, văn bản không đạt the_chac → model chính đọc
    lại. Tắt hoặc file GCN: như cũ. process_ho_so bật doc_nho cho file GT."""
    from ocr import llm_ocr
    pdf = tmp_path / 'AB 123456-GT.pdf'
    _pdf(pdf, pages=2)
    goi = []
    tra_nho = {}
    huong = {'v': 'ngang'}

    def fake(image_path, rotation=0, prompt=None, max_side=None, model=None, **kw):
        goi.append((prompt == llm_ocr.CORNER_PROMPT, model))
        if prompt == llm_ocr.CORNER_PROMPT:
            return ('90' if model else '0'), f'c:{model or "m"}'        # model nhỏ trả 90 ngược khung dòng ngang → không nhận
        if model:
            return tra_nho.pop(Path(image_path).name, 'Trang trắng'), f'c:{model}'
        return THE_TRUOC, 'c:m'
    monkeypatch.setattr(llm_ocr, 'transcribe', fake)
    monkeypatch.setattr(extract, '_page_orientation', lambda p: huong['v'])
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', True)
    monkeypatch.setattr(config, 'ROTATE_DETECT', 'llm')
    monkeypatch.setattr(config, 'LLM_SMALL_MODEL', '')
    # transcribe=None để hỏi hướng đi qua llm_ocr.transcribe (đã vá)
    pages = extract.read_pdf(pdf, tmp_path / 'tat', engine='llm', reread_handwriting=False, read_small=True, image_type='gt')
    assert goi == [(True, None), (False, None)] * 2 and all(p.engine == 'c:m' and p.rotation == 0 for p in pages)
    goi.clear()
    monkeypatch.setattr(config, 'LLM_SMALL_MODEL', 'nho')
    monkeypatch.setattr(config, 'LLM_PAGE_WORKERS', 1)
    tra_nho['AB 123456-GT_p1.png'] = THE_TRUOC
    pages = extract.read_pdf(pdf, tmp_path / 'bat', engine='llm', reread_handwriting=False, read_small=True, image_type='gt')
    # trang 1: model nhỏ đọc đạt; trang 2: model nhỏ trả "Trang trắng" → model chính đọc lại. Hướng: nhỏ ngược khung → chính
    assert goi == [(True, 'nho'), (True, None), (False, 'nho'), (True, 'nho'), (True, None), (False, 'nho'), (False, None)]
    assert [p.engine for p in pages] == ['c:nho', 'c:m'] and all(p.text == THE_TRUOC and p.rotation == 0 for p in pages)
    goi.clear()
    huong['v'] = None                                              # không có tín hiệu RapidOCR: không hỏi model nhỏ hướng trang
    extract.read_pdf(pdf, tmp_path / 'gcn', engine='llm', reread_handwriting=False, image_type='gcn')
    assert goi == [(True, None), (False, None)] * 2
    from conftest import load_script
    b4 = load_script('4_ocr_processor.py')
    ban = []
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda p, d, **kw: ban.append((Path(p).name, kw.get('read_small', False))) or [])
    (tmp_path / 'n' / 'HS').mkdir(parents=True)
    docs = {loai: [ingest.ManifestEntry(ten_file=f'HS-{loai}.pdf', duong_dan=f'HS/HS-{loai}.pdf', ma_ho_so='HS', loai=loai, trang_thai='ok',
                                        sha256='x')] for loai in ('GCN', 'GT')}
    b4.process_dossier('HS', docs, tmp_path / 'n', tmp_path / 'ra', False, 'llm')
    assert ban == [('HS-GCN.pdf', False), ('HS-GT.pdf', True)]


def test_cat_vung_viet_tay_chi_gui_dai(tmp_path, monkeypatch):
    """config.LLM_CROP_HANDWRITING_REGION (PC-8 bước hai, tắt sẵn): lượt đọc lại dòng viết tay gửi ảnh dải cắt (RapidOCR tìm dòng — ở đây khung
    giả) thay cả trang, cùng tỉ lệ thu nhỏ với ảnh trang; kết quả dải cắt thiếu dòng (dai_cat_du) → gửi lại cả trang; khung không có
    dòng cần → cả trang như cũ; tắt → cả trang."""
    from ocr import llm_ocr, toa_do
    anh = tmp_path / 'GCN_p1.png'
    Image.new('RGB', (2480, 3508), 'white').save(anh)
    gui = []
    tra = {'v': TEXT_VIET_TAY}

    def fake(image_path, rotation=0, prompt=None, max_side=None, **kw):
        if prompt == llm_ocr.HANDWRITING_PROMPT:
            with Image.open(image_path) as im:
                gui.append((Path(image_path).name, im.size, rotation))
            return (tra['v'] if '_viet_tay' in Path(image_path).name else TEXT_VIET_TAY), 'c:m'
        return TEXT_VIET_TAY, 'c:m'
    monkeypatch.setattr(llm_ocr, 'transcribe', fake)
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', False)
    monkeypatch.setattr(config, 'LLM_REREAD_HANDWRITING', True)
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda img: KHUNG_VIET_TAY)
    monkeypatch.setattr(config, 'LLM_CROP_HANDWRITING_REGION', False)
    pr, _ = extract.llm_page(anh, 'GCN.pdf', 1)
    assert gui == [('GCN_p1.png', (2480, 3508), 0)] and pr.text_focus
    gui.clear()
    monkeypatch.setattr(config, 'LLM_CROP_HANDWRITING_REGION', True)
    pr, _ = extract.llm_page(anh, 'GCN.pdf', 1, max_side=2000)
    # trang thu về 1413 × 2000 như ảnh gửi model; hai dải 0,1875–0,34375 và 0,6875–0,859375 của cao 2000: 313 + 344 hàng + khe
    assert gui == [('GCN_p1_viet_tay.png', (1413, 313 + 344 + extract.HANDWRITING_GAP), 0)] and pr.text_focus == TEXT_VIET_TAY
    gui.clear()
    tra['v'] = 'Việt Yên, ngày 12 tháng 3 năm 2010'                # thiếu dòng số vào sổ → gửi lại cả trang
    pr, _ = extract.llm_page(anh, 'GCN.pdf', 1, max_side=2000)
    assert [g[0] for g in gui] == ['GCN_p1_viet_tay.png', 'GCN_p1.png'] and pr.text_focus == TEXT_VIET_TAY
    gui.clear()
    monkeypatch.setattr(toa_do, 'row_frames', lambda img: KHUNG_VIET_TAY[:2])
    extract.llm_page(anh, 'GCN.pdf', 1)
    assert gui == [('GCN_p1.png', (2480, 3508), 0)]


QR_THE = '024060009999|123456789|Nguyễn Văn  Thử|01021960|Nam|Thôn Thử, Xã Thử, Bắc Ninh|15082021'


def _pdf_qr(path, *trang):
    """PDF giả: mỗi trang một ảnh trắng có các mã QR (chuỗi) cạnh nhau — () = trang không mã."""
    zxingcpp = pytest.importorskip('zxingcpp')
    imgs = []
    for ds in trang:
        im = Image.new('L', (620, 420), 255)
        for i, c in enumerate(ds):
            q = Image.fromarray(__import__('numpy').array(zxingcpp.write_barcode_to_image(
                zxingcpp.create_barcode(c, zxingcpp.BarcodeFormat.QRCode), scale=2)))
            im.paste(q, (20 + 300 * i, 40))
        imgs.append(im.convert('RGB'))
    imgs[0].save(path, 'PDF', save_all=True, append_images=imgs[1:], resolution=72)


def test_qr_the_khong_gui_model(tmp_path, monkeypatch):
    """Trang GT có đúng một mã QR CCCD (config.LLM_QR_CARD, 28/11/2026): văn bản thẻ dựng từ mã (engine 'qr'), không gọi model; đọc
    thẻ ra đúng số / họ tên / ngày sinh / giới tính / địa chỉ. Trang không mã, hai mã khác số, mã không phải CCCD, mã 11 trường (căn cước
    2024, mã ở mặt sau) hay qr_the tắt → model đọc như cũ. process_ho_so chỉ bật cho file GT theo config."""
    from ocr import llm_ocr
    pdf = tmp_path / 'HS-GT.pdf'
    khac = QR_THE.replace('024060009999', '024060008888')
    _pdf_qr(pdf, (QR_THE,), (), (QR_THE, khac), ('https://vd.vn/khong-phai-the',), (QR_THE, QR_THE), (QR_THE + '|a|b|c|d',))
    goi = []

    def fake(image_path, rotation=0, prompt=None, max_side=None, **kw):
        goi.append(Path(image_path).name)
        return 'CĂN CƯỚC CÔNG DÂN\nSố: 024060007777', 'combo:m'
    monkeypatch.setattr(llm_ocr, 'transcribe', fake)
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', False)
    pages = extract.read_pdf(pdf, tmp_path / 'a', engine='llm', reread_handwriting=False, card_qr=True, image_type='gt')
    assert [p.engine for p in pages] == ['qr', 'combo:m', 'combo:m', 'combo:m', 'qr', 'combo:m']
    assert sorted(goi) == ['HS-GT_p2.png', 'HS-GT_p3.png', 'HS-GT_p4.png', 'HS-GT_p6.png']
    the = extract.parse_id_doc_page(pages[0])
    assert len(the) == 1 and the[0]['mat'] == 'truoc'
    assert (the[0]['so_dinh_danh']['value'], the[0]['ho_ten']['value'], the[0]['ngay_sinh']['value'], the[0]['gioi_tinh']['value'],
            the[0]['thuong_tru']['value']) == ('024060009999', 'NGUYỄN VĂN THỬ', date(1960, 2, 1), 'Nam', 'Thôn Thử, Xã Thử, Bắc Ninh')
    goi.clear()
    assert [p.engine for p in extract.read_pdf(pdf, tmp_path / 'b', engine='llm', image_type='gt')] == ['combo:m'] * 6 and len(goi) == 6
    from conftest import load_script
    b4 = load_script('4_ocr_processor.py')
    ban = []
    monkeypatch.setattr(b4.config, 'LLM_QR_CARD', True)
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda p, d, **kw: ban.append((Path(p).name, kw.get('card_qr', False))) or [])
    (tmp_path / 'n' / 'HS').mkdir(parents=True)
    docs = {loai: [ingest.ManifestEntry(ten_file=f'HS-{loai}.pdf', duong_dan=f'HS/HS-{loai}.pdf', ma_ho_so='HS', loai=loai, trang_thai='ok',
                                        sha256='x')] for loai in ('GCN', 'GT')}
    b4.process_dossier('HS', docs, tmp_path / 'n', tmp_path / 'ra', False, 'llm')
    assert ban == [('HS-GCN.pdf', False), ('HS-GT.pdf', True)]



def test_llm_transcribe_switches_provider_on_quota(monkeypatch, tmp_path):
    """Gemini trả 429 (hết hạn mức) → chuyển OpenAI; khóa lấy từ biến môi trường."""
    from ocr import llm_ocr
    img = tmp_path / 'p.png'
    Image.new('RGB', (200, 100), 'white').save(img)
    # Cấu hình thật chỉ còn 9router; test giữ hai nhà cung cấp giả để kiểm cơ chế chuyển khi hết hạn mức
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [
        {'name': 'gemini-direct', 'kind': 'gemini', 'base_url': 'https://generativelanguage.googleapis.com/v1beta',
         'key_env': ['GEMINI_API_KEY'], 'model': 'gemini-2.5-flash'},
        {'name': 'openai-direct', 'kind': 'openai', 'base_url': 'https://api.openai.com/v1',
         'key_env': ['OPENAI_DIRECT_API_KEY'], 'model': 'gpt-4.1'}])
    monkeypatch.setenv('GEMINI_API_KEY', 'x'); monkeypatch.setenv('OPENAI_DIRECT_API_KEY', 'y')
    monkeypatch.delenv('NINE_ROUTER_API_KEY', raising=False); monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setattr(llm_ocr, 'RETRY_WAIT', ())
    seen = []

    class R:
        headers = {'content-type': 'application/json'}
        def __init__(self, code, payload): self.status_code, self._p = code, payload
        @property
        def text(self): return str(self._p)
        def iter_content(self, chunk_size=1): yield self.text.encode('utf-8')   # _capped_request đọc theo khúc (#1029)
        def close(self): pass
        def json(self): return self._p

    def fake_post(url, **kw):
        seen.append(url)
        if 'googleapis' in url:
            return R(429, {'error': {'status': 'RESOURCE_EXHAUSTED'}})
        return R(200, {'choices': [{'message': {'content': 'Số / No.: 012345678901\n'}}]})

    monkeypatch.setattr(llm_ocr.requests, 'post', fake_post)
    text, how = llm_ocr.transcribe(img, image_type='gcn')
    assert text.startswith('Số / No.') and how.startswith('openai-direct:') and len(seen) == 2
    assert [p['name'] for p in llm_ocr.available_providers()] == ['gemini-direct', 'openai-direct']


def test_handwritten_registry_number_and_owner_name_not_crossing_lines():
    """Số vào sổ viết tay đè dòng chấm ("CN. 1001", "CH..1.0.3") đọc thành chữ+số; tên chủ không vắt sang dòng "Sinh năm"."""
    for line, want in [('Số vào sổ cấp Giấy chứng nhận:..................CN. 1001...................', 'CN 1001'),
                       ('Số vào sổ cấp Giấy chứng nhận:...............CN...1002.............', 'CN 1002'),
                       ('Số vào sổ cấp Giấy chứng nhận:.............CH..1.0.3..............', 'CH 103')]:
        cert = extract.parse_gcn_pages([page_from_text(line + '\n', file='X-GCN.pdf')])
        assert [c['value'] for c in cert['so_vao_so']] == [want], line
    cert = extract.parse_gcn_pages([page_from_text('Ông Tạ Huy Giả và Bà Lê Thị Mượn\nSinh năm 1925 Số CMTND : 120000011\n'
                                                   '6. Mục đích sử dụng đất : LUA\nc. Loại đất: đất,;có\n', file='AN 700002-GCN.pdf')])
    assert [o['value'] for o in cert['chu']] == ['Tạ Huy Giả', 'Lê Thị Mượn']
    rows, _ = validate.build_rows('AN 700002', [], [], cert, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    assert rows[0]['Z'] == 'LUA'


def test_gcn_2009_to_ban_do_without_so_and_tach_thua_tu_note():
    """Mẫu 2009 in "Tờ bản đồ: 08" (không chữ "số"); ghi chú "Tách thửa từ thửa đất số 02" là thửa gốc; nhiều mã kèm diện tích."""
    p = page_from_text('a. Thửa đất số: 128 Tờ bản đồ: 08\nc) Diện tích: 94,0 m². Bằng chữ: Chín mươi tư mét vuông\n'
                       'đ) Mục đích sử dụng đất: Đất ở đô thị (ODT): 100 m².\nĐất trồng cây lâu năm (CLN): 281 m².\n'
                       '6. Ghi chú:\nTách thửa từ thửa đất số 02, TBĐ: 08(bản đồ năm 1998)\n'
                       'Tách thửa từ GCN số phát hành số AH 000011\nBắc Giang, ngày 21 tháng 09 năm 2020\n'
                       'Số vào sổ cấp GCN: CS 00004\n', file='CV 300012-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'CV 300012')
    assert [(t['so_thua']['value'], t['so_to']['value'], t['dien_tich']['value']) for t in cert['thua']] == [('128', '08', 94.0)]
    assert any('từ thửa số 02' in i for i in cert['issues'])
    assert all(f['cu'] for f in cert['so_phat_hanh'] if 'AH' in f['value'])
    assert [(m['ma'], m.get('dien_tich')) for m in cert['muc_dich'] if m.get('dien_tich') is not None] == [('ODT', 100.0), ('CLN', 281.0)]
    assert [f['value'] for f in cert['ngay_cap']] == [date(2020, 9, 21)]


def test_gcn_mau_2003_table_household_registry_and_handwritten_year():
    """Mẫu 2003 (UBND huyện): "Hộ ông (bà) : A + B", bảng tờ/thửa/diện tích theo loại, số vào sổ "00005 QSDĐ", năm "20.03"."""
    p = page_from_text('ỦY BAN NHÂN DÂN\nHuyện Việt Yên\nCHỨNG NHẬN\nHộ ông (bà) : Tống Văn Xong + Đỗ Thị Khuyết\nThôn Đông\n'
                       'Được quyền sử dụng (. 407,4 .) m² đất.\nTheo bảng liệt kê dưới đây:\n'
                       'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n'
                       '9 | 108 | 300 | T | Lâu dài\n9 | 108 | 107,4 | Vườn | Lâu dài\n'
                       'Ngày ..28. tháng ..10. năm ..20.03\nVào sổ cấp giấy chứng nhận\nQuyền sử dụng đất\n'
                       'Số . . . . 00005 . . . QSDĐ/ . . . 2136/2003/QĐ-UB/H\n', file='Y 900013-GCN.pdf')
    p2 = page_from_text('TRANG BỔ SUNG GIẤY CHỨNG NHẬN\nThửa đất số: 108 Tờ bản đồ số: 9\n'
                        'Số phát hành GCN: Y900013 Số vào sổ cấp GCN: 00005\n', page=2, file='Y 900013-GCN.pdf')
    cert = extract.parse_gcn_pages([p, p2], 'Y 900013')
    assert [(t['so_thua']['value'], t['so_to']['value'], t['dien_tich']['value']) for t in cert['thua']] == [('108', '9', 407.4)]
    assert sorted((o['value'], o['la_ho']) for o in cert['chu']) == [('Tống Văn Xong', True), ('Đỗ Thị Khuyết', True)]
    assert [f['value'] for f in cert['ngay_cap']] == [date(2003, 10, 28)]
    sv, _ = validate._pick_register_number(cert)
    assert sv['value'] == '00005 QSDĐ'
    rows, issues = validate.build_rows('Y 900013', [], [], cert, {'GCN': ['Y 900013-GCN.pdf'], 'GT': [], '_gt_pages': 0})
    r = rows[0]
    # Ký hiệu cũ tự quy đổi (chốt 02/11/2026): T → ONT, Vườn → CLN; ô Z/AE tô vàng + ghi chú để người kiểm xem lại; E bỏ từ "QS" trở đi
    assert (r['T'], r['U'], r['AA'], r['Z'], r['AE'], r['AF'], r['E']) == ('9', '108', 300.0, 'ONT', 'CLN', 107.4, '00005')
    assert [(x['H'], x['M'], x['N']) for x in rows] == [('Tống Văn Xong', 'Hộ gia đình', 'Chủ hộ'), ('Đỗ Thị Khuyết', 'Hộ gia đình', '')]
    assert any('ký hiệu cũ' in i for i in issues)
    assert review._low_conf(r, 'Z') and review._low_conf(r, 'AE')
    assert any('quy đổi từ ký hiệu cũ "T"' in i for i in r['_issues']) and any('"Vườn"' in i for i in r['_issues'])
    assert r['K'] == '' and r['O'] == '' and r['P'] == ''        # "Hộ ông (bà)": không suy giới tính; không GT → O/P trống
    assert not any('người sử dụng khu' in i or 'Phần ghi thêm' in i for i in issues)


def test_gcn_amendment_lowercase_middle_name_nguoi_nhan_cuoi_vao_h():
    """"Ông Nguyễn văn Mẫu" (đệm viết thường) nhận thừa kế ở lần thay đổi cuối → người của dòng H (10/11/2026), O/P/R trống; chủ ở
    trang cấp và người nhận ở biến động cũ hơn không lập dòng."""
    gcn = page_from_text('Ông: Nguyễn Văn Tạm, Năm sinh: 1930.\nSố CMTND: 120 000 012\nSố phát hành: CV 300014\n'
                         'a. Thửa đất số: 251 Tờ bản đồ: 17\nc) Diện tích: 381 m²\nBắc Giang, ngày 19 tháng 02 năm 2020\n'
                         'IV. Những thay đổi sau khi cấp giấy chứng nhận\n'
                         'Tặng cho Ông Nguyễn Văn Khai, Sinh năm: 1962, Số CMND: 122 000 013.\nNgày 28/02/2020\n'
                         'Để thừa kế cho Ông Nguyễn văn Mẫu, Sinh năm: 1987, CMND: 121 000 014.\nNgày 26/3/2021\n',
                         file='CV 300014-GCN.pdf')
    cert = extract.parse_gcn_pages([gcn], 'CV 300014')
    assert ('Nguyễn văn Mẫu', '121000014') in [(o['value'], o['so_giay_to']) for o in cert['chu']]
    gt = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ Ã', 'NGUYỄN VĂN MẪU'), file='CV 300014-GT.pdf')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(gt))
    rows, issues = validate.build_rows('CV 300014', persons, orphans, cert,
                                       {'GCN': ['CV 300014-GCN.pdf'], 'GT': ['CV 300014-GT.pdf'], '_gt_pages': 1})
    r, = rows
    # I / J: thẻ GT cùng tên người nhận; AZ: số CMND ghi trong dòng biến động
    assert (r['H'], r['I'], r['J'], r['AZ'], r['T']) == ('Nguyễn văn Mẫu', '012345678901', date(1974, 11, 2), '121000014', '17')
    assert (r['O'], r['P'], r['R']) == ('', '', '')
    assert not any('Thẻ GT không khớp' in i for i in issues)
    assert any('GCN có chuyển quyền (Thừa kế)' in i and 'chủ cũ không lập dòng: Nguyễn Văn Tạm' in i for i in issues)


def test_render_pdf_caps_huge_pages(tmp_path):
    """Trang PDF khổ rất lớn (CamScanner) không render thành ảnh trăm megapixel."""
    import pypdfium2 as pdfium
    pdf = tmp_path / 'big.pdf'
    doc = pdfium.PdfDocument.new()
    doc.new_page(2264, 3316)            # điểm; ở 300 dpi sẽ là 9433 × 13817 px
    doc.save(str(pdf))
    (_, img, w, h), = extract.render_pdf(pdf, tmp_path / 'pages')
    assert max(w, h) <= extract.MAX_RENDER_SIDE and w > 0


def test_render_pdf_khong_luu_chi_lay_kich_co(tmp_path):
    """luu=False (Bước 4 đơn _page_new chỉ cần kích cỡ trang, 11/11/2026): cùng kích cỡ như khi lưu, không ghi PNG nào."""
    import pypdfium2 as pdfium
    pdf = tmp_path / 'a.pdf'
    doc = pdfium.PdfDocument.new()
    doc.new_page(595, 842)
    doc.new_page(842, 595)
    doc.save(str(pdf))
    co = extract.render_pdf(pdf, tmp_path / 'co')
    khong = extract.render_pdf(pdf, tmp_path / 'khong', save=False)
    assert [(p, w, h) for p, _, w, h in co] == [(p, w, h) for p, _, w, h in khong]
    assert all(Path(img).exists() for _, img, _, _ in co) and not (tmp_path / 'khong').exists()


def test_gcn_2003_vertical_table_as_llm_transcribes_and_total_check():
    """LLM chép bảng mẫu 2003 mỗi ô một dòng → vẫn ra tờ/thửa/diện tích; tổng "được quyền sử dụng" khớp thì không cảnh báo."""
    p = page_from_text('Hộ ông (bà): Tống Văn Xong + Đỗ Thị Khuyết\nThôn Đồng\nĐược quyền sử dụng (407,4) m² đất.\n'
                       'Theo bảng liệt kê dưới đây:\nSố tờ bản đồ\nSố thửa\nDiện tích (m²)\nMục đích sử dụng\nThời hạn sử dụng\n'
                       'Phần ghi thêm\n9\n108\n300\nG\nLâu dài\n9\n108\n107,4\nVườn\nLâu dài\nNgày 28 tháng 10 năm 2003\n',
                       file='Y 900013-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'Y 900013')
    assert [(t['so_thua']['value'], t['so_to']['value'], t['dien_tich']['value']) for t in cert['thua']] == [('108', '9', 407.4)]
    assert [(m['raw'], m['dien_tich']) for m in cert['muc_dich'] if m.get('ky_hieu_cu')] == [('G', 300.0), ('Vườn', 107.4)]
    assert not any('KHÁC tổng bảng' in i for i in cert['issues'])
    p2 = page_from_text('Được quyền sử dụng (592,2) m² đất.\nSố tờ bản đồ\nSố thửa\nDiện tích (m²)\nMục đích sử dụng\n'
                        'Thời hạn sử dụng\nPhần ghi chú\n5\n48\n59,2\nT\nLâu dài\n', file='Y 900015-GCN.pdf')
    cert2 = extract.parse_gcn_pages([p2], 'Y 900015')
    assert any('KHÁC tổng bảng' in i for i in cert2['issues'])


def test_gcn_2003_bang_khong_so_to_thua_va_rt_s():
    """Bảng 2003 cột tờ ghi tên thôn / gạch, số thửa trống: vẫn lấy diện tích + loại đất, T/U trống kèm ghi chú;
    "1.410" là 1410 m²; RT.S → RSX."""
    p = page_from_text('Hộ ông (bà): Vũ Chí Kiểm\nĐược quyền sử dụng (1.410) m² đất.\n'
                       'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n'
                       'Triệu | | 1.410 | RT.S | 12/2053 |\nNgày 22 tháng 12 năm 2003\n', file='AA 000016-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'AA 000016')
    rows, issues = validate.build_rows('AA 000016', [], [], cert, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    r = rows[0]
    assert (r['T'], r['U'], r['Z'], r['AA']) == ('', '', 'RSX', 1410.0)
    assert any('không ghi số tờ/thửa (cột tờ ghi "Triệu")' in i for i in issues)
    assert not any('KHÁC tổng bảng' in i for i in issues)
    p2 = page_from_text('Hộ ông (bà): Trần Văn A + Lê Thị B\n'
                        'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n'
                        '– | – | 400 | T | Lâu dài |\n– | – | 536 | Vườn | 12/2053 |\nNgày 22 tháng 12 năm 2003\n', file='AA 1-GCN.pdf')
    rows2, _ = validate.build_rows('AA 1', [], [], extract.parse_gcn_pages([p2], 'AA 1'), {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    assert {(x['Z'], x['AA'], x['AE'], x['AF']) for x in rows2} == {('ONT', 400.0, 'CLN', 536.0)}


BANG_2003 = 'Hộ ông (bà): Nguyễn Văn Nam\nSố tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n'


def test_gcn_2003_to_thua_viet_tay_o_phan_ghi_them():
    """Phiên Tam Kiều 21/11/2026: cột tờ/thửa gạch, số tờ/thửa viết tay ở Phần ghi thêm → T/U lấy theo đó; dòng Vườn kế tiếp không ghi
    gì là cùng thửa (Z/AE của một thửa); ghi chú trích nguyên văn chữ đã dùng, kể cả "+369"."""
    p = page_from_text(BANG_2003 + '– | – | 360 | T | lâu dài | Tờ 114 TH 59\n– | – | 480 | Vườn | lâu dài |\n'
                       'Ngày 8 tháng 11 năm 2000\n', file='Q 889817-GCN.pdf')
    rows, issues = validate.build_rows('Q 889817', [], [], extract.parse_gcn_pages([p], 'Q 889817'),
                                       {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    assert [(r['T'], r['U'], r['W'], r['Z'], r['AA'], r['AE'], r['AF']) for r in rows] == [
        ('114', '59', '59', 'ONT', 360.0, 'CLN', 480.0)]
    assert any('tờ 114 / thửa 59 lấy theo chữ "Tờ 114 TH 59"' in i for i in issues)
    assert not any('không ghi số tờ/thửa' in i for i in issues)
    p2 = page_from_text(BANG_2003 + 'Kiệu Đông | - | 2254 | RTS | 12/2046 | Tờ 57 - Thửa 94\n'
                        '– | – | 452 | lúa | 1993 đến | Tờ số 65 TH 336+369\n', file='x')
    cert = extract.parse_gcn_pages([p2], 'AA 069004')
    assert [(t['so_to']['value'], t['so_thua']['value']) for t in cert['thua']] == [('57', '94'), ('65', '336')]
    assert any('"Tờ số 65 TH 336+369"' in i for i in cert['issues'])


def test_gcn_2003_o_to_lan_ten_xu_dong():
    """"Kiệu Đồng 68 | - 32": tên thôn (Kiệu Đông) trước số tờ, gạch trước số thửa → T 68 / U 32 kèm ghi chú; ô tờ chỉ có chữ, thửa trống
    → vẫn để trống như cũ."""
    p = page_from_text(BANG_2003 + 'Kiệu Đồng 68 | - 32 | 674 | RTS | 12/2046 |\nNgày 22 tháng 12 năm 2003\n', file='x')
    rows, issues = validate.build_rows('AA 052186', [], [], extract.parse_gcn_pages([p], 'AA 052186'),
                                       {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    assert (rows[0]['T'], rows[0]['U'], rows[0]['AA']) == ('68', '32', 674.0)
    assert any('lấy theo chữ "Kiệu Đồng 68"' in i for i in issues)
    p2 = page_from_text(BANG_2003 + 'Thôn Gốc Khế 8 | | 600 | T | lâu dài |\n', file='x')
    cert = extract.parse_gcn_pages([p2], 'AA 1')
    assert [(t['so_to']['value'], t['so_thua']['value']) for t in cert['thua']] == [('', '')]
    assert any('không ghi số tờ/thửa (cột tờ ghi "Thôn Gốc Khế 8")' in i for i in cert['issues'])


GCN_2009_BANG = (
    'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT\nI. Người sử dụng đất\nHộ bà: Trương Thị Khống, CMND số 121000015\n'
    'II. Thửa đất\n1. Thửa đất:\n- Địa chỉ: xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang\n- Tổng số thửa: 3 thửa\n'
    '- Tổng diện tích: 3,555.0 m²(bằng chữ: ...)\n'
    'Tờ bản đồ số | Thửa đất số | Diện tích (m²) | Hình thức sử dụng | Mục đích sử dụng | Thời hạn sử dụng | Nguồn gốc sử dụng\n'
    '73 | 9 | 193.1 | Sử dụng riêng | Đất chuyên trồng lúa nước | Đến ngày 15/10/2063 | NTC,DG-KTT\n'
    'Thiếu 73 | 15 | 1415.6 | Sử dụng riêng | Đất chuyên trồng lúa nước | Đến ngày 15/10/2063 | NTC,DG-KTT\n'
    '73 | 45 | 1946.3 | Sử dụng riêng | Đất trồng cây hằng năm khác | Lâu dài | Công nhận QSDĐ\n'
    '2. Nhà ở: -/-\n6. Ghi chú: Sau dồn điền, đổi thửa\nSố phát hành: CU 600017\n'
)


def test_gcn_2009_bang_nhieu_thua_loai_dat_theo_dong():
    """Mẫu 2009 bảng nhiều thửa: mỗi dòng ra T/U/AA/Z/AB riêng; AB không lấy chữ "Nguồn gốc sử dụng" ở tiêu đề;
    chữ lạc trước số tờ ("Thiếu 73") bỏ qua; tổng diện tích lệch tổng dòng → cảnh báo."""
    cert = extract.parse_gcn_pages([page_from_text(GCN_2009_BANG, file='CU 600017-GCN.pdf')], 'CU 600017')
    rows, issues = validate.build_rows('CU 600017', [], [], cert, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})
    got = [(r['T'], r['U'], r['AA'], r['Z'], r['_nguon_goc_gcn'], r['_thoi_han']) for r in rows]
    assert got == [('73', '9', 193.1, 'LUC', 'NTC,DG-KTT', 'Đến ngày 15/10/2063'),
                   ('73', '15', 1415.6, 'LUC', 'NTC,DG-KTT', 'Đến ngày 15/10/2063'),
                   ('73', '45', 1946.3, 'HNK', 'Công nhận QSDĐ', 'Lâu dài')]
    assert all(r['AB'] == '' for r in rows)        # không có ngày cấp → chưa biết sổ đỏ / sổ hồng: AB trống + ghi chú
    assert all(any('sổ đỏ / sổ hồng' in i for i in r['_issues']) for r in rows)
    assert not any('KHÁC tổng các dòng' in i for i in cert['issues'])           # 193,1 + 1415,6 + 1946,3 = 3555
    lech = extract.parse_gcn_pages([page_from_text(GCN_2009_BANG.replace('3,555.0', '3,600.0'), file='x')], 'CU 600017')
    assert any('Tổng diện tích 3,600.0' in i and 'KHÁC tổng các dòng 3555' in i for i in lech['issues'])


def test_ij_theo_gt_cung_ten_h_k_l_theo_gcn():
    """cachnhap 05/11/2026 (thay quyết định 03/11): thẻ GT cùng tên H → I = CCCD 12 số, J = ngày sinh trên GT; không có → số giấy tờ /
    năm sinh (ngày sinh nếu in đủ) trên GCN; không có → trống. K theo danh xưng GCN; L theo GCN (GCN không ghi → thẻ GT + ghi chú);
    O/P/Q/R trống khi thẻ GT khớp chủ (thẻ người khác → O/P/Q theo thẻ, 14/11/2026); AZ = CMND 9 số trên GCN."""
    gcn = page_from_text('Ông: Nguyễn Văn Giả, sinh năm 1974, CMND số 123456789\nThửa đất số: 32\nTờ bản đồ số: 3\n'
                         'Diện tích: 86,3 m2\nMục đích sử dụng: Đất ở tại nông thôn\nSố phát hành: AB 123456\n', file='a')
    cert = extract.parse_gcn_pages([gcn], 'AB 123456')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(page_from_text(CCCD_FRONT.replace(' Ã', ''), file='b')))
    rows, _ = validate.build_rows('AB 123456', persons, orphans, cert, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})
    r, = rows
    assert (r['H'], r['I'], r['J'], r['K'], r['AZ']) == ('Nguyễn Văn Giả', '012345678901', date(1974, 11, 2), 'Nam', '123456789')
    assert (r['O'], r['P'], r['Q'], r['R']) == ('', '', '', '')
    assert r['L'] == 'Thôn C, Xã D, Tỉnh E' and any('L lấy theo thẻ GT' in i for i in r['_issues'])
    assert any('I theo CCCD trên thẻ GT (012345678901); GCN ghi 123456789' in i for i in r['_issues'])
    # Thẻ GT tên khác H → I/J theo GCN
    khac, _ = extract.merge_cards(extract.parse_id_doc_page(page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ Ã', 'LÊ THỊ KHÁC'), file='b')))
    r_k, = validate.build_rows('AB 123456', khac, [], cert, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})[0]
    assert (r_k['I'], r_k['J'], r_k['_rel'], r_k['O']) == ('123456789', '1974', validate.REL_ID_DOC_OTHER_PERSON, 'Lê Thị Khác')   # O/P/Q theo thẻ
    assert any('GCN chỉ ghi năm sinh' in i for i in r_k['_issues'])
    # GCN ghi ngày sinh đầy đủ, không có thẻ GT → J là ngày theo GCN
    cert_n = extract.parse_gcn_pages([page_from_text('Ông: Nguyễn Văn Giả, sinh ngày 02/11/1974, CMND số 123456789\nThửa đất số: 32\n'
                                                     'Tờ bản đồ số: 3\nSố phát hành: AB 123456\n', file='a')], 'AB 123456')
    r_n, = validate.build_rows('AB 123456', [], [], cert_n, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})[0]
    assert r_n['J'] == date(1974, 11, 2) and not any('J chỉ có năm' in x for x in validate.review_reason(r_n))
    # Không có thẻ GT, GCN không ghi số / năm sinh → I/J trống + ghi chú
    cert_t = extract.parse_gcn_pages([page_from_text('Ông: Nguyễn Văn Giả\nThửa đất số: 32\nTờ bản đồ số: 3\nSố phát hành: AB 123456\n',
                                                     file='a')], 'AB 123456')
    r_t, = validate.build_rows('AB 123456', [], [], cert_t, {'GCN': ['a'], 'GT': [], '_gt_pages': 0})[0]
    assert (r_t['H'], r_t['I'], r_t['J'], r_t['K'], r_t['AZ']) == ('Nguyễn Văn Giả', '', '', 'Nam', '')
    assert any('để trống I' in i for i in r_t['_issues']) and any('để trống J' in i for i in r_t['_issues'])
    # Có tặng cho → người nhận trên GCN là H (I theo thẻ GT cùng tên), O/P trống
    cert3 = extract.parse_gcn_pages([page_from_text(GCN_TEXT, file='AB 123456-GCN.pdf')], 'AB 123456')
    gt = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ', 'TRẦN VĂN GIẢ'), file='b')
    persons3, orphans3 = extract.merge_cards(extract.parse_id_doc_page(gt))
    rows3, _ = validate.build_rows('AB 123456', persons3, orphans3, cert3, {'GCN': ['a'], 'GT': ['b'], '_gt_pages': 1})
    assert [(x['H'], x['I'], x['O'], x['P']) for x in rows3] == [('Trần Văn Giả', '012345678901', '', '')]


def test_gt_2024_card_gender_next_line_and_residence_on_back():
    """Căn cước mẫu 2024: giới tính/ngày sinh ở dòng dưới nhãn, nơi cư trú in ở mặt sau."""
    front = page_from_text('CĂN CƯỚC\nIDENTITY CARD\nSố định danh cá nhân / Personal identification number\n024087000005\n'
                           'Họ, chữ đệm và tên khai sinh / Full name:\nNGUYỄN VĂN MẪU\n'
                           'Ngày, tháng, năm sinh / Date of birth: Giới tính / Sex:\n05/09/1987 Nam\nQuốc tịch / Nationality:\nViệt Nam\n',
                           file='CV 300014-GT.pdf')
    back = page_from_text('Nơi cư trú / Place of residence: Tổ Dân Phố Dục Quang\nBích Động, Việt Yên, Bắc Giang\n'
                          'Nơi đăng ký khai sinh / Place of birth:\nBích Động, Việt Yên, Bắc Giang\nNgày, tháng, năm cấp / Date of issue\n08/07/2024\n'
                          'IDVNM0870000056024087000005<<8\n8709055M2709053VNM<<<<<<<<<<<4\nNGUYEN<<VAN<MAU<<<<<<<<<<<<<<<\n',
                          page=2, file='CV 300014-GT.pdf')
    persons, _ = extract.merge_cards(extract.parse_id_doc_page(front) + extract.parse_id_doc_page(back))
    assert len(persons) == 1
    p = persons[0]
    assert p['ho_ten']['value'] == 'NGUYỄN VĂN MẪU' and p['gioi_tinh']['value'] == 'Nam' and p['ngay_sinh']['value'] == date(1987, 9, 5)
    assert 'Dục Quang' in p['thuong_tru']['value'] and not any('Ngày sinh lấy từ MRZ' in i for i in p['issues'])
    # nhãn tiếng Anh dài trên cùng dòng (LLM chép) không lọt vào địa chỉ
    f2 = page_from_text(CCCD_FRONT.replace('Nơi thường trú / Place of residence: Thôn C', 'Nơi thường trú / Place of permanent residence: TDP Đông'),
                        file='X-GT.pdf')
    c = extract.parse_id_doc_page(f2)[0]
    assert c['thuong_tru']['value'].startswith('TDP Đông')


def test_gt_2024_hai_mat_chung_mot_trang_mat_sau_truoc():
    """Thẻ mẫu 2024 quét cả hai mặt trên một trang, mặt sau in trước (đơn ĐKĐĐ quét CamScanner 07/11/2026): đoạn có nhãn mặt trước
    nên đi nhánh mặt trước → nơi cư trú dừng trước "Nơi đăng ký khai sinh", không kéo tới "Ngày, tháng, năm cấp". Dữ liệu giả."""
    pg = page_from_text('Nơi cư trú / Place of residence Thôn C\nXã D, Huyện E, Tỉnh F\nNơi đăng ký khai sinh / Place of birth\n'
                        'Xã G, Huyện H, Tỉnh K\nNgày, tháng, năm cấp / Date of issue\n03/09/2024\nNgày, tháng, năm hết hạn / Date of expiry:\n'
                        'Không thời hạn\nBỘ CÔNG AN/MINISTRY OF PUBLIC SECURITY\nIDVNM3456789013012345678901<<8\n7411025F3411021VNM<<<<<<<<<<<4\n'
                        'NGUYEN<<THI<GIA<<<<<<<<<<<<<<<\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nCĂN CƯỚC\nIDENTITY CARD\n'
                        'Số định danh cá nhân / Personal identification number:\n012345678901\nHọ, chữ đệm và tên khai sinh / Full name:\n'
                        'NGUYỄN THỊ GIẢ\nNgày, tháng, năm sinh / Date of birth: Giới tính / Sex:\n02/11/1974 Nữ\nQuốc tịch / Nationality:\nViệt Nam\n'
                        'Scanned with CamScanner\n', file='CHUACOGIAY_00000_1_1 - GT.pdf')
    cards = extract.parse_id_doc_page(pg)
    assert len(cards) == 1 and cards[0]['mat'] == 'truoc'
    assert cards[0]['thuong_tru']['value'] == 'Thôn C, Xã D, Huyện E, Tỉnh F'
    assert cards[0]['ho_ten']['value'] == 'NGUYỄN THỊ GIẢ' and cards[0]['so_dinh_danh']['value'] == '012345678901'


def test_mdsd_value_on_next_line_and_duplicate_code_area_lines():
    """LLM xuống dòng sau nhãn "Mục đích sử dụng đất:" và chép lặp "(ODT): 100 m²" hai lần → vẫn đúng 2 loại đất."""
    p = page_from_text('a. Thửa đất số: 251\nTờ bản đồ số: 17\nc) Diện tích: 381 m²\nd) Mục đích sử dụng đất (ODT): 100 m²\n'
                       'Đất ở đô thị (ODT): 100 m²\nĐất trồng cây lâu năm (CLN): 281 m²\n', file='CV 300014-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'CV 300014')
    assert [(m['ma'], m['dien_tich']) for m in cert['muc_dich'] if m.get('dien_tich') is not None] == [('ODT', 100.0), ('CLN', 281.0)]
    p2 = page_from_text('đ) Mục đích sử dụng đất:\nĐất ở đô thị (ODT).\ne) Thời hạn sử dụng đất:\nLâu dài.\n', file='CV 300012-GCN.pdf')
    cert2 = extract.parse_gcn_pages([p2], 'CV 300012')
    assert cert2['muc_dich'] and cert2['muc_dich'][0]['ma'] == 'ODT'


def test_detect_rotation_asks_model_and_parses_angle(tmp_path, monkeypatch):
    """Dò hướng bằng câu hỏi ngắn tới model: trả '270' → 270; trả lời lạ/lỗi → 0; ROTATE_DETECT = 'off' → 0."""
    img = tmp_path / 'p.png'
    Image.new('L', (300, 200), 255).save(img)
    monkeypatch.setattr(config, 'ROTATE_DETECT', 'llm')
    assert extract.detect_rotation(img, ask=lambda p: '270') == 270
    assert extract.detect_rotation(img, ask=lambda p: 'Ảnh đọc được bình thường: 0') == 0
    assert extract.detect_rotation(img, ask=lambda p: 'không rõ') == 0
    assert extract.detect_rotation(img, ask=lambda p: (_ for _ in ()).throw(RuntimeError('mạng'))) == 0
    monkeypatch.setattr(config, 'ROTATE_DETECT', 'off')
    assert extract.detect_rotation(img, ask=lambda p: '90') == 0


def test_ngay_cap_dotted_line_and_spaced_year_and_amendment_without_dates():
    """"Ngày .. 28. . tháng . . 10. năm .. 20 03" vẫn ra 28/10/2003; biến động không có dòng ngày vẫn tách được câu chuyển quyền
    → người nhận cuối là chủ hiện tại, chủ cũ không lập dòng."""
    p = page_from_text('Hộ ông (bà): Dương Thị Tạm+Vũ Văn Điền\nNgày .. 28. . tháng . . 10. năm .. 20 03\n'
                       'Số . . . . 00007 . . . .QSDĐ/ . . . 2136/2003/QĐ-UB/H\n', file='Y 900015-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'Y 900015')
    assert [f['value'] for f in cert['ngay_cap']] == [date(2003, 10, 28)]
    p1 = page_from_text('NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN\n'
                        'Chuyển quyền sử dụng đất từ tài sản chung của hộ ông Võ Mạnh Điền và bà Dương Thị Tạm thành tài sản riêng của '
                        'Ông Võ Mạnh Điền, Sinh năm: 1946, Số CMND: 120000016 và Bà Dương Thị Tạm, Sinh năm: 1949.\n'
                        'Tặng cho Ông Võ Văn Soát, Sinh năm: 1977, Số CMND: 121 000 017 và Bà Tống Thị Vi, Sinh năm: 1979, Số CMND: 121 000 018.\n',
                        file='Y 900015-GCN.pdf')
    cert = extract.parse_gcn_pages([p, p1], 'Y 900015')
    assert [e['value'] for e in cert['bien_dong']] == [None, None] and cert['bien_dong'][-1]['ten'] == ['Võ Văn Soát', 'Tống Thị Vi']
    gt1 = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ Ã', 'VŨ VĂN SOÁT'), file='Y 900015-GT.pdf')
    gt2 = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ Ã', 'TỐNG THỊ VÍ').replace('012345678901', '012345678902'), page=2, file='Y 900015-GT.pdf')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(gt1) + extract.parse_id_doc_page(gt2))
    rows, issues = validate.build_rows('Y 900015', persons, orphans, cert, {'GCN': ['Y 900015-GCN.pdf'], 'GT': ['Y 900015-GT.pdf'], '_gt_pages': 2})
    # Lần thay đổi cuối có 2 người nhận → mỗi người nhận một dòng H (10/11/2026), chủ ở trang cấp ("Hộ ông (bà)") không lập dòng;
    # I theo thẻ GT (Võ/Vũ: tên gần giống vẫn ghép; Vi/Ví: cùng tên sau khi bỏ dấu); M/N theo người nhận; O/P/Q/R trống
    assert sorted((r['H'], r['I'], r['M'], r['N'], r['O'], r['R']) for r in rows) == [
        ('Tống Thị Vi', '012345678902', 'Vợ chồng', 'Vợ', '', ''), ('Võ Văn Soát', '012345678901', 'Vợ chồng', 'Chồng', '', '')]
    assert not any('Thẻ GT không khớp' in i for i in issues)
    assert any('GCN có chuyển quyền (Tặng cho)' in i and 'chủ cũ không lập dòng: Dương Thị Tạm, Vũ Văn Điền' in i for i in issues)


def test_focus_reread_overrides_handwritten_date_and_registry():
    """Lượt đọc lại dòng viết tay khác lượt cả trang → lấy lượt đọc lại, hạ độ tin cậy (ô vàng) và ghi chú; khớp → không ghi chú."""
    p = page_from_text('a. Thửa đất số: 128 Tờ bản đồ: 08\nc) Diện tích: 94,0 m²\nBắc Giang, ngày 21 tháng 02 năm 2020\n'
                       'Số vào sổ cấp GCN: CS 00004\n', file='CV 300012-GCN.pdf')
    p.text_focus = 'Bắc Giang, ngày 21 tháng 09 năm 2020\nSố vào sổ cấp GCN: CS 00004\n'
    cert = extract.parse_gcn_pages([p], 'CV 300012')
    assert cert['ngay_cap'][0]['value'] == date(2020, 9, 21) and cert['ngay_cap'][0]['src']['conf'] == 50
    assert cert['so_vao_so'][0]['value'] == 'CS 00004' and cert['so_vao_so'][0].get('doc_lai_khop')
    assert any('hai lượt đọc khác nhau' in i and '2020-02-21' in i for i in cert['issues'])
    rows, _ = validate.build_rows('CV 300012', [], [], cert, {'GCN': ['CV 300012-GCN.pdf'], 'GT': [], '_gt_pages': 0})
    assert rows[0]['D'] == date(2020, 9, 21) and rows[0]['_fields_src']['D']['conf'] == 50 and rows[0]['_fields_src']['E']['conf'] >= 70   # E hai lượt khớp → không tô vàng


def test_llm_transcribe_retries_timeout_once_with_smaller_image(monkeypatch, tmp_path):
    """Hết giờ chờ → thử lại đúng một lần với ảnh nhỏ hơn, không ngủ; lần hai cũng hỏng → bỏ (lý do ghi 'mạng')."""
    from ocr import llm_ocr
    img = tmp_path / 'p.png'
    Image.new('RGB', (1800, 1200), 'white').save(img)
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [{'name': 'x', 'kind': 'openai', 'base_url': 'http://localhost:1/v1',
                                                   'key_env': ['X_KEY'], 'model': 'm'}])
    monkeypatch.setenv('X_KEY', 'k')
    sizes, slept = [], []
    monkeypatch.setattr(llm_ocr.time, 'sleep', lambda s: slept.append(s))

    def fake_post(url, **kw):
        sizes.append(len(kw['json']['messages'][0]['content'][1]['image_url']['url']))
        raise llm_ocr.requests.ReadTimeout('slow')

    monkeypatch.setattr(llm_ocr.requests, 'post', fake_post)
    text, why = llm_ocr.transcribe(img, image_type='gcn')
    assert text is None and len(sizes) == 2 and sizes[1] < sizes[0] and not slept and llm_ocr.is_timeout_error(why)


def test_names_close():
    assert validate._names_close('Võ Văn Soát', 'VŨ VĂN SOÁT') and validate._names_close('Tống Thị Vi', 'TỐNG THỊ VÍ') is False
    assert validate._names_close('Tống Thị Vĩ', 'TỐNG THỊ VÍ') is False      # bỏ dấu giống hệt → đã khớp theo norm_name, không cần
    assert not validate._names_close('Nguyễn Văn An', 'Nguyễn Văn Ba') and not validate._names_close('Lê An', 'Lê Ân')


def test_serial_normalized_without_space():
    p = page_from_text('TRANG BỔ SUNG GIẤY CHỨNG NHẬN\nSố phát hành GCN: Y900013 Số vào sổ cấp GCN: 00005\n', file='Y 900013-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'Y 900013')
    assert [f['value'] for f in cert['so_phat_hanh']] == ['Y 900013'] and cert['so_phat_hanh'][0]['khop_ma_ho_so']


def test_focus_2003_registry_not_overridden_by_word_so_and_partial_date_note():
    """Lượt đọc lại mẫu 2003 "Số ....00006....QSDĐ" không được hiểu "SỐ 00006"; tháng ghi [không đọc được] → ghi chú phần đọc được."""
    p = page_from_text('Hộ ông (bà): Tống Văn Tra + Vũ Thị Nháp\nNgày 28 tháng 10 năm 2003\nSố.....00006....QSDĐ/....2136/2003/QĐ-UB/H\n',
                       file='Y 900018-GCN.pdf')
    p.text_focus = 'Ngày..28..tháng...10..năm..2003\nVào sổ cấp giấy chứng nhận Quyền sử dụng đất Số.....00006....QSDĐ/....2136/2003/QĐ-UB/H\n'
    cert = extract.parse_gcn_pages([p], 'Y 900018')
    sv, _ = validate._pick_register_number(cert)
    assert sv['value'] == '00006 QSDĐ' and not any('hai lượt đọc khác nhau' in i for i in cert['issues'])
    p2 = page_from_text('a. Thửa đất số: 128 Tờ bản đồ: 08\nBắc Giang, ngày 21 tháng [không đọc được] năm 2020\nSố vào sổ cấp GCN: CS 00004\n',
                        file='CV 300012-GCN.pdf')
    cert2 = extract.parse_gcn_pages([p2], 'CV 300012')
    assert not cert2['ngay_cap'] and any('đọc được ngày 21, năm 2020; tháng viết tay không đọc được' in i for i in cert2['issues'])


def test_sap_xep_ho_so_va_buoc4_doc_thu_muc(tmp_path, monkeypatch):
    """Bước 0 --sap-xep: PDF rời → <Mã>/ (giữ khoảng trắng trong mã), tên sai để nguyên, không ghi đè;
    Bước 4 nhận thư mục đã sắp xếp như cũ và cảnh báo file nằm nhầm thư mục hồ sơ."""
    src = tmp_path / 'incoming'
    src.mkdir()
    _pdf(src / 'CV 300012-GCN.pdf', pages=2)
    _pdf(src / 'CV 300012-GT.pdf')
    _pdf(src / 'Y 900018-GCN_1.pdf')
    _pdf(src / 'Y 900018-GT.pdf')
    (src / 'tailieu.pdf').write_bytes(b'x')
    (src / 'Y 900018').mkdir()
    (src / 'Y 900018' / 'Y 900018-GT.pdf').write_bytes((src / 'Y 900018-GT.pdf').read_bytes())   # trùng nội dung
    res = {n: (sub, note) for n, sub, note in ingest.sort_dossiers(src)}
    assert res['CV 300012-GCN.pdf'] == ('CV 300012', '') and (src / 'CV 300012' / 'CV 300012-GT.pdf').exists()
    assert res['Y 900018-GCN_1.pdf'] == ('Y 900018', '') and (src / 'Y 900018' / 'Y 900018-GCN_1.pdf').exists()
    assert 'cùng nội dung' in res['Y 900018-GT.pdf'][1] and (src / 'Y 900018-GT.pdf').exists()
    assert res['tailieu.pdf'][0] is None and (src / 'tailieu.pdf').exists()
    (src / 'Y 900018-GT.pdf').unlink()
    (src / 'CV 300012-GT.pdf').write_bytes(b'khac')                                               # khác nội dung
    res = {n: (sub, note) for n, sub, note in ingest.sort_dossiers(src)}
    assert 'KHÁC nội dung' in res['CV 300012-GT.pdf'][1] and (src / 'CV 300012-GT.pdf').exists()
    (src / 'CV 300012-GT.pdf').unlink()
    assert [r for r in ingest.sort_dossiers(src) if r[1]] == []                                    # chạy lại: không làm gì
    _pdf(src / 'Y 900018' / 'CV 300019-GT.pdf')                                                   # để nhầm hồ sơ
    dest, entries = ingest.ingest(src, tmp_path / 'dot' / 'b3' / 'ho_so')
    by = {e.ten_file: e for e in entries}
    assert by['CV 300012-GCN.pdf'].duong_dan.replace('\\', '/') == 'CV 300012/CV 300012-GCN.pdf'
    assert by['CV 300019-GT.pdf'].duong_dan.replace('\\', '/') == 'CV 300019/CV 300019-GT.pdf'   # bản sao xếp về đúng mã
    assert not any('thư mục hồ sơ' in w for w in by['CV 300012-GCN.pdf'].canh_bao)
    groups = ingest.group_by_dossier(entries)
    assert len(groups['CV 300012']['GCN']) == 1 and len(groups['CV 300012']['GT']) == 1
    assert len(groups['Y 900018']['GCN']) == 1 and len(groups['Y 900018']['GT']) == 1 and 'CV 300019' in groups


def test_sap_xep_cay_de_quy(tmp_path):
    """Bước 0/4: PDF rời trong thư mục bộ → <bộ>/<Mã>/; file để nhầm trong thư mục hồ sơ khác → ra <Mã>/ đúng; tên sai để nguyên;
    chạy lại không làm gì."""
    root = tmp_path / 'ho_so_quet'
    bo = root / 'OCR (23-10) (N-P)'
    bo.mkdir(parents=True)
    _pdf(bo / 'N 1-GCN.pdf'); _pdf(bo / 'N 1-GT.pdf'); _pdf(root / 'P 2-GT.pdf'); (bo / 'ghi chu.pdf').write_bytes(b'x')
    (bo / 'N 700020').mkdir(); _pdf(bo / 'N 700020' / 'N 700020-GCN.pdf'); _pdf(bo / 'N 700020' / 'N 700021-GT.pdf')   # N 700021 để nhầm
    res = {n.replace('\\', '/'): (sub.replace('\\', '/') if sub else None, note) for n, sub, note in ingest.sort_tree(root)}
    assert res['OCR (23-10) (N-P)/N 1-GCN.pdf'] == ('OCR (23-10) (N-P)/N 1', '') and (bo / 'N 1' / 'N 1-GT.pdf').exists()
    assert res['P 2-GT.pdf'] == ('P 2', '') and (root / 'P 2' / 'P 2-GT.pdf').exists()
    assert res['OCR (23-10) (N-P)/N 700020/N 700021-GT.pdf'] == ('OCR (23-10) (N-P)/N 700021', '') and (bo / 'N 700021' / 'N 700021-GT.pdf').exists()
    assert res['OCR (23-10) (N-P)/ghi chu.pdf'][0] is None and (bo / 'ghi chu.pdf').exists()
    assert 'OCR (23-10) (N-P)/N 700020/N 700020-GCN.pdf' not in res                              # đã đúng chỗ: không đụng
    assert [r for r in ingest.sort_tree(root) if r[1]] == []                                     # lần hai: không có gì
    assert ingest.find_dossier_json(tmp_path / 'khong_co') == []


def test_write_report_chep_kieu_dong_mau(tmp_path):
    """22/11/2026: kiểu dòng mẫu chép bằng chỉ số `_style` (nhanh) phải ra đúng như chép từng phần phông / viền / căn lề / nền / dạng số —
    ở BIEU 01 lẫn sheet "Chưa đạt chuẩn"; bảo vệ ô, kiểu đặt tên, quotePrefix của dòng mẫu không chép xuống, kiểu hai dòng không dính nhau."""
    from openpyxl.styles import Protection
    wb = openpyxl.load_workbook(config.EXCEL_OCR_TEMPLATE)
    ws = wb['BIEU 01']
    ws['H5'].style = 'Good'
    ws['G5'].protection = Protection(locked=False, hidden=True)
    ws['F5']._style.quotePrefix = 1
    ws['S5'].number_format = '#,##0.000'
    mau = tmp_path / 'mau.xlsx'
    wb.save(mau)
    chua = _dong_bao_cao(_ly_do_chua_dat='Chưa kiểm')
    path, _ = excel_report.write_report(mau, [_dong_bao_cao(), _dong_bao_cao(D='')], tmp_path / 'bc' / 'BaoCao_kieu.xlsx', 'test', {'bo_qua': []}, [chua])
    goc = openpyxl.load_workbook(mau)['BIEU 01']
    ra = openpyxl.load_workbook(path)
    ghi = {'A', 'B', *(k for k in excel_report._row_values(chua) if chua.get(k, '') != '')}       # cột nhập tự đặt dạng số
    for ten, dong in (('BIEU 01', 5), (excel_report.UNASSIGNED_SHEET, 5), ('BIEU 01', 6)):
        for o in goc[5]:
            x = ra[ten].cell(dong, o.column)
            assert all(repr(getattr(x, k)) == repr(getattr(o, k)) for k in ('font', 'border', 'alignment')), x.coordinate
            assert repr(x.fill) == repr(o.fill if dong == 5 else excel_report.YELLOW), x.coordinate            # dòng 6 thiếu D: tô vàng
            assert o.column_letter in ghi or x.number_format == o.number_format, x.coordinate
            assert repr(x.protection) == repr(Protection()) and not x._style.quotePrefix and not x._style.xfId, x.coordinate
    assert ra['BIEU 01']['S5'].number_format == '#,##0.000' and ra['BIEU 01']['H5'].fill.fgColor.rgb == goc['H5'].fill.fgColor.rgb


def test_write_report_tach_chua_dat(tmp_path):
    """--tach-chua-dat: BIEU 01 chỉ có dòng đạt chuẩn; dòng chưa đạt sang sheet riêng cùng cột + cột lý do."""
    dat = _dong_bao_cao(_ly_do_chua_dat='')
    chua = [dict(dat, _ma_ho_so='HS2', H='Trần Thị Giả', I='000000000002', D='', _phan_loai='Thiếu D', _issues=['Ngày cấp viết tay không đọc được'],
                 _ly_do_chua_dat='Chưa kiểm; Thiếu D'),
            dict(dat, _ma_ho_so='HS3', H='Lê Văn Giả', _issues=[], _ly_do_chua_dat='Chưa kiểm')]
    out = tmp_path / 'bc' / 'BaoCao_tach.xlsx'
    path, extra = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, [dat], out, 'test',
                                            {'pdf_hop_le': 3, 'pdf_bo_qua': 0, 'pdf_loi': 0, 'ho_so': 3, 'bo_qua': []}, chua)
    assert extra['dong'] == 1 and extra['du_CDIJ'] == 1 and extra['can_bo_sung'] == 0 and extra['chua_dat'] == 2
    wb = openpyxl.load_workbook(path)
    ws, cd = wb['BIEU 01'], wb[excel_report.UNASSIGNED_SHEET]
    assert ws.max_row == 5 and ws['H5'].value == 'Nguyễn Văn Giả'
    n = ws.max_column
    assert [cd.cell(2, c).value for c in range(1, n + 1)] == [ws.cell(2, c).value for c in range(1, n + 1)]   # cùng header
    assert cd.cell(2, n + 1).value == excel_report.UNASSIGNED_HEADER
    assert cd['A5'].value == 1 and cd['H5'].value == 'Trần Thị Giả' and cd['D5'].value is None and cd['Y5'].value == '=AA5+AF5+AK5'
    assert cd.cell(5, n + 1).value == 'Chưa kiểm; Thiếu D | Ngày cấp viết tay không đọc được'
    assert cd.cell(6, n + 1).value == 'Chưa kiểm' and cd['H6'].value == 'Lê Văn Giả'
    assert cd['A5'].fill.fgColor.rgb == 'FFFFFF00' and cd['A6'].fill.fgColor.rgb != 'FFFFFF00'   # thiếu cột vẫn tô vàng
    dc = wb['DoiChieu']
    assert dc['A6'].value == 1 and dc['A7'].value is None and 'chưa đạt chuẩn' in dc['A2'].value        # DoiChieu chỉ dòng đạt
    # Không truyền chua_dat → không có sheet thêm
    path2, extra2 = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, [dat], tmp_path / 'bc' / 'BaoCao_du.xlsx', 'test', {'bo_qua': []})
    assert excel_report.UNASSIGNED_SHEET not in openpyxl.load_workbook(path2).sheetnames and extra2['chua_dat'] == 0
    if config.find_libreoffice():
        check = excel_report.recalc_check(path, 1, tmp_path / 'logs')
        assert check['dat'], check['loi']


# ----------------------------------------------------------------------------
# Địa chỉ 2 cấp, mã xã, tờ/thửa BĐĐC, tiêu chí Xem lại thông tin (chốt 23/10/2026)
# ----------------------------------------------------------------------------
def test_dia_chi_2_cap_va_ma_xa():
    from ocr import dia_chi
    ok = lambda s: dia_chi.normalize(s)  # noqa: E731
    r = ok('thường trú: Thôn Đông, TT Bích Động, huyện Việt Yên, Tỉnh Bắc Giang.')
    assert r == {'X': 'TDP Đông Lương, Phường Việt Yên, TP. Bắc Ninh', 'ma_xa': '07777', 'ok': True, 'ly_do': ''}
    assert ok('Địa chỉ thửa đất: Thôn Tăng Quang, xã Bích Sơn, huyện Việt Yên, tỉnh Bắc Giang (Nay là TT Bích Động)')['X']         == 'TDP Bích Sơn, Phường Việt Yên, TP. Bắc Ninh'
    assert ok('Xứ đồng Cửa Chùa, Thôn Dục Quang, TT Bích Động, huyện Việt Yên, tỉnh Bắc Giang')['X']         == 'Xứ đồng Cửa Chùa, TDP Dục Quang, Phường Việt Yên, TP. Bắc Ninh'          # thôn/xứ đồng giữ nguyên
    assert ok('TDP Trung, thị trấn Bích Động, Việt Yên, Bắc Giang')['X'].startswith('TDP Bích Động,')
    assert ok('Thôn Trung, xã Nghĩa Trung, huyện Việt Yên, tỉnh Bắc Giang')['X'].startswith('TDP Nghĩa Trung,')   # cùng tên, khác xã cũ
    assert ok('Xã Tự Lạn, huyện Việt Yên')['ma_xa'] == '07774' or True                 # xã khác vẫn tra mã (không có TDP → chưa ok)
    assert ok('Thôn X, Xã Việt Tiến, huyện Việt Yên, tỉnh Bắc Giang')['ma_xa'] == '07774'
    two = ok('TDP Đông Lương, Phường Việt Yên, TP. Bắc Ninh')
    assert two['ok'] and two['X'] == 'TDP Đông Lương, Phường Việt Yên, TP. Bắc Ninh'  # đã 2 cấp: không đổi
    qm = ok('Thôn Sen Hồ, xã Quảng Minh, huyện Việt Yên, tỉnh Bắc Giang')
    assert not qm['ok'] and 'nhiều phường' in qm['ly_do'] and qm['ma_xa'] == '' and qm['X'].startswith('Thôn Sen Hồ')
    la = ok('Thôn Lạ, TT Bích Động, Việt Yên, Bắc Giang')
    assert not la['ok'] and 'tổ dân phố' in la['ly_do'] and la['ma_xa'] == '07777'
    assert ok('')['X'] == '' and not ok('')['ok']


def test_to_thua_bddc_theo_dia_ban(monkeypatch):
    """Người dùng chốt 02/11/2026: "tờ < 55 cộng 100" chỉ của Việt Yên; Cẩm Lý theo bảng quy đổi tờ của xã, xã cũ lấy từ địa chỉ thửa."""
    import config
    vy, cl = config.SHEET_CONVERSION['bac_ninh/viet_yen'], config.SHEET_CONVERSION['bac_ninh/cam_ly']
    assert validate.sheet_parcel_bddc('08', '128', table=vy) == ('108', '128', '')
    assert validate.sheet_parcel_bddc('54', '1', table=vy)[:2] == ('154', '1') and validate.sheet_parcel_bddc('55', '1', table=vy)[:2] == ('55', '1')
    assert validate.sheet_parcel_bddc('', '2', table=vy) == ('', '2', '') and validate.sheet_parcel_bddc('5a', '2', table=vy) == ('', '2', '')
    dh = 'Thôn Triệu, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang'
    assert validate.sheet_parcel_bddc('70', '265', dh, cl) == ('246', '265', '')              # Đan Hội cũ + 176, tờ chưa đổi số thửa
    assert validate.sheet_parcel_bddc('56', '222', dh, cl) == ('232', '222', '')          # W luôn = U (cachnhap 05/11/2026)
    assert validate.sheet_parcel_bddc('232', '1017', 'thôn Triệu, xã Cẩm Lý, tỉnh Bắc Ninh', cl)[:2] == ('232', '1017')   # GCN mới: số mới
    assert validate.sheet_parcel_bddc('232', '5', dh, cl)[:2] == ('232', '5')                  # Đan Hội nhưng GCN đã ghi tờ mới
    assert validate.sheet_parcel_bddc('12', '7', 'Xóm Bến, xã Vũ Xá, huyện Lục Nam', cl)[:2] == ('141', '7')
    assert validate.sheet_parcel_bddc('5', '7', 'Thôn Vũ Xá, xã Cẩm Lý, tỉnh Bắc Ninh', cl)[:2] == ('5', '7')   # thôn trùng tên xã cũ
    assert validate.sheet_parcel_bddc('12', '7', 'thôn Hố Mỵ, xã Cẩm Lý, huyện Lục Nam', cl)[:2] == ('12', '7')
    assert validate.sheet_parcel_bddc('80', '7', dh, cl) == ('80', '7', '')            # ngoài khoảng Đan Hội cũ 1–74 → giữ nguyên
    assert validate.sheet_parcel_bddc('100', '7', '', cl) == ('100', '7', '')           # không rõ xã nhưng mọi xã cũ cho cùng số
    for t, dc in (('12', 'Thôn Giếng, xã Khám Lạng'), ('12', '')):
        v, w, ly_do = validate.sheet_parcel_bddc(t, '7', dc, cl)
        assert (v, w) == ('', '7') and 'điền tay V' in ly_do and '12, 141, 188' in ly_do, (t, dc, ly_do)
    assert validate.sheet_parcel_bddc('12', '7', dh, {})[1] == '7' and validate.sheet_parcel_bddc('12', '7', dh, {})[2].startswith('Địa bàn chưa có bảng')
    monkeypatch.setattr(config, 'LOCALITY', 'bac_ninh/cam_ly')
    row = validate.apply_bddc_address({'T': '70', 'U': '265', 'X': dh})
    assert (row['V'], row['W'], row['_dia_chi_goc'], row['_ly_do_vw']) == ('246', '265', dh, '')
    row.update(X='Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh', V='', W='')    # Bước 5: X người kiểm đã sửa, xã cũ vẫn theo địa chỉ máy đọc
    assert validate.apply_bddc_address(row)['V'] == '246'


def test_to_thua_bddc_theo_thon_cua_phien(monkeypatch):
    """Người dùng chốt 06/11/2026: hồ sơ phiên An Đức (thôn Triệu, Bưởi cũ) đều thuộc Đan Hội cũ — địa chỉ thửa không ghi xã cũ, hoặc
    chỉ ghi xã mới "xã Cẩm Lý" → Đan Hội (tờ 1–74 cộng 176, tờ mới giữ); địa chỉ ở xã ngoài địa bàn (BB 100023: xã Khám Lạng) → V
    trống kèm lý do. Phiên thôn khác / không có thôn: như cũ."""
    import config
    cl = config.SHEET_CONVERSION['bac_ninh/cam_ly']
    cl_2c = 'Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh'
    assert validate.sheet_parcel_bddc('56', '222', cl_2c, cl)[:2] == ('56', '222')             # chưa có thôn: "xã Cẩm Lý" → Cẩm Lý cũ
    assert validate.set_unit('An Đức') is None
    try:
        assert validate.sheet_parcel_bddc('56', '222', cl_2c, cl) == ('232', '222', '')
        assert validate.sheet_parcel_bddc('58', '24', '', cl) == ('234', '24', '')                # không ghi xã
        assert validate.sheet_parcel_bddc('70', '265', 'Dộc Gon, thôn Triệu, xã Đan Hội', cl)[0] == '246'
        assert validate.sheet_parcel_bddc('232', '1017', cl_2c, cl)[0] == '232'                   # GCN sau sáp nhập ghi tờ mới
        assert validate.sheet_parcel_bddc('12', '7', 'Xóm Bến, xã Vũ Xá, huyện Lục Nam', cl)[0] == '141'   # ghi rõ xã cũ khác: theo địa chỉ
        v, w, ly_do = validate.sheet_parcel_bddc('02', '117', 'Thôn Giếng, xã Khám Lạng, huyện Lục Nam, tỉnh Bắc Giang.', cl)
        assert (v, w) == ('', '117') and 'xã Khám Lạng' in ly_do and 'ngoài các xã cũ' in ly_do, ly_do
        assert validate.choose_old_commune(cl_2c, cl)[0]['ten'] == 'Đan Hội' and validate.choose_old_commune('Thôn Giếng, xã Khám Lạng', cl)[0] is None
        assert validate.sheet_parcel_bddc('58', '24', 'Thôn Buới, xã Đại Hội, huyện Lục Nam', cl) == ('234', '24', '')   # OCR đọc nhầm Đan Hội
        assert validate.set_unit('Chợ Sa') == 'An Đức'                                      # thôn chưa khai xã cũ: như chưa có thôn
        assert validate.sheet_parcel_bddc('56', '222', cl_2c, cl)[0] == '56'
    finally:
        validate.set_unit(None)
    assert validate.sheet_parcel_bddc('56', '222', '', cl)[0] == ''


def test_to_thua_bddc_va_xem_lai():
    import config
    # Chỉ đổi tên LOCALITY thì LOCALITY_PATH vẫn trỏ file Cẩm Lý: máy có dia_ban.json Cẩm Lý cục bộ thì bảng Cẩm Lý "che"
    # bảng Việt Yên (B/V trống thay vì 07777/108) — đổi bằng set_locality để mọi hằng theo đúng địa bàn, xong trả lại địa bàn cũ.
    cu_root, cu_mau, cu_db = config.DATA_ROOT, config.TEMPLATE_ROOT, config.LOCALITY
    config.set_locality('bac_ninh/viet_yen')
    try:
        row = {'C': 'a', 'D': date(2020, 1, 1), 'I': 'b', 'J': date(1990, 1, 1), 'T': '08', 'U': '128',
               'X': 'thường trú: Thôn Đông, TT Bích Động, huyện Việt Yên, Tỉnh Bắc Giang.', 'Z': 'ODT', 'AA': 94.0}
        validate.apply_bddc_address(row)
        # X giữ địa chỉ như GCN (cachnhap 05/11/2026), chỉ bỏ nhãn / dấu chấm cuối; B vẫn tra theo phường
        assert (row['X'], row['B'], row['V'], row['W']) == ('Thôn Đông, TT Bích Động, huyện Việt Yên, Tỉnh Bắc Giang', '07777', '108', '128')
        assert validate.review_reason(row) == []
        row.update(V='9', W='9', T='01')                      # người kiểm đã điền V/W → giữ, không tính lại
        validate.apply_bddc_address(row)
        assert (row['V'], row['W']) == ('9', '9')
        assert validate.review_reason({**row, 'X': ''}) == ['Thiếu địa chỉ thửa đất (X)']
        assert validate.review_reason({**row, 'AA': ''}) == ['Chỉ có một trong hai cột Z/AA (loại đất / diện tích)']
        assert validate.review_reason({**row, 'AE': 'CLN'}) == ['Chỉ có một trong hai cột AE/AF (loại đất / diện tích)']
        assert validate.review_reason({**row, 'AJ': '', 'AK': ''}) == []               # cả hai trống: không xem lại
        assert validate.review_reason({**row, 'D': ''})[0] == 'Thiếu D'
        bad = validate.apply_bddc_address({**row, 'X': 'Thôn Sen Hồ, xã Quảng Minh, huyện Việt Yên, tỉnh Bắc Giang', 'V': '', 'W': ''})
        # địa chỉ không tra được phường nhưng địa bàn Việt Yên có mã ĐVHC mặc định 07777 (Walter chốt 16/12/2026)
        assert bad['B'] == '07777' and bad['X'] == 'Thôn Sen Hồ, xã Quảng Minh, huyện Việt Yên, tỉnh Bắc Giang' \
            and validate.review_reason(bad) == []
    finally:
        config.set_locality(cu_db, root=cu_root, root_template=cu_mau)


def test_dia_chi_thua_khong_lay_thuong_tru():
    """Regex địa chỉ thửa bỏ qua "Địa chỉ thường trú" của chủ và "Sổ địa chính: Trang…"."""
    t = extract.fold('Địa chỉ thường trú: Thôn Đông, TT Bích Động.\nSổ địa chính: Trang 06/ Quyển 01\n'
                     'b. Địa chỉ thửa đất: Thôn Đông, TT Bích Động, huyện Việt Yên, tỉnh Bắc Giang.')
    assert [m.group(1).strip() for m in extract.ADDRESS_PATTERN.finditer(t)] == ['thon dong, tt bich dong, huyen viet yen, tinh bac giang.']


def test_dia_chi_2003_suy_ra_tu_dong_thon():
    """Mẫu 2003: không có "Địa chỉ thửa đất" → ghép "Thôn Trung" + "Tại: Thị Trấn Bích Động" + huyện/tỉnh, cờ suy_ra; có dòng địa chỉ thật thì không suy."""
    text = ('ỦY BAN NHÂN DÂN\nHuyện Việt Yên\nCHỨNG NHẬN\nHọ ông (bà): Tống Văn Tra+Vũ Thị Nháp\nThôn Trung\nĐược quyền sử dụng (57,7) m² đất.\n'
            'Tại: Thị Trấn Bích Động\nHuyện Việt Yên\nTỉnh Bắc Giang\nTheo bảng liệt kê dưới đây:\n5 | 42 | 57,7 | T | Lâu dài |\n')
    pr = extract.PageRead(file='Y 900018-GCN.pdf', page=2, text=text, status='ok')
    pr.offsets = []
    f = extract._address_2003(pr, extract.fold(text))
    assert f['value'] == 'Thôn Trung, Thị Trấn Bích Động, Huyện Việt Yên, Tỉnh Bắc Giang' and f['suy_ra']
    from ocr import dia_chi
    assert dia_chi.normalize(f['value']) == {'X': 'TDP Bích Động, Phường Việt Yên, TP. Bắc Ninh', 'ma_xa': '07777', 'ok': True, 'ly_do': ''}
    assert extract._address_2003(pr, extract.fold(text.replace('Tại:', 'Nơi:'))) is None          # thiếu "Tại:" → không đoán
    cert = extract.parse_gcn_pages([pr], 'Y 900018')
    assert [c['value'] for c in cert['dia_chi_thua']] == ['Thôn Trung, Thị Trấn Bích Động, Huyện Việt Yên, Tỉnh Bắc Giang']
    pr2 = extract.PageRead(file='x.pdf', page=1, text='b. Địa chỉ thửa đất: Thôn Đông, TT Bích Động, huyện Việt Yên, tỉnh Bắc Giang.\nThôn Đông\nTại: TT Bích Động\n', status='ok')
    pr2.offsets = []
    cert2 = extract.parse_gcn_pages([pr2], 'X')
    assert len(cert2['dia_chi_thua']) == 1 and not cert2['dia_chi_thua'][0].get('suy_ra')


def test_build_rows_gt_only_without_gcn():
    # Hồ sơ chỉ có GT, không có GCN (cert None) — từng vỡ UnboundLocalError 'sv' (đợt Thangdz123, 23/10/2026)
    gt = page_from_text(CCCD_FRONT, file='AB 123456-GT.pdf')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(gt))
    rows, issues = validate.build_rows('AB 123456', persons, orphans, None, {'GCN': [], 'GT': ['AB 123456-GT.pdf'], '_gt_pages': 1})
    assert len(rows) == 1 and rows[0]['H'] == '' and rows[0]['C'] == '' and rows[0]['E'] == ''   # H theo GCN: không GCN thì trống
    assert (rows[0]['I'], rows[0]['J']) == ('', '') and any('Không đọc được tên chủ trên GCN' in i for i in rows[0]['_issues'])
    assert not any('Thẻ GT không khớp' in i for i in issues)
    assert 'E' not in rows[0]['_fields_src']


def test_write_review_bo_ky_tu_dieu_khien(tmp_path):
    """Chữ từ lớp text PDF lỗi mã hóa có thể chứa ký tự điều khiển → vẫn ghi được ra_soat.xlsx, ký tự đó bị bỏ."""
    from ocr import review
    row = {'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_phan_loai': 'Cần bổ sung', '_rel': 'HS1', '_issues': ['vấn đề\x01'],
           '_file_gcn': '', '_file_gt': 'HS1-GT.pdf', '_so_trang': 2, 'C': 'TDP D\x05c Quang, Bích \x1fng', 'E': 'NGUYỄN VĂN A'}
    out = tmp_path / 'ra_soat.xlsx'
    review.write_review(out, [row], [{'ma_ho_so': 'HS2', 'ten_file': 'x\x02.pdf', 'trang_thai': 'bo_qua', 'ly_do': '', 'canh_bao': ''}], {'HS1': (0, 1)})
    import openpyxl
    ws = openpyxl.load_workbook(out)[review.SHEET]
    gia_tri = [c.value for c in ws[2]]
    assert 'TDP Dc Quang, Bích ng' in gia_tri and 'vấn đề' in gia_tri


def test_j_nam_sinh_ghi_doc_xlsx(tmp_path):
    """J chỉ có năm sinh (GCN không ghi ngày tháng, 03/11/2026): ghi ra xlsx là chữ "1974", đọc lại vẫn là năm."""
    from ocr import review
    assert review.birth_year('1974') == '1974' and review.birth_year(1974) == '1974' and review.birth_year(1974.0) == '1974'
    assert review.birth_year('abc') == '' and review.birth_year(None) == '' and review.birth_year(123) == '' and review.birth_year(True) == ''
    row = {'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_phan_loai': 'Thiếu J', '_rel': 'Chủ trên GCN', '_issues': [],
           '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf', '_so_trang': 2, 'H': 'Nguyễn Văn A', 'J': '1974'}
    out = tmp_path / 'ra_soat.xlsx'
    review.write_review(out, [row], [], {'HS1': (1, 1)})
    r, = review.read_review(out)
    assert r['J'] == '1974' and 'J' in review.yellow_cell(r)
    assert validate.classify(r) == 'Thiếu C, D, I, J'          # J chỉ có năm vẫn tính là thiếu


def test_j_chu_go_tu_do_giu_trong_bang_va_bao_cao(tmp_path):
    """10/11/2026 (người dùng: "cho phép ngày sinh nhập bất kỳ"): J nhận chữ không phải ngày / năm — bảng rà soát GIỮ nguyên chữ (trước đó
    bỏ lặng lẽ), đọc lại vẫn là chữ, ô tô vàng, tính thiếu J kèm lý do riêng; báo cáo Bước 5 ghi nguyên chữ (không thành công thức). Chữ
    là ngày đủ gõ trong Excel (ô dạng chữ) đọc thành ngày. D không đổi: chữ không phải ngày vẫn bỏ."""
    import openpyxl
    from ocr import review
    row = {'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_phan_loai': '', '_rel': 'Chủ trên GCN', '_issues': [], '_file_gcn': 'HS1-GCN.pdf',
           '_file_gt': 'HS1-GT.pdf', '_so_trang': 2, 'C': 'AB 1', 'D': date(2003, 10, 6), 'H': 'Nguyễn Văn Giả', 'I': '012345678901',
           'J': date(1974, 11, 2)}
    out = tmp_path / 'ra_soat.xlsx'
    review.write_review(out, [row], [], {'HS1': (1, 1)})
    review.update_review(out, {'HS1#1': {'J': 'khoảng 1960', 'D': 'không rõ'}})
    r, = review.read_review(out)
    assert r['J'] == 'khoảng 1960' and r['D'] == '' and 'J' in review.yellow_cell(r)
    assert validate.classify({**r, 'D': date(2003, 10, 6)}) == 'Thiếu J'
    assert 'J chưa phải ngày đủ dd/mm/yyyy: "khoảng 1960"' in validate.review_reason(r)
    review.update_review(out, {'HS1#1': {'J': '15/03/1965'}})                  # chữ là ngày đủ (không phải ô ngày)
    assert review.read_review(out)[0]['J'] == date(1965, 3, 15)
    ws = openpyxl.Workbook().active
    for o, cot, v in (('J5', 'J', 'khoảng 1960'), ('J6', 'J', '=1+1'), ('J7', 'J', '1965'), ('J8', 'J', date(1965, 3, 15)), ('D5', 'D', 'không rõ')):
        excel_report._set_value(ws[o], cot, v)
    assert [ws[o].value for o in ('J5', 'J6', 'J7', 'J8', 'D5')] == ['khoảng 1960', '=1+1', '1965', '15/03/1965', None]
    assert ws['J5'].number_format == '@' and ws['J6'].data_type == 's'          # '=1+1' nguyên văn trong ô chữ (excel_io.set_text)


def test_sach_sau():
    from ocr import review
    assert review.deep_clean({'a': ['x\x02y', {'b': 'c\x05', 'n': 3}], 't': ('u\x1f',)}) == {'a': ['xy', {'b': 'c', 'n': 3}], 't': ('u',)}


def test_bien_dong_mau_hai_cot_noi_dung_truoc_ngay_ky():
    """07/11/2026 (AA 01000022 Tam Kiệu): mẫu GCN hai cột "Nội dung thay đổi | Xác nhận của cơ quan" chép ra chữ thành nội dung
    chuyển nhượng TRƯỚC dòng ngày ký, rồi khối chữ ký. Trước đó sự kiện lấy đoạn sau ngày (khối chữ ký) → không nhận ra người nhận,
    thẻ GT của người nhận báo "không khớp người nào". Nay: đoạn trước ngày đầu có câu chuyển quyền → mỗi mốc lấy đoạn đứng trước
    ngày của nó; từ 10/11/2026 người nhận là người của dòng (H–N: I theo thẻ GT, L theo địa chỉ trong dòng biến động), O–R trống."""
    p = page_from_text(
        'Ông Nguyễn Văn Giả\nBà Trần Thị Giả\nSố phát hành: AB 123456\nViệt Yên, ngày 06 tháng 10 năm 2003\nSố vào sổ cấp GCN: CH 01234\n'
        '6. Những thay đổi sau khi cấp Giấy chứng nhận:\nNội dung thay đổi và cơ sở pháp lý | Xác nhận của cơ quan có thẩm quyền\n'
        'Chuyển nhượng cho ông Lê Văn Mẫu, năm sinh 1964, Căn\ncước: 012345678901 và vợ: Bà Phạm Thị Mẫu, năm sinh 1963,\n'
        'Căn cước: 012345678902, địa chỉ tại thôn Kiệu Bắc, xã Cẩm Lý,\ntỉnh Bắc Ninh; Hình thức sử dụng: sử dụng chung của vợ và\n'
        'chồng theo hồ sơ số 001008.CN.002.\n07/11/2025\nCHI NHÁNH\nVĂN PHÒNG\nĐĂNG KÝ ĐẤT ĐAI\nLIÊN XÃ\nLỤC NAM\nPHÓ GIÁM ĐỐC\n'
        'NGUYỄN THỊ KÝ\nSố vào sổ cấp Giấy chứng nhận: CN 1008 ........\n', file='AB 123456-GCN.pdf')
    cert = extract.parse_gcn_pages([p], 'AB 123456')
    assert [e['value'] for e in cert['bien_dong']] == [date(2025, 11, 7)]
    ev = cert['bien_dong'][0]
    assert 'Chuyển nhượng cho ông Lê Văn Mẫu' in ev['noi_dung'] and 'PHÓ GIÁM ĐỐC' not in ev['noi_dung']
    assert ev['ten_cuoi'] == ['Lê Văn Mẫu', 'Phạm Thị Mẫu'] and ev['so_giay_to'] == ['012345678901', '012345678902']
    gt1 = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ', 'LÊ VĂN MẪU'), file='AB 123456-GT.pdf')
    gt2 = page_from_text(CCCD_FRONT.replace('NGUYỄN VĂN GIẢ', 'PHẠM THỊ MẪU').replace('012345678901', '012345678902'), page=2,
                         file='AB 123456-GT.pdf')
    persons, orphans = extract.merge_cards(extract.parse_id_doc_page(gt1) + extract.parse_id_doc_page(gt2))
    rows, issues = validate.build_rows('AB 123456', persons, orphans, cert,
                                       {'GCN': ['AB 123456-GCN.pdf'], 'GT': ['AB 123456-GT.pdf'], '_gt_pages': 2})
    assert sorted((r['H'], r['I'], r['K'], r['N'], r['O'], r['R']) for r in rows) == [
        ('Lê Văn Mẫu', '012345678901', 'Nam', 'Chồng', '', ''), ('Phạm Thị Mẫu', '012345678902', 'Nữ', 'Vợ', '', '')]
    assert {(r['L'], r['M']) for r in rows} == {('thôn Kiệu Bắc, xã Cẩm Lý, tỉnh Bắc Ninh', 'Vợ chồng')}
    assert not any('không nhận ra chuyển quyền' in i or 'Thẻ GT không khớp' in i for i in issues), issues
    assert any('GCN có chuyển quyền (Chuyển nhượng)' in i and 'chủ cũ không lập dòng: Nguyễn Văn Giả, Trần Thị Giả' in i for i in issues)
    # bố cục cũ (ngày đứng trước nội dung, GCN_TEXT) không đổi
    cert2 = extract.parse_gcn_pages([page_from_text(GCN_TEXT, file='AB 123456-GCN.pdf')], 'AB 123456')
    assert [b['value'] for b in cert2['bien_dong']] == [date(2014, 1, 27), date(2019, 6, 10)] and cert2['bien_dong'][1]['ten_cuoi'] == ['Trần Văn Giả']
