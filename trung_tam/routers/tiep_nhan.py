"""Tiếp nhận hồ sơ quét (GĐ6, trung_tam/tiep_nhan.py) — điện thoại Bá Nin Quét và trang Tiếp nhận của app gọi.

GET    /api/v1/dia-ban/{id}/tiep-nhan?ngay=yyyy-mm-dd|hom-nay&cua_toi=1&nguoi=   quyền xem — hồ sơ của ngày + kiểm lô + các ngày có hồ sơ;
                                                  xem_tat_ca (luôn true) + nguoi_lam [{id, ten, so}], mỗi hồ sơ kèm nguoi_lam
GET    /api/v1/dia-ban/{id}/tiep-nhan/tim?tu=&nguoi=                     quyền xem — tìm theo mã trên mọi ngày
POST   /api/v1/dia-ban/{id}/tiep-nhan             quyền sửa — {thon} → 201 hồ sơ mới (Đang chụp)
POST   /api/v1/dia-ban/{id}/tiep-nhan/chuyen      quyền sửa — {ngay, ca_chua_kiem?, ids?, nguoi?} → kết quả từng hồ sơ + việc OCR đã xếp
GET    /api/v1/dia-ban/{id}/tiep-nhan/bo-sung     quyền xem — hồ sơ hôm nay chưa chuyển của mọi điện thoại (Chụp bổ sung)
GET    /api/v1/tiep-nhan/{id}                     quyền xem — một hồ sơ (+ kiểm)
POST   /api/v1/tiep-nhan/{id}/trang               quyền sửa — multipart anh (JPEG/PNG), loai GCN|GT, op?, thay?, may_tinh? → {trang, rev,
                                                  da_co} (may_tinh=true: trang Tiếp nhận thay / thêm trang bằng file — nhận cả hồ sơ đã
                                                  Hoàn tất chưa chuyển)
DELETE /api/v1/tiep-nhan/{id}/trang/{trang_id}    quyền sửa → {rev}
POST   /api/v1/tiep-nhan/{id}/trang/{trang_id}/xoay  quyền sửa — {do: 90|-90|180, rev?}
POST   /api/v1/tiep-nhan/{id}/trang/{trang_id}/sua   quyền sửa — {viec: doi_loai | len | xuong, rev?} (GCN ↔ GT, dời trong nhóm)
POST   /api/v1/tiep-nhan/{id}/trang/{trang_id}/nan   quyền sửa — {goc: [[x, y] × 4] 0–1 trên ảnh đang hiện | null, rev?} (Chỉnh 4 góc)
POST   /api/v1/tiep-nhan/{id}/trang/{trang_id}/doc-vung  quyền xem — {vung: [x0, y0, x1, y1]} → {ma, ung_vien} (RapidOCR trong vùng khoanh)
POST   /api/v1/tiep-nhan/{id}/doi-nhom            quyền sửa — {rev?}: mọi trang GCN thành GT và ngược lại
POST   /api/v1/tiep-nhan/{id}/thu-hoi             quyền sửa + người gửi / quản trị viên — {rev?}: hồ sơ Đã chuyển (kể cả đã OCR) về Chờ chuyển
GET    /api/v1/tiep-nhan/{id}/trang/{trang_id}/anh?canh=&nan=   quyền xem — JPEG đã nắn + xoay (canh: thu nhỏ 160–2000; nan=false: khung
                                                  Chỉnh 4 góc, chỉ xoay); lượt xem vào nhật ký `xem_giay_to` (gộp theo người + hồ sơ +
                                                  GCN / GT + giờ — nhat_ky.ghi_xem)
POST   /api/v1/dia-ban/{id}/tiep-nhan/don-anh     quyền sửa — {truoc_ngay?} (mặc định cách hôm nay 30 ngày): dọn ảnh trang của hồ sơ đã
                                                  chuyển / đã hủy nhận trước ngày đó — PDF đã ghép + kết quả OCR giữ nguyên

Trang GCN 1 (bìa) đổi hình mà mã chưa do người / điện thoại đặt → yêu cầu xếp việc `doc_bia` vào hàng việc (tiep_nhan.hen_doc_bia, mỗi
hồ sơ một việc mở) và máy làm việc của máy chủ đọc mã từ bìa bằng RapidOCR (tiep_nhan.lam_doc_bia — KT-5, 28/11/2026: tiến trình API
khởi động lại giữa chừng không mất lượt đọc) — mã đọc chắc thì đặt (ma_nguon 'rapidocr'), không chắc thì cần kiểm; mọi lần đều ghi
ma_goi_y / ma_ung_vien.
PUT    /api/v1/tiep-nhan/{id}/ma                  quyền sửa — {ma, rev?, boi?} (boi: dien_thoai | tay)
PUT    /api/v1/tiep-nhan/{id}/thon                quyền sửa — {thon, rev?}
POST   /api/v1/tiep-nhan/{id}/hoan-tat            quyền sửa — {rev?} (không bắt buộc từ 20/11/2026 — giữ cho app cũ)
POST   /api/v1/tiep-nhan/{id}/mo-lai              quyền sửa — {rev?}
GET    /api/v1/tiep-nhan/{id}/nguon-gt            quyền xem — hồ sơ cùng ngày có GT (Dùng GT của hồ sơ khác)
POST   /api/v1/tiep-nhan/{id}/gt-tu/{nguon_id}    quyền sửa — {rev?}: chép trang GT của hồ sơ nguồn (cùng tệp trong kho)
DELETE /api/v1/tiep-nhan/{id}                     quyền sửa + người gửi / quản trị viên — hủy (hồ sơ đã chuyển → 409)
GET    /api/v1/tiep-nhan/{id}/lich-su             quyền xem — {thao_tac: [{luot, luc, ai, tu_dong, viec: [{hanh_dong, ten, chi_tiet}],
                                                  da_hoan_tac, hoan_tac_duoc}], hoan_tac: {luot, ten} | null, ly_do} (CN-11,
                                                  trung_tam/tiep_nhan_hoan_tac.py)
POST   /api/v1/tiep-nhan/{id}/hoan-tac            quyền sửa — {luot, rev?}: trả hồ sơ về trước thao tác gần nhất (lượt `hoan_tac.luot` của
                                                  /lich-su); có thao tác mới hơn → 409 da_co_thao_tac_moi; không hoàn tác được (đã chuyển,
                                                  Thu hồi, Chuyển…) → 409 khong_hoan_tac_duoc; đổi tiếp sau đó → 409 da_doi_sau; hoàn tác
                                                  lần Hủy như Hủy: chỉ người gửi + quản trị viên

Cùng địa bàn xem và sửa hồ sơ của nhau (24/11/2026 — trước đó, từ 19/11/2026, hồ sơ của ai người đó thấy; tiep_nhan.thay_duoc): ai có
quyền ở địa bàn thấy / sửa / chụp bổ sung / lấy GT / chuyển mọi hồ sơ của địa bàn, mỗi hồ sơ kèm `nguoi_lam` (người gửi); danh sách /
tìm / chuyển nhận `nguoi=<id>` để lọc theo một người, `cua_toi=1` (trang điện thoại) chỉ hồ sơ của chính mình. Hủy, Thu hồi (cả lần
điện thoại tự thu hồi khi thêm / xóa trang hồ sơ đã chuyển) và Dọn ảnh cũ vẫn chỉ người gửi + quản trị viên (tiep_nhan.xoa_duoc —
hồ sơ người khác → 403 khong_du_quyen; dọn ảnh bỏ qua hồ sơ người khác). Người khác địa bàn: 403 / 404 như cũ. Nhật ký ghi người sửa.

Tuyến JSON ghi nhận Idempotency-Key (mục 5c của docs/may-chu-trung-tam.md); tuyến gửi trang chống trùng bằng `op` (điện thoại gửi lại
cùng op sau khi mất mạng → trả trang đã nhận, `da_co: true`). `rev` gửi kèm mà lệch → 409 du_lieu_doi kèm `hien_tai`. Mọi thay đổi có
nhật ký + sự kiện `tn_ho_so` (trang Tiếp nhận tự cập nhật qua /api/v1/su-kien)."""

