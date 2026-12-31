"""Nhật ký cho trang Quản trị → Nhật ký — mọi tuyến chỉ quản trị viên (trung_tam/nhat_ky_xem.py).

GET /api/v1/nhat-ky?nguoi_dung_id=&thiet_bi_id=&dia_ban_id=&doi_tuong=&hanh_dong=&nguon=&luot=&tim=&tu_luc=&den_luc=&truoc_id=&trang=&gioi_han=
    Nhật ký mới trước. Có `trang` (từ 1, cỡ trang = `gioi_han`) → {dong: [...], tong: số dòng khớp bộ lọc}; không có → danh sách như cũ,
    `truoc_id` = id nhỏ nhất của trang trước để lấy trang kế. `tim`: chữ có trong mã hồ sơ / đơn / dòng / tờ-thửa, phần trước / sau, Gmail /
    họ tên người làm, tên máy, tên việc / loại / nguồn (nhat_ky_xem.dieu_kien).
    Bản Rust (rust/crates/may_chu/src/tuyen/nhat_ky.rs) phục vụ cùng tuyến này: đổi ở đây thì đổi ở đó.
GET /api/v1/nhat-ky/loc                  {hanh_dong: {mã: tên}, doi_tuong: {mã: tên}} cho ô lọc và cột Việc
GET /api/v1/nhat-ky/{id}/chi-tiet        dòng nhật ký + `o` (ô khác nhau của trước / sau) + `dong`: các dòng lịch sử cùng lượt, mỗi dòng
                                         {bang, ten_bang, viec, ma, nhom, o: [{cot, ten, cu, moi}]} (tối đa 200), `con` = số dòng chưa trả
GET /api/v1/nhat-ky/xuat?<bộ lọc>        file Excel theo bộ lọc, mỗi ô sửa một dòng; quá 50.000 dòng → 422. Ghi một dòng nhật ký
    Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhat_ky_xuat.rs (viết sổ như openpyxl write_only) — đổi ở đây thì đổi ở đó."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky as NK
from trung_tam import nhat_ky_xem as X
from trung_tam.csdl import SESSION
from trung_tam.dau_tep import file_name_prefix
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _filters(nguoi_dung_id: int | None = None, thiet_bi_id: int | None = None, dia_ban_id: int | None = None, doi_tuong: str | None = None, hanh_dong: str | None = None,
         nguon: str | None = None, luot: str | None = None, tim: str | None = None, tu_luc: datetime | None = None,
         den_luc: datetime | None = None):
    return locals()


Filters = Annotated[dict, Depends(_filters)]

_FILTER_KEY = {'nguoi_dung_id': 'user_id', 'thiet_bi_id': 'device_id', 'dia_ban_id': 'locality_id', 'doi_tuong': 'object',
               'hanh_dong': 'action', 'nguon': 'source', 'luot': 'turn', 'tim': 'find', 'tu_luc': 'from_time', 'den_luc': 'to_time'}


def _condition(filters, **extra):
    return X.condition(**{_FILTER_KEY[k]: v for k, v in filters.items()}, **extra)


@router.get('/nhat-ky')
def nhat_ky(filters: Filters, truoc_id: int | None = None, trang: int | None = Query(None, ge=1, le=X.PAGE_MAXIMUM),
            gioi_han: int = Query(100, ge=1, le=500), user: CurrentUser = ADMIN, session: Session = SESSION):
    conditions = _condition(filters, before_id=truoc_id)
    query = select(M.AuditLog).where(*conditions).order_by(M.AuditLog.id.desc()).limit(gioi_han)
    if trang is None:
        return [X.row(row) for row in session.execute(query).scalars()]
    total = session.execute(select(func.count()).select_from(M.AuditLog).where(*conditions)).scalar()
    return {'dong': [X.row(row) for row in session.execute(query.offset((trang - 1) * gioi_han)).scalars()], 'tong': total}


@router.get('/nhat-ky/loc')
def o_loc(user: CurrentUser = ADMIN):
    return {'hanh_dong': X.ACTION_NAME, 'doi_tuong': X.OBJECT_NAME}


@router.get('/nhat-ky/xuat')
def xuat(filters: Filters, user: CurrentUser = ADMIN, session: Session = SESSION):
    try:
        content, row_count = X.export_excel(session, _condition(filters))
    except X.TooMany:
        raise ApiError(422, INVALID_DATA, f'Bộ lọc đang chọn ra hơn {X.CAP_EXCEL:,} dòng — thu hẹp khoảng ngày rồi xuất lại.'.replace(',', '.')) from None
    NK.write(session, user, 'xuat_excel', 'nhat_ky', after={'so_dong': row_count, 'loc': {key: X.text(value) if not isinstance(value, datetime) else value.isoformat()
                                                                         for key, value in filters.items() if value not in (None, '')}},
           locality_id=filters['dia_ban_id'])
    filename = f'nhat_ky_{datetime.now(X.VN_TIME):%Y-%m-%d_%H%M}.xlsx'  # ngày ISO cuối tên (docs/quy-uoc-ten-file.md)
    # #1034: nhật ký quản trị chứa lịch sử sửa hồ sơ — không đệm như báo cáo tải về
    return Response(content, media_type=XLSX, headers={'Content-Disposition': file_name_prefix(filename),
                                                  'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})  # #1033


@router.get('/nhat-ky/{id_}/chi-tiet')
def chi_tiet(id_: int, user: CurrentUser = ADMIN, session: Session = SESSION):
    row = session.get(M.AuditLog, id_)
    if row is None:
        raise ApiError(404, NOT_FOUND, 'Không có dòng nhật ký này.')
    return X.detail(session, row)
