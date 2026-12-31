"""Dựng app FastAPI của máy chủ trung tâm. Danh sách tuyến ghi tường minh (không quét thư mục) để biết chắc thứ gì đang mở ra mạng."""

import os

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from trung_tam import bao_mat, csdl, dong_bo, kho_drive, khoa_chung, quan_sat, xac_thuc
from trung_tam.cau_hinh import Config
from trung_tam.loi import attach_error_handler
from trung_tam.routers import (ban_app, ban_do, bao_cao, dang_nhap, dia_ban, doi_chieu_chu, don_dkdd, don_mo, goi_ma, kiem_trung, lich_su, nhap, nhap_don, nhap_don_phieu, nhat_ky, quan_tri_ban_do,
                               quan_tri_dia_ban, quan_tri_nguoi, quan_tri_xoa, ra_soat, ra_soat_anh, ra_soat_chia_gop, so_do, so_sach, so_theo_doi, su_kien, suc_khoe, tho, tiep_nhan, tim, trang_dau,
                               tien_do, tien_do_bao_cao_ngay, tripod, viec, web)

ROUTERS = (trang_dau, suc_khoe, ban_app, dang_nhap, quan_tri_nguoi, quan_tri_xoa, quan_tri_dia_ban, quan_tri_ban_do, dia_ban, ra_soat, ra_soat_anh, ra_soat_chia_gop, lich_su, so_sach, so_theo_doi,
              viec, bao_cao, ban_do, nhap, tiep_nhan, don_dkdd, don_mo, nhap_don, nhap_don_phieu, doi_chieu_chu, tien_do, tien_do_bao_cao_ngay,
              tripod, tho, su_kien, nhat_ky, goi_ma, tim, kiem_trung, so_do, web)

def create_app(config=None, engine=None):
    """config mặc định đọc từ môi trường — kiểm như lúc khởi động (trung_tam/cau_hinh.py: biến SAI thì dừng với một thông báo; biến
    ĐÁNG NGỜ, kể cả tệp / thư mục không dùng được, ghi vào nhật ký và vẫn chạy); engine truyền sẵn khi test (dùng chung một kết nối có
    giao dịch ngoài)."""
    config = config or Config.from_env(start=True)
    engine = engine or csdl.create_db_engine(config.db_url)
    app = FastAPI(title='Bá Nin — máy chủ trung tâm', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config = config
    app.state.engine = engine
    app.state.session_factory = csdl.create_factory(engine)
    app.state.gate = csdl.Gate(config.max_concurrent_requests, config.gate_wait_seconds)
    app.state.file_store = kho_drive.create_store(config)
    # Drive tài khoản kho cho bản Google Sheet cố định của Báo cáo ngày (trung_tam/bao_cao_drive.py); None: không nối Drive
    app.state.drive_store = kho_drive.create_drive(config.drive_token) if config.drive_token else None
    app.state.background_lock = khoa_chung.Alone(engine, 'nen')    # các luồng nền (Sheet 5 phút, Báo cáo ngày 23:00): chỉ một tiến trình chạy
    app.state.event_hub = su_kien.Chuong(lambda: app.state.session_factory())
    attach_error_handler(app)
    # Giới hạn tần suất, chặn thân quá lớn, header bảo mật (trung_tam/bao_mat.py). Gắn TRƯỚC CORS (= nằm trong CORS): trả lời 429 / 413
    # của nó vẫn có header CORS, trang trong app đọc được câu báo.
    app.add_middleware(bao_mat.SecurityLayer)
    # Mã bản dựng của bản web trên mọi trả lời /api/v1/* (header X-BaNin-Ban-Web — trung_tam/routers/web.py): tab mở bản trước biết có bản mới.
    # Gắn SAU LopBaoMat (= nằm ngoài nó) để trả lời 429/413 của lớp bảo mật cũng mang header này như bản Rust (Kiểm #709).
    app.add_middleware(web.GanMaBanWeb)
    # Trang giao diện trong app gọi thẳng máy chủ (fetch kèm Authorization): chỉ các nguồn gốc của app được trình duyệt cho đọc trả lời.
    # Không dùng cookie nên không bật allow_credentials — trang lạ không có chuỗi phiên thì CORS mở cũng không gọi được gì.
    app.add_middleware(CORSMiddleware, allow_origins=list(config.origins), allow_methods=['GET', 'POST', 'PATCH', 'PUT', 'DELETE'],
                       allow_headers=['Authorization', 'Content-Type', dong_bo.HEADER_REPLAY_LOCK, xac_thuc.VERSION_HEADER, 'Last-Event-ID'],
                       max_age=600)
    # Ngoài cùng: mã yêu cầu (header X-Request-Id) trên mọi trả lời, kể cả 429 / 413 / CORS; ghi yêu cầu + truy vấn chậm (trung_tam/quan_sat.py)
    # số đo của tiến trình — GET /api/v1/quan-tri/so-do (routers/so_do.py); TRUNG_TAM_SO_DO_TEP đặt thì còn ghi ra tệp cho kiem-tra
    app.state.metrics = quan_sat.Metrics(os.environ.get(quan_sat.SNAPSHOT_ENV_VAR) or None, lambda: app.state.gate.total_rejected)
    app.add_middleware(quan_sat.AssignRequestId, slow_ms=config.slow_ms, metrics=app.state.metrics)
    quan_sat.attach_slow_query(engine, config.slow_ms)
    for module in ROUTERS:
        app.include_router(module.router)
    return app
