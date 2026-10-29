"""Rà soát 29/10 — cụm C2b (sửa cần khởi động lại giao diện): runner._reap đếm một việc hai lần (T4-109), lỗi kho của gói vừa
nạp lại không khớp `except KhoLoi` cũ (T5-203), requirements ghim Streamlit thấp hơn API đang dùng (T2-305), showErrorDetails
không đặt nên người vận hành thấy nguyên traceback (T2-306, người dùng chốt 'type')."""

import re
import sys
import threading
import tomllib
from datetime import datetime

import pytest

from conftest import ROOT, SCRIPTS
from test_so_theo_doi_kho import kg, nguon, T  # noqa: F401  (fixture Drive + Sheets giả)

sys.path.insert(0, str(ROOT / 'ui'))
from core import nap_lai, runner, tracker_io  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')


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


def test_t4_109_reap_tu_hai_luong_chi_dem_mot_lan(tmp_path, monkeypatch):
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


# ---------------------------------------------------------------- T5-203: F5 tab khác giữa lượt
def _la_kho(ten):
    return ten == 'kho' or ten.startswith('kho.')


@pytest.fixture
def giu_module_kho():
    """Chụp các module kho trước test, trả lại sau test (nap_lai trong test gỡ chúng khỏi sys.modules)."""
    cu = {n: m for n, m in sys.modules.items() if _la_kho(n)}
    yield
    for n in [n for n in sys.modules if _la_kho(n)]:
        sys.modules.pop(n, None)
    sys.modules.update(cu)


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


@pytest.mark.ma_nguon
def test_t5_203_nap_lai_giua_luot_loi_kho_van_bat_duoc(kg, monkeypatch, giu_module_kho):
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
    at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'views' / '4_so_theo_doi.py'), default_timeout=60)
    at.run()
    try:
        assert not at.exception, f'trang vỡ: {at.exception[0].message if at.exception else ""}'
        assert any(e.value.startswith('Không đọc được sổ trên kho Drive:') for e in at.error)
    finally:
        st.cache_resource.clear()


def test_t5_203_kho_loi_khong_bi_go_khi_nap_lai():
    assert 'kho.loi' in nap_lai.BO_QUA


# ---------------------------------------------------------------- T2-305, T2-306: requirements và config.toml
@pytest.mark.ma_nguon
def test_t2_305_requirements_streamlit_toi_thieu_du_cho_api_dang_dung():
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


def test_t2_306_show_error_details_chi_hien_loai_loi():
    cfg = tomllib.loads((ROOT / '.streamlit' / 'config.toml').read_text(encoding='utf-8'))
    assert cfg['client']['showErrorDetails'] == 'type'
