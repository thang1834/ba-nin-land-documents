"""Google Sheet của danh sách phân loại một phiên Bước 1 (21/11/2026 — người dùng: "có thêm nút để mở cái danh sách phân loại ra nhé, tôi
cần check 1 số thứ"; chốt mở trên Google Sheets).

Danh sách phân loại = dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx trong cây tệp của địa bàn (Bước 1 trên máy chủ ghi vào — trung_tam/
buoc_1.py). Kho tệp đưa nó lên Drive dưới tên = sha256 nên không có chỗ cố định để mở. Ở đây máy chủ giữ MỘT Google Sheet cho mỗi
(địa bàn, phiên), cùng đường với Sheet Báo cáo ngày / Sổ theo dõi theo thôn (trung_tam/bao_cao_drive.dong_bo_chung — cùng thư mục
`Bá Nin — báo cáo công việc`, tên `Danh sách phân loại — <xã> — <phiên>`): lần đầu tải xlsx lên thành Sheet, chạy lại Bước 1 (file đổi
sha256) thì lần bấm sau THAY NỘI DUNG chính Sheet đó (giữ link). Sheet nhận ra bằng thuộc tính `banin_pl_<sha1(phiên)[:16]>` = id địa
bàn (mã phiên có thể có chữ có dấu — khóa thuộc tính chỉ dùng chữ hex). Chỉ cập nhật khi có người bấm Mở, không có luồng nền."""

import hashlib
from pathlib import Path

from trung_tam import bao_cao_drive as BCD
from trung_tam import buoc_2

_nho = {}                       # khóa thuộc tính của phiên → {id địa bàn: (id Sheet, sha256 bản đã đưa lên)}


def quen():
    """Bỏ mọi id đã nhớ (test)."""
    _nho.clear()


def khoa(dot):
    return 'banin_pl_' + hashlib.sha1(dot.encode('utf-8')).hexdigest()[:16]


def ten(ten_xa, dot):
    return f'Danh sách phân loại — {ten_xa} — {dot}'


def duong(dot):
    """Đường dẫn danh sách phân loại của phiên trong cây tệp của địa bàn."""
    return buoc_2.duong_nguon(dot)


def dong_bo(dr, kho, db, dot, sha256):
    """Sheet danh sách phân loại phiên `dot` của địa bàn `db` mang đúng nội dung xlsx `sha256` (tệp trong kho tệp) → id Sheet. Đã đúng
    thì không tải lại."""
    k = khoa(dot)
    return BCD.dong_bo_chung(dr, _nho.setdefault(k, {}), k, db.id, ten(db.ten_xa, dot), sha256,
                             lambda: Path(kho.mo(sha256)).read_bytes())
