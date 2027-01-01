# Đặc tả yêu cầu chức năng

| Mục | Nội dung |
|---|---|
| Mục đích | Liệt kê các chức năng hệ thống phải có, viết thành yêu cầu kiểm được. Làm căn cứ nghiệm thu, viết test và bàn khi thêm / bỏ chức năng. |
| Người đọc | Người dùng chốt nghiệp vụ, người bảo trì mã, người viết test, phiên Claude Code sửa mã. |
| Ngày lập | 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |
| Phạm vi | Bản web `https://banin.id.vn/lam-viec/` (máy chủ trung tâm `trung_tam/`), trang điện thoại `/lam-viec/chup`, máy thợ Windows, app Bá Nin (vỏ Windows). Không gồm app Bá Nin Quét (`ba-nin-quet/` — tài liệu riêng ở `ba-nin-quet/docs/`). |
| Nguồn | [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 2b, 2d, 4, 5; [giao-dien.md](../giao-dien.md); [cac-buoc.md](../cac-buoc.md); [may-chu-trung-tam.md](../may-chu-trung-tam.md); [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 5 (việc chưa làm). |
| Đi cùng | [06-quy-tac-nghiep-vu.md](06-quy-tac-nghiep-vu.md) (quy tắc nghiệp vụ, mã `BR-xx`), [09-ma-tran-truy-vet.md](09-ma-tran-truy-vet.md) (FR ↔ trang ↔ API ↔ mã ↔ test), [README.md](README.md) (mục lục bộ tài liệu nghiệp vụ). |

Tài liệu này tả **hệ thống phải làm gì**, không tả cách làm. Quy tắc tính toán, điều kiện dữ liệu (mã phiên, đạt chuẩn, nguồn gốc đất…) nằm ở file 06; ở đây chỉ ghi "xem 06-quy-tac-nghiep-vu.md". Chi tiết nút, ô, phím của từng trang nằm ở HUONG_DAN và giao-dien.md.

## 0. Cách đọc

### 0.1 Mã yêu cầu

Mã có dạng `FR-<PHÂN HỆ>-nn`. `nn` đánh từ 01 trong từng phân hệ. Mã đã cấp không đổi, không dùng lại khi bỏ yêu cầu (ghi *Đã bỏ* thay vì xóa).

| Mã phân hệ | Phân hệ | Mục |
|---|---|---|
| `CHUNG` | Khung giao diện dùng chung | 1 |
| `TK` | Tài khoản, đăng nhập, phân quyền | 2 |
| `TN` | Tiếp nhận hồ sơ | 3 |
| `DT` | Trang điện thoại (bản web) | 4 |
| `EX` | Chạy bước Excel (Bước 1, Bước 2) | 5 |
| `OCR` | Chạy bước OCR (Bước 4) | 6 |
| `RS` | Rà soát OCR | 7 |
| `BC` | Báo cáo Bước 5 và bàn giao | 8 |
| `STD` | Sổ theo dõi | 9 |
| `ND` | Nhập đơn đăng ký | 10 |
| `BD` | Bản đồ và quy chủ | 11 |
| `TD` | Tiến độ | 12 |
| `BCN` | Báo cáo ngày | 13 |
| `DTG` | Đổi tên theo mã GCN | 14 |
| `QT` | Quản trị | 15 |
| `MT` | Máy thợ và hàng việc | 16 |
| `APP` | App Bá Nin, trang đầu, cập nhật | 17 |
| `HD` | Hỏi đáp, hướng dẫn (đã xoá 29/12/2026) | 18 |

### 0.2 Thuộc tính của một yêu cầu

- **Câu chuyện người dùng:** "Là …, tôi muốn …, để …".
- **Tiêu chí chấp nhận:** dạng *Cho / Khi / Thì* (Given / When / Then) hoặc gạch đầu dòng kiểm được.
- **Ưu tiên:** *Bắt buộc* (thiếu thì luồng nghiệp vụ không chạy được) · *Nên có* (đỡ việc, giảm sai, không chặn luồng).
- **Trạng thái:** *Đã có* (có trên bản web, có test) · *Thí điểm* (có trên bản web nhưng chưa nghiệm thu trên dữ liệu / thiết bị thật, hoặc tắt sẵn) · *Chưa làm* (đã đề xuất, chưa có mã).

### 0.3 Vai người dùng

| Vai | Là ai | Ghi chú |
|---|---|---|
| Quản trị viên | Tài khoản vai `admin` | Làm mọi việc ở mọi địa bàn; riêng chạy Bước 4, đọc mã, đọc bản đồ DGN, trang Quản trị. |
| Nhân viên quyền sửa | Vai `nhan_vien`, quyền `sua` ở địa bàn | Tiếp nhận, nhập đơn, rà soát, sửa sổ, quy chủ, xuất báo cáo. |
| Nhân viên quyền xem | Vai `nhan_vien`, quyền `xem` ở địa bàn | Chỉ xem. |
| Người chụp hồ sơ | Nhân viên dùng điện thoại (Bá Nin Quét hoặc trang điện thoại) | Dùng tài khoản của chính mình qua mã ghép. |
| Máy thợ | Tiến trình nền trên máy quản trị Windows | Thiết bị loại `tho`, chỉ gọi tuyến của máy thợ. |

Trong câu chuyện, "nhân viên" là người có quyền sửa ở địa bàn nếu không ghi khác.

---

## 1. Khung giao diện dùng chung (`CHUNG`)

### FR-CHUNG-01 · Chọn địa bàn làm việc
*Là nhân viên, tôi muốn chọn tỉnh › xã / phường › thôn / TDP đang làm ở một chỗ, để mọi trang làm đúng dữ liệu của địa bàn đó.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Khi bấm nút tên địa bàn ở góc trên phải, thì mở khung *Địa bàn làm việc* ba dòng: tỉnh / thành phố, xã / phường, thôn / TDP.
  - Danh sách xã chỉ gồm địa bàn tài khoản được cấp quyền.
  - Nhãn cấp theo địa bàn: xã ghi *Thôn*, phường ghi *TDP*; chưa biết cấp ghi *Thôn / TDP*.
  - Mở lại trang thì máy nhớ địa bàn lần trước và thôn lần trước của từng địa bàn.
  - Chưa có địa bàn nào thì nút ghi *Chưa có địa bàn*.

### FR-CHUNG-02 · Thanh bên, tìm trang, phím tắt chung
*Là nhân viên, tôi muốn chuyển trang nhanh bằng thanh bên, Ctrl K và phím tắt, để không phải tìm bằng chuột.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thanh bên gom trang theo luồng: Tổng quan, Luồng Excel đất đai, Luồng hồ sơ quét (OCR), Quản trị (chỉ quản trị viên), Tài liệu.
  - Ctrl K (Mac ⌘ K) mở *Tìm trang*, gõ không dấu vẫn ra; có nhóm *Trang này* là lệnh của trang đang mở.
  - Phím `?` mở hộp *Phím tắt*; `g` + một chữ sang trang; Ctrl S là Lưu ở trang có nút Lưu.

### FR-CHUNG-03 · Thông báo lỗi dễ hiểu
*Là nhân viên, tôi muốn lỗi hiện bằng câu tiếng Việt và chép được, để tự xử lý hoặc gửi quản trị viên.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Mọi chữ trên giao diện là tiếng Việt; thông báo không lộ mã nguồn, đường dẫn hay vết lỗi.
  - Lỗi đỏ không tự tắt, có nút **Chép lỗi**; cảnh báo vàng tự tắt sau vài giây.
  - Lỗi chưa lường trước chỉ hiện câu chung kèm mã lỗi để tra nhật ký máy chủ.
  - Mất mạng, máy chủ bận (503), hết phiên (401) có câu riêng (bảng ở HUONG_DAN mục 2d).

### FR-CHUNG-04 · Bảng dữ liệu thống nhất
*Là nhân viên, tôi muốn mọi bảng cùng một cách dùng, để không phải học lại ở từng trang.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột đầu là **STT**, đánh lại khi lọc hay sắp.
  - Bấm tên cột: tăng → giảm → thứ tự cũ; ô trống luôn xuống cuối.
  - Bảng dài có ô *Tìm trong bảng* không dấu; bảng hơn 15 dòng chia trang, mặc định 15, chọn 15 / 30 / 50 / 100 (Sổ theo dõi ngoại lệ 500 dòng cuộn ảo).
  - Nút **Tải CSV** tải đúng dòng và cột đang hiện.

### FR-CHUNG-05 · Nhiều người cùng làm
*Là nhân viên, tôi muốn làm cùng lúc với đồng nghiệp trên cùng địa bàn mà không đè việc của nhau, để cả tổ làm song song.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cho hai người sửa hai dòng khác nhau, thì cả hai đều lưu được.
  - Cho người khác vừa sửa đúng dòng mình đang sửa, khi mình Lưu, thì máy chủ từ chối (409), trang đọc lại bản mới và **giữ ô mình đã gõ**; Lưu lần nữa là ghi.
  - Trang Rà soát OCR, Sổ theo dõi, Bản đồ, Tiến độ, Tiếp nhận tự cập nhật khi người khác lưu (luồng sự kiện), không cần F5.
  - Gửi trùng một yêu cầu ghi không tạo bản ghi đôi.

### FR-CHUNG-06 · Việc tồn và trạng thái máy thợ ở thanh bên
*Là nhân viên, tôi muốn thấy số việc còn tồn và máy thợ có đang chạy không, để biết việc gì cần làm và có nên chờ OCR không.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (28/11/2026, kế hoạch cải thiện CN-1, CN-3)
- Tiêu chí:
  - Thanh bên có huy hiệu số: hồ sơ Tiếp nhận chưa chuyển quá hạn, dòng *Chưa kiểm*, báo cáo Bước 5 chờ bàn giao; 0 thì không hiện, quá 99 ghi 99+.
  - Chấm máy thợ xanh / xám; lệnh bật máy thợ chỉ quản trị viên thấy.
  - Bật *Báo khi xong* thì trình duyệt báo cả khi đang ở thẻ khác; việc chính mình xếp xong / lỗi có thông báo kèm **Mở trang**.

### FR-CHUNG-07 · Cập nhật bản web không mất việc
*Là nhân viên, tôi muốn trang tự lên bản mới mà không mất phần đang gõ, để không phải tự cập nhật.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thẻ đang mở chạy tiếp bản cũ; trang tự tải lại lúc rảnh; còn việc dở thì hiện **Có bản mới** kèm nút Tải lại.
  - Sang trang mà thiếu phần của bản cũ thì trang tự tải lại một lần.

### FR-CHUNG-08 · Tìm toàn cục theo mã GCN / tên chủ / tờ–thửa
*Là nhân viên, tôi muốn gõ một mã GCN hay tên chủ ở một ô và thấy nó ở mọi trang, để không phải mở từng trang tìm.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-2)
- Tiêu chí (đề xuất):
  - Một ô tìm trả kết quả gộp từ Tiếp nhận, Nhập đơn, Rà soát OCR, Sổ theo dõi, giới hạn theo quyền địa bàn.
  - Số CCCD chỉ khớp đủ số và có ghi nhật ký.
  - Bấm kết quả thì nhảy tới đúng dòng ở trang đó.

### FR-CHUNG-09 · Kiểm trùng xuyên trang
*Là nhân viên, tôi muốn được cảnh báo khi mã GCN / tờ–thửa / số CCCD đã có ở trang khác, để không nhập trùng hồ sơ.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-5)
- Tiêu chí (đề xuất):
  - Lúc nhập mã ở Tiếp nhận, tờ–thửa ở Nhập đơn, số CCCD ở Rà soát: đã có ở trang khác hoặc trong danh sách đã làm thì hiện cảnh báo kèm liên kết mở bản kia.

---

## 2. Tài khoản, đăng nhập, phân quyền (`TK`)

### FR-TK-01 · Đăng nhập bằng Gmail được cấp
*Là nhân viên, tôi muốn đăng nhập bằng Gmail, để không phải nhớ thêm mật khẩu.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cho Gmail đã được quản trị viên thêm và chưa khóa, khi đăng nhập Google, thì vào được bản web hoặc app Bá Nin.
  - Cho Gmail chưa được cấp, thì báo chưa được cấp quyền; **không tự đăng ký**.
  - Máy chủ chưa bật đăng nhập bản web thì báo câu riêng.

### FR-TK-02 · Giữ và kết thúc phiên
*Là nhân viên, tôi muốn không phải đăng nhập lại mỗi lần mở, nhưng đăng xuất được trên máy dùng chung, để vừa tiện vừa an toàn.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Trình duyệt: phiên còn khi mở thẻ mới / mở lại trình duyệt; hết khi **Đăng xuất** hoặc không dùng quá 7 ngày (đang dùng thì tự gia hạn). 7 ngày là mặc định 168 giờ của biến `TRUNG_TAM_HAN_PHIEN_WEB_GIO` (`trung_tam/cau_hinh.py`), quản trị máy chủ đổi được.
  - App Bá Nin: giữ đăng nhập 30 ngày kể từ lần đăng nhập; đăng xuất ở trang Cài đặt.
  - Hết phiên thì trang về màn đăng nhập; đăng nhập lại là làm tiếp.

### FR-TK-03 · Phân quyền theo địa bàn
*Là quản trị viên, tôi muốn cấp quyền xem hoặc sửa từng địa bàn cho từng người, để mỗi người chỉ làm đúng phần của mình.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Vai `admin` làm mọi việc ở mọi địa bàn; `nhan_vien` theo quyền `xem` / `sua` của từng địa bàn.
  - Mỗi yêu cầu kiểm lại phiên, thiết bị, người từ CSDL: khóa người hay thu hồi thiết bị có hiệu lực **ngay** ở yêu cầu kế tiếp.
  - Gọi tuyến của địa bàn không có quyền thì bị từ chối; quyền xem không ghi được.
  - Quản trị viên không tự khóa / tự bỏ vai admin của chính mình.

