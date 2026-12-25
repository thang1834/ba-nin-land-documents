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
from trung_tam.csdl import PHIEN
from trung_tam.dau_tep import dau_ten_file
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _filters(nguoi_dung_id: int | None = None, thiet_bi_id: int | None = None, dia_ban_id: int | None = None, doi_tuong: str | None = None, hanh_dong: str | None = None,
         nguon: str | None = None, luot: str | None = None, tim: str | None = None, tu_luc: datetime | None = None,
         den_luc: datetime | None = None):
    return locals()


Filters = Annotated[dict, Depends(_filters)]


@router.get('/nhat-ky')
def nhat_ky(filters: Filters, truoc_id: int | None = None, trang: int | None = Query(None, ge=1, le=X.TRANG_TOI_DA),
            gioi_han: int = Query(100, ge=1, le=500), user: NguoiHienTai = ADMIN, session: Session = PHIEN):
    conditions = X.dieu_kien(**filters, truoc_id=truoc_id)
    query = select(M.NhatKy).where(*conditions).order_by(M.NhatKy.id.desc()).limit(gioi_han)
    if trang is None:
        return [X.dong(row) for row in session.execute(query).scalars()]
    total = session.execute(select(func.count()).select_from(M.NhatKy).where(*conditions)).scalar()
    return {'dong': [X.dong(row) for row in session.execute(query.offset((trang - 1) * gioi_han)).scalars()], 'tong': total}


@router.get('/nhat-ky/loc')
def o_loc(user: NguoiHienTai = ADMIN):
    return {'hanh_dong': X.TEN_HANH_DONG, 'doi_tuong': X.TEN_DOI_TUONG}


@router.get('/nhat-ky/xuat')
def xuat(filters: Filters, user: NguoiHienTai = ADMIN, session: Session = PHIEN):
    try:
        content, row_count = X.xuat_excel(session, X.dieu_kien(**filters))
    except X.QuaNhieu:
        raise LoiApi(422, DU_LIEU_SAI, f'Bộ lọc đang chọn ra hơn {X.TRAN_EXCEL:,} dòng — thu hẹp khoảng ngày rồi xuất lại.'.replace(',', '.')) from None
    NK.ghi(session, user, 'xuat_excel', 'nhat_ky', sau={'so_dong': row_count, 'loc': {key: X.chu(value) if not isinstance(value, datetime) else value.isoformat()
                                                                         for key, value in filters.items() if value not in (None, '')}},
           dia_ban_id=filters['dia_ban_id'])
    filename = f'nhat_ky_{datetime.now(X.GIO_VN):%Y-%m-%d_%H%M}.xlsx'  # ngày ISO cuối tên (docs/quy-uoc-ten-file.md)
    # #1034: nhật ký quản trị chứa lịch sử sửa hồ sơ — không đệm như báo cáo tải về
    return Response(content, media_type=XLSX, headers={'Content-Disposition': dau_ten_file(filename),
                                                  'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})  # #1033


@router.get('/nhat-ky/{id_}/chi-tiet')
def chi_tiet(id_: int, user: NguoiHienTai = ADMIN, session: Session = PHIEN):
    row = session.get(M.NhatKy, id_)
    if row is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng nhật ký này.')
    return X.chi_tiet(session, row)
