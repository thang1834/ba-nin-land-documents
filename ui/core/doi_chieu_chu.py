"""
Bảng "Đối chiếu chủ" của trang Nhập đơn đăng ký (14/11/2026 — người dùng: làm đơn ở trang Nhập đơn thì "100% data là chính xác", so với
sheet phân loại thấy thông tin chủ thiếu thì cập nhật — đã có từ 12/11, core/don_chu —, "nếu khác thì lập bảng so sánh").

- So họ tên trên MỌI đơn đã lưu (core/so_don, chưa xóa) với cột "Thông tin chủ" của danh sách phân loại Bước 1 đã phủ nhật ký quy chủ, mọi
  sheet (cả Có chủ). Ô Thông tin chủ trống (tien_do.KHONG_CHU) không vào bảng: lưu đơn đã tự điền ô trống của thửa cần quy chủ.
- So tên sau chuẩn hóa (chuan): NFC, chữ thường, gộp khoảng trắng, bỏ tiền tố "Ông" / "Bà", đặt dấu thanh kiểu mới (Hoà ≡ Hòa,
  Thuỳ ≡ Thùy). Bằng nhau → không lệch. Kiểu lệch (KIEU): khac_cach_viet — bằng nhau khi bỏ hết dấu (gõ thiếu dấu, sai dấu);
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
KIEU = {'khac_cach_viet': 'Khác cách viết', 'chua_nhau': 'Tên này chứa tên kia', 'khac_nguoi': 'Khác người',
        'nhieu_don': 'Nhiều đơn cùng thửa'}
_TONE_MARKS = '̣̀́̃̉'                    # huyền, sắc, ngã, hỏi, nặng (NFD)
_OLD_TONE_RE = re.compile(f'([oO])([{_TONE_MARKS}])([aAeE])|([uU])([{_TONE_MARKS}])([yY])')     # òa → oà, òe → oè, ùy → uỳ (đặt dấu kiểu mới)
_HONORIFIC_RE = re.compile(r'^(?:ông|bà)(?:\s+|[.:]\s*)')             # chỉ có dấu: "Ba", "Ong" có thể là tên thật


def gon(s):
    return ' '.join(config.nfc(str(s if s is not None else '')).split())


def chuan(s):
    """Khóa so tên: NFC, chữ thường, khoảng trắng gộp, bỏ "Ông" / "Bà" đầu tên, dấu thanh đặt kiểu mới."""
    s = gon(s).casefold()
    s = _HONORIFIC_RE.sub('', s).strip()
    d = unicodedata.normalize('NFD', s)
    d = _OLD_TONE_RE.sub(lambda m: m.group(1) + m.group(3) + m.group(2) if m.group(1) else m.group(4) + m.group(6) + m.group(5), d)
    return unicodedata.normalize('NFC', d)


@loi_rust.chon('chu_khong_dau')
def khong_dau(s):
    d = unicodedata.normalize('NFD', chuan(s))
    return ' '.join(''.join(c for c in d if unicodedata.category(c) != 'Mn').replace('đ', 'd').split())


def co_ten(v):
    from core.tien_do import _co_ten
    return _co_ten(v)


@loi_rust.chon('kieu_lech')
def kieu_lech(ten_don, ten_hien):
    """Tên trên đơn so với Thông tin chủ hiện tại → None (cùng người sau chuẩn hóa) | 'khac_cach_viet' | 'chua_nhau' | 'khac_nguoi'."""
    a, b = chuan(ten_don), chuan(ten_hien)
    if not a or a == b:
        return None
    ka, kb = khong_dau(ten_don), khong_dau(ten_hien)
    if ka == kb:
        return 'khac_cach_viet'
    if ka and kb and (re.search(rf'(?<!\w){re.escape(ka)}(?!\w)', kb) or re.search(rf'(?<!\w){re.escape(kb)}(?!\w)', ka)):
        return 'chua_nhau'
    return 'khac_nguoi'


def khoa_giu(ma, ten_don, ten_hien):
    return f'{ma}|{chuan(ten_don)}|{chuan(ten_hien)}'


# ---------------------------------------------------------------- giữ nguyên
def doc_giu(goc):
    """{khóa: {'luc', ...}} các dòng đã bấm Giữ nguyên; chưa có / hỏng → {}."""
    try:
        d = json.loads((Path(goc) / KEEP_FILE).read_text(encoding='utf-8'))
        return d.get('giu', {}) if isinstance(d, dict) and isinstance(d.get('giu'), dict) else {}
    except (OSError, ValueError):
        return {}


def ghi_giu(goc, them):
    """Thêm các khóa Giữ nguyên ({khóa: chi tiết}); ghi file tạm rồi os.replace. → số khóa mới."""
    goc = Path(goc)
    goc.mkdir(parents=True, exist_ok=True)
    giu = doc_giu(goc)
    new = {k: v for k, v in them.items() if k not in giu}
    giu.update(new)
    f = goc / KEEP_FILE
    temp = f.with_name(f'.{f.name}.{os.getpid()}.tmp')
    try:
        temp.write_text(json.dumps({'giu': giu}, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temp, f)
    finally:
        temp.unlink(missing_ok=True)
    return len(new)


# ---------------------------------------------------------------- lập bảng
def lap_bang(don_ds, gd1, ma_cua, giu=None):
    """don_ds: [(ngày ISO, bản ghi sổ đơn)]; gd1: {Mã tờ-thửa: dòng phân loại đã phủ nhật ký}; ma_cua(tờ, thửa) → Mã tờ-thửa | '';
    giu: doc_giu. → (dòng lệch, số dòng đã Giữ nguyên bị ẩn). Mỗi dòng {'id', 'ma_thua', 'to', 'thua', 'sheet', 'tdp', 'chu_hien',
    'ten_don', 'kieu', 'nhan_kieu', 'don_id', 'ma_don', 'thon', 'ngay', 'ten_khac'} — 'ten_khac': tên trên các đơn khác của thửa (nhiều đơn)."""
    giu = giu or {}
    by_parcel = {}
    for ngay, r in don_ds:
        ten = gon(r.get('ho_ten'))
        if not ten:
            continue
        for t in r.get('thua') or []:
            ma = ma_cua(t.get('to') or '', t.get('thua') or '')
            if ma:
                by_parcel.setdefault(ma, []).append((ngay, r, ten, t))
    out, hidden = [], 0
    for ma, entries in by_parcel.items():
        g = gd1.get(ma)
        if g is None or not co_ten(g.get(OWNER_INFO_COLUMN)):
            continue
        current = gon(g.get(OWNER_INFO_COLUMN))
        names = {chuan(ten): ten for *_, ten, _ in entries}
        many = len(names) > 1
        seen = set()
        for ngay, r, ten, t in entries:
            k = kieu_lech(ten, current)
            if k is None or (r['id'], chuan(ten)) in seen:
                continue
            seen.add((r['id'], chuan(ten)))
            if khoa_giu(ma, ten, current) in giu:
                hidden += 1
                continue
            kind = 'nhieu_don' if many else k
            out.append({'id': f'{ma}|{r["id"]}', 'ma_thua': ma, 'to': str(t.get('to') or ''), 'thua': str(t.get('thua') or ''),
                        'sheet': g.get('Sheet nguồn', ''), 'tdp': g.get('TDP', ''), 'chu_hien': current, 'ten_don': ten, 'kieu': kind,
                        'nhan_kieu': KIEU[kind], 'don_id': r['id'], 'ma_don': r.get('ma') or '', 'thon': r.get('thon') or '',
                        'ngay': ngay, 'ten_khac': [v for c, v in names.items() if c != chuan(ten)]})
    out.sort(key=lambda x: (x['ma_thua'], x['ngay'], x['don_id']))
    return out, hidden


def dem_lech(thua, ten, gd1):
    """Số thửa (Mã tờ-thửa) của một đơn có Thông tin chủ khác tên trên đơn (sau chuẩn hóa; ô trống không tính) — câu báo lúc lưu đơn."""
    return sum(1 for ma in dict.fromkeys(thua) if (g := gd1.get(ma)) is not None and co_ten(g.get(OWNER_INFO_COLUMN)) and kieu_lech(ten, g.get(OWNER_INFO_COLUMN)))


# ---------------------------------------------------------------- ghi
def dong_ghi(dot, dong):
    """Các dòng lệch `dong` (dòng của lap_bang) → dòng nhật ký quy chủ ghi tên trên đơn vào ô Thông tin chủ (Cũ → Mới). Một thửa nhiều
    dòng → dòng sau cùng thắng (bên gọi nên gửi một dòng mỗi thửa). Phần thuần — máy chủ trung tâm ghi các dòng này vào quy_chu_sua
    (trung_tam/chu_don.py)."""
    import quy_chu as QC
    by_parcel = {}
    for d in dong:
        by_parcel[d['ma_thua']] = d
    return [{'TDP': d['tdp'], 'Phiên': dot.get(d['tdp'], ''), 'Sheet': d['sheet'], QC.COT_MA: d['ma_thua'], 'Cột': OWNER_INFO_COLUMN, 'Cũ': d['chu_hien'],
             'Mới': d['ten_don']} for d in by_parcel.values()]


def dung_ten_don(dd, dot, dong):
    """Ghi tên trên đơn vào ô Thông tin chủ của các dòng lệch `dong` (dong_ghi) qua nhật ký quy chủ rồi xếp ghi nền file phân loại (như
    core/don_chu). → số thửa đã ghi. PermissionError khi nhật ký đang mở trong Excel; ValueError khi nhật ký hỏng."""
    import quy_chu as QC
    from core import ban_do as BD
    rows = dong_ghi(dot, dong)
    if rows:
        QC.ghi_nhat_ky(dd['BAN_DO_NHAT_KY'], rows)
        for tdp, session in {(g['TDP'], g['Phiên']) for g in rows if g['Phiên']}:
            QC.xep_ghi(BD.duong_dan_gd1(session), dd['BAN_DO_NHAT_KY'], tdp)
    return len(rows)


def luc_nay():
    return datetime.now().isoformat(timespec='seconds')
