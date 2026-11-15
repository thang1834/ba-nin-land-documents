"""Đưa một bản mã lên máy chủ trung tâm thật rồi chạy lại dịch vụ — chạy ở máy quản trị (docs/may-chu-trung-tam.md mục 9).

python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--cai-dat <tên miền>]

Đóng gói đúng phần máy chủ cần từ một commit (`git archive`: trung_tam/, scripts/, ui/ trừ ui/web, data/templates, hai file thư viện)
— thay đổi chưa commit không đi theo — chép sang bằng scp, giải nén vào /opt/banin/moi rồi gọi cap_nhat.sh trên máy chủ.
--cai-dat: lần đầu (hay khi đổi tên miền) chạy thêm cai_dat.sh trước đó. Máy chủ không cần quyền đọc kho GitHub."""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import cau_hinh  # noqa: E402

PHAN_MA = ['trung_tam', 'scripts', 'ui', ':(exclude)ui/web', 'data/templates', 'requirements.txt', 'constraints.txt']
GOI = '/tmp/banin-ma.tar.gz'
MOI = '/opt/banin/moi'


def chay(lenh, **kw):
    return subprocess.run(lenh, check=True, **kw)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dua_len.py', description='Đưa mã lên máy chủ trung tâm và chạy lại dịch vụ')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ban', default='HEAD', help='commit / nhánh đưa lên (mặc định HEAD)')
    p.add_argument('--cai-dat', metavar='TÊN_MIỀN', help='cài lần đầu: PostgreSQL, LibreOffice, Caddy (HTTPS ở tên miền này), người dùng, tường lửa')
    a = p.parse_args(argv)
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    ban = chay(['git', 'rev-parse', '--short', a.ban], cwd=GOC, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tam:
        goi = Path(tam) / 'banin-ma.tar.gz'
        chay(['git', 'archive', '--format=tar.gz', '-o', str(goi), a.ban, '--', *PHAN_MA], cwd=GOC)
        print(f'Bản {ban}: {goi.stat().st_size / 1e6:.1f} MB → {a.may}')
        chay(['scp', *ssh, '-q', str(goi), f'{a.may}:{GOI}'])
    lenh = [f'sudo rm -rf {MOI}', f'sudo mkdir -p {MOI}', f'sudo tar -xzf {GOI} -C {MOI}', f'rm -f {GOI}']
    if a.cai_dat:
        lenh.append(f"sudo bash {MOI}/trung_tam/trien_khai/cai_dat.sh '{a.cai_dat}' '{','.join(cau_hinh.client_id_mac_dinh())}'")
    lenh.append(f'sudo bash {MOI}/trung_tam/trien_khai/cap_nhat.sh {ban}')
    chay(['ssh', *ssh, a.may, ' && '.join(lenh)])


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {e.cmd[0]} thoát mã {e.returncode}')
