"""/api/viec/*: trạng thái việc đang chạy / gần nhất (thăm dò 1 s khi chạy, 3 s khi rảnh), log tăng dần, tải log, dừng.
Việc của từng trang chỉ có POST khởi chạy ở router của trang (10-tong-hop.md mục 4b.2); dừng luôn ở đây, rẽ theo loại việc."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from api import chay_buoc as CB
from api.dich_vu import DichVu, dich_vu
from api.ngu_canh import NC, nc_ghi

router = APIRouter(prefix='/api/viec', tags=['viec'])


@router.get('/trang-thai')
def trang_thai(dong: int = Query(0, ge=0, le=500), dv: DichVu = Depends(dich_vu)):
    """dong > 0: kèm `dong_cuoi` (n dòng log cuối có số thứ tự). `dau_vet` đổi khi có gì mới — SPA so để biết cần tải lại.
    `trang` (12/11/2026): mã trang của việc ('' = không xác định) — thanh bên thu gọn trỏ sang trang đó, thông báo nổi khi việc xong."""
    return {**dv.viec.trang_thai(dong=dong), 'trang': CB.trang_cua_viec(dv)}


@router.get('/log')
def log(sau: int = Query(0, ge=0), dv: DichVu = Depends(dich_vu)):
    return dv.viec.log(sau=sau)


@router.get('/log/tai')
def tai_log(dv: DichVu = Depends(dich_vu)):
    ten, nd = dv.viec.tai_log()
    from urllib.parse import quote
    return Response(nd, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f"attachment; filename*=utf-8''{quote(ten)}"})


@router.post('/dung')
def dung(nc: NC = Depends(nc_ghi(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """⏹ Dừng → Xác nhận dừng. Mang ngữ cảnh như mọi lệnh ghi (tab cũ không dừng nhầm việc sau khi tab khác đổi địa bàn)."""
    return {'da_dung': dv.viec.dung(), **dv.viec.trang_thai()}
