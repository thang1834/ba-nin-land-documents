# 04 — Quy trình nghiệp vụ

| Mục | Nội dung |
|---|---|
| Mục đích | Mô tả năm quy trình chính: ai làm, đầu vào, đầu ra, trang và nút trên giao diện. |
| Người đọc | Người vận hành, người rà soát, quản trị viên, người viết kịch bản chấp nhận. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

Nguồn: [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 2d, 4, 5; [cac-buoc.md](../cac-buoc.md); [giao-dien.md](../giao-dien.md) mục 3–7. Vai ghi theo [03-vai-tro-phan-quyen.md](03-vai-tro-phan-quyen.md): *Vận hành* = nhân viên quyền sửa, *QTV* = quản trị viên. Quy tắc nhắc bằng mã BR-xx ở [06-quy-tac-nghiep-vu.md](06-quy-tac-nghiep-vu.md).

Bước chung trước mọi quy trình: chọn đúng **địa bàn** và **thôn / TDP** ở khung **Địa bàn làm việc** đầu trang (nút ghi xã · thôn ở góc phải trên).

## Tổng quan

```mermaid
flowchart LR
    EX["Excel của tổ"] --> B1["Bước 1 Phân loại"]
    B1 --> B2["Bước 2 Sổ theo dõi"]
    B1 --> BD["Bản đồ: tô màu, Cần quy chủ"]
    BD -->|"quy chủ"| B1
    DON["Nhập đơn đăng ký"] -->|"Lưu vào hồ sơ"| DDK["Phiên ddk_thôn"]
    DON -->|"tự điền Thông tin chủ"| B1
    DT["Điện thoại Bá Nin Quét"] --> TN["Tiếp nhận hồ sơ"]
    PDF["PDF quét tải lên"] --> B4
    TN -->|"Chuyển vào OCR"| B4["Bước 4 OCR (máy thợ)"]
    B4 --> RS["Rà soát OCR"]
    DDK --> RS
    RS --> B5["Bước 5 BIEU 01"]
    B5 -->|"đánh dấu sổ"| B2
    B5 --> BG["Bàn giao VPĐK"]
    B1 --> BCN["Báo cáo ngày"]
    RS --> BCN
    BG --> BCN
```

## (a) Luồng Excel: Bước 1 → Bước 2

```mermaid
flowchart TD
    A["Vận hành: Tải Excel TDP lên (TDP mới, TDP cũ, tổng hợp đã xử lý)"] --> B["Chọn chế độ Phân loại; phiên do máy chủ tự chọn"]
    B --> C["Bấm ▶ Chạy (khung Bước 1) — máy chủ chạy ngay"]
    C --> D{"Excel đủ cột, đọc được?"}
    D -- "Không" --> E["Log báo file thiếu cột — sửa file, chạy lại"]
    D -- "Có" --> F["Gộp: thửa trùng lấy file mới; loại Đã thu hồi và thửa đã xử lý (BR-03)"]
    F --> G["Phân loại: Đất ở / NN × Có chủ / Chưa có chủ, Đất UBND, Cần rà soát (BR-04)"]
    G --> H["PHAN_LOAI_DAT.xlsx"]
    H --> I["Bước 2 tự chạy: thêm thửa mới vào sổ, giữ phần đã nhập"]
    I --> J{"Bước 2 lỗi?"}
    J -- "Có" --> K["Kết quả phân loại vẫn còn — sửa rồi chạy lại Bước 1"]
    J -- "Không" --> L["Sổ theo dõi THEO_DOI_GCN.xlsx"]
    H --> M["Tuỳ chọn: chế độ Tách theo thôn / thôn cũ, Lọc theo chủ (BR-05)"]
    M --> N["Mỗi thôn một file phân loại"]
    L --> O["Vận hành nhập kết quả điều tra ở trang Sổ theo dõi"]
```

| # | Bước | Ai | Đầu vào | Đầu ra | Trang / nút |
|---|---|---|---|---|---|
| a1 | Tải Excel lên, chọn file | Vận hành | Excel TDP mới (bắt buộc), TDP cũ, tổng hợp đã xử lý (tùy chọn) | File trong `dau_vao/excel/` của địa bàn | **Chạy bước Excel**, khung *Bước 1 — Gộp, lọc, phân loại* → **Tải Excel TDP lên**. Không chọn phiên (từ 22/11/2026): máy chủ tự dùng phiên Bước 1 mới nhất của địa bàn (chưa có thì tạo `buoc_1`); chỉ phường có danh sách phân loại riêng của từ hai tổ mới hiện ô **Tổ dân phố** đầu trang |
| a2 | Chạy Bước 1 *Phân loại* | Vận hành | a1 | `PHAN_LOAI_DAT.xlsx` (sheet `TỔNG HỢP`, nhóm đất, `Đất UBND`, `Cần rà soát`) | **▶ Chạy**; khung *Đang chạy … trên máy chủ*, **Log**, **⏹ Dừng** |
| a3 | Bước 2 tự chạy | Máy chủ | a2 | Sổ theo dõi thêm thửa mới (bảng sổ trong CSDL máy chủ); `Xung đột nguồn` (số dòng ở kết quả việc) | (tự động: việc nền `buoc_2` máy chủ tự xếp khi Bước 1 *Phân loại* xong — `trung_tam/buoc_2.py`, `trung_tam/lam_viec.py`; cờ `--roi-buoc-2` chỉ khi chạy dòng lệnh) |
| a4 | Tách theo thôn / thôn cũ (khi cần giao từng thôn) | Vận hành | a2 + tờ của thôn khai ở **Quản trị** | `<thôn> phân loại đất.xlsx`, `Chưa gán thôn phân loại đất.xlsx` | Ô *Chế độ* → **Tách theo thôn** / **Tách theo thôn cũ**; ô **Lọc theo chủ** |
| a5 | Nhập kết quả điều tra | Vận hành | Sổ theo dõi | Cột vàng của sổ (xác minh chủ, tình trạng GCN, đã thu…) | **Sổ theo dõi** → **Lưu vào sổ theo dõi** |
| a6 | Kiểm trước (không bắt buộc) | Người bảo trì | Bộ file a1 | Dòng `✗` / `⚠` | Chỉ dòng lệnh `scripts/0_kiem_tra.py --luong excel` |

## (b) Hồ sơ quét: tiếp nhận → OCR Bước 4 → rà soát → Bước 5 → bàn giao

```mermaid
flowchart TD
    S1["Vận hành: Ghép điện thoại (mã QR một lần, 10 phút)"] --> S2["Bá Nin Quét chụp GCN / GT, gửi lên máy chủ"]
    S2 --> S3["Máy chủ chấm ảnh, đọc mã bìa bằng RapidOCR, tự dò 4 góc"]
    S3 --> S4{"Mã đọc chắc?"}
    S4 -- "Không" --> S5["Hồ sơ Cần kiểm mã: Vận hành gõ / chọn mã, sửa trang"]
    S4 -- "Có" --> S6["Mã tự đặt"]
    S5 --> S7["Chuyển vào OCR"]
    S6 --> S7
    U1["Vận hành: Đưa thư mục hồ sơ lên / Chọn file ZIP"] --> Q
    S7 --> S8{"Kiểm lô: trùng mã ở địa bàn, thiếu GCN?"}
    S8 -- "Lỗi / trùng" --> S9["Không chuyển — vào thư mục Trùng hoặc báo lỗi"]
    S8 -- "Đạt" --> Q["Hàng đợi: một việc OCR mỗi thôn"]
    Q --> O1["QTV bấm ▶ Chạy ở khung Bước 4 (hồ sơ Chuyển vào OCR: máy chủ tự xếp)"]
    O1 --> O2["Máy thợ có 9router OCR hồ sơ mới (BR-06, BR-07)"]
    O2 --> O3{"Mã có trong Biểu 1 (đã làm)?"}
    O3 -- "Có" --> O4["Không OCR (BR-02)"]
    O3 -- "Không" --> O5["Dòng mới nối vào bảng rà soát phiên ocr_thôn"]
    O5 --> R1["Người rà soát đối chiếu ảnh, sửa ô, đặt Đã kiểm / Loại bỏ"]
    R1 --> R2{"Phiên lớn?"}
    R2 -- "Có" --> R3["Chia / Gộp: chia phần, gộp bảng trả về (BR-13)"]
    R3 --> R1
    R2 -- "Không" --> P1["Báo cáo Bước 5: chọn chế độ xuất, phạm vi"]
    P1 --> P2{"Còn dòng chưa đạt chuẩn?"}
    P2 -- "Có, chế độ mặc định" --> P3["Bước 5 dừng — rà soát tiếp hoặc chọn chế độ Tách"]
    P2 -- "Không / chế độ Tách" --> P4["BIEU 01 + DoiChieu; tự đánh dấu sổ theo dõi"]
    P4 --> P5{"BÁO CÁO ĐẠT KIỂM CÔNG THỨC?"}
    P5 -- "Chưa đạt" --> P6["Đọc lý do, không bàn giao"]
    P5 -- "Đạt" --> P7["Mang đi bàn giao VPĐK"]
    P7 --> P8["Đánh dấu đã bàn giao — hồ sơ vào sổ bàn giao (BR-22)"]
```

| # | Bước | Ai | Đầu vào | Đầu ra | Trang / nút |
|---|---|---|---|---|---|
| b1 | Ghép điện thoại | Vận hành | Tài khoản đã đăng nhập | Mã QR một lần, hạn 10 phút | **Tiếp nhận hồ sơ** → **Ghép điện thoại**; **Tạo mã mới**, **Chép liên kết** |
| b2 | Chụp và gửi hồ sơ | Vận hành (điện thoại) | GCN, thẻ GT | Hồ sơ trên máy chủ, ảnh đã chuẩn hóa, bỏ EXIF | Bá Nin Quét → Cài đặt → Máy chủ tiếp nhận Bá Nin → Ghép nối; hoặc chế độ tripod (**Chụp GCN** F8, **Chụp GT** F9) |
| b3 | Kiểm mã, sửa trang | Vận hành | Hồ sơ *cần kiểm*, dòng *Mã đọc từ bìa:* | Mã đúng; trang đúng nhóm, đúng chiều | Ô mã → Enter / **Xác nhận** / **Lưu mã**; **Xoay trái** / **Xoay phải**; **Sửa trang** (*Khoanh vùng mã*, *Chỉnh 4 góc*…) |
| b4 | Chuyển vào OCR | Vận hành | Hồ sơ đã kiểm (tích **Chuyển cả hồ sơ chưa kiểm mã** nếu cần) | `<Mã> - GCN.pdf`, `<Mã> - GT.pdf`; một việc OCR mỗi thôn | **Chuyển vào OCR** → hộp *Kết quả chuyển vào OCR* → **Xong** |
| b4' | Hoặc tải PDF quét lên | Vận hành | PDF / ảnh / ZIP | Hồ sơ trong `dau_vao/ho_so_quet/<thôn>/` | **Chạy bước OCR** → **Đưa thư mục hồ sơ lên** / **Chọn file ZIP** |
| b5 | Chạy Bước 4 | QTV (máy thợ có 9router); hồ sơ từ b4 thì máy chủ tự xếp, không cần QTV (BR-07) | Hồ sơ chưa OCR của thôn | Dòng mới nối vào `Rà soát <thôn>.xlsx` của phiên `ocr_<thôn>` | **Chạy bước OCR** → khung *Bước 4 — OCR hồ sơ quét* → *OCR mới* → **▶ Chạy**; bảng việc, **Nhật ký** |
| b6 | Rà soát | Người rà soát | Bảng rà soát + ảnh trang | Dòng *Đã kiểm* / *Loại bỏ*, ô đã sửa; sổ theo dõi tự đánh dấu dần (60 giây sau lần lưu cuối) | **Rà soát OCR**: form một dòng, khung ảnh, **Lưu** |
| b7 | Chia / gộp (khi nhiều người) | Người rà soát chính | Phiên rà soát | ZIP mỗi phần; bảng chính đã gộp; trên máy chủ trung tâm mỗi dòng đổi có nhật ký trước / sau (không sao lưu file — bản trên máy mới sao lưu file) | **Chia / Gộp** → **Chia thành các phần**, **Tải ZIP**, **Chọn bảng trả về**, **Ghi vào bảng chính** |
| b8 | Xuất Bước 5 | Người rà soát / Vận hành | Bảng rà soát đã kiểm | `BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx` (BIEU 01, `DoiChieu`, `Chưa đạt chuẩn` nếu tách); gói hồ sơ GCN / GT | **Rà soát OCR** → **Báo cáo Bước 5** → *Chế độ xuất*, *Phạm vi*, *Xuất kèm hồ sơ GCN/GT* → **Xuất báo cáo** |
| b9 | Bàn giao | Vận hành | Báo cáo đạt kiểm công thức | Hồ sơ vào `ban_giao/so_ban_giao.xlsx`; lần xuất sau mặc định *Chỉ hồ sơ chưa bàn giao* | Bảng *Báo cáo đã xuất* → **Đánh dấu đã bàn giao** (**Bỏ đánh dấu**, **Sửa**) |
| b10 | Sửa hồ sơ đã chuyển | Người gửi hoặc QTV | Hồ sơ *đã chuyển* | Hồ sơ về *Chờ chuyển*; dòng rà soát cũ *Loại bỏ* | **Tiếp nhận hồ sơ** → **Thu hồi** |

Luồng phụ: trang **Đổi tên theo mã GCN** (thí điểm) đặt lại tên PDF quét theo mã GCN trên thư mục máy thợ; **chưa nối vào Bước 4**.

## (c) Nhập đơn đăng ký → in → lưu vào hồ sơ

```mermaid
flowchart TD
    N1["Vận hành chọn mẫu: Đất ở / Nông nghiệp 1 thửa / Nông nghiệp nhiều thửa"] --> N2["Chụp CCCD + ký: điện thoại, tripod, hoặc Chọn file / Ký trên màn hình"]
    N2 --> N3["Máy cắt thẻ, đọc mã QR: điền Họ và tên, Số CCCD, năm sinh"]
    N3 --> N4["Gõ người, thửa, tờ; dấu ✓ / ✗ theo danh sách phân loại"]
    N4 --> N5["Máy điền sẵn Diện tích, Mục đích, Thời hạn, Nguồn gốc"]
    N5 --> N6{"Có chung quyền?"}
    N6 -- "Có" --> N7["Bảng thành viên → in kèm Mẫu số 15a"]
    N6 -- "Không" --> N8["Bản xem trước"]
    N7 --> N8
    N8 --> N9["In đơn — người dân ký"]
    N9 --> N10{"Lưu kiểu nào?"}
    N10 -- "Lưu lên máy chủ" --> N11["Đơn đã lưu (cột Theo ngày) → sau đó Chuyển vào OCR"]
    N10 -- "Lưu vào hồ sơ" --> N12["Mã CHUACOGIAY_mã xã_tờ_thửa; GCN.pdf + GT.pdf; dòng BIEU 01 Đã kiểm ở phiên ddk_thôn (BR-18)"]
    N12 --> N13{"Mã / thửa trùng?"}
    N13 -- "Có" --> N14["Từ chối, chỉ cách sửa đơn cũ (BR-19)"]
    N13 -- "Không" --> N15["Tự điền Thông tin chủ còn trống (BR-20)"]
    N15 --> N16["Bước 5 chọn phiên ddk_thôn — kèm Thông báo kết quả"]
```

| # | Bước | Ai | Đầu vào | Đầu ra | Trang / nút |
|---|---|---|---|---|---|
| c1 | Chọn mẫu đơn | Vận hành | — | Form đúng mẫu PL01 | **Nhập đơn đăng ký**, ba tab *Đất ở*, *Nông nghiệp 1 thửa*, *Nông nghiệp nhiều thửa* |
| c2 | CCCD và chữ ký | Vận hành + người dân | Thẻ CCCD, chữ ký | Ảnh thẻ đã cắt; *Họ và tên*, *Số CCCD* tự điền (ô tô vàng khi đọc chữ in → **Đã so khớp**) | **Ghép điện thoại**; **Chụp CCCD** (máy tính, chụp liên tiếp hai mặt; tab **Chỉ in CCCD** in thẻ không tạo đơn) / **Chụp mặt trước** / **Chụp mặt sau** (điện thoại); **Ký trên màn hình…**; **Chọn ảnh chữ ký…** |
| c3 | Nhập thửa | Vận hành | Tờ / thửa (hoặc **Phiếu kê thửa** đã ghi) | Dấu ✓ / ✗; diện tích, mục đích điền sẵn | Ô *Thửa đất số*, *Tờ bản đồ số*; lưới nhiều thửa; **Phiếu kê thửa** → **Đọc phiếu** → **Áp dụng vào đơn** |
| c4 | Chung quyền (nếu có) | Vận hành | Danh sách người dùng chung | Trang Mẫu số 15a | Ô **Có chung quyền**, **＋ Thêm người** |
| c5 | In | Vận hành | Bản xem trước | Đơn A4 (kèm trang CCCD) | **In đơn** (Ctrl+P) |
| c6 | Lưu | Vận hành | Đơn đã ký | Đơn đã lưu (sửa được) hoặc hồ sơ ĐKĐĐ trong phiên `ddk_<thôn>` | **Lưu lên máy chủ**; **Lưu vào hồ sơ** (ô *Tải luôn bản in gộp đơn + CCCD…*) |
| c7 | Sửa / ký bù / bổ sung CCCD | Vận hành | Đơn ở cột *Theo ngày* | Đơn thay bản cũ (bản cũ dời `_cu_<giờ>/`) | **Lưu thay đổi**, **Ký bù**, **Bổ sung CCCD** |
| c8 | Hủy đơn | Người lưu đơn hoặc QTV | Đơn đã lưu | Dòng báo cáo *Loại bỏ*, Thông tin chủ trả về | Chuột phải → **Hủy đơn** |
| c9 | Thông báo kết quả | Vận hành | Đơn đang mở | Thông báo theo mẫu PL01 | Nút chuyển **Đơn đăng ký** \| **Thông báo kết quả** |
| c10 | In cả ngày | Vận hành | Ngày ở cột *Theo ngày* | PDF ghép sẵn in hai mặt | **In cả ngày** |

Đơn giấy đã ký đi đường khác: đặt mỗi hồ sơ một thư mục trong `dau_vao/bieu_mau_da_ky/<thôn>/`, QTV chạy Bước 4 chế độ *OCR đơn ĐKĐĐ (chưa có GCN)*, rồi rà soát phiên `ddk_<thôn>` như luồng (b).

## (d) Bản đồ: đọc DGN → quy chủ

```mermaid
flowchart TD
    M1["QTV: Quản trị → Bộ bản đồ: thêm bộ, tải file .dgn"] --> M2["Bấm đọc — việc xếp cho máy thợ"]
    M2 --> M3["Máy thợ chạy MicroStation ngầm, xuất DXF, dựng thửa từ level ranh chuẩn"]
    M3 --> M4["Tờ vào bảng bản đồ của máy chủ; thanh bên nhắc Đọc bản đồ xong"]
    M4 --> M5["Trang Bản đồ: tô màu theo Bước 1 của thôn đang chọn"]
    M5 --> M6["Thẻ Cần quy chủ: chọn thửa còn trống chủ"]
    M6 --> M7["Thẻ thửa → tab Quy chủ: Chủ sử dụng xác minh, Ghi chú (tự lưu)"]
    M7 --> M8{"Người khác vừa sửa cùng ô?"}
    M8 -- "Có" --> M9["Không ghi, thẻ nạp giá trị mới (BR-21)"]
    M8 -- "Không" --> M10["Ghi phủ lên Bước 1; Tiến độ, Báo cáo ngày, Cần quy chủ dùng giá trị mới"]
```

| # | Bước | Ai | Đầu vào | Đầu ra | Trang / nút |
|---|---|---|---|---|---|
| d1 | Thêm bộ, tải `.dgn` | QTV | File `.dgn` của xã / xã cũ | Bộ bản đồ (bộ chính / bộ phụ) | **Quản trị** → *Bộ bản đồ* |
| d2 | Đọc bản đồ | QTV → máy thợ có MicroStation V8i | d1 | Tờ (thửa, nhãn, tọa độ) trên máy chủ; dữ liệu thô `raw/` | Nút đọc ở *Bộ bản đồ*; **⏹ Dừng** |
| d3 | Khai tờ cho thôn | QTV | Danh sách tờ đã đọc | Cột *Tờ bản đồ*, *Thôn cũ gộp vào* của thôn | **Quản trị** → *Thôn / TDP* → **Sửa** / **Thêm thôn** → **Lưu thôn** |
| d4 | Xem tờ, tìm thửa | Mọi người có quyền xem | Tờ + Bước 1 | Thửa tô màu theo sheet nguồn | **Bản đồ**: ô Tờ, ô tìm theo tên, phím tắt |
| d5 | Quy chủ | Vận hành | Thửa cần quy chủ | Tên chủ ghi phủ lên Bước 1; nhật ký quy chủ | Thẻ *Cần quy chủ*; thẻ thửa → **Quy chủ** |
| d6 | Xem khi mất mạng | Vận hành (app Bá Nin) | Bản đồ đã lưu trên máy | Xem tờ, thẻ thửa (không quy chủ được) | Dòng **Không có mạng** |

## (e) Báo cáo ngày

```mermaid
flowchart TD
    E1["Mở Tiến độ → tab Báo cáo ngày"] --> E2{"Đã có file BÁO CÁO CÔNG VIỆC?"}
    E2 -- "Chưa" --> E3["Tự tạo theo mẫu: TỔNG HỢP + mỗi thôn một sheet"]
    E2 -- "Có" --> E4["▶ Cập nhật hôm nay (hoặc máy chủ tự chạy 23:00)"]
    E3 --> E4
    E4 --> E5["Tổng phải làm: danh sách phân loại chia theo tờ của thôn (BR-05)"]
    E4 --> E6["Thu thập / Hoàn thiện: hồ sơ theo thôn của phiên OCR (BR-23)"]
    E4 --> E7["Đã bàn giao VPĐK: tự đếm từ sổ bàn giao"]
    E5 --> E8["Ghi đè sáu dòng loại đất + dòng Chưa khớp danh sách phân khai"]
    E6 --> E8
    E7 --> E8
    E8 --> E9["Vận hành gõ số nhập tay (thắng số tự đếm) → 💾 Lưu số nhập tay"]
    E9 --> E10["Tải file / Mở trên Google Sheets / Chia sẻ cho lãnh đạo"]
```

| # | Bước | Ai | Đầu vào | Đầu ra | Trang / nút |
|---|---|---|---|---|---|
| e1 | Tạo file lần đầu | Vận hành (quyền sửa) | Danh sách thôn | `bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx` | **Tiến độ** → tab *Báo cáo ngày* |
| e2 | Cập nhật | Vận hành, hoặc máy chủ lúc 23:00 | Bước 1, quy chủ, bảng rà soát, sổ bàn giao | Sáu dòng loại đất mỗi thôn; sheet *TỜ BẢN ĐỒ THÔN CŨ*, *QUY ĐỔI TỜ BẢN ĐỒ*, *LƯU Ý* | **▶ Cập nhật hôm nay** |
| e3 | Số nhập tay | Vận hành | Số bàn giao, phân khai theo năm | Ô nhập tay (lượt cập nhật không đụng) | Bấm tên thôn → **💾 Lưu số nhập tay** (**Hoàn tác**); ô *Kỳ theo dõi* → **Lưu kỳ** |
| e4 | Gửi lãnh đạo | Vận hành | File đã cập nhật | File tải về / Google Sheet cố định | **⬇ Tải file báo cáo**, **Mở trên Google Sheets**, **Chia sẻ** |

## Cần người dùng xác nhận

1. Thứ tự thực tế giữa *Nhập đơn* (luồng c) và *Tiếp nhận* (luồng b) ở bàn tiếp dân: làm song song hay theo lượt.
2. Ai là người bấm **Xuất báo cáo** và **Đánh dấu đã bàn giao** trong thực tế (người rà soát, tổ trưởng hay quản trị viên).
3. Có ngưỡng nào để coi một phiên là "lớn", phải chia (b7) không — hiện tùy người dùng.
4. Hồ sơ từ trang **Tiếp nhận hồ sơ** sau khi **Chuyển vào OCR** được máy chủ tự xếp việc; hồ sơ tải PDF lên ở **Chạy bước OCR** thì chờ QTV bấm **▶ Chạy** — đúng như mong muốn không (cùng câu hỏi ở [06](06-quy-tac-nghiep-vu.md), mục *Cần người dùng xác nhận*, câu 8–9).
5. Lịch cập nhật báo cáo ngày 23:00 và "lũy kế đến hôm nay" có khớp kỳ báo cáo của xã / phường không.
6. Quy trình bàn giao ngoài hệ (biên bản, ký nhận, định dạng nộp — file Excel, gói ZIP hay bản in) chưa có trong tài liệu.
