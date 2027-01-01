"""Máy thợ (GĐ5 — trung_tam/may_tho.py, tiến trình thợ trung_tam/tho.py): cấp khóa thợ, xếp việc OCR, hồ sơ quét chờ OCR, và các tuyến
máy thợ gọi trong lúc làm việc.

POST /api/v1/quan-tri/may-tho                  quản trị viên — {ten} → {khoa, thiet_bi}: khóa chỉ trả một lần; thu hồi = thu hồi thiết bị
GET  /api/v1/quan-tri/may-tho                  quản trị viên — máy thợ còn hiệu lực + việc đang giữ
GET  /api/v1/dia-ban/{id}/ho-so-quet           quyền xem — đơn vị có hồ sơ quét chờ OCR (số tệp, số hồ sơ); ?loai=&don_vi= → danh sách tệp
PUT  /api/v1/dia-ban/{id}/ho-so-quet           quyền sửa — {loai?, don_vi, tep: [{duong, sha256}]} → đưa một thư mục hồ sơ quét chờ
                                               OCR lên (trang Chạy bước OCR); tệp phải đã tải lên địa bàn này theo sha256 (POST /tep/thieu,
                                               PUT /tep/{sha256} — routers/don_dkdd.py), thiếu → 409 thieu_tep; thêm / thay theo đường
                                               dẫn, không gỡ file khác
PUT  /api/v1/dia-ban/{id}/ho-so-quet/zip?don_vi=&loai=&ten=   quyền sửa — thân = file .zip hồ sơ quét của một đơn vị: máy chủ giải nén
                                               an toàn (HQ.giai_nen_zip — lõi ingest.check_zip; chỉ PDF / ảnh) vào kho + hồ sơ quét; ZIP bị
                                               từ chối / không có file dùng được → 422; > CO_ZIP_TOI_DA → 413
POST /api/v1/dia-ban/{id}/ocr                  QUẢN TRỊ VIÊN (18/11/2026 — gọi 9router; người khác 403 chi_quan_tri_llm) — {don_vi, loai?, ghi_de?,
                                               ocr_lai?, ke_ca_da_lam?, so_may?, ten_may?, workers?, sap_xep?} → 201 việc `ocr` (Bước 4 trên
                                               máy thợ CỦA người xếp: ten_may = máy đang mở app → máy thợ cùng tên máy, không có thì máy thợ
                                               nào của họ; không có máy thợ đang chạy → 409 chua_co_may_tho); so_may > 1: chia lô cho các máy
                                               thợ của người xếp — trả việc lô 1 kèm cac_viec;
                                               phiên đang có việc OCR (cả phiên / một lô) → 409 da_co; đơn vị chưa có hồ sơ quét → 422;
                                               ocr_lai chỉ nhận hồ sơ đã OCR ở phiên của đơn vị (ma_ocr_lai của tinh-trang), khác → 422
POST /api/v1/dia-ban/{id}/day-len              QUẢN TRỊ VIÊN (28/11/2026) — {ten_may?} → 201 việc `day_len`: máy thợ trên máy quản trị
                                               (báo nhận loại này — máy có data/) chạy python -m trung_tam.day_len cho địa bàn bằng dữ
                                               liệu của máy đó (máy cùng tên ten_may trước); không có máy thợ nhận đang chạy → 409
                                               chua_co_may_tho; địa bàn đang có việc đẩy mở → 409 da_co. Bước 1 phân loại xong máy chủ
                                               cũng tự xếp (may_tho.xep_day_len_sau_buoc_1)
GET  /api/v1/dia-ban/{id}/ocr/tinh-trang?don_vi=&loai=&ghi_de=&ke_ca_da_lam=&ocr_lai=   quyền xem — Bước 4 của một đơn vị như trang
                                               trên máy: ô số Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm / Có PDF mới / Chờ OCR + câu "lần này
                                               OCR …", Ép chạy lại hiện được không, hồ sơ OCR lại được (ma_ocr_lai, ma_pdf_moi); ddk: mã xã,
                                               file nằm rời (ocr_lai: mã nối dấu phẩy)
POST /api/v1/dia-ban/{id}/ocr/tao-lai          quyền sửa — {phien} → 201 việc `ocr` Chỉ tạo lại bảng rà soát (Bước 4 --chi-tao-ra-soat ở
                                               máy thợ, không OCR — bảng mới ra_soat_moi_<giờ>.xlsx); phiên chưa có hồ sơ đã OCR → 422;
                                               phiên đang có việc OCR → 409 da_co
GET  /api/v1/tho/viec/{id}/goi?lan_nhan=       máy đang giữ việc — ZIP vùng tạm (cây data/ + _tho.json)
GET  /api/v1/tho/tep/{sha256}                  quản trị viên / máy thợ — tải một tệp của kho tệp; khóa máy thợ chỉ tải được tệp trong
                                               gói của việc nó đang giữ (đang làm, chưa hết hạn thuê — viec_tep), khác → 403; ảnh của
                                               việc đọc phiếu `doc_phieu` đang làm lấy ở thư mục tạm <kho>/.viec_tam/ (trung_tam/viec_tam.py)
POST /api/v1/tho/viec/{id}/ocr-xong            máy đang giữ việc — {lan_nhan, manifest?, tong_ket?, thay_bang?, bang?, nguon?, ket_qua?}:
                                               áp bảng rà soát + thư mục nguồn và báo xong trong một giao dịch (Idempotency-Key)
POST /api/v1/tho/viec/{id}/tep-xong            máy đang giữ việc chạy script — {lan_nhan, tep: [{duong, sha256, truoc?}], ket_qua?}: ghi
                                               kết quả vào cây tệp của địa bàn và báo xong (Idempotency-Key)
POST /api/v1/tho/viec/{id}/nhat-ky            máy đang giữ việc — {lan_nhan, dau, dong: [chữ], giay_thue?, tien_do?, thong_bao?}: một lô
                                               dòng nhật ký của script đang chạy (≤ 500 dòng, dòng `dau` trở đi), kiêm gia hạn như
                                               /viec/{id}/gia-han; máy chủ giữ phần đuôi có trần (may_tho.ghi_nhat_ky_truc_tiep) → việc
GET  /api/v1/viec/{id}/nhat-ky-truc-tiep?sau=  quyền xem — nhật ký của việc cho LogView của bản web: dòng máy thợ đã gửi dần (số > sau),
                                               hoặc nhật ký cuối trong ket_qua khi việc đã xong (may_tho.doc_nhat_ky_truc_tiep)
PUT  /api/v1/tho/thong-tin                     máy thợ — {loai: [...], thu_muc_doi_ten: [{goc, con: [{ten, so_pdf}], so_pdf}], ten_may?, ten_may_nb?}
                                               tự báo lúc chạy; dia_ban? (28/11/2026, máy nhận day_len): mã các địa bàn máy có data/
GET  /api/v1/may-tho/doi-ten                  đã đăng nhập — máy thợ có thư mục đổi tên theo mã GCN + thư mục con
GET  /api/v1/may-tho/cua-toi?ten_may=&cung_may= đã đăng nhập — {quan_tri, may: [máy thợ của mình: ten_may, hoat_dong, llm {ok, ly_do}],
                                               dich (máy thợ sẽ nhận việc gọi 9router), cau (vì sao chưa có)}; không phải quản trị viên:
                                               quan_tri false, danh sách rỗng. cung_may=true (trang Chạy bước OCR): không có máy thợ
                                               của mình trên máy đó thì nhận máy thợ cùng tên máy của quản trị viên khác (như Bước 4)
POST /api/v1/dia-ban/{id}/doi-ten/doc          quyền sửa — {may_tho, goc, thu_muc?, llm?, gcn?, song_song?, doc_lai?} → 201 việc `doi_ten_doc`
                                               nhắm máy đó (doc_lai: Đọc lại từ đầu); llm: chỉ quản trị viên, trên máy thợ của chính họ;
                                               {duong_dan, may_tho? | ten_may?}: thư mục bất kỳ trên máy quản trị viên (chỉ quản trị viên)
POST /api/v1/dia-ban/{id}/doi-ten/doi          quyền sửa — {may_tho, goc | duong_dan, thu_muc?, gcn?, sua: {khóa dòng: {ma?, doi?}}} → 201 việc `doi_ten_doi`
POST /api/v1/viec/{id}/doi-ten/ke-hoach        quyền xem — {gcn?, sua?: {khóa dòng: {ma?, doi?}}} → bảng kế hoạch của việc đọc mã / đổi tên đã
                                               xong, tính lại theo ô sửa bằng lõi scripts/doi_ten_gcn.py (trùng tên mới, mã gõ sai dạng)
GET  /api/v1/viec/{id}/anh/{sha256}            quyền xem — ảnh cắt dòng mã trong kế hoạch của một việc đọc mã / đổi tên
POST /api/v1/dia-ban/{id}/ban-do/doc          quản trị viên — {bo, dgn?: [đường dẫn trong địa bàn], ghi_de?} → 201 việc `doc_ban_do` (đọc .dgn
                                               bằng MicroStation ở máy thợ; tờ vào bảng bản đồ của GĐ4); bộ chưa có trên máy chủ → 422
PUT  /api/v1/dia-ban/{id}/ban-do/dgn          quản trị viên — {bo, tep: [{ten, sha256}]} → cây tệp dau_vao/ban_do/<bộ>/<ten> (file .dgn
                                               đã tải lên địa bàn này theo sha256, trang Quản trị → Bộ bản đồ); bộ chưa có → 422, thiếu
                                               tệp → 409
GET  /api/v1/dia-ban/{id}/tep?tien_to=         quyền xem — cây tệp của địa bàn (trung_tam/tep_dia_ban.py)
GET  /api/v1/dia-ban/{id}/tep/tai?duong=&phu_quy_chu=   quyền xem — tải một file của cây tệp; phu_quy_chu=true với danh sách phân
                                               loại dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx → bản đã phủ quy chủ (trung_tam/phan_loai_sheet.py)
PUT  /api/v1/dia-ban/{id}/tep-excel?ten=       quyền sửa — thân = file Excel TDP → cây tệp dau_vao/excel/<ten> (đầu vào Bước 1 trên máy chủ,
                                               trang Chạy bước Excel tải lên); trùng tên thì thay
POST /api/v1/dia-ban/{id}/buoc-1               quyền sửa — {kieu?, dot, moi?, cu?, da_xu_ly?, da_xu_ly_sheet?, tdp?, loc_chu?, da_lam_dia_ban?,
                                               da_thay_ghi_de?} → 201 việc `buoc_1` (Bước 1 phân loại / tách theo thôn — máy làm việc
                                               của máy chủ chạy ngay, trung_tam/buoc_1.py); phiên đang có việc Bước 1 → 409 da_co; phiên đã có kết quả Bước 1 mà trang chưa cho thấy cảnh báo
                                               (da_thay_ghi_de khác mã phiên) → 409 ghi_de_buoc1 kèm canh_bao
GET  /api/v1/dia-ban/{id}/buoc-1/ngu-canh?moi=   quyền xem — mở trang Chạy bước Excel của bản web: danh_sach [{phien, tdp, co}] máy chủ
                                               tự chọn (một mục: dùng luôn; từ hai: trang hỏi ô Tổ dân phố), tdp_theo_file (mục trùng tên
                                               file TDP mới `moi`), danh sách đã làm của địa bàn
POST /api/v1/dia-ban/{id}/buoc-1/kiem          quyền xem — thân như buoc-1 → {loi, truong, canh_bao, ghi_de}: kiểm lựa chọn + câu cảnh báo
                                               trước khi chạy (phiên đã có kết quả Bước 1 sẽ bị ghi đè…), không xếp việc
POST /api/v1/dia-ban/{id}/buoc-0               quyền sửa — {dot, moi, cu?, da_xu_ly?, da_xu_ly_sheet?, da_lam_dia_ban?} → {nhan, ma_thoat, giay,
                                               nhat_ky: [{so, chu, lop}], dong_loi, dong_ket_qua, so_loi, so_canh_bao}: Bước 0 — Kiểm tra
                                               (luồng Excel) chạy NGAY trên máy chủ (vùng tạm, scripts/0_kiem_tra.py không đổi — may_tho.
                                               kiem_buoc_0), không qua máy thợ, không ghi gì; lựa chọn sai → 422 như buoc-1
POST /api/v1/dia-ban/{id}/buoc-1/google-sheet  quyền xem — {dot} → {url}: Google Sheet cố định của danh sách phân loại phiên đó (bản
                                               PHAN_LOAI_DAT.xlsx đang có PHỦ quy chủ, tự cập nhật 5 phút một lần — trung_tam/
                                               phan_loai_sheet.py), Gmail người bấm được quyền xem; phiên chưa có danh sách → 404
                                               chua_co_phan_loai; chưa nối Drive → 503 chua_co_drive
GET    /api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se?dot=          quyền sửa — {url, nguoi: [{email, vai}]}
POST   /api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se?dot=          quyền sửa — {email} → cho Gmail quyền xem Sheet (Google gửi thư)
DELETE /api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se?dot=&email=   quyền sửa — bỏ quyền xem của Gmail"""

