# Cài đặt (Windows)

Cài đặt đầy đủ cho một máy chạy bộ công cụ **từ mã nguồn**: Python và thư viện, công cụ ngoài, khóa OCR, những thứ phải tự đặt vào sau khi clone kho mã, kiểm tra môi trường. Máy chỉ dùng app (không có mã nguồn) cài từ gói ZIP: dựng gói ở [dong-goi.md](dong-goi.md), cách cài cho người vận hành ở [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 8 (câu *Cài app lên máy mới thế nào?*). Bản rút gọn ở [README](../README.md); cấu hình `scripts/config.py` ở [kien-truc.md](kien-truc.md) mục 6; đăng nhập Google và client OAuth của kho dữ liệu chung ở [kho-drive.md](kho-drive.md) mục 2 và 4.

Mục lục

1. [Python và thư viện](#1-python-và-thư-viện)
2. [Công cụ ngoài](#2-công-cụ-ngoài)
3. [OCR bằng LLM: 9router và khóa API](#3-ocr-bằng-llm-9router-và-khóa-api)
4. [Sau khi clone kho mã](#4-sau-khi-clone-kho-mã)
5. [Kiểm tra môi trường và chạy test](#5-kiểm-tra-môi-trường-và-chạy-test)

---

## 1. Python và thư viện

```bash
pip install -r requirements.txt -c constraints.txt
```

Luôn chạy với `python -X utf8` (console Windows mặc định cp1252).

**Ghim phiên bản** (12/11/2026): `requirements.txt` chỉ ghi sàn (`>=`), `constraints.txt` ghim bản chính xác của từng gói trong đó và mọi gói chúng kéo theo — đúng các bản đang chạy trên máy chính lúc bộ test xanh. Cài kèm `-c constraints.txt` thì máy cài mới, máy chạy CI ([bao-tri.md](bao-tri.md) mục *Kiểm tự động*) và máy đang chạy dùng cùng một bộ thư viện; bỏ `-c` thì pip lấy bản mới nhất của từng gói (chưa ai thử). Nâng bản một gói: cài bản mới, chạy bộ test, rồi sửa dòng của gói đó (và gói nó kéo theo) trong `constraints.txt` cùng lần sửa. Gói phát hành không dùng file này: `dong_goi/dong_goi.py` ghim theo `pip freeze` của máy dựng ([dong-goi.md](dong-goi.md)).

Hai gói **tùy chọn** `rapidocr`, `onnxruntime` (có trong `requirements.txt`) cho **khung đỏ đúng ô** ở trang Rà soát OCR (08/11/2026, [cac-buoc.md](cac-buoc.md) mục 5): chạy trên CPU, model nằm sẵn trong gói pip (~32 MB), không cần PaddlePaddle hay mạng. Thiếu thì mọi thứ vẫn chạy, trang chỉ có dải ước lượng. Gói **tùy chọn** `zxing-cpp` (10/11/2026) đọc mã QR trên CCCD gắn chip cho trang Nhập đơn đăng ký (họ tên, số CCCD tự điền) — bộ đọc QR của OpenCV thường không đọc được mã dày của thẻ chụp bằng điện thoại; thiếu thì máy đọc chữ in bằng RapidOCR.

**Chạy bằng GPU** (10–11/2026): RapidOCR (tọa độ ô ở Bước 4, đọc mã ở trang Đổi tên theo mã GCN, máy chủ tiếp nhận) chạy được trên card màn hình. Hai cách, chọn **một** (cùng ghi vào thư mục `onnxruntime` — không cài chồng):

- **DirectML** (khuyên dùng, 11/11/2026): gói `onnxruntime-directml` (~25 MB) chạy trên **card bất kỳ có DirectX 12** — NVIDIA, AMD, Intel, cả card tích hợp — không cần CUDA. Gói phát hành (`dong_goi`) đã cài sẵn bản này. Đo trên một trang GCN thật: RTX 3070 Laptop 0,40 s/trang, card tích hợp AMD Radeon của Ryzen 9 5900HS 0,79 s/trang, CPU một luồng 2,6–2,9 s/trang; trang Đổi tên đọc mã 2,1 giây/file mà chỉ chiếm khoảng một nhân CPU (CPU: 10 giây/file một luồng, 5,9 giây/file khi chiếm 7 nhân). Máy có cả card rời lẫn card tích hợp: chọn card mạnh nhất (`toa_do.DML_CAU_HINH`). Trên RTX 3070 Laptop đọc mã còn nhanh hơn bản CUDA (1,95 so với 2,96 giây/file, cùng 10 file).
- **CUDA** (10/11/2026, chỉ NVIDIA): `onnxruntime-gpu[cuda,cudnn]` kèm thư viện CUDA / cuDNN qua pip (~2 GB, không cần CUDA Toolkit) — đo trên RTX 3070 Laptop: CPU mỗi trang giảm từ ~15 giây xuống ~1,2 giây.

Cài khi **không có** Bước 4, trang Đổi tên hay giao diện nào đang chạy (Windows khóa file DLL đang dùng, cài dở thì hỏng gói):

```bash
python -m pip uninstall -y onnxruntime onnxruntime-gpu
python -m pip install onnxruntime-directml
python -X utf8 -c "import onnxruntime as o; print(o.get_available_providers())"
```

Dòng cuối phải có `DmlExecutionProvider` (bản CUDA: cài `"onnxruntime-gpu[cuda,cudnn]"` ở dòng thứ hai, phải thấy `CUDAExecutionProvider`). Không cần sửa cấu hình: `ocr/toa_do.py` tự dùng GPU (`config.RAPIDOCR_GPU = True`; đặt `False` để ép chạy CPU), log Bước 4 ghi `Tọa độ ô: N trang, RapidOCR chạy GPU (DirectML)` / `GPU (CUDA)` (`--toa-do`: `· RapidOCR đang chạy …` ngay sau trang đầu), trang Đổi tên ghi *đọc mã bằng card màn hình* trên dòng cấu hình máy, `/api/suc-khoe` của máy chủ tiếp nhận trả `may_doc`. **Có gói GPU mà vẫn chạy CPU** (gói `onnxruntime-gpu` luôn liệt kê CUDA dù thiếu DLL CUDA / cuDNN; RapidOCR và onnxruntime chỉ cảnh báo ở mức log đã tắt): từ 11/11/2026 `toa_do._kiem_gpu_that` đọc provider của phiên thật ngay sau khi dựng engine (hoặc sau trang đầu) — lùi CPU thì in một lần `⚠ RapidOCR: máy có gói GPU (CUDA) nhưng onnxruntime đang chạy CPU — nạp DLL lỗi: … Để chạy GPU: cài onnxruntime-gpu kèm thư viện CUDA / cuDNN …`, `co_gpu()` trả False (số tiến trình song song về nhánh CPU), trang Đổi tên ghi *có gói GPU (…) nhưng đang đọc bằng CPU*. Bỏ GPU: gỡ bản GPU rồi cài lại `onnxruntime`. Không có GPU thì RapidOCR chạy CPU, dùng tối đa nửa số luồng CPU (`config.RAPIDOCR_LUONG_CPU`, 0 = nửa số luồng) để máy vẫn làm việc khác được.

**Giao diện web** (11/2026, thay Streamlit): `fastapi`, `uvicorn`, `python-multipart` (trong `requirements.txt`) chạy máy chủ giao diện `scripts/may_chu_giao_dien.py` ở 127.0.0.1:8501 — thiếu thì `chay_giao_dien.bat` báo *Chua cai thu vien giao dien…* và dừng. Cùng thư viện chạy **máy chủ tiếp nhận hồ sơ từ điện thoại** ([cac-buoc.md](cac-buoc.md) mục 5c); `segno` vẽ mã QR (09/11/2026); `httpx` chỉ để chạy test API. Trang web (Vue) là bản dựng sẵn `ui/web/dist/` có trong kho mã — chạy không cần Node; thiếu `ui/web/dist/index.html` thì `chay_giao_dien.bat` cũng dừng và nhắc dựng lại. Chỉ khi sửa giao diện (`ui/web/src`) mới cần Node 24 (`ui/web/package.json` khai `devEngines`): `cd ui/web && npm ci && npm run build` ([chuyen-giao-dien/quy-uoc.md](chuyen-giao-dien/quy-uoc.md) mục 2). Máy chủ tiếp nhận cần thêm `cryptography` (cũng trong `requirements.txt`, 12/11/2026) để tự sinh chứng chỉ HTTPS — thiếu thì nó chạy HTTP và chế độ tripod không bật được.

---

## 2. Công cụ ngoài

- **Tesseract** (tùy chọn, đang tắt bằng `config.TESSERACT_ENABLED = False`): `winget install UB-Mannheim.TesseractOCR` → `C:\Program Files\Tesseract-OCR\`. `vie.traineddata` đặt ở `tools/tessdata/` (bản cài không cho ghi vào Program Files; đường dẫn dự án có dấu nên script tự dùng tên ngắn 8.3 qua `TESSDATA_PREFIX`).
- **LibreOffice** → `C:\Program Files\LibreOffice\program\soffice.exe` (tính lại công thức báo cáo, chuyển .xls/.ods).
- **MicroStation V8i** (chỉ để đọc .dgn — trang Quản trị, mục Bộ bản đồ, ở máy quản trị viên chạy mã nguồn; COM `MicroStationDGN.Application` tự đăng ký khi cài). Không có thì vẫn dùng được mọi phần khác; trang Bản đồ xem được tờ đã đọc sẵn.
- **Tường lửa Windows** (chỉ khi dùng điện thoại chụp hồ sơ): chạy `mo_cong_tiep_nhan.ps1` một lần (chuột phải → Run with PowerShell, bấm Yes ở hộp nâng quyền) — mở TCP 8510 chiều vào cho máy cùng mạng nội bộ, hồ sơ mạng Riêng tư / Miền. Wi-Fi đang là *Công cộng* thì đổi sang *Riêng tư*.

---

## 3. OCR bằng LLM: 9router và khóa API

OCR bằng LLM là mặc định:

- Máy chạy **9router** (`http://localhost:20128`, API OpenAI-compatible tại `/v1`).
- Tạo khóa ở dashboard rồi đặt bằng một trong hai cách:
  - (a) tạo file `.secrets/khoa_api.env` trong thư mục dự án với một dòng `NINE_ROUTER_API_KEY=<khóa>` (`scripts/config.py` tự nạp vào `os.environ` khi khởi động nên cả lệnh PowerShell lẫn giao diện đều dùng được);
  - (b) `setx NINE_ROUTER_API_KEY "<khóa>"` rồi mở lại terminal.
  Biến môi trường có sẵn được ưu tiên hơn file.
- Giao diện web không có ô nhập khóa (bỏ 23/10/2026).
- Mọi OCR LLM chỉ đi qua 9router với một mục duy nhất: combo `bat-lin` (GPT, cấu hình combo trong dashboard 9router); hết hạn mức thì Bước 4 không tự chuyển model khác, trang đó ghi "Chưa OCR xong", log in dòng đỏ `✗ HẾT HẠN MỨC 9router` và bảng rà soát ghi rõ hồ sơ/trang để OCR lại với mã phiên mới.
- Không có khóa → Bước 4 không chạy (Tesseract đang tắt). OCR chỉ chạy ở máy có 9router (28/10/2026) — xem [cac-buoc.md](cac-buoc.md) mục 5.
- `.secrets/` đã nằm trong `.gitignore`.

---

## 4. Sau khi clone kho mã

Sau khi clone kho mã (git), những thứ không có trong kho phải tự đặt vào:

1. `tools/tessdata/*.traineddata` — chỉ khi bật lại Tesseract.
2. `.secrets/khoa_api.env` hoặc biến `NINE_ROUTER_API_KEY` như trên.
3. Địa bàn: mở giao diện, vào trang Quản trị (mục Quản trị ở thanh bên), thêm tỉnh ở mục Tỉnh / thành phố rồi tạo xã bằng nút Thêm xã / phường ở mục Xã / phường — hoặc chọn địa bàn đã có ở ô Địa bàn làm việc đầu trang (sinh `data/<tỉnh>/<phường>/dau_vao/` và `data/cau_hinh.json`), rồi đặt file đầu vào vào `dau_vao/`.
4. Chỉ khi dùng kho dữ liệu chung: `.secrets/google_client.json` (client OAuth loại Desktop app của tài khoản kho) và đăng nhập Gmail của mình bằng `kho_dang_nhap.py` — xem [kho-drive.md](kho-drive.md) mục 2 và 3.

---

## 5. Kiểm tra môi trường và chạy test

Kiểm tra môi trường (không tham số: kiểm cả hai luồng; kiểm riêng từng luồng với `--luong`, xem [cac-buoc.md](cac-buoc.md) mục 1) và chạy test (chỉ dữ liệu giả):

```bash
python -X utf8 scripts/0_kiem_tra.py
```

```bash
python -X utf8 -m pytest tests -q
```

Số test hiện tại ghi ở [README](../README.md); quy ước chạy test và `graphify update .` sau khi sửa code ở [bao-tri.md](bao-tri.md).
