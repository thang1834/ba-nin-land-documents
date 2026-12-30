"""Phát hành gói mã của thư mục Bá Nin để app cập nhật cả phần trang + bước xử lý — chạy ở máy quản trị (docs/app-windows.md mục 5e).

python trung_tam/trien_khai/phat_hanh_goi.py <người>@<máy> --khoa <khóa SSH> dist/BaNin_<ngày>_<commit>.zip [--ghi-chu "…"] [--khoa-ky <file>]
    [--loai <loại>]    phát gói này cho máy đang cài loại khác (vd gói mặc định cho máy còn BaNin_KhongOCR — 16/11/2026)

1. Tách gói của dong_goi/dong_goi.py làm hai tệp ZIP: mã (mọi thứ trừ python/, bin/) và python/ (trung_tam/goi_ma.py `tach_goi`); gói
   có nhị phân Rust (bin/, 24/11/2026) thêm tệp thứ ba rust_<…>.zip, mỗi nhị phân phải khớp bin/SHA256.txt.
2. Ký từng tệp bằng khóa riêng ký bản cập nhật app (.secrets/cap_nhat_app.key — cùng khóa với bộ cài app; app kiểm bằng khóa công khai
   của nó) qua `tauri signer sign` của vo_app (cần `cd vo_app && npm ci` một lần).
3. Chép các tệp ZIP + goi.json sang thư mục TRUNG_TAM_GOI_MA của máy chủ (/var/lib/banin/goi_ma/<loại>/), goi.json sau cùng, bỏ tệp cũ.
Mỗi loại gói (BaNin, BaNin_RaSoat, BaNin_DoiTen, BaNin_KhongOCR; gói chế độ kho Drive thêm _Drive) giữ một bản đang phát.

Bản Rust (24/11/2026, mặc định tắt): `banin phat-hanh-goi` cùng tham số, dòng in, mã thoát, lệnh ssh / scp / tauri signer — bật bằng
BANIN_LENH_RUST=phat-hanh-goi + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py); lệnh Rust nhường (mã 75, chưa in / chép gì) thì bản này chạy."""

import argparse
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
from trung_tam import goi_ma  # noqa: E402

TAURI_APP_DIR = PROJECT_ROOT / 'vo_app'
SERVER_PACKAGE_DIR = '/var/lib/banin/goi_ma'
SERVER_TEMP_DIR = '/tmp/banin-goi-ma'
SERVER_PORT = 8600


def run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def default_signing_key():
    """.secrets/cap_nhat_app.key của dự án; chạy từ worktree (.claude/worktrees/<tên>) thì lấy của thư mục dự án chính."""
    key_file = PROJECT_ROOT / '.secrets' / 'cap_nhat_app.key'
    if not key_file.is_file() and PROJECT_ROOT.parent.name == 'worktrees' and PROJECT_ROOT.parent.parent.name == '.claude':
        key_file = PROJECT_ROOT.parents[2] / '.secrets' / 'cap_nhat_app.key'
    return key_file


def sign_file(file_path, signing_key):
    """Ký một tệp bằng CLI của Tauri (cùng dạng chữ ký minisign mà trình cập nhật của app kiểm) → nội dung file .sig."""
    npx = shutil.which('npx')
    if not npx or not (TAURI_APP_DIR / 'node_modules' / '@tauri-apps' / 'cli').is_dir():
        sys.exit('Dừng: chưa có CLI Tauri của vo_app — chạy: cd vo_app ; npm ci')
    run([npx, 'tauri', 'signer', 'sign', '-f', str(signing_key), '-p', '', str(file_path)], cwd=TAURI_APP_DIR, capture_output=True)
    return Path(f'{file_path}.sig').read_text(encoding='utf-8').strip()


def part_of(manifest):
    """Các phần của gói (goi_ma.PHAN, thêm 'rust' khi gói có nhị phân Rust) theo thứ tự ký / chép."""
    return [*goi_ma.PART, *(['rust'] if 'rust' in manifest else [])]


def create_package_json(manifest, signatures, notes, released_at=None):
    """Nội dung goi.json máy chủ đọc (trung_tam/goi_ma.py `doc_goi`)."""
    payload = json.loads(json.dumps(manifest))
    for part in part_of(manifest):
        payload[part]['chu_ky'] = signatures[part]
    payload['ghi_chu'] = notes
    payload['luc'] = (released_at or datetime.now().astimezone()).isoformat(timespec='seconds')
    return payload


