"""So bản Python và bản Rust của ba script máy quản trị (trung_tam/trien_khai/dua_len.py, phat_hanh_app.py, phat_hanh_android.py ↔
`banin dua-len`, `banin phat-hanh-app`, `banin phat-hanh-android` — rust/README.md mục Đưa bản lên, phát hành app).

Không chạm máy chủ thật hay GitHub: ssh / scp / gh / npm / gradlew là chương trình giả `lenh_gia` (ví dụ của crate banin) đặt đầu PATH,
ghi lại từng dòng lệnh (đối số, thư mục, biến khóa ký) và chép tệp scp vào một thư mục giả làm đĩa máy chủ. Mỗi kịch bản chạy hai bản
trên cùng một kho git giả (bản chép của các script + file mẫu), so: mã thoát, dòng in (stdout, stderr), chuỗi lệnh gửi đi, tệp chép lên
máy chủ (gói mã trùng byte, bộ Rust trùng byte sau khi giải nén gzip, ban.json trùng trừ giờ `luc`). Khóa ký là chữ thử tạo trong tmp_path.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/release/banin) và lenh_gia
(`cargo build --release -p banin --example lenh_gia`, hay BANIN_LENH_GIA); không có thì bỏ qua."""

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[2]
EXE = '.exe' if sys.platform == 'win32' else ''


