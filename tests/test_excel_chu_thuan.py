"""Chặn tiêm công thức (BM-9, docs/bao-mat-luu-tru.md mục "Chữ trong ô Excel / Sheet"): chữ tự do bắt đầu bằng = + - @ (OCR, người
nhập, file nguồn) vào file Excel là Ô CHỮ nguyên văn — không thành công thức khi mở, đọc lại đúng từng ký tự; công thức cố ý của chương
trình / của mẫu vẫn là công thức. Hàm dùng chung scripts/excel_io.py (as_text, set_text, text_row, text_sheet) và từng nơi ghi: báo cáo
Bước 5, bảng rà soát, sổ bàn giao, danh sách phân loại Bước 1, sổ theo dõi Bước 2. So với bản Rust: test_bao_cao_5_rust.py,
test_so_sach_rust.py, tests/so_buoc. Dữ liệu giả."""

import io
import sys
from datetime import date
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

import ban_giao  # noqa: E402
import config  # noqa: E402
import excel_io  # noqa: E402
from core import tracker_io  # noqa: E402
from ocr import excel_report, review  # noqa: E402
from test_stage1 import HDR1, HDR2, make_processed, run_stage1  # noqa: E402

T = tracker_io.T
DOC = ['=1+1', '+84 912 345 678', '-1', '@SUM(A1)', '=cmd|\' /C calc\'!A0', '=HYPERLINK("http://vi-du.invalid","bấm")']


def _o(path, sheet=None):
    """{tọa độ: (giá trị, kiểu ô)} của các ô có giá trị."""
    wb = openpyxl.load_workbook(path)
    ws = wb[sheet] if sheet else wb.active
    return {o.coordinate: (o.value, o.data_type) for hang in ws.iter_rows() for o in hang if o.value is not None}


def _cong_thuc(path, sheet=None):
    return sorted(k for k, (_, kieu) in _o(path, sheet).items() if kieu == 'f')


# ---------------------------------------------------------------- hàm dùng chung
def test_ham_ghi_chu_nguyen_van(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    for i, s in enumerate(DOC, 1):
        assert excel_io.set_text(ws.cell(i, 1), s) is ws.cell(i, 1)
        ws.cell(i, 2).value = s                                        # gán thường: '=…' thành công thức
        excel_io.as_text(ws.cell(i, 2))                              # … sửa lại sau khi gán
    ws.append(excel_io.text_row(ws, [*DOC, 5, None, 2.5, date(2026, 11, 28)]))
    ws['A20'] = '=SUM(1,2)'                                            # công thức cố ý: không qua hàm nào
    excel_io.set_text(ws['B20'], 7)
    excel_io.set_text(ws['C20'], None)
    excel_io.set_text(ws['D20'], '#N/A')                                # mã lỗi: như gán thường
    excel_io.set_text(ws['E20'], '=')                                   # một dấu '=' vốn đã là chữ
    f = tmp_path / 'a.xlsx'
    wb.save(f)
    for chi_gia_tri in (False, True):                                  # đọc như sửa file và đọc như Bước sau đọc (data_only)
        w = openpyxl.load_workbook(f, data_only=chi_gia_tri).active
        for i, s in enumerate(DOC, 1):
            for c in (1, 2):
                assert (w.cell(i, c).value, w.cell(i, c).data_type) == (s, 's'), (i, c)
            assert (w.cell(len(DOC) + 1, i).value, w.cell(len(DOC) + 1, i).data_type) == (s, 's')
        assert [w.cell(len(DOC) + 1, len(DOC) + j).value for j in (1, 2, 3)] == [5, None, 2.5]
        assert (w['B20'].value, w['C20'].value, w['D20'].data_type, w['E20'].value) == (7, None, 'e', '=')
    w = openpyxl.load_workbook(f).active
    assert (w['A20'].value, w['A20'].data_type) == ('=SUM(1,2)', 'f')
    assert _cong_thuc(f) == ['A20']


def test_sheet_chu_khong_tao_o_moi():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['a', '=b'])
    ws.cell(5, 4).value = '=c'
    truoc = set(ws._cells)
    excel_io.text_sheet(ws)
    assert set(ws._cells) == truoc and {ws['B1'].data_type, ws['D5'].data_type} == {'s'} and ws['D5'].value == '=c'
    ws['A9'] = '=SUM(1)'                                               # công thức cố ý đặt SAU text_sheet
    assert ws['A9'].data_type == 'f'


