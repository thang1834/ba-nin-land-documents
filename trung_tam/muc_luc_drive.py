"""Thư mục "Bá Nin — Dữ liệu" trên Drive tài khoản kho: tệp kho mang tên thật, xếp theo luồng công việc (người dùng chốt 22/11/2026, thay
thư mục "Bá Nin — xem theo hồ sơ" 18/11/2026 xếp theo bảng CSDL — docs/quan-tri-may-chu.md mục 3).

Kho tệp trên Drive (`<thư mục hệ thống>/kho_tep`, trung_tam/kho_drive.py) đặt tên tệp = sha256 nội dung; tên thật nằm trong CSDL. Thư mục
này chỉ chứa **lối tắt** (shortcut) mang tên thật trỏ vào tệp kho — không tốn dung lượng, không bao giờ chạm tệp trong kho — và các Google
Sheet cố định:

  <xã>/0. Bảng theo dõi/                                  Sheet Báo cáo công việc, Sổ theo dõi theo thôn, Danh sách phân loại
  <xã>/1. Đầu vào/Excel tổ dân phố/…                      tep_dia_ban dau_vao/excel/
                 /Bản đồ địa chính (.dgn)/<bộ>/…          tep_dia_ban dau_vao/ban_do/
                 /Scan GCN-GT/<thôn>/… , Scan đơn ĐKĐĐ/<thôn>/…   ho_so_quet loại gcn / ddk
  <xã>/2. Phân loại (Bước 1)/[<TDP>/]…                    PHAN_LOAI_DAT.xlsx, theo_thon/, theo_thon_cu/ của phiên Bước 1 mới nhất mỗi TDP
                                                          (tầng <TDP> chỉ khi xã có từ hai TDP)
  <xã>/3. Hồ sơ đã xử lý/GCN-GT/<thôn>/<mã>/…             ho_so_tep của phiên ocr_*
                        /Đơn ĐKĐĐ/<thôn>/<mã>/…           ho_so_tep của phiên ddk_* gộp don_dkdd chưa hủy (cùng tệp chỉ hiện một lần)
  <xã>/4. Báo cáo/Bước 5/<thôn>/… , Cả xã / Cả phường / Cả đặc khu/… (theo cấp địa bàn, #1677), Báo cáo ngày/…   bao_cao, tep_dia_ban bao_cao_ngay/
  <xã>/9. Lưu trữ/<đường dẫn>                             tep_dia_ban khác (kể cả _luu_tru_may/)

`python -m trung_tam.kho_drive muc-luc` (timer banin-muc-luc, 15 phút / lần) đưa cây trên Drive về đúng CSDL với ít lệnh ghi nhất: mục
đang có được dời / đổi tên thay vì bỏ rồi tạo lại (kể cả dời nguyên một thư mục), cái thiếu mới tạo, cái thừa vào thùng rác — luôn bỏ
SAU khi đã thêm / dời. Không nhớ gì giữa hai lượt: lượt nào cũng đọc cây đang có trên Drive rồi tính lại, nên đứt giữa chừng thì lượt sau
làm tiếp. Nhận ra mục: thuộc tính `banin_muc_luc` ('goc' = thư mục gốc, '1' = mục bên trong); thư mục theo (thư mục cha, `khuc` = sha1 tên
mà máy chủ đặt) nên người dùng đổi tên thư mục trên Drive thì máy chủ vẫn dùng thư mục đó, không tạo cái thứ hai; không thấy thì theo
nội dung (thư mục đang chứa phần lớn đúng các lối tắt cần có). Lối tắt theo (thư mục, tệp đích, tên). Tệp chưa lên Drive thì để lượt sau."""

