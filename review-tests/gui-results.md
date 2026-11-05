# Kiểm thử GUI SmartDoc Scanner — 06/11/2026

Bản đã thực sự mở và thao tác: `/Applications/SmartDocScanner.app`, 1.0.0 build8. Dùng duy nhất hồ sơ giả trong lô `TEST-Codex-UI-06-11`; không sửa hoặc tải hồ sơ thật. Bộ nguồn `/tmp/SmartDoc-Codex-UI-5edxqwai`.

| Ca thực thi | Kết quả |
| --- | --- |
| Nhập GCN PDF2trang bằng menu Thêm file quét | PASS: giữ2trang, chuyển sang chờGT |
| Tự đọc tên bìa giả AB123456 | Gợi ý B123456, không tự chấp nhận; chưa đạt đọc đúng mẫu này |
| Xuất khi tên chưa xác nhận | PASS: chặn, báo1hồ sơ chờ xác nhận |
| Sửa tên giả và Xác nhận | PASS: lưuAB123456 |
| Nhập GT PDF4trang | PASS: cùng hồ sơ/mã, tổng6trang |
| Xem GT | PASS: đủ nhãnGT REVIEW PAGE1..4 |
| Xuất lô | PASS:2PDF vàZIP |
| Kiểm độc lập file xuất bằng PDFKit | PASS:GCN2trang,GT4trang; A4; nhãn đúng thứ tự |
| ZIP kiểm CRC và danh sách | PASS:2entry đúngGCN/GT |
| App mở lại ZIP vừa xuất | PASS kiểm cấu trúc:1hồ sơ/GCN2/GT4,1đạt/0cảnh báo/0lỗi |
| Nút quét iPhone của app | CHƯA ĐẠT: menu chỉ có placeholder disabled |
| Menu quét của Finder trên cùng máy | Scan Documents ENABLED; chưa kích hoạt camera |

Google Drive: tạo folder TEST-SmartDoc-Codex-2026-11-06 bên trong folder người dùng chỉ định. [Mở thư mục thử](https://drive.google.com/drive/folders/1JUdyJr6w1hn6E1eu00xjJolJhvR0vUJQ). Tải PDF GCN giả14KB bằng Chrome: **1 upload complete**; mở preview trênDrive đủ2trang, đúng nhãn SYNTHETIC và PAGE1/2. Không tải vào thư mục ngày làm việc. **Đây là kiểm quyền ghi bằng trình duyệt; OAuth và upload trực tiếp từ app chưa được nghiệm thu.**

Lỗi tìm thêm khi review Drive có ca tái hiện: R19/R20/R21 tại CODEX_REVIEW.md. Build8 có trước các bản sửa này, nên kết quả GUI không chứng nhận bản cài mới sau sửa.

## Kiểm lại bản cài 1.0.2 build 14

Đã thực thi trên `/Applications/SmartDocScanner.app` sau khi Claude bàn giao. Binary trùng portable 1.0.2 build 14; chữ ký verify PASS; 10 kiểm tra artifact PASS. Log `/tmp/scan-ai-codex-release-1.0.2-build14-check.log`. Gatekeeper trên máy khác vẫn cần Developer ID/notarize.

- Lô trống: Drive disabled; Xuất lô báo chưa có hồ sơ — PASS.
- Lô mẫu từ build 8 còn nguyên 1 hồ sơ, 6 trang, tên đã xác nhận — PASS.
- Lô cũ chưa có revision xuất: Drive buộc Xuất lô trước — PASS.
- Đổi tên lô mẫu thành TEST-Codex-M6-06-11, xuất 2 PDF mới — PASS.
- Drive chưa cấu hình: báo thiếu Google Client ID — PASS.
- Đổi tiếp tên thành TEST-Codex-M6-EDIT-06-11, bấm Drive: chặn vì lô đã thay đổi sau lần xuất — PASS.
- Nút quét đã mở hộp thoại Scan Documents trên iPhone. Đã Hủy; chưa chụp hoặc nhận ảnh thật. Không còn placeholder disabled. Chưa nghiệm thu phím Option qua automation vì click có modifier vẫn khởi động lượt quét.
- Đã xuất lại TEST-Codex-M6-EDIT-06-11, để lô mẫu kết thúc hợp lệ. PDFKit kiểm GCN 2 / GT 4 trang, đúng thứ tự và A4 — PASS.

Google Cloud: chưa có project SmartDoc trong kết quả tìm. Đã chuẩn bị form New Project tên SmartDoc Scanner, ID gợi ý smartdoc-scanner-513820. **Chưa bấm Create**, chưa tạo client/token hoặc cấp quyền. Form bắt buộc chọn tài khoản thanh toán và không có lựa chọn No Billing; đã hỏi user tự hoàn tất bước này hoặc cung cấp cấu hình có sẵn. Không đụng project khác. Upload từ app vẫn chưa được nghiệm thu.
