"""Bản Rust của phủ danh sách phân loại (rust/crates/phu_phan_loai) trùng trung_tam/phan_loai_phu.py từng ô (trung_tam/so_xlsx.py), và
phan_loai_sheet._phu lùi về Python khi nhị phân thiếu / hỏng. Không cần CSDL. Phần cần nhị phân bỏ qua khi máy chưa dựng
(`cargo build --release` trong rust/). Dữ liệu giả, không PII."""

import datetime
import hashlib
import importlib.util
import io
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.worksheet.datavalidation import DataValidation

from trung_tam import phan_loai_phu as PLP
from trung_tam import phan_loai_sheet as PLS
from trung_tam import so_xlsx

GOC = Path(__file__).resolve().parents[2]
TEN = 'banin-phu-phan-loai' + ('.exe' if os.name == 'nt' else '')
COT = ['STT', 'Mã tờ-thửa', None, 'Số tờ bản đồ', 'Diện tích', 'Thông tin chủ', 'Ghi chú', ' Tên chủ ', 'Ngày', 'Tên hồ sơ', 'Loại']


def _nhi_phan():
    """Nhị phân đã dựng cho máy này: biến TRUNG_TAM_PHU_RUST, rồi thư mục dựng của cargo."""
    ung = [os.environ.get('TRUNG_TAM_PHU_RUST')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        ung += [Path(goc) / k / TEN for k in ('release', 'debug')] if goc else []
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture
def rust(tmp_path):
    """Hàm (bytes xlsx, quy chủ) → (mã thoát, bytes xlsx ra hoặc None, JSON in ra, stderr)."""
    f = _nhi_phan()
    if not f:
        pytest.skip('chưa dựng nhị phân banin-phu-phan-loai (cargo build --release trong rust/)')

    def chay(b, qc):
        vao, f_qc, ra = tmp_path / 'vao.xlsx', tmp_path / 'qc.json', tmp_path / 'ra.xlsx'
        vao.write_bytes(b)
        f_qc.write_text(json.dumps(qc, ensure_ascii=False), encoding='utf-8')
        ra.unlink(missing_ok=True)
        r = subprocess.run([f, str(vao), str(f_qc), str(ra)], capture_output=True, text=True, encoding='utf-8', timeout=120)
        return r.returncode, ra.read_bytes() if ra.exists() else None, r.stdout.strip(), r.stderr
    return chay


def _trung(rust, b, qc):
    """Chạy hai bản trên cùng đầu vào, phải cùng JSON và trùng mọi ô → bytes của bản Rust."""
    py, kq = PLP.overlay(b, qc['can'], qc['ngoai'], qc['ho_so'])
    ma, rs, ra, loi = rust(b, qc)
    assert ma == 0, loi
    assert ra == json.dumps(kq)
    assert so_xlsx.number_of(io.BytesIO(py), io.BytesIO(rs)) == []
    return rs


def _bytes(wb):
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _file_day_du():
    """File như PHAN_LOAI_DAT.xlsx, phủ mọi nhánh: tiêu đề ở dòng 1 / 2 / 3, cột không tên, ô thiếu, số / ngày / công thức / lỗi, kiểu ô có
    sẵn, vùng gộp ở tiêu đề, lọc, kiểm tra dữ liệu, định dạng có điều kiện, ghi chú, liên kết, sheet ẩn."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'TỔNG HỢP & <1>'
    ws.append(['BẢNG TỔNG HỢP'])
    ws.append(COT)
    ws.merge_cells('A1:E1')
    for i in range(3, 33):
        ws.cell(i, 1, i - 2)
        ws.cell(i, 2, f'1_{i}')
        if i % 3:
            ws.cell(i, 5, i * 1.25).number_format = '#,##0.0'
            ws.cell(i, 6, f'Chủ Giả {i}\ndòng hai').alignment = Alignment(wrap_text=True, vertical='top')
        if i % 4 == 0:
            ws.cell(i, 9, datetime.datetime(2026, 11, i % 28 + 1, 8, 30))
        if i % 5 == 0:
            o = ws.cell(i, 8, 'Tên Đúng')
            o.font, o.protection = Font(name='Arial', italic=True, color='FF0000FF'), Protection(locked=False)
            o.border = Border(left=Side('thin'), bottom=Side('double'))
            o.fill = PatternFill('solid', fgColor='00FF00')
        ws.cell(i, 13, 'ngoài tiêu đề')
    ws['G4'], ws['G5'], ws['G6'], ws['G7'], ws['G8'] = '=A4+1', 12.5, 7, True, '#N/A'
    ws['G9'] = datetime.date(2026, 11, 2)
    ws['B10'], ws['B11'], ws['B12'] = '  1_10 ', 'Tộ', 77
    ws['B13'], ws['B14'] = 1.5, datetime.datetime(2026, 11, 1)
    ws['B15'] = '=A15'
    ws['F16'].hyperlink = 'https://example.com/a?b=1&c=2'
    ws['H17'].comment = Comment('ghi chú ô', 'a')
    ws.auto_filter.ref = 'A2:K32'
    ws.freeze_panes = 'C3'
    ws.row_dimensions[4].hidden, ws.row_dimensions[5].height = True, 40
    ws.column_dimensions['F'].width = 55
    ws.conditional_formatting.add('K3:K32', CellIsRule(operator='equal', formula=['"Có"'], fill=PatternFill(bgColor='C6EFCE')))
    dv = DataValidation(type='list', formula1='_DANH_MUC!$A$1:$A$3', allow_blank=True)
    dv.add('K3:K32')
    ws.add_data_validation(dv)
    wb.create_sheet('không có cột mã').append(['STT', 'Tên chủ'])
    w1 = wb.create_sheet('Tiêu đề dòng 1')
    w1.append(['Mã tờ-thửa', 'Tên chủ', 'Tên chủ'])          # cột trùng tên: cột sau
    w1.append(['1_3', 'a', 'b'])
    w3 = wb.create_sheet('Tiêu đề dòng 3')
    w3['A3'], w3['C3'] = 'Mã tờ-thửa', 'Ghi chú'
    w3['A4'], w3['A9'] = '1_3', '1_4'
    w3.sheet_properties.tabColor = 'FFAA00'
    w4 = wb.create_sheet('Tiêu đề dòng 4')                    # ngoài ba dòng đầu: không phủ
    w4['A4'], w4['A5'] = 'Mã tờ-thửa', '1_3'
    an = wb.create_sheet('_DANH_MUC')
    an.sheet_state = 'hidden'
    an.append(['Có'])
    return _bytes(wb)


def _quy_chu():
    def d(**k):
        return {t.replace('_', ' '): v for t, v in k.items()} | {'Thời điểm': '2026-11-21 09:00:00'}
    can = {'1_3': d(Tên_chủ='Chủ Mới', Ghi_chú='=A1+1', Thông_tin_chủ=''),
           '1_4': d(Ghi_chú='=A4+1'),                          # trùng công thức: giữ công thức
           '1_5': d(Ghi_chú='12.5', Tên_chủ='#N/A', Thông_tin_chủ='  Chủ Giả 5\ndòng hai  '),
           '1_6': d(Ghi_chú='7'), '1_7': d(Ghi_chú='True'), '1_8': d(Ghi_chú='#N/A'), '1_9': d(Ghi_chú='đã gặp'),
           '1_10': d(Tên_chủ='<b>&"\'</b>\r\n\tcách'), 'Tộ': d(Ghi_chú='NFC'), '77': d(Tên_chủ='số'), '1.5': d(Tên_chủ='số lẻ'),
           '=A15': d(Tên_chủ='công thức'), '1_15': d(Tên_chủ='Tên Đúng'), '1_20': d(Tên_chủ='Tên Đúng', Ghi_chú=None),
           '1_16': d(Thông_tin_chủ='=', Ghi_chú='x' * 40000), '1_17': d(Tên_chủ=''), '1_18': {}, '9_9': d(Tên_chủ='không thấy'),
           '9_8': {'Tên chủ': 5, 'Ghi chú': 2.0, 'Thông tin chủ': False}}
    ngoai = {'5_5': d(Tên_chủ='#REF!', Ghi_chú='=1'), ' 10_1 ': d(), '2_1': {}}
    ho_so = {'1_3': 'AB 100001; DK 2', '1_5': '', '1_6': '=HS', '1_21': '#N/A', '1_32': 'Z ', '7_7': '', 'Tộ': 'hs', '77': None}
    return {'can': can, 'ngoai': ngoai, 'ho_so': ho_so}


def test_rust_trung_python_moi_nhanh(rust):
    b = _file_day_du()
    rs = _trung(rust, b, _quy_chu())
    wb = openpyxl.load_workbook(io.BytesIO(rs))
    ws = wb.worksheets[0]
    # ô chưa có trong XML (cột không tên, ô trống) vẫn vàng tới hết cột tiêu đề, không quá
    assert [ws.cell(3, c).fill.fgColor.rgb for c in (3, 4, 9, 11, 12)] == ['00FFF2CC'] * 4 + ['00000000']
    assert ws['G3'].value == '=A1+1' and ws['G3'].data_type == 's' and ws['G4'].data_type == 'f'
    assert ws['H15'].font.color.rgb == '00C00000' and ws['H15'].border.bottom.style == 'double' and not ws['H15'].protection.locked
    assert wb.sheetnames[-1] == PLP.TAB_OWNER_ASSIGNMENT
    # đưa bản đã phủ vào lại (tab quy chủ cũ bị thay), không quy chủ nào
    _trung(rust, rs, _quy_chu())
    _trung(rust, rs, {'can': {}, 'ngoai': {}, 'ho_so': {}})


def test_rust_trung_python_chu_dau_cong_thuc(rust):
    """BM-9: quy chủ / mã hồ sơ bắt đầu bằng = + - @ — hai bản cùng ghi Ô CHỮ nguyên văn ở sheet lẫn tab quy chủ (với xlsx chỉ '=…'
    phải ép kiểu chữ, '+' '-' '@' vốn đã là chữ)."""
    dau = ['=1+1', '+84 912 345 678', '-x', '@SUM(A1)', '=HYPERLINK("http://vi-du.invalid","y")']
    luc = {'Thời điểm': '2026-11-28 09:00:00'}
    can = {'1_3': {'Tên chủ': dau[0], 'Ghi chú': dau[1], 'Thông tin chủ': dau[2]} | luc, '1_5': {'Tên chủ': dau[3], 'Ghi chú': dau[4]} | luc,
           '9_9': {'Tên chủ': dau[0], 'Ghi chú': dau[3]} | luc}
    ngoai = {'5_5': {'Tên chủ': dau[4], 'Ghi chú': dau[1], 'Thông tin chủ': dau[2]} | luc}
    b = _file_day_du()
    rs = _trung(rust, b, {'can': can, 'ngoai': ngoai, 'ho_so': {'1_3': dau[0], '1_6': dau[1], '1_9': dau[2], '1_10': dau[3]}})
    truoc = {(ws.title, o.coordinate) for ws in openpyxl.load_workbook(io.BytesIO(b)).worksheets for hang in ws.iter_rows() for o in hang if o.data_type == 'f'}
    wb = openpyxl.load_workbook(io.BytesIO(rs))
    thay = {ws.title: {o.value for hang in ws.iter_rows() for o in hang if o.value in dau and o.data_type == 's'} for ws in wb.worksheets}
    assert thay[wb.sheetnames[0]] == set(dau) and thay[PLP.TAB_OWNER_ASSIGNMENT] == set(dau)
    # không sinh ô công thức mới: chỉ còn công thức sẵn có của file
    assert {(ws.title, o.coordinate) for ws in wb.worksheets for hang in ws.iter_rows() for o in hang if o.data_type == 'f'} <= truoc


def test_rust_trung_python_tab_cu_o_giua(rust):
    """Tab quy chủ cũ nằm giữa: tên vùng theo sheet và sheet đang mở vẫn như openpyxl."""
    wb = openpyxl.load_workbook(io.BytesIO(_file_day_du()))
    wb.create_sheet(PLP.TAB_OWNER_ASSIGNMENT, 1).append(['cũ'])
    for i in (0, 1, 3):
        wb.worksheets[i].auto_filter.ref = 'A1:C5'
        wb.worksheets[i].print_title_rows = '1:2'
    for i in range(len(wb.sheetnames)):
        wb.active = i
        _trung(rust, _bytes(wb), _quy_chu())


def test_rust_trung_python_ngau_nhien(rust):
    rd = random.Random(20261122)
    gia = [None, '', ' ', 'Chủ', 'Chủ ', '=A1', 5, 5.0, 0.1, 123456.789, True, '#N/A', datetime.datetime(2026, 1, 2, 3, 4, 5), datetime.time(7, 0), 'a\nb']
    chac = 0
    for _ in range(40):
        wb = openpyxl.Workbook()
        for k in range(rd.randint(1, 3)):
            ws = wb.active if k == 0 else wb.create_sheet(f's{k}')
            dau = rd.randint(1, 3)
            cot = rd.sample(COT[1:], rd.randint(1, 9)) + ['Mã tờ-thửa']
            for j, t in enumerate(cot, rd.randint(1, 3)):
                ws.cell(dau, j, t)
            c_ma = cot.index('Mã tờ-thửa') + 1
            for i in range(dau + 1, dau + rd.randint(2, 15)):
                for j in range(1, 12):
                    if rd.random() < .5:
                        o = ws.cell(i, j, rd.choice(gia))
                        if rd.random() < .3:
                            o.font, o.number_format = Font(bold=True, name='Arial'), rd.choice(['0.00', '@', '#,##0 "m2"', 'dd/mm/yyyy'])
                ws.cell(i, c_ma, rd.choice(['1_1', '1_2', ' 1_3', 4, 5.5, None]))
        ma = ['1_1', '1_2', '1_3', '4', '5.5', '8_8']
        can = {m: {c: rd.choice(['', 'Chủ', 'mới', '=A1', 'a\nb', '#N/A', '12', '0.5', '123456.789', 'True']) for c in PLP.COLUMN_EDIT if rd.random() < .7}
               for m in rd.sample(ma, 3)}
        qc = {'can': can, 'ngoai': {'6_6': {'Tên chủ': 'ngoài'}}, 'ho_so': {m: rd.choice(['', 'HS 1']) for m in rd.sample(ma, 3)}}
        ma_thoat, _, _, loi = rust(_bytes(wb), qc)
        if ma_thoat and 'có thể là ngày' in loi:              # cố ý để bản Python làm
            continue
        chac += 1
        _trung(rust, _bytes(wb), qc)
    assert chac >= 25


def test_rust_loi_thi_thoat_1_khong_ra_file(rust):
    """Chỗ Python hỏng, hay Rust không chắc làm trùng openpyxl (ô gộp ở dòng phải sửa, số có thể là ngày) → lỗi, để _phu lùi về Python."""
    qc = {'can': {'1_3': {'Ghi chú': 'bí mật'}}, 'ngoai': {}, 'ho_so': {}}
    ws = (wb := openpyxl.Workbook()).active
    ws.append(['Mã tờ-thửa', 'Ghi chú', 'x'])
    ws.append(['1_3', 'a', 'b'])
    tot = _bytes(wb)
    ws.merge_cells('B2:C2')
    for b, q in [(b'khong phai xlsx', qc), (_bytes(wb), qc), (tot, {**qc, 'can': {'': {}}}), (tot, {**qc, 'can': {'1_3': {'Ghi chú': 'a\x07'}}}),
                 (tot, {**qc, 'ngoai': {'1_3': {'Ghi chú': 'khác'}}}), (tot, {**qc, 'can': [1]})]:
        ma, ra, in_ra, loi = rust(b, q)
        assert (ma, ra, in_ra) == (1, None, '') and loi.startswith('banin-phu-phan-loai: ') and 'bí mật' not in loi
    assert rust(tot, qc)[0] == 0
    assert subprocess.run([_nhi_phan()], capture_output=True, timeout=60).returncode == 1


def test_bo_so_file_co_bang_khong_calcpr():
    """so_xlsx không hỏng với sheet có bảng (TableList.items() là (tên, vùng)) hay file không có <calcPr> (wb.calculation = None)."""
    from openpyxl.worksheet.table import Table
    wb = openpyxl.Workbook()
    wb.active.append(['a', 'b'])
    wb.active.add_table(Table(displayName='Bang1', ref='A1:B2'))
    goc = _bytes(wb)
    assert so_xlsx.number_of(io.BytesIO(goc), io.BytesIO(goc)) == []
    wb.calculation = None
    assert so_xlsx.number_of(io.BytesIO(goc), io.BytesIO(_bytes(wb))) == ['tính lại khi mở']


def test_bo_so_bat_duoc_lech():
    goc = _file_day_du()
    assert so_xlsx.number_of(io.BytesIO(goc), io.BytesIO(goc)) == []

    def lech(sua):
        wb = openpyxl.load_workbook(io.BytesIO(goc))
        sua(wb, wb.worksheets[0])
        return so_xlsx.number_of(io.BytesIO(goc), io.BytesIO(_bytes(wb)))

    def o(ten, thuoc_tinh, v):
        return lambda wb, ws: setattr(ws[ten], thuoc_tinh, v)
    t = 'TỔNG HỢP & <1>'
    assert lech(o('A3', 'value', '1')) == [f'{t}!A3: giá trị']
    assert lech(o('G4', 'data_type', 's')) == [f'{t}!G4: giá trị']
    assert lech(o('C3', 'fill', PLP.ABSENT_SHEET)) == [f'{t}!C3: fill']
    assert lech(o('E4', 'number_format', '0')) == [f'{t}!E4: number_format']
    assert lech(o('A3', 'font', PLP.OWNER_ASSIGNMENT_FONT)) == [f'{t}!A3: font']
    assert lech(lambda wb, ws: setattr(ws.column_dimensions['F'], 'width', 10)) == [f'{t}: cột']
    assert lech(lambda wb, ws: setattr(ws, 'freeze_panes', 'A2'))
    assert lech(lambda wb, ws: ws.unmerge_cells('A1:E1')) and lech(lambda wb, ws: setattr(ws.auto_filter, 'ref', 'A2:B3'))
    assert lech(lambda wb, ws: setattr(ws.data_validations.dataValidation[0], 'formula1', '"a"')) == [f'{t}: kiểm tra dữ liệu']
    assert lech(lambda wb, ws: wb.remove(wb['_DANH_MUC'])) == ['danh sách sheet']


# ------------------------------------------------------------------------------------------------------------ _phu
class _Kho:
    def __init__(self, f):
        self.f = f

    def open_file(self, sha256):
        return self.f


@pytest.fixture
def chay_phu(tmp_path, monkeypatch):
    """Hàm (giá trị TRUNG_TAM_PHU_RUST) → (bytes _phu trả, [tên chương trình đã gọi])."""
    f = tmp_path / 'kho.xlsx'
    f.write_bytes(_file_day_du())
    goi, that = [], subprocess.run

    def ghi(lenh, **kw):
        goi.append(lenh[0] if '-m' not in lenh else 'python')
        return that(lenh, **kw)
    monkeypatch.setattr(PLS.subprocess, 'run', ghi)
    monkeypatch.setattr(PLS, 'OVERLAY_RUST', str(tmp_path / 'khong_co'))

    def chay(bien):
        if bien is None:
            monkeypatch.delenv('TRUNG_TAM_PHU_RUST', raising=False)
        else:
            monkeypatch.setenv('TRUNG_TAM_PHU_RUST', str(bien))
        goi.clear()
        qc = _quy_chu()
        return PLS._overlay(_Kho(f), 'x', qc['can'], qc['ngoai'], qc['ho_so']), list(goi)
    return chay


def _co_tab(b):
    return openpyxl.load_workbook(io.BytesIO(b)).sheetnames[-1] == PLP.TAB_OWNER_ASSIGNMENT


def test_phu_lui_ve_python(chay_phu, tmp_path, monkeypatch, caplog):
    # nhị phân thiếu / đã tắt: Python, không cảnh báo
    for bien in (None, '', '0', tmp_path / 'khong_co_that'):
        b, goi = chay_phu(bien)
        assert goi == ['python'] and _co_tab(b)
    assert not caplog.records
    # nhị phân thoát mã lỗi (python chạy file xlsx), không phải chương trình (file chữ)
    rac = tmp_path / 'rac.bin'           # không đặt .exe: Windows coi file chữ đuôi .exe là chương trình 16-bit và bật hộp thoại trên máy chạy CI
    rac.write_text('không phải chương trình', encoding='utf-8')
    for bien in (sys.executable, rac):
        caplog.clear()
        b, goi = chay_phu(bien)
        assert goi == [str(bien), 'python'] and _co_tab(b)
        assert [r.levelname for r in caplog.records] == ['WARNING'] and 'dùng bản Python' in caplog.text
    # treo quá hạn; thoát 0 mà không ra file / ra file hỏng
    that = PLS.subprocess.run

    def gia(lam):
        def run(lenh, **kw):
            return that(lenh, **kw) if '-m' in lenh else lam(lenh)
        return run

    def treo(lenh):
        raise subprocess.TimeoutExpired(lenh, 1)

    def khong_ra(lenh):
        return subprocess.CompletedProcess(lenh, 0, '{}', '')

    def ra_hong(lenh):
        Path(lenh[-1]).write_bytes(b'PK cut')
        return khong_ra(lenh)
    for lam in (treo, khong_ra, ra_hong):
        caplog.clear()
        monkeypatch.setattr(PLS.subprocess, 'run', gia(lam))
        b, _ = chay_phu(sys.executable)
        assert _co_tab(b) and 'dùng bản Python' in caplog.text


def test_phu_dung_rust_khi_co(chay_phu, monkeypatch):
    f = _nhi_phan()
    if not f:
        pytest.skip('chưa dựng nhị phân banin-phu-phan-loai (cargo build --release trong rust/)')
    b, goi = chay_phu(f)
    assert goi == [f]
    monkeypatch.setattr(PLS, 'OVERLAY_RUST', f)                  # chỗ dua_len.py --rust đặt
    assert chay_phu(None)[1] == [f]
    b_py, goi = chay_phu('0')
    assert goi == ['python'] and so_xlsx.number_of(io.BytesIO(b), io.BytesIO(b_py)) == []


# ------------------------------------------------------------------------------------------------------------ đưa lên máy chủ
def _nap(ten):
    spec = importlib.util.spec_from_file_location(f'{ten}_thu', GOC / 'trung_tam' / 'trien_khai' / f'{ten}.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_dua_len_kem_nhi_phan_rust(tmp_path, monkeypatch, capsys):
    """--rust: chép nhị phân sang, đặt vào bản mới, đưa sha256 cho cap_nhat.sh kiểm. Không có cờ: cap_nhat.sh không nhận sha256, máy chủ giữ
    nhị phân cũ."""
    dl = _nap('dua_len')
    lenh = []

    def chay(ds, **kw):
        lenh.append(ds)
        if ds[0] == 'git' and 'archive' in ds:
            Path(ds[ds.index('-o') + 1]).write_bytes(b'x')
        return subprocess.CompletedProcess(ds, 0, 'abc1234\n', '')
    monkeypatch.setattr(dl, 'run', chay)
    f = tmp_path / 'np'
    f.write_bytes(b'nhi phan')
    chung = ['ubuntu@may', '--khoa', 'k', '--cai-dat', 'a.vn']
    dl.main(chung)
    assert len([c for c in lenh if c[0] == 'scp']) == 1 and lenh[-1][-1].endswith('cap_nhat.sh abc1234')
    lenh.clear()
    dl.main([*chung, '--rust', str(f)])
    assert [c[-2:] for c in lenh if c[0] == 'scp'][-1] == [str(f), 'ubuntu@may:/tmp/banin-phu-phan-loai']
    assert 'sudo install -D -m 755 /tmp/banin-phu-phan-loai /opt/banin/moi/rust/banin-phu-phan-loai' in lenh[-1][-1]
    assert lenh[-1][-1].endswith(f'cap_nhat.sh abc1234 {hashlib.sha256(b"nhi phan").hexdigest()}')
    for sai in ([*chung, '--rust', str(tmp_path / 'khong_co')], [*chung, '--chi-van-hanh', '--rust', str(f)]):
        with pytest.raises(SystemExit):
            dl.main(sai)
    assert '--rust' in capsys.readouterr().err


def test_chay_thu_truoc_khi_bat(capsys):
    tr = _nap('thu_rust')
    assert tr.main([sys.executable]) == 1 and 'thoát mã' in capsys.readouterr().out
    assert tr.main(['khong_co_chuong_trinh_nay']) == 1 and 'không chạy được' in capsys.readouterr().out
    f = _nhi_phan()
    if f:
        assert tr.main([f]) == 0
