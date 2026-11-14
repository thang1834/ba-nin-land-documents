"""
Sổ bàn giao báo cáo Bước 5 (14/11/2026, người dùng: "sau mỗi lần tạo báo cáo … tôi sẽ mang đi bàn giao. Tất nhiên có những lần tôi sẽ
chưa bàn giao nhưng vẫn tạo báo cáo … Những cái bàn giao rồi thì lần sau không bàn giao nữa").

- Sổ: data/<địa bàn>/ban_giao/so_ban_giao.xlsx, sheet "Bàn giao", mỗi dòng một HỒ SƠ đã bàn giao (cột COT). Một hồ sơ bàn giao lại
  (bản bổ sung) thì thêm dòng mới — dòng mới nhất theo "Ghi lúc" là lần bàn giao hiện hành của hồ sơ.
- Xuất báo cáo KHÔNG tính là bàn giao: người dùng bấm "Đánh dấu đã bàn giao" cho từng báo cáo (giao diện, trang Chạy bước OCR) → mọi
  hồ sơ trong báo cáo vào sổ (ghi_bao_cao); "Bỏ đánh dấu" xóa các dòng của báo cáo đó (bo_bao_cao).
- Bước 5 (5_export_ocr_report.py) mặc định bỏ hồ sơ đã có trong sổ (như danh sách đã làm — Biểu 1), --ke-ca-da-ban-giao xuất cả,
  --chi-sua-sau-ban-giao chỉ xuất hồ sơ đã bàn giao mà bảng rà soát đổi sau đó (bản bổ sung).
- "Dấu nội dung" (dau_ho_so) của một hồ sơ = băm các dòng của hồ sơ trong bảng rà soát (ID dòng, trạng thái, mọi cột dữ liệu báo cáo; không
  tính ghi chú người kiểm). Bước 5 ghi dấu lúc xuất vào <tên báo cáo>_kiem.json ("ho_so"), đánh dấu bàn giao chép dấu đó vào sổ; dấu hiện
  tại khác dấu trong sổ → hồ sơ "sửa sau bàn giao". Báo cáo xuất trước 14/11/2026 không có dấu: danh sách hồ sơ đọc ở sheet DoiChieu
  (dòng có STT), không xét sửa sau bàn giao.
Kho Drive (14/11/2026): sổ là file xlsx (không phải Google Sheet) cùng đường dẫn logic <địa bàn>/ban_giao/so_ban_giao.xlsx — giao diện đọc /
ghi qua core/kho_ui (doc_so_ban_giao / sua_so_ban_giao: đọc bản mới nhất, sửa bằng them_bao_cao / bo_khoi, ghi kèm kiểm phiên bản), bộ
chạy Bước 5 kéo sổ về vùng tạm (kho/ke_hoach keo_neu_co) nên script đọc như chế độ máy. Lịch sử thay cho sao_luu/: phiên bản của file trên Drive.
"""

import hashlib
import io
import json
import os
import platform
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl

import config
from ocr import review

SHEET = 'Bàn giao'
FILE = 'so_ban_giao.xlsx'
COT = ['Mã hồ sơ', 'Phiên', 'Thôn', 'Báo cáo', 'Ngày bàn giao', 'Ghi chú', 'Số dòng', 'Dấu nội dung', 'Ghi lúc', 'Máy']
KHOA = {'Mã hồ sơ': 'ma', 'Phiên': 'phien', 'Thôn': 'thon', 'Báo cáo': 'bao_cao', 'Ngày bàn giao': 'ngay', 'Ghi chú': 'ghi_chu',
        'Số dòng': 'dong', 'Dấu nội dung': 'dau', 'Ghi lúc': 'luc', 'Máy': 'may'}
COT_DU_LIEU = [c for c, _ in review.DATA_COLUMNS]


def duong_dan(dd=None):
    """Đường dẫn sổ của địa bàn (dd: config.duong_dan / can_dia_ban; None = địa bàn đang chọn)."""
    return Path((dd or config.can_dia_ban())['DIA_BAN_DIR']) / 'ban_giao' / FILE


def khoa(ma):
    return config.khoa_ma_ho_so(ma)


def _chu(v):
    if v in (None, ''):
        return ''
    if isinstance(v, datetime):
        return v.isoformat(timespec='seconds')
    if isinstance(v, date):
        return v.isoformat()
    return config.nfc(str(v)).strip()


