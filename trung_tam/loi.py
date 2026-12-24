"""Lỗi của API trung tâm — cùng dạng với giao diện cục bộ (ui/api/loi.py) để app dùng chung cách hiện lỗi:
{"loi": <câu tiếng Việt cho người dùng>, "ma": <mã máy>, ...chi tiết}. Không traceback, không tên lớp lỗi, không câu của thư viện.

Lỗi không lường trước → 500 `loi_chuong_trinh` kèm `ma_loi` 6 ký tự; traceback đầy đủ ra nhật ký máy chủ (logging, stderr của
dịch vụ) cùng mã đó để quản trị tìm."""

import logging
import secrets

from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, Response

from trung_tam import quan_sat

logger = logging.getLogger('trung_tam')

DU_LIEU_SAI = 'du_lieu_sai'             # 422
KHONG_CO = 'khong_co'                   # 404
SAI_PHUONG_THUC = 'sai_phuong_thuc'     # 405
DU_LIEU_DOI = 'du_lieu_doi'             # 409 — bản ghi đã bị người khác sửa (phien_ban lệch)
DA_CO = 'da_co'                         # 409 — trùng (email, quyền…) đã có
CHUA_DANG_NHAP = 'chua_dang_nhap'       # 401 — không có / phiên hết hạn, đã đăng xuất, thiết bị bị thu hồi
TOKEN_SAI = 'token_sai'                 # 401 — ID token Google không hợp lệ
CHUA_DUOC_CAP = 'chua_duoc_cap'         # 403 — Gmail chưa được admin thêm, hoặc tài khoản bị khóa
KHONG_DU_QUYEN = 'khong_du_quyen'       # 403 — không phải admin / không có quyền địa bàn
DA_CHUYEN_COOKIE = 'da_chuyen_cookie'   # 409 — phiên web cũ đã được thẻ khác đổi sang cookie (POST /api/v1/phien-web/cookie)
KHAC_NGUON = 'khac_nguon'               # 403 — yêu cầu ghi đi bằng cookie phiên mà không gửi từ trang của máy chủ (chống CSRF)
CAN_CAP_NHAT = 'can_cap_nhat'           # 426 — app cũ hơn bản tối thiểu
CSDL_LOI = 'csdl_loi'                   # 503 — không tới được CSDL
QUA_TAI = 'qua_tai'                     # 503 — quá nhiều yêu cầu cùng lúc (cổng của phiên CSDL — csdl.Cong, hoặc bể kết nối hết chỗ)
KHO_CHUA_TAI_DUOC = 'kho_chua_tai_duoc'  # 503 — tệp đã rời bộ đệm, Drive lúc này không tải về được (kho_tep.KhongTaiDuocTep)
LOI_CHUONG_TRINH = 'loi_chuong_trinh'   # 500

THU_LAI_SAU_GIAY = 3                    # Retry-After của 503 `qua_tai`, `kho_chua_tai_duoc`
_CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'   # không 0/O, 1/I/L: đọc từ ảnh chụp màn hình không nhầm


class LoiApi(Exception):
    """Lỗi chủ động: LoiApi(409, DU_LIEU_DOI, 'câu…', hien_tai={…}). Câu đã là câu cho người dùng; chi tiết thêm vào thân JSON."""

    def __init__(self, status, ma, loi, **chi_tiet):
        super().__init__(loi)
        self.status, self.ma, self.loi, self.chi_tiet = status, ma, loi, chi_tiet

    def than(self):
        return {'loi': self.loi, 'ma': self.ma, **self.chi_tiet}


def qua_tai():
    """503 kèm header Retry-After (thân có `thu_lai_sau`, giây): máy chủ đang quá nhiều yêu cầu, lát nữa gọi lại là được."""
    return LoiApi(503, QUA_TAI, 'Máy chủ đang bận — đợi vài giây rồi thử lại.', thu_lai_sau=THU_LAI_SAU_GIAY)


def _json(status, body):
    return JSONResponse(body, status_code=status, headers={'Retry-After': str(body['thu_lai_sau'])} if 'thu_lai_sau' in body else None)


