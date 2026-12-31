"""Bản Google Sheet CỐ ĐỊNH của file Báo cáo ngày (BÁO CÁO CÔNG VIỆC) để lãnh đạo theo dõi (18/11/2026 — docs/may-chu-trung-tam.md mục 5t).

File báo cáo của địa bàn nằm trong cây tệp (bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx); kho tệp đưa nó lên Drive dưới tên = sha256 nên mỗi lần
sửa là một file mới, không có chỗ cố định để mở / chia sẻ. Ở đây máy chủ giữ MỘT Google Sheet mỗi địa bàn trên Drive tài khoản kho
(token TRUNG_TAM_KHO_DRIVE_TOKEN, phạm vi drive.file), thư mục `Bá Nin — Dữ liệu/<xã>/0. Bảng theo dõi` (muc_luc_drive.thu_muc_bang), tên
`Báo cáo công việc — <xã>`: lần đầu tải xlsx lên thành Sheet, các lần sau THAY NỘI DUNG chính Sheet đó (giữ ID → link và người được chia
sẻ không đổi). Sheet tạo trước 22/11/2026 nằm ở thư mục `Bá Nin — báo cáo công việc`: lệnh muc-luc dời sang (giữ ID).

Sheet nhận ra bằng properties {banin_bao_cao_ngay: <id địa bàn>}, sha256 của bản xlsx đã đưa lên ở banin_sha256 (bản trên Drive đã đúng
thì không tải lại). Hai lượt đồng bộ cùng lúc, kể cả ở hai tiến trình máy chủ, đi lần lượt (khoa_chung 'sheet:…') và cùng nhớ id Sheet ở
bảng sheet_nho: Drive tìm theo thuộc tính có khi chưa thấy Sheet vừa tạo vài giây trước — chỉ dựa vào tìm thì lượt sau tạo Sheet thứ hai.
Bản nhớ quá NHO_GIAY thì tìm lại trên Drive. Người dùng xóa Sheet trên Drive → lượt sau tạo Sheet mới (link mới).

Sheet Sổ theo dõi theo thôn (20/11/2026 — trung_tam/so_theo_doi_sheet.py) đi cùng đường: dong_bo_chung, cùng thư mục, thuộc tính nhận ra
riêng (banin_so_theo_doi), chia sẻ bằng chính các hàm ở cuối file."""

import re
import threading
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import khoa_chung as KC
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML

KEY_FOLDER = 'banin_bao_cao'          # thuộc tính của thư mục `Bá Nin — báo cáo công việc` cũ (muc_luc_drive dời Sheet đi, thư mục để lại)
LOCALITY_LOCK = 'banin_bao_cao_ngay'
KEY_SHA = 'banin_sha256'
KEY_TABLE_FOLDER = 'thu_muc_bang'      # dòng của bảng sheet_nho giữ id thư mục "0. Bảng theo dõi"; cũng là tên khóa chung lúc tạo nó
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
# Lượng từ chiếm hữu (possessive, Python 3.11+): không quay lui chồng chéo quanh dấu chấm miền — tránh ReDoS đa thức (CodeQL py/polynomial-redos)
EMAIL = re.compile(r'^[^@\s]++@[^@\s.]++(?:\.[^@\s.]++)++$')

_locks_guard = threading.Lock()
_locks = {}                  # (thuộc tính, id địa bàn) → Lock: cùng tiến trình chỉ một luồng mở kết nối chờ khóa chung
CACHE_SECONDS = 3600


def url(sheet_id):
    return f'https://docs.google.com/spreadsheets/d/{sheet_id}/edit'


