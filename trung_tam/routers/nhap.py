"""Nhận dữ liệu máy quản trị ĐẨY LÊN qua mạng (lệnh `python -m trung_tam.day_len` — trung_tam/day_len.py): cùng việc với các lệnh
`trung_tam.quan_tri nhap-…`, nhưng file nằm ở máy quản trị chứ không ở máy chủ. Máy quản trị đọc file bằng mã dùng chung, gửi nội dung đã
đọc; máy chủ ghi CSDL bằng đúng các hàm mà lệnh nhap-… dùng. Chỉ quản trị viên.

PUT  /api/v1/nhap/dia-ban                          {ma, ten_tinh, ten_xa, ma_xa?, cau_hinh, thon: [...], ghi_de_khai_bao?} → địa bàn + thôn (như
                                                   nhap-dia-ban); khai báo vừa được sửa trên máy chủ và khác bản gửi lên → không ghi,
                                                   trả 'giu_may_chu' (trừ khi ghi_de_khai_bao)
GET  /api/v1/nhap/dia-ban?ma=<tỉnh/xã>             → khai báo đang có trên máy chủ (cùng dạng) để day_len --keo-khai-bao ghi về máy quản trị
PUT  /api/v1/nhap/dia-ban/{id}/da-lam              {ten, sheet, dong: [...], ghi_de?} → thay danh sách đã làm; danh sách vừa được lưu trên máy
                                                   chủ (ô Tổng hợp thửa đã xử lý của bản web) và khác bản gửi lên → không ghi, trả
                                                   'giu_may_chu' (trừ khi ghi_de)
PUT  /api/v1/nhap/dia-ban/{id}/ban-giao            {dong: [...], ghi_de?} → sổ bàn giao
PUT  /api/v1/nhap/dia-ban/{id}/so-theo-doi         {theo_tab: {tab: [...]}, ghi_de?} → sổ theo dõi
PUT  /api/v1/nhap/dia-ban/{id}/phien-ocr/{mã}      {manifest?, tong_ket?} → phiên OCR (tạo nếu chưa có) → {id}
PUT  /api/v1/nhap/phien-ocr/{id}/bang/{tên bảng}   {dong: [...], ghi_de?} → bảng rà soát của phiên
GET  /api/v1/nhap/phien-ocr/{id}/bang/{tên bảng}   → {so_dong, dong: [...]}: bảng đang có trên máy chủ (sửa ở bản web) để day_len
                                                   --keo-ra-soat ghi về máy quản trị (chỉ đọc); bảng không có dòng → 404
PUT  /api/v1/nhap/dia-ban/{id}/bao-cao             {bao_cao: [{phien ('' = báo cáo gom cả xã), ten, sha256, luc, kiem, cac_phien}]} → báo
                                                   cáo Bước 5 ĐÃ XUẤT ở máy quản trị vào bảng bao_cao (trang Tiến độ, hộp Báo cáo Bước 5);
                                                   chạy lại không tạo trùng (theo đường dẫn), báo cáo máy chủ tự xuất trùng tên thì giữ
                                                   ('giu_may_chu'); tệp chưa có trong kho → 409 thieu_tep; phiên chưa có → 422
PUT  /api/v1/nhap/dia-ban/{id}/tien-do-moc         {moc: {ngày: nội dung moc_<ngày>.json}} → mốc chụp hàng ngày của trang Tiến độ; chỉ THÊM
                                                   ngày máy chủ chưa có mốc → {them, giu}
POST /api/v1/nhap/tep/thieu                        {sha256: [...]} → {thieu: [...]}: tệp nào kho tệp chưa có (chỉ tải lên những tệp đó)
PUT  /api/v1/nhap/tep/{sha256}                     thân = nội dung tệp → vào kho tệp (máy chủ băm lại, lệch thì 422)
PUT  /api/v1/nhap/phien-ocr/{id}/ho-so             {ho_so: [{ma, ket_qua, tep: [{ten, sha256, so_trang}]}]} (tối đa 200 hồ sơ mỗi lần);
                                                   tệp chưa có trong kho → 409 thieu_tep, không ghi gì
PUT  /api/v1/nhap/dia-ban/{id}/tep                 {tep: [{duong, sha256}], ghi_de_bao_cao_ngay?} → cây tệp của địa bàn (trung_tam/
                                                   tep_dia_ban.py: đầu vào các bước chạy ở máy thợ, vd dau_vao/excel/<file TDP>.xlsx); tệp chưa
                                                   có trong kho → 409 thieu_tep; file bao_cao_ngay/ vừa được sửa ở tab Báo cáo ngày của bản
                                                   web và khác bản gửi lên → không ghi các file đó, trả 'giu_may_chu' (trừ khi
                                                   ghi_de_bao_cao_ngay)
PUT  /api/v1/nhap/dia-ban/{id}/ho-so-quet          {loai, don_vi, tep: [{duong, sha256}], bo_khac?} → hồ sơ quét chờ OCR của một đơn vị
                                                   (trung_tam/ho_so_quet.py); tệp chưa có trong kho → 409 thieu_tep
PUT  /api/v1/nhap/dia-ban/{id}/don                 {don: [{id, rev, ngay_luu, tao_luc, ma, thon, ho_ten, mau, so_thua, trang_thai, form,
                                                   ky_bu_luc, phien, tep{don, cccd, chu_ky, truoc, sau}}] (tối đa 200), ghi_de?} → sổ đơn
                                                   của trang Nhập đơn trên máy vào don_dkdd (cột Theo ngày của bản web, 18/11/2026): giữ
                                                   ngày lưu; đơn vừa sửa ở cả hai phía → giữ bản máy chủ ('giu_may_chu', trừ khi ghi_de);
                                                   mã trùng đơn khác trên máy chủ → 'trung_ma', không gộp; tệp chưa có → 409 thieu_tep
PUT  /api/v1/nhap/dia-ban/{id}/ban-do/bo          {chinh, bo: [{ma, ten, mau, xa_cu?, to: [...]}], ghi_de?} → thay danh sách bộ (bộ / tờ không
                                                   còn bị xóa); bộ thêm / sửa / bỏ / đặt chính trên bản web giữ bản máy chủ ('giu_may_chu'),
                                                   trừ khi ghi_de (ban_do.ap_bo)
POST /api/v1/nhap/dia-ban/{id}/ban-do/to-khac      {theo_bo: {mã bộ: {tờ: sha256}}} → {khac: {mã bộ: [tờ]}}: tờ nào máy chủ chưa có / khác
PUT  /api/v1/nhap/dia-ban/{id}/ban-do/to           {to: [{bo, so_to, sha256, noi_dung (base64 của JSON gọn nén gzip)}]} (tối đa 40 tờ)
                                                   → {them, sua, khong_doi, canh_bao_nham_so_thua} (hậu kiểm #1115 trên tờ vừa đẩy)
PUT  /api/v1/nhap/dia-ban/{id}/ban-do/phan-loai    {tdp: [{tdp, phien, luc?, dong: {mã: dòng}}], quy_chu: {mã: giá trị}} → thay Bước 1 + quy chủ;
                                                   TDP mà Bước 1 chạy ở máy thợ mới hơn bản gửi lên thì giữ bản máy chủ ('giu_may_chu');
                                                   `luc` của các phiên đã ghi vào dòng nhật ký — cột Xong lúc của trang Tiến độ;
                                                   kèm canh_bao_nham_so_thua (hậu kiểm #1115 toàn bộ tờ lớp chính)
GET  /api/v1/nhap/dia-ban/{id}/ban-do/quy-chu-sua  → [{ma, gia_tri, nguoi}]: quy chủ sửa trên máy chủ (bảng quy_chu_sua) để day_len kéo
                                                   về nhật ký + file phân loại của máy quản trị (chỉ đọc)

"Không nhập đè" (sổ / bảng đã có dòng trên máy chủ mà không gửi ghi_de) và dữ liệu sai → 422 `khong_nhap_duoc` kèm câu của hàm nhập.
Mỗi lần gọi có thêm một dòng nhật ký ghi người + thiết bị đã đẩy."""

