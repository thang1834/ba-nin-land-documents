"""Địa bàn và thôn — MẪU THAM CHIẾU cho mọi tuyến nghiệp vụ của máy chủ trung tâm (GĐ3 trở đi chép theo):

  tuyến ghi: kiểm quyền → lap_lai (gửi lại thì trả phản hồi cũ) → đọc bản cũ → cap_nhat / xoa (khóa lạc quan, 409 kèm bản mới) hoặc
  thêm → nhat_ky.ghi (trước / sau) → dong_bo.phat (sự kiện cho app) → tra_loi (lưu phản hồi cho khóa lặp). Tất cả trong MỘT giao dịch
  của yêu cầu (csdl.PHIEN): lỗi ở bước nào thì không bước nào được ghi.

GET    /api/v1/dia-ban                     địa bàn người này được xem (admin: tất cả), kèm số thôn và cap_tinh / cap_xa ('Thành phố',
                                           'Xã'… — '' khi chưa biết; ô Địa bàn làm việc của bản web)
GET    /api/v1/dia-ban/{id}/vbdlis/cau-hinh    quyền xem — cấu hình VBDLIS của địa bàn (GĐ C, 07/12/2026)
POST   /api/v1/dia-ban/{id}/vbdlis/tien-do     quyền sửa — đẩy tiến độ VBDLIS theo TB (Giai đoạn 4 phần server, 20/12/2026):
                                               {dot, ban_ghi: [{tb, so_bien_nhan?, trang_thai, gio_*?, cap_nhat_luc}]}, tối đa 500 TB/lần,
                                               chỉ đè bản cũ khi cap_nhat_luc mới hơn; trường lạ (tên/CCCD…) → 422, không ghi gì
GET    /api/v1/dia-ban/{id}/vbdlis/tien-do     quyền xem — tiến độ của một đợt (?dot=…&trang_thai=…), kèm đếm theo trạng thái
GET    /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat quyền xem — CSV đối chiếu tiến độ của một đợt (?dot=…&trang_thai=…):
                                               đúng cột trắng dia_ban_id/dot/tb/so_bien_nhan/trang_thai/gio_*/cap_nhat_luc/nguon,
                                               UTF-8 BOM + CRLF, ô nguy hiểm công thức được trung hòa; không cột dữ liệu cá nhân;
                                               tên file vbdlis-tien-do-<đợt>[-<trạng thái>]_<yyyy-mm-dd>_<HHmm>.csv (#1041)
POST   /api/v1/dia-ban                     admin — {ma, ten_tinh, ten_xa, ma_xa?} → 201; mã đã có → 409 da_co
PATCH  /api/v1/dia-ban/{id}                admin — {phien_ban, ten_tinh?, ten_xa?, ma_xa?}
GET    /api/v1/dia-ban/{id}/thon           quyền xem — thôn theo thứ tự
POST   /api/v1/dia-ban/{id}/thon           quyền sửa — {ten, thu_tu?, to_ban_do?, thon_cu?} → 201; tên trùng → 409 da_co
PATCH  /api/v1/thon/{id}                   quyền sửa — {phien_ban, ten?, thu_tu?, to_ban_do?, thon_cu?}
DELETE /api/v1/thon/{id}?phien_ban=…       quyền sửa — bản cũ còn trong nhật ký (`truoc`)"""

import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import vbdlis_cau_hinh as VBDLIS
from trung_tam.csdl import SESSION
from trung_tam.dau_tep import file_name_prefix
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import ALREADY_EXISTS, NOT_FOUND, ApiError
from trung_tam.vbdlis_xuat_du_lieu import write_csv
from trung_tam.xac_thuc import ADMIN, SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
VN_TZ = timezone(timedelta(hours=7))   # ngày/giờ trong tên file xuất theo giờ Việt Nam, không theo múi giờ máy chủ
LOCALITY_CODE_RE = r'^[a-z0-9_]+/[a-z0-9_]+$'            # như đường dẫn data/: bac_ninh/cam_ly
LOCALITY_COLUMNS = ('ma', 'ten_tinh', 'ten_xa', 'ma_xa')
VILLAGE_COLUMNS = ('ten', 'thu_tu', 'to_ban_do', 'thon_cu')


def ra_dia_ban(locality, so_thon=None):
    kq = {'id': locality.id, 'ma': locality.ma, 'ten_tinh': locality.ten_tinh, 'ten_xa': locality.ten_xa, 'ma_xa': locality.ma_xa, 'phien_ban': locality.phien_ban}
    return kq if so_thon is None else {**kq, 'so_thon': so_thon}


