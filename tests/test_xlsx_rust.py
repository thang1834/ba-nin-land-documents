"""Thư viện xlsx bản Rust (rust/crates/xlsx) đọc ô ra cùng giá trị, sửa / tạo file ra cùng kết quả từng ô với openpyxl (so bằng
trung_tam/so_xlsx.py). Cần `cargo build --release -p xlsx --examples`; chưa dựng thì bỏ qua. Dữ liệu giả."""

import datetime as dt
import json
import os
import random
import subprocess
from pathlib import Path

import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula

import config
import excel_io

so_xlsx = pytest.importorskip('trung_tam.so_xlsx')           # bản đóng gói không có trung_tam

GOC = Path(__file__).resolve().parents[1]
TEN = 'thu' + ('.exe' if os.name == 'nt' else '')


def _nhi_phan():
    ung = [os.environ.get('BANIN_XLSX_THU')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        ung += [Path(goc) / k / 'examples' / TEN for k in ('release', 'debug')] if goc else []
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture
def thu():
    f = _nhi_phan()
    if not f:
        pytest.skip('chưa dựng example thu của rust/crates/xlsx (cargo build --release -p xlsx --examples)')

    def chay(*ts):
        # Kiểm #721: test_tao_so_moi đứng 52 phút ở 99% — subprocess không hạn thì nhị phân
        # thu treo là treo cả worker, không test nào khác chạy tiếp được. Hạn 120s (đổi bằng
        # BANIN_TEST_XLSX_GIAY): quá hạn subprocess.run giết con, test đỏ rõ lệnh nào.
        han = float(os.environ.get('BANIN_TEST_XLSX_GIAY', '120'))
        try:
            r = subprocess.run([f, *map(str, ts)], capture_output=True, text=True, encoding='utf-8', timeout=han)
        except subprocess.TimeoutExpired as e:
            raise AssertionError(f'nhị phân xlsx thu treo quá {han:g}s ở lệnh {ts}: {e.stderr or ""}') from e
        assert r.returncode == 0, r.stderr
        return r.stdout
    return chay


# ---------------------------------------------------------------- đọc
def _o(v, loai=None):
    if v is None:
        return None
    if isinstance(v, ArrayFormula):
        return ['dt', '']
    if loai == 'f':
        return ['ct', v]
    if loai == 'e':
        return ['e', v]
    kieu = {bool: 'b', int: 'i', float: 'f', str: 's', dt.datetime: 'luc', dt.date: 'ngay', dt.time: 'gio', dt.timedelta: 'khoang'}[type(v)]
    return [kieu, str(v)]


def _loi_thanh_chu(v):
    """Chế độ chỉ giá trị không phân biệt ô lỗi với chữ."""
    return ['s', v[1]] if v and v[0] == 'e' else v


def _so_doc(thu, f):
    ra = json.loads(thu('doc', f))
    wb, wv = openpyxl.load_workbook(f), openpyxl.load_workbook(f, data_only=True)
    ro = openpyxl.load_workbook(f, read_only=True, data_only=True)
    assert [s['ten'] for s in ra] == wb.sheetnames
    for s, ws, wsv, wr in zip(ra, wb.worksheets, wv.worksheets, ro.worksheets):
        assert s['trang_thai'] == ws.sheet_state
        assert (s['dong'], s['cot']) == (ws.max_row, ws.max_column), ws.title
        assert tuple(s['pham_vi']) == excel_io.data_bounds(wsv)
        py = {(r, c): (_o(o.value, o.data_type), _o(wsv._cells[r, c].value, wsv._cells[r, c].data_type)) for (r, c), o in ws._cells.items()
              if o.value is not None or wsv._cells[r, c].value is not None}
        rs = {(r, c): (v, n) for r, c, v, n in s['o'] if v is not None or n is not None}
        assert rs == py, ws.title
        for k, tu in (('ro', 1), ('ro3', 3)):
            assert [[_loi_thanh_chu(v) for v in d] for d in s[k]] == [[_o(v) for v in d] for d in wr.iter_rows(min_row=tu, values_only=True)], k
        nhanh = excel_io.row_nhanh(ro, wr)
        if nhanh is not None:
            assert [[_loi_thanh_chu(v) for v in d] for d in s['nhanh']] == [[_o(v) for v in d] for d in nhanh]
    assert sum(s['chua_tinh'] for s in ra) == excel_io._uncached_formulas(f)
    ro.close()


def _file_du_thu(f):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đủ thứ & "lạ"'
    for r, v in enumerate(['chữ', '  hai đầu  ', 'xuống\ndòng', '=A1&"x"', '#N/A', '=', 12, 12.5, 0.1 + 0.2, -3, 1e20, 1234567890123456, True, False,
                           dt.date(2026, 1, 2), dt.datetime(1999, 12, 31, 23, 59, 59), dt.time(3, 4, 5), dt.timedelta(days=1, hours=5), '', None,
                           dt.datetime(1900, 1, 5), '<&>"\'', '\t\r\n ', '👍', 'x' * 40000], 1):
        ws.cell(r, 2).value = v
    for r, (v, d) in enumerate([(46024.5, 'dd/mm/yyyy'), (0.25, 'h:mm'), (1.5, '[h]:mm:ss'), (46024, '[$-409]d-mmm'), (5, '"ngày" 0'), (60, 'yyyy'),
                                (9999999, 'dd/mm/yyyy'), (-5, 'dd/mm/yyyy'), (46024.999999999, 'dd/mm/yyyy hh:mm'), (3, 'General'), (2, '0.0;[Red]d')], 1):
        ws.cell(r, 4).value = v
        ws.cell(r, 4).number_format = d
    ws['F1'] = ArrayFormula('F1:F2', '=SUM(B7:B8)')
    ws['G2'].fill = PatternFill('solid', fgColor='FFFF00')
    ws.merge_cells('H2:J4')
    ws['H2'] = 'gộp'
    ws.merge_cells('L30:M31')
    wb.create_sheet('Trống')
    an = wb.create_sheet('Ẩn')
    an.sheet_state = 'hidden'
    an['C3'] = 1
    wb.save(f)


def test_doc_nhu_openpyxl(thu, tmp_path):
    f = tmp_path / 'a.xlsx'
    _file_du_thu(f)
    _so_doc(thu, f)
    _so_doc(thu, config.EXCEL_OCR_TEMPLATE)


def test_doc_xml_kieu_excel(thu, tmp_path):
    """sharedStrings, công thức dùng chung, giá trị tính sẵn, ô thiếu tọa độ, ô ISO, phông nhiều đoạn, không <dimension>."""
    import zipfile
    f, g = tmp_path / 'a.xlsx', tmp_path / 'b.xlsx'
    wb = openpyxl.Workbook()
    wb.active['A1'] = 1
    wb.save(f)
    sheet = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1" spans="1:3" ht="20"><c r="A1" t="s">'
             '<v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row><row><c><v>1</v></c><c><v>2</v></c></row>'
             '<row r="4"><c r="A4"><f t="shared" ref="A4:A6" si="0">$B1+B$2+SUM(C1:C2)</f><v>7</v></c><c r="D4" t="str"><f>"a"&amp;"b"</f><v>ab</v></c></row>'
             '<row r="5"><c r="A5"><f t="shared" si="0"/><v>8.5</v></c><c r="B5" t="e"><f>1/0</f><v>#DIV/0!</v></c><c r="C5" t="b"><f>TRUE</f><v>1</v></c></row>'
             '<row r="6"><c r="A6"><f t="shared" si="0"/></c><c r="B6" t="d"><v>2026-01-02T03:04:05</v></c><c r="C6" t="inlineStr"><is><r><t>x</t></r>'
             '<r><t xml:space="preserve"> y</t></r></is></c></row></sheetData></worksheet>')
    chung = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>a_x005F_b</t></si><si><r><rPr><b/></rPr><t>Tên </t></r>'
             '<r><t>giàu</t></r><rPh sb="0" eb="1"><t>bỏ</t></rPh></si><si><t/></si></sst>')
    with zipfile.ZipFile(f) as vao, zipfile.ZipFile(g, 'w') as ra:
        for n in vao.namelist():
            b = vao.read(n)
            if n == 'xl/worksheets/sheet1.xml':
                b = sheet.encode()
            elif n == '[Content_Types].xml':
                b = b.replace(b'</Types>', b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                              b'spreadsheetml.sharedStrings+xml"/></Types>')
            elif n == 'xl/_rels/workbook.xml.rels':
                b = b.replace(b'</Relationships>', b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                              b'relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
            ra.writestr(n, b)
        ra.writestr('xl/sharedStrings.xml', chung)
    _so_doc(thu, g)


def test_load_values_qua_libreoffice(thu, tmp_path):
    f, g, c = tmp_path / 'đủ.xlsx', tmp_path / 'thiếu.xlsx', tmp_path / 'bảng.csv'
    wb = openpyxl.Workbook()
    wb.active.append([1, 'a'])
    wb.save(f)
    wb.active['C1'] = '=A1+1'
    wb.save(g)
    c.write_text('5,x' + chr(10), encoding='utf-8')
    kq = json.loads(thu('nap', f, '', tmp_path))
    assert (kq['doc_bang'], kq['ly_do'], kq['o']) == ('openpyxl', None, [[[['i', '1'], ['s', 'a'], None]]])
    soffice = config.find_libreoffice()
    if not soffice:
        pytest.skip('máy không có LibreOffice')
    import tempfile
    with tempfile.TemporaryDirectory(prefix='x', ignore_cleanup_errors=True) as ngan:     # hồ sơ LibreOffice ở đường dẫn dài hay tự dừng
        for tep, ly_do, o in ((g, '1 ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice', [['i', '1'], ['s', 'a'], ['i', '2']]),
                              (c, 'định dạng .csv — chuyển sang .xlsx bằng LibreOffice', [['i', '5'], ['s', 'x'], None])):
            kq = json.loads(thu('nap', tep, soffice, ngan))
            assert (kq['doc_bang'], kq['ly_do'], kq['o']) == ('libreoffice→openpyxl', ly_do, [[o]]), kq
            assert kq['log'][1] == f'   ⚠ {tep.name}: {ly_do}' and kq['log'][-1].startswith('   · LibreOffice chuyển xong sau ')
        assert not list(Path(ngan).glob('r*'))                                            # hồ sơ riêng đã xóa


# ---------------------------------------------------------------- sửa / tạo: cùng danh sách việc cho hai bản
def _gia_tri(v):
    if isinstance(v, dict):
        if v.get('luc'):
            return dt.datetime.fromisoformat(v['iso'])
        return dt.time.fromisoformat(v['iso']) if len(v['iso']) < 9 else dt.date.fromisoformat(v['iso'])
    return v


def _phong(p):
    return Font(name=p.get('ten'), size=float(p['co']) if 'co' in p else None, bold=p.get('dam'), color=p.get('mau'))


def _lam(wb, viec):
    for ten, i, *t in viec:
        if ten == 'them_sheet':
            wb.create_sheet(i, *t)
            continue
        ws = wb.worksheets[i]
        if ten == 'xoa_sheet':
            wb.remove(ws)
        elif ten == 'doi_ten':
            ws.title = t[0]
        elif ten == 'trang_thai':
            ws.sheet_state = t[0]
        elif ten == 'sao':
            wb.copy_worksheet(ws).title = t[0]
        elif ten == 'dang_mo':
            wb.active = i
        elif ten == 'dat':
            ws.cell(t[0], t[1]).value = _gia_tri(t[2])
        elif ten == 'append':
            ws.append([_gia_tri(v) for v in t[0]])
        elif ten == 'kieu':
            o, d = ws.cell(t[0], t[1]), t[2]
            if 'nen' in d:
                o.fill = PatternFill('solid', fgColor=d['nen'], **({'bgColor': d['nen_sau']} if 'nen_sau' in d else {}))
            if 'phong' in d:
                o.font = _phong(d['phong'])
            if 'vien' in d:
                s = Side(style=d['vien'])
                o.border = Border(left=s, right=s, top=s, bottom=s)
            if 'canh' in d:
                o.alignment = Alignment(horizontal=d['canh'][0], vertical=d['canh'][1], wrap_text=d['canh'][2])
            if 'dang_so' in d:
                o.number_format = d['dang_so']
        elif ten == 'xoa_dong':
            ws.delete_rows(*t)
        elif ten == 'chen_dong':
            ws.insert_rows(*t)
        elif ten == 'gop':
            ws.merge_cells(t[0])
        elif ten == 'cao':
            ws.row_dimensions[t[0]].height = t[1]
        elif ten == 'rong':
            ws.column_dimensions[get_column_letter(t[0])].width = t[1]
        elif ten == 'an_cot':
            ws.column_dimensions[get_column_letter(t[0])].hidden = True
        elif ten == 'khoa':
            ws.freeze_panes = t[0]
        elif ten == 'loc':
            ws.auto_filter.ref = t[0]
        elif ten == 'kiem':
            dv = DataValidation(type=t[1], formula1=t[2])
            for k, v in t[3].items():
                setattr(dv, k, v == '1' if v in ('0', '1') else v)
            for v in t[0].split():
                dv.add(v)
            ws.add_data_validation(dv)
        elif ten == 'dk':
            ws.conditional_formatting.add(t[0], CellIsRule(operator=t[1], formula=[t[2]], font=_phong(t[3]['phong']),
                                                           fill=PatternFill('solid', fgColor=t[3]['nen'])))
        elif ten == 'ghi_chu':
            ws.cell(t[0], t[1]).comment = Comment(t[2], t[3])
        elif ten == 'in':
            for k, v in t[0].items():
                setattr(ws.page_setup, k, int(v) if v.isdigit() else v)
        elif ten == 'vua':
            ws.sheet_properties.pageSetUpPr.fitToPage = True
        else:
            raise AssertionError(ten)


def _so_lam(thu, tmp_path, vao, viec):
    """Làm `viec` bằng hai bản, so từng ô; file của bản Rust đọc lại cũng phải đúng như openpyxl đọc."""
    f_py, f_rs, f_v = tmp_path / 'py.xlsx', tmp_path / 'rs.xlsx', tmp_path / 'viec.json'
    wb = openpyxl.load_workbook(vao) if vao else openpyxl.Workbook()
    _lam(wb, viec)
    wb.save(f_py)
    f_v.write_text(json.dumps(viec, ensure_ascii=False), encoding='utf-8')
    thu('lam', vao or '-', f_v, f_rs)
    assert so_xlsx.number_of(f_py, f_rs) == []
    _so_doc(thu, f_rs)
    for a, b in zip(openpyxl.load_workbook(f_py, read_only=True).worksheets, openpyxl.load_workbook(f_rs, read_only=True).worksheets):
        assert a.calculate_dimension() == b.calculate_dimension(), a.title      # read_only đệm dòng theo <dimension>
    return f_rs


TIEU_DE = {'phong': {'dam': True}, 'nen': 'DDEBF7', 'canh': ['center', 'center', True], 'vien': 'thin'}
O_BC = {'phong': {'ten': 'Times New Roman', 'co': '11', 'dam': True, 'mau': 'C00000'}, 'canh': [None, 'top', False], 'dang_so': '0.0'}


def test_tao_so_moi(thu, tmp_path):
    viec = [['doi_ten', 0, 'Rà soát'], ['append', 0, ['Mã', 'Ngày', 'Số', None, 'Ghi chú']]]
    viec += [['kieu', 0, 1, c, TIEU_DE] for c in range(1, 6)]
    viec += [['append', 0, [f'A{i}', {'iso': '2026-01-02'}, i / 3, None, '=C2*2' if i % 2 else '#N/A']] for i in range(5)]
    viec += [['kieu', 0, 3, 2, {'dang_so': 'dd/mm/yyyy'}], ['kieu', 0, 4, 4, O_BC], ['dat', 0, 9, 1, {'iso': '03:04:05'}],
             ['dat', 0, 9, 2, {'iso': '2026-01-02T03:04:05', 'luc': True}], ['dat', 0, 9, 3, True], ['cao', 0, 1, 45], ['rong', 0, 2, 18], ['rong', 0, 7, 4.2],
             ['rong', 0, 1, 130], ['an_cot', 0, 4], ['an_cot', 0, 2], ['khoa', 0, 'E2'], ['loc', 0, 'A1:E6'],
             ['kiem', 0, 'C2:C206 B9', 'list', '"Chưa kiểm,Đã kiểm"', {'allowBlank': '1', 'showErrorMessage': '1', 'error': 'Chọn <một>', 'errorTitle': 'x',
                                                                       'errorStyle': 'stop'}],
             ['kiem', 0, 'A2:A9', 'textLength', '12', {'operator': 'equal'}],
             ['dk', 0, 'A2:A9', 'equal', '"Đã có"', {'phong': {'mau': '006100'}, 'nen': 'C6EFCE'}],
             ['dk', 0, 'A2:A9', 'equal', '"Chưa có"', {'phong': {'mau': '9C0006'}, 'nen': 'FFC7CE'}],
             ['dk', 0, 'B2:B9', 'greaterThan', '5', {'phong': {'mau': '9C0006'}, 'nen': 'FFC7CE'}],
             ['ghi_chu', 0, 1, 1, 'Chọn mã & tên\nhai dòng', 'Hướng dẫn'], ['ghi_chu', 0, 1, 3, 'Khác', 'Ai'],
             ['in', 0, {'orientation': 'landscape', 'fitToWidth': '1', 'fitToHeight': '0'}], ['vua', 0],
             ['them_sheet', 'Danh mục', 0], ['dat', 0, 2, 3, 'x'], ['trang_thai', 0, 'hidden'], ['them_sheet', "Tab 'nháy' x"], ['khoa', 2, 'A6'], ['loc', 2, 'B2:C3'],
             ['them_sheet', 'RÀ SOÁT'], ['khoa', 3, 'C1'], ['sao', 1, 'Bản sao']]
    _so_lam(thu, tmp_path, None, viec)


def test_gop_o(thu, tmp_path):
    viec = []
    for c in range(1, 8):
        for r in (1, 2, 3):
            viec += [['dat', 0, r, c, f'{r}{c}'], ['kieu', 0, r, c, TIEU_DE if c % 2 else O_BC]]
    viec += [['gop', 0, 'A1:C2'], ['gop', 0, 'E1:E3'], ['gop', 0, 'J5:K9'], ['gop', 0, 'F3:G3'], ['kieu', 0, 1, 2, TIEU_DE], ['dat', 0, 1, 1, 'đầu'],
             ['sao', 0, 'Sao']]
    f = _so_lam(thu, tmp_path, None, viec)
    (tmp_path / 'lai').mkdir()
    _so_lam(thu, tmp_path / 'lai', f, [['dat', 0, 1, 1, 'sửa'], ['kieu', 0, 5, 10, O_BC], ['dat', 0, 20, 3, 5]])


def test_doi_dong(thu, tmp_path):
    viec = [['append', 0, [i, None if i % 3 else f'x{i}', f'=A{i}*2']] for i in range(1, 12)]
    viec += [['kieu', 0, r, 1, TIEU_DE] for r in (2, 5, 9)] + [['cao', 0, 3, 30], ['cao', 0, 30, 12]]
    viec += [['xoa_dong', 0, 2, 1], ['xoa_dong', 0, 5, 3], ['chen_dong', 0, 1, 1], ['chen_dong', 0, 4, 2], ['append', 0, ['cuối']], ['dat', 0, 1, 1, 'đầu']]
    f = _so_lam(thu, tmp_path, None, viec)
    (tmp_path / 'lai').mkdir()                  # trên file mở lại: ô chép nguyên văn cũng dời đúng
    _so_lam(thu, tmp_path / 'lai', f, [['xoa_dong', 0, 3, 2], ['chen_dong', 0, 2, 1], ['xoa_dong', 0, 7, 1000], ['append', 0, ['thêm', 1]]])


def test_sua_file_co_san(thu, tmp_path):
    """File đủ thứ (ô gộp, ngày, công thức mảng, khóa ô, kiểu đặt tên…): sửa vài ô, phần khác giữ."""
    f = tmp_path / 'vao.xlsx'
    _file_du_thu(f)
    wb = openpyxl.load_workbook(f)
    ws = wb.worksheets[0]
    ws['B3'].protection = Protection(locked=False)
    ws['B4'].style = 'Good'
    ws.column_dimensions.group('P', 'S', hidden=True, outline_level=1)
    ws.auto_filter.ref = 'A1:D9'
    ws.print_area = 'A1:D20'
    ws.print_title_rows = '1:2'
    ws.freeze_panes = 'C3'
    wb.defined_names['ten'] = openpyxl.workbook.defined_name.DefinedName('ten', attr_text='$A$1')
    wb.save(f)
    viec = [['kieu', 0, 3, 2, {'nen': 'FFFF00'}], ['kieu', 0, 4, 2, {'dang_so': '@'}], ['dat', 0, 1, 4, 'đè ngày'], ['dat', 0, 2, 4, 7], ['dat', 0, 50, 1, '=SUM(B7:B8)'],
            ['kieu', 0, 60, 2, O_BC], ['rong', 0, 1, 33], ['rong', 0, 16, 9], ['cao', 0, 2, 18], ['loc', 0, 'A1:D50'], ['them_sheet', 'Mới', 1], ['dat', 1, 1, 1, 'm'],
            ['xoa_sheet', 2], ['trang_thai', 2, 'visible'], ['dang_mo', 2], ['doi_ten', 2, 'Ẩn cũ']]
    _so_lam(thu, tmp_path, f, viec)


def test_viec_ngau_nhien(thu, tmp_path):
    r = random.Random(20261123)
    chu = ['', 'a', ' b ', '=A1', '#REF!', 'Đỗ\nThị', '0123', "'x", 'x' * 300]
    for lan in range(15):
        viec, so_sheet = [], 1
        for _ in range(60):
            i, h, c = r.randrange(so_sheet), r.randint(1, 15), r.randint(1, 9)
            k = r.random()
            if k < .5:
                viec.append(['dat', i, h, c, r.choice([r.choice(chu), r.randint(-9, 10**9), r.random() * 1e6, None, True, {'iso': '2026-02-03'},
                                                       {'iso': '1950-06-07T01:02:03', 'luc': True}])])
            elif k < .8:
                d = {}
                for t, v in (('nen', r.choice(['FFFF00', 'FFDDEBF7'])), ('phong', r.choice([{'dam': True}, {'ten': 'Arial', 'co': '9'}, {'mau': 'FF0000'}])),
                             ('vien', r.choice(['thin', 'medium'])), ('canh', [r.choice([None, 'left']), r.choice([None, 'top']), r.random() < .5]),
                             ('dang_so', r.choice(['@', '0.0', 'dd/mm/yyyy', '#,##0', 'General']))):
                    if r.random() < .5:
                        d[t] = v
                viec.append(['kieu', i, h, c, d])
            elif k < .85:
                viec.append(['xoa_dong', i, h, r.randint(1, 3)])
            elif k < .9:
                viec.append(['chen_dong', i, h, r.randint(1, 2)])
            elif k < .94:
                viec.append(['append', i, [r.choice(chu) for _ in range(c)]])
            elif k < .97:
                viec.append(['rong', i, c, r.randint(3, 40)])
            else:
                viec.append(['sao', i, f'S{so_sheet}'])
                so_sheet += 1
        goc = tmp_path / str(lan)
        goc.mkdir()
        _so_lam(thu, goc, None, viec)
