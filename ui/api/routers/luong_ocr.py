"""Trang Chạy bước OCR (mã luong_ocr) — Bước 4 OCR hồ sơ quét (OCR mới / OCR đơn ĐKĐĐ / Chỉ tạo lại bảng rà soát) → Bước 5 báo cáo
Excel, theo ĐƠN VỊ = thôn / TDP đang chọn ở thanh bên (03-chay-buoc.md mục 3.6–3.7, 7.6), chế độ máy và kho. Tuyến chung ở
api/chay_buoc.py; 📎 tải hồ sơ qua api/tai_len.py. Trang Streamlit tương ứng: ui/views/2_luong_ocr.py → ui/trang/chay_buoc.ve('ocr')."""

from datetime import date, datetime
from pathlib import Path

import config
from core import commands, paths, tien_trinh
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field

from api import chay_buoc as CB
from api import dinh_danh, tai_len
from api.dich_vu import DichVu, dich_vu
from api.loi import DANG_CHAY_VIEC, FILE_DANG_MO, LOI_KHO, LOI_NGHIEP_VU, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/luong-ocr', tags=['luong-ocr'])
GIOI_HAN_THAN = {'/api/luong-ocr/tai-len-ho-so': tai_len.GIOI_HAN_BYTE + 1024 ** 2}
CB.gan_tuyen_chung(router, 'ocr')


def _don_vi():
    don_vi, loi = CB.don_vi_ocr()
    if loi:
        raise LoiApi(422, 'don_vi_sai', loi + ' — chọn thôn / TDP khác ở ô Địa bàn làm việc đầu trang', truong='don_vi')
    return don_vi


