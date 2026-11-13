"""Trang Sổ theo dõi trên giao diện mới (05-ra-soat-so-theo-doi.md, phần Sổ theo dõi + "Bổ sung sau soát"; file Streamlit tương ứng:
ui/views/4_so_theo_doi.py).

Sổ ~29 nghìn dòng: lọc, tìm không dấu và phân trang 500 dòng LÀM Ở MÁY CHỦ (10-tong-hop T15) — trình duyệt chỉ nhận trang đang xem.
Sổ đọc một lần cho mỗi (đường dẫn, mtime_ns, cỡ, sheet) / (ID Sheet, phiên bản Drive), nhớ tối đa 2 bản (D.206), kèm khóa tìm không
dấu tính sẵn. Lưu nhận ĐỆM của trình duyệt theo Mã tờ-thửa: {khóa: {cột: {goc, moi}}} — `goc` là giá trị sổ lúc bắt đầu sửa ô đó:
- máy: chuỗi rào đúng thứ tự (D.165): ô bị ghi ngoài → Bước 2 đang chạy → tách thửa không còn trong sổ → ghi; phép so `goc` làm lại
  NGAY TRONG khóa ghi trên bản sổ vừa nạp để ghi (A10 — tracker_io.apply_changes(goc=…)), sổ đổi giữa nạp và đổi tên → SoDaDoi;
- kho: ghi kèm `goc` từng ô (lớp bảng không đè ô người khác vừa sửa, trả xung đột), lưu được cả khi Bước 2 đang chạy (D.167).
Cột ngoài 14 cột nhập tay, cột sổ cấu trúc cũ chưa có, giá trị ô chọn ngoài danh sách → 422, không ghi gì (D.135–137).
"""

import re
import time
from urllib.parse import quote

import config
from core import paths, thong_bao, tracker_io
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from api import dinh_danh, nho_dem
from api.dich_vu import DichVu, dich_vu
from api.loi import DANG_CHAY_VIEC, DU_LIEU_DOI, DU_LIEU_SAI, FILE_DANG_MO, KHONG_CO, LOI_KHO, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/so-theo-doi', tags=['so-theo-doi'])

T = tracker_io.T
KEY = tracker_io.KEY
TRANG = 500                                  # dòng mỗi trang (PAGE của trang Streamlit)
TEN_SHEET = {T.TRACKER_SHEET: 'Thửa phân loại', T.OCR_SHEET: 'Hồ sơ OCR'}
AN_MAC_DINH = ('Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN', T.PHIEN_GCN, T.PHIEN_DKDD)
NHO_THU_MUC_KHO_GIAY = 600                   # {thư mục hồ sơ: id Drive} của một phiên trên kho (cột Mở hồ sơ)
NHO_KET_NOI_GIAY = 1800
CHO_KHOA = 120                              # giây chờ lần lưu của tab khác xong (lần lượt, không từ chối — D.143)

CAU_CHUA_CO_SO = 'Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.'
CAU_CHUA_CO_SO_KHO = 'Chưa có sổ theo dõi trên kho. Chạy Bước 2 ở trang Chạy bước Excel.'
CAU_SO_XLSX = 'Sổ theo dõi trên kho còn là file .xlsx — chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây.'
CAU_BUOC2 = 'Bước 2 đang chạy trên sổ này, chờ xong.'


def cau_loi_doc_kho(e):
    return (f'Không đọc được sổ trên kho Drive: {thong_bao.cau_loi(e)} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm '
            '"Đăng nhập lại" ở thanh bên.')


def cau_cau_truc_cu(thieu, kho):
    return (f'Sổ còn cấu trúc cũ, chưa có cột {", ".join(thieu)} — chạy Bước 2 một lần (trang Chạy bước Excel'
            + (', bằng tài khoản kho' if kho else '') + ') để chuyển sổ sang cấu trúc mới; tới lúc đó các cột này để trống, không sửa được.')


def nhom_nghin(n):
    """28 631 — nhóm nghìn bằng dấu cách (câu "Dòng a–b / N" của thanh phân trang)."""
    return f'{n:,}'.replace(',', ' ')


