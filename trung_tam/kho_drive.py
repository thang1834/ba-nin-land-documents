"""Drive giữ bản gốc của kho tệp máy chủ trung tâm; đĩa máy chủ chỉ là bộ đệm (người dùng chốt 16/11/2026 — docs/may-chu-trung-tam.md
mục 5d, docs/quan-tri-may-chu.md mục 3).

  python -m trung_tam.kho_drive dong-bo [--tran-gb N]
  python -m trung_tam.kho_drive danh-dau-lai

`danh-dau-lai`: ghi dấu cho mọi tệp kho đang có trên Drive — dựng lại máy chủ từ bản sao lưu (khôi phục CSDL) thì chạy lệnh này thay vì
tải cả kho về: tệp được tải về dần khi có người mở.

Dùng chung đăng nhập Drive của bản sao lưu (tài khoản kho, phạm vi drive.file — trung_tam/trien_khai/dang_nhap_drive.py) và **chung
thư mục** `Bá Nin — sao lưu máy chủ/kho_tep` của nó: tệp kho chỉ có một bản trên Drive, vừa là bản gốc vừa là bản sao lưu. Tên file
Drive = sha256 nội dung.

`dong-bo` (timer banin-kho-drive, 2 phút / lần, chạy bằng người dùng banin):
  1. tệp trên đĩa chưa có dấu .drive/…: Drive đã có đúng nội dung (sha256Checksum) thì chỉ ghi dấu, chưa có thì tải lên (6 tệp một
     lúc), Drive nhận đúng sha256 mới ghi dấu — tệp có sẵn từ trước (đã lên Drive qua bản sao lưu đêm) không phải tải lại;
  2. bộ đệm quá trần (TRUNG_TAM_KHO_TEP_TRAN_GB, mặc định 20 GB): xóa khỏi đĩa tệp đã có dấu, lâu không dùng nhất trước (giờ sửa —
     KhoTep.mo đặt lại mỗi lần đọc), tới khi còn 90 % trần; tệp vừa dùng trong GIU_GAN_GIAY không xóa. Tệp chưa có dấu không bao giờ bị
     xóa. Đọc lại tệp đã xóa → KhoTep.mo tải về từ Drive.
In một dòng JSON tóm tắt; tệp nào lỗi (hay Drive không trả lời) thì để lượt sau, vẫn thoát 0 — lỗi kéo dài thì `banin-van-hanh kiem-tra`
báo (tệp chưa lên Drive quá CHAM_GIO giờ)."""

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from trung_tam.kho_tep import THU_MUC_DAU, KhoTep

TEN_GOC = 'Bá Nin — sao lưu máy chủ'            # = van_hanh.TEN_GOC (test_kho_drive kiểm)
TEN_KHO = 'kho_tep'
PHAM_VI = ('https://www.googleapis.com/auth/drive.file',)
SO_LUONG = 6
GIU_GAN_GIAY = 24 * 3600
TRAN_GB_MAC_DINH = 20.0
CON_LAI = 0.9                                    # dọn tới khi bộ đệm còn 90 % trần (không dọn lắt nhắt mỗi lượt)
CHAM_GIO = 1                                     # van_hanh.kiem báo khi có tệp nằm trên đĩa quá chừng này giờ mà chưa lên Drive


def tao_drive(tep_token):
    """Hàm → DriveRest trên token tài khoản kho (mỗi lần gọi một phiên HTTP riêng — dùng mỗi luồng một cái). Đọc token lúc gọi, không
    lúc dựng app: token đọc không được chỉ làm hỏng việc tải tệp đã bị dọn, không làm API không chạy được."""
    def tao():
        scripts = str(Path(__file__).resolve().parent.parent / 'scripts')     # kho.drive_rest (mã dùng chung với kho Drive của máy)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        from kho.drive_rest import DriveRest
        info = json.loads(Path(tep_token).read_text(encoding='utf-8'))
        return DriveRest(AuthorizedSession(Credentials.from_authorized_user_info(info, PHAM_VI)))
    return tao


def tao_kho(cau_hinh):
    """KhoTep theo cấu hình (None khi chưa đặt TRUNG_TAM_KHO_TEP); có token Drive thì kho tải được bản gốc từ Drive."""
    if not cau_hinh.kho_tep:
        return None
    return KhoTep(cau_hinh.kho_tep, tao_drive(cau_hinh.kho_drive_token) if cau_hinh.kho_drive_token else None)


