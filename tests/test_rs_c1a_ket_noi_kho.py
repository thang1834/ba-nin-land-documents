"""Rà soát C1a — kết nối kho của các trang (Sổ theo dõi, Rà soát OCR, Bản đồ) nằm trong st.cache_resource không theo Gmail đang
đăng nhập (T7-101, T5-104): đăng xuất / đổi Gmail / đăng nhập lại sau khi token hết hạn mà trang vẫn dùng kết nối cũ. Chép từ bộ test
tái lập của đợt rà soát (test_rs_t7a_kho_ui.py, test_rs_t5_hai_tab_cache.py), giữ ID trong tên hàm.

Khác bản của hunter: fixture mô phỏng đăng nhập thêm việc ghi / xóa file token 'nguoi' (mtime mới mỗi lần đăng nhập) như
scripts/kho_dang_nhap.py và xac_thuc.dang_xuat làm thật — kết nối của trang khóa theo mtime file này (kho_ui.moc_dang_nhap), như
kho_ui.ket_noi của thanh bên. File token nằm trong tmp_path của test (config.KHO_TOKEN_FILES), không đụng token thật."""

import os
import sys
from types import SimpleNamespace

import pytest
import streamlit as st

import config
import kho
from kho import bang as B, chia_se, xac_thuc
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoChuaDangNhap
from test_giao_dien_kho import AN, BINH, DB, KHO, ROOT, kg  # noqa: F401 — kg là fixture dùng lại
from test_so_theo_doi_kho import T, nguon

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, tracker_io  # noqa: E402

_KET_NOI_GOC = kho_ui.ket_noi                # bản gốc, lấy lúc nạp module (trước khi fixture kg vá)

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
CHI = 'chi@gmail.com'                    # Gmail chưa được chia sẻ địa bàn nào
APP = str(ROOT / 'ui' / 'app.py')
SO_PAGE = 'views/4_so_theo_doi.py'
VIEWS = ROOT / 'ui' / 'views'


def _xoa_cache():
    st.cache_resource.clear()
    st.cache_data.clear()


def _token_rieng(monkeypatch, tmp_path):
    """File token 'nguoi' của test (tmp_path) và hàm 'đăng nhập' ghi token với mtime mới (tăng dần) như kho_dang_nhap.py ghi file."""
    tep = tmp_path / 'token' / 'nguoi.dpapi'
    tep.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, 'KHO_TOKEN_FILES', {'nguoi': tep, 'kho': tmp_path / 'token' / 'kho.dpapi'})
    lan = [0]

    def ghi():
        lan[0] += 1
        tep.write_bytes(b'token %d' % lan[0])
        os.utime(tep, (1_900_000_000 + lan[0], 1_900_000_000 + lan[0]))
    return tep, ghi


class _PhienDrive:
    """Bọc kết nối Drive giả của một lần đăng nhập: phiên đã hết hiệu lực (lan trong dang['het_han']) thì mọi lời gọi ném
    KhoChuaDangNhap như drive_rest.py khi google-auth RefreshError."""
    def __init__(self, goc, lan, dang):
        self._goc, self._lan, self._dang = goc, lan, dang

    def __getattr__(self, ten):
        v = getattr(self._goc, ten)
        if not callable(v):
            return v

        def goi(*a, **kw):
            if self._lan in self._dang['het_han']:
                raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại')
            return v(*a, **kw)
        return goi


