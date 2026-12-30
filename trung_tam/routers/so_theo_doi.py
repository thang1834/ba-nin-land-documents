"""Sổ theo dõi trên máy chủ trung tâm (trung_tam/theo_doi.py) — nhiều người cùng xem và sửa cột vàng, khóa theo từng dòng.

GET   /api/v1/dia-ban/{id}/so-theo-doi   quyền xem — ?tab=&tim=&gcn=&don=&canh_bao=&sap=&giam=&theo=&thon=&bo_qua=&gioi_han= (tối đa 500 dòng mỗi
                                         lần): dòng của một sheet thửa theo thứ tự sổ — hoặc sắp theo cột `sap` (tăng / `giam`) trên cả
                                         các dòng đã lọc; `canh_bao`: chỉ dòng có cảnh báo ở cột Kiểm tra — (đủ cột như trang Sổ theo
                                         dõi trên máy + id, phien_ban), tổng số dòng
                                         khớp, các tab kèm nhãn + số dòng, tên cột, cột vàng, cột ẩn sẵn, danh sách chọn, `su_kien_id` (con trỏ để nối
                                         SSE /api/v1/su-kien?tu=…). gcn / don: "Đã nộp" | "Chưa nộp". Mỗi dòng kèm `_mo` (cột Xem hồ sơ):
                                         null khi dòng không ghi mã hồ sơ, không thì {ma, phien, co: máy chủ có hồ sơ đó không};
                                         `cot_mo`: các cột `_mo` đọc. Xem theo thôn (20/11/2026 — trung_tam/theo_doi_thon.py): `theo` =
                                         thon | thon_cu → `nhom_thon` [{ten, tong, gcn, don, thieu}] của cả sheet; `thon` = một nhóm trong
                                         đó → chỉ thửa của nhóm (tờ chung tính cho mọi thôn có tờ). Kèm `co_thon` / `co_thon_cu` (địa bàn
                                         đã khai tờ thôn / thôn cũ), `google_sheet` (máy chủ nối Drive), `duoc_sua`
POST  /api/v1/dia-ban/{id}/so-theo-doi/google-sheet
                                         quyền xem — Sheet cố định "Sổ theo dõi theo thôn" (trung_tam/so_theo_doi_sheet.py): đưa bản mới
                                         lên nếu sổ đổi, cho Gmail người bấm quyền xem → {url}
GET   /api/v1/dia-ban/{id}/so-theo-doi/chia-se   quyền sửa — {url, nguoi: [{email, vai}]}
POST  /api/v1/dia-ban/{id}/so-theo-doi/chia-se   quyền sửa — {email}: cho một Gmail quyền xem (Google gửi thư kèm link)
DELETE /api/v1/dia-ban/{id}/so-theo-doi/chia-se?email=   quyền sửa — bỏ quyền xem của một Gmail
PATCH /api/v1/so-theo-doi/{id}           quyền sửa — {phien_ban, thay_doi: {cột vàng: giá trị}}; cột không phải cột vàng / giá trị
                                         ngoài danh sách chọn → 422; người khác vừa sửa dòng đó → 409 kèm bản mới
GET   /api/v1/so-theo-doi/{id}/ho-so     quyền xem — hồ sơ của dòng: {ma, phien, tep: [{id, ten, so_trang, co}]} (file PDF của hồ sơ,
                                         GCN trước GT); dòng không ghi mã / máy chủ chưa có hồ sơ đó → 404
GET   /api/v1/so-theo-doi/{id}/ho-so/tep/{tep_id}
                                         quyền xem — một file PDF của hồ sơ đó (application/pdf, xem ngay trong trình duyệt). Chỉ nhận
                                         (id dòng, id file trong danh sách trên): file không thuộc hồ sơ của chính dòng đó → 404 — không
                                         đọc được tệp bất kỳ của kho, cũng không đọc được hồ sơ của địa bàn khác. Lượt xem vào nhật ký
                                         `xem_giay_to` (gộp theo người + dòng + giờ — nhat_ky.ghi_xem)

Tìm khớp cả gõ có dấu lẫn không dấu trên Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ (như ô Tìm trên
máy). Bước 5 trên máy chủ tự đánh dấu "Đã thu" vào sổ này (trung_tam/bo_chay.py).

Hồ sơ của dòng tìm theo đúng quy tắc cột Mở hồ sơ của trang trên máy (trung_tam/theo_doi.tim_ho_so): mã ở cột Hồ sơ GCN/GT, không có
thì Đơn ĐKĐĐ; phiên ghi cùng mã, phiên trống / sai thì phiên đầu tiên theo tên có hồ sơ mang mã đó. Hai tuyến hồ sơ cần header
Authorization như mọi tuyến: trang tải PDF bằng fetch rồi mở bằng URL blob, không gắn thẳng URL vào thẻ liên kết / khung.

Thêm thửa vào sổ (Bước 2) không có tuyến riêng: máy chủ tự xếp việc `buoc_2` khi Bước 1 phân loại của máy thợ xong
(trung_tam/may_tho.xep_buoc_2_sau_buoc_1); xong thì trang nhận sự kiện `theo_doi` và đọc lại sổ."""

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import bao_cao_drive as BCD
from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import so_theo_doi_sheet as SDS
from trung_tam import theo_doi as TD
from trung_tam import theo_doi_thon as TT
from trung_tam.csdl import PHIEN
from trung_tam.dau_tep import dau_ten_file
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.routers.tien_do_bao_cao_ngay import _can_edit, _drive_call
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
EVENT_OBJECT = 'theo_doi_thua'
SHARE_EVENT_OBJECT = 'so_theo_doi_chia_se'


