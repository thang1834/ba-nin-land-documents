"""Bộ nhị phân Rust Windows cho máy thợ tự cập nhật (28/11/2026 — trung_tam/ban_tho.py, routers/goi_ma.py `ban_rust` / `tep_ban_rust`,
trung_tam/trien_khai/phat_hanh_tho.py): đọc bộ đang phát, khóa thợ gọi được đúng hai tuyến này (vẫn không lấy được gói mã), lệnh phát
kiểm bộ trước khi chép. Máy thợ phía nhận: rust/crates/tho/src/cap_nhat.rs (cargo test), tests/test_tho_tu_cap_nhat.py."""

import dataclasses
import hashlib
import json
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
    d = goc / ban_tho.THU_MUC / ban
    d.mkdir(parents=True, exist_ok=True)
    for t, b in tep.items():
        (d / t).write_bytes(b)
    (d / ban_tho.TEN_KE).write_bytes(k)
    if hien_tai:
        (goc / ban_tho.THU_MUC / ban_tho.TEN_HIEN_TAI).write_text(ban + '\n', encoding='ascii')
    return ban


def test_doc_bo_chi_khi_du_tep(tmp_path):
    assert ban_tho.doc_bo('') is None and ban_tho.doc_bo(str(tmp_path)) is None
    ban = phat(tmp_path)
    mo_ta, tep = ban_tho.doc_bo(str(tmp_path))
    assert mo_ta == {'ban': ban, 'dau': hashlib.sha256(ke(TEP)).hexdigest(), 'commit': 'c0ffee', 'cay_rust': 'abc123',
                     'tep': [{'ten': t, 'sha256': hashlib.sha256(b).hexdigest(), 'co': len(b)} for t, b in TEP.items()]}
    assert set(tep) == {*TEP, 'SHA256SUMS'}
    cu = ban
    moi = phat(tmp_path, {**TEP, 'banin.exe': b'MZ banin 2'})
    assert ban_tho.doc_bo(str(tmp_path))[0]['ban'] == moi
    assert ban_tho.doc_bo(str(tmp_path), cu)[0]['ban'] == cu          # bộ cũ còn thì vẫn tải được
    for la in ('../x', 'ABCDEF123456', moi[:11], f'{moi}/'):
        assert ban_tho.doc_bo(str(tmp_path), la) is None, la
    (tmp_path / ban_tho.THU_MUC / moi / 'banin.exe').unlink()
    assert ban_tho.doc_bo(str(tmp_path)) is None


@pytest.mark.parametrize('sua', ['crlf', 'thieu_tho', 'duong_dan', 'lap', 'sai_ban', 'ke_la_ke'])
def test_doc_bo_tu_choi_bo_la(tmp_path, sua):
    ban = phat(tmp_path)
    d = tmp_path / ban_tho.THU_MUC / ban
    k = (d / 'SHA256SUMS').read_bytes()
    k = {'crlf': k.replace(b'\n', b'\r\n'), 'thieu_tho': b''.join(x + b'\n' for x in k.split(b'\n') if x and b'banin-tho.exe' not in x),
         'duong_dan': k + b'a' * 64 + b'  ../x\n', 'lap': k + k.split(b'\n')[0] + b'\n', 'sai_ban': k,
         'ke_la_ke': k + b'a' * 64 + b'  SHA256SUMS\n'}[sua]
    (d / 'SHA256SUMS').write_bytes(k)
    if sua != 'sai_ban':                # HIEN_TAI theo sha256 mới: chỉ còn lỗi dạng của bản kê
        moi = hashlib.sha256(k).hexdigest()[:12]
        d.rename(d.with_name(moi))
        (tmp_path / ban_tho.THU_MUC / 'HIEN_TAI').write_text(moi, encoding='ascii')
    else:
        (d / 'SHA256SUMS').write_bytes(k + b'\n')
    assert ban_tho.doc_bo(str(tmp_path)) is None


@pytest.fixture
def kho_bo(app_thu, goc_may_chu):
    goc = goc_may_chu / 'phat'
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, goi_ma=str(goc))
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
    from trung_tam.xac_thuc import TUYEN_CUA_THO
    assert {('GET', '/api/v1/tho/ban-rust'), ('GET', '/api/v1/tho/ban-rust/{ban}/tep/{ten}')} <= TUYEN_CUA_THO
    mod = (ROOT / 'rust/crates/may_chu/src/tep/mod.rs').read_text('utf-8')
    for d in ('/api/v1/tho/ban-rust', '/api/v1/tho/ban-rust/{chu}/tep/{chu}'):
        assert re.search(rf'tuyen_tep!\("{re.escape(d)}",\s*[\w:]+,\s*true\)', mod), d          # cửa Rust: cho_tho


