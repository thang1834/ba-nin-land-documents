"""GET /api/v1/quan-tri/so-do qua cửa Rust (rust/crates/may_chu/src/tuyen/so_do.rs): số đo của cửa ghi xuống PostgreSQL
(so_do_tuyen / so_do_meta), không theo tiến trình Python nữa (PC-1).

Mỗi test dùng fixture `may` của test_cua_rust.py (máy chủ Python + cửa Rust, cùng CSDL thử, dữ liệu giả đã commit). Số đo theo tiến trình
nên hai bản không so trực tiếp được: chỉ kiểm hình dạng + số việc (từ CSDL chung) và số đếm tăng sau yêu cầu qua cửa. Bỏ qua khi chưa dựng
nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import pytest

from .test_cua_rust import _h, may  # noqa: F401 — fixture máy chủ Python + cửa Rust

DUONG = '/api/v1/quan-tri/so-do'


def _goi_rs(m, ai, duong=DUONG):
    return m.rs.get(duong, headers=_h(m.nguoi[ai]))


def test_so_do_rust_hinh_dang_va_so_viec(may):
    """Trả lời qua cửa: mã 200, x-banin-cua rust, đủ 6 khóa, số việc đúng dữ liệu giả (3 chờ, 4 đang làm, 1 quá hạn thuê)."""
    r = _goi_rs(may, 'admin')
    assert r.status_code == 200, r.text[:300]
    assert r.headers.get('x-banin-cua') == 'rust'
    b = r.json()
    assert set(b) == {'tien_trinh', 'yeu_cau', 'tuyen', 'be_ket_noi', 'cong', 'viec'}
    assert set(b['tien_trinh']) == {'tu_luc', 'giay_chay'} and isinstance(b['tien_trinh']['tu_luc'], str)
    assert b['tien_trinh']['giay_chay'] >= 0
    assert set(b['yeu_cau']) == {'tong', 'loi_5xx', 'cham', 'nguong_cham_ms'} and b['yeu_cau']['nguong_cham_ms'] == 500
    assert isinstance(b['tuyen'], list) and all(set(d) == {'tuyen', 'so', 'loi_5xx', 'cham', 'tb_ms', 'lon_nhat_ms'} for d in b['tuyen'])
    assert set(b['be_ket_noi']) == {'so_ket_noi', 'dang_muon', 'ranh', 'vuot'}
    assert set(b['cong']) == {'so_cho', 'dang_giu', 'dang_cho', 'tu_choi'}
    # Dữ liệu giả _du_lieu/_du_lieu_doc (test_cua_rust.py): chờ = 1 (ds_viec) + 1 (xa_khac, db[1]) + 1 (nhật ký việc);
    # đang làm = 2 (ds_viec, 1 quá hạn thuê 2026-01-02) + 2 (nhật ký việc, han_thue NULL nên không quá hạn).
    assert b['viec'] == {'cho': 3, 'cho_lau_nhat_phut': pytest.approx(0, abs=2), 'dang_lam': 4, 'qua_han_thue': 1}


def test_so_do_dem_duoc_yeu_cau_qua_cua(may):
    """Gọi 3 lần GET /api/v1/toi qua cửa rồi đọc so-do lần nữa: dòng 'GET /api/v1/toi' có số >= 3, tổng số >= số lần gọi."""
    dau = _h(may.nguoi['admin'])
    for _ in range(3):
        assert may.rs.get('/api/v1/toi', headers=dau).status_code == 200
    b1 = _goi_rs(may, 'admin').json()
    b2 = _goi_rs(may, 'admin').json()
    hang = {d['tuyen']: d for d in b2['tuyen']}
    assert hang['GET /api/v1/toi']['so'] >= 3
    assert hang['GET /api/v1/quan-tri/so-do']['so'] >= 1
    assert b2['yeu_cau']['tong'] >= b1['yeu_cau']['tong'] >= 1
    assert b2['yeu_cau']['tong'] == sum(d['so'] for d in b2['tuyen'])


def test_so_do_chi_quan_tri(may):
    """Không phải quản trị viên → 403 qua cửa; chưa đăng nhập → 401."""
    r = _goi_rs(may, 'nv')
    assert (r.status_code, r.headers.get('x-banin-cua')) == (403, 'rust'), r.text[:200]
    r = may.rs.get(DUONG)
    assert (r.status_code, r.headers.get('x-banin-cua')) == (401, 'rust'), r.text[:200]


def test_so_do_goi_lien_tiep_khong_nhuong_python(may):
    """#1052: mỗi lần đọc so-do đều ghi số đo xuống CSDL đồng bộ trước khi đọc. Gọi liên tiếp nhiều lần phải
    luôn do Rust trả lời (không nhường Python vì chậm/khóa ghi) và tổng số yêu cầu không giảm. Không khẳng
    định thời gian (tránh flake mới) — ngưỡng timeout giữ nguyên, phần sửa là ghi một câu INSERT cho mọi
    mẫu tuyến thay vì một câu cho mỗi dòng (rust/crates/may_chu/src/so_do.rs ghi_xuong)."""
    tong_truoc = -1
    for _ in range(20):
        r = _goi_rs(may, 'admin')
        assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:200]
        tong = r.json()['yeu_cau']['tong']
        assert tong >= tong_truoc
        tong_truoc = tong
