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
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
JOB_KIND_PATTERN = r'^[a-z0-9_]{1,40}$'
LEASE_SECONDS_FIELD = Field(default=V.DEFAULT_LEASE_SECONDS, ge=30, le=3600)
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
    job = session.get(M.Job, id_)
    if job is None:
        raise ApiError(404, NOT_FOUND, 'Không có việc này.')
    return job


def ra_viec_gon(v):
    """V.ra_viec bỏ các khóa KHOA_NANG khỏi `ket_qua`; tên khóa đã bỏ ghi ở `ket_qua.rut_gon` (trang biết việc có kế hoạch mà không
    phải kéo nó về)."""
    d = V.job_out(v)
    kq = d['ket_qua']
    if isinstance(kq, dict) and (bo := [k for k in HEAVY_RESULT_KEYS if k in kq]):
        d['ket_qua'] = {**{k: x for k, x in kq.items() if k not in HEAVY_RESULT_KEYS}, 'rut_gon': bo}
    return d


def _log_job(session, user, action, job):
    nhat_ky.write(session, user, action, 'viec', job.id, after=nhat_ky.snapshot(job, LOG_COLUMNS), locality_id=job.dia_ban_id)


# ------------------------------------------------------------------------------------------------------------ người dùng
@router.post('/dia-ban/{id_}/viec')
def tao_viec(id_: int, payload: ViecVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    db = session.get(M.Locality, id_)
    if db is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    if payload.phien_ocr_id is not None:
        po = session.get(M.OcrSession, payload.phien_ocr_id)
        if po is None or po.dia_ban_id != id_:
            raise ApiError(422, INVALID_DATA, 'Phiên OCR này không thuộc địa bàn.', truong='phien_ocr_id')
    if payload.loai in V.IMAGE_KIND:                  # việc ảnh / đọc phiếu: chỉ máy chủ tự xếp (tham_so.tep cho khóa thợ tải tệp — 02/12/2026)
        raise ApiError(422, INVALID_DATA, IMAGE_JOB_MESSAGE, truong='loai')
    if payload.loai in RENAME_JOB_KINDS:                # đổi tên: chỉ tuyến riêng doi-ten (kiểm nhắm máy/chủ máy — #1027)
        raise ApiError(422, INVALID_DATA, RENAME_JOB_MESSAGE, truong='loai')
    tham_so = payload.tham_so
    if payload.loai == 'day_len':                   # đẩy dữ liệu: như tuyến riêng day-len, chỉ quản trị viên; mã địa bàn máy chủ tự suy (#1027)
        MT.check_llm_permission(user, UPLOAD_JOB_MESSAGE)
        tham_so = {**tham_so, 'ma': db.ma}
    if MT.build_llm(payload.loai, tham_so) or {'may_tho_cua', 'duong_dan'} & set(tham_so):
        MT.check_llm_permission(user)                   # việc gọi 9router / nhắm máy thợ của quản trị viên: chỉ quản trị viên (như tuyến riêng)
    v = V.create(session, user.user.id, id_, payload.loai, tham_so, payload.phien_ocr_id, payload.khoa_trung)
    _log_job(session, user, 'them', v)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


@router.get('/dia-ban/{id_}/viec')
def danh_sach_viec(id_: int, trang_thai: str = '', gioi_han: int = 50, gon: bool = False, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    cau = select(M.Job).where(M.Job.dia_ban_id == id_).order_by(M.Job.id.desc()).limit(max(1, min(gioi_han, 200)))
    if trang_thai:
        if trang_thai not in M.JOB_STATUS:
            raise ApiError(422, INVALID_DATA, f'Trạng thái phải là một trong {", ".join(M.JOB_STATUS)}.', truong='trang_thai')
        cau = cau.where(M.Job.trang_thai == trang_thai)
    ra = ra_viec_gon if gon else V.job_out
    return [ra(v) for v in session.execute(cau).scalars()]


@router.get('/dia-ban/{id_}/viec-ton')
def viec_ton_dia_ban(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    return viec_ton.compute(session, id_, user.user.id)


@router.post('/viec/nhan')
def nhan_viec(payload: NhanVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    if payload.may is not None and user.device.loai == 'tho':
        MT.save_status(session, user, payload.may.model_dump())
    v = V.receive(session, user.device.id, payload.loai, payload.dia_ban_id, payload.giay_thue, user_id=user.user.id)
    if v is not None:
        _log_job(session, user, 'nhan', v)
    return dong_bo.reply(session, replay, 200, {'viec': None if v is None else V.job_out(v)})


@router.get('/viec/{id_}')
def xem_viec(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    v = _require_job(session, id_)
    check_permission(session, user, v.dia_ban_id, 'xem')
    return V.job_out(v)


@router.post('/viec/{id_}/huy')
def huy_viec(id_: int, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    check_permission(session, user, _require_job(session, id_).dia_ban_id, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = V.cancel(session, id_)
    _log_job(session, user, 'huy', v)
    return dong_bo.reply(session, replay, 200, V.job_out(v))


# ------------------------------------------------------------------------------------------------------------ máy làm việc
@router.post('/viec/{id_}/gia-han')
def gia_han_viec(id_: int, payload: GiaHanVao, user: CurrentUser = ADMIN, session: Session = SESSION):
    return V.job_out(V.extend_lease(session, user.device.id, id_, payload.lan_nhan, payload.giay_thue, payload.tien_do, payload.thong_bao))


@router.post('/viec/{id_}/xong')
def xong_viec(id_: int, payload: XongVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = V.done(session, user.device.id, id_, payload.lan_nhan, payload.ket_qua)
    _log_job(session, user, 'xong', v)
    return dong_bo.reply(session, replay, 200, V.job_out(v))


@router.post('/viec/{id_}/loi')
def loi_viec(id_: int, payload: LoiVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = V.report_error(session, user.device.id, id_, payload.lan_nhan, payload.loi, payload.thu_lai, payload.ket_qua)
    _log_job(session, user, 'loi', v)
    return dong_bo.reply(session, replay, 200, V.job_out(v))
