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

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import goi_ma  # noqa: E402

VO_APP = GOC / 'vo_app'
THU_MUC = '/var/lib/banin/goi_ma'
TAM = '/tmp/banin-goi-ma'
CONG = 8600


def chay(lenh, **kw):
    return subprocess.run(lenh, check=True, **kw)


def khoa_ky_mac_dinh():
    """.secrets/cap_nhat_app.key của dự án; chạy từ worktree (.claude/worktrees/<tên>) thì lấy của thư mục dự án chính."""
    tep = GOC / '.secrets' / 'cap_nhat_app.key'
    if not tep.is_file() and GOC.parent.name == 'worktrees' and GOC.parent.parent.name == '.claude':
        tep = GOC.parents[2] / '.secrets' / 'cap_nhat_app.key'
    return tep


def ky(tep, khoa_ky):
    """Ký một tệp bằng CLI của Tauri (cùng dạng chữ ký minisign mà trình cập nhật của app kiểm) → nội dung file .sig."""
    npx = shutil.which('npx')
    if not npx or not (VO_APP / 'node_modules' / '@tauri-apps' / 'cli').is_dir():
        sys.exit('Dừng: chưa có CLI Tauri của vo_app — chạy: cd vo_app ; npm ci')
    chay([npx, 'tauri', 'signer', 'sign', '-f', str(khoa_ky), '-p', '', str(tep)], cwd=VO_APP, capture_output=True)
    return Path(f'{tep}.sig').read_text(encoding='utf-8').strip()


def phan_cua(mo_ta):
    """Các phần của gói (goi_ma.PHAN, thêm 'rust' khi gói có nhị phân Rust) theo thứ tự ký / chép."""
    return [*goi_ma.PHAN, *(['rust'] if 'rust' in mo_ta else [])]


def tao_goi_json(mo_ta, chu_ky, ghi_chu, luc=None):
    """Nội dung goi.json máy chủ đọc (trung_tam/goi_ma.py `doc_goi`)."""
    tt = json.loads(json.dumps(mo_ta))
    for phan in phan_cua(mo_ta):
        tt[phan]['chu_ky'] = chu_ky[phan]
    tt['ghi_chu'] = ghi_chu
    tt['luc'] = (luc or datetime.now().astimezone()).isoformat(timespec='seconds')
    return tt


