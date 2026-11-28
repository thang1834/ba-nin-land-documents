"""Kiểm chéo #787 (28/11/2026) + ba góp ý rà soát trên `rust/crates/tho/src/cai.rs` — nhị phân `banin-cai` thật với máy chủ giả của
tests/test_banin_cai.py (LOCALAPPDATA tạm, tác vụ tên thử, khóa ở mục Credential Manager của đúng địa chỉ máy chủ giả — xóa sau test):
1. `--may-chu` http:// tới máy khác (hay địa chỉ kèm tên đăng nhập) → từ chối trước khi gửi mã ghép; http://localhost vẫn cài được.
2. `go`: tác vụ còn mà không gỡ được → dừng, chưa xóa khóa / tệp nào; thư mục cài không còn banin-tho.exe thì bộ cài tự gỡ tác vụ.
3. `go` chạy từ chính `banin-cai.exe` trong thư mục cài ở Ổ ĐĨA KHÁC thư mục tạm (hay thư mục tạm hỏng): vẫn gỡ hết.
Cần nhị phân: BANIN_THO_RUST=<banin-tho.exe> có banin-tho-nen.exe và banin-cai.exe cùng thư mục."""

import os
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_banin_cai import KHOA, MA, PHIEN, ROOT, MayChuGia, _bo, _cai_dat, _chay, bin_dir, moi_truong  # noqa: F401 — bin_dir, moi_truong là fixture

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='máy thợ chạy trên Windows')


@pytest.mark.parametrize('dia_chi', ['http://192.0.2.1:8600', 'http://example.invalid/', 'http://127.0.0.1@example.invalid',
                                     'http://localhost.example.invalid', 'https://nguoi:mat@example.invalid', 'ftp://127.0.0.1', 'example.invalid'])
def test_tu_choi_kenh_khong_ma_hoa_truoc_khi_gui_ma_ghep(tmp_path, bin_dir, moi_truong, dia_chi):
    env, _ = moi_truong
    dau = time.monotonic()
    ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', dia_chi, '--ma-ghep', MA * 5, '--goc', str(ROOT), '--khong-tu-chay'], env)
    assert ma == 1 and 'https://' in ra and 'kênh không mã hóa' in ra, ra
    assert MA * 5 not in ra, 'mã ghép không được in ra'
    assert time.monotonic() - dau < 10, 'phải từ chối ngay, không thử nối'
    assert not _cai_dat(tmp_path).exists()


def test_http_localhost_van_cai_duoc(tmp_path, bin_dir, moi_truong):
    env, dich = moi_truong
    bo = _bo(bin_dir)
    ms = MayChuGia(bo)
    url = ms.url.replace('127.0.0.1', 'localhost')
    dich.append(url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', url, '--ma-ghep', MA, '--goc', str(ROOT), '--khong-tu-chay'], env)
        assert ma == 0, ra
        assert (_cai_dat(tmp_path) / 'banin-tho.exe').read_bytes() == bo['banin-tho.exe']
        ma, ra = _chay(_cai_dat(tmp_path) / 'banin-cai.exe', ['go'], env)
        assert ma == 0 and 'Đã xóa khóa thợ' in ra, ra
    finally:
        ms.dong()


def test_go_dung_khi_tac_vu_con_ma_khong_go_duoc(tmp_path, bin_dir, moi_truong):
    """Tác vụ (tên thử) đã đăng ký; banin-tho.exe trong thư mục cài bị thay bằng chương trình luôn thoát mã lỗi (như go-tu-chay hỏng):
    `go` dừng, chưa xóa khóa / tệp nào. Bỏ hẳn banin-tho.exe: bộ cài tự gỡ tác vụ rồi gỡ hết."""
    env, dich = moi_truong
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    tac_vu = env['BANIN_THO_TAC_VU']
    d = _cai_dat(tmp_path)

    def co_tac_vu():
        return subprocess.run(['schtasks', '/Query', '/TN', tac_vu], capture_output=True).returncode == 0
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT)], env)
        if ma != 0 and 'Task Scheduler' in ra:
            _chay(bin_dir / 'banin-cai.exe', ['go', '--thu-muc', str(d)], env)
            pytest.skip(f'máy này không cho đăng ký tác vụ Task Scheduler: {ra[-300:]}')
        assert ma == 0 and co_tac_vu(), ra
        truoc = sorted(f.name for f in d.iterdir())
        shutil.copyfile(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'find.exe', d / 'banin-tho.exe')
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['go', '--thu-muc', str(d)], env)
        assert ma == 1 and 'Không gỡ được tác vụ' in ra and 'chưa xóa gì' in ra, ra
        assert 'Đã xóa khóa thợ' not in ra and co_tac_vu()
        assert sorted(f.name for f in d.iterdir()) == truoc, 'tác vụ còn thì không xóa tệp nào'
        (d / 'banin-tho.exe').unlink()
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['go', '--thu-muc', str(d)], env)
        assert ma == 0 and 'Đã xóa khóa thợ' in ra, ra            # khóa còn nguyên tới lúc này
        assert not co_tac_vu() and not d.exists()
    finally:
        ms.dong()


