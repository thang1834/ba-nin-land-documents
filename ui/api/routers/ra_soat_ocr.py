"""Trang Rà soát OCR trên giao diện mới — phần bảng (05-ra-soat-so-theo-doi.md, phần Rà soát + "Bổ sung sau soát"; file Streamlit tương ứng:
ui/views/3_ra_soat_ocr.py, logic thuần ở ui/core/ra_soat.py, lõi scripts/ocr/review.py). Ảnh trang: ra_soat_ocr_anh.py.

Mô hình chống ghi đè:
- `phien_ban` của bảng: `mtime_ns:cỡ` của file. Máy chủ giữ ẢNH CHỤP bảng theo
  `phien_ban` (DichVu.nho, tối đa 2 bản — D.133) — đó là "dòng lúc mở form" (B3): trình duyệt chỉ gửi ID dòng + giá trị thô của form,
  máy chủ tự đổi kiểu (ô lịch, ô ngày sinh, diện tích, giới tính, loại đất, C của dòng đơn) và tự tính thay đổi so với ảnh chụp.
- Khóa mức cả file (10-tong-hop T16) — `phien_ban` khác file hiện tại → 409, update_review kiểm lại mtime trong khóa ghi. Mỗi lần ghi
  xong ảnh chụp cũ bị bỏ.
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
from api.loi import DANG_CHAY_VIEC, DU_LIEU_DOI, DU_LIEU_SAI, FILE_DANG_MO, LOI_NGHIEP_VU, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/ra-soat', tags=['ra-soat'])

CHO_KHOA = 30
COT_FORM = ra_soat.COT_FORM
TEN_COT = dict(review.DATA_COLUMNS)

CAU_BAN = 'Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.'
CAU_BANG_DOI = 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.'
CAU_CHUA_CO_BANG = ('Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà '
                    'soát" ở trang Chạy bước OCR.')
CAU_BANG_TRONG = 'Bảng rà soát trống — xem log Bước 4 ở trang Chạy bước OCR.'


def _chu(v):
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else '' if v is None else str(v)


# ------------------------------------------------------------------------------------------------ phiên, bảng
def cac_bang(nc, phien):
    """Bảng rà soát của phiên, mới nhất trước (config.cac_bang_ra_soat)."""
    d = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['DOT']
    return sorted(config.cac_bang_ra_soat(d), key=lambda p: p.stat().st_mtime, reverse=True)


def chon_bang(dv, nc, phien, bang):
    """Kiểm phiên + tên bảng theo danh sách máy chủ tự liệt kê (B11, quy-uoc 3.1.5) → (mã phiên, bảng, tên bảng)."""
    phien = dinh_danh.ma_phien(phien, danh_sach=[m for m, _ in paths.list_batches()])
    bangs = cac_bang(nc, phien)
    if not bangs:
        raise LoiApi(404, 'chua_co_bang', CAU_CHUA_CO_BANG)
    ten = dinh_danh.trong_danh_sach(bang or bangs[0].name, [b.name for b in bangs], 'bang')
    return phien, next(b for b in bangs if b.name == ten), ten


def _khoa_bang(dv, nc, phien, ten):
    return (str(dv.root), nc.dia_ban, phien, ten)


def phien_ban_bang(dv, nc, phien, h, ten):
    """Phiên bản bảng đang có (chuỗi mờ) + stat để kiểm lại trong khóa ghi."""
    st = h.stat()
    return f'{st.st_mtime_ns}:{st.st_size}', st


SO_BANG_NHO = 4                  # ảnh chụp: mỗi bảng (phiên + tên) MỘT bản mới nhất; cả máy chủ giữ tối đa ngần này bảng (D.133)


def _doc_that(dv, nc, h):
    try:
        return review.read_review(h, full=True)
    except SystemExit as e:                         # bảng cụt / thiếu sheet / thiếu cột: câu của read_review (B26), không traceback
        raise LoiApi(422, LOI_NGHIEP_VU, thong_bao.cau_loi(e)) from None


def doc_bang(dv, nc, phien, h, ten, phien_ban=None, chi_doc=False):
    """(phien_ban, dòng). phien_ban=None: bản hiện tại (đọc nếu chưa có ảnh chụp). phien_ban cho trước (lệnh ghi): ảnh chụp của đúng bản
    đó, hoặc None khi đã bỏ; đọc lại được khi file chưa đổi (cùng mtime + cỡ = cùng nội dung).
    chi_doc=True (ảnh trang, tải trước, kiểm thứ tự rào): có ảnh chụp thì dùng, không thì đọc bảng mà KHÔNG lưu ảnh chụp — yêu cầu đọc phụ không bao giờ làm mất phien_ban của form đang mở (soát PR #148)."""
    kb = _khoa_bang(dv, nc, phien, ten)
    if phien_ban is not None:
        rows = nho_dem.lay(dv, ('rs_bang', *kb, phien_ban))
        if rows is not None:
            return phien_ban, rows
        if phien_ban != phien_ban_bang(dv, nc, phien, h, ten)[0]:
            return phien_ban, None
    pb, _ = phien_ban_bang(dv, nc, phien, h, ten)
    rows = nho_dem.lay(dv, ('rs_bang', *kb, pb))
    if rows is not None:
        return pb, rows
    if chi_doc:
        return pb, _doc_that(dv, nc, h)
    rows = _doc_that(dv, nc, h)
    with nho_dem.khoa(dv):
        cu = [k for k in dv.nho if isinstance(k, tuple) and k[:1] == ('rs_bang',)]
        bo = [k for k in cu if k[1:5] == kb]
        khac = [k for k in cu if k[1:5] != kb]
        for k in bo + khac[:max(0, len(khac) - (SO_BANG_NHO - 1))]:
            dv.nho.pop(k, None)
        dv.nho[('rs_bang', *kb, pb)] = rows
    return pb, rows


def bo_anh_chup(dv, nc, phien, ten):
    """Sau mỗi lần ghi: bỏ mọi ảnh chụp của bảng."""
    nho_dem.bo(dv, ('rs_bang', *_khoa_bang(dv, nc, phien, ten)))


def ban_tren_phien(dv, phien):
    """Runner đang chạy việc ghi vào phiên: mã phiên trong tham số (Bước 4/5 --dot) hoặc Bước 4 OCR theo đơn vị suy ra đúng phiên
    (commands.viec_tren_phien — PR #135 sửa lỗ --don-vi, 10-tong-hop T14)."""
    try:
        return commands.viec_tren_phien(dv.viec.runner.status(), phien)
    except Exception:                                  # noqa: BLE001 — runner hỏng không chặn nhầm cũng không vỡ trang
        return False


def so_nen_bat(nc):
    """Ghi sổ theo dõi nền: địa bàn đã có sổ (tính theo từng yêu cầu — B28)."""
    return bool(nc.dd.get('THEO_DOI_PATH')) and nc.dd['THEO_DOI_PATH'].exists()


def cau_so_nen(nc, phien):
    if not so_nen_bat(nc):
        return None
    return so_nen.cau_trang_thai(so_nen.bo().trang_thai(phien), so_nen.doc_tom_tat(phien))


# ------------------------------------------------------------------------------------------------ dữ liệu cho trình duyệt
dong_json = ra_soat.dong_json            # dòng bảng → JSON cho form: quy tắc ở lõi, dùng chung với máy chủ trung tâm


@router.get('/phien')
def phien(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Danh sách phiên (mã + tên có dấu theo thôn — config.ten_phien) + bảng của mỗi phiên (mới nhất trước). Không có phiên → `cau` (bản đầy đủ / bản chỉ Rà soát)."""
    out = [{'ma': m, 'ten': config.ten_phien(m, config.don_vi_phien(config.thu_muc_dot(m, dot_dir=nc.dd['DOT_DIR'])['DOT'])),
            'xong': bool(x), 'bang': [b.name for b in cac_bang(nc, m)]} for m, x in paths.list_batches()]
    cau = ''
    if not out:
        cau = (f'Chưa có phiên nào — chép thư mục phiên từ máy chạy Bước 4 vào `{nc.dd["DOT_DIR"]}` rồi tải lại trang (F5).' if config.CHI_RA_SOAT else
               'Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR.')
    # nút ?: bảng phím tắt; cách làm ở trang Hỏi đáp (nhóm Trang Rà soát OCR) — bản chỉ Rà soát không có trang đó nên ghép nhóm ấy vào đây
    hd = ra_soat.HUONG_DAN_NGAN
    if config.CHI_RA_SOAT:
        hd = huong_dan.hoi_dap_nhom_markdown(huong_dan.NHOM_RA_SOAT) + '\n\n' + hd
    return {'che_do': 'local', 'phien': out, 'cau': cau, 'chi_ra_soat': bool(config.CHI_RA_SOAT),
            'huong_dan': hd}


@router.get('/bang')
def bang(phien: str, bang: str = '', nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Đọc bảng: dòng (dạng ô form), thống kê, gợi ý ô chọn, khối hồ sơ đã làm, câu ghi sổ nền (có sổ)."""
    ma_phien, h, ten = chon_bang(dv, nc, phien, bang)
    pb, rows = doc_bang(dv, nc, ma_phien, h, ten)
    theo_ma = {}
    for r in rows:
        theo_ma.setdefault(r['_ma_ho_so'], []).append(r)
    n = len(rows)
    da = sum(r['_trang_thai'] == review.STATUS_DA for r in rows)
    loai = sum(r['_trang_thai'] == review.STATUS_LOAI for r in rows)
    dc_thon = ra_soat.dia_chi_thon()
    try:
        ten_thon = list(config.doc_thon())
    except Exception:  # noqa: BLE001 — chưa có thon.json: không có thôn mặc định cho ô X
        ten_thon = []
    out = {'phien': ma_phien, 'bang': ten, 'phien_ban': pb, 'che_do': 'local',
           'dong': [dong_json(r, theo_ma[r['_ma_ho_so']]) for r in rows], 'cau_trong': '' if rows else CAU_BANG_TRONG,
           'thong_ke': {'tong': n, 'da': da, 'loai': loai, 'chua': n - da - loai},
           'goi_y': {'loai_dat': ra_soat.lua_chon_loai_dat('', ra_soat.ma_loai_dat_mau(), ra_soat.dem_loai_dat(rows)),
                     'dia_chi': ra_soat.lua_chon_dia_chi(rows, dc_thon), 'co_dinh': ra_soat.LUA_CHON_CO_DINH,
                     'dia_chi_phien': ra_soat.dia_chi_cua_phien(ma_phien, ten_thon, dc_thon)},
           'so_nen': cau_so_nen(nc, ma_phien), 'da_lam': None, 'ten_cot': {c: TEN_COT[c] for c in COT_FORM},
           'ma_xa': config.doc_ma_xa() or '',                  # trang tính C của dòng đơn ngay khi gõ V / W (19/11/2026)
           'bo_cuc': {'thuong': [[list(c), list(w)] for c, w in ra_soat.hang_form(False)],
                      'don': [[list(c), list(w)] for c, w in ra_soat.hang_form(True)]}}
    if rows:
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


def gia_tri_form(form, goc, la_don):
    """Giá trị thô của form → giá trị ghi bảng (quy tắc ở lõi ra_soat.gia_tri_form, dùng chung với máy chủ trung tâm). Cột không thuộc
    form của loại dòng, ngày / giới tính sai → 422 (B1)."""
    try:
        return ra_soat.gia_tri_form(form, goc, la_don)
    except ra_soat.FormSai as e:
        raise dinh_danh.sai(e.truong, e.cau) from None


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
    if rows is None:                                  # chỉ để kiểm ô / báo đúng thứ tự rào (D.56) — không ghi dựa trên bản này
        _, rows = doc_bang(dv, nc, ma_phien, h, ten, chi_doc=True)
    goc = _dong_theo_id(rows, than.id)
    if goc is None:
        raise LoiApi(409, DU_LIEU_DOI, f'Không lưu được: dòng ID "{than.id}" không còn trong bảng — bấm ↻ Đọc lại rồi sửa lại (thay đổi '
                     'vẫn còn trên form).')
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
    if than.phien_ban != hien:
        raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI)
    if ban_tren_phien(dv, ma_phien):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BAN)
    moi = [ra_soat.dong_chep({**goc, **vals}, rows)] if them else []
    with dv.khoa.giu(f'ra_soat:{dv.root}:{nc.dia_ban}:{ma_phien}', cho=CHO_KHOA,
                     cau='Đang lưu bảng này ở tab khác — chờ vài giây rồi bấm Lưu lại (thay đổi vẫn còn trên form).'):
        _ghi_may(nc, ma_phien, h, goc, changes, moi, st)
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
    tb = f'Đã lưu {than.id}' \
        + (f' — C thành {changes["C"] or "(trống: thiếu tờ / thửa)"}' if la_don and 'C' in changes else '')
    if them:
        tb = (f'Đã thêm dòng {id_moi} (chép đủ các ô của {than.id}' + (', ô đã sửa của dòng này cũng đã lưu' if changes else '')
              + ') — sửa rồi Lưu')
    return {'khong_doi': False, 'thong_bao': tb, 'xung_dot': [], 'canh_bao': [], 'id_moi': id_moi,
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
        bo_anh_chup(dv, nc, ma_phien, ten)
        _, rows = doc_bang(dv, nc, ma_phien, h, ten)
        row = _dong_theo_id(rows, than.id)
        if row is None:
            raise LoiApi(409, DU_LIEU_DOI, f'Không xóa được: dòng ID "{than.id}" không còn trong bảng — bấm ↻ Đọc lại.')
        ly_do = ra_soat.ly_do_khong_xoa(rows, row)
        if ly_do:
            raise LoiApi(422, 'khong_duoc_xoa', ly_do)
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
    return {'thong_bao': f'Đã xóa dòng {than.id}', 'canh_bao': []}


# ------------------------------------------------------------------------------------------------ đọc lại
class DocLai(BaseModel):
    phien: str = ''
    bang: str = ''


@router.post('/doc-lai')
def doc_lai(than: DocLai, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """↻ Đọc lại: bỏ ảnh chụp của ĐÚNG bảng đang mở (bảng khác / tab khác không mất phien_ban), JSON hồ sơ. Trình duyệt bỏ ô đang gõ và cảnh báo lớp bảng."""
    from api import anh_ho_so
    if than.phien:
        try:
            ma_phien, _, ten = chon_bang(dv, nc, than.phien, than.bang)
            bo_anh_chup(dv, nc, ma_phien, ten)
        except LoiApi:                                 # phiên / bảng vừa mất: không còn ảnh chụp nào để bỏ
            pass
    anh_ho_so.cua(dv).ho_so_may.xoa()
    return {'da_doc_lai': True, 'luc': datetime.now().strftime('%H:%M:%S')}


# ------------------------------------------------------------------------------------------------ mở thư mục hồ sơ
class MoHoSo(BaseModel):
    phien: str
    ma: str


@router.post('/mo-ho-so')
def mo_ho_so(than: MoHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """📂 Mở thư mục hồ sơ đang rà soát — dot/<phiên>/ho_so/<Mã>/ (PDF GCN / GT + JSON máy đọc) — trong trình quản lý file của máy chạy
    máy chủ. Phiên phải có trong danh sách phiên của địa bàn; mã có dấu gạch chéo, dấu hai chấm, '.' / '..' → 422; chỉ thư
    mục con TRỰC TIẾP của ho_so/ của phiên đó — không nhận đường dẫn từ trình duyệt (như ô Mở của trang Sổ theo dõi)."""
    from ocr import ingest
    phien = dinh_danh.ma_phien(than.phien, danh_sach=[m for m, _ in paths.list_batches()])
    if any(x in than.ma for x in ('/', '\\', ':')):
        raise dinh_danh.sai('ma', 'Mã hồ sơ không hợp lệ.')
    ten = dinh_danh.ten_an_toan(ingest.ten_thu_muc_ho_so(' '.join(dinh_danh.nfc(than.ma).split())), 'ma')
    d = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['HO_SO'] / ten
    if not d.is_dir():
        raise LoiApi(404, 'khong_co', f'Không thấy thư mục hồ sơ {than.ma} trong phiên {phien} trên máy này (đã dời / xóa, hoặc '
                     'phiên chép từ máy khác chỉ có bảng rà soát).')
    paths.mo_thu_muc(d)
    return {'cau': f'Đã mở thư mục hồ sơ {than.ma} (phiên {phien}) trong Explorer.'}
