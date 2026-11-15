"""Phần máy chủ của chế độ MÁY THỢ (GĐ5): máy Windows quản trị (GPU, MicroStation, RapidOCR, khóa 9router) nhận việc nặng từ hàng đợi
(trung_tam/viec.py) qua API, chạy nguyên script cũ trên một vùng tạm, rồi trả kết quả lên. Tiến trình thợ: trung_tam/tho.py.

- KHÓA THỢ: quản trị viên cấp cho một máy một chuỗi phiên dài hạn gắn với thiết bị loại `tho` (bảng thiet_bi) — thu hồi bằng nút thu hồi
  thiết bị như mọi thiết bị. Thiết bị `tho` chỉ gọi được các tuyến của máy thợ (xac_thuc.TUYEN_CUA_THO), không làm được việc khác của
  quản trị viên dù khóa thuộc tài khoản quản trị.
- Việc `ocr` (Bước 4): người có quyền sửa địa bàn xếp việc cho một đơn vị (thôn); máy thợ tải GÓI VÙNG TẠM (dung_goi_ocr) — cây data/
  của địa bàn mà Bước 4 đọc, dựng từ CSDL như Bước 5 trên máy chủ (bo_chay.dung_dia_ban …) + danh sách PDF cần kéo từ kho tệp — chạy
  scripts/4_ocr_processor.py KHÔNG ĐỔI, đẩy hồ sơ (JSON + PDF) qua các tuyến /nhap, rồi gửi phần khác nhau của bảng rà soát và thư mục
  nguồn để máy chủ áp (ap_ket_qua_ocr) trong cùng giao dịch với báo xong.
- Áp bảng rà soát kiểu ba chiều theo ô (như theo_doi.ap_tu_file của Bước 5): ô Bước 4 đổi chỉ ghi khi ô đó trên máy chủ vẫn còn giá trị
  lúc dựng gói — người rà soát sửa đúng ô ấy trong lúc OCR chạy thì giữ của họ. Dòng mới nối cuối bảng; dòng đã có thì thôi."""

import json
import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select, update

from trung_tam import bo_chay, dong_bo, nhat_ky
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import viec as V
from trung_tam import xac_thuc
from trung_tam.loi import DU_LIEU_SAI, LoiApi

LOAI_OCR = 'ocr'
GIAY_THUE_THO = 300                 # máy thợ gia hạn mỗi phút, thuê 5 phút: máy chết thì việc về hàng đợi sau tối đa 5 phút
NAM_KHOA_THO = 10
FILE_THO = '_tho.json'              # trong gói vùng tạm: thứ máy thợ cần biết (mã phiên, tệp cần kéo, bảng / nguồn lúc dựng)
THU_MUC_NGUON = {'gcn': 'INPUT_HO_SO', 'ddk': 'INPUT_BIEU_MAU_DA_KY'}


# ------------------------------------------------------------------------------------------------------------ khóa thợ
def cap_khoa_tho(phien, ai, ten):
    """Quản trị viên `ai` cấp khóa cho một máy thợ → (chuỗi khóa, ThietBi). Chuỗi chỉ trả MỘT lần; CSDL giữ sha256 như phiên đăng nhập."""
    tb = M.ThietBi(nguoi_dung_id=ai.nguoi.id, ten=ten, loai='tho')
    phien.add(tb)
    phien.flush()
    chuoi = secrets.token_urlsafe(32)
    phien.add(M.PhienDangNhap(thiet_bi_id=tb.id, bam=xac_thuc.bam(chuoi), het_han_luc=func.now() + timedelta(days=365 * NAM_KHOA_THO)))
    phien.flush()
    phien.refresh(tb)
    nhat_ky.ghi(phien, ai, 'cap_khoa_tho', 'thiet_bi', tb.id, sau={'ten': ten, 'loai': 'tho'})
    return chuoi, tb


