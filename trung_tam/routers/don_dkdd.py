"""Đơn đăng ký đất đai đã ký trên máy chủ trung tâm (GĐ7) — thay sổ đơn (ui/core/so_don.py) + dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ của
trang Nhập đơn. App dựng PDF (giao diện trên máy bằng Edge, điện thoại từ mẫu Word) rồi tải tệp lên kho theo sha256 trước, sau đó gửi
bản ghi đơn trỏ tới các tệp đó — máy chủ không dựng lại đơn.

POST   /api/v1/dia-ban/{id}/tep/thieu          quyền sửa — {sha256: [...]} → {thieu: [...]}: tệp CHƯA tải lên ở địa bàn này (chỉ tải
                                               những tệp đó) — kho đã có tệp từ địa bàn khác vẫn báo thiếu, không lộ kho có gì
PUT    /api/v1/dia-ban/{id}/tep/{sha256}       quyền sửa — thân = nội dung tệp (≤ 60 MB; máy chủ băm lại, lệch → 422); ghi tệp đã tải
                                               lên ở địa bàn này (bảng tep_tai_len)
POST   /api/v1/dia-ban/{id}/don                quyền sửa — lưu đơn {ma_khach, ma, thon, ho_ten, mau, form, so_thua, nguon, tep{…}} → 201
                                               (ma_khach đã có → cập nhật đơn đó, giữ ngày lưu); mã trùng đơn khác → 409 trung_ma;
                                               kèm phien_ban (bản đã đọc — sửa đơn đã lưu trên bản web) mà đơn đã đổi → 409 du_lieu_doi.
                                               don_id (bản web: đơn đang mở): giữ kết quả đọc thẻ của nó kèm đơn (form.cccd)
                                               Mã đã OCR ở một phiên của địa bàn (bảng ho_so) → 409 trung_ma "đã OCR ở phiên …" (đơn mới
                                               hoặc đổi mã). Sửa đơn máy tính đổi mẫu → 422. Đơn đã chuyển vào OCR mà đổi mã / thôn / file
                                               đơn / CCCD → gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi về da_luu, trả go_ocr
                                               Đơn điện thoại đã sửa trên máy tính (form có o_nhap; bản ghi app giữ ở form.dien_thoai):
                                               điện thoại gửi lại đúng bản cũ → 200 không ghi gì, bản đã đổi → 409 da_sua_tren_may_tinh
                                               Lưu xong tự điền ô Thông tin chủ còn trống của thửa cần quy chủ (chu_don.dien_chu):
                                               trả thêm dien_chu (số thửa vừa điền), lech_chu (số thửa khác tên — bảng Đối chiếu chủ)
GET    /api/v1/dia-ban/{id}/don?ngay=&nguoi=  quyền xem — cột Theo ngày: các ngày + số đơn, đơn của ngày (mới trước), tổng;
                                               xem_tat_ca (luôn true) + nguoi_lam [{id, ten, so}] (id 0 = "Máy quản trị": đơn sổ
                                               đơn trên máy quản trị đẩy lên bằng day_len — PUT /api/v1/nhap/dia-ban/{id}/don).
                                               Chỉ đơn làm ở trang Nhập đơn — hồ sơ phiên OCR đơn ddk_<thôn> chỉ hiện ở Rà soát OCR
GET    /api/v1/dia-ban/{id}/don/tim?tu=&nguoi=  quyền xem — tìm theo mã / họ tên trên mọi ngày
GET    /api/v1/dia-ban/{id}/don/in?ngay=&nguoi=  quyền xem — In cả ngày: một PDF in hai mặt (đơn rồi CCCD từng đơn)
POST   /api/v1/dia-ban/{id}/don/chuyen         quyền sửa — {ngay?, ids?, nguoi?} → đơn đã lưu vào OCR đơn ĐKĐĐ (việc OCR mỗi thôn cho máy thợ)
GET    /api/v1/don/{id}                        quyền xem — một đơn kèm form
GET    /api/v1/don/{id}/tep/{loai}             quyền xem — don | cccd (PDF), chu_ky (PNG), truoc | sau (JPEG); lượt xem vào nhật ký
                                               `xem_giay_to` (gộp theo người + đơn + loại + giờ — nhat_ky.ghi_xem)
POST   /api/v1/don/{id}/ky-bu                  quyền sửa — {phien_ban, chu_ky, don}: chữ ký + đơn dựng lại, giữ ngày lưu (xóa chữ ký chờ);
                                               đơn đã chuyển: GCN.pdf mới thay ở việc OCR / hồ sơ quét / phiên, dòng rà soát giữ nguyên
POST   /api/v1/don/{id}/bo-sung-cccd           quyền sửa — {phien_ban, cccd, truoc?, sau?}: thêm "<Mã> - GT.pdf" + ảnh thẻ vào đơn đã lưu
                                               THIẾU CCCD (đơn, ngày lưu giữ nguyên); đã có CCCD 409 da_co_gt; đã chuyển → bổ sung rồi gỡ
                                               phần ở OCR, về da_luu (Chuyển vào OCR lại)
GET    /api/v1/dia-ban/{id}/don/chua-ky        quyền xem — Ký bù trên điện thoại: đơn làm trên máy tính chưa ký, chưa có chữ ký chờ
                                               (khuôn GET /api/ky-bu của 8510: {ds: [{id, ho_ten, ma, thon, so_thua, ngay}]})
POST   /api/v1/don/{id}/chu-ky-cho             quyền sửa — multipart anh (PNG / JPEG chữ ký): điện thoại ký bù → chữ ký chờ app máy tính
                                               dựng lại đơn (nút Ghép chữ ký ở trang Nhập đơn) rồi gọi /ky-bu; đơn đã ký 409 da_ky
DELETE /api/v1/don/{id}?phien_ban=             quyền sửa + người lưu / quản trị viên — hủy đơn (đơn đã chuyển: gỡ phần của đơn ở OCR trước — go_ocr); ô Thông tin chủ
                                               đơn đã tự điền trả về giá trị trước (tra_chu = số thửa). Máy thợ đang OCR thôn → 409 dang_ocr
GET    /api/v1/dia-ban/{id}/cau-hinh-app       quyền xem — cấu hình địa bàn cho app điện thoại làm đơn (tỉnh, xã, mã xã, xã cũ, thôn,
                                               thôn cũ, tờ bản đồ), đúng khuôn GET /api/dia-ban của máy chủ 8510 (config.app_config)

Cùng địa bàn xem và sửa đơn của nhau (24/11/2026, người dùng: "Cùng địa bàn xem và sửa hồ sơ của nhau ở tiếp nhận và nhập đơn, không
xoá" — trước đó, từ 17/11/2026, đơn của ai người đó thấy): ai có quyền ở địa bàn thấy / mở / in / sửa / ký bù / bổ sung CCCD / chuyển
mọi đơn của địa bàn, kể cả đơn sổ đơn máy quản trị đẩy lên (day_len, 18/11/2026 — không có người lưu, người làm "Máy quản trị"); mỗi đơn
kèm `nguoi_dung_id` + `nguoi_lam`, danh sách trả `nguoi_lam` (những người có đơn + số đơn của ngày) và các tuyến danh sách / tìm / in /
chuyển nhận `nguoi=<id>` để lọc một người (`nguoi=0`: Máy quản trị). Sửa đơn người khác: người lưu giữ nguyên, nhật ký ghi người sửa,
phien_ban lệch → 409 du_lieu_doi. Hủy đơn chỉ người lưu + quản trị viên (xoa_duoc — đơn người khác → 403 khong_du_quyen; đơn Máy quản
trị chỉ quản trị viên); Lưu thay đổi / Bổ sung CCCD đơn đã chuyển mà phải gỡ kết quả OCR (_ve_da_luu — như Thu hồi ở Tiếp nhận) cũng
vậy. Người khác địa bàn: 403 / 404 như cũ.

Tuyến JSON ghi nhận Idempotency-Key; mọi thay đổi có nhật ký + sự kiện `don_dkdd`."""

