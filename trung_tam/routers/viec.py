"""Hàng đợi việc (trung_tam/viec.py) — người dùng xếp / xem / hủy việc; máy làm việc (máy quản trị chạy OCR, đọc DGN — "thợ") nhận việc,
gia hạn, báo xong / lỗi.

POST /api/v1/dia-ban/{id}/viec         quyền sửa — {loai, tham_so?, phien_ocr_id?, khoa_trung?} → 201; trùng khoa_trung đang mở → 409 da_co;
                                       loại việc ảnh của máy thợ (viec.LOAI_ANH: anh_trang, doc_phieu…) → 422 (chỉ máy chủ tự xếp);
                                       việc gọi 9router (may_tho.dung_llm) / nhắm máy thợ của quản trị viên: chỉ quản trị viên (403)
GET  /api/v1/dia-ban/{id}/viec         quyền xem — việc của địa bàn, mới nhất trước (?trang_thai=, ?gioi_han= tối đa 200, ?gon=true:
                                       `ket_qua` bỏ các khóa nặng KHOA_NANG — kế hoạch đổi tên, hai nhật ký, kết quả từng file — và ghi tên
                                       khóa đã bỏ vào `ket_qua.rut_gon`; trang theo dõi danh sách dùng bản gọn, cần đủ thì đọc một việc)
GET  /api/v1/dia-ban/{id}/viec-ton     quyền xem — thanh bên (28/11/2026, trung_tam/viec_ton.py): {may_tho: {song, nghe_luc}, viec: {cho,
                                       dang_lam, so_cua_toi, cua_toi: [{id, loai, trang_thai, tien_do}]}, ton: {tiep_nhan,
                                       tiep_nhan_tong, so_ngay, chua_kiem, bao_cao}} — chỉ đếm, không tên máy thợ
GET  /api/v1/viec/{id}                 quyền xem — một việc, `ket_qua` đầy đủ
POST /api/v1/viec/{id}/huy             quyền sửa — hủy việc đang chờ / đang làm
POST /api/v1/viec/nhan                 quản trị viên — {loai: [...], dia_ban_id?, giay_thue?, may?: {ten_may, ten_may_nb, llm: {ok, ly_do}}}
                                       → {viec: {...} | null}; `may`: máy thợ báo tên máy + tình trạng 9router (lưu vào thiết bị)
POST /api/v1/viec/{id}/gia-han         quản trị viên, đúng thiết bị đang giữ — {lan_nhan, giay_thue?, tien_do?, thong_bao?}
POST /api/v1/viec/{id}/xong            như trên — {lan_nhan, ket_qua?}
POST /api/v1/viec/{id}/loi             như trên — {lan_nhan, loi, thu_lai?, ket_qua?} (ket_qua: nhật ký để lại khi việc kết thúc ở lỗi)

Các lệnh ghi nhận Idempotency-Key (máy làm việc mất mạng giữa lúc báo xong, gửi lại không thành lỗi `mat_viec`). Tạo / hủy / xong / lỗi
có nhật ký; mọi chuyển trạng thái có sự kiện `viec`."""

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import dong_bo, nhat_ky, viec_ton
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
JOB_KIND_PATTERN = r'^[a-z0-9_]{1,40}$'
LEASE_SECONDS_FIELD = Field(default=V.GIAY_THUE_MAC_DINH, ge=30, le=3600)
# 02/12/2026 (kiểm chéo #975): việc ảnh của máy thợ (viec.LOAI_ANH) nêu tệp kho trong tham_so.tep — tạo tay thì khóa thợ tải được tệp
# bất kỳ (ảnh CCCD địa bàn khác) và kết quả đọc hiện ở GET /viec/{id}; chỉ máy chủ tự xếp. Cửa Rust (tuyen_ghi/viec.rs) cùng câu.
IMAGE_JOB_MESSAGE = 'Việc ảnh / đọc phiếu của máy thợ chỉ máy chủ tự xếp — không tạo bằng tay được.'
# 14/12/2026 (#1027): đổi tên nhắm thư mục máy thợ phải qua tuyến riêng doi-ten (kiểm nhắm máy/chủ máy) — tạo tay qua
# tuyến generic bỏ qua các kiểm đó. Cửa Rust (tuyen_ghi/viec.rs) cùng câu.
RENAME_JOB_KINDS = ('doi_ten_doc', 'doi_ten_doi')
RENAME_JOB_MESSAGE = 'Việc đổi tên chỉ xếp qua trang Đổi tên — không tạo bằng tay được.'
UPLOAD_JOB_MESSAGE = 'Đẩy dữ liệu từ máy quản trị chỉ quản trị viên xếp được — nhờ quản trị viên chạy.'
LOG_COLUMNS = ('loai', 'phien_ocr_id', 'khoa_trung', 'tham_so', 'trang_thai', 'thiet_bi_nhan_id', 'so_lan_nhan', 'loi')
# Khóa nặng của `ket_qua` danh sách gọn bỏ đi (17/11/2026): việc Đổi tên theo mã GCN trả kế hoạch (mỗi file một dòng), tên trong _trung,
# nhật ký đọc mã, nhật ký đổi tên (tới 500 dòng) và kết quả từng file của lần đổi — thư mục vài trăm file là vài trăm KB mỗi việc, trang
# đọc danh sách 100 việc. Bảng Việc và câu trạng thái chỉ dùng các khóa nhỏ còn lại (giay, may, canh_bao, nhat_ky…).
HEAVY_RESULT_KEYS = ('ke_hoach', 'thu_tu', 'trung_da_co', 'nhat_ky_doc', 'nhat_ky_doi_ten', 'ket_qua')


