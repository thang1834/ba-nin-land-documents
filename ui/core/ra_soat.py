"""
Logic thuần Python của trang Rà soát OCR (điều hướng dòng theo ID, nhãn dòng có mức cảnh báo, so sánh thay đổi,
khóa widget) — tách khỏi ui/views/3_ra_soat_ocr.py để test bằng pytest.
"""

from datetime import date

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
from ocr import review

MAU = {'do': '🔴', 'xanh': '🟢', 'vang': '🟡', '': '⚪'}

HUONG_DAN_NGAN = '''**Cách làm**: chọn **Hồ sơ** rồi **Dòng** (mỗi dòng = một người × một thửa, là một dòng báo cáo Bước 5) → đối chiếu
ảnh bên phải, sửa ô sai, đặt *Đã kiểm* (hoặc *Loại bỏ*) → **Lưu** / **Lưu và sang dòng kế**. Chip vàng phía trên là vấn đề máy phát hiện.

**Chấm màu**: 🔴 thiếu tài liệu / không đọc được · 🟢 GCN–thẻ không khớp hoặc chuyển quyền · 🟡 thiếu trường hay đọc mờ · ⚪ ổn.
Ô 🟨 trong form là ô máy đọc không chắc.

| Phím (ngoài ảnh) | |
|---|---|
| `Ctrl+Enter` | Lưu |
| `Ctrl+Shift+Enter` | Lưu và sang dòng kế |

| Phím (bấm vào ảnh trước) | |
|---|---|
| `←` `→` / `PageUp` `PageDown` | Trang trước / sau |
| lăn chuột · `+` `−` | Phóng quanh con trỏ |
| kéo chuột | Di ảnh |
| `0` / `1` | Vừa khung / kích thước thật |
| `R` | Xoay 90° |
| `T` | Văn bản máy đọc của trang |
| `F` / `Esc` | Toàn màn hình / thoát |

**Bộ lọc** mặc định chỉ *Chưa kiểm*: lưu xong dòng rời danh sách, dòng kế trượt vào. **Làm mới** đọc lại bảng sau khi sửa bằng Excel.
Mọi thay đổi ghi vào `ra_soat.xlsx` (sao lưu ở `log/sao_luu_ra_soat/`).'''


def chi_so_dong(view, cur_id, vi_tri_cu=0):
    """Vị trí của dòng có _id == cur_id trong `view` (đã lọc). Dòng không còn trong view (vừa lưu xong và rời bộ lọc)
    thì giữ vị trí cũ, kẹp vào [0, len-1]: dòng kế tiếp đã trượt vào đúng chỗ đó nên không nhảy cách."""
    if not view:
        return 0
    for i, r in enumerate(view):
        if r['_id'] == cur_id:
            return i
    return min(max(int(vi_tri_cu or 0), 0), len(view) - 1)


def dong_ke_id(view, idx):
    """_id của dòng kế sau vị trí idx; None nếu là dòng cuối. Gọi TRƯỚC khi lưu (lưu xong view có thể đổi)."""
    return view[idx + 1]['_id'] if 0 <= idx + 1 < len(view) else None


def tinh_thay_doi(row, vals, status, note):
    """Dict thay đổi gửi review.update_review: chỉ cột khác giá trị đang có (None và '' coi như nhau),
    kèm '_trang_thai' / '_ghi_chu' khi đổi."""
    def norm(v):
        return '' if v is None else v
    changes = {c: v for c, v in vals.items() if norm(v) != norm(row.get(c))}
    if status != row['_trang_thai']:
        changes['_trang_thai'] = status
    if note != row['_ghi_chu_kiem']:
        changes['_ghi_chu'] = note
    return changes


def hang_cho_canh_bao(row):
    """Adapter: dòng của read_review(full=True) có _issues là chuỗi ' | ' và không có _fields_src →
    dạng mà review.muc_canh_bao chấp nhận."""
    r = dict(row)
    iss = r.get('_issues') or []
    if isinstance(iss, str):
        iss = [s for s in iss.split(' | ') if s]
    r['_issues'] = iss
    r.setdefault('_fields_src', {})
    return r


def muc_canh_bao(row):
    return review.muc_canh_bao(hang_cho_canh_bao(row))


def nhan_dong(row):
    """'🔴 N 760153#1 — NGUYỄN VĂN TẬP — Chưa kiểm' cho selectbox Dòng."""
    return f'{MAU[muc_canh_bao(row)]} {row["_id"]} — {row.get("H") or "(chưa có tên)"} — {row["_trang_thai"]}'


def nhan_ho_so(ma, rows):
    """'🔴 DA 908762 — 2 dòng · 0/2 đã kiểm' cho selectbox Hồ sơ: chấm màu = mức cảnh báo nặng nhất trong các dòng."""
    thu_tu = ['do', 'xanh', 'vang', '']
    muc = min((muc_canh_bao(r) for r in rows), key=thu_tu.index, default='')
    xong = sum(1 for r in rows if r['_trang_thai'] != review.STATUS_CHUA)
    return f'{MAU[muc]} {ma} — {len(rows)} dòng · {xong}/{len(rows)} đã kiểm'


def widget_key(col, row_id, mtime):
    """Khóa widget gắn với mtime của bảng: lưu xong hoặc 'Làm mới' sau khi sửa ngoài → mtime đổi → widget nạp lại
    giá trị từ file thay vì giữ giá trị cũ trong session_state."""
    return f'{col}_{row_id}_{int(mtime)}'


def gia_tri_widget(col, v):
    """Giá trị khởi tạo cho widget theo loại cột (ngày → date/None, số → float/None, còn lại → str)."""
    if col in review.DATE_COLS:
        return v if isinstance(v, date) else None
    if col in review.NUM_COLS:
        return float(v) if v not in ('', None) else None
    return str(v or '')