# ------------------------------------------------------------------------------------------------ nguồn sổ (máy / kho)
class _So:
    """Sổ của yêu cầu: máy (đường dẫn + sheet) hoặc kho (Kho, Bang, TepKho). rows / tim / thieu từ nhớ đệm."""

    def __init__(self, kho, phien_ban, rows, tim, thieu, sheets, sheet, path=None, k=None, b=None, t=None):
        self.kho, self.phien_ban, self.rows, self.tim, self.thieu = kho, phien_ban, rows, tim, thieu
        self.sheets, self.sheet, self.path, self.k, self.b, self.t = sheets, sheet, path, k, b, t


def _nho_bang(dv, khoa, doc):
    """Nhớ theo khóa (gồm gốc dữ liệu + địa bàn + dấu thay đổi); mỗi loại (khoa[0]) tối đa 2 bản (D.206) — 'so_sheet' cũng dọn khi
    mtime đổi. An toàn luồng (nho_dem), trả biến cục bộ."""
    return nho_dem.lay_hoac_tao(dv, khoa, doc, bo_tien_to=khoa[:1], giu=1)


def _ket_noi_kho(dv):
    """(Kho, Bang) của Gmail đang đăng nhập — nhớ theo mốc đăng nhập (đăng nhập lại / đổi Gmail → kết nối mới, D.155)."""
    from core import kho_ui
    khoa = ('so_ket_noi', kho_ui.moc_dang_nhap())
    luc, kn = nho_dem.lay(dv, khoa, (0.0, None))
    if kn is None or time.monotonic() - luc > NHO_KET_NOI_GIAY:
        kn = tracker_io.ket_noi_kho()
        nho_dem.dat(dv, khoa, (time.monotonic(), kn), bo_tien_to=('so_ket_noi',))
    return kn


def _mo_so(dv, nc, sheet=None):
    """Nạp sổ của địa bàn theo ngữ cảnh → _So. Dừng sớm bằng LoiApi với đúng câu của trang Streamlit (mục 3.0)."""
    if nc.tren_kho:
        from kho.dinh_danh import SHEET
        from kho.loi import KhoLoi
        try:
            k, b = _ket_noi_kho(dv)
            t = tracker_io.so_kho_nho(k, nc.dia_ban)                    # phiên bản sổ nhớ 15 giây (Lưu / ↻ bỏ nhớ — D.205)
            if t is None:
                raise LoiApi(404, 'chua_co_so', CAU_CHUA_CO_SO_KHO)
            if t.kieu != SHEET:
                raise LoiApi(409, 'so_con_xlsx', CAU_SO_XLSX)

            def doc():
                thieu = []
                rows = tracker_io.load_kho(b, t, thieu)
                return rows, [tracker_io.khoa_tim(r) for r in rows], thieu
            rows, tim, thieu = _nho_bang(dv, ('so_bang', str(dv.root), nc.dia_ban, t.id, t.phien_ban), doc)
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, cau_loi_doc_kho(e)) from None
        return _So(True, str(t.phien_ban), rows, tim, thieu, [T.TRACKER_SHEET], T.TRACKER_SHEET, k=k, b=b, t=t)
    path = nc.dd['THEO_DOI_PATH']
    try:
        st = path.stat()
    except FileNotFoundError:
        raise LoiApi(404, 'chua_co_so', CAU_CHUA_CO_SO) from None
    dau = (st.st_mtime_ns, st.st_size)
    try:
        sheets = _nho_bang(dv, ('so_sheet', str(path), *dau), lambda: tracker_io.cac_sheet(path)) or [T.TRACKER_SHEET]
    except Exception as e:                                         # noqa: BLE001 — file hỏng / không phải xlsx: một câu, không traceback
        raise LoiApi(422, 'file_hong', f'Không đọc được sổ {path.name}: {thong_bao.cau_loi(e)}') from None
    if sheet is None or sheet == '':
        sheet = sheets[0]
    else:
        sheet = dinh_danh.trong_danh_sach(sheet, sheets, 'sheet')

    def doc():
        thieu = []
        rows, _ = tracker_io.load(path, thieu, sheet)
        return rows, [tracker_io.khoa_tim(r) for r in rows], thieu
    try:
        rows, tim, thieu = _nho_bang(dv, ('so_bang', str(dv.root), nc.dia_ban, str(path), *dau, sheet), doc)
    except ValueError as e:                                        # mất sheet THEO DÕI: câu của tracker_io.load nêu cách xử lý (D.176)
        raise LoiApi(422, 'file_hong', thong_bao.cau_loi(e)) from None
    except Exception as e:                                         # noqa: BLE001 — xlsx hỏng (B31): câu, không traceback
        raise LoiApi(422, 'file_hong', f'Không đọc được sổ {path.name}: {thong_bao.cau_loi(e)}') from None
    return _So(False, f'{dau[0]}:{dau[1]}', rows, tim, thieu, sheets, sheet, path=path)


