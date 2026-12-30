"""Đưa một bản mã lên máy chủ trung tâm thật rồi chạy lại dịch vụ — chạy ở máy quản trị (docs/may-chu-trung-tam.md mục 9).

python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--cai-dat <tên miền>] [--chi-van-hanh]
                                                                    [--bat-chap-viec] [--rust-ci [THƯ_MỤC] | --rust <banin-phu-phan-loai>]
                                                                    [--rust-ci-repo OWNER/REPO] [--dist THƯ_MỤC] [--chi-in]

Đóng gói đúng phần máy chủ cần từ một commit (`git archive`: trung_tam/, scripts/, ui/ (trừ mã nguồn ui/web), data/templates, hai file thư viện,
rust/crates/csdl/migrations/ (file migration sqlx — cap_nhat.sh đếm làm số kỳ vọng cho kiểm khói))
— thay đổi chưa commit không đi theo — chép sang bằng scp, giải nén vào /opt/banin/moi rồi gọi cap_nhat.sh trên máy chủ.
--cai-dat: lần đầu (hay khi đổi tên miền) chạy thêm cai_dat.sh trước đó — nhiều tên miền thì phân cách dấu phẩy, tên đầu là tên chính
(16/11/2026: --cai-dat app.banin.id.vn,129-221-140-229.sslip.io). Máy chủ không cần quyền đọc kho GitHub.
Trước khi đổi bản: hỏi máy chủ `banin-van-hanh dang-chay` — còn việc đang làm trong hàng đợi thì dừng (--bat-chap-viec: vẫn đưa lên).
Kết quả đọc ở dòng `cap_nhat: …` cuối cùng máy chủ in (cap_nhat.sh kiểm khói bản mới, không đạt thì tự lùi): `bản <mới> đang chạy`;
`ĐÃ TỰ LÙI — bản <cũ> đang chạy lại` (script này in tiếp `Dừng: lệnh ssh thoát mã 41`); `HỎNG, KHÔNG LÙI ĐƯỢC` (mã 42 — máy chủ đang
không phục vụ đủ, docs/quan-tri-may-chu.md mục 6). Không lên được thì script này thoát mã khác 0. Mất kết nối giữa chừng (ssh thoát
mã 255): cap_nhat.sh trên máy chủ vẫn chạy tới cùng, kết quả ở dòng cuối của /var/log/banin-cap-nhat.log; chạy lại script này khi
lượt đó chưa xong thì cap_nhat.sh thoát mã 43 (đang có một lượt khác chạy), không đổi gì.
--chi-van-hanh: chỉ cài lại phần vận hành (cai_van_hanh.sh: sao lưu, tự kiểm…) từ commit đó, KHÔNG đổi bản mã đang chạy.
--rust-ci: gửi kèm cả bộ Rust cho máy chủ (banin, banin-may-chu, banin-phu-phan-loai, libbanin_loi.so — Linux ARM64) mà CI dựng từ đúng
cây rust/ của bản đưa lên (.github/workflows/arm64.yml, artifact banin-rust-oracle-<12 ký tự mã cây>): tải bằng `gh` (hay lấy THƯ_MỤC đã tải
sẵn), kiểm nguồn gốc lần chạy (push / chạy tay trên main của chính kho đó, đúng arm64.yml, NGUON đúng commit lần chạy), sha256 và mã
cây rust/ khớp --ban. Chưa có bộ (CI chưa chạy / đã hết hạn) thì báo rồi vẫn đưa phần Python, máy chủ giữ bộ Rust
đang có. Trên máy chủ cap_nhat.sh cài vào /opt/banin/rust/<bản>/ sau khi chạy thử; mọi công tắc giữ nguyên (mặc định tắt) — bật / tắt:
`sudo banin-van-hanh rust bat|tat <phần>` (docs/quan-tri-may-chu.md mục 7).
--rust-ci-repo OWNER/REPO: tải bộ từ kho GitHub khác (bản sao của main chạy arm64.yml — docs/bao-tri.md mục 3b) thay kho của thư mục
này; gh dùng tài khoản đang chọn (gh auth switch) hay GH_TOKEN — tài khoản đó phải đọc được kho kia.
--rust: cách cũ, gửi kèm một nhị phân banin-phu-phan-loai đã dựng (các phần Rust khác mượn của bản đang có).
Bản web: `ui/web/dist` không còn trong kho (#1676) — workflow Dựng dist (dung-dist.yml) dựng từ main và giữ artifact
banin-dist-<12 ký tự mã cây ui/web/> 90 ngày; script tải đúng bản dựng theo mã cây ui/web/ của bản đưa lên bằng gh, kiểm nguồn gốc
lần chạy + sha256 rồi gửi kèm gói riêng giải nén vào /opt/banin/moi/ui/web/dist. Chưa có artifact thì DỪNG, không đưa bản thiếu giao
diện lên. --dist THƯ_MỤC: dùng thư mục dist đã dựng tay (chứa index.html) thay artifact. Bản cũ trước #1676 còn dist đã commit thì
git archive đã gói kèm như cũ, không tải artifact — lùi về bản cũ vẫn nguyên đường cũ. Tự lùi trên máy chủ (cap_nhat.sh) giữ nguyên:
bản cũ ở /opt/banin/cu kèm dist của nó.
--chi-in: chỉ in các bước (lệnh ssh / scp / gh), không gọi máy chủ hay GitHub; git archive và kiểm bộ Rust có sẵn vẫn chạy trên máy này.
Bản Rust `banin dua-len` cùng tham số (BANIN_LENH_RUST=dua-len + BANIN_LENH_RUST_TEP: main() gọi nó, mã 75 thì bản này chạy)."""

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import cau_hinh  # noqa: E402

