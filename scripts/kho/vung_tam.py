"""
Vùng tạm của một lần chạy bước trên kho Drive: kéo đầu vào về đây, chạy script bước như với data/ cục bộ (GTDD_DATA_ROOT trỏ vào
đây), đẩy kết quả lên, kiểm trên Drive, rồi xóa — máy không giữ dữ liệu cá nhân lâu dài (quyết định 26/10/2026).

  <GTDD_KHO_TAM hoặc C:\\GTDD_TAM>\\<máy>\\<job>\\
      data\\<tinh>\\<phuong>\\…      cây giống data/ (config.duong_dan(root=<job>))
      _kho\\trang_thai.json         pha hiện tại + bản ghi kéo/đẩy (ghi đè nguyên tử), PID bộ chạy (pid_bo_chay) / script (pid_script)
      _kho\\nhat_ky.jsonl           từng sự kiện, ghi nối và fsync (đọc lại khi máy treo giữa chừng)

Đường dẫn chỉ gồm ký tự ASCII (MicroStation, Tesseract không mở được đường dẫn có dấu). Chỉ xóa vùng tạm khi pha là 'kiem_xong'
(mọi file đẩy lên đã kiểm sha256 trên Drive) hoặc 'xong' — lỗi giữa chừng thì giữ lại để đẩy tiếp (con_sot()).
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import config
from kho import ten_may
from kho.loi import KhoLoi

PHA = ('moi', 'keo', 'keo_xong', 'chay', 'chay_xong', 'day', 'kiem', 'kiem_xong', 'xong', 'loi')
PHA_DUOC_XOA = ('kiem_xong', 'xong')


def goc_vung_tam():
    """Thư mục chứa các vùng tạm của máy này."""
    return Path(os.environ.get(config.KHO_TAM_ENV) or config.KHO_TAM_MAC_DINH) / _ascii(ten_may())


def _ascii(s):
    return ''.join(c if c.isascii() and (c.isalnum() or c in '-_') else '_' for c in str(s)) or 'may'


def _pid_song(pid, ghi_luc=None):
    """PID còn là một tiến trình python đang chạy (PID đã bị cấp lại cho chương trình khác thì coi như đã chết). ghi_luc (giây epoch,
    lúc PID được ghi): tiến trình ra đời sau đó là PID tái dùng — sau mất điện Windows cấp lại PID cũ cho một python khác, kể cả chính
    tiến trình đang hỏi — cũng coi như đã chết (rà soát RV-3, như xuat_ban_do_ngam.dang_doc_ngam)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.argtypes, k32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k32.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION; không mở được = không phải của mình
    if not h:
        return False
    try:
        ma, n = wintypes.DWORD(), wintypes.DWORD(1024)
        if not k32.GetExitCodeProcess(h, ctypes.byref(ma)) or ma.value != 259:      # 259 = STILL_ACTIVE
            return False
        t = [wintypes.FILETIME() for _ in range(4)]
        if ghi_luc is not None and k32.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
            if ((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7 - 11644473600 > ghi_luc + 5:
                return False
        ten = ctypes.create_unicode_buffer(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, ten, ctypes.byref(n)):
            return True
        exe = Path(ten.value).name.lower()
        return 'python' in exe or exe == Path(sys.executable).name.lower()
    finally:
        k32.CloseHandle(h)


def _kiem_ascii(p):
    if not str(p).isascii():
        raise KhoLoi(f'Vùng tạm {p} có ký tự có dấu — MicroStation/Tesseract không mở được; đặt {config.KHO_TAM_ENV} '
                     'thành đường dẫn không dấu (ví dụ C:\\GTDD_TAM)')


class VungTam:
    def __init__(self, goc):
        self.goc = Path(goc)
        self.job = self.goc.name

    @property
    def data(self):
        return self.goc / 'data'

    @property
    def _kho(self):
        return self.goc / '_kho'

    def cuc_bo(self, p):
        """Đường dẫn trên máy của đường dẫn logic p (tương đối gốc kho, như dưới data/)."""
        from kho.dinh_danh import chuan_duong_dan
        f = (self.data / chuan_duong_dan(p)).resolve()
        if self.data.resolve() not in f.parents:
            raise KhoLoi(f'{p} ra ngoài vùng tạm')
        return f

    def logic(self, f):
        """Đường dẫn logic của file f nằm trong vùng tạm."""
        return Path(f).resolve().relative_to(self.data.resolve()).as_posix()

    def trang_thai(self):
        try:
            return json.loads((self._kho / 'trang_thai.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def ghi_trang_thai(self, **thay):
        """Gộp thay vào trang_thai.json (ghi file tạm rồi thay — không để lại nửa file khi máy treo)."""
        d = self.trang_thai()
        if 'pha' in thay and thay['pha'] not in PHA:
            raise ValueError(f'Pha không hợp lệ: {thay["pha"]!r}')
        d.update(thay)
        d['cap_nhat'] = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
        self._kho.mkdir(parents=True, exist_ok=True)
        tam = self._kho / 'trang_thai.json.tmp'
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tam, self._kho / 'trang_thai.json')
        return d

    def ghi_nhat_ky(self, hanh_dong, **chi_tiet):
        self._kho.mkdir(parents=True, exist_ok=True)
        dong = {'luc': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), 'hanh_dong': hanh_dong, **chi_tiet}
        with open(self._kho / 'nhat_ky.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(dong, ensure_ascii=False) + '\n')
            f.flush()
            os.fsync(f.fileno())

    def doc_nhat_ky(self):
        try:
            return [json.loads(x) for x in (self._kho / 'nhat_ky.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        except OSError:
            return []

    def dang_song(self):
        """Lần chạy này còn sống ở tiến trình khác trên máy (bộ chạy pid_bo_chay hoặc script pid_script còn là tiến trình python) —
        Đẩy tiếp / Giải phóng khóa không được đụng. Bộ chạy đang hỏi (cùng tiến trình) không tính. Tiến trình ra đời sau lần ghi
        trang_thai.json cuối (PID ghi trước đó) là PID tái dùng, không tính."""
        st = self.trang_thai()
        try:
            ghi_luc = (self._kho / 'trang_thai.json').stat().st_mtime
        except OSError:
            ghi_luc = None
        return any(_pid_song(pid, ghi_luc) for pid in (st.get('pid_bo_chay') if st.get('pid_bo_chay') != os.getpid() else None,
                                                       st.get('pid_script')))

    def xoa(self):
        """Xóa cả vùng tạm — chỉ khi mọi thứ đã lên Drive và kiểm xong."""
        pha = self.trang_thai().get('pha')
        if pha not in PHA_DUOC_XOA:
            raise KhoLoi(f'Vùng tạm {self.goc} đang ở pha {pha!r} — chưa kiểm xong trên Drive nên không xóa')
        goc_chung = goc_vung_tam().resolve()
        if goc_chung not in self.goc.resolve().parents:
            raise KhoLoi(f'{self.goc} không nằm trong {goc_chung} — không xóa')
        shutil.rmtree(self.goc)


def tao(buoc, ma_phien=None, han_che_quyen=True):
    """Vùng tạm mới cho một lần chạy bước: <gốc>\\<máy>\\<yyyymmdd_hhmmss>_b<bước>_<4 hex>."""
    goc = goc_vung_tam()
    _kiem_ascii(goc)
    job = f'{datetime.now():%Y%m%d_%H%M%S}_b{_ascii(buoc)}_{secrets.token_hex(2)}'
    vt = VungTam(goc / job)
    vt.data.mkdir(parents=True)
    icacls = None
    if han_che_quyen and os.name == 'nt':        # chỉ tài khoản Windows đang chạy đọc được (dữ liệu cá nhân)
        icacls = subprocess.run(['icacls', str(vt.goc), '/inheritance:r', '/grant:r', f'{os.environ.get("USERNAME", "")}:(OI)(CI)F'],
                                capture_output=True, text=True, errors='replace')
    vt.ghi_trang_thai(pha='moi', job=job, buoc=str(buoc), ma_phien=ma_phien, may=ten_may(), pid_bo_chay=os.getpid())
    vt.ghi_nhat_ky('tao', buoc=str(buoc), ma_phien=ma_phien)
    if icacls is not None and icacls.returncode:
        # ổ FAT/exFAT (USB) không có ACL, hoặc tài khoản không được đổi quyền: vùng tạm giữ quyền thừa kế — tài khoản khác trên máy đọc
        # được hồ sơ quét / sổ kéo về. Trước 29/10/2026 lặng im (rà soát T4-205); không chặn chạy, chỉ báo để người vận hành biết.
        loi = ((icacls.stderr or '').strip() or (icacls.stdout or '').strip())[-200:]
        vt.ghi_nhat_ky('icacls_loi', ma=icacls.returncode, loi=loi)
        print(f'[kho] ⚠ Không siết được quyền vùng tạm {vt.goc} (icacls mã {icacls.returncode}: {loi or "không rõ lý do"}) — tài khoản '
              f'Windows khác trên máy này đọc được file kéo về. Đặt {config.KHO_TAM_ENV} vào ổ NTFS (mặc định {config.KHO_TAM_MAC_DINH}) '
              'nếu máy dùng chung', flush=True)
    return vt


def con_sot():
    """Vùng tạm của máy này chưa xong (máy treo, mất mạng, lỗi đẩy): mới nhất trước."""
    goc = goc_vung_tam()
    if not goc.is_dir():
        return []
    ds = [VungTam(p) for p in goc.iterdir() if (p / '_kho' / 'trang_thai.json').is_file()]
    return sorted((v for v in ds if v.trang_thai().get('pha') != 'xong'), key=lambda v: v.job, reverse=True)