def _bo_nho(dv):
    nho_dem.bo(dv, ('so_bang',), ('so_sheet',))


# ------------------------------------------------------------------------------------------------ cột Mở hồ sơ
def _ma_mo(r):
    """(mã, phiên) để mở bộ hồ sơ của dòng: Hồ sơ GCN/GT + Phiên GCN/GT, không có thì Đơn ĐKĐĐ + Phiên ĐKĐĐ; không mã → None (D.198).
    Tính trên giá trị ĐÃ LƯU (B29)."""
    for cot_ma, cot_phien in ((T.HO_SO_GCN, T.PHIEN_GCN), (T.DON_DKDD, T.PHIEN_DKDD)):
        ma, phien = str(r.get(cot_ma) or '').strip(), str(r.get(cot_phien) or '').strip()
        if ma:
            return ma, phien
    return None


def _thu_muc_ho_so_kho(dv, so, nc, phien):
    """{tên thư mục hồ sơ: id Drive} của dot/<phiên>/ho_so/ trên kho — một lượt liệt kê mỗi phiên, nhớ 10 phút theo Gmail."""
    from core import kho_ui
    from kho.dinh_danh import THU_MUC
    from kho.loi import KhoLoi
    khoa = ('so_ho_so_kho', str(dv.root), nc.dia_ban, phien, kho_ui.moc_dang_nhap())
    luc, d = nho_dem.lay(dv, khoa, (0.0, None))
    if d is None or time.monotonic() - luc > NHO_THU_MUC_KHO_GIAY:
        try:
            d = {t.duong_dan.rsplit('/', 1)[-1]: t.id for t in so.k.liet_ke(f'{nc.dia_ban}/dot/{phien}/ho_so') if t.kieu == THU_MUC}
        except KhoLoi:
            d = {}
        nho_dem.dat(dv, khoa, (time.monotonic(), d))
    return d


def _mo(dv, so, nc, r):
    m = _ma_mo(r)
    if m is None:
        return None
    ma, phien = m
    if not so.kho:
        return {'ma': ma, 'phien': phien}
    from ocr import ingest
    fid = None
    if phien and not config.loi_ma_phien(phien):
        fid = _thu_muc_ho_so_kho(dv, so, nc, phien).get(ingest.ten_thu_muc_ho_so(ma))
    return {'ma': ma, 'phien': phien,
            'url': f'https://drive.google.com/drive/folders/{fid}' if fid else f'https://drive.google.com/drive/search?q={quote(ma)}'}


# ------------------------------------------------------------------------------------------------ đọc
_SO = re.compile(r'^-?\d+(?:[.,]\d+)?$')
_CHU_SO = re.compile(r'(\d+)')


def khoa_sap(v):
    """Khóa sắp một ô (13/11/2026, bảng dùng chung — sắp xếp như BangDuLieu): ô trống → None (luôn xuống cuối, kể cả khi giảm dần);
    số (kể cả "1,5") → (0, số); chữ → (1, chữ không dấu, chữ thường, các đoạn số so theo giá trị: "Tờ 2" trước "Tờ 10")."""
    s = str(v).strip() if v is not None else ''
    if not s:
        return None
    if _SO.match(s):
        return (0, float(s.replace(',', '.')), ())
    return (1, 0.0, tuple((0, int(x), '') if x.isdigit() else (1, 0, x) for x in _CHU_SO.split(config.khong_dau(s)) if x))


def sap_xep(view, cot, giam):
    """Sắp các dòng đã lọc theo cột (ổn định: cùng giá trị giữ thứ tự trong sổ); ô trống luôn cuối."""
    co = [(khoa_sap(r.get(cot)), i, r) for i, r in enumerate(view)]
    day = sorted((x for x in co if x[0] is not None), key=lambda x: (x[0], x[1]))
    if giam:
        day = sorted(day, key=lambda x: x[0], reverse=True)
    return [r for _, _, r in day] + [r for k, _, r in co if k is None]


