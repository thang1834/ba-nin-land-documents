"""
Chạy script của dự án như tiến trình con, một việc một lúc, đọc log trực tiếp, dừng được cả cây tiến trình.

JobRunner là singleton sống theo tiến trình máy chủ Streamlit (get_runner() bọc st.cache_resource ở tầng app),
không phụ thuộc rerun của trang. Mọi hàm ở đây thuần Python để kiểm thử bằng pytest.
"""

import atexit
import os
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from core import paths

LOG_DIR = paths.config.HE_THONG_LOG_UI       # log giao diện dùng chung mọi địa bàn (data/_he_thong/log_giao_dien)


class JobRunner:
    def __init__(self, python=None, log_dir=LOG_DIR):
        self.python = python or paths.PYTHON
        self.log_dir = Path(log_dir)
        self._lock = threading.Lock()
        self._proc = None
        self._thread = None
        self._lines = deque(maxlen=5000)
        self.label = ''
        self.argv = []
        self.started_at = None
        self.ended_at = None
        self.returncode = None
        self.log_file = None
        self._finished = 0
        atexit.register(self.stop)

    # ---- trạng thái
    def is_running(self):
        return self._proc is not None and self._proc.poll() is None

    def finished_count(self):
        """Số việc đã kết thúc — dùng làm khóa vô hiệu cache ở các trang."""
        self._reap()
        return self._finished

    def status(self):
        self._reap()
        running = self.is_running()
        elapsed = ''
        if self.started_at:
            end = self.ended_at or datetime.now()
            s = int((end - self.started_at).total_seconds())
            elapsed = f'{s // 60} phút {s % 60} giây'
        return {'running': running, 'label': self.label, 'argv': list(self.argv), 'elapsed': elapsed,
                'returncode': self.returncode, 'log_file': str(self.log_file) if self.log_file else ''}

    def tail(self, n=400):
        with self._lock:
            lines = list(self._lines)
        return '\n'.join(lines[-n:])

    # ---- chạy / dừng
    def start(self, label, script, args, extra_env=None):
        """Chạy scripts/<script> với args. Ném RuntimeError nếu đang có việc khác."""
        with self._lock:
            if self.is_running():
                raise RuntimeError(f'Đang chạy: {self.label}. Dừng việc đó hoặc chờ xong.')
            self._lines.clear()
            self.label, self.argv = label, [script, *args]
            self.started_at, self.ended_at, self.returncode = datetime.now(), None, None
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self.log_file = self.log_dir / f'{self.started_at.strftime("%Y%m%d_%H%M%S")}_{Path(script).stem}.log'
            env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1', **(extra_env or {})}
            cmd = [self.python, '-X', 'utf8', str(paths.SCRIPTS / script), *[str(a) for a in args]]
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
            self._proc = subprocess.Popen(cmd, cwd=str(paths.ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          text=True, encoding='utf-8', errors='replace', bufsize=1, env=env, creationflags=flags)
            self._thread = threading.Thread(target=self._pump, args=(self._proc, self.log_file), daemon=True)
            self._thread.start()
        return self.log_file

    def _pump(self, proc, log_file):
        with open(log_file, 'w', encoding='utf-8') as f:
            for line in proc.stdout:
                line = line.rstrip('\n')
                with self._lock:
                    self._lines.append(line)
                f.write(line + '\n')
            proc.wait()
            msg = f'--- kết thúc, mã thoát {proc.returncode} ---'
            with self._lock:
                self._lines.append(msg)
            f.write(msg + '\n')
        self._reap()

    def _reap(self):
        # gọi từ luồng _pump và luồng giao diện (status/finished_count): kiểm-rồi-gán phải dưới khóa, kẻo một việc đếm hai lần
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None and self.ended_at is None:
                self.ended_at = datetime.now()
                self.returncode = self._proc.returncode
                self._finished += 1

    def stop(self):
        """Dừng việc đang chạy và mọi tiến trình con (Bước 4 dùng ProcessPool)."""
        if not self.is_running():
            return False
        pid = self._proc.pid
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
        else:
            self._proc.terminate()
        try:
            self._proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        with self._lock:
            self._lines.append('--- đã dừng theo yêu cầu ---')
        self._reap()
        return True

    def wait(self, timeout=None):
        if self._proc is None:
            return None
        self._proc.wait(timeout=timeout)
        if self._thread:
            self._thread.join(timeout=5)
        self._reap()
        return self.returncode


_RUNNER = None


def get_runner():
    """Singleton theo tiến trình. Ở tầng Streamlit được bọc thêm st.cache_resource (xem app.py) để chắc chắn một bản."""
    global _RUNNER
    if _RUNNER is None:
        _RUNNER = JobRunner()
    return _RUNNER


def wait_until(pred, timeout=10.0, step=0.1):
    """Tiện ích cho test: chờ điều kiện tối đa timeout giây."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(step)
    return pred()
