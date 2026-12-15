"""Trang Bản đồ trên máy chủ trung tâm (trung_tam/ban_do.py) — nhiều người cùng xem, tìm thửa, quy chủ. Bản đồ + Bước 1 do quản trị
viên đẩy lên bằng lệnh day_len (tuyến ghi ở routers/nhap.py). Trả cùng dạng với /api/ban-do/… của máy chủ giao diện trên máy
(ui/api/routers/ban_do.py) để trang Vue dùng chung một cách vẽ. `tdp` (to, nhieu-to, can-quy-chu, thua, quy-chu): Thôn / TDP đang chọn —
một trong tong-quan `tdp_ds`, '' = cả xã.

GET /api/v1/dia-ban/{id}/ban-do/tong-quan                        bộ + số tờ, danh sách tờ, cách xem 2 cấp, tờ của thôn, có Bước 1,
                                                                 TDP lọc được (tdp_ds), sua_duoc (quyền sửa: thẻ có tab Quy chủ)
GET /api/v1/dia-ban/{id}/ban-do/to?so_to=&bo_phu=&cach=          một tờ: lớp bộ chính ghép Bước 1 + quy chủ, lớp bộ so sánh
GET /api/v1/dia-ban/{id}/ban-do/nhieu-to?so_to=a,b,…&cach=&bo=   lớp tất cả tờ (thuộc tính gọn, tối đa 40 tờ mỗi lần; bo: bản của bộ đó)
GET /api/v1/dia-ban/{id}/ban-do/can-quy-chu?cach=                thửa Bước 1 cần quy chủ (cả xã)
GET /api/v1/dia-ban/{id}/ban-do/tim-chu?q=                       thửa Bước 1 có tên chủ khớp (không dấu cũng được)
GET /api/v1/dia-ban/{id}/ban-do/sheet-drive?tdp=                 file sheet TDP trên Drive {tdp, ten_file, url} (chưa ánh xạ → url None)
GET /api/v1/dia-ban/{id}/ban-do/thua?so_to=&ma=&cach=&tdp=       tab Quy chủ của thẻ thửa (giá trị lúc mở thẻ)
PUT /api/v1/dia-ban/{id}/ban-do/quy-chu                          quyền sửa — {so_to, ma, gia_tri, goc, cach?, tdp?}: tự lưu ô đổi (mẫu tuyến
                                                                 ghi: Idempotency-Key, khóa theo thửa, nhật ký, sự kiện 'quy_chu')
PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don                   quyền sửa — như /quy-chu cho tab Tiến độ đơn: {so_to, ma, gia_tri, goc, cach?, tdp?}
PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don/hang-loat         quyền sửa — {ma: [...], trang_thai}: chỉ thửa đang 'đã kiểm, chưa ký' mới chuyển
GET /api/v1/dia-ban/{id}/ban-do/dien-thoai?cach=&bo=             app Bá Nin Quét: cách xem có + danh sách tờ kèm phien_ban (mặc định tờ 2 cấp)
GET /api/v1/dia-ban/{id}/ban-do/dien-thoai/to?so_to=&cach=&bo=   app Bá Nin Quét: tờ kèm tọa độ VN-2000 + chủ đã ghép (tối đa 40 tờ)"""

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import ban_do as BDT
from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import KHONG_CO, LoiApi
from trung_tam.sheet_tdp import sheet_drive
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/ban-do')
TDP = Query('', max_length=200)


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
    out = BDT.tong_quan(phien, _db(phien, ai, id_))
    try:                                                    # thẻ thửa có ô Quy chủ hay chỉ xem (quyền xem địa bàn)
        kiem_quyen(phien, ai, id_, 'sua')
        out['sua_duoc'] = True
    except LoiApi:
        out['sua_duoc'] = False
    return out


