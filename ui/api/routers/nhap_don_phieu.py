"""Phiếu kê thửa của trang Nhập đơn (24/11/2026 — core/phieu_ke_thua.py; máy chủ trung tâm cùng khuôn: trung_tam/routers/nhap_don_phieu.py).

POST /api/nhap-don/phieu-ke-thua        {ho_ten, so_trang} → {html, ten_file}: phiếu trắng để in (html_don như đơn — khung in của trang)
POST /api/nhap-don/phieu-ke-thua/word   cùng thân → .docx
POST /api/nhap-don/phieu-ke-thua/pdf    cùng thân → PDF A4 (Edge / Chrome không giao diện như PDF đơn)
POST /api/nhap-don/phieu-ke-thua/doc    multipart tep (ảnh JPEG / PNG hoặc PDF phiếu đã ghi, một hay nhiều tệp, ≤ TEP_TOI_DA cả lần) →
                                        {dong: [{trang, stt, to, thua, nghi}], nguon, canh_bao, so_trang}: đọc Tờ / Thửa bằng model OCR
                                        (config.LLM_PROVIDERS), không được thì RapidOCR. Chỉ đọc, không ghi gì; ảnh không vào log.
Không cần đơn đã lưu hay phiên đơn. Lỗi tệp → 415 / 413 / 422 câu tiếng Việt."""

from core import don_dang_ky as DD
from core import phieu_ke_thua as PK
from core import thong_bao
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field

from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc
from api.routers.nhap_don import _pdf, _tai

router = APIRouter(prefix='/api/nhap-don/phieu-ke-thua', tags=['nhap-don'])
GIOI_HAN_THAN = {'/api/nhap-don/phieu-ke-thua/doc': PK.TEP_TOI_DA + 1024 ** 2}


class Phieu(BaseModel):
    ho_ten: str = Field('', max_length=200)
    so_trang: int = Field(1, ge=1, le=PK.SO_TRANG_TOI_DA)


def _doc(than):
    doc = PK.tao_phieu(than.ho_ten, than.so_trang)
    return doc, PK.ten_file(than.ho_ten)


def _html(doc, ten):
    return DD.html_don(doc, ten.removesuffix('.docx'), phong='Times New Roman')


@router.post('')
def phieu(than: Phieu, nc: NC = Depends(nc_doc())):
    doc, ten = _doc(than)
    return {'html': _html(doc, ten), 'ten_file': ten}


@router.post('/word')
def word(than: Phieu, nc: NC = Depends(nc_doc())):
    doc, ten = _doc(than)
    return _tai(DD.docx_bytes(doc), DD.MIME_DOCX, ten, 'Phieu_ke_thua.docx')


@router.post('/pdf')
def pdf(than: Phieu, nc: NC = Depends(nc_doc(giu_khoa=False))):
    doc, ten = _doc(than)
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return _tai(_pdf(_html(doc, ten_pdf)), 'application/pdf', ten_pdf, 'Phieu_ke_thua.pdf')


def loi_phieu(e):
    """PK.LoiPhieu → LoiApi (câu của lõi, mã + mã HTTP của lỗi)."""
    return LoiApi(e.trang_thai, e.ma, str(e), **({'truong': 'tep'} if e.ma == 'du_lieu_sai' else {}))


@router.post('/doc')
def doc_phieu(tep: list[UploadFile] = File(...), nc: NC = Depends(nc_doc(giu_khoa=False))):
    try:
        return PK.doc_phieu([t.file.read(PK.TEP_TOI_DA + 1) for t in tep[:PK.SO_ANH_TOI_DA + 1]])
    except PK.LoiPhieu as e:
        raise loi_phieu(e) from None
    except Exception as e:  # noqa: BLE001 — lỗi lạ khi đọc: câu tiếng Việt, không 500
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được phiếu: {thong_bao.cau_loi(e)}') from None
