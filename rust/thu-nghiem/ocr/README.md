# Thử nghiệm (c): RapidOCR bằng Rust qua `ort`

Kế hoạch: [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md), GĐ0. Đo ngày 22/11/2026 trên máy quản trị (Ryzen 9 5900HS, RTX 3070 Laptop 8 GB, Windows 11). Đây là mã thử, không phải bản dùng thật.

## Kết luận: **ĐẠT CÓ ĐIỀU KIỆN**

Đạt phần được hỏi: RapidOCR viết bằng Rust thuần cho **cùng hộp, cùng chữ, cùng mã GCN** với bản Python, chạy được CPU, CUDA và DirectML, không chậm hơn.

Bốn điều kiện trước khi làm bản dùng thật:

1. **Viết lại đúng số học của OpenCV / Pillow**, không dùng hàm sẵn của `image` / `imageproc` (mục 3: dùng hàm sẵn chỉ còn 69 % dòng trùng). Phần này đã viết xong ở đây (`anh.rs` + `hinh.rs`, khoảng 720 dòng), thuần Rust.
2. **Giải nén JPEG bằng libjpeg-turbo** (crate có C), hoặc chấp nhận lệch 3 % dòng: `zune-jpeg` ra điểm ảnh hơi khác. Trang dựng từ PDF (pdfium) không bị.
3. **Tự nạp đủ DLL cuDNN và khóa phiên bản `ort` + onnxruntime đi cùng nhau** (mục 5).
4. **Đo lại trên máy Oracle ARM64**: ở đây mới `cargo check` được, chưa liên kết, chưa chạy; và đích musl tĩnh của `rust/` không dùng được cho OCR (mục 5).

Chưa thuộc thử nghiệm này: dò góc, làm rõ, QR thẻ (khoảng 35 hàm OpenCV khác, mục 6).

## 1. Cách so

`so_sanh.py` gửi cùng điểm ảnh cho hai bên qua ống, không ghi chữ ra đĩa. Bên Python là đúng engine của `scripts/ocr/toa_do.py` (RapidOCR 3.10, PP-OCRv6 det small + cls + rec small, onnxruntime-gpu 1.31.1, OpenCV 5.0.0.93, Pillow 13). Bên Rust nạp **chính `onnxruntime.dll` và file mô hình của gói Python** (`load-dynamic`, không tải onnxruntime mới).

- Ảnh giả: 17 ảnh ở `anh/` (bìa, mặt trong, thẻ, MRZ, bảng số, nhiều cỡ chữ, nghiêng, ngược 180°, xoay 90°, phối cảnh, nhiễu, ảnh dẹt, ảnh tí hon, trang trắng).
- Ảnh thật: 34 trang PDF bốc ngẫu nhiên (GCN, giấy tờ, đơn), chỉ đọc tại chỗ, xen kẽ dựng cạnh 1.400 và 2.800 px.

## 2. Kết quả so với Python cùng máy đọc

| | CPU, ảnh giả | CPU, ảnh thật | CUDA, ảnh giả | CUDA, ảnh thật | DirectML, ảnh giả (so Python CPU) |
|---|---:|---:|---:|---:|---:|
| Số hộp Python / Rust | 251 / 251 | 998 / 998 | 251 / 251 | 997 / 997 | 251 / 251 |
| Trùng hệt 4 góc | 100 % | 100 % | 100 % | 100 % | 100 % |
| Dòng chữ trùng hệt | 100 % | **100 %** | 100 % | **99,70 %** (994) | 100 % |
| Khoảng cách sửa TB (ký tự / dòng) | 0 | 0 | 0 | 0,003 | 0 |
| Điểm lệch TB / lớn nhất | 0,000003 / 0,0001 | 0,00003 / 0,010 | 0,00002 / 0,0008 | 0,0001 / 0,022 | 0,000003 / 0,0001 |
| Trang trùng hệt cả chữ và thứ tự | 17/17 | 34/34 | 17/17 | 31/34 | 17/17 |
| Loại trang (bìa / trong / khác) trùng | 17/17 | 34/34 | 17/17 | 34/34 | 17/17 |
| Tập mã GCN mỗi trang trùng (số trang có mã) | 17/17 (5) | 34/34 (5) | 17/17 (5) | 34/34 (5) | 17/17 (5) |

**Mốc so:** chính bản Python, CPU so với CUDA trên 34 trang thật, chỉ trùng 98,5 % dòng (982/997), thiếu 1 hộp, 6 hộp lệch 1 px, 24 ký tự khác. Ba dòng (mỗi dòng 1 ký tự) Rust lệch trên CUDA nhỏ hơn mức dao động đó 5 lần về số dòng.

