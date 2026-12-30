"""Trang Bản đồ trên máy chủ trung tâm (trung_tam/ban_do.py) — nhiều người cùng xem, tìm thửa, quy chủ. Bản đồ + Bước 1 do quản trị
viên đẩy lên bằng lệnh day_len (tuyến ghi ở routers/nhap.py). Trả cùng dạng với /api/ban-do/… của máy chủ giao diện trên máy
(ui/api/routers/ban_do.py) để trang Vue dùng chung một cách vẽ. `tdp` (to, nhieu-to, can-quy-chu, thua, quy-chu): Thôn / TDP đang chọn —
một trong tong-quan `tdp_ds`, '' = cả xã.

GET /api/v1/dia-ban/{id}/ban-do/tong-quan                        bộ + số tờ, danh sách tờ, cách xem 2 cấp, tờ của thôn, có Bước 1,
                                                                 TDP lọc được (tdp_ds), sua_duoc (quyền sửa: thẻ có tab Quy chủ)
GET /api/v1/dia-ban/{id}/ban-do/to?so_to=&bo_phu=&cach=          một tờ: lớp bộ chính ghép Bước 1 + quy chủ, lớp bộ so sánh
GET /api/v1/dia-ban/{id}/ban-do/nhieu-to?so_to=a,b,…&cach=&bo=   lớp tất cả tờ (thuộc tính gọn, tối đa 40 tờ mỗi lần; bo: bản của bộ đó)
GET /api/v1/dia-ban/{id}/ban-do/can-quy-chu?cach=                thửa Bước 1 cần quy chủ (cả xã)
GET /api/v1/dia-ban/{id}/ban-do/tim-chu?q=                       thửa Bước 1 có tên chủ khớp (không dấu cũng được)
GET /api/v1/dia-ban/{id}/ban-do/sheet-drive?tdp=                 file sheet TDP {tdp, ten_file, url, quyen, sua_duoc}: xem → /view, sửa/admin → /edit (#1675)
POST /api/v1/dia-ban/{id}/ban-do/dong-bo-sheet                   quyền sửa — {tdp, che_do: thu|ghi|tu_dong, ma_ke_hoach?}: tu_dong = kéo sửa trên sheet về CSDL rồi đẩy CSDL lên sheet (hai chiều, Python qua gateway)
GET /api/v1/dia-ban/{id}/ban-do/thua?so_to=&ma=&cach=&tdp=       tab Quy chủ của thẻ thửa (giá trị lúc mở thẻ)
PUT /api/v1/dia-ban/{id}/ban-do/quy-chu                          quyền sửa — {so_to, ma, gia_tri, goc, cach?, tdp?}: tự lưu ô đổi (mẫu tuyến
                                                                 ghi: Idempotency-Key, khóa theo thửa, nhật ký, sự kiện 'quy_chu')
PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don                   quyền sửa — như /quy-chu cho tab Tiến độ đơn: {so_to, ma, gia_tri, goc, cach?, tdp?}
PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don/hang-loat         quyền sửa — {ma: [...], trang_thai?, in_lai?}: đổi các thửa đã chọn
GET /api/v1/dia-ban/{id}/ban-do/dien-thoai?cach=&bo=             app Bá Nin Quét: cách xem có + danh sách tờ kèm phien_ban (mặc định tờ 2 cấp)
GET /api/v1/dia-ban/{id}/ban-do/dien-thoai/to?so_to=&cach=&bo=   app Bá Nin Quét: tờ kèm tọa độ VN-2000 + chủ đã ghép (tối đa 40 tờ)"""

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import ban_do as BDT
from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import NOT_FOUND, ApiError
from trung_tam import dong_bo_tdp, nhat_ky
from trung_tam.sheet_tdp import drive_sheet
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/ban-do')
TDP = Query('', max_length=200)


def _require_locality(session, user, id_):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    return locality


def _raw_json(content):
    """bytes JSON dựng sẵn (bản gọn đã đóng gói / GeoJSON lớn) — khỏi jsonable_encoder của FastAPI đi đệ quy từng tọa độ."""
    return Response(content, media_type='application/json')


