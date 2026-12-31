"""Chạy hai bản của một bước trên hai bản sao giống hệt của một thư mục dữ liệu rồi so mọi thứ: mã thoát, stdout / stderr từng dòng, cây file
ra, xlsx từng ô, docx từng phần, JSON và file khác từng byte (so_tep.py). Cách dùng: README.md cùng thư mục.

  python -X utf8 tests/so_buoc/so_hai_lenh.py --liet-ke
  python -X utf8 tests/so_buoc/so_hai_lenh.py                                    # A = Python, B = BANIN_LENH_RUST_TEP
  python -X utf8 tests/so_buoc/so_hai_lenh.py --b python --buoc 2 --nhanh        # kiểm bộ so: Python với Python

Hai lượt chạy ở CÙNG một đường dẫn (thư mục đổi tên đi giữa hai lượt) nên đường dẫn trong log / JSON không phải che."""

import argparse
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import so_tep as ST

GOC = Path(__file__).resolve().parents[2]
BIEN_RUST = 'BANIN_LENH_RUST_TEP'
BIEN_NOI_LOI = 'BANIN_SO_NOI_LOI'             # 1: bỏ phần chi tiết của lỗi Python trong câu ("(JSONDecodeError: …)")
SCRIPT = {'1': '1_process_land_data.py', '2': '2_gcn_tracker.py', '4': '4_ocr_processor.py', '5': '5_export_ocr_report.py',
          'ngay': 'bao_cao_ngay.py'}
LENH_RUST = {'1': 'buoc-1', '2': 'buoc-2', '4': 'buoc-4', '5': 'buoc-5', 'ngay': 'bao-cao-ngay'}
HET_GIO = 900
MA_NHUONG = 75                                # bản Rust nhường bản Python (scripts/lenh_rust.py)


@dataclass
class KetQua:
    ma: list                                  # mã thoát của từng lệnh
    ra: bytes
    loi: bytes
    tu: datetime
    den: datetime
    giay: float
    goc: Path = None                          # cây dữ liệu sau khi chạy
    nhuong: int = 0                           # số lệnh bản Rust nhường bản Python (mã CODE_YIELD)

    @property
    def khung(self):
        return ST.khung(self.tu, self.den)


@dataclass
class SoSanh:
    a: KetQua
    b: KetQua
    lech: list = field(default_factory=list)
    so_tep: int = 0


# ---------------------------------------------------------------- lệnh
def lenh_py(buoc, tham_so, boc=False):
    """Bản Python: đúng lệnh giao diện / máy thợ gọi; boc: qua chay_py.py (không LibreOffice, đo độ phủ)."""
    script = str(GOC / 'scripts' / SCRIPT[buoc])
    return [sys.executable, '-X', 'utf8', *([str(Path(__file__).with_name('chay_py.py'))] if boc else []), script, *tham_so]


def lenh_rust(buoc, tham_so, boc=False):
    """Bản Rust: BANIN_LENH_RUST_TEP <lệnh> <cùng tham số>."""
    tep = os.environ.get(BIEN_RUST)
    if not tep:
        raise SystemExit(f'Chưa đặt {BIEN_RUST} (đường dẫn nhị phân banin)')
    return [tep, LENH_RUST[buoc], *tham_so]


def moi_truong(goc, khong_lo=False, hat_giong='0', phu=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('GTDD_', 'BANIN_LOI_RUST', 'KHO_BACKEND', 'PYTHON', 'SO_BUOC'))}
    e.update({'GTDD_DATA_ROOT': str(goc), 'GTDD_MAY': 'MAY_THU', 'GTDD_NGUOI': 'thu@vidu.vn', 'KHO_BACKEND': 'local', 'COLUMNS': '200',
              'PYTHONHASHSEED': hat_giong})
    e.pop('BANIN_KHONG_LIBREOFFICE', None)
    if khong_lo:
        e['BANIN_KHONG_LIBREOFFICE'] = '1'
    if phu:
        e['SO_BUOC_PHU'] = str(phu)
    return e


@contextlib.contextmanager
def giu_khoa(tep):
    """Mở `tep` như Excel đang mở (chỉ cho người khác đọc): os.replace đè lên → PermissionError. Chỉ Windows."""
    if not tep:
        yield
        return
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k32.CreateFileW(str(tep), 0x80000000, 1, None, 3, 0, None)        # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING
    if h in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        k32.CloseHandle(h)


