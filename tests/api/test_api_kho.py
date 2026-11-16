"""Khối Kho Drive ở thanh bên + hộp Thêm địa bàn ở chế độ kho, trên Drive giả (fixture kg của tests/test_giao_dien_kho.py: An đăng nhập
máy MAY_A, địa bàn t/p chia cho An và Bình) — 01-vo-ung-dung.md mục 3.2, 4.1 nhánh kho, 6.2 và "Bổ sung sau soát" D.23–D.31,
D.75–D.81, D.108–D.109, D.119–D.127, B13–B15. Tương đương tests/test_giao_dien_kho.py::test_thanh_ben_kho, ::test_app_kho_hop_them_*."""

import kho
import pytest
from kho import chia_se, dung_luong, khoa, xac_thuc, yeu_cau
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture kg

from core import kho_ui


class _TienTrinhGia:
    """Popen giả của kho_dang_nhap.py: poll() None tới khi xong(ma, ra) hoặc kill()."""
    def __init__(self):
        self.returncode, self._ra = None, ''

    def poll(self):
        return self.returncode

    def xong(self, ma, ra):
        self.returncode, self._ra = ma, ra

    def kill(self):
        if self.returncode is None:
            self.returncode = 1

    def communicate(self, timeout=None):
        return self._ra, None


@pytest.fixture
def mo_dang_nhap(monkeypatch):
    mo = []

    def tao():
        p = _TienTrinhGia()
        mo.append(p)
        return p
    monkeypatch.setattr(kho_ui, '_mo_dang_nhap', tao)
    kho_ui._dang_nhap.pop('p', None)
    yield mo
    kho_ui._dang_nhap.pop('p', None)


# output thật kiểu Python 3.13 khi google_auth_oauthlib ném lỗi (khung traceback có dòng mã thụt lề, ^^^^, lớp lỗi; dòng URL đăng nhập)
TRACEBACK_THAT = '\n'.join([
    '⚠ Đang mở trình duyệt để đăng nhập',
    'Mở trang này để đăng nhập Google: https://accounts.google.com/o/oauth2/auth?response_type=code&client_id=123-abc.apps.'
    'googleusercontent.com&state=XyZ',
    'Traceback (most recent call last):',
    '  File "C:\\GTDD\\scripts\\kho_dang_nhap.py", line 121, in <module>',
    '    main()',
    '    ~~~~^^',
    '  File "C:\\Py\\Lib\\site-packages\\google_auth_oauthlib\\flow.py", line 470, in run_local_server',
    '    self.fetch_token(authorization_response=authorization_response)',
    '    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^',
    'oauthlib.oauth2.rfc6749.errors.MismatchingStateError: (mismatching_state) CSRF Warning! State not equal in request and response.',
    '✓ Gmail an@gmail.com, mở lại: https://x.y/?state=1',
])


def test_an_gmail_url_khi_in_cua_so_den():
    from api.kho import _an
    s = _an(TRACEBACK_THAT)
    assert AN not in s and 'client_id' not in s and 'state=' not in s and 'MismatchingStateError' in s     # chi tiết lỗi vẫn ra cửa sổ đen


def _ban(dv, kich_ban):
    dv.viec.chay('thu', 'Việc thử', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], dia_ban=DB)


def test_che_do_may_409(may):
    assert may.get('/api/kho/trang-thai').json() == {'che_do': 'local', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False}
    for url in ('/api/kho/dang-nhap', '/api/kho/dang-xuat', '/api/kho/giai-phong-khoa', '/api/kho/doc-lai'):
        r = may.post(url)
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_kho', url
    assert may.get('/api/kho/tom-tat').status_code == 409


