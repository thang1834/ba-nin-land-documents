"""scripts/dem_tuyen.py: count central-server routes from the code (Python decorators, the Rust gateway's three BANG tables).
Reads source only — no database, no Rust binary. Numbers quoted in the docs are compared in tests/test_tai_lieu_khop_ma.py.
Identifiers and comments are English (#1045); fixture source and expected output stay Vietnamese where they mirror real code
or user-facing text."""

from pathlib import Path

import pytest

import dem_tuyen

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (ROOT / 'rust' / 'crates' / 'may_chu').is_dir(), reason='không có mã cửa Rust')


def test_real_code_every_rust_route_matches_a_python_route():
    result = dem_tuyen.count_routes()
    counts = result['counts']
    assert result['unmatched_rust'] == [], 'tuyến trong BANG của cửa Rust không khớp tuyến Python nào (sai đường dẫn / phương thức?)'
    assert counts['rust'] == counts['rust_read'] + counts['rust_write'] + counts['rust_file'] == counts['python'] - counts['python_only'] > 0
    assert sum(counts[f'python_{m}'] for m in dem_tuyen.METHODS) == counts['python']
    # a few routes known for sure: slash-accepting paths spelled with different parameter names, a writing GET in the write
    # table, routes deliberately left on Python
    rust = {(method, path): (group, switch) for group, method, path, switch in result['rust']}
    assert rust['PUT', '/api/v1/quan-tri/nguoi-dung/{id}/quyen/{ma}'] == ('write', 'write')
    assert rust['GET', '/lam-viec/{*}'] == ('file', 'read') and rust['GET', '/api/v1/bao-cao/{id}/tai'] == ('file', 'write')
    assert rust['GET', '/api/v1/nhat-ky/xuat'] == ('write', 'write') and rust['GET', '/api/v1/toi'] == ('read', 'read')
    python_only = {(method, path) for method, path, _ in result['python_only']}
    # Deliberately Python-only: Step 0 stays Python by decision; sheet-drive/dong-bo-sheet (#1082/#1083) wait for a later Rust
    # port (pushing a sheet needs openpyxl autoFilter/filter-view preservation + a Drive service account; Rust has no equivalent yet);
    # VBDLIS progress POST/GET + CSV export (#1080) are Python-first, no Rust route enabled
    assert python_only == {('POST', '/api/v1/dia-ban/{id_}/buoc-0'),
                           ('GET', '/api/v1/dia-ban/{id_}/ban-do/sheet-drive'),
                           ('POST', '/api/v1/dia-ban/{id_}/ban-do/dong-bo-sheet'),
                           ('POST', '/api/v1/dia-ban/{id_}/vbdlis/tien-do'),
                           ('GET', '/api/v1/dia-ban/{id_}/vbdlis/tien-do'),
                           ('GET', '/api/v1/dia-ban/{id_}/vbdlis/tien-do/xuat')}
    assert rust['POST', '/api/v1/tiep-nhan/{id}/trang'] == ('write', 'write')        # phase C1b: deliberately unlike Python, still defaults to Python
    # Rust-only routes (no Python twin): counted separately, not drift
    assert [(group, method, path) for group, method, path, _ in result['rust_only']] == [
        ('write', 'POST', '/api/v1/tho/viec/{id}/anh-xong'),
        ('write', 'POST', '/api/v1/tho/viec/{id}/anh-so'),
        ('write', 'POST', '/api/v1/tho/viec/{id}/doc-phieu-xong')] and counts['rust_only'] == 3
    assert len(dem_tuyen.markdown(result).splitlines()) == 8
    assert dem_tuyen.route_table(result).count('\n') == counts['python'] + 1
    assert dem_tuyen.summary(result).splitlines()[-1] == 'Tuyến Rust không khớp tuyến Python nào: 0'