class Sua(BaseModel):
    phien_ban: int
    thay_doi: dict[str, str] = Field(min_length=1)


class ChiaSe(BaseModel):
    email: str = Field(min_length=3, max_length=320)


def _submitted_filter(value, field):
    tio, _ = TD.loi()
    if value in ('', tio.SUBMISSION_FILTERS[0]):
        return None
    if value not in tio.SUBMISSION_FILTERS:
        raise LoiApi(422, DU_LIEU_SAI, f'Lọc phải là một trong {", ".join(tio.SUBMISSION_FILTERS)}.', field=truong)
    return value == tio.SUBMISSION_FILTERS[1]


@router.get('/dia-ban/{id_}/so-theo-doi')
def so_theo_doi(id_: int, request: Request, tab: str = '', tim: str = Query('', max_length=200), gcn: str = '', don: str = '',
                canh_bao: bool = False, hoac: bool = False, sap: str = Query('', max_length=200), giam: bool = False, theo: str = '',
                thon: str = Query('', max_length=200), bo_qua: int = Query(0, ge=0), gioi_han: int = Query(100, ge=1, le=500), user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, id_, 'xem')
    tio, T = TD.loi()
    sap = tio._text(sap)
    if sap and sap not in T.ALL_COLUMNS:
        raise LoiApi(422, DU_LIEU_SAI, f'Không có cột "{sap}" để sắp xếp.', truong='sap')
    pt = TT.PhanThon(session, id_)
    t = TT._modules()[0].chu_thon(pt.cap_xa)                              # phường: TDP (28/11/2026)
    if theo and (theo not in TT.THEO or not pt.co(theo)):
        raise LoiApi(422, DU_LIEU_SAI, 'Địa bàn chưa khai ' + ('thôn cũ' if theo == 'thon_cu' else f'tờ bản đồ của {t}') + ' để xem theo đó.',
                     truong='theo')
    if thon and not theo:
        raise LoiApi(422, DU_LIEU_SAI, f'Chọn Xem theo {t} / thôn cũ trước khi chọn {t}.', truong='thon')
    su_kien_id = dong_bo.id_su_kien_moi_nhat(session)                 # đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    cac_tab = TD.cac_tab(session, id_)
    chung = {'cot': T.ALL_COLUMNS, 'cot_vang': T.MANUAL_COLUMNS, 'lua_chon': T.DROPDOWNS, 'an_san': list(tio.DEFAULT_HIDDEN_COLUMNS), 'loc': tio.SUBMISSION_FILTERS,
             'cot_mo': list(tio.OPEN_RECORD_COLUMNS), 'cac_tab': cac_tab, 'su_kien_id': su_kien_id, 'sap': sap, 'giam': bool(sap and giam),
             'theo': theo, 'thon': thon, 'nhom_thon': None, 'co_thon': pt.co(), 'co_thon_cu': pt.co('thon_cu'),
             'google_sheet': _has_drive(request), 'duoc_sua': _can_edit(session, user, id_)}
    if not cac_tab:
        return {**chung, 'tab': '', 'tong': 0, 'dong': []}
    tab = tab or cac_tab[0]['ten']
    if tab not in [t['ten'] for t in cac_tab]:
        raise LoiApi(422, DU_LIEU_SAI, 'Sổ không có sheet đó.', truong='tab')
    loc = None
    if theo:
        chung['nhom_thon'] = pt.tong_hop(session, id_, tab, theo)
        if thon and thon not in [n['ten'] for n in chung['nhom_thon']]:
            raise LoiApi(422, DU_LIEU_SAI, f'Không có "{thon}" trong danh sách {"thôn cũ" if theo == "thon_cu" else t}.', truong='thon')
        loc = pt.loc(theo, thon) if thon else None
    tong, ds = TD.doc(session, id_, tab, tim, _submitted_filter(gcn, 'gcn'), _submitted_filter(don, 'don'), bo_qua, gioi_han, sap, giam, canh_bao, loc, hoac)
    return {**chung, 'tab': tab, 'tong': tong, 'dong': TD.gan_mo(session, id_, [TD.ra_dong(b) for b in ds])}