def chay_rust(argv):
    """BANIN_LENH_RUST có phat-hanh-goi và có nhị phân: chạy `banin phat-hanh-goi <argv>` → mã thoát; None khi tắt, lệnh Rust nhường
    (scripts/lenh_rust.MA_NHUONG — tham số khác dạng đủ, gói ZIP bản Rust chưa chắc đọc trùng; chưa in / chép gì) hay nhị phân không chạy
    được (một dòng cảnh báo) → bản Python chạy."""
    spec = importlib.util.spec_from_file_location('lenh_rust', GOC / 'scripts' / 'lenh_rust.py')
    lenh_rust = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lenh_rust)
    tep = lenh_rust.nhi_phan('phat-hanh-goi')
    if not tep:
        return None
    try:
        ma = subprocess.run([tep, 'phat-hanh-goi', *argv], env={**os.environ, 'BANIN_GOC': str(GOC)}).returncode
    except OSError as e:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', tep, type(e).__name__)
        return None
    return None if ma == lenh_rust.MA_NHUONG else ma


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ma = chay_rust(argv)
    if ma is not None:
        return ma
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_goi.py',
                                description='Tách, ký và đưa gói mã của thư mục Bá Nin lên máy chủ trung tâm để app tự cập nhật')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('goi', help='gói ZIP do dong_goi/dong_goi.py dựng (dist/BaNin_<ngày>_<commit>.zip)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ghi-chu', default='', help='một hai câu về bản này — hiện cho người dùng cạnh nút Cập nhật')
    p.add_argument('--khoa-ky', help='khóa riêng ký bản cập nhật (mặc định .secrets/cap_nhat_app.key)')
    p.add_argument('--loai', help='phát gói này cho một loại khác loại của nó — máy đang cài loại đó (vd BaNin_KhongOCR, gói cũ) nhận gói '
                                  'này rồi từ đó theo loại của gói (16/11/2026: gói mặc định không kèm OCR thay cho BaNin_KhongOCR)')
    a = p.parse_args(argv)
    if a.loai and not goi_ma.LOAI.fullmatch(a.loai):
        sys.exit(f'Dừng: loại gói lạ {a.loai!r} — dạng BaNin, BaNin_RaSoat, BaNin_DoiTen, BaNin_KhongOCR (+ _Drive)')
    khoa_ky = Path(a.khoa_ky) if a.khoa_ky else khoa_ky_mac_dinh()
    if not khoa_ky.is_file():
        sys.exit(f'Dừng: không có khóa ký bản cập nhật ({khoa_ky}) — docs/app-windows.md mục 5d')
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    with tempfile.TemporaryDirectory() as tam:
        try:
            mo_ta = goi_ma.tach_goi(a.goi, tam)
        except goi_ma.LoiGoi as e:
            sys.exit(f'Dừng: {e}')
        chu_ky = {phan: ky(Path(tam) / mo_ta[phan]['tep'], khoa_ky) for phan in phan_cua(mo_ta)}
        tt = tao_goi_json(mo_ta, chu_ky, a.ghi_chu.strip())
        if a.loai:
            tt['loai'] = a.loai
        loai, dich = tt['loai'], f"{THU_MUC}/{tt['loai']}"
        tep = [tt[phan]['tep'] for phan in phan_cua(tt)]
        (Path(tam) / goi_ma.TEN_GOI_JSON).write_text(json.dumps(tt, ensure_ascii=False, indent=1), encoding='utf-8')
        rust = f", rust {tt['rust']['co'] / 1e6:.1f} MB" if 'rust' in tt else ''
        print(f"Gói {loai} ({tt['ma_nguon']}): mã {tt['ma']['co'] / 1e6:.1f} MB, python {tt['python']['co'] / 1e6:.1f} MB{rust} → {a.may}")
        chay(['ssh', *ssh, a.may, f'rm -rf {TAM} && mkdir -p {TAM}'])
        chay(['scp', *ssh, '-q', *(str(Path(tam) / t) for t in [*tep, goi_ma.TEN_GOI_JSON]), f'{a.may}:{TAM}/'])
    # các tệp ZIP vào trước, goi.json sau cùng (máy chủ chỉ phát khi đủ tệp goi.json ghi); rồi mới bỏ tệp cũ
    cai = f'sudo install -o banin -g banin -m 644 {TAM}'
    giu = ' '.join(f"! -name '{t}'" for t in [*tep, goi_ma.TEN_GOI_JSON])
    lenh = [f'sudo install -d -o banin -g banin -m 755 {THU_MUC} {dich}', *(f"{cai}/'{t}' {dich}/" for t in tep),
            f'{cai}/{goi_ma.TEN_GOI_JSON} {dich}/', f'sudo find {dich} -type f {giu} -delete', f'rm -rf {TAM}',
            "sudo grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env && echo co_cau_hinh || echo chua_cau_hinh",
            f"curl -s -o /dev/null -w '%{{http_code}}' http://127.0.0.1:{CONG}/api/v1/goi-ma/{loai}"]
    tra = chay(['ssh', *ssh, a.may, ' ; '.join(lenh)], capture_output=True, text=True, encoding='utf-8').stdout
    # tuyến gói mã cần đăng nhập: 401 = máy chủ có tuyến; 404 = bản mã trên máy chủ chưa có tuyến này
    if 'co_cau_hinh' not in tra or not tra.rstrip().endswith('401'):
        sys.exit(f'Dừng: đã chép gói {loai} lên nhưng máy chủ chưa phát nó — chạy dua_len.py kèm --cai-dat <tên miền> một lần '
                 f'(đặt TRUNG_TAM_GOI_MA) và đưa bản mã có tuyến /api/v1/goi-ma lên. Máy chủ trả: {tra.strip()[-200:]}')
    print(f'Máy chủ đang phát gói {loai} — app sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
