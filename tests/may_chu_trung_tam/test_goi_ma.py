"""Gói mã của thư mục Bá Nin để app cập nhật (trung_tam/goi_ma.py, trung_tam/routers/goi_ma.py, trung_tam/trien_khai/phat_hanh_goi.py
— phần không cần mạng)."""

import dataclasses
import hashlib
import json
import zipfile

import pytest

from trung_tam import goi_ma
from trung_tam.trien_khai import phat_hanh_goi

PHIEN_BAN = 'Mã nguồn: abc1234 2026-11-15\nDựng: 15/11/2026 20:00\nPython: 3.13.14\nNuitka: 4.3.1\n'


def zip_goi(duong, phien_ban=PHIEN_BAN, goc='BaNin', thu_vien=('fastapi-0.120.0',), them=None):
    """Gói giả cùng dạng dong_goi.py dựng: một thư mục gốc, PHIEN_BAN.txt, python/, scripts/, ui/web/dist, data/templates."""
    tep = {'PHIEN_BAN.txt': phien_ban, 'chay_giao_dien.bat': 'rem', 'scripts/may_chu_giao_dien.py': 'vo', 'scripts/a.pyd': 'ma may',
           'ui/web/dist/index.html': '<html>', 'data/templates/mau.xlsx': 'mau', 'python/python.exe': 'exe', 'python/python313.dll': 'dll',
           'python/Lib/os.py': 'os', 'python/Lib/__pycache__/os.cpython-313.pyc': 'pyc'}
    for tv in thu_vien:
        tep[f'python/Lib/site-packages/{tv}.dist-info/METADATA'] = tv
    tep.update(them or {})
    with zipfile.ZipFile(duong, 'w') as z:
        for ten, noi_dung in tep.items():
            z.writestr(f'{goc}/{ten}', noi_dung)
    return duong


def test_dau_trung_chu_config():
    import sys
    from conftest import ROOT
    sys.path.insert(0, str(ROOT / 'scripts'))
    import config
    for ten_goi, ten_config in (('REVIEW_ONLY_STAMP', 'REVIEW_ONLY_MARKER'), ('RENAME_ONLY_STAMP', 'RENAME_ONLY_MARKER'),
                                ('NO_OCR_STAMP', 'NO_OCR_MARKER')):
        assert getattr(goi_ma, ten_goi) == getattr(config, ten_config), ten_config


def test_dau_ghi_san_khi_dong_goi_khop_dau_khi_tach(tmp_path):
    """dong_goi.py ghi python/DAU_GOI.txt từ thư mục gói; tach_goi tính lại từ ZIP (có cả file dấu đó) — hai bên phải ra cùng dấu,
    để máy cài tay từ ZIP cập nhật lần đầu khỏi tải lại python/."""
    zp = zip_goi(tmp_path / 'g.zip')
    with zipfile.ZipFile(zp) as z:
        z.extractall(tmp_path / 'giai')
    goc = tmp_path / 'giai' / 'BaNin'
    dau = goi_ma.python_stamp_folder(goc)
    (goc / goi_ma.PYTHON_STAMP_NAME).write_text(dau + '\n', encoding='utf-8')
    assert goi_ma.python_stamp_folder(goc) == dau          # file dấu không tính vào dấu
    co_dau = zip_goi(tmp_path / 'h.zip', them={goi_ma.PYTHON_STAMP_NAME: dau + '\n'})
    ra = tmp_path / 'ra'
    ra.mkdir()
    assert goi_ma.split_package(co_dau, ra)['python']['dau'] == dau


@pytest.mark.parametrize('them, loai', [
    ('Chế độ: máy (làm trên data\\ của máy này)\n', 'BaNin'),
    ('', 'BaNin_Drive'),
    ('Chế độ: máy …\nBản: không chạy OCR (…)\n', 'BaNin_KhongOCR'),
    ('Bản: không chạy OCR (…)\n', 'BaNin_KhongOCR_Drive'),
    ('Bản: chỉ Rà soát OCR (đọc data\\ trên máy)\n', 'BaNin_RaSoat'),
    ('Bản: chỉ Đổi tên theo mã GCN (…)\n', 'BaNin_DoiTen'),
])
def test_loai_goi_theo_dong_dau(them, loai):
    assert goi_ma.package_kind(PHIEN_BAN + them) == loai
    assert goi_ma.KIND.fullmatch(loai)


def test_ma_nguon():
    assert goi_ma.source_code(PHIEN_BAN) == 'abc1234 2026-11-15'
    assert goi_ma.source_code('Dựng: hôm nay\n') == ''