# ------------------------------------------------------------------------------------------------------------ Google Sheet, chia sẻ
def _has_drive(request):
    return getattr(request.app.state, 'drive_kho', None) is not None


def _synced_sheet(request, session, id_):
    """(DriveRest, id Sheet) của địa bàn — Sheet đã mang đúng dữ liệu hiện có. Chưa nối Drive → 503; chưa có sổ → 404."""
    if not _has_drive(request):
        raise LoiApi(503, 'chua_co_drive', 'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.')
    if not SDS.co_so(session, id_):
        raise LoiApi(404, 'chua_co_so', 'Chưa có sổ theo dõi của địa bàn này.')
    dr = request.app.state.drive_kho()
    return dr, SDS.dong_bo(dr, session, session.get(M.DiaBan, id_))


def _require_locality(session, user, id_, permission):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, id_, permission)


@router.post('/dia-ban/{id_}/so-theo-doi/google-sheet')
def google_sheet(id_: int, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Mở trên Google Sheets: Sheet cố định của địa bàn mang dữ liệu mới nhất, Gmail người bấm được quyền xem (người có quyền xem địa
    bàn đã xem được sổ trên trang) → {url}."""
    _require_locality(session, user, id_, 'xem')

    def lam():
        dr, id_s = _synced_sheet(request, session, id_)
        return id_s, BCD.them_nguoi_xem(request.app.state.engine, dr, id_s, user.nguoi.email, send_mail=False)
    id_s, moi = _drive_call(lam)
    if moi:
        nhat_ky.ghi(session, user, 'them', SHARE_EVENT_OBJECT, id_, sau={'email': user.nguoi.email, 'tu_mo': True}, dia_ban_id=id_)
    return {'url': BCD.url(id_s)}


@router.get('/dia-ban/{id_}/so-theo-doi/chia-se')
def chia_se(id_: int, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Những Gmail xem được Google Sheet của địa bàn (chủ — tài khoản kho — đứng đầu) + link."""
    _require_locality(session, user, id_, 'sua')

    def lam():
        dr, id_s = _synced_sheet(request, session, id_)
        return id_s, BCD.nguoi_xem(dr, id_s)
    id_s, nguoi = _drive_call(lam)
    return {'url': BCD.url(id_s), 'nguoi': nguoi}


@router.post('/dia-ban/{id_}/so-theo-doi/chia-se')
def them_chia_se(id_: int, payload: ChiaSe, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Cho một Gmail quyền XEM Google Sheet (Google gửi thư báo kèm link). Đã có quyền → không đổi gì."""
    _require_locality(session, user, id_, 'sua')
    email = payload.email.strip().lower()
    if not BCD.EMAIL.match(email):
        raise LoiApi(422, DU_LIEU_SAI, 'Địa chỉ Gmail không hợp lệ.', truong='email')

    def lam():
        dr, id_s = _synced_sheet(request, session, id_)
        return BCD.them_nguoi_xem(request.app.state.engine, dr, id_s, email, send_mail=True)
    if not _drive_call(lam):
        return {'cau': f'{email} đã xem được Google Sheet này.'}
    nhat_ky.ghi(session, user, 'them', SHARE_EVENT_OBJECT, id_, sau={'email': email}, dia_ban_id=id_)
    return {'cau': f'Đã chia sẻ Google Sheet cho {email} (quyền xem) — Google gửi thư kèm link tới địa chỉ này.'}


@router.delete('/dia-ban/{id_}/so-theo-doi/chia-se')
def bo_chia_se(id_: int, email: str, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Bỏ quyền xem Google Sheet của một Gmail. Không có trong danh sách (hay là chủ Sheet) → 404."""
    _require_locality(session, user, id_, 'sua')
    email = email.strip().lower()

    def lam():
        dr, id_s = _synced_sheet(request, session, id_)
        return BCD.bo_nguoi_xem(request.app.state.engine, dr, id_s, email)
    if not _drive_call(lam):
        raise LoiApi(404, KHONG_CO, f'{email} không có trong danh sách chia sẻ.')
    nhat_ky.ghi(session, user, 'xoa', SHARE_EVENT_OBJECT, id_, truoc={'email': email}, dia_ban_id=id_)
    return {'cau': f'Đã bỏ quyền xem của {email}.'}


# ------------------------------------------------------------------------------------------------------------ hồ sơ của dòng
def _row_record(session, user, id_):
    """Dòng sổ `id_` (quyền xem địa bàn của dòng) → (mã hồ sơ, mã phiên, id hồ sơ) theo quy tắc TD.tim_ho_so; không có thì 404."""
    record = session.get(M.TheoDoiThua, id_)
    if record is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng này trong sổ theo dõi.')
    kiem_quyen(session, user, record.dia_ban_id, 'xem')
    theo_ma = TD.ho_so_dia_ban(session, record.dia_ban_id)
    m = TD.tim_ho_so(theo_ma, record.gia_tri, TD.ho_so_theo_c(session, record.dia_ban_id, theo_ma, [record.gia_tri]))
    if m is None:
        raise LoiApi(404, KHONG_CO, 'Dòng này chưa ghi mã hồ sơ ở cột Hồ sơ GCN/GT hay Đơn ĐKĐĐ.')
    if m['ho_so_id'] is None:
        raise LoiApi(404, 'chua_co_ho_so', f'Chưa có hồ sơ {m["ma"]} trên máy chủ (chưa OCR, hoặc mã trong sổ sai) — kiểm lại mã ở cột '
                     'Hồ sơ GCN/GT / Đơn ĐKĐĐ.')
    return m['ma'], m['phien'], m['ho_so_id']


@router.get('/so-theo-doi/{id_}/ho-so')
def ho_so_cua_dong(id_: int, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    ma, ma_phien, hs_id = _row_record(session, user, id_)
    return {'ma': ma, 'phien': ma_phien,
            'tep': [{'id': tid, 'ten': ten, 'so_trang': so_trang, 'co': co} for tid, ten, so_trang, co, _ in TD.tep_ho_so(session, hs_id)]}


@router.get('/so-theo-doi/{id_}/ho-so/tep/{tep_id}')
def tep_ho_so(id_: int, tep_id: int, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    ma, _, hs_id = _row_record(session, user, id_)
    tep = next((t for t in TD.tep_ho_so(session, hs_id) if t[0] == tep_id), None)       # chỉ file của hồ sơ của chính dòng này
    if tep is None:
        raise LoiApi(404, KHONG_CO, 'Hồ sơ của dòng này không có file đó — mở lại hộp Xem hồ sơ.')
    store = request.app.state.kho_tep
    if store is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được hồ sơ — báo quản trị viên.')
    try:
        duong = store.mo(tep[4])
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'File này của hồ sơ chưa có trên máy chủ.') from None
    nhat_ky.ghi_xem(session, user, EVENT_OBJECT, id_, 'PDF hồ sơ', session.get(M.TheoDoiThua, id_).dia_ban_id, ma)
    # PDF hồ sơ là tệp người dùng đưa lên, hiện inline: CSP sandbox + nosniff như tệp đơn (#1033, don_dkdd.tep_don)
    # Tên PDF hồ sơ có dấu: inline qua dau_ten_file đủ filename ASCII + filename* UTF-8 (#1041)
    return FileResponse(duong, media_type='application/pdf',
                        headers={'Content-Disposition': dau_ten_file(tep[1], 'inline'),
                                 'Cache-Control': 'private, max-age=600', 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': 'sandbox'})


@router.patch('/so-theo-doi/{id_}')
def sua_dong(id_: int, payload: Sua, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    record = session.get(M.TheoDoiThua, id_)
    if record is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng này trong sổ theo dõi.')
    kiem_quyen(session, user, record.dia_ban_id, 'sua')
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    if payload.phien_ban != record.phien_ban:                    # giá trị mới dựng từ bản đang có: bản app đọc phải đúng là bản đó
        raise LoiApi(409, 'du_lieu_doi', 'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', hien_tai=TD.ra_dong(record))
    try:
        thay_doi = TD.kiem_thay_doi(record, payload.thay_doi)
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, str(e), truong='thay_doi') from None
    if not thay_doi:
        return dong_bo.tra_loi(session, replay, 200, {'khong_doi': True, 'dong': TD.ra_dong(record)})
    truoc = {c: record.gia_tri.get(c, '') for c in thay_doi}
    record = dong_bo.cap_nhat(session, M.TheoDoiThua, id_, payload.phien_ban, TD.gia_tri_sau(record, thay_doi), TD.ra_dong)
    nhat_ky.ghi(session, user, 'sua', EVENT_OBJECT, record.id, truoc={'ma_to_thua': record.ma_to_thua, **truoc}, sau=thay_doi, dia_ban_id=record.dia_ban_id)
    dong = TD.ra_dong(record)
    dong_bo.phat(session, 'sua', EVENT_OBJECT, record.id, record.dia_ban_id, {'tab': record.tab, 'dong': dong})
    return dong_bo.tra_loi(session, replay, 200, {'khong_doi': False, 'dong': dong})
