"""
Lưu đơn ở trang Nhập đơn đăng ký → tự điền cột "Thông tin chủ" của file phân loại Bước 1 (12/11/2026, người dùng: thửa ở sheet Đất khác,
Đất UBND, NN - Chưa có chủ, Đất ở - Chưa có chủ chưa điền Thông tin chủ thì khi lưu đơn tự động cập nhật).

- Chỉ thửa của đơn nằm ở bốn sheet cần quy chủ (SHEET) mà ô Thông tin chủ còn trống (trống như trang Tiến độ hiểu: '', "Vắng chủ",
  "#N/A"… — tien_do.KHONG_CHU) mới được điền họ tên gõ trên đơn. Ô đã có tên, thửa ở sheet Có chủ, thửa không có trong danh sách: không đụng.
- Ghi qua nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (scripts/quy_chu.py, Cột "Thông tin chủ") rồi xếp ghi nền file phân loại — như
  quy chủ trên trang Bản đồ: thửa giữ nguyên sheet, chạy lại Bước 1 áp lại từ nhật ký, trang Tiến độ / báo cáo ngày đếm "đã quy chủ".
- Bản ghi đơn đã lưu (core/so_don) giữ 'dien_chu' {'ten': họ tên đã điền, 'thua': {Mã tờ-thửa: giá trị ô trước khi điền}}: Lưu thay đổi
  đổi tên theo họ tên mới, thửa bị bỏ khỏi đơn và Xóa đơn trả ô về giá trị trước — chỉ khi ô vẫn đúng tên đơn này đã điền (ô đã được sửa
  ở nơi khác thì giữ nguyên).
Chỉ chế độ máy (như Lưu vào hồ sơ).
"""

import config
import quy_chu as QC                    # scripts/ trong sys.path qua core.paths
from core import ban_do as BD
from core.tien_do import _co_ten

SHEET = ('Đất khác', 'Đất UBND', 'NN - Chưa có chủ', 'Đất ở - Chưa có chủ')
COT = 'Thông tin chủ'


def tinh(gd1, dot, cu, thua, ten):
    """Phần thuần của cap_nhat (không ghi gì) — dùng chung với máy chủ trung tâm (trung_tam/chu_don.py: đơn đã lưu trên máy chủ, ghi vào
    bảng quy_chu_sua thay nhật ký Excel). gd1: danh sách phân loại Bước 1 đã phủ nhật ký (BD.phu_nhat_ky); dot: {TDP: phiên Bước 1 mới
    nhất}; cu: 'dien_chu' của bản ghi đơn (None: đơn mới); thua: [Mã tờ-thửa] của đơn đang lưu ([] khi xóa đơn); ten: họ tên trên đơn.
    → ({'dien_chu': bản mới (None khi không còn ô nào do đơn điền), 'dien': [mã vừa điền / đổi tên], 'tra': [mã trả về giá trị trước]},
    các dòng nhật ký quy chủ cần ghi — cột "Thông tin chủ", Cũ → Mới)."""
    ten = ' '.join(config.nfc(str(ten or '')).split())
    cu = cu or {}
    ten_cu, giu, dien, tra, dong = cu.get('ten') or '', {}, [], [], []

    def ghi(ma, r, tu, den):
        dong.append({'TDP': r.get('TDP', ''), 'Phiên': dot.get(r.get('TDP', ''), ''), 'Sheet': r.get('Sheet nguồn', ''),
                     QC.COT_MA: ma, 'Cột': COT, 'Cũ': tu, 'Mới': den})

    for ma, truoc in (cu.get('thua') or {}).items():       # ô đơn này đã điền
        r = gd1.get(ma)
        if r is None or r.get(COT, '') != ten_cu:          # thửa không còn / ô đã sửa ở nơi khác: không đụng
            continue
        if ten and ma in thua:
            giu[ma] = truoc
            if ten != ten_cu:
                ghi(ma, r, ten_cu, ten)
                dien.append(ma)
        else:
            ghi(ma, r, ten_cu, truoc)
            tra.append(ma)
    for ma in dict.fromkeys(thua):
        r = gd1.get(ma)
        if ten and ma not in giu and r is not None and r.get('Sheet nguồn') in SHEET and not _co_ten(r.get(COT)):
            giu[ma] = r.get(COT, '')
            ghi(ma, r, giu[ma], ten)
            dien.append(ma)
    return {'dien_chu': {'ten': ten, 'thua': giu} if giu else None, 'dien': dien, 'tra': tra}, dong


def cap_nhat(dd, gd1, dot, cu, thua, ten):
    """tinh rồi ghi: nhật ký quy chủ của địa bàn + xếp ghi nền file phân loại. → kết quả của tinh. Không có gì đổi thì không ghi.
    PermissionError khi nhật ký đang mở trong Excel; ValueError khi nhật ký hỏng."""
    kq, dong = tinh(gd1, dot, cu, thua, ten)
    if dong:
        QC.ghi_nhat_ky(dd['BAN_DO_NHAT_KY'], dong)
        for tdp, phien in {(d['TDP'], d['Phiên']) for d in dong if d['Phiên']}:
            QC.xep_ghi(BD.duong_dan_gd1(phien), dd['BAN_DO_NHAT_KY'], tdp)
    return kq
