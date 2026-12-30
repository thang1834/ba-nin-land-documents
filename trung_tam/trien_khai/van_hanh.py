"""Vận hành máy chủ trung tâm thật: sao lưu ra Drive, khôi phục, tự kiểm và báo (docs/quan-tri-may-chu.md).

Chạy TRÊN MÁY CHỦ bằng root qua lệnh `sudo banin-van-hanh <lệnh>` (cai_van_hanh.sh chép file này vào /opt/banin/van_hanh/ và tạo lệnh
đó; chạy bằng /opt/banin/venv, mượn kho.drive_rest của bản mã đang chạy ở /opt/banin/app/scripts):

  sao-luu                       pg_dump CSDL + gói cấu hình, cả hai mã hóa bằng khóa ở máy chủ (thiếu khóa thì dừng, không tải bản
                                thô) → Drive (mỗi giờ một lần), kho tệp (PDF theo sha256) chỉ tải phần Drive chưa có; Drive giữ MỌI
                                bản (người dùng chốt 29/11/2026 — BM-13: "trên drive thì giữ alll"; trước đó bản cũ hơn 30 ngày vào
                                thùng rác Drive)
  khoi-phuc …                   bản mã hóa (.dump.enc) giải mã bằng khóa của máy chủ vào thư mục tạm rồi mới pg_restore (sai khóa /
                                tệp bị sửa thì dừng, không khôi phục nửa vời); bản thô cũ (.dump) khôi phục như trước, không cần khóa
  khoi-phuc --liet-ke           các bản CSDL trên Drive
  khoi-phuc --csdl <tên> [--ban <tên file>] [--kho-tep <thư mục>]
                                tải một bản (mặc định mới nhất — nhỏ chưa tới một nửa bản lớn nhất thì dừng, bắt chọn --ban: có thể là
                                bản của CSDL trống) vào CSDL MỚI <tên> (đã có thì dừng; tên chỉ gồm chữ ASCII, số, _ — tên khác thì dừng
                                trước khi tải); --kho-tep: tải mọi tệp còn thiếu của kho vào thư mục đó (kiểm sha256 từng tệp)
  khoi-phuc --nguon <thư mục> [--liet-ke | --csdl … | --kho-tep …]
                                như trên nhưng lấy từ bản sao thứ hai của máy quản trị (keo_ban_sao.py: csdl/*.dump.enc, kho_tep/) đã chép
                                lên máy chủ — không cần Drive
  ban-sao liet-ke|csdl|tai|xac-nhan
                                kênh của keo_ban_sao.py (máy quản trị, qua ssh): danh sách tệp kho, một bản pg_dump đã mã hóa,
                                luồng tar các tệp xin (sha256 ở stdin), ghi dấu .ban_sao/ cho tệp máy quản trị đã nhận đúng sha256
  khoa tao | van-tay            khóa mã hóa bản dump CSDL + gói cấu hình (TEP_KHOA, root 600 — SAO_LUU_KHOA trong van_hanh.env đổi đường
                                dẫn): tao sinh khi chưa có (không ghi đè; cai_van_hanh.sh gọi), cả hai in dấu vân tay — không in khóa
  khoa giai-ma <vào> <ra>       giải mã một bản .enc (gói cấu hình tải từ Drive…) ra tệp mới quyền 600
  khoi-phuc --thu               thử khôi phục: bản mới nhất vào CSDL tạm, so số dòng từng bảng với CSDL đang chạy, tải thử --mau tệp
                                kho rồi kiểm sha256, xóa CSDL tạm — chạy hằng tuần theo lịch; hỏng giữa chừng (sai / thiếu khóa…)
                                cũng ghi thu_khoi_phuc.json "dat": false và báo ntfy
  kiem-tra                      dịch vụ (cả cửa Rust khi đã bật), việc chờ quá VIEC_CHO_PHUT phút mà không máy nhận được nào đang làm
                                (việc nhắm máy: tính đúng máy đó) / việc hết hạn thuê, API trong máy và qua
                                HTTPS, chứng thư, đĩa, tuổi bản sao lưu, lần thử khôi phục gần nhất (đạt, không quá 8 ngày), khóa mã
                                hóa (có, đúng SAO_LUU_VAN_TAY), tệp kho chưa lên Drive, token Drive
                                (gọi thử, tối đa 15 phút một lần), số đo của banin-api (TEP_SO_DO khi đã bật: 5xx / 503 của cổng
                                phiên CSDL từ lần kiểm trước quá SO_DO_5XX / SO_DO_TU_CHOI, bảng tuyến chậm nhất gửi đầu mỗi tuần); báo ntfy khi có chuyện / khi hết chuyện, nhắc lại mỗi NHAC_LAI_GIO; token cấp
                                từ 5 ngày thì nhắc mỗi ngày; gọi Healthchecks (HC_URL) để biết khi cả máy chết — 5 phút / lần
  tuyen-cham                    bảng 10 tuyến chậm nhất tuần trước / tuần này — số đo banin-api ghi ra TEP_SO_DO
                                (TRUNG_TAM_SO_DO_TEP), kiem-tra gom theo tuần (thứ Hai giờ Việt Nam) và gửi ntfy đầu mỗi tuần
  dang-chay                     việc đang làm trong hàng đợi + số kết nối đang mở vào API (xem trước khi đưa bản lên / khởi động lại);
                                mã thoát 2 khi còn việc đang làm
  bao-thu                       gửi một tin thử qua ntfy
  rust trang-thai               phần Rust: bản đang dùng / bản trước, công tắc từng phần, cửa
  rust bat <phần> [giá trị]     bật một phần (phu | lenh | loi | don | cua): chạy thử phần đó, ghi /etc/banin/rust.env, khởi động
                                lại đúng dịch vụ; cua: chạy banin-cua (8602) rồi trỏ Caddy vào (Caddy tự về Python khi cửa chết)
  rust tat <phần>               tắt một phần (cua: trả Caddy về Python trước, rồi dừng banin-cua)
  rust kiem [--thu-muc …]       chạy thử nhị phân của bản đang dùng (hay thư mục đó): sha256, banin --help / buoc-0 --help,
                                thu_rust.py, nạp module bằng Python của máy + ca.py so, cửa ở cổng trống
  rust lui                      đổi về bản Rust trước (/opt/banin/rust/truoc)
  rust cai <thư mục> [--sha256] cap_nhat.sh gọi: kiểm, chạy thử rồi mới đổi /opt/banin/rust/hien_tai
  rust chuan-bi                 cap_nhat.sh gọi: rust.env (đường dẫn trỏ hien_tai, công tắc giữ nguyên), chuyển bố cục cũ

Cấu hình /etc/banin/van_hanh.env (root, 600): TEN_MIEN, NTFY_URL, HC_URL, SAO_LUU_KHOA (đường dẫn tệp khóa, mặc định
/etc/banin/sao_luu_khoa), SAO_LUU_VAN_TAY (dấu vân tay khóa đã cất bản sao ở máy quản trị — kiem-tra so; có mà tệp khóa mất thì
khoa tao không sinh khóa mới), NHAC_TOKEN_DRIVE (0: thôi nhắc token Drive đã cấp lâu — app OAuth đã In production), SO_DO_5XX / SO_DO_TU_CHOI (ngưỡng
số đo của kiem-tra, mặc định 5 / 1; 0 = không báo). Token Drive
(tài khoản kho, phạm vi drive.file — chỉ thấy file chính nó tạo) ở /etc/banin/sao_luu_drive.json, ghi bằng dang_nhap_drive.py từ
máy quản trị. Trạng thái ở /var/lib/banin-van-hanh/."""

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ENV_FILE = Path('/etc/banin/van_hanh.env')
TOKEN_FILE = Path('/etc/banin/sao_luu_drive.json')
TT_FOLDER = Path('/var/lib/banin-van-hanh')
FILE_STORE = Path('/var/lib/banin/kho_tep')
METRICS_FILE = Path('/var/lib/banin/so_do.json')     # ảnh số đo banin-api ghi khi TRUNG_TAM_SO_DO_TEP trỏ vào đây (trung_tam/quan_sat.py)
METRICS_THRESHOLD = {'SO_DO_5XX': 5, 'SO_DO_TU_CHOI': 1}   # mặc định ngưỡng của kiem-tra (van_hanh.env đặt khác; 0 = không báo)
WEEKLY_ROUTE_COUNT = 10
SLOW_QUERY_MESSAGE = 'Truy vấn SQL chậm nhất: GET /api/v1/quan-tri/truy-van-cham (cần pg_stat_statements — docs/quan-tri-may-chu.md mục 4).'
DB = 'banin'
TEST_DB = 'banin_khoi_phuc_thu'
SCRIPTS_CODE = Path('/opt/banin/app/scripts')
SCOPE = ('https://www.googleapis.com/auth/drive.file',)
ROOT_NAME = 'Bá Nin — hệ thống (không sửa)'          # = trung_tam.kho_drive.TEN_GOC; trước 22/11/2026 'Bá Nin — sao lưu máy chủ'
SYSTEM_CHILD = ('csdl', 'kho_tep')
SERVICE = ('banin-api', 'banin-tho', 'caddy')
# Thứ trong gói cấu hình mỗi lần sao lưu (không có token / khóa nào: van_hanh.env, sao_luu_drive.json, tệp khóa mã hóa không đi theo)
SYSTEM_PACKAGE = ('/etc/banin/trung_tam.env', '/etc/banin/rust.env', '/etc/banin/cua_tuyen.txt', '/etc/caddy/Caddyfile', '/opt/banin/app/BAN',
                '/var/lib/banin/ban_app')
DISK_THRESHOLD = (85, 95)              # % dùng: cảnh báo / nguy
BACKUP_AGE_HOURS = 3               # bản CSDL mới nhất cũ hơn chừng này giờ → báo (sao lưu mỗi giờ — người dùng chốt 18/11/2026)
CERTIFICATE_DATE = 14                # Caddy tự gia hạn khi còn 30 ngày; còn dưới 14 ngày nghĩa là gia hạn đang hỏng
REMIND_AGAIN_HOURS = 6
UPLOAD_COUNT = 6               # tệp kho tải lên Drive cùng lúc
SHA_PATTERN = re.compile(r'^[0-9a-f]{64}$')
TT_ENV_FILE = Path('/etc/banin/trung_tam.env')
STAMP_FOLDER = '.drive'             # = trung_tam.kho_tep.THU_MUC_DAU: dấu "tệp kho đã lên Drive" khi Drive giữ bản gốc
BACKUP_FOLDER = '.ban_sao'       # = trung_tam.kho_tep.THU_MUC_BAN_SAO: dấu "máy quản trị đã kéo tệp này" (ban-sao xac-nhan)
LAST_RECEIVED_FILE = 'lan_nhan'          # .ban_sao/lan_nhan: giờ sửa = lần máy quản trị kéo xong gần nhất (ban-sao xac-nhan)
BACKUP_AGE_DAYS = 3              # có .ban_sao/ mà máy quản trị chưa kéo xong chừng này ngày → kiem-tra báo
RESTORE_TEST_AGE_DAYS = 8        # lần thử khôi phục (Chủ nhật hằng tuần) gần nhất cũ hơn chừng này ngày → kiem-tra báo
DRIVE_TOUCH_HOURS = 1                 # = trung_tam.kho_drive.CHAM_GIO
DRIVE_TRY_SECONDS = 15 * 60           # gọi thử Drive bằng token tối đa 15 phút một lần (kiem-tra chạy 5 phút / lần)
DRIVE_TRY_REPEAT = 2                  # lỗi không phải do token (mạng, Google bận): hỏng chừng này lượt gọi thử liền mới báo
JOB_WAIT_MINUTES = 60                 # việc chờ quá chừng này phút chưa máy nào nhận → kiem-tra báo (docs/ke-hoach-cai-thien.md PC-1)
# Việc chờ quá VIEC_CHO_PHUT phút chỉ tính khi không máy nào nhận được nó đang làm việc (một việc `dang_lam` còn hạn thuê): việc thường —
# bất cứ máy nào; việc nhắm máy (tham_so.may_tho = id thiết bị) — đúng máy đó; nhắm máy thợ của một người (tham_so.may_tho_cua) — máy
# của người đó. Hàng dài mà máy thợ vẫn đang làm thì không báo. → (việc thường, việc nhắm máy, việc đang làm quá hạn thuê, tên các máy
# được nhắm — '|' và ký tự điều khiển thay bằng dấu cách để psql -A tách cột đúng).
SQL_BACKLOG = (
    "with ton as (select v.tham_so->>'may_tho' as may, v.tham_so->>'may_tho_cua' as cua from viec v where v.trang_thai = 'cho' and "
    f"coalesce(v.khong_truoc, v.tao_luc) < now() - interval '{JOB_WAIT_MINUTES} minutes' and not exists (select 1 from viec d left join "
    "thiet_bi t on t.id = d.thiet_bi_nhan_id where d.trang_thai = 'dang_lam' and d.han_thue >= now() and (v.tham_so->>'may_tho' is null "
    "or d.thiet_bi_nhan_id::text = v.tham_so->>'may_tho') and (v.tham_so->>'may_tho_cua' is null or t.nguoi_dung_id::text = "
    "v.tham_so->>'may_tho_cua'))) select (select count(*) from ton where may is null and cua is null), (select count(*) from ton where "
    "may is not null or cua is not null), (select count(*) from viec where trang_thai = 'dang_lam' and han_thue < now()), "
    "coalesce((select string_agg(distinct x, ', ' order by x) from (select case when may is not null then coalesce((select "
    "regexp_replace(t.ten, '[|[:cntrl:]]', ' ', 'g') from thiet_bi t where t.id::text = may), 'id ' || may) else "
    "'thợ của người dùng id ' || cua end as x from ton where may is not null or cua is not null) n), '')")
# Việc ảnh / PDF / OCR cho máy thợ (= trung_tam/viec.LOAI_ANH_MAY_THO — script này chạy độc lập, không nạp trung_tam) chờ quá
# ANH_CHO_GIO giờ mà không máy nào đang làm việc ảnh (như SQL_VIEC_TON) → kiem-tra báo (GĐ A đẩy ảnh sang máy thợ, 01/12/2026): máy thợ
# tắt lâu thì ảnh trang chưa được xử lý. Cột 'anh' để câu trả lời của psql không lẫn với câu khác.
IMAGE_WAIT_HOURS = 4
_IMAGE_KIND = "('anh_trang', 'anh_ra_soat', 'doc_phieu', 'anh_don')"
SQL_WAITING_IMAGE_JOB = ("select count(*), 'anh' from viec v where v.trang_thai = 'cho' and v.loai in " + _IMAGE_KIND + " and "
                    f"coalesce(v.khong_truoc, v.tao_luc) < now() - interval '{IMAGE_WAIT_HOURS} hours' and not exists (select 1 from viec d "
                    "where d.trang_thai = 'dang_lam' and d.han_thue >= now() and d.loai in " + _IMAGE_KIND + ")")
TOKEN_REMIND_DAYS = 5                # app OAuth ở chế độ Testing: Google hủy token sau 7 ngày (22/11/2026 máy chủ mất token mà kiem-tra vẫn báo ổn)
REISSUE_METHOD = ('cấp lại ở máy quản trị: python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH>, chọn Gmail kho '
                '(docs/quan-tri-may-chu.md mục 3)')


# ---------- cấu hình, trạng thái ----------

