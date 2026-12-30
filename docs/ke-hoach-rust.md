# Kế hoạch chuyển toàn bộ sang Rust

Trạng thái: **đã duyệt 22/11/2026** (mục 8, 9). Người dùng: "Lên plan chuyển toàn bộ sang luôn đi", tham khảo [rust-anything](https://github.com/erkamyaman/rust-anything). Số đo và ước lượng ở mục 2, 5–9 là của ngày 22/11/2026 trên `main` và máy Oracle lúc đó — giữ làm lịch sử kế hoạch, **không phải trạng thái hiện tại**; trạng thái hiện tại ở đoạn ngay dưới (đối chiếu `main` mỗi đợt rà docs #1674).

**Trạng thái hiện tại (29/12/2026 tối, `main` `80285e5`; VPS vẫn `be39821` deploy 08:34 28/12/2026, đợt sau chưa deploy — Chỉ in CCCD #1767/#1768 đã gộp nhưng chưa lên production):** 294/295 tuyến Python có bản Rust (đọc 83, ghi 186, tệp 25; đếm lại bằng `scripts/dem_tuyen.py` 30/12/2026, thêm 3 tuyến chỉ có bản Rust); tuyến chưa có còn `buoc-0` (không ưu tiên, Walter chốt không quan trọng). 3 tuyến Chỉ in CCCD (`anh-the`, `chi-in-cccd/pdf`, `chi-in-cccd/gan`, #1767) có bản Rust parity 30/12/2026 (`nhap_don_chi_in.rs`) nhưng chỉ bật bằng dòng đích danh `CHI_DICH_DANH` — `rust ghi *` / `so *` không tự bật, production vẫn Python tới khi đo parity trên dữ liệu thật rồi Walter chốt bật từng tuyến. Đã mở production 81/85 tuyến đọc Rust + lệnh bước 1/2 (`BANIN_LENH_RUST=buoc-1,buoc-2`) từ 24/12/2026; 4 tuyến đọc giữ so (`quan-tri/so-do`, `quan-tri/truy-van-cham`, `suc-khoe`, `su-kien` — cách so nội dung ở [kt1-so-rust.md](kt1-so-rust.md), chưa mở thêm tuyến nào); tuyến ghi phần lớn vẫn Python trả lời thật, nhóm trả lời khác dạng bản Python chỉ bật bằng dòng đích danh (`CHI_DICH_DANH`, `rust ghi *` không bật). Việc nền Rust đủ 8/8 loại trong mã nhưng chưa bật (`BANIN_VIEC_RUST`/`BANIN_LICH_RUST` tắt trên production). Nhánh `python-cuoi` chưa tạo (main còn đủ Python; tạo ngay trước PR gỡ mã Python đầu tiên, mục GĐ6). Quy trình Walter chốt 28/12/2026: tuyến nào active Rust được thì active, so sánh/parity đàng hoàng, đủ gate (≥20 lượt so khớp, ≥3 ngày, 0 lệch, 0 lỗi 5xx) và cover kỹ scenario là rút Python fallback ngay — **không chờ 30 ngày ổn định**, không viết tiếp Python/pytest cho phần đã active, test mới Rust-only.

## 1. Đích đến

Không còn Python trên máy chủ, máy thợ và gói gửi người dùng. Cơ sở dữ liệu PostgreSQL, giao diện Vue, đường dẫn API và tên thư mục dữ liệu **giữ nguyên**: người dùng không phải học lại, app điện thoại không phải cập nhật theo.

| Giữ nguyên, không viết lại | Lý do |
|---|---|
| Giao diện Vue (`ui/web`) | Chạy trong trình duyệt, gọi API như cũ |
| App Bá Nin Quét (Swift, Kotlin, .NET) | Giao diện máy ảnh phải là mã gốc của từng hệ; chỉ xét dùng chung lõi ở GĐ7 |
| PostgreSQL, Caddy, Google Drive | Không liên quan ngôn ngữ |
| LibreOffice, Chromium (in PDF), MicroStation | Chương trình ngoài, Rust gọi như Python đang gọi |
| RapidOCR: file mô hình ONNX | Chạy bằng ONNX Runtime; chỉ viết lại phần trước và sau mô hình |

Vỏ app Windows (`vo_app`, Tauri) đã là Rust.

## 2. Khối lượng

Khoảng **79.600 dòng Python** (không tính test), 37 bảng CSDL, 253 tuyến API máy chủ trung tâm, 163 tuyến giao diện cục bộ, 1.828 hàm test.

| Phần | Dòng | Ghi chú |
|---|---:|---|
| `scripts/` gốc (Bước 0–5, báo cáo, quy chủ…) | 16.083 | |
| `scripts/ocr` | 6.600 | Tách trường, kiểm tra, bảng rà soát |
| `scripts/kho` | 6.355 | Chế độ kho Drive; máy chính thôi dùng từ 01/11, máy khác chưa kiểm. `drive_rest`, `loi`, `to_ban_do` máy chủ trung tâm còn nạp |
| `scripts/may_chu` | 3.714 | CCCD, dò góc, làm rõ ảnh |
| `scripts/ban_do` | 1.383 | Đọc DGN, hình học |
| `ui/core` | 11.204 | Quy tắc dùng chung, máy chủ trung tâm nạp trực tiếp |
| `ui/api` | 9.506 | Máy chủ giao diện cục bộ 8501 |
| `trung_tam` (lõi + tuyến + migration + triển khai) | 24.071 | |
| Đóng gói | 720 | |

Chia `scripts` + `ui/core` + `trung_tam` theo thư viện: 23.034 dòng thuần (dễ chuyển nhất), 20.442 dòng CSDL / web, 16.410 dòng Excel, 7.109 dòng ảnh / OCR / PDF, 2.415 dòng khác.

**Giảm khối lượng trước khi chuyển (đã chốt, mục 8):** bỏ chế độ kho Drive và máy chủ giao diện cục bộ thì khỏi viết lại **tối đa** 15.900 dòng (20 %), trừ phần máy chủ trung tâm còn nạp (gọi Drive, đọc tờ bản đồ).

## 3. Cách chuyển

**Thay dần sau một cửa, không viết lại rồi đổi một lần.**

```
Trình duyệt / app ─ Caddy ─► cửa Rust (axum) ─┬─► tuyến đã chuyển: Rust trả lời
                                              └─► tuyến chưa chuyển: chuyển tiếp sang Python
                                      cùng một PostgreSQL, cùng một kho tệp
```

Mỗi phần đi qua năm bước (cách của rust-anything):

1. **Ghi:** chạy bản Python trên bộ ca, lưu kết quả làm chuẩn.
2. **Viết** bản Rust.
3. **So:** mọi ca phải trùng. Excel so từng ô, màu, công thức; API so mã trả về, thân, dòng CSDL thay đổi.
4. **Chạy song song:** Python trả lời, Rust chạy kèm để so, ghi chỗ lệch. Chỉ áp dụng cho phần đọc; phần ghi thì so trên CSDL bản sao.
5. **Bật:** Rust trả lời, Python còn đó để quay về. Đủ gate từng tuyến (≥20 lượt so khớp, ≥3 ngày, 0 lệch, 0 lỗi 5xx) và cover kỹ scenario thì rút bản Python của phần ấy ngay (Walter chốt 28/12/2026, bỏ chờ 30 ngày).

Quy tắc giữ an toàn:

- Mỗi tuyến và mỗi bước có **công tắc về Python**, đổi không cần đưa bản mới.
- Trong lúc chuyển, **sqlx là nơi duy nhất đổi cấu trúc CSDL** trên máy chủ thật (`banin-csdl len`, migration ở `rust/crates/csdl/migrations`; `cap_nhat.sh` đếm file migration trong gói deploy rồi so `ban_csdl` dạng `sqlx-NNNN`). Chỉ thêm, không xóa hay đổi tên cột; file migration đã chạy trên máy chủ thì không sửa (sqlx kiểm checksum). Alembic không còn đổi cấu trúc nữa — `csdl::ALEMBIC_HEAD` chỉ còn là mốc lịch sử (revision của migration cuối, `25a9fd3e1aa9`), và Alembic đã gỡ trong đợt cắt 12/12/2026 (cùng tuyến suc-khoe sang Rust). Các bước chuyển (song song → đánh dấu `_sqlx_migrations` trên CSDL thật 12/12/2026 → `cap_nhat.sh` gọi `banin-csdl len` → gỡ Alembic) ở [rust/README.md](../rust/README.md) mục *CSDL: migration sqlx* — cả bốn bước xong 12/12/2026; người dùng đã chốt 29/11/2026 tối: song song từ khi gộp #924, đánh dấu + đổi nơi chạy sau 1–2 tuần không lệch, gỡ Alembic cùng đợt gỡ Python (thực tế gỡ sớm hơn, cùng đợt cắt + suc-khoe).
- Phần đang chuyển thì **đóng băng**: sửa nghiệp vụ chờ xong hoặc sửa cả hai bản. Từ 15/11 tới nay `trung_tam` có 223 commit và `scripts` có 49, nên không đóng băng thì bản chuẩn đổi liên tục.
- Phần đã chuyển: tính năng mới chỉ viết bằng Rust.
- Bộ ca chỉ dùng **dữ liệu giả**. Ca lấy từ hồ sơ thật chứa CCCD thì để ngoài git và chỉ trên máy quản trị.
- Biên dịch trên máy dựng riêng (Linux ARM64 và Windows x64), không biên dịch trên máy Oracle đang chạy thật.

**Về công cụ rust-anything:** tạo ngày 16/11/2026, giấy phép MIT. Thử ở GĐ0 trên **một** hàm thuần, trong bản sao cách ly, ghim phiên bản, không chạy lệnh `setup` (lệnh này sửa cấu hình Claude). `record` chạy mã gốc nhiều lần nên không được trỏ vào CSDL hay dữ liệu thật. Thử thấy lợi thì dùng tiếp cho phần thuần; không thì chỉ giữ cách làm.

## 4. Thư viện thay thế (tra crates.io 22/11/2026)

| Đang dùng | Thay bằng | Rủi ro |
|---|---|---|
| FastAPI, uvicorn | axum 0.8, utoipa 6.0 | Thấp |
| SQLAlchemy, psycopg | sqlx 0.9 | Vừa: phải viết lại truy vấn |
| requests, google-auth | reqwest + rustls + rustls-graviola + webpki-roots, crate `google` tự viết (yup-oauth2 bật ring — mã C; chốt 25/11/2026, `rust/thu-nghiem/https/`) | Thấp |
| pandas, openpyxl (đọc) | calamine 0.38 | Thấp |
| openpyxl (tạo mới) | rust_xlsxwriter 0.103 | Thấp |
| openpyxl (**sửa file mẫu giữ định dạng**) | Sửa thẳng XML (quick-xml + zip); umya-spreadsheet đã thử, không dùng | Vừa: đã thử, không khác ô nào |
| python-docx (**điền mẫu Word**) | Sửa thẳng XML; docx-rs đã thử, không dùng | Vừa: đã thử, trùng C14N. `html_don` (xem trước / in) chưa thử |
| pypdfium2, pypdf | pdfium-render 0.9, lopdf 0.47 | Thấp |
| OpenCV (dò góc, làm rõ, QR: ~35 hàm) | opencv 0.102 (gọi thư viện C++) hoặc viết lại đúng số học; hàm sẵn của imageproc không trùng | **Cao**, chưa thử |
| RapidOCR, onnxruntime-gpu | ort 2.0.0-rc.15 (**chưa có bản ổn định**) + viết lại trước / sau mô hình | Vừa: đã thử, 998/998 dòng trùng trên CPU; nhị phân musl tĩnh không nạp được onnxruntime |
| zxing-cpp | zxing-cpp 0.5 hoặc rxing 0.9 | Vừa |
| pyproj, ezdxf | proj4rs 0.3, dxf 0.6 | Vừa |
| pywin32 (MicroStation) | windows 0.62 | Vừa |
| `re` (210 mẫu, 72 chỗ dùng nhìn trước / sau) | regex, fancy-regex 0.20 | Vừa: chữ có dấu, NFC |
| Nuitka, gói ZIP | Một file chạy duy nhất, Tauri | Thấp, gói nhẹ hơn |

## 5. Các giai đoạn

Thời lượng là **ước lượng, chưa đo**, tính theo nhịp làm hiện tại; ước lượng lại sau GĐ1.

### GĐ0 — Chuẩn bị (1–2 tuần)

- Sửa bằng Python hai chỗ nóng: ghi sổ nền (261 lượt / 48 giờ, trung bình 48,7 giây) và số lượt hỏi danh sách việc (25.954 / 24 giờ).
- Làm xong hai việc đã bàn: bỏ ô phiên ở Chạy bước Excel, sắp lại Drive. Làm trước để khỏi chuyển mã sắp bỏ.
- Chốt mục 8; gỡ phần không chuyển.
- Workspace `rust/`, CI dựng Linux ARM64 + Windows, kiểm `fmt`, `clippy`, test. Máy chạy CI riêng phải bật lại.
- **Bốn thử nghiệm quyết định:** (a) điền mẫu Excel Bước 5, (b) điền mẫu Word đơn / thông báo, (c) RapidOCR qua `ort` trên CUDA, (d) đọc DGN qua MicroStation. Làm trước vì hỏng ở đây thì "toàn bộ" phải đổi phạm vi.
- Đổi test máy chủ: 433 hàm đang chạy chung tiến trình, 36 / 41 file chèn dữ liệu bằng ORM trong giao dịch chưa commit, máy chủ Rust không nhìn thấy. Chuyển sang CSDL bản sao cho từng test và gọi HTTP thật, chạy được với cả hai bản.

**Qua cổng khi:** bốn thử nghiệm đạt, test mới chạy xanh với bản Python.

### GĐ1 — Thí điểm: phủ Sheet phân loại (1 tuần)

`phan_loai_phu` (28,7 giây trên Oracle, tiến trình riêng, chỉ file vào, file ra).

**Qua cổng khi:** nhanh ≥ 5 lần, trùng mọi ô và màu. Từ đây ước lượng lại toàn bộ.

### GĐ2 — Lõi nghiệp vụ thuần (3–4 tuần)

`config`, chuẩn hóa tên / địa chỉ / mã GCN, quy đổi tờ, `ocr/extract`, `ocr/validate`, `dia_chi`, quy tắc của `ui/core`, hình học bản đồ. Python gọi qua PyO3 nên mọi nơi đang dùng được lợi ngay, và một quy tắc chỉ có một bản.

**Qua cổng khi:** 967 hàm test ngoài API xanh khi gọi lõi Rust, so đủ các bảng rà soát trên máy quản trị, không lệch ô nào.

### GĐ3 — Excel và Word: Bước 0, 1, 2, 5, báo cáo ngày, thông báo (5–6 tuần)

Thành lệnh `banin buoc-1 …` cùng tham số, cùng log, cùng mã thoát. Máy chủ và máy thợ gọi lệnh Rust thay script.

**Qua cổng khi:** báo cáo Bước 5 của cả 11 phiên Cẩm Lý trùng từng ô; mở bằng Excel thật và LibreOffice không báo sửa lỗi.

### GĐ4 — Máy chủ trung tâm (6–8 tuần)

Thứ tự: cửa Rust + đăng nhập / quyền → tuyến chỉ đọc (100 GET) → bản đồ → sổ theo dõi, rà soát → tiếp nhận, nhập đơn → quản trị. Sau đó tới máy làm việc, lịch 23:00, luồng Sheet, kho tệp Drive, sao lưu.

Phải tách trước: trạng thái đang giữ trong một tiến trình (ai đang làm hồ sơ nào, tripod, nhớ đệm bản đồ, khóa tạo Sheet). Hai bản chạy cùng lúc thì phải đưa xuống PostgreSQL, nếu không sẽ sai hoặc tạo hai Sheet.

**Qua cổng khi:** test xanh với bản Rust, đủ gate so sánh từng tuyến (≥20 lượt so khớp, ≥3 ngày, 0 lệch, 0 lỗi 5xx), tải giờ cao điểm không chậm hơn.

### GĐ5 — OCR và ảnh: Bước 4, Tiếp nhận, Đổi tên theo mã GCN (6,5–8,5 tuần)

RapidOCR, dò góc, làm rõ, QR thẻ, gọi LLM, chạy nhiều tiến trình, chia GPU.

**Qua cổng khi:** trên bộ chuẩn, tỷ lệ đúng từng trường **không thấp hơn** bản Python và thời gian mỗi trang không chậm hơn. Ở đây không đòi trùng từng byte vì phép tính ảnh có sai số.

#### Tuyến ảnh của máy chủ còn ở Python — cách so (đề xuất 29/11/2026)

Các tuyến dưới chưa chuyển vì test so hai bản đòi trả lời + mọi bảng + kho tệp **trùng từng byte**, mà Pillow / OpenCV / pypdfium2 / RapidOCR không ra trùng byte với thư viện Rust. Chia theo việc tuyến làm với ảnh:

| Tuyến | Bản Python làm gì với ảnh | Trùng byte? | Cách so đề xuất | Rủi ro |
|---|---|---|---|---|
| `POST /tripod/lenh/{id}/anh`, lệnh của **đơn đang mở** | Ghi nguyên byte vào kho (như `POST /don-mo/{id}/anh`); rộng / cao ảnh gốc từ header (`Image.open().size`) | **Có** — phần ghi chỉ chuyển byte | Rộng / cao: **so siêu dữ liệu** — bản Rust đọc header JPEG (SOFn) / PNG (IHDR) trong một tập con chắc chắn Pillow đọc ra cùng số (8 bit, 1 / 3 / 4 thành phần, đoạn quen, CRC đúng, dưới trần điểm ảnh của Pillow); ngoài tập con đó (ảnh hỏng Pillow trả 0 × 0, MPF nhiều ảnh, đoạn lạ) thì nhường Python. Trả lời, bảng, kho tệp vẫn so từng byte. Bộ đọc header gắn với **Pillow 13.0.0** — nâng Pillow thì đối chiếu lại | Thấp. **Làm thử** (`tuyen_ghi/tripod_anh.rs`, #926). Khi chạy so trên máy chủ nên đo tỷ lệ nhường của ảnh điện thoại thật (Ultra HDR / MPF, byte đệm 0xFF) |
| `POST /tripod/lenh/{id}/anh`, lệnh của **hồ sơ** và `POST /tiep-nhan/{id}/trang` | `chuan_hoa_anh` (xoay EXIF, thu cạnh, JPEG q90 optimize) + `cham_anh` (mờ / tối) + dò góc GCN (OpenCV) | Không — JPEG mã hóa lại khác encoder là khác byte, sha256 khác kéo theo id tệp / tên trong kho khác | **Giải mã rồi so điểm ảnh có ngưỡng**: rộng / cao trùng hẳn; sai khác trung bình mỗi kênh ≤ 2 mức và PSNR ≥ 40 dB; nhãn cảnh báo trùng trên bộ ảnh chuẩn (ảnh sát ngưỡng loại ra, kê riêng); góc dò lệch ≤ 0,5 % cạnh. Ảnh bảng so mọi cột trừ sha256 / cỡ tệp / đường kho — các cột đó so qua ảnh giải mã | Trung bình: ảnh sát ngưỡng mờ / tối có thể lật nhãn; hai bản xen kẽ cho cùng ảnh ra hai tệp khác nhau (gửi lại cùng `op` vẫn không thêm trang) |
| `POST /tiep-nhan/{id}/trang/{id}/doc-vung` | RapidOCR vùng mã | Không (số thực) | So **văn bản đọc ra** trên bộ chuẩn (thử nghiệm (c): 998 / 998 dòng) | Cao: `crates/ocr` cần glibc, máy chủ chạy bộ musl — cần nhị phân gnu riêng hoặc đưa sang hàng việc của máy làm việc |
| `POST /dia-ban/{id}/tiep-nhan/chuyen` | Ghép PDF từ ảnh đã nắn / xoay | Không — PDF khác byte (xref, nén, siêu dữ liệu) | **So PDF theo cấu trúc**: số trang, cỡ từng trang, ảnh nhúng từng trang (luồng JPEG nhúng nguyên thì so sha256 luồng, không thì giải mã + ngưỡng như trên); CSDL so mọi cột trừ sha256 / cỡ PDF | Trung bình: Bước 4 đọc lại PDF — cần thêm một lượt OCR so kết quả |
| `GET /ra-soat-dong/{id}/anh`, `…/trang-anh` | pypdfium2 dựng JPEG trang (cạnh `SIDE`, xoay theo JSON hồ sơ); `trang-anh` trả rộng / cao ảnh dựng + văn bản + vị trí ô | Ảnh: không. `trang-anh` (JSON): **có** nếu bản Rust tính đúng cỡ ảnh dựng mà không cần dựng | `trang-anh`: so từng byte (rộng / cao tính từ cỡ trang PDF + phép làm tròn của pdfium); `anh`: giải mã + ngưỡng | `anh`: thấp (chỉ để xem); `trang-anh` cần đọc cỡ trang PDF đúng như pdfium |

Thứ tự đề xuất: tripod / đơn đang mở (PR này) → `trang-anh` → `anh` của rà soát → nhận trang Tiếp nhận + lệnh tripod của hồ sơ (cần bộ ảnh chuẩn có nhãn) → `chuyen` → `doc-vung` (sau khi chốt cách chạy OCR trên máy chủ). Cách so có ngưỡng chỉ dùng trong test so và khi chạy kèm (`so`), không đổi chế độ mặc định: tuyến ghi vẫn Python tới khi người dùng bật.

#### Đẩy xử lý ảnh / PDF / OCR sang máy thợ (người dùng chốt 01/12/2026)

Thay cách "so có ngưỡng rồi chuyển từng tuyến ảnh sang Rust trên máy chủ" ở bảng trên. Người dùng chọn hướng **máy chủ chỉ nhận / lưu byte**: việc nặng hay việc dựng tệp (chuẩn hóa, dò góc, làm rõ thẻ, ghép PDF, OCR) chuyển sang máy thợ (`banin-tho`, dùng lại `crates/anh`, `crates/ocr`), để gỡ hẳn được Python khỏi máy chủ. Hồ sơ dùng được ngay bằng byte gốc; kết quả của máy thợ tới sau chỉ làm ảnh tốt hơn. Không tuyến nào cần có máy thợ bật mới trả lời được.

Năm điểm đã chốt (theo khuyến nghị):
1. **Cảnh báo mờ / tối** tính bằng Rust ngay trên máy chủ (giải mã + phương sai Laplacian, so theo ngưỡng với bản Python), vẫn trả trong câu trả lời gửi trang.
2. **Khoanh vùng đọc mã** (`doc-vung`) chạy `banin-ocr` Rust trên máy chủ (nhị phân đích gnu + onnxruntime aarch64) — ngoại lệ duy nhất còn OCR trên máy chủ; thiếu onnxruntime thì trả 409, người dùng gõ tay.
3. **Không có máy thợ nào bật** thì chỉ cảnh báo: số "việc ảnh chờ" trên thanh việc tồn + ntfy khi chờ quá 4 giờ; hồ sơ dùng ảnh gốc chưa nắn.
4. **Ảnh CCCD / GCN đi qua máy thợ** cho việc ảnh nền, với điều kiện: việc ảnh không gọi LLM (trừ đọc phiếu kê thửa — loại `phieu_ke_thua` của BM-10); ảnh chỉ nằm trong bộ nhớ / thư mục tạm của việc và xóa ngay khi xong; máy thợ bật BitLocker (KT-7); sửa [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 6 trong cùng PR.
5. **In PDF của Nhập đơn**: Rust gọi cùng Chromium với cùng cờ trên máy chủ (`pdf_tu_html` bản Python chỉ là lớp gọi tiến trình), người dùng không thấy khác; ghép PDF bằng `lopdf`, so theo cấu trúc.

Từng tuyến:

| Tuyến | Sau khi chuyển |
|---|---|
| `POST /tiep-nhan/{id}/trang`, lệnh tripod của hồ sơ | Rust trên máy chủ: soi byte (chặn HEIC, quá 60 triệu điểm ảnh — bộ đọc header của `tripod_anh.rs`), bóc EXIF không mã hóa lại (hướng EXIF thành `xoay`), mờ / tối. Việc nền `anh_trang` cho máy thợ: thu cạnh / JPEG q90 khi cần, góc GCN, thẻ GT (gộp `do_gt`), ảnh hiện + ảnh nhỏ; góc tới sau qua SSE |
| `GET …/trang/{id}/anh` | Ảnh hiện máy thợ dựng sẵn; chưa có thì ảnh gốc kèm `goc` / `xoay`, trình duyệt tự nắn (`nan_anh.ts`) và xoay |
| `doc_bia`, `do_gt` (đang chạy trên máy làm việc của máy chủ) | Chuyển sang máy thợ; mã gợi ý từ bìa tới trễ hơn, chỉ có khi máy thợ bật |
| `POST /dia-ban/{id}/tiep-nhan/chuyen` | Chỉ đổi dữ liệu, ghi danh sách trang vào `tham_so` của việc OCR; máy thợ ghép PDF ở đầu việc `ocr` rồi báo `ocr-xong` (Thu hồi, hồ sơ quét, bàn giao Drive phải chấp nhận PDF chưa có) |
| `GET /ra-soat-dong/{id}/trang-anh` / `…/anh` | `trang-anh` Rust trùng byte (tính cỡ từ cỡ trang PDF); `anh` lấy luồng JPEG nhúng của trang, trang không phải một ảnh thì máy thợ dựng sẵn + việc dựng bù |
| Nhập đơn: `nhap-don/pdf`, `phieu-ke-thua/pdf`, `dung-don`, `GET don/in`, `luu-ho-so` | Rust gọi Chromium, `lopdf` ghép (`luu-ho-so` xong 02/12/2026 — `nhap_don_ho_so.rs`, kiểm / đếm trang PDF bằng `lopdf`) |
| `nhap-don/anh` | Cắt thẻ trên trình duyệt (`cat_trang.ts`), QR bằng `anh::qr` Rust trên máy chủ; làm rõ thẻ + OCR chữ in là việc nền `anh_don` của máy thợ |
| `phieu-ke-thua/word` / `…/doc` | Word bằng `crates/docx`; đọc phiếu là việc `doc_phieu` của máy thợ (không có máy thợ chạy → 409 `chua_co_may_tho`) |

Cơ chế: loại việc mới `anh_trang`, `doc_bia`, `anh_ra_soat`, `doc_phieu`, `anh_don` (bỏ khỏi danh sách loại của máy làm việc máy chủ); dùng lại `POST /viec/nhan|gia-han|loi`, `viec_tep` + `GET /tho/tep/{sha256}`, `PUT /dia-ban/{id}/tep/{sha256}`; tuyến báo xong mới chỉ viết bằng Rust `POST /tho/viec/{id}/anh-xong` (một giao dịch, Idempotency-Key, SSE `sua`, điều kiện ghi theo `sha_goc` / `goc` / `xoay` để không đè chỉnh tay). Mọi máy thợ còn hiệu lực nhận việc.

| GĐ | Việc | Công | Xong khi |
|---|---|---|---|
| A | Khung: loại việc, `viec_tep` lúc giao, `anh-xong`, chỗ gắn việc trong `banin-tho`, đếm việc ảnh chờ + ntfy | 3–4 ngày | test hai bản trên máy chủ thử (`test_tho_rust.py`) |
| B | `do_gt` + `doc_bia` sang máy thợ | 3 ngày | 1 tuần chạy song song: góc lệch ≤ 0,5 % cạnh, mã bìa trùng |
| C | Gửi trang + tripod hồ sơ: tuyến Rust + `anh_trang` + ảnh hiện dự phòng trên trình duyệt | 5–7 ngày | bộ ảnh chuẩn có nhãn (nhãn mờ / tối trùng), không còn EXIF GPS trong kho, so nhãn trên lượt thật đạt (dưới bảng) — C1a so nhãn (#971); **C1b mã xong 02/12/2026**: tuyến gửi trang bản Rust (`tuyen_ghi/tiep_nhan_trang.rs`, bóc siêu dữ liệu `anh_goc.rs`, xếp `anh_trang` / `do_gt` / `doc_bia`; test `test_cua_rust_gui_trang.py` — chuỗi GCN so theo cấu trúc, EXIF GPS bị bóc, EXIF xoay → `xoay`); còn C2 (máy thợ làm `anh_trang` thật), C3, C4 |
| D | Chuyển không ghép PDF; máy thợ ghép trong việc `ocr` | 4–5 ngày | so PDF theo cấu trúc trên ≥ 50 hồ sơ thật; Bước 4 ra cùng bảng rà soát |
| E | Rà soát: `trang-anh`, `anh`, dựng bù | 3 ngày | `trang-anh` trùng byte — 01/12/2026 xong hai tuyến (`tuyen/ra_soat_anh.rs`, `tep/ra_soat_anh.rs`, `pdf_trang.rs`; test `test_cua_rust_ra_soat_anh.py`), còn dựng bù `anh_ra_soat` chờ GĐ A |
| F | Nhập đơn: Chromium từ Rust, `lopdf`, QR Rust, `doc_phieu` / `anh_don`, Word phiếu | 7–10 ngày | so cấu trúc PDF / Word; `nhap-don/anh` trên điện thoại thật — 02/12/2026 xong `doc_phieu`: bản Rust của `…/phieu-ke-thua/doc` xếp việc (202, 409 `chua_co_may_tho`; chỉ bật bằng dòng đích danh — `tuyen_ghi::CHI_DICH_DANH`), ảnh ở `<kho>/.viec_tam/`, máy thợ đọc bằng `tho/src/phieu.rs` (RapidOCR Rust + model OCR của máy thợ, PDF bằng pdfium tiến trình con), báo `doc-phieu-xong`; test `test_doc_phieu_rust.py` (ảnh + PDF qua `banin-tho` thật). Bật khi đã cài máy thợ Rust trên máy quản trị |
| G | `doc-vung` bằng `banin-ocr` gnu trên máy chủ | 2–3 ngày | so văn bản trên bộ chuẩn, đo thời gian trên ARM — **mã xong 01/12/2026** (`tuyen_ghi/tiep_nhan_doc_vung.rs`, chế độ đọc vùng của `banin-ocr`, `cai_ocr.sh`; test so trên bìa giả; còn: so trên bìa thật — `rust/so_gd5.py` phần `ma_vung` —, dựng ARM64 + cài trên máy chủ, đo thời gian trên ARM) |

**Điều kiện bật dòng `rust` cho tuyến gửi trang bản Rust (GĐ C, chốt 01/12/2026 — hướng A).** Tuyến ghi chạy so của cửa là bản Python, không chạy kèm bản Rust, mà tuyến Rust mới cố ý khác bản Python (giữ byte gốc, không thu 2.500 px) nên không so trả lời được. Thay vào đó đo nhãn: bật `TRUNG_TAM_ANH_SO` có `nhan` — mỗi trang mới, sau khi đã trả lời, bản Rust tính số đo mờ / tối trên byte gốc cạnh bản Python (`tiep_nhan.so_nhan_nen`, mặc định tắt; lỗi không bao giờ làm hỏng lượt gửi; chỉ ghi số đo, nhãn hai bên, cỡ ảnh, id trang) — `python -m trung_tam.anh_so` đếm. Bật khi đủ cả hai: (1) lượt thật ≥ 20 trang trên ≥ 3 ngày, **không lệch nhãn nào ngoài nhóm sát ngưỡng** (lật nhãn quanh ngưỡng — `net` trong ±25 % của 40, `sang` trong ±10 mức của 110 — kê riêng, người dùng xem rồi chốt); (2) C4 — bộ ảnh chuẩn giả có nhãn — trùng nhãn.

Tiến độ GĐ F — `nhap-don/anh` (02/12/2026): trang Nhập đơn (Chọn file…) và mục *CCCD, ký* của trang Điện thoại cắt thẻ trên trình duyệt (`gui_anh.ts` chế độ GT); cửa Rust `POST …/nhap-don/anh` (`tuyen_ghi/nhap_don_anh.rs`) nhận thẻ đã cắt (JPEG 1012 × 638) kèm tối đa hai vùng mã QR cắt từ ảnh gốc (`cat_trang.ts` `vungQr` — cả bản Python đọc QR trên đó trước thẻ 1012 px, như thứ tự `doc_cccd`), đọc QR bằng `anh::doc_qr`, lời nhắc mờ / lóa / tối (`anh::the::danh_gia_the`), xếp việc `anh_don`; chữ ký chuẩn hóa bằng Rust (điểm ảnh trùng Pillow); máy thợ `banin-tho` nhận mặc định (`crates/tho/src/anh_don.rs`) xoay + làm rõ, đọc chữ in (port `tach_chu` / `tach_mrz`), báo `anh-xong` có `don_id` (`tho_anh_don.rs`: điều kiện ghi theo ảnh gốc / `ket_qua` / cờ `cho`, không đè kết quả QR). Ảnh chưa cắt, PDF, ảnh thô app Bá Nin Quét gửi (`POST /don-mo/{id}/anh`) vẫn cắt bằng OpenCV của Python. Trang hiện câu nhắc khác nhau khi có / chưa có máy thợ đang chạy nhận `anh_don` (`may_tho` của trạng thái phiên). **CHƯA BẬT** trên máy chủ thật (người dùng chốt 02/12/2026): chỉ thêm dòng công tắc `rust POST /api/v1/dia-ban/{id}/nhap-don/anh` sau khi đã đo trên điện thoại thật tỉ lệ đọc được mã QR (thẻ 1012 px + vùng mã QR gốc) không kém bản Python (cũng là điều kiện xong của GĐ F). Cờ cho trang web (người dùng chốt 02/12/2026 "giữ ảnh gốc tới khi bật Rust"): cửa gắn header `X-BaNin-Anh-Don: rust` vào MỌI trả lời khi dòng công tắc làm tuyến này chạy bản Rust (`tuyen_ghi::nap_anh_rust`; bản Python không gắn); trang Nhập đơn / Điện thoại đọc header từ mọi lượt gọi API (`api/anh-don.ts`) — có thì cắt thẻ + gửi vùng mã QR, không thì gửi ảnh chụp gốc như trước PR và bản Python xử lý y như trước (nhánh thẻ cắt sẵn của KhoDon chỉ chạy với ảnh đúng 1012 × 638).

Tổng khoảng 5–7 tuần; B, E, F làm song song được; C cần A; D cần C. Bản Python của mỗi tuyến chỉ tắt (dòng `rust <tuyến>` trong `cua_tuyen.txt`) khi đủ điều kiện KT-1 và thêm 2 tuần liền không việc ảnh nào chờ quá 24 giờ.

### GĐ6 — Máy thợ, gói cài, gỡ Python (2–3 tuần)

Máy thợ, `day_len`, MicroStation, triển khai (`dua_len`, vận hành), đóng gói, tự cập nhật. Gỡ Python khỏi Oracle theo từng nhóm tuyến đủ gate (Walter chốt 28/12/2026: bỏ điều kiện 30 ngày, đủ gate + cover kỹ scenario là rút ngay). Trước PR gỡ mã Python đầu tiên tạo nhánh `python-cuoi` từ commit `main` cuối còn đủ Python và **giữ vĩnh viễn** (người dùng chốt 28/11/2026: "khi convert xong vẫn luôn giữ 1 nhánh python … để khi nào cần lại chạy bằng python") — không xóa, không gộp ngược; PR gỡ Python ghi cách đưa bản Python từ nhánh đó lên lại (`git fetch origin python-cuoi` rồi `dua_len.py --ban origin/python-cuoi` — bản clone mới không có nhánh local tên đó; venv / Alembic theo `requirements.txt`, `constraints.txt` của nhánh). Quy tắc: `.claude/rules/GIT_WORKFLOW_RULES.md` mục 1.

Tiến độ: máy thợ `banin-tho` (`rust/crates/tho`, 24/11/2026) — cùng lệnh, tham số, giao thức với `trung_tam/tho.py`, so hai bản trên cùng kịch bản qua máy chủ thử (`tests/may_chu_trung_tam/test_tho_rust.py`); chưa thay tác vụ Task Scheduler thật (bản Python vẫn chạy). Còn Python trong lượt máy thợ: script của việc (Bước 4, `xuat_ban_do.py` khi chưa bật `banin xuat-ban-do`, đổi tên); phần đọc bảng rà soát / JSON hồ sơ của việc OCR, tóm tắt nhật ký việc lỗi và kiểm 9router dự phòng đã là Rust (`crates/tho/src/phu.rs`, `vong.rs`; `trung_tam/tho_phu.py` gỡ 29/11/2026).

Tiến độ: MicroStation (24/11/2026, mặc định tắt — `BANIN_LENH_RUST=xuat-ban-do`): crate `rust/crates/microstation` (phiên COM qua crate `windows`, `unsafe` chỉ ở hai mô-đun gọi Win32 / COM) — `banin xuat-ban-do` tự đọc .dgn, không còn nhường bản Python khi cần MicroStation; DXF đọc bằng `ban_do::dxf`, INSERT lồng trải đúng cách ezdxf. Cổng: 211 .dgn thật qua MicroStation bằng cả hai bản — 0 nhường, raw 211 / 211 trùng byte, 209 tờ / 55.676 thửa trùng, nhật ký như nhau, 974 → 250 giây, MicroStation tắt sạch. Còn nhường: `--cach com`, `--phien-ms` > 1. [rust/README.md](../rust/README.md) mục *Bản đồ*.

Tiến độ: đã gỡ 8501 (24/11/2026, người dùng chốt) — giao diện cục bộ (`scripts/may_chu_giao_dien.py`, `ui/api/`, `chay_giao_dien.bat` / `.command`), chế độ "Trên máy này" / Nơi làm của giao diện và `dong_goi/` (gói Nuitka); mọi trang chỉ còn làm trên máy chủ trung tâm. Gói một file bằng Rust làm sau.

### Sau GĐ6 — Dọn cấu trúc (chưa tính giờ)

Chốt 23/11/2026: không làm lại theo Clean Architecture đủ bốn lớp (dự án một người, nghiệp vụ hẹp; DTO / mapper khắp nơi thêm mã mà ít lợi), chỉ giữ ý cốt lõi — lõi nghiệp vụ không đọc ghi, đọc ghi sau trait. Làm sau khi gỡ Python, lúc không còn phải trùng từng byte với bản Python:

1. **Gom chỗ viết lặp** mà các lượt kiểm chéo đã ghi ([bao-tri.md](bao-tri.md) mục 7, 23/11/2026) về `crates/loi`: `date.fromisoformat` (4 bản: `buoc_5`, `loi::ui_core::gio`, `don`, `xlsx::ngay`), đọc tiêu đề hai dòng (`banin/bang_tdp`, `buoc_1::doc`), `chu_cot`, `J` (`cau_hinh::json`), lọc ký tự điều khiển (`xlsx::o::sach`, `loi::ma::sach`), `co_ten_chu`, `cau_khai_dia_ban`, kiểu ô / ngày (`buoc_1::gia`, `buoc_2::o`, `xlsx::o::GiaTri`), lớp chuyển `buoc_5` ↔ `buoc_2` (`DanhDauVao` / `KqSo` ↔ `ThamSo` / `KqDanhDau`).
2. **Tách câu SQL của cửa máy chủ ra một crate kho** (repository) dùng chung: hiện mỗi tuyến trong `may_chu/src/tuyen*` tự viết câu đọc ghi bảng, đổi bảng là sửa nhiều chỗ.
3. **Giữ "lõi không đọc ghi" bằng kiểm tự động**: test / CI chặn crate lõi (`loi`, phần tính `buoc_*`, `bao_cao_ngay`) phụ thuộc `sqlx`, `tokio`, `std::fs` hay mạng.

### GĐ7 — Tùy chọn: lõi chung cho app quét (chưa tính giờ)

Dò góc và quy tắc mã / địa chỉ đang viết lặp bằng Python, Kotlin, Swift. Dùng chung qua UniFFI. Trái quy ước "không import qua lại" của `ba-nin-quet/` nên cần người dùng chốt riêng.

**Tổng GĐ0–GĐ6: khoảng 24,5–32,5 tuần** nếu làm lần lượt (22/11/2026, sau bốn thử nghiệm; trước đó 21–29); GĐ3 và GĐ4 có thể chạy chồng một phần.

## 6. Được và mất

| Được | Mất / rủi ro |
|---|---|
| Gói cài một file, không cần Python và Nuitka | Vài tháng tính năng mới ra chậm hơn |
| Kiểm lỗi kiểu dữ liệu lúc biên dịch | Biên dịch lâu hơn, hết "sửa Python rồi F5" |
| Excel lớn, bản đồ, API nhẹ hơn | Phần OCR gần như không nhanh thêm (đã là C++) |
| Nhiều nhân, không vướng khóa GIL | Sai khác ngầm: làm tròn số, ngày, Unicode, thứ tự sắp xếp |

## 7. Điểm dừng

- Hỏng thử nghiệm (a) hoặc (b) ở GĐ0: giữ phần xuất Excel / Word bằng Python làm tiến trình phụ, phần còn lại vẫn chuyển.
- Hỏng (c): giữ OCR Python trên máy thợ, máy chủ vẫn sạch Python trừ phần đọc mã bìa, dò góc.
- GĐ1 không đạt 5 lần, hoặc GĐ2 chậm quá gấp đôi ước lượng: dừng, báo người dùng chọn lại phạm vi.
- Dừng ở bất kỳ cổng nào hệ thống vẫn chạy đủ, vì phần chưa chuyển còn nguyên Python.

## 8. Đã chốt (22/11/2026 — người dùng: "ok tôi đồng ý 3 điều trên. Bắt đầu triển khai các giai đoạn, nếu có thể làm song song thì làm song song, nhiều agent")

1. **Chế độ kho Drive (GTDD): gỡ hẳn** khỏi phần mềm; dữ liệu trên Drive giữ nguyên.
2. **Giao diện cục bộ 8501 và chế độ "Trên máy này": gỡ ở GĐ6**; tới lúc đó vẫn dùng. *(Thực tế gỡ sớm 24/11/2026 cùng kho Drive — mục GĐ6; dòng này giữ nguyên văn chốt 22/11/2026.)*
3. **Đóng băng tính năng** ở phần đang chuyển.

Đợt 1 (song song): ghi sổ nền thẳng CSDL · giảm lượt hỏi danh sách việc · bỏ ô phiên Chạy bước Excel · sắp lại Drive · khung `rust/` + GĐ1 · bốn thử nghiệm. Đợt 2: đổi bộ test, gỡ kho Drive, GĐ2. Chưa cài rust-anything (mới 6 ngày, chạy mã gốc nhiều lần): đợt 1 dùng bộ so riêng của dự án.

## 9. Kết quả tới 22/11/2026

| Cổng | Kết quả |
|---|---|
| GĐ1 phủ Sheet (≥ 5 lần, trùng mọi ô) | **Đạt.** Oracle, danh sách thật 870 thửa quy chủ / 1.942 thửa có hồ sơ: 29,57 → 1,52 giây, 0 ô lệch. PR #627 |
| (a) điền mẫu Excel Bước 5 | **Đạt** bằng sửa thẳng XML: 43 / 500 / 3.000 dòng giả không khác ô nào. [README](../rust/thu-nghiem/mau-excel/README.md) |
| (b) điền mẫu Word | **Đạt** bằng sửa thẳng XML: 33 đơn, 97 thông báo giả trùng C14N. [README](../rust/thu-nghiem/mau-word/README.md) |
| (c) RapidOCR qua `ort` | **Đạt có điều kiện:** 34 trang thật trùng 998/998 dòng (CPU), 994/997 (CUDA); thời gian ngang Python. OCR trên Oracle phải là nhị phân đích gnu riêng. Dò góc / QR cần thử nghiệm riêng trước GĐ5. [README](../rust/thu-nghiem/ocr/README.md) |
| (d) đọc DGN | **Đạt** (24/11/2026): đủ 211 file .dgn qua MicroStation, đọc DXF 211 / 211 trùng từng bit (135 → 2,4 giây), dựng 209 tờ / 55.676 thửa trùng hệt bản Python (236 → 16 giây); thứ tự cạnh cùng góc giữ đúng thứ tự `set` của CPython (`loi::tap`). Phần tính là crate `ban_do` + lệnh `banin xuat-ban-do` (mặc định tắt); phiên MicroStation (COM) thành crate `microstation` ở GĐ6 (mục GĐ6). [README](../rust/README.md) mục *Bản đồ*, [thử nghiệm](../rust/thu-nghiem/dgn/README.md) |

Việc GĐ0 đã lên Oracle (bản 2eea9126): hàng việc theo sự kiện (#623), ghi sổ nền thẳng CSDL (#624), bỏ ô phiên (#626), cây Drive theo luồng (#628). Đợt 2 đang làm: gỡ chế độ kho Drive, bộ test máy chủ chạy qua HTTP, phần đầu GĐ2.
