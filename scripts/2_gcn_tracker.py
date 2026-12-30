"""
Bước 2: Bảng theo dõi xác minh chủ sử dụng, tình trạng GCN và hồ sơ đã thu theo từng thửa.

Đọc kết quả Bước 1 (bốn sheet đất ở / nông nghiệp có / thiếu chủ, header dòng 2) và tạo hoặc
cập nhật một bảng theo dõi duy nhất: data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx.

Nguyên tắc:
- Mỗi thửa một dòng; không áp trạng thái GCN của chủ cho mọi thửa.
- Xác minh chủ và tình trạng cấp GCN theo dõi độc lập; tình trạng giấy theo dõi riêng.
- Tên xã và số tờ / số thửa theo cả 2 cấp (bản đồ hiện hành — khóa Mã tờ-thửa) lẫn 3 cấp (xã cũ).
- Hồ sơ đã thu theo dõi cả hai loại như Bước 4: hồ sơ quét GCN/GT (mã + phiên ocr_<thôn>) và đơn ĐKĐĐ chưa có GCN
  (mã CHUACOGIAY_… + phiên ddk_<thôn>) — Bước 5 điền sau khi rà soát (mark_collected). Thửa có hồ sơ GCN/GT mà bảng phân loại
  không có: Bước 5 thêm vào sheet riêng "HỒ SƠ OCR" (OCR_SHEET); chạy lại đọc cả hai sheet, ghi lại đúng sheet theo Sheet nguồn.
- Chạy lại giữ nguyên dữ liệu nhập tay, chỉ bổ sung thửa mới theo khóa, điền ô cột nguồn còn trống (COLUMN_FILL) của dòng cũ;
  khác biệt nguồn được ghi vào sheet "Xung đột nguồn", không tự ghi đè.
- Sổ cấu trúc cũ (trước 06/11/2026: Tên chủ, Số CCCD, Đồng sử dụng, Mã hồ sơ…) được chuyển tại chỗ khi chạy lại: bỏ cột
  COLUMN_DONE_SET (bản cũ ở theo_doi/sao_luu/), "Mã hồ sơ" chuyển sang "Hồ sơ GCN/GT" / "Đơn ĐKĐĐ", cột mới điền từ nguồn theo
  Mã tờ-thửa — kể cả dòng Đất UBND / Đất khác (SHEET_FILL: chỉ điền, không thêm thửa của hai sheet này).
- Sổ ghi qua file tạm rồi đổi tên (bị Dừng giữa chừng thì sổ cũ còn nguyên); sổ bị ghi ở nơi khác trong lúc
  Bước 2 chạy (trang Sổ theo dõi, Excel) thì đọc lại, ghép lại — không đè ô vừa lưu.

Cách chạy:
  python scripts/2_gcn_tracker.py --input data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx
"""

import argparse
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import excel_io  # noqa: E402

SOURCE_SHEETS = {
    'Đất ở - Có chủ': 'Đất ở',
    'Đất ở - Chưa có chủ': 'Đất ở',
    'NN - Có chủ': 'Đất nông nghiệp',
    'NN - Chưa có chủ': 'Đất nông nghiệp',
}
# Sheet Bước 1 không thêm thửa vào sổ, chỉ dùng điền ô COLUMN_FILL còn trống của dòng đã có (sổ Cẩm Lý dựng từ đủ 6 sheet, 28/10/2026)
SHEET_FILL = ('Đất UBND', 'Đất khác')
# Sheet nguồn của dòng Bước 5 thêm vào sổ: thửa có hồ sơ GCN/GT mà bảng phân loại Bước 1 không có (06/11/2026) — Bước 2 chạy lại giữ
# dòng, không ghi "Không còn trong nguồn"
SHEET_OCR = 'Hồ sơ OCR'
TRACKER_SHEET = 'THEO DÕI'
# Sheet riêng của thửa Bước 5 thêm từ hồ sơ GCN/GT (người dùng chốt 06/11/2026: chuyển hẳn khỏi THEO DÕI) — cùng cột, STT riêng
OCR_SHEET = 'HỒ SƠ OCR'
SHEETS_PARCEL = (TRACKER_SHEET, OCR_SHEET)
CONFLICT_SHEET = 'Xung đột nguồn'

# Cột lấy từ nguồn Bước 1 (không nhập tay). Tờ / thửa không ghi cấp là 2 cấp (bản đồ hiện hành, khóa Mã tờ-thửa); "(3 cấp)" theo xã cũ
SOURCE_COLUMNS = ['Mã tờ-thửa', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)',
                  'Số thứ tự thửa đất (3 cấp)', 'Loại đất', 'Mã loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
                  'Sheet nguồn']
# Cột nguồn có thể thiếu trong kết quả Bước 1 (file TDP chỉ một cặp tờ / thửa) → để trống; ô trống ở dòng cũ của sổ được điền từ nguồn
# khi chạy lại (sổ cấu trúc cũ chưa có xã / tờ-thửa 3 cấp). Cột TDP bỏ khỏi sổ (người dùng chốt 06/11/2026: đã có Xã 2 cấp, Xã 3 cấp)
COLUMN_FILL = ['Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)']
# Hồ sơ đã thu (06/11/2026): Bước 5 điền sau khi rà soát, sửa tay được — hồ sơ quét GCN/GT nối thửa theo V/W, đơn ĐKĐĐ theo T/U
DOSSIER_GCN, SESSION_GCN = 'Hồ sơ GCN/GT', 'Phiên GCN/GT'
DKDD_FORM, SESSION_DKDD = 'Đơn ĐKĐĐ', 'Phiên ĐKĐĐ'
# Cột nhập tay (giữ nguyên khi chạy lại)
MANUAL_COLUMNS = [
    'Chủ sử dụng xác minh', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Tình trạng giấy',
    'Đã thu CCCD', 'Đã thu GCN', 'Lý do chưa thu', 'Tên file CCCD', 'Tên file GCN',
    DOSSIER_GCN, SESSION_GCN, DKDD_FORM, SESSION_DKDD, 'Ghi chú',
]
# Cột của cấu trúc cũ đã bỏ (người dùng chốt 06/11/2026): Bước 2 chạy lại bỏ khỏi sổ .xlsx; "Mã hồ sơ" chuyển sang DOSSIER_GCN / DKDD_FORM
COLUMN_DONE_SET = ['TDP', 'Tên loại đất', 'Tên chủ', 'Đồng sử dụng', 'Số CCCD', 'Ngày sinh', 'Địa chỉ thường trú', 'Số điện thoại',
             'Số phát hành GCN', 'Nguồn/căn cứ', 'Ngày xác minh', 'Thời điểm bắt đầu sử dụng', 'Nguồn gốc sử dụng', 'Thời hạn đề nghị',
             'Mã hồ sơ']
