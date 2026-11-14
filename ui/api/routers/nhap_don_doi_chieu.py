"""Bảng "Đối chiếu chủ" của trang Nhập đơn đăng ký (14/11/2026; phần thuần ở core/doi_chieu_chu.py): họ tên trên các đơn đã lưu khác cột
Thông tin chủ của danh sách phân loại Bước 1 — xem, "Dùng tên trên đơn" (ghi qua nhật ký quy chủ), "Giữ nguyên". Chỉ chế độ máy."""

from typing import Annotated

from core import doi_chieu_chu as DC
from core import so_don as SD, thong_bao
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from api.dich_vu import DichVu, dich_vu
from api.loi import FILE_DANG_MO, LOI_NGHIEP_VU, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api.routers.nhap_don import _chi_che_do_may, _gd1_phu, _sach

router = APIRouter(prefix='/api/nhap-don/doi-chieu-chu', tags=['nhap-don'], dependencies=[Depends(_chi_che_do_may)])
IdDong = Annotated[str, StringConstraints(max_length=200)]
CAU_CHUA_CO_BUOC1 = 'Địa bàn chưa có danh sách phân loại Bước 1 — chưa có gì để đối chiếu.'


def _bang(dv, nc):
    """(dòng lệch, số dòng đã Giữ nguyên, {TDP: phiên Bước 1}) | LoiApi 422 khi chưa có Bước 1 / không đọc được."""
    from core import ban_do as BD
    gd1, dot, loi = _gd1_phu(dv, nc)
    if not dot or loi:
        raise LoiApi(422, LOI_NGHIEP_VU, loi or CAU_CHUA_CO_BUOC1)
    so = SD.SoDon(nc.dd['NHAP_DON_DIR'])
    don_ds = [(n, r) for n in so.cac_ngay() for r in so.liet_ke_ngay(n)]
    dong, an = DC.lap_bang(don_ds, gd1, lambda to, th: BD.ma_to_thua(_sach(to), _sach(th)) if to and th else '',
                           DC.doc_giu(nc.dd['NHAP_DON_DIR']))
    return dong, an, dot


@router.get('')
def bang(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Danh sách thửa có họ tên trên đơn đã lưu khác Thông tin chủ (ô trống không tính), kèm số theo kiểu lệch và số dòng đã Giữ nguyên."""
    dong, an, _ = _bang(dv, nc)
    dem = {k: 0 for k in DC.KIEU}
    for d in dong:
        dem[d['kieu']] += 1
    return {'dong': dong, 'dem': dem, 'da_giu': an, 'kieu': DC.KIEU}


class CacDong(BaseModel):
    ids: list[IdDong] = Field(..., min_length=1, max_length=5000)


def _chon(dong, ids):
    """Dòng của bảng hiện tại có id trong ids (dòng đã đổi / đã hết lệch từ lúc trang đọc: bỏ qua)."""
    co = set(ids)
    return [d for d in dong if d['id'] in co]


@router.post('/dung-ten-don')
def dung_ten_don(than: CacDong, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Ghi họ tên trên đơn vào ô Thông tin chủ của các dòng chọn (nhật ký quy chủ + ghi nền file phân loại). Hai dòng khác tên cùng một
    thửa (nhiều đơn) → 422, chưa ghi gì. Nhật ký đang mở trong Excel → 423. → số thửa đã ghi, số dòng bỏ qua (đã đổi từ lúc đọc)."""
    dong, _, dot = _bang(dv, nc)
    chon = _chon(dong, than.ids)
    ten_thua = {}
    for d in chon:
        ten_thua.setdefault(d['ma_thua'], set()).add(DC.chuan(d['ten_don']))
    trung = sorted(m for m, t in ten_thua.items() if len(t) > 1)
    if trung:
        raise LoiApi(422, LOI_NGHIEP_VU, f'Thửa {", ".join(trung[:5])} có nhiều đơn khác tên đang được chọn cùng lúc — chọn một tên cho mỗi thửa.')
    with dv.khoa.giu(f'doi_chieu_chu:{dv.root}:{nc.dia_ban}', cau='Đang ghi đối chiếu chủ ở tab khác — chờ xong rồi bấm lại.'):
        try:
            n = DC.dung_ten_don(nc.dd, dot, chon)
        except PermissionError:
            raise LoiApi(423, FILE_DANG_MO, f'Chưa ghi được: {nc.dd["BAN_DO_NHAT_KY"].name} đang mở trong Excel — đóng Excel rồi bấm lại.') from None
        except (OSError, ValueError) as e:
            raise LoiApi(422, LOI_NGHIEP_VU, f'Chưa ghi được Thông tin chủ: {thong_bao.cau_loi(e)}') from None
    return {'so_thua': n, 'bo_qua': len(set(than.ids)) - len(chon)}


@router.post('/giu-nguyen')
def giu_nguyen(than: CacDong, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Đánh dấu đã xem, giữ Thông tin chủ hiện tại: dòng không hiện lại cho tới khi tên trên đơn hay Thông tin chủ đổi."""
    dong, _, _ = _bang(dv, nc)
    chon = _chon(dong, than.ids)
    with dv.khoa.giu(f'doi_chieu_chu:{dv.root}:{nc.dia_ban}', cau='Đang ghi đối chiếu chủ ở tab khác — chờ xong rồi bấm lại.'):
        try:
            n = DC.ghi_giu(nc.dd['NHAP_DON_DIR'], {DC.khoa_giu(d['ma_thua'], d['ten_don'], d['chu_hien']):
                                                   {'luc': DC.luc_nay(), 'don_id': d['don_id']} for d in chon})
        except OSError as e:
            raise LoiApi(422, LOI_NGHIEP_VU, f'Chưa ghi được: {thong_bao.cau_loi(e)}') from None
    return {'so_dong': n, 'bo_qua': len(set(than.ids)) - len(chon)}