def cac_may_tho(phien):
    """Máy thợ còn hiệu lực: id, tên, lần dùng cuối, việc đang giữ."""
    dang = {}
    for v in phien.execute(select(M.Viec).where(M.Viec.trang_thai == 'dang_lam')).scalars():
        dang.setdefault(v.thiet_bi_nhan_id, []).append({'id': v.id, 'loai': v.loai, 'tien_do': v.tien_do, 'thong_bao': v.thong_bao})
    return [{'id': tb.id, 'ten': tb.ten, 'nguoi_dung_id': tb.nguoi_dung_id, 'tao_luc': tb.tao_luc.isoformat(),
             'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'viec': dang.get(tb.id, [])}
            for tb in phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))
                                    .order_by(M.ThietBi.id)).scalars()]


# ------------------------------------------------------------------------------------------------------------ xếp việc OCR
def ma_phien_ocr(don_vi, loai):
    cfg, _, _ = SS.loi()
    return (cfg.phien_ddk_cua if loai == 'ddk' else cfg.phien_ocr_cua)(don_vi)


def xep_ocr(phien, ai, dia_ban, don_vi, loai='gcn', ghi_de=False, ocr_lai=(), ke_ca_da_lam=False):
    """Xếp việc Bước 4 cho một đơn vị → Viec. Đơn vị chưa có hồ sơ quét nào trên máy chủ → 422; phiên đang có việc OCR → 409 da_co."""
    cfg, _, _ = SS.loi()
    if cfg.loi_don_vi(don_vi):
        raise LoiApi(422, DU_LIEU_SAI, cfg.loi_don_vi(don_vi), truong='don_vi')
    don_vi = cfg.ten_don_vi(don_vi)
    if ghi_de and ocr_lai:
        raise LoiApi(422, DU_LIEU_SAI, 'Chọn một trong hai: Ép chạy lại cả đơn vị hoặc OCR lại vài hồ sơ.', truong='ocr_lai')
    if ocr_lai and loai != 'gcn':
        raise LoiApi(422, DU_LIEU_SAI, 'OCR lại hồ sơ chọn chỉ dùng cho hồ sơ GCN.', truong='ocr_lai')
    if not HQ.doc(phien, dia_ban.id, loai, don_vi):
        raise LoiApi(422, 'chua_co_ho_so_quet', f'Đơn vị "{don_vi}" chưa có hồ sơ quét nào trên máy chủ — đưa hồ sơ lên trước.')
    ma_phien = ma_phien_ocr(don_vi, loai)
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    tham_so = {'don_vi': don_vi, 'loai': loai, 'ma_phien': ma_phien, 'ghi_de': bool(ghi_de), 'ocr_lai': list(ocr_lai or ()),
               'ke_ca_da_lam': bool(ke_ca_da_lam)}
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_OCR, tham_so, po.id if po else None, f'ocr:{ma_phien}')


