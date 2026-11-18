"""
Chuyển dữ liệu giữa data/ trên máy và kho Drive (kế hoạch §9, giai đoạn 6) — phần chung của scripts/kho_chuyen_len.py và
scripts/kho_keo_ve.py.

Lên (máy quản trị, token kho: file thuộc kho ngay, không qua chuyển sở hữu): mọi file dưới data/<tinh>/<phuong>/ của địa bàn, cùng
data/chuan/ và data/templates/excel/ (bộ chuẩn chấm OCR, báo cáo thật 20-10 — có dữ liệu cá nhân, không theo git; bản trắng Bước 5
dùng thì theo git), đúng đường dẫn logic như
trên máy. Bảng thành Google Sheet như khi các bước chạy trên kho:
  PHAN_LOAI_DAT, LY_DO_CHUA_TAO_*   Drive chuyển xlsx → Sheet rồi chuẩn hóa (kho/chuyen_doi.day_bang; PHAN_LOAI_DAT tên trên Drive
                                    '<phường/xã> phân loại đất' như khi Bước 1 chạy trên kho)
  THEO_DOI_GCN, CAP_NHAT_THUA       như trên + cấu trúc bảng cộng tác (cột người / máy, khóa tiêu đề, _NHAT_KY — Bang.dam_bao_cau_truc)
  bảng rà soát của phiên            dựng mới như Bước 4 trên kho (bảng chính tên nào cũng thành ra_soat), giữ phần người kiểm đã nhập (ocr/review.chuyen_ra_soat_sheets)
  BaoCao_ThuThap_OCR_*.xlsx         giữ file xlsx + thêm Google Sheet <tên>_xem để xem
Tờ bản đồ ban_do/<bộ>/<tờ>.json mang thuộc tính nguồn .dgn / số thửa / lỗi / lúc đọc như khi đọc trên kho (kho/to_ban_do).
Mỗi bảng đã chuyển có bản xlsx gốc ở <thư mục>/_goc_xlsx/: bằng chứng, và là dấu "đã chuyển" khi chạy lại. Không ghi đè gì trên kho:
file đã có cùng nội dung thì bỏ qua; khác nội dung, hoặc bảng do các bước trên kho tạo, chỉ báo (KHAC). Bị ngắt thì chạy lại làm tiếp
phần còn thiếu; chạy lại khi đã xong không làm gì.

Về (lùi về chạy trên máy): cả cây địa bàn (và hai thư mục dùng chung) trên kho về data/ hoặc thư mục khác; Google Sheet xuất xlsx, bảng
rà soát tô lại ô vàng / màu hàng theo hai cột ẩn của máy (review.to_mau_tu_cot_may); bỏ phần chỉ kho dùng (_goc_xlsx/, _xlsx_cu/,
_tam/, _xung_dot/, Sheet <tên>_xem, bảng TRANG_THAI). Không ghi đè file trên máy đã sửa: so với lần kéo trước
(<đích>/_he_thong/keo_ve/da_keo.json) — chưa sửa mà kho mới hơn thì tải lại; đã sửa, hoặc có sẵn từ trước, thì chỉ báo (KHAC).
"""

import importlib
import json
import os
import queue
import shutil
import sys
import tempfile
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path

import config
from kho import chuyen_doi, dinh_danh as dd, to_ban_do, trang_thai
from kho.bang import BangRef
from kho.drive_rest import sha256_tep
from kho.loi import KhoLoi

