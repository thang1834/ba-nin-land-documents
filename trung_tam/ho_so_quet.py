"""Hồ sơ quét chờ OCR trên máy chủ trung tâm (GĐ5, bảng ho_so_quet) — thay thư mục nguồn của Bước 4 trên máy:
dau_vao/ho_so_quet/<đơn vị>/ (hồ sơ GCN) và dau_vao/bieu_mau_da_ky/<thôn>/ (đơn ĐKĐĐ, `--loai ddk`). Mỗi dòng một file: đường dẫn
trong thư mục đơn vị (như trên máy) + tệp trong kho tệp (sha256).

- `day_len` (máy quản trị) và phần Tiếp nhận đưa file vào bằng `ghi` (thêm / thay theo đường dẫn).
- Máy thợ dựng lại thư mục đơn vị từ `doc` rồi chạy nguyên Bước 4. Bước 4 đổi thư mục nguồn (sắp hồ sơ vào thư mục <Mã>/, ghép ảnh
  thành PDF, dời ảnh đã ghép vào _anh_da_ghep/, đặt mã cho thư mục đơn) → máy thợ gửi phần khác nhau (bỏ / thêm), máy chủ áp bằng `ap_doi`:
  dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc máy thợ dựng (ai đó vừa thay file đó thì giữ), dòng thêm đã có thì thôi."""

import hashlib
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath

from sqlalchemy import delete, select

from trung_tam import mo_hinh as MODELS

MAX_ZIP_SIZE = 300 * 1024 * 1024           # = bao_mat.TRAN_THAN (thân yêu cầu lớn nhất máy chủ nhận)
FILE_SIZE_IN_ZIP = 60 * 1024 * 1024         # = routers/don_dkdd.MAX_FILE_BYTES (một tệp tải lên kho)
TOTAL_SIZE_IN_ZIP = 1024 ** 3          # = config.ZIP_MAX_TOTAL_BYTES (trần tổng giải nén ingest.check_zip xét theo header);
#                                            giai_nen_zip đếm thêm byte THỰC cộng dồn vào kho theo đúng trần này (#1029) — header
#                                            khai nhỏ hơn thực tế cũng không đưa quá trần vào kho; không hạ trần gói thật.
RECORD_SUFFIXES = ('.pdf', '.jpg', '.jpeg', '.png', '.tif', '.tiff')    # = DUOI_HO_SO của ui/web may-tho.ts (Đưa thư mục hồ sơ lên)


def normalize_path(path):
    """Đường dẫn trong thư mục đơn vị → dạng chuẩn 'a/b.pdf'; đường dẫn tuyệt đối, có '..', rỗng → ValueError."""
    text = str(path or '').replace('\\', '/').strip().strip('/')
    parts = [part for part in text.split('/') if part not in ('', '.')]
    if not parts or any(part == '..' or ':' in part for part in parts):
        raise ValueError(f'đường dẫn không hợp lệ: {path!r}')
    return str(PurePosixPath(*parts))


def file_id(session, sha256, size):
    """id của tệp trong bảng `tep` (thêm dòng nếu chưa có) — tệp phải đã nằm trong kho tệp."""
    file_id_value = session.execute(select(MODELS.FileRecord.id).where(MODELS.FileRecord.sha256 == sha256)).scalar()
    if file_id_value is None:
        row = MODELS.FileRecord(sha256=sha256, co=size)
        session.add(row)
        session.flush()
        file_id_value = row.id
    return file_id_value


def read(session, locality_id, kind, unit):
    """→ {đường dẫn: (sha256, số byte)} file của một đơn vị."""
    return {path: (sha256, size) for path, sha256, size in session.execute(
        select(MODELS.ScannedDossier.duong, MODELS.FileRecord.sha256, MODELS.FileRecord.co).join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.ScannedDossier.tep_id)
        .where(MODELS.ScannedDossier.dia_ban_id == locality_id, MODELS.ScannedDossier.loai == kind, MODELS.ScannedDossier.don_vi == unit).order_by(MODELS.ScannedDossier.duong))}


def units(session, locality_id):
    """→ [{loai, don_vi, so_tep, so_ho_so}] mọi đơn vị có file chờ của địa bàn."""
    counts = {}
    for kind, unit, path in session.execute(select(MODELS.ScannedDossier.loai, MODELS.ScannedDossier.don_vi, MODELS.ScannedDossier.duong)
                                            .where(MODELS.ScannedDossier.dia_ban_id == locality_id)):
        entry = counts.setdefault((kind, unit), {'so_tep': 0, 'ho_so': set()})
        entry['so_tep'] += 1
        if '/' in path:
            entry['ho_so'].add(path.split('/', 1)[0])
    return [{'loai': kind, 'don_vi': unit, 'so_tep': entry['so_tep'], 'so_ho_so': len(entry['ho_so'])}
            for (kind, unit), entry in sorted(counts.items())]


