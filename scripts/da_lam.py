"""
Danh sách hồ sơ ĐÃ LÀM của địa bàn (07/11/2026): báo cáo BIEU 01 của những hồ sơ GCN đã thu, đã nhập trước đây ("Biểu 1" người dùng
gửi cho Cẩm Lý — 1.693 mã GCN + 4.154 dòng thửa UBND chỉ có tờ/thửa). Hồ sơ có trong danh sách thì không làm nữa:
  - Bước 4 (--don-vi): hồ sơ quét có mã trong danh sách → không OCR (log "• N hồ sơ đã có trong <file> (đã làm) — không OCR"); --ke-ca-da-lam
    để vẫn OCR.
  - Bước 5: dòng có C (số phát hành GCN sau rà soát) hoặc mã hồ sơ trong danh sách → không vào BIEU 01, không đánh dấu sổ, liệt kê ở
    DoiChieu; dòng có tờ/thửa V/W trùng một dòng của danh sách dưới mã khác → chỉ ghi chú (GCN cấp đổi? quy đổi tờ sai?).
  - Trang Rà soát: khung báo hồ sơ của phiên đã có trong danh sách.
  - Bước 0/1 (--da-xu-ly, "Tổng hợp thửa đã xử lý"): cùng cách đọc file (doc_file) — thửa theo tờ/thửa bản đồ địa chính (V/W).

Khai cho địa bàn trong data/<tỉnh>/<xã>/dia_ban.json (cùng file với "ma_xa"):  {"da_lam": {"file": "Bieu 1.xlsx", "sheet": "BIEU 01"}}
— "file" là tên file trong dau_vao/excel/ (chỗ dành cho Tổng hợp thửa đã xử lý của Bước 0/1) hoặc đường dẫn tuyệt đối; sửa ở thanh bên
(trang Quản trị địa bàn → Danh sách đã làm). Chưa khai → doc() trả None, mọi bước chạy như trước. Khai mà file mất / sai sheet / thiếu cột → DaLamLoi (Bước
4/5 chỉ cảnh báo rồi chạy tiếp, không bỏ qua gì).

Bố cục BIEU 01 đọc được: mẫu hiện hành (dòng 1–3 tiêu đề, dòng 4 số thứ tự cột, dữ liệu từ dòng 5 — tiêu đề V/W ở dòng 2) và mẫu cũ (tiêu
đề dòng 1, dữ liệu từ dòng 4). Dòng tiêu đề = dòng đầu (trong 30 dòng) có cả hai tiêu đề "Số hiệu tờ trên bản đồ địa chính" / "Số thứ tự
thửa trên bản đồ địa chính"; dòng số thứ tự cột (ô V/W = số thứ tự của cột đó) và dòng tiêu đề lặp cuối file bị bỏ. Mã GCN so khớp như
config.khoa_ma_ho_so (NFC, gộp khoảng trắng, không phân biệt hoa thường); ô C không có chữ số ("UBND xã", trống) là dòng không mã — chỉ
tính khóa tờ/thửa. Khóa tờ/thửa chuẩn hóa như 1_process_land_data.make_key ('047' = '47.0' = '47').
"""

import json
import os
import re
import unicodedata
from pathlib import Path

import config
import excel_io

KHOA_DIA_BAN = 'da_lam'                                   # khóa trong dia_ban.json
SHEET_MAC_DINH = 'BIEU 01'
SO_DONG_TIM_TIEU_DE = 30
COT_MA = 'Số phát hành GCN'
COT_TO_BDDC = 'Số hiệu tờ trên bản đồ địa chính'
COT_THUA_BDDC = 'Số thứ tự thửa trên bản đồ địa chính'
COT_DIA_CHI = 'Địa chỉ thửa đất'
COT_CHU = 'Họ và tên chủ sử dụng'                        # tiêu đề thật "Họ và tên chủ sử dụng/ Họ tên người đại diện tổ chức" — so theo đầu chuỗi

_CACHE = {}                                               # (đường dẫn, mtime_ns, cỡ, sheet) → DaLam — thanh bên / trang Rà soát vẽ lại nhiều lần


class DaLamLoi(RuntimeError):
    """File đã làm khai trong dia_ban.json nhưng không đọc được (mất file, không có sheet, thiếu cột)."""


class KhongCoSheet(DaLamLoi):
    pass


class ThieuCot(DaLamLoi):
    pass


def chuan_ten(s):
    return excel_io.chuan_hoa_ten_cot(s)