def _xoa(d):
    """rmtree chịu được soffice vừa thoát còn giữ file và file chỉ đọc."""
    for _ in range(40):
        if not Path(d).exists():
            return
        shutil.rmtree(d, onexc=lambda f, p, e: (os.chmod(p, 0o700), f(p)) if isinstance(e, PermissionError) else None)
        if not Path(d).exists():
            return
        time.sleep(0.25)
    raise RuntimeError(f'không xóa được {d}')


def _doi_ten(a, b):
    _xoa(b)
    for _ in range(40):
        try:
            os.rename(a, b)
            return
        except PermissionError:
            time.sleep(0.25)
    shutil.copytree(a, b, copy_function=shutil.copy2)
    _xoa(a)


def _goi(lenh, env):
    """subprocess.run; tiến trình không khởi động nổi vì máy hết tài nguyên (0xC0000142) thì thử lại — không phải kết quả của lệnh."""
    for _ in range(10):
        r = subprocess.run(lenh, cwd=GOC, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=HET_GIO)
        if r.returncode & 0xFFFFFFFF != 0xC0000142:
            return r
        time.sleep(3)
    raise RuntimeError('máy không khởi động nổi tiến trình con (0xC0000142) — bớt việc đang chạy rồi thử lại')


# ---------------------------------------------------------------- bộ so
class BoSo:
    """with BoSo(dung) as bo: bo.so(ca, lenh_b=…). dung(thư mục) dựng cây dữ liệu giả một lần; mỗi ca: sao cây, ca.chuan_bi sửa, rồi sao
    tiếp cho từng lượt chạy. tam: thư mục làm việc (nên ngắn: hồ sơ LibreOffice nằm trong đó)."""

    def __init__(self, dung=None, tam=None, mau=None):
        self._stopped, self._tam_cho, self._mau = dung, tam, mau

    def __enter__(self):
        self.tam = Path(tempfile.mkdtemp(prefix='sb_', dir=self._tam_cho)).resolve()
        self.mau = Path(self._mau) if self._mau else self.tam / 'mau'
        if not self._mau:
            self._stopped(self.mau)
        return self

    def __exit__(self, *_):
        _xoa(self.tam)

    def _dung_ca(self, ca):
        d = self.tam / 'ca'
        _xoa(d)
        bo = ca.bo_qua
        shutil.copytree(self.mau, d, copy_function=shutil.copy2,
                        ignore=(lambda _, ten: [t for t in ten if t.startswith(bo)]) if bo else None)
        if ca.chuan_bi:
            ca.chuan_bi(d / 'data')
        self.truoc = ST.cay(d)

    def _chay(self, ca, tao_lenh, ten, hat_giong='0', phu=None, cuoi=True):
        w = self.tam / 'w'
        if cuoi:                                  # lượt cuối của ca: dùng luôn cây đã dựng, khỏi sao
            _doi_ten(self.tam / 'ca', w)
        else:
            _xoa(w)
            shutil.copytree(self.tam / 'ca', w, copy_function=shutil.copy2)
        khong_lo = not ca.lo
        cho = {'{goc}': str(w), '{db}': str(w / 'data' / Path(*ca.dia_ban.split('/')))}

        def thay(s):
            return next((str(Path(g + s[len(k):])) for k, g in cho.items() if s.startswith(k)), s)
        env = moi_truong(w, khong_lo, hat_giong, phu)
        env.update(ca.env)
        ma, ra, loi = [], b'', b''
        tu, t0 = datetime.now(), time.perf_counter()
        nhuong = 0
        with giu_khoa(w / 'data' / ca.khoa if ca.khoa else None):
            for i, (buoc, ts) in enumerate(ca.lenh):
                if i and ca.giua:
                    ca.giua(w / 'data')
                ts = [thay(str(x)) for x in ts]
                lenh = tao_lenh(buoc, ts, boc=khong_lo or bool(phu))
                r = _goi(lenh, env)
                if tao_lenh is lenh_rust and r.returncode == MA_NHUONG:      # như lớp bọc scripts/lenh_rust.py: chạy bản Python
                    nhuong += 1
                    r = _goi(lenh_py(buoc, ts, boc=khong_lo or bool(phu)), env)
                ma.append(r.returncode)
                ra, loi = ra + r.stdout, loi + r.stderr
        kq = KetQua(ma, ra, loi, tu, datetime.now(), time.perf_counter() - t0, nhuong=nhuong)
        kq.goc = self.tam / ten
        _doi_ten(w, kq.goc)
        return kq

    def chay_mot(self, ca, tao_lenh=lenh_py, ten='a', phu=None, hat_giong='0'):
        self._dung_ca(ca)
        return self._chay(ca, tao_lenh, ten, hat_giong, phu)

    def so(self, ca, lenh_a=lenh_py, lenh_b=lenh_rust, noi_loi=None, hat_giong_b='1'):
        """→ SoSanh."""
        noi_loi = os.environ.get(BIEN_NOI_LOI) == '1' if noi_loi is None else noi_loi
        for _ in range(3):
            self._dung_ca(ca)
            a = self._chay(ca, lenh_a, 'a', cuoi=False)
            b = self._chay(ca, lenh_b, 'b', hat_giong_b)
            if a.tu.date() == b.den.date():
                break                         # hai lượt vắt qua nửa đêm: ngày trong báo cáo khác nhau → chạy lại
        return so_ket_qua(a, b, noi_loi)