import hashlib
import json
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from trung_tam import bao_mat, cap_dia_ban, chu_don, dong_bo, nhat_ky
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam import ra_soat as RS
from trung_tam import tai_len as TL
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import SESSION, release, escape_like
from trung_tam.dau_tep import file_name_prefix
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.kho_tep import NoFile
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
MAX_FILE_BYTES = 60 * 1024 * 1024
MAX_IMAGE_BYTES = 25 * 1024 * 1024
SHA = r'^[0-9a-f]{64}$'
EVENT_OBJECT = 'don_dkdd'
FORM_LOCK_KEY = 731_420_003                  # khóa tư vấn (kèm id địa bàn) khi lưu đơn
FILE_KINDS = {'don': ('tep_don_id', 'application/pdf', 'GCN.pdf'), 'cccd': ('tep_cccd_id', 'application/pdf', 'GT.pdf'),
            'chu_ky': ('tep_chu_ky_id', 'image/png', 'chu_ky.png'), 'truoc': ('tep_truoc_id', 'image/jpeg', 'cccd_truoc.jpg'),
            'sau': ('tep_sau_id', 'image/jpeg', 'cccd_sau.jpg')}
# loại giấy trong nhật ký lượt xem tệp của đơn (nhat_ky.ghi_xem)
FILE_LABELS = {'don': 'PDF đơn', 'cccd': 'PDF CCCD', 'chu_ky': 'Chữ ký', 'truoc': 'Mặt trước CCCD', 'sau': 'Mặt sau CCCD',
            'chu_ky_cho': 'Chữ ký chờ ghép'}
# Đơn của sổ đơn trên máy quản trị đẩy lên bằng day_len (PUT /api/v1/nhap/dia-ban/{id}/don, 18/11/2026): ma_khach = tiền tố + id đơn
# trên máy, không có người lưu (nguoi_dung_id NULL — sổ trên máy không ghi Gmail). Quản trị viên thấy người làm là "Máy quản trị" và lọc
# được bằng nguoi=0; từ 24/11/2026 mọi người cùng địa bàn thấy (như đơn của người khác).
ADMIN_MACHINE_CLIENT_PREFIX = 'may_quan_tri:'
ADMIN_MACHINE_NAME = 'Máy quản trị'
ID_CARD_FIELDS = ('so', 'ho_ten', 'ngay_sinh', 'gioi_tinh', 'dia_chi', 'nguon')      # kết quả đọc thẻ CCCD giữ kèm đơn: form.cccd (như sổ đơn trên máy)
ADMIN_MACHINE_ID = 0


class DanhSachBam(BaseModel):
    sha256: list[str] = Field(max_length=500)


class TepDon(BaseModel):
    don: str | None = Field(default=None, pattern=SHA)
    cccd: str | None = Field(default=None, pattern=SHA)
    chu_ky: str | None = Field(default=None, pattern=SHA)
    truoc: str | None = Field(default=None, pattern=SHA)
    sau: str | None = Field(default=None, pattern=SHA)


class DonVao(BaseModel):
    ma_khach: str = Field(min_length=4, max_length=80)
    ma: str = Field(min_length=1, max_length=60)
    thon: str = Field(min_length=1, max_length=200)
    ho_ten: str = Field(default='', max_length=200)
    mau: str = Field(default='', max_length=10)
    form: dict = {}
    so_thua: int = Field(default=0, ge=0, le=1000)
    nguon: Literal['may_tinh', 'dien_thoai'] = 'may_tinh'
    tep: TepDon = TepDon()
    phien_ban: int | None = None            # sửa đơn đã lưu (bản web): bản đã đọc — đơn đã đổi từ đó → 409 du_lieu_doi, không đè
    don_id: str = Field(default='', max_length=40)      # đơn đang mở (bản web): giữ kết quả đọc thẻ của nó kèm đơn (form.cccd)


class KyBuVao(BaseModel):
    phien_ban: int
    chu_ky: str = Field(pattern=SHA)
    don: str = Field(pattern=SHA)


class BoSungCccdVao(BaseModel):
    phien_ban: int
    cccd: str = Field(pattern=SHA)                  # "<Mã> - GT.pdf": trang CCCD dựng từ ảnh thẻ
    truoc: str | None = Field(default=None, pattern=SHA)
    sau: str | None = Field(default=None, pattern=SHA)


class ChuyenVao(BaseModel):
    ngay: date | None = None
    ids: list[int] | None = Field(default=None, max_length=2000)
    nguoi: int | None = None                # quản trị viên: chỉ đơn của người này


def _file_store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — báo quản trị viên.')
    return store


def _require_locality(session, user, id_, permission):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, permission)


def xoa_duoc(user, d):
    """Hủy đơn `d` được không: chỉ người lưu và quản trị viên (24/11/2026 — người cùng địa bàn sửa được đơn của nhau nhưng không xóa).
    Thấy / sửa thì mọi người có quyền ở địa bàn (kiem_quyen)."""
    return user.is_admin or d.nguoi_dung_id == user.user.id


def loc_nguoi(cau, user, nguoi=None):
    """Lọc câu truy vấn đơn theo người làm: mọi đơn của địa bàn (24/11/2026 — cùng địa bàn xem đơn của nhau), hoặc đơn của người
    `nguoi` (id) khi lọc; nguoi = ID_MAY_QUAN_TRI (0) → đơn sổ đơn trên máy quản trị đẩy lên. `ai` giữ trong chữ ký cho các nơi gọi."""
    if nguoi == ADMIN_MACHINE_ID:
        return cau.where(M.RegistrationForm.nguoi_dung_id.is_(None), M.RegistrationForm.ma_khach.startswith(ADMIN_MACHINE_CLIENT_PREFIX, autoescape=True))
    return cau.where(M.RegistrationForm.nguoi_dung_id == nguoi) if nguoi is not None else cau


def la_don_may(d):
    """Đơn này là đơn sổ đơn trên máy quản trị đẩy lên (day_len) và chưa có người lưu trên máy chủ."""
    return d.nguoi_dung_id is None and d.ma_khach.startswith(ADMIN_MACHINE_CLIENT_PREFIX)


def _require_form(session, user, id_, permission, lock=False):
    query = select(M.RegistrationForm).where(M.RegistrationForm.id == id_)
    form = session.execute(query.with_for_update() if lock else query).scalar()
    if form is None:
        raise ApiError(404, NOT_FOUND, 'Không có đơn này (có thể đã bị xóa).')
    check_permission(session, user, form.dia_ban_id, permission)
    return form


def ten_nguoi(nd):
    """Tên hiện của người làm đơn: họ tên, chưa khai thì phần trước @ của Gmail."""
    return nd.ho_ten.strip() or nd.email.split('@')[0]


def _form_authors(session, forms):
    """{id người: tên hiện} của những người đã lưu các đơn này — cột Theo ngày ghi người làm từng đơn."""
    ids = {d.nguoi_dung_id for d in forms} - {None}
    return {nd.id: ten_nguoi(nd) for nd in session.execute(select(M.User).where(M.User.id.in_(ids))).scalars()} if ids else {}


def co_gt(d):
    """Đơn đã có CCCD chưa ("<Mã> - GT.pdf" hoặc ảnh mặt trước) — nhãn *thiếu CCCD* của cột Theo ngày, điều kiện Bổ sung CCCD."""
    return d.tep_cccd_id is not None or d.tep_truoc_id is not None


def gio_ro(d):
    """Giờ lưu của đơn là giờ thật: đơn sổ đơn trên máy quản trị NHẬP TỪ MÁY KHÁC (12/11/2026 — ngày xếp tay, giờ đặt sẵn 12:00…) thì
    không (day_len gửi gio_ro = False, giữ ở form.may_quan_tri) — cột Theo ngày không ghi giờ."""
    return ((d.form or {}).get('may_quan_tri') or {}).get('gio_ro', True) is not False