from datetime import date
from typing import Literal

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import dong_bo
from trung_tam import viec as VIEC
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import tai_len as TL
from trung_tam import tiep_nhan as TN
from trung_tam import tiep_nhan_hoan_tac as HT
from trung_tam.csdl import SESSION, release
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.kho_tep import NoFile
from trung_tam.loi import INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.routers.don_dkdd import ten_nguoi
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
MAX_IMAGE_BYTES = 25 * 1024 * 1024                    # một ảnh điện thoại gửi (trước chuẩn hóa)


class TaoVao(BaseModel):
    thon: str = Field(min_length=1, max_length=200)


class RevVao(BaseModel):
    rev: int | None = None


class MaVao(RevVao):
    ma: str = Field(min_length=1, max_length=60)
    boi: Literal['dien_thoai', 'tay'] = 'dien_thoai'


class ThonVao(RevVao):
    thon: str = Field(min_length=1, max_length=200)


class XoayVao(RevVao):
    do: Literal[90, -90, 180]


class SuaTrangVao(RevVao):
    viec: Literal['doi_loai', 'len', 'xuong']


class NanVao(RevVao):
    goc: list[list[float]] | None = Field(None, max_length=4)


class VungVao(BaseModel):
    vung: list[float] = Field(min_length=4, max_length=4)


