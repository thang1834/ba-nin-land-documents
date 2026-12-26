"""Trang Tiến độ, phần thuần Python (có test): số liệu tiến độ của từng địa bàn trong data/ và từng thôn của một địa bàn, chuỗi sự
kiện có mốc giờ để vẽ theo tuần / tháng, và "mốc chụp" hàng ngày cho những số không có mốc giờ.

Chỉ đọc kết quả đã có trong data/<tỉnh>/<xã>/ (chế độ máy), không chạy bước nào. Đường dẫn lấy qua config.duong_dan(root, dia_ban) nên
tính được cho mọi địa bàn mà không đổi địa bàn đang chọn (config.DIA_BAN).

Mốc giờ có sẵn (07/11/2026): Bước 1 phan_loai.json 'thoi_gian'; Bước 4 tong_ket.json 'lan_chay' (giờ + hồ sơ mới mỗi lần chạy, theo
thôn); Bước 5 log/<tên báo cáo>_kiem.json 'thoi_gian'. KHÔNG có mốc: trạng thái rà soát (chế độ máy không ghi nhật ký giờ), cột Đã thu
GCN / Đơn ĐKĐĐ của sổ theo dõi → trang chụp mốc mỗi ngày vào <địa bàn>/tien_do/moc_<ngày>.json (chup_moc) rồi dựng chuỗi từ đó.
"""

import json
import re
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl

from core import paths

config = paths.config

THU_MUC_MOC = 'tien_do'                 # <địa bàn>/tien_do/moc_YYYY-MM-DD.json
COT_TRANG_THAI = 'Trạng thái rà soát'
DA_KIEM, CHUA_KIEM, LOAI_BO = 'Đã kiểm', 'Chưa kiểm', 'Loại bỏ'
SHEET_RA_SOAT = 'Rà soát'
SHEET_SO = ('THEO DÕI', 'HỒ SƠ OCR')
COT_SO = ('Mã tờ-thửa', 'Đã thu GCN', 'Đơn ĐKĐĐ', 'Hồ sơ GCN/GT', 'Đã thu CCCD', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)')
RE_GIO_TEN_BAO_CAO = re.compile(r'_(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})')        # BaoCao_ThuThap_OCR_<đv>_yyyy-mm-dd_HHmm.xlsx (#1041)
RE_GIO_TEN_BAO_CAO_CU = re.compile(r'_(\d{2})-(\d{2})-(\d{4})_(\d{2})h(\d{2})')  # tên cũ ..._dd-mm-yyyy_HHhMM.xlsx, vẫn đọc được
KY = {'tuan': 'Tuần', 'thang': 'Tháng'}
# sự kiện có mốc giờ → biểu đồ theo kỳ: (mã, nhãn trục, đơn vị)
LOI_XLSX = (OSError, ValueError, KeyError, zipfile.BadZipFile)   # xlsx không đọc được: 0 byte / hỏng (BadZipFile không phải OSError)
LOAI_SU_KIEN = {'ocr': ('Hồ sơ OCR mới', 'hồ sơ'), 'bao_cao': ('Lần xuất báo cáo Bước 5', 'lần'), 'phan_loai': ('Thửa phân loại Bước 1', 'thửa')}