def _tim(bien, ten, con=''):
    ung = [os.environ.get(bien)]
    ung += [Path(g) / k / con / f'{ten}{EXE}' for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g
            for k in ('release', 'debug')]
    return next((Path(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _tim('BANIN_LENH_RUST_TEP', 'banin')
GIA = _tim('BANIN_LENH_GIA', 'lenh_gia', 'examples')
pytestmark = pytest.mark.skipif(BANIN is None or GIA is None,
                                reason='chưa dựng banin / lenh_gia (cargo build --release -p banin --bin banin --example lenh_gia)')
CHEP = ['trung_tam/__init__.py', 'trung_tam/cau_hinh.py', 'trung_tam/trien_khai/dua_len.py', 'trung_tam/trien_khai/phat_hanh_app.py',
        'trung_tam/trien_khai/phat_hanh_android.py', 'scripts/lenh_rust.py']
CLIENT_ID = 'id-thu.apps.googleusercontent.com'
SCRIPT = {'dua-len': 'dua_len', 'phat-hanh-app': 'phat_hanh_app', 'phat-hanh-android': 'phat_hanh_android'}


def _git(goc, *cac):
    env = {**os.environ, 'GIT_AUTHOR_DATE': '2026-11-24T10:00:00+07:00', 'GIT_COMMITTER_DATE': '2026-11-24T10:00:00+07:00'}
    return subprocess.run(['git', '-c', 'user.name=thu', '-c', 'user.email=thu@thu', '-c', 'core.autocrlf=false', *cac], cwd=goc,
                          check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture
def kho(tmp_path):
    return _tao_kho(tmp_path / 'goc')


def _tao_kho(goc, mau='mẫu'):
    """Kho git giả: bản chép các script, phần mã dua_len gói, vỏ app, app Android (gradlew.bat gọi gradlew giả), google_client.json thử.
    Chương trình giả ở <cha của goc>/gia."""
    for t in CHEP:
        (goc / t).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(GOC / t, goc / t)
    for t, chu in {'data/templates/mau.txt': mau,'ui/web/dist/index.html': '<p>', 'ui/web/src/A.vue': 'x', 'ui/web/package.json': '{}',
                   'ui/core/a.py': 'a = 1\n', 'requirements.txt': 'x\n', 'requirements-cpu.txt': 'y\n', 'constraints.txt': 'x==1\n', 'rust/Cargo.toml': '[workspace]\n', 'rust/crates/csdl/migrations/0001_goc.sql': '-- goc\n',
                   'vo_app/src-tauri/Cargo.toml': '[package]\nname = "banin"\nversion = "0.3.1"\n\n[dependencies]\nversion = "9"\n',
                   'ba-nin-quet/App/Android/app/build.gradle.kts': 'android {\n  defaultConfig {\n    versionName = "0.4.2"\n  }\n}\n',
                   'ba-nin-quet/App/Android/gradlew.bat': '@"%LENH_GIA_GRADLEW%" %*\r\n', 'ba-nin-quet/App/Android/gradlew':
                   '#!/bin/sh\nexec "$LENH_GIA_GRADLEW" "$@"\n'}.items():
        (goc / t).parent.mkdir(parents=True, exist_ok=True)
        (goc / t).write_bytes(chu.encode())
    (goc / 'ba-nin-quet/App/Android/gradlew').chmod(0o755)
    _git(goc, 'init', '-q')
    _git(goc, 'add', '-A')
    _git(goc, 'commit', '-qm', 'thu')
    (goc / '.secrets').mkdir()
    (goc / '.secrets' / 'google_client.json').write_text(json.dumps({'installed': {'client_id': CLIENT_ID}}), encoding='utf-8')
    gia = goc.parent / 'gia'
    gia.mkdir(exist_ok=True)
    for ten in ('ssh', 'scp', 'gh', 'npm', 'gradlew'):
        shutil.copyfile(GIA, gia / f'{ten}{EXE}')
        (gia / f'{ten}{EXE}').chmod(0o755)
    return goc


def _bo(d, cay, commit='0123456789abcdef0123456789abcdef01234567'):
    """Bộ Rust giả dạng artifact arm64.yml (có thư mục con, tên dài không ASCII → bản ghi path của PAX)."""
    for t in ('banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so', 'ca/ca.py', 'ca/' + 'tên dài ổ' * 12 + '.txt'):
        (d / t).parent.mkdir(parents=True, exist_ok=True)
        (d / t).write_bytes(f'nhị phân {t} {commit[:4]}'.encode() * 50)
    (d / 'NGUON').write_text(f'commit={commit}\ncay_rust={cay}\nchay=42\n', encoding='utf-8')
    dong = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(d).as_posix()}'
            for p in sorted(d.rglob('*')) if p.is_file() and p.name not in ('SHA256SUMS', 'NGUON')]
    (d / 'SHA256SUMS').write_text('\n'.join(dong) + '\n', encoding='utf-8')
    return d


def _chuan(s, tam):
    s = s.replace('\r\n', '\n')
    s = re.sub(re.escape(str(tam)) + r'[\\/]tmp[a-z0-9_]{8}', '<TAM>', s)
    s = re.sub(re.escape(str(tam).replace('\\', '\\\\')) + r'(\\\\|/)tmp[a-z0-9_]{8}', '<TAM>', s)      # trong repr(list) của Python
    s = re.sub(r'Bản web: [0-9.]+ MB', 'Bản web: <cỡ> MB', s)
    return re.sub(r'Bộ Rust: [0-9.]+ MB', 'Bộ Rust: <cỡ> MB', s)       # gzip zlib-rs khác byte zlib của Python


def _cay(d):
    """{đường dẫn: byte} của thư mục máy chủ giả; tar.gz → tar đã giải nén, ban.json → bỏ giờ luc."""
    ra = {}
    for p in sorted(d.rglob('*')) if d.is_dir() else []:
        if p.is_file():
            b = p.read_bytes()
            if p.name in ('banin-rust.tar.gz', 'banin-dist.tar.gz'):
                b = gzip.decompress(b)
            if p.name == 'ban.json':
                b = re.sub(rb'"luc": "[^"]+"', b'"luc": "<gio>"', b)
            ra[p.relative_to(d).as_posix()] = b
    return ra


def chay(kho, lenh, *doi_so, ban='rust', env=None, cwd=None):
    """Chạy một bản (python / rust / boc: script Python có BANIN_LENH_RUST bật) → (mã, stdout, stderr, các lệnh giả, tệp máy chủ).
    env: biến thêm (giá trị None: bỏ biến đó); cwd: thư mục chạy (mặc định kho)."""
    rieng = kho.parent / f'chay_{ban}_{len(list(kho.parent.glob(f"chay_{ban}_*")))}'
    tam, dich = rieng / 'tam', rieng / 'dich'
    tam.mkdir(parents=True)
    so = rieng / 'so.jsonl'
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_', 'LENH_GIA_', 'TAURI_'))}
    e.update({'PATH': str(kho.parent / 'gia') + os.pathsep + os.environ.get('PATH', ''), 'TEMP': str(tam), 'TMP': str(tam),
              'TMPDIR': str(tam), 'LENH_GIA_SO': str(so), 'LENH_GIA_DICH': str(dich),
              'LENH_GIA_GRADLEW': str(kho.parent / 'gia' / f'gradlew{EXE}'), 'BANIN_GOC': str(kho)})
    e.update(env or {})
    e = {k: v for k, v in e.items() if v is not None}
    if ban == 'rust':
        lenh_ = [str(BANIN), lenh, *doi_so]
    else:
        lenh_ = [sys.executable, '-X', 'utf8', str(kho / 'trung_tam' / 'trien_khai' / f'{SCRIPT[lenh]}.py'), *doi_so]
        if ban == 'boc':
            e.update({'BANIN_LENH_RUST': lenh, 'BANIN_LENH_RUST_TEP': str(BANIN), 'BANIN_LENH_NHUONG': str(rieng / 'nhuong.txt')})
    r = subprocess.run(lenh_, cwd=cwd or kho, env=e, capture_output=True, timeout=120)
    goi = [json.loads(_chuan(d, tam)) for d in so.read_text(encoding='utf-8').splitlines()] if so.exists() else []
    nhuong = (rieng / 'nhuong.txt').read_text(encoding='utf-8') if (rieng / 'nhuong.txt').exists() else ''
    return {'ma': r.returncode, 'ra': _chuan(r.stdout.decode('utf-8'), tam), 'loi': _chuan(r.stderr.decode('utf-8'), tam), 'goi': goi,
            'may_chu': _cay(dich), 'crlf': b'\r\n' in r.stdout, 'nhuong': nhuong}


def so(kho, lenh, *doi_so, env=None, loi_cuoi=False, ban='rust', cwd=None):
    """Chạy hai bản cùng kịch bản, khẳng định trùng → kết quả bản Python. loi_cuoi: chỉ so dòng cuối stderr (traceback của Python).
    ban='boc': bản thứ hai là script Python có BANIN_LENH_RUST bật (lớp bọc thật, không đặt BANIN_GOC)."""
    py, rs = chay(kho, lenh, *doi_so, ban='python', env=env, cwd=cwd), chay(kho, lenh, *doi_so, ban=ban, env=env, cwd=cwd)
    if loi_cuoi:
        py['loi'], rs['loi'] = py['loi'].strip().splitlines()[-1:], rs['loi'].strip().splitlines()[-1:]
    for k in ('ma', 'ra', 'loi', 'goi', 'may_chu'):
        assert rs[k] == py[k], k
    return py


def _lenh(kq):
    return [(g['ten'], g['doi_so'][-1] if g['ten'] == 'ssh' else ' '.join(g['doi_so'])) for g in kq['goi']]


# ------------------------------------------------------------------------------------------------------------------ dua-len
def test_dua_len_mac_dinh_va_chi_in(kho):
    kq = so(kho, 'dua-len', 'ubuntu@may', '--khoa', 'k hoa')
    assert kq['ma'] == 0 and [t for t, _ in _lenh(kq)] == ['ssh', 'scp', 'ssh'] and 'cap_nhat.sh' in _lenh(kq)[-1][1]
    assert list(kq['may_chu']) == ['tmp/banin-ma.tar.gz']
    kq = so(kho, 'dua-len', 'ubuntu@may', '--khoa', 'k', '--chi-in', '--ban', 'HEAD')
    assert kq['goi'] == [] and "  $ ssh -i k -o BatchMode=yes ubuntu@may 'if command" in kq['ra']
    kq = so(kho, 'dua-len', 'ubuntu@may', '--khoa', 'k', '--dist', 'ui/web/dist')   # #1676: gói web riêng, tiền tố ui/web/dist/
    assert kq['ma'] == 0 and [t for t, _ in _lenh(kq)] == ['ssh', 'scp', 'scp', 'ssh']
    assert list(kq['may_chu']) == ['tmp/banin-dist.tar.gz', 'tmp/banin-ma.tar.gz'] and 'banin-dist.tar.gz' in _lenh(kq)[-1][1]


@pytest.mark.parametrize('them', [['--cai-dat', 'app.x,y.sslip.io'], ['--chi-van-hanh'], ['--cai-dat', ''], ['--bat-chap-viec']])
def test_dua_len_cac_che_do(kho, them):
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', *them)
    assert kq['ma'] == 0
    if them[0] == '--cai-dat' and them[1]:
        assert f"cai_dat.sh 'app.x,y.sslip.io' '{CLIENT_ID}'" in _lenh(kq)[-1][1] and _lenh(kq)[0][0] == 'scp'


def test_dua_len_rust_mot_nhi_phan(kho, tmp_path):
    f = tmp_path / 'banin-phu-phan-loai'
    f.write_bytes(b'\x7fELF thu')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust', str(f))
    assert kq['ma'] == 0 and hashlib.sha256(b'\x7fELF thu').hexdigest() in _lenh(kq)[-1][1]
    assert 'tmp/banin-phu-phan-loai' in kq['may_chu']


@pytest.mark.parametrize('dang_chay, them, ma', [(2, [], 1), (2, ['--bat-chap-viec'], 0), (255, [], 0)])
def test_dua_len_may_chu_con_viec(kho, dang_chay, them, ma):
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', *them, env={'LENH_GIA_DANG_CHAY': str(dang_chay)})
    assert kq['ma'] == ma


@pytest.mark.parametrize('loi, them', [('scp:banin-ma:1', []), ('ssh:cap_nhat.sh:7', []), ('', ['--ban', 'khong-co'])])
def test_dua_len_lenh_hong(kho, loi, them):
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', *them, env={'LENH_GIA_LOI': loi})
    assert kq['ma'] == 1 and kq['loi'].startswith('Dừng: lệnh ')


def test_dua_len_rust_ci_thu_muc(kho, tmp_path):
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    bo = _bo(tmp_path / 'bo', cay)
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', str(bo))
    assert kq['ma'] == 0 and 'sha256 khớp' in kq['ra'] and 'tmp/banin-rust.tar.gz' in kq['may_chu']
    tar = kq['may_chu']['tmp/banin-rust.tar.gz']
    assert b'path=ca/t' in tar and b'mtime=' in tar                     # tên dài không ASCII, giờ số thực: bản ghi PAX như tarfile
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', str(bo), '--chi-in')
    assert kq['goi'] == [] and 'Bộ Rust:' in kq['ra']
    # bộ hỏng: dừng trước khi đưa gì
    (bo / 'banin').write_bytes(b'khac')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', str(bo))
    assert kq['ma'] == 1 and 'lệch sha256' in kq['loi'] and [t for t, _ in _lenh(kq)] == ['ssh']
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', str(_bo(tmp_path / 'bo2', 'f' * 40)))
    assert kq['ma'] == 1 and 'không khớp' in kq['loi']


def _gh(tmp_path, cay, run=None, artifacts=None):
    ten = f'banin-rust-oracle-{cay[:12]}'
    ds = artifacts if artifacts is not None else [
        {'name': ten, 'expired': False, 'created_at': '2026-11-20T00:00:00Z',
         'workflow_run': {'id': 41, 'head_branch': 'main', 'repository_id': 1, 'head_repository_id': 1}},
        {'name': ten, 'expired': False, 'created_at': '2026-11-23T00:00:00Z',
         'workflow_run': {'id': '42', 'head_branch': 'main', 'repository_id': 1, 'head_repository_id': 1}},
        {'name': ten, 'expired': True, 'created_at': '2026-11-24T00:00:00Z', 'workflow_run': {'id': 43, 'head_branch': 'main'}},
        {'name': ten, 'expired': False, 'created_at': '2026-11-25T00:00:00Z',
         'workflow_run': {'id': 44, 'head_branch': 'main', 'repository_id': 1, 'head_repository_id': 9}}]
    run = run if run is not None else {'id': 42, 'event': 'push', 'head_branch': 'main', 'path': '.github/workflows/arm64.yml@refs/heads/main',
                                       'head_sha': '0123456789abcdef0123456789abcdef01234567', 'repository': {'id': 1},
                                       'head_repository': {'id': 1}}
    (tmp_path / 'ds.json').write_text(json.dumps({'total_count': len(ds), 'artifacts': ds}), encoding='utf-8')
    (tmp_path / 'chay.json').write_text(json.dumps(run), encoding='utf-8')
    if not (tmp_path / 'bo_gh').exists():
        _bo(tmp_path / 'bo_gh', cay)
    return {'LENH_GIA_GH_DS': str(tmp_path / 'ds.json'), 'LENH_GIA_GH_CHAY': str(tmp_path / 'chay.json'),
            'LENH_GIA_GH_BO': str(tmp_path / 'bo_gh')}


def test_dua_len_rust_ci_tai_bang_gh(kho, tmp_path):
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', env=_gh(tmp_path, cay))
    assert kq['ma'] == 0 and 'tmp/banin-rust.tar.gz' in kq['may_chu']
    assert [g['doi_so'][:3] for g in kq['goi'] if g['ten'] == 'gh'] == [['api', '-X', 'GET'], ['api', 'repos/{owner}/{repo}/actions/runs/42'],
                                                                         ['run', 'download', '42']]
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', '--chi-in', env=_gh(tmp_path, cay))
    assert kq['goi'] == [] and '<bộ Rust tải về>' in kq['ra'] and '(--chi-in)' in kq['ra']


def test_dua_len_rust_ci_repo_kho_khac(kho, tmp_path):
    """--rust-ci-repo (28/11/2026): gh api repos/OWNER/REPO/…, gh run download … -R OWNER/REPO — hai bản trùng từng đối số."""
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-repo', 'chu-phu/kho.ci', env=_gh(tmp_path, cay))
    assert kq['ma'] == 0 and 'tmp/banin-rust.tar.gz' in kq['may_chu']
    assert [g['doi_so'][:6] for g in kq['goi'] if g['ten'] == 'gh'] == [
        ['api', '-X', 'GET', 'repos/chu-phu/kho.ci/actions/artifacts', '-f', 'name=banin-rust-oracle-' + cay[:12]],
        ['api', 'repos/chu-phu/kho.ci/actions/runs/42'], ['run', 'download', '42', '-R', 'chu-phu/kho.ci', '-n']]
    for ds, loi in (([], ''), (None, 'gh:actions/artifacts:1')):
        kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-repo', 'chu-phu/kho.ci',
                env={**_gh(tmp_path, cay, artifacts=ds), 'LENH_GIA_LOI': loi})
        assert kq['ma'] == 0 and ('gh auth switch' in kq['ra'] if loi else '--ref main -R chu-phu/kho.ci,' in kq['ra'])
    # lần chạy của rust.yml (bộ máy thợ / bộ Oracle cũ) không nhận
    env = _gh(tmp_path, cay, run={'id': 42, 'event': 'push', 'head_branch': 'main', 'path': '.github/workflows/rust.yml',
                                  'repository': {'id': 1}, 'head_repository': {'id': 1}})
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-repo', 'chu-phu/kho.ci', env=env)
    assert kq['ma'] == 1 and 'arm64.yml' in kq['loi'] and kq['may_chu'] == {}


@pytest.mark.parametrize('kieu', ['khong_co', 'gh_hong', 'tai_hong', 'thieu_id', 'rong'])
def test_dua_len_rust_ci_khong_co_bo_van_dua_python(kho, tmp_path, kieu):
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    ds = {'khong_co': [], 'thieu_id': [{'expired': False, 'workflow_run': {'head_branch': 'main'}}]}.get(kieu)
    env = {**_gh(tmp_path, cay, artifacts=ds),
           'LENH_GIA_LOI': {'gh_hong': 'gh:actions/artifacts:1', 'tai_hong': 'gh:download:4'}.get(kieu, '')}
    if kieu == 'rong':
        (tmp_path / 'ds.json').write_text('', encoding='utf-8')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', env=env)
    assert kq['ma'] == 0 and 'tmp/banin-rust.tar.gz' not in kq['may_chu'] and kq['may_chu']


@pytest.mark.parametrize('sua', [{'event': 'pull_request'}, {'head_repository': {'id': 2}}, {'path': '.github/workflows/khac.yml'},
                                 {'head_sha': 'f' * 40}, {'repository': None}])
def test_dua_len_rust_ci_sai_nguon_goc(kho, tmp_path, sua):
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    env = _gh(tmp_path, cay)
    run = json.loads((tmp_path / 'chay.json').read_text(encoding='utf-8'))
    (tmp_path / 'chay.json').write_text(json.dumps({**run, **sua}), encoding='utf-8')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', env=env)
    assert kq['ma'] == 1 and kq['loi'].startswith('Dừng: ') and 'Chưa đưa gì lên.' in kq['loi'] and kq['may_chu'] == {}


@pytest.mark.parametrize('doi_so', [['u@m', '--kho', 'k'], ['u@m'], ['u@m', '--khoa', 'k', '--rust', 'khong-co'],
                                    ['u@m', '--khoa', 'k', '--rust-ci', 'khong-co'], ['u@m', '--khoa', 'k', '--chi-van-hanh', '--rust-ci'],
                                    ['-h'], ['u@m', '--khoa', 'k', '--rust-ci-repo', 'a/b'], ['u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-repo', 'a'],
                                    ['u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-repo=á/b'], ['u@m', '--khoa', 'k', '--rust-ci', '--rust-ci-r', 'a/b']])
def test_dua_len_tham_so_la_thi_nhuong(kho, doi_so):
    rs = chay(kho, 'dua-len', *doi_so)
    assert (rs['ma'], rs['ra'], rs['loi'], rs['goi']) == (75, '', '', [])
    boc, py = chay(kho, 'dua-len', *doi_so, ban='boc'), chay(kho, 'dua-len', *doi_so, ban='python')
    assert (boc['ma'], boc['ra'], boc['loi']) == (py['ma'], py['ra'], py['loi']) and boc['nhuong'].startswith('dua-len\t')


@pytest.mark.parametrize('doi_so', [['u@m', '--khoa', 'k', '--kenh', 'thu'], ['u@m', '--khoa', 'k', '--len-on-dinh'],
                                    ['u@m', '--khoa', 'k', '--kenh=thu'], ['u@m', '--khoa', 'k', '--khong-dung', '--kenh', 'on_dinh']])
def test_phat_hanh_app_co_kenh_thi_ban_rust_nhuong_python(kho, doi_so):
    """VH-7: bản Rust chưa biết --kenh / --len-on-dinh → không phát (mã 75, không in, không gọi ssh / scp) để khỏi phát nhầm kênh ổn định."""
    rs = chay(kho, 'phat-hanh-app', *doi_so)
    assert (rs['ma'], rs['ra'], rs['loi'], rs['goi'], rs['may_chu']) == (75, '', '', [], {})


def test_boc_chay_ban_rust_khi_bat(kho):
    """Script Python có BANIN_LENH_RUST bật: bản Rust chạy (stdout LF, không CRLF của print trên Windows), cùng kết quả, không nhường."""
    boc, py = chay(kho, 'dua-len', 'u@m', '--khoa', 'k', ban='boc'), chay(kho, 'dua-len', 'u@m', '--khoa', 'k', ban='python')
    assert (boc['ma'], boc['ra'], boc['goi'], boc['may_chu'], boc['nhuong']) == (py['ma'], py['ra'], py['goi'], py['may_chu'], '')
    if sys.platform == 'win32':
        assert py['crlf'] and not boc['crlf']


# ------------------------------------------------------------------------------------------------------------ phat-hanh-app
@pytest.fixture
def app(kho, tmp_path):
    khoa = tmp_path / 'khoa_thu.key'
    khoa.write_bytes('  khóa-thử-tạm\r\ndòng 2\n'.encode())     # khóa ký thử tạo tạm (không phải .secrets/cap_nhat_app.key)
    nsis = kho / 'vo_app/src-tauri/target/release/bundle/nsis'
    nsis.mkdir(parents=True)
    (nsis / 'BaNin_0.3.1_x64-setup.exe').write_bytes(b'MZ bo cai thu' * 100)
    (nsis / 'BaNin_0.3.1_x64-setup.exe.sig').write_text('\nchu-ky-thu==\n', encoding='utf-8')
    tra = tmp_path / 'tra.json'
    tra.write_text('{"version": "0.3.1", "url": "x"}', encoding='utf-8')
    return {'khoa': khoa, 'tra': tra, 'nsis': nsis}


def test_phat_hanh_app_dung_ky_chep_len(kho, app):
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khoa-ky', str(app['khoa']), '--ghi-chu', ' Sửa "lỗi" ',
            env={'LENH_GIA_CURL': str(app['tra'])})
    assert kq['ma'] == 0 and 'Máy chủ đang phát bản 0.3.1' in kq['ra']
    npm = [g for g in kq['goi'] if g['ten'] == 'npm']
    assert npm and npm[0]['khoa_ky'] == 'khóa-thử-tạm\ndòng 2' and npm[0]['mat_khau'] == ''
    assert npm[0]['doi_so'] == ['run', 'tauri', '--', 'build', '--config', 'src-tauri/tauri.phat-hanh.conf.json']
    assert sorted(kq['may_chu']) == ['tmp/banin-ban-app/BaNin_0.3.1_x64-setup.exe', 'tmp/banin-ban-app/ban.json']
    assert json.loads(kq['may_chu']['tmp/banin-ban-app/ban.json'])['chu_ky'] == 'chu-ky-thu=='


