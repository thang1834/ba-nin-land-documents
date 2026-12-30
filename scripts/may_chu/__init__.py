"""
Mã dùng chung cho hồ sơ / đơn chụp bằng điện thoại (từ 09/11/2026). Máy chủ tiếp nhận 8510 chạy trên máy tính (trang web điện thoại,
ghép PIN, HTTPS tự ký — ung_dung.py, thiet_bi.py, tls.py, scripts/may_chu_tiep_nhan.py) đã bỏ 16/11/2026: điện thoại Bá Nin Quét gửi
qua máy chủ trung tâm (trung_tam/tiep_nhan.py, trung_tam/routers/tripod.py), máy chủ đó nạp các mô-đun dưới đây.

- anh.py: chuẩn hóa ảnh (xoay EXIF, thu nhỏ, chấm chất lượng); nan.py: nắn 4 góc; paper_cut.py: cắt trang theo tờ giấy (tắt mặc định).
- kho_tam.py: hồ sơ theo ngày (ho_so.json + ảnh trang) — vùng chờ; batch_check.py: kiểm lô trước khi chuyển; chuyen.py: ghép PDF, kiểm trùng
  mã (kiem_trung — cả trang Nhập đơn dùng); lam_ro.py: làm rõ màu khi ghép PDF (tắt mặc định); don_vung_cho.py: dọn ảnh ngày cũ.
- code_suggestion.py: đọc mã GCN từ bìa bằng RapidOCR (cả scripts/doi_ten_gcn.py dùng).
- don.py + cccd.py: phiên đơn ảnh CCCD + chữ ký của trang Nhập đơn (data/_he_thong/tiep_nhan/_don/), cắt + nắn thẻ, đọc mã QR / chữ in.
- tripod.py: điện thoại tripod + kênh lệnh long-poll (trong bộ nhớ); mang.py: PNG mã QR.
"""
