"""scripts/dem_tuyen.py: đếm tuyến máy chủ trung tâm từ mã (decorator Python, ba bảng BANG của cửa Rust). Chỉ đọc mã nguồn — không cần
CSDL, không cần nhị phân Rust. Số ghi trong tài liệu so ở tests/test_tai_lieu_khop_ma.py."""

from pathlib import Path

import pytest

import dem_tuyen

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (ROOT / 'rust' / 'crates' / 'may_chu').is_dir(), reason='không có mã cửa Rust')


def test_ma_that_moi_tuyen_rust_khop_mot_tuyen_python():
    kq = dem_tuyen.dem()
    so = kq['so']
    assert kq['la'] == [], 'tuyến trong BANG của cửa Rust không khớp tuyến Python nào (sai đường dẫn / phương thức?)'
    assert so['rust'] == so['rust_đọc'] + so['rust_ghi'] + so['rust_tệp'] == so['python'] - so['chua'] > 0
    assert sum(so[f'python_{p}'] for p in dem_tuyen.PHUONG_THUC) == so['python']
    # vài tuyến biết chắc: chỗ nhận cả dấu `/` hai bản viết khác tên, GET có ghi nằm ở bảng ghi, tuyến cố ý ở lại Python
    rust = {(pt, d): (nhom, ct) for nhom, pt, d, ct in kq['rust']}
    assert rust['PUT', '/api/v1/quan-tri/nguoi-dung/{id}/quyen/{ma}'] == ('ghi', 'ghi')
    assert rust['GET', '/lam-viec/{*}'] == ('tệp', 'đọc') and rust['GET', '/api/v1/bao-cao/{id}/tai'] == ('tệp', 'ghi')
    assert rust['GET', '/api/v1/nhat-ky/xuat'] == ('ghi', 'ghi') and rust['GET', '/api/v1/toi'] == ('đọc', 'đọc')
    chua = {(pt, d) for pt, d, _ in kq['chua']}
    # Python-only có chủ đích: Bước 0 ở lại Python theo quyết định; sheet-drive/dong-bo-sheet (#1082/#1083) chờ Rust sau
    # (đẩy sheet cần openpyxl giữ autoFilter/filter views + Drive service account, Rust chưa có tương đương)
    assert chua == {('POST', '/api/v1/dia-ban/{id_}/buoc-0'),
                    ('GET', '/api/v1/dia-ban/{id_}/ban-do/sheet-drive'),
                    ('POST', '/api/v1/dia-ban/{id_}/ban-do/dong-bo-sheet')}
    assert rust['POST', '/api/v1/tiep-nhan/{id}/trang'] == ('ghi', 'ghi')        # GĐ C1b: cố ý khác bản Python, mặc định vẫn Python
    # tuyến chỉ có bản Rust (bản Python không có): đếm riêng, không phải lệch
    assert [(nhom, pt, d) for nhom, pt, d, _ in kq['chi_rust']] == [('ghi', 'POST', '/api/v1/tho/viec/{id}/anh-xong'),
                                                                   ('ghi', 'POST', '/api/v1/tho/viec/{id}/anh-so'),
                                                                   ('ghi', 'POST', '/api/v1/tho/viec/{id}/doc-phieu-xong')] and so['chi_rust'] == 3
    assert len(dem_tuyen.markdown(kq).splitlines()) == 8 and dem_tuyen.bang_tuyen(kq).count('\n') == so['python'] + 1
    assert dem_tuyen.tom_tat(kq).splitlines()[-1] == 'Tuyến Rust không khớp tuyến Python nào: 0'


UNG_DUNG = 'from trung_tam.routers import a, b\nCAC_ROUTER = (a, b)\ndef tao():\n    for m in CAC_ROUTER:\n        app.include_router(m.router)\n'
ROUTER_A = ("router = APIRouter(prefix='/api/v1')\n@router.get('/x/{id_}')\ndef x(): pass\n@router.put('/x/{id_}/quyen/{ma:path}')\n"
            "async def q(): pass\n@router.post('/chi-python')\ndef c(): pass\n")