APP_SOURCE = 'from trung_tam.routers import a, b\nCAC_ROUTER = (a, b)\ndef tao():\n    for m in CAC_ROUTER:\n        app.include_router(m.router)\n'
ROUTER_A = ("router = APIRouter(prefix='/api/v1')\n@router.get('/x/{id_}')\ndef x(): pass\n@router.put('/x/{id_}/quyen/{ma:path}')\n"
            "async def q(): pass\n@router.post('/chi-python')\ndef c(): pass\n")
ROUTER_B = "router = APIRouter()\n@router.api_route('/lam-viec/{duong:path}', methods=['GET', 'HEAD'], include_in_schema=False)\ndef w(): pass\n"
TABLES = {'tuyen': 'pub const BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/x/{id}", x::xem, true),\n];\n',
          'tuyen_ghi': ('pub const BANG: &[TuyenGhi] = &[\n    // chú thích có dấu phẩy, "nháy" và tuyen_ghi!(POST, "/khong/tinh", a)\n'
                        '    tuyen_ghi!(\n        PUT,\n        "/api/v1/x/{id}/quyen/{ma}",\n        x::cap_quyen,\n        than TRAN\n    ),\n];\n'),
          'tep': 'pub const BANG: &[TuyenTep] = &[\n    tuyen_tep!("/lam-viec/{*}", web::tep, ghi),\n];\n'}


def _make_tree(root, app_source=APP_SOURCE, a=ROUTER_A, b=ROUTER_B, **tables):
    for rel_path, text in {'trung_tam/ung_dung.py': app_source, 'trung_tam/routers/a.py': a, 'trung_tam/routers/b.py': b,
                           **{f'{dem_tuyen.GATEWAY_SRC}/{k}/mod.rs': tables.get(k, v) for k, v in TABLES.items()}}.items():
        (root / rel_path).parent.mkdir(parents=True, exist_ok=True)
        (root / rel_path).write_text(text, encoding='utf-8')
    return root


def test_fake_tree_counts_and_matches_by_method_and_path(tmp_path):
    result = dem_tuyen.count_routes(_make_tree(tmp_path))
    assert result['counts'] == {'python': 4, 'python_GET': 2, 'python_POST': 1, 'python_PUT': 1, 'rust': 3, 'rust_read': 1,
                                'rust_write': 1, 'rust_file': 1, 'rust_only': 0, 'python_only': 1}
    assert result['python_only'] == [('POST', '/api/v1/chi-python', 'trung_tam/routers/a.py')] and result['unmatched_rust'] == []
    assert result['rust'] == [('read', 'GET', '/api/v1/x/{id}', 'read'), ('write', 'PUT', '/api/v1/x/{id}/quyen/{ma}', 'write'),
                              ('file', 'GET', '/lam-viec/{*}', 'write')]
    # a Rust route with the wrong method matches no Python route; the command exits 1
    result = dem_tuyen.count_routes(_make_tree(
        tmp_path, tuyen_ghi='pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!(DELETE, "/api/v1/x/{id}/quyen/{ma}", x::bo),\n];\n'))
    assert result['unmatched_rust'] == [('write', 'DELETE', '/api/v1/x/{id}/quyen/{ma}', 'write')]
    assert result['counts']['python_only'] == 2


