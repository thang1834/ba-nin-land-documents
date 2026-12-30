"""
Gỡ kết quả của MỘT hồ sơ khỏi các phiên OCR của địa bàn (11/11/2026 — trang Nhập đơn sửa / xóa đơn đã lưu;
"Thu hồi" của trang Tiếp nhận trên máy đã bỏ cùng máy chủ tiếp nhận 8510, 16/11/2026). Không xóa gì, làm đúng
cách Bước 4 xử lý hồ sơ OCR lại vào cùng phiên (4_ocr_processor.ocr_by_unit, RV-4):

  - mọi dòng của mã đó trong các bảng rà soát của phiên (ra_soat.xlsx + ra_soat_moi_*.xlsx; dòng máy đọc '<Mã>#n', dòng chờ '<Mã>#0', dòng
    thêm tay) đặt "Loại bỏ" — dòng chưa có ghi chú người kiểm thì ghi lý do; bảng được sao lưu như mọi lần ghi (review.update_review);
  - thư mục kết quả ho_so/<Mã>/ (bản sao PDF, ảnh trang, JSON) dời vào dot/<phiên>/_cu_<giờ>/ho_so/ — config.ocr_done_dossier không còn tính
    hồ sơ là đã OCR, nên chuyển / lưu lại cùng mã không bị báo trùng và Bước 4 OCR lại như hồ sơ mới (ID dòng đánh tiếp sau dòng cũ);
  - manifest.json bỏ mục của hồ sơ, tong_ket.json trừ số dòng / số trang của nó (merge_manifest / merge_total_result của Bước 4);
  - hẹn ghi sổ theo dõi ở nền (so_nen) như trang Rà soát sau mỗi lần lưu.

Trong một phiên, bảng rà soát ghi TRƯỚC (đang mở trong Excel → PermissionError, chưa dời gì ở phiên đó). Bên gọi dời thư mục nguồn của
hồ sơ (ho_so_quet / bieu_mau_da_ky) trước khi gọi remove_record_from_sessions và trả về chỗ cũ nếu remove_record_from_sessions hỏng — file đang mở ở đâu thì cũng "chưa đổi
gì". Chỉ chế độ máy; bên gọi giữ khóa và kiểm không có việc đang chạy (Bước 4 / 5 đang ghi cùng phiên).
"""

import os
from datetime import datetime
from pathlib import Path

from core import paths, so_nen
from ocr import ingest, review


def _code_key(code):
    return paths.config.dossier_code_key(code)


def _ids_of(ids, code):
    """ID dòng của mã `code` ('<Mã>#…', so theo dossier_code_key — không phân biệt hoa thường / NFC)."""
    key = _code_key(code)
    return [row_id for row_id in ids if '#' in str(row_id) and _code_key(str(row_id).rsplit('#', 1)[0]) == key]


def review_tables(batch):
    return paths.config.review_tables(batch['BATCH'])


def largest_row_number(code, batch):
    """Số n lớn nhất của ID dòng máy đọc '<Mã>#n' đã dùng trong các bảng rà soát của phiên (0 khi chưa có) — hồ sơ ghi lại vào cùng phiên
    đánh số tiếp, không trùng dòng cũ đã Loại bỏ (như id_dau của Bước 4)."""
    largest = 0
    for table in review_tables(batch):
        for row_id in _ids_of(review.review_ids(table), code):
            suffix = str(row_id).rsplit('#', 1)[-1]
            if suffix.isdigit():
                largest = max(largest, int(suffix))
    return largest


def sessions_with_record(code, locality, extra_sessions=(), check_tables=True):
    """Phiên của địa bàn đang có kết quả của hồ sơ: có JSON (config.ocr_done_dossier) → {'phien': tên thư mục ho_so/<Mã>/}; extra_sessions (phiên
    của thôn — hồ sơ lỗi khi OCR chưa có JSON nhưng đã có thư mục / dòng chờ) thêm vào khi có thư mục hoặc dòng của mã. check_tables=False
    (khung chi tiết trang Tiếp nhận — chỉ để hiện "Đã OCR ở phiên …"): không mở bảng rà soát, chỉ xét JSON / thư mục."""
    config = paths.config
    found = {entry['phien']: entry['thu_muc'] for entries in config.ocr_done_dossier(only_code=[code], batch_dir=locality['BATCH_DIR']).values() for entry in entries}
    for session in extra_sessions:
        if session in found:
            continue
        try:
            batch = config.batch_folder(session, batch_dir=locality['BATCH_DIR'])
        except ValueError:
            continue
        result_dir = ingest.result_dossier_folder(batch['BATCH'], code)
        if result_dir.is_dir() or (check_tables and any(_ids_of(review.review_ids(table), code) for table in review_tables(batch))):
            found[session] = result_dir.name if result_dir.is_dir() else ''
    return found


