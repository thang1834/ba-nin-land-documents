"""
Bước 2: Bảng theo dõi xác minh chủ sử dụng, tình trạng GCN và hồ sơ đã thu theo từng thửa.

Đọc kết quả Bước 1 (bốn sheet đất ở / nông nghiệp có / thiếu chủ, header dòng 2) và tạo hoặc
cập nhật một bảng theo dõi duy nhất: data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx.

Nguyên tắc:
- Mỗi thửa một dòng; không áp trạng thái GCN của chủ cho mọi thửa.
- Xác minh chủ và tình trạng cấp GCN theo dõi độc lập; tình trạng giấy theo dõi riêng.
- Tên xã và số tờ / số thửa theo cả 2 cấp (bản đồ hiện hành — khóa Mã tờ-thửa) lẫn 3 cấp (xã cũ).
- Hồ sơ đã thu theo dõi cả hai loại như Bước 4: hồ sơ quét GCN/GT (mã + phiên ocr_<thôn>) và đơn ĐKĐĐ chưa có GCN
  (mã CHUACOGIAY_… + phiên ddk_<thôn>) — Bước 5 điền sau khi rà soát (danh_dau_da_thu). Thửa có hồ sơ GCN/GT mà bảng phân loại
  không có: Bước 5 thêm vào sheet riêng "HỒ SƠ OCR" (OCR_SHEET); chạy lại đọc cả hai sheet, ghi lại đúng sheet theo Sheet nguồn.
- Chạy lại giữ nguyên dữ liệu nhập tay, chỉ bổ sung thửa mới theo khóa, điền ô cột nguồn còn trống (COT_DIEN) của dòng cũ;
  khác biệt nguồn được ghi vào sheet "Xung đột nguồn", không tự ghi đè.
- Sổ cấu trúc cũ (trước 06/11/2026: Tên chủ, Số CCCD, Đồng sử dụng, Mã hồ sơ…) được chuyển tại chỗ khi chạy lại: bỏ cột
  COT_DA_BO (bản cũ ở theo_doi/sao_luu/), "Mã hồ sơ" chuyển sang "Hồ sơ GCN/GT" / "Đơn ĐKĐĐ", cột mới điền từ nguồn theo
  Mã tờ-thửa — kể cả dòng Đất UBND / Đất khác (SHEET_DIEN: chỉ điền, không thêm thửa của hai sheet này).
- Sổ ghi qua file tạm rồi đổi tên (bị Dừng giữa chừng thì sổ cũ còn nguyên); sổ bị ghi ở nơi khác trong lúc
  Bước 2 chạy (trang Sổ theo dõi, Excel) thì đọc lại, ghép lại — không đè ô vừa lưu.

Chạy trên kho Drive (qua bộ chạy chay_tren_kho.py): sổ là Google Sheet theo_doi/THEO_DOI_GCN, ghi thẳng theo dòng bằng lớp
bảng (kho/bang.py) — chỉ thêm thửa mới, điền ô COT_DIEN còn trống, thay tab "Xung đột nguồn"; không dựng lại sổ nên người đang sửa
cột vàng trên trình duyệt không bị đè. Cột của cấu trúc cũ còn nguyên trên Sheet (không xóa, không đọc nữa). Sổ .xlsx cũ trên kho
được chuyển thành Google Sheet một lần (bản xlsx giữ ở theo_doi/sao_luu/).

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
from kho import dinh_danh as dd, kieu  # noqa: E402

SOURCE_SHEETS = {
    'Đất ở - Có chủ': 'Đất ở',
    'Đất ở - Chưa có chủ': 'Đất ở',
    'NN - Có chủ': 'Đất nông nghiệp',
    'NN - Chưa có chủ': 'Đất nông nghiệp',
}
# Sheet Bước 1 không thêm thửa vào sổ, chỉ dùng điền ô COT_DIEN còn trống của dòng đã có (sổ Cẩm Lý dựng từ đủ 6 sheet, 28/10/2026)
SHEET_DIEN = ('Đất UBND', 'Đất khác')
# Sheet nguồn của dòng Bước 5 thêm vào sổ: thửa có hồ sơ GCN/GT mà bảng phân loại Bước 1 không có (06/11/2026) — Bước 2 chạy lại giữ
# dòng, không ghi "Không còn trong nguồn"
SHEET_OCR = 'Hồ sơ OCR'
TRACKER_SHEET = 'THEO DÕI'
# Sheet riêng của thửa Bước 5 thêm từ hồ sơ GCN/GT (người dùng chốt 06/11/2026: chuyển hẳn khỏi THEO DÕI) — cùng cột, STT riêng
OCR_SHEET = 'HỒ SƠ OCR'
CAC_SHEET_THUA = (TRACKER_SHEET, OCR_SHEET)
CONFLICT_SHEET = 'Xung đột nguồn'

# Cột lấy từ nguồn Bước 1 (không nhập tay). Tờ / thửa không ghi cấp là 2 cấp (bản đồ hiện hành, khóa Mã tờ-thửa); "(3 cấp)" theo xã cũ
SOURCE_COLUMNS = ['Mã tờ-thửa', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)',
                  'Số thứ tự thửa đất (3 cấp)', 'Loại đất', 'Mã loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
                  'Sheet nguồn']
# Cột nguồn có thể thiếu trong kết quả Bước 1 (file TDP chỉ một cặp tờ / thửa) → để trống; ô trống ở dòng cũ của sổ được điền từ nguồn
# khi chạy lại (sổ cấu trúc cũ chưa có xã / tờ-thửa 3 cấp). Cột TDP bỏ khỏi sổ (người dùng chốt 06/11/2026: đã có Xã 2 cấp, Xã 3 cấp)
COT_DIEN = ['Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)']
# Hồ sơ đã thu (06/11/2026): Bước 5 điền sau khi rà soát, sửa tay được — hồ sơ quét GCN/GT nối thửa theo V/W, đơn ĐKĐĐ theo T/U
HO_SO_GCN, PHIEN_GCN = 'Hồ sơ GCN/GT', 'Phiên GCN/GT'
DON_DKDD, PHIEN_DKDD = 'Đơn ĐKĐĐ', 'Phiên ĐKĐĐ'
# Cột nhập tay (giữ nguyên khi chạy lại)
MANUAL_COLUMNS = [
    'Chủ sử dụng xác minh', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Tình trạng giấy',
    'Đã thu CCCD', 'Đã thu GCN', 'Lý do chưa thu', 'Tên file CCCD', 'Tên file GCN',
    HO_SO_GCN, PHIEN_GCN, DON_DKDD, PHIEN_DKDD, 'Ghi chú',
]
# Cột của cấu trúc cũ đã bỏ (người dùng chốt 06/11/2026): Bước 2 chạy lại bỏ khỏi sổ .xlsx; "Mã hồ sơ" chuyển sang HO_SO_GCN / DON_DKDD
COT_DA_BO = ['TDP', 'Tên loại đất', 'Tên chủ', 'Đồng sử dụng', 'Số CCCD', 'Ngày sinh', 'Địa chỉ thường trú', 'Số điện thoại',
             'Số phát hành GCN', 'Nguồn/căn cứ', 'Ngày xác minh', 'Thời điểm bắt đầu sử dụng', 'Nguồn gốc sử dụng', 'Thời hạn đề nghị',
             'Mã hồ sơ']
CHECK_COLUMN = 'Kiểm tra'
# Công thức cột Kiểm tra (mẫu kho/kieu: {Tên cột} → ô cùng dòng); xlsx viết dấu phẩy, Google Sheet vi_VN đổi sang chấm phẩy
KIEM_TRA_MAU = ('=IF(AND({Tình trạng cấp GCN}="Chưa cấp",{Đã thu GCN}<>"Không áp dụng"),'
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
TEXT_FORMAT_COLS = {HO_SO_GCN, DON_DKDD}     # cột vàng giữ dạng chữ (số 0 đầu) khi ghi ô
# Sổ trên Google Sheets (chạy trên kho): kiểu từng cột cho lớp bảng; đổi cột / định dạng thì tăng phiên bản cấu trúc
SO_COLUMNS = ('STT', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Diện tích')
PHIEN_BAN_CAU_TRUC = 2          # 2 (06/11/2026): thêm xã / tờ-thửa 2 và 3 cấp, hồ sơ GCN/GT + đơn ĐKĐĐ; bỏ COT_DA_BO
SO_RE = re.compile(r'^-?(0|[1-9]\d*)(\.\d+)?$')      # chuỗi số ghi lại thành số ở SO_COLUMNS ('047' giữ chữ — không mất số 0 đầu)


def nfc_khung(df):
    """Biên đọc Excel: mọi ô chuỗi của DataFrame về NFC + bỏ khoảng trắng hai đầu (config.nfc_o), cột số giữ nguyên — sửa tại chỗ, trả về df."""
    for c in df.columns:
        if not pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].map(config.nfc_o).astype(df[c].dtype)      # giữ dtype: cột toàn trống không thành float64 (hết gán chuỗi được)
    return df


def _doc_sheet(path, sheet):
    """Một sheet kết quả Bước 1 (tiêu đề dòng 2) kèm cột 'Sheet nguồn'; không có sheet → None."""
    try:
        df = pd.read_excel(path, sheet_name=sheet, header=1)
    except ValueError:
        return None
    df = df.dropna(how='all')
    df['Sheet nguồn'] = sheet
    return df


def _cot_khoa(df):
    """Mã tờ-thửa về chuỗi đã bỏ khoảng trắng (pandas 3: astype(str) giữ NaN, không ra 'nan') — sửa tại chỗ, trả về df."""
    df['Mã tờ-thửa'] = df['Mã tờ-thửa'].fillna('').astype(str).str.strip()
    return df


def read_source(path):
    frames = []
    for sheet, loai in SOURCE_SHEETS.items():
        df = _doc_sheet(path, sheet)
        if df is None:
            print(f'   ⚠ Không có sheet "{sheet}" trong nguồn')
            continue
        df['Loại đất'] = loai
        frames.append(df)
    if not frames:
        raise SystemExit('✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN')
    src = pd.concat(frames, ignore_index=True)
    for c in COT_DIEN:                           # file TDP chỉ một cặp tờ / thửa (không có cột 3 cấp)
        if c not in src.columns:
            src[c] = ''
    missing = [c for c in SOURCE_COLUMNS if c not in src.columns]
    if missing:
        raise SystemExit(f'✗ Nguồn thiếu cột {missing}')
    src = _cot_khoa(nfc_khung(src[SOURCE_COLUMNS].copy()))
    thieu = int(src['Mã tờ-thửa'].eq('').sum())
    if thieu:
        print(f'   ⚠ Bỏ {thieu} dòng thiếu Mã tờ-thửa (thiếu số tờ hoặc số thửa — Bước 1 giữ ở sheet "Cần rà soát"), không đưa vào sổ')
    src = src[src['Mã tờ-thửa'].ne('')]
    dup = src[src.duplicated('Mã tờ-thửa', keep=False)]
    if not dup.empty:
        print(f'   ⚠ Nguồn có {dup["Mã tờ-thửa"].nunique()} khóa lặp giữa các sheet, giữ dòng đầu')
        src = src.drop_duplicates('Mã tờ-thửa', keep='first')
    return src


def read_dien(path):
    """Thửa của sheet SHEET_DIEN (Đất UBND, Đất khác) → DataFrame Mã tờ-thửa + COT_DIEN, hoặc None khi không có. Bước 2 không thêm
    các thửa này vào sổ; dòng đã có của chúng (sổ Cẩm Lý dựng từ đủ 6 sheet) chỉ được điền ô COT_DIEN còn trống và không bị ghi là
    "không còn trong nguồn" (merge)."""
    frames = [df for s in SHEET_DIEN if (df := _doc_sheet(path, s)) is not None and 'Mã tờ-thửa' in df.columns]
    if not frames:
        return None
    d = pd.concat(frames, ignore_index=True)
    for c in COT_DIEN:
        if c not in d.columns:
            d[c] = ''
    d = _cot_khoa(nfc_khung(d[['Mã tờ-thửa'] + COT_DIEN].copy()))
    return d[d['Mã tờ-thửa'].ne('')].drop_duplicates('Mã tờ-thửa')


def chuyen_cau_truc_cu(df):
    """Sổ cấu trúc cũ (trước 06/11/2026) đọc vào DataFrame: "Mã hồ sơ" (Bước 5 điền) chuyển sang "Đơn ĐKĐĐ" (mã CHUACOGIAY_…) hoặc
    "Hồ sơ GCN/GT" khi ô đích còn trống; báo các cột COT_DA_BO còn dữ liệu (bị bỏ khi ghi lại sổ — bản cũ ở sao_luu/). Sửa tại chỗ."""
    co = [c for c in COT_DA_BO if c in df.columns]
    if not co:
        return df
    if 'Mã hồ sơ' in df.columns:
        for i, v in df['Mã hồ sơ'].items():
            ma = text(v)
            dich = DON_DKDD if ma.upper().startswith('CHUACOGIAY_') else HO_SO_GCN
            if ma and not text(df.at[i, dich]):
                df.at[i, dich] = ma
    o = {c: int(sum(1 for v in df[c] if text(v))) for c in co}
    print(f'   ⚠ Sổ cấu trúc cũ: bỏ {len(co)} cột ({", ".join(co)})'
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
        tabs = [TRACKER_SHEET] + [s for s in CAC_SHEET_THUA[1:] if s in x.sheet_names]
        df = pd.concat([x.parse(s, header=0, dtype=str) for s in tabs], ignore_index=True)
    df = nfc_khung(df.dropna(how='all'))
    if 'Mã tờ-thửa' not in df.columns:
        raise SystemExit(f'✗ {path} không có cột "Mã tờ-thửa"; không thể ghép dữ liệu nhập tay')
    for c in ALL_COLUMNS:
        if c not in df.columns:
            df[c] = None
    return chuyen_cau_truc_cu(df)


def text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ''
    s = str(v).strip()
    return s[:-2] if s.endswith('.0') and s[:-2].isdigit() else s


def chuan_so(v):
    """Giá trị để so sổ với nguồn: text() rồi chuẩn hóa Unicode NFC — tên gõ dấu tổ hợp ("a" + dấu nặng rời, gặp ở file Cẩm Lý
    28/10/2026) không bị coi là khác tên gõ dấu gộp. Từ 28/10 các biên đọc đã NFC (nfc_khung, ui/core/tracker_io) — đây là lớp
    phòng thủ cho dữ liệu đưa thẳng vào merge()."""
    return unicodedata.normalize('NFC', text(v))


def _dien_trong(existing, i, nguon):
    """Ô COT_DIEN còn trống ở dòng i của sổ (sổ cũ chưa có xã / tờ-thửa 3 cấp) ← giá trị nguồn (Series một thửa), dạng chuỗi như
    sổ đọc bằng dtype=str (pandas 3: cột 'str' không nhận số; write_tracker đổi cột số về số khi ghi). → số ô điền."""
    n = 0
    for c in COT_DIEN:
        v = text(nguon.get(c))
        if v and not text(existing.at[i, c]):
            existing.at[i, c] = v
            n += 1
    return n


def merge(src, existing, dien=None):
    """Giữ dòng cũ (kể cả nhập tay), thêm thửa mới, điền ô COT_DIEN còn trống của dòng cũ, ghi xung đột nguồn. dien: thửa Đất UBND /
    Đất khác của nguồn (read_dien) — dòng đã có của chúng chỉ được điền ô trống, không so, không ghi "không còn trong nguồn".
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
    dien_idx = dien.set_index('Mã tờ-thửa') if dien is not None else None
    dong_dien = o_dien = 0
    for i, row in existing.iterrows():
        k = row['Mã tờ-thửa']
        if k not in src_idx.index:
            if text(row.get('Sheet nguồn')) == SHEET_OCR:          # dòng Bước 5 thêm từ hồ sơ GCN/GT: không có trong nguồn là bình thường
                continue
            if dien_idx is not None and k in dien_idx.index:      # thửa Đất UBND / Đất khác: chỉ điền ô trống
                n = _dien_trong(existing, i, dien_idx.loc[k])
                dong_dien, o_dien = dong_dien + bool(n), o_dien + n
                continue
            conflicts.append({'Mã tờ-thửa': k, 'Cột': '(dòng)', 'Giá trị đang theo dõi': '', 'Giá trị nguồn mới': '',
                              'Ghi chú': 'Không còn trong nguồn Bước 1 (đã thu hồi/UBND/đã xử lý?) — giữ dòng, tự kiểm tra'})
            continue
        n = _dien_trong(existing, i, src_idx.loc[k])               # sổ cũ chưa có xã / tờ-thửa 3 cấp → điền
        dong_dien, o_dien = dong_dien + bool(n), o_dien + n
        for c in COMPARE_SOURCE:
            a, b = text(existing.at[i, c]), text(src_idx.loc[k].get(c))
            if c in COT_DIEN and not b:
                continue                     # nguồn không có cột xã / 3 cấp (Bước 1 cũ, file một cặp tờ / thửa): không phải đổi nguồn
            if chuan_so(a) != chuan_so(b):
                conflicts.append({'Mã tờ-thửa': k, 'Cột': c, 'Giá trị đang theo dõi': a, 'Giá trị nguồn mới': b,
                                  'Ghi chú': 'Nguồn thay đổi; không tự ghi đè'})
    out = pd.concat([existing[ALL_COLUMNS], new_rows[[c for c in ALL_COLUMNS if c in new_rows.columns]]],
                    ignore_index=True)
    if dong_dien:
        print(f'   ✓ Điền {o_dien} ô còn trống ({", ".join(COT_DIEN)}) ở {dong_dien} dòng cũ từ nguồn')
    return out, conflicts, len(new_rows), len(existing)