GOC = '_goc_xlsx'                  # bản xlsx gốc của bảng đã chuyển (cạnh bảng)
VIEC = 'chuyen_len'                # job (thuộc tính gj) của mọi file lần chuyển tạo
CHUNG = ('chuan', 'templates/excel')
NHI_PHAN, BANG_B, SO, CAP_NHAT, RA_SOAT, XEM = 'nhi_phan', 'bang_b', 'so', 'cap_nhat', 'ra_soat', 'xem'
BANG = (BANG_B, SO, CAP_NHAT, RA_SOAT)               # thành Google Sheet, kèm bản gốc ở _goc_xlsx/
TAI_LEN, CHUYEN, CHUYEN_LAI, TAI_VE, DA_CO, KHAC = 'tai_len', 'chuyen', 'chuyen_lai', 'tai_ve', 'da_co', 'khac'
LAM = (TAI_LEN, CHUYEN, CHUYEN_LAI, TAI_VE)          # việc còn phải làm
MAU_BANG_B = ('*/phan_loai/' + config.PHAN_LOAI_FILE, '*/bieu_mau/LY_DO_CHUA_TAO_*.xlsx')   # như kho/ke_hoach (day_sheet)
MAU_XEM = ('*/bao_cao/BaoCao_ThuThap_OCR_*.xlsx',)                                         # như kho/ke_hoach (day_xem)
CHI_KHO = (GOC, '_xlsx_cu', '_tam', '_xung_dot')     # thư mục chỉ kho dùng: không kéo về
_BO_QUA_DAU = ('~$',)                                # file khóa của Word/Excel đang mở
_BO_QUA_DUOI = ('.part', '.tmp', '.pid')
_BO_QUA_TEN = ('thumbs.db', 'desktop.ini', '.ds_store')


@dataclass
class Viec:
    p: str                        # đường dẫn logic trên kho
    tep: Path                     # file trên máy (lên: nguồn; về: đích)
    loai: str = NHI_PHAN
    kich_thuoc: int = 0
    lam: str = ''                 # TAI_LEN | CHUYEN | CHUYEN_LAI | TAI_VE | DA_CO | KHAC
    ly_do: str = ''
    loi: str = ''                 # lỗi khi làm (việc khác vẫn làm tiếp)
    t: object = None              # TepKho (kéo về)
    kq: dict = field(default_factory=dict)


def _in(s):
    print(s, flush=True)


def bo_qua(f):
    n = f.name.lower()
    return f.name.startswith(_BO_QUA_DAU) or n.endswith(_BO_QUA_DUOI) or n in _BO_QUA_TEN


def _trong_ban_luu(p):
    """Nằm trong thư mục bắt đầu bằng '_' dưới địa bàn (_cu_<giờ>/, _xlsx_cu/…): bản lưu, giữ nguyên file."""
    return any(x.startswith('_') for x in p.split('/')[2:-1])


def loai_cua(p):
    """Cách đưa file ở đường dẫn logic p lên kho — bảng nằm đúng chỗ các bước trên kho để nó thì thành Google Sheet."""
    if _trong_ban_luu(p):
        return NHI_PHAN
    phan, ten = p.split('/'), dd.ten(p)
    if len(phan) == 4 and (phan[2], ten) == ('theo_doi', config.THEO_DOI_FILE):
        return SO
    if len(phan) == 4 and (phan[2], ten) == ('ban_do', config.BAN_DO_CAP_NHAT_FILE):
        return CAP_NHAT
    if len(phan) == 5 and phan[2] == 'dot' and config.la_bang_ra_soat(ten):
        return RA_SOAT
    if any(fnmatch(p, m) for m in MAU_BANG_B):
        return BANG_B
    return NHI_PHAN


def goc_cua(p):
    """Đường dẫn logic bản xlsx gốc của bảng p."""
    return f'{dd.cha(p)}/{GOC}/{dd.ten(p)}'


def cay_can(dia_ban, chung=True):
    return list(dia_ban) + (list(CHUNG) if chung else [])


# ---------------------------------------------------------------- lên kho
def quet_len(goc_data, dia_ban, goc_chung=None):
    """File trên máy cần có trên kho: <goc_data>/<địa bàn>/** của từng địa bàn; goc_chung (thư mục data/ chứa mẫu — config.MAU_ROOT)
    thêm chuan/** và templates/excel/**, None = không. → [Viec] (báo cáo Bước 5 thêm một Viec XEM cho bản <tên>_xem)."""
    cay = [(Path(goc_data), db) for db in dia_ban] + ([(Path(goc_chung), c) for c in CHUNG] if goc_chung else [])
    out = []
    for goc, c in cay:
        thu = goc / c
        for f in sorted(thu.rglob('*')) if thu.is_dir() else []:
            if not f.is_file() or bo_qua(f):
                continue
            p = dd.chuan_duong_dan(f.relative_to(goc).as_posix())
            loai = loai_cua(p)
            if loai == RA_SOAT:                  # bảng chính tên theo thôn ("Rà soát An Đức.xlsx") → bảng ra_soat của kho (config.khoa_bang)
                p = f'{dd.cha(p)}/{config.khoa_bang(dd.ten(p))}'
            out.append(Viec(p, f, loai, f.stat().st_size))
            if not _trong_ban_luu(p) and any(fnmatch(p, m) for m in MAU_XEM):
                out.append(Viec(f'{dd.cha(p)}/{Path(dd.ten(p)).stem}_xem.xlsx', f, XEM))
    return out


