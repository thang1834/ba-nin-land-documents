"""Báo cáo Bước 5 trên máy chủ trung tâm (trung_tam/bo_chay.py): ai có quyền sửa địa bàn cũng xuất được báo cáo của một phiên — hoặc một
báo cáo gom nhiều phiên của địa bàn ("(cả xã)", 17/11/2026) — mọi người tải về và đánh dấu đã bàn giao.

POST   /api/v1/phien-ocr/{id}/bao-cao    quyền sửa — xếp việc xuất báo cáo: {bang?, tach_chua_dat?, pham_vi?, thong_bao?, tb_so_dau?,
                                         tb_ngay?} → 201 việc (theo dõi ở
                                         GET /api/v1/viec/{id}; xong thì `ket_qua.bao_cao_id`). Phiên đang có việc xuất → 409 da_co
GET    /api/v1/phien-ocr/{id}/bao-cao    quyền xem — báo cáo đã xuất của phiên (mới nhất trước) + trạng thái bàn giao từng báo cáo
GET    /api/v1/phien-ocr/{id}/ban-giao   quyền xem — ?bang=: hồ sơ của bảng rà soát đối chiếu với sổ bàn giao của địa bàn — số hồ sơ
                                         đã bàn giao / chờ bàn giao / sửa sau bàn giao / chưa kiểm hết, và từng hồ sơ (số dòng theo
                                         trạng thái, tình trạng bàn giao, báo cáo + ngày + ghi chú của lần bàn giao)
GET    /api/v1/bao-cao/{id}/tai          quyền xem — tải file xlsx
GET    /api/v1/bao-cao/{id}/thong-bao    quyền xem — tải file Word Thông báo kết quả đăng ký đất đai xuất kèm (thong_bao: true, 16/11/2026)
POST   /api/v1/bao-cao/{id}/ban-giao     quyền sửa — đánh dấu báo cáo đã bàn giao: {ngay?, ghi_chu?} (danh sách hồ sơ lấy từ báo cáo)
DELETE /api/v1/bao-cao/{id}/ban-giao     quyền sửa — bỏ đánh dấu
GET    /api/v1/dia-ban/{id}/bao-cao-gom  quyền xem — "(cả xã)" như Bước 5 trên máy (17/11/2026): từng thôn của địa bàn với phiên OCR
                                         ocr_<thôn> và phiên đơn ĐKĐĐ ddk_<thôn> đã xong (mỗi phiên số dòng Đã kiểm / Chưa kiểm / Loại bỏ
                                         của bảng ra_soat.xlsx, số hồ sơ đã / chờ bàn giao, câu khi phiên thiếu bảng hay đang Ép chạy
                                         lại) + báo cáo gom đã xuất của địa bàn
POST   /api/v1/dia-ban/{id}/bao-cao-gom  quyền sửa — xếp việc xuất MỘT báo cáo gom nhiều phiên: {thon?, kem_ddk?, tach_chua_dat?, pham_vi?,
                                         thong_bao?, tb_so_dau?, tb_ngay?} → 201 việc. `thon` trống = mọi thôn đã OCR xong; `kem_ddk` gom
                                         thêm phiên đơn ĐKĐĐ của các thôn chọn. Chỉ ra một phiên (một thôn, không kèm đơn) → việc của
                                         riêng phiên đó, như POST /phien-ocr/{id}/bao-cao. Đang có việc gom → 409 da_co

`pham_vi` như ô Phạm vi của Bước 5 trên máy: chua-ban-giao (mặc định — bỏ hồ sơ đã bàn giao), tat-ca, sua-sau-ban-giao (bản bổ sung).
`thong_bao` (16/11/2026) như ô Kèm Thông báo kết quả đăng ký đất đai: thông báo cho hồ sơ đơn ĐKĐĐ, số bắt đầu `tb_so_dau` (trống: tiếp
sau số đã cấp của địa bàn), ngày `tb_ngay` (trống: hôm nay).
Việc do tiến trình `python -m trung_tam.lam_viec` làm; chưa chạy tiến trình đó thì việc nằm ở trạng thái chờ."""

from datetime import date
from pathlib import PurePosixPath
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import bo_chay, dong_bo, may_tho, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


class _CheDoXuat(BaseModel):
    tach_chua_dat: bool = False
    pham_vi: Literal['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'] = 'chua-ban-giao'
    thong_bao: bool = False
    tb_so_dau: int | None = Field(default=None, ge=1, le=999_999)
    tb_ngay: date | None = None

    def tham_so(self):
        ts = {'tach_chua_dat': self.tach_chua_dat, 'pham_vi': self.pham_vi}
        if self.thong_bao:
            ts.update({'thong_bao': True, 'tb_so_dau': self.tb_so_dau, 'tb_ngay': self.tb_ngay.isoformat() if self.tb_ngay else None})
        return ts


