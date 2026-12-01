"""Đếm tuyến của máy chủ trung tâm từ MÃ: bản Python (decorator của trung_tam/routers/*.py) so với ba bảng tĩnh của cửa Rust
(rust/crates/may_chu/src: tuyen::BANG — đọc, tuyen_ghi::BANG — ghi, tep::BANG — tệp). Chỉ đọc mã nguồn, không nạp máy chủ, không cần CSDL.

    python -X utf8 scripts/dem_tuyen.py              tóm tắt + tuyến Python chưa có bản Rust + tuyến Rust không khớp tuyến Python nào
    python -X utf8 scripts/dem_tuyen.py markdown     bảng số tuyến để dán vào docs/may-chu-trung-tam.md mục 10 (tests/test_dem_tuyen.py so)
    python -X utf8 scripts/dem_tuyen.py tuyen        bảng Markdown mọi tuyến: tuyến — bản Rust — công tắc mặc định

Tuyến = (phương thức, đường dẫn); api_route GET + HEAD tính một tuyến GET (cửa Rust chỉ nhận GET, HEAD về Python). Hai bản khớp nhau khi
cùng phương thức và cùng đường dẫn sau khi bỏ tên tham số ({id_} = {id}, {dia_ban:path} = {ma}, {duong:path} = {*} — chỗ nào nhận cả dấu
`/` là việc của từng bảng Rust). Dạng khai báo lạ (router ngoài CAC_ROUTER, tiền tố không phải chuỗi, bảng BANG có phần tử không phải
macro quen) thì dừng với câu báo (mã thoát 2), không đếm sai lặng lẽ. Mã thoát 1 khi có tuyến Rust không khớp tuyến Python nào — hiện
chưa tuyến nào bỏ bản Python; khi bắt đầu xóa bản Python của tuyến đã xong (docs/may-chu-trung-tam.md mục 10, Tiêu chí xong của một
tuyến) thì đổi quy tắc này cùng lúc. Tuyến mới CHỈ có bản Rust (khai `chi_rust` trong tuyen_ghi! — vd POST /tho/viec/{id}/anh-xong,
01/12/2026) đếm riêng (`chi_rust`), không tính là lệch; khai `chi_rust` mà bản Python lại có tuyến đó thì dừng (mã thoát 2).

Công tắc mặc định (rust/crates/may_chu/src/cong_tac.rs): tuyến đọc chạy bản Rust khi cửa bật; tuyến ghi (và GET có ghi CSDL) về Python
tới khi file công tắc có dòng `rust <tuyến>` / `rust ghi *`. Chế độ đang bật trên máy chủ thật nằm ở file công tắc của máy đó, script
này không biết."""

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
PHUONG_THUC = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')
CUA = 'rust/crates/may_chu/src'
# nhóm → (file, macro, phần tử có phương thức đứng đầu)
BANG_RUST = {'đọc': (f'{CUA}/tuyen/mod.rs', 'tuyen', False), 'ghi': (f'{CUA}/tuyen_ghi/mod.rs', 'tuyen_ghi', True),
             'tệp': (f'{CUA}/tep/mod.rs', 'tuyen_tep', False)}
DANG_KY_LA = {'add_api_route', 'add_route', 'add_websocket_route', 'mount', 'websocket', 'route'}


class LoiDem(Exception):
    """Mã khai báo tuyến theo dạng script chưa biết đọc."""


def chuan(duong):
    """Đường dẫn bỏ tên tham số: {id_} / {id} / {ma} / {duong:path} / {*} → {}."""
    return re.sub(r'\{[^{}]*\}', '{}', duong)


def _chuoi(n, noi):
    if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
        raise LoiDem(f'{noi}: chỗ này phải là chuỗi viết thẳng')
    return n.value


