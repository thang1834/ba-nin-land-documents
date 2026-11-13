"""Trang Rà soát OCR trên giao diện mới — phần bảng (05-ra-soat-so-theo-doi.md, phần Rà soát + "Bổ sung sau soát"; file Streamlit tương ứng:
ui/views/3_ra_soat_ocr.py, logic thuần ở ui/core/ra_soat.py, lõi scripts/ocr/review.py). Ảnh trang: ra_soat_ocr_anh.py.

Mô hình chống ghi đè:
- `phien_ban` của bảng: máy `mtime_ns:cỡ` của file; kho `<phiên bản Drive>:<lần ghi của máy chủ này>`. Máy chủ giữ ẢNH CHỤP bảng theo
  `phien_ban` (DichVu.nho, tối đa 2 bản — D.133) — đó là "dòng lúc mở form" (B3): trình duyệt chỉ gửi ID dòng + giá trị thô của form,
  máy chủ tự đổi kiểu (ô lịch, ô ngày sinh, diện tích, giới tính, loại đất, C của dòng đơn) và tự tính thay đổi so với ảnh chụp.
- Máy: khóa mức cả file (10-tong-hop T16) — `phien_ban` khác file hiện tại → 409, update_review kiểm lại mtime trong khóa ghi.
- Kho: so từng ô với ảnh chụp (`_goc` của lớp bảng), ghi hai pha (ô trước, sạch mới ghi trạng thái), bảng còn đúng chỗ trước khi ghi.
  Mỗi lần ghi xong ảnh chụp cũ bị bỏ: yêu cầu mang `phien_ban` cũ (bấm ＋ hai lần, tab khác) → 409, không thêm dòng thứ hai (B17).
- Rào: đang chạy việc có mã phiên trong tham số → 423; khóa theo phiên (thao tác không lũy đẳng đi lần lượt); xóa chỉ theo ID tường minh,
  lý do không xóa kiểm ở máy chủ trên bảng vừa đọc (B2, 10-tong-hop T17); ID dòng mới của ＋ đọc lại từ bảng sau khi ghi (T18).
"""

import re
import unicodedata
from datetime import date, datetime

import config
from core import commands, huong_dan, paths, ra_soat, so_nen, thong_bao
from fastapi import APIRouter, Depends
from ocr import review
from pydantic import BaseModel

from api import dinh_danh, nho_dem
from api.dich_vu import DichVu, dich_vu
from api.loi import DANG_CHAY_VIEC, DU_LIEU_DOI, DU_LIEU_SAI, FILE_DANG_MO, LOI_KHO, LOI_NGHIEP_VU, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/ra-soat', tags=['ra-soat'])

NHO_PHIEN_KHO_GIAY = 60
NHO_KET_NOI_GIAY = 1800
CHO_KHOA = 30
COT_FORM = [c for c, _ in review.DATA_COLUMNS if not c.startswith('_')]
TEN_COT = dict(review.DATA_COLUMNS)

CAU_BAN = 'Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.'
CAU_BANG_DOI = 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.'
CAU_BANG_DOI_KHO = 'Bảng đã đổi sau khi nạp (vừa lưu ở tab khác?) — bấm ↻ Đọc lại (thay đổi vẫn còn trên form).'
CAU_CHUA_CO_BANG = ('Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà '
                    'soát" ở trang Chạy bước OCR.')
CAU_BANG_TRONG = ('Bảng rà soát trống — Bước 4 không ghi dòng nào cho phiên này; xem log Bước 4 (trang Chạy bước OCR → khối Log, hoặc '
                  'file trong data/_he_thong/log_giao_dien/).')


def cau_loi_kho(e, cai='kho Drive'):
    return (f'Không đọc được {cai}: {thong_bao.cau_loi(e)} — kiểm mạng rồi bấm ↻ Đọc lại hoặc tải lại trang (F5); hết hạn đăng nhập thì '
            'bấm "Đăng nhập lại" ở thanh bên.')


def _chu(v):
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else '' if v is None else str(v)


# ------------------------------------------------------------------------------------------------ kết nối, phiên, bảng
def ket_noi_kho(dv):
    """(Kho, Bang) của Gmail đang đăng nhập — nhớ theo mốc đăng nhập (đổi Gmail → kết nối mới; nhớ đệm không vượt quyền — B12)."""
    import time

    from core import kho_ui
    khoa = ('rs_ket_noi', kho_ui.moc_dang_nhap())
    luc, kn = nho_dem.lay(dv, khoa, (0.0, None))
    if kn is None or time.monotonic() - luc > NHO_KET_NOI_GIAY:
        kn = ra_soat.ket_noi_kho()
        nho_dem.dat(dv, khoa, (time.monotonic(), kn), bo_tien_to=('rs_ket_noi',))
    return kn


