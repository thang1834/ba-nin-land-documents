"""Trang Hỏi đáp của bản web / app Bá Nin 0.7.0 (docs/ban-web.md): bản web không có máy chủ giao diện 8501 nên máy chủ trung tâm trả nội
dung — cùng khuôn với /api/hoi-dap/* của 8501 (ui/api/routers/huong_dan.py) để trang dùng một cách vẽ. Nội dung và cách tìm là mã chung
ui/core/huong_dan.py; không đọc CSDL, không có dữ liệu của ai.

GET /api/v1/hoi-dap/cau-hoi?tim=   đã đăng nhập — câu hỏi thường gặp theo nhóm (Markdown thô), `tim` lọc như ô Tìm câu hỏi
GET /api/v1/hoi-dap/huong-dan      đã đăng nhập — Hướng dẫn chi tiết từng mục: mục Bản web đứng đầu

Khác 8501: không câu / đoạn chỉ cho máy quản trị, không mục Thư mục địa bàn và Kho dữ liệu chung, không nhóm câu hỏi về kho Google Drive
(huong_dan.MUC_KHONG_CO_TREN_WEB, NHOM_KHONG_CO_TREN_WEB) — bản web không dùng thư mục data/ trên máy hay kho Drive."""

from fastapi import APIRouter, Query

from trung_tam import ra_soat as RS
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

router = APIRouter(prefix='/api/v1/hoi-dap')


def _noi_dung():
    """→ core.huong_dan — mã dùng chung với giao diện trên máy (RS.loi nạp sys.path ui/ + scripts/)."""
    RS.loi()
    from core import huong_dan
    return huong_dan


@router.get('/cau-hoi')
def cau_hoi(tim: str = Query('', max_length=200), ai: NguoiHienTai = DANG_NHAP):
    hd = _noi_dung()
    tim = tim.strip()
    muc = hd.tim_hoi_dap_web(tim)
    return {'tim': tim, 'mo_dau': hd.HOI_DAP_MO_DAU_WEB, 'so_cau': len(muc),
            'nhom': [{'ten': n, 'cau': [{'cau_hoi': q, 'tra_loi': a} for _, q, a in ds]} for n, ds in hd.hoi_dap_theo_nhom(muc)]}


@router.get('/huong-dan')
def huong_dan_chi_tiet(ai: NguoiHienTai = DANG_NHAP):
    return {'muc': _noi_dung().muc_ban_web()}
