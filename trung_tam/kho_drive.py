"""Drive giữ bản gốc của kho tệp máy chủ trung tâm; đĩa máy chủ chỉ là bộ đệm (người dùng chốt 16/11/2026 — docs/may-chu-trung-tam.md
mục 5d, docs/quan-tri-may-chu.md mục 3).

  python -m trung_tam.kho_drive dong-bo [--tran-gb N]
  python -m trung_tam.kho_drive danh-dau-lai
  python -m trung_tam.kho_drive muc-luc [--thu]
  python -m trung_tam.kho_drive ban-giao
  python -m trung_tam.kho_drive doi-ten-he-thong [--thu]
  python -m trung_tam.kho_drive don-dau-chet [--liet-ke] [--sao-luu ĐƯỜNG_DẪN] [--xoa --xac-nhan "XOA <số> DAU CHET"]

`ban-giao`: chép báo cáo Bước 5 vừa xuất trên máy chủ (kèm Thông báo, gói hồ sơ GCN / GT) vào thư mục "Bàn giao tự động — <xã>" trên
Drive (trung_tam/ban_giao_drive.py, timer banin-ban-giao 2 phút / lần).

`muc-luc`: dựng / cập nhật thư mục "Bá Nin — Dữ liệu" trên Drive — lối tắt mang tên thật trỏ vào tệp kho (trung_tam/muc_luc_drive.py,
timer banin-muc-luc 15 phút / lần). `--thu`: chỉ in số mục sẽ thêm / dời / bỏ, không ghi gì lên Drive.

`doi-ten-he-thong`: đổi tên TẠI CHỖ (giữ ID, không đụng gì bên trong) thư mục hệ thống — nơi giữ bản gốc kho tệp + bản sao lưu — từ
"Bá Nin — sao lưu máy chủ" thành "Bá Nin — hệ thống (không sửa)". Chỉ chạy tay, một lần. `--thu`: chỉ in thư mục tìm thấy.

`don-dau-chet`: dấu .drive/ trỏ tới tệp Drive không còn (sha không còn trong kho_tep trên Drive, hay id trong dấu lệch id đang có —
sự cố 12/2026, #1078: dấu chết làm dong-bo tưởng tệp đã lên Drive rồi dọn bản trên đĩa). Mặc định chỉ LIỆT KÊ (chạy thử): không xóa,
không ghi gì, không tạo thư mục trên Drive. Chỉ xóa khi có cả `--xoa` và `--xac-nhan "XOA <số dấu chết> DAU CHET"` khớp số vừa liệt kê;
trước khi xóa sao lưu toàn bộ .drive/ thành .tar.gz và kiểm lại bản sao. Không bao giờ đụng tệp dữ liệu trên đĩa hay tệp trên Drive;
dấu không hợp lệ (tên không phải sha256, id rỗng) chỉ báo, không xóa. Chạy tay khi timer banin-kho-drive đang tắt — quy trình đầy đủ
(dry-run → Walter duyệt → xóa → dong-bo tải lại → kiểm → mới bật timer) ở docs/quan-tri-may-chu.md mục Kho tệp.

`danh-dau-lai`: ghi dấu cho mọi tệp kho đang có trên Drive — dựng lại máy chủ từ bản sao lưu (khôi phục CSDL) thì chạy lệnh này thay vì
tải cả kho về: tệp được tải về dần khi có người mở.

Dùng chung đăng nhập Drive của bản sao lưu (tài khoản kho, phạm vi drive.file — trung_tam/trien_khai/dang_nhap_drive.py) và **chung
thư mục** `<thư mục hệ thống>/kho_tep` của nó: tệp kho chỉ có một bản trên Drive, vừa là bản gốc vừa là bản sao lưu. Tên file
Drive = sha256 nội dung. Thư mục hệ thống nhận ra bằng thuộc tính banin_sao_luu, tên gì cũng được (goc_he_thong); có hai thư mục khớp
thì dừng, báo.

`dong-bo` (timer banin-kho-drive, 2 phút / lần, chạy bằng người dùng banin):
  1. tệp trên đĩa chưa có dấu .drive/…: Drive đã có đúng nội dung (sha256Checksum) thì chỉ ghi dấu, chưa có thì tải lên (6 tệp một
     lúc), Drive nhận đúng sha256 mới ghi dấu — tệp có sẵn từ trước (đã lên Drive qua bản sao lưu đêm) không phải tải lại;
  2. dọn việc đã xong (người dùng chốt 18/11/2026): xóa khỏi đĩa tệp đã có dấu mà không thuộc việc còn dở (tep_can_giu: bản quét chưa
     OCR, PDF hồ sơ còn dòng Chưa kiểm, tiếp nhận / đơn chưa chuyển) và không ai mở trong KEEP_RECENT_SECONDS — không chờ tới trần. Không đọc
     được CSDL thì bỏ bước này lượt đó. Có thư mục .ban_sao (máy quản trị kéo bản sao thứ hai — trien_khai/keo_ban_sao.py) thì tệp
     máy quản trị chưa nhận cũng giữ;
  3. bộ đệm vẫn quá trần (TRUNG_TAM_KHO_TEP_TRAN_GB, mặc định 20 GB): xóa tiếp tệp đã có dấu, kể cả việc còn dở, lâu không dùng nhất
     trước (giờ sửa — KhoTep.mo đặt lại mỗi lần đọc), tới khi còn 90 % trần; tệp vừa dùng trong KEEP_RECENT_SECONDS không xóa.
Tệp chưa có dấu không bao giờ bị xóa. Đọc lại tệp đã xóa → KhoTep.mo tải về từ Drive.
In một dòng JSON tóm tắt; tệp nào lỗi (hay Drive không trả lời) thì để lượt sau, vẫn thoát 0 — lỗi kéo dài thì `banin-van-hanh kiem-tra`
báo (tệp chưa lên Drive quá CHAM_GIO giờ).

Bản Rust của `dong-bo` / `muc-luc` (25/11/2026, mặc định tắt): `BANIN_LENH_RUST` có `kho-drive` (scripts/lenh_rust.py) thì main chạy
`banin-may-chu kho-drive <tham số>` — nhị phân cạnh `banin` của BANIN_LENH_RUST_TEP (cùng bộ Rust /opt/banin/rust/current), cùng dòng
in, mã thoát, dấu .drive/ và lệnh ghi Drive; bản Rust nhường (mã 75, trước mọi lần ghi) hay thiếu nhị phân thì bản này chạy cả lượt."""

