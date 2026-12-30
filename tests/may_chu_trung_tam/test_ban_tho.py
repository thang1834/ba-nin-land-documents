"""Bộ nhị phân Rust Windows cho máy thợ tự cập nhật (28/11/2026 — trung_tam/ban_tho.py, routers/goi_ma.py `ban_rust` / `tep_ban_rust`,
trung_tam/trien_khai/phat_hanh_tho.py): đọc bộ đang phát, khóa thợ gọi được đúng hai tuyến này (vẫn không lấy được gói mã), lệnh phát
kiểm bộ trước khi chép, ký bộ (VH-8: KE_KHAI + KE_KHAI.sig, sinh / đọc khóa ký). Máy thợ phía nhận: rust/crates/tho/src/cap_nhat.rs
(cargo test), tests/test_tho_tu_cap_nhat.py."""

import dataclasses
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from trung_tam import ban_tho
from trung_tam.trien_khai import phat_hanh_tho

ROOT = Path(__file__).resolve().parents[2]

TEP = {'banin.exe': b'MZ banin', 'banin-tho.exe': b'MZ tho', 'banin-tho-nen.exe': b'MZ nen', 'NGUON': b'commit=c0ffee\ncay_rust=abc123\nchay=7\n'}


def ke(tep):
    return ''.join(f'{hashlib.sha256(b).hexdigest()}  {t}\n' for t, b in tep.items()).encode()


def phat(goc, tep=None, hien_tai=True):
    """Đặt một bộ vào <goc>/ban_tho/<bản>/ như phat_hanh_tho → bản."""
    tep = TEP if tep is None else tep
    k = ke(tep)
    ban = hashlib.sha256(k).hexdigest()[:12]
    d = goc / ban_tho.BUNDLE_DIR / ban
    d.mkdir(parents=True, exist_ok=True)
    for t, b in tep.items():
        (d / t).write_bytes(b)
    (d / ban_tho.SUMS_NAME).write_bytes(k)
    if hien_tai:
        (goc / ban_tho.BUNDLE_DIR / ban_tho.CURRENT_NAME).write_text(ban + '\n', encoding='ascii')
    return ban


def test_doc_bo_chi_khi_du_tep(tmp_path):
    assert ban_tho.read_bundle('') is None and ban_tho.read_bundle(str(tmp_path)) is None
    ban = phat(tmp_path)
    mo_ta, tep = ban_tho.read_bundle(str(tmp_path))
    assert mo_ta == {'ban': ban, 'dau': hashlib.sha256(ke(TEP)).hexdigest(), 'commit': 'c0ffee', 'cay_rust': 'abc123',
                     'tep': [{'ten': t, 'sha256': hashlib.sha256(b).hexdigest(), 'co': len(b)} for t, b in TEP.items()]}
    assert set(tep) == {*TEP, 'SHA256SUMS'}
    cu = ban
    moi = phat(tmp_path, {**TEP, 'banin.exe': b'MZ banin 2'})
    assert ban_tho.read_bundle(str(tmp_path))[0]['ban'] == moi
    assert ban_tho.read_bundle(str(tmp_path), cu)[0]['ban'] == cu          # bộ cũ còn thì vẫn tải được
    for la in ('../x', 'ABCDEF123456', moi[:11], f'{moi}/'):
        assert ban_tho.read_bundle(str(tmp_path), la) is None, la
    (tmp_path / ban_tho.BUNDLE_DIR / moi / 'banin.exe').unlink()
    assert ban_tho.read_bundle(str(tmp_path)) is None