def ra_thon(t):
    return {'id': t.id, 'dia_ban_id': t.dia_ban_id, 'ten': t.ten, 'thu_tu': t.thu_tu, 'to_ban_do': t.to_ban_do,
            'thon_cu': t.thon_cu, 'phien_ban': t.phien_ban}


class DiaBanVao(BaseModel):
    ma: str = Field(pattern=LOCALITY_CODE_RE, max_length=120)
    ten_tinh: str = Field(min_length=1, max_length=200)
    ten_xa: str = Field(min_length=1, max_length=200)
    ma_xa: str | None = Field(default=None, pattern=r'^\d{5}$')


class DiaBanSua(BaseModel):
    phien_ban: int
    ten_tinh: str | None = Field(default=None, min_length=1, max_length=200)
    ten_xa: str | None = Field(default=None, min_length=1, max_length=200)
    ma_xa: str | None = Field(default=None, pattern=r'^\d{5}$')


class ThonVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    thu_tu: int = 0
    to_ban_do: list[str] = []
    thon_cu: dict[str, list[str]] = {}


class ThonSua(BaseModel):
    phien_ban: int
    ten: str | None = Field(default=None, min_length=1, max_length=200)
    thu_tu: int | None = None
    to_ban_do: list[str] | None = None
    thon_cu: dict[str, list[str]] | None = None


def _clean_sheet_numbers(values):
    """Số tờ: bỏ trống, bỏ 0 đầu, giữ thứ tự, không trùng (như config.normalize_sheet của data/)."""
    out = []
    for x in values:
        s = str(x).strip()
        s = (s.lstrip('0') or '0') if s.isdigit() else s
        if s and s not in out:
            out.append(s)
    return out


def _clean_village_values(values):
    if 'ten' in values:
        values['ten'] = re.sub(r'\s+', ' ', values['ten']).strip()
    if values.get('to_ban_do') is not None:
        values['to_ban_do'] = _clean_sheet_numbers(values['to_ban_do'])
    if values.get('thon_cu') is not None:
        values['thon_cu'] = {k.strip(): _clean_sheet_numbers(v) for k, v in values['thon_cu'].items() if k.strip()}
    return values


def _require_locality(session, id_):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    return locality


def _add_unique(session, record, duplicate_message):
    """Thêm trong savepoint: vi phạm ràng buộc duy nhất → 409 da_co, giao dịch của yêu cầu vẫn dùng tiếp được."""
    error_type = session.begin_nested()
    session.add(record)
    try:
        error_type.commit()
    except IntegrityError:
        error_type.rollback()
        raise ApiError(409, ALREADY_EXISTS, duplicate_message) from None
    session.refresh(record)
    return record


