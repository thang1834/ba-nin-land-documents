# Hướng dẫn sử dụng — Đổi tên hồ sơ quét theo mã GCN (bản BaNin_DoiTen)

Bản này chỉ có một việc: đặt lại tên các file PDF hồ sơ quét theo **mã GCN** (số phát hành in trên bìa giấy chứng nhận).
Ví dụ `061.pdf` thành `CI540241.pdf`. App chạy ngay trên máy, đọc mã bằng bộ đọc chữ đi kèm, **không gửi gì ra ngoài**,
không cần mạng, không cần đăng nhập.

Bản đang dùng ghi ở file `PHIEN_BAN.txt` cạnh file này.


## 1. Cài đặt (một lần)

1. Giải nén file `BaNin_DoiTen_<ngày>_<mã>.zip` vào ổ `C:\` → được thư mục `C:\BaNin_DoiTen`.
   Không cần cài Python, LibreOffice hay gì thêm.
2. Bấm đúp `C:\BaNin_DoiTen\chay_giao_dien.bat`. Menu hiện ra, dùng mũi tên rồi Enter (hoặc bấm phím số):
   - **1 Mở trình duyệt**: app chạy trong cửa sổ đen, trình duyệt tự mở. Đóng cửa sổ đen là tắt app.
   - **2 Ẩn vào khay hệ thống**: không có cửa sổ đen, chỉ một biểu tượng chữ T trắng trên nền đen ở góc phải thanh tác vụ (cạnh đồng hồ).
     Chuột phải biểu tượng: *Mở giao diện*, *Thoát*, *Khởi động cùng Windows*.
   - **3 Thoát**.
3. Trình duyệt mở trang `http://127.0.0.1:8501`. Nếu không tự mở thì gõ địa chỉ đó vào trình duyệt.
   Chỉ máy này vào được trang.


## 2. Card màn hình (GPU)

App tự đọc mã bằng **card màn hình** nếu máy có (NVIDIA, AMD hay Intel đều được), **không cần cài hay cấu hình gì**.
Kiểm: dòng **Máy này:** dưới hàng số file ghi *đọc mã bằng card màn hình (GPU, DirectML), CPU nhẹ*.

- Đọc bằng GPU thì CPU nhẹ, máy vẫn làm việc khác được. Số luồng đọc song song tối đa do app tự tính theo bộ nhớ của card:
  card 8 GB là 4, card 6 GB là 3, card nhỏ hơn hay card tích hợp là 2 (mỗi luồng đọc chiếm khoảng 1,5 GB bộ nhớ card —
  quá sức card thì đọc chậm đi).
- Dòng đó không ghi GPU (máy không có card, hoặc Windows quá cũ) thì app đọc bằng CPU — vẫn chạy được, chậm hơn.
- Máy có card mà vẫn không ghi GPU: cập nhật driver card màn hình (Windows Update, hoặc trang của NVIDIA / AMD / Intel)
  rồi tắt app, mở lại.


## 3. Đổi tên một thư mục

App xem mọi trang của từng file PDF để tìm bìa GCN — GCN nằm ở đầu, giữa hay cuối file đều tìm ra.

- File có **một GCN** (GCN, đơn và giấy tờ khác quét chung một file cũng được): đổi tên cả file, không sửa nội dung.
- File có **từ hai GCN** (kể cả file gộp hàng trăm GCN): mỗi GCN một dòng trên bảng (cột Tên hiện tại ghi kèm *· trang 9–10*);
  app cắt riêng các trang của từng GCN (bìa + mặt trong) thành file `<Mã>.pdf`. File gốc không bị sửa; tách đủ mọi GCN
  thì file gốc được chuyển vào thư mục con **`_goc`**. Trên bảng có dòng *File gộp …: N trang → K GCN* để so với số GCN bạn biết.

1. Bấm **Chọn thư mục** → chọn thư mục chứa các file PDF.
   Hộp chọn thư mục có khi nằm sau cửa sổ trình duyệt: xem trên thanh tác vụ.
   Cách khác: dán đường dẫn thư mục vào ô **Thư mục chứa PDF** rồi Enter.
   Tên thư mục, tên file có dấu đều được. App chỉ đọc PDF nằm ngay trong thư mục đó, không vào thư mục con.
2. Dòng **Máy này:** ghi cấu hình máy và mức gợi ý số luồng. Thanh trượt **Số luồng đọc song song** đặt sẵn mức gợi ý,
   để nguyên là được. Cần dùng máy làm việc khác cùng lúc thì kéo xuống 1–2.
   Từ 2 luồng trở lên, các luồng chia nhau cả các trang của một file dài (hơn 12 trang) — một file gộp hàng trăm trang
   cũng đọc nhanh hơn, không chỉ thư mục nhiều file.
3. Bấm **Đọc mã N file**. Thanh tiến độ ghi đang đọc trang nào, còn bao lâu; bảng bên dưới hiện từng file vừa đọc xong.
   Khoảng 1 giây mỗi trang (máy đọc bằng GPU; đọc bằng CPU chậm hơn). Đọc xong file nào nhớ file đó: tắt app hay rời trang
   giữa chừng thì lần sau bấm lại là đọc tiếp các file còn lại.
