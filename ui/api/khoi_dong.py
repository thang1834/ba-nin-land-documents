"""Kiểm trước khi máy chủ giao diện nhận yêu cầu (StartupChecks — 10-tong-hop.md mục 3, 02-ha-tang.md D.3, D.11).

Trạng thái chạy việc, địa bàn đang làm, ghi nền… là biến của MỘT tiến trình: hai tiến trình trên cùng data/ (nhiều worker, --reload,
chạy hai lần) sẽ chạy hai việc cùng lúc, lệch địa bàn, giết việc của nhau. Các hàm ở đây trả danh sách câu lỗi
(rỗng = đạt); scripts/may_chu_giao_dien.py in ra cửa sổ đen rồi thoát. Câu ở đây đọc trong cửa sổ đen nên được nêu lệnh.
"""

import multiprocessing
import os
from pathlib import Path

import config

TEN_KHOA = 'may_chu_giao_dien.lock'


def kiem_bien_moi_truong(env=None):
    """GTDD_DIA_BAN / GTDD_TDP đặt cho tiến trình máy chủ thì địa bàn / thôn bị ghim theo biến: đổi ở ô Địa bàn làm việc không có tác dụng,
    nạp lại code quay về giá trị của biến (02 A.5, 01 lỗi B "GTDD_TDP lưu + rerun lặp mãi"). Tiến trình con nhận biến này từ máy chủ."""
    env = os.environ if env is None else env
    return [f'Biến môi trường {k} đang đặt ({env[k]!r}) cho máy chủ giao diện — bỏ biến này (địa bàn / thôn chọn ở ô Địa bàn làm việc đầu trang, '
            f'ghi data/cau_hinh.json; việc chạy tự nhận {k} từ máy chủ).' for k in ('GTDD_DIA_BAN', 'GTDD_TDP') if env.get(k)]


def kiem_kho_drive_da_go():
    """Máy còn đặt chế độ kho Drive đã gỡ (22/11/2026): không mở giao diện trên data/ của máy (thường trống) mà không ai biết."""
    loi = config.loi_kho_drive_da_go()
    return [loi] if loi else []


def kiem_mot_tien_trinh():
    """Máy chủ chạy trong tiến trình con của multiprocessing = uvicorn --reload / --workers N: từ chối."""
    if multiprocessing.parent_process() is not None:
        return ['Máy chủ giao diện phải chạy một tiến trình, một worker, không --reload — chạy bằng scripts/may_chu_giao_dien.py.']
    return []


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