def chuan_hoa_viec_ocr(phien, v):
    """Việc `ocr` do phần Tiếp nhận / Nhập đơn xếp (GĐ6–7: tham_so {nguon, loai_ho_so, thon, ho_so: [{id, ma, tep: [{ten, sha256}]}]} —
    tệp đi kèm việc thay vì nằm sẵn trong bảng nguồn) → ghi các tệp đó vào hồ sơ quét của thôn (<Mã>/<tên>, như máy quản trị chép vào
    dau_vao/ho_so_quet/<thôn>/<Mã>/) rồi đưa tham_so về dạng của xep_ocr. Việc đã đúng dạng thì không làm gì. → True khi đã đổi."""
    ts = dict(v.tham_so or {})
    if ts.get('don_vi') or not ts.get('thon'):
        return False
    cfg, _, _ = SS.loi()
    loai = 'ddk' if ts.get('loai_ho_so') == 'ddk' else 'gcn'
    don_vi = cfg.ten_don_vi(ts['thon'])
    co = dict(phien.execute(select(M.Tep.sha256, M.Tep.co).where(M.Tep.sha256.in_(
        [t['sha256'] for h in ts.get('ho_so') or () for t in h.get('tep') or ()] or ['']))).all())
    cac_tep = [(f'{h["ma"]}/{t["ten"]}', t['sha256'], co.get(t['sha256'], 0)) for h in ts.get('ho_so') or () for t in h.get('tep') or ()]
    kq = HQ.ghi(phien, v.dia_ban_id, loai, don_vi, cac_tep, v.nguoi_tao_id)
    ma_phien = ma_phien_ocr(don_vi, loai)
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == v.dia_ban_id, M.PhienOcr.ma == ma_phien)).scalar()
    v.tham_so = {**ts, 'don_vi': don_vi, 'loai': loai, 'ma_phien': ma_phien, 'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
    if po is not None and v.phien_ocr_id is None:
        v.phien_ocr_id = po.id
    if kq['them'] or kq['thay']:
        dong_bo.phat(phien, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': loai, 'don_vi': don_vi, **kq})
    phien.flush()
    return True


# ------------------------------------------------------------------------------------------------------------ gói vùng tạm Bước 4
def _ma_ung_vien(duong):
    """Các mã hồ sơ một file nguồn có thể mang (tên thư mục, mã trong tên file) → tập khóa so (config.khoa_ma_ho_so)."""
    cfg, _, _ = SS.loi()
    from ocr import ingest
    *cha, ten = duong.split('/')
    ung = set(cha)
    ma, _, _, ly_do = ingest.parse_name(ten)
    if ma and not ly_do:
        ung.add(ma)
    return {cfg.khoa_ma_ho_so(x) for x in ung if x}


def dung_goi_ocr(phien, v, goc):
    """Dựng vùng tạm của việc OCR `v` dưới `goc` (cây data/ như máy quản trị) — chỉ JSON / xlsx; PDF máy thợ kéo theo danh sách → nội
    dung _tho.json: {tham_so (đã chuẩn hóa), ma_phien, don_vi, loai, thu_muc_nguon (tương đối goc), nguon {đường dẫn: sha256}, tep [{duong, sha256, co}],
    bang [tên bảng]}. Đồng thời ghi _tho.json vào goc."""
    cfg, _, _ = SS.loi()
    from ocr import ingest
    ts = v.tham_so or {}
    dia_ban = phien.get(M.DiaBan, v.dia_ban_id)
    loai, don_vi, ma_phien = ts.get('loai') or 'gcn', ts['don_vi'], ts['ma_phien']
    goc = Path(goc)
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    nguon = HQ.doc(phien, dia_ban.id, loai, don_vi)
    thu_muc_nguon = Path(dd[THU_MUC_NGUON[loai]]) / don_vi
    thu_muc_nguon.mkdir(parents=True, exist_ok=True)
    tep = [{'duong': (thu_muc_nguon / d).relative_to(goc).as_posix(), 'sha256': s, 'co': c} for d, (s, c) in nguon.items()]
    khoa_nguon = set().union(*(_ma_ung_vien(d) for d in nguon)) if nguon else set()
    cac_bang = []
    for po in phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id)).scalars():
        td = cfg.thu_muc_dot(po.ma, dot_dir=dd['DOT_DIR'])
        hs = [(h.id, h.ma) for h in phien.execute(select(M.HoSo.id, M.HoSo.ma).where(M.HoSo.phien_ocr_id == po.id))]
        can_pdf = {i: ma for i, ma in hs if cfg.khoa_ma_ho_so(ma) in khoa_nguon}       # bản đã OCR của hồ sơ nguồn: Bước 4 so PDF
        if po.ma == ma_phien:
            if po.manifest is not None:
                bo_chay._ghi_json(td['MANIFEST'], po.manifest)
            if po.tong_ket is not None:
                bo_chay._ghi_json(td['TONG_KET'], po.tong_ket)
            may_doc = bo_chay.ghi_ho_so_json(phien, po, td['DOT'])
            for ten_bang in [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]:
                bo_chay.ghi_bang(phien, po, ten_bang, td['DOT'] / ten_bang, may_doc)
                cac_bang.append(ten_bang)
        elif can_pdf:
            bo_chay.ghi_ho_so_json(phien, po, td['DOT'], chi_ma=list(can_pdf.values()))
        if can_pdf:
            for ma, ten, sha256, co in phien.execute(
                    select(M.HoSo.ma, M.HoSoTep.ten, M.Tep.sha256, M.Tep.co).join(M.HoSoTep, M.HoSoTep.ho_so_id == M.HoSo.id)
                    .join(M.Tep, M.Tep.id == M.HoSoTep.tep_id).where(M.HoSo.id.in_(list(can_pdf)))):
                duong = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma) / ten
                tep.append({'duong': duong.relative_to(goc).as_posix(), 'sha256': sha256, 'co': co})
    tho = {'viec_id': v.id, 'tham_so': ts, 'ma_dia_ban': dia_ban.ma, 'dia_ban_id': dia_ban.id, 'ma_phien': ma_phien, 'don_vi': don_vi, 'loai': loai,
           'thu_muc_nguon': thu_muc_nguon.relative_to(goc).as_posix(), 'nguon': {d: s for d, (s, _) in nguon.items()}, 'tep': tep,
           'bang': cac_bang}
    (goc / FILE_THO).write_text(json.dumps(tho, ensure_ascii=False), encoding='utf-8')
    return tho