def ds_phien(dv, nc):
    """[(mã phiên, xong, [bảng: Path | TepKho mới nhất trước])] — máy: mọi phiên đã có OCR (thư mục mới sửa trước); kho: phiên đã có
    bảng (nhớ 60 giây theo Gmail đăng nhập)."""
    if nc.tren_kho:
        import time

        from core import kho_ui
        from kho.loi import KhoLoi
        khoa = ('rs_phien_kho', str(dv.root), nc.dia_ban, kho_ui.moc_dang_nhap())
        luc, ds = nho_dem.lay(dv, khoa, (0.0, None))
        if ds is None or time.monotonic() - luc > NHO_PHIEN_KHO_GIAY:
            try:
                k, _ = ket_noi_kho(dv)
                ds = ra_soat.phien_kho(k, nc.dia_ban)
            except KhoLoi as e:
                raise LoiApi(502, LOI_KHO, cau_loi_kho(e)) from None
            nho_dem.dat(dv, khoa, (time.monotonic(), ds), bo_tien_to=('rs_phien_kho',))
        return [(m, True, list(b)) for m, b in ds]
    return [(m, xong, None) for m, xong in paths.list_batches()]


def bo_nho_phien_kho(dv):
    nho_dem.bo(dv, ('rs_phien_kho',))


def cac_bang(nc, phien, bang_kho):
    """Bảng rà soát của phiên, mới nhất trước: máy Path (ra_soat*.xlsx), kho TepKho."""
    if bang_kho is not None:
        return bang_kho
    d = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['DOT']
    return sorted(d.glob('ra_soat*.xlsx'), key=lambda p: p.stat().st_mtime, reverse=True) if d.is_dir() else []


def chon_bang(dv, nc, phien, bang):
    """Kiểm phiên + tên bảng theo danh sách máy chủ tự liệt kê (B11, quy-uoc 3.1.5) → (mã phiên, bảng, tên bảng)."""
    ds = ds_phien(dv, nc)
    phien = dinh_danh.ma_phien(phien, danh_sach=[m for m, _, _ in ds])
    bangs = cac_bang(nc, phien, next(b for m, _, b in ds if m == phien))
    if not bangs:
        raise LoiApi(404, 'chua_co_bang', CAU_CHUA_CO_BANG)
    ten = dinh_danh.trong_danh_sach(bang or ra_soat.ten_bang(bangs[0]), [ra_soat.ten_bang(b) for b in bangs], 'bang')
    return phien, next(b for b in bangs if ra_soat.ten_bang(b) == ten), ten


def _khoa_bang(dv, nc, phien, ten):
    return (str(dv.root), nc.dia_ban, phien, ten)


def _the_he(dv, kb):
    return nho_dem.lay(dv, ('rs_the_he', *kb), 0)


def _tang_the_he(dv, kb):
    with nho_dem.khoa(dv):
        dv.nho[('rs_the_he', *kb)] = dv.nho.get(('rs_the_he', *kb), 0) + 1


def phien_ban_bang(dv, nc, phien, h, ten):
    """Phiên bản bảng đang có (chuỗi mờ) + stat (máy) để kiểm lại trong khóa ghi."""
    if nc.tren_kho:
        return f'{h.phien_ban}:{_the_he(dv, _khoa_bang(dv, nc, phien, ten))}', None
    st = h.stat()
    return f'{st.st_mtime_ns}:{st.st_size}', st


SO_BANG_NHO = 4                  # ảnh chụp: mỗi bảng (phiên + tên) MỘT bản mới nhất; cả máy chủ giữ tối đa ngần này bảng (D.133)


def _doc_that(dv, nc, h):
    if nc.tren_kho:
        from kho.bang import BangRef
        from kho.loi import KhoLoi
        try:
            _, b = ket_noi_kho(dv)
            return ra_soat.xep_dong(review.doc_ra_soat_sheets(b, BangRef(h.id, review.SHEET), full=True))
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, cau_loi_kho(e)) from None
    try:
        return review.read_review(h, full=True)
    except SystemExit as e:                         # bảng cụt / thiếu sheet / thiếu cột: câu của read_review (B26), không traceback
        raise LoiApi(422, LOI_NGHIEP_VU, thong_bao.cau_loi(e)) from None


