"""Báo cáo Bước 5 bản Rust (rust/crates/bao_cao_5 qua module banin_loi) trùng scripts/ocr/excel_report.py: cổng kiểm mẫu, file ghi ra từng ô,
phần kiểm bản tính lại; và công tắc loi_rust.choose_write. Bỏ qua khi chưa dựng module. Dữ liệu giả."""

import logging
import os
import random
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.styles import Protection
from openpyxl.worksheet.pagebreak import Break

import config
import loi_rust
from ocr import excel_report as E

so_xlsx = pytest.importorskip('trung_tam.so_xlsx')           # bản đóng gói không có trung_tam

GOC = Path(__file__).resolve().parents[1]
HO, TEN = ['Nguyễn Văn', 'Trần Thị', 'Đỗ Thị Ánh', 'Giáp Văn'], ['Giả', 'Thử', 'Mẫu', 'Ví Dụ', 'Nháp']
NGUON = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'


@pytest.fixture(scope='module')
def m():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    tep = next((str(u) for u in ung if u and os.path.isfile(u)), None)
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'ghi_bao_cao_5'):
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def _dong(r, i):
    ma = f'{r.choice("ABCĐ")}{r.choice("ABCD")} {i:06d}'
    d = {'C': ma, 'D': date(r.randint(1995, 2026), r.randint(1, 12), r.randint(1, 28)), 'E': f'CN {i:05d}', 'H': f'{r.choice(HO)} {r.choice(TEN)}',
         'I': ''.join(r.choice('0123456789') for _ in range(12)), 'J': date(r.randint(1930, 2005), r.randint(1, 12), r.randint(1, 28)),
         'K': r.choice(['Nam', 'Nữ', '']), 'L': f'Thôn {r.choice("CDE")}, xã Giả', 'M': r.choice(['Cá nhân', 'Hộ gia đình', 'Vợ chồng', '']), 'N': 'Cá nhân',
         'O': '', 'P': None, 'T': str(r.randint(1, 99)), 'U': f'{r.randint(1, 900)}{r.choice(["", "", "a"])}', 'V': str(r.randint(1, 99)),
         'W': str(r.randint(1, 900)), 'X': f'Thôn {r.choice("CDE")}, xã Giả', 'B': r.choice(['07519', '07520', '']), 'Z': r.choice(['ONT', 'CLN', 'ONT+CLN', '']),
         'AA': round(r.uniform(5, 5000), 1), 'AB': r.choice([NGUON, '']), 'AY': r.choice(['Loại 1', 'Loại 5']), 'AZ': r.choice(['', '123456789']),
         '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2',
         '_thoi_han': r.choice(['Lâu dài', '', '15/10/2043']), '_phan_loai': 'Đủ C, D, I, J', '_issues': []}
    if r.random() < .3:
        d['AE'], d['AF'], d['AG'] = 'CLN', r.choice([100, 250.5, 33.333, 0.1 + 0.2]), NGUON
    if r.random() < .05:
        d['AJ'], d['AK'] = 'LUC', '12,5'                     # diện tích không phải số → ghi chữ
    k = r.random()
    if k < .05:
        d['I'] = 'Chết'
    elif k < .12:
        d['I'] = '012345678'
    elif k < .16:
        d['D'] = ''
    elif k < .20:
        d['J'] = str(r.randint(1930, 1990))
    elif k < .22:
        d['J'] = 'khoảng 1950'
    elif k < .24:
        d['Z'], d['AA'] = 'ONT', ''
    elif k < .26:
        d['J'] = 1965
    if r.random() < .1:
        d['_issues'] = ['Ngày sinh chỉ đọc được "1960"', 'Tờ/thửa & chủ <không khớp>', 'Ngày sinh chỉ đọc được "1960"']
    return d


def _dac_biet(i):
    r = random.Random(7)
    a, b, c, d = (_dong(r, i + k) for k in range(4))
    a.update(C='=SUM(1)', D='', E='', H='  Trần & <Thị> "Giả"  ', I='025000020', J='1960', X='Thôn C,\nxã E\tcột', L='A\x0bB\x00C điều khiển', AA='', Z='',
             O='👍 biểu tượng')
    b.update(H='Nguyễn Văn Giả', AA=1234567.891, D='2024-08-01', J='05/07/1971', AF=0, AE='ONT', AK=12, AJ='ODT', C="'nháy", T=12, U=3.5, _so_trang=2)
    c.update(AA='300', D=date(2009, 12, 10), I='', AB='x' * 600, B='', E='#REF', H='#N/A', _ma_ho_so='=A1', _file_gcn='#REF!', AF=True, _thoi_han=None)
    d.update(AA=' 1_000.5 ', AF='nan', AK='=1+1', B=7519, D='31/02/2020', J='2000-02-30', H='=HYPERLINK("x")', N='x' * 40000, _loai_ho_so='DDK', E='\x01',
             V=0, W=False, X=None)
    return [a, b, c, d]


