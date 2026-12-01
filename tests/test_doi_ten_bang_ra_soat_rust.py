"""So bản Python và bản Rust của scripts/doi_ten_bang_ra_soat.py ↔ `banin doi-ten-bang-ra-soat` (rust/README.md mục Công cụ một lần) trên
cùng cây data/ giả (GTDD_DATA_ROOT / --data-root trỏ vào thư mục tạm): cùng mã thoát, dòng in, cây file sau khi chạy — chạy thử và --chay,
mọi địa bàn và --dia-ban, các phiên bỏ qua (không theo thôn, đã có tên mới, đang mở trong Excel), tham số sai, --help. data/ không có:
bản Rust nhường (mã 75, chưa in gì), script bật BANIN_LENH_RUST chạy tiếp bản Python.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/<release|debug>/banin; `cargo build -p banin --bin banin`);
không có thì bỏ qua."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
SCRIPT = GOC / 'scripts' / 'doi_ten_bang_ra_soat.py'
TEN = 'banin.exe' if os.name == 'nt' else 'banin'


def _nhi_phan():
    ung = [os.environ.get('BANIN_LENH_RUST_TEP')]
    ung += [Path(g) / k / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _nhi_phan()
pytestmark = pytest.mark.skipif(BANIN is None, reason='chưa dựng nhị phân banin (cargo build -p banin --bin banin trong rust/)')


def _phien(dot, ma, don_vi=None, bang=True):
    d = dot / ma
    d.mkdir(parents=True)
    (d / 'manifest.json').write_text(json.dumps({'don_vi': don_vi} if don_vi else {}, ensure_ascii=False), encoding='utf-8')
    if bang:
        (d / 'ra_soat.xlsx').write_bytes(b'x')
    return d


def _cay(goc):
    """data/ giả: hai địa bàn có dot/, một thư mục hệ thống (bỏ qua), một xã không có dot/."""
    data = goc / 'data'
    dot = data / 'bac_ninh' / 'cam_ly' / 'dot'
    _phien(dot, 'ocr_an_duc', 'An Đức')
    _phien(dot, 'ddk_vu_xa', 'Vũ Xá')
    _phien(dot, 'phien_cu')                                         # không theo thôn: giữ tên
    (_phien(dot, 'ocr_cho_sa', 'Chợ Sa') / 'Rà soát Chợ Sa.xlsx').write_bytes(b'y')         # đã có tên mới
    (_phien(dot, 'ocr_tam_kieu', 'Tam Kiều') / '~$ra_soat.xlsx').write_bytes(b'')           # đang mở trong Excel
    _phien(dot, 'ocr_khong_bang', 'Đông', bang=False)
    (dot / 'ghi_chu.txt').write_text('không phải phiên', encoding='utf-8')
    _phien(data / 'bac_ninh' / 'viet_yen' / 'dot', 'ocr_x', ' A/B:  c ')                    # ký tự cấm trong tên file → dấu cách
    _phien(data / '_he_thong' / 'x' / 'dot', 'ocr_y', 'Y')
    (data / 'ha_noi' / 'dong_da').mkdir(parents=True)
    (data / 'ha_noi' / 'tep.txt').write_text('', encoding='utf-8')
    return data


def _tep(goc):
    return sorted(p.relative_to(goc).as_posix() for p in goc.rglob('*') if p.is_file())


def _chay(ban, goc, *doi_so, them=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH', 'GTDD_DIA_BAN'))}
    e.update({'GTDD_DATA_ROOT': str(goc), 'BANIN_GOC': str(GOC), 'PYTHONIOENCODING': 'utf-8', **(them or {})})
    lenh = [BANIN, 'doi-ten-bang-ra-soat', *doi_so] if ban == 'rust' else [sys.executable, '-X', 'utf8', str(SCRIPT), *doi_so]
    p = subprocess.run(lenh, cwd=GOC, env=e, capture_output=True, text=True, encoding='utf-8', timeout=120)
    return p.returncode, p.stdout, p.stderr


def _hai_ban(tmp_path, *doi_so):
    """Chạy hai bản trên hai bản chép của cùng cây → {bản: (mã, stdout, cây file)}."""
    kq = {}
    for ban in ('python', 'rust'):
        goc = tmp_path / ban
        _cay(goc)
        ma, ra, loi = _chay(ban, goc, *(a.replace('<goc>', str(goc)) for a in doi_so))
        kq[ban] = (ma, ra.replace(str(goc), '<goc>'), _tep(goc))
        assert ma == 0, loi
    return kq


@pytest.mark.parametrize('doi_so', [(), ('--chay',), ('--dia-ban', 'bac_ninh/viet_yen', '--chay'), ('--dia-ban', 'khong/co'),
                                    ('--data-root', '<goc>/data', '--chay'), ('--dia-ban', '', '--chay')])
def test_hai_ban_cung_dong_in_cung_cay(tmp_path, doi_so):
    kq = _hai_ban(tmp_path, *doi_so)
    assert kq['python'] == kq['rust']


def test_chay_doi_ten_dung_phien(tmp_path):
    ma, ra, cay = _hai_ban(tmp_path, '--chay')['rust']
    assert 'data/bac_ninh/cam_ly/dot/ocr_an_duc/Rà soát An Đức.xlsx' in cay
    assert 'data/bac_ninh/cam_ly/dot/ddk_vu_xa/Đơn ĐKĐĐ Vũ Xá.xlsx' in cay
    assert 'data/bac_ninh/viet_yen/dot/ocr_x/Rà soát A B c.xlsx' in cay
    for giu in ('phien_cu', 'ocr_cho_sa', 'ocr_tam_kieu'):
        assert f'data/bac_ninh/cam_ly/dot/{giu}/ra_soat.xlsx' in cay
    assert 'data/_he_thong/x/dot/ocr_y/ra_soat.xlsx' in cay
    assert ra.splitlines()[-1] == 'Đã đổi 3 bảng, giữ 3.'


def test_chay_thu_nhac_them_chay(tmp_path):
    _, ra, _ = _hai_ban(tmp_path)['rust']
    assert ra.splitlines()[-1] == 'Sẽ đổi 3 bảng, giữ 3. Thêm --chay để đổi thật.'
    assert '  → bac_ninh/cam_ly/ocr_an_duc: ra_soat.xlsx → Rà soát An Đức.xlsx' in ra.splitlines()


def test_tham_so_sai_va_giup_do(tmp_path):
    for ban in ('python', 'rust'):
        ma, _, loi = _chay(ban, tmp_path, '--khong-co')
        assert ma == 2 and 'unrecognized arguments: --khong-co' in loi
        ma, ra, _ = _chay(ban, tmp_path, '--help')
        assert ma == 0 and all(t in ra for t in ('--dia-ban', '--data-root', '--chay'))


def test_khong_co_data_thi_nhuong(tmp_path):
    ghi = tmp_path / 'nhuong.txt'
    ma, ra, _ = _chay('rust', tmp_path / 'trong', them={'BANIN_LENH_NHUONG': str(ghi)})
    assert ma == 75 and ra == '' and ghi.read_text(encoding='utf-8').startswith('doi-ten-bang-ra-soat\t')
    # script bật bản Rust: Rust nhường → bản Python chạy tiếp (data/ không có: FileNotFoundError như trước)
    ghi.unlink()
    ma, _, loi = _chay('python', tmp_path / 'trong', them={'BANIN_LENH_RUST': 'doi-ten-bang-ra-soat', 'BANIN_LENH_RUST_TEP': BANIN,
                                                         'BANIN_LENH_NHUONG': str(ghi)})
    assert ma == 1 and 'FileNotFoundError' in loi.strip().splitlines()[-1] and ghi.is_file()    # đã gọi bản Rust trước


def test_script_bat_ban_rust(tmp_path):
    goc = tmp_path / 'g'
    _cay(goc)
    ma, ra, loi = _chay('python', goc, '--chay', them={'BANIN_LENH_RUST': 'doi-ten-bang-ra-soat', 'BANIN_LENH_RUST_TEP': BANIN})
    assert ma == 0 and ra.splitlines()[-1] == 'Đã đổi 3 bảng, giữ 3.', loi
    assert 'data/bac_ninh/cam_ly/dot/ocr_an_duc/Rà soát An Đức.xlsx' in _tep(goc)


@pytest.mark.skipif(sys.platform != 'win32', reason='file đang mở chặn đổi tên chỉ trên Windows')
def test_doi_ten_loi_giua_chung_ma_1(tmp_path):
    """Bảng đang bị chương trình khác giữ (không cho xóa / đổi tên): phiên trước đã đổi, tới phiên này dừng mã 1 — PermissionError như
    traceback của bản Python —, phiên sau chưa đụng."""
    kq = {}
    for ban in ('python', 'rust'):
        goc = tmp_path / ban
        _cay(goc)
        giu = open(goc / 'data' / 'bac_ninh' / 'cam_ly' / 'dot' / 'ocr_an_duc' / 'ra_soat.xlsx', 'rb')       # noqa: SIM115
        try:
            ma, ra, loi = _chay(ban, goc, '--chay')
        finally:
            giu.close()
        kq[ban] = (ma, ra, loi.strip().splitlines()[-1].split(':')[0], _tep(goc))
    assert kq['python'] == kq['rust']
    ma, ra, loai, cay = kq['rust']
    assert ma == 1 and loai == 'PermissionError' and ra == '  ✓ bac_ninh/cam_ly/ddk_vu_xa: ra_soat.xlsx → Đơn ĐKĐĐ Vũ Xá.xlsx\n'
    assert 'data/bac_ninh/cam_ly/dot/ocr_an_duc/ra_soat.xlsx' in cay and 'data/bac_ninh/viet_yen/dot/ocr_x/ra_soat.xlsx' in cay


def test_duong_dan_co_dau(tmp_path):
    kq = _hai_ban(tmp_path / 'Dữ liệu Bá Nin thử', '--chay')
    assert kq['python'] == kq['rust'] and kq['rust'][1].splitlines()[-1] == 'Đã đổi 3 bảng, giữ 3.'