def so_ket_qua(a, b, noi_loi=False):
    kq = SoSanh(a, b)
    if a.ma != b.ma:
        kq.lech.append(ST.Lech('mã thoát', '', a.ma, b.ma))
    kq.lech += ST.so_dong('stdout', ST.chuan_log(a.ra, a.khung, noi_loi), ST.chuan_log(b.ra, b.khung, noi_loi))
    la, lb = ST.chuan_loi(a.loi, a.khung, noi_loi), ST.chuan_loi(b.loi, b.khung, noi_loi)
    if la == ['<lỗi chương trình>'] and any(b.ma):
        lb = la                               # Python chết giữa chừng (traceback): bản kia chỉ cần cùng mã thoát, cùng file
    kq.lech += ST.so_dong('stderr', la, lb)
    ds, kq.file_count = ST.so_cay(a.goc, b.goc, a.khung, b.khung)
    kq.lech += ds
    return kq


def main():
    import ca_buoc
    p = argparse.ArgumentParser(description='So hai bản của Bước 1 / 2 / 5 / báo cáo ngày trên dữ liệu giả')
    p.add_argument('--buoc', nargs='*', choices=ca_buoc.BUOC, default=None)
    p.add_argument('--ca', nargs='*', default=None, help='chỉ ca có tên chứa một trong các chữ này')
    p.add_argument('--nhanh', action='store_true', help='bỏ ca cần LibreOffice thật')
    p.add_argument('--b', choices=('rust', 'python'), default='rust', help='bản B (mặc định nhị phân ở BANIN_LENH_RUST_TEP)')
    p.add_argument('--liet-ke', action='store_true')
    p.add_argument('--kin', action='store_true', help='không in giá trị ô / dòng log')
    p.add_argument('--toi-da', type=int, default=3, help='số chỗ in cho mỗi loại lệch')
    p.add_argument('--noi-loi', action='store_true', help=f'bỏ phần chi tiết của lỗi Python trong câu (như {BIEN_NOI_LOI}=1)')
    a = p.parse_args()
    ds = ca_buoc.chon(a.buoc, a.ca, nhanh=a.nhanh)
    if a.liet_ke:
        for ca in ds:
            print(f'{ca.ten:<46} {"LibreOffice" if ca.lo else "nhanh":<12} {" ; ".join(b + " " + " ".join(map(str, t)) for b, t in ca.lenh)}')
        print(f'{len(ds)} ca')
        return 0
    hong, ta, tb, tep, nhuong = [], 0.0, 0.0, 0, []
    with BoSo(ca_buoc.dung) as bo:
        for i, ca in enumerate(ds, 1):
            kq = bo.so(ca, lenh_b=lenh_rust if a.b == 'rust' else lenh_py, noi_loi=a.noi_loi or None)
            ta, tb, tep = ta + kq.a.giay, tb + kq.b.giay, tep + kq.file_count
            if kq.b.nhuong:
                nhuong.append(ca.ten)
            print(f'[{i}/{len(ds)}] {"✓" if not kq.lech else "✗"} {ca.ten}: mã {kq.a.ma}, {kq.file_count} file, A {kq.a.giay:.1f} s, B {kq.b.giay:.1f} s'
                  + (f', nhường Python {kq.b.nhuong} lệnh' if kq.b.nhuong else '') + (f', {len(kq.lech)} lệch' if kq.lech else ''), flush=True)
            if kq.lech:
                hong.append(ca.ten)
                ST.in_lech(kq.lech, a.kin, a.maximum)
    print(f'{len(ds)} ca, {tep} file, {len(hong)} ca lệch, {len(nhuong)} ca nhường Python; A {ta:.0f} s, B {tb:.0f} s'
          + (f': {", ".join(hong)}' if hong else ''))
    return 1 if hong else 0


if __name__ == '__main__':
    sys.exit(main())