class SoDaDoi(RuntimeError):
    """write_tracker(dau=…): sổ trên đĩa đã bị ghi ở nơi khác (trang Sổ theo dõi, Excel) sau khi Bước 2 đọc — không ghi."""


def dau_so(path):
    """Dấu của file sổ trên đĩa (mtime ns, cỡ, id file) — None khi chưa có. Dấu đổi = file vừa được ghi lại (mọi nơi ghi sổ đều ghi
    file tạm rồi đổi tên nên id file đổi cả khi mtime trùng)."""
    try:
        s = Path(path).stat()
    except FileNotFoundError:
        return None
    return s.st_mtime_ns, s.st_size, s.st_ino


def la_dong_ocr(df):
    """Dòng do Bước 5 thêm từ hồ sơ GCN/GT (Sheet nguồn "Hồ sơ OCR") — Series bool."""
    return df['Sheet nguồn'].fillna('').astype(str).str.strip().eq(SHEET_OCR) if 'Sheet nguồn' in df.columns else pd.Series(False, df.index)


def write_tracker(df, conflicts, path, dau=False):
    """Ghi sổ (dựng lại cả file) qua file tạm cùng thư mục rồi os.replace — bị Dừng / mất điện giữa chừng thì sổ cũ còn nguyên.
    Dòng Sheet nguồn "Hồ sơ OCR" vào sheet riêng OCR_SHEET (người dùng chốt 06/11/2026; sổ trước đó để chung THEO DÕI thì lần ghi này
    chuyển sang), STT đánh riêng mỗi sheet. dau: dấu sổ lúc đọc (dau_so) — sổ đổi so với dấu này thì ném SoDaDoi, không ghi (False =
    không kiểm)."""
    path = Path(path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = TRACKER_SHEET
    ocr = la_dong_ocr(df)
    _ghi_tab(ws, df[~ocr])
    if ocr.any():
        _ghi_tab(wb.create_sheet(OCR_SHEET), df[ocr])

    ws2 = wb.create_sheet(CONFLICT_SHEET)
    ws2.append(CONFLICT_COLUMNS)
    for cf in conflicts:
        ws2.append([cf[k] for k in CONFLICT_COLUMNS])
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
        if dau is not False and dau_so(path) != dau:
            raise SoDaDoi(f'{path.name} vừa được ghi ở nơi khác')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _ghi_tab(ws, df):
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
            elif c in SO_COLUMNS and isinstance(v, str) and SO_RE.match(v.strip()):
                v = float(v) if '.' in v else int(v)       # sổ cũ đọc lại bằng dtype=str: ghi lại là số, không thành ô chữ
            values.append(v)
        ws.append(values)
    # Công thức kiểm tra quy tắc nghiệp vụ, không ghi đè nhập tay
    L = {name: get_column_letter(i) for name, i in col.items()}
    for r in range(2, ws.max_row + 1):
        ws[f'{L[CHECK_COLUMN]}{r}'] = kieu.cong_thuc_dong(KIEM_TRA_MAU, r, L, locale=None)
        for c in TEXT_FORMAT_COLS:
            ws[f'{L[c]}{r}'].number_format = '@'
    # Dropdown
    for name, values in DROPDOWNS.items():
        dv = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
        dv.error = 'Chọn giá trị trong danh sách'
        dv.showErrorMessage = True
        ws.add_data_validation(dv)
        dv.add(f'{L[name]}2:{L[name]}{max(2, ws.max_row)}')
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


def _doc_tab(ws):
    """Sheet thửa đã nạp → ({tiêu đề: cột}, {Mã tờ-thửa: dòng})."""
    hm = {_s(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}
    if 'Mã tờ-thửa' not in hm:                      # tiêu đề bị sửa trong Excel: câu rõ thay cho KeyError thô lan lên giao diện (11/11/2026)
        raise KeyError(f'Sheet "{ws.title}" của sổ không có cột "Mã tờ-thửa" ở dòng 1 — đặt lại tiêu đề, hoặc lấy bản trong theo_doi/sao_luu/')
    row_of = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, hm['Mã tờ-thửa']).value
        if v not in (None, ''):
            row_of[chuan_so(v)] = r
    return hm, row_of


def mo_so(path, sheet=TRACKER_SHEET):
    """Nạp sổ .xlsx để sửa từng ô (giữ công thức, dropdown, định dạng) → (wb, ws, {tiêu đề: cột}, {Mã tờ-thửa: dòng}, dấu sổ lúc nạp)
    của sheet thửa `sheet` (THEO DÕI hoặc OCR_SHEET). Dùng chung cho trang Sổ theo dõi (ui/core/tracker_io) và Bước 5 tự đánh dấu Đã thu
    GCN (danh_dau_da_thu)."""
    path = Path(path)
    dau = dau_so(path)
    wb = openpyxl.load_workbook(path)
    if sheet not in wb.sheetnames:
        wb.close()
        raise KeyError(f'Sổ {path.name} không có sheet "{sheet}"')
    ws = wb[sheet]
    hm, row_of = _doc_tab(ws)
    return wb, ws, hm, row_of, dau


def dat_o(ws, hm, r, cot, v):
    cell = ws.cell(r, hm[cot])
    cell.value = v if v != '' else None
    if cot in TEXT_FORMAT_COLS:
        cell.number_format = '@'


def luu_so(wb, path, dau, backup_dir):
    """Sao lưu sổ hiện có vào backup_dir rồi ghi wb qua file tạm + os.replace. Sổ đổi so với dấu lúc nạp → SoDaDoi, không ghi."""
    path, backup_dir = Path(path), Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup_dir / f'{path.stem}_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')   # tới micro giây: hai lần lưu trong một giây không đè nhau (T1-309)
    config.don_sao_luu(backup_dir)                 # sổ ~vài MB, trang Sổ theo dõi + ghi nền chép mỗi lần lưu: giữ 30 bản gần nhất + mỗi ngày một bản (11/11/2026)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tmp)
        if dau_so(path) != dau:                    # Bước 2 dòng lệnh / Excel / trang Sổ theo dõi vừa ghi sổ sau lúc nạp: không đè
            raise SoDaDoi(f'{path.name} vừa được ghi ở nơi khác')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