def ra_don(d, sha=None, form=False, nguoi=None, user=None):
    """sha: {tep_id: sha256} để app biết tệp nào đã có (khỏi tải lại). nguoi: {id người: tên} (_nguoi_lam) — danh sách / tìm: mỗi đơn
    kèm `nguoi_lam` (đơn máy quản trị đẩy lên: "Máy quản trị"; đơn không còn người lưu: ''), có `ai` thì thêm `xoa_duoc` (mục Hủy đơn
    của cột Theo ngày)."""
    sha = sha or {}
    kq = {'id': d.id, 'dia_ban_id': d.dia_ban_id, 'ma_khach': d.ma_khach, 'ma': d.ma, 'thon': d.thon, 'ho_ten': d.ho_ten, 'mau': d.mau,
          'so_thua': d.so_thua, 'ngay_luu': d.ngay_luu.isoformat(), 'ky_bu_luc': d.ky_bu_luc.isoformat() if d.ky_bu_luc else None,
          'trang_thai': d.trang_thai, 'nguon': d.nguon, 'phien_ban': d.phien_ban, 'gio': TN._hour(d.tao_luc) if gio_ro(d) else '',
          'tao_luc': d.tao_luc.isoformat() if d.tao_luc else None, 'chuyen': d.chuyen,
          'co_chu_ky': d.tep_chu_ky_id is not None, 'co_gt': co_gt(d),
          'tep': {k: sha.get(getattr(d, c)) if getattr(d, c) else None for k, (c, _, _) in FILE_KINDS.items()},
          'chu_ky_cho': d.chu_ky_cho_tep_id is not None, 'chu_ky_cho_boi': d.chu_ky_cho_boi,
          'chu_ky_cho_luc': d.chu_ky_cho_luc.isoformat() if d.chu_ky_cho_luc else None}
    if form:
        kq['form'] = d.form
    if nguoi is not None:
        kq['nguoi_dung_id'] = d.nguoi_dung_id
        kq['nguoi_lam'] = ADMIN_MACHINE_NAME if la_don_may(d) else nguoi.get(d.nguoi_dung_id, '')
        if user is not None:
            kq['xoa_duoc'] = xoa_duoc(user, d)
    return kq


def _file_hashes(session, forms):
    ids = {getattr(d, c) for d in forms for c, _, _ in FILE_KINDS.values()} - {None}
    return dict(session.execute(select(M.FileRecord.id, M.FileRecord.sha256).where(M.FileRecord.id.in_(ids))).all()) if ids else {}


def _publish_form_event(session, kind, form):
    dong_bo.emit(session, kind, EVENT_OBJECT, form.id, form.dia_ban_id, {'ngay_luu': form.ngay_luu.isoformat(), 'trang_thai': form.trang_thai,
                                                               'phien_ban': form.phien_ban})


def _uploaded_file_ids(session, store, locality_id, hashes):
    """{sha256: tep_id} của các tệp đã tải lên ở địa bàn này (và còn trong kho)."""
    if not hashes:
        return {}
    sizes = dict(session.execute(select(M.FileRecord.sha256, M.FileRecord.id).join(M.UploadedFile, M.UploadedFile.tep_id == M.FileRecord.id)
                            .where(M.UploadedFile.dia_ban_id == locality_id, M.FileRecord.sha256.in_(list(hashes)))).all())
    return {s: i for s, i in sizes.items() if store.has_file(s)}


def _attached_file_ids(session, store, locality_id, files):
    """{cột: tep_id} của các tệp gửi kèm. Chỉ nhận tệp đã tải lên ở ĐÚNG địa bàn này — sha256 của tệp địa bàn khác (dù kho có) coi như
    chưa có → 409 thieu_tep (app tải nội dung lên rồi gửi lại)."""
    gui = {k: v for k, v in files.model_dump().items() if v}
    co = _uploaded_file_ids(session, store, locality_id, set(gui.values()))
    thieu = sorted({v for v in gui.values() if v not in co})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp của đơn chưa có trên máy chủ — tải tệp lên trước.', thieu=thieu)
    return {FILE_KINDS[k][0]: co[v] for k, v in gui.items()}


def _read_id_card(session, user, locality_id, form_id):
    """Kết quả đọc thẻ CCCD của đơn đang mở `don_id` (ở địa bàn này — của ai cũng được từ 27/11/2026) để giữ kèm đơn; chưa đọc được ngày
    sinh (đơn đã lưu mở lại: chỉ số + họ tên) / không có → None."""
    if not form_id.isdigit() or len(form_id) > 18:
        return None
    c = session.execute(select(M.OpenForm.ket_qua).where(M.OpenForm.id == int(form_id), M.OpenForm.dia_ban_id == locality_id)).scalar()
    c = (c or {}).get('cccd') or {}
    return {k: c.get(k) or '' for k in ID_CARD_FIELDS} if c.get('so') and c.get('ngay_sinh') else None


def _record_upload(session, user, locality_id, sha256, size):
    file_id = TN.file_id(session, sha256, size)
    session.execute(pg_insert(M.UploadedFile).values(dia_ban_id=locality_id, tep_id=file_id, nguoi_dung_id=user.user.id)
                  .on_conflict_do_nothing(index_elements=['dia_ban_id', 'tep_id']))


# ------------------------------------------------------------------------------------------------------------ đơn và phiên OCR
# 18/11/2026 — như sổ đơn trên máy (ui/api/routers/nhap_don.py: kiem_trung ddk=True, _luu_thay, xoa_da_luu, core/go_phien):
# - mã đã OCR ở một phiên của địa bàn (hồ sơ quét / đơn ĐKĐĐ trong bảng ho_so) không lưu thành đơn mới được (409 trung_ma), như
#   trên máy;
# - đơn đã chuyển vào OCR mà Lưu thay đổi (đổi mã / thôn / file đơn / CCCD), Bổ sung CCCD hay Hủy: phần của đơn ở OCR được gỡ
#   (_go_ocr — việc OCR còn chờ thì bỏ đơn khỏi việc; đã OCR thì file bỏ khỏi hồ sơ quét đơn ĐKĐĐ của thôn, kết quả gỡ khỏi phiên:
#   dòng rà soát Loại bỏ + ghi chú, như Thu hồi của trang Tiếp nhận) rồi đơn về Đã lưu để Chuyển vào OCR lại (Hủy: thành đã hủy). Máy
#   chủ không tự ghi kết quả đơn vào phiên như máy quản trị (core/don_phien) — Bước 4 trên máy thợ OCR lại đơn đã sửa;
# - ký bù đơn đã chuyển: thay "<Mã> - GCN.pdf" ở việc còn chờ / hồ sơ quét / bản sao trong phiên, dòng rà soát giữ nguyên (_thay_don_ocr
#   — như core/don_phien.replace_form_pdf trên máy).
EDITED_NOTE = 'Đơn đã sửa ở trang Nhập đơn đăng ký {luc} — chuyển vào OCR lại'
SUPPLEMENTED_NOTE = 'Đơn bổ sung CCCD ở trang Nhập đơn đăng ký {luc} — chuyển vào OCR lại'
CANCELLED_NOTE = 'Đơn đã hủy ở trang Nhập đơn đăng ký {luc}'


def ma_da_ocr(session, dia_ban_id, khoa):
    """Phiên OCR của địa bàn đã có hồ sơ cùng khóa mã (config.dossier_code_key) → [mã phiên] (rỗng: chưa OCR) — như ho_so_da_ocr mà
    chuyen.kiem_trung trên máy xét."""
    config = TN.error()[0]
    return sorted({p for ma, p in session.execute(select(M.Dossier.ma, M.OcrSession.ma).join(M.OcrSession, M.OcrSession.id == M.Dossier.phien_ocr_id)
                                                 .where(M.OcrSession.dia_ban_id == dia_ban_id)) if config.dossier_code_key(ma) == khoa})


def cau_da_ocr(ma, cac_phien):
    return f'Mã {ma} đã OCR ở phiên {", ".join(cac_phien)} — không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).'


def _pending_ocr_job(session, form):
    """Việc OCR đơn ĐKĐĐ lần chuyển gần nhất xếp cho đơn mà máy thợ chưa nhận (còn chờ, tệp vẫn nằm trong việc) → Viec | None. Máy thợ
    đang OCR thôn của đơn → 409 dang_ocr (chưa đổi gì)."""
    khoa_v = TN.ocr_lock(form.thon, 'ddk')
    dang = khoa_v and TN._open_job(session, form.dia_ban_id, khoa_v, key_row=True)
    if dang and dang.trang_thai == 'dang_lam':
        raise ApiError(409, 'dang_ocr', f'{cap_dia_ban.first_hamlet(session.get(M.Locality, form.dia_ban_id))} {form.thon} đang chạy OCR đơn ĐKĐĐ — chờ xong rồi làm lại.', thon=[form.thon])
    vid = (form.chuyen or {}).get('viec_id')
    v = session.execute(select(M.Job).where(M.Job.id == vid).with_for_update()).scalar() if vid else None
    return v if v is not None and v.trang_thai == 'cho' and not (v.tham_so or {}).get('don_vi') else None


