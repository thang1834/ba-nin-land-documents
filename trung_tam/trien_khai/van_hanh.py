"""Vận hành máy chủ trung tâm thật: sao lưu ra Drive, khôi phục, tự kiểm và báo (docs/quan-tri-may-chu.md).

Chạy TRÊN MÁY CHỦ bằng root qua lệnh `sudo banin-van-hanh <lệnh>` (cai_van_hanh.sh chép file này vào /opt/banin/van_hanh/ và tạo lệnh
đó; chạy bằng /opt/banin/venv, mượn kho.drive_rest của bản mã đang chạy ở /opt/banin/app/scripts):

  sao-luu                       pg_dump CSDL + gói cấu hình → Drive (mỗi giờ một lần), kho tệp (PDF theo sha256) chỉ tải phần Drive
                                chưa có; giữ mọi bản của GIU_GIO giờ gần nhất + bản cuối của --giu ngày gần nhất (mặc định SAO_LUU_GIU
                                trong van_hanh.env, 30), bản khác vào thùng rác Drive
  khoi-phuc --liet-ke           các bản CSDL trên Drive
  khoi-phuc --csdl <tên> [--ban <tên file>] [--kho-tep <thư mục>]
                                tải một bản (mặc định mới nhất) vào CSDL MỚI <tên> (đã có thì dừng); --kho-tep: tải mọi tệp còn thiếu
                                của kho vào thư mục đó (kiểm sha256 từng tệp)
  khoi-phuc --thu               thử khôi phục: bản mới nhất vào CSDL tạm, so số dòng từng bảng với CSDL đang chạy, tải thử --mau tệp
                                kho rồi kiểm sha256, xóa CSDL tạm — chạy hằng tuần theo lịch
  kiem-tra                      dịch vụ, API trong máy và qua HTTPS, chứng thư, đĩa, tuổi bản sao lưu, tệp kho chưa lên Drive, token Drive
                                (gọi thử, tối đa 15 phút một lần); báo ntfy khi có chuyện / khi hết chuyện, nhắc lại mỗi NHAC_LAI_GIO; token cấp
                                từ 5 ngày thì nhắc mỗi ngày; gọi Healthchecks (HC_URL) để biết khi cả máy chết — 5 phút / lần
  dang-chay                     việc đang làm trong hàng đợi + số kết nối đang mở vào API (xem trước khi đưa bản lên / khởi động lại);
                                mã thoát 2 khi còn việc đang làm
  bao-thu                       gửi một tin thử qua ntfy

Cấu hình /etc/banin/van_hanh.env (root, 600): TEN_MIEN, NTFY_URL, HC_URL, SAO_LUU_GIU, NHAC_TOKEN_DRIVE (0: thôi nhắc token Drive
đã cấp lâu — app OAuth đã In production). Token Drive (tài khoản kho, phạm vi drive.file —
chỉ thấy file chính nó tạo) ở /etc/banin/sao_luu_drive.json, ghi bằng dang_nhap_drive.py từ máy quản trị. Trạng thái ở
/var/lib/banin-van-hanh/."""

import argparse
import hashlib
import json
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

TEP_ENV = Path('/etc/banin/van_hanh.env')
TEP_TOKEN = Path('/etc/banin/sao_luu_drive.json')
THU_MUC_TT = Path('/var/lib/banin-van-hanh')
KHO_TEP = Path('/var/lib/banin/kho_tep')
CSDL = 'banin'
CSDL_THU = 'banin_khoi_phuc_thu'
MA_SCRIPTS = Path('/opt/banin/app/scripts')
PHAM_VI = ('https://www.googleapis.com/auth/drive.file',)
TEN_GOC = 'Bá Nin — hệ thống (không sửa)'          # = trung_tam.kho_drive.TEN_GOC; trước 22/11/2026 'Bá Nin — sao lưu máy chủ'
CON_HE_THONG = ('csdl', 'kho_tep')
DICH_VU = ('banin-api', 'banin-tho', 'caddy')
# Thứ trong gói cấu hình hằng ngày (không có token / khóa nào: van_hanh.env và sao_luu_drive.json không đi theo)
GOI_HE_THONG = ('/etc/banin/trung_tam.env', '/etc/caddy/Caddyfile', '/opt/banin/app/BAN', '/var/lib/banin/ban_app')
NGUONG_DIA = (85, 95)              # % dùng: cảnh báo / nguy
TUOI_SAO_LUU_GIO = 3               # bản CSDL mới nhất cũ hơn chừng này giờ → báo (sao lưu mỗi giờ — người dùng chốt 18/11/2026)
GIU_GIO = 48                       # giữ mọi bản sao lưu của chừng này lần gần nhất (mỗi giờ một lần ≈ 2 ngày)
NGAY_CHUNG_THU = 14                # Caddy tự gia hạn khi còn 30 ngày; còn dưới 14 ngày nghĩa là gia hạn đang hỏng
NHAC_LAI_GIO = 6
SO_LUONG_TAI_LEN = 6               # tệp kho tải lên Drive cùng lúc
MAU_SHA = re.compile(r'^[0-9a-f]{64}$')
TEP_ENV_TT = Path('/etc/banin/trung_tam.env')
THU_MUC_DAU = '.drive'             # = trung_tam.kho_tep.THU_MUC_DAU: dấu "tệp kho đã lên Drive" khi Drive giữ bản gốc
CHAM_DRIVE_GIO = 1                 # = trung_tam.kho_drive.CHAM_GIO
THU_DRIVE_GIAY = 15 * 60           # gọi thử Drive bằng token tối đa 15 phút một lần (kiem-tra chạy 5 phút / lần)
THU_DRIVE_LAP = 2                  # lỗi không phải do token (mạng, Google bận): hỏng chừng này lượt gọi thử liền mới báo
NHAC_TOKEN_NGAY = 5                # app OAuth ở chế độ Testing: Google hủy token sau 7 ngày (22/11/2026 máy chủ mất token mà kiem-tra vẫn báo ổn)
CACH_CAP_LAI = ('cấp lại ở máy quản trị: python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH>, chọn Gmail kho '
                '(docs/quan-tri-may-chu.md mục 3)')