CHECK_COLUMN = 'Kiểm tra'
# Công thức cột Kiểm tra (mẫu: {Tên cột} → ô cùng dòng — _formula_row)
CHECK_TEMPLATE = ('=IF(AND({Tình trạng cấp GCN}="Chưa cấp",{Đã thu GCN}<>"Không áp dụng"),'
                '"Chưa cấp GCN → Đã thu GCN phải là Không áp dụng",'
                'IF(AND({Tình trạng giấy}="Báo mất",{Lý do chưa thu}=""),'
                '"Báo mất: ghi lý do chưa thu, không đánh Không áp dụng",'
                'IF(AND({Xác minh chủ}="Đã xác minh",{Chủ sử dụng xác minh}=""),'
                '"Đã xác minh nhưng trống chủ sử dụng","")))')
ALL_COLUMNS = ['STT'] + SOURCE_COLUMNS + MANUAL_COLUMNS + [CHECK_COLUMN]
COMPARE_SOURCE = ['Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Loại đất', 'Mã loại đất', 'Diện tích',
                  'Thông tin chủ']

DROPDOWNS = {
    'Xác minh chủ': ['Chưa xác minh', 'Đã xác minh'],
    'Tình trạng cấp GCN': ['Chưa xác minh', 'Đã cấp', 'Chưa cấp'],
    'Tình trạng giấy': ['Chưa rõ', 'Còn giữ', 'Báo mất', 'Hư hỏng'],
    'Đã thu CCCD': ['Chưa', 'Đã thu CCCD'],
    'Đã thu GCN': ['Chưa', 'Đã thu GCN', 'Không áp dụng'],
}
DEFAULTS = {'Xác minh chủ': 'Chưa xác minh', 'Tình trạng cấp GCN': 'Chưa xác minh', 'Tình trạng giấy': 'Chưa rõ',
            'Đã thu CCCD': 'Chưa', 'Đã thu GCN': 'Chưa'}
CONFLICT_COLUMNS = ['Mã tờ-thửa', 'Cột', 'Giá trị đang theo dõi', 'Giá trị nguồn mới', 'Ghi chú']
GUIDE_SHEET = 'HƯỚNG DẪN'
GUIDE = [
    'Cột xanh: lấy từ kết quả Bước 1, không sửa ở đây. Cột vàng: nhập tay, được giữ nguyên khi chạy lại script.',
    'Xã 2 cấp, Số tờ bản đồ, Số thứ tự thửa đất: theo đơn vị hành chính và bản đồ hiện hành (Mã tờ-thửa); Xã 3 cấp và cột "(3 cấp)": '
    'theo xã cũ.',
    'Xác minh chủ: Chưa xác minh / Đã xác minh. Có thông tin chủ ở BĐĐC không đồng nghĩa đã xác minh.',
    'Tình trạng cấp GCN: Chưa xác minh / Đã cấp / Chưa cấp. Thiếu thông tin chủ không đồng nghĩa chưa cấp GCN.',
    'Tình trạng giấy (chỉ khi Đã cấp): Chưa rõ / Còn giữ / Báo mất / Hư hỏng. GCN bị mất KHÔNG chuyển thành chưa cấp.',
    'Chưa cấp (đã xác minh): Đã thu GCN = Không áp dụng; thu đơn đã ký + CCCD. Báo mất: ghi Lý do chưa thu.',
    'Hồ sơ GCN/GT, Phiên GCN/GT: mã hồ sơ quét GCN + giấy tờ (vd AA 123456) và phiên OCR (ocr_<thôn>) — Bước 5 điền theo tờ/thửa '
    'BĐĐC sau khi rà soát.',
    'Đơn ĐKĐĐ, Phiên ĐKĐĐ: mã đơn đăng ký chưa có GCN (CHUACOGIAY_<mã xã>_<tờ>_<thửa>) và phiên OCR (ddk_<thôn>) — Bước 5 điền theo '
    'tờ/thửa trên đơn.',
    'Sheet HỒ SƠ OCR: thửa có hồ sơ GCN/GT mà bảng phân loại Bước 1 không có (thửa đã cấp GCN) — Bước 5 thêm, cùng cột với THEO DÕI, '
    'Ghi chú ghi khác biệt giữa hồ sơ và sổ.',
    'Cột Kiểm tra: công thức cảnh báo mâu thuẫn, không sửa.',
]
TEXT_FORMAT_COLS = {DOSSIER_GCN, DKDD_FORM}     # cột vàng giữ dạng chữ (số 0 đầu) khi ghi ô
# Cột số của sổ
REGISTER_COLUMNS = ('STT', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Diện tích')
REGISTER_RE = re.compile(r'^-?(0|[1-9]\d*)(\.\d+)?$')      # chuỗi số ghi lại thành số ở REGISTER_COLUMNS ('047' giữ chữ — không mất số 0 đầu)


def _formula_row(template, r, owner_column):
    """Mẫu công thức → công thức của dòng r: {Tên cột} = chữ cột + r (chu_cot: tên → chữ cột). Không dùng mảng {…}."""
    return re.sub(r'\{([^{}]+)\}', lambda m: f'{owner_column[m[1]]}{r}', template)


def nfc_frame(df):
    """Biên đọc Excel: mọi ô chuỗi của DataFrame về NFC + bỏ khoảng trắng hai đầu (config.nfc_cell), cột số giữ nguyên — sửa tại chỗ, trả về df."""
    for c in df.columns:
        if not pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].map(config.nfc_cell).astype(df[c].dtype)      # giữ dtype: cột toàn trống không thành float64 (hết gán chuỗi được)
    return df


def _read_sheet(path, sheet):
    """Một sheet kết quả Bước 1 (tiêu đề dòng 2) kèm cột 'Sheet nguồn'; không có sheet → None."""
    try:
        df = pd.read_excel(path, sheet_name=sheet, header=1)
    except ValueError:
        return None
    df = df.dropna(how='all')
    df['Sheet nguồn'] = sheet
    return df


def _column_key(df):
    """Mã tờ-thửa về chuỗi đã bỏ khoảng trắng (pandas 3: astype(str) giữ NaN, không ra 'nan') — sửa tại chỗ, trả về df."""
    df['Mã tờ-thửa'] = df['Mã tờ-thửa'].fillna('').astype(str).str.strip()
    return df