def write(session, locality_id, kind, unit, files, user_id=None, remove_others=False):
    """Đưa file vào đơn vị: files [(đường dẫn, sha256, số byte)] — tệp đã nằm trong kho tệp. Cùng đường dẫn khác nội dung thì thay.
    remove_others=True: đường dẫn đang có mà không nằm trong files thì gỡ (đẩy lại cả thư mục từ máy quản trị).
    → {'them', 'thay', 'giu', 'bo'}."""
    current = {row.duong: row for row in session.execute(
        select(MODELS.ScannedDossier).where(MODELS.ScannedDossier.dia_ban_id == locality_id, MODELS.ScannedDossier.loai == kind,
                                      MODELS.ScannedDossier.don_vi == unit)).scalars()}
    result = {'them': 0, 'thay': 0, 'giu': 0, 'bo': 0}
    seen = set()
    for path, sha256, size in files:
        path = normalize_path(path)
        if path in seen:
            continue
        seen.add(path)
        file_id_value = file_id(session, sha256, size)
        row = current.get(path)
        if row is None:
            session.add(MODELS.ScannedDossier(dia_ban_id=locality_id, loai=kind, don_vi=unit, duong=path, tep_id=file_id_value, nguoi_tao_id=user_id))
            result['them'] += 1
        elif row.tep_id != file_id_value:
            row.tep_id = file_id_value
            result['thay'] += 1
        else:
            result['giu'] += 1
    if remove_others:
        remove_ids = [row.id for path, row in current.items() if path not in seen]
        if remove_ids:
            session.execute(delete(MODELS.ScannedDossier).where(MODELS.ScannedDossier.id.in_(remove_ids)))
            result['bo'] = len(remove_ids)
    session.flush()
    return result


