"""Đưa một bản mã lên máy chủ trung tâm thật rồi chạy lại dịch vụ — chạy ở máy quản trị (docs/may-chu-trung-tam.md mục 9).

python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--cai-dat <tên miền>] [--chi-van-hanh]
                                                                    [--bat-chap-viec] [--rust <banin-phu-phan-loai>]

Đóng gói đúng phần máy chủ cần từ một commit (`git archive`: trung_tam/, scripts/, ui/ (của ui/web chỉ dist/), data/templates, hai file thư viện)
— thay đổi chưa commit không đi theo — chép sang bằng scp, giải nén vào /opt/banin/moi rồi gọi cap_nhat.sh trên máy chủ.
--cai-dat: lần đầu (hay khi đổi tên miền) chạy thêm cai_dat.sh trước đó — nhiều tên miền thì phân cách dấu phẩy, tên đầu là tên chính
(16/11/2026: --cai-dat app.banin.id.vn,129-221-140-229.sslip.io). Máy chủ không cần quyền đọc kho GitHub.
Trước khi đổi bản: hỏi máy chủ `banin-van-hanh dang-chay` — còn việc đang làm trong hàng đợi thì dừng (--bat-chap-viec: vẫn đưa lên).
--chi-van-hanh: chỉ cài lại phần vận hành (cai_van_hanh.sh: sao lưu, tự kiểm…) từ commit đó, KHÔNG đổi bản mã đang chạy.
--rust: gửi kèm nhị phân Rust đã dựng cho máy chủ (Linux ARM64 — rust/README.md): cap_nhat.sh kiểm sha256, chạy thử (thu_rust.py) rồi mới đặt
vào /opt/banin/rust/; hỏng thì dừng khi chưa đổi gì. Không có cờ này thì máy chủ giữ nhị phân đang có."""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import cau_hinh  # noqa: E402

# ui/web: chỉ bản dựng dist/ (bản web /lam-viec/ — trung_tam/routers/web.py); bỏ mã nguồn Vue, test, tệp cấu hình dựng ở gốc ui/web
PHAN_MA = ['trung_tam', 'scripts', 'ui', ':(exclude,glob)ui/web/*', ':(exclude)ui/web/src', ':(exclude)ui/web/tests', ':(exclude)ui/web/public',
           'data/templates', 'requirements.txt', 'constraints.txt']
GOI = '/tmp/banin-ma.tar.gz'
MOI = '/opt/banin/moi'
RUST = 'banin-phu-phan-loai'


def chay(lenh, **kw):
    return subprocess.run(lenh, check=True, **kw)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dua_len.py', description='Đưa mã lên máy chủ trung tâm và chạy lại dịch vụ')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ban', default='HEAD', help='commit / nhánh đưa lên (mặc định HEAD)')
    p.add_argument('--cai-dat', metavar='TÊN_MIỀN', help='cài lần đầu: PostgreSQL, LibreOffice, Caddy (HTTPS ở tên miền này — nhiều tên thì '
                                                        'phân cách dấu phẩy, tên đầu là tên chính), người dùng, tường lửa')
    p.add_argument('--chi-van-hanh', action='store_true', help='chỉ cài lại phần vận hành (sao lưu, tự kiểm), không đổi bản mã đang chạy')
    p.add_argument('--bat-chap-viec', action='store_true', help='vẫn đổi bản khi máy chủ còn việc đang làm trong hàng đợi')
    p.add_argument('--rust', metavar='FILE', type=Path, help=f'nhị phân {RUST} dựng cho máy chủ (Linux ARM64) gửi kèm — rust/README.md')
    a = p.parse_args(argv)
    if a.rust and (a.chi_van_hanh or not a.rust.is_file()):
        p.error('--rust không đi cùng --chi-van-hanh' if a.chi_van_hanh else f'--rust: không thấy file {a.rust}')
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    if not a.chi_van_hanh and not a.cai_dat:
        # Việc đang làm sẽ bị cắt ngang và chỉ được nhận lại khi hết hạn thuê (mục 5e); app đang nghe sự kiện thì tự nối lại
        r = subprocess.run(['ssh', *ssh, a.may, 'if command -v banin-van-hanh >/dev/null; then sudo banin-van-hanh dang-chay; fi'])
        if r.returncode == 2 and not a.bat_chap_viec:
            sys.exit('Dừng: máy chủ còn việc đang làm — chờ xong, hoặc thêm --bat-chap-viec')
    ban = chay(['git', 'rev-parse', '--short', a.ban], cwd=GOC, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tam:
        goi = Path(tam) / 'banin-ma.tar.gz'
        chay(['git', 'archive', '--format=tar.gz', '-o', str(goi), a.ban, '--', *PHAN_MA], cwd=GOC)
        print(f'Bản {ban}: {goi.stat().st_size / 1e6:.1f} MB → {a.may}')
        chay(['scp', *ssh, '-q', str(goi), f'{a.may}:{GOI}'])
    if a.rust:
        chay(['scp', *ssh, '-q', str(a.rust), f'{a.may}:/tmp/{RUST}'])
    lenh = [f'sudo rm -rf {MOI}', f'sudo mkdir -p {MOI}', f'sudo tar -xzf {GOI} -C {MOI}', f'rm -f {GOI}']
    if a.rust:
        lenh += [f'sudo install -D -m 755 /tmp/{RUST} {MOI}/rust/{RUST}', f'rm -f /tmp/{RUST}']
    if a.cai_dat:
        lenh.append(f"sudo bash {MOI}/trung_tam/trien_khai/cai_dat.sh '{a.cai_dat}' '{','.join(cau_hinh.client_id_mac_dinh())}'")
    if a.chi_van_hanh:
        lenh += [f'sudo bash {MOI}/trung_tam/trien_khai/cai_van_hanh.sh', f'sudo rm -rf {MOI}']
    else:
        lenh.append(f'sudo bash {MOI}/trung_tam/trien_khai/cap_nhat.sh {ban}'
                    + (f' {hashlib.sha256(a.rust.read_bytes()).hexdigest()}' if a.rust else ''))
    chay(['ssh', *ssh, a.may, ' && '.join(lenh)])


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {e.cmd[0]} thoát mã {e.returncode}')
