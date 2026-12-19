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
| `extension/` | Chrome extension Manifest V3 “VBDLIS Điền Nhanh” (bản 1.2.0, panel `CL-1.2.0`, cấu hình + mẫu tab Trường theo địa bàn) |
| `tests/` | Test node cấu hình địa bàn + test python đóng gói (`node --test tools/vbdlis-dien-nhanh/tests/cau-hinh-dia-ban.test.js`, `python3 -m unittest discover -s tools/vbdlis-dien-nhanh/tests -p 'test_*.py'`) |
| `scripts/dong_goi.py` | Kiểm tra an toàn + đóng gói tất định zip kèm version + sha256 (CI và tay dùng chung) |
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

## Cấu hình theo địa bàn (Giai đoạn 3, bản 1.1.0)

Extension không còn hard-code Cẩm Lý: bộ giá trị tự điền (ô Phường/Xã, quy
trình, điều kiện, nguồn gốc, thời hạn, kiểu chủ, MĐSD đất ở, mẫu/chế độ số
biên nhận) lấy từ **cấu hình địa bàn** chọn ở đầu bảng. Mặc định có sẵn
**Xã Cẩm Lý** (`07519`, chọn sẵn như bản 1.0.0) và **Phường Việt Yên**
(`07777`) trong `extension/cau-hinh-dia-ban.js` — cùng lược đồ JSON với máy
chủ (`trung_tam/vbdlis_cau_hinh.py`, cột `dia_ban.cau_hinh_vbdlis`, đọc qua
`GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`).

Ghi đè/thêm địa bàn trên máy thợ (offline, không lên git): khóa `"diaBan"`
trong `extension/cau-hinh.local.json`, hoặc khóa lưu trữ
`tbCauHinhDiaBan` — một mảng cấu hình cùng lược đồ, khóa theo `ma_dvhc`
(trùng mã thì thay, mã mới thì thêm; mục sai bị bỏ qua). Tài khoản chuyên
viên/lãnh đạo vẫn chỉ nằm trong `cau-hinh.local.json` trên máy.

Mẫu tab “Trường” cũng tách theo địa bàn (bản 1.2.0): kho mẫu bọc theo
`ma_dvhc`, xuất/nạp cấu hình kèm mã địa bàn — nạp file của xã khác bị chặn,
không đè mẫu xã đang chọn (file cũ không ghi mã vẫn nạp như trước).

Chưa làm/gate (issue #1080, chờ Walter trả lời): extension tự gọi API máy
chủ lấy cấu hình (cần chốt cách xác thực máy thợ), dạng nối số biên nhận
mọi thửa của Việt Yên (hiện giữ nguyên số trong dữ liệu), chạy thử trên
VBDLIS thật với 2 địa bàn, đồng bộ tiến độ lên máy chủ (Giai đoạn 4). Đóng gói/release
(Giai đoạn 5) đã có trong CI, chờ đẩy tag đầu tiên sau khi gộp.

## Dữ liệu thật không lên git

- Không commit file dữ liệu đợt làm việc (`du-lieu*.json/xlsx/csv`,
  thư mục `TB */`, thư mục `extension/data/` ngoài `.gitkeep`),
  file `cau-hinh.local.json`, hay bất kỳ file nào chứa tên/CCCD/địa chỉ
  người dân. CI (`.github/workflows/vbdlis.yml`) chạy `scripts/dong_goi.py` quét toàn bộ
  thư mục này để chặn (kể cả chuỗi giống CCCD 12 số / số biên nhận cụ thể
  trong file text, trừ số mẫu đã khai; file nhị phân mẫu `.xlsx`/PNG không
  quét nội dung).
- File sao lưu tiến độ của extension (`tien-do-vbdlis-….json`) vốn đã
  được lọc (chỉ số TB, giờ, trạng thái — không tên, không số giấy tờ);
  giữ nguyên quy tắc đó khi làm đồng bộ tiến độ lên server (Giai đoạn B).

## Release

- Version duy nhất: `extension/manifest.json` (`version`) và
  `extension/panel.js` (`PANEL_VERSION`) tăng cùng nhau; ghi vào
  `CHANGELOG.md`.
- Tag `vbdlis-v<version>` (phải khớp version manifest, lệch là CI chặn) →
  GitHub Release đính kèm `vbdlis-dien-nhanh-<version>.zip` +
  `du-lieu-tool-cam-ly-<version>.zip`, mỗi zip kèm `.sha256`. Zip tất định
  (cùng mã nguồn cho cùng sha256), `manifest.json` ở gốc zip extension.
  Release chỉ có code + mẫu trống, không có dữ liệu đợt làm việc.
- Đóng gói tay/kiểm tra trước khi đẩy tag:
  `python3 tools/vbdlis-dien-nhanh/scripts/dong_goi.py --kiem-tra` và
  `python3 tools/vbdlis-dien-nhanh/scripts/dong_goi.py --ra <thư-mục> --tag vbdlis-v<version>`.