def read_source(path):
    frames = []
    for sheet, kind in SOURCE_SHEETS.items():
        df = _read_sheet(path, sheet)
        if df is None:
            print(f'   ⚠ Không có sheet "{sheet}" trong nguồn')
            continue
        df['Loại đất'] = kind
        frames.append(df)
    if not frames:
        raise SystemExit('✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN')
    src = pd.concat(frames, ignore_index=True)
    for c in COLUMN_FILL:                           # file TDP chỉ một cặp tờ / thửa (không có cột 3 cấp)
        if c not in src.columns:
            src[c] = ''
    missing = [c for c in SOURCE_COLUMNS if c not in src.columns]
    if missing:
        raise SystemExit(f'✗ Nguồn thiếu cột {missing}')
    src = _column_key(nfc_frame(src[SOURCE_COLUMNS].copy()))
    missing_2 = int(src['Mã tờ-thửa'].eq('').sum())
    if missing_2:
        print(f'   ⚠ Bỏ {missing_2} dòng thiếu Mã tờ-thửa (thiếu số tờ hoặc số thửa — Bước 1 giữ ở sheet "Cần rà soát"), không đưa vào sổ')
    src = src[src['Mã tờ-thửa'].ne('')]
    dup = src[src.duplicated('Mã tờ-thửa', keep=False)]
    if not dup.empty:
        print(f'   ⚠ Nguồn có {dup["Mã tờ-thửa"].nunique()} khóa lặp giữa các sheet, giữ dòng đầu')
        src = src.drop_duplicates('Mã tờ-thửa', keep='first')
    return src


def read_fill(path):
    """Thửa của sheet SHEET_FILL (Đất UBND, Đất khác) → DataFrame Mã tờ-thửa + COLUMN_FILL, hoặc None khi không có. Bước 2 không thêm
    các thửa này vào sổ; dòng đã có của chúng (sổ Cẩm Lý dựng từ đủ 6 sheet) chỉ được điền ô COLUMN_FILL còn trống và không bị ghi là
    "không còn trong nguồn" (merge)."""
    frames = [df for s in SHEET_FILL if (df := _read_sheet(path, s)) is not None and 'Mã tờ-thửa' in df.columns]
    if not frames:
        return None
    d = pd.concat(frames, ignore_index=True)
    for c in COLUMN_FILL:
        if c not in d.columns:
            d[c] = ''
    d = _column_key(nfc_frame(d[['Mã tờ-thửa'] + COLUMN_FILL].copy()))
    return d[d['Mã tờ-thửa'].ne('')].drop_duplicates('Mã tờ-thửa')


def restructure_old(df):
    """Sổ cấu trúc cũ (trước 06/11/2026) đọc vào DataFrame: "Mã hồ sơ" (Bước 5 điền) chuyển sang "Đơn ĐKĐĐ" (mã CHUACOGIAY_…) hoặc
    "Hồ sơ GCN/GT" khi ô đích còn trống; báo các cột COLUMN_DONE_SET còn dữ liệu (bị bỏ khi ghi lại sổ — bản cũ ở sao_luu/). Sửa tại chỗ."""
    has = [c for c in COLUMN_DONE_SET if c in df.columns]
    if not has:
        return df
    if 'Mã hồ sơ' in df.columns:
        for i, v in df['Mã hồ sơ'].items():
            code = text(v)
            target = DKDD_FORM if code.upper().startswith('CHUACOGIAY_') else DOSSIER_GCN
            if code and not text(df.at[i, target]):
                df.at[i, target] = code
    o = {c: int(sum(1 for v in df[c] if text(v))) for c in has}
    print(f'   ⚠ Sổ cấu trúc cũ: bỏ {len(has)} cột ({", ".join(has)})'
          + (f'; ô có dữ liệu: {", ".join(f"{c} {n}" for c, n in o.items() if n)} — còn trong bản sao lưu' if any(o.values()) else '')
          + ('; "Mã hồ sơ" chuyển sang "Hồ sơ GCN/GT" / "Đơn ĐKĐĐ"' if o.get('Mã hồ sơ') else ''))
    return df


def read_existing(path):
    """Sổ .xlsx → DataFrame chuỗi của mọi dòng thửa: sheet THEO DÕI + sheet OCR_SHEET (nếu có; write_tracker tách lại theo Sheet nguồn)."""
    if not path.exists():
        return None
    with pd.ExcelFile(path) as x:
        if TRACKER_SHEET not in x.sheet_names:          # sheet bị đổi tên / xóa trong Excel: câu tiếng Việt thay cho ValueError của pandas (11/11/2026)
            raise SystemExit(f'✗ Sổ {path.name} không có sheet "{TRACKER_SHEET}" — đặt lại tên sheet trong Excel, hoặc lấy bản trong theo_doi/sao_luu/')
        tabs = [TRACKER_SHEET] + [s for s in SHEETS_PARCEL[1:] if s in x.sheet_names]
        df = pd.concat([x.parse(s, header=0, dtype=str) for s in tabs], ignore_index=True)
    df = nfc_frame(df.dropna(how='all'))
    if 'Mã tờ-thửa' not in df.columns:
        raise SystemExit(f'✗ {path} không có cột "Mã tờ-thửa"; không thể ghép dữ liệu nhập tay')
    for c in ALL_COLUMNS:
        if c not in df.columns:
            df[c] = None
    return restructure_old(df)


def text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ''
    s = str(v).strip()
    return s[:-2] if s.endswith('.0') and s[:-2].isdigit() else s


def normalize_register(v):
    """Giá trị để so sổ với nguồn: text() rồi chuẩn hóa Unicode NFC — tên gõ dấu tổ hợp ("a" + dấu nặng rời, gặp ở file Cẩm Lý
    28/10/2026) không bị coi là khác tên gõ dấu gộp. Từ 28/10 các biên đọc đã NFC (nfc_frame, ui/core/tracker_io) — đây là lớp
    phòng thủ cho dữ liệu đưa thẳng vào merge()."""
    return unicodedata.normalize('NFC', text(v))


def _fill_inside(existing, i, source):
    """Ô COLUMN_FILL còn trống ở dòng i của sổ (sổ cũ chưa có xã / tờ-thửa 3 cấp) ← giá trị nguồn (Series một thửa), dạng chuỗi như
    sổ đọc bằng dtype=str (pandas 3: cột 'str' không nhận số; write_tracker đổi cột số về số khi ghi). → số ô điền."""
    n = 0
    for c in COLUMN_FILL:
        v = text(source.get(c))
        if v and not text(existing.at[i, c]):
            existing.at[i, c] = v
            n += 1
    return n


