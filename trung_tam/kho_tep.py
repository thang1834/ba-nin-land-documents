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

CHUNK_SIZE = 1024 * 1024
STAMP_FOLDER = '.drive'
CRC_DIR_NAME = '.crc'            # CRC-32 lưu đệm của từng tệp (crc32) — cho gói ZIP tải tiếp được
BACKUP_FOLDER = '.ban_sao'    # dấu "máy quản trị đã kéo tệp này về bản sao thứ hai" (= van_hanh.THU_MUC_BAN_SAO)
RETRY_SECONDS = 3600            # `mo` đặt lại giờ sửa của tệp (thứ tự dọn bộ đệm: lâu không dùng nhất đi trước) tối đa mỗi giờ một lần
MESSAGE_NOT_DOWNLOADABLE = 'Tệp đang ở kho, chưa tải được — thử lại sau.'


class NoFile(Exception):
    """Tệp có trong CSDL nhưng không có trong kho (chưa đẩy lên, kho trỏ sai thư mục)."""


class CannotDownloadFile(NoFile):
    """Tệp đã bị dọn khỏi bộ đệm và lúc này không tải về được từ Drive (mất mạng, token hỏng) — phần gọi xử lý như NoFile; API trả
    503 `kho_chua_tai_duoc` (trung_tam/loi.py), câu lỗi (str, core/thong_bao.message_from_error) là CAU_CHUA_TAI_DUOC."""

    def __str__(self):
        return MESSAGE_NOT_DOWNLOADABLE


def hash_file(path):
    """→ (sha256 hex, số byte) của file, đọc theo khúc."""
    hasher, size = hashlib.sha256(), 0
    with open(path, 'rb') as stream:
        while chunk := stream.read(CHUNK_SIZE):
            hasher.update(chunk)
            size += len(chunk)
    return hasher.hexdigest(), size


