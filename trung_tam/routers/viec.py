"""Hàng đợi việc (trung_tam/viec.py) — người dùng xếp / xem / hủy việc; máy làm việc (máy quản trị chạy OCR, đọc DGN — "thợ") nhận việc,
gia hạn, báo xong / lỗi.

POST /api/v1/dia-ban/{id}/viec         quyền sửa — {loai, tham_so?, phien_ocr_id?, khoa_trung?} → 201; trùng khoa_trung đang mở → 409 da_co;
                                       loại việc ảnh của máy thợ (viec.LOAI_ANH: anh_trang, doc_phieu…) → 422 (chỉ máy chủ tự xếp);
                                       việc gọi 9router (may_tho.dung_llm) / nhắm máy thợ của quản trị viên: chỉ quản trị viên (403)
GET  /api/v1/dia-ban/{id}/viec         quyền xem — việc của địa bàn, mới nhất trước (?trang_thai=, ?gioi_han= tối đa 200, ?gon=true:
                                       `ket_qua` bỏ các khóa nặng KHOA_NANG — kế hoạch đổi tên, hai nhật ký, kết quả từng file — và ghi tên
                                       khóa đã bỏ vào `ket_qua.rut_gon`; trang theo dõi danh sách dùng bản gọn, cần đủ thì đọc một việc)
GET  /api/v1/dia-ban/{id}/viec-ton     quyền xem — thanh bên (28/11/2026, trung_tam/viec_ton.py): {may_tho: {song, nghe_luc}, viec: {cho,
                                       dang_lam, so_cua_toi, cua_toi: [{id, loai, trang_thai, tien_do}]}, ton: {tiep_nhan,
                                       tiep_nhan_tong, so_ngay, chua_kiem, bao_cao}} — chỉ đếm, không tên máy thợ
GET  /api/v1/viec/{id}                 quyền xem — một việc, `ket_qua` đầy đủ
POST /api/v1/viec/{id}/huy             quyền sửa — hủy việc đang chờ / đang làm
POST /api/v1/viec/nhan                 quản trị viên — {loai: [...], dia_ban_id?, giay_thue?, may?: {ten_may, ten_may_nb, llm: {ok, ly_do}}}
                                       → {viec: {...} | null}; `may`: máy thợ báo tên máy + tình trạng 9router (lưu vào thiết bị)
POST /api/v1/viec/{id}/gia-han         quản trị viên, đúng thiết bị đang giữ — {lan_nhan, giay_thue?, tien_do?, thong_bao?}
POST /api/v1/viec/{id}/xong            như trên — {lan_nhan, ket_qua?}
POST /api/v1/viec/{id}/loi             như trên — {lan_nhan, loi, thu_lai?, ket_qua?} (ket_qua: nhật ký để lại khi việc kết thúc ở lỗi)

Các lệnh ghi nhận Idempotency-Key (máy làm việc mất mạng giữa lúc báo xong, gửi lại không thành lỗi `mat_viec`). Tạo / hủy / xong / lỗi
có nhật ký; mọi chuyển trạng thái có sự kiện `viec`."""

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import dong_bo, nhat_ky, viec_ton
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
MAU_LOAI = r'^[a-z0-9_]{1,40}$'
GIAY_THUE = Field(default=V.GIAY_THUE_MAC_DINH, ge=30, le=3600)
# 02/12/2026 (kiểm chéo #975): việc ảnh của máy thợ (viec.LOAI_ANH) nêu tệp kho trong tham_so.tep — tạo tay thì khóa thợ tải được tệp
# bất kỳ (ảnh CCCD địa bàn khác) và kết quả đọc hiện ở GET /viec/{id}; chỉ máy chủ tự xếp. Cửa Rust (tuyen_ghi/viec.rs) cùng câu.
CAU_LOAI_ANH = 'Việc ảnh / đọc phiếu của máy thợ chỉ máy chủ tự xếp — không tạo bằng tay được.'
# 14/12/2026 (#1027): đổi tên nhắm thư mục máy thợ phải qua tuyến riêng doi-ten (kiểm nhắm máy/chủ máy) — tạo tay qua
# tuyến generic bỏ qua các kiểm đó. Cửa Rust (tuyen_ghi/viec.rs) cùng câu.
LOAI_DOI_TEN = ('doi_ten_doc', 'doi_ten_doi')
CAU_DOI_TEN = 'Việc đổi tên chỉ xếp qua trang Đổi tên — không tạo bằng tay được.'
CAU_DAY_LEN = 'Đẩy dữ liệu từ máy quản trị chỉ quản trị viên xếp được — nhờ quản trị viên chạy.'
COT_NHAT_KY = ('loai', 'phien_ocr_id', 'khoa_trung', 'tham_so', 'trang_thai', 'thiet_bi_nhan_id', 'so_lan_nhan', 'loi')
# Khóa nặng của `ket_qua` danh sách gọn bỏ đi (17/11/2026): việc Đổi tên theo mã GCN trả kế hoạch (mỗi file một dòng), tên trong _trung,
# nhật ký đọc mã, nhật ký đổi tên (tới 500 dòng) và kết quả từng file của lần đổi — thư mục vài trăm file là vài trăm KB mỗi việc, trang
# đọc danh sách 100 việc. Bảng Việc và câu trạng thái chỉ dùng các khóa nhỏ còn lại (giay, may, canh_bao, nhat_ky…).
KHOA_NANG = ('ke_hoach', 'thu_tu', 'trung_da_co', 'nhat_ky_doc', 'nhat_ky_doi_ten', 'ket_qua')


