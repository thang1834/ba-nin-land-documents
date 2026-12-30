"""Dọn ảnh của vùng chờ tiếp nhận (13/11/2026, kế hoạch giai đoạn 2 mục 15): ngày cũ hơn KEEP_DAYS ngày mà mọi hồ sơ đã chuyển vào thư
mục quét (hoặc đã hủy) → trang Tiếp nhận nhắc, nút Dọn ảnh đã chuyển dời ẢNH của từng hồ sơ (GCN / GT .jpg, _thu_nho/, _xoa/) sang
tiep_nhan/_thung_rac/<ngày>/<id>/. Không xóa byte nào (quy ước dự án); ho_so.json ở lại chỗ cũ nên thư mục ngày vẫn là sổ thu hồ sơ
(trang Tiếp nhận, báo cáo đếm như cũ). Ảnh đã dọn vẫn xem được trên trang Tiếp nhận (path_image tìm cả ở _thung_rac); Thu hồi hồ sơ
đã chuyển (KhoTam.revoke) gọi restore_images đưa ảnh về để chuyển lại được.

Chỉ đụng hồ sơ ĐÃ CHUYỂN / ĐÃ HỦY — máy chủ tiếp nhận không ghi gì vào thư mục của chúng (điện thoại không mở lại được hồ sơ đã chuyển,
Thu hồi đi qua khóa chuyển của trang Tiếp nhận) nên trang dọn thẳng, không qua máy chủ."""

import os
from datetime import date, datetime, timedelta, timezone

from may_chu import kho_tam as TEMP_STORE

TRASH_DIR = '_thung_rac'
KEEP_DAYS = 7
DONE_STATUSES = (TEMP_STORE.CONVERTED, TEMP_STORE.CANCELLED)


def trash_folder(store, dossier_id):
    return store.root / TRASH_DIR / store.date_of(dossier_id) / str(dossier_id)


def _has_images(record_dir):
    """Thư mục hồ sơ còn gì ngoài ho_so.json (ảnh, _thu_nho, _xoa)."""
    try:
        return any(entry.name != TEMP_STORE.DOSSIER_FILE and not entry.name.startswith('.') for entry in record_dir.iterdir())
    except OSError:
        return False


def cleanup_candidates(store, today=None, list_date=None):
    """[{'ngay', 'so_ho_so'}] — ngày cũ hơn KEEP_DAYS ngày, có hồ sơ, mọi hồ sơ đã chuyển / đã hủy, còn ít nhất một hồ sơ chưa dọn ảnh.
    Cũ trước. liet_ke(ngày) thay kho.list_date (trang Tiếp nhận truyền bản có nhớ đệm — hàm này chạy ở mỗi lượt hỏi 5 giây)."""
    cutoff = (today or datetime.now(timezone(timedelta(hours=7))).date()) - timedelta(days=KEEP_DAYS)
    result = []
    for day in sorted(store.dates()):
        try:
            if date.fromisoformat(day) > cutoff:
                continue
        except ValueError:
            continue
        records = (list_date or store.list_date)(day)
        if not records or any(record.get('trang_thai') not in DONE_STATUSES for record in records):
            continue
        remaining = [record for record in records if _has_images(store.folder(record['id']))]
        if remaining:
            result.append({'ngay': day, 'so_ho_so': len(remaining)})
    return result


def cleanup_day(store, day):
    """Dời ảnh của mọi hồ sơ đã chuyển / đã hủy của một ngày vào _thung_rac/<ngày>/<id>/ → {'so_ho_so', 'so_tep'}. Hồ sơ chưa xong
    (vừa thu hồi, ngày chưa đủ điều kiện) để nguyên; tên đã có ở thùng rác thì thêm hậu tố, không đè."""
    record_count = file_count = 0
    with store._lock:
        for record in store.list_date(day):
            try:
                record = store.read(record['id'])                       # đọc lại trong khóa: trạng thái lúc dời mới là trạng thái quyết định
            except TEMP_STORE.Missing:
                continue
            if record.get('trang_thai') not in DONE_STATUSES:
                continue
            record_dir, trash_dir = store.folder(record['id']), trash_folder(store, record['id'])
            moved = 0
            for entry in list(record_dir.iterdir()):
                if entry.name == TEMP_STORE.DOSSIER_FILE or entry.name.startswith('.'):
                    continue
                trash_dir.mkdir(parents=True, exist_ok=True)
                destination, suffix_number = trash_dir / entry.name, 1
                while destination.exists():
                    destination, suffix_number = trash_dir / f'{entry.stem}_{suffix_number}{entry.suffix}', suffix_number + 1
                os.replace(entry, destination)
                moved += 1
            record_count += bool(moved)
            file_count += moved
    return {'so_ho_so': record_count, 'so_tep': file_count}


def restore_images(store, dossier_id):
    """Đưa ảnh đã dọn của một hồ sơ về thư mục của nó (Thu hồi). Tên đã có ở chỗ cũ thì giữ bản ở thùng rác. → số mục đã trả."""
    trash_dir = trash_folder(store, dossier_id)
    if not trash_dir.is_dir():
        return 0
    record_dir, moved = store.folder(dossier_id), 0
    for entry in list(trash_dir.iterdir()):
        if not (record_dir / entry.name).exists():
            os.replace(entry, record_dir / entry.name)
            moved += 1
    try:
        trash_dir.rmdir()
    except OSError:
        pass
    return moved


def find_image(store, dossier, page, small=False):
    """Đường dẫn ảnh (nho: ảnh nhỏ) của trang ở thư mục hồ sơ, không có thì ở _thung_rac — None khi cả hai đều không có."""
    for root in (store.folder(dossier['id']), trash_folder(store, dossier['id'])):
        entry = root / TEMP_STORE.THUMBNAIL_DIR / page['tep'] if small else root / page['tep']
        if entry.is_file():
            return entry
    return None