def _cot(thieu):
    return [{'ten': c, 'sua': c in T.MANUAL_COLUMNS and c not in thieu, 'lua_chon': list(T.DROPDOWNS[c]) if c in T.DROPDOWNS else None,
             'an_san': c in AN_MAC_DINH, 'thieu': c in thieu} for c in T.ALL_COLUMNS]


@router.get('/dong')
def dong(sheet: str = '', gcn: str = tracker_io.LOC_NOP[0], don: str = tracker_io.LOC_NOP[0], tim: str = Query('', max_length=200), canh_bao: bool = False,
         trang: int = Query(1, ge=1), sap: str = Query('', max_length=200), giam: bool = False,
         nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Một trang của sổ sau khi lọc (Sheet, Hồ sơ GCN/GT, Đơn ĐKĐĐ, Tìm không dấu trên 5 cột, chỉ dòng có cảnh báo) + cấu hình bảng.
    Lọc trên giá trị ĐÃ LƯU (D.185); dòng theo thứ tự trong sổ (B29), hoặc sắp theo cột `sap` (tăng / `giam`) trên cả các dòng đã lọc —
    bấm tiêu đề cột của bảng (13/11/2026); trang vượt số trang → trang cuối (D.186)."""
    gcn = dinh_danh.trong_danh_sach(gcn, tracker_io.LOC_NOP, 'gcn')
    don = dinh_danh.trong_danh_sach(don, tracker_io.LOC_NOP, 'don')
    so = _mo_so(dv, nc, sheet or None)
    tim_go = config.khong_dau(dinh_danh.nfc(tim))
    view = [r for r, khoa in zip(so.rows, so.tim)
            if tracker_io.khop_loc_nop(r, gcn, don) and (not tim_go or tim_go in khoa) and (not canh_bao or r[T.CHECK_COLUMN])]
    sap = dinh_danh.nfc(sap)
    if sap:
        if sap not in T.ALL_COLUMNS:
            raise LoiApi(422, DU_LIEU_SAI, f'Không có cột "{sap}" để sắp xếp.', truong='sap')
        view = sap_xep(view, sap, giam)
    so_trang = max(1, (len(view) + TRANG - 1) // TRANG)
    trang = min(trang, so_trang)
    chunk = view[(trang - 1) * TRANG: trang * TRANG]
    dau, cuoi = (trang - 1) * TRANG + 1, (trang - 1) * TRANG + len(chunk)
    return {
        'che_do': 'drive' if so.kho else 'local', 'phien_ban': so.phien_ban,
        'sheets': [{'ma': s, 'nhan': TEN_SHEET.get(s, s)} for s in so.sheets], 'sheet': so.sheet,
        'cot': _cot(so.thieu), 'thieu': so.thieu, 'canh_bao_cau_truc': cau_cau_truc_cu(so.thieu, so.kho) if so.thieu else '',
        'link_sheet': ({'url': f'https://docs.google.com/spreadsheets/d/{so.t.id}/edit', 'duong_dan': so.t.duong_dan} if so.kho else None),
        'tong': len(so.rows), 'so_khop': len(view), 'trang': trang, 'so_trang': so_trang, 'moi_trang': TRANG, 'sap': sap, 'giam': bool(sap and giam),
        'cau_dong': (f'Dòng {nhom_nghin(dau)}–{nhom_nghin(cuoi)} / {nhom_nghin(len(view))}' if view else 'Không có dòng nào khớp bộ lọc.'),
        'dong': [{**r, '_mo': _mo(dv, so, nc, r)} for r in chunk],
    }


# ------------------------------------------------------------------------------------------------ lưu
class O(BaseModel):
    goc: str = ''
    moi: str = ''


class Luu(BaseModel):
    sheet: str = ''
    thay_doi: dict[str, dict[str, O]]


def _kiem_than(than, so):
    """Kiểm phía máy chủ (không tin trình duyệt): cột nhập tay, cột sổ chưa có, giá trị ô chọn (D.135–137). → (changes, goc)."""
    changes = {k: {c: dinh_danh.nfc(o.moi) for c, o in d.items()} for k, d in than.thay_doi.items() if d}
    goc = {k: {c: dinh_danh.nfc(o.goc) for c, o in d.items()} for k, d in than.thay_doi.items() if d}
    if not changes:
        raise LoiApi(422, DU_LIEU_SAI, 'Không có thay đổi nào để lưu.', truong='thay_doi')
    loi = tracker_io.validate(changes)
    thieu = sorted({c for d in changes.values() for c in d if c in so.thieu})
    if thieu:
        loi.append(cau_cau_truc_cu(thieu, so.kho))
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, f'Không lưu được: {"; ".join(loi)} (chưa ghi gì; thay đổi vẫn còn trên bảng).', truong='thay_doi',
                     loi_o=loi)
    return changes, goc


def _buoc2_dang_chay(dv):
    r = dv.viec.runner
    return r.is_running() and '2_gcn_tracker' in ' '.join(str(x) for x in (r.status().get('argv') or []))


@router.post('/luu')
def luu(than: Luu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu vào sổ theo dõi — cả đệm của sheet đang xem, kể cả thửa đang bị lọc khuất (D.139). Hai tab lưu hai thửa cùng lúc: lần lượt
    (chờ khóa), cả hai vào sổ (D.143)."""
    so = _mo_so(dv, nc, than.sheet or None)
    changes, goc = _kiem_than(than, so)
    with dv.khoa.giu(f'so_theo_doi:{dv.root}:{nc.dia_ban}', cho=CHO_KHOA,
                     cau='Đang lưu sổ ở tab khác — chờ vài giây rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).'):
        if so.kho:
            return _luu_kho(dv, so, changes, goc)
        return _luu_may(dv, nc, so, changes, goc)


def _luu_may(dv, nc, so, changes, goc):
    theo_khoa = {r[KEY]: r for r in so.rows}
    # 1. ô đang sửa đã bị ghi ngoài sau khi bắt đầu sửa (ô khác đổi thì vẫn lưu — D.142); so lại trong khóa ghi ở bước 4
    doi = [(k, c) for k, d in goc.items() if k in theo_khoa for c, g in d.items()
           if tracker_io._s(theo_khoa[k].get(c)) not in (g, changes[k][c])]          # sổ đã mang đúng giá trị mình gõ → không xung đột
    if doi:
        raise _loi_doi_ngoai(doi)
    # 2. Bước 2 đang chạy trên sổ
    if _buoc2_dang_chay(dv):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BUOC2)
    # 3. thửa không còn trong sổ: ghi phần còn lại, báo (RV-5, D.147)
    khong_co = [k for k in changes if k != '' and k not in theo_khoa]
    con = {k: d for k, d in changes.items() if k not in khong_co}
    try:
        n = tracker_io.apply_changes(so.path, con, backup_dir=nc.dd['THEO_DOI_BACKUP'], sheet=so.sheet,
                                     goc={k: goc[k] for k in con}) if con else 0
    except tracker_io.DoiNgoai as e:
        raise _loi_doi_ngoai(e.o) from None
    except PermissionError:
        raise LoiApi(423, FILE_DANG_MO, 'Không ghi được: file đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).') \
            from None
    except tracker_io.SoDaDoi:
        raise LoiApi(409, DU_LIEU_DOI, 'Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại '
                     '(thay đổi vẫn còn trên bảng).') from None
    except (KeyError, ValueError) as e:              # dòng Mã tờ-thửa trống / thửa không còn / sheet mất giữa chừng (B30): câu gốc
        raise LoiApi(422, DU_LIEU_SAI, f'Không lưu được: {e.args[0] if e.args else e} (chưa ghi gì; thay đổi vẫn còn trên bảng).') from None
    except OSError as e:
        raise LoiApi(500, 'loi_ghi', f'Không ghi được sổ: {thong_bao.cau_loi(e)} — thay đổi vẫn còn trên bảng, bấm Lưu lại.') from None
    _bo_nho(dv)
    return {'ghi_may': n, 'ghi': [[k, c] for k, d in con.items() for c in d], 'xung_dot': [], 'khong_co': khong_co, 'canh_bao': [],
            'cau': f'Đã lưu {n} thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn).' if n else ''}


