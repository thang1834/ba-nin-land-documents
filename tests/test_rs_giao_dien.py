"""Rà soát — giao diện chung: kết nối kho của các trang theo Gmail đang đăng nhập, thanh bên chế độ kho, sửa cần khởi động lại, hai tab cùng máy, trang Chạy bước, chữ trên giao diện khớp hành vi, bảng lỗi của trang Hướng dẫn, cache / đăng nhập Google / mã chết.

Gộp ngày 02/11/2026 từ 11 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_ket_noi_kho.py
- test_rs_c2a_thanh_ben.py
- test_rs_c2b_khoi_dong_lai.py
- test_rs_c5b_hai_tab.py
- test_rs_c2c_chay_buoc.py
- test_rs_c4a_chay_buoc.py
- test_rs_c4_rv.py (phần A)
- test_rs_c3_chu_giao_dien.py
- test_rs_c2rv_tai_lieu.py
- test_rs_c6_giao_dien.py
- test_rs_c6_sau_review.py (phần GD)"""

import ast
import json
import os
import re
import shutil
import sys
import threading
import tomllib
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import config
import kho
import pytest
import streamlit
import streamlit as st
from kho import bang as B, chia_se, dung_luong, khoa, xac_thuc
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoChuaDangNhap, KhoMatKetNoi

from conftest import load_script, ROOT, SCRIPTS
from test_bao_cao_ngay import _mau_gia, _phan_loai_gia, THUA
from test_giao_dien_kho import AN, BINH, DB, KHO, THANH_BEN
from test_rs_cac_buoc import _chay_b5, _dong_c2c_buoc5 as _dong, _phien
from test_rs_kho import _con_giu
from test_so_theo_doi_kho import nguon, T
from test_ui_pages import _thua, _to_json
import test_giao_dien_kho
import test_rs_kho
import test_so_theo_doi_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import ban_do as BD, commands, huong_dan, kho_ui, nap_lai, runner, tien_trinh, tracker_io  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c1a_ket_noi_kho.py
_KET_NOI_GOC = kho_ui.ket_noi                # bản gốc, lấy lúc nạp module (trước khi fixture kg vá)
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


def _so_tren_kho_va_spy(monkeypatch):
    """An chạy Bước 2 trên kho (sổ Google Sheet 2 thửa); spy ghi Gmail của kết nối mà trang Sổ theo dõi dùng để đọc sổ."""
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    dung, goc = [], tracker_io.so_kho

    def so_kho(k, dia_ban):
        dung.append(k.ai.email)
        return goc(k, dia_ban)
    monkeypatch.setattr(tracker_io, 'so_kho', so_kho)
    return dung


class _TokenChet:
    """Drive của kết nối cũ sau khi refresh token hết hạn: mọi lời gọi → KhoChuaDangNhap như drive_rest._goi đổi RefreshError."""
    def __getattr__(self, ten):
        def loi(*a, **kw):
            raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: '
                                  'python -X utf8 scripts/kho_dang_nhap.py')
        return loi


@CAN_APPTEST
class TestC1aKetNoiKho:
    """Rà soát C1a — kết nối kho của các trang (Sổ theo dõi, Rà soát OCR, Bản đồ) nằm trong st.cache_resource không theo Gmail đang
    đăng nhập (T7-101, T5-104): đăng xuất / đổi Gmail / đăng nhập lại sau khi token hết hạn mà trang vẫn dùng kết nối cũ. Chép từ bộ test
    tái lập của đợt rà soát (test_rs_t7a_kho_ui.py, test_rs_t5_hai_tab_cache.py), giữ ID trong tên hàm.

    Khác bản của hunter: fixture mô phỏng đăng nhập thêm việc ghi / xóa file token 'nguoi' (mtime mới mỗi lần đăng nhập) như
    scripts/kho_dang_nhap.py và xac_thuc.dang_xuat làm thật — kết nối của trang khóa theo mtime file này (kho_ui.moc_dang_nhap), như
    kho_ui.ket_noi của thanh bên. File token nằm trong tmp_path của test (config.KHO_TOKEN_FILES), không đụng token thật."""

    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.fixture
    def dang_nhap(self, kg, monkeypatch, tmp_path):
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

    # ---------------------------------------------------------------- T7-101
    def test_t7_101_doi_gmail_trang_so_theo_doi_van_dung_ket_noi_gmail_cu(self, kg, dang_nhap, monkeypatch):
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

    def test_t7_101b_dang_nhap_lai_sau_token_het_han_trang_so_van_bao_loi(self, kg, dang_nhap, monkeypatch):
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

    def test_t7_101c_gmail_khong_co_quyen_van_xem_so_bang_ket_noi_gmail_cu(self, kg, dang_nhap, monkeypatch):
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

    def test_control_t7_101_kho_ui_ket_noi_doi_theo_token(self, kg, monkeypatch, tmp_path):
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
    def kg2(self, dia_ban_tam, monkeypatch, tmp_path):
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

    def test_t5_104_so_theo_doi_dang_nhap_lai_sau_het_han_van_bao_loi_toi_30_phut(self, kg2):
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

    def test_t5_104b_so_theo_doi_doi_gmail_trang_van_ghi_bang_gmail_cu(self, kg2):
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

    def test_t7_101_ra_soat_ket_noi_va_danh_sach_phien_theo_dang_nhap(self, kg2, monkeypatch):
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


# ======================================================================== từ test_rs_c2a_thanh_ben.py
def _xoa_cache_c2a_thanh_ben():
    import streamlit as st
    st.cache_resource.clear()
    st.cache_data.clear()


def _loi(at):
    return [e.value for e in at.exception]


# ---------------------------------------------------------------- T7-102: bản ghi dung lượng kho lạ làm vỡ thanh bên mọi máy
BAN_GHI = {'email': KHO, 'gioi_han': 100, 'da_dung': 50, 'trong_drive': 40, 'thung_rac': 0, 'luc': '2026-10-29T01:00:00Z'}


# ---------------------------------------------------------------- T7-103: lỗi của nút Đẩy tiếp bị st.rerun() xóa ngay
THANH_BEN_DAY_TIEP = f'''
import sys
sys.path.insert(0, r"{ROOT / 'ui'}")
from core import kho_ui


class _RunnerVuaBan:
    """Lúc vẽ thanh bên runner rảnh; tới lúc bấm thì tab khác vừa chạy việc (start ném như JobRunner.start)."""
    def is_running(self):
        return False

    def start(self, label, script, args, extra_env=None):
        raise RuntimeError('Đang chạy: Bước 4 (OCR). Dừng việc đó hoặc chờ xong.')


kho_ui.ve_thanh_ben(_RunnerVuaBan())
'''


def _tom_tat_gia(khoa=()):
    """Số liệu thanh bên giả (kho_ui.tom_tat): Gmail đã đăng nhập, không có số liệu kho, khóa máy này đang giữ = khoa."""
    return {'email': 'an@gmail.com', 'ca_nhan': SimpleNamespace(gioi_han=0, da_dung=0, ty_le=0.0), 'kho': None, 'kho_hong': '',
            'kho_cu': False, 'cho_chuyen': 0, 'khoa': list(khoa), 'vung_tam': []}


# ---------------------------------------------------------------- T2-105 / T2-311: đăng nhập không xong vì lỗi ngoài KhoLoi
class _TienTrinhGia:
    """Popen giả của kho_dang_nhap.py đã kết thúc vì lỗi Python ngoài KhoLoi (lỗi lúc import — main() chưa kịp bắt)."""
    returncode = 1

    def poll(self):
        return 1

    def communicate(self):
        return ('Traceback (most recent call last):\n  File "scripts/kho_dang_nhap.py", line 5, in <module>\n'
                '    from google_auth_oauthlib.flow import InstalledAppFlow\n'
                "ModuleNotFoundError: No module named 'google_auth_oauthlib'\n", None)


class AccessDeniedError(Exception):
    """Cùng tên lớp oauthlib ném khi người dùng bấm Hủy / không cho phép trên trang đồng ý của Google (error=access_denied)."""


