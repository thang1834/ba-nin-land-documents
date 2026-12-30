"""Rà soát OCR trên máy chủ trung tâm (GĐ3) — bảng rà soát nằm trong CSDL, khóa lạc quan THEO DÒNG: nhiều người rà soát cùng một bảng
cùng lúc; chỉ khi hai người sửa cùng một dòng thì người sau nhận 409 kèm bản mới. Tuyến ghi theo mẫu routers/dia_ban.py.

GET    /api/v1/dia-ban/{id}/phien-ocr          quyền xem — phiên OCR của địa bàn (mới nhất trước) + bảng của mỗi phiên kèm số dòng
GET    /api/v1/phien-ocr/{id}/ra-soat?bang=    quyền xem — dòng của bảng (dạng ô form như giao diện trên máy + id, phien_ban), thống kê,
                                               gợi ý ô chọn (địa chỉ: đã có trong bảng rồi địa chỉ 2 cấp của từng thôn), bố cục form,
                                               `so_nen` (câu ghi sổ theo dõi nền), `su_kien_id` (con trỏ để nối SSE /api/v1/su-kien?tu=…)
GET    /api/v1/phien-ocr/{id}/so-nen?bang=     quyền xem — {cau}: câu ghi sổ theo dõi nền của bảng lúc này (trang hỏi lại khi việc
                                               `update_number` của phiên đổi trạng thái)
PATCH  /api/v1/ra-soat-dong/{id}               quyền sửa — {phien_ban, form, trang_thai, ghi_chu}: lưu ô đã sửa của một dòng
POST   /api/v1/ra-soat-dong/{id}/chep          quyền sửa — như PATCH, rồi thêm dòng mới chép mọi ô đang có trên form → 201
DELETE /api/v1/ra-soat-dong/{id}?phien_ban=…   quyền sửa — xóa dòng thừa (dòng máy đọc cuối cùng của hồ sơ, dòng chờ #0: 422)
PUT    /api/v1/dia-ban/{id}/dang-lam           quyền xem — {tab, phien_ocr_id, bang, ma_ho_so, ma_dong}: tab này đang mở hồ sơ nào
                                               (phien_ocr_id null = không mở hồ sơ nào) → {nguoi: [người KHÁC đang làm ở địa bàn —
                                               ten, phien_ocr_id, phien, bang, ma_ho_so, ma_dong]}; trang gửi lại mỗi 20 giây
DELETE /api/v1/dia-ban/{id}/dang-lam?tab=…      quyền xem — tab rời trang (204). Chỉ để biết, không khóa (trung_tam/dang_lam.py)

Giá trị form là chữ thô của ô; máy chủ đổi kiểu và tính thay đổi bằng đúng quy tắc của giao diện trên máy (ui/core/ra_soat.py).
Lưu / thêm dòng chép với trạng thái Đã kiểm / Loại bỏ thì hẹn ghi sổ theo dõi nền (trung_tam/so_nen.py — việc `update_number` hẹn giờ);
trả lời kèm `so_nen` (câu trạng thái) như giao diện trên máy.
Chia / gộp bảng: routers/ra_soat_chia_gop.py. Phiên đang có việc OCR *Ép chạy lại* (chờ / đang chạy) thì mọi lệnh ghi vào bảng trả
423 `dang_ep_chay_lai` và bảng trả kèm `canh_bao_phien` (may_tho.chan_khi_ep_chay_lai — trường hợp duy nhất cần chặn; OCR thường, Bước 5
và ghi sổ nền gộp theo ô nên không chặn)."""

import unicodedata

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import dang_lam as DL
from trung_tam import dong_bo, may_tho, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen as SN
from trung_tam import so_sach as SS
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
DOI_TUONG = 'ra_soat_dong'


class Luu(BaseModel):
    phien_ban: int
    form: dict[str, str] = {}
    trang_thai: str
    ghi_chu: str = ''


def _nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def _phien_ocr(phien, id_):
    po = phien.get(M.PhienOcr, id_)
    if po is None:
        raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này.')
    return po


def _dong(phien, id_):
    """→ (bản ghi, phiên OCR) hoặc 404."""
    bg = phien.get(M.RaSoatDong, id_)
    if bg is None:
        raise LoiApi(404, KHONG_CO, 'Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.')
    return bg, phien.get(M.PhienOcr, bg.phien_ocr_id)