def _loi_doi_ngoai(doi):
    return LoiApi(409, DU_LIEU_DOI, 'File đã bị sửa ngoài (Excel?) sau khi nạp: ' + ', '.join(f'{x} "{c}"' for x, c in doi[:10])
                  + (' …' if len(doi) > 10 else '') + ' — bấm ↻ Đọc lại rồi sửa lại.', doi_ngoai=[list(x) for x in doi])


def _luu_kho(dv, so, changes, goc):
    from kho.loi import KhoLoi
    try:
        kq = tracker_io.apply_changes_kho(so.b, so.t, changes, goc)
    except (KhoLoi, ValueError) as e:
        raise LoiApi(502 if isinstance(e, KhoLoi) else 422, LOI_KHO if isinstance(e, KhoLoi) else DU_LIEU_SAI,
                     f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (thay đổi vẫn còn trên bảng)') from None
    tracker_io.quen_so_kho()
    _bo_nho(dv)
    n = len({x[0] for x in kq.ghi})
    return {'ghi_may': 0, 'ghi': [list(x) for x in kq.ghi], 'xung_dot': [dict(x) for x in kq.xung_dot], 'khong_co': list(kq.khong_co),
            'canh_bao': list(kq.canh_bao), 'cau': f'Đã lưu {n} thửa lên Google Sheet.' if kq.ghi else ''}


@router.post('/doc-lai')
def doc_lai(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """↻ Đọc lại: bỏ nhớ sổ (kho: cả phiên bản sổ nhớ 15 giây); trình duyệt bỏ đệm và khung kết quả rồi nạp lại trang."""
    _bo_nho(dv)
    if nc.tren_kho:
        tracker_io.quen_so_kho()
    return {'da_doc_lai': True}


# ------------------------------------------------------------------------------------------------ mở hồ sơ (máy)
class MoHoSo(BaseModel):
    ma: str
    phien: str = ''


@router.post('/mo-ho-so')
def mo_ho_so(than: MoHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Mở thư mục dot/<phiên>/ho_so/<Mã>/ trong trình quản lý file của máy chạy máy chủ (chế độ máy). Phiên trống / sai → tìm trong mọi
    phiên của địa bàn. Chỉ thư mục con TRỰC TIẾP của ho_so/ của một phiên thuộc địa bàn; mã '.' / '..' / có '/' bị từ chối (B16)."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Chế độ kho: bấm ô Mở để mở thư mục hồ sơ trên Drive.')
    from ocr import ingest
    if any(x in than.ma for x in ('/', '\\', ':')):              # đường dẫn / ổ đĩa — không để ten_thu_muc_ho_so lặng lẽ bỏ ký tự
        raise dinh_danh.sai('ma', 'Mã hồ sơ không hợp lệ.')
    ten = dinh_danh.ten_an_toan(ingest.ten_thu_muc_ho_so(' '.join(dinh_danh.nfc(than.ma).split())), 'ma')
    phien = dinh_danh.nfc(than.phien)
    dot_dir = nc.dd['DOT_DIR']
    cac = []
    if phien and not config.loi_ma_phien(phien):
        cac.append(config.thu_muc_dot(phien, dot_dir=dot_dir)['HO_SO'] / ten)
    if dot_dir.is_dir():
        cac += sorted(p / 'ho_so' / ten for p in dot_dir.iterdir() if p.is_dir())
    d = next((p for p in cac if p.is_dir() and p.parent.name == 'ho_so' and p.parent.parent.parent == dot_dir), None)
    if d is None:
        raise LoiApi(404, KHONG_CO, f'Không thấy thư mục hồ sơ {than.ma}' + (f' trong phiên {phien}' if phien else '') + ' trên máy này '
                     '(dot/<phiên>/ho_so/): hồ sơ chưa OCR, đã dời / xóa, hoặc mã gõ tay trong sổ sai — kiểm lại mã ở cột Hồ sơ GCN/GT / '
                     'Đơn ĐKĐĐ.')
    paths.mo_thu_muc(d)
    return {'cau': f'Đã mở thư mục hồ sơ {than.ma} (phiên {d.parent.parent.name}) trong Explorer.', 'phien': d.parent.parent.name}
