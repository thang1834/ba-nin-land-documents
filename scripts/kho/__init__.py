"""
Phần Google Drive còn dùng sau khi gỡ chế độ kho Drive (22/11/2026 — docs/kho-drive.md).

- drive_rest.py  gọi Drive v3 cho máy chủ trung tâm (trung_tam/kho_drive, muc_luc_drive, bao_cao_drive, trien_khai/van_hanh) và lệnh đăng
                 nhập: thử lại có giãn cách, tải lên một lần / nối tiếp, tải về nối tiếp có kiểm sha256, quyền chia sẻ; không xóa vĩnh viễn
- loi.py         lỗi của drive_rest / xac_thuc
- xac_thuc.py    đăng nhập tài khoản kho (scripts/kho_dang_nhap.py --kho), token mã hóa DPAPI trong .secrets/ —
                 trung_tam/trien_khai/dang_nhap_drive.py so Gmail với token này
- to_ban_do.py   luật trạng thái file .dgn (đã đọc / cần đọc lại…), chung cho giao diện trên máy và máy chủ trung tâm
"""

import os
import platform


def ten_may():
    return os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node() or 'may'