@CAN_APPTEST
class TestC2aThanhBen:
    """Rà soát C2a — thanh bên chế độ kho (ui/core/kho_ui.py ve_thanh_ben, ui/app.py _chon_dia_ban) không traceback, báo đúng nguyên nhân:
    bản ghi dung lượng kho lạ dạng (T7-102), Gmail không được chia sẻ địa bàn đang làm (T7-104), Đẩy tiếp bị runner từ chối (T7-103),
    Giải phóng khóa lúc mất mạng (T2-103, T2-304), lỗi kho khi liệt kê địa bàn (T2-301, T2-104), đăng nhập không xong vì lỗi ngoài KhoLoi
    (T2-105, T2-311). Chép từ bộ test tái lập của đợt rà soát (test_rs_t7a_kho_ui.py, test_rs_t2a_chay_buoc_thanh_ben.py,
    test_rs_t2_thong_bao.py), giữ ID trong tên hàm; `test_control_*` / `test_t2_an_toan_*` là rào chắn có sẵn (xanh trước và sau khi sửa).
    Chỉ Drive / Sheets giả (fixture kg của test_giao_dien_kho), không gọi Google."""

    dang_nhap = TestC1aKetNoiKho.dang_nhap
    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.mark.parametrize('ten,noi_dung,hong', [
        ('them_truong', json.dumps({**BAN_GHI, 'con_trong': 50}).encode(), False),          # máy quản trị chạy mã mới hơn: bỏ trường lạ
        ('json_hong', b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10', True),             # sửa tay trên Drive / file cụt
        ('luc_khac_dang', json.dumps({**BAN_GHI, 'luc': '2026-10-29 08:00:00'}).encode(), True),  # giờ không đúng dạng ...Z
        ('kieu_sai', json.dumps({**BAN_GHI, 'gioi_han': '100'}).encode(), True),            # số thành chuỗi khi sửa tay (RV-1)
    ])
    def test_t7_102_dung_luong_json_la_lam_vo_ca_app(self, kg, ten, noi_dung, hong):
        """_he_thong/dung_luong.json (việc nền máy quản trị ghi, mọi thành viên có quyền sửa _he_thong) không đọc được theo dạng mong
        đợi → kho_ui.tom_tat chỉ bắt KhoLoi → TypeError / JSONDecodeError / ValueError nổi lên ve_thanh_ben, vẽ trong app.py trước
        nav.run() → mọi trang của mọi máy thành viên chỉ còn traceback. ĐÚNG: thanh bên vẽ tiếp, nói bản ghi không đọc được. Sau review
        (RV-1): dung_luong.doc_ban_ghi_kho bỏ trường lạ nên bản ghi thêm trường vẫn đọc được — không cảnh báo."""
        kg.kk.ghi_bytes(dung_luong.BAN_GHI_KHO, noi_dung)
        kho_ui.lam_moi()
        _xoa_cache_c2a_thanh_ben()
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, f'[{ten}] {_loi(at)}'
        assert any('dung lượng kho' in w.value and 'không đọc được' in w.value for w in at.sidebar.warning) == hong, \
            [w.value for w in at.sidebar.warning]

    @pytest.mark.ngoai_goi
    def test_control_t7_102_quan_tri_tom_tat_chiu_ban_ghi_la(self, kg, monkeypatch):
        """Đối chứng: trang Quản trị kho đọc cùng file đã bắt (KhoLoi, ValueError, TypeError) → ban_ghi None, không vỡ. (Sau review RV-1
        bản ghi thêm trường đọc được nên đối chứng dùng JSON cụt.)"""
        monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk)
        kg.kk.ghi_bytes(dung_luong.BAN_GHI_KHO, b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10')
        kho_ui.lam_moi()
        tt = kho_ui.quan_tri_tom_tat()
        assert tt['ban_ghi'] is None and tt['email'] == KHO

    def test_t7_103_day_tiep_loi_runner_bi_rerun_xoa_thong_bao(self, kg):
        from kho import ke_hoach, vung_tam
        vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
        vt.ghi_trang_thai(pha='day', dia_ban=DB)
        kho_ui.lam_moi()
        at = AppTest.from_string(THANH_BEN_DAY_TIEP, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert any('chưa đẩy xong' in w.value for w in at.warning)
        at.button(key='kho_tiep_tuc').click().run()
        assert not at.exception, at.exception
        assert any('Đang chạy' in e.value for e in at.error), \
            f'Bấm ⬆ Đẩy tiếp lên kho, runner từ chối nhưng không thấy câu lỗi nào (error={[e.value for e in at.error]})'

    # ---------------------------------------------------------------- T7-104: Gmail không được chia sẻ địa bàn đang làm
    def test_t7_104_gmail_khong_duoc_chia_se_dia_ban_dang_lam_trang_so_bao_chua_co_so(self, kg, dang_nhap, monkeypatch):
        """Đổi sang Gmail chưa được chia sẻ địa bàn đang làm (hoặc quản trị vừa thu quyền): ô Địa bàn vẫn giữ t/p (app.py: hien not in
        ds → ds = [hien] + ds), thanh bên không nói gì; trang Sổ theo dõi báo 'Chưa có sổ theo dõi trên kho. Chạy Bước 2' dù sổ có.
        ĐÚNG: thanh bên báo Gmail chưa được chia sẻ địa bàn này, trang dừng ở lời nhắc đó (không nói sai nguyên nhân)."""
        _xoa_cache_c2a_thanh_ben()
        try:
            T.chay_tren_kho(nguon(('1_1',), ('1_2',)))                                  # An tạo sổ trên t/p
            dang_nhap['dang_nhap_moi'](CHI)
            at = AppTest.from_file(APP, default_timeout=60)
            at.run()
            assert not at.exception, at.exception
            assert at.sidebar.selectbox(key='dia_ban_chon').value == DB
            at.switch_page(SO_PAGE).run()
            assert not at.exception, at.exception
            bao = [w.value for w in at.sidebar.warning] + [e.value for e in at.sidebar.error]
            sai = [w.value for w in at.main.warning if 'Chưa có sổ theo dõi trên kho' in w.value]
            assert any('chia sẻ' in x for x in bao) and not sai, f'thanh bên: {bao}; trang: {sai}'
            assert any('chưa được chia sẻ địa bàn' in w.value for w in at.main.warning), [w.value for w in at.main.warning]
        finally:
            _xoa_cache_c2a_thanh_ben()

    # ---------------------------------------------------------------- T2-103 / T2-304: Giải phóng khóa lúc Drive lỗi
    def test_t2_103_giai_phong_khoa_loi_kho_khong_vo_thanh_ben(self, kg, monkeypatch):
        """T2-103: bấm 'Giải phóng khóa của máy này' đúng lúc Drive không phản hồi (KhoMatKetNoi từ drive_rest sau 8 lần thử).
        ĐÚNG: thanh bên hiện st.error nêu lỗi kho và vẽ tiếp; KHÔNG traceback — khối thanh bên vẽ trước nav.run() nên traceback ở đây làm
        hỏng mọi trang."""
        assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
        kho_ui.lam_moi()

        def mat_mang(*a, **kw):
            raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ReadTimeout)')
        monkeypatch.setattr(kg.k.dr, 'vao_thung_rac', mat_mang)
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        next(b for b in at.button if b.label == 'Giải phóng khóa của máy này').click().run()
        assert not at.exception, _loi(at)
        assert any('Drive không phản hồi' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_304_giai_phong_khoa_mat_ket_noi_vo_thanh_ben(self, monkeypatch):
        """T2-304: nút 'Giải phóng khóa của máy này' gọi khoa.giai_phong_cua_may không bắt KhoLoi → mất mạng / hết hạn đăng nhập lúc bấm =
        traceback đỏ ở thanh bên. ĐÚNG: st.error tiếng Việt với câu của KhoLoi, không có ngoại lệ chưa bắt."""
        cau_loi = 'Drive không phản hồi sau 8 lần thử (mất mạng)'

        def _giai_phong(k, ten=None):
            raise KhoMatKetNoi(cau_loi)

        class _Kho:                                        # kho_ui.ve_thanh_ben chỉ còn gọi ds_dia_ban() → liet_ke_dia_ban
            def liet_ke_dia_ban(self):
                return []

        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
        monkeypatch.setattr(kho_ui, 'ket_noi', lambda: (_Kho(), None))
        monkeypatch.setattr(kho_ui, 'tom_tat', lambda: _tom_tat_gia([SimpleNamespace(ten='t/p:bao_cao_ngay', het_han='2026-10-29T10:00:00Z')]))
        monkeypatch.setattr(khoa, 'giai_phong_cua_may', _giai_phong)
        kho_ui.lam_moi()
        try:
            at = AppTest.from_string(THANH_BEN, default_timeout=60).run()
            assert not at.exception, _loi(at)
            at.button(key='kho_giai_phong').click().run()
            assert not at.exception, _loi(at)
            assert any(cau_loi in e.value for e in at.error), [e.value for e in at.error]
        finally:
            kho_ui.lam_moi()

    # ---------------------------------------------------------------- T2-301 / T2-104: lỗi kho khi liệt kê địa bàn bị nuốt
    def test_t2_301_thanh_ben_bao_chua_duoc_chia_se_khi_kho_mat_ket_noi(self, dia_ban_tam, monkeypatch):
        """T2-301: kho_ui.ds_dia_ban bọc @_an_toan(list) nuốt KhoLoi khi liệt kê địa bàn → app.py vẽ 'Chưa có địa bàn nào được chia sẻ cho
        Gmail này trên kho' dù nguyên nhân thật là mất kết nối / hết hạn đăng nhập. ĐÚNG: thanh bên nêu đúng lỗi kho (câu của KhoLoi), không
        khẳng định 'chưa được chia sẻ'."""
        cau_loi = 'Drive không phản hồi sau 8 lần thử (mất mạng)'

        class _Kho:
            def liet_ke_dia_ban(self):
                raise KhoMatKetNoi(cau_loi)

        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(dia_ban_tam, 'DIA_BAN', None)                       # máy chưa chọn địa bàn → nhánh 'Chưa có địa bàn nào…'
        monkeypatch.setattr(kho_ui, 'ket_noi', lambda: (_Kho(), None))
        monkeypatch.setattr(kho_ui, 'tom_tat', _tom_tat_gia)
        monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
        kho_ui.lam_moi()
        try:
            at = AppTest.from_file(APP, default_timeout=60)
            at.run()
            assert not at.exception, _loi(at)
            loi = [e.value for e in at.sidebar.error]
            assert loi, 'thanh bên phải báo lỗi kho khi không liệt kê được địa bàn'
            assert any(cau_loi in v for v in loi) and not any('chưa được chia sẻ' in v.casefold() for v in loi), loi
        finally:
            kho_ui.lam_moi()

    def test_t2_104_loi_liet_ke_dia_ban_khong_thanh_cau_chua_duoc_chia_se(self, kg, monkeypatch):
        """T2-104: máy mới (cau_hinh.json chưa có địa bàn), đăng nhập xong, riêng truy vấn liệt kê địa bàn lỗi mạng (KhoMatKetNoi) trong
        khi about / dung lượng vẫn trả lời (tom_tat xong). ĐÚNG: thanh bên báo đúng lỗi kho (câu KhoMatKetNoi — kho_ui.loi_gan_nhat()),
        không khẳng định 'Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho'."""
        monkeypatch.setattr(config, 'DIA_BAN', '')

        def mat_mang():
            raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ConnectionError)')
        monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', mat_mang)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        loi = [e.value for e in at.error]
        assert any('Drive không phản hồi' in x for x in loi), loi
        assert not any(x.startswith('Chưa có địa bàn nào được chia sẻ') for x in loi), loi

    def test_t2_104_da_co_dia_ban_loi_liet_ke_thi_bao_khong_chan_trang(self, kg, monkeypatch):
        """T2-301 (vế đã có địa bàn): liệt kê địa bàn lỗi mạng khi cau_hinh.json đã có t/p → thanh bên báo lỗi kho (không im lặng), nhưng
        không coi là 'chưa được chia sẻ' và không chặn trang (lỗi thoáng qua, trang tự báo lỗi kho riêng nếu đọc không được)."""
        def mat_mang():
            raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ConnectionError)')
        monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', mat_mang)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        bao = [w.value for w in at.sidebar.warning] + [e.value for e in at.sidebar.error]
        assert any('Drive không phản hồi' in x for x in bao) and not any('chưa được chia sẻ' in x for x in bao), bao
        assert not any('chưa được chia sẻ' in w.value for w in at.main.warning)

    def test_t2_an_toan_kho_chua_duoc_chia_se_dia_ban_nao(self, kg, monkeypatch):
        """Control T2 (chế độ kho; app.py _chon_dia_ban): kho trả danh sách rỗng THẬT → câu 'Chưa có địa bàn nào được chia sẻ…' đúng, thân
        trang nhắc chọn / tạo, nút Thêm địa bàn mở hộp — không traceback. (Đối chứng với T2-104: lỗi mạng cũng ra câu này.)"""
        monkeypatch.setattr(config, 'DIA_BAN', '')
        monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', lambda: [])
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        assert any(e.value.startswith('Chưa có địa bàn nào được chia sẻ') for e in at.error)
        assert any('Chọn địa bàn ở thanh bên' in i.value for i in at.info)
        at.button(key='dia_ban_them').click().run()
        assert not at.exception, _loi(at)
        assert any(t.key == 'dia_ban_tinh' for t in at.text_input)

    @pytest.fixture
    def dang_nhap_may_chu(self):
        """Tiến trình kho_dang_nhap.py giữ ở mức tiến trình máy chủ (kho_ui._dang_nhap['p'], C6 T5-105 — không còn trong session_state):
        mỗi test bắt đầu và kết thúc không có lượt đăng nhập nào."""
        kho_ui._dang_nhap.clear()
        yield kho_ui._dang_nhap
        kho_ui._dang_nhap.clear()

    def test_t2_105_dang_nhap_khong_xong_khong_in_dong_traceback(self, kg, dang_nhap_may_chu):
        """T2-105: kho_dang_nhap.py chết vì lỗi Python không phải KhoLoi (thiếu thư viện, lỗi mã) → thanh bên in 'Đăng nhập không xong:
        <dòng cuối traceback>'. ĐÚNG: câu tiếng Việt cho người vận hành, traceback gập trong expander 'Chi tiết', không phải
        'ModuleNotFoundError: …' trần (mẫu dòng lỗi Python: tien_trinh.RE_LOI_PY)."""
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        dang_nhap_may_chu['p'] = _TienTrinhGia()
        at.run()
        assert not at.exception, _loi(at)
        loi = [e.value for e in at.error if e.value.startswith('Đăng nhập không xong')]
        assert loi, [e.value for e in at.error]
        assert not any(tien_trinh.RE_LOI_PY.search(x.split(': ', 1)[1]) for x in loi), loi
        assert any(e.label == 'Chi tiết' for e in at.expander)

    def test_t2_105_dong_x_cua_kho_dang_nhap_hien_nguyen_van(self, kg, dang_nhap_may_chu):
        """Đối chứng T2-105: tiến trình in '✗ <câu tiếng Việt>' (lỗi KhoLoi hay lỗi đã bắt) → thanh bên hiện đúng câu đó, không kèm Chi tiết."""
        class _Tt(_TienTrinhGia):
            def communicate(self):
                return ('Mở trang này để đăng nhập Google: …\n✗ Bạn đã bấm Hủy trên trang Google — bấm Đăng nhập Google lại\n', None)
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        dang_nhap_may_chu['p'] = _Tt()
        at.run()
        assert not at.exception, _loi(at)
        assert [e.value for e in at.error if e.value.startswith('Đăng nhập không xong')] == \
            ['Đăng nhập không xong: Bạn đã bấm Hủy trên trang Google — bấm Đăng nhập Google lại']
        assert not any(e.label == 'Chi tiết' for e in at.expander)

    @pytest.mark.parametrize('loi,cau', [
        (AccessDeniedError('(access_denied) '), 'bấm Hủy'),
        (Warning('Scope has changed from "a b" to "a".'), 'tích đủ quyền'),
        (ConnectionError("HTTPSConnectionPool(host='oauth2.googleapis.com', port=443): Max retries exceeded"), 'kiểm mạng'),
    ])
    def test_t2_311_kho_dang_nhap_loi_ngoai_kholoi_in_dong_x(self, monkeypatch, capsys, loi, cau):
        """T2-311: kho_dang_nhap.main chỉ bắt KhoLoi → bấm Hủy trên trang Google (oauthlib AccessDeniedError), bỏ tích quyền (Warning
        'Scope has changed'), mất mạng lúc đổi mã (ConnectionError) ra traceback, thanh bên in dòng cuối tiếng Anh. ĐÚNG: một dòng
        '✗ <câu tiếng Việt kèm cách xử lý>', mã thoát 1."""
        dn = load_script('kho_dang_nhap.py')

        def hong(vai):
            raise loi
        monkeypatch.setattr(dn, 'dang_nhap', hong)
        assert dn.main([]) == 1
        ra = capsys.readouterr().out.strip().splitlines()
        assert len(ra) == 1 and ra[0].startswith('✗ ') and cau in ra[0], ra
        assert not tien_trinh.RE_LOI_PY.match(ra[0][2:]), ra


# ======================================================================== từ test_rs_c2b_khoi_dong_lai.py
# ---------------------------------------------------------------- T4-109: _reap từ hai luồng
def _chay_song_song(*viec):
    loi = {}

    def boc(i, f):
        def _():
            try:
                f()
            except BaseException as e:      # noqa: BLE001
                loi[i] = e
        return _

    ts = [threading.Thread(target=boc(i, f), daemon=True) for i, f in enumerate(viec)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in ts), 'luồng treo'
    return loi


class _HaiLanDau:
    """Barrier chỉ chặn HAI lượt gọi đầu (hai luồng đua), các lượt sau đi thẳng; quá hạn chờ thì đi tiếp (khi đã có khóa, luồng
    thứ hai không vào được tới đây trong lúc luồng đầu chờ)."""

    def __init__(self):
        self.rao, self.dem, self.khoa = threading.Barrier(2), 0, threading.Lock()

    def __call__(self):
        with self.khoa:
            self.dem += 1
            cho = self.dem <= 2
        if cho:
            try:
                self.rao.wait(timeout=2)
            except threading.BrokenBarrierError:
                pass