@pytest.mark.skipif(not config.find_libreoffice(), reason='cần LibreOffice để tính lại file')
def test_libreoffice_khong_tinh_o_chu(tmp_path):
    """LibreOffice tính lại cả file (bước kiểm của Bước 5 cũng làm vậy): ô công thức được tính, ô chữ '=…' giữ nguyên văn."""
    wb = openpyxl.Workbook()
    ws = wb.active
    for i, s in enumerate(DOC, 1):
        excel_io.set_text(ws.cell(i, 1), s)
    ws['C1'] = '=1+1'
    f = tmp_path / 'vao.xlsx'
    wb.save(f)
    ra = excel_io.convert_with_libreoffice(f, tmp_path / 'ra')
    w = openpyxl.load_workbook(ra, data_only=True).active
    assert [(w.cell(i, 1).value, w.cell(i, 1).data_type) for i in range(1, len(DOC) + 1)] == [(s, 's') for s in DOC]
    assert w['C1'].value == 2
    assert _cong_thuc(ra) == ['C1']


# ---------------------------------------------------------------- bảng rà soát
def _dong_ra_soat(i, **kw):
    r = {'_id': f'HS{i}#1', '_ma_ho_so': f'HS{i}', '_phan_loai': 'Đủ C, D, I, J', '_rel': 'Chủ trên GCN', '_issues': [],
         '_file_gcn': f'HS{i}-GCN.pdf', '_file_gt': f'HS{i}-GT.pdf', '_so_trang': '2 / 1', 'C': f'AB {i:06d}', 'D': date(2003, 10, 6),
         'E': 'CN 1', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': date(1974, 11, 2), 'L': 'Thôn C', 'T': '1', 'U': '2',
         'X': 'Thôn C, xã Giả', 'Z': 'ONT', 'AA': 100.0, 'AB': 'Nhận chuyển nhượng đất'}
    r.update(kw)
    return r


def test_bang_ra_soat_giu_nguyen_van(tmp_path):
    """Tạo, sửa, thêm dòng tay, nối dòng: ô '=…' không thành công thức nên lần ghi sau (_mo_ghi đổi công thức thành giá trị tính sẵn —
    không có thì thành trống) không xóa mất, đọc lại đúng từng ký tự."""
    f = tmp_path / 'ra_soat.xlsx'
    rows = [_dong_ra_soat(1, H=DOC[0], L=DOC[1], X=DOC[2], E=DOC[3], AB=DOC[4], _rel=DOC[5], _issues=['=1', '+2']),
            _dong_ra_soat(2, _ma_ho_so='=HS2', _id='=HS2#1', _file_gcn='=a.pdf', _so_trang='=2')]
    review.write_review(f, rows, [{'ma_ho_so': '=HS9', 'ten_file': '+x.pdf', 'trang_thai': 'bỏ qua', 'ly_do': '=lý do', 'canh_bao': '@cb'}],
                        {'=HS2': (1, 1), 'HS1': (1, 1)})
    wb = openpyxl.load_workbook(f)
    assert all(_cong_thuc(f, ws.title) == [] for ws in wb.worksheets)
    doc = {r['_id']: r for r in review.read_review(f, full=True)}
    a = doc['HS1#1']
    assert [a[k] for k in ('H', 'L', 'X', 'E', 'AB')] == DOC[:5] and a['_rel'] == DOC[5] and a['_issues'] == '=1 | +2'
    assert doc['=HS2#1']['_ma_ho_so'] == '=HS2' and doc['=HS2#1']['_file_gcn'] == '=a.pdf'
    assert _o(f, review.SKIPPED_TAB)['A2'] == ('=HS9', 's') and _o(f, review.SKIPPED_TAB)['D2'] == ('=lý do', 's')
    assert _o(f, review.DOSSIER_TAB)['A2'] == ('=HS2', 's')

    # sửa ô + thêm dòng tay
    assert review.update_review(f, {'HS1#1': {'_ghi_chu': '=> xem lại', 'H': '=HYPERLINK("x")', 'AA': '=1+1', 'J': '=2'}},
                                new_rows=[{'_ma_ho_so': '=HS2', 'H': '@tay', '_file_gcn': '=b.pdf'}]) == (1, 1)
    assert _cong_thuc(f, review.SHEET) == []
    review.update_review(f, {'=HS2#1': {'K': 'Nam'}})                   # lần ghi sau: _mo_ghi không coi ô chữ là công thức
    doc = {r['_id']: r for r in review.read_review(f, full=True)}
    a = doc['HS1#1']
    assert (a['_ghi_chu_kiem'], a['H'], a['J'], a['L'], a['X']) == ('=> xem lại', '=HYPERLINK("x")', '=2', DOC[1], DOC[2])
    assert doc['=HS2#tay1']['H'] == '@tay' and doc['=HS2#tay1']['_file_gcn'] == '=b.pdf' and doc['=HS2#1']['K'] == 'Nam'

    # nối dòng Bước 4 + đặt Loại bỏ kèm ghi chú
    review.update_review(f, {}, new_rows=[])
    wb = openpyxl.load_workbook(f)
    wb[review.SHEET].cell(wb[review.SHEET].max_row + 1, 1).value = review.id_for_error('HS7')
    wb.save(f)
    n, n_loai, _ = review.append_review(f, [_dong_ra_soat(7, H='=nối', _issues=['=vấn đề'])], [{'ma_ho_so': '=HS8', 'ly_do': '-lý do'}],
                                     {'HS7': (1, 1)}, pending_removal=['HS7'], removal_note='=OCR lại')
    assert (n, n_loai) == (1, 1) and _cong_thuc(f, review.SHEET) == [] and _cong_thuc(f, review.SKIPPED_TAB) == []
    doc = {r['_id']: r for r in review.read_review(f, full=True)}
    assert doc['HS7#1']['H'] == '=nối' and doc['HS7#1']['_issues'] == '=vấn đề' and doc[review.id_for_error('HS7')]['_ghi_chu_kiem'] == '=OCR lại'
    assert doc['HS1#1']['H'] == '=HYPERLINK("x")'                      # dòng cũ còn nguyên sau khi nối