import hashlib
import threading
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT_NAME = 'Bá Nin — Dữ liệu'
OLD_ROOT_NAME = 'Bá Nin — xem theo hồ sơ'
ATTRIBUTE = 'banin_muc_luc'
TABLE_LOCK = 'banin_bang_theo_doi'               # thư mục "0. Bảng theo dõi" của địa bàn: thuộc tính này = id địa bàn
MIME_FOLDER = 'application/vnd.google-apps.folder'
MIME_SHORTCUT = 'application/vnd.google-apps.shortcut'
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
META_ROOT = {'name': ROOT_NAME, 'mimeType': MIME_FOLDER, 'properties': {ATTRIBUTE: 'goc'}}
COUNT = 6
ERROR_MAXIMUM = 20
_table_lock = threading.Lock()                  # ba loại Sheet của một xã đồng bộ ở ba luồng: chỉ một luồng tạo thư mục

TABLE, FIRST_IN, CLASSIFICATION, PROCESS, REPORT, STORAGE = ('0. Bảng theo dõi', '1. Đầu vào', '2. Phân loại (Bước 1)', '3. Hồ sơ đã xử lý',
                                                    '4. Báo cáo', '9. Lưu trữ')
GCN, FORM = 'GCN-GT', 'Đơn ĐKĐĐ'

# order by: hai tệp khác nhau cùng một đường dẫn thì tệp nào mang đuôi " (2)" phải như nhau ở mọi lượt
_SQL = {
    'ho_so': """
        select d.ten_xa, d.id, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', h.ma, x.ten, t.sha256 from ho_so_tep x
          join ho_so h on h.id = x.ho_so_id join phien_ocr p on p.id = h.phien_ocr_id join dia_ban d on d.id = p.dia_ban_id
          join tep t on t.id = x.tep_id order by x.id""",
    'quet': """
        select d.ten_xa, q.loai, q.don_vi, q.duong, t.sha256 from ho_so_quet q join dia_ban d on d.id = q.dia_ban_id
          join tep t on t.id = q.tep_id order by q.id""",
    'don': """
        select d.ten_xa, n.thon, n.ma, a.sha256, b.sha256 from don_dkdd n join dia_ban d on d.id = n.dia_ban_id
          left join tep a on a.id = n.tep_don_id left join tep b on b.id = n.tep_cccd_id where n.trang_thai <> 'huy' order by n.id""",
    'bao_cao': """
        select d.ten_xa, d.id, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', b.ten, t.sha256, d.ma, d.cau_hinh from bao_cao b
          join dia_ban d on d.id = b.dia_ban_id left join phien_ocr p on p.id = b.phien_ocr_id join tep t on t.id = b.tep_id order by b.id""",
    'dia_ban': """
        select d.ten_xa, d.id, f.duong, t.sha256 from tep_dia_ban f join dia_ban d on d.id = f.dia_ban_id join tep t on t.id = f.tep_id
         order by f.id""",
    # tên thôn đã biết của địa bàn (thôn đã khai, thôn của hồ sơ quét) — phiên thiếu đơn vị trong manifest / tổng kết thì dò theo đây
    'thon': """
        select dia_ban_id, ten from thon union select distinct dia_ban_id, don_vi from ho_so_quet order by 1, 2""",
    'phan_loai': 'select distinct dia_ban_id, phien, tdp from phan_loai_thua order by 1, 2, 3',
}


# ------------------------------------------------------------------------------------------------------------ cây theo CSDL
def _segment_name(value):
    """Một khúc đường dẫn trên Drive: bỏ khoảng trắng thừa; '/' '\\' trong tên không tách khúc."""
    value = ' '.join(unicodedata.normalize('NFC', str(value or '')).replace('/', '-').replace('\\', '-').split())
    return value or '_'


def whole_commune_folder(code, locality_config):
    """Tên thư mục báo cáo không phiên theo cấp địa bàn (#1677): 'Cả xã' / 'Cả phường' / 'Cả đặc khu' — xã và chưa biết cấp giữ
    'Cả xã'. Cấp qua cap_dia_ban.commune_level (Địa chỉ 2 cấp của địa bàn → bảng có sẵn → ''), chữ qua config.whole_commune_owner.
    Bản Rust: muc_luc::ten_ca_xa (loi::thon::chu_ca_xa)."""
    from types import SimpleNamespace

    from trung_tam import cap_dia_ban
    locality = SimpleNamespace(ma=code, cau_hinh=locality_config if isinstance(locality_config, dict) else {})
    word = cap_dia_ban._config().whole_commune_owner(cap_dia_ban.commune_level(locality))
    return word[:1].upper() + word[1:]