def merge(src, existing, fill=None):
    """Giữ dòng cũ (kể cả nhập tay), thêm thửa mới, điền ô COLUMN_FILL còn trống của dòng cũ, ghi xung đột nguồn. dien: thửa Đất UBND /
    Đất khác của nguồn (read_fill) — dòng đã có của chúng chỉ được điền ô trống, không so, không ghi "không còn trong nguồn".
    Sổ không còn cột TDP (06/11/2026) nên không lọc được dòng của TDP khác: địa bàn chạy Bước 1 nhiều phiên theo TDP thấy thửa của phiên
    khác trong "Xung đột nguồn" là "Không còn trong nguồn" (chỉ báo, không xóa dòng)."""
    conflicts = []
    if existing is None:
        out = src.copy()
        for c in MANUAL_COLUMNS:
            out[c] = DEFAULTS.get(c, '')
        return out, conflicts, len(out), 0
    old_keys = set(existing['Mã tờ-thửa'])
    new_rows = src[~src['Mã tờ-thửa'].isin(old_keys)].copy()
    for c in MANUAL_COLUMNS:
        new_rows[c] = DEFAULTS.get(c, '')
    src_idx = src.set_index('Mã tờ-thửa')
    fill_idx = fill.set_index('Mã tờ-thửa') if fill is not None else None
    row_fill = cell_fill = 0
    for i, row in existing.iterrows():
        k = row['Mã tờ-thửa']
        if k not in src_idx.index:
            if text(row.get('Sheet nguồn')) == SHEET_OCR:          # dòng Bước 5 thêm từ hồ sơ GCN/GT: không có trong nguồn là bình thường
                continue
            if fill_idx is not None and k in fill_idx.index:      # thửa Đất UBND / Đất khác: chỉ điền ô trống
                n = _fill_inside(existing, i, fill_idx.loc[k])
                row_fill, cell_fill = row_fill + bool(n), cell_fill + n
                continue
            conflicts.append({'Mã tờ-thửa': k, 'Cột': '(dòng)', 'Giá trị đang theo dõi': '', 'Giá trị nguồn mới': '',
                              'Ghi chú': 'Không còn trong nguồn Bước 1 (đã thu hồi/UBND/đã xử lý?) — giữ dòng, tự kiểm tra'})
            continue
        n = _fill_inside(existing, i, src_idx.loc[k])               # sổ cũ chưa có xã / tờ-thửa 3 cấp → điền
        row_fill, cell_fill = row_fill + bool(n), cell_fill + n
        for c in COMPARE_SOURCE:
            a, b = text(existing.at[i, c]), text(src_idx.loc[k].get(c))
            if c in COLUMN_FILL and not b:
                continue                     # nguồn không có cột xã / 3 cấp (Bước 1 cũ, file một cặp tờ / thửa): không phải đổi nguồn
            if normalize_register(a) != normalize_register(b):
                conflicts.append({'Mã tờ-thửa': k, 'Cột': c, 'Giá trị đang theo dõi': a, 'Giá trị nguồn mới': b,
                                  'Ghi chú': 'Nguồn thay đổi; không tự ghi đè'})
    out = pd.concat([existing[ALL_COLUMNS], new_rows[[c for c in ALL_COLUMNS if c in new_rows.columns]]],
                    ignore_index=True)
    if row_fill:
        print(f'   ✓ Điền {cell_fill} ô còn trống ({", ".join(COLUMN_FILL)}) ở {row_fill} dòng cũ từ nguồn')
    return out, conflicts, len(new_rows), len(existing)


class RegisterChanged(RuntimeError):
    """write_tracker(dau=…): sổ trên đĩa đã bị ghi ở nơi khác (trang Sổ theo dõi, Excel) sau khi Bước 2 đọc — không ghi."""


def register_header(path):
    """Dấu của file sổ trên đĩa (mtime ns, cỡ, id file) — None khi chưa có. Dấu đổi = file vừa được ghi lại (mọi nơi ghi sổ đều ghi
    file tạm rồi đổi tên nên id file đổi cả khi mtime trùng)."""
    try:
        s = Path(path).stat()
    except FileNotFoundError:
        return None
    return s.st_mtime_ns, s.st_size, s.st_ino


def invalid_row_ocr(df):
    """Dòng do Bước 5 thêm từ hồ sơ GCN/GT (Sheet nguồn "Hồ sơ OCR") — Series bool."""
    return df['Sheet nguồn'].fillna('').astype(str).str.strip().eq(SHEET_OCR) if 'Sheet nguồn' in df.columns else pd.Series(False, df.index)


