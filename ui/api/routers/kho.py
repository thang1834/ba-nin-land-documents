"""/api/kho/*: trạng thái kho cho thăm dò định kỳ — không chạm Drive. Đăng nhập / đăng xuất / số liệu / đọc lại: phiên C1 thêm."""

from fastapi import APIRouter, Depends

from api.dich_vu import DichVu, dich_vu

router = APIRouter(prefix='/api/kho', tags=['kho'])


@router.get('/trang-thai')
def trang_thai(dv: DichVu = Depends(dich_vu)):
    return dv.kho.trang_thai()