def _q(s):
    return s.replace('\\', '\\\\').replace("'", "\\'")


def _thu_muc(dr, ten, cha=None):
    """Thư mục `ten` token này đã tạo (cùng cách tìm với van_hanh.thu_muc — dấu properties.banin_sao_luu); chưa có thì tạo."""
    q = (f"name = '{_q(ten)}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
         " and properties has { key='banin_sao_luu' and value='1' }")
    q += f" and '{cha}' in parents" if cha else ''
    co = dr.files_list(q, fields='id,name,createdTime', order_by='createdTime')
    if co:
        return co[0]['id']
    meta = {'name': ten, 'mimeType': 'application/vnd.google-apps.folder', 'properties': {'banin_sao_luu': '1'}}
    if cha:
        meta['parents'] = [cha]
    return dr.tao(meta, fields='id')['id']


def thu_muc_kho(dr):
    return _thu_muc(dr, TEN_KHO, _thu_muc(dr, TEN_GOC))


def tep_tren_dia(kho):
    """{sha256: os.stat_result} của mọi tệp trong kho trên đĩa (<2>/<2>/<sha256>; bỏ thư mục dấu, tên tạm, thư mục tải dở)."""
    out = {}
    if not kho.goc.is_dir():
        return out
    for c1 in os.scandir(kho.goc):
        if not c1.is_dir() or c1.name.startswith('.') or len(c1.name) != 2:
            continue
        for c2 in os.scandir(c1.path):
            if not c2.is_dir() or len(c2.name) != 2:
                continue
            for f in os.scandir(c2.path):
                if f.is_file() and len(f.name) == 64 and f.name.startswith(c1.name + c2.name):
                    out[f.name] = f.stat()
    return out


def chua_len(kho, tren_dia):
    return sorted(sha for sha in tren_dia if not kho.dau(sha).is_file())