def write_tracker(df, conflicts, path, first=False):
    """Ghi sổ (dựng lại cả file) qua file tạm cùng thư mục rồi os.replace — bị Dừng / mất điện giữa chừng thì sổ cũ còn nguyên.
    Dòng Sheet nguồn "Hồ sơ OCR" vào sheet riêng OCR_SHEET (người dùng chốt 06/11/2026; sổ trước đó để chung THEO DÕI thì lần ghi này
    chuyển sang), STT đánh riêng mỗi sheet. dau: dấu sổ lúc đọc (register_header) — sổ đổi so với dấu này thì ném RegisterChanged, không ghi (False =
    không kiểm)."""
    path = Path(path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = TRACKER_SHEET
    ocr = invalid_row_ocr(df)
    _write_tab(ws, df[~ocr])
    if ocr.any():
        _write_tab(wb.create_sheet(OCR_SHEET), df[ocr])

    ws2 = wb.create_sheet(CONFLICT_SHEET)
    ws2.append(CONFLICT_COLUMNS)
    for cf in conflicts:
        ws2.append(excel_io.text_row(ws2, [cf[k] for k in CONFLICT_COLUMNS]))
    for c in range(1, 6):
        ws2.cell(1, c).font = Font(bold=True)
        ws2.column_dimensions[get_column_letter(c)].width = 28

    ws3 = wb.create_sheet(GUIDE_SHEET)
    for line in GUIDE:
        ws3.append([line])
    ws3.column_dimensions['A'].width = 120
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')     # tên riêng mỗi lần ghi
    os.close(fd)
    try:
        wb.save(tmp)
        if first is not False and register_header(path) != first:
            raise RegisterChanged(f'{path.name} vừa được ghi ở nơi khác')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _write_tab(ws, df):
    """Một sheet thửa của sổ (THEO DÕI / HỒ SƠ OCR): tiêu đề ALL_COLUMNS, dòng của df (STT đánh lại từ 1), công thức Kiểm tra, dropdown,
    màu tiêu đề xanh / vàng, cố định dòng tiêu đề, lọc."""
    df = df.copy()
    df['STT'] = range(1, len(df) + 1)
    df = df.reindex(columns=ALL_COLUMNS)
    ws.append(ALL_COLUMNS)
    col = {name: i + 1 for i, name in enumerate(ALL_COLUMNS)}
    for _, row in df.iterrows():
        values = []
        for c in ALL_COLUMNS:
            v = row[c]
            if c == CHECK_COLUMN:
                v = None
            elif isinstance(v, float) and pd.isna(v):
                v = None
            elif c in REGISTER_COLUMNS and isinstance(v, str) and REGISTER_RE.match(v.strip()):
                v = float(v) if '.' in v else int(v)       # sổ cũ đọc lại bằng dtype=str: ghi lại là số, không thành ô chữ
            values.append(v)
        ws.append(excel_io.text_row(ws, values))            # ô dữ liệu '=…' (ghi chú, tên chủ) là chữ; công thức chỉ ở cột Kiểm tra bên dưới
    # Công thức kiểm tra quy tắc nghiệp vụ, không ghi đè nhập tay
    L = {name: get_column_letter(i) for name, i in col.items()}
    for r in range(2, ws.max_row + 1):
        ws[f'{L[CHECK_COLUMN]}{r}'] = _formula_row(CHECK_TEMPLATE, r, L)
        for c in TEXT_FORMAT_COLS:
            ws[f'{L[c]}{r}'].number_format = '@'
    # Dropdown
    for name, values in DROPDOWNS.items():
        unit = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
        unit.error = 'Chọn giá trị trong danh sách'
        unit.showErrorMessage = True
        ws.add_data_validation(unit)
        unit.add(f'{L[name]}2:{L[name]}{max(2, ws.max_row)}')
    # Định dạng
    thin = Side(style='thin')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    src_fill = PatternFill('solid', fgColor='D6E4F0')
    man_fill = PatternFill('solid', fgColor='FFF2CC')
    for c in range(1, ws.max_column + 1):
        cell = ws.cell(1, c)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border
        cell.fill = man_fill if ALL_COLUMNS[c - 1] in MANUAL_COLUMNS else src_fill
        ws.column_dimensions[get_column_letter(c)].width = 16
    ws.column_dimensions[L['Địa chỉ thửa đất chi tiết']].width = 36
    ws.column_dimensions[L['Thông tin chủ']].width = 24
    ws.column_dimensions[L[CHECK_COLUMN]].width = 44
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = 'C2'
    ws.auto_filter.ref = ws.dimensions


def _s(v):
    return '' if v is None else unicodedata.normalize('NFC', str(v)).strip()


def _read_tab(ws):
    """Sheet thửa đã nạp → ({tiêu đề: cột}, {Mã tờ-thửa: dòng})."""
    hm = {_s(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}
    if 'Mã tờ-thửa' not in hm:                      # tiêu đề bị sửa trong Excel: câu rõ thay cho KeyError thô lan lên giao diện (11/11/2026)
        raise KeyError(f'Sheet "{ws.title}" của sổ không có cột "Mã tờ-thửa" ở dòng 1 — đặt lại tiêu đề, hoặc lấy bản trong theo_doi/sao_luu/')
    row_of = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, hm['Mã tờ-thửa']).value
        if v not in (None, ''):
            row_of[normalize_register(v)] = r
    return hm, row_of


def open_register(path, sheet=TRACKER_SHEET):
    """Nạp sổ .xlsx để sửa từng ô (giữ công thức, dropdown, định dạng) → (wb, ws, {tiêu đề: cột}, {Mã tờ-thửa: dòng}, dấu sổ lúc nạp)
    của sheet thửa `sheet` (THEO DÕI hoặc OCR_SHEET). Dùng chung cho trang Sổ theo dõi (ui/core/tracker_io) và Bước 5 tự đánh dấu Đã thu
    GCN (mark_collected)."""
    path = Path(path)
    first = register_header(path)
    wb = openpyxl.load_workbook(path)
    if sheet not in wb.sheetnames:
        wb.close()
        raise KeyError(f'Sổ {path.name} không có sheet "{sheet}"')
    ws = wb[sheet]
    hm, row_of = _read_tab(ws)
    return wb, ws, hm, row_of, first


def set_cell(ws, hm, r, column, v):
    cell = excel_io.set_text(ws.cell(r, hm[column]), v if v != '' else None)     # ô dữ liệu: chữ '=…' giữ là chữ (công thức Kiểm tra gán thẳng .value)
    if column in TEXT_FORMAT_COLS:
        cell.number_format = '@'


def save_register(wb, path, first, backup_dir):
    """Sao lưu sổ hiện có vào backup_dir rồi ghi wb qua file tạm + os.replace. Sổ đổi so với dấu lúc nạp → RegisterChanged, không ghi."""
    path, backup_dir = Path(path), Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup_dir / f'{path.stem}_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')   # tới micro giây: hai lần lưu trong một giây không đè nhau (T1-309)
    config.clean_backups(backup_dir)                 # sổ ~vài MB, trang Sổ theo dõi + ghi nền chép mỗi lần lưu: giữ 30 bản gần nhất + mỗi ngày một bản (11/11/2026)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tmp)
        if register_header(path) != first:                    # Bước 2 dòng lệnh / Excel / trang Sổ theo dõi vừa ghi sổ sau lúc nạp: không đè
            raise RegisterChanged(f'{path.name} vừa được ghi ở nơi khác')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


COLLECTED_GCN = 'Đã thu GCN'
COLLECTED_CCCD = 'Đã thu CCCD'                     # hồ sơ đơn ĐKĐĐ chưa có GCN (Bước 5 --loai ddk, 05/11/2026)
# Bước 5 đánh dấu theo loại hồ sơ như Bước 4 (06/11/2026): (cột đã thu, cột mã, cột phiên)
COLUMN_DOSSIER = {'gcn': (COLLECTED_GCN, DOSSIER_GCN, SESSION_GCN), 'ddk': (COLLECTED_CCCD, DKDD_FORM, SESSION_DKDD)}
FILENAME_GCN, FILENAME_CCCD = 'Tên file GCN', 'Tên file CCCD'


def _cell_file(kind, file_k):
    """Ô ghi theo file của hồ sơ (09/11/2026, người dùng hỏi vì sao sổ ghi "Chưa" thu CCCD dù hồ sơ có -GT.pdf): tep_k = (tên file GCN,
    tên file GT) → {cột: giá trị}, chỉ ô có giá trị. Hồ sơ GCN/GT: "Tên file GCN", và có file GT (CCCD của người trên GCN) thì "Tên file
    CCCD" + "Đã thu CCCD"; đơn ĐKĐĐ: chỉ "Tên file CCCD" (file -GCN.pdf của đơn là đơn đã ký, không phải GCN)."""
    f_gcn, f_gt = (_s(x) for x in (file_k or ('', '')))
    o = {}
    if kind == 'gcn' and f_gcn:
        o[FILENAME_GCN] = f_gcn
    if f_gt:
        o[FILENAME_CCCD] = f_gt
        if kind == 'gcn':
            o[COLLECTED_CCCD] = COLLECTED_CCCD
    return o


class OldRegisterStructure(ValueError):
    """mark_collected: sổ .xlsx còn cấu trúc cũ (chưa có cột hồ sơ GCN/GT / đơn ĐKĐĐ) — chạy Bước 2 một lần để chuyển."""