# ---------------------------------------------------------------- T5-203: F5 tab khác giữa lượt
def _la_kho(ten):
    return ten == 'kho' or ten.startswith('kho.')


def _nap_lai_nhu_app(monkeypatch):
    """Như người bảo trì sửa một file trong scripts/kho rồi F5: kiem_tra() thấy mtime đổi → gỡ module kho (trừ BO_QUA)."""
    import streamlit as st
    goc = [SCRIPTS / 'kho']
    monkeypatch.setattr(nap_lai, '_mtime', {})
    assert nap_lai.kiem_tra(goc) == []                       # lần đầu: chụp
    f = next(f for f in nap_lai._mtime if f.name == 'kho.py')
    nap_lai._mtime[f] = -1                                   # = file vừa lưu (không chạm file thật)
    doi = nap_lai.kiem_tra(goc)
    assert any(x.endswith('kho.py') for x in doi) and 'kho.kho' not in sys.modules
    st.cache_data.clear()


@CAN_APPTEST
class TestC2bKhoiDongLai:
    """Rà soát 29/10 — cụm C2b (sửa cần khởi động lại giao diện): runner._reap đếm một việc hai lần (T4-109), lỗi kho của gói vừa
    nạp lại không khớp `except KhoLoi` cũ (T5-203), requirements ghim Streamlit thấp hơn API đang dùng (T2-305), showErrorDetails
    không đặt nên người vận hành thấy nguyên traceback (T2-306, người dùng chốt 'type')."""

    kg = staticmethod(test_so_theo_doi_kho.kg)

    def test_t4_109_reap_tu_hai_luong_chi_dem_mot_lan(self, tmp_path, monkeypatch):
        """_reap() được gọi từ luồng _pump và luồng giao diện (status()/finished_count()); kiểm `ended_at is None` rồi mới gán ở câu sau
        nên hai luồng cùng qua kiểm thì _finished tăng hai lần. Mong đợi: một việc kết thúc → finished_count() == 1."""
        r = runner.JobRunner(log_dir=tmp_path / 'logs')
        cho_poll, cho_now = _HaiLanDau(), _HaiLanDau()

        class ProcGia:
            returncode = 0
            pid = 1

            def poll(self):
                cho_poll()
                return 0

        class GioGia(datetime):
            @classmethod
            def now(cls, tz=None):
                cho_now()
                return datetime.now(tz)

        r._proc, r.started_at = ProcGia(), datetime.now()
        monkeypatch.setattr(runner, 'datetime', GioGia)
        loi = _chay_song_song(r.finished_count, r.status)
        assert not loi, f'luồng lỗi: {loi}'
        assert r.finished_count() == 1, f'_finished = {r._finished} cho MỘT việc'

    @pytest.fixture
    def giu_module_kho(self):
        """Chụp các module kho trước test, trả lại sau test (nap_lai trong test gỡ chúng khỏi sys.modules)."""
        cu = {n: m for n, m in sys.modules.items() if _la_kho(n)}
        yield
        for n in [n for n in sys.modules if _la_kho(n)]:
            sys.modules.pop(n, None)
        sys.modules.update(cu)

    @pytest.mark.ma_nguon
    def test_t5_203_nap_lai_giua_luot_loi_kho_van_bat_duoc(self, kg, monkeypatch, giu_module_kho):
        """Tab A đã chạy `from kho.loi import KhoLoi` đầu trang, chưa có kết nối; tab B F5 sau khi sửa code → nap_lai gỡ gói kho → tab A
        tạo kết nối bằng gói MỚI, lỗi kho bình thường (chưa đăng nhập) do gói mới ném. Mong đợi: vẫn là st.error, không traceback —
        kho.loi giữ một bản suốt tiến trình (nap_lai.BO_QUA)."""
        import streamlit as st
        T.chay_tren_kho(nguon(('1_1',),))
        monkeypatch.setenv('KHO_BACKEND', 'drive')

        def ket_noi_giua_luot():
            _nap_lai_nhu_app(monkeypatch)
            import kho  # noqa: F401
            from kho.loi import KhoChuaDangNhap
            raise KhoChuaDangNhap('Chưa đăng nhập Gmail trên máy này')
        monkeypatch.setattr(tracker_io, 'ket_noi_kho', ket_noi_giua_luot)
        st.cache_resource.clear()
        st.cache_data.clear()
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '4_so_theo_doi.py'), default_timeout=60)
        at.run()
        try:
            assert not at.exception, f'trang vỡ: {at.exception[0].message if at.exception else ""}'
            assert any(e.value.startswith('Không đọc được sổ trên kho Drive:') for e in at.error)
        finally:
            st.cache_resource.clear()

    def test_t5_203_kho_loi_khong_bi_go_khi_nap_lai(self):
        assert 'kho.loi' in nap_lai.BO_QUA

    # ---------------------------------------------------------------- T2-305, T2-306: requirements và config.toml
    @pytest.mark.ma_nguon
    def test_t2_305_requirements_streamlit_toi_thieu_du_cho_api_dang_dung(self):
        """ui/ dùng shortcut= của form_submit_button và data=<hàm> của download_button (có từ Streamlit 1.52), width='stretch' cho nút
        (1.48). Máy có sẵn bản cũ thỏa ràng buộc thấp hơn thì pip không nâng → trang vỡ. Mong đợi: requirements ghim >= 1.52 và
        chay_giao_dien.bat kiểm cùng mức đó."""
        API = (('shortcut=', (1, 52)), ("width='stretch'", (1, 48)))
        files = sorted((ROOT / 'ui').rglob('*.py'))
        dung = {ten: [p for p in files if ten in p.read_text(encoding='utf-8')] for ten, _ in API}
        assert all(dung.values()), dung
        can = max(v for ten, v in API if dung[ten])
        m = re.search(r'^streamlit>=(\d+)\.(\d+)', (ROOT / 'requirements.txt').read_text(encoding='utf-8'), re.M)
        assert (int(m.group(1)), int(m.group(2))) >= can
        bat = (ROOT / 'chay_giao_dien.bat').read_text(encoding='utf-8')
        assert f'({can[0]}, {can[1]})' in bat, 'chay_giao_dien.bat phải kiểm phiên bản Streamlit tối thiểu'

    def test_t2_306_show_error_details_chi_hien_loai_loi(self):
        cfg = tomllib.loads((ROOT / '.streamlit' / 'config.toml').read_text(encoding='utf-8'))
        assert cfg['client']['showErrorDetails'] == 'type'


# ======================================================================== từ test_rs_c5b_hai_tab.py
def _app():
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _hai_dia_ban_co_hai_bo(cfg):
    """t/p và t/q mỗi địa bàn hai bộ (Trước / Sau quy hoạch — tên gợi ý mặc định nên mã bộ trùng nhau), mỗi bộ một .dgn + một tờ."""
    root, mau = cfg.DATA_ROOT, cfg.PROJECT_ROOT
    cfg.tao_dia_ban('t', 'q', root=root)
    for db in ('t/q', 't/p'):                                  # kết thúc ở t/p (địa bàn của fixture)
        cfg.dat_dia_ban(db, root=root, root_mau=mau, luu=True)
        BD.tao_bo('Trước quy hoạch')
        BD.tao_bo('Sau quy hoạch')
        for ma in ('truoc_quy_hoach', 'sau_quy_hoach'):
            tm = cfg.thu_muc_bo_ban_do(ma)
            tm['DGN'].mkdir(parents=True, exist_ok=True)
            (tm['DGN'] / 'DC81.dgn').write_bytes(b'dgn')
            tm['JSON'].mkdir(parents=True, exist_ok=True)
            (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    return {db: root / 'data' / db / 'dau_vao' / 'ban_do' / 'truoc_quy_hoach' / 'DC81.dgn' for db in ('t/p', 't/q')}


def _chan_runner(monkeypatch):
    """runner.start giả: ghi lại lời gọi, không chạy xuat_ban_do.py (không mở MicroStation)."""
    from core.runner import get_runner
    goi = []
    monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args, extra_env)))
    return goi


def _chon_dgn(at, ten, nd):
    next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value((ten, nd, 'application/octet-stream')).run()
    assert not at.exception, at.exception


@CAN_APPTEST
class TestC5bHaiTab:
    """Rà soát C5b (T5-101, chép từ hunter T5 đợt B): hai tab Streamlit cùng máy dùng chung module config (địa bàn là biến của cả tiến
    trình). Tab khác đổi địa bàn thì cú bấm của tab này (vẽ cho địa bàn cũ) không được chạy trên địa bàn mới — trang nạp lại theo địa bàn
    mới, báo rõ thao tác vừa bấm đã bị bỏ.

    Hai tab = hai AppTest cùng tiến trình (như hai tab trình duyệt dùng chung tiến trình Streamlit)."""

    mgr_chung = test_rs_kho.TestC5bTaiLen.mgr_chung

    @pytest.fixture(autouse=True)
    def _cache_sach(self):
        st.cache_data.clear()
        st.cache_resource.clear()
        yield
        st.cache_data.clear()
        st.cache_resource.clear()

    def test_tab_cu_bam_xoa_hai_bo_xoa_bo_cua_dia_ban_tab_kia_vua_chon(self, dia_ban_tam):
        """T5-101. Tab B mở Bản đồ địa bàn t/p, chọn bộ 'Trước quy hoạch', mở popover 'Xóa bộ Trước quy hoạch' (nội dung tính cho t/p).
        Tab A (cùng máy) đổi ô Địa bàn sang t/q. Tab B bấm 'Xóa hẳn bộ' → trước khi sửa: lượt chạy lại của tab B đọc config.DIA_BAN = t/q
        (biến toàn tiến trình), app.py lặng lẽ đổi ô Địa bàn của tab B theo, nút cùng key vẫn nhận cú bấm → BD.xoa_bo xóa bộ của t/q.
        MONG ĐỢI: bộ của t/q còn nguyên, tab B hiện địa bàn t/q kèm cảnh báo thao tác vừa bấm không được thực hiện."""
        cfg = dia_ban_tam
        dgn = _hai_dia_ban_co_hai_bo(cfg)
        tab_b = _app()
        tab_b.switch_page('views/5_ban_do.py').run()
        assert not tab_b.exception, tab_b.exception
        tab_b.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
        assert not tab_b.exception, tab_b.exception
        assert tab_b.button(key='btn_xoa_bo_truoc_quy_hoach').label == 'Bỏ bộ, dời .dgn sang _cu_'        # popover xóa vẽ cho t/p
        assert tab_b.selectbox(key='dia_ban_chon').value == 't/p'

        tab_a = _app()
        tab_a.selectbox(key='dia_ban_chon').select('t/q').run()
        assert not tab_a.exception, tab_a.exception
        assert cfg.DIA_BAN == 't/q'
        assert not [w.value for w in tab_a.warning if 'tab khác' in w.value]           # tab tự đổi thì không cảnh báo

        tab_b.button(key='btn_xoa_bo_truoc_quy_hoach').click().run()
        assert not tab_b.exception, tab_b.exception
        canh_bao = [w.value for w in tab_b.warning]
        print('t/p còn:', dgn['t/p'].exists(), '| t/q còn:', dgn['t/q'].exists(), '| ô Địa bàn tab B:',
              tab_b.selectbox(key='dia_ban_chon').value, '| cảnh báo:', canh_bao[:3])
        assert dgn['t/q'].exists(), ('Cú bấm "Xóa hẳn bộ" của tab đang hiển thị t/p đã xóa bộ "Trước quy hoạch" của t/q '
                                     '(địa bàn tab khác vừa chọn) — không cảnh báo')
        assert dgn['t/p'].exists()
        assert tab_b.selectbox(key='dia_ban_chon').value == 't/q'
        assert any('tab khác' in c and 'KHÔNG được thực hiện' in c for c in canh_bao), canh_bao
        tab_b.run()                                                 # lượt sau: cảnh báo chỉ hiện một lần
        assert not tab_b.exception, tab_b.exception
        assert not [w.value for w in tab_b.warning if 'tab khác' in w.value]

    def test_control_chinh_tab_doi_dia_ban_khong_canh_bao(self, dia_ban_tam):
        """CONTROL: tab tự đổi ô Địa bàn thì chuyển ngay, không báo 'đổi ở tab khác' (hộp Thêm địa bàn: AppTest không giữ st.dialog
        mở qua lượt chạy lại nên không thử ở đây)."""
        cfg = dia_ban_tam
        _hai_dia_ban_co_hai_bo(cfg)
        tab = _app()
        tab.selectbox(key='dia_ban_chon').select('t/q').run()
        assert not tab.exception, tab.exception
        assert cfg.DIA_BAN == 't/q' and tab.selectbox(key='dia_ban_chon').value == 't/q'
        tab.run()
        assert not tab.exception, tab.exception
        assert not [w.value for w in tab.warning if 'tab khác' in w.value]

    def test_rv1_tab_cu_chon_file_dgn_khong_ghi_de_dia_ban_tab_kia_vua_chon(self, dia_ban_tam, monkeypatch, mgr_chung):
        """RV-1 (rà soát bản sửa T5-101). Khung tải .dgn dùng on_change=_bat_dau_doc — Streamlit chạy callback TRƯỚC thân app.py nên
        _dia_ban_doi_o_tab_khac() chưa kịp chặn: callback đọc cfg.DIA_BAN (= địa bàn tab kia vừa chọn), ghi đè DC81.dgn của t/q và chạy
        đọc trên t/q, rồi app.py mới báo 'thao tác vừa bấm KHÔNG được thực hiện' (sai). MONG ĐỢI: .dgn của t/q không đổi, không chạy đọc,
        tab B báo chọn lại file; file bị bỏ không nằm lại bộ nhớ Streamlit (chọn lại thì chỉ bản mới được đọc)."""
        cfg = dia_ban_tam
        dgn = _hai_dia_ban_co_hai_bo(cfg)
        goi = _chan_runner(monkeypatch)
        tab_b = _app()
        tab_b.switch_page('views/5_ban_do.py').run()
        assert not tab_b.exception, tab_b.exception
        tab_b.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
        assert not tab_b.exception, tab_b.exception

        tab_a = _app()
        tab_a.selectbox(key='dia_ban_chon').select('t/q').run()
        assert not tab_a.exception, tab_a.exception
        assert cfg.DIA_BAN == 't/q'

        _chon_dgn(tab_b, 'DC81.dgn', b'dgn cua t/p')
        canh_bao, loi = [w.value for w in tab_b.warning], [e.value for e in tab_b.error]
        print('t/q:', dgn['t/q'].read_bytes(), '| t/p:', dgn['t/p'].read_bytes(), '| runner.start:', goi, '| lỗi:', loi[:3])
        assert dgn['t/q'].read_bytes() == b'dgn', 'file .dgn chọn ở tab đang hiển thị t/p đã ghi đè .dgn của t/q (địa bàn tab kia vừa chọn)'
        assert dgn['t/p'].read_bytes() == b'dgn'
        assert goi == [], f'lệnh đọc vẫn chạy trên địa bàn mới: {goi}'
        assert any('tab khác' in c and 'KHÔNG được thực hiện' in c for c in canh_bao), canh_bao
        assert any('tab khác' in e and 'chọn lại file' in e for e in loi), loi
        assert _con_giu(mgr_chung) == 0

    def test_control_rv1_cung_tab_chon_file_dgn_ghi_va_doc_tren_dia_ban_dang_hien(self, dia_ban_tam, monkeypatch):
        """CONTROL: không tab nào đổi địa bàn → chọn file là ghi vào bộ đang chọn của địa bàn đang hiển thị và chạy đọc ngay."""
        cfg = dia_ban_tam
        dgn = _hai_dia_ban_co_hai_bo(cfg)
        goi = _chan_runner(monkeypatch)
        tab = _app()
        tab.switch_page('views/5_ban_do.py').run()
        tab.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
        assert not tab.exception, tab.exception
        _chon_dgn(tab, 'DC81.dgn', b'dgn moi')
        assert dgn['t/p'].read_bytes() == b'dgn moi' and dgn['t/q'].read_bytes() == b'dgn'
        assert len(goi) == 1 and goi[0][3] == {'GTDD_DIA_BAN': 't/p'} and '--bo' in goi[0][2] and 'truoc_quy_hoach' in goi[0][2], goi
        assert not [e.value for e in tab.error if 'tab khác' in e.value]


