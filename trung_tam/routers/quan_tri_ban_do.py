"""Trang Quản trị → Bộ bản đồ trên bản web / app Windows (18/11/2026 — trung_tam/quan_tri_ban_do.py): cùng khuôn thân gửi và trả lời
với /api/quan-tri-ban-do/… của máy chủ giao diện trên máy (ui/api/routers/quan_tri_ban_do.py) để màn hình MucBoBanDo.vue dùng chung
(nguồn đổi ở components/quan_tri_ban_do/nguon.ts). Chỉ quản trị viên. Bảng bộ + danh sách tờ đọc từ GET /ban-do/tong-quan (routers/
ban_do.py); đưa .dgn lên bằng PUT /ban-do/dgn (routers/tho.py); việc đọc xem / hủy / nhật ký ở bảng Việc đọc bản đồ (routers/viec.py).

GET    /api/v1/dia-ban/{id}/quan-tri-ban-do/bo                       {so_dgn: {mã bộ: số file .dgn trên máy chủ}}
GET    /api/v1/dia-ban/{id}/quan-tri-ban-do/bo/file?ma=              bảng file .dgn của bộ, file cần đọc, tờ không rõ nguồn
POST   /api/v1/dia-ban/{id}/quan-tri-ban-do/bo                       {ten, mau?} → {ma}: Thêm bộ
PUT    /api/v1/dia-ban/{id}/quan-tri-ban-do/bo                       {ma, ten?, mau?, xa_cu?} → {ma}: Sửa bộ
PUT    /api/v1/dia-ban/{id}/quan-tri-ban-do/bo-chinh                 {ma} → {ma}: Đặt bộ chính
DELETE /api/v1/dia-ban/{id}/quan-tri-ban-do/bo?ma=                   → {ma, chinh}: Bỏ bộ (cất mềm, .dgn dời sang _cu_<giờ>/)
POST   /api/v1/dia-ban/{id}/quan-tri-ban-do/doc                      {ma, kieu: can_doc | chon | tat_ca, ten?, so_to?} → 201 {viec,
                                                                     dung_so_to}: xếp việc đọc ở máy thợ
DELETE /api/v1/dia-ban/{id}/quan-tri-ban-do/to-khong-ro-nguon?ma=&da_thay=   → {da_xoa}: Xóa hẳn tờ không rõ nguồn
Đang có việc đọc bản đồ chờ / chạy ở địa bàn → 423 cho mọi lệnh ghi."""

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import quan_tri_ban_do as QB
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.loi import KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/quan-tri-ban-do')
MA = Query(..., min_length=1, max_length=60)


def _db(phien, id_):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    return db


MAU_BO = r'^(#[0-9a-fA-F]{6}\n?)?$'     # '' = màu mặc định; chặn CSS injection qua màu bộ (#1032), lõi _kiem_mau kiểm lại


class TaoBo(BaseModel):
    ten: str = Field(max_length=200)
    mau: str = Field('', max_length=20, pattern=MAU_BO)


class SuaBo(BaseModel):
    ma: str = Field(max_length=60)
    ten: str | None = Field(None, max_length=200)
    mau: str | None = Field(None, max_length=20, pattern=MAU_BO)
    xa_cu: str | None = Field(None, max_length=200)     # '' = không thuộc xã cũ nào; None = giữ nguyên


class MaBo(BaseModel):
    ma: str = Field(max_length=60)


class Doc(BaseModel):
    ma: str = Field(max_length=60)
    kieu: str = Field(max_length=20)
    ten: list[str] = Field([], max_length=500)
    so_to: str = Field('', max_length=10)


@router.get('/bo')
def so_file_cua_bo(id_: int, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'so_dgn': QB.so_dgn(phien, _db(phien, id_))}


@router.get('/bo/file')
def bang_file(id_: int, ma: str = MA, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return QB.bang_file(phien, _db(phien, id_), ma)


@router.post('/bo')
def tao_bo(id_: int, than: TaoBo, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'ma': QB.tao_bo(phien, ai, _db(phien, id_), than.ten, than.mau)}


@router.put('/bo')
def sua_bo(id_: int, than: SuaBo, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'ma': QB.sua_bo(phien, ai, _db(phien, id_), than.ma, than.ten, than.mau or None, than.xa_cu)}


@router.put('/bo-chinh')
def dat_bo_chinh(id_: int, than: MaBo, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'ma': QB.dat_bo_chinh(phien, ai, _db(phien, id_), than.ma)}


@router.delete('/bo')
def bo_bo(id_: int, ma: str = MA, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'ma': ma, 'chinh': QB.bo_bo(phien, ai, _db(phien, id_), ma)}


@router.post('/doc', status_code=201)
def doc(id_: int, than: Doc, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    v, so_to = QB.doc(phien, ai, _db(phien, id_), than.ma, than.kieu, than.ten, than.so_to)
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'tham_so': v.tham_so}, dia_ban_id=id_)
    return {'viec': V.ra_viec(v), 'dung_so_to': bool(so_to)}


@router.delete('/to-khong-ro-nguon')
def xoa_khong_ro(id_: int, ma: str = MA, da_thay: int = Query(..., ge=0), ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return {'da_xoa': QB.xoa_khong_ro(phien, ai, _db(phien, id_), ma, da_thay)}
