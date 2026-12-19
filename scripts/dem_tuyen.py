"""Count central-server routes from the CODE: the Python side (decorators in trung_tam/routers/*.py) against the three static
tables of the Rust gateway (rust/crates/may_chu/src: tuyen::BANG — read, tuyen_ghi::BANG — write, tep::BANG — file). Reads source
only; never imports the server and needs no database. Identifiers and comments are English (#1045); the printed output, CLI mode
names and error messages stay Vietnamese because users and docs/may-chu-trung-tam.md section 10 quote them verbatim.

    python -X utf8 scripts/dem_tuyen.py              summary + Python routes with no Rust twin + Rust routes matching no Python route
    python -X utf8 scripts/dem_tuyen.py markdown     route-count table to paste into docs/may-chu-trung-tam.md section 10 (tests/test_dem_tuyen.py compares)
    python -X utf8 scripts/dem_tuyen.py tuyen        Markdown table of every route: route — Rust table — default switch

A route is (method, path); an api_route with GET + HEAD counts as one GET route (the Rust gateway only takes GET, HEAD goes to
Python). The two sides match when method and path agree after parameter names are dropped ({id_} = {id}, {dia_ban:path} = {ma},
{duong:path} = {*} — which side accepts a `/` is each Rust table's own business). An unfamiliar declaration shape (a router outside
CAC_ROUTER, a non-string prefix, a BANG entry that is not a known macro) stops the run with a message (exit code 2) instead of
miscounting silently. Exit code 1 when a Rust route matches no Python route — no route has dropped its Python side yet; when
deleting the Python side of finished routes starts (docs/may-chu-trung-tam.md section 10, route-done criteria), change this rule
at the same time. Routes that exist ONLY in Rust (declared `chi_rust` in tuyen_ghi! — e.g. POST /tho/viec/{id}/anh-xong,
2026-12-01) are counted separately (`rust_only`), not as drift; declaring `chi_rust` for a route Python also has stops the run
(exit code 2).

Default switch (rust/crates/may_chu/src/cong_tac.rs): read routes run the Rust side when the gateway is on; write routes (and GETs
that write to the database) go to Python until the switch file has a `rust <route>` / `rust ghi *` line. Which mode a real server
runs is in that machine's switch file; this script does not know."""

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')
GATEWAY_SRC = 'rust/crates/may_chu/src'
# group -> (file, macro, whether the entry starts with a method)
RUST_TABLES = {'read': (f'{GATEWAY_SRC}/tuyen/mod.rs', 'tuyen', False),
               'write': (f'{GATEWAY_SRC}/tuyen_ghi/mod.rs', 'tuyen_ghi', True),
               'file': (f'{GATEWAY_SRC}/tep/mod.rs', 'tuyen_tep', False)}
# Vietnamese group labels, used only in the printed output (kept byte-identical for docs and users).
GROUP_LABEL = {'read': 'đọc', 'write': 'ghi', 'file': 'tệp'}
UNKNOWN_REGISTRATION_CALLS = {'add_api_route', 'add_route', 'add_websocket_route', 'mount', 'websocket', 'route'}


class RouteCountError(Exception):
    """Routes are declared in a shape this script does not know how to read."""


def normalize_path(path):
    """Path with parameter names dropped: {id_} / {id} / {ma} / {duong:path} / {*} all become {}."""
    return re.sub(r'\{[^{}]*\}', '{}', path)


def _string_literal(node, where):
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        raise RouteCountError(f'{where}: chỗ này phải là chuỗi viết thẳng')
    return node.value


