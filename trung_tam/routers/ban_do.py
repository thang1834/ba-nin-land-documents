"""Trang Bản đồ trên máy chủ trung tâm (trung_tam/ban_do.py) — nhiều người cùng xem, tìm thửa. Mọi tuyến chỉ đọc, quyền xem địa bàn;
dữ liệu do quản trị viên đẩy lên bằng lệnh day_len (tuyến ghi ở routers/nhap.py). Trả cùng dạng với /api/ban-do/… của máy chủ giao diện
trên máy (ui/api/routers/ban_do.py) để trang Vue dùng chung một cách vẽ.

GET /api/v1/dia-ban/{id}/ban-do/tong-quan                        bộ + số tờ, danh sách tờ, cách xem 2 cấp, tờ của thôn, có Bước 1
GET /api/v1/dia-ban/{id}/ban-do/to?so_to=&bo_phu=&cach=          một tờ: lớp bộ chính ghép Bước 1 + quy chủ, lớp bộ so sánh
GET /api/v1/dia-ban/{id}/ban-do/nhieu-to?so_to=a,b,…&cach=       lớp tất cả tờ (thuộc tính gọn, tối đa 40 tờ mỗi lần)
GET /api/v1/dia-ban/{id}/ban-do/can-quy-chu?cach=                thửa Bước 1 cần quy chủ (cả xã)
GET /api/v1/dia-ban/{id}/ban-do/tim-chu?q=                       thửa Bước 1 có tên chủ khớp (không dấu cũng được)

Chưa có trên máy chủ trung tâm: quy chủ (sửa tên chủ / ghi chú từ thẻ thửa) — thẻ thửa chỉ xem."""

from fastapi import APIRouter, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam.csdl import PHIEN
from trung_tam.loi import KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/ban-do')


def _db(phien, ai, id_):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    return db


def _tho(b):
    """bytes JSON dựng sẵn (bản gọn đã đóng gói / GeoJSON lớn) — khỏi jsonable_encoder của FastAPI đi đệ quy từng tọa độ."""
    return Response(b, media_type='application/json')


@router.get('/tong-quan')
def tong_quan(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.tong_quan(phien, _db(phien, ai, id_))


@router.get('/to')
def mot_to(id_: int, so_to: str = Query(..., max_length=30), bo_phu: str = Query('', max_length=60), cach: str = Query('', max_length=20),
           ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _tho(BDT.mot_to(phien, _db(phien, ai, id_), so_to, bo_phu, cach))


@router.get('/nhieu-to')
def nhieu_to(id_: int, so_to: str = Query(..., max_length=2000), cach: str = Query('', max_length=20), ai: NguoiHienTai = DANG_NHAP,
             phien: Session = PHIEN):
    return _tho(BDT.nhieu_to(phien, _db(phien, ai, id_), so_to, cach))


@router.get('/can-quy-chu')
def can_quy_chu(id_: int, cach: str = Query('', max_length=20), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.can_quy_chu(phien, _db(phien, ai, id_), cach)


@router.get('/tim-chu')
def tim_chu(id_: int, q: str = Query(..., max_length=100), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.tim_chu(phien, _db(phien, ai, id_), q)