@pytest.mark.parametrize('sua', ['crlf', 'thieu_tho', 'duong_dan', 'lap', 'sai_ban', 'ke_la_ke'])
def test_doc_bo_tu_choi_bo_la(tmp_path, sua):
    ban = phat(tmp_path)
    d = tmp_path / ban_tho.BUNDLE_DIR / ban
    k = (d / 'SHA256SUMS').read_bytes()
    k = {'crlf': k.replace(b'\n', b'\r\n'), 'thieu_tho': b''.join(x + b'\n' for x in k.split(b'\n') if x and b'banin-tho.exe' not in x),
         'duong_dan': k + b'a' * 64 + b'  ../x\n', 'lap': k + k.split(b'\n')[0] + b'\n', 'sai_ban': k,
         'ke_la_ke': k + b'a' * 64 + b'  SHA256SUMS\n'}[sua]
    (d / 'SHA256SUMS').write_bytes(k)
    if sua != 'sai_ban':                # CURRENT theo sha256 mới: chỉ còn lỗi dạng của bản kê
        moi = hashlib.sha256(k).hexdigest()[:12]
        d.rename(d.with_name(moi))
        (tmp_path / ban_tho.BUNDLE_DIR / 'HIEN_TAI').write_text(moi, encoding='ascii')
    else:
        (d / 'SHA256SUMS').write_bytes(k + b'\n')
    assert ban_tho.read_bundle(str(tmp_path)) is None


@pytest.fixture
def kho_bo(app_thu, goc_may_chu):
    goc = goc_may_chu / 'phat'
    app_thu.state.config = dataclasses.replace(app_thu.state.config, package_dir=str(goc))
    return goc


@pytest.fixture
def tho_khach(may_khach, khach_moi, vao):
    admin = vao('admin@gmail.com', 'admin')
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=admin)
    assert r.status_code == 200, r.text
    return admin, khach_moi({'Authorization': f'Bearer {r.json()["khoa"]}'})


def test_khoa_tho_tai_duoc_bo_nhung_khong_lay_duoc_goi_ma(may_khach, vao, kho_bo, tho_khach):
    admin, tho = tho_khach
    assert tho.get('/api/v1/tho/ban-rust').json()['ma'] == 'khong_co'        # chưa phát
    ban = phat(kho_bo)
    r = tho.get('/api/v1/tho/ban-rust')
    assert r.status_code == 200, r.text
    tra = r.json()
    assert (tra['ban'], tra['commit'], tra['cay_rust']) == (ban, 'c0ffee', 'abc123')
    assert [t['ten'] for t in tra['tep']] == list(TEP)
    for t in tra['tep']:
        assert t['url'] == f'http://testserver/api/v1/tho/ban-rust/{ban}/tep/{t["ten"]}'
        tai = tho.get(t['url'])
        assert tai.status_code == 200 and tai.content == TEP[t['ten']] and hashlib.sha256(tai.content).hexdigest() == t['sha256']
        assert tai.headers['content-type'] == 'application/octet-stream'
        assert tai.headers['cache-control'] == 'private, no-store'      # #1034: bộ nhị phân thợ tải có khóa không đệm
    k = tho.get(f'/api/v1/tho/ban-rust/{ban}/tep/SHA256SUMS').content
    assert hashlib.sha256(k).hexdigest() == tra['dau']
    assert may_khach.get('/api/v1/tho/ban-rust', headers=admin).json() == tra
    for duong in (f'/api/v1/tho/ban-rust/{ban}/tep/khac.exe', f'/api/v1/tho/ban-rust/{"0" * 12}/tep/banin.exe',
                  f'/api/v1/tho/ban-rust/{ban}/tep/HIEN_TAI', '/api/v1/tho/ban-rust/..%2F/tep/banin.exe'):
        assert tho.get(duong).status_code == 404, duong
    # khóa thợ chỉ được thêm đúng hai tuyến này: gói mã (mã nguồn đã biên dịch) vẫn đóng
    assert (tho.get('/api/v1/goi-ma/BaNin').status_code, tho.get('/api/v1/goi-ma/BaNin').json()['ma']) == (403, 'khong_du_quyen')


def test_chi_quan_tri_va_may_tho(may_khach, vao, kho_bo):
    ban = phat(kho_bo)
    assert may_khach.get('/api/v1/tho/ban-rust').status_code == 401
    assert may_khach.get(f'/api/v1/tho/ban-rust/{ban}/tep/banin.exe').status_code == 401
    nv = vao('nv@gmail.com')
    assert may_khach.get('/api/v1/tho/ban-rust', headers=nv).status_code == 403
    assert may_khach.get(f'/api/v1/tho/ban-rust/{ban}/tep/banin.exe', headers=nv).status_code == 403


