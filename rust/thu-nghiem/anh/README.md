# Thử nghiệm (e): dò góc giấy, dò thẻ, làm rõ ảnh, đọc QR bằng Rust

Thử nghiệm quyết định cho GĐ5 của [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md), làm 23/11/2026 trên máy quản trị (Ryzen 9 5900HS 8 nhân / 16 luồng, Windows 11; máy đang có các phiên khác dịch mã). Mã để trả lời được / không được, **không phải bản dùng thật**; crate đứng riêng, không thuộc workspace `rust/`.

## Kết luận: **ĐẠT CÓ ĐIỀU KIỆN**

Rust thuần thay được OpenCV, Pillow và zxing-cpp cho phần ảnh của Tiếp nhận và Nhập đơn: viết lại đúng số học của OpenCV 5 thì **cùng điểm ảnh vào cho cùng 4 góc ra** trên 860 ảnh thật (gồm 280 ảnh thật ghép nền giả) và 84 ảnh giả (lệch lớn nhất 0,00017 px, do làm tròn f64), nhanh hơn bản Python 2–5 lần một luồng, nhị phân ARM64 musl tĩnh 1,9 MB dựng được ngay từ Windows. Không cần đường thứ hai (crate `opencv` / `zxing-cpp`).

Ba điều kiện:

1. **Giải nén JPEG phải trùng libjpeg-turbo.** Hai bộ giải nén thuần Rust trên crates.io đều lệch (mục 3): với ảnh GT nhập từ PDF CamScanner, `goc_tu_do` cho góc khác ở 27/250 trang (lệch > 10 px), trong khi đổi cv2 sang Pillow (cùng libjpeg-turbo) không lệch trang nào. Chọn một: viết lại phần giải nén theo libjpeg-turbo (IDCT số nguyên ISLOW, nội suy sắc độ "fancy", bảng YCbCr; ước 3–5 ngày), hoặc crate C `turbojpeg` dựng trên máy `ubuntu-24.04-arm` của CI (Windows không có trình biên dịch C chéo; mất cái lợi "dựng ARM64 từ Windows"). Trang GCN ít nhạy hơn (1/250).
2. **Dò vị trí mã QR khi không giải được mã** yếu hơn zxing-cpp + bộ dò QR của OpenCV: cùng thấy / cùng không 226/259 ảnh thẻ, chiều thẻ (`xoay_the`) khác 4/259. Giải mã được thì ngang nhau (119 / 119, mỗi bên hơn 1 ảnh, nội dung trùng). Cần thêm bước dò ô định vị kiểu OpenCV (đường viền lồng nhau) hoặc chấp nhận và thử trên bộ thẻ chuẩn.
3. **Đo lại trên máy Oracle ARM64.** Nhị phân dựng được nhưng chưa chạy (không có máy ARM, không chạy Docker). `sin`, `cos`, `exp`, `atan2`, `powf` của musl có thể khác bản MSVC ở bit cuối: cần một lượt so như mục 2 trên đúng máy đó.

## 1. Kiểm kê: mã Python đang gọi gì

`kiem_ke.py` đọc cây cú pháp 15 file (`scripts/ocr/*`, `scripts/may_chu/*`, `trung_tam/tiep_nhan.py`, `trung_tam/ho_so.py`, `scripts/doi_ten_gcn.py`, `ui/core/images.py`, `ui/core/nhap_don_form.py`): **50 hàm, 225 chỗ gọi**. OpenCV chỉ nằm ở `cccd.py` và `cat_giay.py` (cộng `imencode` ở `lam_ro.py`, `tiep_nhan.py`); `trung_tam/ho_so.py` không gọi thư viện ảnh nào.