@pytest.mark.parametrize('change, message', [
    ({'tuyen': 'pub const BANG: &[Tuyen] = &[\n    Tuyen { duong: "/api/v1/x/{id}", ten: "GET /api/v1/x/{id}" },\n];\n'}, 'phần tử của BANG'),
    ({'tuyen': 'pub static BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/x/{id}", x::xem),\n];\n'}, 'không tìm được đúng một bảng'),
    ({'tuyen_ghi': 'pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!("/api/v1/x/{id}", x::xem),\n];\n'}, 'phần tử của BANG'),
    ({'tep': 'pub const BANG: &[TuyenTep] = &[\n    tuyen_tep!(DUONG, web::tep),\n];\n'}, 'phần tử của BANG'),
    ({'a': "router = APIRouter(prefix=TIEN_TO)\n@router.get('/x')\ndef x(): pass\n"}, 'chuỗi viết thẳng'),
    ({'a': ROUTER_A + "@router.head('/x/{id_}')\ndef h(): pass\n"}, 'decorator tuyến dạng lạ'),
    ({'a': ROUTER_A + "@router.websocket('/ws')\ndef ws(): pass\n"}, 'websocket'),
    ({'a': ROUTER_A + "router.add_api_route('/y', y)\n"}, 'add_api_route'),
    ({'app_source': APP_SOURCE.replace('(a, b)', '(a,)')}, 'không nằm trong ung_dung.CAC_ROUTER'),
    ({'app_source': APP_SOURCE.replace('m.router)', "m.router, prefix='/v2')")}, 'include_router có tham số thêm'),
    ({'b': ROUTER_B + "@router.get('/lam-viec/{khac}')\ndef k(): pass\n"}, 'khai hai lần'),
])
def test_unknown_declaration_shape_errors_instead_of_miscounting(tmp_path, change, message):
    with pytest.raises(dem_tuyen.RouteCountError, match=message):
        dem_tuyen.count_routes(_make_tree(tmp_path, **change))


def test_command_prints_tables_and_exit_codes(tmp_path, capsys):
    _make_tree(tmp_path)
    assert dem_tuyen.main(['markdown'], tmp_path) == 0
    assert capsys.readouterr().out.splitlines()[2:] == [
        '| Máy chủ Python (`trung_tam/routers/`) | 4 |', '| Cửa Rust — tuyến đọc (`tuyen::BANG`) | 1 |',
        '| Cửa Rust — tuyến ghi (`tuyen_ghi::BANG`) | 1 |', '| Cửa Rust — tuyến tệp (`tep::BANG`) | 1 |',
        '| Cửa Rust — tuyến chỉ có bản Rust (không có bản Python) | 0 |', '| Tuyến Python chưa có bản Rust | 1 |']
    assert dem_tuyen.main(['tuyen'], tmp_path) == 0
    assert '| `PUT /api/v1/x/{id_}/quyen/{ma:path}` | ghi | Python |' in capsys.readouterr().out
    _make_tree(tmp_path, tuyen='pub const BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/khong-co", x::xem),\n];\n')
    assert dem_tuyen.main([], tmp_path) == 1 and 'GET /api/v1/khong-co    (bảng đọc)' in capsys.readouterr().out
    _make_tree(tmp_path, tuyen='pub const BANG: &[Tuyen] = &[\n    khac!("/api/v1/x/{id}"),\n];\n')
    assert dem_tuyen.main([], tmp_path) == 2 and 'Không đếm được' in capsys.readouterr().err


def test_rust_only_routes_counted_separately(tmp_path, capsys):
    """A route declared `chi_rust` (no Python twin) counts separately, not as drift; if Python also has it, the run stops (exit 2)."""
    write_table = ('pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!(PUT, "/api/v1/x/{id}/quyen/{ma}", x::cap_quyen, than TRAN),\n'
                   '    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/anh-xong", tho_anh::anh_xong, than TRAN, tho, chi_rust),\n];\n')
    result = dem_tuyen.count_routes(_make_tree(tmp_path, tuyen_ghi=write_table))
    assert result['rust_only'] == [('write', 'POST', '/api/v1/tho/viec/{id}/anh-xong', 'rust_only')]
    assert result['unmatched_rust'] == []
    assert result['counts']['rust_only'] == 1 and result['counts']['rust'] == result['counts']['python'] - result['counts']['python_only'] == 3
    assert dem_tuyen.main([], tmp_path) == 0 and 'POST /api/v1/tho/viec/{id}/anh-xong    (bảng ghi)' in capsys.readouterr().out
    _make_tree(tmp_path, tuyen_ghi=write_table.replace('"/api/v1/tho/viec/{id}/anh-xong"', '"/api/v1/chi-python"'))
    assert dem_tuyen.main([], tmp_path) == 2 and 'chi_rust mà bản Python cũng có' in capsys.readouterr().err
