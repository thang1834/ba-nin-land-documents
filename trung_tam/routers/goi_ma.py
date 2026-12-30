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

from trung_tam.ban_tho import read_bundle
from trung_tam.dau_tep import file_name_prefix
from trung_tam.goi_ma import PART, read_package
from trung_tam.loi import NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, SIGN_IN_NEW_VERSION

router = APIRouter()
_NOT_RELEASED = 'Máy chủ chưa phát hành gói mã cho loại bản này — báo quản trị.'


@router.get('/api/v1/goi-ma/{loai}')
def goi_moi(loai: str, request: Request, _user=SIGN_IN_NEW_VERSION):
    package = read_package(request.app.state.config.package_dir, loai)
    if not package:
        raise ApiError(404, NOT_FOUND, _NOT_RELEASED)
    metadata = package[0]
    result = {key: metadata.get(key, '') for key in ('loai', 'ma_nguon', 'phien_ban_sha', 'ghi_chu', 'luc')}
    for part in (*PART, *(['rust'] if 'rust' in metadata else [])):
        result[part] = {**{key: metadata[part][key] for key in ('tep', 'sha256', 'co', 'chu_ky') if key in metadata[part]},
                     'url': str(request.url_for('tep_goi_ma', loai=loai, ten=metadata[part]['tep']))}
        if part != 'ma':
            result[part]['dau'] = metadata[part].get('dau', '')
    return result


@router.get('/api/v1/goi-ma/{loai}/tep/{ten}', name='tep_goi_ma')
def tep_goi_ma(loai: str, ten: str, request: Request, _user=SIGN_IN_NEW_VERSION):
    package = read_package(request.app.state.config.package_dir, loai)
    if not package or ten not in package[1]:
        raise ApiError(404, NOT_FOUND, 'Không có tệp này trong gói mã đang phát.')
    return FileResponse(package[1][ten], media_type='application/zip',
                        headers={'Content-Disposition': file_name_prefix(ten), 'Cache-Control': 'private, no-store'})


@router.get('/api/v1/tho/ban-rust')
def ban_rust(request: Request, _user=ADMIN):
    bundle = read_bundle(request.app.state.config.package_dir)
    if not bundle:
        raise ApiError(404, NOT_FOUND, 'Máy chủ chưa phát bộ nhị phân Rust cho máy thợ.')
    metadata = bundle[0]
    return {**metadata, 'tep': [{**entry, 'url': str(request.url_for('tep_ban_rust', ban=metadata['ban'], ten=entry['ten']))} for entry in metadata['tep']]}


@router.get('/api/v1/tho/ban-rust/{ban}/tep/{ten}', name='tep_ban_rust')
def tep_ban_rust(ban: str, ten: str, request: Request, _user=ADMIN):
    bundle = read_bundle(request.app.state.config.package_dir, ban)
    if not bundle or ten not in bundle[1]:
        raise ApiError(404, NOT_FOUND, 'Không có tệp này trong bộ nhị phân Rust của máy thợ.')
    return FileResponse(bundle[1][ten], media_type='application/octet-stream',
                        headers={'Content-Disposition': file_name_prefix(ten), 'Cache-Control': 'private, no-store'})