def liet_ke_kho(k, cay):
    """{đường dẫn logic: TepKho} mọi file và thư mục dưới các cây trên kho (mỗi tầng một truy vấn cho tối đa 40 thư mục)."""
    out = {}
    for c in cay:
        out.update({x.duong_dan: x for x in k.liet_ke(c, de_quy=True)})
    return out


def ke_hoach_len(viec, tren_kho):
    """Điền Viec.lam / ly_do theo kho (tren_kho của liet_ke_kho) — chỉ đọc file trên máy để so sha256, không gọi Drive."""
    for v in viec:
        r = tren_kho.get(v.p)
        if v.loai == XEM:
            v.lam = DA_CO if r is not None else CHUYEN
        elif v.loai == NHI_PHAN:
            if r is None:
                v.lam = TAI_LEN
            elif r.kieu == dd.NHI_PHAN and (r.sha256 or '').lower() == sha256_tep(v.tep):
                v.lam = DA_CO
            else:
                v.lam = KHAC
                v.ly_do = ('khác nội dung bản trên kho' if r.kieu == dd.NHI_PHAN else 'trên kho là Google Sheet') + ' — không ghi đè'
        else:
            g = tren_kho.get(goc_cua(v.p))
            if r is None:
                v.lam, v.ly_do = (CHUYEN, '') if g is None else (KHAC, 'có bản gốc đã chuyển nhưng không thấy bảng trên kho')
            elif r.kieu != dd.SHEET:
                v.lam, v.ly_do = KHAC, 'trên kho là file .xlsx, chưa phải Google Sheet — không ghi đè'
            elif g is not None:
                if (g.sha256 or '').lower() == sha256_tep(v.tep):
                    v.lam = DA_CO
                else:
                    v.lam, v.ly_do = KHAC, 'bản trên máy đã đổi sau lần chuyển trước — không ghi đè bảng trên kho'
            elif r.thuoc_tinh.get('gj') == VIEC:
                v.lam = CHUYEN_LAI                            # lần trước dựng bảng xong / dở nhưng chưa kịp lưu bản gốc
            else:
                v.lam, v.ly_do = KHAC, 'bảng đã có trên kho (các bước chạy trên kho tạo) — không ghi đè'
    return viec


def _nap_script(ten):
    return importlib.import_module(ten[:-3])     # theo tên module (scripts/ trong sys.path): bản đóng gói chỉ còn file vỏ .py


def _cau_truc(loai):
    """(tab, cột, phiên bản cấu trúc) của bảng cộng tác — lấy từ chính mã các bước / trang dùng trên kho."""
    if loai == SO:
        t = _nap_script('2_gcn_tracker.py')
        return t.TRACKER_SHEET, t.cot_sheets(), t.PHIEN_BAN_CAU_TRUC
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import ban_do                                 # ui/core/ban_do: bảng cập nhật thửa của trang Bản đồ
    return ban_do.CAP_NHAT_SHEET, ban_do.cot_cap_nhat_sheets(), ban_do.PHIEN_BAN_CAP_NHAT


def dem_dong_xlsx(tep):
    """{tab: số dòng có dữ liệu} của file xlsx (cả dòng tiêu đề, cả tab ẩn)."""
    import openpyxl
    wb = openpyxl.load_workbook(tep, read_only=True, data_only=True)
    try:
        return {ws.title: sum(1 for r in ws.iter_rows(values_only=True) if any(v not in (None, '') for v in r)) for ws in wb.worksheets}
    finally:
        wb.close()


