"""
Chạy xuất bản đồ (scripts/xuat_ban_do.py) như một tiến trình ngầm TÁCH RỜI: không phụ thuộc cửa sổ gọi, máy chủ giao diện
hay phiên làm việc nào — tắt/khởi động lại giao diện hoặc đóng terminal vẫn chạy tiếp. Log ghi data/_he_thong/ban_do/.

  python -X utf8 scripts/xuat_ban_do_ngam.py                  # xuất mọi .dgn của bộ chính trong data/<địa bàn>/dau_vao/ban_do/<bộ>/ (tham số
                                                              #   thêm chuyển cho xuat_ban_do.py, ví dụ --bo <bộ> cho bộ khác, --ghi-de,
                                                              #   --dgn "file.dgn", --tu-raw)
  python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai     # đang chạy? đọc tới đâu? (20 dòng log cuối)
  python -X utf8 scripts/xuat_ban_do_ngam.py --dung           # dừng hẳn (kể cả MicroStation ngầm, của địa bàn nào cũng được —
                                                              #   không theo địa bàn đang chọn lúc gọi --dung)
Hoặc bấm đúp xuat_ban_do_ngam.bat ở thư mục gốc. Trong lúc chạy, mục Bộ bản đồ của trang Quản trị khóa nút Đọc / Bỏ / tải .dgn và báo đang đọc ngầm.
"""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

LOG_DIR = config.HE_THONG_BAN_DO
PID_FILE = LOG_DIR / 'dang_chay.pid'          # "pid<TAB>đường dẫn log" của lần chạy ngầm gần nhất


def _dang_chay(pid):
    try:
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace').stdout
    except OSError:              # không có tasklist (macOS): xuất ngầm chỉ chạy trên Windows (MicroStation) — dang_chay.pid chép theo
        return False             #   data/ từ máy Windows sang không ứng tiến trình nào ở máy này; trước đây trang Bản đồ vỡ FileNotFoundError
    return 'python' in out.lower()


def _doc_pid():
    if not PID_FILE.exists():
        return None, None
    parts = PID_FILE.read_text(encoding='utf-8').strip().split('\t')
    try:
        return int(parts[0]), (parts[1] if len(parts) > 1 else '')
    except ValueError:
        return None, None


def _tao_luc(pid):
    """Giờ tạo tiến trình pid (giây epoch, Windows GetProcessTimes); không hỏi được → None."""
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


def dang_doc_ngam():
    """(pid, log) của lần chạy ngầm đang chạy, hoặc None — trang Bản đồ dùng để khóa nút Đọc / Bỏ / tải .dgn (rà soát T4-201);
    --trang-thai, --dung và khởi chạy mới cũng chỉ tin hàm này (T4-202: trước chỉ kiểm chữ 'python' → --dung taskkill /T /F nhầm cả
    cây máy chủ giao diện / bước đang chạy, khởi chạy mới bị từ chối mãi). Ngoài _dang_chay (PID còn là python), tiến trình phải ra
    đời trước lúc ghi dang_chay.pid: file của lần chạy đã xong từ lâu (không ai xóa) mà Windows cấp lại PID cho một python khác (máy
    chủ giao diện…) thì tiến trình đó tạo sau → coi như đã kết thúc."""
    pid, log = _doc_pid()
    if pid is None or not _dang_chay(pid):
        return None
    tao = _tao_luc(pid)
    try:
        if tao is not None and tao > PID_FILE.stat().st_mtime + 5:
            return None
    except OSError:                                           # --dung vừa xóa file
        return None
    return pid, log


def trang_thai():
    pid, log = _doc_pid()
    if pid is None:
        print('Chưa có lần chạy ngầm nào.')
        return 0
    chay = dang_doc_ngam() is not None
    print(f'{"ĐANG CHẠY" if chay else "ĐÃ KẾT THÚC"} (pid {pid}) — log: {log}')
    if log and Path(log).exists():
        dong = Path(log).read_text(encoding='utf-8', errors='replace').splitlines()
        tien_do = [d for d in dong if d.startswith('[') or d.startswith('  [') or d.startswith('GIAI ĐOẠN') or d.startswith('XONG')]
        if tien_do:
            print('Tiến độ:', tien_do[-1][:120])
        print('--- 20 dòng cuối:')
        print('\n'.join(d[:160] for d in dong[-20:]))
    return 0 if not chay else 2


def dung():
    ngam = dang_doc_ngam()
    n = 0
    if ngam:
        subprocess.run(['taskkill', '/PID', str(ngam[0]), '/T', '/F'], capture_output=True)
        n += 1
    from ban_do import doc_dgn
    # pid MicroStation nằm trong thư mục từng bộ của địa bàn LÚC KHỞI CHẠY — người dùng có thể đã đổi địa bàn ở thanh bên (hay chạy
    # kèm --dia-ban): quét mọi địa bàn (rà soát T9-103); doc_dgn chỉ tắt PID còn là ustation.exe
    for d in sorted({f.parent for f in config.DATA_DIR.glob(f'*/*/ban_do/**/{doc_dgn.PID_MAU}')}):
        n += doc_dgn.tat_microstation_da_ghi(d)
    PID_FILE.unlink(missing_ok=True)
    print(f'Đã dừng {n} tiến trình.')
    return 0


def khoi_chay(tham_so):
    ngam = dang_doc_ngam()
    if ngam:
        print(f'Đang có lần chạy ngầm (pid {ngam[0]}, log {ngam[1]}). Dùng --trang-thai để xem, --dung để dừng.')
        return 1
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = LOG_DIR / f'xuat_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
    import lenh_rust                    # BANIN_LENH_RUST có xuat-ban-do: `banin xuat-ban-do` qua lớp bọc (vẫn là tiến trình python)
    cmd = lenh_rust.lenh(Path(__file__).resolve().parent / 'xuat_ban_do.py', list(tham_so))
    cmd[3:3] = ['-u']                   # [python, -X, utf8, -u, xuat_ban_do.py | lenh_rust.py …] như trước khi có bản Rust
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, 'DETACHED_PROCESS', 0x00000008)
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
        return trang_thai()
    if '--dung' in argv:
        return dung()
    return khoi_chay(argv)


if __name__ == '__main__':
    sys.exit(main())