@pytest.mark.parametrize('tra, ma', [('{"version": "0.3.0"}', 1), ('không phải JSON', 1), ('[1]', 1), ('"0.3.1"', 1)])
def test_phat_hanh_app_may_chu_chua_phat(kho, app, tra, ma):
    app['tra'].write_text(tra, encoding='utf-8')
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khong-dung', env={'LENH_GIA_CURL': str(app['tra'])}, loi_cuoi=True)
    assert kq['ma'] == ma and not [g for g in kq['goi'] if g['ten'] == 'npm']


def test_phat_hanh_app_loi(kho, app, tmp_path):
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khoa-ky', str(tmp_path / 'khong_co.key'))
    assert kq['ma'] == 1 and 'không có khóa ký' in kq['loi'] and kq['goi'] == []
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khoa-ky', str(app['khoa']), env={'LENH_GIA_LOI': 'npm::1'})
    assert kq['ma'] == 1 and kq['loi'].startswith('Dừng: lệnh npm')
    (app['nsis'] / 'BaNin_0.3.1_x64-setup.exe.sig').unlink()
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khong-dung')
    assert kq['ma'] == 1 and 'chưa có bộ cài đã ký' in kq['loi']
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khong-dung', env={'LENH_GIA_LOI': 'ssh:rm -rf:255'})
    assert kq['ma'] == 1