### FR-TK-04 · Chống dò đăng nhập
*Là quản trị viên, tôi muốn chặn đăng nhập dồn dập, để giảm rủi ro dò tài khoản.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Một địa chỉ Internet đăng nhập quá 10 lần trong một phút thì nhận 429 "Thử quá nhiều lần — đợi … giây rồi thử lại."
  - Lần đăng nhập không được (token sai, Gmail chưa cấp, người bị khóa, mã ghép sai) ghi nhật ký kèm IP.

### FR-TK-05 · Mã ghép điện thoại dùng một lần
*Là nhân viên, tôi muốn điện thoại vào bằng tài khoản của chính mình qua mã QR, để không phải gõ Gmail trên điện thoại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Ghép điện thoại** (Tiếp nhận, Nhập đơn) tạo mã QR **một lần**, hạn 10 phút, có đếm ngược, **Chép liên kết**, **Tạo mã mới**.
  - Mã sai / đã dùng / hết hạn thì từ chối (401).
  - Phiên mở bằng mã là phiên của đúng người tạo mã, kèm địa bàn của mã.

---

## 3. Tiếp nhận hồ sơ (`TN`)

Trang `/lam-viec/tiep_nhan`. Hồ sơ GCN + giấy tờ tùy thân (GT) do điện thoại gửi lên máy chủ trung tâm.

### FR-TN-01 · Danh sách hồ sơ theo ngày
*Là người tiếp nhận, tôi muốn xem hồ sơ điện thoại gửi theo từng ngày, lọc theo nhóm và người gửi, để biết hồ sơ nào cần kiểm.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột trái: ô **Tìm theo mã** (mọi ngày), lọc **Người làm**, ô chọn ngày (*ngày · số hồ sơ*).
  - Nút lọc nhóm kèm số: *Tất cả*, *Đang nhận ảnh*, *Cần kiểm mã*, *Lỗi*, *Cảnh báo*, *Chờ chuyển*, *Trùng*, *Đã chuyển*.
  - Hồ sơ cần kiểm xếp đầu; mỗi hồ sơ ghi mã, số trang GCN / GT (số lạ tô cam), thôn, giờ, người gửi.
  - Điện thoại gửi hồ sơ mới thì danh sách tự cập nhật, không cần F5.

### FR-TN-02 · Kiểm và sửa mã hồ sơ
*Là người tiếp nhận, tôi muốn sửa mã hồ sơ ngay cạnh ảnh bìa, để mã khớp GCN trước khi OCR.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Khung chi tiết có ô mã, **Lưu mã** / **Xác nhận**; Enter lưu rồi sang hồ sơ kế tiếp còn thiếu mã.
  - Hồ sơ cần kiểm hiện *Mã đọc từ bìa:* (máy chủ đọc bằng RapidOCR); bấm mã để điền.
  - Hồ sơ đã chuyển chỉ hiện mã, không sửa.
  - Quy tắc dạng mã: xem 06-quy-tac-nghiep-vu.md.

### FR-TN-03 · Sửa trang ảnh
*Là người tiếp nhận, tôi muốn xoay, cắt, đổi loại, dời, thay hay xóa từng trang, để PDF ghép ra đúng thứ tự GCN rồi GT.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **Sửa trang** (hoặc chuột phải vào ảnh) có: *Khoanh vùng mã*, *Chỉnh 4 góc*, *Lấy lại ảnh gốc*, xoay, *Chuyển sang GCN / GT*, *Dời lên trước* / *Dời ra sau*, *Đổi chỗ cả nhóm GCN ↔ GT*, *Thay bằng file…*, *Thêm trang GCN / GT từ file…*, *Xóa trang*.
  - Xoay ở hồ sơ chưa chuyển lưu luôn trên máy chủ; hồ sơ đã chuyển / đã hủy chỉ xoay để xem.
  - Khung ảnh có phóng, kéo, lật trang, toàn màn hình như Rà soát OCR.

### FR-TN-04 · Quyền trên hồ sơ của người khác
*Là nhân viên cùng địa bàn, tôi muốn xem và sửa hồ sơ đồng nghiệp gửi nhưng không xóa được, để làm thay khi cần mà không mất dữ liệu của họ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (24/11/2026)
- Tiêu chí:
  - Người có quyền sửa ở địa bàn sửa mã, trang, ảnh và chuyển được hồ sơ của mọi người.
  - **Hủy hồ sơ** (FR-TN-09) và **Thu hồi** (FR-TN-08) chỉ người gửi và quản trị viên; hồ sơ người khác thì nút mờ, rê chuột thấy lý do.
  - **Dọn ảnh cũ…** (FR-TN-10) chỉ dọn hồ sơ của mình (quản trị viên: mọi hồ sơ).

### FR-TN-05 · Tự coi hồ sơ là chụp xong
*Là người chụp hồ sơ, tôi muốn không phải bấm Hoàn tất, để chụp nhanh hơn.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (20/11/2026)
- Tiêu chí:
  - Hồ sơ 2 phút không nhận ảnh mới thì được coi là chụp xong và chuyển được.
  - Hồ sơ vừa nhận ảnh trong 2 phút nằm ở nhóm *Đang nhận ảnh*.

### FR-TN-06 · Gom hồ sơ trùng mã
*Là người tiếp nhận, tôi muốn thấy riêng các hồ sơ trùng mã, để xử lý trước khi chuyển OCR.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Hồ sơ trùng mã nằm trong thư mục **Trùng** ở đầu danh sách (đóng sẵn, kèm số).
  - Sửa mã cho hết trùng thì hồ sơ ra khỏi thư mục.

### FR-TN-07 · Chuyển vào OCR
*Là người tiếp nhận, tôi muốn chuyển các hồ sơ đã kiểm sang luồng OCR bằng một nút, để quản trị viên chạy Bước 4.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút ghi số hồ sơ sẽ chuyển (*Chuyển N hồ sơ vào OCR*); không có gì thì *Chưa có hồ sơ chờ chuyển*.
  - Hộp hỏi lại có ô tích **Chuyển cả hồ sơ chưa kiểm mã** (mặc định không tích).
  - Khi chuyển, máy chủ ghép PDF GCN / GT của từng hồ sơ và xếp việc OCR mỗi thôn cho máy thợ.

### FR-TN-08 · Thu hồi hồ sơ đã chuyển
*Là người gửi hồ sơ, tôi muốn kéo một hồ sơ đã chuyển về lại, để sửa khi phát hiện sai.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **Thu hồi** đưa hồ sơ về *Chờ chuyển* (hỏi lại trước).
  - Hồ sơ đã OCR thì các dòng rà soát của mã đó được đặt *Loại bỏ*; nhật ký ghi nguồn *Thu hồi*.

### FR-TN-09 · Hủy hồ sơ
*Là người gửi hồ sơ, tôi muốn hủy hồ sơ chụp nhầm hay chụp thừa, để nó không bị chuyển vào OCR.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Hủy hồ sơ** ở khung chi tiết hỏi lại trước (*Hủy hồ sơ … (thôn)? Hồ sơ sẽ không được chuyển / OCR.*).
  - Chỉ người gửi và quản trị viên hủy được (FR-TN-04); người khác bị máy chủ từ chối.
  - Hồ sơ đã chuyển vào OCR không hủy được (máy chủ báo *Hồ sơ đã chuyển vào OCR — không hủy được.*); muốn bỏ thì **Thu hồi** trước (FR-TN-08).
  - Hủy không xóa hồ sơ khỏi máy chủ: hồ sơ sang trạng thái đã hủy, nhật ký ghi `huy` kèm trạng thái trước; hồ sơ đã hủy chỉ xoay ảnh để xem (FR-TN-03). Hủy lại hồ sơ đã hủy thì không làm gì.

### FR-TN-10 · Dọn ảnh cũ
*Là người tiếp nhận, tôi muốn bỏ ảnh từng trang của hồ sơ đã xong từ lâu, để kho ảnh trên máy chủ không đầy.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Lệnh **Dọn ảnh cũ…** (menu thêm của trang, cần quyền sửa địa bàn) hỏi lại trước: dọn ảnh trang của hồ sơ đã chuyển / đã hủy **hơn 30 ngày**; PDF đã ghép và kết quả OCR vẫn giữ.
  - Chỉ dọn hồ sơ của chính mình (quản trị viên: mọi hồ sơ của địa bàn) — FR-TN-04.
  - Hồ sơ vẫn còn trong danh sách (mã, thôn, ngày, lần chuyển); hồ sơ đã dọn ảnh **không thu hồi được nữa**.
  - Ảnh còn dùng ở chỗ khác (ví dụ GT đã chép sang hồ sơ khác — FR-DT-07) thì giữ; mốc dọn không được là ngày chưa tới.
  - Mỗi lần dọn ghi một dòng nhật ký `don_anh` kèm số hồ sơ, số trang, số tệp đã xóa.

### FR-TN-11 · Chế độ tripod chụp từ máy tính
*Là người tiếp nhận, tôi muốn đặt điện thoại lên giá và bấm chụp từ bàn phím máy tính, để chụp nhiều hồ sơ liên tục.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Điện thoại cùng tài khoản bật tripod thì đầu trang có dải *Tripod* với ô thôn + **Hồ sơ mới**.
  - Hồ sơ đang chụp có **Chụp GCN** (F8), **Chụp GT** (F9), **Chụp lại**; ảnh về ngay trên trang.

### FR-TN-12 · Cắt giấy và làm rõ màu khi ghép PDF
*Là quản trị viên, tôi muốn máy chủ cắt sát tờ GCN và làm rõ màu khi ghép PDF, để PDF gọn và dễ đọc hơn.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm** (tắt mặc định — biến `MAY_CHU_CAT_GIAY`, `MAY_CHU_LAM_RO_PDF`; chưa đo trên ảnh điện thoại thật)
- Tiêu chí:
  - Bật biến thì PDF ghép lúc chuyển dùng trang đã cắt / làm rõ; tắt thì giữ ảnh như cũ.

### FR-TN-13 · Hoàn tác và lịch sử ở Tiếp nhận
*Là người tiếp nhận, tôi muốn xem ai đã sửa mã / trang của hồ sơ và hoàn tác, để sửa nhầm không mất dấu.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-11)
- Tiêu chí (đề xuất): mỗi hồ sơ có lịch sử thao tác (sửa mã, sửa trang, chuyển, thu hồi) kèm người, giờ; hoàn tác được thao tác gần nhất.

---

## 4. Trang điện thoại (`DT`)

Trang `/lam-viec/chup` của bản web (không thanh bên), mở bằng camera thường khi quét mã **Ghép điện thoại**. Dành cho máy chưa có app Bá Nin Quét (iPhone).