def test_bang_ra_soat_cong_thuc_nguoi_kiem_go_van_thanh_gia_tri(tmp_path):
    """Công thức THẬT người kiểm gõ bằng Excel (ô kiểu công thức, có giá trị tính sẵn) vẫn đổi thành giá trị như trước (02/11/2026)."""
    f = tmp_path / 'ra_soat.xlsx'
    review.write_review(f, [_dong_ra_soat(1), _dong_ra_soat(2)], [], {})
    wb = openpyxl.load_workbook(f)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(3, hm['H · Họ và tên']).value = f'=${openpyxl.utils.get_column_letter(hm["H · Họ và tên"])}$2'
    wb.save(f)
    review.update_review(f, {'HS1#1': {'K': 'Nam'}})
    assert review.read_review(f)[1]['H'] == 'Nguyễn Văn Giả' and _cong_thuc(f, review.SHEET) == []


# ---------------------------------------------------------------- báo cáo Bước 5
def _dong_bao_cao(**kw):
    r = _dong_ra_soat(1, B='07519', K='Nam', M='Cá nhân', N='Cá nhân', V='1', W='2', AY='Loại 4', AZ='123456789', _thoi_han='Lâu dài')
    r.update(kw)
    return r


def test_bao_cao_5_o_chu_nguyen_van(tmp_path):
    rows = [_dong_bao_cao(C=DOC[0], H=DOC[5], L=DOC[1], X=DOC[2], E=DOC[3], AB=DOC[4], AA='=1+1', J='=2', B='=07519', _ma_ho_so='=HS1',
                          _file_gcn='=a.pdf', _thoi_han='@hạn', _issues=['=vấn đề']),
            _dong_bao_cao(C='AB 000002', _ma_ho_so='HS2')]
    cd = [_dong_bao_cao(C='AB 000003', H='=chưa đạt', _ly_do_chua_dat='=lý do', _issues=['+x'])]
    stats = {'pdf_hop_le': 2, 'ho_so': 2, 'bo_qua': [{'ma_ho_so': '=HS9', 'ten_file': '=x.pdf', 'loai': 'GCN', 'ly_do': '=bỏ'},
                                                     {'ma_ho_so': '-HS8', 'ten_file': '@y.pdf', 'loai': 'GT', 'ly_do': '+bỏ'}]}
    f, extra = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, rows, tmp_path / 'bc' / 'BaoCao.xlsx', 'phiên giả', stats, cd)
    cot_ct = set(extra['mau']['formulas'])
    o = _o(f, excel_report.SHEET_DATA)
    assert {k: o[f'{k}5'] for k in ('C', 'H', 'L', 'X', 'E', 'AB', 'AA', 'J', 'B')} == {
        'C': (DOC[0], 's'), 'H': (DOC[5], 's'), 'L': (DOC[1], 's'), 'X': (DOC[2], 's'), 'E': (DOC[3], 's'), 'AB': (DOC[4], 's'),
        'AA': ('=1+1', 's'), 'J': ('=2', 's'), 'B': ('=07519', 's')}
    # công thức chỉ còn ở cột công thức của mẫu (và dòng 4 của mẫu)
    for ten in (excel_report.SHEET_DATA, excel_report.UNASSIGNED_SHEET):
        la = [k for k in _cong_thuc(f, ten) if int(''.join(c for c in k if c.isdigit())) >= excel_report.DATA_FIRST_ROW
              and ''.join(c for c in k if c.isalpha()) not in cot_ct]
        assert la == [], ten
    assert o['Y5'][1] == 'f' and o['AX6'][1] == 'f'
    cd_o = _o(f, excel_report.UNASSIGNED_SHEET)
    assert cd_o['H5'] == ('=chưa đạt', 's') and ('=lý do | +x', 's') in cd_o.values()
    dc = _o(f, excel_report.COMPARE_SHEET)
    assert _cong_thuc(f, excel_report.COMPARE_SHEET) == []
    assert (dc['B6'], dc['C6'], dc['I6'], dc['M6'], dc['N6']) == (('=HS1', 's'), (DOC[5], 's'), ('=a.pdf', 's'), ('=vấn đề', 's'), ('@hạn', 's'))
    assert (dc['B8'], dc['I8'], dc['M8'], dc['B9'], dc['J9'], dc['M9']) == (
        ('=HS9', 's'), ('=x.pdf', 's'), ('=bỏ', 's'), ('-HS8', 's'), ('@y.pdf', 's'), ('+bỏ', 's'))
    assert ban_giao.report_records(f).keys() == {'=HS1', 'HS2'}      # đọc lại DoiChieu: mã hồ sơ còn nguyên


