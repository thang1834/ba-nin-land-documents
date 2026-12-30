"""Bộ ca Bước 2 (dữ liệu bịa): dựng đầu vào ngẫu nhiên có cấu trúc, gọi ĐÚNG hàm của scripts/2_gcn_tracker.py, trả [tên, tham số JSON]
và kết quả JSON theo cùng dạng với crates/buoc_2/src/cua.rs. Dùng chung cho sinh_ca.py (ca cố định → *.json) và so_ngau_nhien.py.

Đầu vào đọc file (read_source, read_existing, main): dựng file xlsx thật bằng openpyxl, bản Python đọc file đó; tham số cho bản Rust là
bảng ô đọc lại bằng openpyxl như pandas đọc (read_only, data_only; ô lỗi → {"$loi"}). Sổ cho danh_dau_bang đọc lại bằng load_workbook.
"""

import contextlib
import datetime as dt
import importlib
import io
import math
import sys
import tempfile
import unicodedata
import warnings
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

GOC = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(GOC / 'scripts'))
T = importlib.import_module('2_gcn_tracker')
warnings.simplefilter('ignore')

I64 = 2 ** 63
KHOA = 'Mã tờ-thửa'


# ---------------------------------------------------------------------------------------------------------------- mã hóa
def ma_o(v):
    """Giá trị Python → ô JSON (cua.rs: o_tu / o_ra)."""
    if v is None:
        return None
    if v is pd.NaT:
        return {'$nat': 1}
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        v = int(v)
        return v if -I64 <= v < I64 else {'$i': str(v)}
    if isinstance(v, (float, np.floating)):
        v = float(v)
        if math.isnan(v):
            return {'$f': 'nan'}
        if math.isinf(v):
            return {'$f': 'inf' if v > 0 else '-inf'}
        return v
    if isinstance(v, str):
        return v
    if isinstance(v, dt.datetime):
        return {'$gio': v.isoformat()}
    if isinstance(v, dt.date):
        return {'$gio': dt.datetime(v.year, v.month, v.day).isoformat()}
    if isinstance(v, dt.time):
        return {'$t': v.isoformat()}
    raise TypeError(f'không mã hóa được {type(v)}')


def kieu_cot(s):
    d = s.dtype
    if pd.api.types.is_bool_dtype(d):
        return 'b'
    if pd.api.types.is_integer_dtype(d):
        return 'i'
    if pd.api.types.is_float_dtype(d):
        return 'f'
    if pd.api.types.is_datetime64_any_dtype(d):
        return 'd'
    return 'o'


def ma_khung(df):
    if df is None:
        return None
    return {'cot': [[ma_o(c), kieu_cot(df.iloc[:, j]), [ma_o(v) for v in df.iloc[:, j].tolist()]] for j, c in enumerate(df.columns)],
            'n': len(df)}


def ma_xd(xd):
    return [[ma_o(x[k]) for k in T.CONFLICT_COLUMNS] for x in xd]


def doc_lai(duong):
    """File xlsx → bảng ô như pandas đọc (read_only, data_only)."""
    wb = openpyxl.load_workbook(duong, read_only=True, data_only=True)
    ra = []
    for ws in wb.worksheets:
        ws.reset_dimensions()
        dong = []
        for r in ws.rows:
            dong.append([{'$loi': c.value} if getattr(c, 'data_type', None) == 'e' else ma_o(c.value) for c in r])
        ra.append([ws.title, dong])
    wb.close()
    return ra


# định dạng openpyxl tự đặt khi gán ngày / giờ vào ô (phần của việc ghi giá trị, không phải của Bước 2)
NGAY_TU_DONG = {'yyyy-mm-dd h:mm:ss', 'yyyy-mm-dd', 'h:mm:ss', '[hh]:mm:ss'}