def python_routes(root=ROOT):
    """[(method, full prefixed path, file)] for every router in ung_dung.CAC_ROUTER."""
    server_dir = root / 'trung_tam'
    app_tree = ast.parse((server_dir / 'ung_dung.py').read_text(encoding='utf-8'))
    assignments = [n.value for n in ast.walk(app_tree)
                   if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'CAC_ROUTER' for t in n.targets)]
    if len(assignments) != 1 or not isinstance(assignments[0], ast.Tuple) \
            or not all(isinstance(x, ast.Name) for x in assignments[0].elts):
        raise RouteCountError('trung_tam/ung_dung.py: CAC_ROUTER không còn là một bộ tên mô-đun')
    for n in ast.walk(app_tree):
        if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'include_router' and (len(n.args) != 1 or n.keywords):
            raise RouteCountError(f'trung_tam/ung_dung.py:{n.lineno}: include_router có tham số thêm (tiền tố?)')
    pending_modules = {x.id for x in assignments[0].elts}
    result = []
    for file_path in sorted(server_dir.rglob('*.py')):
        rel_path = file_path.relative_to(root).as_posix()
        tree = ast.parse(file_path.read_text(encoding='utf-8'))
        routers = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', '') == 'APIRouter':
                prefix_nodes = [k.value for k in n.value.keywords if k.arg == 'prefix']
                if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name):
                    raise RouteCountError(f'{rel_path}:{n.lineno}: APIRouter không gán vào một tên biến')
                routers[n.targets[0].id] = _string_literal(prefix_nodes[0], f'{rel_path}:{n.lineno} prefix') if prefix_nodes else ''
            elif isinstance(n, ast.Call) and getattr(n.func, 'attr', '') in UNKNOWN_REGISTRATION_CALLS:
                raise RouteCountError(f'{rel_path}:{n.lineno}: đăng ký tuyến bằng {n.func.attr} — script chưa biết đếm dạng này')
        if not routers:
            continue
        if file_path.parent != server_dir / 'routers' or file_path.stem not in pending_modules:
            raise RouteCountError(f'{rel_path}: có APIRouter nhưng không nằm trong ung_dung.CAC_ROUTER')
        pending_modules.discard(file_path.stem)
        for n in ast.walk(tree):
            for decorator in getattr(n, 'decorator_list', []) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else []:
                if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                        and getattr(decorator.func.value, 'id', None) in routers):
                    continue
                where = f'{rel_path}:{decorator.lineno}'
                if decorator.func.attr == 'api_route':
                    methods = [_string_literal(x, where) for k in decorator.keywords
                               if k.arg == 'methods' and isinstance(k.value, ast.List) for x in k.value.elts]
                    methods = [m for m in methods if m != 'HEAD']
                else:
                    methods = [decorator.func.attr.upper()]
                if len(methods) != 1 or methods[0] not in METHODS or not decorator.args:
                    raise RouteCountError(f'{where}: decorator tuyến dạng lạ (@{decorator.func.value.id}.{decorator.func.attr})')
                result.append((methods[0], routers[decorator.func.value.id] + _string_literal(decorator.args[0], where), rel_path))
    if pending_modules:
        raise RouteCountError(
            f'trung_tam/ung_dung.py: CAC_ROUTER nêu mô-đun không có APIRouter trong trung_tam/routers: {sorted(pending_modules)}')
    return result


def _split_top_level(text):
    """Split on top-level commas (outside strings and brackets), dropping `//` comments; empty parts are dropped."""
    parts, buffer, depth, index = [], [], 0, 0
    while index < len(text):
        char = text[index]
        if char == '"':
            end = index + 1
            while end < len(text) and text[end] != '"':
                end += 2 if text[end] == '\\' else 1
            buffer.append(text[index:end + 1])
            index = end + 1
            continue
        if text.startswith('//', index):
            index = text.find('\n', index) if '\n' in text[index:] else len(text)
            continue
        depth += char in '([{'
        depth -= char in ')]}'
        if char == ',' and depth == 0:
            parts.append(''.join(buffer).strip())
            buffer = []
        else:
            buffer.append(char)
        index += 1
    return [part for part in parts + [''.join(buffer).strip()] if part]


def rust_routes(root=ROOT):
    """[(group, method, path, switch 'read' | 'write' | 'rust_only')] in the order of the three BANG tables."""
    result = []
    for group, (file_path, macro, has_method) in RUST_TABLES.items():
        text = (root / file_path).read_text(encoding='utf-8')
        matches = re.findall(r'^pub const BANG: &\[\w+\] = &\[\n(.*?)^\];', text, re.S | re.M)
        if len(matches) != 1:
            raise RouteCountError(f'{file_path}: không tìm được đúng một bảng `pub const BANG: &[…] = &[ … ];`')
        for entry in _split_top_level(matches[0]):
            call = re.fullmatch(rf'{macro}!\((.*)\)', entry, re.S)
            args = _split_top_level(call.group(1)) if call else []
            method = args.pop(0) if has_method and args else 'GET'
            if not args or method not in METHODS or not re.fullmatch(r'"/[^"\\]*"', args[0]):
                raise RouteCountError(
                    f'{file_path}: phần tử của BANG không phải `{macro}!({"PHƯƠNG_THỨC, " if has_method else ""}"/đường", …)`: {entry[:80]!r}')
            # 'chi_rust' / 'ghi' are tokens written in the Rust macro call itself, so they stay as-is here.
            switch = 'rust_only' if 'chi_rust' in args[1:] else 'write' if group == 'write' or 'ghi' in args[1:] else 'read'
            result.append((group, method, args[0][1:-1], switch))
    return result