def _o_khac(goc):
    """Một ổ đĩa cố định khác ổ của `goc` mà tạo được thư mục → thư mục thử trên ổ đó (None khi máy chỉ có một ổ)."""
    for c in string.ascii_uppercase:
        if c == Path(goc).drive[:1].upper() or not os.path.isdir(f'{c}:\\'):
            continue
        d = Path(f'{c}:\\') / f'banin-kc-thu-{os.getpid()}'
        try:
            d.mkdir()
        except OSError:
            continue
        return d
    return None


@pytest.mark.parametrize('cach', ['o_khac', 'tam_hong'])
def test_go_bang_ban_da_cai_khi_khong_doi_ten_duoc_sang_thu_muc_tam(tmp_path, bin_dir, moi_truong, cach):
    """`banin-cai.exe` của thư mục cài tự gỡ: thư mục tạm ở ổ khác (đổi tên không qua ổ được) hay không dùng được → dời sang cạnh thư
    mục cài, vẫn xóa khóa + mọi tệp của bộ, thoát mã 0."""
    env, dich = moi_truong
    env = dict(env)
    if cach == 'o_khac':
        goc = _o_khac(tmp_path)
        if goc is None:
            pytest.skip('máy chỉ có một ổ đĩa')
    else:
        goc = tmp_path / 'noi_cai'
        goc.mkdir()
        env['TEMP'] = env['TMP'] = str(tmp_path / 'khong_co')
    d = goc / 'cai'
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT), '--thu-muc', str(d),
                                                    '--khong-tu-chay'], env)
        assert ma == 0 and (d / 'banin-cai.exe').is_file(), ra
        (d / 'cua_nguoi_dung.txt').write_text('giữ', encoding='utf-8')
        ma, ra = _chay(d / 'banin-cai.exe', ['go', '--thu-muc', str(d)], env, cwd=tmp_path)
        assert ma == 0 and 'Đã xóa khóa thợ' in ra and 'Đã gỡ máy thợ' in ra, ra
        assert [f.name for f in d.iterdir()] == ['cua_nguoi_dung.txt'], 'gỡ hết tệp của bộ, kể cả banin-cai.exe đang chạy'
        doi = [f.name for f in goc.iterdir() if f.name.startswith('banin-cai-go-')]
        assert len(doi) == 1, (doi, ra)                              # bản đang chạy dời sang cạnh thư mục cài (cùng ổ)
        assert doi[0] in ra
    finally:
        ms.dong()
        if cach == 'o_khac':
            for _ in range(20):                                      # banin-cai vừa thoát còn giữ tệp một lúc
                shutil.rmtree(goc, ignore_errors=True)
                if not goc.exists():
                    break
                time.sleep(0.3)


@pytest.mark.parametrize('buoc', ['thu', 'luu'])
def test_khong_luu_duoc_khoa_thi_khong_in_khoa(tmp_path, bin_dir, moi_truong, buoc):
    """Credential Manager không ghi được (giả lập bằng BANIN_CAI_THU_CRED): `thu` — hỏng ngay lần thử, chưa gửi mã ghép, chưa cấp khóa;
    `luu` — khóa vừa cấp không lưu được: KHÔNG in khóa, thu hồi thiết bị vừa cấp bằng phiên tạm rồi mới đăng xuất, không tải / cài gì."""
    env, dich = moi_truong
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT), '--khong-tu-chay'],
                       {**env, 'BANIN_CAI_THU_CRED': buoc})
    finally:
        ms.dong()
    assert ma == 1 and 'Credential Manager' in ra and '--in-khoa' in ra, ra
    assert KHOA not in ra and PHIEN not in ra and MA not in ra, ra
    assert not _cai_dat(tmp_path).exists()
    if buoc == 'thu':
        assert ms.vet == [] and 'chưa gửi mã ghép' in ra
    else:
        assert ms.duong() == ['/api/v1/dang-nhap/ma-ghep', '/api/v1/quan-tri/may-tho', '/api/v1/quan-tri/thiet-bi/11/thu-hoi', '/api/v1/dang-xuat']
        assert ms.vet[2][:3] == ('POST', '/api/v1/quan-tri/thiet-bi/11/thu-hoi', f'Bearer {PHIEN}') and 'đã thu hồi trên máy chủ' in ra


def _khong_lo(ra, tmp_path):
    """Khóa thợ / phiên tạm không nằm trong đầu ra, cũng không nằm trong tệp nào bộ cài hay máy thợ ghi (cai_dat.json, nhật ký, bộ đệm)."""
    for bi_mat in (KHOA, PHIEN):
        assert bi_mat not in ra, ra
        for f in (tmp_path / 'may').rglob('*'):
            if f.is_file():
                b = f.read_bytes()
                assert bi_mat.encode() not in b and bi_mat.encode('utf-16-le') not in b, f