@router.get('/ngu-canh')
def ngu_canh(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang / đổi địa bàn hoặc thôn / việc vừa xong / ↻: đơn vị OCR (lỗi tên → trang dừng ở câu lỗi — 03 D.17), cả xã, đơn vị trùng
    mã phiên (D.54), thanh bước theo phiên ocr_<đơn vị> (D.41) và theo từng phiên ('buoc_phien'), phiên Bước 4 (Chỉ tạo lại bảng) và
    phiên đã xong (Bước 5), thôn đã / chưa OCR xong + thôn có phiên đơn ĐKĐĐ xong (Bước 5 cả xã — D.56), hồ sơ chưa chia vào thôn."""
    CB.lam_moi_kho(nc, dv)
    lk = CB.LoiKho(nc)
    don_vi, loi = CB.don_vi_ocr()
    out = {'che_do': 'drive' if nc.tren_kho else 'local', 'dia_ban': nc.dia_ban, 'so_nhan_cpu': CB.so_nhan(),
           'tesseract_bat': bool(getattr(config, 'TESSERACT_ENABLED', False)), 'don_vi': {'ten': don_vi, 'loi': loi}}
    if loi:
        out['don_vi']['loi'] = loi + ' — chọn thôn / TDP khác ở ô Địa bàn làm việc đầu trang'
        out['loi_kho'] = lk.lay()
        return out
    xa = CB.ca_xa()
    thon = paths.list_thon()
    ma_dot = config.phien_ocr_cua(don_vi)
    batches = paths.list_batches()
    co = [b for b, _ in batches]
    done = [b for b, ok in batches if ok]
    out['don_vi'].update(phien=ma_dot, phien_ddk=config.phien_ddk_cua(don_vi), ca_xa=xa, thon=thon,
                         trung_phien=paths.don_vi_trung_phien(don_vi))
    out['buoc'] = CB.ds_buoc('ocr', tien_trinh.trang_thai_dot(ma_dot))
    out['phien_tao_lai'] = ([ma_dot] if ma_dot in co else []) + [b for b in co if b != ma_dot]
    out['phien5'] = ([ma_dot] if ma_dot in done else []) + [b for b in done if b != ma_dot]
    # 12/11/2026: nhãn mục ô chọn phiên Bước 5 "<mã> · <thôn> · đã có B4, B5" — đơn vị suy ngược từ mã phiên của thôn trong thon.json và
    # đơn vị đang chọn (ocr_<thôn> / ddk_<thôn>); phiên của tên khác (đặt tay, thôn đã bỏ khỏi danh sách) thì để trống
    ten_dv = {ham(t): t for t in [*thon, don_vi] for ham in (config.phien_ocr_cua, config.phien_ddk_cua)}
    out['phien5_tt'] = [{'ma': b, 'don_vi': ten_dv.get(b, ''), 'da_co': CB.buoc_da_co(b, 'ocr')} for b in out['phien5']]
    # 14/11/2026: thanh bước theo phiên đang xem — Bước 4 theo chế độ (OCR mới: ocr_<đơn vị>; đơn ĐKĐĐ: ddk_<đơn vị>; Chỉ tạo lại bảng: phiên
    # chọn), Bước 5 theo phiên chọn ở ô Phiên OCR; trước luôn là ocr_<đơn vị> dù đang xem phiên khác. Trang chọn mục theo mã phiên.
    out['buoc_phien'] = {b: CB.ds_buoc('ocr', tien_trinh.trang_thai_dot(b))
                         for b in dict.fromkeys([ma_dot, config.phien_ddk_cua(don_vi), *co])}
    if xa:
        xong = [t for t in thon if config.phien_ocr_cua(t) in done]
        out['thon5'] = {'xong': xong, 'chua': [t for t in thon if t not in xong],
                        'ddk': [t for t in thon if config.phien_ddk_cua(t) in done]}     # thôn có phiên đơn ĐKĐĐ xong (ô Kèm đơn ĐKĐĐ)
        tt_xa = CB.tinh_trang_dv(don_vi, lk)
        out['chua_chia_thon'] = len(tt_xa['ho_so']) if tt_xa else 0
    out['loi_kho'] = lk.lay()
    return out


@router.get('/ho-so-don-vi')
def ho_so_don_vi(ghi_de: bool = Query(False), ke_ca_da_lam: bool = Query(False), workers: int | None = Query(None),
                 ocr_lai: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bước 4 OCR mới của một thôn: ô số Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm (Biểu 1) / Có PDF mới / Chờ OCR và câu "lần này OCR …" +
    ước thời gian (03 D.52); có hiện ô Ép chạy lại không (D.13); ô Kể cả hồ sơ đã làm (D.33). Kho lỗi → loi_kho, không nói "chưa có hồ
    sơ" (A.7). 14/11/2026: 'ma_ocr_lai' = hồ sơ OCR lại được (đã OCR ở chính phiên ocr_<đơn vị>, không thuộc Chưa OCR xong — ô Tùy chọn →
    OCR lại hồ sơ chọn), 'ma_pdf_moi' = hồ sơ đã OCR mà nguồn có PDF bản đã OCR không có (OCR mới bỏ qua — ô số Có PDF mới); ocr_lai (mã
    nối dấu phẩy) = các hồ sơ đang chọn OCR lại, tính vào Chờ OCR / câu / ước thời gian."""
    CB.lam_moi_kho(nc, dv)
    lk = CB.LoiKho(nc)
    don_vi = _don_vi()
    if CB.ca_xa():
        return {'ca_xa': True}
    tt = CB.tinh_trang_dv(don_vi, lk)
    dl, canh_dl = CB.ds_da_lam(nc)
    da_lam_info = {'co': dl is not None, 'ten': getattr(dl, 'ten', '') if dl is not None else '', 'canh_bao': canh_dl}
    if tt is None:
        return {'co_ho_so': None, 'loi_kho': lk.lay() or 'Không đọc được hồ sơ của đơn vị trên kho.', 'da_lam': da_lam_info}
    ma_dot = config.phien_ocr_cua(don_vi)
    co_ep = CB.co_the_ep4(tt, dict(paths.list_dot()), ma_dot)
    ep = ghi_de and co_ep
    w = CB.kep_workers(workers)
    out = {'co_ho_so': bool(tt['ho_so']), 'co_the_ep': co_ep, 'da_lam': da_lam_info, 'loi_kho': lk.lay(), 'workers': w}
    if not tt['ho_so']:
        return out
    chua_xong = len(tt.get('chua_xong') or {})
    lai_duoc = CB.ho_so_ocr_lai_duoc(tt, ma_dot)
    out.update(ma_ocr_lai=sorted(lai_duoc, key=str.casefold), ma_pdf_moi=sorted(tt.get('thay') or {}, key=str.casefold))
    lam = list(tt['ho_so']) if ep else tt['chua_ocr'] + list(tt.get('chua_xong') or {})
    import da_lam
    da_lam4 = da_lam.chia_theo_ma(dl, lam) if dl is not None and not ke_ca_da_lam else {}
    lam = [ma for ma in lam if ma not in da_lam4]
    muon = {config.khoa_ma_ho_so(s.strip()) for s in ocr_lai.split(',') if s.strip()}
    chon = [] if ep else [m for m in lai_duoc if config.khoa_ma_ho_so(m) in muon]
    lam += chon
    o_so = [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])}]
    if chua_xong:
        o_so.append({'nhan': 'Chưa OCR xong', 'gia_tri': chua_xong, 'goi_y': 'Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ'})
    if da_lam4:
        o_so.append({'nhan': 'Đã làm (Biểu 1)', 'gia_tri': len(da_lam4),
                     'goi_y': f'Hồ sơ có mã trong {dl.ten} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)'})
    if tt.get('thay'):
        o_so.append({'nhan': 'Có PDF mới', 'gia_tri': len(tt['thay']),
                     'goi_y': 'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; '
                              'muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn'})
    o_so.append({'nhan': 'Chờ OCR', 'gia_tri': len(lam)})
    n_pdf = sum(len(tt['ho_so'][ma]) for ma in lam)
    uoc = (f' · {n_pdf} PDF (~{n_pdf * 2.2:.0f} trang) → ước OCR khoảng '
           f'{tien_trinh.dinh_dang_giay(tien_trinh.uoc_thoi_gian_ocr(n_pdf * 2.2, w))} với {w} hồ sơ song song') if n_pdf else ''
    out.update(o_so=o_so, cau=commands.cau_don_vi(tt, ep, da_lam4, chon) + uoc + '.')
    return out


