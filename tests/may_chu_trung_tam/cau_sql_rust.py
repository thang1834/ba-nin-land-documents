"""Thu mọi câu SQL tĩnh của cửa Rust từ MÃ NGUỒN (crate dùng sqlx: rust/crates/may_chu, rust/crates/kho_drive) — test_cau_sql_rust.py
cho PostgreSQL của CSDL thử chuẩn bị (PREPARE) từng câu để bắt sai tên bảng / cột / kiểu sau mỗi migration sqlx.

Rust viết SQL dạng chuỗi (`sqlx::query("…")`, `concat!(…)`, macro tự viết như `chon!(…)`, `cot_don!()`, `sql_gio!(…)`), không có macro kiểm
lúc dựng. Ở đây đọc mã Rust thành token (bỏ chú thích), tự mở `concat!` và macro_rules của crate (dạng không lặp `$(…)*`, mảnh literal /
expr / tt / ident) rồi lấy:
- mọi biểu thức chuỗi (chuỗi, `concat!`, macro ra chuỗi) đứng ngoài biểu thức chuỗi khác mà mở đầu bằng SELECT / INSERT / UPDATE /
  DELETE / WITH — câu trong hằng, biến `let sql = …`, mảng câu, đối số của hàm nhận câu;
- mọi biểu thức chuỗi là đối số đầu của `sqlx::query` / `query_as` / `query_scalar` (kể cả câu không mở đầu bằng các chữ trên);
- đầu câu `QueryBuilder::new(…)` (riêng một loại: test nối đuôi cho đủ câu, phần điều kiện ghép thêm lúc chạy chưa phủ);
- câu dựng động (chuỗi định dạng `format!` mở đầu bằng chữ SQL, `sqlx::AssertSqlSafe(…)`) — chỉ ghi lại để test buộc liệt kê biến thể.
Lời gọi sqlx có đối số đầu là tên (biến / hằng / phần tử mảng) thì câu nằm ở chỗ gán, đã thu ở trên; `Thu.loi_goi` đếm lời gọi theo dạng.
Dạng mã lạ (macro không mở được, đối số đầu không thuộc dạng nào) thì báo trong `Thu.la`, test dừng — không bỏ sót lặng lẽ."""

import re
from dataclasses import dataclass, field
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
CRATE_SQLX = ('may_chu', 'kho_drive', 'csdl')        # crate có sqlx trong Cargo.toml
DAU_SQL = re.compile(r'\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b(?!\s*/)', re.IGNORECASE)     # "DELETE /b/{id}" là tuyến, không phải câu
HAM_SQLX = {'query', 'query_as', 'query_scalar'}
MACRO_DINH_DANG = {'format', 'format_args', 'write', 'writeln', 'print', 'println', 'eprint', 'eprintln', 'panic', 'ghi'}
MO, DONG = '([{', ')]}'


# ------------------------------------------------------------------------------------------------------------ token
@dataclass(frozen=True)
class Tk:
    loai: str        # chuoi | bchuoi | kytu | so | ten | doi_song | dau
    gt: str
    dong: int


_TEN = re.compile(r'[^\W\d]\w*')
_SO = re.compile(r'\d\w*(?:\.\d\w*)?')
_THOAT = {'n': '\n', 'r': '\r', 't': '\t', '\\': '\\', '0': '\0', "'": "'", '"': '"'}


def _doc_thoat(s, i):
    """s[i] là ký tự sau dấu `\\` của chuỗi thường → (chuỗi ra, vị trí kế)."""
    c = s[i]
    if c in _THOAT:
        return _THOAT[c], i + 1
    if c == 'x':
        return chr(int(s[i + 1:i + 3], 16)), i + 3
    if c == 'u':
        het = s.index('}', i)
        return chr(int(s[i + 2:het], 16)), het + 1
    if c == '\n' or c == '\r':        # `\` cuối dòng: bỏ xuống dòng và khoảng trắng đầu dòng sau
        i += 1
        while i < len(s) and s[i] in ' \t\r\n':
            i += 1
        return '', i
    raise ValueError(f'thoát lạ \\{c}')


