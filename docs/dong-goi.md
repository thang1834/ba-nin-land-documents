# Đóng gói phát cho máy khác (không kèm mã nguồn)

`dong_goi/dong_goi.py` dựng một file ZIP để cài app lên máy khác mà **người dùng không có mã nguồn**:
- mã trong `scripts/` và `ui/` (máy chủ giao diện `ui/api`, lõi `ui/core`) được biên dịch bằng **Nuitka** thành `.pyd` (mã máy); giao diện trình duyệt là bản dựng sẵn `ui/web/dist` (HTML / JS / CSS đã thu gọn, không source map, không kèm nguồn `.vue` / `.ts`);
- gói kèm Python 3.13 và đúng phiên bản thư viện của máy dựng.

Máy nhận chỉ cần cài LibreOffice: giải nén vào `C:\`, bấm `C:\BaNin\chay_giao_dien.bat`. Giao diện vẫn là tab trình duyệt `127.0.0.1:8501`, chỉ máy đó vào được. Hướng dẫn cài cho người vận hành nằm ở câu *Cài app lên máy mới thế nào?* ([HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 8); mỗi gói có sẵn `HUONG_DAN_SU_DUNG.md` ở thư mục gốc — hướng dẫn cài đặt và sử dụng riêng của bản đó (mục 1; trước 11/11/2026 gửi kèm tài liệu Claude Docs *Hướng dẫn cài đặt và sử dụng — Bá Nin Land Documents* xuất PDF).

Gói là **bản phát hành cho người dùng**: không có phần quản trị, mặc định chạy **chế độ máy** — làm trên `data\` của máy nhận (từ 14/11/2026; `--che-do drive` dựng gói chạy chế độ kho Drive như trước — mục 1). Quản trị làm việc ở máy chạy mã nguồn. Máy chỉ để rà soát OCR dùng bản riêng chỉ có trang Rà soát OCR, đọc dữ liệu trên máy (mục 7); máy Mac dùng bản đó dựng trên Mac (mục 8). Máy làm mọi việc trừ chạy OCR dùng bản không chạy OCR: không có trang Đổi tên theo mã GCN và Bước 4, vẫn có Bước 5 (mục 7c).

Mục lục

1. [Gói gồm gì](#1-gói-gồm-gì)
2. [Máy dựng cần gì](#2-máy-dựng-cần-gì)
3. [Dựng gói](#3-dựng-gói)
4. [Bên trong: vì sao làm vậy](#4-bên-trong-vì-sao-làm-vậy)
5. [Mức bảo vệ](#5-mức-bảo-vệ)
6. [Lỗi khi dựng](#6-lỗi-khi-dựng)
7. [Bản chỉ Rà soát OCR](#7-bản-chỉ-rà-soát-ocr) — 7b. Bản chỉ Đổi tên theo mã GCN — 7c. [Bản không chạy OCR](#7c-bản-không-chạy-ocr)
8. [Bản macOS (chỉ Rà soát OCR)](#8-bản-macos-chỉ-rà-soát-ocr)

---

## 1. Gói gồm gì

File `dist/BaNin_<yyyymmdd>_<commit>.zip`, bên trong là thư mục `BaNin/`:

| Có trong gói | Không có |
|---|---|
| `python/`: Python 3.13 của máy dựng (bỏ `site-packages`, `test`; có `tcl/` cho tkinter — hộp *Chọn thư mục*), thư viện của `requirements.txt` trừ pytest, ghim đúng bản `pip freeze` | Mã nguồn `.py` (chỉ còn file vỏ vài dòng, xem mục 4) |
| `scripts/`, `ui/`: `.pyd` đã biên dịch và file vỏ; `ui/web/dist/` (bản dựng giao diện Vue) | `tests/`, `docs/`, `README.md`, `dong_goi/`, `graphify-out/`; nguồn giao diện `ui/web/src`, `package.json`… (`dong_goi.WEB_DIST`) |
| `chay_giao_dien.bat` | `scripts/kho_thu_sheets.py`, `kho_thu_song.py` (kiểm sống trên Drive thật, cần `tests/`) |
| | `xuat_ban_do_ngam.bat` (đọc bản đồ ngầm; 13/11/2026 bỏ khỏi `dong_goi.CHEP` — đọc bản đồ là việc của quản trị viên, không gói nào kèm file này. Module `scripts/xuat_ban_do_ngam.py` vẫn vào gói như mọi script: `routers/ban_do.dang_doc` gọi nó để biết có lần đọc ngầm) |
| | **Phần quản trị** (`dong_goi.QUAN_TRI`): router `ui/api/routers/quan_tri_kho.py`, `ui/api/routers/quan_tri_dia_ban.py`, `ui/api/routers/quan_tri_ban_do.py` (máy chủ của gói không có tuyến `/api/quan-tri-kho/*`, `/api/quan-tri-dia-ban/*`, `/api/quan-tri-ban-do/*`), `ui/core/quan_tri_kho.py`, `ui/core/quan_tri_dia_ban.py`, `scripts/kho_chia_se.py`, `kho_nhan_so_huu.py`, `kho_chuyen_len.py`, `kho_keo_ve.py` |
| | Mã của trang Vue Quản trị (13/11/2026 gộp Quản trị địa bàn + Quản trị kho, cùng ngày thêm mục Bộ bản đồ — `components/quan_tri_ban_do/`): chunk `assets/quan_tri-<băm>.js` / `.css` trong `ui/web/dist/` của gói là **vỏ rỗng** (`dong_goi.bo_trang_quan_tri_web` thay nội dung, giữ tên file); đóng gói dừng nếu chunk xuất thêm thứ khác ngoài thành phần trang hoặc file khác của bản dựng còn chuỗi `/api/quan-tri-dia-ban`, `/api/quan-tri-kho`, `/api/quan-tri-ban-do` (`dong_goi.DAU_QUAN_TRI_WEB`) | Trang chỉ quản trị viên dùng — mã trang không đi kèm gói |
| `cau_hinh_dia_ban/<tỉnh>/<xã>/dia_ban.json`, `thon.json`: cấu hình địa bàn kèm gói (`--dia-ban`, mục 7d) | |
| | `docs/HUONG_DAN_SU_DUNG.md` (có phần quản trị và lệnh dòng lệnh; người dùng đọc trang Hỏi đáp và `HUONG_DAN_SU_DUNG.md` của gói) |
| `data/templates/` (mẫu Word, mẫu Bước 5 bản trắng, bảng tra, `may_chu/` trang điện thoại chụp hồ sơ) | Dữ liệu địa bàn, `data/chuan/`, `tools/tessdata` |
| `.secrets/google_client.json` (client OAuth Desktop của tài khoản kho) | Token Gmail (`*.dpapi`), `.secrets/khoa_api.env` |
| `python/DAU_GOI.txt` (16/11/2026): dấu của bộ Python + thư viện (`trung_tam/goi_ma.py`) — app Bá Nin cập nhật thư mục khỏi tải lại `python/` khi thư viện không đổi ([app-windows.md](app-windows.md) mục 5e) | |
| `PHIEN_BAN.txt`: dòng `Mã nguồn: <commit> <ngày commit>` (thanh bên hiện dòng này, vì máy cài từ gói không có git), ngày dựng, bản Python và Nuitka | |
| `HUONG_DAN_SU_DUNG.md`: hướng dẫn cho người nhận gói — cài đặt, card màn hình (GPU), cách dùng, lỗi hay gặp, cài bản mới; không lệnh dòng lệnh. Mỗi bản một file, chép từ `dong_goi/huong_dan/<thư mục gốc>.md` (`BaNin.md`, `BaNin_RaSoat.md`, `BaNin_DoiTen.md`, `BaNin_KhongOCR.md` — `dong_goi.huong_dan_goi`; 11/11/2026). Sửa giao diện mà đổi nhãn nút / ô được nhắc thì sửa luôn file này (`tests/test_dong_goi.py::test_huong_dan_goi_khop_giao_dien`) | |

**Tọa độ ô trên ảnh** (08/11/2026): `rapidocr` + `onnxruntime` nằm trong `requirements.txt` nên bước 5 cài vào `python/` của gói; bộ model mặc định (PP-OCRv6 det + rec + cls, ~32 MB) nằm sẵn trong wheel `rapidocr`, không tải gì lần đầu → máy nhận dùng được khung đỏ ở trang Rà soát ngoại tuyến. `scripts/ocr/toa_do.py` import `rapidocr` muộn, biên dịch như module khác (`--nofollow-imports`, thư viện ngoài để nguyên trong `site-packages`). Đã dựng lại 08/11/2026 (`BaNin_20261108_ae2e5db.zip`, 273 MB, 50 phút): `python/Lib/site-packages/rapidocr/models/` có đủ ba file `.onnx` (det / rec / cls, ~32 MB), bước kiểm trên cây đã biên dịch xanh (1051 test, 60 bỏ qua `ngoai_goi`). Nếu một bản sau báo thiếu model thì bỏ hai dòng đó khỏi `requirements.txt` của gói: bản phát hành khi ấy chỉ có dải ước lượng, mọi thứ khác không đổi. Gói dùng `onnxruntime-directml` thay `onnxruntime` của `requirements.txt` (11/11/2026, `kem_python`; bỏ ghim `onnxruntime*` của máy dựng): RapidOCR của máy nhận đọc bằng card màn hình bất kỳ có DirectX 12, không có card thì vẫn chạy CPU; bước kiểm dừng nếu onnxruntime của gói không có `DmlExecutionProvider`. Bản CUDA (`onnxruntime-gpu`, ~2 GB) không đóng vào gói. Trần nửa số luồng CPU của RapidOCR vẫn áp dụng trên máy nhận.

**Máy chủ giao diện** (11/2026, sau khi bỏ Streamlit): `fastapi`, `uvicorn`, `python-multipart`, `segno` khai trong `requirements.txt` nên vào `python/` của gói (thuần Python; `httpx` chỉ để kiểm thử, bước 5 vẫn cài vì nằm trong file). Gói không cần Node: `ui/web/dist` đã dựng sẵn và nằm trong git (từ 12/11/2026 workflow `dung-dist.yml` dựng + commit sau mỗi lần gộp; trước đó phiên điều phối làm tay). Gói `scripts/may_chu/` (mô-đun dùng chung của trang Nhập đơn và máy chủ trung tâm) biên dịch như gói khác. `chay_giao_dien.bat` của gói chạy máy chủ bằng `python\python.exe`. Máy chủ tiếp nhận LAN 8510 (`scripts/may_chu_tiep_nhan.py`, trang điện thoại `data/templates/may_chu/`, `mo_cong_tiep_nhan.ps1`) đã bỏ 16/11/2026 nên gói không còn kèm.

Gói kho Drive (`--che-do drive`): mỗi người tự đăng nhập Gmail trên máy của mình. Gói chế độ máy không đăng nhập; dữ liệu địa bàn (Excel đầu vào, `ban_do/`, hồ sơ quét) quản trị chép vào `data\` của máy nhận. Máy OCR được quản trị đặt thêm `.secrets\khoa_api.env` và cài 9router. Gói dùng chung cho mọi máy người dùng; máy quản trị chạy từ mã nguồn.

`PHIEN_BAN.txt` ở gốc là dấu của bản phát hành: `config.BAN_PHAT_HANH` bật khi có file này, và app đổi năm chỗ:
- **Chế độ kho mặc định theo `--che-do` lúc dựng** khi máy nhận chưa đặt `KHO_BACKEND` hay `data/cau_hinh.json["kho"]` (`kho.che_do`; mã nguồn vẫn mặc định `local`; biến và cấu hình máy vẫn đè):
  - `--che-do may` (**mặc định từ 14/11/2026**): `PHIEN_BAN.txt` có dòng `Chế độ: máy …` (`dong_goi.DAU_CHE_DO_MAY` = `config.DAU_CHE_DO_MAY`) → `config.GOI_CHE_DO_MAY` bật → `local`: làm trên `data\` của máy nhận, có Lưu vào hồ sơ / đơn đã lưu của trang Nhập đơn, Tiến độ và Báo cáo ngày (các phần đó chỉ chạy chế độ máy — chế độ kho trả 409 `chi_che_do_may`). Người dùng chốt 14/11/2026 sau khi gói kho Drive phát đi không có những trang đó (gói hôm đó được vá tay bằng `data\cau_hinh.json` `"kho": "local"`).
  - `--che-do drive`: không có dòng đó → `drive` như gói dựng trước 14/11/2026: người dùng mở là thấy nút Đăng nhập Google, không phải gõ `setx`.
  - Hai bản một trang (`--chi-ra-soat`, `--chi-doi-ten`) luôn `local`, bỏ qua `--che-do`; bản `--khong-ocr` theo `--che-do` như bản đầy đủ.
- **Không có trang Quản trị (nhóm Kho Drive)**: `api/trang.py` không đưa trang vào danh sách và không gắn router (file router cũng không vào gói), `kho_ui.la_quan_tri()` luôn `False`, kể cả máy có token kho. Gõ thẳng địa chỉ `/quan_tri` (hay đường dẫn cũ `/quan_tri_kho`) ra trang "404 · Không có trang này", mọi lời gọi `/api/quan-tri-kho/*` trả 404.
- **Không có trang Quản trị** (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm"): `api/trang.py` (`TRANG_QUAN_TRI`) không đưa trang vào danh sách và không gắn router `quan_tri_dia_ban` — mọi lời gọi `/api/quan-tri-dia-ban/*` (tạo địa bàn, lưu danh sách thôn, sửa tên / mã xã, quy đổi tờ, địa chỉ 2 cấp, cất địa bàn) trả 404 — riêng danh sách đã làm chọn ở ô Tổng hợp thửa đã xử lý của Bước 1 (`PUT /api/luong-excel/da-lam`, có ở gói, 13/11/2026); file router và `ui/core/quan_tri_dia_ban.py` không vào gói; chunk của trang trong bản dựng Vue của gói là vỏ rỗng nên mã trang không đi kèm (gõ thẳng `/quan_tri` ra trang "404 · Không có trang này"). Cấu hình địa bàn đi kèm gói — mục 7d. Người dùng chỉ chọn địa bàn / thôn ở ô Địa bàn làm việc đầu trang; câu nhắc khai báo đổi thành "nhờ quản trị viên … rồi gửi lại bản cài" (`config.cau_khai_dia_ban`).
- **Trang Quản trị máy chủ trung tâm thì có** (16/11/2026, người dùng chọn "Có, kèm (b)"): gói vẫn có trang **Quản trị** nhưng chỉ các mục máy chủ trung tâm — Người dùng, Thiết bị, Nhật ký, Địa chỉ máy chủ — và chỉ hiện khi Gmail đang đăng nhập app Bá Nin là quản trị viên của máy chủ trung tâm. Đó là trang riêng `pages/quan_tri_trung_tam.vue` (`/quan_tri_trung_tam`, vỏ thêm phía trình duyệt — `api/quan-tri-trung-tam.ts`), chunk `quan_tri_trung_tam-*.js` không bị thay; `bo_trang_quan_tri_web` dừng đóng gói nếu thiếu chunk đó (`TRANG_GIU_WEB`). Phần quản trị địa bàn / kho / bản đồ / đóng gói vẫn bỏ như trên ([app-windows.md](app-windows.md) mục 5f).
- **Không quản lý bản đồ** (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào http://127.0.0.1:8501/quan_tri luôn", chốt chỉ quản trị viên): bộ bản đồ, tải file .dgn và đọc bằng MicroStation là mục Bộ bản đồ của trang Quản trị ([giao-dien.md](giao-dien.md) mục 2.7) — gói không có router `quan_tri_ban_do` (`/api/quan-tri-ban-do/*` và các tuyến cũ `/api/ban-do/bo`, `/api/ban-do/doc`, `/api/ban-do/tai-len`… trả 404) và không có `xuat_ban_do_ngam.bat`. Trang **Bản đồ** của gói chỉ xem tờ và quy chủ (router `ban_do.py` vẫn gắn); chưa có bộ / chưa có tờ thì trang ghi "Nhờ quản trị viên đọc bản đồ của địa bàn rồi tải lại trang.". Quản trị viên đọc bản đồ ở máy chạy mã nguồn rồi đưa tờ lên kho (chế độ kho: đọc xong tờ tự lên kho; chế độ máy: chép `data/<địa bàn>/ban_do/` sang máy người dùng).
- **Trang Hỏi đáp** ẩn các câu `huong_dan.CAU_QUAN_TRI` (gồm ba câu về tải / đọc .dgn) và hai đoạn chỉ cho quản trị của Hướng dẫn chi tiết mục 3b: "Máy quản trị — nhóm Kho Drive của trang Quản trị" và "Quản trị viên — bộ bản đồ trên kho".

Lên bản mới: giải nén đè lên `C:\BaNin`. Hai thư mục `.secrets\` và `data\` trên máy được giữ nguyên. Máy có app Bá Nin (đăng nhập máy chủ trung tâm) thì bấm **Cập nhật** trong app: app làm đúng việc đó. Quản trị phát gói lên máy chủ bằng `trung_tam/trien_khai/phat_hanh_goi.py` ([app-windows.md](app-windows.md) mục 5e, từ 15/11/2026; gói Mac không có đường này). Bản Streamlit cũ để lại `.streamlit\`, `ui\views\`, `ui\trang\`, `ui\app.py` (vỏ vài dòng): máy chủ mới không đọc chúng, xóa hay để đều được.

---

## 2. Máy dựng cần gì

- **Python 3.13**, chính bản sẽ kèm gói, vì `.pyd` chỉ chạy trên đúng 3.13. Đã kiểm với 3.13.14.
- **Visual Studio 2022 trở lên có bộ C++ x64**: Community, hoặc Build Tools với "Desktop development with C++".
  - Nuitka 4.3.1 chưa tự dò được MSVC 14.5x của VS 2026, nên `dong_goi.py` lấy biến môi trường của `vcvars64.bat` (tìm qua `vswhere`) rồi mới gọi Nuitka.
  - Log biên dịch có cảnh báo SCons `No versions of the MSVC compiler were found` là bình thường: Nuitka vẫn dùng `cl.exe` từ môi trường đó.
- **Nuitka**: `pip install -r dong_goi/requirements.txt` (ghim `nuitka==4.3.1`).
- `.secrets/google_client.json`, hoặc truyền đường dẫn qua `--google-client`.
- Mạng: bước kèm Python cài thư viện từ PyPI (hoặc bộ nhớ đệm pip).

---

## 3. Dựng gói

```bash
python -X utf8 dong_goi/dong_goi.py
```

Hoặc trên giao diện (14/11/2026): trang **Quản trị**, mục **Đóng gói** (`/quan_tri/dong_goi`, chỉ bản chạy mã nguồn) — chọn loại gói, chế độ của gói (Máy / Kho Drive — chỉ bản Đầy đủ và Không OCR), địa bàn kèm, số lần biên dịch cùng lúc, cho dựng khi còn sửa chưa commit, rồi bấm **Đóng gói**: máy chủ giao diện chạy đúng lệnh trên ở thư mục dự án, trang hiện bước, nhật ký, nút Dừng và bảng gói trong `dist/` (tải về, mở thư mục) — [giao-dien.md](giao-dien.md) mục 2.8. Chạy riêng, không chặn các bước khác. Router của mục này (`ui/api/routers/quan_tri_dong_goi.py`) thuộc `QUAN_TRI` nên không vào gói; bước kiểm máy chủ của gói đòi `/api/quan-tri-dong-goi` trả 404.

Tham số:
- `--chua-commit`: cho dựng khi cây git còn sửa chưa commit (`PHIEN_BAN.txt` ghi rõ). Mặc định không cho, để gói ứng đúng một commit.
- `--google-client PATH`: đường dẫn client OAuth, nếu không nằm ở `.secrets/google_client.json`.
- `--thu-muc DIR`: thư mục dựng. Mặc định `.dong_goi\` trong thư mục dự án (git bỏ qua; trước 13/11/2026 là `C:\GTDD_DONG_GOI`). Đường dẫn có dấu như "Bá Nin" thì mọi bước đi qua **tên ngắn 8.3** của thư mục dựng (`dong_goi.duong_ngan`, ví dụ `C:\Users\…\Desktop\BNINLA~1\.dong_goi`), nên MSVC và Nuitka chỉ thấy đường dẫn không dấu; ổ không tạo tên ngắn 8.3 thì phải truyền một đường dẫn không dấu. (Thử 13/11/2026: Nuitka 4.3.1 biên dịch module nhỏ được cả qua đường dài có dấu, nhưng gói vẫn dựng qua tên ngắn cho chắc.) Mỗi lần dựng lại `BaNin/`, `thu_test/`, `log/` bên trong.
- `--song-song N`: số module biên dịch cùng lúc, mặc định 4.
- `--che-do may|drive`: chế độ kho của gói (14/11/2026, mục 1). Mặc định `may` — làm trên `data\` của máy nhận, có Lưu vào hồ sơ (Nhập đơn), Tiến độ, Báo cáo ngày; `drive` — kho chung Google Drive, người dùng đăng nhập Gmail. Bản `--chi-ra-soat` / `--chi-doi-ten` luôn chế độ máy. Bước kiểm [7]: Python của gói (không đặt `KHO_BACKEND`) phải thấy `config.GOI_CHE_DO_MAY` và `kho.che_do()` đúng chế độ đã chọn; gói chế độ máy chạy thử máy chủ giao diện **không đặt** `KHO_BACKEND` và đòi `/api/he-thong/khoi-dong` báo `che_do_kho` = `local` (gói kho Drive vẫn chạy thử với `KHO_BACKEND=local` — không đăng nhập Google được). Dòng dấu ghi trước bộ test: bộ test trên cây biên dịch chạy với gói chế độ máy như máy nhận.
- `--chi-ra-soat`: dựng bản chỉ Rà soát OCR, đọc dữ liệu trên máy (mục 7).
- `--chi-doi-ten`: dựng bản chỉ trang Đổi tên theo mã GCN (mục 7b).
- `--khong-ocr`: dựng bản đầy đủ trừ trang Đổi tên theo mã GCN và Bước 4, vẫn có Bước 5 (mục 7c). Chỉ dùng một trong ba tham số `--chi-ra-soat` / `--chi-doi-ten` / `--khong-ocr`.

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

1. **Chép file theo git** (`git ls-files`), trừ phần quản trị và `kho_thu_*.py` (`dong_goi.BO_QUA`). Cây git có sửa chưa commit thì dừng, trừ khi có `--chua-commit`.
2. **Bản dựng giao diện.** Chỉ `ui/web/dist/` vào gói (`dong_goi.WEB_DIST`), chép từ đĩa — nguồn `ui/web/src`, `package.json`… không vào. Trước khi chép, `kiem_dist` so **dấu nguồn**: `npm run build` ghi `dist/dau_nguon.txt` = SHA-256 của `src/**`, `index.html`, `vite.config.ts`, `package-lock.json` (`ui/web/dau-nguon.mjs`), `dong_goi.dau_nguon_web` tính lại cùng cách trên cây mã; thiếu `dist`, thiếu dấu hay lệch (nguồn sửa sau lần dựng) thì dừng với câu "dựng lại: cd ui/web ; npm ci ; npm run build". (Đến 11/2026 bước này biến trang Streamlit thành hàm `ve()` — đã bỏ cùng Streamlit.)
3. **Biên dịch** bằng `nuitka --module --nofollow-imports --python-flag=no_docstrings --no-pyi-file`. File `.pyd` nằm đúng chỗ file gốc:
   - Thư mục có `__init__.py` (`scripts/ocr`, `kho`, `ban_do`, `may_chu`, `ui/core`, `ui/api`) biên dịch **cả gói** thành `<gói>.pyd`. Module con có `__file__` "ảo" đúng đường dẫn cũ, nên `ROOT`, `PROJECT_ROOT` vẫn đúng. Riêng `__init__.py` không biên dịch được một mình.
   - Module cấp cao trong `scripts/` biên dịch **từng file**.
   - **Tên bắt đầu bằng số** (`0_kiem_tra` … `5_export_ocr_report`) làm Nuitka sinh mã C sai, nên được biên dịch dưới tên `_m_<tên>`.
   - Docstring bị xóa khỏi bản biên dịch. Không có file `.pyi`, vì file đó lộ tên hàm và tham số.
4. **Vỏ script.**
   - Script có khối `__main__` được chạy bằng đường dẫn (bộ chạy giao diện, `chay_tren_kho.py`, Task Scheduler) nên giữ file vỏ cùng tên. Vỏ nạp module đã biên dịch rồi gọi `main()`.
   - Python nạp `.pyd` trước `.py` cùng tên, nên `import bao_cao_ngay` vẫn ra bản biên dịch.
   - Script tên bắt đầu bằng số không có `.pyd` cùng tên: vỏ tự thay mình trong `sys.modules` bằng module `_m_<tên>`.
   - Mọi `.py` khác bị xóa. `dong_goi.kiem_vo` dừng dựng nếu còn `.py` dài quá 12 dòng hoặc có `def` / `class`.
5. **Kèm Python.** Chép bản Python đang chạy (kể cả `tcl/`: thiếu nó thì tkinter báo "Can't find a usable init.tcl" và nút **Chọn thư mục** không mở hộp thoại — gặp ở gói 10/11/2026; bước kiểm mở thử `tkinter.Tk()` bằng Python của gói), chạy `ensurepip`, cài thư viện với `pip freeze` của máy dựng làm constraints (`onnxruntime` đổi thành `onnxruntime-directml` — đọc bằng GPU; bước kiểm thấy `DmlExecutionProvider`).
6. **Kiểm** trên bản sao `thu_test/`: đúng nội dung gói (kể cả `PHIEN_BAN.txt`), cộng `tests/`, `docs/`… theo git. Mã không phát (quản trị, `kho_thu_*`) và app riêng `ba-nin-quet/` (Bá Nin Quét) không chép vào đây.
   - Python của gói nạp được mọi module và mọi module đều là bản biên dịch.
   - `0_kiem_tra.py --help` chạy được.
   - **Cả bộ `tests/` chạy trên cây đã biên dịch**, trừ:
     - `test_nap_lai.py`: sửa file `.py` rồi nạp lại không áp dụng cho `.pyd`;
     - `test_dong_goi.py`: file này kiểm quy ước trên mã nguồn;
     - test của phần không phát: `tests/conftest.py` thấy `PHIEN_BAN.txt` thì bỏ `test_quan_tri_kho.py`, `test_kho_chuyen.py` và mọi test gắn nhãn `@pytest.mark.ngoai_goi`;
     - test kiểm trên mã nguồn, gắn nhãn `@pytest.mark.ma_nguon`: đọc chữ trong file `.py` (quét CSS, nhãn nút, mã chết, `requirements`), `inspect.getsource`, nạp lại code, móc vào hàm nội bộ của script chạy ở tiến trình con. Trên bản đóng gói `.py` chỉ còn vỏ nên các test này bỏ qua (lần dựng 29/10/2026 đỏ 18 ca vì chưa gắn nhãn).
   - **Python của gói chạy thật máy chủ giao diện** (`dong_goi.kiem_may_chu`): `scripts/may_chu_giao_dien.py --cong 8597` trên một cây dữ liệu rỗng (`du_lieu_thu/`), chờ `/api/he-thong/suc-khoe` có dấu `gtdd-giao-dien`, `GET /` ra `index.html` của SPA, `/api/he-thong/khoi-dong` trả đúng danh sách trang của bản (bản đầy đủ: không có trang Quản trị; bản một trang: đúng một trang) và `ban_phat_hanh`, `/api/quan-tri-kho/trang-thai` trả 404; xong thì tắt. Bộ test chạy bằng Python của máy dựng nên không bắt được gói thiếu `uvicorn` hay bản dựng web — bước này bắt.
7. **Nén** `BaNin/` thành `dist/BaNin_<ngày>_<commit>.zip`.

Muốn đóng gói được, mã phải theo vài quy ước: [bao-tri.md](bao-tri.md) mục 8. `tests/test_dong_goi.py` kiểm các quy ước này ngay trên máy dev.

---

## 5. Mức bảo vệ

- Người dùng không đọc hay sửa được logic. Muốn hiểu phải dịch ngược mã máy, rất tốn công.
- **Chuỗi chữ và tên hàm vẫn trích ra được** từ `.pyd`: thông báo, tên cột, Gmail kho, ID thư mục gốc, tên hàm. Các giá trị này không phải bí mật. Docstring và chú thích thì không còn: đã kiểm trên bản dựng 28/10/2026.
- `.secrets/google_client.json` đi kèm gói. Với client loại Desktop, Google không coi đây là bí mật.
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
| `Máy chủ giao diện của gói thoát …` / `… không lên sau 120 giây` / `… bản đầy đủ phải …` / `… còn tuyến Quản trị kho` | Đọc `.dong_goi\du_lieu_thu\may_chu.log`: thường thiếu thư viện trong `requirements.txt` (`uvicorn`, `python-multipart`), cổng 8597 đang bận, hoặc `api/trang.py` gắn nhầm router |
| Bộ test trên cây đã biên dịch dừng giữa chừng với `Windows fatal exception: access violation` | Lỗi của Nuitka trong mã đã biên dịch (không có ở mã nguồn). Gặp 11/11/2026: `dict.fromkeys(<biểu thức sinh>)` mà biểu thức sinh ném lỗi → sập cả tiến trình; đã đổi mọi chỗ sang `dict.fromkeys([...])` và có test canh ([bao-tri.md](bao-tri.md) mục 8). Dòng traceback đầu tiên chỉ hàm bị sập: dựng thử một module nhỏ cùng mẫu bằng Nuitka để khoanh, rồi viết lại mẫu đó |
| `tests/ hỏng trên cây đã biên dịch` | Đọc `.dong_goi\log\pytest.log`. Test chạy được trên mã nguồn mà hỏng ở đây là do mã dựa vào file `.py` (nạp theo đường dẫn, đọc `__doc__`…) |
| `Bản chỉ Rà soát OCR không nhận dấu trong PHIEN_BAN.txt` (`--chi-ra-soat`) | `dong_goi.DAU_CHI_RA_SOAT` và `config.DAU_CHI_RA_SOAT` phải cùng chữ (`tests/test_dong_goi.py` báo sớm), hoặc `config.CHI_RA_SOAT` / `kho.che_do` bị sửa mất nhánh bản này |
| `Bản chỉ Đổi tên theo mã GCN không nhận dấu trong PHIEN_BAN.txt` (`--chi-doi-ten`) | `dong_goi.DAU_CHI_DOI_TEN` và `config.DAU_CHI_DOI_TEN` phải cùng chữ (`tests/test_dong_goi.py` báo trước) | Sửa cho hai hằng giống nhau rồi dựng lại |
| `Bản không chạy OCR không nhận dấu trong PHIEN_BAN.txt` (`--khong-ocr`) | `dong_goi.DAU_KHONG_OCR` và `config.DAU_KHONG_OCR` phải cùng chữ (`tests/test_dong_goi.py::test_ban_khong_ocr` báo trước), hoặc `commands.buoc_cua` bị sửa mất nhánh bỏ Bước 4 |
| `Máy chủ giao diện của gói: bản không chạy OCR phải không có trang Đổi tên theo mã GCN và vẫn có trang Chạy bước OCR …` (`--khong-ocr`) | `api/trang.ma_trong_ban` bị sửa mất nhánh `config.KHONG_OCR`, hoặc trang Chạy bước OCR (mã `luong_ocr`) bị bỏ khỏi danh sách trang |
| Bước 7 in `… pytest không thoát sau 90 phút, đã dừng` hoặc dừng với `pytest quá 90 phút chưa xong` | Bộ test trên cây biên dịch treo (`dong_goi.chay_test`, `GIO_TEST_TOI_DA`): dòng đầu là mọi test đã qua nhưng tiến trình không thoát — gói vẫn được nén; dòng sau là chưa chạy xong | Dòng sau: xem `log/pytest.log`, chạy riêng `pytest tests -x` trong `thu_test/` để tìm test treo |

---

## 7. Bản chỉ Rà soát OCR

Cho máy chỉ làm việc rà soát kết quả OCR (01/11/2026): không đăng nhập Google, đọc và ghi dữ liệu trên chính máy đó.

```bash
python -X utf8 dong_goi/dong_goi.py --chi-ra-soat
```

Ra `dist/BaNin_RaSoat_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin_RaSoat/` nên giải nén vào `C:\` được `C:\BaNin_RaSoat`, không đè bản đầy đủ `C:\BaNin` nếu máy có cả hai.

Khác bản đầy đủ:
- Mã biên dịch như nhau. Gói không kèm `.secrets/google_client.json` (file `xuat_ban_do_ngam.bat` từ 13/11/2026 không vào gói nào — mục 1; hằng `dong_goi.BO_QUA_RA_SOAT` đã bỏ).
- `PHIEN_BAN.txt` thêm dòng `Bản: chỉ Rà soát OCR …` (`dong_goi.DAU_CHI_RA_SOAT`) → `config.CHI_RA_SOAT` bật:
  - app chỉ có trang **Rà soát OCR** (máy chủ chỉ gắn router của trang này — `api/trang.py`); không có Hỏi đáp (hướng dẫn ngắn ở nút **?** trên trang);
  - chế độ kho luôn `local` (`kho.che_do`), kể cả máy còn `KHO_BACKEND=drive` hay `data/cau_hinh.json["kho"]` từ bản cài trước;
  - khung Địa bàn làm việc đầu trang không có ô Thôn / TDP (trang Rà soát OCR liệt kê mọi phiên của địa bàn);
  - ô Địa bàn nhận cả thư mục `data/<tinh>/<phuong>/` chỉ có `dot/`, không cần `dau_vao/` (`config.liet_ke_dia_ban`);
  - chưa có địa bàn hay chưa có phiên thì trang chỉ đúng thư mục cần chép phiên vào.
- Máy rà soát không cần LibreOffice (bảng `ra_soat*.xlsx` ghi bằng openpyxl), không cần 9router hay khóa OCR.

Cách dùng:
1. Máy chạy OCR, sau khi Bước 4 xong: chép thư mục phiên `data\<tỉnh>\<phường>\dot\<mã phiên>\` (bảng `ra_soat*.xlsx`, `tong_ket.json`, `manifest.json`, `ho_so\` có bản sao PDF và JSON hồ sơ — trang Rà soát dựng ảnh từ PDF; không cần `log\`, `bao_cao\`, `sao_luu\`, `_cu_*`). Phiên OCR trước 07/11/2026 còn ảnh PNG ~8 MB/trang trong `ho_so\`: chạy `scripts/don_anh_trang.py` trước khi chép ([cac-buoc.md](cac-buoc.md) mục 5), 4 phiên Cẩm Lý từ 57 GB còn ~5 GB.
2. Máy rà soát: giải nén ZIP vào `C:\`, chép thư mục phiên vào `C:\BaNin_RaSoat\data\<tỉnh>\<phường>\dot\` (giữ nguyên tên thư mục tỉnh, phường, phiên như máy chạy OCR), bấm `C:\BaNin_RaSoat\chay_giao_dien.bat`.
3. Rà soát xong: chép `ra_soat*.xlsx` của phiên về đúng chỗ trên máy chạy OCR rồi chạy Bước 5 ở đó. Trong lúc rà soát, máy chạy OCR đừng chạy lại Bước 4 hay sửa bảng của phiên đó: chép về sẽ đè.

Người rà soát đọc `C:\BaNin_RaSoat\HUONG_DAN_SU_DUNG.md` trong gói (nguồn `dong_goi/huong_dan/BaNin_RaSoat.md`, có cả phần máy Mac).

Kiểm khi dựng: bộ test chạy trên cây biên dịch như bản đầy đủ (lúc đó `PHIEN_BAN.txt` chưa có dòng dấu, nên mọi trang đều được thử). Sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_RA_SOAT` bật và chế độ `local` khi đặt `KHO_BACKEND=drive`.


Kiểm khi dựng: bộ test chạy trên cây biên dịch như bản đầy đủ (lúc đó `PHIEN_BAN.txt` chưa có dòng dấu, nên mọi trang đều được thử). Sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_RA_SOAT` bật và chế độ `local` khi đặt `KHO_BACKEND=drive`, và máy chủ giao diện của gói chỉ trả trang Rà soát OCR.

---

## 7b. Bản chỉ Đổi tên theo mã GCN

Cho máy chỉ làm việc đổi tên PDF hồ sơ quét theo mã GCN (10/11/2026 — người dùng: "đóng gói riêng chỉ phần doi_ten_gcn"): không đăng nhập Google, không cần địa bàn, làm trên thư mục bất kỳ của máy.

```bash
python -X utf8 dong_goi/dong_goi.py --chi-doi-ten
```

Ra `dist/BaNin_DoiTen_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin_DoiTen/` nên giải nén vào `C:\` được `C:\BaNin_DoiTen`, không đè `C:\BaNin` hay `C:\BaNin_RaSoat`. Không dùng cùng `--chi-ra-soat`.

Khác bản đầy đủ:
- Mã biên dịch như nhau (cùng cách bản chỉ Rà soát OCR). Gói không kèm `.secrets/google_client.json` (`dong_goi.BO_QUA_DOI_TEN`).
- `PHIEN_BAN.txt` thêm dòng `Bản: chỉ Đổi tên theo mã GCN …` (`dong_goi.DAU_CHI_DOI_TEN`) → `config.CHI_DOI_TEN` bật:
  - app chỉ có trang **Đổi tên theo mã GCN** ([giao-dien.md](giao-dien.md) mục 3d; máy chủ chỉ gắn router của trang này); hàng đầu trang không có ô địa bàn;
  - chế độ kho luôn `local` (`kho.che_do`), kể cả máy còn `KHO_BACKEND=drive`;
  - là bản đóng gói nên bảng *Nhật ký đổi tên* và *Xem trước* không hiện cột *Nguồn mã* / *Máy đọc* (file nhật ký xlsx vẫn đủ cột).
- Máy nhận không cần LibreOffice, 9router hay khóa OCR: mã đọc bằng RapidOCR đi kèm gói (model nằm sẵn trong thư viện, chạy ngoại tuyến); công tắc *Đối chiếu bằng model OCR* tự khóa khi máy không gọi được model.
- Dòng cấu hình máy, mức gợi ý và tối đa số luồng đọc song song tính từ CPU / RAM của **máy nhận**; tốc độ đo thật ghi ở `data\_he_thong\doi_ten\toc_do_mot_nhan.json` của máy đó (gói không kèm `data/` của máy dựng).

Cách dùng: giải nén ZIP vào `C:\`, bấm `C:\BaNin_DoiTen\chay_giao_dien.bat`, làm theo `C:\BaNin_DoiTen\HUONG_DAN_SU_DUNG.md` (nguồn `dong_goi/huong_dan/BaNin_DoiTen.md`; bản đầy đủ hơn: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 5 — *Đổi tên hồ sơ quét theo mã GCN*). Card màn hình: gói cài `onnxruntime-directml` nên máy nhận có card NVIDIA / AMD / Intel tự đọc bằng GPU, không cài hay cấu hình gì (mục 1).

Kiểm khi dựng: Python của gói nạp mọi module đã biên dịch, mở được tkinter, có DirectML như bản đầy đủ; bộ test trên cây biên dịch **chỉ chạy test của trang Đổi tên và RapidOCR** (`dong_goi.TEST_CHI_DOI_TEN`: `test_doi_ten_gcn.py`, `test_doi_ten_gcn_ui.py`, `test_toa_do.py` — 11/11/2026, người dùng: "tôi chỉ cần đóng gói phần doi_ten_gcn thôi"; cả bộ mất 35–40 phút và hai lần dựng hỏng vì test của trang khác), sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.CHI_DOI_TEN` bật, `config.CHI_RA_SOAT` tắt và chế độ `local` khi đặt `KHO_BACKEND=drive`. Bộ test chờ tối đa `GIO_TEST_TOI_DA` = 90 phút (`dong_goi.chay_test`): pytest đã in dòng tổng kết toàn *passed* mà không thoát thì coi là đạt và ghi rõ, còn lại coi là hỏng — để một lần pytest treo không treo cả lần dựng.

---

## 7c. Bản không chạy OCR

Cho máy làm mọi việc của bản đầy đủ **trừ chạy OCR** (11/11/2026 — người dùng: "đóng gói 1 version có đủ, trừ doi_ten_gcn và Bước 4 — OCR hồ sơ quét. Nhất định có bước 5"): hồ sơ được OCR ở máy chạy OCR, máy cài bản này rà soát và xuất báo cáo Bước 5.

```bash
python -X utf8 dong_goi/dong_goi.py --khong-ocr
```

Ra `dist/BaNin_KhongOCR_<yyyymmdd>_<commit>.zip`, thư mục gốc `BaNin_KhongOCR/` nên giải nén vào `C:\` được `C:\BaNin_KhongOCR`, không đè `C:\BaNin`. Không dùng cùng `--chi-ra-soat` hay `--chi-doi-ten`.

Khác bản đầy đủ:
- File trong gói và mã biên dịch **như bản đầy đủ**: kèm `.secrets/google_client.json`; chế độ kho theo `--che-do` (mặc định chế độ máy, mục 1); không có phần quản trị, không quản lý bản đồ (mục 1). Script `4_ocr_processor` vẫn nằm trong gói: trang Nhập đơn (lưu đơn vào phiên) và việc thu hồi hồ sơ dùng hàm của nó.
- `PHIEN_BAN.txt` thêm dòng `Bản: không chạy OCR …` (`dong_goi.DAU_KHONG_OCR`) → `config.KHONG_OCR` bật:
  - **không có trang Đổi tên theo mã GCN** (`api/trang.ma_trong_ban`; router của trang không được gắn, gọi thẳng `/api/doi-ten-gcn/*` trả 404; gõ thẳng địa chỉ `/doi_ten_gcn` ra trang "404 · Không có trang này");
  - trang **Chạy bước OCR chỉ còn Bước 5** (`commands.buoc_cua`): thanh bước một nút, gọi thẳng Bước 4 qua `/api/luong-ocr/kiem-lenh` hay `/chay` trả 422 "Bước 4 không thuộc trang Chạy bước OCR"; chưa có phiên OCR nào xong thì Bước 5 ghi "bản này không chạy Bước 4: phiên OCR do máy chạy OCR tạo";
  - trang **Tiếp nhận hồ sơ** như bản đầy đủ: từ 16/11/2026 chỉ còn phần máy chủ trung tâm — **Chuyển vào OCR** xếp việc OCR cho máy thợ, không chạy Bước 4 ở máy này (trước đó trang trên máy của bản này có nút *Chuyển vào thư mục quét*, không xếp hàng Bước 4).
- Mọi trang khác như bản đầy đủ: Tiến độ (có tab Báo cáo ngày), Chạy bước Excel, Sổ theo dõi, Bản đồ, Nhập đơn đăng ký, Rà soát OCR, Hỏi đáp (trang Hỏi đáp vẫn còn các câu về Bước 4 và Đổi tên — việc của máy chạy OCR).

Người nhận đọc `C:\BaNin_KhongOCR\HUONG_DAN_SU_DUNG.md` trong gói (nguồn `dong_goi/huong_dan/BaNin_KhongOCR.md`).

Kiểm khi dựng: như bản đầy đủ — cả bộ test chạy trên cây biên dịch lúc `PHIEN_BAN.txt` chưa có dòng dấu (mọi trang, cả Bước 4, đều được thử). Sau đó mới ghi dòng dấu, rồi Python của gói phải thấy `config.KHONG_OCR` bật, hai cờ bản một trang tắt và `commands.buoc_cua("ocr")` chỉ còn Bước 5; máy chủ giao diện của gói phải trả đủ trang người dùng, có `luong_ocr`, không có `doi_ten_gcn` và trang Quản trị (`dong_goi.kiem_trang`).

---

## 7d. Cấu hình địa bàn kèm gói (`--dia-ban`)

Người dùng chốt 12/11/2026: bản đóng gói không có trang Quản trị, máy người dùng nhận cấu hình địa bàn **kèm sẵn trong gói** — đổi danh sách thôn, mã xã, quy đổi tờ… thì quản trị sửa ở trang Quản trị trên máy chạy mã nguồn rồi **dựng và gửi lại gói**.

- Toàn bộ cấu hình của một địa bàn là hai file `data/<tỉnh>/<xã>/dia_ban.json` (mã xã, danh sách đã làm, tên hiển thị, quy đổi tờ, địa chỉ 2 cấp) và `thon.json` (thôn, tờ bản đồ, thôn cũ) — [kien-truc.md](kien-truc.md) mục cấu hình `config.py`.
- `dong_goi.py --dia-ban <tỉnh>/<xã>[,<tỉnh>/<xã>…]` chép hai file đó của từng địa bàn vào `<gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/` (`chep_cau_hinh_dia_ban`). Bỏ trống = mọi địa bàn có trong `data/` của máy dựng; `--dia-ban khong` = không kèm; bản `--chi-doi-ten` không kèm (trang đó không cần địa bàn). Địa bàn chưa khai gì vẫn có `dia_ban.json` `{}` để máy nhận tạo được thư mục địa bàn; file JSON hỏng hay địa bàn không có trong `data/` → dừng đóng gói. `PHIEN_BAN.txt` thêm dòng `Cấu hình địa bàn kèm gói: …`.
- Máy nhận: lúc `chay_giao_dien.bat` khởi động, máy chủ giao diện của gói gọi `config.nap_cau_hinh_goi()` — tạo `data/<tỉnh>/<xã>/dau_vao/{excel, ho_so_quet, ban_do, bieu_mau_da_ky}` nếu chưa có (máy mới có ngay địa bàn, kể cả bản chỉ Rà soát OCR), ghi `dia_ban.json` / `thon.json` khi nội dung khác bản của gói (**gói luôn thắng**; giống rồi thì không ghi), tạo sẵn thư mục hồ sơ của từng thôn. Không đụng file nào khác trong `data/`; địa bàn không còn trong gói mới không bị xóa. Cửa sổ lệnh in `Cấu hình địa bàn <địa bàn> theo bản cài: …` khi có ghi.
- File Excel *danh sách đã làm* (Biểu 1) là dữ liệu thật nên **không** kèm gói: gói chỉ mang khai báo tên file, người dùng chép file vào `dau_vao/excel/` của địa bàn (thiếu file thì Bước 4 / 5 cảnh báo như trước).
- Chế độ kho Drive: danh sách địa bàn vẫn theo kho (địa bàn được chia sẻ cho Gmail); hai file cấu hình là file trên máy nên vẫn lấy theo gói.
- Bước kiểm [7]: máy chủ của gói chạy trên cây dữ liệu rỗng phải liệt kê đủ các địa bàn kèm cấu hình (`kiem_may_chu(dia_ban=…)`).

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
