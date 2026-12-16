# Changelog — VBDLIS Điền Nhanh

## 1.1.0 — 2026-12-15 (Giai đoạn 3: cấu hình theo địa bàn, issue #1080)

- Bỏ hard-code Cẩm Lý (`XA_DEF`, `isNP()` luôn true): panel đọc cấu hình
  địa bàn từ `extension/cau-hinh-dia-ban.js` (cùng lược đồ máy chủ
  `trung_tam/vbdlis_cau_hinh.py`), chọn Xã/Phường ở đầu bảng; mặc định vẫn
  Cẩm Lý như bản 1.0.0, thêm sẵn Phường Việt Yên. Tên extension bỏ
  “– Cẩm Lý”, đầu bảng hiện tên địa bàn đang chọn.
- Ghi đè/thêm địa bàn offline qua khóa `"diaBan"` trong
  `cau-hinh.local.json` hoặc khóa lưu trữ `tbCauHinhDiaBan` (khóa theo
  `ma_dvhc`). Số biên nhận chế độ thửa đầu dựng theo mẫu cấu hình; chế độ
  nối mọi thửa giữ nguyên số trong dữ liệu (dạng nối chưa xác minh).
- Test: `node --test tools/vbdlis-dien-nhanh/tests/cau-hinh-dia-ban.test.js`
  (9 test, gồm đối chiếu mặc định với mẫu gieo sẵn phía máy chủ).
- Chưa gồm: gọi API máy chủ lấy cấu hình/đồng bộ tiến độ, tách mẫu tab
  “Trường” theo địa bàn, chạy thử VBDLIS thật — gate ở issue #1080.

## 1.0.0 — 2026-11-30 (bản Cẩm Lý, đưa vào repo 2026-12-07)

- Extension Manifest V3 “VBDLIS Điền Nhanh – Cẩm Lý”, panel `CL-1.0.0`:
  điền/bấm tự động trên VBDLIS (Tiếp nhận → Nhập đơn → chuyển lãnh đạo →
  tác vụ 2–3 → Trả hồ sơ), vai trò Lãnh đạo ký duyệt/chuyển bước 4,
  tab “Trường” (mẫu ô/nút), theo dõi tiến độ ○/◐/✓/⏸, soát loạt.
- Skill `du-lieu-tool-cam-ly`: đọc TBXN + đơn đăng ký đã ký số thành
  Excel 19 cột nạp tool (`json2xlsx.py`, `mrz.py`).
- Hard-code xã Cẩm Lý: mã ĐVHC `07519`, Phường/Xã `7519`, số biên nhận
  `KH2959.07519.<tờ>.<thửa>` (thửa đầu), quy trình
  `BNI_XA_KH2959_DK_KCG`.
- PR đưa vào repo (Giai đoạn 0): đưa nguyên vẹn bộ đang chạy, không sửa
  logic; thêm README, CHANGELOG, `.gitignore`, CI quét dữ liệu nhạy cảm.
  File nhị phân (icons PNG, file Excel mẫu) đi kèm sau bằng commit riêng
  qua giao diện web/GitHub (connector push-files chỉ nhận file text UTF-8)
  — xem ghi chú trong PR.