def _bo(n):
    r = random.Random(n)
    rows = [_dong(r, i) for i in range(1, n + 1)] + _dac_biet(900)
    cd = [_dong(r, 900000 + i) | {'_ly_do_chua_dat': 'Chưa kiểm; thiếu D'} for i in range(n // 10 + 1)]
    cd[0] |= {'_ly_do_chua_dat': '', '_issues': ['=1', 'b\x02']}
    stats = {'pdf_hop_le': 2 * n, 'pdf_bo_qua': 1, 'pdf_loi': 0, 'ho_so': n, 'khac': object(),
             'bo_qua': [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'loai': '', 'ly_do': 'Sai cú pháp'}, {'ten_file': 'y.pdf', 'loai': None},
                        {'ma_ho_so': 'AB 1', 'ten_file': 'AB 1-GCN.pdf', 'loai': 'GCN', 'ly_do': '=đã bàn giao\x03', 'thua': {1, 2}}]}
    return rows, cd, stats


def _mau_kho(ra):
    """Thứ mẫu trắng không có: ghi chú ô, vùng in, tiêu đề lặp, đầu / chân trang, liên kết, lọc, khóa khung, khóa ô, kiểu đặt tên, cột trống…"""
    wb = openpyxl.load_workbook(config.EXCEL_OCR_TEMPLATE)
    ws = wb['BIEU 01']
    for o, c in (('A1', 'Ghi chú số thứ tự'), ('I2', 'CCCD 12 số\nchết ghi "Chết"'), ('C2', 'Số phát hành & seri')):
        ws[o].comment = Comment(c, 'Mẫu', height=80, width=200)
    ws.print_area, ws.print_title_rows, ws.print_title_cols, ws.freeze_panes = 'A1:BJ538', '2:4', 'A:C', 'F5'
    ws.auto_filter.ref = 'A4:BJ538'
    ws.oddHeader.center.text, ws.oddFooter.right.text = 'BIỂU 01 — &D', 'Trang &P / &N'
    ws.page_setup.orientation, ws.page_setup.fitToHeight = 'landscape', 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws['H2'].hyperlink = 'https://example.com/mau?a=1&b=2'
    ws['J2'].hyperlink = openpyxl.worksheet.hyperlink.Hyperlink(ref='J2', location="'CachNhap'!A1", display='x')
    ws.row_breaks.append(Break(id=40))
    ws.column_dimensions.group('O', 'R', hidden=True, outline_level=1)
    ws['C5'].protection, ws['D5'].protection = Protection(locked=False), Protection(hidden=True)
    ws['E5'].style = 'Good'
    ws['H5'].quotePrefix = True
    ws['F5'].number_format = '#,##0.000'
    for dv in ws.data_validations.dataValidation[:3]:
        dv.errorStyle, dv.imeMode, dv.operator = 'warning', 'off', 'between'
    ws.data_validations.dataValidation[0].sqref = openpyxl.worksheet.cell_range.MultiCellRange('I5:I538 I20 C9')
    for r in (5, 7, 20):
        ws.row_dimensions[r].height = 33
    ws.row_dimensions[8].hidden = True
    wb.calculation.fullCalcOnLoad = False
    wb.defined_names['ten'] = openpyxl.workbook.defined_name.DefinedName('ten', attr_text="'BIEU 01'!$A$1")
    wb.create_sheet('chưa đạt chuẩn')                       # trùng tên khác hoa thường: openpyxl thêm số
    wb.active = 2
    wb.save(ra)


@pytest.fixture(scope='module')
def mau_kho(tmp_path_factory):
    f = tmp_path_factory.mktemp('mau') / 'kho.xlsx'
    _mau_kho(f)
    return f


def _ghi_hai(m, tmp_path, mau, rows, cd, stats):
    f_py, f_rs = tmp_path / 'py.xlsx', tmp_path / 'con' / 'rs.xlsx'
    _, py = E.write_report(mau, rows, f_py, 'phien_gia', stats, cd)
    ra, rs = E._rust_version(m.ghi_bao_cao_5, None, mau, rows, f_rs, 'phien_gia', stats, cd)
    assert (ra, rs) == (f_rs, py)
    assert so_xlsx.number_of(f_py, f_rs) == []
    return f_py, f_rs


@pytest.mark.parametrize('n', [0, 40])
def test_trung_tung_o(m, mau_kho, tmp_path, n):
    rows, cd, stats = _bo(n)
    for i, mau in enumerate((config.EXCEL_OCR_TEMPLATE, mau_kho)):
        d = tmp_path / str(i)
        d.mkdir()
        _ghi_hai(m, d, mau, rows, cd, stats)


def test_khong_dong_khong_chua_dat(m, mau_kho, tmp_path):
    for i, mau in enumerate((config.EXCEL_OCR_TEMPLATE, mau_kho)):
        for j, (rows, cd) in enumerate((([], []), (_dac_biet(1), []), ([], _dac_biet(1)))):
            d = tmp_path / f'{i}{j}'
            d.mkdir()
            _ghi_hai(m, d, mau, rows, [x | {'_ly_do_chua_dat': 'x'} for x in cd], {})


def test_chu_dau_cong_thuc_la_o_chu(m, mau_kho, tmp_path):
    """BM-9: chữ tự do bắt đầu bằng = + - @ ở mọi cột nhập, DoiChieu, lý do chưa đạt, file bỏ qua — hai bản cùng ghi Ô CHỮ nguyên văn
    (không thêm dấu nháy, không thành công thức); công thức chỉ còn ở cột công thức của mẫu."""
    r = random.Random(3)
    dau = ['=1+1', '+84 912 345 678', '-x', '@SUM(A1)', "=cmd|' /C calc'!A0", '=HYPERLINK("http://vi-du.invalid","y")']
    cot = ['B', 'C', 'D', 'E', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'T', 'U', 'V', 'W', 'X', 'Z', 'AA', 'AB', 'AE', 'AF', 'AG', 'AJ', 'AK', 'AL',
           'AY', 'AZ', '_ma_ho_so', '_file_gcn', '_file_gt', '_so_trang', '_thoi_han', '_phan_loai']
    rows = [_dong(r, i) | dict.fromkeys(cot, s) | {'_issues': [s, 'x']} for i, s in enumerate(dau, 1)]
    cd = [rows[1] | {'_ly_do_chua_dat': s, '_issues': [s]} for s in dau]
    stats = {'bo_qua': [{'ma_ho_so': s, 'ten_file': s, 'loai': loai, 'ly_do': s} for s in dau for loai in ('GCN', 'GT')]}
    for i, mau in enumerate((config.EXCEL_OCR_TEMPLATE, mau_kho)):
        d = tmp_path / str(i)
        d.mkdir()
        cot_ct = set(E.check_template(mau)[0]['formulas'])
        for f in _ghi_hai(m, d, mau, rows, cd, stats):
            wb = openpyxl.load_workbook(f)
            ten_cd = next(t for t in wb.sheetnames if t.startswith(E.UNASSIGNED_SHEET))       # mẫu khó đã có sheet trùng tên khác hoa thường
            for ten in (E.SHEET_DATA, ten_cd, E.COMPARE_SHEET):
                la = [o.coordinate for hang in wb[ten].iter_rows(min_row=E.DATA_FIRST_ROW) for o in hang
                      if o.data_type == 'f' and (ten == E.COMPARE_SHEET or o.column_letter not in cot_ct)]
                assert la == [], (f.name, ten)
            ws, dc = wb[E.SHEET_DATA], wb[E.COMPARE_SHEET]
            for k, s in enumerate(dau):
                h = E.DATA_FIRST_ROW + k
                assert [(ws[f'{c}{h}'].value, ws[f'{c}{h}'].data_type) for c in ('B', 'C', 'H', 'J', 'L', 'X', 'AA', 'AB', 'AK')] == [(s, 's')] * 9, (f.name, s)
                assert ws[f'D{h}'].value is None and ws[f'Y{h}'].data_type == 'f'
                assert (dc.cell(E.COMPARE_FIRST_ROW + k, 2).value, dc.cell(E.COMPARE_FIRST_ROW + k, 3).value) == (s, s)
            cd_ws = wb[ten_cd]
            assert [cd_ws.cell(E.DATA_FIRST_ROW + k, cd_ws.max_column).value for k in range(len(dau))] == dau


def test_cong_kiem_mau(m, mau_kho, tmp_path):
    assert m.kiem_mau_5(Path(config.EXCEL_OCR_TEMPLATE)) == E.check_template(config.EXCEL_OCR_TEMPLATE)
    assert m.kiem_mau_5(mau_kho) == E.check_template(mau_kho)
    wb = openpyxl.load_workbook(config.EXCEL_OCR_TEMPLATE)
    ws = wb['BIEU 01']
    ws['H2'], ws['C2'], ws['T2'], ws['AX5'], ws['A1'] = "Họ 'tên'\n\"x\"", 5, None, 'x', 1.5
    f = tmp_path / 'hong.xlsx'
    wb.save(f)
    assert m.kiem_mau_5(f) == E.check_template(f)
    assert len(E.check_template(f)[1]) == 5
    with pytest.raises(m.KhongChac):
        m.ghi_bao_cao_5(f, [], tmp_path / 'ra.xlsx', 'p', {}, [], '01-01-2026')
    del wb['CachNhap']
    wb.save(f)
    assert m.kiem_mau_5(f) == E.check_template(f) == (None, ['Thiếu sheet "CachNhap"'])


def test_nhuong_ban_python(m, tmp_path):
    """Đầu vào lạ: không ghi gì, để bản Python làm (hay báo lỗi)."""
    f = tmp_path / 'ra.xlsx'
    r = random.Random(1)
    for dong in (_dong(r, 1) | {'D': datetime(2026, 1, 1)}, _dong(r, 1) | {'la': 1}, _dong(r, 1) | {'H': ['x']}, _dong(r, 1) | {'_issues': [1]}):
        with pytest.raises((m.KhongChac, TypeError)):
            m.ghi_bao_cao_5(Path(config.EXCEL_OCR_TEMPLATE), [dong], f, 'p', {}, [], '01-01-2026')
    with pytest.raises((m.KhongChac, TypeError)):                # ký tự điều khiển ở cột B: openpyxl từ chối
        m.ghi_bao_cao_5(Path(config.EXCEL_OCR_TEMPLATE), [_dong(r, 1) | {'B': '\x01'}], f, 'p', {}, [], '01-01-2026')
    assert not f.exists()
    f.write_text('có rồi')
    with pytest.raises(m.KhongChac):
        m.ghi_bao_cao_5(Path(config.EXCEL_OCR_TEMPLATE), [], f, 'p', {}, [], '01-01-2026')
    assert f.read_text() == 'có rồi'
    with pytest.raises(m.KhongChac):
        m.kiem_mau_5(tmp_path / 'khong_co.xlsx')


def test_kiem_tinh_lai(m, tmp_path):
    """Bản "đã tính lại" dựng bằng tay (không cần LibreOffice): đúng và sai mọi loại."""
    rows, cd, stats = _bo(12)
    f, _ = _ghi_hai(m, tmp_path, config.EXCEL_OCR_TEMPLATE, rows, cd, stats)
    wb = openpyxl.load_workbook(f)
    ws = wb['BIEU 01']
    for r in range(5, ws.max_row + 1):
        gt = {c: ws[f'{c}{r}'].value for c in ('AA', 'AF', 'AK', 'C', 'I', 'D')}
        so = [v for v in (gt['AA'], gt['AF'], gt['AK']) if isinstance(v, (int, float))]
        for c in E.FORMULA_COLUMNS:
            ws[f'{c}{r}'].value = None
        ws[f'Y{r}'] = sum(so)
        ws[f'AX{r}'] = f'{gt["C"]}-GCN.pdf, {gt["C"]}-GT.pdf' if gt['C'] else 0
        ws[f'BC{r}'] = gt['I'] if gt['I'] and len(gt['I']) == 12 else None
        ws[f'BG{r}'] = 'GCN' if gt['D'] else None
    g = tmp_path / 'tinh.xlsx'
    wb.save(g)
    n = len(rows)
    py = E._verify_recalc(g, f, n)
    assert m.kiem_tinh_lai_5(g, f, n) == py
    for o, v in (('Y6', 99), ('Y7', 'chữ'), ('Y8', None), ('AA8', 'x'), ('AX9', "sai 'nháy'"), ('BC10', '1'), ('I11', '1' * 12), ('BG5', None), ('D5', datetime(2020, 1, 1)),
                 ('B6', 'ab'), ('B7', 12.5), ('C8', None), ('A9', None), ('M5', '#REF!'), ('N6', '#NAME?'), ('AF7', False), ('E5', '#chữ')):
        ws[o] = v
    wb.save(g)
    wf = openpyxl.load_workbook(f)
    for o in ('Y6', 'BI6', 'AX7'):
        wf['BIEU 01'][o] = 'x'
    wf['BIEU 01']['B8'].number_format = 'General'
    wf['BIEU 01'].data_validations.dataValidation = []
    del wf['CachNhap']
    h = tmp_path / 'bc.xlsx'
    wf.save(h)
    py = E._verify_recalc(g, h, n)
    assert len(py[0]) > 15
    assert m.kiem_tinh_lai_5(g, h, n) == py


# ---------------------------------------------------------------- công tắc
class _Gia:
    class KhongChac(Exception):
        pass

    class PanicException(Exception):
        pass

    @staticmethod
    def ghi(*a):
        raise AssertionError


def _so(gia_tri):
    wb = openpyxl.Workbook()
    wb.active['A1'] = gia_tri
    return wb


def test_chon_ghi(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(loi_rust, 'DIFFS', type(loi_rust.DIFFS)())
    caplog.set_level(logging.INFO, logger='loi_rust')

    def ham(gt, ra):
        _so(gt).save(ra)
        return ra, {'n': 1}

    def goi(g, tam, gt, ra):
        if gt == 'nhường':
            raise _Gia.KhongChac('x')
        if gt == 'hỏng':
            raise RuntimeError('bí mật')
        _so('bí mật' if gt == 'lệch' else gt).save(tam or ra)
        return tam or ra, {'n': 2 if gt == 'lệch kết quả' else 1}
    assert loi_rust.choose_write('ghi', goi, _Gia, '0')(ham) is ham
    f = loi_rust.choose_write('ghi', goi, _Gia, 'so')(ham)
    for gt, lech in (('giống', 0), ('nhường', 0), ('hỏng', 0), ('lệch', 1), ('lệch kết quả', 1)):
        loi_rust.DIFFS.clear()
        ra = tmp_path / f'{gt}.xlsx'
        assert f(gt, ra) == (ra, {'n': 1})
        assert openpyxl.load_workbook(ra).active['A1'].value == gt          # bản Python là bản trả về
        assert loi_rust.DIFFS['ghi'] == lech
    assert 'bí mật' not in caplog.text and 'không so được' in caplog.text and 'lệch bản Python: ghi, 1 chỗ' in caplog.text
    g = loi_rust.choose_write('ghi', goi, _Gia, '1')(ham)
    assert g('lệch kết quả', tmp_path / '1.xlsx') == (tmp_path / '1.xlsx', {'n': 2})
    assert g('nhường', tmp_path / '2.xlsx') == (tmp_path / '2.xlsx', {'n': 1})


def test_write_report_chon_ban(m, tmp_path, monkeypatch):
    """write_report qua công tắc: chế độ 1 ra file của bản Rust; mẫu không đạt, file đã có vẫn dừng đúng câu của bản Python."""
    goc = getattr(E.write_report, '__wrapped__', E.write_report)
    rows, cd, stats = _bo(3)
    f = loi_rust.choose_write('ghi_bao_cao_5', E._rust_version, m, '1')(goc)
    ra, kq = f(config.EXCEL_OCR_TEMPLATE, rows, str(tmp_path / 'a.xlsx'), 'p', stats, cd)
    assert (ra, kq['dong'], kq['chua_dat']) == (tmp_path / 'a.xlsx', len(rows), len(cd))
    with pytest.raises(SystemExit, match='Đã có báo cáo'):
        f(config.EXCEL_OCR_TEMPLATE, rows, tmp_path / 'a.xlsx', 'p', stats, cd)
    openpyxl.Workbook().save(tmp_path / 'mau.xlsx')
    with pytest.raises(SystemExit, match='Mẫu không đạt'):
        f(tmp_path / 'mau.xlsx', rows, tmp_path / 'b.xlsx', 'p', stats, cd)
    monkeypatch.setattr(loi_rust, 'DIFFS', type(loi_rust.DIFFS)())
    s = loi_rust.choose_write('ghi_bao_cao_5', E._rust_version, m, 'so')(goc)
    s(config.EXCEL_OCR_TEMPLATE, rows, tmp_path / 'c.xlsx', 'p', stats, cd)
    assert not loi_rust.DIFFS
