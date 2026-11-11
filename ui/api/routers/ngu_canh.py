"""Ngữ cảnh địa bàn / thôn (01-vo-ung-dung.md mục 12): đọc, tự chọn địa bàn đầu, đổi địa bàn, đổi thôn — bản tối thiểu cho thanh bên
của nền móng. Hộp thoại Thêm địa bàn, Mã xã, Danh sách đã làm, bảng thôn: phiên C1 thêm (/api/dia-ban/*, /api/thon/*)."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

import config
from api.dich_vu import DichVu, dich_vu

router = APIRouter(prefix='/api', tags=['ngu-canh'])


class DoiDiaBan(BaseModel):
    dia_ban: str


class DoiThon(BaseModel):
    tdp: str = ''


@router.get('/ngu-canh')
def doc(dv: DichVu = Depends(dich_vu)):
    return dv.ngu_canh.hien_tai()


@router.post('/ngu-canh/tu-chon')
def tu_chon(dv: DichVu = Depends(dich_vu)):
    """SPA gọi khi GET /api/ngu-canh trả dia_ban null: máy có địa bàn mà cau_hinh.json chưa ghi → chọn địa bàn đầu tiên."""
    return dv.ngu_canh.tu_chon()


@router.get('/dia-ban/danh-sach')
def danh_sach(dv: DichVu = Depends(dich_vu)):
    """Danh sách cho ô Tỉnh / Phường: địa bàn đang làm không có trong danh sách vẫn chèn đầu; chế độ kho kèm câu lỗi kho hoặc cờ
    chưa chia sẻ (không chặn trang ở đây — cổng ở các tuyến dữ liệu). Mỗi địa bàn kèm cấp đơn vị để thanh bên ghi đúng chữ trước ô
    chọn (11/11/2026): cap_tinh 'Thành phố' / 'Tỉnh', cap_xa 'Xã' / 'Phường' / 'Đặc khu'; '' = chưa biết (config.cap_tinh, cap_xa)."""
    nc = dv.ngu_canh
    ds, loi = nc.ds_dia_ban()
    hien = config.DIA_BAN
    chua_chia_se = dv.kho.tren_kho() and bool(hien) and hien not in ds and not loi
    if hien and hien not in ds:
        ds = [hien] + ds
    da_nho = config.ten_dia_ban(dv.root)
    return {'ds': [{'ma': d, 'tinh': d.split('/')[0], 'ten_tinh': config.ten_co_dau(d, da_nho)[0],
                    'ten_xa': config.ten_co_dau(d, da_nho)[1], 'cap_tinh': config.cap_tinh(d), 'cap_xa': config.cap_xa(d)} for d in ds],
            'loi': loi, 'chua_chia_se': chua_chia_se, 'tren_kho': dv.kho.tren_kho()}


@router.put('/dia-ban/dang-chon')
def doi_dia_ban(than: DoiDiaBan, dv: DichVu = Depends(dich_vu)):
    """Lệnh đổi địa bàn (không so ngữ cảnh cũ — chính nó là lệnh đổi). Đang chạy việc → 423; địa bàn ngoài danh sách → 422."""
    return dv.ngu_canh.doi_dia_ban(than.dia_ban)


@router.get('/thon/danh-sach')
def ds_thon(dv: DichVu = Depends(dich_vu)):
    ds, nguon = dv.ngu_canh.ds_thon()
    return {'lua_chon': ds, 'dang_chon': dv.ngu_canh.tdp_hien(), 'nguon': nguon}


@router.put('/thon/dang-chon')
def doi_thon(than: DoiThon, request: Request, dv: DichVu = Depends(dich_vu)):
    """Đổi thôn (chỉ so ngữ cảnh địa bàn — 01 mục 12). Đang chạy việc → 423; thôn ngoài danh sách → 422."""
    return dv.ngu_canh.doi_tdp(request.headers, than.tdp)