def kiem_dong(b, file_id, tep, loai):
    """Số dòng có dữ liệu từng tab: xlsx trên máy so với Google Sheet vừa dựng (bảng rà soát: ba tab dữ liệu — tab hướng dẫn dựng lại
    theo mã). → {'may', 'kho', 'khop'}."""
    may = dem_dong_xlsx(tep)
    if loai == RA_SOAT:
        from ocr import review
        may = {t: n for t, n in may.items() if t in (review.SHEET, review.TAB_BO_QUA, review.TAB_HO_SO)}
    gt = b.sr.sheets_doc(file_id, [BangRef(file_id, t).a1 for t in may]) if may else []
    kho = {t: sum(1 for r in v if any(str(x).strip() for x in r)) for t, v in zip(may, gt)}
    return {'may': may, 'kho': kho, 'khop': may == kho}


def _chuyen_bang(k, b, v):
    """Một bảng (hoặc bản _xem của báo cáo) thành Google Sheet trên kho, rồi lưu bản xlsx gốc — dấu đã chuyển xong."""
    neu = 'moi' if v.lam == CHUYEN else None
    if v.loai == RA_SOAT:
        from ocr import review
        t = k.tao_sheet(v.p) if v.lam == CHUYEN else k.thong_tin(v.p)
        v.kq['dong'] = review.chuyen_ra_soat_sheets(b, t.id, v.tep)
    else:
        t, _ = chuyen_doi.day_bang(k, v.tep, v.p, sr=b.sr, neu_phien_ban=neu)
        if v.loai in (SO, CAP_NHAT):                       # như lần đầu Bước 2 / trang Bản đồ ghi vào bảng trên kho
            tab, cot, phien_ban = _cau_truc(v.loai)
            b.dam_bao_cau_truc(BangRef(t.id, tab), cot, phien_ban)
    v.kq.update(id=t.id, dong_kiem=kiem_dong(b, t.id, v.tep, v.loai))
    if v.loai in BANG:
        k.tai_len(v.tep, goc_cua(v.p), neu_phien_ban='moi')


def _song_song(k, tao_kho, luong, viec, ham, in_ra, nhan):
    """ham(kho, viec) cho từng việc, luong luồng — mỗi luồng một Kho riêng (phiên HTTP không dùng chung) nhận sẵn ID thư mục của k.
    Lỗi một việc ghi vào Viec.loi, việc khác vẫn làm."""
    luong = luong if tao_kho is not None else 1
    rieng, khoa, xong = threading.local(), threading.Lock(), [0, 0]
    tong, tong_byte = len(viec), sum(v.kich_thuoc for v in viec)

    def kho_luong():
        if not hasattr(rieng, 'k'):
            rieng.k = k if luong == 1 else tao_kho()
            if rieng.k is not k:
                rieng.k.nho_thu_muc(k)
        return rieng.k

    def mot(v):
        try:
            ham(kho_luong(), v)
        except (KhoLoi, OSError, ValueError) as e:
            v.loi = str(e)
        with khoa:
            xong[0] += 1
            xong[1] += v.kich_thuoc
            if v.loi:
                in_ra(f'   ✗ {v.p}: {v.loi}')
            if xong[0] % 25 == 0 or xong[0] == tong:
                in_ra(f'   … {nhan} {xong[0]}/{tong} file, {co(xong[1])} / {co(tong_byte)}')
    if not viec:
        return
    with ThreadPoolExecutor(max_workers=max(1, luong)) as ex:
        list(ex.map(mot, viec))