@router.get('/don-dkdd')
def don_dkdd(ghi_de: bool = Query(False), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bước 4 OCR đơn ĐKĐĐ (chưa có GCN) của một thôn: mã xã, thư mục nguồn, file rời, ô số, câu (03 mục 3.6 c). Kho → chưa hỗ trợ."""
    don_vi = _don_vi()
    if CB.ca_xa():
        return {'ca_xa': True}
    if nc.tren_kho:
        return {'kho': True}
    tt = paths.tinh_trang_ddk(don_vi)
    ma_ddk = tt['phien']
    co_ep = bool(tt['da_ocr'] or (dict(paths.list_dot()).get(ma_ddk) or {}).get('ocr'))
    ep = ghi_de and co_ep
    tm = Path(tt['thu_muc'])
    out = {'ma_xa': tt['ma_xa'] or '', 'phien': ma_ddk, 'co_the_ep': co_ep, 'so_roi': len(tt['roi']), 'roi': tt['roi'][:5],
           'thu_muc': tm.relative_to(paths.ROOT).as_posix() if tm.is_relative_to(paths.ROOT) else str(tm), 'co_ho_so': bool(tt['ho_so'])}
    if tt['ho_so']:
        n_lam = len(tt['ho_so']) if ep else len(tt['chua_ocr'])
        out['o_so'] = [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])},
                       {'nhan': 'Chờ OCR', 'gia_tri': n_lam}]
        out['cau'] = (f'Thôn có {len(tt["ho_so"])} hồ sơ đơn, {len(tt["da_ocr"])} đã OCR — lần này OCR {n_lam} hồ sơ'
                      + (' (ép chạy lại)' if ep else '') + '.')
    return out


@router.get('/bang-ra-soat')
def bang_ra_soat(phien: str = Query(...), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng rà soát của một phiên Bước 4 đã xong, mới sửa trước (ra_soat.xlsx, ra_soat_moi_*.xlsx) — ô Bảng rà soát của Bước 5."""
    CB.lam_moi_kho(nc, dv)
    lk = CB.LoiKho(nc)
    done = [b for b, ok in paths.list_batches() if ok]
    phien = dinh_danh.trong_danh_sach(phien, done, 'phien')
    return {'bang': [Path(b).name for b in paths.list_ra_soat(phien)], 'loi_kho': lk.lay()}


@router.get('/tien-do-ra-soat')
def tien_do_ra_soat(phien: str = Query(''), ra_soat: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Thẻ Tiến độ rà soát của Bước 5 (14/11/2026 — trước phải chạy Bước 5 rồi đọc log mới biết bảng còn dòng chưa kiểm). phien: một hay
    nhiều mã phiên nối bằng dấu phẩy (mã phiên không có dấu phẩy — client.ts gửi mảng thành "a,b"). Mỗi phiên số dòng
    Đã kiểm / Chưa kiểm / Loại bỏ và số hồ sơ còn dòng chưa kiểm, đếm như trang Rà soát OCR (trạng thái ngoài danh mục = chưa kiểm — như
    Bước 5). Một phiên: bảng ra_soat chọn ở ô Bảng rà soát; nhiều phiên (cả xã): ra_soat.xlsx của mỗi phiên như Bước 5 --ca-xa (thiếu thì
    bảng mới nhất). Đọc qua ảnh chụp bảng của trang Rà soát nếu có (doc_bang chi_doc — không đổi phiên bản form đang mở).
    Thêm theo sổ bàn giao (14/11/2026, ban_giao.py; máy và kho Drive): hồ sơ đã bàn giao, hồ sơ chờ bàn giao (có dòng Đã kiểm, chưa có trong
    sổ), hồ sơ đã bàn giao mà bảng sửa sau đó (dấu nội dung khác dấu trong sổ) — mã của chúng trong 'ma_sua' (≤ 50). Sổ hỏng → 'loi_so'."""
    import ban_giao
    from api.routers import ra_soat_ocr as RS
    from ocr import review
    done = [b for b, ok in paths.list_batches() if ok]
    phien = list(dict.fromkeys([s.strip() for s in phien.split(',') if s.strip()]))[:50]   # list, không biểu thức sinh (bao-tri mục 8)
    so, loi_so = None, ''
    try:                                                          # máy và kho Drive (sổ trên kho — 14/11/2026 tối)
        so = ban_giao.theo_ma(_doc_so(nc))
    except ValueError as e:
        loi_so = str(e)
    except LoiApi as e:                                           # lỗi kho: thẻ vẫn hiện số rà soát, không có số bàn giao
        loi_so = e.loi
    out = []
    for p in phien:
        p = dinh_danh.trong_danh_sach(p, done, 'phien')
        try:
            try:
                ma, h, ten = RS.chon_bang(dv, nc, p, ra_soat if len(phien) == 1 else 'ra_soat.xlsx')
            except LoiApi as e:
                if len(phien) == 1 or e.ma == 'chua_co_bang':
                    raise
                ma, h, ten = RS.chon_bang(dv, nc, p, '')
            _, rows = RS.doc_bang(dv, nc, ma, h, ten, chi_doc=True)
        except LoiApi as e:
            out.append({'phien': p, 'loi': e.loi})
            continue
        rows = rows or []
        da = sum(r['_trang_thai'] == review.STATUS_DA for r in rows)
        loai = sum(r['_trang_thai'] == review.STATUS_LOAI for r in rows)
        chua = {r['_ma_ho_so'] for r in rows if r['_trang_thai'] not in (review.STATUS_DA, review.STATUS_LOAI)}
        x = {'phien': p, 'bang': ten, 'tong': len(rows), 'da_kiem': da, 'loai_bo': loai, 'chua_kiem': len(rows) - da - loai,
             'ho_so': len({r['_ma_ho_so'] for r in rows}), 'ho_so_chua_kiem_het': len(chua)}
        if so is not None:
            dau = ban_giao.dau_ho_so(rows)
            da_bg = [m for m in dau if ban_giao.khoa(m) in so]
            sua = sorted(m for m in da_bg if so[ban_giao.khoa(m)].get('dau') and so[ban_giao.khoa(m)]['dau'] != dau[m])
            kiem = {r['_ma_ho_so'] for r in rows if r['_trang_thai'] == review.STATUS_DA}
            x.update(da_ban_giao=len(da_bg), cho_ban_giao=len([m for m in kiem if ban_giao.khoa(m) not in so]),
                     sua_sau_ban_giao=len(sua), ma_sua=sua[:50])
        out.append(x)
    return {'phien': out, 'loi_so': loi_so}


# ------------------------------------------------------------------------------------------------ bàn giao báo cáo (14/11/2026)
# Máy: sổ data/<địa bàn>/ban_giao/so_ban_giao.xlsx, báo cáo đọc trên đĩa. Kho Drive (14/11/2026 tối): sổ là file xlsx cùng đường dẫn logic
# trên kho (core/kho_ui doc_so_ban_giao / sua_so_ban_giao — ghi kèm kiểm phiên bản), báo cáo + <tên>_kiem.json liệt kê trên kho (báo cáo gom
# không chạy trên kho). Lỗi kho → 502 như trang Rà soát.
class _BaoCao:
    """Một báo cáo Bước 5: rel (đường dẫn tương đối từ thư mục địa bàn — khóa trong sổ), ten, luc (giờ xuất: file kiểm, thiếu thì giờ file),
    kiem (nội dung <tên>_kiem.json | {}), xlsx (đường dẫn hoặc hàm trả bytes — chỉ đọc khi báo cáo cũ cần DoiChieu)."""

    def __init__(self, rel, ten, luc, kiem, xlsx):
        self.rel, self.ten, self.luc, self.kiem, self.xlsx = rel, ten, luc, kiem, xlsx


def _loi_kho(e):
    from api.routers.ra_soat_ocr import cau_loi_kho
    return LoiApi(502, LOI_KHO, cau_loi_kho(e))


def _kiem_cua(f, log):
    import json
    try:
        return json.loads((log / f'{f.stem}_kiem.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _gio_drive(s):
    """Giờ Drive (RFC 3339 UTC) → ISO giờ máy không múi (như thoi_gian của file kiểm)."""
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone().replace(tzinfo=None).isoformat(timespec='seconds')
    except ValueError:
        return ''


def _cac_bao_cao(nc, phien):
    """Báo cáo Bước 5 → [_BaoCao], mới nhất trước. phien: [một mã] → bao_cao/ của phiên đó; None hoặc nhiều mã (cả xã) → báo cáo gom ở
    bao_cao_ocr/ của xã (chỉ chế độ máy — báo cáo gom không chạy trên kho)."""
    gom = phien is None or len(phien) > 1
    if nc.tren_kho:
        from core import kho_ui
        from kho.loi import KhoLoi
        if gom:
            return []
        try:
            return [_BaoCao(f'dot/{phien[0]}/bao_cao/{ten}', ten, kiem.get('thoi_gian') or _gio_drive(t.sua_luc), kiem,
                            lambda t=t: kho_ui.doc_tep_kho(t)) for ten, t, kiem in kho_ui.bao_cao_phien_kho(phien[0])]
        except KhoLoi as e:
            raise _loi_kho(e) from None
    dd = nc.dd
    goc = Path(dd['DIA_BAN_DIR'])
    if not gom:
        try:
            td = config.thu_muc_dot(phien[0], dot_dir=dd['DOT_DIR'])
        except ValueError:
            return []
        thu_muc = [(td['BAO_CAO'], td['LOG'])]
    else:
        thu_muc = [(Path(dd['BAO_CAO_OCR_DIR']), Path(dd['BAO_CAO_OCR_DIR']) / 'log')]
    out = []
    for tm, log in thu_muc:
        for f in tm.glob('*.xlsx') if tm.is_dir() else []:
            if not f.name.startswith(('~$', '_')):
                k = _kiem_cua(f, log)
                luc = k.get('thoi_gian') or datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec='seconds')   # thiếu file kiểm: giờ file
                out.append((f.stat().st_mtime, _BaoCao(f.relative_to(goc).as_posix(), f.name, luc, k, f)))
    return [b for _, b in sorted(out, key=lambda x: x[0], reverse=True)]


def _doc_so(nc):
    """Dòng sổ bàn giao (máy hay kho). Sổ hỏng → ValueError; lỗi kho → 502."""
    import ban_giao
    if not nc.tren_kho:
        return ban_giao.doc(ban_giao.duong_dan(nc.dd))
    from core import kho_ui
    from kho.loi import KhoLoi
    try:
        return kho_ui.doc_so_ban_giao()
    except KhoLoi as e:
        raise _loi_kho(e) from None


@router.get('/bao-cao')
def bao_cao(phien: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Danh sách *Báo cáo đã xuất* ở Bước 5: báo cáo của phiên đang chọn (nhiều phiên — cả xã — thì báo cáo gom ở bao_cao_ocr/, chỉ máy),
    mỗi báo cáo giờ xuất, số hồ sơ / dòng, phạm vi (đợt mới / bản bổ sung / tất cả) và trạng thái bàn giao theo sổ (ban_giao.py). Máy và
    kho Drive (kho: hồ sơ của báo cáo cũ — chưa có "ho_so" trong file kiểm — chưa đếm, để khỏi tải từng báo cáo; đếm khi đánh dấu)."""
    import ban_giao
    done = [b for b, ok in paths.list_batches() if ok]
    ds = [dinh_danh.trong_danh_sach(s.strip(), done, 'phien') for s in phien.split(',') if s.strip()][:50]
    if not ds:
        return {'bao_cao': [], 'loi_so': ''}
    try:
        so, loi_so = ban_giao.cac_bao_cao(_doc_so(nc)), ''
    except ValueError as e:
        so, loi_so = {}, str(e)
    out = []
    for b in _cac_bao_cao(nc, ds):
        hs = b.kiem.get('ho_so') if isinstance(b.kiem.get('ho_so'), dict) else None
        if hs is None and not nc.tren_kho:
            try:
                hs = ban_giao.ho_so_cua_bao_cao(b.xlsx, b.kiem)
            except Exception:  # noqa: BLE001 — báo cáo hỏng / đang mở: vẫn liệt kê, số hồ sơ để trống
                hs = None
        out.append({'bao_cao': b.rel, 'ten': b.ten, 'luc': b.luc, 'so_ho_so': None if hs is None else len(hs),
                    'so_dong': b.kiem.get('dong'), 'pham_vi': b.kiem.get('pham_vi') or '', 'ban_giao': so.get(b.rel)})
    return {'bao_cao': out, 'loi_so': loi_so}


class BanGiao(BaseModel):
    bao_cao: str
    ngay: date | None = None
    ghi_chu: str = Field('', max_length=300)


def _bao_cao_co(nc, rel):
    """Tên báo cáo trình duyệt gửi (dot/<phiên>/bao_cao/<tên> | bao_cao_ocr/<tên>) → _BaoCao trong danh sách máy chủ tự liệt kê của đúng
    thư mục đó; không có → 422."""
    phan = dinh_danh.nfc(rel).split('/')
    done = [b for b, ok in paths.list_batches() if ok]
    if len(phan) == 4 and phan[0] == 'dot' and phan[2] == 'bao_cao' and phan[1] in done:
        ds = _cac_bao_cao(nc, [phan[1]])
    elif len(phan) == 2 and phan[0] == 'bao_cao_ocr':
        ds = _cac_bao_cao(nc, None)
    else:
        ds = []
    theo = {b.rel: b for b in ds}
    return theo[dinh_danh.trong_danh_sach(rel, list(theo), 'bao_cao')]


def _ghi_so(nc, dv, ham):
    """Sửa sổ bàn giao: ham(dòng) → (dòng mới, kết quả). Máy: khóa theo địa bàn, file đang mở Excel → 423; kho: đọc–sửa–ghi kèm kiểm
    phiên bản (máy khác ghi xen thì làm lại), lỗi kho → 502. Sổ hỏng → 422. → kết quả."""
    import ban_giao
    if nc.tren_kho:
        from core import kho_ui
        from kho.loi import KhoLoi
        try:
            return kho_ui.sua_so_ban_giao(ham)
        except ValueError as e:
            raise LoiApi(422, LOI_NGHIEP_VU, str(e)) from None
        except KhoLoi as e:
            raise _loi_kho(e) from None
    with dv.khoa.giu(f'so_ban_giao:{dv.root}:{nc.dia_ban}', cau='Đang ghi sổ bàn giao ở tab khác — chờ xong rồi bấm lại.'):
        p = ban_giao.duong_dan(nc.dd)
        try:
            dong = ban_giao.doc(p)
            moi, kq = ham(dong)
            if moi != dong:
                ban_giao._ghi(p, moi)
            return kq
        except PermissionError:
            raise LoiApi(423, FILE_DANG_MO, 'Sổ bàn giao (ban_giao/so_ban_giao.xlsx) đang mở trong Excel — đóng file rồi bấm lại.') from None
        except ValueError as e:
            raise LoiApi(422, LOI_NGHIEP_VU, str(e)) from None


@router.post('/ban-giao')
def danh_dau_ban_giao(body: BanGiao, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Đánh dấu một báo cáo đã bàn giao (ngày, ghi chú): mọi hồ sơ của nó vào sổ — lần xuất Bước 5 sau không có lại. Báo cáo đã đánh
    dấu thì thay ngày / ghi chú. Báo cáo không có hồ sơ nào → 422. Máy và kho Drive."""
    import ban_giao
    from kho.loi import KhoLoi
    b = _bao_cao_co(nc, body.bao_cao)
    try:
        hs = ban_giao.ho_so_cua_bao_cao(b.xlsx, b.kiem)
    except KhoLoi as e:
        raise _loi_kho(e) from None
    phan = b.rel.split('/')
    if len(phan) == 4 and phan[0] == 'dot':                # báo cáo của một phiên: hồ sơ thiếu phiên (báo cáo cũ không có file kiểm) lấy theo thư mục
        for h in hs.values():
            h['phien'] = h.get('phien') or phan[1]
    if not hs:
        raise LoiApi(422, LOI_NGHIEP_VU, f'Báo cáo {b.ten} không có hồ sơ nào trong BIEU 01 — không có gì để đánh dấu.', truong='bao_cao')
    n = _ghi_so(nc, dv, lambda dong: ban_giao.them_bao_cao(dong, b.rel, hs, body.ngay or date.today(), body.ghi_chu))
    return {'bao_cao': b.rel, 'so_ho_so': n}


class BoBanGiao(BaseModel):
    bao_cao: str


@router.post('/bo-ban-giao')
def bo_ban_giao(body: BoBanGiao, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Bỏ đánh dấu bàn giao của một báo cáo (bấm nhầm): xóa các dòng của nó khỏi sổ — hồ sơ lại được xuất ở lần sau."""
    import ban_giao
    b = _bao_cao_co(nc, body.bao_cao)
    return {'bao_cao': b.rel, 'so_ho_so': _ghi_so(nc, dv, lambda dong: ban_giao.bo_khoi(dong, b.rel))}


@router.get('/ket-noi-ocr')
def ket_noi_ocr(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Máy này gọi được model OCR không (nhớ 30 s — 03 D.28) — gọi riêng, không chặn lần vẽ trang."""
    return CB.ket_noi_ocr()


def _khoa_don_vi(don_vi, dv):
    """Bước 0 / 4 có --don-vi trùng đơn vị này đang chạy (cả khi bọc bộ chạy kho, cả do trang Tiếp nhận khởi chạy) → 423 (03 D.4)."""
    s = dict(dv.viec.runner.status(), running=dv.viec.dang_chay())
    dang = commands.don_vi_cua_viec(s)
    if dang and config.chuan_tdp(dang) == config.chuan_tdp(don_vi):
        so = (commands.viec_thuoc(s) or (None, 4))[1]
        raise LoiApi(423, DANG_CHAY_VIEC, f'Bước {so} đang chạy cho đơn vị {don_vi} — chờ xong rồi mới tải thêm: script đã liệt kê hồ sơ, '
                     'file tải vào giữa chừng không được tính.')


def ket_qua_tai_len(kq, tt):
    """Kết quả một lần tải (ui/trang/chay_buoc._ket_qua_tai_len_ho_so): PDF ghép từ ảnh, file đã nhận theo hồ sơ (thư mục <Mã>), hồ sơ vừa
    nhận file mà đã OCR từ trước (trừ hồ sơ chưa OCR xong — 03 D.51), file bị bỏ kèm lý do. Danh sách đủ — trang tự cắt ≤ 30 / ≤ 10."""
    from ocr import ingest
    ghep = [{'ten': t, 'ghi_chu': g} for t, d, g in kq if d and g.startswith(ingest.GHI_CHU_GHEP)]
    nhan = [str(d) for _, d, g in kq if d and not g.startswith(ingest.GHI_CHU_GHEP)]
    bo = [{'ten': t, 'ly_do': g} for t, d, g in kq if not d]
    hs = sorted({Path(d.replace('\\', '/')).parent.name for d in nhan}, key=str.casefold)
    da = {config.khoa_ma_ho_so(m) for m in (tt or {}).get('da_ocr') or {} if m not in ((tt or {}).get('chua_xong') or {})}
    return {'ghep': ghep, 'so_file': len(nhan), 'ho_so': hs, 'da_ocr_tu_truoc': [h for h in hs if config.khoa_ma_ho_so(h) in da], 'bo': bo}


@router.post('/tai-len-ho-so')
def tai_len_ho_so(tep: list[UploadFile] = File(...), duong_dan: list[str] = Form([]), nc: NC = Depends(nc_ghi()),
                  dv: DichVu = Depends(dich_vu)):
    """📎 Chọn File / Chọn Thư mục: hồ sơ quét → dau_vao/ho_so_quet/<đơn vị>/<Mã>/ (máy: ingest.luu_tai_len, ghép ảnh; kho:
    kho_ui.tai_len_ho_so, chỉ PDF / ZIP). Ngữ cảnh (địa bàn + thôn) lệch → 409, không ghi (03 D.2–D.3); Bước 0 / 4 của đơn vị đang chạy →
    423 (D.4); không đè (D.5–D.9); kho ≥ 95 % → 507 (D.10)."""
    don_vi = _don_vi()
    if CB.ca_xa():
        raise LoiApi(422, 'ca_xa', 'Chọn một thôn ở ô Địa bàn làm việc đầu trang rồi tải hồ sơ của thôn đó.', truong='don_vi')
    ok, bo = tai_len.nhan(tep, duong_dan, None)        # loại file: ingest tự lọc (máy: PDF / ảnh / ZIP; kho: PDF / ZIP — 03 A.1)
    from kho.loi import KhoLoi
    with dv.khoa.giu(CB.khoa_tai_len(dv, nc.dia_ban, don_vi),
                     cau='Đang tải hồ sơ của đơn vị này ở tab khác, hoặc vừa bấm ▶ Chạy Bước 4 — chờ xong rồi tải lại.'):
        _khoa_don_vi(don_vi, dv)                                       # kiểm ngay trước khi ghi
        kq = []
        if ok:
            try:
                if nc.tren_kho:
                    from core import kho_ui
                    kq = kho_ui.tai_len_ho_so(don_vi, [(t.ten, t.doc()) for t in ok])
                else:
                    from ocr import ingest
                    kq = ingest.luu_tai_len(tai_len.cap_lazy(ok), config.thu_muc_nguon_ocr(don_vi))
            except (KhoLoi, ValueError, OSError) as e:
                raise tai_len.loi_luu(e, nc.tren_kho) from None
    lk = CB.LoiKho(nc)
    tt = CB.tinh_trang_dv(don_vi, lk)
    return {'don_vi': don_vi, **ket_qua_tai_len(list(kq) + [(t, None, ly) for t, ly in bo], tt), 'loi_kho': lk.lay()}