def tach_token(s):
    ra, i, dong, n = [], 0, 1, len(s)
    while i < n:
        c = s[i]
        if c == '\n':
            dong += 1
            i += 1
        elif c.isspace():
            i += 1
        elif s.startswith('//', i):
            i = s.find('\n', i)
            i = n if i < 0 else i
        elif s.startswith('/*', i):
            sau, j = 1, i + 2
            while sau:
                if s.startswith('/*', j):
                    sau, j = sau + 1, j + 2
                elif s.startswith('*/', j):
                    sau, j = sau - 1, j + 2
                else:
                    j += 1
            dong += s.count('\n', i, j)
            i = j
        elif (m := re.match(r'(b|c)?r(#*)"', s[i:i + 300])):          # chuỗi thô r"…" / r#"…"#
            dau = m.group(0)
            ket = '"' + m.group(2)
            j = s.index(ket, i + len(dau))
            ra.append(Tk('bchuoi' if m.group(1) == 'b' else 'chuoi', s[i + len(dau):j], dong))
            dong += s.count('\n', i, j)
            i = j + len(ket)
        elif c == '"' or (c in 'bc' and i + 1 < n and s[i + 1] == '"'):
            loai = 'bchuoi' if c == 'b' else 'chuoi'
            j = i + (1 if c == '"' else 2)
            phan = []
            while s[j] != '"':
                if s[j] == '\\':
                    x, j = _doc_thoat(s, j + 1)
                    phan.append(x)
                else:
                    phan.append(s[j])
                    j += 1
            ra.append(Tk(loai, ''.join(phan), dong))
            dong += s.count('\n', i, j)
            i = j + 1
        elif c == "'" or (c == 'b' and s.startswith("b'", i)):
            j = i + (1 if c == "'" else 2)
            if s[j] == '\\':
                k = s.index("'", j + 2)
                ra.append(Tk('kytu', _doc_thoat(s, j + 1)[0], dong))
                i = k + 1
            elif j + 1 < n and s[j + 1] == "'":
                ra.append(Tk('kytu', s[j], dong))
                i = j + 2
            else:                                                       # vòng đời 'a
                m = _TEN.match(s, j)
                ra.append(Tk('doi_song', m.group(0), dong))
                i = m.end()
        elif s.startswith('r#', i) and _TEN.match(s, i + 2):
            m = _TEN.match(s, i + 2)
            ra.append(Tk('ten', m.group(0), dong))
            i = m.end()
        elif (m := _TEN.match(s, i)):
            ra.append(Tk('ten', m.group(0), dong))
            i = m.end()
        elif (m := _SO.match(s, i)):
            ra.append(Tk('so', m.group(0), dong))
            i = m.end()
        else:
            ra.append(Tk('dau', c, dong))
            i += 1
    return ra


def dong_ngoac(tk, i):
    """tk[i] là ngoặc mở → chỉ số ngoặc đóng tương ứng."""
    sau = 0
    for j in range(i, len(tk)):
        if tk[j].loai == 'dau' and tk[j].gt in MO:
            sau += 1
        elif tk[j].loai == 'dau' and tk[j].gt in DONG:
            sau -= 1
            if sau == 0:
                return j
    raise ValueError('ngoặc không đóng')


def la(tk, i, loai, gt=None):
    return i < len(tk) and tk[i].loai == loai and (gt is None or tk[i].gt == gt)


def bo_duong(tk, i):
    """Bỏ tiền tố đường dẫn `a::b::` (crate::, super::, rd::…) bắt đầu ở tk[i] → chỉ số token sau nó."""
    while la(tk, i, 'ten') and la(tk, i + 1, 'dau', ':') and la(tk, i + 2, 'dau', ':') and la(tk, i + 3, 'ten'):
        i += 3
    return i


def tach_doi_so(tk):
    """Danh sách token (không gồm ngoặc ngoài) → các đối số tách ở dấu phẩy cấp ngoài cùng."""
    ra, cur, i = [], [], 0
    while i < len(tk):
        if la(tk, i, 'dau') and tk[i].gt in MO:
            j = dong_ngoac(tk, i)
            cur.extend(tk[i:j + 1])
            i = j + 1
            continue
        if la(tk, i, 'dau', ','):
            ra.append(cur)
            cur = []
        else:
            cur.append(tk[i])
        i += 1
    if cur:
        ra.append(cur)
    return ra


# ------------------------------------------------------------------------------------------------------------ macro_rules
class KhongMo(Exception):
    """Macro / biểu thức không mở được thành chuỗi."""