### FR-DT-01 · Vào trang bằng mã ghép
*Là người chụp hồ sơ, tôi muốn quét mã QR bằng camera thường là vào được, để không cần cài app.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm** (chưa thử trên iPhone thật)
- Tiêu chí:
  - Mã của trang Tiếp nhận mở sẵn mục *Hồ sơ*; mã của trang Nhập đơn mở mục *CCCD, ký*.
  - Phiên giữ trong thẻ (F5 còn, đóng thẻ là hết); mã bị bỏ khỏi địa chỉ ngay sau khi dùng.
  - Năm mục: *Hồ sơ*, *CCCD, ký*, *Chỉ in CCCD* (30/12/2026, #1767 — chụp hai mặt in A4, không cần đơn), *Ký bù*, *Tripod*.

### FR-DT-02 · Chụp hồ sơ GCN / GT
*Là người chụp hồ sơ, tôi muốn chụp GCN và GT của một hồ sơ trên điện thoại rồi gửi lên, để trang Tiếp nhận có ngay.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Chọn **Thôn** (nhớ trên máy), **Hồ sơ mới**, **Nhập mã** / **Sửa mã**; thẻ GCN và GT (thẻ) ghi số trang; **Ảnh** (chọn nhiều) + **Chụp**.
  - Chạm ảnh nhỏ có *Chụp lại* / *Xóa trang*; **Chụp bổ sung hồ sơ khác** liệt kê hồ sơ hôm nay chưa chuyển.
  - Ảnh được cắt ngay trên điện thoại trước khi gửi.

### FR-DT-03 · Không mất ảnh khi mất mạng
*Là người chụp hồ sơ, tôi muốn ảnh chưa gửi được giữ lại và tự gửi khi có mạng, để mất sóng giữa buổi không phải chụp lại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (28/11/2026, kế hoạch cải thiện CN-7)
- Tiêu chí:
  - Ảnh vào hàng đợi trong trình duyệt **trước** khi gửi, gửi lần lượt theo thứ tự chụp; vẫn chụp tiếp trong lúc gửi.
  - Mất mạng / máy chủ bận thì giữ ảnh, hiện số ảnh đang chờ; gửi xong mới xóa.
  - Ảnh chờ gắn Gmail người chụp, giữ tối đa 24 giờ; xóa khi bấm Bỏ, khi người khác đăng nhập, khi đăng xuất.

### FR-DT-04 · Chụp CCCD và ký vào đơn đang mở
*Là người nhập đơn, tôi muốn người dân chụp hai mặt CCCD và ký trên điện thoại, để đơn trên máy tính có ngay ảnh thẻ và chữ ký.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm** (mới thử trên trình duyệt cỡ điện thoại với dữ liệu giả, chưa thử trên điện thoại thật)
- Tiêu chí:
  - Mục *CCCD, ký* ghi *Đơn đang mở* + họ tên; ba thẻ Mặt trước, Mặt sau, Chữ ký kèm nhãn (*Chưa có* / *Đã cắt thẻ* / *Chưa cắt được thẻ* / *Đã ký*).
  - **Ký** mở khung ký toàn màn hình (**Thôi**, Hoàn tác, Xóa hết, **Gửi chữ ký**).
  - Ảnh CCCD / chữ ký không ghi log, không nhớ ở trình duyệt.

### FR-DT-05 · Ký bù trên điện thoại
*Là người nhập đơn, tôi muốn người dân ký sau vào đơn đã lưu chưa ký, để không phải in lại đơn.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Mục *Ký bù* liệt kê đơn đã lưu chưa ký (có ô tìm); chạm đơn → ký → gửi thành chữ ký chờ.
  - Ở máy tính, chữ ký chờ được ghép vào đơn bằng *Ghép chữ ký* (FR-ND-09).

### FR-DT-06 · Bật tripod từ trình duyệt điện thoại
*Là người tiếp nhận, tôi muốn dùng trình duyệt điện thoại làm máy chụp tripod, để dùng được cả khi không có app.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Mục *Tripod* có khung camera trực tiếp, **Bật tripod** / **Tắt tripod**.
  - Đang bật thì máy tính bấm chụp được (FR-TN-11, FR-ND-05).

### FR-DT-07 · Dùng giấy tờ tùy thân của hồ sơ khác
*Là người chụp hồ sơ, tôi muốn dùng lại ảnh GT đã chụp ở hồ sơ khác, để không chụp lại thẻ của cùng một người.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm** (cùng mục *Hồ sơ* của trang điện thoại, chưa thử trên iPhone thật)
- Tiêu chí:
  - Ở mục *Hồ sơ* của trang `/lam-viec/chup`, hồ sơ đang chụp mà chưa có trang GT thì thẻ GT có nút **Dùng GT của hồ sơ khác**; bấm mở danh sách hồ sơ **cùng địa bàn, cùng ngày**, chưa hủy, có trang GT (mới nhất trước).
  - Chọn một hồ sơ thì mọi trang GT của hồ sơ nguồn được chép sang hồ sơ đang chụp, giữ thứ tự và độ xoay (ảnh dùng chung trong kho, không gửi lại); gửi lại do mất mạng không chép lần hai.
  - Trang Tiếp nhận trên máy tính không có nút này; app Bá Nin Quét Android dùng cùng tuyến máy chủ (ngoài phạm vi tài liệu này).

---

## 5. Chạy bước Excel (`EX`)

Trang mặc định `/lam-viec/`. Bước 1 chạy ngay trên máy chủ trung tâm; Bước 2 tự chạy sau Bước 1. Bước 0 (Kiểm tra) đã bỏ khỏi giao diện 28/11/2026, chỉ còn chạy bằng dòng lệnh. Quy tắc phân loại thửa: xem 06-quy-tac-nghiep-vu.md.

### FR-EX-01 · Tải file Excel của tổ lên máy chủ
*Là cán bộ địa chính, tôi muốn tải file Excel của tổ dân phố lên, để chạy phân loại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Tải Excel TDP lên** nhận `.xlsx` / `.xlsm` / `.xls`, kéo thả hoặc chọn nhiều file.
  - Trùng tên file đã có thì hỏi: **Không tải** / **Chỉ tải file chưa có** / **Thay file cũ**.

### FR-EX-02 · Chạy Bước 1 Phân loại
*Là cán bộ địa chính, tôi muốn gộp, lọc, phân loại thửa từ file của tổ, để có danh sách phân loại làm căn cứ cho mọi bước sau.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô *File TDP mới* bắt buộc; *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* để trống được (gợi ý ở dấu **?**).
  - Trang không có ô phiên: máy chủ dùng phiên Bước 1 mới nhất của địa bàn; chưa có thì tạo `buoc_1`.
  - Phường có danh sách riêng của từ hai tổ thì có ô **Tổ dân phố**; chưa chọn thì **▶ Chạy** khóa, không tự chọn thay.
  - Đã có kết quả thì khung vàng báo *sẽ bị ghi đè*; mọi cảnh báo gom một khung, mỗi câu một dòng.
  - Nút **▶ Chạy** đang khóa thì lý do ghi ngay cạnh nút.

### FR-EX-03 · Tách danh sách theo thôn / thôn cũ
*Là cán bộ địa chính, tôi muốn tách danh sách phân loại thành mỗi thôn một file, để giao cho từng thôn.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Chế độ *Tách theo thôn* / *Tách theo thôn cũ* không có ô file; có ô **Lọc theo chủ** (*Tất cả* / *Đã có chủ* / *Cần quy chủ*).
  - Kết quả mỗi thôn một file, ở nhóm *Theo thôn* / *Theo thôn cũ* của bảng kết quả.
  - Hai chế độ tách không chạy Bước 2.

### FR-EX-04 · Bước 2 tự cập nhật sổ theo dõi
*Là cán bộ địa chính, tôi muốn sổ theo dõi tự thêm thửa mới sau mỗi lần phân loại, để không phải chạy thêm bước.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (16/11/2026)
- Tiêu chí:
  - Cho Bước 1 *Phân loại* xong không lỗi, thì máy chủ tự xếp Bước 2 (người xếp = người đã chạy Bước 1).
  - Bước 2 thêm thửa của phiên vào sổ; **dữ liệu nhập tay trong sổ giữ nguyên**.
  - Câu xong ghi số thửa tạo / thêm và số dòng xung đột nguồn.

### FR-EX-05 · Theo dõi và dừng lần chạy
*Là cán bộ địa chính, tôi muốn xem log khi đang chạy và dừng được, để không phải chờ một lần chạy sai.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Đang chạy: khung *Đang chạy … trên máy chủ* kèm thời gian, **Log** tự cập nhật.
  - **⏹ Dừng** → **Xác nhận dừng**: bỏ kết quả lần chạy, danh sách phân loại giữ như trước.
  - Log có lọc *Chỉ cảnh báo & lỗi* và **⬇ Tải log (.txt)**.

### FR-EX-06 · Xem và tải kết quả Bước 1
*Là cán bộ địa chính, tôi muốn tải file kết quả và xem các lần đã chạy, để kiểm và lưu trữ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng *Kết quả Bước 1 trên máy chủ* có cột *Nhóm* (lọc được), tên file, nút **Tải về**; file phân loại tải về là bản đã phủ quy chủ.
  - Bảng *Bước 1 và Bước 2 đã chạy trên máy chủ* liệt kê các lần chạy.
  - File trên máy chủ bị người khác thay trong lúc chạy thì kết quả ghi sang tên khác, không đè.

### FR-EX-07 · Danh sách hồ sơ đã làm (Biểu 1) của địa bàn
*Là cán bộ địa chính, tôi muốn giữ một danh sách hồ sơ đã làm trên máy chủ, để Bước 1, Bước 4, Bước 5 và Rà soát cùng bỏ qua các hồ sơ đó.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Chọn file Excel ở ô *Tổng hợp thửa đã xử lý* rồi **Lưu làm danh sách đã làm của địa bàn** → **Xác nhận lưu** (cần quyền sửa).
  - Danh sách dùng chung cho Bước 1, Bước 4 (không OCR), Bước 5 (không xuất) và trang Rà soát OCR.
  - Quy tắc nhận diện hồ sơ đã làm: xem 06-quy-tac-nghiep-vu.md.

### FR-EX-08 · Mở danh sách phân loại trên Google Sheets
*Là cán bộ địa chính, tôi muốn mở danh sách phân loại dạng chỉ xem và chia sẻ cho người khác, để kiểm nhanh không cần tải file.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Mở danh sách phân loại** chỉ hiện khi đã có kết quả; mở Google Sheet cố định của phiên, đã phủ quy chủ và đánh dấu thửa đã nộp hồ sơ.
  - Máy chủ tự cập nhật Sheet 5 phút một lần.
  - **Chia sẻ** nhận Gmail người xem; người đó chỉ xem được.
  - Mở Sheet chỉ cần quyền xem địa bàn (Gmail người bấm được quyền xem Sheet); xem / thêm / bỏ người được chia sẻ cần quyền sửa.

### FR-EX-09 · Tách theo tổ ngay trên trang
*Là cán bộ địa chính, tôi muốn chạy tách theo tổ khác ngay trên trang, để không phải nhờ chạy dòng lệnh.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-4)
- Tiêu chí (đề xuất): tham số tách theo tổ có ô trên trang Chạy bước Excel, chạy được bằng nút **▶ Chạy**.

---

## 6. Chạy bước OCR (`OCR`)

Trang `/lam-viec/luong_ocr`. Bước 4 chạy ở máy thợ; chỉ quản trị viên bấm chạy. Bước 5 làm ở trang Rà soát OCR (mục 8).

### FR-OCR-01 · Đưa hồ sơ quét lên máy chủ
*Là nhân viên, tôi muốn đưa thư mục PDF / ảnh hồ sơ quét lên máy chủ, để hồ sơ không qua trang Tiếp nhận vẫn OCR được.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Hộp *Đưa hồ sơ quét lên* có **Chọn thư mục** / **Chọn file** / **Chọn file ZIP**; ô *Loại* (*Hồ sơ GCN* / *Đơn ĐKĐĐ đã ký*), ô *Đơn vị (thôn)*.
  - ZIP tối đa 300 MB, máy chủ giải nén an toàn, chỉ lấy PDF / ảnh; file trong ZIP bị bỏ qua hiện ở khung vàng.
  - File lớn hơn 60 MB báo đỏ, máy chủ không nhận.
  - Người không phải quản trị viên vẫn đưa hồ sơ lên được.

### FR-OCR-02 · OCR theo thôn với ô tình trạng
*Là quản trị viên, tôi muốn chọn thôn cần OCR và thấy ngay còn bao nhiêu hồ sơ chờ, để biết lần chạy này làm gì.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô **Thôn cần OCR** (phường: *TDP cần OCR*) đồng bộ với ô Thôn / TDP đầu trang; chưa chọn thì **▶ Chạy** khóa, cạnh nút ghi *Chọn thôn cần OCR.*
  - Ô số: *Hồ sơ*, *Đã OCR*, *Chưa OCR xong*, *Đã làm (Biểu 1)*, *Có PDF mới*, *Chờ OCR* và câu "lần này OCR …".
  - Mỗi thôn một phiên lâu dài gom mọi lần tải thêm (quy tắc mã phiên: xem 06-quy-tac-nghiep-vu.md).

### FR-OCR-03 · Chế độ OCR mới và tùy chọn
*Là quản trị viên, tôi muốn chỉ OCR hồ sơ mới hoặc hồ sơ chưa xong, để không tốn hạn mức cho hồ sơ đã đọc.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - *OCR mới* chỉ đọc hồ sơ chưa OCR và hồ sơ chưa OCR xong, nối dòng vào bảng rà soát.
  - **Tùy chọn**: *Hồ sơ xử lý song song* (1–16), *Tự xếp hồ sơ vào thư mục riêng*, *Ép chạy lại* (kết quả và bảng cũ cất lại, không xóa), *Kể cả hồ sơ đã làm (Biểu 1)*, **OCR lại hồ sơ chọn**, chia việc cho nhiều máy thợ.
  - Đang tích ép chạy lại thì nút ghi "Tùy chọn · ép chạy lại", tô đậm.

### FR-OCR-04 · OCR đơn đăng ký chưa có GCN
*Là quản trị viên, tôi muốn OCR đơn đã ký + CCCD của thửa chưa có GCN, để đưa chúng vào rà soát và báo cáo như hồ sơ GCN.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm** (mới kiểm trên dữ liệu giả, chưa chạy với đơn ĐKĐĐ thật)
- Tiêu chí:
  - Chế độ *OCR đơn ĐKĐĐ (chưa có GCN)*: mỗi hồ sơ một thư mục con; phiên đơn riêng của thôn.
  - Địa bàn chưa khai mã xã (5 chữ số) thì khung đỏ kèm cách khai; mã hồ sơ đặt theo mã xã, tờ, thửa (xem 06-quy-tac-nghiep-vu.md).
  - File không thuộc thư mục hồ sơ nào bị bỏ qua, có khung vàng báo số file.

### FR-OCR-05 · Chỉ tạo lại bảng rà soát
*Là nhân viên, tôi muốn dựng lại bảng rà soát từ kết quả OCR đã có, để sửa bảng hỏng mà không tốn hạn mức.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Chọn *Phiên cần dựng lại bảng rà soát* → **▶ Chạy**: bảng mới đặt tên theo giờ, bảng cũ để nguyên.
  - Không gọi model OCR; người không phải quản trị viên cũng chạy được.

### FR-OCR-06 · Chỉ quản trị viên chạy OCR
*Là quản trị viên, tôi muốn chỉ tôi bấm chạy OCR trên máy thợ của tôi, để kiểm soát hạn mức model OCR.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (18/11/2026)
- Tiêu chí:
  - Người không phải quản trị viên không có **Tùy chọn** / **▶ Chạy** ở chế độ OCR; chỗ đó ghi *Chạy OCR: nhờ quản trị viên*.
  - Quản trị viên thấy dòng máy thợ nhận việc (*… — máy này*) và trạng thái 9router trên máy đó; chưa có máy thợ chạy thì **▶ Chạy** khóa kèm câu của máy chủ.
  - Không máy thợ nào hỏi việc thì người thường thấy *Máy thợ đang tắt — nhờ quản trị viên bật*.

### FR-OCR-07 · Theo dõi việc ở máy thợ
*Là nhân viên, tôi muốn xem tiến độ, nhật ký và hủy việc OCR, để biết khi nào có kết quả rà soát.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng *Việc ở máy thợ*: trạng thái, phần trăm, **Hủy** với việc đang mở, **Nhật ký** (tự cập nhật mỗi 3 giây khi mở).
  - Log Bước 4 gom theo hồ sơ (x/y trang, trang lỗi); có lọc *Chỉ cảnh báo & lỗi* và **⬇ Tải log (.txt)**.

### FR-OCR-08 · Tiền xử lý ảnh điện thoại khi tin cậy thấp
*Là quản trị viên, tôi muốn máy tự thử xoay / tăng tương phản ảnh mờ trước khi đọc, để giảm hồ sơ đọc sai mã.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-10)
- Tiêu chí (đề xuất): chỉ chạy khi điểm tin cậy thấp; đo trên bộ chuẩn trước khi bật mặc định.