| Nhóm | Hàm (số chỗ gọi) | Bản Rust |
|---|---|---|
| Màu | `cvtColor` BGR2GRAY / LAB / HSV / RGB (18) | Viết lại, trùng 100 % (Lab: bảng gamma và căn bậc ba đúng như OpenCV, giá trị làm tròn qua f32) |
| Làm mờ, lọc | `GaussianBlur` (8), `blur` (3), `Laplacian` (2) | Trùng 100 % (Gauss u8 là nhân 8 bit "dồn sai số" của OpenCV) |
| Đổi cỡ | `resize` AREA / CUBIC / LINEAR / NEAREST (17) | AREA, NEAREST, LINEAR_EXACT trùng 100 %; CUBIC u8 lệch ≤ 1 ở 0,3 % điểm (chỉ dùng phóng ảnh đọc QR); LINEAR f32 lệch ≤ 1,5·10⁻⁶ |
| Hình học | `getPerspectiveTransform` (4), `warpPerspective` (4), `remap` (1), `rotate` (3) | Bậc ba / song tuyến lệch ≤ 1 ở 0,004 % điểm; `remap` lệch ≤ 6·10⁻⁸ |
| Ngưỡng, cạnh | `threshold` Otsu (3), `adaptiveThreshold` MEAN / GAUSSIAN (2), `Canny` (2) | Trùng 100 % |
| Hình thái | `morphologyEx`, `erode`, `dilate`, `getStructuringElement` chữ nhật / elip (17) | Trùng 100 %, kể cả nhân bề rộng chẵn (`_dong_mrz`). Làm trên mặt nạ gói 64 điểm / từ |
| Đường viền | `findContours` EXTERNAL + SIMPLE (3), `contourArea` (16), `arcLength` (3), `approxPolyDP` (3), `isContourConvex` (5), `convexHull` (1), `minAreaRect` / `boxPoints` (4), `boundingRect` (1), `intersectConvexConvex` (2), `connectedComponentsWithStats` (1) | `findContours`, `approxPolyDP`, vùng liền: trùng 100 % kể cả thứ tự điểm (OpenCV 5 đo khoảng cách tới **đoạn** trong `approxPolyDP`, bản cũ đo tới đường thẳng). `minAreaRect` lệch ≤ 3·10⁻⁵, diện tích giao ≤ 0,004 (làm tròn f32) |
| Đoạn thẳng | `createLineSegmentDetector` (1) | Viết lại theo đúng trình tự của OpenCV: 19/20 ảnh trùng hệt số đoạn, thứ tự, tọa độ f32; ảnh còn lại một tọa độ lệch 3·10⁻⁵. OpenCV 5 xếp điểm cùng mức dốc ổn định; bản cũ dùng `std::sort` nên thứ tự tùy thư viện C++ |
| Tách nền | `grabCut` (1) | k-means++ bằng bộ sinh số của OpenCV + `GCGraph` Boykov–Kolmogorov: mặt nạ trùng 100 % |
| QR | `zxingcpp.read_barcodes` (2), `QRCodeDetector` / `QRCodeDetectorAruco` (3) | `rxing` 0.9 (bản Rust của zxing-cpp): mục 2 |
| Vẽ | `rectangle`, `circle`, `fillConvexPoly` (4) | Chưa làm (`_bo_goc`, `tim_giay` đang tắt) |
| Mã hóa | `imdecode` (1), `imencode` (4), Pillow `open` / `save` (25) | Crate `image`: mục 3 |
| Pillow | `exif_transpose` (7), `convert` (21), `thumbnail` (7), `resize` LANCZOS (5), `transform` PERSPECTIVE BICUBIC (1), `rotate` (11) | Trùng 100 %. `thumbnail` thu quá 4 lần thì `reduce` trước (`reducing_gap=2`); `nan.nan` ra đen ngoài ảnh, lặp hàng trước khi hết hàng |

Bảng đầy đủ: `python -X utf8 kiem_ke.py`. Kiểm từng phép trên dữ liệu ngẫu nhiên: `kiem_phep.py` (35 nhóm phép, 20 lượt mỗi nhóm; `cccd.lam_ro_the` cả hàm lệch ≤ 5 ở 0,0005 % điểm).

## 2. So với bản Python

`so_sanh.py` gửi **cùng điểm ảnh** cho hai bên qua ống (không ghi đĩa) và so 4 góc ra; lượt "mỗi bên tự giải nén" gửi cùng byte JPEG. Bên Python là đúng `scripts/may_chu/cat_giay.py`, `cccd.py` đang chạy (OpenCV 5.0.0, Pillow 13, zxing-cpp 3.1.1, numpy 2.5).

- **Ảnh giả** (`sinh_anh.py`, sinh trong bộ nhớ, hạt giống cố định): cuốn GCN mở đôi / bìa đỏ / trang sơ đồ, thẻ CCCD hai mặt có QR và MRZ bịa, trên 8 nền (gỗ tối, gỗ sáng, xám, xanh, be, vải, bàn phím, trắng ngà), nghiêng phối cảnh, xoay 0–360°, bóng đổ, bóng người, lóa đèn, mờ, ám vàng, nhiễu, mất góc; có góc thật để chấm.
- **Ảnh thật** (chỉ đọc `data/`, không chép ra ngoài): 250 trang GCN và 250 trang GT (ảnh JPEG nhúng trong PDF hồ sơ quét, bốc ngẫu nhiên), 80 ảnh CCCD chụp nguyên khung và 179 ảnh thẻ đã cắt của Nhập đơn. Thêm hai bộ **ghép**: 160 thẻ thật và 120 trang GCN thật đặt lên nền giả trong bộ nhớ, để có góc thật.