# ui/web: bỏ mã nguồn Vue, test, tệp cấu hình dựng ở gốc ui/web; bản dựng dist/ không còn trong kho (#1676) — gửi kèm gói riêng
# từ artifact của dung-dist.yml (bản cũ còn dist đã commit thì git archive vẫn gói kèm: pathspec dưới không loại dist/)
PHAN_MA = ['trung_tam', 'scripts', 'ui', ':(exclude,glob)ui/web/*', ':(exclude)ui/web/src', ':(exclude)ui/web/tests', ':(exclude)ui/web/public',
           'data/templates', 'requirements.txt', 'requirements-cpu.txt', 'constraints.txt',
           'rust/crates/csdl/migrations']  # file migration sqlx: cap_nhat.sh đếm làm số kỳ vọng (sqlx-NNNN) cho kiểm khói
GOI = '/tmp/banin-ma.tar.gz'
GOI_RUST = '/tmp/banin-rust.tar.gz'
GOI_DIST = '/tmp/banin-dist.tar.gz'
MOI = '/opt/banin/moi'
RUST = 'banin-phu-phan-loai'
BO_RUST = ('banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so')     # = van_hanh.NHI_PHAN
TEN_BO = 'banin-rust-oracle-{}'                                                       # + 12 ký tự đầu mã cây rust/ — arm64.yml đặt
WORKFLOW_RUST = '.github/workflows/rust.yml'                                          # bộ máy thợ Windows (phat_hanh_tho.py)
WORKFLOW_ARM64 = '.github/workflows/arm64.yml'                                        # bộ Oracle (kho chính hay --rust-ci-repo)
TEN_DIST = 'banin-dist-{}'                                                            # + 12 ký tự đầu mã cây ui/web/ — dung-dist.yml đặt
WORKFLOW_DIST = '.github/workflows/dung-dist.yml'                                     # bản dựng giao diện (artifact, #1676)
KHO = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')                                  # --rust-ci-repo OWNER/REPO
NGOAI = ('ssh', 'scp', 'gh')                                                          # --chi-in: các lệnh này chỉ in