def _add(tree, path, sha):
    """Thêm (đường dẫn → sha256); hai tệp khác nhau cùng một đường dẫn thì tệp sau mang đuôi " (2)", " (3)"…"""
    path = tuple(_segment_name(key) for key in path)
    base, n = path, 1
    while tree.get(path, sha) != sha:
        n += 1
        name = base[-1]
        batch = name.rfind('.')
        name = f'{name[:batch]} ({n}){name[batch:]}' if batch > 0 else f'{name} ({n})'
        path = base[:-1] + (name,)
    tree[path] = sha


def _classification_sessions(connection):
    """{id địa bàn: {phiên Bước 1 mới nhất của một TDP: TDP}} (bảng phan_loai_thua)."""
    from sqlalchemy import text
    out = defaultdict(dict)
    for db_id, session, tdp in connection.execute(text(_SQL['phan_loai'])):
        if session:
            out[db_id][session] = tdp
    return out


def _locality_file_place(path, step1_sessions, config):
    """Chỗ (các khúc sau tên xã) của một tệp cây tệp địa bàn; phien_b1: {phiên Bước 1 mới nhất: TDP} của xã."""
    if not any(key.startswith('_cu_') for key in path):
        if path[:2] == ['dau_vao', 'excel'] and len(path) > 2:
            return FIRST_IN, 'Excel tổ dân phố', *path[2:]
        if path[:2] == ['dau_vao', 'ban_do'] and len(path) > 2:
            return FIRST_IN, 'Bản đồ địa chính (.dgn)', *path[2:]
        if path[0] == 'dot' and len(path) > 3 and path[2] == 'phan_loai' and path[1] in step1_sessions and (
                path[3].lower().endswith('.xlsx') if len(path) == 4 else path[3] in (config.CLASSIFICATION_BY_VILLAGE, config.CLASSIFICATION_BY_OLD_VILLAGE)):
            level = (step1_sessions[path[1]] or path[1],) if len(step1_sessions) > 1 else ()
            return CLASSIFICATION, *level, *path[3:]
        if path[0] == 'bao_cao_ngay' and len(path) == 2 and path[1].lower().endswith('.xlsx'):
            return REPORT, 'Báo cáo ngày', path[1]
    return STORAGE, *path


