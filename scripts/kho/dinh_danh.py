"""
Định danh file trong kho: đường dẫn logic (tương đối thư mục gốc GTDD, như dưới data/) được dò từng cấp từ gốc; ở mỗi cấp, file
con nhận ra bằng thuộc tính công khai `properties` thay vì tên, vì Drive cho trùng tên trong một thư mục, tên có thể bị đổi trên web
và bảng logic 'ra_soat.xlsx' là Google Sheet tên 'ra_soat'.

  gp  32 hex đầu sha256(tên logic của chính file, NFC) — chỉ băm tên cuối chứ không băm cả đường dẫn, nên di chuyển cả thư mục
      (ghi đè → _cu_<ts>/) không phải sửa thuộc tính của hàng nghìn file con; properties tối đa 124 byte/khóa+giá trị
  gk  kiểu: thu_muc | nhi_phan | sheet
  gd  mã phiên (nếu file thuộc dot/<mã>/)
  gm, gj, gt  máy / job / thời điểm ghi cuối (bổ sung cho lịch sử Drive, vốn đã ghi email người làm)
"""

import hashlib
import posixpath
import re
import unicodedata

THU_MUC, NHI_PHAN, SHEET = 'thu_muc', 'nhi_phan', 'sheet'
MIME_THU_MUC = 'application/vnd.google-apps.folder'
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MIME_NGUON_BANG = {'.xlsx': MIME_XLSX, '.xlsm': 'application/vnd.ms-excel.sheet.macroEnabled.12', '.xls': 'application/vnd.ms-excel',
                   '.ods': 'application/vnd.oasis.opendocument.spreadsheet', '.csv': 'text/csv'}   # file gốc Drive chuyển được thành Sheet
TOI_DA_THUOC_TINH = 124                       # byte UTF-8 cho khóa + giá trị của một property (giới hạn Drive)
_KY_TU_CAM = re.compile(r'[<>:"|?*\x00-\x1f]')   # Windows không cho trong tên file (đường dẫn logic còn được tạo lại trên máy)


def chuan_duong_dan(p):
    """'bac_ninh\\viet_yen/dot/Bích Động/' → 'bac_ninh/viet_yen/dot/Bích Động' (NFC, '/', không '/' đầu/cuối).
    Từ chối rỗng, '.', '..' và ký tự Windows không nhận."""
    s = unicodedata.normalize('NFC', str(p)).replace('\\', '/')
    phan = [x.strip() for x in s.split('/') if x.strip()]
    if not phan:
        raise ValueError('Đường dẫn kho rỗng')
    for x in phan:
        if x in ('.', '..'):
            raise ValueError(f'Đường dẫn kho không được chứa "{x}": {p!r}')
        if _KY_TU_CAM.search(x):
            raise ValueError(f'Đường dẫn kho có ký tự Windows không nhận (<>:"|?*): {p!r}')
    return '/'.join(phan)


def khoa_so_sanh(p):
    """Khóa so trùng (NTFS không phân biệt hoa/thường): hai đường dẫn cùng khóa không được cùng tồn tại trong kho."""
    return chuan_duong_dan(p).casefold()


def cha(p):
    """Đường dẫn thư mục cha ('' nếu nằm ngay dưới gốc)."""
    return posixpath.dirname(chuan_duong_dan(p))


def ten(p):
    return posixpath.basename(chuan_duong_dan(p))


def ma_gp(p):
    """Khóa nhận ra file trong thư mục cha: băm tên logic cuối của p."""
    return hashlib.sha256(ten(p).encode('utf-8')).hexdigest()[:32]


def kieu_tu_mime(mime):
    return THU_MUC if mime == MIME_THU_MUC else SHEET if mime == MIME_SHEET else NHI_PHAN


def ten_tren_drive(p, kieu):
    """Tên hiển thị trên Drive: bảng logic 'ra_soat.xlsx' là Google Sheet tên 'ra_soat'; mọi thứ khác giữ nguyên tên."""
    t = ten(p)
    if kieu == SHEET and t.lower().endswith('.xlsx'):
        return t[:-5]
    return t


def cat_byte(s, toi_da):
    """Cắt chuỗi cho vừa toi_da byte UTF-8, không cắt đôi một ký tự."""
    b = str(s).encode('utf-8')
    if len(b) <= toi_da:
        return str(s)
    return b[:max(toi_da, 0)].decode('utf-8', 'ignore')


def thuoc_tinh(p, kieu, ma_phien=None, may=None, viec=None, luc=None):
    """properties gắn lên file khi tạo/ghi; mỗi cặp khóa+giá trị cắt cho vừa 124 byte."""
    if kieu not in (THU_MUC, NHI_PHAN, SHEET):
        raise ValueError(f'Kiểu file kho không hợp lệ: {kieu!r}')
    d = {'gp': ma_gp(p), 'gk': kieu, 'gd': ma_phien, 'gm': may, 'gj': viec, 'gt': luc}
    return {k: cat_byte(v, TOI_DA_THUOC_TINH - len(k)) for k, v in d.items() if v not in (None, '')}


def thoat_truy_van(s):
    """Giá trị đặt trong '...' của truy vấn Drive (q=): thoát \\ và '."""
    return str(s).replace('\\', '\\\\').replace("'", "\\'")


def truy_van_theo_gp(cha_id, p):
    """q tìm file có đường dẫn logic p ngay dưới thư mục cha_id (chưa vào thùng rác)."""
    return (f"'{thoat_truy_van(cha_id)}' in parents and properties has {{ key='gp' and value='{ma_gp(p)}' }} "
            'and trashed = false')


def chon_ban_chinh(files):
    """Nhiều file cùng đường dẫn logic (máy khác tạo đua): bản tạo sớm nhất thắng, trùng giờ thì ID nhỏ hơn.
    → (bản chính, [các bản thừa]) — bản thừa chỉ báo cáo, không tự xóa. files rỗng → (None, [])."""
    xep = sorted(files, key=lambda f: (f.get('createdTime') or '', f.get('id') or ''))
    return (xep[0], xep[1:]) if xep else (None, [])
