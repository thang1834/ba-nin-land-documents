"""Kiểm trùng xuyên trang (28/11/2026 — trung_tam/kiem_trung.py, docs/ke-hoach-cai-thien.md CN-5).

POST /api/v1/dia-ban/{id}/kiem-trung  thân {ma, sheet_parcel, cccd, bo_qua_don, bo_qua_tn}
GET  /api/v1/dia-ban/{id}/kiem-trung?ma=&sheet_parcel=&bo_qua_don=&bo_qua_tn=
                                    quyền xem — {khoa, nhom: [{ma, ds, con_nua}]} theo thứ tự tiep_nhan, nhap_don, ra_soat_ocr, so_theo_doi, da_lam:
                                    nơi cùng địa bàn đã có ĐÚNG mã GCN / tờ–thửa / số CCCD đó, mỗi kết quả {nhan, phu, khop: [ma | sheet_parcel | cccd],
                                    + khóa để mở bản kia}, tối đa tim.SO_MOI_NHOM mỗi nhóm. Phải cho ít nhất một khóa (422 du_lieu_sai kèm tên tham số);
                                    cccd đủ 9 / 12 số — hỏi theo cccd ghi một dòng nhật ký `tim_cccd` (chỉ bốn số cuối).
                                    Số CCCD CHỈ nhận ở thân POST (29/11/2026): số định danh không nằm trong địa chỉ (nhật ký Caddy / proxy, lịch
                                    sử trình duyệt) — GET có `cccd` → 422 truong cccd, không tra, không ghi nhật ký.

Cửa Rust (02/12/2026): GET — rust/crates/may_chu/src/tuyen/kiem_trung.rs; POST — tuyen_ghi/kiem_trung.rs (tuyến ghi: mặc định Python).
Sửa quy tắc ở đây hay ở trung_tam/kiem_trung.py thì sửa bản Rust cùng lần (test: tests/may_chu_trung_tam/test_cua_rust_ban_giao_kiem_trung.py)."""

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import kiem_trung as KT
from trung_tam import mo_hinh as M
from trung_tam.csdl import SESSION
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')


class HoiKiemTrung(BaseModel):
    ma: str = Field(default='', max_length=100)
    to_thua: str = Field(default='', max_length=40)
    cccd: str = Field(default='', max_length=40)
    bo_qua_don: int | None = Field(default=None, ge=1)
    bo_qua_tn: int | None = Field(default=None, ge=1)


def _check(session, user, locality_id, code, map_parcel, id_number, skip_form, skip_intake):
    if session.get(M.Locality, locality_id) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, locality_id, 'xem')
    try:
        keys = KT.normalize_key(code, map_parcel, id_number)
    except KT.WrongKey as error:
        raise ApiError(422, INVALID_DATA, error.message, truong=error.field) from None
    return KT.duplicate_check(session, user, locality_id, keys, {'don': skip_form, 'tn': skip_intake})


@router.post('/dia-ban/{id_}/kiem-trung')
def kiem_trung_than(id_: int, body: HoiKiemTrung, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _check(session, user, id_, body.ma, body.to_thua, body.cccd, body.bo_qua_don, body.bo_qua_tn)


@router.get('/dia-ban/{id_}/kiem-trung')
def kiem_trung(id_: int, request: Request, ma: str = Query('', max_length=100), to_thua: str = Query('', max_length=40),
               bo_qua_don: int | None = Query(None, ge=1), bo_qua_tn: int | None = Query(None, ge=1),
               user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if 'cccd' in request.query_params:
        raise ApiError(422, INVALID_DATA, 'Số CCCD gửi trong thân yêu cầu POST, không để trong địa chỉ.', truong='cccd')
    return _check(session, user, id_, ma, to_thua, '', bo_qua_don, bo_qua_tn)