@pytest.fixture
def dang_nhap(kg, monkeypatch, tmp_path):
    """Mô phỏng token 'nguoi' của máy: dang['email'] = Gmail đang đăng nhập (None = chưa); mỗi lần đăng nhập thành công là một
    phiên Google MỚI (kết nối mới) và file token được ghi lại (mtime mới); đăng xuất xóa file token."""
    tep, ghi = _token_rieng(monkeypatch, tmp_path)
    ghi()                                                                    # An đã đăng nhập sẵn
    dang = {'email': AN, 'lan': 0, 'het_han': set()}
    ket_noi_cua_lan = {}

    def mo_theo_dang_nhap(vai=None, viec=None):
        if dang['email'] is None:
            raise KhoChuaDangNhap('Máy này chưa đăng nhập Gmail của bạn')
        lan = dang['lan']
        if lan not in ket_noi_cua_lan:
            k, b = kg.mo('MAY_A', dang['email'])
            k.dr = _PhienDrive(k.dr, lan, dang)
            ket_noi_cua_lan[lan] = (k, b)
        return ket_noi_cua_lan[lan]

    def dang_xuat(vai='nguoi'):
        dang['email'] = None
        tep.unlink(missing_ok=True)
        return True
    monkeypatch.setattr(kho, 'mo_kho_bang', mo_theo_dang_nhap)
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: mo_theo_dang_nhap())
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi' and dang['email'] is not None)
    monkeypatch.setattr(xac_thuc, 'dang_xuat', dang_xuat)

    def dang_nhap_moi(email):
        dang['email'], dang['lan'] = email, dang['lan'] + 1
        ghi()
        kho_ui.lam_moi()
    dang['dang_nhap_moi'] = dang_nhap_moi
    return dang


def _so_tren_kho_va_spy(monkeypatch):
    """An chạy Bước 2 trên kho (sổ Google Sheet 2 thửa); spy ghi Gmail của kết nối mà trang Sổ theo dõi dùng để đọc sổ."""
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    dung, goc = [], tracker_io.so_kho

    def so_kho(k, dia_ban):
        dung.append(k.ai.email)
        return goc(k, dia_ban)
    monkeypatch.setattr(tracker_io, 'so_kho', so_kho)
    return dung


# ---------------------------------------------------------------- T7-101
def test_t7_101_doi_gmail_trang_so_theo_doi_van_dung_ket_noi_gmail_cu(kg, dang_nhap, monkeypatch):
    """Máy dùng chung: An mở Sổ theo dõi, bấm Đăng xuất ở thanh bên, Bình đăng nhập Gmail của mình. Thanh bên ghi Gmail: Bình,
    nhưng trang Sổ theo dõi vẫn đọc (và ghi) sổ bằng kết nối Google của An."""
    _xoa_cache()
    try:
        dung = _so_tren_kho_va_spy(monkeypatch)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        at.switch_page(SO_PAGE).run()
        assert not at.exception, at.exception
        assert dung and dung[-1] == AN
        at.button(key='kho_dang_xuat').click().run()                              # An đăng xuất
        assert not at.exception, at.exception
        assert any(b.label == 'Đăng nhập Google' for b in at.sidebar.button)
        dang_nhap['dang_nhap_moi'](BINH)                                           # Bình đăng nhập xong (token mới)
        at.run()
        assert not at.exception, at.exception
        assert any(f'Gmail: **{BINH}**' in c.value for c in at.sidebar.caption)    # thanh bên: đúng Gmail mới
        assert any('2 thửa' in c.value for c in at.caption)                       # trang Sổ theo dõi vẽ bình thường
        assert dung[-1] == BINH, (f'Thanh bên ghi Gmail {BINH} nhưng trang Sổ theo dõi đọc sổ bằng kết nối của {dung[-1]} '
                                  f'(các lượt: {dung})')
    finally:
        _xoa_cache()