class ViecVao(BaseModel):
    loai: str = Field(pattern=JOB_KIND_PATTERN)
    tham_so: dict = {}
    phien_ocr_id: int | None = None
    khoa_trung: str | None = Field(default=None, min_length=1, max_length=200)


class Llm9Router(BaseModel):
    ok: bool = False
    ly_do: str = Field(default='', max_length=300)


class MayBao(BaseModel):
    """Máy thợ tự báo khi hỏi việc (18/11/2026): tên máy (hostname, COMPUTERNAME) + 9router của nó trả lời không (llm_ocr.check_connection)."""
    ten_may: str = Field(default='', max_length=100)
    ten_may_nb: str = Field(default='', max_length=100)
    llm: Llm9Router | None = None


class NhanVao(BaseModel):
    loai: list[str] = Field(min_length=1, max_length=20)
    dia_ban_id: int | None = None
    giay_thue: int = LEASE_SECONDS_FIELD
    may: MayBao | None = None


class GiaHanVao(BaseModel):
    lan_nhan: int
    giay_thue: int = LEASE_SECONDS_FIELD
    tien_do: int | None = Field(default=None, ge=0, le=100)
    thong_bao: str | None = Field(default=None, max_length=500)


class XongVao(BaseModel):
    lan_nhan: int
    ket_qua: dict | None = None


class LoiVao(BaseModel):
    lan_nhan: int
    loi: str = Field(min_length=1, max_length=1000)
    thu_lai: bool = False
    ket_qua: dict | None = None


def _require_job(session, id_):
    job = session.get(M.Viec, id_)
    if job is None:
        raise LoiApi(404, KHONG_CO, 'Không có việc này.')
    return job


def ra_viec_gon(v):
    """V.ra_viec bỏ các khóa KHOA_NANG khỏi `ket_qua`; tên khóa đã bỏ ghi ở `ket_qua.rut_gon` (trang biết việc có kế hoạch mà không
    phải kéo nó về)."""
    d = V.ra_viec(v)
    kq = d['ket_qua']
    if isinstance(kq, dict) and (bo := [k for k in HEAVY_RESULT_KEYS if k in kq]):
        d['ket_qua'] = {**{k: x for k, x in kq.items() if k not in HEAVY_RESULT_KEYS}, 'rut_gon': bo}
    return d


def _log_job(session, user, action, job):
    nhat_ky.ghi(session, user, action, 'viec', job.id, sau=nhat_ky.anh(job, LOG_COLUMNS), dia_ban_id=job.dia_ban_id)


