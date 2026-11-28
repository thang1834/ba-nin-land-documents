"""Rà soát OCR trên máy chủ trung tâm — ảnh trang hồ sơ của một dòng (như ui/api/routers/ra_soat_ocr_anh.py của giao diện trên máy).

GET /api/v1/ra-soat-dong/{id}/trang-anh       quyền xem — trang của dòng (nhãn, loại, cỡ ảnh, văn bản OCR + `loc` thông tin đưa vào Excel
                                              — core/loc_thong_tin, URL ảnh) + vị trí từng ô
                                              trên ảnh (ra_soat.vi_tri_o: hộp thật khi JSON hồ sơ có, không thì dải ước lượng)
GET /api/v1/ra-soat-dong/{id}/anh?trang=<n>   quyền xem — JPEG của trang thứ n (từ 0) trong danh sách trên; lượt xem vào nhật ký
                                              `xem_giay_to` (gộp theo người + dòng + GCN / GT + giờ — nhat_ky.ghi_xem)

Chỉ nhận (ID dòng, thứ tự trang): file tự tra theo dòng trong CSDL, không nhận tên file / đường dẫn / góc từ app. URL ảnh mang `v`
(đầu sha256 của tệp + góc) nên app nhớ ảnh lâu được. Ảnh cần header Authorization như mọi tuyến: app tải bằng fetch rồi đưa vào thẻ ảnh,
không gắn thẳng URL vào `<img src>`. Lỗi một trang (tệp chưa có trong kho, PDF hỏng) chỉ làm trang đó báo `loi`, trang khác vẫn hiện.
Tọa độ ô không tính ở máy chủ (cần RapidOCR — máy chạy OCR tính rồi đẩy JSON hồ sơ lên)."""

from fastapi import APIRouter, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import ho_so as HS
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import ra_soat as RS
from trung_tam.csdl import PHIEN
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, LoiApi
from trung_tam.routers.ra_soat import _dong
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
NHO_ANH_GIAY = 86400
CO_MAC_DINH = (1131, 1600)                      # cỡ khung cho trang không dựng được ảnh (A4 đứng ở cạnh dài 1600)


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được ảnh hồ sơ — báo quản trị viên.')
    return kho


def _trang(phien, ai, id_):
    bg, po = _dong(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'xem')
    return bg, HS.trang_dong(phien, bg, RS.cung_ho_so(phien, bg))


@router.get('/ra-soat-dong/{id_}/trang-anh')
def trang_anh(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    kho = _kho(request)
    bg, (trang, nguon_o, khung_o) = _trang(phien, ai, id_)
    ra_soat, _ = RS.loi()
    _, images = HS._loi_anh()
    from core import loc_thong_tin                       # sau RS.loi(): ui/ đã ở sys.path
    ra = []
    for i, t in enumerate(trang):
        loi = ''
        try:
            w, h = images.jpeg_size(HS.jpeg(kho, t))
        except KhongCoTep:
            (w, h), loi = CO_MAC_DINH, f'Trang {t["label"]} ({t["file"]}): tệp chưa có trên máy chủ.'
        except Exception:                                   # noqa: BLE001 — PDF hỏng: chỉ trang này báo, trang tốt vẫn hiện
            (w, h), loi = CO_MAC_DINH, f'Không dựng được ảnh trang {t["label"]} ({t["file"]}) — file hỏng.'
        ra.append({'k': t['k'], 'kind': t['kind'], 'label': t['label'], 'w': w, 'h': h, 'text': t['text'], 'text_focus': t['text_focus'],
                   'loc': loc_thong_tin.loc(t['text'], t['text_focus'], 'gcn' if t['kind'] == 'gcn' else 'gt'),
                   'url': f'/api/v1/ra-soat-dong/{id_}/anh?trang={i}&v={t["sha256"][:12]}-{t["rotation"]}', 'loi': loi})
    vi_tri = ra_soat.vi_tri_o(RS.dong_tu_ban_ghi(bg), [(t['k'], t['kind'], t['text']) for t in trang], nguon_o, khung_o)
    return {'trang': ra, 'vi_tri': vi_tri}


@router.get('/ra-soat-dong/{id_}/anh')
def anh(id_: int, request: Request, trang: int = Query(..., ge=0), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    kho = _kho(request)
    bg, (ds, _, _) = _trang(phien, ai, id_)
    if trang >= len(ds):
        raise LoiApi(422, DU_LIEU_SAI, 'Không có trang này của dòng — đọc lại bảng.', truong='trang')
    try:
        du_lieu = HS.jpeg(kho, ds[trang])
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Tệp của trang này chưa có trên máy chủ.') from None
    except Exception:                                       # noqa: BLE001
        raise LoiApi(422, 'loi_anh', 'Không dựng được ảnh trang.') from None
    nhat_ky.ghi_xem(phien, ai, 'ra_soat_dong', bg.id, f'Ảnh trang {ds[trang]["kind"].upper()}', phien.get(M.PhienOcr, bg.phien_ocr_id).dia_ban_id,
                    bg.ma_ho_so)
    return Response(du_lieu, media_type='image/jpeg', headers={'Cache-Control': f'private, max-age={NHO_ANH_GIAY}'})