def _lock_for(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _read_memory(connection, key, locality_id):
    row = connection.execute(select(M.SheetCache.id_sheet, M.SheetCache.dau).where(
        M.SheetCache.khoa == key, M.SheetCache.dia_ban_id == locality_id,
        M.SheetCache.luc > func.clock_timestamp() - timedelta(seconds=CACHE_SECONDS))).first()
    return tuple(row) if row is not None else None


def _write_memory(connection, key, locality_id, sheet_id, mark):
    values = {'id_sheet': sheet_id, 'dau': mark, 'luc': func.clock_timestamp()}
    connection.execute(pg_insert(M.SheetCache).values(khoa=key, dia_ban_id=locality_id, **values)
               .on_conflict_do_update(index_elements=['khoa', 'dia_ban_id'], set_=values))


def _known_sheet(connection, drive, key, locality_id):
    """(id Sheet, dấu bản đã đưa lên) | None — connection: kết nối đang giữ khóa 'sheet' của nó."""
    known = _read_memory(connection, key, locality_id)
    if known is None and (known := _find_sheet(drive, locality_id, key)) is not None:
        _write_memory(connection, key, locality_id, *known)
    return known


def has_sheet(engine, drive, key, locality_id):
    """Địa bàn đã có Sheet loại `key` chưa."""
    with KC.keep(engine, 'sheet', key, locality_id) as connection:
        return _known_sheet(connection, drive, key, locality_id) is not None


def _find_sheet(drive, locality_id, key=LOCALITY_LOCK):
    """(id Sheet, sha256 đã đưa) của địa bàn trên Drive, hoặc None. Có hai (tạo đồng thời từ hai tiến trình) → lấy cái tạo trước.
    key: thuộc tính nhận ra loại Sheet (Báo cáo ngày, Sổ theo dõi theo thôn — trung_tam/so_theo_doi_sheet.py)."""
    query = f"properties has {{ key='{key}' and value='{int(locality_id)}' }} and trashed = false"
    known = drive.files_list(query, fields='id,properties', order_by='createdTime')
    return (known[0]['id'], (known[0].get('properties') or {}).get(KEY_SHA)) if known else None


def _is_not_found(error):
    return getattr(error, 'status', None) == 404


def sync_shared(engine, drive, key, locality_id, commune_name, sheet_name, version):
    """Sheet loại `key` của địa bàn mang đúng bản mới nhất → id Sheet. version() → (dấu nhận ra bản: sha256 file, dấu của dữ liệu…, hàm ra
    bytes xlsx), gọi SAU khi tới lượt: lượt chờ lâu không đưa bản cũ đè bản mới. Dấu đã đúng thì không dựng, không tải lên. commune_name, sheet_name:
    thư mục xã và tên Sheet khi phải tạo mới."""
    with _lock_for((key, locality_id)), KC.keep(engine, 'sheet', key, locality_id) as connection:
        known = _known_sheet(connection, drive, key, locality_id)
        mark, content = version()
        if known and known[1] == mark:
            return known[0]
        data = content()
        uploaded = None
        if known:
            try:
                uploaded = drive.upload(data, {'properties': {KEY_SHA: mark}}, file_id=known[0], mime=MIME_XLSX, fields='id')
            except Exception as error:
                if not _is_not_found(error):            # Sheet đã bị xóa hẳn trên Drive → tạo lại
                    raise
        if uploaded is None:
            KC.lock_on(connection, KEY_TABLE_FOLDER)
            folder = _read_memory(connection, KEY_TABLE_FOLDER, locality_id)
            if folder is None:
                folder = (ML.table_folder(drive, locality_id, commune_name), None)
                _write_memory(connection, KEY_TABLE_FOLDER, locality_id, *folder)
            uploaded = drive.upload(data, {'name': sheet_name, 'mimeType': MIME_SHEET, 'parents': [folder[0]],
                                'properties': {key: str(int(locality_id)), KEY_SHA: mark}}, mime=MIME_XLSX, fields='id')
        _write_memory(connection, key, locality_id, uploaded['id'], mark)
        return uploaded['id']


def sync(engine, drive, store, locality_id, commune_name, sha256):
    """Sheet Báo cáo ngày của địa bàn mang đúng nội dung file báo cáo hiện có (sha256(): tệp trong kho tệp) → id Sheet. Đã đúng thì không
    gọi tải lên."""
    def version():
        digest = sha256()
        return digest, lambda: Path(store.open_file(digest)).read_bytes()
    return sync_shared(engine, drive, LOCALITY_LOCK, locality_id, commune_name, f'Báo cáo công việc — {commune_name}', version)


# ------------------------------------------------------------------------------------------------------------ chia sẻ
def viewer(drive, sheet_id):
    """[{email, vai}] những người có quyền trên Sheet (chủ — tài khoản kho — trước), bỏ quyền không theo Gmail."""
    viewers = [{'email': permission['emailAddress'].lower(), 'vai': permission.get('role', '')} for permission in drive.list_permissions(sheet_id)
          if permission.get('type') == 'user' and permission.get('emailAddress')]
    return sorted(viewers, key=lambda viewer: (viewer['vai'] != 'owner', viewer['email']))


def add_viewer(engine, drive, sheet_id, email, send_mail):
    """Cho `email` quyền xem Sheet → True; đã có quyền (bất kỳ vai nào) → False, không đổi gì. send_mail: Google gửi thư báo kèm link. Hai
    người bấm cùng lúc đi lần lượt (không gửi hai thư)."""
    email = email.strip().lower()
    with KC.keep(engine, 'chia_se', sheet_id):
        if any(permission['email'] == email for permission in viewer(drive, sheet_id)):
            return False
        drive.create_permission(sheet_id, {'type': 'user', 'role': 'reader', 'emailAddress': email}, send_email=send_mail)
        return True


def remove_viewer(engine, drive, sheet_id, email):
    """Bỏ quyền của `email` → True; không có / là chủ → False. Quyền không mang email (`anyone` — ai có link, `domain`) không bao giờ
    khớp: email rỗng (`?email=`) từng bỏ nhầm quyền "bất kỳ ai có link" (28/11/2026)."""
    email = email.strip().lower()
    with KC.keep(engine, 'chia_se', sheet_id):
        for permission in drive.list_permissions(sheet_id):
            permission_email = (permission.get('emailAddress') or '').lower()
            if permission_email and permission_email == email and permission.get('role') != 'owner':
                drive.remove_permission(sheet_id, permission['id'])
                return True
        return False
