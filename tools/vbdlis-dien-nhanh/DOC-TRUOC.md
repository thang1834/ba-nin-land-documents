# Bộ công cụ nhập hồ sơ VBDLIS – Xã Cẩm Lý

## Trong bộ này
| Mục | Dùng để |
|---|---|
| `vbdlis-dien-nhanh-cam-ly-1.0.0/` | Tiện ích Chrome tự điền hồ sơ trên VBDLIS (bgi.mplis.gov.vn) |
| `du-lieu-tool-cam-ly.zip` | Skill cho Claude: xử lý TBXN + đơn đăng ký đã ký thành data nạp tool |
| `skill/du-lieu-tool-cam-ly/` | Nội dung skill (giống file zip, để xem) |
| `mau-du-lieu-cam-ly.xlsx` | File Excel mẫu đúng cột tool đọc (dòng mẫu xóa trước khi nạp) |

## 1. Cài tiện ích
1. Giải nén bộ này ra một thư mục cố định (đừng để trong thư mục Tải xuống rồi xóa).
2. Mở Chrome, vào `chrome://extensions`, bật **Chế độ dành cho nhà phát triển** (góc trên phải).
3. Bấm **Tải tiện ích đã giải nén**, rồi chọn thư mục `vbdlis-dien-nhanh-cam-ly-1.0.0`.
4. Mở VBDLIS và bấm **Alt+W** (hoặc biểu tượng tiện ích) để hiện bảng điền.
5. Trong bảng, chọn **Vai trò** (Chuyên viên / Lãnh đạo), rồi nhập tài khoản chuyển tiếp chuyên viên và lãnh đạo trong cài đặt.

## 2. Cài skill cho Claude
1. Trên claude.ai, vào **Cài đặt → Capabilities / Skills**, bấm **Upload skill**, rồi chọn `du-lieu-tool-cam-ly.zip`.
2. Sau đó nói với Claude, ví dụ: “xử lí data TB đã kí ở D:\...\TB Cam Ly 01-12, chia 2 tab”. Claude cần được nối với máy (ứng dụng Claude desktop, thêm thư mục) để đọc và ghi file.

## 3. Mỗi đợt làm
1. Ký số TBXN và đơn đăng ký, để vào thư mục trên máy.
2. Nhờ Claude xử lý (skill ở trên). Kết quả là file `du-lieu-…-Phan-k.xlsx` và các thư mục `TB <số>` (TBXN + DDK).
3. Trong bảng tool, chọn **Dữ liệu → Mở file…**, chọn file Excel của phần đó.
4. Bật **🤖 Tự động**. Mỗi tab VBDLIS chạy một phần.

## 4. Cần kiểm lại ở lần chạy đầu
- Ô **Phường/Xã** phải tự chọn đúng “xã Cẩm Lý”. Tool chọn theo mã 7519. Nếu VBDLIS dùng mã khác thì báo lại để sửa.
- Quy trình, Điều kiện cấp giấy, Nguồn gốc, Thời hạn đất NN (năm 2076) đang lấy theo xã Nghĩa Phương. Nếu Cẩm Lý khác thì báo lại.
- Tool tự **tạm hoãn** các TB có thửa biến động (đã có GCN) hoặc thửa “đã tồn tại trong lịch sử”, rồi làm TB khác. Xem lý do trong **☰ Tiến độ**.
- `HUONG-DAN.md` trong thư mục tiện ích là hướng dẫn chung của bộ máy tool (viết từ bản Việt Yên / Nghĩa Phương). Các nút trên bảng dùng giống hệt.
