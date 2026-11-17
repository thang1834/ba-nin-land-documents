"""Sổ theo dõi trên máy chủ trung tâm (trung_tam/theo_doi.py) — nhiều người cùng xem và sửa cột vàng, khóa theo từng dòng.

GET   /api/v1/dia-ban/{id}/so-theo-doi   quyền xem — ?tab=&tim=&gcn=&don=&canh_bao=&sap=&giam=&bo_qua=&gioi_han= (tối đa 500 dòng mỗi
                                         lần): dòng của một sheet thửa theo thứ tự sổ — hoặc sắp theo cột `sap` (tăng / `giam`) trên cả
                                         các dòng đã lọc; `canh_bao`: chỉ dòng có cảnh báo ở cột Kiểm tra — (đủ cột như trang Sổ theo
                                         dõi trên máy + id, phien_ban), tổng số dòng
                                         khớp, các tab kèm nhãn + số dòng, tên cột, cột vàng, cột ẩn sẵn, danh sách chọn, `su_kien_id` (con trỏ để nối
                                         SSE /api/v1/su-kien?tu=…). gcn / don: "Đã nộp" | "Chưa nộp". Mỗi dòng kèm `_mo` (cột Xem hồ sơ):
                                         null khi dòng không ghi mã hồ sơ, không thì {ma, phien, co: máy chủ có hồ sơ đó không};
                                         `cot_mo`: các cột `_mo` đọc
PATCH /api/v1/so-theo-doi/{id}           quyền sửa — {phien_ban, thay_doi: {cột vàng: giá trị}}; cột không phải cột vàng / giá trị
                                         ngoài danh sách chọn → 422; người khác vừa sửa dòng đó → 409 kèm bản mới
GET   /api/v1/so-theo-doi/{id}/ho-so     quyền xem — hồ sơ của dòng: {ma, phien, tep: [{id, ten, so_trang, co}]} (file PDF của hồ sơ,
                                         GCN trước GT); dòng không ghi mã / máy chủ chưa có hồ sơ đó → 404
GET   /api/v1/so-theo-doi/{id}/ho-so/tep/{tep_id}
                                         quyền xem — một file PDF của hồ sơ đó (application/pdf, xem ngay trong trình duyệt). Chỉ nhận
                                         (id dòng, id file trong danh sách trên): file không thuộc hồ sơ của chính dòng đó → 404 — không
                                         đọc được tệp bất kỳ của kho, cũng không đọc được hồ sơ của địa bàn khác

Tìm khớp cả gõ có dấu lẫn không dấu trên Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ (như ô Tìm trên
máy). Bước 5 trên máy chủ tự đánh dấu "Đã thu" vào sổ này (trung_tam/bo_chay.py).

Hồ sơ của dòng tìm theo đúng quy tắc cột Mở hồ sơ của trang trên máy (trung_tam/theo_doi.tim_ho_so): mã ở cột Hồ sơ GCN/GT, không có
thì Đơn ĐKĐĐ; phiên ghi cùng mã, phiên trống / sai thì phiên đầu tiên theo tên có hồ sơ mang mã đó. Hai tuyến hồ sơ cần header
Authorization như mọi tuyến: trang tải PDF bằng fetch rồi mở bằng URL blob, không gắn thẳng URL vào thẻ liên kết / khung.

Thêm thửa vào sổ (Bước 2) không có tuyến riêng: máy chủ tự xếp việc `buoc_2` khi Bước 1 phân loại của máy thợ xong
(trung_tam/may_tho.xep_buoc_2_sau_buoc_1); xong thì trang nhận sự kiện `theo_doi` và đọc lại sổ."""

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
DOI_TUONG = 'theo_doi_thua'


class Sua(BaseModel):
    phien_ban: int
    thay_doi: dict[str, str] = Field(min_length=1)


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
             'cot_mo': list(tio.COT_MO_HO_SO), 'cac_tab': cac_tab, 'su_kien_id': su_kien_id, 'sap': sap, 'giam': bool(sap and giam)}
    if not cac_tab:
        return {**chung, 'tab': '', 'tong': 0, 'dong': []}
    tab = tab or cac_tab[0]['ten']
    if tab not in [t['ten'] for t in cac_tab]:
        raise LoiApi(422, DU_LIEU_SAI, 'Sổ không có sheet đó.', truong='tab')
    tong, ds = TD.doc(phien, id_, tab, tim, _loc(gcn, 'gcn'), _loc(don, 'don'), bo_qua, gioi_han, sap, giam, canh_bao)
    return {**chung, 'tab': tab, 'tong': tong, 'dong': TD.gan_mo(phien, id_, [TD.ra_dong(b) for b in ds])}


# ------------------------------------------------------------------------------------------------------------ hồ sơ của dòng
def _ho_so_cua_dong(phien, ai, id_):
    """Dòng sổ `id_` (quyền xem địa bàn của dòng) → (mã hồ sơ, mã phiên, id hồ sơ) theo quy tắc TD.tim_ho_so; không có thì 404."""
    bg = phien.get(M.TheoDoiThua, id_)
    if bg is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng này trong sổ theo dõi.')
    kiem_quyen(phien, ai, bg.dia_ban_id, 'xem')
    m = TD.tim_ho_so(TD.ho_so_dia_ban(phien, bg.dia_ban_id), bg.gia_tri)
    if m is None:
        raise LoiApi(404, KHONG_CO, 'Dòng này chưa ghi mã hồ sơ ở cột Hồ sơ GCN/GT hay Đơn ĐKĐĐ.')
    if m['ho_so_id'] is None:
        raise LoiApi(404, 'chua_co_ho_so', f'Chưa có hồ sơ {m["ma"]} trên máy chủ trung tâm: hồ sơ chưa OCR, hoặc mã gõ tay trong sổ sai — '
                     'kiểm lại mã ở cột Hồ sơ GCN/GT / Đơn ĐKĐĐ.')
    return m['ma'], m['phien'], m['ho_so_id']


@router.get('/so-theo-doi/{id_}/ho-so')
def ho_so_cua_dong(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    ma, ma_phien, hs_id = _ho_so_cua_dong(phien, ai, id_)
    return {'ma': ma, 'phien': ma_phien,
            'tep': [{'id': tid, 'ten': ten, 'so_trang': so_trang, 'co': co} for tid, ten, so_trang, co, _ in TD.tep_ho_so(phien, hs_id)]}


@router.get('/so-theo-doi/{id_}/ho-so/tep/{tep_id}')
def tep_ho_so(id_: int, tep_id: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _, _, hs_id = _ho_so_cua_dong(phien, ai, id_)
    tep = next((t for t in TD.tep_ho_so(phien, hs_id) if t[0] == tep_id), None)       # chỉ file của hồ sơ của chính dòng này
    if tep is None:
        raise LoiApi(404, KHONG_CO, 'Hồ sơ của dòng này không có file đó — mở lại hộp Xem hồ sơ.')
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được hồ sơ — báo quản trị viên.')
    try:
        duong = kho.mo(tep[4])
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'File này của hồ sơ chưa có trên máy chủ.') from None
    return FileResponse(duong, media_type='application/pdf', filename=tep[1], content_disposition_type='inline',
                        headers={'Cache-Control': 'private, max-age=600'})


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
