"""
Máy chủ tiếp nhận hồ sơ từ điện thoại trong mạng LAN (09/11/2026).

Điện thoại mở https://<IP máy>:8510 (không cài app; chứng chỉ tự ký — tls.py), ghép nối bằng PIN một lần, chọn thôn, chụp trang GCN / GT; ảnh về máy được
chuẩn hóa (anh.py) và lưu vào vùng chờ data/<địa bàn>/tiep_nhan/<ngày>/<id>/ (kho_tam.py) — KHÔNG ghi thẳng vào ho_so_quet vì Bước 4
đọc cả cây thôn và không bỏ qua thư mục dở. Mã hồ sơ do RapidOCR đọc từ trang GCN đầu (goi_y_ma.py), người quản trị sửa sau trên
trang Tiếp nhận của giao diện; bấm "Chuyển vào thư mục quét và OCR" ở đó mới dựng <Mã>/<Mã> - GCN.pdf, - GT.pdf và đổi tên nguyên
tử sang dau_vao/ho_so_quet/<thôn>/ (chuyen.py), rồi Bước 4 chạy như cũ. Thư mục ngày chính là sổ thu hồ sơ: báo cáo đếm ho_so.json.

Cùng máy chủ (10/11/2026): điện thoại chụp CCCD hai mặt + ký cho đơn đang mở của trang Nhập đơn đăng ký (/api/don…): don.py giữ
phiên đơn theo máy (data/_he_thong/tiep_nhan/_don/), cccd.py cắt + nắn thẻ, đọc mã QR / chữ in (offline), chuẩn hóa chữ ký.

Chế độ tripod (12/11/2026): điện thoại trên giá mở camera ngay trong trang, máy tính bấm Chụp ở trang Tiếp nhận / Nhập đơn — tripod.py
giữ điện thoại tripod + kênh lệnh long-poll (trong bộ nhớ), tls.py sinh chứng chỉ HTTPS tự ký (trình duyệt chỉ cho mở camera qua HTTPS).

Phần web (FastAPI): ung_dung.py, thiet_bi.py (PIN, cookie), mang.py (IP LAN, QR); script chạy: scripts/may_chu_tiep_nhan.py.
Trang điện thoại (tĩnh): data/templates/may_chu/. Chỉ chạy ở chế độ máy (KHO_BACKEND=local).
"""
