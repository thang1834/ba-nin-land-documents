"""Automatic Drive handover (24/11/2026 — user decision: EVERY Step 5 report exported on the server; docs/may-chu-trung-tam.md section 5g).

Each server-exported report (bo_chay.luu_bao_cao writes kiem["drive"] = {"trang_thai": "cho"}) is copied to the vault Drive account as a
folder named after the report, laid out inside like Step 5 beside the report:

  Bàn giao tự động — <xã>/                    locality folder (property banin_ban_giao_xa = locality id)
    <report name without extension>/          one folder per report (banin_ban_giao_bc = report id)
      <report name>.xlsx
      ThongBao_KetQua_<…>.docx                 when the registration-result notice is exported too
      <report name>_ho_so/<…>                  when GCN / GT dossiers are exported too — same tree as the ZIP download

Files are REAL COPIES (files.copy from vault files on Drive, copied on Google's side, the server uploads nothing): recipients open them
through the containing folder's link; shortcuts would not work. The server (drive.file scope) can only write into folders it created, so it
cannot write straight into a user-created handover folder: the user drags "Bàn giao tự động — <xã>" into the shared handover folder ONCE —
the server finds the folder by property (moves / renames still match), report folders created afterwards sit inside it and inherit the
parent folder's sharing. The code changes no sharing permission.

`python -m trung_tam.kho_drive ban-giao` (banin-ban-giao timer, every 2 minutes, after banin-kho-drive uploads vault files): each report
still "cho" — any file not yet on Drive (still on disk awaiting banin-kho-drive) waits for the next run; once complete, kiem["drive"] =
{"trang_thai": "xong", "id", "so_tep", "co", "xong_luc", "thieu"}. Every created item carries banin_ban_giao_bc + banin_khuc (sha1 of the
path inside the report folder): an interrupted run resumes without duplicates. A file that exists nowhere (neither disk nor Drive) goes to
"thieu" instead of waiting forever.
Reports exported before 24/11/2026 and reports pushed from the admin machine (day_len) have no kiem["drive"] — not delivered."""

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from sqlalchemy import select

from trung_tam import mo_hinh as M

ROOT_NAME = 'Bàn giao tự động — {}'
LOCALITY_PROPERTY = 'banin_ban_giao_xa'
REPORT_PROPERTY = 'banin_ban_giao_bc'
PATH_PROPERTY = 'banin_khuc'
FOLDER_MIME = 'application/vnd.google-apps.folder'
WAIT, DONE = 'cho', 'xong'
WORKERS = 6
MAX_MISSING_KEPT = 20


def url(folder_id):
    return f'https://drive.google.com/drive/folders/{folder_id}'


def _path_key(path):
    return hashlib.sha1(path.encode('utf-8'), usedforsecurity=False).hexdigest()  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def list_items(session, store, report):
    """[(path inside the report folder, sha256, byte count)]: the report, the notice, the GCN / GT dossier bundle (the list stored by
    bo_chay._cat_ho_so_kem — paths as in the dossier-button ZIP, minus the ZIP folder segment)."""
    check = report.kiem or {}
    file = session.get(M.FileRecord, report.tep_id)
    items = [(report.ten, file.sha256, file.co)]
    notice = check.get('thong_bao') or {}
    if notice.get('tep_id') and (t := session.get(M.FileRecord, notice['tep_id'])) is not None:
        items.append((notice.get('ten') or 'ThongBao_KetQua.docx', t.sha256, t.co))
    dossier = check.get('xuat_ho_so') or {}
    if dossier.get('tep_id') and (t := session.get(M.FileRecord, dossier['tep_id'])) is not None:
        root_name = dossier.get('ten') or f'{PurePosixPath(report.ten).stem}_ho_so'
        items += [(f'{root_name}/{d}', s, c) for d, s, c in json.loads(Path(store.open_file(t.sha256)).read_text(encoding='utf-8'))]
    return items


def emit(drive):
    """kiem["drive"] → the part returned to the page (GET /dia-ban/{id}/ban-giao-drive), or None (report not delivered to Drive)."""
    if not isinstance(drive, dict) or drive.get('trang_thai') not in (WAIT, DONE):
        return None
    return {'trang_thai': drive['trang_thai'], 'url': url(drive['id']) if drive.get('id') else None, 'so_tep': drive.get('so_tep'),
            'tong': drive.get('tong'), 'so_thieu': len(drive.get('thieu') or []), 'loi': drive.get('loi') or ''}


def _root_folder(drive, locality_id, locality_name):
    """Id of the "Bàn giao tự động — <xã>" folder — found by property (user moves / renames still match); created at the Drive root if absent."""
    existing = drive.files_list(f"mimeType = '{FOLDER_MIME}' and trashed = false and properties has "
                                f"{{ key='{LOCALITY_PROPERTY}' and value='{int(locality_id)}' }}", fields='id', order_by='createdTime')
    if existing:
        return existing[0]['id']
    return drive.create({'name': ROOT_NAME.format(locality_name), 'mimeType': FOLDER_MIME,
                      'properties': {LOCALITY_PROPERTY: str(int(locality_id))}}, fields='id')['id']