---

## 7. Rà soát OCR (`RS`)

Trang `/lam-viec/ra_soat_ocr`. Bắt buộc giữa Bước 4 và Bước 5: máy chỉ hỗ trợ đọc, mọi giá trị vào báo cáo phải qua người rà soát theo ảnh. Quy tắc giá trị từng cột: xem 06-quy-tac-nghiep-vu.md.

### FR-RS-01 · Chọn phiên, hồ sơ, dòng
*Là người rà soát, tôi muốn chọn phiên → hồ sơ → dòng và thấy mức độ vấn đề, để làm lần lượt từ chỗ nặng nhất.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Hàng trên: phiên (có ô chọn bảng khi phiên có từ hai bảng), **Hồ sơ** (chấm màu nặng nhất, số dòng, đã kiểm x/n), **Dòng**.
  - Chấm màu: đỏ thiếu tài liệu / không đọc được; xanh GCN–thẻ không khớp hoặc chuyển quyền; vàng thiếu trường / đọc mờ.
  - Thanh trạng thái *x/n* và ba số đã kiểm / loại bỏ / chưa kiểm; nút cam *N vấn đề* liệt kê vấn đề máy phát hiện.

### FR-RS-02 · Đối chiếu ảnh ngay cạnh form
*Là người rà soát, tôi muốn bấm vào ô của form là ảnh tự tới đúng chỗ, để đối chiếu nhanh.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Khung ảnh gồm mọi trang GCN rồi thẻ; nút **GCN** / **GT (thẻ)** nhảy tới loại giấy.
  - Phóng quanh con trỏ, kéo, lật trang, xoay, vừa khung, phủ cửa sổ (M), toàn màn hình (F).
  - Bấm ô form: ảnh sang trang có giá trị và phóng tới đó — **khung đỏ** khi máy tìm được chữ, **dải vàng** khi chỉ ước lượng.
  - **Văn bản** (T) mở bảng thông tin đọc được trên trang; bấm một dòng là chép.

### FR-RS-03 · Sửa một dòng trên form có danh mục
*Là người rà soát, tôi muốn sửa ô bằng danh mục chọn sẵn và được chặn khi gõ sai dạng, để giá trị vào báo cáo đúng mẫu.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô có danh mục (loại đất, nguồn gốc, địa chỉ thửa đất, pháp nhân, vai trò, lý do thay đổi) chọn được và gõ được giá trị khác rồi Enter.
  - Đổi loại đất thì ô nguồn gốc cùng cặp tự chọn theo quy tắc (xem 06-quy-tac-nghiep-vu.md).
  - Ô diện tích nhận `12.5` hay `12,5` như nhau: dấu phẩy tự đổi thành dấu chấm (từ 21/11/2026); có cả hai dấu (`1.234,5`, `1,234.5`) thì dấu đứng sau cùng là phần thập phân, dấu kia là nhóm nghìn.
  - Diện tích không phải số (hoặc số âm) thì máy chủ báo *Chưa lưu — ô diện tích sai: …* và không ghi; các ô đã gõ còn trên form.
  - Ngày sinh gõ / dán kiểu nào cũng chuẩn hóa thành `dd/mm/yyyy`; ô CCCD chọn được **Chết**; ngày cấp GCN là ô lịch.

### FR-RS-04 · Đặt trạng thái và lưu
*Là người rà soát, tôi muốn đặt Đã kiểm / Loại bỏ và lưu từng dòng bằng phím, để rà nhanh.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ba trạng thái *Chưa kiểm* / *Đã kiểm* / *Loại bỏ*; Alt+1 / Alt+2 / Alt+3.
  - **Lưu** (Ctrl+Enter), **Lưu và sang dòng kế** (Ctrl+Shift+Enter); không có gì đổi thì báo "Không có gì thay đổi."
  - Trạng thái ngoài ba giá trị bị máy chủ từ chối.
  - Rà xong hết thì trang ghi *Đã rà soát xong N/N dòng*.

### FR-RS-05 · Thêm dòng chép
*Là người rà soát, tôi muốn thêm dòng cho người thứ hai cùng thửa hay thửa thứ hai cùng người, để không bỏ sót người / thửa máy không tách ra.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **➕ Thêm dòng chép** tạo dòng mới chép đủ mọi ô đang hiện (cả ô chưa Lưu), cùng hồ sơ và ảnh, *Chưa kiểm*, ghi chú *Chép từ dòng …*, rồi chuyển sang dòng đó.

### FR-RS-06 · Xóa dòng thừa
*Là người rà soát, tôi muốn xóa hẳn dòng trùng, để báo cáo không có dòng thừa.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **🗑** → **Xóa dòng này**; bảng được sao lưu trước; dòng xóa không vào Bước 5.
  - Không xóa được dòng máy đọc cuối cùng của hồ sơ và dòng chờ của hồ sơ lỗi — nút khóa, ghi lý do.
  - Muốn giữ dấu vết thì đặt *Loại bỏ* thay vì xóa.

### FR-RS-07 · Chế độ Bảng cho cả hồ sơ
*Là người rà soát, tôi muốn sửa mọi dòng của một hồ sơ trong một lưới, để làm hồ sơ nhiều người / nhiều thửa nhanh hơn.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (18/11/2026)
- Tiêu chí:
  - **Chuyển sang Bảng**: lưới kiểu Excel (Enter / mũi tên, Ctrl+D, kéo chép), cột STT + ID ghim trái.
  - **Lưu, Đã kiểm cả hồ sơ** một lần; **Đồng bộ thửa**; trình duyệt nhớ chế độ đang dùng.

### FR-RS-08 · Không mất phần đang gõ
*Là người rà soát, tôi muốn phần đang gõ dở còn khi đổi dòng, tải lại hay lỡ rời trang, để không phải gõ lại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (nhớ qua tải lại từ 28/11/2026, CN-9)
- Tiêu chí:
  - Đổi dòng thì phần đã gõ cất theo dòng; nhãn dòng có *✎ chưa lưu*.
  - Rời trang / F5 / đóng tab khi còn ô chưa lưu thì hỏi lại trước.
  - Lỡ tải lại thì mở lại ô đang gõ, báo *Đã khôi phục các ô đang sửa dở*, có nút **Bỏ nháp**; nháp gắn theo người đăng nhập.
  - Người khác sửa bảng, đổi bộ lọc, đổi bên form / ảnh không xóa ô đang gõ.

### FR-RS-09 · Biết ai đang làm hồ sơ nào
*Là người rà soát, tôi muốn thấy đồng nghiệp đang mở hồ sơ nào, để không rà trùng.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (20/11/2026)
- Tiêu chí:
  - Trang báo hồ sơ + dòng mình đang mở; hiện hình tròn chữ cái đầu tên người khác ở nhãn *Phiên* và *Hồ sơ* (kiểu Google Docs).

### FR-RS-10 · Lịch sử từng ô và khôi phục
*Là người rà soát, tôi muốn xem ai đã sửa ô nào và khôi phục giá trị cũ hay dòng đã xóa, để sửa nhầm lấy lại được.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (23/11/2026)
- Tiêu chí:
  - Nút *Lịch sử* mở khung ba thẻ: *Dòng này* · *Cả hồ sơ* · *Dòng đã xóa*.
  - Mỗi lượt ghi: người (hoặc *Máy thợ* / *Máy chủ*), nguồn (*Sửa tay*, *Máy đọc*, *Gộp bảng*, *Nhập đơn*, *Thu hồi*…), giờ, ô cũ → mới.
  - Khôi phục được một ô, một lượt, hoặc thêm lại dòng đã xóa.

### FR-RS-11 · Bộ lọc dòng
*Là người rà soát, tôi muốn chỉ thấy dòng chưa kiểm hay dòng thiếu trường chính, để tập trung vào chỗ cần làm.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Bộ lọc**: *Trạng thái* (mặc định chỉ *Chưa kiểm*), *Mã hồ sơ*, *Chỉ dòng thiếu C/D/I/J*.
  - Đổi lọc không ghi gì.

### FR-RS-12 · Nhận diện hồ sơ đã làm
*Là người rà soát, tôi muốn biết dòng nào thuộc hồ sơ đã làm (Biểu 1), để không mất công rà dòng sẽ không vào báo cáo.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng đối chiếu danh sách đã làm của địa bàn (FR-EX-07); dòng thuộc hồ sơ đã làm mang nhãn *Hồ sơ đã làm*.
  - Máy không tự đặt *Loại bỏ* — người kiểm quyết.

### FR-RS-13 · Chia phiên cho nhiều người và gộp bảng trả về
*Là quản trị viên, tôi muốn chia một phiên rà soát thành nhiều phần cho nhiều người làm ngoài hệ thống rồi gộp lại, để rà nhanh khi có nhiều người.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm** (chưa dùng với phiên thật)
- Tiêu chí:
  - **Chia**: chọn *Chia thành … phần*, mặc định chia đều theo số dòng, đổi phần từng hồ sơ được (*Không giao*); tải ZIP mỗi phần.
  - **Gộp**: chọn bảng `.xlsx` trả về; máy so ba chiều theo ID dòng (bản gốc lúc chia · bảng chính · bảng trả về), tự gộp chỗ không đụng nhau, người chọn tay chỗ xung đột rồi Ghi.

### FR-RS-14 · Ghi sổ theo dõi ngay trong lúc rà soát
*Là cán bộ địa chính, tôi muốn sổ theo dõi tự đánh dấu hồ sơ đã thu khi rà soát xong, để không phải chờ Bước 5.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Lưu dòng *Đã kiểm* / *Loại bỏ* thì máy chủ hẹn ghi sổ nền (gom nhiều lần lưu); lưu trả kèm câu ghi sổ.
  - Chỉ ghi cho hồ sơ đã rà soát hết dòng (xem 06-quy-tac-nghiep-vu.md).

### FR-RS-15 · Tô ô cần xem theo độ tin cậy từng trường
*Là người rà soát, tôi muốn máy tô riêng ô có khả năng sai, để không phải rà mọi ô như nhau.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** (kế hoạch cải thiện CN-8)
- Tiêu chí (đề xuất): đối chiếu từng trường giữa model OCR và RapidOCR; ngưỡng theo trường học từ lịch sử sửa; trường định danh dùng ngưỡng chặt hơn; người vẫn là người chốt.

---

## 8. Báo cáo Bước 5 và bàn giao (`BC`)

Hộp **Báo cáo Bước 5** của trang Rà soát OCR (từ 24/11/2026). Quy tắc dòng đạt chuẩn, cột BIEU 01: xem 06-quy-tac-nghiep-vu.md.

### FR-BC-01 · Xuất báo cáo của một phiên
*Là cán bộ địa chính, tôi muốn xuất báo cáo thu thập theo mẫu BIEU 01 từ bảng đã rà, để nộp Văn phòng đăng ký.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Hộp hiện ba số Đã kiểm / Chưa kiểm / Loại bỏ, *Hồ sơ chưa kiểm hết*, *Đã bàn giao*, *Chờ bàn giao*.
  - Ô *Chế độ xuất* mặc định **Chỉ xuất khi mọi dòng đạt chuẩn** (khác mặc định thì phải chọn *Tách: dòng chưa đạt sang sheet riêng*); máy chủ cũng coi thiếu tham số là chế độ này.
  - Cho còn dòng chưa đạt chuẩn và chế độ mặc định, thì hộp báo trước số dòng theo thôn và việc xuất dừng, không tạo file; chế độ *Tách* xuất phần đạt chuẩn, dòng chưa đạt sang sheet *Chưa đạt chuẩn*.
  - Xuất báo cáo cần quyền sửa địa bàn; xem danh sách và tải báo cáo chỉ cần quyền xem.
  - Báo cáo xuất xong có trong bảng báo cáo, tải được; lượt tải ghi nhật ký.
  - Hồ sơ đã làm (Biểu 1) không vào BIEU 01.

### FR-BC-02 · Báo cáo gom cả xã
*Là cán bộ địa chính, tôi muốn gom nhiều thôn vào một báo cáo, để nộp một lần cho cả xã.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô *Báo cáo của*: *Phiên này* (mặc định) / *(cả xã)*.
  - *(cả xã)*: chọn nhiều *Thôn đưa vào báo cáo gom* (mặc định mọi thôn đã OCR xong); dòng báo thôn chưa OCR xong; ô tích **Kèm đơn ĐKĐĐ (chưa có GCN) của thôn chọn**.

### FR-BC-03 · Xuất kèm hồ sơ GCN / GT
*Là cán bộ địa chính, tôi muốn tải kèm PDF hồ sơ của các dòng trong báo cáo, để bàn giao đủ giấy tờ.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô chọn: *Không xuất* (mặc định) / *Mỗi hồ sơ một thư mục* / *Chung một thư mục*.
  - Chọn khác *Không xuất* thì hiện ước cỡ gói (MB, số tệp); máy chủ chưa có tệp nào thì báo trước.
  - Gói tải bằng vé một lần (ZIP).

### FR-BC-04 · Thông báo kết quả đăng ký đất đai
*Là cán bộ địa chính, tôi muốn in Thông báo kết quả cho mọi hồ sơ đơn của báo cáo, để UBND xã ký gửi người dân.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Chỉ có ở phiên đơn ĐKĐĐ; tích *Kèm Thông báo kết quả đăng ký đất đai* → nhập *Số thông báo bắt đầu* + *Ngày thông báo*.
  - Mỗi hồ sơ đơn một thông báo, gộp một file Word; hàng báo cáo có nút **Thông báo** để tải.