**Cả đường đọc mã của trang Đổi tên** (`_doc_trang`: nhận loại trang, rồi bỏ phiếu 5–7 biến thể), 30 file GCN thật, CPU, chỉ thay `toa_do.row_frames` bằng Rust: 59/59 trang trùng loại và số từ khóa; 18 bìa, 17 có mã, 10 chắc; **18/18 trùng mã, cần kiểm, lý do, ứng viên và khung mã**. Tổng 199 giây (Python) và 187 giây (Rust).

### Thời gian, bộ nhớ

ms / trang, lượt 2 (đã làm nóng), hai vòng xen kẽ. Máy đang có phiên khác dịch mã và card bị hạ xung vì nhiệt, nên số dao động ± 30 %; chỉ nên kết luận "không chậm hơn".

| | Rust | Python |
|---|---:|---:|
| CPU 8 luồng, ảnh giả | 655, 656 | 721, 714 |
| CPU 8 luồng, ảnh thật | 970, 961 | 986, 1.107 |
| CUDA, ảnh thật | 666, 603 | 660, 908 |
| DirectML, ảnh giả | 253 | chưa đo (gói Python đang cài không có DirectML) |
| Nạp mô hình CPU / CUDA (+ DLL) | 0,3 s / 0,4–0,6 s (+ 0,1–0,2 s) | gộp trong dòng dưới |
| Từ lúc bắt đầu tới hết trang đầu, CPU / CUDA | 1,5–2,0 s / 2,0–2,4 s | 2,7–2,9 s / 2,9–3,1 s |
| RAM đỉnh, CPU / CUDA | 363–533 MB / 1.305 MB | 730–765 MB / 1.752 MB |
| Bộ nhớ card CUDA / DirectML | 1.215 MB / 1.151 MB | 1.215–1.219 MB / — |

Từng bước trên CUDA (ms / trang): phát hiện 52–60, xoay dòng 145–157, nhận chữ 333–371; phần viết bằng Rust (thu nhỏ, hộp, cắt, giải mã) cộng lại khoảng 45. Gần như toàn bộ thời gian nằm trong onnxruntime, nên **chuyển sang Rust không làm OCR nhanh hơn đáng kể**, đúng như kế hoạch đã ghi.

Thấy thêm, đúng cho cả hai bản, ngoài phạm vi:
- Bước xoay dòng (`cls`) trên CUDA chậm gấp 5 lần trên CPU (145 so với 28 ms / trang): mẻ nhỏ. Chạy riêng `cls` bằng CPU có thể bớt khoảng 20 % thời gian.
- CUDA chậm hơn DirectML 2 lần trở lên trên cùng card (khoảng 600 so với 253 ms): mỗi trang một cỡ, mỗi mẻ một bề rộng. Khả năng là cuDNN dựng lại đồ thị Conv mỗi cỡ mới (chưa kiểm). Có thể nên dùng DirectML cả trên máy có NVIDIA; chưa đo trên ảnh thật.

## 3. Lệch do đâu

Mỗi dòng thay một phép bằng hàm sẵn (`--doi`), 34 trang thật, CPU:

| Phép thay | Dòng trùng hệt | Ký tự khác | Trang nhận sai loại |
|---|---:|---:|---:|
| Không thay (bản viết lại) | 100 % | 0 | 0 |
| `cv2.resize` → `image::imageops::resize` Triangle | 91,3 % | 149 | 0 |
| `warpPerspective` bậc ba → `imageproc` Bicubic | 91,0 % | 122 | 0 |
| `minAreaRect` → `imageproc::geometry::min_area_rect` (làm tròn nguyên) | 69,3 % | 1.283 | 3 |
| Cả ba | 69,1 % | 1.274 | 2 |
| Bỏ bước xoay dòng | 85,4 % | 2.491 | 5 |

Kiểm từng phép trên dữ liệu ngẫu nhiên (`kiem_phep.py`):

