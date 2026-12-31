"""Phát hành APK Bá Nin Quét (Android) lên máy chủ trung tâm để người dùng tải từ trang đầu (`/`) — chạy ở máy quản trị
(docs/may-chu-trung-tam.md mục 5k).

python trung_tam/trien_khai/phat_hanh_android.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "…"] [--khong-dung | --apk <file>]

1. Dựng APK đã ký: `gradlew assembleRelease` trong ba-nin-quet/App/Android. Khóa ký, client Google, địa chỉ máy chủ và địa bàn lấy ở
   local.properties của app (ba-nin-quet/App/Android/README.md) — chạy từ thư mục dự án chính, worktree không có file đó.
   --khong-dung: dùng app-release.apk đã dựng; --apk: dùng một APK đã ký có sẵn.
2. Chép APK (đổi tên BaNinQuet_<bản>.apk) và ban.json (số bản, sha256, cỡ, ghi chú) sang /var/lib/banin/ban_app/android-apk của máy
   chủ, bỏ APK cũ. App Bá Nin Quét tự cập nhật đọc các thông tin đó, --ghi-chu hiện trong hộp Có bản mới.
3. Hỏi lại máy chủ: tuyến hỏi bản mới /api/v1/ban-app/android-apk đã trả đúng bản, băm và cỡ đó chưa.
Số bản = versionName trong ba-nin-quet/App/Android/app/build.gradle.kts. Cài đè trên điện thoại cần versionCode lớn hơn bản đang cài
và cùng khóa ký.
Bản Rust `banin phat-hanh-android` cùng tham số (BANIN_LENH_RUST=phat-hanh-android + BANIN_LENH_RUST_TEP: main() gọi nó, mã 75 thì bản
này chạy)."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from trung_tam.trien_khai.phat_hanh_app import PORT as SERVER_PORT, run as run, run_rust as run_rust, copy_up as upload_release  # noqa: E402
ANDROID = PROJECT_ROOT / 'ba-nin-quet' / 'App' / 'Android'
BUILT_APK = ANDROID / 'app' / 'build' / 'outputs' / 'apk' / 'release' / 'app-release.apk'
PLATFORM = 'android-apk'


def version_number():
    """versionName trong defaultConfig của app Android."""
    gradle_text = (ANDROID / 'app' / 'build.gradle.kts').read_text(encoding='utf-8')
    return re.search(r'versionName\s*=\s*"([^"]+)"', gradle_text).group(1)


def build():
    """assembleRelease; AGP chỉ ra app-release.apk khi có khóa ký (không có thì ra app-release-unsigned.apk)."""
    gradlew = ANDROID / ('gradlew.bat' if sys.platform == 'win32' else 'gradlew')
    started_at = time.time()
    run([str(gradlew), 'assembleRelease'], cwd=ANDROID)
    if not BUILT_APK.is_file() or BUILT_APK.stat().st_mtime < started_at:
        sys.exit('Dừng: dựng xong nhưng không ra APK đã ký — local.properties của app chưa khai banin.signing '
                 '(ba-nin-quet/App/Android/README.md)')


def create_version_json(version, apk, notes, released_at=None):
    """ban.json máy chủ đọc (trung_tam/routers/ban_app.py) cho APK `apk` (đã mang tên phát hành): APK không có chu_ky — máy Android tự
    kiểm chữ ký APK; có sha256 + co để app so sau khi tải và hiện cỡ trước khi tải."""
    apk = Path(apk)
    hasher = hashlib.sha256()
    with apk.open('rb') as apk_file:
        for chunk in iter(lambda: apk_file.read(1 << 20), b''):
            hasher.update(chunk)
    released_at = released_at or datetime.now().astimezone()
    return {'ban': version, 'tep': apk.name, 'sha256': hasher.hexdigest(), 'co': apk.stat().st_size, 'ghi_chu': notes,
            'luc': released_at.isoformat(timespec='seconds')}


def release_building(response_text, release_manifest):
    """Máy chủ (tuyến hỏi bản mới, `?ban=0.0.0`) trả đúng bản, băm và cỡ vừa chép lên?"""
    try:
        payload = json.loads(response_text)
    except ValueError:
        return False
    return (isinstance(payload, dict) and payload.get('version') == release_manifest['ban']
            and payload.get('sha256') == release_manifest['sha256'] and payload.get('size') == release_manifest['co']
            and str(payload.get('url', '')).endswith(f"/{release_manifest['tep']}"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    exit_code = run_rust('phat-hanh-android', argv)
    if exit_code is not None:
        sys.exit(exit_code)
    parser = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_android.py',
                                description='Dựng và đưa APK Bá Nin Quét lên máy chủ trung tâm (nút tải ở trang đầu)')
    parser.add_argument('host', metavar='may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    parser.add_argument('--khoa', dest='key', metavar='KHOA', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    parser.add_argument('--ghi-chu', dest='notes', metavar='GHI_CHU', default='', help='một hai câu về bản này — app hiện trong hộp Có bản mới')
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument('--khong-dung', dest='skip_build', action='store_true', help='không dựng lại, dùng app-release.apk đã dựng')
    source_group.add_argument('--apk', help='dùng APK đã ký này thay vì dựng')
    args = parser.parse_args(argv)
    version = version_number()
    if args.apk:
        apk = Path(args.apk)
    else:
        if not args.skip_build:
            build()
        apk = BUILT_APK
    if not apk.is_file():
        sys.exit(f'Dừng: không có APK {apk} — chạy lại không kèm --khong-dung')
    release_name = f'BaNinQuet_{version}.apk'
    with tempfile.TemporaryDirectory() as temp_dir:
        staged_apk = Path(temp_dir) / release_name
        shutil.copyfile(apk, staged_apk)
        release_manifest = create_version_json(version, staged_apk, args.notes.strip())
        response_text = upload_release(args.host, args.key, PLATFORM, staged_apk, release_manifest,
                                       f"curl -s 'http://127.0.0.1:{SERVER_PORT}/api/v1/ban-app/{PLATFORM}?ban=0.0.0'")
    if not release_building(response_text, release_manifest):
        sys.exit(f'Dừng: đã chép {release_name} lên nhưng máy chủ chưa phát nó — máy chủ chưa đặt TRUNG_TAM_BAN_APP '
                 '(chạy dua_len.py kèm --cai-dat <tên miền> một lần) hoặc đang chạy bản mã cũ')
    print(f'Máy chủ đang phát {release_name} — nút "Tải Bá Nin Quét (Android)" ở trang đầu tải bản này')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f'Dừng: lệnh {Path(str(error.cmd[0])).name} thoát mã {error.returncode}')