def read_env(file=ENV_FILE):
    out = {}
    try:
        for row in file.read_text(encoding='utf-8').splitlines():
            if '=' in row and not row.lstrip().startswith('#'):
                k, _, v = row.partition('=')
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def read_json(file, default):
    try:
        return json.loads(Path(file).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def write_json(file, data):
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = file.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(temp, file)


def now():
    return datetime.now(timezone.utc)


def hour_label(time=None):
    """Mốc trong tên file sao lưu, giờ Việt Nam (UTC+7) cho người đọc: 2026-11-15_0200."""
    from datetime import timedelta
    return ((time or now()) + timedelta(hours=7)).strftime('%Y-%m-%d_%H%M')


def run(command, **kw):
    kw.setdefault('check', True)
    return subprocess.run(command, **kw)


# ---------- báo ----------

def send_ntfy(env, target_de, place_build, item=3, card=()):
    """Đăng một tin lên chủ đề ntfy (NTFY_URL = https://ntfy.sh/<chủ đề>) bằng JSON — tiêu đề tiếng Việt có dấu đi nguyên vẹn.
    Không có NTFY_URL hay gửi lỗi thì chỉ in ra (vào nhật ký của dịch vụ), không làm hỏng lệnh đang chạy."""
    print(f'[báo] {target_de}: {place_build}')
    url = env.get('NTFY_URL')
    if not url:
        return False
    root, _, chu_de = url.rstrip('/').rpartition('/')
    import requests
    try:
        r = requests.post(root + '/', json={'topic': chu_de, 'title': target_de, 'message': place_build, 'priority': item,
                                            'tags': list(card)}, timeout=15, verify=True)
        return r.ok
    except requests.RequestException as e:
        print(f'[báo] không gửi được ntfy: {e}')
        return False


def call_healthchecks(env, error=None):
    url = env.get('HC_URL')
    if not url:
        return
    import requests
    try:
        if error:
            requests.post(url.rstrip('/') + '/fail', data=error.encode('utf-8'), timeout=10, verify=True)
        else:
            requests.get(url, timeout=10, verify=True)
    except requests.RequestException as e:
        print(f'[báo] không gọi được Healthchecks: {e}')


def evaluate_report(old, van_de, time, remind_again_seconds=REMIND_AGAIN_HOURS * 3600):
    """So vấn đề lần này ({khóa: câu}) với trạng thái lần trước → (trạng thái mới, [tin cần gửi]). Tin: ('moi'|'con'|'het', khóa, câu).
    Vấn đề mới báo ngay; còn nguyên thì nhắc lại sau nhac_lai_giay; hết thì báo một lần 'đã ổn'."""
    new, info = {}, []
    t = time.timestamp()
    for k, message in van_de.items():
        before = old.get(k)
        if before is None:
            new[k] = {'tu': t, 'gui': t, 'cau': message}
            info.append(('moi', k, message))
        elif t - before['gui'] >= remind_again_seconds:
            new[k] = {**before, 'gui': t, 'cau': message}
            info.append(('con', k, message))
        else:
            new[k] = {**before, 'cau': message}
    for k, before in old.items():
        if k not in van_de:
            info.append(('het', k, before['cau']))
    return new, info


# ---------- Drive ----------

def drive():
    """DriveRest trên token tài khoản kho (drive.file). Mượn kho.drive_rest của bản mã đang chạy: thử lại, tải lên nối tiếp, kiểm sha256."""
    if not TOKEN_FILE.is_file():
        raise SystemExit(f'Chưa có token Drive ({TOKEN_FILE}) — ở máy quản trị chạy: python trung_tam/trien_khai/dang_nhap_drive.py …')
    sys.path.insert(0, str(SCRIPTS_CODE))
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    from kho.drive_rest import DriveRest
    creds = Credentials.from_authorized_user_info(json.loads(TOKEN_FILE.read_text(encoding='utf-8')), SCOPE)
    return DriveRest(AuthorizedSession(creds))


def system_root(dr):
    """(thư mục hệ thống {id, name} | None, các thư mục con của nó): thư mục token này tạo, mang thuộc tính banin_sao_luu, không nằm
    trong thư mục banin_sao_luu nào khác — tên gì cũng được (tên cũ, tên mới, người dùng tự đổi). Có hai → dừng, báo: không chọn bừa,
    không tạo thêm. = trung_tam.kho_drive.goc_he_thong (file này cài riêng, không import trung_tam)."""
    items = dr.files_list("mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                       " and properties has { key='banin_sao_luu' and value='1' }", fields='id,name,parents', order_by='createdTime')
    all_id = {f['id'] for f in items}
    root = [f for f in items if not all_id.intersection(f.get('parents') or ())]
    if len(root) > 1:
        raise RuntimeError('Drive có %d thư mục hệ thống (banin_sao_luu): %s — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, '
                           'bỏ thư mục kia rồi chạy lại' % (len(root), '; '.join(f'"{f["name"]}" ({f["id"]})' for f in root)))
    if not root:
        return None, []
    return root[0], [f for f in items if root[0]['id'] in (f.get('parents') or ())]


def folders(dr, create=True):
    """(id thư mục hệ thống, csdl, kho_tep) — tao: thiếu thì tạo; không thì None. Thư mục con lạ mà thiếu csdl / kho_tep (người dùng đổi
    tên?) → dừng, không tạo thư mục thứ hai."""
    def moi(name, parent=None):
        meta = {'name': name, 'mimeType': 'application/vnd.google-apps.folder', 'properties': {'banin_sao_luu': '1'}}
        if parent:
            meta['parents'] = [parent]
        return dr.create(meta, fields='id')['id']
    root, remaining = system_root(dr)
    if root is None and not create:
        return None, None, None
    is_ = [f['name'] for f in remaining if f['name'] not in SYSTEM_CHILD]
    missing = [t for t in SYSTEM_CHILD if not any(f['name'] == t for f in remaining)]
    if is_ and missing:
        raise RuntimeError(f'Không thấy thư mục {missing} trong "{root["name"]}" mà có thư mục lạ {is_} — đổi lại tên cũ trên Drive; '
                           'không tạo thư mục thứ hai')
    id_root = root['id'] if root else moi(ROOT_NAME)
    all_id = {t: next((f['id'] for f in remaining if f['name'] == t), None) for t in SYSTEM_CHILD}
    return id_root, *(i or (moi(t, id_root) if create else None) for t, i in all_id.items())


def empty_copy(dr, folder_id):
    return dr.files_list(f"'{folder_id}' in parents and trashed = false",
                         fields='id,name,size,sha256Checksum,createdTime,properties', order_by='name')


def store_file(root=FILE_STORE):
    """{sha256: đường dẫn} của kho tệp trên đĩa (<2>/<2>/<sha256>; tên tạm đang chép dở không tính)."""
    out = {}
    for p in Path(root).glob('*/*/*'):
        if p.is_file() and SHA_PATTERN.fullmatch(p.name):
            out[p.name] = p
    return out


def not_on_drive(root=FILE_STORE, hourly_touch=DRIVE_TOUCH_HOURS, time=None):
    """Số tệp kho nằm trên đĩa quá cham_gio giờ mà chưa có dấu đã lên Drive (timer banin-kho-drive hỏng / Drive từ chối)."""
    time = time.time() if time is None else time
    n = 0
    for sha, p in store_file(root).items():
        if time - p.stat().st_mtime > hourly_touch * 3600 and not (Path(root) / STAMP_FOLDER / sha[:2] / sha[2:4] / sha).is_file():
            n += 1
    return n


def missing_file(on_land, on_drive):
    """sha256 có trên đĩa mà Drive chưa có bản đúng nội dung (tên = sha256 và sha256Checksum của Drive khớp tên)."""
    already_exists = {f['name'] for f in on_drive if f.get('sha256Checksum') in (None, f['name'])}
    return sorted(set(on_land) - already_exists)


def file_sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for start in iter(lambda: f.read(1 << 20), b''):
            h.update(start)
    return h.hexdigest()


def _upload_check(dr, source, meta):
    """Tải lên rồi so sha256 Drive tính với sha256 của file cục bộ — lệch thì dừng."""
    f = dr.upload(source, meta, fields='id,name,size,sha256Checksum')
    sha = file_sha256(source)
    if f.get('sha256Checksum') and f['sha256Checksum'] != sha:
        raise RuntimeError(f'{meta["name"]}: Drive nhận lệch nội dung (sha256 khác)')
    return f


def upload_parallel(tm_store, job, count=UPLOAD_COUNT, create_drive=None, in_ra=print):
    """Tải các tệp kho (sha256, đường dẫn) lên Drive, so_luong tệp một lúc — mỗi luồng một phiên HTTP riêng. Một tệp vài MB đi một
    mình chỉ được ~1 MB/giây (thời gian chủ yếu là bắt tay mỗi yêu cầu), nên tải song song. Tệp nào Drive nhận lệch sha256 → dừng.
    → tổng số byte đã tải."""
    from concurrent.futures import ThreadPoolExecutor
    import threading
    private = threading.local()
    create_drive = create_drive or drive

    def mot(sha_p):
        sha, p = sha_p
        if not hasattr(private, 'dr'):
            private.dr = create_drive()
        f = private.dr.upload(p, {'name': sha, 'parents': [tm_store], 'properties': {'loai': 'kho_tep'}},
                             mime='application/octet-stream', fields='id,sha256Checksum')
        if f.get('sha256Checksum') and f['sha256Checksum'] != sha:
            raise RuntimeError(f'Tệp kho {sha[:12]}…: Drive nhận lệch nội dung')
        return p.stat().st_size

    total, start = 0, time.monotonic()
    with ThreadPoolExecutor(count) as ex:
        for i, n in enumerate(ex.map(mot, job), 1):
            total += n
            if i % 200 == 0 or i == len(job):
                in_ra(f'kho tệp: {i}/{len(job)} tệp, {total / 1e6:.0f} MB, {total / 1e6 / max(time.monotonic() - start, 1):.1f} MB/giây')
    return total


# ---------- mã hóa bản dump (PC-2: người dùng chốt 29/11/2026 — khóa ở máy chủ) ----------
# Bản dump CSDL và gói cấu hình (có chuỗi kết nối CSDL) mã hóa trước khi rời máy chủ (Drive, bản sao thứ hai của máy quản trị). Khóa: 32 byte ngẫu nhiên trong TEP_KHOA (root,
# 600; SAO_LUU_KHOA trong van_hanh.env đổi đường dẫn), sinh bằng `khoa tao` (cai_van_hanh.sh gọi; có rồi thì không ghi đè). Dạng tệp
# (= rust/crates/van_hanh/src/ma_hoa.rs): đầu 40 byte = DAU_MA_HOA (16) + dấu vân tay khóa (8) + muối ngẫu nhiên (16); khóa của tệp =
# HKDF-SHA256(khóa, muối, THONG_TIN_MA_HOA); rồi từng khúc KHUC_MA_HOA byte bản rõ → ChaCha20-Poly1305 (nonce = số thứ tự khúc 11 byte
# big-endian + 1 byte "khúc cuối", AAD = 40 byte đầu) — kiểu STREAM của age: đổi / bớt / thêm / đảo khúc nào cũng lộ.

ENCRYPTION_STAMP = b'banin-sao-luu/1\n'  # 16 byte đầu bản mã hóa; bản thô cũ (pg_dump -Fc) bắt đầu bằng PGDMP
ENCRYPTION_SUFFIX = '.enc'
ENCRYPTION_CHUNK = 1 << 16
ENCRYPTION_INFO = b'banin-sao-luu/1 khoa tep'
KEY_FILE = Path('/etc/banin/sao_luu_khoa')
KEY_STAMP = 'banin-sao-luu-1:'      # tệp khóa: một dòng DAU_KHOA + 64 chữ hex
KEYED_METHOD = 'docs/quan-tri-may-chu.md mục 3, đoạn Khóa mã hóa bản sao lưu'


def key_file(env):
    return Path(env['SAO_LUU_KHOA']) if env.get('SAO_LUU_KHOA') else KEY_FILE


def fingerprint(key):
    """8 byte nhận ra khóa (ghi trong đầu bản mã hóa, in ra để đối chiếu bản sao khóa) — không lộ khóa."""
    return hashlib.sha256(b'banin-sao-luu/van-tay\n' + key).digest()[:8]


def show_fingerprint(vt):
    return '-'.join(vt.hex()[i:i + 4] for i in range(0, 16, 4))


def read_key(file):
    """Khóa 32 byte trong `tep`; thiếu, quyền rộng hơn 600 / không thuộc người chạy (máy POSIX — Windows không có bit quyền kiểu đó, bỏ
    qua phần này), dạng lạ → dừng, câu báo không bao giờ chứa nội dung tệp."""
    file = Path(file)
    if not file.is_file():
        raise SystemExit(f'Chưa có khóa mã hóa bản sao lưu {file} — sinh: sudo banin-van-hanh khoa tao; dựng lại máy thì chép bản sao khóa '
                         f'cất ở máy quản trị vào đó ({KEYED_METHOD})')
    if os.name == 'posix':
        st = file.stat()
        if st.st_mode & 0o077 or st.st_uid != os.geteuid():
            raise SystemExit(f'Tệp khóa {file} phải thuộc người chạy lệnh (root), quyền 600 — đang {oct(st.st_mode & 0o777)[2:]}: '
                             f'sudo chown root:root {file} && sudo chmod 600 {file}')
    row = file.read_text(encoding='ascii', errors='replace').strip()
    hex_ = row[len(KEY_STAMP):] if row.startswith(KEY_STAMP) else ''
    if len(hex_) != 64 or not all(c in '0123456789abcdef' for c in hex_):
        raise SystemExit(f'Tệp khóa {file} dạng lạ (cần một dòng {KEY_STAMP}<64 chữ hex>) — chép lại bản sao khóa ({KEYED_METHOD})')
    return bytes.fromhex(hex_)


def create_key(file):
    """Sinh khóa mới vào `tep` (quyền 600 ngay lúc tạo) → True; đã có tệp thì không ghi đè → False."""
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as f:
        f.write(KEY_STAMP + os.urandom(32).hex() + '\n')
        f.flush()
        os.fsync(f.fileno())               # mất điện ngay sau khi sinh: không để lại tệp khóa rỗng
    return True


def _aead_file(key, ten):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return ChaCha20Poly1305(HKDF(hashes.SHA256(), 32, ten, ENCRYPTION_INFO).derive(key))


def _nonce(i, last):
    return i.to_bytes(11, 'big') + (b'\x01' if last else b'\x00')


def encrypt_file(source, target, key, ten=None):
    """Mã hóa `nguon` → `dich` theo từng khúc (không giữ cả bản dump trong bộ nhớ). `muoi` chỉ test đặt (bộ vector chung với bản Rust);
    mặc định muối ngẫu nhiên mỗi tệp."""
    first = ENCRYPTION_STAMP + fingerprint(key) + (os.urandom(16) if ten is None else ten)
    aead = _aead_file(key, first[24:])
    with open(source, 'rb') as v, open(target, 'wb') as r:
        r.write(first)
        i, chunk = 0, v.read(ENCRYPTION_CHUNK)
        while True:
            after = v.read(ENCRYPTION_CHUNK) if len(chunk) == ENCRYPTION_CHUNK else b''
            r.write(aead.encrypt(_nonce(i, not after), chunk, first))
            if not after:
                return
            i, chunk = i + 1, after


def is_encrypted_version(p):
    with open(p, 'rb') as f:
        return f.read(len(ENCRYPTION_STAMP)) == ENCRYPTION_STAMP


def decrypt_file(source, target, key, name, fd=None):
    """Giải mã `nguon` → `dich` (`fd`: ghi thẳng vào tệp `dich` đã mở sẵn bằng O_EXCL, không mở lại theo tên). Khóa khác khóa đã mã
    hóa, tệp bị sửa / cắt cụt → dừng, xóa `dich` (không để lại bản giải mã nửa vời)."""
    from cryptography.exceptions import InvalidTag
    try:
        with open(source, 'rb') as v, (open(target, 'wb') if fd is None else os.fdopen(fd, 'wb')) as r:
            first = v.read(40)
            if len(first) < 40 or not first.startswith(ENCRYPTION_STAMP):
                raise SystemExit(f'{name}: không phải bản mã hóa của banin-van-hanh / đầu tệp hỏng — chọn bản khác bằng --ban')
            if first[16:24] != fingerprint(key):
                raise SystemExit(f'{name}: mã hóa bằng khóa dấu vân tay {show_fingerprint(first[16:24])}, khóa của máy này là '
                                 f'{show_fingerprint(fingerprint(key))} — chép đúng bản sao khóa vào tệp khóa ({KEYED_METHOD})')
            aead = _aead_file(key, first[24:])
            i, chunk = 0, v.read(ENCRYPTION_CHUNK + 16)
            while True:
                after = v.read(ENCRYPTION_CHUNK + 16) if len(chunk) == ENCRYPTION_CHUNK + 16 else b''
                try:
                    r.write(aead.decrypt(_nonce(i, not after), chunk, first))
                except InvalidTag:
                    raise SystemExit(f'{name}: bản mã hóa hỏng hoặc bị sửa (khúc {i}) — không giải mã; chọn bản khác bằng --ban') from None
                if not after:
                    return
                i, chunk = i + 1, after
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise


def restore_copy(dump, name, env, folder=None):
    """Bản dump đưa vào pg_restore: bản mã hóa (nhận theo đầu tệp) → giải mã ra <thu_muc | thư mục của dump>/<tên dump>.ro (thư mục
    tạm của root); bản thô cũ (trước 29/11/2026, chưa mã hóa) → chính nó, không cần khóa. Tên đuôi .enc mà đầu tệp không phải bản mã
    hóa → dừng."""
    dump = Path(dump)
    if not is_encrypted_version(dump):
        if name.endswith(ENCRYPTION_SUFFIX):
            raise SystemExit(f'{name}: không phải bản mã hóa của banin-van-hanh / đầu tệp hỏng — chọn bản khác bằng --ban')
        return dump
    clear = Path(folder or dump.parent) / (dump.name + '.ro')
    decrypt_file(dump, clear, read_key(key_file(env)), name)
    return clear


# ---------- sao lưu ----------

def db_dump(target, name=DB):
    with open(target, 'wb') as f:
        run(['runuser', '-u', 'postgres', '--', 'pg_dump', '-Fc', '-d', name], stdout=f)


def system_package(target, all_path=SYSTEM_PACKAGE):
    with tarfile.open(target, 'w:gz') as tar:
        for d in all_path:
            if Path(d).exists():
                tar.add(d, arcname=d.lstrip('/'))


def backup(env):
    start = time.monotonic()
    tt = {'luc': now().isoformat()}
    key = read_key(key_file(env))             # thiếu / sai khóa: dừng trước khi dump hay gọi Drive — không bao giờ tải bản thô lên
    dr = drive()
    _, tm_db, tm_store = folders(dr)
    receive = hour_label()
    with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp:
        worker = Path(temp) / f'banin-{receive}.dump'
        db_dump(worker)
        dump = worker.with_name(worker.name + ENCRYPTION_SUFFIX)
        encrypt_file(worker, dump, key)
        worker.unlink()
        f = _upload_check(dr, dump, {'name': dump.name, 'parents': [tm_db], 'properties': {'loai': 'csdl'}})
        tt['csdl'] = {'ten': dump.name, 'byte': int(f.get('size') or dump.stat().st_size)}
        package_worker = Path(temp) / f'he_thong-{receive}.tar.gz'
        system_package(package_worker)                  # có chuỗi kết nối CSDL (trung_tam.env): cũng mã hóa, cùng khóa / cùng dạng tệp
        package = package_worker.with_name(package_worker.name + ENCRYPTION_SUFFIX)
        encrypt_file(package_worker, package, key)
        package_worker.unlink()
        _upload_check(dr, package, {'name': package.name, 'parents': [tm_db], 'properties': {'loai': 'he_thong'}})
    on_land = store_file()
    missing = missing_file(on_land, empty_copy(dr, tm_store))
    so_byte = upload_parallel(tm_store, [(sha, on_land[sha]) for sha in missing])
    tt['kho_tep'] = {'tren_dia': len(on_land), 'tai_len': len(missing), 'byte_tai_len': so_byte}
    tt['giay'] = round(time.monotonic() - start, 1)
    tt['xong'] = True
    write_json(TT_FOLDER / 'sao_luu.json', tt)
    print(json.dumps(tt, ensure_ascii=False))
    return tt


# ---------- khôi phục ----------

def _psql(sql, db=DB):
    r = run(['runuser', '-u', 'postgres', '--', 'psql', '-XAtq', '-d', db, '-c', sql], capture_output=True, text=True)
    return [d.split('|') for d in r.stdout.splitlines() if d]


SQL_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _sql_name(name, kind):
    """Tên ghép vào câu SQL (bảng, CSDL): chỉ nhận chữ ASCII, số, _ (không bắt đầu bằng số); tên lạ thì dừng — không trích dẫn bằng cách nhân
    đôi dấu nháy (\\ trước ' lọt qua khi máy chủ đặt standard_conforming_strings=off). Tên lạ in bằng ascii(): ký tự ngoài ASCII (dấu cách
    không ngắt, ký tự không bề rộng, chữ trông giống chữ Latin) hiện thành dãy thoát, và bản Rust in trùng từng ký tự."""
    if not SQL_NAME.fullmatch(name):
        raise SystemExit(f'{kind} tên lạ {name!a} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)')
    return name


def has_db(name):
    return bool(_psql(f"select 1 from pg_database where datname = '{_sql_name(name, 'CSDL')}'", 'postgres'))


def count_rows(db):
    """{bảng: số dòng} mọi bảng của schema public (đếm thật, không ước lượng). Tên bảng lấy từ pg_tables, tên lạ thì dừng (_ten_sql);
    một cột nên | trong tên là của tên (để tên đó bị từ chối nguyên vẹn)."""
    table = ['|'.join(d) for d in _psql("select tablename from pg_tables where schemaname = 'public' order by 1", db)]
    if not table:
        return {}
    sql = ' union all '.join(f"select '{b}', count(*) from public.\"{b}\"" for b in (_sql_name(b, 'Bảng') for b in table))
    return {b: int(n) for b, n in _psql(sql, db)}


def choose_db_version(items, ban, check_has=False, place='trên Drive'):
    """Bản CSDL sẽ khôi phục: đúng tên `ban`, hay bản mới nhất (tên lớn nhất). kiem_co (khoi-phuc --csdl không --ban): bản mới nhất nhỏ
    chưa tới một nửa bản lớn nhất → dừng, bắt chọn rõ — máy mới dựng lại mà đã chạy sao-luu thì bản mới nhất là của CSDL TRỐNG."""
    if ban:
        items = [b for b in items if b['name'] == ban]
    if not items:
        raise SystemExit(f'Không có bản CSDL {ban or ""} {place}')
    b = max(items, key=lambda b: b['name'])
    if check_has and not ban:
        big = max(items, key=lambda x: int(x.get('size') or 0))
        co_b, has_big = int(b.get('size') or 0), int(big.get('size') or 0)
        if co_b * 2 < has_big:
            raise SystemExit(f'Bản CSDL mới nhất {b["name"]} ({co_b / 1e6:.1f} MB) chưa bằng một nửa bản lớn nhất {big["name"]} '
                             f'({has_big / 1e6:.1f} MB) — có thể là bản của CSDL trống (máy mới đã chạy sao-luu); chọn rõ bằng --ban <tên> '
                             '(xem khoi-phuc --liet-ke)')
    return b


def download_db_version(dr, ban, target, check_has=False):
    _, tm_db, _ = folders(dr, create=False)
    if not tm_db:
        raise SystemExit('Drive chưa có bản sao lưu nào (chưa chạy sao-luu lần nào?)')
    items = [b for b in empty_copy(dr, tm_db) if (b.get('properties') or {}).get('loai') == 'csdl']
    b = choose_db_version(items, ban, check_has)
    dr.download(b['id'], target, expected_sha256=b.get('sha256Checksum'))
    return b['name']


# ---------- bản sao thứ hai trên máy quản trị (KT-7: trung_tam/trien_khai/keo_ban_sao.py kéo qua ssh mỗi đêm) ----------

def source_db_version(source):
    """Các bản dump trong <nguon>/csdl (thư mục bản sao máy quản trị kéo về, đã chép lên máy chủ) — dạng như ban_trong của Drive; bản
    mã hóa (.dump.enc, từ 29/11/2026) và bản thô cũ (.dump)."""
    all = (p for p in (Path(source) / 'csdl').glob('banin-*.dump*') if p.name.endswith(('.dump', '.dump' + ENCRYPTION_SUFFIX)))
    return [{'name': p.name, 'size': str(p.stat().st_size), 'p': p} for p in sorted(all) if p.is_file()]


def check_source_dump(p):
    """<dump>.sha256 (keo_ban_sao.py ghi cạnh bản dump) có thì sha256 của bản dump phải khớp — lệch thì dừng trước khi khôi phục."""
    file = Path(p).with_name(Path(p).name + '.sha256')
    if file.is_file() and file_sha256(p) != (file.read_text(encoding='ascii').split() or [''])[0]:
        raise SystemExit(f'{Path(p).name}: sha256 không khớp {file.name} — bản dump hỏng, chọn bản khác bằng --ban')


def copy_file_store(source, target):
    """Chép các tệp kho còn thiếu từ <nguon>/kho_tep vào dich (<2>/<2>/<sha256>), kiểm sha256 từng tệp → (số chép, số tệp trong nguồn).
    Tệp lệch sha256 thì bỏ, chép hết phần còn lại rồi dừng báo."""
    on_source, number, mismatch = store_file(Path(source) / 'kho_tep'), 0, []
    for sha, p in sorted(on_source.items()):
        d = Path(target) / sha[:2] / sha[2:4] / sha
        if d.is_file():
            continue
        if file_sha256(p) != sha:
            mismatch.append(sha[:12])
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        temp = d.with_name(d.name + '.tam')
        shutil.copyfile(p, temp)
        os.replace(temp, d)
        number += 1
    if mismatch:
        raise SystemExit(f'Kho tệp: đã chép {number} tệp; {len(mismatch)} tệp trong {source} lệch sha256, bỏ qua: {", ".join(mismatch[:20])}')
    return number, len(on_source)


def _backup_stamp(root, sha):
    return Path(root) / BACKUP_FOLDER / sha[:2] / sha[2:4] / sha


def list_backups(root=FILE_STORE):
    """Mọi tệp kho máy chủ biết: trên đĩa, hay đã rời đĩa mà có dấu .drive/ (bản gốc trên Drive) → {'tep': [[sha256, số byte | None
    (chỉ còn trên Drive), máy quản trị đã nhận], …]} xếp theo sha256."""
    root, file = Path(root), {}
    for sha, p in store_file(root).items():
        try:
            file[sha] = p.stat().st_size
        except FileNotFoundError:            # dong-bo vừa dọn
            pass
    for p in (root / STAMP_FOLDER).glob('*/*/*'):
        if SHA_PATTERN.fullmatch(p.name) and p.is_file():
            file.setdefault(p.name, None)
    return {'tep': [[sha, has, _backup_stamp(root, sha).is_file()] for sha, has in sorted(file.items())]}


def db_backup(out, env, name=DB):
    """pg_dump vào tệp tạm, mã hóa (máy quản trị chỉ giữ bản mã hóa) rồi ghi ra `ra` (luồng nhị phân — stdout của ssh): một dòng JSON
    {ten, byte, sha256} của bản mã hóa, rồi đúng `byte` byte."""
    key = read_key(key_file(env))
    with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp:
        worker = Path(temp) / f'banin-{hour_label()}.dump'
        db_dump(worker, name)
        dump = worker.with_name(worker.name + ENCRYPTION_SUFFIX)
        encrypt_file(worker, dump, key)
        worker.unlink()
        first = {'ten': dump.name, 'byte': dump.stat().st_size, 'sha256': file_sha256(dump)}
        out.write(json.dumps(first, ensure_ascii=False).encode('utf-8') + b'\n')
        with open(dump, 'rb') as f:
            shutil.copyfileobj(f, out, 1 << 20)
        out.flush()
    return first


def download_backup(all_sha, out, root=FILE_STORE, create_drive=None, in_error=lambda s: print(s, file=sys.stderr)):
    """Ghi ra `ra` một luồng tar (không nén — PDF / ảnh đã nén) các tệp kho `cac_sha`, tên mục = sha256. Tệp trên đĩa đọc thẳng (không cần
    Drive); tệp đã rời đĩa (có dấu .drive/) thì tải từ Drive bằng token sao lưu vào thư mục tạm — Drive hỏng một lần thì thôi gọi Drive
    lượt này. Tệp không lấy được thì bỏ (máy quản trị đếm là chưa nhận, đêm sau xin lại) → (số tệp ghi, số tệp bỏ)."""
    root, number, bo, dr, drive_broken = Path(root), 0, 0, None, False
    with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp, tarfile.open(fileobj=out, mode='w|') as tar:
        for sha in all_sha:
            if not SHA_PATTERN.fullmatch(sha):
                bo += 1
                continue
            p = root / sha[:2] / sha[2:4] / sha
            if not p.is_file():
                first = root / STAMP_FOLDER / sha[:2] / sha[2:4] / sha
                id_ = first.read_text(encoding='ascii').strip() if first.is_file() else ''
                if not id_ or drive_broken:
                    bo += 1
                    continue
                p = Path(temp) / sha
                try:
                    dr = dr or (create_drive or drive)()
                    dr.download(id_, p, expected_sha256=sha)
                except (Exception, SystemExit) as e:  # noqa: BLE001 — token chết / thiếu (drive() ném SystemExit), mạng: bỏ các tệp
                    # chỉ còn trên Drive, lượt sau thử lại — không để lỗi làm đứt luồng tar (các tệp sau không bao giờ kéo được)
                    in_error(f'ban-sao tai: Drive không tải được {sha[:12]}… ({type(e).__name__}) — bỏ các tệp chỉ còn trên Drive lượt này')
                    drive_broken, bo = True, bo + 1
                    continue
            try:
                tar.add(p, arcname=sha, recursive=False)
                number += 1
            except FileNotFoundError:                  # dong-bo vừa dọn giữa chừng: đêm sau tải từ Drive
                bo += 1
            if p.parent == Path(temp):
                p.unlink(missing_ok=True)
    out.flush()
    return number, bo


def confirm_backup(all_sha, root=FILE_STORE):
    """Ghi dấu rỗng .ban_sao/<2>/<2>/<sha256> cho các tệp máy quản trị đã nhận đúng sha256 → số dấu mới. Thư mục .ban_sao có rồi thì
    `kho_drive dong-bo` không dọn việc đã xong những tệp chưa có dấu (đọc được bằng người dùng banin: thư mục 755, dấu 644)."""
    new = 0
    for sha in all_sha:
        if not SHA_PATTERN.fullmatch(sha):
            continue
        d = _backup_stamp(root, sha)
        if d.is_file():
            continue
        for parent in (d.parents[2], d.parents[1], d.parent):
            if not parent.is_dir():
                parent.mkdir(exist_ok=True)
                os.chmod(parent, 0o755)  # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions -- thư mục dấu .ban_sao chỉ chứa tên sha256 rỗng, người dùng banin phải đọc được (docstring trên)
        d.touch()
        os.chmod(d, 0o644)
        new += 1
    time = Path(root) / BACKUP_FOLDER / LAST_RECEIVED_FILE       # keo_ban_sao.py gọi xac-nhan cuối MỖI lượt kéo xong, kể cả không có gì mới
    if time.parent.is_dir():
        time.touch()
        os.chmod(time, 0o644)
    return new


def read_sha_in(enter):
    """Các dòng sha256 đọc từ `vao` (stdin của ssh), bỏ dòng trống / dòng lạ."""
    return [x.strip() for x in enter if SHA_PATTERN.fullmatch(x.strip())]


def _filter_restore_list(row):
    """Bỏ mục COMMENT ON EXTENSION khỏi danh sách `pg_restore -l`: extension tạo trước bằng postgres (superuser) nên
    owner là postgres, pg_restore --role banin chạy COMMENT ON EXTENSION sẽ dừng `must be owner of extension`
    (thử khôi phục 21/12/2026 hỏng ở đúng câu này). Comment chỉ là mô tả, bỏ không mất dữ liệu/quyền nào."""
    return [d for d in row if not re.match(r'\d+; \d+ \d+ COMMENT - EXTENSION\b', d)]


def restore_db(dump, name):
    if has_db(name):
        raise SystemExit(f'CSDL {name} đã có — khôi phục chỉ vào CSDL mới (xóa trước nếu chắc chắn: sudo -u postgres dropdb {name})')
    with open(dump, 'rb') as f:     # đưa qua stdin: thư mục tạm thuộc root (700), postgres không đọc được file
        list = run(['runuser', '-u', 'postgres', '--', 'pg_restore', '-l'], stdin=f,
                         capture_output=True, text=True).stdout.splitlines()
    filter = _filter_restore_list(list)
    file_filter = None
    if len(filter) != len(list):
        fd, file_filter = tempfile.mkstemp(prefix='banin-khoi-phuc-', suffix='.list')
        with os.fdopen(fd, 'wb') as f:
            f.write(('\n'.join(filter) + '\n').encode())
        os.chmod(file_filter, 0o644)    # pg_restore chạy bằng postgres phải đọc được danh sách đã lọc
    try:
        run(['runuser', '-u', 'postgres', '--', 'createdb', '-O', DB, name])
        # Dump của CSDL thật mang CREATE EXTENSION pg_stat_statements; pg_restore chạy --role banin (không phải superuser) nên
        # dừng ngay ở đó (thử khôi phục 20/12/2026 hỏng) — tạo trước bằng postgres thì câu trong dump thành IF NOT EXISTS no-op.
        # Máy không có gói extension thì bỏ qua (dump cũ không có extension vẫn khôi phục như trước).
        _psql("DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg_stat_statements') "
              "THEN EXECUTE 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements'; END IF; END $$", name)
        command = ['runuser', '-u', 'postgres', '--', 'pg_restore', '--exit-on-error', '--no-owner', '--role', DB, '-d', name]
        if file_filter:
            command += ['-L', file_filter]
        with open(dump, 'rb') as f:
            run(command, stdin=f)
    finally:
        if file_filter:
            os.unlink(file_filter)


def download_file_store(dr, target, sample=None):
    """Tải tệp kho từ Drive vào dich (<2>/<2>/<sha256>), bỏ qua tệp đã có; mau=n: chỉ n tệp ngẫu nhiên (để thử). Mỗi tệp kiểm sha256."""
    _, _, tm_store = folders(dr, create=False)
    items = empty_copy(dr, tm_store) if tm_store else []
    total = len(items)
    if sample is not None:
        items = random.sample(items, min(sample, len(items)))
    can = []
    for f in items:
        p = Path(target) / f['name'][:2] / f['name'][2:4] / f['name']
        if SHA_PATTERN.fullmatch(f['name']) and not p.is_file():
            can.append((f['id'], f['name'], p))
    from concurrent.futures import ThreadPoolExecutor
    import threading
    private = threading.local()

    def mot(v):
        if not hasattr(private, 'dr'):
            private.dr = drive()
        private.dr.download(v[0], v[2], expected_sha256=v[1])

    with ThreadPoolExecutor(UPLOAD_COUNT) as ex:
        list(ex.map(mot, can))
    return len(can), total


def test_restore(env, sample):
    """Chứng minh bản sao lưu dùng được: bản mới nhất → CSDL tạm, so số dòng với CSDL đang chạy, tải thử vài tệp kho, dọn."""
    dr = drive()
    result = {'luc': now().isoformat()}
    if has_db(TEST_DB):
        run(['runuser', '-u', 'postgres', '--', 'dropdb', TEST_DB])
    with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp:
        dump = Path(temp) / 'thu.dump'
        result['ban'] = download_db_version(dr, None, dump)
        dump = restore_copy(dump, result['ban'], env)
        try:
            restore_db(dump, TEST_DB)
            ban_thu = _psql("SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') FROM _sqlx_migrations WHERE success", TEST_DB)
            version_real = _psql("SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') FROM _sqlx_migrations WHERE success")
            count_try, count_real = count_rows(TEST_DB), count_rows(DB)
        finally:
            if has_db(TEST_DB):
                run(['runuser', '-u', 'postgres', '--', 'dropdb', TEST_DB])
        number, total = download_file_store(dr, Path(temp) / 'kho', sample=sample)
    result.update(ban_csdl=ban_thu, ban_csdl_dang_chay=version_real, so_bang=len(count_try), dong=sum(count_try.values()),
              lech={b: [count_try.get(b), count_real.get(b)] for b in sorted(set(count_try) | set(count_real))
                    if count_try.get(b) != count_real.get(b)},
              tep_mau=number, tep_tren_drive=total)
    error = []
    if not count_try or not ban_thu:
        error.append('CSDL khôi phục không có bảng / không có bản migration')
    if set(count_real) - set(count_try):
        error.append(f'thiếu bảng: {sorted(set(count_real) - set(count_try))}')
    result['dat'] = not error
    result['loi'] = error
    write_json(TT_FOLDER / 'thu_khoi_phuc.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if error:
        send_ntfy(env, 'Bá Nin: thử khôi phục KHÔNG đạt', '; '.join(error), item=4, card=('warning',))
    return result


def run_restore_test(env, sample):
    """`khoi-phuc --thu`: không đạt → mã thoát 1 (thu_khoi_phuc đã ghi kết quả, đã báo); hỏng giữa chừng (sai / thiếu khóa, Drive,
    pg_restore, bảng tên lạ…) → ghi thu_khoi_phuc.json `dat: false` (không để kết quả "đạt" tuần trước nằm lại), báo ntfy, để lỗi đi tiếp
    — như sao-luu. kiem-tra đọc tệp đó (danh_gia_thu_khoi_phuc)."""
    try:
        result = test_restore(env, sample)
    except BaseException as e:
        message = f'{type(e).__name__}: {e}'
        write_json(TT_FOLDER / 'thu_khoi_phuc.json', {'luc': now().isoformat(), 'dat': False, 'loi': [message]})
        send_ntfy(env, 'Bá Nin: thử khôi phục HỎNG', message, item=4, card=('warning',))
        raise
    if not result['dat']:
        raise SystemExit(1)


# ---------- kiểm tra ----------

def _activity(form_position):
    return subprocess.run(['systemctl', 'is-active', '--quiet', form_position]).returncode == 0


def _get_json(url, limit=10):
    import requests
    # verify=True tường minh: health-check công khai qua https phải kiểm chứng thư
    # (CodeQL insecure SSL/TLS); đường http://127.0.0.1 trong máy không có TLS để kiểm.
    r = requests.get(url, timeout=limit, verify=True)
    r.raise_for_status()
    return r.json()


def certificate_days_left(name_region, port=443):
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    with socket.create_connection((name_region, port), timeout=10) as s, ctx.wrap_socket(s, server_hostname=name_region) as t:
        expired = ssl.cert_time_to_seconds(t.getpeercert()['notAfter'])
    return (expired - time.time()) / 86400


def disk_percent(path='/'):
    d = shutil.disk_usage(path)
    return round(d.used * 100 / d.total, 1)


def broken_unit():
    r = subprocess.run(['systemctl', '--failed', '--plain', '--no-legend', '--no-pager'], capture_output=True, text=True)
    return [d.split()[0] for d in r.stdout.splitlines() if d.strip()]


def evaluate_backup(tt, time, age_hour=BACKUP_AGE_HOURS):
    """Câu báo về sao lưu, hoặc None khi bản mới nhất còn mới."""
    if not tt.get('xong'):
        return 'chưa có lần sao lưu nào xong'
    age = (time - datetime.fromisoformat(tt['luc'])).total_seconds() / 3600
    if age > age_hour:
        return f'bản sao lưu mới nhất đã {age:.0f} giờ (lần chạy gần nhất hỏng? journalctl -u banin-sao-luu)'
    return None


def evaluate_restore_test(tt, time, age_day=RESTORE_TEST_AGE_DAYS):
    """Câu báo về lần thử khôi phục gần nhất (thu_khoi_phuc.json): không đạt / hỏng, hay quá `tuoi_ngay` ngày chưa thử lại (timer
    Chủ nhật không chạy); None khi ổn hay máy chưa thử lần nào."""
    if not tt.get('luc'):
        return None
    if not tt.get('dat'):
        error = tt.get('loi') if isinstance(tt.get('loi'), list) else []
        return (f'lần thử khôi phục gần nhất KHÔNG đạt: {"; ".join(str(x) for x in error)} — bản sao lưu có thể không dùng được '
                '(sudo banin-van-hanh khoi-phuc --thu)')
    day = (time - datetime.fromisoformat(tt['luc'])).total_seconds() / 86400
    if day > age_day:
        return f'lần thử khôi phục gần nhất đã {int(day)} ngày (journalctl -u banin-thu-khoi-phuc)'
    return None


def evaluate_key(env):
    """Câu báo về khóa mã hóa bản sao lưu: thiếu / quyền rộng / dạng lạ (câu của doc_khoa), dấu vân tay khác SAO_LUU_VAN_TAY trong
    van_hanh.env (khóa đã bị thay — bản sao lưu mới không mở được bằng bản sao khóa ở máy quản trị), hay chưa ghi SAO_LUU_VAN_TAY
    (chưa xác nhận đã cất bản sao khóa); None khi khớp."""
    try:
        vt = show_fingerprint(fingerprint(read_key(key_file(env))))
    except SystemExit as e:
        return str(e)
    desired = (env.get('SAO_LUU_VAN_TAY') or '').strip()
    if not desired:
        return (f'chưa ghi SAO_LUU_VAN_TAY={vt} vào /etc/banin/van_hanh.env — cất bản sao khóa mã hóa bản sao lưu ở máy quản trị rồi '
                f'ghi dòng đó ({KEYED_METHOD})')
    if desired != vt:
        return (f'khóa mã hóa bản sao lưu đã đổi: dấu vân tay {vt}, SAO_LUU_VAN_TAY ghi {desired} — bản sao lưu mới không mở được bằng '
                f'bản sao khóa đang cất; chép lại đúng khóa hoặc cất khóa mới ({KEYED_METHOD})')
    return None


def evaluate_backup_copy(root, time, age_day=BACKUP_AGE_DAYS):
    """Câu báo khi kho đang giữ tệp chờ máy quản trị kéo (.ban_sao/ có) mà lần kéo xong gần nhất (.ban_sao/lan_nhan, chưa có thì giờ
    sửa của .ban_sao/) cũ hơn `tuoi_ngay` ngày; None khi ổn hay chưa dùng bản sao máy quản trị."""
    d = Path(root) / BACKUP_FOLDER
    try:
        timestamp = (d / LAST_RECEIVED_FILE if (d / LAST_RECEIVED_FILE).is_file() else d).stat().st_mtime
    except OSError:
        return None
    day = (time.timestamp() - timestamp) / 86400
    if day <= age_day:
        return None
    return (f'máy quản trị chưa kéo bản sao {int(day)} ngày — máy chủ giữ trên đĩa mọi tệp kho máy đó chưa nhận, bộ đệm sẽ đầy dần '
            'tới trần (máy quản trị bật chưa? xem nhat_ky.txt của keo_ban_sao.py, docs/quan-tri-may-chu.md mục 3)')


def try_drive():
    """Gọi thử Drive một lượt (about) bằng token sao lưu → (loại, chi tiết): 'on'; 'token' = Google từ chối token, phải cấp lại;
    'tam' = mạng / Google bận. Không qua DriveRest: nó thử lại tới 8 lần, quá hạn 2 phút của banin-kiem-tra."""
    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        try:
            creds = Credentials.from_authorized_user_info(json.loads(TOKEN_FILE.read_text(encoding='utf-8')), SCOPE)
        except ValueError:
            return 'token', 'file token hỏng'
        try:
            r = AuthorizedSession(creds).get('https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'}, timeout=10)
        except RefreshError as e:
            return ('tam' if e.retryable else 'token'), str(e.args[0] if e.args else e)[:100]
    except Exception as e:  # noqa: BLE001 — mạng, thiếu thư viện…: không được làm hỏng cả lượt kiem-tra
        return 'tam', type(e).__name__
    if r.status_code == 200:
        return 'on', ''
    tu_choi = r.status_code == 401 or (r.status_code == 403 and 'ateLimitExceeded' not in r.text)
    return ('token' if tu_choi else 'tam'), f'HTTP {r.status_code}'


def check_drive_token(time):
    """Câu báo về token Drive, None khi ổn hay máy chưa có token. Giữa hai lượt gọi thử (THU_DRIVE_GIAY) trả kết quả lượt trước; file
    token mới thì thử ngay. Token bị từ chối báo ngay; lỗi tạm phải hỏng THU_DRIVE_LAP lượt liền, và không xóa câu đang báo."""
    if not TOKEN_FILE.is_file():
        return None
    timestamp, file = TOKEN_FILE.stat().st_mtime, TT_FOLDER / 'token_drive.json'
    tt = read_json(file, {})
    if tt.get('moc') != timestamp:
        tt = {'moc': timestamp}
    if time.timestamp() - tt.get('luc', 0) >= DRIVE_TRY_SECONDS:
        kind, detail = try_drive()
        tt['luc'] = time.timestamp()
        tt['tam'] = tt.get('tam', 0) + 1 if kind == 'tam' else 0
        if kind == 'token':
            tt['cau'] = f'máy chủ hết quyền vào Google Drive ({detail}) — sao lưu và đưa tệp kho lên Drive đang dừng; {REISSUE_METHOD}'
        elif kind == 'on':
            tt['cau'] = None
        elif tt['tam'] >= DRIVE_TRY_REPEAT and not tt.get('cau'):
            tt['cau'] = f'gọi thử Google Drive hỏng {tt["tam"]} lượt liền ({detail}) — mạng của máy chủ hoặc Google'
        write_json(file, tt)
    return tt.get('cau')


def remind_token(env, time):
    """Nhắc trước hạn: token cấp từ NHAC_TOKEN_NGAY ngày (giờ sửa file token) → một tin ntfy mỗi ngày. Không phải vấn đề: không vào
    Healthchecks. NHAC_TOKEN_DRIVE=0 (app OAuth đã In production) thì thôi."""
    if env.get('NHAC_TOKEN_DRIVE') == '0' or not TOKEN_FILE.is_file():
        return
    age = (time.timestamp() - TOKEN_FILE.stat().st_mtime) / 86400
    file = TT_FOLDER / 'nhac_token_drive.json'
    if age < TOKEN_REMIND_DAYS or time.timestamp() - read_json(file, {}).get('luc', 0) < 86400:
        return
    write_json(file, {'luc': time.timestamp()})
    send_ntfy(env, 'Bá Nin: token Google Drive sắp hết hạn',
             f'token Drive của máy chủ đã cấp {int(age)} ngày; app OAuth còn ở Testing thì Google hủy sau 7 ngày — {REISSUE_METHOD}. App đã '
             'In production thì đặt NHAC_TOKEN_DRIVE=0 trong /etc/banin/van_hanh.env', item=3, card=('hourglass',))


def backlog():
    """(số việc thường, số việc nhắm máy chờ quá VIEC_CHO_PHUT phút mà không máy nhận được nào đang làm — việc hẹn giờ tính từ giờ hẹn —,
    số việc đang làm đã quá hạn thuê, tên các máy được nhắm); không hỏi được CSDL hay câu trả lời lạ → None."""
    try:
        d = _psql(SQL_BACKLOG)
    except (OSError, subprocess.CalledProcessError):
        return None
    if len(d) != 1 or len(d[0]) != 4 or not all(x.isascii() and x.isdigit() for x in d[0][:3]):
        return None
    return int(d[0][0]), int(d[0][1]), int(d[0][2]), d[0][3]


def waiting_image_job():
    """Số việc ảnh chờ quá ANH_CHO_GIO giờ; không hỏi được CSDL hay câu trả lời lạ → None."""
    try:
        d = _psql(SQL_WAITING_IMAGE_JOB)
    except (OSError, subprocess.CalledProcessError):
        return None
    if len(d) != 1 or len(d[0]) != 2 or d[0][1] != 'anh' or not (d[0][0].isascii() and d[0][0].isdigit()):
        return None
    return int(d[0][0])


# ---------- số đo theo tuyến (PC-1): cửa ghi xuống PostgreSQL (so_do_tuyen / so_do_meta); ảnh tệp cũ chỉ còn là đường lui ----------
def _is_int(x):
    return type(x) is int and x >= 0


def _is_number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def _metrics_row(x):
    """[số, 5xx, chậm, tổng ms, lớn nhất ms] → list (hai số cuối float) | None khi sai dạng."""
    if not (isinstance(x, list) and len(x) == 5 and all(_is_int(v) for v in x[:3]) and all(_is_number(v) for v in x[3:])):
        return None
    return [x[0], x[1], x[2], float(x[3]), float(x[4])]


def _metrics_table(x):
    """{mẫu tuyến: dòng} → dict đã chuẩn | None khi có dòng sai dạng."""
    if not isinstance(x, dict):
        return None
    out = {}
    for k, v in x.items():
        d = _metrics_row(v)
        if d is None:
            return None
        out[k] = d
    return out


def _metrics_stamp(d):
    """Phần nhận ra tiến trình {pid, tu_luc, tu_choi, tuyen} của ảnh / trạng thái → dict | None."""
    if not (isinstance(d, dict) and _is_int(d.get('pid')) and _is_number(d.get('tu_luc')) and _is_int(d.get('tu_choi'))):
        return None
    route = _metrics_table(d.get('tuyen'))
    return None if route is None else {'pid': d['pid'], 'tu_luc': float(d['tu_luc']), 'tu_choi': d['tu_choi'], 'tuyen': route}


def read_metrics():
    """Ảnh số đo mới nhất của banin-api | None: chưa bật / chưa có yêu cầu nào / sai dạng — kiem-tra bỏ qua phần này.
    Đọc từ PostgreSQL (so_do_meta + so_do_tuyen — cửa ghi mỗi 60 giây, PC-1); CSDL chưa có bảng / không đọc được / hàng sai dạng
    thì về ảnh tệp cũ (TEP_SO_DO, bản Python ghi khi còn TRUNG_TAM_SO_DO_TEP)."""
    try:
        meta = _psql("SELECT pid, tu_luc, tu_choi FROM so_do_meta WHERE khoa = 'chinh'")
        if meta:
            pid, from_time, tu_choi = meta[0]
            route = {d[0]: [int(d[1]), int(d[2]), int(d[3]), float(d[4]), float(d[5])]
                     for d in _psql('SELECT tuyen, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms FROM so_do_tuyen '
                                    f'WHERE tu_luc = {float(from_time)} ORDER BY tong_ms DESC, tuyen ASC')}
            image = _metrics_stamp({'pid': int(pid), 'tu_luc': float(from_time), 'tu_choi': int(tu_choi), 'tuyen': route})
            if image is not None:
                return image
    except Exception:          # CSDL chưa lên / chưa chạy migration / hàng sai dạng: về tệp cũ, không làm hỏng kiem-tra
        pass
    return _metrics_stamp(read_json(METRICS_FILE, None))


def read_metrics_status():
    """Trạng thái kiem-tra giữ (THU_MUC_TT/so_do.json): ảnh lần trước + số cộng dồn tuần này (cong) + bảng tuần trước | None."""
    d = read_json(TT_FOLDER / 'so_do.json', None)
    tt = _metrics_stamp(d)
    if tt is None or not isinstance(d.get('tuan'), str) or (port := _metrics_table(d.get('cong'))) is None:
        return None
    tt['tuan'], tt['cong'] = d['tuan'], port
    tr = d.get('tuan_truoc')
    if isinstance(tr, dict) and isinstance(tr.get('tuan'), str) and isinstance(tr.get('bang'), list):
        table = [[r[0], *x] for r in tr['bang'] if isinstance(r, list) and len(r) == 6 and isinstance(r[0], str)
                and (x := _metrics_row(r[1:])) is not None]
        if len(table) == len(tr['bang']):
            tt['tuan_truoc'] = {'tuan': tr['tuan'], 'bang': table}
    return tt


def monday(time):
    """Ngày thứ Hai (giờ Việt Nam) của tuần chứa `luc` — 'yyyy-mm-dd'."""
    from datetime import timedelta
    d = (time + timedelta(hours=7)).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def weekly_table(port):
    """SO_TUYEN_TUAN tuyến tốn nhiều thời gian nhất (tổng ms, cùng thì theo tên) → [[tuyến, số, 5xx, chậm, tổng ms, lớn nhất ms]]."""
    return [[t, *d] for t, d in sorted(port.items(), key=lambda kv: (-kv[1][3], kv[0]))[:WEEKLY_ROUTE_COUNT]]


def _ms(x):
    return int(x + 0.5)


def table_message(table):
    return [f'{i}. {t} — {number} lần, tb {_ms(total / number) if number else 0} ms, lớn nhất {_ms(big)} ms, chậm {slow}, 5xx {error}'
            for i, (t, number, error, slow, total, big) in enumerate(table, 1)]


def _vn_date(iso):
    y, m, d = iso.split('-') if iso.count('-') == 2 else ('', '', iso)
    return f'{d}/{m}/{y}' if y else iso


def _threshold(env, k):
    v = env.get(k)
    return int(v) if v is not None and v.isascii() and v.isdigit() else METRICS_THRESHOLD[k]


def metrics_check(env, time):
    """kiem-tra đọc số đo (PC-1): so ảnh TEP_SO_DO với ảnh lần trước (cùng tiến trình — pid + tu_luc — thì trừ; khác thì cả ảnh là phần
    mới) → lỗi 5xx / 503 của cổng phiên CSDL từ lần kiểm trước vượt ngưỡng (van_hanh.env SO_DO_5XX, SO_DO_TU_CHOI; 0 = không báo) thì
    báo; cộng phần mới vào số của tuần (thứ Hai giờ Việt Nam). Sang tuần mới: gửi ntfy bảng SO_TUYEN_TUAN tuyến chậm nhất tuần trước,
    giữ bảng đó (`banin-van-hanh tuyen-cham` in). Lần đầu (chưa có trạng thái): chỉ ghi mốc, không báo. → {khóa: câu}."""
    cur = read_metrics()
    if cur is None:
        return {}
    tt = read_metrics_status()
    week = monday(time)
    vd = {}
    new = {**cur, 'tuan': week, 'cong': {}}
    if tt is not None:
        if 'tuan_truoc' in tt:
            new['tuan_truoc'] = tt['tuan_truoc']
        port = tt['cong']
        if tt['tuan'] != week:
            if port:
                table = weekly_table(port)
                send_ntfy(env, f'Bá Nin: {len(table)} tuyến chậm nhất tuần từ {_vn_date(tt["tuan"])}',
                         '\n'.join(table_message(table)) + '\n' + SLOW_QUERY_MESSAGE, item=2, card=('bar_chart',))
                new['tuan_truoc'] = {'tuan': tt['tuan'], 'bang': table}
            port = {}
        shared = tt['pid'] == cur['pid'] and tt['tu_luc'] == cur['tu_luc']
        error, many = 0, None
        for t, c in cur['tuyen'].items():
            p = tt['tuyen'].get(t, [0, 0, 0, 0.0, 0.0]) if shared else [0, 0, 0, 0.0, 0.0]
            d = [max(c[i] - p[i], 0) for i in range(3)]
            if d[0] == 0:
                continue
            w = port.setdefault(t, [0, 0, 0, 0.0, 0.0])
            w[0], w[1], w[2] = w[0] + d[0], w[1] + d[1], w[2] + d[2]
            w[3] = w[3] + max(c[3] - p[3], 0.0)
            w[4] = max(w[4], c[4])
            error += d[1]
            if d[1] and (many is None or d[1] > many[1]):
                many = (t, d[1])
        new['cong'] = port
        tu_choi = max(cur['tu_choi'] - (tt['tu_choi'] if shared else 0), 0)
        n5, ntc = _threshold(env, 'SO_DO_5XX'), _threshold(env, 'SO_DO_TU_CHOI')
        if n5 and error >= n5:
            vd['so_do_5xx'] = (f'{error} yêu cầu lỗi 5xx từ lần kiểm trước, nhiều nhất {many[0]} ({many[1]}) — journalctl -u banin-api, '
                               'tìm theo mã yêu cầu')
        if ntc and tu_choi >= ntc:
            vd['so_do_tu_choi'] = (f'{tu_choi} yêu cầu bị trả 503 vì hết chỗ phiên CSDL từ lần kiểm trước — máy chủ quá tải '
                                   '(TRUNG_TAM_YEU_CAU_CUNG_LUC, sudo banin-van-hanh dang-chay)')
    write_json(TT_FOLDER / 'so_do.json', new)
    return vd


def slow_route(in_ra=print):
    """`tuyen-cham`: bảng tuyến chậm nhất tuần trước (đã gửi ntfy) và tuần này tới lần kiem-tra gần nhất."""
    tt = read_metrics_status()
    if tt is None:
        in_ra('Chưa có số đo — cửa ghi số đo xuống PostgreSQL mỗi 60 giây (so_do_tuyen / so_do_meta); '
              'kiem-tra (5 phút / lần) gom số theo tuần (docs/quan-tri-may-chu.md mục 4)')
        return 0
    all = [('Tuần trước, từ', tt['tuan_truoc']['tuan'], tt['tuan_truoc']['bang'])] if 'tuan_truoc' in tt else []
    for receive, week, table in [*all, ('Tuần này (tới lần kiem-tra gần nhất), từ', tt['tuan'], weekly_table(tt['cong']))]:
        in_ra(f'{receive} {_vn_date(week)}:')
        for d in table_message(table) or ['(chưa có yêu cầu nào)']:
            in_ra(f'  {d}')
    in_ra(SLOW_QUERY_MESSAGE)
    return 0


def check_all(env):
    """{khóa: câu} các vấn đề lúc này."""
    vd = {}
    for unit in SERVICE:
        if not _activity(unit):
            vd[f'dv:{unit}'] = f'dịch vụ {unit} không chạy'
    if subprocess.run(['pg_isready', '-q']).returncode != 0:
        vd['dv:postgresql'] = 'PostgreSQL không nhận kết nối'
    else:
        ton = backlog() or (0, 0, 0, '')
        if ton[0]:
            vd['viec_cho'] = (f'{ton[0]} việc chờ quá {JOB_WAIT_MINUTES} phút chưa máy nào nhận, không máy nào đang làm việc — máy thợ / '
                              'banin-tho có đang chạy không? (sudo banin-van-hanh dang-chay)')
        if ton[1]:
            vd['viec_cho_nham'] = (f'{ton[1]} việc chờ quá {JOB_WAIT_MINUTES} phút nhắm máy {ton[3]} — chỉ máy đó nhận được, máy đó có đang '
                                   'bật không?')
        if ton[2]:
            vd['viec_het_thue'] = (f'{ton[2]} việc đang làm đã hết hạn thuê — máy đang làm mất liên lạc; quá 30 phút sau hạn thuê thì '
                                   'banin-tho trả việc về hàng đợi (banin-tho có đang chạy không?)')
        if image := waiting_image_job():
            vd['viec_anh_cho'] = (f'{image} việc ảnh / OCR chờ máy thợ quá {IMAGE_WAIT_HOURS} giờ, không máy nào đang làm việc ảnh — ảnh trang chưa '
                                  'được xử lý; máy thợ (banin-tho) có đang bật không?')
    try:
        if not _get_json('http://127.0.0.1:8600/api/v1/suc-khoe', 5).get('ok'):
            vd['api'] = 'API trả lời nhưng báo không ổn (CSDL?)'
    except Exception as e:  # noqa: BLE001 — mọi kiểu hỏng đều là "API không trả lời"
        vd['api'] = f'API trong máy không trả lời ({type(e).__name__})'
    name_region = env.get('TEN_MIEN')
    if name_region:
        try:
            _get_json(f'https://{name_region}/api/v1/suc-khoe', 15)
        except Exception as e:  # noqa: BLE001
            vd['https'] = f'https://{name_region} không trả lời ({type(e).__name__})'
        try:
            remaining = certificate_days_left(name_region)
            if remaining < CERTIFICATE_DATE:
                vd['chung_thu'] = f'chứng thư HTTPS còn {remaining:.0f} ngày — Caddy không gia hạn được (journalctl -u caddy)'
        except Exception:  # noqa: BLE001 — đã báo ở 'https'
            pass
    pt = disk_percent('/')
    if gate_is_on() and not _activity('banin-cua'):
        vd['cua'] = ('cửa Rust (banin-cua) không chạy — Caddy tự gửi thẳng sang Python (journalctl -u banin-cua; tắt hẳn: '
                     'sudo banin-van-hanh rust tat cua)')
    if pt >= DISK_THRESHOLD[0]:
        vd['dia'] = f'đĩa đã dùng {pt}%' + (' — SẮP ĐẦY' if pt >= DISK_THRESHOLD[1] else '')
    message = evaluate_backup(read_json(TT_FOLDER / 'sao_luu.json', {}), now())
    if message:
        vd['sao_luu'] = message
    message = evaluate_restore_test(read_json(TT_FOLDER / 'thu_khoi_phuc.json', {}), now())
    if message:
        vd['thu_khoi_phuc'] = message
    message = evaluate_key(env)
    if message:
        vd['khoa'] = message
    if read_env(TT_ENV_FILE).get('TRUNG_TAM_KHO_DRIVE_TOKEN'):
        n = not_on_drive()
        if n:
            vd['kho_drive'] = f'{n} tệp kho chưa lên Drive quá {DRIVE_TOUCH_HOURS} giờ (journalctl -u banin-kho-drive)'
    message = evaluate_backup_copy(FILE_STORE, now())
    if message:
        vd['ban_sao'] = message
    message = check_drive_token(now())
    if message:
        vd['token_drive'] = message
    vd.update(metrics_check(env, now()))
    broken = broken_unit()
    if broken:
        vd['hong'] = 'đơn vị systemd hỏng: ' + ', '.join(broken)
    return vd


def validate_all(env):
    time = now()
    vd = check_all(env)
    file_tt = TT_FOLDER / 'canh_bao.json'
    new, info = evaluate_report(read_json(file_tt, {}), vd, time)
    write_json(file_tt, new)
    for kind, _, message in info:
        if kind == 'het':
            send_ntfy(env, 'Bá Nin: đã ổn lại', message, item=3, card=('white_check_mark',))
        else:
            send_ntfy(env, 'Bá Nin: máy chủ có chuyện' + (' (vẫn còn)' if kind == 'con' else ''), message, item=4, card=('warning',))
    if 'token_drive' not in vd:
        remind_token(env, time)
    call_healthchecks(env, '; '.join(vd.values()) if vd else None)
    print('ổn' if not vd else '; '.join(vd.values()))
    return vd


def running():
    job = _psql("select id, loai, tien_do, coalesce(thong_bao, ''), han_thue from viec where trang_thai = 'dang_lam' order by id")
    connection = subprocess.run(['ss', '-Htn', 'state', 'established', '( sport = :8600 )'], capture_output=True, text=True).stdout
    number = len([d for d in connection.splitlines() if d.strip()])
    for v in job:
        print(f'việc #{v[0]} {v[1]} đang làm {v[2]}% — {v[3]} (hạn thuê {v[4]})')
    print(f'{len(job)} việc đang làm; {number} kết nối đang mở vào API (app đang nghe sự kiện tự nối lại sau khi chạy lại)')
    return 2 if job else 0


# ---------- phần Rust (docs/quan-tri-may-chu.md mục 7) ----------
# /opt/banin/rust/<bản>/  mỗi bản một thư mục (tên = 12 ký tự đầu commit nguồn; phu-<sha256> cho một nhị phân gửi bằng dua_len --rust)
#                 hien_tai → bản đang dùng, truoc → bản trước (rust lui); banin-phu-phan-loai → hien_tai/… (đường cũ trung_tam/phan_loai_sheet)
# /etc/banin/rust.env      biến của banin-api / banin-tho (EnvironmentFile đọc sau trung_tam.env): đường dẫn trỏ hien_tai, công tắc trống
RUST_ROOT = Path('/opt/banin/rust')
RUST_ENV_FILE = Path('/etc/banin/rust.env')
ROUTE_GATE_FILE = Path('/etc/banin/cua_tuyen.txt')
CADDYFILE = Path('/etc/caddy/Caddyfile')
APP = Path('/opt/banin/app')
PY_MACHINE = '/opt/banin/venv/bin/python'          # Python 3.12 của máy chủ — module banin_loi phải nạp được bằng chính nó
PORT_API, PORT_OF = 8600, 8602
CURRENT, BEFORE = 'hien_tai', 'truoc'
BINARY = {'banin': 0o755, 'banin-may-chu': 0o755, 'banin-phu-phan-loai': 0o755, 'libbanin_loi.so': 0o644}   # = dua_len.BO_RUST
# phần → (tệp trong bản Rust, biến công tắc trong rust.env, giá trị bật mặc định, dịch vụ phải khởi động lại khi đổi)
RUST_PART = {
    'phu': ('banin-phu-phan-loai', 'TRUNG_TAM_PHU_RUST', None, ('banin-api',)),
    'lenh': ('banin', 'BANIN_LENH_RUST', 'buoc-0', ('banin-tho',)),
    'loi': ('libbanin_loi.so', 'BANIN_LOI_RUST', 'so', ('banin-api', 'banin-tho')),
    'don': ('libbanin_loi.so', 'BANIN_DON_RUST', 'so', ('banin-api', 'banin-tho')),
    'cua': ('banin-may-chu', None, None, ('banin-cua', 'caddy')),
    'quan-tri': ('banin-may-chu', 'BANIN_QUAN_TRI_RUST', '1', ()),     # lệnh banin-quan-tri (vỏ đọc công tắc mỗi lần chạy)
    'viec': ('banin-may-chu', 'BANIN_VIEC_RUST', '1', ('banin-tho',)),  # vòng nhận việc của banin-tho (vỏ banin-lam-viec)
    'lich': ('banin-may-chu', 'BANIN_LICH_RUST', '1', ()),              # lượt 23:00 Báo cáo ngày (vỏ banin-lich-nen, mỗi lượt đọc lại)
}
RUST_ENV_KEY = ('TRUNG_TAM_PHU_RUST', 'BANIN_LENH_RUST_TEP', 'BANIN_LENH_RUST', 'BANIN_LOI_RUST_TEP', 'BANIN_LOI_RUST', 'BANIN_DON_RUST',
                 'BANIN_QUAN_TRI_RUST', 'BANIN_VIEC_RUST', 'BANIN_LICH_RUST')
RUST_ENV_STAMP = """# Phần Rust của banin-api / banin-tho (docs/quan-tri-may-chu.md mục 7) — systemd đọc SAU trung_tam.env, dòng ở đây thắng.
# Đổi bằng: sudo banin-van-hanh rust bat|tat <phu|lenh|loi|don|quan-tri|viec|lich> (tự khởi động lại đúng dịch vụ). Công tắc trống = bản Python;
# TRUNG_TAM_PHU_RUST=0 = phủ danh sách phân loại bằng Python. Đường dẫn luôn trỏ /opt/banin/rust/hien_tai (rust lui đổi bản).
"""
DEFAULT_ROUTE_GATE = """# Công tắc từng tuyến của cửa Rust (rust/README.md mục Cửa máy chủ) — cửa đọc lại trong một giây, không khởi động lại.
# Mỗi dòng: [python | so | rust] <tuyến>, * = mọi tuyến, dòng đích danh thắng *. so = Python trả lời, Rust chạy kèm rồi ghi chỗ lệch.
so *
"""
CADDY_PY_LINE = f'\treverse_proxy 127.0.0.1:{PORT_API}'
CADDY_GATE_BLOCK = f"""\t# banin-cua: bật bằng `banin-van-hanh rust bat cua`, tắt bằng `banin-van-hanh rust tat cua` (docs/quan-tri-may-chu.md mục 7).
\t# Cửa ({PORT_OF}) chết hay không qua kiểm sức khỏe thì Caddy tự gửi thẳng sang Python ({PORT_API}).
\treverse_proxy 127.0.0.1:{PORT_OF} 127.0.0.1:{PORT_API} {{
\t\tlb_policy first
\t\tlb_try_duration 5s
\t\tfail_duration 30s
\t\thealth_uri /api/v1/suc-khoe
\t\thealth_interval 5s
\t\thealth_timeout 3s
\t}}
\t# hết banin-cua"""
PY_LINE_PATTERN = re.compile(rf'^[ \t]*reverse_proxy 127\.0\.0\.1:{PORT_API}[ \t]*$', re.M)
GATE_BLOCK_PATTERN = re.compile(r'^[ \t]*# banin-cua:.*?# hết banin-cua[ \t]*$', re.M | re.S)
# nạp module banin_loi như scripts/loi_rust.nap, in phiên bản Python + số hàm
MODULE_LOAD_CODE = ("import importlib.machinery as M, importlib.util as U, sys\n"
                 "assert sys.version_info >= (3, 12), 'cần Python 3.12+ (abi3-py312)'\n"
                 "t = sys.argv[1]\n"
                 "s = U.spec_from_file_location('banin_loi', t, loader=M.ExtensionFileLoader('banin_loi', t))\n"
                 "m = U.module_from_spec(s)\n"
                 "s.loader.exec_module(m)\n"
                 "print('Python %d.%d.%d' % sys.version_info[:3], len([k for k in dir(m) if not k.startswith('_')]), 'hàm')\n")


def _read_link(p):
    """Tên đích của liên kết mềm p (tương đối trong RUST_GOC), None khi không phải liên kết."""
    return os.readlink(p) if os.path.islink(p) else None


def _delete_link(p):
    try:
        os.unlink(p)
    except (IsADirectoryError, PermissionError):
        os.rmdir(p)          # Windows: liên kết tới thư mục xóa bằng rmdir


def _set_link(p, target):
    """p → dich, đổi một lần (liên kết tạm rồi rename): tiến trình đang đọc không bao giờ thấy p thiếu.
    Windows không rename đè lên liên kết thư mục đang có (WinError 5, Kiểm tổng #737 trên máy CI hosted
    tạo được symlink thật) nên ở đó xóa liên kết cũ rồi mới rename; Linux giữ nguyên rename nguyên tử."""
    p = Path(p)
    temp = p.with_name(f'.{p.name}.tmp')
    if os.path.lexists(temp):
        _delete_link(temp)
    os.symlink(target, temp, target_is_directory=(p.parent / target).is_dir())
    try:
        os.replace(temp, p)
    except OSError:
        if os.name != 'nt' or not os.path.lexists(p):
            raise
        _delete_link(p)
        os.replace(temp, p)


def rust_version(name=CURRENT):
    """Thư mục thật của bản Rust mà liên kết `ten` (hien_tai | truoc) trỏ tới; None khi chưa có."""
    target = _read_link(RUST_ROOT / name)
    return RUST_ROOT / target if target and (RUST_ROOT / target).is_dir() else None


def _is_root():
    return hasattr(os, 'geteuid') and os.geteuid() == 0


def _private_permission(p, mode=0o640):
    """root:banin, chế độ mode (file cấu hình dịch vụ đọc qua nhóm banin) — chỉ khi đang là root."""
    os.chmod(p, mode)
    if _is_root():
        shutil.chown(p, 'root', 'banin')


def write_file(p, place_build, mode=0o640):
    p = Path(p)
    temp = p.with_name(f'.{p.name}.tmp')
    temp.write_text(place_build, encoding='utf-8', newline='\n')
    _private_permission(temp, mode)
    os.replace(temp, p)


def write_sha(d):
    """SHA256SUMS (dạng sha256sum) của mọi file trong thư mục bản d."""
    d = Path(d)
    row = [f'{file_sha256(p)}  {p.relative_to(d).as_posix()}' for p in sorted(d.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS']
    (d / 'SHA256SUMS').write_text(''.join(x + '\n' for x in row), encoding='utf-8', newline='\n')


def check_sha(d):
    """Các câu lỗi khi so file trong d với d/SHA256SUMS (trống = khớp). Đường dẫn tuyệt đối / có '..' là lỗi."""
    d, error = Path(d), []
    try:
        row = (d / 'SHA256SUMS').read_text(encoding='utf-8').splitlines()
    except OSError:
        return ['thiếu SHA256SUMS']
    if not any(x.strip() for x in row):
        return ['SHA256SUMS trống']
    for x in row:
        if not x.strip():
            continue
        m = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', x.strip())
        if not m or m.group(2).startswith('/') or '..' in m.group(2).split('/'):
            error.append(f'dòng SHA256SUMS lạ: {x[:80]}')
            continue
        p = d / m.group(2)
        if not p.is_file():
            error.append(f'thiếu {m.group(2)}')
        elif file_sha256(p) != m.group(1):
            error.append(f'{m.group(2)} lệch sha256')
    return error


def _set_version_permission(d):
    for p in [d, *Path(d).rglob('*')]:
        os.chmod(p, 0o755 if p.is_dir() else BINARY.get(p.name if p.parent == Path(d) else '', 0o644))


def rust_env(old):
    """Nội dung rust.env: đường dẫn luôn trỏ bản hien_tai; công tắc giữ như cu. Phủ danh sách phân loại bật như trước nay (có nhị phân
    thì dùng) trừ khi cu đặt TRUNG_TAM_PHU_RUST=0; công tắc khác mặc định trống (bản Python)."""
    def ht(file):
        return (RUST_ROOT / CURRENT / file).as_posix()
    return {'TRUNG_TAM_PHU_RUST': '0' if old.get('TRUNG_TAM_PHU_RUST') == '0' else ht('banin-phu-phan-loai'),
            'BANIN_LENH_RUST_TEP': ht('banin'), 'BANIN_LENH_RUST': old.get('BANIN_LENH_RUST', ''),
            'BANIN_LOI_RUST_TEP': ht('libbanin_loi.so'), 'BANIN_LOI_RUST': old.get('BANIN_LOI_RUST', ''),
            'BANIN_DON_RUST': old.get('BANIN_DON_RUST', ''), 'BANIN_QUAN_TRI_RUST': old.get('BANIN_QUAN_TRI_RUST', ''),
            'BANIN_VIEC_RUST': old.get('BANIN_VIEC_RUST', ''), 'BANIN_LICH_RUST': old.get('BANIN_LICH_RUST', '')}


def old_switch():
    """Công tắc đang đặt: rust.env; chưa có rust.env thì các dòng Rust trong trung_tam.env (để không âm thầm tắt / bật gì)."""
    if RUST_ENV_FILE.is_file():
        return read_env(RUST_ENV_FILE)
    return {k: v for k, v in read_env(TT_ENV_FILE).items() if k in RUST_ENV_KEY}


def write_rust_env(gt):
    """Ghi rust.env (một lần đổi tên): các khóa KHOA_RUST_ENV theo gt; dòng khác đã có trong file (người thêm tay) giữ nguyên."""
    add = [(k, v) for k, v in read_env(RUST_ENV_FILE).items() if k not in RUST_ENV_KEY]
    write_file(RUST_ENV_FILE, RUST_ENV_STAMP + ''.join(f'{k}={v}\n' for k, v in [*((k, gt[k]) for k in RUST_ENV_KEY), *add]))


def _import_one_file(p):
    """Bố cục trước 23/11/2026 (một file /opt/banin/rust/banin-phu-phan-loai) → thư mục bản phu-<sha256>. → tên bản."""
    sha = file_sha256(p)
    d = RUST_ROOT / f'phu-{sha[:12]}'
    d.mkdir(exist_ok=True)
    os.replace(p, d / 'banin-phu-phan-loai')
    (d / 'NGUON').write_text(f'phu={sha}\nghi_chu=dua_len --rust, trước 23/11/2026\n', encoding='utf-8', newline='\n')
    write_sha(d)
    _set_version_permission(d)
    return d.name


def prepare_rust(in_ra=print):
    """Chạy lại được (cap_nhat.sh gọi mỗi lần đổi bản): chuyển bố cục cũ, liên kết đường cũ của phủ phân loại, ghi rust.env — đường dẫn mới,
    công tắc giữ nguyên. Lần đầu lấy công tắc đã đặt trong trung_tam.env (nếu có) để rust.env không âm thầm tắt / bật gì."""
    RUST_ROOT.mkdir(parents=True, exist_ok=True)
    old_file = RUST_ROOT / 'banin-phu-phan-loai'
    if old_file.is_file() and not os.path.islink(old_file) and rust_version() is None:
        name = _import_one_file(old_file)
        if (RUST_ROOT / 'banin-phu-phan-loai.cu').is_file():
            _set_link(RUST_ROOT / BEFORE, _import_one_file(RUST_ROOT / 'banin-phu-phan-loai.cu'))
        _set_link(RUST_ROOT / CURRENT, name)
        in_ra(f'rust: chuyển nhị phân phủ phân loại sang bố cục mới — bản {name}')
    if os.path.islink(old_file) or not os.path.lexists(old_file):
        _set_link(old_file, f'{CURRENT}/banin-phu-phan-loai')
    write_rust_env(rust_env(old_switch()))


def change_version(name):
    """hien_tai → ten, truoc → bản vừa thôi dùng; bỏ các bản khác."""
    old = _read_link(RUST_ROOT / CURRENT)
    if old and old != name and (RUST_ROOT / old).is_dir():
        _set_link(RUST_ROOT / BEFORE, old)
    _set_link(RUST_ROOT / CURRENT, name)
    keep = {name, _read_link(RUST_ROOT / BEFORE)}
    for d in RUST_ROOT.iterdir():
        if d.is_dir() and not os.path.islink(d) and not d.name.startswith('.') and d.name not in keep:
            shutil.rmtree(d)


def _run_banin(command, env_add=None, cwd=None, timeout=120):
    """Chạy như dịch vụ: bằng người dùng banin khi đang là root, biến môi trường truyền qua `env` (runuser không giữ hết)."""
    env_add = env_add or {}
    if _is_root():
        command, env = ['runuser', '-u', 'banin', '--', 'env', *(f'{k}={v}' for k, v in env_add.items()), *command], None
    else:
        env = {**os.environ, **env_add}
    return subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, cwd=cwd, env=env)


def _result(command, **kw):
    """(đạt, chi tiết) của một lần chạy thử — mã thoát 0 là đạt."""
    try:
        r = _run_banin(command, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f'không chạy được: {type(e).__name__} {e}'[:300]
    out = ((r.stdout or '').strip().splitlines() or [''])[-1]
    if r.returncode != 0:
        return False, f'thoát mã {r.returncode}: {((r.stderr or "").strip() or out)[-300:]}'
    return True, out[:200]


def _get(url, limit=2):
    """(mã HTTP, header) của GET url; (None, {}) khi không nối được."""
    import http.client
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=limit) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {})
    except (OSError, ValueError, http.client.HTTPException):
        # máy ở đầu kia nhận kết nối rồi đóng / trả dòng không phải HTTP (BadStatusLine — không phải OSError):
        # coi như không trả lời, như bản Rust (lay trả None với mọi lỗi không có phản hồi)
        return None, {}


def wait_health(port, seconds=20, language=0.5):
    for _ in range(max(1, int(seconds / language))):
        if _get(f'http://127.0.0.1:{port}/api/v1/suc-khoe')[0] == 200:
            return True
        time.sleep(language)
    return False


def try_gate(f, ma=APP):
    """Bật thử banin-may-chu ở một cổng trống, đứng trước API đang chạy (8600): /api/v1/suc-khoe (Python trả lời qua cửa) phải 200,
    /api/v1/web/ban do Rust trả lời. → (đạt, chi tiết). API không chạy (máy đang dựng lần đầu) thì bỏ qua, coi như đạt."""
    import signal
    if _get(f'http://127.0.0.1:{PORT_API}/api/v1/suc-khoe')[0] is None:
        return True, f'bỏ qua — API {PORT_API} không chạy'
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    tm = Path(tempfile.mkdtemp(prefix='banin_cua_'))
    try:
        tm.chmod(0o755)
        route = tm / 'cua_tuyen.txt'
        route.write_text('python *\nrust GET /api/v1/web/ban\n', encoding='utf-8')
        route.chmod(0o644)
        env = {**read_env(TT_ENV_FILE), 'BANIN_CUA_TUYEN': str(route), 'TZ': 'Asia/Ho_Chi_Minh', 'HOME': '/var/lib/banin'}
        command = [str(f), '--dia-chi', '127.0.0.1', '--cong', str(port), '--python', f'http://127.0.0.1:{PORT_API}']
        if _is_root():
            # biến (trung_tam.env có khóa) qua môi trường — runuser giữ, như banin-quan-tri trong cap_nhat.sh — không qua dòng
            # lệnh: /proc/<pid>/cmdline của runuser người dùng nào trên máy cũng đọc được suốt lúc chạy thử
            command = ['runuser', '-u', 'banin', '--', *command]
        log = tm / 'nhat_ky.txt'          # ra file, không ra ống: ống đầy thì cửa đứng
        with open(log, 'wb') as nk:
            p = subprocess.Popen(command, cwd=ma, stdout=nk, stderr=nk, start_new_session=True, env={**os.environ, **env})
        try:
            if not wait_health(port, 15):
                return False, f'không trả lời /api/v1/suc-khoe ở cổng {port} sau 15 giây'
            ma_web, header = _get(f'http://127.0.0.1:{port}/api/v1/web/ban')
            user = {k.lower(): v for k, v in header.items()}.get('x-banin-cua') or 'python'
            return True, f'suc-khoe 200 qua cửa; /api/v1/web/ban {ma_web} ({user} trả lời)'
        finally:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
            if p.returncode not in (0, -signal.SIGTERM):
                print(f'  banin-may-chu thoát mã {p.returncode}: {log.read_text(encoding="utf-8", errors="replace").strip()[-300:]}')
    finally:
        shutil.rmtree(tm, ignore_errors=True)


def check_rust(d, ma=APP, only=None, in_ra=print):
    """Chạy thử các nhị phân của thư mục bản d (chi: chỉ những tệp này) bằng người dùng banin → [câu lỗi] (trống = đạt). Tệp không có
    trong bản thì bỏ qua (bản cũ chỉ có phủ phân loại)."""
    d, ma, error = Path(d), Path(ma), []

    def ket(name, result):
        land, detail = result
        in_ra(f'  {name:<30} {"đạt" if land else "HỎNG"}{" — " + detail if detail else ""}')
        if not land:
            error.append(f'{name}: {detail}')

    def co(file):
        return (only is None or file in only) and (d / file).is_file()
    in_ra(f'Bản Rust {d.name}: ' + (', '.join(f'{k} {v[:12]}' for k, v in read_env(d / 'NGUON').items()) or 'không có NGUON'))
    if (d / 'SHA256SUMS').is_file():
        wrong = check_sha(d)
        ket('sha256', (not wrong, '; '.join(wrong[:3])))
    if co('banin'):
        for ts in (['--help'], ['buoc-0', '--help']):
            ket('banin ' + ' '.join(ts), _result([str(d / 'banin'), *ts], env_them={'BANIN_GOC': str(ma)}, cwd=ma))
    if co('banin-phu-phan-loai'):
        ket('banin-phu-phan-loai (thu_rust)', _result([PY_MACHINE, '-X', 'utf8', str(ma / 'trung_tam' / 'trien_khai' / 'thu_rust.py'),
                                                        str(d / 'banin-phu-phan-loai')], cwd=ma))
    if co('libbanin_loi.so'):
        number = str(d / 'libbanin_loi.so')
        ket('libbanin_loi.so: nạp', _result([PY_MACHINE, '-I', '-c', MODULE_LOAD_CODE, number]))
        if (d / 'ca' / 'ca.py').is_file():
            ket('libbanin_loi.so: ca.py so', _result([PY_MACHINE, '-X', 'utf8', str(d / 'ca' / 'ca.py'), 'so', number], timeout=900))
    if co('banin-may-chu'):
        ket('banin-may-chu (cổng thử)', try_gate(d / 'banin-may-chu', ma))
    return error


def install_rust(source, sha256=None, ma=APP, in_ra=print):
    """Cài bộ Rust gửi kèm (cap_nhat.sh): kiểm sha256 → dựng bản ở .moi (gửi một nhị phân: mượn phần còn lại của bản đang dùng) →
    chạy thử bằng người dùng banin → hien_tai trỏ bản mới, truoc trỏ bản cũ. Hỏng ở bước nào thì dừng (SystemExit), bản đang dùng còn
    nguyên. → tên bản."""
    source = Path(source)
    if (source / 'SHA256SUMS').is_file():
        wrong = check_sha(source)
        if wrong:
            raise SystemExit('rust cai: bộ Rust gửi kèm hỏng — ' + '; '.join(wrong[:5]))
        commit = read_env(source / 'NGUON').get('commit', '')
        if not re.fullmatch(r'[0-9a-f]{12,40}', commit):
            raise SystemExit('rust cai: NGUON thiếu commit nguồn')
        missing = [t for t in BINARY if not (source / t).is_file()]
        if missing:
            raise SystemExit(f'rust cai: bộ thiếu {", ".join(missing)}')
        name = commit[:12]
    elif sha256:
        f = source / 'banin-phu-phan-loai'
        if not f.is_file() or file_sha256(f) != sha256:
            raise SystemExit('rust cai: banin-phu-phan-loai không đúng sha256 đã gửi')
        name = f'phu-{sha256[:12]}'
    else:
        raise SystemExit('rust cai: thư mục gửi kèm không có SHA256SUMS mà cũng không đưa --sha256')
    prepare_rust(in_ra)
    ht = rust_version()
    if ht is not None and ht.name == name:
        in_ra(f'rust cai: bản {name} đang dùng sẵn — giữ nguyên')
        return name
    temp = RUST_ROOT / '.moi'
    shutil.rmtree(temp, ignore_errors=True)
    if sha256 and ht is not None:
        shutil.copytree(ht, temp)
    temp.mkdir(parents=True, exist_ok=True)
    for p in sorted(source.rglob('*')):
        if p.is_file():
            (temp / p.relative_to(source)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, temp / p.relative_to(source))
    if sha256:
        source_old = (temp / 'NGUON').read_text(encoding='utf-8') if (temp / 'NGUON').is_file() else ''
        (temp / 'NGUON').write_text(source_old + f'phu={sha256}\n', encoding='utf-8', newline='\n')
    write_sha(temp)
    _set_version_permission(temp)
    in_ra(f'rust cai: chạy thử bản {name} (bản đang dùng: {ht.name if ht else "chưa có"})')
    error = check_rust(temp, ma, in_ra=in_ra)
    if error:
        shutil.rmtree(temp, ignore_errors=True)
        raise SystemExit('rust cai: chạy thử hỏng, giữ bản đang dùng — ' + '; '.join(error))
    if (RUST_ROOT / name).exists():
        shutil.rmtree(RUST_ROOT / name)
    os.replace(temp, RUST_ROOT / name)
    change_version(name)
    in_ra(f'rust cai: đang dùng bản {name}' + (f', bản trước {ht.name} (sudo banin-van-hanh rust lui)' if ht else ''))
    return name


def remaining_work():
    """Còn việc đang làm trong hàng đợi (khởi động lại banin-tho sẽ cắt ngang)? Không hỏi được CSDL thì coi như không."""
    try:
        return bool(_psql("select 1 from viec where trang_thai = 'dang_lam' limit 1"))
    except (OSError, subprocess.CalledProcessError):
        return False


def check_job(service, start_chap_job):
    """Trước khi đổi gì: sẽ khởi động lại banin-tho mà còn việc đang làm thì dừng."""
    if 'banin-tho' in service and not start_chap_job and remaining_work():
        raise SystemExit('Dừng: còn việc đang làm, khởi động lại banin-tho sẽ cắt ngang (sudo banin-van-hanh dang-chay) — chờ xong, hoặc '
                         'thêm --bat-chap-viec. Chưa đổi gì.')


def restart(service, in_ra=print):
    if service:
        run(['systemctl', 'restart', *service])
        in_ra(f'Đã khởi động lại {", ".join(service)}')


def on_value(part, value):
    file, env_name, default, _ = RUST_PART[part]
    if part == 'phu':
        if value:
            raise SystemExit('rust bat phu không nhận giá trị')
        return (RUST_ROOT / CURRENT / file).as_posix()
    gt = (value or default).replace(' ', '')
    if part == 'lenh' and not re.fullmatch(r'[a-z0-9-]+(,[a-z0-9-]+)*', gt):
        raise SystemExit(f'rust bat lenh: giá trị sai dạng "{gt}" — các lệnh cách nhau dấu phẩy, ví dụ buoc-0,tinh-trang')
    if part in ('loi', 'don') and gt not in ('1', 'so'):
        raise SystemExit(f'rust bat {part}: giá trị là 1 (bản Rust) hay so (Python trả lời, Rust chạy kèm ghi chỗ lệch), không phải "{gt}"')
    if part in ('quan-tri', 'viec', 'lich') and gt != '1':
        raise SystemExit(f'rust bat {part}: giá trị chỉ có 1 (bản Rust, dạng nó không làm thì bản Python), không phải "{gt}"')
    return gt


def gate_is_on(txt=None):
    if txt is None:
        try:
            txt = CADDYFILE.read_text(encoding='utf-8')
        except OSError:
            return False
    return bool(GATE_BLOCK_PATTERN.search(txt))


def caddy_open_gate(txt):
    if gate_is_on(txt):
        return txt
    if len(PY_LINE_PATTERN.findall(txt)) != 1:
        raise SystemExit(f'Caddyfile không có đúng một dòng "reverse_proxy 127.0.0.1:{PORT_API}" (đã sửa tay?) — không đổi Caddy')
    return PY_LINE_PATTERN.sub(lambda _: CADDY_GATE_BLOCK, txt)


def caddy_close_gate(txt):
    return GATE_BLOCK_PATTERN.sub(lambda _: CADDY_PY_LINE, txt)


def write_caddy(txt):
    """Kiểm bằng `caddy validate` rồi mới thay Caddyfile và nạp lại Caddy; nạp lại hỏng thì trả bản cũ."""
    temp = CADDYFILE.with_name(CADDYFILE.name + '.banin-moi')
    temp.write_text(txt, encoding='utf-8', newline='\n')
    shutil.copymode(CADDYFILE, temp)
    r = subprocess.run(['caddy', 'validate', '--config', str(temp), '--adapter', 'caddyfile'], capture_output=True, text=True)
    if r.returncode != 0:
        temp.unlink()
        raise SystemExit(f'Caddyfile mới không hợp lệ, giữ bản cũ: {(r.stderr or r.stdout).strip()[-400:]}')
    copy = CADDYFILE.with_name(CADDYFILE.name + '.truoc-rust')
    shutil.copy2(CADDYFILE, copy)
    os.replace(temp, CADDYFILE)
    if subprocess.run(['systemctl', 'reload', 'caddy']).returncode != 0:
        shutil.copy2(copy, CADDYFILE)
        subprocess.run(['systemctl', 'reload', 'caddy'])
        raise SystemExit('Nạp lại Caddy hỏng — đã trả Caddyfile cũ (journalctl -u caddy -n 30)')


def open_gate(in_ra=print):
    ht = rust_version()
    if ht is None or not (ht / 'banin-may-chu').is_file():
        raise SystemExit('rust bat cua: bản Rust hiện tại không có banin-may-chu — đưa lên bằng dua_len.py --rust-ci')
    if not ROUTE_GATE_FILE.exists():
        write_file(ROUTE_GATE_FILE, DEFAULT_ROUTE_GATE)
    run(['systemctl', 'enable', '-q', 'banin-cua'])
    run(['systemctl', 'restart', 'banin-cua'])
    if not wait_health(PORT_OF):
        subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
        raise SystemExit(f'Cửa không trả lời /api/v1/suc-khoe ở cổng {PORT_OF} sau 20 giây — đã tắt lại, Caddy chưa đổi '
                         '(journalctl -u banin-cua -n 50)')
    try:
        txt = CADDYFILE.read_text(encoding='utf-8')
        new = caddy_open_gate(txt)
        if new != txt:
            write_caddy(new)
    except BaseException:
        # Caddy chưa trỏ vào cửa: tắt lại, không để banin-cua bật mà không ai dùng (cai_dat.sh thấy enabled thì thử bật lại mỗi lần)
        subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
        raise
    in_ra(f'Cửa Rust đang chạy ({PORT_OF}), Caddy gửi vào cửa (cửa chết thì tự về Python {PORT_API}); công tắc tuyến: {ROUTE_GATE_FILE}')


def close_gate(in_ra=print):
    """Trả Caddy về Python TRƯỚC (ngay cả khi cửa đang hỏng), rồi mới dừng banin-cua."""
    try:
        txt = CADDYFILE.read_text(encoding='utf-8')
    except OSError:
        txt = ''
    new = caddy_close_gate(txt)
    if new != txt:
        write_caddy(new)
    subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
    in_ra(f'Caddy gửi thẳng sang Python ({PORT_API}); banin-cua đã dừng')


def change_part(part, start, value=None, start_chap_job=False, ma=APP, in_ra=print):
    """rust bat / tat <phần>: bật thì chạy thử phần đó trước; ghi rust.env; khởi động lại đúng dịch vụ."""
    if part == 'cua':
        if value:
            raise SystemExit('rust bat cua không nhận giá trị — công tắc từng tuyến ở ' + str(ROUTE_GATE_FILE))
        return open_gate(in_ra) if start else close_gate(in_ra)
    file, env_name, _, service = RUST_PART[part]
    if start:
        gt = on_value(part, value)
        ht = rust_version()
        if ht is None or not (ht / file).is_file():
            raise SystemExit(f'rust bat {part}: bản Rust hiện tại không có {file} — đưa lên bằng dua_len.py --rust-ci')
        error = check_rust(ht, ma, only={file}, in_ra=in_ra)
        if error:
            raise SystemExit(f'rust bat {part}: chạy thử hỏng, chưa bật — ' + '; '.join(error))
    else:
        gt = '0' if part == 'phu' else ''
    check_job(service, start_chap_job)
    env = rust_env(old_switch())
    env[env_name] = gt
    write_rust_env(env)
    in_ra(f'{env_name}={gt}  ({RUST_ENV_FILE})')
    restart(service, in_ra)


def rollback_rust(start_chap_job=False, in_ra=print):
    """hien_tai ↔ truoc; khởi động lại dịch vụ đang nạp phần Rust (module trong banin-api / banin-tho, cửa)."""
    ht, before = _read_link(RUST_ROOT / CURRENT), _read_link(RUST_ROOT / BEFORE)
    if not before or not (RUST_ROOT / before).is_dir():
        raise SystemExit('rust lui: không có bản trước')
    env = old_switch()
    service = ['banin-api', 'banin-tho'] if env.get('BANIN_LOI_RUST') or env.get('BANIN_DON_RUST') else []
    if env.get('BANIN_VIEC_RUST') and 'banin-tho' not in service:      # vòng nhận việc bản Rust chạy suốt trong banin-tho
        service.append('banin-tho')
    if _activity('banin-cua'):
        service.append('banin-cua')
    check_job(service, start_chap_job)
    _set_link(RUST_ROOT / CURRENT, before)
    if ht:
        _set_link(RUST_ROOT / BEFORE, ht)
    prepare_rust(in_ra)
    in_ra(f'rust lui: đang dùng bản {before}' + (f', bản trước {ht}' if ht else ''))
    restart(service, in_ra)


def rust_status(in_ra=print):
    ht, before = rust_version(), rust_version(BEFORE)
    for receive, d in (('Bản đang dùng', ht), ('Bản trước', before)):
        source = read_env(d / 'NGUON') if d else {}
        in_ra(f'{receive:14} {d.name if d else "chưa có"}' + (f'  (commit {source["commit"][:12]})' if source.get('commit') else ''))
    if not RUST_ENV_FILE.is_file():
        in_ra(f'Chưa có {RUST_ENV_FILE} — cap_nhat.sh tạo ở lần đưa bản sau (sudo banin-van-hanh rust chuan-bi để tạo ngay)')
    env = read_env(RUST_ENV_FILE)
    for part, (file, env_name, _, service) in RUST_PART.items():
        if part == 'cua':
            start = gate_is_on()
            switch = f'Caddy → {"cửa " + str(PORT_OF) if start else "Python " + str(PORT_API)}, banin-cua ' + \
                ('đang chạy' if _activity('banin-cua') else 'không chạy')
        else:
            gt = env.get(env_name, '')
            start = gt != '0' if part == 'phu' else bool(gt)
            switch = f'{env_name}={gt}'
        has = bool(ht and (ht / file).is_file())
        receive = ('BẬT' if has else 'bật, thiếu tệp → Python') if start else 'tắt'
        in_ra(f'  {part:5} {receive:24} {file + (" có" if has else " CHƯA CÓ"):28} ({", ".join(service)})  {switch}')


# ---------- dòng lệnh ----------

def main(argv=None):
    p = argparse.ArgumentParser(prog='banin-van-hanh', description='Vận hành máy chủ trung tâm: sao lưu, khôi phục, tự kiểm')
    remaining = p.add_subparsers(dest='lenh', required=True)
    remaining.add_parser('sao-luu', help='sao lưu CSDL + cấu hình + kho tệp lên Drive (Drive giữ mọi bản)')
    k = remaining.add_parser('khoi-phuc', help='khôi phục từ Drive')
    k.add_argument('--liet-ke', action='store_true', help='liệt kê các bản trên Drive')
    k.add_argument('--csdl', help='tên CSDL mới để khôi phục vào (đã có thì dừng; chỉ chữ ASCII, số, _)')
    k.add_argument('--ban', help='tên file bản CSDL (mặc định mới nhất)')
    k.add_argument('--kho-tep', help='thư mục để tải các tệp kho còn thiếu vào')
    k.add_argument('--thu', action='store_true', help='thử khôi phục vào CSDL tạm, so với CSDL đang chạy rồi xóa')
    k.add_argument('--mau', type=int, default=20, help='--thu: số tệp kho tải thử (mặc định 20)')
    k.add_argument('--nguon', help='khôi phục từ thư mục bản sao của máy quản trị (csdl/banin-*.dump.enc, kho_tep/) đã chép lên '
                                   'máy này thay vì Drive — không cần token Drive')
    bs = remaining.add_parser('ban-sao', help='máy quản trị kéo bản sao thứ hai qua ssh (keo_ban_sao.py gọi, không chạy tay)')
    bs.add_argument('viec', choices=['liet-ke', 'csdl', 'tai', 'xac-nhan'],
                   help='liet-ke: JSON các tệp kho; csdl: một dòng JSON rồi bản pg_dump; tai: luồng tar các tệp (sha256 đọc từ stdin); '
                        'xac-nhan: ghi dấu đã kéo (sha256 đọc từ stdin)')
    kh = remaining.add_parser('khoa', help='khóa mã hóa bản dump CSDL + gói cấu hình: sinh (không ghi đè khóa đã có), in dấu vân tay, '
                                     'giải mã một bản')
    kh.add_argument('viec', choices=['tao', 'van-tay', 'giai-ma'],
                    help='tao: sinh khóa nếu chưa có (cai_van_hanh.sh gọi), in dấu vân tay; van-tay: kiểm tệp khóa, in dấu vân tay để đối '
                         'chiếu bản sao ở máy quản trị; giai-ma <tệp .enc> <tệp ra>: giải mã một bản (gói cấu hình he_thong-….tar.gz.enc '
                         'tải từ Drive…) ra tệp mới quyền 600')
    kh.add_argument('tep', nargs='*', help='giai-ma: tệp vào (.enc) và tệp ra (chưa có)')
    remaining.add_parser('kiem-tra', help='tự kiểm, báo ntfy / Healthchecks')
    remaining.add_parser('dang-chay', help='việc đang làm + kết nối đang mở (mã thoát 2 khi còn việc)')
    remaining.add_parser('tuyen-cham', help='bảng 10 tuyến chậm nhất tuần trước / tuần này (số đo kiem-tra gom — PC-1)')
    remaining.add_parser('bao-thu', help='gửi một tin thử qua ntfy')
    r = remaining.add_parser('rust', help='phần Rust: trạng thái, bật / tắt từng phần, tự kiểm, lùi bản')
    rc = r.add_subparsers(dest='viec', required=True)
    rc.add_parser('trang-thai', help='bản đang dùng / bản trước, công tắc từng phần, cửa')
    for name, decode in (('bat', 'bật'), ('tat', 'tắt')):
        x = rc.add_parser(name, help=f'{decode} một phần, khởi động lại đúng dịch vụ')
        x.add_argument('phan', choices=list(RUST_PART), help='phu: phủ danh sách phân loại; lenh: lệnh banin (Bước 0); loi: lõi nghiệp vụ '
                                                             '(module banin_loi); don: đơn / Thông báo Word; cua: cửa banin-may-chu; '
                                                             'quan-tri: lệnh banin-quan-tri; viec: vòng nhận việc của banin-tho; '
                                                             'lich: lượt 23:00 Báo cáo ngày (timer banin-bao-cao-ngay)')
        if name == 'bat':
            x.add_argument('gia_tri', nargs='?', help='lenh: các lệnh, cách nhau dấu phẩy (mặc định buoc-0); loi / don: 1 = bản Rust, '
                                                      'so = Python trả lời, Rust chạy kèm ghi chỗ lệch (mặc định so)')
        x.add_argument('--bat-chap-viec', action='store_true', help='vẫn khởi động lại banin-tho khi còn việc đang làm')
    k2 = rc.add_parser('kiem', help='chạy thử nhị phân của bản đang dùng (mã thoát 1 khi hỏng)')
    k2.add_argument('--thu-muc', help='thư mục bản khác để chạy thử (mặc định /opt/banin/rust/hien_tai)')
    k2.add_argument('--ma', default=str(APP), help='thư mục mã Python (mặc định /opt/banin/app)')
    rc.add_parser('lui', help='đổi về bản Rust trước').add_argument('--bat-chap-viec', action='store_true')
    c2 = rc.add_parser('cai', help='cap_nhat.sh gọi: cài bộ Rust gửi kèm')
    c2.add_argument('nguon', help='thư mục gửi kèm (/opt/banin/moi/rust)')
    c2.add_argument('--sha256', help='một nhị phân banin-phu-phan-loai (dua_len.py --rust): sha256 của nó')
    c2.add_argument('--ma', default=str(APP), help='thư mục mã Python dùng để chạy thử (cap_nhat.sh: bản mới /opt/banin/moi)')
    rc.add_parser('chuan-bi', help='cap_nhat.sh gọi: rust.env, liên kết, chuyển bố cục cũ')
    a = p.parse_args(argv)
    if os.geteuid() != 0:
        raise SystemExit('Chạy bằng root: sudo banin-van-hanh …')
    env = read_env()
    TT_FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    if a.lenh == 'sao-luu':
        try:
            backup(env)
        except BaseException as e:
            tt = read_json(TT_FOLDER / 'sao_luu.json', {})
            tt['loi_cuoi'] = {'luc': now().isoformat(), 'loi': f'{type(e).__name__}: {e}'}
            write_json(TT_FOLDER / 'sao_luu.json', tt)
            send_ntfy(env, 'Bá Nin: sao lưu HỎNG', f'{type(e).__name__}: {e}', item=4, card=('warning',))
            raise
    elif a.lenh == 'ban-sao':
        if a.viec == 'liet-ke':
            print(json.dumps(list_backups(), ensure_ascii=False))
        elif a.viec == 'csdl':
            db_backup(sys.stdout.buffer, env)
        elif a.viec == 'tai':
            number, bo = download_backup(read_sha_in(sys.stdin), sys.stdout.buffer)
            print(f'ban-sao tai: {number} tệp, bỏ {bo}', file=sys.stderr)
        else:
            print(json.dumps({'dau_moi': confirm_backup(read_sha_in(sys.stdin))}))
    elif a.lenh == 'khoi-phuc':
        if a.nguon and a.thu:
            p.error('--nguon không đi cùng --thu')
        if a.thu:
            run_restore_test(env, a.mau)
        elif a.liet_ke and a.nguon:
            for b in source_db_version(a.nguon):
                print(f'{b["name"]}\t{int(b["size"]) / 1e6:.1f} MB')
            print(f'kho tệp trong {a.nguon}: {len(store_file(Path(a.nguon) / "kho_tep"))} tệp')
        elif a.liet_ke:
            dr = drive()
            _, tm_db, tm_store = folders(dr, create=False)
            for b in empty_copy(dr, tm_db) if tm_db else []:
                print(f'{b["name"]}\t{int(b.get("size") or 0) / 1e6:.1f} MB')
            print(f'kho tệp trên Drive: {len(empty_copy(dr, tm_store)) if tm_store else 0} tệp')
        elif a.csdl or a.kho_tep:
            if a.csdl:
                _sql_name(a.csdl, 'CSDL')                    # tên lạ: dừng trước khi tải bản sao lưu về (co_csdl xét lại)
            dr = None if a.nguon else drive()
            if a.csdl and a.nguon:
                b = choose_db_version(source_db_version(a.nguon), a.ban, True, f'trong {Path(a.nguon) / "csdl"}')
                check_source_dump(b['p'])
                # bản giải mã vào thư mục tạm của root (700), không nằm cạnh bản sao người quản trị chép lên
                with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp:
                    restore_db(restore_copy(b['p'], b['name'], env, temp), a.csdl)
                print(f'Đã khôi phục {b["name"]} vào CSDL {a.csdl}: {sum(count_rows(a.csdl).values())} dòng')
            elif a.csdl:
                with tempfile.TemporaryDirectory(dir=TT_FOLDER) as temp:
                    dump = Path(temp) / 'khoi_phuc.dump'
                    name = download_db_version(dr, a.ban, dump, check_has=True)
                    restore_db(restore_copy(dump, name, env), a.csdl)
                print(f'Đã khôi phục {name} vào CSDL {a.csdl}: {sum(count_rows(a.csdl).values())} dòng')
            if a.kho_tep and a.nguon:
                number, total = copy_file_store(a.nguon, a.kho_tep)
                print(f'Kho tệp: chép {number} tệp mới / {total} tệp trong {a.nguon} vào {a.kho_tep}')
            elif a.kho_tep:
                number, total = download_file_store(dr, a.kho_tep)
                print(f'Kho tệp: tải {number} tệp mới / {total} tệp trên Drive vào {a.kho_tep}')
        else:
            p.error('khoi-phuc cần --liet-ke, --thu, --csdl hoặc --kho-tep')
    elif a.lenh == 'khoa' and a.viec == 'giai-ma':
        if len(a.tep) != 2:
            p.error('khoa giai-ma cần đúng hai tệp: <tệp .enc> <tệp ra>')
        enter, out = Path(a.tep[0]), Path(a.tep[1])
        key = read_key(key_file(env))
        try:
            fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)     # bản rõ có bí mật: 600 ngay lúc tạo, không ghi đè
        except FileExistsError:
            raise SystemExit(f'{out} đã có — chọn tên tệp ra khác (không ghi đè)') from None
        decrypt_file(enter, out, key, enter.name, fd=fd)           # ghi thẳng vào fd vừa tạo, không mở lại theo tên
        print(f'Đã giải mã {enter.name} → {out}')
    elif a.lenh == 'khoa':
        if a.tep:
            p.error(f'khoa {a.viec} không nhận tệp')
        file = key_file(env)
        desired = (env.get('SAO_LUU_VAN_TAY') or '').strip()
        if a.viec == 'tao' and desired and not file.exists():
            # khóa đã có từ trước (van_hanh.env ghi dấu vân tay) mà tệp mất: không lặng lẽ sinh khóa mới — bản sao lưu sau sẽ dùng khóa máy
            # quản trị không có, bản cũ chỉ mở bằng khóa cũ
            raise SystemExit(f'CẢNH BÁO: mất tệp khóa {file} (van_hanh.env ghi SAO_LUU_VAN_TAY={desired}) — KHÔNG sinh khóa mới, sao lưu dừng '
                             f'tới khi chép lại bản sao khóa từ máy quản trị vào đó ({KEYED_METHOD}); khóa cũ mất hẳn thì xóa dòng '
                             'SAO_LUU_VAN_TAY rồi chạy lại: sudo banin-van-hanh khoa tao')
        if a.viec == 'tao' and create_key(file):
            print(f'Đã sinh khóa mã hóa bản sao lưu {file} (quyền 600). Cất ngay một bản sao ở máy quản trị rồi ghi dấu vân tay dưới vào '
                  f'van_hanh.env (SAO_LUU_VAN_TAY=…) ({KEYED_METHOD}) — mất khóa là mất mọi bản sao lưu đã mã hóa.')
        elif a.viec == 'tao':
            print(f'Đã có khóa {file} — không ghi đè.')
        vt = show_fingerprint(fingerprint(read_key(file)))
        print(f'Dấu vân tay khóa: {vt}')
        if desired and desired != vt:
            print(f'CẢNH BÁO: khác SAO_LUU_VAN_TAY={desired} trong van_hanh.env — khóa đã bị thay ({KEYED_METHOD})', file=sys.stderr)
    elif a.lenh == 'kiem-tra':
        validate_all(env)
    elif a.lenh == 'tuyen-cham':
        sys.exit(slow_route())
    elif a.lenh == 'dang-chay':
        sys.exit(running())
    elif a.lenh == 'rust':
        if a.viec == 'trang-thai':
            rust_status()
        elif a.viec in ('bat', 'tat'):
            change_part(a.phan, a.viec == 'bat', getattr(a, 'gia_tri', None), a.bat_chap_viec)
        elif a.viec == 'kiem':
            d = Path(a.thu_muc) if a.thu_muc else rust_version()
            if d is None:
                raise SystemExit('Chưa có bản Rust nào (/opt/banin/rust/hien_tai) — đưa lên bằng dua_len.py --rust-ci')
            error = check_rust(d, a.ma)
            print('Đạt' if not error else f'HỎNG {len(error)} mục')
            sys.exit(1 if error else 0)
        elif a.viec == 'lui':
            rollback_rust(a.bat_chap_viec)
        elif a.viec == 'cai':
            install_rust(a.nguon, a.sha256, a.ma)
        elif a.viec == 'chuan-bi':
            prepare_rust()
    elif a.lenh == 'bao-thu':
        if not send_ntfy(env, 'Bá Nin: tin thử', f'Máy chủ {env.get("TEN_MIEN", socket.gethostname())} gửi tin thử lúc {hour_label()}.'):
            raise SystemExit('Không gửi được (thiếu NTFY_URL trong /etc/banin/van_hanh.env?)')


if __name__ == '__main__':
    main()