class HoanTacVao(RevVao):
    luot: str = Field(min_length=1, max_length=60)


class DonAnhVao(BaseModel):
    truoc_ngay: date | None = None


class ChuyenVao(BaseModel):
    ngay: date
    ca_chua_kiem: bool = False
    ids: list[int] | None = Field(default=None, max_length=2000)
    nguoi: int | None = None


def _file_store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được ảnh — báo quản trị viên.')
    return store


def _require_locality(session, user, id_, permission):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, permission)


PHONE_SCOPE_MESSAGE = 'Điện thoại ghép bằng mã chỉ mở được hồ sơ của mình hoặc hồ sơ hôm nay — hồ sơ khác xem trên máy tính.'


def _require_phone_scope(user, record):
    """Phiên điện thoại (BM-5): hồ sơ ngoài TN.thay_duoc → 403 (cửa Rust nhường Python mọi tuyến Tiếp nhận của phiên điện thoại)."""
    if not TN.visible(user, record):
        raise ApiError(403, INSUFFICIENT_PERMISSION, PHONE_SCOPE_MESSAGE)


def _require_record(session, user, id_, permission, lock=False):
    record = TN.read(session, id_, key=lock)
    check_permission(session, user, record.dia_ban_id, permission)
    _require_phone_scope(user, record)
    return record


def _author_names(session, records):
    """{id người: tên hiện} của những người đã gửi các hồ sơ này — mỗi hồ sơ kèm `nguoi_lam` (như _nguoi_lam của đơn ĐKĐĐ)."""
    ids = {h.nguoi_dung_id for h in records} - {None}
    return {nd.id: ten_nguoi(nd) for nd in session.execute(select(M.User).where(M.User.id.in_(ids))).scalars()} if ids else {}


def _record_payload(record, pages, user, checks=None, names=None):
    kq = TN.dossier_out(record, pages, user, checks)
    kq['dang_nhan'] = TN.receiving(record, pages)
    if names is not None:
        kq['nguoi_lam'] = names.get(record.nguoi_dung_id, '')
    return kq


def _record_json(session, record, user=None, with_checks=True):
    trang = TN.pages(session, [record.id])[record.id]
    k = None
    if with_checks and TN.not_transferred(record):
        # theo id như danh sách trong ngày (TN.ho_so_ngay) và bản Rust: hồ sơ trùng mã được nêu là hồ sơ id nhỏ nhất, không theo vị trí
        # dòng trong bảng (01/12/2026 — trước đó không ORDER BY, hai bản nêu hai hồ sơ khác nhau sau khi bảng bị ghi xóa nhiều)
        cung = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == record.dia_ban_id, M.IntakeDossier.ngay == record.ngay)
                             .order_by(M.IntakeDossier.id)).scalars().all()
        k = TN.check_date(cung, TN.pages(session, [x.id for x in cung])).get(record.id, [])
    return _record_payload(record, trang, user, k, _author_names(session, [record]) if user is not None else None)


