"""/api/he-thong/*: khởi động của SPA (danh sách trang, cờ bản, mã bản) và sức khỏe (chay_giao_dien.bat / khay kiểm máy chủ đã lên)."""

import config
from core import paths
from fastapi import APIRouter, Depends, Request

from api import trang
from api.dich_vu import DichVu, dich_vu

router = APIRouter(prefix='/api/he-thong', tags=['he-thong'])
TEN_UNG_DUNG = 'gtdd-giao-dien'


@router.get('/khoi-dong')
def khoi_dong(request: Request, dv: DichVu = Depends(dich_vu)):
    """Một lần mỗi lần tải trang: danh sách trang do máy chủ dựng (theo bản và chế độ kho), cờ bản phát hành, mã bản (nhắc tải lại khi
    đổi), dòng phiên bản cuối thanh bên, dấu lần nạp lại code (nap_lai: '' hoặc đổi sau mỗi lần sửa .py → F5). Không chạm
    Drive."""
    tren = dv.kho.tren_kho()
    vo = getattr(request.app.state, 'vo_nap_lai', None)        # chạy từ mã nguồn (api/vo_nap_lai); bản đóng gói không có
    return {'ma_ban': dv.ma_ban(), 'phien_ban': paths.phien_ban_ma(), 'ban_phat_hanh': config.BAN_PHAT_HANH,
            'chi_ra_soat': config.CHI_RA_SOAT, 'chi_doi_ten': config.CHI_DOI_TEN, 'khong_ocr': config.KHONG_OCR, 'che_do_kho': 'drive' if tren else 'local',
            'trang': trang.ds_trang(tren), 'thu_muc_data': str(dv.root / 'data'), 'nap_lai': dv.ma_nap,
            'nap_lai_loi': bool(vo and vo.loi), 'can_khoi_dong_lai': bool(vo and vo.can_khoi_dong_lai)}


@router.get('/suc-khoe')
def suc_khoe(dv: DichVu = Depends(dich_vu)):
    """thu_muc: thư mục Bá Nin của máy chủ đang chạy — app Bá Nin so với thư mục đã chọn để không vào nhầm giao diện của thư mục khác
    (16/11/2026: app trỏ thư mục đã xóa mà vẫn báo Đang chạy vì cổng 8501 có trả lời)."""
    return {'ok': True, 'ung_dung': TEN_UNG_DUNG, 'ma_ban': dv.ma_ban(), 'thu_muc': str(dv.root)}
