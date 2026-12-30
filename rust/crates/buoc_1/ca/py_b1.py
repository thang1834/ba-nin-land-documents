"""Chạy bản Python của Bước 1 (scripts/1_process_land_data.py) trên đầu vào giả trong bộ nhớ, trả kết quả dạng JSON để so với crate buoc_1.

Không sửa scripts/: chỉ thay chỗ đọc ghi file khi chạy (excel_io.load_values, da_lam.doc_file, quy_chu.ap_dung, Workbook.save, giờ hiện tại).
Giá trị ô trong JSON: null, chuỗi, số nguyên, số thực, đúng / sai, {"$gio": "YYYY-MM-DDTHH:MM:SS[.ffffff]"} (datetime),
{"$thoi": "HH:MM:SS[.ffffff]"} (time). Mô tả sổ ra: xem `mo_ta_so`.

Dùng: `import py_b1; py_b1.goi(ca)` với ca = {"lenh": "phan_loai" | "tach" | "ham", ...} (xem sinh_ca.py).
"""

import contextlib
import datetime as _dt
import importlib.util
import io
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(GOC / 'scripts'))

import openpyxl  # noqa: E402
from openpyxl.utils import column_index_from_string  # noqa: E402
from openpyxl.workbook.workbook import Workbook  # noqa: E402

import config  # noqa: E402
import da_lam  # noqa: E402
import excel_io  # noqa: E402
import quy_chu  # noqa: E402

_spec = importlib.util.spec_from_file_location('buoc_1_py', GOC / 'scripts' / '1_process_land_data.py')
b1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b1)

DANH_MUC = dict(b1.land_names)


# ---------------------------------------------------------------- giá trị
def gia_vao(v):
    if isinstance(v, dict):
        if '$gio' in v:
            return _dt.datetime.fromisoformat(v['$gio'])
        if '$thoi' in v:
            return _dt.time.fromisoformat(v['$thoi'])
        raise ValueError(f'giá trị lạ {v!r}')
    return v


def gia_ra(v):
    if v is None or isinstance(v, (str, bool, int)):
        return v
    if isinstance(v, float):
        if not math.isfinite(v):
            return {'$?': repr(v)}
        return v
    if isinstance(v, _dt.datetime):
        return {'$gio': v.isoformat()}
    if isinstance(v, _dt.time):
        return {'$thoi': v.isoformat()}
    return {'$?': repr(v)}


def lam_so(sheets):
    """[{"ten", "an"?, "dong": [[ô]]}] → Workbook (ô None không tạo)."""
    wb = Workbook()
    wb.remove(wb.active)
    for s in sheets:
        ws = wb.create_sheet(s['ten'])
        s['ten'] = ws.title               # tên trùng: openpyxl đổi thành "<tên>1" — ca ghi tên thật
        for r, dong in enumerate(s['dong'], 1):
            for c, v in enumerate(dong, 1):
                v = gia_vao(v)
                if v is not None:
                    ws.cell(r, c).value = v
        if s.get('an'):
            ws.sheet_state = 'hidden'
    return wb


# ---------------------------------------------------------------- mô tả sổ ra
_KIEU = []


