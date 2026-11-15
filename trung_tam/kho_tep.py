"""Kho tệp của máy chủ trung tâm: giữ file gốc (PDF quét của hồ sơ, về sau ảnh tiếp nhận / đơn) trên đĩa máy chủ, nhận diện bằng sha256
của nội dung — <gốc>/<2 ký tự>/<2 ký tự>/<sha256>. Cùng nội dung chỉ một bản; tên file thật nằm ở bảng nghiệp vụ (ho_so_tep.ten), không
bao giờ thành đường dẫn trên đĩa, nên tên trong CSDL không dẫn ra ngoài kho được.

Thư mục gốc: TRUNG_TAM_KHO_TEP (trung_tam/cau_hinh.py). Khi có Drive (giai đoạn sau), thư mục này thành bộ đệm: tệp thiếu trên đĩa thì
lấy về từ Drive rồi đặt đúng chỗ này — phần gọi (`mo`) không đổi."""

import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

KHUC = 1024 * 1024


class KhongCoTep(Exception):
    """Tệp có trong CSDL nhưng không có trong kho (chưa đẩy lên, kho trỏ sai thư mục)."""


def bam_file(duong):
    """→ (sha256 hex, số byte) của file, đọc theo khúc."""
    h, co = hashlib.sha256(), 0
    with open(duong, 'rb') as f:
        while khuc := f.read(KHUC):
            h.update(khuc)
            co += len(khuc)
    return h.hexdigest(), co


class KhoTep:
    def __init__(self, goc):
        self.goc = Path(goc)

    def duong(self, sha256):
        if not re.fullmatch(r'[0-9a-f]{64}', sha256 or ''):
            raise ValueError('sha256 không hợp lệ')
        return self.goc / sha256[:2] / sha256[2:4] / sha256

    def co(self, sha256):
        return self.duong(sha256).is_file()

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
        """Đường dẫn tệp trên đĩa để đọc; không có → KhongCoTep."""
        dich = self.duong(sha256)
        if not dich.is_file():
            raise KhongCoTep(sha256)
        return dich