def test_dang_nhap_mot_tien_trinh_ket_qua_theo_luot(kg, may, mo_dang_nhap, monkeypatch):
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    a = may.post('/api/kho/dang-nhap')
    b = may.post('/api/kho/dang-nhap')                                                     # tab khác / F5: cùng lượt (D.26)
    assert a.status_code == b.status_code == 202 and a.json()['lan'] == b.json()['lan'] and len(mo_dang_nhap) == 1
    lan = a.json()['lan']
    assert may.get('/api/kho/trang-thai').json()['dang_cho_dang_nhap'] is True
    assert may.get(f'/api/kho/dang-nhap/{lan}').json()['xong'] is False
    assert may.get('/api/thon/danh-sach').status_code == 200                               # tuyến không qua cổng
    r = may.get('/api/luong-excel/ngu-canh')                                               # tuyến đọc qua cổng, có ở mọi bản
    assert r.status_code == 401 and r.json()['loi'].startswith('Chế độ kho Drive: đăng nhập Gmail')               # D.49
    assert may.post('/api/kho/dang-nhap/huy').json() == {'da_huy': True}
    d = may.get(f'/api/kho/dang-nhap/{lan}').json()
    assert d == {'xong': True, 'thanh_cong': False, 'loi': 'Đăng nhập không xong: đã hủy — bấm "Đăng nhập Google" để làm lại.',
                 'chi_tiet': ''}                                                            # B14: cờ hủy ở máy chủ
    assert may.get('/api/kho/dang-nhap/khac').status_code == 404                             # tab khác không thấy câu lỗi (D.76)
    lan2 = may.post('/api/kho/dang-nhap').json()['lan']
    assert lan2 != lan and len(mo_dang_nhap) == 2
    mo_dang_nhap[-1].xong(1, '✓ Đã mở trình duyệt\n✗ Gmail này không có quyền với kho\n')
    assert may.get(f'/api/kho/dang-nhap/{lan2}').json()['loi'] == 'Đăng nhập không xong: Gmail này không có quyền với kho'
    lan3 = may.post('/api/kho/dang-nhap').json()['lan']
    mo_dang_nhap[-1].xong(1, TRACEBACK_THAT)
    d = may.get(f'/api/kho/dang-nhap/{lan3}').json()
    assert d['loi'].startswith('Đăng nhập không xong: lỗi chương trình')
    assert d['chi_tiet'] == '⚠ Đang mở trình duyệt để đăng nhập'                     # danh sách cho phép: không mã, URL, lớp lỗi, Gmail
    lan4 = may.post('/api/kho/dang-nhap').json()['lan']
    mo_dang_nhap[-1].xong(0, '✓ Đã đăng nhập')
    assert may.get(f'/api/kho/dang-nhap/{lan4}').json() == {'xong': True, 'thanh_cong': True, 'loi': '', 'chi_tiet': ''}


def test_tom_tat_khoi_kho(kg, may):
    d = may.get('/api/kho/tom-tat').json()
    assert d['email'] == AN and d['ca_nhan']['chu'].startswith('Gmail của bạn: ') and d['kho'] is None and d['khoa'] == []
    assert d['chu_thich'] == ['Chưa có số liệu dung lượng kho (máy quản trị chưa chạy việc nền).'] and d['chay_do'] == 0
    assert d['drive_url'].startswith('https://drive.google.com/drive/folders/')                                   # D.126
    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100 * 1024 ** 3, da_dung=96 * 1024 ** 3,
                                                           trong_drive=80, thung_rac=0))
    assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
    kho_ui.lam_moi()
    d = may.get('/api/kho/tom-tat').json()
    assert d['kho'] == {'chu': 'Kho: 96.0 GB / 100.0 GB', 'ty_le': 0.96}                                          # D.121
    assert d['canh_bao'][0]['muc'] == 'error' and d['canh_bao'][0]['cau'].startswith('Kho gần đầy (96%)')         # D.122
    assert any('file của bạn chờ kho nhận sở hữu' in c for c in d['chu_thich'])                                     # D.123
    assert [k['ten'] for k in d['khoa']] == [f'{DB}:theo_doi'] and 'Z' not in d['khoa'][0]['het_han']                # D.124, giờ máy


