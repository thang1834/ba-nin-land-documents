"""Phiếu kê thửa của trang Nhập đơn trên bản web (24/11/2026) — cùng khuôn POST /api/nhap-don/phieu-ke-thua* của 8501
(ui/api/routers/nhap_don_phieu.py), mã chung ui/core/phieu_ke_thua.py.

POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua        quyền xem — {ho_ten, so_trang} → {html, ten_file} (phiếu trắng để in)
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/word   quyền xem — .docx
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/pdf    quyền xem — PDF A4 (Chromium như PDF đơn — nhap_don._pdf)
POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc    quyền sửa — multipart tep (ảnh / PDF phiếu đã ghi) → {dong, nguon, canh_bao,
                                                        so_trang}: RapidOCR của máy chủ trước (như đọc mã bìa Tiếp nhận), ô không
                                                        chắc mới gửi model OCR theo config.LLM_PROVIDERS (27/11/2026 — không có
                                                        khóa thì giữ kết quả RapidOCR).
                                                        Mỗi lúc tối đa DOC_CUNG_LUC lượt đọc; chờ quá DOC_CHO_GIAY → 503 ban.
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
from trung_tam.csdl import PHIEN, nha
from trung_tam.loi import LoiApi
from trung_tam.routers import nhap_don as ND
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

router = APIRouter(prefix='/api/v1')
DOC_CUNG_LUC = 2                        # lượt đọc phiếu cùng lúc (RapidOCR ~10 giây / trang trên máy 2 OCPU)
DOC_CHO_GIAY = 60
_DOC = threading.BoundedSemaphore(DOC_CUNG_LUC)


def _pk():
    RS.loi()
    from core import phieu_ke_thua
    return phieu_ke_thua


class Phieu(BaseModel):
    ho_ten: str = Field('', max_length=200)
    so_trang: int | None = Field(None, ge=1, le=10)         # bỏ trống → phieu_ke_thua.SO_TRANG_MAC_DINH (một tờ hai mặt)


def _doc(than):
    PK = _pk()
    return PK.tao_phieu(than.ho_ten, than.so_trang), PK.ten_file(than.ho_ten)


def _html(doc, ten):
    return ND.loi()[0].html_don(doc, ten.removesuffix('.docx'), phong='Times New Roman')


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua')
def phieu(id_: int, than: Phieu, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    ND._dia_ban(phien, ai, id_, 'xem')
    doc, ten = _doc(than)
    return JSONResponse({'html': _html(doc, ten), 'ten_file': ten}, headers=ND.KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/word')
def word(id_: int, than: Phieu, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    ND._dia_ban(phien, ai, id_, 'xem')
    doc, ten = _doc(than)
    DD = ND.loi()[0]
    return ND._tai(DD.docx_bytes(doc), DD.MIME_DOCX, ten, 'Phieu_ke_thua.docx')


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/pdf')
def pdf(id_: int, than: Phieu, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    ND._dia_ban(phien, ai, id_, 'xem')
    doc, ten = _doc(than)
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return ND._tai(ND._pdf(_html(doc, ten_pdf)), 'application/pdf', ten_pdf, 'Phieu_ke_thua.pdf')


class _DocVao(TL.Form):
    tep: list[UploadFile]


@router.post('/dia-ban/{id_}/nhap-don/phieu-ke-thua/doc')
async def doc_phieu(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Quyền sửa địa bàn kiểm TRƯỚC khi nhận tệp; PDF giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11 — trung_tam/tai_len,
    trung_tam/giai_ma)."""
    await run_in_threadpool(ND._dia_ban, phien, ai, id_, 'sua')
    await run_in_threadpool(nha, phien)
    async with TL.nhan(request, _DocVao) as vao:
        return await run_in_threadpool(_doc_phieu, phien, ai, id_, vao.tep)


def _doc_phieu(phien, ai, id_, tep):
    PK = _pk()
    cac_tep = PK.doc_tep([t.file for t in tep])
    if not _DOC.acquire(timeout=DOC_CHO_GIAY):
        raise LoiApi(503, 'ban', 'Máy chủ đang đọc nhiều phiếu cùng lúc — thử lại sau ít phút.')
    try:
        kq = PK.doc_phieu(cac_tep, mo=GM.anh_trang_phieu)
    except PK.LoiPhieu as e:
        raise LoiApi(e.trang_thai, e.ma, str(e), **({'truong': 'tep'} if e.ma == 'du_lieu_sai' else {})) from None
    except LoiApi:                                      # 503 qua_tai: đủ tiến trình con giải mã PDF đang chạy
        raise
    except Exception as e:  # noqa: BLE001 — lỗi lạ khi đọc: câu tiếng Việt, không 500
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được phiếu: {ND.loi()[2].cau_loi(e)}') from None
    finally:
        _DOC.release()
    NK.ghi(phien, ai, 'doc', 'phieu_ke_thua', sau={'so_trang': kq.get('so_trang'), 'so_dong': len(kq.get('dong') or [])}, dia_ban_id=id_)
    return JSONResponse(kq, headers=ND.KHONG_LUU)