ROUTER_B = "router = APIRouter()\n@router.api_route('/lam-viec/{duong:path}', methods=['GET', 'HEAD'], include_in_schema=False)\ndef w(): pass\n"
BANG = {'tuyen': 'pub const BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/x/{id}", x::xem, true),\n];\n',
        'tuyen_ghi': ('pub const BANG: &[TuyenGhi] = &[\n    // chú thích có dấu phẩy, "nháy" và tuyen_ghi!(POST, "/khong/tinh", a)\n'
                      '    tuyen_ghi!(\n        PUT,\n        "/api/v1/x/{id}/quyen/{ma}",\n        x::cap_quyen,\n        than TRAN\n    ),\n];\n'),
        'tep': 'pub const BANG: &[TuyenTep] = &[\n    tuyen_tep!("/lam-viec/{*}", web::tep, ghi),\n];\n'}


def _cay(goc, ung_dung=UNG_DUNG, a=ROUTER_A, b=ROUTER_B, **bang):
    for ten, chu in {'trung_tam/ung_dung.py': ung_dung, 'trung_tam/routers/a.py': a, 'trung_tam/routers/b.py': b,
                     **{f'{dem_tuyen.CUA}/{k}/mod.rs': bang.get(k, v) for k, v in BANG.items()}}.items():
        (goc / ten).parent.mkdir(parents=True, exist_ok=True)
        (goc / ten).write_text(chu, encoding='utf-8')
    return goc


def test_cay_gia_dem_dung_va_khop_theo_phuong_thuc_duong_dan(tmp_path):
    kq = dem_tuyen.dem(_cay(tmp_path))
    assert kq['so'] == {'python': 4, 'python_GET': 2, 'python_POST': 1, 'python_PUT': 1, 'rust': 3, 'rust_đọc': 1, 'rust_ghi': 1,
                        'rust_tệp': 1, 'chi_rust': 0, 'chua': 1}
    assert kq['chua'] == [('POST', '/api/v1/chi-python', 'trung_tam/routers/a.py')] and kq['la'] == []
    assert kq['rust'] == [('đọc', 'GET', '/api/v1/x/{id}', 'đọc'), ('ghi', 'PUT', '/api/v1/x/{id}/quyen/{ma}', 'ghi'),
                          ('tệp', 'GET', '/lam-viec/{*}', 'ghi')]
    # tuyến Rust sai phương thức → không khớp tuyến Python nào, lệnh thoát 1
    kq = dem_tuyen.dem(_cay(tmp_path, tuyen_ghi='pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!(DELETE, "/api/v1/x/{id}/quyen/{ma}", x::bo),\n];\n'))
    assert kq['la'] == [('ghi', 'DELETE', '/api/v1/x/{id}/quyen/{ma}', 'ghi')] and kq['so']['chua'] == 2


@pytest.mark.parametrize('doi, cau', [
    ({'tuyen': 'pub const BANG: &[Tuyen] = &[\n    Tuyen { duong: "/api/v1/x/{id}", ten: "GET /api/v1/x/{id}" },\n];\n'}, 'phần tử của BANG'),
    ({'tuyen': 'pub static BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/x/{id}", x::xem),\n];\n'}, 'không tìm được đúng một bảng'),
    ({'tuyen_ghi': 'pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!("/api/v1/x/{id}", x::xem),\n];\n'}, 'phần tử của BANG'),
    ({'tep': 'pub const BANG: &[TuyenTep] = &[\n    tuyen_tep!(DUONG, web::tep),\n];\n'}, 'phần tử của BANG'),
    ({'a': "router = APIRouter(prefix=TIEN_TO)\n@router.get('/x')\ndef x(): pass\n"}, 'chuỗi viết thẳng'),
    ({'a': ROUTER_A + "@router.head('/x/{id_}')\ndef h(): pass\n"}, 'decorator tuyến dạng lạ'),
    ({'a': ROUTER_A + "@router.websocket('/ws')\ndef ws(): pass\n"}, 'websocket'),
    ({'a': ROUTER_A + "router.add_api_route('/y', y)\n"}, 'add_api_route'),
    ({'ung_dung': UNG_DUNG.replace('(a, b)', '(a,)')}, 'không nằm trong ung_dung.CAC_ROUTER'),
    ({'ung_dung': UNG_DUNG.replace('m.router)', "m.router, prefix='/v2')")}, 'include_router có tham số thêm'),
    ({'b': ROUTER_B + "@router.get('/lam-viec/{khac}')\ndef k(): pass\n"}, 'khai hai lần'),
])
def test_dang_khai_bao_la_thi_bao_loi_khong_dem_sai(tmp_path, doi, cau):
    with pytest.raises(dem_tuyen.LoiDem, match=cau):
        dem_tuyen.dem(_cay(tmp_path, **doi))