| Bộ ảnh (số ảnh) | Hàm | Cùng kết luận thấy / không | Lệch góc Python–Rust lớn nhất | Đúng góc thật (≤ 15 px) Python / Rust | ms / ảnh Python / Rust |
|---|---|---:|---:|---:|---:|
| GCN giả (42) | `tim_gcn` | 100 % (23 thấy) | 0,00017 px | 18 / 18 | 449 / 129 |
| Thẻ giả (42) | `tim_the` | 100 % (42 thấy) | 0 px | 33 / 33 | 704 / 215 |
| Trang GCN thật (250) | `tim_gcn` | 100 % (6 thấy) | 5·10⁻¹³ px | — | 1.234 / 285 |
| Trang GT thật (250) | `tim_the` | 100 % (250 thấy) | 0,00014 px | — | 3.235 / 2.156 |
| CCCD chụp của đơn (80) | `tim_the` | 100 % | 0,00006 px | — | 2.229 / 978 |
| Thẻ thật ghép nền giả (160) | `tim_the` | 100 % | 0,00007 px | 129 / 129 | 953 / 372 |
| GCN thật ghép nền giả (120) | `tim_gcn` | 100 % (55 thấy) | 0,00016 px | 34 / 34 | 659 / 144 |

Thời gian ở bảng này đo xen giữa lúc máy bận; số đo riêng ở mục 4. Trang GCN thật hầu hết đã là bản quét kín trang nên cả hai bên đều "không thấy" (đúng ý: không đặt góc).

Ảnh thẻ đã cắt (259 thật):

| | Kết quả |
|---|---|
| `xoay_the` (chiều thẻ) trùng | 255 / 259 — 4 ảnh khác do dò vị trí QR (điều kiện 2) |
| Vị trí QR: cùng thấy / cùng không | 226 / 259; khi cả hai thấy, lệch tâm p90 0,15 % bề rộng |
| Đọc QR CCCD: cả hai / chỉ Python / chỉ Rust / không | 119 / 1 / 1 / 138; nội dung trùng 119 / 119 (so bằng băm, không in) |
| `lam_ro_the`: điểm ảnh lệch | < 0,0001 %, lệch lớn nhất 8 (sai số f32 ở vài điểm) |
| ms / ảnh Python / Rust: làm rõ, chiều, QR | 405 / 48; 50 / 46; 322 / 59 |

Ảnh giả, mỗi bên tự giải nén cùng byte JPEG (`goc_tu_do`): GCN 42/42 cùng kết luận, lệch ≤ 0,2 px; GT 41/42 cùng kết luận (một ảnh chỉ Rust thấy), một ảnh lệch 20 px — cùng nguyên nhân ở mục 3. 42 thẻ giả đã nắn: chiều thẻ 42/42, đọc QR 20/20 (22 mã cố ý làm hỏng cả hai bên đều không đọc được), vị trí QR khi mã hỏng cùng thấy / không 24/42.

## 3. Giải nén / nén JPEG

| | Điểm ảnh khác libjpeg-turbo (cv2) | Lệch lớn nhất | `goc_tu_do` khác (lệch > 10 px) |
|---|---:|---:|---:|
| Pillow (libjpeg-turbo) | 0 | 0 | GT 0 / 250, GCN 0 / 250 |
| `image` 0.25 → `zune-jpeg`, trang GT / GCN | 14,2 % / 8,3 % | 21 / 14 | GT 27 / 250, GCN 1 / 250 |
| `jpeg-decoder` 0.3, trang GT / GCN | 6,2 % / 4,8 % | 5 / 4 | (chưa chạy cả chuỗi) |

`goc_tu_do` của GT nhạy vì `_the_kin_khung` lấy ngưỡng trắng V ≥ 215, S ≤ 40 trên ảnh thu nhỏ: lệch vài đơn vị là hàng lề trắng thành hàng nội dung. Không có góc thật cho các trang này nên chưa nói được bên nào đúng; chỉ biết hai bên khác. Ghi JPEG bằng crate `image` (16 ảnh giả 2.000 × 1.500, so với `cv2.imencode`):

