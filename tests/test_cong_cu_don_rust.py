"""So bản Python và bản Rust của hai công cụ dọn (rust/README.md mục Công cụ một lần): scripts/don_anh_trang.py ↔ `banin don-anh-trang`,
scripts/don_cu.py ↔ `banin don-cu`. Hai bản chạy trên hai bản chép của cùng cây data/ giả (GTDD_DATA_ROOT trỏ vào thư mục tạm, địa bàn
t/p): cùng mã thoát, dòng in, cây file sau khi chạy (don-cu --tu-dong: cùng nhật ký data/_he_thong/don_cu/<năm-tháng>.log, trừ dòng giờ).
Nhường (mã 75, chưa in / ghi gì): don-anh-trang không có pdfium; don-cu --dang-ky-lich / --go-lich, --tu-dong đang bật có ntfy_url.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/<release|debug>/banin; `cargo build -p banin --bin banin`);
không có thì bỏ qua. don-anh-trang đếm trang bằng pdfium của pypdfium2_raw (BANIN_PDFIUM_TEP) — chỉ Windows."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import pdf_gia

GOC = Path(__file__).resolve().parents[1]
TEN = 'banin.exe' if os.name == 'nt' else 'banin'
NGAY = 86400


def _nhi_phan():
    ung = [os.environ.get('BANIN_LENH_RUST_TEP')]
    ung += [Path(g) / k / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _nhi_phan()
pytestmark = pytest.mark.skipif(BANIN is None, reason='chưa dựng nhị phân banin (cargo build -p banin --bin banin trong rust/)')


def _pdfium():
    import pypdfium2_raw
    return str(Path(pypdfium2_raw.__file__).parent / ('pdfium.dll' if os.name == 'nt' else 'libpdfium.so'))


def _chay(ban, lenh, goc, *doi_so, them=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH', 'GTDD_DIA_BAN'))}
    e.update({'GTDD_DATA_ROOT': str(goc), 'BANIN_GOC': str(GOC), 'PYTHONIOENCODING': 'utf-8', 'BANIN_PDFIUM_TEP': _pdfium(),
              **(them or {})})
    script = GOC / 'scripts' / f'{lenh.replace("-", "_")}.py'
    cmd = [BANIN, lenh, *doi_so] if ban == 'rust' else [sys.executable, '-X', 'utf8', str(script), *doi_so]
    p = subprocess.run(cmd, cwd=GOC, env=e, capture_output=True, text=True, encoding='utf-8', timeout=120)
    return p.returncode, p.stdout, p.stderr


def _tep(goc):
    return sorted(p.relative_to(goc).as_posix() for p in goc.rglob('*'))


def _hai_ban(tmp_path, dung_cay, lenh, *doi_so, them=None):
    """Dựng cây cho từng bản rồi chạy → {bản: (mã, stdout, dòng cuối stderr, cây)}."""
    kq = {}
    for ban in ('python', 'rust'):
        goc = tmp_path / ban
        dung_cay(goc)
        ma, ra, loi = _chay(ban, lenh, goc, *doi_so, them=them)
        cuoi = (loi.strip().splitlines() or [''])[-1].replace(str(goc), '<goc>')
        kq[ban] = (ma, ra, cuoi.split('error: ', 1)[-1], _tep(goc))          # parser.error: bỏ tên chương trình đứng trước
    return kq


def _dia_ban(goc, db='t/p'):
    d = goc / 'data' / db
    (d / 'dau_vao').mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- don-anh-trang
def _png(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b'\x89PNG' + b'0' * 100)
    return p


def _cay_anh(goc):
    hs = _dia_ban(goc) / 'dot' / 'p1' / 'ho_so'
    pdf_gia(hs / 'HS1' / 'HS1-GCN.pdf', pages=2)
    for n in (1, 2):
        _png(hs / 'HS1' / f'HS1-GCN_p{n}.png')
    pdf_gia(hs / 'HS2' / 'HS2-GT.pdf', pages=2)
    _png(hs / 'HS2' / 'HS2-GT_p3.png')                          # PDF ít trang hơn
    _png(hs / 'HS2' / 'HS2-GCN_p1.png')                         # không có PDF cùng tên
    (hs / 'HS3').mkdir()
    (hs / 'HS3' / 'HS3-GCN.pdf').write_bytes(b'khong phai pdf')
    _png(hs / 'HS3' / 'HS3-GCN_p1.png')                         # PDF hỏng
    (hs / 'HS1' / 'anh_khac.png').write_bytes(b'x')             # không theo mẫu: không đụng
    p2 = _dia_ban(goc) / 'dot' / 'p2' / 'ho_so' / 'HS9'
    pdf_gia(p2 / 'HS9.pdf')
    _png(p2 / 'HS9_p1.png')
    _png(_dia_ban(goc) / 'dot' / '_bo' / 'ho_so' / 'X' / 'X_p1.png')     # thư mục "_…": không phải phiên
    (_dia_ban(goc) / 'dot' / 'p3').mkdir()
    _pdf_ma_hoa(hs / 'HS4' / 'HS4-GCN.pdf')                     # PDF mã hóa: không mở được khi không có mật khẩu → giữ ảnh
    _png(hs / 'HS4' / 'HS4-GCN_p1.png')


def _pdf_ma_hoa(f):
    import pypdf
    w = pypdf.PdfWriter()
    w.add_blank_page(60, 40)
    w.encrypt('mat-khau-thu')
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, 'wb') as g:
        w.write(g)


can_windows = pytest.mark.skipif(sys.platform != 'win32', reason='bản Rust đếm trang PDF bằng pdfium chỉ trên Windows')


@can_windows
@pytest.mark.parametrize('doi_so', [('--tat-ca', '--thu'), ('--tat-ca',), ('--dot', 'p1'), ('--phien', 'p2', '--thu'),
                                    ('--dot', '', '--tat-ca'), ('--phien=', '--tat-ca'), ('--dot', ''),
                                    ('--dot', 'khong_co'), ('--dot', '../x'), (), ('--dot', 'p1', '--tat-ca')])
def test_don_anh_trang_hai_ban(tmp_path, doi_so):
    kq = _hai_ban(tmp_path, _cay_anh, 'don-anh-trang', '--dia-ban', 't/p', *doi_so)
    assert kq['python'] == kq['rust']


@can_windows
def test_don_anh_trang_xoa_dung_anh(tmp_path):
    ma, ra, _, cay = _hai_ban(tmp_path, _cay_anh, 'don-anh-trang', '--dia-ban', 't/p', '--tat-ca')['rust']
    hs = 'data/t/p/dot/p1/ho_so'
    assert ma == 0 and f'{hs}/HS1/HS1-GCN_p1.png' not in cay and f'{hs}/HS2/HS2-GT_p3.png' in cay and f'{hs}/HS3/HS3-GCN_p1.png' in cay
    assert 'data/t/p/dot/_bo/ho_so/X/X_p1.png' in cay and ra.splitlines()[-1].startswith('✅ Đã xóa 3 ảnh trang')


def test_don_anh_trang_khong_pdfium_thi_nhuong(tmp_path):
    _cay_anh(tmp_path)
    ma, ra, _ = _chay('rust', 'don-anh-trang', tmp_path, '--dia-ban', 't/p', '--tat-ca', them={'BANIN_PDFIUM_TEP': str(tmp_path / 'khong.dll')})
    assert ma == 75 and ra == '' and (tmp_path / 'data/t/p/dot/p1/ho_so/HS1/HS1-GCN_p1.png').is_file()


@can_windows
def test_don_anh_trang_anh_chi_doc_thi_nhuong(tmp_path):
    _cay_anh(tmp_path)
    f = tmp_path / 'data/t/p/dot/p1/ho_so/HS1/HS1-GCN_p2.png'
    os.chmod(f, 0o444)
    try:
        ma, ra, _ = _chay('rust', 'don-anh-trang', tmp_path, '--dia-ban', 't/p', '--tat-ca')
        assert ma == 75 and ra == '' and (tmp_path / 'data/t/p/dot/p1/ho_so/HS1/HS1-GCN_p1.png').is_file()
        assert _chay('rust', 'don-anh-trang', tmp_path, '--dia-ban', 't/p', '--tat-ca', '--thu')[0] == 0      # chỉ liệt kê: chạy được
    finally:
        os.chmod(f, 0o666)


# ---------------------------------------------------------------- don-cu
def _file(p, tuoi_ngay):
    luc = time.time() - tuoi_ngay * NGAY
    moi = [c for c in reversed(p.parents) if not c.exists()]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b'x' * 1234)
    for q in [p, *moi]:
        os.utime(q, (luc, luc))
    return p


def _cay_cu(goc, cau_hinh=None):
    for db in ('t/p', 't/q'):
        d = _dia_ban(goc, db)
        dot = d / 'dot' / 'ocr_x'
        _file(dot / '_cu_20260101_120000' / 'ho_so' / 'HS1' / 'HS1.json', 200.5)
        _file(dot / '_cu_20260101_120000' / 'ho_so' / '_cu_trong' / 'f', 200.5)          # bên trong một bản cũ: không tính riêng
        _file(dot / '_cu_phan_tich_lai_20260201_080000' / 'HS2.json', 150.5)
        _file(d / 'nhap_don' / '2026-07-01' / 'a1' / '_cu_20260702_090000' / 'M1' / 'don.pdf', 120.5)
        _file(d / 'tiep_nhan' / '2026-07-01' / 'b2' / '_xoa' / 'GCN 1.jpg', 100.5)
        _file(d / 'tiep_nhan' / '_thu_hoi' / '20260705_101010_b2' / 'M2' / 'M2 - GCN.pdf', 95.5)
        _file(d / 'tiep_nhan' / '_thu_hoi' / 'le.txt', 300.5)
        _file(dot / '_cu_20261110_120000' / 'HS3.json', 2.5)                               # mới: giữ
        _file(dot / 'ho_so' / 'HS1' / 'HS1.json', 300.5)                                   # đang dùng
    if cau_hinh is not None:
        (goc / 'data' / 'cau_hinh.json').write_text(json.dumps(cau_hinh, ensure_ascii=False), encoding='utf-8')


@pytest.mark.parametrize('doi_so', [(), ('--xac-nhan',), ('--cu-hon', '150', '--xac-nhan'), ('--cu-hon=1000',), ('--dia-ban', 't/q')])
def test_don_cu_hai_ban(tmp_path, doi_so):
    kq = _hai_ban(tmp_path, _cay_cu, 'don-cu', *(('--dia-ban', 't/p') if '--dia-ban' not in doi_so else ()), *doi_so)
    assert kq['python'] == kq['rust'] and kq['rust'][0] == 0


def _log(goc):
    f = next((goc / 'data' / '_he_thong' / 'don_cu').glob('*.log'), None)
    return None if f is None else [d for d in f.read_text(encoding='utf-8').splitlines() if not d.startswith('--- ')]


@pytest.mark.parametrize('cau_hinh', [None, {'don_cu_tu_dong': 'tat'}, {'don_cu_tu_dong': ' thu '}, {'don_cu_tu_dong': 'bat'},
                                      {'don_cu_tu_dong': 'la'}, {'don_cu_tu_dong': 1}, {'don_cu_tu_dong': 'tat', 'ntfy_url': 'http://x/y'}])
def test_don_cu_tu_dong_hai_ban(tmp_path, cau_hinh):
    kq = {}
    for ban in ('python', 'rust'):
        goc = tmp_path / ban
        _cay_cu(goc, cau_hinh)
        ma, ra, loi = _chay(ban, 'don-cu', goc, '--tu-dong', '--cu-hon', '100')
        kq[ban] = (ma, ra, _log(goc), _tep(goc))
    assert kq['python'] == kq['rust'] and kq['rust'][1] == ''
    assert kq['rust'][2]


@pytest.mark.parametrize('doi_so', [('--cu-hon', '0'), ('--tu-dong', '--xac-nhan'), ('--go-lich', '--dia-ban', 't/p'),
                                    ('--tu-dong', '--go-lich'), ('--cu-hon', 'x'), ('--la',)])
def test_don_cu_tham_so_sai(tmp_path, doi_so):
    for ban in ('python', 'rust'):
        ma, ra, loi = _chay(ban, 'don-cu', tmp_path, *doi_so)
        assert ma == 2 and ra == '', (ban, loi)
        assert loi.strip().splitlines()[-1].split('error: ', 1)[1] == _chay('python', 'don-cu', tmp_path, *doi_so)[2].strip().splitlines()[-1].split('error: ', 1)[1]


def test_don_cu_nhuong(tmp_path):
    _cay_cu(tmp_path, {'don_cu_tu_dong': 'bat', 'ntfy_url': 'http://127.0.0.1:9/chu_de'})
    for doi_so in (('--go-lich',), ('--dang-ky-lich',), ('--tu-dong',)):
        ma, ra, _ = _chay('rust', 'don-cu', tmp_path, *doi_so)
        assert ma == 75 and ra == '', doi_so
    assert not (tmp_path / 'data' / '_he_thong').exists()                 # chưa ghi gì: bản Python làm cả lượt
    (tmp_path / 'data' / 'cau_hinh.json').write_text('[1]', encoding='utf-8')     # hai bản dừng mã 1 ngay lúc nạp cấu hình
    assert _chay('rust', 'don-cu', tmp_path, '--tu-dong')[0] == _chay('python', 'don-cu', tmp_path, '--tu-dong')[0] == 1
    assert not (tmp_path / 'data' / '_he_thong').exists()


@pytest.mark.parametrize('doi_so', [('--dia-ban', 't/p', '--xac-nhan'), ('--tu-dong',)])
def test_don_cu_tep_chi_doc_thi_nhuong(tmp_path, doi_so):
    """Bản cũ có tệp chỉ-đọc: remove_dir_all của Rust (Windows) xóa được, shutil.rmtree của Python báo lỗi — nhường trước khi xóa gì."""
    _cay_cu(tmp_path, {'don_cu_tu_dong': 'bat'})
    f = tmp_path / 'data/t/p/tiep_nhan/2026-07-01/b2/_xoa/GCN 1.jpg'
    os.chmod(f, 0o444)
    truoc = _tep(tmp_path)
    try:
        ma, ra, _ = _chay('rust', 'don-cu', tmp_path, *doi_so)
        assert ma == 75 and ra == '' and _tep(tmp_path) == truoc
        ma, ra, _ = _chay('rust', 'don-cu', tmp_path, '--dia-ban', 't/p')                 # chỉ liệt kê: không cần nhường
        assert ma == 0 and 'tiep_nhan/2026-07-01/b2/_xoa' in ra
    finally:
        os.chmod(f, 0o666)


def test_script_goi_ban_rust(tmp_path):
    _cay_cu(tmp_path)
    _cay_anh(tmp_path)
    ghi = tmp_path / 'nhuong.txt'
    ma, ra, _ = _chay('python', 'don-cu', tmp_path, '--dia-ban', 't/p', '--xac-nhan',
                      them={'BANIN_LENH_RUST': 'don-cu', 'BANIN_LENH_RUST_TEP': BANIN, 'BANIN_LENH_NHUONG': str(ghi)})
    assert ma == 0 and ra.splitlines()[-1].startswith('✅ Đã xóa 5 bản cũ quá 90 ngày') and not ghi.exists()
    # lệnh nhường → bản Python chạy tiếp (ghi lý do nhường: đã gọi bản Rust trước)
    ma, ra, loi = _chay('python', 'don-anh-trang', tmp_path, '--dia-ban', 't/p', '--tat-ca', '--thu',
                        them={'BANIN_LENH_RUST': 'don-anh-trang', 'BANIN_LENH_RUST_TEP': BANIN, 'BANIN_LENH_NHUONG': str(ghi),
                              'BANIN_PDFIUM_TEP': str(tmp_path / 'khong.dll')})
    assert ma == 0 and ghi.read_text(encoding='utf-8').startswith('don-anh-trang\t') and 'Sẽ xóa 3 ảnh trang' in ra, loi


# ---------------------------------------------------------------- ranh giới tuổi, chỉ-đọc, junction
def test_don_cu_ranh_gioi_tuoi(tmp_path):
    def dung(goc):
        d = _dia_ban(goc)
        for tuoi in (89.5, 90.5, 179.9, 180.1):
            _file(d / 'dot' / 'p' / f'_cu_{tuoi}' / 'a.json', tuoi)
    for doi_so in (('--dia-ban', 't/p'), ('--dia-ban', 't/p', '--cu-hon', '180', '--xac-nhan')):
        kq = _hai_ban(tmp_path / doi_so[-1].strip('-'), dung, 'don-cu', *doi_so)
        assert kq['python'] == kq['rust'] and kq['rust'][0] == 0
    _, ra, _, _ = _hai_ban(tmp_path / 'lan2', dung, 'don-cu', '--dia-ban', 't/p')['rust']
    assert '_cu_90.5' in ra and '_cu_89.5' not in ra


def test_don_cu_thu_muc_chi_doc(tmp_path):
    """Thư mục bản cũ chỉ-đọc: chỉ liệt kê thì hai bản như nhau; xóa thật thì bản Rust nhường, không xóa gì."""
    kq = {}
    for ban in ('python', 'rust'):
        goc = tmp_path / ban
        _cay_cu(goc)
        d = goc / 'data/t/p/dot/ocr_x/_cu_phan_tich_lai_20260201_080000'
        os.chmod(d, 0o444)
        try:
            kq[ban] = _chay(ban, 'don-cu', goc, '--dia-ban', 't/p')
            if ban == 'rust':
                truoc = _tep(goc)
                ma, ra, _ = _chay('rust', 'don-cu', goc, '--dia-ban', 't/p', '--xac-nhan')
                assert ma == 75 and ra == '' and _tep(goc) == truoc
        finally:
            os.chmod(d, 0o777)
    assert kq['python'][:2] == kq['rust'][:2]


def _junction(lk, dich):
    import _winapi
    lk.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(dich), str(lk))


@pytest.mark.skipif(sys.platform != 'win32', reason='junction chỉ có trên Windows')
@pytest.mark.parametrize('noi', ['trong_ban_cu', 'duong_di', 'dia_ban'])
def test_don_cu_junction_thi_nhuong(tmp_path, noi):
    """Junction: os.walk của Python đi vào, Rust coi như liên kết — liệt kê / xóa / tự dọn đều nhường, cây giữ nguyên."""
    _cay_cu(tmp_path, {'don_cu_tu_dong': 'bat'})
    ngoai = tmp_path / 'ngoai'
    _file(ngoai / 'f.txt', 300.5)
    lk = {'trong_ban_cu': 'data/t/p/dot/ocr_x/_cu_20260101_120000/lk', 'duong_di': 'data/t/p/nhap_don/lk',
          'dia_ban': 'data/t/r'}[noi]
    if noi == 'dia_ban':
        _junction(tmp_path / lk, tmp_path / 'data/t/p')          # hai địa bàn trỏ cùng đích
        (tmp_path / lk / 'dau_vao').mkdir(exist_ok=True)
    else:
        _junction(tmp_path / lk, ngoai)
    truoc = _tep(tmp_path)
    cac = [('--tu-dong',)] if noi == 'dia_ban' else [('--dia-ban', 't/p'), ('--dia-ban', 't/p', '--xac-nhan'), ('--tu-dong',)]
    for doi_so in cac:
        ma, ra, _ = _chay('rust', 'don-cu', tmp_path, *doi_so)
        assert ma == 75 and ra == '' and _tep(tmp_path) == truoc, doi_so


@can_windows
def test_don_anh_trang_phien_junction_thi_nhuong(tmp_path):
    _cay_anh(tmp_path)
    _junction(tmp_path / 'data/t/p/dot/p9', tmp_path / 'data/t/p/dot/p1')         # hai phiên trỏ cùng đích
    truoc = _tep(tmp_path)
    for doi_so in (('--tat-ca', '--thu'), ('--tat-ca',)):
        ma, ra, _ = _chay('rust', 'don-anh-trang', tmp_path, '--dia-ban', 't/p', *doi_so)
        assert ma == 75 and ra == '' and _tep(tmp_path) == truoc, doi_so
