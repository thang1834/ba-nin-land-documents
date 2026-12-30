"""Kiểm bộ so hai lệnh (tests/so_buoc/README.md): mỗi loại lệch cố ý phải bị bắt, hai file / cây / log giống nhau thì 0 lệch, Python so
Python 0 lệch trên vài ca nhanh. Đặt BANIN_LENH_RUST_TEP (nhị phân banin) thì so thêm mọi ca Python với Rust; SO_BUOC_DAI=1 thì chạy mọi ca
Python với Python (khoảng nửa giờ, có LibreOffice thật)."""

import json
import os
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as Anh
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.worksheet.datavalidation import DataValidation

import ca_buoc
import du_lieu_gia
import so_hai_lenh as S
import so_tep as ST
from trung_tam import so_xlsx as SX

LUC = datetime(2026, 11, 23, 10, 20, 30)
K = ST.khung(LUC, LUC + timedelta(seconds=5))


# ---------------------------------------------------------------- xlsx: chèn từng loại lệch
def _mau(p):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'A'
    for r in range(1, 6):
        for c in range(1, 5):
            ws.cell(r, c).value = r * c
    ws['A1'], ws['B2'], ws['C3'], ws['D4'] = 'chữ', '=A2+1', datetime(2026, 1, 2), 1.5
    ws['A1'].font, ws['A1'].fill = Font(name='Arial', bold=True), PatternFill('solid', fgColor='FFF2CC')
    ws['A1'].border, ws['A1'].alignment = Border(left=Side(style='thin')), Alignment(wrap_text=True)
    ws['A2'].comment = Comment('gc', 'T')
    ws['A3'].hyperlink = 'https://vidu.vn'
    ws.merge_cells('A7:B7')
    dv = DataValidation(type='list', formula1='"x,y"')
    dv.add('D1:D9')
    ws.add_data_validation(dv)
    ws.conditional_formatting.add('A1:A9', CellIsRule(operator='equal', formula=['1'], fill=PatternFill('solid', bgColor='C6EFCE')))
    ws.freeze_panes, ws.auto_filter.ref = 'B2', 'A1:D5'
    ws.column_dimensions['A'].width, ws.row_dimensions[2].height = 20, 30
    wb.create_sheet('B')['A1'] = 1
    wb.save(p)
    return p


def _dat(o, v, attr='value'):
    return lambda wb: setattr(wb['A'][o], attr, v)


def _cf(wb):
    wb['A'].conditional_formatting.add('B1:B9', CellIsRule(operator='equal', formula=['2']))


def _dv(wb):
    wb['A'].data_validations.dataValidation[0].formula1 = '"x,z"'


def _anh(wb):
    from PIL import Image
    Image.new('RGB', (4, 4)).save('anh_thu.png')
    wb['A'].add_image(Anh('anh_thu.png'), 'C9')


LOI_XLSX = {
    'ô: giá trị': _dat('A5', 999), 'ô: kiểu giá trị': _dat('D1', '4'), 'ô: công thức': _dat('B2', '=A2+2'),
    'ô: font': _dat('A2', Font(name='Arial'), 'font'), 'ô: fill': _dat('A2', PatternFill('solid', fgColor='FF0000'), 'fill'),
    'ô: border': _dat('A2', Border(top=Side(style='thick')), 'border'), 'ô: alignment': _dat('A2', Alignment(horizontal='center'), 'alignment'),
    'ô: number_format': _dat('C3', 'dd/mm/yyyy', 'number_format'), 'ô: protection': _dat('A2', Protection(locked=False), 'protection'),
    'ô: ghi chú': _dat('A2', Comment('khác', 'T'), 'comment'), 'ô: liên kết': _dat('A3', 'https://khac.vn', 'hyperlink'),
    'xlsx: cột': lambda wb: setattr(wb['A'].column_dimensions['A'], 'width', 21), 'xlsx: dòng': lambda wb: setattr(wb['A'].row_dimensions[2], 'height', 31),
    'xlsx: vùng gộp': lambda wb: wb['A'].merge_cells('C7:D7'), 'xlsx: kiểm tra dữ liệu': _dv, 'xlsx: định dạng có điều kiện': _cf,
    'xlsx: cố định': lambda wb: setattr(wb['A'], 'freeze_panes', 'C3'), 'xlsx: lọc': lambda wb: setattr(wb['A'].auto_filter, 'ref', 'A1:C5'),
    'xlsx: trạng thái': lambda wb: setattr(wb['B'], 'sheet_state', 'hidden'), 'xlsx: danh sách sheet': lambda wb: wb.create_sheet('C'),
    'xlsx: in': lambda wb: setattr(wb['A'].page_setup, 'orientation', 'landscape'), 'xlsx: khóa sheet': lambda wb: setattr(wb['A'].protection, 'sheet', True),
    'xlsx: đầu / chân trang': lambda wb: setattr(wb['A'].oddFooter.center, 'text', 'trang'), 'xlsx: tính lại khi mở': lambda wb: setattr(wb.calculation, 'fullCalcOnLoad', False),
    'xlsx: sheet đang mở': lambda wb: setattr(wb, 'active', 1), 'xlsx: ảnh': _anh, 'xlsx: khung nhìn': lambda wb: setattr(wb['A'].sheet_view, 'zoomScale', 80),
}


