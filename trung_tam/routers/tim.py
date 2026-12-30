"""Tìm toàn cục của bảng lệnh Ctrl K (28/11/2026 — trung_tam/tim.py).

GET /api/v1/dia-ban/{id}/tim?q=     quyền xem — {kieu: ma | sheet_parcel | ten, nhom: [{ma, ds, con_nua}]} theo thứ tự tiep_nhan, nhap_don,
                                    ra_soat_ocr, so_theo_doi; mỗi nhóm tối đa tim.SO_MOI_NHOM kết quả {nhan, phu, + khóa để mở đúng mục}.
                                    q gộp khoảng trắng còn dưới 2 ký tự → 422 du_lieu_sai.

Chỉ dữ liệu của địa bàn trong đường dẫn (cùng địa bàn xem hồ sơ / đơn của nhau — 24/11/2026). Cửa Rust có bản riêng
(rust/crates/may_chu/src/tuyen/tim.rs, so với bản này ở tests/may_chu_trung_tam/test_cua_rust_tim.py) — đổi hành vi thì sửa cả hai."""

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import tim as TIM
from trung_tam.csdl import PHIEN
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')


@router.get('/dia-ban/{id_}/tim')
def tim(id_: int, q: str = Query('', max_length=100), actor: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, actor, id_, 'xem')
    query_text = ' '.join(q.split())
    if len(query_text) < 2:
        raise LoiApi(422, DU_LIEU_SAI, 'Gõ ít nhất 2 ký tự để tìm.', truong='q')
    return TIM.tim(session, id_, query_text)