@pytest.mark.skipif(not config.find_libreoffice(), reason='cần LibreOffice để tính lại báo cáo')
def test_bao_cao_5_qua_cong_kiem_tinh_lai(tmp_path):
    """LibreOffice tính lại báo cáo có ô chữ '=…' ở các cột chữ: đạt cổng kiểm, công thức của mẫu tính trên chữ nguyên văn (AX nối C)."""
    rows = [_dong_bao_cao(C=DOC[0], H=DOC[5], L=DOC[1], X=DOC[2], E=DOC[3], AB=DOC[4]), _dong_bao_cao(C='AB 000002', _ma_ho_so='HS2')]
    f, _ = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, rows, tmp_path / 'bc' / 'BaoCao.xlsx', 'phiên giả', {'bo_qua': []})
    kq = excel_report.recalc_check(f, 2, tmp_path / 'log')
    assert kq['loi'] == [], kq['loi']
    w = openpyxl.load_workbook(kq['ban_tinh_lai'], data_only=True)[excel_report.SHEET_DATA]
    assert [w[f'{c}5'].value for c in ('C', 'H', 'L', 'X', 'E', 'AB')] == [DOC[0], DOC[5], DOC[1], DOC[2], DOC[3], DOC[4]]
    assert w['AX5'].value == f'{DOC[0]}-GCN.pdf, {DOC[0]}-GT.pdf' and w['Y5'].value == 100


# ---------------------------------------------------------------- sổ bàn giao
def test_so_ban_giao_giu_nguyen_van():
    dong = [{'ma': '=HS1', 'phien': '+p', 'thon': '-Thôn', 'bao_cao': '=b.xlsx', 'ngay': '2026-11-20', 'ghi_chu': '=> đã giao', 'dong': 3,
             'dau': '@d', 'luc': '2026-11-20T10:00:00', 'may': 'MAY'}]
    nd = ban_giao.ledger_bytes(dong)
    assert _cong_thuc(io.BytesIO(nd)) == []
    assert ban_giao.parse_entries(nd) == [{**dong[0], 'dong': '3'}]