def _candidate_form_sessions(session, form):
    """Mã các phiên đơn ĐKĐĐ có thể đang giữ kết quả của đơn: phiên ddk_<thôn> của đơn + phiên ddk_ nào có hồ sơ cùng mã."""
    config = TN.error()[0]
    try:
        cac = {config.dkdd_session_of(form.thon)}
    except ValueError:
        cac = set()
    return sorted(cac | {p for p in ma_da_ocr(session, form.dia_ban_id, form.khoa_ma) if p.startswith(config.DKDD_SESSION_PREFIX)})


def _detach_from_ocr(session, user, form, note):
    """Gỡ phần của đơn đã chuyển (da_chuyen) ở OCR — như core/go_phien khi sửa / xóa đơn trên máy và Thu hồi của trang Tiếp nhận
    (TN.thu_hoi): việc còn chờ thì bỏ đơn khỏi việc (hết đơn thì hủy việc); không thì "<Mã>/…" bỏ khỏi hồ sơ quét đơn ĐKĐĐ của thôn và
    kết quả gỡ khỏi các phiên ddk_ đang giữ (TN.go_ket_qua_ocr: dòng rà soát Loại bỏ, ghi chú `ghi_chu`). Máy thợ đang OCR thôn → 409
    dang_ocr, chưa đổi gì. Bên gọi đặt lại trạng thái đơn. → {'luc', 'viec_id', 'bo_khoi_viec'?, 'ho_so_quet'?, 'phien': [...]}."""
    config = TN.error()[0]
    v = _pending_ocr_job(session, form)
    luc = datetime.now(TN.VN_TIME)
    ket = {'luc': luc.isoformat(timespec='seconds'), 'viec_id': (form.chuyen or {}).get('viec_id'), 'phien': []}
    if v is not None:
        ts = dict(v.tham_so)
        ts['ho_so'] = [x for x in ts.get('ho_so') or () if x.get('id') != form.id]
        if ts['ho_so']:
            v.tham_so = ts
            V._emit(session, v, 'sua')
        else:
            V.cancel(session, v.id)
        ket['bo_khoi_viec'] = True
        return ket
    try:
        don_vi = config.unit_name(form.thon)
    except ValueError:
        don_vi = None
    if don_vi:
        bo = [(duong, sha) for duong, (sha, _) in HQ.read(session, form.dia_ban_id, 'ddk', don_vi).items()
              if '/' in duong and config.dossier_code_key(duong.split('/', 1)[0]) == form.khoa_ma]
        if bo:
            ket['ho_so_quet'] = HQ.apply_change(session, form.dia_ban_id, 'ddk', don_vi, bo, [], user.user.id)
            dong_bo.emit(session, 'sua', 'ho_so_quet', form.dia_ban_id, form.dia_ban_id, {'loai': 'ddk', 'don_vi': don_vi, **ket['ho_so_quet']})
    lan = {'thoi_gian': ket['luc'], 'go_ho_so': form.ma, 'ly_do': note}
    for p in _candidate_form_sessions(session, form):
        g = TN.remove_ocr_result(session, form.dia_ban_id, form.ma, p, note, lan)
        if g:
            ket['phien'].append(g)
    return ket


def _return_to_saved(session, user, form, note):
    """Đơn đã chuyển → gỡ phần ở OCR (_go_ocr) rồi về Đã lưu (cột Theo ngày tính là chưa chuyển — bấm Chuyển vào OCR lại); `chuyen`
    giữ lần gỡ + lần chuyển trước. Gỡ kết quả OCR như Thu hồi của trang Tiếp nhận nên chỉ người lưu đơn + quản trị viên (xoa_duoc —
    24/11/2026, cùng địa bàn sửa đơn của nhau nhưng không xóa); người khác → 403, chưa đổi gì."""
    if not xoa_duoc(user, form):
        raise ApiError(403, INSUFFICIENT_PERMISSION, f'Đơn {form.ma} đã chuyển vào OCR — sửa đơn này sẽ gỡ kết quả OCR cũ, chỉ người lưu đơn hoặc quản '
                                          'trị viên làm được.')
    ket = _detach_from_ocr(session, user, form, note.format(luc=datetime.now(TN.VN_TIME).strftime('%d/%m/%Y %H:%M')))
    cu = form.chuyen or {}
    form.trang_thai, form.chuyen = 'da_luu', {'go': ket, 'truoc': {k: cu.get(k) for k in ('luc', 'viec_id', 'nguon') if k in cu}}
    nhat_ky.write(session, user, 'go_ocr', EVENT_OBJECT, form.id, before={'trang_thai': 'da_chuyen', 'chuyen': cu}, after={'go': ket},
                locality_id=form.dia_ban_id)
    return ket


def _replace_transferred_form(session, form, form_file_id):
    """Ký bù đơn đã chuyển (như core/don_phien.replace_form_pdf trên máy): "<Mã> - GCN.pdf" mới thay ở việc còn chờ, ở hồ sơ quét đơn ĐKĐĐ
    của thôn và bản sao trong phiên (tệp hồ sơ, sha trong JSON hồ sơ + manifest); dòng rà soát không đổi. Máy thợ đang OCR thôn → 409."""
    config = TN.error()[0]
    t = session.get(M.FileRecord, form_file_id)
    v = _pending_ocr_job(session, form)
    if form.chuyen:
        tep = [({**x, 'sha256': t.sha256} if str(x.get('ten', '')).lower().endswith(' - gcn.pdf') else x) for x in form.chuyen.get('tep') or ()]
        form.chuyen = {**form.chuyen, 'tep': tep}
    if v is not None:
        ts = dict(v.tham_so)
        ts['ho_so'] = [({**x, 'tep': form.chuyen['tep']} if x.get('id') == form.id else x) for x in ts.get('ho_so') or ()]
        v.tham_so = ts
        V._emit(session, v, 'sua')
        return
    try:
        don_vi = config.unit_name(form.thon)
    except ValueError:
        don_vi = None
    if don_vi:
        thay = [(duong, t.sha256, t.co) for duong in HQ.read(session, form.dia_ban_id, 'ddk', don_vi)
                if '/' in duong and config.dossier_code_key(duong.split('/', 1)[0]) == form.khoa_ma and duong.lower().endswith(' - gcn.pdf')]
        if thay:
            HQ.write(session, form.dia_ban_id, 'ddk', don_vi, thay)
    for p in _candidate_form_sessions(session, form):
        ocr_session = session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == form.dia_ban_id, M.OcrSession.ma == p).with_for_update()).scalar()
        if ocr_session is None:
            continue
        doi = set()
        for hs in session.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == ocr_session.id)).scalars():
            if config.dossier_code_key(hs.ma) != form.khoa_ma:
                continue
            for ht in session.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs.id)).scalars():
                if ht.ten.lower().endswith(' - gcn.pdf'):
                    ht.tep_id = t.id
                    doi.add(ht.ten)
            kq = dict(hs.ket_qua or {})
            kq['documents'] = [({**x, 'sha256': t.sha256} if x.get('file') in doi else x) for x in kq.get('documents') or ()]
            hs.ket_qua, hs.phien_ban, hs.sua_luc = {**kq, 'ky_bu': datetime.now(TN.VN_TIME).isoformat(timespec='seconds')}, hs.phien_ban + 1, func.now()
        if doi and isinstance(ocr_session.manifest, dict):
            ocr_session.manifest = {**ocr_session.manifest, 'files': [({**e, 'sha256': t.sha256, 'kich_thuoc': t.co} if e.get('ten_file') in doi else e)
                                                    for e in ocr_session.manifest.get('files') or ()]}


# ------------------------------------------------------------------------------------------------------------ tệp
@router.post('/dia-ban/{id_}/tep/thieu')
def tep_thieu(id_: int, payload: DanhSachBam, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'sua')
    store = _file_store(request)
    ds = list(dict.fromkeys(payload.sha256))
    if any(not re.fullmatch(SHA, s) for s in ds):
        raise ApiError(422, INVALID_DATA, 'Có sha256 sai dạng trong danh sách.', truong='sha256')
    co = _uploaded_file_ids(session, store, id_, set(ds))
    return {'thieu': [s for s in ds if s not in co]}