@dataclass
class Macro:
    ten: str
    tep: Path
    luat: list           # [(mẫu, thân)] — list token, không gồm ngoặc ngoài


def doc_macro(tk, i, tep):
    """tk[i] = `macro_rules` → (Macro, chỉ số sau định nghĩa)."""
    ten = tk[i + 2].gt
    mo = i + 3
    het = dong_ngoac(tk, mo)
    than = tk[mo + 1:het]
    luat, j = [], 0
    while j < len(than):
        if la(than, j, 'dau', ';'):
            j += 1
            continue
        k = dong_ngoac(than, j)
        mau = than[j + 1:k]
        assert la(than, k + 1, 'dau', '=') and la(than, k + 2, 'dau', '>'), f'{tep}: macro {ten} dạng lạ'
        m = dong_ngoac(than, k + 3)
        luat.append((mau, than[k + 4:m]))
        j = m + 1
    sau = het + 1 + (1 if la(tk, het + 1, 'dau', ';') else 0)
    return Macro(ten, tep, luat), sau


def _khop(mau, vao):
    """Khớp lời gọi `vao` với mẫu `mau` (không hỗ trợ lặp) → {tên: token} hoặc None."""
    bat, i, j = {}, 0, 0
    while i < len(mau):
        t = mau[i]
        if t.loai == 'dau' and t.gt == '$':
            if la(mau, i + 1, 'dau', '('):
                raise KhongMo('macro có lặp $(…)')
            ten, kieu = mau[i + 1].gt, mau[i + 3].gt
            i += 4
            if kieu in ('literal', 'ident'):
                if j < len(vao) and la(vao, j, 'dau', '-') and kieu == 'literal':
                    bat[ten], j = vao[j:j + 2], j + 2
                elif j < len(vao) and vao[j].loai in (('chuoi', 'bchuoi', 'so', 'kytu') if kieu == 'literal' else ('ten',)):
                    bat[ten], j = vao[j:j + 1], j + 1
                else:
                    return None
            elif kieu == 'tt':
                if j >= len(vao):
                    return None
                k = dong_ngoac(vao, j) if vao[j].loai == 'dau' and vao[j].gt in MO else j
                bat[ten], j = vao[j:k + 1], k + 1
            elif kieu in ('expr', 'path', 'ty'):
                k = j
                while k < len(vao) and not (vao[k].loai == 'dau' and vao[k].gt in ',;'):
                    k = dong_ngoac(vao, k) + 1 if vao[k].loai == 'dau' and vao[k].gt in MO else k + 1
                if k == j:
                    return None
                bat[ten], j = vao[j:k], k
            else:
                raise KhongMo(f'mảnh macro lạ :{kieu}')
        else:
            if j >= len(vao) or (vao[j].loai, vao[j].gt) != (t.loai, t.gt):
                return None
            i, j = i + 1, j + 1
    return bat if j == len(vao) else None


def _thay(than, bat):
    ra, i = [], 0
    while i < len(than):
        t = than[i]
        if t.loai == 'dau' and t.gt == '$' and la(than, i + 1, 'ten'):
            ten = than[i + 1].gt
            if ten == 'crate':
                i += 2
                if la(than, i, 'dau', ':') and la(than, i + 1, 'dau', ':'):
                    i += 2
                continue
            if ten not in bat:
                raise KhongMo(f'${ten} không có trong mẫu')
            ra.extend(bat[ten])
            i += 2
        elif t.loai == 'dau' and t.gt == '$':
            raise KhongMo('macro có lặp $(…)')
        else:
            ra.append(t)
            i += 1
    return ra


