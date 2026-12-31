"""Báo cáo Bước 5 trên máy chủ trung tâm (trung_tam/bo_chay.py): ai có quyền sửa địa bàn cũng xuất được báo cáo của một phiên — hoặc một
báo cáo gom nhiều phiên của địa bàn ("(cả xã)", 17/11/2026) — mọi người tải về và đánh dấu đã bàn giao.

POST   /api/v1/phien-ocr/{id}/bao-cao    quyền sửa — xếp việc xuất báo cáo: {bang?, tach_chua_dat?, pham_vi?, xuat_ho_so?, thong_bao?,
                                         tb_so_dau?, tb_ngay?, ban_giao?: {ngay?, ghi_chu?}} → 201 việc (ban_giao: đánh dấu đã bàn giao
                                         khi xuất xong — bo_chay.tu_ban_giao, CN-4; theo dõi ở
                                         GET /api/v1/viec/{id}; xong thì `ket_qua.bao_cao_id`). Phiên đang có việc xuất → 409 da_co
GET    /api/v1/phien-ocr/{id}/bao-cao    quyền xem — báo cáo đã xuất của phiên (mới nhất trước) + trạng thái bàn giao từng báo cáo
GET    /api/v1/phien-ocr/{id}/ban-giao   quyền xem — ?bang=: hồ sơ của bảng rà soát đối chiếu với sổ bàn giao của địa bàn — số hồ sơ
                                         đã bàn giao / chờ bàn giao / sửa sau bàn giao / chưa kiểm hết, và từng hồ sơ (số dòng theo
                                         trạng thái, tình trạng bàn giao, báo cáo + ngày + ghi chú của lần bàn giao)
GET    /api/v1/bao-cao/{id}/tai          quyền xem — tải file xlsx
GET    /api/v1/bao-cao/{id}/thong-bao    quyền xem — tải file Word Thông báo kết quả đăng ký đất đai xuất kèm (thong_bao: true, 16/11/2026)
POST   /api/v1/bao-cao/{id}/ho-so/ve-tai quyền xem — gói hồ sơ GCN / GT xuất kèm (xuat_ho_so, 17/11/2026): VÉ TẢI (12 giờ, dùng nhiều lần
                                         — 24/11/2026) → {duong, ten, co (số byte của ZIP), het_han_giay}; trình duyệt mở liên kết của
                                         vé, file ZIP tải thẳng xuống đĩa
GET    /api/v1/tai-zip-ho-so/{vé}        không cần đăng nhập, vé là quyền — file ZIP của gói hồ sơ, phát dạng luồng, nhận Range /
                                         If-Range: đứt mạng thì trình duyệt tải tiếp từ chỗ đứt (trung_tam/goi_zip.py)
GET    /api/v1/bao-cao/{id}/ho-so        quyền xem — cùng file ZIP (cũng nhận Range), gọi có đăng nhập (script, test)
POST   /api/v1/bao-cao/{id}/ban-giao     quyền sửa — đánh dấu báo cáo đã bàn giao: {ngay?, ghi_chu?} (danh sách hồ sơ lấy từ báo cáo)
DELETE /api/v1/bao-cao/{id}/ban-giao     quyền sửa — bỏ đánh dấu
GET    /api/v1/dia-ban/{id}/bao-cao-gom  quyền xem — "(cả xã)" như Bước 5 trên máy (17/11/2026): từng thôn của địa bàn với phiên OCR
                                         ocr_<thôn> và phiên đơn ĐKĐĐ ddk_<thôn> đã xong (mỗi phiên số dòng Đã kiểm / Chưa kiểm / Loại bỏ
                                         của bảng ra_soat.xlsx, số hồ sơ đã / chờ bàn giao, cỡ ước lượng của gói hồ sơ GCN / GT theo
                                         Phạm vi, câu khi phiên thiếu bảng hay đang Ép chạy lại) + báo cáo gom đã xuất của địa bàn
GET    /api/v1/dia-ban/{id}/ban-giao-drive  quyền xem — bàn giao tự động lên Drive (24/11/2026, trung_tam/ban_giao_drive.py): `bat` (máy
                                         chủ có nối Drive) + từng báo cáo của địa bàn đã lên Drive tới đâu: {id: {trang_thai cho | xong,
                                         url của thư mục báo cáo, so_tep, tong, so_thieu, loi}}
POST   /api/v1/dia-ban/{id}/bao-cao-gom  quyền sửa — xếp việc xuất MỘT báo cáo gom nhiều phiên: {thon?, kem_ddk?, tach_chua_dat?, pham_vi?,
                                         xuat_ho_so?, thong_bao?, tb_so_dau?, tb_ngay?, ban_giao?} → 201 việc. `thon` trống = mọi thôn đã OCR xong; `kem_ddk` gom
                                         thêm phiên đơn ĐKĐĐ của các thôn chọn. Chỉ ra một phiên (một thôn, không kèm đơn) → việc của
                                         riêng phiên đó, như POST /phien-ocr/{id}/bao-cao. Đang có việc gom → 409 da_co

`pham_vi` như ô Phạm vi của Bước 5 trên máy: chua-ban-giao (mặc định — bỏ hồ sơ đã bàn giao), tat-ca, sua-sau-ban-giao (bản bổ sung).
`xuat_ho_so` (17/11/2026) như ô Xuất kèm hồ sơ GCN/GT của Bước 5 trên máy: khong (mặc định) / theo-ho-so (mỗi hồ sơ một thư mục) / chung
(chung một thư mục). Bước 5 xếp và đặt tên file theo quy tắc của nó; máy chủ chỉ cất DANH SÁCH file (đường dẫn trong gói + sha256 của
tệp kho đang giữ), không cất ZIP: mỗi lần tải dựng ZIP dạng luồng từ kho tệp (goi_zip.GoiZip — không file tạm, không giữ cả gói
trong bộ nhớ; cùng danh sách ra cùng từng byte nên tải tiếp được), nên gói không có hạn giữ và không phải dọn. Tải gói cần quyền xem như tải báo cáo.
`thong_bao` (16/11/2026) như ô Kèm Thông báo kết quả đăng ký đất đai: thông báo cho hồ sơ đơn ĐKĐĐ, số bắt đầu `tb_so_dau` (trống: tiếp
sau số đã cấp của địa bàn), ngày `tb_ngay` (trống: hôm nay).
Việc do tiến trình `python -m trung_tam.lam_viec` làm; chưa chạy tiến trình đó thì việc nằm ở trạng thái chờ."""