def test_hai_tuyen_trong_tuyen_cua_tho():
    from trung_tam.xac_thuc import WORKER_ROUTE
    assert {('GET', '/api/v1/tho/ban-rust'), ('GET', '/api/v1/tho/ban-rust/{ban}/tep/{ten}')} <= WORKER_ROUTE
    mod = (ROOT / 'rust/crates/may_chu/src/tep/mod.rs').read_text('utf-8')
    for d in ('/api/v1/tho/ban-rust', '/api/v1/tho/ban-rust/{chu}/tep/{chu}'):
        assert re.search(rf'tuyen_tep!\("{re.escape(d)}",\s*[\w:]+,\s*true\)', mod), d          # cửa Rust: cho_tho


def test_bo_tho_khop_rust_yml_va_crate():
    yml = (ROOT / '.github/workflows/rust.yml').read_text('utf-8')
    m = re.search(r"foreach \(\$t in ([^)]*)\) \{ Copy-Item", yml)
    assert m, 'rust.yml không có bước gói bộ máy thợ'
    assert sorted([*re.findall(r"'([^']+)'", m[1]), 'NGUON']) == sorted(phat_hanh_tho.WORKER_BUNDLE)
    assert 'banin-rust-windows-$($cay.Substring(0, 12))' in yml and phat_hanh_tho.WORKER_BUNDLE_NAME == 'banin-rust-windows-{}'
    cap_nhat = (ROOT / 'rust/crates/tho/src/cap_nhat.rs').read_text('utf-8')
    assert re.search(r'CAN: \[&str; 2\] = \["banin-tho\.exe", "banin-tho-nen\.exe"\]', cap_nhat) and ban_tho.REQUIRED == ('banin-tho.exe', 'banin-tho-nen.exe')
    assert set(ban_tho.REQUIRED) <= set(phat_hanh_tho.WORKER_BUNDLE)
    # mọi .exe của bộ là nhị phân thật của workspace (gói cài banin-cai cùng crate tho — 28/11/2026)
    ten_bin = set(re.findall(r'name = "([\w-]+)"', (ROOT / 'rust/crates/tho/Cargo.toml').read_text('utf-8')))
    assert {'banin-tho', 'banin-tho-nen', 'banin-cai'} <= ten_bin and 'banin-cai.exe' in phat_hanh_tho.WORKER_BUNDLE


def _pe(machine=0x8664):
    """Đầu tệp PE tối thiểu (MZ, e_lfanew = 0x40, PE\\0\\0, Machine)."""
    b = bytearray(0x80)
    b[:2], b[0x3c], b[0x40:0x44], b[0x44:0x46] = b'MZ', 0x40, b'PE\0\0', machine.to_bytes(2, 'little')
    return bytes(b)


@pytest.fixture
def khoa_ky(tmp_path, monkeypatch):
    """Khóa ký thử sinh tại chỗ, đặt vào biến BANIN_KHOA_KY_THO → khóa công khai (32 byte)."""
    p = tmp_path / 'khoa' / 'ky.pem'
    cong = phat_hanh_tho.generate_key(p)
    monkeypatch.setenv(phat_hanh_tho.SIGNING_KEY_BOUNDARY, str(p))
    return cong


def _bo_ci(d, cay, sua=None, cong=b''):
    """Thư mục dạng artifact banin-rust-windows-<…> của rust.yml; nhị phân = đầu PE x86_64 + tên + khóa công khai nhúng `cong` (hex)."""
    tep = {t: _pe() + f' {t} '.encode() + cong.hex().encode() for t in phat_hanh_tho.WORKER_BUNDLE if t != 'NGUON'}
    tep['NGUON'] = f'commit={"c" * 40}\ncay_rust={cay}\nchay=9\n'.encode()
    if sua:
        sua(tep)
    d.mkdir()
    for t, b in tep.items():
        (d / t).write_bytes(b)
    (d / 'SHA256SUMS').write_bytes(ke(tep))
    return d