@router.put('/dia-ban/{id_}/tep/{sha256}')
async def tai_tep(id_: int, sha256: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    await run_in_threadpool(_require_locality, session, user, id_, 'sua')
    store = _file_store(request)
    if not re.fullmatch(SHA, sha256):
        raise ApiError(422, INVALID_DATA, 'sha256 sai dạng.', truong='sha256')
    qua_lon = ApiError(413, 'tep_qua_lon', f'Tệp lớn hơn {MAX_FILE_BYTES // (1024 * 1024)} MB.')
    if (bao_mat.declared_length(request.headers) or 0) > MAX_FILE_BYTES:  # Content-Length dạng lạ → đếm byte thực ở than_tam (#1029)
        raise qua_lon
    await run_in_threadpool(release, session)                     # tệp lớn / mạng chậm: không giữ kết nối CSDL trong lúc nhận
    async with TL.temp_body(request, MAX_FILE_BYTES, qua_lon) as (tam, _co, _sha):   # #1029: theo khúc ra tệp tạm, đếm byte thực (chunked cũng bị chặn)
        try:
            co, moi = await run_in_threadpool(lambda: store.receive_file(sha256, TL.chunks(tam)))
        except ValueError:
            raise ApiError(422, 'sai_sha256', 'Nội dung tệp không khớp sha256 — tải lại tệp này.') from None
    await run_in_threadpool(_record_upload, session, user, id_, sha256, co)
    return {'sha256': sha256, 'co': co, 'moi': moi}


# ------------------------------------------------------------------------------------------------------------ đơn
@router.post('/dia-ban/{id_}/don', status_code=201)
def luu(id_: int, payload: DonVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, user, id_, 'sua')
    store = _file_store(request)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    config, ingest, _, KT, _ = TN.error()
    ma = ingest.code_from_folder(payload.ma)
    if not ma:
        raise ApiError(422, INVALID_DATA, KT.ERROR_CODE, truong='ma')
    thon = ' '.join(payload.thon.split())
    if session.execute(select(M.Hamlet.id).where(M.Hamlet.dia_ban_id == id_, M.Hamlet.ten == thon)).scalar() is None:
        raise ApiError(422, INVALID_DATA, f'{cap_dia_ban.first_hamlet(session.get(M.Locality, id_))} "{thon}" không có trong danh sách {cap_dia_ban.hamlet(session.get(M.Locality, id_))} của địa bàn.', truong='thon')
    khoa = config.dossier_code_key(ma)
    tep = _attached_file_ids(session, store, id_, payload.tep)
    session.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': FORM_LOCK_KEY, 'b': id_ % 2_000_000_000})   # lưu đơn một địa bàn đi lần lượt: so trùng mã đúng
    d = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ma_khach == payload.ma_khach)
                      .with_for_update()).scalar()
    trung = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.khoa_ma == khoa, M.RegistrationForm.trang_thai != 'huy',
                                                  M.RegistrationForm.ma_khach != payload.ma_khach)).scalar()
    if trung is not None:
        raise ApiError(409, 'trung_ma', f'Mã {ma} đã có đơn khác lưu ngày {trung.ngay_luu.strftime("%d/%m/%Y")} ({trung.ho_ten or "chưa có tên"}) '
                                      '— sửa đơn đó thay vì lưu đơn mới.', hien_tai=ra_don(trung))
    if d is None or khoa != d.khoa_ma:
        # mã đã OCR ở phiên nào của địa bàn (như chuyen.kiem_trung ddk=True trên máy)
        da_ocr = ma_da_ocr(session, id_, khoa)
        if da_ocr:
            raise ApiError(409, 'trung_ma', cau_da_ocr(ma, da_ocr), phien=da_ocr)
    gia_tri = {'ma': ma, 'khoa_ma': khoa, 'thon': thon, 'ho_ten': ' '.join(payload.ho_ten.split()), 'mau': payload.mau, 'form': payload.form,
               'so_thua': payload.so_thua, **tep}
    go_ocr = None
    the = _read_id_card(session, user, id_, payload.don_id)
    if the:
        gia_tri['form'] = {**gia_tri['form'], 'cccd': the}
    if d is None:
        d = M.RegistrationForm(dia_ban_id=id_, ma_khach=payload.ma_khach, ngay_luu=TN.today(), nguon=payload.nguon, nguoi_dung_id=user.user.id,
                      thiet_bi_id=user.device.id, **gia_tri)
        session.add(d)
        session.flush()
        session.refresh(d)
        nhat_ky.write(session, user, 'them', EVENT_OBJECT, d.id, after={'ma': ma, 'thon': thon, 'nguon': payload.nguon}, locality_id=id_)
        _publish_form_event(session, 'them', d)
        ma_http = 201
    else:
        if d.trang_thai == 'huy':                  # đã chuyển vào OCR vẫn sửa được (18/11/2026 — như sổ đơn trên máy)
            raise ApiError(409, 'da_huy', 'Đơn này đã hủy — không lưu đè được.', hien_tai=ra_don(d))
        if payload.phien_ban is not None and payload.phien_ban != d.phien_ban:
            raise ApiError(409, DATA_CHANGED, 'Đơn này vừa được người khác sửa (hoặc vừa ký bù) — chưa lưu; bấm lại đơn ở cột Theo ngày để '
                                           'lấy bản mới rồi sửa lại.', hien_tai=ra_don(d))
        RS.error()
        from core import don_dang_ky as DD
        if payload.nguon == 'may_tinh' and d.mau in DD.FORM_TYPES and payload.mau != d.mau:
            # như _luu_thay trên máy (12/11/2026): đơn đã lưu sửa được nội dung, không chuyển loại đơn — trang khóa ô Mẫu đơn khi sửa
            raise ApiError(422, INVALID_DATA, f'Đơn đã lưu là mẫu {DD.form_label(d.mau)} — sửa được nội dung, không đổi được loại đơn. Muốn '
                                           'đổi loại: hủy đơn này ở cột Theo ngày rồi nhập đơn mới.', truong='mau')
        sua_may_tinh = d.nguon == 'dien_thoai' and isinstance((d.form or {}).get('o_nhap'), dict)
        if payload.nguon == 'dien_thoai' and payload.phien_ban is None and sua_may_tinh:
            # đơn điện thoại đã sửa trên máy tính (bản web, 17/11/2026): điện thoại gửi lại đúng bản đã gửi trước lần sửa đó (gửi lại cả
            # lô) → giữ bản sửa, không ghi gì; bản điện thoại đã đổi → 409, không đè âm thầm (app hiện câu này)
            if payload.form == d.form.get('dien_thoai'):
                return dong_bo.reply(session, replay, 200, {**ra_don(d, _file_hashes(session, [d]), form=True), 'dien_chu': 0, 'lech_chu': 0})
            raise ApiError(409, 'da_sua_tren_may_tinh', f'Đơn {d.ma} đã được sửa trên máy tính sau lần gửi trước — máy chủ giữ bản sửa đó, không '
                                                    'nhận bản điện thoại gửi lại. Sửa tiếp đơn này ở trang Nhập đơn trên máy tính; muốn gửi '
                                                    'các đơn khác của lô thì bỏ đơn này khỏi lô.', hien_tai=ra_don(d))
        if d.nguon == 'dien_thoai' and isinstance(payload.form.get('o_nhap'), dict):
            # sửa trên máy tính đơn điện thoại gửi: giữ bản ghi app đã gửi (form.dien_thoai) để nhận ra lần điện thoại gửi lại không đổi gì
            gia_tri['form'] = {**payload.form, 'dien_thoai': d.form.get('dien_thoai') if sua_may_tinh else d.form}
        if isinstance((d.form or {}).get('may_quan_tri'), dict):
            # đơn sổ đơn máy quản trị đẩy lên: giữ dấu lần đẩy để lượt đẩy sau (máy không đổi) không đè bản sửa ở đây (routers/nhap.py)
            gia_tri['form'] = {**gia_tri['form'], 'may_quan_tri': d.form['may_quan_tri']}
        the = the or (d.form or {}).get('cccd')         # sửa đơn không chụp lại thẻ: kết quả đọc lần trước đi theo đơn (_du_the xét đúng số CCCD)
        if the:
            gia_tri['form'] = {**gia_tri['form'], 'cccd': the}
        truoc = {'ma': d.ma, 'thon': d.thon, 'ho_ten': d.ho_ten}
        if d.trang_thai == 'da_chuyen' and (khoa != d.khoa_ma or thon != d.thon
                                            or any(c in gia_tri and gia_tri[c] != getattr(d, c) for c in ('tep_don_id', 'tep_cccd_id'))):
            # đơn đã chuyển vào OCR mà đổi mã / thôn / file đơn / CCCD (như Lưu thay đổi trên máy gỡ kết quả cũ khỏi phiên): gỡ phần ở
            # OCR theo mã + thôn CŨ rồi về Đã lưu — Chuyển vào OCR lại. Điện thoại gửi lại đúng tệp cũ: không đổi gì ở OCR.
            go_ocr = _return_to_saved(session, user, d, EDITED_NOTE)
        for k, v in gia_tri.items():
            setattr(d, k, v)
        d.phien_ban, d.sua_luc = d.phien_ban + 1, func.now()
        session.flush()
        nhat_ky.write(session, user, 'sua', EVENT_OBJECT, d.id, before=truoc, after={'ma': ma, 'thon': thon, 'ho_ten': d.ho_ten}, locality_id=id_)
        _publish_form_event(session, 'sua', d)
        ma_http = 200
    chu = chu_don.fill_owner(session, user, d)                # tự điền Thông tin chủ còn trống của thửa cần quy chủ (17/11/2026)
    session.flush()
    session.refresh(d)
    return dong_bo.reply(session, replay, ma_http, {**ra_don(d, _file_hashes(session, [d]), form=True), 'dien_chu': chu['dien'],
                                                 'lech_chu': chu['lech'], **({'go_ocr': go_ocr} if go_ocr else {})})