def tuyen_python(goc=GOC):
    """[(phương thức, đường dẫn đủ tiền tố, file)] của mọi router trong ung_dung.CAC_ROUTER."""
    tt = goc / 'trung_tam'
    ud = ast.parse((tt / 'ung_dung.py').read_text(encoding='utf-8'))
    ds = [n.value for n in ast.walk(ud) if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'CAC_ROUTER' for t in n.targets)]
    if len(ds) != 1 or not isinstance(ds[0], ast.Tuple) or not all(isinstance(x, ast.Name) for x in ds[0].elts):
        raise LoiDem('trung_tam/ung_dung.py: CAC_ROUTER không còn là một bộ tên mô-đun')
    for n in ast.walk(ud):
        if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'include_router' and (len(n.args) != 1 or n.keywords):
            raise LoiDem(f'trung_tam/ung_dung.py:{n.lineno}: include_router có tham số thêm (tiền tố?)')
    dang_mo = {x.id for x in ds[0].elts}
    kq = []
    for tep in sorted(tt.rglob('*.py')):
        ten = tep.relative_to(goc).as_posix()
        cay = ast.parse(tep.read_text(encoding='utf-8'))
        router = {}
        for n in ast.walk(cay):
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', '') == 'APIRouter':
                tien_to = [k.value for k in n.value.keywords if k.arg == 'prefix']
                if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name):
                    raise LoiDem(f'{ten}:{n.lineno}: APIRouter không gán vào một tên biến')
                router[n.targets[0].id] = _chuoi(tien_to[0], f'{ten}:{n.lineno} prefix') if tien_to else ''
            elif isinstance(n, ast.Call) and getattr(n.func, 'attr', '') in DANG_KY_LA:
                raise LoiDem(f'{ten}:{n.lineno}: đăng ký tuyến bằng {n.func.attr} — script chưa biết đếm dạng này')
        if not router:
            continue
        if tep.parent != tt / 'routers' or tep.stem not in dang_mo:
            raise LoiDem(f'{ten}: có APIRouter nhưng không nằm trong ung_dung.CAC_ROUTER')
        dang_mo.discard(tep.stem)
        for n in ast.walk(cay):
            for d in getattr(n, 'decorator_list', []) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else []:
                if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and getattr(d.func.value, 'id', None) in router):
                    continue
                noi = f'{ten}:{d.lineno}'
                if d.func.attr == 'api_route':
                    pt = [_chuoi(x, noi) for k in d.keywords if k.arg == 'methods' and isinstance(k.value, ast.List) for x in k.value.elts]
                    pt = [p for p in pt if p != 'HEAD']
                else:
                    pt = [d.func.attr.upper()]
                if len(pt) != 1 or pt[0] not in PHUONG_THUC or not d.args:
                    raise LoiDem(f'{noi}: decorator tuyến dạng lạ (@{d.func.value.id}.{d.func.attr})')
                kq.append((pt[0], router[d.func.value.id] + _chuoi(d.args[0], noi), ten))
    if dang_mo:
        raise LoiDem(f'trung_tam/ung_dung.py: CAC_ROUTER nêu mô-đun không có APIRouter trong trung_tam/routers: {sorted(dang_mo)}')
    return kq


def _tach(chu):
    """Cắt theo dấu phẩy ngoài cùng (ngoài chuỗi, ngoài ngoặc), bỏ chú thích `//`; phần rỗng bỏ."""
    ra, buf, sau, i = [], [], 0, 0
    while i < len(chu):
        c = chu[i]
        if c == '"':
            j = i + 1
            while j < len(chu) and chu[j] != '"':
                j += 2 if chu[j] == '\\' else 1
            buf.append(chu[i:j + 1])
            i = j + 1
            continue
        if chu.startswith('//', i):
            i = chu.find('\n', i) if '\n' in chu[i:] else len(chu)
            continue
        sau += c in '([{'
        sau -= c in ')]}'
        if c == ',' and sau == 0:
            ra.append(''.join(buf).strip())
            buf = []
        else:
            buf.append(c)
        i += 1
    return [x for x in ra + [''.join(buf).strip()] if x]


def tuyen_rust(goc=GOC):
    """[(nhóm, phương thức, đường dẫn, công tắc 'đọc' | 'ghi')] theo thứ tự ba bảng BANG."""
    kq = []
    for nhom, (tep, macro, co_pt) in BANG_RUST.items():
        chu = (goc / tep).read_text(encoding='utf-8')
        m = re.findall(r'^pub const BANG: &\[\w+\] = &\[\n(.*?)^\];', chu, re.S | re.M)
        if len(m) != 1:
            raise LoiDem(f'{tep}: không tìm được đúng một bảng `pub const BANG: &[…] = &[ … ];`')
        for pt in _tach(m[0]):
            goi = re.fullmatch(rf'{macro}!\((.*)\)', pt, re.S)
            ts = _tach(goi.group(1)) if goi else []
            pthuc = ts.pop(0) if co_pt and ts else 'GET'
            if not ts or pthuc not in PHUONG_THUC or not re.fullmatch(r'"/[^"\\]*"', ts[0]):
                raise LoiDem(f'{tep}: phần tử của BANG không phải `{macro}!({"PHƯƠNG_THỨC, " if co_pt else ""}"/đường", …)`: {pt[:80]!r}')
            ct = 'chỉ Rust' if 'chi_rust' in ts[1:] else 'ghi' if nhom == 'ghi' or 'ghi' in ts[1:] else 'đọc'
            kq.append((nhom, pthuc, ts[0][1:-1], ct))
    return kq