import json
from datetime import date, datetime
from pathlib import PurePosixPath
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import bao_mat, bo_chay, cap_dia_ban, dong_bo, may_tho, nhat_ky
from trung_tam import ban_giao_drive as BGD
from trung_tam import goi_zip as GZ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import ve_tai as VT
from trung_tam import viec as V
from trung_tam.csdl import SESSION
from trung_tam.dau_tep import file_name_prefix
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.kho_tep import NoFile
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
TICKET_TTL_SECONDS = 12 * 3600                # vé tải gói hồ sơ: dùng được nhiều lần (tải tiếp sau khi đứt mạng) tới hết hạn sau ngần này giây
TICKET_EXPIRED_MESSAGE = 'Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang Rà soát OCR, bấm nút Hồ sơ để lấy liên kết mới.'
TICKET_REJECTED_MESSAGE = 'Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền xem địa bàn) — bấm nút Hồ sơ lại.'
TICKET_KIND = 'ho_so'


class BanGiaoVao(BaseModel):
    ngay: date | None = None
    ghi_chu: str = Field(default='', max_length=1000)


class _ExportOptions(BaseModel):
    tach_chua_dat: bool = False
    pham_vi: Literal['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'] = 'chua-ban-giao'
    xuat_ho_so: Literal['khong', 'theo-ho-so', 'chung'] = 'khong'
    thong_bao: bool = False
    tb_so_dau: int | None = Field(default=None, ge=1, le=999_999)
    tb_ngay: date | None = None
    ban_giao: BanGiaoVao | None = None           # Đánh dấu đã bàn giao khi xuất xong (CN-4 — bo_chay.tu_ban_giao); cửa Rust nhường

    def tham_so(self):
        ts = {'tach_chua_dat': self.tach_chua_dat, 'pham_vi': self.pham_vi}
        if self.xuat_ho_so != 'khong':
            ts['xuat_ho_so'] = self.xuat_ho_so
        if self.thong_bao:
            ts.update({'thong_bao': True, 'tb_so_dau': self.tb_so_dau, 'tb_ngay': self.tb_ngay.isoformat() if self.tb_ngay else None})
        if self.ban_giao is not None:
            ts['ban_giao'] = {'ngay': self.ban_giao.ngay.isoformat() if self.ban_giao.ngay else None, 'ghi_chu': self.ban_giao.ghi_chu}
        return ts


