"""Gói mã của thư mục Bá Nin để app cập nhật cả phần trang + bước xử lý (docs/app-windows.md mục 5e, trung_tam/goi_ma.py).

Khác bộ cài app (routers/ban_app.py, không cần đăng nhập): gói mã chứa mã đã biên dịch của dự án nên
PHẢI đăng nhập. Không kiểm bản app (426): app cũ hơn bản tối thiểu vẫn lấy được gói để cập nhật. Tệp tải về (gói mã, bộ nhị phân thợ)
gắn Cache-Control: private, no-store (#1034 — tải có đăng nhập không nằm lại bộ nhớ đệm trình duyệt/trung gian, như báo cáo tải về).

GET /api/v1/goi-ma/{loai}             goi.json của loại đó (+ url tải từng tệp); chưa phát hành → 404 khong_co
GET /api/v1/goi-ma/{loai}/tep/{ten}   một trong các tệp ZIP mà goi.json đang ghi (ma, python; rust khi gói có nhị phân Rust)

Bộ nhị phân Rust Windows của máy thợ (28/11/2026 — trung_tam/ban_tho.py; máy thợ banin-tho tự cập nhật): quản trị viên, và khóa thợ
(xac_thuc.TUYEN_CUA_THO) — chỉ hai tuyến này, khóa thợ vẫn không lấy được gói mã.
GET /api/v1/tho/ban-rust                    {ban, dau, commit, cay_rust, tep: [{ten, sha256, co, url}]} của bộ đang phát; chưa phát → 404
GET /api/v1/tho/ban-rust/{ban}/tep/{ten}    một tệp của bộ `ban` (kể cả SHA256SUMS); bộ / tệp không có → 404"""

from fastapi import APIRouter
from fastapi.responses import FileResponse
from starlette.requests import Request

from trung_tam.ban_tho import doc_bo
from trung_tam.dau_tep import dau_ten_file
from trung_tam.goi_ma import PHAN, doc_goi
from trung_tam.loi import KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, DANG_NHAP_MOI_BAN

router = APIRouter()
CHUA_PHAT = 'Máy chủ chưa phát hành gói mã cho loại bản này — báo quản trị.'


@router.get('/api/v1/goi-ma/{loai}')
def goi_moi(loai: str, request: Request, _ai=DANG_NHAP_MOI_BAN):
    co = doc_goi(request.app.state.cau_hinh.goi_ma, loai)
    if not co:
        raise LoiApi(404, KHONG_CO, CHUA_PHAT)
    tt = co[0]
    tra = {k: tt.get(k, '') for k in ('loai', 'ma_nguon', 'phien_ban_sha', 'ghi_chu', 'luc')}
    for phan in (*PHAN, *(['rust'] if 'rust' in tt else [])):
        tra[phan] = {**{k: tt[phan][k] for k in ('tep', 'sha256', 'co', 'chu_ky') if k in tt[phan]},
                     'url': str(request.url_for('tep_goi_ma', loai=loai, ten=tt[phan]['tep']))}
        if phan != 'ma':
            tra[phan]['dau'] = tt[phan].get('dau', '')
    return tra


@router.get('/api/v1/goi-ma/{loai}/tep/{ten}', name='tep_goi_ma')
def tep_goi_ma(loai: str, ten: str, request: Request, _ai=DANG_NHAP_MOI_BAN):
    co = doc_goi(request.app.state.cau_hinh.goi_ma, loai)
    if not co or ten not in co[1]:
        raise LoiApi(404, KHONG_CO, 'Không có tệp này trong gói mã đang phát.')
    return FileResponse(co[1][ten], media_type='application/zip',
                        headers={'Content-Disposition': dau_ten_file(ten), 'Cache-Control': 'private, no-store'})


@router.get('/api/v1/tho/ban-rust')
def ban_rust(request: Request, _ai=ADMIN):
    co = doc_bo(request.app.state.cau_hinh.goi_ma)
    if not co:
        raise LoiApi(404, KHONG_CO, 'Máy chủ chưa phát bộ nhị phân Rust cho máy thợ.')
    mo_ta = co[0]
    return {**mo_ta, 'tep': [{**t, 'url': str(request.url_for('tep_ban_rust', ban=mo_ta['ban'], ten=t['ten']))} for t in mo_ta['tep']]}


@router.get('/api/v1/tho/ban-rust/{ban}/tep/{ten}', name='tep_ban_rust')
def tep_ban_rust(ban: str, ten: str, request: Request, _ai=ADMIN):
    co = doc_bo(request.app.state.cau_hinh.goi_ma, ban)
    if not co or ten not in co[1]:
        raise LoiApi(404, KHONG_CO, 'Không có tệp này trong bộ nhị phân Rust của máy thợ.')
    return FileResponse(co[1][ten], media_type='application/octet-stream',
                        headers={'Content-Disposition': dau_ten_file(ten), 'Cache-Control': 'private, no-store'})
