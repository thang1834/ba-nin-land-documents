"""
Kho dữ liệu chung trên Google Drive + Google Sheets (kế hoạch người dùng duyệt 26/10/2026).

Một Gmail kho sở hữu mọi file dưới thư mục gốc GTDD (↔ data/), xếp theo <tinh>/<phuong>/ như cây cục bộ. Mỗi người đăng nhập
app bằng Gmail của mình (lịch sử Drive/Sheets ghi đúng người làm); file họ tạo được đề nghị chuyển sở hữu về kho, máy quản trị
(nơi duy nhất giữ token kho) nhận định kỳ. Gọi Drive bằng REST trên google.auth AuthorizedSession (một requests.Session), cùng
cách làm với ocr/llm_ocr.py — không dùng google-api-python-client.

- loi.py         lỗi riêng của kho (chưa đăng nhập, không có quyền, hết dung lượng, mất kết nối…)
- dinh_danh.py   đường dẫn logic ↔ thuộc tính file trên Drive (băm tên, giới hạn 124 byte), chọn bản chính khi trùng tên
- xac_thuc.py    đăng nhập OAuth Desktop, token mã hóa DPAPI trong .secrets/, phiên HTTP đã xác thực
- drive_rest.py  gọi Drive v3: thử lại có giãn cách, tải lên một lần / nối tiếp, tải về nối tiếp có kiểm sha256, quyền chia sẻ;
                 không xóa vĩnh viễn
- kho.py         lớp Kho: đọc/ghi/liệt kê/di chuyển/sao chép/bỏ vào thùng rác theo đường dẫn logic
- kho_gia.py     Drive giả trong bộ nhớ (cùng tên hàm với drive_rest) cho test
- so_huu.py      đề nghị (người tạo) / nhận (máy quản trị) chuyển sở hữu về kho
- dung_luong.py  dung lượng kho và Gmail từng người, ngưỡng cảnh báo/chặn, bản ghi _he_thong/dung_luong.json
- chia_se.py     cấp/thu quyền theo thư mục địa bàn (chỉ quản trị)
- kiem_tra.py    mục [0] Kho của Bước 0
- vung_tam.py    thư mục tạm ASCII của một lần chạy bước (data/ giả + nhật ký từng pha), chỉ xóa khi đã kiểm trên kho
- khoa.py        khóa thuê trên _he_thong/khoa/ (tạo rồi liệt kê, sớm nhất thắng, hạn theo giờ Drive, gia hạn ở luồng nền)
- su_kien.py     nhật ký sự kiện chung _he_thong/su_kien/<ngày>/<máy>_<job>.jsonl
- dong_bo.py     kéo về vùng tạm / đẩy lên theo quy tắc ba bên / kiểm sha256 / đề nghị chuyển sở hữu
"""

import json
import os
import platform

import config

CHE_DO = ('local', 'drive')


def che_do():
    """'local' (data/ trên máy, như trước) hoặc 'drive': biến KHO_BACKEND > data/cau_hinh.json["kho"] > 'local'."""
    v = (os.environ.get(config.KHO_BACKEND_ENV) or '').strip().lower()
    if not v:
        try:
            v = str(json.loads(config.CAU_HINH_FILE.read_text(encoding='utf-8')).get('kho') or '').strip().lower()
        except (OSError, ValueError, AttributeError):
            v = ''
    if v and v not in CHE_DO:
        raise ValueError(f'{config.KHO_BACKEND_ENV} phải là local hoặc drive, nhận {v!r}')
    return v or 'local'


def ten_may():
    return os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node() or 'may'


def mo_kho(vai='nguoi', viec=None):
    """Kho trên Drive thật bằng token của vai ('nguoi' = Gmail đang đăng nhập máy này, 'kho' = máy quản trị)."""
    from kho import xac_thuc
    from kho.drive_rest import DriveRest
    from kho.kho import Kho, NguoiLam
    from kho.loi import KhoLoi
    goc = config.kho_goc_id()
    if not goc:
        raise KhoLoi('Chưa có ID thư mục gốc GTDD trên Drive (config.KHO_GOC_ID_MAC_DINH hoặc biến GTDD_KHO_GOC_ID)')
    dr = DriveRest(xac_thuc.phien_http(vai))
    email = dr.about(fields='user(emailAddress)')['user']['emailAddress']
    return Kho(dr, goc, config.kho_email(), NguoiLam(may=ten_may(), email=email, viec=viec))