def doc_bang(dv, nc, phien, h, ten, phien_ban=None, chi_doc=False):
    """(phien_ban, dòng). phien_ban=None: bản hiện tại (đọc nếu chưa có ảnh chụp). phien_ban cho trước (lệnh ghi): ảnh chụp của đúng bản
    đó, hoặc None khi đã bỏ — kho KHÔNG đọc lại dưới phien_ban cũ (nội dung Sheet lúc này có thể mới hơn form của trình duyệt: dùng làm
    kỳ vọng là đè ô người khác vừa sửa); máy đọc lại được khi file chưa đổi (cùng mtime + cỡ = cùng nội dung).
    chi_doc=True (ảnh trang, tải trước, kiểm thứ tự rào): có ảnh chụp thì dùng, không thì đọc bảng mà KHÔNG lưu ảnh chụp / tăng thế hệ —
    yêu cầu đọc phụ không bao giờ làm mất phien_ban của form đang mở (soát PR #148)."""
    kb = _khoa_bang(dv, nc, phien, ten)
    if phien_ban is not None:
        rows = nho_dem.lay(dv, ('rs_bang', *kb, phien_ban))
        if rows is not None:
            return phien_ban, rows
        if nc.tren_kho or phien_ban != phien_ban_bang(dv, nc, phien, h, ten)[0]:
            return phien_ban, None
    pb, _ = phien_ban_bang(dv, nc, phien, h, ten)
    rows = nho_dem.lay(dv, ('rs_bang', *kb, pb))
    if rows is not None:
        return pb, rows
    if chi_doc:
        return pb, _doc_that(dv, nc, h)
    if nc.tren_kho:                                   # đọc mới → thế hệ mới: form mở trên lần đọc trước (đã bỏ) không ghi được nữa
        _tang_the_he(dv, kb)
        pb, _ = phien_ban_bang(dv, nc, phien, h, ten)
    rows = _doc_that(dv, nc, h)
    with nho_dem.khoa(dv):
        cu = [k for k in dv.nho if isinstance(k, tuple) and k[:1] == ('rs_bang',)]
        bo = [k for k in cu if k[1:5] == kb]
        khac = [k for k in cu if k[1:5] != kb]
        for k in bo + khac[:max(0, len(khac) - (SO_BANG_NHO - 1))]:
            dv.nho.pop(k, None)
        dv.nho[('rs_bang', *kb, pb)] = rows
    return pb, rows


def bo_anh_chup(dv, nc, phien, ten, the_he_moi=True):
    """Sau mỗi lần ghi: bỏ mọi ảnh chụp của bảng; kho tăng 'thế hệ' để phien_ban cũ không còn khớp."""
    kb = _khoa_bang(dv, nc, phien, ten)
    nho_dem.bo(dv, ('rs_bang', *kb))
    if the_he_moi:
        _tang_the_he(dv, kb)


def ban_tren_phien(dv, phien):
    """Runner đang chạy việc ghi vào phiên: mã phiên trong tham số (Bước 4/5 --dot) hoặc Bước 4 OCR theo đơn vị suy ra đúng phiên
    (commands.viec_tren_phien — PR #135 sửa lỗ --don-vi, 10-tong-hop T14)."""
    try:
        return commands.viec_tren_phien(dv.viec.runner.status(), phien)
    except Exception:                                  # noqa: BLE001 — runner hỏng không chặn nhầm cũng không vỡ trang
        return False


def so_nen_bat(nc):
    """Ghi sổ theo dõi nền: chỉ máy và địa bàn đã có sổ (tính theo từng yêu cầu — B28)."""
    return not nc.tren_kho and bool(nc.dd.get('THEO_DOI_PATH')) and nc.dd['THEO_DOI_PATH'].exists()


def cau_so_nen(nc, phien):
    if not so_nen_bat(nc):
        return None
    return so_nen.cau_trang_thai(so_nen.bo().trang_thai(phien), so_nen.doc_tom_tat(phien))


# ------------------------------------------------------------------------------------------------ dữ liệu cho trình duyệt
def _o_ngay_D(v):
    """(giá trị ô lịch 'yyyy-mm-dd' | '', tooltip) cho ô D. Ngày ngoài 1800–2100, năm trơn, chữ không đọc được → lịch trống + tooltip."""
    ngay, nam, chu = ra_soat.ngay_cho_lich(v)
    if ngay is not None:
        return ngay.isoformat(), None
    cu = nam or chu
    return '', (f'Giá trị cũ không đọc được thành ngày: "{cu}" — chọn ngày đúng' if cu else None)


def dong_json(r, cung_ho_so):
    """Một dòng bảng → JSON cho form (giá trị đã ở dạng ô hiển thị) + mức cảnh báo, loại dòng, lý do không xóa."""
    o = {'_id': r['_id'], '_ma_ho_so': r['_ma_ho_so'], '_trang_thai': r['_trang_thai'], '_ghi_chu_kiem': r.get('_ghi_chu_kiem') or '',
         '_phan_loai': r.get('_phan_loai') or '', '_issues': [x for x in str(r.get('_issues') or '').split(' | ') if x],
         '_yellow': sorted(r.get('_yellow') or ()), 'muc': ra_soat.muc_canh_bao(r), 'la_dong_don': bool(ra_soat.la_dong_don(r)),
         'ly_do_khong_xoa': ra_soat.ly_do_khong_xoa(cung_ho_so, r) or ''}
    for c in COT_FORM:
        v = r.get(c, '')
        if c == 'D':
            o[c], goi_y = _o_ngay_D(v)
            if goi_y:
                o['_goi_y_D'] = goi_y
        else:
            o[c] = ra_soat.gia_tri_widget(c, v)
    return o


