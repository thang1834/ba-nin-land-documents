# 10 — Rủi ro, giả định, phụ thuộc

| | |
|---|---|
| Mục đích | Một sổ chung cho các rủi ro đang mở, các giả định mà yêu cầu dựa vào, các phụ thuộc bên ngoài, và các quyết định còn chờ người dùng. Dùng khi lập kế hoạch đợt và khi có sự cố. |
| Người đọc | Người dùng (chủ dự án), người quản trị máy chủ, người phát triển. |
| Ngày | 28/11/2026 (R-24, R-25, A-11, D-05 cập nhật 02/01/2027 theo #1674: kho public, Protect main, Kiểm nhanh mỗi PR) |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |
| Nguồn | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) (mã KT / PC / BM / VH / UX / CN), [ke-hoach-rust.md](../ke-hoach-rust.md), [bao-mat-luu-tru.md](../bao-mat-luu-tru.md), [quan-tri-may-chu.md](../quan-tri-may-chu.md), [so-tay-su-co.md](../so-tay-su-co.md), [bao-tri.md](../bao-tri.md) |
| Đi cùng | [README của bộ tài liệu nghiệp vụ](README.md) · [07 — Yêu cầu phi chức năng](07-yeu-cau-phi-chuc-nang.md) · [08 — Từ điển dữ liệu](08-tu-dien-du-lieu.md) |

Thang đo:

- **Khả năng**: Thấp (khó xảy ra trong 12 tháng), Vừa (có thể xảy ra), Cao (đã xảy ra hoặc gần như chắc).
- **Ảnh hưởng**: Thấp (bất tiện, có cách tránh), Vừa (một trang / một bước dừng vài giờ, không mất dữ liệu), Cao (mất dữ liệu, lộ dữ liệu cá nhân, hay cả hệ dừng).
- **Chủ**: vai chịu trách nhiệm theo dõi. *Người dùng* = chủ dự án; *Quản trị* = người quản trị máy chủ; *Phát triển* = người / phiên sửa mã.

Mục lục

