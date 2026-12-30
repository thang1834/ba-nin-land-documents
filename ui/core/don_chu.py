"""
Lưu đơn ở trang Nhập đơn đăng ký → tự điền cột "Thông tin chủ" của file phân loại Bước 1 (12/11/2026, người dùng: thửa ở sheet Đất khác,
Đất UBND, NN - Chưa có chủ, Đất ở - Chưa có chủ chưa điền Thông tin chủ thì khi lưu đơn tự động cập nhật).

- Chỉ thửa của đơn nằm ở bốn sheet cần quy chủ (SHEET) mà ô Thông tin chủ còn trống (trống như trang Tiến độ hiểu: '', "Vắng chủ",
  "#N/A"… — tien_do.NO_OWNER_VALUES) mới được điền họ tên gõ trên đơn. Ô đã có tên, thửa ở sheet Có chủ, thửa không có trong danh sách: không đụng.
- Ghi qua nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (scripts/quy_chu.py, Cột "Thông tin chủ") rồi xếp ghi nền file phân loại — như
  quy chủ trên trang Bản đồ: thửa giữ nguyên sheet, chạy lại Bước 1 áp lại từ nhật ký, trang Tiến độ / báo cáo ngày đếm "đã quy chủ".
- Bản ghi đơn đã lưu (core/so_don) giữ 'dien_chu' {'ten': họ tên đã điền, 'thua': {Mã tờ-thửa: giá trị ô trước khi điền}}: Lưu thay đổi
  đổi tên theo họ tên mới, thửa bị bỏ khỏi đơn và Xóa đơn trả ô về giá trị trước — chỉ khi ô vẫn đúng tên đơn này đã điền (ô đã được sửa
  ở nơi khác thì giữ nguyên).
Chỉ chế độ máy (như Lưu vào hồ sơ).
"""

import config
import quy_chu as QC                    # scripts/ trong sys.path qua core.paths
from core import ban_do as BD
from core.tien_do import _has_owner_name

OWNER_SHEETS = ('Đất khác', 'Đất UBND', 'NN - Chưa có chủ', 'Đất ở - Chưa có chủ')
OWNER_COLUMN = 'Thông tin chủ'


def plan_owner_fill(step1_rows, sessions, previous, parcels, name):
    """Phần thuần của apply_owner_fill (không ghi gì) — dùng chung với máy chủ trung tâm (trung_tam/chu_don.py: đơn đã lưu trên máy chủ, ghi vào
    bảng quy_chu_sua thay nhật ký Excel). step1_rows: danh sách phân loại Bước 1 đã phủ nhật ký (BD.overlay_journal); sessions: {TDP: phiên Bước 1 mới
    nhất}; previous: 'dien_chu' của bản ghi đơn (None: đơn mới); parcels: [Mã tờ-thửa] của đơn đang lưu ([] khi xóa đơn); name: họ tên trên đơn.
    → ({'dien_chu': bản mới (None khi không còn ô nào do đơn điền), 'dien': [mã vừa điền / đổi tên], 'tra': [mã trả về giá trị trước]},
    các dòng nhật ký quy chủ cần ghi — cột "Thông tin chủ", Cũ → Mới)."""
    name = ' '.join(config.nfc(str(name or '')).split())
    previous = previous or {}
    old_name, kept, filled, restored, rows = previous.get('ten') or '', {}, [], [], []

    def write_row(code, row, old, new):
        rows.append({'TDP': row.get('TDP', ''), 'Phiên': sessions.get(row.get('TDP', ''), ''), 'Sheet': row.get('Sheet nguồn', ''),
                     QC.COLUMN_CODE: code, 'Cột': OWNER_COLUMN, 'Cũ': old, 'Mới': new})

    for code, before in (previous.get('thua') or {}).items():       # ô đơn này đã điền
        row = step1_rows.get(code)
        if row is None or row.get(OWNER_COLUMN, '') != old_name:          # thửa không còn / ô đã sửa ở nơi khác: không đụng
            continue
        if name and code in parcels:
            kept[code] = before
            if name != old_name:
                write_row(code, row, old_name, name)
                filled.append(code)
        else:
            write_row(code, row, old_name, before)
            restored.append(code)
    for code in dict.fromkeys(parcels):
        row = step1_rows.get(code)
        if name and code not in kept and row is not None and row.get('Sheet nguồn') in OWNER_SHEETS and not _has_owner_name(row.get(OWNER_COLUMN)):
            kept[code] = row.get(OWNER_COLUMN, '')
            write_row(code, row, kept[code], name)
            filled.append(code)
    return {'dien_chu': {'ten': name, 'thua': kept} if kept else None, 'dien': filled, 'tra': restored}, rows


def apply_owner_fill(locality, step1_rows, sessions, previous, parcels, name):
    """plan_owner_fill rồi ghi: nhật ký quy chủ của địa bàn + xếp ghi nền file phân loại. → kết quả của plan_owner_fill. Không có gì đổi thì không ghi.
    PermissionError khi nhật ký đang mở trong Excel; ValueError khi nhật ký hỏng."""
    result, rows = plan_owner_fill(step1_rows, sessions, previous, parcels, name)
    if rows:
        QC.write_journal(locality['MAP_JOURNAL'], rows)
        for tdp, session in {(entry['TDP'], entry['Phiên']) for entry in rows if entry['Phiên']}:
            QC.arrange_write(BD.step1_path(session), locality['MAP_JOURNAL'], tdp)
    return result