def _number_m2(v):
    """Diện tích → số làm tròn 0,1 để so (None khi không đọc được): 1182.1, '1182,1', '1.182,1'."""
    s = _s(v).replace(' ', '')
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return round(float(s.replace(',', '.')), 1) if s else None
    except ValueError:
        return None


def _m2(v):
    x = _number_m2(v)
    return f'{x:g}'.replace('.', ',') + ' m²' if x is not None else '? m²'


def _number(v):
    """Tờ / thửa đọc từ hồ sơ → số nguyên khi là chuỗi số (ô số như sổ dựng từ Bước 1), còn lại giữ chữ."""
    s = _s(v)
    return int(s) if s.isdigit() else s


def _one_value(register, column):
    """Giá trị duy nhất của cột trong sheet THEO DÕI (Xã 2 cấp — sổ Cẩm Lý một giá trị cho mọi dòng) cho dòng thêm mới; nhiều giá trị → ''."""
    gt = {_s(v) for v in register.values(column)} - {''}
    return gt.pop() if len(gt) == 1 else ''


def _add_row(ws, hm, row_of, k, value):
    """Thêm một dòng thửa cuối sổ (sổ đã nạp bằng open_register): ô theo gia_tri, công thức Kiểm tra, dropdown của mọi cột phủ cả dòng mới."""
    r = ws.max_row + 1
    for c, v in value.items():
        if c in hm and v not in (None, ''):
            set_cell(ws, hm, r, c, v)
    if CHECK_COLUMN in hm:
        L = {c: get_column_letter(i) for c, i in hm.items()}
        ws.cell(r, hm[CHECK_COLUMN]).value = _formula_row(CHECK_TEMPLATE, r, L)
    for unit in ws.data_validations.dataValidation:
        m = re.match(r'[A-Z]+', str(unit.sqref).split()[0])
        if m:
            unit.add(f'{m.group(0)}{r}')
    row_of[k] = r
    return r


def _note_add(code, session, t, owners_by_name):
    """Ghi chú của dòng Bước 5 thêm vào sổ (người dùng chốt 06/11/2026: khác biệt giữa hồ sơ và sổ ghi vào Ghi chú)."""
    commune = f' ({t["xa_cu"]} cũ)' if t.get('xa_cu') else ''
    owner = ', '.join(t.get('chu') or []) or '?'
    s = (f'Thêm từ hồ sơ GCN/GT {code}' + (f' (phiên {session})' if session else '') + ' — thửa không có trong bảng phân loại Bước 1. '
         f'GCN ghi tờ {_s(t.get("T")) or "?"} thửa {_s(t.get("U")) or "?"}{commune}, chủ {owner}, {_m2(t.get("dien_tich"))}'
         + (f', {_s(t.get("ma_loai"))}' if _s(t.get('ma_loai')) else '') + '.')
    if owners_by_name:
        s += ' Trong sổ, ' + '; '.join(f'{name} đứng tên: ' + ', '.join(f'{k} ({_m2(d)})' for k, d in items[:5])
                                      + (f' … ({len(items)} thửa)' if len(items) > 5 else '') for name, items in owners_by_name.items()) + '.'
    return s


def _note_deviation(register, tab, k, code, t):
    """Ghi chú khi hồ sơ GCN/GT khớp một thửa đã có trong sổ nhưng chủ / diện tích khác sổ ('' khi không khác hoặc dòng do hồ sơ thêm)."""
    if _s(register.read(tab, k, 'Sheet nguồn')) == SHEET_OCR:
        return ''
    owner_in_register = _s(register.read(tab, k, 'Thông tin chủ'))
    area_in_register = register.read(tab, k, 'Diện tích')
    deviation = []
    if owner_in_register and t.get('chu') and config.unaccented(owner_in_register) not in {config.unaccented(x) for x in t['chu']}:
        deviation.append(f'sổ ghi chủ {owner_in_register}')
    if _number_m2(area_in_register) is not None and _number_m2(t.get('dien_tich')) is not None and _number_m2(area_in_register) != _number_m2(t.get('dien_tich')):
        deviation.append(f'sổ ghi {_m2(area_in_register)}')
    if not deviation:
        return ''
    return f'GCN {code}: chủ {", ".join(t.get("chu") or []) or "?"}, {_m2(t.get("dien_tich"))} — khác sổ ({"; ".join(deviation)}).'


class XlsxRegister:
    """Sổ .xlsx đã nạp (open_register) cho danh_dau: đọc / ghi từng ô theo (sheet, Mã tờ-thửa, cột). Cùng giao tiếp với RowRegister."""

    def __init__(self, wb, ws, hm, row_of):
        self.wb, self.tab = wb, {TRACKER_SHEET: (ws, hm, row_of)}
        if OCR_SHEET in wb.sheetnames:          # sheet riêng của thửa từ hồ sơ OCR (06/11/2026)
            self.tab[OCR_SHEET] = (wb[OCR_SHEET], *_read_tab(wb[OCR_SHEET]))

    def tab_of(self, k):
        """Sheet đang có thửa k (THEO DÕI trước HỒ SƠ OCR) hoặc None."""
        return next((t for t in SHEETS_PARCEL if t in self.tab and k in self.tab[t][2]), None)

    def keys(self):
        """Mã tờ-thửa của sheet THEO DÕI, theo thứ tự trong sổ."""
        return self.tab[TRACKER_SHEET][2]

    def values(self, column):
        """Mọi ô của một cột của sheet THEO DÕI (không có cột → rỗng)."""
        ws, hm, _ = self.tab[TRACKER_SHEET]
        return [ws.cell(r, hm[column]).value for r in range(2, ws.max_row + 1)] if column in hm else []

    def has_column(self, tab, column):
        return column in self.tab[tab][1]

    def read(self, tab, k, column):
        ws, hm, row_of = self.tab[tab]
        return ws.cell(row_of[k], hm[column]).value

    def write(self, tab, k, column, v):
        ws, hm, row_of = self.tab[tab]
        set_cell(ws, hm, row_of[k], column, v)

    def add(self, k, value):
        """Thêm thửa k vào cuối sheet HỒ SƠ OCR (chưa có sheet thì tạo)."""
        if OCR_SHEET not in self.tab:
            ws = self.wb.create_sheet(OCR_SHEET, self.wb.sheetnames.index(TRACKER_SHEET) + 1)
            _write_tab(ws, pd.DataFrame(columns=ALL_COLUMNS))
            self.tab[OCR_SHEET] = (ws, *_read_tab(ws))
        ws, hm, row_of = self.tab[OCR_SHEET]
        ordinal = max([int(v) for rr in row_of.values() if str(v := ws.cell(rr, hm['STT']).value or '').isdigit()] or [0]) + 1
        _add_row(ws, hm, row_of, k, {'STT': ordinal, **value})