class BoHong(Exception):
    """Bộ Rust có mà không dùng được (lệch sha256, khác cây rust/) — dừng hẳn, không đưa gì."""


def chay(lenh, **kw):
    return subprocess.run(lenh, check=True, **kw)


def doc_nguon(tep):
    out = {}
    for dong in Path(tep).read_text(encoding='utf-8').splitlines():
        k, co, v = dong.partition('=')
        if co:
            out[k.strip()] = v.strip()
    return out


def kiem_bo(thu_muc, cay, can=BO_RUST, khoa_cay='cay_rust', nhan='bộ Rust', cay_ten='rust/'):
    """Kiểm bộ Rust trong folder (dạng artifact của rust.yml): đủ nhị phân `can` (mặc định bộ Oracle; bộ máy thợ Windows:
    phat_hanh_tho.BO_THO), SHA256SUMS khớp từng file, NGUON ghi cùng mã cây rust/ với bản đưa lên. → dict NGUON; hỏng → BoHong.
    Bản dựng giao diện (#1676) dùng lại với can=('dist/index.html',), khoa_cay='cay_web', nhan='bản web', cay_ten='ui/web/'."""
    d = Path(thu_muc)
    if not (d / 'NGUON').is_file() or not (d / 'SHA256SUMS').is_file():
        raise BoHong(f'{d} không phải {nhan} của CI (thiếu NGUON / SHA256SUMS)')
    nguon = doc_nguon(d / 'NGUON')
    if nguon.get(khoa_cay) != cay:
        raise BoHong(f'{nhan} dựng từ cây {cay_ten} {nguon.get(khoa_cay, "?")[:12]} (commit {nguon.get("commit", "?")[:12]}), '
                     f'bản đưa lên có cây {cay[:12]} — không khớp')
    co = set()
    for dong in (d / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        if not dong.strip():
            continue
        m = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', dong.strip())
        if not m or m.group(2).startswith('/') or '..' in m.group(2).split('/'):
            raise BoHong(f'dòng SHA256SUMS lạ: {dong[:80]}')
        p = d / m.group(2)
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != m.group(1):
            raise BoHong(f'{m.group(2)}: ' + ('thiếu' if not p.is_file() else 'lệch sha256'))
        co.add(m.group(2))
    thieu = [t for t in can if t not in co]
    if thieu:
        raise BoHong(f'{nhan} thiếu {", ".join(thieu)}')
    return nguon


def kiem_dist(thu_muc, cay):
    """Kiểm bản dựng giao diện trong folder (dạng artifact của dung-dist.yml: dist/ + NGUON + SHA256SUMS) theo mã cây ui/web/."""
    return kiem_bo(thu_muc, cay, can=('dist/index.html',), khoa_cay='cay_web', nhan='bản web', cay_ten='ui/web/')


def kiem_lan_chay(run, workflow=WORKFLOW_ARM64):
    """Nguồn gốc của bộ tải về: lần chạy phải là push / chạy tay trên main của chính kho có artifact, đúng `workflow` (bộ Oracle:
    arm64.yml; bộ máy thợ: rust.yml) — không nhận artifact của PR (kể cả PR từ fork có nhánh tên main, workflow do PR sửa). Sai → BoHong."""
    kho = (run.get('repository') or {}).get('id')
    cung_kho = kho is not None and (run.get('head_repository') or {}).get('id') == kho
    if not (cung_kho and run.get('event') in ('push', 'workflow_dispatch') and run.get('head_branch') == 'main'
            and str(run.get('path', '')).split('@')[0] == workflow):
        raise BoHong(f'lần chạy CI {run.get("id")} không phải push / chạy tay trên main của {workflow} trong kho này '
                     f'(event {run.get("event")}, nhánh {run.get("head_branch")}, {run.get("path")}) — không dùng bộ của nó')


def tai_bo(cay, dich, goi_ngoai, mau=TEN_BO, kiem=kiem_lan_chay, kho=None, workflow=WORKFLOW_ARM64,
           nhan='Rust', vat='bộ', cay_ten='rust/', goi_y='hoặc đưa --rust-ci <thư mục đã tải>'):
    """Tải artifact của `workflow` dựng từ cây rust/ này (lần chạy mới nhất trên main còn hạn; `mau`: tên artifact — bộ Oracle, hay
    phat_hanh_tho.TEN_BO_THO) vào dich bằng gh. `kho`: OWNER/REPO có artifact (None: kho của thư mục này). → (dich, head_sha của lần
    chạy), hoặc None + in lý do. Lần chạy không đúng nguồn gốc (`kiem(run, workflow)`: kiem_lan_chay; phat_hanh_tho đòi thêm lượt chạy
    đã xong và thành công) → BoHong."""
    ten = mau.format(cay[:12])
    api = f'repos/{kho}' if kho else 'repos/{owner}/{repo}'
    try:
        r = goi_ngoai(['gh', 'api', '-X', 'GET', f'{api}/actions/artifacts', '-f', f'name={ten}', '-f', 'per_page=30'],
                      cwd=GOC, capture_output=True, text=True, encoding='utf-8')
        if not r.stdout:                     # --chi-in
            print(f'{nhan}: (--chi-in) lần chạy thật tải {vat} {ten} của lần chạy CI mới nhất trên main, kiểm nguồn gốc lần chạy, sha256, '
                  f'cây {cay_ten} rồi gửi kèm')
            return None
        ds = [a for a in json.loads(r.stdout).get('artifacts', [])
              if not a.get('expired') and (a.get('workflow_run') or {}).get('head_branch') == 'main'
              and (a.get('workflow_run') or {}).get('head_repository_id') == (a.get('workflow_run') or {}).get('repository_id')]
        if not ds:
            print(f'{nhan}: chưa có {vat} {ten} trên GitHub (CI chưa dựng từ cây {cay_ten} này, hoặc đã hết hạn 90 ngày) — chạy lại: gh workflow run '
                  f'{Path(workflow).name} --ref main' + (f' -R {kho}' if kho else '') + f', {goi_y}')
            return None
        a = max(ds, key=lambda a: a.get('created_at', ''))
        id_chay = int(a['workflow_run']['id'])
        run = json.loads(goi_ngoai(['gh', 'api', f'{api}/actions/runs/{id_chay}'], cwd=GOC, capture_output=True,
                                   text=True, encoding='utf-8').stdout)
        kiem(run, workflow)
        goi_ngoai(['gh', 'run', 'download', str(id_chay), *(['-R', kho] if kho else []), '-n', ten, '-D', str(dich)], cwd=GOC)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError) as e:
        print(f'{nhan}: không tải được {vat} {ten} bằng gh ({type(e).__name__}: {e}) — cần gh đã đăng nhập (gh auth status)'
              + (f'; kho {kho}: gh auth switch sang tài khoản đọc được kho đó, hoặc đặt GH_TOKEN' if kho else ''))
        return None
    return Path(dich), run.get('head_sha')