def _update_record(session, user, id_, replay, action, rev=None, background=None, request=None):
    """Mẫu tuyến ghi một hồ sơ: quyền sửa → khóa lặp → khóa hàng → kiểm rev → việc → trả hồ sơ mới. bg + request: việc trả True (bìa
    đổi hình) thì hẹn máy chủ đọc lại mã từ bìa sau khi ghi."""
    record = TN.read(session, id_)
    check_permission(session, user, record.dia_ban_id, 'sua')
    _require_phone_scope(user, record)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    record = TN.read(session, id_, key=True)
    TN.check_rev(record, rev, lambda x: _record_json(session, x, user, with_checks=False))
    if action(record) is True and background is not None:
        _schedule_cover_read(request, background, session, record)
    return dong_bo.reply(session, replay, 200, _record_json(session, record, user))


def _schedule_id_card(request, background, record, page, session=None):
    """Trang GT vừa nhận: dò thẻ / làm rõ / xoay chạy nền sau khi trả lời (TN.xu_ly_gt_nen) — điện thoại không phải chờ.
    TRUNG_TAM_NEN_HANG_VIEC=1 (viec.nen_qua_hang): một việc trong hàng việc, xếp trong giao dịch `phien` của yêu cầu (TN.hen_gt)."""
    if session is not None and VIEC.background_via_queue():
        TN.schedule_gt(session, record, page)
        return
    background.add_task(TN.process_gt_background, request.app.state.session_factory, request.app.state.file_store, record.id, page.id)


def _schedule_cover_read(request, background, session, record):
    """Xếp việc đọc mã bìa vào hàng việc trong giao dịch của yêu cầu (TN.hen_doc_bia — máy làm việc của máy chủ đọc; `bg` giữ cho chữ
    ký cũ). app.state.doc_ma_bia = False (test không cần RapidOCR) thì không xếp."""
    kho = request.app.state.file_store
    if kho is not None and getattr(request.app.state, 'read_cover_code', True) and TN.need_read_cover(session, record):
        TN.schedule_read_cover(session, record)