def dua_len(kho, tao_dr, can, in_ra=print, so_luong=SO_LUONG):
    """Đưa các tệp `can` (sha256, chưa có dấu) lên Drive và ghi dấu → (đã có sẵn trên Drive, vừa tải lên, số byte, [lỗi])."""
    if not can:
        return 0, 0, 0, []
    dr = tao_dr()
    tm = thu_muc_kho(dr)
    tren_drive = {}
    for f in dr.files_list(f"'{tm}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if f.get('sha256Checksum') == f['name']:
            tren_drive.setdefault(f['name'], f['id'])
    co_san, phai_tai = 0, []
    for sha in can:
        if sha in tren_drive:
            kho.ghi_dau(sha, tren_drive[sha])
            co_san += 1
        else:
            phai_tai.append(sha)
    rieng = threading.local()

    def mot(sha):
        if not hasattr(rieng, 'dr'):
            rieng.dr = tao_dr()
        p = kho.duong(sha)
        try:
            f = rieng.dr.tai_len(p, {'name': sha, 'parents': [tm], 'properties': {'loai': 'kho_tep'}},
                                 mime='application/octet-stream', fields='id,sha256Checksum')
        except FileNotFoundError:
            return 0, None                       # vừa bị xóa (không xảy ra khi chỉ lệnh này dọn) — lượt sau xét lại
        except Exception as e:                   # một tệp lỗi không chặn tệp khác; lượt sau thử lại
            return 0, f'{sha[:12]}…: {e}'
        if f.get('sha256Checksum') != sha:
            return 0, f'{sha[:12]}…: Drive nhận lệch nội dung (tệp trên đĩa hỏng?)'
        kho.ghi_dau(sha, f['id'])
        return p.stat().st_size, None

    tong, loi, xong = 0, [], 0
    with ThreadPoolExecutor(so_luong) as ex:
        for n, l in ex.map(mot, phai_tai):
            tong += n
            if l:
                loi.append(l)
            else:
                xong += 1
            if xong and xong % 200 == 0:
                in_ra(f'kho Drive: {xong}/{len(phai_tai)} tệp, {tong / 1e6:.0f} MB')
    return co_san, xong, tong, loi


def don_bo_dem(kho, tren_dia, tran_byte, giu_gan_giay=GIU_GAN_GIAY, bay_gio=None):
    """Bộ đệm quá trần → xóa tệp đã có dấu, lâu không dùng nhất trước, tới khi còn CON_LAI × trần → (số tệp xóa, số byte xóa, tổng còn)."""
    tong = sum(st.st_size for st in tren_dia.values())
    if tran_byte <= 0 or tong <= tran_byte:
        return 0, 0, tong
    bay_gio = time.time() if bay_gio is None else bay_gio
    dich = tran_byte * CON_LAI
    so, byte = 0, 0
    for sha, st in sorted(tren_dia.items(), key=lambda x: x[1].st_mtime):
        if tong <= dich:
            break
        if bay_gio - st.st_mtime < giu_gan_giay or not kho.dau(sha).is_file():
            continue
        try:
            kho.duong(sha).unlink()
        except FileNotFoundError:
            continue
        tong -= st.st_size
        so += 1
        byte += st.st_size
    return so, byte, tong


def dong_bo(kho, tao_dr, tran_byte, in_ra=print):
    bat_dau = time.monotonic()
    tren_dia = tep_tren_dia(kho)
    can = chua_len(kho, tren_dia)
    co_san, tai_len, so_byte, loi = dua_len(kho, tao_dr, can, in_ra)
    tren_dia = tep_tren_dia(kho)
    xoa, byte_xoa, con = don_bo_dem(kho, tren_dia, tran_byte)
    kq = {'tren_dia': len(tren_dia) - xoa, 'byte_tren_dia': con, 'chua_len': len(can), 'co_san_tren_drive': co_san, 'tai_len': tai_len,
          'byte_tai_len': so_byte, 'xoa_khoi_dia': xoa, 'byte_xoa': byte_xoa, 'loi': loi, 'giay': round(time.monotonic() - bat_dau, 1)}
    return kq


def danh_dau_lai(kho, tao_dr):
    """Ghi dấu cho mọi tệp kho có trên Drive (tên = sha256 = sha256Checksum) → (số tệp trên Drive, số dấu mới ghi)."""
    dr = tao_dr()
    tm = thu_muc_kho(dr)
    tong, moi = 0, 0
    for f in dr.files_list(f"'{tm}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if f.get('sha256Checksum') != f['name']:
            continue
        tong += 1
        if kho.id_drive(f['name']) is None:
            kho.ghi_dau(f['name'], f['id'])
            moi += 1
    return tong, moi


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.kho_drive', description='Kho tệp: bản gốc trên Drive, đĩa là bộ đệm')
    sub = p.add_subparsers(dest='lenh', required=True)
    d = sub.add_parser('dong-bo', help='đưa tệp mới lên Drive, dọn bộ đệm quá trần')
    d.add_argument('--tran-gb', type=float, help=f'trần bộ đệm (GB) — mặc định TRUNG_TAM_KHO_TEP_TRAN_GB, {TRAN_GB_MAC_DINH:g}')
    sub.add_parser('danh-dau-lai', help='ghi dấu cho mọi tệp kho đang có trên Drive (sau khi dựng lại máy chủ)')
    a = p.parse_args(argv)
    from trung_tam.cau_hinh import CauHinh
    ch = CauHinh.tu_moi_truong()
    if not ch.kho_tep:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_TEP.')
    if not ch.kho_drive_token:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_DRIVE_TOKEN (token Drive của tài khoản kho) — kho tệp chỉ ở trên đĩa.')
    kho = KhoTep(ch.kho_tep)
    tao_dr = tao_drive(ch.kho_drive_token)
    if a.lenh == 'danh-dau-lai':
        tong, moi = danh_dau_lai(kho, tao_dr)
        print(json.dumps({'tren_drive': tong, 'dau_moi': moi}, ensure_ascii=False), flush=True)
        return 0
    tran = (a.tran_gb if a.tran_gb is not None else ch.kho_tep_tran_gb) * 1e9
    try:
        kq = dong_bo(kho, tao_dr, tran, in_ra=lambda s: print(s, flush=True))
    except Exception as e:                       # Drive không trả lời…: lượt sau thử lại, kiem-tra báo nếu kéo dài
        kq = {'loi': [f'{type(e).__name__}: {e}']}
    print(json.dumps(kq, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
