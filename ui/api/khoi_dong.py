"""Kiểm trước khi máy chủ giao diện nhận yêu cầu (StartupChecks — 10-tong-hop.md mục 3, 02-ha-tang.md D.3, D.11).

Trạng thái chạy việc, địa bàn đang làm, ghi nền… là biến của MỘT tiến trình: hai tiến trình trên cùng data/ (nhiều worker, --reload,
chạy kèm Streamlit cũ, chạy hai lần) sẽ chạy hai việc cùng lúc, lệch địa bàn, giết việc của nhau. Các hàm ở đây trả danh sách câu lỗi
(rỗng = đạt); scripts/may_chu_giao_dien.py in ra cửa sổ đen rồi thoát. Câu ở đây đọc trong cửa sổ đen nên được nêu lệnh.
"""

import multiprocessing
import os
import urllib.request
from pathlib import Path

CONG_STREAMLIT = (8501, 8502, 8503)          # bản mã cũ (trước 11/2026) chạy Streamlit ở các cổng này (chay_giao_dien.bat, launch.json)
TEN_KHOA = 'may_chu_giao_dien.lock'


def kiem_bien_moi_truong(env=None):
    """GTDD_DIA_BAN / GTDD_TDP đặt cho tiến trình máy chủ thì địa bàn / thôn bị ghim theo biến: đổi ở thanh bên không có tác dụng,
    nạp lại code quay về giá trị của biến (02 A.5, 01 lỗi B "GTDD_TDP lưu + rerun lặp mãi"). Tiến trình con nhận biến này từ máy chủ."""
    env = os.environ if env is None else env
    return [f'Biến môi trường {k} đang đặt ({env[k]!r}) cho máy chủ giao diện — bỏ biến này (địa bàn / thôn chọn ở thanh bên, '
            f'ghi data/cau_hinh.json; việc chạy tự nhận {k} từ máy chủ).' for k in ('GTDD_DIA_BAN', 'GTDD_TDP') if env.get(k)]


def kiem_mot_tien_trinh():
    """Máy chủ chạy trong tiến trình con của multiprocessing = uvicorn --reload / --workers N: từ chối."""
    if multiprocessing.parent_process() is not None:
        return ['Máy chủ giao diện phải chạy một tiến trình, một worker, không --reload — chạy bằng scripts/may_chu_giao_dien.py.']
    return []


def la_thu_muc_ma(root):
    """root (thư mục chứa data/) là một bản mã của dự án (có scripts/config.py và thư mục ui/): giao diện chạy từ đó mặc định dùng
    đúng data/ này — kể cả giao diện Streamlit của bản mã cũ (trước đợt 3 chuyển giao diện) còn chạy."""
    r = Path(root)
    return (r / 'ui').is_dir() and (r / 'scripts' / 'config.py').is_file()


def _la_streamlit(cong, cho=0.5):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{cong}/_stcore/health', timeout=cho) as r:
            return r.status == 200 and r.read(16).strip() == b'ok'
    except (OSError, ValueError):
        return False


def kiem_streamlit(root, cong_tranh=CONG_STREAMLIT, la_streamlit=_la_streamlit):
    """Streamlit cũ đang chạy và data/ của máy chủ này là data/ của một bản mã (= data/ thật mà Streamlit mặc định dùng) → từ chối:
    hai giao diện không chạy trên cùng data/ (README chuyển giao diện: thử ở 8502 với GTDD_DATA_ROOT trỏ bản sao tạm). Không đọc
    được thư mục làm việc của tiến trình Streamlit nên xét theo cổng + loại thư mục — bản sao tạm (không có ui/app.py) luôn chạy được."""
    if not la_thu_muc_ma(root):
        return []
    dang = [c for c in cong_tranh if la_streamlit(c)]
    if not dang:
        return []
    return [f'Giao diện Streamlit đang chạy (cổng {", ".join(map(str, dang))}) và máy chủ này sẽ dùng data/ thật của {root} — '
            'không chạy hai giao diện trên cùng data/. Đặt GTDD_DATA_ROOT (hoặc --data-root) trỏ một bản sao tạm, hoặc tắt Streamlit.']


class KhoaMotBan:
    """Khóa file data/_he_thong/may_chu_giao_dien.lock suốt đời tiến trình: máy chủ giao diện thứ hai trên cùng data/ không chạy được."""

    def __init__(self, root):
        self.tep = Path(root) / 'data' / '_he_thong' / TEN_KHOA
        self._f = None

    def giu(self):
        self.tep.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.tep, 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return [f'Đã có một máy chủ giao diện khác chạy trên cùng {self.tep.parent.parent} — mở trình duyệt vào máy chủ đó, '
                    'hoặc tắt nó trước.']
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()).encode())
        f.flush()
        self._f = f
        return []

    def nha(self):
        if self._f is not None:
            self._f.close()
            self._f = None


def kiem_web(web_dist):
    if not (Path(web_dist) / 'index.html').is_file():
        return [f'Chưa có bản dựng giao diện ({web_dist}\\index.html) — chạy: cd ui\\web ; npm ci ; npm run build']
    return []
