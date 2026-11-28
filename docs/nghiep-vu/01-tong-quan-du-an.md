# 01 — Tổng quan dự án

| Mục | Nội dung |
|---|---|
| Mục đích | Nêu bối cảnh, mục tiêu, phạm vi và các bên liên quan của hệ Bá Nin Land Documents. |
| Người đọc | Người dùng chốt yêu cầu, lãnh đạo tổ công tác, quản trị viên, người mới vào dự án. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

## 1. Bối cảnh

- Địa phương đang làm đo đạc, đăng ký đất đai và cấp Giấy chứng nhận (GCN) cho từng thửa. Hai địa bàn đang có trong hệ: **phường Việt Yên** và **xã Cẩm Lý** (Bắc Ninh — thư mục `bac_ninh/viet_yen`, `bac_ninh/cam_ly` trong `scripts/config.py`).
- Sau sáp nhập đơn vị hành chính, một xã mới gồm nhiều xã cũ. Ví dụ Cẩm Lý mới gồm Cẩm Lý cũ, Vũ Xá cũ, Đan Hội cũ; số tờ bản đồ của xã cũ phải quy đổi sang tờ bản đồ hiện hành ([02-thuat-ngu.md](02-thuat-ngu.md): *Tờ 2 cấp / 3 cấp*).
- Tổ công tác nhận danh sách thửa phải làm (danh sách phân khai), đi thu GCN và căn cước công dân (CCCD) của chủ, hoặc lập đơn đăng ký đất đai (ĐKĐĐ) cho thửa chưa có GCN. Kết quả nộp cho Văn phòng đăng ký đất đai (VPĐK) theo mẫu báo cáo thu thập **BIEU 01**, kèm hồ sơ quét.
- Trước khi có hệ, việc nhập BIEU 01, đối chiếu thửa và viết đơn làm tay. Hệ đưa máy đọc (OCR) vào để **hỗ trợ đọc**; mọi giá trị vào báo cáo vẫn do người rà soát đối chiếu theo ảnh ([HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 1).

## 2. Mục tiêu

| Mã | Mục tiêu nghiệp vụ |
|---|---|
| MT-1 | Biết thửa nào còn phải làm: gộp, lọc, phân loại danh sách thửa từ Excel của tổ (Bước 1) và theo dõi từng thửa (sổ theo dõi). |
| MT-2 | Thu hồ sơ nhanh: tải PDF quét hoặc chụp bằng điện thoại, máy đọc mã hồ sơ và nội dung GCN / CCCD (Bước 4). |
| MT-3 | Báo cáo đúng: người rà soát đối chiếu từng dòng theo ảnh; chỉ dòng đã kiểm và đủ trường bắt buộc mới vào BIEU 01 (Bước 5). |
| MT-4 | Lập đơn ĐKĐĐ ngay trên máy, in để người dân ký, lưu thẳng vào hồ sơ không phải quét lại. |
| MT-5 | Quy chủ thửa trên bản đồ địa chính ngay từ thực địa. |
| MT-6 | Báo cáo tiến độ hằng ngày cho xã / phường theo thôn, theo loại đất. |
| MT-7 | Nhiều người làm cùng lúc trên một nguồn dữ liệu, có nhật ký ai sửa gì. |

## 3. Phạm vi

### 3.1 Trong phạm vi

| Nhóm | Chức năng (trang trên giao diện) |
|---|---|
| Luồng Excel đất đai | **Chạy bước Excel** (Bước 1, tự chạy Bước 2), **Sổ theo dõi** |
| Luồng hồ sơ quét | **Tiếp nhận hồ sơ**, **Chạy bước OCR** (Bước 4), **Rà soát OCR** (rà soát, Chia / Gộp, Bước 5, bàn giao), **Đổi tên theo mã GCN** (thí điểm) |
| Đơn đăng ký | **Nhập đơn đăng ký** (đơn theo mẫu PL01, Mẫu số 15a, Thông báo kết quả, phiếu kê thửa) |
| Bản đồ | **Bản đồ** (xem tờ, Cần quy chủ, quy chủ); đọc file `.dgn` ở **Quản trị** → *Bộ bản đồ* |
| Theo dõi | **Tiến độ** (kể cả tab *Báo cáo ngày*), **Hỏi đáp** |
| Quản trị | **Quản trị**: tỉnh, xã / phường, thôn / TDP, tờ bản đồ, bộ bản đồ, người dùng, thiết bị, nhật ký |
| Kênh vào | Bản web `https://banin.id.vn`, app Windows **Bá Nin** (mở bản web), app điện thoại **Bá Nin Quét** |

### 3.2 Ngoài phạm vi

- Xác nhận pháp lý: máy chỉ hỗ trợ đọc; chữ ký trên điện thoại là **ảnh chữ ký**, không phải chữ ký số ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 6).
- Cấp GCN, thẩm định hồ sơ: việc của VPĐK sau khi nhận bàn giao.
- Sửa bản đồ địa chính gốc (`.dgn`): hệ chỉ đọc và tô màu; quy chủ không đổi file bản đồ.
- Tạo đơn Word hàng loạt từ sổ theo dõi: đã bỏ 16/11/2026 ([HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 4, *Đơn đăng ký*).
- Giao diện chạy trên máy (cổng 8501) và gói cài đặt cũ: đã gỡ 24/11/2026.
- App **Bá Nin Quét** (`ba-nin-quet/`) là sản phẩm riêng, tài liệu riêng — bộ này chỉ nói phần nó gửi lên máy chủ.

## 4. Các bên liên quan

| Bên | Vai trò với hệ | Dùng hệ trực tiếp? |
|---|---|---|
| Người vận hành (tổ công tác) | Nhập đơn, tiếp nhận hồ sơ, quy chủ, cập nhật sổ, báo cáo ngày | Có — tài khoản *nhân viên* có quyền sửa địa bàn |
| Người rà soát | Đối chiếu dòng OCR với ảnh, đặt *Đã kiểm* / *Loại bỏ*, xuất Bước 5 | Có — thường cùng tài khoản nhân viên quyền sửa |
| Quản trị viên | Cấp tài khoản, quyền địa bàn; khai thôn, tờ, mã xã; đọc bản đồ; chạy OCR (9router); bật máy thợ; xem nhật ký | Có — vai *admin* |
| Máy thợ | Máy Windows của quản trị viên nhận việc nặng: OCR, đọc mã khi đổi tên, đọc bản đồ | Thiết bị, không phải người |
| Lãnh đạo xã / phường, tổ công tác | Xem tiến độ, báo cáo ngày, sổ theo thôn | Có thể: tài khoản chỉ xem, hoặc Google Sheet được chia sẻ (không cần tài khoản) |
| Cán bộ địa chính, VPĐK | Nhận bàn giao báo cáo BIEU 01 và hồ sơ | Không — nhận file |
| Chủ sử dụng đất (người dân) | Ký đơn, đưa GCN / CCCD để chụp, nhận Thông báo kết quả | Không |
| Người bảo trì | Sửa mã, đưa bản mới lên máy chủ, chạy lệnh | Có — dòng lệnh, máy chủ |

Chi tiết chân dung và quyền: [03-vai-tro-phan-quyen.md](03-vai-tro-phan-quyen.md).

## 5. Chỉ số thành công đề xuất

Các chỉ số dưới đây là **đề xuất**; mục tiêu cụ thể chưa có ai chốt, nên cột *Mục tiêu* để trống. Cột *Nguồn số* nói chỗ hệ đã có số để đo.

| Mã | Chỉ số | Cách đo | Nguồn số trong hệ | Mục tiêu |
|---|---|---|---|---|
| KPI-1 | Tỷ lệ thửa đã thu hồ sơ / tổng phân khai, theo thôn | Thu thập (GCN, CCCD) + Thu thập đơn ĐKĐĐ ÷ Tổng phân khai | Tab *Báo cáo ngày* của **Tiến độ** | chưa chốt |
| KPI-2 | Tỷ lệ hoàn thiện (mọi dòng rà soát của thửa *Đã kiểm*) | Hoàn thiện (Biểu 01) ÷ Thu thập | Tab *Báo cáo ngày* | chưa chốt |
| KPI-3 | Số thửa đã bàn giao VPĐK | Cột *Đã bàn giao VPĐK* | Sổ bàn giao, tab *Báo cáo ngày* | chưa chốt |
| KPI-4 | Thời gian từ lúc nhận hồ sơ tới lúc vào báo cáo | Giờ nhận ở Tiếp nhận → giờ xuất Bước 5 | Có giờ chạy Bước 4, giờ xuất Bước 5; giờ từng hồ sơ chưa gom thành chỉ số | chưa đo |
| KPI-5 | Tỷ lệ dòng OCR người rà soát phải sửa | Số ô sửa ở sheet `DoiChieu` ÷ số dòng | Sheet `DoiChieu` của báo cáo; nhật ký nguồn *Sửa tay* | chưa đo |
| KPI-6 | Thửa còn cần quy chủ | Thẻ *Cần quy chủ · còn/tổng* | Trang **Bản đồ**, **Tiến độ** | chưa chốt |
| KPI-7 | Hồ sơ chưa chuyển vào OCR đã nằm từ 3 ngày trở lên | Số nhỏ cạnh mục *Tiếp nhận hồ sơ* ở thanh bên | Thanh bên (28/11/2026) | 0 (đề xuất) |
| KPI-8 | Báo cáo đạt kiểm công thức | Dòng cuối Bước 5 *BÁO CÁO ĐẠT KIỂM CÔNG THỨC* | Log Bước 5 | 100 % lần bàn giao (đề xuất) |

Số đo đã có trong tài liệu kỹ thuật (để tham khảo, không phải mục tiêu): một phiên OCR khoảng 3 800 trang mất khoảng 2–3 giờ ([HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 8 *Hỏi đáp*, câu *OCR mất bao lâu?*).

## 6. Ràng buộc

| Mã | Ràng buộc | Nguồn |
|---|---|---|
| RB-1 | **Dữ liệu cá nhân** (họ tên, CCCD, GCN, ảnh) không vào kho mã, không chép ra ngoài đơn vị; log chỉ ghi tên file, mã hồ sơ, số lượng. **Ngoại lệ** đang có: gửi ảnh cho model OCR bên ngoài (RB-2) và lưu trên máy chủ Oracle ở Singapore + Google Drive (RB-3) — cả hai **chưa có văn bản cho phép** của đơn vị (bảng [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 7 chưa điền), cần người dùng xác nhận. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 1 |
| RB-2 | OCR bằng LLM gửi ảnh trang GCN / CCCD qua 9router tới nhà cung cấp model — cần văn bản cho phép của đơn vị; bảng ghi văn bản **chưa điền**. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 2, 7 |
| RB-3 | Một **máy chủ trung tâm** trên máy ảo Oracle (ARM 2 nhân / 12 GB), gói miễn phí; dữ liệu thật nằm ở máy thuê nước ngoài (Singapore). Bản gốc kho tệp và bản sao lưu trên Google Drive của tài khoản kho. | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 2, 3; [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 4 |
| RB-4 | Việc nặng (OCR, đọc mã khi đổi tên, đọc bản đồ `.dgn` qua MicroStation) chạy ở **máy thợ Windows** của quản trị viên; máy thợ tắt thì việc nằm chờ. | [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 2d |
| RB-5 | OCR chỉ chạy ở máy thợ có 9router. Chỉ quản trị viên bấm **▶ Chạy** Bước 4 và bật *Đối chiếu bằng model OCR*; hồ sơ nhân viên **Chuyển vào OCR** (Tiếp nhận / Nhập đơn) thì máy chủ tự xếp việc OCR cho máy thợ ([06](06-quy-tac-nghiep-vu.md) BR-07). | `trung_tam/may_tho.py` (`kiem_quyen_llm`); `trung_tam/tiep_nhan.py` (`xep_viec_ocr`) |
| RB-6 | Không tự đăng ký: Gmail phải được quản trị viên thêm trước. | [may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5b |
| RB-7 | Không xóa, không ghi đè: bản cũ dời sang `_cu_<giờ>/`; dọn bản cũ quá 90 ngày bằng lệnh chạy tay. | [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 5 |
| RB-8 | Giao diện chỉ dùng thành phần Nuxt UI; mọi bảng có cột STT, sắp / lọc / phân trang; gọi theo cấp *thôn* (xã) / *TDP* (phường). | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 3 |
| RB-9 | Đang chuyển dần sang Rust sau một cửa; công tắc mặc định tắt, chưa bật ở máy nào. | [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 2, 3 |

## Cần người dùng xác nhận

1. Tên chính thức của đề án / kế hoạch đo đạc, đăng ký, cấp GCN mà hệ phục vụ; giai đoạn *2026–2027* (lấy từ cột *Tổng phân khai 2026–2027* của báo cáo ngày) có đúng là thời hạn đề án không.
2. Đơn vị nhận bàn giao là VPĐK (cấp nào — chi nhánh VPĐK hay VPĐK tỉnh) — tài liệu chỉ ghi "Văn phòng đăng ký" / "VPĐK".
3. Danh sách bên liên quan: lãnh đạo xã / phường có tài khoản chỉ xem không, hay chỉ xem qua Google Sheet được chia sẻ.
4. Các chỉ số KPI-1…KPI-8 có dùng không, và mục tiêu số cho từng chỉ số. Riêng KPI-7: ngưỡng hồ sơ tồn 3 ngày (hằng `NGAY_TON_TIEP_NHAN` của huy hiệu thanh bên) có là chỉ số chính thức không, hay chỉ là mốc nhắc trên giao diện.
5. Ngoài Việt Yên và Cẩm Lý còn địa bàn nào sắp đưa vào (ảnh hưởng ràng buộc RB-2: phạm vi văn bản cho phép).
6. Văn bản cho phép OCR bằng LLM và lưu trên Google Drive (RB-2) đã có chưa.