### FR-BC-05 · Sổ bàn giao
*Là cán bộ địa chính, tôi muốn đánh dấu báo cáo đã mang đi bàn giao, để lần sau không bàn giao lại hồ sơ đó.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Xuất báo cáo **không** tính là bàn giao; phải bấm *Đánh dấu đã bàn giao* (bỏ đánh dấu được). Đánh dấu và bỏ đánh dấu cần quyền sửa địa bàn; xem tình trạng bàn giao chỉ cần quyền xem.
  - Đánh dấu thì mọi hồ sơ có dòng trong BIEU 01 của báo cáo vào sổ bàn giao của địa bàn.
  - Ô *Đánh dấu đã bàn giao khi xuất xong* (29/11/2026, mặc định tắt): người xuất tự chọn khi xuất ngay lúc mang đi bàn giao — máy chủ đánh dấu khi báo cáo xong (ngày hôm nay, người xuất); báo cáo chưa đạt kiểm công thức hoặc không có hồ sơ thì không đánh dấu và báo lý do.
  - Bước 5 sau mặc định không xuất lại hồ sơ đã bàn giao (xem 06-quy-tac-nghiep-vu.md).
  - Trang Tiến độ thêm thanh *Bàn giao* khi địa bàn có báo cáo đã bàn giao.

### FR-BC-06 · Bàn giao tự động lên Google Drive
*Là cán bộ địa chính, tôi muốn báo cáo tự chép lên Drive, để mở được từ bất kỳ máy nào.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (24/11/2026)
- Tiêu chí:
  - Máy chủ nối Drive và báo cáo đã chép xong thì hàng báo cáo có nút **Drive** mở thư mục trên Drive.
  - Đang chép thì nhãn *Đang lên Drive n/N*; hộp tự hỏi lại mỗi 15 giây khi đang mở.

### FR-BC-07 · Bước 5 cập nhật sổ theo dõi
*Là cán bộ địa chính, tôi muốn sổ theo dõi ghi mã hồ sơ và phiên đã thu sau khi xuất báo cáo, để sổ khớp báo cáo.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bước 5 điền các cột *Hồ sơ GCN/GT*, *Phiên GCN/GT*, *Đơn ĐKĐĐ*, *Phiên ĐKĐĐ* của thửa trong sổ.
  - Thửa có hồ sơ mà danh sách phân loại không có thì thêm vào sheet *HỒ SƠ OCR*.

---

## 9. Sổ theo dõi (`STD`)

Trang `/lam-viec/so_theo_doi`. Sổ nằm trong CSDL máy chủ, nhiều người sửa cùng lúc.

### FR-STD-01 · Đọc, lọc, tìm sổ
*Là cán bộ địa chính, tôi muốn lọc thửa theo hồ sơ đã nộp và tìm theo tên không dấu, để biết thửa nào còn thiếu hồ sơ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô *Sheet* (*Thửa phân loại* / *Hồ sơ OCR*) khi sổ có sheet HỒ SƠ OCR.
  - Ô **Hồ sơ GCN/GT** và **Đơn ĐKĐĐ** (*Đã nộp* / *Chưa nộp*), tích **Một trong hai**; ô tích *Chỉ dòng có cảnh báo*.
  - Ô **Tìm Mã tờ-thửa / chủ / mã hồ sơ** không dấu (`pham van sac` ra `Phạm Văn Sắc`).
  - Lọc, sắp, phân trang 500 dòng làm ở máy chủ; đổi lọc về trang 1; bộ lọc nằm trên địa chỉ trang để chép gửi người khác.

### FR-STD-02 · Sửa cột nhập tay như Excel
*Là cán bộ địa chính, tôi muốn sửa các cột nhập tay ngay trên bảng bằng phím như Excel, để nhập nhanh.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột nhập tay có dropdown; cột từ Bước 1 và cột Kiểm tra bị khóa.
  - Enter / ↓ xuống, Shift+Enter / ↑ lên, Ctrl+D chép ô trên, Ctrl+V khối ô chép từ Excel trải sang phải và xuống.
  - Sổ còn cấu trúc cũ thì báo *Sổ còn cấu trúc cũ…* và khóa cột mới.

### FR-STD-03 · Lưu sổ an toàn khi nhiều người sửa
*Là cán bộ địa chính, tôi muốn lưu không đè ô người khác vừa sửa, để sổ không mất dữ liệu.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **Lưu vào sổ theo dõi** (Ctrl+S / Ctrl+Enter) nằm trong dải vàng *Còn N thửa chưa lưu*; lưu cả thửa đang bị lọc khuất.
  - Lưu theo từng dòng; dòng người khác vừa sửa: ô họ không đụng tới thì ghi tiếp, ô cả hai cùng sửa thì báo.
  - Sao lưu trước khi ghi; công thức Kiểm tra và dropdown giữ nguyên; xong báo *Đã lưu N thửa*.
  - Hai tab cùng Lưu thì ghi lần lượt, không mất ô của tab nào.

### FR-STD-04 · Giữ ô chưa lưu qua tải lại
*Là cán bộ địa chính, tôi muốn ô chưa lưu còn nguyên khi F5 hay sang trang khác rồi quay lại, để không mất việc.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (18/11/2026)
- Tiêu chí:
  - Ô chưa lưu, bộ lọc, trang, cột đang sắp còn nguyên; trang báo *Đã khôi phục n ô chưa lưu*.
  - Ô người khác vừa sửa trong lúc đó thì bỏ và báo số ô bỏ; đóng thẻ trình duyệt thì mất.
  - **↻** đọc lại sổ khi còn ô chưa lưu thì hỏi trước khi bỏ.

### FR-STD-05 · Xem hồ sơ từ dòng sổ
*Là cán bộ địa chính, tôi muốn mở PDF hồ sơ của thửa ngay trên sổ, để đối chiếu không phải tìm file.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột **Xem hồ sơ** ghim đầu bảng; dòng có mã hồ sơ có chữ *Xem*; chữ mờ khi máy chủ chưa có hồ sơ mang mã đó.
  - Không thấy thư mục hồ sơ thì báo đỏ *Không thấy thư mục hồ sơ …*.

### FR-STD-06 · Xem sổ theo thôn / thôn cũ
*Là cán bộ địa chính, tôi muốn thấy mỗi thôn còn thiếu bao nhiêu thửa chưa nộp, để giao việc thu hồ sơ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (20/11/2026)
- Tiêu chí:
  - Ô **Xem theo** (*Cả xã* / *Thôn* / *Thôn cũ*) khi địa bàn đã khai tờ của thôn.
  - Bảng tổng hợp mỗi thôn: số thửa, đã nộp GCN/GT, đã nộp đơn, **còn thiếu** (chưa nộp cả hai), % xong.
  - Bấm một thôn để chỉ xem thửa của thôn; bấm số *Còn thiếu* để xem các thửa còn thiếu. Cách chia thửa theo tờ: xem 06-quy-tac-nghiep-vu.md.

### FR-STD-07 · Google Sheet sổ theo thôn
*Là cán bộ địa chính, tôi muốn gửi link sổ theo thôn cho trưởng thôn, để họ tự xem thửa còn thiếu.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút mở **Google Sheet sổ theo thôn** (tab Tổng hợp + mỗi thôn một tab thửa còn thiếu), tự cập nhật vài phút một lần, link không đổi.
  - Mở Sheet chỉ cần quyền xem địa bàn; người có quyền sửa địa bàn có nút **Chia sẻ**: nhập Gmail, Google gửi thư, người đó chỉ xem.

### FR-STD-08 · Lịch sử một thửa của sổ
*Là cán bộ địa chính, tôi muốn xem ai đã sửa ô nào của một thửa trong sổ, lúc nào, để truy lại khi số liệu sổ lệch.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (23/11/2026)
- Tiêu chí:
  - Cột **Lịch sử** của bảng sổ: dòng có mã tờ-thửa có nút mở khung *Lịch sử — thửa …* (khung Lịch sử dùng chung với Rà soát OCR, FR-RS-10).
  - Khung liệt kê các lượt ghi của thửa đó ở sheet đang xem: người (hoặc máy), nguồn, giờ, ô cũ → mới.
  - **Chỉ xem**: không khôi phục từ đây; cần quyền xem địa bàn.

---

## 10. Nhập đơn đăng ký (`ND`)

Trang `/lam-viec/nhap_don`. Gõ thông tin để in đơn đăng ký đất đai cho người dân ký, thay viết tay; lưu đơn cùng CCCD và chữ ký làm hồ sơ đơn ĐKĐĐ.

### FR-ND-01 · Nhập đơn theo ba mẫu
*Là người nhập đơn, tôi muốn chọn mẫu và gõ thông tin người, thửa, giấy tờ, để in đơn đúng mẫu Phụ lục 01.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ba tab: *Đất ở* / *Nông nghiệp 1 thửa* / *Nông nghiệp nhiều thửa*; đổi mẫu giữ ô đã gõ.
  - Ba khối: *1. Người sử dụng đất*, *2. Thửa đất đăng ký*, *3. Giấy tờ nộp kèm* ((1) điền sẵn CCCD).
  - *Kính gửi*, địa danh dòng ký, ngày làm đơn tự lấy theo địa bàn và hôm nay, không phải nhập.
  - Ô chọn (địa chỉ, thời hạn, nguồn gốc, mã loại đất) gõ được, lọc không dấu; mục đích chọn nhiều mã theo thứ tự.

### FR-ND-02 · Xem trước, in, xuất Word / PDF
*Là người nhập đơn, tôi muốn thấy đơn đúng như bản in và in ngay từ trình duyệt, để người dân ký tại chỗ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm** (mới in thử ra PDF A4 trên Chrome; chưa in trên máy in thật, chưa thử Edge trên Windows)
- Tiêu chí:
  - Bản xem trước cạnh form, lật trang, phóng; đổi chỗ hai khung, kéo khe đổi độ rộng (máy nhớ).
  - **In đơn** (Ctrl+P) in đúng trạng thái form lúc bấm; ô bỏ trống in dòng chấm để viết tay.
  - Xuất Word (.docx) và PDF A4 giống hệt bản in do máy chủ dựng.

### FR-ND-03 · Lưới nhiều thửa kiểu Excel
*Là người nhập đơn, tôi muốn gõ nhiều thửa như sheet Excel, để làm đơn nhiều thửa nhanh.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột STT, Thửa, Tờ, PL, Địa chỉ, DT (m²), Mục đích, Thời hạn, Nguồn gốc; chuột phải ô STT: **Chèn dòng phía trên** / **Xóa dòng**.
  - Bôi đen khối ô để sửa nhiều dòng; bấm tiêu đề cột để sắp.
  - Khi mở hộp Lưu, đơn nhiều thửa tự sắp theo Tờ rồi Thửa; trang danh sách thửa in khổ ngang.

### FR-ND-04 · Dấu phân loại thửa
*Là người nhập đơn, tôi muốn biết ngay thửa đang gõ có trong danh sách phân loại không, để phát hiện gõ sai tờ / thửa.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Gõ đủ tờ + thửa thì máy chủ tra danh sách phân loại Bước 1 + quy chủ ("01" và "1" là một).
  - ✓ xanh: có (kèm TDP, sheet, tên chủ); ✗ đỏ: còn phải xử lý.

### FR-ND-05 · Lấy ảnh CCCD và chữ ký
*Là người nhập đơn, tôi muốn lấy ảnh hai mặt CCCD và chữ ký bằng nhiều cách, để làm được cả khi không có điện thoại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bốn cách: điện thoại ghép (FR-DT-04), tripod (một nút **Chụp CCCD**: F8 mặt kế tiếp, F9 mặt sau; tab **Chỉ in CCCD** in thẻ một tờ A4 không tạo đơn), **Chọn file…** (ảnh hoặc PDF quét), **Ký trên màn hình…**.
  - Ảnh vào "đơn đang mở" của người đó trên máy chủ; rời trang quay lại thì gắn lại đơn cũ.

### FR-ND-06 · Lưu đơn lên máy chủ
*Là người nhập đơn, tôi muốn lưu đơn kèm thẻ và chữ ký lên máy chủ, để sửa, in lại hay chuyển OCR sau.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Hộp *Lưu lên máy chủ trung tâm*: mã hồ sơ, ô **Thôn** chọn sẵn theo địa chỉ thửa, ba dòng ✓ / ✗ Chữ ký, Mặt trước, Mặt sau.
  - Ctrl+S mở hộp, Enter là lưu.

### FR-ND-07 · Lưu vào hồ sơ đơn ĐKĐĐ
*Là người nhập đơn, tôi muốn đưa đơn đã đủ chữ ký và hai mặt thẻ thẳng vào phiên đơn của thôn, để rà soát và báo cáo như hồ sơ OCR.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **Lưu vào hồ sơ** chỉ khi đã có chữ ký + hai mặt thẻ; thiếu thì liệt kê điều còn thiếu.
  - Máy chủ ghi vào phiên đơn của thôn; nhật ký ghi nguồn *Nhập đơn*.
  - Tích **Tải luôn bản in gộp đơn + CCCD (một file PDF) sau khi lưu** thì tải ngay.

### FR-ND-08 · Đơn đã lưu theo ngày
*Là người nhập đơn, tôi muốn tìm và mở lại đơn đã lưu của mọi người cùng địa bàn, để sửa hay in lại.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột *Theo ngày*: ô **Tìm mã, họ tên** (mọi ngày), lọc **Người làm**, các ngày + số đơn.
  - Bấm đơn → form nhận lại mọi ô (cả lưới thửa) cùng chữ ký + thẻ đã lưu; sửa rồi **Lưu lên máy chủ** → **Lưu thay đổi**.
  - Chuột phải đơn: *Sửa đơn*, *Xem PDF đơn*, *Xem PDF CCCD*, *Xuất Word (.docx)*, *Xuất PDF*, *Ghép chữ ký*, *Lịch sử*, *Hủy đơn* (hỏi lại).
  - Cùng địa bàn xem / sửa đơn của nhau; Lưu thay đổi giữ người lưu cũ, nhật ký ghi người sửa.

