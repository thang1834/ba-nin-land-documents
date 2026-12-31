"""Phát bộ nhị phân Rust Windows cho máy thợ tự cập nhật — chạy ở máy quản trị (docs/may-chu-trung-tam.md mục 5n, 28/11/2026).

python trung_tam/trien_khai/phat_hanh_tho.py <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--bo THƯ_MỤC] [--khoa-ky TỆP] [--chi-in]
python trung_tam/trien_khai/phat_hanh_tho.py --sinh-khoa-ky [--khoa-ky TỆP]      sinh cặp khóa ký (một lần, máy quản trị)
python trung_tam/trien_khai/phat_hanh_tho.py --van-tay-khoa-ky [--khoa-ky TỆP]   in khóa công khai + dấu vân tay

1. Lấy bộ Windows mà CI dựng từ đúng cây rust/ của --ban (.github/workflows/rust.yml, job máy chạy riêng, artifact
   banin-rust-windows-<12 ký tự mã cây>): tải bằng `gh` như dua_len.py --rust-ci (lần chạy phải là push / chạy tay trên main của chính kho,
   đã xong và thành công cả lượt, NGUON đúng commit lần chạy), hay --bo <thư mục đã tải>. Kiểm: đủ BO_THO, SHA256SUMS khớp từng tệp, mã cây rust/ khớp --ban.
2. Ký (VH-8, 29/11/2026): kê khai KE_KHAI (kiểu máy theo đầu PE của banin-tho.exe, số phát hành = giây Unix lúc ký, commit, sha256 từng
   tệp của bộ CI) + KE_KHAI.sig (Ed25519, hex) bằng khóa bí mật --khoa-ky (mặc định biến BANIN_KHOA_KY_THO, không có thì
   .secrets/khoa_ky_tho.pem — ngoài git, chỉ người chạy đọc được); thêm hai tệp vào SHA256SUMS. Khóa công khai của khóa đó phải có trong
   banin-tho.exe và banin-cai.exe của bộ (rust/crates/tho/khoa_ky.txt lúc CI dựng) — không thì dừng (máy thợ sẽ từ chối bộ).
3. Chép sang máy chủ, giải nén vào <TRUNG_TAM_GOI_MA>/ban_tho/<bản>/ (bản = 12 ký tự đầu sha256 của SHA256SUMS), máy chủ chạy lại
   `sha256sum -c`, rồi mới đổi HIEN_TAI sang bản này (trung_tam/ban_tho.py đọc). Giữ 3 bộ gần nhất.
Máy thợ bản Rust chạy nền (cai từ bộ — có SHA256SUMS trong thư mục cài) hỏi bản mới lúc rảnh, tải, kiểm chữ ký + kê khai + số phát hành
không lùi, kiểm sha256, thay nhị phân, chạy lại (rust/crates/tho/src/cap_nhat.rs, cap_nhat/ky.rs). Không đổi gì của bản mã máy chủ đang chạy.
--chi-in: chỉ in các lệnh ssh / scp / gh, không gọi máy chủ hay GitHub; kiểm bộ có sẵn (--bo) vẫn chạy."""

import argparse
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from trung_tam import ban_tho  # noqa: E402
from trung_tam.trien_khai import dua_len  # noqa: E402

# = bước "gói bộ máy thợ Windows" của .github/workflows/rust.yml (test_ban_tho.py kiểm); NGUON nằm trong SHA256SUMS
WORKER_BUNDLE = ('banin.exe', 'banin-tho.exe', 'banin-tho-nen.exe', 'banin-cai.exe', 'banin-ocr.exe', 'banin_loi.dll', 'NGUON')
WORKER_BUNDLE_NAME = 'banin-rust-windows-{}'
FOLDER = '/var/lib/banin/goi_ma'
PACKAGE = '/tmp/banin-ban-tho.tar.gz'
KEEP = 3
# chữ ký bộ (= rust/crates/tho/src/cap_nhat/ky.rs)
MANIFEST_NAME = 'KE_KHAI'
SIGNATURE_NAME = 'KE_KHAI.sig'
FIRST_LINE = 'banin-tho-ke-khai 1'
SIGNING_KEY_BOUNDARY = 'BANIN_KHOA_KY_THO'
DEFAULT_SIGNING_KEY = ROOT / '.secrets' / 'khoa_ky_tho.pem'
PUBLIC_KEY_FILE = 'rust/crates/tho/khoa_ky.txt'
PE_MACHINE_TYPE = {0x8664: 'x86_64', 0xaa64: 'aarch64', 0x14c: 'x86'}   # IMAGE_FILE_HEADER.Machine → std::env::consts::ARCH


