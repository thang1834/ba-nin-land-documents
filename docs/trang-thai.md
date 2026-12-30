# Trạng thái các phần

Bản đầy đủ của bảng trạng thái ngắn trong [README](../README.md): mỗi phần đã kiểm trên gì, số đo, chỗ chưa thử.
Kèm các đoạn chi tiết trước nằm trong README (bảng các phần, dữ liệu theo địa bàn / phiên, ghi chú cài đặt, dòng lệnh, cây thư mục).
Chuyển từ README ngày 28/11/2026, giữ nguyên chữ; câu dài tách thành từng gạch.
Nhãn trong README: **Ổn định** (đã chạy với dữ liệu thật), **Thí điểm** (dùng thử, chưa nối hết luồng), **Mới** (mới làm, còn chỗ chưa thử), **Đã gỡ**.

Mục lục

1. [Trạng thái từng phần](#1-trạng-thái-từng-phần)
2. [Các phần của hệ thống](#2-các-phần-của-hệ-thống)
3. [Dữ liệu theo địa bàn và phiên](#3-dữ-liệu-theo-địa-bàn-và-phiên)
4. [Cài đặt — ghi chú](#4-cài-đặt--ghi-chú)
5. [Chạy bằng dòng lệnh](#5-chạy-bằng-dòng-lệnh)
6. [Cây thư mục chính](#6-cây-thư-mục-chính)

---

## 1. Trạng thái từng phần

### Cập nhật tối 29/12/2026 (`main` `4c14420`; VPS vẫn `be39821` deploy 08:34 28/12/2026, đợt sau chưa deploy)

- **Cửa Rust KT-1:** 294/295 tuyến Python có bản Rust (đọc 83, ghi 186, tệp 25); tuyến chưa có còn `buoc-0` giữ Python — 3 tuyến Chỉ in CCCD có bản Rust parity 30/12/2026 chỉ bật bằng dòng đích danh (`CHI_DICH_DANH`), production vẫn Python. Đã mở production 81/85 tuyến đọc + lệnh bước 1/2 (`BANIN_LENH_RUST=buoc-1,buoc-2`) từ 24/12/2026; 4 tuyến đọc giữ so (`quan-tri/so-do`, `quan-tri/truy-van-cham`, `suc-khoe`, `su-kien`); tuyến ghi phần lớn vẫn Python; việc nền Rust 8/8 trong mã, chưa bật. Bỏ điều kiện chờ 30 ngày khi rút Python fallback (Walter chốt 28/12/2026): đủ gate từng tuyến + cover kỹ scenario là rút ngay.
- **Đồng bộ sheet TDP (D2):** hai chiều tự động đã deploy 18/12/2026 (#1127), DB thắng khi xung đột. Mỏ Thổ gỡ ánh xạ Drive 26/12/2026 (#1515), hệ thống không ghi file cá nhân của Walter; file riêng hệ thống chưa ánh xạ, chờ cấu trúc file tổng + file riêng tài khoản kho (#1675); đẩy thật vào file hệ thống (#1290) chưa làm.
- **VBDLIS:** máy chủ tiến độ (#1182), xuất CSV (#1198), bản Rust tien-do (#1365) đã gộp/deploy; tuyến đích danh chưa bật. Walter chốt 28/12/2026 để sau, hỏi sau.
- **i18n / tên tiếng Anh / token:** i18n đợt 145 đã gộp (#1815 tại `main` `3e6e8d1`; các đợt 134 #1799, 135 #1801, 136 #1802, 137 #1811, 138 #1805, 139 #1807, 140 #1812, 141 #1809, 142 #1804, 143 #1808 cũng đã gộp, đợt 144 chưa thấy trên `main` này), tên tiếng Anh đợt 205 đã gộp (#1816 tại `main` `4c14420`; đợt 201 #1797, 202 #1800, 203 #1806, 204 #1813 đã gộp, đợt 200 chưa thấy trên `main` này), docs audit #1674 phần 1–8, phần 10 (#1798), phần 11 (#1810) và phần 12 (#1817) đã gộp (phần 9, 13 chưa thấy gộp trên `main` `4c14420` — phần 14 rà `trang-thai.md` + `nhat-ky-thay-doi.md` làm độc lập), token đóng sau đợt 79 (#1049 đóng 27/12/2026). `changelog.d/` đã bỏ 29/12/2026 (Walter chốt ghi issue/PR/comment là đủ).
- **Bookkeeping:** issue #1715–#1720 đã bổ sung đủ nhãn/assignee/milestone/Project/body ngày 29/12/2026 (#1674).
- **Chỉ in CCCD + một nút Chụp CCCD:** đã gộp #1767/#1768 rạng sáng 29/12/2026 (tab Chỉ in CCCD chụp hai mặt in một tờ A4, mặc định không lưu hồ sơ; một nút Chụp CCCD chụp liên tiếp hai mặt không chờ xử lý mặt trước) — chưa deploy (VPS vẫn `be39821` deploy 08:34 28/12/2026, `main` `4c14420` chưa deploy đợt sau), production chưa dùng được tới khi Kiểm tổng gom exact main xanh rồi deploy.
- **Bản đồ TV:** đã gỡ 22/12/2026, không thêm lại.
- **CI:** hosted trên máy GitHub từ #1185 (26/12/2026); Kiểm nhanh mỗi PR là kiểm bắt buộc; Kiểm tổng 3 shard pytest song song (#1671, xanh #791/#792/#793/#794); máy chính chỉ còn Excel COM thật; CodeQL tuần + chạy tay (#1407, lượt tuần đầu xanh trên `main` 28/12/2026).

### Bước 0, 1 (kèm 2), 4, 5, tình trạng toàn trình

Hoạt động — đã kiểm trên dữ liệu thật (nhánh đơn ĐKĐĐ chưa có GCN `--loai ddk` mới kiểm trên dữ liệu giả; Bước 2 tự chạy sau Bước 1 từ 16/11/2026 mới kiểm bằng test)

### Bản đồ (đọc .dgn, trang Bản đồ, bộ bản đồ)

Hoạt động — đọc .dgn cần MicroStation V8i trên máy

### Báo cáo ngày theo mẫu trong code

Hoạt động (mẫu 12/11/2026 theo khung file "BÁO CÁO CÔNG VIỆC" người dùng gửi, thay mẫu mỗi ngày một dòng của 09/11; trên giao diện là tab của trang Tiến độ; bản web 17/11/2026: cùng tab, file trên máy chủ trung tâm)

### Giao diện web cục bộ 8501

Phạm vi: Giao diện web cục bộ 8501 (`chay_giao_dien.bat`, khay hệ thống, chế độ "Trên máy này", gói đóng gói Nuitka)

**Đã gỡ 24/11/2026** — mọi trang làm trên máy chủ trung tâm (dòng Bản web dưới)

### Nhập đơn đăng ký (trang Nhập đơn đăng ký, in từ trình duyệt)

Mới 10/11/2026 — kiểm bằng test trên dữ liệu giả, trình duyệt trên máy và in thử ra PDF khổ A4 (Chrome); chưa in trên máy in thật.

- CCCD + chữ ký từ điện thoại, Xuất file (Word / PDF), Lưu vào hồ sơ (10–11/11/2026): test lõi + test API (`tests/api/test_api_nhap_don.py`) + ảnh / mã QR giả gửi thẳng vào phiên đơn trên máy; cắt thẻ kiểu bản quét (11/11/2026): bộ đo ảnh tổng hợp + hai ảnh CCCD thật trên Mac; chưa thử Edge trên Windows; đơn đã lưu theo ngày + sửa / xóa / chụp lại CCCD (11/11/2026): test API + Vitest + trình duyệt trên dữ liệu giả (lưu thật qua Edge), chưa dùng với hồ sơ thật.
- Phiếu kê thửa (24/11/2026): test lõi + API (cả máy chủ trung tâm) với model OCR giả, RapidOCR thật trên phiếu giả in qua Edge (đọc đủ dòng), trình duyệt với dữ liệu giả (đọc → áp dụng vào đơn nhiều thửa); chưa thử với phiếu người dân viết tay thật

### Tiếp nhận hồ sơ từ điện thoại qua máy chủ LAN cổng 8510

Phạm vi: Tiếp nhận hồ sơ từ điện thoại qua máy chủ LAN cổng 8510 (trang Tiếp nhận hồ sơ chế độ trên máy, trang web điện thoại)

**Đã bỏ 16/11/2026** — thay bằng máy chủ trung tâm + Bá Nin Quét (dòng dưới).

- Từ 09/11/2026 tới lúc bỏ chỉ kiểm bằng test, trình duyệt và camera giả trên dữ liệu giả, chưa thử điện thoại thật.
- Mô-đun còn dùng chung ở `scripts/may_chu/`: cắt trang GCN theo tờ giấy + làm rõ màu khi ghép PDF (13/11/2026) vẫn **tắt mặc định** (`MAY_CHU_CAT_GIAY`, `MAY_CHU_LAM_RO_PDF`) — đo trên 400 trang GCN quét, chưa đo trên ảnh điện thoại thật ([cac-buoc.md](cac-buoc.md) mục 5c)

### Chia phiên Rà soát cho nhiều người + gộp bảng trả về

Phạm vi: Chia phiên Rà soát cho nhiều người + gộp bảng trả về (nút Chia / Gộp của trang Rà soát OCR)

Mới 13/11/2026 — so ba chiều theo ID dòng (bản gốc lúc chia · bảng chính · bảng trả về), tự gộp chỗ không đụng nhau, chọn tay chỗ xung đột; kiểm bằng test lõi + test API + Vitest và chạy thử đầu-cuối trên trình duyệt với dữ liệu giả; chưa dùng với phiên thật.

- 13/11 tối: chia theo số phần (bỏ ô tên người), phiên đã kiểm hết vẫn chia đều, bảng đồng nghiệp sửa trực tiếp nạp vào là so thẳng với bảng chính

### Rà soát OCR trên máy chủ trung tâm (địa bàn theo ô Địa bàn làm việc)

Mới 15/11/2026 — nhiều người cùng rà soát một bảng, khóa theo dòng (hai người sửa một dòng: người sau đọc lại, giữ ô đã gõ); kiểm bằng test máy chủ + Vitest, chạy thử trên trình duyệt với máy chủ trung tâm cục bộ và dữ liệu giả, quyền gọi lệnh của app kiểm trong app thật; chưa thử cả chuỗi trong app.

- 15/11 tối: phần người khác lưu / thêm / xóa tự hiện (luồng sự kiện, tự nối lại khi đứt) — thử bằng hai tài khoản trên trình duyệt, cả với máy chủ Oracle thật qua Internet; xuất báo cáo Bước 5, tải về và đánh dấu bàn giao ngay trên trang (nút Báo cáo Bước 5); trang Sổ theo dõi trên máy chủ trung tâm (lưu theo dòng) — thử với máy chủ Oracle thật ([docs/giao-dien.md](giao-dien.md) mục 4).
- 16/11: Bước 2 chạy được trên máy chủ (thêm thửa của một phiên vào sổ mà không nhập đè — tự chạy khi Bước 1 phân loại xong, không có nút; [docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5h); thửa người khác vừa lưu tự hiện trên trang Sổ theo dõi — thử trên trình duyệt với máy chủ trung tâm cục bộ, dữ liệu giả; trang Sổ theo dõi trên máy chủ trung tâm sắp theo cột và lọc *Chỉ dòng có cảnh báo* như trên máy; lưu *Đã kiểm* / *Loại bỏ* ở Rà soát trên máy chủ trung tâm thì sổ theo dõi tự được đánh dấu sau khoảng một phút (test chạy script Bước 5 thật trên dữ liệu giả); hộp Báo cáo Bước 5 có số hồ sơ đã bàn giao / chờ bàn giao và bảng Hồ sơ của bảng; Chia / Gộp bảng rà soát dùng được trên máy chủ trung tâm (ZIP dựng lúc tải, gộp kiểm từng ô — thử trên trình duyệt với máy chủ cục bộ, dữ liệu giả).
- 16/11: bốn phần này (sắp theo cột, ghi sổ nền, số bàn giao, Chia / Gộp) đã chạy trên máy chủ Oracle qua API với địa bàn giả; sắp theo cột đo trên sổ thật 28.631 dòng 0,5–0,9 giây; chưa thử trong app thật.
- Chia / Gộp trên máy chủ: ZIP tải dạng luồng bằng vé (24/11: dùng 12 giờ, tải tiếp được), lần nạp gộp sống qua lần khởi động lại máy chủ, chặn rà soát khi phiên đang OCR Ép chạy lại (test máy chủ + Vitest; đã lên Oracle 16/11/2026 cùng bản `03991a85`, chưa thử ở đó).
- 17/11: hộp Báo cáo Bước 5 xuất được **một báo cáo gom cả xã** (ô *Báo cáo của*: Phiên này / (cả xã), *Kèm đơn ĐKĐĐ*) và có ba ô số Đã kiểm / Chưa kiểm / Loại bỏ như Bước 5 trên máy — test máy chủ chạy Bước 5 thật trên dữ liệu giả + Vitest; chưa bấm trên trình duyệt, chưa lên Oracle (cần chạy migration `b6f1d3a8c920`); 17/11: hộp có thêm ô *Xuất kèm hồ sơ GCN/GT* như Bước 5 trên máy — máy chủ xếp file GCN / GT bằng chính Bước 5, gói tải về là một file ZIP dựng dạng luồng lúc tải (nút *Hồ sơ*, không cất ZIP trên máy chủ; 24/11: vé dùng 12 giờ, đứt mạng thì trình duyệt tải tiếp từ chỗ đứt — HTTP Range); test máy chủ chạy Bước 5 thật trên dữ liệu giả + Vitest, chưa bấm trên trình duyệt, chưa lên Oracle, chưa thử gói nhiều GB ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5g).
- 29/11 (CN-4): hộp Báo cáo Bước 5 có ô **Đánh dấu đã bàn giao khi xuất xong** (mặc định tắt) — máy chủ đánh dấu sổ bàn giao khi báo cáo xong; test máy chủ (xuất giả, đạt / chưa đạt kiểm công thức / không hồ sơ) + Vitest + ca nhường của cửa Rust; chưa thử tay trên trình duyệt, chưa lên Oracle
- 17/11: trang Sổ theo dõi trên máy chủ trung tâm có cột **Xem hồ sơ** (thay cột Mở hồ sơ của bản trên máy) — xem PDF của hồ sơ trong kho tệp máy chủ, hồ sơ nhiều file thì chọn; test máy chủ + Vitest, chưa bấm trên trình duyệt, chưa lên Oracle ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5h).
- 18/11: nút **Chuyển sang Bảng** — sửa mọi dòng của hồ sơ trong một bảng, **Lưu, Đã kiểm cả hồ sơ** một lần, **Đồng bộ thửa** (cả máy này lẫn máy chủ trung tâm): Vitest + trình duyệt với dữ liệu giả ở chế độ máy; chưa thử trên máy chủ trung tâm, chưa lên Oracle

### Bản đồ trên máy chủ trung tâm (quản trị viên đẩy bản đồ lên bằng `trung_tam.day_len`)

Mới 15/11/2026 (GĐ4) — nhiều người cùng xem tờ, lớp tất cả tờ, Cần quy chủ, tìm thửa theo tên chủ; quy chủ ngay trên thẻ thửa (16/11/2026 — người có quyền sửa địa bàn, phần sửa nằm riêng trên máy chủ, lượt đẩy sau không xóa và kéo về máy quản trị).

- Kiểm bằng test máy chủ (từng tuyến khớp giao diện trên máy, dữ liệu giả) + Vitest; bộ bản đồ thật Cẩm Lý trên máy chủ cục bộ khớp hoàn toàn với trang trên máy, 198 tờ nạp 1,3 giây trên trình duyệt; bản đồ Cẩm Lý đã có trên máy chủ Oracle (198 tờ 0,6 giây khi đã nhớ, 4,6 MB trên dây — [docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5j); chưa thử trong app thật

### Bản đồ không cần mạng trong app Bá Nin (Windows; Bá Nin Quét Android tự tải từ 0.3.3)

Mới 19/11/2026 — mở app có mạng thì bản đồ của địa bàn tự tải sẵn (chỉ tờ đổi); mất mạng trang Bản đồ đọc bản lưu, app 0.8.0 mở lúc mất mạng vào thẳng trang Bản đồ ([docs/app-windows.md](app-windows.md) mục 5g).

- Kiểm bằng Vitest + `cargo test`; chưa thử trong app thật, chưa phát app 0.8.0

### Trang vỏ app Windows sáng/tối theo hệ thống + nút chọn tay (#1047)

Mới 28/12/2026, nút chọn tay 30/12/2026 — trang của app (`vo_app/src`) theo sáng/tối hệ thống như bản web mặc định, nút ở đầu trang cho chọn tay theo hệ thống / sáng / tối và lưu ở origin vỏ (thắng hệ thống), hệ điều hành đổi thì trang đổi theo khi đang để theo hệ thống ([docs/app-windows.md](app-windows.md) mục 1); trước đây vỏ chỉ sáng, rồi chưa có nút chuyển riêng.

- Kiểm bằng Vitest vỏ (`vo_app/tests/sang-toi.test.ts`, `tests/ngon-ngu.test.ts`) + dựng Vite; chưa kiểm thị giác app Windows thật, vỏ vẫn không đọc được lựa chọn tay sáng/tối trên bản web (khác origin) nên hai nơi chọn riêng

### Tiếp nhận hồ sơ + đơn ĐKĐĐ qua máy chủ trung tâm

Phạm vi: Tiếp nhận hồ sơ + đơn ĐKĐĐ qua máy chủ trung tâm (trang Tiếp nhận hồ sơ; trang Nhập đơn; Bá Nin Quét Android ghép bằng mã QR một lần)

Mới 15/11/2026 — điện thoại gửi qua Internet, không cần máy tính bật; chuyển = máy chủ ghép PDF + việc OCR cho máy thợ.

- Kiểm bằng test máy chủ, Vitest, trình duyệt với máy chủ trung tâm chạy trên máy dev + dữ liệu giả (gửi giả từ "điện thoại" thấy ngay trên trang, lưu mã, chuyển); 16/11/2026 thêm phần máy chủ 8510 từng có (sửa trang, chỉnh 4 góc, khoanh vùng mã, máy chủ đọc mã bìa, thu hồi, dọn ảnh, tripod, form Nhập đơn lưu lên máy chủ) — test máy chủ trên CSDL thử; chưa thử trong app thật, máy thợ chưa nhận việc OCR ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5m).
- 18/11/2026: đơn lưu ở trang Nhập đơn trên máy quản trị lên cột *Theo ngày* của bản web qua `day_len` (đúng ngày lưu, người làm *Máy quản trị*) — test máy chủ, chưa chạy với sổ đơn thật ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5i)
- 29/11/2026 (CN-11): Lịch sử thao tác + Hoàn tác ở trang Tiếp nhận (bảng `tn_lich_su` do trigger ghi) — test API trên CSDL thử (lùi đủ 10 loại thao tác về đúng trạng thái trước, chặn hồ sơ đã chuyển / Thu hồi / đổi tiếp / ảnh mất, Hủy chỉ người gửi) + Vitest khung Lịch sử; chưa thử tay trên trình duyệt, chưa lên Oracle, chưa đo trên bảng nhật ký cỡ thật ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5m, *Hoàn tác*)

### Bản web

Phạm vi: Bản web: làm bằng trình duyệt ở `https://banin.id.vn` (nút *Vào làm việc* → `/lam-viec/`), đăng nhập Google (các trang trên máy chủ trung tâm, OCR / đọc mã / đọc DGN ở máy thợ, Bước 1 máy chủ chạy ngay; Quản trị cho quản trị viên)

Mới 16/11/2026 (GĐ9) — test API + Vitest, thử với máy chủ trung tâm chạy trên máy (CSDL thử, dữ liệu giả).

- Đang chạy trên máy chủ Oracle từ 16/11/2026: người dùng đã đăng nhập Google thật và in thử PDF ở trang Nhập đơn; lớp bảo mật (header / CSP, đường lạ, giới hạn đăng nhập `429`, trần cỡ yêu cầu `413`) đã thử trên Oracle.
- Trang Hỏi đáp trên bản web (16/11/2026 tối): test máy chủ + Vitest + trình duyệt với máy chủ trung tâm chạy trên máy; đã lên Oracle, chưa mở sau đăng nhập ở đó.
- Trang Quản trị trên bản web có đủ các mục địa bàn — Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ (16/11/2026 tối): test máy chủ + Vitest + trình duyệt với máy chủ trung tâm chạy trên máy; đã lên Oracle, chạy thử đủ vòng đọc / ghi ngay trên máy chủ trong một giao dịch rồi hủy — đều đúng (lưu lại bảng thật của Cẩm Lý không đổi thôn nào), chưa mở trang sau đăng nhập ở đó.
- 17/11/2026: máy quản trị đẩy dữ liệu lên (`day_len`) không ghi đè khai báo địa bàn vừa sửa trên bản web (`--keo-khai-bao` / `--ghi-de-khai-bao`), quản trị viên vào được bản web khi máy chủ chưa có địa bàn — chưa lên Oracle; ô Thôn / TDP ở đầu trang của bản web như bản trên máy (nhớ thôn theo từng địa bàn; trang Bản đồ, Nhập đơn theo thôn đang chọn) — Vitest với máy chủ giả, chưa bấm trên trình duyệt, chưa lên Oracle.
- Trang Tiến độ trên bản web, phần số liệu (17/11/2026 — sáu ô số, các thanh, ba tab Quy chủ và phân loại / Hồ sơ OCR theo thôn / Mọi địa bàn — 18/11/2026 bỏ tab Mọi địa bàn, thêm tab Tờ bản đồ; số Bước 1 theo lần quản trị viên đẩy lên gần nhất; lượt hai cùng ngày: tab Theo thời gian với mốc chụp hàng ngày lưu trên máy chủ + báo cáo gom cả xã, tab Báo cáo ngày với file BÁO CÁO CÔNG VIỆC trong cây tệp của địa bàn trên máy chủ): test máy chủ so với giao diện trên máy trên cùng địa bàn giả + Vitest; chưa mở trên trình duyệt, chưa lên Oracle.
- Chưa thử: việc qua máy thợ thật trên bản web, app Bá Nin 0.7.0 với Gmail thật.
- 17/11/2026 (làm nốt bốn chỗ còn lệch): trang Chạy bước Excel lưu được danh sách đã làm của địa bàn từ ô *Tổng hợp thửa đã xử lý*; lệnh đẩy của máy quản trị không âm thầm thay danh sách đã làm, Bước 1 vừa chạy ở máy thợ, file Báo cáo ngày vừa sửa trên bản web; trang Đổi tên theo mã GCN hỏi lại khi đổi địa bàn còn dòng đã sửa — test máy chủ + Vitest, chưa bấm trên trình duyệt, chưa lên Oracle.
- Trang Nhập đơn (17/11/2026): mỗi người chỉ thấy đơn do mình lưu, quản trị viên thấy đơn của mọi người kèm ô *Người làm* (lọc, In cả ngày); nút *Ghép điện thoại* lên hàng nút trên bản xem trước — test máy chủ + Vitest + bấm trên trình duyệt với máy chủ trung tâm chạy trên máy (dữ liệu giả), chưa lên Oracle.
- Trang Tiến độ đủ số như bản trên máy (17/11/2026): *Hồ sơ quét* tính cả hồ sơ đã OCR của phiên, lệnh đẩy `day_len` mang báo cáo Bước 5 đã xuất và mốc chụp hàng ngày của máy quản trị, phiên Bước 1 có *Xong lúc* — test máy chủ (lượt đẩy giả rồi đọc trang Tiến độ), chưa lên Oracle, chưa chạy `day_len` thật (đưa lên rồi máy quản trị phải chạy lại `day_len` thì bản web mới đủ số).
- Tab Báo cáo ngày có nút **Mở trên Google Sheets** (bản Google Sheet cố định của báo cáo trên Drive tài khoản kho, link không đổi) và **Chia sẻ** (cho Gmail của lãnh đạo quyền xem) — 18/11/2026, test máy chủ với Drive giả + Vitest, chưa thử với Drive thật, chưa lên Oracle.
- 28/11/2026 (`docs/ke-hoach-cai-thien.md` CN-4): nút **Đẩy dữ liệu từ máy quản trị** ở trang Tiến độ (chỉ quản trị viên) xếp việc `day_len` cho máy thợ trên máy quản trị, Bước 1 phân loại xong máy chủ tự xếp; nút **Thêm tổ dân phố** ở trang Chạy bước Excel thay dòng lệnh `--dot` / `--tdp` — test máy chủ (lệnh đẩy giả) + Vitest, chưa chạy `day_len` thật qua máy thợ, chưa lên Oracle; máy thợ bản Rust chưa có loại việc này.
- Bước 1 của trang Chạy bước Excel chạy ngay trên máy chủ, không qua máy thợ (18/11/2026 — nút **▶ Chạy Bước 1**, khung đang chạy + Log + ⏹ Dừng): test máy chủ có một lượt `1_process_land_data.py` thật qua máy làm việc của máy chủ + Vitest, chưa bấm trên trình duyệt, chưa lên Oracle — [docs/ban-web.md](ban-web.md)

### Trang Bá Nin · Điện thoại

Phạm vi: Trang Bá Nin · Điện thoại (bản web, `/lam-viec/chup` — quét mã Ghép điện thoại của trang Tiếp nhận / Nhập đơn bằng camera, không cần app): Hồ sơ (chụp GCN / GT), CCCD + ký, Ký bù, Tripod

CCCD + ký mới 18/11/2026 — test máy chủ + Vitest + trình duyệt cỡ điện thoại với máy chủ trung tâm chạy trên máy (dữ liệu giả).

- Hồ sơ, Ký bù, Tripod mới 19/11/2026 (cho iPhone chưa có app) — test máy chủ + Vitest; chưa thử trên iPhone thật

### Đổi tên PDF hồ sơ quét theo mã GCN (trang Đổi tên theo mã GCN)

Thí điểm 10/11/2026 — đo trên 62 PDF quét thật: RapidOCR một mình đúng 61/62 (1 ca "chắc" mà sai: I đọc thành L), có đối chiếu model OCR + người tick thì đổi đúng 62/62; mới làm dạng mỗi PDF một hồ sơ, chưa làm thư mục hồ sơ có GCN + GT riêng, chưa nối vào Bước 0 / Bước 4

Bảng đầy đủ (script, đã kiểm trên gì): [docs/kien-truc.md](kien-truc.md) mục 7.

---

## 2. Các phần của hệ thống

### Luồng Excel đất đai (Bước 0 → 1)

- Kiểm tra → gộp/lọc/phân loại thửa, phân loại xong tự chạy Bước 2: sổ theo dõi từng thửa (xã, tờ / thửa 2 và 3 cấp; xác minh chủ, GCN; hồ sơ quét GCN/GT và đơn ĐKĐĐ đã thu).
- Bước 3 (đơn Word hàng loạt từ sổ) gỡ 16/11/2026 — đơn đăng ký làm từng người ở trang Nhập đơn đăng ký

Thành phần: `scripts/0_kiem_tra.py`, `1_process_land_data.py` (`--roi-buoc-2`), `2_gcn_tracker.py`

### Luồng hồ sơ quét OCR (Bước 4 → 5)

- Tiếp nhận PDF / ảnh chụp (ghép thành PDF), OCR bằng GPT qua 9router (Tesseract đang tắt), ghép GT ↔ GCN → bảng rà soát `Rà soát <thôn>.xlsx` → báo cáo theo mẫu Excel BIEU 01 và quy định nhập `cachnhap.txt` (05/11/2026; từng thôn hoặc gom cả xã), tính lại công thức bằng LibreOffice và kiểm, tự đánh dấu *Đã thu GCN* trong sổ theo dõi.
- Đơn đăng ký đất đai đã ký + CCCD của thửa **chưa có GCN** đi nhánh riêng `--loai ddk` (05/11/2026): mỗi hồ sơ một thư mục con trong `dau_vao/bieu_mau_da_ky/<thôn>/`, máy đọc tờ / thửa trên đơn, đặt mã `CHUACOGIAY_<mã xã>_<tờ>_<thửa>`, phiên `ddk_<thôn>`, BIEU 01 *Loại 5*, file xuất `<C>-GCN.pdf` / `<C>-GT.pdf`

Thành phần: `scripts/4_ocr_processor.py`, `5_export_ocr_report.py`, `scripts/ocr/` (`don_dkdd.py` cho đơn), `danh_gia_ocr.py` (chấm điểm theo bộ chuẩn)

### Tiếp nhận hồ sơ từ điện thoại (qua máy chủ trung tâm)

- Điện thoại cài app **Bá Nin Quét** (Android) ghép với máy chủ trung tâm bằng mã QR một lần (nút **Ghép điện thoại** ở trang Tiếp nhận hồ sơ / Nhập đơn đăng ký, trong app Bá Nin đã đăng nhập), chụp GCN / GT và gửi qua Internet — không cần máy tính bật, không cần cùng Wi-Fi; máy chủ chuẩn hóa ảnh, đọc mã bìa bằng RapidOCR, kiểm lô; trang **Tiếp nhận hồ sơ** kiểm / sửa mã, sửa trang, thu hồi, rồi **Chuyển vào OCR** (máy chủ ghép PDF, xếp việc OCR mỗi thôn cho máy thợ).
- Chế độ tripod (điện thoại trên giá, máy tính bấm chụp F8 / F9) và chụp CCCD / ký cho đơn cũng qua máy chủ trung tâm.
- Máy chủ tiếp nhận LAN cổng 8510 (09/11/2026, máy này làm máy chủ trong Wi-Fi, ghép PIN, trang web điện thoại) đã bỏ 16/11/2026

Thành phần: `trung_tam/tiep_nhan.py`, `trung_tam/routers/tiep_nhan.py`, `trung_tam/routers/tripod.py`, `scripts/may_chu/` (mô-đun dùng chung: ảnh, đọc mã, kiểm lô, nắn 4 góc, cắt thẻ CCCD…), `ui/web/src/components/tiep_nhan/`

### Nhập đơn đăng ký (10/11/2026)

- Gõ thông tin người kê khai và thửa đất trên giao diện (Kính gửi, địa danh dòng ký theo địa bàn đang làm, ngày làm đơn là hôm nay — không phải nhập; địa chỉ chọn theo thôn, loại đất chọn một hay nhiều mã — "ODT+CLN" — hoặc gõ tay, thời điểm sử dụng gõ năm hoặc chọn ngày, giấy tờ nộp kèm mặc định CCCD), máy điền vào ba mẫu Word (`data/templates/word/`, hàm điền ở `scripts/don_word.py`) rồi in ngay từ trình duyệt (khổ A4) cho người dân ký thay cho viết tay; tải được file Word.
- Ảnh CCCD hai mặt + chữ ký (chọn file trên máy, hoặc chụp / ký trên điện thoại Bá Nin Quét qua máy chủ trung tâm): tự điền họ tên, số CCCD (mã QR trên thẻ), in kèm chữ ký và trang CCCD đúng cỡ, **Xuất file** (Word hoặc PDF — PDF gộp đơn + CCCD), **Lưu vào hồ sơ** thành hồ sơ đơn ĐKĐĐ chưa có GCN cho Bước 4  (trên giao diện mới các nút này chưa nối — phiên riêng).
- **Phiếu kê thửa** (24/11/2026): in phiếu trắng STT / Tờ / Thửa / Diện tích / Xứ đồng cho người dân tự ghi, đọc lại Tờ / Thửa bằng RapidOCR (ô không chắc mới nhờ model OCR — 27/11/2026) để điền đơn nhiều thửa.
- **Có chung quyền** (27/11/2026): tích ô, nhập danh sách người sử dụng chung — đơn in kèm trang Mẫu số 15a (khổ ngang) đã điền

Thành phần: `trung_tam/routers/nhap_don.py`, `nhap_don_phieu.py`, `ui/core/phieu_ke_thua.py`, `ui/core/don_dang_ky.py`, `scripts/don_word.py`

### Đổi tên PDF hồ sơ quét theo mã GCN (thí điểm 10/11/2026)

- Trang rời **Đổi tên theo mã GCN**: chọn một thư mục; máy quét mọi trang của từng PDF để tìm bìa GCN (GCN ở đầu / giữa / cuối file) và đọc số phát hành bằng RapidOCR (offline), tùy chọn (tắt sẵn, để so sánh) cho model OCR đọc lại **riêng ảnh cắt dòng mã**; người xem ảnh mã cạnh mã đề xuất, sửa / tick rồi đổi tên thành `<Mã>.pdf` (bật *Nối -GCN vào tên* thì `<Mã>-GCN.pdf`; không ghi đè); file có từ hai GCN (13/11/2026) thì mỗi GCN một dòng, cắt riêng các trang GCN thành `<Mã>.pdf`, file gốc tách đủ thì chuyển vào `_goc`; mỗi lần bấm đổi / tách ghi một file nhật ký riêng `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx`, mỗi lượt đọc mã một file `nhat_ky_doc_ma_<ngày>_<giờ>.xlsx` trong thư mục; đọc song song nhiều luồng theo gợi ý từ CPU / RAM của máy.
- Chưa nối vào Bước 0 / Bước 4

Thành phần: `scripts/doi_ten_gcn.py` (chạy ở máy thợ — `trung_tam/tho.py`), `ui/web/src/components/may_tho/DoiTenTrungTam.vue`

### Bản đồ

Đọc bản đồ địa chính .dgn qua MicroStation V8i (COM) ra JSON từng tờ — quản trị viên thêm bộ, tải .dgn và đọc ở trang Quản trị, mục Bộ bản đồ; trang Bản đồ (chỉ xem và quy chủ) tô màu theo Bước 1, cập nhật từ thực địa, chồng lớp so sánh các bộ bản đồ (mỗi xã cũ một bộ)

Thành phần: `scripts/xuat_ban_do.py`, `scripts/ban_do/`, `ui/core/ban_do.py`, `trung_tam/routers/ban_do.py`, `quan_tri_ban_do.py`

### Báo cáo ngày

File BÁO CÁO CÔNG VIỆC tự tạo theo mẫu trong code (sheet TỔNG HỢP + mỗi thôn / TDP một sheet sáu dòng loại đất), ghi số lũy kế hôm nay của từng thôn theo tờ bản đồ; tổng phân khai tự tính từ danh sách phân loại Bước 1 chia theo thôn (như Bước 1 Tách theo thôn), kèm sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý; thửa trên hồ sơ không có trong danh sách phân loại tách riêng ở phần Chưa khớp danh sách phân khai; số đã bàn giao VPĐK nhập tay trên giao diện; lịch 2 giờ/lần

Thành phần: `scripts/bao_cao_ngay.py`

### Tiến độ

- Trang tổng quan: tiến độ mọi địa bàn và từng thôn (đã OCR, đã kiểm, báo cáo, Đã thu GCN theo sổ), việc tiếp theo, biểu đồ tuần / tháng; chụp mốc mỗi ngày cho số không có giờ.
- Số liệu, tab Theo thời gian, mốc chụp và tab Báo cáo ngày từ máy chủ trung tâm

Thành phần: `ui/core/tien_do.py`, `ui/core/tien_do_hien.py`, `trung_tam/routers/tien_do.py`, `trung_tam/routers/tien_do_bao_cao_ngay.py`

### Tình trạng toàn trình

Bước nào xong, còn thiếu trường gì, lệnh cho bước tiếp

Thành phần: `scripts/tinh_trang.py`

### Giao diện web

- SPA Vue 3 / Nuxt UI dựng sẵn (`ui/web/dist`, thay Streamlit từ 11/2026) do máy chủ trung tâm phục vụ ở `https://banin.id.vn/lam-viec/` — mở bằng trình duyệt (đăng nhập Gmail) hoặc app Bá Nin; các trang gom theo luồng (Tiến độ, có tab Báo cáo ngày — Chạy bước Excel, Sổ theo dõi, Bản đồ — Nhập đơn đăng ký, Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy bước OCR, Rà soát OCR — Hỏi đáp; Quản trị (`/quan_tri`) chỉ cho quản trị viên: giao diện quản trị riêng với các mục Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Bộ bản đồ, Tờ bản đồ, Người dùng, Thiết bị, Nhật ký; Cài đặt chỉ trong app).
- Việc nặng chạy ở máy chủ (Bước 1) hoặc máy thợ (Bước 4, đọc mã GCN, đọc .dgn).
- Giao diện cục bộ 8501 (`chay_giao_dien.bat`, khay hệ thống, chế độ "Trên máy này") và gói đóng gói Nuitka gỡ 24/11/2026

Thành phần: `ui/web/` (`src/` nguồn, `dist/` bản dựng), `trung_tam/routers/web.py`, `ui/core/`

### App Bá Nin Quét

- App **Bá Nin Quét** (quét hồ sơ trên Mac / iPhone / Windows — Swift, C#; trước 13/11/2026 tên SmartDoc Scanner) nằm riêng trong [ba-nin-quet/](../ba-nin-quet/README.md) từ 13/11/2026: tài liệu, test, cách dựng và phát hành của nó ở đó; không dùng chung mã, test hay bản dựng với phần Python / giao diện web dưới đây.

---

## 3. Dữ liệu theo địa bàn và phiên

Dữ liệu tổ chức theo **địa bàn** (`data/<tỉnh>/<phường>/`) rồi **phiên** (`dot/<mã phiên>/`): Bước 1 (kèm Bước 2) một phiên cho mỗi tổ dân phố — sổ theo dõi dùng chung cả địa bàn, Bước 4–5 một phiên lâu dài `dot/ocr_<đơn vị>` cho mỗi thôn / tổ (đơn ĐKĐĐ chưa có GCN: `dot/ddk_<thôn>` riêng; danh sách thôn của địa bàn ở `thon.json`, mã xã ở `dia_ban.json` — quản trị viên khai ở trang Quản trị) — hồ sơ tải thêm dần vào cùng phiên. Chi tiết: [docs/kien-truc.md](kien-truc.md).

---

## 4. Cài đặt — ghi chú

```bash
pip install -r requirements.txt -r requirements-cpu.txt -r trung_tam/requirements.txt -c constraints.txt   # máy GPU: bỏ requirements-cpu.txt (docs/cai-dat.md mục 1)
```

- Luôn chạy với `python -X utf8` (console Windows mặc định cp1252).
- **LibreOffice** (`C:\Program Files\LibreOffice\program\soffice.exe`): tính lại công thức báo cáo, đọc .xls/.ods.
- **MicroStation V8i**: chỉ để đọc .dgn (trang Quản trị, mục Bộ bản đồ — máy quản trị viên); không có thì các phần khác vẫn chạy, tờ đã đọc vẫn xem được ở trang Bản đồ.
- **Node 24 + npm 11**: chỉ khi sửa giao diện Vue (`cd ui/web ; npm ci ; npm run build`); chạy giao diện không cần — bản dựng `ui/web/dist` không còn trong kho mã (#1676): workflow `dung-dist.yml` dựng từ `main` và giữ artifact 90 ngày, `dua_len.py` tải đúng bản khi đưa lên máy chủ.
- **9router** chạy trên máy OCR (`http://localhost:20128`); khóa đặt trong `.secrets/khoa_api.env` một dòng `NINE_ROUTER_API_KEY=<khóa>` (hoặc `setx`). OCR chỉ chạy ở máy có 9router; Tesseract đang tắt.
- **GPU** (tùy chọn): thay `onnxruntime` bằng `onnxruntime-directml` (card bất kỳ) hoặc `onnxruntime-gpu[cuda,cudnn]` (NVIDIA) thì RapidOCR (tọa độ ô, đọc mã GCN) chạy GPU, CPU nhẹ hẳn; không có thì chạy CPU, dùng tối đa nửa số luồng CPU. Có gói GPU mà thiếu thư viện CUDA / cuDNN thì log báo `⚠ RapidOCR: máy có gói GPU … nhưng onnxruntime đang chạy CPU` kèm cách cài, không lùi về CPU âm thầm (11/11/2026) ([docs/cai-dat.md](cai-dat.md)).
- Sau khi clone: mở trang Quản trị của giao diện (mục Quản trị ở thanh bên), thêm tỉnh ở mục Tỉnh / thành phố rồi tạo địa bàn bằng nút Thêm xã / phường, đặt file đầu vào vào `data/<tỉnh>/<phường>/dau_vao/`. `.secrets/` và `data/` không nằm trong kho mã.

Đầy đủ (Tesseract tùy chọn): [docs/cai-dat.md](cai-dat.md).

---

## 5. Chạy bằng dòng lệnh

Giao diện: mở `https://banin.id.vn` (nút *Vào làm việc*, đăng nhập Gmail được cấp quyền) hoặc app Bá Nin trên Windows — mọi trang làm trên máy chủ trung tâm, việc OCR / đọc mã / đọc .dgn ở máy thợ ([docs/giao-dien.md](giao-dien.md), [docs/may-chu-trung-tam.md](may-chu-trung-tam.md)). Giao diện cục bộ 8501 (`chay_giao_dien.bat`, khay hệ thống) đã gỡ 24/11/2026.

Dòng lệnh, tối thiểu cho mỗi luồng (`<địa bàn>` = `<tỉnh>/<phường>`, một mã phiên dùng chung các bước của luồng):

```bash
python -X utf8 scripts/0_kiem_tra.py --luong excel --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --dot <mã phiên>
python -X utf8 scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>" --roi-buoc-2   # kèm Bước 2: sổ theo dõi
python -X utf8 scripts/2_gcn_tracker.py --input "data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx"   # Bước 2 riêng (khi cần)
```

```bash
python -X utf8 scripts/4_ocr_processor.py --don-vi "<thôn / tổ>" --engine llm --workers 4   # sắp hồ sơ, ghép ảnh, chỉ OCR hồ sơ chưa OCR (+ OCR lại hồ sơ chưa OCR xong)
python -X utf8 scripts/5_export_ocr_report.py --dot ocr_<tên đơn vị dạng mã>      # một thôn; --ca-xa = gom mọi thôn đã OCR xong
```

OCR theo đơn vị (29/10/2026): hồ sơ của một tổ / xã nằm ở `dau_vao/ho_so_quet/<đơn vị>/<Mã>/`, kết quả ở phiên lâu dài `dot/ocr_<đơn vị>`; tải thêm rồi chạy lại thì chỉ hồ sơ mới được OCR và nối dòng vào bảng rà soát; hồ sơ còn trang chưa OCR được (hết hạn mức…) được OCR lại ở lần chạy sau (30/10/2026). Lệnh cũ `--dot <mã phiên> --source <thư mục>` vẫn chạy như trước. OCR theo thôn (02/11/2026): đơn vị là thôn trong `data/<tỉnh>/<xã>/thon.json` (không phụ thuộc Bước 1), ảnh chụp ghép thành PDF trước khi OCR, Bước 5 gom nhiều thôn vào `bao_cao_ocr/` và tự đánh dấu sổ theo dõi; `0_kiem_tra.py --luong ocr` chỉ còn chạy tay.

Danh sách hồ sơ **đã làm** (07/11/2026, `scripts/da_lam.py`): báo cáo BIEU 01 của những hồ sơ đã thu, đã nhập trước đây (Biểu 1) đặt ở `dau_vao/excel/`, khai một lần ở trang Quản trị (mục Xã / phường, tab Thông tin, khung Danh sách đã làm → `dia_ban.json` `"da_lam"`). Hồ sơ có mã GCN trong đó: Bước 4 không OCR (`--ke-ca-da-lam` để vẫn OCR), Bước 5 không xuất và không đánh dấu sổ (ghi DoiChieu), trang Rà soát OCR báo; dòng chỉ trùng tờ/thửa chỉ được ghi chú.

Sổ **bàn giao** (14/11/2026, `scripts/ban_giao.py`): mang báo cáo Bước 5 đi bàn giao rồi bấm *Đánh dấu đã bàn giao* ở bảng *Báo cáo đã xuất* → hồ sơ vào `ban_giao/so_ban_giao.xlsx`; lần xuất sau không có lại chúng (đợt `_dot2`…), hồ sơ sửa sau bàn giao xuất bản bổ sung (`--chi-sua-sau-ban-giao`), `--ke-ca-da-ban-giao` xuất cả. Trang Tiến độ có thanh / cột Đã bàn giao, Chờ bàn giao; Báo cáo ngày tự đếm cột *Đã bàn giao VPĐK* từ sổ (số nhập tay thắng). Trên máy chủ trung tâm (24/11/2026, `trung_tam/ban_giao_drive.py`) mỗi báo cáo xuất xong tự được chép — kèm Thông báo, gói hồ sơ GCN / GT — lên Drive tài khoản kho, thư mục *Bàn giao tự động — <xã>* (nút *Drive* ở hàng của báo cáo); kéo thư mục đó vào thư mục bàn giao đã chia sẻ một lần là dùng chung link.

Thông báo **kết quả đăng ký đất đai** hàng loạt (16/11/2026, `scripts/thong_bao_kq.py`): Bước 5 `--thong-bao` (ô *Kèm Thông báo kết quả đăng ký đất đai* ở trang Chạy bước OCR và hộp Báo cáo Bước 5 trên máy chủ trung tâm) làm thông báo cho mọi hồ sơ đơn ĐKĐĐ của báo cáo — một file Word `ThongBao_KetQua_<…>.docx` cạnh báo cáo, số tự đánh, sổ số đã cấp `thong_bao/so_thong_bao.json` (không cấp trùng).

Giữa Bước 4 và Bước 5 người kiểm rà soát `Rà soát <thôn>.xlsx` theo ảnh (trang Rà soát OCR). Bất kỳ lúc nào: `python -X utf8 scripts/tinh_trang.py`. Tham số đầy đủ, quy tắc đã chốt, báo cáo ngày, bản đồ: [docs/cac-buoc.md](cac-buoc.md).

---

## 6. Cây thư mục chính

```text
README.md  CLAUDE.md  docs/ (kèm HUONG_DAN_SU_DUNG.md)  requirements.txt  requirements-cpu.txt (onnxruntime CPU)  constraints.txt (ghim phiên bản thư viện)  .github/workflows/ (CI)
xuat_ban_do_ngam.bat
ui/          web/ (SPA Vue: src/; dist/ bản dựng không còn trong kho mã từ #1676 — workflow dung-dist.yml dựng từ main, máy chủ trung tâm phục vụ bản đó), core/ (logic thuần Python dùng chung với trung_tam/, có test)
scripts/     config.py, excel_io.py, da_lam.py (danh sách hồ sơ đã làm — Biểu 1), 0_kiem_tra.py … 5_export_ocr_report.py, tinh_trang.py, bao_cao_ngay.py, danh_gia_ocr.py, don_anh_trang.py, don_cu.py (dọn bản cũ quá hạn lưu),
             ocr/ (ingest, extract, llm_ocr, validate, dia_chi, review, excel_report), ban_do/ (đọc DGN), xuat_ban_do.py,
             kho/ (gọi Google Drive cho máy chủ trung tâm, đăng nhập tài khoản kho), kho_dang_nhap.py,
             may_chu/ (mô-đun dùng chung cho tiếp nhận điện thoại qua máy chủ trung tâm và trang Nhập đơn: ảnh, đọc mã RapidOCR, kiểm lô, cắt thẻ CCCD, tripod),
             doi_ten_gcn.py (thí điểm: đổi tên PDF hồ sơ quét theo mã GCN, nhật ký xlsx)
data/        templates/ (mẫu Word, mẫu Excel trắng, bảng tra — theo kho mã), chuan/ (bộ chuẩn chấm OCR),
             <tỉnh>/<phường>/ (dau_vao/, ban_do/, theo_doi/, bao_cao_ngay/, dot/<mã phiên>/), _he_thong/ (log, tình trạng, doi_ten/ bộ nhớ đọc mã)
tools/tessdata/   traineddata (chỉ khi bật lại Tesseract)
tests/       pytest, chỉ dữ liệu giả
ba-nin-quet/   app Bá Nin Quét riêng (Mac / iPhone / Windows, trước là SmartDoc Scanner), lịch sử nhập bằng git subtree — xem ba-nin-quet/README.md
```

Cây đầy đủ kèm mô tả từng file: [docs/kien-truc.md](kien-truc.md) mục 4 và 5.