import re
import tempfile
import zipfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, Response

from trung_tam import bao_mat, dong_bo
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import may_tho as MT
from trung_tam import tai_len as TL
from trung_tam import viec as V
from trung_tam import viec_tam
from trung_tam.csdl import SESSION, release
from trung_tam.dau_tep import file_name_prefix
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.kho_tep import NoFile
from trung_tam.loi import INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.xac_thuc import ADMIN, SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')


class MayThoVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)


class OcrVao(BaseModel):
    don_vi: str = Field(min_length=1, max_length=200)
    loai: str = Field(default='gcn', pattern='^(gcn|ddk)$')
    ghi_de: bool = False
    ocr_lai: list[str] = Field(default=[], max_length=500)
    ke_ca_da_lam: bool = False
    so_may: int = Field(default=1, ge=1, le=8)
    ten_may: str = Field(default='', max_length=100)
    workers: int | None = Field(default=None, ge=1, le=MT.CAP_WORKERS)
    sap_xep: bool = True


class TepNguon(BaseModel):
    duong: str = Field(min_length=1, max_length=600)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    co: int = Field(default=0, ge=0)


class DoiNguon(BaseModel):
    bo: list[TepNguon] = []
    them: list[TepNguon] = []


class SuaDong(BaseModel):
    truoc: dict
    sau: dict


