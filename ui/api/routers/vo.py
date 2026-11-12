"""Vỏ ứng dụng — nhắc "Đọc bản đồ xong" ở trang khác (01-vo-ung-dung.md mục 3.5). Các hộp khai báo địa bàn (thêm địa bàn, mã xã, danh
sách đã làm, danh sách thôn) từng ở đây đã chuyển sang api/routers/quan_tri_dia_ban.py (12/11/2026 — chỉ bản có trang Quản trị địa bàn).
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends

from api.dich_vu import DichVu, dich_vu

router = APIRouter(prefix='/api', tags=['vo'])


# ---------------------------------------------------------------- nhắc "Đọc bản đồ xong" ở trang khác (01 mục 3.5)
@router.get('/vo/doc-ban-do')
def doc_ban_do(dv: DichVu = Depends(dich_vu)):
    """Việc gần nhất là Đọc bản đồ, đã xong trong 30 phút → {'co', 'so_viec_xong', 'cau', 'muc'} (câu của ban_do.tom_tat_ket_qua).
    Trình duyệt tự nhớ "đã toast / đã xem" theo so_viec_xong (trạng thái theo tab)."""
    r = dv.viec.runner
    if (r.label != 'Đọc bản đồ' or dv.viec.dang_chay() or not r.ended_at
            or datetime.now() - r.ended_at > timedelta(minutes=30)):
        return {'co': False}
    from core import ban_do as BD
    cau, muc = BD.tom_tat_ket_qua(BD.ket_qua_doc(r.tail(5000)), r.returncode, kho=dv.kho.tren_kho())
    return {'co': True, 'so_viec_xong': r.finished_count(), 'cau': cau, 'muc': 'success' if muc == 'success' else 'warning'}