def test_t7_101b_dang_nhap_lai_sau_token_het_han_trang_so_van_bao_loi(kg, dang_nhap, monkeypatch):
    """Token hết hiệu lực → thanh bên báo lỗi + nút Đăng nhập lại; đăng nhập lại xong thanh bên bình thường nhưng trang Sổ theo dõi
    vẫn dùng phiên cũ đã hết hiệu lực trong st.cache_resource → báo 'Token Google hết hiệu lực — đăng nhập lại'."""
    _xoa_cache()
    try:
        dung = _so_tren_kho_va_spy(monkeypatch)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        at.switch_page(SO_PAGE).run()
        assert not at.exception, at.exception
        assert dung[-1] == AN
        dang_nhap['het_han'].add(dang_nhap['lan'])                                # phiên Google của lần đăng nhập 0 hết hiệu lực
        kho_ui.lam_moi()
        at.run()
        assert any(b.label == 'Đăng nhập lại' for b in at.sidebar.button)
        dang_nhap['dang_nhap_moi'](AN)                                             # bấm Đăng nhập lại, xong: token mới cùng Gmail
        at.run()
        assert not at.exception, at.exception
        assert any(f'Gmail: **{AN}**' in c.value for c in at.sidebar.caption)     # thanh bên đã dùng phiên mới
        loi = [e.value for e in at.main.error]
        assert not loi, f'Đã đăng nhập lại nhưng trang Sổ theo dõi vẫn báo: {loi}'
    finally:
        _xoa_cache()


def test_t7_101c_gmail_khong_co_quyen_van_xem_so_bang_ket_noi_gmail_cu(kg, dang_nhap, monkeypatch):
    """Như T7-101 nhưng người đăng nhập sau (Chi) KHÔNG được chia sẻ địa bàn t/p: trang Sổ theo dõi vẫn hiện sổ của t/p bằng quyền
    của An — vượt chia sẻ trên Drive."""
    _xoa_cache()
    try:
        dung = _so_tren_kho_va_spy(monkeypatch)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        at.switch_page(SO_PAGE).run()
        assert not at.exception, at.exception
        at.button(key='kho_dang_xuat').click().run()
        dang_nhap['dang_nhap_moi'](CHI)
        k_chi = kho_ui.ket_noi()[0]
        assert tracker_io.T.mo_so_kho(k_chi, DB, chuyen_xlsx=False) is None        # Chi tự đọc thì không thấy sổ t/p
        at.run()
        assert not at.exception, at.exception
        assert any(f'Gmail: **{CHI}**' in c.value for c in at.sidebar.caption)
        hien = [c.value for c in at.main.caption if '2 thửa' in c.value]
        assert not hien, f'Gmail {CHI} không được chia sẻ {DB} nhưng trang Sổ theo dõi hiện sổ: {hien} (kết nối của {dung[-1]})'
    finally:
        _xoa_cache()


def test_control_t7_101_kho_ui_ket_noi_doi_theo_token(kg, monkeypatch, tmp_path):
    """Rào chắn có thật ở tầng kho_ui: ket_noi() (bản gốc) khóa theo mtime file token → đăng xuất / đăng nhập lại là mở kết nối mới."""
    tep = tmp_path / 'nguoi.dpapi'
    monkeypatch.setattr(xac_thuc, 'duong_dan_token', lambda vai: tep)
    goi = []
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: goi.append(vai) or (object(), object()))
    kho_ui._kn.clear()
    try:
        tep.write_bytes(b'a')
        k1 = _KET_NOI_GOC()
        assert _KET_NOI_GOC() is k1 and len(goi) == 1
        tep.unlink()                                                             # đăng xuất
        tep.write_bytes(b'b')                                                    # đăng nhập Gmail khác
        os.utime(tep, (1_900_000_000, 1_900_000_000))
        assert _KET_NOI_GOC() is not k1 and len(goi) == 2
    finally:
        kho_ui._kn.clear()


# ---------------------------------------------------------------- T5-104 (cùng gốc): mở / F5 trang sau khi đăng nhập lại / đổi Gmail
@pytest.fixture
def kg2(dia_ban_tam, monkeypatch, tmp_path):
    """Kho giả có t/p chia cho An và Bình; kho.mo_kho_bang đọc 'token đang lưu trên máy' = dn['email'] (đổi được giữa chừng); dn['ghi']()
    ghi lại file token (mtime mới) như lúc đăng nhập xong."""
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    kk.tao_thu_muc('t/p')
    for e in (AN, BINH):
        chia_se.cap_quyen(kk, 't/p', e)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    _, ghi = _token_rieng(monkeypatch, tmp_path)
    dn = {'email': AN, 'ghi': ghi}

    def mo(vai=None, viec=None):
        email = dn['email']
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAY01', email=email, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', mo)
    tracker_io.T.chay_tren_kho(nguon(('1_1',), ('1_2',)))       # sổ theo dõi trên kho (An dựng)
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    goi = []
    goc = tracker_io.so_kho
    monkeypatch.setattr(tracker_io, 'so_kho', lambda k, db: goi.append(k) or goc(k, db))
    _xoa_cache()
    yield SimpleNamespace(mc=mc, ms=ms, mo=mo, dn=dn, goi=goi)
    _xoa_cache()