class XuatVao(_ExportOptions):
    bang: str = Field(default='', max_length=200)


class XuatGomVao(_ExportOptions):
    thon: list[str] | None = Field(default=None, max_length=500)
    kem_ddk: bool = False


def _require_ocr_session(session, user, id_, permission):
    ocr_session = session.get(M.OcrSession, id_)
    if ocr_session is None:
        raise ApiError(404, NOT_FOUND, 'Không có phiên OCR này.')
    check_permission(session, user, ocr_session.dia_ban_id, permission)
    return ocr_session


def _require_report(session, user, id_, permission):
    report = session.get(M.Report, id_)
    if report is None:
        raise ApiError(404, NOT_FOUND, 'Không có báo cáo này.')
    check_permission(session, user, report.dia_ban_id, permission)
    return report


def _file_store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xuất / tải được báo cáo — báo quản trị viên.')
    return store


@router.post('/phien-ocr/{id_}/bao-cao')
def xuat_bao_cao(id_: int, payload: XuatVao, request: Request, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK,
                 session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    _file_store(request)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    cac_bang = [b['ten'] for b in RS.tables(session, [ocr_session.id]).get(ocr_session.id, [])]
    bang = payload.bang or bo_chay.TABLE_DEFAULT
    if bang not in cac_bang:
        raise ApiError(422, INVALID_DATA, 'Phiên này không có bảng rà soát đó trên máy chủ.', truong='bang')
    return dong_bo.reply(session, replay, 201, V.job_out(_queue_session_export(session, user, ocr_session, bang, payload)))


def _queue_session_export(session, user, ocr_session, table_name, payload):
    job = V.create(session, user.user.id, ocr_session.dia_ban_id, bo_chay.JOB_KIND, {'bang': table_name, **payload.tham_so()}, ocr_session.id, f'{bo_chay.JOB_KIND}:{ocr_session.id}')
    nhat_ky.write(session, user, 'them', 'viec', job.id, after={'loai': job.loai, 'phien': ocr_session.ma, 'tham_so': job.tham_so}, locality_id=ocr_session.dia_ban_id)
    return job


@router.get('/phien-ocr/{id_}/bao-cao')
def danh_sach_bao_cao(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'xem')
    _, bg, _ = SS.error()
    da_giao = bg.report_summaries([SS.ledger_row(b) for b in SS.read_ledger(session, ocr_session.dia_ban_id)])
    ds = session.execute(select(M.Report).where(M.Report.phien_ocr_id == ocr_session.id).order_by(M.Report.id.desc())).scalars()
    return [bo_chay.report_out(report, da_giao.get(report.duong_dan)) for report in ds]


MAX_EDITED_CODES = 50                      # số mã hồ sơ "sửa sau bàn giao" trả kèm tổng (như thẻ Tiến độ rà soát của Bước 5 trên máy)


@router.get('/phien-ocr/{id_}/ban-giao')
def ban_giao_cua_phien(id_: int, bang: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Như thẻ Tiến độ rà soát của Bước 5 trên máy (ui/api/routers/luong_ocr.py tien_do_ra_soat) — cùng quy tắc của scripts/ban_giao.py:
    đã bàn giao = mã có trong sổ; sửa sau bàn giao = dấu nội dung của hồ sơ trong bảng khác dấu ghi trong sổ; chờ bàn giao = có dòng Đã
    kiểm mà chưa có trong sổ — thêm danh sách từng hồ sơ của bảng."""
    ocr_session = _require_ocr_session(session, user, id_, 'xem')
    _, bg, _ = SS.error()
    cac_bang = [b['ten'] for b in RS.tables(session, [ocr_session.id]).get(ocr_session.id, [])]
    ten = bang or (bo_chay.TABLE_DEFAULT if bo_chay.TABLE_DEFAULT in cac_bang else (cac_bang[0] if cac_bang else ''))
    if ten not in cac_bang:
        raise ApiError(404, NOT_FOUND, 'Phiên này không có bảng rà soát đó trên máy chủ.')
    so = bg.latest_by_record([SS.ledger_row(b) for b in SS.read_ledger(session, ocr_session.dia_ban_id)])
    ho_so = _table_records(session, ocr_session, ten, so)
    return {'bang': ten, 'ho_so': ho_so, 'tong': _handover_totals(ho_so), 'ho_so_kem': _estimate_attached_records(session, ocr_session, ho_so)}


def _table_records(session, ocr_session, table_name, ledger):
    """Từng hồ sơ của bảng `ten` đối chiếu với sổ bàn giao `so` (ban_giao.latest_by_record): số dòng theo trạng thái + tình trạng bàn giao."""
    _, bg, _ = SS.error()
    _, review = RS.error()
    dong = bo_chay.row_like_step5(session, ocr_session, table_name)
    dau = bg.content_fingerprints(dong)
    theo = {}
    for d in dong:
        x = theo.setdefault(d['_ma_ho_so'], {'so_dong': 0, 'da_kiem': 0, 'loai_bo': 0})
        x['so_dong'] += 1
        x['da_kiem'] += d['_trang_thai'] == review.STATUS_DONE
        x['loai_bo'] += d['_trang_thai'] == review.STATUS_REJECTED
    ho_so = []
    for ma, x in theo.items():
        chua = x['so_dong'] - x['da_kiem'] - x['loai_bo']
        s = ledger.get(bg.record_key(ma))
        if s is not None:
            tinh_trang = 'sua_sau_ban_giao' if s.get('dau') and s['dau'] != dau[ma] else 'da_ban_giao'
        else:
            tinh_trang = 'cho_ban_giao' if x['da_kiem'] else 'chua_kiem' if chua else 'loai_bo'
        ho_so.append({'ma': ma, **x, 'chua_kiem': chua, 'tinh_trang': tinh_trang,
                      'bao_cao': PurePosixPath(s['bao_cao']).name if s else '', 'ngay': s.get('ngay', '') if s else '',
                      'ghi_chu': s.get('ghi_chu', '') if s else ''})
    return ho_so


def _estimate_attached_records(session, ocr_session, records):
    """Cỡ ƯỚC LƯỢNG của gói hồ sơ GCN / GT nếu xuất kèm, theo từng Phạm vi → {phạm vi: {'so_tep', 'co' (byte)}}. File tính bằng đúng hàm
    kéo PDF vào vùng tạm (bo_chay.pdf_ho_so); hồ sơ tính theo tình trạng bàn giao đang hiện ở hộp (chờ bàn giao / mọi hồ sơ có dòng Đã
    kiểm / sửa sau bàn giao). Chỉ để báo trước cho người xuất: gói thật do Bước 5 quyết (đạt chuẩn C/D/I/J, danh sách đã làm)."""
    theo = {}
    for ma, _, _, co in bo_chay.dossier_pdf(session, ocr_session, [h['ma'] for h in records if h['da_kiem']]):
        x = theo.setdefault(ma, [0, 0])
        x[0], x[1] = x[0] + 1, x[1] + co

    def tong(chon):
        ds = [theo[h['ma']] for h in records if h['ma'] in theo and chon(h)]
        return {'so_tep': sum(x[0] for x in ds), 'co': sum(x[1] for x in ds)}
    return {'chua-ban-giao': tong(lambda h: h['tinh_trang'] == 'cho_ban_giao'), 'tat-ca': tong(lambda h: True),
            'sua-sau-ban-giao': tong(lambda h: h['tinh_trang'] == 'sua_sau_ban_giao')}


def _handover_totals(records):
    edited_codes = sorted(h['ma'] for h in records if h['tinh_trang'] == 'sua_sau_ban_giao')
    return {'ho_so': len(records), 'ho_so_chua_kiem_het': sum(1 for h in records if h['chua_kiem']),
            'da_ban_giao': sum(1 for h in records if h['tinh_trang'] in ('da_ban_giao', 'sua_sau_ban_giao')),
            'cho_ban_giao': sum(1 for h in records if h['tinh_trang'] == 'cho_ban_giao'),
            'sua_sau_ban_giao': len(edited_codes), 'ma_sua': edited_codes[:MAX_EDITED_CODES]}


# ------------------------------------------------------------------------------------------------------------ báo cáo gom "(cả xã)"
COMBINED_JOB_KEY = f'{bo_chay.JOB_KIND}:gom'           # một địa bàn một việc gom đang mở


def _require_locality(session, user, id_, permission):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, permission)


def _sessions_with_default_table(session, ocr_sessions):
    """id các phiên có bảng ra_soat.xlsx — bảng Bước 5 dùng cho từng phiên của báo cáo gom."""
    co = RS.tables(session, [p.id for p in ocr_sessions])
    return {p.id for p in ocr_sessions if bo_chay.TABLE_DEFAULT in [b['ten'] for b in co.get(p.id, [])]}


@router.get('/dia-ban/{id_}/bao-cao-gom')
def bao_cao_gom(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Như thẻ Bước 5 của trang Chạy bước OCR khi ô Địa bàn ở "(cả xã)" (ui/api/routers/luong_ocr.py: thon5 + tien_do_ra_soat + bao_cao):
    thôn nào đã OCR xong, thôn nào có phiên đơn ĐKĐĐ, số dòng theo trạng thái của bảng ra_soat.xlsx từng phiên, báo cáo gom đã xuất."""
    _require_locality(session, user, id_, 'xem')
    _, bg, _ = SS.error()
    dong_so = [SS.ledger_row(b) for b in SS.read_ledger(session, id_)]
    so, da_giao = bg.latest_by_record(dong_so), bg.report_summaries(dong_so)
    cac = bo_chay.hamlet_session(session, id_)
    co_bang = _sessions_with_default_table(session, [p for _, a, b in cac for p in (a, b) if p is not None])

    def ra(ocr_session):
        if ocr_session is None:
            return None
        x = {'id': ocr_session.id, 'ma': ocr_session.ma, 'loi': '', 'canh_bao': ''}
        if ocr_session.id not in co_bang:
            return {**x, 'loi': f'chưa có bảng {bo_chay.TABLE_DEFAULT} trên máy chủ'}
        if (v := may_tho.force_rerun_open(session, ocr_session)) is not None:      # không chặn (Bước 5 đọc một bản chụp) — chỉ báo
            x['canh_bao'] = may_tho.force_rerun_message(v)
        ho_so = _table_records(session, ocr_session, bo_chay.TABLE_DEFAULT, so)
        dem = {k: sum(h[k] for h in ho_so) for k in ('so_dong', 'da_kiem', 'chua_kiem', 'loai_bo')}
        return {**x, 'tong': dem.pop('so_dong'), **dem, **_handover_totals(ho_so), 'ho_so_kem': _estimate_attached_records(session, ocr_session, ho_so)}

    ds = session.execute(select(M.Report).where(M.Report.dia_ban_id == id_, M.Report.phien_ocr_id.is_(None)).order_by(M.Report.id.desc())).scalars()
    return {'thon': [{'ten': t, 'ocr': ra(a), 'ddk': ra(b)} for t, a, b in cac],
            'bao_cao': [bo_chay.report_out(report, da_giao.get(report.duong_dan)) for report in ds]}


@router.get('/dia-ban/{id_}/ban-giao-drive')
def ban_giao_drive(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'xem')
    ds = session.execute(select(M.Report.id, M.Report.kiem['drive']).where(M.Report.dia_ban_id == id_, M.Report.kiem.has_key('drive'))).all()
    return {'bat': getattr(request.app.state, 'drive_store', None) is not None,
            'bao_cao': {str(i): x for i, d in ds if (x := BGD.emit(d)) is not None}}


@router.post('/dia-ban/{id_}/bao-cao-gom')
def xuat_bao_cao_gom(id_: int, payload: XuatGomVao, request: Request, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK,
                     session: Session = SESSION):
    """Các phiên đưa cho Bước 5 dựng như giao diện trên máy (ui/api/chay_buoc.py): ocr_<thôn> của từng thôn chọn, rồi — có kem_ddk —
    ddk_<thôn> đã xong của các thôn đó."""
    _require_locality(session, user, id_, 'sua')
    _file_store(request)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    xong = {t: (a, b) for t, a, b in bo_chay.hamlet_session(session, id_) if a is not None}
    t = cap_dia_ban.hamlet(session.get(M.Locality, id_))                  # phường: TDP (28/11/2026)
    if not xong:
        raise ApiError(422, INVALID_DATA, f'Chưa {t} nào OCR xong trên máy chủ — chạy Bước 4 cho ít nhất một {t} trước.')
    chon = list(xong) if payload.thon is None else list(dict.fromkeys(payload.thon))
    if not chon:
        raise ApiError(422, INVALID_DATA, f'Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một {t}', truong='thon')
    if la := [x for x in chon if x not in xong]:
        raise ApiError(422, INVALID_DATA, f'{", ".join(la)} chưa OCR xong (hoặc không có trong danh sách {t}) — bỏ khỏi báo cáo gom.', truong='thon')
    cac_po = [xong[t][0] for t in chon] + ([xong[t][1] for t in chon if xong[t][1] is not None] if payload.kem_ddk else [])
    co_bang = _sessions_with_default_table(session, cac_po)
    if thieu := [p.ma for p in cac_po if p.id not in co_bang]:
        raise ApiError(422, INVALID_DATA, f'Phiên {", ".join(thieu)} chưa có bảng rà soát trên máy chủ — bỏ {t} đó khỏi báo cáo gom.',
                     truong='thon')
    if len(cac_po) == 1:                        # một thôn, không kèm đơn: báo cáo của riêng phiên đó (như giao diện trên máy)
        return dong_bo.reply(session, replay, 201, V.job_out(_queue_session_export(session, user, cac_po[0], bo_chay.TABLE_DEFAULT, payload)))
    tham_so = {**payload.tham_so(), 'cac_phien': [p.ma for p in cac_po], 'kem_ddk': payload.kem_ddk}
    v = V.create(session, user.user.id, id_, bo_chay.JOB_KIND, tham_so, None, COMBINED_JOB_KEY)
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'phien': ', '.join(tham_so['cac_phien']), 'tham_so': v.tham_so}, locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


@router.get('/bao-cao/{id_}/tai')
def tai_bao_cao(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    report = _require_report(session, user, id_, 'xem')
    try:
        duong = _file_store(request).open_file(session.get(M.FileRecord, report.tep_id).sha256)
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'File báo cáo này không còn trên máy chủ — xuất lại báo cáo.') from None
    nhat_ky.write(session, user, 'tai_ve', 'bao_cao', report.id, after={'bao_cao': report.ten}, locality_id=report.dia_ban_id)
    # #1034: file báo cáo chứa dữ liệu hồ sơ — không đệm, như gói ZIP hồ sơ (goi_zip)
    # Tên báo cáo có dấu: header dau_ten_file đủ filename ASCII + filename* UTF-8, không filename= của
    # FileResponse (chỉ filename* khi tên có dấu, thiếu bản ASCII dự phòng — #1041)
    return FileResponse(duong, media_type=XLSX, headers={'Content-Disposition': file_name_prefix(report.ten),
                                                         'Cache-Control': 'private, no-store'})


@router.get('/bao-cao/{id_}/thong-bao')
def tai_thong_bao(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    report = _require_report(session, user, id_, 'xem')
    tb = (report.kiem or {}).get('thong_bao') or {}
    if not tb.get('tep_id'):
        raise ApiError(404, NOT_FOUND, 'Báo cáo này không xuất kèm Thông báo kết quả đăng ký.')
    try:
        duong = _file_store(request).open_file(session.get(M.FileRecord, tb['tep_id']).sha256)
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'File thông báo này không còn trên máy chủ — xuất lại báo cáo.') from None
    ten = tb.get('ten') or 'ThongBao_KetQua.docx'
    nhat_ky.write(session, user, 'tai_ve', 'bao_cao', report.id, after={'bao_cao': report.ten, 'tep': ten}, locality_id=report.dia_ban_id)
    return FileResponse(duong, media_type=DOCX, headers={'Content-Disposition': file_name_prefix(ten),
                                                         'Cache-Control': 'private, no-store'})


# ------------------------------------------------------------------------------------------------------------ gói hồ sơ GCN / GT xuất kèm
def _record_package(session, store, report):
    """Gói hồ sơ xuất kèm báo cáo `bc` → (tên file ZIP, goi_zip.GoiZip). Trong ZIP mọi file nằm dưới thư mục <tên báo cáo>_ho_so/ — đúng
    tên thư mục Bước 5 trên máy đặt cạnh báo cáo, bên trong xếp như Bước 5 đã xếp; tệp không còn trong kho bị bỏ (độ dài gói tính trước,
    không bỏ giữa chừng được). Giờ của mọi mục = lúc xuất báo cáo: cùng báo cáo ra cùng từng byte."""
    xh = (report.kiem or {}).get('xuat_ho_so') or {}
    if not xh.get('tep_id'):
        raise ApiError(404, NOT_FOUND, 'Báo cáo này không xuất kèm hồ sơ GCN/GT.')
    try:
        ds = json.loads(store.open_file(session.get(M.FileRecord, xh['tep_id']).sha256).read_text(encoding='utf-8'))
    except (NoFile, OSError, ValueError):
        raise ApiError(404, 'chua_co_tep', 'Danh sách hồ sơ xuất kèm của báo cáo này không còn trên máy chủ — xuất lại báo cáo.') from None
    goc = xh.get('ten') or f'{PurePosixPath(report.ten).stem}_ho_so'
    luc = report.tao_luc.astimezone(SS.VN_TIME).replace(tzinfo=None) if report.tao_luc else None
    return f'{goc}.zip', GZ.ZipPackage([(f'{goc}/{duong}', (sha256, co)) for duong, sha256, co in ds if store.has_file(sha256)], luc, store)


def _serve_record_package(request, session, user_id, report, filename, package):
    """Phát gói hồ sơ (cả gói hoặc khoảng byte Range xin) + một dòng nhật ký (ai, IP nào tải gói của báo cáo nào) — lượt bắt đầu từ byte 0,
    hoặc IP chưa có dòng nào cho báo cáo này trong hạn vé (VT.luot_moi); trình duyệt tải tiếp thì không ghi thêm."""
    khoang, ip = GZ.choose_range(request.headers, package), bao_mat.real_ip(request.scope)
    if khoang is not None and VT.new_download_pass(session, khoang[0], ip, TICKET_TTL_SECONDS, report.dia_ban_id, 'bao_cao', str(report.id), user_id):
        session.add(M.AuditLog(nguoi_dung_id=user_id, hanh_dong='tai_zip', doi_tuong='bao_cao', doi_tuong_id=str(report.id), dia_ban_id=report.dia_ban_id,
                           sau={'bao_cao': report.ten, 'goi': filename, 'so_tep': package.file_count, 'byte': package.size, 'tu_byte': khoang[0], 'ip': ip}))
    # phiên CSDL của yêu cầu đóng (và commit dòng nhật ký) ngay khi hàm này trả về; luồng phát sau đó chỉ đọc kho tệp
    return GZ.reply(package, khoang, filename)


@router.get('/bao-cao/{id_}/ho-so')
def tai_ho_so(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    report = _require_report(session, user, id_, 'xem')
    store = _file_store(request)
    return _serve_record_package(request, session, user.user.id, report, *_record_package(session, store, report))


@router.post('/bao-cao/{id_}/ho-so/ve-tai')
def cap_ve_tai_ho_so(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Gói có thể nhiều GB: tải bằng fetch thì cả gói nằm trong bộ nhớ trang, thẻ <a> thì không gửi được header Authorization — nên cấp
    vé như Tải ZIP của Chia / Gộp (routers/ra_soat_chia_gop.py). Danh sách mục của gói giữ trong vé: mọi lần dùng vé ra đúng từng byte."""
    report = _require_report(session, user, id_, 'xem')
    ten, goi = _record_package(session, _file_store(request), report)
    ve = VT.issue_ticket(session, TICKET_KIND, {'nguoi_id': user.user.id, 'bao_cao_id': report.id, 'ten': ten, 'goi': goi.to_json()}, TICKET_TTL_SECONDS)
    return {'duong': f'/api/v1/tai-zip-ho-so/{ve}', 'ten': ten, 'co': goi.size, 'het_han_giay': TICKET_TTL_SECONDS}


@router.get('/tai-zip-ho-so/{ve}')
def tai_ho_so_bang_ve(ve: str, request: Request, session: Session = SESSION):
    """Không có header đăng nhập (trình duyệt mở liên kết này để tải thẳng xuống đĩa): vé cấp cho đúng người có quyền xem, dùng được nhiều
    lần trong 12 giờ (tải tiếp sau khi đứt mạng gọi lại đúng liên kết này kèm Range), không đoán được (256 bit). Quyền kiểm lại MỖI lần
    dùng vé — vừa bị thu quyền / bị khóa thì vé cũng hết dùng."""
    v = VT.read_ticket(session, ve, TICKET_KIND)
    if v is None:
        raise ApiError(404, NOT_FOUND, TICKET_EXPIRED_MESSAGE)
    report, nd = session.get(M.Report, v['bao_cao_id']), session.get(M.User, v['nguoi_id'])
    try:
        if report is None or nd is None or nd.khoa:
            raise ApiError(404, NOT_FOUND, '')
        check_permission(session, CurrentUser(nd, None, 0), report.dia_ban_id, 'xem')
    except ApiError:
        raise ApiError(404, NOT_FOUND, TICKET_REJECTED_MESSAGE) from None
    return _serve_record_package(request, session, nd.id, report, v['ten'], GZ.ZipPackage.from_json(v['goi'], _file_store(request)))


@router.post('/bao-cao/{id_}/ban-giao')
def danh_dau_ban_giao(id_: int, payload: BanGiaoVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    report = _require_report(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ho_so = (report.kiem or {}).get('ho_so') or {}
    if not ho_so:
        raise ApiError(422, INVALID_DATA, 'Báo cáo này không có hồ sơ nào trong BIEU 01 nên không có gì để bàn giao.')
    ngay = payload.ngay or datetime.now(SS.VN_TIME).date()  # ngày Việt Nam, không theo múi giờ máy chủ (#761)
    n = SS.mark(session, user, report.dia_ban_id, report.duong_dan, ho_so, ngay, payload.ghi_chu)
    return dong_bo.reply(session, replay, 200, {'bao_cao': report.duong_dan, 'ngay': ngay.isoformat(), 'so_ho_so': n})


@router.delete('/bao-cao/{id_}/ban-giao')
def bo_danh_dau_ban_giao(id_: int, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    report = _require_report(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    return dong_bo.reply(session, replay, 200, {'bao_cao': report.duong_dan, 'so_ho_so': SS.unmark(session, user, report.dia_ban_id, report.duong_dan)})
