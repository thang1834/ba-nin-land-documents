"""So hai kết quả chạy của một bước: hai cây file, từng file theo loại (xlsx từng ô, docx từng phần C14N, JSON / chữ / byte), hai log.

Trả danh sách Lech(loại, chỗ, a, b); rỗng = trùng. Giờ máy lúc chạy (tên file, ô, JSON, log) che bằng che_gio: chỉ che mốc giờ nằm TRONG
khoảng chạy của chính bên đó, mốc giờ khác của dữ liệu vẫn so. kin=True (dữ liệu thật): bo_gia_tri() bỏ giá trị, chỉ còn loại + vị trí."""

import difflib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import openpyxl
from openpyxl.utils import get_column_letter

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))
from trung_tam import so_xlsx as SX  # noqa: E402

BO_THU_MUC = ('data/_he_thong/libreoffice',)      # hồ sơ LibreOffice của tiến trình: rác, có khi còn sót lúc thoát


class Lech(NamedTuple):
    loai: str
    cho: str
    a: object = None
    b: object = None


class Khung(NamedTuple):
    """Khoảng giờ của một bên lúc chạy (đã nới)."""
    tu: datetime
    den: datetime


def khung(tu, den):
    return Khung(tu - timedelta(seconds=2), den + timedelta(seconds=2))