# ------------------------------------------------------------------------------------------------------------ tính chuỗi
class Crate:
    def __init__(self, ten, nguon=None):
        """nguon = {đường dẫn: mã} (test); mặc định đọc mọi .rs dưới rust/crates/<ten>/src."""
        if nguon is None:
            nguon = {p: p.read_text(encoding='utf-8') for p in sorted((GOC / 'rust' / 'crates' / ten / 'src').rglob('*.rs'))}
        self.ten = ten
        self.tep = {p: tach_token(s) for p, s in nguon.items()}
        self.macro = {}                                   # tên → [Macro]
        for p, tk in self.tep.items():
            i = 0
            while i < len(tk):
                if la(tk, i, 'ten', 'macro_rules') and la(tk, i + 1, 'dau', '!'):
                    m, i = doc_macro(tk, i, p)
                    self.macro.setdefault(m.ten, []).append(m)
                else:
                    i += 1
        self._stopped, self._bi_danh = {}, {}
        for p, tk in self.tep.items():
            self._stopped[p], self._bi_danh[p] = self._dung_tu(tk)

    @staticmethod
    def _dung_tu(tk):
        """`use …::mod::ten;` / `use …::mod::{a, b as c};` của tệp → ({tên dùng trong tệp: mod}, {bí danh: tên gốc})."""
        ra, bi_danh, i = {}, {}, 0
        while i < len(tk):
            if la(tk, i, 'ten', 'use'):
                j = i
                while not la(tk, j, 'dau', ';'):
                    j += 1
                duong = tk[i + 1:j]
                cuoi_mod = None
                for k, t in enumerate(duong):
                    if t.loai == 'ten' and la(duong, k + 1, 'dau', ':'):
                        cuoi_mod = t.gt
                    elif t.loai == 'ten' and cuoi_mod and t.gt != 'as':
                        if la(duong, k + 1, 'ten', 'as'):        # `goc as bi_danh`: tệp chỉ thấy bí danh
                            continue
                        if la(duong, k - 1, 'ten', 'as'):
                            bi_danh[t.gt] = duong[k - 2].gt
                        ra.setdefault(t.gt, cuoi_mod)
                i = j
            i += 1
        return ra, bi_danh

    def tim_macro(self, ten, tep):
        cung = [m for m in self.macro.get(ten, ()) if m.tep == tep]
        if cung:
            return cung[-1]
        ds = self.macro.get(self._bi_danh.get(tep, {}).get(ten, ten))      # `use …::{goc as ten}` → macro goc
        if not ds:
            return None
        if len(ds) == 1:
            return ds[0]
        mod = self._stopped[tep].get(ten)
        hop = [m for m in ds if mod and (m.tep.stem == mod or (m.tep.stem == 'mod' and m.tep.parent.name == mod))]
        if len(hop) == 1:
            return hop[0]
        raise KhongMo(f'macro {ten}! có nhiều định nghĩa, không biết chọn cái nào cho {tep.name}')

    def la_macro_chuoi(self, ten, tep):
        return ten == 'concat' or self.tim_macro(ten, tep) is not None

    def gia_tri(self, tk, tep, sau=0):
        """Toàn bộ `tk` là MỘT biểu thức chuỗi → chuỗi; không phải → KhongMo."""
        if sau > 40:
            raise KhongMo('macro lồng quá sâu')
        if len(tk) == 1 and tk[0].loai == 'chuoi':
            return tk[0].gt
        if len(tk) == 1 and tk[0].loai in ('so', 'kytu'):
            return tk[0].gt
        if len(tk) == 1 and tk[0].loai == 'ten' and tk[0].gt in ('true', 'false'):
            return tk[0].gt
        i = bo_duong(tk, 0)
        if la(tk, i, 'ten') and la(tk, i + 1, 'dau', '!') and la(tk, i + 2, 'dau') and tk[i + 2].gt in MO:
            het = dong_ngoac(tk, i + 2)
            if het != len(tk) - 1:
                raise KhongMo('còn token sau macro')
            ten, vao = tk[i].gt, tk[i + 3:het]
            if ten == 'concat':
                return ''.join(self.gia_tri(a, tep, sau + 1) for a in tach_doi_so(vao))
            m = self.tim_macro(ten, tep)
            if m is None:
                raise KhongMo(f'{ten}! không phải macro ra chuỗi')
            for mau, than in m.luat:
                bat = _khop(mau, vao)
                if bat is not None:
                    return self.gia_tri(_thay(than, bat), m.tep, sau + 1)
            raise KhongMo(f'{ten}!: không luật nào khớp')
        raise KhongMo('không phải biểu thức chuỗi')


# ------------------------------------------------------------------------------------------------------------ thu câu
@dataclass
class Cau:
    sql: str
    noi: list = field(default_factory=list)       # ["crate/src/…rs:dòng", …]