# -------------------------------------------------------------------------------------------------------- phat-hanh-android
def _tra_apk(tmp_path, noi_dung, ban='0.4.2', **sua):
    tt = {'version': ban, 'sha256': hashlib.sha256(noi_dung).hexdigest(), 'size': len(noi_dung),
          'url': f'https://x/api/v1/ban-app/android-apk/BaNinQuet_{ban}.apk', **sua}
    (tmp_path / 'tra_apk.json').write_text(json.dumps(tt), encoding='utf-8')
    return str(tmp_path / 'tra_apk.json')


def test_phat_hanh_android_dung_va_apk_co_san(kho, tmp_path):
    kq = so(kho, 'phat-hanh-android', 'u@m', '--khoa', 'k', '--ghi-chu', 'Bản đầu',
            env={'LENH_GIA_APK': 'apk thu', 'LENH_GIA_CURL': _tra_apk(tmp_path, b'apk thu')})
    assert kq['ma'] == 0 and sorted(kq['may_chu']) == ['tmp/banin-ban-app/BaNinQuet_0.4.2.apk', 'tmp/banin-ban-app/ban.json']
    assert [g['ten'] for g in kq['goi']][:1] == ['gradlew']
    apk = tmp_path / 'co_san.apk'
    apk.write_bytes(b'apk co san')
    kq = so(kho, 'phat-hanh-android', 'u@m', '--khoa', 'k', '--apk', str(apk), env={'LENH_GIA_CURL': _tra_apk(tmp_path, b'apk co san')})
    assert kq['ma'] == 0 and 'gradlew' not in [g['ten'] for g in kq['goi']]


