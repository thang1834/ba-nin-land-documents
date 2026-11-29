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

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam.kho_drive import tep_tren_dia  # noqa: E402
from trung_tam.kho_tep import KhoTep  # noqa: E402

TEN_LICH = 'BaNin - keo ban sao may chu'
GIO_LICH = '01:30'
GIU_DUMP = 14
DU_TRU_BYTE = 1 << 30                       # sau khi kéo ổ còn ít nhất chừng này chỗ trống
GIO_TOI_DA = 8                              # Task Scheduler dừng lượt chạy quá chừng này giờ (lượt đầu tải cả kho)
MAU_SHA = re.compile(r'[0-9a-f]{64}')
MAU_DUMP = re.compile(r'banin-\d{4}-\d{2}-\d{2}_\d{4}\.dump(\.enc)?')   # .enc: bản mã hóa (máy chủ từ 29/11/2026); .dump: bản thô cũ
KHUC = 1 << 20
# bản sao khóa mã hóa bản sao lưu cất ở máy này (docs/quan-tri-may-chu.md mục 3, đoạn Khóa mã hóa bản sao lưu): có thì mỗi lượt so dấu
# vân tay trong đầu bản .enc vừa kéo (byte 16–24, = van_hanh.van_tay) với nó — bắt khóa máy chủ bị thay hay bản sao khóa ở đây sai
TEP_BAN_SAO_KHOA = GOC / '.secrets' / 'sao_luu_khoa'
DAU_KHOA = 'banin-sao-luu-1:'                # = van_hanh.DAU_KHOA


class LoiKeo(Exception):
    """Lượt kéo hỏng (ssh, bản dump lệch, thiếu chỗ) — thoát mã 1."""


def thu_muc_mac_dinh():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'BaNin' / 'ban-sao-may-chu'


class Luong:
    """Một lệnh `ban-sao <việc>` đang chạy qua ssh: `ra` = stdout nhị phân; `xong()` → (mã thoát, đuôi stderr)."""

    def __init__(self, p, loi):
        self.p, self._loi, self.ra = p, loi, p.stdout

    def xong(self):
        self.ra.read()
        ma = self.p.wait()
        self._loi.seek(0)
        return ma, self._loi.read().decode('utf-8', 'replace').strip()[-300:]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        self._loi.close()


