"""Tiếp nhận hồ sơ quét (GĐ6, trung_tam/tiep_nhan.py) — điện thoại Bá Nin Quét và trang Tiếp nhận của app gọi.

GET    /api/v1/dia-ban/{id}/tiep-nhan?ngay=yyyy-mm-dd|hom-nay&cua_toi=1   quyền xem — hồ sơ của ngày + kiểm lô + các ngày có hồ sơ
GET    /api/v1/dia-ban/{id}/tiep-nhan/tim?tu=                            quyền xem — tìm theo mã trên mọi ngày
POST   /api/v1/dia-ban/{id}/tiep-nhan             quyền sửa — {thon} → 201 hồ sơ mới (Đang chụp)
POST   /api/v1/dia-ban/{id}/tiep-nhan/chuyen      quyền sửa — {ngay, ca_chua_kiem?, ids?} → kết quả từng hồ sơ + việc OCR đã xếp
GET    /api/v1/dia-ban/{id}/tiep-nhan/bo-sung     quyền xem — hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi điện thoại (Chụp bổ sung)
GET    /api/v1/tiep-nhan/{id}                     quyền xem — một hồ sơ (+ kiểm)
POST   /api/v1/tiep-nhan/{id}/trang               quyền sửa — multipart anh (JPEG/PNG), loai GCN|GT, op?, thay? → {trang, rev, da_co}
DELETE /api/v1/tiep-nhan/{id}/trang/{trang_id}    quyền sửa → {rev}
POST   /api/v1/tiep-nhan/{id}/trang/{trang_id}/xoay  quyền sửa — {do: 90|-90|180, rev?}
GET    /api/v1/tiep-nhan/{id}/trang/{trang_id}/anh?canh=   quyền xem — JPEG đã xoay (canh: thu nhỏ, 160–2000)
PUT    /api/v1/tiep-nhan/{id}/ma                  quyền sửa — {ma, rev?, boi?} (boi: dien_thoai | tay)
PUT    /api/v1/tiep-nhan/{id}/thon                quyền sửa — {thon, rev?}
POST   /api/v1/tiep-nhan/{id}/hoan-tat            quyền sửa — {rev?}
POST   /api/v1/tiep-nhan/{id}/mo-lai              quyền sửa — {rev?}
GET    /api/v1/tiep-nhan/{id}/nguon-gt            quyền xem — hồ sơ cùng ngày có GT (Dùng GT của hồ sơ khác)
POST   /api/v1/tiep-nhan/{id}/gt-tu/{nguon_id}    quyền sửa — {rev?}: chép trang GT của hồ sơ nguồn (cùng tệp trong kho)
DELETE /api/v1/tiep-nhan/{id}                     quyền sửa — hủy (hồ sơ đã chuyển → 409)

Tuyến JSON ghi nhận Idempotency-Key (mục 5c của docs/may-chu-trung-tam.md); tuyến gửi trang chống trùng bằng `op` (điện thoại gửi lại
cùng op sau khi mất mạng → trả trang đã nhận, `da_co: true`). `rev` gửi kèm mà lệch → 409 du_lieu_doi kèm `hien_tai`. Mọi thay đổi có
nhật ký + sự kiện `tn_ho_so` (trang Tiếp nhận tự cập nhật qua /api/v1/su-kien)."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
ANH_TOI_DA = 25 * 1024 * 1024                    # một ảnh điện thoại gửi (trước chuẩn hóa)


class TaoVao(BaseModel):
    thon: str = Field(min_length=1, max_length=200)


class RevVao(BaseModel):
    rev: int | None = None


class MaVao(RevVao):
    ma: str = Field(min_length=1, max_length=60)
    boi: Literal['dien_thoai', 'tay'] = 'dien_thoai'


class ThonVao(RevVao):
    thon: str = Field(min_length=1, max_length=200)


class XoayVao(RevVao):
    do: Literal[90, -90, 180]


class ChuyenVao(BaseModel):
    ngay: date
    ca_chua_kiem: bool = False
    ids: list[int] | None = Field(default=None, max_length=2000)


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được ảnh — báo quản trị viên.')
    return kho


def _dia_ban(phien, ai, id_, can):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, can)


def _ho_so(phien, ai, id_, can, khoa=False):
    h = TN.doc(phien, id_, khoa=khoa)
    kiem_quyen(phien, ai, h.dia_ban_id, can)
    return h


def _json(phien, h, ai=None, kiem=True):
    trang = TN.cac_trang(phien, [h.id])[h.id]
    k = None
    if kiem and h.trang_thai in TN.CHO:
        cung = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == h.dia_ban_id, M.TnHoSo.ngay == h.ngay)).scalars().all()
        k = TN.kiem_ngay(cung, TN.cac_trang(phien, [x.id for x in cung])).get(h.id, [])
    return TN.ra_ho_so(h, trang, ai, k)


def _ghi(phien, ai, id_, lap, viec, rev=None):
    """Mẫu tuyến ghi một hồ sơ: quyền sửa → khóa lặp → khóa hàng → kiểm rev → việc → trả hồ sơ mới."""
    h = TN.doc(phien, id_)
    kiem_quyen(phien, ai, h.dia_ban_id, 'sua')
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    h = TN.doc(phien, id_, khoa=True)
    TN.kiem_rev(h, rev, lambda x: _json(phien, x, ai, kiem=False))
    viec(h)
    return dong_bo.tra_loi(phien, lap, 200, _json(phien, h, ai))


# ------------------------------------------------------------------------------------------------------------ danh sách
@router.get('/dia-ban/{id_}/tiep-nhan')
def danh_sach(id_: int, ngay: str = Query('hom-nay', max_length=10), cua_toi: bool = False, ai: NguoiHienTai = DANG_NHAP,
              phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    hom_nay = TN.hom_nay()
    try:
        ngay_d = hom_nay if ngay == 'hom-nay' else date.fromisoformat(ngay)
    except ValueError:
        raise LoiApi(422, DU_LIEU_SAI, 'Ngày phải dạng yyyy-mm-dd.', truong='ngay') from None
    su_kien_id = dong_bo.id_su_kien_moi_nhat(phien)
    cac, trang_cua = TN.ho_so_ngay(phien, id_, ngay_d)
    kiem = TN.kiem_ngay(cac, trang_cua)
    _, _, _, KT, KL = TN.loi()
    ds = [TN.ra_ho_so(h, trang_cua[h.id], ai, kiem.get(h.id) if h.trang_thai in TN.CHO else None)
          for h in cac if not cua_toi or h.nguoi_dung_id == ai.nguoi.id]
    ngay_so = phien.execute(select(M.TnHoSo.ngay, func.count()).where(M.TnHoSo.dia_ban_id == id_, M.TnHoSo.trang_thai != 'huy')
                            .group_by(M.TnHoSo.ngay).order_by(M.TnHoSo.ngay.desc())).all()
    cac_ngay = [{'ngay': n.isoformat(), 'so': s} for n, s in ngay_so]
    if hom_nay.isoformat() not in {x['ngay'] for x in cac_ngay}:
        cac_ngay.insert(0, {'ngay': hom_nay.isoformat(), 'so': 0})
    cho = [h for h in ds if h['trang_thai'] in TN.CHO]
    return {'hom_nay': hom_nay.isoformat(), 'ngay': ngay_d.isoformat(), 'cac_ngay': cac_ngay, 'ho_so': TN.sap_xep(ds),
            'kiem': KL.tong({h.id: kiem.get(h.id, []) for h in cac if h.trang_thai in TN.CHO}),
            'chuyen_ngay': sum(1 for h in cho if KL.chuyen_duoc(kiem.get(h['id'], []), False)),
            'chuyen_khi_tich': sum(1 for h in cho if KL.chuyen_duoc(kiem.get(h['id'], []), True)),
            'tong': {'ho_so': sum(1 for h in ds if h['trang_thai'] != 'huy'),
                     'trang': sum(len(h['trang']) for h in ds if h['trang_thai'] != 'huy'),
                     'dang_chup': sum(1 for h in ds if h['trang_thai'] == 'dang_chup')},
            'thon': list(phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == id_).order_by(M.Thon.thu_tu, M.Thon.ten)).scalars()),
            'su_kien_id': su_kien_id}


@router.get('/dia-ban/{id_}/tiep-nhan/tim')
def tim(id_: int, tu: str = Query(min_length=1, max_length=60), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    chu = ''.join(tu.split()).upper()
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == id_, M.TnHoSo.ma.is_not(None),
                                               func.upper(func.replace(M.TnHoSo.ma, ' ', '')).contains(chu))
                        .order_by(M.TnHoSo.ngay.desc(), M.TnHoSo.id.desc()).limit(100)).scalars().all()
    trang_cua = TN.cac_trang(phien, [h.id for h in cac])
    return {'ho_so': [TN.ra_ho_so(h, trang_cua[h.id], ai) for h in cac]}


@router.get('/dia-ban/{id_}/tiep-nhan/bo-sung')
def bo_sung(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    return {'ngay': TN.hom_nay().isoformat(), 'ho_so': TN.bo_sung(phien, ai, id_)}


# ------------------------------------------------------------------------------------------------------------ một hồ sơ
@router.post('/dia-ban/{id_}/tiep-nhan', status_code=201)
def tao(id_: int, vao: TaoVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    _dia_ban(phien, ai, id_, 'sua')
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    h = TN.tao(phien, ai, id_, ' '.join(vao.thon.split()))
    return dong_bo.tra_loi(phien, lap, 201, _json(phien, h, ai))


@router.get('/tiep-nhan/{id_}')
def mot(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return _json(phien, _ho_so(phien, ai, id_, 'xem'), ai)


@router.post('/tiep-nhan/{id_}/trang')
def gui_trang(id_: int, request: Request, anh: UploadFile = File(...), loai: Literal['GCN', 'GT'] = Form(...),
                    op: str | None = Form(None, min_length=8, max_length=80), thay: int | None = Form(None),
                    ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    kho = _kho(request)
    du_lieu = anh.file.read(ANH_TOI_DA + 1)    # tuyến đồng bộ: chạy trong luồng riêng, không chặn vòng sự kiện
    if len(du_lieu) > ANH_TOI_DA:
        raise LoiApi(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    h = _ho_so(phien, ai, id_, 'sua', khoa=True)
    t, da_co = TN.nhan_trang(phien, kho, ai, h, loai, du_lieu, op, thay)
    return {'trang': TN.ra_trang(t), 'rev': h.phien_ban, 'da_co': da_co}


@router.delete('/tiep-nhan/{id_}/trang/{trang_id}')
def xoa_trang(id_: int, trang_id: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    h = _ho_so(phien, ai, id_, 'sua', khoa=True)
    TN.xoa_trang(phien, ai, h, trang_id)
    return {'rev': h.phien_ban, 'ho_so': _json(phien, h, ai)}


@router.post('/tiep-nhan/{id_}/trang/{trang_id}/xoay')
def xoay_trang(id_: int, trang_id: int, vao: XoayVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN,
               lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.xoay_trang(phien, ai, h, trang_id, vao.do), vao.rev)


@router.get('/tiep-nhan/{id_}/trang/{trang_id}/anh')
def anh_trang(id_: int, trang_id: int, request: Request, canh: int | None = Query(None, ge=160, le=2000),
              ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    kho = _kho(request)
    h = _ho_so(phien, ai, id_, 'xem')
    t = phien.get(M.TnTrang, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise LoiApi(404, KHONG_CO, 'Trang này không còn trong hồ sơ.')
    try:
        jpeg = TN.jpeg_trang(kho, phien, t, canh)
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Ảnh của trang này không còn trong kho tệp của máy chủ.') from None
    return Response(jpeg, media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})


@router.put('/tiep-nhan/{id_}/ma')
def dat_ma(id_: int, vao: MaVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.dat_ma(phien, ai, h, vao.ma, vao.boi), vao.rev)


@router.put('/tiep-nhan/{id_}/thon')
def doi_thon(id_: int, vao: ThonVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.doi_thon(phien, ai, h, ' '.join(vao.thon.split())), vao.rev)


@router.post('/tiep-nhan/{id_}/hoan-tat')
def hoan_tat(id_: int, vao: RevVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.hoan_tat(phien, ai, h), vao.rev)


@router.post('/tiep-nhan/{id_}/mo-lai')
def mo_lai(id_: int, vao: RevVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.mo_lai(phien, ai, h), vao.rev)


@router.get('/tiep-nhan/{id_}/nguon-gt')
def nguon_gt(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return {'ho_so': TN.nguon_gt(phien, ai, _ho_so(phien, ai, id_, 'xem'))}


@router.post('/tiep-nhan/{id_}/gt-tu/{nguon_id}')
def gt_tu(id_: int, nguon_id: int, vao: RevVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.chep_gt(phien, ai, h, nguon_id), vao.rev)


@router.delete('/tiep-nhan/{id_}')
def huy(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    return _ghi(phien, ai, id_, lap, lambda h: TN.huy(phien, ai, h))


# ------------------------------------------------------------------------------------------------------------ chuyển
@router.post('/dia-ban/{id_}/tiep-nhan/chuyen')
def chuyen(id_: int, vao: ChuyenVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN,
           lap: YeuCauLap = KHOA_LAP):
    _dia_ban(phien, ai, id_, 'sua')
    kho = _kho(request)
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    kq = TN.chuyen(phien, kho, ai, id_, vao.ngay, vao.ca_chua_kiem, set(vao.ids) if vao.ids is not None else None)
    if not kq['ket_qua']:
        raise LoiApi(409, 'khong_co_ho_so', 'Không có hồ sơ nào chuyển được (hồ sơ phải đã Hoàn tất; hồ sơ lỗi / cần kiểm mã ở lại).')
    return dong_bo.tra_loi(phien, lap, 200, kq)
