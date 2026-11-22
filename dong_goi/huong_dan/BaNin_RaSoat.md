# Hướng dẫn sử dụng — Rà soát kết quả OCR (bản BaNin_RaSoat)

Bản này chỉ có trang **Rà soát OCR**: người kiểm so từng dòng máy đọc từ hồ sơ quét (GCN, CCCD) với ảnh, sửa chỗ sai,
đánh dấu *Đã kiểm* hay *Loại bỏ*. App đọc và ghi dữ liệu ngay trên máy này, không cần mạng, không cần đăng nhập.

Bản đang dùng ghi ở file `PHIEN_BAN.txt` cạnh file này.


## 1. Cài đặt (một lần)

**Windows**

1. Giải nén file `BaNin_RaSoat_<ngày>_<mã>.zip` vào ổ `C:\` → được thư mục `C:\BaNin_RaSoat`.
   Không cần cài Python hay LibreOffice.
2. Bấm đúp `C:\BaNin_RaSoat\chay_giao_dien.bat`. Menu hiện ra, dùng mũi tên rồi Enter (hoặc bấm phím số):
   - **1 Mở trình duyệt**: app chạy trong cửa sổ đen, trình duyệt tự mở. Đóng cửa sổ đen là tắt app.
   - **2 Ẩn vào khay hệ thống**: chỉ một biểu tượng chữ T trắng trên nền đen ở góc phải thanh tác vụ. Chuột phải biểu tượng: *Mở giao diện*, *Thoát*.
   - **3 Thoát**.
3. Trình duyệt mở trang `http://127.0.0.1:8501` (không tự mở thì gõ địa chỉ đó). Chỉ máy này vào được trang.

**Máy Mac** (file `BaNin_RaSoat_mac_<ngày>_<mã>.zip`)

1. Cài Python 3.13 từ python.org.
2. Giải nén, bấm đúp `chay_giao_dien.command`. Lần đầu cần mạng vài phút để cài thư viện.
   macOS chặn không cho mở thì chuột phải file → *Mở*.


## 2. Nhận dữ liệu cần rà soát