def _so(v):
    """'47', 47, 47.0, '047', ' 47 ' → '47' (như 1_process_land_data.norm_number_text); không phải số giữ nguyên (strip); None → ''."""
    if v is None:
        return ''
    t = unicodedata.normalize('NFC', str(v)).strip()
    if t.endswith('.0') and t[:-2].lstrip('-').isdigit():
        t = t[:-2]
    if t.isdigit():
        t = t.lstrip('0') or '0'
    return t


def khoa_to_thua(to, thua):
    """'<tờ>_<thửa>' đã chuẩn hóa; thiếu một trong hai → ''."""
    a, b = _so(to), _so(thua)
    return f'{a}_{b}' if a and b else ''


def khoa_ma(ma):
    """Khóa so khớp mã GCN; ô không có chữ số (trống, "UBND xã", tiêu đề lặp) → '' (không phải mã)."""
    s = ' '.join(unicodedata.normalize('NFC', str(ma or '')).split())
    return config.khoa_ma_ho_so(s) if any(ch.isdigit() for ch in s) else ''


class DaLam:
    """Kết quả đọc một file đã làm: ma {khóa mã → [dòng]}, to_thua {khóa tờ_thửa → [dòng]}; dòng = {'dong', 'ma', 'to_thua', 'chu',
    'dia_chi'} ('dong' là số dòng trong sheet, để người dùng mở file dò lại)."""

    def __init__(self, path, sheet):
        self.path, self.sheet = Path(path), sheet
        self.ma, self.to_thua = {}, {}
        self.so_dong = 0                  # dòng dữ liệu đã đọc (có mã hoặc có tờ/thửa)
        self.so_dong_co_khoa = 0          # dòng có khóa tờ/thửa (Bước 1 --da-xu-ly ghi log)

    @property
    def ten(self):
        return self.path.name

    def __len__(self):
        return len(self.ma)

    def co_ma(self, ma):
        return khoa_ma(ma) in self.ma

    def dong_cua_ma(self, ma):
        return self.ma.get(khoa_ma(ma), [])

    def theo_to_thua(self, to, thua):
        return self.to_thua.get(khoa_to_thua(to, thua), [])

    def tom_tat(self):
        return f'{self.ten} ({len(self.ma)} hồ sơ GCN, {len(self.to_thua)} thửa)'


def tim_tieu_de(ws, max_r, max_c):
    """(dòng tiêu đề, {tên cột chuẩn hóa: số cột}) — dòng đầu trong SO_DONG_TIM_TIEU_DE dòng có cả hai tiêu đề tờ / thửa BĐĐC; không
    có → None."""
    for r in range(1, min(max_r, SO_DONG_TIM_TIEU_DE) + 1):
        hd = {chuan_ten(ws.cell(r, c).value): c for c in range(1, max_c + 1) if ws.cell(r, c).value not in (None, '')}
        if COT_TO_BDDC in hd and COT_THUA_BDDC in hd:
            return r, hd
    return None