| Chất lượng | Cỡ TB cv2 / Rust | PSNR cv2 / Rust | ms cv2 / Rust |
|---|---:|---:|---:|
| 85 | 386 / 482 KB | 36,51 / 36,91 dB | 7 / 56 |
| 90 | 529 / 719 KB | 36,91 / 37,49 dB | 8 / 62 |
| 92 | 609 / 869 KB | 37,07 / 37,82 dB | 8 / 65 |

Bộ ghi của `image` không có bảng Huffman tối ưu và không SIMD: file to hơn 25–43 %, chậm hơn 7–8 lần. Với ảnh trang lưu trong kho (~3.000 trang / tuần) thì đáng kể; cần bộ ghi khác (crate `jpeg-encoder` có tối ưu Huffman, hay `mozjpeg` / `turbojpeg` có mã C) — chưa thử.

## 4. Thời gian, bộ nhớ, cỡ, ARM64

Ảnh giả 4.000 × 3.000 (cỡ ảnh điện thoại), 24 ảnh mỗi loại, đã ghi JPEG q92; mỗi ô là tổng thời gian chờ chia số ảnh, **gồm giải nén JPEG**, `goc_tu_do` như máy chủ gọi khi nhận trang. Python: ThreadPool như các tuyến FastAPI chạy song song; "cv2 mặc định" là 16 luồng nội bộ của OpenCV. RAM đỉnh đo trong tiến trình riêng, một ảnh mỗi lúc (Rust giữ sẵn ảnh JPEG trong bộ nhớ: 4,6 MB khi rảnh).

| ms / ảnh (RAM đỉnh) | GCN (`tim_gcn`) | GT (`_the_kin_khung` → `tim_the`) |
|---|---:|---:|
| Rust 1 luồng | 220–270 (70 MB) | 1.350–1.570 (99 MB) |
| Rust 4 luồng | 86–116 (≈ 300 MB) | 445 (≈ 560 MB) |
| Rust 8 luồng | 53–72 (≈ 530 MB) | 306–386 (≈ 950 MB) |
| Python, cv2 1 luồng | 512–659 (122 MB) | 1.672–1.974 (192 MB) |
| Python, cv2 16 luồng | 512–568 (126 MB) | 1.622–1.868 (197 MB) |
| Python, 8 việc song song | 331–364 (533 MB) | 532–596 (834 MB) |

Mỗi ô hai số là hai lượt (máy có phiên khác chạy cùng lúc). Một luồng Rust nhanh hơn 2–2,5 lần (GCN) và 1,2–1,4 lần (GT); 8 luồng nhanh hơn 5–6 lần (GCN), 1,6–1,9 lần (GT). GT chậm vì `tim_the` thử hàng nghìn tứ giác ghép từ đoạn thẳng và chạy GrabCut khi khung theo màu chưa chắc; phần này chưa tối ưu gì (cùng thuật toán, cùng thứ tự với Python). Trên trang GT thật (đa số đã cắt sẵn, đi đường `_the_kin_khung`) cả hai chỉ 15–17 ms.

| | Rust | Python |
|---|---:|---:|
| Nhị phân / gói cần cài | 2,0 MB (Windows), 1,9 MB (ARM64 musl, bỏ ký hiệu) | opencv-python 112 MB + numpy 51 MB + Pillow 16 MB + zxing-cpp 2 MB |
| Crate phụ thuộc (không tính crate dựng) | 61, không crate nào có mã C | — |
| `cargo build --release --target aarch64-unknown-linux-musl` từ Windows | Được (rust-lld, 3 ph 40 s với 2 luồng dịch); chưa chạy thử | — |

## 5. Đường thứ hai (gọi thư viện C) — không cần, chỉ nêu

- Crate `opencv` 0.102: cần cài OpenCV C++ và libclang lúc dựng; dựng chéo ARM64 từ Windows thì phải có OpenCV dựng sẵn cho aarch64 cùng trình liên kết chéo. Nhị phân kéo theo thư viện OpenCV (vài chục MB). Giấy phép Apache 2.0.
- Crate `zxing-cpp` 0.5 (bản rc): dựng mã nguồn zxing-cpp bằng CMake + trình biên dịch C++; máy không có `cmake`, nên dừng ở đây, không tải. Giấy phép Apache 2.0.
- Đi đường này mất đúng cái lợi lớn nhất đo được ở mục 4: một nhị phân thuần Rust dựng từ Windows cho mọi máy.

Crate khác đã xem: `purecv` 0.12 (LGPL-3.0, không có đường viền / GrabCut / LSD), `lsdetect` 0.4 (LSD viết theo bài báo, không theo OpenCV: kết quả khác), `rqrr` (port của quirc, không đọc tốt mã dày ~57 ô của CCCD như zxing).