@router.get('/phien')
def phien(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Danh sách phiên + bảng của mỗi phiên (mới nhất trước). Không có phiên → `cau` đúng một trong ba câu (máy / kho / bản chỉ Rà soát)."""
    ds = ds_phien(dv, nc)
    out = [{'ma': m, 'xong': bool(x), 'bang': [ra_soat.ten_bang(b) for b in cac_bang(nc, m, bk)]} for m, x, bk in ds]
    cau = ''
    if not out:
        cau = (f'Chưa có phiên nào ở `{nc.dd["DOT_DIR"]}` — chép thư mục phiên (`dot/<mã phiên>/` của máy chạy Bước 4) vào đây rồi tải '
               'lại trang (F5).' if config.CHI_RA_SOAT else
               'Chưa có phiên Bước 4 nào' + (' có bảng rà soát trên kho' if nc.tren_kho else '') + '. Chạy Bước 4 ở trang Chạy bước OCR.')
    # nút ?: bảng phím tắt; cách làm ở trang Hỏi đáp (nhóm Trang Rà soát OCR) — bản chỉ Rà soát không có trang đó nên ghép nhóm ấy vào đây
    hd = ra_soat.HUONG_DAN_NGAN
    if config.CHI_RA_SOAT:
        hd = huong_dan.hoi_dap_nhom_markdown(huong_dan.NHOM_RA_SOAT) + '\n\n' + hd
    return {'che_do': 'drive' if nc.tren_kho else 'local', 'phien': out, 'cau': cau, 'chi_ra_soat': bool(config.CHI_RA_SOAT),
            'huong_dan': hd}


@router.get('/bang')
def bang(phien: str, bang: str = '', nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Đọc bảng: dòng (dạng ô form), thống kê, gợi ý ô chọn, khối hồ sơ đã làm (máy), câu ghi sổ nền (máy, có sổ)."""
    ma_phien, h, ten = chon_bang(dv, nc, phien, bang)
    pb, rows = doc_bang(dv, nc, ma_phien, h, ten)
    theo_ma = {}
    for r in rows:
        theo_ma.setdefault(r['_ma_ho_so'], []).append(r)
    n = len(rows)
    da = sum(r['_trang_thai'] == review.STATUS_DA for r in rows)
    loai = sum(r['_trang_thai'] == review.STATUS_LOAI for r in rows)
    out = {'phien': ma_phien, 'bang': ten, 'phien_ban': pb, 'che_do': 'drive' if nc.tren_kho else 'local',
           'dong': [dong_json(r, theo_ma[r['_ma_ho_so']]) for r in rows], 'cau_trong': '' if rows else CAU_BANG_TRONG,
           'thong_ke': {'tong': n, 'da': da, 'loai': loai, 'chua': n - da - loai},
           'goi_y': {'loai_dat': ra_soat.lua_chon_loai_dat('', ra_soat.ma_loai_dat_mau(), ra_soat.dem_loai_dat(rows)),
                     'dia_chi': ra_soat.lua_chon_dia_chi(rows), 'co_dinh': ra_soat.LUA_CHON_CO_DINH},
           'so_nen': cau_so_nen(nc, ma_phien), 'da_lam': None, 'ten_cot': {c: TEN_COT[c] for c in COT_FORM},
           'bo_cuc': {'thuong': [[list(c), list(w)] for c, w in ra_soat.hang_form(False)],
                      'don': [[list(c), list(w)] for c, w in ra_soat.hang_form(True)]}}
    if not nc.tren_kho and rows:
        dl = ra_soat.da_lam_cua_phien(rows)
        out['da_lam'] = {'ten': dl['ten'], 'canh_bao': dl['canh_bao'], 'ma': [[m, d] for m, d in sorted(dl['ma'].items())],
                         'to_thua': [list(x) for x in dl['to_thua']]}
    return out


# ------------------------------------------------------------------------------------------------ lưu / thêm dòng chép
class Luu(BaseModel):
    phien: str
    bang: str
    phien_ban: str
    id: str
    form: dict[str, str] = {}
    trang_thai: str
    ghi_chu: str = ''


def _nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def _gia_tri_D(s, goc):
    """Ô lịch D: '' hoặc 'yyyy-mm-dd' (ô date của trình duyệt). Trống: giá trị cũ là năm trơn / chữ → giữ; là ngày trong 1800–2100 →
    xóa (người kiểm xóa); là ngày ngoài khoảng (lịch không hiện được) → giữ (A1 — bản Streamlit xóa ở mọi lần Lưu)."""
    s = _nfc(s)
    if not s:
        if isinstance(goc, date) and not (ra_soat.NGAY_MIN <= goc <= ra_soat.NGAY_MAX):
            return goc
        return ra_soat.ngay_tu_lich(None, ra_soat.ngay_cho_lich(goc))
    try:
        d = date.fromisoformat(s)
    except ValueError:
        raise dinh_danh.sai('form.D', f'"{s}" không phải ngày (yyyy-mm-dd)') from None
    if not (ra_soat.NGAY_MIN <= d <= ra_soat.NGAY_MAX):
        raise dinh_danh.sai('form.D', 'Ngày phải trong khoảng năm 1800–2100.')
    return d


def gia_tri_form(form, goc, la_don):
    """Giá trị thô của form → giá trị ghi bảng (05 mục 9 "Đổi giá trị form"). → (vals, lỗi diện tích). Cột không thuộc form của loại
    dòng → 422 (B1); dòng đơn: C do máy chủ tính, bỏ C trình duyệt gửi."""
    cot_form = [c for hang, _ in ra_soat.hang_form(la_don) for c in hang]
    la = [c for c in form if c not in cot_form]
    if la:
        raise dinh_danh.sai('form', f'Cột không có trên form của dòng này: {", ".join(sorted(la))[:80]}')
    vals, loi_so = {}, []
    for c, s in form.items():
        g = goc.get(c)
        if c == 'C' and la_don:
            continue
        if c == 'D':
            vals[c] = _gia_tri_D(s, g)
        elif c == ra_soat.COT_NGAY_SINH:
            vals[c] = ra_soat.ngay_sinh_tu_o(s, g)
        elif c in review.NUM_COLS:
            try:
                vals[c] = ra_soat.dien_tich_tu_o(s, g)
            except ValueError as e:
                loi_so.append(f'{c}: {e}')
        elif c == ra_soat.COT_GIOI_TINH:
            v = _nfc(s)
            if v == _nfc(g):                                 # giá trị đang có gửi lại nguyên (kể cả giá trị lạ) → không đổi
                v = ''
            if v and v not in ra_soat.GIOI_TINH:
                raise dinh_danh.sai('form.K', 'Giới tính phải là Nam hoặc Nữ (để trống = giữ nguyên).')
            vals[c] = v if v else g                         # chưa chọn → giữ nguyên giá trị cũ, kể cả giá trị lạ (D.14)
        elif c in ra_soat.COT_LOAI_DAT:
            vals[c] = ra_soat.chuan_loai_dat(s)
        else:
            vals[c] = _nfc(s)
    if la_don and not loi_so:
        vals['C'] = ra_soat.c_dong_don(vals, goc)
    return vals, sorted(loi_so)


def _dong_theo_id(rows, _id):
    for r in rows:
        if r['_id'] == _id:
            return r
    return None


def _luu(than: Luu, nc, dv, them):
    ma_phien, h, ten = chon_bang(dv, nc, than.phien, than.bang)
    if than.trang_thai not in review.STATUSES:
        raise dinh_danh.sai('trang_thai', f'Trạng thái phải là một trong {", ".join(review.STATUSES)}.')
    hien, st = phien_ban_bang(dv, nc, ma_phien, h, ten)
    _, rows = doc_bang(dv, nc, ma_phien, h, ten, than.phien_ban)
    mat_anh_chup = rows is None
    if mat_anh_chup:                                  # chỉ để kiểm ô / báo đúng thứ tự rào (D.56) — không ghi dựa trên bản này
        _, rows = doc_bang(dv, nc, ma_phien, h, ten, chi_doc=True)
    goc = _dong_theo_id(rows, than.id)
    if goc is None:
        raise LoiApi(409, DU_LIEU_DOI, f'Không lưu được: Không có dòng ID "{than.id}" trong {ten} — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn '
                     'còn trên form).')
    la_don = bool(ra_soat.la_dong_don(goc))
    vals, loi_so = gia_tri_form(than.form, goc, la_don)
    # rào đúng thứ tự (D.56): ô diện tích sai → không đổi gì → bảng đã đổi → việc đang chạy
    if loi_so:
        raise LoiApi(422, DU_LIEU_SAI, 'Chưa lưu — ô diện tích sai: ' + '; '.join(loi_so) + '. Sửa lại rồi Lưu (các ô đã gõ còn trên form).',
                     truong='form')
    changes = ra_soat.tinh_thay_doi(goc, vals, than.trang_thai, _nfc(than.ghi_chu))
    if not changes and not them:
        return {'khong_doi': True, 'thong_bao': 'Không có gì thay đổi.', 'xung_dot': [], 'canh_bao': [], 'id_moi': None,
                'so_nen': cau_so_nen(nc, ma_phien), 'da_hen_so_nen': False}
    if not nc.tren_kho and than.phien_ban != hien:
        raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI)
    if nc.tren_kho and mat_anh_chup:
        raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI_KHO)
    if ban_tren_phien(dv, ma_phien):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BAN)
    moi = [ra_soat.dong_chep({**goc, **vals}, rows)] if them else []
    with dv.khoa.giu(f'ra_soat:{dv.root}:{nc.dia_ban}:{ma_phien}', cho=CHO_KHOA,
                     cau='Đang lưu bảng này ở tab khác — chờ vài giây rồi bấm Lưu lại (thay đổi vẫn còn trên form).'):
        if nc.tren_kho:
            # kiểm lại TRONG khóa: tab khác vừa ghi bảng này (＋ hai tab cùng lúc) đã bỏ ảnh chụp → không ghi lần hai (soát PR #148)
            if nho_dem.lay(dv, ('rs_bang', *_khoa_bang(dv, nc, ma_phien, ten), than.phien_ban)) is None:
                raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI_KHO)
            xung_dot, canh_bao = _ghi_kho(dv, nc, ma_phien, h, ten, goc, changes, moi)
        else:
            _ghi_may(nc, ma_phien, h, goc, changes, moi, st)
            xung_dot, canh_bao = [], []
        bo_anh_chup(dv, nc, ma_phien, ten)
        id_moi = None
        if them:
            _, sau = doc_bang(dv, nc, ma_phien, h, ten)
            truoc = {r['_id'] for r in rows}
            moi_ds = [r['_id'] for r in sau if r['_id'] not in truoc and r['_ma_ho_so'] == goc['_ma_ho_so']]
            cung = [i for i in moi_ds if (_dong_theo_id(sau, i) or {}).get('_ghi_chu_kiem') == f'Chép từ dòng {goc["_id"]}']
            id_moi = max(cung or moi_ds, key=lambda i: int(m[1]) if (m := re.search(r'#tay(\d+)$', i)) else -1, default=None)
    da_hen = False
    if so_nen_bat(nc) and than.trang_thai != review.STATUS_CHUA:          # hẹn ghi sổ nền (D.44–45); Bước 4/5 chạy trên phiên → hoãn
        so_nen.bo().hen(ma_phien, h, ban=lambda p=ma_phien: ban_tren_phien(dv, p))
        da_hen = True
    tb = f'Đã lưu {than.id}' + (' (có ô không lưu — xem cảnh báo)' if xung_dot else '') \
        + (f' — C thành {changes["C"] or "(trống: thiếu tờ / thửa)"}' if la_don and 'C' in changes else '')
    if them:
        tb = (f'Đã thêm dòng {id_moi} (chép đủ các ô của {than.id}' + (', ô đã sửa của dòng này cũng đã lưu' if changes else '')
              + ') — sửa rồi Lưu' + (' (có ô không lưu ở dòng gốc — xem cảnh báo)' if xung_dot else ''))
    return {'khong_doi': False, 'thong_bao': tb, 'xung_dot': xung_dot, 'canh_bao': canh_bao, 'id_moi': id_moi,
            'so_nen': cau_so_nen(nc, ma_phien), 'da_hen_so_nen': da_hen}