def count_routes(root=ROOT):
    """{'python': [(method, path, file)], 'rust': [(group, method, path, switch)], 'python_only': Python routes with no Rust
    twin, 'unmatched_rust': Rust routes matching no Python route, 'rust_only': routes declared Rust-only, 'counts': the numbers}."""
    python, all_rust = python_routes(root), rust_routes(root)
    rust = [route for route in all_rust if route[3] != 'rust_only']
    rust_only = [route for route in all_rust if route[3] == 'rust_only']
    python_keys = Counter((method, normalize_path(path)) for method, path, _ in python)
    rust_keys = Counter((method, normalize_path(path)) for _, method, path, _ in rust)
    duplicates = [f'{method} {path}' for (method, path), n in (python_keys + rust_keys).items()
                  if max(python_keys[method, path], rust_keys[method, path]) > 1]
    if duplicates:
        raise RouteCountError(f'tuyến khai hai lần trong cùng một bản (sau khi bỏ tên tham số): {sorted(duplicates)}')
    also_python = [f'{method} {path}' for _, method, path, _ in rust_only if (method, normalize_path(path)) in python_keys]
    if also_python:
        raise RouteCountError(f'tuyến khai chi_rust mà bản Python cũng có: {sorted(also_python)}')
    group_counts = Counter(group for group, *_ in rust)
    counts = {'python': len(python),
              **{f'python_{m}': n for m, n in sorted(Counter(method for method, *_ in python).items(),
                                                     key=lambda item: METHODS.index(item[0]))},
              'rust': len(rust), **{f'rust_{group}': group_counts[group] for group in RUST_TABLES},
              'rust_only': len(rust_only)}
    result = {'python': python, 'rust': rust,
              'python_only': [route for route in python if (route[0], normalize_path(route[1])) not in rust_keys],
              'unmatched_rust': [route for route in rust if (route[1], normalize_path(route[2])) not in python_keys],
              'rust_only': rust_only}
    counts['python_only'] = len(result['python_only'])
    return {**result, 'counts': counts}


def markdown(result):
    """Route-count table for docs/may-chu-trung-tam.md section 10 — change the wording here and the docs must follow."""
    counts = result['counts']
    rows = [('Máy chủ Python (`trung_tam/routers/`)', counts['python'])]
    rows += [(f'Cửa Rust — tuyến {GROUP_LABEL[group]} (`{Path(RUST_TABLES[group][0]).parent.name}::BANG`)',
              counts[f'rust_{group}']) for group in RUST_TABLES]
    rows += [('Cửa Rust — tuyến chỉ có bản Rust (không có bản Python)', counts['rust_only']),
             ('Tuyến Python chưa có bản Rust', counts['python_only'])]
    return '\n'.join(['| Nhóm | Số tuyến |', '|---|---:|'] + [f'| {label} | {value} |' for label, value in rows])


def route_table(result):
    rust_by_route = {(method, normalize_path(path)): (group, switch) for group, method, path, switch in result['rust']}
    rows = ['| Tuyến | Bản Rust | Công tắc mặc định |', '|---|---|---|']
    for method, path, _ in sorted(result['python'], key=lambda route: (route[1], METHODS.index(route[0]))):
        group, switch = rust_by_route.get((method, normalize_path(path)), (None, ''))
        rows.append(f'| `{method} {path}` | {"—" if group is None else GROUP_LABEL[group]} '
                    f'| {"" if not switch else "Rust" if switch == "read" else "Python"} |')
    return '\n'.join(rows)


def summary(result):
    counts = result['counts']
    lines = [f'Tuyến máy chủ Python (trung_tam/routers): {counts["python"]} — '
             + ', '.join(f'{m} {counts[f"python_{m}"]}' for m in METHODS if f'python_{m}' in counts),
             f'Đã có bản Rust (cửa rust/crates/may_chu): {counts["rust"]} — '
             + ', '.join(f'{GROUP_LABEL[group]} {counts[f"rust_{group}"]}' for group in RUST_TABLES),
             f'Tuyến chỉ có bản Rust: {counts["rust_only"]}']
    lines += [f'  {method} {path}    (bảng {GROUP_LABEL[group]})' for group, method, path, _ in result['rust_only']]
    lines.append(f'Tuyến Python chưa có bản Rust: {counts["python_only"]}')
    lines += [f'  {method} {path}    ({file_path})'
              for method, path, file_path in sorted(result['python_only'], key=lambda route: (route[2], route[1], route[0]))]
    lines.append(f'Tuyến Rust không khớp tuyến Python nào: {len(result["unmatched_rust"])}')
    lines += [f'  {method} {path}    (bảng {GROUP_LABEL[group]})' for group, method, path, _ in result['unmatched_rust']]
    return '\n'.join(lines)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description='Đếm tuyến máy chủ trung tâm từ mã: bản Python so với ba bảng BANG của cửa Rust.')
    parser.add_argument('mode', nargs='?', default='tom-tat', choices=('tom-tat', 'markdown', 'tuyen'),
                        help='tom-tat (mặc định): số + danh sách lệch; markdown: bảng số tuyến cho tài liệu; tuyen: bảng mọi tuyến')
    args = parser.parse_args(argv)
    try:
        result = count_routes(root)
    except RouteCountError as error:
        print(f'✗ Không đếm được: {error}', file=sys.stderr)
        return 2
    print({'tom-tat': summary, 'markdown': markdown, 'tuyen': route_table}[args.mode](result))
    return 1 if result['unmatched_rust'] else 0


if __name__ == '__main__':
    sys.exit(main())