# ----------------------------------------------------------------------------
# Đọc file
# ----------------------------------------------------------------------------
def _json(p):
    try:
        d = json.loads(Path(p).read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _gio(s):
    """Chuỗi ISO (hoặc datetime) → datetime; không đọc được → None."""
    if isinstance(s, datetime):
        return s
    try:
        return datetime.fromisoformat(str(s)[:19]) if s else None
    except ValueError:
        return None


def _mtime(p):
    try:
        return datetime.fromtimestamp(Path(p).stat().st_mtime)
    except OSError:
        return None


def _thu_muc_con(p):
    p = Path(p)
    return sorted((d for d in p.iterdir() if d.is_dir() and not d.name.startswith('_')), key=lambda d: d.name.casefold()) if p.is_dir() else []


def dem_trang_thai_ra_soat(path, ho_so_da_kiem=None):
    """Số dòng theo cột 'Trạng thái rà soát' của sheet Rà soát → {'Đã kiểm', 'Chưa kiểm', 'Loại bỏ', 'dong'}; trống coi là Chưa kiểm.
    File không có / hỏng / không có sheet → mọi số 0. ho_so_da_kiem (set, tùy chọn — 14/11/2026, đếm chờ bàn giao) nhận mã hồ sơ có ít
    nhất một dòng Đã kiểm."""
    out = {DA_KIEM: 0, CHUA_KIEM: 0, LOAI_BO: 0, 'dong': 0}
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except LOI_XLSX:
        return out
    try:
        if SHEET_RA_SOAT not in wb.sheetnames:
            return out
        rows = wb[SHEET_RA_SOAT].iter_rows(values_only=True)
        hdr = [config.nfc(h) for h in next(rows, ())]
        if COT_TRANG_THAI not in hdr:
            return out
        i = hdr.index(COT_TRANG_THAI)
        j = hdr.index('Mã hồ sơ') if 'Mã hồ sơ' in hdr else None
        for r in rows:
            if all(v in (None, '') for v in r):
                continue
            tt = config.nfc(str(r[i]).strip()) if i < len(r) and r[i] not in (None, '') else CHUA_KIEM
            out[tt if tt in out else CHUA_KIEM] += 1
            out['dong'] += 1
            if ho_so_da_kiem is not None and tt == DA_KIEM and j is not None and j < len(r) and r[j] not in (None, ''):
                ho_so_da_kiem.add(config.nfc(str(r[j]).strip()))
    finally:
        wb.close()
    return out


def dem_so_theo_doi(path, thua=None):
    """Sổ theo dõi → {'so_thua', 'da_thu_gcn', 'don_da_nop', 'ho_so_gcn' (sheet THEO DÕI — danh sách phân loại ban đầu),
    'ngoai': {'so_thua', 'da_thu_gcn'} (sheet HỒ SƠ OCR — thửa Bước 5 thêm vì có hồ sơ mà không có trong danh sách phân loại; người
    dùng chốt 07/11/2026: ngoài luồng, tính riêng, không gộp vào mẫu số), 'luc'}; không có sổ → None. Chỉ đếm, không đọc hết cột (sổ
    Cẩm Lý 28 nghìn dòng ~3 giây). thua (dict, 09/11/2026): nhận {Mã tờ-thửa: {'gcn': đã nộp hồ sơ GCN/GT, 'don': đã nộp đơn ĐKĐĐ}} của
    cả hai sheet (cùng quy tắc tracker_io.da_nop_gcn / da_nop_don) cho thống kê theo thôn / tờ."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except LOI_XLSX:
        return dem_dong_so((), luc=_mtime(path))
    try:
        return dem_dong_so(_dong_so(wb), thua, _mtime(path))
    finally:
        wb.close()


def _dong_so(wb):
    """Dòng có dữ liệu của hai sheet sổ → (tên sheet, {cột của COT_SO: chữ đã cắt khoảng trắng})."""
    for ten in SHEET_SO:
        if ten not in wb.sheetnames:
            continue
        rows = wb[ten].iter_rows(values_only=True)
        hdr = [config.nfc(h) for h in next(rows, ())]
        vt = {c: hdr.index(c) for c in COT_SO if c in hdr}
        for r in rows:
            if all(v in (None, '') for v in r):
                continue
            yield ten, {c: str(r[j]).strip() for c, j in vt.items() if j < len(r) and r[j] is not None}


def dem_dong_so(cac_dong, thua=None, luc=None):
    """Phần đếm của dem_so_theo_doi từ dòng ĐÃ ĐỌC — cac_dong = [(tên sheet trong SHEET_SO, {cột: chữ})]; `luc` = mốc đổi của sổ. Máy
    chủ trung tâm đếm bảng theo_doi_thua bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    out = {'so_thua': 0, 'da_thu_gcn': 0, 'don_da_nop': 0, 'ho_so_gcn': 0, 'ngoai': {'so_thua': 0, 'da_thu_gcn': 0}, 'luc': luc}
    for ten, dong in cac_dong:
        d = out if ten == SHEET_SO[0] else out['ngoai']
        d['so_thua'] += 1

        def o(c):
            return dong.get(c) or ''
        d['da_thu_gcn'] += o('Đã thu GCN') == 'Đã thu GCN'
        if d is out:
            out['don_da_nop'] += bool(o('Đơn ĐKĐĐ'))
            out['ho_so_gcn'] += bool(o('Hồ sơ GCN/GT'))
        if thua is not None and (ma := config.nfc(o('Mã tờ-thửa'))):
            thua[ma] = {'gcn': bool(o('Hồ sơ GCN/GT')) or o('Đã thu GCN') == 'Đã thu GCN',
                        'don': bool(o('Đơn ĐKĐĐ')) or o('Đã thu CCCD') == 'Đã thu CCCD',
                        'xa3': xa_cu(o('Xã 3 cấp')), 'to3': config.chuan_to(o('Số tờ bản đồ (3 cấp)'))}
    return out


def gio_tu_ten_bao_cao(than):
    """Giờ xuất trong tên báo cáo Bước 5: mẫu ISO _yyyy-mm-dd_HHmm (từ 21/12/2026, #1041) và mẫu cũ _dd-mm-yyyy_HHhMM
    đều đọc được; lấy mốc xuất hiện đầu tiên trong tên, ngày không có thật → None (người gọi lùi về mtime)."""
    cac = [(m.start(), True, m) for m in [RE_GIO_TEN_BAO_CAO.search(than)] if m]
    cac += [(m.start(), False, m) for m in [RE_GIO_TEN_BAO_CAO_CU.search(than)] if m]
    if not cac:
        return None
    _, iso, m = min(cac, key=lambda x: x[0])
    a, b, c, h, mi = (int(x) for x in m.groups())
    y, mo, d = (a, b, c) if iso else (c, b, a)
    try:
        return datetime(y, mo, d, h, mi)
    except ValueError:
        return None


def _bao_cao(thu_muc_bao_cao, thu_muc_log):
    """Các báo cáo Bước 5 trong một thư mục (bao_cao/ của phiên hoặc bao_cao_ocr/ của địa bàn — kể cả thư mục ngày của nó,
    config.file_bao_cao): [{'file', 'luc', 'dong', 'dat', 'chua_kiem'}] theo giờ. Giờ: _kiem.json 'thoi_gian' > giờ trong tên file > mtime;
    'dat' None khi không có file kiểm."""
    out = []
    for f in sorted(config.file_bao_cao(thu_muc_bao_cao)):
        if f.name.startswith(('~$', '_')) or f.stem.endswith('_recalc_check'):
            continue
        k = _json(Path(thu_muc_log) / f'{f.stem}_kiem.json')
        luc = _gio(k.get('thoi_gian')) or gio_tu_ten_bao_cao(f.stem)
        kc = k.get('kiem_cong_thuc') or {}
        out.append({'file': f, 'luc': luc or _mtime(f), 'dong': k.get('dong'), 'dat': kc.get('dat') if isinstance(kc, dict) else None,
                    'chua_kiem': k.get('chua_kiem')})
    return sorted(out, key=lambda b: b['luc'] or datetime.min)


# ----------------------------------------------------------------------------
# Một địa bàn
# ----------------------------------------------------------------------------
def duong_dan(dia_ban, root=None):
    return config.duong_dan(root or config.DATA_ROOT, dia_ban, root_mau=config.MAU_ROOT)


def _don_vi_cua_phien(ma, tk, m):
    """Tên thôn của phiên OCR: tong_ket / manifest 'don_vi'; thiếu thì phần sau tiền tố của mã phiên."""
    dv = tk.get('don_vi') or m.get('don_vi')
    if dv:
        return config.nfc(str(dv))
    for tt in (config.PHIEN_OCR_TIEN_TO, config.PHIEN_DDK_TIEN_TO):
        if ma.startswith(tt):
            return ma[len(tt):]
    return ma


# Phân loại Bước 1 chi tiết (09/11/2026, người dùng yêu cầu bảng / biểu đồ đủ các nhóm): nhóm → (sheet có chủ, sheet cần quy chủ) của
# PHAN_LOAI_DAT.xlsx. Cần quy chủ = đất ở / NN chưa có chủ + UBND (UBND + đất của dân) + đất khác. Đã quy chủ = thửa trong sheet cần quy
# chủ đã có tên ở "Thông tin chủ" hoặc "Tên chủ" (quy chủ trên trang Bản đồ, kể cả còn trong nhật ký chưa ghi file) — thửa giữ nguyên
# sheet, không chuyển sang sheet có chủ (người dùng chốt).
NHOM_B1 = (('Đất ở', 'Đất ở - Có chủ', 'Đất ở - Chưa có chủ'), ('Đất nông nghiệp', 'NN - Có chủ', 'NN - Chưa có chủ'),
           ('Đất UBND', None, 'Đất UBND'), ('Đất khác', None, 'Đất khác'))
KHONG_CHU = {'', '#n/a', 'vắng chủ', 'nan', 'none'}       # ô chủ coi như trống (cách Bước 1 đánh dấu chưa có chủ)


def _co_ten(v):
    return config.nfc(str(v if v is not None else '')).strip().casefold() not in KHONG_CHU


def xa_cu(v):
    """Tên xã cũ (cột Xã 3 cấp) gọn để hiện: bỏ tiền tố "Xã " / "Phường " / "Thị trấn "; trống → ''."""
    s = ' '.join(config.nfc(str(v if v is not None else '')).split())
    for tt in ('Xã ', 'Phường ', 'Thị trấn '):
        if s.casefold().startswith(tt.casefold()):
            return s[len(tt):]
    return s


def _doc_sheet(wb, ten, nhat_ky):
    """Một sheet của file Bước 1 (tiêu đề ở dòng 2) → [(Mã tờ-thửa NFC, đã có tên chủ, xã cũ, tờ 3 cấp)]; không có sheet / không có cột
    mã → []. Xã cũ + tờ 3 cấp (cột Xã 3 cấp, Số tờ bản đồ (3 cấp)) là tờ TRƯỚC quy đổi (09/11/2026, trang Tiến độ hiện cả hai cấp)."""
    if ten not in wb.sheetnames:
        return []
    rows = wb[ten].iter_rows(values_only=True)
    next(rows, None)
    hdr = [config.nfc(str(h)) if h is not None else '' for h in next(rows, ())]
    vt = {c: hdr.index(c) for c in ('Mã tờ-thửa', 'Thông tin chủ', 'Tên chủ', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)') if c in hdr}
    if 'Mã tờ-thửa' not in vt:
        return []

    def o(r, c):
        j = vt.get(c)
        return None if j is None or j >= len(r) else r[j]
    out = []
    for r in rows:
        ma = o(r, 'Mã tờ-thửa')
        if ma in (None, ''):
            continue
        out.append(dong_phan_loai(ma, o(r, 'Tên chủ'), o(r, 'Thông tin chủ'), o(r, 'Xã 3 cấp'), o(r, 'Số tờ bản đồ (3 cấp)'), nhat_ky))
    return out


def dong_phan_loai(ma, ten_chu, tt_chu, xa3, to3, nhat_ky):
    """Một thửa của file Bước 1 → (Mã tờ-thửa NFC, đã có tên chủ, xã cũ, tờ 3 cấp); nhật ký quy chủ (bản đồ: Tên chủ; lưu đơn: Thông tin
    chủ) mới hơn file nên phủ lên hai ô chủ."""
    ma = config.nfc(str(ma))
    nk = nhat_ky.get(ma) or {}
    ten_chu, tt_chu = (nk[c] if c in nk else v for c, v in (('Tên chủ', ten_chu), ('Thông tin chủ', tt_chu)))
    return ma, bool(_co_ten(ten_chu) or _co_ten(tt_chu)), xa_cu(xa3), config.chuan_to(to3)


def dem_phan_loai_dong(theo_sheet, thua=None):
    """Phần đếm của dem_phan_loai từ dòng ĐÃ ĐỌC — theo_sheet = {tên sheet: [dong_phan_loai(…)]} (sheet thiếu đếm 0). Máy chủ trung tâm
    đếm bảng phan_loai_thua bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    out = []
    for nhom, sh_co, sh_chua in NHOM_B1:
        co_ds = theo_sheet.get(sh_co) or [] if sh_co else []
        chua_ds = theo_sheet.get(sh_chua) or []
        if thua is not None:
            for ma, _, xa3, to3 in co_ds:
                thua.setdefault(ma, {'can': False, 'quy': True, 'xa3': xa3, 'to3': to3, 'nhom': nhom})
            for ma, quy, xa3, to3 in chua_ds:
                thua.setdefault(ma, {'can': True, 'quy': quy, 'xa3': xa3, 'to3': to3, 'nhom': nhom})
        out.append({'nhom': nhom, 'so_thua': len(co_ds) + len(chua_ds), 'co_chu': len(co_ds), 'can_quy_chu': len(chua_ds),
                    'da_quy_chu': sum(q for _, q, _, _ in chua_ds)})
    return out


def gop_phan_loai(cac_ds):
    """Cộng kết quả dem_phan_loai của nhiều phiên Bước 1 → {'nhom': [...], 'tong': {...}}; không phiên nào → None."""
    gop = None
    for ds in cac_ds:
        if gop is None:
            gop = ds
        else:
            for a, b in zip(gop, ds):
                for k in ('so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu'):
                    a[k] += b[k]
    if gop is None:
        return None
    return {'nhom': gop, 'tong': {k: sum(r[k] for r in gop) for k in ('so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu')}}


def dem_phan_loai(path, nhat_ky=None, thua=None):
    """PHAN_LOAI_DAT.xlsx của một phiên Bước 1 → [{'nhom', 'so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu'}] theo NHOM_B1 (sheet thiếu
    đếm 0); nhat_ky = quy_chu.moi_nhat(...) phủ Tên chủ sửa trên bản đồ / Thông tin chủ tự điền khi lưu đơn chưa ghi file. thua (dict): nhận {Mã tờ-thửa: {'can': thuộc
    sheet cần quy chủ, 'quy': đã có chủ / đã quy chủ, 'xa3': xã cũ, 'to3': tờ 3 cấp, 'nhom': nhóm NHOM_B1}} (thửa lặp giữa sheet giữ lần đầu). File không
    đọc được → None."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except LOI_XLSX:
        return None
    try:
        return dem_phan_loai_dong({sh: _doc_sheet(wb, sh, nhat_ky or {}) for _, *hai in NHOM_B1 for sh in hai if sh}, thua)
    finally:
        wb.close()


def phan_loai_dia_ban(dd, phien, thua=None):
    """Phân loại Bước 1 của địa bàn: cộng dem_phan_loai của mọi phiên Bước 1 (mỗi TDP một phiên) → {'nhom': [...], 'tong': {...}} hay None
    khi không phiên nào đọc được. Nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (chế độ máy) phủ lên."""
    try:
        import quy_chu
        nhat_ky = quy_chu.moi_nhat(quy_chu.doc_nhat_ky(dd['BAN_DO_NHAT_KY']))
    except (OSError, ValueError, KeyError, ImportError):
        nhat_ky = {}
    cac_ds = []
    for p in phien:
        if not p['phan_loai']:
            continue
        try:
            td = config.thu_muc_dot(p['ma'], dd['DOT_DIR'])
        except ValueError:
            continue
        ds = dem_phan_loai(td['PHAN_LOAI'] / config.PHAN_LOAI_FILE, nhat_ky, thua)
        if ds is not None:
            cac_ds.append(ds)
    return gop_phan_loai(cac_ds)


def _so_to(t):
    return (0, int(t)) if str(t).isdigit() else (1, 0)


def theo_to_thon(thua_b1, thua_so, to_thon, thon=()):
    """Thống kê theo tờ bản đồ và thôn (09/11/2026, người dùng yêu cầu: mỗi thôn có danh sách tờ để quy chủ — xem thôn này, tờ này còn bao
    nhiêu thửa cần quy chủ, thu hồ sơ, đơn ĐKĐĐ). thua_b1 = dem_phan_loai(thua=), thua_so = dem_so_theo_doi(thua=), to_thon =
    config.doc_to_thon, thon = mọi thôn của địa bàn (thôn chưa gán tờ vẫn có dòng 0). Chỉ thửa của file Bước 1 (danh sách phân loại);
    thửa chỉ có trong sổ (sheet HỒ SƠ OCR — người dùng chốt 09/11/2026: không cộng vào tổng) ra bảng riêng 'ngoai'. Tờ = phần trước '_'
    của Mã tờ-thửa (tờ BĐĐC 2 cấp); thôn theo to_thon, tờ chưa gán → thôn ''. Mỗi dòng: 'so_thua', 'con_quy_chu' (cần quy chủ chưa có
    tên), 'da_thu_gcn', 'da_nop_don', 'con_ho_so' (đã có chủ / đã quy chủ mà sổ chưa thu GCN, chưa nộp đơn); dòng 'ngoai' chỉ 'so_thua',
    'da_thu_gcn', 'da_nop_don'. Mỗi dòng còn 'to3' = {xã cũ: [tờ 3 cấp]} (tờ TRƯỚC quy đổi của các thửa trong tờ / thôn — người dùng
    yêu cầu 09/11/2026 hiện cả hai cấp). → {'to': [dòng tờ theo số tờ], 'thon': [dòng thôn theo thứ tự thon rồi to_thon, cuối là '' nếu
    có tờ chưa gán, kèm 'to': [tờ]], 'ngoai': {'to': [...], 'thon': [chỉ thôn có thửa]}}."""
    thon_cua = {}
    for th, ds in to_thon.items():
        for t in ds:
            thon_cua.setdefault(config.chuan_to(t), th)

    def to_cua(ma):
        return config.chuan_to(ma.split('_', 1)[0]) if '_' in ma else config.chuan_to(ma)

    def them_to3(r, d):
        if d.get('to3'):
            ds = r['to3'].setdefault(d.get('xa3') or '', [])
            if d['to3'] not in ds:
                ds.append(d['to3'])
    acc, ngoai = {}, {}
    for ma, b in thua_b1.items():
        to = to_cua(ma)
        r = acc.setdefault(to, {'to': to, 'thon': thon_cua.get(to, ''), 'so_thua': 0, 'con_quy_chu': 0, 'da_thu_gcn': 0,
                                'da_nop_don': 0, 'con_ho_so': 0, 'to3': {}})
        s = thua_so.get(ma) or {}
        them_to3(r, b)
        r['so_thua'] += 1
        r['con_quy_chu'] += bool(b['can'] and not b['quy'])
        r['da_thu_gcn'] += bool(s.get('gcn'))
        r['da_nop_don'] += bool(s.get('don'))
        r['con_ho_so'] += bool(b['quy'] and not s.get('gcn') and not s.get('don'))
    for ma, s in thua_so.items():
        if ma in thua_b1:
            continue
        to = to_cua(ma)
        r = ngoai.setdefault(to, {'to': to, 'thon': thon_cua.get(to, ''), 'so_thua': 0, 'da_thu_gcn': 0, 'da_nop_don': 0, 'to3': {}})
        them_to3(r, s)
        r['so_thua'] += 1
        r['da_thu_gcn'] += bool(s.get('gcn'))
        r['da_nop_don'] += bool(s.get('don'))

    def sap(d):
        for r in d.values():
            r['to3'] = {xa: sorted(ds, key=lambda t: _so_to(t) + (t,)) for xa, ds in sorted(r['to3'].items())}
        return sorted(d.values(), key=lambda r: _so_to(r['to']) + (r['to'],))

    def gop_to3(ds):
        out = {}
        for r in ds:
            for xa, to3 in r['to3'].items():
                out.setdefault(xa, [])
                out[xa] += [t for t in to3 if t not in out[xa]]
        return {xa: sorted(v, key=lambda t: _so_to(t) + (t,)) for xa, v in sorted(out.items())}

    def gop(to_rows, cot, moi_thon):
        out = []
        for th in list(dict.fromkeys(list(thon) + list(to_thon))) + ['']:
            ds = [r for r in to_rows if r['thon'] == th]
            if not ds and (not th or not moi_thon):
                continue
            out.append({'thon': th, 'to': [r['to'] for r in ds] if th == '' else list(to_thon.get(th, ())), 'to3': gop_to3(ds),
                        **{k: sum(r[k] for r in ds) for k in cot}})
        return out
    to_rows, ngoai_rows = sap(acc), sap(ngoai)
    return {'to': to_rows, 'thon': gop(to_rows, ('so_thua', 'con_quy_chu', 'da_thu_gcn', 'da_nop_don', 'con_ho_so'), True),
            'ngoai': {'to': ngoai_rows, 'thon': gop(ngoai_rows, ('so_thua', 'da_thu_gcn', 'da_nop_don'), False)}}


def chuoi_to3(to3):
    """{xã cũ: [tờ 3 cấp]} → "Đan Hội: 18-19, 22; Vũ Xá: 5" (xã trống → chỉ dãy tờ)."""
    return '; '.join((f'{xa}: ' if xa else '') + config.chuoi_day_to(ds) for xa, ds in to3.items())


def chuoi_thon_cu(cu):
    """{thôn cũ: [tờ trước quy đổi]} (config.doc_thon_cu) → mỗi thôn cũ một dòng "Triệu: 26-27, 34" (không khai tờ → chỉ tên)."""
    return '\n'.join(ten + (f': {config.chuoi_day_to(ds)}' if ds else '') for ten, ds in cu.items())


def xa_cu_cua_thon_cu(ds, to_2_cap, quy_doi=None):
    """Mục 'xa_cu' của bảng quy đổi tờ ứng với một thôn cũ: ds = tờ của thôn cũ (số tờ xã cũ, trước quy đổi), to_2_cap = tờ 2 cấp của
    thôn mới chứa nó. Là mục đưa được nhiều tờ của thôn cũ nhất vào to_2_cap (bằng nhau → mục đứng trước); địa bàn không có 'xa_cu' /
    không mục nào khớp → None. Sheet tờ bản đồ thôn cũ của báo cáo ngày cũng tra xã cũ bằng hàm này (17/11/2026)."""
    to_2 = {config.chuan_to(t) for t in to_2_cap}
    so = [int(t) for t in ds if str(t).isdigit()]
    khop = [(sum(x['to_tu'] <= t <= x['to_den'] and str(t + x['cong']) in to_2 for t in so), x) for x in (quy_doi or {}).get('xa_cu', ())]
    diem, xa = max(khop, key=lambda k: k[0], default=(0, None))
    return xa if diem else None


def them_to3_thon_cu(to3, cu, to_2_cap, quy_doi=None):
    """Tờ của các thôn cũ gộp vào một thôn chính là tờ 3 cấp của thôn đó (người dùng chốt 11/11/2026: cột Tờ 3 cấp phải đủ như cột Thôn
    cũ — trước chỉ gom từ thửa của file Bước 1 nên thiếu tờ không có thửa mang số 3 cấp và tờ chung hai thôn chỉ tính cho thôn đứng
    trước). to3 = {xã cũ: [tờ 3 cấp]} của dòng thôn, cu = {thôn cũ: [tờ trước quy đổi]}, to_2_cap = tờ 2 cấp của thôn, quy_doi =
    config.QUY_DOI_TO[địa bàn]. Xã cũ của một thôn cũ theo xa_cu_cua_thon_cu; không mục nào khớp → xã ''. → {xã cũ: [tờ]} đã gộp, xếp
    như theo_to_thon."""
    out = {xa: list(ds) for xa, ds in to3.items()}
    for ds in cu.values():
        xa = xa_cu_cua_thon_cu(ds, to_2_cap, quy_doi)
        tro = out.setdefault(xa['ten'] if xa else '', [])
        tro += [t for t in ds if t not in tro]
    return {xa: sorted(v, key=lambda t: _so_to(t) + (t,)) for xa, v in sorted(out.items()) if v}


def _thua_buoc1(log):
    """Thửa Bước 1 của một phiên từ phan_loai.json (người dùng chốt 09/11/2026: tính CẢ thửa UBND — trước chỉ `ket_qua.tong_hop`, là số
    sau khi tách UBND, Cẩm Lý 21 517 thay vì 28 631): 'so_thua' = tong_hop + ubnd; 'co_chu' = Đất ở + Đất nông nghiệp có chủ
    (`buoc.phan_loai`; đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ); 'can_quy_chu' = phần còn lại (Ở / NN chưa có chủ + UBND + Đất khác);
    log cũ không có `buoc.phan_loai` → hai số sau None."""
    kq = log.get('ket_qua') if isinstance(log.get('ket_qua'), dict) else {}
    tong, ubnd = kq.get('tong_hop'), kq.get('ubnd')
    if not isinstance(tong, int):
        return {'so_thua': None, 'co_chu': None, 'can_quy_chu': None}
    so_thua = tong + (ubnd if isinstance(ubnd, int) else 0)
    pl = (log.get('buoc') or {}).get('phan_loai') if isinstance(log.get('buoc'), dict) else None
    if not isinstance(pl, dict):
        return {'so_thua': so_thua, 'co_chu': None, 'can_quy_chu': None}
    co_chu = sum(int((pl.get(l) or {}).get('co_chu') or 0) for l in ('Đất ở', 'Đất nông nghiệp'))
    return {'so_thua': so_thua, 'co_chu': co_chu, 'can_quy_chu': so_thua - co_chu}


def phien_trong(ma):
    """Khuôn một phiên của cac_phien, chưa có bước nào."""
    return {'ma': ma, 'loai': None, 'don_vi': '', 'ho_so': 0, 'dang_chay': False, 'lan_chay': [], 'ocr_luc': None,
            'ra_soat': None, 'ra_soat_luc': None, 'bao_cao': [], 'phan_loai': None, 'ma_da_kiem': set()}


def dien_ocr(p, tk, m, co_tong_ket, dem_ho_so, luc_du_phong):
    """Điền phần Bước 4 của phiên `p` từ tong_ket / manifest ĐÃ ĐỌC (dict; thiếu → {}): loại (ocr / ddk theo tiền tố mã phiên), thôn, số
    hồ sơ (tong_ket 'ho_so', thiếu thì dem_ho_so()), các lần chạy, giờ OCR xong (thiếu trong tong_ket → luc_du_phong); chưa có tong_ket
    = đang chạy. Máy chủ trung tâm điền từ bảng phien_ocr bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    p['loai'] = 'ddk' if p['ma'].startswith(config.PHIEN_DDK_TIEN_TO) else 'ocr'
    p['don_vi'] = _don_vi_cua_phien(p['ma'], tk, m)
    p['dang_chay'] = not co_tong_ket
    p['ho_so'] = tk['ho_so'] if isinstance(tk.get('ho_so'), int) else dem_ho_so()
    p['lan_chay'] = [(g, int(lc.get('ho_so_moi') or 0)) for lc in (tk.get('lan_chay') or m.get('lan_chay') or [])
                     if isinstance(lc, dict) and (g := _gio(lc.get('thoi_gian')))]
    p['ocr_luc'] = _gio(tk.get('ocr_ket_thuc') or tk.get('thoi_gian')) or luc_du_phong


def cac_phien(dd):
    """Mọi phiên trong dot/ của địa bàn có Bước 1 hoặc Bước 4: [{'ma', 'loai' ('phan_loai' | 'ocr' | 'ddk'), 'don_vi', 'ho_so', 'dang_chay',
    'lan_chay' [(datetime, hồ sơ mới)], 'ocr_luc', 'ra_soat' {...} | None, 'ra_soat_luc', 'bao_cao' [...], 'phan_loai' {'luc', 'so_thua', 'co_chu', 'can_quy_chu'} | None,
    'ma_da_kiem' {mã hồ sơ có dòng Đã kiểm trong ra_soat.xlsx — đếm chờ bàn giao}}]."""
    out = []
    for d in _thu_muc_con(dd['DOT_DIR']) if dd.get('DOT_DIR') else []:
        try:
            td = config.thu_muc_dot(d.name, dd['DOT_DIR'])
        except ValueError:
            continue
        p = phien_trong(d.name)
        f1 = td['PHAN_LOAI'] / config.PHAN_LOAI_FILE
        if f1.is_file():
            log = _json(td['PHAN_LOAI'] / 'phan_loai.json')
            p['loai'] = 'phan_loai'
            p['don_vi'] = config.nfc(str(log.get('tdp') or ''))
            p['phan_loai'] = {'luc': _gio(log.get('thoi_gian')) or _mtime(f1), **_thua_buoc1(log)}
        if td['MANIFEST'].is_file() or td['TONG_KET'].is_file() or td['HO_SO'].is_dir():
            dien_ocr(p, _json(td['TONG_KET']), _json(td['MANIFEST']), td['TONG_KET'].is_file(), lambda: len(_thu_muc_con(td['HO_SO'])),
                     _mtime(td['TONG_KET']) or _mtime(td['HO_SO']))
            if td['RA_SOAT'].is_file():
                p['ra_soat'] = dem_trang_thai_ra_soat(td['RA_SOAT'], p['ma_da_kiem'])
                p['ra_soat_luc'] = _mtime(td['RA_SOAT'])
            p['bao_cao'] = _bao_cao(td['BAO_CAO'], td['LOG'])
        if p['loai']:
            out.append(p)
    return out


def ho_so_nguon(dd):
    """{thôn: số thư mục hồ sơ} trong dau_vao/ho_so_quet/<thôn>/ (bỏ thư mục _cu_…); PDF rời ngay trong thư mục thôn không tính."""
    return {t.name: len(_thu_muc_con(t)) for t in _thu_muc_con(dd['INPUT_HO_SO'])} if dd.get('INPUT_HO_SO') else {}


def viec_tiep_theo(thon):
    """Câu 'việc tiếp theo' của một dòng thôn (từ theo_thon) — tiếng Việt, chỉ trỏ trang, không lệnh."""
    if thon['dang_chay']:
        return 'Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR.'
    if not thon['da_ocr']:
        return f'{thon["ho_so"]} hồ sơ chưa OCR — chạy Bước 4 ở trang Chạy bước OCR.' if thon['ho_so'] else 'Chưa có hồ sơ quét.'
    cau = []
    if thon['ho_so'] > thon['da_ocr']:
        cau.append(f'{thon["ho_so"] - thon["da_ocr"]} hồ sơ mới chưa OCR — chạy Bước 4.')
    if thon['chua_kiem']:
        cau.append(f'Rà soát {thon["chua_kiem"]} dòng Chưa kiểm ở trang Rà soát OCR.')
    if not thon['bao_cao']:
        cau.append('Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR.' if thon['chua_kiem'] else
                   'Đã rà soát xong — xuất báo cáo Bước 5 ở trang Chạy bước OCR.')
    else:
        bc = thon['bao_cao']
        cho = thon.get('cho_ban_giao')           # sổ bàn giao (14/11/2026); None = không có số liệu sổ → câu như trước
        if bc['dat'] is False:
            cau.append('Báo cáo gần nhất chưa đạt — sửa rồi xuất lại Bước 5.')
        elif cho:
            cau.append(f'Còn {cho} hồ sơ đã kiểm chờ bàn giao — xuất Bước 5 (Phạm vi: chỉ hồ sơ chưa bàn giao), mang đi rồi bấm '
                       'Đánh dấu đã bàn giao ở bảng Báo cáo đã xuất.')
        elif thon['ra_soat_luc'] and bc['luc'] and thon['ra_soat_luc'] > bc['luc'] + timedelta(minutes=1):
            cau.append('Bảng rà soát sửa sau lần xuất báo cáo — xuất lại Bước 5 để báo cáo và sổ theo kịp.')
        elif cho == 0 and thon.get('da_ban_giao') and not cau:
            cau.append(f'Đã bàn giao hết {thon["da_ban_giao"]} hồ sơ đã kiểm.')
        elif not cau:
            cau.append('Báo cáo đạt — bàn giao file và thư mục hồ sơ.')
    return ' '.join(cau)


def so_ban_giao(dd):
    """Sổ bàn giao báo cáo Bước 5 của địa bàn (scripts/ban_giao.py, 14/11/2026) → ({khoa mã hồ sơ: lần bàn giao mới nhất} | None khi chưa
    có sổ, câu lỗi | ''). Sổ hỏng → (None, câu) — trang chỉ cảnh báo."""
    import ban_giao                              # scripts/ trong sys.path qua core.paths
    p = ban_giao.duong_dan(dd)
    if not p.exists():
        return None, ''
    try:
        return ban_giao.theo_ma(ban_giao.doc(p)), ''
    except ValueError as e:
        return None, str(e)


def theo_thon(dd, phien=None, so_bg=None):
    """Mỗi thôn (thon.json + thôn có thư mục hồ sơ / phiên OCR) một dòng: {'thon', 'ho_so', 'da_ocr', 'dang_chay', 'dong', 'da_kiem',
    'chua_kiem', 'loai_bo', 'bao_cao' (gần nhất | None), 'so_bao_cao', 'ra_soat_luc', 'ocr_luc', 'phien' [mã], 'don' {'ho_so', 'dong',
    'da_kiem', 'chua_kiem'} | None, 'da_ban_giao', 'cho_ban_giao', 'viec'}. Phiên đơn ĐKĐĐ (ddk_) ghi riêng ở 'don', không cộng vào hồ sơ
    GCN. so_bg (so_ban_giao, 14/11/2026): 'da_ban_giao' = hồ sơ trong sổ thuộc thôn (cột Thôn của sổ, hoặc Phiên là ocr_ / ddk_ của
    thôn), 'cho_ban_giao' = hồ sơ có dòng Đã kiểm ở phiên ocr_ / ddk_ của thôn mà chưa có trong sổ; so_bg None → cả hai None."""
    return theo_thon_tu(config.doc_thon(dd['THON_PATH']), ho_so_nguon(dd), cac_phien(dd) if phien is None else phien, so_bg)


def theo_thon_tu(ds_thon, nguon, phien, so_bg=None):
    """Phần tính của theo_thon từ dữ liệu ĐÃ ĐỌC: ds_thon = thôn khai của địa bàn (config.doc_thon), nguon = ho_so_nguon, phien =
    cac_phien. Máy chủ trung tâm tính từ CSDL bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    import ban_giao
    ten = {}                                     # chuan_tdp → tên hiện (thứ tự: thon.json, thư mục nguồn, phiên)
    for t in list(ds_thon) + list(nguon) + [p['don_vi'] for p in phien if p['loai'] in ('ocr', 'ddk')]:
        if t:
            ten.setdefault(config.chuan_tdp(t), t)
    out = []
    for k, t in ten.items():
        r = {'thon': t, 'ho_so': sum(n for tn, n in nguon.items() if config.chuan_tdp(tn) == k), 'da_ocr': 0, 'dang_chay': False,
             'dong': 0, 'da_kiem': 0, 'chua_kiem': 0, 'loai_bo': 0, 'bao_cao': None, 'so_bao_cao': 0, 'ra_soat_luc': None,
             'ocr_luc': None, 'phien': [], 'don': None}
        for p in phien:
            if p['loai'] not in ('ocr', 'ddk') or config.chuan_tdp(p['don_vi']) != k:
                continue
            r['phien'].append(p['ma'])
            rs = p['ra_soat'] or {}
            if p['loai'] == 'ddk':
                r['don'] = {'ho_so': p['ho_so'], 'dong': rs.get('dong', 0), 'da_kiem': rs.get(DA_KIEM, 0) + rs.get(LOAI_BO, 0),
                            'chua_kiem': rs.get(CHUA_KIEM, 0), 'bao_cao': p['bao_cao'][-1] if p['bao_cao'] else None}
                continue
            r['da_ocr'] += p['ho_so']
            r['dang_chay'] |= p['dang_chay']
            r['dong'] += rs.get('dong', 0)
            r['da_kiem'] += rs.get(DA_KIEM, 0)
            r['chua_kiem'] += rs.get(CHUA_KIEM, 0)
            r['loai_bo'] += rs.get(LOAI_BO, 0)
            r['so_bao_cao'] += len(p['bao_cao'])
            if p['bao_cao'] and (r['bao_cao'] is None or (p['bao_cao'][-1]['luc'] or datetime.min) > (r['bao_cao']['luc'] or datetime.min)):
                r['bao_cao'] = p['bao_cao'][-1]
            for kh in ('ra_soat_luc', 'ocr_luc'):
                if p[kh] and (r[kh] is None or p[kh] > r[kh]):
                    r[kh] = p[kh]
        r['da_ban_giao'] = r['cho_ban_giao'] = None
        if so_bg is not None:
            ph = set(r['phien'])
            r['da_ban_giao'] = sum(1 for d in so_bg.values() if config.chuan_tdp(d.get('thon') or '') == k or d.get('phien') in ph)
            kiem = {ban_giao.khoa(m) for p in phien if p['ma'] in ph for m in p.get('ma_da_kiem') or ()}
            r['cho_ban_giao'] = len(kiem - set(so_bg))
        r['viec'] = viec_tiep_theo(r)
        out.append(r)
    return out


def tinh(dia_ban, root=None):
    """Số liệu tiến độ đầy đủ của một địa bàn → {'dia_ban', 'ten', 'phien', 'thon', 'so' (dem_so_theo_doi | None), 'bao_cao_gom'
    [báo cáo trong bao_cao_ocr/], 'tong' {... 'da_ban_giao', 'cho_ban_giao' — sổ bàn giao, None khi chưa có sổ}, 'loi_ban_giao' (câu khi
    sổ bàn giao hỏng), 'phan_loai' (phan_loai_dia_ban | None — các nhóm Bước 1 và đã quy chủ, 09/11/2026),
    'theo_to' (theo_to_thon | None — còn quy chủ / thu hồ sơ / đơn theo tờ bản đồ và thôn; thêm 'thon_cu' = config.doc_thon_cu, 'to3'
    của dòng thôn gộp thêm tờ của thôn cũ — them_to3_thon_cu),
    'su_kien' [...] (xem su_kien), 'cap_nhat' datetime | None (mốc mới nhất trong các nguồn), 'co_du_lieu' bool}."""
    dd = duong_dan(dia_ban, root)
    phien = cac_phien(dd)
    so_bg, loi_bg = so_ban_giao(dd)
    thon = theo_thon(dd, phien, so_bg)
    thua_so, thua_b1 = {}, {}
    so = dem_so_theo_doi(dd['THEO_DOI_PATH'], thua_so)
    gom = _bao_cao(dd['BAO_CAO_OCR_DIR'], Path(dd['BAO_CAO_OCR_DIR']) / 'log')
    chi_tiet = phan_loai_dia_ban(dd, phien, thua_b1)
    theo_to = theo_to_dia_ban(thua_b1, thua_so, config.doc_to_thon(dd['THON_PATH']), config.doc_thon(dd['THON_PATH']),
                              config.doc_thon_cu(dd['THON_PATH']), config.quy_doi_to(dia_ban, dd['DIA_BAN_PATH']))
    return tong_hop(dd['DIA_BAN'], ' › '.join(config.ten_co_dau(dd['DIA_BAN'], root=root or config.DATA_ROOT)), phien, thon, so, gom,
                    chi_tiet, theo_to, so_bg, loi_bg)


def theo_to_dia_ban(thua_b1, thua_so, to_thon, ds_thon, thon_cu, quy_doi):
    """Khối 'theo_to' của tinh() từ dữ liệu ĐÃ ĐỌC: theo_to_thon + 'thon_cu' (thôn cũ gộp vào từng thôn — config.doc_thon_cu,
    11/11/2026) + tờ của thôn cũ gộp vào 'to3' của dòng thôn (quy_doi = config.quy_doi_to của địa bàn). Không thửa nào → None."""
    if not (thua_b1 or thua_so):
        return None
    theo_to = theo_to_thon(thua_b1, thua_so, to_thon, ds_thon)
    theo_to['thon_cu'] = thon_cu
    for r in theo_to['thon']:                                          # tờ của thôn cũ = tờ 3 cấp của thôn
        if thon_cu.get(r['thon']):
            r['to3'] = them_to3_thon_cu(r['to3'], thon_cu[r['thon']], r['to'], quy_doi)
    return theo_to


def tong_hop(dia_ban, ten, phien, thon, so, gom, chi_tiet, theo_to, so_bg, loi_bg=''):
    """Kết quả của tinh() từ các phần ĐÃ TÍNH (phien = cac_phien, thon = theo_thon, so = dem_so_theo_doi, gom = báo cáo gom cả xã,
    chi_tiet = phan_loai_dia_ban, theo_to = theo_to_dia_ban, so_bg = so_ban_giao). Máy chủ trung tâm dựng các phần đó từ CSDL rồi gọi
    chính hàm này (trung_tam/routers/tien_do.py)."""
    pl = [p['phan_loai'] for p in phien if p['phan_loai']]
    tong = {'thua_buoc1': sum(x['so_thua'] or 0 for x in pl) or None,
            'b1_da_quy_chu': chi_tiet['tong']['da_quy_chu'] if chi_tiet else None,
            'b1_co_chu': sum(x['co_chu'] or 0 for x in pl) if any(x['co_chu'] is not None for x in pl) else None,
            'b1_can_quy_chu': sum(x['can_quy_chu'] or 0 for x in pl) if any(x['can_quy_chu'] is not None for x in pl) else None,
            'ho_so': sum(t['ho_so'] for t in thon),
            'da_ocr': sum(t['da_ocr'] for t in thon), 'dong': sum(t['dong'] for t in thon), 'da_kiem': sum(t['da_kiem'] for t in thon),
            'chua_kiem': sum(t['chua_kiem'] for t in thon), 'loai_bo': sum(t['loai_bo'] for t in thon),
            'so_bao_cao': sum(t['so_bao_cao'] for t in thon) + len(gom),
            'thon_co_bao_cao': sum(1 for t in thon if t['bao_cao']), 'so_thon': len(thon),
            'don_ho_so': sum(t['don']['ho_so'] for t in thon if t['don']),
            'don_chua_kiem': sum(t['don']['chua_kiem'] for t in thon if t['don']),
            'so_thua': so['so_thua'] if so else None, 'da_thu_gcn': so['da_thu_gcn'] if so else None,
            'don_da_nop': so['don_da_nop'] if so else None,
            'ngoai_so_thua': so['ngoai']['so_thua'] if so else None, 'ngoai_da_thu_gcn': so['ngoai']['da_thu_gcn'] if so else None,
            # sổ bàn giao (14/11/2026): None khi chưa có sổ / sổ hỏng; đã bàn giao = mọi hồ sơ trong sổ (cả thôn đã bỏ khỏi danh sách)
            'da_ban_giao': len(so_bg) if so_bg is not None else None,
            'cho_ban_giao': sum(t['cho_ban_giao'] for t in thon) if so_bg is not None else None}
    moc = [x['luc'] for x in pl] + [t['ocr_luc'] for t in thon] + [t['ra_soat_luc'] for t in thon] + \
          [b['luc'] for t in thon for b in ([t['bao_cao']] if t['bao_cao'] else [])] + [b['luc'] for b in gom] + ([so['luc']] if so else [])
    moc = [m for m in moc if m]
    return {'dia_ban': dia_ban, 'ten': ten, 'phien': phien,
            'thon': thon, 'so': so, 'bao_cao_gom': gom, 'tong': tong, 'phan_loai': chi_tiet, 'theo_to': theo_to, 'su_kien': su_kien(phien, gom), 'cap_nhat': max(moc) if moc else None,
            'co_du_lieu': bool(phien or so or thon), 'loi_ban_giao': loi_bg}


def tong_quan(root=None):
    """tinh() cho mọi địa bàn trong data/ (config.liet_ke_dia_ban), theo tên."""
    return [tinh(db, root) for db in config.liet_ke_dia_ban(root or config.DATA_ROOT)]


# ----------------------------------------------------------------------------
# Chuỗi thời gian: sự kiện có mốc giờ và gom theo kỳ
# ----------------------------------------------------------------------------
def su_kien(phien, bao_cao_gom=()):
    """Sự kiện có mốc giờ → [{'luc': datetime, 'loai': 'ocr' | 'bao_cao' | 'phan_loai', 'thon': tên, 'so': n}]. 'ocr': mỗi lần chạy Bước
    4 (hồ sơ mới; phiên đơn ĐKĐĐ ghi thôn '<thôn> (đơn)'); 'bao_cao': mỗi lần xuất báo cáo Bước 5 (so = 1 — cùng một phiên xuất lại
    nhiều lần là cùng những dòng đó, không cộng dòng); 'phan_loai': mỗi phiên Bước 1 (số thửa). Báo cáo gom cả xã ghi thôn '(cả xã)'."""
    out = []
    for p in phien:
        thon = p['don_vi'] + (' (đơn)' if p['loai'] == 'ddk' else '')
        for luc, n in p['lan_chay']:
            if n:
                out.append({'luc': luc, 'loai': 'ocr', 'thon': thon, 'so': n})
        for b in p['bao_cao']:
            if b['luc']:
                out.append({'luc': b['luc'], 'loai': 'bao_cao', 'thon': thon, 'so': 1})
        if p['phan_loai'] and p['phan_loai']['luc']:
            out.append({'luc': p['phan_loai']['luc'], 'loai': 'phan_loai', 'thon': p['don_vi'] or '(cả xã)', 'so': p['phan_loai']['so_thua'] or 0})
    for b in bao_cao_gom:
        if b['luc']:
            out.append({'luc': b['luc'], 'loai': 'bao_cao', 'thon': '(cả xã)', 'so': 1})
    return sorted(out, key=lambda e: e['luc'])


def dau_ky(ngay, ky):
    """Ngày đầu kỳ chứa `ngay`: tuần = thứ Hai, tháng = mùng 1."""
    ngay = ngay.date() if isinstance(ngay, datetime) else ngay
    return ngay - timedelta(days=ngay.weekday()) if ky == 'tuan' else ngay.replace(day=1)


def nhan_ky(dau, ky):
    """Nhãn kỳ cho trục: tuần 'T45 · 02/11' (số tuần ISO + thứ Hai), tháng '11/2026'."""
    return f'T{dau.isocalendar()[1]:02d} · {dau:%d/%m}' if ky == 'tuan' else f'{dau:%m/%Y}'


def cac_ky(tu, den, ky):
    """Mọi kỳ từ kỳ chứa `tu` tới kỳ chứa `den` (kể cả kỳ không có sự kiện, để trục không nhảy cóc)."""
    d, cuoi, out = dau_ky(tu, ky), dau_ky(den, ky), []
    while d <= cuoi:
        out.append(d)
        d = d + timedelta(days=7) if ky == 'tuan' else (d.replace(month=d.month + 1) if d.month < 12 else d.replace(year=d.year + 1, month=1))
    return out


def gom(su_kien, loai, ky, den=None):
    """Sự kiện một loại gom theo kỳ và thôn → {'ky': [nhãn kỳ…], 'thon': [tên…], 'bang': [{'Kỳ', 'Thôn', 'Số'}…] (mọi kỳ × mọi thôn, 0 khi
    không có), 'cong_don': [(nhãn kỳ, tổng cộng dồn)]}; không có sự kiện → None. den: ngày cuối trục (mặc định hôm nay)."""
    sk = [e for e in su_kien if e['loai'] == loai]
    if not sk:
        return None
    den = den or datetime.now(timezone(timedelta(hours=7))).date()
    ks = cac_ky(min(e['luc'] for e in sk), max(den, max(e['luc'] for e in sk).date()), ky)
    thon = sorted({e['thon'] for e in sk}, key=str.casefold)
    dem = Counter()
    for e in sk:
        dem[(dau_ky(e['luc'], ky), e['thon'])] += e['so']
    bang = [{'Kỳ': nhan_ky(k, ky), 'Thôn': t, 'Số': dem[(k, t)]} for k in ks for t in thon]
    cong, tong = [], 0
    for k in ks:
        tong += sum(dem[(k, t)] for t in thon)
        cong.append((nhan_ky(k, ky), tong))
    return {'ky': [nhan_ky(k, ky) for k in ks], 'thon': thon, 'bang': bang, 'cong_don': cong}


# ----------------------------------------------------------------------------
# Mốc chụp hàng ngày cho số không có mốc giờ (rà soát, sổ theo dõi)
# ----------------------------------------------------------------------------
def thu_muc_moc(dd):
    return Path(dd['DIA_BAN_DIR']) / THU_MUC_MOC


def chup_moc(kq, root=None, hom_nay=None):
    """Ghi mốc hôm nay của địa bàn (kq = tinh()) vào <địa bàn>/tien_do/moc_<ngày>.json: {'luc', 'tong' {da_kiem, chua_kiem, loai_bo, dong,
    da_ocr, da_thu_gcn, don_da_nop, so_thua (sheet THEO DÕI), ngoai_so_thua, ngoai_da_thu_gcn (sheet HỒ SƠ OCR)}, 'thon' {tên: {da_kiem,
    chua_kiem, da_ocr}}}. Cùng ngày ghi đè (giữ bản mới nhất trong
    ngày); không có dữ liệu thì không ghi. Trả về đường dẫn đã ghi hoặc None. Lỗi ghi (ổ chỉ đọc) bỏ qua — trang vẫn hiện số liệu."""
    if not kq['co_du_lieu']:
        return None
    hom_nay = hom_nay or datetime.now(timezone(timedelta(hours=7))).date()
    tm = thu_muc_moc(duong_dan(kq['dia_ban'], root))
    try:
        f = tm / f'moc_{hom_nay:%Y-%m-%d}.json'
        config.ghi_json(f, noi_dung_moc(kq))     # ghi tạm + os.replace: lỗi giữa chừng không để mốc cụt (doc_moc bỏ cả ngày đó)
        return f
    except OSError:
        return None


def noi_dung_moc(kq, luc=None):
    """Nội dung một mốc chụp của địa bàn (kq = tinh()) — phần của chup_moc không đụng file; `luc` = giờ chụp (mặc định giờ máy). Máy chủ
    trung tâm ghi chính nội dung này vào bảng tien_do_moc (trung_tam/routers/tien_do.py)."""
    t = kq['tong']
    return {'luc': (luc or datetime.now()).isoformat(timespec='seconds'),
            'tong': {k: t[k] for k in ('da_kiem', 'chua_kiem', 'loai_bo', 'dong', 'da_ocr', 'da_thu_gcn', 'don_da_nop', 'so_thua',
                                       'ngoai_so_thua', 'ngoai_da_thu_gcn', 'b1_da_quy_chu')},
            'thon': {r['thon']: {'da_kiem': r['da_kiem'], 'chua_kiem': r['chua_kiem'], 'da_ocr': r['da_ocr']} for r in kq['thon']}}


def doc_moc(dd):
    """Mọi mốc đã chụp của địa bàn → [(date, dict)] theo ngày; file hỏng bỏ qua."""
    tm, out = thu_muc_moc(dd), []
    for f in sorted(tm.glob('moc_*.json')) if tm.is_dir() else []:
        try:
            ngay = date.fromisoformat(f.stem[4:])
        except ValueError:
            continue
        d = _json(f)
        if d.get('tong'):
            out.append((ngay, d))
    return out


CHI_SO_MOC = (('da_kiem', 'Dòng đã kiểm'), ('da_thu_gcn', 'Thửa đã thu GCN (sổ)'), ('don_da_nop', 'Thửa đã nộp đơn ĐKĐĐ (sổ)'),
              ('da_ocr', 'Hồ sơ đã OCR'), ('b1_da_quy_chu', 'Thửa đã quy chủ (Bước 1)'))


def chuoi_moc(moc, ky):
    """Mốc đã chụp → chuỗi theo ngày và bảng tăng theo kỳ: {'ngay': [{'Ngày': date, <nhãn chỉ số>: n…}], 'ky': [{'Kỳ', <nhãn>: tăng trong
    kỳ…}]} — tăng = mốc cuối kỳ trừ mốc cuối kỳ trước (kỳ đầu so với 0 không có nghĩa → so với chính mốc đầu, bằng 0). Rỗng → None."""
    if not moc:
        return None
    ngay = [{'Ngày': n, **{nh: (d['tong'].get(k) or 0) for k, nh in CHI_SO_MOC}} for n, d in moc]
    cuoi = {}
    for n, d in moc:                                      # mốc cuối của mỗi kỳ
        cuoi[dau_ky(n, ky)] = d['tong']
    truoc, bang = None, []
    for k in cac_ky(moc[0][0], moc[-1][0], ky):
        t = cuoi.get(k)
        if t is None:
            continue
        bang.append({'Kỳ': nhan_ky(k, ky), **{nh: (t.get(c) or 0) - ((truoc or t).get(c) or 0) for c, nh in CHI_SO_MOC}})
        truoc = t
    return {'ngay': ngay, 'ky': bang}


def dau_vet(dia_ban, root=None):
    """Mốc đổi của dữ liệu địa bàn — khóa nhớ đệm của trang: mtime sổ, thư mục nguồn, từng thư mục phiên và tong_ket / ra_soat / bao_cao
    bên trong (vài chục stat, không đọc file)."""
    dd = duong_dan(dia_ban, root)
    import ban_giao
    ds = [dd['THEO_DOI_PATH'], dd['INPUT_HO_SO'], dd['THON_PATH'], dd['BAO_CAO_OCR_DIR'], dd['DOT_DIR'], ban_giao.duong_dan(dd)]   # + sổ bàn giao
    if dd.get('BAO_CAO_OCR_DIR'):            # báo cáo gom nằm trong thư mục ngày: mỗi lần xuất ghi file kiểm vào bao_cao_ocr/log/
        ds.append(Path(dd['BAO_CAO_OCR_DIR']) / 'log')
    for d in _thu_muc_con(dd['DOT_DIR']) if dd.get('DOT_DIR') else []:
        ds += [d, d / 'tong_ket.json', d / 'manifest.json', config.bang_ra_soat(d), d / 'bao_cao', d / 'log', d / 'phan_loai' / config.PHAN_LOAI_FILE]
    out = []
    for p in ds:
        try:
            out.append((str(p), Path(p).stat().st_mtime))
        except OSError:
            pass
    return tuple(out)
