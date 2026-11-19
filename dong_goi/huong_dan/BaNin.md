# Hướng dẫn sử dụng — Bá Nin Land Documents (bản cài đặt)

Bộ công cụ xử lý dữ liệu đất đai và hồ sơ quét: phân loại thửa, sổ theo dõi, in đơn đăng ký (từng người, trang Nhập đơn đăng ký), OCR hồ sơ GCN / CCCD,
rà soát kết quả và xuất báo cáo theo mẫu. Máy chỉ **hỗ trợ đọc** — mọi giá trị vào báo cáo đều phải qua người rà soát theo ảnh.

Bản đang dùng ghi ở file `PHIEN_BAN.txt` cạnh file này. Hướng dẫn chi tiết từng trang, từng bước nằm trong app:
trang **Hỏi đáp** (thanh bên, mục *Tài liệu*) — có ô tìm câu hỏi và mục gập *Hướng dẫn chi tiết*.


## 1. Cài đặt (một lần)

1. Cài **LibreOffice** (libreoffice.org) — để tính lại công thức báo cáo và đọc file `.xls`.
   Không cần cài Python.
2. Giải nén file `BaNin_<ngày>_<mã>.zip` vào ổ `C:\` → được thư mục `C:\BaNin` (đường dẫn không dấu).
3. Dữ liệu của địa bàn (file Excel đầu vào, bản đồ đã đọc, hồ sơ quét…) nằm trong thư mục `C:\BaNin\data` của máy này —
   quản trị chép vào khi cài (hoặc hướng dẫn bạn chép). Danh sách thôn, mã xã… đi kèm bản cài, tự có ở lần mở đầu tiên.
4. Bấm đúp `C:\BaNin\chay_giao_dien.bat`. Menu hiện ra, dùng mũi tên rồi Enter (hoặc bấm phím số):
   - **1 Mở trình duyệt**: app chạy trong cửa sổ đen, trình duyệt tự mở. Đóng cửa sổ đen là tắt app
     (việc đang chạy cũng dừng).
   - **2 Ẩn vào khay hệ thống**: không có cửa sổ đen, chỉ một biểu tượng chữ T trắng trên nền đen ở góc phải thanh tác vụ (cạnh đồng hồ).
     Lần đầu chọn 2 thì app tự chạy cùng Windows từ đó. Chuột phải biểu tượng: *Mở giao diện*, *Mở nhật ký*,
     *Thoát*, *Khởi động cùng Windows* (bỏ tích để tắt tự chạy).
   - **3 Thoát**.
5. Trình duyệt mở `http://127.0.0.1:8501` (không tự mở thì gõ địa chỉ đó). Không cần đăng nhập.
   Bản cài này làm việc trên **dữ liệu của chính máy này** (thư mục `data`, file `PHIEN_BAN.txt` có dòng *Chế độ: máy*):
   có đủ **Lưu vào hồ sơ** ở trang **Nhập đơn đăng ký**, **Tiến độ** và **Báo cáo ngày**.
6. Hồ sơ chụp bằng điện thoại (app Bá Nin Quét) gửi qua **máy chủ trung tâm**, không gửi thẳng về máy này: trang **Tiếp nhận hồ sơ**
   chỉ dùng được trong app Bá Nin đã đăng nhập máy chủ trung tâm (mở bằng trình duyệt thì trang chỉ hiện câu nhắc đăng nhập).


## 2. OCR chạy ở máy chủ trung tâm

Bản cài này **không có OCR trên máy** (file `PHIEN_BAN.txt` có dòng *OCR: không kèm trên máy*): OCR hồ sơ quét (Bước 4) và
**Đổi tên theo mã GCN** chạy ở **máy chủ trung tâm** (máy thợ) — máy này không cần card màn hình. Muốn dùng hai việc đó:
mở giao diện **trong app Bá Nin** đã đăng nhập, vào trang **Cài đặt**, chọn Nơi làm = *Máy chủ trung tâm*.
Ở Nơi làm *Trên máy này*, trang Chạy bước OCR chỉ còn Bước 5, trang Đổi tên theo mã GCN chỉ hiện câu nhắc chọn máy chủ trung tâm.

Đăng nhập app bằng **Gmail quản trị viên** thì thanh bên có thêm trang **Quản trị** (địa bàn, thôn, tờ bản đồ, bộ bản đồ, kho Drive,
người dùng / thiết bị của máy chủ trung tâm). Người dùng khác không thấy trang này.


## 3. Các trang

