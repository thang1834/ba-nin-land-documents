# Bá Nin Land Documents — xử lý dữ liệu đất đai và OCR hồ sơ quét

Bộ công cụ Python cho phường Việt Yên, chạy được cho từng tổ dân phố với bộ file riêng: từ Excel của tổ ra danh sách phân loại và sổ theo dõi, từ PDF quét GCN + CCCD ra bảng rà soát và báo cáo thu thập. Máy chỉ hỗ trợ đọc; mọi giá trị đưa vào báo cáo đều qua người rà soát theo ảnh.

- Người vận hành: [docs/HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md) — mở đầu bằng *Bắt đầu nhanh* (năm việc của một ngày làm hồ sơ quét); mục 8 Hỏi đáp cũng là tab Hỏi đáp của trang **Hỏi đáp** trên giao diện, tab Hướng dẫn chi tiết của trang đó có mục lục bên trái.
- Kỹ thuật: README này là phần cốt lõi; chi tiết trong [docs/](docs/) (mục lục ở cuối).
- App **Bá Nin Quét** (quét hồ sơ trên Mac / iPhone / Windows — Swift, C#; trước 13/11/2026 tên SmartDoc Scanner) nằm riêng trong [ba-nin-quet/](ba-nin-quet/README.md) từ 13/11/2026: tài liệu, test, cách dựng và phát hành của nó ở đó; không dùng chung mã, test hay gói đóng gói với phần Python / giao diện web dưới đây.

## Kiến trúc tổng thể

| Phần | Làm gì | Thành phần |
|---|---|---|
| **Luồng Excel đất đai** (Bước 0 → 1) | Kiểm tra → gộp/lọc/phân loại thửa, phân loại xong tự chạy Bước 2: sổ theo dõi từng thửa (xã, tờ / thửa 2 và 3 cấp; xác minh chủ, GCN; hồ sơ quét GCN/GT và đơn ĐKĐĐ đã thu). Bước 3 (đơn Word hàng loạt từ sổ) gỡ 16/11/2026 — đơn đăng ký làm từng người ở trang Nhập đơn đăng ký | `scripts/0_kiem_tra.py`, `1_process_land_data.py` (`--roi-buoc-2`), `2_gcn_tracker.py` |
| **Luồng hồ sơ quét OCR** (Bước 4 → 5) | Tiếp nhận PDF / ảnh chụp (ghép thành PDF), OCR bằng GPT qua 9router (Tesseract đang tắt), ghép GT ↔ GCN → bảng rà soát `ra_soat.xlsx` → báo cáo theo mẫu Excel BIEU 01 và quy định nhập `cachnhap.txt` (05/11/2026; từng thôn hoặc gom cả xã), tính lại công thức bằng LibreOffice và kiểm, tự đánh dấu *Đã thu GCN* trong sổ theo dõi. Đơn đăng ký đất đai đã ký + CCCD của thửa **chưa có GCN** đi nhánh riêng `--loai ddk` (05/11/2026): mỗi hồ sơ một thư mục con trong `dau_vao/bieu_mau_da_ky/<thôn>/`, máy đọc tờ / thửa trên đơn, đặt mã `CHUACOGIAY_<mã xã>_<tờ>_<thửa>`, phiên `ddk_<thôn>`, BIEU 01 *Loại 5*, file xuất `<C>-GCN.pdf` / `<C>-GT.pdf` | `scripts/4_ocr_processor.py`, `5_export_ocr_report.py`, `scripts/ocr/` (`don_dkdd.py` cho đơn), `danh_gia_ocr.py` (chấm điểm theo bộ chuẩn) |
| **Tiếp nhận hồ sơ từ điện thoại** (qua máy chủ trung tâm) | Điện thoại cài app **Bá Nin Quét** (Android) ghép với máy chủ trung tâm bằng mã QR một lần (nút **Ghép điện thoại** ở trang Tiếp nhận hồ sơ / Nhập đơn đăng ký, trong app Bá Nin đã đăng nhập), chụp GCN / GT và gửi qua Internet — không cần máy tính bật, không cần cùng Wi-Fi; máy chủ chuẩn hóa ảnh, đọc mã bìa bằng RapidOCR, kiểm lô; trang **Tiếp nhận hồ sơ** kiểm / sửa mã, sửa trang, thu hồi, rồi **Chuyển vào OCR** (máy chủ ghép PDF, xếp việc OCR mỗi thôn cho máy thợ). Chế độ tripod (điện thoại trên giá, máy tính bấm chụp F8 / F9) và chụp CCCD / ký cho đơn cũng qua máy chủ trung tâm. Máy chủ tiếp nhận LAN cổng 8510 (09/11/2026, máy này làm máy chủ trong Wi-Fi, ghép PIN, trang web điện thoại) đã bỏ 16/11/2026 | `trung_tam/tiep_nhan.py`, `trung_tam/routers/tiep_nhan.py`, `trung_tam/routers/tripod.py`, `scripts/may_chu/` (mô-đun dùng chung: ảnh, đọc mã, kiểm lô, nắn 4 góc, cắt thẻ CCCD…), `ui/web/src/components/tiep_nhan/` |
| **Nhập đơn đăng ký** (10/11/2026) | Gõ thông tin người kê khai và thửa đất trên giao diện (Kính gửi, địa danh dòng ký theo địa bàn đang làm, ngày làm đơn là hôm nay — không phải nhập; địa chỉ chọn theo thôn, loại đất chọn một hay nhiều mã — "ODT+CLN" — hoặc gõ tay, thời điểm sử dụng gõ năm hoặc chọn ngày, giấy tờ nộp kèm mặc định CCCD), máy điền vào ba mẫu Word (`data/templates/word/`, hàm điền ở `scripts/don_word.py`) rồi in ngay từ trình duyệt (khổ A4) cho người dân ký thay cho viết tay; tải được file Word. Ảnh CCCD hai mặt + chữ ký (chọn file trên máy, hoặc chụp / ký trên điện thoại Bá Nin Quét qua máy chủ trung tâm): tự điền họ tên, số CCCD (mã QR trên thẻ), in kèm chữ ký và trang CCCD đúng cỡ, **Xuất file** (Word hoặc PDF — PDF gộp đơn + CCCD), **Lưu vào hồ sơ** thành hồ sơ đơn ĐKĐĐ chưa có GCN cho Bước 4  (trên giao diện mới các nút này chưa nối — phiên riêng) | `ui/api/routers/nhap_don.py`, `ui/core/don_dang_ky.py`, `scripts/don_word.py` |
| **Đổi tên PDF hồ sơ quét theo mã GCN** (thí điểm 10/11/2026) | Trang rời **Đổi tên theo mã GCN**: chọn một thư mục; máy quét mọi trang của từng PDF để tìm bìa GCN (GCN ở đầu / giữa / cuối file) và đọc số phát hành bằng RapidOCR (offline), tùy chọn (tắt sẵn, để so sánh) cho model OCR đọc lại **riêng ảnh cắt dòng mã**; người xem ảnh mã cạnh mã đề xuất, sửa / tick rồi đổi tên thành `<Mã>.pdf` (bật *Nối -GCN vào tên* thì `<Mã>-GCN.pdf`; không ghi đè); file có từ hai GCN (13/11/2026) thì mỗi GCN một dòng, cắt riêng các trang GCN thành `<Mã>.pdf`, file gốc tách đủ thì chuyển vào `_goc`; mỗi lần bấm đổi / tách ghi một file nhật ký riêng `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx`, mỗi lượt đọc mã một file `nhat_ky_doc_ma_<ngày>_<giờ>.xlsx` trong thư mục; đọc song song nhiều luồng theo gợi ý từ CPU / RAM của máy. Chưa nối vào Bước 0 / Bước 4 | `scripts/doi_ten_gcn.py`, `ui/api/routers/doi_ten_gcn.py` |
| **Bản đồ** | Đọc bản đồ địa chính .dgn qua MicroStation V8i (COM) ra JSON từng tờ — quản trị viên thêm bộ, tải .dgn và đọc ở trang Quản trị, mục Bộ bản đồ; trang Bản đồ (chỉ xem và quy chủ) tô màu theo Bước 1, cập nhật từ thực địa, chồng lớp so sánh các bộ bản đồ (mỗi xã cũ một bộ) | `scripts/xuat_ban_do.py`, `scripts/ban_do/`, `ui/core/ban_do.py`, `ui/api/routers/ban_do.py`, `quan_tri_ban_do.py` |
| **Báo cáo ngày** | File BÁO CÁO CÔNG VIỆC tự tạo theo mẫu trong code (sheet TỔNG HỢP + mỗi thôn / TDP một sheet sáu dòng loại đất), ghi số lũy kế hôm nay của từng thôn theo tờ bản đồ; phân khai và số đã bàn giao VPĐK nhập tay trên giao diện; lịch 2 giờ/lần | `scripts/bao_cao_ngay.py` |
| **Tiến độ** | Trang tổng quan: tiến độ mọi địa bàn và từng thôn (đã OCR, đã kiểm, báo cáo, Đã thu GCN theo sổ), việc tiếp theo, biểu đồ tuần / tháng; chụp mốc mỗi ngày cho số không có giờ | `ui/api/routers/tien_do.py`, `ui/core/tien_do.py` |
| **Tình trạng toàn trình** | Bước nào xong, còn thiếu trường gì, lệnh cho bước tiếp | `scripts/tinh_trang.py` |
| **Kho dữ liệu chung** | Google Drive + Google Sheets: một Gmail kho sở hữu mọi file, mỗi người đăng nhập Gmail của mình, bộ chạy kéo về – chạy – đẩy lên – kiểm, nhiều máy cùng một phiên OCR; bật bằng `KHO_BACKEND=drive` | `scripts/kho/`, `chay_tren_kho.py`, `kho_*.py`, `ui/core/kho_ui.py` |
| **Giao diện web cục bộ** | Máy chủ FastAPI một tiến trình uvicorn, chỉ 127.0.0.1:8501 (`/api/*` JSON) + SPA Vue 3 / Nuxt UI dựng sẵn (thay Streamlit từ 11/2026); mười một trang ở bản chạy từ mã nguồn, gom theo luồng (Tiến độ, có tab Báo cáo ngày — Chạy bước Excel, Sổ theo dõi, Bản đồ — Nhập đơn đăng ký, Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy bước OCR, Rà soát OCR — Quản trị (`/quan_tri`): giao diện quản trị riêng (thanh bên riêng với các mục Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Bộ bản đồ, Tờ bản đồ và nhóm Kho Drive — quản trị kho cho các máy dùng chế độ kho, dùng được cả khi máy quản trị chạy chế độ máy; bảng chỉ đọc, sửa qua cột thao tác) để khai báo địa bàn, thôn, tờ bản đồ, quản lý bộ bản đồ (tải / đọc .dgn) và quản trị kho, chỉ quản trị viên dùng, bản đóng gói gửi người dùng không có (chọn địa bàn / thôn đang làm ở ô Địa bàn làm việc đầu mỗi trang) — Hỏi đáp; chế độ kho thêm trang Quản trị (nhóm Kho Drive) cho máy quản trị); chỉ gọi lại đúng các script trên; mọi chốt an toàn (đổi địa bàn ở tab khác → 409, đang chạy việc → 423) nằm ở máy chủ | `scripts/may_chu_giao_dien.py`, `ui/api/` (routers theo trang), `ui/web/` (`src/` nguồn, `dist/` bản dựng), `ui/core/` |

Dữ liệu tổ chức theo **địa bàn** (`data/<tỉnh>/<phường>/`) rồi **phiên** (`dot/<mã phiên>/`): Bước 1 (kèm Bước 2) một phiên cho mỗi tổ dân phố — sổ theo dõi dùng chung cả địa bàn, Bước 4–5 một phiên lâu dài `dot/ocr_<đơn vị>` cho mỗi thôn / tổ (đơn ĐKĐĐ chưa có GCN: `dot/ddk_<thôn>` riêng; danh sách thôn của địa bàn ở `thon.json`, mã xã ở `dia_ban.json` — quản trị viên khai ở trang Quản trị) — hồ sơ tải thêm dần vào cùng phiên. Chi tiết: [docs/kien-truc.md](docs/kien-truc.md).

## Cài đặt nhanh (Windows)

```bash
pip install -r requirements.txt -c constraints.txt
```

- Luôn chạy với `python -X utf8` (console Windows mặc định cp1252).
- **LibreOffice** (`C:\Program Files\LibreOffice\program\soffice.exe`): tính lại công thức báo cáo, đọc .xls/.ods.
- **MicroStation V8i**: chỉ để đọc .dgn (trang Quản trị, mục Bộ bản đồ — máy quản trị viên); không có thì các phần khác vẫn chạy, tờ đã đọc vẫn xem được ở trang Bản đồ.
- **Node 24 + npm 11**: chỉ khi sửa giao diện Vue (`cd ui/web ; npm ci ; npm run build`); chạy giao diện không cần — bản dựng `ui/web/dist` có sẵn trong kho mã (từ 12/11/2026 do workflow `dung-dist.yml` tự dựng và commit sau mỗi lần gộp vào `main`).
- **9router** chạy trên máy OCR (`http://localhost:20128`); khóa đặt trong `.secrets/khoa_api.env` một dòng `NINE_ROUTER_API_KEY=<khóa>` (hoặc `setx`). OCR chỉ chạy ở máy có 9router; Tesseract đang tắt.
- **GPU** (tùy chọn): thay `onnxruntime` bằng `onnxruntime-directml` (card bất kỳ, gói phát hành có sẵn) hoặc `onnxruntime-gpu[cuda,cudnn]` (NVIDIA) thì RapidOCR (tọa độ ô, đọc mã GCN) chạy GPU, CPU nhẹ hẳn; không có thì chạy CPU, dùng tối đa nửa số luồng CPU. Có gói GPU mà thiếu thư viện CUDA / cuDNN thì log báo `⚠ RapidOCR: máy có gói GPU … nhưng onnxruntime đang chạy CPU` kèm cách cài, không lùi về CPU âm thầm (11/11/2026) ([docs/cai-dat.md](docs/cai-dat.md)).
- Sau khi clone: mở trang Quản trị của giao diện (mục Quản trị ở thanh bên), thêm tỉnh ở mục Tỉnh / thành phố rồi tạo địa bàn bằng nút Thêm xã / phường, đặt file đầu vào vào `data/<tỉnh>/<phường>/dau_vao/`. `.secrets/` và `data/` không nằm trong kho mã.

Đầy đủ (Tesseract tùy chọn, client OAuth của kho): [docs/cai-dat.md](docs/cai-dat.md).

Phát cho máy khác **không kèm mã nguồn** (mã biên dịch bằng Nuitka, kèm Python; máy nhận chỉ cần LibreOffice, giải nén vào `C:\` rồi bấm `C:\BaNin\chay_giao_dien.bat`):

```bash
python -X utf8 dong_goi/dong_goi.py
```

Hoặc trên giao diện: trang Quản trị, mục **Đóng gói** (chọn loại gói, chế độ của gói, địa bàn kèm; xem nhật ký, dừng, tải gói — [docs/giao-dien.md](docs/giao-dien.md) mục 2.8). Ra `dist/BaNin_<ngày>_<commit>.zip`: bản phát hành cho người dùng — đủ mọi trang, **không kèm OCR** (Bước 4 và Đổi tên theo mã GCN chạy ở máy chủ trung tâm), phần quản trị chỉ hiện và chỉ dùng được với Gmail đăng nhập app Bá Nin là quản trị viên (trừ mục Đóng gói), mặc định chạy chế độ máy; giao diện là bản dựng `ui/web/dist` có sẵn trong git (máy dựng không cần Node). Máy dựng cần Visual Studio có bộ C++ và `pip install -r dong_goi/requirements.txt`: [docs/dong-goi.md](docs/dong-goi.md). Thêm `--chi-ra-soat` thì ra `dist/BaNin_RaSoat_<ngày>_<commit>.zip`: bản chỉ có trang Rà soát OCR, đọc `data/` trên máy, không kho Drive (docs/dong-goi.md mục 7); `--chi-doi-ten` → `dist/BaNin_DoiTen_<ngày>_<commit>.zip`, chỉ trang Đổi tên theo mã GCN (mục 7b); bản `--khong-ocr` cũ đã bỏ 16/11/2026 — gói mặc định thay nó (mục 7c). Máy Mac: dựng bản này trên Mac (`python3.13 -X utf8 dong_goi/dong_goi.py --chi-ra-soat`) → `dist/BaNin_RaSoat_mac_<ngày>_<commit>.zip`, gói không kèm Python, `chay_giao_dien.command` tự cài lần đầu (mục 8).

## Chạy nhanh

Giao diện web (khuyến nghị):

```bash
chay_giao_dien.bat
```

Menu (08/11/2026; mũi tên ↑↓ + Enter, hoặc phím 1–3): **1** mở trình duyệt, giữ cửa sổ đen (đóng cửa sổ = tắt); **2** ẩn vào khay hệ thống — máy chủ giao diện chạy ngầm, biểu tượng ở khay (chuột phải: Mở giao diện / Mở nhật ký / Thoát; Thoát tắt luôn việc đang chạy), nhật ký thay cho cửa sổ đen ở `data/_he_thong/log_giao_dien/khay.log` (hai lần chạy trước: `khay.1.log`, `khay.2.log`); **3** thoát. Lỗi không lường trước hiện kèm **mã lỗi** 6 ký tự; khối traceback cùng mã ghi nối vào `data/_he_thong/log_giao_dien/loi_giao_dien.log` ở cả hai chế độ ([docs/loi-thuong-gap.md](docs/loi-thuong-gap.md)). Cả hai cách chạy máy chủ giao diện `scripts/may_chu_giao_dien.py --cong 8501` (kiểm trước: có `fastapi` / `uvicorn` / `python-multipart` và bản dựng `ui/web/dist`) và tự mở trình duyệt khi `/api/he-thong/suc-khoe` trả lời. Phần khay là PowerShell nhúng trong chính file `.bat` (cmd gọi powershell đọc lại file), không cần thư viện thêm. Chọn **2** lần đầu thì tự bật **Khởi động cùng Windows** (09/11/2026): shortcut `Bá Nin Land Documents.lnk` trong thư mục Startup của người dùng chạy `conhost --headless chay_giao_dien.bat khay` → sau khi đăng nhập Windows giao diện tự lên ở khay, không cửa sổ, không tự mở trình duyệt (bấm đúp biểu tượng để mở); bật / tắt bằng mục cùng tên trong menu chuột phải biểu tượng khay (Thoát không tắt đăng ký).

Từ 09/11 đến 16/11/2026 cả hai chế độ còn chạy kèm máy chủ tiếp nhận hồ sơ từ điện thoại (cổng 8510, mục khay *Mở nhật ký tiếp nhận*); máy chủ đó đã bỏ — điện thoại gửi hồ sơ / đơn qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 5m, [docs/giao-dien.md](docs/giao-dien.md) mục 3b).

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
Sổ **bàn giao** (14/11/2026, `scripts/ban_giao.py`, chế độ máy và kho Drive): mang báo cáo Bước 5 đi bàn giao rồi bấm *Đánh dấu đã bàn giao* ở bảng *Báo cáo đã xuất* → hồ sơ vào `ban_giao/so_ban_giao.xlsx`; lần xuất sau không có lại chúng (đợt `_dot2`…), hồ sơ sửa sau bàn giao xuất bản bổ sung (`--chi-sua-sau-ban-giao`), `--ke-ca-da-ban-giao` xuất cả. Trang Tiến độ có thanh / cột Đã bàn giao, Chờ bàn giao; Báo cáo ngày tự đếm cột *Đã bàn giao VPĐK* từ sổ (số nhập tay thắng).
Thông báo **kết quả đăng ký đất đai** hàng loạt (16/11/2026, `scripts/thong_bao_kq.py`): Bước 5 `--thong-bao` (ô *Kèm Thông báo kết quả đăng ký đất đai* ở trang Chạy bước OCR và hộp Báo cáo Bước 5 trên máy chủ trung tâm) làm thông báo cho mọi hồ sơ đơn ĐKĐĐ của báo cáo — một file Word `ThongBao_KetQua_<…>.docx` cạnh báo cáo, số tự đánh, sổ số đã cấp `thong_bao/so_thong_bao.json` (không cấp trùng).
Giữa Bước 4 và Bước 5 người kiểm rà soát `ra_soat.xlsx` theo ảnh (trang Rà soát OCR). Bất kỳ lúc nào: `python -X utf8 scripts/tinh_trang.py`. Tham số đầy đủ, quy tắc đã chốt, báo cáo ngày, bản đồ: [docs/cac-buoc.md](docs/cac-buoc.md).

## Cây thư mục chính

```text
README.md  CLAUDE.md  docs/ (kèm HUONG_DAN_SU_DUNG.md)  requirements.txt  constraints.txt (ghim phiên bản thư viện)  .github/workflows/ (CI)
chay_giao_dien.bat (menu: cửa sổ / khay hệ thống; tham số khay = chạy cùng Windows)  xuat_ban_do_ngam.bat
ui/          api/ (máy chủ FastAPI: vỏ nạp lại, ranh giới, lỗi, ngữ cảnh, việc, routers/ mỗi trang một module), web/ (SPA Vue: src/, dist/ bản dựng), core/ (logic thuần Python, có test)
scripts/     config.py, excel_io.py, da_lam.py (danh sách hồ sơ đã làm — Biểu 1), 0_kiem_tra.py … 5_export_ocr_report.py, tinh_trang.py, bao_cao_ngay.py, danh_gia_ocr.py, don_anh_trang.py, don_cu.py (dọn bản cũ quá hạn lưu),
             ocr/ (ingest, extract, llm_ocr, validate, dia_chi, review, excel_report), ban_do/ (đọc DGN), xuat_ban_do.py,
             kho/ (kho Google Drive + Sheets), chay_tren_kho.py, kho_*.py,
             may_chu/ (mô-đun dùng chung cho tiếp nhận điện thoại qua máy chủ trung tâm và trang Nhập đơn: ảnh, đọc mã RapidOCR, kiểm lô, cắt thẻ CCCD, tripod),
             doi_ten_gcn.py (thí điểm: đổi tên PDF hồ sơ quét theo mã GCN, nhật ký xlsx), may_chu_giao_dien.py (chạy giao diện)
data/        templates/ (mẫu Word, mẫu Excel trắng, bảng tra — theo kho mã), chuan/ (bộ chuẩn chấm OCR),
             <tỉnh>/<phường>/ (dau_vao/, ban_do/, theo_doi/, bao_cao_ngay/, dot/<mã phiên>/), _he_thong/ (log, tình trạng, doi_ten/ bộ nhớ đọc mã)
tools/tessdata/   traineddata (chỉ khi bật lại Tesseract)
dong_goi/    dong_goi.py — dựng gói ZIP phát máy khác (Nuitka, không kèm mã nguồn) vào dist/
tests/       pytest, chỉ dữ liệu giả
ba-nin-quet/   app Bá Nin Quét riêng (Mac / iPhone / Windows, trước là SmartDoc Scanner), lịch sử nhập bằng git subtree — xem ba-nin-quet/README.md
```

Cây đầy đủ kèm mô tả từng file: [docs/kien-truc.md](docs/kien-truc.md) mục 4 và 5.

## Trạng thái các phần

| Phần | Trạng thái |
|---|---|
| Bước 0, 1 (kèm 2), 4, 5, tình trạng toàn trình | Hoạt động — đã kiểm trên dữ liệu thật (nhánh đơn ĐKĐĐ chưa có GCN `--loai ddk` mới kiểm trên dữ liệu giả; Bước 2 tự chạy sau Bước 1 từ 16/11/2026 mới kiểm bằng test) |
| Bản đồ (đọc .dgn, trang Bản đồ, bộ bản đồ) | Hoạt động — đọc .dgn cần MicroStation V8i trên máy |
| Báo cáo ngày theo mẫu trong code | Hoạt động (mẫu 12/11/2026 theo khung file "BÁO CÁO CÔNG VIỆC" người dùng gửi, thay mẫu mỗi ngày một dòng của 09/11; chỉ chế độ máy; trên giao diện là tab của trang Tiến độ) |
| Giao diện web cục bộ | Hoạt động — 11 trang (bản đóng gói không có trang Quản trị); từ 11/2026 là FastAPI + Vue thay Streamlit (cùng file kết quả khi làm cùng thao tác; đổi dòng Rà soát ~0,2 s thay ~3 s — [chuyen-giao-dien/README.md](docs/chuyen-giao-dien/README.md)) |
| Nhập đơn đăng ký (trang Nhập đơn đăng ký, in từ trình duyệt) | Mới 10/11/2026 — kiểm bằng test trên dữ liệu giả, trình duyệt trên máy và in thử ra PDF khổ A4 (Chrome); chưa in trên máy in thật. CCCD + chữ ký từ điện thoại, Xuất file (Word / PDF), Lưu vào hồ sơ (10–11/11/2026): test lõi + test API (`tests/api/test_api_nhap_don.py`) + ảnh / mã QR giả gửi thẳng vào phiên đơn trên máy; cắt thẻ kiểu bản quét (11/11/2026): bộ đo ảnh tổng hợp + hai ảnh CCCD thật trên Mac; chưa thử Edge trên Windows; đơn đã lưu theo ngày + sửa / xóa / chụp lại CCCD (11/11/2026): test API + Vitest + trình duyệt trên dữ liệu giả (lưu thật qua Edge), chưa dùng với hồ sơ thật |
| Tiếp nhận hồ sơ từ điện thoại qua máy chủ LAN cổng 8510 (trang Tiếp nhận hồ sơ chế độ trên máy, trang web điện thoại) | **Đã bỏ 16/11/2026** — thay bằng máy chủ trung tâm + Bá Nin Quét (dòng dưới). Từ 09/11/2026 tới lúc bỏ chỉ kiểm bằng test, trình duyệt và camera giả trên dữ liệu giả, chưa thử điện thoại thật. Mô-đun còn dùng chung ở `scripts/may_chu/`: cắt trang GCN theo tờ giấy + làm rõ màu khi ghép PDF (13/11/2026) vẫn **tắt mặc định** (`MAY_CHU_CAT_GIAY`, `MAY_CHU_LAM_RO_PDF`) — đo trên 400 trang GCN quét, chưa đo trên ảnh điện thoại thật ([cac-buoc.md](docs/cac-buoc.md) mục 5c) |
| Chia phiên Rà soát cho nhiều người + gộp bảng trả về (nút Chia / Gộp của trang Rà soát OCR, chế độ máy) | Mới 13/11/2026 — so ba chiều theo ID dòng (bản gốc lúc chia · bảng chính · bảng trả về), tự gộp chỗ không đụng nhau, chọn tay chỗ xung đột; kiểm bằng test lõi + test API + Vitest và chạy thử đầu-cuối trên trình duyệt với dữ liệu giả; chưa dùng với phiên thật. 13/11 tối: chia theo số phần (bỏ ô tên người), phiên đã kiểm hết vẫn chia đều, bảng đồng nghiệp sửa trực tiếp nạp vào là so thẳng với bảng chính |
| Rà soát OCR trên máy chủ trung tâm (Nơi làm = Máy chủ trung tâm ở trang Cài đặt — áp cho mọi trang, địa bàn theo ô Địa bàn làm việc; trong app Bá Nin đã đăng nhập) | Mới 15/11/2026 — nhiều người cùng rà soát một bảng, khóa theo dòng (hai người sửa một dòng: người sau đọc lại, giữ ô đã gõ); kiểm bằng test máy chủ + Vitest, chạy thử trên trình duyệt với máy chủ trung tâm cục bộ và dữ liệu giả, quyền gọi lệnh của app kiểm trong app thật; chưa thử cả chuỗi trong app. 15/11 tối: phần người khác lưu / thêm / xóa tự hiện (luồng sự kiện, tự nối lại khi đứt) — thử bằng hai tài khoản trên trình duyệt, cả với máy chủ Oracle thật qua Internet; xuất báo cáo Bước 5, tải về và đánh dấu bàn giao ngay trên trang (nút Báo cáo Bước 5); trang Sổ theo dõi cũng chọn được Nơi làm = Máy chủ trung tâm (lưu theo dòng) — thử với máy chủ Oracle thật ([docs/giao-dien.md](docs/giao-dien.md) mục 4). 16/11: Bước 2 chạy được trên máy chủ (thêm thửa của một phiên vào sổ mà không nhập đè — tự chạy khi Bước 1 phân loại xong, không có nút; [docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 5h); thửa người khác vừa lưu tự hiện trên trang Sổ theo dõi — thử trên trình duyệt với máy chủ trung tâm cục bộ, dữ liệu giả; trang Sổ theo dõi trên máy chủ trung tâm sắp theo cột và lọc *Chỉ dòng có cảnh báo* như trên máy; lưu *Đã kiểm* / *Loại bỏ* ở Rà soát trên máy chủ trung tâm thì sổ theo dõi tự được đánh dấu sau khoảng một phút (test chạy script Bước 5 thật trên dữ liệu giả); hộp Báo cáo Bước 5 có số hồ sơ đã bàn giao / chờ bàn giao và bảng Hồ sơ của bảng; Chia / Gộp bảng rà soát dùng được trên máy chủ trung tâm (ZIP dựng lúc tải, gộp kiểm từng ô — thử trên trình duyệt với máy chủ cục bộ, dữ liệu giả). 16/11: bốn phần này (sắp theo cột, ghi sổ nền, số bàn giao, Chia / Gộp) đã chạy trên máy chủ Oracle qua API với địa bàn giả; sắp theo cột đo trên sổ thật 28.631 dòng 0,5–0,9 giây; chưa thử trong app thật. Chia / Gộp trên máy chủ: ZIP tải dạng luồng bằng vé dùng một lần, lần nạp gộp sống qua lần khởi động lại máy chủ, chặn rà soát khi phiên đang OCR Ép chạy lại (test máy chủ + Vitest; chưa lên Oracle) |
| Bản đồ trên máy chủ trung tâm (Nơi làm = Máy chủ trung tâm ở trang Cài đặt; quản trị viên đẩy bản đồ lên bằng `trung_tam.day_len`) | Mới 15/11/2026 (GĐ4) — nhiều người cùng xem tờ, lớp tất cả tờ, Cần quy chủ, tìm thửa theo tên chủ; thẻ thửa chỉ xem (chưa quy chủ trên máy chủ). Kiểm bằng test máy chủ (từng tuyến khớp giao diện trên máy, dữ liệu giả) + Vitest; bộ bản đồ thật Cẩm Lý trên máy chủ cục bộ khớp hoàn toàn với trang trên máy, 198 tờ nạp 1,3 giây trên trình duyệt; bản đồ Cẩm Lý đã có trên máy chủ Oracle (198 tờ 0,6 giây khi đã nhớ, 4,6 MB trên dây — [docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 5j); chưa thử trong app thật |
| Tiếp nhận hồ sơ + đơn ĐKĐĐ qua máy chủ trung tâm (trang Tiếp nhận hồ sơ; trang Nhập đơn khi Nơi làm = Máy chủ trung tâm; Bá Nin Quét Android ghép bằng mã QR một lần) | Mới 15/11/2026 — điện thoại gửi qua Internet, không cần máy tính bật; chuyển = máy chủ ghép PDF + việc OCR cho máy thợ. Kiểm bằng test máy chủ, Vitest, trình duyệt với máy chủ trung tâm chạy trên máy dev + dữ liệu giả (gửi giả từ "điện thoại" thấy ngay trên trang, lưu mã, chuyển); 16/11/2026 thêm phần máy chủ 8510 từng có (sửa trang, chỉnh 4 góc, khoanh vùng mã, máy chủ đọc mã bìa, thu hồi, dọn ảnh, tripod, form Nhập đơn lưu lên máy chủ) — test máy chủ trên CSDL thử; chưa thử trong app thật, máy thợ chưa nhận việc OCR ([docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 5m) |
| Bản web: làm bằng trình duyệt ở `https://banin.id.vn` (nút *Vào làm việc* → `/lam-viec/`), đăng nhập Google (các trang trên máy chủ trung tâm, việc nặng ở máy thợ; Quản trị cho quản trị viên) | Mới 16/11/2026 (GĐ9) — test API + Vitest, thử với máy chủ trung tâm chạy trên máy (CSDL thử, dữ liệu giả). Đang chạy trên máy chủ Oracle từ 16/11/2026: người dùng đã đăng nhập Google thật và in thử PDF ở trang Nhập đơn; lớp bảo mật (header / CSP, đường lạ, giới hạn đăng nhập `429`, trần cỡ yêu cầu `413`) đã thử trên Oracle. Trang Hỏi đáp trên bản web (16/11/2026 tối): test máy chủ + Vitest + trình duyệt với máy chủ trung tâm chạy trên máy, chưa lên Oracle. Chưa thử: việc qua máy thợ thật trên bản web, app Bá Nin 0.7.0 với Gmail thật — [docs/ban-web.md](docs/ban-web.md) |
| Đổi tên PDF hồ sơ quét theo mã GCN (trang Đổi tên theo mã GCN) | Thí điểm 10/11/2026 — đo trên 62 PDF quét thật: RapidOCR một mình đúng 61/62 (1 ca "chắc" mà sai: I đọc thành L), có đối chiếu model OCR + người tick thì đổi đúng 62/62; mới làm dạng mỗi PDF một hồ sơ, chưa làm thư mục hồ sơ có GCN + GT riêng, chưa nối vào Bước 0 / Bước 4 |
| Kho dữ liệu chung Google Drive + Sheets | Đang xây — giai đoạn 1–6/6 xong phần mã, đã chạy thật với dữ liệu giả; còn thí điểm trên dữ liệu thật và chuyển hẳn (`KHO_BACKEND=drive` mọi máy) |

Bảng đầy đủ (script, đã kiểm trên gì): [docs/kien-truc.md](docs/kien-truc.md) mục 7.

## Kiểm thử

```bash
python -X utf8 -m pytest tests/ -q
```

2035 test, chỉ dữ liệu giả, không cần MicroStation hay token Google thật (`tests/conftest.py` ép chế độ `local`). Máy chủ trung tâm (`tests/may_chu_trung_tam/`) cần PostgreSQL thử `TRUNG_TAM_DB_THU` — không có thì các test đó tự bỏ qua ([docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 7). Lớp `ui/core/` test thuần Python; máy chủ giao diện test qua HTTP bằng `TestClient` trên cây dữ liệu tạm (`tests/api/test_api_<trang>.py`, mọi lệnh ghi có ca 409 / 423 / 422); kho Drive + Sheets test trên bản giả (`scripts/kho/kho_gia.py`, `bang_gia.py`). Tài liệu ↔ mã ↔ giao diện (cờ dòng lệnh, nhãn nút, số test này, Hướng dẫn chi tiết, phím tắt Bản đồ) kiểm bằng `tests/test_tai_lieu_khop_ma.py` — thêm / bỏ test thì sửa số ở đây. Test phía Vue chạy riêng `cd ui/web && npm ci && npm run check` (dựng + `vue-tsc` + `vitest run`, không đếm vào số trên). Mỗi PR được CI chạy lại cả hai bộ trên máy chạy riêng (`.github/workflows/kiem.yml`), bản dựng `ui/web/dist` do CI tự dựng và commit sau khi gộp — [docs/bao-tri.md](docs/bao-tri.md) mục 3b.

## Tài liệu

| File | Nội dung |
|---|---|
| [docs/kien-truc.md](docs/kien-truc.md) | Luồng xử lý, mô hình địa bàn / phiên / TDP, cây dữ liệu và mã nguồn đầy đủ, cấu hình `config.py`, bảng thành phần và trạng thái |
| [docs/cai-dat.md](docs/cai-dat.md) | Cài đặt đầy đủ: công cụ ngoài, 9router và khóa API, việc phải làm sau khi clone |
| [docs/cac-buoc.md](docs/cac-buoc.md) | Bước 0, 1, 2, 4, 5 chi tiết (tham số, quy tắc đã chốt; Bước 3 đã gỡ), rà soát OCR, tình trạng toàn trình, báo cáo ngày, chấm điểm OCR, đọc bản đồ DGN |
| [docs/giao-dien.md](docs/giao-dien.md) | Máy chủ giao diện và SPA: khởi động, thanh bên, từng trang, chế độ kho trên giao diện, nạp lại code |
| [docs/kho-drive.md](docs/kho-drive.md) | Kho dữ liệu chung: kế hoạch, giai đoạn 1–6, các lần chạy thật, chuyển lên / kéo về, tốc độ, nhớ đệm và số lời gọi kho của giao diện |
| [docs/phan-tich-level-ban-do.md](docs/phan-tich-level-ban-do.md) | Bản đồ DGN các bộ Cẩm Lý: từng level dùng làm gì (ranh, thủy hệ, nhà, đồng mức, ký hiệu, nhãn, khung / bảng) và app dùng hay bỏ level đó |
| [docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) | Máy chủ trung tâm `trung_tam/` (API + PostgreSQL cho app Windows / Mac / Android / iPhone, từ 14/11/2026): chạy trên máy dev, cấu hình, bảng nền, dạng lỗi, đăng nhập, đồng bộ, bảng rà soát OCR trong CSDL (GĐ3), tiếp nhận hồ sơ quét + đơn ĐKĐĐ (GĐ6–7), máy thợ nhận việc OCR (GĐ5), Alembic, test, các giai đoạn, dựng và cập nhật máy chủ thật |
| [docs/ban-web.md](docs/ban-web.md) | Bản web (GĐ9, từ 16/11/2026): trang đầu + tải app đã có; kế hoạch bản web đầy đủ trên máy chủ trung tâm (đăng nhập Google trên trình duyệt, giai đoạn, bảo mật, việc ở Google Cloud Console) |
| [docs/quan-tri-may-chu.md](docs/quan-tri-may-chu.md) | Quản trị máy chủ trung tâm thật (từ 15/11/2026): thêm người, quyền địa bàn, thu hồi thiết bị, chặn app cũ; sao lưu ra Drive + khôi phục; tự kiểm và báo (ntfy, Healthchecks); bảo mật của máy; việc cần xem trước khi đưa bản lên |
| [docs/app-windows.md](docs/app-windows.md) | App Windows `vo_app/` (Tauri, từ 14/11/2026): app gồm gì, máy dựng cần gì, chạy thử và dựng bộ cài, lệnh của app và quyền gọi, tự cập nhật app + thư mục Bá Nin, phát hành bản mới, test, các bước |
| [docs/loi-thuong-gap.md](docs/loi-thuong-gap.md) | Thông báo lỗi, nguyên nhân và cách xử lý |
| [docs/bao-mat-luu-tru.md](docs/bao-mat-luu-tru.md) | Dữ liệu cá nhân, kho mã, OCR bằng LLM, kho Drive, khóa API |
| [docs/bao-tri.md](docs/bao-tri.md) | Quy ước sửa code và giao diện, thay mẫu, mốc quyết định nghiệp vụ, giữ mã đóng gói được |
| [docs/ke-hoach-tiep-nhan-giai-doan-2.md](docs/ke-hoach-tiep-nhan-giai-doan-2.md) | Kế hoạch cải tiến tiếp nhận hồ sơ từ điện thoại (đọc mã chắc hơn, kiểm lô trước khi chuyển, luồng chụp, cắt ảnh) đối chiếu app Bá Nin Quét (khi đó tên SmartDoc Scanner) — ghi chép lịch sử: viết cho máy chủ tiếp nhận 8510, đã bỏ 16/11/2026 |
| [docs/dong-goi.md](docs/dong-goi.md) | Đóng gói phát máy khác không kèm mã nguồn: gói gồm gì, máy dựng cần gì, các bước bên trong, mức bảo vệ, lỗi khi dựng, bản chỉ Rà soát OCR (cả macOS) |
| [docs/chuyen-giao-dien/](docs/chuyen-giao-dien/README.md) | Đợt chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI (xong 11/2026): kế hoạch, đặc tả từng trang, **quy ước của giao diện** ([quy-uoc.md](docs/chuyen-giao-dien/quy-uoc.md): chạy thử ở cổng 8502 trên bản sao dữ liệu, thêm một trang, quy ước API, dựng `dist`), đo hiệu năng và so kết quả với Streamlit |
| [docs/HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md) | Hướng dẫn cho người vận hành (trang, nút, phím tắt, lỗi); mục 8 Hỏi đáp = trang Hỏi đáp của giao diện (`ui/core/huong_dan.py`) |
| `data/README.md`, `data/chuan/README.md`, `data/templates/excel/README.md` | Nội dung thư mục dữ liệu dùng chung (bộ chuẩn, mẫu báo cáo); quy tắc đặt file vào `dau_vao/` của địa bàn ở HUONG_DAN_SU_DUNG.md mục 8 |

## Quy ước đóng góp

- Theo [CLAUDE.md](CLAUDE.md): sửa code làm đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi thì cập nhật tài liệu trong cùng lần sửa — README (phần cốt lõi), file `docs/` tương ứng, `HUONG_DAN_SU_DUNG.md` và `ui/core/huong_dan.py` (phải khớp nhau), `--help` và docstring của script.
- Sau khi sửa: chạy pytest như trên, rồi `graphify update .` để cập nhật đồ thị tri thức `graphify-out/` (không sửa tay, không commit; `.graphifyignore` bỏ `ba-nin-quet/`).
- Sửa `.py` dưới `ui/`, `scripts/` thì giao diện đang chạy chỉ cần F5 (vỏ `ui/api/vo_nap_lai.py` dựng lại app, việc đang chạy không mất, thông báo "Đã cập nhật giao diện bản mới"); sửa `ui/core/runner.py`, `ui/core/nap_lai.py`, `ui/core/so_nen.py`, `scripts/quy_chu.py`, `scripts/kho/loi.py`, `scripts/ocr/toa_do.py`, `ui/api/vo_nap_lai.py`, `requirements.txt` hay `chay_giao_dien.bat` thì khởi động lại `chay_giao_dien.bat`. Sửa giao diện Vue (`ui/web/src`) thì dựng lại `cd ui/web ; npm run build` rồi F5 để thử trên máy — không commit `ui/web/dist` trong PR (CI dựng và commit sau khi gộp, [bao-tri.md](docs/bao-tri.md) mục 3b); cách thêm một trang: [quy-uoc.md](docs/chuyen-giao-dien/quy-uoc.md) mục 3.
- Tiếng Việt có dấu trong tài liệu và thông báo; tên file, thư mục, định danh không dấu. Thuật ngữ hiển thị là "phiên" (thư mục `dot/` và `--dot` giữ tên cũ).
- Dữ liệu cá nhân không vào kho mã; xem [docs/bao-mat-luu-tru.md](docs/bao-mat-luu-tru.md).