4. Xem bảng — mỗi file một dòng, có **ảnh cắt dòng mã** cạnh mã máy đọc (bấm đúp ảnh để phóng to):
   - dòng **Chắc**: đã tick sẵn ô **Đổi**;
   - dòng **Cần kiểm** (nằm trên cùng, cột Ghi chú nêu lý do): so ảnh với mã. Đúng thì tick ô **Đổi**;
     sai thì gõ lại mã ở cột **Mã GCN** (`ci540198` hay `CI 540198` đều được) — sửa mã là đồng ý đổi theo mã vừa sửa;
   - dòng **Chưa có mã**: xem ảnh rồi gõ mã, hoặc để nguyên (file giữ tên cũ).
5. Dòng dưới bảng ghi sẽ đổi bao nhiêu file. Muốn xem trước thì mở *Xem trước K tên mới*.
   Bấm **Đổi tên K file** rồi **Xác nhận: Đổi tên K file** (đổi tên không có nút hoàn tác — tên cũ ghi trong nhật ký, mục 5).
   Có dòng của file gộp thì nút ghi **Đổi tên K file, tách M GCN** hoặc **Tách M GCN ra file riêng**; dòng đã tách thành *Đã tách*,
   GCN chưa có mã / chưa tick thì ở lại file gốc để tách tiếp lần sau.

Công tắc **Nối -GCN vào tên** (tắt sẵn): bật thì tên mới là `CI540241-GCN.pdf` thay vì `CI540241.pdf`.

**Đọc lại từ đầu**: thư mục đã đọc hết mà muốn đọc lại (thử số luồng khác) — không đổi tên file nào, mã đã sửa vẫn giữ.


## 4. Hai file cùng một mã

App **không bao giờ ghi đè** file.

- Hai file ra cùng mã mà cả hai đều chắc (hoặc bạn đã tick): một file giữ tên `<Mã>.pdf`, file còn lại chuyển vào
  thư mục con **`_trung`** thành `<Mã> (2).pdf`, `<Mã> (3).pdf`… Dòng báo *Trùng mã — chuyển vào _trung*.
- Còn dòng *Cần kiểm* chưa tick trong nhóm trùng, hoặc thư mục đã có file mang tên đó mà là hồ sơ khác:
  dòng báo *Trùng tên mới* và không đổi. So ảnh, sửa mã hoặc tick rồi bấm đổi lại.
- Hai GCN trong cùng một file gộp ra cùng mã (máy đọc nhầm một bìa): cả hai dòng báo *Trùng tên mới* — so ảnh, gõ lại mã đúng.


## 5. Nhật ký — đổi nhầm thì sao

Mỗi lần bấm nút đổi tên / tách, app ghi một file `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx` ngay trong thư mục đó
(giờ, tên cũ, trang đã cắt, tên mới, mã, máy đọc hay sửa tay; file gốc chuyển vào `_goc` cũng một dòng). Đổi nhầm thì mở file
nhật ký bằng Excel và đổi lại tên tay theo cột tên cũ; file gốc của các GCN đã tách vẫn còn nguyên trong `_goc`.

Mỗi lượt bấm **Đọc mã**, app ghi một file `nhat_ky_doc_ma_<ngày>_<giờ>.xlsx` cũng trong thư mục đó
(file nào, trang nào, máy đọc ra mã gì, kết quả, mất mấy giây).

Cuối trang: dòng **Nhật ký đọc mã** (đọc bao nhiêu file, bao nhiêu ra mã, mất bao lâu), mục gập *Kết quả đọc từng file*
và mục gập *Nhật ký đổi tên* (gộp mọi lần đổi của thư mục).


## 6. Lỗi hay gặp

- **Bấm Chọn thư mục không thấy gì**: hộp chọn đang nằm sau trình duyệt — xem thanh tác vụ. Vẫn không có thì dán đường dẫn
  thư mục vào ô **Thư mục chứa PDF** (trong File Explorer: bấm vào thanh địa chỉ, Ctrl+C).
- **Trình duyệt báo không kết nối được 127.0.0.1**: app chưa chạy hoặc đã tắt — bấm lại `chay_giao_dien.bat`.
- Dòng báo *file đang mở ở chương trình khác*: đóng file PDF đó (trình xem PDF, trình duyệt) rồi bấm **Đổi tên** lại.
- **Máy chạy nóng, quạt kêu to**: kéo **Số luồng đọc song song** xuống 1–2 trước khi bấm Đọc mã.


## 7. Có bản mới

Tắt app (đóng cửa sổ đen, hoặc chuột phải biểu tượng khay → *Thoát*), giải nén bản mới đè lên `C:\BaNin_DoiTen`. Máy có app Bá Nin 0.6 trở về trước: khi trang **Cài đặt** (hay cửa sổ Bá Nin với app bản cũ) báo **Có bản mới**, bấm **Cập nhật** — app tự làm việc này. Từ app Bá Nin 0.7.0 app mở thẳng bản web trên máy chủ trung tâm, không dùng thư mục này.
Giữ nguyên thư mục `data` (app nhớ thư mục đã đọc và tốc độ đo của máy ở đó).
