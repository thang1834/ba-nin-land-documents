"""Trang Quản trị — mục Đóng gói (/api/quan-tri-dong-goi, 14/11/2026): chạy dong_goi.py từ giao diện, nhật ký, dừng, gói ZIP trong dist/.
Không chạy Nuitka thật: thư mục dự án thay bằng cây tạm, dòng lệnh thay bằng script giả in các bước như dong_goi.py. File này không chạy
trên bản đóng gói (tests/conftest.py collect_ignore — gói không có router quản trị)."""

import sys
import textwrap

import pytest

from api.routers import quan_tri_dong_goi as R

URL = '/api/quan-tri-dong-goi'


@pytest.fixture
def cay(tmp_path, monkeypatch):
    """Cây dự án giả: data/ hai địa bàn, dist/ một gói cũ + một file lạ; lệnh đóng gói = script giả (MA: mã script)."""
    g = tmp_path / 'du_an'
    for db in ('bac_ninh/cam_ly', 'bac_ninh/viet_yen'):
        (g / 'data' / db / 'dau_vao').mkdir(parents=True)
    (g / 'dist').mkdir()
    (g / 'dist' / 'BaNin_RaSoat_20261101_801fdcc.zip').write_bytes(b'PK-cu')
    (g / 'dist' / 'khac.zip').write_bytes(b'x')
    monkeypatch.setattr(R, 'goc', lambda: g)
    lenh = {}

    def gia(ma):
        f = tmp_path / 'gia.py'
        f.write_text(textwrap.dedent(ma), encoding='utf-8')
        monkeypatch.setattr(R, 'lenh_dong_goi', lambda ts: lenh.setdefault('ts', ts) and [sys.executable, '-X', 'utf8', '-u', str(f), *ts])
    gia.lenh = lenh
    gia.goc = g
    return gia


def _cho(dv):
    tv = dv.noi_bo.lay(R.KHOA)
    assert tv is not None and tv.cho_xong(60)
    return tv


def test_tong_quan(cay, may):
    d = may.get(URL).json()
    if sys.platform == 'win32':
        assert [l['ma'] for l in d['loai']] == ['day_du', 'khong_ocr', 'chi_ra_soat', 'chi_doi_ten']
        assert [l['ma'] for l in d['loai'] if l['co_che_do']] == ['day_du', 'khong_ocr']        # hai bản một trang luôn chế độ máy
    assert [c['ma'] for c in d['che_do']] == ['may', 'drive'] and 'Tiếp nhận' in d['che_do'][0]['mo_ta']
    assert d['dia_ban'] == ['bac_ninh/cam_ly', 'bac_ninh/viet_yen']
    assert [g['ten'] for g in d['goi']] == ['BaNin_RaSoat_20261101_801fdcc.zip']          # file không đúng mẫu tên gói: bỏ
    assert d['goi'][0]['loai'] == 'Chỉ Rà soát OCR' and d['goi'][0]['commit'] == '801fdcc' and d['viec'] is None


def test_dong_goi_xong(cay, may, dv):
    cay(f"""
        import pathlib, sys
        print('[1] Kiểm máy dựng')
        print('[2] Chép mã theo git')
        print('[8] Nén ZIP')
        pathlib.Path(r'{cay.goc}', 'dist', 'BaNin_KhongOCR_20261114_abc1234.zip').write_bytes(b'PK')
        print('   ✓ xong')
    """)
    r = may.post(f'{URL}/bat-dau', json={'loai': 'khong_ocr', 'dia_ban': 'chon', 'chon': ['bac_ninh/viet_yen'], 'song_song': 6,
                                          'chua_commit': True})
    assert r.status_code == 200 and r.json()['viec']['nhan'] == 'Đóng gói — Không OCR'
    tv = _cho(dv)
    assert tv.trang_thai == 'xong', tv.loi
    assert cay.lenh['ts'] == ['--khong-ocr', '--song-song', '6', '--che-do', 'may', '--chua-commit', '--dia-ban', 'bac_ninh/viet_yen']
    v = may.get(f'{URL}/viec').json()['viec']
    assert v['tien_do'] == {'i': 8, 'n': 8, 'cau': 'Xong'} and v['ket_qua']['goi'] == 'BaNin_KhongOCR_20261114_abc1234.zip'
    assert '[2] Chép mã theo git' in v['nhat_ky'] and v['nhat_ky'][0].startswith('$ dong_goi.py --khong-ocr')
    goi = may.get(URL).json()['goi']
    assert goi[0]['ten'] == 'BaNin_KhongOCR_20261114_abc1234.zip' and goi[0]['loai'] == 'Không OCR'
    r = may.get(f'{URL}/tai/BaNin_KhongOCR_20261114_abc1234.zip')
    assert r.status_code == 200 and r.content == b'PK'