def _kieu_chuan():
    """(tên, font, fill, border, alignment) của các kiểu Bước 1 đặt; kiểu thân dùng phông / nền / viền mặc định của sổ."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.styles.borders import DEFAULT_BORDER
    from openpyxl.styles.fills import DEFAULT_EMPTY_FILL
    from openpyxl.styles.fonts import DEFAULT_FONT
    thin = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
    giua = Alignment(horizontal='center', vertical='center', wrap_text=True)
    _KIEU.extend([
        ('t1', Font(bold=True, size=11), PatternFill(start_color='FFF2CC', end_color='FFF2CC', fill_type='solid'), thin, giua),
        ('t2', Font(bold=True, size=10), PatternFill(start_color='D6E4F0', end_color='D6E4F0', fill_type='solid'), thin, giua),
        ('trai', DEFAULT_FONT, DEFAULT_EMPTY_FILL, DEFAULT_BORDER, Alignment(horizontal='left', vertical='center', wrap_text=True)),
        ('dc', DEFAULT_FONT, DEFAULT_EMPTY_FILL, DEFAULT_BORDER, Alignment(horizontal='left', vertical='center', wrap_text=False)),
        ('giua', DEFAULT_FONT, DEFAULT_EMPTY_FILL, DEFAULT_BORDER, giua),
        ('', DEFAULT_FONT, DEFAULT_EMPTY_FILL, DEFAULT_BORDER, Alignment()),
    ])


def kieu_o(cell):
    """Tên kiểu ô (trang.rs KieuO) + '|dạng số' khi khác General; kiểu lạ → '?…'."""
    if not _KIEU:
        _kieu_chuan()
    if not cell.has_style:
        return ''
    ten = next((t for t, f, fi, b, a in _KIEU if cell.font == f and cell.fill == fi and cell.border == b and cell.alignment == a), None)
    if ten is None:
        ten = '?' + json.dumps([repr(cell.font), repr(cell.fill), repr(cell.border), repr(cell.alignment)], ensure_ascii=False)
    if cell.protection != openpyxl.styles.Protection():
        ten += '|?bao_ve'
    if cell.number_format != 'General':
        ten += '|' + cell.number_format
    return ten


_DV = {'type': 'list', 'allow_blank': True, 'showDropDown': False, 'showErrorMessage': True, 'errorStyle': 'stop',
       'errorTitle': 'Giá trị không hợp lệ', 'error': 'Vui lòng chọn giá trị trong danh sách.', 'showInputMessage': True,
       'prompt': 'Chọn giá trị bằng mũi tên dropdown.'}


def mo_ta_sheet(ws):
    o = []
    for r in range(1, ws.max_row + 1):
        dong = []
        for c in range(1, ws.max_column + 1):
            cell = ws._cells.get((r, c))
            dong.append(None if cell is None else [gia_ra(cell.value), kieu_o(cell)])
        o.append(dong)
    chon = []
    for dv in ws.data_validations.dataValidation:
        d = {'o': str(dv.sqref), 'cong_thuc': dv.formula1, 'tieu_de': dv.promptTitle}
        khac = {k: getattr(dv, k) for k, v in _DV.items() if getattr(dv, k) != v}
        if dv.formula2 is not None:
            khac['formula2'] = dv.formula2
        if khac:
            d['khac'] = str(khac)
        chon.append(d)
    ghi_chu = [{'o': cell.coordinate, 'chu': cell.comment.text, 'tac_gia': cell.comment.author}
               for (r, c), cell in sorted(ws._cells.items()) if cell.comment is not None]
    to_mau = []
    for cf in ws.conditional_formatting:
        for rule in cf.rules:
            to_mau.append({'o': str(cf.sqref), 'kieu': rule.type, 'toan_tu': rule.operator, 'cong_thuc': list(rule.formula),
                           'uu_tien': rule.priority, 'nen': rule.dxf.fill.fgColor.rgb, 'nen_kieu': rule.dxf.fill.fill_type,
                           'chu': rule.dxf.font.color.rgb})
    return {
        'ten': ws.title, 'an': ws.sheet_state != 'visible', 'o': o,
        'gop': [str(m) for m in sorted(ws.merged_cells.ranges, key=lambda m: (m.min_row, m.min_col, m.max_row, m.max_col))],
        'cao': {str(k): v.height for k, v in sorted(ws.row_dimensions.items()) if v.height is not None},
        'rong': {k: v.width for k, v in sorted(ws.column_dimensions.items(), key=lambda x: column_index_from_string(x[0]))
                 if v.width is not None},
        'chon': chon, 'ghi_chu': ghi_chu, 'to_mau': to_mau,
    }


def mo_ta_so(wb):
    return [mo_ta_sheet(ws) for ws in wb.worksheets]


# ---------------------------------------------------------------- chạy có chặn đọc ghi
class _Gio(_dt.datetime):
    GIO = None

    @classmethod
    def now(cls, tz=None):
        return cls.GIO


@contextlib.contextmanager
def _chan(ca, da_luu):
    cu = {}

    def thay(mod, ten, moi):
        cu[(mod, ten)] = getattr(mod, ten, None)
        setattr(mod, ten, moi)

    tep = ca.get('tep') or {}

    def load_values(path, log=None):
        t = next(v for k, v in tep.items() if Path(k) == Path(path))      # Windows: str(Path('vao/x')) là 'vao\x'
        if 'loi' in t:
            raise RuntimeError(t['loi'])
        if 'thoat' in t:
            raise SystemExit(t['thoat'])
        for dong in t.get('in_doc', []):
            print(dong, flush=True)
        if log is not None:
            log.update(t.get('nhat_ky_doc', {}))
        return lam_so(t['sheets'])

    def doc_file(path, sheet='BIEU 01', log=None):
        d = ca['da_xu_ly']
        if 'loi_sheet' in d:
            raise da_lam.MissingSheet(d['loi_sheet'])
        if 'loi' in d:
            raise da_lam.DoneListError(d['loi'])
        for dong in d.get('in_doc', []):
            print(dong, flush=True)
        if log is not None:
            log.update(d.get('nhat_ky_doc', {}))

        class Dl:
            to_thua = d['to_thua']
            so_dong_co_khoa = d['so_dong_co_khoa']
        return Dl

    def ap_dung(f, nk, tdp):
        q = ca['quy_chu']
        if 'loi' in q:
            raise RuntimeError(q['loi'])
        return q

    def save(self, filename):
        if hasattr(filename, 'write'):              # pandas.ExcelWriter ghi vào file đã mở
            da_luu.append((Path(filename.name).name, self))
            filename.write(b'')
        else:
            da_luu.append((Path(str(filename)).name, self))
            Path(filename).write_bytes(b'')

    goc_doc = b1.read_two_row_header_sheet

    def doc_hai_dong(ws):
        df = goc_doc(ws)
        if len(set(df.columns)) != len(df.columns):        # bản Rust nhường bản Python (doc.rs: KhongChac)
            ca['_nhuong'] = 'tên cột trùng sau khi đánh số'
        return df

    thay(b1, 'read_two_row_header_sheet', doc_hai_dong)
    thay(b1.excel_io, 'load_values', load_values)
    thay(da_lam, 'doc_file', doc_file)
    thay(quy_chu, 'ap_dung', ap_dung)
    thay(Workbook, 'save', save)
    _Gio.GIO = _dt.datetime.fromisoformat(ca.get('thoi_gian', '2026-11-23T08:00:00'))
    thay(b1, 'datetime', _Gio)
    thay(config, 'MAP_JOURNAL', ca.get('nhat_ky_quy_chu'))
    thay(config, 'RELEASE', bool(ca.get('ban_phat_hanh')))
    thay(config, 'doc_to_thon', lambda *a, **k: ca['to_thon'])
    thay(config, 'doc_thon_cu', lambda *a, **k: ca['thon_cu'])
    thay(config, 'doc_thon', lambda *a, **k: ca['thon'])
    try:
        yield
    finally:
        for (mod, ten), v in cu.items():
            setattr(mod, ten, v)


def _ket_qua(f, ca, da_luu):
    out = io.StringIO()
    kq = {'ma': 0, 'loi': None, 'hong': None}
    with contextlib.redirect_stdout(out), _chan(ca, da_luu):
        try:
            f()
        except SystemExit as e:
            if isinstance(e.code, str):
                kq['ma'], kq['loi'] = 1, e.code
            else:
                kq['ma'] = e.code or 0
        except Exception as e:          # noqa: BLE001 — bản Python chết bằng traceback: ghi loại ngoại lệ
            kq['ma'], kq['hong'] = 1, type(e).__name__
    kq['in'] = out.getvalue()
    if '_nhuong' in ca:
        kq = {'nhuong': ca.pop('_nhuong')}             # ca bản Rust phải trả KhongChac
    return kq


def chay_phan_loai(ca):
    """ca: tham_so (moi, cu, da_xu_ly, da_xu_ly_sheet, tdp, dot), tep {đường dẫn: {...}}, da_xu_ly, quy_chu, thoi_gian."""
    t = ca['tham_so']
    tam = Path(tempfile.mkdtemp(prefix='b1_'))
    cwd = os.getcwd()
    try:
        os.chdir(tam)
        if ca.get('nhat_ky_quy_chu'):
            Path(ca['nhat_ky_quy_chu']).parent.mkdir(parents=True, exist_ok=True)
            Path(ca['nhat_ky_quy_chu']).write_bytes(b'')
        argv = ['1_process_land_data.py', '--moi', t['moi'], '--dot', t.get('dot', 'phien_1'),
                '--out-dir', t.get('out_dir', 'ra'), '--log-dir', t.get('log_dir', 'ra')]
        for k in ('cu', 'da_xu_ly', 'tdp'):
            if t.get(k) is not None:
                argv += ['--' + k.replace('_', '-'), t[k]]
        if t.get('da_xu_ly_sheet') is not None:
            argv += ['--da-xu-ly-sheet', t['da_xu_ly_sheet']]
        da_luu = []
        cu_argv = sys.argv
        sys.argv = argv
        try:
            kq = _ket_qua(b1.main, ca, da_luu)
        finally:
            sys.argv = cu_argv
        dich = Path(t.get('out_dir', 'ra')) / 'PHAN_LOAI_DAT.xlsx'      # có khi đã đổi tên file tạm xong (lỗi sau đó vẫn còn sổ)
        kq['so'] = mo_ta_so(da_luu[0][1]) if da_luu and dich.exists() else None
        nk = Path(t.get('log_dir', 'ra')) / 'phan_loai.json'
        kq['nhat_ky'] = json.loads(nk.read_text(encoding='utf-8')) if nk.exists() else None
        return kq
    finally:
        os.chdir(cwd)
        shutil.rmtree(tam, ignore_errors=True)


def doc_nhu_read_only(path):
    """Sheet của file như split_by_village đọc: [{"ten", "an", "dong": iter_rows(values_only) của sổ read_only, từ dòng 1}]."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [{'ten': ws.title, 'an': ws.sheet_state != 'visible',
                 'dong': [[gia_ra(v) for v in r] for r in ws.iter_rows(values_only=True)]} for ws in wb.worksheets]
    finally:
        wb.close()