def _old_dir(batch_path):
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    name = f'_cu_{stamp}'
    for attempt in range(2, 100):                               # hai lần trong cùng một giây: không dời đè
        if not (Path(batch_path) / name).exists():
            break
        name = f'_cu_{stamp}-{attempt}'
    return Path(batch_path) / name


def remove_record_from_sessions(code, locality, note, extra_sessions=(), schedule_tracker=True):
    """Gỡ hồ sơ `code` khỏi mọi phiên đang có kết quả của nó (+ extra_sessions nếu có thư mục / dòng) → [{'phien', 'row_count' (dòng vừa đặt
    Loại bỏ), 'cu' (thư mục _cu_… đã dời vào, '' khi không có thư mục kết quả)}]. PermissionError khi bảng rà soát đang mở trong Excel
    (chưa đổi gì ở phiên đó), OSError khi không dời được thư mục kết quả."""
    config = paths.config
    step4 = paths.load_script('4_ocr_processor')
    removed = []
    for session, folder in sessions_with_record(code, locality, extra_sessions).items():
        batch = config.batch_folder(session, batch_dir=locality['BATCH_DIR'])
        removed_rows = 0
        for table in review_tables(batch):
            owned = set(_ids_of(review.review_ids(table), code))
            if not owned:
                continue
            changes = {row['_id']: {'_trang_thai': review.STATUS_REJECTED, **({} if row.get('_ghi_chu_kiem') else {'_ghi_chu': note})}
                   for row in review.read_review(table) if row['_id'] in owned and row.get('_trang_thai') != review.STATUS_REJECTED}
            if changes:
                review.update_review(table, changes, backup_dir=batch['REVIEW_BACKUP'])
                removed_rows += len(changes)
        old_name = ''
        source = batch['DOSSIER'] / folder if folder else None
        profile = None
        if source is not None and source.is_dir():
            profile = next((data for data in (step4._read_json(path) for path in sorted(source.glob('*.json')) if not path.name.startswith('_')) if isinstance(data, dict)), None)
            dest = _old_dir(batch['BATCH']) / 'ho_so'
            dest.mkdir(parents=True, exist_ok=True)
            os.replace(source, dest / folder)
            old_name = dest.parent.name
        old_manifest = step4._read_json(batch['MANIFEST']) if batch['MANIFEST'].exists() else None
        if isinstance(old_manifest, dict):
            run = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'go_ho_so': code, 'ly_do': note}
            manifest = step4.merge_manifest(old_manifest, [], [], session, old_manifest.get('don_vi') or '', old_manifest.get('nguon') or '', old_manifest.get('moi_truong') or {},
                                 time=run, set_code={_code_key(code)})
            manifest['thu_muc'] = old_manifest.get('thu_muc') or str(batch['DOSSIER'])
            if old_manifest.get('loai'):
                manifest['loai'] = old_manifest['loai']
            old_summary = step4._read_json(batch['SUMMARY']) if batch['SUMMARY'].exists() else None
            if isinstance(old_summary, dict):
                entries = step4._from_dict(manifest['files'])
                now = datetime.now()
                kept = {key: old_summary[key] for key in ('don_vi', 'loai', 'ma_xa') if key in old_summary}
                summary = step4.merge_total_result(old_summary, session, entries, ingest.group_by_dossier(entries), [], {'ho_so': 0, **{key: 0 for key in step4.PAGE_KEYS}},
                                     old_summary.get('moi_truong') or {}, now, now, {}, set(), run, kept, dossier_redo=[profile] if profile else ())
                step4.write_json(batch['SUMMARY'], summary)
            step4.write_json(batch['MANIFEST'], manifest)
        if schedule_tracker and batch['REVIEW'].exists():
            so_nen.scheduler().schedule(session, batch['REVIEW'])
        removed.append({'phien': session, 'so_dong': removed_rows, 'cu': old_name})
    return removed
