"""Thay máy chủ tiếp nhận BẢN CŨ của chính dự án (ui/api/cau_tiep_nhan.py: tien_trinh_giu_cong, la_may_chu_cua_du_an, thay_ban_cu) —
11/11/2026, người dùng kéo mã mới về, bấm Mở nhận từ điện thoại thì gặp "Cổng tiếp nhận 8510 đang có máy chủ tiếp nhận của thư mục dữ
liệu khác (hoặc bản cũ chưa cập nhật)": "fix cái này đi". Test dựng một tiến trình giả tên scripts/may_chu_tiep_nhan.py nghe một cổng
trống trong thư mục tạm — không đụng tiến trình nào khác của máy."""
import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

from api import cau_tiep_nhan as CTN

pytestmark = pytest.mark.skipif(os.name == 'nt' or not shutil.which('lsof'), reason='nhận diện tiến trình theo lsof / ps (POSIX)')

GIA = '''
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = json.dumps({"ok": True, "phien_ban": "1.0"}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
'''


def _cong_trong():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@pytest.fixture
def may_chu_cu(tmp_path):
    """Máy chủ tiếp nhận giả kiểu bản cũ (trả /api/suc-khoe không có `goc`), chạy bằng đường dẫn tương đối từ thư mục mã giả."""
    ma = tmp_path / 'ma'
    (ma / 'scripts').mkdir(parents=True)
    (ma / 'scripts' / 'may_chu_tiep_nhan.py').write_text(GIA, encoding='utf-8')
    cong = _cong_trong()
    p = subprocess.Popen([sys.executable, 'scripts/may_chu_tiep_nhan.py', str(cong)], cwd=str(ma))
    try:
        for _ in range(100):
            try:
                socket.create_connection(('127.0.0.1', cong), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        yield ma, cong, p
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=5)


def _cau(cong, root):
    class Cau(CTN.TiepNhanBridge):
        pass
    Cau.cong = cong                                   # đè thuộc tính cổng của cầu (mặc định theo config)
    return Cau(root)


def test_nhan_dien_tien_trinh_giu_cong(may_chu_cu, tmp_path):
    ma, cong, p = may_chu_cu
    assert CTN.tien_trinh_giu_cong(cong) == [p.pid]
    assert CTN.tien_trinh_giu_cong(_cong_trong()) == []
    assert CTN.la_may_chu_cua_du_an(p.pid, ma)                         # dòng lệnh có tên script + thư mục làm việc là thư mục mã
    assert not CTN.la_may_chu_cua_du_an(p.pid, tmp_path / 'khac')      # máy chủ tiếp nhận của thư mục mã khác: không phải của mình
    assert not CTN.la_may_chu_cua_du_an(os.getpid(), ma)               # tiến trình khác (pytest): không
    assert not CTN.la_may_chu_cua_du_an(2 ** 22 + 12345, ma)           # pid không tồn tại


def test_thay_ban_cu_chi_khi_la_ban_cu_cua_chinh_du_an(may_chu_cu, tmp_path, monkeypatch):
    ma, cong, p = may_chu_cu
    cau = _cau(cong, tmp_path)
    monkeypatch.setattr(CTN.paths, 'ROOT', tmp_path / 'khac')
    assert cau.thay_ban_cu({'ok': True}) is False and p.poll() is None           # thư mục mã khác: không đụng
    monkeypatch.setattr(CTN.paths, 'ROOT', ma)
    assert cau.thay_ban_cu({'ok': True, 'goc': 'abc'}) is False and p.poll() is None   # có dấu gốc (khác): máy chủ của data/ khác
    assert cau.suc_khoe(nho=False)[0] == 'khac'
    assert cau.thay_ban_cu({'ok': True}) is True                                # bản cũ của chính dự án: tắt, cổng trống
    assert p.wait(timeout=5) is not None
    assert cau.suc_khoe(nho=False)[0] == 'tat'
    assert cau.thay_ban_cu({'ok': True}) is False                               # không còn ai giữ cổng