class XuatVao(_CheDoXuat):
    bang: str = Field(default='', max_length=200)


class XuatGomVao(_CheDoXuat):
    thon: list[str] | None = Field(default=None, max_length=500)
    kem_ddk: bool = False


class BanGiaoVao(BaseModel):
    ngay: date | None = None
    ghi_chu: str = Field(default='', max_length=1000)


def _phien_ocr(phien, ai, id_, can):
    po = phien.get(M.PhienOcr, id_)
    if po is None:
        raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này.')
    kiem_quyen(phien, ai, po.dia_ban_id, can)
    return po


def _bao_cao(phien, ai, id_, can):
    bc = phien.get(M.BaoCao, id_)
    if bc is None:
        raise LoiApi(404, KHONG_CO, 'Không có báo cáo này.')
    kiem_quyen(phien, ai, bc.dia_ban_id, can)
    return bc


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xuất / tải được báo cáo — báo quản trị viên.')
    return kho


@router.post('/phien-ocr/{id_}/bao-cao')
def xuat_bao_cao(id_: int, vao: XuatVao, request: Request, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP,
                 phien: Session = PHIEN):
    po = _phien_ocr(phien, ai, id_, 'sua')
    _kho(request)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    cac_bang = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]
    bang = vao.bang or bo_chay.BANG_MAC_DINH
    if bang not in cac_bang:
        raise LoiApi(422, DU_LIEU_SAI, 'Phiên này không có bảng rà soát đó trên máy chủ.', truong='bang')
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(_xep_mot_phien(phien, ai, po, bang, vao)))


def _xep_mot_phien(phien, ai, po, bang, vao):
    v = V.tao(phien, ai.nguoi.id, po.dia_ban_id, bo_chay.LOAI_VIEC, {'bang': bang, **vao.tham_so()}, po.id, f'{bo_chay.LOAI_VIEC}:{po.id}')
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'phien': po.ma, 'tham_so': v.tham_so}, dia_ban_id=po.dia_ban_id)
    return v