Thanh bên luôn thu gọn thành dải biểu tượng ở mép trái: rê chuột xem tên trang, bấm để chuyển trang. Mở nhanh một trang: bấm **Tìm trang** ở góc trên bên phải (hoặc Ctrl K), gõ vài chữ của tên trang — không cần dấu — rồi Enter.
Chọn địa bàn và thôn / TDP đang làm ở khung **Địa bàn làm việc**: bấm nút ghi tên xã · thôn ở góc trên bên phải mỗi trang. Danh sách thôn, mã xã… của địa bàn do quản trị khai sẵn và đi kèm bản cài (cài bản mới thì tự cập nhật theo bản cài) — cần đổi thì nhắn quản trị.

- **Tiến độ** — tiến độ địa bàn và mọi địa bàn; tab **Báo cáo ngày** — báo cáo công việc hằng ngày theo thôn và loại đất (tổng phân khai tự tính từ danh sách phân loại theo thôn; số đã bàn giao VPĐK nhập tay ngay trên tab; file có thêm sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý).
- Luồng Excel đất đai:
  - **Chạy bước Excel** — Bước 0 Kiểm tra → 1 Phân loại thửa; phân loại xong tự cập nhật sổ theo dõi (Bước 2).
  - **Sổ theo dõi** — lọc, sửa các cột nhập tay, **Lưu vào sổ theo dõi**.
  - **Bản đồ** — xem thửa trên nền ảnh vệ tinh để quy chủ. Bản đồ của địa bàn do quản trị viên đọc sẵn (người dùng không tải, không đọc file bản đồ .dgn): trang ghi *Chưa có bộ bản đồ nào* / *Chưa có tờ nào…* hoặc thiếu tờ thì nhắn quản trị viên, họ đọc xong thì tải lại trang.
- Luồng hồ sơ quét (OCR):
  - **Nhập đơn đăng ký** — gõ nhanh thông tin, in đơn cho người dân ký.
  - **Tiếp nhận hồ sơ** — hồ sơ điện thoại gửi lên máy chủ trung tâm (trong app Bá Nin đã đăng nhập máy chủ trung tâm).
  - **Đổi tên theo mã GCN** — đặt lại tên file PDF hồ sơ quét theo mã GCN (chạy ở máy chủ trung tâm).
  - **Chạy bước OCR** — Bước 4 OCR hồ sơ (ở máy chủ trung tâm) → Bước 5 — Báo cáo Excel.
  - **Rà soát OCR** — bắt buộc giữa Bước 4 và Bước 5: so từng dòng máy đọc với ảnh, sửa, đặt *Đã kiểm* / *Loại bỏ*.
- **Hỏi đáp** — câu hỏi thường gặp và hướng dẫn chi tiết.

Bấm phím **?** ở bất kỳ trang nào để xem phím tắt (tab Chung và tab của trang đang mở).


## 4. Lỗi hay gặp

- **Không ghi được, file đang mở trong Excel**: đóng file trong Excel rồi bấm Lưu / Chạy lại.
- **Trình duyệt báo không kết nối được 127.0.0.1**: app chưa chạy hoặc đã tắt — bấm lại `chay_giao_dien.bat`.
- **Không thấy địa bàn / trang trống dữ liệu**: dữ liệu của địa bàn chưa được chép vào thư mục `data` của máy này — báo quản trị.
- Lỗi khác: tra trang **Hỏi đáp** (gõ vài chữ của câu lỗi vào ô tìm, không cần dấu). Chế độ khay: chuột phải biểu tượng
  → *Mở nhật ký* để xem app đã in gì.


## 5. Có bản mới

Tắt app (đóng cửa sổ đen, hoặc chuột phải biểu tượng khay → *Thoát*), giải nén bản mới đè lên `C:\BaNin`. Máy có app Bá Nin 0.6 trở về trước: khi trang **Cài đặt** (hay cửa sổ Bá Nin với app bản cũ) báo **Có bản mới**, bấm **Cập nhật** — app tự làm việc này. Từ app Bá Nin 0.7.0 app mở thẳng bản web trên máy chủ trung tâm, không dùng thư mục này.
**Giữ nguyên thư mục `data`** (dữ liệu của máy này) và thư mục `.secrets`.


## 6. Bản làm trên kho chung Google Drive

Quản trị có thể gửi bản kho Drive (file `PHIEN_BAN.txt` **không** có dòng *Chế độ: máy*): bản đó làm trên **kho chung Google Drive**,
nhiều máy cùng làm một địa bàn. Gửi địa chỉ Gmail cho quản trị để được cho phép đăng nhập và chia sẻ địa bàn, rồi đăng nhập Gmail
ở lần mở đầu tiên; không đăng nhập được hoặc không thấy địa bàn thì báo quản trị. Bản đó **không có** Lưu vào hồ sơ ở trang Nhập đơn
đăng ký, Tiến độ và Báo cáo ngày. Khi cài bản mới giữ nguyên thư mục `.secrets` (đăng nhập).