@dataclass
class Thu:
    tinh: dict = field(default_factory=dict)            # sql → Cau: câu tĩnh, chuẩn bị nguyên câu
    dau_qb: dict = field(default_factory=dict)          # sql → Cau: đầu câu QueryBuilder::new(…)
    dong: list = field(default_factory=list)            # [(nơi, mẫu)] chuỗi định dạng / AssertSqlSafe
    loi_goi: dict = field(default_factory=dict)         # dạng đối số đầu của lời gọi sqlx → số lời gọi
    la: list = field(default_factory=list)              # dạng mã lạ, test dừng

    def them(self, kho, sql, noi):
        kho.setdefault(sql, Cau(sql)).noi.append(noi)


def _het_bieu_thuc(tk, i):
    """Biểu thức chuỗi bắt đầu ở tk[i] (chuỗi, hoặc [đường dẫn::]macro!(…)) → chỉ số sau nó, hoặc None."""
    if tk[i].loai == 'chuoi':
        return i + 1
    j = bo_duong(tk, i)
    if la(tk, j, 'ten') and la(tk, j + 1, 'dau', '!') and la(tk, j + 2, 'dau') and tk[j + 2].gt in MO:
        return dong_ngoac(tk, j + 2) + 1
    return None


def _dau_doi_so_sqlx(tk):
    """Chỉ số token đầu của đối số đầu mỗi lời gọi sqlx::query* (…) và QueryBuilder::new(…) → (loại, chỉ số ngoặc mở)."""
    ra = {}
    for i in range(len(tk) - 4):
        if la(tk, i, 'ten', 'sqlx') and la(tk, i + 1, 'dau', ':') and la(tk, i + 2, 'dau', ':') and la(tk, i + 3, 'ten') \
                and tk[i + 3].gt in HAM_SQLX:
            j = i + 4
            if la(tk, j, 'dau', ':') and la(tk, j + 1, 'dau', ':') and la(tk, j + 2, 'dau', '<'):
                sau, j = 0, j + 2
                while True:
                    if la(tk, j, 'dau', '<'):
                        sau += 1
                    elif la(tk, j, 'dau', '>'):
                        sau -= 1
                        if sau == 0:
                            break
                    j += 1
                j += 1
            if la(tk, j, 'dau', '('):
                ra[j + 1] = ('sqlx', j)
        elif la(tk, i, 'ten', 'QueryBuilder') and la(tk, i + 1, 'dau', ':') and la(tk, i + 2, 'dau', ':') \
                and la(tk, i + 3, 'ten', 'new') and la(tk, i + 4, 'dau', '('):
            ra[i + 5] = ('qb', i + 4)
    return ra


def phan_loai_dau(tk, i, het):
    """Đối số đầu tk[i:het] của lời gọi sqlx → dạng."""
    a = tk[i:het]
    if len(a) >= 1 and la(a, 0, 'ten', 'sqlx') and any(t.gt == 'AssertSqlSafe' for t in a[:4]):
        return 'động (AssertSqlSafe)'
    if all(t.loai == 'ten' or (t.loai == 'dau' and t.gt in ':[]') or t.loai == 'so' for t in a) and a and a[0].loai == 'ten':
        return 'tên (biến / hằng / phần tử mảng)'
    return None


def _mo_mot_buoc(c, tk, i, p):
    """tk[i] là tên macro tự viết gọi `ten!(…)` → (token đã mở, tệp của macro) — một bước, không tính chuỗi; không mở được → None."""
    m = c.tim_macro(tk[i].gt, p)
    if m is None:
        return None
    vao = tk[i + 3:dong_ngoac(tk, i + 2)]
    try:
        for mau, than in m.luat:
            bat = _khop(mau, vao)
            if bat is not None:
                return _thay(than, bat), m.tep
    except KhongMo:
        return None
    return None


def _dem(thu, dang):
    thu.loi_goi[dang] = thu.loi_goi.get(dang, 0) + 1


