"""Kiểm trùng xuyên trang (28/11/2026 — trung_tam/kiem_trung.py, docs/ke-hoach-cai-thien.md CN-5).

POST /api/v1/dia-ban/{id}/kiem-trung  thân {ma, to_thua, cccd, bo_qua_don, bo_qua_tn}
GET  /api/v1/dia-ban/{id}/kiem-trung?ma=&to_thua=&bo_qua_don=&bo_qua_tn=
                                    quyền xem — {khoa, nhom: [{ma, ds, con_nua}]} theo thứ tự tiep_nhan, nhap_don, ra_soat_ocr, so_theo_doi, da_lam:
                                    nơi cùng địa bàn đã có ĐÚNG mã GCN / tờ–thửa / số CCCD đó, mỗi kết quả {nhan, phu, khop: [ma | to_thua | cccd],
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
from trung_tam.csdl import PHIEN
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')


class HoiKiemTrung(BaseModel):
    ma: str = Field(default='', max_length=100)
    to_thua: str = Field(default='', max_length=40)
    cccd: str = Field(default='', max_length=40)
    bo_qua_don: int | None = Field(default=None, ge=1)
    bo_qua_tn: int | None = Field(default=None, ge=1)


def _kiem(phien, ai, id_, ma, to_thua, cccd, bo_qua_don, bo_qua_tn):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    try:
        khoa = KT.chuan_khoa(ma, to_thua, cccd)
    except KT.KhoaSai as e:
        raise LoiApi(422, DU_LIEU_SAI, e.thong_bao, truong=e.truong) from None
    return KT.kiem_trung(phien, ai, id_, khoa, {'don': bo_qua_don, 'tn': bo_qua_tn})


@router.post('/dia-ban/{id_}/kiem-trung')
def kiem_trung_than(id_: int, than: HoiKiemTrung, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _kiem(phien, ai, id_, than.ma, than.to_thua, than.cccd, than.bo_qua_don, than.bo_qua_tn)


@router.get('/dia-ban/{id_}/kiem-trung')
def kiem_trung(id_: int, request: Request, ma: str = Query('', max_length=100), to_thua: str = Query('', max_length=40),
               bo_qua_don: int | None = Query(None, ge=1), bo_qua_tn: int | None = Query(None, ge=1),
               ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if 'cccd' in request.query_params:
        raise LoiApi(422, DU_LIEU_SAI, 'Số CCCD gửi trong thân yêu cầu POST, không để trong địa chỉ.', truong='cccd')
    return _kiem(phien, ai, id_, ma, to_thua, '', bo_qua_don, bo_qua_tn)