def test_dong_goi_loi(cay, may, dv):
    cay("""
        import sys
        print('[1] Kiểm máy dựng')
        sys.exit('✗ Cây git còn sửa chưa commit: commit trước (gói ứng đúng một commit), hoặc --chua-commit để thử')
    """)
    assert may.post(f'{URL}/bat-dau', json={'loai': 'chi_doi_ten', 'dia_ban': 'khong'}).status_code == 200
    tv = _cho(dv)
    assert tv.trang_thai == 'loi' and tv.loi.startswith('Cây git còn sửa chưa commit')
    assert cay.lenh['ts'] == ['--chi-doi-ten', '--song-song', '4']                      # bản chỉ Đổi tên: không truyền địa bàn


@pytest.mark.skipif(sys.platform != 'win32', reason='bản đầy đủ chỉ dựng trên Windows')
def test_chon_che_do_kho_drive(cay, may, dv):
    """Chế độ của gói (14/11/2026): mặc định máy; chọn Kho Drive → --che-do drive; loại một trang không nhận --che-do; chế độ lạ → 422."""
    cay("""
        print('[1] Kiểm máy dựng')
    """)
    assert may.post(f'{URL}/bat-dau', json={'loai': 'day_du', 'che_do': 'la'}).status_code == 422
    assert may.post(f'{URL}/bat-dau', json={'loai': 'day_du', 'che_do': 'drive', 'dia_ban': 'khong'}).status_code == 200
    tv = _cho(dv)
    assert tv.trang_thai == 'xong', tv.loi
    assert cay.lenh['ts'] == ['--song-song', '4', '--che-do', 'drive', '--dia-ban', 'khong']


def test_script_khong_cho_nhap(cay, may, dv):
    """Câu hỏi của công cụ dựng (Nuitka "Proceed and download? [Yes]/No" khi chưa nạp vcvars) gặp ngay hết đầu vào, không đứng chờ:
    14/11/2026 lượt bấm từ trang treo 17 phút ở [1] vì script con thừa hưởng đầu vào của máy chủ giao diện."""
    cay("""
        import sys
        print('[1] Kiểm máy dựng')
        print('   đầu vào:', repr(sys.stdin.read()))
    """)
    assert may.post(f'{URL}/bat-dau', json={'loai': 'chi_doi_ten'}).status_code == 200
    tv = _cho(dv)
    assert tv.trang_thai == 'xong', tv.loi
    assert "   đầu vào: ''" in may.get(f'{URL}/viec').json()['viec']['nhat_ky']


def test_dung_va_khong_chay_hai_lan(cay, may, dv):
    cay("""
        import time
        print('[3] Biên dịch')
        time.sleep(60)
    """)
    assert may.post(f'{URL}/bat-dau', json={'loai': 'chi_ra_soat', 'dia_ban': 'khong', 'che_do': 'drive'}).status_code == 200
    try:
        r = may.post(f'{URL}/bat-dau', json={'loai': 'chi_ra_soat'})
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa'
        assert cay.lenh['ts'] == ['--chi-ra-soat', '--song-song', '4', '--dia-ban', 'khong']
    finally:
        assert may.post(f'{URL}/dung').json() == {'da_dung': True}
    tv = _cho(dv)
    assert tv.trang_thai == 'dung'
    assert may.get(f'{URL}/viec').json()['viec']['nhat_ky'][-1] == '⏹ Đã dừng theo yêu cầu.'


def test_tu_choi_sai(cay, may):
    for than in ({'loai': 'la'}, {'loai': 'chi_ra_soat', 'dia_ban': 'chon', 'chon': ['bac_ninh/khong_co']},
                 {'loai': 'chi_ra_soat', 'dia_ban': 'chon', 'chon': []}, {'loai': 'chi_ra_soat', 'dia_ban': 'bay'},
                 {'loai': 'chi_ra_soat', 'song_song': 0}):
        r = may.post(f'{URL}/bat-dau', json=than)
        assert r.status_code == 422, than
    assert 'ts' not in cay.lenh
    assert may.get(f'{URL}/tai/khac.zip').status_code == 422
    assert may.get(f'{URL}/tai/..%5C..%5Cbi_mat.zip').status_code in (404, 422)