@router.get('/dia-ban/{id_}/don')
def danh_sach(id_: int, ngay: str = Query('', max_length=10), nguoi: int | None = None, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    hom_nay = TN.today()
    try:
        ngay_d = date.fromisoformat(ngay) if ngay else hom_nay
    except ValueError:
        raise ApiError(422, INVALID_DATA, 'Ngày phải dạng yyyy-mm-dd.', truong='ngay') from None
    su_kien_id = dong_bo.latest_event_id(session)
    ngay_so = session.execute(loc_nguoi(select(M.RegistrationForm.ngay_luu, func.count()).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai != 'huy'),
                                      user, nguoi).group_by(M.RegistrationForm.ngay_luu)).all()
    dem = {n.isoformat(): s for n, s in ngay_so}
    dem.setdefault(hom_nay.isoformat(), 0)
    cac_ngay = [{'ngay': k, 'so': dem[k]} for k in sorted(dem, reverse=True)]
    cua_ngay = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ngay_luu == ngay_d, M.RegistrationForm.trang_thai != 'huy')
    cac = session.execute(loc_nguoi(cua_ngay, user, nguoi).order_by(M.RegistrationForm.id.desc())).scalars().all()
    sha = _file_hashes(session, cac)
    # ô Người làm: mọi người có đơn (chưa hủy) ở địa bàn, kèm số đơn của ngày đang xem
    so_ngay = dict(session.execute(select(M.RegistrationForm.nguoi_dung_id, func.count()).where(
        M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ngay_luu == ngay_d, M.RegistrationForm.trang_thai != 'huy').group_by(M.RegistrationForm.nguoi_dung_id)).all())
    cac_nguoi = session.execute(select(M.User).where(M.User.id.in_(
        select(M.RegistrationForm.nguoi_dung_id).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai != 'huy')))).scalars().all()
    nguoi_lam = sorted(({'id': nd.id, 'ten': ten_nguoi(nd), 'so': so_ngay.get(nd.id, 0)} for nd in cac_nguoi),
                       key=lambda x: (x['ten'].lower(), x['id']))
    # đơn sổ đơn trên máy quản trị đẩy lên (day_len, không có người lưu): một dòng "Máy quản trị" cuối danh sách, lọc bằng nguoi=0
    may = loc_nguoi(select(M.RegistrationForm.ngay_luu).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai != 'huy'), user, ADMIN_MACHINE_ID)
    if session.execute(may.limit(1)).first() is not None:
        nguoi_lam.append({'id': ADMIN_MACHINE_ID, 'ten': ADMIN_MACHINE_NAME,
                          'so': session.execute(select(func.count()).select_from(may.where(M.RegistrationForm.ngay_luu == ngay_d).subquery())).scalar()})
    ten = _form_authors(session, cac)
    ds = [ra_don(d, sha, nguoi=ten, user=user) for d in cac]
    return {'hom_nay': hom_nay.isoformat(), 'ngay': ngay_d.isoformat(), 'cac_ngay': cac_ngay, 'ds': ds,
            'xem_tat_ca': True, 'nguoi_lam': nguoi_lam,
            'tong': {'don': len(ds), 'thua': sum(x['so_thua'] for x in ds), 'thieu_cccd': sum(1 for x in ds if not x['co_gt']),
                     'thieu_chu_ky': sum(1 for x in ds if not x['co_chu_ky']),
                     'chua_chuyen': sum(1 for x in ds if x['trang_thai'] == 'da_luu' and x['tep']['don']),
                     'ngoai_ds': chu_don.count_outside_list(session, id_, cac)},
            'thon': list(session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == id_).order_by(M.Hamlet.thu_tu, M.Hamlet.ten)).scalars()),
            'su_kien_id': su_kien_id}


def cau_hinh_cua(session, locality):
    """config.app_config của địa bàn `db` trong CSDL: dựng dia_ban.json + thon.json vào thư mục tạm rồi đọc bằng chính mã đó; tên
    tỉnh / xã lấy từ CSDL. Dùng chung với trang Nhập đơn trên bản web (routers/nhap_don.py: Kính gửi, địa danh, mã xã)."""
    thon = session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == locality.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()
    cfg = TN.error()[0]
    with tempfile.TemporaryDirectory(prefix='banin_cau_hinh_') as tam:
        dd = cfg.paths(Path(tam), locality.ma)
        for duong, noi_dung in ((dd['LOCALITY_PATH'], {k: v for k, v in (locality.cau_hinh or {}).items() if k != 'da_lam'}),
                                (dd['VILLAGE_PATH'], {'thon': [t.ten for t in thon], 'to_ban_do': {t.ten: t.to_ban_do for t in thon if t.to_ban_do},
                                                   'thon_cu': {t.ten: t.thon_cu for t in thon if t.thon_cu}})):
            Path(duong).parent.mkdir(parents=True, exist_ok=True)
            Path(duong).write_text(json.dumps(noi_dung, ensure_ascii=False), encoding='utf-8')
        ch = cfg.app_config(locality.ma, tam)
    ch.update(tinh=locality.ten_tinh, xa=locality.ten_xa)
    return ch


