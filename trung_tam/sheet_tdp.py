"""Ánh xạ TDP Việt Yên → file sheet trạng thái trên Drive (15/12/2026).

Một nguồn duy nhất cho cả máy chủ (nút "Mở Google Sheets" ở tab Tiến độ đơn, routers/ban_do.py) lẫn
script đồng bộ trên máy quản trị (scripts/dong_bo_trang_thai_don.py D2) — không chép hai bản.
Chỉ 4 TDP đã có file sheet trạng thái riêng; TDP khác (kể cả Đức Liễn đã nhập CSDL nhưng chưa có
file) chưa ánh xạ: nơi gọi phải báo rõ "chưa có file", không đoán sang file TDP khác.
Mỏ Thổ cố ý KHÔNG ánh xạ (Walter chốt 26/12/2026): file Drive TDP Mỏ Thổ là file của anh,
hệ thống không ghi vào đó nữa; dữ liệu hệ thống nằm ở CSDL + file riêng của hệ thống.
"""

DEFAULT_TDP_FILES = {
    'Ngân Xuân': {'drive_id': '1iXdlaLrjHU1CK_aQwtLLWZXFm7dPEC5B', 'ten_file': 'TDP Ngân Xuân'},
    'Minh Đức': {'drive_id': '14fy2EkkWdFXs0xmfQYq733UiSOk3tOww', 'ten_file': 'TDP Minh Đức'},
    'Dục Quang': {'drive_id': '185YdS3swuVwnVXUNt5kG3WaH0Zu53R-f', 'ten_file': 'TDP Dục Quang'},
    'Như Thiết': {'drive_id': '1E7IV45sOH8hAEpmFKC-XL_Kx1_iwrLt2', 'ten_file': 'TDP Như Thiết'},
}


def drive_sheet(tdp, edit_allowed=False):
    """TDP + quyền địa bàn → file sheet hệ thống và action được phép (#1675, Walter chốt 28/12/2026).

    Ma trận quyền: không quyền địa bàn bị chặn ở router (403); quyền `xem` chỉ nhận link `/view`,
    `sua_duoc=False`, không đồng bộ; quyền `sua`/admin nhận link `/edit`, `sua_duoc=True`, được đồng bộ
    hai chiều. Quyền đọc lại từ CSDL ở mỗi yêu cầu nên thu hồi/hạ quyền có hiệu lực ngay ở lượt kế.
    TDP chưa ánh xạ → ten_file/url None (không lỗi), action vẫn theo quyền để UI ẩn/hiện đúng."""
    tdp = (tdp or '').strip()
    entry = DEFAULT_TDP_FILES.get(tdp)
    permission = 'sua' if edit_allowed else 'xem'
    if not entry:
        return {'tdp': tdp, 'ten_file': None, 'url': None, 'quyen': permission, 'sua_duoc': bool(edit_allowed)}
    mode = 'edit' if edit_allowed else 'view'
    return {'tdp': tdp, 'ten_file': entry['ten_file'], 'quyen': permission, 'sua_duoc': bool(edit_allowed),
            'url': f"https://docs.google.com/spreadsheets/d/{entry['drive_id']}/{mode}"}
