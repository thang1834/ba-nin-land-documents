"""Kéo bản sao thứ hai của máy chủ trung tâm (bản dump CSDL + kho tệp) về ổ máy quản trị — chạy ở MÁY QUẢN TRỊ, mỗi đêm theo lịch
(KT-7; người dùng chốt 28/11/2026: bản sao thứ hai đặt ở ổ máy quản trị, kéo về mỗi đêm — docs/quan-tri-may-chu.md mục 3).

python trung_tam/trien_khai/keo_ban_sao.py <người>@<máy> --khoa <khóa SSH> [--thu-muc <thư mục>] [--giu N]
python trung_tam/trien_khai/keo_ban_sao.py <người>@<máy> --khoa <khóa SSH> [--thu-muc …] [--giu N] --dang-ky-lich [GIỜ:PHÚT]
python trung_tam/trien_khai/keo_ban_sao.py --go-lich

Mỗi lượt đi qua ssh như dua_len.py (cùng khóa, không mở cổng mới); trên máy chủ là `sudo banin-van-hanh ban-sao …` (van_hanh.py):
  1. bản dump CSDL: máy chủ pg_dump vào tệp tạm, MÃ HÓA bằng khóa của máy chủ (máy này không giải mã, không cần khóa — bản sao khóa
     cất riêng: docs/quan-tri-may-chu.md mục 3), gửi kèm cỡ + sha256 → <thư mục>/csdl/banin-<ngày>_<giờ>.dump.enc và <tên>.sha256 (bản
     thô cũ .dump của máy chủ trước 29/11/2026 vẫn nhận); nhận lệch sha256 thì bỏ, báo hỏng. Có bản sao khóa .secrets/sao_luu_khoa thì
     so dấu vân tay trong đầu bản .enc với nó — lệch (khóa máy chủ bị thay / bản sao sai) thì báo hỏng, bản dump vẫn giữ. Giữ N bản mới nhất (--giu, mặc định 14),
     bản cũ hơn xóa;
  2. kho tệp, tăng dần: máy chủ kể mọi sha256 nó biết, chỉ xin tệp chưa có trong <thư mục>/kho_tep/<2>/<2>/<sha256>; từng tệp nhận vào tên
     tạm, kiểm sha256 (lệch thì bỏ), rồi mới đổi tên. Tệp còn trên đĩa máy chủ đi thẳng (không dùng Drive); tệp đã rời đĩa thì máy chủ
     tải từ Drive cho (lượt đầu, hay sau khi máy này nghỉ lâu) — Drive hỏng thì đêm sau xin lại;
  3. báo máy chủ các tệp đã có ở đây (dấu .ban_sao/): từ đó máy chủ không dọn khỏi đĩa tệp nào máy này chưa nhận (trần bộ đệm vẫn là
     chốt chặn cuối). Báo cả khi không có gì mới: máy chủ ghi giờ kéo xong, `kiem-tra` báo khi máy này quá 3 ngày chưa kéo xong.
Một dòng nhật ký mỗi lượt vào <thư mục>/nhat_ky.txt (và in ra). Mã thoát: 0 đủ; 2 thiếu một phần (tệp lệch sha256 / chưa lấy được — đêm
sau thử lại); 1 hỏng (ssh, bản dump lệch, thiếu chỗ trống, thư mục sai).
Thư mục mặc định %LOCALAPPDATA%\\BaNin\\ban-sao-may-chu (chỉ người dùng Windows này đọc được); không được nằm trong thư mục dự án (data/,
kho git). Bản sao chứa dữ liệu cá nhân (họ tên, CCCD, GCN) — docs/bao-mat-luu-tru.md.
--dang-ky-lich: đăng ký Task Scheduler chạy đúng lệnh này mỗi ngày lúc GIỜ:PHÚT (mặc định 01:30; máy tắt lúc đó thì chạy khi bật lại);
--go-lich: gỡ. Hai lệnh này chỉ gọi PowerShell trên máy này, không nối máy chủ."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from trung_tam.kho_drive import file_on_disk  # noqa: E402
from trung_tam.kho_tep import FileStore  # noqa: E402

SCHEDULE_NAME = 'BaNin - keo ban sao may chu'
SCHEDULE_HOUR = '01:30'
KEEP_DUMP = 14
RESERVE_BYTES = 1 << 30                       # sau khi kéo ổ còn ít nhất chừng này chỗ trống
MAX_HOUR = 8                              # Task Scheduler dừng lượt chạy quá chừng này giờ (lượt đầu tải cả kho)
SHA_PATTERN = re.compile(r'[0-9a-f]{64}')
DUMP_PATTERN = re.compile(r'banin-\d{4}-\d{2}-\d{2}_\d{4}\.dump(\.enc)?')   # .enc: bản mã hóa (máy chủ từ 29/11/2026); .dump: bản thô cũ
CHUNK = 1 << 20
# bản sao khóa mã hóa bản sao lưu cất ở máy này (docs/quan-tri-may-chu.md mục 3, đoạn Khóa mã hóa bản sao lưu): có thì mỗi lượt so dấu
# vân tay trong đầu bản .enc vừa kéo (byte 16–24, = van_hanh.van_tay) với nó — bắt khóa máy chủ bị thay hay bản sao khóa ở đây sai
BACKUP_LOCK_FILE = ROOT / '.secrets' / 'sao_luu_khoa'
KEY_STAMP = 'banin-sao-luu-1:'                # = van_hanh.DAU_KHOA


class PullError(Exception):
    """Lượt kéo hỏng (ssh, bản dump lệch, thiếu chỗ) — thoát mã 1."""


def default_folder():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'BaNin' / 'ban-sao-may-chu'


class Stream:
    """Một lệnh `ban-sao <việc>` đang chạy qua ssh: `ra` = stdout nhị phân; `xong()` → (mã thoát, đuôi stderr)."""

    def __init__(self, p, error):
        self.p, self._error, self.out = p, error, p.stdout

    def done(self):
        self.out.read()
        ma = self.p.wait()
        self._error.seek(0)
        return ma, self._error.read().decode('utf-8', 'replace').strip()[-300:]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        self._error.close()


def call_ssh(machine, key):
    """Hàm (việc, stdin bytes) → Luong của `ssh … sudo banin-van-hanh ban-sao <việc>`. Stdin ghi ở luồng riêng (danh sách sha256 dài hơn
    bộ đệm ống); stderr vào tệp tạm (không bao giờ chặn); không bật cửa sổ đen khi chạy theo lịch."""
    def goi(job, enter=b''):
        error = tempfile.TemporaryFile()
        p = subprocess.Popen(['ssh', '-i', str(key), '-o', 'BatchMode=yes', '-o', 'ServerAliveInterval=30', machine,
                              f'sudo banin-van-hanh ban-sao {job}'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=error,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

        def write():
            try:
                p.stdin.write(enter)
                p.stdin.close()
            except OSError:
                pass
        threading.Thread(target=write, daemon=True).start()
        return Stream(p, error)
    return goi


def _done(count, job):
    ma, error = count.done()
    if ma != 0:
        raise PullError(f'máy chủ / ssh hỏng ở ban-sao {job} (mã {ma}){": " + error if error else ""}')


def pull_db(package, thu):
    """Bản dump mới của máy chủ → thu/<tên> + <tên>.sha256 (kiểm cỡ + sha256 trước khi đổi tên) → (tên, số byte)."""
    with package('csdl') as l:
        try:
            first = json.loads(l.ra.readline())
            name, byte, sha = first['ten'], int(first['byte']), first['sha256']
        except (ValueError, KeyError, TypeError):
            _done(l, 'csdl')
            raise PullError('máy chủ trả bản dump dạng lạ') from None
        if not DUMP_PATTERN.fullmatch(name):
            raise PullError(f'tên bản dump lạ {name!a}')
        temp, h, remaining = thu / (name + '.tam'), hashlib.sha256(), byte
        try:
            with open(temp, 'wb') as f:
                while remaining and (k := l.ra.read(min(CHUNK, remaining))):
                    h.update(k)
                    f.write(k)
                    remaining -= len(k)
            _done(l, 'csdl')
            if remaining or h.hexdigest() != sha:
                raise PullError(f'bản dump {name} nhận lệch ({"thiếu " + str(remaining) + " byte" if remaining else "sha256 khác"}) — bỏ')
            os.replace(temp, thu / name)
        finally:
            temp.unlink(missing_ok=True)
    (thu / (name + '.sha256')).write_text(f'{sha}  {name}\n', encoding='ascii')
    return name, byte


def check_fingerprint(p, key_file):
    """Bản .enc `p` mã hóa bằng đúng khóa của bản sao khóa `tep_khoa` (không có tệp đó: không so) — lệch → LoiKeo."""
    if not p.name.endswith('.enc') or not Path(key_file).is_file():
        return
    row = Path(key_file).read_text(encoding='ascii', errors='replace').strip()
    try:
        key = bytes.fromhex(row[len(KEY_STAMP):]) if row.startswith(KEY_STAMP) else b''
    except ValueError:
        key = b''
    if len(key) != 32:
        raise PullError(f'bản sao khóa {key_file} dạng lạ (cần một dòng {KEY_STAMP}<64 chữ hex>)')
    vt = hashlib.sha256(b'banin-sao-luu/van-tay\n' + key).digest()[:8]
    with open(p, 'rb') as f:
        first = f.read(24)
    if first[16:24] != vt:
        show = lambda v: '-'.join(v.hex()[i:i + 4] for i in range(0, 16, 4))  # noqa: E731
        raise PullError(f'bản dump {p.name} mã hóa bằng khóa dấu vân tay {show(first[16:24])}, bản sao khóa {key_file} là {show(vt)} — '
                     'khóa máy chủ đã bị thay hoặc bản sao khóa ở đây sai: bản sao lưu mới không mở được bằng bản sao khóa này '
                     '(docs/quan-tri-may-chu.md mục 3)')


def remove_old_dump(thu, keep):
    """Giữ `giu` bản dump mới nhất (tên mang mốc giờ — xếp theo tên là theo giờ), xóa bản cũ hơn cùng tệp .sha256 → số bản xóa."""
    old = sorted((p for p in thu.glob('banin-*.dump*') if DUMP_PATTERN.fullmatch(p.name)), reverse=True)[max(keep, 1):]
    for p in old:
        p.unlink()
        p.with_name(p.name + '.sha256').unlink(missing_ok=True)
    return len(old)


def pull_file(package, store, ask, wait_inside=shutil.disk_usage):
    """Xin máy chủ các tệp `xin` (sha256) → (số tệp nhận, số byte, số tệp lệch sha256). Mỗi tệp: tên tạm, kiểm sha256, rồi đổi tên —
    đứt giữa chừng thì tệp đã nhận vẫn giữ (tệp tạm đang dở thì xóa), lượt sau chỉ xin phần còn lại. Trước mỗi tệp kiểm chỗ trống (cỡ
    tệp chỉ còn trên Drive máy chủ không biết trước): ổ không còn đủ tệp đó + DU_TRU_BYTE thì dừng (LoiKeo)."""
    number = byte = mismatch = 0
    can = set(ask)
    with package('tai', ''.join(s + '\n' for s in ask).encode('ascii')) as l:
        try:
            with tarfile.open(fileobj=l.ra, mode='r|') as tar:
                for m in tar:
                    sha = m.name
                    if not m.isfile() or not SHA_PATTERN.fullmatch(sha) or sha not in can:
                        continue
                    if (remaining := wait_inside(store.root).free) < m.size + RESERVE_BYTES:
                        raise PullError(f'ổ của {store.root} sắp hết chỗ: còn {remaining / 1e9:.1f} GB, tệp kế {m.size / 1e6:.1f} MB + '
                                     f'{RESERVE_BYTES / 1e9:.0f} GB để trống — dừng, đã giữ {number} tệp nhận đủ; chọn thư mục ở ổ khác (--thu-muc)')
                    target = store.path_of(sha)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    temp, h = target.with_name(sha + '.tam'), hashlib.sha256()
                    source = tar.extractfile(m)
                    try:
                        with open(temp, 'wb') as f:
                            while k := source.read(CHUNK):
                                h.update(k)
                                f.write(k)
                        if h.hexdigest() != sha:
                            mismatch += 1
                            continue
                        os.replace(temp, target)
                    finally:
                        temp.unlink(missing_ok=True)
                    number, byte = number + 1, byte + m.size
        except (tarfile.TarError, EOFError, OSError) as e:
            _done(l, 'tai')
            raise PullError(f'luồng tệp đứt giữa chừng ({type(e).__name__}) — đã giữ {number} tệp nhận đủ') from None
        _done(l, 'tai')
    return number, byte, mismatch


def pull(package, folder, keep=KEEP_DUMP, wait_inside=shutil.disk_usage, key_file=None):
    """Một lượt kéo → dict tóm tắt (`loi_csdl`: bản dump hỏng lượt này — kho tệp vẫn kéo tiếp). Kho tệp hỏng → LoiKeo."""
    tm = Path(folder)
    (tm / 'csdl').mkdir(parents=True, exist_ok=True)
    store = FileStore(tm / 'kho_tep')
    store.root.mkdir(exist_ok=True)
    result = {'loi_csdl': None, 'csdl': None, 'byte_csdl': 0, 'bo_dump': 0}
    try:
        result['csdl'], result['byte_csdl'] = pull_db(package, tm / 'csdl')
        result['bo_dump'] = remove_old_dump(tm / 'csdl', keep)
        check_fingerprint(tm / 'csdl' / result['csdl'], BACKUP_LOCK_FILE if key_file is None else key_file)
    except PullError as e:
        result['loi_csdl'] = str(e)
    with package('liet-ke') as l:
        try:
            items = json.loads(l.ra.read())['tep']
        except (ValueError, KeyError, TypeError):
            items = None
        _done(l, 'liet-ke')
    if items is None:
        raise PullError('máy chủ trả danh sách tệp dạng lạ')
    items = [d for d in items if isinstance(d, list) and len(d) == 3 and isinstance(d[0], str) and SHA_PATTERN.fullmatch(d[0])]
    has = set(file_on_disk(store))
    ask = [d for d in items if d[0] not in has]
    can_byte = sum(d[1] or 0 for d in ask)
    if wait_inside(tm).free < can_byte + RESERVE_BYTES:
        raise PullError(f'ổ của {tm} không đủ chỗ: cần {can_byte / 1e9:.1f} GB + {RESERVE_BYTES / 1e9:.0f} GB để trống, còn '
                     f'{wait_inside(tm).free / 1e9:.1f} GB — chọn thư mục ở ổ khác (--thu-muc)')
    number, byte, mismatch = pull_file(package, store, [d[0] for d in ask], wait_inside) if ask else (0, 0, 0)
    has = set(file_on_disk(store))
    report = [d[0] for d in items if not d[2] and d[0] in has]
    with package('xac-nhan', ''.join(s + '\n' for s in report).encode('ascii')) as l:      # cả khi không có gì mới: máy chủ ghi giờ kéo xong
        l.ra.read()                                                                  # (kiem-tra báo khi máy này nghỉ quá 3 ngày)
        _done(l, 'xac-nhan')
    result.update(tep_moi=number, byte_moi=byte, lech=mismatch, chua_lay=len(ask) - number - mismatch,
              chi_tren_drive=sum(1 for d in ask if d[1] is None and d[0] not in has), bao_may_chu=len(report), tren_may_chu=len(items),
              tep_o_day=len(has))
    return result


def log_line(result, error=None, time=None):
    time = (time or datetime.now()).strftime('%Y-%m-%d %H:%M')
    if error:
        return f'{time} HỎNG: {error}'
    missing = result['lech'] + result['chua_lay']
    db = (f'CSDL HỎNG ({result["loi_csdl"]})' if result['loi_csdl'] else
            f'CSDL {result["csdl"]} ({result["byte_csdl"] / 1e6:.1f} MB, bỏ {result["bo_dump"]} bản cũ)')
    return (f'{time} {"HỎNG" if result["loi_csdl"] else "THIẾU" if missing else "đủ"}: {db}; '
            f'kho tệp +{result["tep_moi"]} tệp ({result["byte_moi"] / 1e6:.1f} MB), ở đây {result["tep_o_day"]} / máy chủ biết {result["tren_may_chu"]}; '
            f'lệch sha256 {result["lech"]}, chưa lấy được {result["chua_lay"]} (chỉ còn trên Drive {result["chi_tren_drive"]}); '
            f'đã báo máy chủ {result["bao_may_chu"]}')


def _ps(s):
    return "'" + str(s).replace("'", "''") + "'"


def register_command(machine, key, folder, keep, hour, py=None):
    """Lệnh PowerShell đăng ký Task Scheduler (người dùng hiện tại, chỉ khi đã đăng nhập Windows — khóa SSH của người đó): chạy lệnh kéo
    mỗi ngày lúc `gio`, máy tắt lúc đó thì chạy khi bật lại, không chạy chồng hai lượt, dừng lượt quá GIO_TOI_DA giờ."""
    py = Path(py or sys.executable)
    w = py.with_name('pythonw.exe')
    py = w if w.is_file() else py                       # không bật cửa sổ đen lúc 01:30
    participate = subprocess.list2cmdline(['-X', 'utf8', str(Path(__file__).resolve()), machine, '--khoa', str(Path(key).resolve()),
                                    '--thu-muc', str(Path(folder).resolve()), '--giu', str(keep)])
    return ('$a = New-ScheduledTaskAction -Execute ' + _ps(py) + ' -Argument ' + _ps(participate) + ' -WorkingDirectory ' + _ps(ROOT) + '; '
            '$t = New-ScheduledTaskTrigger -Daily -At ' + _ps(hour) + '; '
            '$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries '
            f'-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours {MAX_HOUR}); '
            'Register-ScheduledTask -TaskName ' + _ps(SCHEDULE_NAME) + ' -Action $a -Trigger $t -Settings $s '
            '-Description ' + _ps('Bá Nin: kéo bản sao thứ hai (CSDL + kho tệp) của máy chủ trung tâm — keo_ban_sao.py') + ' -Force | Out-Null')


def remove_command():
    return 'Unregister-ScheduledTask -TaskName ' + _ps(SCHEDULE_NAME) + ' -Confirm:$false'


def run_ps(command):
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', command], check=True)


def main(argv=None, package=None, run_schedule=run_ps):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/keo_ban_sao.py',
                                description='Kéo bản sao thứ hai (dump CSDL + kho tệp) của máy chủ trung tâm về máy quản trị qua ssh')
    p.add_argument('may', nargs='?', help='<người>@<máy> như dua_len.py (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--thu-muc', default=str(default_folder()),
                   help='thư mục bản sao trên máy này (mặc định %%LOCALAPPDATA%%\\BaNin\\ban-sao-may-chu; ngoài thư mục dự án)')
    p.add_argument('--giu', type=int, default=KEEP_DUMP, help=f'số bản dump CSDL giữ lại (mặc định {KEEP_DUMP})')
    p.add_argument('--dang-ky-lich', nargs='?', const=SCHEDULE_HOUR, metavar='GIỜ:PHÚT',
                   help=f'đăng ký Task Scheduler chạy lệnh này mỗi ngày (mặc định {SCHEDULE_HOUR}), không kéo')
    p.add_argument('--go-lich', action='store_true', help='gỡ lịch Task Scheduler đã đăng ký')
    a = p.parse_args(argv)
    if a.giu < 1:
        p.error(f'--giu phải từ 1 trở lên (số bản dump CSDL giữ lại), không phải {a.giu}')
    if a.go_lich:
        run_schedule(remove_command())
        print(f'Đã gỡ lịch "{SCHEDULE_NAME}"')
        return 0
    if not a.may or not a.khoa:
        p.error('cần <người>@<máy> và --khoa')
    tm = Path(a.thu_muc).resolve()
    if tm == ROOT or ROOT in tm.parents:
        p.error(f'--thu-muc {tm} nằm trong thư mục dự án — bản sao chứa dữ liệu cá nhân, đặt ngoài kho git / data/')
    if a.dang_ky_lich:
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', a.dang_ky_lich):
            p.error('--dang-ky-lich: giờ dạng GIỜ:PHÚT, ví dụ 01:30')
        run_schedule(register_command(a.may, a.khoa, tm, a.giu, a.dang_ky_lich))
        print(f'Đã đăng ký lịch "{SCHEDULE_NAME}" mỗi ngày {a.dang_ky_lich}: kéo về {tm}. Xem: Task Scheduler › Task Scheduler Library')
        return 0
    tm.mkdir(parents=True, exist_ok=True)
    try:
        result, error = pull(package or call_ssh(a.may, a.khoa), tm, a.giu), None
    except (PullError, OSError) as e:
        result, error = None, str(e) if isinstance(e, PullError) else f'{type(e).__name__}: {e}'
    row = log_line(result, error)
    print(row)
    with open(tm / 'nhat_ky.txt', 'a', encoding='utf-8') as f:
        f.write(row + '\n')
    if error or result['loi_csdl']:
        return 1
    return 2 if result['lech'] or result['chua_lay'] else 0


if __name__ == '__main__':
    sys.exit(main())
