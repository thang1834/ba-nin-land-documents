"""Số đo cho quản trị viên (trung_tam/routers/so_do.py — docs/ke-hoach-cai-thien.md PC-1): GET /api/v1/quan-tri/so-do (số yêu cầu / độ
trễ theo mẫu tuyến, bể kết nối, cổng phiên, hàng việc) và GET /api/v1/quan-tri/truy-van-cham (top câu SQL của pg_stat_statements). Chỉ
quản trị viên (ma trận BM-2 kiểm người khác). PostgreSQL thử thường không bật pg_stat_statements: ca đọc thật nhận cả hai trạng thái, ca
nội dung dùng view tạm cùng tên trên kết nối của test (lược đồ tạm được tìm trước — chỉ chạy trong tiến trình)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam.routers import so_do as SD


def test_so_do_dem_theo_mau_tuyen_va_hang_viec(may_khach, vao, phien):
    db = M.DiaBan(ma='tinh_t/xa_sd', ten_tinh='Tỉnh T', ten_xa='Xã SĐ')
    phien.add(db)
    phien.flush()
    gio = datetime.now(UTC)
    phien.add_all([M.Viec(dia_ban_id=db.id, loai='buoc_2', tao_luc=gio - timedelta(minutes=90)),
                   M.Viec(dia_ban_id=db.id, loai='buoc_2', khong_truoc=gio + timedelta(hours=1)),             # hẹn giờ, chưa tới: không tính
                   M.Viec(dia_ban_id=db.id, loai='ocr', trang_thai='dang_lam', han_thue=gio - timedelta(minutes=5)),
                   M.Viec(dia_ban_id=db.id, loai='ocr', trang_thai='xong')])
    phien.commit()
    h = vao('admin@gmail.com', 'admin')
    assert may_khach.get('/api/v1/quan-tri/so-do', headers=vao('nv@gmail.com')).status_code == 403
    assert may_khach.get('/api/v1/quan-tri/so-do', headers=h).status_code == 200
    kq = may_khach.get('/api/v1/quan-tri/so-do', headers=h).json()
    t = next(t for t in kq['tuyen'] if t['tuyen'] == 'GET /api/v1/quan-tri/so-do')    # mẫu tuyến, không đường dẫn thật
    assert t['so'] >= 2 and t['loi_5xx'] == 0 and t['lon_nhat_ms'] >= t['tb_ms'] >= 0
    assert kq['yeu_cau']['tong'] >= sum(x['so'] for x in kq['tuyen'] if x['tuyen'] == t['tuyen'])
    assert set(kq['be_ket_noi']) == {'so_ket_noi', 'dang_muon', 'ranh', 'vuot'}
    assert set(kq['cong']) == {'so_cho', 'dang_giu', 'dang_cho', 'tu_choi'} and kq['cong']['dang_giu'] >= 1      # chính yêu cầu này
    assert kq['viec']['cho'] >= 1 and kq['viec']['cho_lau_nhat_phut'] >= 89
    assert kq['viec']['dang_lam'] >= 1 and kq['viec']['qua_han_thue'] >= 1
    assert kq['tien_trinh']['giay_chay'] >= 0 and kq['yeu_cau']['nguong_cham_ms'] >= 0


def test_truy_van_cham_tren_csdl_thu(may_khach, vao):
    """PostgreSQL thử có hay không có pg_stat_statements đều trả 200; chưa bật thì có câu cách bật."""
    r = may_khach.get('/api/v1/quan-tri/truy-van-cham', headers=vao('admin@gmail.com', 'admin'))
    assert r.status_code == 200, r.text
    kq = r.json()
    if kq['bat']:
        assert kq['ly_do'] is None and all("'" not in c['cau'].replace("'?'", '') for c in kq['truy_van'])
    else:
        assert kq['ly_do'] in (SD.NOT_INSTALLED_MESSAGE, SD.NOT_LOADED_MESSAGE) and kq['truy_van'] == []
    assert may_khach.get('/api/v1/quan-tri/truy-van-cham', params={'gioi_han': 51}, headers=vao('admin@gmail.com', 'admin')).status_code == 422


@pytest.mark.chi_python('view tạm pg_stat_statements trên kết nối của test')
def test_truy_van_cham_loc_va_che(may_khach, vao, phien):
    phien.execute(text(
        "create temp view pg_stat_statements as select * from (values "
        "((select oid from pg_database where datname = current_database()), 'select * from tn_ho_so where ma = $1 and ten = ''Nguyễn Văn A''', "
        "5::bigint, 1000.0::float8, 200.0::float8, 500.0::float8, 5::bigint), "
        "((select oid from pg_database where datname = current_database()), '  WITH a as (select 1) select * from a', 2, 900.0, 450.0, 460.0, 2), "
        "((select oid from pg_database where datname = current_database()), 'SET application_name = ''Trần Thị B''', 99, 5000.0, 50.0, 60.0, 0), "
        "((select oid from pg_database where datname = current_database()), '<insufficient privilege>', 1, 9000.0, 9000.0, 9000.0, 0), "
        "(0::oid, 'select 1 from csdl_khac', 1, 8000.0, 8000.0, 8000.0, 1)"
        ") v(dbid, query, calls, total_exec_time, mean_exec_time, max_exec_time, rows)"))
    h = vao('admin@gmail.com', 'admin')
    kq = may_khach.get('/api/v1/quan-tri/truy-van-cham', headers=h).json()
    assert kq['bat'] is True and kq['ly_do'] is None
    assert [c['cau'] for c in kq['truy_van']] == ["select * from tn_ho_so where ma = $1 and ten = '?'", 'WITH a as (select 1) select * from a']
    assert kq['truy_van'][0] == {'cau': kq['truy_van'][0]['cau'], 'so_lan': 5, 'tong_ms': 1000.0, 'tb_ms': 200.0, 'lon_nhat_ms': 500.0, 'so_dong': 5}
    kq = may_khach.get('/api/v1/quan-tri/truy-van-cham', params={'xep': 'tb', 'gioi_han': 1}, headers=h).json()
    assert [c['so_lan'] for c in kq['truy_van']] == [2]


@pytest.mark.chi_python('đổi câu SQL của tiến trình Python')
def test_truy_van_cham_chua_cai(may_khach, vao, monkeypatch):
    monkeypatch.setattr(SD, 'SQL_PG_STAT', SD.SQL_PG_STAT.replace('from pg_stat_statements', 'from pg_stat_statements_khong_co'))
    h = vao('admin@gmail.com', 'admin')
    assert may_khach.get('/api/v1/quan-tri/truy-van-cham', headers=h).json() == {'bat': False, 'ly_do': SD.NOT_INSTALLED_MESSAGE, 'truy_van': []}
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 200               # phiên / kết nối vẫn dùng tiếp được
