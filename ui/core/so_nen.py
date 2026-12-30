"""Ghi sổ theo dõi ở nền ngay trong lúc rà soát (09/11/2026, người dùng chốt: không chờ Bước 5 — có thể rất lâu mới xuất báo cáo).

Trang Rà soát OCR gọi scheduler().schedule(phiên, bảng) sau mỗi lần lưu có trạng thái Đã kiểm / Loại bỏ (chế độ máy, địa bàn đã có sổ). Bộ này gom nhịp:
DEBOUNCE_SECONDS giây sau LẦN LƯU CUỐI mới chạy
    python scripts/5_export_ocr_report.py --dot <phiên> --ra-soat <bảng> --chi-cap-nhat-so
như một tiến trình con riêng — không qua core/runner (JobRunner một việc một lúc: nút Lưu không bị khóa, Bước 4/5 bấm tay vẫn chạy được).
Script dùng đúng quy tắc bước [5] của Bước 5 trên bảng rà soát hiện tại (chỉ hồ sơ đã rà soát hết dòng) và ghi tóm tắt vào
dot/<phiên>/log/update_number.json; log tiến trình ở dot/<phiên>/log/update_number.log. Đang chạy mà có lần lưu mới → chạy lại ngay sau
khi xong. Runner đang chạy Bước 4/5 trên cùng phiên (busy()) → hoãn thêm một nhịp. Sổ đang mở trong Excel → script báo trong tóm tắt, lần
lưu sau thử lại.

Địa bàn, gốc dữ liệu và thư mục log của phiên CHỐT LÚC HẸN (10/11/2026): đổi địa bàn trong lúc chờ không làm lệnh nền ghi sổ của địa bàn
khác; trạng thái khóa theo (địa bàn, phiên) — hai địa bàn cùng mã phiên không lẫn nhau. Tiến trình con chạy quá RUN_TIMEOUT_SECONDS giây thì
bị dừng (cờ đang chạy không bật mãi).

Module giữ một bản suốt tiến trình máy chủ giao diện (core/nap_lai.BO_QUA) để hẹn giờ và tiến trình con không mất khi F5 — sửa file này phải
khởi động lại chay_giao_dien.bat. Vì vậy config luôn lấy bản hiện hành qua _config(): nap_lai nạp lại scripts/config.py, còn core.paths
mà module này giữ từ lúc import trỏ bản config cũ. Thuần Python (threading + subprocess); TrackerUpdateScheduler nhận hàm chạy giả
để test."""

import atexit
import importlib
import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from core import paths

DEBOUNCE_SECONDS = 60                       # giây chờ kể từ lần lưu cuối rồi mới ghi sổ (nạp sổ 28 nghìn dòng ~7 s — không ghi theo từng lần lưu)
RUN_TIMEOUT_SECONDS = 600                 # tiến trình con ghi sổ chạy quá ngần này giây → dừng (treo thì cờ đang chạy không bật mãi)
SUMMARY_FILE = 'cap_nhat_so.json'        # khớp 5_export_ocr_report.SUMMARY_NUMBER
LOG_FILE = 'cap_nhat_so.log'
EXPORT_SCRIPT = '5_export_ocr_report.py'


def _config():
    """Module config hiện hành (bản core/nap_lai vừa nạp lại, không phải bản paths.config giữ từ lúc import module này)."""
    return importlib.import_module('config')


def capture_snapshot(session_code):
    """Chốt lúc hẹn: {'dia_ban', 'root' (gốc data/), 'log' (dot/<phiên>/log/ của địa bàn đó)}; chưa chọn địa bàn → None."""
    config = _config()
    if not config.LOCALITY:
        return None
    return {'dia_ban': config.LOCALITY, 'root': str(config.DATA_ROOT), 'log': str(config.batch_folder(session_code)['LOG'])}