import base64
import binascii
import re
from datetime import date, datetime

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from trung_tam import bao_mat, bo_chay, cap_dia_ban, dong_bo
from trung_tam import ban_do as BDT
from trung_tam import ho_so as HS
from trung_tam import mo_hinh as M
from trung_tam import lich_su, nhat_ky, quan_tri
from trung_tam import tai_len as TL
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import SESSION, release
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1/nhap')
IMPORT_FAILED_CODE = 'khong_nhap_duoc'
DAILY_REPORT_DIR = 'bao_cao_ngay'       # = routers/tien_do_bao_cao_ngay.REPORT_DIR (file BÁO CÁO CÔNG VIỆC của địa bàn trong cây tệp)
REVIEW_TABLE_RE = r'^ra_soat[\w.\-]*\.xlsx$'
MAX_FILE_BYTES = 300 * 1024 * 1024
ADMIN_MACHINE_SOURCE = 'may_quan_tri'                  # bao_cao.tham_so['nguon'] của báo cáo máy quản trị đẩy lên (máy chủ tự xuất: tham số của việc)


class ThonVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    thu_tu: int = 0
    to_ban_do: list[str] = []
    thon_cu: dict[str, list[str]] = {}


class DiaBanVao(BaseModel):
    ma: str = Field(pattern=r'^[a-z0-9_]+/[a-z0-9_]+$', max_length=120)
    ten_tinh: str = Field(min_length=1, max_length=200)
    ten_xa: str = Field(min_length=1, max_length=200)
    ma_xa: str | None = Field(default=None, pattern=r'^\d{5}$')
    cau_hinh: dict = {}
    thon: list[ThonVao] = []
    ghi_de_khai_bao: bool = False


class DaLamVao(BaseModel):
    ten: str = Field(min_length=1, max_length=300)
    sheet: str = Field(min_length=1, max_length=100)
    dong: list[dict]
    ghi_de: bool = False


class DongVao(BaseModel):
    dong: list[dict]
    ghi_de: bool = False


class SoVao(BaseModel):
    theo_tab: dict[str, list[dict]]
    ghi_de: bool = False


class PhienVao(BaseModel):
    manifest: dict | None = None
    tong_ket: dict | None = None


class BaoCaoMay(BaseModel):
    phien: str = Field(default='', max_length=120)                 # '' = báo cáo gom cả xã (bao_cao_ocr/ trên máy)
    ten: str = Field(min_length=1, max_length=300, pattern=r'^[^/\\]+\.xlsx$')
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    luc: str = Field(min_length=1, max_length=40)                  # giờ xuất trên máy quản trị 'YYYY-MM-DDTHH:MM:SS' (giờ Việt Nam)
    kiem: dict = {}
    cac_phien: list[str] = Field(default=[], max_length=500)


class CacBaoCaoVao(BaseModel):
    bao_cao: list[BaoCaoMay] = Field(max_length=2000)


class MocVao(BaseModel):
    moc: dict[str, dict] = Field(max_length=5000)


class TepHoSo(BaseModel):
    ten: str = Field(min_length=1, max_length=300)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    so_trang: int = Field(default=0, ge=0)


class HoSoVao(BaseModel):
    ma: str = Field(min_length=1, max_length=250)
    ket_qua: dict
    tep: list[TepHoSo] = []


class LoHoSo(BaseModel):
    ho_so: list[HoSoVao] = Field(min_length=1, max_length=200)


class TepQuet(BaseModel):
    duong: str = Field(min_length=1, max_length=600)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class HoSoQuetVao(BaseModel):
    loai: str = Field(default='gcn', pattern='^(gcn|ddk)$')
    don_vi: str = Field(min_length=1, max_length=200)
    tep: list[TepQuet] = Field(max_length=20000)
    bo_khac: bool = False


class DanhSachBam(BaseModel):
    sha256: list[str] = Field(max_length=2000)


class BoVao(BaseModel):
    ma: str = Field(pattern=r'^[a-z0-9_]+$', max_length=60)
    ten: str = Field(min_length=1, max_length=200)
    mau: str = Field(min_length=1, max_length=20)
    xa_cu: str | None = Field(default=None, max_length=200)
    to: list[str] = Field(default=[], max_length=5000)


class CacBoVao(BaseModel):
    chinh: str | None = None
    bo: list[BoVao] = Field(max_length=100)
    ghi_de: bool = False                    # day_len --ghi-de-bo-ban-do: bộ làm trên bản web cũng thay bằng bản của máy quản trị


class ToKhacVao(BaseModel):
    theo_bo: dict[str, dict[str, str]]


class ToVao(BaseModel):
    bo: str = Field(min_length=1, max_length=60)
    so_to: str = Field(min_length=1, max_length=30)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    noi_dung: str
    goc: dict[str, str] | None = None                  # ban_do.goc_to của JSON đủ (.dgn nguồn, lúc đọc, sha256 .dgn) — day_len từ 18/11/2026


class LoToVao(BaseModel):
    to: list[ToVao] = Field(min_length=1, max_length=BDT.MAX_MANY_SHEETS)


class TdpVao(BaseModel):
    tdp: str = Field(default='', max_length=200)
    phien: str = Field(default='', max_length=120)
    luc: str = Field(default='', max_length=40)        # lúc Bước 1 của phiên chạy trên máy quản trị (phan_loai.json 'thoi_gian')
    dong: dict[str, dict]


class PhanLoaiVao(BaseModel):
    tdp: list[TdpVao] = Field(max_length=500)
    quy_chu: dict[str, dict] = {}