def _ghi_may(nc, ma_phien, h, goc, changes, moi, st):
    try:
        review.update_review(h, {goc['_id']: changes} if changes else {}, new_rows=moi,
                             backup_dir=config.thu_muc_dot(ma_phien, dot_dir=nc.dd['DOT_DIR'])['RA_SOAT_BACKUP'], mtime=st.st_mtime)
    except review.BangDaDoi:
        raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI) from None
    except PermissionError:
        raise LoiApi(423, FILE_DANG_MO, 'Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên form).') \
            from None
    except (ValueError, KeyError) as e:                   # dòng không còn trong bảng (KeyError của update_review): câu gốc (A3)
        raise LoiApi(409 if isinstance(e, KeyError) else 422, DU_LIEU_DOI if isinstance(e, KeyError) else DU_LIEU_SAI,
                     f'Không lưu được: {e.args[0] if e.args else e} — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn còn trên form).') from None
    except OSError as e:
        raise LoiApi(500, 'loi_ghi', f'Không ghi được bảng: {thong_bao.cau_loi(e)} — thay đổi vẫn còn trên form, bấm Lưu lại.') from None


def bang_con_cho(dv, nc, ma_phien, h, ten):
    """Kho, ngay trước khi ghi theo ID: bảng còn ở dot/<phiên>/ với đúng ID (máy khác chạy lại Bước 4 dời bảng cũ vào _cu_…)."""
    k, _ = ket_noi_kho(dv)
    t = k.thong_tin(h.duong_dan)
    if t is None or t.id != h.id:
        bo_nho_phien_kho(dv)
        raise LoiApi(409, DU_LIEU_DOI, f'Không lưu được lên kho: bảng {ten} không còn ở phiên {ma_phien} (máy khác vừa chạy lại Bước 4, '
                     'bảng cũ đã dời vào _cu_…) — chưa ghi gì; bấm ↻ Đọc lại để mở bảng hiện tại (thay đổi vẫn còn trên form)')