def _run_export_script(session_code, review_table, snapshot=None):
    """Chạy Bước 5 --chi-cap-nhat-so cho phiên theo chốt ch (None → chốt ngay lúc này); stdout + stderr vào <ch['log']>/LOG_FILE (ghi đè mỗi
    lần). Quá RUN_TIMEOUT_SECONDS giây → dừng tiến trình con, ghi một dòng vào log rồi ném subprocess.TimeoutExpired. → mã thoát."""
    config = _config()
    snapshot = snapshot or capture_snapshot(session_code)
    if snapshot is None:
        raise RuntimeError('Chưa chọn địa bàn — không ghi sổ nền')
    log_dir = Path(snapshot['log'])
    log_dir.mkdir(parents=True, exist_ok=True)
    args = ['--dot', session_code, '--chi-cap-nhat-so'] + (['--ra-soat', str(review_table)] if review_table else [])
    env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1', 'GTDD_DIA_BAN': snapshot['dia_ban']}
    if Path(snapshot['root']) != Path(os.environ.get(config.DATA_ROOT_ENV) or config.PROJECT_ROOT):    # gốc data/ khác gốc tiến trình con tự lấy
        env[config.DATA_ROOT_ENV] = snapshot['root']
    cmd = [paths.PYTHON, '-X', 'utf8', str(paths.SCRIPTS / EXPORT_SCRIPT), *args]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    with open(log_dir / LOG_FILE, 'w', encoding='utf-8') as log_file:
        log_file.write(f'# {datetime.now():%d/%m/%Y %H:%M:%S} {EXPORT_SCRIPT} {" ".join(args)}\n')
        log_file.flush()
        try:
            return subprocess.run(cmd, cwd=str(paths.ROOT), stdout=log_file, stderr=subprocess.STDOUT, env=env, creationflags=flags,
                                  timeout=RUN_TIMEOUT_SECONDS).returncode
        except subprocess.TimeoutExpired:
            log_file.write(f'\n--- đã dừng: chạy quá {RUN_TIMEOUT_SECONDS} giây ---\n')
            raise


class TrackerUpdateScheduler:
    """Hẹn ghi sổ theo (địa bàn, phiên), gom nhịp. runner(phiên, bảng, chốt) → mã thoát (mặc định _run_export_script); chốt = snapshot_fn(phiên)
    tính lúc hẹn (mặc định capture_snapshot)."""

    def __init__(self, runner=None, debounce_seconds=DEBOUNCE_SECONDS, snapshot_fn=None):
        self.debounce_seconds = debounce_seconds
        self._run = runner or _run_export_script
        self._snapshot_fn = snapshot_fn or capture_snapshot
        self._lock = threading.Lock()
        self._jobs = {}                     # (địa bàn, phiên) → trạng thái (xem _new_state)

    @staticmethod
    def _new_state():
        return {'timer': None, 'ra_soat': None, 'ban': None, 'chot': None, 'dang_chay': False, 'lai': False, 'hen_luc': None,
                'xong_luc': None, 'ma_thoat': None, 'loi': ''}

    def schedule(self, session_code, review_table=None, busy=None):
        """Hẹn ghi sổ cho phiên của địa bàn đang chọn sau debounce_seconds kể từ lần gọi này (lần hẹn trước chưa chạy thì dời). Địa bàn, gốc
        dữ liệu và bảng chốt ngay lúc gọi. busy(): True khi phải hoãn (Bước 4/5 đang chạy trên phiên). Đang chạy → ghi nhớ chạy lại sau
        khi xong. Chưa chọn địa bàn → không hẹn."""
        snapshot = self._snapshot_fn(session_code)
        if snapshot is None:
            return
        key = (snapshot['dia_ban'], session_code)
        with self._lock:
            state = self._jobs.setdefault(key, self._new_state())
            state['ra_soat'], state['ban'], state['chot'] = review_table, busy, snapshot
            if state['dang_chay']:
                state['lai'] = True
                return
            self._schedule(key, state)

    def _schedule(self, key, state):
        if state['timer'] is not None:
            state['timer'].cancel()
        state['hen_luc'] = datetime.now()
        timer = threading.Timer(self.debounce_seconds, self._fire, args=(key,))
        timer.daemon = True
        state['timer'] = timer
        timer.start()

    def _fire(self, key):
        with self._lock:
            state = self._jobs[key]
            state['timer'] = None
            try:
                defer = bool(state['ban'] and state['ban']())
            except Exception:               # runner hỏng không được làm mất lần ghi
                defer = False
            if defer:
                self._schedule(key, state)
                return
            state['dang_chay'], state['lai'] = True, False
            review_table, snapshot = state['ra_soat'], state['chot']
        code, error = None, ''
        try:
            code = self._run(key[1], review_table, snapshot)
        except subprocess.TimeoutExpired:
            error = f'quá {RUN_TIMEOUT_SECONDS} giây, đã dừng'
        except (Exception, SystemExit) as err:      # không tạo được tiến trình con (thiếu python, đĩa…); SystemExit của config
            error = f'{type(err).__name__}: {err}'
        finally:
            with self._lock:
                state.update(dang_chay=False, xong_luc=datetime.now(), ma_thoat=code, loi=error)
                if state['lai']:                # có lần lưu trong lúc chạy: hẹn lại với bảng / busy / chốt của lần lưu đó (v đã cập nhật)
                    state['lai'] = False
                    self._schedule(key, state)

    def status(self, session_code, locality=None):
        """{'cho': đang chờ tới giờ, 'dang_chay', 'hen_luc', 'xong_luc', 'ma_thoat', 'loi'} của phiên thuộc locality (mặc định địa bàn
        đang chọn; chưa hẹn gì → mọi thứ trống)."""
        key = (locality or _config().LOCALITY, session_code)
        with self._lock:
            state = self._jobs.get(key) or self._new_state()
            return {'cho': state['timer'] is not None, 'dang_chay': state['dang_chay'], 'hen_luc': state['hen_luc'], 'xong_luc': state['xong_luc'],
                    'ma_thoat': state['ma_thoat'], 'loi': state['loi']}

    def run_pending_now(self):
        """Tắt máy chủ giao diện: các hẹn đang chờ chạy ngay (không chờ hết debounce_seconds) — người kiểm vừa Lưu rồi tắt giao diện thì sổ vẫn
        được ghi, không mất lần hẹn (rà soát 11/11/2026). → số lần đã chạy."""
        with self._lock:
            waiting = [key for key, state in self._jobs.items() if state['timer'] is not None]
            for key in waiting:
                self._jobs[key]['timer'].cancel()
        for key in waiting:
            self._fire(key)
        return len(waiting)

    def stop(self):
        """Hủy mọi hẹn giờ (atexit)."""
        with self._lock:
            for state in self._jobs.values():
                if state['timer'] is not None:
                    state['timer'].cancel()
                    state['timer'] = None