# ------------------------------------------------------------------------------------------------------------ danh sách
@router.get('/dia-ban/{id_}/tiep-nhan')
def danh_sach(id_: int, ngay: str = Query('hom-nay', max_length=10), cua_toi: bool = False, nguoi: int | None = None,
              user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    cua_toi = cua_toi or user.phone_only          # phiên điện thoại: chỉ hồ sơ của chính mình (BM-5)
    hom_nay = TN.today()
    try:
        ngay_d = hom_nay if ngay == 'hom-nay' else date.fromisoformat(ngay)
    except ValueError:
        raise ApiError(422, INVALID_DATA, 'Ngày phải dạng yyyy-mm-dd.', truong='ngay') from None
    su_kien_id = dong_bo.latest_event_id(session)
    cac, trang_cua = TN.dossier_date(session, id_, ngay_d)
    kiem = TN.check_date(cac, trang_cua)
    _, _, _, KT, KL = TN.error()
    thay = [h for h in cac if TN.visible(user, h, nguoi) and (not cua_toi or h.nguoi_dung_id == user.user.id)]
    ten = _author_names(session, thay)
    ds = [_record_payload(h, trang_cua[h.id], user, kiem.get(h.id) if TN.not_transferred(h) else None, ten) for h in thay]
    ngay_so = session.execute(TN.filter_user(select(M.IntakeDossier.ngay, func.count()).where(M.IntakeDossier.dia_ban_id == id_, M.IntakeDossier.trang_thai != 'huy'),
                                         user, nguoi).group_by(M.IntakeDossier.ngay).order_by(M.IntakeDossier.ngay.desc())).all()
    cac_ngay = [{'ngay': n.isoformat(), 'so': s} for n, s in ngay_so]
    if hom_nay.isoformat() not in {x['ngay'] for x in cac_ngay}:
        cac_ngay.insert(0, {'ngay': hom_nay.isoformat(), 'so': 0})
    cho = [h for h in ds if h['trang_thai'] in TN.WAIT or h['trang_thai'] == 'dang_chup' and not h['dang_nhan']]
    # ô Người làm (như trang Nhập đơn): mọi người có hồ sơ (chưa hủy) ở địa bàn, kèm số hồ sơ của ngày đang xem
    so_ngay = {}
    for h in cac:
        if h.trang_thai != 'huy':
            so_ngay[h.nguoi_dung_id] = so_ngay.get(h.nguoi_dung_id, 0) + 1
    cac_nguoi = session.execute(select(M.User).where(M.User.id.in_(
        select(M.IntakeDossier.nguoi_dung_id).where(M.IntakeDossier.dia_ban_id == id_, M.IntakeDossier.trang_thai != 'huy')))).scalars().all()
    nguoi_lam = sorted(({'id': nd.id, 'ten': ten_nguoi(nd), 'so': so_ngay.get(nd.id, 0)} for nd in cac_nguoi),
                       key=lambda x: (x['ten'].lower(), x['id']))
    return {'hom_nay': hom_nay.isoformat(), 'ngay': ngay_d.isoformat(), 'cac_ngay': cac_ngay, 'ho_so': TN.sort(ds),
            'xem_tat_ca': True, 'nguoi_lam': nguoi_lam,
            'kiem': KL.total({h.id: kiem.get(h.id, []) for h in thay if TN.not_transferred(h)}),
            'chuyen_ngay': sum(1 for h in cho if KL.convert_can(kiem.get(h['id'], []), False)),
            'chuyen_khi_tich': sum(1 for h in cho if KL.convert_can(kiem.get(h['id'], []), True)),
            'tong': {'ho_so': sum(1 for h in ds if h['trang_thai'] != 'huy'),
                     'trang': sum(len(h['trang']) for h in ds if h['trang_thai'] != 'huy'),
                     'dang_chup': sum(1 for h in ds if h['dang_nhan'])},
            'thon': list(session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == id_).order_by(M.Hamlet.thu_tu, M.Hamlet.ten)).scalars()),
            'su_kien_id': su_kien_id}


@router.get('/dia-ban/{id_}/tiep-nhan/tim')
def tim(id_: int, tu: str = Query(min_length=1, max_length=60), nguoi: int | None = None, user: CurrentUser = SIGN_IN,
        session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    chu = ''.join(tu.split()).upper()
    cac = session.execute(TN.filter_user(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == id_, M.IntakeDossier.ma.is_not(None),
                                                            func.upper(func.replace(M.IntakeDossier.ma, ' ', '')).contains(chu)), user, nguoi)
                        .order_by(M.IntakeDossier.ngay.desc(), M.IntakeDossier.id.desc()).limit(100)).scalars().all()
    trang_cua = TN.pages(session, [h.id for h in cac])
    ten = _author_names(session, cac)
    return {'ho_so': [_record_payload(h, trang_cua[h.id], user, names=ten) for h in cac]}