DA_THU = 'Đã thu GCN'
DA_THU_CCCD = 'Đã thu CCCD'                     # hồ sơ đơn ĐKĐĐ chưa có GCN (Bước 5 --loai ddk, 05/11/2026)
# Bước 5 đánh dấu theo loại hồ sơ như Bước 4 (06/11/2026): (cột đã thu, cột mã, cột phiên)
COT_HO_SO = {'gcn': (DA_THU, HO_SO_GCN, PHIEN_GCN), 'ddk': (DA_THU_CCCD, DON_DKDD, PHIEN_DKDD)}
TEN_FILE_GCN, TEN_FILE_CCCD = 'Tên file GCN', 'Tên file CCCD'


def _o_tep(loai, tep_k):
    """Ô ghi theo file của hồ sơ (09/11/2026, người dùng hỏi vì sao sổ ghi "Chưa" thu CCCD dù hồ sơ có -GT.pdf): tep_k = (tên file GCN,
    tên file GT) → {cột: giá trị}, chỉ ô có giá trị. Hồ sơ GCN/GT: "Tên file GCN", và có file GT (CCCD của người trên GCN) thì "Tên file
    CCCD" + "Đã thu CCCD"; đơn ĐKĐĐ: chỉ "Tên file CCCD" (file -GCN.pdf của đơn là đơn đã ký, không phải GCN)."""
    f_gcn, f_gt = (_s(x) for x in (tep_k or ('', '')))
    o = {}
    if loai == 'gcn' and f_gcn:
        o[TEN_FILE_GCN] = f_gcn
    if f_gt:
        o[TEN_FILE_CCCD] = f_gt
        if loai == 'gcn':
            o[DA_THU_CCCD] = DA_THU_CCCD
    return o