1. [Sổ rủi ro](#1-sổ-rủi-ro)
2. [Giả định](#2-giả-định)
3. [Phụ thuộc](#3-phụ-thuộc)
4. [Quyết định còn chờ người dùng](#4-quyết-định-còn-chờ-người-dùng)
5. [Cần người dùng xác nhận](#5-cần-người-dùng-xác-nhận)

---

## 1. Sổ rủi ro

### 1.1 Dữ liệu và khôi phục

| Mã | Mô tả | Khả năng | Ảnh hưởng | Biện pháp hiện có / đề xuất | Chủ |
|---|---|---|---|---|---|
| R-01 | **Token Drive chỉ sống 7 ngày** vì app OAuth còn ở chế độ Testing. Token chết thì máy chủ không mở được tệp đã rời đĩa và sao lưu ngừng. Đã xảy ra 22/11/2026. | Cao | Cao | Tự kiểm nhắc mỗi ngày từ ngày thứ 5; báo ngay khi Google từ chối token; sổ tay mục 3. Chuyển app sang In production (VH-1) — **người dùng chốt để lại 28/11/2026**. Bản sao thứ hai ngoài Drive (KT-7). | Người dùng, Quản trị |
| R-02 | **Kho tệp chỉ có một bản**, trên Drive tài khoản kho — vừa là bản gốc vừa là bản sao lưu. Lỡ xóa trên Drive, tài khoản bị khóa hay lộ là mất / lộ toàn bộ ảnh giấy tờ. | Vừa | Cao | Thùng rác Drive giữ 30 ngày; token phạm vi `drive.file`. Đề xuất bản sao thứ hai ở nơi không dùng chung tài khoản Google, gợi ý ổ máy quản trị (KT-7, chờ chốt). | Quản trị |
| R-03 | **Bản dump CSDL trên Drive chưa mã hóa.** Chứa họ tên, số định danh của mọi dòng rà soát. | Vừa | Cao | Đề xuất mã hóa trước khi tải lên; khóa ở máy chủ trước (PC-2, chờ chốt nơi giữ khóa). | Quản trị |
| R-04 | **Một máy chủ duy nhất** (Oracle gói miễn phí, Singapore). Máy mất, tài khoản Oracle bị đóng hay gói miễn phí đổi điều kiện thì cả hệ dừng. | Thấp | Cao | Sao lưu mỗi giờ; thử khôi phục mỗi Chủ nhật; sổ tay dựng máy mới. Thời gian dựng lại **chưa đo** — bảng diễn tập quý còn trống. | Quản trị |
| R-05 | **Mất tới một giờ dữ liệu** khi mất CSDL (sao lưu mỗi giờ). | Thấp | Vừa | Chấp nhận với quy mô hiện tại (PC-3). Nhật ký `nhat_ky` / `lich_su` giúp biết phải nhập lại gì. | Người dùng |
| R-06 | **Đĩa máy chủ đầy** (45 GB; kho tệp đã 11 GB ngày 18/11/2026). Đầy thì CSDL và tải lên dừng. | Vừa | Vừa | Bộ đệm trần 20 GB; tệp không dùng 24 giờ rời đĩa; tự kiểm báo ở 85 % / 95 %; sổ tay mục 4. | Quản trị |
| R-07 | **Nhật ký và bản cũ chỉ lớn dần.** `nhat_ky`, `lich_su` giữ không hạn; `_cu_<giờ>/` chỉ dọn tay. | Cao | Thấp | Hạn lưu đã chốt 29/11/2026 (BM-13): tự dọn theo tuổi ở máy chủ (`trung_tam/han_luu.py`) và máy quản trị (`scripts/don_cu.py --tu-dong`), mặc định tắt tới khi người dùng bật; `lich_su` và Drive vẫn giữ không hạn. | Người dùng |

### 1.2 Bảo mật và pháp lý

| Mã | Mô tả | Khả năng | Ảnh hưởng | Biện pháp hiện có / đề xuất | Chủ |
|---|---|---|---|---|---|
| R-08 | **Ảnh GCN / CCCD gửi tới nhà cung cấp mô hình ngoài** (qua 9router) khi **chưa có văn bản cho phép của đơn vị** — bảng ở [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 7 còn trống. | Cao (đang diễn ra) | Cao | Người dùng duyệt 22/10/2026. Đề xuất người quản trị điền bảng; chỉ gửi vùng cắt của trường không chắc, căn cước đọc QR cục bộ (BM-10). Từ 01/12/2026 chỉ loại ảnh có trong `config.LLM_SEND_ALLOWED` (GCN, thẻ CCCD, đơn ĐKĐĐ, Phiếu kê thửa) được gửi — bớt loại nào thì ảnh loại đó không ra ngoài. | Người dùng |
| R-09 | **Dữ liệu cá nhân nằm trên máy thuê ở nước ngoài** (Singapore) và Drive của một Gmail cá nhân. Có thể vướng quy định về dữ liệu cá nhân và chuyển dữ liệu ra nước ngoài. | Vừa | Cao | Chưa có đánh giá pháp lý trong tài liệu. Cần đơn vị xác nhận. | Người dùng |
| R-10 | **Máy chính gánh nhiều vai**: giữ dữ liệu thật và `.secrets/`, là máy thợ, là máy chạy CI. Gói npm / pip / action độc chạy trong CI là chạm được dữ liệu thật. | Vừa | Cao | Ghim phiên bản; không nhận PR từ fork. Đề xuất tài khoản Windows riêng cho máy CI (BM-3), kiểm phụ thuộc theo đợt (BM-4). | Người dùng, Phát triển |
| R-11 | **Máy chủ bị chiếm ra lệnh cho máy thợ** (máy thợ là máy giữ dữ liệu thật). | Thấp | Cao | Từ 28/11/2026 (#791, BM-1 + BM-6) cả hai bản máy thợ kiểm gói việc trước khi chạy: script trong danh sách cố định, đường dẫn trong vùng tạm, cờ đúng kế hoạch; không qua thì việc lỗi, không thử lại ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5n). Còn lại: cập nhật mọi máy thợ lên bản này. | Quản trị |
| R-12 | **Phiên điện thoại toàn quyền** (ghép từ mã QR của người tạo, kể cả quản trị viên); phiên web trong `localStorage`, hạn trượt không trần. Mất máy là mất quyền như chủ tài khoản tới khi thu hồi. | Vừa | Vừa | Thu hồi thiết bị có hiệu lực ngay; đề xuất phiên điện thoại chỉ gọi tuyến chụp / gửi / ký (BM-5), trần 30 ngày cho phiên web (BM-8). | Phát triển |
| R-13 | **Lỗi phân quyền giữa địa bàn** khi thêm tuyến mới — chưa có ma trận kiểm tự động. Rủi ro tăng khi có xã thứ hai. | Vừa | Cao | Kiểm quyền theo địa bàn ở 31 tuyến lấy mẫu; đề xuất ma trận kiểm cho mọi tuyến có id, chạy trên cả hai bản (BM-2). | Phát triển |
| R-14 | **Lượt xem ảnh giấy tờ không để dấu.** Chỉ lượt ghi và lượt tải được ghi nhật ký. | Cao | Vừa | Đề xuất ghi lượt xem gộp theo người + hồ sơ + giờ (BM-7). | Phát triển |
| R-15 | **Lộ / mất khóa ký cập nhật app** (`.secrets/cap_nhat_app.key`). Mất thì các máy đã cài không nhận bản mới; lộ thì phải cài tay lại từng máy. | Thấp | Vừa | Khóa không ở máy chủ; sổ tay mục 6. Cần sao lưu khóa cùng bí mật khác. | Quản trị |
| R-16 | **Chữ ký trên điện thoại là ảnh chữ ký**, không phải chữ ký số. Giá trị pháp lý của đơn đã ký do đơn vị tiếp nhận quyết. | Vừa | Vừa | Người dùng chọn kiểu ký này 10/11/2026. Cần đơn vị nhận hồ sơ xác nhận. | Người dùng |

### 1.3 Chất lượng nghiệp vụ

| Mã | Mô tả | Khả năng | Ảnh hưởng | Biện pháp hiện có / đề xuất | Chủ |
|---|---|---|---|---|---|
| R-17 | **OCR đọc sai** (bịa tên / số ở trang xoay, chữ viết tay, thẻ mờ) mà người rà soát bỏ sót → báo cáo BIEU 01 sai. | Vừa | Cao | Rà soát bắt buộc trước Bước 5; tô màu hàng, ô vàng cho trường không chắc; tự xoay trang; đọc lại dòng viết tay ([cac-buoc.md](../cac-buoc.md) mục 5). Chấm điểm theo bộ chuẩn. | Người dùng |
| R-18 | **Trùng tên / nhận nhầm chủ** khi nối GCN, CCCD, đơn với thửa. | Vừa | Cao | Khóa chính là mã GCN, tờ / thửa chỉ cảnh báo; bảng Đối chiếu chủ ở Nhập đơn; Bước 3 tạo đơn hàng loạt đã gỡ vì lý do này (16/11/2026). | Người dùng |
| R-19 | **Logic viết cứng cho một phường** (`QUY_DOI_TO`, `ADDRESS_2_LEVEL` trong `scripts/config.py`). Địa bàn lạ tra nhầm bảng của phường khác → địa chỉ sai mà không báo. | Cao khi thêm xã | Cao | Đề xuất đưa hai bảng vào `dia_ban.cau_hinh`, thiếu cấu hình thì báo rõ, có bảng kiểm "thêm một xã mới" (PC-9). | Phát triển |
| R-20 | **Số liệu báo cáo ngày lệch thực tế** vì thửa trên GCN cũ không khớp bản đồ mới (Cẩm Lý: ~2.500 hồ sơ GCN, chỉ 182 thửa khớp danh sách Bước 1 lúc đo 12/11/2026). | Cao | Vừa | Đếm theo thửa trên hồ sơ; khối *Chưa khớp danh sách phân khai* tách riêng ([cac-buoc.md](../cac-buoc.md) mục 9). | Người dùng |

### 1.4 Kỹ thuật, vận hành

| Mã | Mô tả | Khả năng | Ảnh hưởng | Biện pháp hiện có / đề xuất | Chủ |
|---|---|---|---|---|---|
| R-21 | **Hai bản Python và Rust cùng tồn tại** mà cửa Rust chưa bật: mỗi sửa phải làm hai lần, bản Rust dễ lệch dần. | Cao | Vừa | Đóng băng tính năng ở phần đang chuyển; 54 file kiểm so hai bản. Đề xuất bật cửa theo ba nấc (KT-1). | Phát triển |
| R-22 | **Hàng việc chưa chắc**: không có lượt quét việc quá hạn; dừng dịch vụ thì việc treo tới hết thuê (tới 30 phút); việc nền đọc mã bìa và ba luồng nền sống trong tiến trình API. Người dùng đã gặp "Máy thợ mất liên lạc" 24/11/2026. | Cao | Vừa | Hạn thuê + nhận lại; đề xuất quét việc quá hạn, hai làn ngắn / dài (KT-4), đưa việc nền ra khỏi API (KT-5). | Phát triển |
| R-23 | **Quá tải một tiến trình API** khi nhiều tab tải lại cùng lúc. | Thấp (sau 28/11/2026) | Vừa | Cổng phiên CSDL 28/11/2026: 400 yêu cầu cùng lúc không còn lỗi 500 (máy dev). Chưa đo lại trên Oracle. | Phát triển |
| R-24 | **Lỗi lọt vào `main`** vì Kiểm nhanh mỗi PR chỉ chạy test selector chọn theo khu vực đổi, phần ngoài selector chỉ được Kiểm tổng theo đợt bắt. Đã xảy ra thời CI chạy theo đợt 24/11/2026 (#711 → sửa #716). | Vừa | Vừa | Kiểm nhanh là cổng bắt buộc của Protect main (xanh đúng head mới gộp); đổi hạ tầng test/workflow/Rust nền thì cổng CẦN KIỂM TỔNG bắt chạy Kiểm tổng đúng head; Kiểm tổng đầy đủ xanh trên exact `main` trước deploy ([bao-tri.md](../bao-tri.md) mục 3b). | Phát triển |
| R-25 | **Bypass Protect main / gộp qua CI đỏ**: kho public từ 20/12/2026, `main` bắt qua PR + Kiểm nhanh xanh đúng head + hết xung đột, cấm xoá/force-push; còn lại là bypass của quản trị kho và bấm nhầm *Squash*/*Rebase* khi gộp tay. | Thấp | Vừa | Gộp tự động chỉ merge commit khi cổng xanh (`tu-gop-pr.yml`); gộp tay qua đỏ/bypass là quyết định của người dùng, ghi comment đầy đủ ở PR; kỷ luật ở `.claude/rules/GIT_WORKFLOW_RULES.md`. | Phát triển |
| R-26 | **Bộ cài Windows không ký số** → SmartScreen cảnh báo, người dùng mới có thể không dám cài. | Cao | Thấp | Người dùng chốt giữ như cũ 28/11/2026; hướng dẫn cách bấm qua cảnh báo; app tự cập nhật có chữ ký riêng. | Người dùng |
| R-27 | **Thiếu số đo khi có sự cố hiệu năng**: không mã yêu cầu, không ghi truy vấn chậm, không số đo theo tuyến. | Cao | Thấp | Đề xuất quan sát tối thiểu (PC-1). | Phát triển |
| R-28 | **Phụ thuộc một người** cho quản trị máy chủ và phát triển (khóa SSH, khóa ký, Gmail kho, máy quản trị). | *Cần xác nhận* | Cao | Sổ tay sự cố, quản trị máy chủ, tài liệu đi cùng mã. Chưa có người dự phòng ghi trong tài liệu. | Người dùng |

---

## 2. Giả định

| Mã | Giả định | Dựa vào | Nếu sai thì |
|---|---|---|---|
| A-01 | Hệ phục vụ một xã chính (Cẩm Lý) tới khi có xã thứ hai; xã thứ hai chưa có ngày. | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 11, dòng 11 | Phải làm PC-9 và BM-2 trước khi nhận xã mới (R-13, R-19). |
| A-02 | Một xã cỡ ~30.000 thửa, vài nghìn hồ sơ GCN, vài trăm tờ bản đồ. | Số đo Cẩm Lý ([07](07-yeu-cau-phi-chuc-nang.md) NFR-09) | Đo lại các NFR hiệu năng với cỡ mới. |
| A-03 | Mọi người dùng có Gmail; quản trị thêm từng người, không tự đăng ký. | [quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 2 | Cần cách đăng nhập khác (tài khoản đơn vị). |
| A-04 | OCR chỉ hỗ trợ; người rà soát đối chiếu ảnh và chịu trách nhiệm số liệu. | [cac-buoc.md](../cac-buoc.md) mục 5, *Giới hạn cần biết* | Cần quy trình kiểm chéo / ký duyệt chính thức. |
| A-05 | Mất tối đa một giờ dữ liệu CSDL là chấp nhận được. | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-3 | Làm lưu WAL (PC-3), cần kho kiểu S3. |
| A-06 | Máy chủ ARM 2 nhân / 12 GB đủ cho quy mô hiện tại. | Số đo ở [07](07-yeu-cau-phi-chuc-nang.md) mục 1 | Đổi cỡ máy (khóa API Oracle giữ lại để làm việc này). |
| A-07 | Người dùng làm việc khi có Internet; chỉ trang Bản đồ trong app cần xem được khi mất mạng. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 6 | Cần chế độ ngoại tuyến cho trang khác. |
| A-08 | Một máy thợ (máy chính, có GPU NVIDIA, MicroStation V8i, 9router) đủ cho OCR, đọc mã, đọc bản đồ. | [cac-buoc.md](../cac-buoc.md) mục 5, 10 | Cần máy thợ thứ hai, gói cài máy thợ (VH-8). |
| A-09 | Đơn vị cho phép đưa ảnh giấy tờ ra LLM và Drive — hiện mới có duyệt của người dùng, chưa có văn bản. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 7 | Phải tắt OCR bằng LLM (về Tesseract, chất lượng thấp hơn nhiều) hoặc chỉ gửi vùng cắt. |
| A-10 | Hạn lưu bản cũ 90 ngày là mặc định của dự án tới khi đơn vị có quy định. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 5 | Đổi `--cu-hon` của `scripts/don_cu.py` và chính sách BM-13. |
| A-11 | Kiểm nhanh mỗi PR (hosted) + Kiểm tổng chạy tay gom theo đợt là cách chạy CI lâu dài, không phải tạm chờ hạn mức. | [bao-tri.md](../bao-tri.md) mục 3b | Phải đổi cổng Protect main và quy ước gộp/deploy; R-24 đổi dạng. |
| A-12 | Mẫu BIEU 01 hiện hành (mẫu trắng trong `data/templates/excel/`) không đổi cột. | `scripts/ocr/excel_report.py` kiểm tiêu đề đúng vị trí | Cổng kiểm mẫu dừng Bước 5; phải sửa ánh xạ cột ở cả hai bản. |

---

## 3. Phụ thuộc

| Mã | Phụ thuộc | Dùng cho | Điểm yếu đã biết | Khi hỏng |
|---|---|---|---|---|
| D-01 | **Oracle Cloud** — máy A1 ARM gói miễn phí, Singapore | Máy chủ trung tâm, CSDL, kho tệp đệm | Một máy; điều kiện gói miễn phí do Oracle quyết | Cả hệ dừng; dựng máy mới theo [so-tay-su-co.md](../so-tay-su-co.md) mục 1 |
| D-02 | **Google** — OAuth (đăng nhập Gmail), Drive, Sheets | Đăng nhập; bản gốc kho tệp; sao lưu; Sheet báo cáo, sổ theo thôn, danh sách phân loại | Token Drive 7 ngày khi app ở Testing (R-01); phạm vi `drive.file` | Không mở được tệp đã rời đĩa, sao lưu dừng; [so-tay-su-co.md](../so-tay-su-co.md) mục 3 |
| D-03 | **9router + nhà cung cấp mô hình** (combo `combo-9router`) | OCR bằng LLM ở Bước 4, Phiếu kê thửa, đối chiếu mã | Hết hạn mức, tài khoản phía sau mất đăng nhập, 429 / 5xx; chi phí **chưa đo** (số token mới ghi từ 28/11/2026) | Bước 4 ghi trang "chưa OCR", chạy lại sau; không có dự phòng (Tesseract tắt) |
| D-04 | **MicroStation V8i** qua COM (chỉ Windows) | Đọc bản đồ địa chính .dgn | Phần mềm có bản quyền, chỉ chạy trên máy Windows có cài | Không đọc được tờ mới; tờ đã đọc vẫn dùng (`--tu-raw`) |
| D-05 | **GitHub** — kho public từ 20/12/2026, Actions hosted + Protect main | Mã nguồn, PR, CI, dựng `ui/web/dist` (artifact) | Job Excel COM thật của Kiểm tổng vẫn chờ runner `may-chinh` trên máy chính; artifact `dist` hết hạn sau 90 ngày | Chạy lại workflow trên `main` để dựng lại artifact, hoặc dựng `dist` tay rồi `dua_len.py --dist` ([bao-tri.md](../bao-tri.md) mục 3b) |
| D-06 | **Tên miền `banin.id.vn`**, Caddy + Let's Encrypt, `sslip.io` | HTTPS cho app và bản web | Tên miền phải gia hạn; chứng thư tự gia hạn khi còn 30 ngày | App và web không vào được; tự kiểm báo khi chứng thư còn < 14 ngày |
| D-07 | **ntfy.sh**, **Healthchecks.io** | Báo sự cố về điện thoại | Dịch vụ miễn phí bên ngoài; ai biết tên chủ đề ntfy thì đọc được tin (tin không có dữ liệu hồ sơ) | Không nhận được báo; sự cố chỉ lộ ra khi người dùng gặp |
| D-08 | **LibreOffice**, **Chromium / Edge** không giao diện | Tính lại công thức Bước 5, đọc `.xls`; in PDF đơn | Tốn bộ nhớ; chạm trần bộ nhớ dịch vụ thì bị giết | Lượt đó báo lỗi, chạy lại |
| D-09 | **RapidOCR / onnxruntime**, CUDA (GPU NVIDIA) | Đọc mã bìa, tọa độ ô, đổi tên theo mã GCN | `ort` của Rust chưa có bản ổn định ([ke-hoach-rust.md](../ke-hoach-rust.md) mục 4) | Chạy CPU, chậm hơn nhiều lần |
| D-10 | **PostgreSQL**, Ubuntu 24.04 ARM, cập nhật tự động | CSDL, hệ điều hành máy chủ | Máy tự khởi động lại 03:30 khi có nhân mới (mất kết nối ~1 phút) | Xem R-04 |
| D-11 | **WebView2 / Tauri 2** (Windows), Android ≥ 8.0, iOS ≥ 18 | App Bá Nin, Bá Nin Quét | Bộ cài Windows không ký số (R-26) | App không cài / không mở; vẫn dùng được bản web |

---

## 4. Quyết định còn chờ người dùng

Ngày 28/11/2026 người dùng trả lời ba câu của [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 11 (dòng 1, 8, 10–11) và bảo "còn đâu triển khai hết": các dòng còn lại làm theo cột *Gợi ý*. Việc phải làm trên máy chủ thật, trên máy chính hay ở Google **vẫn hỏi lại trước khi làm**. Bảng dưới ghi các điểm còn phải hỏi.

| # | Câu hỏi | Liên quan | Gợi ý đang theo | Còn phải hỏi |
|---|---|---|---|---|
| Q-01 | Ngày bật cửa Rust ở chế độ `so` trên máy chủ thật? | KT-1, R-21 | Sau đợt 1 (sau 14/12/2026) | Ngày cụ thể; đồng ý bật trên máy thật |
| Q-02 | Máy chạy CI: tài khoản Windows riêng, máy / máy ảo riêng, hay giữ nguyên? | BM-3, R-10 | Tài khoản riêng | Đồng ý tạo tài khoản trên máy chính |
| Q-03 | Khi nào trả lại kiểm tự động mỗi PR? | VH-6, R-24 | Sau BM-3 và PC-5, chỉ lượt nhanh | Lúc hạn mức Actions sang kỳ mới |
| Q-04 | Phiên điện thoại chỉ được chụp / gửi / ký? | BM-5, R-12 | Có | — |
| Q-05 | Ghi nhật ký lượt xem ảnh CCCD / GCN? Hạn lưu ảnh và nhật ký? Ai điền bảng văn bản cho phép? | BM-7, BM-13, BM-10, R-07, R-08, R-14 | Có ghi; hạn theo quy định đơn vị | Hạn cụ thể; người điền bảng |
| Q-06 | Khóa mã hóa bản dump để ở đâu? Bản sao thứ hai của kho tệp đặt ở đâu? | PC-2, KT-7, R-02, R-03 | Khóa ở máy chủ trước; bản sao ở ổ máy quản trị | Đồng ý đặt khóa trên máy chủ thật |
| Q-07 | Các phần thí điểm (Đổi tên theo mã GCN, cắt giấy / làm rõ PDF, Chia / Gộp) giữ, nối vào luồng chính hay gỡ? | CN-6 | Thử thật một lần rồi quyết | Kết quả lượt thử |
| Q-08 | Khi nào có xã / phường thứ hai? | PC-9, A-01 | Chưa có ngày | Ngày, tên xã |
| Q-09 | Bản web chuyển sang cookie HttpOnly? Có cần giảm mức mất dữ liệu từ một giờ xuống vài phút? | BM-8, PC-3, R-05 | Chưa cần cả hai | — |
| Q-10 | Giảm ảnh gửi LLM (chỉ vùng cắt, căn cước đọc cục bộ) nếu đo thấy chất lượng không giảm? | BM-10, PC-8, R-08 | Có, sau khi đo | — |
| Q-11 | Chuyển app OAuth Google sang In production? | VH-1, R-01 | **Chốt 28/11/2026: để lại** | Có muốn xem lại sau sự cố kế tiếp không |

---

## 5. Cần người dùng xác nhận

1. **Thang Khả năng / Ảnh hưởng** của từng rủi ro là đánh giá của tài liệu này. Người dùng xem lại R-01, R-02, R-08, R-09 — bốn mục đang ở mức Cao / Cao hoặc pháp lý.
2. **R-09 (dữ liệu ở nước ngoài, Drive của Gmail cá nhân).** Đơn vị có quy định về nơi đặt máy chủ và tài khoản lưu dữ liệu không.
3. **R-16 (chữ ký ảnh).** Văn phòng đăng ký đất đai có nhận đơn ký bằng ảnh chữ ký không.
4. **R-28 (phụ thuộc một người).** Ai là người dự phòng giữ khóa SSH, khóa ký cập nhật, Gmail kho khi người quản trị vắng.
5. **Chủ của từng rủi ro.** Tài liệu đang ghi theo vai; cần tên người cụ thể cho vai *Quản trị* và *Người dùng*.
6. **Q-01 và Q-06** cần một ngày và một cái gật đầu trước khi làm trên máy thật.
7. **A-08.** Có kế hoạch thêm máy thợ thứ hai không (ảnh hưởng tới R-11, D-04, D-09).