# ---------------------------------------------------------------- dấu nội dung
def dau_ho_so(reviewed):
    """Dòng bảng rà soát (review.read_review, full hay không) → {mã hồ sơ: dấu}. Dòng không có mã bỏ qua."""
    theo = {}
    for r in reviewed:
        ma = r.get('_ma_ho_so')
        if ma:
            theo.setdefault(ma, []).append([_chu(r.get('_id')), _chu(r.get('_trang_thai'))] + [_chu(r.get(c)) for c in COT_DU_LIEU])
    return {ma: hashlib.sha1(json.dumps(sorted(ds), ensure_ascii=False).encode('utf-8')).hexdigest()[:16] for ma, ds in theo.items()}


# ---------------------------------------------------------------- đọc / ghi sổ
CAU_SAO_LUU = 'lấy bản trong ban_giao/sao_luu/ của địa bàn (kho Drive: Quản lý phiên bản của file trên Drive)'


def doc(path):
    """→ [dict theo KHOA]; chưa có sổ → []. Hỏng / thiếu sheet / thiếu cột → ValueError nêu cách sửa."""
    path = Path(path)
    return doc_noi_dung(path.read_bytes()) if path.exists() else []


def doc_noi_dung(nd):
    """Sổ dạng bytes xlsx (máy: đọc file; kho Drive: tải về — 14/11/2026) → [dict theo KHOA]. Hỏng → ValueError nêu cách sửa."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(nd), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 — file hỏng / không phải xlsx: một câu cho người dùng
        raise ValueError(f'Sổ bàn giao {FILE} không đọc được ({type(e).__name__}) — {CAU_SAO_LUU}, hoặc đổi tên file hỏng rồi đánh dấu '
                         'bàn giao lại') from None
    try:
        if SHEET not in wb.sheetnames:
            raise ValueError(f'Sổ bàn giao {FILE} không có sheet "{SHEET}" — {CAU_SAO_LUU}')
        hang = wb[SHEET].iter_rows(values_only=True)
        dau = [_chu(v) for v in next(hang, ())]
        if 'Mã hồ sơ' not in dau or 'Báo cáo' not in dau:
            raise ValueError(f'Sổ bàn giao {FILE} thiếu cột Mã hồ sơ / Báo cáo — {CAU_SAO_LUU}')
        out = []
        for h in hang:
            d = {KHOA[t]: _chu(h[i]) if i < len(h) else '' for i, t in enumerate(dau) if t in KHOA}
            if d.get('ma'):
                out.append(d)
        return out
    finally:
        wb.close()


def theo_ma(dong):
    """Dòng sổ → {khoa mã hồ sơ: lần bàn giao mới nhất (theo Ghi lúc)}."""
    out = {}
    for d in sorted(dong, key=lambda d: d.get('luc') or ''):
        out[khoa(d['ma'])] = d
    return out


def cac_bao_cao(dong):
    """Dòng sổ → {báo cáo: {'ngay', 'ghi_chu', 'so_ho_so', 'luc'}}."""
    out = {}
    for d in dong:
        b = out.setdefault(d['bao_cao'], {'ngay': d.get('ngay', ''), 'ghi_chu': d.get('ghi_chu', ''), 'so_ho_so': 0, 'luc': d.get('luc', '')})
        b['so_ho_so'] += 1
    return out


def noi_dung(dong):
    """Dòng sổ → bytes xlsx của cả sổ (sheet SHEET, cột COT)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COT)
    for d in dong:
        ws.append([d.get(KHOA[c], '') for c in COT])
    for c, rong in zip('ABCDEFGHIJ', (20, 18, 16, 48, 14, 30, 9, 18, 20, 14)):
        ws.column_dimensions[c].width = rong
    ws.freeze_panes = 'A2'
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _ghi(path, dong):
    """Ghi toàn bộ sổ (sao lưu đầu ngày, file tạm rồi os.replace). PermissionError khi sổ đang mở trong Excel."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        sl = path.parent / 'sao_luu' / f'{path.stem}_{datetime.now():%Y%m%d}.xlsx'
        if not sl.exists():
            sl.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, sl)
    fd, tam = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        Path(tam).write_bytes(noi_dung(dong))
        os.replace(tam, path)
    finally:
        if os.path.exists(tam):
            os.remove(tam)


def them_bao_cao(dong, bao_cao, ho_so, ngay, ghi_chu=''):
    """Dòng sổ + đánh dấu báo cáo `bao_cao` đã bàn giao → (dòng sổ mới, số hồ sơ). Báo cáo đã có trong sổ thì thay các dòng của nó."""
    cu = [d for d in dong if d['bao_cao'] != bao_cao]
    luc, may = datetime.now().isoformat(timespec='seconds'), os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node()
    moi = [{'ma': ma, 'phien': h.get('phien', ''), 'thon': h.get('thon', ''), 'bao_cao': bao_cao, 'ngay': ngay.isoformat(),
            'ghi_chu': ' '.join(str(ghi_chu or '').split()), 'dong': h.get('dong', ''), 'dau': h.get('dau', ''), 'luc': luc, 'may': may}
           for ma, h in sorted(ho_so.items(), key=lambda x: x[0].casefold())]
    return cu + moi, len(moi)


def bo_khoi(dong, bao_cao):
    """Dòng sổ bỏ các dòng của báo cáo `bao_cao` → (dòng sổ còn lại, số hồ sơ đã bỏ)."""
    giu = [d for d in dong if d['bao_cao'] != bao_cao]
    return giu, len(dong) - len(giu)


def ghi_bao_cao(path, bao_cao, ho_so, ngay, ghi_chu=''):
    """Đánh dấu báo cáo `bao_cao` (đường dẫn tương đối từ thư mục địa bàn) đã bàn giao ngày `ngay` (date): mọi hồ sơ của nó
    (ho_so {mã: {'phien', 'thon', 'dong', 'dau'}}) vào sổ; báo cáo đã đánh dấu thì thay (đổi ngày / ghi chú). → số hồ sơ."""
    dong, n = them_bao_cao(doc(path), bao_cao, ho_so, ngay, ghi_chu)
    _ghi(path, dong)
    return n


def bo_bao_cao(path, bao_cao):
    """Bỏ đánh dấu bàn giao của một báo cáo (xóa các dòng của nó). → số hồ sơ đã bỏ."""
    dong, n = bo_khoi(doc(path), bao_cao)
    if n:
        _ghi(path, dong)
    return n


# ---------------------------------------------------------------- hồ sơ của một báo cáo
def ho_so_cua_bao_cao(xlsx, kiem=None):
    """Hồ sơ có dòng trong BIEU 01 của một báo cáo → {mã: {'phien', 'thon', 'dong', 'dau'}}. kiem: nội dung <tên>_kiem.json (có khóa
    "ho_so" từ 14/11/2026); không có → đọc sheet DoiChieu (dòng có STT: cột B mã hồ sơ, ghi chú mở đầu "Thôn: …" ở báo cáo gom), dấu trống.
    xlsx: đường dẫn hoặc bytes (báo cáo tải từ kho Drive), hoặc hàm không đối số trả một trong hai (chỉ gọi khi cần đọc DoiChieu)."""
    kiem = kiem or {}
    if isinstance(kiem.get('ho_so'), dict):
        return {ma: dict(h) for ma, h in kiem['ho_so'].items()}
    phien = kiem.get('batch_id') if isinstance(kiem.get('batch_id'), str) and ',' not in kiem.get('batch_id', '') else ''
    from ocr import excel_report
    out = {}
    xlsx = xlsx() if callable(xlsx) else xlsx
    wb = openpyxl.load_workbook(io.BytesIO(xlsx) if isinstance(xlsx, (bytes, bytearray)) else xlsx, read_only=True, data_only=True)
    try:
        if excel_report.SHEET_DOI_CHIEU not in wb.sheetnames:
            return {}
        for h in wb[excel_report.SHEET_DOI_CHIEU].iter_rows(min_row=excel_report.DOI_CHIEU_FIRST_ROW, values_only=True):
            if not h or not isinstance(h[0], (int, float)) or len(h) < 2 or not h[1]:
                continue
            ma = _chu(h[1])
            gc = _chu(h[12]) if len(h) > 12 else ''
            x = out.setdefault(ma, {'phien': phien, 'thon': gc[6:].split(' | ')[0].strip() if gc.startswith('Thôn: ') else '', 'dong': 0,
                                    'dau': ''})
            x['dong'] += 1
    finally:
        wb.close()
    return out
