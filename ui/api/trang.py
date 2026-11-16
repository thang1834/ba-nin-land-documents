"""Danh sách trang của giao diện — máy chủ dựng (SPA chỉ vẽ), đúng thứ tự, nhóm, biểu tượng như ui/app.py (01-vo-ung-dung.md mục 1).

`ma` = url cũ của Streamlit (tên file trang bỏ số đầu; trang mặc định 'luong_excel' ở '/'), cũng là tên module router của trang trong
api/routers/ (module tên `<ma>.py` hoặc `<ma>_<phần>.py`) — bản một trang / bản phát hành không import router của trang không có
trong bản (ReleaseGating, 02 D.37). `duong_dan` = đường dẫn của SPA (giữ url cũ, 02 D.91).
`can_dia_ban` / `can_kho`: ba cổng của vỏ (01 mục 1.3) — Hỏi đáp miễn cả hai, Đổi tên theo mã GCN miễn cổng địa bàn.
"""

import config

TRANG = (
    {'ma': 'tien_do', 'tieu_de': 'Tiến độ', 'nhom': 'Tổng quan', 'bieu_tuong': 'monitoring'},
    {'ma': 'luong_excel', 'tieu_de': 'Chạy bước Excel', 'nhom': 'Luồng Excel đất đai', 'bieu_tuong': 'table_chart', 'mac_dinh': True},
    {'ma': 'so_theo_doi', 'tieu_de': 'Sổ theo dõi', 'nhom': 'Luồng Excel đất đai', 'bieu_tuong': 'menu_book'},
    {'ma': 'ban_do', 'tieu_de': 'Bản đồ', 'nhom': 'Luồng Excel đất đai', 'bieu_tuong': 'map'},
    {'ma': 'nhap_don', 'tieu_de': 'Nhập đơn đăng ký', 'nhom': 'Luồng hồ sơ quét (OCR)', 'bieu_tuong': 'edit_document'},
    {'ma': 'tiep_nhan', 'tieu_de': 'Tiếp nhận hồ sơ', 'nhom': 'Luồng hồ sơ quét (OCR)', 'bieu_tuong': 'photo_camera'},
    {'ma': 'doi_ten_gcn', 'tieu_de': 'Đổi tên theo mã GCN', 'nhom': 'Luồng hồ sơ quét (OCR)', 'bieu_tuong': 'drive_file_rename_outline',
     'can_dia_ban': False},
    {'ma': 'luong_ocr', 'tieu_de': 'Chạy bước OCR', 'nhom': 'Luồng hồ sơ quét (OCR)', 'bieu_tuong': 'document_scanner'},
    {'ma': 'ra_soat_ocr', 'tieu_de': 'Rà soát OCR', 'nhom': 'Luồng hồ sơ quét (OCR)', 'bieu_tuong': 'fact_check'},
    # Trang Quản trị địa bàn (11/11/2026 "Địa bàn làm việc"; 12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user
    # không bao giờ gửi kèm"): thêm địa bàn, danh sách thôn, mã xã, danh sách đã làm… — router riêng api/routers/quan_tri_dia_ban.py
    # (/api/quan-tri-dia-ban/…), không có ở bản phát hành / bản một trang. Chọn địa bàn / thôn đang làm (mọi bản) ở ô Địa bàn đầu
    # trang, tuyến /api/dia-ban/…, /api/thon/… của ngu_canh. Miễn cổng địa bàn: máy mới chưa có địa bàn nào phải vào được để tạo.
    # 13/11/2026 (người dùng: "phần quản trị … đổi thành /quan_tri, tích hợp cả phần quản trị kho vào đây"): MỘT trang Quản trị — giao diện
    # quản trị riêng, thanh bên của nó có các mục địa bàn (tỉnh, xã, thôn, tờ bản đồ) và nhóm Kho Drive (chế độ kho — trước đó là trang
    # Quản trị kho riêng). Mã trang `quan_tri` là tiền tố của các module router quan_tri_dia_ban.py, quan_tri_kho.py, quan_tri_ban_do.py
    # (mục Bộ bản đồ — bộ, .dgn, đọc bản đồ; đến 13/11/2026 là tab Quản lý bản đồ của trang Bản đồ) và quan_tri_dong_goi.py (mục Đóng
    # gói, 14/11/2026) nên cả bốn theo trang (module_duoc_gan).
    {'ma': 'quan_tri', 'tieu_de': 'Quản trị', 'nhom': 'Quản trị', 'bieu_tuong': 'admin_panel_settings', 'can_dia_ban': False},
    {'ma': 'huong_dan', 'tieu_de': 'Hỏi đáp', 'nhom': 'Tài liệu', 'bieu_tuong': 'help', 'can_dia_ban': False, 'can_kho': False},
)
MA_TRANG = tuple(t['ma'] for t in TRANG)
TRANG_QUAN_TRI = ('quan_tri',)        # chỉ quản trị viên dùng
# Bản đóng gói (16/11/2026, người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần
# admin"): có trang Quản trị và router của nó, nhưng thanh bên KHÔNG liệt kê — giao diện tự thêm khi Gmail đăng nhập app là quản trị
# viên máy chủ trung tâm (ui/web/src/api/quan-tri-trung-tam.ts), tuyến quản trị kiểm lại ở api/quyen_quan_tri.py. Mục Đóng gói cần mã
# nguồn + Nuitka nên không có ở gói (router quan_tri_dong_goi không import, file không vào gói).
MODULE_CHI_MA_NGUON = ('quan_tri_dong_goi',)