def apply_change(session, locality_id, kind, unit, removed, added, user_id=None):
    """Áp thay đổi Bước 4 đã làm với thư mục nguồn trên máy thợ. removed: [(đường dẫn, sha256 lúc dựng)]; added: [(đường dẫn, sha256, số
    byte)] (tệp đã trong kho). Dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc dựng; đường dẫn thêm đã có (người khác vừa đưa lên) thì giữ bản
    đang có. → {'bo', 'them', 'giu_cua_nguoi_khac'}."""
    current = {row.duong: row for row in session.execute(
        select(MODELS.ScannedDossier).where(MODELS.ScannedDossier.dia_ban_id == locality_id, MODELS.ScannedDossier.loai == kind,
                                      MODELS.ScannedDossier.don_vi == unit)
        .with_for_update()).scalars()}
    sha_by_id = dict(session.execute(
        select(MODELS.FileRecord.id, MODELS.FileRecord.sha256).where(MODELS.FileRecord.id.in_([row.tep_id for row in current.values()] or [0]))).all())
    result = {'bo': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    delete_ids = []
    for path, sha256 in removed:
        row = current.get(normalize_path(path))
        if row is None:
            continue
        if sha_by_id.get(row.tep_id) == sha256:
            delete_ids.append(row.id)
            current.pop(row.duong)
        else:
            result['giu_cua_nguoi_khac'] += 1
    if delete_ids:
        session.execute(delete(MODELS.ScannedDossier).where(MODELS.ScannedDossier.id.in_(delete_ids)))
        result['bo'] = len(delete_ids)
    for path, sha256, size in added:
        path = normalize_path(path)
        if path in current:
            if sha_by_id.get(current[path].tep_id) != sha256:
                result['giu_cua_nguoi_khac'] += 1
            continue
        row = MODELS.ScannedDossier(dia_ban_id=locality_id, loai=kind, don_vi=unit, duong=path, tep_id=file_id(session, sha256, size),
                              nguoi_tao_id=user_id)
        session.add(row)
        current[path] = row
        result['them'] += 1
    session.flush()
    return result


def extract_zip(zip_path, unit, store):
    """File .zip hồ sơ quét của một đơn vị (trang Chạy bước OCR của bản web, 18/11/2026) → tệp vào kho tệp. Kiểm bằng lõi Bước 4
    ingest.check_zip (đường dẫn tuyệt đối, '..', symlink, quá nhiều mục / quá lớn, nghi zip bomb) trước khi đọc mục nào; đường dẫn giữ như
    trong ZIP (Bước 4 ở máy thợ tự xếp vào <Mã>/ như thư mục đưa lên), bỏ thư mục gốc trùng tên đơn vị (nén cả thư mục "Thôn A"). Chỉ nhận
    PDF / ảnh (RECORD_SUFFIXES), mỗi tệp ≤ CO_TEP_TRONG_ZIP; bỏ file ẩn, __MACOSX, ZIP lồng.
    → {'loi': câu khi cả ZIP bị từ chối, 'tep': [(đường dẫn, sha256, số byte)], 'bo': [{'ten', 'ly_do'}]}."""
    from trung_tam import so_sach as BOOKS
    BOOKS.error()
    from ocr import ingest
    try:
        errors = ingest.check_zip(zip_path)
    except (zipfile.BadZipFile, OSError, ValueError):
        return {'loi': 'File ZIP hỏng, không mở được.', 'tep': [], 'bo': []}
    if errors:
        return {'loi': 'ZIP bị từ chối: ' + '; '.join(errors[:5]), 'tep': [], 'bo': []}
    nfc = lambda text: unicodedata.normalize('NFC', text)          # noqa: E731
    files, skipped, total_actual = [], [], 0
    with zipfile.ZipFile(zip_path) as archive:
        entries = [(info, name) for info in archive.infolist() if not info.is_dir()
                   for name in [nfc(info.filename.replace('\\', '/')).strip('/')]
                   if not any(part.startswith('.') or part == '__MACOSX' for part in name.split('/'))]     # file ẩn, rác của macOS
        roots = {name.split('/', 1)[0] for _, name in entries}
        strip_root = (len(roots) == 1 and all('/' in name for _, name in entries)
                      and next(iter(roots)).casefold() == nfc(unit).strip().casefold())
        for index, (info, name) in enumerate(entries):
            path = name.split('/', 1)[1] if strip_root else name
            if not path.lower().endswith(RECORD_SUFFIXES):
                skipped.append({'ten': name, 'ly_do': 'ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại' if path.lower().endswith('.zip')
                                else 'không phải PDF / ảnh'})
                continue
            if info.file_size > FILE_SIZE_IN_ZIP:
                skipped.append({'ten': name, 'ly_do': f'lớn hơn {FILE_SIZE_IN_ZIP // (1024 * 1024)} MB'})
                continue
            try:
                path = normalize_path(path)
            except ValueError:
                skipped.append({'ten': name, 'ly_do': 'đường dẫn không hợp lệ'})
                continue
            # #1029: chép mục theo khúc ra tệp tạm, đếm byte thực + băm trong lúc chép — header file_size nói dối
            # (giải nén thật vượt trần) cũng bị bỏ, và không mục 60 MB nào nằm trọn trong RAM.
            handle = tempfile.NamedTemporaryFile(prefix='banin_muc_zip_', delete=False)
            temp_path = Path(handle.name)
            try:
                entry_size, digest, too_big = 0, hashlib.sha256(), False
                with handle, archive.open(info) as source:
                    while chunk := source.read(1024 * 1024):
                        entry_size += len(chunk)
                        if entry_size > FILE_SIZE_IN_ZIP:
                            too_big = True
                            break
                        digest.update(chunk)
                        handle.write(chunk)
                if too_big:
                    skipped.append({'ten': name, 'ly_do': f'lớn hơn {FILE_SIZE_IN_ZIP // (1024 * 1024)} MB'})
                    continue
                if total_actual + entry_size > TOTAL_SIZE_IN_ZIP:
                    # #1029: tổng byte thực đã vào kho + mục này vượt trần tổng (check_zip chỉ xét header khai báo):
                    # bỏ mục này và mọi mục còn lại, không giải nén tiếp — như extract_zip đếm cộng dồn, hai bản.
                    reason = 'tổng dung lượng giải nén của ZIP vượt trần'
                    skipped.append({'ten': name, 'ly_do': reason})
                    skipped.extend({'ten': rest_name, 'ly_do': reason} for _rest_info, rest_name in entries[index + 1:])
                    break
                total_actual += entry_size
                sha256 = digest.hexdigest()
                from trung_tam.tai_len import chunks as chunks
                size, _ = store.receive_file(sha256, chunks(temp_path))
                files.append((path, sha256, size))
            finally:
                temp_path.unlink(missing_ok=True)
    return {'loi': '', 'tep': files, 'bo': skipped}