@router.get('/phien-ocr/{id_}/bao-cao')
def danh_sach_bao_cao(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _phien_ocr(phien, ai, id_, 'xem')
    _, bg, _ = SS.loi()
    da_giao = bg.cac_bao_cao([SS.dong_so(b) for b in SS.doc_so(phien, po.dia_ban_id)])
    ds = phien.execute(select(M.BaoCao).where(M.BaoCao.phien_ocr_id == po.id).order_by(M.BaoCao.id.desc())).scalars()
    return [bo_chay.ra_bao_cao(bc, da_giao.get(bc.duong_dan)) for bc in ds]


SO_MA_SUA = 50                      # số mã hồ sơ "sửa sau bàn giao" trả kèm tổng (như thẻ Tiến độ rà soát của Bước 5 trên máy)


@router.get('/phien-ocr/{id_}/ban-giao')
def ban_giao_cua_phien(id_: int, bang: str = '', ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Như thẻ Tiến độ rà soát của Bước 5 trên máy (ui/api/routers/luong_ocr.py tien_do_ra_soat) — cùng quy tắc của scripts/ban_giao.py:
    đã bàn giao = mã có trong sổ; sửa sau bàn giao = dấu nội dung của hồ sơ trong bảng khác dấu ghi trong sổ; chờ bàn giao = có dòng Đã
    kiểm mà chưa có trong sổ — thêm danh sách từng hồ sơ của bảng."""
    po = _phien_ocr(phien, ai, id_, 'xem')
    _, bg, _ = SS.loi()
    cac_bang = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]
    ten = bang or (bo_chay.BANG_MAC_DINH if bo_chay.BANG_MAC_DINH in cac_bang else (cac_bang[0] if cac_bang else ''))
    if ten not in cac_bang:
        raise LoiApi(404, KHONG_CO, 'Phiên này không có bảng rà soát đó trên máy chủ.')
    so = bg.theo_ma([SS.dong_so(b) for b in SS.doc_so(phien, po.dia_ban_id)])
    ho_so = _ho_so_cua_bang(phien, po, ten, so)
    return {'bang': ten, 'ho_so': ho_so, 'tong': _tong_ban_giao(ho_so)}


def _ho_so_cua_bang(phien, po, ten, so):
    """Từng hồ sơ của bảng `ten` đối chiếu với sổ bàn giao `so` (ban_giao.theo_ma): số dòng theo trạng thái + tình trạng bàn giao."""
    _, bg, _ = SS.loi()
    _, review = RS.loi()
    dong = bo_chay.dong_nhu_buoc_5(phien, po, ten)
    dau = bg.dau_ho_so(dong)
    theo = {}
    for d in dong:
        x = theo.setdefault(d['_ma_ho_so'], {'so_dong': 0, 'da_kiem': 0, 'loai_bo': 0})
        x['so_dong'] += 1
        x['da_kiem'] += d['_trang_thai'] == review.STATUS_DA
        x['loai_bo'] += d['_trang_thai'] == review.STATUS_LOAI
    ho_so = []
    for ma, x in theo.items():
        chua = x['so_dong'] - x['da_kiem'] - x['loai_bo']
        s = so.get(bg.khoa(ma))
        if s is not None:
            tinh_trang = 'sua_sau_ban_giao' if s.get('dau') and s['dau'] != dau[ma] else 'da_ban_giao'
        else:
            tinh_trang = 'cho_ban_giao' if x['da_kiem'] else 'chua_kiem' if chua else 'loai_bo'
        ho_so.append({'ma': ma, **x, 'chua_kiem': chua, 'tinh_trang': tinh_trang,
                      'bao_cao': PurePosixPath(s['bao_cao']).name if s else '', 'ngay': s.get('ngay', '') if s else '',
                      'ghi_chu': s.get('ghi_chu', '') if s else ''})
    return ho_so


def _tong_ban_giao(ho_so):
    sua = sorted(h['ma'] for h in ho_so if h['tinh_trang'] == 'sua_sau_ban_giao')
    return {'ho_so': len(ho_so), 'ho_so_chua_kiem_het': sum(1 for h in ho_so if h['chua_kiem']),
            'da_ban_giao': sum(1 for h in ho_so if h['tinh_trang'] in ('da_ban_giao', 'sua_sau_ban_giao')),
            'cho_ban_giao': sum(1 for h in ho_so if h['tinh_trang'] == 'cho_ban_giao'),
            'sua_sau_ban_giao': len(sua), 'ma_sua': sua[:SO_MA_SUA]}


# ------------------------------------------------------------------------------------------------------------ báo cáo gom "(cả xã)"
KHOA_GOM = f'{bo_chay.LOAI_VIEC}:gom'           # một địa bàn một việc gom đang mở


def _dia_ban(phien, ai, id_, can):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, can)


def _co_bang_mac_dinh(phien, cac_po):
    """id các phiên có bảng ra_soat.xlsx — bảng Bước 5 dùng cho từng phiên của báo cáo gom."""
    co = RS.cac_bang(phien, [p.id for p in cac_po])
    return {p.id for p in cac_po if bo_chay.BANG_MAC_DINH in [b['ten'] for b in co.get(p.id, [])]}


@router.get('/dia-ban/{id_}/bao-cao-gom')
def bao_cao_gom(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Như thẻ Bước 5 của trang Chạy bước OCR khi ô Địa bàn ở "(cả xã)" (ui/api/routers/luong_ocr.py: thon5 + tien_do_ra_soat + bao_cao):
    thôn nào đã OCR xong, thôn nào có phiên đơn ĐKĐĐ, số dòng theo trạng thái của bảng ra_soat.xlsx từng phiên, báo cáo gom đã xuất."""
    _dia_ban(phien, ai, id_, 'xem')
    _, bg, _ = SS.loi()
    dong_so = [SS.dong_so(b) for b in SS.doc_so(phien, id_)]
    so, da_giao = bg.theo_ma(dong_so), bg.cac_bao_cao(dong_so)
    cac = bo_chay.phien_cua_thon(phien, id_)
    co_bang = _co_bang_mac_dinh(phien, [p for _, a, b in cac for p in (a, b) if p is not None])

    def ra(po):
        if po is None:
            return None
        x = {'id': po.id, 'ma': po.ma, 'loi': '', 'canh_bao': ''}
        if po.id not in co_bang:
            return {**x, 'loi': f'chưa có bảng {bo_chay.BANG_MAC_DINH} trên máy chủ'}
        if (v := may_tho.ep_chay_lai_dang_mo(phien, po)) is not None:      # không chặn (Bước 5 đọc một bản chụp) — chỉ báo
            x['canh_bao'] = may_tho.cau_ep_chay_lai(v)
        ho_so = _ho_so_cua_bang(phien, po, bo_chay.BANG_MAC_DINH, so)
        dem = {k: sum(h[k] for h in ho_so) for k in ('so_dong', 'da_kiem', 'chua_kiem', 'loai_bo')}
        return {**x, 'tong': dem.pop('so_dong'), **dem, **_tong_ban_giao(ho_so)}

    ds = phien.execute(select(M.BaoCao).where(M.BaoCao.dia_ban_id == id_, M.BaoCao.phien_ocr_id.is_(None)).order_by(M.BaoCao.id.desc())).scalars()
    return {'thon': [{'ten': t, 'ocr': ra(a), 'ddk': ra(b)} for t, a, b in cac],
            'bao_cao': [bo_chay.ra_bao_cao(bc, da_giao.get(bc.duong_dan)) for bc in ds]}


@router.post('/dia-ban/{id_}/bao-cao-gom')
def xuat_bao_cao_gom(id_: int, vao: XuatGomVao, request: Request, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP,
                     phien: Session = PHIEN):
    """Các phiên đưa cho Bước 5 dựng như giao diện trên máy (ui/api/chay_buoc.py): ocr_<thôn> của từng thôn chọn, rồi — có kem_ddk —
    ddk_<thôn> đã xong của các thôn đó."""
    _dia_ban(phien, ai, id_, 'sua')
    _kho(request)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    xong = {t: (a, b) for t, a, b in bo_chay.phien_cua_thon(phien, id_) if a is not None}
    if not xong:
        raise LoiApi(422, DU_LIEU_SAI, 'Chưa thôn nào OCR xong trên máy chủ — chạy Bước 4 cho ít nhất một thôn trước.')
    chon = list(xong) if vao.thon is None else list(dict.fromkeys(vao.thon))
    if not chon:
        raise LoiApi(422, DU_LIEU_SAI, 'Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một thôn', truong='thon')
    if la := [t for t in chon if t not in xong]:
        raise LoiApi(422, DU_LIEU_SAI, f'{", ".join(la)} chưa OCR xong (hoặc không có trong danh sách thôn) — bỏ khỏi báo cáo gom.', truong='thon')
    cac_po = [xong[t][0] for t in chon] + ([xong[t][1] for t in chon if xong[t][1] is not None] if vao.kem_ddk else [])
    co_bang = _co_bang_mac_dinh(phien, cac_po)
    if thieu := [p.ma for p in cac_po if p.id not in co_bang]:
        raise LoiApi(422, DU_LIEU_SAI, f'Phiên {", ".join(thieu)} chưa có bảng {bo_chay.BANG_MAC_DINH} trên máy chủ — bỏ thôn đó khỏi báo cáo gom.',
                     truong='thon')
    if len(cac_po) == 1:                        # một thôn, không kèm đơn: báo cáo của riêng phiên đó (như giao diện trên máy)
        return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(_xep_mot_phien(phien, ai, cac_po[0], bo_chay.BANG_MAC_DINH, vao)))
    tham_so = {**vao.tham_so(), 'cac_phien': [p.ma for p in cac_po], 'kem_ddk': vao.kem_ddk}
    v = V.tao(phien, ai.nguoi.id, id_, bo_chay.LOAI_VIEC, tham_so, None, KHOA_GOM)
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'phien': ', '.join(tham_so['cac_phien']), 'tham_so': v.tham_so}, dia_ban_id=id_)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))