# ---------------------------------------------------------------- Bước 1: danh sách phân loại
def _tdp(path, dong):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đông Lương'
    ws.append(HDR1)
    ws.append(HDR2)
    for i, (to, thua, chu, dia_chi) in enumerate(dong, 1):          # file nguồn: ô chữ '=…' (Excel lưu ô dạng Text như vậy)
        ws.append(excel_io.text_row(ws, [f'{to}_{thua}', i, 'Phường Việt Yên', 'Phường Bích Động', to, thua, to, str(thua), chu, dia_chi,
                                         100.5, 'ODT', 'KH', 'nn']))
    wb.save(path)


def test_buoc_1_danh_sach_phan_loai_giu_nguyen_van(tmp_path, stage1):
    moi, cu, dxl = tmp_path / 'moi.xlsx', tmp_path / 'cu.xlsx', tmp_path / 'dxl.xlsx'
    _tdp(moi, [(1, 1, '=HYPERLINK("http://vi-du.invalid","Chủ")', '=1+1'), (1, 2, '+84 912', '-x'), (1, 3, '@chủ', 'Tổ 1')])
    _tdp(cu, [(9, 9, 'Chủ Cũ', 'Tổ 9')])
    make_processed(dxl, [])
    proc, out = run_stage1(tmp_path, moi, cu, dxl)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert 'LibreOffice' not in proc.stdout                              # nguồn không có ô công thức nào phải tính lại
    wb = openpyxl.load_workbook(out)
    assert [ws.title for ws in wb.worksheets if _cong_thuc(out, ws.title)] == []
    gt = {v for ws in wb.worksheets for hang in ws.iter_rows(values_only=True) for v in hang if isinstance(v, str)}
    assert {'=HYPERLINK("http://vi-du.invalid","Chủ")', '=1+1', '+84 912', '-x', '@chủ'} <= gt
    # Tách theo thôn đọc lại file này (data_only): chữ còn nguyên, file thôn cũng không có công thức
    kq = stage1.split_by_village(out, tmp_path / 'thon', {'Thôn A': ['1']}, {})
    assert kq and all(_cong_thuc(f, ws.title) == [] for _, f, _, _ in kq for ws in openpyxl.load_workbook(f).worksheets)
    gt = {v for _, f, _, _ in kq for ws in openpyxl.load_workbook(f).worksheets for hang in ws.iter_rows(values_only=True) for v in hang}
    assert {'=HYPERLINK("http://vi-du.invalid","Chủ")', '=1+1', '+84 912', '-x', '@chủ'} <= gt


# ---------------------------------------------------------------- Bước 2: sổ theo dõi
def _nguon(*dong):
    return pd.DataFrame([{'Mã tờ-thửa': ma, 'Loại đất': 'Đất ở', 'Xã 2 cấp': 'Xã X', 'Xã 3 cấp': 'Xã Y', 'Số tờ bản đồ': 1,
                          'Số thứ tự thửa đất': i, 'Số tờ bản đồ (3 cấp)': 11, 'Số thứ tự thửa đất (3 cấp)': i, 'Mã loại đất': 'ODT',
                          'Diện tích': 100.0, 'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': dia_chi, 'Sheet nguồn': 'Đất ở - Có chủ'}
                         for i, (ma, chu, dia_chi) in enumerate(dong, 1)])