def test_tom_tat_ban_ghi_hong_chi_canh_bao(kg, may, monkeypatch):
    def hong(_k):
        raise dung_luong.BanGhiHong('hỏng')
    monkeypatch.setattr(dung_luong, 'doc_ban_ghi_kho', hong)
    kho_ui.lam_moi()
    d = may.get('/api/kho/tom-tat').json()
    assert d['email'] == AN and d['canh_bao'][0]['cau'].startswith('Bản ghi dung lượng kho (')                    # D.79


def test_giai_phong_khoa_va_dang_xuat_khoa_khi_chay(kg, may, dv, kich_ban, monkeypatch):
    assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
    _ban(dv, kich_ban)
    try:
        for url in ('/api/kho/giai-phong-khoa', '/api/kho/dang-xuat'):
            r = may.post(url)
            assert r.status_code == 423 and r.json()['ma'] == 'dang_chay_viec', url                              # D.75
        assert khoa.khoa_cua_may(kg.k)
    finally:
        dv.viec.runner.stop()
    r = may.post('/api/kho/giai-phong-khoa')
    assert r.status_code == 200 and r.json()['cau'] == 'Đã giải phóng 1 khóa' and not khoa.khoa_cua_may(kg.k)
    da = []
    monkeypatch.setattr(xac_thuc, 'dang_xuat', lambda vai: da.append(vai))
    assert may.post('/api/kho/dang-xuat').status_code == 200 and da == ['nguoi']


def test_day_tiep(kg, may, may_khac, dv, kich_ban, monkeypatch):
    monkeypatch.setattr(dv.kho, 'chay_do', lambda: 0)
    r = may.post('/api/kho/day-tiep')
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'                                               # kiểm lại lúc bấm
    monkeypatch.setattr(dv.kho, 'chay_do', lambda: 1)
    may_khac.nc['dia_ban'] = 'x/y'                                                                              # tab cũ
    assert may_khac.post('/api/kho/day-tiep').status_code == 409
    _ban(dv, kich_ban)
    try:
        r = may.post('/api/kho/day-tiep')
        assert r.status_code == 423 and r.json()['loi'] == 'Đang chạy: Việc thử. Dừng việc đó hoặc chờ xong.'      # D.31
    finally:
        dv.viec.runner.stop()
    goi = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args, extra_env)))
    assert may.post('/api/kho/day-tiep').status_code == 202
    assert goi == [('Đẩy tiếp kết quả lên kho', 'chay_tren_kho.py', ['--tiep-tuc'],
                    {'GTDD_DATA_ROOT': str(dv.root), 'GTDD_DIA_BAN': DB})]


# ---------------------------------------------------------------- hộp Thêm địa bàn, chế độ kho
@pytest.mark.ngoai_goi                               # tuyến của trang Quản trị địa bàn — bản đóng gói không có
def test_thanh_vien_gui_yeu_cau(kg, may, dv, kich_ban, monkeypatch):
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi')                              # không có token kho
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý', 'ma_xa': 'sai'}).json()
    assert d['nhanh'] == 'kho_thanh_vien' and d['du'] and d['email'] == AN                                      # B10a: mã xã không dùng
    assert d['chu_thich'] == f'Sẽ gửi quản trị yêu cầu tạo "Bắc Ninh/Cẩm Lý" và chia sẻ cho Gmail {AN}.'
    assert may.post('/api/quan-tri-dia-ban/tao-tren-kho', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}).status_code == 403
    assert may.post('/api/quan-tri-dia-ban/yeu-cau', json={'tinh': 'Bắc;Ninh', 'phuong': 'Cẩm Lý'}).status_code == 422
    assert may.post('/api/quan-tri-dia-ban/yeu-cau', json={'tinh': 'T', 'phuong': 'P'}).json()['loi'] == 'Địa bàn này đã có trong ô Địa bàn — chọn ở đó.'
    _ban(dv, kich_ban)
    try:
        assert may.post('/api/quan-tri-dia-ban/yeu-cau', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}).status_code == 423
    finally:
        dv.viec.runner.stop()
    assert yeu_cau.dang_cho(kg.kk, 'dia_ban') == []
    r = may.post('/api/quan-tri-dia-ban/yeu-cau', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'})
    assert r.status_code == 200 and r.json()['cau'].startswith(f'Đã gửi quản trị yêu cầu tạo "Bắc Ninh/Cẩm Lý" cho Gmail {AN}.')
    assert may.post('/api/quan-tri-dia-ban/yeu-cau', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}).status_code == 200
    assert len(yeu_cau.dang_cho(kg.kk, 'dia_ban')) == 1                                                        # D.23
    assert not (dv.root / 'data' / 'bac_ninh').exists()
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}).json()
    assert d['yeu_cau_dang_cho'].startswith('Đã gửi yêu cầu tạo "Bắc Ninh/Cẩm Lý" lúc ') and not d['chu_thich']      # D.70


