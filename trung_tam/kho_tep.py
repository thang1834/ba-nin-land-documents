"""Kho tệp của máy chủ trung tâm: giữ file gốc (PDF quét của hồ sơ, về sau ảnh tiếp nhận / đơn) trên đĩa máy chủ, nhận diện bằng sha256
của nội dung — <gốc>/<2 ký tự>/<2 ký tự>/<sha256>. Cùng nội dung chỉ một bản; tên file thật nằm ở bảng nghiệp vụ (ho_so_tep.ten), không
bao giờ thành đường dẫn trên đĩa, nên tên trong CSDL không dẫn ra ngoài kho được.

Thư mục gốc: TRUNG_TAM_KHO_TEP (trung_tam/cau_hinh.py).

Bản gốc trên Drive (người dùng chốt 16/11/2026 — trung_tam/kho_drive.py): khi đặt TRUNG_TAM_KHO_DRIVE_TOKEN, thư mục này là bộ đệm. Lệnh
`python -m trung_tam.kho_drive dong-bo` (timer 2 phút) đưa tệp mới lên Drive rồi ghi dấu <gốc>/.drive/<2>/<2>/<sha256> (nội dung = id
file Drive); chỉ tệp đã có dấu mới được dọn khỏi đĩa khi bộ đệm vượt trần. `co` = có trên đĩa hoặc có dấu; `mo` tệp đã bị dọn thì tải
về từ Drive (kiểm sha256) rồi đặt đúng chỗ cũ — phần gọi không đổi.

CRC-32 của từng tệp (đầu mục gói ZIP tải tiếp được — trung_tam/goi_zip.py, 24/11/2026) lưu đệm ở <gốc>/.crc/<2>/<2>/<sha256>; thư mục
chấm không bị dọn bộ đệm / đưa lên Drive như mọi thư mục dấu.

Bản sao thứ hai trên máy quản trị (KT-7, 28/11/2026 — trung_tam/trien_khai/keo_ban_sao.py): máy quản trị nhận đúng sha256 thì máy chủ ghi
dấu rỗng <gốc>/.ban_sao/<2>/<2>/<sha256>. Có thư mục .ban_sao thì `kho_drive dong-bo` không dọn "việc đã xong" tệp chưa có dấu này (trần
bộ đệm vẫn là chốt chặn cuối)."""

import hashlib
import os
import re
import shutil
import tempfile
import threading
import time
import zlib
from pathlib import Path

KHUC = 1024 * 1024
THU_MUC_DAU = '.drive'
THU_MUC_CRC = '.crc'            # CRC-32 lưu đệm của từng tệp (crc32) — cho gói ZIP tải tiếp được
THU_MUC_BAN_SAO = '.ban_sao'    # dấu "máy quản trị đã kéo tệp này về bản sao thứ hai" (= van_hanh.THU_MUC_BAN_SAO)
CHAM_LAI_GIAY = 3600            # `mo` đặt lại giờ sửa của tệp (thứ tự dọn bộ đệm: lâu không dùng nhất đi trước) tối đa mỗi giờ một lần
CAU_CHUA_TAI_DUOC = 'Tệp đang ở kho, chưa tải được — thử lại sau.'


class KhongCoTep(Exception):
    """Tệp có trong CSDL nhưng không có trong kho (chưa đẩy lên, kho trỏ sai thư mục)."""


class KhongTaiDuocTep(KhongCoTep):
    """Tệp đã bị dọn khỏi bộ đệm và lúc này không tải về được từ Drive (mất mạng, token hỏng) — phần gọi xử lý như KhongCoTep; API trả
    503 `kho_chua_tai_duoc` (trung_tam/loi.py), câu lỗi (str, core/thong_bao.cau_loi) là CAU_CHUA_TAI_DUOC."""

    def __str__(self):
        return CAU_CHUA_TAI_DUOC


def bam_file(duong):
    """→ (sha256 hex, số byte) của file, đọc theo khúc."""
    h, co = hashlib.sha256(), 0
    with open(duong, 'rb') as f:
        while khuc := f.read(KHUC):
            h.update(khuc)
            co += len(khuc)
    return h.hexdigest(), co


