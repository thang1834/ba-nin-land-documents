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

TEP_ENV = Path('/etc/banin/van_hanh.env')
TEP_TOKEN = Path('/etc/banin/sao_luu_drive.json')
THU_MUC_TT = Path('/var/lib/banin-van-hanh')
KHO_TEP = Path('/var/lib/banin/kho_tep')
TEP_SO_DO = Path('/var/lib/banin/so_do.json')     # ảnh số đo banin-api ghi khi TRUNG_TAM_SO_DO_TEP trỏ vào đây (trung_tam/quan_sat.py)
SO_DO_NGUONG = {'SO_DO_5XX': 5, 'SO_DO_TU_CHOI': 1}   # mặc định ngưỡng của kiem-tra (van_hanh.env đặt khác; 0 = không báo)
SO_TUYEN_TUAN = 10
CAU_TRUY_VAN_CHAM = 'Truy vấn SQL chậm nhất: GET /api/v1/quan-tri/truy-van-cham (cần pg_stat_statements — docs/quan-tri-may-chu.md mục 4).'
CSDL = 'banin'
CSDL_THU = 'banin_khoi_phuc_thu'
MA_SCRIPTS = Path('/opt/banin/app/scripts')
PHAM_VI = ('https://www.googleapis.com/auth/drive.file',)
TEN_GOC = 'Bá Nin — hệ thống (không sửa)'          # = trung_tam.kho_drive.TEN_GOC; trước 22/11/2026 'Bá Nin — sao lưu máy chủ'
CON_HE_THONG = ('csdl', 'kho_tep')
DICH_VU = ('banin-api', 'banin-tho', 'caddy')
# Thứ trong gói cấu hình mỗi lần sao lưu (không có token / khóa nào: van_hanh.env, sao_luu_drive.json, tệp khóa mã hóa không đi theo)
GOI_HE_THONG = ('/etc/banin/trung_tam.env', '/etc/banin/rust.env', '/etc/banin/cua_tuyen.txt', '/etc/caddy/Caddyfile', '/opt/banin/app/BAN',
                '/var/lib/banin/ban_app')
NGUONG_DIA = (85, 95)              # % dùng: cảnh báo / nguy
TUOI_SAO_LUU_GIO = 3               # bản CSDL mới nhất cũ hơn chừng này giờ → báo (sao lưu mỗi giờ — người dùng chốt 18/11/2026)
NGAY_CHUNG_THU = 14                # Caddy tự gia hạn khi còn 30 ngày; còn dưới 14 ngày nghĩa là gia hạn đang hỏng
NHAC_LAI_GIO = 6
SO_LUONG_TAI_LEN = 6               # tệp kho tải lên Drive cùng lúc
MAU_SHA = re.compile(r'^[0-9a-f]{64}$')
TEP_ENV_TT = Path('/etc/banin/trung_tam.env')
THU_MUC_DAU = '.drive'             # = trung_tam.kho_tep.THU_MUC_DAU: dấu "tệp kho đã lên Drive" khi Drive giữ bản gốc
THU_MUC_BAN_SAO = '.ban_sao'       # = trung_tam.kho_tep.THU_MUC_BAN_SAO: dấu "máy quản trị đã kéo tệp này" (ban-sao xac-nhan)
TEP_LAN_NHAN = 'lan_nhan'          # .ban_sao/lan_nhan: giờ sửa = lần máy quản trị kéo xong gần nhất (ban-sao xac-nhan)
TUOI_BAN_SAO_NGAY = 3              # có .ban_sao/ mà máy quản trị chưa kéo xong chừng này ngày → kiem-tra báo
TUOI_THU_KHOI_PHUC_NGAY = 8        # lần thử khôi phục (Chủ nhật hằng tuần) gần nhất cũ hơn chừng này ngày → kiem-tra báo
CHAM_DRIVE_GIO = 1                 # = trung_tam.kho_drive.CHAM_GIO
THU_DRIVE_GIAY = 15 * 60           # gọi thử Drive bằng token tối đa 15 phút một lần (kiem-tra chạy 5 phút / lần)
THU_DRIVE_LAP = 2                  # lỗi không phải do token (mạng, Google bận): hỏng chừng này lượt gọi thử liền mới báo
VIEC_CHO_PHUT = 60                 # việc chờ quá chừng này phút chưa máy nào nhận → kiem-tra báo (docs/ke-hoach-cai-thien.md PC-1)
# Việc chờ quá VIEC_CHO_PHUT phút chỉ tính khi không máy nào nhận được nó đang làm việc (một việc `dang_lam` còn hạn thuê): việc thường —
# bất cứ máy nào; việc nhắm máy (tham_so.may_tho = id thiết bị) — đúng máy đó; nhắm máy thợ của một người (tham_so.may_tho_cua) — máy
# của người đó. Hàng dài mà máy thợ vẫn đang làm thì không báo. → (việc thường, việc nhắm máy, việc đang làm quá hạn thuê, tên các máy
# được nhắm — '|' và ký tự điều khiển thay bằng dấu cách để psql -A tách cột đúng).
SQL_VIEC_TON = (
    "with ton as (select v.tham_so->>'may_tho' as may, v.tham_so->>'may_tho_cua' as cua from viec v where v.trang_thai = 'cho' and "
    f"coalesce(v.khong_truoc, v.tao_luc) < now() - interval '{VIEC_CHO_PHUT} minutes' and not exists (select 1 from viec d left join "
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
ANH_CHO_GIO = 4
_LOAI_ANH = "('anh_trang', 'anh_ra_soat', 'doc_phieu', 'anh_don')"
SQL_VIEC_ANH_CHO = ("select count(*), 'anh' from viec v where v.trang_thai = 'cho' and v.loai in " + _LOAI_ANH + " and "
                    f"coalesce(v.khong_truoc, v.tao_luc) < now() - interval '{ANH_CHO_GIO} hours' and not exists (select 1 from viec d "
                    "where d.trang_thai = 'dang_lam' and d.han_thue >= now() and d.loai in " + _LOAI_ANH + ")")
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
                                            'tags': list(the)}, timeout=15, verify=True)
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
            requests.post(url.rstrip('/') + '/fail', data=loi.encode('utf-8'), timeout=10, verify=True)
        else:
            requests.get(url, timeout=10, verify=True)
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
        return dr.create(meta, fields='id')['id']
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