def _deliver_one(make_drive, store, report_id, locality_id, locality_name, name, items, workers=WORKERS):
    """Copy the `items` files (danh_sach) of report report_id into the Drive folder `name` → the new kiem["drive"]."""
    drive = make_drive()
    existing = {}
    for f in drive.files_list(f"trashed = false and properties has {{ key='{REPORT_PROPERTY}' and value='{int(report_id)}' }}",
                              fields='id,properties', order_by='createdTime'):
        existing.setdefault((f.get('properties') or {}).get(PATH_PROPERTY), f['id'])

    def _metadata(path, item_name, parent, is_folder=False):
        return {'name': item_name, 'parents': [parent], **({'mimeType': FOLDER_MIME} if is_folder else {}),
                'properties': {REPORT_PROPERTY: str(int(report_id)), PATH_PROPERTY: _path_key(path)}}

    if _path_key('') not in existing:
        existing[_path_key('')] = drive.create(_metadata('', name, _root_folder(drive, locality_id, locality_name), True), fields='id')['id']
    report_root = existing[_path_key('')]

    def _folder(path):
        """Id of the folder at relative `path` ('' = the report folder); created if missing, parents included."""
        if _path_key(path) not in existing:
            parent, _, item_name = path.rpartition('/')
            existing[_path_key(path)] = drive.create(_metadata(path, item_name, _folder(parent), True), fields='id')['id']
        return existing[_path_key(path)]

    needed, waiting, missing = [], 0, []
    for path, sha, _ in items:
        if _path_key(path) in existing:
            continue
        source = store.drive_id(sha)
        if source is None:
            if store.has_file(sha):
                waiting += 1                     # still on disk, the banin-kho-drive timer has not uploaded it: next run
            else:
                missing.append(path)
            continue
        parent, _, file_name = path.rpartition('/')
        needed.append((path, source, _metadata(path, file_name, _folder(parent))))

    local = threading.local()

    def _copy(entry):
        path, source, metadata = entry
        try:
            if not hasattr(local, 'drive'):
                local.drive = make_drive()
            return path, local.drive.copy(source, metadata, fields='id')['id'], None
        except Exception as e:                   # one failing file does not block the others; retried next run
            return path, None, f'{path}: {e}'
    errors = []
    with ThreadPoolExecutor(workers) as ex:
        for path, item_id, error in ex.map(_copy, needed):
            if item_id:
                existing[_path_key(path)] = item_id
            else:
                errors.append(error)
    copied = sum(1 for path, _, _ in items if _path_key(path) in existing)
    if waiting or errors:
        return {'trang_thai': WAIT, 'id': report_root, 'so_tep': copied, 'tong': len(items), 'loi': errors[0] if errors else ''}
    return {'trang_thai': DONE, 'id': report_root, 'so_tep': copied, 'tong': len(items),
            'co': sum(c for d, _, c in items if _path_key(d) in existing),
            'thieu': missing[:MAX_MISSING_KEPT], 'xong_luc': datetime.now(timezone.utc).isoformat(timespec='seconds')}


def sync(session_factory, make_drive, store, in_ra=print):
    """Deliver every report still "cho" to Drive → {'xong': [id], 'cho': [id], 'loi': [message]}. Reading the database, working with Drive
    and writing the result are three separate stages: no transaction is held while copying (a dossier bundle can be thousands of files)."""
    result = {'xong': [], 'cho': [], 'loi': []}
    with session_factory() as session:
        report_ids = session.execute(select(M.Report.id).where(M.Report.kiem['drive']['trang_thai'].astext == WAIT)
                                     .order_by(M.Report.id)).scalars().all()
    for report_id in report_ids:
        try:
            with session_factory() as session:
                report = session.get(M.Report, report_id)
                locality = session.get(M.Locality, report.dia_ban_id)
                job = (report.dia_ban_id, locality.ten_xa, PurePosixPath(report.ten).stem, list_items(session, store, report))
            updated, error = _deliver_one(make_drive, store, report_id, *job), None
        except Exception as e:                   # Drive not answering, dossier bundle gone from the vault…: keep "cho", record the error, retry next run
            error = f'{type(e).__name__}: {e}'
            result['loi'].append(f'báo cáo {report_id}: {error}')
        with session_factory.begin() as session:
            report = session.get(M.Report, report_id)
            if error is not None:                # keep what the previous run already knew (folder, copied count)
                updated = {**((report.kiem or {}).get('drive') or {}), 'trang_thai': WAIT, 'loi': error}
            report.kiem = {**(report.kiem or {}), 'drive': updated}
        result[updated['trang_thai']].append(report_id)
        if updated['trang_thai'] == DONE:
            in_ra(f'ban giao Drive: báo cáo {report_id} xong, {updated["so_tep"]} tệp')
    return result