@router.get('/tong-quan')
def tong_quan(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    out = BDT.overview(session, _require_locality(session, user, id_))
    try:                                                    # thẻ thửa có ô Quy chủ hay chỉ xem (quyền xem địa bàn)
        check_permission(session, user, id_, 'sua')
        out['sua_duoc'] = True
    except ApiError:
        out['sua_duoc'] = False
    return out


@router.get('/to')
def mot_to(id_: int, so_to: str = Query(..., max_length=30), bo_phu: str = Query('', max_length=60), cach: str = Query('', max_length=20),
           tdp: str = TDP, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _raw_json(BDT.one_sheet(session, _require_locality(session, user, id_), so_to, bo_phu, cach, tdp))


@router.get('/nhieu-to')
def nhieu_to(id_: int, so_to: str = Query(..., max_length=2000), cach: str = Query('', max_length=20), tdp: str = TDP,
             bo: str = Query('', max_length=60), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _raw_json(BDT.many_sheets(session, _require_locality(session, user, id_), so_to, cach, tdp, bo))


@router.get('/can-quy-chu')
def can_quy_chu(id_: int, cach: str = Query('', max_length=20), tdp: str = TDP, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _raw_json(BDT.need_owner_assignment(session, _require_locality(session, user, id_), cach, tdp))


@router.get('/tim-chu')
def tim_chu(id_: int, q: str = Query(..., max_length=100), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return BDT.find_owner(session, _require_locality(session, user, id_), q)


@router.get('/sheet-drive')
def sheet_drive_tdp(id_: int, tdp: str = TDP, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_)          # không quyền địa bàn → 403; quyền xem chỉ nhận link /view (#1675)
    try:
        check_permission(session, user, id_, 'sua')
        sua_duoc = True
    except ApiError:
        sua_duoc = False
    return drive_sheet(tdp, sua_duoc)


class DongBoSheetVao(BaseModel):
    tdp: str = Field(max_length=200)
    che_do: str = Field(max_length=10)          # 'thu' xem diff | 'ghi' ghi theo ma_ke_hoach | 'tu_dong' kéo về + đẩy lên
    ma_ke_hoach: str = Field('', max_length=100)


@router.post('/dong-bo-sheet')
def dong_bo_sheet(id_: int, payload: DongBoSheetVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Đồng bộ trạng thái đơn + quy chủ CSDL ↔ sheet TDP trên Drive (service account Editor 5 file). Tuyến Python qua
    gateway có chủ đích: ghi .xlsx giữ autoFilter/filter views bằng openpyxl, Rust chưa có tương đương.
    'thu' chỉ đọc + diff đẩy + ma_ke_hoach; 'ghi' kiểm lại md5/ma_ke_hoach rồi mới upload + lưu mốc;
    'tu_dong' (17/12/2026, realtime hai chiều): kéo sửa tay trên sheet về CSDL theo mốc (sheet đổi mà CSDL
    chưa đổi; Tên chủ chỉ đẩy, không kéo), rồi đẩy CSDL lên sheet (DB thắng khi cả hai cùng sửa) — web lưu xong / mở tab Tiến độ là gọi,
    không cần bấm Đẩy tay. Quyền sửa địa bàn (người sửa được trạng thái trên web thì đồng bộ được sheet)."""
    locality = _require_locality(session, user, id_)
    check_permission(session, user, id_, 'sua')
    tdp = payload.tdp.strip()

    def phia_csdl():
        out = {}
        for ma, g in session.execute(select(M.OwnerAssignmentEdit.ma_to_thua, M.OwnerAssignmentEdit.gia_tri)
                                   .where(M.OwnerAssignmentEdit.dia_ban_id == locality.id)):
            g = g or {}
            if (g.get('TDP') or '').strip() != tdp:
                continue
            o = {cot: str(g[cot]).strip() for cot in dong_bo_tdp.COLUMN_SYNC if cot in g and g[cot] is not None}
            if o:
                out[(tdp, ma)] = o
        return out

    try:
        if payload.che_do == 'thu':
            return dong_bo_tdp.try_push_drive(tdp, phia_csdl())
        if payload.che_do == 'tu_dong':
            dl = BDT.data(session, locality.id, '', cache=False)
            day_du = {ma: {cot: rec.get(cot, '') for cot in dong_bo_tdp.COLUMN_PULL}
                      for ma, rec in dl['gd1'].items() if (rec.get('TDP') or '').strip() == tdp}
            keo = dong_bo_tdp.pull_from_drive(tdp, day_du)
            ap = BDT.apply_pull_sheet(session, user, locality, tdp, keo['se_keo'])
            session.flush()
            thu = dong_bo_tdp.try_push_drive(tdp, phia_csdl())
            kq = dong_bo_tdp.write_push_drive(tdp, phia_csdl(), thu['ma_ke_hoach'])
            if not kq['da_ghi']:
                dong_bo_tdp.save_timestamp(tdp, keo['moc_de_xuat'])
            kq = {**kq, 'da_keo': ap['da_keo'], 'keo_bo_qua': ap['bo_qua'] + keo['bo_qua'],
                  'xung_dot_keo': keo['xung_dot'],
                  'cau': f"Kéo {len(ap['da_keo'])} thửa từ sheet về, đẩy {kq['da_ghi']} ô lên sheet"
                         + (f", {len(keo['xung_dot'])} ô xung đột giữ giá trị trên web" if keo['xung_dot'] else '')
                         + '.'}
        elif payload.che_do == 'ghi':
            kq = dong_bo_tdp.write_push_drive(tdp, phia_csdl(), payload.ma_ke_hoach)
        else:
            raise ApiError(422, 'du_lieu_sai', 'che_do phải là "thu", "ghi" hoặc "tu_dong".')
    except dong_bo_tdp.SyncError as e:
        raise ApiError(e.status, 'dong_bo_sheet', e.message) from None
    if kq.get('da_ghi') or kq.get('da_keo'):
        nhat_ky.write(session, user, 'sua', 'sheet_tdp_drive', tdp, locality_id=locality.id,
                    before={'md5': kq.get('md5_truoc')},
                    after={'md5': kq.get('md5_sau'), 'so_o': kq.get('da_ghi', 0),
                         'da_keo': kq.get('da_keo', []), 'sao_luu': kq.get('sao_luu')})
    return kq

@router.get('/thua')
def the_thua(id_: int, so_to: str = Query(..., max_length=30), ma: str = Query(..., max_length=80), cach: str = Query('', max_length=20),
             tdp: str = TDP, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return BDT.parcel_card(session, _require_locality(session, user, id_), so_to, ma, cach, tdp)


class QuyChuVao(BaseModel):
    so_to: str = Field(max_length=30)
    ma: str = Field(max_length=80)
    gia_tri: dict[str, str]                 # {'chu': …, 'ghi_chu': …} — ô đang có trên thẻ
    goc: dict[str, str]                     # giá trị các ô lúc mở thẻ
    cach: str = Field('', max_length=20)
    tdp: str = Field('', max_length=200)


@router.put('/quy-chu')
def quy_chu(id_: int, payload: QuyChuVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    locality = _require_locality(session, user, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    kq = BDT.save_owner_assignment(session, user, locality, payload.so_to, payload.ma, payload.gia_tri, payload.goc, payload.cach, payload.tdp)
    return dong_bo.reply(session, replay, 200, kq)


class TrangThaiDonVao(BaseModel):
    so_to: str = Field(max_length=30)
    ma: str = Field(max_length=80)
    gia_tri: dict[str, str]                 # {'trang_thai': …, 'in_lai': …, 'ghi_chu_don': …} — ô tab Tiến độ đơn
    goc: dict[str, str]                     # giá trị các ô lúc mở thẻ
    cach: str = Field('', max_length=20)
    tdp: str = Field('', max_length=200)


@router.put('/trang-thai-don')
def trang_thai_don(id_: int, payload: TrangThaiDonVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    locality = _require_locality(session, user, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    kq = BDT.save_form_status(session, user, locality, payload.so_to, payload.ma, payload.gia_tri, payload.goc, payload.cach, payload.tdp)
    return dong_bo.reply(session, replay, 200, kq)


class TrangThaiDonHangLoatVao(BaseModel):
    ma: list[str]                           # mã tờ-thửa đã chọn, tối đa BDT.HANG_LOAT_TOI_DA (kiểm trong hàm)
    trang_thai: str | None = Field(None, max_length=30)   # None = không đổi cột này; '' = xóa đánh dấu
    in_lai: str | None = Field(None, max_length=30)


@router.put('/trang-thai-don/hang-loat')
def trang_thai_don_hang_loat(id_: int, payload: TrangThaiDonHangLoatVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK,
                             session: Session = SESSION):
    locality = _require_locality(session, user, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    kq = BDT.change_status_form_batch(session, user, locality, payload.ma, payload.trang_thai, payload.in_lai)
    return dong_bo.reply(session, replay, 200, kq)


PHONE_VIEW_QUERY = Query(None, max_length=20)        # bỏ trống = mặc định (tờ 2 cấp nếu có, không thì bộ chính); '' = theo bộ `bo`


@router.get('/dien-thoai')
def dien_thoai(id_: int, cach: str | None = PHONE_VIEW_QUERY, bo: str = Query('', max_length=60), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return BDT.phone_list(session, _require_locality(session, user, id_), cach, bo)


@router.get('/dien-thoai/to')
def dien_thoai_to(id_: int, so_to: str = Query(..., max_length=2000), cach: str | None = PHONE_VIEW_QUERY, bo: str = Query('', max_length=60),
                  user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return _raw_json(BDT.sheet_phones(session, _require_locality(session, user, id_), so_to, cach, bo))
