"""Phát bộ nhị phân Rust Windows cho máy thợ tự cập nhật — chạy ở máy quản trị (docs/may-chu-trung-tam.md mục 5n, 28/11/2026).

python trung_tam/trien_khai/phat_hanh_tho.py <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--bo THƯ_MỤC] [--chi-in]

1. Lấy bộ Windows mà CI dựng từ đúng cây rust/ của --ban (.github/workflows/rust.yml, job máy chạy riêng, artifact
   banin-rust-windows-<12 ký tự mã cây>): tải bằng `gh` như dua_len.py --rust-ci (lần chạy phải là push / chạy tay trên main của chính kho,
   đã xong và thành công cả lượt, NGUON đúng commit lần chạy), hay --bo <thư mục đã tải>. Kiểm: đủ BO_THO, SHA256SUMS khớp từng tệp, mã cây rust/ khớp --ban.
2. Chép sang máy chủ, giải nén vào <TRUNG_TAM_GOI_MA>/ban_tho/<bản>/ (bản = 12 ký tự đầu sha256 của SHA256SUMS), máy chủ chạy lại
   `sha256sum -c`, rồi mới đổi HIEN_TAI sang bản này (trung_tam/ban_tho.py đọc). Giữ 3 bộ gần nhất.
Máy thợ bản Rust chạy nền (cai từ bộ — có SHA256SUMS trong thư mục cài) hỏi bản mới lúc rảnh, tải, kiểm sha256, thay nhị phân, chạy lại
(rust/crates/tho/src/cap_nhat.rs). Không đổi gì của bản mã máy chủ đang chạy.
--chi-in: chỉ in các lệnh ssh / scp / gh, không gọi máy chủ hay GitHub; kiểm bộ có sẵn (--bo) vẫn chạy."""

import argparse
import hashlib
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import ban_tho  # noqa: E402
from trung_tam.trien_khai import dua_len  # noqa: E402

# = bước "gói bộ máy thợ Windows" của .github/workflows/rust.yml (test_ban_tho.py kiểm); NGUON nằm trong SHA256SUMS
BO_THO = ('banin.exe', 'banin-tho.exe', 'banin-tho-nen.exe', 'banin-cai.exe', 'banin-ocr.exe', 'banin_loi.dll', 'NGUON')
TEN_BO_THO = 'banin-rust-windows-{}'
THU_MUC = '/var/lib/banin/goi_ma'
GOI = '/tmp/banin-ban-tho.tar.gz'
GIU = 3


def kiem_lan_chay_xong(run, workflow=dua_len.WORKFLOW_RUST):
    """Như dua_len.kiem_lan_chay (push / chạy tay trên main của chính kho, đúng rust.yml), thêm: lượt chạy đã xong và CẢ lượt thành công
    — artifact của job Windows có thể đã tải lên trong một lượt mà job khác hỏng / bị hủy / còn chạy; không phát bộ đó cho máy thợ."""
    dua_len.kiem_lan_chay(run, workflow)
    if run.get('status') != 'completed' or run.get('conclusion') != 'success':
        trang = 'chưa xong' if run.get('status') != 'completed' else f'kết luận {run.get("conclusion")}'
        raise dua_len.BoHong(f'lần chạy CI {run.get("id")} {trang} (cần success) — không phát bộ của nó; chạy lại rust.yml trên main')