@router.get('/dia-ban/{id_}/cau-hinh-app')
def cau_hinh_app(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Cấu hình địa bàn cho app điện thoại làm đơn, đúng khuôn GET /api/dia-ban của máy chủ 8510 (một địa bàn): dựng dia_ban.json +
    thon.json từ CSDL vào thư mục tạm rồi đọc bằng chính config.app_config — app chỉ giữ một cách đọc. Tên tỉnh / xã lấy từ CSDL."""
    _require_locality(session, user, id_, 'xem')
    ch = cau_hinh_cua(session, session.get(M.Locality, id_))
    return {'phien_ban': TN.error()[0].APP_CONFIG_VERSION, 'tao_luc': datetime.now(TN.VN_TIME).replace(tzinfo=None).isoformat(timespec='seconds'),
            'dang_lam': ch['ma'], 'dia_ban': [ch]}


@router.get('/dia-ban/{id_}/don/tim')
def tim(id_: int, tu: str = Query(min_length=1, max_length=60), nguoi: int | None = None, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    chu = ' '.join(tu.split())
    mau = f'%{escape_like(chu)}%'     # % _ \\ trong chữ tìm là chữ thật, không phải ký tự đại diện (#1031)
    cau = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai != 'huy',
                                  or_(M.RegistrationForm.ma.ilike(mau, escape='\\'), M.RegistrationForm.ho_ten.ilike(mau, escape='\\')))
    cac = session.execute(loc_nguoi(cau, user, nguoi).order_by(M.RegistrationForm.ngay_luu.desc(), M.RegistrationForm.id.desc()).limit(100)).scalars().all()
    sha = _file_hashes(session, cac)
    ten = _form_authors(session, cac)
    return {'ds': [ra_don(d, sha, nguoi=ten, user=user) for d in cac]}


@router.get('/dia-ban/{id_}/don/in')
def in_ca_ngay(id_: int, request: Request, ngay: date, nguoi: int | None = None, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Mọi đơn đã lưu trong ngày của địa bàn (mới trước, như cột Theo ngày — của mọi người, hoặc của người `nguoi`): "<Mã> - GCN.pdf" rồi "<Mã> - GT.pdf" khi có, ghép in hai mặt (core/don_dang_ky.merge_duplex_pdf — mỗi file bắt đầu ở tờ
    mới). Header X-BaNin-Thieu = số đơn chưa có PDF đơn. Bản Rust: rust/crates/may_chu/src/tuyen_ghi/don_in.rs (ghép bằng lopdf) — đổi ở
    đây thì đổi ở đó."""
    _require_locality(session, user, id_, 'xem')
    store = _file_store(request)
    cua_ngay = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ngay_luu == ngay, M.RegistrationForm.trang_thai != 'huy')
    cac = session.execute(loc_nguoi(cua_ngay, user, nguoi).order_by(M.RegistrationForm.id.desc())).scalars().all()
    sha = _file_hashes(session, cac)
    tep, thieu = [], 0
    for d in cac:
        if not d.tep_don_id:
            thieu += 1
            continue
        for c in ('tep_don_id', 'tep_cccd_id'):
            if getattr(d, c):
                try:
                    tep.append(store.open_file(sha[getattr(d, c)]))
                except NoFile:
                    thieu += c == 'tep_don_id'
    if not tep:
        raise ApiError(404, NOT_FOUND, 'Ngày này chưa có đơn nào có file PDF để in.')
    RS.error()
    from core import don_dang_ky as DD
    nhat_ky.write(session, user, 'tai_ve', EVENT_OBJECT, after={'in_ca_ngay': ngay.isoformat(), 'so_tep': len(tep), 'nguoi': nguoi}, locality_id=id_)
    return Response(DD.merge_duplex_pdf(tep), media_type='application/pdf',
                    headers={'X-BaNin-Thieu': str(thieu), 'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store',
                             'Content-Security-Policy': 'sandbox',
                             'Content-Disposition': file_name_prefix(f'don_{ngay.isoformat()}.pdf', 'inline')})