def dem(goc=GOC):
    """{'python': [(pt, đường, file)], 'rust': [(nhóm, pt, đường, công tắc)], 'chua': tuyến Python chưa có bản Rust, 'la': tuyến Rust
    không khớp tuyến Python nào, 'chi_rust': tuyến khai chỉ có bản Rust, 'so': các con số}."""
    py, tat_ca = tuyen_python(goc), tuyen_rust(goc)
    rs = [x for x in tat_ca if x[3] != 'chỉ Rust']
    chi = [x for x in tat_ca if x[3] == 'chỉ Rust']
    khoa_py = Counter((pt, chuan(d)) for pt, d, _ in py)
    khoa_rs = Counter((pt, chuan(d)) for _, pt, d, _ in rs)
    trung = [f'{pt} {d}' for (pt, d), n in (khoa_py + khoa_rs).items() if max(khoa_py[pt, d], khoa_rs[pt, d]) > 1]
    if trung:
        raise LoiDem(f'tuyến khai hai lần trong cùng một bản (sau khi bỏ tên tham số): {sorted(trung)}')
    co_py = [f'{pt} {d}' for _, pt, d, _ in chi if (pt, chuan(d)) in khoa_py]
    if co_py:
        raise LoiDem(f'tuyến khai chi_rust mà bản Python cũng có: {sorted(co_py)}')
    nhom = Counter(n for n, *_ in rs)
    so = {'python': len(py), **{f'python_{p}': n for p, n in sorted(Counter(pt for pt, *_ in py).items(), key=lambda x: PHUONG_THUC.index(x[0]))},
          'rust': len(rs), **{f'rust_{n}': nhom[n] for n in BANG_RUST}, 'chi_rust': len(chi)}
    kq = {'python': py, 'rust': rs, 'chua': [x for x in py if (x[0], chuan(x[1])) not in khoa_rs],
          'la': [x for x in rs if (x[1], chuan(x[2])) not in khoa_py], 'chi_rust': chi}
    so['chua'] = len(kq['chua'])
    return {**kq, 'so': so}


def markdown(kq):
    """Bảng số tuyến của docs/may-chu-trung-tam.md mục 10 — đổi chữ ở đây thì sửa tài liệu theo."""
    so = kq['so']
    dong = [('Máy chủ Python (`trung_tam/routers/`)', so['python'])]
    dong += [(f'Cửa Rust — tuyến {n} (`{Path(BANG_RUST[n][0]).parent.name}::BANG`)', so[f'rust_{n}']) for n in BANG_RUST]
    dong += [('Cửa Rust — tuyến chỉ có bản Rust (không có bản Python)', so['chi_rust']), ('Tuyến Python chưa có bản Rust', so['chua'])]
    return '\n'.join(['| Nhóm | Số tuyến |', '|---|---:|'] + [f'| {a} | {b} |' for a, b in dong])


def bang_tuyen(kq):
    co = {(pt, chuan(d)): (nhom, ct) for nhom, pt, d, ct in kq['rust']}
    dong = ['| Tuyến | Bản Rust | Công tắc mặc định |', '|---|---|---|']
    for pt, d, _ in sorted(kq['python'], key=lambda x: (x[1], PHUONG_THUC.index(x[0]))):
        nhom, ct = co.get((pt, chuan(d)), ('—', ''))
        dong.append(f'| `{pt} {d}` | {nhom} | {"" if not ct else "Rust" if ct == "đọc" else "Python"} |')
    return '\n'.join(dong)


def tom_tat(kq):
    so = kq['so']
    ra = [f'Tuyến máy chủ Python (trung_tam/routers): {so["python"]} — '
          + ', '.join(f'{p} {so[f"python_{p}"]}' for p in PHUONG_THUC if f'python_{p}' in so),
          f'Đã có bản Rust (cửa rust/crates/may_chu): {so["rust"]} — ' + ', '.join(f'{n} {so[f"rust_{n}"]}' for n in BANG_RUST),
          f'Tuyến chỉ có bản Rust: {so["chi_rust"]}']
    ra += [f'  {pt} {d}    (bảng {nhom})' for nhom, pt, d, _ in kq['chi_rust']]
    ra.append(f'Tuyến Python chưa có bản Rust: {so["chua"]}')
    ra += [f'  {pt} {d}    ({tep})' for pt, d, tep in sorted(kq['chua'], key=lambda x: (x[2], x[1], x[0]))]
    ra.append(f'Tuyến Rust không khớp tuyến Python nào: {len(kq["la"])}')
    ra += [f'  {pt} {d}    (bảng {nhom})' for nhom, pt, d, _ in kq['la']]
    return '\n'.join(ra)


def main(argv=None, goc=GOC):
    ap = argparse.ArgumentParser(description='Đếm tuyến máy chủ trung tâm từ mã: bản Python so với ba bảng BANG của cửa Rust.')
    ap.add_argument('dang', nargs='?', default='tom-tat', choices=('tom-tat', 'markdown', 'tuyen'),
                    help='tom-tat (mặc định): số + danh sách lệch; markdown: bảng số tuyến cho tài liệu; tuyen: bảng mọi tuyến')
    a = ap.parse_args(argv)
    try:
        kq = dem(goc)
    except LoiDem as e:
        print(f'✗ Không đếm được: {e}', file=sys.stderr)
        return 2
    print({'tom-tat': tom_tat, 'markdown': markdown, 'tuyen': bang_tuyen}[a.dang](kq))
    return 1 if kq['la'] else 0


if __name__ == '__main__':
    sys.exit(main())