_INSTANCE = None


def scheduler():
    """Bộ ghi sổ nền của tiến trình (một bản)."""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = TrackerUpdateScheduler()
        atexit.register(_INSTANCE.stop)
    return _INSTANCE


def read_summary(session_code):
    """Tóm tắt lần ghi sổ gần nhất của phiên (dot/<phiên>/log/SUMMARY_FILE, script ghi) hoặc None."""
    path = Path(_config().batch_folder(session_code)['LOG']) / SUMMARY_FILE
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


_REASONS = {'PermissionError': 'sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi',
          'RegisterChanged': 'sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi',
          'OldRegisterStructure': 'sổ còn cấu trúc cũ — chạy Bước 1 (Phân loại) một lần',
          'chua_co_so': 'chưa có sổ theo dõi (Bước 1 phân loại tạo sổ)'}


def status_message(status, report, debounce_seconds=DEBOUNCE_SECONDS):
    """Một câu ngắn cho thanh trạng thái trang Rà soát: đang chờ / đang ghi / kết quả lần ghi gần nhất / lỗi. None khi chưa có gì."""
    if status['dang_chay']:
        return 'Sổ theo dõi: đang ghi…'
    if status['cho']:
        return f'Sổ theo dõi: ghi sau {debounce_seconds} giây kể từ lần lưu cuối'
    if status['loi'] or (status['ma_thoat'] not in (None, 0)):
        return f'Sổ theo dõi: lần ghi nền không chạy được — xem log/{LOG_FILE} của phiên'
    if not report:
        return None
    time = str(report.get('thoi_gian') or '')[11:16]
    summary = report.get('cap_nhat_so') or {}
    waiting = len(report.get('ho_so_cho') or [])
    suffix = f' · {waiting} hồ sơ chờ kiểm hết dòng' if waiting else ''
    if summary.get('loi'):
        name = str(summary['loi']).split(':')[0]
        return f'Sổ theo dõi {time}: không ghi được, {_REASONS.get(name, "xem log/" + LOG_FILE)}{suffix}'
    if summary.get('bo_qua'):
        if summary['bo_qua'] == 'khong_co_dong':
            return f'Sổ theo dõi {time}: chưa có hồ sơ nào kiểm hết dòng{suffix}'
        return f'Sổ theo dõi {time}: {_REASONS.get(summary["bo_qua"], summary["bo_qua"])}'
    parts = [f'{summary.get("danh_dau", 0)} thửa đánh dấu']
    if summary.get('da_co'):
        parts.append(f'{summary["da_co"]} đã có từ trước')
    if summary.get('them'):
        parts.append(f'{summary["them"]} thêm vào HỒ SƠ OCR')
    if summary.get('khong_co'):
        parts.append(f'{summary["khong_co"]} không có trong sổ')
    if summary.get('thieu_vw'):
        parts.append(f'{summary["thieu_vw"]} dòng thiếu V/W')
    if summary.get('xung_dot'):
        parts.append(f'{summary["xung_dot"]} thửa đã có mã khác')
    return f'Sổ theo dõi {time}: ' + ', '.join(parts) + suffix