class _TokenChet:
    """Drive của kết nối cũ sau khi refresh token hết hạn: mọi lời gọi → KhoChuaDangNhap như drive_rest._goi đổi RefreshError."""
    def __getattr__(self, ten):
        def loi(*a, **kw):
            raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: '
                                  'python -X utf8 scripts/kho_dang_nhap.py')
        return loi


def test_t5_104_so_theo_doi_dang_nhap_lai_sau_het_han_van_bao_loi_toi_30_phut(kg2):
    """Token của An hết hạn → An bấm 'Đăng nhập lại' (token mới). Mở / F5 trang Sổ theo dõi: _ket_noi (st.cache_resource ttl=1800,
    không tham số) vẫn trả kết nối cũ → trang báo 'Token Google hết hiệu lực … đăng nhập lại' dù vừa đăng nhập lại."""
    at = AppTest.from_file(str(VIEWS / '4_so_theo_doi.py'), default_timeout=60)
    at.run()
    assert not at.exception and not at.error, (at.exception, [e.value for e in at.error])
    k_cu = kg2.goi[-1]
    k_cu.dr = _TokenChet()                                      # token cũ chết
    kg2.dn['email'] = AN                                        # đăng nhập lại: token mới cùng Gmail
    kg2.dn['ghi']()
    at2 = AppTest.from_file(str(VIEWS / '4_so_theo_doi.py'), default_timeout=60)     # F5
    at2.run()
    assert not at2.exception, at2.exception
    loi = [e.value for e in at2.error]
    assert not loi, f'Đã đăng nhập lại mà trang vẫn dùng kết nối cũ: {loi}'


def test_t5_104b_so_theo_doi_doi_gmail_trang_van_ghi_bang_gmail_cu(kg2):
    """An đăng xuất, Bình đăng nhập trên cùng máy. Trang Sổ theo dõi vẫn dùng (Kho, Bang) của An trong st.cache_resource tới 30 phút."""
    at = AppTest.from_file(str(VIEWS / '4_so_theo_doi.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert kg2.goi[-1].ai.email == AN
    kg2.dn['email'] = BINH                                      # token trên máy giờ là của Bình
    kg2.dn['ghi']()
    at2 = AppTest.from_file(str(VIEWS / '4_so_theo_doi.py'), default_timeout=60)
    at2.run()
    assert not at2.exception, at2.exception
    k = kg2.goi[-1]
    assert k.ai.email == BINH, f'Bình đã đăng nhập mà trang vẫn làm việc bằng Gmail {k.ai.email}'


def test_t7_101_ra_soat_ket_noi_va_danh_sach_phien_theo_dang_nhap(kg2, monkeypatch):
    """T7-101 (bổ sung): trang Rà soát OCR cũng mở kết nối mới khi Gmail đổi, và danh sách phiên (nhớ 60 s) liệt kê lại bằng Gmail
    mới — Gmail không được chia sẻ không thấy phiên / bảng mà người trước vừa liệt kê."""
    from core import ra_soat
    dung = []
    monkeypatch.setattr(ra_soat, 'phien_kho', lambda k, db: dung.append(k.ai.email) or [])
    for email in (AN, BINH):
        kg2.dn['email'] = email
        kg2.dn['ghi']()
        at = AppTest.from_file(str(VIEWS / '3_ra_soat_ocr.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
    assert dung == [AN, BINH], dung