import argparse
import json
import re
import tarfile
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from trung_tam.kho_tep import THU_MUC_DAU, KhoTep

TEN_GOC = 'Bá Nin — hệ thống (không sửa)'       # = van_hanh.TEN_GOC (test_kho_drive kiểm); trước 22/11/2026 'Bá Nin — sao lưu máy chủ'
VAULT_FOLDER_NAME = 'kho_tep'
CON_HE_THONG = ('csdl', VAULT_FOLDER_NAME)                # hai thư mục con của thư mục hệ thống
INSTALLED_OPS_SCRIPT = Path('/opt/banin/van_hanh/van_hanh.py')       # bản cài riêng của trien_khai/van_hanh.py (cai_van_hanh.sh)
DRIVE_SCOPES = ('https://www.googleapis.com/auth/drive.file',)
SO_LUONG = 6
KEEP_RECENT_SECONDS = 24 * 3600
DEFAULT_CAP_GB = 20.0
KEEP_RATIO = 0.9                                    # dọn tới khi bộ đệm còn 90 % trần (không dọn lắt nhắt mỗi lượt)
CHAM_GIO = 1                                     # van_hanh.kiem báo khi có tệp nằm trên đĩa quá chừng này giờ mà chưa lên Drive


def tao_drive(tep_token):
    """Hàm → DriveRest trên token tài khoản kho (mỗi lần gọi một phiên HTTP riêng — dùng mỗi luồng một cái). Đọc token lúc gọi, không
    lúc dựng app: token đọc không được chỉ làm hỏng việc tải tệp đã bị dọn, không làm API không chạy được. (Lúc máy chủ API khởi động,
    cau_hinh.py thử đọc tệp token và ghi một khối mức ERROR vào nhật ký khi không đọc được — vẫn không dừng.)"""
    def create():
        scripts_dir = str(Path(__file__).resolve().parent.parent / 'scripts')     # kho.drive_rest (mã dùng chung với scripts/kho_dang_nhap.py)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        from kho.drive_rest import DriveRest
        token_info = json.loads(Path(tep_token).read_text(encoding='utf-8'))
        return DriveRest(AuthorizedSession(Credentials.from_authorized_user_info(token_info, DRIVE_SCOPES)))
    return create


def tao_kho(cau_hinh):
    """KhoTep theo cấu hình (None khi chưa đặt TRUNG_TAM_KHO_TEP); có token Drive thì kho tải được bản gốc từ Drive."""
    if not cau_hinh.kho_tep:
        return None
    return KhoTep(cau_hinh.kho_tep, tao_drive(cau_hinh.kho_drive_token) if cau_hinh.kho_drive_token else None)


class LoiThuMucHeThong(Exception):
    """Thư mục hệ thống trên Drive không như mong đợi (hai thư mục khớp, thư mục con bị đổi tên) — dừng, không đoán, không tạo thêm."""


def _create_folder(drive, name, parent_id=None):
    metadata = {'name': name, 'mimeType': 'application/vnd.google-apps.folder', 'properties': {'banin_sao_luu': '1'}}
    if parent_id:
        metadata['parents'] = [parent_id]
    return drive.create(metadata, fields='id')['id']