def _run_import(func, *args, **kwargs):
    """Gọi một hàm nhập; câu dừng của nó (SystemExit) thành 422 cho máy quản trị hiện."""
    try:
        return func(*args, **kwargs)
    except SystemExit as e:
        raise ApiError(422, IMPORT_FAILED_CODE, str(e)) from None


def _require_locality(session, id_):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    return locality


def _require_ocr_session(session, id_):
    ocr_session = session.get(M.OcrSession, id_)
    if ocr_session is None:
        raise ApiError(404, NOT_FOUND, 'Không có phiên OCR này.')
    return ocr_session


def _file_store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — đặt TRUNG_TAM_KHO_TEP.')
    return store


def _log_upload(session, user, object_type, locality_id, summary):
    nhat_ky.write(session, user, 'day_len', object_type, locality_id, after=summary, locality_id=locality_id)


def _upload_user(user: CurrentUser = ADMIN, session: Session = SESSION):
    """Quản trị viên của tuyến ghi; lịch sử từng ô mang nguồn 'day_len' (máy thợ gọi cùng tuyến thì giữ 'ocr')."""
    if user.device.loai != 'tho':
        lich_su.set(session, source='day_len')
    return user


UPLOAD_USER = Depends(_upload_user)


# ------------------------------------------------------------------------------------------------------------ địa bàn + các sổ
@router.get('/dia-ban')
def khai_bao(ma: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    """Khai báo đang có của địa bàn `ma` — cùng dạng thân PUT /dia-ban nhận, để day_len --keo-khai-bao ghi về file của máy quản trị."""
    locality = session.execute(select(M.Locality).where(M.Locality.ma == ma.strip())).scalar()
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    thon = session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == locality.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()
    return {'id': locality.id, 'ma': locality.ma, 'ten_tinh': locality.ten_tinh, 'ten_xa': locality.ten_xa, 'ma_xa': locality.ma_xa, 'cau_hinh': locality.cau_hinh or {},
            'thon': [{'ten': t.ten, 'thu_tu': t.thu_tu, 'to_ban_do': list(t.to_ban_do or []), 'thon_cu': dict(t.thon_cu or {})} for t in thon]}


@router.put('/dia-ban')
def dia_ban(payload: DiaBanVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_dia_ban.rs (đổi ở đây thì đổi ở đó). Địa bàn + thôn theo file của máy quản trị. Khai báo vừa được MỘT NGƯỜI sửa trên máy chủ (trang Quản trị của bản web, app) mà bản
    gửi lên khác chỗ đó → KHÔNG ghi gì, trả thêm 'giu_may_chu' {khac, nguoi, luc} (vẫn có 'id' để lượt đẩy làm tiếp các mục khác) — trừ khi
    gửi ghi_de_khai_bao (thay bằng bản của máy quản trị, thôn chỉ có trên máy chủ bị xóa). 17/11/2026."""
    gia_tri = payload.model_dump(exclude={'thon', 'ghi_de_khai_bao'})
    ds_thon = [t.model_dump() for t in payload.thon]
    cu = session.execute(select(M.Locality).where(M.Locality.ma == payload.ma).with_for_update()).scalar()
    nguoi = quan_tri.declaration_editor(session, cu.id) if cu is not None and not payload.ghi_de_khai_bao else None
    khac = quan_tri.declaration_differs(session, cu, gia_tri, ds_thon) if nguoi else []
    if khac:
        return {'id': cu.id, 'dia_ban': None, 'them': [], 'sua': [], 'chi_trong_csdl': [],
                'giu_may_chu': {'khac': khac, 'nguoi': nguoi[0], 'luc': nguoi[1].isoformat()}}
    kq = quan_tri.apply_locality(session, gia_tri, ds_thon, delete_parcel=payload.ghi_de_khai_bao)
    _log_upload(session, user, 'dia_ban', kq['id'], {k: kq[k] for k in ('dia_ban', 'them', 'sua', 'xoa') if k in kq})
    return kq


@router.put('/dia-ban/{id_}/da-lam')
def da_lam(id_: int, payload: DaLamVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_da_lam.rs (đổi ở đây thì đổi ở đó). Danh sách đã làm theo file của máy quản trị. Danh sách đang có là bản MỘT NGƯỜI vừa lưu trên máy chủ (ô Tổng hợp thửa đã xử lý của
    bản web) mà bản gửi lên khác → KHÔNG ghi, trả 'giu_may_chu' {ten, nguoi, luc} — trừ khi gửi ghi_de. 17/11/2026."""
    locality = _require_locality(session, id_)
    try:
        dl = SS.done_from_json(payload.ten, payload.sheet, payload.dong)
    except (KeyError, TypeError, ValueError):
        raise ApiError(422, INVALID_DATA, 'Danh sách đã làm gửi lên sai dạng (mỗi dòng cần số dòng, mã hoặc tờ_thửa).', truong='dong') from None
    nguoi = None if payload.ghi_de else SS.done_saver(session, id_)
    if nguoi and not SS.done_same(session, id_, dl):
        ng = SS.read_done(session, id_)[1]
        return {'so_dong': ng.so_dong, 'giu_may_chu': {'ten': ng.ten, 'nguoi': nguoi[0], 'luc': nguoi[1].isoformat()}}
    n = _run_import(SS.import_done, session, locality, dl)
    _log_upload(session, user, 'da_lam', id_, {'ten': payload.ten, 'so_dong': n})
    return {'so_dong': n}


@router.put('/dia-ban/{id_}/ban-giao')
def ban_giao(id_: int, payload: DongVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_ban_giao.rs (đổi ở đây thì đổi ở đó)."""
    n = _run_import(SS.import_ledger, session, _require_locality(session, id_), payload.dong, overwrite=payload.ghi_de)
    _log_upload(session, user, 'ban_giao', id_, {'so_dong': n, 'ghi_de': payload.ghi_de})
    return {'so_dong': n}


@router.put('/dia-ban/{id_}/so-theo-doi')
def so_theo_doi(id_: int, payload: SoVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_so_theo_doi.rs (đổi ở đây thì đổi ở đó)."""
    _, T = TD.error()
    la = [t for t in payload.theo_tab if t not in T.SHEETS_PARCEL]
    if la or not payload.theo_tab:
        raise ApiError(422, INVALID_DATA, f'Sổ theo dõi chỉ có các sheet {", ".join(T.SHEETS_PARCEL)}.', truong='theo_tab')
    kq = _run_import(TD.import_ledger, session, _require_locality(session, id_), payload.theo_tab, overwrite=payload.ghi_de)
    _log_upload(session, user, 'theo_doi', id_, {'so_dong': kq, 'ghi_de': payload.ghi_de})
    return {'so_dong': kq}


# ------------------------------------------------------------------------------------------------------------ phiên, bảng rà soát
@router.put('/dia-ban/{id_}/phien-ocr/{ma_phien}')
def phien_ocr(id_: int, ma_phien: str, payload: PhienVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    locality = _require_locality(session, id_)
    cfg, _, _ = SS.error()
    if cfg.session_code_error(ma_phien) or len(ma_phien) > 120:
        raise ApiError(422, INVALID_DATA, cfg.session_code_error(ma_phien) or 'Mã phiên dài quá 120 ký tự.', truong='ma_phien')
    ma_phien = cfg.nfc(ma_phien)
    moi = session.execute(select(M.OcrSession.id).where(M.OcrSession.dia_ban_id == locality.id, M.OcrSession.ma == ma_phien)).scalar() is None
    ocr_session = HS.get_ocr_session(session, locality.id, ma_phien, payload.manifest, payload.tong_ket)
    if moi or session.is_modified(ocr_session):
        _log_upload(session, user, 'phien_ocr', locality.id, {'phien': ocr_session.ma, 'moi': moi})
    session.flush()
    return {'id': ocr_session.id, 'ma': ocr_session.ma}


@router.put('/phien-ocr/{id_}/bang/{ten}')
def bang_ra_soat(id_: int, ten: str, payload: DongVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_bang_ra_soat.rs (đổi ở đây thì đổi ở đó)."""
    ocr_session = _require_ocr_session(session, id_)
    if not re.fullmatch(REVIEW_TABLE_RE, ten) or len(ten) > 200:
        raise ApiError(422, INVALID_DATA, 'Tên bảng rà soát phải dạng ra_soat….xlsx.', truong='ten')
    try:
        dong = [RS.row_from_json(d) for d in payload.dong]
        for d in dong:
            d['_id'], d['_ma_ho_so'] = str(d.get('_id') or ''), str(d.get('_ma_ho_so') or '')
            d.setdefault('_trang_thai', '')
    except (KeyError, TypeError, ValueError):
        raise ApiError(422, INVALID_DATA, 'Dòng bảng rà soát gửi lên sai dạng.', truong='dong') from None
    n = _run_import(RS.import_table, session, _require_locality(session, ocr_session.dia_ban_id), ocr_session.ma, ten, dong, overwrite=payload.ghi_de)
    _log_upload(session, user, 'ra_soat_bang', ocr_session.dia_ban_id, {'phien': ocr_session.ma, 'bang': ten, 'so_dong': n, 'ghi_de': payload.ghi_de})
    return {'so_dong': n}


@router.get('/phien-ocr/{id_}/bang/{ten}')
def keo_bang_ra_soat(id_: int, ten: str, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_keo_bang.rs (đổi ở đây thì đổi ở đó).

    Bảng rà soát đang có trên máy chủ (người kiểm sửa ở bản web) để day_len --keo-ra-soat ghi về máy quản trị: dòng đủ cột như file
    Bước 5 đọc (bo_chay.dong_de_keo), dạng RS.dong_ra_json (18/11/2026)."""
    ocr_session = _require_ocr_session(session, id_)
    dong = bo_chay.row_to_pull(session, ocr_session, ten)
    if not dong:
        raise ApiError(404, NOT_FOUND, f'Phiên {ocr_session.ma} chưa có bảng rà soát {ten} trên máy chủ.')
    nhat_ky.write(session, user, 'tai_ve', 'ra_soat_bang', ocr_session.id, after={'phien': ocr_session.ma, 'bang': ten, 'so_dong': len(dong)}, locality_id=ocr_session.dia_ban_id)
    return {'so_dong': len(dong), 'dong': [RS.row_to_json(d) for d in dong]}


# ------------------------------------------------------------------------------------------------------------ trang Tiến độ: báo cáo, mốc
@router.put('/dia-ban/{id_}/bao-cao')
def bao_cao(id_: int, payload: CacBaoCaoVao, request: Request, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_bao_cao.rs (đổi ở đây thì đổi ở đó).

    Báo cáo Bước 5 ĐÃ XUẤT ở máy quản trị (dot/<phiên>/bao_cao/*.xlsx, báo cáo gom bao_cao_ocr/*.xlsx — day_len.bao_cao_may) → bảng
    bao_cao, để trang Tiến độ của bản web đếm như bản trên máy và hộp Báo cáo Bước 5 liệt kê / tải được (17/11/2026). `duong_dan` như tên
    báo cáo trong sổ bàn giao của máy; `tao_luc` = giờ xuất trên máy (giờ Việt Nam); `kiem` = file kiểm của máy, bỏ `tep_id` của Thông báo
    / hồ sơ xuất kèm (file đó không đẩy lên — không có nút tải); `tham_so.nguon` đánh dấu báo cáo đẩy lên. Cùng đường dẫn: đã là báo
    cáo đẩy lên → cập nhật khi khác (máy xuất lại trong cùng phút đè file), giống thì thôi; là báo cáo MÁY CHỦ TỰ XUẤT → không đụng, trả
    tên trong 'giu_may_chu'. Không xóa gì. → {'them', 'sua', 'khong_doi', 'giu_may_chu': [đường dẫn]}."""
    from trung_tam import tep_dia_ban as TDB
    store = _file_store(request)
    _require_locality(session, id_)
    cfg, _, _ = SS.error()
    thieu = sorted({b.sha256 for b in payload.bao_cao if not store.has_file(b.sha256)})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp báo cáo chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    cua_phien = dict(session.execute(select(M.OcrSession.ma, M.OcrSession.id).where(M.OcrSession.dia_ban_id == id_)).all())
    la = sorted({b.phien for b in payload.bao_cao if b.phien and cfg.nfc(b.phien) not in cua_phien})
    if la:
        raise ApiError(422, INVALID_DATA, f'Chưa có phiên {", ".join(la)} trên máy chủ — đẩy phiên trước rồi mới đẩy báo cáo của nó.', truong='bao_cao')
    kq = {'them': 0, 'sua': 0, 'khong_doi': 0, 'giu_may_chu': []}
    for b in payload.bao_cao:
        try:
            luc = datetime.fromisoformat(b.luc)
        except ValueError:
            raise ApiError(422, INVALID_DATA, f'Giờ xuất của báo cáo {b.ten} sai dạng.', truong='bao_cao') from None
        ma_phien = cfg.nfc(b.phien)
        gia_tri = {'phien_ocr_id': cua_phien[ma_phien] if ma_phien else None, 'cac_phien': [] if ma_phien else b.cac_phien,
                   'tep_id': TDB.file_id(session, b.sha256, store.open_file(b.sha256).stat().st_size),
                   'kiem': {k: {a: x for a, x in v.items() if a != 'tep_id'} if k in ('thong_bao', 'xuat_ho_so') and isinstance(v, dict) else v
                            for k, v in b.kiem.items()},
                   'tao_luc': luc.replace(tzinfo=SS.VN_TIME) if luc.tzinfo is None else luc}
        duong = f'dot/{ma_phien}/bao_cao/{b.ten}' if ma_phien else f'bao_cao_ocr/{b.ten}'
        report = session.execute(select(M.Report).where(M.Report.dia_ban_id == id_, M.Report.duong_dan == duong).with_for_update()).scalar()
        if report is None:
            session.add(M.Report(dia_ban_id=id_, ten=b.ten, duong_dan=duong, tham_so={'nguon': ADMIN_MACHINE_SOURCE}, **gia_tri))
            kq['them'] += 1
        elif (report.tham_so or {}).get('nguon') != ADMIN_MACHINE_SOURCE:
            kq['giu_may_chu'].append(duong)
        elif any(getattr(report, k) != v for k, v in gia_tri.items()):
            for k, v in gia_tri.items():
                setattr(report, k, v)
            kq['sua'] += 1
        else:
            kq['khong_doi'] += 1
        session.flush()
    if kq['them'] or kq['sua']:
        _log_upload(session, user, 'bao_cao', id_, {**kq, 'bao_cao': [b.ten for b in payload.bao_cao][:50]})
        dong_bo.emit(session, 'sua', 'bao_cao', id_, id_, {'them': kq['them'], 'sua': kq['sua']})
    return kq


@router.put('/dia-ban/{id_}/tien-do-moc')
def tien_do_moc(id_: int, payload: MocVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Mốc chụp hàng ngày của trang Tiến độ đã chụp ở máy quản trị (file tien_do/moc_<ngày>.json — cùng nội dung core/tien_do.snapshot_content
    mà máy chủ tự chụp) → bảng tien_do_moc, để đường theo ngày của tab Theo thời gian có cả những ngày trước khi máy chủ bắt đầu chụp
    (17/11/2026). Chỉ THÊM ngày máy chủ chưa có: ngày đã có mốc trên máy chủ giữ bản máy chủ. → {'them', 'giu'}."""
    _require_locality(session, id_)
    dong = []
    for ngay, d in payload.moc.items():
        try:
            ngay = date.fromisoformat(ngay)
        except ValueError:
            raise ApiError(422, INVALID_DATA, f'Ngày của mốc "{ngay}" sai dạng (yyyy-mm-dd).', truong='moc') from None
        if not isinstance(d.get('tong'), dict):
            raise ApiError(422, INVALID_DATA, f'Mốc ngày {ngay} thiếu phần "tong".', truong='moc')
        dong.append({'dia_ban_id': id_, 'ngay': ngay, 'du_lieu': d})
    them = len(session.execute(pg_insert(M.ProgressMilestone).values(dong).on_conflict_do_nothing(index_elements=['dia_ban_id', 'ngay'])
                             .returning(M.ProgressMilestone.ngay)).all()) if dong else 0
    if them:
        _log_upload(session, user, 'tien_do_moc', id_, {'them': them, 'giu': len(dong) - them})
    return {'them': them, 'giu': len(dong) - them}


# ------------------------------------------------------------------------------------------------------------ tệp + hồ sơ
@router.post('/tep/thieu')
def tep_thieu(payload: DanhSachBam, request: Request, user: CurrentUser = ADMIN):
    store = _file_store(request)
    try:
        return {'thieu': [s for s in dict.fromkeys(payload.sha256) if not store.has_file(s)]}
    except ValueError:
        raise ApiError(422, INVALID_DATA, 'Có sha256 sai dạng trong danh sách.', truong='sha256') from None


@router.put('/tep/{sha256}')
async def tai_tep(sha256: str, request: Request, user: CurrentUser = ADMIN, session: Session = SESSION):
    store = _file_store(request)
    if not re.fullmatch(r'[0-9a-f]{64}', sha256):
        raise ApiError(422, INVALID_DATA, 'sha256 sai dạng.', truong='sha256')
    qua_lon = ApiError(413, 'tep_qua_lon', f'Tệp lớn hơn {MAX_FILE_BYTES // (1024 * 1024)} MB.')
    if (bao_mat.declared_length(request.headers) or 0) > MAX_FILE_BYTES:  # Content-Length dạng lạ → đếm byte thực ở than_tam (#1029)
        raise qua_lon
    await run_in_threadpool(release, session)                     # tệp tới 300 MB: không giữ kết nối CSDL trong lúc nhận
    async with TL.temp_body(request, MAX_FILE_BYTES, qua_lon) as (tam, _co, _sha):   # #1029: ghi theo khúc ra tệp tạm, không gom 300 MB vào RAM
        try:
            co, moi = await run_in_threadpool(lambda: store.receive_file(sha256, TL.chunks(tam)))
        except ValueError:
            raise ApiError(422, 'sai_sha256', 'Nội dung tệp không khớp sha256 — tải lại tệp này.') from None
    return {'sha256': sha256, 'co': co, 'moi': moi}


@router.put('/phien-ocr/{id_}/ho-so')
def ho_so(id_: int, payload: LoHoSo, request: Request, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    store = _file_store(request)
    ocr_session = _require_ocr_session(session, id_)
    thieu = sorted({t.sha256 for h in payload.ho_so for t in h.tep if not store.has_file(t.sha256)})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp của lô hồ sơ này chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    co_san = {h.ma: h for h in session.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == ocr_session.id,
                                                                 M.Dossier.ma.in_([h.ma for h in payload.ho_so]))).scalars()}
    kq = {'them': 0, 'sua': 0, 'khong_doi': 0}
    da_gap = set()
    for h in payload.ho_so:
        if h.ma in da_gap:
            raise ApiError(422, INVALID_DATA, f'Mã hồ sơ {h.ma} có hai lần trong một lô.', truong='ho_so')
        da_gap.add(h.ma)
        cac_tep = [(t.ten, t.sha256, store.open_file(t.sha256).stat().st_size, t.so_trang) for t in h.tep]
        kq[HS.apply_dossier(session, ocr_session, co_san.get(h.ma), h.ma, h.ket_qua, cac_tep)] += 1
    session.flush()
    HS.write_summary(session, ocr_session, kq)
    if kq['them'] or kq['sua']:
        _log_upload(session, user, 'ho_so_phien', ocr_session.dia_ban_id, {'phien': ocr_session.ma, **kq})
    return kq


@router.put('/dia-ban/{id_}/ho-so-quet')
def ho_so_quet(id_: int, payload: HoSoQuetVao, request: Request, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    from trung_tam import ho_so_quet as HQ
    store = _file_store(request)
    _require_locality(session, id_)
    cfg, _, _ = SS.error()
    if cfg.unit_error(payload.don_vi):
        raise ApiError(422, INVALID_DATA, cfg.unit_error(payload.don_vi), truong='don_vi')
    thieu = sorted({t.sha256 for t in payload.tep if not store.has_file(t.sha256)})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    try:
        kq = HQ.write(session, id_, payload.loai, cfg.unit_name(payload.don_vi), [(t.duong, t.sha256, store.open_file(t.sha256).stat().st_size) for t in payload.tep],
                    user.user.id, remove_others=payload.bo_khac)
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, str(e), truong='tep') from None
    if kq['them'] or kq['thay'] or kq['bo']:
        _log_upload(session, user, 'ho_so_quet', id_, {'loai': payload.loai, 'don_vi': payload.don_vi, **kq})
        dong_bo.emit(session, 'sua', 'ho_so_quet', id_, id_, {'loai': payload.loai, 'don_vi': payload.don_vi, **kq})
    return kq


class TepDonMay(BaseModel):
    don: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    cccd: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    chu_ky: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    truoc: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    sau: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')


class DonMay(BaseModel):
    id: str = Field(pattern=r'^\d{8}_\d{6}_[0-9a-f]{4}$')        # id đơn trong sổ đơn của máy (core/so_don)
    rev: int = Field(ge=0)
    ngay_luu: date
    tao_luc: datetime                                              # giờ lưu lần đầu trên máy (giờ Việt Nam, không múi giờ)
    gio_ro: bool = True                                            # False: đơn nhập từ máy khác, tao_luc chỉ là giờ đặt sẵn (12:00…)
    ma: str = Field(min_length=1, max_length=60)
    thon: str = Field(min_length=1, max_length=200)
    ho_ten: str = Field(default='', max_length=200)
    mau: str = Field(default='', max_length=10)
    so_thua: int = Field(default=0, ge=0, le=1000)
    trang_thai: str = Field(pattern='^(da_luu|da_chuyen|huy)$')
    form: dict = {}
    ky_bu_luc: datetime | None = None
    phien: str = Field(default='', max_length=120)                 # phiên ddk_<thôn> trên máy đã có kết quả của đơn (da_chuyen)
    tep: TepDonMay = TepDonMay()


class LoDonMay(BaseModel):
    don: list[DonMay] = Field(min_length=1, max_length=200)
    ghi_de: bool = False


def _as_vietnam_time(moment):
    return moment.replace(tzinfo=SS.VN_TIME) if moment is not None and moment.tzinfo is None else moment


def _last_form_editor(session, form):
    """(Gmail, lúc) của lần đổi đơn `d` gần nhất ngay trên máy chủ (không phải một lượt đẩy, lượt tải Word hay lượt xem tệp — BM-7) —
    câu báo giữ bản máy chủ."""
    nk = session.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'don_dkdd', M.AuditLog.doi_tuong_id == str(form.id),
                                              M.AuditLog.hanh_dong.notin_(('day_len', 'tai_ve', 'xem_giay_to')))
                       .order_by(M.AuditLog.id.desc()).limit(1)).scalar()
    nd = session.get(M.User, nk.nguoi_dung_id) if nk is not None and nk.nguoi_dung_id else None
    return (nd.email if nd else ''), (nk.luc if nk is not None else form.sua_luc)


@router.put('/dia-ban/{id_}/don')
def so_don(id_: int, payload: LoDonMay, request: Request, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_don_may.rs (đổi ở đây thì đổi ở đó). Sổ đơn của trang Nhập đơn trên máy quản trị (data/<địa bàn>/nhap_don/ — core/so_don; day_len.day_so_don) → bảng don_dkdd, để
    cột Theo ngày của bản web có đủ các ngày như trên máy (18/11/2026). Mỗi đơn trên máy một đơn: ma_khach = 'may_quan_tri:<id trên máy>'
    (đẩy lại không tạo trùng), GIỮ ngày lưu, giờ lưu, thôn, mã, form ({than, o_nhap, ngay_don} như bản web lưu), ký bù, tệp (PDF đơn +
    CCCD, ảnh chữ ký / hai mặt thẻ — đã tải vào kho trước, thiếu → 409 thieu_tep), trạng thái: đơn đã ghi vào phiên ddk_<thôn> trên máy
    → da_chuyen (không chuyển OCR lần nữa trên web), đơn đã xóa trên máy → huy (chưa có trên máy chủ thì bỏ qua). Không người lưu
    (nguoi_dung_id NULL — sổ trên máy không ghi Gmail): quản trị viên thấy người làm "Máy quản trị". Không tự điền Thông tin chủ (máy
    quản trị đã điền vào file phân loại của nó, lượt đẩy bản đồ mang lên).

    form['may_quan_tri'] = {id, rev (bản trên máy), phien_ban (bản trên máy chủ lúc đẩy), gio_ro (False: đơn nhập từ máy khác, giờ lưu
    là giờ đặt sẵn — cột Theo ngày không ghi giờ; đổi riêng nhãn này không tính là đổi đơn)} — so ba phía khi đẩy lại:
    - máy không đổi (rev như lần đẩy trước) → không đụng, kể cả khi đơn đã đổi trên máy chủ (ký bù, sửa, hủy, chuyển ở bản web — bản máy
      chủ thắng, không báo);
    - máy đã đổi, máy chủ không đổi từ lần đẩy → cập nhật;
    - cả hai cùng đổi → KHÔNG đè, trả trong 'giu_may_chu' (trừ khi ghi_de); đơn đã chuyển vào OCR TRÊN BẢN WEB (đã có việc OCR) thì không
      đè cả khi ghi_de.
    Mã trùng một đơn khác chưa hủy trên máy chủ (làm trên bản web / điện thoại gửi) → không ghi, không gộp, trả trong 'trung_ma'; mã / thôn
    sai → 'loi'. → {'them', 'sua', 'huy', 'khong_doi', 'bo_qua', 'giu_may_chu': [{ma, nguoi, luc, ly_do}], 'trung_ma': [{ma, ngay, nguon}],
    'loi': [{ma, cau}]}."""
    from trung_tam.routers import don_dkdd as DK
    store = _file_store(request)
    _require_locality(session, id_)
    tep_gui = {s for v in payload.don for s in v.tep.model_dump().values() if s}
    thieu = sorted(s for s in tep_gui if not store.has_file(s))
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp của đơn chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    config, ingest, _, KT, _ = TN.error()
    thon_co = set(session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == id_)).scalars())
    session.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': DK.FORM_LOCK_KEY, 'b': id_ % 2_000_000_000})   # như POST /don: so trùng mã đúng
    kq = {'them': 0, 'sua': 0, 'huy': 0, 'khong_doi': 0, 'bo_qua': 0, 'giu_may_chu': [], 'trung_ma': [], 'loi': []}
    tep_id = {}
    for v in sorted(payload.don, key=lambda x: x.trang_thai != 'huy'):    # đơn đã xóa trước: mã của nó nhả ra cho đơn lưu lại cùng mã
        ma = ingest.code_from_folder(v.ma)
        thon = ' '.join(v.thon.split())
        if not ma:
            kq['loi'].append({'ma': v.ma, 'cau': KT.ERROR_CODE})
            continue
        if thon not in thon_co:
            kq['loi'].append({'ma': ma, 'cau': f'{cap_dia_ban.hamlet(session.get(M.Locality, id_))} "{thon}" không có trong danh sách {cap_dia_ban.hamlet(session.get(M.Locality, id_))} của địa bàn trên máy chủ'})
            continue
        ma_khach = DK.ADMIN_MACHINE_CLIENT_PREFIX + v.id
        d = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ma_khach == ma_khach).with_for_update()).scalar()
        may = dict((d.form or {}).get('may_quan_tri') or {}) if d is not None else {}
        if d is None and v.trang_thai == 'huy':
            kq['bo_qua'] += 1
            continue
        if d is not None and may.get('rev') == v.rev:
            kq['khong_doi'] += 1                                   # máy không đổi từ lần đẩy trước: bản máy chủ (dù đã sửa ở đó) giữ nguyên
            if may.get('gio_ro', True) != v.gio_ro:                # chỉ nhãn giờ (18/11/2026) — không đổi nội dung, không tăng phien_ban
                d.form = {**(d.form or {}), 'may_quan_tri': {**may, 'gio_ro': v.gio_ro}}
            continue
        if d is not None and d.phien_ban != may.get('phien_ban'):  # máy đã đổi, máy chủ cũng đã đổi từ lần đẩy trước
            nguoi, luc = _last_form_editor(session, d)
            web_chuyen = d.trang_thai == 'da_chuyen' and bool((d.chuyen or {}).get('viec_id'))
            if web_chuyen or not payload.ghi_de:
                kq['giu_may_chu'].append({'ma': d.ma, 'nguoi': nguoi, 'luc': luc.isoformat() if luc else '',
                                          'ly_do': 'da_chuyen_web' if web_chuyen else 'sua_tren_may_chu'})
                continue
        if v.trang_thai != 'huy':
            trung = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.khoa_ma == config.dossier_code_key(ma),
                                                          M.RegistrationForm.trang_thai != 'huy', M.RegistrationForm.ma_khach != ma_khach).limit(1)).scalar()
            if trung is not None:
                kq['trung_ma'].append({'ma': ma, 'ngay': trung.ngay_luu.isoformat(), 'nguon': trung.nguon, 'tu_may': DK.la_don_may(trung)})
                continue
        tep = {}
        for loai, sha in v.tep.model_dump().items():
            if sha:
                if sha not in tep_id:
                    co = store.open_file(sha).stat().st_size
                    DK._record_upload(session, user, id_, sha, co)
                    tep_id[sha] = TN.file_id(session, sha, co)
                tep[DK.FILE_KINDS[loai][0]] = tep_id[sha]
        chuyen = None
        if v.trang_thai == 'da_chuyen':
            chuyen = {'luc': _as_vietnam_time(v.tao_luc).isoformat(timespec='seconds'), 'nguon': ADMIN_MACHINE_SOURCE, 'phien': v.phien,
                      'tep': [{'ten': f'{ma} - {"GCN" if loai == "don" else "GT"}.pdf', 'sha256': v.tep.model_dump()[loai]}
                              for loai in ('don', 'cccd') if v.tep.model_dump()[loai]]}
        phien_ban = (d.phien_ban + 1) if d is not None else 1
        dau = {'may_quan_tri': {'id': v.id, 'rev': v.rev, 'phien_ban': phien_ban, 'gio_ro': v.gio_ro}}
        if v.trang_thai == 'huy':                                  # xóa trên máy: chỉ hủy, giữ nội dung + tệp của đơn trên máy chủ
            gia_tri = {'trang_thai': 'huy', 'form': {**(d.form or {}), **dau}}
        else:
            gia_tri = {'ma': ma, 'khoa_ma': config.dossier_code_key(ma), 'thon': thon, 'ho_ten': ' '.join(v.ho_ten.split()), 'mau': v.mau,
                       'so_thua': v.so_thua, 'ngay_luu': v.ngay_luu, 'ky_bu_luc': _as_vietnam_time(v.ky_bu_luc), 'trang_thai': v.trang_thai,
                       'chuyen': chuyen, 'form': {**v.form, **dau}, **{c: tep.get(c) for c, _, _ in DK.FILE_KINDS.values()}}
        if d is None:
            d = M.RegistrationForm(dia_ban_id=id_, ma_khach=ma_khach, nguon='may_tinh', nguoi_dung_id=None, thiet_bi_id=user.device.id,
                          tao_luc=_as_vietnam_time(v.tao_luc), **gia_tri)
            session.add(d)
            session.flush()
            kq['them'] += 1
            loai_su_kien = 'them'
        else:
            kq['huy' if v.trang_thai == 'huy' and d.trang_thai != 'huy' else 'sua'] += 1
            for k, x in gia_tri.items():
                setattr(d, k, x)
            d.phien_ban, d.sua_luc = phien_ban, func.now()
            session.flush()
            loai_su_kien = 'sua'
        nhat_ky.write(session, user, 'day_len', DK.EVENT_OBJECT, d.id, after={'ma': ma, 'thon': thon, 'trang_thai': v.trang_thai, 'may': v.id},
                    locality_id=id_)
        DK._publish_form_event(session, loai_su_kien, d)
    return kq


class TepDiaBanVao(BaseModel):
    tep: list[TepQuet] = Field(min_length=1, max_length=5000)
    ghi_de_bao_cao_ngay: bool = False


def _daily_report_conflict(session, id_, files):
    """File bao_cao_ngay/ gửi lên (cac_tep [(đường dẫn, sha256)]) có đè bản NGƯỜI TA VỪA SỬA ở tab Báo cáo ngày của bản web không
    (17/11/2026): lần ghi gần nhất vào Báo cáo ngày của địa bàn (nhật ký 'bao_cao_ngay') là do trang web (them / sua), không phải một
    lượt đẩy ('day_len'), và file đang có khác file gửi lên → {'tep': [đường dẫn], 'nguoi', 'luc'}; không thì None."""
    from trung_tam import tep_dia_ban as TDB
    nk = session.execute(select(M.AuditLog).where(M.AuditLog.dia_ban_id == id_, M.AuditLog.doi_tuong == 'bao_cao_ngay', M.AuditLog.hanh_dong != 'tai_ve')
                       .order_by(M.AuditLog.id.desc()).limit(1)).scalar()
    if nk is None or nk.hanh_dong == 'day_len':
        return None
    khac = [d for d, sha in files if (hien := TDB.one_file(session, id_, d)) is not None and hien[1] != sha]
    if not khac:
        return None
    nd = session.get(M.User, nk.nguoi_dung_id) if nk.nguoi_dung_id else None
    return {'tep': khac, 'nguoi': nd.email if nd else '', 'luc': nk.luc.isoformat()}


@router.put('/dia-ban/{id_}/tep')
def tep_dia_ban(id_: int, payload: TepDiaBanVao, request: Request, nen: BackgroundTasks, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    from trung_tam import tep_dia_ban as TDB
    store = _file_store(request)
    _require_locality(session, id_)
    thieu = sorted({t.sha256 for t in payload.tep if not store.has_file(t.sha256)})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    try:
        tep = [(TDB.normalize_path(t.duong), t.sha256) for t in payload.tep]
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, str(e), truong='tep') from None
    bcn = [(d, s) for d, s in tep if d.startswith(DAILY_REPORT_DIR + '/')]
    giu = None if payload.ghi_de_bao_cao_ngay else _daily_report_conflict(session, id_, bcn)
    if giu:
        tep = [x for x in tep if x not in bcn]         # giữ cả bộ file báo cáo của máy chủ (file chính + tóm tắt đi với nhau)
    kq = TDB.write(session, id_, [(d, s, store.open_file(s).stat().st_size) for d, s in tep], user.user.id)
    if kq['them'] or kq['thay']:
        _log_upload(session, user, 'tep_dia_ban', id_, {**kq, 'tep': [d for d, _ in tep][:50]})
        dong_bo.emit(session, 'sua', 'tep_dia_ban', id_, id_, kq)
    if bcn and not giu:
        _log_upload(session, user, 'bao_cao_ngay', id_, {'tep': [d for d, _ in bcn]})    # mốc: bản đang có là bản máy quản trị đẩy lên
        from trung_tam.routers import tien_do_bao_cao_ngay as BCN_R
        BCN_R._schedule_sheet_sync(nen, request, id_, session)                   # bản Google Sheet cố định theo file vừa đẩy
    return {**kq, **({'giu_may_chu': giu} if giu else {})}


# ------------------------------------------------------------------------------------------------------------ bản đồ (GĐ4)
@router.put('/dia-ban/{id_}/ban-do/bo')
def ban_do_bo(id_: int, payload: CacBoVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    locality = _require_locality(session, id_)
    ma = [b.ma for b in payload.bo]
    if len(set(ma)) != len(ma):
        raise ApiError(422, INVALID_DATA, 'Danh sách bộ có mã trùng.', truong='bo')
    if payload.chinh is not None and payload.chinh not in ma:
        raise ApiError(422, INVALID_DATA, 'Bộ chính không có trong danh sách bộ.', truong='chinh')
    kq = BDT.apply_set(session, locality, payload.chinh, [b.model_dump() for b in payload.bo], overwrite=payload.ghi_de)
    if kq['them'] or kq['sua'] or kq['xoa'] or kq['xoa_to']:
        BDT.notify_change(session, user, locality, 'day_len', {'bo': kq})
    return kq


@router.post('/dia-ban/{id_}/ban-do/to-khac')
def ban_do_to_khac(id_: int, payload: ToKhacVao, user: CurrentUser = ADMIN, session: Session = SESSION):
    return {'khac': BDT.other_sheet(session, _require_locality(session, id_), payload.theo_bo)}


@router.put('/dia-ban/{id_}/ban-do/to')
def ban_do_to(id_: int, payload: LoToVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    locality = _require_locality(session, id_)
    kq = {'them': 0, 'sua': 0, 'khong_doi': 0}
    for t in payload.to:
        try:
            noi_dung = base64.b64decode(t.noi_dung, validate=True)
        except (binascii.Error, ValueError):
            raise ApiError(422, INVALID_DATA, f'Tờ {t.so_to}: nội dung không phải base64.', truong='to') from None
        goc = {k: str((t.goc or {}).get(k) or '')[:300] for k in ('nguon', 'xuat_luc', 'sha_nguon', 'loi')} if t.goc is not None else None
        kq[BDT.apply_sheet(session, locality, t.bo, t.so_to, t.sha256, noi_dung, goc)] += 1
    session.flush()
    # hậu kiểm nhầm số thửa (#1115) trên các tờ vừa đẩy, đối chiếu phân loại đang có — chỉ cảnh báo, không chặn import
    canh_bao = BDT.mismatch_warning_parcel_number(session, locality, [(t.bo, t.so_to) for t in payload.to])
    if kq['them'] or kq['sua']:
        BDT.notify_change(session, user, locality, 'day_len', {'to': kq, **({'canh_bao_nham_so_thua': canh_bao} if canh_bao['so'] else {})})
    return {**kq, 'canh_bao_nham_so_thua': canh_bao}


@router.put('/dia-ban/{id_}/ban-do/phan-loai')
def ban_do_phan_loai(id_: int, payload: PhanLoaiVao, user: CurrentUser = UPLOAD_USER, session: Session = SESSION):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_phan_loai.rs (đổi ở đây thì đổi ở đó)."""
    locality = _require_locality(session, id_)
    tdp = [t.tdp for t in payload.tdp]
    if len(set(tdp)) != len(tdp):
        raise ApiError(422, INVALID_DATA, 'Một TDP có hai lần trong danh sách.', truong='tdp')
    cac_tdp, giu = BDT.keep_step1_worker(session, locality, [t.model_dump() for t in payload.tdp])
    kq = BDT.apply_classification(session, locality, cac_tdp, payload.quy_chu)
    # hậu kiểm nhầm số thửa (#1115) toàn bộ tờ lớp chính với phân loại vừa thay — lượt cuối của day_len, trạng thái chốt để báo
    canh_bao = BDT.mismatch_warning_parcel_number(session, locality)
    # 'luc' {phiên: lúc Bước 1 chạy trên máy quản trị} của các phiên vừa ghi (TDP giữ bản máy thợ không có khóa 'luc'): bảng không có
    # cột giờ — cột Xong lúc của trang Tiến độ đọc ở dòng nhật ký này (routers/tien_do._step1_times)
    BDT.notify_change(session, user, locality, 'day_len', {'phan_loai': kq, 'luc': {d['phien']: d['luc'] for d in cac_tdp if d.get('luc')},
                                           **({'giu_may_chu': giu} if giu else {}),
                                           **({'canh_bao_nham_so_thua': canh_bao} if canh_bao['so'] else {})})
    return {**kq, 'giu_may_chu': giu, 'canh_bao_nham_so_thua': canh_bao}


@router.get('/dia-ban/{id_}/ban-do/quy-chu-sua')
def ban_do_quy_chu_sua(id_: int, user: CurrentUser = ADMIN, session: Session = SESSION):
    return BDT.owner_assignment_edit_list(session, _require_locality(session, id_))