def test_tach_goi_hai_tep_bo_tien_to_goc(tmp_path):
    mo_ta = goi_ma.split_package(zip_goi(tmp_path / 'BaNin_20261115_abc1234.zip', PHIEN_BAN + 'Chế độ: máy\n'), tmp_path)
    assert mo_ta['loai'] == 'BaNin' and mo_ta['ma_nguon'] == 'abc1234 2026-11-15'
    with zipfile.ZipFile(tmp_path / mo_ta['ma']['tep']) as z:
        assert sorted(z.namelist()) == ['PHIEN_BAN.txt', 'chay_giao_dien.bat', 'data/templates/mau.xlsx', 'scripts/a.pyd',
                                        'scripts/may_chu_giao_dien.py', 'ui/web/dist/index.html']
    with zipfile.ZipFile(tmp_path / mo_ta['python']['tep']) as z:
        ten = z.namelist()
        assert all(t.startswith('python/') for t in ten) and z.read(goi_ma.PYTHON_STAMP_NAME).decode().strip() == mo_ta['python']['dau']
    for phan in ('ma', 'python'):
        tep = tmp_path / mo_ta[phan]['tep']
        assert mo_ta[phan]['sha256'] == goi_ma.file_sha256(tep) and mo_ta[phan]['co'] == tep.stat().st_size
        with zipfile.ZipFile(tep) as z:           # cả hai tệp phải nén (gói thật: python/ 656 MB không nén → ~230 MB nén)
            assert {m.compress_type for m in z.infolist()} == {zipfile.ZIP_DEFLATED}, phan


def test_dau_python_chi_doi_khi_doi_python_hoac_thu_vien(tmp_path):
    def dau(**kw):
        return goi_ma.split_package(zip_goi(tmp_path / f'g{len(list(tmp_path.iterdir()))}.zip', **kw), tmp_path)['python']['dau']
    goc = dau()
    # dựng lại cùng thư viện (mã khác, .pyc khác) → cùng dấu: app không tải lại python/
    assert dau(phien_ban=PHIEN_BAN.replace('abc1234', 'def5678'), them={'python/Lib/__pycache__/os.cpython-313.pyc': 'pyc khác'}) == goc
    assert dau(thu_vien=('fastapi-0.121.0',)) != goc
    assert dau(them={'python/python313.dll': 'dll mới hơn'}) != goc


def test_tach_goi_tu_choi_goi_la(tmp_path):
    hai_goc = zip_goi(tmp_path / 'g.zip')
    with zipfile.ZipFile(hai_goc, 'a') as z:
        z.writestr('Khac/x.txt', 'x')
    with pytest.raises(goi_ma.PackageError, match='đúng một thư mục gốc'):
        goi_ma.split_package(hai_goc, tmp_path)
    with pytest.raises(goi_ma.PackageError, match='Mã nguồn'):
        goi_ma.split_package(zip_goi(tmp_path / 'h.zip', phien_ban='Dựng: hôm nay\n'), tmp_path)


def test_tach_goi_tu_choi_symlink_va_ten_trung(tmp_path):
    """#1029: mục symlink / tên trùng (kể cả khác hoa/thường) trong gói phát hành bị từ chối trước khi ghi tệp tách nào,
    như ingest.check_zip / tho.giai_nen — không thành tệp thường mang nội dung đích, không ghi đè nhau trên Windows."""
    trung = zip_goi(tmp_path / 'trung.zip')
    with zipfile.ZipFile(trung, 'a') as z:
        z.writestr('BaNin/SCRIPTS/A.PYD', 'ma khac')          # trùng scripts/a.pyd không phân biệt hoa/thường
    with pytest.raises(goi_ma.PackageError, match='tên trùng'):
        goi_ma.split_package(trung, tmp_path)
    lap = zip_goi(tmp_path / 'lap.zip')
    with zipfile.ZipFile(lap, 'a') as z:
        z.writestr('BaNin/scripts/a.pyd', 'ma khac')
    with pytest.raises(goi_ma.PackageError, match='tên trùng'):
        goi_ma.split_package(lap, tmp_path)
    lien_ket = zip_goi(tmp_path / 'lien_ket.zip')
    with zipfile.ZipFile(lien_ket, 'a') as z:
        muc = zipfile.ZipInfo('BaNin/scripts/lien_ket.py')
        muc.create_system = 3                                  # Unix: mode ở 16 bit cao external_attr
        muc.external_attr = 0o120777 << 16
        z.writestr(muc, '/etc/passwd')
    with pytest.raises(goi_ma.PackageError, match='symlink'):
        goi_ma.split_package(lien_ket, tmp_path)
    assert not list(tmp_path.glob('ma_*.zip')) and not list(tmp_path.glob('python_*.zip'))