class ViecVao(BaseModel):
    loai: str = Field(pattern=MAU_LOAI)
    tham_so: dict = {}
    phien_ocr_id: int | None = None
    khoa_trung: str | None = Field(default=None, min_length=1, max_length=200)


class Llm9Router(BaseModel):
    ok: bool = False
    ly_do: str = Field(default='', max_length=300)


class MayBao(BaseModel):
    """Máy thợ tự báo khi hỏi việc (18/11/2026): tên máy (hostname, COMPUTERNAME) + 9router của nó trả lời không (llm_ocr.check_connection)."""
    ten_may: str = Field(default='', max_length=100)
    ten_may_nb: str = Field(default='', max_length=100)
    llm: Llm9Router | None = None


class NhanVao(BaseModel):
    loai: list[str] = Field(min_length=1, max_length=20)
    dia_ban_id: int | None = None
    giay_thue: int = GIAY_THUE
    may: MayBao | None = None


class GiaHanVao(BaseModel):
    lan_nhan: int
    giay_thue: int = GIAY_THUE
    tien_do: int | None = Field(default=None, ge=0, le=100)
    thong_bao: str | None = Field(default=None, max_length=500)


class XongVao(BaseModel):
    lan_nhan: int
    ket_qua: dict | None = None


class LoiVao(BaseModel):
    lan_nhan: int
    loi: str = Field(min_length=1, max_length=1000)
    thu_lai: bool = False
    ket_qua: dict | None = None


def _viec(phien, id_):
    v = phien.get(M.Viec, id_)
    if v is None:
        raise LoiApi(404, KHONG_CO, 'Không có việc này.')
    return v


def ra_viec_gon(v):
    """V.ra_viec bỏ các khóa KHOA_NANG khỏi `ket_qua`; tên khóa đã bỏ ghi ở `ket_qua.rut_gon` (trang biết việc có kế hoạch mà không
    phải kéo nó về)."""
    d = V.ra_viec(v)
    kq = d['ket_qua']
    if isinstance(kq, dict) and (bo := [k for k in KHOA_NANG if k in kq]):
        d['ket_qua'] = {**{k: x for k, x in kq.items() if k not in KHOA_NANG}, 'rut_gon': bo}
    return d


def _ghi(phien, ai, hanh_dong, v):
    nhat_ky.ghi(phien, ai, hanh_dong, 'viec', v.id, sau=nhat_ky.anh(v, COT_NHAT_KY), dia_ban_id=v.dia_ban_id)