def doc_tu_wb(wb, sheet, ten, path=None):
    """Đọc sheet `sheet` (tên so sau chuẩn hóa) của workbook đã nạp (data_only) → DaLam. KhongCoSheet / ThieuCot khi không đọc được."""
    sheet = chuan_ten(sheet) or SHEET_MAC_DINH
    ten_sheet = {chuan_ten(s): s for s in wb.sheetnames}
    if sheet not in ten_sheet:
        raise KhongCoSheet(f'{ten} không có sheet "{sheet}" (có: {wb.sheetnames})')
    ws = wb[ten_sheet[sheet]]
    max_r, max_c = excel_io.pham_vi_du_lieu(ws)
    td = tim_tieu_de(ws, max_r, max_c)
    if td is None:
        hd0 = {chuan_ten(ws.cell(1, c).value) for c in range(1, max_c + 1) if ws.cell(1, c).value not in (None, '')}
        thieu = next(c for c in (COT_TO_BDDC, COT_THUA_BDDC) if c not in hd0)
        raise ThieuCot(f'{ten} thiếu cột "{thieu}" để đối chiếu')
    r_td, hd = td
    c_to, c_thua, c_ma, c_dc = hd[COT_TO_BDDC], hd[COT_THUA_BDDC], hd.get(COT_MA), hd.get(COT_DIA_CHI)
    c_chu = next((c for t, c in hd.items() if t.startswith(COT_CHU)), None)
    dl = DaLam(path or ten, ten_sheet[sheet])
    tieu_de = {COT_TO_BDDC, COT_THUA_BDDC, COT_MA}
    for r in range(r_td + 1, max_r + 1):
        v_to, v_thua = ws.cell(r, c_to).value, ws.cell(r, c_thua).value
        v_ma = ws.cell(r, c_ma).value if c_ma else None
        s_to, s_thua = _so(v_to), _so(v_thua)
        # dòng số thứ tự cột (dòng 4 của mẫu hiện hành: B = 1, C = 2… nên ô cột c ghi c − 1; mẫu khác có thể ghi đúng c): V, W là hai số
        # liền nhau đúng vị trí cột VÀ ô C là số (mã GCN thật luôn có chữ; file không có cột C — mẫu cũ chỉ tờ/thửa — không xét, kẻo bỏ
        # nhầm thửa 1/2 đứng ở cột B/C)
        if (c_ma is not None and s_to.isdigit() and s_thua.isdigit() and int(s_thua) == int(s_to) + 1
                and int(s_to) in (c_to, c_to - 1) and _so(v_ma).isdigit()):
            continue
        if chuan_ten(v_to) in tieu_de or chuan_ten(v_ma) in tieu_de:        # tiêu đề lặp (cuối file / mỗi trang in)
            continue
        k_ma, k_tt = khoa_ma(v_ma), khoa_to_thua(v_to, v_thua)
        if not k_ma and not k_tt:
            continue
        d = {'dong': r, 'ma': ' '.join(str(v_ma or '').split()) if k_ma else '', 'to_thua': k_tt,
             'chu': config.nfc_o(ws.cell(r, c_chu).value) if c_chu else None,
             'dia_chi': config.nfc_o(ws.cell(r, c_dc).value) if c_dc else None}
        dl.so_dong += 1
        if k_ma:
            dl.ma.setdefault(k_ma, []).append(d)
        if k_tt:
            dl.so_dong_co_khoa += 1
            dl.to_thua.setdefault(k_tt, []).append(d)
    return dl


