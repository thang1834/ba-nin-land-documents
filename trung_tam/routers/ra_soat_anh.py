"""Rà soát OCR trên máy chủ trung tâm — ảnh trang hồ sơ của một dòng (như ui/api/routers/ra_soat_ocr_anh.py của giao diện trên máy).

GET /api/v1/ra-soat-dong/{id}/trang-anh       quyền xem — trang của dòng (nhãn, loại, cỡ ảnh, văn bản OCR + `loc` thông tin đưa vào Excel
                                              — core/loc_thong_tin, URL ảnh) + vị trí từng ô
                                              trên ảnh (ra_soat.cell_positions: hộp thật khi JSON hồ sơ có, không thì dải ước lượng)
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
from trung_tam.csdl import SESSION
from trung_tam.kho_tep import NoFile
from trung_tam.loi import INVALID_DATA, ApiError
from trung_tam.routers.ra_soat import _require_row
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
IMAGE_CACHE_SECONDS = 86400
DEFAULT_SIZE = (1131, 1600)                      # cỡ khung cho trang không dựng được ảnh (A4 đứng ở cạnh dài 1600)


def _store(request):
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được ảnh hồ sơ — báo quản trị viên.')
    return store


def _pages(session, user, id_):
    record, batch = _require_row(session, id_)
    check_permission(session, user, batch.dia_ban_id, 'xem')
    return record, HS.row_page(session, record, RS.same_dossier(session, record))


@router.get('/ra-soat-dong/{id_}/trang-anh')
def trang_anh(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    store = _store(request)
    record, (pages, cell_source, cell_frame) = _pages(session, user, id_)
    review, _ = RS.error()
    _, images = HS._image_core()
    from core import loc_thong_tin                       # sau RS.error(): ui/ đã ở sys.path
    result = []
    for index, page in enumerate(pages):
        error = ''
        try:
            width, height = images.jpeg_size(HS.jpeg(store, page))
        except NoFile:
            (width, height), error = DEFAULT_SIZE, f'Trang {page["label"]} ({page["file"]}): tệp chưa có trên máy chủ.'
        except Exception:                                   # noqa: BLE001 — PDF hỏng: chỉ trang này báo, trang tốt vẫn hiện
            (width, height), error = DEFAULT_SIZE, f'Không dựng được ảnh trang {page["label"]} ({page["file"]}) — file hỏng.'
        result.append({'k': page['k'], 'kind': page['kind'], 'label': page['label'], 'w': width, 'h': height, 'text': page['text'],
                       'text_focus': page['text_focus'],
                       'loc': loc_thong_tin.filter_info(page['text'], page['text_focus'], 'gcn' if page['kind'] == 'gcn' else 'gt'),
                       'url': f'/api/v1/ra-soat-dong/{id_}/anh?trang={index}&v={page["sha256"][:12]}-{page["rotation"]}', 'loi': error})
    positions = review.cell_positions(RS.row_from_record(record), [(page['k'], page['kind'], page['text']) for page in pages],
                                cell_source, cell_frame)
    return {'trang': result, 'vi_tri': positions}


@router.get('/ra-soat-dong/{id_}/anh')
def anh(id_: int, request: Request, trang: int = Query(..., ge=0), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    store = _store(request)
    record, (pages, _, _) = _pages(session, user, id_)
    if trang >= len(pages):
        raise ApiError(422, INVALID_DATA, 'Không có trang này của dòng — đọc lại bảng.', truong='trang')
    try:
        data = HS.jpeg(store, pages[trang])
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Tệp của trang này chưa có trên máy chủ.') from None
    except Exception:                                       # noqa: BLE001
        raise ApiError(422, 'loi_anh', 'Không dựng được ảnh trang.') from None
    nhat_ky.write_view(session, user, 'ra_soat_dong', record.id, f'Ảnh trang {pages[trang]["kind"].upper()}',
                    session.get(M.OcrSession, record.phien_ocr_id).dia_ban_id, record.ma_ho_so)
    return Response(data, media_type='image/jpeg', headers={'Cache-Control': f'private, max-age={IMAGE_CACHE_SECONDS}'})