class SoCauTrucCu(ValueError):
    """danh_dau_da_thu: sổ .xlsx còn cấu trúc cũ (chưa có cột hồ sơ GCN/GT / đơn ĐKĐĐ) — chạy Bước 2 một lần để chuyển."""


def _so_m2(v):
    """Diện tích → số làm tròn 0,1 để so (None khi không đọc được): 1182.1, '1182,1', '1.182,1'."""
    s = _s(v).replace(' ', '')
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return round(float(s.replace(',', '.')), 1) if s else None
    except ValueError:
        return None


def _m2(v):
    x = _so_m2(v)
    return f'{x:g}'.replace('.', ',') + ' m²' if x is not None else '? m²'


def _so(v):
    """Tờ / thửa đọc từ hồ sơ → số nguyên khi là chuỗi số (ô số như sổ dựng từ Bước 1), còn lại giữ chữ."""
    s = _s(v)
    return int(s) if s.isdigit() else s


def _mot_gia_tri(so, cot):
    """Giá trị duy nhất của cột trong sheet THEO DÕI (Xã 2 cấp — sổ Cẩm Lý một giá trị cho mọi dòng) cho dòng thêm mới; nhiều giá trị → ''."""
    gt = {_s(v) for v in so.cac_gia_tri(cot)} - {''}
    return gt.pop() if len(gt) == 1 else ''