def test_khoa_khong_lot_ra_dau_ra_tep_hay_tac_vu(tmp_path, bin_dir, moi_truong):
    """Mọi nhánh: tải sai sha256 sau khi đã cấp khóa, máy chủ chưa phát, cài đủ có đăng ký tác vụ, cài lại bằng khóa đã lưu, máy thợ vừa
    cài chạy một lượt, gỡ — khóa thợ và phiên tạm không in ra, không ghi vào tệp, không nằm trong dòng lệnh / XML của tác vụ."""
    env, dich = moi_truong
    cai = bin_dir / 'banin-cai.exe'
    for kw in ({'sai': 'banin.exe'}, {'phat': False}):
        ms = MayChuGia(_bo(bin_dir), **kw)
        dich.append(ms.url)
        try:
            ma, ra = _chay(cai, ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT), '--khong-tu-chay'], env)
        finally:
            ms.dong()
        assert ma == 1, ra
        _khong_lo(ra, tmp_path)
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    d = _cai_dat(tmp_path)
    try:
        ma, ra = _chay(cai, ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT)], env)
        if ma != 0 and 'Task Scheduler' in ra:
            _khong_lo(ra, tmp_path)
            _chay(cai, ['go', '--thu-muc', str(d)], env)
            pytest.skip(f'máy này không cho đăng ký tác vụ Task Scheduler: {ra[-300:]}')
        assert ma == 0, ra
        _khong_lo(ra, tmp_path)
        xml = subprocess.run(['schtasks', '/Query', '/TN', env['BANIN_THO_TAC_VU'], '/XML'], capture_output=True).stdout
        assert xml and KHOA.encode() not in xml and KHOA.encode('utf-16-le') not in xml
        ma, ra = _chay(cai, ['cai', '--may-chu', ms.url, '--goc', str(ROOT)], env)                 # cài lại bằng khóa đã lưu
        assert ma == 0, ra
        _khong_lo(ra, tmp_path)
        ma, ra = _chay(d / 'banin-tho.exe', ['chay', '--may-chu', ms.url, '--loai', 'doc_ban_do', '--mot-lan'], env)
        assert ma == 0, ra
        _khong_lo(ra, tmp_path)
        ma, ra = _chay(d / 'banin-cai.exe', ['go'], env)
        assert ma == 0, ra
        _khong_lo(ra, tmp_path)
    finally:
        ms.dong()


def test_in_khoa_chi_khi_them_co(tmp_path, bin_dir, moi_truong):
    """--in-khoa (cùng cờ với `banin-tho dang-ky`): không đụng Credential Manager (ở đây giả lập là không ghi được), khóa hiện ĐÚNG một
    lần kèm câu dặn, không thu hồi gì, bộ nhị phân vẫn cài; không có cờ thì khóa không bao giờ ra màn hình (các test trên)."""
    env, dich = moi_truong
    cai = bin_dir / 'banin-cai.exe'
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    d = _cai_dat(tmp_path)
    try:
        ma, ra = _chay(cai, ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT), '--khong-tu-chay', '--in-khoa'],
                       {**env, 'BANIN_CAI_THU_CRED': 'thu'})
        assert ma == 0, ra
        assert ra.count(KHOA) == 1 and 'Khóa chỉ hiện lần này' in ra and 'TRUNG_TAM_KHOA_THO' in ra and PHIEN not in ra, ra
        assert 'thiết bị số 11' in ra and not [p for p in ms.duong() if 'thu-hoi' in p]
        assert (d / 'banin-tho.exe').is_file() and KHOA not in (d / 'cai_dat.json').read_text('utf-8')
        # khóa không nằm trong Credential Manager: cài lại không --ma-ghep báo chưa có khóa; đặt biến môi trường thì máy thợ chạy được
        ma, ra = _chay(cai, ['cai', '--may-chu', ms.url, '--goc', str(ROOT), '--khong-tu-chay'], env)
        assert ma == 1 and 'chưa có khóa thợ' in ra, ra
        ma, ra = _chay(d / 'banin-tho.exe', ['chay', '--may-chu', ms.url, '--loai', 'doc_ban_do', '--mot-lan'], {**env, 'TRUNG_TAM_KHOA_THO': KHOA})
        assert ma == 0 and KHOA not in ra, ra
        ma, ra = _chay(d / 'banin-cai.exe', ['go', '--may-chu', ms.url], env)
        assert ma == 0 and 'không có khóa thợ' in ra, ra
    finally:
        ms.dong()
    # cờ chỉ có nghĩa khi cấp khóa mới
    for args in (['cai', '--may-chu', ms.url, '--in-khoa'], ['go', '--in-khoa']):
        ma, ra = _chay(cai, args, env)
        assert ma == 2 and '--in-khoa' in ra, ra