def check_run_done(run, workflow=dua_len.WORKFLOW_RUST):
    """Như dua_len.kiem_lan_chay (push / chạy tay trên main của chính kho, đúng rust.yml), thêm: lượt chạy đã xong và CẢ lượt thành công
    — artifact của job Windows có thể đã tải lên trong một lượt mà job khác hỏng / bị hủy / còn chạy; không phát bộ đó cho máy thợ."""
    dua_len.check_run(run, workflow)
    if run.get('status') != 'completed' or run.get('conclusion') != 'success':
        page = 'chưa xong' if run.get('status') != 'completed' else f'kết luận {run.get("conclusion")}'
        raise dua_len.BrokenBundle(f'lần chạy CI {run.get("id")} {page} (cần success) — không phát bộ của nó; chạy lại rust.yml trên main')


def fingerprint(port):
    """Dấu vân tay khóa công khai (32 byte) = 16 ký tự hex đầu của sha256 (= ky::van_tay)."""
    return hashlib.sha256(port).hexdigest()[:16]


def public(key):
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _tight_permission(p):
    """Chỉ người đang chạy đọc / ghi được tệp khóa: POSIX 600; Windows bỏ quyền thừa kế, chỉ cấp tài khoản này (icacls) → được không."""
    if os.name != 'nt':
        os.chmod(p, 0o600)
        return True
    user = os.environ.get('USERNAME', '')
    r = subprocess.run(['icacls', str(p), '/inheritance:r', '/grant:r', f'{user}:F'], capture_output=True)
    return bool(user) and r.returncode == 0


# SID nhóm rộng trên Windows: Everyone, Users, Authenticated Users, Guests, Anonymous
SID_EMPTY = {'S-1-1-0', 'S-1-5-32-545', 'S-1-5-11', 'S-1-5-32-546', 'S-1-5-7'}


def empty_group_readable(p):
    """Windows: SID nhóm rộng (SID_RONG) có quyền Allow trên tệp `p` (PowerShell Get-Acl, đường dẫn qua biến môi trường) → tập SID;
    không phải Windows / không đọc được ACL → tập rỗng."""
    if os.name != 'nt':
        return set()
    command = ("$a = Get-Acl -LiteralPath $env:BANIN_TEP_KHOA_KY; foreach ($r in $a.Access) { if ($r.AccessControlType -eq 'Allow') "
            "{ try { $r.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } catch {} } }")
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', command], capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}, 'BANIN_TEP_KHOA_KY': str(p)},
                           timeout=60)    # bỏ PSModulePath: gọi từ PowerShell 7 thì đường mô-đun của nó làm powershell 5.1 không nạp được Get-Acl
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {d.strip() for d in r.stdout.splitlines()} & SID_EMPTY