# ------------------------------------------------------------------------------------------------------------ áp kết quả
def _phang(trang_thai, ghi_chu, gia_tri, may):
    """Một dòng ở dạng phẳng để so ba chiều theo từng ô: ('t',) trạng thái, ('g',) ghi chú, ('c', cột) ô dữ liệu, ('m', khóa) phần máy."""
    out = {('t',): trang_thai, ('g',): ghi_chu or ''}
    out.update({('c', k): v for k, v in (gia_tri or {}).items()})
    out.update({('m', k): v for k, v in (may or {}).items()})
    return out


def _phang_dong(d):
    return _phang(d.get('_trang_thai'), d.get('_ghi_chu_kiem'), RS.gia_tri_tu_dong(d), RS.may_tu_dong(d))


def _phang_ban_ghi(bg):
    return _phang(bg.trang_thai, bg.ghi_chu, bg.gia_tri, bg.may)


def _ve_ban_ghi(bg, phang):
    bg.trang_thai, bg.ghi_chu = phang[('t',)], phang[('g',)]
    bg.gia_tri = {k[1]: v for k, v in phang.items() if k[0] == 'c' and v is not None}
    bg.may = {k[1]: v for k, v in phang.items() if k[0] == 'm' and v is not None}


def ap_bang(phien, po, ten, them, sua):
    """Áp thay đổi của Bước 4 lên một bảng rà soát trong CSDL. them: [dòng bảng] (dạng RS.dong_tu_json) — thêm nếu ID chưa có; sua:
    [(dòng lúc dựng, dòng sau Bước 4)] — ô đổi ghi khi ô trên máy chủ vẫn bằng lúc dựng. → {'them', 'sua', 'giu_cua_nguoi_khac'}."""
    _, review = RS.loi()
    kq = {'them': 0, 'sua': 0, 'giu_cua_nguoi_khac': 0}
    if sua:
        theo_id = {s['_id']: (t, s) for t, s in sua}
        for bg in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == ten,
                                                           M.RaSoatDong.ma_dong.in_(list(theo_id))).with_for_update()).scalars():
            truoc, sau = (_phang_dong(x) for x in theo_id[bg.ma_dong])
            hien = _phang_ban_ghi(bg)
            doi = False
            for k in set(truoc) | set(sau):
                if truoc.get(k) == sau.get(k):
                    continue
                if hien.get(k) == truoc.get(k):
                    hien[k], doi = sau.get(k), True
                elif hien.get(k) != sau.get(k):
                    kq['giu_cua_nguoi_khac'] += 1
            if doi:
                _ve_ban_ghi(bg, hien)
                bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
                kq['sua'] += 1
    if them:
        da_co = set(phien.execute(select(M.RaSoatDong.ma_dong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == ten)).scalars())
        for d in them:
            ma_dong, ma = str(d.get('_id') or ''), str(d.get('_ma_ho_so') or '').strip()
            if not ma_dong or not ma or ma_dong in da_co:
                continue
            if d.get('_trang_thai') not in review.STATUSES:
                d['_trang_thai'] = review.STATUS_CHUA
            phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang=ten, ma_dong=ma_dong, ma_ho_so=ma, trang_thai=d['_trang_thai'],
                                   ghi_chu=d.get('_ghi_chu_kiem') or '', gia_tri=RS.gia_tri_tu_dong(d), may=RS.may_tu_dong(d)))
            da_co.add(ma_dong)
            kq['them'] += 1
    phien.flush()
    return kq