@router.get('/bao-cao/{id_}/tai')
def tai_bao_cao(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'xem')
    try:
        duong = _kho(request).mo(phien.get(M.Tep, bc.tep_id).sha256)
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'File báo cáo này không còn trong kho tệp của máy chủ — xuất lại báo cáo.') from None
    return FileResponse(duong, media_type=XLSX, filename=bc.ten)


@router.get('/bao-cao/{id_}/thong-bao')
def tai_thong_bao(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'xem')
    tb = (bc.kiem or {}).get('thong_bao') or {}
    if not tb.get('tep_id'):
        raise LoiApi(404, KHONG_CO, 'Báo cáo này không xuất kèm Thông báo kết quả đăng ký.')
    try:
        duong = _kho(request).mo(phien.get(M.Tep, tb['tep_id']).sha256)
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'File thông báo này không còn trong kho tệp của máy chủ — xuất lại báo cáo.') from None
    return FileResponse(duong, media_type=DOCX, filename=tb.get('ten') or 'ThongBao_KetQua.docx')


@router.post('/bao-cao/{id_}/ban-giao')
def danh_dau_ban_giao(id_: int, vao: BanGiaoVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    ho_so = (bc.kiem or {}).get('ho_so') or {}
    if not ho_so:
        raise LoiApi(422, DU_LIEU_SAI, 'Báo cáo này không có hồ sơ nào trong BIEU 01 nên không có gì để bàn giao.')
    ngay = vao.ngay or date.today()
    n = SS.danh_dau(phien, ai, bc.dia_ban_id, bc.duong_dan, ho_so, ngay, vao.ghi_chu)
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': bc.duong_dan, 'ngay': ngay.isoformat(), 'so_ho_so': n})


@router.delete('/bao-cao/{id_}/ban-giao')
def bo_danh_dau_ban_giao(id_: int, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': bc.duong_dan, 'so_ho_so': SS.bo_danh_dau(phien, ai, bc.dia_ban_id, bc.duong_dan)})