def goi_bo(thu_muc, dich, tien_to=''):
    """tar.gz các file của bộ (đường dẫn tương đối sau `tien_to`, chủ root): máy chủ giải nén vào /opt/banin/moi/rust
    (bản web: tien_to='ui/web/dist/', giải nén vào /opt/banin/moi)."""
    d = Path(thu_muc)

    def lam_sach(ti):
        ti.uid = ti.gid = 0
        ti.uname = ti.gname = 'root'
        ti.mode = 0o755 if ti.isdir() else 0o644            # van_hanh.py rust cai đặt lại quyền chạy cho nhị phân
        return ti
    with tarfile.open(dich, 'w:gz') as tar:
        for p in sorted(d.rglob('*')):
            if p.is_file():
                tar.add(p, arcname=tien_to + p.relative_to(d).as_posix(), filter=lam_sach)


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
    ma = chay_rust('dua-len', argv)
    if ma is not None:
        sys.exit(ma)
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dua_len.py', description='Đưa mã lên máy chủ trung tâm và chạy lại dịch vụ')
    p.add_argument('may', help='<người>@<máy>, người đó sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--ban', default='HEAD', help='commit / nhánh đưa lên (mặc định HEAD)')
    p.add_argument('--cai-dat', metavar='TÊN_MIỀN', help='cài lần đầu: PostgreSQL, LibreOffice, Caddy (HTTPS ở tên miền này — nhiều tên thì '
                                                        'phân cách dấu phẩy, tên đầu là tên chính), người dùng, tường lửa')
    p.add_argument('--chi-van-hanh', action='store_true', help='chỉ cài lại phần vận hành (sao lưu, tự kiểm), không đổi bản mã đang chạy')
    p.add_argument('--bat-chap-viec', action='store_true', help='vẫn đổi bản khi máy chủ còn việc đang làm trong hàng đợi')
    rust = p.add_mutually_exclusive_group()
    rust.add_argument('--rust-ci', nargs='?', const='', metavar='THƯ_MỤC',
                      help='gửi kèm cả bộ Rust CI dựng từ cây rust/ của bản đưa lên (tải bằng gh, hoặc thư mục đã tải sẵn)')
    rust.add_argument('--rust', metavar='FILE', type=Path, help=f'cách cũ: một nhị phân {RUST} (Linux ARM64) gửi kèm — rust/README.md')
    p.add_argument('--rust-ci-repo', metavar='OWNER/REPO', help='--rust-ci tải bộ từ kho GitHub này (bản sao của main chạy arm64.yml) thay '
                                                                'kho của thư mục này; gh dùng tài khoản đang chọn hay GH_TOKEN')
    p.add_argument('--dist', metavar='THƯ_MỤC', type=Path,
                   help='thư mục dist giao diện đã dựng tay (chứa index.html) — thay artifact của dung-dist.yml')
    p.add_argument('--chi-in', action='store_true', help='chỉ in các bước ssh / scp / gh, không gọi máy chủ hay GitHub')
    a = p.parse_args(argv)
    if a.rust and (a.chi_van_hanh or not a.rust.is_file()):
        p.error('--rust không đi cùng --chi-van-hanh' if a.chi_van_hanh else f'--rust: không thấy file {a.rust}')
    if a.rust_ci is not None and a.chi_van_hanh:
        p.error('--rust-ci không đi cùng --chi-van-hanh')
    if a.rust_ci and not Path(a.rust_ci).is_dir():
        p.error(f'--rust-ci: không thấy thư mục {a.rust_ci}')
    if a.dist is not None and (a.chi_van_hanh or not (a.dist / 'index.html').is_file()):
        p.error('--dist không đi cùng --chi-van-hanh' if a.chi_van_hanh else f'--dist: không thấy index.html trong {a.dist}')
    if a.rust_ci_repo is not None and (a.rust_ci != '' or not KHO.fullmatch(a.rust_ci_repo)):
        p.error('--rust-ci-repo chỉ đi cùng --rust-ci không kèm thư mục' if a.rust_ci != '' else
                f'--rust-ci-repo: cần dạng OWNER/REPO, không phải {a.rust_ci_repo!r}')

    def ngoai(lenh, **kw):
        """ssh / scp / gh: --chi-in thì chỉ in."""
        if a.chi_in:
            print('  $ ' + shlex.join(lenh))
            return subprocess.CompletedProcess(lenh, 0, '', '')
        return chay(lenh, **kw)
    ssh = ['-i', a.khoa, '-o', 'BatchMode=yes']
    if not a.chi_van_hanh and not a.cai_dat:
        # Việc đang làm sẽ bị cắt ngang và chỉ được nhận lại khi hết hạn thuê (mục 5e); app đang nghe sự kiện thì tự nối lại
        hoi = ['ssh', *ssh, a.may, 'if command -v banin-van-hanh >/dev/null; then sudo banin-van-hanh dang-chay; fi']
        r = ngoai(hoi) if a.chi_in else subprocess.run(hoi)
        if r.returncode == 2 and not a.bat_chap_viec:
            sys.exit('Dừng: máy chủ còn việc đang làm — chờ xong, hoặc thêm --bat-chap-viec')
    ban = chay(['git', 'rev-parse', '--short', a.ban], cwd=GOC, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tam:
        bo = None
        if a.rust_ci is not None:
            cay = chay(['git', 'rev-parse', f'{a.ban}:rust'], cwd=GOC, capture_output=True, text=True).stdout.strip()
            try:
                bo, sha_chay = (Path(a.rust_ci), None) if a.rust_ci else (tai_bo(cay, Path(tam) / 'rust', ngoai, kho=a.rust_ci_repo)
                                                                                 or (None, None))
                if bo is not None:
                    nguon = kiem_bo(bo, cay)
                    if sha_chay is not None and nguon.get('commit') != sha_chay:
                        raise BoHong(f'NGUON ghi commit {nguon.get("commit", "?")[:12]}, lần chạy CI dựng từ {sha_chay[:12]}')
            except BoHong as e:
                sys.exit(f'Dừng: {e}. Chưa đưa gì lên.')
            if bo is not None:
                print(f'Rust: bộ dựng từ commit {nguon.get("commit", "?")[:12]} (lần chạy CI {nguon.get("chay", "?")}), cây rust/ {cay[:12]} '
                      f'trùng bản {ban}; sha256 khớp')
            elif not a.chi_in:
                print('Rust: KHÔNG gửi kèm bộ Rust — đưa phần Python như cũ, máy chủ giữ bộ Rust đang có')
        # Bản web (#1676): dist không còn trong kho — tải artifact dung-dist.yml đúng mã cây ui/web/ của bản đưa lên,
        # hoặc dùng --dist dựng tay. Bản cũ còn dist đã commit thì git archive đã gói kèm, không tải gì.
        # Chưa có bản dựng thì DỪNG trước khi gửi bất cứ thứ gì: đưa bản thiếu giao diện lên là trang /lam-viec/ chết
        # (kiểm khói cap_nhat.sh bắt được và tự lùi, nhưng tốn một lượt đổi bản oan).
        dist = None
        if not a.chi_van_hanh:
            da_commit = chay(['git', 'ls-tree', '--name-only', a.ban, '--', 'ui/web/dist/index.html'], cwd=GOC,
                             capture_output=True, text=True).stdout.strip()
            if a.dist is not None:
                dist = a.dist
                print(f'Bản web: dùng thư mục dist dựng tay {a.dist} (--dist) — không kiểm NGUON/sha256 của CI')
            elif da_commit:
                print(f'Bản web: dist đã commit trong bản {ban} (bản cũ trước #1676) — git archive gói kèm như cũ')
            else:
                cay_web = chay(['git', 'rev-parse', f'{a.ban}:ui/web'], cwd=GOC, capture_output=True, text=True).stdout.strip()
                try:
                    bo_web, sha_web = tai_bo(cay_web, Path(tam) / 'dist', ngoai, mau=TEN_DIST,
                                             kiem=lambda run, workflow=WORKFLOW_DIST: kiem_lan_chay(run, workflow),
                                             workflow=WORKFLOW_DIST, nhan='Bản web', vat='bản dựng', cay_ten='ui/web/',
                                             goi_y='hoặc dựng tay (cd ui/web && npm ci && npm run build) rồi thêm --dist ui/web/dist') or (None, None)
                    if bo_web is not None:
                        nguon_web = kiem_dist(bo_web, cay_web)
                        if sha_web is not None and nguon_web.get('commit') != sha_web:
                            raise BoHong(f'NGUON ghi commit {nguon_web.get("commit", "?")[:12]}, lần chạy CI dựng từ {sha_web[:12]}')
                        print(f'Bản web: bản dựng từ commit {nguon_web.get("commit", "?")[:12]} (lần chạy CI {nguon_web.get("chay", "?")}), '
                              f'cây ui/web/ {cay_web[:12]} trùng bản {ban}; sha256 khớp')
                        dist = bo_web / 'dist'
                except BoHong as e:
                    sys.exit(f'Dừng: {e}. Chưa đưa gì lên.')
                if dist is None and not a.chi_in:
                    sys.exit(f'Dừng: chưa có bản dựng giao diện cho bản {ban} — chưa đưa gì lên. Chạy workflow Dựng dist trên main '
                             'rồi thử lại, hoặc dựng tay (cd ui/web && npm ci && npm run build) rồi thêm --dist ui/web/dist.')
        goi = Path(tam) / 'banin-ma.tar.gz'
        chay(['git', 'archive', '--format=tar.gz', '-o', str(goi), a.ban, '--', *PHAN_MA], cwd=GOC)
        print(f'Bản {ban}: {goi.stat().st_size / 1e6:.1f} MB → {a.may}')
        ngoai(['scp', *ssh, '-q', str(goi), f'{a.may}:{GOI}'])
        if dist is not None:
            goi_dist = Path(tam) / 'banin-dist.tar.gz'
            goi_bo(dist, goi_dist, tien_to='ui/web/dist/')
            print(f'Bản web: {goi_dist.stat().st_size / 1e6:.1f} MB')
            ngoai(['scp', *ssh, '-q', str(goi_dist), f'{a.may}:{GOI_DIST}'])
        elif a.chi_in and not a.chi_van_hanh and not da_commit and a.dist is None:
            dist = '<bản web tải về>'
            ngoai(['scp', *ssh, '-q', dist, f'{a.may}:{GOI_DIST}'])
        if bo is not None:
            goi_rust = Path(tam) / 'banin-rust.tar.gz'
            goi_bo(bo, goi_rust)
            print(f'Bộ Rust: {goi_rust.stat().st_size / 1e6:.1f} MB')
            ngoai(['scp', *ssh, '-q', str(goi_rust), f'{a.may}:{GOI_RUST}'])
        elif a.chi_in and a.rust_ci == '':
            bo = '<bộ Rust tải về>'
            ngoai(['scp', *ssh, '-q', bo, f'{a.may}:{GOI_RUST}'])
    if a.rust:
        ngoai(['scp', *ssh, '-q', str(a.rust), f'{a.may}:/tmp/{RUST}'])
    lenh = [f'sudo rm -rf {MOI}', f'sudo mkdir -p {MOI}', f'sudo tar -xzf {GOI} -C {MOI}', f'rm -f {GOI}']
    if dist is not None:
        lenh += [f'sudo tar -xzf {GOI_DIST} -C {MOI}', f'rm -f {GOI_DIST}']
    if a.rust:
        lenh += [f'sudo install -D -m 755 /tmp/{RUST} {MOI}/rust/{RUST}', f'rm -f /tmp/{RUST}']
    if bo is not None:
        lenh += [f'sudo mkdir -p {MOI}/rust', f'sudo tar -xzf {GOI_RUST} -C {MOI}/rust', f'rm -f {GOI_RUST}']
    if a.cai_dat:
        lenh.append(f"sudo bash {MOI}/trung_tam/trien_khai/cai_dat.sh '{a.cai_dat}' '{','.join(cau_hinh.client_id_mac_dinh())}'")
    if a.chi_van_hanh:
        lenh += [f'sudo bash {MOI}/trung_tam/trien_khai/cai_van_hanh.sh', f'sudo rm -rf {MOI}']
    else:
        lenh.append(f'sudo bash {MOI}/trung_tam/trien_khai/cap_nhat.sh {ban}'
                    + (f' {hashlib.sha256(a.rust.read_bytes()).hexdigest()}' if a.rust else ''))
    ngoai(['ssh', *ssh, a.may, ' && '.join(lenh)])


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f'Dừng: lệnh {e.cmd[0]} thoát mã {e.returncode}')