def _them_dong(ws, hm, row_of, k, gia_tri):
    """Thêm một dòng thửa cuối sổ (sổ đã nạp bằng mo_so): ô theo gia_tri, công thức Kiểm tra, dropdown của mọi cột phủ cả dòng mới."""
    r = ws.max_row + 1
    for c, v in gia_tri.items():
        if c in hm and v not in (None, ''):
            dat_o(ws, hm, r, c, v)
    if CHECK_COLUMN in hm:
        L = {c: get_column_letter(i) for c, i in hm.items()}
        ws.cell(r, hm[CHECK_COLUMN]).value = kieu.cong_thuc_dong(KIEM_TRA_MAU, r, L, locale=None)
    for dv in ws.data_validations.dataValidation:
        m = re.match(r'[A-Z]+', str(dv.sqref).split()[0])
        if m:
            dv.add(f'{m.group(0)}{r}')
    row_of[k] = r
    return r


def _ghi_chu_them(ma, phien, t, cung_ten):
    """Ghi chú của dòng Bước 5 thêm vào sổ (người dùng chốt 06/11/2026: khác biệt giữa hồ sơ và sổ ghi vào Ghi chú)."""
    xa = f' ({t["xa_cu"]} cũ)' if t.get('xa_cu') else ''
    chu = ', '.join(t.get('chu') or []) or '?'
    s = (f'Thêm từ hồ sơ GCN/GT {ma}' + (f' (phiên {phien})' if phien else '') + ' — thửa không có trong bảng phân loại Bước 1. '
         f'GCN ghi tờ {_s(t.get("T")) or "?"} thửa {_s(t.get("U")) or "?"}{xa}, chủ {chu}, {_m2(t.get("dien_tich"))}'
         + (f', {_s(t.get("ma_loai"))}' if _s(t.get('ma_loai')) else '') + '.')
    if cung_ten:
        s += ' Trong sổ, ' + '; '.join(f'{ten} đứng tên: ' + ', '.join(f'{k} ({_m2(d)})' for k, d in ds[:5])
                                      + (f' … ({len(ds)} thửa)' if len(ds) > 5 else '') for ten, ds in cung_ten.items()) + '.'
    return s


def _ghi_chu_lech(so, tab, k, ma, t):
    """Ghi chú khi hồ sơ GCN/GT khớp một thửa đã có trong sổ nhưng chủ / diện tích khác sổ ('' khi không khác hoặc dòng do hồ sơ thêm)."""
    if _s(so.doc(tab, k, 'Sheet nguồn')) == SHEET_OCR:
        return ''
    chu_so = _s(so.doc(tab, k, 'Thông tin chủ'))
    dt_so = so.doc(tab, k, 'Diện tích')
    lech = []
    if chu_so and t.get('chu') and config.khong_dau(chu_so) not in {config.khong_dau(x) for x in t['chu']}:
        lech.append(f'sổ ghi chủ {chu_so}')
    if _so_m2(dt_so) is not None and _so_m2(t.get('dien_tich')) is not None and _so_m2(dt_so) != _so_m2(t.get('dien_tich')):
        lech.append(f'sổ ghi {_m2(dt_so)}')
    if not lech:
        return ''
    return f'GCN {ma}: chủ {", ".join(t.get("chu") or []) or "?"}, {_m2(t.get("dien_tich"))} — khác sổ ({"; ".join(lech)}).'


class SoXlsx:
    """Sổ .xlsx đã nạp (mo_so) cho danh_dau: đọc / ghi từng ô theo (sheet, Mã tờ-thửa, cột). Cùng giao tiếp với SoDong."""

    def __init__(self, wb, ws, hm, row_of):
        self.wb, self.tab = wb, {TRACKER_SHEET: (ws, hm, row_of)}
        if OCR_SHEET in wb.sheetnames:          # sheet riêng của thửa từ hồ sơ OCR (06/11/2026)
            self.tab[OCR_SHEET] = (wb[OCR_SHEET], *_doc_tab(wb[OCR_SHEET]))

    def tab_cua(self, k):
        """Sheet đang có thửa k (THEO DÕI trước HỒ SƠ OCR) hoặc None."""
        return next((t for t in CAC_SHEET_THUA if t in self.tab and k in self.tab[t][2]), None)

    def cac_khoa(self):
        """Mã tờ-thửa của sheet THEO DÕI, theo thứ tự trong sổ."""
        return self.tab[TRACKER_SHEET][2]

    def cac_gia_tri(self, cot):
        """Mọi ô của một cột của sheet THEO DÕI (không có cột → rỗng)."""
        ws, hm, _ = self.tab[TRACKER_SHEET]
        return [ws.cell(r, hm[cot]).value for r in range(2, ws.max_row + 1)] if cot in hm else []

    def co_cot(self, tab, cot):
        return cot in self.tab[tab][1]

    def doc(self, tab, k, cot):
        ws, hm, row_of = self.tab[tab]
        return ws.cell(row_of[k], hm[cot]).value

    def ghi(self, tab, k, cot, v):
        ws, hm, row_of = self.tab[tab]
        dat_o(ws, hm, row_of[k], cot, v)

    def them(self, k, gia_tri):
        """Thêm thửa k vào cuối sheet HỒ SƠ OCR (chưa có sheet thì tạo)."""
        if OCR_SHEET not in self.tab:
            ws = self.wb.create_sheet(OCR_SHEET, self.wb.sheetnames.index(TRACKER_SHEET) + 1)
            _ghi_tab(ws, pd.DataFrame(columns=ALL_COLUMNS))
            self.tab[OCR_SHEET] = (ws, *_doc_tab(ws))
        ws, hm, row_of = self.tab[OCR_SHEET]
        stt = max([int(v) for rr in row_of.values() if str(v := ws.cell(rr, hm['STT']).value or '').isdigit()] or [0]) + 1
        _them_dong(ws, hm, row_of, k, {'STT': stt, **gia_tri})