@pytest.mark.parametrize('kieu', ['lech_bam', 'cu', 'khong_dung_thieu', 'gradle_hong', 'khong_ra_apk', 'nhuong'])
def test_phat_hanh_android_loi(kho, tmp_path, kieu):
    env = {'LENH_GIA_APK': 'apk thu', 'LENH_GIA_CURL': _tra_apk(tmp_path, b'apk thu', **({'sha256': '0' * 64} if kieu == 'lech_bam' else {}))}
    them = []
    if kieu == 'cu':
        env['LENH_GIA_CURL'] = _tra_apk(tmp_path, b'apk thu', size=7.0, url='https://x/BaNinQuet_0.4.2.apk')   # 7.0 == 7: vẫn đúng
    if kieu == 'khong_dung_thieu':
        them = ['--khong-dung']
    if kieu == 'gradle_hong':
        env['LENH_GIA_LOI'] = 'gradlew::3'
    if kieu == 'khong_ra_apk':
        env.pop('LENH_GIA_APK')
    if kieu == 'nhuong':
        them = ['--khong-dung', '--apk', 'x']
        rs = chay(kho, 'phat-hanh-android', 'u@m', '--khoa', 'k', *them, env=env)
        assert (rs['ma'], rs['ra'], rs['goi']) == (75, '', [])
        return
    kq = so(kho, 'phat-hanh-android', 'u@m', '--khoa', 'k', *them, env=env)
    assert kq['ma'] == (0 if kieu == 'cu' else 1)


