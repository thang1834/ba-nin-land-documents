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

Chế độ kho Drive (KHO_BACKEND=drive): liệt kê trên kho các file .dgn CẦN ĐỌC của bộ (chưa đọc / cần đọc lại / lỗi — như nút "Đọc N
file cần đọc" trang Bản đồ, kể cả file chép thẳng lên Drive ngoài app) rồi chạy ngầm bộ chạy kho (chay_tren_kho.py --buoc ban_do --
xuat_ban_do.py --dgn kho:… --ghi-de --doc-lai): kéo .dgn về vùng tạm, MicroStation máy này đọc, đọc xong mới đẩy tờ lên kho. Bộ: bộ
chính trong ban_do/bo_ban_do.json trên kho, --bo <bộ> cho bộ khác; địa bàn: --dia-ban, mặc định như chay_tren_kho.py. Không có file
nào cần đọc thì không chạy gì. Không nhận --dgn / --to / --out / --tu-raw (đọc riêng vài file: chọn ở mục Bộ bản đồ của trang Quản trị). --dung như nút
⏹ Dừng: đang đọc thì tắt riêng xuat_ban_do.py và MicroStation ngầm của nó, bộ chạy vẫn đẩy các tờ đã đọc xong lên kho.
"""

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

LOG_DIR = config.HE_THONG_BAN_DO
PID_FILE = LOG_DIR / 'dang_chay.pid'          # "pid<TAB>đường dẫn log" của lần chạy ngầm gần nhất (chế độ kho: pid bộ chạy)
KHONG_DUNG_TREN_KHO = ('--dgn', '--to', '--out', '--tu-raw')


def _tren_kho():
    from kho import che_do
    return che_do() == 'drive'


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
    if _tren_kho():
        return _dung_kho(ngam[0] if ngam else None)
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


def _dung_kho(pid):
    """Chế độ kho, như nút ⏹ Dừng trang Bản đồ: bộ chạy đang đọc thì tắt riêng xuat_ban_do.py và MicroStation ngầm của nó (PID ghi trong
    vùng tạm) — bộ chạy vẫn đẩy các tờ đã đọc xong lên kho, trả khóa, xóa vùng tạm. Đọc xong rồi (đang đẩy / kiểm) thì để bộ chạy làm
    nốt; chưa tới lúc đọc (giành khóa, kéo .dgn về) thì tắt cả bộ chạy — chưa có gì để đẩy. pid: PID bộ chạy theo dang_doc_ngam (đã
    kiểm còn là python ra đời trước dang_chay.pid — T4-202), None khi không có lần chạy ngầm nào."""
    if not pid:
        PID_FILE.unlink(missing_ok=True)
        print('Không có lần chạy ngầm nào đang chạy.')
        return 0
    from ban_do import doc_dgn
    from kho import ke_hoach, vung_tam
    vt = next((v for v in vung_tam.con_sot() if v.trang_thai().get('pid_bo_chay') == pid), None)
    tt = vt.trang_thai() if vt else {}
    if tt.get('pha') in ('chay_xong', 'day', 'kiem', 'kiem_xong'):
        print(f'Bộ chạy đã đọc xong, đang đẩy / kiểm trên kho (pha {tt["pha"]}) — để nó làm nốt; xem --trang-thai.')
        return 0
    if tt.get('pha') == 'chay' and tt.get('pid_script'):
        subprocess.run(['taskkill', '/PID', str(tt['pid_script']), '/T', '/F'], capture_output=True)
        bo = ke_hoach.gia_tri(tt.get('tham_so') or [], '--bo')
        n = doc_dgn.tat_microstation_da_ghi(vt.cuc_bo(f'{tt["dia_ban"]}/ban_do/{bo}'))
        print(f'Đã dừng đọc, tắt {n} MicroStation ngầm. Bộ chạy đang đẩy các tờ đã đọc xong lên kho — xem --trang-thai.')
        return 0
    subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
    PID_FILE.unlink(missing_ok=True)
    print('Đã dừng bộ chạy: chưa đọc file nào, không có gì để đẩy lên kho.'
          + (f' Vùng tạm {vt.job} còn lại: python -X utf8 scripts/chay_tren_kho.py --tiep-tuc để dọn.' if vt else ''))
    return 0


def lenh_kho(tham_so, kho=None):
    """Chế độ kho: tham số cho chay_tren_kho.py đọc các file .dgn cần đọc (kho/to_ban_do.CAN_DOC) của một bộ trên kho, hoặc None khi
    không có file nào cần đọc. Bộ: --bo, mặc định bộ chính trong ban_do/bo_ban_do.json trên kho; địa bàn: --dia-ban, mặc định
    GTDD_DIA_BAN rồi data/cau_hinh.json. Tham số khác chuyển cho xuat_ban_do.py."""
    from kho import dinh_danh as dd, mo_kho, to_ban_do as tb
    ap = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
    ap.add_argument('--bo')
    ap.add_argument('--dia-ban')
    a, them = ap.parse_known_args(tham_so)
    khong = [x for x in KHONG_DUNG_TREN_KHO if x in {t.split('=')[0] for t in them}]
    if khong:
        raise SystemExit(f'✗ Chế độ kho Drive: không dùng {", ".join(khong)} — chạy ngầm đọc mọi file cần đọc của một bộ (--bo <bộ>); '
                         'đọc riêng vài file: chọn ở trang Quản trị, mục Bộ bản đồ rồi bấm "Đọc lại N file đã chọn"')
    db = a.dia_ban or config.chon_dia_ban()
    if not db:
        raise SystemExit('✗ Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong>')
    k = kho or mo_kho()
    goc = f'{db}/ban_do'
    t = k.thong_tin(f'{goc}/{config.BAN_DO_BO_FILE}')
    try:
        d = json.loads(k.dr.doc_noi_dung(t.id)) if t else {}
    except ValueError:
        d = {}
    cfg = config.bo_ban_do_tu(d, [dd.ten(x.duong_dan) for x in k.liet_ke(goc) if x.kieu == dd.THU_MUC])
    bo = a.bo or cfg['chinh']
    if not bo:
        raise SystemExit(f'✗ Địa bàn {db} chưa có bộ bản đồ nào trên kho: thêm bộ ở trang Quản trị, mục Bộ bản đồ hoặc chạy với --bo <bộ>')
    dgn = [x for x in k.liet_ke(f'{db}/dau_vao/ban_do/{bo}') if x.kieu == dd.NHI_PHAN and dd.ten(x.duong_dan).lower().endswith('.dgn')]
    to = {Path(dd.ten(x.duong_dan)).stem: x for x in k.liet_ke(f'{goc}/{bo}')
          if x.kieu == dd.NHI_PHAN and dd.ten(x.duong_dan).lower().endswith('.json')}
    ds, _ = tb.danh_sach_dgn(dgn, to)
    can = [f['ten'] for f in ds if f['trang_thai'] in tb.CAN_DOC]
    dem = Counter(f['trang_thai'] for f in ds)
    print(f'Kho Drive — địa bàn {db}, bộ "{cfg["bo"].get(bo, {}).get("ten", bo)}" ({bo}): '
          + (', '.join(f'{dem[tt]} {tt.lower()}' for tt in ('Đã đọc', *tb.CAN_DOC) if dem[tt]) if ds
             else f'chưa có file .dgn nào trong dau_vao/ban_do/{bo}/'))
    if not can:
        if ds:
            print('Không có file nào cần đọc — không chạy gì.')
        return None
    print(f'Đọc {len(can)} file: ' + ', '.join(can[:8]) + (' …' if len(can) > 8 else ''))
    return ['--dia-ban', db, '--buoc', 'ban_do', '--', 'xuat_ban_do.py', '--bo', bo,
            '--dgn', *[f'kho:dau_vao/ban_do/{bo}/{ten}' for ten in can], '--ghi-de', '--doc-lai', *them]


def khoi_chay(tham_so, kho=None):
    ngam = dang_doc_ngam()
    if ngam:
        print(f'Đang có lần chạy ngầm (pid {ngam[0]}, log {ngam[1]}). Dùng --trang-thai để xem, --dung để dừng.')
        return 1
    script = 'xuat_ban_do.py'
    if _tren_kho():
        tham_so = lenh_kho(tham_so, kho)
        if tham_so is None:
            return 0
        script = 'chay_tren_kho.py'
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = LOG_DIR / f'xuat_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
    cmd = [sys.executable, '-X', 'utf8', '-u', str(Path(__file__).resolve().parent / script), *tham_so]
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


def main(argv=None, kho=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--trang-thai' in argv:
        return trang_thai()
    if '--dung' in argv:
        return dung()
    from kho.loi import KhoLoi
    try:
        return khoi_chay(argv, kho)
    except KhoLoi as e:                               # chưa đăng nhập kho, mất mạng…: báo ngay trong cửa sổ, không chạy ngầm
        print(f'✗ {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