@router.get('/dia-ban/{id_}/tiep-nhan/bo-sung')
def bo_sung(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    return {'ngay': TN.today().isoformat(), 'ho_so': TN.supplement(session, user, id_)}


# ------------------------------------------------------------------------------------------------------------ một hồ sơ
@router.post('/dia-ban/{id_}/tiep-nhan', status_code=201)
def tao(id_: int, payload: TaoVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, user, id_, 'sua')
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    h = TN.create(session, user, id_, ' '.join(payload.thon.split()))
    return dong_bo.reply(session, replay, 201, _record_json(session, h, user))


@router.get('/tiep-nhan/{id_}')
def mot(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _record_json(session, _require_record(session, user, id_, 'xem'), user)


class _PageForm(TL.Form):
    anh: UploadFile
    loai: Literal['GCN', 'GT']
    op: str | None = Field(None, min_length=8, max_length=80)
    thay: int | None = None
    may_tinh: bool = False


@router.post('/tiep-nhan/{id_}/trang')
async def gui_trang(id_: int, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Hồ sơ không có / không quyền sửa → 404 / 403 TRƯỚC khi nhận ảnh (BM-11, trung_tam/tai_len)."""
    store = _file_store(request)
    await run_in_threadpool(_require_record, session, user, id_, 'sua')
    await run_in_threadpool(release, session)                     # ảnh tới 25 MB từ điện thoại: không giữ kết nối CSDL trong lúc nhận
    async with TL.receive(request, _PageForm) as payload:
        return await run_in_threadpool(_receive_page, session, user, store, request, background, id_, payload)


def _receive_page(session, user, store, request, background, id_, payload):
    anh, loai, op, thay, may_tinh = payload.anh, payload.loai, payload.op, payload.thay, payload.may_tinh
    du_lieu = anh.file.read(MAX_IMAGE_BYTES + 1)
    if len(du_lieu) > MAX_IMAGE_BYTES:
        raise ApiError(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    record = _require_record(session, user, id_, 'sua', lock=True)
    page, da_co, doi_bia = TN.receive_page(session, store, user, record, loai, du_lieu, op, thay, computer=may_tinh)
    if loai == 'GT' and not da_co:
        _schedule_id_card(request, background, record, page, session)
    if doi_bia:
        _schedule_cover_read(request, background, session, record)
    if not da_co:                                  # sau cùng: BackgroundTasks chạy lần lượt — phần so không làm trễ dò GT / đọc bìa
        TN.schedule_receipt_ledger(background, request.app.state.session_factory, store, page, du_lieu)
    kq = {'trang': TN.page_out(page), 'rev': record.phien_ban, 'da_co': da_co}
    return {**kq, 'ho_so': _record_json(session, record, user)} if may_tinh else kq


@router.delete('/tiep-nhan/{id_}/trang/{trang_id}')
def xoa_trang(id_: int, trang_id: int, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    h = _require_record(session, user, id_, 'sua', lock=True)
    if TN.delete_page(session, user, h, trang_id):
        _schedule_cover_read(request, background, session, h)
    return {'rev': h.phien_ban, 'ho_so': _record_json(session, h, user)}


@router.post('/tiep-nhan/{id_}/trang/{trang_id}/xoay')
def xoay_trang(id_: int, trang_id: int, payload: XoayVao, user: CurrentUser = SIGN_IN, session: Session = SESSION,
               replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.rotate_page(session, user, h, trang_id, payload.do), payload.rev)


@router.post('/tiep-nhan/{id_}/trang/{trang_id}/sua')
def sua_trang(id_: int, trang_id: int, payload: SuaTrangVao, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN,
              session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.edit_page(session, user, h, trang_id, payload.viec), payload.rev, background, request)


@router.post('/tiep-nhan/{id_}/trang/{trang_id}/nan')
def nan_trang(id_: int, trang_id: int, payload: NanVao, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN,
              session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.straighten_page(session, user, h, trang_id, payload.goc), payload.rev, background, request)


@router.post('/tiep-nhan/{id_}/trang/{trang_id}/doc-vung')
def doc_vung(id_: int, trang_id: int, payload: VungVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    store = _file_store(request)
    return TN.read_area(store, session, _require_record(session, user, id_, 'xem'), trang_id, payload.vung)


@router.post('/tiep-nhan/{id_}/doi-nhom')
def doi_nhom(id_: int, payload: RevVao, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION,
             replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.change_group(session, user, h), payload.rev, background, request)


@router.post('/tiep-nhan/{id_}/thu-hoi')
def thu_hoi(id_: int, payload: RevVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.revoke(session, user, h), payload.rev)


@router.get('/tiep-nhan/{id_}/trang/{trang_id}/anh')
def anh_trang(id_: int, trang_id: int, request: Request, canh: int | None = Query(None, ge=160, le=2000), nan: bool = True,
              user: CurrentUser = SIGN_IN, session: Session = SESSION):
    store = _file_store(request)
    h = _require_record(session, user, id_, 'xem')
    t = session.get(M.IntakePage, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise ApiError(404, NOT_FOUND, 'Trang này không còn trong hồ sơ.')
    try:
        jpeg = TN.page_jpeg(store, session, t, canh, straighten=nan)
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Ảnh của trang này không còn trong kho tệp của máy chủ.') from None
    nhat_ky.write_view(session, user, 'tn_ho_so', h.id, f'Ảnh trang {t.loai}', h.dia_ban_id, h.ma)
    return Response(jpeg, media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})


@router.put('/tiep-nhan/{id_}/ma')
def dat_ma(id_: int, payload: MaVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.set_code(session, user, h, payload.ma, payload.boi), payload.rev)


@router.put('/tiep-nhan/{id_}/thon')
def doi_thon(id_: int, payload: ThonVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.change_hamlet(session, user, h, ' '.join(payload.thon.split())), payload.rev)


@router.post('/tiep-nhan/{id_}/hoan-tat')
def hoan_tat(id_: int, payload: RevVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.complete(session, user, h), payload.rev)


@router.post('/tiep-nhan/{id_}/mo-lai')
def mo_lai(id_: int, payload: RevVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.reopen(session, user, h), payload.rev)


@router.get('/tiep-nhan/{id_}/nguon-gt')
def nguon_gt(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return {'ho_so': TN.gt_source(session, user, _require_record(session, user, id_, 'xem'))}


@router.post('/tiep-nhan/{id_}/gt-tu/{nguon_id}')
def gt_tu(id_: int, nguon_id: int, payload: RevVao, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.copy_gt(session, user, h, nguon_id), payload.rev)


@router.delete('/tiep-nhan/{id_}')
def huy(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: TN.cancel(session, user, h))


@router.get('/tiep-nhan/{id_}/lich-su')
def lich_su_ho_so(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return HT.dossier_history(session, user, _require_record(session, user, id_, 'xem'))


@router.post('/tiep-nhan/{id_}/hoan-tac')
def hoan_tac(id_: int, payload: HoanTacVao, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION,
             replay: ReplayRequest = REPLAY_LOCK):
    return _update_record(session, user, id_, replay, lambda h: HT.undo(session, user, request.app.state.file_store, h, payload.luot), payload.rev, background, request)


# ------------------------------------------------------------------------------------------------------------ dọn ảnh cũ
@router.post('/dia-ban/{id_}/tiep-nhan/don-anh')
def don_anh(id_: int, payload: DonAnhVao, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION,
            replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, user, id_, 'sua')
    store = _file_store(request)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    truoc = payload.truoc_ngay or TN.today() - timedelta(days=TN.IMAGE_KEEP_DAYS)
    if truoc > TN.today():
        raise ApiError(422, INVALID_DATA, 'Chỉ dọn ảnh của những ngày đã qua.', truong='truoc_ngay')
    tom, xoa = TN.clean_image(session, user, id_, truoc)
    if VIEC.background_via_queue():                            # TRUNG_TAM_NEN_HANG_VIEC=1: máy làm việc xóa tệp (TN.lam_xoa_anh)
        TN.schedule_delete_image(session, id_, xoa)
    else:
        for sha in xoa:                                # dưới khóa theo sha256: ảnh cùng nội dung vừa gửi lại thì giữ (TN.xoa_tep_neu_bo)
            background.add_task(TN.delete_file_if_removed, request.app.state.session_factory, store, sha)
    return dong_bo.reply(session, replay, 200, tom)


# ------------------------------------------------------------------------------------------------------------ chuyển
@router.post('/dia-ban/{id_}/tiep-nhan/chuyen')
def chuyen(id_: int, payload: ChuyenVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION,
           replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, user, id_, 'sua')
    store = _file_store(request)
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    kq = TN.transfer(session, store, user, id_, payload.ngay, payload.ca_chua_kiem, set(payload.ids) if payload.ids is not None else None, payload.nguoi)
    if not kq['ket_qua']:
        raise ApiError(409, 'khong_co_ho_so', 'Không có hồ sơ nào chuyển được (hồ sơ lỗi / cần kiểm mã ở lại; hồ sơ vừa nhận ảnh trong '
                                            '2 phút chờ lượt sau).')
    return dong_bo.reply(session, replay, 200, kq)