def _cay():
    return subprocess.run(['git', 'rev-parse', 'HEAD:rust'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def test_phat_chi_in_kiem_bo_roi_in_lenh(tmp_path, capsys, khoa_ky):
    bo = _bo_ci(tmp_path / 'bo', _cay(), cong=khoa_ky)
    assert phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k', '--bo', str(bo), '--chi-in']) == 0
    ra = capsys.readouterr().out
    m = re.search(r'Bộ máy thợ ([0-9a-f]{12}): commit cccccccccccc, cây rust/ \w{12}, windows-x86_64, ký bằng khóa (\w{16})', ra)
    assert m and m[2] == phat_hanh_tho.fingerprint(khoa_ky), ra
    ban = m[1]
    assert ban != hashlib.sha256((bo / 'SHA256SUMS').read_bytes()).hexdigest()[:12], 'bản = sha256 của SHA256SUMS ĐÃ thêm hai tệp ký'
    assert sorted(p.name for p in bo.iterdir()) == sorted([*phat_hanh_tho.WORKER_BUNDLE, 'SHA256SUMS']), 'không ghi gì vào thư mục --bo'
    assert f'ubuntu@may:{phat_hanh_tho.PACKAGE}' in ra
    lenh = phat_hanh_tho.server_command(ban)
    # kiểm lại sha256 trên máy chủ TRƯỚC khi đặt bộ và đổi CURRENT; CURRENT đổi bằng mv (một bước)
    assert lenh.index('sha256sum -c') < lenh.index(f'sudo mv {phat_hanh_tho.FOLDER}/ban_tho/{ban}.moi') < lenh.index('/HIEN_TAI.moi /')
    assert f"grep -v '/{ban}$'" in lenh


@pytest.mark.parametrize('ten, sua, cau', [
    ('thieu', lambda t: t.pop('banin-ocr.exe'), 'thiếu banin-ocr.exe'),
    ('them', lambda t: t.update({'thua.exe': b'x'}), 'phải có đúng'),
    ('khong_nhung_khoa_tho', lambda t: t.update({'banin-tho.exe': _pe() + b'tho'}), 'banin-tho.exe của bộ không nhúng khóa công khai'),
    ('khong_nhung_khoa_cai', lambda t: t.update({'banin-cai.exe': b'MZ cai'}), 'banin-cai.exe của bộ không nhúng khóa công khai'),
    ('khong_phai_pe', lambda t: t.update({'banin-tho.exe': t['banin-tho.exe'][0x80:]}), 'không phải nhị phân Windows (PE)'),
])
def test_phat_tu_choi_bo_lech(tmp_path, capsys, ten, sua, cau, khoa_ky):
    bo = _bo_ci(tmp_path / 'bo', _cay(), sua, cong=khoa_ky)
    kq = phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k', '--bo', str(bo), '--chi-in'])
    assert isinstance(kq, str) and cau in kq and 'Chưa đưa gì lên' in kq
    assert 'scp' not in capsys.readouterr().out


def test_phat_tu_choi_sai_cay_va_sai_sha(tmp_path, khoa_ky):
    bo = _bo_ci(tmp_path / 'a', 'f' * 40)
    assert 'không khớp' in phat_hanh_tho.main(['m', '--khoa', 'k', '--bo', str(bo), '--chi-in'])
    bo = _bo_ci(tmp_path / 'b', _cay())
    (bo / 'banin.exe').write_bytes(b'bi sua')
    assert 'lệch sha256' in phat_hanh_tho.main(['m', '--khoa', 'k', '--bo', str(bo), '--chi-in'])


RUN_DUNG = {'id': 51, 'event': 'workflow_dispatch', 'head_branch': 'main', 'path': '.github/workflows/rust.yml', 'repository': {'id': 1},
            'head_repository': {'id': 1}, 'head_sha': 'c' * 40, 'status': 'completed', 'conclusion': 'success'}


@pytest.mark.parametrize('sua, cau', [
    ({'status': 'in_progress', 'conclusion': None}, 'chưa xong'),
    ({'conclusion': 'failure'}, 'kết luận failure'),
    ({'conclusion': 'cancelled'}, 'kết luận cancelled'),
    ({'event': 'pull_request'}, 'không phải push / chạy tay trên main'),
])
def test_chi_phat_bo_cua_luot_ci_thanh_cong(sua, cau, tmp_path, monkeypatch, capsys, khoa_ky):
    """Artifact Windows tải lên ở cuối job máy chạy riêng, nhưng job khác của cùng lượt (ARM64, Oracle) có thể hỏng / bị hủy / còn chạy:
    phat_hanh_tho chỉ nhận lượt đã xong với kết luận success (góp ý rà soát #782); không tải, không chép gì."""
    from trung_tam.trien_khai import dua_len
    from trung_tam.trien_khai.phat_hanh_tho import check_run_done
    check_run_done(RUN_DUNG)
    with pytest.raises(dua_len.BrokenBundle, match=cau):
        check_run_done({**RUN_DUNG, **sua})
    goi, that = [], dua_len.run

    def gia(lenh, **kw):
        goi.append(lenh)
        if lenh[0] == 'git':
            return that(lenh, **kw)
        if lenh[:2] == ['gh', 'api'] and any('actions/artifacts' in x for x in lenh):
            wr = {'id': 51, 'head_branch': 'main', 'head_repository_id': 1, 'repository_id': 1}
            return subprocess.CompletedProcess(lenh, 0, json.dumps({'artifacts': [{'workflow_run': wr, 'created_at': 'x'}]}), '')
        if lenh[:2] == ['gh', 'api']:
            return subprocess.CompletedProcess(lenh, 0, json.dumps({**RUN_DUNG, **sua}), '')
        raise AssertionError(f'không được gọi {lenh}')
    monkeypatch.setattr(dua_len, 'run', gia)
    kq = phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k'])
    assert isinstance(kq, str) and cau in kq and 'Chưa đưa gì lên' in kq, kq
    assert not any(x[:3] == ['gh', 'run', 'download'] or x[0] in ('scp', 'ssh') for x in goi)


def test_sinh_khoa_ky_va_van_tay(tmp_path, capsys):
    """--sinh-khoa-ky: tệp PEM mới, quyền chỉ người chạy, không ghi đè; in khóa công khai + dấu vân tay + dòng cho khoa_ky.txt, không bao giờ
    in khóa bí mật. --van-tay-khoa-ky in lại đúng khóa công khai đó."""
    from cryptography.hazmat.primitives import serialization
    p = tmp_path / 'may quan tri' / 'khoa_ky.pem'
    assert phat_hanh_tho.main(['--sinh-khoa-ky', '--khoa-ky', str(p)]) == 0
    ra = capsys.readouterr().out
    k = phat_hanh_tho.read_signing_key(p)
    cong = phat_hanh_tho.public(k)
    bi_mat = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    assert cong.hex() in ra and phat_hanh_tho.fingerprint(cong) in ra
    assert bi_mat.hex() not in ra and 'PRIVATE' not in ra and p.read_text('ascii').splitlines()[1] not in ra
    dong = [d for d in ra.splitlines() if d.startswith(cong.hex() + '  ')]
    assert len(dong) == 1 and dong[0].split()[1] == phat_hanh_tho.fingerprint(cong)
    if os.name == 'nt':
        acl = subprocess.run(['icacls', str(p)], capture_output=True).stdout.decode('oem', 'replace')
        assert '(I)' not in acl, acl                    # bỏ quyền thừa kế từ thư mục cha
        assert phat_hanh_tho.empty_group_readable(p) == set()
        capsys.readouterr()
        phat_hanh_tho.read_signing_key(p)
        assert 'Cảnh báo' not in capsys.readouterr().err
        # nhóm Users đọc được (kiểm chéo #912): đọc khóa vẫn được nhưng cảnh báo
        subprocess.run(['icacls', str(p), '/grant', '*S-1-5-32-545:R'], capture_output=True, check=True)
        assert phat_hanh_tho.empty_group_readable(p) == {'S-1-5-32-545'}
        phat_hanh_tho.read_signing_key(p)
        assert 'Cảnh báo: khóa ký' in capsys.readouterr().err
        subprocess.run(['icacls', str(p), '/remove:g', '*S-1-5-32-545'], capture_output=True, check=True)
    else:
        assert p.stat().st_mode & 0o077 == 0
    truoc = p.read_bytes()
    kq = phat_hanh_tho.main(['--sinh-khoa-ky', '--khoa-ky', str(p)])
    assert isinstance(kq, str) and 'đã có' in kq and p.read_bytes() == truoc
    assert phat_hanh_tho.main(['--van-tay-khoa-ky', '--khoa-ky', str(p)]) == 0
    ra = capsys.readouterr().out
    assert cong.hex() in ra and bi_mat.hex() not in ra and 'PRIVATE' not in ra
    for la, cau in ((tmp_path / 'khong_co.pem', 'không thấy khóa ký'), (tmp_path / 'la.pem', 'không đọc được')):
        if 'la' in la.name:
            la.write_text('-----BEGIN PRIVATE KEY-----\nxx\n-----END PRIVATE KEY-----\n', encoding='ascii')
        kq = phat_hanh_tho.main(['--van-tay-khoa-ky', '--khoa-ky', str(la)])
        assert isinstance(kq, str) and cau in kq, kq
    # phát mà không có tham số máy chủ: báo lỗi dùng
    with pytest.raises(SystemExit):
        phat_hanh_tho.main(['--khoa-ky', str(p)])


def test_ky_bo_khop_dang_may_tho_doc(tmp_path, khoa_ky):
    """Bộ đã ký: chỉ chép tệp của bộ CI, KE_KHAI đúng dạng cap_nhat/ky.rs (kiểu máy, số phát hành, commit, sha256 từng tệp của bộ CI),
    chữ ký Ed25519 hex kiểm được bằng khóa công khai, SHA256SUMS = bản CI + hai dòng; máy chủ phát hai tệp ký như tệp thường của bộ."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    bo = _bo_ci(tmp_path / 'bo', _cay(), cong=khoa_ky)
    (bo / 'rac.txt').write_bytes(b'khong thuoc bo')
    ke_ci = (bo / 'SHA256SUMS').read_bytes()
    ke = ban_tho.read_plan(ke_ci)
    k = phat_hanh_tho.read_signing_key(os.environ[phat_hanh_tho.SIGNING_KEY_BOUNDARY])
    assert phat_hanh_tho.machine_type((bo / 'banin-tho.exe').read_bytes()) == 'windows-x86_64'
    assert phat_hanh_tho.machine_type(_pe(0xaa64)) == 'windows-aarch64'
    assert phat_hanh_tho.machine_type(_pe(0x1234)) is None and phat_hanh_tho.machine_type(b'MZ') is None
    d = tmp_path / 'phat'
    moi = phat_hanh_tho.sign_bundle(bo, d, k, ke, 'windows-x86_64', 1764400000, 'c' * 40)
    kk = (d / 'KE_KHAI').read_bytes()
    assert kk.decode('ascii').splitlines() == ['banin-tho-ke-khai 1', 'kieu_may=windows-x86_64', 'phat=1764400000', f'commit={"c" * 40}',
                                              *(f'tep={sha}  {ten}' for ten, sha in ke.items())]
    sig = (d / 'KE_KHAI.sig').read_bytes()
    assert re.fullmatch(rb'[0-9a-f]{128}', sig)
    Ed25519PublicKey.from_public_bytes(khoa_ky).verify(bytes.fromhex(sig.decode()), kk)
    assert moi == ke_ci + f'{hashlib.sha256(kk).hexdigest()}  KE_KHAI\n{hashlib.sha256(sig).hexdigest()}  KE_KHAI.sig\n'.encode()
    assert (d / 'SHA256SUMS').read_bytes() == moi and not (d / 'rac.txt').exists()
    assert phat_hanh_tho.manifest({}, 'windows-x86_64', 1, 'không-hex').endswith(b'commit=\n')
    # máy chủ: bộ đã ký đặt vào ban_tho/<bản>/ thì hai tệp ký nằm trong danh sách phát
    ban = hashlib.sha256(moi).hexdigest()[:12]
    goc = tmp_path / 'goi_ma'
    (goc / 'ban_tho').mkdir(parents=True)
    d.rename(goc / 'ban_tho' / ban)
    (goc / 'ban_tho' / 'HIEN_TAI').write_text(ban, encoding='ascii')
    mo_ta, tep = ban_tho.read_bundle(str(goc))
    assert mo_ta['ban'] == ban and {'KE_KHAI', 'KE_KHAI.sig'} <= set(tep)