# ---------------------------------------------------------------- che giờ chạy
_GIO = (
    (re.compile(r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?'), None, '<GIO>'),
    (re.compile(r'\d{8}_\d{6}(?:_\d{6})?'), '%Y%m%d_%H%M%S', '<GIO_TEN>'),
    (re.compile(r'\d\d-\d\d-\d{4}_\d\dh\d\d'), '%d-%m-%Y_%Hh%M', '<NGAY_GIO>'),
    (re.compile(r'\d\d/\d\d/\d{4} \d\d:\d\d(?::\d\d)?'), '%d/%m/%Y %H:%M', '<GIO_VN>'),
)


def _trong(chu, dang, k):
    try:
        if dang is None:
            t = datetime.fromisoformat(chu)
        elif dang == '%Y%m%d_%H%M%S':
            t = datetime.strptime(chu[:15], dang)
        else:
            t = datetime.strptime(chu[:16], dang)
    except ValueError:
        return False
    tu = k.tu.replace(second=0, microsecond=0) if dang in ('%d-%m-%Y_%Hh%M', '%d/%m/%Y %H:%M') else k.tu.replace(microsecond=0)
    return tu <= t <= k.den


def che_gio(s, k):
    if k is None or not isinstance(s, str):
        return s
    for rx, dang, nhan in _GIO:
        s = rx.sub(lambda m: nhan if _trong(m.group(0), dang, k) else m.group(0), s)
    return s


_LO_GIAY = re.compile(r'(LibreOffice chuyển xong sau )\d+( s)')
# chi tiết của lỗi Python trong câu cho người dùng ("(JSONDecodeError: Expecting value …)") — chỉ che khi noi_loi
_LOI_PY = re.compile(r'\b([A-Z]\w*(?:Error|Exception|Zip|File|NotFound))(: )[^()]*(?:\([^()]*\)[^()]*)*(?=\))')


def chuan_log(chu, k, noi_loi=False):
    """Log (bytes hay chuỗi) → các dòng đã che giờ."""
    if isinstance(chu, bytes):
        chu = chu.decode('utf-8', errors='replace')
    out = []
    for d in chu.replace('\r\n', '\n').split('\n'):
        d = _LO_GIAY.sub(r'\1<N>\2', che_gio(d, k))
        out.append(_LOI_PY.sub(r'\1: <chi tiết>', d) if noi_loi else d)
    while out and not out[-1]:
        out.pop()
    return out


def chuan_loi(chu, k, noi_loi=False):
    """stderr → các dòng có nghĩa: bỏ cảnh báo thư viện Python, argparse chỉ giữ câu sau "error: ", traceback thành một dòng."""
    dong = chuan_log(chu, k, noi_loi)
    if any(d.startswith('Traceback (most recent call last)') for d in dong):
        return ['<lỗi chương trình>']
    out, bo = [], False
    for d in dong:
        if re.search(r'\b\w*Warning: ', d):
            bo = True                             # dòng kế là dòng mã nguồn thụt vào
            continue
        if bo and d.startswith('  '):
            continue
        bo = False
        if m := re.match(r'(?:\S+(?: [\w-]+)?: )?error: (.*)', d):         # prog của argparse: "2_gcn_tracker.py", "banin buoc-2"
            return [f'error: {m.group(1)}']
        if d.strip():
            out.append(d)
    return out


def so_dong(loai, a, b):
    """Hai danh sách dòng → [Lech]: khác / thiếu (chỉ bản A có) / thừa (chỉ bản B có)."""
    out = []
    for viec, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if viec == 'equal':
            continue
        n = min(i2 - i1, j2 - j1)
        out += [Lech(f'{loai}: dòng khác', f'dòng {i1 + x + 1}', a[i1 + x], b[j1 + x]) for x in range(n)]
        out += [Lech(f'{loai}: thiếu dòng', f'dòng {x + 1}', a[x], None) for x in range(i1 + n, i2)]
        out += [Lech(f'{loai}: thừa dòng', f'dòng {x + 1}', None, b[x]) for x in range(j1 + n, j2)]
    return out


# ---------------------------------------------------------------- xlsx
def _xlsx(p):
    return openpyxl.load_workbook(p)


def _them_sheet(ws, kieu):
    """Thuộc tính cả sheet: của so_xlsx + phần so_xlsx chưa so (đầu / chân trang, ngắt trang, ảnh, cỡ ghi chú)."""
    d = SX._sheet(ws, kieu)
    cot = {}                                      # <col min max> gộp hay tách viết ra cùng nghĩa: trải ra từng cột
    for k, c in ws.column_dimensions.items():
        tu = c.min or openpyxl.utils.column_index_from_string(k)
        for i in range(tu, (c.max or tu) + 1):
            cot[i] = (c.width, c.hidden, c.outlineLevel, kieu(c))
    d['cột'] = cot
    d['dòng'] = {k: v for k, *v in d['dòng']}
    d['đầu / chân trang'] = [(k, p, getattr(getattr(ws, k), p).text) for k in ('oddHeader', 'oddFooter') for p in ('left', 'center', 'right')]
    d['ngắt trang'] = ([x.id for x in ws.row_breaks.brk], [x.id for x in ws.col_breaks.brk])
    d['ảnh'] = [(type(i.anchor).__name__, getattr(getattr(i.anchor, '_from', None), 'row', None),
                 getattr(getattr(i.anchor, '_from', None), 'col', None)) for i in ws._images]
    d['biểu đồ'] = len(ws._charts)
    return d


def _o_gia_tri(o, k):
    v = SX._gia_tri(o)
    if v is None:
        return None
    if isinstance(o.value, datetime) and k is not None and k.tu <= o.value <= k.den:
        return ('datetime', '<GIO>', o.data_type)
    return tuple(che_gio(x, k) if isinstance(x, str) else x for x in v)


def _tinh_san(p):
    """Số ô công thức còn giá trị tính sẵn (<f>…</f><v>số</v>) của cả file: openpyxl lưu thì bỏ hết, Excel / LibreOffice lưu thì có. Ô giữ
    số cũ của file đã qua Excel làm LibreOffice (tính thử, người mở) hiện số cũ — openpyxl đọc công thức không thấy được."""
    with zipfile.ZipFile(p) as z:
        return sum(len(re.findall(rb'</f>\s*<v>[^<]', z.read(n)) + re.findall(rb'<f[^>]*/>\s*<v>[^<]', z.read(n)))
                   for n in z.namelist() if n.startswith('xl/worksheets/') and n.endswith('.xml'))


def so_xlsx(a, b, ka=None, kb=None, ten=''):
    """Hai file xlsx → [Lech]. Cùng phép so với trung_tam.so_xlsx (giá trị + kiểu giá trị, phông, nền, viền, canh, dạng số, khóa ô, ghi chú,
    liên kết, cột, dòng, gộp, danh sách chọn, định dạng có điều kiện, khung khóa, lọc…), thêm đầu / chân trang, ngắt trang, ảnh, tác giả
    ghi chú; loại lệch tách theo thuộc tính, có giá trị hai bên."""
    wa, wb = _xlsx(a), _xlsx(b)
    out = []
    if wa.sheetnames != wb.sheetnames:
        return [Lech('xlsx: danh sách sheet', ten, wa.sheetnames, wb.sheetnames)]
    for loai, f in (('loại sheet', lambda w: [type(s).__name__ for s in w._sheets]), ('sheet đang mở', lambda w: w._active_sheet_index),
                    ('tính lại khi mở', lambda w: w.calculation.fullCalcOnLoad),
                    ('tên vùng của file', lambda w: sorted((n, v.attr_text) for n, v in w.defined_names.items()))):
        if f(wa) != f(wb):
            out.append(Lech(f'xlsx: {loai}', ten, f(wa), f(wb)))
    if (ta := _tinh_san(a)) != (tb := _tinh_san(b)):
        out.append(Lech('xlsx: ô công thức còn giá trị tính sẵn', ten, ta, tb))
    kieu_a, kieu_b = SX._cac_kieu(wa), SX._cac_kieu(wb)
    for sa, sb in zip(wa.worksheets, wb.worksheets):
        ta, tb = _them_sheet(sa, kieu_a), _them_sheet(sb, kieu_b)
        for t in ta:
            if ta[t] == tb[t]:
                continue
            if t in ('cột', 'dòng'):
                for i in sorted(ta[t].keys() | tb[t].keys()):
                    if ta[t].get(i) != tb[t].get(i):
                        out.append(Lech(f'xlsx: {t}', f'{ten}[{sa.title}] {get_column_letter(i) if t == "cột" else i}', ta[t].get(i), tb[t].get(i)))
            else:
                out.append(Lech(f'xlsx: {t}', f'{ten}[{sa.title}]', ta[t], tb[t]))
        ca, cb = SX._o(sa), SX._o(sb)
        for kk in sorted(ca.keys() | cb.keys()):
            oa, ob = sa._cells.get(kk) or sa.cell(*kk), sb._cells.get(kk) or sb.cell(*kk)
            cho = f'{ten}[{sa.title}]!{oa.coordinate}'
            va, vb = _o_gia_tri(oa, ka), _o_gia_tri(ob, kb)
            if va != vb:
                cung_chu = va is not None and vb is not None and str(va[1]) == str(vb[1])
                out.append(Lech('ô: kiểu giá trị' if cung_chu else 'ô: công thức' if 'f' in (oa.data_type, ob.data_type) else 'ô: giá trị',
                                cho, va, vb))
            ma, mb = kieu_a(oa), kieu_b(ob)
            if ma is not mb:
                out += [Lech(f'ô: {t}', cho, ma[t], mb[t]) for t in ma if ma[t] != mb[t]]
            gc = [c and (c.text, c.author, c.width, c.height) for c in (oa.comment, ob.comment)]
            if gc[0] != gc[1]:
                out.append(Lech('ô: ghi chú', cho, *gc))
            if SX._lien_ket(oa) != SX._lien_ket(ob):
                out.append(Lech('ô: liên kết', cho, SX._lien_ket(oa), SX._lien_ket(ob)))
    return out


# ---------------------------------------------------------------- docx, JSON, file khác
def so_docx(a, b, ka=None, kb=None, ten=''):
    """Gói docx: cùng tập phần, từng phần XML so C14N (docProps bỏ giờ chạy), phần khác so byte."""
    za, zb = zipfile.ZipFile(a), zipfile.ZipFile(b)
    pa, pb = set(za.namelist()), set(zb.namelist())
    out = [Lech('docx: thiếu phần', f'{ten}:{p}', p, None) for p in sorted(pa - pb)] \
        + [Lech('docx: thừa phần', f'{ten}:{p}', None, p) for p in sorted(pb - pa)]
    for p in sorted(pa & pb):
        xa, xb = za.read(p), zb.read(p)
        if xa == xb:
            continue
        if p.endswith(('.xml', '.rels')):
            try:
                xa, xb = (che_gio(ET.canonicalize(x.decode('utf-8')), k) for x, k in ((xa, ka), (xb, kb)))
            except (ET.ParseError, UnicodeDecodeError):
                pass
            if xa == xb:
                continue
        out.append(Lech('docx: phần khác', f'{ten}:{p}'))
    return out


def _so_gia_tri(a, b, duong, out):
    if type(a) is not type(b):
        out.append(Lech('JSON: kiểu', duong, a, b))
    elif isinstance(a, dict):
        out += [Lech('JSON: thiếu khóa', f'{duong}.{k}', a[k], None) for k in a if k not in b]
        out += [Lech('JSON: thừa khóa', f'{duong}.{k}', None, b[k]) for k in b if k not in a]
        for k in a:
            if k in b:
                _so_gia_tri(a[k], b[k], f'{duong}.{k}', out)
        if not out and list(a) != list(b):
            out.append(Lech('JSON: thứ tự khóa', duong, list(a), list(b)))
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(Lech('JSON: số phần tử', duong, len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            _so_gia_tri(x, y, f'{duong}[{i}]', out)
    elif a != b:
        out.append(Lech('JSON: giá trị', duong, a, b))


def so_json(a, b, ka=None, kb=None, ten=''):
    """JSON từng byte (sau khi che giờ chạy); lệch → chỉ ra khóa."""
    xa, xb = Path(a).read_bytes(), Path(b).read_bytes()
    try:
        ta, tb = che_gio(xa.decode('utf-8'), ka), che_gio(xb.decode('utf-8'), kb)
    except UnicodeDecodeError:
        return [Lech('JSON: không phải UTF-8', ten)] if xa != xb else []
    if ta == tb:
        return []
    try:
        ga, gb = json.loads(ta), json.loads(tb)
    except ValueError:
        return [Lech('JSON: không đọc được', ten)]
    out = []
    _so_gia_tri(ga, gb, ten, out)
    return out or [Lech('JSON: cách viết', ten)]


DUOI_CHU = {'.txt', '.log', '.md', '.csv'}


def so_tep(a, b, ka=None, kb=None, ten=''):
    a, b = Path(a), Path(b)
    if a.read_bytes() == b.read_bytes():
        return []
    duoi = a.suffix.lower()
    try:
        if duoi in ('.xlsx', '.xlsm'):
            return so_xlsx(a, b, ka, kb, ten)
        if duoi == '.docx':
            return so_docx(a, b, ka, kb, ten)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        return [Lech(f'{duoi[1:]}: không mở được', ten, type(e).__name__, None)]
    if duoi == '.json':
        return so_json(a, b, ka, kb, ten)
    if duoi in DUOI_CHU:
        return so_dong('file chữ', chuan_log(a.read_bytes(), ka), chuan_log(b.read_bytes(), kb))
    return [Lech('byte khác', ten, a.stat().st_size, b.stat().st_size)]


# ---------------------------------------------------------------- cây file
def cay(goc, k=None):
    """{đường dẫn tương đối đã che giờ: Path} mọi file và thư mục (thư mục có '/' cuối) dưới goc; hai tên che thành một thì thêm #2…"""
    goc, out = Path(goc), {}
    for p in sorted(goc.rglob('*')):
        r = p.relative_to(goc).as_posix()
        if any(r == b or r.startswith(b + '/') for b in BO_THU_MUC):
            continue
        ten = che_gio(r, k) + ('/' if p.is_dir() else '')
        n, t = 1, ten
        while t in out:
            n += 1
            t = f'{ten}#{n}'
        out[t] = p
    return out


def _bo_trung_phut(ca, cb):
    """Tên file giờ đến phút (<NGAY_GIO>): hai lượt chạy cùng phút thì lượt sau ghi đè còn một file, qua ranh phút thì ra hai — tùy lúc
    chạy, không phải lệch hai bản. Bên nhiều file hơn chỉ giữ các file mới nhất (theo giờ sửa) cho bằng bên kia, đánh lại #2…"""
    def nhom(c):
        g = {}
        for t, p in c.items():
            g.setdefault(re.sub(r'#\d+$', '', t), []).append((t, p))
        return g
    ga, gb = nhom(ca), nhom(cb)
    for ten in set(ga) & set(gb):
        if '<NGAY_GIO>' not in ten or ten.endswith('/') or len(ga[ten]) == len(gb[ten]):
            continue
        c, ds, n = (ca, ga[ten], len(gb[ten])) if len(ga[ten]) > len(gb[ten]) else (cb, gb[ten], len(ga[ten]))
        giu = sorted(sorted(ds, key=lambda x: x[1].stat().st_mtime_ns)[-n:], key=lambda x: str(x[1]))
        for t, _ in ds:
            del c[t]
        for i, (_, p) in enumerate(giu):
            c[ten if i == 0 else f'{ten}#{i + 1}'] = p
    return ca, cb


def so_cay(a, b, ka=None, kb=None):
    """Hai cây thư mục → ([Lech], số file đã so)."""
    ca, cb = _bo_trung_phut(*(cay(a, ka), cay(b, kb)))
    out = [Lech('cây: thiếu', t, t, None) for t in ca if t not in cb] + [Lech('cây: thừa', t, None, t) for t in cb if t not in ca]
    chung = [t for t in ca if t in cb and not t.endswith('/')]
    for t in chung:
        out += so_tep(ca[t], cb[t], ka, kb, t)
    return out, len(chung)


# ---------------------------------------------------------------- in
_SO = re.compile(r'\d+')


def kin_cho(cho):
    """Chỗ lệch không lộ dữ liệu: tên file / khóa có chữ số thay bằng <…> (mã hồ sơ), giữ tọa độ ô và số dòng."""
    dau, vach, o = cho.rpartition('!')
    if vach and re.fullmatch(r'[A-Z]+\d+', o):
        return f'{kin_cho(dau)}!{o}'
    return cho if re.fullmatch(r'dòng \d+', cho) else re.sub(r'[^/.\[\]\\]*\d[^/.\[\]\\]*', '<…>', cho)


def bo_gia_tri(ds):
    return [Lech(x.loai, kin_cho(x.cho)) for x in ds]


def in_lech(ds, kin=False, toi_da=3, ra=print):
    """Mỗi loại lệch một dòng: số lượng + vài chỗ (kin: không in giá trị)."""
    theo = Counter(x.loai for x in ds)
    for loai, n in sorted(theo.items(), key=lambda x: -x[1]):
        ra(f'  ✗ {loai}: {n}')
        for x in [x for x in ds if x.loai == loai][:toi_da]:
            ra(f'      {kin_cho(x.cho) if kin else x.cho}')
            if not kin and (x.a is not None or x.b is not None):
                ra(f'        A {str(x.a)[:300]}')
                ra(f'        B {str(x.b)[:300]}')