def test_bo_tho_khop_rust_yml_va_crate():
    yml = (ROOT / '.github/workflows/rust.yml').read_text('utf-8')
    m = re.search(r"foreach \(\$t in ([^)]*)\) \{ Copy-Item", yml)
    assert m, 'rust.yml không có bước gói bộ máy thợ'
    assert sorted([*re.findall(r"'([^']+)'", m[1]), 'NGUON']) == sorted(phat_hanh_tho.BO_THO)
    assert f'banin-rust-windows-$($cay.Substring(0, 12))' in yml and phat_hanh_tho.TEN_BO_THO == 'banin-rust-windows-{}'
    cap_nhat = (ROOT / 'rust/crates/tho/src/cap_nhat.rs').read_text('utf-8')
    assert re.search(r'CAN: \[&str; 2\] = \["banin-tho\.exe", "banin-tho-nen\.exe"\]', cap_nhat) and ban_tho.CAN == ('banin-tho.exe', 'banin-tho-nen.exe')
    assert set(ban_tho.CAN) <= set(phat_hanh_tho.BO_THO)
    # mọi .exe của bộ là nhị phân thật của workspace (gói cài banin-cai cùng crate tho — 28/11/2026)
    ten_bin = set(re.findall(r'name = "([\w-]+)"', (ROOT / 'rust/crates/tho/Cargo.toml').read_text('utf-8')))
    assert {'banin-tho', 'banin-tho-nen', 'banin-cai'} <= ten_bin and 'banin-cai.exe' in phat_hanh_tho.BO_THO


def _bo_ci(d, cay, sua=None):
    """Thư mục dạng artifact banin-rust-windows-<…> của rust.yml."""
    tep = {t: f'MZ {t}'.encode() for t in phat_hanh_tho.BO_THO if t != 'NGUON'}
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


def test_phat_chi_in_kiem_bo_roi_in_lenh(tmp_path, capsys):
    bo = _bo_ci(tmp_path / 'bo', _cay())
    assert phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k', '--bo', str(bo), '--chi-in']) == 0
    ra = capsys.readouterr().out
    ban = hashlib.sha256((bo / 'SHA256SUMS').read_bytes()).hexdigest()[:12]
    assert f'Bộ máy thợ {ban}: commit cccccccccccc' in ra
    assert f'ubuntu@may:{phat_hanh_tho.GOI}' in ra
    lenh = phat_hanh_tho.lenh_may_chu(ban)
    # kiểm lại sha256 trên máy chủ TRƯỚC khi đặt bộ và đổi HIEN_TAI; HIEN_TAI đổi bằng mv (một bước)
    assert lenh.index('sha256sum -c') < lenh.index(f'sudo mv {phat_hanh_tho.THU_MUC}/ban_tho/{ban}.moi') < lenh.index('/HIEN_TAI.moi /')
    assert f"grep -v '/{ban}$'" in lenh


@pytest.mark.parametrize('ten, sua, cau', [
    ('thieu', lambda t: t.pop('banin-ocr.exe'), 'thiếu banin-ocr.exe'),
    ('them', lambda t: t.update({'thua.exe': b'x'}), 'phải có đúng'),
])
def test_phat_tu_choi_bo_lech(tmp_path, capsys, ten, sua, cau):
    bo = _bo_ci(tmp_path / 'bo', _cay(), sua)
    kq = phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k', '--bo', str(bo), '--chi-in'])
    assert isinstance(kq, str) and cau in kq and 'Chưa đưa gì lên' in kq
    assert 'scp' not in capsys.readouterr().out


def test_phat_tu_choi_sai_cay_va_sai_sha(tmp_path):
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
def test_chi_phat_bo_cua_luot_ci_thanh_cong(sua, cau, tmp_path, monkeypatch, capsys):
    """Artifact Windows tải lên ở cuối job máy chạy riêng, nhưng job khác của cùng lượt (ARM64, Oracle) có thể hỏng / bị hủy / còn chạy:
    phat_hanh_tho chỉ nhận lượt đã xong với kết luận success (góp ý rà soát #782); không tải, không chép gì."""
    from trung_tam.trien_khai import dua_len
    from trung_tam.trien_khai.phat_hanh_tho import kiem_lan_chay_xong
    kiem_lan_chay_xong(RUN_DUNG)
    with pytest.raises(dua_len.BoHong, match=cau):
        kiem_lan_chay_xong({**RUN_DUNG, **sua})
    goi, that = [], dua_len.chay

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
    monkeypatch.setattr(dua_len, 'chay', gia)
    kq = phat_hanh_tho.main(['ubuntu@may', '--khoa', 'k'])
    assert isinstance(kq, str) and cau in kq and 'Chưa đưa gì lên' in kq, kq
    assert not any(x[:3] == ['gh', 'run', 'download'] or x[0] in ('scp', 'ssh') for x in goi)