def generate_key(p):
    """Sinh khóa ký Ed25519 vào tệp `p` (PEM PKCS#8, không ghi đè, quyền chặt) → khóa công khai 32 byte."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    p = Path(p)
    if p.exists():
        raise dua_len.BrokenBundle(f'{p} đã có — không ghi đè khóa ký (xoay khóa: sinh khóa mới vào tệp khác bằng --khoa-ky)')
    p.parent.mkdir(parents=True, exist_ok=True)
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
        f.write(pem)
    if not _tight_permission(p):
        print(f'Cảnh báo: chưa đặt được quyền chỉ-mình-đọc cho {p} — tự sửa quyền tệp (Windows: icacls)', file=sys.stderr)
    return public(k)


def read_signing_key(p):
    """Tệp PEM → khóa bí mật Ed25519; thiếu / sai dạng / (POSIX) người khác đọc được → BoHong."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    p = Path(p)
    if not p.is_file():
        raise dua_len.BrokenBundle(f'không thấy khóa ký {p} — sinh một lần bằng --sinh-khoa-ky (docs/may-chu-trung-tam.md mục 5n)')
    if os.name != 'nt' and p.stat().st_mode & 0o077:
        raise dua_len.BrokenBundle(f'khóa ký {p} để người khác đọc được — chmod 600 rồi chạy lại')
    try:
        k = serialization.load_pem_private_key(p.read_bytes(), password=None)
    except (ValueError, TypeError) as e:
        raise dua_len.BrokenBundle(f'{p} không đọc được thành khóa ký ({type(e).__name__})') from None
    if not isinstance(k, Ed25519PrivateKey):
        raise dua_len.BrokenBundle(f'{p} không phải khóa Ed25519')
    if empty_group_readable(p):
        print(f'Cảnh báo: khóa ký {p} để nhóm rộng (Everyone / Users / Authenticated Users) đọc được — chỉ để tài khoản này: '
              f'icacls "{p}" /inheritance:r /grant:r "%USERNAME%:F"', file=sys.stderr)
    return k


def machine_type(b):
    """Byte tệp PE → 'windows-<kiến trúc>' (= ky::kieu_may_nay của chính nhị phân đó); không phải PE / kiểu máy lạ → None."""
    if b[:2] != b'MZ' or len(b) < 0x40:
        return None
    pe = int.from_bytes(b[0x3c:0x40], 'little')
    if b[pe:pe + 4] != b'PE\0\0':
        return None
    m = PE_MACHINE_TYPE.get(int.from_bytes(b[pe + 4:pe + 6], 'little'))
    return f'windows-{m}' if m else None


def manifest(plan, type, emit, commit=''):
    """{tên: sha256} của SHA256SUMS bộ CI → byte KE_KHAI (dạng ở cap_nhat/ky.rs `doc_ke_khai`); commit không phải hex → bỏ trống."""
    if not re.fullmatch(r'(?:[0-9a-f]{2})*', commit):
        commit = ''
    row = [FIRST_LINE, f'kieu_may={type}', f'phat={int(emit)}', f'commit={commit}', *(f'tep={sha}  {name}' for name, sha in plan.items())]
    return ('\n'.join(row) + '\n').encode('ascii')


def sign_manifest(plan, key, type, emit, commit=''):
    """→ {KE_KHAI: byte, KE_KHAI.sig: chữ ký Ed25519 của nguyên văn KE_KHAI, 128 ký tự hex}."""
    b = manifest(plan, type, emit, commit)
    return {MANIFEST_NAME: b, SIGNATURE_NAME: key.sign(b).hex().encode('ascii')}


def sign_bundle(bo, target, key, plan, type, emit, commit=''):
    """Chép các tệp của bộ CI `bo` (đúng những tệp ghi trong SHA256SUMS) sang thư mục mới `dich`, thêm KE_KHAI + KE_KHAI.sig, ghi lại
    SHA256SUMS có thêm hai dòng đó → byte SHA256SUMS mới."""
    bo, target = Path(bo), Path(target)
    target.mkdir(parents=True)
    for name in plan:
        shutil.copyfile(bo / name, target / name)
    add = sign_manifest(plan, key, type, emit, commit)
    for name, b in add.items():
        (target / name).write_bytes(b)
    old = (bo / ban_tho.SUMS_NAME).read_bytes()
    new = (old if old.endswith(b'\n') else old + b'\n') + b''.join(f'{hashlib.sha256(b).hexdigest()}  {t}\n'.encode() for t, b in add.items())
    if ban_tho.read_plan(new) is None:
        raise dua_len.BrokenBundle(f'{ban_tho.SUMS_NAME} sau khi thêm chữ ký dạng lạ')
    (target / ban_tho.SUMS_NAME).write_bytes(new)
    return new