def tao_thu_muc_theo_tang(k, tao_kho, luong, thu_muc, in_ra=_in):
    """Tạo các thư mục logic còn thiếu (kể cả thư mục cha): từng tầng một, cha trước con; thư mục cùng tầng tạo song song luong luồng
    (Kho của luồng dùng lại qua các tầng). Mỗi thư mục vẫn tạo kiểu chống trùng (tạo → chờ Drive cập nhật tìm kiếm → liệt kê lại),
    mất vài giây: tuần tự thì cây một địa bàn (~100 thư mục) mất vài phút, theo tầng còn ~ số tầng × vài giây. Thư mục k đã biết
    (vừa liệt kê) bỏ qua; ID mọi thư mục vừa tạo nhớ vào k."""
    can = set()
    for d in thu_muc:
        while d and d not in can and not k.biet_thu_muc(d):
            can.add(d)
            d = dd.cha(d)
    theo_tang = {}
    for d in can:
        theo_tang.setdefault(d.count('/'), []).append(d)
    if can:
        in_ra(f'   … tạo {len(can)} thư mục trên kho, {len(theo_tang)} tầng')
    cac_kho = []
    for tang in sorted(theo_tang):
        ds = sorted(theo_tang[tang])
        n = min(luong, len(ds)) if tao_kho is not None else 1
        if n <= 1:
            for d in ds:
                k.tao_thu_muc(d)
            continue
        while len(cac_kho) < n:
            cac_kho.append(tao_kho())
        hang = queue.Queue()
        for kw in cac_kho[:n]:
            kw.nho_thu_muc(k)
            hang.put(kw)

        def mot(d):
            kw = hang.get()
            try:
                kw.tao_thu_muc(d)
            finally:
                hang.put(kw)
        with ThreadPoolExecutor(max_workers=n) as ex:
            list(ex.map(mot, ds))
        for kw in cac_kho[:n]:
            k.nho_thu_muc(kw)


def chuyen_len(k, b, viec, tao_kho=None, luong=8, in_ra=_in):
    """Làm các việc TAI_LEN / CHUYEN / CHUYEN_LAI: tạo thư mục trước (theo tầng, song song trong tầng), file nhị phân song song luong
    luồng (tao_kho() → Kho của một luồng; None = một luồng; file TAI_LEN vừa liệt kê thấy chưa có nên không dò lại từng file), bảng
    tuần tự (lớp bảng một phiên Sheets). → viec (kq / loi điền vào từng việc)."""
    can = [v for v in viec if v.lam in LAM]
    thu_muc = {dd.cha(v.p) for v in can} | {dd.cha(goc_cua(v.p)) for v in can if v.loai in BANG}
    tao_thu_muc_theo_tang(k, tao_kho, luong, thu_muc, in_ra)

    def tai_len(kw, v):
        t = kw.tai_len(v.tep, v.p, neu_phien_ban='moi', biet_chua_co=True, thuoc_tinh=to_ban_do.thuoc_tinh(v.p, v.tep))
        v.kq.update(id=t.id, sha256=t.sha256)
    _song_song(k, tao_kho, luong, [v for v in can if v.loai == NHI_PHAN], tai_len, in_ra, 'đã tải lên')
    for v in can:
        if v.loai == NHI_PHAN:
            continue
        try:
            _chuyen_bang(k, b, v)
            dk = v.kq['dong_kiem']
            in_ra(f'   {"✓" if dk["khop"] else "✗"} {v.p} → Google Sheet'
                  + ('' if dk['khop'] else f' — số dòng lệch: trên máy {dk["may"]}, trên kho {dk["kho"]}'))
        except (KhoLoi, OSError, ValueError) as e:
            v.loi = str(e)
            in_ra(f'   ✗ {v.p}: {v.loi}')
    return viec


# ---------------------------------------------------------------- về máy
def chi_kho(t):
    """File chỉ kho dùng, không kéo về: trong _goc_xlsx/, _xlsx_cu/, _tam/, _xung_dot/; Sheet <tên>_xem; bảng TRANG_THAI của địa bàn."""
    phan = t.duong_dan.split('/')
    if any(x in CHI_KHO for x in phan[:-1]):
        return True
    return t.kieu == dd.SHEET and (fnmatch(phan[-1], '*_xem.xlsx') or (len(phan) == 3 and phan[-1] == trang_thai.TEN))