# ------------------------------------------------------------------------------------------------- kiểm chéo (24/11/2026)
def test_lop_boc_dung_goc_cua_script_khong_theo_thu_muc_chay(tmp_path):
    """Chạy script bằng đường dẫn tuyệt đối từ thư mục của MỘT KHO KHÁC (có data/templates, commit khác), không đặt BANIN_GOC: bản
    Python gói git archive của kho chứa script (GOC = Path(__file__)); lớp bọc phải đưa đúng kho đó cho bản Rust, không phải kho ở cwd."""
    kho = _tao_kho(tmp_path / 'goc')
    khac = _tao_kho(tmp_path / 'khac', mau='kho khác')
    for lenh, them in (('dua-len', ['--chi-in']), ('dua-len', [])):
        kq = so(kho, lenh, 'u@m', '--khoa', 'k', *them, ban='boc', cwd=khac, env={'BANIN_GOC': None})
        assert kq['ma'] == 0
    assert _git(kho, 'rev-parse', '--short', 'HEAD') in kq['goi'][-1]['doi_so'][-1]
    # phat-hanh-app: khóa ký mặc định .secrets/cap_nhat_app.key của kho chứa script
    (khac / '.secrets' / 'cap_nhat_app.key').write_text('khóa thử kho khác', encoding='utf-8')
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', ban='boc', cwd=khac, env={'BANIN_GOC': None})
    assert kq['ma'] == 1 and 'không có khóa ký' in kq['loi'] and str(kho) in kq['loi']