def test_tach_goi_tu_choi_goi_mac(tmp_path):
    duong = tmp_path / 'mac.zip'
    with zipfile.ZipFile(duong, 'w') as z:
        z.writestr('BaNin_RaSoat/PHIEN_BAN.txt', PHIEN_BAN)
        z.writestr('BaNin_RaSoat/scripts/a.py', 'x')
    with pytest.raises(goi_ma.PackageError, match='python.exe'):
        goi_ma.split_package(duong, tmp_path)


def phat(thu_muc_phat, tmp_path, phien_ban=PHIEN_BAN + 'Chế độ: máy\n', them=None):
    """Phát hành một gói giả vào thư mục phát hành như phat_hanh_goi.py chép lên máy chủ → goi.json."""
    tam = tmp_path / 'tam'
    tam.mkdir(exist_ok=True)
    mo_ta = goi_ma.split_package(zip_goi(tmp_path / 'goc.zip', phien_ban, them=them), tam)
    tt = phat_hanh_goi.create_package_json(mo_ta, {'ma': 'KY-MA', 'python': 'KY-PY', 'rust': 'KY-RUST'}, 'Sửa trang Rà soát')
    dich = thu_muc_phat / tt['loai']
    dich.mkdir(parents=True, exist_ok=True)
    for phan in phat_hanh_goi.part_of(tt):
        (tam / tt[phan]['tep']).replace(dich / tt[phan]['tep'])
    (dich / goi_ma.NAME_PACKAGE_JSON).write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    return tt


def test_doc_goi_chi_khi_du_tep(tmp_path):
    goc = tmp_path / 'phat'
    assert goi_ma.read_package('', 'BaNin') is None and goi_ma.read_package(str(goc), 'BaNin') is None
    tt = phat(goc, tmp_path)
    doc, tep = goi_ma.read_package(str(goc), 'BaNin')
    assert doc == tt and set(tep) == {tt['ma']['tep'], tt['python']['tep']}
    assert goi_ma.read_package(str(goc), '../BaNin') is None and goi_ma.read_package(str(goc), 'Khac') is None
    (goc / 'BaNin' / tt['python']['tep']).unlink()
    assert goi_ma.read_package(str(goc), 'BaNin') is None


@pytest.fixture
def kho_goi(app_thu, tmp_path, goc_may_chu):
    goc = goc_may_chu / 'phat'
    app_thu.state.config = dataclasses.replace(app_thu.state.config, package_dir=str(goc))
    return phat(goc, tmp_path)


def test_phai_dang_nhap(may_khach, kho_goi):
    assert may_khach.get('/api/v1/goi-ma/BaNin').status_code == 401
    assert may_khach.get(f"/api/v1/goi-ma/BaNin/tep/{kho_goi['ma']['tep']}").status_code == 401


def test_dang_nhap_thi_nhan_mo_ta_va_tai_duoc(may_khach, vao, kho_goi, tmp_path):
    h = vao('tho@example.com')
    r = may_khach.get('/api/v1/goi-ma/BaNin', headers=h)
    assert r.status_code == 200, r.text
    tra = r.json()
    assert {k: tra[k] for k in ('loai', 'ma_nguon', 'phien_ban_sha', 'ghi_chu')} == {k: kho_goi[k] for k in ('loai', 'ma_nguon', 'phien_ban_sha', 'ghi_chu')}
    assert tra['ma']['chu_ky'] == 'KY-MA' and tra['python']['chu_ky'] == 'KY-PY' and tra['python']['dau'] == kho_goi['python']['dau']
    assert tra['ma']['url'] == f"http://testserver/api/v1/goi-ma/BaNin/tep/{kho_goi['ma']['tep']}"
    tai = may_khach.get(tra['ma']['url'], headers=h)
    assert tai.status_code == 200 and len(tai.content) == kho_goi['ma']['co']
    assert tai.headers['cache-control'] == 'private, no-store'          # #1034: gói mã tải có đăng nhập không đệm
    assert may_khach.get('/api/v1/goi-ma/BaNin/tep/khac.zip', headers=h).status_code == 404
    assert may_khach.get('/api/v1/goi-ma/BaNin_Drive', headers=h).json()['ma'] == 'khong_co'


def test_app_cu_bi_chan_o_tuyen_khac_van_lay_duoc_goi(app_thu, may_khach, vao, kho_goi):
    h = vao('tho@example.com')
    app_thu.state.config = dataclasses.replace(app_thu.state.config, min_app_version=200)
    cu = {**h, 'X-BaNin-Ban': '100'}
    assert may_khach.get('/api/v1/toi', headers=cu).status_code == 426
    assert may_khach.get('/api/v1/goi-ma/BaNin', headers=cu).status_code == 200


