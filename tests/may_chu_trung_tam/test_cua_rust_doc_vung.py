"""Khoanh vùng đọc mã bìa qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_doc_vung.rs — GĐ G của docs/ke-hoach-rust.md):
`POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/doc-vung` chạy `banin-ocr --vung` (crate `ocr`) trên máy chủ.

Cùng dữ liệu gieo (ảnh bìa giả có số phát hành vẽ bằng phông Arial trong kho tệp), cùng chuỗi yêu cầu chạy hai lượt — thẳng máy chủ Python
(RapidOCR của Python), rồi qua cửa (`rust ghi *`, BANIN_CUA_OCR* trỏ banin-ocr + onnxruntime + mô hình rapidocr của gói Python đang cài) —
so từng trả lời: mã đọc ra (văn bản), mã lỗi / câu lỗi, ai trả lời (`x-banin-cua`). Bước bản Rust phải nhường (trang có góc nắn, trang GT,
tệp không có trên đĩa, thân pydantic tự đổi kiểu) mong = 'python'. Cửa chưa đặt BANIN_CUA_OCR* → nhường; đặt mà onnxruntime không nạp
được → 409 khong_rapidocr. Không ghi CSDL (so ảnh chụp bảng).

Bỏ qua khi chưa dựng banin-may-chu / banin-ocr (`cargo build -p may_chu -p ocr`), thiếu rapidocr / onnxruntime / phông Arial, hay chế độ
HTTP thật."""

import hashlib
import io
import os
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import _anh, _bo_dem, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_

TUYEN = {('POST', '/api/v1/tiep-nhan/{id}/trang/{id}/doc-vung')}        # test_cua_rust_ghi.py: tuyến này phủ ở file này
GOC_DU_AN = Path(__file__).resolve().parents[2]
def _phong():
    win = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts' / 'arial.ttf'
    if win.exists():
        return win
    for du_phong in (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
                     Path('/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf')):
        if du_phong.exists():
            return du_phong
    return win


PHONG = _phong()
EXE = '.exe' if os.name == 'nt' else ''


def _banin_ocr():
    ung = [os.environ.get('BANIN_OCR_TEP')]
    ung += [Path(g) / k / f'banin-ocr{EXE}' for g in (os.environ.get('CARGO_TARGET_DIR'), GOC_DU_AN / 'rust' / 'target') if g
            for k in ('release', 'debug')]
    return next((str(Path(u).resolve()) for u in ung if u and os.path.isfile(u)), None)


def _ort_mo_hinh():
    """(thư viện onnxruntime, thư mục mô hình rapidocr) của gói Python đang cài; thiếu → None."""
    try:
        import rapidocr
        import ocr_rust
    except ImportError:
        return None
    ort = ocr_rust._ort_library()
    mo_hinh = Path(rapidocr.__file__).parent / 'models'
    return (ort, str(mo_hinh.resolve())) if ort and mo_hinh.is_dir() else None


def bia(ma, xoay_luu=0):
    """Bìa GCN giả 1240 × 1754 (số phát hành góc dưới phải như mẫu 2009) → JPEG; xoay_luu: ảnh lưu đã xoay ngược chiều kim đồng hồ
    (trang có `xoay` = xoay_luu thì hiện ra đứng lại)."""
    im = Image.new('RGB', (1240, 1754), 'white')
    v = ImageDraw.Draw(im)
    v.text((110, 160), 'GIẤY CHỨNG NHẬN', fill='black', font=ImageFont.truetype(str(PHONG), 80))
    v.text((110, 320), 'QUYỀN SỬ DỤNG ĐẤT', fill='black', font=ImageFont.truetype(str(PHONG), 52))
    v.text((640, 1400), ma, fill='black', font=ImageFont.truetype(str(PHONG), 66))
    if xoay_luu:
        im = im.rotate(xoay_luu, expand=True)
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=92)
    return b.getvalue()


VUNG = [0.5, 0.78, 0.95, 0.86]                   # quanh số phát hành của bia()
ANH = [bia('AA 00305474'), bia('CS 12345678', 90), bia('BĐ 654321'), bia('AA 00305474', 270)]
MAT = hashlib.sha256(b'tep khong con tren dia').hexdigest()
GOC = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]

