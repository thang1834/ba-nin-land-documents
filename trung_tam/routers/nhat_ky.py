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
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _loc(nguoi_dung_id: int | None = None, thiet_bi_id: int | None = None, dia_ban_id: int | None = None, doi_tuong: str | None = None, hanh_dong: str | None = None,
         nguon: str | None = None, luot: str | None = None, tim: str | None = None, tu_luc: datetime | None = None,
         den_luc: datetime | None = None):
    return locals()


BoLoc = Annotated[dict, Depends(_loc)]


@router.get('/nhat-ky')
def nhat_ky(loc: BoLoc, truoc_id: int | None = None, trang: int | None = Query(None, ge=1, le=X.TRANG_TOI_DA),
            gioi_han: int = Query(100, ge=1, le=500), ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    dk = X.dieu_kien(**loc, truoc_id=truoc_id)
    cau = select(M.NhatKy).where(*dk).order_by(M.NhatKy.id.desc()).limit(gioi_han)
    if trang is None:
        return [X.dong(d) for d in phien.execute(cau).scalars()]
    tong = phien.execute(select(func.count()).select_from(M.NhatKy).where(*dk)).scalar()
    return {'dong': [X.dong(d) for d in phien.execute(cau.offset((trang - 1) * gioi_han)).scalars()], 'tong': tong}


@router.get('/nhat-ky/loc')
def o_loc(ai: NguoiHienTai = ADMIN):
    return {'hanh_dong': X.TEN_HANH_DONG, 'doi_tuong': X.TEN_DOI_TUONG}


@router.get('/nhat-ky/xuat')
def xuat(loc: BoLoc, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    try:
        nd, n = X.xuat_excel(phien, X.dieu_kien(**loc))
    except X.QuaNhieu:
        raise LoiApi(422, DU_LIEU_SAI, f'Bộ lọc đang chọn ra hơn {X.TRAN_EXCEL:,} dòng — thu hẹp khoảng ngày rồi xuất lại.'.replace(',', '.')) from None
    NK.ghi(phien, ai, 'xuat_excel', 'nhat_ky', sau={'so_dong': n, 'loc': {k: X.chu(v) if not isinstance(v, datetime) else v.isoformat()
                                                                         for k, v in loc.items() if v not in (None, '')}},
           dia_ban_id=loc['dia_ban_id'])
    ten = f'nhat_ky_{datetime.now(X.GIO_VN):%Y-%m-%d_%H%M}.xlsx'  # ngày ISO cuối tên (docs/quy-uoc-ten-file.md)
    # #1034: nhật ký quản trị chứa lịch sử sửa hồ sơ — không đệm như báo cáo tải về
    return Response(nd, media_type=XLSX, headers={'Content-Disposition': f'attachment; filename="{ten}"',
                                                  'Cache-Control': 'private, no-store'})


@router.get('/nhat-ky/{id_}/chi-tiet')
def chi_tiet(id_: int, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    d = phien.get(M.NhatKy, id_)
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng nhật ký này.')
    return X.chi_tiet(phien, d)