# ======================================================================== từ test_rs_c2c_chay_buoc.py
PAGES = ROOT / 'ui' / 'views'


@CAN_APPTEST
class TestC2cChayBuoc:
    """Rà soát C2c — trang Chạy bước (ui/trang/chay_buoc.py, ui/core/commands.py): máy 1 nhân (T2-101), khối Sẵn sàng? Bước 5 với bảng
    rà soát hỏng (T2-102), Lịch sử chạy khi log bị xóa giữa lúc liệt kê và lúc đọc (T2-108), ô Mã phiên mới (T8-105). Dữ liệu giả trên
    thư mục tạm (dia_ban_tam)."""

    @pytest.mark.parametrize('n_cpu', [1, None])
    def test_t2_101_slider_song_song_may_mot_nhan_khong_vo_trang(self, dia_ban_tam, monkeypatch, n_cpu):
        """T2-101: máy 1 nhân, hoặc os.cpu_count() trả None (máy ảo / container): slider 'Hồ sơ xử lý song song' min = max = 1 →
        StreamlitInvalidMinMaxError. ĐÚNG: trang Bước 4 vẫn vẽ (caption '1 hồ sơ một lúc'), lệnh chạy với 1 hồ sơ."""
        monkeypatch.setattr(os, 'cpu_count', lambda: n_cpu)
        at = AppTest.from_file(str(PAGES / '2_luong_ocr.py'), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        at.segmented_control(key='ocr_stage_sel').set_value(4).run()
        assert not at.exception, _loi(at)
        assert any(m.value.startswith('#### Bước 4') for m in at.markdown)
        assert any('1 hồ sơ một lúc' in c.value for c in at.caption), [c.value for c in at.caption]

    @pytest.mark.parametrize('kieu_hong', ['nua_file', 'thieu_sheet'])
    def test_t2_102_san_sang_buoc5_bang_ra_soat_hong_khong_vo_trang(self, dia_ban_tam, kieu_hong):
        """T2-102: phiên Bước 4 đã xong nhưng ra_soat.xlsx hỏng (ghi dở) hoặc bị lưu đè bằng file không có sheet 'Rà soát'. ĐÚNG: khối
        "Sẵn sàng?" của Bước 5 báo ❌ không đọc được bảng rà soát kèm cách dựng lại, trang vẫn vẽ (trước: traceback BadZipFile, hoặc
        SystemExit của read_review làm trang cụt sau 'Sẵn sàng?')."""
        td = dia_ban_tam.thu_muc_dot('p1')
        td['HO_SO'].mkdir(parents=True)
        td['MANIFEST'].write_text('{}', encoding='utf-8')
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        if kieu_hong == 'nua_file':
            td['RA_SOAT'].write_bytes(b'PK\x03\x04 nua file xlsx bi cat khi dang ghi')
        else:
            import openpyxl
            wb = openpyxl.Workbook()
            wb.active.title = 'Sheet1'
            wb.save(td['RA_SOAT'])
        at = AppTest.from_file(str(PAGES / '2_luong_ocr.py'), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        at.segmented_control(key='ocr_stage_sel').set_value(5).run()
        assert not at.exception, _loi(at)
        assert any(e.label == 'Log' for e in at.expander), ('trang cụt, không báo lỗi', [m.value for m in at.markdown])
        loi = [m.value for m in at.markdown if m.value.startswith('❌') and 'rà soát' in m.value]
        assert loi and 'Chỉ tạo lại bảng rà soát' in loi[0], [m.value for m in at.markdown]

    def test_t2_108_lich_su_chay_log_bi_xoa_giua_liet_ke_va_doc(self, dia_ban_tam, monkeypatch):
        """T2-108: mục Lịch sử chạy đọc read_bytes() cho tới 20 file log ở MỌI lượt vẽ; file bị xóa / dọn giữa lúc liệt kê và lúc đọc →
        FileNotFoundError. ĐÚNG: nút Tải chỉ đọc file khi bấm (truyền hàm cho download_button), trang vẫn vẽ."""
        d = dia_ban_tam.HE_THONG_LOG_UI
        d.mkdir(parents=True, exist_ok=True)
        (d / '20261029_100000_1_process_land_data.log').write_text('[1] x\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
        goc = tien_trinh.lich_su_log

        def liet_ke_roi_mat_file(thu_muc, n=20):
            ls = goc(thu_muc, n)
            for x in ls:
                x['file'].unlink()                  # dọn log đúng giữa liệt kê và read_bytes
            return ls
        monkeypatch.setattr(tien_trinh, 'lich_su_log', liet_ke_roi_mat_file)
        at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)

    def test_t2_108_control_tai_log_hien_tai_file_mat_khong_vo(self, dia_ban_tam, monkeypatch, tmp_path):
        """Control (xanh trước và sau): status['log_file'] trỏ file đã bị xóa → nút ⬇ Tải .log bị bỏ (except OSError), trang vẫn vẽ."""
        from core.runner import get_runner
        r = get_runner()
        monkeypatch.setattr(r, 'is_running', lambda: False)
        monkeypatch.setattr(r, 'tail', lambda n=400: '--- kết thúc, mã thoát 0 ---')
        monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 1 — Gộp, lọc, phân loại', 'elapsed': '0 phút 3 giây',
                                                  'argv': ['1_process_land_data.py', '--dot', 'p1'], 'returncode': 0,
                                                  'log_file': str(tmp_path / 'da_xoa.log')})
        at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        assert not any(b.proto.label == '⬇ Tải .log' for b in at.get('download_button'))

    @pytest.mark.parametrize('ma', ['29/10', '..', 'C:\\ngoai', 'a\\b', 'phien?1', ''])
    def test_t8_105_o_ma_phien_moi_tu_choi_ma_khong_hop_le(self, dia_ban_tam, ma):
        """T8-105: ô 'Mã phiên mới' nhận mã '29/10' (gõ ngày theo thói quen), '..', đường dẫn tuyệt đối… ĐÚNG: báo lỗi ngay ở ô, không dựng
        lệnh, trang không traceback (thu_muc_dot từ chối mã đó)."""
        at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
        at.run()
        at.text_input(key='excel_ma_dot_moi').set_value(ma).run()
        assert not at.exception, _loi(at)
        assert any('Mã phiên' in e.value for e in at.error), [e.value for e in at.error]
        assert not any(b.label == '▶ Chạy' for b in at.button)


# ======================================================================== từ test_rs_c4a_chay_buoc.py
MOI = '＋ Phiên mới…'
NHAN_B1 = 'Bước 1 — Gộp, lọc, phân loại'


def _run(page):
    at = AppTest.from_file(str(VIEWS / page), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _khoi(node, loai):
    """Mọi khối (popover, expander…) loại `loai` dưới node."""
    out = []
    for c in getattr(node, 'children', {}).values():
        p = getattr(c, 'proto', None)
        if p is not None and type(p).__name__ == 'Block' and p.WhichOneof('type') == loai:
            out.append(c)
        out += _khoi(c, loai)
    return out


def _excel(cfg, *ten):
    cfg.INPUT_EXCEL.mkdir(parents=True, exist_ok=True)
    for t in ten:
        (cfg.INPUT_EXCEL / t).write_bytes(b'')


# ---------------------------------------------------------------- T6-101: CSS trong st.html không có chuỗi giống thẻ HTML
QUY_TAC_DOMPURIFY = re.compile(r'<[/\w!]')          # DOMPurify 3.4.16 (SAFE_FOR_XML): phần tử có text khớp mẫu này bị gỡ cả thẻ


def _than_st_html(file):
    cay = ast.parse(file.read_text(encoding='utf-8'))
    return [n.args[0].value for n in ast.walk(cay)
            if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'html' and n.args
            and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)]


# ---------------------------------------------------------------- T6-202: vừa chạy xong với '＋ Phiên mới…'
class _RunnerXong:
    """JobRunner giả: start() 'chạy' Bước 1 xong ngay (ghi PHAN_LOAI_DAT.xlsx của phiên như script thật), mã thoát 0."""

    def __init__(self, cfg):
        self.cfg, self.goi, self.chay, self.argv, self.label = cfg, [], False, [], None
        self.started_at = self.ended_at = None

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay or not self.label else 0, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return len(self.goi)

    def tail(self, n=400):
        return '✅ xong\n--- kết thúc, mã thoát 0 ---' if self.label else ''

    def start(self, label, script, args, extra_env=None):
        self.goi.append((label, script, list(args)))
        self.label, self.argv = label, [script, *args]
        ma = args[args.index('--dot') + 1]
        td = self.cfg.thu_muc_dot(ma)
        td['PHAN_LOAI'].mkdir(parents=True, exist_ok=True)
        (td['PHAN_LOAI'] / self.cfg.PHAN_LOAI_FILE).write_bytes(b'')
        self.started_at = self.ended_at = datetime.now()

    def stop(self):
        self.chay = False


# ---------------------------------------------------------------- T5-106: việc xong vẽ lại cả trang hai lần
class _RunnerBuoc1:
    """JobRunner giả: Bước 1 của luồng Excel đang chạy, rồi xong."""

    def __init__(self):
        self.chay, self.started_at, self.ended_at = True, datetime.now(), None
        self.label, self.argv = 'Bước 1', ['1_process_land_data.py', '--dot', 'p1']

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay else 0, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0 if self.chay else 1

    def tail(self, n=400):
        return '== Bước 1 ==\n✓ xong'

    def stop(self):
        self.chay = False


# ---------------------------------------------------------------- T4-206: lệnh hiển thị bọc nháy đúng cho PowerShell
KY_TU_VO = ['A&B(1).xlsx', "A'B.xlsx", 'A|B.xlsx', 'A;B.xlsx', 'TDP_A(1).xlsx', 'A$B.xlsx', 'A{B}.xlsx', 'A`B.xlsx', 'A,B.xlsx',
            'TDP Bích Động (1).xlsx']