def tep_kho(goc=KHO_TEP):
    """{sha256: đường dẫn} của kho tệp trên đĩa (<2>/<2>/<sha256>; tên tạm đang chép dở không tính)."""
    out = {}
    for p in Path(goc).glob('*/*/*'):
        if p.is_file() and MAU_SHA.fullmatch(p.name):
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
    f = dr.upload(nguon, meta, fields='id,name,size,sha256Checksum')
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
        f = rieng.dr.upload(p, {'name': sha, 'parents': [tm_kho], 'properties': {'loai': 'kho_tep'}},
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


# ---------- mã hóa bản dump (PC-2: người dùng chốt 29/11/2026 — khóa ở máy chủ) ----------
# Bản dump CSDL và gói cấu hình (có chuỗi kết nối CSDL) mã hóa trước khi rời máy chủ (Drive, bản sao thứ hai của máy quản trị). Khóa: 32 byte ngẫu nhiên trong TEP_KHOA (root,
# 600; SAO_LUU_KHOA trong van_hanh.env đổi đường dẫn), sinh bằng `khoa tao` (cai_van_hanh.sh gọi; có rồi thì không ghi đè). Dạng tệp
# (= rust/crates/van_hanh/src/ma_hoa.rs): đầu 40 byte = DAU_MA_HOA (16) + dấu vân tay khóa (8) + muối ngẫu nhiên (16); khóa của tệp =
# HKDF-SHA256(khóa, muối, THONG_TIN_MA_HOA); rồi từng khúc KHUC_MA_HOA byte bản rõ → ChaCha20-Poly1305 (nonce = số thứ tự khúc 11 byte
# big-endian + 1 byte "khúc cuối", AAD = 40 byte đầu) — kiểu STREAM của age: đổi / bớt / thêm / đảo khúc nào cũng lộ.

DAU_MA_HOA = b'banin-sao-luu/1\n'  # 16 byte đầu bản mã hóa; bản thô cũ (pg_dump -Fc) bắt đầu bằng PGDMP
DUOI_MA_HOA = '.enc'
KHUC_MA_HOA = 1 << 16
THONG_TIN_MA_HOA = b'banin-sao-luu/1 khoa tep'
TEP_KHOA = Path('/etc/banin/sao_luu_khoa')
DAU_KHOA = 'banin-sao-luu-1:'      # tệp khóa: một dòng DAU_KHOA + 64 chữ hex
CACH_CO_KHOA = 'docs/quan-tri-may-chu.md mục 3, đoạn Khóa mã hóa bản sao lưu'


def tep_khoa(env):
    return Path(env['SAO_LUU_KHOA']) if env.get('SAO_LUU_KHOA') else TEP_KHOA


def van_tay(khoa):
    """8 byte nhận ra khóa (ghi trong đầu bản mã hóa, in ra để đối chiếu bản sao khóa) — không lộ khóa."""
    return hashlib.sha256(b'banin-sao-luu/van-tay\n' + khoa).digest()[:8]


def hien_van_tay(vt):
    return '-'.join(vt.hex()[i:i + 4] for i in range(0, 16, 4))


def doc_khoa(tep):
    """Khóa 32 byte trong `tep`; thiếu, quyền rộng hơn 600 / không thuộc người chạy (máy POSIX — Windows không có bit quyền kiểu đó, bỏ
    qua phần này), dạng lạ → dừng, câu báo không bao giờ chứa nội dung tệp."""
    tep = Path(tep)
    if not tep.is_file():
        raise SystemExit(f'Chưa có khóa mã hóa bản sao lưu {tep} — sinh: sudo banin-van-hanh khoa tao; dựng lại máy thì chép bản sao khóa '
                         f'cất ở máy quản trị vào đó ({CACH_CO_KHOA})')
    if os.name == 'posix':
        st = tep.stat()
        if st.st_mode & 0o077 or st.st_uid != os.geteuid():
            raise SystemExit(f'Tệp khóa {tep} phải thuộc người chạy lệnh (root), quyền 600 — đang {oct(st.st_mode & 0o777)[2:]}: '
                             f'sudo chown root:root {tep} && sudo chmod 600 {tep}')
    dong = tep.read_text(encoding='ascii', errors='replace').strip()
    hex_ = dong[len(DAU_KHOA):] if dong.startswith(DAU_KHOA) else ''
    if len(hex_) != 64 or not all(c in '0123456789abcdef' for c in hex_):
        raise SystemExit(f'Tệp khóa {tep} dạng lạ (cần một dòng {DAU_KHOA}<64 chữ hex>) — chép lại bản sao khóa ({CACH_CO_KHOA})')
    return bytes.fromhex(hex_)


def tao_khoa(tep):
    """Sinh khóa mới vào `tep` (quyền 600 ngay lúc tạo) → True; đã có tệp thì không ghi đè → False."""
    tep = Path(tep)
    tep.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(tep, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as f:
        f.write(DAU_KHOA + os.urandom(32).hex() + '\n')
        f.flush()
        os.fsync(f.fileno())               # mất điện ngay sau khi sinh: không để lại tệp khóa rỗng
    return True


def _aead_tep(khoa, muoi):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return ChaCha20Poly1305(HKDF(hashes.SHA256(), 32, muoi, THONG_TIN_MA_HOA).derive(khoa))


def _nonce(i, cuoi):
    return i.to_bytes(11, 'big') + (b'\x01' if cuoi else b'\x00')


def ma_hoa_tep(nguon, dich, khoa, muoi=None):
    """Mã hóa `nguon` → `dich` theo từng khúc (không giữ cả bản dump trong bộ nhớ). `muoi` chỉ test đặt (bộ vector chung với bản Rust);
    mặc định muối ngẫu nhiên mỗi tệp."""
    dau = DAU_MA_HOA + van_tay(khoa) + (os.urandom(16) if muoi is None else muoi)
    aead = _aead_tep(khoa, dau[24:])
    with open(nguon, 'rb') as v, open(dich, 'wb') as r:
        r.write(dau)
        i, khuc = 0, v.read(KHUC_MA_HOA)
        while True:
            sau = v.read(KHUC_MA_HOA) if len(khuc) == KHUC_MA_HOA else b''
            r.write(aead.encrypt(_nonce(i, not sau), khuc, dau))
            if not sau:
                return
            i, khuc = i + 1, sau


def la_ban_ma_hoa(p):
    with open(p, 'rb') as f:
        return f.read(len(DAU_MA_HOA)) == DAU_MA_HOA


def giai_ma_tep(nguon, dich, khoa, ten, fd=None):
    """Giải mã `nguon` → `dich` (`fd`: ghi thẳng vào tệp `dich` đã mở sẵn bằng O_EXCL, không mở lại theo tên). Khóa khác khóa đã mã
    hóa, tệp bị sửa / cắt cụt → dừng, xóa `dich` (không để lại bản giải mã nửa vời)."""
    from cryptography.exceptions import InvalidTag
    try:
        with open(nguon, 'rb') as v, (open(dich, 'wb') if fd is None else os.fdopen(fd, 'wb')) as r:
            dau = v.read(40)
            if len(dau) < 40 or not dau.startswith(DAU_MA_HOA):
                raise SystemExit(f'{ten}: không phải bản mã hóa của banin-van-hanh / đầu tệp hỏng — chọn bản khác bằng --ban')
            if dau[16:24] != van_tay(khoa):
                raise SystemExit(f'{ten}: mã hóa bằng khóa dấu vân tay {hien_van_tay(dau[16:24])}, khóa của máy này là '
                                 f'{hien_van_tay(van_tay(khoa))} — chép đúng bản sao khóa vào tệp khóa ({CACH_CO_KHOA})')
            aead = _aead_tep(khoa, dau[24:])
            i, khuc = 0, v.read(KHUC_MA_HOA + 16)
            while True:
                sau = v.read(KHUC_MA_HOA + 16) if len(khuc) == KHUC_MA_HOA + 16 else b''
                try:
                    r.write(aead.decrypt(_nonce(i, not sau), khuc, dau))
                except InvalidTag:
                    raise SystemExit(f'{ten}: bản mã hóa hỏng hoặc bị sửa (khúc {i}) — không giải mã; chọn bản khác bằng --ban') from None
                if not sau:
                    return
                i, khuc = i + 1, sau
    except BaseException:
        Path(dich).unlink(missing_ok=True)
        raise


def ban_de_khoi_phuc(dump, ten, env, thu_muc=None):
    """Bản dump đưa vào pg_restore: bản mã hóa (nhận theo đầu tệp) → giải mã ra <thu_muc | thư mục của dump>/<tên dump>.ro (thư mục
    tạm của root); bản thô cũ (trước 29/11/2026, chưa mã hóa) → chính nó, không cần khóa. Tên đuôi .enc mà đầu tệp không phải bản mã
    hóa → dừng."""
    dump = Path(dump)
    if not la_ban_ma_hoa(dump):
        if ten.endswith(DUOI_MA_HOA):
            raise SystemExit(f'{ten}: không phải bản mã hóa của banin-van-hanh / đầu tệp hỏng — chọn bản khác bằng --ban')
        return dump
    ro = Path(thu_muc or dump.parent) / (dump.name + '.ro')
    giai_ma_tep(dump, ro, doc_khoa(tep_khoa(env)), ten)
    return ro


# ---------- sao lưu ----------

def dump_csdl(dich, ten=CSDL):
    with open(dich, 'wb') as f:
        chay(['runuser', '-u', 'postgres', '--', 'pg_dump', '-Fc', '-d', ten], stdout=f)


def goi_he_thong(dich, cac_duong=GOI_HE_THONG):
    with tarfile.open(dich, 'w:gz') as tar:
        for d in cac_duong:
            if Path(d).exists():
                tar.add(d, arcname=d.lstrip('/'))


def sao_luu(env):
    bat_dau = time.monotonic()
    tt = {'luc': bay_gio().isoformat()}
    khoa = doc_khoa(tep_khoa(env))             # thiếu / sai khóa: dừng trước khi dump hay gọi Drive — không bao giờ tải bản thô lên
    dr = drive()
    _, tm_csdl, tm_kho = cac_thu_muc(dr)
    nhan = nhan_gio()
    with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
        tho = Path(tam) / f'banin-{nhan}.dump'
        dump_csdl(tho)
        dump = tho.with_name(tho.name + DUOI_MA_HOA)
        ma_hoa_tep(tho, dump, khoa)
        tho.unlink()
        f = _tai_len_kiem(dr, dump, {'name': dump.name, 'parents': [tm_csdl], 'properties': {'loai': 'csdl'}})
        tt['csdl'] = {'ten': dump.name, 'byte': int(f.get('size') or dump.stat().st_size)}
        goi_tho = Path(tam) / f'he_thong-{nhan}.tar.gz'
        goi_he_thong(goi_tho)                  # có chuỗi kết nối CSDL (trung_tam.env): cũng mã hóa, cùng khóa / cùng dạng tệp
        goi = goi_tho.with_name(goi_tho.name + DUOI_MA_HOA)
        ma_hoa_tep(goi_tho, goi, khoa)
        goi_tho.unlink()
        _tai_len_kiem(dr, goi, {'name': goi.name, 'parents': [tm_csdl], 'properties': {'loai': 'he_thong'}})
    tren_dia = tep_kho()
    thieu = tep_thieu(tren_dia, ban_trong(dr, tm_kho))
    so_byte = tai_len_song_song(tm_kho, [(sha, tren_dia[sha]) for sha in thieu])
    tt['kho_tep'] = {'tren_dia': len(tren_dia), 'tai_len': len(thieu), 'byte_tai_len': so_byte}
    tt['giay'] = round(time.monotonic() - bat_dau, 1)
    tt['xong'] = True
    ghi_json(THU_MUC_TT / 'sao_luu.json', tt)
    print(json.dumps(tt, ensure_ascii=False))
    return tt


# ---------- khôi phục ----------

def _psql(sql, csdl=CSDL):
    r = chay(['runuser', '-u', 'postgres', '--', 'psql', '-XAtq', '-d', csdl, '-c', sql], capture_output=True, text=True)
    return [d.split('|') for d in r.stdout.splitlines() if d]


TEN_SQL = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _ten_sql(ten, loai):
    """Tên ghép vào câu SQL (bảng, CSDL): chỉ nhận chữ ASCII, số, _ (không bắt đầu bằng số); tên lạ thì dừng — không trích dẫn bằng cách nhân
    đôi dấu nháy (\\ trước ' lọt qua khi máy chủ đặt standard_conforming_strings=off). Tên lạ in bằng ascii(): ký tự ngoài ASCII (dấu cách
    không ngắt, ký tự không bề rộng, chữ trông giống chữ Latin) hiện thành dãy thoát, và bản Rust in trùng từng ký tự."""
    if not TEN_SQL.fullmatch(ten):
        raise SystemExit(f'{loai} tên lạ {ten!a} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)')
    return ten


def co_csdl(ten):
    return bool(_psql(f"select 1 from pg_database where datname = '{_ten_sql(ten, 'CSDL')}'", 'postgres'))


def dem_dong(csdl):
    """{bảng: số dòng} mọi bảng của schema public (đếm thật, không ước lượng). Tên bảng lấy từ pg_tables, tên lạ thì dừng (_ten_sql);
    một cột nên | trong tên là của tên (để tên đó bị từ chối nguyên vẹn)."""
    bang = ['|'.join(d) for d in _psql("select tablename from pg_tables where schemaname = 'public' order by 1", csdl)]
    if not bang:
        return {}
    sql = ' union all '.join(f"select '{b}', count(*) from public.\"{b}\"" for b in (_ten_sql(b, 'Bảng') for b in bang))
    return {b: int(n) for b, n in _psql(sql, csdl)}


def chon_ban_csdl(ds, ban, kiem_co=False, noi='trên Drive'):
    """Bản CSDL sẽ khôi phục: đúng tên `ban`, hay bản mới nhất (tên lớn nhất). kiem_co (khoi-phuc --csdl không --ban): bản mới nhất nhỏ
    chưa tới một nửa bản lớn nhất → dừng, bắt chọn rõ — máy mới dựng lại mà đã chạy sao-luu thì bản mới nhất là của CSDL TRỐNG."""
    if ban:
        ds = [b for b in ds if b['name'] == ban]
    if not ds:
        raise SystemExit(f'Không có bản CSDL {ban or ""} {noi}')
    b = max(ds, key=lambda b: b['name'])
    if kiem_co and not ban:
        lon = max(ds, key=lambda x: int(x.get('size') or 0))
        co_b, co_lon = int(b.get('size') or 0), int(lon.get('size') or 0)
        if co_b * 2 < co_lon:
            raise SystemExit(f'Bản CSDL mới nhất {b["name"]} ({co_b / 1e6:.1f} MB) chưa bằng một nửa bản lớn nhất {lon["name"]} '
                             f'({co_lon / 1e6:.1f} MB) — có thể là bản của CSDL trống (máy mới đã chạy sao-luu); chọn rõ bằng --ban <tên> '
                             '(xem khoi-phuc --liet-ke)')
    return b


def tai_ban_csdl(dr, ban, dich, kiem_co=False):
    _, tm_csdl, _ = cac_thu_muc(dr, tao=False)
    if not tm_csdl:
        raise SystemExit('Drive chưa có bản sao lưu nào (chưa chạy sao-luu lần nào?)')
    ds = [b for b in ban_trong(dr, tm_csdl) if (b.get('properties') or {}).get('loai') == 'csdl']
    b = chon_ban_csdl(ds, ban, kiem_co)
    dr.download(b['id'], dich, expected_sha256=b.get('sha256Checksum'))
    return b['name']


# ---------- bản sao thứ hai trên máy quản trị (KT-7: trung_tam/trien_khai/keo_ban_sao.py kéo qua ssh mỗi đêm) ----------

def ban_csdl_nguon(nguon):
    """Các bản dump trong <nguon>/csdl (thư mục bản sao máy quản trị kéo về, đã chép lên máy chủ) — dạng như ban_trong của Drive; bản
    mã hóa (.dump.enc, từ 29/11/2026) và bản thô cũ (.dump)."""
    cac = (p for p in (Path(nguon) / 'csdl').glob('banin-*.dump*') if p.name.endswith(('.dump', '.dump' + DUOI_MA_HOA)))
    return [{'name': p.name, 'size': str(p.stat().st_size), 'p': p} for p in sorted(cac) if p.is_file()]


def kiem_dump_nguon(p):
    """<dump>.sha256 (keo_ban_sao.py ghi cạnh bản dump) có thì sha256 của bản dump phải khớp — lệch thì dừng trước khi khôi phục."""
    tep = Path(p).with_name(Path(p).name + '.sha256')
    if tep.is_file() and sha256_tep(p) != (tep.read_text(encoding='ascii').split() or [''])[0]:
        raise SystemExit(f'{Path(p).name}: sha256 không khớp {tep.name} — bản dump hỏng, chọn bản khác bằng --ban')


def chep_kho_tep(nguon, dich):
    """Chép các tệp kho còn thiếu từ <nguon>/kho_tep vào dich (<2>/<2>/<sha256>), kiểm sha256 từng tệp → (số chép, số tệp trong nguồn).
    Tệp lệch sha256 thì bỏ, chép hết phần còn lại rồi dừng báo."""
    tren_nguon, so, lech = tep_kho(Path(nguon) / 'kho_tep'), 0, []
    for sha, p in sorted(tren_nguon.items()):
        d = Path(dich) / sha[:2] / sha[2:4] / sha
        if d.is_file():
            continue
        if sha256_tep(p) != sha:
            lech.append(sha[:12])
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        tam = d.with_name(d.name + '.tam')
        shutil.copyfile(p, tam)
        os.replace(tam, d)
        so += 1
    if lech:
        raise SystemExit(f'Kho tệp: đã chép {so} tệp; {len(lech)} tệp trong {nguon} lệch sha256, bỏ qua: {", ".join(lech[:20])}')
    return so, len(tren_nguon)


def _dau_ban_sao(goc, sha):
    return Path(goc) / THU_MUC_BAN_SAO / sha[:2] / sha[2:4] / sha


def liet_ke_ban_sao(goc=KHO_TEP):
    """Mọi tệp kho máy chủ biết: trên đĩa, hay đã rời đĩa mà có dấu .drive/ (bản gốc trên Drive) → {'tep': [[sha256, số byte | None
    (chỉ còn trên Drive), máy quản trị đã nhận], …]} xếp theo sha256."""
    goc, tep = Path(goc), {}
    for sha, p in tep_kho(goc).items():
        try:
            tep[sha] = p.stat().st_size
        except FileNotFoundError:            # dong-bo vừa dọn
            pass
    for p in (goc / THU_MUC_DAU).glob('*/*/*'):
        if MAU_SHA.fullmatch(p.name) and p.is_file():
            tep.setdefault(p.name, None)
    return {'tep': [[sha, co, _dau_ban_sao(goc, sha).is_file()] for sha, co in sorted(tep.items())]}


def ban_sao_csdl(ra, env, ten=CSDL):
    """pg_dump vào tệp tạm, mã hóa (máy quản trị chỉ giữ bản mã hóa) rồi ghi ra `ra` (luồng nhị phân — stdout của ssh): một dòng JSON
    {ten, byte, sha256} của bản mã hóa, rồi đúng `byte` byte."""
    khoa = doc_khoa(tep_khoa(env))
    with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
        tho = Path(tam) / f'banin-{nhan_gio()}.dump'
        dump_csdl(tho, ten)
        dump = tho.with_name(tho.name + DUOI_MA_HOA)
        ma_hoa_tep(tho, dump, khoa)
        tho.unlink()
        dau = {'ten': dump.name, 'byte': dump.stat().st_size, 'sha256': sha256_tep(dump)}
        ra.write(json.dumps(dau, ensure_ascii=False).encode('utf-8') + b'\n')
        with open(dump, 'rb') as f:
            shutil.copyfileobj(f, ra, 1 << 20)
        ra.flush()
    return dau


def ban_sao_tai(cac_sha, ra, goc=KHO_TEP, tao_drive=None, in_loi=lambda s: print(s, file=sys.stderr)):
    """Ghi ra `ra` một luồng tar (không nén — PDF / ảnh đã nén) các tệp kho `cac_sha`, tên mục = sha256. Tệp trên đĩa đọc thẳng (không cần
    Drive); tệp đã rời đĩa (có dấu .drive/) thì tải từ Drive bằng token sao lưu vào thư mục tạm — Drive hỏng một lần thì thôi gọi Drive
    lượt này. Tệp không lấy được thì bỏ (máy quản trị đếm là chưa nhận, đêm sau xin lại) → (số tệp ghi, số tệp bỏ)."""
    goc, so, bo, dr, drive_hong = Path(goc), 0, 0, None, False
    with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam, tarfile.open(fileobj=ra, mode='w|') as tar:
        for sha in cac_sha:
            if not MAU_SHA.fullmatch(sha):
                bo += 1
                continue
            p = goc / sha[:2] / sha[2:4] / sha
            if not p.is_file():
                dau = goc / THU_MUC_DAU / sha[:2] / sha[2:4] / sha
                id_ = dau.read_text(encoding='ascii').strip() if dau.is_file() else ''
                if not id_ or drive_hong:
                    bo += 1
                    continue
                p = Path(tam) / sha
                try:
                    dr = dr or (tao_drive or drive)()
                    dr.download(id_, p, expected_sha256=sha)
                except (Exception, SystemExit) as e:  # noqa: BLE001 — token chết / thiếu (drive() ném SystemExit), mạng: bỏ các tệp
                    # chỉ còn trên Drive, lượt sau thử lại — không để lỗi làm đứt luồng tar (các tệp sau không bao giờ kéo được)
                    in_loi(f'ban-sao tai: Drive không tải được {sha[:12]}… ({type(e).__name__}) — bỏ các tệp chỉ còn trên Drive lượt này')
                    drive_hong, bo = True, bo + 1
                    continue
            try:
                tar.add(p, arcname=sha, recursive=False)
                so += 1
            except FileNotFoundError:                  # dong-bo vừa dọn giữa chừng: đêm sau tải từ Drive
                bo += 1
            if p.parent == Path(tam):
                p.unlink(missing_ok=True)
    ra.flush()
    return so, bo


def ban_sao_xac_nhan(cac_sha, goc=KHO_TEP):
    """Ghi dấu rỗng .ban_sao/<2>/<2>/<sha256> cho các tệp máy quản trị đã nhận đúng sha256 → số dấu mới. Thư mục .ban_sao có rồi thì
    `kho_drive dong-bo` không dọn việc đã xong những tệp chưa có dấu (đọc được bằng người dùng banin: thư mục 755, dấu 644)."""
    moi = 0
    for sha in cac_sha:
        if not MAU_SHA.fullmatch(sha):
            continue
        d = _dau_ban_sao(goc, sha)
        if d.is_file():
            continue
        for cha in (d.parents[2], d.parents[1], d.parent):
            if not cha.is_dir():
                cha.mkdir(exist_ok=True)
                os.chmod(cha, 0o755)  # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions -- thư mục dấu .ban_sao chỉ chứa tên sha256 rỗng, người dùng banin phải đọc được (docstring trên)
        d.touch()
        os.chmod(d, 0o644)
        moi += 1
    lan = Path(goc) / THU_MUC_BAN_SAO / TEP_LAN_NHAN       # keo_ban_sao.py gọi xac-nhan cuối MỖI lượt kéo xong, kể cả không có gì mới
    if lan.parent.is_dir():
        lan.touch()
        os.chmod(lan, 0o644)
    return moi


def doc_sha_vao(vao):
    """Các dòng sha256 đọc từ `vao` (stdin của ssh), bỏ dòng trống / dòng lạ."""
    return [x.strip() for x in vao if MAU_SHA.fullmatch(x.strip())]


def _loc_danh_sach_khoi_phuc(dong):
    """Bỏ mục COMMENT ON EXTENSION khỏi danh sách `pg_restore -l`: extension tạo trước bằng postgres (superuser) nên
    owner là postgres, pg_restore --role banin chạy COMMENT ON EXTENSION sẽ dừng `must be owner of extension`
    (thử khôi phục 21/12/2026 hỏng ở đúng câu này). Comment chỉ là mô tả, bỏ không mất dữ liệu/quyền nào."""
    return [d for d in dong if not re.match(r'\d+; \d+ \d+ COMMENT - EXTENSION\b', d)]


def khoi_phuc_csdl(dump, ten):
    if co_csdl(ten):
        raise SystemExit(f'CSDL {ten} đã có — khôi phục chỉ vào CSDL mới (xóa trước nếu chắc chắn: sudo -u postgres dropdb {ten})')
    with open(dump, 'rb') as f:     # đưa qua stdin: thư mục tạm thuộc root (700), postgres không đọc được file
        danh_sach = chay(['runuser', '-u', 'postgres', '--', 'pg_restore', '-l'], stdin=f,
                         capture_output=True, text=True).stdout.splitlines()
    loc = _loc_danh_sach_khoi_phuc(danh_sach)
    tep_loc = None
    if len(loc) != len(danh_sach):
        fd, tep_loc = tempfile.mkstemp(prefix='banin-khoi-phuc-', suffix='.list')
        with os.fdopen(fd, 'wb') as f:
            f.write(('\n'.join(loc) + '\n').encode())
        os.chmod(tep_loc, 0o644)    # pg_restore chạy bằng postgres phải đọc được danh sách đã lọc
    try:
        chay(['runuser', '-u', 'postgres', '--', 'createdb', '-O', CSDL, ten])
        # Dump của CSDL thật mang CREATE EXTENSION pg_stat_statements; pg_restore chạy --role banin (không phải superuser) nên
        # dừng ngay ở đó (thử khôi phục 20/12/2026 hỏng) — tạo trước bằng postgres thì câu trong dump thành IF NOT EXISTS no-op.
        # Máy không có gói extension thì bỏ qua (dump cũ không có extension vẫn khôi phục như trước).
        _psql("DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg_stat_statements') "
              "THEN EXECUTE 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements'; END IF; END $$", ten)
        lenh = ['runuser', '-u', 'postgres', '--', 'pg_restore', '--exit-on-error', '--no-owner', '--role', CSDL, '-d', ten]
        if tep_loc:
            lenh += ['-L', tep_loc]
        with open(dump, 'rb') as f:
            chay(lenh, stdin=f)
    finally:
        if tep_loc:
            os.unlink(tep_loc)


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
        if MAU_SHA.fullmatch(f['name']) and not p.is_file():
            can.append((f['id'], f['name'], p))
    from concurrent.futures import ThreadPoolExecutor
    import threading
    rieng = threading.local()

    def mot(v):
        if not hasattr(rieng, 'dr'):
            rieng.dr = drive()
        rieng.dr.download(v[0], v[2], expected_sha256=v[1])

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
        dump = ban_de_khoi_phuc(dump, kq['ban'], env)
        try:
            khoi_phuc_csdl(dump, CSDL_THU)
            ban_thu = _psql("SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') FROM _sqlx_migrations WHERE success", CSDL_THU)
            ban_that = _psql("SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') FROM _sqlx_migrations WHERE success")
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
    return kq


def chay_thu_khoi_phuc(env, mau):
    """`khoi-phuc --thu`: không đạt → mã thoát 1 (thu_khoi_phuc đã ghi kết quả, đã báo); hỏng giữa chừng (sai / thiếu khóa, Drive,
    pg_restore, bảng tên lạ…) → ghi thu_khoi_phuc.json `dat: false` (không để kết quả "đạt" tuần trước nằm lại), báo ntfy, để lỗi đi tiếp
    — như sao-luu. kiem-tra đọc tệp đó (danh_gia_thu_khoi_phuc)."""
    try:
        kq = thu_khoi_phuc(env, mau)
    except BaseException as e:
        cau = f'{type(e).__name__}: {e}'
        ghi_json(THU_MUC_TT / 'thu_khoi_phuc.json', {'luc': bay_gio().isoformat(), 'dat': False, 'loi': [cau]})
        gui_ntfy(env, 'Bá Nin: thử khôi phục HỎNG', cau, muc=4, the=('warning',))
        raise
    if not kq['dat']:
        raise SystemExit(1)


# ---------- kiểm tra ----------

def _hoat_dong(don_vi):
    return subprocess.run(['systemctl', 'is-active', '--quiet', don_vi]).returncode == 0


def _lay_json(url, gioi_han=10):
    import requests
    # verify=True tường minh: health-check công khai qua https phải kiểm chứng thư
    # (CodeQL insecure SSL/TLS); đường http://127.0.0.1 trong máy không có TLS để kiểm.
    r = requests.get(url, timeout=gioi_han, verify=True)
    r.raise_for_status()
    return r.json()


def ngay_con_chung_thu(ten_mien, cong=443):
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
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


def danh_gia_thu_khoi_phuc(tt, luc, tuoi_ngay=TUOI_THU_KHOI_PHUC_NGAY):
    """Câu báo về lần thử khôi phục gần nhất (thu_khoi_phuc.json): không đạt / hỏng, hay quá `tuoi_ngay` ngày chưa thử lại (timer
    Chủ nhật không chạy); None khi ổn hay máy chưa thử lần nào."""
    if not tt.get('luc'):
        return None
    if not tt.get('dat'):
        loi = tt.get('loi') if isinstance(tt.get('loi'), list) else []
        return (f'lần thử khôi phục gần nhất KHÔNG đạt: {"; ".join(str(x) for x in loi)} — bản sao lưu có thể không dùng được '
                '(sudo banin-van-hanh khoi-phuc --thu)')
    ngay = (luc - datetime.fromisoformat(tt['luc'])).total_seconds() / 86400
    if ngay > tuoi_ngay:
        return f'lần thử khôi phục gần nhất đã {int(ngay)} ngày (journalctl -u banin-thu-khoi-phuc)'
    return None


def danh_gia_khoa(env):
    """Câu báo về khóa mã hóa bản sao lưu: thiếu / quyền rộng / dạng lạ (câu của doc_khoa), dấu vân tay khác SAO_LUU_VAN_TAY trong
    van_hanh.env (khóa đã bị thay — bản sao lưu mới không mở được bằng bản sao khóa ở máy quản trị), hay chưa ghi SAO_LUU_VAN_TAY
    (chưa xác nhận đã cất bản sao khóa); None khi khớp."""
    try:
        vt = hien_van_tay(van_tay(doc_khoa(tep_khoa(env))))
    except SystemExit as e:
        return str(e)
    mong = (env.get('SAO_LUU_VAN_TAY') or '').strip()
    if not mong:
        return (f'chưa ghi SAO_LUU_VAN_TAY={vt} vào /etc/banin/van_hanh.env — cất bản sao khóa mã hóa bản sao lưu ở máy quản trị rồi '
                f'ghi dòng đó ({CACH_CO_KHOA})')
    if mong != vt:
        return (f'khóa mã hóa bản sao lưu đã đổi: dấu vân tay {vt}, SAO_LUU_VAN_TAY ghi {mong} — bản sao lưu mới không mở được bằng '
                f'bản sao khóa đang cất; chép lại đúng khóa hoặc cất khóa mới ({CACH_CO_KHOA})')
    return None


def danh_gia_ban_sao(goc, luc, tuoi_ngay=TUOI_BAN_SAO_NGAY):
    """Câu báo khi kho đang giữ tệp chờ máy quản trị kéo (.ban_sao/ có) mà lần kéo xong gần nhất (.ban_sao/lan_nhan, chưa có thì giờ
    sửa của .ban_sao/) cũ hơn `tuoi_ngay` ngày; None khi ổn hay chưa dùng bản sao máy quản trị."""
    d = Path(goc) / THU_MUC_BAN_SAO
    try:
        moc = (d / TEP_LAN_NHAN if (d / TEP_LAN_NHAN).is_file() else d).stat().st_mtime
    except OSError:
        return None
    ngay = (luc.timestamp() - moc) / 86400
    if ngay <= tuoi_ngay:
        return None
    return (f'máy quản trị chưa kéo bản sao {int(ngay)} ngày — máy chủ giữ trên đĩa mọi tệp kho máy đó chưa nhận, bộ đệm sẽ đầy dần '
            'tới trần (máy quản trị bật chưa? xem nhat_ky.txt của keo_ban_sao.py, docs/quan-tri-may-chu.md mục 3)')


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


def viec_ton():
    """(số việc thường, số việc nhắm máy chờ quá VIEC_CHO_PHUT phút mà không máy nhận được nào đang làm — việc hẹn giờ tính từ giờ hẹn —,
    số việc đang làm đã quá hạn thuê, tên các máy được nhắm); không hỏi được CSDL hay câu trả lời lạ → None."""
    try:
        d = _psql(SQL_VIEC_TON)
    except (OSError, subprocess.CalledProcessError):
        return None
    if len(d) != 1 or len(d[0]) != 4 or not all(x.isascii() and x.isdigit() for x in d[0][:3]):
        return None
    return int(d[0][0]), int(d[0][1]), int(d[0][2]), d[0][3]


def viec_anh_cho():
    """Số việc ảnh chờ quá ANH_CHO_GIO giờ; không hỏi được CSDL hay câu trả lời lạ → None."""
    try:
        d = _psql(SQL_VIEC_ANH_CHO)
    except (OSError, subprocess.CalledProcessError):
        return None
    if len(d) != 1 or len(d[0]) != 2 or d[0][1] != 'anh' or not (d[0][0].isascii() and d[0][0].isdigit()):
        return None
    return int(d[0][0])


# ---------- số đo theo tuyến (PC-1): cửa ghi xuống PostgreSQL (so_do_tuyen / so_do_meta); ảnh tệp cũ chỉ còn là đường lui ----------
def _la_nguyen(x):
    return type(x) is int and x >= 0


def _la_so(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def _dong_so_do(x):
    """[số, 5xx, chậm, tổng ms, lớn nhất ms] → list (hai số cuối float) | None khi sai dạng."""
    if not (isinstance(x, list) and len(x) == 5 and all(_la_nguyen(v) for v in x[:3]) and all(_la_so(v) for v in x[3:])):
        return None
    return [x[0], x[1], x[2], float(x[3]), float(x[4])]


def _bang_so_do(x):
    """{mẫu tuyến: dòng} → dict đã chuẩn | None khi có dòng sai dạng."""
    if not isinstance(x, dict):
        return None
    out = {}
    for k, v in x.items():
        d = _dong_so_do(v)
        if d is None:
            return None
        out[k] = d
    return out


def _dau_so_do(d):
    """Phần nhận ra tiến trình {pid, tu_luc, tu_choi, tuyen} của ảnh / trạng thái → dict | None."""
    if not (isinstance(d, dict) and _la_nguyen(d.get('pid')) and _la_so(d.get('tu_luc')) and _la_nguyen(d.get('tu_choi'))):
        return None
    tuyen = _bang_so_do(d.get('tuyen'))
    return None if tuyen is None else {'pid': d['pid'], 'tu_luc': float(d['tu_luc']), 'tu_choi': d['tu_choi'], 'tuyen': tuyen}


def doc_so_do():
    """Ảnh số đo mới nhất của banin-api | None: chưa bật / chưa có yêu cầu nào / sai dạng — kiem-tra bỏ qua phần này.
    Đọc từ PostgreSQL (so_do_meta + so_do_tuyen — cửa ghi mỗi 60 giây, PC-1); CSDL chưa có bảng / không đọc được / hàng sai dạng
    thì về ảnh tệp cũ (TEP_SO_DO, bản Python ghi khi còn TRUNG_TAM_SO_DO_TEP)."""
    try:
        meta = _psql("SELECT pid, tu_luc, tu_choi FROM so_do_meta WHERE khoa = 'chinh'")
        if meta:
            pid, tu_luc, tu_choi = meta[0]
            tuyen = {d[0]: [int(d[1]), int(d[2]), int(d[3]), float(d[4]), float(d[5])]
                     for d in _psql('SELECT tuyen, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms FROM so_do_tuyen '
                                    f'WHERE tu_luc = {float(tu_luc)} ORDER BY tong_ms DESC, tuyen ASC')}
            anh = _dau_so_do({'pid': int(pid), 'tu_luc': float(tu_luc), 'tu_choi': int(tu_choi), 'tuyen': tuyen})
            if anh is not None:
                return anh
    except Exception:          # CSDL chưa lên / chưa chạy migration / hàng sai dạng: về tệp cũ, không làm hỏng kiem-tra
        pass
    return _dau_so_do(doc_json(TEP_SO_DO, None))


def doc_tt_so_do():
    """Trạng thái kiem-tra giữ (THU_MUC_TT/so_do.json): ảnh lần trước + số cộng dồn tuần này (cong) + bảng tuần trước | None."""
    d = doc_json(THU_MUC_TT / 'so_do.json', None)
    tt = _dau_so_do(d)
    if tt is None or not isinstance(d.get('tuan'), str) or (cong := _bang_so_do(d.get('cong'))) is None:
        return None
    tt['tuan'], tt['cong'] = d['tuan'], cong
    tr = d.get('tuan_truoc')
    if isinstance(tr, dict) and isinstance(tr.get('tuan'), str) and isinstance(tr.get('bang'), list):
        bang = [[r[0], *x] for r in tr['bang'] if isinstance(r, list) and len(r) == 6 and isinstance(r[0], str)
                and (x := _dong_so_do(r[1:])) is not None]
        if len(bang) == len(tr['bang']):
            tt['tuan_truoc'] = {'tuan': tr['tuan'], 'bang': bang}
    return tt


def thu_hai(luc):
    """Ngày thứ Hai (giờ Việt Nam) của tuần chứa `luc` — 'yyyy-mm-dd'."""
    from datetime import timedelta
    d = (luc + timedelta(hours=7)).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def bang_tuan(cong):
    """SO_TUYEN_TUAN tuyến tốn nhiều thời gian nhất (tổng ms, cùng thì theo tên) → [[tuyến, số, 5xx, chậm, tổng ms, lớn nhất ms]]."""
    return [[t, *d] for t, d in sorted(cong.items(), key=lambda kv: (-kv[1][3], kv[0]))[:SO_TUYEN_TUAN]]


def _ms(x):
    return int(x + 0.5)


def cau_bang(bang):
    return [f'{i}. {t} — {so} lần, tb {_ms(tong / so) if so else 0} ms, lớn nhất {_ms(lon)} ms, chậm {cham}, 5xx {loi}'
            for i, (t, so, loi, cham, tong, lon) in enumerate(bang, 1)]


def _ngay_vn(iso):
    y, m, d = iso.split('-') if iso.count('-') == 2 else ('', '', iso)
    return f'{d}/{m}/{y}' if y else iso


def _nguong(env, k):
    v = env.get(k)
    return int(v) if v is not None and v.isascii() and v.isdigit() else SO_DO_NGUONG[k]


def so_do_kiem(env, luc):
    """kiem-tra đọc số đo (PC-1): so ảnh TEP_SO_DO với ảnh lần trước (cùng tiến trình — pid + tu_luc — thì trừ; khác thì cả ảnh là phần
    mới) → lỗi 5xx / 503 của cổng phiên CSDL từ lần kiểm trước vượt ngưỡng (van_hanh.env SO_DO_5XX, SO_DO_TU_CHOI; 0 = không báo) thì
    báo; cộng phần mới vào số của tuần (thứ Hai giờ Việt Nam). Sang tuần mới: gửi ntfy bảng SO_TUYEN_TUAN tuyến chậm nhất tuần trước,
    giữ bảng đó (`banin-van-hanh tuyen-cham` in). Lần đầu (chưa có trạng thái): chỉ ghi mốc, không báo. → {khóa: câu}."""
    cur = doc_so_do()
    if cur is None:
        return {}
    tt = doc_tt_so_do()
    tuan = thu_hai(luc)
    vd = {}
    moi = {**cur, 'tuan': tuan, 'cong': {}}
    if tt is not None:
        if 'tuan_truoc' in tt:
            moi['tuan_truoc'] = tt['tuan_truoc']
        cong = tt['cong']
        if tt['tuan'] != tuan:
            if cong:
                bang = bang_tuan(cong)
                gui_ntfy(env, f'Bá Nin: {len(bang)} tuyến chậm nhất tuần từ {_ngay_vn(tt["tuan"])}',
                         '\n'.join(cau_bang(bang)) + '\n' + CAU_TRUY_VAN_CHAM, muc=2, the=('bar_chart',))
                moi['tuan_truoc'] = {'tuan': tt['tuan'], 'bang': bang}
            cong = {}
        cung = tt['pid'] == cur['pid'] and tt['tu_luc'] == cur['tu_luc']
        loi, nhieu = 0, None
        for t, c in cur['tuyen'].items():
            p = tt['tuyen'].get(t, [0, 0, 0, 0.0, 0.0]) if cung else [0, 0, 0, 0.0, 0.0]
            d = [max(c[i] - p[i], 0) for i in range(3)]
            if d[0] == 0:
                continue
            w = cong.setdefault(t, [0, 0, 0, 0.0, 0.0])
            w[0], w[1], w[2] = w[0] + d[0], w[1] + d[1], w[2] + d[2]
            w[3] = w[3] + max(c[3] - p[3], 0.0)
            w[4] = max(w[4], c[4])
            loi += d[1]
            if d[1] and (nhieu is None or d[1] > nhieu[1]):
                nhieu = (t, d[1])
        moi['cong'] = cong
        tu_choi = max(cur['tu_choi'] - (tt['tu_choi'] if cung else 0), 0)
        n5, ntc = _nguong(env, 'SO_DO_5XX'), _nguong(env, 'SO_DO_TU_CHOI')
        if n5 and loi >= n5:
            vd['so_do_5xx'] = (f'{loi} yêu cầu lỗi 5xx từ lần kiểm trước, nhiều nhất {nhieu[0]} ({nhieu[1]}) — journalctl -u banin-api, '
                               'tìm theo mã yêu cầu')
        if ntc and tu_choi >= ntc:
            vd['so_do_tu_choi'] = (f'{tu_choi} yêu cầu bị trả 503 vì hết chỗ phiên CSDL từ lần kiểm trước — máy chủ quá tải '
                                   '(TRUNG_TAM_YEU_CAU_CUNG_LUC, sudo banin-van-hanh dang-chay)')
    ghi_json(THU_MUC_TT / 'so_do.json', moi)
    return vd


def tuyen_cham(in_ra=print):
    """`tuyen-cham`: bảng tuyến chậm nhất tuần trước (đã gửi ntfy) và tuần này tới lần kiem-tra gần nhất."""
    tt = doc_tt_so_do()
    if tt is None:
        in_ra('Chưa có số đo — cửa ghi số đo xuống PostgreSQL mỗi 60 giây (so_do_tuyen / so_do_meta); '
              'kiem-tra (5 phút / lần) gom số theo tuần (docs/quan-tri-may-chu.md mục 4)')
        return 0
    cac = [('Tuần trước, từ', tt['tuan_truoc']['tuan'], tt['tuan_truoc']['bang'])] if 'tuan_truoc' in tt else []
    for nhan, tuan, bang in [*cac, ('Tuần này (tới lần kiem-tra gần nhất), từ', tt['tuan'], bang_tuan(tt['cong']))]:
        in_ra(f'{nhan} {_ngay_vn(tuan)}:')
        for d in cau_bang(bang) or ['(chưa có yêu cầu nào)']:
            in_ra(f'  {d}')
    in_ra(CAU_TRUY_VAN_CHAM)
    return 0


def kiem(env):
    """{khóa: câu} các vấn đề lúc này."""
    vd = {}
    for dv in DICH_VU:
        if not _hoat_dong(dv):
            vd[f'dv:{dv}'] = f'dịch vụ {dv} không chạy'
    if subprocess.run(['pg_isready', '-q']).returncode != 0:
        vd['dv:postgresql'] = 'PostgreSQL không nhận kết nối'
    else:
        ton = viec_ton() or (0, 0, 0, '')
        if ton[0]:
            vd['viec_cho'] = (f'{ton[0]} việc chờ quá {VIEC_CHO_PHUT} phút chưa máy nào nhận, không máy nào đang làm việc — máy thợ / '
                              'banin-tho có đang chạy không? (sudo banin-van-hanh dang-chay)')
        if ton[1]:
            vd['viec_cho_nham'] = (f'{ton[1]} việc chờ quá {VIEC_CHO_PHUT} phút nhắm máy {ton[3]} — chỉ máy đó nhận được, máy đó có đang '
                                   'bật không?')
        if ton[2]:
            vd['viec_het_thue'] = (f'{ton[2]} việc đang làm đã hết hạn thuê — máy đang làm mất liên lạc; quá 30 phút sau hạn thuê thì '
                                   'banin-tho trả việc về hàng đợi (banin-tho có đang chạy không?)')
        if anh := viec_anh_cho():
            vd['viec_anh_cho'] = (f'{anh} việc ảnh / OCR chờ máy thợ quá {ANH_CHO_GIO} giờ, không máy nào đang làm việc ảnh — ảnh trang chưa '
                                  'được xử lý; máy thợ (banin-tho) có đang bật không?')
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
    if cua_dang_bat() and not _hoat_dong('banin-cua'):
        vd['cua'] = ('cửa Rust (banin-cua) không chạy — Caddy tự gửi thẳng sang Python (journalctl -u banin-cua; tắt hẳn: '
                     'sudo banin-van-hanh rust tat cua)')
    if pt >= NGUONG_DIA[0]:
        vd['dia'] = f'đĩa đã dùng {pt}%' + (' — SẮP ĐẦY' if pt >= NGUONG_DIA[1] else '')
    cau = danh_gia_sao_luu(doc_json(THU_MUC_TT / 'sao_luu.json', {}), bay_gio())
    if cau:
        vd['sao_luu'] = cau
    cau = danh_gia_thu_khoi_phuc(doc_json(THU_MUC_TT / 'thu_khoi_phuc.json', {}), bay_gio())
    if cau:
        vd['thu_khoi_phuc'] = cau
    cau = danh_gia_khoa(env)
    if cau:
        vd['khoa'] = cau
    if doc_env(TEP_ENV_TT).get('TRUNG_TAM_KHO_DRIVE_TOKEN'):
        n = chua_len_drive()
        if n:
            vd['kho_drive'] = f'{n} tệp kho chưa lên Drive quá {CHAM_DRIVE_GIO} giờ (journalctl -u banin-kho-drive)'
    cau = danh_gia_ban_sao(KHO_TEP, bay_gio())
    if cau:
        vd['ban_sao'] = cau
    cau = kiem_token_drive(bay_gio())
    if cau:
        vd['token_drive'] = cau
    vd.update(so_do_kiem(env, bay_gio()))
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


# ---------- phần Rust (docs/quan-tri-may-chu.md mục 7) ----------
# /opt/banin/rust/<bản>/  mỗi bản một thư mục (tên = 12 ký tự đầu commit nguồn; phu-<sha256> cho một nhị phân gửi bằng dua_len --rust)
#                 hien_tai → bản đang dùng, truoc → bản trước (rust lui); banin-phu-phan-loai → hien_tai/… (đường cũ trung_tam/phan_loai_sheet)
# /etc/banin/rust.env      biến của banin-api / banin-tho (EnvironmentFile đọc sau trung_tam.env): đường dẫn trỏ hien_tai, công tắc trống
RUST_GOC = Path('/opt/banin/rust')
TEP_RUST_ENV = Path('/etc/banin/rust.env')
TEP_CUA_TUYEN = Path('/etc/banin/cua_tuyen.txt')
CADDYFILE = Path('/etc/caddy/Caddyfile')
APP = Path('/opt/banin/app')
PY_MAY = '/opt/banin/venv/bin/python'          # Python 3.12 của máy chủ — module banin_loi phải nạp được bằng chính nó
CONG_API, CONG_CUA = 8600, 8602
HIEN_TAI, TRUOC = 'hien_tai', 'truoc'
NHI_PHAN = {'banin': 0o755, 'banin-may-chu': 0o755, 'banin-phu-phan-loai': 0o755, 'libbanin_loi.so': 0o644}   # = dua_len.BO_RUST
# phần → (tệp trong bản Rust, biến công tắc trong rust.env, giá trị bật mặc định, dịch vụ phải khởi động lại khi đổi)
PHAN_RUST = {
    'phu': ('banin-phu-phan-loai', 'TRUNG_TAM_PHU_RUST', None, ('banin-api',)),
    'lenh': ('banin', 'BANIN_LENH_RUST', 'buoc-0', ('banin-tho',)),
    'loi': ('libbanin_loi.so', 'BANIN_LOI_RUST', 'so', ('banin-api', 'banin-tho')),
    'don': ('libbanin_loi.so', 'BANIN_DON_RUST', 'so', ('banin-api', 'banin-tho')),
    'cua': ('banin-may-chu', None, None, ('banin-cua', 'caddy')),
    'quan-tri': ('banin-may-chu', 'BANIN_QUAN_TRI_RUST', '1', ()),     # lệnh banin-quan-tri (vỏ đọc công tắc mỗi lần chạy)
    'viec': ('banin-may-chu', 'BANIN_VIEC_RUST', '1', ('banin-tho',)),  # vòng nhận việc của banin-tho (vỏ banin-lam-viec)
    'lich': ('banin-may-chu', 'BANIN_LICH_RUST', '1', ()),              # lượt 23:00 Báo cáo ngày (vỏ banin-lich-nen, mỗi lượt đọc lại)
}
KHOA_RUST_ENV = ('TRUNG_TAM_PHU_RUST', 'BANIN_LENH_RUST_TEP', 'BANIN_LENH_RUST', 'BANIN_LOI_RUST_TEP', 'BANIN_LOI_RUST', 'BANIN_DON_RUST',
                 'BANIN_QUAN_TRI_RUST', 'BANIN_VIEC_RUST', 'BANIN_LICH_RUST')
DAU_RUST_ENV = """# Phần Rust của banin-api / banin-tho (docs/quan-tri-may-chu.md mục 7) — systemd đọc SAU trung_tam.env, dòng ở đây thắng.
# Đổi bằng: sudo banin-van-hanh rust bat|tat <phu|lenh|loi|don|quan-tri|viec|lich> (tự khởi động lại đúng dịch vụ). Công tắc trống = bản Python;
# TRUNG_TAM_PHU_RUST=0 = phủ danh sách phân loại bằng Python. Đường dẫn luôn trỏ /opt/banin/rust/hien_tai (rust lui đổi bản).
"""
CUA_TUYEN_MAC_DINH = """# Công tắc từng tuyến của cửa Rust (rust/README.md mục Cửa máy chủ) — cửa đọc lại trong một giây, không khởi động lại.
# Mỗi dòng: [python | so | rust] <tuyến>, * = mọi tuyến, dòng đích danh thắng *. so = Python trả lời, Rust chạy kèm rồi ghi chỗ lệch.
so *
"""
DONG_CADDY_PY = f'\treverse_proxy 127.0.0.1:{CONG_API}'
KHOI_CADDY_CUA = f"""\t# banin-cua: bật bằng `banin-van-hanh rust bat cua`, tắt bằng `banin-van-hanh rust tat cua` (docs/quan-tri-may-chu.md mục 7).
\t# Cửa ({CONG_CUA}) chết hay không qua kiểm sức khỏe thì Caddy tự gửi thẳng sang Python ({CONG_API}).
\treverse_proxy 127.0.0.1:{CONG_CUA} 127.0.0.1:{CONG_API} {{
\t\tlb_policy first
\t\tlb_try_duration 5s
\t\tfail_duration 30s
\t\thealth_uri /api/v1/suc-khoe
\t\thealth_interval 5s
\t\thealth_timeout 3s
\t}}
\t# hết banin-cua"""
MAU_DONG_PY = re.compile(rf'^[ \t]*reverse_proxy 127\.0\.0\.1:{CONG_API}[ \t]*$', re.M)
MAU_KHOI_CUA = re.compile(r'^[ \t]*# banin-cua:.*?# hết banin-cua[ \t]*$', re.M | re.S)
# nạp module banin_loi như scripts/loi_rust.nap, in phiên bản Python + số hàm
MA_NAP_MODULE = ("import importlib.machinery as M, importlib.util as U, sys\n"
                 "assert sys.version_info >= (3, 12), 'cần Python 3.12+ (abi3-py312)'\n"
                 "t = sys.argv[1]\n"
                 "s = U.spec_from_file_location('banin_loi', t, loader=M.ExtensionFileLoader('banin_loi', t))\n"
                 "m = U.module_from_spec(s)\n"
                 "s.loader.exec_module(m)\n"
                 "print('Python %d.%d.%d' % sys.version_info[:3], len([k for k in dir(m) if not k.startswith('_')]), 'hàm')\n")


def _doc_lien_ket(p):
    """Tên đích của liên kết mềm p (tương đối trong RUST_GOC), None khi không phải liên kết."""
    return os.readlink(p) if os.path.islink(p) else None


def _xoa_lien_ket(p):
    try:
        os.unlink(p)
    except (IsADirectoryError, PermissionError):
        os.rmdir(p)          # Windows: liên kết tới thư mục xóa bằng rmdir


def _dat_lien_ket(p, dich):
    """p → dich, đổi một lần (liên kết tạm rồi rename): tiến trình đang đọc không bao giờ thấy p thiếu.
    Windows không rename đè lên liên kết thư mục đang có (WinError 5, Kiểm tổng #737 trên máy CI hosted
    tạo được symlink thật) nên ở đó xóa liên kết cũ rồi mới rename; Linux giữ nguyên rename nguyên tử."""
    p = Path(p)
    tam = p.with_name(f'.{p.name}.tmp')
    if os.path.lexists(tam):
        _xoa_lien_ket(tam)
    os.symlink(dich, tam, target_is_directory=(p.parent / dich).is_dir())
    try:
        os.replace(tam, p)
    except OSError:
        if os.name != 'nt' or not os.path.lexists(p):
            raise
        _xoa_lien_ket(p)
        os.replace(tam, p)


def ban_rust(ten=HIEN_TAI):
    """Thư mục thật của bản Rust mà liên kết `ten` (hien_tai | truoc) trỏ tới; None khi chưa có."""
    dich = _doc_lien_ket(RUST_GOC / ten)
    return RUST_GOC / dich if dich and (RUST_GOC / dich).is_dir() else None


def _la_root():
    return hasattr(os, 'geteuid') and os.geteuid() == 0


def _quyen_rieng(p, mode=0o640):
    """root:banin, chế độ mode (file cấu hình dịch vụ đọc qua nhóm banin) — chỉ khi đang là root."""
    os.chmod(p, mode)
    if _la_root():
        shutil.chown(p, 'root', 'banin')


def ghi_tep(p, noi_dung, mode=0o640):
    p = Path(p)
    tam = p.with_name(f'.{p.name}.tmp')
    tam.write_text(noi_dung, encoding='utf-8', newline='\n')
    _quyen_rieng(tam, mode)
    os.replace(tam, p)


def ghi_sha(d):
    """SHA256SUMS (dạng sha256sum) của mọi file trong thư mục bản d."""
    d = Path(d)
    dong = [f'{sha256_tep(p)}  {p.relative_to(d).as_posix()}' for p in sorted(d.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS']
    (d / 'SHA256SUMS').write_text(''.join(x + '\n' for x in dong), encoding='utf-8', newline='\n')


def kiem_sha(d):
    """Các câu lỗi khi so file trong d với d/SHA256SUMS (trống = khớp). Đường dẫn tuyệt đối / có '..' là lỗi."""
    d, loi = Path(d), []
    try:
        dong = (d / 'SHA256SUMS').read_text(encoding='utf-8').splitlines()
    except OSError:
        return ['thiếu SHA256SUMS']
    if not any(x.strip() for x in dong):
        return ['SHA256SUMS trống']
    for x in dong:
        if not x.strip():
            continue
        m = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', x.strip())
        if not m or m.group(2).startswith('/') or '..' in m.group(2).split('/'):
            loi.append(f'dòng SHA256SUMS lạ: {x[:80]}')
            continue
        p = d / m.group(2)
        if not p.is_file():
            loi.append(f'thiếu {m.group(2)}')
        elif sha256_tep(p) != m.group(1):
            loi.append(f'{m.group(2)} lệch sha256')
    return loi


def _dat_quyen_ban(d):
    for p in [d, *Path(d).rglob('*')]:
        os.chmod(p, 0o755 if p.is_dir() else NHI_PHAN.get(p.name if p.parent == Path(d) else '', 0o644))


def env_rust(cu):
    """Nội dung rust.env: đường dẫn luôn trỏ bản hien_tai; công tắc giữ như cu. Phủ danh sách phân loại bật như trước nay (có nhị phân
    thì dùng) trừ khi cu đặt TRUNG_TAM_PHU_RUST=0; công tắc khác mặc định trống (bản Python)."""
    def ht(tep):
        return (RUST_GOC / HIEN_TAI / tep).as_posix()
    return {'TRUNG_TAM_PHU_RUST': '0' if cu.get('TRUNG_TAM_PHU_RUST') == '0' else ht('banin-phu-phan-loai'),
            'BANIN_LENH_RUST_TEP': ht('banin'), 'BANIN_LENH_RUST': cu.get('BANIN_LENH_RUST', ''),
            'BANIN_LOI_RUST_TEP': ht('libbanin_loi.so'), 'BANIN_LOI_RUST': cu.get('BANIN_LOI_RUST', ''),
            'BANIN_DON_RUST': cu.get('BANIN_DON_RUST', ''), 'BANIN_QUAN_TRI_RUST': cu.get('BANIN_QUAN_TRI_RUST', ''),
            'BANIN_VIEC_RUST': cu.get('BANIN_VIEC_RUST', ''), 'BANIN_LICH_RUST': cu.get('BANIN_LICH_RUST', '')}


def cong_tac_cu():
    """Công tắc đang đặt: rust.env; chưa có rust.env thì các dòng Rust trong trung_tam.env (để không âm thầm tắt / bật gì)."""
    if TEP_RUST_ENV.is_file():
        return doc_env(TEP_RUST_ENV)
    return {k: v for k, v in doc_env(TEP_ENV_TT).items() if k in KHOA_RUST_ENV}


def ghi_env_rust(gt):
    """Ghi rust.env (một lần đổi tên): các khóa KHOA_RUST_ENV theo gt; dòng khác đã có trong file (người thêm tay) giữ nguyên."""
    them = [(k, v) for k, v in doc_env(TEP_RUST_ENV).items() if k not in KHOA_RUST_ENV]
    ghi_tep(TEP_RUST_ENV, DAU_RUST_ENV + ''.join(f'{k}={v}\n' for k, v in [*((k, gt[k]) for k in KHOA_RUST_ENV), *them]))


def _nhap_mot_tep(p):
    """Bố cục trước 23/11/2026 (một file /opt/banin/rust/banin-phu-phan-loai) → thư mục bản phu-<sha256>. → tên bản."""
    sha = sha256_tep(p)
    d = RUST_GOC / f'phu-{sha[:12]}'
    d.mkdir(exist_ok=True)
    os.replace(p, d / 'banin-phu-phan-loai')
    (d / 'NGUON').write_text(f'phu={sha}\nghi_chu=dua_len --rust, trước 23/11/2026\n', encoding='utf-8', newline='\n')
    ghi_sha(d)
    _dat_quyen_ban(d)
    return d.name


def chuan_bi_rust(in_ra=print):
    """Chạy lại được (cap_nhat.sh gọi mỗi lần đổi bản): chuyển bố cục cũ, liên kết đường cũ của phủ phân loại, ghi rust.env — đường dẫn mới,
    công tắc giữ nguyên. Lần đầu lấy công tắc đã đặt trong trung_tam.env (nếu có) để rust.env không âm thầm tắt / bật gì."""
    RUST_GOC.mkdir(parents=True, exist_ok=True)
    cu_tep = RUST_GOC / 'banin-phu-phan-loai'
    if cu_tep.is_file() and not os.path.islink(cu_tep) and ban_rust() is None:
        ten = _nhap_mot_tep(cu_tep)
        if (RUST_GOC / 'banin-phu-phan-loai.cu').is_file():
            _dat_lien_ket(RUST_GOC / TRUOC, _nhap_mot_tep(RUST_GOC / 'banin-phu-phan-loai.cu'))
        _dat_lien_ket(RUST_GOC / HIEN_TAI, ten)
        in_ra(f'rust: chuyển nhị phân phủ phân loại sang bố cục mới — bản {ten}')
    if os.path.islink(cu_tep) or not os.path.lexists(cu_tep):
        _dat_lien_ket(cu_tep, f'{HIEN_TAI}/banin-phu-phan-loai')
    ghi_env_rust(env_rust(cong_tac_cu()))


def doi_ban(ten):
    """hien_tai → ten, truoc → bản vừa thôi dùng; bỏ các bản khác."""
    cu = _doc_lien_ket(RUST_GOC / HIEN_TAI)
    if cu and cu != ten and (RUST_GOC / cu).is_dir():
        _dat_lien_ket(RUST_GOC / TRUOC, cu)
    _dat_lien_ket(RUST_GOC / HIEN_TAI, ten)
    giu = {ten, _doc_lien_ket(RUST_GOC / TRUOC)}
    for d in RUST_GOC.iterdir():
        if d.is_dir() and not os.path.islink(d) and not d.name.startswith('.') and d.name not in giu:
            shutil.rmtree(d)


def _chay_banin(lenh, env_them=None, cwd=None, timeout=120):
    """Chạy như dịch vụ: bằng người dùng banin khi đang là root, biến môi trường truyền qua `env` (runuser không giữ hết)."""
    env_them = env_them or {}
    if _la_root():
        lenh, env = ['runuser', '-u', 'banin', '--', 'env', *(f'{k}={v}' for k, v in env_them.items()), *lenh], None
    else:
        env = {**os.environ, **env_them}
    return subprocess.run(lenh, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, cwd=cwd, env=env)


def _ket_qua(lenh, **kw):
    """(đạt, chi tiết) của một lần chạy thử — mã thoát 0 là đạt."""
    try:
        r = _chay_banin(lenh, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f'không chạy được: {type(e).__name__} {e}'[:300]
    ra = ((r.stdout or '').strip().splitlines() or [''])[-1]
    if r.returncode != 0:
        return False, f'thoát mã {r.returncode}: {((r.stderr or "").strip() or ra)[-300:]}'
    return True, ra[:200]


def _lay(url, gioi_han=2):
    """(mã HTTP, header) của GET url; (None, {}) khi không nối được."""
    import http.client
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=gioi_han) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {})
    except (OSError, ValueError, http.client.HTTPException):
        # máy ở đầu kia nhận kết nối rồi đóng / trả dòng không phải HTTP (BadStatusLine — không phải OSError):
        # coi như không trả lời, như bản Rust (lay trả None với mọi lỗi không có phản hồi)
        return None, {}


def cho_suc_khoe(cong, giay=20, ngu=0.5):
    for _ in range(max(1, int(giay / ngu))):
        if _lay(f'http://127.0.0.1:{cong}/api/v1/suc-khoe')[0] == 200:
            return True
        time.sleep(ngu)
    return False


def thu_cua(f, ma=APP):
    """Bật thử banin-may-chu ở một cổng trống, đứng trước API đang chạy (8600): /api/v1/suc-khoe (Python trả lời qua cửa) phải 200,
    /api/v1/web/ban do Rust trả lời. → (đạt, chi tiết). API không chạy (máy đang dựng lần đầu) thì bỏ qua, coi như đạt."""
    import signal
    if _lay(f'http://127.0.0.1:{CONG_API}/api/v1/suc-khoe')[0] is None:
        return True, f'bỏ qua — API {CONG_API} không chạy'
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        cong = s.getsockname()[1]
    tm = Path(tempfile.mkdtemp(prefix='banin_cua_'))
    try:
        tm.chmod(0o755)
        tuyen = tm / 'cua_tuyen.txt'
        tuyen.write_text('python *\nrust GET /api/v1/web/ban\n', encoding='utf-8')
        tuyen.chmod(0o644)
        env = {**doc_env(TEP_ENV_TT), 'BANIN_CUA_TUYEN': str(tuyen), 'TZ': 'Asia/Ho_Chi_Minh', 'HOME': '/var/lib/banin'}
        lenh = [str(f), '--dia-chi', '127.0.0.1', '--cong', str(cong), '--python', f'http://127.0.0.1:{CONG_API}']
        if _la_root():
            # biến (trung_tam.env có khóa) qua môi trường — runuser giữ, như banin-quan-tri trong cap_nhat.sh — không qua dòng
            # lệnh: /proc/<pid>/cmdline của runuser người dùng nào trên máy cũng đọc được suốt lúc chạy thử
            lenh = ['runuser', '-u', 'banin', '--', *lenh]
        nhat_ky = tm / 'nhat_ky.txt'          # ra file, không ra ống: ống đầy thì cửa đứng
        with open(nhat_ky, 'wb') as nk:
            p = subprocess.Popen(lenh, cwd=ma, stdout=nk, stderr=nk, start_new_session=True, env={**os.environ, **env})
        try:
            if not cho_suc_khoe(cong, 15):
                return False, f'không trả lời /api/v1/suc-khoe ở cổng {cong} sau 15 giây'
            ma_web, header = _lay(f'http://127.0.0.1:{cong}/api/v1/web/ban')
            ai = {k.lower(): v for k, v in header.items()}.get('x-banin-cua') or 'python'
            return True, f'suc-khoe 200 qua cửa; /api/v1/web/ban {ma_web} ({ai} trả lời)'
        finally:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
            if p.returncode not in (0, -signal.SIGTERM):
                print(f'  banin-may-chu thoát mã {p.returncode}: {nhat_ky.read_text(encoding="utf-8", errors="replace").strip()[-300:]}')
    finally:
        shutil.rmtree(tm, ignore_errors=True)


def kiem_rust(d, ma=APP, chi=None, in_ra=print):
    """Chạy thử các nhị phân của thư mục bản d (chi: chỉ những tệp này) bằng người dùng banin → [câu lỗi] (trống = đạt). Tệp không có
    trong bản thì bỏ qua (bản cũ chỉ có phủ phân loại)."""
    d, ma, loi = Path(d), Path(ma), []

    def ket(ten, kq):
        dat, chi_tiet = kq
        in_ra(f'  {ten:<30} {"đạt" if dat else "HỎNG"}{" — " + chi_tiet if chi_tiet else ""}')
        if not dat:
            loi.append(f'{ten}: {chi_tiet}')

    def co(tep):
        return (chi is None or tep in chi) and (d / tep).is_file()
    in_ra(f'Bản Rust {d.name}: ' + (', '.join(f'{k} {v[:12]}' for k, v in doc_env(d / 'NGUON').items()) or 'không có NGUON'))
    if (d / 'SHA256SUMS').is_file():
        sai = kiem_sha(d)
        ket('sha256', (not sai, '; '.join(sai[:3])))
    if co('banin'):
        for ts in (['--help'], ['buoc-0', '--help']):
            ket('banin ' + ' '.join(ts), _ket_qua([str(d / 'banin'), *ts], env_them={'BANIN_GOC': str(ma)}, cwd=ma))
    if co('banin-phu-phan-loai'):
        ket('banin-phu-phan-loai (thu_rust)', _ket_qua([PY_MAY, '-X', 'utf8', str(ma / 'trung_tam' / 'trien_khai' / 'thu_rust.py'),
                                                        str(d / 'banin-phu-phan-loai')], cwd=ma))
    if co('libbanin_loi.so'):
        so = str(d / 'libbanin_loi.so')
        ket('libbanin_loi.so: nạp', _ket_qua([PY_MAY, '-I', '-c', MA_NAP_MODULE, so]))
        if (d / 'ca' / 'ca.py').is_file():
            ket('libbanin_loi.so: ca.py so', _ket_qua([PY_MAY, '-X', 'utf8', str(d / 'ca' / 'ca.py'), 'so', so], timeout=900))
    if co('banin-may-chu'):
        ket('banin-may-chu (cổng thử)', thu_cua(d / 'banin-may-chu', ma))
    return loi


def cai_rust(nguon, sha256=None, ma=APP, in_ra=print):
    """Cài bộ Rust gửi kèm (cap_nhat.sh): kiểm sha256 → dựng bản ở .moi (gửi một nhị phân: mượn phần còn lại của bản đang dùng) →
    chạy thử bằng người dùng banin → hien_tai trỏ bản mới, truoc trỏ bản cũ. Hỏng ở bước nào thì dừng (SystemExit), bản đang dùng còn
    nguyên. → tên bản."""
    nguon = Path(nguon)
    if (nguon / 'SHA256SUMS').is_file():
        sai = kiem_sha(nguon)
        if sai:
            raise SystemExit('rust cai: bộ Rust gửi kèm hỏng — ' + '; '.join(sai[:5]))
        commit = doc_env(nguon / 'NGUON').get('commit', '')
        if not re.fullmatch(r'[0-9a-f]{12,40}', commit):
            raise SystemExit('rust cai: NGUON thiếu commit nguồn')
        thieu = [t for t in NHI_PHAN if not (nguon / t).is_file()]
        if thieu:
            raise SystemExit(f'rust cai: bộ thiếu {", ".join(thieu)}')
        ten = commit[:12]
    elif sha256:
        f = nguon / 'banin-phu-phan-loai'
        if not f.is_file() or sha256_tep(f) != sha256:
            raise SystemExit('rust cai: banin-phu-phan-loai không đúng sha256 đã gửi')
        ten = f'phu-{sha256[:12]}'
    else:
        raise SystemExit('rust cai: thư mục gửi kèm không có SHA256SUMS mà cũng không đưa --sha256')
    chuan_bi_rust(in_ra)
    ht = ban_rust()
    if ht is not None and ht.name == ten:
        in_ra(f'rust cai: bản {ten} đang dùng sẵn — giữ nguyên')
        return ten
    tam = RUST_GOC / '.moi'
    shutil.rmtree(tam, ignore_errors=True)
    if sha256 and ht is not None:
        shutil.copytree(ht, tam)
    tam.mkdir(parents=True, exist_ok=True)
    for p in sorted(nguon.rglob('*')):
        if p.is_file():
            (tam / p.relative_to(nguon)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, tam / p.relative_to(nguon))
    if sha256:
        nguon_cu = (tam / 'NGUON').read_text(encoding='utf-8') if (tam / 'NGUON').is_file() else ''
        (tam / 'NGUON').write_text(nguon_cu + f'phu={sha256}\n', encoding='utf-8', newline='\n')
    ghi_sha(tam)
    _dat_quyen_ban(tam)
    in_ra(f'rust cai: chạy thử bản {ten} (bản đang dùng: {ht.name if ht else "chưa có"})')
    loi = kiem_rust(tam, ma, in_ra=in_ra)
    if loi:
        shutil.rmtree(tam, ignore_errors=True)
        raise SystemExit('rust cai: chạy thử hỏng, giữ bản đang dùng — ' + '; '.join(loi))
    if (RUST_GOC / ten).exists():
        shutil.rmtree(RUST_GOC / ten)
    os.replace(tam, RUST_GOC / ten)
    doi_ban(ten)
    in_ra(f'rust cai: đang dùng bản {ten}' + (f', bản trước {ht.name} (sudo banin-van-hanh rust lui)' if ht else ''))
    return ten


def con_viec():
    """Còn việc đang làm trong hàng đợi (khởi động lại banin-tho sẽ cắt ngang)? Không hỏi được CSDL thì coi như không."""
    try:
        return bool(_psql("select 1 from viec where trang_thai = 'dang_lam' limit 1"))
    except (OSError, subprocess.CalledProcessError):
        return False


def kiem_viec(dich_vu, bat_chap_viec):
    """Trước khi đổi gì: sẽ khởi động lại banin-tho mà còn việc đang làm thì dừng."""
    if 'banin-tho' in dich_vu and not bat_chap_viec and con_viec():
        raise SystemExit('Dừng: còn việc đang làm, khởi động lại banin-tho sẽ cắt ngang (sudo banin-van-hanh dang-chay) — chờ xong, hoặc '
                         'thêm --bat-chap-viec. Chưa đổi gì.')


def khoi_dong_lai(dich_vu, in_ra=print):
    if dich_vu:
        chay(['systemctl', 'restart', *dich_vu])
        in_ra(f'Đã khởi động lại {", ".join(dich_vu)}')


def gia_tri_bat(phan, gia_tri):
    tep, bien, mac_dinh, _ = PHAN_RUST[phan]
    if phan == 'phu':
        if gia_tri:
            raise SystemExit('rust bat phu không nhận giá trị')
        return (RUST_GOC / HIEN_TAI / tep).as_posix()
    gt = (gia_tri or mac_dinh).replace(' ', '')
    if phan == 'lenh' and not re.fullmatch(r'[a-z0-9-]+(,[a-z0-9-]+)*', gt):
        raise SystemExit(f'rust bat lenh: giá trị sai dạng "{gt}" — các lệnh cách nhau dấu phẩy, ví dụ buoc-0,tinh-trang')
    if phan in ('loi', 'don') and gt not in ('1', 'so'):
        raise SystemExit(f'rust bat {phan}: giá trị là 1 (bản Rust) hay so (Python trả lời, Rust chạy kèm ghi chỗ lệch), không phải "{gt}"')
    if phan in ('quan-tri', 'viec', 'lich') and gt != '1':
        raise SystemExit(f'rust bat {phan}: giá trị chỉ có 1 (bản Rust, dạng nó không làm thì bản Python), không phải "{gt}"')
    return gt


def cua_dang_bat(txt=None):
    if txt is None:
        try:
            txt = CADDYFILE.read_text(encoding='utf-8')
        except OSError:
            return False
    return bool(MAU_KHOI_CUA.search(txt))


def caddy_bat_cua(txt):
    if cua_dang_bat(txt):
        return txt
    if len(MAU_DONG_PY.findall(txt)) != 1:
        raise SystemExit(f'Caddyfile không có đúng một dòng "reverse_proxy 127.0.0.1:{CONG_API}" (đã sửa tay?) — không đổi Caddy')
    return MAU_DONG_PY.sub(lambda _: KHOI_CADDY_CUA, txt)


def caddy_tat_cua(txt):
    return MAU_KHOI_CUA.sub(lambda _: DONG_CADDY_PY, txt)


def ghi_caddy(txt):
    """Kiểm bằng `caddy validate` rồi mới thay Caddyfile và nạp lại Caddy; nạp lại hỏng thì trả bản cũ."""
    tam = CADDYFILE.with_name(CADDYFILE.name + '.banin-moi')
    tam.write_text(txt, encoding='utf-8', newline='\n')
    shutil.copymode(CADDYFILE, tam)
    r = subprocess.run(['caddy', 'validate', '--config', str(tam), '--adapter', 'caddyfile'], capture_output=True, text=True)
    if r.returncode != 0:
        tam.unlink()
        raise SystemExit(f'Caddyfile mới không hợp lệ, giữ bản cũ: {(r.stderr or r.stdout).strip()[-400:]}')
    sao = CADDYFILE.with_name(CADDYFILE.name + '.truoc-rust')
    shutil.copy2(CADDYFILE, sao)
    os.replace(tam, CADDYFILE)
    if subprocess.run(['systemctl', 'reload', 'caddy']).returncode != 0:
        shutil.copy2(sao, CADDYFILE)
        subprocess.run(['systemctl', 'reload', 'caddy'])
        raise SystemExit('Nạp lại Caddy hỏng — đã trả Caddyfile cũ (journalctl -u caddy -n 30)')


def bat_cua(in_ra=print):
    ht = ban_rust()
    if ht is None or not (ht / 'banin-may-chu').is_file():
        raise SystemExit('rust bat cua: bản Rust hiện tại không có banin-may-chu — đưa lên bằng dua_len.py --rust-ci')
    if not TEP_CUA_TUYEN.exists():
        ghi_tep(TEP_CUA_TUYEN, CUA_TUYEN_MAC_DINH)
    chay(['systemctl', 'enable', '-q', 'banin-cua'])
    chay(['systemctl', 'restart', 'banin-cua'])
    if not cho_suc_khoe(CONG_CUA):
        subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
        raise SystemExit(f'Cửa không trả lời /api/v1/suc-khoe ở cổng {CONG_CUA} sau 20 giây — đã tắt lại, Caddy chưa đổi '
                         '(journalctl -u banin-cua -n 50)')
    try:
        txt = CADDYFILE.read_text(encoding='utf-8')
        moi = caddy_bat_cua(txt)
        if moi != txt:
            ghi_caddy(moi)
    except BaseException:
        # Caddy chưa trỏ vào cửa: tắt lại, không để banin-cua bật mà không ai dùng (cai_dat.sh thấy enabled thì thử bật lại mỗi lần)
        subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
        raise
    in_ra(f'Cửa Rust đang chạy ({CONG_CUA}), Caddy gửi vào cửa (cửa chết thì tự về Python {CONG_API}); công tắc tuyến: {TEP_CUA_TUYEN}')


def tat_cua(in_ra=print):
    """Trả Caddy về Python TRƯỚC (ngay cả khi cửa đang hỏng), rồi mới dừng banin-cua."""
    try:
        txt = CADDYFILE.read_text(encoding='utf-8')
    except OSError:
        txt = ''
    moi = caddy_tat_cua(txt)
    if moi != txt:
        ghi_caddy(moi)
    subprocess.run(['systemctl', 'disable', '-q', '--now', 'banin-cua'])
    in_ra(f'Caddy gửi thẳng sang Python ({CONG_API}); banin-cua đã dừng')


def doi_phan(phan, bat, gia_tri=None, bat_chap_viec=False, ma=APP, in_ra=print):
    """rust bat / tat <phần>: bật thì chạy thử phần đó trước; ghi rust.env; khởi động lại đúng dịch vụ."""
    if phan == 'cua':
        if gia_tri:
            raise SystemExit('rust bat cua không nhận giá trị — công tắc từng tuyến ở ' + str(TEP_CUA_TUYEN))
        return bat_cua(in_ra) if bat else tat_cua(in_ra)
    tep, bien, _, dich_vu = PHAN_RUST[phan]
    if bat:
        gt = gia_tri_bat(phan, gia_tri)
        ht = ban_rust()
        if ht is None or not (ht / tep).is_file():
            raise SystemExit(f'rust bat {phan}: bản Rust hiện tại không có {tep} — đưa lên bằng dua_len.py --rust-ci')
        loi = kiem_rust(ht, ma, chi={tep}, in_ra=in_ra)
        if loi:
            raise SystemExit(f'rust bat {phan}: chạy thử hỏng, chưa bật — ' + '; '.join(loi))
    else:
        gt = '0' if phan == 'phu' else ''
    kiem_viec(dich_vu, bat_chap_viec)
    env = env_rust(cong_tac_cu())
    env[bien] = gt
    ghi_env_rust(env)
    in_ra(f'{bien}={gt}  ({TEP_RUST_ENV})')
    khoi_dong_lai(dich_vu, in_ra)


def lui_rust(bat_chap_viec=False, in_ra=print):
    """hien_tai ↔ truoc; khởi động lại dịch vụ đang nạp phần Rust (module trong banin-api / banin-tho, cửa)."""
    ht, truoc = _doc_lien_ket(RUST_GOC / HIEN_TAI), _doc_lien_ket(RUST_GOC / TRUOC)
    if not truoc or not (RUST_GOC / truoc).is_dir():
        raise SystemExit('rust lui: không có bản trước')
    env = cong_tac_cu()
    dich_vu = ['banin-api', 'banin-tho'] if env.get('BANIN_LOI_RUST') or env.get('BANIN_DON_RUST') else []
    if env.get('BANIN_VIEC_RUST') and 'banin-tho' not in dich_vu:      # vòng nhận việc bản Rust chạy suốt trong banin-tho
        dich_vu.append('banin-tho')
    if _hoat_dong('banin-cua'):
        dich_vu.append('banin-cua')
    kiem_viec(dich_vu, bat_chap_viec)
    _dat_lien_ket(RUST_GOC / HIEN_TAI, truoc)
    if ht:
        _dat_lien_ket(RUST_GOC / TRUOC, ht)
    chuan_bi_rust(in_ra)
    in_ra(f'rust lui: đang dùng bản {truoc}' + (f', bản trước {ht}' if ht else ''))
    khoi_dong_lai(dich_vu, in_ra)


def trang_thai_rust(in_ra=print):
    ht, truoc = ban_rust(), ban_rust(TRUOC)
    for nhan, d in (('Bản đang dùng', ht), ('Bản trước', truoc)):
        nguon = doc_env(d / 'NGUON') if d else {}
        in_ra(f'{nhan:14} {d.name if d else "chưa có"}' + (f'  (commit {nguon["commit"][:12]})' if nguon.get('commit') else ''))
    if not TEP_RUST_ENV.is_file():
        in_ra(f'Chưa có {TEP_RUST_ENV} — cap_nhat.sh tạo ở lần đưa bản sau (sudo banin-van-hanh rust chuan-bi để tạo ngay)')
    env = doc_env(TEP_RUST_ENV)
    for phan, (tep, bien, _, dich_vu) in PHAN_RUST.items():
        if phan == 'cua':
            bat = cua_dang_bat()
            cong_tac = f'Caddy → {"cửa " + str(CONG_CUA) if bat else "Python " + str(CONG_API)}, banin-cua ' + \
                ('đang chạy' if _hoat_dong('banin-cua') else 'không chạy')
        else:
            gt = env.get(bien, '')
            bat = gt != '0' if phan == 'phu' else bool(gt)
            cong_tac = f'{bien}={gt}'
        co = bool(ht and (ht / tep).is_file())
        nhan = ('BẬT' if co else 'bật, thiếu tệp → Python') if bat else 'tắt'
        in_ra(f'  {phan:5} {nhan:24} {tep + (" có" if co else " CHƯA CÓ"):28} ({", ".join(dich_vu)})  {cong_tac}')


# ---------- dòng lệnh ----------

def main(argv=None):
    p = argparse.ArgumentParser(prog='banin-van-hanh', description='Vận hành máy chủ trung tâm: sao lưu, khôi phục, tự kiểm')
    con = p.add_subparsers(dest='lenh', required=True)
    con.add_parser('sao-luu', help='sao lưu CSDL + cấu hình + kho tệp lên Drive (Drive giữ mọi bản)')
    k = con.add_parser('khoi-phuc', help='khôi phục từ Drive')
    k.add_argument('--liet-ke', action='store_true', help='liệt kê các bản trên Drive')
    k.add_argument('--csdl', help='tên CSDL mới để khôi phục vào (đã có thì dừng; chỉ chữ ASCII, số, _)')
    k.add_argument('--ban', help='tên file bản CSDL (mặc định mới nhất)')
    k.add_argument('--kho-tep', help='thư mục để tải các tệp kho còn thiếu vào')
    k.add_argument('--thu', action='store_true', help='thử khôi phục vào CSDL tạm, so với CSDL đang chạy rồi xóa')
    k.add_argument('--mau', type=int, default=20, help='--thu: số tệp kho tải thử (mặc định 20)')
    k.add_argument('--nguon', help='khôi phục từ thư mục bản sao của máy quản trị (csdl/banin-*.dump.enc, kho_tep/) đã chép lên '
                                   'máy này thay vì Drive — không cần token Drive')
    bs = con.add_parser('ban-sao', help='máy quản trị kéo bản sao thứ hai qua ssh (keo_ban_sao.py gọi, không chạy tay)')
    bs.add_argument('viec', choices=['liet-ke', 'csdl', 'tai', 'xac-nhan'],
                   help='liet-ke: JSON các tệp kho; csdl: một dòng JSON rồi bản pg_dump; tai: luồng tar các tệp (sha256 đọc từ stdin); '
                        'xac-nhan: ghi dấu đã kéo (sha256 đọc từ stdin)')
    kh = con.add_parser('khoa', help='khóa mã hóa bản dump CSDL + gói cấu hình: sinh (không ghi đè khóa đã có), in dấu vân tay, '
                                     'giải mã một bản')
    kh.add_argument('viec', choices=['tao', 'van-tay', 'giai-ma'],
                    help='tao: sinh khóa nếu chưa có (cai_van_hanh.sh gọi), in dấu vân tay; van-tay: kiểm tệp khóa, in dấu vân tay để đối '
                         'chiếu bản sao ở máy quản trị; giai-ma <tệp .enc> <tệp ra>: giải mã một bản (gói cấu hình he_thong-….tar.gz.enc '
                         'tải từ Drive…) ra tệp mới quyền 600')
    kh.add_argument('tep', nargs='*', help='giai-ma: tệp vào (.enc) và tệp ra (chưa có)')
    con.add_parser('kiem-tra', help='tự kiểm, báo ntfy / Healthchecks')
    con.add_parser('dang-chay', help='việc đang làm + kết nối đang mở (mã thoát 2 khi còn việc)')
    con.add_parser('tuyen-cham', help='bảng 10 tuyến chậm nhất tuần trước / tuần này (số đo kiem-tra gom — PC-1)')
    con.add_parser('bao-thu', help='gửi một tin thử qua ntfy')
    r = con.add_parser('rust', help='phần Rust: trạng thái, bật / tắt từng phần, tự kiểm, lùi bản')
    rc = r.add_subparsers(dest='viec', required=True)
    rc.add_parser('trang-thai', help='bản đang dùng / bản trước, công tắc từng phần, cửa')
    for ten, giai in (('bat', 'bật'), ('tat', 'tắt')):
        x = rc.add_parser(ten, help=f'{giai} một phần, khởi động lại đúng dịch vụ')
        x.add_argument('phan', choices=list(PHAN_RUST), help='phu: phủ danh sách phân loại; lenh: lệnh banin (Bước 0); loi: lõi nghiệp vụ '
                                                             '(module banin_loi); don: đơn / Thông báo Word; cua: cửa banin-may-chu; '
                                                             'quan-tri: lệnh banin-quan-tri; viec: vòng nhận việc của banin-tho; '
                                                             'lich: lượt 23:00 Báo cáo ngày (timer banin-bao-cao-ngay)')
        if ten == 'bat':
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
    env = doc_env()
    THU_MUC_TT.mkdir(parents=True, exist_ok=True, mode=0o700)
    if a.lenh == 'sao-luu':
        try:
            sao_luu(env)
        except BaseException as e:
            tt = doc_json(THU_MUC_TT / 'sao_luu.json', {})
            tt['loi_cuoi'] = {'luc': bay_gio().isoformat(), 'loi': f'{type(e).__name__}: {e}'}
            ghi_json(THU_MUC_TT / 'sao_luu.json', tt)
            gui_ntfy(env, 'Bá Nin: sao lưu HỎNG', f'{type(e).__name__}: {e}', muc=4, the=('warning',))
            raise
    elif a.lenh == 'ban-sao':
        if a.viec == 'liet-ke':
            print(json.dumps(liet_ke_ban_sao(), ensure_ascii=False))
        elif a.viec == 'csdl':
            ban_sao_csdl(sys.stdout.buffer, env)
        elif a.viec == 'tai':
            so, bo = ban_sao_tai(doc_sha_vao(sys.stdin), sys.stdout.buffer)
            print(f'ban-sao tai: {so} tệp, bỏ {bo}', file=sys.stderr)
        else:
            print(json.dumps({'dau_moi': ban_sao_xac_nhan(doc_sha_vao(sys.stdin))}))
    elif a.lenh == 'khoi-phuc':
        if a.nguon and a.thu:
            p.error('--nguon không đi cùng --thu')
        if a.thu:
            chay_thu_khoi_phuc(env, a.mau)
        elif a.liet_ke and a.nguon:
            for b in ban_csdl_nguon(a.nguon):
                print(f'{b["name"]}\t{int(b["size"]) / 1e6:.1f} MB')
            print(f'kho tệp trong {a.nguon}: {len(tep_kho(Path(a.nguon) / "kho_tep"))} tệp')
        elif a.liet_ke:
            dr = drive()
            _, tm_csdl, tm_kho = cac_thu_muc(dr, tao=False)
            for b in ban_trong(dr, tm_csdl) if tm_csdl else []:
                print(f'{b["name"]}\t{int(b.get("size") or 0) / 1e6:.1f} MB')
            print(f'kho tệp trên Drive: {len(ban_trong(dr, tm_kho)) if tm_kho else 0} tệp')
        elif a.csdl or a.kho_tep:
            if a.csdl:
                _ten_sql(a.csdl, 'CSDL')                    # tên lạ: dừng trước khi tải bản sao lưu về (co_csdl xét lại)
            dr = None if a.nguon else drive()
            if a.csdl and a.nguon:
                b = chon_ban_csdl(ban_csdl_nguon(a.nguon), a.ban, True, f'trong {Path(a.nguon) / "csdl"}')
                kiem_dump_nguon(b['p'])
                # bản giải mã vào thư mục tạm của root (700), không nằm cạnh bản sao người quản trị chép lên
                with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
                    khoi_phuc_csdl(ban_de_khoi_phuc(b['p'], b['name'], env, tam), a.csdl)
                print(f'Đã khôi phục {b["name"]} vào CSDL {a.csdl}: {sum(dem_dong(a.csdl).values())} dòng')
            elif a.csdl:
                with tempfile.TemporaryDirectory(dir=THU_MUC_TT) as tam:
                    dump = Path(tam) / 'khoi_phuc.dump'
                    ten = tai_ban_csdl(dr, a.ban, dump, kiem_co=True)
                    khoi_phuc_csdl(ban_de_khoi_phuc(dump, ten, env), a.csdl)
                print(f'Đã khôi phục {ten} vào CSDL {a.csdl}: {sum(dem_dong(a.csdl).values())} dòng')
            if a.kho_tep and a.nguon:
                so, tong = chep_kho_tep(a.nguon, a.kho_tep)
                print(f'Kho tệp: chép {so} tệp mới / {tong} tệp trong {a.nguon} vào {a.kho_tep}')
            elif a.kho_tep:
                so, tong = tai_kho_tep(dr, a.kho_tep)
                print(f'Kho tệp: tải {so} tệp mới / {tong} tệp trên Drive vào {a.kho_tep}')
        else:
            p.error('khoi-phuc cần --liet-ke, --thu, --csdl hoặc --kho-tep')
    elif a.lenh == 'khoa' and a.viec == 'giai-ma':
        if len(a.tep) != 2:
            p.error('khoa giai-ma cần đúng hai tệp: <tệp .enc> <tệp ra>')
        vao, ra = Path(a.tep[0]), Path(a.tep[1])
        khoa = doc_khoa(tep_khoa(env))
        try:
            fd = os.open(ra, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)     # bản rõ có bí mật: 600 ngay lúc tạo, không ghi đè
        except FileExistsError:
            raise SystemExit(f'{ra} đã có — chọn tên tệp ra khác (không ghi đè)') from None
        giai_ma_tep(vao, ra, khoa, vao.name, fd=fd)           # ghi thẳng vào fd vừa tạo, không mở lại theo tên
        print(f'Đã giải mã {vao.name} → {ra}')
    elif a.lenh == 'khoa':
        if a.tep:
            p.error(f'khoa {a.viec} không nhận tệp')
        tep = tep_khoa(env)
        mong = (env.get('SAO_LUU_VAN_TAY') or '').strip()
        if a.viec == 'tao' and mong and not tep.exists():
            # khóa đã có từ trước (van_hanh.env ghi dấu vân tay) mà tệp mất: không lặng lẽ sinh khóa mới — bản sao lưu sau sẽ dùng khóa máy
            # quản trị không có, bản cũ chỉ mở bằng khóa cũ
            raise SystemExit(f'CẢNH BÁO: mất tệp khóa {tep} (van_hanh.env ghi SAO_LUU_VAN_TAY={mong}) — KHÔNG sinh khóa mới, sao lưu dừng '
                             f'tới khi chép lại bản sao khóa từ máy quản trị vào đó ({CACH_CO_KHOA}); khóa cũ mất hẳn thì xóa dòng '
                             'SAO_LUU_VAN_TAY rồi chạy lại: sudo banin-van-hanh khoa tao')
        if a.viec == 'tao' and tao_khoa(tep):
            print(f'Đã sinh khóa mã hóa bản sao lưu {tep} (quyền 600). Cất ngay một bản sao ở máy quản trị rồi ghi dấu vân tay dưới vào '
                  f'van_hanh.env (SAO_LUU_VAN_TAY=…) ({CACH_CO_KHOA}) — mất khóa là mất mọi bản sao lưu đã mã hóa.')
        elif a.viec == 'tao':
            print(f'Đã có khóa {tep} — không ghi đè.')
        vt = hien_van_tay(van_tay(doc_khoa(tep)))
        print(f'Dấu vân tay khóa: {vt}')
        if mong and mong != vt:
            print(f'CẢNH BÁO: khác SAO_LUU_VAN_TAY={mong} trong van_hanh.env — khóa đã bị thay ({CACH_CO_KHOA})', file=sys.stderr)
    elif a.lenh == 'kiem-tra':
        kiem_tra(env)
    elif a.lenh == 'tuyen-cham':
        sys.exit(tuyen_cham())
    elif a.lenh == 'dang-chay':
        sys.exit(dang_chay())
    elif a.lenh == 'rust':
        if a.viec == 'trang-thai':
            trang_thai_rust()
        elif a.viec in ('bat', 'tat'):
            doi_phan(a.phan, a.viec == 'bat', getattr(a, 'gia_tri', None), a.bat_chap_viec)
        elif a.viec == 'kiem':
            d = Path(a.thu_muc) if a.thu_muc else ban_rust()
            if d is None:
                raise SystemExit('Chưa có bản Rust nào (/opt/banin/rust/hien_tai) — đưa lên bằng dua_len.py --rust-ci')
            loi = kiem_rust(d, a.ma)
            print('Đạt' if not loi else f'HỎNG {len(loi)} mục')
            sys.exit(1 if loi else 0)
        elif a.viec == 'lui':
            lui_rust(a.bat_chap_viec)
        elif a.viec == 'cai':
            cai_rust(a.nguon, a.sha256, a.ma)
        elif a.viec == 'chuan-bi':
            chuan_bi_rust()
    elif a.lenh == 'bao-thu':
        if not gui_ntfy(env, 'Bá Nin: tin thử', f'Máy chủ {env.get("TEN_MIEN", socket.gethostname())} gửi tin thử lúc {nhan_gio()}.'):
            raise SystemExit('Không gửi được (thiếu NTFY_URL trong /etc/banin/van_hanh.env?)')


if __name__ == '__main__':
    main()