class FileStore:
    def __init__(self, root, drive=None):
        """drive: hàm không đối số → DriveRest (mỗi luồng gọi một lần) — có thì tệp đã bị dọn khỏi đĩa được tải về từ Drive."""
        self.root = Path(root)
        self.drive = drive
        self._thread_local = threading.local()

    def stamp_path(self, sha256):
        """Đường dẫn dấu "đã lên Drive" của tệp (nội dung = id file Drive)."""
        return self.root / STAMP_FOLDER / sha256[:2] / sha256[2:4] / self.path_of(sha256).name

    def drive_id(self, sha256):
        """id file Drive giữ bản gốc, chưa lên Drive → None."""
        try:
            return self.stamp_path(sha256).read_text(encoding='ascii').strip() or None
        except FileNotFoundError:
            return None

    def hold_backup_slot(self):
        """Máy quản trị đã kéo bản sao thứ hai ít nhất một lần (có thư mục .ban_sao) → dọn việc đã xong chờ tệp được kéo."""
        return (self.root / BACKUP_FOLDER).is_dir()

    def pulled(self, sha256):
        """Máy quản trị đã nhận tệp này (dấu .ban_sao)."""
        return (self.root / BACKUP_FOLDER / sha256[:2] / sha256[2:4] / self.path_of(sha256).name).is_file()

    def _crc_path(self, sha256):
        return self.root / CRC_DIR_NAME / sha256[:2] / sha256[2:4] / self.path_of(sha256).name

    def saved_crc32(self, sha256):
        """CRC-32 của tệp đã lưu đệm (crc32), chưa có → None."""
        try:
            return int(self._crc_path(sha256).read_text(encoding='ascii'), 16)
        except (OSError, ValueError):
            return None

    def crc32(self, sha256, content=None):
        """CRC-32 của tệp — đầu mục ZIP cần (trung_tam/goi_zip.py). Lưu đệm ở <gốc>/.crc/<2>/<2>/<sha256> (8 chữ hex; nội dung tệp không
        đổi theo sha256 nên lưu mãi): lượt tải tiếp của gói nhiều GB không phải đọc lại các tệp đã phát. content: bytes của tệp đã đọc
        sẵn (khỏi đọc lại); không có thì đọc tệp (tải về từ Drive nếu đã rời bộ đệm). Không ghi được dấu thì vẫn trả CRC."""
        if (crc := self.saved_crc32(sha256)) is not None:
            return crc
        if content is not None:
            crc = zlib.crc32(content)
        else:
            crc = 0
            with open(self.open_file(sha256), 'rb') as stream:
                while chunk := stream.read(CHUNK_SIZE):
                    crc = zlib.crc32(chunk, crc)
        crc_path = self._crc_path(sha256)
        try:
            crc_path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_path = tempfile.mkstemp(dir=crc_path.parent, suffix='.tam')
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                stream.write(f'{crc:08x}')
            os.replace(temp_path, crc_path)
        except OSError:
            pass
        return crc

    def write_stamp(self, sha256, file_id):
        marker_path = self.stamp_path(sha256)
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=marker_path.parent, suffix='.tam')
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(file_id)
        os.replace(temp_path, marker_path)

    def _drive_client(self):
        if not hasattr(self._thread_local, 'drive_client'):
            self._thread_local.drive_client = self.drive()
        return self._thread_local.drive_client

    def _download(self, sha256, file_id):
        """Tải bản gốc từ Drive về đúng chỗ trong kho: vào thư mục tạm riêng của lần tải (hai yêu cầu cùng tải một tệp không ghi đè
        nhau), kiểm sha256, rồi đổi tên."""
        destination = self.path_of(sha256)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(dir=destination.parent, prefix='.tai_'))
        try:
            self._drive_client().download(file_id, temp_dir / sha256, expected_sha256=sha256)
            os.replace(temp_dir / sha256, destination)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        return destination

    def path_of(self, sha256):
        if not re.fullmatch(r'[0-9a-f]{64}', sha256 or ''):
            raise ValueError('sha256 không hợp lệ')
        return self.root / sha256[:2] / sha256[2:4] / sha256

    def has_file(self, sha256):
        """Có trên đĩa, hoặc đã lên Drive (và kho này tải về được)."""
        return self.path_of(sha256).is_file() or (self.drive is not None and self.stamp_path(sha256).is_file())

    def import_file(self, source):
        """Đưa file `source` vào kho → (sha256, số byte, vừa chép hay đã có sẵn). Chép qua tên tạm cùng thư mục rồi đổi tên: không bao giờ
        để lại tệp ghi dở dưới tên sha256."""
        sha256, size = hash_file(source)
        destination = self.path_of(sha256)
        if destination.is_file() and destination.stat().st_size == size:
            return sha256, size, False
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=destination.parent, suffix='.tam')
        os.close(fd)
        try:
            shutil.copyfile(source, temp_path)
            os.replace(temp_path, destination)
        except BaseException:
            Path(temp_path).unlink(missing_ok=True)
            raise
        return sha256, size, True

    def receive_file(self, sha256, chunks):
        """Nhận nội dung một tệp theo từng khúc bytes (tải lên qua mạng) vào kho dưới tên `sha256` → (số byte, vừa ghi hay đã có sẵn).
        Băm trong lúc ghi; nội dung không đúng sha256 → ValueError, không để lại gì. Đã có sẵn thì vẫn đọc hết luồng rồi bỏ."""
        destination = self.path_of(sha256)
        already_present = destination.is_file()
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=destination.parent, suffix='.tam')
        hasher, size = hashlib.sha256(), 0
        try:
            with os.fdopen(fd, 'wb') as stream:
                for chunk in chunks:
                    hasher.update(chunk)
                    size += len(chunk)
                    if not already_present:
                        stream.write(chunk)
            if hasher.hexdigest() != sha256:
                raise ValueError('nội dung không khớp sha256')
            if already_present:
                return size, False
            os.replace(temp_path, destination)
            return size, True
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def open_file(self, sha256):
        """Đường dẫn tệp trên đĩa để đọc — đã bị dọn khỏi bộ đệm thì tải về từ Drive trước; không có ở đâu → NoFile."""
        destination = self.path_of(sha256)
        try:
            if time.time() - destination.stat().st_mtime > RETRY_SECONDS:
                try:
                    os.utime(destination)
                except OSError:
                    pass
            return destination
        except FileNotFoundError:
            pass
        file_id = self.drive_id(sha256) if self.drive is not None else None
        if not file_id:
            raise NoFile(sha256)
        try:
            return self._download(sha256, file_id)
        except Exception as error:
            raise CannotDownloadFile(sha256) from error