# ------------------------------------------------------------------------------------------------------------ người dùng
@router.post('/dia-ban/{id_}/viec')
def tao_viec(id_: int, vao: ViecVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    if vao.phien_ocr_id is not None:
        po = phien.get(M.PhienOcr, vao.phien_ocr_id)
        if po is None or po.dia_ban_id != id_:
            raise LoiApi(422, DU_LIEU_SAI, 'Phiên OCR này không thuộc địa bàn.', truong='phien_ocr_id')
    if vao.loai in V.LOAI_ANH:                  # việc ảnh / đọc phiếu: chỉ máy chủ tự xếp (tham_so.tep cho khóa thợ tải tệp — 02/12/2026)
        raise LoiApi(422, DU_LIEU_SAI, CAU_LOAI_ANH, truong='loai')
    if vao.loai in LOAI_DOI_TEN:                # đổi tên: chỉ tuyến riêng doi-ten (kiểm nhắm máy/chủ máy — #1027)
        raise LoiApi(422, DU_LIEU_SAI, CAU_DOI_TEN, truong='loai')
    tham_so = vao.tham_so
    if vao.loai == 'day_len':                   # đẩy dữ liệu: như tuyến riêng day-len, chỉ quản trị viên; mã địa bàn máy chủ tự suy (#1027)
        MT.kiem_quyen_llm(ai, CAU_DAY_LEN)
        tham_so = {**tham_so, 'ma': db.ma}
    if MT.dung_llm(vao.loai, tham_so) or {'may_tho_cua', 'duong_dan'} & set(tham_so):
        MT.kiem_quyen_llm(ai)                   # việc gọi 9router / nhắm máy thợ của quản trị viên: chỉ quản trị viên (như tuyến riêng)
    v = V.tao(phien, ai.nguoi.id, id_, vao.loai, tham_so, vao.phien_ocr_id, vao.khoa_trung)
    _ghi(phien, ai, 'them', v)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))


@router.get('/dia-ban/{id_}/viec')
def danh_sach_viec(id_: int, trang_thai: str = '', gioi_han: int = 50, gon: bool = False, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    cau = select(M.Viec).where(M.Viec.dia_ban_id == id_).order_by(M.Viec.id.desc()).limit(max(1, min(gioi_han, 200)))
    if trang_thai:
        if trang_thai not in M.TRANG_THAI_VIEC:
            raise LoiApi(422, DU_LIEU_SAI, f'Trạng thái phải là một trong {", ".join(M.TRANG_THAI_VIEC)}.', truong='trang_thai')
        cau = cau.where(M.Viec.trang_thai == trang_thai)
    ra = ra_viec_gon if gon else V.ra_viec
    return [ra(v) for v in phien.execute(cau).scalars()]


@router.get('/dia-ban/{id_}/viec-ton')
def viec_ton_dia_ban(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    return viec_ton.tinh(phien, id_, ai.nguoi.id)


@router.post('/viec/nhan')
def nhan_viec(vao: NhanVao, ai: NguoiHienTai = ADMIN, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    if vao.may is not None and ai.thiet_bi.loai == 'tho':
        MT.luu_trang_thai(phien, ai, vao.may.model_dump())
    v = V.nhan(phien, ai.thiet_bi.id, vao.loai, vao.dia_ban_id, vao.giay_thue, nguoi_dung_id=ai.nguoi.id)
    if v is not None:
        _ghi(phien, ai, 'nhan', v)
    return dong_bo.tra_loi(phien, lap, 200, {'viec': None if v is None else V.ra_viec(v)})


@router.get('/viec/{id_}')
def xem_viec(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    v = _viec(phien, id_)
    kiem_quyen(phien, ai, v.dia_ban_id, 'xem')
    return V.ra_viec(v)


@router.post('/viec/{id_}/huy')
def huy_viec(id_: int, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    kiem_quyen(phien, ai, _viec(phien, id_).dia_ban_id, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = V.huy(phien, id_)
    _ghi(phien, ai, 'huy', v)
    return dong_bo.tra_loi(phien, lap, 200, V.ra_viec(v))


# ------------------------------------------------------------------------------------------------------------ máy làm việc
@router.post('/viec/{id_}/gia-han')
def gia_han_viec(id_: int, vao: GiaHanVao, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return V.ra_viec(V.gia_han(phien, ai.thiet_bi.id, id_, vao.lan_nhan, vao.giay_thue, vao.tien_do, vao.thong_bao))


@router.post('/viec/{id_}/xong')
def xong_viec(id_: int, vao: XongVao, ai: NguoiHienTai = ADMIN, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = V.xong(phien, ai.thiet_bi.id, id_, vao.lan_nhan, vao.ket_qua)
    _ghi(phien, ai, 'xong', v)
    return dong_bo.tra_loi(phien, lap, 200, V.ra_viec(v))


@router.post('/viec/{id_}/loi')
def loi_viec(id_: int, vao: LoiVao, ai: NguoiHienTai = ADMIN, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = V.bao_loi(phien, ai.thiet_bi.id, id_, vao.lan_nhan, vao.loi, vao.thu_lai, vao.ket_qua)
    _ghi(phien, ai, 'loi', v)
    return dong_bo.tra_loi(phien, lap, 200, V.ra_viec(v))
