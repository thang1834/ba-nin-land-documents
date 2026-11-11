"""Streamlit từ chối chạy khi máy chủ giao diện mới đang giữ khóa data/ (core/khoa_giao_dien, ui/app.py) — chặn hai giao diện cùng ghi một
data/. Khóa giữ bằng một tiến trình con khóa byte đầu như ui/api/khoi_dong.KhoaMotBan; file khóa sót (không ai giữ) không chặn."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import khoa_giao_dien as KG  # noqa: E402

GIU = r'''
import os, sys, time
f = open(sys.argv[1], 'a+b')
if os.name == 'nt':
    import msvcrt
    f.seek(0)
    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl
    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
f.seek(0); f.truncate(); f.write(str(os.getpid()).encode()); f.flush()
print('giu', flush=True)
time.sleep(60)
'''


@pytest.fixture
def giu_khoa(tmp_path):
    """Một tiến trình khác giữ khóa data/_he_thong/may_chu_giao_dien.lock của tmp_path (như máy chủ giao diện mới đang chạy)."""
    tep = KG.tep_khoa(tmp_path)
    tep.parent.mkdir(parents=True)
    p = subprocess.Popen([sys.executable, '-c', GIU, str(tep)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'giu'
    yield tep
    p.kill()
    p.wait(10)


def test_chua_co_file_khoa_khong_chan(tmp_path):
    assert KG.dang_giu(tmp_path) is False


def test_dang_giu_thi_chan_nha_roi_thi_thoi(tmp_path, giu_khoa):
    assert KG.dang_giu(tmp_path) is True
    assert KG.dang_giu(tmp_path) is True                     # hỏi lại không làm mất khóa của tiến trình kia


def test_file_khoa_sot_khong_ai_giu_khong_chan(tmp_path):
    """Máy chủ mới chết (bị taskkill) → file còn nhưng hệ điều hành đã nhả khóa: Streamlit chạy được, không bị chặn mãi."""
    tep = KG.tep_khoa(tmp_path)
    tep.parent.mkdir(parents=True)
    p = subprocess.Popen([sys.executable, '-c', GIU, str(tep)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'giu'
    p.kill()
    p.wait(10)
    for _ in range(20):                                      # Windows nhả khóa ngay sau khi tiến trình thoát hẳn
        if not KG.dang_giu(tmp_path):
            break
        time.sleep(0.1)
    assert tep.is_file() and KG.dang_giu(tmp_path) is False


@pytest.mark.ma_nguon
def test_ten_khoa_trung_may_chu_moi_va_app_hoi_khoa():
    """Tên file khóa trùng máy chủ mới (khi máy chủ mới đã có trong mã); ui/app.py hỏi khóa trước khi vẽ trang."""
    k = ROOT / 'ui' / 'api' / 'khoi_dong.py'
    if k.is_file():
        assert f"TEN_KHOA = '{KG.TEN_KHOA}'" in k.read_text(encoding='utf-8')
    app = (ROOT / 'ui' / 'app.py').read_text(encoding='utf-8')
    assert 'khoa_giao_dien.dang_giu(config.DATA_ROOT)' in app and 'st.stop()' in app


def test_app_streamlit_tu_choi_khi_may_chu_moi_giu_khoa(dia_ban_tam, monkeypatch):
    """ui/app.py (Streamlit) trên data/ mà máy chủ giao diện mới đang giữ khóa: chỉ hiện câu báo, không vẽ trang nào."""
    st_testing = pytest.importorskip('streamlit.testing.v1')
    cfg = dia_ban_tam
    tep = KG.tep_khoa(cfg.DATA_ROOT)
    tep.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([sys.executable, '-c', GIU, str(tep)], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == 'giu'
        at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert [e.value for e in at.error] == [KG.CAU]
        assert not at.selectbox and not at.button
    finally:
        p.kill()
        p.wait(10)
    at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()                                                 # nhả khóa → app chạy lại bình thường
    assert not any(e.value == KG.CAU for e in at.error)