@router.get('/to')
def mot_to(id_: int, so_to: str = Query(..., max_length=30), bo_phu: str = Query('', max_length=60), cach: str = Query('', max_length=20),
           tdp: str = TDP, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _tho(BDT.mot_to(phien, _db(phien, ai, id_), so_to, bo_phu, cach, tdp))


@router.get('/nhieu-to')
def nhieu_to(id_: int, so_to: str = Query(..., max_length=2000), cach: str = Query('', max_length=20), tdp: str = TDP,
             bo: str = Query('', max_length=60), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _tho(BDT.nhieu_to(phien, _db(phien, ai, id_), so_to, cach, tdp, bo))


@router.get('/can-quy-chu')
def can_quy_chu(id_: int, cach: str = Query('', max_length=20), tdp: str = TDP, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.can_quy_chu(phien, _db(phien, ai, id_), cach, tdp)


@router.get('/tim-chu')
def tim_chu(id_: int, q: str = Query(..., max_length=100), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.tim_chu(phien, _db(phien, ai, id_), q)


@router.get('/sheet-drive')
def sheet_drive_tdp(id_: int, tdp: str = TDP, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _db(phien, ai, id_)          # quyền xem địa bàn như các tuyến đọc bản đồ khác
    return sheet_drive(tdp)


@router.get('/thua')
def the_thua(id_: int, so_to: str = Query(..., max_length=30), ma: str = Query(..., max_length=80), cach: str = Query('', max_length=20),
             tdp: str = TDP, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.the_thua(phien, _db(phien, ai, id_), so_to, ma, cach, tdp)


class QuyChuVao(BaseModel):
    so_to: str = Field(max_length=30)
    ma: str = Field(max_length=80)
    gia_tri: dict[str, str]                 # {'chu': …, 'ghi_chu': …} — ô đang có trên thẻ
    goc: dict[str, str]                     # giá trị các ô lúc mở thẻ
    cach: str = Field('', max_length=20)
    tdp: str = Field('', max_length=200)


@router.put('/quy-chu')
def quy_chu(id_: int, vao: QuyChuVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = _db(phien, ai, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    kq = BDT.luu_quy_chu(phien, ai, db, vao.so_to, vao.ma, vao.gia_tri, vao.goc, vao.cach, vao.tdp)
    return dong_bo.tra_loi(phien, lap, 200, kq)


class TrangThaiDonVao(BaseModel):
    so_to: str = Field(max_length=30)
    ma: str = Field(max_length=80)
    gia_tri: dict[str, str]                 # {'trang_thai': …, 'in_lai': …, 'ghi_chu_don': …} — ô tab Tiến độ đơn
    goc: dict[str, str]                     # giá trị các ô lúc mở thẻ
    cach: str = Field('', max_length=20)
    tdp: str = Field('', max_length=200)


@router.put('/trang-thai-don')
def trang_thai_don(id_: int, vao: TrangThaiDonVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = _db(phien, ai, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    kq = BDT.luu_trang_thai_don(phien, ai, db, vao.so_to, vao.ma, vao.gia_tri, vao.goc, vao.cach, vao.tdp)
    return dong_bo.tra_loi(phien, lap, 200, kq)


class TrangThaiDonHangLoatVao(BaseModel):
    ma: list[str]                           # mã tờ-thửa, tối đa BDT.HANG_LOAT_TOI_DA (kiểm trong hàm)
    trang_thai: str = Field(max_length=30)


@router.put('/trang-thai-don/hang-loat')
def trang_thai_don_hang_loat(id_: int, vao: TrangThaiDonHangLoatVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP,
                             phien: Session = PHIEN):
    db = _db(phien, ai, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    kq = BDT.chuyen_trang_thai_don_hang_loat(phien, ai, db, vao.ma, vao.trang_thai)
    return dong_bo.tra_loi(phien, lap, 200, kq)


CACH_DT = Query(None, max_length=20)        # bỏ trống = mặc định (tờ 2 cấp nếu có, không thì bộ chính); '' = theo bộ `bo`


@router.get('/dien-thoai')
def dien_thoai(id_: int, cach: str | None = CACH_DT, bo: str = Query('', max_length=60), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return BDT.dien_thoai_ds(phien, _db(phien, ai, id_), cach, bo)


@router.get('/dien-thoai/to')
def dien_thoai_to(id_: int, so_to: str = Query(..., max_length=2000), cach: str | None = CACH_DT, bo: str = Query('', max_length=60),
                  ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _tho(BDT.dien_thoai_to(phien, _db(phien, ai, id_), so_to, cach, bo))