def ta_sheet(ws):
    """Sheet openpyxl trong bộ nhớ → mô tả như cua.rs sheet_ra."""
    o = []
    for r in range(1, ws.max_row + 1):
        dong = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        while dong and dong[-1] is None:
            dong.pop()
        o.append([ma_o(v) for v in dong])
    kieu = {}
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
        for c in row:
            m = {}
            if c.font is not None and c.font.b:
                m['dam'] = True
            if c.fill is not None and c.fill.fill_type == 'solid':
                m['nen'] = c.fill.fgColor.rgb[-6:]
            a = c.alignment
            if (a.horizontal, a.vertical, bool(a.wrap_text)) == ('center', 'center', True):
                m['giua'] = True
            elif a.horizontal or a.vertical or a.wrap_text:
                m['can_khac'] = repr((a.horizontal, a.vertical, a.wrap_text))
            b = c.border
            if all(getattr(b, x).style == 'thin' for x in ('left', 'right', 'top', 'bottom')):
                m['vien'] = True
            elif any(getattr(b, x).style for x in ('left', 'right', 'top', 'bottom')):
                m['vien_khac'] = True
            if c.number_format != 'General' and not (isinstance(c.value, (dt.date, dt.time, dt.timedelta)) and c.number_format in NGAY_TU_DONG):
                m['so'] = c.number_format
            if m:
                kieu[c.coordinate] = m
    from openpyxl.utils import column_index_from_string
    rong = sorted(([k, d.width] for k, d in ws.column_dimensions.items() if d.customWidth), key=lambda x: column_index_from_string(x[0]))
    cao = [[r, d.height] for r, d in sorted(ws.row_dimensions.items()) if d.height is not None]
    chon = [{'sqref': str(v.sqref), 'f1': v.formula1, 'trong': bool(v.allow_blank), 'loi': v.error, 'hien': bool(v.showErrorMessage)}
            for v in ws.data_validations.dataValidation]
    return {'ten': ws.title, 'o': o, 'kieu': kieu, 'rong': rong, 'cao': cao, 'co_dinh': ws.freeze_panes, 'loc': ws.auto_filter.ref,
            'chon': chon}


@contextlib.contextmanager
def bat_luu():
    """Bắt Workbook.save: giữ sổ trong bộ nhớ (để tả lại giá trị đúng kiểu Python) rồi vẫn ghi file như thường."""
    da = []
    goc = openpyxl.Workbook.save

    def luu(self, f):
        da.append(self)
        return goc(self, f)
    openpyxl.Workbook.save = luu
    try:
        yield da
    finally:
        openpyxl.Workbook.save = goc


def ta_so_nap(wb):
    """Sổ đã nạp (load_workbook) → dạng SoBang của cua.rs."""
    ra = []
    for ws in wb.worksheets:
        o = []
        at = []
        for r in range(1, ws.max_row + 1):
            dong = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
            while dong and dong[-1] is None:
                dong.pop()
            o.append([ma_o(v) for v in dong])
        for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
            for c in row:
                if c.number_format == '@':
                    at.append(c.coordinate)
        ra.append({'ten': ws.title, 'o': o, 'at': sorted(at, key=lambda a: (int(''.join(x for x in a if x.isdigit())),
                                                                              len(a.rstrip('0123456789')), a)),
                   'chon': [str(v.sqref) for v in ws.data_validations.dataValidation]})
    return ra


def xep_at(ra):
    """Thứ tự ô "@" như BTreeMap (dòng, cột) của bản Rust."""
    from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
    for w in ra:
        w['at'] = sorted(w['at'], key=lambda a: (coordinate_from_string(a)[1], column_index_from_string(coordinate_from_string(a)[0])))
    return ra


# ---------------------------------------------------------------------------------------------------------------- dữ liệu bịa
TEN = ['Nguyễn Văn An', 'ĐẶNG THỊ BÍCH', 'Trần Văn Hòa', 'Trần Văn Hoà', 'Lê Thị Thuỳ', 'Phạm Ư', 'Hộ ông Đinh Công C', 'Nguyễn Hữu Sỉnh',
       'Hoàng Thị Thúy', 'nguyễn văn an', 'Ông Bà', 'Đỗ Hùng']
XA = ['Cẩm Lý', 'Vũ Xá', 'Đan Hội', 'Bích Động', 'Xã Cẩm Lý', 'Xã Vũ Xá', 'xã Đan Hội']
LOAI = ['ONT', 'ODT', 'LUC', 'CLN', 'ONT+CLN', 'BHK', 'NTS']
CHU_LA = ['', ' ', '  x  ', 'NA', 'None', 'nan', 'NaN', 'null', '#N/A', 'n/a', 'True', 'false', 'TRUE', '047', '12', ' 12 ', '1e3', '1.', '.5',
          'inf', '-inf', '0', '-0', '12.0', '12.50', '1_000', '1,5', '1.234,5', '²', '١٢', 'Hồ sơ OCR', ' Hồ sơ OCR ', 'Không áp dụng', 'Chưa',
          'Đã thu GCN', 'Đã thu CCCD', 'CHUACOGIAY_07519_12_34', 'chuacogiay_x', 'AA 123456', 'ocr_trieu', 'ddk_trieu', '0.1', '3.0',
          'à', unicodedata.normalize('NFD', 'Nguyễn Văn An'), 'Tờ 5', '9' * 20, '1e400', '0.30000000000000004']


