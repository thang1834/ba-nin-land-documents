# Hướng dẫn sử dụng — Bá Nin Land Documents (bản không chạy OCR)

Bộ công cụ xử lý dữ liệu đất đai và hồ sơ quét: phân loại thửa, sổ theo dõi, in đơn đăng ký, tiếp nhận hồ sơ,
rà soát kết quả OCR và xuất báo cáo theo mẫu. Máy chỉ **hỗ trợ đọc** — mọi giá trị vào báo cáo đều phải qua người rà soát theo ảnh.

**Bản này không chạy OCR**: không có trang *Đổi tên theo mã GCN* và không có *Bước 4 — OCR hồ sơ quét*. Hồ sơ được OCR ở
máy chạy OCR; máy này rà soát kết quả và xuất báo cáo (**Bước 5**).

Bản đang dùng ghi ở file `PHIEN_BAN.txt` cạnh file này. Hướng dẫn chi tiết từng trang, từng bước nằm trong app:
trang **Hỏi đáp** (thanh bên, mục *Tài liệu*) — có ô tìm câu hỏi và mục gập *Hướng dẫn chi tiết*
(phần nói về Bước 4 và trang Đổi tên theo mã GCN là việc của máy chạy OCR).


## 1. Cài đặt (một lần)

1. Cài **LibreOffice** (libreoffice.org) — để tính lại công thức báo cáo và đọc file `.xls`.
   Không cần cài Python.
2. Giải nén file `BaNin_KhongOCR_<ngày>_<mã>.zip` vào ổ `C:\` → được thư mục `C:\BaNin_KhongOCR` (đường dẫn không dấu).
3. Dữ liệu của địa bàn (file Excel đầu vào, bản đồ đã đọc, hồ sơ quét…) nằm trong thư mục `C:\BaNin_KhongOCR\data` của máy này —
   quản trị chép vào khi cài (hoặc hướng dẫn bạn chép). Danh sách thôn, mã xã… đi kèm bản cài, tự có ở lần mở đầu tiên.
4. Bấm đúp `C:\BaNin_KhongOCR\chay_giao_dien.bat`. Menu hiện ra, dùng mũi tên rồi Enter (hoặc bấm phím số):
   - **1 Mở trình duyệt**: app chạy trong cửa sổ đen, trình duyệt tự mở. Đóng cửa sổ đen là tắt app
     (việc đang chạy cũng dừng).
   - **2 Ẩn vào khay hệ thống**: không có cửa sổ đen, chỉ một biểu tượng chữ T trắng trên nền đen ở góc phải thanh tác vụ (cạnh đồng hồ).
     Lần đầu chọn 2 thì app tự chạy cùng Windows từ đó. Chuột phải biểu tượng: *Mở giao diện*, *Mở nhật ký*,
     *Thoát*, *Khởi động cùng Windows* (bỏ tích để tắt tự chạy).
   - **3 Thoát**.
5. Trình duyệt mở `http://127.0.0.1:8501` (không tự mở thì gõ địa chỉ đó). Không cần đăng nhập.
   Bản cài này làm việc trên **dữ liệu của chính máy này** (thư mục `data`, file `PHIEN_BAN.txt` có dòng *Chế độ: máy*):
   có đủ trang **Tiếp nhận hồ sơ**, mã QR điện thoại ở trang **Nhập đơn đăng ký**, **Tiến độ** và **Báo cáo ngày**.
6. Lần đầu bấm **Mở nhận hồ sơ** (trang Tiếp nhận hồ sơ) hoặc **Mở nhận từ điện thoại** (trang Nhập đơn đăng ký), Windows hỏi quyền
   quản trị để mở cổng **tường lửa** cho điện thoại: bấm **Yes**. Điện thoại phải cùng Wi-Fi với máy, Wi-Fi của máy để mạng *Riêng tư*.


## 2. Card màn hình (GPU)

Phần đọc chữ chạy trên máy (đọc mã hồ sơ điện thoại gửi về, khung ô trên ảnh rà soát) tự dùng **card màn hình** nếu máy có
(NVIDIA, AMD hay Intel đều được) — **không cần cài hay cấu hình gì**. Máy không có card thì đọc bằng CPU, chậm hơn.


## 3. Các trang

Thanh bên luôn thu gọn thành dải biểu tượng ở mép trái: rê chuột xem tên trang, bấm để chuyển trang. Mở nhanh một trang: bấm **Tìm trang** ở góc trên bên phải (hoặc Ctrl K), gõ vài chữ của tên trang — không cần dấu — rồi Enter.
Chọn địa bàn và thôn / TDP đang làm ở khung **Địa bàn làm việc**: bấm nút ghi tên xã · thôn ở góc trên bên phải mỗi trang. Danh sách thôn, mã xã… của địa bàn do quản trị khai sẵn và đi kèm bản cài (mỗi lần mở chương trình tự cập nhật theo bản cài) — cần đổi thì nhắn quản trị gửi bản cài mới.