# ---------- cấu hình, trạng thái ----------

def doc_env(tep=TEP_ENV):
    out = {}
    try:
        for dong in tep.read_text(encoding='utf-8').splitlines():
            if '=' in dong and not dong.lstrip().startswith('#'):
                k, _, v = dong.partition('=')
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def doc_json(tep, mac_dinh):
    try:
        return json.loads(Path(tep).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return mac_dinh


def ghi_json(tep, du_lieu):
    tep = Path(tep)
    tep.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tam = tep.with_suffix('.tmp')
    tam.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tam, tep)


def bay_gio():
    return datetime.now(timezone.utc)


def nhan_gio(luc=None):
    """Mốc trong tên file sao lưu, giờ Việt Nam (UTC+7) cho người đọc: 2026-11-15_0200."""
    from datetime import timedelta
    return ((luc or bay_gio()) + timedelta(hours=7)).strftime('%Y-%m-%d_%H%M')


def chay(lenh, **kw):
    kw.setdefault('check', True)
    return subprocess.run(lenh, **kw)


# ---------- báo ----------

def gui_ntfy(env, tieu_de, noi_dung, muc=3, the=()):
    """Đăng một tin lên chủ đề ntfy (NTFY_URL = https://ntfy.sh/<chủ đề>) bằng JSON — tiêu đề tiếng Việt có dấu đi nguyên vẹn.
    Không có NTFY_URL hay gửi lỗi thì chỉ in ra (vào nhật ký của dịch vụ), không làm hỏng lệnh đang chạy."""
    print(f'[báo] {tieu_de}: {noi_dung}')
    url = env.get('NTFY_URL')
    if not url:
        return False
    goc, _, chu_de = url.rstrip('/').rpartition('/')
    import requests
    try:
        r = requests.post(goc + '/', json={'topic': chu_de, 'title': tieu_de, 'message': noi_dung, 'priority': muc,
                                            'tags': list(the)}, timeout=15)
        return r.ok
    except requests.RequestException as e:
        print(f'[báo] không gửi được ntfy: {e}')
        return False


def goi_healthchecks(env, loi=None):
    url = env.get('HC_URL')
    if not url:
        return
    import requests
    try:
        if loi:
            requests.post(url.rstrip('/') + '/fail', data=loi.encode('utf-8'), timeout=10)
        else:
            requests.get(url, timeout=10)
    except requests.RequestException as e:
        print(f'[báo] không gọi được Healthchecks: {e}')


def xet_bao(cu, van_de, luc, nhac_lai_giay=NHAC_LAI_GIO * 3600):
    """So vấn đề lần này ({khóa: câu}) với trạng thái lần trước → (trạng thái mới, [tin cần gửi]). Tin: ('moi'|'con'|'het', khóa, câu).
    Vấn đề mới báo ngay; còn nguyên thì nhắc lại sau nhac_lai_giay; hết thì báo một lần 'đã ổn'."""
    moi, tin = {}, []
    t = luc.timestamp()
    for k, cau in van_de.items():
        truoc = cu.get(k)
        if truoc is None:
            moi[k] = {'tu': t, 'gui': t, 'cau': cau}
            tin.append(('moi', k, cau))
        elif t - truoc['gui'] >= nhac_lai_giay:
            moi[k] = {**truoc, 'gui': t, 'cau': cau}
            tin.append(('con', k, cau))
        else:
            moi[k] = {**truoc, 'cau': cau}
    for k, truoc in cu.items():
        if k not in van_de:
            tin.append(('het', k, truoc['cau']))
    return moi, tin


# ---------- Drive ----------