def ngau(r, *ds):
    return r.choice(r.choice(ds))


def khoa(r, n_to=30, n_thua=60):
    to, thua = r.randint(1, n_to), r.randint(1, n_thua)
    x = r.random()
    if x < 0.85:
        return f'{to}_{thua}'
    if x < 0.9:
        return f' {to}_{thua} '
    if x < 0.93:
        return r.choice(['', None, '  '])
    if x < 0.96:
        return r.choice([to * 1000 + thua, float(to), f'{to}_{thua}.0', unicodedata.normalize('NFD', f'Tờ {to}_{thua}')])
    return r.choice(['12_34', '12_34.0', 'nan', 'NA', '#N/A', True, dt.datetime(2026, 1, to % 28 + 1)])


def o_la(r):
    x = r.random()
    if x < 0.4:
        return r.choice(CHU_LA)
    if x < 0.55:
        return r.choice([0, 1, -1, 12, 47, 2 ** 40, 1.5, -0.25, 1182.1, 1e16, 12.0, 0.1 + 0.2])
    if x < 0.65:
        return r.choice([True, False])
    if x < 0.72:
        return r.choice([dt.datetime(2026, 11, 23), dt.datetime(2026, 1, 2, 3, 4, 5), dt.datetime(2026, 1, 2, 3, 4, 5, 120000), dt.date(2025, 2, 3)])
    if x < 0.75:
        return r.choice([dt.time(10, 30), dt.time(0, 0, 1, 500)])
    if x < 0.8:
        return r.choice(['#N/A', '#DIV/0!', '#VALUE!'])     # openpyxl ghi thành ô lỗi
    return None


def o_cot(r, cot, la=0.05):
    """Giá trị bịa cho một cột nguồn / cột sổ; la: tỷ lệ ô lạ."""
    if r.random() < la:
        return o_la(r)
    if r.random() < 0.1:
        return None
    if cot in ('Xã 2 cấp', 'Xã 3 cấp'):
        return r.choice(XA)
    if cot in ('Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'STT'):
        return r.choice([r.randint(1, 99), str(r.randint(1, 99)), f'0{r.randint(1, 9)}', float(r.randint(1, 9)), f'{r.randint(1, 9)}a'])
    if cot == 'Diện tích':
        return r.choice([round(r.uniform(10, 2000), 1), r.randint(10, 999), f'{r.randint(1, 9)}.{r.randint(100, 999)},{r.randint(0, 9)}',
                         f'{r.randint(10, 999)},{r.randint(0, 9)}', str(round(r.uniform(10, 999), 2))])
    if cot in ('Thông tin chủ', 'Chủ sử dụng xác minh'):
        return r.choice(TEN)
    if cot in ('Mã loại đất', 'Loại đất'):
        return r.choice(LOAI)
    if cot == 'Địa chỉ thửa đất chi tiết':
        return f'Thôn {r.choice(["Triệu", "Giếng", "Mỹ Sơn"])}, {r.choice(XA)}'
    if cot in T.DROPDOWNS:
        return r.choice(T.DROPDOWNS[cot] + [''])
    if cot in (T.DOSSIER_GCN, T.DKDD_FORM):
        return r.choice(['AA 123456', 'CV 300012', 'CHUACOGIAY_07519_12_34', '00123', ''])
    if cot in (T.SESSION_GCN, T.SESSION_DKDD):
        return r.choice(['ocr_trieu', 'ddk_trieu', 'ocr_gieng', ''])
    if cot == 'Sheet nguồn':
        return r.choice(list(T.SOURCE_SHEETS) + [T.SHEET_OCR, f' {T.SHEET_OCR}'])
    return r.choice(['', 'ghi chú', 'x', 'Tên file.pdf'])


def tieu_de(r, cot):
    cot = list(cot)
    if r.random() < 0.2:
        r.shuffle(cot)
    if r.random() < 0.15 and cot:
        cot.pop(r.randrange(len(cot)))
    if r.random() < 0.1:
        cot.insert(r.randint(0, len(cot)), r.choice(['', None, 'Ghi chú khác', cot[0] if cot else 'x', 5, 'Unnamed: 2', 'TDP', 'Mã tờ-thửa.1']))
    if r.random() < 0.03:
        cot.append(r.choice([True, 1, 1.0, dt.datetime(2026, 1, 1)]))
    return cot


def bang_nguon(r, n_max=10, la=0.05):
    """Workbook nguồn Bước 1: {tên sheet: các dòng} (dòng 1 tiêu đề phụ, dòng 2 tiêu đề)."""
    cot_nguon = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]
    if r.random() < 0.15:
        cot_nguon = [c for c in cot_nguon if c not in r.sample(T.COLUMN_FILL, r.randint(1, 4))]
    ten_sheet = [s for s in list(T.SOURCE_SHEETS) + list(T.SHEET_FILL) + ['Cần rà soát'] if r.random() < 0.75]
    so = {}
    for s in ten_sheet:
        x = r.random()
        if x < 0.03:
            so[s] = []
            continue
        if x < 0.05:
            so[s] = [['tiêu đề']]
            continue
        td = tieu_de(r, cot_nguon) if r.random() < 0.5 else list(cot_nguon)
        if s in T.SHEET_FILL and r.random() < 0.5:
            td = [c for c in td if c in ([KHOA] + T.COLUMN_FILL) or r.random() < 0.3]
        dong = [[r.choice([f'BẢNG {s}', None, 'x'])], td]
        for _ in range(r.randint(0, n_max)):
            if r.random() < 0.05:
                dong.append([None] * len(td))
                continue
            dong.append([khoa(r) if c == KHOA else o_cot(r, c, la) if isinstance(c, str) else o_la(r) for c in td])
        if r.random() < 0.1:
            dong.append([None, None])
        so[s] = dong
    return so