def _xd_json(x):
    return {k: (_chu(v) if k in ('moi', 'hien_tai') else v) for k, v in x.items()}


def _ghi_kho(dv, nc, ma_phien, h, ten, goc, changes, moi):
    """Hai pha (05 mục 9 "Ghi", kho): ô dữ liệu + ghi chú trước; có ô trùng → KHÔNG ghi trạng thái; sạch → ghi trạng thái. Dòng chép
    thêm sau cùng. Lỗi kho giữa chừng → phản hồi nêu phần đã ghi (B5); dòng không còn trên Sheet → lỗi, không "Đã lưu" (B4)."""
    from kho.bang import BangRef
    from kho.loi import KhoLoi
    _, b = ket_noi_kho(dv)
    bang_con_cho(dv, nc, ma_phien, h, ten)
    ref, goc_kho, _id = BangRef(h.id, review.SHEET), {goc['_id']: goc}, goc['_id']
    tach = '_trang_thai' in changes and len(changes) > 1
    sua = {c: v for c, v in changes.items() if not (tach and c == '_trang_thai')}
    xung_dot, canh_bao, da_ghi = [], [], []
    try:
        if sua:
            kq, _ = review.sua_ra_soat_sheets(b, ref, {_id: sua}, goc_kho)
            if kq.khong_co:
                raise LoiApi(409, DU_LIEU_DOI, f'Không lưu được lên kho: dòng {_id} không còn trên Sheet (ai đó vừa xóa?) — bấm ↻ Đọc lại '
                             '(thay đổi vẫn còn trên form)')
            xung_dot += kq.xung_dot
            canh_bao += kq.canh_bao
            da_ghi.append('ô dữ liệu')
        if tach and xung_dot:
            xung_dot.append({'khoa': _id, 'cot': 'Trạng thái rà soát', 'ly_do': 'chưa đổi vì có ô cùng dòng bị trùng',
                             'moi': changes['_trang_thai']})
        elif tach:
            kq2, _ = review.sua_ra_soat_sheets(b, ref, {_id: {'_trang_thai': changes['_trang_thai']}}, goc_kho)
            xung_dot += kq2.xung_dot
            canh_bao += kq2.canh_bao
            da_ghi.append('trạng thái')
        if moi:
            kq3, _ = review.sua_ra_soat_sheets(b, ref, {}, {}, new_rows=moi)
            canh_bao += kq3.canh_bao
    except KhoLoi as e:
        if not da_ghi:
            raise LoiApi(502, LOI_KHO, f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (thay đổi vẫn còn trên form)') from None
        bo_anh_chup(dv, nc, ma_phien, ten)                       # phần đã ghi là thật: ảnh chụp mới, lần lưu lại không báo trùng ô mình
        raise LoiApi(502, LOI_KHO, f'Đã lưu {" và ".join(da_ghi)} của {_id} nhưng phần sau lỗi: {thong_bao.cau_loi(e)} — bấm ↻ Đọc lại '
                     'rồi lưu lại phần còn lại.', da_ghi=da_ghi) from None
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (thay đổi vẫn còn trên form)') from None
    return [_xd_json(x) for x in xung_dot], [f'Lần lưu {_id} ({ten}, phiên {ma_phien}): {c}' for c in canh_bao]


@router.post('/luu')
def luu(than: Luu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """💾 Lưu / → Lưu và sang dòng kế (trình duyệt tự tính dòng kế TRƯỚC khi gửi; có xung đột thì ở lại)."""
    return _luu(than, nc, dv, them=False)


@router.post('/them-dong-chep')
def them_dong_chep(than: Luu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """＋ Thêm dòng chép: lưu ô đã sửa của dòng (nếu có) và thêm dòng mới chép mọi ô đang hiện trên form trong cùng lần ghi; `id_moi` =
    ID thật đọc lại từ bảng sau khi ghi (T18)."""
    return _luu(than, nc, dv, them=True)


# ------------------------------------------------------------------------------------------------ xóa dòng
class Xoa(BaseModel):
    phien: str
    bang: str
    id: str


@router.post('/xoa-dong')
def xoa_dong(than: Xoa, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """🗑 Xóa dòng này: theo ID tường minh (B2), lý do không xóa kiểm trên bảng vừa đọc (T17 — không đòi phien_ban lúc mở form)."""
    ma_phien, h, ten = chon_bang(dv, nc, than.phien, than.bang)
    if ban_tren_phien(dv, ma_phien):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BAN)
    with dv.khoa.giu(f'ra_soat:{dv.root}:{nc.dia_ban}:{ma_phien}', cho=CHO_KHOA,
                     cau='Đang ghi bảng này ở tab khác — chờ vài giây rồi bấm Xóa dòng này lại.'):
        _, st = phien_ban_bang(dv, nc, ma_phien, h, ten)
        bo_anh_chup(dv, nc, ma_phien, ten, the_he_moi=False)
        _, rows = doc_bang(dv, nc, ma_phien, h, ten)
        row = _dong_theo_id(rows, than.id)
        if row is None:
            raise LoiApi(409, DU_LIEU_DOI, f'Không xóa được dòng: Không có dòng ID "{than.id}" trong {ten} — bấm ↻ Đọc lại.')
        ly_do = ra_soat.ly_do_khong_xoa(rows, row)
        if ly_do:
            raise LoiApi(422, 'khong_duoc_xoa', ly_do)
        canh_bao = []
        if nc.tren_kho:
            from kho.bang import BangRef
            from kho.loi import KhoLoi
            bang_con_cho(dv, nc, ma_phien, h, ten)
            _, b = ket_noi_kho(dv)
            try:
                kq, _ = review.xoa_dong_ra_soat_sheets(b, BangRef(h.id, review.SHEET), than.id)
            except (KhoLoi, ValueError, KeyError) as e:
                raise LoiApi(502 if isinstance(e, KhoLoi) else 422, LOI_KHO if isinstance(e, KhoLoi) else DU_LIEU_SAI,
                             f'Không xóa được dòng: {e.args[0] if e.args else e}') from None
            canh_bao = [f'Lần xóa dòng {than.id} ({ten}, phiên {ma_phien}): {c}' for c in kq.canh_bao]
        else:
            try:
                review.xoa_dong_review(h, than.id, backup_dir=config.thu_muc_dot(ma_phien, dot_dir=nc.dd['DOT_DIR'])['RA_SOAT_BACKUP'],
                                       mtime=st.st_mtime)
            except review.BangDaDoi:
                raise LoiApi(409, DU_LIEU_DOI, 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại rồi xóa lại.') from None
            except PermissionError:
                raise LoiApi(423, FILE_DANG_MO, 'Không xóa được: bảng đang mở trong Excel. Đóng Excel rồi bấm Xóa dòng này lại.') from None
            except (ValueError, KeyError) as e:              # ID trùng nhiều dòng (không đoán dòng nào thừa — D.31): câu gốc
                raise LoiApi(422, DU_LIEU_SAI, f'Không xóa được dòng: {e.args[0] if e.args else e}') from None
            except OSError as e:
                raise LoiApi(500, 'loi_ghi', f'Không xóa được dòng: {thong_bao.cau_loi(e)}') from None
        bo_anh_chup(dv, nc, ma_phien, ten)
    return {'thong_bao': f'Đã xóa dòng {than.id}', 'canh_bao': canh_bao}


# ------------------------------------------------------------------------------------------------ đọc lại
class DocLai(BaseModel):
    phien: str = ''
    bang: str = ''


@router.post('/doc-lai')
def doc_lai(than: DocLai, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """↻ Đọc lại: bỏ ảnh chụp của ĐÚNG bảng đang mở (bảng khác / tab khác không mất phien_ban); kho: cả danh sách phiên, trang ảnh, JSON
    hồ sơ. Trình duyệt bỏ ô đang gõ và cảnh báo lớp bảng."""
    from api import anh_ho_so
    if than.phien:
        try:
            ma_phien, _, ten = chon_bang(dv, nc, than.phien, than.bang)
            bo_anh_chup(dv, nc, ma_phien, ten, the_he_moi=False)
        except LoiApi:                                 # phiên / bảng vừa mất: không còn ảnh chụp nào để bỏ
            pass
    if nc.tren_kho:
        bo_nho_phien_kho(dv)
        anh_ho_so.cua(dv).lam_moi_kho()
    else:
        anh_ho_so.cua(dv).ho_so_may.xoa()
    return {'da_doc_lai': True, 'luc': datetime.now().strftime('%H:%M:%S')}


# ------------------------------------------------------------------------------------------------ mở thư mục hồ sơ (máy)
class MoHoSo(BaseModel):
    phien: str
    ma: str


@router.post('/mo-ho-so')
def mo_ho_so(than: MoHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """📂 Mở thư mục hồ sơ đang rà soát — dot/<phiên>/ho_so/<Mã>/ (PDF GCN / GT + JSON máy đọc) — trong trình quản lý file của máy chạy
    máy chủ (chế độ máy). Phiên phải có trong danh sách phiên của địa bàn; mã có dấu gạch chéo, dấu hai chấm, '.' / '..' → 422; chỉ thư
    mục con TRỰC TIẾP của ho_so/ của phiên đó — không nhận đường dẫn từ trình duyệt (như ô Mở của trang Sổ theo dõi)."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Chế độ kho: hồ sơ nằm trên Drive — mở thư mục phiên trên Drive để xem file.')
    from ocr import ingest
    phien = dinh_danh.ma_phien(than.phien, danh_sach=[m for m, _, _ in ds_phien(dv, nc)])
    if any(x in than.ma for x in ('/', '\\', ':')):
        raise dinh_danh.sai('ma', 'Mã hồ sơ không hợp lệ.')
    ten = dinh_danh.ten_an_toan(ingest.ten_thu_muc_ho_so(' '.join(dinh_danh.nfc(than.ma).split())), 'ma')
    d = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['HO_SO'] / ten
    if not d.is_dir():
        raise LoiApi(404, 'khong_co', f'Không thấy thư mục hồ sơ {than.ma} trong phiên {phien} trên máy này (dot/<phiên>/ho_so/): hồ sơ '
                     'đã dời / xóa, hoặc phiên chép từ máy khác chỉ có bảng rà soát.')
    paths.mo_thu_muc(d)
    return {'cau': f'Đã mở thư mục hồ sơ {than.ma} (phiên {phien}) trong Explorer.'}