@pytest.mark.parametrize('loai', LOI_XLSX)
def test_xlsx_bat_tung_loai_lech(tmp_path, monkeypatch, loai):
    monkeypatch.chdir(tmp_path)
    a, b = _mau(tmp_path / 'a.xlsx'), tmp_path / 'b.xlsx'
    wb = openpyxl.load_workbook(a)
    LOI_XLSX[loai](wb)
    wb.save(b)
    ds = ST.file_count(a, b, K, K, 'f.xlsx')
    assert loai in {x.loai for x in ds}, ds
    assert ST.so_xlsx(b, b) == [] and ST.so_xlsx(a, a) == []
    co_them = loai in ('xlsx: đầu / chân trang', 'xlsx: ảnh')               # phần so_xlsx chưa so
    assert bool(SX.number_of(a, b)) != co_them


def test_xlsx_giong_nhau_sau_khi_ghi_lai(tmp_path):
    """Ghi lại bằng openpyxl (byte khác) vẫn 0 lệch; ô giờ chạy được che, giờ khác thì không."""
    a = _mau(tmp_path / 'a.xlsx')
    wb = openpyxl.load_workbook(a)
    wb.save(tmp_path / 'b.xlsx')
    assert a.read_bytes() != (tmp_path / 'b.xlsx').read_bytes() and ST.file_count(a, tmp_path / 'b.xlsx') == []
    for v1, v2, n in (('lúc 2026-11-23T10:20:31', 'lúc 2026-11-23T10:20:33', 0), ('lúc 2026-11-23T10:20:31', 'lúc 2026-11-20T10:20:33', 1),
                      (LUC, LUC + timedelta(seconds=3), 0), (LUC, LUC + timedelta(days=1), 1)):
        for f, v in (('c.xlsx', v1), ('d.xlsx', v2)):
            wb['A']['A5'] = v
            wb.save(tmp_path / f)
        assert len(ST.file_count(tmp_path / 'c.xlsx', tmp_path / 'd.xlsx', K, K)) == n, (v1, v2)
    (tmp_path / 'e.xlsx').write_bytes(b'hong')
    assert [x.loai for x in ST.file_count(a, tmp_path / 'e.xlsx')] == ['xlsx: không mở được']