def goc_he_thong(drive):
    """(thư mục hệ thống {id, name} | None, các thư mục con của nó) — cùng cách tìm với van_hanh.goc_he_thong: thư mục mang thuộc tính
    banin_sao_luu không nằm trong thư mục banin_sao_luu nào khác, tên gì cũng được (tên cũ, tên mới, người dùng tự đổi). Có hai →
    LoiThuMucHeThong: không chọn bừa, không tạo thêm."""
    folders = drive.files_list("mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                       " and properties has { key='banin_sao_luu' and value='1' }", fields='id,name,parents', order_by='createdTime')
    folder_ids = {entry['id'] for entry in folders}
    root = [entry for entry in folders if not folder_ids.intersection(entry.get('parents') or ())]
    if len(root) > 1:
        raise LoiThuMucHeThong('Drive có %d thư mục hệ thống (banin_sao_luu): %s — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, '
                               'bỏ thư mục kia rồi chạy lại' % (len(root), '; '.join(f'"{entry["name"]}" ({entry["id"]})' for entry in root)))
    if not root:
        return None, []
    return root[0], [entry for entry in folders if root[0]['id'] in (entry.get('parents') or ())]


def thu_muc_kho(drive):
    """id thư mục kho_tep trên Drive; chưa có thì tạo. Thư mục con lạ mà không thấy kho_tep (người dùng đổi tên?) → dừng, không tạo."""
    root, children = goc_he_thong(drive)
    vault_folders = [entry for entry in children if entry['name'] == VAULT_FOLDER_NAME]
    if vault_folders:
        return vault_folders[0]['id']
    unknown = [entry['name'] for entry in children if entry['name'] not in CON_HE_THONG]
    if unknown:
        raise LoiThuMucHeThong(f'Không thấy thư mục {VAULT_FOLDER_NAME} trong "{root["name"]}" mà có thư mục lạ {unknown} — đổi lại tên cũ trên Drive; '
                               'không tạo thư mục thứ hai')
    return _create_folder(drive, VAULT_FOLDER_NAME, root['id'] if root else _create_folder(drive, TEN_GOC))


def doi_ten_he_thong(drive, thu=False):
    """Đổi tên tại chỗ thư mục hệ thống thành TEN_GOC → {id, ten_cu, ten_moi, da_doi}. Không có, có hai, hay không chứa kho_tep → dừng."""
    root, children = goc_he_thong(drive)
    if root is None:
        raise LoiThuMucHeThong('Drive chưa có thư mục hệ thống nào.')
    if not any(entry['name'] == VAULT_FOLDER_NAME for entry in children):
        raise LoiThuMucHeThong(f'Thư mục "{root["name"]}" ({root["id"]}) không có thư mục con {VAULT_FOLDER_NAME} — không đổi tên.')
    should_rename = root['name'] != TEN_GOC and not thu
    if should_rename:
        drive.update(root['id'], {'name': TEN_GOC}, fields='id')
    return {'id': root['id'], 'ten_cu': root['name'], 'ten_moi': TEN_GOC, 'da_doi': should_rename}


def tep_tren_dia(kho):
    """{sha256: os.stat_result} của mọi tệp trong kho trên đĩa (<2>/<2>/<sha256>; bỏ thư mục dấu, tên tạm, thư mục tải dở)."""
    files = {}
    if not kho.goc.is_dir():
        return files
    for level1 in os.scandir(kho.goc):
        if not level1.is_dir() or level1.name.startswith('.') or len(level1.name) != 2:
            continue
        for level2 in os.scandir(level1.path):
            if not level2.is_dir() or len(level2.name) != 2:
                continue
            for entry in os.scandir(level2.path):
                if entry.is_file() and len(entry.name) == 64 and entry.name.startswith(level1.name + level2.name):
                    files[entry.name] = entry.stat()
    return files


def chua_len(kho, tren_dia):
    return sorted(sha for sha in tren_dia if not kho.dau(sha).is_file())


def dua_len(kho, tao_dr, pending, in_ra=print, so_luong=SO_LUONG):
    """Đưa các tệp `pending` (sha256, chưa có dấu) lên Drive và ghi dấu → (đã có sẵn trên Drive, vừa tải lên, số byte, [lỗi])."""
    if not pending:
        return 0, 0, 0, []
    drive = tao_dr()
    vault_folder_id = thu_muc_kho(drive)
    on_drive = {}
    for entry in drive.files_list(f"'{vault_folder_id}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if entry.get('sha256Checksum') == entry['name']:
            on_drive.setdefault(entry['name'], entry['id'])
    already_there, to_upload = 0, []
    for sha in pending:
        if sha in on_drive:
            kho.ghi_dau(sha, on_drive[sha])
            already_there += 1
        else:
            to_upload.append(sha)
    thread_local = threading.local()

    def upload_one(sha):
        if not hasattr(thread_local, 'dr'):
            thread_local.dr = tao_dr()
        file_path = kho.duong(sha)
        try:
            entry = thread_local.dr.upload(file_path, {'name': sha, 'parents': [vault_folder_id], 'properties': {'loai': 'kho_tep'}},
                                 mime='application/octet-stream', fields='id,sha256Checksum')
        except FileNotFoundError:
            return 0, None                       # vừa bị xóa (không xảy ra khi chỉ lệnh này dọn) — lượt sau xét lại
        except Exception as error:                   # một tệp lỗi không chặn tệp khác; lượt sau thử lại
            return 0, f'{sha[:12]}…: {error}'
        if entry.get('sha256Checksum') != sha:
            return 0, f'{sha[:12]}…: Drive nhận lệch nội dung (tệp trên đĩa hỏng?)'
        kho.ghi_dau(sha, entry['id'])
        return file_path.stat().st_size, None

    total, errors, uploaded = 0, [], 0
    with ThreadPoolExecutor(so_luong) as executor:
        for size, error_message in executor.map(upload_one, to_upload):
            total += size
            if error_message:
                errors.append(error_message)
            else:
                uploaded += 1
            if uploaded and uploaded % 200 == 0:
                in_ra(f'kho Drive: {uploaded}/{len(to_upload)} tệp, {total / 1e6:.0f} MB')
    return already_there, uploaded, total, errors


def don_bo_dem(kho, tren_dia, tran_byte, giu_gan_giay=KEEP_RECENT_SECONDS, bay_gio=None):
    """Bộ đệm quá trần → xóa tệp đã có dấu, lâu không dùng nhất trước, tới khi còn KEEP_RATIO × trần → (số tệp xóa, số byte xóa, tổng còn)."""
    total = sum(st.st_size for st in tren_dia.values())
    if tran_byte <= 0 or total <= tran_byte:
        return 0, 0, total
    bay_gio = time.time() if bay_gio is None else bay_gio
    target = tran_byte * KEEP_RATIO
    count, deleted_bytes = 0, 0
    for sha, st in sorted(tren_dia.items(), key=lambda x: x[1].st_mtime):
        if total <= target:
            break
        if bay_gio - st.st_mtime < giu_gan_giay or not kho.dau(sha).is_file():
            continue
        try:
            kho.duong(sha).unlink()
        except FileNotFoundError:
            continue
        total -= st.st_size
        count += 1
        deleted_bytes += st.st_size
    return count, deleted_bytes, total


def tep_can_giu(ket_noi):
    """{sha256} tệp của việc còn dở — luôn giữ trên đĩa máy chủ để mở nhanh (người dùng chốt 18/11/2026):
    - bản quét GCN chưa OCR: thư mục đầu của đường dẫn (<Mã>/…) chưa thành hồ sơ của phiên OCR nào cùng địa bàn; bản quét đơn (ddk) giữ
      hết — tên thư mục đơn không phải mã hồ sơ, không biết đơn nào đã OCR;
    - PDF của hồ sơ OCR còn dòng "Chưa kiểm" trong bảng rà soát, hay chưa có dòng nào;
    - ảnh hồ sơ tiếp nhận chưa chuyển (mọi trạng thái trừ da_chuyen, huy); tệp của đơn đã lưu chưa chuyển; ảnh của đơn đang mở.
    Tệp còn ở một chỗ cần giữ thì giữ (một nội dung có thể vừa là bản quét vừa là PDF hồ sơ)."""
    from sqlalchemy import text
    return {row[0] for row in ket_noi.execute(text(_KEEP_SQL))}


_KEEP_SQL = """
select t.sha256 from tep t where t.id in (
  select q.tep_id from ho_so_quet q
   where q.loai <> 'gcn' or not exists (
     select 1 from ho_so h join phien_ocr p on p.id = h.phien_ocr_id
      where p.dia_ban_id = q.dia_ban_id and h.ma = split_part(q.duong, '/', 1))
  union
  select x.tep_id from ho_so_tep x join ho_so h on h.id = x.ho_so_id
   where exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma and r.trang_thai = 'Chưa kiểm')
      or not exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma)
  union
  select g.tep_id from tn_trang g join tn_ho_so s on s.id = g.ho_so_id where s.trang_thai not in ('da_chuyen', 'huy')
  union
  select unnest(array[d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.chu_ky_cho_tep_id])
    from don_dkdd d where d.trang_thai = 'da_luu'
  union
  select (a.value ->> 'tep_id')::bigint from don_mo m, jsonb_each(m.anh) a
   where m.dong_luc is null and jsonb_typeof(a.value) = 'object' and a.value ? 'tep_id'
)
"""


def don_da_xong(kho, tren_dia, giu, giu_gan_giay=KEEP_RECENT_SECONDS, bay_gio=None):
    """Xóa khỏi đĩa tệp đã lên Drive mà không thuộc việc còn dở (`giu` — tep_can_giu) và không ai mở trong `giu_gan_giay` →
    (số tệp xóa, số byte xóa, {sha256: stat} còn lại). Không phụ thuộc trần: hồ sơ đã kiểm xong rời đĩa ngay khi hết hạn giữ gần.
    Máy quản trị đã kéo bản sao thứ hai (thư mục .ban_sao — KT-7): tệp máy quản trị chưa nhận cũng giữ, tới lượt kéo đêm sau."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    awaiting_pull = kho.giu_cho_ban_sao()
    remaining, count, deleted_bytes = {}, 0, 0
    for sha, st in tren_dia.items():
        if (sha in giu or bay_gio - st.st_mtime < giu_gan_giay or not kho.dau(sha).is_file()
                or (awaiting_pull and not kho.da_keo(sha))):
            remaining[sha] = st
            continue
        try:
            kho.duong(sha).unlink()
        except FileNotFoundError:
            continue
        count += 1
        deleted_bytes += st.st_size
    return count, deleted_bytes, remaining


def dong_bo(kho, tao_dr, tran_byte, giu=None, in_ra=print):
    """giu: {sha256} của việc còn dở (tep_can_giu) — có thì dọn mọi tệp đã xong trước, rồi mới xét trần; None (không đọc được CSDL) thì
    chỉ dọn theo trần như trước."""
    started_at = time.monotonic()
    tren_dia = tep_tren_dia(kho)
    pending = chua_len(kho, tren_dia)
    already_there, uploaded_count, uploaded_bytes, errors = dua_len(kho, tao_dr, pending, in_ra)
    tren_dia = tep_tren_dia(kho)
    deleted_done, deleted_done_bytes = 0, 0
    if giu is not None:
        deleted_done, deleted_done_bytes, tren_dia = don_da_xong(kho, tren_dia, giu)
    deleted_over_cap, deleted_over_cap_bytes, remaining = don_bo_dem(kho, tren_dia, tran_byte)
    result = {'tren_dia': len(tren_dia) - deleted_over_cap, 'byte_tren_dia': remaining, 'chua_len': len(pending), 'co_san_tren_drive': already_there, 'tai_len': uploaded_count,
          'byte_tai_len': uploaded_bytes, 'can_giu': None if giu is None else len(giu.intersection(tren_dia)),
          'xoa_da_xong': deleted_done, 'byte_xoa_da_xong': deleted_done_bytes, 'xoa_khoi_dia': deleted_over_cap, 'byte_xoa': deleted_over_cap_bytes, 'loi': errors,
          'giay': round(time.monotonic() - started_at, 1)}
    return result


_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')


def dau_tren_dia(kho):
    """({sha256: id Drive ghi trong dấu}, [đường dẫn dấu không hợp lệ]) — quét .drive/<2>/<2>/<sha256>. Dấu không hợp lệ: tên không
    phải sha256 đúng tiền tố thư mục, hay nội dung (id) rỗng / không đọc được; chỉ báo, không bao giờ tự xóa."""
    root = kho.goc / THU_MUC_DAU
    markers, invalid = {}, []
    if not root.is_dir():
        return markers, invalid
    for level1 in sorted(os.scandir(root), key=lambda entry: entry.name):
        if not level1.is_dir():
            invalid.append(level1.path)
            continue
        for level2 in sorted(os.scandir(level1.path), key=lambda entry: entry.name):
            if not level2.is_dir():
                invalid.append(level2.path)
                continue
            for entry in sorted(os.scandir(level2.path), key=lambda entry: entry.name):
                if not entry.is_file() or not _SHA256_RE.match(entry.name) or not entry.name.startswith(level1.name + level2.name):
                    invalid.append(entry.path)
                    continue
                try:
                    drive_id = Path(entry.path).read_text(encoding='ascii').strip()
                except (OSError, UnicodeDecodeError):
                    drive_id = ''
                if drive_id:
                    markers[entry.name] = drive_id
                else:
                    invalid.append(entry.path)
    return markers, invalid


def _vault_folder_read_only(drive):
    """id thư mục kho_tep trên Drive, CHỈ ĐỌC: chưa có thư mục hệ thống / kho_tep thì dừng báo — không tạo (khác thu_muc_kho).
    don-dau-chet dựa vào liệt kê này để kết luận dấu chết; tạo thư mục trống rồi kết luận mọi dấu đều chết là xóa nhầm."""
    root, children = goc_he_thong(drive)
    if root is None:
        raise LoiThuMucHeThong('Drive chưa có thư mục hệ thống nào — không kết luận được dấu chết; dừng, không xóa gì.')
    vault_folders = [entry for entry in children if entry['name'] == VAULT_FOLDER_NAME]
    if not vault_folders:
        raise LoiThuMucHeThong(f'Thư mục hệ thống "{root["name"]}" không có thư mục con {VAULT_FOLDER_NAME} — không kết luận được dấu chết; '
                               'dừng, không xóa gì, không tạo thư mục.')
    return vault_folders[0]['id']


def _backup_markers(kho, target, marker_count):
    """Nén toàn bộ .drive/ thành .tar.gz ở `target` (chưa tồn tại) rồi mở lại đếm tệp dấu trong bản sao; lệch → xóa bản sao dở, dừng.
    Ghi qua tệp tạm cùng thư mục rồi đổi tên, để bản sao dở không trông như bản sao xong."""
    target = Path(target)
    if target.exists():
        raise LoiThuMucHeThong(f'Đường dẫn sao lưu {target} đã tồn tại — không ghi đè; chọn đường dẫn khác.')
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = target.with_name(target.name + '.tam')
    try:
        with tarfile.open(temp_path, 'w:gz') as archive:
            archive.add(kho.goc / THU_MUC_DAU, arcname=THU_MUC_DAU)
        with tarfile.open(temp_path, 'r:gz') as archive:
            in_backup = sum(1 for member in archive.getmembers() if member.isfile())
        if in_backup < marker_count:
            raise LoiThuMucHeThong(f'Bản sao .drive/ chỉ có {in_backup} tệp, ít hơn {marker_count} dấu hợp lệ — dừng, không xóa gì.')
        os.replace(temp_path, target)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    return target


def don_dau_chet(kho, tao_dr, xoa=False, xac_nhan='', sao_luu=None, bay_gio=None):
    """Liệt kê (mặc định) hay xóa dấu .drive/ chết: sha không còn trong kho_tep trên Drive (tên = sha256 = sha256Checksum), hay id
    trong dấu lệch id của tệp đang có trên Drive (mở tệp theo id cũ sẽ hỏng; xóa dấu để dong-bo ghi lại / tải lại).

    Chỉ xóa khi xoa=True VÀ xac_nhan == 'XOA <số dấu chết> DAU CHET' đúng số của lượt liệt kê này; trước khi xóa sao lưu toàn bộ
    .drive/ (sao_luu, mặc định <gốc kho>/.drive-sao-luu-<ngày giờ>.tar.gz) và kiểm bản sao. Liệt kê Drive rỗng mà vẫn có dấu →
    dừng (nghi sai tài khoản / thư mục / phạm vi token) thay vì kết luận mọi dấu đều chết. Không đụng tệp dữ liệu, không ghi Drive.
    Trả dict tóm tắt kèm danh_sach_dau_chet (sha, xếp thứ tự) và cau_xac_nhan cần gõ nếu muốn xóa."""
    drive = tao_dr()
    vault_folder_id = _vault_folder_read_only(drive)
    on_drive = {}
    for entry in drive.files_list(f"'{vault_folder_id}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if entry.get('sha256Checksum') == entry['name'] and _SHA256_RE.match(entry['name'] or ''):
            on_drive.setdefault(entry['name'], entry['id'])
    markers, invalid = dau_tren_dia(kho)
    if markers and not on_drive:
        raise LoiThuMucHeThong(f'Thư mục {VAULT_FOLDER_NAME} trên Drive liệt kê được 0 tệp mà đĩa có {len(markers)} dấu — nghi sai tài khoản / '
                               'thư mục / phạm vi token; dừng, không xóa gì.')
    dead = sorted(sha for sha, marker_id in markers.items() if on_drive.get(sha) != marker_id)
    mismatched_ids = [sha for sha in dead if sha in on_drive]
    tren_dia = tep_tren_dia(kho)
    result = {'che_do': 'xoa' if xoa else 'thu', 'tong_dau': len(markers), 'dau_khong_hop_le': len(invalid),
          'tep_tren_drive': len(on_drive), 'dau_song': len(markers) - len(dead), 'dau_chet': len(dead),
          'dau_chet_lech_id': len(mismatched_ids),
          'dau_chet_con_tep_tren_dia': sum(1 for sha in dead if sha in tren_dia),
          'dau_chet_chi_con_dau': sum(1 for sha in dead if sha not in tren_dia),
          'danh_sach_dau_chet': dead, 'cau_xac_nhan': f'XOA {len(dead)} DAU CHET',
          'sao_luu': None, 'da_xoa': 0}
    if not xoa:
        if sao_luu:                                     # chạy thử vẫn sao lưu được khi chỉ rõ đường dẫn; mặc định không ghi gì
            result['sao_luu'] = str(_backup_markers(kho, sao_luu, len(markers)))
        return result
    if xac_nhan != result['cau_xac_nhan']:
        raise LoiThuMucHeThong(f'Chưa xóa gì: --xac-nhan phải đúng "{result["cau_xac_nhan"]}" (số dấu chết của lượt này); '
                               'chạy không --xoa trước để liệt kê rồi mới quyết.')
    if not dead:
        return result
    if sao_luu is None:
        timestamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(bay_gio))
        sao_luu = kho.goc / f'{THU_MUC_DAU}-sao-luu-{timestamp}.tar.gz'
    result['sao_luu'] = str(_backup_markers(kho, sao_luu, len(markers)))
    for sha in dead:
        # quét lại từng dấu ngay trước khi xóa: dấu vừa được ghi lại (id đổi) từ lúc liệt kê thì để yên, lượt sau xét lại
        if kho.id_drive(sha) != markers[sha]:
            continue
        try:
            kho.dau(sha).unlink()
            result['da_xoa'] += 1
        except FileNotFoundError:
            pass
    return result



def danh_dau_lai(kho, tao_dr):
    """Ghi dấu cho mọi tệp kho có trên Drive (tên = sha256 = sha256Checksum) → (số tệp trên Drive, số dấu mới ghi)."""
    drive = tao_dr()
    vault_folder_id = thu_muc_kho(drive)
    total, new_markers = 0, 0
    for entry in drive.files_list(f"'{vault_folder_id}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if entry.get('sha256Checksum') != entry['name']:
            continue
        total += 1
        if kho.id_drive(entry['name']) is None:
            kho.ghi_dau(entry['name'], entry['id'])
            new_markers += 1
    return total, new_markers


def chay_rust(argv, lenh='kho-drive'):
    """BANIN_LENH_RUST có `lenh` (kho-drive; drive-sheet — lượt nền Sheet sổ theo dõi / phân loại) và có nhị phân: chạy
    `banin-may-chu kho-drive <argv>` → mã thoát; None khi tắt, thiếu nhị phân, không chạy được hay bản Rust nhường (lenh_rust.CODE_YIELD)
    — bản Python chạy cả lượt."""
    scripts_dir = str(Path(__file__).resolve().parent.parent / 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import logging
    import subprocess

    import lenh_rust
    binary_path = lenh_rust.second_part(lenh)
    if not binary_path:
        return None
    server_binary = Path(binary_path).with_name('banin-may-chu' + ('.exe' if os.name == 'nt' else ''))
    if not server_binary.is_file():
        logging.getLogger('lenh_rust').warning('BANIN_LENH_RUST bật %s nhưng không có %s — chạy bản Python', lenh, server_binary)
        return None
    try:
        exit_code = subprocess.run([str(server_binary), 'kho-drive', *argv]).returncode
    except OSError as error:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', server_binary, type(error).__name__)
        return None
    return None if exit_code == lenh_rust.CODE_YIELD else exit_code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] in (['dong-bo'], ['muc-luc']) and (exit_code := chay_rust(argv)) is not None:
        return exit_code
    parser = argparse.ArgumentParser(prog='python -m trung_tam.kho_drive', description='Kho tệp: bản gốc trên Drive, đĩa là bộ đệm')
    subparsers = parser.add_subparsers(dest='lenh', required=True)
    sync_cmd = subparsers.add_parser('dong-bo', help='đưa tệp mới lên Drive, dọn tệp của việc đã xong, dọn bộ đệm quá trần')
    sync_cmd.add_argument('--tran-gb', type=float, help=f'trần bộ đệm (GB) — mặc định TRUNG_TAM_KHO_TEP_TRAN_GB, {DEFAULT_CAP_GB:g}')
    subparsers.add_parser('danh-dau-lai', help='ghi dấu cho mọi tệp kho đang có trên Drive (sau khi dựng lại máy chủ)')
    index_cmd = subparsers.add_parser('muc-luc', help='dựng / cập nhật thư mục "Bá Nin — Dữ liệu" (lối tắt tên thật) trên Drive')
    index_cmd.add_argument('--thu', action='store_true', help='chỉ in số mục sẽ thêm / dời / bỏ, không ghi gì lên Drive')
    subparsers.add_parser('ban-giao', help='chép báo cáo Bước 5 vừa xuất vào thư mục "Bàn giao tự động — <xã>" trên Drive')
    rename_cmd = subparsers.add_parser('doi-ten-he-thong', help=f'đổi tên thư mục hệ thống trên Drive thành "{TEN_GOC}" (chạy tay, một lần)')
    rename_cmd.add_argument('--thu', action='store_true', help='chỉ in thư mục hệ thống tìm thấy, không đổi tên')
    dead_cmd = subparsers.add_parser('don-dau-chet', help='liệt kê dấu .drive/ chết (mặc định chỉ liệt kê); xóa chỉ khi --xoa kèm --xac-nhan đúng số')
    dead_cmd.add_argument('--liet-ke', action='store_true', help='in kèm danh sách đầy đủ sha của dấu chết (mặc định chỉ in 20 sha đầu)')
    dead_cmd.add_argument('--sao-luu', metavar='ĐƯỜNG_DẪN', help='đường dẫn .tar.gz sao lưu toàn bộ .drive/ (xóa thật: bắt buộc có bản sao, '
                                                          'không chỉ định thì đặt cạnh gốc kho; chạy thử: chỉ sao lưu khi có cờ này)')
    dead_cmd.add_argument('--xoa', action='store_true', help='xóa thật dấu chết sau khi sao lưu .drive/ — phải kèm --xac-nhan')
    dead_cmd.add_argument('--xac-nhan', default='', metavar='"XOA <số> DAU CHET"',
                   help='câu xác nhận đúng số dấu chết của lượt liệt kê, vd "XOA 19499 DAU CHET"')
    args = parser.parse_args(argv)
    from trung_tam.cau_hinh import CauHinh
    config = CauHinh.tu_moi_truong()
    if not config.kho_tep:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_TEP.')
    if not config.kho_drive_token:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_DRIVE_TOKEN (token Drive của tài khoản kho) — kho tệp chỉ ở trên đĩa.')
    kho = KhoTep(config.kho_tep)
    tao_dr = tao_drive(config.kho_drive_token)
    if args.lenh == 'don-dau-chet':
        try:
            result = don_dau_chet(kho, tao_dr, xoa=args.xoa, xac_nhan=args.xac_nhan, sao_luu=args.sao_luu)
        except LoiThuMucHeThong as error:
            raise SystemExit(str(error)) from None
        if not args.liet_ke:
            result['danh_sach_dau_chet'] = result['danh_sach_dau_chet'][:20]
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    if args.lenh == 'danh-dau-lai':
        total, new_markers = danh_dau_lai(kho, tao_dr)
        print(json.dumps({'tren_drive': total, 'dau_moi': new_markers}, ensure_ascii=False), flush=True)
        return 0
    if args.lenh == 'doi-ten-he-thong':
        if not args.thu and INSTALLED_OPS_SCRIPT.is_file() and TEN_GOC not in INSTALLED_OPS_SCRIPT.read_text(encoding='utf-8'):
            raise SystemExit(f'{INSTALLED_OPS_SCRIPT} là bản cũ: chỉ tìm thư mục theo tên cũ, đổi tên bây giờ thì lượt sao lưu kế tiếp tạo thư mục '
                             'thứ hai. Chạy cai_van_hanh.sh của bản đang chạy rồi đổi tên.')
        try:
            result = doi_ten_he_thong(tao_dr(), args.thu)
        except LoiThuMucHeThong as error:
            raise SystemExit(str(error)) from None
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    if args.lenh == 'muc-luc':
        from trung_tam import muc_luc_drive as INDEX
        from trung_tam.csdl import tao_engine
        engine = tao_engine(config.db_url)
        try:
            with engine.connect() as connection:
                tree, sheet_tree = INDEX.cay_mong_muon(connection), INDEX.sheet_mong_muon(connection)
        finally:
            engine.dispose()
        try:
            result = INDEX.dong_bo_muc_luc(tao_dr, kho, tree, sheet_tree, thu=args.thu)
        except Exception as error:                   # Drive không trả lời: lượt sau làm lại
            result = {'loi': [f'{type(error).__name__}: {error}']}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    if args.lenh == 'ban-giao':
        from trung_tam import ban_giao_drive as HANDOVER
        from trung_tam.csdl import tao_engine, tao_nha_may
        engine = tao_engine(config.db_url)
        try:
            result = HANDOVER.dong_bo(tao_nha_may(engine), tao_dr, KhoTep(config.kho_tep, tao_dr), in_ra=lambda s: print(s, flush=True))
        except Exception as error:                   # CSDL không trả lời…: lượt sau làm lại
            result = {'loi': [f'{type(error).__name__}: {error}']}
        finally:
            engine.dispose()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    cap_bytes = (args.tran_gb if args.tran_gb is not None else config.kho_tep_tran_gb) * 1e9
    giu, db_errors = None, []
    try:
        from trung_tam.csdl import tao_engine
        engine = tao_engine(config.db_url)
        try:
            with engine.connect() as connection:
                giu = tep_can_giu(connection)
        finally:
            engine.dispose()
    except Exception as error:                       # CSDL không trả lời: lượt này chỉ dọn theo trần (không bao giờ xóa nhầm việc còn dở)
        db_errors = [f'CSDL: {type(error).__name__}: {error}']
    try:
        result = dong_bo(kho, tao_dr, cap_bytes, giu, in_ra=lambda s: print(s, flush=True))
        result['loi'] = db_errors + result['loi']
    except Exception as error:                       # Drive không trả lời…: lượt sau thử lại, kiem-tra báo nếu kéo dài
        result = {'loi': db_errors + [f'{type(error).__name__}: {error}']}
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