def desired_tree(connection):
    """{(xã, nhóm, …, tên file): sha256} — mọi tệp kho có tên thật trong CSDL."""
    from sqlalchemy import text

    from trung_tam import so_sach as LEDGER
    config, _, _ = LEDGER.error()
    tree = {}

    villages = defaultdict(list)
    for db_id, name in connection.execute(text(_SQL['thon'])):
        villages[db_id].append(name)
    cache = {}

    def village_of(db_id, session, *units):
        """Thôn của phiên: đơn vị ghi trong manifest / tổng kết; không có thì thôn đã biết cho ra đúng mã phiên; không nữa thì mã phiên."""
        if (db_id, session) not in cache:
            unit = next((config.unit_name(d) for d in units if d and d.strip()), '')
            if not unit:
                code_of = config.dkdd_session_of if session.startswith(config.DKDD_SESSION_PREFIX) else config.ocr_session_of
                unit = next((t for t in villages[db_id] if not config.unit_error(t) and code_of(t) == session), session)
            cache[db_id, session] = unit
        return cache[db_id, session]

    seen, record_of, code_names = defaultdict(set), {}, {}      # đơn ĐKĐĐ: {(xã, khóa mã): {sha}}, {(xã, sha): (xã, khóa mã)}, tên thư mục
    for locality, db_id, session, unit, unit2, code, name, sha in connection.execute(text(_SQL['ho_so'])):
        village = village_of(db_id, session, unit, unit2)
        if session.startswith(config.DKDD_SESSION_PREFIX):
            key = (locality, config.dossier_code_key(code))
            if sha in seen[key]:
                continue
            seen[key].add(sha)
            record_of[locality, sha] = key
            _add(tree, (locality, PROCESS, FORM, village, code_names.setdefault((key, village), code), name), sha)
        else:
            _add(tree, (locality, PROCESS, GCN, village, code, name), sha)
    for locality, village, code, form_file, id_card_file in connection.execute(text(_SQL['don'])):
        key = (locality, config.dossier_code_key(code))
        present = seen[key] | seen.get(record_of.get((locality, form_file)), set())      # hồ sơ cùng mã, hay hồ sơ mã khác mang đúng tệp đơn này
        for sha, suffix in ((form_file, 'GCN'), (id_card_file, 'GT')):
            if sha and sha not in present:
                seen[key].add(sha)
                _add(tree, (locality, PROCESS, FORM, village, code_names.setdefault((key, config.unit_name(village)), code), f'{code} - {suffix}.pdf'), sha)
    for locality, kind, units, path, sha in connection.execute(text(_SQL['quet'])):
        _add(tree, (locality, FIRST_IN, 'Scan GCN-GT' if kind == 'gcn' else 'Scan đơn ĐKĐĐ', units, *path.split('/')), sha)
    whole_folder = {}
    for locality, db_id, session, unit, unit2, name, sha, code, locality_config in connection.execute(text(_SQL['bao_cao'])):
        if db_id not in whole_folder:
            whole_folder[db_id] = whole_commune_folder(code, locality_config)
        _add(tree, (locality, REPORT, *(('Bước 5', village_of(db_id, session, unit, unit2)) if session else (whole_folder[db_id],)), name), sha)
    step1_sessions = _classification_sessions(connection)
    for locality, db_id, path, sha in connection.execute(text(_SQL['dia_ban'])):
        _add(tree, (locality, *_locality_file_place(path.split('/'), step1_sessions.get(db_id, {}), config)), sha)
    return tree


def desired_sheet(connection):
    """Chỗ và tên của các Google Sheet cố định theo CSDL: {'xa': {id địa bàn: tên xã}, 'ten': {(khóa thuộc tính, id địa bàn): (tên đúng,
    {mọi tên máy chủ từng đặt})}} — 'ten' chỉ có Sheet Danh sách phân loại (tên đổi theo số TDP)."""
    from sqlalchemy import text

    from trung_tam import phan_loai_sheet as CLASSIFICATION_SHEET
    locality = dict(tuple(r) for r in connection.execute(text('select id, ten_xa from dia_ban')))
    step1_sessions, name = _classification_sessions(connection), {}
    session = {(d, p) for d, tdp in step1_sessions.items() for p in tdp}
    session |= {(d, p) for d, p in connection.execute(text("select distinct dia_ban_id, split_part(duong, '/', 2) from tep_dia_ban "
                                                      "where duong like 'dot/%/phan_loai/%'"))}
    for d, p in session:
        tdp, base = step1_sessions.get(d, {}), CLASSIFICATION_SHEET.name_of(locality[d])
        name[CLASSIFICATION_SHEET.lock_key(p), d] = (CLASSIFICATION_SHEET.name_of(locality[d], p, tdp), {base, f'{base} — {p}', *(f'{base} — {t}' for t in tdp.values())})
    return {'xa': locality, 'ten': name}


# ------------------------------------------------------------------------------------------------------------ cây trên Drive
def segment_hash(name):
    return hashlib.sha1(name.encode('utf-8'), usedforsecurity=False).hexdigest()  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def _parent(item):
    return (item.get('parents') or (None,))[0]