class SoDong:
    """Sổ ở dạng dòng trong bộ nhớ cho danh_dau — máy chủ trung tâm đọc thẳng từ CSDL, không qua file (22/11/2026). theo_tab: {sheet:
    {Mã tờ-thửa: {cột: chữ}}}, theo thứ tự trong sổ; không bị sửa. Kết quả: `doi` {sheet: {Mã tờ-thửa: {cột: chữ mới}}} của dòng đã có,
    `moi` {Mã tờ-thửa: dòng} của thửa thêm vào HỒ SƠ OCR — giá trị ở đúng dạng chữ như đọc lại từ file (chuan_so)."""

    def __init__(self, theo_tab):
        self.goc = {t: {chuan_so(k): d for k, d in theo_tab.get(t, {}).items()} for t in CAC_SHEET_THUA}
        self.doi, self.moi = {t: {} for t in CAC_SHEET_THUA}, {}

    def tab_cua(self, k):
        return next((t for t in CAC_SHEET_THUA if k in self.goc[t]), OCR_SHEET if k in self.moi else None)

    def cac_khoa(self):
        return self.goc[TRACKER_SHEET]

    def cac_gia_tri(self, cot):
        return [d.get(cot) for d in self.goc[TRACKER_SHEET].values()]

    def co_cot(self, tab, cot):
        return cot in ALL_COLUMNS

    def doc(self, tab, k, cot):
        if k in self.goc[tab]:
            return self.doi[tab].get(k, {}).get(cot, self.goc[tab][k].get(cot))
        return self.moi[k].get(cot)

    def ghi(self, tab, k, cot, v):
        (self.doi[tab].setdefault(k, {}) if k in self.goc[tab] else self.moi[k])[cot] = chuan_so(v)

    def them(self, k, gia_tri):
        self.moi[k] = {c: chuan_so(v) for c, v in gia_tri.items() if v not in (None, '')}


def _cung_ten(so):
    """Tên chủ (không dấu) → [(Mã tờ-thửa, diện tích, xã 3 cấp không dấu)] của sheet THEO DÕI, cho Ghi chú dòng thêm."""
    ra = defaultdict(list)
    cot_ten = [c for c in ('Thông tin chủ', 'Chủ sử dụng xác minh') if so.co_cot(TRACKER_SHEET, c)]
    co_xa = so.co_cot(TRACKER_SHEET, 'Xã 3 cấp')
    for k in so.cac_khoa():
        xa3 = config.khong_dau(_s(so.doc(TRACKER_SHEET, k, 'Xã 3 cấp'))) if co_xa else ''
        for c in cot_ten:
            if ten := _s(so.doc(TRACKER_SHEET, k, c)):
                ra[config.khong_dau(ten)].append((k, so.doc(TRACKER_SHEET, k, 'Diện tích'), xa3))
    return ra


def danh_dau(so, cap_nhat, loai='gcn', thua=None, tep=None):
    """Quy tắc đánh dấu sổ của Bước 5 (tham số và kết quả: danh_dau_da_thu) trên sổ dạng bất kỳ: SoXlsx (file) hay SoDong (dòng trong
    bộ nhớ). → (kết quả, có ô nào được ghi không)."""
    cot_da_thu, cot_ma, cot_phien = COT_HO_SO[loai]
    kq = {'danh_dau': [], 'da_co': [], 'khong_co': [], 'xung_dot': [], 'khong_ap_dung': [], 'them': [], 'ghi_chu': []}
    sua = False
    thua_k = {chuan_so(k): v for k, v in (thua or {}).items()} if loai == 'gcn' else {}
    tep_k = {chuan_so(k): v for k, v in (tep or {}).items()}
    cung_ten = None                   # đọc tên chủ của cả sổ: chỉ khi có thửa phải thêm
    for k, (ma, phien) in cap_nhat.items():
        k, ma, phien = chuan_so(k), _s(ma), _s(phien)
        t = thua_k.get(k)
        tab = so.tab_cua(k)
        if tab is None and t:         # hồ sơ GCN/GT của thửa không có trong bảng phân loại Bước 1 → thêm dòng vào OCR_SHEET (06/11/2026)
            if cung_ten is None:
                cung_ten, xa2 = _cung_ten(so), _mot_gia_tri(so, 'Xã 2 cấp')
            xa = config.khong_dau(t.get('xa_cu') or '')       # cùng tên nhưng ở xã cũ khác: thường là người khác, không kể
            ten = {x: [d[:2] for d in cung_ten.get(config.khong_dau(x), []) if d[0] != k and (not xa or f' {xa} ' in f' {d[2]} ')]
                   for x in t.get('chu') or []}
            so.them(k, {
                'Mã tờ-thửa': k, 'Xã 2 cấp': xa2, 'Xã 3 cấp': f'Xã {t["xa_cu"]}' if t.get('xa_cu') else '',
                'Số tờ bản đồ': _so(t.get('V')), 'Số thứ tự thửa đất': _so(t.get('W')), 'Số tờ bản đồ (3 cấp)': _so(t.get('T')),
                'Số thứ tự thửa đất (3 cấp)': _so(t.get('U')), 'Mã loại đất': _s(t.get('ma_loai')),
                'Diện tích': _so_m2(t.get('dien_tich')), 'Địa chỉ thửa đất chi tiết': _s(t.get('dia_chi')), 'Sheet nguồn': SHEET_OCR,
                **DEFAULTS, 'Tình trạng cấp GCN': 'Đã cấp', cot_da_thu: cot_da_thu, cot_ma: ma, cot_phien: phien,
                **_o_tep(loai, tep_k.get(k)), 'Ghi chú': _ghi_chu_them(ma, phien, t, {x: d for x, d in ten.items() if d})})
            kq['them'].append(k)
            sua = True
            continue
        if tab is None:
            kq['khong_co'].append(k)
            continue
        if t and (lech := _ghi_chu_lech(so, tab, k, ma, t)) and f'GCN {ma}:' not in _s(so.doc(tab, k, 'Ghi chú')):
            cu = _s(so.doc(tab, k, 'Ghi chú'))
            so.ghi(tab, k, 'Ghi chú', f'{cu}; {lech}' if cu else lech)
            kq['ghi_chu'].append(k)
            sua = True
        da_thu = _s(so.doc(tab, k, cot_da_thu))
        ma_so = _s(so.doc(tab, k, cot_ma))
        if da_thu == 'Không áp dụng':
            kq['khong_ap_dung'].append(k)
        elif da_thu in ('', 'Chưa'):
            so.ghi(tab, k, cot_da_thu, cot_da_thu)
            kq['danh_dau'].append(k)
            sua = True
        else:
            kq['da_co'].append(k)
        if ma and not ma_so:
            so.ghi(tab, k, cot_ma, ma)
            ma_so = ma
            sua = True
        elif ma and ma_so != ma:
            kq['xung_dot'].append((k, ma_so, ma))
        if ma and ma_so == ma and phien and _s(so.doc(tab, k, cot_phien)) != phien:
            so.ghi(tab, k, cot_phien, phien)
            sua = True
        if ma and ma_so == ma:                  # tên file + Đã thu CCCD theo file của hồ sơ, chỉ điền ô trống (ô "Chưa" của Đã thu CCCD)
            for c, v in _o_tep(loai, tep_k.get(k)).items():
                if so.co_cot(tab, c) and _s(so.doc(tab, k, c)) in (('', 'Chưa') if c == DA_THU_CCCD else ('',)):
                    so.ghi(tab, k, c, v)
                    sua = True
    return kq, sua


