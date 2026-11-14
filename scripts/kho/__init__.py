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
- kiem_tra.py    mục [0] Kho của Bước 0; file/thư mục trùng tên trong cây hồ sơ quét (mục [3])
- vung_tam.py    thư mục tạm ASCII của một lần chạy bước (data/ giả + nhật ký từng pha), chỉ xóa khi đã kiểm trên kho
- khoa.py        khóa thuê trên _he_thong/khoa/ (tạo rồi liệt kê, sớm nhất thắng, hạn theo giờ Drive, gia hạn ở luồng nền)
- su_kien.py     nhật ký sự kiện chung _he_thong/su_kien/<ngày>/<máy>_<job>.jsonl
- dong_bo.py     kéo về vùng tạm / đẩy lên theo quy tắc ba bên / kiểm sha256 / đề nghị chuyển sở hữu
- sheets_rest.py gọi Sheets API v4 (đọc, ghi, thêm dòng, batchUpdate) trên cùng phiên và bộ thử lại với Drive
- kieu.py        kiểu ô (chuỗi TEXT, ngày serial, số, công thức theo locale) và khai báo cột Cot
- bang.py        lớp bảng: đọc, ghi theo khóa có kỳ vọng + nhật ký, thêm dòng an toàn khi nhiều người cùng ghi, dựng cấu trúc
- chuyen_doi.py  bảng loại B: đẩy xlsx thành Google Sheet rồi chuẩn hóa (dropdown INDIRECT, locale)
- bang_gia.py    Sheets giả trong bộ nhớ (cùng tên hàm với sheets_rest) cho test
- chuyen.py      chuyển data/ trên máy lên kho (bảng thành Google Sheet như các bước trên kho) và kéo về — kho_chuyen_len.py, kho_keo_ve.py
"""

import json
import os
import platform

import config

CHE_DO = ('local', 'drive')
VIEC_ENV, VAI_ENV = 'GTDD_KHO_VIEC', 'GTDD_KHO_VAI'      # bộ chạy kho đặt cho script bước: job và token đang dùng


def _che_do_nguon():
    """(giá trị đặt, nguồn): 'bien' = biến KHO_BACKEND, 'cau_hinh' = data/cau_hinh.json["kho"], 'mac_dinh' = không đặt gì ('')."""
    v = (os.environ.get(config.KHO_BACKEND_ENV) or '').strip().lower()
    if v:
        return v, 'bien'
    try:
        v = str(json.loads(config.CAU_HINH_FILE.read_text(encoding='utf-8')).get('kho') or '').strip().lower()
    except (OSError, ValueError, AttributeError):
        v = ''
    return (v, 'cau_hinh') if v else ('', 'mac_dinh')


def che_do():
    """'local' (data/ trên máy, như trước) hoặc 'drive': biến KHO_BACKEND > data/cau_hinh.json["kho"] > mặc định — 'local', riêng
    bản đóng gói phát cho người dùng (config.BAN_PHAT_HANH) là 'drive': người dùng làm trên kho chung, khỏi gõ setx — trừ gói chế độ máy
    (config.GOI_CHE_DO_MAY, dong_goi --che-do may, mặc định từ 14/11/2026) vẫn 'local'. Bản chỉ Rà soát
    OCR (config.CHI_RA_SOAT) và bản chỉ Đổi tên theo mã GCN (config.CHI_DOI_TEN) luôn 'local': biến hay cấu hình kho còn sót trên máy
    không đưa nó lên Drive."""
    if config.CHI_RA_SOAT or config.CHI_DOI_TEN:
        return 'local'
    v, _ = _che_do_nguon()
    if v and v not in CHE_DO:
        raise ValueError(f'{config.KHO_BACKEND_ENV} phải là local hoặc drive, nhận {v!r}')
    return v or ('drive' if config.BAN_PHAT_HANH and not config.GOI_CHE_DO_MAY else 'local')


def nguon_che_do():
    """Chế độ kho của máy này đặt ở đâu: 'bien' (biến môi trường KHO_BACKEND), 'cau_hinh' (data/cau_hinh.json["kho"]) hay 'mac_dinh'
    (không đặt → local, bản đóng gói → drive, gói chế độ máy → local) — trang Quản trị kho hiện cho quản trị biết phải đổi ở đâu."""
    return _che_do_nguon()[1]


def ten_may():
    return os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node() or 'may'


_EMAIL_THEO_TOKEN = {}     # (vai, mốc file token) → Gmail của token: kết nối thứ hai trở đi trong tiến trình khỏi hỏi about


def mo_kho(vai='nguoi', viec=None):
    """Kho trên Drive thật bằng token của vai ('nguoi' = Gmail đang đăng nhập máy này, 'kho' = máy quản trị). Trong một tiến trình
    (29/10/2026): Gmail của token hỏi Drive (about) một lần, nhớ theo mốc file token (đăng nhập lại → file đổi → hỏi lại); mọi Kho
    cùng gốc + Gmail dùng chung bộ nhớ ID thư mục (kho.so_nho_chung) — bốn kết nối của giao diện, các luồng Bước 4 khỏi dò lạnh."""
    from kho import xac_thuc
    from kho.drive_rest import DriveRest
    from kho.kho import Kho, NguoiLam, so_nho_chung
    from kho.loi import KhoLoi
    goc = config.kho_goc_id()
    if not goc:
        raise KhoLoi('Chưa có ID thư mục gốc GTDD trên Drive (config.KHO_GOC_ID_MAC_DINH hoặc biến GTDD_KHO_GOC_ID)')
    moc = (vai, xac_thuc.moc_token(vai))
    dr = DriveRest(xac_thuc.phien_http(vai))
    email = _EMAIL_THEO_TOKEN.get(moc)
    if email is None:
        email = dr.about(fields='user(emailAddress)')['user']['emailAddress']
        if (vai, xac_thuc.moc_token(vai)) == moc:      # file token không đổi giữa lúc đọc và lúc hỏi: email đúng của token đó
            _EMAIL_THEO_TOKEN[moc] = email
    return Kho(dr, goc, config.kho_email(), NguoiLam(may=ten_may(), email=email, viec=viec), so_nho=so_nho_chung(goc, email))


def tren_kho():
    """Script bước đang chạy trong bộ chạy kho (chay_tren_kho.py đặt GTDD_KHO_VIEC) → bảng cộng tác đọc/ghi thẳng trên Google Sheets."""
    return bool(os.environ.get(VIEC_ENV))


def mo_kho_bang(vai=None, viec=None):
    """(Kho, Bang) chung một phiên đăng nhập — cho script bước trong bộ chạy (mặc định job và token bộ chạy đặt) và giao diện."""
    from kho.bang import mo_bang
    k = mo_kho(vai or os.environ.get(VAI_ENV) or 'nguoi', viec or os.environ.get(VIEC_ENV))
    return k, mo_bang(k)
