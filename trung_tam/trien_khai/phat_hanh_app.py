"""Phát hành một bản app Bá Nin (vỏ Windows) để các máy đã cài tự cập nhật — chạy ở máy quản trị (docs/app-windows.md mục 5d).

python trung_tam/trien_khai/phat_hanh_app.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "…"] [--khoa-ky <file>] [--khong-dung]

1. Dựng bộ cài của bản đang ghi ở vo_app/src-tauri/Cargo.toml (`npm run tauri build` kèm tauri.phat-hanh.conf.json) và ký bằng khóa
   riêng .secrets/cap_nhat_app.key → BaNin_<bản>_x64-setup.exe + .sig. --khong-dung: dùng lại bộ cài đã dựng của đúng bản đó.
2. Chép bộ cài và ban.json sang thư mục TRUNG_TAM_BAN_APP của máy chủ trung tâm (/var/lib/banin/ban_app/windows-x86_64), bỏ bộ cài cũ
   (chep_len — phat_hanh_android.py dùng chung).
3. Hỏi lại máy chủ: tuyến /api/v1/ban-app đã phát đúng bản đó chưa.
Tăng số bản ở Cargo.toml trước khi chạy — app chỉ cập nhật khi bản trên máy chủ LỚN hơn bản đang cài.
Bản Rust `banin phat-hanh-app` cùng tham số (BANIN_LENH_RUST=phat-hanh-app + BANIN_LENH_RUST_TEP: main() gọi nó, mã 75 thì bản này chạy)."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
VO_APP = GOC / 'vo_app'
NEN = 'windows-x86_64'
TAM = '/tmp/banin-ban-app'
CONG = 8600


def chay(lenh, **kw):
    return subprocess.run(lenh, check=True, **kw)


def so_ban():
    """Số bản của app: dòng version trong [package] của vo_app/src-tauri/Cargo.toml (tauri.conf.json không ghi bản riêng)."""
    chu = (VO_APP / 'src-tauri' / 'Cargo.toml').read_text(encoding='utf-8')
    return re.search(r'^\[package\].*?^version\s*=\s*"([^"]+)"', chu, re.S | re.M).group(1)


def khoa_ky_mac_dinh():
    """.secrets/cap_nhat_app.key của dự án; chạy từ worktree (.claude/worktrees/<tên>) thì lấy của thư mục dự án chính."""
    tep = GOC / '.secrets' / 'cap_nhat_app.key'
    if not tep.is_file() and GOC.parent.name == 'worktrees' and GOC.parent.parent.name == '.claude':
        tep = GOC.parents[2] / '.secrets' / 'cap_nhat_app.key'
    return tep


def dung(khoa_ky):
    """Dựng bộ cài có chữ ký. Khóa riêng đưa vào bằng biến môi trường của riêng lệnh dựng (khóa không đặt mật khẩu)."""
    npm = shutil.which('npm')
    if not npm:
        sys.exit('Dừng: không tìm thấy npm (cài Node.js — docs/app-windows.md mục 2)')
    moi_truong = {**os.environ, 'TAURI_SIGNING_PRIVATE_KEY': Path(khoa_ky).read_text(encoding='utf-8').strip(),
                  'TAURI_SIGNING_PRIVATE_KEY_PASSWORD': ''}
    chay([npm, 'run', 'tauri', '--', 'build', '--config', 'src-tauri/tauri.phat-hanh.conf.json'], cwd=VO_APP, env=moi_truong)


def tao_ban_json(ban, bo_cai, ghi_chu, luc=None):
    """Nội dung ban.json máy chủ đọc (trung_tam/routers/ban_app.py); chữ ký là NỘI DUNG file .sig cạnh bộ cài."""
    chu_ky = Path(f'{bo_cai}.sig')
    if not Path(bo_cai).is_file() or not chu_ky.is_file():
        sys.exit(f'Dừng: chưa có bộ cài đã ký của bản {ban} ({Path(bo_cai).name} và file .sig) — chạy lại không kèm --khong-dung')
    luc = luc or datetime.now().astimezone()
    return {'ban': ban, 'tep': Path(bo_cai).name, 'chu_ky': chu_ky.read_text(encoding='utf-8').strip(), 'ghi_chu': ghi_chu,
            'luc': luc.isoformat(timespec='seconds')}


def chep_len(may, khoa, nen, bo_cai, ban_json, lenh_hoi):
    """Chép bộ cài + ban.json vào /var/lib/banin/ban_app/<nền> của máy chủ rồi chạy lenh_hoi ở đó → chữ lenh_hoi in ra.
    Bộ cài vào trước, ban.json sau cùng (máy chủ chỉ phát bản khi cả hai khớp nhau); rồi mới bỏ bộ cài cũ."""
    thu_muc = f'/var/lib/banin/ban_app/{nen}'
    ssh = ['-i', khoa, '-o', 'BatchMode=yes']
    print(f'Bản {ban_json["ban"]}: {Path(bo_cai).name}, {Path(bo_cai).stat().st_size / 1e6:.1f} MB → {may}')
    with tempfile.TemporaryDirectory() as tam:
        tep_json = Path(tam) / 'ban.json'
        tep_json.write_text(json.dumps(ban_json, ensure_ascii=False, indent=1), encoding='utf-8')
        chay(['ssh', *ssh, may, f'rm -rf {TAM} && mkdir -p {TAM}'])
        chay(['scp', *ssh, '-q', str(bo_cai), str(tep_json), f'{may}:{TAM}/'])
    ten = Path(bo_cai).name
    cai = f'sudo install -o banin -g banin -m 644 {TAM}'
    lenh = [f'sudo install -d -o banin -g banin -m 755 {thu_muc}', f"{cai}/'{ten}' {thu_muc}/", f'{cai}/ban.json {thu_muc}/',
            f"sudo find {thu_muc} -type f ! -name '{ten}' ! -name ban.json -delete", f'rm -rf {TAM}', lenh_hoi]
    return chay(['ssh', *ssh, may, ' && '.join(lenh)], capture_output=True, text=True, encoding='utf-8').stdout


def chay_rust(ten, argv):
    """BANIN_LENH_RUST có lệnh `ten` (dua-len, phat-hanh-app, phat-hanh-android) và có nhị phân: chạy bản Rust `banin <ten> <argv>`
    (scripts/lenh_rust.py chay_lenh; rust/README.md mục Đưa bản lên, phát hành app) → mã thoát; None (tắt — mặc định, hay bản Rust nhường
    mã 75) → bản Python này chạy."""
    if str(GOC / 'scripts') not in sys.path:
        sys.path.append(str(GOC / 'scripts'))
    import lenh_rust
    return lenh_rust.chay_lenh(ten, argv, GOC)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ma = chay_rust('phat-hanh-app', argv)
    if ma is not None:
        sys.exit(ma)
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_app.py',
                                description='Dựng, ký và đưa một bản app Bá Nin lên máy chủ trung tâm để các máy tự cập nhật')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ghi-chu', default='', help='một hai câu về bản này — hiện cho người dùng cạnh nút Cập nhật')
    p.add_argument('--khoa-ky', help='khóa riêng ký bản cập nhật (mặc định .secrets/cap_nhat_app.key)')
    p.add_argument('--khong-dung', action='store_true', help='không dựng lại, dùng bộ cài đã dựng và ký của đúng bản này')
    a = p.parse_args(argv)
    khoa_ky = Path(a.khoa_ky) if a.khoa_ky else khoa_ky_mac_dinh()
    if not a.khong_dung and not khoa_ky.is_file():
        sys.exit(f'Dừng: không có khóa ký bản cập nhật ({khoa_ky}) — docs/app-windows.md mục 5d')
    ban = so_ban()
    bo_cai = VO_APP / 'src-tauri' / 'target' / 'release' / 'bundle' / 'nsis' / f'BaNin_{ban}_x64-setup.exe'
    if not a.khong_dung:
        dung(khoa_ky)
    ban_json = tao_ban_json(ban, bo_cai, a.ghi_chu.strip())
    tra = chep_len(a.may, a.khoa, NEN, bo_cai, ban_json, f"curl -s 'http://127.0.0.1:{CONG}/api/v1/ban-app/{NEN}?ban=0.0.0'")
    try:
        dang_phat = json.loads(tra).get('version')
    except ValueError:
        dang_phat = None
    if dang_phat != ban:
        sys.exit(f'Dừng: đã chép bản {ban} lên nhưng máy chủ chưa phát nó — máy chủ chưa đặt TRUNG_TAM_BAN_APP '
                 '(chạy dua_len.py kèm --cai-dat <tên miền> một lần) hoặc đang chạy bản mã cũ')
    print(f'Máy chủ đang phát bản {ban} — app đang mở sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
