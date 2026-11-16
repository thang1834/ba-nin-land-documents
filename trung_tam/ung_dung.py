"""Dựng app FastAPI của máy chủ trung tâm. Danh sách tuyến ghi tường minh (không quét thư mục) để biết chắc thứ gì đang mở ra mạng."""

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from trung_tam import csdl, dong_bo, kho_drive, xac_thuc
from trung_tam.cau_hinh import CauHinh
from trung_tam.loi import QUA_LON, gan_bo_bat_loi
from trung_tam.routers import (ban_app, ban_do, bao_cao, dang_nhap, dia_ban, don_dkdd, don_mo, goi_ma, nhap, quan_tri_nguoi, ra_soat,
                               ra_soat_anh, ra_soat_chia_gop, so_sach, so_theo_doi, su_kien, suc_khoe, tho, tiep_nhan, trang_dau, tripod,
                               viec, web)

CAC_ROUTER = (trang_dau, suc_khoe, ban_app, dang_nhap, quan_tri_nguoi, dia_ban, ra_soat, ra_soat_anh, ra_soat_chia_gop, so_sach, so_theo_doi,
              viec, bao_cao, ban_do, nhap, tiep_nhan, don_dkdd, don_mo, tripod, tho, su_kien, goi_ma, web)
# Trần chung của thân yêu cầu (Content-Length) trước khi tuyến nào đọc thân — bằng giới hạn lớn nhất của các tuyến (nhap.py, 300 MB); mỗi
# tuyến vẫn tự kiểm giới hạn nhỏ hơn của nó. Chặn sớm khi máy chủ mở ra Internet cho bản web (docs/ban-web.md mục 3).
TRAN_THAN = 300 * 1024 * 1024


class ChanThanLon:
    """ASGI: Content-Length lớn hơn TRAN_THAN → 413 qua_lon, không chuyển cho app."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            co = dict(scope.get('headers') or ()).get(b'content-length', b'')
            if co.isdigit() and int(co) > TRAN_THAN:
                tra = JSONResponse({'loi': f'Dữ liệu gửi lên lớn hơn {TRAN_THAN // (1024 * 1024)} MB.', 'ma': QUA_LON}, status_code=413)
                await tra(scope, receive, send)
                return
        await self.app(scope, receive, send)


def tao_ung_dung(cau_hinh=None, engine=None):
    """cau_hinh mặc định đọc từ môi trường; engine truyền sẵn khi test (dùng chung một kết nối có giao dịch ngoài)."""
    cau_hinh = cau_hinh or CauHinh.tu_moi_truong()
    engine = engine or csdl.tao_engine(cau_hinh.db_url)
    app = FastAPI(title='Bá Nin — máy chủ trung tâm', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.cau_hinh = cau_hinh
    app.state.engine = engine
    app.state.nha_may_phien = csdl.tao_nha_may(engine)
    app.state.kho_tep = kho_drive.tao_kho(cau_hinh)
    gan_bo_bat_loi(app)
    app.add_middleware(ChanThanLon)                       # thêm trước CORS → CORS bọc ngoài, trả 413 vẫn có header CORS
    # Trang giao diện trong app gọi thẳng máy chủ (fetch kèm Authorization): chỉ các nguồn gốc của app được trình duyệt cho đọc trả lời.
    # Không dùng cookie nên không bật allow_credentials — trang lạ không có chuỗi phiên thì CORS mở cũng không gọi được gì.
    app.add_middleware(CORSMiddleware, allow_origins=list(cau_hinh.nguon_goc), allow_methods=['GET', 'POST', 'PATCH', 'PUT', 'DELETE'],
                       allow_headers=['Authorization', 'Content-Type', dong_bo.HEADER_KHOA_LAP, xac_thuc.HEADER_BAN, 'Last-Event-ID'],
                       max_age=600)
    for mod in CAC_ROUTER:
        app.include_router(mod.router)
    return app