def chay_tach(ca):
    """ca: nguon (sheets — sổ PHAN_LOAI_DAT dựng rồi ghi ra file thật) hoặc null, sheet_village, old_village, thon, theo_cu, loc_chu, ban_phat_hanh.
    Ghi thêm vào ca['nguon_doc'] các sheet như bản Rust nhận (đọc lại bằng read_only)."""
    tam = Path(tempfile.mkdtemp(prefix='b1t_'))
    cwd = os.getcwd()
    try:
        os.chdir(tam)
        nguon = Path('ra') / 'PHAN_LOAI_DAT.xlsx'
        if ca.get('nguon') is not None:
            nguon.parent.mkdir(parents=True, exist_ok=True)
            lam_so(ca['nguon']).save(nguon)
            ca['nguon_doc'] = doc_nhu_read_only(nguon)
        else:
            ca['nguon_doc'] = None
        da_luu = []
        kq = _ket_qua(lambda: b1.run_split_by_village(nguon, by_old=bool(ca.get('theo_cu')), filter_owner=ca.get('loc_chu')),
                      ca, da_luu)
        kq['tep'] = [{'ten': ten.rsplit('.', 2)[0] + '.xlsx' if ten.endswith('.tmp') else ten, 'so': mo_ta_so(wb)}
                     for ten, wb in da_luu]
        return kq
    finally:
        os.chdir(cwd)
        shutil.rmtree(tam, ignore_errors=True)


def _posix(kq):
    """Đường dẫn in ra / ghi nhật ký về dạng POSIX như ca (bản Rust nhận đường dẫn POSIX — cua.rs), để so được trên Windows."""
    if os.sep == '/':
        return kq
    s = json.dumps(kq, ensure_ascii=False)
    for thu_muc in ('ra', 'vao'):                      # thư mục ca dùng (sinh_ca.py); không đụng dấu '\' trong dữ liệu
        s = s.replace(thu_muc + json.dumps(os.sep)[1:-1], thu_muc + '/')
    return json.loads(s)


def goi(ca):
    if ca['lenh'] == 'phan_loai':
        return _posix(chay_phan_loai(ca))
    if ca['lenh'] == 'tach':
        return _posix(chay_tach(ca))
    raise ValueError(ca['lenh'])