@router.get('/don/{id_}')
def mot(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    d = _require_form(session, user, id_, 'xem')
    return ra_don(d, _file_hashes(session, [d]), form=True)


@router.get('/don/{id_}/tep/{loai}')
def tep_don(id_: int, loai: Literal['don', 'cccd', 'chu_ky', 'truoc', 'sau', 'chu_ky_cho'], request: Request, user: CurrentUser = SIGN_IN,
            session: Session = SESSION):
    d = _require_form(session, user, id_, 'xem')
    store = _file_store(request)
    cot, kieu, duoi = FILE_KINDS[loai] if loai in FILE_KINDS else ('chu_ky_cho_tep_id', 'image/png', 'chu_ky_cho.png')
    tid = getattr(d, cot)
    if not tid:
        raise ApiError(404, NOT_FOUND, 'Đơn này chưa có tệp đó.')
    try:
        du_lieu = store.open_file(session.get(M.FileRecord, tid).sha256).read_bytes()
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Tệp của đơn không còn trong kho tệp của máy chủ.') from None
    if loai == 'chu_ky_cho' and du_lieu[:3] == b'\xff\xd8\xff':
        kieu, duoi = 'image/jpeg', 'chu_ky_cho.jpg'
    ten = f'{d.ma} - {duoi}' if loai in ('don', 'cccd') else duoi
    luu = 'private, max-age=600'
    if loai in ('don', 'cccd') and d.nguoi_dung_id != user.user.id:      # PDF đơn của người khác (27/11/2026)
        luu = 'private, no-store'                                       # không đệm: lần xem lại cũng tới máy chủ, vào nhật ký
    nhat_ky.write_view(session, user, EVENT_OBJECT, d.id, FILE_LABELS[loai], d.dia_ban_id, d.ma)      # mọi lượt xem, gộp theo giờ (BM-7)
    return Response(du_lieu, media_type=kieu, headers={'Cache-Control': luu, 'X-Content-Type-Options': 'nosniff',
                                                      'Content-Security-Policy': 'sandbox',
                                                      # inline xem ngay; filename ASCII dự phòng + filename* UTF-8 (#1041, dau_tep.py)
                                                      'Content-Disposition': file_name_prefix(ten, 'inline')})


@router.post('/don/{id_}/ky-bu')
def ky_bu(id_: int, payload: KyBuVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    d = _require_form(session, user, id_, 'sua')
    store = _file_store(request)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    tep = _attached_file_ids(session, store, d.dia_ban_id, TepDon(don=payload.don, chu_ky=payload.chu_ky))
    if d.trang_thai == 'huy':
        raise ApiError(409, 'da_huy', 'Đơn này đã hủy.')
    d = dong_bo.update_record(session, M.RegistrationForm, id_, payload.phien_ban, {**tep, 'ky_bu_luc': func.now(), 'chu_ky_cho_tep_id': None,
                                                                'chu_ky_cho_luc': None, 'chu_ky_cho_boi': ''}, ra_don)
    if d.trang_thai == 'da_chuyen':
        _replace_transferred_form(session, d, tep['tep_don_id'])        # đơn đã ký thay bản chưa ký ở OCR, dòng rà soát giữ nguyên (như trên máy)
    nhat_ky.write(session, user, 'ky_bu', EVENT_OBJECT, d.id, after={'ma': d.ma}, locality_id=d.dia_ban_id)
    _publish_form_event(session, 'sua', d)
    return dong_bo.reply(session, replay, 200, ra_don(d, _file_hashes(session, [d])))


@router.post('/don/{id_}/bo-sung-cccd')
def bo_sung_cccd(id_: int, payload: BoSungCccdVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION,
                 replay: ReplayRequest = REPLAY_LOCK):
    """Bổ sung CCCD cho đơn đã lưu thiếu thẻ (17/11/2026 — nút Bổ sung CCCD ở hộp Lưu lên máy chủ của bản web, như bo_sung của
    POST /api/nhap-don/luu-ho-so trên máy): chỉ thêm "<Mã> - GT.pdf" + ảnh hai mặt thẻ đã tải lên kho của địa bàn, đơn và ngày lưu giữ
    nguyên. Đơn đã có CCCD → 409 da_co_gt (không đè — thay thẻ thì sửa đơn rồi Lưu thay đổi); đã hủy → 409 da_huy; đơn đã đổi từ lúc
    đọc → 409 du_lieu_doi. Đơn đã chuyển vào OCR (18/11/2026 — trên máy bổ sung được và dòng báo cáo dựng lại theo thẻ): bổ sung rồi gỡ
    phần của đơn ở OCR (_ve_da_luu) — đơn về Đã lưu, Chuyển vào OCR lại để đọc cả CCCD; máy thợ đang OCR thôn đó → 409 dang_ocr."""
    d = _require_form(session, user, id_, 'sua')
    store = _file_store(request)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    tep = _attached_file_ids(session, store, d.dia_ban_id, TepDon(cccd=payload.cccd, truoc=payload.truoc, sau=payload.sau))
    if d.trang_thai == 'huy':
        raise ApiError(409, 'da_huy', 'Đơn này đã hủy.')
    if co_gt(d):
        raise ApiError(409, 'da_co_gt', f'Đơn {d.ma} đã có CCCD — không đè; muốn thay CCCD thì bấm đơn đó ở cột Theo ngày, chọn lại ảnh thẻ '
                                      'rồi bấm Lưu thay đổi.', hien_tai=ra_don(d))
    d = dong_bo.update_record(session, M.RegistrationForm, id_, payload.phien_ban, tep, ra_don)
    go_ocr = _return_to_saved(session, user, d, SUPPLEMENTED_NOTE) if d.trang_thai == 'da_chuyen' else None
    nhat_ky.write(session, user, 'bo_sung_cccd', EVENT_OBJECT, d.id, after={'ma': d.ma}, locality_id=d.dia_ban_id)
    session.flush()
    _publish_form_event(session, 'sua', d)
    return dong_bo.reply(session, replay, 200, {**ra_don(d, _file_hashes(session, [d])), **({'go_ocr': go_ocr} if go_ocr else {})})


@router.get('/dia-ban/{id_}/don/chua-ky')
def chua_ky(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    cau = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai != 'huy', M.RegistrationForm.nguon == 'may_tinh',
                                  M.RegistrationForm.tep_chu_ky_id.is_(None), M.RegistrationForm.chu_ky_cho_tep_id.is_(None))
    # mọi đơn chưa ký của địa bàn (24/11/2026 — cùng địa bàn ký bù đơn của nhau)
    cac = session.execute(loc_nguoi(cau, user).order_by(M.RegistrationForm.ngay_luu.desc(), M.RegistrationForm.id.desc()).limit(500)).scalars().all()
    return {'ds': [{'id': d.id, 'ho_ten': d.ho_ten, 'ma': d.ma, 'thon': d.thon, 'so_thua': d.so_thua,
                    'ngay': d.ngay_luu.strftime('%d/%m/%Y')} for d in cac]}


class _PendingSignatureForm(TL.Form):
    anh: UploadFile


@router.post('/don/{id_}/chu-ky-cho')
async def chu_ky_cho(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Ký bù trên điện thoại (như POST /api/ky-bu/{id} của 8510): máy chủ không dựng lại đơn (đơn làm bằng mẫu Word + Edge trên máy
    tính) — giữ chữ ký chờ, app máy tính mở trang Nhập đơn thì dựng lại đơn kèm chữ ký (giữ ngày lưu) rồi gọi /ky-bu. Gửi lại chữ ký
    khác trước khi ghép → thay chữ ký chờ. Đơn không có / không quyền sửa → 404 / 403 TRƯỚC khi nhận ảnh (BM-11, trung_tam/tai_len)."""
    store = _file_store(request)
    await run_in_threadpool(_require_form, session, user, id_, 'sua')
    await run_in_threadpool(release, session)                     # ảnh tới 25 MB từ điện thoại: không giữ kết nối CSDL trong lúc nhận
    async with TL.receive(request, _PendingSignatureForm) as payload:
        return await run_in_threadpool(_save_pending_signature, session, user, store, id_, payload.anh)


def _save_pending_signature(session, user, store, id_, image):
    du_lieu = image.file.read(MAX_IMAGE_BYTES + 1)
    if len(du_lieu) > MAX_IMAGE_BYTES:
        raise ApiError(413, 'qua_lon', 'Ảnh chữ ký quá lớn.')
    if not (du_lieu[:8] == b'\x89PNG\r\n\x1a\n' or du_lieu[:3] == b'\xff\xd8\xff'):
        raise ApiError(415, 'anh_sai', 'Chữ ký phải là ảnh PNG hoặc JPEG.', truong='anh')
    form = _require_form(session, user, id_, 'sua', lock=True)
    if form.trang_thai == 'huy':
        raise ApiError(409, 'da_huy', 'Đơn này đã hủy.')
    if form.tep_chu_ky_id is not None:
        raise ApiError(409, 'da_ky', 'Đơn này đã có chữ ký.')
    if form.nguon != 'may_tinh':
        raise ApiError(409, 'don_dien_thoai', 'Đơn làm trên điện thoại — ký trong đơn trên điện thoại đó rồi gửi lại lô đơn.')
    sha = hashlib.sha256(du_lieu).hexdigest()
    store.receive_file(sha, [du_lieu])
    _record_upload(session, user, form.dia_ban_id, sha, len(du_lieu))
    tid = TN.file_id(session, sha, len(du_lieu))
    form = dong_bo.update_record(session, M.RegistrationForm, id_, form.phien_ban, {'chu_ky_cho_tep_id': tid, 'chu_ky_cho_luc': func.now(),
                                                              'chu_ky_cho_boi': user.device.ten[:200]}, ra_don)
    nhat_ky.write(session, user, 'chu_ky_cho', EVENT_OBJECT, form.id, after={'ma': form.ma}, locality_id=form.dia_ban_id)
    _publish_form_event(session, 'sua', form)
    return {'ma': form.ma, 'thon': form.thon, 'ho_ten': form.ho_ten, 'ngay_don': form.ngay_luu.strftime('%d/%m/%Y'), 'loi_phien': '', 'cho_ghep': True}


@router.delete('/don/{id_}')
def huy(id_: int, phien_ban: int = Query(...), user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    d = _require_form(session, user, id_, 'sua')
    if not xoa_duoc(user, d):
        raise ApiError(403, INSUFFICIENT_PERMISSION, 'Chỉ người lưu đơn này hoặc quản trị viên mới hủy được.')
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    truoc = d.trang_thai
    # đơn đã chuyển vào OCR (18/11/2026 — như Xóa đơn trên máy): gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi mới hủy; phiên bản
    # lệch → cap_nhat 409, cả lần gỡ cũng không ghi (một giao dịch)
    go_ocr = _detach_from_ocr(session, user, d, CANCELLED_NOTE.format(luc=datetime.now(TN.VN_TIME).strftime('%d/%m/%Y %H:%M'))) if truoc == 'da_chuyen' else None
    d = dong_bo.update_record(session, M.RegistrationForm, id_, phien_ban, {'trang_thai': 'huy', **({'chuyen': {**(d.chuyen or {}), 'go': go_ocr}}
                                                                                   if go_ocr else {})}, ra_don)
    nhat_ky.write(session, user, 'huy', EVENT_OBJECT, d.id, before={'trang_thai': truoc}, after={'trang_thai': 'huy', **({'go': go_ocr} if go_ocr else {})},
                locality_id=d.dia_ban_id)
    _publish_form_event(session, 'sua', d)
    chu = chu_don.fill_owner(session, user, d, delete=True)      # ô Thông tin chủ đơn này đã tự điền trả về giá trị trước
    return dong_bo.reply(session, replay, 200, {**ra_don(d), 'tra_chu': chu['tra'], **({'go_ocr': go_ocr} if go_ocr else {})})


@router.post('/dia-ban/{id_}/don/chuyen')
def chuyen(id_: int, payload: ChuyenVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    """Đơn đã lưu (có PDF đơn) → da_chuyen + một việc OCR đơn ĐKĐĐ mỗi thôn: máy thợ tải "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" về
    dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ rồi chạy Bước 4 --loai ddk."""
    _require_locality(session, user, id_, 'sua')
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    cau = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.trang_thai == 'da_luu', M.RegistrationForm.tep_don_id.is_not(None))
    if payload.ngay:
        cau = cau.where(M.RegistrationForm.ngay_luu == payload.ngay)
    if payload.ids is not None:
        cau = cau.where(M.RegistrationForm.id.in_(payload.ids))
    cac = session.execute(loc_nguoi(cau, user, payload.nguoi).order_by(M.RegistrationForm.id).with_for_update()).scalars().all()
    if not cac:
        raise ApiError(409, 'khong_co_ho_so', 'Không có đơn đã lưu nào (có file đơn) để chuyển.')
    TN.check_ocring(session, id_, [d.thon for d in cac], 'ddk')
    sha = _file_hashes(session, cac)
    luc = datetime.now(TN.VN_TIME).isoformat(timespec='seconds')
    theo_thon = {}
    for d in cac:
        tep = [{'ten': f'{d.ma} - GCN.pdf', 'sha256': sha[d.tep_don_id]}]
        if d.tep_cccd_id:
            tep.append({'ten': f'{d.ma} - GT.pdf', 'sha256': sha[d.tep_cccd_id]})
        d.trang_thai, d.chuyen, d.phien_ban, d.sua_luc = 'da_chuyen', {'luc': luc, 'tep': tep}, d.phien_ban + 1, func.now()
        theo_thon.setdefault(d.thon, []).append(d)
        nhat_ky.write(session, user, 'chuyen', EVENT_OBJECT, d.id, after={'ma': d.ma}, locality_id=id_)
        _publish_form_event(session, 'sua', d)
    cac_viec = []
    for thon, ds in theo_thon.items():
        v = TN.queue_ocr_job(session, user, id_, thon, 'ddk', 'don_dkdd', [{'id': d.id, 'ma': d.ma, 'tep': d.chuyen['tep']} for d in ds])
        for d in ds:
            d.chuyen = {**d.chuyen, 'viec_id': v.id}
        cac_viec.append({'id': v.id, 'thon': thon, 'so_ho_so': len(ds)})
    return dong_bo.reply(session, replay, 200, {'so_don': len(cac), 'viec': cac_viec})
