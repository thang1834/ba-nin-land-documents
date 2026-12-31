"""Phiếu kê thửa của trang Nhập đơn trên bản web (24/11/2026) — cùng khuôn POST /api/nhap-don/phieu-ke-thua* của 8501
(ui/api/routers/nhap_don_phieu.py), mã chung ui/core/phieu_ke_thua.py.

POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua        quyền xem — {ho_ten, so_trang} → {html, ten_file} (phiếu trắng để in)
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/word   quyền xem — .docx
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/pdf    quyền xem — PDF A4 (Chromium như PDF đơn — nhap_don._pdf)
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc    quyền sửa — multipart tep (ảnh / PDF phiếu đã ghi) → {dong, nguon, canh_bao,
                                                        so_trang}: RapidOCR của máy chủ trước (như đọc mã bìa Tiếp nhận), ô không
                                                        chắc mới gửi model OCR theo config.LLM_PROVIDERS (27/11/2026 — không có
                                                        khóa thì giữ kết quả RapidOCR).
                                                        Mỗi lúc tối đa MAX_CONCURRENT_READS lượt đọc; chờ quá READ_WAIT_SECONDS → 503 ban.
Không ghi gì vào CSDL / kho tệp ngoài một dòng nhật ký mỗi lượt đọc (số trang, số dòng — không nội dung, 27/11/2026), ảnh chỉ trong
bộ nhớ + thư mục tạm của lần đọc; trả lời no-store.
Bản Rust (rust/crates/may_chu/src/tuyen_ghi/nhap_don_phieu.rs): phiếu HTML (tuyến đầu) và PDF (Chromium — pdf_in.rs) — chữ / kích
thước của phiếu lấy từ core/phieu_ke_thua qua bang_py.py (đổi hằng ở đó thì chạy lại); Word (crate docx — trùng sau chuẩn hóa XML C14N).
Đọc phiếu: bản Rust (tuyen_ghi/nhap_don_doc_phieu.rs, 02/12/2026) KHÁC bản này — không đọc mà xếp việc `doc_phieu` cho máy thợ Rust
(202 {viec}; không có máy thợ đang chạy nhận việc đó → 409 chua_co_may_tho), ảnh ở <kho>/.viec_tam/ (trung_tam/viec_tam.py); chỉ bật bằng
dòng đích danh `rust POST …/phieu-ke-thua/doc` trong cua_tuyen.txt. Không bật thì bản này đọc ngay như cũ."""

import threading

from fastapi import APIRouter, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import giai_ma as GM
from trung_tam import nhat_ky as NK
from trung_tam import ra_soat as RS
from trung_tam import tai_len as TL
from trung_tam.csdl import SESSION, release
from trung_tam.loi import ApiError
from trung_tam.routers import nhap_don as ND
from trung_tam.xac_thuc import SIGN_IN, CurrentUser

router = APIRouter(prefix='/api/v1')
MAX_CONCURRENT_READS = 2                        # lượt đọc phiếu cùng lúc (RapidOCR ~10 giây / trang trên máy 2 OCPU)
READ_WAIT_SECONDS = 60
_READ_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_READS)


def _form_module():
    RS.error()
    from core import phieu_ke_thua
    return phieu_ke_thua


class Phieu(BaseModel):
    ho_ten: str = Field('', max_length=200)
    so_trang: int | None = Field(None, ge=1, le=10)         # bỏ trống → phieu_ke_thua.DEFAULT_PAGES (một tờ hai mặt)


def _render_form(payload):
    PK = _form_module()
    return PK.create_sheet(payload.ho_ten, payload.so_trang), PK.file_name(payload.ho_ten)


def _form_html(document, name):
    return ND.error()[0].form_html(document, name.removesuffix('.docx'), font='Times New Roman')


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua')
def phieu(id_: int, payload: Phieu, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ND._require_locality(session, user, id_, 'xem')
    document, name = _render_form(payload)
    return JSONResponse({'html': _form_html(document, name), 'ten_file': name}, headers=ND.NO_STORE_HEADERS)


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/word')
def word(id_: int, payload: Phieu, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ND._require_locality(session, user, id_, 'xem')
    document, name = _render_form(payload)
    core = ND.error()[0]
    return ND._download_response(core.docx_bytes(document), core.MIME_DOCX, name, 'Phieu_ke_thua.docx')


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/pdf')
def pdf(id_: int, payload: Phieu, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ND._require_locality(session, user, id_, 'xem')
    document, name = _render_form(payload)
    pdf_name = name.removesuffix('.docx') + '.pdf'
    return ND._download_response(ND._html_to_pdf(_form_html(document, pdf_name)), 'application/pdf', pdf_name, 'Phieu_ke_thua.pdf')


class _ReadForm(TL.Form):
    tep: list[UploadFile]


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/doc')
async def doc_phieu(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Quyền sửa địa bàn kiểm TRƯỚC khi nhận tệp; PDF giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11 — trung_tam/tai_len,
    trung_tam/giai_ma)."""
    await run_in_threadpool(ND._require_locality, session, user, id_, 'sua')
    await run_in_threadpool(release, session)
    async with TL.receive(request, _ReadForm) as form:
        return await run_in_threadpool(_read_form, session, user, id_, form.tep)


def _read_form(session, user, id_, files):
    PK = _form_module()
    file_streams = PK.read_uploads([upload.file for upload in files])
    if not _READ_SEMAPHORE.acquire(timeout=READ_WAIT_SECONDS):
        raise ApiError(503, 'ban', 'Máy chủ đang đọc nhiều phiếu cùng lúc — thử lại sau ít phút.')
    try:
        result = PK.read_sheet(file_streams, decoder=GM.form_page_image)
    except PK.ParcelSheetError as error:
        raise ApiError(error.status, error.code, str(error), **({'truong': 'tep'} if error.code == 'du_lieu_sai' else {})) from None
    except ApiError:                                      # 503 qua_tai: đủ tiến trình con giải mã PDF đang chạy
        raise
    except Exception as error:  # noqa: BLE001 — lỗi lạ khi đọc: câu tiếng Việt, không 500
        raise ApiError(422, 'khong_doc_duoc', f'Không đọc được phiếu: {ND.error()[2].message_from_error(error)}') from None
    finally:
        _READ_SEMAPHORE.release()
    NK.write(session, user, 'doc', 'phieu_ke_thua', after={'so_trang': result.get('so_trang'), 'so_dong': len(result.get('dong') or [])}, locality_id=id_)
    return JSONResponse(result, headers=ND.NO_STORE_HEADERS)