def folder_segment_hash(item, base):
    """Dấu của tên máy chủ đặt cho thư mục f (người dùng đổi tên thư mục thì dấu không đổi). Thư mục tạo trước 22/11/2026 không có `khuc`:
    thư mục xã có `khoa` (sha1 đường dẫn = sha1 tên xã), thư mục sâu hơn lấy theo tên đang có."""
    p = item.get('properties') or {}
    return p.get('khuc') or (p.get('khoa') if _parent(item) == base else None) or segment_hash(item['name'])


def _find_root(drive):
    """Thư mục gốc {id, name} nhận ra bằng thuộc tính (không theo tên — người dùng đổi tên được), hoặc None."""
    existing = drive.files_list(f"mimeType = '{MIME_FOLDER}' and trashed = false and properties has {{ key='{ATTRIBUTE}' and value='goc' }}",
                       fields='id,name', order_by='createdTime')
    return existing[0] if existing else None


def _folder_meta(name, parent, extra=None):
    return {'name': name, 'mimeType': MIME_FOLDER, 'parents': [parent], 'properties': {ATTRIBUTE: '1', 'khuc': segment_hash(name), **(extra or {})}}


def table_folder(drive, locality_id, locality_name):
    """id thư mục "0. Bảng theo dõi" của địa bàn (chỗ của các Google Sheet cố định); chưa có thì tạo, cả thư mục gốc / xã còn thiếu."""
    with _table_lock:
        existing = drive.files_list(f"mimeType = '{MIME_FOLDER}' and trashed = false and properties has "
                           f"{{ key='{TABLE_LOCK}' and value='{int(locality_id)}' }}", fields='id', order_by='createdTime')
        if existing:
            return existing[0]['id']
        g = _find_root(drive)
        base = parent = g['id'] if g else drive.create(META_ROOT, fields='id')['id']
        for name, extra in ((_segment_name(locality_name), None), (TABLE, {TABLE_LOCK: str(int(locality_id))})):
            children = drive.files_list(f"'{parent}' in parents and mimeType = '{MIME_FOLDER}' and trashed = false and properties has "
                                f"{{ key='{ATTRIBUTE}' and value='1' }}", fields='id,name,parents,properties', order_by='createdTime')
            children = [item for item in children if folder_segment_hash(item, base) == segment_hash(name)]
            parent = children[0]['id'] if children else drive.create(_folder_meta(name, parent, extra), fields='id')['id']
        return parent