# ------------------------------------------------------------------------------------------------------------ địa bàn
@router.get('/dia-ban')
def danh_sach_dia_ban(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    so = select(M.Hamlet.dia_ban_id, func.count().label('n')).group_by(M.Hamlet.dia_ban_id).subquery()
    cau = (select(M.Locality, func.coalesce(so.c.n, 0)).outerjoin(so, so.c.dia_ban_id == M.Locality.id)
           .where(M.Locality.cat_luc.is_(None)).order_by(M.Locality.ma))          # địa bàn đã cất (trang Quản trị, mục Xã / phường): không hiện
    if not user.is_admin:
        cau = cau.where(M.Locality.id.in_(select(M.LocalityPermission.dia_ban_id).where(M.LocalityPermission.nguoi_dung_id == user.user.id)))
    hang = session.execute(cau).all()
    from trung_tam.routers.quan_tri_dia_ban import cap_dia_ban          # chữ cấp cho ô Địa bàn làm việc của bản web (17/11/2026)
    cap = cap_dia_ban(session, [locality for locality, _ in hang])
    return [{**ra_dia_ban(locality, n), **cap.get(locality.id, {})} for locality, n in hang]


@router.post('/dia-ban')
def them_dia_ban(payload: DiaBanVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    locality = _add_unique(session, M.Locality(**payload.model_dump()), 'Mã địa bàn này đã có.')
    nhat_ky.write(session, user, 'them', 'dia_ban', locality.id, after=nhat_ky.snapshot(locality, LOCALITY_COLUMNS), locality_id=locality.id)
    dong_bo.emit(session, 'them', 'dia_ban', locality.id, locality.id, ra_dia_ban(locality))
    return dong_bo.reply(session, replay, 201, ra_dia_ban(locality))


@router.patch('/dia-ban/{id_}')
def sua_dia_ban(id_: int, payload: DiaBanSua, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    truoc = nhat_ky.snapshot(_require_locality(session, id_), LOCALITY_COLUMNS)
    locality = dong_bo.update_record(session, M.Locality, id_, payload.phien_ban, payload.model_dump(exclude={'phien_ban'}, exclude_unset=True), ra_dia_ban)
    nhat_ky.write(session, user, 'sua', 'dia_ban', locality.id, before=truoc, after=nhat_ky.snapshot(locality, LOCALITY_COLUMNS), locality_id=locality.id)
    dong_bo.emit(session, 'sua', 'dia_ban', locality.id, locality.id, ra_dia_ban(locality))
    return dong_bo.reply(session, replay, 200, ra_dia_ban(locality))


# ------------------------------------------------------------------------------------------------------------ VBDLIS
@router.get('/dia-ban/{id_}/vbdlis/cau-hinh')
def cau_hinh_vbdlis(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Cấu hình VBDLIS của địa bàn (GĐ C, 07/12/2026): đọc từ cột `dia_ban.cau_hinh_vbdlis` — quản trị viên + người có
    quyền xem ở địa bàn. Extension (Giai đoạn 3) và exporter (Giai đoạn 2) đọc đúng cấu hình này, không hard-code xã."""
    locality = _require_locality(session, id_)
    check_permission(session, user, locality.id, 'xem')
    return VBDLIS.config_out(locality)


class VbdlisTienDoVao(BaseModel):
    """Một TB trong lượt đẩy tiến độ: CHỈ số TB / số biên nhận / trạng thái / giờ (Giai đoạn 4). `extra='forbid'` chặn
    trường lạ — tên, CCCD, địa chỉ hay lý do tự do gửi kèm đều 422, không lọt lên máy chủ."""

    model_config = {'extra': 'forbid'}
    tb: str = Field(pattern=r'^\d{1,12}$')
    so_bien_nhan: str | None = Field(default=None, pattern=r'^[A-Za-z0-9._-]{1,64}$')
    trang_thai: Literal['chua', 'tn', 'xong', 'hoan']
    gio_tiep_nhan: datetime | None = None
    gio_nhap_don: datetime | None = None
    gio_chuyen_ld: datetime | None = None
    gio_tra: datetime | None = None
    cap_nhat_luc: datetime

    @field_validator('gio_tiep_nhan', 'gio_nhap_don', 'gio_chuyen_ld', 'gio_tra', 'cap_nhat_luc')
    @classmethod
    def _phai_co_mui_gio(cls, v):
        if v is not None and v.tzinfo is None:
            raise ValueError('giờ phải kèm múi giờ (ISO 8601 có offset)')
        return v


class VbdlisTienDoLo(BaseModel):
    model_config = {'extra': 'forbid'}
    dot: str = Field(pattern=r'^[A-Za-z0-9._-]{1,64}$')          # mã đợt, không phải chữ tự do (tránh tên người lọt vào)
    ban_ghi: list[VbdlisTienDoVao] = Field(min_length=1, max_length=500)


def _progress_payload(row):
    gio = lambda v: v.isoformat() if v is not None else None     # noqa: E731
    return {'tb': row.tb, 'so_bien_nhan': row.so_bien_nhan, 'trang_thai': row.trang_thai,
            'gio_tiep_nhan': gio(row.gio_tiep_nhan), 'gio_nhap_don': gio(row.gio_nhap_don),
            'gio_chuyen_ld': gio(row.gio_chuyen_ld), 'gio_tra': gio(row.gio_tra),
            'cap_nhat_luc': gio(row.cap_nhat_luc), 'nguon': row.nguon}


@router.post('/dia-ban/{id_}/vbdlis/tien-do')
def day_tien_do_vbdlis(id_: int, payload: VbdlisTienDoLo, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Đẩy tiến độ VBDLIS lên máy chủ (Giai đoạn 4 phần server): quyền sửa ở địa bàn (phiên đăng nhập hiện có — cách xác
    thực riêng cho extension trên máy thợ là gate Giai đoạn 3, chưa chốt, không tự tạo cơ chế mới ở đây). Chỉ ghi đè khi
    `cap_nhat_luc` mới hơn bản đang giữ: đẩy lại cùng file / file cũ hơn không trùng, không kéo lùi. TB trùng trong cùng
    một lượt: bản mới nhất thắng."""
    check_permission(session, user, _require_locality(session, id_).id, 'sua')
    moi_nhat = {}
    for b in payload.ban_ghi:
        if b.tb not in moi_nhat or b.cap_nhat_luc > moi_nhat[b.tb].cap_nhat_luc:
            moi_nhat[b.tb] = b
    cu = {r.tb: r for r in session.execute(select(M.VbdlisProgress).where(
        M.VbdlisProgress.dia_ban_id == id_, M.VbdlisProgress.dot == payload.dot,
        M.VbdlisProgress.tb.in_(moi_nhat))).scalars()}
    ghi = bo_qua = 0
    for tb, b in moi_nhat.items():
        r = cu.get(tb)
        if r is not None and b.cap_nhat_luc <= r.cap_nhat_luc:
            bo_qua += 1
            continue
        gia_tri = b.model_dump()
        if r is None:
            session.add(M.VbdlisProgress(dia_ban_id=id_, dot=payload.dot, nguon='extension', **gia_tri))
        else:
            for khoa, v in gia_tri.items():
                setattr(r, khoa, v)
        ghi += 1
    session.flush()
    if ghi:      # nhật ký kiểm toán trong cùng giao dịch: chỉ mã đợt + số TB ghi/bỏ qua, không dữ liệu cá nhân
        nhat_ky.write(session, user, 'day_len', 'vbdlis_tien_do', payload.dot,
                    after={'dot': payload.dot, 'ghi': ghi, 'bo_qua': bo_qua}, locality_id=id_)
    return {'ok': True, 'dia_ban_id': id_, 'dot': payload.dot, 'ghi': ghi, 'bo_qua': bo_qua}


def _vbdlis_progress_rows(session, id_, batch, status):
    query = select(M.VbdlisProgress).where(M.VbdlisProgress.dia_ban_id == id_, M.VbdlisProgress.dot == batch)
    if status is not None:
        query = query.where(M.VbdlisProgress.trang_thai == status)
    # số TB: xếp theo số, không theo chữ ('10' sau '2') — JSON và CSV cùng thứ tự để đối chiếu từng dòng
    return sorted(session.execute(query).scalars(), key=lambda r: int(r.tb))


@router.get('/dia-ban/{id_}/vbdlis/tien-do')
def xem_tien_do_vbdlis(id_: int, dot: str, trang_thai: Literal['chua', 'tn', 'xong', 'hoan'] | None = None,
                       user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Tiến độ VBDLIS của một đợt (quyền xem): danh sách TB theo số TB + đếm ○/◐/✓/⏸ của cả đợt (đếm không theo bộ lọc)."""
    check_permission(session, user, _require_locality(session, id_).id, 'xem')
    dem = {tt: 0 for tt in M.STATUS_VBDLIS_PROGRESS}
    for tt, n in session.execute(select(M.VbdlisProgress.trang_thai, func.count()).where(
            M.VbdlisProgress.dia_ban_id == id_, M.VbdlisProgress.dot == dot)
            .group_by(M.VbdlisProgress.trang_thai)).all():
        dem[tt] = n
    hang = _vbdlis_progress_rows(session, id_, dot, trang_thai)
    return {'dia_ban_id': id_, 'dot': dot, 'dem': dem, 'ban_ghi': [_progress_payload(r) for r in hang]}


# Cột trắng của CSV đối chiếu: đúng trường của GET tien-do + khóa địa bàn/đợt để ghép file nhiều đợt.
# TUYỆT ĐỐI không thêm tên/CCCD/địa chỉ/ly_do_tam_hoan/can_xem — bảng vbdlis_tien_do không có các cột đó.
VBDLIS_PROGRESS_CSV_COLUMNS = [(k, k) for k in ('dia_ban_id', 'dot', 'tb', 'so_bien_nhan', 'trang_thai',
                                           'gio_tiep_nhan', 'gio_nhap_don', 'gio_chuyen_ld', 'gio_tra',
                                           'cap_nhat_luc', 'nguon')]


@router.get('/dia-ban/{id_}/vbdlis/tien-do/xuat')
def xuat_csv_tien_do_vbdlis(id_: int, dot: str = Query(pattern=r'^[A-Za-z0-9._-]{1,64}$'),
                            trang_thai: Literal['chua', 'tn', 'xong', 'hoan'] | None = None,
                            user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """CSV đối chiếu tiến độ VBDLIS của một đợt (#1080, quyền xem như GET tien-do): cùng bộ lọc đợt/trạng thái,
    cùng thứ tự số TB, tiêu đề là tên trường của API để đối chiếu máy–máy. `dot` giữ đúng khuôn mã đợt của POST
    (chữ tự do → 422) nên tên file tải về không chứa ký tự lạ. Nội dung qua `viet_csv` dùng chung của exporter
    VBDLIS: UTF-8 BOM (Excel Windows đọc đúng tiếng Việt), CRLF, quote ô chứa dấu phẩy/nháy/xuống dòng và trung
    hòa ô bắt đầu bằng `= + - @` (chống chạy công thức khi mở bằng Excel). Đợt chưa có TB nào → file chỉ có
    dòng tiêu đề. Tên file kèm ngày/giờ ISO cuối tên theo quy ước file máy đọc (#1041,
    docs/quy-uoc-ten-file.md) để không lẫn bản cũ trong thư mục Downloads. Bản Rust ở
    `tuyen_ghi/vbdlis_tien_do.rs` (24/12/2026), chỉ bật bằng dòng đích danh trong file công tắc
    (`CHI_DICH_DANH`) — chưa bật gì trên production."""
    check_permission(session, user, _require_locality(session, id_).id, 'xem')
    hang = [{'dia_ban_id': id_, 'dot': dot, **{k: (v if v is not None else '') for k, v in _progress_payload(r).items()}}
            for r in _vbdlis_progress_rows(session, id_, dot, trang_thai)]
    ten = (f'vbdlis-tien-do-{dot}' + (f'-{trang_thai}' if trang_thai else '')
           + f"_{datetime.now(VN_TZ):%Y-%m-%d_%H%M}.csv")   # ngày ISO cuối tên (#1041)
    return Response(write_csv(hang, VBDLIS_PROGRESS_CSV_COLUMNS), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': file_name_prefix(ten),  # RFC 5987 filename* (#1033), như mọi tuyến tải tệp
                             'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


# ------------------------------------------------------------------------------------------------------------ thôn
@router.get('/dia-ban/{id_}/thon')
def danh_sach_thon(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    check_permission(session, user, _require_locality(session, id_).id, 'xem')
    return [ra_thon(t) for t in session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == id_)
                                              .order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars()]


@router.post('/dia-ban/{id_}/thon')
def them_thon(id_: int, payload: ThonVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    check_permission(session, user, _require_locality(session, id_).id, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    t = _add_unique(session, M.Hamlet(dia_ban_id=id_, **_clean_village_values(payload.model_dump())), 'Địa bàn đã có thôn / TDP cùng tên.')
    nhat_ky.write(session, user, 'them', 'thon', t.id, after=nhat_ky.snapshot(t, VILLAGE_COLUMNS), locality_id=id_)
    dong_bo.emit(session, 'them', 'thon', t.id, id_, ra_thon(t))
    return dong_bo.reply(session, replay, 201, ra_thon(t))


def _require_village(session, id_):
    village = session.get(M.Hamlet, id_)
    if village is None:
        raise ApiError(404, NOT_FOUND, 'Không có thôn / TDP này (có thể đã bị xóa).')
    return village


@router.patch('/thon/{id_}')
def sua_thon(id_: int, payload: ThonSua, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    cu_thon = _require_village(session, id_)
    check_permission(session, user, cu_thon.dia_ban_id, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    truoc = nhat_ky.snapshot(cu_thon, VILLAGE_COLUMNS)
    thay = _clean_village_values(payload.model_dump(exclude={'phien_ban'}, exclude_unset=True))
    try:
        with session.begin_nested():
            t = dong_bo.update_record(session, M.Hamlet, id_, payload.phien_ban, thay, ra_thon)
    except IntegrityError:
        raise ApiError(409, ALREADY_EXISTS, 'Địa bàn đã có thôn / TDP cùng tên.') from None
    nhat_ky.write(session, user, 'sua', 'thon', t.id, before=truoc, after=nhat_ky.snapshot(t, VILLAGE_COLUMNS), locality_id=t.dia_ban_id)
    dong_bo.emit(session, 'sua', 'thon', t.id, t.dia_ban_id, ra_thon(t))
    return dong_bo.reply(session, replay, 200, ra_thon(t))


@router.delete('/thon/{id_}')
def xoa_thon(id_: int, phien_ban: int, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    cu_thon = _require_village(session, id_)
    check_permission(session, user, cu_thon.dia_ban_id, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    t = dong_bo.delete_record(session, M.Hamlet, id_, phien_ban, ra_thon)
    nhat_ky.write(session, user, 'xoa', 'thon', id_, before=nhat_ky.snapshot(t, VILLAGE_COLUMNS), locality_id=t.dia_ban_id)
    dong_bo.emit(session, 'xoa', 'thon', id_, t.dia_ban_id, {'id': id_})
    return dong_bo.reply(session, replay, 200, {'ok': True, 'id': id_})