def cat_bang_cu(phien, po, luc=None):
    """Ép chạy lại (Bước 4 --ghi-de dời kết quả cũ vào _cu_<giờ>/): các bảng đang có của phiên đổi tên thành <tên>_cu_<giờ>.xlsx — vẫn
    mở được ở Rà soát, như thư mục _cu_ trên máy. → {tên cũ: tên mới}."""
    gio = (luc or datetime.now()).strftime('%Y%m%d_%H%M%S')
    doi = {}
    for b in RS.cac_bang(phien, [po.id]).get(po.id, []):
        if '_cu_' in b['ten']:
            continue
        moi = f'{b["ten"][:-5]}_cu_{gio}.xlsx'
        phien.execute(update(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == b['ten']).values(bang=moi))
        doi[b['ten']] = moi
    return doi


def ap_ket_qua_ocr(phien, ai, viec_id, lan_nhan, vao):
    """Máy thợ báo xong việc OCR: kiểm máy còn giữ việc (409 mat_viec nếu không), rồi trong CÙNG giao dịch — tổng kết của phiên, các
    bảng rà soát (cắt bảng cũ nếu Ép chạy lại, áp thêm / sửa), thư mục nguồn, nhật ký + sự kiện, báo xong. vao: dict đã kiểm dạng
    (routers/tho.py KetQuaOcr). → Viec."""
    v = V._dang_giu(phien, ai.thiet_bi.id, viec_id, lan_nhan)
    ts = v.tham_so or {}
    from trung_tam import ho_so as HS
    po = HS.lay_phien_ocr(phien, v.dia_ban_id, ts['ma_phien'], vao.get('manifest'), vao.get('tong_ket'))
    phien.flush()
    if v.phien_ocr_id is None:
        v.phien_ocr_id = po.id
    tom = {'phien': po.ma, 'bang': {}, 'cat_bang_cu': {}}
    if vao.get('thay_bang'):
        tom['cat_bang_cu'] = cat_bang_cu(phien, po)
    for ten, b in (vao.get('bang') or {}).items():
        if not re.fullmatch(r'ra_soat[\w.\-]*\.xlsx', ten) or len(ten) > 200:
            raise LoiApi(422, DU_LIEU_SAI, 'Tên bảng rà soát phải dạng ra_soat….xlsx.', truong='bang')
        them = [RS.dong_tu_json(d) for d in b.get('them') or ()]
        sua = [(RS.dong_tu_json(x['truoc']), RS.dong_tu_json(x['sau'])) for x in b.get('sua') or ()]
        tom['bang'][ten] = ap_bang(phien, po, ten, them, sua)
    ng = vao.get('nguon') or {}
    if ng.get('bo') or ng.get('them'):
        tom['nguon'] = HQ.ap_doi(phien, v.dia_ban_id, ts.get('loai') or 'gcn', ts['don_vi'], [(x['duong'], x['sha256']) for x in ng.get('bo') or ()],
                                 [(x['duong'], x['sha256'], x['co']) for x in ng.get('them') or ()], ai.nguoi.id)
        dong_bo.phat(phien, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': ts.get('loai') or 'gcn', 'don_vi': ts['don_vi'], **tom['nguon']})
    if tom['bang'] or tom['cat_bang_cu']:
        dong_bo.phat(phien, 'nhap', 'ra_soat_bang', po.id, v.dia_ban_id, {'phien_ocr_id': po.id, 'phien': po.ma, 'viec_id': v.id,
                                                                             'bang': tom['bang'], 'cat_bang_cu': tom['cat_bang_cu']})
    nhat_ky.ghi(phien, ai, 'tho_ocr', 'phien_ocr', po.id, sau=tom, dia_ban_id=v.dia_ban_id)
    return V.xong(phien, ai.thiet_bi.id, viec_id, lan_nhan, {**(vao.get('ket_qua') or {}), **tom, 'phien_ocr_id': po.id})