### FR-ND-09 · Ký bù đơn đã lưu
*Là người nhập đơn, tôi muốn thêm chữ ký vào đơn đã lưu chưa ký mà giữ ngày đơn, để người dân ký sau.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Đơn chưa ký đang mở có **Ký trên màn hình…**, **Chọn ảnh chữ ký…**, **Ký bù**; **Ký bù** sáng khi đã có chữ ký (kể cả chữ ký chờ từ điện thoại).
  - Ký bù dựng lại đơn từ dữ liệu **đã lưu** (ô đang sửa dở không tính), giữ ngày in cũ.

### FR-ND-10 · Bổ sung CCCD cho đơn đã lưu
*Là người nhập đơn, tôi muốn bổ sung ảnh thẻ cho đơn đã lưu còn thiếu CCCD, để hồ sơ đủ giấy tờ.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nhập lại tờ / thửa của đơn vào form mới, nạp ảnh thẻ, bấm Lưu: hộp báo đơn đã lưu ở thôn … ngày … chưa có CCCD, ô Thôn khóa, nút chính thành **Bổ sung CCCD**.

### FR-ND-11 · Có chung quyền — Mẫu số 15a
*Là người nhập đơn, tôi muốn khai danh sách người cùng sử dụng, để đơn in kèm trang Mẫu số 15a đã điền.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (27/11/2026)
- Tiêu chí:
  - Ô tích **Có chung quyền**; bật lần đầu thì dòng 1 là người kê khai; nhập thêm thành viên.
  - Word, xem trước, PDF và bản in kèm trang 15a; mọi mẫu đơn.

### FR-ND-12 · Thông báo kết quả từ đơn đang nhập
*Là người nhập đơn, tôi muốn dựng Thông báo kết quả đăng ký từ chính đơn đang mở, để in kèm khi cần.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút chuyển **Đơn đăng ký** | **Thông báo kết quả** trên khung xem trước.

### FR-ND-13 · Phiếu kê thửa
*Là người nhập đơn, tôi muốn in phiếu cho bà con tự ghi tờ / thửa rồi máy đọc lại, để đỡ gõ đơn nhiều thửa.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm** (chưa thử với chữ viết tay thật)
- Tiêu chí:
  - Nút **Phiếu kê thửa** in phiếu Word nhiều trang (STT nối tiếp, ô to).
  - Đọc phiếu: RapidOCR trước, ô không chắc mới nhờ model OCR; không đọc diện tích; kết quả điền vào lưới thửa để người kiểm.

### FR-ND-14 · Đối chiếu chủ
*Là cán bộ địa chính, tôi muốn so tên người khai đơn với tên chủ trong danh sách phân loại, để chốt ai là người đang sử dụng.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút **Đối chiếu chủ** ở đáy cột Theo ngày: mọi đơn chưa hủy × thửa có trong danh sách phân loại. Cả mở bảng lẫn ghi (*Dùng tên đơn*, *Giữ nguyên*) đều cần quyền sửa địa bàn.
  - Mỗi cặp chọn *Dùng tên đơn* hoặc *Giữ nguyên*; quy tắc *Thông tin chủ* = người đang sử dụng: xem 06-quy-tac-nghiep-vu.md.

### FR-ND-15 · In cả ngày
*Là người nhập đơn, tôi muốn in mọi đơn của một ngày kèm CCCD một lần, để in hai mặt cho cả buổi.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút ở cột Theo ngày; một file in gồm đơn + CCCD của các đơn ngày đó; lượt tải ghi nhật ký.

### FR-ND-16 · Bản nháp đơn và Đơn mới có hoàn tác
*Là người nhập đơn, tôi muốn đơn đang gõ dở còn khi lỡ tải lại, và bỏ đơn nhầm thì lấy lại được, để không phải gõ lại.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Đơn mới có chữ / ảnh thì ghi nháp trên trình duyệt; mở lại trong 24 giờ, cùng người, cùng địa bàn thì khôi phục và báo *Đã mở lại đơn đang nhập dở …*.
  - **Đơn mới** (Alt+N) về mặc định, giữ mẫu và địa chỉ thôn; thông báo có nút **Hoàn tác**.

### FR-ND-17 · Chuyển đơn đã lưu vào OCR
*Là người nhập đơn, tôi muốn chuyển các đơn đã lưu sang luồng OCR đơn ĐKĐĐ, để đọc và đưa vào báo cáo.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Chuyển từ cột Theo ngày; đơn đã chuyển khi sửa / hủy thì gỡ kết quả OCR cũ (nhật ký nguồn *Thu hồi*).

---

## 11. Bản đồ và quy chủ (`BD`)

Trang `/lam-viec/ban_do`. Chỉ để **xem và quy chủ**; bộ bản đồ, file `.dgn` và việc đọc bản đồ do quản trị viên làm ở trang Quản trị (FR-QT-07).

### FR-BD-01 · Xem tờ bản đồ trên nền vệ tinh
*Là cán bộ địa chính, tôi muốn xem thửa tô màu theo phân loại Bước 1 trên nền ảnh vệ tinh, để nhận diện thửa ngoài thực địa.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Xem từng tờ hoặc **tất cả tờ**; nền Google / Esri / OpenStreetMap (cần Internet).
  - Màu thửa theo trạng thái Bước 1; nguồn dữ liệu là Bước 1, không cần sổ theo dõi.
  - Chưa có bản đồ thì khung trống: quản trị viên có nút **Mở Quản trị › Bộ bản đồ**, người khác thấy câu nhờ quản trị viên.

### FR-BD-02 · Phạm vi theo thôn / TDP
*Là cán bộ địa chính, tôi muốn chỉ làm với thửa của TDP mình, để không quy chủ nhầm thửa TDP khác.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô Thôn / TDP đầu trang là phạm vi; thửa TDP khác tô xám nhạt "TDP khác", xem được, không quy chủ được.
  - *Cần quy chủ* chỉ tính TDP đang chọn; *(cả xã)* hiện tất cả.

### FR-BD-03 · Danh sách Cần quy chủ
*Là cán bộ địa chính, tôi muốn có danh sách thửa còn cần quy chủ, để đi lần lượt.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thẻ **Cần quy chủ** ghi số còn / tổng (ví dụ *Cần quy chủ · 12/40*); công tắc *Ẩn đã quy chủ*; ô Tờ → ô Thửa.

### FR-BD-04 · Quy chủ trên thẻ thửa
*Là cán bộ địa chính, tôi muốn gõ tên chủ sử dụng xác minh ngay trên thửa, để danh sách phân loại cập nhật từ thực địa.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thẻ thửa hai tab: **Thông tin** (mở sẵn) và **Quy chủ** (chỉ người có quyền sửa).
  - Ô *Chủ sử dụng xác minh* và *Ghi chú*: Enter hoặc bấm ra ngoài là lưu, không có nút Lưu.
  - Máy chủ ghi thẳng vào file phân loại Bước 1 (dòng giữ nguyên sheet) và một dòng nhật ký quy chủ (lúc nào, ai, thửa nào, cũ → mới).
  - Chạy lại Bước 1 thì tên đã quy chủ được áp lại từ nhật ký.
  - Thửa ngoài danh sách phân loại vẫn gõ được tên: chỉ ghi nhật ký, số liệu Cần quy chủ / Tiến độ / Báo cáo ngày không đổi.

### FR-BD-05 · Tìm thửa và tìm theo tên chủ
*Là cán bộ địa chính, tôi muốn gõ số thửa hay tên chủ là tới đúng thửa, để tra nhanh khi người dân hỏi.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Ô **tìm số thửa**: gõ số thửa, hoặc `tờ_thửa` (ví dụ `145_74`) để tự mở tờ, Enter để phóng tới.
  - Gõ tên ra danh sách thửa cả xã theo tên chủ.

### FR-BD-06 · So sánh hai bộ bản đồ
*Là cán bộ địa chính, tôi muốn so bản đồ của xã cũ với bộ chính, để thấy thửa thay đổi sau sáp nhập.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bộ chính tô màu và nhận quy chủ; bộ khác chỉ vẽ viền nét đứt.
  - Có từ hai bộ thì ô **So với bộ** (mặc định *Không so sánh*, hoặc một bộ phụ); một bộ thì ghi *chưa có bộ thứ hai*.
  - Tờ có ở cả hai bộ: nút lớp (L) bật / tắt từng bộ, *Chỉ thửa khác nhau*, *Gạt so sánh* (W).

### FR-BD-07 · Tùy chỉnh hiển thị và phím tắt
*Là cán bộ địa chính, tôi muốn bật / tắt màu trạng thái, số thửa, tên chủ và dùng phím tắt, để xem bản đồ theo nhu cầu.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng cài đặt: màu trạng thái tô trong / viền, ẩn / hiện từng trạng thái, số thửa, tên chủ.
  - Phím tắt gõ được mọi lúc trừ khi đang gõ trong ô; nút **?** hiện bảng chức năng nút và phím (danh sách phím: HUONG_DAN mục 2b).

### FR-BD-08 · Tự cập nhật khi có bản đồ mới hay quy chủ
*Là cán bộ địa chính, tôi muốn trang tự hiện bản đồ mới và tên vừa quy chủ của người khác, để không phải F5.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Quản trị viên đẩy bản đồ / Bước 1 mới thì trang đọc lại; có người quy chủ một thửa thì thửa đó cập nhật.

### FR-BD-09 · Lịch sử quy chủ của thửa
*Là cán bộ địa chính, tôi muốn xem các lần quy chủ trước của một thửa, để biết ai đã đổi tên chủ và đổi từ tên nào.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (23/11/2026)
- Tiêu chí:
  - Cuối tab **Quy chủ** của thẻ thửa có nút *Lịch sử quy chủ của thửa*, mở khung *Lịch sử quy chủ — thửa …* (khung Lịch sử dùng chung, FR-RS-10).
  - Khung liệt kê các lượt ghi quy chủ của thửa: người, nguồn, giờ, *Chủ sử dụng xác minh* / *Ghi chú* cũ → mới.
  - **Chỉ xem**, không khôi phục từ đây. Nút nằm ở tab Quy chủ nên chỉ người có quyền sửa địa bàn thấy (FR-BD-04), dù máy chủ chỉ đòi quyền xem.

---

## 12. Tiến độ (`TD`)

Trang `/lam-viec/tien_do`, đứng đầu thanh bên.

### FR-TD-01 · Tổng quan tiến độ của địa bàn
*Là lãnh đạo tổ, tôi muốn thấy một màn số liệu tiến độ của địa bàn, để báo cáo và điều việc.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Sáu ô số (ô *Thửa Bước 1* ghi *còn N cần quy chủ*); bốn thanh: quy chủ, hồ sơ đã nộp, OCR hồ sơ, rà soát OCR; thêm thanh *Bàn giao* khi đã bàn giao báo cáo.
  - Số Bước 1 và quy chủ cùng nguồn với trang Bản đồ; chạy Bước 1 xong là tính ngay.
  - Nút **↻** đọc lại ngay.

### FR-TD-02 · Tab Quy chủ và phân loại
*Là lãnh đạo tổ, tôi muốn thấy từng nhóm đất và từng thôn còn bao nhiêu thửa chưa quy chủ / chưa thu hồ sơ, để giao việc.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng nhóm (Đất ở, Đất nông nghiệp, Đất UBND, Đất khác, Tổng): Thửa / Có chủ / Cần quy chủ / Đã quy chủ / Chưa quy chủ.
  - Khối *Theo thôn*: chưa quy chủ, đã thu GCN, đã nộp đơn, còn thu; cột *Việc tiếp theo* (chạy Bước 4 / rà soát / xuất Bước 5 / bàn giao).
  - Cách đếm "có chủ", "cần quy chủ", "đã quy chủ": xem 06-quy-tac-nghiep-vu.md.

### FR-TD-03 · Tab Tờ bản đồ
*Là lãnh đạo tổ, tôi muốn thấy mỗi thôn gồm tờ nào (trước và sau quy đổi), để kiểm việc gán tờ.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Tờ 2 cấp sau quy đổi kèm tờ 3 cấp theo xã cũ; địa bàn có thôn cũ thì thêm cột *Thôn cũ gộp vào*.

### FR-TD-04 · Tab Hồ sơ OCR theo thôn
*Là lãnh đạo tổ, tôi muốn thấy mỗi thôn đã OCR, đã kiểm, đã bàn giao bao nhiêu hồ sơ, để biết thôn nào chậm.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Cột ngang hồ sơ đã OCR – chưa OCR; dòng Đã kiểm – Loại bỏ – Chưa kiểm; có cột *Đã bàn giao* / *Chờ bàn giao* khi có bàn giao.

### FR-TD-05 · Tab Theo thời gian
*Là lãnh đạo tổ, tôi muốn xem tiến độ theo tuần / tháng, để thấy tốc độ làm.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - **Tuần** / **Tháng**: cột chồng theo thôn + đường cộng dồn hồ sơ OCR mới, lần xuất Bước 5, thửa Bước 1.
  - Rà soát và sổ không có giờ nên trang chụp mốc mỗi ngày một lần khi mở; đường theo ngày tính từ hôm đầu có mốc.

### FR-TD-06 · Bảng mọi địa bàn
*Là quản trị viên, tôi muốn thấy tiến độ mọi địa bàn trong một bảng, để so sánh.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Địa bàn chưa có kết quả bước nào thì trang hiện bảng mọi địa bàn (thửa Bước 1, có chủ / cần quy chủ, hồ sơ quét, đã OCR, đã kiểm, cập nhật gần nhất).

### FR-TD-07 · Tự nạp lại khi có thay đổi
*Là lãnh đạo tổ, tôi muốn số liệu tự cập nhật khi việc xong hay có quy chủ / bàn giao, để không phải bấm đọc lại.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Trang nghe sự kiện của địa bàn đang xem; việc kết thúc, báo cáo, bàn giao, quy chủ thì nạp lại sau vài giây.

---

## 13. Báo cáo ngày (`BCN`)

