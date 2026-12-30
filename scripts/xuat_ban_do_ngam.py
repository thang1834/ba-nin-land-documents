"""Run the map export (scripts/xuat_ban_do.py) as a DETACHED background process: independent of the calling window,
the UI server or any session — closing/restarting the UI or terminal does not stop it. Log: data/_he_thong/ban_do/.
Identifiers/comments are English (#1045); CLI flags (--trang-thai/--dung), the pid file name and printed output stay
Vietnamese because docs and users quote them verbatim.

  python -X utf8 scripts/xuat_ban_do_ngam.py                  # export every .dgn of the main set (extra args pass through)
  python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai     # running? how far? (last 20 log lines)
  python -X utf8 scripts/xuat_ban_do_ngam.py --dung           # stop it (incl. background MicroStation, any locality)
Or double-click xuat_ban_do_ngam.bat at the repo root. While running, Admin > Map sets locks Read/Remove/.dgn upload.
"""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

LOG_DIR = config.SYSTEM_MAP
PID_FILE = LOG_DIR / 'dang_chay.pid'          # "pid<TAB>log path" of the latest background run


def _is_python_process(pid):
    try:
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace').stdout
    except OSError:              # no tasklist (macOS): background export is Windows-only (MicroStation) — a dang_chay.pid copied with
        return False             #   data/ from Windows matches no process here; the Map page used to crash FileNotFoundError
    return 'python' in out.lower()


def _read_pid_file():
    if not PID_FILE.exists():
        return None, None
    parts = PID_FILE.read_text(encoding='utf-8').strip().split('\t')
    try:
        return int(parts[0]), (parts[1] if len(parts) > 1 else '')
    except ValueError:
        return None, None


def _process_created_at(pid):
    """Process creation time of pid (epoch seconds, Windows GetProcessTimes); unknown -> None."""
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x1000, False, int(pid))              # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(wintypes.HANDLE(h), *(ctypes.byref(x) for x in t)):
            return None
        return ((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7 - 11644473600
    finally:
        k32.CloseHandle(wintypes.HANDLE(h))


def background_read():
    """(pid, log) of the running background read, or None — the Map page locks Read/Remove/.dgn upload with it
    (audit T4-201); --trang-thai, --dung and a new start trust only this (T4-202: checking just 'python' made
    --dung taskkill the UI server tree and blocked new starts forever). Beyond _is_python_process, the process
    must predate dang_chay.pid: a stale file whose PID Windows reused for another python (UI server...) was
    created after the file -> treated as finished."""
    pid, log = _read_pid_file()
    if pid is None or not _is_python_process(pid):
        return None
    created = _process_created_at(pid)
    try:
        if created is not None and created > PID_FILE.stat().st_mtime + 5:
            return None
    except OSError:                                           # --dung just removed the file
        return None
    return pid, log


def show_status():
    pid, log = _read_pid_file()
    if pid is None:
        print('Chưa có lần chạy ngầm nào.')
        return 0
    running = background_read() is not None
    print(f'{"ĐANG CHẠY" if running else "ĐÃ KẾT THÚC"} (pid {pid}) — log: {log}')
    if log and Path(log).exists():
        lines = Path(log).read_text(encoding='utf-8', errors='replace').splitlines()
        progress = [d for d in lines if d.startswith('[') or d.startswith('  [') or d.startswith('GIAI ĐOẠN') or d.startswith('XONG')]
        if progress:
            print('Tiến độ:', progress[-1][:120])
        print('--- 20 dòng cuối:')
        print('\n'.join(d[:160] for d in lines[-20:]))
    return 0 if not running else 2


def stop():
    running_read = background_read()
    n = 0
    if running_read:
        subprocess.run(['taskkill', '/PID', str(running_read[0]), '/T', '/F'], capture_output=True)
        n += 1
    from ban_do import doc_dgn
    # MicroStation pid files sit in each set folder of the locality AT START — the user may have switched locality
    # since (or used --dia-ban): scan every locality (audit T9-103); doc_dgn only stops PIDs still ustation.exe
    for d in sorted({f.parent for f in config.DATA_DIR.glob(f'*/*/ban_do/**/{doc_dgn.PID_PATTERN}')}):
        n += doc_dgn.close_recorded_microstation(d)
    PID_FILE.unlink(missing_ok=True)
    print(f'Đã dừng {n} tiến trình.')
    return 0


def start(args):
    running_read = background_read()
    if running_read:
        print(f'Đang có lần chạy ngầm (pid {running_read[0]}, log {running_read[1]}). Dùng --trang-thai để xem, --dung để dừng.')
        return 1
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = LOG_DIR / f'xuat_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
    import lenh_rust                    # BANIN_LENH_RUST has xuat-ban-do: `banin xuat-ban-do` via the wrapper (still a python process)
    cmd = lenh_rust.command(Path(__file__).resolve().parent / 'xuat_ban_do.py', list(args))
    cmd[3:3] = ['-u']                   # [python, -X, utf8, -u, xuat_ban_do.py | lenh_rust.py ...] as before the Rust build
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
    flags = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0x00000200) | getattr(subprocess, 'DETACHED_PROCESS', 0x00000008)
    with open(log, 'w', encoding='utf-8') as f:
        f.write(f'# {datetime.now().isoformat(timespec="seconds")}  {" ".join(cmd)}\n')
        f.flush()
        proc = subprocess.Popen(cmd, cwd=str(config.PROJECT_ROOT), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=env, creationflags=flags, close_fds=True)
    PID_FILE.write_text(f'{proc.pid}\t{log}\n', encoding='utf-8')
    print(f'Đã khởi chạy ngầm (pid {proc.pid}). Log: {log}')
    print('Xem tiến độ: python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai   |   dừng: --dung')
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--trang-thai' in argv:
        return show_status()
    if '--dung' in argv:
        return stop()
    return start(argv)


if __name__ == '__main__':
    sys.exit(main())
