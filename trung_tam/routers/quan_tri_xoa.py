"""Hạn lưu ở trang Quản trị (BM-13, người dùng chốt 29/11/2026) — chỉ quản trị viên; trang hỏi lại hai bước trước khi gửi thu=false.

POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so        {ma, ly_do, thu=true} — Xóa theo hồ sơ (dân yêu cầu / nhập nhầm): thu=true chỉ đếm những
                                                    gì của mã (không ghi gì); thu=false xóa ảnh / PDF trên máy chủ + ẩn danh hàng + một
                                                    dòng nhật ký "Xóa theo yêu cầu" (ai, lúc, lý do) → {dem, cau}
POST /api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao {thu=true} — hồ sơ bàn giao xong quá 12 tháng: thu=true → {ho_so: [{ma, tep}]};
                                                    thu=false xóa tệp của chúng trên máy chủ, giữ hàng (mã, tờ / thửa, ngày) → {ho_so, tep_xoa, cau}

Không đụng Drive (bản gốc kho tệp, sao lưu) — câu trả lời nói rõ để quản trị viên xóa tay nếu cần. Chi tiết: trung_tam/xoa_ho_so.py.
Chỉ bản Python (cửa Rust không có hai tuyến này — chuyển sang Python như mọi tuyến chưa khai trong bảng của cửa)."""

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import xoa_ho_so as XH
from trung_tam.csdl import PHIEN
from trung_tam.loi import KHONG_CO, LoiApi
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


def _sau(request, bg, xoa):
    kho = request.app.state.kho_tep
    bg.add_task(XH.xoa_dia, kho, xoa)


@router.post('/dia-ban/{id_}/xoa-ho-so')
def xoa_ho_so(id_: int, vao: XoaHoSoVao, request: Request, bg: BackgroundTasks, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    _dia_ban(phien, id_)
    ma = vao.ma.strip()
    if vao.thu:
        return {'ma': ma, 'dem': XH.dem(phien, XH.tim(phien, id_, ma))}
    dem, xoa = XH.xoa_theo_yeu_cau(phien, ai, id_, ma, vao.ly_do.strip())
    if not any(v for v in dem.values()):
        raise LoiApi(404, KHONG_CO, f'Không thấy gì của hồ sơ "{ma}" ở địa bàn này.')
    _sau(request, bg, xoa)
    return {'ma': ma, 'dem': dem, 'cau': f'Đã xóa dữ liệu cá nhân của hồ sơ "{ma}" trên máy chủ. {XH.CAU_DRIVE}'}


@router.post('/dia-ban/{id_}/xoa-anh-ban-giao')
def xoa_anh_ban_giao(id_: int, vao: XoaAnhVao, request: Request, bg: BackgroundTasks, ai: NguoiHienTai = ADMIN,
                     phien: Session = PHIEN):
    _dia_ban(phien, id_)
    if vao.thu:
        return {'thang': XH.THANG_BAN_GIAO, 'ho_so': XH.xem_anh_ban_giao(phien, id_)}
    tom, xoa = XH.xoa_anh_ban_giao(phien, ai, id_)
    _sau(request, bg, xoa)
    return {**tom, 'cau': f'Đã xóa {tom["tep_xoa"]} tệp của {tom["ho_so"]} hồ sơ trên máy chủ. {XH.CAU_DRIVE}'}