def _list_sheets(drive, sheet, movable):
    """[(Sheet, id địa bàn | None, tên mới | None)] mọi Google Sheet token này tạo. Sheet cố định đang nằm ở thư mục cũ / trong cây này
    (duoc_doi: id thư mục) thì dời về Bảng theo dõi của địa bàn; Sheet khác, hay người dùng đã đưa sang thư mục khác thì để yên chỗ đó
    (None) — vẫn kể ra để không bao giờ bỏ thư mục đang chứa một Sheet."""
    from trung_tam import bao_cao_drive as REPORT_DRIVE
    from trung_tam import so_theo_doi_sheet as TRACKING_SHEET
    out = []
    for item in drive.files_list(f"mimeType = '{MIME_SHEET}' and trashed = false", fields='id,name,parents,properties', order_by='createdTime'):
        key, v = next(((key, v) for key, v in (item.get('properties') or {}).items() if v.isdigit() and (
            key in (REPORT_DRIVE.LOCALITY_LOCK, TRACKING_SHEET.LOCALITY_LOCK) or key.startswith('banin_pl_'))), ('', '0'))
        locality_id = int(v) if int(v) in sheet['xa'] else None
        correct_name, server_names = sheet['ten'].get((key, locality_id), (None, ()))
        out.append((item, locality_id if _parent(item) is None or _parent(item) in movable else None, correct_name if item['name'] in server_names and item['name'] != correct_name else None))
    return out


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def _match_folders(base, folders, shortcuts, wanted, needed_folders):
    """Thư mục đang có dùng cho từng thư mục cần có → {đường dẫn: id} (đường dẫn không có trong kết quả = phải tạo).
    la_mong_muon: [(đường dẫn thư mục, tên, id đích)] mọi lối tắt (và Sheet) cần có; loi_tat: [(id thư mục, tên, id đích)] đang có.
    Đi từ gốc theo (thư mục cha, khuc); thư mục còn thiếu thì lấy thư mục chưa dùng đang chứa từ một nửa trở lên là đúng các lối tắt cần có
    (cùng đường dẫn bên trong) — nhờ vậy đổi tên / dời cả nhánh chỉ là một lệnh."""
    folder_hashes = {i: folder_segment_hash(item, base) for i, item in folders.items()}
    existing_children, needed_children = defaultdict(list), defaultdict(list)
    for i, item in folders.items():
        existing_children[_parent(item), folder_hashes[i]].append(i)
    for d in needed_folders:
        needed_children[d[:-1]].append(d)

    by_target, contained_counts = defaultdict(list), Counter()
    for parent, name, target in shortcuts:
        by_target[target, name].append(parent)
        visited = set()
        while parent in folders and parent not in visited:
            visited.add(parent)
            contained_counts[parent] += 1
            parent = _parent(folders[parent])
    votes = Counter()
    for d, name, target in wanted:
        for e in by_target.get((target, name), ()):
            dd = d
            while dd and e in folders:
                votes[dd, e] += 1
                if segment_hash(dd[-1]) != folder_hashes[e]:
                    break
                dd, e = dd[:-1], _parent(folders[e])

    assigned, used = {(): base}, set()

    def descend(d):
        pending = [d]
        while pending:
            p = pending.pop()
            for c in needed_children.get(p, ()):
                i = None if c in assigned else next((i for i in existing_children.get((assigned[p], segment_hash(c[-1])), ()) if i not in used), None)
                if i:
                    assigned[c] = i
                    used.add(i)
                    pending.append(c)

    descend(())
    by_depth = defaultdict(list)
    for (d, e), n in votes.items():
        if n * 2 >= contained_counts[e]:
            by_depth[len(d)].append((-n, d, e))
    for depth in sorted(by_depth):
        for _, d, e in sorted(by_depth[depth]):
            if d not in assigned and e not in used:
                assigned[d] = e
                used.add(e)
                descend(d)
    return assigned