class RowRegister:
    """Sổ ở dạng dòng trong bộ nhớ cho danh_dau — máy chủ trung tâm đọc thẳng từ CSDL, không qua file (22/11/2026). theo_tab: {sheet:
    {Mã tờ-thửa: {cột: chữ}}}, theo thứ tự trong sổ; không bị sửa. Kết quả: `doi` {sheet: {Mã tờ-thửa: {cột: chữ mới}}} của dòng đã có,
    `moi` {Mã tờ-thửa: dòng} của thửa thêm vào HỒ SƠ OCR — giá trị ở đúng dạng chữ như đọc lại từ file (normalize_register)."""

    def __init__(self, by_tab):
        self.root = {t: {normalize_register(k): d for k, d in by_tab.get(t, {}).items()} for t in SHEETS_PARCEL}
        self.change, self.new = {t: {} for t in SHEETS_PARCEL}, {}

    def tab_of(self, k):
        return next((t for t in SHEETS_PARCEL if k in self.root[t]), OCR_SHEET if k in self.new else None)

    def keys(self):
        return self.root[TRACKER_SHEET]

    def values(self, column):
        return [d.get(column) for d in self.root[TRACKER_SHEET].values()]

    def has_column(self, tab, column):
        return column in ALL_COLUMNS

    def read(self, tab, k, column):
        if k in self.root[tab]:
            return self.change[tab].get(k, {}).get(column, self.root[tab][k].get(column))
        return self.new[k].get(column)

    def write(self, tab, k, column, v):
        (self.change[tab].setdefault(k, {}) if k in self.root[tab] else self.new[k])[column] = normalize_register(v)

    def add(self, k, value):
        self.new[k] = {c: normalize_register(v) for c, v in value.items() if v not in (None, '')}


def _owners_by_name(register):
    """Tên chủ (không dấu) → [(Mã tờ-thửa, diện tích, xã 3 cấp không dấu)] của sheet THEO DÕI, cho Ghi chú dòng thêm."""
    out = defaultdict(list)
    owner_columns = [c for c in ('Thông tin chủ', 'Chủ sử dụng xác minh') if register.has_column(TRACKER_SHEET, c)]
    has_commune = register.has_column(TRACKER_SHEET, 'Xã 3 cấp')
    for k in register.keys():
        xa3 = config.unaccented(_s(register.read(TRACKER_SHEET, k, 'Xã 3 cấp'))) if has_commune else ''
        for c in owner_columns:
            if name := _s(register.read(TRACKER_SHEET, k, c)):
                out[config.unaccented(name)].append((k, register.read(TRACKER_SHEET, k, 'Diện tích'), xa3))
    return out


def mark(register, update, kind='gcn', parcel=None, file=None):
    """Quy tắc đánh dấu sổ của Bước 5 (tham số và kết quả: mark_collected) trên sổ dạng bất kỳ: XlsxRegister (file) hay RowRegister (dòng trong
    bộ nhớ). → (kết quả, có ô nào được ghi không)."""
    column_collected, column_code, column_session = COLUMN_DOSSIER[kind]
    result = {'danh_dau': [], 'da_co': [], 'khong_co': [], 'xung_dot': [], 'khong_ap_dung': [], 'them': [], 'ghi_chu': []}
    edit = False
    parcel_k = {normalize_register(k): v for k, v in (parcel or {}).items()} if kind == 'gcn' else {}
    file_k = {normalize_register(k): v for k, v in (file or {}).items()}
    owners_by_name = None                   # đọc tên chủ của cả sổ: chỉ khi có thửa phải thêm
    for k, (code, session) in update.items():
        k, code, session = normalize_register(k), _s(code), _s(session)
        t = parcel_k.get(k)
        tab = register.tab_of(k)
        if tab is None and t:         # hồ sơ GCN/GT của thửa không có trong bảng phân loại Bước 1 → thêm dòng vào OCR_SHEET (06/11/2026)
            if owners_by_name is None:
                owners_by_name, xa2 = _owners_by_name(register), _one_value(register, 'Xã 2 cấp')
            commune = config.unaccented(t.get('xa_cu') or '')       # cùng tên nhưng ở xã cũ khác: thường là người khác, không kể
            name = {x: [d[:2] for d in owners_by_name.get(config.unaccented(x), []) if d[0] != k and (not commune or f' {commune} ' in f' {d[2]} ')]
                   for x in t.get('chu') or []}
            register.add(k, {
                'Mã tờ-thửa': k, 'Xã 2 cấp': xa2, 'Xã 3 cấp': f'Xã {t["xa_cu"]}' if t.get('xa_cu') else '',
                'Số tờ bản đồ': _number(t.get('V')), 'Số thứ tự thửa đất': _number(t.get('W')), 'Số tờ bản đồ (3 cấp)': _number(t.get('T')),
                'Số thứ tự thửa đất (3 cấp)': _number(t.get('U')), 'Mã loại đất': _s(t.get('ma_loai')),
                'Diện tích': _number_m2(t.get('dien_tich')), 'Địa chỉ thửa đất chi tiết': _s(t.get('dia_chi')), 'Sheet nguồn': SHEET_OCR,
                **DEFAULTS, 'Tình trạng cấp GCN': 'Đã cấp', column_collected: column_collected, column_code: code, column_session: session,
                **_cell_file(kind, file_k.get(k)), 'Ghi chú': _note_add(code, session, t, {x: d for x, d in name.items() if d})})
            result['them'].append(k)
            edit = True
            continue
        if tab is None:
            result['khong_co'].append(k)
            continue
        if t and (deviation := _note_deviation(register, tab, k, code, t)) and f'GCN {code}:' not in _s(register.read(tab, k, 'Ghi chú')):
            old = _s(register.read(tab, k, 'Ghi chú'))
            register.write(tab, k, 'Ghi chú', f'{old}; {deviation}' if old else deviation)
            result['ghi_chu'].append(k)
            edit = True
        collected = _s(register.read(tab, k, column_collected))
        code_in_register = _s(register.read(tab, k, column_code))
        if collected == 'Không áp dụng':
            result['khong_ap_dung'].append(k)
        elif collected in ('', 'Chưa'):
            register.write(tab, k, column_collected, column_collected)
            result['danh_dau'].append(k)
            edit = True
        else:
            result['da_co'].append(k)
        if code and not code_in_register:
            register.write(tab, k, column_code, code)
            code_in_register = code
            edit = True
        elif code and code_in_register != code:
            result['xung_dot'].append((k, code_in_register, code))
        if code and code_in_register == code and session and _s(register.read(tab, k, column_session)) != session:
            register.write(tab, k, column_session, session)
            edit = True
        if code and code_in_register == code:                  # tên file + Đã thu CCCD theo file của hồ sơ, chỉ điền ô trống (ô "Chưa" của Đã thu CCCD)
            for c, v in _cell_file(kind, file_k.get(k)).items():
                if register.has_column(tab, c) and _s(register.read(tab, k, c)) in (('', 'Chưa') if c == COLLECTED_CCCD else ('',)):
                    register.write(tab, k, c, v)
                    edit = True
    return result, edit