# ---------------------------------------------------------------- JSON, docx, file khác
def test_json_tung_byte(tmp_path):
    goc = {'luc': '2026-11-23T10:20:31', 'a': [1, {'b': 'x'}], 'c': None}

    def so(b, **kw):
        (tmp_path / 'a.json').write_text(json.dumps(goc, ensure_ascii=False, indent=1), encoding='utf-8')
        (tmp_path / 'b.json').write_text(json.dumps(b, ensure_ascii=False, **({'indent': 1} | kw)), encoding='utf-8')
        return [x.loai for x in ST.file_count(tmp_path / 'a.json', tmp_path / 'b.json', K, K, 'b.json')]
    assert so(goc) == [] and so({**goc, 'luc': '2026-11-23T10:20:32'}) == []
    assert so({**goc, 'luc': '2026-11-22T10:20:32'}) == ['JSON: giá trị'] and so({**goc, 'c': 1}) == ['JSON: kiểu']
    assert so({**goc, 'a': [1, {'b': 'y'}]}) == ['JSON: giá trị'] and so({**goc, 'a': [1]}) == ['JSON: số phần tử']
    assert so({k: goc[k] for k in ('luc', 'a')}) == ['JSON: thiếu khóa'] and so({**goc, 'd': 1}) == ['JSON: thừa khóa']
    assert so({k: goc[k] for k in ('a', 'luc', 'c')}) == ['JSON: thứ tự khóa'] and so(goc, indent=2) == ['JSON: cách viết']
    (tmp_path / 'b.json').write_text('{', encoding='utf-8')
    assert [x.loai for x in ST.file_count(tmp_path / 'a.json', tmp_path / 'b.json')] == ['JSON: không đọc được']


def test_docx_tung_phan(tmp_path):
    def goi(ten, **phan):
        with zipfile.ZipFile(tmp_path / ten, 'w') as z:
            for k, v in phan.items():
                z.writestr(k.replace('__', '/').replace('_x', '.xml').replace('_png', '.png'), v)
        return tmp_path / ten

    def so(**phan):
        return [x.loai for x in ST.file_count(goi('a.docx', word__d_x='<r a="1" b="2"><t>x</t></r>', m_png=b'1'), goi('b.docx', **phan))]
    assert so(m_png=b'1', word__d_x='<r b="2"  a="1"><t>x</t></r>') == []                  # chỉ khác cách viết XML, thứ tự phần
    assert so(word__d_x='<r a="1" b="2"><t>y</t></r>', m_png=b'1') == ['docx: phần khác']
    assert so(word__d_x='<r a="1" b="2"><t>x</t></r>', m_png=b'2') == ['docx: phần khác']
    assert so(word__d_x='<r a="1" b="2"><t>x</t></r>') == ['docx: thiếu phần']