Tab *Báo cáo ngày* của trang Tiến độ (đường dẫn cũ `/lam-viec/bao_cao_ngay` mở đúng tab này).

### FR-BCN-01 · File BÁO CÁO CÔNG VIỆC theo mẫu
*Là cán bộ địa chính, tôi muốn có sẵn file báo cáo công việc đúng khung xã yêu cầu, để không phải tự dựng.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - File tự tạo: sheet TỔNG HỢP tự cộng; mỗi thôn / TDP một sheet sáu dòng loại đất; sheet tờ bản đồ thôn cũ; sheet quy đổi tờ; sheet lưu ý.

### FR-BCN-02 · Cập nhật số lũy kế hôm nay
*Là cán bộ địa chính, tôi muốn bấm một nút là số liệu từng thôn được cập nhật, để nộp báo cáo hằng ngày.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **▶ Cập nhật hôm nay** xong sau vài giây (không có khung đang chạy / log), ghi đè số lũy kế từng thôn: *Tổng phải làm*, *Thu thập*, *Hoàn thiện*.
  - Cách tính ba số: xem 06-quy-tac-nghiep-vu.md.

### FR-BCN-03 · Tự cập nhật lúc 23:00
*Là cán bộ địa chính, tôi muốn báo cáo tự cập nhật mỗi tối, để quên bấm vẫn có số.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - Máy chủ tự làm đúng việc của nút **▶ Cập nhật hôm nay** lúc 23:00 giờ Việt Nam hằng ngày cho mọi địa bàn **đã khai thôn / TDP** (chưa có file thì tạo), rồi đưa bản mới lên Google Sheet của địa bàn nếu máy chủ nối Drive; nhật ký ghi lượt cập nhật không người.
  - Địa bàn không cập nhật được (chưa thôn nào có thửa Bước 1 hay hồ sơ, file hỏng) thì bỏ qua, không tạo file; địa bàn sau vẫn chạy.
  - Máy chủ tắt đúng lúc 23:00 thì hôm đó **không chạy bù** — người vận hành bấm nút như thường.

### FR-BCN-04 · Nhập tay số bàn giao và phân khai
*Là cán bộ địa chính, tôi muốn gõ số đã bàn giao VPĐK và phân khai từng năm, để báo cáo đủ cột.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bảng *Theo dõi tiến độ* của thôn đang chọn: gõ *Đã bàn giao VPĐK* (và *Phân khai 2026 / 2027*) rồi **💾 Lưu số nhập tay**.
  - Ô *Kỳ theo dõi* chọn kỳ.

### FR-BCN-05 · Tải và chia sẻ báo cáo ngày
*Là cán bộ địa chính, tôi muốn tải file hoặc mở trên Google Sheets và chia sẻ, để gửi lãnh đạo.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có**
- Tiêu chí:
  - **⬇ Tải file báo cáo** (lượt tải ghi nhật ký); **Mở trên Google Sheets** (Sheet cố định của địa bàn); **Chia sẻ** cho Gmail chỉ xem.
  - Tải file và Mở trên Google Sheets chỉ cần quyền xem địa bàn; Chia sẻ (xem / thêm / bỏ người), **▶ Cập nhật hôm nay**, lưu số nhập tay và kỳ theo dõi cần quyền sửa.

---

## 14. Đổi tên theo mã GCN (`DTG`)

Trang `/lam-viec/doi_ten_gcn`. **Thí điểm**: đặt lại tên file PDF hồ sơ quét theo mã GCN. Thư mục PDF nằm ở máy thợ; đọc mã và đổi tên chạy ở đó.

### FR-DTG-01 · Chọn thư mục PDF trên máy thợ
*Là quản trị viên, tôi muốn trỏ tới thư mục PDF trên máy của tôi, để máy thợ ở đó đọc mã.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Ô **Thư mục chứa PDF** (bỏ nháy kép của *Copy as path*) + nút **Chọn thư mục** (khi app có lệnh chọn thư mục) hoặc **Thư mục máy thợ đã khai**.
  - Việc nhắm đúng máy thợ của chính quản trị viên trên máy đó.

### FR-DTG-02 · Đọc mã GCN
*Là quản trị viên, tôi muốn máy đọc mã GCN của N file và dừng được giữa chừng, để không phải gõ tay.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm** (đo 62 PDF thật: RapidOCR đúng 61/62)
- Tiêu chí:
  - "Đọc mã N file" chạy RapidOCR ở máy thợ; công tắc **Đối chiếu bằng model OCR** (tắt sẵn) chỉ để so sánh.
  - **⏹ Dừng** giữ phần đã đọc; lần đọc sau chỉ đọc phần còn lại.
  - Xong ghi file nhật ký đọc mã; dòng tóm tắt: đã đọc M/N, ra mã K (Chắc / Cần kiểm), thời gian trung bình.

### FR-DTG-03 · Kiểm và sửa kế hoạch đổi tên
*Là quản trị viên, tôi muốn sửa mã, tick dòng cần đổi và thấy ngay trùng tên / sai dạng, để không đổi nhầm.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Bảng có ảnh cắt dòng mã cạnh mã máy đọc; sửa mã, tick *Đổi*.
  - Máy chủ tính lại kế hoạch mỗi lần sửa: *Trùng tên mới*, *Mã gõ sai dạng*, *Trùng mã — chuyển vào _trung*.
  - Công tắc **Nối -GCN vào tên** (`<Mã>.pdf` ↔ `<Mã>-GCN.pdf`).

### FR-DTG-04 · Đổi tên có nhật ký
*Là quản trị viên, tôi muốn đổi tên K file một lần, có nhật ký, để truy lại khi cần.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Dòng tóm tắt "Sẽ đổi tên K file · tách M GCN · chuyển n file trùng mã vào _trung …"; nút "Đổi tên K file" (Ctrl+Enter mở hộp xác nhận).
  - File gốc tách đủ mọi GCN thì chuyển vào `_goc`; mục gập *Nhật ký đổi tên* (mới nhất trước).

### FR-DTG-05 · Không mất phần đã sửa
*Là quản trị viên, tôi muốn được hỏi lại khi rời trang hay đổi địa bàn còn dòng đã sửa chưa đổi tên, để không mất công sửa.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm**
- Tiêu chí:
  - Chuyển trang, tải lại, đổi xã khi còn dòng sửa chưa đổi thì hỏi lại; mở lại đúng thư mục thì đưa lại các ô đã sửa.

---

## 15. Quản trị (`QT`)

Trang `/lam-viec/quan_tri/<mục>` — giao diện quản trị riêng, **chỉ quản trị viên**. Mọi bảng chỉ đọc; thêm / sửa / bỏ bằng nút mở hộp nhỏ.

### FR-QT-01 · Giao diện quản trị riêng
*Là quản trị viên, tôi muốn một khu quản trị riêng với mỗi mục một đường dẫn, để quản lý không lẫn với việc nghiệp vụ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Người không phải quản trị viên không thấy mục Quản trị.
  - Thanh bên quản trị: *Tổng quan*, *Tỉnh / thành phố*, *Xã / phường*, *Thôn / TDP*, *Bộ bản đồ*, *Tờ bản đồ*, *Người dùng*, *Thiết bị*, *Nhật ký*; nút ← *Về chương trình*.
  - Tải lại vẫn ở đúng mục; sang mục khác giữ phần đang sửa dở; mở được cả khi chưa có địa bàn.

### FR-QT-02 · Tổng quan khai báo
*Là quản trị viên, tôi muốn biết địa bàn nào còn thiếu khai báo gì, để khai đủ trước khi giao việc.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Sáu ô số của mọi địa bàn; danh sách khai báo của địa bàn đang làm (đã / chưa) kèm nút mở đúng mục; mỗi địa bàn ghi *Đủ khai báo* hoặc còn mấy mục.

### FR-QT-03 · Tỉnh / thành phố
*Là quản trị viên, tôi muốn thêm và sửa tỉnh / thành phố, để địa chỉ 2 cấp của các xã đúng tên mới.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - **＋** mở hộp *Tên* + *Cấp* (Tỉnh / Thành phố); tỉnh có ngay một dòng kể cả khi chưa có xã.
  - **Sửa** → **Lưu** ghi cho tỉnh và mọi xã của tỉnh đó.

### FR-QT-04 · Xã / phường
*Là quản trị viên, tôi muốn thêm, sửa, cất địa bàn, để mở việc ở xã mới mà không xóa dữ liệu xã cũ.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thêm: chọn tỉnh, gõ tên có dấu (chỉ chữ, số, dấu cách và `. , - ( )`), *Mã đơn vị hành chính* 5 chữ số (để trống được); tạo xong chuyển sang địa bàn mới.
  - Sửa: *Cấp xã* (Xã / Phường / Đặc khu), tên, mã ĐVHC, *Các xã cũ đã sáp nhập vào*.
  - **Cất**: hỏi lại, **không xóa gì**; thêm lại đúng tên là đưa lại.
  - Cột *Khai báo* sáu nhãn (Mã xã, Địa chỉ, Thôn, Tờ, Quy đổi, Đã làm) xanh / xám.

### FR-QT-05 · Thôn / TDP
*Là quản trị viên, tôi muốn khai danh sách thôn mới, thôn cũ của từng xã, để các trang chia việc theo thôn.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thêm / sửa / bỏ thôn qua hộp; nhãn theo cấp (*Thêm TDP* / **Lưu TDP** / **Bỏ TDP** ở phường).
  - Máy chủ kiểm tên thôn trước khi lưu.

### FR-QT-06 · Tờ bản đồ và quy đổi tờ
*Là quản trị viên, tôi muốn gán tờ cho thôn và khai bảng quy đổi tờ cũ → mới, để thửa được chia đúng thôn.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Gán tờ cho thôn ở bảng thôn (cột *Tờ bản đồ*); khai bảng quy đổi tờ, có nút thử quy đổi trước khi lưu.
  - Quy tắc quy đổi: xem 06-quy-tac-nghiep-vu.md.

### FR-QT-07 · Bộ bản đồ
*Là quản trị viên, tôi muốn đưa file DGN lên, cho máy thợ đọc, và chọn bộ chính, để trang Bản đồ có dữ liệu.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (đọc DGN cần MicroStation V8i trên máy thợ)
- Tiêu chí:
  - Thêm / sửa / xóa bộ (mỗi bộ một xã cũ); đưa `.dgn` lên máy chủ; **đọc** ở máy thợ; **Đặt bộ chính**.
  - Xóa tờ không rõ nguồn (không hoàn tác — hỏi lại trước).
  - Đọc xong thì thanh bên nhắc *Đọc bản đồ xong*; trang Bản đồ tự hiện tờ.

### FR-QT-08 · Người dùng và quyền
*Là quản trị viên, tôi muốn thêm Gmail, đặt vai, khóa người và cấp quyền từng địa bàn, để kiểm soát ai làm gì.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Thêm người theo Gmail (trùng thì báo); sửa họ tên, vai, khóa (khóa lạc quan theo phiên bản).
  - Cấp / đổi / bỏ quyền `xem` / `sua` từng địa bàn.

### FR-QT-09 · Thiết bị
*Là quản trị viên, tôi muốn xem và thu hồi thiết bị, để chặn ngay máy bị mất hay lộ tài khoản.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Danh sách thiết bị (cả đã thu hồi), loại (`windows`, `android`, `ios`, `web`, `tho`…), lần dùng cuối.
  - Thu hồi: mọi phiên của thiết bị hết hiệu lực ngay ở lần gọi kế (cả khóa máy thợ).

### FR-QT-10 · Nhật ký thao tác
*Là quản trị viên, tôi muốn tra ai đã sửa gì, lúc nào, ở máy nào, để truy trách nhiệm và khôi phục.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (23/11/2026)
- Tiêu chí:
  - Mỗi dòng: lúc nào, Gmail, máy, địa bàn, nguồn (*Sửa tay*, *Máy đọc*, *Gộp bảng*, *Nhập đơn*, *Thu hồi*, *Đẩy dữ liệu*, *Khôi phục*, *Tự động*, *Sửa thẳng máy chủ*), việc gì.
  - Ô tìm nhận mã hồ sơ, mã đơn, tờ-thửa, tên, Gmail, tên máy, tên xã, giá trị; lọc theo người, máy, địa bàn, loại, việc, nguồn, khoảng ngày.
  - Phân trang mặc định 15, chọn 15 / 30 / 50 / 100; bấm dòng xem bảng **Cũ** · **Mới** (phần đổi được tô); xuất được.

### FR-QT-11 · Mọi thao tác ghi đều có nhật ký
*Là quản trị viên, tôi muốn không có thao tác ghi nào lọt nhật ký, để nhật ký đáng tin.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Mọi tuyến POST / PUT / PATCH / DELETE ghi nhật ký, hoặc có tên trong danh sách miễn kèm lý do; tuyến mới thiếu thì test hỏng.
  - Lượt tải về file tổng hợp có dữ liệu cá nhân ghi `tai_ve` (báo cáo Bước 5, Thông báo kết quả, Báo cáo ngày, danh sách phân loại, in cả ngày).
  - Lượt xem ảnh / PDF giấy tờ (tệp của đơn, ảnh đơn đang mở, ảnh trang Tiếp nhận / Rà soát OCR, PDF hồ sơ của sổ theo dõi) ghi `xem_giay_to`, một dòng cho mỗi người + đối tượng + loại giấy + giờ (28/11/2026, BM-7).

### FR-QT-12 · Đẩy dữ liệu từ máy quản trị lên máy chủ
*Là quản trị viên, tôi muốn đẩy dữ liệu có sẵn trên máy quản trị (địa bàn, phiên OCR, sổ, bản đồ) lên máy chủ, để mọi người làm trên dữ liệu chung.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có** (dòng lệnh `trung_tam.day_len`); nút xếp việc đẩy trên giao diện: **Chưa làm** (kế hoạch cải thiện CN-4)
- Tiêu chí:
  - Chạy lại không chép trùng tệp (theo sha256); nhật ký ghi nguồn *Đẩy dữ liệu*.