def _day_du(t, mac_dinh=None):
    mac_dinh = t.get('mac_dinh', False) if mac_dinh is None else mac_dinh
    return {'ma': t['ma'], 'tieu_de': t['tieu_de'], 'nhom': t['nhom'], 'bieu_tuong': t['bieu_tuong'],
            'duong_dan': '/' if mac_dinh else f'/{t["ma"]}', 'mac_dinh': mac_dinh,
            'can_dia_ban': t.get('can_dia_ban', True), 'can_kho': t.get('can_kho', True)}


def ma_trong_ban():
    """Mã các trang có trong bản đang chạy (theo cờ bản lúc import config — không đổi lúc chạy): bản chỉ Rà soát / chỉ Đổi tên một trang;
    bản --khong-ocr cũ (11/2026) bỏ trang Đổi tên theo mã GCN. Gói mặc định (không kèm OCR, 16/11/2026) vẫn có trang Đổi tên — chỉ làm ở
    máy chủ trung tâm — và có trang Quản trị (thanh bên không liệt kê, xem ds_trang)."""
    if config.CHI_DOI_TEN:                       # xét sau nên thắng, như ui/app.py:209
        return ('doi_ten_gcn',)
    if config.CHI_RA_SOAT:
        return ('ra_soat_ocr',)
    return tuple(m for m in MA_TRANG if not (m == 'doi_ten_gcn' and config.KHONG_OCR and not config.KHONG_KEM_OCR))


def ds_trang(tren_kho):
    """Trang hiện ở thanh bên: theo bản (tren_kho giữ cho người gọi cũ — nhóm Kho Drive của trang Quản trị do giao diện ẩn / hiện theo
    che_do_kho của /khoi-dong)."""
    co = [m for m in ma_trong_ban() if not (m in TRANG_QUAN_TRI and config.BAN_PHAT_HANH)]
    if len(co) == 1:
        return [_day_du(next(t for t in TRANG if t['ma'] == co[0]), mac_dinh=True)]
    return [_day_du(t) for t in TRANG if t['ma'] in co]


def module_duoc_gan(ten):
    """Module router `ten` có được import trong bản này: module của trang (tên = mã trang, hoặc mã trang + '_…') chỉ khi trang có trong
    bản; module dùng chung (he_thong, ngu_canh, viec, kho…) luôn có."""
    if ten in MODULE_CHI_MA_NGUON and config.BAN_PHAT_HANH:
        return False
    co = ma_trong_ban()
    for m in sorted(MA_TRANG, key=len, reverse=True):
        if ten == m or ten.startswith(m + '_'):
            return m in co
    return True