pytestmark = [
    pytest.mark.skipif(not PHONG.is_file(), reason='thiếu phông Arial để vẽ bìa giả'),
    pytest.mark.skipif(_ort_mo_hinh() is None, reason='thiếu rapidocr / onnxruntime của Python'),
]


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + ba cửa Rust cùng CSDL thử và kho tệp: có OCR, chưa đặt OCR, OCR hỏng (onnxruntime sai)."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if not _banin_ocr():
        pytest.skip('chưa dựng banin-ocr (cargo build -p ocr --bin banin-ocr trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_doc_vung')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.kho.mkdir()
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    ort, mo_hinh = _ort_mo_hinh()
    ocr = {'BANIN_CUA_OCR': _banin_ocr(), 'BANIN_CUA_OCR_ORT': ort, 'BANIN_CUA_OCR_MO_HINH': mo_hinh}
    cum = http_that.CumMayChu(tm)
    m.ds_cua = []
    bo_dem_dau = _bo_dem(engine_thu)
    cu_rapidocr = os.environ.get('BANIN_THU_RAPIDOCR')
    os.environ['BANIN_THU_RAPIDOCR'] = '1'                    # may_chu_thu.py: máy chủ Python thử đọc bằng RapidOCR thật
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=180, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        ghi = {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}
        la = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'whoami.exe')       # chương trình thoát lỗi ≠ 2
        cac = {'rs': {**ghi, **ocr}, 'rs_chua': ghi, 'rs_hong': {**ghi, **ocr, 'BANIN_CUA_OCR_ORT': str(tm / 'khong_co_onnxruntime.dll')},
               'rs_khong_co': {**ghi, **ocr, 'BANIN_CUA_OCR': str(tm / f'khong_co_banin_ocr{EXE}')}, 'rs_la': {**ghi, **ocr, 'BANIN_CUA_OCR': la}}
        for ten, bien in cac.items():
            c = Cua(m.cong_py, bien, tm / f'cua_{ten}.log')
            m.ds_cua.append(c)
            setattr(m, ten, httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=180, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)))
        yield m
        for k in ('py', *cac):
            getattr(m, k).close()
    finally:
        if cu_rapidocr is None:
            os.environ.pop('BANIN_THU_RAPIDOCR', None)
        else:
            os.environ['BANIN_THU_RAPIDOCR'] = cu_rapidocr
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _gieo_doc_vung(m):
    """_gieo của test_cua_rust_ghi + hồ sơ tiếp nhận có bìa giả trong kho tệp (đứng, xoay 90 / 270, có góc, trang GT, tệp mất)."""
    for p in sorted(m.kho.rglob('*'), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    c = _gieo(m)
    cu = func.now() - timedelta(hours=1)
    with sessionmaker_(m) as p:
        tep = []
        for du_lieu in ANH:
            sha = hashlib.sha256(du_lieu).hexdigest()
            f = m.kho / sha[:2] / sha[2:4] / sha
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(du_lieu)
            t = M.FileRecord(sha256=sha, co=len(du_lieu))
            p.add(t)
            p.flush()
            tep.append(t)
        mat = M.FileRecord(sha256=MAT, co=9)
        p.add(mat)
        p.flush()
        h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=TN.today(), thon='Alpha', trang_thai='dang_chup', nguoi_dung_id=c['id_nv'],
                     ten_thiet_bi='Máy', tao_luc=cu, sua_luc=cu)
        p.add(h)
        p.flush()
        c['hs'] = h.id
        for j, (loai, stt, t, kw) in enumerate((('GCN', 1, tep[0], {}), ('GCN', 2, tep[1], {'xoay': 90}), ('GCN', 3, tep[2], {}),
                                                ('GCN', 4, tep[3], {'xoay': 270}), ('GCN', 5, tep[0], {'goc': GOC}),
                                                ('GT', 1, tep[0], {}), ('GCN', 6, mat, {}))):
            tr = M.IntakePage(ho_so_id=h.id, loai=loai, stt=stt, tep_id=t.id, rong=1240, cao=1754, xoay=kw.get('xoay', 0), goc=kw.get('goc'),
                           canh_bao=[], tao_luc=cu)
            p.add(tr)
            p.flush()
            c[f't{j}'] = tr.id
        h2 = M.IntakeDossier(dia_ban_id=c['db0'], ngay=TN.today(), thon='Alpha', trang_thai='dang_chup', nguoi_dung_id=c['id_nv'],
                      ten_thiet_bi='Máy', tao_luc=cu, sua_luc=cu)
        p.add(h2)
        p.flush()
        c['hs2'] = h2.id
        h3 = M.IntakeDossier(dia_ban_id=c['db2'], ngay=TN.today(), thon='Alpha', trang_thai='dang_chup', nguoi_dung_id=c['id_admin'],
                      ten_thiet_bi='Máy', tao_luc=cu, sua_luc=cu)
        p.add(h3)
        p.flush()
        c['hs3'] = h3.id
        p.add(M.IntakePage(ho_so_id=h3.id, loai='GCN', stt=1, tep_id=tep[0].id, rong=1240, cao=1754, xoay=0, canh_bao=[], tao_luc=cu))
        p.commit()
    return c