def _quet(c, thu, tk, p, ten_noi, dong_goi=None):
    """Quét dãy token của tệp p (hay phần đã mở của một macro gọi ở dòng `dong_goi`), ghi câu vào `thu`."""
    dau_goi = _dau_doi_so_sqlx(tk)
    bo_qua = set()                      # chuỗi định dạng của format!(…): câu động, không chuẩn bị nguyên văn
    i = 0
    while i < len(tk):
        t = tk[i]
        noi = f'{ten_noi}:{dong_goi or t.dong}'
        if (la(tk, i, 'dau', '#') and la(tk, i + 1, 'dau', '[') and la(tk, i + 2, 'ten', 'cfg')
                and la(tk, i + 3, 'dau', '(') and la(tk, i + 4, 'ten', 'test') and la(tk, i + 5, 'dau', ')')
                and la(tk, i + 6, 'dau', ']') and la(tk, i + 7, 'ten', 'mod')
                and la(tk, i + 8, 'ten') and la(tk, i + 9, 'dau', '{')):
            # khối #[cfg(test)] mod … { … }: chuỗi ví dụ trong test (so_do.rs: rut_gon) không phải câu SQL thật
            i = dong_ngoac(tk, i + 9) + 1
            continue
        if la(tk, i, 'ten', 'macro_rules') and la(tk, i + 1, 'dau', '!'):
            i = doc_macro(tk, i, p)[1]
            continue
        goi = dau_goi.get(i)
        if goi:
            a = tach_doi_so(tk[goi[1] + 1:dong_ngoac(tk, goi[1])])
            het_dau = i + len(a[0]) if a else i
            hb = _het_bieu_thuc(tk, i) if a else None
            if hb == het_dau and (tk[i].loai == 'chuoi' or c.la_macro_chuoi(_ten_macro(tk, i), p)):
                try:
                    sql = c.gia_tri(tk[i:hb], p)
                except KhongMo as e:
                    thu.la.append(f'{noi}: {e}')
                    i = hb
                    continue
                if goi[0] == 'qb':
                    thu.them(thu.dau_qb, sql, noi)
                    _dem(thu, 'QueryBuilder::new — đầu câu tại chỗ')
                else:
                    thu.them(thu.tinh, sql, noi)
                    _dem(thu, 'chuỗi tại chỗ')
                i = hb
                continue
            if goi[0] == 'qb':
                _dem(thu, 'QueryBuilder::new — đầu câu qua tên')
            else:
                dang = phan_loai_dau(tk, i, het_dau)
                if dang is None:
                    thu.la.append(f'{noi}: đối số đầu của sqlx::{tk[goi[1] - 1].gt} dạng lạ')
                else:
                    _dem(thu, dang)
                    if dang.startswith('động'):
                        thu.dong.append((noi, ' '.join(x.gt for x in tk[i:het_dau])))
        if la(tk, i, 'ten') and la(tk, i + 1, 'dau', '!') and la(tk, i + 2, 'dau') and tk[i + 2].gt in MO:
            ten = tk[i].gt
            hb = dong_ngoac(tk, i + 2) + 1
            if ten in MACRO_DINH_DANG:
                if la(tk, i + 3, 'chuoi'):
                    bo_qua.add(i + 3)
                    if DAU_SQL.match(tk[i + 3].gt):
                        thu.dong.append((noi, tk[i + 3].gt))
            elif c.la_macro_chuoi(ten, p):
                try:
                    sql = c.gia_tri(tk[i:hb], p)
                except KhongMo:
                    mo = _mo_mot_buoc(c, tk, i, p) if ten != 'concat' else None
                    if mo is not None:          # macro ra mảng / nhiều câu (vd hai_cau!): quét phần đã mở thay cho đối số thô
                        _quet(c, thu, mo[0], mo[1], ten_noi, dong_goi or t.dong)
                        i = hb
                        continue
                else:
                    if DAU_SQL.match(sql):
                        thu.them(thu.tinh, sql, noi)
                    i = hb
                    continue
        if t.loai == 'chuoi' and i not in bo_qua and DAU_SQL.match(t.gt):
            thu.them(thu.tinh, t.gt, noi)
        i += 1


def _ten_macro(tk, i):
    return tk[bo_duong(tk, i)].gt


def thu_tat_ca(crate=CRATE_SQLX):
    thu = Thu()
    for ten in crate:
        c = Crate(ten)
        for p, tk in c.tep.items():
            _quet(c, thu, tk, p, p.relative_to(GOC / 'rust' / 'crates').as_posix())
    for sql in list(thu.dau_qb):           # đầu câu QueryBuilder trùng một câu đầy đủ ở chỗ khác → chỉ giữ bên QueryBuilder
        thu.tinh.pop(sql, None)
    return thu