def danh_dau_da_thu(path, cap_nhat, backup_dir, lan_thu=3, loai='gcn', thua=None, tep=None):
    """Bước 5 (02/11/2026, mã + phiên 06/11/2026): đánh dấu sổ theo kết quả OCR đã rà soát. cap_nhat = {Mã tờ-thửa: (mã hồ sơ, mã
    phiên)}; loai 'gcn' (hồ sơ quét GCN/GT) hoặc 'ddk' (đơn ĐKĐĐ chưa có GCN). Chỉ ba cột của loại (COT_HO_SO):
    cột đã thu ("Đã thu GCN" / "Đã thu CCCD") → giá trị = tên cột khi ô trống hoặc "Chưa" (không đổi "Không áp dụng");
    cột mã ("Hồ sơ GCN/GT" / "Đơn ĐKĐĐ") điền khi ô trống, kèm cột phiên; ô mã đã có đúng mã này thì phiên cập nhật theo phiên mới;
    ô mã đã có mã khác giữ nguyên (cả phiên), ghi xung đột. Sổ bị ghi ở nơi khác giữa chừng → nạp lại, thử lại tối đa lan_thu lần. Sổ
    thiếu cột (cấu trúc cũ) → SoCauTrucCu, không ghi.
    thua (hồ sơ GCN/GT — người dùng chốt 06/11/2026): {Mã tờ-thửa: {'V','W','T','U','xa_cu','chu' [tên],'dien_tich','ma_loai','dia_chi'}}
    — thửa không có trong sổ được THÊM dòng vào sheet OCR_SHEET "HỒ SƠ OCR" (Sheet nguồn "Hồ sơ OCR", Tình trạng cấp GCN = Đã cấp, ba cột của loại, Ghi chú: khác
    biệt với bảng phân loại + các thửa trong sổ cùng tên chủ ở cùng xã cũ); thửa đã có mà chủ / diện tích khác sổ → nối một câu vào Ghi chú (một lần
    cho mỗi hồ sơ).
    tep (09/11/2026): {Mã tờ-thửa: (tên file GCN, tên file GT)} của hồ sơ — khi ô mã của dòng là đúng mã này (vừa điền, hoặc đã có từ
    trước) điền "Tên file GCN" / "Tên file CCCD" vào ô trống (_o_tep); hồ sơ GCN/GT có file GT thì "Đã thu CCCD" trống / "Chưa" →
    "Đã thu CCCD" (hồ sơ -GT.pdf là CCCD của người trên GCN). Không đụng cột khác.
    → {'danh_dau', 'da_co', 'khong_co', 'khong_ap_dung', 'them', 'ghi_chu': [khóa], 'xung_dot': [(khóa, mã trong sổ, mã OCR)]}."""
    for lan in range(lan_thu):
        wb, ws, hm, row_of, dau = mo_so(path)
        thieu = [c for c in COT_HO_SO[loai] if c not in hm]
        if thieu:
            wb.close()
            raise SoCauTrucCu(f'Sổ theo dõi còn cấu trúc cũ (chưa có cột {", ".join(thieu)}) — chạy Bước 2 một lần để chuyển sổ sang '
                              'cấu trúc mới rồi chạy lại Bước 5')
        kq, sua = danh_dau(SoXlsx(wb, ws, hm, row_of), cap_nhat, loai, thua, tep)
        if not sua:
            wb.close()
            return kq
        try:
            luu_so(wb, path, dau, backup_dir)
            return kq
        except SoDaDoi:
            if lan == lan_thu - 1:
                raise


def cot_sheets():
    """Cột của sổ trên Google Sheets (kho/kieu.Cot): cột xanh của máy (số cho STT, tờ, thửa, diện tích), cột vàng người nhập
    (chuỗi, dropdown như xlsx — ngày vẫn là chữ người gõ như sổ xlsx), Kiểm tra là công thức."""
    return ([kieu.Cot(c, kieu.SO if c in SO_COLUMNS else kieu.CHUOI) for c in ['STT'] + SOURCE_COLUMNS]
            + [kieu.Cot(c, chu=kieu.NGUOI, ds=tuple(DROPDOWNS.get(c, ()))) for c in MANUAL_COLUMNS]
            + [kieu.Cot(CHECK_COLUMN, kieu.CONG_THUC, cong_thuc=KIEM_TRA_MAU)])


def so_tren_kho(dia_ban):
    """Đường dẫn logic của sổ trên kho (Google Sheet tên THEO_DOI_GCN)."""
    return f'{dia_ban}/theo_doi/{config.THEO_DOI_FILE}'


def mo_so_kho(k, dia_ban, chuyen_xlsx=True):
    """Sổ theo dõi trên kho → TepKho (None nếu chưa có). Sổ còn là file .xlsx (bộ chạy giai đoạn 2 đẩy nguyên file) thì khi
    chuyen_xlsx (Bước 2, đang giữ khóa sổ) chuyển thành Google Sheet cùng đường dẫn, bản xlsx dời vào theo_doi/sao_luu/."""
    p = so_tren_kho(dia_ban)
    t = k.thong_tin(p)
    if t is None or t.kieu == dd.SHEET or not chuyen_xlsx:
        return t
    tam = Path(tempfile.mkdtemp(prefix='gtdd_so_'))
    try:
        k.tai_ve(p, tam / config.THEO_DOI_FILE)
        cu = f'{dia_ban}/theo_doi/sao_luu/THEO_DOI_GCN_xlsx_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx'
        k.di_chuyen(p, cu)
        t = k.tai_len(tam / config.THEO_DOI_FILE, p, kieu=dd.SHEET)
    finally:
        shutil.rmtree(tam, ignore_errors=True)
    print(f'   ✓ Sổ .xlsx cũ trên kho đã chuyển thành Google Sheet; bản xlsx giữ ở {cu}')
    return t


def doc_so_kho(k, b, dia_ban):
    """Sổ trên kho → (DataFrame chuỗi như read_excel(dtype=str), TepKho). Sổ còn là .xlsx thì tải về đọc (không chuyển)."""
    from kho.bang import BangRef
    t = mo_so_kho(k, dia_ban, chuyen_xlsx=False)
    if t is None:
        raise SystemExit(f'✗ Chưa có sổ theo dõi trên kho ({so_tren_kho(dia_ban)}) — chạy Bước 2 trước')
    if t.kieu == dd.SHEET:
        return b.doc_df(BangRef(t.id, TRACKER_SHEET), cot_sheets()), t
    tam = Path(tempfile.mkdtemp(prefix='gtdd_so_'))
    try:
        k.tai_ve(t.duong_dan, tam / config.THEO_DOI_FILE)
        return nfc_khung(pd.read_excel(tam / config.THEO_DOI_FILE, sheet_name=TRACKER_SHEET, dtype=str)), t
    finally:
        shutil.rmtree(tam, ignore_errors=True)