# ------------------------------------------------------------------ nhị phân Rust (bin/, 24/11/2026)
def nhi_phan_gia(ten=('banin.exe', 'banin-tho.exe')):
    """bin/<tên> giả + bin/SHA256.txt khớp — như dong_goi.kem_rust ghi."""
    tep = {f'bin/{t}': f'MZ nhị phân {t}' for t in ten}
    ke = {t: hashlib.sha256(tep[f'bin/{t}'].encode()).hexdigest() for t in ten}
    tep[goi_ma.NAME_RUST_MANIFEST] = goi_ma.write_rust_manifest(ke)
    return tep


def test_tach_goi_co_nhi_phan_rust_thanh_phan_rieng(tmp_path):
    them = nhi_phan_gia()
    mo_ta = goi_ma.split_package(zip_goi(tmp_path / 'g.zip', PHIEN_BAN + 'Chế độ: máy\n', them=them), tmp_path)
    with zipfile.ZipFile(tmp_path / mo_ta['ma']['tep']) as z:
        assert not [t for t in z.namelist() if t.startswith('bin/')]       # app 0.6.x chỉ chép phần mã: không đụng exe đang chạy
    with zipfile.ZipFile(tmp_path / mo_ta['rust']['tep']) as z:
        assert sorted(z.namelist()) == ['bin/SHA256.txt', 'bin/banin-tho.exe', 'bin/banin.exe']
        assert {m.compress_type for m in z.infolist()} == {zipfile.ZIP_DEFLATED}
        assert z.read('bin/banin.exe') == them['bin/banin.exe'].encode()
    r = mo_ta['rust']
    assert r['dau'] == hashlib.sha256(them[goi_ma.NAME_RUST_MANIFEST].encode()).hexdigest() and r['tep'] == f"rust_{r['dau'][:12]}.zip"
    assert r['sha256'] == goi_ma.file_sha256(tmp_path / r['tep']) and r['co'] == (tmp_path / r['tep']).stat().st_size
    # gói không có bin/: như cũ, không có phần rust
    assert 'rust' not in goi_ma.split_package(zip_goi(tmp_path / 'h.zip'), tmp_path)


@pytest.mark.parametrize('sua, cau', [
    (lambda t: t.update({'bin/banin.exe': 'MZ bị sửa'}), 'bin/banin.exe sai mã kiểm'),
    (lambda t: t.pop(goi_ma.NAME_RUST_MANIFEST), 'không có bin/SHA256.txt'),
    (lambda t: t.update({'bin/thua.exe': 'x'}), 'không khớp bin/SHA256.txt: bin/thua.exe'),
    (lambda t: t.pop('bin/banin-tho.exe'), 'không khớp bin/SHA256.txt: bin/banin-tho.exe'),
    (lambda t: t.update({goi_ma.NAME_RUST_MANIFEST: 'abc  banin.exe\n'}), 'dòng lạ'),
    (lambda t: t.update({goi_ma.NAME_RUST_MANIFEST: ''}), 'trống'),
    (lambda t: t.update({goi_ma.NAME_RUST_MANIFEST: t[goi_ma.NAME_RUST_MANIFEST] * 2}), 'dòng lạ'),
    (lambda t: t.update({goi_ma.NAME_RUST_MANIFEST: t[goi_ma.NAME_RUST_MANIFEST] + '0' * 64 + '  Banin.exe\n'}), 'dòng lạ'),   # trùng khác hoa/thường (#1029)
])
def test_tach_goi_tu_choi_nhi_phan_rust_sai(tmp_path, sua, cau):
    them = nhi_phan_gia()
    sua(them)
    with pytest.raises(goi_ma.PackageError, match=cau):
        goi_ma.split_package(zip_goi(tmp_path / 'g.zip', them=them), tmp_path)


def test_doc_goi_va_tuyen_co_phan_rust(tmp_path, app_thu, may_khach, vao, goc_may_chu):
    goc = goc_may_chu / 'phat'
    app_thu.state.config = dataclasses.replace(app_thu.state.config, package_dir=str(goc))
    tt = phat(goc, tmp_path, them=nhi_phan_gia())
    doc, tep = goi_ma.read_package(str(goc), 'BaNin')
    assert set(tep) == {tt[p]['tep'] for p in ('ma', 'python', 'rust')}
    h = vao('tho@example.com')
    tra = may_khach.get('/api/v1/goi-ma/BaNin', headers=h).json()
    assert tra['rust']['chu_ky'] == 'KY-RUST' and tra['rust']['dau'] == tt['rust']['dau'] and 'dau' not in tra['ma']
    tai = may_khach.get(tra['rust']['url'], headers=h)
    assert tai.status_code == 200 and len(tai.content) == tt['rust']['co']
    (goc / 'BaNin' / tt['rust']['tep']).unlink()         # thiếu tệp goi.json ghi → không phát
    assert goi_ma.read_package(str(goc), 'BaNin') is None