def mark_collected(path, update, backup_dir, time_collect=3, kind='gcn', parcel=None, file=None):
    """Bước 5 (02/11/2026, mã + phiên 06/11/2026): đánh dấu sổ theo kết quả OCR đã rà soát. cap_nhat = {Mã tờ-thửa: (mã hồ sơ, mã
    phiên)}; loai 'gcn' (hồ sơ quét GCN/GT) hoặc 'ddk' (đơn ĐKĐĐ chưa có GCN). Chỉ ba cột của loại (COT_HO_SO):
    cột đã thu ("Đã thu GCN" / "Đã thu CCCD") → giá trị = tên cột khi ô trống hoặc "Chưa" (không đổi "Không áp dụng");
    cột mã ("Hồ sơ GCN/GT" / "Đơn ĐKĐĐ") điền khi ô trống, kèm cột phiên; ô mã đã có đúng mã này thì phiên cập nhật theo phiên mới;
    ô mã đã có mã khác giữ nguyên (cả phiên), ghi xung đột. Sổ bị ghi ở nơi khác giữa chừng → nạp lại, thử lại tối đa lan_thu lần. Sổ
    thiếu cột (cấu trúc cũ) → OldRegisterStructure, không ghi.
    thua (hồ sơ GCN/GT — người dùng chốt 06/11/2026): {Mã tờ-thửa: {'V','W','T','U','xa_cu','chu' [tên],'dien_tich','ma_loai','dia_chi'}}
    — thửa không có trong sổ được THÊM dòng vào sheet OCR_SHEET "HỒ SƠ OCR" (Sheet nguồn "Hồ sơ OCR", Tình trạng cấp GCN = Đã cấp, ba cột của loại, Ghi chú: khác
    biệt với bảng phân loại + các thửa trong sổ cùng tên chủ ở cùng xã cũ); thửa đã có mà chủ / diện tích khác sổ → nối một câu vào Ghi chú (một lần
    cho mỗi hồ sơ).
    tep (09/11/2026): {Mã tờ-thửa: (tên file GCN, tên file GT)} của hồ sơ — khi ô mã của dòng là đúng mã này (vừa điền, hoặc đã có từ
    trước) điền "Tên file GCN" / "Tên file CCCD" vào ô trống (_cell_file); hồ sơ GCN/GT có file GT thì "Đã thu CCCD" trống / "Chưa" →
    "Đã thu CCCD" (hồ sơ -GT.pdf là CCCD của người trên GCN). Không đụng cột khác.
    → {'danh_dau', 'da_co', 'khong_co', 'khong_ap_dung', 'them', 'ghi_chu': [khóa], 'xung_dot': [(khóa, mã trong sổ, mã OCR)]}."""
    for time in range(time_collect):
        wb, ws, hm, row_of, first = open_register(path)
        missing = [c for c in COLUMN_DOSSIER[kind] if c not in hm]
        if missing:
            wb.close()
            raise OldRegisterStructure(f'Sổ theo dõi còn cấu trúc cũ (chưa có cột {", ".join(missing)}) — chạy Bước 2 một lần để chuyển sổ sang '
                              'cấu trúc mới rồi chạy lại Bước 5')
        result, edit = mark(XlsxRegister(wb, ws, hm, row_of), update, kind, parcel, file)
        if not edit:
            wb.close()
            return result
        try:
            save_register(wb, path, first, backup_dir)
            return result
        except RegisterChanged:
            if time == time_collect - 1:
                raise


def main():
    parser = argparse.ArgumentParser(description='Bước 2: bảng theo dõi xác minh chủ và GCN')
    parser.add_argument('--input', required=True, help='PHAN_LOAI_DAT.xlsx của Bước 1')
    parser.add_argument('--tracker', default=None, help='Sổ theo dõi (mặc định theo_doi/THEO_DOI_GCN.xlsx của địa bàn)')
    config.add_locality_argument(parser)
    args = parser.parse_args()
    if not args.tracker:
        config.apply_locality(args)
        args.tracker = str(config.TRACKING_PATH)

    print('=' * 80)
    print('BƯỚC 2: THEO DÕI XÁC MINH CHỦ VÀ GCN')
    print('=' * 80)
    src_path, tracker_path = Path(args.input), Path(args.tracker)
    if not src_path.exists():
        raise SystemExit(f'✗ Không thấy nguồn {src_path}')

    print(f'\n📂 Nguồn Bước 1: {src_path}')
    src = read_source(src_path)
    print(f'   ✓ {len(src)} thửa từ {len(SOURCE_SHEETS)} sheet')
    fill = read_fill(src_path)
    if fill is not None:
        print(f'   ✓ {len(fill)} thửa Đất UBND / Đất khác — chỉ điền ô trống của dòng đã có trong sổ, không thêm thửa mới')
    tracker_path.parent.mkdir(parents=True, exist_ok=True)

    for _ in range(3):              # sổ bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc ghép → đọc lại, ghép lại, không đè
        first = register_header(tracker_path)
        existing = read_existing(tracker_path)
        if existing is not None:
            backup_dir = config.TRACKING_BACKUP if config.TRACKING_BACKUP else tracker_path.parent / 'sao_luu'
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = backup_dir / f'THEO_DOI_GCN_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx'
            shutil.copy2(tracker_path, backup)
            print(f'   ✓ Bảng theo dõi hiện có {len(existing)} dòng; đã sao lưu: {backup}')

        merged, conflicts, n_new, n_old = merge(src, existing, fill)
        try:
            write_tracker(merged, conflicts, tracker_path, first=first)
            break
        except RegisterChanged:
            print('   ⚠ Sổ theo dõi vừa được ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc ghép — đọc lại sổ, ghép lại')
    else:
        raise SystemExit('✗ Sổ theo dõi liên tục bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc Bước 2 chạy — chưa ghi gì; '
                         'lưu xong / đóng Excel rồi chạy lại Bước 2')

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 {tracker_path}')
    print(f'   Giữ {n_old} dòng cũ, thêm {n_new} thửa mới, tổng {len(merged)}; xung đột nguồn: {len(conflicts)}')
    if conflicts:
        print(f'   ⚠ Xem sheet "{CONFLICT_SHEET}" và tự quyết định, script không ghi đè.')
    print('=' * 80)


if __name__ == '__main__':
    main()
