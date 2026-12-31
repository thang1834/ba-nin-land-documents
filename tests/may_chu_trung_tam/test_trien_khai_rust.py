"""Đưa phần Rust lên máy chủ thật, ở trạng thái tắt sẵn (trung_tam/trien_khai: dua_len.py --rust-ci / --chi-in, van_hanh.py rust …,
cap_nhat.sh, banin-cua.service, .github/workflows/arm64.yml). Không chạm máy thật: lệnh ssh / scp / gh / systemctl giả, thư mục máy chủ
dựng dưới tmp_path, đoạn bash chạy bằng bash của máy (Git Bash trên Windows) với chương trình giả. Liên kết mềm current / truoc: máy
không tạo được (Windows không quyền) thì thay bằng bảng giả cùng hành vi."""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

GOC = Path(__file__).resolve().parents[2]
TK = GOC / 'trung_tam' / 'trien_khai'
CAY = 'abc1234'                     # chay giả trả chuỗi này cho mọi `git rev-parse` (kể cả <bản>:rust)


def _nap(ten):
    spec = importlib.util.spec_from_file_location(f'{ten}_thu_rust', TK / f'{ten}.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _bo(d, cay=CAY, commit='0123456789abcdef0123456789abcdef01234567', tep=None):
    """Bộ Rust giả dạng artifact arm64.yml."""
    d.mkdir(parents=True, exist_ok=True)
    for t in tep or ('banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so'):
        (d / t).write_bytes(f'nhi phan {t} {commit[:4]}'.encode())
    (d / 'ca').mkdir(exist_ok=True)
    (d / 'ca' / 'ca.py').write_text('# ca\n', encoding='utf-8')
    (d / 'NGUON').write_text(f'commit={commit}\ncay_rust={cay}\nchay=42\n', encoding='utf-8')
    dong = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(d).as_posix()}'
            for p in sorted(d.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS']
    (d / 'SHA256SUMS').write_text('\n'.join(dong) + '\n', encoding='utf-8')
    return d


# ------------------------------------------------------------------------------------------------------------ dua_len.py
@pytest.fixture
def dl(monkeypatch):
    m = _nap('dua_len')
    lenh, tar = [], {}

    def chay(ds, **kw):
        lenh.append(list(ds))
        if ds[0] == 'git' and 'archive' in ds:
            Path(ds[ds.index('-o') + 1]).write_bytes(b'x')
        if ds[0] == 'scp' and ds[-2].endswith('banin-rust.tar.gz'):
            with tarfile.open(ds[-2]) as t:
                tar.update({ti.name: t.extractfile(ti).read() for ti in t.getmembers() if ti.isfile()})
        if ds[0] == 'gh' and m.gia_gh:
            return m.gia_gh(ds)
        return subprocess.CompletedProcess(ds, 0, 'abc1234\n', '')
    m.gia_gh = None
    monkeypatch.setattr(m, 'run', chay)
    m.lenh, m.tar = lenh, tar
    return m


CHUNG = ['ubuntu@may', '--khoa', 'k', '--cai-dat', 'a.vn']


def test_dua_len_rust_ci_thu_muc_co_san(dl, tmp_path, capsys):
    bo = _bo(tmp_path / 'bo')
    dl.main([*CHUNG, '--rust-ci', str(bo)])
    assert [c[-1] for c in dl.lenh if c[0] == 'scp'] == ['ubuntu@may:/tmp/banin-ma.tar.gz', 'ubuntu@may:/tmp/banin-rust.tar.gz']
    cuoi = dl.lenh[-1][-1]
    assert 'sudo mkdir -p /opt/banin/moi/rust && sudo tar -xzf /tmp/banin-rust.tar.gz -C /opt/banin/moi/rust' in cuoi
    assert cuoi.index('-C /opt/banin/moi/rust') < cuoi.index('cai_dat.sh') < cuoi.index('cap_nhat.sh')
    assert cuoi.endswith('cap_nhat.sh abc1234')                        # cả bộ: không có sha256 riêng
    assert set(dl.tar) == {'banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so', 'ca/ca.py', 'NGUON', 'SHA256SUMS'}
    assert dl.tar['banin'] == (bo / 'banin').read_bytes()
    assert 'cây rust/ abc1234' in capsys.readouterr().out
    assert not any(c[0] == 'gh' for c in dl.lenh)


@pytest.mark.parametrize('hong', ['cay', 'sha', 'thieu', 'duong'])
def test_dua_len_rust_ci_bo_hong_thi_dung_truoc_khi_gui(dl, tmp_path, hong):
    bo = _bo(tmp_path / 'bo', cay='khac' if hong == 'cay' else CAY)
    if hong == 'sha':
        (bo / 'banin').write_bytes(b'bi sua')
    elif hong == 'thieu':
        (bo / 'SHA256SUMS').write_text(''.join(d + '\n' for d in (bo / 'SHA256SUMS').read_text().splitlines() if 'may-chu' not in d))
    elif hong == 'duong':
        (bo / 'SHA256SUMS').write_text((bo / 'SHA256SUMS').read_text() + f'{"0" * 64}  ../ngoai\n')
    with pytest.raises(SystemExit, match='Dừng'):
        dl.main([*CHUNG, '--rust-ci', str(bo)])
    assert not any(c[0] in ('scp', 'ssh') for c in dl.lenh)


SHA_CHAY = '0123456789abcdef0123456789abcdef01234567'         # = commit mặc định của _bo
RUN_TOT = {'id': 4, 'event': 'push', 'head_branch': 'main', 'path': '.github/workflows/arm64.yml', 'head_sha': SHA_CHAY,
           'repository': {'id': 7}, 'head_repository': {'id': 7}}


def _gh_tai(ten, run, tai=None):
    """gh giả: danh sách artifact (một lần chạy hết hạn, một của nhánh khác, một của fork có nhánh tên main, hai lần chạy main), lần chạy
    run, tải → bộ giả."""
    def wr(i, nhanh, kho=7):
        return {'id': i, 'head_branch': nhanh, 'repository_id': 7, 'head_repository_id': kho}
    ds = {'artifacts': [
        {'name': ten, 'expired': True, 'created_at': '2026-11-23T09:00:00Z', 'workflow_run': wr(1, 'main')},
        {'name': ten, 'expired': False, 'created_at': '2026-11-23T10:00:00Z', 'workflow_run': wr(2, 'claude/x')},
        {'name': ten, 'expired': False, 'created_at': '2026-11-23T11:00:00Z', 'workflow_run': wr(5, 'main', kho=99)},
        {'name': ten, 'expired': False, 'created_at': '2026-11-22T10:00:00Z', 'workflow_run': wr(3, 'main')},
        {'name': ten, 'expired': False, 'created_at': '2026-11-23T08:00:00Z', 'workflow_run': wr(4, 'main')}]}

    def gh(ds_lenh):
        if ds_lenh[1] == 'api' and ds_lenh[-1].endswith('/actions/runs/4'):
            return subprocess.CompletedProcess(ds_lenh, 0, json.dumps(run), '')
        if ds_lenh[1] == 'api':
            assert f'name={ten}' in ds_lenh
            return subprocess.CompletedProcess(ds_lenh, 0, json.dumps(ds), '')
        assert ds_lenh[:3] == ['gh', 'run', 'download'] and ds_lenh[3] == '4' and ds_lenh[ds_lenh.index('-n') + 1] == ten
        (tai or _bo)(Path(ds_lenh[ds_lenh.index('-D') + 1]))
        return subprocess.CompletedProcess(ds_lenh, 0, '', '')
    return gh


def test_dua_len_rust_ci_tai_bang_gh_dung_lan_chay_main_moi_nhat(dl, tmp_path):
    dl.gia_gh = _gh_tai('banin-rust-oracle-abc1234', RUN_TOT)
    dl.main([*CHUNG, '--rust-ci'])
    assert 'banin-may-chu' in dl.tar and '-C /opt/banin/moi/rust' in dl.lenh[-1][-1]
    assert ['gh', 'api', 'repos/{owner}/{repo}/actions/runs/4'] in dl.lenh


@pytest.mark.parametrize('sua', [{'event': 'pull_request'}, {'head_branch': 'claude/x'}, {'head_repository': {'id': 99}},
                                 {'path': '.github/workflows/khac.yml'}, {'path': '.github/workflows/rust.yml'}, {'repository': None},
                                 'commit'])
def test_dua_len_rust_ci_khong_nhan_bo_sai_nguon_goc(dl, sua):
    """Artifact phải của lần chạy push / chạy tay trên main của chính kho, đúng arm64.yml (28/11/2026 — trước ở rust.yml), NGUON ghi đúng commit lần chạy đó (bản rà soát
    bảo mật 23/11/2026: PR từ fork có nhánh tên main, workflow do PR sửa, cũng tạo được artifact cùng tên)."""
    run = {**RUN_TOT, **(sua if isinstance(sua, dict) else {})}
    tai = (lambda d: _bo(d, commit='f' * 40)) if sua == 'commit' else None
    dl.gia_gh = _gh_tai('banin-rust-oracle-abc1234', run, tai)
    with pytest.raises(SystemExit, match='Dừng'):
        dl.main([*CHUNG, '--rust-ci'])
    assert not any(c[0] in ('scp', 'ssh') for c in dl.lenh)
    if sua != 'commit':
        assert not any(c[:3] == ['gh', 'run', 'download'] for c in dl.lenh)          # dừng trước khi tải


@pytest.mark.parametrize('kieu', ['khong_co', 'khong_gh'])
def test_dua_len_rust_ci_thieu_bo_van_dua_python(dl, capsys, kieu):
    def gh(ds_lenh):
        if kieu == 'khong_gh':
            raise FileNotFoundError('gh')
        return subprocess.CompletedProcess(ds_lenh, 0, '{"artifacts": []}', '')
    dl.gia_gh = gh
    dl.main([*CHUNG, '--rust-ci'])
    ra = capsys.readouterr().out
    assert 'KHÔNG gửi kèm bộ Rust' in ra and ('gh workflow run arm64.yml --ref main,' in ra if kieu == 'khong_co' else 'gh auth status' in ra)
    assert [c[-1] for c in dl.lenh if c[0] == 'scp'] == ['ubuntu@may:/tmp/banin-ma.tar.gz']
    assert 'banin-rust' not in dl.lenh[-1][-1] and dl.lenh[-1][-1].endswith('cap_nhat.sh abc1234')


KHO_PHU = 'chu-phu/kho.ci_1'


def test_dua_len_rust_ci_repo_tai_tu_kho_khac(dl, capsys):
    """--rust-ci-repo OWNER/REPO (28/11/2026, kho phụ chạy arm64.yml): mọi lệnh gh trỏ thẳng kho đó, vẫn kiểm nguồn gốc / cây rust/."""
    dl.gia_gh = _gh_tai('banin-rust-oracle-abc1234', RUN_TOT)
    dl.main([*CHUNG, '--rust-ci', '--rust-ci-repo', KHO_PHU])
    gh = [c for c in dl.lenh if c[0] == 'gh']
    assert gh[0][:5] == ['gh', 'api', '-X', 'GET', f'repos/{KHO_PHU}/actions/artifacts']
    assert gh[1] == ['gh', 'api', f'repos/{KHO_PHU}/actions/runs/4']
    assert gh[2][:6] == ['gh', 'run', 'download', '4', '-R', KHO_PHU]
    assert 'banin-may-chu' in dl.tar and '-C /opt/banin/moi/rust' in dl.lenh[-1][-1]
    # lần chạy của kho phụ cũng phải đúng arm64.yml trên main
    dl.lenh.clear()
    dl.gia_gh = _gh_tai('banin-rust-oracle-abc1234', {**RUN_TOT, 'event': 'pull_request'})
    with pytest.raises(SystemExit, match='Dừng'):
        dl.main([*CHUNG, '--rust-ci', '--rust-ci-repo', KHO_PHU])
    assert not any(c[0] in ('scp', 'ssh') for c in dl.lenh)


@pytest.mark.parametrize('kieu', ['khong_co', 'khong_gh'])
def test_dua_len_rust_ci_repo_thieu_bo_noi_kho(dl, capsys, kieu):
    def gh(ds_lenh):
        if kieu == 'khong_gh':
            raise FileNotFoundError('gh')
        return subprocess.CompletedProcess(ds_lenh, 0, '{"artifacts": []}', '')
    dl.gia_gh = gh
    dl.main([*CHUNG, '--rust-ci', '--rust-ci-repo', KHO_PHU])
    ra = capsys.readouterr().out
    assert 'KHÔNG gửi kèm bộ Rust' in ra
    assert (f'gh workflow run arm64.yml --ref main -R {KHO_PHU},' in ra if kieu == 'khong_co'
            else f'kho {KHO_PHU}: gh auth switch' in ra and 'GH_TOKEN' in ra)


@pytest.mark.parametrize('sai', [['--rust-ci-repo', KHO_PHU], ['--rust-ci', '--rust-ci-repo', 'khong-gach'],
                                 ['--rust-ci', '--rust-ci-repo', 'a/b/c'], ['--rust-ci', '--rust-ci-repo', 'á/b'],
                                 ['--rust-ci', '--rust-ci-repo='], 'thu_muc'])
def test_dua_len_rust_ci_repo_sai_thi_bao_loi(dl, tmp_path, capsys, sai):
    if sai == 'thu_muc':
        sai = ['--rust-ci', str(_bo(tmp_path / 'bo')), '--rust-ci-repo', KHO_PHU]
    with pytest.raises(SystemExit):
        dl.main([*CHUNG, *sai])
    assert '--rust-ci-repo' in capsys.readouterr().err and dl.lenh == []


def test_dua_len_chi_in_khong_goi_may_chu_hay_github(dl, capsys):
    dl.main(['ubuntu@may', '--khoa', 'k', '--rust-ci', '--chi-in'])
    assert {c[0] for c in dl.lenh} == {'git'}                          # chỉ git chạy thật; ssh / scp / gh chỉ in
    ra = capsys.readouterr().out
    for doan in ('$ ssh -i k -o BatchMode=yes ubuntu@may', 'banin-van-hanh dang-chay', '$ gh api', 'banin-rust-oracle-abc1234',
                 '$ scp', '/tmp/banin-rust.tar.gz', 'sudo tar -xzf /tmp/banin-rust.tar.gz -C /opt/banin/moi/rust', 'cap_nhat.sh abc1234'):
        assert doan in ra, doan


def test_dua_len_rust_ci_khong_di_cung_rust_hay_chi_van_hanh(dl, tmp_path, capsys):
    f = tmp_path / 'np'
    f.write_bytes(b'x')
    for sai in ([*CHUNG, '--rust-ci', '--rust', str(f)], [*CHUNG, '--rust-ci', '--chi-van-hanh'], [*CHUNG, '--rust-ci', str(tmp_path / 'khong')]):
        with pytest.raises(SystemExit):
            dl.main(sai)
    assert '--rust' in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------------------ van_hanh.py rust
def _co_lien_ket_mem(tmp_path):
    try:
        os.symlink('x', tmp_path / '.thu_lien_ket')
        return True
    except (OSError, NotImplementedError):
        return False


@pytest.fixture
def vh(tmp_path, monkeypatch):
    m = _nap('van_hanh')
    etc = tmp_path / 'etc'
    etc.mkdir()
    monkeypatch.setattr(m, 'RUST_ROOT', tmp_path / 'rust')
    monkeypatch.setattr(m, 'RUST_ENV_FILE', etc / 'rust.env')
    monkeypatch.setattr(m, 'TT_ENV_FILE', etc / 'trung_tam.env')
    monkeypatch.setattr(m, 'ROUTE_GATE_FILE', etc / 'cua_tuyen.txt')
    monkeypatch.setattr(m, 'CADDYFILE', etc / 'Caddyfile')
    if not _co_lien_ket_mem(tmp_path):
        bang = {}
        monkeypatch.setattr(m, '_read_link', lambda p: bang.get(str(p)))
        monkeypatch.setattr(m, '_set_link', lambda p, dich: bang.__setitem__(str(p), dich))
    m.goi = []                                                          # systemctl / runuser giả
    monkeypatch.setattr(m, 'run', lambda lenh, **kw: m.goi.append(list(lenh)) or subprocess.CompletedProcess(lenh, 0, '', ''))
    monkeypatch.setattr(m, 'check_rust', lambda d, ma=None, only=None, in_ra=print: m.goi.append(['check_all', Path(d).name, only]) or [])
    monkeypatch.setattr(m, 'remaining_work', lambda: False)
    monkeypatch.setattr(m, '_activity', lambda dv: False)
    return m


def _lk(vh, ten):
    return vh._read_link(vh.RUST_ROOT / ten)


def test_chuan_bi_chuyen_bo_cuc_cu_va_ghi_rust_env_tat_san(vh):
    vh.RUST_ROOT.mkdir()
    (vh.RUST_ROOT / 'banin-phu-phan-loai').write_bytes(b'phu moi')
    (vh.RUST_ROOT / 'banin-phu-phan-loai.cu').write_bytes(b'phu cu')
    vh.prepare_rust()
    sha = hashlib.sha256(b'phu moi').hexdigest()
    assert _lk(vh, 'hien_tai') == f'phu-{sha[:12]}' and _lk(vh, 'truoc') == f'phu-{hashlib.sha256(b"phu cu").hexdigest()[:12]}'
    assert (vh.rust_version() / 'banin-phu-phan-loai').read_bytes() == b'phu moi' and not vh.check_sha(vh.rust_version())
    assert _lk(vh, 'banin-phu-phan-loai') == 'hien_tai/banin-phu-phan-loai'          # đường cũ trung_tam/phan_loai_sheet.PHU_RUST
    env = vh.read_env(vh.RUST_ENV_FILE)
    ht = (vh.RUST_ROOT / 'hien_tai').as_posix()
    assert env == {'TRUNG_TAM_PHU_RUST': f'{ht}/banin-phu-phan-loai', 'BANIN_LENH_RUST_TEP': f'{ht}/banin', 'BANIN_LENH_RUST': '',
                   'BANIN_LOI_RUST_TEP': f'{ht}/libbanin_loi.so', 'BANIN_LOI_RUST': '', 'BANIN_DON_RUST': '', 'BANIN_QUAN_TRI_RUST': '',
                   'BANIN_VIEC_RUST': '', 'BANIN_LICH_RUST': ''}
    truoc = vh.RUST_ENV_FILE.read_bytes()
    vh.prepare_rust()                                                  # chạy lại: không đổi gì
    assert vh.RUST_ENV_FILE.read_bytes() == truoc and _lk(vh, 'hien_tai') == f'phu-{sha[:12]}'


def test_chuan_bi_lan_dau_lay_cong_tac_trong_trung_tam_env_roi_giu_rust_env(vh):
    vh.TT_ENV_FILE.write_text('TRUNG_TAM_DB_URL=x\nTRUNG_TAM_PHU_RUST=0\nBANIN_LOI_RUST=so\n', encoding='utf-8')
    vh.prepare_rust()
    env = vh.read_env(vh.RUST_ENV_FILE)
    assert env['TRUNG_TAM_PHU_RUST'] == '0' and env['BANIN_LOI_RUST'] == 'so' and 'TRUNG_TAM_DB_URL' not in env
    vh.TT_ENV_FILE.write_text('TRUNG_TAM_DB_URL=x\n', encoding='utf-8')
    vh.prepare_rust()
    assert vh.read_env(vh.RUST_ENV_FILE)['BANIN_LOI_RUST'] == 'so'


def test_cai_rust_ca_bo_doi_hien_tai_giu_ban_truoc_bo_ban_cu_hon(vh, tmp_path):
    ten = []
    for i, c in enumerate(('1' * 40, '2' * 40, '3' * 40)):
        ten.append(vh.install_rust(_bo(tmp_path / f'gui{i}', commit=c), in_ra=lambda *_: None))
        assert ['check_all', '.moi', None] in vh.goi                    # chạy thử bản dựng ở .moi trước khi đổi
        vh.goi.clear()
    assert ten == ['1' * 12, '2' * 12, '3' * 12]
    assert _lk(vh, 'hien_tai') == '3' * 12 and _lk(vh, 'truoc') == '2' * 12
    assert sorted(p.name for p in vh.RUST_ROOT.iterdir() if p.is_dir() and not os.path.islink(p)) == ['2' * 12, '3' * 12]
    d = vh.rust_version()
    assert not vh.check_sha(d) and (d / 'ca' / 'ca.py').is_file() and vh.read_env(d / 'NGUON')['commit'] == '3' * 40
    if os.name != 'nt':
        assert os.stat(d / 'banin').st_mode & 0o777 == 0o755 and os.stat(d / 'libbanin_loi.so').st_mode & 0o777 == 0o644
    assert vh.install_rust(_bo(tmp_path / 'lai', commit='3' * 40), in_ra=lambda *_: None) == '3' * 12
    assert not vh.goi and _lk(vh, 'truoc') == '2' * 12               # cùng bản: giữ nguyên, không chạy thử lại


def test_cai_rust_hong_thi_giu_ban_dang_dung(vh, tmp_path, monkeypatch):
    vh.install_rust(_bo(tmp_path / 'a', commit='a' * 40), in_ra=lambda *_: None)
    bo = _bo(tmp_path / 'b', commit='b' * 40)
    (bo / 'banin').write_bytes(b'hong')
    with pytest.raises(SystemExit, match='lệch sha256'):
        vh.install_rust(bo, in_ra=lambda *_: None)
    monkeypatch.setattr(vh, 'check_rust', lambda d, ma=None, only=None, in_ra=print: ['banin --help: thoát mã 1'])
    with pytest.raises(SystemExit, match='chạy thử hỏng'):
        vh.install_rust(_bo(tmp_path / 'c', commit='c' * 40), in_ra=lambda *_: None)
    with pytest.raises(SystemExit, match='thiếu'):
        vh.install_rust(_bo(tmp_path / 'd', commit='d' * 40, tep=('banin',)), in_ra=lambda *_: None)
    assert _lk(vh, 'hien_tai') == 'a' * 12 and not (vh.RUST_ROOT / '.moi').exists() and not (vh.RUST_ROOT / ('c' * 12)).exists()


def test_cai_rust_mot_nhi_phan_muon_phan_con_lai_cua_ban_dang_dung(vh, tmp_path):
    vh.install_rust(_bo(tmp_path / 'a', commit='a' * 40), in_ra=lambda *_: None)
    g = tmp_path / 'mot'
    g.mkdir()
    (g / 'banin-phu-phan-loai').write_bytes(b'phu rieng')
    sha = hashlib.sha256(b'phu rieng').hexdigest()
    with pytest.raises(SystemExit, match='sha256'):
        vh.install_rust(g, sha256='0' * 64, in_ra=lambda *_: None)
    assert vh.install_rust(g, sha256=sha, in_ra=lambda *_: None) == f'phu-{sha[:12]}'
    d = vh.rust_version()
    assert (d / 'banin-phu-phan-loai').read_bytes() == b'phu rieng' and (d / 'banin-may-chu').read_bytes() == b'nhi phan banin-may-chu aaaa'
    assert f'phu={sha}' in (d / 'NGUON').read_text() and not vh.check_sha(d) and _lk(vh, 'truoc') == 'a' * 12


def test_lui_doi_ban_va_khoi_dong_lai_dich_vu_dang_nap_rust(vh, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match='không có bản trước'):
        vh.rollback_rust()
    for c in ('a', 'b'):
        vh.install_rust(_bo(tmp_path / c, commit=c * 40), in_ra=lambda *_: None)
    vh.goi.clear()
    vh.rollback_rust(in_ra=lambda *_: None)
    assert (_lk(vh, 'hien_tai'), _lk(vh, 'truoc')) == ('a' * 12, 'b' * 12) and not vh.goi       # mọi công tắc tắt: không khởi động lại gì
    env = vh.rust_env({'BANIN_LOI_RUST': 'so'})
    vh.write_rust_env(env)
    monkeypatch.setattr(vh, '_activity', lambda dv: dv == 'banin-cua')
    monkeypatch.setattr(vh, 'remaining_work', lambda: True)
    with pytest.raises(SystemExit, match='còn việc'):
        vh.rollback_rust(in_ra=lambda *_: None)
    assert _lk(vh, 'hien_tai') == 'a' * 12                            # dừng trước khi đổi
    vh.rollback_rust(start_chap_job=True, in_ra=lambda *_: None)
    assert _lk(vh, 'hien_tai') == 'b' * 12 and vh.goi == [['systemctl', 'restart', 'banin-api', 'banin-tho', 'banin-cua']]


def test_lui_khoi_dong_lai_banin_tho_khi_bat_viec(vh, tmp_path, monkeypatch):
    """Kiểm chéo #745: vòng nhận việc bản Rust chạy suốt trong banin-tho — lùi bản mà không khởi động lại thì nó chạy tiếp bản vừa bỏ."""
    for c in ('a', 'b'):
        vh.install_rust(_bo(tmp_path / c, commit=c * 40), in_ra=lambda *_: None)
    vh.write_rust_env(vh.rust_env({'BANIN_VIEC_RUST': '1'}))
    monkeypatch.setattr(vh, '_activity', lambda dv: False)
    monkeypatch.setattr(vh, 'remaining_work', lambda: True)
    vh.goi.clear()
    with pytest.raises(SystemExit, match='còn việc'):                  # còn việc đang làm: dừng như khi loi / don bật
        vh.rollback_rust(in_ra=lambda *_: None)
    assert _lk(vh, 'hien_tai') == 'b' * 12 and not vh.goi
    vh.rollback_rust(start_chap_job=True, in_ra=lambda *_: None)
    assert _lk(vh, 'hien_tai') == 'a' * 12 and vh.goi == [['systemctl', 'restart', 'banin-tho']]
    vh.write_rust_env(vh.rust_env({'BANIN_VIEC_RUST': '1', 'BANIN_DON_RUST': 'so'}))
    vh.goi.clear()
    vh.rollback_rust(start_chap_job=True, in_ra=lambda *_: None)            # banin-tho không lặp
    assert vh.goi == [['systemctl', 'restart', 'banin-api', 'banin-tho']]


def test_bat_tat_tung_phan_ghi_rust_env_khoi_dong_lai_dung_dich_vu(vh, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match='không có libbanin_loi.so'):
        vh.change_part('loi', True, in_ra=lambda *_: None)
    vh.install_rust(_bo(tmp_path / 'a', commit='a' * 40), in_ra=lambda *_: None)
    vh.goi.clear()
    ht = (vh.RUST_ROOT / 'hien_tai').as_posix()
    for phan, bat, gt, bien, mong, dv in (
            ('loi', True, None, 'BANIN_LOI_RUST', 'so', ['banin-api', 'banin-tho']),
            ('don', True, '1', 'BANIN_DON_RUST', '1', ['banin-api', 'banin-tho']),
            ('lenh', True, None, 'BANIN_LENH_RUST', 'buoc-0', ['banin-tho']),
            ('lenh', True, 'buoc-0, tinh-trang', 'BANIN_LENH_RUST', 'buoc-0,tinh-trang', ['banin-tho']),
            ('phu', False, None, 'TRUNG_TAM_PHU_RUST', '0', ['banin-api']),
            ('phu', True, None, 'TRUNG_TAM_PHU_RUST', f'{ht}/banin-phu-phan-loai', ['banin-api']),
            ('loi', False, None, 'BANIN_LOI_RUST', '', ['banin-api', 'banin-tho']),
            ('quan-tri', True, None, 'BANIN_QUAN_TRI_RUST', '1', []),
            ('quan-tri', False, None, 'BANIN_QUAN_TRI_RUST', '', []),
            ('viec', True, None, 'BANIN_VIEC_RUST', '1', ['banin-tho']),
            ('viec', False, None, 'BANIN_VIEC_RUST', '', ['banin-tho']),
            ('lich', True, None, 'BANIN_LICH_RUST', '1', []),
            ('lich', False, None, 'BANIN_LICH_RUST', '', [])):
        vh.goi.clear()
        vh.change_part(phan, bat, gt, in_ra=lambda *_: None)
        assert vh.read_env(vh.RUST_ENV_FILE)[bien] == mong
        if dv:
            assert vh.goi[-1] == ['systemctl', 'restart', *dv]
        else:                                                           # quan-tri: vỏ đọc công tắc mỗi lần chạy, không khởi động lại gì
            assert not [g for g in vh.goi if g[0] == 'systemctl']
        if bat:
            assert vh.goi[0] == ['check_all', 'a' * 12, {vh.RUST_PART[phan][0]}]               # chạy thử đúng phần đó trước khi bật
    env = vh.read_env(vh.RUST_ENV_FILE)
    assert env['BANIN_DON_RUST'] == '1' and env['BANIN_LENH_RUST'] == 'buoc-0,tinh-trang'     # đổi phần này không đụng phần khác
    for phan, gt in (('loi', 'co'), ('lenh', 'buoc-0;ls'), ('phu', 'x'), ('cua', 'x'), ('quan-tri', 'so'), ('viec', 'buoc_2')):
        with pytest.raises(SystemExit):
            vh.change_part(phan, True, gt, in_ra=lambda *_: None)
    monkeypatch.setattr(vh, 'check_rust', lambda d, ma=None, only=None, in_ra=print: ['hỏng'])
    with pytest.raises(SystemExit, match='chưa bật'):
        vh.change_part('loi', True, in_ra=lambda *_: None)
    monkeypatch.setattr(vh, 'remaining_work', lambda: True)
    with pytest.raises(SystemExit, match='còn việc'):
        vh.change_part('lenh', False, in_ra=lambda *_: None)
    vh.change_part('phu', False, in_ra=lambda *_: None)                  # chỉ banin-api: không hỏi hàng đợi
    assert vh.read_env(vh.RUST_ENV_FILE)['BANIN_LENH_RUST'] == 'buoc-0,tinh-trang'


def test_rust_env_giu_dong_them_tay_va_chua_co_thi_lay_cong_tac_trung_tam_env(vh):
    vh.TT_ENV_FILE.write_text('TRUNG_TAM_DB_URL=x\nTRUNG_TAM_PHU_RUST=0\nBANIN_LOI_RUST=so\n', encoding='utf-8')
    vh.change_part('lenh', False, in_ra=lambda *_: None)                 # chưa có rust.env (chuan-bi chưa chạy): không âm thầm bật phủ
    env = vh.read_env(vh.RUST_ENV_FILE)
    assert env['TRUNG_TAM_PHU_RUST'] == '0' and env['BANIN_LOI_RUST'] == 'so' and 'TRUNG_TAM_DB_URL' not in env
    vh.RUST_ENV_FILE.write_text(vh.RUST_ENV_FILE.read_text(encoding='utf-8') + 'RUST_BACKTRACE=1\n', encoding='utf-8')
    vh.change_part('loi', False, in_ra=lambda *_: None)
    vh.prepare_rust(in_ra=lambda *_: None)
    dong = vh.RUST_ENV_FILE.read_text(encoding='utf-8').splitlines()
    assert dong.count('RUST_BACKTRACE=1') == 1 and dong.count('BANIN_LOI_RUST=') == 1     # giữ dòng thêm tay, không nhân đôi dòng


def _caddyfile():
    """Caddyfile như cai_dat.sh ghi (thay ${DIA_CHI_CADDY})."""
    sh = (TK / 'cai_dat.sh').read_text(encoding='utf-8')
    return sh.split('/etc/caddy/Caddyfile <<EOF\n')[1].split('\nEOF')[0].replace('${DIA_CHI_CADDY}', 'app.banin.id.vn, x.sslip.io') + '\n'


def test_caddy_bat_tat_cua_tra_dung_ban_cu(vh):
    goc = _caddyfile()
    assert vh.CADDY_PY_LINE in goc.splitlines() and not vh.gate_is_on(goc)
    bat = vh.caddy_open_gate(goc)
    assert vh.gate_is_on(bat) and vh.caddy_open_gate(bat) == bat
    assert 'reverse_proxy 127.0.0.1:8602 127.0.0.1:8600 {' in bat and 'lb_policy first' in bat and 'health_uri /api/v1/suc-khoe' in bat
    assert 'request_body' in bat and '@nen not path /api/v1/su-kien' in bat                  # phần khác của Caddyfile giữ nguyên
    assert vh.caddy_close_gate(bat) == goc and vh.caddy_close_gate(goc) == goc
    with pytest.raises(SystemExit, match='đúng một dòng'):
        vh.caddy_open_gate(goc + 'b {\n\treverse_proxy 127.0.0.1:8600\n}\n')


def test_bat_cua_chay_cua_truoc_roi_moi_doi_caddy_tat_cua_tra_caddy_truoc(vh, tmp_path, monkeypatch):
    vh.CADDYFILE.write_text(_caddyfile(), encoding='utf-8')
    with pytest.raises(SystemExit, match='không có banin-may-chu'):
        vh.open_gate(in_ra=lambda *_: None)
    vh.install_rust(_bo(tmp_path / 'a', commit='a' * 40), in_ra=lambda *_: None)
    vh.goi.clear()
    run, ghi = [], []
    monkeypatch.setattr(vh.subprocess, 'run', lambda lenh, **kw: run.append(list(lenh)) or subprocess.CompletedProcess(lenh, 0))
    monkeypatch.setattr(vh, 'write_caddy', lambda txt: ghi.append(txt) or vh.CADDYFILE.write_text(txt, encoding='utf-8'))
    monkeypatch.setattr(vh, 'wait_health', lambda cong, giay=20: False)
    with pytest.raises(SystemExit, match='Caddy chưa đổi'):
        vh.change_part('cua', True, in_ra=lambda *_: None)
    assert not ghi and run == [['systemctl', 'disable', '-q', '--now', 'banin-cua']]
    assert vh.ROUTE_GATE_FILE.read_text(encoding='utf-8').splitlines()[-1] == 'so *'           # mặc định: Python trả lời mọi tuyến
    monkeypatch.setattr(vh, 'wait_health', lambda cong, giay=20: cong == 8602)
    vh.ROUTE_GATE_FILE.write_text('rust *\n', encoding='utf-8')
    vh.change_part('cua', True, in_ra=lambda *_: None)
    assert vh.goi[-2:] == [['systemctl', 'enable', '-q', 'banin-cua'], ['systemctl', 'restart', 'banin-cua']]
    assert len(ghi) == 1 and vh.gate_is_on() and vh.ROUTE_GATE_FILE.read_text() == 'rust *\n'   # file công tắc đã có: không đè
    run.clear()
    vh.change_part('cua', False, in_ra=lambda *_: None)
    assert len(ghi) == 2 and not vh.gate_is_on() and run == [['systemctl', 'disable', '-q', '--now', 'banin-cua']]
    assert vh.CADDYFILE.read_text(encoding='utf-8') == _caddyfile()
    # Caddy không nhận cấu hình mới (caddy validate / nạp lại hỏng, Caddyfile sửa tay): tắt lại cửa, không để banin-cua bật không ai dùng
    run.clear()
    monkeypatch.setattr(vh, 'write_caddy', lambda txt: (_ for _ in ()).throw(SystemExit('Caddyfile mới không hợp lệ')))
    with pytest.raises(SystemExit, match='không hợp lệ'):
        vh.change_part('cua', True, in_ra=lambda *_: None)
    assert run == [['systemctl', 'disable', '-q', '--now', 'banin-cua']] and not vh.gate_is_on()


def test_thu_cua_bang_root_khong_dua_bien_len_dong_lenh(tmp_path, monkeypatch):
    """trung_tam.env có khóa (TRUNG_TAM_KHOA_THO…): truyền qua môi trường, không qua dòng lệnh runuser (/proc/<pid>/cmdline ai cũng đọc)."""
    vh = _nap('van_hanh')
    tt = tmp_path / 'trung_tam.env'
    tt.write_text('TRUNG_TAM_DB_URL=postgresql:///banin\nTRUNG_TAM_KHOA_THO=bi-mat\n', encoding='utf-8')
    monkeypatch.setattr(vh, 'TT_ENV_FILE', tt)
    monkeypatch.setattr(vh, '_is_root', lambda: True)
    monkeypatch.setattr(vh, '_get', lambda url, gioi_han=2: (200, {'X-Banin-Cua': 'rust'}))
    monkeypatch.setattr(vh.os, 'killpg', lambda *a: None, raising=False)
    goi = {}

    class Gia:
        pid, returncode = 1, 0

        def __init__(self, lenh, **kw):
            goi.update(lenh=lenh, env=kw.get('env'))

        def wait(self, *_):
            return 0
    monkeypatch.setattr(vh.subprocess, 'Popen', Gia)
    dat, chi_tiet = vh.try_gate(tmp_path / 'banin-may-chu', tmp_path)
    assert dat and 'rust trả lời' in chi_tiet
    assert goi['lenh'][:4] == ['runuser', '-u', 'banin', '--'] and goi['lenh'][4] == str(tmp_path / 'banin-may-chu')
    assert not any('bi-mat' in x or '=' in x for x in goi['lenh'])
    assert goi['env']['TRUNG_TAM_KHOA_THO'] == 'bi-mat' and goi['env']['BANIN_CUA_TUYEN'].endswith('cua_tuyen.txt')


def test_kiem_rust_chay_thu_tung_nhi_phan_bang_nguoi_dung_banin(tmp_path, monkeypatch):
    vh = _nap('van_hanh')
    d = _bo(tmp_path / 'ban')
    goi = []

    def gia(lenh, env_them=None, cwd=None, timeout=120):
        goi.append((lenh, env_them))
        return subprocess.CompletedProcess(lenh, 1 if 'buoc-0' in lenh and hong else 0, 'Python 3.12.3 120 hàm\n', 'lỗi giả')
    monkeypatch.setattr(vh, '_run_banin', gia)
    monkeypatch.setattr(vh, 'try_gate', lambda f, ma=None: (True, 'suc-khoe 200 qua cửa'))
    hong = False
    ra = []
    assert vh.check_rust(d, tmp_path / 'app', in_ra=ra.append) == []
    lenh = [g[0] for g in goi]
    assert [str(d / 'banin'), '--help'] in lenh and [str(d / 'banin'), 'buoc-0', '--help'] in lenh
    assert goi[1][1] == {'BANIN_GOC': str(tmp_path / 'app')}
    assert any(x[-2:] == [str(tmp_path / 'app' / 'trung_tam' / 'trien_khai' / 'thu_rust.py'), str(d / 'banin-phu-phan-loai')] for x in lenh)
    assert any(x[0] == vh.PY_MACHINE and x[1:3] == ['-I', '-c'] and x[-1] == str(d / 'libbanin_loi.so') for x in lenh)
    assert any(x[-3:] == [str(d / 'ca' / 'ca.py'), 'so', str(d / 'libbanin_loi.so')] for x in lenh)
    assert any('banin-may-chu' in x and 'đạt' in x for x in ra) and any('sha256' in x and 'đạt' in x for x in ra)
    hong = True
    goi.clear()
    loi = vh.check_rust(d, tmp_path / 'app', only={'banin'}, in_ra=lambda *_: None)
    assert len(loi) == 1 and 'buoc-0' in loi[0] and 'lỗi giả' in loi[0]
    assert {Path(g[0][0]).name for g in goi} == {'banin'}                                    # chi: chỉ phần đó
    (d / 'libbanin_loi.so').write_bytes(b'sua')
    assert any('sha256' in x for x in vh.check_rust(d, tmp_path / 'app', only=set(), in_ra=lambda *_: None))


def test_ma_nap_module_nap_duoc_extension_va_bao_python_cu(tmp_path):
    vh = _nap('van_hanh')
    r = subprocess.run([sys.executable, '-I', '-c', vh.MODULE_LOAD_CODE, str(tmp_path / 'khong_co.so')], capture_output=True, text=True)
    assert r.returncode != 0 and ('ImportError' in r.stderr or 'FileNotFoundError' in r.stderr or 'cần Python' in r.stderr)


def test_cli_rust(monkeypatch, tmp_path):
    vh = _nap('van_hanh')
    goi = []
    monkeypatch.setattr(vh.os, 'geteuid', lambda: 0, raising=False)
    monkeypatch.setattr(vh, 'TT_FOLDER', tmp_path)
    monkeypatch.setattr(vh, 'change_part', lambda *a: goi.append(('doi', *a)))
    monkeypatch.setattr(vh, 'rollback_rust', lambda *a: goi.append(('lui', *a)))
    monkeypatch.setattr(vh, 'install_rust', lambda *a: goi.append(('cai', *a)))
    monkeypatch.setattr(vh, 'prepare_rust', lambda *a: goi.append(('chuan_bi',)))
    vh.main(['rust', 'bat', 'loi', '1'])
    vh.main(['rust', 'tat', 'cua', '--bat-chap-viec'])
    vh.main(['rust', 'lui'])
    vh.main(['rust', 'cai', '/opt/banin/moi/rust', '--ma', '/opt/banin/moi', '--sha256', 'ab'])
    vh.main(['rust', 'chuan-bi'])
    assert goi == [('doi', 'loi', True, '1', False), ('doi', 'cua', False, None, True), ('lui', False),
                   ('cai', '/opt/banin/moi/rust', 'ab', '/opt/banin/moi'), ('chuan_bi',)]
    with pytest.raises(SystemExit):
        vh.main(['rust', 'bat', 'khong-co'])


# ------------------------------------------------------------------------------------------------------------ script, đơn vị, CI
def test_dich_vu_doc_rust_env_cua_khong_tu_bat():
    for f in ('banin-api.service', 'banin-tho.service'):
        s = (TK / f).read_text(encoding='utf-8')
        assert s.index('EnvironmentFile=/etc/banin/trung_tam.env') < s.index('EnvironmentFile=-/etc/banin/rust.env')
    vh = _nap('van_hanh')
    cua = (TK / 'banin-cua.service').read_text(encoding='utf-8')
    assert f'--cong {vh.PORT_OF} --python http://127.0.0.1:{vh.PORT_API}' in cua
    assert f'ExecStart={vh.RUST_ROOT.as_posix()}/hien_tai/banin-may-chu' in cua and f'BANIN_CUA_TUYEN={vh.ROUTE_GATE_FILE.as_posix()}' in cua
    cn = (TK / 'cap_nhat.sh').read_text(encoding='utf-8')
    assert 'banin-cua.service /etc/systemd/system/' in cn and 'systemctl try-restart banin-cua' in cn
    assert 'enable -q banin-api banin-tho\n' in cn and 'enable banin-cua' not in cn and 'start banin-cua' not in cn.replace('try-restart', '')
    assert cn.index('rust chuan-bi') < cn.index('systemctl restart banin-api banin-tho')
    assert cn.index('rust cai') < cn.index('systemctl stop banin-api banin-tho')
    assert 'EnvironmentFile=-/etc/banin/rust.env' in (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')


def _bash():
    """Bash thật (Windows: bash của Git, không lấy bash.exe của WSL trong System32); không có thì bỏ qua — như test_van_hanh._bash."""
    import shutil
    ung_vien = [Path(p) for p in [shutil.which('bash')] if p]
    if sys.platform == 'win32':
        ung_vien = [b for b in ung_vien if 'system32' not in str(b).lower()]
        git = shutil.which('git')
        if git:
            ung_vien += [g / d / 'bash.exe' for g in Path(git).resolve().parents for d in ('bin', 'usr/bin')]
    for b in ung_vien:
        if b.is_file():
            return str(b)
    pytest.skip('không có bash')


def _doan_cap_nhat(tu, toi):
    """Các dòng cap_nhat.sh từ dòng bắt đầu bằng `tu` tới dòng bắt đầu bằng `toi` (gồm cả hai), kèm hàm van_hanh() ở đầu script."""
    cn = (TK / 'cap_nhat.sh').read_text(encoding='utf-8').splitlines()
    i = next(n for n, d in enumerate(cn) if d.startswith(tu))
    j = next(n for n, d in enumerate(cn) if d.startswith(toi) and n >= i)
    a = cn.index('van_hanh() {')
    b = next(n for n, d in enumerate(cn) if d == '}' and n > a)
    return '\n'.join(cn[a:b + 1] + cn[i:j + 1])


def _lenh_gia(tep, ghi, ma):
    """Lệnh giả: ghi `<tên> <tham số>` vào `ghi`, thoát mã `ma`."""
    tep.write_text(f'#!/usr/bin/env bash\necho "$(basename "$0") $*" > "{ghi.as_posix()}"\nexit {ma}\n', encoding='utf-8', newline='\n')


@pytest.mark.parametrize('sha, ma_py', [('', 0), ('ab12', 0), ('', 1)])
def test_cap_nhat_doan_rust_bang_bash_gia(tmp_path, sha, ma_py):
    """Đoạn cài Rust của cap_nhat.sh với $PY giả, chưa bật bản Rust của lệnh vận hành: gọi `van_hanh.py rust cai <moi>/rust --ma <moi>`
    của bản mới (+ --sha256 khi có $2); rust cai hỏng thì cảnh báo rồi đi tiếp (phần Python vẫn lên), luôn xóa <moi>/rust."""
    bash = _bash()
    moi, py, ghi = tmp_path / 'moi', tmp_path / 'py', tmp_path / 'goi.txt'
    (moi / 'rust').mkdir(parents=True)
    # Đoạn `rust cai` của cap_nhat.sh mới chỉ chạy khi $MOI/rust còn file thật (gói deploy luôn có rust/crates/csdl/migrations
    # nên thư mục luôn tồn tại; lượt không gửi kèm bộ Rust thì bỏ qua, không in cảnh báo oan) — đặt một file giả làm bộ gửi kèm.
    (moi / 'rust' / 'banin').write_text('nhi phan gia', encoding='utf-8')
    _lenh_gia(py, ghi, ma_py)
    ma = (f'set -euo pipefail\nset -- x "$SHA_THU"\nMOI="{moi.as_posix()}"\nPY="{py.as_posix()}"\n'
          f'VH_RUST="{(tmp_path / "khong_co").as_posix()}"\n'
          + _doan_cap_nhat('CANH_BAO_RUST=', 'rm -rf "$MOI/rust"').replace('"$PY"', 'bash "$PY"') + '\necho "xong:${CANH_BAO_RUST:-}"')
    r = subprocess.run([bash, '-c', ma], capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'SHA_THU': sha})
    assert r.returncode == 0, r.stderr
    doi = ghi.read_text(encoding='utf-8').split()
    assert doi[:6] == ['py', '-X', 'utf8', f'{moi.as_posix()}/trung_tam/trien_khai/van_hanh.py', 'rust', 'cai']
    assert doi[6:] == [f'{moi.as_posix()}/rust', '--ma', moi.as_posix(), *(['--sha256', sha] if sha else [])]
    assert ('KHÔNG cài' in r.stdout.splitlines()[-1]) == bool(ma_py) and not (moi / 'rust').exists()


@pytest.mark.parametrize('rust, vo, ma_lenh, qua_vo', [(True, True, 0, True), (True, True, 3, True), (True, False, 0, False),
                                                       (False, True, 0, False), (False, False, 3, False)])
def test_cap_nhat_lenh_van_hanh_qua_vo_khi_da_bat_rust(tmp_path, rust, vo, ma_lenh, qua_vo):
    """rust cai / rust chuan-bi của cap_nhat.sh: bản Rust của lệnh vận hành đã bật (VH_RUST = /opt/banin/van_hanh/banin-van-hanh-rust) và
    có lệnh `banin-van-hanh` → qua lệnh đó, cùng tham số; chưa bật hay chưa có lệnh (lần cài đầu) → van_hanh.py của bản mới bằng $PY như
    trước. Mã thoát giữ nguyên: rust cai hỏng → cảnh báo; rust chuan-bi hỏng → cảnh báo; script đi tiếp. Bản Rust không bị gọi thẳng."""
    bash = _bash()
    moi, app, bin_, ghi = tmp_path / 'moi', tmp_path / 'app', tmp_path / 'bin', tmp_path / 'goi.txt'
    (moi / 'rust').mkdir(parents=True)
    # Như trên: đoạn `rust cai` mới chỉ chạy khi $MOI/rust còn file thật — đặt một file giả làm bộ gửi kèm.
    (moi / 'rust' / 'banin').write_text('nhi phan gia', encoding='utf-8')
    bin_.mkdir()
    py, vh_rust, thang = tmp_path / 'py', tmp_path / 'banin-van-hanh-rust', tmp_path / 'goi_thang.txt'
    _lenh_gia(py, ghi, ma_lenh)
    if vo:
        _lenh_gia(bin_ / 'banin-van-hanh', ghi, ma_lenh)
    if rust:
        _lenh_gia(vh_rust, thang, 0)
    dau = (f'set -euo pipefail\nset -- x ""\nMOI="{moi.as_posix()}"\nAPP="{app.as_posix()}"\nPY="{py.as_posix()}"\n'
           f'VH_RUST="{vh_rust.as_posix()}"\n'      # Git Bash: thư mục trong PATH phải ở dạng /c/… (C:/… bị tách ở dấu hai chấm)
           f'export PATH="$(cygpath -u "{bin_.as_posix()}" 2>/dev/null || echo "{bin_.as_posix()}"):$PATH"\n')
    cai = f'{moi.as_posix()}/trung_tam/trien_khai/van_hanh.py', ['rust', 'cai', f'{moi.as_posix()}/rust', '--ma', moi.as_posix()]
    chuan_bi = f'{app.as_posix()}/trung_tam/trien_khai/van_hanh.py', ['rust', 'chuan-bi']
    for doan, (tep, doi_cuoi), cau in (
            (_doan_cap_nhat('CANH_BAO_RUST=', 'rm -rf "$MOI/rust"'), cai, 'KHÔNG cài'),
            (_doan_cap_nhat('van_hanh "$APP"', 'van_hanh "$APP"'), chuan_bi, 'chưa ghi được /etc/banin/rust.env')):
        ghi.unlink(missing_ok=True)
        r = subprocess.run([bash, '-c', dau + doan.replace('"$PY"', 'bash "$PY"') + '\necho xong'], capture_output=True, text=True,
                           encoding='utf-8')
        assert r.returncode == 0 and r.stdout.splitlines()[-1] == 'xong', r.stderr
        assert ghi.read_text(encoding='utf-8').split() == (['banin-van-hanh', *doi_cuoi] if qua_vo else ['py', '-X', 'utf8', tep, *doi_cuoi])
        assert (cau in r.stdout) == bool(ma_lenh) and not thang.exists()


def _wf(ten):
    return yaml.safe_load((GOC / '.github' / 'workflows' / ten).read_text(encoding='utf-8'))


def test_ci_dung_bo_oracle_khi_chay_tay_va_danh_sach_tep_khop():
    vh, dl = _nap('van_hanh'), _nap('dua_len')
    assert tuple(vh.BINARY) == dl.RUST_BUNDLE
    wf = _wf('rust.yml')
    tren = wf.get('on') or wf[True]
    assert 'workflow_dispatch' in tren
    # 25/11/2026 CI chạy theo đợt (tạm, docs/bao-tri.md mục 3b): chỉ chạy tay. Khi trả lại trigger thì phải đủ push main + pull_request
    if 'push' in tren or 'pull_request' in tren:
        assert tren['push']['branches'] == ['main'] and 'pull_request' in tren
    assert wf['permissions'] == {'contents': 'read'}
    # 28/11/2026: bộ Oracle ở workflow riêng arm64.yml (chạy được ở kho phụ); rust.yml không còn việc trên máy GitHub
    assert list(wf['jobs']) == ['may-rieng']
    a64 = _wf('arm64.yml')
    assert (a64.get('on') or a64[True]) == {'workflow_dispatch': None, 'push': {'branches': ['main'], 'paths': ['rust/**']}} and a64['permissions'] == {'contents': 'read'}
    assert list(a64['jobs']) == ['python-arm64'] and a64['jobs']['python-arm64']['runs-on'] == 'ubuntu-24.04-arm'
    assert dl.WORKFLOW_ARM64 == '.github/workflows/arm64.yml'
    # kho phụ không dựng dist: dung-dist.yml (tự chạy khi đẩy main đổi ui/web/) chỉ chạy ở kho chính,
    # artifact banin-dist-<mã cây ui/web/> giữ 90 ngày cho dua_len.py tải (#1676)
    dd = _wf('dung-dist.yml')
    assert dd['jobs']['dist']['if'] == "github.repository == 'thang1834/ba-nin-land-documents'"
    assert dd['permissions'] == {'contents': 'read'}
    buoc_dd = dd['jobs']['dist']['steps']
    goi_dd = next(b for b in buoc_dd if b.get('id') == 'goi')['run']
    assert 'cay_web=' in goi_dd and 'SHA256SUMS' in goi_dd and 'banin-dist-${CAY:0:12}' in goi_dd
    tai_dd = next(b for b in buoc_dd if b.get('with', {}).get('name') == '${{ steps.goi.outputs.ten }}')
    assert tai_dd['with']['retention-days'] == 90
    assert dl.WORKFLOW_DIST == '.github/workflows/dung-dist.yml'
    assert dl.DIST_NAME.format('x') == 'banin-dist-x'
    buoc = a64['jobs']['python-arm64']['steps']
    goi = next(b for b in buoc if b.get('id') == 'goi')['run']
    for t in dl.RUST_BUNDLE:
        assert t in goi
    assert 'cay_rust=' in goi and 'SHA256SUMS' in goi and 'banin-rust-oracle-${CAY:0:12}' in goi
    assert dl.BUNDLE_NAME.format('x') == 'banin-rust-oracle-x'
    tai = next(b for b in buoc if b.get('with', {}).get('name') == '${{ steps.goi.outputs.ten }}')
    assert tai['if'] == "github.event_name != 'pull_request'" and tai['with']['retention-days'] == 90
    # 16/12/2026 Walter chốt: main chạm rust/** thì tự dựng bộ Oracle (vẫn bấm tay được), concurrency hủy lượt cũ
    assert wf['jobs']['may-rieng']['runs-on'] == 'windows-latest'   # 20/12/2026 (#1185): kho public, máy GitHub thay máy chính
    assert 'if' not in a64['jobs']['python-arm64']
    assert a64['concurrency'] == {'group': 'arm64-oracle', 'cancel-in-progress': True}
    # main: mỗi lần chạy một nhóm — cùng nhóm thì GitHub hủy lượt đang chờ, cây rust/ của lần gộp ở giữa không có bộ
    assert 'github.run_id' in wf['concurrency']['group'] and 'github.ref' in wf['concurrency']['group']


@pytest.mark.parametrize('ra, dat', [
    ('ELF 64-bit LSB executable, ARM aarch64, version 1 (SYSV), statically linked, stripped', True),     # đúng dòng `file` của CI 23/11
    ('ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), static-pie linked, stripped', True),
    ('ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1', False),
    ('ELF 64-bit LSB executable, x86-64, version 1 (SYSV), statically linked, stripped', False)])
def test_ci_kiem_nhi_phan_musl_tinh_arm64(tmp_path, ra, dat):
    """Vòng kiểm `file` trong bước gói bộ Oracle, chạy bằng bash với `file` giả trả đúng dòng của máy CI."""
    bash = _bash()
    goi = next(b for b in _wf('arm64.yml')['jobs']['python-arm64']['steps'] if b.get('id') == 'goi')['run'].splitlines()
    i = next(n for n, d in enumerate(goi) if d.startswith('for f in banin'))
    j = next(n for n in range(i, len(goi)) if goi[n].strip() == 'done')
    ma = f'set -euo pipefail\nD=/khong-co\nfile() {{ echo "{ra}"; }}\n' + '\n'.join(goi[i:j + 1]) + '\necho dat'
    r = subprocess.run([bash, '-c', ma], capture_output=True, text=True, encoding='utf-8')
    assert (r.returncode == 0 and r.stdout.strip() == 'dat') == dat, r.stdout + r.stderr


def test_ci_bo_oracle_chep_du_mo_dun_ca_py_nap(tmp_path):
    """Bộ Oracle chạy `ca/ca.py so` tách khỏi kho (CI và máy chủ): bước gói phải chép mọi mô-đun cạnh ca.py mà nó nạp (đệ quy) — lượt
    kho phụ 28/11/2026 hỏng vì thiếu ca_ui.py (ModuleNotFoundError). Chép đúng các tệp bước gói chép ra thư mục riêng rồi nạp ca.py
    và đọc bộ ca bằng Python cô lập (-I) như máy chủ (thiếu module Rust thì chỉ phần so không thử được)."""
    import ast
    import glob
    import shutil
    ca = GOC / 'rust' / 'crates' / 'loi' / 'ca'
    can, xet = set(), ['ca']
    while xet:
        cay = ast.parse((ca / f'{xet.pop()}.py').read_text(encoding='utf-8'))
        for nut in ast.walk(cay):
            ten = [a.name for a in nut.names] if isinstance(nut, ast.Import) else [nut.module] if isinstance(nut, ast.ImportFrom) else []
            for t in ten:
                goc = (t or '').split('.')[0]
                if (ca / f'{goc}.py').is_file() and goc not in can:
                    can.add(goc)
                    xet.append(goc)
    assert 'ca_ui' in can
    goi = next(b for b in _wf('arm64.yml')['jobs']['python-arm64']['steps'] if b.get('id') == 'goi')['run']
    dong = next(d for d in goi.splitlines() if 'crates/loi/ca/ca.py' in d and d.strip().startswith('cp '))
    for t in ['ca', *sorted(can)]:
        assert f'crates/loi/ca/{t}.py' in dong.split('#')[0], f'bước gói bộ Oracle chưa chép {t}.py'
    assert 'crates/loi/ca/*.json' in dong
    d = tmp_path / 'bo' / 'x' / 'y' / 'ca'
    d.mkdir(parents=True)
    for mau in dong.split('#')[0].split()[1:-1]:
        for f in glob.glob(str(GOC / 'rust' / mau)):
            shutil.copy(f, d)
    ma = ('import importlib.util as u, sys; s = u.spec_from_file_location("ca", sys.argv[1]); m = u.module_from_spec(s); '
          's.loader.exec_module(m); print(sum(1 for _ in m.doc_ca()))')
    r = subprocess.run([sys.executable, '-I', '-X', 'utf8', '-c', ma, str(d / 'ca.py')], cwd=tmp_path, capture_output=True, text=True,
                       encoding='utf-8')
    assert r.returncode == 0 and int(r.stdout.split()[-1]) > 0, r.stderr[-2000:]


def test_goi_bo_tar_duong_dan_tuong_doi_chu_root(tmp_path):
    dl = _nap('dua_len')
    bo = _bo(tmp_path / 'bo')
    dl.package_bundle(bo, tmp_path / 'b.tar.gz')
    with tarfile.open(tmp_path / 'b.tar.gz') as t:
        ti = {x.name: x for x in t.getmembers()}
    assert 'ca/ca.py' in ti and all(x.uid == 0 and not x.name.startswith('/') for x in ti.values())


def test_kiem_dist_va_goi_dist_tien_to(tmp_path):
    # #1676: artifact dung-dist.yml (dist/ + NGUON + SHA256SUMS) kiểm theo mã cây ui/web/;
    # gói gửi lên máy chủ mang tiền tố ui/web/dist/ để giải nén thẳng vào /opt/banin/moi.
    dl = _nap('dua_len')
    bo = tmp_path / 'bo-dist'
    (bo / 'dist' / 'assets').mkdir(parents=True)
    (bo / 'dist' / 'index.html').write_text('<html>', encoding='utf-8')
    (bo / 'dist' / 'assets' / 'a.js').write_text('x', encoding='utf-8')
    cay = 'a' * 40
    (bo / 'NGUON').write_text(f'commit={"b" * 40}\ncay_web={cay}\nchay=7\n', encoding='utf-8')
    dong = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(bo).as_posix()}'
            for p in sorted(bo.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS']
    (bo / 'SHA256SUMS').write_text('\n'.join(dong) + '\n', encoding='utf-8')
    assert dl.check_dist(bo, cay)['chay'] == '7'
    with pytest.raises(dl.BrokenBundle, match='bản web dựng từ cây ui/web/'):
        dl.check_dist(bo, 'c' * 40)
    (bo / 'dist' / 'index.html').write_text('<html>khac', encoding='utf-8')
    with pytest.raises(dl.BrokenBundle, match='lệch sha256'):
        dl.check_dist(bo, cay)
    dl.package_bundle(bo / 'dist', tmp_path / 'd.tar.gz', progress_sheet='ui/web/dist/')
    with tarfile.open(tmp_path / 'd.tar.gz') as t:
        ten = {x.name for x in t.getmembers()}
    assert ten == {'ui/web/dist/index.html', 'ui/web/dist/assets/a.js'}