DV = '/api/v1/tiep-nhan/{hs}/trang/{t}/doc-vung'


def _dv(hs='{hs}', t='{t0}'):
    return DV.replace('{hs}', hs).replace('{t}', t)


# (tên, người, đường, thân, ai trả lời qua cửa có OCR)
BUOC = [
    ('dung', 'nv', _dv(), {'vung': VUNG}, 'rust'),
    ('so_nguyen', 'nv', _dv(), {'vung': [0, 0, 1, 1]}, 'rust'),
    ('ngoai_bien', 'nv', _dv(), {'vung': [0.5, 0.78, 1.7, 0.86]}, 'rust'),            # kẹp về 0–1
    ('nguoc', 'nv', _dv(), {'vung': [0.95, 0.86, 0.5, 0.78]}, 'rust'),
    ('khong_chu', 'nv', _dv(), {'vung': [0.1, 0.6, 0.4, 0.7]}, 'rust'),
    ('xoay_90', 'nv', _dv(t='{t1}'), {'vung': VUNG}, 'rust'),
    ('ma_d', 'nv', _dv(t='{t2}'), {'vung': VUNG}, 'rust'),
    ('xoay_270', 'nv', _dv(t='{t3}'), {'vung': VUNG}, 'rust'),
    ('quyen_xem', 'xem', _dv(), {'vung': VUNG}, 'rust'),
    ('nho_ngang', 'nv', _dv(), {'vung': [0.5, 0.78, 0.505, 0.86]}, 'rust'),
    ('nho_doc', 'nv', _dv(), {'vung': [0.5, 0.78, 0.95, 0.782]}, 'rust'),
    ('trang_khac_ho_so', 'nv', _dv(hs='{hs2}'), {'vung': VUNG}, 'rust'),
    ('trang_khong_co', 'nv', _dv(t='999999'), {'vung': VUNG}, 'rust'),
    ('ho_so_khong_co', 'nv', _dv(hs='999999'), {'vung': VUNG}, 'rust'),
    ('khong_quyen', 'nv2', _dv(), {'vung': VUNG}, 'rust'),
    ('dia_ban_khac', 'nv', _dv(hs='{hs3}', t='1'), {'vung': VUNG}, 'rust'),
    ('thieu_vung', 'nv', _dv(), {}, 'rust'),
    ('vung_null', 'nv', _dv(), {'vung': None}, 'rust'),
    ('vung_3', 'nv', _dv(), {'vung': [0.1, 0.2, 0.3]}, 'rust'),
    ('vung_5', 'nv', _dv(), {'vung': [0.1, 0.2, 0.3, 0.4, 0.5]}, 'rust'),
    ('vung_chu', 'nv', _dv(), {'vung': ['0.5', 0.78, 0.95, 0.86]}, 'python'),
    ('vung_dict', 'nv', _dv(), {'vung': {'a': 1}}, 'python'),
    ('nan', 'nv', _dv(t='{t4}'), {'vung': VUNG}, 'python'),
    ('gt', 'nv', _dv(t='{t5}'), {'vung': VUNG}, 'python'),
    ('tep_mat', 'nv', _dv(t='{t6}'), {'vung': VUNG}, 'python'),
    ('chua_dang_nhap', None, _dv(), {'vung': VUNG}, 'rust'),
]


def _chay(m, kh):
    c = _gieo_doc_vung(m)
    ra = []
    for _ten, ai, duong, than, _mong in BUOC:
        duong = duong.replace('{hs}', str(c['hs'])).replace('{hs2}', str(c['hs2'])).replace('{hs3}', str(c['hs3']))
        for j in range(7):
            duong = duong.replace(f'{{t{j}}}', str(c[f't{j}']))
        ra.append(kh.post(duong, headers=c['h'][ai], json=than))
    return ra, _anh(m)


