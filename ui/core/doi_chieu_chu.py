"""
Bảng "Đối chiếu chủ" của trang Nhập đơn đăng ký (14/11/2026 — người dùng: làm đơn ở trang Nhập đơn thì "100% data là chính xác", so với
sheet phân loại thấy thông tin chủ thiếu thì cập nhật — đã có từ 12/11, core/don_chu —, "nếu khác thì lập bảng so sánh").

- So họ tên trên MỌI đơn đã lưu (core/so_don, chưa xóa) với cột "Thông tin chủ" của danh sách phân loại Bước 1 đã phủ nhật ký quy chủ, mọi
  sheet (cả Có chủ). Ô Thông tin chủ trống (tien_do.NO_OWNER_VALUES) không vào bảng: lưu đơn đã tự điền ô trống của thửa cần quy chủ.
- So tên sau chuẩn hóa (normalize_name): NFC, chữ thường, gộp khoảng trắng, bỏ tiền tố "Ông" / "Bà", đặt dấu thanh kiểu mới (Hoà ≡ Hòa,
  Thuỳ ≡ Thùy). Bằng nhau → không lệch. Kiểu lệch (MISMATCH_LABELS): khac_cach_viet — bằng nhau khi bỏ hết dấu (gõ thiếu dấu, sai dấu);
  chua_nhau — tên này chứa trọn tên kia (vợ chồng "A và B", đứng tên chung); khac_nguoi — còn lại; nhieu_don — thửa có ≥ 2 đơn khác tên.
- "Dùng tên trên đơn": ghi qua nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (cột Thông tin chủ, Cũ → Mới — như core/don_chu, xem lại /
  hoàn tác được ở nhật ký) rồi xếp ghi nền file phân loại. Ghi đè hẳn: xóa đơn sau đó không trả ô về tên cũ.
- "Giữ nguyên": nhap_don/doi_chieu_chu.json của địa bàn nhớ (mã tờ-thửa, tên đơn, tên hiện tại) đã xem — dòng không hiện lại cho tới khi
  một trong hai tên đổi.
Chỉ chế độ máy (như Lưu vào hồ sơ). Phần thuần; router: ui/api/routers/nhap_don_doi_chieu.py.
"""

import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import config
import loi_rust

OWNER_INFO_COLUMN = 'Thông tin chủ'
KEEP_FILE = 'doi_chieu_chu.json'
MISMATCH_LABELS = {'khac_cach_viet': 'Khác cách viết', 'chua_nhau': 'Tên này chứa tên kia', 'khac_nguoi': 'Khác người',
        'nhieu_don': 'Nhiều đơn cùng thửa'}
_TONE_MARKS = '̣̀́̃̉'                    # huyền, sắc, ngã, hỏi, nặng (NFD)
_OLD_TONE_RE = re.compile(f'([oO])([{_TONE_MARKS}])([aAeE])|([uU])([{_TONE_MARKS}])([yY])')     # òa → oà, òe → oè, ùy → uỳ (đặt dấu kiểu mới)
_HONORIFIC_RE = re.compile(r'^(?:ông|bà)(?:\s+|[.:]\s*)')             # chỉ có dấu: "Ba", "Ong" có thể là tên thật


def compact_text(value):
    return ' '.join(config.nfc(str(value if value is not None else '')).split())


def normalize_name(value):
    """Khóa so tên: NFC, chữ thường, khoảng trắng gộp, bỏ "Ông" / "Bà" đầu tên, dấu thanh đặt kiểu mới."""
    text = compact_text(value).casefold()
    text = _HONORIFIC_RE.sub('', text).strip()
    decomposed = unicodedata.normalize('NFD', text)
    decomposed = _OLD_TONE_RE.sub(
        lambda match: match.group(1) + match.group(3) + match.group(2) if match.group(1)
        else match.group(4) + match.group(6) + match.group(5), decomposed)
    return unicodedata.normalize('NFC', decomposed)


@loi_rust.choose('chu_khong_dau')
def plain_name(value):
    decomposed = unicodedata.normalize('NFD', normalize_name(value))
    return ' '.join(''.join(char for char in decomposed if unicodedata.category(char) != 'Mn').replace('đ', 'd').split())


def has_name(value):
    from core.tien_do import _has_owner_name
    return _has_owner_name(value)


@loi_rust.choose('kieu_lech')
def mismatch_kind(form_name, current_name):
    """Tên trên đơn so với Thông tin chủ hiện tại → None (cùng người sau chuẩn hóa) | 'khac_cach_viet' | 'chua_nhau' | 'khac_nguoi'."""
    form_key, current_key = normalize_name(form_name), normalize_name(current_name)
    if not form_key or form_key == current_key:
        return None
    form_plain, current_plain = plain_name(form_name), plain_name(current_name)
    if form_plain == current_plain:
        return 'khac_cach_viet'
    if form_plain and current_plain and (re.search(rf'(?<!\w){re.escape(form_plain)}(?!\w)', current_plain)
                                         or re.search(rf'(?<!\w){re.escape(current_plain)}(?!\w)', form_plain)):
        return 'chua_nhau'
    return 'khac_nguoi'


def keep_key(parcel_code, form_name, current_name):
    return f'{parcel_code}|{normalize_name(form_name)}|{normalize_name(current_name)}'


# ---------------------------------------------------------------- giữ nguyên
def read_kept(root):
    """{khóa: {'luc', ...}} các dòng đã bấm Giữ nguyên; chưa có / hỏng → {}."""
    try:
        data = json.loads((Path(root) / KEEP_FILE).read_text(encoding='utf-8'))
        return data.get('giu', {}) if isinstance(data, dict) and isinstance(data.get('giu'), dict) else {}
    except (OSError, ValueError):
        return {}