def _is_drive_error(exc):
    """LoiApi `chua_co_tep` mà tuyến ném trong lúc bắt KhongCoTep (`raise LoiApi(...) from None` vẫn giữ __context__) và lỗi gốc là
    KhongTaiDuocTep: tệp có trong kho, chỉ là Drive lúc này không tải được — không phải "không còn tệp" (KT-7, 28/11/2026)."""
    from trung_tam.kho_tep import KhongTaiDuocTep
    cause = exc.__context__
    for _ in range(3):
        if isinstance(cause, KhongTaiDuocTep):
            return True
        cause = getattr(cause, '__context__', None)
    return False


def chua_tai_duoc():
    """503 kèm Retry-After: tệp đang ở kho (Drive), lúc này chưa tải về được — giao diện tự thử lại lệnh đọc (api/trung-tam.ts choThuLai)."""
    from trung_tam.kho_tep import CAU_CHUA_TAI_DUOC
    return LoiApi(503, KHO_CHUA_TAI_DUOC, CAU_CHUA_TAI_DUOC, thu_lai_sau=THU_LAI_SAU_GIAY)


def gan_bo_bat_loi(app):
    @app.exception_handler(LoiApi)
    async def _api_error(_req, exc):
        if exc.ma == 'chua_co_tep' and _is_drive_error(exc):
            exc = chua_tai_duoc()
        return _json(exc.status, exc.than())

    @app.exception_handler(PoolTimeout)
    async def _pool_timeout(req, _exc):
        # lưới thứ hai sau cổng (csdl.Cong): bể kết nối hết chỗ quá csdl.HAN_CHO_BE_GIAY — trước 28/11/2026 là 500 sau 30 giây
        logger.warning('bể kết nối CSDL hết chỗ · %s %s · mã %s', req.method, getattr(req.scope.get('route'), 'path', '?'),
                        req.scope.get(quan_sat.SCOPE_KEY, '-'))
        return _json(503, qua_tai().than())

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_req, exc):
        fields = ['.'.join(str(x) for x in e.get('loc', ()) if x not in ('body', 'query', 'path', 'header')) for e in exc.errors()]
        fields = [t for t in fields if t]
        message = 'Dữ liệu gửi lên thiếu hoặc sai kiểu' + (f': {", ".join(fields)}' if fields else '')
        return _json(422, {'loi': message, 'ma': DU_LIEU_SAI, 'truong': fields})

    @app.exception_handler(StarletteHTTPException)
    async def _http(_req, exc):
        if exc.status_code == 404:
            return _json(404, {'loi': 'Không có địa chỉ này trên máy chủ.', 'ma': KHONG_CO})
        if exc.status_code == 405:
            return _json(405, {'loi': 'Địa chỉ này không nhận kiểu yêu cầu đó.', 'ma': SAI_PHUONG_THUC})
        return _json(exc.status_code, {'loi': 'Yêu cầu không hợp lệ.', 'ma': DU_LIEU_SAI})

    @app.exception_handler(ClientDisconnect)
    async def _disconnect(_req, _exc):
        return Response(status_code=499)            # máy khách ngắt khi đang gửi thân: không ai nhận trả lời, không phải lỗi máy chủ

    @app.exception_handler(Exception)
    async def _unexpected(req, exc):
        code = ''.join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        route_path = getattr(req.scope.get('route'), 'path', '?')
        # lớp bắt lỗi này nằm NGOÀI mọi middleware (Starlette ServerErrorMiddleware): tự gắn mã yêu cầu (quan_sat.GanMaYeuCau đã đặt vào scope)
        request_code = req.scope.get(quan_sat.SCOPE_KEY, '')
        logger.error('lỗi %s · %s %s · mã %s', code, req.method, route_path, request_code or '-', exc_info=exc)
        response = _json(500, {'loi': f'Máy chủ gặp lỗi không lường trước — mã lỗi {code}', 'ma': LOI_CHUONG_TRINH, 'ma_loi': code})
        response.headers.update({'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin',
                           'Cross-Origin-Opener-Policy': 'same-origin-allow-popups',
                           'Cross-Origin-Resource-Policy': 'same-origin', 'Cache-Control': 'no-store'})
        if request_code:
            response.headers[quan_sat.HEADER] = request_code
        return response