def test_cay_file(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    for d in (a, b):
        (d / 'data' / '_he_thong' / 'libreoffice' / f'p{d.name}').mkdir(parents=True)
        (d / 'x').mkdir()
        (d / 'x' / 'f.bin').write_bytes(b'1')
        (d / 'x' / 'BC_23-11-2026_10h20.txt').write_bytes('lúc 23/11/2026 10:20\r\ndòng'.encode())
        (d / f'so_20261123_10203{1 if d == a else 2}_000001.log').write_text('--- 2026-11-23 10:20:31', encoding='utf-8')
    assert ST.so_cay(a, b, K, K) == ([], 3)
    (b / 'x' / 'f.bin').write_bytes(b'2')
    (b / 'x' / 'BC_23-11-2026_10h20.txt').write_bytes('lúc 23/11/2026 10:20\ndòng khác'.encode())
    (b / 'them').mkdir()
    (a / 'mat.txt').write_text('1')
    assert sorted(x.loai for x in ST.so_cay(a, b, K, K)[0]) == ['byte khác', 'cây: thiếu', 'cây: thừa', 'file chữ: dòng khác']
    shutil.move(b / 'so_20261123_102032_000001.log', b / 'so_20261122_102032_000001.log')          # giờ không thuộc lượt chạy
    assert {'cây: thiếu', 'cây: thừa'} <= {x.loai for x in ST.so_cay(a, b, K, K)[0]}


# ---------------------------------------------------------------- log, mã thoát
def _kq(ma=(0,), ra='một\nhai\nba\n', loi='', goc=None):
    return S.KetQua(list(ma), ra.encode(), loi.encode(), LUC, LUC + timedelta(seconds=3), 1.0, goc)


@pytest.mark.parametrize('doi, loai', [
    ({}, None), ({'ra': 'một\r\nhai\r\nba\r\n'}, None), ({'ma': (1,)}, 'mã thoát'), ({'ra': 'một\nhai khác\nba\n'}, 'stdout: dòng khác'),
    ({'ra': 'một\nba\n'}, 'stdout: thiếu dòng'), ({'ra': 'một\nhai\nhai rưỡi\nba\n'}, 'stdout: thừa dòng'), ({'ra': 'hai\nmột\nba\n'}, 'stdout: thừa dòng'),
    ({'loi': '✗ lỗi'}, 'stderr: thừa dòng')])
def test_log_va_ma_thoat(tmp_path, doi, loai):
    ds = S.so_ket_qua(_kq(goc=tmp_path), _kq(goc=tmp_path, **doi)).lech
    assert ([x.loai for x in ds] == [] if loai is None else loai in [x.loai for x in ds]), ds


def test_che_gio_va_loi_python(tmp_path):
    a = _kq(ra='Ghi BC_23-11-2026_10h20.xlsx\n   · LibreOffice chuyển xong sau 3 s', goc=tmp_path)
    assert not S.so_ket_qua(a, _kq(ra='Ghi BC_23-11-2026_10h20.xlsx\n   · LibreOffice chuyển xong sau 12 s', goc=tmp_path)).lech
    assert S.so_ket_qua(a, _kq(ra='Ghi BC_22-11-2026_10h20.xlsx\n   · LibreOffice chuyển xong sau 3 s', goc=tmp_path)).lech
    # argparse: chỉ câu sau "error:"; cảnh báo thư viện bỏ; traceback: bản kia chỉ cần cùng mã thoát
    py = _kq((2,), loi='C:\\x.py:3: UserWarning: ext\n  warn(msg)\nusage: 1_x.py [-h]\n               [--a A]\n1_x.py: error: cần --moi\n', goc=tmp_path)
    assert not S.so_ket_qua(py, _kq((2,), loi='error: cần --moi\n', goc=tmp_path)).lech
    assert S.so_ket_qua(py, _kq((2,), loi='error: cần --khac\n', goc=tmp_path)).lech
    vo = _kq((1,), loi='Traceback (most recent call last):\n  File "x"\nKeyError: 1\n', goc=tmp_path)
    assert not S.so_ket_qua(vo, _kq((1,), loi='lỗi: bất kỳ', goc=tmp_path)).lech and S.so_ket_qua(vo, _kq((0,), goc=tmp_path)).lech
    # chi tiết lỗi của thư viện Python trong câu: mặc định so, noi_loi thì bỏ
    x, y = (_kq((1,), loi=f'✗ Không đọc được a.json (JSONDecodeError: {t}) — sửa', goc=tmp_path) for t in ('Expecting value: line 1 (char 0)', 'EOF'))
    assert S.so_ket_qua(x, y).lech and not S.so_ket_qua(x, y, noi_loi=True).lech
    # giờ Việt Nam (+07) trên máy UTC vẫn che; lệch thêm 1 giờ nữa thì so như dữ liệu (Kiểm #789)
    assert ST.che_gio('2026-11-23T17:20:32', K) == '<GIO>' and ST.che_gio('2026-11-23T18:20:32', K) == '2026-11-23T18:20:32'


def test_kin_khong_lo_gia_tri(tmp_path):
    a = _mau(tmp_path / 'a.xlsx')
    wb = openpyxl.load_workbook(a)
    wb['A']['A5'] = 'HỌ TÊN THẬT'
    wb.save(tmp_path / 'b.xlsx')
    ds = ST.file_count(a, tmp_path / 'b.xlsx', ten='data/x/dot/ocr_a/ho_so/AA 123456/AA 123456.xlsx') + [
        ST.Lech('stdout: dòng khác', 'dòng 3', 'HỌ TÊN THẬT', 'b'), ST.Lech('JSON: giá trị', 'k.json.ho_so.AA 123456.dau', '1', '2'),
        ST.Lech('cây: thiếu', 'data/x/ho_so/AA 123456/001080000001.pdf', 'x', None)]
    ra = []
    ST.in_lech(ds, kin=True, ra=ra.append)
    chu = '\n'.join(ra)
    assert 'HỌ TÊN' not in chu and '123456' not in chu and '001080000001' not in chu and '!A5' in chu and 'dòng 3' in chu
    assert all(x.a is None and x.b is None for x in ST.bo_gia_tri(ds))
    ra.clear()
    ST.in_lech(ds, ra=ra.append)
    assert 'HỌ TÊN THẬT' in '\n'.join(ra)


# ---------------------------------------------------------------- chạy thật hai lượt
@pytest.fixture(scope='module')
def bo():
    """Cây giả rút gọn: đủ cho các ca dưới."""
    with S.BoSo(du_lieu_gia.dung_nho) as b:
        yield b


def _ca(ten):
    return next(c for c in ca_buoc.CA if c.ten == ten)


def test_python_so_python_va_loi_chen_vao(bo):
    """Bước 2, hai lượt Python khác hạt giống băm: 0 lệch; sửa lượt B (một ô, một kiểu, mất / thêm file, một dòng log, mã thoát) thì từng
    loại bị bắt."""
    kq = bo.so(_ca('b2_cap_nhat'), lenh_b=S.lenh_py)
    assert kq.lech == [] and kq.file_count > 5 and kq.a.ma == [0], kq.lech[:5]
    b = kq.b
    so = b.goc / 'data/tinh_gia/xa_thu/theo_doi/THEO_DOI_GCN.xlsx'
    wb = openpyxl.load_workbook(so)
    wb['THEO DÕI']['K3'] = 'sửa'
    wb['THEO DÕI']['K4'].font = Font(bold=True, name='Arial')
    wb.save(so)
    (so.parent / 'thua.txt').write_text('x')
    next((so.parent / 'sao_luu').glob('*.xlsx')).unlink()
    b.ra = b.ra.replace('HOÀN THÀNH'.encode(), 'DONE'.encode())
    b.ma = [3]
    assert {x.loai for x in S.so_ket_qua(kq.a, b).lech} == {'mã thoát', 'stdout: dòng khác', 'ô: giá trị', 'ô: font', 'cây: thừa', 'cây: thiếu'}


@pytest.mark.parametrize('ten', ['b5_chi_cap_nhat_so_con_chua', 'ngay_tom_tat_hong'])
def test_python_so_python(bo, ten):
    kq = bo.so(_ca(ten), lenh_b=S.lenh_py)
    assert kq.lech == [] and kq.a.ma == [0], (kq.a.ma, kq.a.loi[-300:], kq.lech[:5])


def test_ten_ca_khong_trung_va_dung_duong():
    ten = [c.ten for c in ca_buoc.CA]
    assert len(set(ten)) == len(ten) and {c.buoc for c in ca_buoc.CA} == set(ca_buoc.BUOC)
    for c in ca_buoc.CA:
        assert all(b in ca_buoc.BUOC for b, _ in c.lenh), c.ten
    assert all(not (c.khoa and Path(c.khoa).is_absolute()) for c in ca_buoc.CA)
    assert du_lieu_gia.XA in {c.dia_ban for c in ca_buoc.CA}


def _het(ds, lenh_b):
    """Mọi ca của ds → {tên ca lệch: vài chỗ lệch đầu}."""
    with S.BoSo(ca_buoc.dung) as b:
        kq = {ca.ten: b.so(ca, lenh_b=lenh_b).lech for ca in ds}
    return {t: x[:3] for t, x in kq.items() if x}


@pytest.mark.skipif(not os.environ.get('SO_BUOC_DAI'), reason='ca dài: đặt SO_BUOC_DAI=1 (Python so Python mọi ca, có LibreOffice thật)')
def test_dai_python_so_python_moi_ca():
    assert _het(ca_buoc.chon(), S.lenh_py) == {}


SO_PHAN_RUST = 8       # PC-5 (29/11/2026): ~330 ca, gộp một ca thì 28 phút trên máy chính — chia 8 phần, mỗi phần một nhóm khi chạy song song


@pytest.mark.skipif(not os.environ.get(S.BIEN_RUST), reason=f'chưa có nhị phân Rust: đặt {S.BIEN_RUST} (và BANIN_SO_BUOC=1,2,… nếu mới xong vài bước)')
@pytest.mark.parametrize('phan', [pytest.param(i, marks=pytest.mark.xdist_group(f'so_buoc_rust_{i}')) for i in range(SO_PHAN_RUST)])
def test_rust_trung_python(phan):
    buoc = [x for x in os.environ.get('BANIN_SO_BUOC', '').split(',') if x] or None
    assert _het(ca_buoc.chon(buoc, nhanh=not os.environ.get('SO_BUOC_DAI'))[phan::SO_PHAN_RUST], S.lenh_rust) == {}


def test_excel_com_loi_thu_lai_mot_lan_khoi_phuc_file(tmp_path, monkeypatch):
    """Kiểm #729/#730: tiến trình con Excel COM thoát lỗi (RuntimeError) hay quá hạn (TimeoutError,
    đã giết cả cây) ở 4 phần test_rust_trung_python — excel() thử lại tối đa 3 lần nữa, file khôi
    phục nguyên trạng trước mỗi lượt thử lại; lỗi mọi lượt mới ném kèm lỗi các lượt đầu."""
    import ca_kiem_cheo_b5 as B5
    monkeypatch.setattr('time.sleep', lambda _: None)       # giãn cách thử lại không chờ thật trong test
    (tmp_path / 'so.xlsx').write_bytes(b'goc')
    lan = []

    def hong(db, ten, viec, han):
        lan.append((db / ten).read_bytes())
        (db / ten).write_bytes(b'da sua do')
        raise RuntimeError(f'loi {len(lan)}')
    monkeypatch.setattr(B5, '_excel_mot_luot', hong)
    with pytest.raises(RuntimeError, match=r'(?s)loi 4.*loi 1.*loi 2.*loi 3'):
        B5.excel('so.xlsx', ('them', 'Ghi chú'))(tmp_path)
    assert lan == [b'goc', b'goc', b'goc', b'goc']          # lượt thử lại thấy file nguyên trạng, không áp việc hai lần

    lan.clear()
    def hong_roi_xong(db, ten, viec, han):
        lan.append(1)
        if len(lan) == 1:
            raise RuntimeError('loi 1')
    monkeypatch.setattr(B5, '_excel_mot_luot', hong_roi_xong)
    B5.excel('so.xlsx', ('luu',))(tmp_path)
    assert len(lan) == 2

    lan.clear()
    def qua_han(db, ten, viec, han):
        lan.append(1)
        raise TimeoutError('qua han')
    monkeypatch.setattr(B5, '_excel_mot_luot', qua_han)
    with pytest.raises(TimeoutError):
        B5.excel('so.xlsx', ('luu',))(tmp_path)
    assert len(lan) == 4   # TimeoutError cũng thử lại đủ 4 lượt như RuntimeError (Kiểm #731)


def test_excel_com_con_doc_yeu_cau_utf8_ten_sheet_tieng_viet():
    """Subset #734 phần [0]/[1]/[6]: cha ghi JSON UTF-8, con không -X utf8 đọc stdin theo locale
    Windows → tên sheet mojibake → Worksheets(tên) DISP_E_BADINDEX tất định. Con phải tự giải mã
    byte stdin là UTF-8 (và cha gửi JSON ASCII thuần) để tên sheet nguyên vẹn bất kể locale."""
    import excel_com_con as EC
    yeu_cau = {'tep': 'C:/tmp/bao_cao.xlsx', 'tep_pid': 'C:/tmp/excel.pid',
               'viec': [['o', 'THEO DÕI', 'Z3', 'ghi tay'], ['o', 'An Phú', 'H8', 1],
                        ['xoa', 'Đông Hải'], ['them', 'Biểu đồ của tôi']]}
    for ascii_thuan in (True, False):   # cha gửi ASCII thuần; byte UTF-8 thô cũng phải đọc đúng
        du_lieu = json.dumps(yeu_cau, ensure_ascii=ascii_thuan).encode('utf-8')
        assert EC.doc_yeu_cau(du_lieu) == yeu_cau
