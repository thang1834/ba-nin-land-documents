"""Lỗi của API: mọi lỗi ra JSON {"loi": <câu tiếng Việt qua thong_bao.cau_loi>, "ma": <mã máy>, ...chi tiết}; không traceback,
không đường dẫn .py, không tên lớp lỗi (docs/chuyen-giao-dien/10-tong-hop.md mục 4b, 02-ha-tang.md mục 11.2).

Hai tầng (đều không dùng BaseHTTPMiddleware — nó làm cả uvicorn thoát khi tuyến ném SystemExit, 02 "Bổ sung sau soát" A.1):
- Trình xử lý của FastAPI cho LoiApi, HTTPException của Starlette (404 / 405), RequestValidationError (422) và Exception (500).
- BatLoi: middleware ASGI thuần ngoài cùng, bắt mọi thứ lọt qua — SystemExit của lõi (`raise SystemExit('✗ …')`), lỗi ném lại
  sau khi trình xử lý Exception đã gửi phản hồi — đổi thành JSON nếu chưa gửi gì; không bao giờ để lỗi lọt ra uvicorn.
Chi tiết kỹ thuật (traceback) in ra stderr: cửa sổ đen của chay_giao_dien.bat / khay.log.
"""

import asyncio
import sys
import traceback
import zipfile

from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from core import thong_bao


class LoiApi(Exception):
    """Lỗi chủ động của tuyến: LoiApi(409, 'ngu_canh_doi', 'câu…', loai='dia_ban', ngu_canh={…}). Câu đã là câu cho người dùng
    (không qua cau_loi lần nữa); chi tiết thêm vào thân JSON."""

    def __init__(self, status, ma, loi, **chi_tiet):
        super().__init__(loi)
        self.status, self.ma, self.loi, self.chi_tiet = status, ma, loi, chi_tiet

    def than(self):
        return {'loi': self.loi, 'ma': self.ma, **self.chi_tiet}


class QuaLon(LoiApi):
    """Thân yêu cầu vượt giới hạn (ranh_gioi đếm khi đọc) — ném ra giữa lúc tuyến đang đọc thân."""

    def __init__(self, toi_da):
        super().__init__(413, 'qua_lon', f'Dữ liệu gửi lên quá lớn (tối đa {max(1, toi_da // 1024 ** 2)} MB).')


# Mã máy dùng chung (10-tong-hop.md mục 4b; bổ sung của nền móng ghi ở quy-uoc.md)
DU_LIEU_SAI = 'du_lieu_sai'                 # 422
LOI_NGHIEP_VU = 'loi_nghiep_vu'             # 422 — SystemExit('✗ …') của lõi
FILE_HONG = 'file_hong'                     # 422 — xlsx hỏng / không phải zip (BadZipFile)
CHUA_DANG_NHAP_KHO = 'chua_dang_nhap_kho'   # 401
RANH_GIOI = 'ranh_gioi'                     # 403
DIA_BAN_CHUA_CHIA_SE = 'dia_ban_chua_chia_se'   # 403
KHONG_CO = 'khong_co'                       # 404
SAI_PHUONG_THUC = 'sai_phuong_thuc'         # 405
CHUA_CO_DIA_BAN = 'chua_co_dia_ban'         # 409
NGU_CANH_DOI = 'ngu_canh_doi'               # 409
DU_LIEU_DOI = 'du_lieu_doi'                 # 409
QUA_LON = 'qua_lon'                         # 413
DANG_CHAY_VIEC = 'dang_chay_viec'           # 423
DANG_KHOA = 'dang_khoa'                     # 423
FILE_DANG_MO = 'file_dang_mo'               # 423
LOI_KHO = 'loi_kho'                         # 502
LOI_CHUONG_TRINH = 'loi_chuong_trinh'       # 500


def _ghi_stderr(exc):
    print('[giao diện mới] lỗi chưa lường:', file=sys.stderr)
    traceback.print_exception(exc, file=sys.stderr)