**Nhận file ZIP** (tên dạng `<mã phiên>__<tên bạn>.zip` — phần hồ sơ chia riêng cho bạn): giải nén thẳng vào thư mục cài, tức là chọn nơi giải nén là `C:\BaNin_RaSoat` (Mac: thư mục `BaNin_RaSoat`). Bên trong ZIP đã có sẵn `data\<tỉnh>\<phường>\dot\<mã phiên>\` nên các thư mục tự vào đúng chỗ. Bảng chỉ có các hồ sơ giao cho bạn.

**Nhận cả thư mục phiên** (cách cũ): người chạy OCR gửi **thư mục phiên** (dạng `<tỉnh>\<phường>\dot\<mã phiên>\`). Chép nó vào đúng chỗ, giữ nguyên tên các thư mục:

- Windows: `C:\BaNin_RaSoat\data\<tỉnh>\<phường>\dot\<mã phiên>\`
- Mac: `BaNin_RaSoat/data/<tỉnh>/<phường>/dot/<mã phiên>/`

Chưa chép đúng chỗ thì trang ghi rõ thư mục cần chép vào. Thư mục của địa bàn và danh sách thôn đi kèm bản cài (chương trình tự tạo khi mở lần đầu) — chỉ cần chép thư mục phiên vào.


## 3. Rà soát

1. Thanh bên: chọn **Địa bàn** (phường / xã vừa chép vào).
2. Hàng trên cùng của trang: chọn **phiên**, **bảng rà soát**, **Hồ sơ**, rồi **Dòng** (dòng người–thửa trong hồ sơ).
3. Bên trái là form các ô máy đọc, bên phải là ảnh hồ sơ. So từng ô với ảnh, sai thì sửa.
   - Màu dòng cho biết nhìn vào đâu trước: **đỏ** = thiếu hoặc không quét được GCN / CCCD; **xanh lục** = GCN và thẻ không khớp,
     hoặc có chuyển nhượng / thừa kế / tặng cho; **vàng** = thiếu một ô quan trọng hoặc đọc mờ. Không màu vẫn phải đối chiếu.
   - Ngày gõ `dd/mm/yyyy`; số CCCD đủ 12 số — người đã chết thì chọn **Chết** ở ô *I · Số định danh / CCCD*.
4. Cuối form chọn **Trạng thái**: *Đã kiểm* (đã đúng), hoặc *Loại bỏ* (dòng trùng người, thẻ rác). Ghi chú nếu cần.
   Bấm **Lưu** (`Ctrl+Enter`), hoặc **Lưu và sang dòng kế** (`Ctrl+Shift+Enter`). Phím `Alt+1` / `Alt+2` / `Alt+3` đặt nhanh *Chưa kiểm* / *Đã kiểm* / *Loại bỏ*.
5. Thanh tiến độ trên trang ghi đã xong bao nhiêu dòng. **Bộ lọc** mặc định chỉ hiện dòng *Chưa kiểm*: lưu xong dòng rời
   danh sách, dòng kế trượt vào.

Nút **?** trên trang có đủ cách làm và phím tắt (ảnh: lăn chuột phóng to, kéo để di, `←` `→` đổi trang, `R` xoay, `F` toàn màn hình).

Sửa cả hồ sơ một lần: nút **Chuyển sang Bảng** (biểu tượng bảng trên hàng nút) hiện mọi dòng của hồ sơ trong một bảng, sửa thẳng trong ô rồi bấm **Lưu, Đã kiểm cả hồ sơ** (`Ctrl+Enter`) — mọi dòng thành *Đã kiểm*, trừ dòng *Loại bỏ*. **Đồng bộ thửa** chép các cột thửa từ dòng đầu của mỗi thửa sang các dòng cùng tờ / thửa; ô tô cam là các dòng cùng thửa đang ghi khác nhau. GCN nhiều thửa: nút **＋ Thêm dòng** (ô số cạnh nút: thêm mấy dòng) hoặc chuột phải vào ô STT của dòng → **Thêm dòng** / **Xóa dòng**; dòng mới chép cột người, tờ / thửa để trống. Xóa nhiều dòng: bấm / kéo ở cột STT để chọn (Shift, Ctrl như Excel), rồi chuột phải → **Xóa n dòng đã chọn** hoặc phím Delete. Bảng gõ như Excel: dán khối ô từ Excel bằng Ctrl + V, Ctrl + Z hoàn tác, Esc trả ô; ô ngày cấp gõ `30072003`. Alt + PgDn / Alt + PgUp sang hồ sơ kế / trước, Alt + B đổi Form ↔ Bảng; bấm **?** để xem đủ phím tắt.

Máy đọc sót người / thửa: dùng nút **＋** cuối form để thêm dòng. Dòng thừa: nút thùng rác **🗑** (hoặc đặt *Loại bỏ*).


## 4. Gửi kết quả về

Rà soát xong: gửi lại file `ra_soat*.xlsx` trong thư mục phiên (`data\<tỉnh>\<phường>\dot\<mã phiên>\`) cho người chạy OCR. Chỉ cần gửi file bảng, không cần gửi lại hồ sơ. Đổi tên file cho dễ nhận (ví dụ thêm tên bạn) cũng được.

- Bạn nhận **file ZIP chia riêng**: người chạy OCR nạp bảng của bạn vào chức năng *So sánh / Gộp bảng trả về* — máy tự ghép phần bạn sửa với phần của người khác, không ai đè ai. Làm xong một phần cũng gửi được, làm tiếp rồi gửi lại lần nữa.
- Bạn nhận **cả thư mục phiên** (không qua file ZIP chia): vẫn gửi lại file bảng như trên — người chạy OCR nạp vào *So sánh / Gộp bảng trả về* để xem bạn sửa những ô nào. Nói rõ bạn nhận bảng lúc nào: nếu sau lúc đó họ đã sửa bảng chính thì họ cần chọn đúng bản gốc lúc đó khi gộp.

Đừng xóa dòng hay đổi cột *ID dòng*, *Mã hồ sơ* bằng Excel: máy ghép theo hai cột này.


## 5. Lỗi hay gặp

- **Không thấy phiên nào**: thư mục phiên chưa chép đúng chỗ (xem mục 2) — tên thư mục tỉnh, phường, phiên phải giữ nguyên.
- **Không ghi được, file đang mở trong Excel**: đóng `ra_soat*.xlsx` trong Excel rồi bấm Lưu lại. Đã sửa bằng Excel thì bấm
  **↻ Đọc lại** trên trang trước khi làm tiếp.
- **Trình duyệt báo không kết nối được 127.0.0.1**: app chưa chạy hoặc đã tắt — bấm lại `chay_giao_dien.bat`.


## 6. Có bản mới

Tắt app, giải nén bản mới đè lên `C:\BaNin_RaSoat`. Máy có app Bá Nin 0.6 trở về trước: khi trang **Cài đặt** (hay cửa sổ Bá Nin với app bản cũ) báo **Có bản mới**, bấm **Cập nhật** — app tự làm việc này. Từ app Bá Nin 0.7.0 app mở thẳng bản web trên máy chủ trung tâm, không dùng thư mục này. **Giữ nguyên thư mục `data`** (bảng rà soát đang làm nằm trong đó).