## 6. Rủi ro và ước lượng GĐ5

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Giải nén JPEG lệch libjpeg-turbo (điều kiện 1) | Vừa | Viết lại đúng libjpeg-turbo, hoặc `turbojpeg` dựng trên CI ARM |
| Dò vị trí QR khi mã hỏng | Thấp – vừa | Thêm dò ô định vị kiểu OpenCV; bộ thẻ chuẩn có ảnh lộn ngược |
| Hàm toán học của musl khác MSVC ở bit cuối | Thấp | So lại trên Oracle; các ngưỡng đều có biên rộng, lệch bit cuối hiếm khi lật kết luận |
| OpenCV / Pillow đổi số học khi nâng bản (OpenCV 4 → 5 đã đổi `approxPolyDP`, LSD, `warpPerspective`) | Thấp | Bản Rust là chuẩn mới; Python chỉ còn để đối chiếu trong lúc chuyển |
| `rxing` có thể panic (tác giả ghi rõ ở hàm dò) | Thấp | Đã bọc `catch_unwind` |
| Ghi JPEG to hơn 25–43 %, chậm hơn 7–8 lần (mục 3) | Vừa | Thử `jpeg-encoder` (thuần Rust, Huffman tối ưu) trước khi chọn crate C |

Ước lượng cho phần ảnh của GĐ5 (theo nhịp làm hiện tại): phần lõi (dò góc GCN, dò thẻ, bám mép, bù tỉ lệ, chiều thẻ, làm rõ, nắn, Pillow) **đã viết xong ở đây**, khoảng 4.700 dòng Rust; còn lại đưa vào crate thật, `quet_the` (nắn + lẹm + `_bo_goc` + `danh_gia`), `chuan_chu_ky`, `tim_giay` nếu còn dùng, test đối chiếu Python trong CI: **1–1,5 tuần**. Cộng điều kiện 1 (3–5 ngày) và 2 (2–3 ngày): **khoảng 2–2,5 tuần**, so với "2–3 tuần thuần Rust hoặc 1,5 tuần với crate `opencv`" ở thử nghiệm (c). Tổng GĐ5 còn **khoảng 6–8 tuần** (trước: 6,5–8,5).

## 7. Chạy lại

```bash
export CARGO_TARGET_DIR=/c/Users/<tên>/dev/rust-target/rust-thu-do-goc
cargo test --release --manifest-path rust/thu-nghiem/anh/Cargo.toml          # 9 test số chuẩn, không cần Python
cargo build --release --manifest-path rust/thu-nghiem/anh/Cargo.toml
cd rust/thu-nghiem/anh
EXE=$CARGO_TARGET_DIR/release/thu-nghiem-anh.exe
python -X utf8 kiem_phep.py $EXE                       # từng phép với OpenCV / Pillow, dữ liệu ngẫu nhiên
python -X utf8 so_sanh.py $EXE                         # ảnh giả
python -X utf8 so_sanh.py $EXE --that <thư mục data>   # ảnh thật, chỉ in số tổng hợp
python -X utf8 so_sanh.py $EXE --thoi-gian             # thời gian, RAM
cargo build --release --target aarch64-unknown-linux-musl   # cần: rustup target add aarch64-unknown-linux-musl
```

| File | Nội dung |
|---|---|
| `src/anh.rs` | Ảnh, đổi màu, Gauss, lọc, đổi cỡ, nắn phối cảnh, phân vị |
| `src/mat_na.rs` | Otsu, Canny, hình thái trên mặt nạ gói bit, ngưỡng thích nghi, đường viền, vùng liền |
| `src/da_giac.rs`, `src/hinh.rs` | Diện tích, chu vi, lồi, `approxPolyDP`, giao lồi; bao lồi, `minAreaRect`, ma trận phối cảnh (lấy từ thử nghiệm OCR) |
| `src/lsd.rs`, `src/grabcut.rs` | LSD, GrabCut |
| `src/duong.rs`, `src/the.rs`, `src/giay.rs` | Gom đường, tỉ lệ thật; `tim_the`, `xoay_the`; `tim_gcn`, `goc_tu_do` |
| `src/lam_ro.rs`, `src/qr.rs`, `src/pil.rs` | `lam_ro_the`; đọc / dò QR; Pillow và giải nén |
| `src/phep.rs`, `src/main.rs`, `src/kiem.rs` | Lệnh qua ống; test |
| `ong.py`, `kiem_phep.py`, `so_sanh.py`, `sinh_anh.py`, `kiem_ke.py` | Bên gọi Python |