def doc_da_keo(goc_dich):
    tep = Path(goc_dich) / '_he_thong' / 'keo_ve' / 'da_keo.json'
    try:
        return json.loads(tep.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _ghi_da_keo(goc_dich, da_keo):
    tep = Path(goc_dich) / '_he_thong' / 'keo_ve' / 'da_keo.json'
    tep.parent.mkdir(parents=True, exist_ok=True)
    tam = tep.with_name('da_keo.json.tmp')
    tam.write_text(json.dumps(da_keo, ensure_ascii=False, indent=0), encoding='utf-8')
    os.replace(tam, tep)


def ke_hoach_ve(tren_kho, goc_dich, da_keo):
    """[Viec] tải về cho mọi file trên kho (trừ chi_kho) → goc_dich/<đường dẫn logic> (Sheet → .xlsx). da_keo: {p: {'id',
    'phien_ban', 'sha256'}} của các lần kéo trước. File trên máy: chưa có → TAI_VE; cùng nội dung bản kho (file nhị phân), hoặc đúng
    bản lần trước kéo mà kho chưa đổi → DA_CO; chưa sửa từ lần kéo trước mà kho đã đổi → TAI_VE; còn lại → KHAC (giữ bản trên máy)."""
    out = []
    for p, t in sorted(tren_kho.items()):
        if t.kieu == dd.THU_MUC or chi_kho(t):
            continue
        dich = Path(goc_dich) / p
        v = Viec(p, dich, RA_SOAT if t.kieu == dd.SHEET and loai_cua(p) == RA_SOAT else NHI_PHAN, t.kich_thuoc or 0, t=t)
        truoc = da_keo.get(p) or {}
        if not dich.exists():
            v.lam = TAI_VE
        else:
            sha = v.kq['sha_may'] = sha256_tep(dich)              # lúc lập kế hoạch — tải xong kiểm lại trước khi thay
            if t.kieu == dd.NHI_PHAN and (t.sha256 or '').lower() == sha:
                v.lam = DA_CO
            elif truoc.get('sha256') == sha:
                v.lam = DA_CO if (truoc.get('id'), truoc.get('phien_ban')) == (t.id, t.phien_ban) else TAI_VE
            else:
                v.lam, v.ly_do = KHAC, 'đã có trên máy, khác bản trên kho — giữ bản trên máy'
        out.append(v)
    return out


def keo_ve(k, viec, goc_dich, da_keo, tao_kho=None, luong=4, in_ra=_in):
    """Tải các việc TAI_VE về (qua thư mục tạm cùng ổ rồi thay — không để file dở ở chỗ thật), ghi lại vào da_keo.json sau mỗi file."""
    goc_dich, khoa = Path(goc_dich), threading.Lock()
    tam_goc = goc_dich / '_he_thong' / 'keo_ve' / 'tam'
    tam_goc.mkdir(parents=True, exist_ok=True)

    def tai_ve(kw, v):
        t = v.t
        tam = Path(tempfile.mkdtemp(dir=tam_goc))
        try:
            f = tam / dd.ten(v.p)
            kw.dr.tai_ve(t.id, f, sha256_mong_doi=t.sha256, xuat_mime=dd.MIME_XLSX if t.kieu == dd.SHEET else None)
            if v.loai == RA_SOAT:
                from ocr import review
                v.kq['dong_to'] = review.to_mau_tu_cot_may(f)
            if (sha256_tep(v.tep) if v.tep.exists() else None) != v.kq.get('sha_may'):
                v.lam, v.ly_do = KHAC, 'file trên máy vừa đổi trong lúc kéo — giữ bản trên máy'   # người vừa tạo / sửa
                return
            v.tep.parent.mkdir(parents=True, exist_ok=True)
            os.replace(f, v.tep)
        finally:
            shutil.rmtree(tam, ignore_errors=True)
        with khoa:
            da_keo[v.p] = {'id': t.id, 'phien_ban': t.phien_ban, 'sha256': sha256_tep(v.tep)}
            _ghi_da_keo(goc_dich, da_keo)
    _song_song(k, tao_kho, luong, [v for v in viec if v.lam == TAI_VE], tai_ve, in_ra, 'đã tải về')
    return viec


# ---------------------------------------------------------------- báo cáo
def tom_tat(viec):
    """Số việc theo (lam, loai), dung lượng còn phải chuyển, KHAC, lỗi, kết quả kiểm số dòng — và khop_100 (không KHAC, không lỗi, mọi
    bảng vừa chuyển khớp số dòng)."""
    dem = Counter(v.lam for v in viec)
    bang = [{'p': v.p, 'loai': v.loai, 'lam': v.lam, **({'dong_kiem': v.kq['dong_kiem']} if 'dong_kiem' in v.kq else {})}
            for v in viec if v.loai in BANG + (XEM,) and v.lam in LAM]
    return {'so_file': len({v.tep for v in viec}), 'so_viec': len(viec), 'dem': dict(dem),
            'theo_loai': dict(Counter(f'{v.lam}:{v.loai}' for v in viec)),
            'byte_can_lam': sum(v.kich_thuoc for v in viec if v.lam in LAM),
            'khac': [{'p': v.p, 'ly_do': v.ly_do} for v in viec if v.lam == KHAC],
            'loi': [{'p': v.p, 'loi': v.loi} for v in viec if v.loi], 'bang': bang,
            'khop_100': not dem.get(KHAC) and not any(v.loi for v in viec)
            and all(x['dong_kiem']['khop'] for x in bang if 'dong_kiem' in x)}


TEN_LAM = {TAI_LEN: 'tải lên', CHUYEN: 'chuyển thành Google Sheet', CHUYEN_LAI: 'dựng tiếp Google Sheet', TAI_VE: 'tải về',
           DA_CO: 'đã có, bỏ qua', KHAC: 'khác bản kia — không ghi đè'}


def so_viec(tt):
    """'14 file' — hoặc '14 file, 15 việc (thêm bản _xem của báo cáo)' khi có việc không ứng với một file riêng."""
    return f'{tt["so_file"]} file' + (f', {tt["so_viec"]} việc (thêm bản _xem của báo cáo)' if tt['so_viec'] != tt['so_file'] else '')


def co(n):
    """Số byte → '1.66 GB' / '35.2 MB' / '12 KB'."""
    return f'{n / 1e9:.2f} GB' if n >= 1e9 else f'{n / 1e6:.1f} MB' if n >= 1e6 else f'{n / 1e3:.0f} KB'


def ghi_bao_cao(thu_muc, chieu, chay_thu, cay, tt, luc=None):
    """BAO_CAO_<giờ>.json + .md trong thu_muc (data/_he_thong/chuyen_kho hoặc keo_ve trên máy). → (json, md)."""
    luc = luc or datetime.now()
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    goc_ten, i = f'BAO_CAO_{luc:%Y%m%d_%H%M%S}' + ('_chay_thu' if chay_thu else ''), 1
    ten = goc_ten
    while (thu_muc / f'{ten}.json').exists():                    # hai lần chạy trong cùng một giây: không ghi đè báo cáo trước
        i += 1
        ten = f'{goc_ten}_{i}'
    d = {'luc': luc.isoformat(timespec='seconds'), 'chieu': chieu, 'chay_thu': chay_thu, 'cay': list(cay), **tt}
    tj, tm = thu_muc / f'{ten}.json', thu_muc / f'{ten}.md'
    tj.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    dong = [f'# {"Chuyển lên kho" if chieu == "len" else "Kéo về máy"} — {luc:%d/%m/%Y %H:%M}' + (' (chạy thử)' if chay_thu else ''),
            '', f'Cây: {", ".join(cay)} — {so_viec(tt)}', '']
    dong += [f'- {TEN_LAM.get(x, x)}: {n}' for x, n in sorted(tt['dem'].items())]
    if tt['byte_can_lam']:
        dong.append(f'- dung lượng {"còn phải chuyển" if chay_thu else "đã chuyển"}: {co(tt["byte_can_lam"])}')
    if tt['bang']:
        dong += ['', '## Bảng', '']
        for x in tt['bang']:
            dk = x.get('dong_kiem')
            dong.append(f'- `{x["p"]}` ({x["loai"]}): ' + ('chưa chuyển' if dk is None else
                                                           'số dòng khớp' if dk['khop'] else f'LỆCH số dòng — máy {dk["may"]}, kho {dk["kho"]}'))
    if tt['khac']:
        dong += ['', '## Không ghi đè (cần người xem)', ''] + [f'- `{x["p"]}`: {x["ly_do"]}' for x in tt['khac']]
    if tt['loi']:
        dong += ['', '## Lỗi', ''] + [f'- `{x["p"]}`: {x["loi"]}' for x in tt['loi']]
    if not chay_thu:
        dong += ['', '**Khớp 100 %**' if tt['khop_100'] else '**Chưa khớp 100 %** — xem các mục trên rồi chạy lại']
    tm.write_text('\n'.join(dong) + '\n', encoding='utf-8')
    return tj, tm
