"""Sổ theo dõi trên máy chủ trung tâm (trung_tam/theo_doi.py) — nhiều người cùng xem và sửa cột vàng, khóa theo từng dòng.

GET   /api/v1/dia-ban/{id}/so-theo-doi   quyền xem — ?tab=&tim=&gcn=&don=&canh_bao=&sap=&giam=&bo_qua=&gioi_han= (tối đa 500 dòng mỗi
                                         lần): dòng của một sheet thửa theo thứ tự sổ — hoặc sắp theo cột `sap` (tăng / `giam`) trên cả
                                         các dòng đã lọc; `canh_bao`: chỉ dòng có cảnh báo ở cột Kiểm tra — (đủ cột như trang Sổ theo
                                         dõi trên máy + id, phien_ban), tổng số dòng
                                         khớp, các tab kèm nhãn + số dòng, tên cột, cột vàng, cột ẩn sẵn, danh sách chọn, `su_kien_id` (con trỏ để nối
                                         SSE /api/v1/su-kien?tu=…). gcn / don: "Đã nộp" | "Chưa nộp"
PATCH /api/v1/so-theo-doi/{id}           quyền sửa — {phien_ban, thay_doi: {cột vàng: giá trị}}; cột không phải cột vàng / giá trị
                                         ngoài danh sách chọn → 422; người khác vừa sửa dòng đó → 409 kèm bản mới

Tìm khớp cả gõ có dấu lẫn không dấu trên Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ (như ô Tìm trên
máy). Bước 5 trên máy chủ tự đánh dấu "Đã thu" vào sổ này (trung_tam/bo_chay.py).

GET   /api/v1/dia-ban/{id}/buoc-2        quyền xem — {phien: [{ma, sua_luc}] phiên Bước 1 có danh sách phân loại trên máy chủ (mới sửa
                                         trước), viec: việc Bước 2 tạo sau cùng của địa bàn | null}
POST  /api/v1/dia-ban/{id}/buoc-2        quyền sửa — {dot} → 201 việc `buoc_2` (trung_tam/buoc_2.py: thêm thửa của phiên đó vào sổ, điền
                                         ô xã / tờ-thửa 3 cấp còn trống; không đụng cột vàng); phiên chưa có danh sách phân loại → 422
                                         chua_co_tep; địa bàn đang có việc Bước 2 → 409 da_co
POST  /api/v1/dia-ban/{id}/buoc-3        quyền sửa — {dot} → 201 việc `buoc_3` (trung_tam/buoc_3.py: tạo đơn Word từ sổ này vào
                                         dot/<phiên>/bieu_mau/ của cây tệp); địa bàn chưa có sổ → 422 chua_co_so; phiên đang có việc
                                         Bước 3 → 409 da_co"""

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import buoc_2 as B2
from trung_tam import buoc_3 as B3
from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
DOI_TUONG = 'theo_doi_thua'


class Sua(BaseModel):
    phien_ban: int
    thay_doi: dict[str, str] = Field(min_length=1)


class Buoc2Vao(BaseModel):
    dot: str = Field(min_length=1, max_length=200)


def _loc(gia_tri, truong):
    tio, _ = TD.loi()
    if gia_tri in ('', tio.LOC_NOP[0]):
        return None
    if gia_tri not in tio.LOC_NOP:
        raise LoiApi(422, DU_LIEU_SAI, f'Lọc phải là một trong {", ".join(tio.LOC_NOP)}.', truong=truong)
    return gia_tri == tio.LOC_NOP[1]