def drive():
    """DriveRest trên token tài khoản kho (drive.file). Mượn kho.drive_rest của bản mã đang chạy: thử lại, tải lên nối tiếp, kiểm sha256."""
    if not TEP_TOKEN.is_file():
        raise SystemExit(f'Chưa có token Drive ({TEP_TOKEN}) — ở máy quản trị chạy: python trung_tam/trien_khai/dang_nhap_drive.py …')
    sys.path.insert(0, str(MA_SCRIPTS))
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    from kho.drive_rest import DriveRest
    creds = Credentials.from_authorized_user_info(json.loads(TEP_TOKEN.read_text(encoding='utf-8')), PHAM_VI)
    return DriveRest(AuthorizedSession(creds))


def goc_he_thong(dr):
    """(thư mục hệ thống {id, name} | None, các thư mục con của nó): thư mục token này tạo, mang thuộc tính banin_sao_luu, không nằm
    trong thư mục banin_sao_luu nào khác — tên gì cũng được (tên cũ, tên mới, người dùng tự đổi). Có hai → dừng, báo: không chọn bừa,
    không tạo thêm. = trung_tam.kho_drive.goc_he_thong (file này cài riêng, không import trung_tam)."""
    ds = dr.files_list("mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                       " and properties has { key='banin_sao_luu' and value='1' }", fields='id,name,parents', order_by='createdTime')
    cac_id = {f['id'] for f in ds}
    goc = [f for f in ds if not cac_id.intersection(f.get('parents') or ())]
    if len(goc) > 1:
        raise RuntimeError('Drive có %d thư mục hệ thống (banin_sao_luu): %s — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, '
                           'bỏ thư mục kia rồi chạy lại' % (len(goc), '; '.join(f'"{f["name"]}" ({f["id"]})' for f in goc)))
    if not goc:
        return None, []
    return goc[0], [f for f in ds if goc[0]['id'] in (f.get('parents') or ())]


def cac_thu_muc(dr, tao=True):
    """(id thư mục hệ thống, csdl, kho_tep) — tao: thiếu thì tạo; không thì None. Thư mục con lạ mà thiếu csdl / kho_tep (người dùng đổi
    tên?) → dừng, không tạo thư mục thứ hai."""
    def moi(ten, cha=None):
        meta = {'name': ten, 'mimeType': 'application/vnd.google-apps.folder', 'properties': {'banin_sao_luu': '1'}}
        if cha:
            meta['parents'] = [cha]
        return dr.tao(meta, fields='id')['id']
    goc, con = goc_he_thong(dr)
    if goc is None and not tao:
        return None, None, None
    la = [f['name'] for f in con if f['name'] not in CON_HE_THONG]
    thieu = [t for t in CON_HE_THONG if not any(f['name'] == t for f in con)]
    if la and thieu:
        raise RuntimeError(f'Không thấy thư mục {thieu} trong "{goc["name"]}" mà có thư mục lạ {la} — đổi lại tên cũ trên Drive; '
                           'không tạo thư mục thứ hai')
    id_goc = goc['id'] if goc else moi(TEN_GOC)
    cac_id = {t: next((f['id'] for f in con if f['name'] == t), None) for t in CON_HE_THONG}
    return id_goc, *(i or (moi(t, id_goc) if tao else None) for t, i in cac_id.items())


def ban_trong(dr, thu_muc_id):
    return dr.files_list(f"'{thu_muc_id}' in parents and trashed = false",
                         fields='id,name,size,sha256Checksum,createdTime,properties', order_by='name')


def chon_bo(cac_ban, giu, giu_gio=GIU_GIO):
    """Bản cần bỏ: mỗi loại (properties.loai) giữ `giu_gio` bản có tên mới nhất (mỗi giờ một bản) + bản mới nhất của mỗi ngày trong
    `giu` ngày gần nhất (tên mang mốc giờ `<loại>-<yyyy-mm-dd>_<hhmm>` nên xếp theo tên là xếp theo giờ)."""
    theo_loai = {}
    for b in cac_ban:
        theo_loai.setdefault((b.get('properties') or {}).get('loai', '?'), []).append(b)
    bo = []
    for ds in theo_loai.values():
        ds = sorted(ds, key=lambda b: b['name'], reverse=True)
        ngay = []
        for i, b in enumerate(ds):
            m = re.search(r'(\d{4}-\d{2}-\d{2})_\d{4}', b['name'])
            n = m.group(1) if m else b['name']
            if n not in ngay:
                ngay.append(n)
                if len(ngay) <= giu:
                    continue                     # bản mới nhất của một ngày còn giữ
            if i >= giu_gio:
                bo.append(b)
    return bo


def tep_kho(goc=KHO_TEP):
    """{sha256: đường dẫn} của kho tệp trên đĩa (<2>/<2>/<sha256>; tên tạm đang chép dở không tính)."""
    out = {}
    for p in Path(goc).glob('*/*/*'):
        if p.is_file() and MAU_SHA.match(p.name):
            out[p.name] = p
    return out


def chua_len_drive(goc=KHO_TEP, cham_gio=CHAM_DRIVE_GIO, luc=None):
    """Số tệp kho nằm trên đĩa quá cham_gio giờ mà chưa có dấu đã lên Drive (timer banin-kho-drive hỏng / Drive từ chối)."""
    luc = time.time() if luc is None else luc
    n = 0
    for sha, p in tep_kho(goc).items():
        if luc - p.stat().st_mtime > cham_gio * 3600 and not (Path(goc) / THU_MUC_DAU / sha[:2] / sha[2:4] / sha).is_file():
            n += 1
    return n


def tep_thieu(tren_dia, tren_drive):
    """sha256 có trên đĩa mà Drive chưa có bản đúng nội dung (tên = sha256 và sha256Checksum của Drive khớp tên)."""
    da_co = {f['name'] for f in tren_drive if f.get('sha256Checksum') in (None, f['name'])}
    return sorted(set(tren_dia) - da_co)


def sha256_tep(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for khoi in iter(lambda: f.read(1 << 20), b''):
            h.update(khoi)
    return h.hexdigest()


def _tai_len_kiem(dr, nguon, meta):
    """Tải lên rồi so sha256 Drive tính với sha256 của file cục bộ — lệch thì dừng."""
    f = dr.tai_len(nguon, meta, fields='id,name,size,sha256Checksum')
    sha = sha256_tep(nguon)
    if f.get('sha256Checksum') and f['sha256Checksum'] != sha:
        raise RuntimeError(f'{meta["name"]}: Drive nhận lệch nội dung (sha256 khác)')
    return f


def tai_len_song_song(tm_kho, viec, so_luong=SO_LUONG_TAI_LEN, tao_drive=None, in_ra=print):
    """Tải các tệp kho (sha256, đường dẫn) lên Drive, so_luong tệp một lúc — mỗi luồng một phiên HTTP riêng. Một tệp vài MB đi một
    mình chỉ được ~1 MB/giây (thời gian chủ yếu là bắt tay mỗi yêu cầu), nên tải song song. Tệp nào Drive nhận lệch sha256 → dừng.
    → tổng số byte đã tải."""
    from concurrent.futures import ThreadPoolExecutor
    import threading
    rieng = threading.local()
    tao_drive = tao_drive or drive

    def mot(sha_p):
        sha, p = sha_p
        if not hasattr(rieng, 'dr'):
            rieng.dr = tao_drive()
        f = rieng.dr.tai_len(p, {'name': sha, 'parents': [tm_kho], 'properties': {'loai': 'kho_tep'}},
                             mime='application/octet-stream', fields='id,sha256Checksum')
        if f.get('sha256Checksum') and f['sha256Checksum'] != sha:
            raise RuntimeError(f'Tệp kho {sha[:12]}…: Drive nhận lệch nội dung')
        return p.stat().st_size

    tong, bat_dau = 0, time.monotonic()
    with ThreadPoolExecutor(so_luong) as ex:
        for i, n in enumerate(ex.map(mot, viec), 1):
            tong += n
            if i % 200 == 0 or i == len(viec):
                in_ra(f'kho tệp: {i}/{len(viec)} tệp, {tong / 1e6:.0f} MB, {tong / 1e6 / max(time.monotonic() - bat_dau, 1):.1f} MB/giây')
    return tong


# ---------- sao lưu ----------

def dump_csdl(dich, ten=CSDL):
    with open(dich, 'wb') as f:
        chay(['runuser', '-u', 'postgres', '--', 'pg_dump', '-Fc', '-d', ten], stdout=f)


def goi_he_thong(dich, cac_duong=GOI_HE_THONG):
    with tarfile.open(dich, 'w:gz') as tar:
        for d in cac_duong:
            if Path(d).exists():
                tar.add(d, arcname=d.lstrip('/'))


def sao_luu(env, giu):
    bat_dau = time.monotonic()
    tt = {'luc': bay_gio().isoformat()}
    dr = drive()
    _, tm_csdl, tm_kho = cac_thu_muc(dr)
    nhan = nhan_gio()
    with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
        dump = Path(tam) / f'banin-{nhan}.dump'
        dump_csdl(dump)
        f = _tai_len_kiem(dr, dump, {'name': dump.name, 'parents': [tm_csdl], 'properties': {'loai': 'csdl'}})
        tt['csdl'] = {'ten': dump.name, 'byte': int(f.get('size') or dump.stat().st_size)}
        goi = Path(tam) / f'he_thong-{nhan}.tar.gz'
        goi_he_thong(goi)
        _tai_len_kiem(dr, goi, {'name': goi.name, 'parents': [tm_csdl], 'properties': {'loai': 'he_thong'}})
    tren_dia = tep_kho()
    thieu = tep_thieu(tren_dia, ban_trong(dr, tm_kho))
    so_byte = tai_len_song_song(tm_kho, [(sha, tren_dia[sha]) for sha in thieu])
    tt['kho_tep'] = {'tren_dia': len(tren_dia), 'tai_len': len(thieu), 'byte_tai_len': so_byte}
    bo = chon_bo(ban_trong(dr, tm_csdl), giu)
    for b in bo:
        dr.vao_thung_rac(b['id'])
    tt['bo_vao_thung_rac'] = [b['name'] for b in bo]
    tt['giay'] = round(time.monotonic() - bat_dau, 1)
    tt['xong'] = True
    ghi_json(THU_MUC_TT / 'sao_luu.json', tt)
    print(json.dumps(tt, ensure_ascii=False))
    return tt


# ---------- khôi phục ----------

def _psql(sql, csdl=CSDL):
    r = chay(['runuser', '-u', 'postgres', '--', 'psql', '-XAtq', '-d', csdl, '-c', sql], capture_output=True, text=True)
    return [d.split('|') for d in r.stdout.splitlines() if d]


def co_csdl(ten):
    return bool(_psql(f"select 1 from pg_database where datname = '{ten}'", 'postgres'))


def dem_dong(csdl):
    """{bảng: số dòng} mọi bảng của schema public (đếm thật, không ước lượng)."""
    bang = [d[0] for d in _psql("select tablename from pg_tables where schemaname = 'public' order by 1", csdl)]
    if not bang:
        return {}
    sql = ' union all '.join(f"select '{b}', count(*) from public.\"{b}\"" for b in bang)
    return {b: int(n) for b, n in _psql(sql, csdl)}


def tai_ban_csdl(dr, ban, dich):
    _, tm_csdl, _ = cac_thu_muc(dr, tao=False)
    if not tm_csdl:
        raise SystemExit('Drive chưa có bản sao lưu nào (chưa chạy sao-luu lần nào?)')
    ds = [b for b in ban_trong(dr, tm_csdl) if (b.get('properties') or {}).get('loai') == 'csdl']
    if ban:
        ds = [b for b in ds if b['name'] == ban]
    if not ds:
        raise SystemExit(f'Không có bản CSDL {ban or ""} trên Drive')
    b = max(ds, key=lambda b: b['name'])
    dr.tai_ve(b['id'], dich, sha256_mong_doi=b.get('sha256Checksum'))
    return b['name']


def khoi_phuc_csdl(dump, ten):
    if co_csdl(ten):
        raise SystemExit(f'CSDL {ten} đã có — khôi phục chỉ vào CSDL mới (xóa trước nếu chắc chắn: sudo -u postgres dropdb {ten})')
    chay(['runuser', '-u', 'postgres', '--', 'createdb', '-O', CSDL, ten])
    with open(dump, 'rb') as f:     # đưa qua stdin: thư mục tạm thuộc root (700), postgres không đọc được file
        chay(['runuser', '-u', 'postgres', '--', 'pg_restore', '--exit-on-error', '--no-owner', '--role', CSDL, '-d', ten], stdin=f)


def tai_kho_tep(dr, dich, mau=None):
    """Tải tệp kho từ Drive vào dich (<2>/<2>/<sha256>), bỏ qua tệp đã có; mau=n: chỉ n tệp ngẫu nhiên (để thử). Mỗi tệp kiểm sha256."""
    _, _, tm_kho = cac_thu_muc(dr, tao=False)
    ds = ban_trong(dr, tm_kho) if tm_kho else []
    tong = len(ds)
    if mau is not None:
        ds = random.sample(ds, min(mau, len(ds)))
    can = []
    for f in ds:
        p = Path(dich) / f['name'][:2] / f['name'][2:4] / f['name']
        if MAU_SHA.match(f['name']) and not p.is_file():
            can.append((f['id'], f['name'], p))
    from concurrent.futures import ThreadPoolExecutor
    import threading
    rieng = threading.local()

    def mot(v):
        if not hasattr(rieng, 'dr'):
            rieng.dr = drive()
        rieng.dr.tai_ve(v[0], v[2], sha256_mong_doi=v[1])

    with ThreadPoolExecutor(SO_LUONG_TAI_LEN) as ex:
        list(ex.map(mot, can))
    return len(can), tong


def thu_khoi_phuc(env, mau):
    """Chứng minh bản sao lưu dùng được: bản mới nhất → CSDL tạm, so số dòng với CSDL đang chạy, tải thử vài tệp kho, dọn."""
    dr = drive()
    kq = {'luc': bay_gio().isoformat()}
    if co_csdl(CSDL_THU):
        chay(['runuser', '-u', 'postgres', '--', 'dropdb', CSDL_THU])
    with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
        dump = Path(tam) / 'thu.dump'
        kq['ban'] = tai_ban_csdl(dr, None, dump)
        try:
            khoi_phuc_csdl(dump, CSDL_THU)
            ban_thu = _psql('select version_num from alembic_version', CSDL_THU)
            ban_that = _psql('select version_num from alembic_version')
            dem_thu, dem_that = dem_dong(CSDL_THU), dem_dong(CSDL)
        finally:
            if co_csdl(CSDL_THU):
                chay(['runuser', '-u', 'postgres', '--', 'dropdb', CSDL_THU])
        so, tong = tai_kho_tep(dr, Path(tam) / 'kho', mau=mau)
    kq.update(ban_csdl=ban_thu, ban_csdl_dang_chay=ban_that, so_bang=len(dem_thu), dong=sum(dem_thu.values()),
              lech={b: [dem_thu.get(b), dem_that.get(b)] for b in sorted(set(dem_thu) | set(dem_that))
                    if dem_thu.get(b) != dem_that.get(b)},
              tep_mau=so, tep_tren_drive=tong)
    loi = []
    if not dem_thu or not ban_thu:
        loi.append('CSDL khôi phục không có bảng / không có bản migration')
    if set(dem_that) - set(dem_thu):
        loi.append(f'thiếu bảng: {sorted(set(dem_that) - set(dem_thu))}')
    kq['dat'] = not loi
    kq['loi'] = loi
    ghi_json(THU_MUC_TT / 'thu_khoi_phuc.json', kq)
    print(json.dumps(kq, ensure_ascii=False, indent=1))
    if loi:
        gui_ntfy(env, 'Bá Nin: thử khôi phục KHÔNG đạt', '; '.join(loi), muc=4, the=('warning',))
        raise SystemExit(1)
    return kq


# ---------- kiểm tra ----------

def _hoat_dong(don_vi):
    return subprocess.run(['systemctl', 'is-active', '--quiet', don_vi]).returncode == 0


def _lay_json(url, gioi_han=10):
    import requests
    r = requests.get(url, timeout=gioi_han)
    r.raise_for_status()
    return r.json()


def ngay_con_chung_thu(ten_mien, cong=443):
    ctx = ssl.create_default_context()
    with socket.create_connection((ten_mien, cong), timeout=10) as s, ctx.wrap_socket(s, server_hostname=ten_mien) as t:
        het = ssl.cert_time_to_seconds(t.getpeercert()['notAfter'])
    return (het - time.time()) / 86400


def phan_tram_dia(duong='/'):
    d = shutil.disk_usage(duong)
    return round(d.used * 100 / d.total, 1)


def don_vi_hong():
    r = subprocess.run(['systemctl', '--failed', '--plain', '--no-legend', '--no-pager'], capture_output=True, text=True)
    return [d.split()[0] for d in r.stdout.splitlines() if d.strip()]


def danh_gia_sao_luu(tt, luc, tuoi_gio=TUOI_SAO_LUU_GIO):
    """Câu báo về sao lưu, hoặc None khi bản mới nhất còn mới."""
    if not tt.get('xong'):
        return 'chưa có lần sao lưu nào xong'
    tuoi = (luc - datetime.fromisoformat(tt['luc'])).total_seconds() / 3600
    if tuoi > tuoi_gio:
        return f'bản sao lưu mới nhất đã {tuoi:.0f} giờ (lần chạy gần nhất hỏng? journalctl -u banin-sao-luu)'
    return None


def thu_drive():
    """Gọi thử Drive một lượt (about) bằng token sao lưu → (loại, chi tiết): 'on'; 'token' = Google từ chối token, phải cấp lại;
    'tam' = mạng / Google bận. Không qua DriveRest: nó thử lại tới 8 lần, quá hạn 2 phút của banin-kiem-tra."""
    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        try:
            creds = Credentials.from_authorized_user_info(json.loads(TEP_TOKEN.read_text(encoding='utf-8')), PHAM_VI)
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


def kiem_token_drive(luc):
    """Câu báo về token Drive, None khi ổn hay máy chưa có token. Giữa hai lượt gọi thử (THU_DRIVE_GIAY) trả kết quả lượt trước; file
    token mới thì thử ngay. Token bị từ chối báo ngay; lỗi tạm phải hỏng THU_DRIVE_LAP lượt liền, và không xóa câu đang báo."""
    if not TEP_TOKEN.is_file():
        return None
    moc, tep = TEP_TOKEN.stat().st_mtime, THU_MUC_TT / 'token_drive.json'
    tt = doc_json(tep, {})
    if tt.get('moc') != moc:
        tt = {'moc': moc}
    if luc.timestamp() - tt.get('luc', 0) >= THU_DRIVE_GIAY:
        loai, chi_tiet = thu_drive()
        tt['luc'] = luc.timestamp()
        tt['tam'] = tt.get('tam', 0) + 1 if loai == 'tam' else 0
        if loai == 'token':
            tt['cau'] = f'máy chủ hết quyền vào Google Drive ({chi_tiet}) — sao lưu và đưa tệp kho lên Drive đang dừng; {CACH_CAP_LAI}'
        elif loai == 'on':
            tt['cau'] = None
        elif tt['tam'] >= THU_DRIVE_LAP and not tt.get('cau'):
            tt['cau'] = f'gọi thử Google Drive hỏng {tt["tam"]} lượt liền ({chi_tiet}) — mạng của máy chủ hoặc Google'
        ghi_json(tep, tt)
    return tt.get('cau')


def nhac_token(env, luc):
    """Nhắc trước hạn: token cấp từ NHAC_TOKEN_NGAY ngày (giờ sửa file token) → một tin ntfy mỗi ngày. Không phải vấn đề: không vào
    Healthchecks. NHAC_TOKEN_DRIVE=0 (app OAuth đã In production) thì thôi."""
    if env.get('NHAC_TOKEN_DRIVE') == '0' or not TEP_TOKEN.is_file():
        return
    tuoi = (luc.timestamp() - TEP_TOKEN.stat().st_mtime) / 86400
    tep = THU_MUC_TT / 'nhac_token_drive.json'
    if tuoi < NHAC_TOKEN_NGAY or luc.timestamp() - doc_json(tep, {}).get('luc', 0) < 86400:
        return
    ghi_json(tep, {'luc': luc.timestamp()})
    gui_ntfy(env, 'Bá Nin: token Google Drive sắp hết hạn',
             f'token Drive của máy chủ đã cấp {int(tuoi)} ngày; app OAuth còn ở Testing thì Google hủy sau 7 ngày — {CACH_CAP_LAI}. App đã '
             'In production thì đặt NHAC_TOKEN_DRIVE=0 trong /etc/banin/van_hanh.env', muc=3, the=('hourglass',))


def kiem(env):
    """{khóa: câu} các vấn đề lúc này."""
    vd = {}
    for dv in DICH_VU:
        if not _hoat_dong(dv):
            vd[f'dv:{dv}'] = f'dịch vụ {dv} không chạy'
    if subprocess.run(['pg_isready', '-q']).returncode != 0:
        vd['dv:postgresql'] = 'PostgreSQL không nhận kết nối'
    try:
        if not _lay_json('http://127.0.0.1:8600/api/v1/suc-khoe', 5).get('ok'):
            vd['api'] = 'API trả lời nhưng báo không ổn (CSDL?)'
    except Exception as e:  # noqa: BLE001 — mọi kiểu hỏng đều là "API không trả lời"
        vd['api'] = f'API trong máy không trả lời ({type(e).__name__})'
    ten_mien = env.get('TEN_MIEN')
    if ten_mien:
        try:
            _lay_json(f'https://{ten_mien}/api/v1/suc-khoe', 15)
        except Exception as e:  # noqa: BLE001
            vd['https'] = f'https://{ten_mien} không trả lời ({type(e).__name__})'
        try:
            con = ngay_con_chung_thu(ten_mien)
            if con < NGAY_CHUNG_THU:
                vd['chung_thu'] = f'chứng thư HTTPS còn {con:.0f} ngày — Caddy không gia hạn được (journalctl -u caddy)'
        except Exception:  # noqa: BLE001 — đã báo ở 'https'
            pass
    pt = phan_tram_dia('/')
    if pt >= NGUONG_DIA[0]:
        vd['dia'] = f'đĩa đã dùng {pt}%' + (' — SẮP ĐẦY' if pt >= NGUONG_DIA[1] else '')
    cau = danh_gia_sao_luu(doc_json(THU_MUC_TT / 'sao_luu.json', {}), bay_gio())
    if cau:
        vd['sao_luu'] = cau
    if doc_env(TEP_ENV_TT).get('TRUNG_TAM_KHO_DRIVE_TOKEN'):
        n = chua_len_drive()
        if n:
            vd['kho_drive'] = f'{n} tệp kho chưa lên Drive quá {CHAM_DRIVE_GIO} giờ (journalctl -u banin-kho-drive)'
    cau = kiem_token_drive(bay_gio())
    if cau:
        vd['token_drive'] = cau
    hong = don_vi_hong()
    if hong:
        vd['hong'] = 'đơn vị systemd hỏng: ' + ', '.join(hong)
    return vd


def kiem_tra(env):
    luc = bay_gio()
    vd = kiem(env)
    tep_tt = THU_MUC_TT / 'canh_bao.json'
    moi, tin = xet_bao(doc_json(tep_tt, {}), vd, luc)
    ghi_json(tep_tt, moi)
    for loai, _, cau in tin:
        if loai == 'het':
            gui_ntfy(env, 'Bá Nin: đã ổn lại', cau, muc=3, the=('white_check_mark',))
        else:
            gui_ntfy(env, 'Bá Nin: máy chủ có chuyện' + (' (vẫn còn)' if loai == 'con' else ''), cau, muc=4, the=('warning',))
    if 'token_drive' not in vd:
        nhac_token(env, luc)
    goi_healthchecks(env, '; '.join(vd.values()) if vd else None)
    print('ổn' if not vd else '; '.join(vd.values()))
    return vd


def dang_chay():
    viec = _psql("select id, loai, tien_do, coalesce(thong_bao, ''), han_thue from viec where trang_thai = 'dang_lam' order by id")
    ket_noi = subprocess.run(['ss', '-Htn', 'state', 'established', '( sport = :8600 )'], capture_output=True, text=True).stdout
    so = len([d for d in ket_noi.splitlines() if d.strip()])
    for v in viec:
        print(f'việc #{v[0]} {v[1]} đang làm {v[2]}% — {v[3]} (hạn thuê {v[4]})')
    print(f'{len(viec)} việc đang làm; {so} kết nối đang mở vào API (app đang nghe sự kiện tự nối lại sau khi chạy lại)')
    return 2 if viec else 0


# ---------- dòng lệnh ----------

def main(argv=None):
    p = argparse.ArgumentParser(prog='banin-van-hanh', description='Vận hành máy chủ trung tâm: sao lưu, khôi phục, tự kiểm')
    con = p.add_subparsers(dest='lenh', required=True)
    s = con.add_parser('sao-luu', help='sao lưu CSDL + cấu hình + kho tệp lên Drive')
    s.add_argument('--giu', type=int, help='số bản CSDL giữ lại (mặc định SAO_LUU_GIU hoặc 30)')
    k = con.add_parser('khoi-phuc', help='khôi phục từ Drive')
    k.add_argument('--liet-ke', action='store_true', help='liệt kê các bản trên Drive')
    k.add_argument('--csdl', help='tên CSDL mới để khôi phục vào (đã có thì dừng)')
    k.add_argument('--ban', help='tên file bản CSDL (mặc định mới nhất)')
    k.add_argument('--kho-tep', help='thư mục để tải các tệp kho còn thiếu vào')
    k.add_argument('--thu', action='store_true', help='thử khôi phục vào CSDL tạm, so với CSDL đang chạy rồi xóa')
    k.add_argument('--mau', type=int, default=20, help='--thu: số tệp kho tải thử (mặc định 20)')
    con.add_parser('kiem-tra', help='tự kiểm, báo ntfy / Healthchecks')
    con.add_parser('dang-chay', help='việc đang làm + kết nối đang mở (mã thoát 2 khi còn việc)')
    con.add_parser('bao-thu', help='gửi một tin thử qua ntfy')
    a = p.parse_args(argv)
    if os.geteuid() != 0:
        raise SystemExit('Chạy bằng root: sudo banin-van-hanh …')
    env = doc_env()
    THU_MUC_TT.mkdir(parents=True, exist_ok=True, mode=0o700)
    if a.lenh == 'sao-luu':
        try:
            sao_luu(env, a.giu or int(env.get('SAO_LUU_GIU') or 30))
        except BaseException as e:
            tt = doc_json(THU_MUC_TT / 'sao_luu.json', {})
            tt['loi_cuoi'] = {'luc': bay_gio().isoformat(), 'loi': f'{type(e).__name__}: {e}'}
            ghi_json(THU_MUC_TT / 'sao_luu.json', tt)
            gui_ntfy(env, 'Bá Nin: sao lưu HỎNG', f'{type(e).__name__}: {e}', muc=4, the=('warning',))
            raise
    elif a.lenh == 'khoi-phuc':
        if a.thu:
            thu_khoi_phuc(env, a.mau)
        elif a.liet_ke:
            dr = drive()
            _, tm_csdl, tm_kho = cac_thu_muc(dr, tao=False)
            for b in ban_trong(dr, tm_csdl) if tm_csdl else []:
                print(f'{b["name"]}\t{int(b.get("size") or 0) / 1e6:.1f} MB')
            print(f'kho tệp trên Drive: {len(ban_trong(dr, tm_kho)) if tm_kho else 0} tệp')
        elif a.csdl or a.kho_tep:
            dr = drive()
            if a.csdl:
                with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
                    dump = Path(tam) / 'khoi_phuc.dump'
                    ten = tai_ban_csdl(dr, a.ban, dump)
                    khoi_phuc_csdl(dump, a.csdl)
                print(f'Đã khôi phục {ten} vào CSDL {a.csdl}: {sum(dem_dong(a.csdl).values())} dòng')
            if a.kho_tep:
                so, tong = tai_kho_tep(dr, a.kho_tep)
                print(f'Kho tệp: tải {so} tệp mới / {tong} tệp trên Drive vào {a.kho_tep}')
        else:
            p.error('khoi-phuc cần --liet-ke, --thu, --csdl hoặc --kho-tep')
    elif a.lenh == 'kiem-tra':
        kiem_tra(env)
    elif a.lenh == 'dang-chay':
        sys.exit(dang_chay())
    elif a.lenh == 'bao-thu':
        if not gui_ntfy(env, 'Bá Nin: tin thử', f'Máy chủ {env.get("TEN_MIEN", socket.gethostname())} gửi tin thử lúc {nhan_gio()}.'):
            raise SystemExit('Không gửi được (thiếu NTFY_URL trong /etc/banin/van_hanh.env?)')


if __name__ == '__main__':
    main()
