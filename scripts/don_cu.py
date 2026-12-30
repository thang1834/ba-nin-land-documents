"""
Dọn bản cũ đã quá hạn lưu của một địa bàn (12/11/2026). Chương trình không tự xóa gì: sửa / xóa / thu hồi / chạy lại chỉ dời bản cũ sang
bên cạnh, nên các thư mục này lớn dần và giữ dữ liệu cá nhân (ảnh GCN, CCCD, đơn) mãi:
  - `_cu_<giờ>/` — kết quả cũ của Bước 3, Bước 4 (--ghi-de, --phan-tich-lai, hồ sơ OCR lại), hồ sơ gỡ khỏi phiên, bản cũ của đơn đã lưu,
    file / bộ bản đồ đã bỏ;
  - `_xoa/` — ảnh đã thay / bỏ của hồ sơ chụp từ điện thoại;
  - `tiep_nhan/_thu_hoi/<giờ>_<id>/` — hồ sơ đã chuyển bị thu hồi.

Hạn lưu mặc định 90 ngày kể từ lần cuối bản cũ được ghi (giờ sửa mới nhất của thư mục và mọi thứ bên trong — tức là lúc nó bị dời sang,
không phải lúc file gốc được tạo). Chạy tay thì mặc định CHỈ LIỆT KÊ; thêm --xac-nhan mới xóa, và xóa là xóa hẳn (không vào Thùng rác).
Không đụng thứ gì khác: sao lưu sổ / bảng rà soát đã có `config.clean_backups` lo.

Cách chạy (địa bàn đang chọn, hoặc --dia-ban):
  python -X utf8 scripts/don_cu.py                          # liệt kê bản cũ quá 90 ngày
  python -X utf8 scripts/don_cu.py --cu-hon 180             # hạn khác
  python -X utf8 scripts/don_cu.py --xac-nhan               # xóa hẳn những mục vừa liệt kê

Tự dọn mỗi tháng (BM-13, người dùng chốt 29/11/2026 — MẶC ĐỊNH TẮT):
  python -X utf8 scripts/don_cu.py --tu-dong                # một lượt mọi địa bàn của máy theo khóa "don_cu_tu_dong" của data/cau_hinh.json
  python -X utf8 scripts/don_cu.py --dang-ky-lich           # Task Scheduler chạy --tu-dong ngày 1 mỗi tháng lúc 02:00 (lỡ giờ: chạy khi bật máy)
  python -X utf8 scripts/don_cu.py --go-lich                # gỡ lịch
"don_cu_tu_dong": "tat" (mặc định — không làm gì), "thu" (chỉ liệt kê), "bat" (xóa hẳn); giá trị khác thì báo, coi như tắt. Có khóa
"ntfy_url" (địa chỉ chủ đề ntfy, như NTFY_URL của máy chủ) thì gửi danh sách mục sẽ xóa / đã xóa — chỉ đường dẫn tương đối của thư mục bản
cũ (ngày, id, mã hồ sơ), không nội dung tệp. Lượt tự dọn ghi thêm vào data/_he_thong/don_cu/<năm-tháng>.log.
"bat" xóa hẳn trên máy này: bản cũ có thể là bản DUY NHẤT (đơn cũ, hồ sơ thu hồi chưa đẩy lên máy chủ) — chạy "thu" và đọc danh sách trước.

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin don-cu` cùng tham số, dòng in, mã thoát; bật bằng BANIN_LENH_RUST=don-cu +
BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75, chưa in / ghi gì: --dang-ky-lich / --go-lich, --tu-dong
đang bật mà có "ntfy_url", data/cau_hinh.json không phải dict, xóa thật mà bản cũ có liên kết / tệp chỉ-đọc) thì chạy tiếp bản này.
"""

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

RETENTION_DAYS = 90
MODES = ('tat', 'thu', 'bat')           # khóa "don_cu_tu_dong" của data/cau_hinh.json
TASK_NAME = 'BaNin - don ban cu'
NTFY_BODY_LIMIT = 3500                         # byte thân tin ntfy (ntfy nhận tới 4096)


def find_old_copies(root):
    """Mọi bản cũ dưới thư mục địa bàn: thư mục `_cu_*`, `_xoa` và từng mục con của `_thu_hoi` (không đi vào bên trong chúng)."""
    out = []
    for parent, dirs, _ in os.walk(root):
        keep = []
        for d in dirs:
            p = Path(parent) / d
            if d.startswith('_cu_') or d == '_xoa':
                out.append(p)
            elif d == '_thu_hoi':
                out.extend(p.iterdir())
            else:
                keep.append(d)
        dirs[:] = keep
    return sorted(out)