class KhoTep:
    def __init__(self, goc, drive=None):
        """drive: hàm không đối số → DriveRest (mỗi luồng gọi một lần) — có thì tệp đã bị dọn khỏi đĩa được tải về từ Drive."""
        self.goc = Path(goc)
        self.drive = drive
        self._rieng = threading.local()

    def dau(self, sha256):
        """Đường dẫn dấu "đã lên Drive" của tệp (nội dung = id file Drive)."""
        return self.goc / THU_MUC_DAU / sha256[:2] / sha256[2:4] / self.duong(sha256).name

    def id_drive(self, sha256):
        """id file Drive giữ bản gốc, chưa lên Drive → None."""
        try:
            return self.dau(sha256).read_text(encoding='ascii').strip() or None
        except FileNotFoundError:
            return None

    def giu_cho_ban_sao(self):
        """Máy quản trị đã kéo bản sao thứ hai ít nhất một lần (có thư mục .ban_sao) → dọn việc đã xong chờ tệp được kéo."""
        return (self.goc / THU_MUC_BAN_SAO).is_dir()

    def da_keo(self, sha256):
        """Máy quản trị đã nhận tệp này (dấu .ban_sao)."""
        return (self.goc / THU_MUC_BAN_SAO / sha256[:2] / sha256[2:4] / self.duong(sha256).name).is_file()

    def _duong_crc(self, sha256):
        return self.goc / THU_MUC_CRC / sha256[:2] / sha256[2:4] / self.duong(sha256).name

    def crc32_da_luu(self, sha256):
        """CRC-32 của tệp đã lưu đệm (crc32), chưa có → None."""
        try:
            return int(self._duong_crc(sha256).read_text(encoding='ascii'), 16)
        except (OSError, ValueError):
            return None

    def crc32(self, sha256, noi_dung=None):
        """CRC-32 của tệp — đầu mục ZIP cần (trung_tam/goi_zip.py). Lưu đệm ở <gốc>/.crc/<2>/<2>/<sha256> (8 chữ hex; nội dung tệp không
        đổi theo sha256 nên lưu mãi): lượt tải tiếp của gói nhiều GB không phải đọc lại các tệp đã phát. noi_dung: bytes của tệp đã đọc
        sẵn (khỏi đọc lại); không có thì đọc tệp (tải về từ Drive nếu đã rời bộ đệm). Không ghi được dấu thì vẫn trả CRC."""
        if (c := self.crc32_da_luu(sha256)) is not None:
            return c
        if noi_dung is not None:
            c = zlib.crc32(noi_dung)
        else:
            c = 0
            with open(self.mo(sha256), 'rb') as f:
                while khuc := f.read(KHUC):
                    c = zlib.crc32(khuc, c)
        d = self._duong_crc(sha256)
        try:
            d.parent.mkdir(parents=True, exist_ok=True)
            fd, tam = tempfile.mkstemp(dir=d.parent, suffix='.tam')
            with os.fdopen(fd, 'w', encoding='ascii') as f:
                f.write(f'{c:08x}')
            os.replace(tam, d)
        except OSError:
            pass
        return c

    def ghi_dau(self, sha256, file_id):
        d = self.dau(sha256)
        d.parent.mkdir(parents=True, exist_ok=True)
        fd, tam = tempfile.mkstemp(dir=d.parent, suffix='.tam')
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            f.write(file_id)
        os.replace(tam, d)

    def _dr(self):
        if not hasattr(self._rieng, 'dr'):
            self._rieng.dr = self.drive()
        return self._rieng.dr

    def _tai_ve(self, sha256, file_id):
        """Tải bản gốc từ Drive về đúng chỗ trong kho: vào thư mục tạm riêng của lần tải (hai yêu cầu cùng tải một tệp không ghi đè
        nhau), kiểm sha256, rồi đổi tên."""
        dich = self.duong(sha256)
        dich.parent.mkdir(parents=True, exist_ok=True)
        tam = Path(tempfile.mkdtemp(dir=dich.parent, prefix='.tai_'))
        try:
            self._dr().tai_ve(file_id, tam / sha256, sha256_mong_doi=sha256)
            os.replace(tam / sha256, dich)
        finally:
            shutil.rmtree(tam, ignore_errors=True)
        return dich

    def duong(self, sha256):
        if not re.fullmatch(r'[0-9a-f]{64}', sha256 or ''):
            raise ValueError('sha256 không hợp lệ')
        return self.goc / sha256[:2] / sha256[2:4] / sha256

    def co(self, sha256):
        """Có trên đĩa, hoặc đã lên Drive (và kho này tải về được)."""
        return self.duong(sha256).is_file() or (self.drive is not None and self.dau(sha256).is_file())

    def nhap(self, nguon):
        """Đưa file `nguon` vào kho → (sha256, số byte, vừa chép hay đã có sẵn). Chép qua tên tạm cùng thư mục rồi đổi tên: không bao giờ
        để lại tệp ghi dở dưới tên sha256."""
        sha256, co = bam_file(nguon)
        dich = self.duong(sha256)
        if dich.is_file() and dich.stat().st_size == co:
            return sha256, co, False
        dich.parent.mkdir(parents=True, exist_ok=True)
        fd, tam = tempfile.mkstemp(dir=dich.parent, suffix='.tam')
        os.close(fd)
        try:
            shutil.copyfile(nguon, tam)
            os.replace(tam, dich)
        except BaseException:
            Path(tam).unlink(missing_ok=True)
            raise
        return sha256, co, True

    def nhan(self, sha256, cac_khuc):
        """Nhận nội dung một tệp theo từng khúc bytes (tải lên qua mạng) vào kho dưới tên `sha256` → (số byte, vừa ghi hay đã có sẵn).
        Băm trong lúc ghi; nội dung không đúng sha256 → ValueError, không để lại gì. Đã có sẵn thì vẫn đọc hết luồng rồi bỏ."""
        dich = self.duong(sha256)
        da_co = dich.is_file()
        dich.parent.mkdir(parents=True, exist_ok=True)
        fd, tam = tempfile.mkstemp(dir=dich.parent, suffix='.tam')
        h, co = hashlib.sha256(), 0
        try:
            with os.fdopen(fd, 'wb') as f:
                for khuc in cac_khuc:
                    h.update(khuc)
                    co += len(khuc)
                    if not da_co:
                        f.write(khuc)
            if h.hexdigest() != sha256:
                raise ValueError('nội dung không khớp sha256')
            if da_co:
                return co, False
            os.replace(tam, dich)
            return co, True
        finally:
            Path(tam).unlink(missing_ok=True)

    def mo(self, sha256):
        """Đường dẫn tệp trên đĩa để đọc — đã bị dọn khỏi bộ đệm thì tải về từ Drive trước; không có ở đâu → KhongCoTep."""
        dich = self.duong(sha256)
        try:
            if time.time() - dich.stat().st_mtime > CHAM_LAI_GIAY:
                try:
                    os.utime(dich)
                except OSError:
                    pass
            return dich
        except FileNotFoundError:
            pass
        file_id = self.id_drive(sha256) if self.drive is not None else None
        if not file_id:
            raise KhongCoTep(sha256)
        try:
            return self._tai_ve(sha256, file_id)
        except Exception as e:
            raise KhongTaiDuocTep(sha256) from e