def goi_ssh(may, khoa):
    """Hàm (việc, stdin bytes) → Luong của `ssh … sudo banin-van-hanh ban-sao <việc>`. Stdin ghi ở luồng riêng (danh sách sha256 dài hơn
    bộ đệm ống); stderr vào tệp tạm (không bao giờ chặn); không bật cửa sổ đen khi chạy theo lịch."""
    def goi(viec, vao=b''):
        loi = tempfile.TemporaryFile()
        p = subprocess.Popen(['ssh', '-i', str(khoa), '-o', 'BatchMode=yes', '-o', 'ServerAliveInterval=30', may,
                              f'sudo banin-van-hanh ban-sao {viec}'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=loi,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

        def ghi():
            try:
                p.stdin.write(vao)
                p.stdin.close()
            except OSError:
                pass
        threading.Thread(target=ghi, daemon=True).start()
        return Luong(p, loi)
    return goi


def _xong(luong, viec):
    ma, loi = luong.xong()
    if ma != 0:
        raise LoiKeo(f'máy chủ / ssh hỏng ở ban-sao {viec} (mã {ma}){": " + loi if loi else ""}')


def keo_csdl(goi, thu):
    """Bản dump mới của máy chủ → thu/<tên> + <tên>.sha256 (kiểm cỡ + sha256 trước khi đổi tên) → (tên, số byte)."""
    with goi('csdl') as l:
        try:
            dau = json.loads(l.ra.readline())
            ten, byte, sha = dau['ten'], int(dau['byte']), dau['sha256']
        except (ValueError, KeyError, TypeError):
            _xong(l, 'csdl')
            raise LoiKeo('máy chủ trả bản dump dạng lạ') from None
        if not MAU_DUMP.fullmatch(ten):
            raise LoiKeo(f'tên bản dump lạ {ten!a}')
        tam, h, con = thu / (ten + '.tam'), hashlib.sha256(), byte
        try:
            with open(tam, 'wb') as f:
                while con and (k := l.ra.read(min(KHUC, con))):
                    h.update(k)
                    f.write(k)
                    con -= len(k)
            _xong(l, 'csdl')
            if con or h.hexdigest() != sha:
                raise LoiKeo(f'bản dump {ten} nhận lệch ({"thiếu " + str(con) + " byte" if con else "sha256 khác"}) — bỏ')
            os.replace(tam, thu / ten)
        finally:
            tam.unlink(missing_ok=True)
    (thu / (ten + '.sha256')).write_text(f'{sha}  {ten}\n', encoding='ascii')
    return ten, byte


def kiem_van_tay(p, tep_khoa):
    """Bản .enc `p` mã hóa bằng đúng khóa của bản sao khóa `tep_khoa` (không có tệp đó: không so) — lệch → LoiKeo."""
    if not p.name.endswith('.enc') or not Path(tep_khoa).is_file():
        return
    dong = Path(tep_khoa).read_text(encoding='ascii', errors='replace').strip()
    try:
        khoa = bytes.fromhex(dong[len(DAU_KHOA):]) if dong.startswith(DAU_KHOA) else b''
    except ValueError:
        khoa = b''
    if len(khoa) != 32:
        raise LoiKeo(f'bản sao khóa {tep_khoa} dạng lạ (cần một dòng {DAU_KHOA}<64 chữ hex>)')
    vt = hashlib.sha256(b'banin-sao-luu/van-tay\n' + khoa).digest()[:8]
    with open(p, 'rb') as f:
        dau = f.read(24)
    if dau[16:24] != vt:
        hien = lambda v: '-'.join(v.hex()[i:i + 4] for i in range(0, 16, 4))  # noqa: E731
        raise LoiKeo(f'bản dump {p.name} mã hóa bằng khóa dấu vân tay {hien(dau[16:24])}, bản sao khóa {tep_khoa} là {hien(vt)} — '
                     'khóa máy chủ đã bị thay hoặc bản sao khóa ở đây sai: bản sao lưu mới không mở được bằng bản sao khóa này '
                     '(docs/quan-tri-may-chu.md mục 3)')


def bo_dump_cu(thu, giu):
    """Giữ `giu` bản dump mới nhất (tên mang mốc giờ — xếp theo tên là theo giờ), xóa bản cũ hơn cùng tệp .sha256 → số bản xóa."""
    cu = sorted((p for p in thu.glob('banin-*.dump*') if MAU_DUMP.fullmatch(p.name)), reverse=True)[max(giu, 1):]
    for p in cu:
        p.unlink()
        p.with_name(p.name + '.sha256').unlink(missing_ok=True)
    return len(cu)


def keo_tep(goi, kho, xin, cho_trong=shutil.disk_usage):
    """Xin máy chủ các tệp `xin` (sha256) → (số tệp nhận, số byte, số tệp lệch sha256). Mỗi tệp: tên tạm, kiểm sha256, rồi đổi tên —
    đứt giữa chừng thì tệp đã nhận vẫn giữ (tệp tạm đang dở thì xóa), lượt sau chỉ xin phần còn lại. Trước mỗi tệp kiểm chỗ trống (cỡ
    tệp chỉ còn trên Drive máy chủ không biết trước): ổ không còn đủ tệp đó + DU_TRU_BYTE thì dừng (LoiKeo)."""
    so = byte = lech = 0
    can = set(xin)
    with goi('tai', ''.join(s + '\n' for s in xin).encode('ascii')) as l:
        try:
            with tarfile.open(fileobj=l.ra, mode='r|') as tar:
                for m in tar:
                    sha = m.name
                    if not m.isfile() or not MAU_SHA.fullmatch(sha) or sha not in can:
                        continue
                    if (con := cho_trong(kho.goc).free) < m.size + DU_TRU_BYTE:
                        raise LoiKeo(f'ổ của {kho.goc} sắp hết chỗ: còn {con / 1e9:.1f} GB, tệp kế {m.size / 1e6:.1f} MB + '
                                     f'{DU_TRU_BYTE / 1e9:.0f} GB để trống — dừng, đã giữ {so} tệp nhận đủ; chọn thư mục ở ổ khác (--thu-muc)')
                    dich = kho.duong(sha)
                    dich.parent.mkdir(parents=True, exist_ok=True)
                    tam, h = dich.with_name(sha + '.tam'), hashlib.sha256()
                    nguon = tar.extractfile(m)
                    try:
                        with open(tam, 'wb') as f:
                            while k := nguon.read(KHUC):
                                h.update(k)
                                f.write(k)
                        if h.hexdigest() != sha:
                            lech += 1
                            continue
                        os.replace(tam, dich)
                    finally:
                        tam.unlink(missing_ok=True)
                    so, byte = so + 1, byte + m.size
        except (tarfile.TarError, EOFError, OSError) as e:
            _xong(l, 'tai')
            raise LoiKeo(f'luồng tệp đứt giữa chừng ({type(e).__name__}) — đã giữ {so} tệp nhận đủ') from None
        _xong(l, 'tai')
    return so, byte, lech


def keo(goi, thu_muc, giu=GIU_DUMP, cho_trong=shutil.disk_usage, tep_khoa=None):
    """Một lượt kéo → dict tóm tắt (`loi_csdl`: bản dump hỏng lượt này — kho tệp vẫn kéo tiếp). Kho tệp hỏng → LoiKeo."""
    tm = Path(thu_muc)
    (tm / 'csdl').mkdir(parents=True, exist_ok=True)
    kho = KhoTep(tm / 'kho_tep')
    kho.goc.mkdir(exist_ok=True)
    kq = {'loi_csdl': None, 'csdl': None, 'byte_csdl': 0, 'bo_dump': 0}
    try:
        kq['csdl'], kq['byte_csdl'] = keo_csdl(goi, tm / 'csdl')
        kq['bo_dump'] = bo_dump_cu(tm / 'csdl', giu)
        kiem_van_tay(tm / 'csdl' / kq['csdl'], TEP_BAN_SAO_KHOA if tep_khoa is None else tep_khoa)
    except LoiKeo as e:
        kq['loi_csdl'] = str(e)
    with goi('liet-ke') as l:
        try:
            ds = json.loads(l.ra.read())['tep']
        except (ValueError, KeyError, TypeError):
            ds = None
        _xong(l, 'liet-ke')
    if ds is None:
        raise LoiKeo('máy chủ trả danh sách tệp dạng lạ')
    ds = [d for d in ds if isinstance(d, list) and len(d) == 3 and isinstance(d[0], str) and MAU_SHA.fullmatch(d[0])]
    co = set(tep_tren_dia(kho))
    xin = [d for d in ds if d[0] not in co]
    can_byte = sum(d[1] or 0 for d in xin)
    if cho_trong(tm).free < can_byte + DU_TRU_BYTE:
        raise LoiKeo(f'ổ của {tm} không đủ chỗ: cần {can_byte / 1e9:.1f} GB + {DU_TRU_BYTE / 1e9:.0f} GB để trống, còn '
                     f'{cho_trong(tm).free / 1e9:.1f} GB — chọn thư mục ở ổ khác (--thu-muc)')
    so, byte, lech = keo_tep(goi, kho, [d[0] for d in xin], cho_trong) if xin else (0, 0, 0)
    co = set(tep_tren_dia(kho))
    bao = [d[0] for d in ds if not d[2] and d[0] in co]
    with goi('xac-nhan', ''.join(s + '\n' for s in bao).encode('ascii')) as l:      # cả khi không có gì mới: máy chủ ghi giờ kéo xong
        l.ra.read()                                                                  # (kiem-tra báo khi máy này nghỉ quá 3 ngày)
        _xong(l, 'xac-nhan')
    kq.update(tep_moi=so, byte_moi=byte, lech=lech, chua_lay=len(xin) - so - lech,
              chi_tren_drive=sum(1 for d in xin if d[1] is None and d[0] not in co), bao_may_chu=len(bao), tren_may_chu=len(ds),
              tep_o_day=len(co))
    return kq


def dong_nhat_ky(kq, loi=None, luc=None):
    luc = (luc or datetime.now()).strftime('%Y-%m-%d %H:%M')
    if loi:
        return f'{luc} HỎNG: {loi}'
    thieu = kq['lech'] + kq['chua_lay']
    csdl = (f'CSDL HỎNG ({kq["loi_csdl"]})' if kq['loi_csdl'] else
            f'CSDL {kq["csdl"]} ({kq["byte_csdl"] / 1e6:.1f} MB, bỏ {kq["bo_dump"]} bản cũ)')
    return (f'{luc} {"HỎNG" if kq["loi_csdl"] else "THIẾU" if thieu else "đủ"}: {csdl}; '
            f'kho tệp +{kq["tep_moi"]} tệp ({kq["byte_moi"] / 1e6:.1f} MB), ở đây {kq["tep_o_day"]} / máy chủ biết {kq["tren_may_chu"]}; '
            f'lệch sha256 {kq["lech"]}, chưa lấy được {kq["chua_lay"]} (chỉ còn trên Drive {kq["chi_tren_drive"]}); '
            f'đã báo máy chủ {kq["bao_may_chu"]}')


def _ps(s):
    return "'" + str(s).replace("'", "''") + "'"


def lenh_dang_ky(may, khoa, thu_muc, giu, gio, py=None):
    """Lệnh PowerShell đăng ký Task Scheduler (người dùng hiện tại, chỉ khi đã đăng nhập Windows — khóa SSH của người đó): chạy lệnh kéo
    mỗi ngày lúc `gio`, máy tắt lúc đó thì chạy khi bật lại, không chạy chồng hai lượt, dừng lượt quá GIO_TOI_DA giờ."""
    py = Path(py or sys.executable)
    w = py.with_name('pythonw.exe')
    py = w if w.is_file() else py                       # không bật cửa sổ đen lúc 01:30
    tham = subprocess.list2cmdline(['-X', 'utf8', str(Path(__file__).resolve()), may, '--khoa', str(Path(khoa).resolve()),
                                    '--thu-muc', str(Path(thu_muc).resolve()), '--giu', str(giu)])
    return ('$a = New-ScheduledTaskAction -Execute ' + _ps(py) + ' -Argument ' + _ps(tham) + ' -WorkingDirectory ' + _ps(GOC) + '; '
            '$t = New-ScheduledTaskTrigger -Daily -At ' + _ps(gio) + '; '
            '$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries '
            f'-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours {GIO_TOI_DA}); '
            'Register-ScheduledTask -TaskName ' + _ps(TEN_LICH) + ' -Action $a -Trigger $t -Settings $s '
            '-Description ' + _ps('Bá Nin: kéo bản sao thứ hai (CSDL + kho tệp) của máy chủ trung tâm — keo_ban_sao.py') + ' -Force | Out-Null')


def lenh_go():
    return 'Unregister-ScheduledTask -TaskName ' + _ps(TEN_LICH) + ' -Confirm:$false'


def chay_ps(lenh):
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', lenh], check=True)


def main(argv=None, goi=None, chay_lich=chay_ps):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/keo_ban_sao.py',
                                description='Kéo bản sao thứ hai (dump CSDL + kho tệp) của máy chủ trung tâm về máy quản trị qua ssh')
    p.add_argument('may', nargs='?', help='<người>@<máy> như dua_len.py (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', help='file khóa SSH riêng (ví dụ .secrets/oracle_vps)')
    p.add_argument('--thu-muc', default=str(thu_muc_mac_dinh()),
                   help='thư mục bản sao trên máy này (mặc định %%LOCALAPPDATA%%\\BaNin\\ban-sao-may-chu; ngoài thư mục dự án)')
    p.add_argument('--giu', type=int, default=GIU_DUMP, help=f'số bản dump CSDL giữ lại (mặc định {GIU_DUMP})')
    p.add_argument('--dang-ky-lich', nargs='?', const=GIO_LICH, metavar='GIỜ:PHÚT',
                   help=f'đăng ký Task Scheduler chạy lệnh này mỗi ngày (mặc định {GIO_LICH}), không kéo')
    p.add_argument('--go-lich', action='store_true', help='gỡ lịch Task Scheduler đã đăng ký')
    a = p.parse_args(argv)
    if a.giu < 1:
        p.error(f'--giu phải từ 1 trở lên (số bản dump CSDL giữ lại), không phải {a.giu}')
    if a.go_lich:
        chay_lich(lenh_go())
        print(f'Đã gỡ lịch "{TEN_LICH}"')
        return 0
    if not a.may or not a.khoa:
        p.error('cần <người>@<máy> và --khoa')
    tm = Path(a.thu_muc).resolve()
    if tm == GOC or GOC in tm.parents:
        p.error(f'--thu-muc {tm} nằm trong thư mục dự án — bản sao chứa dữ liệu cá nhân, đặt ngoài kho git / data/')
    if a.dang_ky_lich:
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', a.dang_ky_lich):
            p.error('--dang-ky-lich: giờ dạng GIỜ:PHÚT, ví dụ 01:30')
        chay_lich(lenh_dang_ky(a.may, a.khoa, tm, a.giu, a.dang_ky_lich))
        print(f'Đã đăng ký lịch "{TEN_LICH}" mỗi ngày {a.dang_ky_lich}: kéo về {tm}. Xem: Task Scheduler › Task Scheduler Library')
        return 0
    tm.mkdir(parents=True, exist_ok=True)
    try:
        kq, loi = keo(goi or goi_ssh(a.may, a.khoa), tm, a.giu), None
    except (LoiKeo, OSError) as e:
        kq, loi = None, str(e) if isinstance(e, LoiKeo) else f'{type(e).__name__}: {e}'
    dong = dong_nhat_ky(kq, loi)
    print(dong)
    with open(tm / 'nhat_ky.txt', 'a', encoding='utf-8') as f:
        f.write(dong + '\n')
    if loi or kq['loi_csdl']:
        return 1
    return 2 if kq['lech'] or kq['chua_lay'] else 0


if __name__ == '__main__':
    sys.exit(main())