class DoiBang(BaseModel):
    them: list[dict] = []
    sua: list[SuaDong] = []


class Buoc1Vao(BaseModel):
    kieu: str = 'phan_loai'
    dot: str = Field(min_length=1, max_length=120)
    moi: str = ''
    cu: str = ''
    da_xu_ly: str = ''
    da_xu_ly_sheet: str = Field(default='', max_length=100)
    tdp: str = Field(default='', max_length=200)
    loc_chu: str = 'tat_ca'
    da_lam_dia_ban: bool = False


class Buoc0Vao(BaseModel):
    dot: str = Field(min_length=1, max_length=120)
    moi: str = ''
    cu: str = ''
    da_xu_ly: str = ''
    da_xu_ly_sheet: str = Field(default='', max_length=100)
    da_lam_dia_ban: bool = False


class Buoc1Xep(Buoc1Vao):
    da_thay_ghi_de: str | None = Field(default=None, max_length=120)


class HoSoQuetTaiLen(BaseModel):
    loai: str = Field(default='gcn', pattern='^(gcn|ddk)$')
    don_vi: str = Field(min_length=1, max_length=200)
    tep: list[TepNguon] = Field(min_length=1, max_length=20000)


class TepDgn(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class DgnVao(BaseModel):
    bo: str = Field(min_length=1, max_length=60)
    tep: list[TepDgn] = Field(min_length=1, max_length=500)


class DocBanDoVao(BaseModel):
    bo: str = Field(min_length=1, max_length=60)
    dgn: list[str] = Field(default=[], max_length=500)
    ghi_de: bool = False


class TepKetQua(BaseModel):
    duong: str = Field(min_length=1, max_length=600)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    truoc: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')


class KetQuaTep(BaseModel):
    lan_nhan: int
    tep: list[TepKetQua] = Field(default=[], max_length=5000)
    ket_qua: dict = {}


class ThuMucCon(BaseModel):
    ten: str = Field(min_length=1, max_length=300)
    so_pdf: int = 0


class ThuMucDoiTen(BaseModel):
    goc: str = Field(min_length=1, max_length=300)
    so_pdf: int = 0
    con: list[ThuMucCon] = Field(default=[], max_length=2000)


class ThongTinTho(BaseModel):
    loai: list[str] = Field(default=[], max_length=20)
    thu_muc_doi_ten: list[ThuMucDoiTen] = Field(default=[], max_length=50)
    ten_may: str | None = Field(default=None, max_length=100)
    ten_may_nb: str | None = Field(default=None, max_length=100)
    dia_ban: list[Annotated[str, Field(max_length=100)]] | None = Field(default=None, max_length=200)


class DoiTenVao(BaseModel):
    may_tho: int = 0
    goc: str = Field(default='', max_length=300)
    duong_dan: str = Field(default='', max_length=1000)
    ten_may: str = Field(default='', max_length=100)
    thu_muc: str = Field(default='', max_length=300)
    llm: bool = False
    gcn: bool = False
    song_song: int = Field(default=2, ge=1, le=8)
    doc_lai: bool = False
    sua: dict[str, dict] = Field(default={}, max_length=20000)


class SuaMa(BaseModel):
    ma: str | None = Field(default=None, max_length=60)
    doi: bool | None = None


class KeHoachDoiTenVao(BaseModel):
    gcn: bool = False
    sua: dict[str, SuaMa] = Field(default={}, max_length=20000)


class NhatKyVao(BaseModel):
    lan_nhan: int
    dau: int = Field(ge=1)
    dong: list[str] = Field(max_length=MT.CAP_ROW_ONE_BATCH)
    giay_thue: int = Field(default=MT.LEASE_SECONDS_WORKER, ge=30, le=3600)
    tien_do: int | None = Field(default=None, ge=0, le=100)
    thong_bao: str | None = Field(default=None, max_length=500)


class KetQuaOcr(BaseModel):
    lan_nhan: int
    manifest: dict | None = None
    tong_ket: dict | None = None
    thay_bang: bool = False
    bang: dict[str, DoiBang] = {}
    nguon: DoiNguon = DoiNguon()
    ket_qua: dict = {}


def _require_locality(session, id_):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    return locality


def _file_store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    return store


def _require_uploaded_files(session, store, id_, hashes):
    """Tệp người dùng đưa vào chỉ nhận khi đã tải lên Ở ĐỊA BÀN NÀY (POST /dia-ban/{id}/tep/thieu + PUT /dia-ban/{id}/tep/{sha256} —
    routers/don_dkdd.py; kho có tệp từ địa bàn khác vẫn coi là thiếu) → {sha256: số byte}; thiếu → 409 thieu_tep."""
    from trung_tam.routers.don_dkdd import _uploaded_file_ids
    co = _uploaded_file_ids(session, store, id_, set(hashes))
    thieu = sorted(set(hashes) - set(co))
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp chưa tải lên máy chủ — tải tệp lên trước.', thieu=thieu)
    return {s: store.open_file(s).stat().st_size for s in co}


# ------------------------------------------------------------------------------------------------------------ quản trị máy thợ
@router.post('/quan-tri/may-tho')
def cap_khoa(payload: MayThoVao, user: CurrentUser = ADMIN, session: Session = SESSION):
    chuoi, tb = MT.grant_worker_lock(session, user, payload.ten)
    return {'khoa': chuoi, 'thiet_bi': {'id': tb.id, 'ten': tb.ten, 'loai': tb.loai}}


@router.get('/quan-tri/may-tho')
def danh_sach_may_tho(user: CurrentUser = ADMIN, session: Session = SESSION):
    return MT.worker_machines(session)


# ------------------------------------------------------------------------------------------------------------ người dùng
@router.get('/dia-ban/{id_}/ho-so-quet')
def ho_so_quet(id_: int, loai: str = '', don_vi: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    if not don_vi:
        return HQ.units(session, id_)
    return [{'duong': d, 'sha256': s, 'co': c} for d, (s, c) in HQ.read(session, id_, loai or 'gcn', don_vi).items()]


@router.put('/dia-ban/{id_}/ho-so-quet')
def tai_len_ho_so_quet(id_: int, payload: HoSoQuetTaiLen, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Trang Chạy bước OCR (Nơi làm = Máy chủ trung tâm) đưa một thư mục hồ sơ quét chờ OCR của một đơn vị lên — như `day_len
    --ho-so-quet` nhưng cho người có quyền sửa địa bàn. Thêm / thay theo đường dẫn, không gỡ file khác của đơn vị."""
    from trung_tam import nhat_ky
    from trung_tam import so_sach as SS
    _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    cfg, _, _ = SS.error()
    if cau := cfg.unit_error(payload.don_vi):
        raise ApiError(422, INVALID_DATA, cau, truong='don_vi')
    co = _require_uploaded_files(session, _file_store(request), id_, {t.sha256 for t in payload.tep})
    don_vi = cfg.unit_name(payload.don_vi)
    try:
        kq = HQ.write(session, id_, payload.loai, don_vi, [(t.duong, t.sha256, co[t.sha256]) for t in payload.tep], user.user.id)
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, str(e), truong='tep') from None
    if kq['them'] or kq['thay']:
        nhat_ky.write(session, user, 'tai_len', 'ho_so_quet', id_, after={'loai': payload.loai, 'don_vi': don_vi, **kq}, locality_id=id_)
        dong_bo.emit(session, 'sua', 'ho_so_quet', id_, id_, {'loai': payload.loai, 'don_vi': don_vi, **kq})
    return {'don_vi': don_vi, **kq}


@router.put('/dia-ban/{id_}/ho-so-quet/zip')
async def tai_len_zip_ho_so_quet(id_: int, don_vi: str, request: Request, loai: str = 'gcn', ten: str = '', user: CurrentUser = SIGN_IN,
                                 session: Session = SESSION):
    """Trang Chạy bước OCR (bản web): một file .zip hồ sơ quét của một đơn vị → máy chủ giải nén an toàn (HQ.giai_nen_zip: lõi
    ingest.check_zip — đường dẫn tuyệt đối / '..', symlink, quá nhiều mục, zip bomb; chỉ PDF / ảnh, mỗi file ≤ 60 MB) vào kho tệp + hồ sơ
    quét của đơn vị, như Đưa thư mục hồ sơ lên. Thân ≤ CO_ZIP_TOI_DA, ghi ra file tạm theo khúc."""
    from trung_tam import so_sach as SS
    await run_in_threadpool(_require_locality, session, id_)
    await run_in_threadpool(check_permission, session, user, id_, 'sua')
    if loai not in ('gcn', 'ddk'):
        raise ApiError(422, INVALID_DATA, 'Loại phải là gcn hoặc ddk.', truong='loai')
    cfg, _, _ = SS.error()
    if cau := cfg.unit_error(don_vi[:200]):
        raise ApiError(422, INVALID_DATA, cau, truong='don_vi')
    store = _file_store(request)
    qua_lon = ApiError(413, 'tep_qua_lon', f'File ZIP lớn hơn {HQ.MAX_ZIP_SIZE // (1024 * 1024)} MB — chia nhỏ hoặc đưa cả thư mục lên.')
    if (bao_mat.declared_length(request.headers) or 0) > HQ.MAX_ZIP_SIZE:  # Content-Length dạng lạ → đếm byte thực ở than_tam (#1029)
        raise qua_lon
    await run_in_threadpool(release, session)                     # ZIP lớn: không giữ kết nối CSDL trong lúc nhận
    fd = tempfile.NamedTemporaryFile(prefix='banin_zip_', suffix='.zip', delete=False)
    try:
        co = 0
        with fd:
            async for khuc in request.stream():
                co += len(khuc)
                if co > HQ.MAX_ZIP_SIZE:
                    raise qua_lon
                fd.write(khuc)
        if not co:
            raise ApiError(422, INVALID_DATA, 'File rỗng.')
        return await run_in_threadpool(_extract_zip, session, user, store, id_, loai, cfg.unit_name(don_vi[:200]), Path(fd.name), ten[:200])
    finally:
        Path(fd.name).unlink(missing_ok=True)


def _extract_zip(session, user, store, id_, kind, unit, zip_path, zip_name):
    from trung_tam import nhat_ky
    from trung_tam.routers.don_dkdd import _record_upload
    kq = HQ.extract_zip(zip_path, unit, store)
    if kq['loi']:
        raise ApiError(422, INVALID_DATA, kq['loi'], truong='zip')
    if not kq['tep']:
        raise ApiError(422, INVALID_DATA, 'Trong ZIP không có file PDF / ảnh nào dùng được' + (f' ({kq["bo"][0]["ly_do"]})' if kq['bo'] else '') + '.',
                     truong='zip', bo_qua=kq['bo'][:50])
    for _, sha, co in kq['tep']:
        _record_upload(session, user, id_, sha, co)
    try:
        ghi = HQ.write(session, id_, kind, unit, kq['tep'], user.user.id)
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, str(e), truong='zip') from None
    if ghi['them'] or ghi['thay']:
        nhat_ky.write(session, user, 'tai_len', 'ho_so_quet', id_, after={'loai': kind, 'don_vi': unit, 'zip': zip_name, **ghi}, locality_id=id_)
        dong_bo.emit(session, 'sua', 'ho_so_quet', id_, id_, {'loai': kind, 'don_vi': unit, **ghi})
    return {**ghi, 'don_vi': unit, 'so_tep': len(kq['tep']), 'bo_qua': kq['bo'][:50], 'so_bo_qua': len(kq['bo'])}


@router.post('/dia-ban/{id_}/ocr')
def xep_ocr(id_: int, payload: OcrVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ds = MT.queue_ocr(session, user, db, payload.don_vi, payload.loai, payload.ghi_de, payload.ocr_lai, payload.ke_ca_da_lam, payload.so_may, payload.ten_may, payload.workers,
                    payload.sap_xep)
    from trung_tam import nhat_ky
    for v in ds:
        nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': v.tham_so}, locality_id=id_)
    tra = V.job_out(ds[0])
    if len(ds) > 1:
        tra['cac_viec'] = [V.job_out(v) for v in ds]
    return dong_bo.reply(session, replay, 201, tra)


class DayLenVao(BaseModel):
    ten_may: str = Field(default='', max_length=100)


@router.post('/dia-ban/{id_}/day-len')
def xep_day_len(id_: int, payload: DayLenVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    db = _require_locality(session, id_)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = MT.queue_push_up(session, user, db, payload.ten_may)
    from trung_tam import nhat_ky
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': v.tham_so}, locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


@router.get('/dia-ban/{id_}/ocr/tinh-trang')
def tinh_trang_ocr(id_: int, don_vi: str, loai: str = 'gcn', ghi_de: bool = False, ke_ca_da_lam: bool = False, ocr_lai: str = '',
                   user: CurrentUser = SIGN_IN, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    if loai not in ('gcn', 'ddk'):
        raise ApiError(422, INVALID_DATA, 'Loại phải là gcn hoặc ddk.', truong='loai')
    return MT.ocr_status(session, db, don_vi[:200], loai, ghi_de, ke_ca_da_lam, [s for s in ocr_lai.split(',') if s.strip()][:500])


class TaoLaiVao(BaseModel):
    phien: str = Field(min_length=1, max_length=120)


@router.post('/dia-ban/{id_}/ocr/tao-lai')
def xep_tao_lai(id_: int, payload: TaoLaiVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = MT.queue_recreate(session, user, db, payload.phien)
    from trung_tam import nhat_ky
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': v.tham_so}, locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


# ------------------------------------------------------------------------------------------------------------ máy thợ
@router.get('/tho/viec/{id_}/goi')
def goi_vung_tam(id_: int, lan_nhan: int, request: Request, user: CurrentUser = ADMIN, session: Session = SESSION):
    v = V._held(session, user.device.id, id_, lan_nhan)
    if v.loai not in (MT.KIND_OCR, *MT.RUN_ON_TREE):
        raise ApiError(422, INVALID_DATA, 'Việc này không có gói vùng tạm.')
    if v.loai == MT.KIND_OCR:
        MT.normalize_ocr_job(session, v)                 # việc do Tiếp nhận / Nhập đơn xếp: tệp kèm việc → hồ sơ quét của thôn
    session.commit()                                      # nhả khóa dòng việc của _dang_giu trước khi dựng gói (vài giây)
    v = session.get(M.Job, id_)
    with tempfile.TemporaryDirectory(prefix='banin_goi_') as tam:
        goc = Path(tam) / 'goc'
        tho = (MT.build_ocr_package if v.loai == MT.KIND_OCR else MT.build_step_package)(session, v, goc)
        if v.loai == MT.KIND_OCR and isinstance((v.tham_so or {}).get('nhom'), list) and request.app.state.file_store is not None:
            MT.write_batch_original(session, request.app.state.file_store, v)        # bản manifest / tong_ket lúc dựng — gộp ba chiều khi lô báo xong
            session.commit()
        fd = tempfile.NamedTemporaryFile(prefix='banin_goi_', suffix='.zip', delete=False)
        with fd, zipfile.ZipFile(fd, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for f in sorted(goc.rglob('*')):
                if f.is_file():
                    z.write(f, f.relative_to(goc).as_posix())
    session.rollback()
    MT.write_package_file(session, id_, [t['sha256'] for t in tho['tep']])     # khóa máy thợ chỉ tải được đúng các tệp này (GET /tho/tep/{sha256})
    session.commit()
    return FileResponse(fd.name, media_type='application/zip', filename=f'viec_{id_}.zip',
                        headers={'Cache-Control': 'private, no-store, no-transform', 'X-Content-Type-Options': 'nosniff'},
                        background=BackgroundTask(Path(fd.name).unlink, missing_ok=True))


@router.get('/tho/tep/{sha256}')
def tai_tep(sha256: str, request: Request, user: CurrentUser = ADMIN, session: Session = SESSION):
    store = _file_store(request)
    if user.device.loai == 'tho' and not MT.held_job_file(session, user.device.id, sha256):
        raise ApiError(403, INSUFFICIENT_PERMISSION, MT.MESSAGE_FILE_NO_OF_JOB)       # không nói tệp có trong kho hay không
    if user.device.loai == 'tho' and viec_tam.only_via_form(session, user.device.id, sha256):
        # việc đọc phiếu chỉ lấy ảnh người dùng vừa gửi (thư mục tạm), không bao giờ một tệp của kho tệp thường
        p = viec_tam.path(store.root, sha256)
        if p is None or p.is_symlink() or not p.is_file():
            raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có tệp này.')
        return FileResponse(p, media_type='application/octet-stream',
                            headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})
    try:
        duong = store.open_file(sha256)
    except ValueError:
        raise ApiError(422, INVALID_DATA, 'sha256 sai dạng.', truong='sha256') from None
    except NoFile:
        # tệp của việc đọc phiếu đang làm nằm ở thư mục tạm <kho>/.viec_tam/ (trung_tam/viec_tam.py — không vào kho tệp thường)
        if (duong := viec_tam.job_file(session, store.root, sha256)) is None:
            raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có tệp này.') from None
    return FileResponse(duong, media_type='application/octet-stream',
                        headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


@router.post('/tho/viec/{id_}/ocr-xong')
def ocr_xong(id_: int, payload: KetQuaOcr, request: Request, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    try:
        v = MT.apply_ocr_result(session, user, id_, payload.lan_nhan, payload.model_dump(), store=request.app.state.file_store)
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, f'Kết quả gửi lên sai dạng: {e}') from None
    return dong_bo.reply(session, replay, 200, V.job_out(v))


@router.post('/tho/viec/{id_}/tep-xong')
def tep_xong(id_: int, payload: KetQuaTep, request: Request, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    store = _file_store(request)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    thieu = sorted({t.sha256 for t in payload.tep if not store.has_file(t.sha256)})
    if thieu:
        raise ApiError(409, 'thieu_tep', f'{len(thieu)} tệp kết quả chưa có trong kho tệp — tải tệp lên trước.', thieu=thieu)
    try:
        v = MT.apply_file_result(session, user, id_, payload.lan_nhan, [(t.duong, t.sha256, store.open_file(t.sha256).stat().st_size, t.truoc) for t in payload.tep],
                              payload.ket_qua, store)
    except ValueError as e:
        raise ApiError(422, INVALID_DATA, f'Kết quả gửi lên sai dạng: {e}') from None
    return dong_bo.reply(session, replay, 200, V.job_out(v))


@router.post('/tho/viec/{id_}/nhat-ky')
def nhat_ky_tho(id_: int, payload: NhatKyVao, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Máy thợ gửi một lô nhật ký kèm gia hạn. Không Idempotency-Key: gửi lại một lô thì máy chủ bỏ phần đã nhận theo số dòng."""
    return V.job_out(MT.write_log_direct(session, user, id_, payload.lan_nhan, payload.dau, payload.dong, payload.giay_thue, payload.tien_do, payload.thong_bao))


@router.get('/viec/{id_}/nhat-ky-truc-tiep')
def nhat_ky_truc_tiep(id_: int, sau: int = Query(0, ge=0), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    v = session.get(M.Job, id_)
    if v is None:
        raise ApiError(404, NOT_FOUND, 'Không có việc này.')
    check_permission(session, user, v.dia_ban_id, 'xem')
    return MT.read_log_direct(v, sau)


@router.get('/dia-ban/{id_}/tep')
def cay_tep(id_: int, tien_to: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    from trung_tam import tep_dia_ban as TDB
    _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    return [{'duong': d, **x} for d, x in TDB.read(session, id_, tien_to).items()]


CLASSIFICATION_RE = re.compile(r'^dot/([^/]+)/phan_loai/PHAN_LOAI_DAT\.xlsx$')


def _download_header(filename: str) -> str:
    """Header tải file cây tệp địa bàn — dựng chung ở trung_tam/dau_tep.py (RFC 5987, #1041)."""
    return file_name_prefix(filename)


@router.get('/dia-ban/{id_}/tep/tai')
def tai_tep_dia_ban(id_: int, duong: str, request: Request, phu_quy_chu: bool = False, user: CurrentUser = SIGN_IN,
                    session: Session = SESSION):
    """Tải một file của cây tệp. phu_quy_chu=true với danh sách phân loại của một phiên → bản phủ quy chủ (như Google Sheet của phiên)."""
    from trung_tam import nhat_ky
    from trung_tam import tep_dia_ban as TDB
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    r = TDB.one_file(session, id_, duong)
    if r is None:
        raise ApiError(404, NOT_FOUND, 'Địa bàn không có file này trên máy chủ.')
    m = CLASSIFICATION_RE.match(r[0]) if phu_quy_chu else None
    nhat_ky.write(session, user, 'tai_ve', 'tep_dia_ban', id_, after={'tep': r[0], **({'phu_quy_chu': True} if m else {})}, locality_id=id_)
    try:
        if m:
            from trung_tam import phan_loai_sheet as PLS
            b = PLS.overlay_copy(_file_store(request), session, db, m.group(1), r[1])
            return Response(b, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            headers={'Content-Disposition': _download_header(Path(r[0]).name),
                                     'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})
        f = _file_store(request).open_file(r[1])
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có tệp này.') from None
    # Không dùng filename= của FileResponse (chỉ filename* khi tên có dấu, thiếu bản ASCII dự phòng
    # theo docs/quy-uoc-ten-file.md — ví dụ "<thôn> phân loại đất.xlsx" của Bước 1 tách theo thôn).
    return FileResponse(f, media_type='application/octet-stream',
                        headers={'Content-Disposition': _download_header(Path(r[0]).name),
                                 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


EXCEL_NAME_RE = re.compile(r'[^/\\:*?"<>|\x00-\x1f]{1,200}\.(xlsx|xlsm|xls)', re.I)
MAX_EXCEL_BYTES = 60 * 1024 * 1024


@router.put('/dia-ban/{id_}/tep-excel')
async def tai_len_excel(id_: int, ten: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Người dùng (trang Chạy bước Excel, Nơi làm = Máy chủ trung tâm) đưa một file TDP lên cây tệp dau_vao/excel/<ten> của địa bàn — đầu
    vào Bước 1 chạy trên máy chủ. Trùng tên thì thay."""
    await run_in_threadpool(_require_locality, session, id_)
    await run_in_threadpool(check_permission, session, user, id_, 'sua')
    ten = ten.strip()
    if not EXCEL_NAME_RE.fullmatch(ten) or ten.startswith('.'):
        raise ApiError(422, INVALID_DATA, 'Chỉ nhận file Excel (.xlsx, .xlsm, .xls); tên file không chứa / \\ : * ? " < > |.', truong='ten')
    qua_lon = ApiError(413, 'tep_qua_lon', f'File lớn hơn {MAX_EXCEL_BYTES // (1024 * 1024)} MB.')
    if (bao_mat.declared_length(request.headers) or 0) > MAX_EXCEL_BYTES:  # Content-Length dạng lạ → đếm byte thực ở than_tam (#1029)
        raise qua_lon
    await run_in_threadpool(release, session)
    async with TL.temp_body(request, MAX_EXCEL_BYTES, qua_lon) as (tam, co_than, sha):   # #1029: theo khúc, băm trong lúc nhận
        if not co_than:
            raise ApiError(422, INVALID_DATA, 'File rỗng.')
        co, _ = await run_in_threadpool(lambda: _file_store(request).receive_file(sha, TL.chunks(tam)))
    return await run_in_threadpool(_record_excel, session, user, id_, f'dau_vao/excel/{ten}', sha, co)


def _record_excel(session, user, id_, path, sha, size):
    from trung_tam import nhat_ky
    from trung_tam import tep_dia_ban as TDB
    check_permission(session, user, id_, 'sua')
    kq = TDB.write(session, id_, [(path, sha, size)], user.user.id)
    nhat_ky.write(session, user, 'tai_len', 'tep_dia_ban', path, after={'sha256': sha, **kq}, locality_id=id_)
    return {'duong': path, 'sha256': sha, 'co': size, **kq}


@router.get('/dia-ban/{id_}/buoc-1/ngu-canh')
def ngu_canh_buoc_1(id_: int, request: Request, moi: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    return MT.step1_context(session, request.app.state.file_store, db, moi[:600])


@router.post('/dia-ban/{id_}/buoc-1/kiem')
def kiem_buoc_1(id_: int, payload: Buoc1Vao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'xem')
    return MT.check_step1(session, db, request.app.state.file_store, **payload.model_dump())


@router.post('/dia-ban/{id_}/buoc-0')
def kiem_tra_buoc_0(id_: int, payload: Buoc0Vao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Bước 0 — Kiểm tra (luồng Excel) trên máy chủ, đồng bộ (vài giây — hàm thường nên FastAPI chạy ở luồng riêng). Quyền như xếp Bước 1."""
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    return MT.check_step0(session, db, request.app.state.file_store, **payload.model_dump())


@router.post('/dia-ban/{id_}/buoc-1')
def xep_buoc_1(id_: int, payload: Buoc1Xep, request: Request, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = MT.queue_step1(session, user, db, request.app.state.file_store, **payload.model_dump())
    from trung_tam import nhat_ky
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': v.tham_so}, locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


class PhienVao(BaseModel):
    dot: str = Field(min_length=1, max_length=200)


@router.post('/dia-ban/{id_}/buoc-1/google-sheet')
def google_sheet_phan_loai(id_: int, payload: PhienVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Mở danh sách phân loại: Sheet cố định của phiên mang bản PHAN_LOAI_DAT.xlsx đang có phủ quy chủ, Gmail người bấm được quyền xem
    → {url} (trung_tam/phan_loai_sheet.py)."""
    from trung_tam import bao_cao_drive as BCD
    from trung_tam import nhat_ky
    db, dot = _require_locality(session, id_), payload.dot.strip()
    check_permission(session, user, id_, 'xem')

    def lam():
        dr, id_s = _classification_sheet(request, session, db, dot)
        return id_s, BCD.add_viewer(request.app.state.engine, dr, id_s, user.user.email, send_mail=False)
    id_s, moi = _classification_drive_call(lam)
    if moi:
        nhat_ky.write(session, user, 'them', 'phan_loai_chia_se', id_, after={'phien': dot, 'email': user.user.email, 'tu_mo': True}, locality_id=id_)
    return {'url': BCD.url(id_s)}


def _classification_drive_call(func):
    from trung_tam.routers.tien_do_bao_cao_ngay import _drive_call
    return _drive_call(func)


def _classification_sheet(request, session, locality, batch):
    """(DriveRest, id Sheet) của danh sách phân loại phiên `dot` — Sheet đã mang đúng bản phủ hiện có. Phiên chưa có danh sách → 404;
    chưa nối Drive → 503."""
    from trung_tam import phan_loai_sheet as PLS
    from trung_tam import tep_dia_ban as TDB
    r = TDB.one_file(session, locality.id, PLS.path_of(batch))
    if r is None:
        raise ApiError(404, 'chua_co_phan_loai', 'Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.')
    if getattr(request.app.state, 'drive_store', None) is None:
        raise ApiError(503, 'chua_co_drive', 'Máy chủ chưa nối Google Drive nên chưa mở được trên Google Sheets — báo quản trị viên.')
    store, dr = _file_store(request), request.app.state.drive_store()
    try:
        id_s = PLS.sync(dr, store, session, locality, batch, r[1])
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có file danh sách phân loại này.') from None
    PLS.opened(session, locality.id, batch)
    return dr, id_s


class ChiaSePhanLoai(BaseModel):
    email: str = Field(min_length=3, max_length=320)


@router.get('/dia-ban/{id_}/buoc-1/google-sheet/chia-se')
def chia_se_phan_loai(id_: int, dot: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Những Gmail xem được Google Sheet danh sách phân loại của phiên (chủ — tài khoản kho — đứng đầu) + link."""
    from trung_tam import bao_cao_drive as BCD
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')

    def lam():
        dr, id_s = _classification_sheet(request, session, db, dot.strip())
        return id_s, BCD.viewer(dr, id_s)
    id_s, nguoi = _classification_drive_call(lam)
    return {'url': BCD.url(id_s), 'nguoi': nguoi}


@router.post('/dia-ban/{id_}/buoc-1/google-sheet/chia-se')
def them_chia_se_phan_loai(id_: int, dot: str, payload: ChiaSePhanLoai, request: Request, user: CurrentUser = SIGN_IN,
                           session: Session = SESSION):
    """Cho một Gmail quyền XEM Google Sheet danh sách phân loại (Google gửi thư báo kèm link). Đã có quyền → không đổi gì."""
    from trung_tam import bao_cao_drive as BCD
    from trung_tam import nhat_ky
    db, dot = _require_locality(session, id_), dot.strip()
    check_permission(session, user, id_, 'sua')
    email = payload.email.strip().lower()
    if not BCD.EMAIL.match(email):
        raise ApiError(422, INVALID_DATA, 'Địa chỉ Gmail không hợp lệ.', truong='email')

    def lam():
        dr, id_s = _classification_sheet(request, session, db, dot)
        return BCD.add_viewer(request.app.state.engine, dr, id_s, email, send_mail=True)
    if not _classification_drive_call(lam):
        return {'cau': f'{email} đã xem được Google Sheet này.'}
    nhat_ky.write(session, user, 'them', 'phan_loai_chia_se', id_, after={'phien': dot, 'email': email}, locality_id=id_)
    return {'cau': f'Đã chia sẻ Google Sheet cho {email} (quyền xem) — Google gửi thư kèm link tới địa chỉ này.'}


@router.delete('/dia-ban/{id_}/buoc-1/google-sheet/chia-se')
def bo_chia_se_phan_loai(id_: int, dot: str, email: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Bỏ quyền xem Google Sheet danh sách phân loại của một Gmail. Không có trong danh sách (hay là chủ Sheet) → 404."""
    from trung_tam import bao_cao_drive as BCD
    from trung_tam import nhat_ky
    db, dot = _require_locality(session, id_), dot.strip()
    check_permission(session, user, id_, 'sua')
    email = email.strip().lower()

    def lam():
        dr, id_s = _classification_sheet(request, session, db, dot)
        return BCD.remove_viewer(request.app.state.engine, dr, id_s, email)
    if not _classification_drive_call(lam):
        raise ApiError(404, NOT_FOUND, f'{email} không có trong danh sách chia sẻ.')
    nhat_ky.write(session, user, 'xoa', 'phan_loai_chia_se', id_, before={'phien': dot, 'email': email}, locality_id=id_)
    return {'cau': f'Đã bỏ quyền xem của {email}.'}


@router.put('/tho/thong-tin')
def thong_tin_tho(payload: ThongTinTho, user: CurrentUser = ADMIN, session: Session = SESSION):
    tb = MT.save_info(session, user, payload.model_dump(exclude_none=True))
    return {'id': tb.id, 'ten': tb.ten}


@router.get('/may-tho/doi-ten')
def may_tho_doi_ten(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return MT.rename_worker_machines(session)


@router.get('/may-tho/cua-toi')
def may_tho_cua_toi(ten_may: str = '', cung_may: bool = False, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return MT.worker_machine_status(session, user, ten_may[:100], cung_may)


def _queue_rename(kind, id_, payload, user, replay, session):
    db = _require_locality(session, id_)
    check_permission(session, user, id_, 'sua')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    if not payload.duong_dan and not payload.goc:
        raise ApiError(422, INVALID_DATA, 'Chọn thư mục cần đổi tên.', truong='goc')
    v = MT.queue_rename(session, user, db, kind, payload.may_tho, payload.goc, payload.thu_muc, payload.llm, payload.gcn, payload.song_song, payload.sua, payload.doc_lai,
                       payload.duong_dan, payload.ten_may)
    from trung_tam import nhat_ky
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': {k: x for k, x in v.tham_so.items() if k != 'sua'}},
                locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


@router.post('/dia-ban/{id_}/doi-ten/doc')
def doi_ten_doc(id_: int, payload: DoiTenVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    return _queue_rename(MT.KIND_RENAME_READ, id_, payload, user, replay, session)


@router.post('/dia-ban/{id_}/doi-ten/doi')
def doi_ten_doi(id_: int, payload: DoiTenVao, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    return _queue_rename(MT.KIND_RENAME_CHANGE, id_, payload, user, replay, session)


@router.post('/viec/{id_}/doi-ten/ke-hoach')
def ke_hoach_doi_ten(id_: int, payload: KeHoachDoiTenVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Bảng kế hoạch đổi tên của một việc đọc mã / đổi tên đã xong, tính lại theo ô sửa của trang (không ghi gì, không xếp việc)."""
    v = session.get(M.Job, id_)
    if v is None:
        raise ApiError(404, NOT_FOUND, 'Không có việc này.')
    check_permission(session, user, v.dia_ban_id, 'xem')
    return MT.rename_plan(v, payload.gcn, {k: s.model_dump(exclude_none=True) for k, s in payload.sua.items()})


@router.get('/viec/{id_}/anh/{sha256}')
def anh_ke_hoach(id_: int, sha256: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    v = session.get(M.Job, id_)
    if v is None:
        raise ApiError(404, NOT_FOUND, 'Không có việc này.')
    check_permission(session, user, v.dia_ban_id, 'xem')
    if sha256 not in {d.get('anh') for d in (v.ket_qua or {}).get('ke_hoach') or ()}:
        raise ApiError(404, NOT_FOUND, 'Kế hoạch của việc này không có ảnh đó.')
    try:
        f = _file_store(request).open_file(sha256)
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có ảnh này.') from None
    return FileResponse(f, media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400',
                        'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': 'sandbox'})  # #1033: ảnh inline không chạy script khi mở trực tiếp


@router.post('/dia-ban/{id_}/ban-do/doc')
def xep_doc_ban_do(id_: int, payload: DocBanDoVao, user: CurrentUser = ADMIN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    """Đọc DGN chỉ ở trang Quản trị → Bộ bản đồ (16/11/2026) nên chỉ quản trị viên xếp được."""
    db = _require_locality(session, id_)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    v = MT.queue_read_map(session, user, db, payload.bo, payload.dgn, payload.ghi_de)
    from trung_tam import nhat_ky
    nhat_ky.write(session, user, 'them', 'viec', v.id, after={'loai': v.loai, 'tham_so': v.tham_so}, locality_id=id_)
    return dong_bo.reply(session, replay, 201, V.job_out(v))


DGN_NAME_RE = re.compile(r'[^/\\:*?"<>|\x00-\x1f]{1,200}\.dgn', re.I)


@router.put('/dia-ban/{id_}/ban-do/dgn')
def tai_len_dgn(id_: int, payload: DgnVao, request: Request, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Trang Quản trị → Bộ bản đồ (Nơi làm = Máy chủ trung tâm, chỉ quản trị viên) đưa file .dgn của một bộ lên cây tệp
    dau_vao/ban_do/<bộ>/ — như `day_len --tep dau_vao/ban_do/<bộ>`. Trùng tên thì thay."""
    from sqlalchemy import select

    from trung_tam import nhat_ky
    from trung_tam import tep_dia_ban as TDB
    _require_locality(session, id_)
    if session.execute(select(M.MapSet.id).where(M.MapSet.dia_ban_id == id_, M.MapSet.ma == payload.bo, M.MapSet.bo_luc.is_(None))).scalar() is None:
        raise ApiError(422, INVALID_DATA, f'Chưa có bộ bản đồ "{payload.bo}" trên máy chủ — quản trị viên đẩy danh sách bộ lên trước.', truong='bo')
    sai = [t.ten for t in payload.tep if not DGN_NAME_RE.fullmatch(t.ten.strip()) or t.ten.strip().startswith('.')]
    if sai:
        raise ApiError(422, INVALID_DATA, f'Chỉ nhận file .dgn; tên file không chứa / \\ : * ? " < > | ({", ".join(sai[:3])}).', truong='tep')
    co = _require_uploaded_files(session, _file_store(request), id_, {t.sha256 for t in payload.tep})
    tep = [(f'dau_vao/ban_do/{payload.bo}/{t.ten.strip()}', t.sha256, co[t.sha256]) for t in payload.tep]
    kq = TDB.write(session, id_, tep, user.user.id)
    if kq['them'] or kq['thay']:
        nhat_ky.write(session, user, 'tai_len', 'tep_dia_ban', id_, after={'bo': payload.bo, **kq, 'tep': [d for d, _, _ in tep][:50]}, locality_id=id_)
        dong_bo.emit(session, 'sua', 'tep_dia_ban', id_, id_, kq)
    return {'bo': payload.bo, **kq}