@pytest.fixture
def kho_dau(tmp_path):
    """Kho trong thư mục có dấu và khoảng trắng như thư mục dự án thật ("Bá Nin Land Documents"), là worktree
    (.claude/worktrees/<tên>): google_client.json và khóa ký chỉ có ở thư mục dự án chính."""
    chinh = tmp_path / 'Bá Nin Land Documents'
    goc = _tao_kho(chinh / '.claude' / 'worktrees' / 'kc dau')
    (chinh / '.secrets').mkdir(parents=True)
    (goc / '.secrets' / 'google_client.json').replace(chinh / '.secrets' / 'google_client.json')
    (chinh / '.secrets' / 'cap_nhat_app.key').write_bytes('khóa thử chính\n'.encode())
    return goc


def test_duong_dan_co_dau_khoang_trang(kho_dau, tmp_path):
    kho = kho_dau
    khoa = str(kho.parent / 'khóa ssh' / "oracle 'vps'")
    kq = so(kho, 'dua-len', 'u@m', '--khoa', khoa, '--cai-dat', "a.b, c'd")
    assert kq['ma'] == 0 and kq['goi'][0]['doi_so'][:2] == ['-i', khoa]
    assert f"cai_dat.sh 'a.b, c'd' '{CLIENT_ID}'" in kq['goi'][-1]['doi_so'][-1]       # client id của thư mục dự án chính
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    bo = _bo(kho.parent / 'bộ rust ci', cay)
    f = kho.parent / 'nhị phân' / 'banin-phu-phan-loai'
    f.parent.mkdir()
    f.write_bytes(b'\x7fELF')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', khoa, '--rust-ci', str(bo))
    assert kq['ma'] == 0 and 'tmp/banin-rust.tar.gz' in kq['may_chu']
    kq = so(kho, 'dua-len', 'u@m', '--khoa', khoa, '--rust', './' + os.path.relpath(f, kho).replace(os.sep, '/'), '--chi-in')
    assert kq['ma'] == 0 and 'banin-phu-phan-loai' in kq['ra']
    # phat-hanh-app: khóa ký mặc định của thư mục dự án chính; npm giả; phat-hanh-android: gradlew.bat trong đường dẫn có dấu
    nsis = kho / 'vo_app/src-tauri/target/release/bundle/nsis'
    nsis.mkdir(parents=True)
    (nsis / 'BaNin_0.3.1_x64-setup.exe').write_bytes(b'MZ')
    (nsis / 'BaNin_0.3.1_x64-setup.exe.sig').write_text('ky', encoding='utf-8')
    (tmp_path / 'tra.json').write_text('{"version": "0.3.1"}', encoding='utf-8')
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', khoa, '--ghi-chu', 'a "b" ' + chr(92), env={'LENH_GIA_CURL': str(tmp_path / 'tra.json')})
    assert kq['ma'] == 0 and [g['khoa_ky'] for g in kq['goi'] if g['ten'] == 'npm'] == ['khóa thử chính']
    kq = so(kho, 'phat-hanh-android', 'u@m', '--khoa', khoa,
            env={'LENH_GIA_APK': 'apk', 'LENH_GIA_CURL': _tra_apk(tmp_path, b'apk')})
    assert kq['ma'] == 0 and [g['ten'] for g in kq['goi']] == ['gradlew', 'ssh', 'scp', 'ssh']