def test_chuoi_doc_vung_trung_ban_python(may):
    ra_py, anh_py = _chay(may, may.py)
    ra_rs, anh_rs = _chay(may, may.rs)
    lech = []
    for (ten, *_, mong), a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, ()):
            lech.append(f'{ten}: {", ".join(kq[:6])} — py {a.status_code} {a.text[:120]} / rs {r.status_code} {r.text[:120]}')
        if (ai := r.headers.get('x-banin-cua', 'python')) != mong:
            lech.append(f'{ten}: {ai} trả lời, mong {mong}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])          # chỉ đọc: không ghi bảng nào
    tra = {b[0]: r for b, r in zip(BUOC, ra_rs)}
    assert tra['dung'].json() == {'ma': 'AA 00305474', 'ung_vien': ['AA 00305474']}
    assert tra['xoay_90'].json()['ma'] == 'CS 12345678' and tra['xoay_270'].json()['ma'] == 'AA 00305474'
    assert tra['khong_chu'].json() == {'ma': '', 'ung_vien': []} and tra['nho_ngang'].status_code == 422


def test_cua_chua_dat_ocr_thi_nhuong(may):
    c = _gieo_doc_vung(may)
    r = may.rs_chua.post(_dv(str(c['hs']), str(c['t0'])), headers=c['h']['nv'], json={'vung': VUNG})
    assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python' and r.json()['ma'] == 'AA 00305474'


def test_ocr_hong_thi_409(may):
    c = _gieo_doc_vung(may)
    r = may.rs_hong.post(_dv(str(c['hs']), str(c['t0'])), headers=c['h']['nv'], json={'vung': VUNG})
    assert r.status_code == 409 and r.headers.get('x-banin-cua') == 'rust'
    assert r.json()['ma'] == 'khong_rapidocr' and 'chưa cài RapidOCR' in r.json()['loi']
    # lỗi thân / quyền vẫn trả trước khi chạy OCR
    assert may.rs_hong.post(_dv(str(c['hs']), str(c['t0'])), headers=c['h']['nv'], json={}).status_code == 422


def test_loi_tien_trinh_con(may):
    """Kiểm chéo #967: chỉ không khởi chạy được / không nạp được onnxruntime (mã thoát 2) mới là 409 khong_rapidocr; tiến trình con
    thoát lỗi khác → nhường Python (bản Python trả đúng câu của nó)."""
    c = _gieo_doc_vung(may)
    duong, h = _dv(str(c['hs']), str(c['t0'])), c['h']['nv']
    r = may.rs_khong_co.post(duong, headers=h, json={'vung': VUNG})
    assert r.status_code == 409 and r.headers.get('x-banin-cua') == 'rust' and r.json()['ma'] == 'khong_rapidocr'
    if os.name == 'nt':
        r = may.rs_la.post(duong, headers=h, json={'vung': VUNG})
        assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python' and r.json()['ma'] == 'AA 00305474'


def test_cau_khop_ban_python():
    chu = (GOC_DU_AN / 'rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_doc_vung.rs').read_text('utf-8')
    goi_y = (GOC_DU_AN / 'scripts/may_chu/goi_y_ma.py').read_text('utf-8')
    tn = (GOC_DU_AN / 'trung_tam/tiep_nhan.py').read_text('utf-8')
    for cau in ('Máy này chưa cài RapidOCR — không đọc mã trong vùng được; gõ mã theo ảnh bìa',):
        assert cau in goi_y and f'"{cau}"' in chu
    for cau in ('Vùng khoanh quá nhỏ — kéo một khung bao quanh số phát hành.', 'Trang này không còn trong hồ sơ — tải lại.'):
        assert cau in tn and f'"{cau}"' in chu
    assert 'abs(x1 - x0) < 0.01 or abs(y1 - y0) < 0.005' in tn and '< 0.01 ||' in chu and '< 0.005' in chu
    # cai_ocr.sh: bảng băm wheel đúng bản ghim của constraints.txt
    sh = (GOC_DU_AN / 'trung_tam/trien_khai/cai_ocr.sh').read_text('utf-8')
    rb = (GOC_DU_AN / 'constraints.txt').read_text('utf-8')
    for goi, bien in (('onnxruntime', 'BAN_BAM_ORT'), ('rapidocr', 'BAN_BAM_OCR')):
        ban = next(d.split('==')[1].strip() for d in rb.splitlines() if d.startswith(f'{goi}=='))
        assert f'{bien}={ban}' in sh, goi
