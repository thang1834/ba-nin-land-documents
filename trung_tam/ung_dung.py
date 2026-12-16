"""Dựng app FastAPI của máy chủ trung tâm. Danh sách tuyến ghi tường minh (không quét thư mục) để biết chắc thứ gì đang mở ra mạng."""

import os

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from trung_tam import bao_mat, csdl, dong_bo, kho_drive, khoa_chung, quan_sat, xac_thuc
from trung_tam.cau_hinh import CauHinh
from trung_tam.loi import gan_bo_bat_loi
from trung_tam.routers import (ban_app, ban_do, bao_cao, dang_nhap, dia_ban, doi_chieu_chu, don_dkdd, don_mo, goi_ma, hoi_dap, kiem_trung, lich_su, nhap, nhap_don, nhap_don_phieu, nhat_ky, quan_tri_ban_do,
                               quan_tri_dia_ban, quan_tri_nguoi, quan_tri_xoa, ra_soat, ra_soat_anh, ra_soat_chia_gop, so_do, so_sach, so_theo_doi, su_kien, suc_khoe, tho, tiep_nhan, tim, trang_dau,
                               tien_do, tien_do_bao_cao_ngay, tripod, viec, web)

CAC_ROUTER = (trang_dau, suc_khoe, ban_app, dang_nhap, quan_tri_nguoi, quan_tri_xoa, quan_tri_dia_ban, quan_tri_ban_do, dia_ban, ra_soat, ra_soat_anh, ra_soat_chia_gop, lich_su, so_sach, so_theo_doi,
              viec, bao_cao, ban_do, nhap, tiep_nhan, don_dkdd, don_mo, nhap_don, nhap_don_phieu, doi_chieu_chu, hoi_dap, tien_do, tien_do_bao_cao_ngay,
              tripod, tho, su_kien, nhat_ky, goi_ma, tim, kiem_trung, so_do, web)

def tao_ung_dung(cau_hinh=None, engine=None):
    """cau_hinh mặc định đọc từ môi trường — kiểm như lúc khởi động (trung_tam/cau_hinh.py: biến SAI thì dừng với một thông báo; biến
    ĐÁNG NGỜ, kể cả tệp / thư mục không dùng được, ghi vào nhật ký và vẫn chạy); engine truyền sẵn khi test (dùng chung một kết nối có
    giao dịch ngoài)."""
    cau_hinh = cau_hinh or CauHinh.tu_moi_truong(khoi_dong=True)
    engine = engine or csdl.tao_engine(cau_hinh.db_url)
    app = FastAPI(title='Bá Nin — máy chủ trung tâm', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.cau_hinh = cau_hinh
    app.state.engine = engine
    app.state.nha_may_phien = csdl.tao_nha_may(engine)
    app.state.cong = csdl.Cong(cau_hinh.yeu_cau_cung_luc, cau_hinh.cho_cong_giay)
    app.state.kho_tep = kho_drive.tao_kho(cau_hinh)
    # Drive tài khoản kho cho bản Google Sheet cố định của Báo cáo ngày (trung_tam/bao_cao_drive.py); None: không nối Drive
    app.state.drive_kho = kho_drive.tao_drive(cau_hinh.kho_drive_token) if cau_hinh.kho_drive_token else None
    app.state.nen = khoa_chung.MotMinh(engine, 'nen')    # các luồng nền (Sheet 5 phút, Báo cáo ngày 23:00): chỉ một tiến trình chạy
    app.state.chuong_su_kien = su_kien.Chuong(lambda: app.state.nha_may_phien())
    gan_bo_bat_loi(app)
    # Giới hạn tần suất, chặn thân quá lớn, header bảo mật (trung_tam/bao_mat.py). Gắn TRƯỚC CORS (= nằm trong CORS): trả lời 429 / 413
    # của nó vẫn có header CORS, trang trong app đọc được câu báo.
    app.add_middleware(bao_mat.LopBaoMat)
    # Mã bản dựng của bản web trên mọi trả lời /api/v1/* (header X-BaNin-Ban-Web — trung_tam/routers/web.py): tab mở bản trước biết có bản mới.
    # Gắn SAU LopBaoMat (= nằm ngoài nó) để trả lời 429/413 của lớp bảo mật cũng mang header này như bản Rust (Kiểm #709).
    app.add_middleware(web.GanMaBanWeb)
    # Trang giao diện trong app gọi thẳng máy chủ (fetch kèm Authorization): chỉ các nguồn gốc của app được trình duyệt cho đọc trả lời.
    # Không dùng cookie nên không bật allow_credentials — trang lạ không có chuỗi phiên thì CORS mở cũng không gọi được gì.
    app.add_middleware(CORSMiddleware, allow_origins=list(cau_hinh.nguon_goc), allow_methods=['GET', 'POST', 'PATCH', 'PUT', 'DELETE'],
                       allow_headers=['Authorization', 'Content-Type', dong_bo.HEADER_KHOA_LAP, xac_thuc.HEADER_BAN, 'Last-Event-ID'],
                       max_age=600)
    # Ngoài cùng: mã yêu cầu (header X-Request-Id) trên mọi trả lời, kể cả 429 / 413 / CORS; ghi yêu cầu + truy vấn chậm (trung_tam/quan_sat.py)
    # số đo của tiến trình — GET /api/v1/quan-tri/so-do (routers/so_do.py); TRUNG_TAM_SO_DO_TEP đặt thì còn ghi ra tệp cho kiem-tra
    app.state.so_do = quan_sat.SoDo(os.environ.get(quan_sat.BIEN_TEP) or None, lambda: app.state.cong.tong_tu_choi)
    app.add_middleware(quan_sat.GanMaYeuCau, cham_ms=cau_hinh.cham_ms, so_do=app.state.so_do)
    quan_sat.gan_truy_van_cham(engine, cau_hinh.cham_ms)
    for mod in CAC_ROUTER:
        app.include_router(mod.router)
    return app
