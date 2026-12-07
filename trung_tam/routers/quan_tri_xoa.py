"""Hạn lưu ở trang Quản trị (BM-13, người dùng chốt 29/11/2026) — chỉ quản trị viên; trang hỏi lại hai bước trước khi gửi thu=false.

POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so        {ma, ly_do, thu=true} — Xóa theo hồ sơ (dân yêu cầu / nhập nhầm): thu=true chỉ đếm những
                                                    gì của mã (kể cả số dòng nhật ký / lịch sử sẽ bỏ nội dung — không ghi gì); thu=false
                                                    xóa ảnh / PDF trên máy chủ + ẩn danh hàng + một dòng nhật ký "Xóa theo yêu cầu" (ai,
                                                    lúc, lý do) → {dem, cau}. Mã có khóa rỗng (".", "***") → 422; địa bàn có việc OCR chờ /
                                                    đang chạy đụng tới mã → 409 (cả khi xem trước)
POST /api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao {thu=true} — hồ sơ bàn giao xong quá 12 tháng: thu=true → {thang, ho_so: [{ma, tep}],
                                                    bo_qua: {khong_drive | chua_len_drive | dang_ocr: số hồ sơ}}; thu=false xóa tệp (vào
                                                    kho trước lần bàn giao, đã lên Drive) trên máy chủ, giữ hàng → {ho_so, tep_xoa, bo_qua, cau}

Không đụng Drive (bản gốc kho tệp, sao lưu) — câu trả lời nói rõ để quản trị viên xóa tay nếu cần. Chi tiết: trung_tam/xoa_ho_so.py.
Bản Rust: rust/crates/may_chu/src/tuyen_ghi/quan_tri_xoa.rs (02/12/2026) — Xóa ảnh đã bàn giao và phần xem trước của Xóa theo hồ sơ; xóa
thật của Xóa theo hồ sơ (thu=false) cửa nhường bản này."""

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import xoa_ho_so as XH
from trung_tam.csdl import PHIEN
from trung_tam import viec as V
from trung_tam.loi import DA_CO, DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1/quan-tri')


class XoaHoSoVao(BaseModel):
    ma: str = Field(min_length=1, max_length=250)
    ly_do: str = Field(min_length=3, max_length=500)
    thu: bool = True


class XoaAnhVao(BaseModel):
    thu: bool = True


def _dia_ban(phien, id_):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')


def _sau(phien, request, bg, db_id, xoa):
    XH.xoa_dia(phien, bg, request.app, db_id, xoa)


@router.post('/dia-ban/{id_}/xoa-ho-so')
def xoa_ho_so(id_: int, vao: XoaHoSoVao, request: Request, bg: BackgroundTasks, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    _dia_ban(phien, id_)
    ma = vao.ma.strip()
    if not XH.ma_hop_le(ma):
        raise LoiApi(422, DU_LIEU_SAI, f'Mã hồ sơ "{ma}" không có chữ / số nào — gõ đúng mã.', truong='ma')
    if not vao.thu:
        XH.khoa_ocr(phien, id_)                           # không ai xếp OCR mới vào giữa lúc kiểm và lúc xóa
    if mo := XH.viec_ocr_mo(phien, id_, XH._khoa()(ma)):
        raise LoiApi(409, DA_CO, f'Địa bàn đang có việc OCR chờ / đang chạy có thể ghi lại hồ sơ "{ma}" — chờ xong (hoặc hủy) rồi xóa.',
                     hien_tai=V.ra_viec(mo[0]))
    if vao.thu:
        return {'ma': ma, 'dem': XH.dem(phien, XH.tim(phien, id_, ma))}
    dem, xoa = XH.xoa_theo_yeu_cau(phien, ai, id_, ma, vao.ly_do.strip())
    if not any(v for v in dem.values()):
        raise LoiApi(404, KHONG_CO, f'Không thấy gì của hồ sơ "{ma}" ở địa bàn này.')
    _sau(phien, request, bg, id_, xoa)
    giu = f' {dem["tep_giu"]} tệp còn hồ sơ / địa bàn khác dùng nên giữ.' if dem['tep_giu'] else ''
    return {'ma': ma, 'dem': dem, 'cau': f'Đã xóa dữ liệu cá nhân của hồ sơ "{ma}" trên máy chủ ({dem["tep_xoa"]} tệp).{giu} {XH.CAU_DRIVE}'}


@router.post('/dia-ban/{id_}/xoa-anh-ban-giao')
def xoa_anh_ban_giao(id_: int, vao: XoaAnhVao, request: Request, bg: BackgroundTasks, ai: NguoiHienTai = ADMIN,
                     phien: Session = PHIEN):
    _dia_ban(phien, id_)
    kho = request.app.state.kho_tep
    if vao.thu:
        return {'thang': XH.THANG_BAN_GIAO, **XH.xem_anh_ban_giao(phien, kho, id_)}
    tom, xoa = XH.xoa_anh_ban_giao(phien, ai, kho, id_)
    _sau(phien, request, bg, id_, xoa)
    return {**tom, 'cau': f'Đã xóa {tom["tep_xoa"]} tệp của {tom["ho_so"]} hồ sơ trên máy chủ. {XH.CAU_DRIVE}'}