def phan_hoi(exc):
    """Lỗi bất kỳ → (mã HTTP, thân JSON). Thứ tự: lỗi chủ động → lỗi của khung → lỗi của lõi theo loại → câu chung."""
    if isinstance(exc, LoiApi):
        return exc.status, exc.than()
    if isinstance(exc, RequestValidationError):
        truong = ['.'.join(str(x) for x in e.get('loc', ()) if x not in ('body', 'query', 'path', 'header')) for e in exc.errors()]
        return 422, {'loi': 'Dữ liệu gửi lên thiếu hoặc sai kiểu' + (f': {", ".join(t for t in truong if t)}' if any(truong) else ''),
                     'ma': DU_LIEU_SAI, 'truong': [t for t in truong if t]}
    if isinstance(exc, StarletteHTTPException):
        if exc.status_code == 404:
            return 404, {'loi': 'Không có địa chỉ này trên máy chủ giao diện.', 'ma': KHONG_CO}
        if exc.status_code == 405:
            return 405, {'loi': 'Địa chỉ này không nhận kiểu yêu cầu đó.', 'ma': SAI_PHUONG_THUC}
        cau = exc.detail if isinstance(exc.detail, str) and thong_bao._co_tieng_viet(exc.detail) else thong_bao.LOI_CHUNG
        return exc.status_code, {'loi': cau, 'ma': 'loi_http'}
    if isinstance(exc, SystemExit):                     # lõi báo lỗi người dùng bằng SystemExit('✗ …')
        cau = thong_bao.cau_loi(str(exc.code if exc.code is not None else ''))
        return 422, {'loi': cau or thong_bao.LOI_CHUNG, 'ma': LOI_NGHIEP_VU}
    if isinstance(exc, zipfile.BadZipFile):
        thong_bao._ghi(exc)
        return 422, {'loi': 'file Excel hỏng hoặc không phải file Excel (.xlsx) — mở thử bằng Excel; hỏng thì xóa / thay file',
                     'ma': FILE_HONG}
    if isinstance(exc, PermissionError) or getattr(exc, 'winerror', None) in (32, 33):
        return 423, {'loi': thong_bao.cau_loi(exc), 'ma': FILE_DANG_MO}
    try:
        from kho.loi import KhoChuaDangNhap, KhoLoi
    except ImportError:                                  # pragma: no cover — gói kho luôn có trong scripts/
        KhoChuaDangNhap = KhoLoi = ()
    if KhoChuaDangNhap and isinstance(exc, KhoChuaDangNhap):
        return 401, {'loi': thong_bao.cau_loi(exc), 'ma': CHUA_DANG_NHAP_KHO}
    if KhoLoi and isinstance(exc, KhoLoi):
        return 502, {'loi': thong_bao.cau_loi(exc), 'ma': LOI_KHO}
    if isinstance(exc, ValueError):                      # lõi dùng ValueError với câu tiếng Việt cho dữ liệu sai
        return 422, {'loi': thong_bao.cau_loi(exc), 'ma': DU_LIEU_SAI}
    if isinstance(exc, OSError):
        return 500, {'loi': thong_bao.cau_loi(exc), 'ma': LOI_CHUONG_TRINH}
    _ghi_stderr(exc)
    return 500, {'loi': thong_bao.LOI_CHUNG, 'ma': LOI_CHUONG_TRINH}


def json_loi(exc):
    status, than = phan_hoi(exc)
    return JSONResponse(than, status_code=status)


def gan_xu_ly_loi(app):
    """Trình xử lý của FastAPI: LoiApi, 404 / 405 / … của Starlette (lớp cha — 02 B.1: đăng ký lớp con của FastAPI thì 404 / 405 rơi
    về {"detail"}), dữ liệu sai kiểu, và Exception (chạy trong ServerErrorMiddleware: gửi JSON rồi ném lại → BatLoi nuốt)."""
    for lop in (LoiApi, StarletteHTTPException, RequestValidationError, Exception):
        app.add_exception_handler(lop, lambda request, exc: json_loi(exc))


class BatLoi:
    """Middleware ASGI thuần, ngoài cùng. Bắt BaseException trừ KeyboardInterrupt / hủy tác vụ: chưa gửi gì thì gửi JSON lỗi;
    đã gửi (trình xử lý Exception của FastAPI đã trả JSON rồi ném lại) thì chỉ nuốt — máy chủ luôn sống cho yêu cầu kế."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        da_gui = False

        async def gui(message):
            nonlocal da_gui
            if message['type'] == 'http.response.start':
                da_gui = True
            await send(message)

        try:
            await self.app(scope, receive, gui)
        except (KeyboardInterrupt, asyncio.CancelledError):
            raise
        except BaseException as exc:                     # noqa: BLE001 — SystemExit của lõi phải thành 4xx, không tắt máy chủ
            if da_gui:
                return
            if isinstance(exc, SystemExit):
                thong_bao._ghi(exc)
            await json_loi(exc)(scope, receive, send)