# ------------------------------------------------------------------------------------------------------------ người dùng
@router.post('/dia-ban/{id_}/viec')
def tao_viec(id_: int, payload: ViecVao, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    db = session.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, id_, 'sua')
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    if payload.phien_ocr_id is not None:
        po = session.get(M.PhienOcr, payload.phien_ocr_id)
        if po is None or po.dia_ban_id != id_:
            raise LoiApi(422, DU_LIEU_SAI, 'Phiên OCR này không thuộc địa bàn.', truong='phien_ocr_id')
    if payload.loai in V.LOAI_ANH:                  # việc ảnh / đọc phiếu: chỉ máy chủ tự xếp (tham_so.tep cho khóa thợ tải tệp — 02/12/2026)
        raise LoiApi(422, DU_LIEU_SAI, IMAGE_JOB_MESSAGE, truong='loai')
    if payload.loai in RENAME_JOB_KINDS:                # đổi tên: chỉ tuyến riêng doi-ten (kiểm nhắm máy/chủ máy — #1027)
        raise LoiApi(422, DU_LIEU_SAI, RENAME_JOB_MESSAGE, truong='loai')
    tham_so = payload.tham_so
    if payload.loai == 'day_len':                   # đẩy dữ liệu: như tuyến riêng day-len, chỉ quản trị viên; mã địa bàn máy chủ tự suy (#1027)
        MT.kiem_quyen_llm(user, UPLOAD_JOB_MESSAGE)
        tham_so = {**tham_so, 'ma': db.ma}
    if MT.dung_llm(payload.loai, tham_so) or {'may_tho_cua', 'duong_dan'} & set(tham_so):
        MT.kiem_quyen_llm(user)                   # việc gọi 9router / nhắm máy thợ của quản trị viên: chỉ quản trị viên (như tuyến riêng)
    v = V.tao(session, user.nguoi.id, id_, payload.loai, tham_so, payload.phien_ocr_id, payload.khoa_trung)
    _log_job(session, user, 'them', v)
    return dong_bo.tra_loi(session, replay, 201, V.ra_viec(v))


@router.get('/dia-ban/{id_}/viec')
def danh_sach_viec(id_: int, trang_thai: str = '', gioi_han: int = 50, gon: bool = False, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, id_, 'xem')
    cau = select(M.Viec).where(M.Viec.dia_ban_id == id_).order_by(M.Viec.id.desc()).limit(max(1, min(gioi_han, 200)))
    if trang_thai:
        if trang_thai not in M.TRANG_THAI_VIEC:
            raise LoiApi(422, DU_LIEU_SAI, f'Trạng thái phải là một trong {", ".join(M.TRANG_THAI_VIEC)}.', truong='trang_thai')
        cau = cau.where(M.Viec.trang_thai == trang_thai)
    ra = ra_viec_gon if gon else V.ra_viec
    return [ra(v) for v in session.execute(cau).scalars()]


@router.get('/dia-ban/{id_}/viec-ton')
def viec_ton_dia_ban(id_: int, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, id_, 'xem')
    return viec_ton.tinh(session, id_, user.nguoi.id)


@router.post('/viec/nhan')
def nhan_viec(payload: NhanVao, user: NguoiHienTai = ADMIN, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    if payload.may is not None and user.thiet_bi.loai == 'tho':
        MT.luu_trang_thai(session, user, payload.may.model_dump())
    v = V.nhan(session, user.thiet_bi.id, payload.loai, payload.dia_ban_id, payload.giay_thue, nguoi_dung_id=user.nguoi.id)
    if v is not None:
        _log_job(session, user, 'nhan', v)
    return dong_bo.tra_loi(session, replay, 200, {'viec': None if v is None else V.ra_viec(v)})


@router.get('/viec/{id_}')
def xem_viec(id_: int, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    v = _require_job(session, id_)
    kiem_quyen(session, user, v.dia_ban_id, 'xem')
    return V.ra_viec(v)


@router.post('/viec/{id_}/huy')
def huy_viec(id_: int, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    kiem_quyen(session, user, _require_job(session, id_).dia_ban_id, 'sua')
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    v = V.huy(session, id_)
    _log_job(session, user, 'huy', v)
    return dong_bo.tra_loi(session, replay, 200, V.ra_viec(v))


# ------------------------------------------------------------------------------------------------------------ máy làm việc
@router.post('/viec/{id_}/gia-han')
def gia_han_viec(id_: int, payload: GiaHanVao, user: NguoiHienTai = ADMIN, session: Session = PHIEN):
    return V.ra_viec(V.gia_han(session, user.thiet_bi.id, id_, payload.lan_nhan, payload.giay_thue, payload.tien_do, payload.thong_bao))


@router.post('/viec/{id_}/xong')
def xong_viec(id_: int, payload: XongVao, user: NguoiHienTai = ADMIN, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    v = V.xong(session, user.thiet_bi.id, id_, payload.lan_nhan, payload.ket_qua)
    _log_job(session, user, 'xong', v)
    return dong_bo.tra_loi(session, replay, 200, V.ra_viec(v))


@router.post('/viec/{id_}/loi')
def loi_viec(id_: int, payload: LoiVao, user: NguoiHienTai = ADMIN, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    v = V.bao_loi(session, user.thiet_bi.id, id_, payload.lan_nhan, payload.loi, payload.thu_lai, payload.ket_qua)
    _log_job(session, user, 'loi', v)
    return dong_bo.tra_loi(session, replay, 200, V.ra_viec(v))