def _tep_dem(path):
    """File đệm JSON của một file đã làm: data/_he_thong/da_lam/<băm đường dẫn>.json (file Biểu 1 thật có 8.000 ô công thức chưa lưu giá
    trị → mỗi tiến trình phải gọi LibreOffice ~10 s nếu không có đệm)."""
    import hashlib
    goc = getattr(config, 'DATA_ROOT', None)
    if not goc:
        return None
    du_lieu = (Path(goc) / 'data').resolve()
    if not Path(path).resolve().is_relative_to(du_lieu):     # chỉ đệm file trong data/ (dau_vao/excel/): file tạm của test, file ngoài → không ghi
        return None
    return du_lieu / '_he_thong' / 'da_lam' / (hashlib.sha1(str(path).encode('utf-8'), usedforsecurity=False).hexdigest()[:16] + '.json')  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def doc_file(path, sheet=SHEET_MAC_DINH, log=None):
    """Đọc file đã làm (xlsx/xlsm; .xls/.ods qua LibreOffice như Bước 1 — excel_io.load_values) → DaLam, nhớ trong tiến trình và trong file
    đệm data/_he_thong/da_lam/ theo (đường dẫn, mtime, cỡ, sheet) — file đổi thì đọc lại. DaLamLoi khi mất file / không có sheet / thiếu cột."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        raise DaLamLoi(f'Không thấy file đã làm {path}') from None
    path = path.resolve()                 # khóa đệm theo đường dẫn tuyệt đối: dòng lệnh (tương đối) và giao diện (tuyệt đối) dùng chung
    k = (str(path), st.st_mtime_ns, st.st_size, chuan_ten(sheet))
    if k in _CACHE:
        return _CACHE[k]
    dem = _tep_dem(path)
    dl = None
    if dem is not None and dem.exists():
        try:
            d = json.loads(dem.read_text(encoding='utf-8'))
            if tuple(d.get('khoa') or ()) == k:
                dl = DaLam(path, d['sheet'])
                dl.ma, dl.to_thua, dl.so_dong, dl.so_dong_co_khoa = d['ma'], d['to_thua'], d['so_dong'], d['so_dong_co_khoa']
        except (OSError, ValueError, KeyError, TypeError):
            dl = None
    if dl is None:
        try:
            wb = excel_io.load_values(path, log)
        except (SystemExit, RuntimeError) as e:
            raise DaLamLoi(f'Không đọc được file đã làm {path.name}: {e}') from None
        dl = doc_tu_wb(wb, sheet, path.name, path)
        if dem is not None:
            try:
                dem.parent.mkdir(parents=True, exist_ok=True)
                tam = dem.with_name(f'{dem.name}.{os.getpid()}.tmp')
                tam.write_text(json.dumps({'khoa': list(k), 'file': str(path), 'sheet': dl.sheet, 'ma': dl.ma, 'to_thua': dl.to_thua,
                                           'so_dong': dl.so_dong, 'so_dong_co_khoa': dl.so_dong_co_khoa}, ensure_ascii=False), encoding='utf-8')
                os.replace(tam, dem)
            except OSError:
                pass
    _CACHE.clear()
    _CACHE[k] = dl
    return dl


# ----------------------------------------------------------------------------
# Khai báo trong dia_ban.json
# ----------------------------------------------------------------------------
def _dia_ban_json(dia_ban_path):
    f = Path(dia_ban_path) if dia_ban_path is not None else getattr(config, 'DIA_BAN_PATH', None)
    if not f:
        return None, {}
    try:
        d = json.loads(Path(f).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    return Path(f), d if isinstance(d, dict) else {}


def doc_khai_bao(dia_ban_path=None):
    """{'file': str, 'sheet': str} đã khai trong dia_ban.json, hoặc None."""
    _, d = _dia_ban_json(dia_ban_path)
    kb = d.get(KHOA_DIA_BAN)
    if not isinstance(kb, dict) or not str(kb.get('file') or '').strip():
        return None
    return {'file': str(kb['file']).strip(), 'sheet': str(kb.get('sheet') or SHEET_MAC_DINH).strip() or SHEET_MAC_DINH}


def duong_dan(kb, input_excel=None):
    """Đường dẫn file đã làm: tên file → trong dau_vao/excel/ của địa bàn; đường dẫn tuyệt đối giữ nguyên."""
    p = Path(kb['file'])
    if p.is_absolute():
        return p
    goc = Path(input_excel) if input_excel is not None else getattr(config, 'INPUT_EXCEL', None)
    return (goc / p) if goc else p


def luu_khai_bao(file, sheet=SHEET_MAC_DINH, dia_ban_path=None):
    """Ghi "da_lam" vào dia_ban.json (giữ khóa khác; khoa_json + ghi tạm + os.replace như config.luu_ma_xa). file None / '' → bỏ khai
    báo. file là tên file trong dau_vao/excel/ (chỉ tên) hoặc đường dẫn tuyệt đối. dia_ban.json hỏng → config.JsonHong, không ghi (đọc
    thành rỗng rồi ghi lại sẽ mất "ma_xa"). Trả khai báo đã ghi (None khi bỏ)."""
    f = Path(dia_ban_path if dia_ban_path is not None else getattr(config, 'DIA_BAN_PATH', None) or config.can_dia_ban()['DIA_BAN_PATH'])
    ten = str(file or '').strip()
    with config.khoa_json(f):
        d = config.doc_json_de_sua(f)
        if ten:
            d[KHOA_DIA_BAN] = {'file': ten, 'sheet': chuan_ten(sheet) or SHEET_MAC_DINH}
        else:
            d.pop(KHOA_DIA_BAN, None)
        config.ghi_json(f, d)
    return d.get(KHOA_DIA_BAN)


def doc(dia_ban_path=None, input_excel=None, log=None):
    """DaLam của địa bàn đang chọn: chưa khai → None; khai mà không đọc được → DaLamLoi."""
    kb = doc_khai_bao(dia_ban_path)
    if not kb:
        return None
    return doc_file(duong_dan(kb, input_excel), kb['sheet'], log)


def hay_none(dia_ban_path=None, input_excel=None):
    """(DaLam | None, câu cảnh báo | '') — cho chỗ chỉ cần cảnh báo rồi chạy tiếp (Bước 4/5, giao diện)."""
    try:
        return doc(dia_ban_path, input_excel), ''
    except DaLamLoi as e:
        return None, f'Danh sách đã làm (dia_ban.json "{KHOA_DIA_BAN}") không đọc được: {e} — chạy tiếp, KHÔNG bỏ qua hồ sơ đã làm'


def chia_theo_ma(dl, cac_ma):
    """{mã: [dòng]} những mã (danh sách, giữ thứ tự) có trong dl."""
    return {ma: dl.dong_cua_ma(ma) for ma in cac_ma if dl is not None and dl.co_ma(ma)}


def cau_dong(ds, toi_da=3):
    """'(dòng 5, 6, 7 …)' cho log."""
    so = [str(d['dong']) for d in ds]
    return 'dòng ' + ', '.join(so[:toi_da]) + (' …' if len(so) > toi_da else '')