def write_kept(root, additions):
    """Thêm các khóa Giữ nguyên ({khóa: chi tiết}); ghi file tạm rồi os.replace. → số khóa mới."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    kept = read_kept(root)
    added = {key: detail for key, detail in additions.items() if key not in kept}
    kept.update(added)
    path = root / KEEP_FILE
    temp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        temp.write_text(json.dumps({'giu': kept}, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return len(added)


# ---------------------------------------------------------------- lập bảng
def build_table(form_entries, step1_rows, code_of, kept=None):
    """form_entries: [(ngày ISO, bản ghi sổ đơn)]; step1_rows: {Mã tờ-thửa: dòng phân loại đã phủ nhật ký};
    code_of(tờ, thửa) → Mã tờ-thửa | ''; kept: read_kept. → (dòng lệch, số dòng đã Giữ nguyên bị ẩn). Mỗi dòng {'id', 'ma_thua', 'to', 'thua', 'sheet', 'tdp', 'chu_hien',
    'ten_don', 'kieu', 'nhan_kieu', 'don_id', 'ma_don', 'thon', 'ngay', 'ten_khac'} — 'ten_khac': tên trên các đơn khác của thửa (nhiều đơn)."""
    kept = kept or {}
    by_parcel = {}
    for date, record in form_entries:
        name = compact_text(record.get('ho_ten'))
        if not name:
            continue
        for parcel in record.get('thua') or []:
            code = code_of(parcel.get('to') or '', parcel.get('thua') or '')
            if code:
                by_parcel.setdefault(code, []).append((date, record, name, parcel))
    out, hidden = [], 0
    for code, entries in by_parcel.items():
        row = step1_rows.get(code)
        if row is None or not has_name(row.get(OWNER_INFO_COLUMN)):
            continue
        current = compact_text(row.get(OWNER_INFO_COLUMN))
        names = {normalize_name(name): name for *_, name, _ in entries}
        many = len(names) > 1
        seen = set()
        for date, record, name, parcel in entries:
            mismatch = mismatch_kind(name, current)
            if mismatch is None or (record['id'], normalize_name(name)) in seen:
                continue
            seen.add((record['id'], normalize_name(name)))
            if keep_key(code, name, current) in kept:
                hidden += 1
                continue
            kind = 'nhieu_don' if many else mismatch
            out.append({'id': f'{code}|{record["id"]}', 'ma_thua': code, 'to': str(parcel.get('to') or ''),
                        'thua': str(parcel.get('thua') or ''), 'sheet': row.get('Sheet nguồn', ''), 'tdp': row.get('TDP', ''),
                        'chu_hien': current, 'ten_don': name, 'kieu': kind, 'nhan_kieu': MISMATCH_LABELS[kind], 'don_id': record['id'],
                        'ma_don': record.get('ma') or '', 'thon': record.get('thon') or '', 'ngay': date,
                        'ten_khac': [other for key, other in names.items() if key != normalize_name(name)]})
    out.sort(key=lambda item: (item['ma_thua'], item['ngay'], item['don_id']))
    return out, hidden


def count_mismatches(parcel_codes, form_name, step1_rows):
    """Số thửa (Mã tờ-thửa) của một đơn có Thông tin chủ khác tên trên đơn (sau chuẩn hóa; ô trống không tính) — câu báo lúc lưu đơn."""
    return sum(1 for code in dict.fromkeys(parcel_codes)
               if (row := step1_rows.get(code)) is not None and has_name(row.get(OWNER_INFO_COLUMN))
               and mismatch_kind(form_name, row.get(OWNER_INFO_COLUMN)))


# ---------------------------------------------------------------- ghi
def journal_rows(session_by_tdp, mismatch_rows):
    """Các dòng lệch `mismatch_rows` (dòng của build_table) → dòng nhật ký quy chủ ghi tên trên đơn vào ô Thông tin chủ (Cũ → Mới). Một thửa nhiều
    dòng → dòng sau cùng thắng (bên gọi nên gửi một dòng mỗi thửa). Phần thuần — máy chủ trung tâm ghi các dòng này vào quy_chu_sua
    (trung_tam/chu_don.py)."""
    import quy_chu as QC
    by_parcel = {}
    for row in mismatch_rows:
        by_parcel[row['ma_thua']] = row
    return [{'TDP': row['tdp'], 'Phiên': session_by_tdp.get(row['tdp'], ''), 'Sheet': row['sheet'], QC.COLUMN_CODE: row['ma_thua'],
             'Cột': OWNER_INFO_COLUMN, 'Cũ': row['chu_hien'], 'Mới': row['ten_don']} for row in by_parcel.values()]


def apply_form_names(paths, session_by_tdp, mismatch_rows):
    """Ghi tên trên đơn vào ô Thông tin chủ của các dòng lệch `mismatch_rows` (journal_rows) qua nhật ký quy chủ rồi xếp ghi nền file phân loại (như
    core/don_chu). → số thửa đã ghi. PermissionError khi nhật ký đang mở trong Excel; ValueError khi nhật ký hỏng."""
    import quy_chu as QC
    from core import ban_do as BD
    rows = journal_rows(session_by_tdp, mismatch_rows)
    if rows:
        QC.write_journal(paths['MAP_JOURNAL'], rows)
        for tdp, session in {(row['TDP'], row['Phiên']) for row in rows if row['Phiên']}:
            QC.arrange_write(BD.step1_path(session), paths['MAP_JOURNAL'], tdp)
    return len(rows)


def now_iso():
    return datetime.now().isoformat(timespec='seconds')
