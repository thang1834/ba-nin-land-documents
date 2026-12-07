# VBDLIS Điền Nhanh — bộ công cụ nhập hồ sơ VBDLIS

Bộ công cụ nhập hồ sơ lên hệ thống VBDLIS (`bgi.mplis.gov.vn`) bằng Chrome
extension tự động điền/bấm trên giao diện web, kèm skill Claude chuẩn bị dữ
liệu từ TBXN + đơn đăng ký đã ký số.

> **Không phải backend/API.** Extension không gọi API nào của VBDLIS, không
> đọc cookie/token — chỉ thao tác DOM như người dùng, trong đúng tab Chrome
> đã đăng nhập tài khoản chuyên viên/lãnh đạo UBND xã. Vì vậy nó **chạy trên
> máy thợ (máy quản trị), không chạy trên máy chủ trung tâm**. Máy chủ chỉ
> làm nguồn dữ liệu (Giai đoạn A) và nơi theo dõi tiến độ (Giai đoạn B).
> Xem kế hoạch đầy đủ: `~/workspace/your_files/ke-hoach-tich-hop-vbdlis-a-b-c.md`
> (bản trong repo: mục tiêu “Tích hợp tool VBDLIS vào hệ thống Bá Nin cho
> nhiều địa bàn”, goal_36b2377745f3).

## Trong thư mục này

| Mục | Dùng để |
|---|---|
| `extension/` | Chrome extension Manifest V3 “VBDLIS Điền Nhanh” (bản Cẩm Lý 1.0.0, panel `CL-1.0.0`) |
| `skill/du-lieu-tool-cam-ly/` | Skill cho Claude: xử lý TBXN + đơn đăng ký đã ký thành data nạp tool |
| `mau/mau-du-lieu-cam-ly.xlsx` | File Excel mẫu đúng cột tool đọc (**dòng mẫu xóa trước khi nạp**; số CCCD trong file là số mẫu) |
| `DOC-TRUOC.md` | Hướng dẫn riêng xã Cẩm Lý (cài đặt, quy trình mỗi đợt, mục cần kiểm lại lần chạy đầu) |
| `CHANGELOG.md` | Lịch sử version của extension + skill |

## Cài extension (máy thợ)

1. Giải nén release ra một thư mục cố định (đừng để trong thư mục Tải xuống rồi xóa).
2. Mở Chrome, vào `chrome://extensions`, bật **Chế độ dành cho nhà phát triển**.
3. Bấm **Tải tiện ích đã giải nén**, chọn thư mục `extension/`.
4. Mở VBDLIS và bấm **Alt+W** để hiện bảng điền.
5. Trong bảng, chọn **Vai trò** (Chuyên viên / Lãnh đạo), rồi nhập tài khoản
   chuyển tiếp chuyên viên và lãnh đạo trong cài đặt. Tài khoản nằm trong
   file `extension/cau-hinh.local.json` trên máy — **file này không lên git**
   (xem `.gitignore` ở gốc repo).

Chi tiết luồng tự động (🤖 Tự động hết, vai trò Lãnh đạo, tab “Trường”,
theo dõi tiến độ, thửa trùng…): `extension/HUONG-DAN.md`.

## Chuẩn bị dữ liệu (skill Claude)

1. Trên claude.ai, vào **Cài đặt → Capabilities / Skills**, bấm **Upload
   skill**, chọn file release `du-lieu-tool-cam-ly-<version>.zip` (đóng gói
   từ `skill/`).
2. Nói với Claude, ví dụ: “xử lí data TB đã kí ở D:\…\TB Cam Ly 01-12,
   chia 2 tab”. Claude cần được nối với máy (ứng dụng Claude desktop, thêm
   thư mục) để đọc và ghi file.
3. Kết quả: file `du-lieu-…-Phan-k.xlsx` và các thư mục `TB <số>`
   (TBXN + DDK). Trong bảng tool: **Dữ liệu → Mở file…**, chọn file Excel
   của phần đó, bật **🤖 Tự động**. Mỗi tab VBDLIS chạy một phần.

Đường chính sau này (kế hoạch Giai đoạn A): hệ thống Bá Nin xuất trực tiếp
file CSV/XLSX nạp cho extension từ dữ liệu hồ sơ trong PostgreSQL; skill
chỉ còn là đường dự phòng cho đợt chưa có trong hệ thống.

## Cấu hình theo xã (hiện tại: chỉ Cẩm Lý)

Bản này hard-code xã Cẩm Lý (mã ĐVHC `07519`, ô Phường/Xã `7519`, số biên
nhận `KH2959.07519.<tờ>.<thửa>` của thửa đầu, quy trình
`BNI_XA_KH2959_DK_KCG`, điều kiện `3`, nguồn gốc NN `3` / đất ở `2`,
thời hạn NN năm `2076` / đất ở Lâu dài). Giai đoạn C của kế hoạch sẽ tách
các giá trị này thành cấu hình theo địa bàn để cùng một bản extension chạy
được nhiều xã/phường — **chưa làm trong PR này**; PR này chỉ đưa nguyên
vẹn bộ đang chạy vào repo.

## Dữ liệu thật không lên git

- Không commit file dữ liệu đợt làm việc (`du-lieu*.json/xlsx/csv`,
  thư mục `TB */`, thư mục `extension/data/` ngoài `.gitkeep`),
  file `cau-hinh.local.json`, hay bất kỳ file nào chứa tên/CCCD/địa chỉ
  người dân. CI (`.github/workflows/vbdlis.yml`) quét diff để chặn.
- File sao lưu tiến độ của extension (`tien-do-vbdlis-….json`) vốn đã
  được lọc (chỉ số TB, giờ, trạng thái — không tên, không số giấy tờ);
  giữ nguyên quy tắc đó khi làm đồng bộ tiến độ lên server (Giai đoạn B).

## Release

- Version duy nhất: `extension/manifest.json` (`version`) và
  `extension/panel.js` (`PANEL_VERSION`) tăng cùng nhau; ghi vào
  `CHANGELOG.md`.
- Tag `vbdlis-v<version>` → GitHub Release đính kèm
  `vbdlis-dien-nhanh-<version>.zip` + `.sha256` (đóng gói từ `extension/`)
  và skill zip khi skill đổi. Release chỉ có code + mẫu trống, không có
  dữ liệu đợt làm việc.