def test_so_theo_doi_giu_nguyen_van(tmp_path):
    so = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, xd, _, _ = T.merge(_nguon(('1_1', '=1+1', '+84 912'), ('1_2', '@chủ', '-x')), None)
    T.write_tracker(df, xd, so)
    ws = openpyxl.load_workbook(so)[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    kt = openpyxl.utils.get_column_letter(hm[T.CHECK_COLUMN])
    assert _cong_thuc(so, T.TRACKER_SHEET) == [f'{kt}2', f'{kt}3']        # chỉ cột Kiểm tra là công thức
    rows, _ = tracker_io.load(so)
    assert [(r['Thông tin chủ'], r['Địa chỉ thửa đất chi tiết']) for r in rows] == [('=1+1', '+84 912'), ('@chủ', '-x')]

    # sửa trên trang Sổ theo dõi: ghi chú '=…' giữ nguyên văn, công thức Kiểm tra còn
    assert tracker_io.apply_changes(so, {'1_1': {'Ghi chú': '=> hẹn lại', 'Chủ sử dụng xác minh': '=HYPERLINK("x")'}},
                                    backup_dir=tmp_path / 'bk') == 1
    assert _cong_thuc(so, T.TRACKER_SHEET) == [f'{kt}2', f'{kt}3']
    rows, _ = tracker_io.load(so)
    assert (rows[0]['Ghi chú'], rows[0]['Chủ sử dụng xác minh'], rows[0]['Thông tin chủ']) == ('=> hẹn lại', '=HYPERLINK("x")', '=1+1')

    # Bước 2 chạy lại (đọc sổ cũ, ghép, ghi lại cả sổ): ô người nhập không mất, nguồn đổi vào sheet Xung đột cũng là chữ
    df, xd, _, _ = T.merge(_nguon(('1_1', '=2+2', '+84 912'), ('1_2', '@chủ', '-x'), ('1_3', 'Chủ Ba', '=đc')), T.read_existing(so))
    T.write_tracker(df, xd, so)
    assert _cong_thuc(so, T.TRACKER_SHEET) == [f'{kt}2', f'{kt}3', f'{kt}4'] and _cong_thuc(so, T.CONFLICT_SHEET) == []
    rows, _ = tracker_io.load(so)
    assert (rows[0]['Ghi chú'], rows[0]['Chủ sử dụng xác minh']) == ('=> hẹn lại', '=HYPERLINK("x")')
    assert rows[2]['Địa chỉ thửa đất chi tiết'] == '=đc'
    assert ('=2+2', 's') in _o(so, T.CONFLICT_SHEET).values()


# ---------------------------------------------------------------- phần hai (BM-9): báo cáo ngày, BIEU 01 máy chủ dựng
def test_bao_cao_ngay_ten_thon_va_sheet_phu_giu_nguyen_van(tmp_path):
    """Tên thôn do quản trị viên đặt (cột B TỔNG HỢP, sheet phụ) '=…' là ô chữ; công thức tổng / tham chiếu của báo cáo còn nguyên.
    Bản Rust: bao_cao_ngay::bang::Sua::DatChu (cargo test -p bao_cao_ngay)."""
    import bao_cao_ngay as BCN
    thon = ['=Thôn A', 'Thôn B']
    wb = BCN.create_template('Xã X', thon, 'Xã')
    BCN.use_locality_sheet(wb, thon, {}, {}, None)
    f = tmp_path / 'BAO_CAO_CONG_VIEC.xlsx'
    wb.save(f)
    tong = _o(f, BCN.SHEET_TOTAL)
    assert tong[f'B{BCN.ROW_VILLAGE}'] == ('=Thôn A', 's') and tong[f'B{BCN.ROW_VILLAGE + 1}'] == ('Thôn B', 's')
    assert tong[f'C{BCN.ROW_VILLAGE + 2}'][1] == 'f' and tong[f'E{BCN.ROW_VILLAGE}'][1] == 'f'          # dòng TỔNG CỘNG, ô lấy số từ sheet thôn
    assert ('=Thôn A', 's') in _o(f, BCN.SHEET_OLD_VILLAGE).values() and not _cong_thuc(f, BCN.SHEET_OLD_VILLAGE)
    assert '=Thôn A' in openpyxl.load_workbook(f).sheetnames
    assert BCN.tdp_key('=Thôn A') in BCN.row_total_box(openpyxl.load_workbook(f, data_only=True)[BCN.SHEET_TOTAL])


def test_bieu_1_may_chu_dung_doc_lai_dung_chu(tmp_path):
    """trung_tam/bo_chay.ghi_bieu_1: mã / chủ / địa chỉ '=…' của danh sách đã làm là ô chữ — da_lam đọc lại (data_only) đúng chữ, không ra
    ô trống."""
    from types import SimpleNamespace

    import da_lam
    from trung_tam import bo_chay
    d = {'dong': 7, 'ma': '=AB 123456', 'to_thua': '12_34', 'chu': '=Nguyễn Văn Giả', 'dia_chi': '=HYPERLINK("http://x.invalid")'}
    f = tmp_path / 'BIEU_01.xlsx'
    bo_chay.write_form1(f, SimpleNamespace(code={'k': [d]}, sheet_parcel={'12_34': [d]}, sheet='BIEU 01'))
    assert not _cong_thuc(f)
    dl = da_lam.read_from_wb(openpyxl.load_workbook(f, data_only=True), 'BIEU 01', f.name)
    (r,), = dl.sheet_parcel.values()
    assert (r['dong'], r['ma'], r['chu'], r['dia_chi']) == (7, '=AB 123456', '=Nguyễn Văn Giả', '=HYPERLINK("http://x.invalid")')