def _du_lieu_su_kien(bg, dong=None):
    kq = {'phien_ocr_id': bg.phien_ocr_id, 'bang': bg.bang, 'id': bg.id, 'ma_dong': bg.ma_dong}
    return kq if dong is None else {**kq, 'dong': dong}


# ------------------------------------------------------------------------------------------------------------ đọc
@router.get('/dia-ban/{id_}/phien-ocr')
def danh_sach_phien(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    ds = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == id_).order_by(M.PhienOcr.id.desc())).scalars().all()
    bang = RS.cac_bang(phien, [p.id for p in ds])
    RS.loi()                                            # nạp scripts/ vào sys.path
    import config                                       # tên phiên có dấu theo thôn như 8501 (config.session_name)
    return [{'id': p.id, 'ma': p.ma, 'ten': config.session_name(p.ma, (p.manifest or {}).get('don_vi')), 'bang': bang.get(p.id, [])} for p in ds]


@router.get('/phien-ocr/{id_}/ra-soat')
def bang_ra_soat(id_: int, bang: str = '', ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _phien_ocr(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'xem')
    ra_soat, review = RS.loi()
    su_kien_id = dong_bo.id_su_kien_moi_nhat(phien)                 # đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    cac = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]
    if not cac:
        raise LoiApi(404, 'chua_co_bang', 'Phiên này chưa có bảng rà soát trên máy chủ.')
    ten = bang or cac[0]
    if ten not in cac:
        raise LoiApi(404, KHONG_CO, 'Phiên này không có bảng rà soát tên đó.')
    ds = RS.doc_bang(phien, po.id, ten)
    dong = [RS.dong_tu_ban_ghi(bg) for bg in ds]
    theo_ma = {}
    for d in dong:
        theo_ma.setdefault(d['_ma_ho_so'], []).append(d)
    da_lam = None
    if dong:                                                        # như giao diện trên máy: hồ sơ của bảng đã có trong danh sách đã làm
        dl = ra_soat.da_lam_cua_phien(dong, source=(SS.doc_da_lam(phien, po.dia_ban_id)[0], ''))
        da_lam = {'ten': dl['ten'], 'canh_bao': dl['canh_bao'], 'ma': [[m, d] for m, d in sorted(dl['ma'].items())],
                  'to_thua': [list(x) for x in dl['to_thua']]}
    da = sum(d['_trang_thai'] == review.STATUS_DA for d in dong)
    loai = sum(d['_trang_thai'] == review.STATUS_LOAI for d in dong)
    db = phien.get(M.DiaBan, po.dia_ban_id)
    dc_thon = RS.dia_chi_thon(phien, db)
    ten_thon = phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == db.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
    return {'phien': {'id': po.id, 'ma': po.ma, 'dia_ban_id': po.dia_ban_id}, 'bang': ten, 'cac_bang': cac, 'su_kien_id': su_kien_id,
            'dong': [{**ra_soat.dong_json(d, theo_ma[d['_ma_ho_so']]), 'id': bg.id, 'phien_ban': bg.phien_ban} for bg, d in zip(ds, dong)],
            'thong_ke': {'tong': len(dong), 'da': da, 'loai': loai, 'chua': len(dong) - da - loai},
            'goi_y': {'loai_dat': ra_soat.lua_chon_loai_dat('', ra_soat.ma_loai_dat_mau(), ra_soat.dem_loai_dat(dong)),
                      'dia_chi': ra_soat.lua_chon_dia_chi(dong, hamlet_addresses=dc_thon),
                      'co_dinh': ra_soat.LUA_CHON_CO_DINH, 'dia_chi_phien': ra_soat.dia_chi_cua_phien(po.ma, ten_thon, dc_thon)},
            'ma_xa': db.ma_xa or '',  # trang tính C của dòng đơn ngay khi gõ V / W (19/11/2026)
            'so_nen': SN.cau(phien, po, ten), 'canh_bao_phien': _canh_bao_phien(phien, po, ten), 'da_lam': da_lam, 'ten_cot': {c: t for c, t in review.DATA_COLUMNS if not c.startswith('_')},
            'bo_cuc': {'thuong': [[list(c), list(w)] for c, w in ra_soat.hang_form(False)],
                       'don': [[list(c), list(w)] for c, w in ra_soat.hang_form(True)]}}


def _canh_bao_phien(phien, po, bang):
    v = None if '_cu_' in bang else may_tho.ep_chay_lai_dang_mo(phien, po)
    return may_tho.cau_ep_chay_lai(v) if v is not None else ''


@router.get('/phien-ocr/{id_}/so-nen')
def so_nen(id_: int, bang: str = '', ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _phien_ocr(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'xem')
    return {'cau': SN.cau(phien, po, bang or SN.STEP_RUNNER.BANG_MAC_DINH)}


def _hen_so_nen(phien, ai, po, bang, trang_thai):
    """Sau một lần lưu có trạng thái Đã kiểm / Loại bỏ: hẹn ghi sổ theo dõi nền → (đã hẹn?, câu trạng thái ghi sổ của bảng)."""
    _, review = RS.loi()
    da_hen = trang_thai != review.STATUS_CHUA and SN.hen(phien, ai, po, bang)
    return da_hen, SN.cau(phien, po, bang)


# ------------------------------------------------------------------------------------------------------------ lưu / thêm dòng chép
def _thay_doi(phien, bg, po, vao):
    """Form thô → (dòng gốc, giá trị sau đổi kiểu, thay đổi so với bản ghi đang có). Sai → 422."""
    ra_soat, review = RS.loi()
    if vao.trang_thai not in review.STATUSES:
        raise LoiApi(422, DU_LIEU_SAI, f'Trạng thái phải là một trong {", ".join(review.STATUSES)}.', truong='trang_thai')
    goc = RS.dong_tu_ban_ghi(bg)
    try:
        vals, loi_so = ra_soat.gia_tri_form(vao.form, goc, bool(ra_soat.la_dong_don(goc)), commune_code=phien.get(M.DiaBan, po.dia_ban_id).ma_xa or '')
    except ra_soat.FormSai as e:
        raise LoiApi(422, DU_LIEU_SAI, e.cau, truong=e.truong) from None
    if loi_so:
        raise LoiApi(422, DU_LIEU_SAI, 'Chưa lưu — ô diện tích sai: ' + '; '.join(loi_so) + '. Sửa lại rồi Lưu (các ô đã gõ còn trên form).',
                     truong='form')
    return goc, vals, ra_soat.tinh_thay_doi(goc, vals, vao.trang_thai, _nfc(vao.ghi_chu))


def _ghi_thay_doi(phien, ai, bg, po, phien_ban_doc, thay_doi, vang_lai=()):
    """Ghi thay đổi của một dòng đúng phiên bản app đã đọc (lệch → 409 kèm bản mới) + nhật ký trước / sau từng ô đổi → bản ghi mới.
    vang_lai (khôi phục): cột trước lần sửa thuộc nhóm "bảng không có" — ô trống lại thì lại vắng, không thành ô người kiểm đã xóa."""
    if phien_ban_doc != bg.phien_ban:              # giá trị mới dựng từ bản đang có: bản app đọc phải đúng là bản đó
        raise LoiApi(409, DU_LIEU_DOI, 'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.',
                     hien_tai=RS.ra_dong(bg, RS.cung_ho_so(phien, bg)))
    gia_tri = dict(bg.gia_tri)
    truoc, sau, cot = {}, {}, {}
    for k, v in thay_doi.items():
        if k == '_trang_thai':
            truoc['trang_thai'], sau['trang_thai'], cot['trang_thai'] = bg.trang_thai, v, v
        elif k == '_ghi_chu':
            truoc['ghi_chu'], sau['ghi_chu'], cot['ghi_chu'] = bg.ghi_chu, v, v
        else:
            moi = RS.ma_hoa(v)
            truoc[k], sau[k] = gia_tri.get(k), moi
            if moi is None:
                gia_tri.pop(k, None)
            else:
                gia_tri[k] = moi
    vang = [c for c in bg.may.get(RS.KHONG_COT, ()) if c not in gia_tri]
    if set(vang_lai) - set(vang):
        vang = [c for c, _ in RS.loi()[1].DATA_COLUMNS if c in vang or c in vang_lai and c not in gia_tri]
    if vang != list(bg.may.get(RS.KHONG_COT, ())):           # người kiểm điền ô của cột bảng không có: từ nay dòng này có cột đó
        cot['may'] = {**{k: v for k, v in bg.may.items() if k != RS.KHONG_COT}, **({RS.KHONG_COT: vang} if vang else {})}
    moi_bg = dong_bo.cap_nhat(phien, M.RaSoatDong, bg.id, phien_ban_doc, {**cot, 'gia_tri': gia_tri},
                              lambda x: RS.ra_dong(x, RS.cung_ho_so(phien, x)))
    nhat_ky.ghi(phien, ai, 'sua', DOI_TUONG, bg.id, truoc={'ma_dong': bg.ma_dong, **truoc}, sau=sau, dia_ban_id=po.dia_ban_id)
    return moi_bg


@router.patch('/ra-soat-dong/{id_}')
def luu(id_: int, vao: Luu, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bg, po = _dong(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'sua')
    may_tho.chan_khi_ep_chay_lai(phien, po, bg.bang)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    _, _, thay_doi = _thay_doi(phien, bg, po, vao)
    if not thay_doi:
        return dong_bo.tra_loi(phien, lap, 200, {'khong_doi': True, 'thong_bao': 'Không có gì thay đổi.',
                                                 'dong': RS.ra_dong(bg, RS.cung_ho_so(phien, bg)), 'so_nen': SN.cau(phien, po, bg.bang),
                                                 'da_hen_so_nen': False})
    bg = _ghi_thay_doi(phien, ai, bg, po, vao.phien_ban, thay_doi)
    dong = RS.ra_dong(bg, RS.cung_ho_so(phien, bg))
    dong_bo.phat(phien, 'sua', DOI_TUONG, bg.id, po.dia_ban_id, _du_lieu_su_kien(bg, dong))
    tb = f'Đã lưu {bg.ma_dong}' + (f' — C thành {thay_doi["C"] or "(trống: thiếu tờ / thửa)"}' if dong['la_dong_don'] and 'C' in thay_doi else '')
    da_hen, cau_so = _hen_so_nen(phien, ai, po, bg.bang, vao.trang_thai)
    return dong_bo.tra_loi(phien, lap, 200, {'khong_doi': False, 'thong_bao': tb, 'dong': dong, 'so_nen': cau_so, 'da_hen_so_nen': da_hen})


@router.post('/ra-soat-dong/{id_}/chep')
def them_dong_chep(id_: int, vao: Luu, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bg, po = _dong(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'sua')
    may_tho.chan_khi_ep_chay_lai(phien, po, bg.bang)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    ra_soat, _ = RS.loi()
    goc, vals, thay_doi = _thay_doi(phien, bg, po, vao)
    if thay_doi:
        bg = _ghi_thay_doi(phien, ai, bg, po, vao.phien_ban, thay_doi)
    cung = RS.cung_ho_so(phien, bg, khoa=True)                      # giữ khóa cả hồ sơ: hai người thêm cùng lúc không trùng #tay<n>
    if bg.id not in [x.id for x in cung]:                           # dòng gốc vừa bị người khác xóa trong lúc chờ khóa
        raise LoiApi(404, KHONG_CO, 'Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.')
    chep = ra_soat.dong_chep({**goc, **vals}, [RS.dong_tu_ban_ghi(x) for x in cung])
    moi = M.RaSoatDong(phien_ocr_id=bg.phien_ocr_id, bang=bg.bang, ma_ho_so=bg.ma_ho_so,
                       ma_dong=RS.ma_dong_tay(bg.ma_ho_so, [x.ma_dong for x in cung]), trang_thai=chep['_trang_thai'],
                       ghi_chu=chep['_ghi_chu'], gia_tri=RS.gia_tri_tu_dong(chep),
                       may={'_rel': RS.REL_THEM_TAY, **{k: chep[k] for k in ('_file_gcn', '_file_gt') if chep.get(k)}})
    phien.add(moi)
    phien.flush()
    phien.refresh(moi)
    cung = RS.cung_ho_so(phien, bg)
    dong, dong_moi = RS.ra_dong(bg, cung), RS.ra_dong(moi, cung)
    nhat_ky.ghi(phien, ai, 'them', DOI_TUONG, moi.id, sau=RS.anh(moi), dia_ban_id=po.dia_ban_id)
    if thay_doi:
        dong_bo.phat(phien, 'sua', DOI_TUONG, bg.id, po.dia_ban_id, _du_lieu_su_kien(bg, dong))
    dong_bo.phat(phien, 'them', DOI_TUONG, moi.id, po.dia_ban_id, _du_lieu_su_kien(moi, dong_moi))
    tb = (f'Đã thêm dòng {moi.ma_dong} (chép đủ các ô của {bg.ma_dong}' + (', ô đã sửa của dòng này cũng đã lưu' if thay_doi else '')
          + ') — sửa rồi Lưu')
    da_hen, cau_so = _hen_so_nen(phien, ai, po, bg.bang, vao.trang_thai)
    return dong_bo.tra_loi(phien, lap, 201, {'thong_bao': tb, 'dong': dong, 'dong_moi': dong_moi, 'so_nen': cau_so, 'da_hen_so_nen': da_hen})


# ------------------------------------------------------------------------------------------------------------ xóa dòng
@router.delete('/ra-soat-dong/{id_}')
def xoa_dong(id_: int, phien_ban: int, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bg, po = _dong(phien, id_)
    kiem_quyen(phien, ai, po.dia_ban_id, 'sua')
    may_tho.chan_khi_ep_chay_lai(phien, po, bg.bang)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    ra_soat, _ = RS.loi()
    cung = RS.cung_ho_so(phien, bg, khoa=True)                      # lý do không xóa tính trên các dòng đang giữ khóa của hồ sơ
    ly_do = ra_soat.ly_do_khong_xoa([RS.dong_tu_ban_ghi(x) for x in cung], RS.dong_tu_ban_ghi(bg))
    if ly_do:
        raise LoiApi(422, 'khong_duoc_xoa', ly_do)
    bg = dong_bo.xoa(phien, M.RaSoatDong, id_, phien_ban, lambda x: RS.ra_dong(x, RS.cung_ho_so(phien, x)))
    nhat_ky.ghi(phien, ai, 'xoa', DOI_TUONG, id_, truoc=RS.anh(bg), dia_ban_id=po.dia_ban_id)
    dong_bo.phat(phien, 'xoa', DOI_TUONG, id_, po.dia_ban_id, _du_lieu_su_kien(bg))
    return dong_bo.tra_loi(phien, lap, 200, {'ok': True, 'id': id_, 'thong_bao': f'Đã xóa dòng {bg.ma_dong}'})


# ------------------------------------------------------------------------------------------------------------ ai đang làm hồ sơ nào
class DangLamVao(BaseModel):
    tab: str = Field(min_length=1, max_length=64)
    phien_ocr_id: int | None = None
    bang: str = Field('', max_length=200)
    ma_ho_so: str = Field('', max_length=200)
    ma_dong: str = Field('', max_length=200)


def _ten(nguoi):
    return (nguoi.ho_ten or '').strip() or nguoi.email.partition('@')[0]


@router.put('/dia-ban/{id_}/dang-lam')
def dang_lam(id_: int, vao: DangLamVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    muc = None
    if vao.phien_ocr_id is not None and vao.ma_ho_so:
        po = phien.get(M.PhienOcr, vao.phien_ocr_id)
        if po is None or po.dia_ban_id != id_:
            raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này ở địa bàn.')
        muc = DL.Muc(_ten(ai.nguoi), po.id, po.ma, vao.bang, vao.ma_ho_so, vao.ma_dong)
    DL.dat(phien, id_, ai.nguoi.id, vao.tab, muc)
    return {'nguoi': [{'nguoi_dung_id': m.nguoi_dung_id, 'ten': m.ten, 'phien_ocr_id': m.phien_ocr_id, 'phien': m.phien, 'bang': m.bang,
                       'ma_ho_so': m.ma_ho_so, 'ma_dong': m.ma_dong} for m in DL.cua_dia_ban(phien, id_, ai.nguoi.id)]}


@router.delete('/dia-ban/{id_}/dang-lam', status_code=204)
def roi_dang_lam(id_: int, tab: str = Query(min_length=1, max_length=64), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'xem')
    DL.dat(phien, id_, ai.nguoi.id, tab, None)
    return Response(status_code=204)