def lenh_may_chu(ban):
    """Chuỗi lệnh chạy trên máy chủ (một lệnh ssh): giải nén vào thư mục tạm, kiểm lại sha256, đặt bộ, đổi HIEN_TAI, bỏ bộ cũ."""
    d = f'{THU_MUC}/{ban_tho.THU_MUC}'
    moi = f'{d}/{ban}.moi'
    return ' && '.join([
        'set -e',
        f'sudo install -d -o banin -g banin -m 755 {THU_MUC} {d}',
        f'sudo rm -rf {moi}', f'sudo install -d -m 755 {moi}', f'sudo tar -xzf {GOI} -C {moi} --no-same-owner',
        f'(cd {moi} && sha256sum -c --quiet {ban_tho.TEN_KE})',
        f'sudo chown -R banin:banin {moi}', f'sudo rm -rf {d}/{ban}', f'sudo mv {moi} {d}/{ban}',
        f"echo {ban} | sudo tee {d}/{ban_tho.TEN_HIEN_TAI}.moi >/dev/null",
        f'sudo chown banin:banin {d}/{ban_tho.TEN_HIEN_TAI}.moi', f'sudo mv {d}/{ban_tho.TEN_HIEN_TAI}.moi {d}/{ban_tho.TEN_HIEN_TAI}',
        f"ls -1dt {d}/{'[0-9a-f]' * 12} | grep -v '/{ban}$' | tail -n +{GIU} | xargs -r sudo rm -rf",
        f'rm -f {GOI}',
        "(sudo grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env && echo co_cau_hinh || echo chua_cau_hinh)",
    ])


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/phat_hanh_tho.py',
                                description='Phát bộ nhị phân Rust Windows (CI dựng) để máy thợ tự cập nhật')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ban', default='HEAD', help='commit / nhánh có cây rust/ của bộ (mặc định HEAD)')
    p.add_argument('--bo', metavar='THƯ_MỤC', help='bộ đã tải sẵn (artifact banin-rust-windows-<…> của rust.yml); không có thì tải bằng gh')
    p.add_argument('--chi-in', action='store_true', help='chỉ in các bước ssh / scp / gh, không gọi máy chủ hay GitHub')
    a = p.parse_args(argv)
    if a.bo and not Path(a.bo).is_dir():
        p.error(f'--bo: không thấy thư mục {a.bo}')

    def ngoai(lenh, **kw):
        if a.chi_in:
            print('  $ ' + shlex.join(lenh))
            return subprocess.CompletedProcess(lenh, 0, '', '')
        return dua_len.chay(lenh, **kw)
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    cay = dua_len.chay(['git', 'rev-parse', f'{a.ban}:rust'], cwd=GOC, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tam:
        try:
            bo, sha_chay = (Path(a.bo), None) if a.bo else (dua_len.tai_bo(cay, Path(tam) / 'bo', ngoai, TEN_BO_THO, kiem_lan_chay_xong,
                                                                           workflow=dua_len.WORKFLOW_RUST)
                                                                       or (None, None))
            if bo is None:
                if a.chi_in:
                    ngoai(['scp', *ssh, '-q', '<bộ máy thợ tải về>', f'{a.may}:{GOI}'])
                    ngoai(['ssh', *ssh, a.may, lenh_may_chu('<bản>')])
                    return 0
                return 'Dừng: chưa có bộ máy thợ để phát (hoặc đưa --bo <thư mục đã tải>). Chưa đưa gì lên.'
            nguon = dua_len.kiem_bo(bo, cay, BO_THO)
            if sha_chay is not None and nguon.get('commit') != sha_chay:
                raise dua_len.BoHong(f'NGUON ghi commit {nguon.get("commit", "?")[:12]}, lần chạy CI dựng từ {sha_chay[:12]}')
            ke_byte = (bo / ban_tho.TEN_KE).read_bytes()
            ke = ban_tho.doc_ke(ke_byte)
            if not ke or sorted(ke) != sorted(BO_THO):
                raise dua_len.BoHong(f'{ban_tho.TEN_KE} phải có đúng {", ".join(BO_THO)}, dòng `<sha256>  <tên>` xuống dòng LF')
        except dua_len.BoHong as e:
            return f'Dừng: {e}. Chưa đưa gì lên.'
        ban = hashlib.sha256(ke_byte).hexdigest()[:12]
        goi = Path(tam) / 'banin-ban-tho.tar.gz'
        dua_len.goi_bo(bo, goi)
        print(f'Bộ máy thợ {ban}: commit {nguon.get("commit", "?")[:12]}, cây rust/ {cay[:12]}, {goi.stat().st_size / 1e6:.1f} MB → {a.may}')
        ngoai(['scp', *ssh, '-q', str(goi), f'{a.may}:{GOI}'])
    tra = ngoai(['ssh', *ssh, a.may, lenh_may_chu(ban)], capture_output=True, text=True, encoding='utf-8').stdout
    if a.chi_in:
        return 0
    if 'co_cau_hinh' not in tra:
        return (f'Dừng: đã đặt bộ {ban} vào {THU_MUC}/{ban_tho.THU_MUC} nhưng máy chủ chưa đặt TRUNG_TAM_GOI_MA — chạy dua_len.py kèm '
                '--cai-dat <tên miền> một lần.')
    print(f'Máy chủ đang phát bộ máy thợ {ban} — máy thợ chạy nền tự cập nhật lần rảnh kế tiếp (tối đa 10 phút)')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {Path(str(e.cmd[0])).name} thoát mã {e.returncode}')