@router.get('/dia-ban/{id_}/so-theo-doi')
def so_theo_doi(id_: int, tab: str = '', tim: str = Query('', max_length=200), gcn: str = '', don: str = '', canh_bao: bool = False,
                sap: str = Query('', max_length=200), giam: bool = False, bo_qua: int = Query(0, ge=0),
                gioi_han: int = Query(100, ge=1, le=500), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    tio, T = TD.loi()
    sap = tio._s(sap)
    if sap and sap not in T.ALL_COLUMNS:
        raise LoiApi(422, DU_LIEU_SAI, f'Không có cột "{sap}" để sắp xếp.', truong='sap')
    su_kien_id = dong_bo.id_su_kien_moi_nhat(phien)                 # đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    cac_tab = TD.cac_tab(phien, id_)
    chung = {'cot': T.ALL_COLUMNS, 'cot_vang': T.MANUAL_COLUMNS, 'lua_chon': T.DROPDOWNS, 'an_san': list(tio.AN_MAC_DINH), 'loc': tio.LOC_NOP,
             'cac_tab': cac_tab, 'su_kien_id': su_kien_id, 'sap': sap, 'giam': bool(sap and giam)}
    if not cac_tab:
        return {**chung, 'tab': '', 'tong': 0, 'dong': []}
    tab = tab or cac_tab[0]['ten']
    if tab not in [t['ten'] for t in cac_tab]:
        raise LoiApi(422, DU_LIEU_SAI, 'Sổ không có sheet đó.', truong='tab')
    tong, ds = TD.doc(phien, id_, tab, tim, _loc(gcn, 'gcn'), _loc(don, 'don'), bo_qua, gioi_han, sap, giam, canh_bao)
    return {**chung, 'tab': tab, 'tong': tong, 'dong': [TD.ra_dong(b) for b in ds]}


@router.patch('/so-theo-doi/{id_}')
def sua_dong(id_: int, vao: Sua, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bg = phien.get(M.TheoDoiThua, id_)
    if bg is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng này trong sổ theo dõi.')
    kiem_quyen(phien, ai, bg.dia_ban_id, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    if vao.phien_ban != bg.phien_ban:                    # giá trị mới dựng từ bản đang có: bản app đọc phải đúng là bản đó
        raise LoiApi(409, 'du_lieu_doi', 'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', hien_tai=TD.ra_dong(bg))
    try:
        thay_doi = TD.kiem_thay_doi(bg, vao.thay_doi)
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, str(e), truong='thay_doi') from None
    if not thay_doi:
        return dong_bo.tra_loi(phien, lap, 200, {'khong_doi': True, 'dong': TD.ra_dong(bg)})
    truoc = {c: bg.gia_tri.get(c, '') for c in thay_doi}
    bg = dong_bo.cap_nhat(phien, M.TheoDoiThua, id_, vao.phien_ban, TD.gia_tri_sau(bg, thay_doi), TD.ra_dong)
    nhat_ky.ghi(phien, ai, 'sua', DOI_TUONG, bg.id, truoc={'ma_to_thua': bg.ma_to_thua, **truoc}, sau=thay_doi, dia_ban_id=bg.dia_ban_id)
    dong = TD.ra_dong(bg)
    dong_bo.phat(phien, 'sua', DOI_TUONG, bg.id, bg.dia_ban_id, {'tab': bg.tab, 'dong': dong})
    return dong_bo.tra_loi(phien, lap, 200, {'khong_doi': False, 'dong': dong})


def _dia_ban(phien, id_):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    return db


@router.get('/dia-ban/{id_}/buoc-2')
def xem_buoc_2(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, id_)
    kiem_quyen(phien, ai, id_, 'xem')
    v = B2.viec_gan_nhat(phien, id_)
    return {'phien': B2.cac_phien(phien, id_), 'viec': V.ra_viec(v) if v is not None else None}


@router.post('/dia-ban/{id_}/buoc-2')
def xep_buoc_2(id_: int, vao: Buoc2Vao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = _dia_ban(phien, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = B2.xep(phien, ai, db, vao.dot)
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'tham_so': v.tham_so}, dia_ban_id=id_)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))


@router.post('/dia-ban/{id_}/buoc-3')
def xep_buoc_3(id_: int, vao: Buoc2Vao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = _dia_ban(phien, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = B3.xep(phien, ai, db, vao.dot)
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'tham_so': v.tham_so}, dia_ban_id=id_)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))