---

## 16. Máy thợ và hàng việc (`MT`)

Việc nặng (Bước 4 OCR, đọc mã đổi tên, đọc bản đồ DGN) chạy ở máy thợ — tiến trình nền trên máy quản trị Windows (GPU, 9router, MicroStation). Bước 1, Bước 2, Bước 5, báo cáo ngày chạy trên máy chủ.

### FR-MT-01 · Hàng việc có hạn thuê
*Là quản trị viên, tôi muốn việc được xếp hàng và máy thợ nhận, gia hạn, báo xong / lỗi, để việc không bị mất khi máy thợ tắt giữa chừng.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Bấm chạy là việc được xếp; máy thợ đang bật thì nhận; trang tự báo khi xong.
  - Một việc chỉ một máy làm tại một thời điểm; máy chết giữa chừng thì hết hạn thuê, việc tự về hàng; máy cũ tỉnh lại không ghi đè được kết quả.
  - Hạn thuê mặc định 300 giây (5 phút — `GIAY_THUE_MAC_DINH` ở `trung_tam/viec.py`), máy thợ gia hạn trong lúc làm.
  - Việc đã bị nhận rồi bỏ dở 3 lần (`SO_LAN_TOI_DA`) thì không giao lại: chuyển sang lỗi kèm câu *Máy làm việc này đã ngừng giữa chừng 3 lần nên không giao lại nữa …*.
  - Đã có việc cùng khóa trùng đang chờ / đang làm ở địa bàn thì không xếp thêm (409).
  - Hủy việc: máy thợ biết ở lần gia hạn kế và dừng cả cây tiến trình.

### FR-MT-02 · Khóa thợ giới hạn quyền
*Là quản trị viên, tôi muốn máy thợ chỉ gọi đúng các tuyến nó cần, để lộ khóa thợ không lộ cả hệ thống.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Khóa thợ gắn một thiết bị loại `tho`; CSDL chỉ giữ sha256.
  - Thiết bị `tho` gọi tuyến ngoài danh sách thì bị từ chối; thu hồi thiết bị là chặn ngay.
  - Chiều ngược lại, máy thợ không tin gói việc máy chủ gửi: script ngoài danh sách cho phép, đường dẫn tuyệt đối hay có `..`, sha256 sai dạng thì từ chối việc kèm lý do, không chạy lệnh nào, không ghi gì ngoài vùng tạm (28/11/2026).

### FR-MT-03 · Việc nhắm đúng máy thợ của quản trị viên
*Là quản trị viên, tôi muốn việc OCR / đọc mã tôi bấm chạy trên máy thợ của chính máy tôi, để dùng đúng 9router và thư mục trên máy đó.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Trang hỏi máy chủ máy thợ của máy đang mở app (mỗi 30 giây); việc gửi kèm tên máy.
  - Hiện trạng thái *9router trên máy này: sẵn sàng* / *không kết nối được (lý do)*.

### FR-MT-04 · Cài máy thợ bằng một tệp
*Là quản trị viên, tôi muốn cài máy thợ bằng một tệp `banin-cai.exe` và mã ghép, để không cần Python hay quyền quản trị Windows.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (28/11/2026)
- Tiêu chí:
  - `banin-cai.exe cai --may-chu https://… --ma-ghep <mã>` cấp khóa, lưu vào Credential Manager, đăng ký tác vụ tự chạy.
  - Địa chỉ máy chủ phải `https://` (trừ máy thử `localhost`).
  - `banin-cai.exe go` gỡ tác vụ, khóa và các tệp của bộ; tệp khác để nguyên.

### FR-MT-05 · Máy thợ tự cập nhật
*Là quản trị viên, tôi muốn máy thợ tự lấy bản mã / nhị phân mới từ máy chủ, để không phải cập nhật tay từng máy.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã có** (bản Rust tự cập nhật nhị phân từ 28/11/2026)
- Tiêu chí:
  - Máy thợ tải gói mã / nhị phân đang phát từ máy chủ; bản Python thoát mã 3 khi mã nguồn đổi để vỏ chạy lại ngay.

### FR-MT-06 · Tải gói cài máy thợ trên bản web
*Là quản trị viên, tôi muốn tải `banin-cai.exe` từ bản web, để không phải lấy từ artifact CI.*
- Ưu tiên: **Nên có** · Trạng thái: **Chưa làm** ("Chưa có nút tải trên bản web" — may-chu-trung-tam.md mục 5n)
- Tiêu chí (đề xuất): quản trị viên có nút tải `banin-cai.exe` (bản đang phát trên máy chủ) ngay trên bản web, cùng chỗ lấy mã ghép máy thợ; người không phải quản trị viên không thấy nút.

---

## 17. App Bá Nin, trang đầu, cập nhật (`APP`)

### FR-APP-01 · Trang đầu banin.id.vn
*Là người dùng mới, tôi muốn mở tên miền là thấy nút vào làm việc và tải app, để bắt đầu không cần hướng dẫn.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Nút chính *Vào làm việc*; *Tải app Windows*, *Tải Bá Nin Quét (Android)* kèm số bản; nền chưa phát hành thì nút mờ *Chưa phát hành*.
  - Trang đầu và bộ cài không cần đăng nhập.

### FR-APP-02 · App tự cập nhật và trang Cài đặt
*Là nhân viên dùng app, tôi muốn app tự báo và cài bản mới, để luôn dùng bản đúng.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã có**
- Tiêu chí:
  - Trang **Cài đặt** (chỉ trong app): Gmail đang đăng nhập, **Đăng xuất**, bản app, **Kiểm tra bản mới**, **Cập nhật**.
  - App chỉ cài bộ cài đúng chữ ký.
  - App cũ hơn bản tối thiểu máy chủ đặt thì bị chặn (426) nhưng vẫn lấy được bản mới.

### FR-APP-03 · Bản đồ không cần mạng
*Là cán bộ đi thực địa, tôi muốn xem bản đồ khi mất mạng, để tra thửa ngoài đồng.*
- Ưu tiên: **Nên có** · Trạng thái: **Thí điểm** (app Bá Nin từ 0.8.0; kiểm bằng Vitest + `cargo test`, chưa thử trong app thật — [app-windows.md](../app-windows.md) giai đoạn K)
- Tiêu chí:
  - Mở app có mạng thì tự lưu bản đồ của địa bàn đang chọn (lần đầu vài phút, sau chỉ tờ đổi).
  - Mất mạng: xem từng tờ / tất cả tờ, bấm thửa xem thông tin; đầu trang ghi **Không có mạng** kèm lúc lưu; mở app lúc mất mạng thì vào thẳng Bản đồ.
  - Quy chủ, tìm theo tên chủ và trang khác cần mạng; đăng xuất thì xóa bản đồ lưu trên máy.

---

## 18. Hỏi đáp, hướng dẫn (`HD`) — đã xoá

Trang `/lam-viec/huong_dan` đã xoá 29/12/2026 (Walter chốt bỏ trang Hướng dẫn/Hỏi đáp trên giao diện; hướng dẫn vận hành còn ở [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) trong repo). Ba FR dưới giữ để tra mã, trạng thái *Đã gỡ*, không tính vào tổng mục 19.

### FR-HD-01 · Hướng dẫn chi tiết theo mục
*Là người vận hành mới, tôi muốn đọc quy trình theo từng mục ngay trong giao diện, để tự làm được.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã gỡ** (29/12/2026)
- Tiêu chí:
  - Tab **📖 Hướng dẫn chi tiết** (mở sẵn): mục lục bên trái (màn hẹp: hàng nút cuộn ngang), nút mục trước / mục sau, nhớ mục đang xem.

### FR-HD-02 · Hỏi đáp tìm được
*Là nhân viên, tôi muốn tìm câu hỏi thường gặp bằng chữ không dấu và gửi link câu cho người khác, để tự xử lý lỗi.*
- Ưu tiên: **Nên có** · Trạng thái: **Đã gỡ** (29/12/2026)
- Tiêu chí:
  - Tab **❓ Hỏi đáp**: nhóm kèm số câu; ô tìm (phím `/`) lọc câu hỏi và trả lời không dấu, tô chữ khớp; **Mở hết** / **Thu hết**; **Chép liên kết** tới đúng câu.

### FR-HD-03 · Hướng dẫn khớp tài liệu và giao diện
*Là người bảo trì, tôi muốn hướng dẫn trong giao diện luôn khớp HUONG_DAN_SU_DUNG.md và nhãn thật, để người dùng không đọc hướng dẫn sai.*
- Ưu tiên: **Bắt buộc** · Trạng thái: **Đã gỡ** (29/12/2026)
- Tiêu chí:
  - Test tự động kiểm: mục Hướng dẫn chi tiết có chỗ tương ứng trong HUONG_DAN; nhãn nút tài liệu nêu có trong giao diện; cờ script tài liệu nêu có trong mã.

---

## 19. Tổng hợp

| Phân hệ | Số FR | Đã có | Thí điểm | Chưa làm |
|---|---:|---:|---:|---:|
| CHUNG | 9 | 7 | 0 | 2 |
| TK | 5 | 5 | 0 | 0 |
| TN | 13 | 11 | 1 | 1 |
| DT | 7 | 1 | 6 | 0 |
| EX | 9 | 8 | 0 | 1 |
| OCR | 8 | 6 | 1 | 1 |
| RS | 15 | 13 | 1 | 1 |
| BC | 7 | 7 | 0 | 0 |
| STD | 8 | 8 | 0 | 0 |
| ND | 17 | 15 | 2 | 0 |
| BD | 9 | 9 | 0 | 0 |
| TD | 7 | 7 | 0 | 0 |
| BCN | 5 | 5 | 0 | 0 |
| DTG | 5 | 0 | 5 | 0 |
| QT | 12 | 12 | 0 | 0 |
| MT | 6 | 5 | 0 | 1 |
| APP | 3 | 2 | 1 | 0 |
| HD (đã gỡ) | 0 | 0 | 0 | 0 |
| **Tổng** | **145** | **121** | **17** | **7** |

FR-QT-12 tính *Đã có* (phần dòng lệnh); phần nút trên giao diện là việc chưa làm, ghi trong chính yêu cầu.

Bản nháp chưa duyệt nên mã còn được đánh lại (28/11/2026, sau kiểm chéo): *Dùng GT của hồ sơ khác* chỉ có ở trang điện thoại nên chuyển từ FR-TN-09 sang FR-DT-07; FR-TN-09, FR-TN-10 nay là Hủy hồ sơ và Dọn ảnh cũ; tripod, cắt giấy, hoàn tác lùi thành FR-TN-11 … FR-TN-13. Từ khi người dùng duyệt, mã giữ nguyên theo mục 0.1.

## 20. Cần người dùng xác nhận

1. **Ưu tiên Bắt buộc / Nên có** do người viết tự gán theo luồng nghiệp vụ. Cần người dùng duyệt, nhất là: FR-TN-05 (tự coi chụp xong sau 2 phút), FR-RS-09 (ai đang làm), FR-BCN-03 (23:00), FR-STD-06.
2. **Phạm vi:** app Bá Nin Quét (Android / iPhone / Mac / Windows) để ngoài tài liệu này. Có cần một bộ FR riêng cho app đó không?
3. **Trạng thái "Thí điểm"** gán cho phần README / tài liệu ghi "chưa thử trên thiết bị / dữ liệu thật": trang điện thoại (FR-DT-01, 02, 04, 05, 06, 07 — CCCD + ký mới thử trên trình duyệt cỡ điện thoại, còn lại chưa thử trên iPhone thật), OCR đơn ĐKĐĐ chưa có GCN (FR-OCR-04 — dữ liệu giả), in đơn (FR-ND-02 — chưa in máy in thật), bản đồ không cần mạng (FR-APP-03 — chưa thử trong app thật), Chia / Gộp (FR-RS-13), Phiếu kê thửa (FR-ND-13), cắt giấy / làm rõ PDF (FR-TN-12), Đổi tên theo mã GCN (FR-DTG-*). Người dùng đã nghiệm thu phần nào thì đổi thành *Đã có*.
4. **Đổi tên theo mã GCN:** giữ trang rời, nối vào Tiếp nhận / Bước 4, hay gỡ (kế hoạch cải thiện CN-6)? Chưa chốt thì để Thí điểm.
5. **Bước 0 — Kiểm tra** đã bỏ khỏi giao diện 28/11/2026, máy chủ vẫn giữ tuyến `POST /api/v1/dia-ban/{id}/buoc-0`. Có cần FR cho Bước 0 dòng lệnh không, hay coi là công cụ bảo trì (ngoài phạm vi)?
6. **Việc chưa làm** lấy từ kế hoạch cải thiện (CN-2, CN-4, CN-5, CN-8, CN-10, CN-11) và may-chu-trung-tam.md mục 5n (nút tải `banin-cai.exe`). Người dùng có muốn đưa vào đặc tả này không, và ưu tiên nào?
7. **Vai "lãnh đạo tổ"** dùng trong câu chuyện trang Tiến độ chưa có trong hệ thống (chỉ có `admin`, `nhan_vien`). Có cần vai chỉ xem tổng hợp nhiều địa bàn không?
8. **Nút Lịch sử chỉ xem** có ở ba trang: Sổ theo dõi (FR-STD-08), Bản đồ (FR-BD-09), Nhập đơn (menu chuột phải đơn, trong FR-ND-08). Giữ mỗi trang một FR như hiện nay, hay gom thành một FR chung "xem lịch sử một đối tượng" (cùng tuyến `GET /api/v1/dia-ban/{id}/lich-su`, cùng khung Lịch sử)?
9. **Danh sách tuyến ghi miễn nhật ký** (FR-QT-11): hiện test chỉ đòi tuyến miễn có tên trong danh sách kèm lý do. Người dùng có cần duyệt từng tuyến trong danh sách đó không?