def test_lenh_in_bang_va_ma_thoat(tmp_path, capsys):
    _cay(tmp_path)
    assert dem_tuyen.main(['markdown'], tmp_path) == 0
    assert capsys.readouterr().out.splitlines()[2:] == [
        '| Máy chủ Python (`trung_tam/routers/`) | 4 |', '| Cửa Rust — tuyến đọc (`tuyen::BANG`) | 1 |',
        '| Cửa Rust — tuyến ghi (`tuyen_ghi::BANG`) | 1 |', '| Cửa Rust — tuyến tệp (`tep::BANG`) | 1 |',
        '| Cửa Rust — tuyến chỉ có bản Rust (không có bản Python) | 0 |', '| Tuyến Python chưa có bản Rust | 1 |']
    assert dem_tuyen.main(['tuyen'], tmp_path) == 0 and '| `PUT /api/v1/x/{id_}/quyen/{ma:path}` | ghi | Python |' in capsys.readouterr().out
    _cay(tmp_path, tuyen='pub const BANG: &[Tuyen] = &[\n    tuyen!("/api/v1/khong-co", x::xem),\n];\n')
    assert dem_tuyen.main([], tmp_path) == 1 and 'GET /api/v1/khong-co    (bảng đọc)' in capsys.readouterr().out
    _cay(tmp_path, tuyen='pub const BANG: &[Tuyen] = &[\n    khac!("/api/v1/x/{id}"),\n];\n')
    assert dem_tuyen.main([], tmp_path) == 2 and 'Không đếm được' in capsys.readouterr().err


def test_tuyen_chi_rust_dem_rieng(tmp_path, capsys):
    """Tuyến khai `chi_rust` (bản Python không có): đếm riêng, không tính lệch; bản Python cũng có tuyến đó thì dừng (mã thoát 2)."""
    ghi = ('pub const BANG: &[TuyenGhi] = &[\n    tuyen_ghi!(PUT, "/api/v1/x/{id}/quyen/{ma}", x::cap_quyen, than TRAN),\n'
           '    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/anh-xong", tho_anh::anh_xong, than TRAN, tho, chi_rust),\n];\n')
    kq = dem_tuyen.dem(_cay(tmp_path, tuyen_ghi=ghi))
    assert kq['chi_rust'] == [('ghi', 'POST', '/api/v1/tho/viec/{id}/anh-xong', 'chỉ Rust')] and kq['la'] == []
    assert kq['so']['chi_rust'] == 1 and kq['so']['rust'] == kq['so']['python'] - kq['so']['chua'] == 3
    assert dem_tuyen.main([], tmp_path) == 0 and 'POST /api/v1/tho/viec/{id}/anh-xong    (bảng ghi)' in capsys.readouterr().out
    _cay(tmp_path, tuyen_ghi=ghi.replace('"/api/v1/tho/viec/{id}/anh-xong"', '"/api/v1/chi-python"'))
    assert dem_tuyen.main([], tmp_path) == 2 and 'chi_rust mà bản Python cũng có' in capsys.readouterr().err