def ghi_tracker_sheets(k, b, t, src, dien=None):
    """Bước 2 trên kho: ghi vào Google Sheet t theo dòng (dam_bao_cau_truc thêm cột mới vào cuối, cột cấu trúc cũ giữ nguyên trên
    Sheet); ô COT_DIEN vừa điền ở dòng cũ ghi lại theo khóa. → (số dòng cũ, số thửa mới, xung đột, KetQua thêm dòng)."""
    from kho.bang import BangRef
    ref, cot = BangRef(t.id, TRACKER_SHEET), cot_sheets()
    cau_truc_moi = b.dam_bao_cau_truc(ref, cot, PHIEN_BAN_CAU_TRUC)
    existing = b.doc_df(ref, cot)
    existing = existing if len(existing) else None
    if existing is not None:
        sl = f'{dd.cha(t.duong_dan)}/sao_luu/THEO_DOI_GCN_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx'
        k.sao_chep(t.duong_dan, sl)
        print(f'   ✓ Sổ trên kho hiện có {len(existing)} dòng; đã sao lưu: {sl}')
    cu = existing[COT_DIEN].copy() if existing is not None else None
    merged, conflicts, n_new, n_old = merge(src, existing, dien)
    if existing is not None:
        can_ghi = []
        for i in existing.index:
            d = {c: text(existing.at[i, c]) for c in COT_DIEN if not text(cu.at[i, c]) and text(existing.at[i, c])}
            if d:
                can_ghi.append({'Mã tờ-thửa': text(existing.at[i, 'Mã tờ-thửa']), **d})
        if can_ghi:
            b.upsert_theo_khoa(ref, cot, 'Mã tờ-thửa', can_ghi, cot_ghi=COT_DIEN)
    stt = max([int(float(x)) for x in (existing['STT'] if existing is not None else []) if text(x).replace('.', '', 1).isdigit()] or [0])
    dong = []
    for _, r in merged.iloc[n_old:].iterrows():
        stt += 1
        dong.append({**{c: (None if isinstance(r.get(c), float) and pd.isna(r.get(c)) else r.get(c))
                        for c in ALL_COLUMNS if c not in ('STT', CHECK_COLUMN)}, 'STT': stt})
    kq = b.them_dong(ref, cot, dong, khoa='Mã tờ-thửa') if dong else None
    b.thay_tab(BangRef(t.id, CONFLICT_SHEET), CONFLICT_COLUMNS, [[cf[c] for c in CONFLICT_COLUMNS] for cf in conflicts])
    if cau_truc_moi:
        b.thay_tab(BangRef(t.id, GUIDE_SHEET), ['Hướng dẫn'], [[x] for x in GUIDE])
    return n_old, n_new, conflicts, kq


def chay_tren_kho(src, dien=None):
    """Bước 2 trong bộ chạy kho: mở / tạo / chuyển sổ trên kho rồi ghi theo dòng."""
    import kho
    k, b = kho.mo_kho_bang()
    t = mo_so_kho(k, config.DIA_BAN)
    if t is None:
        t = k.tao_sheet(so_tren_kho(config.DIA_BAN))
        print(f'   ✓ Tạo sổ theo dõi mới trên kho: {t.duong_dan} (Google Sheet)')
    n_old, n_new, conflicts, kq = ghi_tracker_sheets(k, b, t, src, dien)
    for c in (kq.canh_bao if kq else []):
        print(f'   ⚠ {c}')
    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 Google Sheet {t.duong_dan}: https://docs.google.com/spreadsheets/d/{t.id}/edit')
    print(f'   Giữ {n_old} dòng cũ, thêm {n_new} thửa mới, tổng {n_old + n_new}; xung đột nguồn: {len(conflicts)}')
    if conflicts:
        print(f'   ⚠ Xem tab "{CONFLICT_SHEET}" và tự quyết định, script không ghi đè.')
    print('=' * 80)


def main():
    parser = argparse.ArgumentParser(description='Bước 2: bảng theo dõi xác minh chủ và GCN')
    parser.add_argument('--input', required=True, help='PHAN_LOAI_DAT.xlsx của Bước 1')
    parser.add_argument('--tracker', default=None, help='Sổ theo dõi (mặc định theo_doi/THEO_DOI_GCN.xlsx của địa bàn)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args()
    import kho
    tren_kho = kho.tren_kho() and not args.tracker              # trong bộ chạy kho: sổ là Google Sheet trên kho
    if not args.tracker:
        config.ap_dung_dia_ban(args)
        args.tracker = str(config.THEO_DOI_PATH)

    print('=' * 80)
    print('BƯỚC 2: THEO DÕI XÁC MINH CHỦ VÀ GCN')
    print('=' * 80)
    src_path, tracker_path = Path(args.input), Path(args.tracker)
    if not src_path.exists():
        raise SystemExit(f'✗ Không thấy nguồn {src_path}')

    print(f'\n📂 Nguồn Bước 1: {src_path}')
    src = read_source(src_path)
    print(f'   ✓ {len(src)} thửa từ {len(SOURCE_SHEETS)} sheet')
    dien = read_dien(src_path)
    if dien is not None:
        print(f'   ✓ {len(dien)} thửa Đất UBND / Đất khác — chỉ điền ô trống của dòng đã có trong sổ, không thêm thửa mới')
    if tren_kho:
        from kho.loi import KhoLoi
        try:
            return chay_tren_kho(src, dien)
        except KhoLoi as e:
            raise SystemExit(f'✗ {e}') from None
    tracker_path.parent.mkdir(parents=True, exist_ok=True)

    for _ in range(3):              # sổ bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc ghép → đọc lại, ghép lại, không đè
        dau = dau_so(tracker_path)
        existing = read_existing(tracker_path)
        if existing is not None:
            backup_dir = config.THEO_DOI_BACKUP if config.THEO_DOI_BACKUP else tracker_path.parent / 'sao_luu'
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = backup_dir / f'THEO_DOI_GCN_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx'
            shutil.copy2(tracker_path, backup)
            print(f'   ✓ Bảng theo dõi hiện có {len(existing)} dòng; đã sao lưu: {backup}')

        merged, conflicts, n_new, n_old = merge(src, existing, dien)
        try:
            write_tracker(merged, conflicts, tracker_path, dau=dau)
            break
        except SoDaDoi:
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
