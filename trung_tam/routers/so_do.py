"""Số đo của máy chủ cho quản trị viên (29/11/2026 — docs/ke-hoach-cai-thien.md PC-1, docs/may-chu-trung-tam.md mục 11a). Chỉ quản trị viên,
chỉ đọc, không có dữ liệu hồ sơ. Truy vấn chậm đã có bản Rust (07/12/2026, nhóm D); số đo cũng đã có bản Rust (07/12/2026, nhóm E+B,
rust/crates/may_chu/src/tuyen/so_do.rs): số đo do cửa đếm, ghi xuống PostgreSQL (so_do_tuyen / so_do_meta) thay vì giữ theo tiến trình
Python — bản Python này chỉ còn là đường lui khi cửa nhường.

GET /api/v1/quan-tri/so-do
    {tien_trinh: {tu_luc, giay_chay}, yeu_cau: {tong, loi_5xx, cham, nguong_cham_ms}, tuyen: [{tuyen, so, loi_5xx, cham, tb_ms,
    lon_nhat_ms}] (tổng thời gian lớn trước), be_ket_noi: {so_ket_noi, dang_muon, ranh, vuot}, cong: {so_cho, dang_giu, dang_cho, tu_choi},
    viec: {cho, cho_lau_nhat_phut, dang_lam, qua_han_thue}}. Số yêu cầu / độ trễ đếm trong bộ nhớ của TIẾN TRÌNH Python từ lúc khởi động
    (quan_sat.SoDo — khởi động lại là về 0); cửa Rust đã bật thì tuyến cửa tự trả lời không tính ở đây.
GET /api/v1/quan-tri/truy-van-cham?gioi_han=10&xep=tong|tb
    Câu SQL tốn thời gian nhất của CSDL này theo pg_stat_statements: {bat, ly_do, truy_van: [{cau, so_lan, tong_ms, tb_ms, lon_nhat_ms,
    row_count}]}. Chỉ câu SELECT / INSERT / UPDATE / DELETE / WITH — pg_stat_statements đã thay hằng số bằng $1, $2…; câu còn qua
    quan_sat.rut_gon (chuỗi → '?', số từ 5 chữ số → ?, tối đa 200 ký tự). Chưa bật (chưa CREATE EXTENSION, chưa nạp qua shared_preload_libraries) → bat false
    kèm câu cách bật (docs/quan-tri-may-chu.md mục 4)."""

import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query, Request
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from trung_tam import quan_sat
from trung_tam.csdl import SESSION
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1/quan-tri')

SQL_JOBS = text(
    "select count(*) filter (where trang_thai = 'cho' and coalesce(khong_truoc, tao_luc) <= now()), "
    "coalesce(extract(epoch from now() - min(coalesce(khong_truoc, tao_luc)) filter (where trang_thai = 'cho' and "
    "coalesce(khong_truoc, tao_luc) <= now())) / 60, 0), "
    "count(*) filter (where trang_thai = 'dang_lam'), count(*) filter (where trang_thai = 'dang_lam' and han_thue < now()) "
    "from viec where trang_thai in ('cho', 'dang_lam')")
SQL_PG_STAT = (
    'select query, calls, total_exec_time, mean_exec_time, max_exec_time, rows from pg_stat_statements '
    'where dbid = (select oid from pg_database where datname = current_database()) '
    "and query ~* '^\\s*(select|insert|update|delete|with)\\M' order by {xep} desc limit :n")
# Cột sắp xếp không bind được: xep (Literal tong|tb) chỉ chọn 1 trong 2 câu hằng viết sẵn.
_PG_STAT_BY_SORT = {
    'tong': text(SQL_PG_STAT.replace('{xep}', 'total_exec_time')),
    'tb': text(SQL_PG_STAT.replace('{xep}', 'mean_exec_time')),
}
NOT_INSTALLED_MESSAGE = ('Chưa cài pg_stat_statements trong CSDL này — chạy CREATE EXTENSION pg_stat_statements bằng tài khoản postgres '
                '(docs/quan-tri-may-chu.md mục 4).')
NOT_LOADED_MESSAGE = ('pg_stat_statements chưa nạp — thêm vào shared_preload_libraries của PostgreSQL rồi khởi động lại PostgreSQL '
                '(docs/quan-tri-may-chu.md mục 4).')
READ_FAILED_MESSAGE = 'Không đọc được pg_stat_statements: {code}.'


def _pool_stats(engine):
    """Bể kết nối của engine API (QueuePool 5 + 5 — csdl.tao_engine); bể không có hàm đó (bể của test) → None."""
    methods = {key: getattr(engine.pool, name, None) for key, name in (('so_ket_noi', 'size'), ('dang_muon', 'checkedout'), ('ranh', 'checkedin'),
                                                              ('vuot', 'overflow'))}
    return {key: method() if callable(method) else None for key, method in methods.items()}


@router.get('/so-do')
def so_do(request: Request, user: CurrentUser = ADMIN, session: Session = SESSION):
    state = request.app.state
    routes = state.metrics.snapshot()
    waiting, oldest_wait_minutes, running, lease_expired = session.execute(SQL_JOBS).one()
    return {'tien_trinh': {'tu_luc': datetime.fromtimestamp(state.metrics.started_at, UTC).isoformat(), 'giay_chay': int(time.time() - state.metrics.started_at)},
            'yeu_cau': {'tong': sum(route['so'] for route in routes), 'loi_5xx': sum(route['loi_5xx'] for route in routes), 'cham': sum(route['cham'] for route in routes),
                        'nguong_cham_ms': state.config.slow_ms},
            'tuyen': routes, 'be_ket_noi': _pool_stats(state.engine), 'cong': state.gate.trang_thai(),
            'viec': {'cho': waiting, 'cho_lau_nhat_phut': int(oldest_wait_minutes), 'dang_lam': running, 'qua_han_thue': lease_expired}}


@router.get('/truy-van-cham')
def truy_van_cham(gioi_han: int = Query(10, ge=1, le=50), xep: Literal['tong', 'tb'] = 'tong', user: CurrentUser = ADMIN,
                  session: Session = SESSION):
    try:
        with session.begin_nested():                  # câu hỏng (chưa bật) chỉ hủy savepoint, phiên của yêu cầu dùng tiếp được
            rows = session.execute(_PG_STAT_BY_SORT[xep], {'n': gioi_han}).all()
    except DBAPIError as error:
        code = getattr(error.orig, 'sqlstate', None)
        reason = NOT_INSTALLED_MESSAGE if code == '42P01' else NOT_LOADED_MESSAGE if code == '55000' else READ_FAILED_MESSAGE.format(code=code or 'lỗi lạ')
        return {'bat': False, 'ly_do': reason, 'truy_van': []}
    return {'bat': True, 'ly_do': None,
            'truy_van': [{'cau': quan_sat.shorten(query), 'so_lan': calls, 'tong_ms': round(total_ms, 1), 'tb_ms': round(mean_ms, 1), 'lon_nhat_ms': round(max_ms, 1),
                          'so_dong': row_count} for query, calls, total_ms, mean_ms, max_ms, row_count in rows]}