@CAN_APPTEST
class TestC4aChayBuoc:
    """Rà soát C4a — trang Chạy bước (ui/trang/chay_buoc.py), thanh bên / app.py và lệnh hiển thị (ui/core/commands.py): dải biểu tượng thanh
    bên thu gọn bị DOMPurify gỡ vì chú thích CSS có '<header…>' (T6-101); vừa chạy xong với '＋ Phiên mới…' thì cảnh báo 'sẽ bị ghi đè' về
    chính phiên vừa tạo (T6-202); việc xong vẽ lại cả trang hai lần (T5-106); thiếu help ở hai ô Excel (T6-106); cảnh báo Bước 1 nhắc
    '--cu' / '--da-xu-ly' (T6-107); đầu trang / tiêu đề tab hiện mã địa bàn không dấu (T6-111); ô bắt buộc rỗng hiện chữ Anh 'No options to
    select' (T6-203); nút dừng và nút tải lệch nhãn (T6-102, T6-104); câu không nói bước tiếp (T2-310); lệnh 'chép chạy tay trong PowerShell'
    không bọc nháy ký tự PowerShell hiểu khác (T4-206). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t6_giao_dien_mat.py,
    test_rs_t6_tham_dinh_anh.py, test_rs_t5_hai_tab_cache.py, test_rs_t4b_tien_trinh_ngoai.py), giữ ID trong tên hàm. Chỉ dữ liệu giả."""

    @pytest.mark.ma_nguon
    def test_t6_101_css_st_html_khong_co_chuoi_giong_the(self):
        """T6-101: st.html chỉ có <style> đi qua DOMPurify của frontend Streamlit (không bật JS); nội dung <style> — kể cả chú thích — có
        '<' theo sau chữ, '/' hay '!' thì cả thẻ style bị gỡ, CSS không vào trang (dải biểu tượng 60 px của thanh bên thu gọn không bao giờ
        hiện). ĐÚNG: không file giao diện nào truyền CSS như vậy vào st.html."""
        loi = []
        for f in sorted((ROOT / 'ui').rglob('*.py')):
            for than in _than_st_html(f):
                for css in re.findall(r'<style[^>]*>(.*?)</style>', than, flags=re.S | re.I):
                    m = QUY_TAC_DOMPURIFY.search(css)
                    if m:
                        loi.append(f'{f.relative_to(ROOT)}: …{css[max(0, m.start() - 30): m.start() + 40]}…')
        assert _than_st_html(ROOT / 'ui' / 'app.py'), 'không thấy st.html trong ui/app.py'
        assert not loi, f'CSS trong st.html chứa chuỗi giống thẻ → DOMPurify gỡ cả <style>: {loi}'

    def test_t6_202_chay_xong_voi_phien_moi_o_ma_phien_chuyen_sang_ma_vua_chay(self, dia_ban_tam, monkeypatch):
        """T6-202: Bước 1 với '＋ Phiên mới…' + mã 'phien_x', bấm ▶ Chạy, việc xong: ô 'Mã phiên đang làm' vẫn ở '＋ Phiên mới…' nên ngay
        trên khung xanh 'xong' hiện cảnh báo 'Mã phiên "phien_x" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' về chính phiên vừa
        tạo. ĐÚNG: ô chuyển sang 'phien_x' (gán session_state trước khi vẽ ô — docs/bao-tri.md mục 4), và trong lúc trang còn hiện khung
        'xong' của chính Bước 1 phiên đó thì không cảnh báo ghi đè; chọn lại '＋ Phiên mới…' sau đó thì ô ở yên đó."""
        from trang import chay_buoc
        cfg = dia_ban_tam
        _excel(cfg, 'TDP Gia A_1.xlsx')
        r = _RunnerXong(cfg)
        monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
        at = _run('1_luong_excel.py')
        at.segmented_control(key='excel_stage_sel').set_value(1).run()
        at.text_input(key='excel_ma_dot_moi').set_value('phien_x').run()
        assert not at.exception, at.exception
        assert at.selectbox(key='excel_chon_dot').value == MOI and not any('sẽ bị ghi đè' in w.value for w in at.warning)
        at.button(key='excel_chay').click().run()
        assert not at.exception, at.exception
        assert r.goi and r.goi[0][1] == '1_process_land_data.py'
        assert any(s.value.startswith(f'{NHAN_B1} — xong') for s in at.success), [s.value for s in at.success]
        ghi_de = [w.value for w in at.warning if 'sẽ bị ghi đè' in w.value]
        assert not ghi_de, f'vừa chạy xong đã cảnh báo ghi đè chính phiên vừa tạo: {ghi_de}'
        assert at.selectbox(key='excel_chon_dot').value == 'phien_x'
        at.run()                                                     # lượt sau: ô vẫn ở phiên vừa chạy
        assert at.selectbox(key='excel_chon_dot').value == 'phien_x'
        at.selectbox(key='excel_chon_dot').set_value(MOI).run()      # người dùng chọn lại Phiên mới: không bị kéo về
        assert not at.exception, at.exception
        assert at.selectbox(key='excel_chon_dot').value == MOI

    def test_t6_202_control_phien_da_co_buoc1_van_canh_bao_ghi_de(self, dia_ban_tam):
        """Rào chắn: chọn một phiên đã có kết quả Bước 1 (không phải việc vừa xong trên trang) ở Bước 1 thì vẫn cảnh báo 'sẽ bị ghi đè'."""
        cfg = dia_ban_tam
        _excel(cfg, 'TDP Gia A_1.xlsx')
        td = cfg.thu_muc_dot('phien_y')
        td['PHAN_LOAI'].mkdir(parents=True)
        (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
        at = _run('1_luong_excel.py')
        at.selectbox(key='excel_chon_dot').set_value('phien_y').run()
        at.segmented_control(key='excel_stage_sel').set_value(1).run()
        assert not at.exception, at.exception
        assert 'Mã phiên "phien_y" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]

    def test_t5_106_viec_xong_chi_ve_lai_ca_trang_mot_lan(self, dia_ban_tam, monkeypatch):
        """T5-106: lượt chạy lại cả trang sau khi việc xong (fragment _tien_do gọi st.rerun) gặp fragment _log còn cờ was_running →
        st.rerun() lần nữa: hai lượt vẽ lại cả trang liền nhau. ĐÚNG: một lượt (_tien_do hạ cờ trước khi chạy lại)."""
        from core import tien_trinh
        from trang import chay_buoc
        r = _RunnerBuoc1()
        monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
        dem = []
        goc = tien_trinh.trang_thai_dot
        monkeypatch.setattr(tien_trinh, 'trang_thai_dot', lambda *a, **kw: dem.append(1) or goc(*a, **kw))
        at = _run('1_luong_excel.py')
        assert at.session_state['excel_was_running'] is True
        r.chay = False                                              # việc vừa xong
        dem.clear()
        at.run()                                                    # = lượt chạy lại cả trang do _tien_do gọi st.rerun()
        assert not at.exception, at.exception
        assert len(dem) == 1, f'{len(dem)} lượt vẽ lại cả trang cho một lần việc xong'

    # ---------------------------------------------------------------- T6-102: nút dừng '⏹ Dừng' có xác nhận
    def test_t6_102_chay_buoc_nut_dung_nhan_chung_co_xac_nhan(self, dia_ban_tam, monkeypatch):
        """T6-102: nút dừng mỗi trang một kiểu ('⏹ Dừng việc đang chạy' / '■ Dừng' / 'Hủy'). ĐÚNG: nhãn chung '⏹ Dừng', bấm mở hộp, phải
        bấm 'Xác nhận dừng' mới dừng."""
        from trang import chay_buoc
        r = _RunnerBuoc1()
        monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
        at = _run('1_luong_excel.py')
        assert [p.proto.popover.label for p in _khoi(at.main, 'popover')] == ['⏹ Dừng']
        at.button(key='excel_xac_nhan_dung').click().run()
        assert not at.exception, at.exception
        assert not r.chay

    # ---------------------------------------------------------------- T6-106 / T6-107 / T6-203: ô Excel Bước 0–1
    def test_t6_106_o_file_cu_va_tong_hop_co_help(self, dia_ban_tam):
        """T6-106: 'File TDP mới' có help, 'File TDP cũ để gộp' và 'Tổng hợp thửa đã xử lý' (quyết định Bước 1 có gộp / lọc) không có.
        ĐÚNG: cả ba có help nói khi nào chọn, khi nào để trống."""
        _excel(dia_ban_tam, 'TDP Gia A_1.xlsx', 'TDP Gia A_2.xlsx')
        at = _run('1_luong_excel.py')
        for key, chu in (('excel_moi', 'file cũ'), ('excel_cu', 'để trống'), ('excel_dxl', 'để trống')):
            h = at.selectbox(key=key).help
            assert h and chu in h, (key, h)

    def test_t6_107_canh_bao_buoc1_noi_ten_o_tren_trang(self, dia_ban_tam):
        """T6-107: cảnh báo Bước 1 'Không có --cu: …' / 'Không có --da-xu-ly: …' nhắc tham số dòng lệnh. ĐÚNG: nói tên ô trên trang."""
        _, _, w = commands.build_argv(1, {'moi': 'a.xlsx', 'run_id': 'dot1', 'tdp': 'A'})
        assert 'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp' in w
        assert 'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý' in w
        assert not any('--' in x for x in w), w

    def test_t6_203_o_file_tdp_moi_rong_co_chu_viet(self, dia_ban_tam):
        """T6-203: địa bàn chưa có Excel → ô bắt buộc 'File TDP mới' không có lựa chọn; selectbox không đặt placeholder nên frontend hiện
        chữ Anh 'No options to select'. ĐÚNG: placeholder tiếng Việt."""
        at = _run('1_luong_excel.py')
        sb = at.selectbox(key='excel_moi')
        assert list(sb.options) == [] and sb.proto.placeholder == '(chưa có file)'

    # ---------------------------------------------------------------- T6-111: tên địa bàn có dấu ở đầu trang và tiêu đề tab
    def test_t6_111_dau_trang_chay_buoc_hien_ten_dia_ban_co_dau(self, dia_ban_tam):
        """T6-111: thanh bên hiện 'Tỉnh Giả › Phường Giả' nhưng đầu trang Chạy bước hiện mã thư mục 't/p'. ĐÚNG: cùng tên có dấu."""
        dia_ban_tam.luu_ten_dia_ban('t/p', 'Tỉnh Giả', 'Phường Giả', root=dia_ban_tam.DATA_ROOT)
        at = _run('1_luong_excel.py')
        assert any(m.value.startswith('**Địa bàn** Tỉnh Giả › Phường Giả') for m in at.markdown), [m.value for m in at.markdown][:3]

    def test_t6_111_tieu_de_tab_ten_dia_ban_co_dau(self, dia_ban_tam, monkeypatch):
        """T6-111: tiêu đề tab 'GTDD — t/p'. ĐÚNG: 'GTDD — Tỉnh Giả › Phường Giả'; địa bàn chưa nhớ tên có dấu thì mã thư mục."""
        import streamlit as st
        goi, goc = [], st.set_page_config
        monkeypatch.setattr(st, 'set_page_config', lambda **kw: (goi.append(kw), goc(**kw)))
        at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
        at.run()
        assert goi[-1]['page_title'] == 'GTDD — t/p'
        dia_ban_tam.luu_ten_dia_ban('t/p', 'Tỉnh Giả', 'Phường Giả', root=dia_ban_tam.DATA_ROOT)
        at.run()
        assert not at.exception, at.exception
        assert goi[-1]['page_title'] == 'GTDD — Tỉnh Giả › Phường Giả'

    # ---------------------------------------------------------------- T6-104: nút tải '⬇ Tải …'
    def test_t6_104_lich_su_chay_nut_tai_co_mui_ten(self, dia_ban_tam):
        """T6-104: nút tải log ở Lịch sử chạy là 'Tải' trơn (khối Log là '⬇ Tải .log'). ĐÚNG: mọi nút tải bắt đầu '⬇ Tải'."""
        d = dia_ban_tam.HE_THONG_LOG_UI
        d.mkdir(parents=True, exist_ok=True)
        (d / '20261029_080000_1_process_land_data.log').write_text('✓ xong\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
        at = _run('1_luong_excel.py')
        nhan = [b.proto.label for b in at.get('download_button')]
        assert nhan and all(n.startswith('⬇ Tải') for n in nhan), nhan

    # ---------------------------------------------------------------- T2-310 (c): câu báo nói bước tiếp
    def test_t2_310_chay_buoc_canh_bao_trong_noi_buoc_tiep(self, dia_ban_tam):
        """T2-310: 'Chưa có phiên nào chạy Bước 1.' / 'Chưa có phiên OCR (Bước 4) nào xong.' không nói làm gì tiếp. ĐÚNG: kèm việc cần làm."""
        at = _run('1_luong_excel.py')
        at.segmented_control(key='excel_stage_sel').set_value(2).run()
        assert any(w.value.startswith('Chưa có phiên nào chạy Bước 1 — chạy Bước 1') for w in at.warning), [w.value for w in at.warning]
        at = _run('2_luong_ocr.py')
        at.segmented_control(key='ocr_stage_sel').set_value(5).run()
        assert any(w.value.startswith('Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4') for w in at.warning), [w.value for w in at.warning]

    @pytest.mark.parametrize('ten', KY_TU_VO)
    def test_t4_206_display_command_boc_nhay_don_powershell(self, ten):
        """T4-206: lệnh 'chép chạy tay trong PowerShell' chỉ bọc nháy kép khi có dấu cách; & ' | ; ( ) $ { } ` , làm PowerShell lỗi cú pháp,
        tách lệnh, cắt tên hay mở rộng biến. ĐÚNG: tham số có ký tự ngoài chữ / số / _ . / : \\ = + - bọc nháy đơn (PowerShell không mở rộng gì
        trong nháy đơn), nháy đơn trong tên nhân đôi. (Bản hunter còn dán lệnh vào PowerShell thật — test_t4_206b — không chép vào bộ
        test: bộ test không chạy PowerShell.)"""
        lenh = commands.display_command('1_process_land_data.py', ['--moi', f'data/x/{ten}'])
        assert lenh.endswith(" --moi '" + 'data/x/' + ten.replace("'", "''") + "'"), lenh

    def test_t4_206_control_tham_so_thuong_khong_boc(self):
        """Tham số chỉ có chữ (cả chữ có dấu), số, _ . / : \\ = + - giữ nguyên, lệnh dễ đọc."""
        lenh = commands.display_command('1_process_land_data.py', ['--moi', 'dau_vao/excel/TDP_BíchĐộng_1.xlsx', '--dot', 'phien_2026-10-29'])
        assert lenh == 'python -X utf8 scripts/1_process_land_data.py --moi dau_vao/excel/TDP_BíchĐộng_1.xlsx --dot phien_2026-10-29'


# ======================================================================== từ test_rs_c4_rv.py (phần A: test_rv1_…)
GHI_DE = 'sẽ bị ghi đè'


def _ghi_de(at):
    return [w.value for w in at.warning if GHI_DE in w.value]


def _buoc1_xong_phien_mac_dinh(cfg, monkeypatch):
    """Trang Excel, Bước 1, '＋ Phiên mới…' với mã mặc định phien_<hôm nay>, File TDP mới = TDP A, bấm ▶ Chạy, việc xong (runner giả
    ghi PHAN_LOAI_DAT.xlsx của phiên). → (AppTest, mã phiên, file A, file B)."""
    from trang import chay_buoc
    _excel(cfg, 'TDP Gia A_1.xlsx', 'TDP Gia B_1.xlsx')
    a, b = cfg.INPUT_EXCEL / 'TDP Gia A_1.xlsx', cfg.INPUT_EXCEL / 'TDP Gia B_1.xlsx'
    r = _RunnerXong(cfg)
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    at = _run('1_luong_excel.py')
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    ma = f'phien_{datetime.now().strftime("%Y-%m-%d")}'
    assert at.text_input(key='excel_ma_dot_moi').value == ma and at.selectbox(key='excel_moi').value == a
    at.button(key='excel_chay').click().run()
    assert not at.exception, at.exception
    assert r.goi and r.goi[0][2][r.goi[0][2].index('--moi') + 1] == str(a)
    assert at.selectbox(key='excel_chon_dot').value == ma and not _ghi_de(at)       # T6-202: không cảnh báo về chính lệnh vừa chạy
    return at, ma, a, b


@CAN_APPTEST
class TestC4Rv:
    """Rà soát C4 — các phát hiện của reviewer độc lập trên nhánh gộp C4 (RV-1…RV-3), giữ ID trong tên hàm:
    RV-1 cờ T6-202 bỏ cảnh báo 'sẽ bị ghi đè' cả khi lệnh Bước 1 sắp chạy KHÁC lệnh vừa xong (đổi File TDP mới, chọn lại '＋ Phiên mới…'
    với mã mặc định trùng phiên vừa chạy); RV-2 ô 'Số tờ (tùy chọn)' trang Bản đồ giữ số cũ rồi âm thầm áp vào 'Đọc lại 1 file đã chọn'
    của file khác / file tổng (T10-109); RV-3 trang Bản đồ còn nút 'Hủy' dừng ngay không hỏi và nút tải không có ⬇ (T6-102 / T6-104).
    Chỉ dữ liệu giả."""

    # ---------------------------------------------------------------- RV-1: chỉ bỏ cảnh báo ghi đè khi chạy lại ĐÚNG lệnh vừa xong
    def test_rv1_xong_giu_phien_doi_file_tdp_moi_van_canh_bao_ghi_de(self, dia_ban_tam, monkeypatch):
        """RV-1 cách (2): Bước 1 TDP A xong, ô Mã phiên chuyển sang phiên vừa chạy; giữ phiên đó, đổi File TDP mới sang TDP B. Trước khi sửa
        cờ vua_chay_xong chỉ xét runner (Bước 1 xong, mã 0, cùng --dot) nên không cảnh báo — bấm ▶ Chạy là kết quả TDP A bị TDP B ghi đè
        không một lời. ĐÚNG: lệnh sắp chạy khác lệnh vừa xong → vẫn có câu 'sẽ bị ghi đè'."""
        at, ma, _, b = _buoc1_xong_phien_mac_dinh(dia_ban_tam, monkeypatch)
        at.selectbox(key='excel_moi').set_value(b).run()
        assert not at.exception, at.exception
        assert f'Mã phiên "{ma}" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]

    def test_rv1_xong_chon_lai_phien_moi_ma_mac_dinh_van_canh_bao_ghi_de(self, dia_ban_tam, monkeypatch):
        """RV-1 cách (1): Bước 1 TDP A xong; sang TDP B chọn lại '＋ Phiên mới…' — ô Mã phiên mới không vẽ ở lượt trước nên về mặc định
        phien_<hôm nay>, đúng mã vừa chạy. Chọn file TDP B → phải cảnh báo ghi đè. Chưa đổi file (lệnh trùng hẳn lệnh vừa xong: chạy lại
        y hệt, kết quả như cũ) thì không cảnh báo."""
        at, ma, a, b = _buoc1_xong_phien_mac_dinh(dia_ban_tam, monkeypatch)
        at.selectbox(key='excel_chon_dot').set_value(MOI).run()
        assert not at.exception, at.exception
        assert at.text_input(key='excel_ma_dot_moi').value == ma and at.selectbox(key='excel_moi').value == a
        assert not _ghi_de(at), 'lệnh trùng hẳn lệnh vừa xong mà vẫn cảnh báo'
        at.selectbox(key='excel_moi').set_value(b).run()
        assert not at.exception, at.exception
        assert f'Mã phiên "{ma}" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]

    def test_rv1_build_argv_so_ca_lenh_khong_chi_ma_phien(self, dia_ban_tam):
        """build_argv nhận lenh_vua_xong (argv của việc vừa xong trong runner): chỉ bỏ cảnh báo khi [script, *args] dựng ra trùng hẳn;
        khác --moi, --tdp hay --cu là cảnh báo như thường."""
        from core import commands
        cfg = dia_ban_tam
        td = cfg.thu_muc_dot('p1')
        td['PHAN_LOAI'].mkdir(parents=True)
        (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
        p = {'moi': 'a.xlsx', 'run_id': 'p1', 'tdp': 'A'}
        script, args, w = commands.build_argv(1, p)
        assert any(GHI_DE in x for x in w)
        lenh = [script, *args]
        assert not any(GHI_DE in x for x in commands.build_argv(1, {**p, 'lenh_vua_xong': lenh})[2])
        for doi in ({'moi': 'b.xlsx'}, {'tdp': 'B'}, {'cu': 'c.xlsx'}):
            assert any(GHI_DE in x for x in commands.build_argv(1, {**p, **doi, 'lenh_vua_xong': lenh})[2]), doi


# ======================================================================== từ test_rs_c3_chu_giao_dien.py
HD = ROOT / 'HUONG_DAN_SU_DUNG.md'


def _hoi_dap(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


class TestC3ChuGiaoDien:
    """Rà soát C3 (29/10/2026) — chữ trên giao diện / dòng lệnh khớp hành vi, và cảnh báo bảng rà soát cũ sau --phan-tich-lai.
    Dữ liệu đều bịa (địa bàn giả 't/p'), không gọi LibreOffice, Google hay 9router thật.

    T2-106  ô Mã phiên mới mặc định phien_<ngày> (trang Excel); từ 29/10/2026 luồng hồ sơ quét không dùng mã này (phiên ocr_<đơn vị>
            theo ô Tổ dân phố) — help và tài liệu nói rõ hai luồng không đè nhau (trước: help "không trùng phiên đã có").
    T2-107  cảnh báo Bước 4 Ép chạy lại nói "dời … _cu_ (không xóa)" (trước: "tích Ép chạy lại để xóa kết quả cũ" — trái help ô tích).
    T10-112 khung "Bước này làm gì" và HUONG_DAN trỏ quy tắc cột sang câu Hỏi đáp (trước: README trong dau_vao/excel/ — không ai tạo).
    T8-903  --phan-tich-lai tạo ra_soat_moi_<giờ>, bảng cũ không đổi: lệnh in nhắc chọn bảng mới; Bước 5 trên bảng cũ in ⚠.
    """

    # ---------------------------------------------------------------- T2-106: mã phiên mặc định chung hai luồng
    @pytest.mark.ma_nguon
    def test_t2_106_help_ma_phien_moi_noi_ro_hai_luong_dung_chung(self):
        """Help của ô 'Mã phiên mới' (ui/trang/chay_buoc.py, chỉ trang Excel) nói mặc định phien_<ngày> và luồng hồ sơ quét dùng phiên
        riêng ocr_<đơn vị> nên hai luồng không đè nhau — không còn dặn 'không trùng phiên đã có'."""
        t = ast.parse((ROOT / 'ui' / 'trang' / 'chay_buoc.py').read_text(encoding='utf-8'))
        o = next(n for n in ast.walk(t) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'text_input'
                 and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == 'Mã phiên mới')
        h = next(k.value.value for k in o.keywords if k.arg == 'help')
        assert 'không trùng phiên đã có' not in h, h
        assert 'phien_<ngày>' in h and 'ocr_<đơn vị>' in h and 'không đè' in h, h

    def test_t2_106_tai_lieu_dat_ma_phien_noi_ro_hai_luong_dung_chung(self):
        """Câu Hỏi đáp 'Đặt mã phiên thế nào?' (trang Hỏi đáp = HUONG_DAN mục 8) và Hướng dẫn chi tiết mục 4 nói cùng ý: luồng Excel đặt
        mã phiên, luồng hồ sơ quét không có ô mã phiên (ocr_<đơn vị> theo ô Tổ dân phố)."""
        tl = _hoi_dap('Đặt mã phiên thế nào?')
        assert 'không trùng phiên đã có' not in tl
        assert '`phien_<ngày>`' in tl and '`ocr_<đơn vị>`' in tl and 'không đè kết quả của nhau' in tl, tl
        assert tl in HD.read_text(encoding='utf-8')
        muc4 = huong_dan.noi_dung('t/p').split('\n## 4. ')[1].split('\n## ')[0]
        assert 'không có ô mã phiên' in muc4 and '`ocr_<tên dạng mã>`' in muc4

    # ---------------------------------------------------------------- T2-107: Ép chạy lại dời, không xóa
    def test_t2_107_canh_bao_ep_chay_lai_noi_doi_khong_xoa(self, dia_ban_tam):
        _, a, w = commands.build_argv(4, {'don_vi': 'Bích Động', 'ghi_de': True})
        canh_bao = next(x for x in w if x.startswith('Ép chạy lại'))
        assert '--ghi-de' in a
        assert 'để xóa kết quả cũ' not in canh_bao and '_cu_<thời gian>/ (không xóa)' in canh_bao, canh_bao
        assert not [x for x in commands.build_argv(4, {'don_vi': 'Bích Động'})[2] if 'script sẽ từ chối' in x]   # theo đơn vị: không từ chối

    # ---------------------------------------------------------------- T10-112: không trỏ README trong dau_vao/
    def test_t10_112_bay_buoc_nay_lam_gi_tro_cau_hoi_dap(self):
        """Khung 'Bước này làm gì' (commands.STAGE_INFO / KIEM_TRA_INFO) không trỏ README trong thư mục dữ liệu (config.tao_dia_ban chỉ ghi
        README cấp địa bàn — người dùng chốt không tạo thêm); câu Hỏi đáp được trỏ tới phải có thật."""
        chuan_bi = [x for d in (*commands.STAGE_INFO.values(), *commands.KIEM_TRA_INFO.values()) for x in d.get('chuan_bi', [])]
        assert not [x for x in chuan_bi if 'README' in x], chuan_bi
        cau_hoi = {q for _, q, _ in huong_dan.HOI_DAP}
        tro = [x for x in chuan_bi if 'Hỏi đáp' in x]
        assert tro and all('Excel của tổ cần những gì?' in x for x in tro) and 'Excel của tổ cần những gì?' in cau_hoi

    def test_t10_112_huong_dan_khong_tro_readme_dau_vao(self):
        md = HD.read_text(encoding='utf-8')
        assert 'dau_vao/excel/README' not in md and 'README của thư mục đó' not in md
        assert '*Quét và đặt tên file thế nào?*' in md and '*Excel của tổ cần những gì?*' in md
        for p in (ROOT / 'docs' / 'loi-thuong-gap.md', ROOT / 'docs' / 'kien-truc.md'):
            t = p.read_text(encoding='utf-8')
            assert 'dau_vao/excel/README.md`' not in t.replace('`dau_vao/excel/` không có README', ''), p.name
        assert 'Mỗi thư mục dữ liệu có `README.md`' not in (ROOT / 'docs' / 'kien-truc.md').read_text(encoding='utf-8')

    # ---------------------------------------------------------------- T8-903: bảng rà soát cũ sau --phan-tich-lai
    def test_t8_903_bang_tao_sau_theo_gio_trong_ten(self):
        b5 = load_script('5_export_ocr_report.py')
        ten = ['ra_soat.xlsx', 'ra_soat_moi_20261029_090000.xlsx', 'ra_soat_moi_20261029_120000', 'ra_soat_cu_tay.xlsx']
        assert b5.bang_tao_sau('ra_soat.xlsx', ten) == ['ra_soat_moi_20261029_120000', 'ra_soat_moi_20261029_090000.xlsx']
        assert b5.bang_tao_sau(Path('x') / 'ra_soat_moi_20261029_090000.xlsx', ten) == ['ra_soat_moi_20261029_120000']
        assert b5.bang_tao_sau('ra_soat_moi_20261029_120000.xlsx', ten) == []
        assert b5.bang_tao_sau('ra_soat', ['ra_soat.xlsx']) == []
        assert b5.bang_tao_sau('bang_tu_dat.xlsx', ten) == []                 # bảng người dùng tự đặt tên: không biết thứ tự

    def test_t8_903_buoc5_tren_bang_cu_canh_bao_chon_bang_moi(self, dia_ban_tam, monkeypatch, capsys):
        """Phiên có ra_soat_moi_<giờ> (sau --phan-tich-lai) mà Bước 5 vẫn dùng ra_soat.xlsx mặc định → dòng ⚠ nêu bảng mới và cách chọn;
        chọn đúng bảng mới (--ra-soat) thì không cảnh báo."""
        td = _phien(dia_ban_tam, [_dong('HS1')])
        moi = td['DOT'] / 'ra_soat_moi_20261029_120000.xlsx'
        shutil.copy(td['RA_SOAT'], moi)
        _chay_b5(monkeypatch)
        out = capsys.readouterr().out
        assert '⚠ Phiên có bảng rà soát tạo sau bảng đang dùng (ra_soat_moi_20261029_120000.xlsx)' in out, out[-800:]
        assert f'--ra-soat "{moi}"' in out and 'Người kiểm sửa' in out
        # ra_soat.xlsx tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng) thì mới hơn ra_soat_moi_* mà tên không cho biết: câu dặn bỏ qua
        assert 'ra_soat.xlsx vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua' in out
        _chay_b5(monkeypatch, '--ra-soat', str(moi), '--out-dir', str(td['DOT'] / 'bao_cao_2'))   # cùng phút: thư mục báo cáo khác
        assert 'tạo sau bảng đang dùng' not in capsys.readouterr().out

    def test_t8_903_phan_tich_lai_in_nhac_chon_bang_moi(self, dia_ban_tam, monkeypatch, capsys):
        b4 = load_script('4_ocr_processor.py')
        monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat_moi_20261029_120000.xlsx', 3))
        monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--phan-tich-lai'])
        b4.main()
        out = capsys.readouterr().out
        assert 'Bước 5 chọn bảng ra_soat_moi_20261029_120000.xlsx' in out and '--ra-soat "' in out, out[-600:]
        monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat.xlsx', 3))      # phiên chưa có bảng: bảng đầu, không nhắc
        b4.main()
        assert 'Bước 5 chọn bảng' not in capsys.readouterr().out

    def test_t8_903_ten_bang_kho_liet_ke_bang_cua_phien(self, dia_ban_tam, monkeypatch):
        """Chạy trên kho: tên các bảng ra_soat* của phiên lấy bằng một lượt liệt kê; lỗi kho → [] (cảnh báo bỏ qua, Bước 5 chạy tiếp)."""
        import kho
        from kho.loi import KhoLoi
        b5 = load_script('5_export_ocr_report.py')

        class _Tep:
            def __init__(self, p):
                self.duong_dan = p

        class _Kho:
            def liet_ke(self, p):
                assert p == f'{config.DIA_BAN}/dot/p1'
                return [_Tep(f'{p}/{t}') for t in ('ho_so', 'manifest.json', 'ra_soat.xlsx', 'ra_soat_moi_20261029_120000.xlsx')]
        monkeypatch.setattr(kho, 'mo_kho_bang', lambda *a, **kw: (_Kho(), None))
        assert b5.ten_bang_kho('p1') == ['ra_soat.xlsx', 'ra_soat_moi_20261029_120000.xlsx']

        def hong(*a, **kw):
            raise KhoLoi('Drive không phản hồi')
        monkeypatch.setattr(kho, 'mo_kho_bang', hong)
        assert b5.ten_bang_kho('p1') == []

    @pytest.mark.parametrize('tep', ['HUONG_DAN_SU_DUNG.md', 'docs/cac-buoc.md', 'docs/bao-tri.md', 'docs/loi-thuong-gap.md'])
    def test_t8_903_tai_lieu_nhac_chon_bang_moi_sau_phan_tich_lai(self, tep):
        assert 'Phiên có bảng rà soát tạo sau bảng đang dùng' in (ROOT / tep).read_text(encoding='utf-8'), tep


# ======================================================================== từ test_rs_c2rv_tai_lieu.py
CAU = (
    'Không đọc được tong_ket.json',                        # Bước 5, T8-204
    'Không đọc được manifest.json',                        # Bước 5, T8-204
    'Không thêm được dòng: bảng đang mở trong Excel',      # Rà soát OCR, form Thêm dòng tay (C2a)
)


class TestC2rvTaiLieu:
    """Rà soát C2 (sửa sau review, RV-3): bảng lỗi của trang Hướng dẫn trong app (ui/core/huong_dan.py) và HUONG_DAN_SU_DUNG.md cùng nêu
    các thông báo mới của C2a / C2c mà người vận hành gặp (CLAUDE.md của dự án: hai bản phải khớp)."""

    def test_rv3_hai_ban_huong_dan_cung_neu_thong_bao_moi(self):
        app = huong_dan.noi_dung('t/p')
        md = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        thieu = [(ten, c) for ten, nd in (('ui/core/huong_dan.py', app), ('HUONG_DAN_SU_DUNG.md', md)) for c in CAU if c not in nd]
        assert not thieu, thieu


# ======================================================================== từ test_rs_c6_giao_dien.py
ST = Path(streamlit.__file__).resolve().parent


# ---------------------------------------------------------------- T5-103: cache_data không max_entries
def _cac_muc(ten):
    from streamlit.runtime.caching.cache_data_api import _data_caches
    out = []
    for caches in _data_caches._function_caches.values():
        for c in caches.values():
            if c.display_name.endswith(ten):
                for ds in c.get_stats().values():
                    out.extend(ds)
    return out


# ---------------------------------------------------------------- T5-105 / T5-204: F5 lúc đang chờ đăng nhập Google
class _PopenCho:
    """kho_dang_nhap.py đang chờ người dùng đăng nhập trong trình duyệt (run_local_server port=0, không timeout)."""
    returncode = None

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = 1

    def communicate(self):
        return ('', None)


def _thanh_ben_kho():
    import streamlit as st
    from core import kho_ui
    from core.runner import get_runner
    with st.sidebar:
        kho_ui.ve_thanh_ben(get_runner())


# ---------------------------------------------------------------- T6-301: use_container_width quá hạn gỡ
def _goi_st_co_kwarg(kwarg, bo_qua=('st_folium',)):
    """[file:dòng hàm] các lời gọi trong ui/ có keyword `kwarg` (trừ hàm của thư viện ngoài trong bo_qua)."""
    out = []
    for p in sorted((ROOT / 'ui').rglob('*.py')):
        for node in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and any(k.arg == kwarg for k in node.keywords):
                ten = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '?')
                if ten not in bo_qua:
                    out.append(f'{p.relative_to(ROOT).as_posix()}:{node.lineno} {ten}')
    return out


# ---------------------------------------------------------------- T8-210: cache Streamlit dùng chung cả tiến trình pytest
TRANG_BCN = str(VIEWS / '7_bao_cao_ngay.py')


def _da_thu_thap(cfg, thua):
    """Mở trang Báo cáo ngày (chế độ máy) với Bước 1 giả `thua` của TDP Bích Động → số 'Đã thu thập' trong bảng tính thử."""
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', thua)
    cfg.BAO_CAO_NGAY_PATH.parent.mkdir(parents=True, exist_ok=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, ['Bích Động'])
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe, 'không thấy bảng số liệu tính thử'
    return int(at.dataframe[0].value['Đã thu thập'].iloc[0])


# ---------------------------------------------------------------- T9-104: mã chết
NGHI = [('ui/core/images.py', 'crop_bytes'), ('ui/core/images.py', 'zoom_box'),
        ('ui/core/image_viewer.py', 'HEIGHTS'), ('ui/core/paths.py', 'list_dgn')]


def _so_lan(ten):
    pat = re.compile(r'\b' + re.escape(ten) + r'\b')
    return sum(len(pat.findall(p.read_text(encoding='utf-8', errors='replace')))
               for p in ROOT.rglob('*.py') if '.claude' not in p.relative_to(ROOT).parts and p.name != Path(__file__).name)


@CAN_APPTEST
class TestC6GiaoDien:
    """Rà soát C6 — giao diện: cache, đăng nhập Google, API Streamlit, kho dùng chung, cô lập AppTest, mã chết
    (T5-103, T5-105 / T5-204, T6-301, T7-204, T7-205, T8-210, T9-104). Chép từ hunter T5 / T6 / T7 / T8b / T9.

    Hai tab = hai AppTest cùng tiến trình; F5 = AppTest mới (phiên mới, session_state rỗng; st.cache_* và biến module còn nguyên).
    Drive / Sheets giả (fixture kg của test_giao_dien_kho), không mạng; Popen đăng nhập giả, không mở trình duyệt.

    Khác bản hunter:
    - T9-104: hunter đếm bốn tên mã chết phải có nơi gọi (> 1 lần); bản sửa xóa chúng, nên test kiểm "tên nào còn định nghĩa thì phải có
      nơi dùng" — chặn tái phát, không đòi tên phải tồn tại.
    - T7-204: hunter gọi là test_t7_203 (ID nhóm của nó); giữ tên hàm, ID đề bài là T7-204. T7-205 tương tự (hàm test_t7_204…)."""

    kg = staticmethod(test_giao_dien_kho.kg)

    def test_ra_soat_may_moi_lan_bang_doi_ngoai_them_mot_ban_cache_khong_gioi_han(self, dia_ban_tam):
        """T5-103. Chế độ máy, trang Rà soát OCR mở; bảng ra_soat.xlsx bị ghi ngoài trang N lần → _rows(path, mtime) giữ N+1 bản đầy đủ của
        bảng (không ttl, không max_entries), chỉ mất khi chính trang Lưu. MONG ĐỢI: tối đa 2 bản."""
        from ocr import review
        td = dia_ban_tam.thu_muc_dot('dot1')
        b = td['DOT']
        (b / 'ho_so' / 'HS1').mkdir(parents=True)
        (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'AY': 'Loại 4', '_id': 'HS1#1', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN',
                  '_so_trang': '1 / 0', '_phan_loai': '', '_issues': [], '_fields_src': {}, 'C': 'AB 1', 'H': 'A'})
        review.write_review(b / 'ra_soat.xlsx', [dict(r, _id=f'HS1#{i}') for i in range(1, 201)], [], {'HS1': (200, 0)})
        at = AppTest.from_file(str(VIEWS / '3_ra_soat_ocr.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        p = b / 'ra_soat.xlsx'
        for i in range(1, 6):                                       # 5 lần bảng đổi ngoài trang (mtime mới), trang vẽ lại mỗi lần
            t = p.stat().st_mtime + 10 * i
            os.utime(p, (t, t))
            at.run()
            assert not at.exception, at.exception
        muc = _cac_muc('_rows')
        assert len(muc) <= 2, f'_rows giữ {len(muc)} bản của cùng một bảng ({sum(m.byte_length for m in muc)} byte)'

    @pytest.fixture
    def dang_nhap_sach(self):
        """Tiến trình đăng nhập giữ ở mức tiến trình máy chủ (kho_ui) — mỗi test bắt đầu và kết thúc không có lượt đăng nhập nào."""
        getattr(kho_ui, '_dang_nhap', {}).clear()
        yield
        getattr(kho_ui, '_dang_nhap', {}).clear()

    def test_f5_luc_cho_dang_nhap_mo_them_tien_trinh_dang_nhap_moi(self, monkeypatch, dang_nhap_sach):
        """T5-105. Bấm «Đăng nhập Google» rồi F5 (tưởng treo): phiên mới lại hiện nút, bấm → tiến trình thứ hai + tab Google thứ hai; tiến
        trình cũ mồ côi chờ mãi. MONG ĐỢI: sau F5 vẫn thấy «Đang chờ…» (Hủy được), không có tiến trình đăng nhập thứ hai."""
        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
        tao = []
        monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: tao.append(_PopenCho()) or tao[-1])
        tab = AppTest.from_string(THANH_BEN, default_timeout=30)
        tab.run()
        tab.button(key='kho_dang_nhap_nut').click().run()
        assert not tab.exception, tab.exception
        assert any('Đang chờ bạn đăng nhập Google' in i.value for i in tab.info)
        f5 = AppTest.from_string(THANH_BEN, default_timeout=30)    # F5: phiên mới, session_state mất
        f5.run()
        assert not f5.exception, f5.exception
        if any(b.key == 'kho_dang_nhap_nut' for b in f5.button):
            f5.button(key='kho_dang_nhap_nut').click().run()
        song = [p for p in tao if p.poll() is None]
        assert len(song) <= 1, f'{len(song)} tiến trình kho_dang_nhap.py cùng chờ (tiến trình của phiên trước mồ côi, không ai Hủy được)'
        assert any('Đang chờ bạn đăng nhập Google' in i.value for i in f5.info), [i.value for i in f5.info]
        f5.button(key='kho_huy_dang_nhap').click().run()           # phiên mới Hủy được tiến trình do phiên cũ mở
        assert not f5.exception, f5.exception
        assert len(tao) == 1 and tao[0].poll() == 1

    def test_t5_204_f5_khi_dang_cho_dang_nhap_mat_dau_tien_trinh(self, dia_ban_tam, monkeypatch, dang_nhap_sach):
        """T5-204. Thanh bên kho: bấm Đăng nhập Google → Popen kho_dang_nhap.py chỉ giữ trong st.session_state. F5 = phiên mới: thanh bên lại
        'Máy này chưa đăng nhập Gmail của bạn.' + nút mở được; bấm lại → tiến trình đăng nhập thứ hai, tiến trình cũ mồ côi."""
        mo = []

        class PopenGia:
            returncode = None

            def poll(self):
                return None                                       # người dùng chưa xong trên trang Google

            def kill(self):
                pass
        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: mo.append(PopenGia()) or mo[-1])
        at = AppTest.from_function(_thanh_ben_kho, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        at.button(key='kho_dang_nhap_nut').click().run()
        assert len(mo) == 1 and any('Đang chờ bạn đăng nhập Google' in i.value for i in at.sidebar.info)
        f5 = AppTest.from_function(_thanh_ben_kho, default_timeout=60)     # F5: phiên Streamlit mới, cùng tiến trình
        f5.run()
        assert not f5.exception, f5.exception
        co_nut = [b for b in f5.button if b.key == 'kho_dang_nhap_nut' and not b.disabled]
        if co_nut:
            co_nut[0].click().run()
        assert len(mo) == 1, f'F5 xong bấm lại mở tiến trình đăng nhập thứ {len(mo)} (tiến trình cũ vẫn chờ, không ai theo dõi)'

    def test_control_huy_dang_nhap_cung_phien_giet_tien_trinh(self, monkeypatch, dang_nhap_sach):
        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
        tao = []
        monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: tao.append(_PopenCho()) or tao[-1])
        tab = AppTest.from_string(THANH_BEN, default_timeout=30)
        tab.run()
        tab.button(key='kho_dang_nhap_nut').click().run()
        tab.button(key='kho_huy_dang_nhap').click().run()
        assert not tab.exception, tab.exception
        assert len(tao) == 1 and tao[0].poll() == 1
        assert any(b.key == 'kho_dang_nhap_nut' for b in tab.button)              # hủy xong: bấm đăng nhập lại được

    def test_t6_301_ui_con_dung_use_container_width_da_qua_han_go(self):
        """T6-301. Streamlit 1.66.1 đánh dấu use_container_width 'will be removed after 2025-12-31' (đã qua) cho data_editor/dataframe.
        Mã ui/ không được dùng tham số đã quá hạn gỡ (st_folium là tham số riêng của streamlit_folium — bỏ qua)."""
        for f in ('elements/widgets/data_editor.py', 'elements/arrow.py'):
            nd = (ST / f).read_text(encoding='utf-8')
            assert '"use_container_width",' in nd and '"2025-12-31"' in nd, f     # điều kiện: 1.66.1 coi là khấu hao, hạn đã qua
        cho = _goi_st_co_kwarg('use_container_width')
        assert not cho, f'ui/ còn dùng use_container_width (quá hạn 2025-12-31): {cho}'

    # ---------------------------------------------------------------- T7-204 / T7-205: kho dùng chung cho mọi phiên
    @pytest.fixture
    def dong_ho(self, monkeypatch):
        """Đồng hồ giả cho kho_ui._nho_tam (chỉ dùng time.monotonic): tiến được để thử 'hết 60 s nhớ'."""
        import time as _time
        lech = [0.0]
        monkeypatch.setattr(kho_ui, 'time', SimpleNamespace(monotonic=lambda: _time.monotonic() + lech[0]))
        return lech

    def test_t7_203_nho_tam_giu_moi_phien_ban_toi_lam_moi(self, kg, dong_ho):
        """T7-204. kho_ui._nho_tam không bỏ mục hết hạn và khóa ('tdp', id, phiên bản) / ('bo_ban_do', id, phiên bản) đổi theo phiên bản
        Drive → mỗi phiên bản mới của phan_loai.json để lại một mục 24 h trong _nho tới khi lam_moi(). MONG ĐỢI: ≤ 2 mục 'tdp'."""
        p = f'{DB}/dot/p1/phan_loai/phan_loai.json'
        kg.k.ghi_bytes(f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', b'x')
        kg.k.ghi_bytes(p, json.dumps({'tdp': 'Bích Động'}).encode())
        kho_ui.lam_moi()
        for _ in range(30):
            kg.mc.files[kg.k.thong_tin(p).id]['version'] += 1                    # người khác ghi lại phan_loai.json (Drive tăng version)
            dong_ho[0] += 61                                                      # hết 60 s nhớ danh sách phiên
            assert dict(kho_ui.ds_phien())['p1']['tdp'] == 'Bích Động'
        tdp = [kk for kk in kho_ui._nho if kk[0] == 'tdp']
        assert len(tdp) <= 2, f'{len(tdp)} mục ("tdp", id, phiên bản) còn trong _nho sau 30 phiên bản; tổng _nho = {len(kho_ui._nho)}'
        assert len(kho_ui._nho) <= 6, f'_nho giữ {len(kho_ui._nho)} mục (mục đã hết hạn không được dọn)'

    def test_t7_204_kho_dung_chung_hai_luong_id_moi_indexerror(self, kg):
        """T7-205. kho_ui.ket_noi() trả MỘT (Kho, Bang) cho mọi phiên trình duyệt / luồng. Kho._id_moi kiểm-rồi-lấy (if not _id_san … pop())
        không khóa: hai luồng cùng tạo file mới khi lô ID dựng sẵn còn đúng 1 → luồng sau IndexError (ép xen kẽ bằng Barrier ở bước kiểm,
        tương đương GIL đổi luồng giữa hai câu lệnh)."""
        k = kg.k
        rao = threading.Barrier(2, timeout=10)

        class LoId(list):
            def __bool__(self):
                co = len(self) > 0
                try:
                    rao.wait()
                except threading.BrokenBarrierError:
                    pass
                return co
        k._id_san = LoId(k.dr.generate_ids(1))
        loi, ids = [], []

        def lam():
            try:
                ids.append(k._id_moi())
            except Exception as e:  # noqa: BLE001
                loi.append(repr(e))
        ts = [threading.Thread(target=lam) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(15)
        assert not loi, loi
        assert len(set(ids)) == 2

    def test_a_bich_dong_bon_thua(self, dia_ban_tam):
        assert _da_thu_thap(dia_ban_tam, THUA) == 4

    def test_b_bich_dong_hai_thua_khong_nhan_so_cua_test_truoc(self, dia_ban_tam):
        """T8-210. ĐÚNG mong đợi: 2 (dữ liệu của chính test này). Trước khi sửa: 4 — st.cache_data `_tinh` còn giữ kết quả của test_a
        (khóa trùng ('t/p', False, 0), tmp_path khác nhau không nằm trong khóa)."""
        assert _da_thu_thap(dia_ban_tam, THUA[:2]) == 2

    @pytest.mark.ma_nguon
    def test_control_ham_dang_dung_co_nguoi_goi(self):
        """CONTROL: images.jpeg_size và paths.list_ban_do (cùng file) có nơi gọi — cách đếm không sai."""
        assert _so_lan('jpeg_size') > 1 and _so_lan('list_ban_do') > 1

    @pytest.mark.ma_nguon
    @pytest.mark.parametrize('file,ten', NGHI)
    def test_t9_104_ten_khong_ai_goi(self, file, ten):
        """T9-104. Bốn tên chỉ xuất hiện ở dòng định nghĩa (không ai gọi, không test) — tên nào còn định nghĩa thì phải có nơi dùng."""
        if not re.search(r'^(def ' + re.escape(ten) + r'\b|' + re.escape(ten) + r'\s*=)', (ROOT / file).read_text(encoding='utf-8'), re.M):
            return
        n = _so_lan(ten)
        assert n > 1, f'{file}: {ten} chỉ xuất hiện {n} lần (chính dòng định nghĩa) — không ai gọi, không test'


# ======================================================================== từ test_rs_c6_sau_review.py (phần GD: test_rv_7_…)
# ---------------------------------------------------------------- RV-7: câu lỗi đăng nhập ở mọi tab, F5 không bỏ được
class _PopenXong:
    """kho_dang_nhap.py đã thoát: lưu token xong nhưng kiem_dia_ban gặp KhoLoi (mất mạng thoáng qua) → in '✗ …', mã 1."""
    returncode = 1

    def poll(self):
        return self.returncode

    def kill(self):
        pass

    def communicate(self):
        return ('✓ Đã đăng nhập an@gmail.com (người làm trên máy này)\n✗ Mất kết nối Drive (giả)\n', None)


def _loi_dang_nhap(at):
    return [e.value for e in at.sidebar.error if 'Đăng nhập không xong' in e.value]


@CAN_APPTEST
class TestC6SauReview:
    """Rà soát C6 — các phát hiện của reviewer độc lập sau bản sửa C6 (RV-1 … RV-8).

    - RV-1: chế độ kho mỗi lượt đọc bản đồ một vùng tạm mới → MicroStation mồ côi của lượt bị giết (file PID ở vùng tạm cũ) không được lượt
      sau tắt. Mong đợi: lượt sau quét cả vùng tạm sót của bước Đọc bản đồ.
    - RV-2: _tat_mo_coi tắt PID ghi trong file chỉ vì PID đó đang là ustation.exe — PID tái cấp (mất điện, người dùng tự mở MicroStation)
      bị tắt nhầm. Mong đợi: ustation ra đời sau lúc ghi file thì chỉ xóa file.
    - RV-3: mỗi tiến trình một hồ sơ LibreOffice mới → ở thư mục sâu lần soffice đầu của MỌI tiến trình tự dừng 0xC0000409. Mong đợi: chạy
      lại một lần; câu "đường dẫn quá dài" chỉ khi đường dẫn hồ sơ thật sự dài.
    - RV-4 / RV-5 / RV-6: file ngoài phạm vi C6, làm ở đợt tích hợp (trước đó xfail strict): Sổ theo dõi max_entries=2 cho _load /
      _load_kho, tên sao lưu ra_soat / Bước 2 tới micro giây, JSON hồ sơ OCR (reparse_batch / process_ho_so) ghi nguyên tử qua ghi_json.
    - RV-7: kết quả đăng nhập lỗi giữ ở biến module → câu lỗi hiện ở mọi tab, F5 không bỏ được. Mong đợi: theo phiên đọc kết quả.
    - RV-8: load_values: TemporaryDirectory ném PermissionError khi dọn (file còn bị giữ) làm hỏng lần đọc đã xong. Mong đợi: bỏ qua lỗi dọn.

    Không giết tiến trình thật nào (taskkill bị chặn — ChanTaskkill), không mở MicroStation (máy giả), không gọi Drive thật (kg)."""

    dang_nhap_sach = TestC6GiaoDien.dang_nhap_sach
    kg = staticmethod(test_giao_dien_kho.kg)

    def test_rv_7_dang_nhap_loi_f5_va_tab_khac_khong_con_cau_loi(self, kg, monkeypatch, dang_nhap_sach):
        """RV-7. Tiến trình đăng nhập (mức máy chủ, T5-105) thoát mã 1 sau khi đã lưu token. Tab đọc kết quả báo 'Đăng nhập không xong: …' (dòng ✗ của script, C2 T2-105).
        Trước khi sửa kết quả cũng ở biến module: F5 / tab mới đều báo đỏ mãi (token đã có nên không có nút nào bỏ được câu lỗi) tới khi
        khởi động lại máy chủ. MONG ĐỢI: chỉ tab đọc kết quả báo; F5 là hết; Gmail vẫn hiện bình thường."""
        kho_ui._dang_nhap['p'] = _PopenXong()
        tab = AppTest.from_function(_thanh_ben_kho, default_timeout=60)
        tab.run()
        assert not tab.exception, tab.exception
        assert _loi_dang_nhap(tab) == ['Đăng nhập không xong: Mất kết nối Drive (giả)'], [e.value for e in tab.sidebar.error]
        f5 = AppTest.from_function(_thanh_ben_kho, default_timeout=60)     # F5: phiên mới, cùng tiến trình máy chủ
        f5.run()
        assert not f5.exception, f5.exception
        assert not _loi_dang_nhap(f5), f'F5 vẫn báo: {_loi_dang_nhap(f5)}'
        assert any('Gmail:' in c.value for c in f5.sidebar.caption)
