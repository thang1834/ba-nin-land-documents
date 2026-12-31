"""Bước 1 trên máy chủ qua cửa Rust đúng như bản Python (routers/tho.py + may_tho.py): ngữ cảnh trang Chạy bước Excel (`GET
/dia-ban/{id}/buoc-1/ngu-canh` — rust/crates/may_chu/src/tuyen/buoc_1.rs), kiểm lựa chọn + câu cảnh báo (`POST …/buoc-1/kiem`) và xếp
việc Bước 1 (`POST …/buoc-1`) — src/tuyen_ghi/tho_buoc_1.rs.

Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap + cây tệp có phiên Bước 1, phan_loai.json trong kho, file tách theo
thôn, bảng phan_loai_thua, danh sách đã làm), gọi một lần thẳng Python rồi một lần qua cửa (`rust ghi *`), so mã, header, thân (từng
byte khi bỏ giờ) và ảnh chụp mọi bảng giữ id. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import json
import re
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('GET', '/api/v1/dia-ban/{id}/buoc-1/ngu-canh'), ('POST', '/api/v1/dia-ban/{id}/buoc-1/kiem'), ('POST', '/api/v1/dia-ban/{id}/buoc-1')}


def _tep(p, m, nd):
    """Tệp `nd` vào kho + bảng tep → id."""
    sha = hashlib.sha256(nd).hexdigest()
    f = m.kho / sha[:2] / sha[2:4] / sha
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(nd)
    t = M.FileRecord(sha256=sha, co=len(nd))
    p.add(t)
    p.flush()
    return t.id


def _gieo_b1(m, trang_thai):
    """_gieo_nhap + cây tệp db0: hai file TDP, phiên p1 (cũ, phan_loai.json gắn TDP Alpha), p2 (mới, TDP suy từ tên file, có file tách theo
    thôn), p3 (chỉ phan_loai.json — không tính); bảng phan_loai_thua (p1 Alpha, p_bang Beta); db1 có file TDP và danh sách đã làm.
    trang_thai 'mat': phan_loai.json của p1 không có trong kho; 'mo': việc Bước 1 phiên 'moi' đang chờ."""
    c = _gieo_nhap(m)
    db0, db1 = c['db0'], c['db1']
    with sessionmaker_(m) as p:
        xlsx = _tep(p, m, b'PK xlsx gia')
        j1 = _tep(p, m, json.dumps({'tdp': '  alpha  ', 'x': 1}).encode())
        j2 = _tep(p, m, json.dumps({'doc_file': [{'file': 'dau_vao/TDP Gamma (1).xlsx'}]}).encode())
        j3 = _tep(p, m, b'{"tdp": "Delta"}')
        j4 = _tep(p, m, b'{"tdp": "Alpha", "tdp": "Omega"}')                       # khóa lặp: json.loads lấy giá trị sau
        for d, t, luc in (('dau_vao/excel/TDP Bích Động_1.xlsx', xlsx, None), ('dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', xlsx, '2026-11-01T08:00:00+07:00'),
                          ('dot/p1/phan_loai/phan_loai.json', j1, None), ('dot/p2/phan_loai/PHAN_LOAI_DAT.xlsx', xlsx, '2026-11-20T08:00:00+07:00'),
                          ('dot/p2/phan_loai/phan_loai.json', j2, None), ('dot/p2/phan_loai/theo_thon/Alpha phân loại đất.xlsx', xlsx, None),
                          ('dot/p2/phan_loai/theo_thon_cu/Zulu phân loại đất - đã có chủ.xlsx', xlsx, None),
                          ('dot/p3/phan_loai/phan_loai.json', j3, None),
                          *((('dot/p4/phan_loai/PHAN_LOAI_DAT.xlsx', xlsx, None), ('dot/p4/phan_loai/phan_loai.json', j4, None))
                            if trang_thai == 'lap' else ())):
            p.add(M.LocalityFile(dia_ban_id=db0, duong=d, tep_id=t, **({'sua_luc': text(f"'{luc}'")} if luc else {})))
        p.add(M.LocalityFile(dia_ban_id=db1, duong='dau_vao/excel/b.xlsx', tep_id=xlsx))
        p.add_all([M.ParcelClassification(dia_ban_id=db0, tdp=t, thu_tu_tdp=i, phien=ph, ma_to_thua=ma, gia_tri={}) for t, i, ph, ma in (
            ('Alpha', 0, 'p1', '1_1'), ('Beta', 1, 'p_bang', '2_1'), ('Beta', 1, 'p_bang', '2_2'))])
        dt = _phien(p, p.get(M.User, c['id_nv']), 'android', chi_dien_thoai=True)
        c['h']['dt'] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        if trang_thai == 'mo':
            p.add(M.Job(dia_ban_id=db0, loai='buoc_1', trang_thai='cho', khoa_trung='excel:moi', tham_so={}))
        p.commit()
    if trang_thai == 'mat':
        sha = hashlib.sha256(json.dumps({'tdp': '  alpha  ', 'x': 1}).encode()).hexdigest()
        (m.kho / sha[:2] / sha[2:4] / sha).unlink()
    return c


def _goi(m, kh, trang_thai, ai, pt, duong, than):
    c = _gieo_b1(m, trang_thai)
    kw = {'headers': c['h'][ai]}
    if than is not None:
        kw['json'] = than
    r = kh.request(pt, duong.format(**c), **kw)
    return r, _anh(m)


NC, K, B = '/api/v1/dia-ban/{db0}/buoc-1/ngu-canh', '/api/v1/dia-ban/{db0}/buoc-1/kiem', '/api/v1/dia-ban/{db0}/buoc-1'
MOI = 'dau_vao/excel/a.xlsx'
TDP_BD = 'dau_vao/excel/TDP Bích Động_1.xlsx'

# (tên, trạng thái gieo, người gọi, phương thức, đường dẫn, thân, mã mong, bên mong)
CA = [
    # --- ngữ cảnh
    ('nc_co_phien', 'trong', 'nv', 'GET', NC + '?moi=dau_vao/excel/TDP%20Gamma_2.xlsx', None, 200, 'rust'),
    ('nc_chi_xem', 'trong', 'xem', 'GET', NC, None, 200, 'rust'),
    ('nc_tdp_theo_file_khong_khop', 'trong', 'nv', 'GET', NC + '?moi=Khac.xlsx', None, 200, 'rust'),
    ('nc_da_lam', 'trong', 'nv', 'GET', '/api/v1/dia-ban/{db1}/buoc-1/ngu-canh', None, 200, 'rust'),
    ('nc_dia_ban_trong', 'trong', 'admin', 'GET', '/api/v1/dia-ban/{db2}/buoc-1/ngu-canh', None, 200, 'rust'),
    ('nc_moi_co_gach_cuoi', 'trong', 'nv', 'GET', NC + '?moi=dau_vao/excel/TDP%20Gamma_2.xlsx/', None, 200, 'rust'),
    ('nc_khoa_tho', 'trong', 'tho', 'GET', NC, None, 403, 'rust'),
    ('nc_dien_thoai', 'trong', 'dt', 'GET', NC, None, 403, 'rust'),
    ('nc_json_khoa_lap', 'lap', 'nv', 'GET', NC, None, 200, 'python'),
    ('nc_khong_quyen', 'trong', 'nv2', 'GET', NC, None, 403, 'rust'),
    ('nc_chua_dang_nhap', 'trong', None, 'GET', NC, None, 401, 'rust'),
    ('nc_khong_co_dia_ban', 'trong', 'admin', 'GET', '/api/v1/dia-ban/999999/buoc-1/ngu-canh', None, 404, 'rust'),
    ('nc_json_mat_khoi_kho', 'mat', 'nv', 'GET', NC, None, 500, 'python'),
    ('nc_moi_co_gach_nguoc', 'trong', 'nv', 'GET', NC + '?moi=a%5Cb.xlsx', None, 200, 'python'),
    # --- kiểm
    ('k_ghi_de', 'trong', 'nv', 'POST', K, {'dot': 'p2', 'moi': MOI}, 200, 'rust'),
    ('k_lech_tdp', 'trong', 'nv', 'POST', K, {'dot': 'p2', 'moi': TDP_BD, 'tdp': ' alpha ', 'cu': MOI, 'da_xu_ly': MOI}, 200, 'rust'),
    ('k_moi_khong_ghi_de', 'trong', 'xem', 'POST', K, {'dot': 'moi', 'moi': '\\' + MOI, 'da_xu_ly_sheet': ' S1 '}, 200, 'rust'),
    ('k_tach_thon', 'trong', 'nv', 'POST', K, {'dot': 'p2', 'kieu': 'tach_thon'}, 200, 'rust'),
    ('k_tach_thon_cu_loc', 'trong', 'nv', 'POST', K, {'dot': 'p2', 'kieu': 'tach_thon_cu', 'loc_chu': 'co_chu'}, 200, 'rust'),
    ('k_tach_chua_phan_loai', 'trong', 'nv', 'POST', K, {'dot': 'p9', 'kieu': 'tach_thon'}, 200, 'rust'),
    ('k_da_lam_chua_co', 'trong', 'nv', 'POST', K, {'dot': 'moi', 'moi': MOI, 'da_lam_dia_ban': True}, 200, 'rust'),
    ('k_da_lam_va_file', 'trong', 'nv', 'POST', K, {'dot': 'moi', 'moi': MOI, 'da_lam_dia_ban': True, 'da_xu_ly': MOI}, 200, 'rust'),
    ('k_gach_dau', 'trong', 'nv', 'POST', K, {'dot': '-x', 'moi': MOI}, 200, 'rust'),
    ('k_ma_phien_sai', 'trong', 'nv', 'POST', K, {'dot': 'a/b', 'moi': MOI}, 200, 'rust'),
    ('k_ma_phien_trang', 'trong', 'nv', 'POST', K, {'dot': '   ', 'moi': MOI}, 200, 'rust'),
    ('k_che_do_sai', 'trong', 'nv', 'POST', K, {'dot': 'x', 'kieu': 'khac'}, 200, 'rust'),
    ('k_loc_chu_sai', 'trong', 'nv', 'POST', K, {'dot': 'x', 'loc_chu': 'khac'}, 200, 'rust'),
    ('k_loc_chu_khi_phan_loai', 'trong', 'nv', 'POST', K, {'dot': 'x', 'loc_chu': 'can_quy_chu', 'moi': MOI}, 200, 'rust'),
    ('k_thieu_moi', 'trong', 'nv', 'POST', K, {'dot': 'x'}, 200, 'rust'),
    ('k_duong_dan_sai', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': '../a.xlsx'}, 200, 'rust'),
    ('k_chua_co_file', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'cu': 'dau_vao/excel/khong.xlsx'}, 200, 'rust'),
    ('k_sheet_gach_dau', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'da_xu_ly_sheet': '-S'}, 200, 'rust'),
    ('k_sheet_gach_dau_sau_khoang_trang', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'da_xu_ly_sheet': '  -S'}, 200, 'rust'),
    ('k_tdp_sai', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'tdp': 'a/b'}, 200, 'rust'),
    ('k_tdp_gach_dau', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'tdp': '-T'}, 200, 'rust'),
    ('k_than_sai', 'trong', 'nv', 'POST', K, {'dot': '', 'tdp': 5}, 422, 'rust'),
    ('k_khong_quyen', 'trong', 'nv2', 'POST', K, {'dot': 'x', 'moi': MOI}, 403, 'rust'),
    ('k_dien_thoai', 'trong', 'dt', 'POST', K, {'dot': 'x', 'moi': MOI}, 403, 'rust'),
    ('k_khoa_tho', 'trong', 'tho', 'POST', K, {'dot': 'x', 'moi': MOI}, 403, 'rust'),
    ('k_bool_la', 'trong', 'nv', 'POST', K, {'dot': 'x', 'moi': MOI, 'da_lam_dia_ban': 1}, 200, 'python'),
    # --- xếp việc
    ('b_moi', 'trong', 'nv', 'POST', B, {'dot': 'moi', 'moi': MOI, 'cu': TDP_BD, 'tdp': 'beta'}, 201, 'rust'),
    ('b_sheet_khoang_trang', 'trong', 'nv', 'POST', B, {'dot': 'moi', 'moi': MOI, 'da_xu_ly_sheet': '  S1 '}, 201, 'rust'),
    ('b_ghi_de_chua_thay', 'trong', 'nv', 'POST', B, {'dot': 'p2', 'moi': MOI, 'da_thay_ghi_de': ''}, 409, 'rust'),
    ('b_ghi_de_da_thay', 'trong', 'nv', 'POST', B, {'dot': 'p2', 'moi': MOI, 'da_thay_ghi_de': 'p2'}, 201, 'rust'),
    ('b_ghi_de_khong_kiem', 'trong', 'nv', 'POST', B, {'dot': 'p2', 'moi': MOI, 'da_thay_ghi_de': None}, 201, 'rust'),
    ('b_tach_thon', 'trong', 'nv', 'POST', B, {'dot': 'p2', 'kieu': 'tach_thon', 'loc_chu': 'can_quy_chu', 'da_thay_ghi_de': ''}, 201, 'rust'),
    ('b_da_lam', 'trong', 'admin', 'POST', '/api/v1/dia-ban/{db1}/buoc-1', {'dot': 'q', 'moi': 'dau_vao/excel/b.xlsx', 'da_lam_dia_ban': True},
     201, 'rust'),
    ('b_dang_mo', 'mo', 'nv', 'POST', B, {'dot': 'moi', 'moi': MOI}, 409, 'rust'),
    ('b_lua_chon_sai', 'trong', 'nv', 'POST', B, {'dot': 'x', 'moi': ''}, 422, 'rust'),
    ('b_chua_co_file', 'trong', 'nv', 'POST', B, {'dot': 'x', 'moi': 'khong.xlsx'}, 422, 'rust'),
    ('b_chi_xem', 'trong', 'xem', 'POST', B, {'dot': 'moi', 'moi': MOI}, 403, 'rust'),
    ('b_khong_co_dia_ban', 'trong', 'admin', 'POST', '/api/v1/dia-ban/999999/buoc-1', {'dot': 'moi', 'moi': MOI}, 404, 'rust'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, pt, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, pt, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, trang_thai, ai, pt, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    ghi = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    doc = {('GET', d) for d in re.findall(r'tuyen!\(\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen/mod.rs').read_text('utf-8'))}
    assert TUYEN <= ghi | doc, TUYEN - ghi - doc
    ca = {(pt, re.sub(r'\{db\d\}', '{id}', d.split('?')[0])) for _, _, _, pt, d, _, ma, ben in CA if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