- **Tiến độ** — tiến độ địa bàn và mọi địa bàn; tab **Báo cáo ngày** — báo cáo công việc hằng ngày theo thôn và loại đất (phân khai, số đã bàn giao VPĐK nhập tay ngay trên tab).
- Luồng Excel đất đai:
  - **Chạy bước Excel** — Bước 0 Kiểm tra → 1 Phân loại thửa → 2 Sổ theo dõi → 3 In đơn Word.
  - **Sổ theo dõi** — lọc, sửa các cột nhập tay, **Lưu vào sổ theo dõi**.
  - **Bản đồ** — xem thửa trên nền ảnh vệ tinh để quy chủ. Bản đồ của địa bàn do quản trị viên đọc sẵn (bản này không tải, không đọc file bản đồ .dgn): trang ghi *Chưa có bộ bản đồ nào* / *Chưa có tờ nào…* hoặc thiếu tờ thì nhắn quản trị viên, họ đọc xong thì tải lại trang.
- Luồng hồ sơ quét (OCR):
  - **Nhập đơn đăng ký** — gõ nhanh thông tin, in đơn cho người dân ký.
  - **Tiếp nhận hồ sơ** — điện thoại chụp hồ sơ gửi về máy này; nút **Chuyển vào thư mục quét** đưa hồ sơ vào thư mục quét
    của thôn (bản này không tự OCR sau khi chuyển — máy chạy OCR làm Bước 4).
  - **Chạy bước OCR** — chỉ có **Bước 5 — Báo cáo Excel**: xuất báo cáo từ phiên OCR đã rà soát.
  - **Rà soát OCR** — bắt buộc trước Bước 5: so từng dòng máy đọc với ảnh, sửa, đặt *Đã kiểm* / *Loại bỏ*.
- **Hỏi đáp** — câu hỏi thường gặp và hướng dẫn chi tiết.

Nhiều trang có nút **?** giải thích cách làm ngay trên trang.


## 4. Lỗi hay gặp

- **Không ghi được, file đang mở trong Excel**: đóng file trong Excel rồi bấm Lưu / Chạy lại.
- **Trình duyệt báo không kết nối được 127.0.0.1**: app chưa chạy hoặc đã tắt — bấm lại `chay_giao_dien.bat`.
- **Không thấy địa bàn / trang trống dữ liệu**: dữ liệu của địa bàn chưa được chép vào thư mục `data` của máy này — báo quản trị.
- **Điện thoại không mở được trang chụp hồ sơ** (quét QR mà trang không lên): bấm lại **Mở nhận hồ sơ** và chọn **Yes** ở hộp hỏi
  quyền (mở cổng tường lửa); Wi-Fi của máy phải là mạng *Riêng tư* (không *Công cộng*); điện thoại phải cùng Wi-Fi.
- **Bước 5 báo chưa có phiên OCR nào xong**: thôn đó chưa được OCR ở máy chạy OCR (hoặc kết quả chưa được chép vào thư mục `data` của máy này) — báo người chạy OCR.
- Lỗi khác: tra trang **Hỏi đáp** (gõ vài chữ của câu lỗi vào ô tìm, không cần dấu). Chế độ khay: chuột phải biểu tượng
  → *Mở nhật ký* để xem app đã in gì.


## 5. Có bản mới

Tắt app (đóng cửa sổ đen, hoặc chuột phải biểu tượng khay → *Thoát*), giải nén bản mới đè lên `C:\BaNin_KhongOCR`. Máy có app Bá Nin: khi cửa sổ Bá Nin báo **Có bản mới**, bấm **Cập nhật** — app tự làm việc này.
**Giữ nguyên thư mục `data`** (dữ liệu của máy này) và thư mục `.secrets`.


## 6. Bản làm trên kho chung Google Drive

Quản trị có thể gửi bản kho Drive (file `PHIEN_BAN.txt` **không** có dòng *Chế độ: máy*): bản đó làm trên **kho chung Google Drive**,
nhiều máy cùng làm một địa bàn. Gửi địa chỉ Gmail cho quản trị để được cho phép đăng nhập và chia sẻ địa bàn, rồi đăng nhập Gmail
ở lần mở đầu tiên; không đăng nhập được hoặc không thấy địa bàn thì báo quản trị. Bản đó **không có** trang Tiếp nhận hồ sơ, mã QR
điện thoại ở trang Nhập đơn đăng ký, Tiến độ và Báo cáo ngày. Khi cài bản mới giữ nguyên thư mục `.secrets` (đăng nhập).
