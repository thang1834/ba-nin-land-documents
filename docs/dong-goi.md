# Đóng gói phát cho máy khác (không kèm mã nguồn)

`dong_goi/dong_goi.py` dựng một file ZIP để cài app lên máy khác mà **người dùng không có mã nguồn**:
- mã trong `scripts/` và `ui/` (máy chủ giao diện `ui/api`, lõi `ui/core`) được biên dịch bằng **Nuitka** thành `.pyd` (mã máy); giao diện trình duyệt là bản dựng sẵn `ui/web/dist` (HTML / JS / CSS đã thu gọn, không source map, không kèm nguồn `.vue` / `.ts`);
- gói kèm Python 3.13 và đúng phiên bản thư viện của máy dựng.

Máy nhận chỉ cần cài LibreOffice: giải nén vào `C:\`, bấm `C:\BaNin\chay_giao_dien.bat`. Giao diện vẫn là tab trình duyệt `127.0.0.1:8501`, chỉ máy đó vào được. Hướng dẫn cài cho người vận hành nằm ở câu *Cài app lên máy mới thế nào?* ([HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 8); mỗi gói có sẵn `HUONG_DAN_SU_DUNG.md` ở thư mục gốc — hướng dẫn cài đặt và sử dụng riêng của bản đó (mục 1; trước 11/11/2026 gửi kèm tài liệu Claude Docs *Hướng dẫn cài đặt và sử dụng — Bá Nin Land Documents* xuất PDF).

Gói là **bản phát hành cho người dùng**, từ 16/11/2026 **đầy đủ mọi trang, chỉ không kèm OCR** (người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần admin" — mục 7c): Bước 4 và Đổi tên theo mã GCN chạy ở máy chủ trung tâm (máy thợ); **phần quản trị có trong gói nhưng chỉ hiện và chỉ dùng được với Gmail đăng nhập app Bá Nin là quản trị viên** máy chủ trung tâm (mục 1). Gói làm trên `data\` của máy nhận (chế độ kho Drive và `--che-do` gỡ 22/11/2026 — mục 1). Máy chỉ để rà soát OCR dùng bản riêng chỉ có trang Rà soát OCR, đọc dữ liệu trên máy (mục 7); máy Mac dùng bản đó dựng trên Mac (mục 8). Bản `--khong-ocr` (11/11/2026) đã bỏ — gói mặc định thay nó.

Mục lục

1. [Gói gồm gì](#1-gói-gồm-gì)
2. [Máy dựng cần gì](#2-máy-dựng-cần-gì)
3. [Dựng gói](#3-dựng-gói)
4. [Bên trong: vì sao làm vậy](#4-bên-trong-vì-sao-làm-vậy)
5. [Mức bảo vệ](#5-mức-bảo-vệ)
6. [Lỗi khi dựng](#6-lỗi-khi-dựng)
7. [Bản chỉ Rà soát OCR](#7-bản-chỉ-rà-soát-ocr) — 7b. Bản chỉ Đổi tên theo mã GCN — 7c. [Gói mặc định không kèm OCR](#7c-gói-mặc-định-không-kèm-ocr) — 7d. Cấu hình địa bàn kèm gói — 7e. [Nhị phân Rust kèm gói](#7e-nhị-phân-rust-kèm-gói)
8. [Bản macOS (chỉ Rà soát OCR)](#8-bản-macos-chỉ-rà-soát-ocr)

---

## 1. Gói gồm gì

File `dist/BaNin_<yyyymmdd>_<commit>.zip`, bên trong là thư mục `BaNin/`:

| Có trong gói | Không có |
|---|---|
| `python/`: Python 3.13 của máy dựng (bỏ `site-packages`, `test`; có `tcl/` cho tkinter — hộp *Chọn thư mục*), thư viện của `requirements.txt` trừ pytest, ghim đúng bản `pip freeze` | Mã nguồn `.py` (chỉ còn file vỏ vài dòng, xem mục 4) |
| `scripts/`, `ui/`: `.pyd` đã biên dịch và file vỏ; `ui/web/dist/` (bản dựng giao diện Vue) | `tests/`, `docs/`, `README.md`, `dong_goi/`, `graphify-out/`; nguồn giao diện `ui/web/src`, `package.json`… (`dong_goi.WEB_DIST`) |
| `chay_giao_dien.bat` | |
| | `xuat_ban_do_ngam.bat` (đọc bản đồ ngầm bằng lệnh dòng lệnh; 13/11/2026 bỏ khỏi `dong_goi.CHEP`. Module `scripts/xuat_ban_do_ngam.py` vẫn vào gói như mọi script: mục Bộ bản đồ đọc .dgn qua nó) |
| | Router mục **Đóng gói** `ui/api/routers/quan_tri_dong_goi.py` (`dong_goi.QUAN_TRI` — cần mã nguồn + Nuitka; máy chủ của gói không gắn, `ui/api/trang.MODULE_CHI_MA_NGUON`). Từ 16/11/2026 phần quản trị khác (router `quan_tri_dia_ban.py`, `quan_tri_ban_do.py`, `ui/core/quan_tri_dia_ban.py`) và trang Vue Quản trị **vào gói** — chặn theo đăng nhập (mục 1) |
| `cau_hinh_dia_ban/<tỉnh>/<xã>/dia_ban.json`, `thon.json`: cấu hình địa bàn kèm gói (`--dia-ban`, mục 7d) | |
| | `docs/HUONG_DAN_SU_DUNG.md` (có phần quản trị và lệnh dòng lệnh; người dùng đọc trang Hỏi đáp và `HUONG_DAN_SU_DUNG.md` của gói) |
| `data/templates/` (mẫu Word, mẫu Bước 5 bản trắng, bảng tra, `may_chu/` trang điện thoại chụp hồ sơ) | Dữ liệu địa bàn, `data/chuan/`, `tools/tessdata` |
| | `.secrets/` (token Gmail `*.dpapi`, `google_client.json` — kèm gói đến 22/11/2026, `khoa_api.env`) |
| `python/DAU_GOI.txt` (16/11/2026): dấu của bộ Python + thư viện (`trung_tam/goi_ma.py`) — app Bá Nin cập nhật thư mục khỏi tải lại `python/` khi thư viện không đổi ([app-windows.md](app-windows.md) mục 5e) | |
| `bin/` (24/11/2026, gói Windows): nhị phân Rust `banin.exe`, `banin-tho.exe`, `banin-tho-nen.exe`, `banin-phu-phan-loai.exe`, `banin-ocr.exe` (crate nào dựng được) + bản kê sha256 `bin/SHA256.txt`. Công tắc tắt sẵn: máy nhận vẫn chạy bản Python (mục 7e) | Mã nguồn `rust/` |
| `PHIEN_BAN.txt`: dòng `Mã nguồn: <commit> <ngày commit>` (thanh bên hiện dòng này, vì máy cài từ gói không có git), ngày dựng, bản Python và Nuitka | |
| `HUONG_DAN_SU_DUNG.md`: hướng dẫn cho người nhận gói — cài đặt, card màn hình (GPU), cách dùng, lỗi hay gặp, cài bản mới; không lệnh dòng lệnh. Mỗi bản một file, chép từ `dong_goi/huong_dan/<thư mục gốc>.md` (`BaNin.md`, `BaNin_RaSoat.md`, `BaNin_DoiTen.md` — `dong_goi.huong_dan_goi`; 11/11/2026). Sửa giao diện mà đổi nhãn nút / ô được nhắc thì sửa luôn file này (`tests/test_dong_goi.py::test_huong_dan_goi_khop_giao_dien`) | |

**Thư viện OCR** (16/11/2026): gói mặc định **không cài** `rapidocr` và `onnxruntime` (`dong_goi.THU_VIEN_OCR`, `thu_vien_goi(…, kem_ocr=False)`) — gói nhẹ hơn khoảng 280 MB giải nén; vẫn cài `opencv-python-headless` (trước đó đi theo `rapidocr`) để trang Nhập đơn cắt / nắn ảnh thẻ CCCD, và `zxing-cpp` đọc QR thẻ. Thiếu RapidOCR thì khung đỏ tọa độ ô ở trang Rà soát chỉ là dải ước lượng (`toa_do.co_rapidocr()`). Bước kiểm dừng nếu Python của gói còn `rapidocr` / `onnxruntime` hay thiếu `cv2`. Hai bản một trang (`--chi-ra-soat`, `--chi-doi-ten`) vẫn kèm như trước: gói Windows dùng `onnxruntime-directml` thay `onnxruntime` của `requirements.txt` (11/11/2026, `kem_python`; bỏ ghim `onnxruntime*` của máy dựng) — RapidOCR của máy nhận đọc bằng card màn hình bất kỳ có DirectX 12, không có card thì chạy CPU; bước kiểm dừng nếu onnxruntime của bản đó không có `DmlExecutionProvider`; bộ model mặc định (PP-OCRv6, ~32 MB) nằm sẵn trong wheel `rapidocr`. Bản CUDA (`onnxruntime-gpu`, ~2 GB) không đóng vào gói nào.

**Máy chủ giao diện** (11/2026, sau khi bỏ Streamlit): `fastapi`, `uvicorn`, `python-multipart`, `segno` khai trong `requirements.txt` nên vào `python/` của gói (thuần Python; `httpx` chỉ để kiểm thử, bước 5 vẫn cài vì nằm trong file). Gói không cần Node: `ui/web/dist` đã dựng sẵn và nằm trong git (từ 12/11/2026 workflow `dung-dist.yml` dựng + commit sau mỗi lần gộp; trước đó phiên điều phối làm tay). Gói `scripts/may_chu/` (mô-đun dùng chung của trang Nhập đơn và máy chủ trung tâm) biên dịch như gói khác. `chay_giao_dien.bat` của gói chạy máy chủ bằng `python\python.exe`. Máy chủ tiếp nhận LAN 8510 (`scripts/may_chu_tiep_nhan.py`, trang điện thoại `data/templates/may_chu/`, `mo_cong_tiep_nhan.ps1`) đã bỏ 16/11/2026 nên gói không còn kèm.

Gói không đăng nhập Google; dữ liệu địa bàn (Excel đầu vào, `ban_do/`, hồ sơ quét) quản trị chép vào `data\` của máy nhận. Máy OCR được quản trị đặt thêm `.secrets\khoa_api.env` và cài 9router. Gói dùng chung cho mọi máy người dùng; máy quản trị chạy từ mã nguồn.

`PHIEN_BAN.txt` ở gốc là dấu của bản phát hành: `config.BAN_PHAT_HANH` bật khi có file này, và app đổi năm chỗ:
- **Dòng `Chế độ: máy …`** (`dong_goi.DAU_CHE_DO_MAY`) ở gói đầy đủ: mọi gói làm trên `data\` của máy nhận. Dòng này phân biệt với gói chế độ kho Drive cũ — máy chủ trung tâm (`trung_tam/goi_ma.py`) và app xếp gói không có dòng vào loại `BaNin_Drive`; **đừng phát gói mới cho loại đó** (`--loai BaNin_Drive`): máy cài gói cũ đang để dữ liệu trên Drive, cập nhật là mở ra trên `data\` trống ([kho-drive.md](kho-drive.md) mục 3). Máy còn đặt `KHO_BACKEND=drive` hay `"kho": "drive"` trong `data/cau_hinh.json` thì gói không mở giao diện, báo rõ câu cần làm.
- **Phần quản trị hiện theo đăng nhập** (16/11/2026, người dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin"; trước đó gói không có phần quản trị — 12–13/11/2026):
  - Gói có trang **Quản trị** (địa bàn, Bộ bản đồ, nhóm Máy chủ trung tâm) **trừ mục Đóng gói**. Máy chủ giao diện của gói gắn các router quản trị nhưng **không liệt kê** trang ở thanh bên (`api/trang.ds_trang`); giao diện tự thêm trang khi app Bá Nin trao phiên máy chủ trung tâm của Gmail quản trị viên (`ui/web/src/api/quan-tri-goi.ts`, hỏi `GET /api/v1/toi`).
  - **Kiểm ở API, không chỉ ẩn nút**: mọi tuyến `/api/quan-tri-dia-ban/*`, `/api/quan-tri-ban-do/*` của gói đòi header `X-BaNin-Phien` (giao diện gửi kèm — `client.ts`); máy chủ giao diện hỏi máy chủ trung tâm `/api/v1/toi` bằng phiên đó, vai `admin` mới qua (`ui/api/quyen_quan_tri.py`, nhớ 5 phút theo băm phiên). Không phiên → 401 *Phần quản trị chỉ dùng được trong app Bá Nin, đăng nhập bằng Gmail quản trị viên…*; nhân viên → 403; không hỏi được máy chủ → 503. Địa chỉ máy chủ trung tâm lấy từ cài đặt của app (`%APPDATA%\vn.banin.desktop\cai_dat.json`), không nhận từ trang; chưa có thì địa chỉ gắn sẵn.
  - Bản chạy mã nguồn không qua cổng này (như trước). Mở giao diện bằng trình duyệt thường (không qua app) thì gói không có phần quản trị.
  - Người dùng không phải quản trị viên: câu nhắc khai báo vẫn là "nhờ quản trị viên … rồi gửi lại bản cài" (`config.cau_khai_dia_ban`).
  - Đọc .dgn ở mục Bộ bản đồ cần MicroStation trên máy đó (như máy quản trị).
- **Trang Hỏi đáp** ẩn các câu `huong_dan.CAU_QUAN_TRI` (gồm hai câu về đọc .dgn).

Lên bản mới: giải nén đè lên `C:\BaNin`. Hai thư mục `.secrets\` và `data\` trên máy được giữ nguyên. Máy có app Bá Nin (đăng nhập máy chủ trung tâm) thì bấm **Cập nhật** trong app: app làm đúng việc đó. Quản trị phát gói lên máy chủ bằng `trung_tam/trien_khai/phat_hanh_goi.py` ([app-windows.md](app-windows.md) mục 5e, từ 15/11/2026; gói Mac không có đường này). Bản Streamlit cũ để lại `.streamlit\`, `ui\views\`, `ui\trang\`, `ui\app.py` (vỏ vài dòng): máy chủ mới không đọc chúng, xóa hay để đều được.

---

## 2. Máy dựng cần gì

- **Python 3.13**, chính bản sẽ kèm gói, vì `.pyd` chỉ chạy trên đúng 3.13. Đã kiểm với 3.13.14.
- **Visual Studio 2022 trở lên có bộ C++ x64**: Community, hoặc Build Tools với "Desktop development with C++".
  - Nuitka 4.3.1 chưa tự dò được MSVC 14.5x của VS 2026, nên `dong_goi.py` lấy biến môi trường của `vcvars64.bat` (tìm qua `vswhere`) rồi mới gọi Nuitka.
  - Log biên dịch có cảnh báo SCons `No versions of the MSVC compiler were found` là bình thường: Nuitka vẫn dùng `cl.exe` từ môi trường đó.
- **Nuitka**: `pip install -r dong_goi/requirements.txt` (ghim `nuitka==4.3.1`).
- Mạng: bước kèm Python cài thư viện từ PyPI (hoặc bộ nhớ đệm pip).
- **Rust** (tùy chọn, 24/11/2026): `cargo` trên PATH thì gói kèm nhị phân Rust ở `bin\` (mục 7e); không có thì gói như cũ, bước `[6b]` chỉ cảnh báo. Lần dựng đầu mỗi crate vài phút (`CARGO_BUILD_JOBS` giới hạn số luồng).

---

## 3. Dựng gói

```bash
python -X utf8 dong_goi/dong_goi.py
```

Hoặc trên giao diện (14/11/2026): trang **Quản trị**, mục **Đóng gói** (`/quan_tri/dong_goi`, chỉ bản chạy mã nguồn) — chọn loại gói (Đầy đủ — không kèm OCR, Chỉ Rà soát OCR, Chỉ Đổi tên theo mã GCN), địa bàn kèm, số lần biên dịch cùng lúc, cho dựng khi còn sửa chưa commit, rồi bấm **Đóng gói**: máy chủ giao diện chạy đúng lệnh trên ở thư mục dự án, trang hiện bước, nhật ký, nút Dừng và bảng gói trong `dist/` (tải về, mở thư mục) — [giao-dien.md](giao-dien.md) mục 2.8. Chạy riêng, không chặn các bước khác. Router của mục này (`ui/api/routers/quan_tri_dong_goi.py`) thuộc `QUAN_TRI` nên không vào gói; bước kiểm máy chủ của gói đòi `/api/quan-tri-dong-goi` trả 404.

Tham số:
- `--chua-commit`: cho dựng khi cây git còn sửa chưa commit (`PHIEN_BAN.txt` ghi rõ). Mặc định không cho, để gói ứng đúng một commit.
- `--thu-muc DIR`: thư mục dựng. Mặc định `.dong_goi\` trong thư mục dự án (git bỏ qua; trước 13/11/2026 là `C:\GTDD_DONG_GOI`). Đường dẫn có dấu như "Bá Nin" thì mọi bước đi qua **tên ngắn 8.3** của thư mục dựng (`dong_goi.duong_ngan`, ví dụ `C:\Users\…\Desktop\BNINLA~1\.dong_goi`), nên MSVC và Nuitka chỉ thấy đường dẫn không dấu; ổ không tạo tên ngắn 8.3 thì phải truyền một đường dẫn không dấu. (Thử 13/11/2026: Nuitka 4.3.1 biên dịch module nhỏ được cả qua đường dài có dấu, nhưng gói vẫn dựng qua tên ngắn cho chắc.) Mỗi lần dựng lại `BaNin/`, `thu_test/`, `log/` bên trong.
- `--song-song N`: số module biên dịch cùng lúc, mặc định 4.
- `--chi-ra-soat`: dựng bản chỉ Rà soát OCR, đọc dữ liệu trên máy (mục 7).
- `--chi-doi-ten`: dựng bản chỉ trang Đổi tên theo mã GCN (mục 7b).
- Không tham số loại: gói đầy đủ không kèm OCR (mục 7c). Chỉ dùng một trong hai tham số `--chi-ra-soat` / `--chi-doi-ten`. `--khong-ocr` đã bỏ (16/11/2026).

Lần dựng đầu (28/10/2026, máy 16 nhân, `--song-song 4`) mất 7 phút:
- biên dịch 25 phần khoảng 3–4 phút;
- còn lại là chép Python, cài thư viện và chạy cả bộ test trên bản biên dịch (369 test lúc đó; số test hiện tại ghi ở README).

ZIP nặng khoảng 180 MB.

Lần dựng bản bỏ phần quản trị (28/10/2026, commit 24b98a2): 9 phút, 339 test đạt và 14 bỏ qua (phần không phát), ZIP 178 MB. Chạy giao diện của bản giải nén bằng Python của gói, không đặt `KHO_BACKEND`: chế độ kho Drive, thanh bên chỉ có hai luồng và Tài liệu, trang Hỏi đáp 61 câu (ẩn 4 câu quản trị).

Đã thử bản giải nén ra thư mục khác:
- giao diện chạy bằng Python của gói;
- trang Hỏi đáp tìm được câu hỏi;
- tạo địa bàn và Bước 0 chạy từ giao diện;
- dòng Mã nguồn ở thanh bên lấy từ `PHIEN_BAN.txt`.

---

## 4. Bên trong: vì sao làm vậy

1. **Chép file theo git** (`git ls-files`), trừ phần quản trị (`dong_goi.QUAN_TRI`). Cây git có sửa chưa commit thì dừng, trừ khi có `--chua-commit`.
2. **Bản dựng giao diện.** Chỉ `ui/web/dist/` vào gói (`dong_goi.WEB_DIST`), chép từ đĩa — nguồn `ui/web/src`, `package.json`… không vào. Trước khi chép, `kiem_dist` so **dấu nguồn**: `npm run build` ghi `dist/dau_nguon.txt` = SHA-256 của `src/**`, `index.html`, `vite.config.ts`, `package-lock.json` (`ui/web/dau-nguon.mjs`), `dong_goi.dau_nguon_web` tính lại cùng cách trên cây mã; thiếu `dist`, thiếu dấu hay lệch (nguồn sửa sau lần dựng) thì dừng với câu "dựng lại: cd ui/web ; npm ci ; npm run build". (Đến 11/2026 bước này biến trang Streamlit thành hàm `ve()` — đã bỏ cùng Streamlit.)
3. **Biên dịch** bằng `nuitka --module --nofollow-imports --python-flag=no_docstrings --no-pyi-file`. File `.pyd` nằm đúng chỗ file gốc:
   - Thư mục có `__init__.py` (`scripts/ocr`, `kho`, `ban_do`, `may_chu`, `ui/core`, `ui/api`) biên dịch **cả gói** thành `<gói>.pyd`. Module con có `__file__` "ảo" đúng đường dẫn cũ, nên `ROOT`, `PROJECT_ROOT` vẫn đúng. Riêng `__init__.py` không biên dịch được một mình.
   - Module cấp cao trong `scripts/` biên dịch **từng file**.
   - **Tên bắt đầu bằng số** (`0_kiem_tra` … `5_export_ocr_report`) làm Nuitka sinh mã C sai, nên được biên dịch dưới tên `_m_<tên>`.
   - Docstring bị xóa khỏi bản biên dịch. Không có file `.pyi`, vì file đó lộ tên hàm và tham số.
4. **Vỏ script.**
   - Script có khối `__main__` được chạy bằng đường dẫn (bộ chạy giao diện, Task Scheduler) nên giữ file vỏ cùng tên. Vỏ nạp module đã biên dịch rồi gọi `main()`.
   - Python nạp `.pyd` trước `.py` cùng tên, nên `import bao_cao_ngay` vẫn ra bản biên dịch.
   - Script tên bắt đầu bằng số không có `.pyd` cùng tên: vỏ tự thay mình trong `sys.modules` bằng module `_m_<tên>`.
   - Mọi `.py` khác bị xóa. `dong_goi.kiem_vo` dừng dựng nếu còn `.py` dài quá 12 dòng hoặc có `def` / `class`.
5. **Kèm Python.** Chép bản Python đang chạy (kể cả `tcl/`: thiếu nó thì tkinter báo "Can't find a usable init.tcl" và nút **Chọn thư mục** không mở hộp thoại — gặp ở gói 10/11/2026; bước kiểm mở thử `tkinter.Tk()` bằng Python của gói), chạy `ensurepip`, cài thư viện với `pip freeze` của máy dựng làm constraints (`onnxruntime` đổi thành `onnxruntime-directml` — đọc bằng GPU; bước kiểm thấy `DmlExecutionProvider`).
6. **Kiểm** trên bản sao `thu_test/`: đúng nội dung gói (kể cả `PHIEN_BAN.txt`), cộng `tests/`, `docs/`… theo git. Mã không phát (quản trị) và app riêng `ba-nin-quet/` (Bá Nin Quét) không chép vào đây.
   - Python của gói nạp được mọi module và mọi module đều là bản biên dịch.
   - `0_kiem_tra.py --help` chạy được.
   - **Cả bộ `tests/` chạy trên cây đã biên dịch**, trừ:
     - `test_nap_lai.py`: sửa file `.py` rồi nạp lại không áp dụng cho `.pyd`;
     - `test_dong_goi.py`: file này kiểm quy ước trên mã nguồn;
     - test của phần không phát: `tests/conftest.py` thấy `PHIEN_BAN.txt` thì bỏ mọi test gắn nhãn `@pytest.mark.ngoai_goi`;
     - test kiểm trên mã nguồn, gắn nhãn `@pytest.mark.ma_nguon`: đọc chữ trong file `.py` (quét CSS, nhãn nút, mã chết, `requirements`), `inspect.getsource`, nạp lại code, móc vào hàm nội bộ của script chạy ở tiến trình con. Trên bản đóng gói `.py` chỉ còn vỏ nên các test này bỏ qua (lần dựng 29/10/2026 đỏ 18 ca vì chưa gắn nhãn).
   - **Python của gói chạy thật máy chủ giao diện** (`dong_goi.kiem_may_chu`): `scripts/may_chu_giao_dien.py --cong 8597` trên một cây dữ liệu rỗng (`du_lieu_thu/`), chờ `/api/he-thong/suc-khoe` có dấu `gtdd-giao-dien`, `GET /` ra `index.html` của SPA, `/api/he-thong/khoi-dong` trả đúng danh sách trang của bản (bản đầy đủ: không có trang Quản trị; bản một trang: đúng một trang) và `ban_phat_hanh`, `/api/quan-tri-dia-ban/tong-quan` trả 401 khi không có phiên quản trị viên (bản một trang: 404); xong thì tắt. Bộ test chạy bằng Python của máy dựng nên không bắt được gói thiếu `uvicorn` hay bản dựng web — bước này bắt.
7. **Nén** `BaNin/` thành `dist/BaNin_<ngày>_<commit>.zip`.

Muốn đóng gói được, mã phải theo vài quy ước: [bao-tri.md](bao-tri.md) mục 8. `tests/test_dong_goi.py` kiểm các quy ước này ngay trên máy dev.

---

## 5. Mức bảo vệ

- Người dùng không đọc hay sửa được logic. Muốn hiểu phải dịch ngược mã máy, rất tốn công.
- **Chuỗi chữ và tên hàm vẫn trích ra được** từ `.pyd`: thông báo, tên cột, Gmail kho, tên hàm. Các giá trị này không phải bí mật. Docstring và chú thích thì không còn: đã kiểm trên bản dựng 28/10/2026.
- Muốn chặn sao chép sang đơn vị khác, cần thỏa thuận sử dụng bằng văn bản. Biên dịch chỉ làm việc đó tốn công hơn.

---

## 6. Lỗi khi dựng

| Thông báo | Cách xử lý |
|---|---|
| `Không thấy Visual Studio có bộ C++ x64` | Cài Build Tools, chọn "Desktop development with C++" |
| `Chưa cài Nuitka` | `pip install -r dong_goi/requirements.txt` |
| `Cây git còn sửa chưa commit` | Commit rồi dựng lại, hoặc `--chua-commit` để thử |
| `Thư mục dựng phải không dấu … ổ đĩa không có tên ngắn 8.3 …` | Ổ chứa thư mục dựng không tạo tên ngắn 8.3 cho phần có dấu: truyền `--thu-muc` là đường dẫn không dấu |
| `Chưa có bản dựng giao diện ui/web/dist/index.html …` / `Bản dựng ui/web/dist không có dau_nguon.txt …` / `… không khớp nguồn ui/web/src …` | `dist` thiếu, dựng bằng cấu hình cũ hay cũ hơn nguồn: `git pull` (từ 12/11/2026 workflow `dung-dist.yml` tự dựng và commit `dist` sau mỗi lần gộp vào `main` — [bao-tri.md](bao-tri.md) mục 3b), hoặc dựng tại chỗ `cd ui/web ; npm ci ; npm run build`, rồi dựng gói lại |
| `khối __main__ chỉ được gọi main() hoặc sys.exit(main())` | Đưa mọi việc của khối `__main__` vào `main()` |
| `Biên dịch lỗi, xem log: …` | Đọc `.dong_goi\log\<module>.log` trong thư mục dự án. Lỗi MSVC thường do VS thiếu bộ C++ x64, hoặc tên module không hợp lệ trong C |
| `Còn .py không phải vỏ trong gói` | Có file `.py` mới mà bước 3–4 chưa xử lý: thêm vào `dong_goi.py` (thư mục gói cần `__init__.py`) |
| `Python của gói không nạp được module` | Thiếu thư viện trong `requirements.txt`, hoặc module chỉ chạy được khi có file nguồn |
| `Máy chủ giao diện của gói thoát …` / `… không lên sau 120 giây` / `… gói phải đủ trang người dùng …` / `… tuyến Quản trị địa bàn (… phải 401 khi không có phiên quản trị viên)` | Đọc `.dong_goi\du_lieu_thu\may_chu.log`: thường thiếu thư viện trong `requirements.txt` (`uvicorn`, `python-multipart`), cổng 8597 đang bận, hoặc `api/trang.py` / cổng `api/quyen_quan_tri.py` bị sửa sai |
| Bộ test trên cây đã biên dịch dừng giữa chừng với `Windows fatal exception: access violation` | Lỗi của Nuitka trong mã đã biên dịch (không có ở mã nguồn). Gặp 11/11/2026: `dict.fromkeys(<biểu thức sinh>)` mà biểu thức sinh ném lỗi → sập cả tiến trình; đã đổi mọi chỗ sang `dict.fromkeys([...])` và có test canh ([bao-tri.md](bao-tri.md) mục 8). Dòng traceback đầu tiên chỉ hàm bị sập: dựng thử một module nhỏ cùng mẫu bằng Nuitka để khoanh, rồi viết lại mẫu đó |
| `⚠ không có cargo trên PATH …` / `⚠ crate <tên> dựng lỗi …` / `⚠ Gói KHÔNG kèm nhị phân Rust` (bước `[6b]`, không dừng) | Cài Rust (rustup) hoặc sửa lỗi dựng (`cd rust ; cargo build --release --locked -p <crate>`), rồi dựng gói lại nếu cần nhị phân Rust — mục 7e |
| `bin\banin.exe của gói không chạy` | Nhị phân dựng cho đích khác hay hỏng: xóa thư mục `release` của `CARGO_TARGET_DIR` rồi dựng lại — mục 7e |
| `tests/ hỏng trên cây đã biên dịch` | Đọc `.dong_goi\log\pytest.log`. Test chạy được trên mã nguồn mà hỏng ở đây là do mã dựa vào file `.py` (nạp theo đường dẫn, đọc `__doc__`…) |
| `Bản chỉ Rà soát OCR không nhận dấu trong PHIEN_BAN.txt` (`--chi-ra-soat`) | `dong_goi.DAU_CHI_RA_SOAT` và `config.DAU_CHI_RA_SOAT` phải cùng chữ (`tests/test_dong_goi.py` báo sớm), hoặc `config.CHI_RA_SOAT` bị sửa mất nhánh bản này |
| `Bản chỉ Đổi tên theo mã GCN không nhận dấu trong PHIEN_BAN.txt` (`--chi-doi-ten`) | `dong_goi.DAU_CHI_DOI_TEN` và `config.DAU_CHI_DOI_TEN` phải cùng chữ (`tests/test_dong_goi.py` báo trước) | Sửa cho hai hằng giống nhau rồi dựng lại |
| `Gói mặc định phải không có RapidOCR / onnxruntime, có opencv, nhận dòng …` | Python của gói còn thư viện OCR (`dong_goi.THU_VIEN_OCR` hay `thu_vien_goi` bị sửa), thiếu `opencv-python-headless`, hoặc `dong_goi.DAU_KHONG_KEM_OCR` khác `config.DAU_KHONG_KEM_OCR` (`tests/test_dong_goi.py::test_goi_mac_dinh_khong_kem_ocr` báo trước) |
| Bước 7 in `… pytest không thoát sau 90 phút, đã dừng` hoặc dừng với `pytest quá 90 phút chưa xong` | Bộ test trên cây biên dịch treo (`dong_goi.chay_test`, `GIO_TEST_TOI_DA`): dòng đầu là mọi test đã qua nhưng tiến trình không thoát — gói vẫn được nén; dòng sau là chưa chạy xong | Dòng sau: xem `log/pytest.log`, chạy riêng `pytest tests -x` trong `thu_test/` để tìm test treo |

---

## 7. Bản chỉ Rà soát OCR

Cho máy chỉ làm việc rà soát kết quả OCR (01/11/2026): không đăng nhập Google, đọc và ghi dữ liệu trên chính máy đó.

```bash
python -X utf8 dong_goi/dong_goi.py --chi-ra-soat
```

Ra `dist/BaNin_RaSoat_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin_RaSoat/` nên giải nén vào `C:\` được `C:\BaNin_RaSoat`, không đè bản đầy đủ `C:\BaNin` nếu máy có cả hai.

Khác bản đầy đủ:
- Mã biên dịch như nhau (file `xuat_ban_do_ngam.bat` từ 13/11/2026 không vào gói nào — mục 1).
- `PHIEN_BAN.txt` thêm dòng `Bản: chỉ Rà soát OCR …` (`dong_goi.DAU_CHI_RA_SOAT`) → `config.CHI_RA_SOAT` bật:
  - app chỉ có trang **Rà soát OCR** (máy chủ chỉ gắn router của trang này — `api/trang.py`); không có Hỏi đáp (hướng dẫn ngắn ở nút **?** trên trang);
  - khung Địa bàn làm việc đầu trang không có ô Thôn / TDP (trang Rà soát OCR liệt kê mọi phiên của địa bàn);
  - ô Địa bàn nhận cả thư mục `data/<tinh>/<phuong>/` chỉ có `dot/`, không cần `dau_vao/` (`config.liet_ke_dia_ban`);
  - chưa có địa bàn hay chưa có phiên thì trang chỉ đúng thư mục cần chép phiên vào.
- Máy rà soát không cần LibreOffice (bảng `ra_soat*.xlsx` ghi bằng openpyxl), không cần 9router hay khóa OCR.

Cách dùng:
1. Máy chạy OCR, sau khi Bước 4 xong: chép thư mục phiên `data\<tỉnh>\<phường>\dot\<mã phiên>\` (bảng `ra_soat*.xlsx`, `tong_ket.json`, `manifest.json`, `ho_so\` có bản sao PDF và JSON hồ sơ — trang Rà soát dựng ảnh từ PDF; không cần `log\`, `bao_cao\`, `sao_luu\`, `_cu_*`). Phiên OCR trước 07/11/2026 còn ảnh PNG ~8 MB/trang trong `ho_so\`: chạy `scripts/don_anh_trang.py` trước khi chép ([cac-buoc.md](cac-buoc.md) mục 5), 4 phiên Cẩm Lý từ 57 GB còn ~5 GB.
2. Máy rà soát: giải nén ZIP vào `C:\`, chép thư mục phiên vào `C:\BaNin_RaSoat\data\<tỉnh>\<phường>\dot\` (giữ nguyên tên thư mục tỉnh, phường, phiên như máy chạy OCR), bấm `C:\BaNin_RaSoat\chay_giao_dien.bat`.
3. Rà soát xong: chép `ra_soat*.xlsx` của phiên về đúng chỗ trên máy chạy OCR rồi chạy Bước 5 ở đó. Trong lúc rà soát, máy chạy OCR đừng chạy lại Bước 4 hay sửa bảng của phiên đó: chép về sẽ đè.

Người rà soát đọc `C:\BaNin_RaSoat\HUONG_DAN_SU_DUNG.md` trong gói (nguồn `dong_goi/huong_dan/BaNin_RaSoat.md`, có cả phần máy Mac).

Kiểm khi dựng: bộ test chạy trên cây biên dịch như bản đầy đủ (lúc đó `PHIEN_BAN.txt` chưa có dòng dấu, nên mọi trang đều được thử). Sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_RA_SOAT` bật.


Kiểm khi dựng: bộ test chạy trên cây biên dịch như bản đầy đủ (lúc đó `PHIEN_BAN.txt` chưa có dòng dấu, nên mọi trang đều được thử). Sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_RA_SOAT` bật, và máy chủ giao diện của gói chỉ trả trang Rà soát OCR.

---

## 7b. Bản chỉ Đổi tên theo mã GCN

Cho máy chỉ làm việc đổi tên PDF hồ sơ quét theo mã GCN (10/11/2026 — người dùng: "đóng gói riêng chỉ phần doi_ten_gcn"): không đăng nhập Google, không cần địa bàn, làm trên thư mục bất kỳ của máy.

```bash
python -X utf8 dong_goi/dong_goi.py --chi-doi-ten
```

Ra `dist/BaNin_DoiTen_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin_DoiTen/` nên giải nén vào `C:\` được `C:\BaNin_DoiTen`, không đè `C:\BaNin` hay `C:\BaNin_RaSoat`. Không dùng cùng `--chi-ra-soat`.

Khác bản đầy đủ:
- Mã biên dịch như nhau (cùng cách bản chỉ Rà soát OCR).
- `PHIEN_BAN.txt` thêm dòng `Bản: chỉ Đổi tên theo mã GCN …` (`dong_goi.DAU_CHI_DOI_TEN`) → `config.CHI_DOI_TEN` bật:
  - app chỉ có trang **Đổi tên theo mã GCN** ([giao-dien.md](giao-dien.md) mục 3d; máy chủ chỉ gắn router của trang này); hàng đầu trang không có ô địa bàn;
  - là bản đóng gói nên bảng *Nhật ký đổi tên* và *Xem trước* không hiện cột *Nguồn mã* / *Máy đọc* (file nhật ký xlsx vẫn đủ cột).
- Máy nhận không cần LibreOffice, 9router hay khóa OCR: mã đọc bằng RapidOCR đi kèm gói (model nằm sẵn trong thư viện, chạy ngoại tuyến); công tắc *Đối chiếu bằng model OCR* tự khóa khi máy không gọi được model.
- Dòng cấu hình máy, mức gợi ý và tối đa số luồng đọc song song tính từ CPU / RAM của **máy nhận**; tốc độ đo thật ghi ở `data\_he_thong\doi_ten\toc_do_mot_nhan.json` của máy đó (gói không kèm `data/` của máy dựng).

Cách dùng: giải nén ZIP vào `C:\`, bấm `C:\BaNin_DoiTen\chay_giao_dien.bat`, làm theo `C:\BaNin_DoiTen\HUONG_DAN_SU_DUNG.md` (nguồn `dong_goi/huong_dan/BaNin_DoiTen.md`; bản đầy đủ hơn: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 5 — *Đổi tên hồ sơ quét theo mã GCN*). Card màn hình: gói cài `onnxruntime-directml` nên máy nhận có card NVIDIA / AMD / Intel tự đọc bằng GPU, không cài hay cấu hình gì (mục 1).

Kiểm khi dựng: Python của gói nạp mọi module đã biên dịch, mở được tkinter, có DirectML như bản đầy đủ; bộ test trên cây biên dịch **chỉ chạy test của trang Đổi tên và RapidOCR** (`dong_goi.TEST_CHI_DOI_TEN`: `test_doi_ten_gcn.py`, `test_doi_ten_gcn_ui.py`, `test_toa_do.py` — 11/11/2026, người dùng: "tôi chỉ cần đóng gói phần doi_ten_gcn thôi"; cả bộ mất 35–40 phút và hai lần dựng hỏng vì test của trang khác), sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_DOI_TEN` bật, `config.CHI_RA_SOAT` tắt. Bộ test chờ tối đa `GIO_TEST_TOI_DA` = 90 phút (`dong_goi.chay_test`): pytest đã in dòng tổng kết toàn *passed* mà không thoát thì coi là đạt và ghi rõ, còn lại coi là hỏng — để một lần pytest treo không treo cả lần dựng.

---

## 7c. Gói mặc định không kèm OCR

16/11/2026, người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần admin". OCR (Bước 4 hồ sơ quét, Đổi tên theo mã GCN) nay do **máy thợ** của máy chủ trung tâm làm, nên gói gửi người dùng là **bản đầy đủ không kèm OCR** — thay cho bản đầy đủ có OCR và bản `--khong-ocr` (11/11/2026) trước đó:

```bash
python -X utf8 dong_goi/dong_goi.py
```

Ra `dist/BaNin_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin/`.

- Python của gói không có `rapidocr`, `onnxruntime` (mục 1). `PHIEN_BAN.txt` thêm dòng `OCR: không kèm trên máy …` (`dong_goi.DAU_KHONG_KEM_OCR`) → `config.KHONG_KEM_OCR` và `config.KHONG_OCR` bật. Dòng này **không** là dòng loại gói: gói vẫn loại `BaNin` (`trung_tam/goi_ma.loai_goi`).
- Trang **Chạy bước OCR**: *Trên máy này* chỉ còn Bước 5 (`commands.buoc_cua`); *Máy chủ trung tâm* (chọn Nơi làm ở trang Cài đặt) chạy Bước 4 ở máy thợ như mọi bản.
- Trang **Đổi tên theo mã GCN** vẫn có (khác bản `--khong-ocr` cũ): *Máy chủ trung tâm* làm ở máy thợ; *Trên máy này* chỉ hiện câu *Gói này không có OCR trên máy — vào trang Cài đặt, chọn Nơi làm = Máy chủ trung tâm.* (`KhungNoiLam` `chi-ocr`).
- Mọi trang khác đầy đủ; phần quản trị theo đăng nhập (mục 1).
- **Máy đang cài gói loại `BaNin_KhongOCR`** (gói `--khong-ocr` cũ): quản trị phát gói mặc định cho cả loại đó — `phat_hanh_goi.py … --loai BaNin_KhongOCR` — để app của máy đó thấy bản mới; cài xong máy đó thành loại `BaNin`. Máy dùng loại gói nào mà máy chủ không phát thì app 0.5.0 không có chỗ Cập nhật thư mục ([app-windows.md](app-windows.md) mục 5e).

Người nhận đọc `C:\BaNin\HUONG_DAN_SU_DUNG.md` trong gói (nguồn `dong_goi/huong_dan/BaNin.md`).

Kiểm khi dựng: cả bộ test chạy trên cây biên dịch bằng Python của máy dựng lúc `PHIEN_BAN.txt` **chưa có** dòng dấu (có OCR — mọi trang, cả Bước 4, đều được thử); sau đó mới ghi dòng dấu, rồi Python **của gói** phải không có `rapidocr` / `onnxruntime`, có `cv2`, thấy `config.KHONG_OCR` bật và `commands.buoc_cua("ocr")` chỉ còn Bước 5; máy chủ giao diện của gói phải trả đủ trang người dùng (cả `doi_ten_gcn`, `luong_ocr`), không liệt kê trang Quản trị, tuyến quản trị trả 401 khi không có phiên và không có tuyến Đóng gói (`dong_goi.kiem_trang`, `kiem_may_chu`).

---

## 7d. Cấu hình địa bàn kèm gói (`--dia-ban`)

Người dùng chốt 12/11/2026: máy người dùng nhận cấu hình địa bàn **kèm sẵn trong gói** — đổi danh sách thôn, mã xã, quy đổi tờ… thì quản trị sửa ở trang Quản trị trên máy chạy mã nguồn rồi **dựng và gửi lại gói**. Từ 16/11/2026 quản trị viên cũng sửa được ngay trên máy cài gói (trang Quản trị theo đăng nhập — mục 1): lần khởi động sau, cùng bản gói thì chỗ đã sửa được giữ; cài gói có cấu hình khác thì gói thắng (`config.nap_cau_hinh_goi` nhớ băm bản gói đã chép ở `<địa bàn>/.cau_hinh_goi.json`).

- Toàn bộ cấu hình của một địa bàn là hai file `data/<tỉnh>/<xã>/dia_ban.json` (mã xã, danh sách đã làm, tên hiển thị, quy đổi tờ, địa chỉ 2 cấp) và `thon.json` (thôn, tờ bản đồ, thôn cũ) — [kien-truc.md](kien-truc.md) mục cấu hình `config.py`.
- `dong_goi.py --dia-ban <tỉnh>/<xã>[,<tỉnh>/<xã>…]` chép hai file đó của từng địa bàn vào `<gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/` (`chep_cau_hinh_dia_ban`). Bỏ trống = mọi địa bàn có trong `data/` của máy dựng; `--dia-ban khong` = không kèm; bản `--chi-doi-ten` không kèm (trang đó không cần địa bàn). Địa bàn chưa khai gì vẫn có `dia_ban.json` `{}` để máy nhận tạo được thư mục địa bàn; file JSON hỏng hay địa bàn không có trong `data/` → dừng đóng gói. `PHIEN_BAN.txt` thêm dòng `Cấu hình địa bàn kèm gói: …`.
- Máy nhận: lúc `chay_giao_dien.bat` khởi động, máy chủ giao diện của gói gọi `config.nap_cau_hinh_goi()` — tạo `data/<tỉnh>/<xã>/dau_vao/{excel, ho_so_quet, ban_do, bieu_mau_da_ky}` nếu chưa có (máy mới có ngay địa bàn, kể cả bản chỉ Rà soát OCR), ghi `dia_ban.json` / `thon.json` khi nội dung khác bản của gói (**gói luôn thắng**; giống rồi thì không ghi), tạo sẵn thư mục hồ sơ của từng thôn. Không đụng file nào khác trong `data/`; địa bàn không còn trong gói mới không bị xóa. Cửa sổ lệnh in `Cấu hình địa bàn <địa bàn> theo bản cài: …` khi có ghi.
- File Excel *danh sách đã làm* (Biểu 1) là dữ liệu thật nên **không** kèm gói: gói chỉ mang khai báo tên file, người dùng chép file vào `dau_vao/excel/` của địa bàn (thiếu file thì Bước 4 / 5 cảnh báo như trước).
- Bước kiểm [7]: máy chủ của gói chạy trên cây dữ liệu rỗng phải liệt kê đủ các địa bàn kèm cấu hình (`kiem_may_chu(dia_ban=…)`).

---

## 7e. Nhị phân Rust kèm gói

Từ 24/11/2026 (kế hoạch Rust GĐ6, [ke-hoach-rust.md](ke-hoach-rust.md)): gói Windows mang sẵn bản dựng của `rust/` để máy nhận **bật được bản Rust mà không cần dựng**. Mặc định không bật gì — máy nhận chạy bản Python như trước.

- **Dựng.** Bước `[6b]` của `dong_goi.py` (`dung_rust`) chạy `cargo build --release --locked -p <crate>` lần lượt cho `banin`, `tho`, `phu_phan_loai`, `ocr` (`dong_goi.CRATE_RUST`) trong `rust/`. Thư mục dựng: `CARGO_TARGET_DIR` của máy nếu đặt (nên đặt ra chỗ không dấu — [rust/README.md](../rust/README.md) mục *Dựng và kiểm*), không thì `<thư mục dựng>\rust-target`.
- **Kèm.** `kem_rust` chép các nhị phân có được (`dong_goi.NHI_PHAN_RUST`: `banin`, `banin-tho`, `banin-tho-nen`, `banin-phu-phan-loai`, `banin-ocr`) vào `bin\` của gói và ghi `bin\SHA256.txt` (dòng `<sha256>  <tên>.exe` như `sha256sum`, `trung_tam/goi_ma.ghi_ke_rust`). `PHIEN_BAN.txt` thêm dòng `Nhị phân Rust (bin\, công tắc tắt sẵn): …`. Bước kiểm [7]: `bin\banin.exe --help` của gói phải chạy được.
- **Thiếu thì gói như cũ.** Máy dựng không có `cargo` → `⚠ không có cargo trên PATH …`; crate dựng lỗi → `⚠ crate <tên> dựng lỗi (mã …): <dòng lỗi cuối>`, nhị phân của crate đó không kèm (kể cả bản cũ còn trong `release` từ lần dựng trước), các crate khác vẫn kèm. Không có nhị phân nào → `⚠ Gói KHÔNG kèm nhị phân Rust` và gói không có `bin\` (như gói trước 24/11/2026). `banin-ocr` cần `onnxruntime.dll` ngoài gói (gói mặc định không kèm OCR).
- **Bật trên máy nhận** (quản trị, từng lệnh): đặt biến môi trường như máy chạy mã nguồn, trỏ vào `bin\` của gói — ví dụ `BANIN_LENH_RUST=buoc-1, buoc-2` + `BANIN_LENH_RUST_TEP=C:\BaNin\bin\banin.exe` ([rust/README.md](../rust/README.md), `scripts/lenh_rust.py`). Bỏ biến là về bản Python.
- **Cập nhật qua gói mã** ([app-windows.md](app-windows.md) mục 5e): `phat_hanh_goi.py` tách `bin\` thành tệp thứ ba `rust_<dấu>.zip` (dấu = sha256 của `bin\SHA256.txt`), ký như hai tệp kia; nhị phân nào không khớp bản kê thì **không phát** (`Dừng: bin/<tên> sai mã kiểm …`). Phần mã `ma_…` không còn chứa `bin\`, nên app 0.6.x (chỉ đọc `ma` / `python`) không bao giờ chép đè `.exe` đang chạy. Phía nhận thay `bin\` bằng cách đổi tên (`tho::thay_bin` — exe đang chạy dời sang `_cap_nhat\cu`, máy thợ thấy nhị phân đổi thì tự chạy lại bản mới) **chưa nối vào app hay máy thợ**: máy cài tay lên bản mới bằng cách giải nén đè như cũ (máy thợ đang chạy từ `bin\` thì tắt trước, Windows không cho ghi đè `.exe` đang chạy).

---

## 8. Bản macOS (chỉ Rà soát OCR)

Từ 02/11/2026. Mac chỉ có bản Rà soát OCR, vì bản đầy đủ cần MicroStation, Tesseract… của Windows. Chạy `dong_goi.py` trên macOS mà thiếu `--chi-ra-soat` thì dừng ngay.

**Nuitka không biên dịch chéo**, nên phải dựng trên một máy Mac **cùng loại chip** với máy nhận: Apple Silicon (M1…) hoặc Intel.

Máy Mac dựng cần:
- Python 3.13 từ python.org (`python3.13`);
- Xcode Command Line Tools (`xcode-select --install`): Nuitka dùng `clang`, không cần `vcvars`;
- `python3.13 -m pip install -r requirements.txt -c constraints.txt -r dong_goi/requirements.txt`.

Dựng:

```bash
python3.13 -X utf8 dong_goi/dong_goi.py --chi-ra-soat
```

Ra `dist/BaNin_RaSoat_mac_<yyyymmdd>_<commit>.zip`. Thư mục dựng mặc định là `.dong_goi/` trong thư mục dự án; macOS không có tên ngắn 8.3 nên đường dẫn đó phải không dấu, không thì truyền `--thu-muc`.

Khác bản Windows:
- Mã biên dịch thành `.so`, không phải `.pyd`.
- **Gói không kèm Python**: Python framework của macOS chép sang máy khác không chạy được. Thay vào đó, gốc gói có:
  - `requirements.txt` (trừ pytest, pywin32);
  - `constraints.txt` (`pip freeze` của máy dựng).
- Gói có `chay_giao_dien.command` thay cho các file `.bat` (`dong_goi.CHI_WINDOWS` / `CHI_MAC`). Bit chạy được đặt khi dựng, vì git trên Windows không giữ bit này. `.gitattributes` giữ file `.command` ở dạng LF.
- Bước kiểm [7] dựng venv `.dong_goi/py_mac` giống cách `chay_giao_dien.command` làm, rồi chạy cả bộ test bằng venv đó.

Máy nhận:
1. Cài **Python 3.13** từ https://www.python.org/downloads/macos/.
2. Giải nén ZIP (ví dụ vào thư mục Home, được `~/BaNin_RaSoat`).
3. Bấm đúp `chay_giao_dien.command`. Nếu macOS chặn vì "không xác định nhà phát triển": chuột phải → Mở → Mở.
4. Lần đầu (cần mạng, vài phút), file này:
   - tạo `python/` bằng venv từ `python3.13` của máy;
   - cài thư viện đúng bản máy dựng;
   - bỏ cờ cách ly (`xattr -dr com.apple.quarantine`) để macOS cho nạp `.so`.
5. Trình duyệt mở `http://127.0.0.1:8501` khi máy chủ giao diện lên. Đóng cửa sổ Terminal là tắt giao diện.

Chép phiên giống mục 7, chỉ khác dấu `/`: `~/BaNin_RaSoat/data/<tỉnh>/<phường>/dot/<mã phiên>/`.

Lỗi thư viện hay lỗi `python/` thì xóa thư mục `python/` rồi bấm lại.
