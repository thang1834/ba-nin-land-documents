"""Phát hành APK Bá Nin Quét (Android) lên máy chủ trung tâm để người dùng tải từ trang đầu (`/`) — chạy ở máy quản trị
(docs/may-chu-trung-tam.md mục 5k).

python trung_tam/trien_khai/phat_hanh_android.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "…"] [--khong-dung | --apk <file>]

1. Dựng APK đã ký: `gradlew assembleRelease` trong ba-nin-quet/App/Android. Khóa ký, client Google, địa chỉ máy chủ và địa bàn lấy ở
   local.properties của app (ba-nin-quet/App/Android/README.md) — chạy từ thư mục dự án chính, worktree không có file đó.
   --khong-dung: dùng app-release.apk đã dựng; --apk: dùng một APK đã ký có sẵn.
2. Chép APK (đổi tên BaNinQuet_<bản>.apk) và ban.json sang /var/lib/banin/ban_app/android-apk của máy chủ, bỏ APK cũ.
3. Hỏi lại máy chủ: link cố định /api/v1/ban-app/android-apk/bo-cai đã trỏ tới đúng APK đó chưa.
Số bản = versionName trong ba-nin-quet/App/Android/app/build.gradle.kts. Cài đè trên điện thoại cần versionCode lớn hơn bản đang cài
và cùng khóa ký."""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from trung_tam.trien_khai.phat_hanh_app import CONG, chay, chep_len      # noqa: E402
ANDROID = GOC / 'ba-nin-quet' / 'App' / 'Android'
APK_DUNG = ANDROID / 'app' / 'build' / 'outputs' / 'apk' / 'release' / 'app-release.apk'
NEN = 'android-apk'


def so_ban():
    """versionName trong defaultConfig của app Android."""
    chu = (ANDROID / 'app' / 'build.gradle.kts').read_text(encoding='utf-8')
    return re.search(r'versionName\s*=\s*"([^"]+)"', chu).group(1)


def dung():
    """assembleRelease; AGP chỉ ra app-release.apk khi có khóa ký (không có thì ra app-release-unsigned.apk)."""
    gradlew = ANDROID / ('gradlew.bat' if sys.platform == 'win32' else 'gradlew')
    bat_dau = time.time()
    chay([str(gradlew), 'assembleRelease'], cwd=ANDROID)
    if not APK_DUNG.is_file() or APK_DUNG.stat().st_mtime < bat_dau:
        sys.exit('Dừng: dựng xong nhưng không ra APK đã ký — local.properties của app chưa khai banin.signing '
                 '(ba-nin-quet/App/Android/README.md)')


def tao_ban_json(ban, ten_tep, ghi_chu, luc=None):
    """ban.json máy chủ đọc (trung_tam/routers/ban_app.py); APK không có chu_ky — máy Android tự kiểm chữ ký APK."""
    luc = luc or datetime.now().astimezone()
    return {'ban': ban, 'tep': ten_tep, 'ghi_chu': ghi_chu, 'luc': luc.isoformat(timespec='seconds')}


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_android.py',
                                description='Dựng và đưa APK Bá Nin Quét lên máy chủ trung tâm (nút tải ở trang đầu)')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ghi-chu', default='', help='một hai câu về bản này (ghi vào ban.json)')
    nhom = p.add_mutually_exclusive_group()
    nhom.add_argument('--khong-dung', action='store_true', help='không dựng lại, dùng app-release.apk đã dựng')
    nhom.add_argument('--apk', help='dùng APK đã ký này thay vì dựng')
    a = p.parse_args(argv)
    ban = so_ban()
    if a.apk:
        apk = Path(a.apk)
    else:
        if not a.khong_dung:
            dung()
        apk = APK_DUNG
    if not apk.is_file():
        sys.exit(f'Dừng: không có APK {apk} — chạy lại không kèm --khong-dung')
    ten = f'BaNinQuet_{ban}.apk'
    with tempfile.TemporaryDirectory() as tam:
        ban_sao = Path(tam) / ten
        shutil.copyfile(apk, ban_sao)
        tra = chep_len(a.may, a.khoa, NEN, ban_sao, tao_ban_json(ban, ten, a.ghi_chu.strip()),
                       f"curl -s -o /dev/null -w '%{{redirect_url}}' 'http://127.0.0.1:{CONG}/api/v1/ban-app/{NEN}/bo-cai'")
    if not tra.strip().endswith(f'/{ten}'):
        sys.exit(f'Dừng: đã chép {ten} lên nhưng máy chủ chưa phát nó — máy chủ chưa đặt TRUNG_TAM_BAN_APP '
                 '(chạy dua_len.py kèm --cai-dat <tên miền> một lần) hoặc đang chạy bản mã cũ')
    print(f'Máy chủ đang phát {ten} — nút "Tải Bá Nin Quét (Android)" ở trang đầu tải bản này')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
