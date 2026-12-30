"""Phát hành một bản app Bá Nin (vỏ Windows) để các máy đã cài tự cập nhật — chạy ở máy quản trị (docs/app-windows.md mục 5d).

python trung_tam/trien_khai/phat_hanh_app.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "…"] [--khoa-ky <file>] [--khong-dung] [--kenh thu]
python trung_tam/trien_khai/phat_hanh_app.py <người>@<máy> --khoa <khóa SSH> --len-on-dinh

1. Dựng bộ cài của bản đang ghi ở vo_app/src-tauri/Cargo.toml (`npm run tauri build` kèm tauri.phat-hanh.conf.json) và ký bằng khóa
   riêng .secrets/cap_nhat_app.key → BaNin_<bản>_x64-setup.exe + .sig. --khong-dung: dùng lại bộ cài đã dựng của đúng bản đó.
2. Chép bộ cài và ban.json sang thư mục TRUNG_TAM_BAN_APP của máy chủ trung tâm (/var/lib/banin/ban_app/windows-x86_64), bỏ bộ cài cũ
   (chep_len — phat_hanh_android.py dùng chung).
3. Hỏi lại máy chủ: tuyến /api/v1/ban-app đã phát đúng bản đó chưa.
--kenh thu (VH-7): phát bản này ở KÊNH THỬ (/var/lib/banin/ban_app/windows-x86_64-thu) — chỉ máy chọn kênh thử nhận, máy khác vẫn ở bản ổn định.
--len-on-dinh: không dựng gì, đưa bản đang ở kênh thử lên kênh ổn định (chép sang windows-x86_64, rồi bỏ bản thử).
Tăng số bản ở Cargo.toml trước khi chạy — app chỉ cập nhật khi bản trên máy chủ LỚN hơn bản đang cài.
Bản Rust `banin phat-hanh-app` cùng tham số trừ hai cờ kênh (gặp `--kenh` / `--len-on-dinh` bản Rust nhường: mã 75, bản Python chạy) (BANIN_LENH_RUST=phat-hanh-app + BANIN_LENH_RUST_TEP: main() gọi nó, mã 75 thì bản này chạy)."""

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
NEN_THU = f'{NEN}-thu'                                # thư mục kênh thử (trung_tam/routers/ban_app.py HAU_TO_THU)
THU_MUC_BAN_APP = '/var/lib/banin/ban_app'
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
    thu_muc = f'{THU_MUC_BAN_APP}/{nen}'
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


def so_phien_ban(ban):
    """'0.3.0' / 'v0.3.0' → (0, 3, 0) để so (cùng quy tắc routers/ban_app.so_ban); không phải dãy số → ()."""
    try:
        return tuple(int(x) for x in str(ban).strip().removeprefix('v').split('.'))
    except ValueError:
        return ()


def doc_ban_may(may, khoa, nen):
    """ban.json của một nền trên máy chủ → dict; chưa có / hỏng → None."""
    tra = subprocess.run(['ssh', '-i', khoa, '-o', 'BatchMode=yes', may, f'sudo cat {THU_MUC_BAN_APP}/{nen}/ban.json'],
                         capture_output=True, text=True, encoding='utf-8')
    try:
        tt = json.loads(tra.stdout)
    except ValueError:
        return None
    return tt if isinstance(tt, dict) else None


def _bam_khop(a, b):
    """Lệnh trên máy chủ: sha256 của hai tệp bằng nhau (khác thì dừng cả chuỗi lệnh — chưa xóa gì)."""
    return f"test \"$(sudo sha256sum {a} | cut -d' ' -f1)\" = \"$(sudo sha256sum {b} | cut -d' ' -f1)\""


def lenh_len_on_dinh(ten):
    """Các lệnh chạy trên máy chủ: chép bộ cài rồi ban.json của kênh thử sang kênh ổn định (ban.json sau cùng), mỗi tệp chép xong phải
    khớp sha256 với bản gốc mới đi tiếp; chỉ khi cả hai khớp mới bỏ bộ cài cũ của kênh ổn định và xóa kênh thử."""
    on, thu = f'{THU_MUC_BAN_APP}/{NEN}', f'{THU_MUC_BAN_APP}/{NEN_THU}'
    cai = 'sudo install -o banin -g banin -m 644'
    return [f'sudo install -d -o banin -g banin -m 755 {on}', f"{cai} {thu}/'{ten}' {on}/", _bam_khop(f"{thu}/'{ten}'", f"{on}/'{ten}'"),
            f'{cai} {thu}/ban.json {on}/', _bam_khop(f'{thu}/ban.json', f'{on}/ban.json'),
            f"sudo find {on} -type f ! -name '{ten}' ! -name ban.json -delete", f'sudo rm -rf {thu}']