@pytest.mark.parametrize('loi', ['scp:banin-rust:1', 'ssh:cap_nhat.sh:255', 'gh:download:1'])
def test_dua_len_rust_ci_lenh_hong_giua_chung(kho, tmp_path, loi):
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    kq = so(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', env={**_gh(tmp_path, cay), 'LENH_GIA_LOI': loi})
    assert kq['ma'] == (0 if loi.startswith('gh') else 1)


@pytest.mark.parametrize('loi', ['ssh:rm -rf:1', 'scp::1', 'ssh:curl:255'])
def test_phat_hanh_lenh_hong_giua_chung(kho, app, tmp_path, loi):
    kq = so(kho, 'phat-hanh-app', 'u@m', '--khoa', 'k', '--khong-dung', env={'LENH_GIA_LOI': loi, 'LENH_GIA_CURL': str(app['tra'])})
    assert kq['ma'] == 1 and kq['loi'].startswith('Dừng: lệnh ')
    kq = so(kho, 'phat-hanh-android', 'u@m', '--khoa', 'k', env={'LENH_GIA_LOI': loi, 'LENH_GIA_APK': 'a',
                                                                  'LENH_GIA_CURL': _tra_apk(tmp_path, b'a')})
    assert kq['ma'] == 1 and kq['loi'].startswith('Dừng: lệnh ')


def test_boc_nhuong_giua_luot_chay_lai_bang_python(kho, tmp_path):
    """Phản hồi gh không phải JSON: bản Rust đã hỏi dang-chay và gọi gh rồi mới nhường — lớp bọc chạy lại cả lượt bằng Python, kết
    quả (mã, stdout, tệp máy chủ) như chỉ chạy Python; stderr thêm một dòng báo nhường."""
    cay = _git(kho, 'rev-parse', 'HEAD:rust')
    env = _gh(tmp_path, cay)
    (tmp_path / 'ds.json').write_text('không phải JSON', encoding='utf-8')
    boc, py = (chay(kho, 'dua-len', 'u@m', '--khoa', 'k', '--rust-ci', ban=b, env=env) for b in ('boc', 'python'))
    assert (boc['ma'], boc['ra'], boc['may_chu']) == (py['ma'], py['ra'], py['may_chu']) and py['ma'] == 0
    assert boc['loi'].startswith('banin dua-len: dạng chưa chắc giữa lượt') and boc['nhuong'].startswith('dua-len\t')
    assert boc['goi'][:2] == py['goi'][:2] and boc['goi'][2:] == py['goi']