def measure(p):
    """(giờ sửa mới nhất, tổng byte) của một mục: chính nó và mọi thư mục / file bên trong."""
    st = p.stat()
    newest, size = st.st_mtime, 0 if p.is_dir() else st.st_size
    for parent, dirs, files in os.walk(p):
        for name in dirs + files:
            st = os.stat(os.path.join(parent, name))
            newest = max(newest, st.st_mtime)
            size += st.st_size if name in files else 0
    return newest, size


def expired(root, older_than_days=RETENTION_DAYS, now=None):
    """Bản cũ quá `cu_hon` ngày dưới `goc` → [(đường dẫn, số ngày, byte)], cũ nhất trước."""
    now = time.time() if now is None else now
    out = []
    for p in find_old_copies(root):
        newest, size = measure(p)
        age_days = int((now - newest) // 86400)
        if age_days >= older_than_days:
            out.append((p, age_days, size))
    return sorted(out, key=lambda m: -m[1])


def clean(root, older_than_days, confirm):
    """Liệt kê (và xóa khi xac_nhan) bản cũ quá hạn dưới `goc`, in từng dòng → ([đường dẫn tương đối đã liệt kê / đã xóa], số lỗi)."""
    entries = expired(root, older_than_days)
    errors, done = 0, []
    for p, age_days, size in entries:
        name = p.relative_to(root).as_posix()
        print(f'{age_days:>5} ngày {size / 1e6:>10.1f} MB  {name}')
        if confirm:
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError as e:
                errors += 1
                print(f'   ⚠ không xóa được (đang mở ở chương trình khác?): {e.strerror or e}')
                continue
        done.append(name)
    summary = f'{len(entries)} bản cũ quá {older_than_days} ngày, {sum(b for _, _, b in entries) / 1e9:.2f} GB'
    if not confirm:
        print(f'Tìm thấy {summary}' + (' — chạy lại với --xac-nhan để xóa hẳn' if entries else ''))
    elif errors:
        print(f'⚠ {summary}: {errors} mục không xóa được, đã xóa {len(entries) - errors}')
    else:
        print(f'✅ Đã xóa {summary}')
    return done, errors


def read_auto_config(root=None):
    """(chế độ, địa chỉ ntfy) theo data/cau_hinh.json; chế độ lạ → (None, …)."""
    f = Path(root or config.DATA_ROOT) / 'data' / config.CONFIG_FILE_NAME
    try:
        config_data = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        config_data = {}
    mode = str(config_data.get('don_cu_tu_dong') or 'tat').strip()
    return (mode if mode in MODES else None), str(config_data.get('ntfy_url') or '').strip()


def send_ntfy(url, title, body, opener=urllib.request.urlopen):
    """Một tin ntfy: thân chữ (cắt ở TRAN_NTFY byte), tiêu đề ở tham số `title` của thân JSON — header HTTP không nhận chữ có dấu.
    Hỏng chỉ in, không dừng lượt."""
    encoded = body.encode('utf-8')
    if len(encoded) > NTFY_BODY_LIMIT:
        body = encoded[:NTFY_BODY_LIMIT].decode('utf-8', 'ignore').rsplit('\n', 1)[0] + '\n…'
    root, _, topic = url.rstrip('/').rpartition('/')
    request = urllib.request.Request(root + '/', method='POST', headers={'Content-Type': 'application/json'},
                                data=json.dumps({'topic': topic, 'title': title, 'message': body, 'tags': ['wastebasket']},
                                                ensure_ascii=False).encode('utf-8'))
    try:
        with opener(request, timeout=20) as result:
            result.read()
    except OSError as e:
        print(f'⚠ không gửi được ntfy: {e}')


def run_auto(older_than_days=RETENTION_DAYS, sender=None):
    """Một lượt tự dọn mọi địa bàn của máy theo "don_cu_tu_dong" → mã thoát (0 ổn, 1 có mục không xóa được, 2 chế độ lạ)."""
    sender = sender or send_ntfy
    mode, url = read_auto_config()
    if mode is None:
        print('⚠ data/cau_hinh.json: "don_cu_tu_dong" không phải "tat" / "thu" / "bat" — coi như tắt, không làm gì')
        return 2
    if mode == 'tat':
        print('Tự dọn bản cũ đang tắt ("don_cu_tu_dong" trong data/cau_hinh.json) — không làm gì')
        return 0
    lines, errors = [], 0
    for locality in config.list_localities(config.DATA_ROOT):
        print(f'— {locality}')
        done, count = clean(Path(config.DATA_ROOT) / 'data' / locality, older_than_days, mode == 'bat')
        lines += [f'{locality}: {t}' for t in done]
        errors += count
    if url and (lines or errors):
        action_label = 'đã xóa' if mode == 'bat' else 'sẽ xóa khi bật (chạy thử)'
        sender(url, f'Bá Nin: dọn bản cũ — {len(lines)} mục {action_label}',
            '\n'.join(lines + ([f'{errors} mục không xóa được — xem data/_he_thong/don_cu/'] if errors else [])))
    return 1 if errors else 0


def schedule_command():
    python = Path(sys.executable)
    executable = python.with_name('pythonw.exe') if python.with_name('pythonw.exe').exists() else python   # pythonw: không bật cửa sổ đen
    command_line = f'"{executable}" -X utf8 "{Path(__file__).resolve()}" --tu-dong'
    if len(command_line) > 261:
        raise ValueError(f'Lệnh lịch dài {len(command_line)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'MONTHLY', '/D', '1', '/ST', '02:00', '/TN', TASK_NAME, '/TR', command_line]


def start_when_available_command():
    """schtasks không có cờ StartWhenAvailable: bật sau khi tạo — máy tắt đúng 02:00 ngày 1 thì chạy khi bật lại."""
    return ['powershell', '-NoProfile', '-Command', f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}'; "
            '$t.Settings.StartWhenAvailable = $true; Set-ScheduledTask -InputObject $t | Out-Null']


def main(argv=None, run_command=subprocess.run):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có don-cu: `banin don-cu` (nhường mã 75 → bản này)
    exit_code = lenh_rust.run_command('don-cu', argv, Path(__file__).resolve().parents[1])
    if exit_code is not None:
        return exit_code
    parser = argparse.ArgumentParser(description='Dọn bản cũ (_cu_<giờ>, _xoa, _thu_hoi) quá hạn lưu của địa bàn; mặc định chỉ liệt kê')
    parser.add_argument('--cu-hon', dest='older_than_days', type=int, default=RETENTION_DAYS, metavar='NGÀY',
                    help=f'hạn lưu: chỉ lấy bản cũ không được ghi thêm gì trong từng ấy ngày (mặc định {RETENTION_DAYS})')
    parser.add_argument('--xac-nhan', dest='confirm', action='store_true', help='xóa hẳn các mục liệt kê (không vào Thùng rác); không có cờ này chỉ liệt kê')
    g = parser.add_mutually_exclusive_group()
    g.add_argument('--tu-dong', dest='run_auto', action='store_true',
                   help='một lượt mọi địa bàn theo "don_cu_tu_dong" của data/cau_hinh.json (tat — mặc định / thu / bat), gửi ntfy; lịch gọi')
    g.add_argument('--dang-ky-lich', dest='register_schedule', action='store_true', help='đăng ký Task Scheduler chạy --tu-dong ngày 1 mỗi tháng lúc 02:00')
    g.add_argument('--go-lich', dest='remove_schedule', action='store_true', help='gỡ lịch đã đăng ký')
    config.add_locality_argument(parser)
    args = parser.parse_args(argv)
    if args.older_than_days < 1:
        parser.error('--cu-hon phải từ 1 ngày trở lên')
    if (args.run_auto or args.register_schedule or args.remove_schedule) and (args.confirm or args.dia_ban):
        parser.error('--tu-dong / --dang-ky-lich / --go-lich không đi với --xac-nhan, --dia-ban (chế độ lấy ở data/cau_hinh.json)')
    if args.register_schedule or args.remove_schedule:
        try:
            command = schedule_command() if args.register_schedule else ['schtasks', '/Delete', '/F', '/TN', TASK_NAME]
        except ValueError as e:
            print(f'✗ {e}')
            return 1
        result = run_command(command, capture_output=True, text=True, errors='replace')
        if not result.returncode and args.register_schedule:
            result = run_command(start_when_available_command(), capture_output=True, text=True, errors='replace')
        if result.returncode:
            print(f'✗ schtasks lỗi (mã {result.returncode}): {((result.stdout or "") + (result.stderr or "")).strip()}')
            return 1
        print(f'✅ Đã đặt lịch "{TASK_NAME}" ngày 1 mỗi tháng lúc 02:00 (Task Scheduler) — làm gì theo "don_cu_tu_dong"'
              if args.register_schedule else f'✅ Đã gỡ lịch "{TASK_NAME}"')
        return 0
    if args.run_auto:
        log_dir = Path(config.DATA_ROOT) / 'data' / '_he_thong' / 'don_cu'
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / f'{datetime.now():%Y-%m}.log', 'a', encoding='utf-8') as f,\
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return run_auto(args.older_than_days)
    config.apply_locality(args)
    return 1 if clean(config.require_locality()['LOCALITY_DIR'], args.older_than_days, args.confirm)[1] else 0


if __name__ == '__main__':
    sys.exit(main())