@pytest.mark.ngoai_goi
def test_quan_tri_tao_tren_kho(kg, may, dv, monkeypatch):
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}).json()
    assert d['nhanh'] == 'kho_quan_tri' and d['email'] == AN and d['chu_thich'] == 'Sẽ tạo `bac_ninh/cam_ly` — tên trên Drive "Bắc Ninh/Cẩm Lý".'
    r = may.post('/api/quan-tri-dia-ban/tao-tren-kho', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý', 'chia_se': f'{AN}, khong-phai-gmail'})
    assert r.status_code == 422 and 'khong-phai-gmail' in r.json()['loi'] and kg.kk.thong_tin('bac_ninh/cam_ly') is None     # D.24
    r = may.post('/api/quan-tri-dia-ban/tao-tren-kho', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý', 'chia_se': f'{AN} {BINH}', 'ma_xa': '07519'})
    assert r.status_code == 200 and r.json()['dia_ban'] == 'bac_ninh/cam_ly' and r.json()['ten_xa'] == 'Cẩm Lý'   # B10b: nhớ tên
    assert kg.kk.thong_tin('bac_ninh/cam_ly').ten_drive == 'Cẩm Lý'
    q = {x['email']: x['vai'] for x in chia_se.liet_ke_quyen(kg.kk, 'bac_ninh/cam_ly')}
    assert q[AN] == q[BINH] == 'writer'
    assert (dv.root / 'data' / 'bac_ninh' / 'cam_ly' / 'dia_ban.json').exists()


@pytest.mark.ngoai_goi
def test_ban_phat_hanh_quan_tri_kho_theo_dang_nhap(kg, may, monkeypatch):
    """Trước 16/11/2026 bản đóng gói luôn đi nhánh thành viên (D.71: kho_ui.la_quan_tri trả False khi BAN_PHAT_HANH). Từ #401 (người
    dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin") gói có phần quản trị: chưa có phiên quản trị viên máy chủ trung tâm →
    401; có phiên đó → máy là quản trị kho hay không xét như bản mã nguồn (Gmail kho / token kho)."""
    import config
    from api import quyen_quan_tri as QQ
    than = {'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'}
    nhanh_ma_nguon = may.post('/api/quan-tri-dia-ban/kiem-ten', json=than).json()['nhanh']
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(QQ, '_nho', {})
    monkeypatch.setattr(QQ, 'hoi_vai', lambda phien, goc=None: 'admin' if phien == 'p-admin' else None)
    r = may.post('/api/quan-tri-dia-ban/kiem-ten', json=than)
    assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_quan_tri'
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json=than, headers={QQ.HEADER: 'p-admin'}).json()
    assert d['nhanh'] == nhanh_ma_nguon == 'kho_quan_tri'


def test_day_tiep_khong_doi_dia_ban(kg, may, dv, monkeypatch):
    """Như kho_ui.ve_thanh_ben: lần chạy dở mang địa bàn của chính nó — Đẩy tiếp không đòi đã chọn địa bàn / được chia sẻ."""
    import config
    monkeypatch.setattr(dv.kho, 'chay_do', lambda: 1)
    goi = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: goi.append(extra_env))
    config.dat_dia_ban(None, root=dv.root, root_mau=dv.root_mau)
    may.lay_nc()
    r = may.post('/api/kho/day-tiep')
    assert r.status_code == 202 and goi == [{'GTDD_DATA_ROOT': str(dv.root)}]