def sync_index(make_drive, store, tree, sheet=None, count=COUNT, thu=False):
    """Đưa thư mục "Bá Nin — Dữ liệu" về đúng `cay` (cay_mong_muon) và các Sheet cố định về chỗ của `sheet` (sheet_mong_muon) → dict số
    liệu. kho: FileStore (id file Drive của từng sha256 qua dấu). thu: chỉ đếm, không ghi gì lên Drive."""
    drive = make_drive()
    target = {path: fid for path, fid in ((d, store.drive_id(sha)) for d, sha in tree.items()) if fid}
    result = {'muc': len(tree), 'chua_len_drive': len(tree) - len(target), 'thu_muc_moi': 0, 'loi_tat_moi': 0, 'thu_muc_doi': 0, 'loi_tat_doi': 0,
          'sheet_doi': 0, 'bo_vao_thung_rac': 0, 'lenh_ghi': 0, 'loi': []}
    if thu:
        result['thu'] = True
    if tree and not target:                         # máy chủ vừa dựng lại chưa danh-dau-lai: đừng bỏ cả cây vào thùng rác
        result['loi'].append('chưa tệp nào có dấu đã lên Drive (dựng lại máy chủ thì chạy danh-dau-lai trước) — không đổi gì')
        return result

    # ---- đang có gì
    g = _find_root(drive)
    base = old_root = g['id'] if g else None
    existing = drive.files_list(f"properties has {{ key='{ATTRIBUTE}' and value='1' }} and trashed = false",
                       fields='id,name,mimeType,parents,properties,shortcutDetails', order_by='createdTime')
    folders = {item['id']: item for item in existing if item.get('mimeType') == MIME_FOLDER}
    shortcuts = {item['id']: item for item in existing if item.get('mimeType') == MIME_SHORTCUT}
    from trung_tam import bao_cao_drive as REPORT_DRIVE
    old_folders = [item['id'] for item in drive.files_list(f"mimeType = '{MIME_FOLDER}' and trashed = false and properties has "
                                            f"{{ key='{REPORT_DRIVE.KEY_FOLDER}' and value='1' }}", fields='id')] if sheet else []
    sheets = _list_sheets(drive, sheet, {base, *folders, *old_folders}) if sheet else []

    # ---- cần có gì, dùng lại thư mục nào
    def sheet_place(locality_id):
        return _segment_name(sheet['xa'][locality_id]), TABLE
    tables = {sheet_place(locality_id): locality_id for _, locality_id, _ in sheets if locality_id is not None}
    needed_folders = {d[:i] for d in target for i in range(1, len(d))} | {d[:i] for d in tables for i in (1, 2)}
    needed_folders = sorted(needed_folders, key=lambda d: (len(d), d))
    actual_parent = {item['id']: _parent(item) for item in (*existing, *(value[0] for value in sheets))}      # thư mục cha lúc này (đổi theo từng lệnh dời đã xong)

    def target_of(item):
        return (item.get('shortcutDetails') or {}).get('targetId')
    assigned = _match_folders(base, folders, [(_parent(item), item['name'], target_of(item)) for item in shortcuts.values()] + [(_parent(item), '', item['id']) for item, _, _ in sheets],
                        [(d[:-1], d[-1], fid) for d, fid in target.items()]
                        + [(sheet_place(locality_id), '', item['id']) for item, locality_id, _ in sheets if locality_id is not None], needed_folders)

    # ---- ghi
    thread_local, count_lock = threading.local(), threading.Lock()

    def write(method, *a, **kw):
        """Một lệnh ghi Drive (thu: không gọi) — mỗi luồng một phiên HTTP."""
        with count_lock:
            result['lenh_ghi'] += 1
        if thu:
            return {'id': object()}
        if not hasattr(thread_local, 'dr'):
            thread_local.dr = make_drive()
        return getattr(thread_local.dr, method)(*a, **kw)

    def move(item, parent, meta):
        """Dời (đổi thư mục cha) và / hoặc đổi tên tại chỗ — giữ ID, quyền, nội dung."""
        old_parents = [p for p in item.get('parents') or () if p != parent]
        write('update', item['id'], meta, add_parents=None if parent in (item.get('parents') or ()) else parent, remove_parents=','.join(old_parents) or None,
            fields='id')
        actual_parent[item['id']] = parent

    def run_jobs(method, jobs):
        """ham trên từng việc, so_luong luồng → các kết quả khác None; lỗi ghi vào kq['loi'], việc khác vẫn chạy."""
        def one(v):
            try:
                return method(v)
            except Exception as e:
                with count_lock:
                    if len(result['loi']) < ERROR_MAXIMUM:
                        result['loi'].append(f'{type(e).__name__}: {e}')
                return None
        with ThreadPoolExecutor(count) as ex:
            return [x for x in ex.map(one, jobs) if x is not None]

    if base is None:
        base = write('create', META_ROOT, fields='id')['id']
    elif g['name'] == OLD_ROOT_NAME:
        write('update', base, {'name': ROOT_NAME}, fields='id')

    folder_ids = {(): base}                          # thư mục: từng tầng một (thư mục cha phải có, đúng chỗ trước)

    def one_folder(d):
        parent, i = folder_ids[d[:-1]], assigned.get(d)
        extra = {TABLE_LOCK: str(tables[d])} if d in tables else {}
        if i is None:
            return d, write('create', _folder_meta(d[-1], parent, extra), fields='id')['id'], 'thu_muc_moi'
        item = folders[i]
        name_differs = folder_segment_hash(item, old_root) != segment_hash(d[-1])
        missing_props = any((item.get('properties') or {}).get(key) != v for key, v in extra.items())
        if actual_parent[i] == parent and not name_differs and not missing_props:
            return d, i, None
        move(item, parent, {**({'name': d[-1]} if name_differs else {}), 'properties': {'khuc': segment_hash(d[-1]), **extra}})
        return d, i, 'thu_muc_doi'

    for depth in sorted({len(d) for d in needed_folders}):
        for d, i, kind in run_jobs(one_folder, [d for d in needed_folders if len(d) == depth and d[:-1] in folder_ids]):
            folder_ids[d] = i
            if kind:
                result[kind] += 1

    # lối tắt: đúng chỗ sẵn → cùng thư mục khác tên → nằm chỗ khác mà không còn cần ở đó (cùng tên trước) → tạo mới
    remaining, jobs, pending = dict(shortcuts), [], list(target.items())
    for pass_no, key in enumerate((lambda c, d, t: (c, d, t), lambda c, d, t: (c, d), lambda c, d, t: (d, t), lambda c, d, t: d)):
        index, next_pending = defaultdict(list), []
        for i, item in remaining.items():
            index[key(_parent(item), target_of(item), item['name'])].append(i)
        for path, fid in pending:
            candidates = index.get(key(assigned.get(path[:-1], path), fid, path[-1]))
            if not candidates:
                next_pending.append((path, fid))
                continue
            item = remaining.pop(candidates.pop(0))
            if pass_no:
                jobs.append((path, fid, item))
        pending = next_pending
    jobs += [(path, fid, None) for path, fid in pending]

    def one_shortcut(v):
        path, fid, item = v
        parent = folder_ids.get(path[:-1])
        if parent is None:                          # thư mục chưa tạo được lượt này
            return None
        if item is not None:
            move(item, parent, {'name': path[-1]} if item['name'] != path[-1] else {})
            return 'loi_tat_doi'
        write('create', {'name': path[-1], 'mimeType': MIME_SHORTCUT, 'parents': [parent], 'shortcutDetails': {'targetId': fid},
                    'properties': {ATTRIBUTE: '1'}}, fields='id')
        return 'loi_tat_moi'

    # Sheet cố định: chỉ đổi thư mục cha / tên — link, quyền, thuộc tính giữ nguyên
    def one_sheet(v):
        item, locality_id, name = v
        parent = actual_parent[item['id']] if locality_id is None else folder_ids.get(sheet_place(locality_id))
        if parent is None or (actual_parent[item['id']] == parent and not name):
            return None
        move(item, parent, {'name': name} if name else {})
        return 'sheet_doi'

    for kind, n in Counter(run_jobs(one_shortcut, jobs) + run_jobs(one_sheet, sheets)).items():
        result[kind] += n

    # bỏ: thư mục / lối tắt không còn cần. Thư mục còn thứ phải giữ bên trong (Sheet, mục chưa dời được) thì để lại.
    keep = set()
    for i in (*assigned.values(), *(i for i in shortcuts if i not in remaining), *(item['id'] for item, _, _ in sheets)):
        while i is not None and i not in keep:
            keep.add(i)
            i = actual_parent.get(i)
    drop_folders = {i for i in folders if i not in keep}
    drop_shortcuts = set(remaining)
    drop = [i for i in (*drop_shortcuts, *drop_folders) if actual_parent[i] not in drop_folders]       # thư mục vào thùng rác là mọi thứ bên trong theo nó

    def one_drop(i):
        write('trash', i)
        return i

    dropped = set(run_jobs(one_drop, sorted(drop)))
    for i in drop_folders | drop_shortcuts:
        key = i
        while key is not None and key not in dropped:
            key = actual_parent[key] if actual_parent[key] in drop_folders else None
        result['bo_vao_thung_rac'] += key is not None
    # thư mục "Bá Nin — báo cáo công việc" cũ để lại cho người dùng tự bỏ: file người dùng tự thả vào đó máy chủ không thấy (drive.file)
    return result