def ghi_xlsx(so, duong):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for s, dong in so.items():
        ws = wb.create_sheet(s)
        for d in dong:
            ws.append(d)
    if not wb.worksheets:
        wb.create_sheet('Trống')
    wb.save(duong)


# ---------------------------------------------------------------------------------------------------------------- gọi bản Python
def chay_in(f, *a, **k):
    """Gọi f, bắt stdout → (kết quả, dòng in, SystemExit | None)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            kq = f(*a, **k)
        return kq, buf.getvalue(), None
    except SystemExit as e:
        return None, buf.getvalue(), e


def dong_in(s):
    """Chuỗi stdout → danh sách lời gọi print (mỗi print một dòng; print có '\\n' đầu giữ nguyên)."""
    if not s:
        return []
    s = s[:-1] if s.endswith('\n') else s
    ra = []
    for d in s.split('\n'):
        if ra and ra[-1] == '' and d:
            ra[-1] = '\n' + d
        else:
            ra.append(d)
    return ra


def ca_doc_excel(r, tam):
    so = bang_nguon(r, la=0.3)
    so = {k: v for k, v in so.items() if v} or {'S': [['t'], ['a', 'b'], [1, 'x']]}
    s = r.choice(list(so))
    hd = r.choice([0, 1, 1])
    ep = hd == 0 and r.random() < 0.6
    d = Path(tam) / 'doc.xlsx'
    ghi_xlsx({s: so[s]}, d)
    bang = doc_lai(d)
    try:
        df = pd.read_excel(d, sheet_name=s, header=hd, dtype=str if ep else None)
        kq = ma_khung(df)
    except ValueError:
        kq = None
    return ['doc_excel', [bang[0][1], hd, ep]], kq


def ca_read_source(r, tam, ten='read_source'):
    so = bang_nguon(r)
    d = Path(tam) / 'PHAN_LOAI_DAT.xlsx'
    ghi_xlsx(so, d)
    bang = doc_lai(d)
    if ten == 'read_dien':
        return ['read_dien', [bang]], ma_khung(T.read_fill(d))
    src, in_, thoat = chay_in(T.read_source, d)
    if thoat is not None:
        return ['read_source', [bang]], {'thoat': str(thoat.code), 'in': dong_in(in_)}
    return ['read_source', [bang]], {'src': ma_khung(src), 'in': dong_in(in_)}


def khung_so(r, n_max=12, la=0.05):
    """DataFrame dạng sổ đã ghép (mọi cột ALL_COLUMNS, giá trị bịa)."""
    n = r.randint(0, n_max)
    rows = []
    for _ in range(n):
        d = {c: (khoa(r) if c == KHOA else o_cot(r, c, la)) for c in T.ALL_COLUMNS}
        rows.append(d)
    return pd.DataFrame(rows, columns=T.ALL_COLUMNS)


def sua_so(r, duong):
    """Sửa sổ vừa ghi như người dùng sửa trong Excel (đổi tiêu đề sang cấu trúc cũ, xóa cột, đổi tên sheet, thêm dòng lạ)."""
    wb = openpyxl.load_workbook(duong)
    for ws in wb.worksheets:
        if ws.title not in T.SHEETS_PARCEL:
            continue
        x = r.random()
        if x < 0.15:
            for j in r.sample(range(1, ws.max_column + 1), r.randint(1, 3)):
                ws.cell(1, j).value = r.choice(T.COLUMN_DONE_SET + ['Mã hồ sơ', 'Mã hồ sơ'])
        elif x < 0.25:
            ws.delete_cols(r.randint(1, ws.max_column))
        elif x < 0.3:
            ws.cell(1, 2).value = r.choice(['Mã thửa', None, ' Mã tờ-thửa '])
        if r.random() < 0.3:
            for _ in range(r.randint(1, 3)):
                ws.append([o_la(r) for _ in range(r.randint(0, 6))])
        if r.random() < 0.2 and ws.max_row > 1:
            for _ in range(r.randint(1, 4)):
                ws.cell(r.randint(2, ws.max_row), r.randint(1, ws.max_column)).value = o_la(r)
    if r.random() < 0.05:
        wb.worksheets[0].title = 'THEO DOI'
    if r.random() < 0.05 and 'HỒ SƠ OCR' not in wb.sheetnames:
        ws = wb.create_sheet(T.OCR_SHEET)
        ws.append(['STT', KHOA, 'Ghi chú'])
        ws.append([1, '9_9', 'x'])
    wb.save(duong)


def ca_read_existing(r, tam):
    d = Path(tam) / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    d.parent.mkdir(parents=True, exist_ok=True)
    if d.exists():
        d.unlink()
    if r.random() < 0.05:
        bang = None
    else:
        T.write_tracker(khung_so(r), [], d)
        sua_so(r, d)
        bang = doc_lai(d)
    ten, duong = d.name, str(d.relative_to(tam))
    with contextlib.chdir(tam):
        df, in_, thoat = chay_in(T.read_existing, Path(duong))
    tham = [bang, ten, duong]
    if thoat is not None:
        return ['read_existing', tham], {'thoat': str(thoat.code), 'in': dong_in(in_)}
    return ['read_existing', tham], {'df': ma_khung(df), 'in': dong_in(in_)}


def nguon_va_so(r, tam):
    """(src, existing, dien) thật của bản Python từ file bịa; existing có thể None."""
    for _ in range(20):
        so = bang_nguon(r)
        d = Path(tam) / 'PHAN_LOAI_DAT.xlsx'
        ghi_xlsx(so, d)
        src, _, thoat = chay_in(T.read_source, d)
        if thoat is None:
            break
    else:
        return None
    dien = T.read_fill(d)
    existing = None
    if r.random() < 0.8:
        p = Path(tam) / 'THEO_DOI_GCN.xlsx'
        df = khung_so(r)
        if r.random() < 0.7 and len(src):          # sổ có một phần thửa của nguồn
            lay = src.sample(n=min(len(src), r.randint(0, len(src))), random_state=r.randint(0, 99))
            them = lay.reindex(columns=T.ALL_COLUMNS)
            for c in T.MANUAL_COLUMNS:
                them[c] = [o_cot(r, c) for _ in range(len(them))]
            if r.random() < 0.5:
                for c in r.sample(T.COMPARE_SOURCE, 2):
                    them[c] = [o_cot(r, c) if r.random() < 0.3 else v for v in them[c]]
            if dien is not None and len(dien) and r.random() < 0.5:
                d2 = dien.sample(n=min(len(dien), 3), random_state=1).reindex(columns=T.ALL_COLUMNS)
                them = pd.concat([them, d2], ignore_index=True)
            df = pd.concat([df.astype(object), them.astype(object)], ignore_index=True)
            df = df.sample(frac=1, random_state=r.randint(0, 99)).reset_index(drop=True)
        T.write_tracker(df, [], p)
        sua_so(r, p)
        _, _, thoat = chay_in(T.read_existing, p)
        if thoat is None:
            existing = chay_in(T.read_existing, p)[0]
    return src, existing, dien


def ca_merge(r, tam):
    x = nguon_va_so(r, tam)
    if x is None:
        return None
    src, existing, dien = x
    tham = [ma_khung(src), ma_khung(existing), ma_khung(dien)]
    kq, in_, _ = chay_in(T.merge, src, existing, dien)
    out, xd, moi, cu = kq
    return ['merge', tham], {'out': ma_khung(out), 'xd': ma_xd(xd), 'moi': moi, 'cu': cu, 'in': dong_in(in_)}


def ca_write_tracker(r, tam):
    x = nguon_va_so(r, tam) if r.random() < 0.6 else None
    if x is not None:
        out, xd, _, _ = chay_in(T.merge, *x)[0]
    else:
        out, xd = khung_so(r, la=0.2), []
    if len(xd) > 12:
        xd = xd[:12]
    tham = [ma_khung(out), ma_xd(xd)]
    d = Path(tam) / 'so_ghi.xlsx'
    with bat_luu() as da:
        T.write_tracker(out, xd, d)
    return ['write_tracker', tham], [ta_sheet(ws) for ws in da[-1].worksheets]


def ca_ghi_dong(r, tam):
    """Sổ dựng lại từ dòng CSDL như theo_doi.dung_file: DataFrame từ dict chữ / None, cột = mọi cột trừ STT, Kiểm tra."""
    cot = [c for c in T.ALL_COLUMNS if c not in ('STT', T.CHECK_COLUMN)]
    dong = []
    for _ in range(r.randint(0, 8)):
        d = {}
        for c in cot:
            v = o_cot(r, c, 0.02)
            if v is not None and r.random() < 0.8:
                d[c] = str(v)
        dong.append(d)
    df = pd.DataFrame([{c: d.get(c) for c in cot} for d in dong], columns=cot)
    with bat_luu() as da:
        T.write_tracker(df, [], Path(tam) / 'so_dong.xlsx')
    return ['ghi_dong', [cot, [[[c, v] for c, v in d.items()] for d in dong]]], [ta_sheet(ws) for ws in da[-1].worksheets]


# ---------------------------------------------------------------------------------------------------------------- list_first
def gia_tri_dong(r, k, la=0.05):
    d = {}
    for c in T.ALL_COLUMNS:
        if c in ('STT', T.CHECK_COLUMN) or r.random() < 0.1:
            continue
        v = k if c == KHOA else o_cot(r, c, la)
        if v is None:
            continue
        d[c] = v if r.random() < 0.97 else ma_o(v) if not isinstance(v, str) else v
        if not isinstance(d[c], str):
            d[c] = str(v)
    return d


def tham_danh_dau(r, khoa_co, khoa_ocr):
    """cap_nhat, loai, thua, tep (dict như Bước 5 truyền)."""
    loai = 'ddk' if r.random() < 0.25 else 'gcn'
    pool = list(khoa_co) + list(khoa_ocr) + [f'{r.randint(1, 30)}_{r.randint(1, 60)}' for _ in range(5)]
    if r.random() < 0.1:
        pool += [' 3_4 ', '3_4.0', unicodedata.normalize('NFD', 'Tờ 3_4'), '']
    cap = {}
    for _ in range(r.randint(0, 12)):
        k = r.choice(pool) if pool else '1_1'
        ma = r.choice(['AA 123456', 'CV 300012', 'CHUACOGIAY_07519_12_34', '', None, ' AA 123456 ', 12345, 'AA 999'])
        phien = r.choice(['ocr_trieu', 'ddk_trieu', '', None, 'ocr_gieng'])
        cap[k] = (ma, phien)
    thua = None
    if r.random() < 0.8:
        thua = {}
        for k in list(cap)[: r.randint(0, len(cap))]:
            if r.random() < 0.1:
                thua[k] = {}
                continue
            chu = r.sample(TEN, r.randint(0, 3))
            t = {'V': r.choice(['5', 5, '05', '', None, '٥', '²', 5.0]), 'W': r.choice(['12', 12, None, '12a']),
                 'T': r.choice(['3', '', None, 3]), 'U': r.choice(['7', '', None]),
                 'xa_cu': r.choice(['', 'Đan Hội', 'Vũ Xá', 'Cẩm Lý', None, 'Dan Hoi']), 'chu': chu if r.random() < 0.9 else None,
                 'dien_tich': r.choice([1182.1, '1.182,1', '1182,1', '86.25', None, 'x', 'nan', '1e3', 0, '0.05', 2.25, '1_000']),
                 'ma_loai': r.choice(['ONT', '', None, 'ODT+CLN']), 'dia_chi': r.choice(['Thôn Triệu', None, ''])}
            if r.random() < 0.1:
                del t[r.choice(list(t))]
            thua[k] = t
    tep = None
    if r.random() < 0.7:
        tep = {k: (r.choice(['', 'a - GCN.pdf', None]), r.choice(['', 'a - GT.pdf', None])) for k in list(cap)[: r.randint(0, len(cap))]}
    return cap, loai, thua, tep


def ma_tham_dd(cap, loai, thua, tep):
    def ma_t(t):
        return [[k, {'$ds': [ma_o(x) for x in v]} if isinstance(v, list) else ma_o(v)] for k, v in t.items()]
    return {'cap_nhat': [[ma_o(k), ma_o(a), ma_o(b)] for k, (a, b) in cap.items()], 'loai': loai,
            'thua': None if thua is None else [[ma_o(k), ma_t(t)] for k, t in thua.items()],
            'tep': None if tep is None else [[ma_o(k), [ma_o(a), ma_o(b)]] for k, (a, b) in tep.items()]}


def ma_kq(kq):
    return {**{k: list(kq[k]) for k in ('danh_dau', 'da_co', 'khong_co', 'khong_ap_dung', 'them', 'ghi_chu')},
            'xung_dot': [list(x) for x in kq['xung_dot']]}


def ca_danh_dau_dong(r, tam=None, n_max=15):
    theo_tab = {}
    for t in T.SHEETS_PARCEL:
        if r.random() < (0.95 if t == T.TRACKER_SHEET else 0.4):
            theo_tab[t] = {}
            for _ in range(r.randint(0, n_max)):
                k = khoa(r) if r.random() < 0.95 else r.choice(['3_4', '3_4.0', ' 3_4'])
                if not isinstance(k, str):
                    k = '' if k is None else str(k)
                theo_tab[t][k] = gia_tri_dong(r, k)
    if r.random() < 0.05:
        theo_tab['Khác'] = {'1_1': {}}
    khoa_co = [k for t in theo_tab.values() for k in t]
    cap, loai, thua, tep = tham_danh_dau(r, khoa_co, [])
    tham = [[[t, [[k, [[c, v] for c, v in d.items()]] for k, d in dong.items()]] for t, dong in theo_tab.items()], ma_tham_dd(cap, loai, thua, tep)]
    so = T.RowRegister(theo_tab)
    try:
        kq, sua = T.danh_dau(so, cap, loai, thua, tep)
    except (KeyError, ValueError) as e:
        return ['danh_dau_dong', tham], {'loi': f'{type(e).__name__}: {e}'}
    doi = [[t, [[k, [[c, v] for c, v in o.items()]] for k, o in so.doi[t].items()]] for t in T.SHEETS_PARCEL]
    moi = [[k, [[c, v] for c, v in o.items()]] for k, o in so.moi.items()]
    o_doi = []
    for t in T.SHEETS_PARCEL:                         # như theo_doi.ap_so
        ds = []
        for k, o in so.doi[t].items():
            cu = so.goc[t][k]
            khac = {c: v for c, v in o.items() if v != cu.get(c, '')}
            if khac:
                ds.append([k, [[c, v] for c, v in khac.items()]])
        o_doi.append([t, ds])
    return ['danh_dau_dong', tham], {'doi': doi, 'moi': moi, 'o_doi': o_doi, 'them': [m[1] for m in moi], 'kq': ma_kq(kq), 'sua': sua}


def ca_danh_dau_bang(r, tam):
    d = Path(tam) / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    d.parent.mkdir(parents=True, exist_ok=True)
    df = khung_so(r, n_max=10).astype(object)
    if r.random() < 0.4 and len(df):
        df.loc[df.index[: r.randint(1, len(df))], 'Sheet nguồn'] = T.SHEET_OCR
    T.write_tracker(df, [], d)
    if r.random() < 0.4:
        sua_so(r, d)
    wb = openpyxl.load_workbook(d)
    vao = xep_at(ta_so_nap(wb))
    wb.close()
    khoa_co = [str(v) for v in df[KHOA] if v not in (None, '')]
    cap, loai, thua, tep = tham_danh_dau(r, khoa_co, [])
    tham = [vao, d.name, ma_tham_dd(cap, loai, thua, tep)]
    giu = {}

    def luu(wb, path, dau, backup_dir):
        giu['wb'] = wb
    cu = T.save_register
    T.save_register = luu
    try:
        kq = T.mark_collected(d, cap, Path(tam) / 'sao_luu', kind=loai, parcel=thua, file=tep)
    except (KeyError, ValueError) as e:
        return ['danh_dau_bang', tham], {'loi': f'{type(e).__name__}: {e}'}
    finally:
        T.save_register = cu
    sua = 'wb' in giu
    so = xep_at(ta_so_nap(giu['wb'])) if sua else vao
    return ['danh_dau_bang', tham], {'kq': ma_kq(kq), 'sua': sua, 'so': so}


# ---------------------------------------------------------------------------------------------------------------- main
def ca_main(r, tam):
    goc = Path(tam) / 'lenh'
    goc.mkdir(exist_ok=True)
    nguon, so = goc / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx', goc / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    nguon.parent.mkdir(exist_ok=True)
    so.parent.mkdir(exist_ok=True)
    for f in (nguon, so):
        if f.exists():
            f.unlink()
    bang_nguon_ = None
    if r.random() < 0.95:
        ghi_xlsx(bang_nguon(r), nguon)
        bang_nguon_ = doc_lai(nguon)
    bang_so = None
    if r.random() < 0.7:
        x = nguon_va_so(r, tam) if bang_nguon_ is not None and r.random() < 0.5 else None
        df = khung_so(r)
        if x is not None and x[1] is not None:
            df = x[1].reindex(columns=T.ALL_COLUMNS)
        T.write_tracker(df, [], so)
        sua_so(r, so)
        bang_so = doc_lai(so)
    class GioCoDinh(dt.datetime):                      # tên bản sao lưu theo giờ chạy: cố định để ca tất định
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 23, 8, 30, 0, 123456)
    gio_cu, T.datetime = T.datetime, GioCoDinh
    with contextlib.chdir(goc):
        argv = sys.argv
        sys.argv = ['2_gcn_tracker.py', '--input', 'phan_loai/PHAN_LOAI_DAT.xlsx', '--tracker', 'theo_doi/THEO_DOI_GCN.xlsx']
        try:
            with bat_luu() as da:
                _, in_, thoat = chay_in(T.main)
        finally:
            sys.argv = argv
            T.datetime = gio_cu
    dong = dong_in(in_)
    sao_luu = next((x.split('đã sao lưu: ', 1)[1] for x in dong if 'đã sao lưu: ' in x), '')
    tham = [bang_nguon_, 'phan_loai/PHAN_LOAI_DAT.xlsx', bang_so, 'theo_doi/THEO_DOI_GCN.xlsx', 'THEO_DOI_GCN.xlsx', sao_luu]
    if thoat is not None:
        return ['main', tham], {'in': dong, 'loi': str(thoat.code), 'ma': 1, 'so': None}
    return ['main', tham], {'in': dong, 'loi': None, 'ma': 0, 'so': [ta_sheet(ws) for ws in da[-1].worksheets]}


# ---------------------------------------------------------------------------------------------------------------- hàm nhỏ
def ca_nho(r, tam=None):
    ten = r.choice(['so_m2', 'm2', 'so', 'text', 'chuan_so', 's'])
    v = o_la(r) if r.random() < 0.5 else r.choice(CHU_LA + ['1.182,1', '1182,1', ' 86 . 3', '2.25', '0.05', '-0.04', '1e20', '٣,٥', '1,2,3',
                                                         '12.0', '١٢.0', '²', '0047', 12.0, -5.0, 1e16, float('nan'), '1 182,1'])
    if isinstance(v, dt.date) and not isinstance(v, dt.datetime):
        v = dt.datetime(v.year, v.month, v.day)
    f = {'so_m2': T._number_m2, 'm2': T._m2, 'so': T._so, 'text': T.text, 'chuan_so': T.normalize_register, 's': T._s}[ten]
    try:
        kq = f(v)
    except ValueError:
        return None
    return [ten, [ma_o(v)]], ma_o(kq)


SINH = {'nho': ca_nho, 'doc_excel': ca_doc_excel, 'read_source': ca_read_source,
        'read_dien': lambda r, tam: ca_read_source(r, tam, 'read_dien'), 'read_existing': ca_read_existing, 'merge': ca_merge,
        'write_tracker': ca_write_tracker, 'ghi_dong': ca_ghi_dong, 'danh_dau_dong': ca_danh_dau_dong, 'danh_dau_bang': ca_danh_dau_bang, 'main': ca_main}


def sinh(ten, r, tam):
    """Một ca ngẫu nhiên → [tên, tham số] và kết quả bản Python, hoặc None (đầu vào bản Python cũng không nhận)."""
    return SINH[ten](r, tam)


def thu_muc_tam():
    return tempfile.TemporaryDirectory(prefix='banin_b2_')