| Phép | Trùng | Ghi chú |
|---|---:|---|
| `Image.thumbnail` (cỡ + điểm ảnh) | 100 % | Pillow 13: ảnh cao hơn 2 lần rộng thì lọc chiều dọc trước |
| `cv2.resize` song tuyến u8 | 100 % | Hệ số 11 bit; mép ngang bỏ phần lẻ, mép dọc giữ; đúng ½ thì OpenCV đổi sang lấy trung bình |
| `cv2.dilate`, `findContours` (kể cả thứ tự) | 100 % | `imageproc::find_contours` đảo ngược = `RETR_LIST` |
| `cv2.minAreaRect` | 100 % | Phải giữ cả sai số f32 và điểm bắt đầu của bao lồi: `pyclipper` cắt phần lẻ nên lệch 0,00001 thành lệch 1 px |
| Nới hộp `pyclipper` | hộp cuối lệch ≤ 0,0001 px | Chỉ cần bước dịch cạnh; không cần phép hợp đa giác |
| `fillPoly` + trung bình | 100 % | |
| Cả chuỗi sau phát hiện | 467/467 hộp, đúng thứ tự | |
| `warpPerspective` bậc ba | 99,986 %, lệch ≤ 1 | OpenCV 5 tính tọa độ lẻ bằng f32 (OpenCV 4 làm tròn 1/32 px). Chưa dò ra đúng thứ tự phép tính SIMD; đây là nguồn của 3 dòng lệch trên CUDA |
| Giải nén JPEG (`zune-jpeg`) | 97,97 % (4:2:0), 99,73 % (4:4:4); lệch ≤ 4 | Làm 8/251 dòng ảnh giả đổi chữ; mã GCN vẫn trùng |

Một ca nhạy: điểm xoay dòng 0,9008 so với ngưỡng 0,9, một điểm ảnh lệch 1 đơn vị là lật dòng. Ca này có sẵn ở bản Python, đổi CPU / card hay đổi bản OpenCV cũng lật.

## 4. `ort` 2.0.0-rc.15

- Chạy được với onnxruntime 1.31.1 đang cài, không cần bản mới. rc.15 viết cho đúng ONNX Runtime 1.31.
- API đổi giữa các bản rc (rc.15 bắt buộc truyền `Environment` vào `Session::builder`). Ghim `=2.0.0-rc.15`, mỗi lần nâng onnxruntime phải đọc lại.
- Tắt `default-features`: mặc định có `download-binaries` (tải onnxruntime lúc biên dịch).
- **Bẫy DLL:** không đặt `ORT_DYLIB_PATH` thì `LoadLibrary` có thể vớ `C:\Windows\System32\onnxruntime.dll` **1.17** của Windows; không bật tính năng `api-*` thì `ort` nhận luôn (tối thiểu 1.17), tới lúc nạp mô hình mới báo `Unsupported model IR version: 10`. Bản dùng thật: bật `api-31` và gọi `ort::init_from(<đường dẫn tuyệt đối>)`; cách này trả lỗi, còn nạp ngầm sai đường dẫn thì **panic**.
- Đặt `error_on_failure()` cho CUDA / DirectML: thiếu DLL là báo lỗi ngay, không lặng lẽ lùi CPU như `toa_do._check_real_gpu` đang phải dò.

## 5. CUDA, DirectML, Linux ARM64

- **CUDA:** chạy được với DLL của gói pip `nvidia-*`. `ort::ep::cuda::preload_dylibs` **thiếu `cudnn_engines_tensor_ir64_9.dll`** (cuDNN 9.28; `onnxruntime.preload_dlls` của Python có). Thiếu thì phiên vẫn dựng được rồi hỏng ở Conv đầu tiên (`CUDNN_STATUS_SUBLIBRARY_LOADING_FAILED`). Đã nạp thêm trong `main.rs`. Mỗi lần nâng cuDNN phải so lại danh sách.
- **DirectML:** máy không có gói `onnxruntime-directml`, nên thử bằng `onnxruntime.dll` 1.24 có DirectML cài sẵn theo Office (chỉ để lấy bằng chứng, không dùng cho sản phẩm). Chạy được, trùng 100 %, chọn được card mạnh nhất qua `performance_preference` + `device_filter`, không cần vá như `_va_dml_rapidocr`. Phải thử lại với đúng bản sẽ kèm gói.
- **Linux ARM64:** `cargo check --target aarch64-unknown-linux-gnu` sạch; không phụ thuộc thư viện C nào (load-dynamic). Chưa liên kết (máy không có trình liên kết chéo, Docker đang tắt), chưa chạy. Trên Oracle cần `libonnxruntime.so` 1.31 aarch64: lấy bản phát hành chính thức, hoặc bản tĩnh của pyke (`ort-sys` có liệt kê `aarch64-unknown-linux-gnu`). Chưa kiểm wheel pip ARM có kèm `.so` dùng chung hay không. Kết quả chữ trên ARM có thể khác x86 chút ít như khác biệt CPU / CUDA ở trên.
- **Vướng với cách dựng máy chủ hiện tại:** `rust/` dựng `aarch64-unknown-linux-musl` **tĩnh** bằng rust-lld. Chương trình musl tĩnh không `dlopen` được `libonnxruntime.so` (glibc). Phần OCR trên Oracle phải là nhị phân riêng đích `aarch64-unknown-linux-gnu` (dựng trên máy ARM hay có trình liên kết chéo), hoặc máy chủ musl gọi nó như tiến trình phụ. Nên chốt trước GĐ4 vì quyết định cách dựng cửa Rust.
- **OpenCV:** không cần cho RapidOCR. Crate `opencv` (gọi C++) sẽ phải dựng / kèm OpenCV cho cả Windows và ARM64, và trùng bản với Python lúc chuyển tiếp.