def len_on_dinh(may, khoa):
    """Đưa bản đang ở kênh thử lên ổn định; in bản đã đưa. Dừng nếu kênh thử trống, bản thử KHÔNG lớn hơn bản ổn định (không hạ bản:
    máy đã ở bản ổn định cao hơn sẽ không nhận được bản thấp hơn), hay chép sang rồi máy chủ không phát đúng bản đó."""
    ssh = ['-i', khoa, '-o', 'BatchMode=yes']
    tt = doc_ban_may(may, khoa, NEN_THU)
    try:
        ten, ban = tt['tep'], tt['ban']
        if not re.fullmatch(r'[A-Za-z0-9._+-]+', ten) or ten in ('.', '..') or not so_phien_ban(ban):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        sys.exit('Dừng: kênh thử chưa có bản nào (hay ban.json hỏng) — phát bản thử trước bằng --kenh thu')
    on_dinh = doc_ban_may(may, khoa, NEN)
    if on_dinh and so_phien_ban(ban) <= so_phien_ban(on_dinh.get('ban', '')):
        sys.exit(f'Dừng: bản thử {ban} không lớn hơn bản ổn định {on_dinh.get("ban")} — đưa lên sẽ HẠ bản (máy đã ở bản ổn định không nhận '
                 'được). Tăng số bản ở Cargo.toml rồi phát lại bản thử, hay xóa thư mục windows-x86_64-thu trên máy chủ nếu bỏ bản thử')
    hoi = f"curl -s 'http://127.0.0.1:{CONG}/api/v1/ban-app/{NEN}?ban=0.0.0'"
    tra = chay(['ssh', *ssh, may, ' && '.join([*lenh_len_on_dinh(ten), hoi])], capture_output=True, text=True, encoding='utf-8').stdout
    try:
        dang_phat = json.loads(tra).get('version')
    except ValueError:
        dang_phat = None
    if dang_phat != ban:
        sys.exit(f'Dừng: đã chép bản {ban} sang kênh ổn định nhưng máy chủ chưa phát nó — kiểm tra {THU_MUC_BAN_APP}/{NEN} trên máy chủ')
    print(f'Bản {ban} đã lên kênh ổn định — mọi máy thấy khi mở lại app hoặc bấm Kiểm tra bản mới; kênh thử đã trống')


def chay_rust(ten, argv):
    """BANIN_LENH_RUST có lệnh `ten` (dua-len, phat-hanh-app, phat-hanh-android) và có nhị phân: chạy bản Rust `banin <ten> <argv>`
    (scripts/lenh_rust.py run_command; rust/README.md mục Đưa bản lên, phát hành app) → mã thoát; None (tắt — mặc định, hay bản Rust nhường
    mã 75) → bản Python này chạy."""
    if str(GOC / 'scripts') not in sys.path:
        sys.path.append(str(GOC / 'scripts'))
    import lenh_rust
    return lenh_rust.run_command(ten, argv, GOC)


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
    p.add_argument('--kenh', choices=('on_dinh', 'thu'), default='on_dinh',
                   help='thu = phát ở kênh thử (chỉ máy chọn kênh thử nhận); mặc định on_dinh')
    p.add_argument('--len-on-dinh', action='store_true', help='đưa bản đang ở kênh thử lên kênh ổn định (không dựng, không ký)')
    a = p.parse_args(argv)
    if a.len_on_dinh:
        if a.kenh != 'on_dinh':
            sys.exit('Dừng: --len-on-dinh không đi cùng --kenh')
        return len_on_dinh(a.may, a.khoa)
    nen = NEN_THU if a.kenh == 'thu' else NEN
    if a.kenh == 'thu':
        on_dinh = doc_ban_may(a.may, a.khoa, NEN)
        if on_dinh and so_phien_ban(so_ban()) <= so_phien_ban(on_dinh.get('ban', '')):
            print(f'Cảnh báo: bản thử {so_ban()} không lớn hơn bản ổn định {on_dinh.get("ban")} — máy kênh thử sẽ nhận bản ổn định, '
                  'không phải bản này; tăng số bản ở Cargo.toml', file=sys.stderr)
    khoa_ky = Path(a.khoa_ky) if a.khoa_ky else khoa_ky_mac_dinh()
    if not a.khong_dung and not khoa_ky.is_file():
        sys.exit(f'Dừng: không có khóa ký bản cập nhật ({khoa_ky}) — docs/app-windows.md mục 5d')
    ban = so_ban()
    bo_cai = VO_APP / 'src-tauri' / 'target' / 'release' / 'bundle' / 'nsis' / f'BaNin_{ban}_x64-setup.exe'
    if not a.khong_dung:
        dung(khoa_ky)
    ban_json = tao_ban_json(ban, bo_cai, a.ghi_chu.strip())
    tra = chep_len(a.may, a.khoa, nen, bo_cai, ban_json, f"curl -s 'http://127.0.0.1:{CONG}/api/v1/ban-app/{nen}?ban=0.0.0'")
    try:
        dang_phat = json.loads(tra).get('version')
    except ValueError:
        dang_phat = None
    if dang_phat != ban:
        sys.exit(f'Dừng: đã chép bản {ban} lên nhưng máy chủ chưa phát nó — máy chủ chưa đặt TRUNG_TAM_BAN_APP '
                 '(chạy dua_len.py kèm --cai-dat <tên miền> một lần) hoặc đang chạy bản mã cũ')
    if a.kenh == 'thu':
        print(f'Máy chủ đang phát bản thử {ban} — chỉ máy chọn kênh thử thấy; đưa lên mọi máy bằng --len-on-dinh')
    else:
        print(f'Máy chủ đang phát bản {ban} — app đang mở sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