def run_rust(argv):
    """BANIN_LENH_RUST có phat-hanh-goi và có nhị phân: chạy `banin phat-hanh-goi <argv>` → mã thoát; None khi tắt, lệnh Rust nhường
    (scripts/lenh_rust.CODE_YIELD — tham số khác dạng đủ, gói ZIP bản Rust chưa chắc đọc trùng; chưa in / chép gì) hay nhị phân không chạy
    được (một dòng cảnh báo) → bản Python chạy."""
    spec = importlib.util.spec_from_file_location('lenh_rust', PROJECT_ROOT / 'scripts' / 'lenh_rust.py')
    rust_runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rust_runner)
    binary = rust_runner.second_part('phat-hanh-goi')
    if not binary:
        return None
    try:
        exit_code = subprocess.run([binary, 'phat-hanh-goi', *argv], env={**os.environ, 'BANIN_GOC': str(PROJECT_ROOT)}).returncode
    except OSError as error:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', binary, type(error).__name__)
        return None
    return None if exit_code == rust_runner.CODE_YIELD else exit_code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    exit_code = run_rust(argv)
    if exit_code is not None:
        return exit_code
    parser = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_goi.py',
                                description='Tách, ký và đưa gói mã của thư mục Bá Nin lên máy chủ trung tâm để app tự cập nhật')
    parser.add_argument('host', metavar='may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    parser.add_argument('package', metavar='goi', help='gói ZIP do dong_goi/dong_goi.py dựng (dist/BaNin_<ngày>_<commit>.zip)')
    parser.add_argument('--khoa', dest='key', metavar='KHOA', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    parser.add_argument('--ghi-chu', dest='notes', metavar='GHI_CHU', default='', help='một hai câu về bản này — hiện cho người dùng cạnh nút Cập nhật')
    parser.add_argument('--khoa-ky', dest='signing_key', metavar='KHOA_KY', help='khóa riêng ký bản cập nhật (mặc định .secrets/cap_nhat_app.key)')
    parser.add_argument('--loai', dest='package_type', metavar='KIND', help='phát gói này cho một loại khác loại của nó — máy đang cài loại đó (vd BaNin_KhongOCR, gói cũ) nhận gói '
                                  'này rồi từ đó theo loại của gói (16/11/2026: gói mặc định không kèm OCR thay cho BaNin_KhongOCR)')
    args = parser.parse_args(argv)
    if args.package_type and not goi_ma.KIND.fullmatch(args.package_type):
        sys.exit(f'Dừng: loại gói lạ {args.package_type!r} — dạng BaNin, BaNin_RaSoat, BaNin_DoiTen, BaNin_KhongOCR (+ _Drive)')
    signing_key = Path(args.signing_key) if args.signing_key else default_signing_key()
    if not signing_key.is_file():
        sys.exit(f'Dừng: không có khóa ký bản cập nhật ({signing_key}) — docs/app-windows.md mục 5d')
    ssh = ['-i', args.key, '-o', 'BatchMode=yes']
    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            manifest = goi_ma.split_package(args.package, temp_dir)
        except goi_ma.PackageError as error:
            sys.exit(f'Dừng: {error}')
        signatures = {part: sign_file(Path(temp_dir) / manifest[part]['tep'], signing_key) for part in part_of(manifest)}
        payload = create_package_json(manifest, signatures, args.notes.strip())
        if args.package_type:
            payload['loai'] = args.package_type
        package_type, server_target_dir = payload['loai'], f"{SERVER_PACKAGE_DIR}/{payload['loai']}"
        file_names = [payload[part]['tep'] for part in part_of(payload)]
        (Path(temp_dir) / goi_ma.NAME_PACKAGE_JSON).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding='utf-8')
        rust_size_text = f", rust {payload['rust']['co'] / 1e6:.1f} MB" if 'rust' in payload else ''
        print(f"Gói {package_type} ({payload['ma_nguon']}): mã {payload['ma']['co'] / 1e6:.1f} MB, python {payload['python']['co'] / 1e6:.1f} MB{rust_size_text} → {args.host}")
        run(['ssh', *ssh, args.host, f'rm -rf {SERVER_TEMP_DIR} && mkdir -p {SERVER_TEMP_DIR}'])
        run(['scp', *ssh, '-q', *(str(Path(temp_dir) / file_name) for file_name in [*file_names, goi_ma.NAME_PACKAGE_JSON]), f'{args.host}:{SERVER_TEMP_DIR}/'])
    # các tệp ZIP vào trước, goi.json sau cùng (máy chủ chỉ phát khi đủ tệp goi.json ghi); rồi mới bỏ tệp cũ
    install_prefix = f'sudo install -o banin -g banin -m 644 {SERVER_TEMP_DIR}'
    keep_filter = ' '.join(f"! -name '{file_name}'" for file_name in [*file_names, goi_ma.NAME_PACKAGE_JSON])
    commands = [f'sudo install -d -o banin -g banin -m 755 {SERVER_PACKAGE_DIR} {server_target_dir}',
                *(f"{install_prefix}/'{file_name}' {server_target_dir}/" for file_name in file_names),
            f'{install_prefix}/{goi_ma.NAME_PACKAGE_JSON} {server_target_dir}/',
            f'sudo find {server_target_dir} -type f {keep_filter} -delete', f'rm -rf {SERVER_TEMP_DIR}',
            "sudo grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env && echo co_cau_hinh || echo chua_cau_hinh",
            f"curl -s -o /dev/null -w '%{{http_code}}' http://127.0.0.1:{SERVER_PORT}/api/v1/goi-ma/{package_type}"]
    response_text = run(['ssh', *ssh, args.host, ' ; '.join(commands)], capture_output=True, text=True, encoding='utf-8').stdout
    # tuyến gói mã cần đăng nhập: 401 = máy chủ có tuyến; 404 = bản mã trên máy chủ chưa có tuyến này
    if 'co_cau_hinh' not in response_text or not response_text.rstrip().endswith('401'):
        sys.exit(f'Dừng: đã chép gói {package_type} lên nhưng máy chủ chưa phát nó — chạy dua_len.py kèm --cai-dat <tên miền> một lần '
                 f'(đặt TRUNG_TAM_GOI_MA) và đưa bản mã có tuyến /api/v1/goi-ma lên. Máy chủ trả: {response_text.strip()[-200:]}')
    print(f'Máy chủ đang phát gói {package_type} — app sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        sys.exit(f'Dừng: lệnh {Path(str(error.cmd[0])).name} thoát mã {error.returncode}')