## 6. Rủi ro và ước lượng GĐ5

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| `ort` chưa ổn định, danh sách DLL lệch theo bản cuDNN | Vừa | Ghim bản, test nạp GPU trong CI máy Windows, `error_on_failure` |
| Dò góc / làm rõ / QR (`cccd.py`, `cat_giay.py`, `nan.py`, `lam_ro.py`: 1.963 dòng, khoảng 35 hàm OpenCV, có `grabCut`, `createLineSegmentDetector`, `QRCodeDetectorAruco`, `adaptiveThreshold`, `connectedComponentsWithStats`) | **Cao**, không phải RapidOCR | Quyết sớm: crate `opencv` hay viết lại; nên thử nghiệm riêng trước GĐ5. QR đã có `zxing-cpp` |
| JPEG điện thoại giải nén khác | Thấp – vừa | Crate libjpeg-turbo; kiểm trên bộ chuẩn |
| Ngưỡng nhạy (0,5 / 0,9) lật theo CPU, card | Thấp, có sẵn | So tỷ lệ đúng trên bộ chuẩn như cổng GĐ5, không đòi trùng từng dòng |
| Máy Oracle 10 giây / bìa có chậm hơn không | Chưa biết | Đo trên ARM64 |

Ước lượng (chưa đo, theo nhịp làm hiện tại): bộ máy RapidOCR dùng thật (chọn CPU / CUDA / DirectML, lùi CPU, số luồng, số tiến trình theo card, đóng gói DLL) 1 tuần; `toa_do` (khớp ô, hộp LLM) 1 tuần; `goi_y_ma` + `doi_ten_gcn` 1–1,5 tuần (nhật ký Excel theo GĐ3); dò góc, cắt giấy, nắn, làm rõ 2–3 tuần thuần Rust, hoặc khoảng 1,5 tuần với crate `opencv` cộng công dựng cho ARM64; QR, chữ ký 0,5 tuần; Bước 4 chạy nhiều tiến trình + LLM 1–1,5 tuần. **Tổng 6,5–8,5 tuần**, cao hơn 4–6 tuần trong kế hoạch; phần lệch nằm ở dò góc, không ở RapidOCR.

Không nên đặt mục tiêu "GĐ5 làm OCR nhanh hơn". Lợi thật: bớt 25–50 % RAM mỗi tiến trình, khởi động nhanh hơn khoảng 1 giây, gói cài không cần Python, opencv-python, numpy (chương trình thử 1,2 MB, chưa kể onnxruntime và 32 MB mô hình).

## 7. Chạy lại

```bash
export CARGO_TARGET_DIR=/c/Users/<tên>/dev/rust-target/rust-thu-ocr
cargo build --release --manifest-path rust/thu-nghiem/ocr/Cargo.toml
cargo test --manifest-path rust/thu-nghiem/ocr/Cargo.toml            # 8 test số chuẩn, không cần onnxruntime
EXE=$CARGO_TARGET_DIR/release/thu-nghiem-ocr.exe
python -X utf8 rust/thu-nghiem/ocr/kiem_phep.py $EXE                 # từng phép, dữ liệu ngẫu nhiên
python -X utf8 rust/thu-nghiem/ocr/so_sanh.py $EXE --may cpu         # ảnh giả; --may cuda, --xen-ke, --doi resize,cat,hop,cls
python -X utf8 rust/thu-nghiem/ocr/so_sanh.py $EXE --may cuda --that <thư mục data> --so-trang 36
python -X utf8 rust/thu-nghiem/ocr/so_sanh.py $EXE --doc-ma --that <thư mục data> --so-trang 30
```

`sinh_anh.py` sinh lại `anh/` (chữ bịa, phông của Windows).

| File | Nội dung |
|---|---|
| `src/anh.rs` | Thu nhỏ Pillow, `cv2.resize`, `warpPerspective` |
| `src/hinh.rs` | Giãn, bao lồi, `minAreaRect`, `fillPoly`, nới hộp, ma trận phối cảnh |
| `src/ocr.rs` | Phiên onnxruntime, phát hiện, xoay, nhận chữ, CTC |
| `src/main.rs` | Nhận lệnh qua ống |
| `src/kiem.rs` | Test số chuẩn |