def server_command(ban):
    """Chuỗi lệnh chạy trên máy chủ (một lệnh ssh): giải nén vào thư mục tạm, kiểm lại sha256, đặt bộ, đổi HIEN_TAI, bỏ bộ cũ."""
    d = f'{FOLDER}/{ban_tho.BUNDLE_DIR}'
    new = f'{d}/{ban}.moi'
    return ' && '.join([
        'set -e',
        f'sudo install -d -o banin -g banin -m 755 {FOLDER} {d}',
        f'sudo rm -rf {new}', f'sudo install -d -m 755 {new}', f'sudo tar -xzf {PACKAGE} -C {new} --no-same-owner',
        f'(cd {new} && sha256sum -c --quiet {ban_tho.SUMS_NAME})',
        f'sudo chown -R banin:banin {new}', f'sudo rm -rf {d}/{ban}', f'sudo mv {new} {d}/{ban}',
        f"echo {ban} | sudo tee {d}/{ban_tho.CURRENT_NAME}.moi >/dev/null",
        f'sudo chown banin:banin {d}/{ban_tho.CURRENT_NAME}.moi', f'sudo mv {d}/{ban_tho.CURRENT_NAME}.moi {d}/{ban_tho.CURRENT_NAME}',
        f"ls -1dt {d}/{'[0-9a-f]' * 12} | grep -v '/{ban}$' | tail -n +{KEEP} | xargs -r sudo rm -rf",
        f'rm -f {PACKAGE}',
        "(sudo grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env && echo co_cau_hinh || echo chua_cau_hinh)",
    ])


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_tho.py',
                                description='Phát bộ nhị phân Rust Windows (CI dựng) để máy thợ tự cập nhật')
    p.add_argument('may', nargs='?', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', help='file khóa SSH riêng (ví dụ .secrets/oracle_vps) — cần khi phát')
    p.add_argument('--ban', default='HEAD', help='commit / nhánh có cây rust/ của bộ (mặc định HEAD)')
    p.add_argument('--bo', metavar='THƯ_MỤC', help='bộ đã tải sẵn (artifact banin-rust-windows-<…> của rust.yml); không có thì tải bằng gh')
    p.add_argument('--khoa-ky', metavar='TỆP',
                   help=f'khóa bí mật Ed25519 ký bộ (PEM; mặc định biến {SIGNING_KEY_BOUNDARY}, không có thì .secrets/khoa_ky_tho.pem) — ngoài git')
    p.add_argument('--sinh-khoa-ky', action='store_true',
                   help=f'sinh cặp khóa ký vào --khoa-ky (không ghi đè), in dòng khóa công khai để thêm vào {PUBLIC_KEY_FILE}, rồi thôi')
    p.add_argument('--van-tay-khoa-ky', action='store_true',
                   help='in khóa công khai + dấu vân tay của --khoa-ky (không bao giờ in khóa bí mật), rồi thôi')
    p.add_argument('--chi-in', action='store_true', help='chỉ in các bước ssh / scp / gh, không gọi máy chủ hay GitHub')
    a = p.parse_args(argv)
    path_sign = Path(a.khoa_ky or os.environ.get(SIGNING_KEY_BOUNDARY) or DEFAULT_SIGNING_KEY)
    if a.sinh_khoa_ky or a.van_tay_khoa_ky:
        try:
            port = generate_key(path_sign) if a.sinh_khoa_ky else public(read_signing_key(path_sign))
        except dua_len.BrokenBundle as e:
            return f'Dừng: {e}.'
        if a.sinh_khoa_ky:
            print(f'Đã sinh khóa ký vào {path_sign} (khóa BÍ MẬT — giữ ngoài git, sao một bản cất riêng ngoại tuyến).')
        print(f'Khóa công khai: {port.hex()}\nDấu vân tay:   {fingerprint(port)}')
        print(f'Dòng thêm vào {PUBLIC_KEY_FILE} (PR riêng, gộp rồi chờ rust.yml dựng lại bộ):')
        print(f'{port.hex()}  {fingerprint(port)} {time.strftime("%d/%m/%Y")}')
        return 0
    if not a.may or not a.khoa:
        p.error('phát bộ cần <người>@<máy> và --khoa (hay chỉ --sinh-khoa-ky / --van-tay-khoa-ky)')
    if a.bo and not Path(a.bo).is_dir():
        p.error(f'--bo: không thấy thư mục {a.bo}')

    def ngoai(command, **kw):
        if a.chi_in:
            print('  $ ' + shlex.join(command))
            return subprocess.CompletedProcess(command, 0, '', '')
        return dua_len.run(command, **kw)
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    tree = dua_len.run(['git', 'rev-parse', f'{a.ban}:rust'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as temp:
        try:
            key_sign = read_signing_key(path_sign)                     # trước khi tải bộ: thiếu khóa thì dừng sớm
            bo, sha_run = (Path(a.bo), None) if a.bo else (dua_len.download_bundle(tree, Path(temp) / 'bo', ngoai, WORKER_BUNDLE_NAME, check_run_done,
                                                                           workflow=dua_len.WORKFLOW_RUST)
                                                                       or (None, None))
            if bo is None:
                if a.chi_in:
                    ngoai(['scp', *ssh, '-q', '<bộ máy thợ tải về>', f'{a.may}:{PACKAGE}'])
                    ngoai(['ssh', *ssh, a.may, server_command('<bản>')])
                    return 0
                return 'Dừng: chưa có bộ máy thợ để phát (hoặc đưa --bo <thư mục đã tải>). Chưa đưa gì lên.'
            source = dua_len.check_bundle(bo, tree, WORKER_BUNDLE)
            if sha_run is not None and source.get('commit') != sha_run:
                raise dua_len.BrokenBundle(f'NGUON ghi commit {source.get("commit", "?")[:12]}, lần chạy CI dựng từ {sha_run[:12]}')
            plan_byte = (bo / ban_tho.SUMS_NAME).read_bytes()
            plan = ban_tho.read_plan(plan_byte)
            if not plan or sorted(plan) != sorted(WORKER_BUNDLE):
                raise dua_len.BrokenBundle(f'{ban_tho.SUMS_NAME} phải có đúng {", ".join(WORKER_BUNDLE)}, dòng `<sha256>  <tên>` xuống dòng LF')
            port = public(key_sign)
            for name in ('banin-tho.exe', 'banin-cai.exe'):
                if port.hex().encode('ascii') not in (bo / name).read_bytes():
                    raise dua_len.BrokenBundle(f'{name} của bộ không nhúng khóa công khai {fingerprint(port)} của khóa ký ({PUBLIC_KEY_FILE} lúc dựng) — '
                                         'máy thợ sẽ từ chối bộ này; thêm dòng khóa (--van-tay-khoa-ky in ra), gộp, chờ rust.yml dựng lại')
            type = machine_type((bo / 'banin-tho.exe').read_bytes())
            if not type:
                raise dua_len.BrokenBundle('banin-tho.exe không phải nhị phân Windows (PE) kiểu máy biết được')
            plan_byte = sign_bundle(bo, Path(temp) / 'phat', key_sign, plan, type, int(time.time()), source.get('commit', ''))
        except dua_len.BrokenBundle as e:
            return f'Dừng: {e}. Chưa đưa gì lên.'
        ban = hashlib.sha256(plan_byte).hexdigest()[:12]
        package = Path(temp) / 'banin-ban-tho.tar.gz'
        dua_len.package_bundle(Path(temp) / 'phat', package)
        print(f'Bộ máy thợ {ban}: commit {source.get("commit", "?")[:12]}, cây rust/ {tree[:12]}, {type}, ký bằng khóa {fingerprint(port)}, '
              f'{package.stat().st_size / 1e6:.1f} MB → {a.may}')
        ngoai(['scp', *ssh, '-q', str(package), f'{a.may}:{PACKAGE}'])
    tra = ngoai(['ssh', *ssh, a.may, server_command(ban)], capture_output=True, text=True, encoding='utf-8').stdout
    if a.chi_in:
        return 0
    if 'co_cau_hinh' not in tra:
        return (f'Dừng: đã đặt bộ {ban} vào {FOLDER}/{ban_tho.BUNDLE_DIR} nhưng máy chủ chưa đặt TRUNG_TAM_GOI_MA — chạy dua_len.py kèm '
                '--cai-dat <tên miền> một lần.')
    print(f'Máy chủ đang phát bộ máy thợ {ban} — máy thợ chạy nền tự cập nhật lần rảnh kế tiếp (tối đa 10 phút)')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
