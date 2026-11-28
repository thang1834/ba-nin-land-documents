# Chạy bước Excel / Chạy bước OCR — đặc tả chuyển đổi (commit 958c9c2)

Đọc ngày 10/11/2026 trên nhánh `claude/doi-ten-goi-y-theo-may`. Số dòng ghi theo commit này. Code là chuẩn; chỗ tài liệu lệch code gom ở mục 11.
Quy ước viết tắt: **CB** = `ui/trang/chay_buoc.py`, **CMD** = `ui/core/commands.py`, **TT** = `ui/core/tien_trinh.py`, **LV** = `ui/core/logview.py`, **RN** = `ui/core/runner.py`, **KHO** = `ui/core/kho_ui.py`, **PATHS** = `ui/core/paths.py`, **CFG** = `scripts/config.py`.

---

## 1. Mục đích trang và ai dùng

Hai trang là nơi người vận hành (tổ công tác của xã, không gõ lệnh) chạy các bước xử lý dưới dạng tiến trình con rồi xem tiến độ, log và kết quả: **Chạy bước Excel** (trang mặc định của app) cho luồng Excel đất đai — Bước 0 kiểm tra → 1 phân loại → 2 sổ theo dõi → 3 đơn Word; **Chạy bước OCR** cho luồng hồ sơ quét — Bước 4 OCR → 5 báo cáo Excel. Hai trang dùng chung một thân `chay_buoc.ve(luong)`; khác nhau ở ngữ cảnh đầu trang (Excel: chọn / đặt **mã phiên**; OCR: làm theo **đơn vị** = thôn / TDP đang chọn ở thanh bên, không có ô mã phiên), ở danh sách bước và ở khung tải hồ sơ. Cả ứng dụng mỗi lúc chỉ chạy một việc (một `JobRunner` cho cả tiến trình máy chủ).

---

## 2. File nguồn

| File | Dòng | Vai trò | Khi chuyển |
|---|---|---|---|
| `ui/views/1_luong_excel.py`, `ui/views/2_luong_ocr.py` | 5 + 5 | Vỏ: `chay_buoc.ve('excel')` / `ve('ocr')` | Bỏ — thành hai route Vue dùng chung một component, tham số `luong` |
| `ui/trang/chay_buoc.py` | 765 | Thân cả hai trang (Streamlit) | **Viết lại** bằng Vue; phần nghiệp vụ lẫn trong đó phải tách sang Python phía API (danh sách dưới) |
| `ui/trang/nhung.py` | 14 | `html(noi_dung, height)`: nhúng HTML vào iframe (`st.iframe` / `components.html`) cho khung log | Bỏ |
| `ui/core/commands.py` | 313 | Mô hình luồng / bước, dựng argv, nhận diện việc từ argv, kiểm kết nối model OCR, câu đếm hồ sơ | **Dùng lại nguyên** (thuần Python, có test) |
| `ui/core/tien_trinh.py` | 229 | Trạng thái từng bước của phiên, đọc tiến độ / pha kho / tóm tắt từ log, ước thời gian, giờ máy | **Dùng lại**; riêng `nhan_thanh_buoc` (TT:83) trả markdown Streamlit `:green[:material/…:]` → API trả dữ liệu thô từ `TRANG_THAI_BUOC` (TT:78) |
| `ui/core/logview.py` | 222 | Phân loại dòng log, gom theo hồ sơ / theo danh sách `↳`, lọc, nội dung tải log; dựng HTML + CSS + JS cho iframe | Dùng lại `classify`, `nhom_ho_so`, `nhom_chi_tiet`, `chi_canh_bao`, `ten_tai`, `noi_dung_tai`; `render` / `CSS` / `JS` / `_group_html` / `_list_html` (LV:23–55, 144–156, 189–222) viết lại thành component Vue (hoặc API trả cấu trúc đã gom) |
| `ui/core/runner.py` | 153 | `JobRunner` singleton: chạy script, bơm log, một việc một lúc, dừng cả cây tiến trình | **Dùng lại**; cần bổ sung nhỏ ở nền móng (mục 12) |
| `ui/core/kho_ui.py` | 1131 | Chế độ kho: danh sách từ kho, nhớ đệm, tải lên / tải về, link Drive | Dùng lại các hàm thuần (bảng dưới); `bo_file_tai_len` (KHO:721, API nội bộ Streamlit), `ve_thanh_ben` (KHO:951), `thanh_dung_luong` (KHO:942) dính Streamlit |
| `ui/core/paths.py` | 341 | Liệt kê dữ liệu của địa bàn (máy hoặc kho), đơn vị OCR | **Dùng lại nguyên** |
| `ui/core/thong_bao.py` | 104 | `cau_loi(e)`, `dong_log(ln)`: câu báo không lộ code | **Dùng lại nguyên** — mọi lỗi API trả cho trình duyệt phải đi qua đây |
| `ui/app.py` (phần liên quan) | 650 | CSS thanh bước + nút Chạy (dòng 132–149), khối trạng thái việc ở thanh bên tự làm mới 3 s (216–243), khóa ô địa bàn / thôn khi đang chạy (341–343, 532–550), chặn "tab khác vừa đổi địa bàn / thôn" (318–352, 582–593), chặn trang khi chưa đăng nhập kho / chưa có địa bàn (630–645) | Thuộc phần khung ứng dụng của người khác; trang này phụ thuộc hành vi đó |

Hàm ngoài `ui/` mà trang gọi trực tiếp (giữ nguyên): `config.ten_don_vi` (CFG:373), `loi_don_vi` (378), `loi_ma_phien` (320), `phien_ocr_cua` (622), `phien_ddk_cua` (649), `thu_muc_nguon_ocr` (640), `khoa_ma_ho_so` (692), `tinh_trang_don_vi` (740), `tinh_trang_ddk` (662), `nfc` (137), `chuan_tdp` (158), `chuan_hoa_ten` (96), `tdp_tu_ten_file` (165), `thu_muc_dot` (334), `TESSERACT_ENABLED` (1040, đang `False`); `ocr/ingest.luu_tai_len` (683), `tep_tai_len` (648), `dich_tai_len` (612), `GHI_CHU_GHEP` (680); `da_lam.hay_none` (283), `da_lam.chia_theo_ma` (291); `ocr/llm_ocr.kiem_ket_noi` (77).

### 2.1 Logic nghiệp vụ đang nằm trong `chay_buoc.py` — phải tách ra hàm Python thuần cho API

| Chỗ trong CB | Nội dung | Ghi chú |
|---|---|---|
| `_ten_hien` (51) | Tên hiện của file trong ô chọn: chỉ tên; trùng tên thì kèm thư mục cha; thư mục có `/` cuối | |
| `_luu_ho_so` (108) | Chọn đường lưu hồ sơ tải lên: kho → `KHO.tai_len_ho_so`, máy → `ingest.luu_tai_len(tep, config.thu_muc_nguon_ocr(don_vi))` | |
| `_ket_qua_tai_len_ho_so` (120) | Chia kết quả tải lên thành: PDF ghép từ ảnh / file đã nhận (gom theo thư mục `<Mã>`) / file bị bỏ + lý do / hồ sơ vừa nhận file mà **đã OCR từ trước** (đối chiếu `tinh_trang_don_vi()['da_ocr']` trừ `['chua_xong']`, so bằng `config.khoa_ma_ho_so`) | Câu báo ở mục 3.6 |
| `_ghi_de_buoc1_moi` (254) | Chế độ kho, lúc bấm Chạy Bước 1: kiểm lại thẳng kho xem phiên đã có kết quả Bước 1 chưa; có mà người dùng chưa thấy cảnh báo → báo và **không chạy** | Chốt an toàn, mục 9 |
| `ve` 297–356 | Dẫn xuất ngữ cảnh: lọc phiên theo luồng, đơn vị OCR, `ca_xa`, phiên `ocr_<…>`, đơn vị trùng mã phiên, kiểm mã phiên mới, dòng "Đã có:" | |
| `ve` 368–373 | `vt`, `cua_trang`, `khoa_tai` (khóa tải lên khi Bước 0 / 4 của chính đơn vị đang chạy) | |
| `ve` 420–623 | Gom tham số từng bước thành dict `p` cho `commands.build_argv` (khóa của `p` ở mục 3.5–3.8) | |
| `ve` 445–446 | `p['lenh_vua_xong']`: argv của Bước 1 vừa xong trong runner (để bỏ cảnh báo ghi đè khi chạy lại y hệt) | Nên để máy chủ tự lấy từ runner, không để trình duyệt gửi |
| `ve` 450–465 | Gợi ý tổ dân phố từ tên file, danh sách TDP, quy tên gõ tay về TDP đã có | |
| `ve` 512, 525–544 | Điều kiện hiện ô Ép chạy lại; số liệu Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm / Chờ OCR; số PDF, ước thời gian; câu `cau4` | |
| `ve` 562, 575–583 | Số liệu và câu của chế độ đơn ĐKĐĐ | |
| `ve` 640–655 | Lý do khóa nút Chạy | |
| `ve` 660–673 | Khởi chạy + ghi `viec_cuoi` (đường dẫn kết quả, cờ chỉ tạo bảng) | Nên thành dữ liệu kèm việc ở máy chủ |
| `ve` 678–737 | Dựng khung kết quả: câu xong / lỗi, dòng thống kê, câu Bước 4 theo đơn vị, câu "Tiếp theo", bước kế, câu trỏ sang trang khác | |
| `_mo_thu_muc` (226) | Mở Explorer tại thư mục kết quả (file thì mở thư mục cha) | Chạy trên máy chủ = máy người dùng |
| `_tai_log` (233) | Nội dung tải log: file trên đĩa so với log trong bộ nhớ (`runner.tail(5000)`) khi là log của việc hiện tại | |

Hằng chữ cần mang theo nguyên văn (CB:32–48): `NONE = '— không —'`, `MOI = '＋ Phiên mới…'`, `OCR_MOI`, `OCR_DON`, `CHE_DO4` (ba chế độ Bước 4 + câu giải thích), `XUAT_HO_SO5`, `HELP_CU`, `HELP_DA_XU_LY`, `HELP_TAI_LEN`, `HELP_PHIEN`, `LOAI_ANH` (CB:151), `GHI_DE_B1 = 'đã có kết quả Bước 1'` (CB:246).

### 2.2 Hàm của `kho_ui.py` mà trang gọi (trực tiếp hoặc qua `paths` / `commands` / `tien_trinh`)

`tren_kho` (KHO:70), `lam_moi_sau_viec` (131), `xoa_loi` (167), `loi_gan_nhat` (162), `doc_lai` (112), `ds_phien` (484, qua `paths.list_dot`), `ds_excel` (424, qua `paths.list_raw_excel`), `ds_ra_soat` (498, qua `paths.list_ra_soat`), `trang_thai_phien` (531, qua `tien_trinh.trang_thai_dot`), `tinh_trang_don_vi` (856, qua `paths.tinh_trang_don_vi`), `co_ket_qua_buoc1` (507, qua `commands._build_argv`), `quen_buoc1` (517), `la_thu_muc` (279), `logic` (268), `link` (299), `tai_ve` (681), `bo_vung_tam` (711), `tai_len_excel` (790), `tai_len_ho_so` (809), `bo_file_tai_len` (721 — chỉ để dọn bộ nhớ Streamlit, bỏ).

---

## 3. Bố cục và thành phần (từ trên xuống)

Trang không có tiêu đề đầu trang, không có bảng dữ liệu, không có hộp thoại (`st.dialog`), **không có phím tắt**. Ba hộp bật (`st.popover`): menu 📎, **Tùy chọn**, **⏹ Dừng**. Mọi key widget mang tiền tố luồng (`excel_…` / `ocr_…`).

Trước khi vào trang, `app.py` đã chặn (không vẽ trang) khi: chế độ kho chưa đăng nhập Gmail; Gmail không được chia sẻ địa bàn đang làm; chưa chọn địa bàn (app.py:630–645).

### 3.1 Hàng ngữ cảnh (CB:297–356)

Cột: chế độ kho thêm cột trái hẹp cho nút đọc lại; Excel hai cột (ô phiên | ô mã mới / dòng "Đã có"); OCR một cột.

**Chế độ kho (cả hai trang):**
- Nút **↻ Đọc lại kho** (key `<luồng>_doc_lai_kho`, help *"Danh sách lấy từ kho nhớ 60 giây; bấm để đọc lại ngay"*) → `KHO.doc_lai()` rồi vẽ lại.
- Lần đọc danh sách vừa rồi lỗi (`KHO.loi_gan_nhat()`): khung đỏ **"Kho Drive: {câu lỗi}"**. (Đầu `ve` gọi `KHO.lam_moi_sau_viec(runner)` và `KHO.xoa_loi()`.)

**Trang Excel:**
- Ô chọn **"Mã phiên đang làm"** (key `excel_chon_dot`, help = `HELP_PHIEN`): lựa chọn `['＋ Phiên mới…'] + mã phiên của luồng` (mặc định mục đầu = Phiên mới). Phiên của luồng = `commands.loc_dot_theo_luong(paths.list_dot(), 'excel')` (CMD:77): phiên đã có Bước 1 **hoặc** chưa có kết quả OCR; thứ tự thư mục mới sửa trước.
- Chọn Phiên mới → ô chữ **"Mã phiên mới"** (key `excel_ma_dot_moi`, mặc định `phien_<yyyy-mm-dd hôm nay>`, help CB:342–344); giá trị qua `config.nfc`. `config.loi_ma_phien(mã)` khác rỗng → khung đỏ câu đó và **dừng vẽ cả phần dưới** (không thanh bước, không nút Chạy).
- Chọn phiên đã có → dòng chú thích: `TDP {tên}` (+ ` (suy từ tên file)` khi `tdp_suy`) ` · Đã có: Bước 1, Bước 2…` (bước của luồng, trừ Bước 0, có trạng thái `xong` / `dang`; `dang` ghi thêm ` (dở dang)`) hoặc `Đã có: (trống)`.
- Cờ `excel_chon_dot_sau` (CB:332–338): vừa bấm Chạy với Phiên mới thì khi phiên đó đã có trong danh sách, ô tự chuyển sang phiên đó; người dùng đã chọn ô khác, hoặc việc xong mà phiên không xuất hiện (Bước 0, lỗi) thì bỏ cờ.

**Trang OCR:**
- Không ô phiên. `don_vi = config.ten_don_vi(paths.don_vi_ocr())` (PATHS:191): thôn / TDP ở thanh bên; "(cả xã)" → TDP trùng tên thư mục phường khi bỏ dấu, không có thì tên thư mục phường. `config.loi_don_vi(don_vi)` khác rỗng → khung đỏ **"{câu lỗi} — chọn thôn / TDP khác ở ô "Thôn / TDP" của thanh bên"** và dừng vẽ.
- `ma_dot = config.phien_ocr_cua(don_vi)` (`ocr_<tên bỏ dấu>`).
- `ca_xa = có thon.json (paths.list_thon()) và đang chọn "(cả xã)" (paths.tdp_hien() rỗng)` → dòng: **"**Cả xã** — {N} thôn: {danh sách}. OCR theo từng thôn (chọn thôn ở ô "Thôn / TDP" của thanh bên); ở đây xuất báo cáo gom nhiều thôn."**
- `paths.don_vi_trung_phien(don_vi)` (PATHS:199) có tên → khung vàng (CB:323–325): *"Đơn vị {…} cũng ra mã phiên `{mã}` (tên chỉ khác dấu / ký tự) nhưng hồ sơ nằm ở thư mục khác — hai đơn vị không dùng chung được một phiên: đơn vị nào OCR trước giữ phiên, Bước 4 của đơn vị kia sẽ dừng. Đổi tên một thôn / tổ cho khác chữ (nút ✎ Danh sách ở ô Thôn / TDP của thanh bên, hoặc ô Tổ dân phố của phiên Bước 1)."*
- Cờ `ocr_bo_ghi_de4` (CB:326–327): lần bấm Chạy trước có Ép chạy lại → bỏ tích ô `ocr_ghi_de4_<phiên>` trước khi vẽ.

### 3.2 Thanh bước (CB:358–367)

- `st.segmented_control` nhãn "Bước" ẩn, key `<luồng>_stage_sel`, rộng hết hàng; lựa chọn `LUONG[luong]['buoc']` — Excel `(0, 1, 2, 3)`, OCR `(4, 5)`; mặc định bước đầu; bỏ chọn hết → bước đầu.
- Nhãn mỗi bước = biểu tượng trạng thái có màu + `"{số} · {tên}"` (`TT.TEN_BUOC`: 0 Kiểm tra, 1 Phân loại, 2 Sổ theo dõi, 3 Đơn Word, 4 OCR, 5 Báo cáo). Trạng thái lấy từ `tien_trinh.trang_thai_dot(ma_dot)` (mục 6.4), ánh xạ `TT.TRANG_THAI_BUOC`: `xong` → xanh lá `check_circle` *"Đã có kết quả"*; `dang` → cam `timelapse` *"Dở dang"*; `chua` → xám `radio_button_unchecked` *"Chưa chạy"*; `None` (Bước 0) → xám `checklist` *"Chỉ kiểm tra, không tạo file"*.
- Kiểu dáng (app.py:132–148): rãnh xám `#f4f4f4` bo tròn, bước đang chọn là viên trắng có bóng, cao 40 px, chữ 15 px, biểu tượng 20 px.

### 3.3 Khung đang chạy (CB:378–404)

- Việc đang chạy **thuộc luồng này** (`cua_trang`: `commands.viec_thuoc(status)` cho luồng trùng, hoặc Bước 0 kiểm cả hai luồng): khung trạng thái tự làm mới 1 giây, tiêu đề **"Đang chạy {nhãn việc} — {thông điệp} — {đã trôi}"** (đã trôi dạng `"{m} phút {s} giây"`); trong khung:
  - việc chạy qua bộ chạy kho: dải pha `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (`TT.thanh_pha_kho`);
  - chỉ khi không qua kho hoặc đang ở pha `chay`: có `i/N` thì thanh tiến độ, chữ **"{i} / {N} hồ sơ"**; không thì dòng tên pha `[k] …` của script;
  - hộp bật **"⏹ Dừng"**: khung vàng *"Dừng sẽ giết cả tiến trình con. Bước 4 dừng giữa chừng: bấm ▶ Chạy (OCR mới) lần nữa — chỉ hồ sơ chưa có kết quả hoặc chưa OCR xong (kể cả hồ sơ đang OCR lại dở) được OCR; dòng mới đánh số tiếp, không trùng dòng cũ."* + nút chính **"Xác nhận dừng"** (key `<luồng>_xac_nhan_dung`) → `runner.stop()`.
- Việc đang chạy là **bước của luồng kia**: khung vàng **"Đang chạy {nhãn} — xem/dừng ở trang {tên trang}."** — tên trang OCR là link `[Chạy bước OCR](luong_ocr)`; trang Excel là chữ *"Chạy bước Excel (biểu tượng bảng ở thanh bên)"* (trang mặc định có url rỗng nên Streamlit không trỏ link được — `_ten_trang`, CB:239).
- Việc đang chạy không phải một bước (Bản đồ, Báo cáo ngày, Đẩy tiếp…): không có khung ở đây; chỉ có dòng chú thích ở mục 3.10.

### 3.4 Khung tham số (viền, rộng cả trang; CB:414–655)

Đầu khung: tiêu đề `#### {commands.nhan_buoc(stage, luong)}` — *"Bước 0 — Kiểm tra · Luồng Excel đất đai"*, *"Bước 1 — Gộp, lọc, phân loại"*, *"Bước 2 — Sổ theo dõi"*, *"Bước 3 — Đơn Word"*, *"Bước 4 — OCR hồ sơ quét"*, *"Bước 5 — Báo cáo Excel"* (CMD:19–40); góc phải là nhãn trạng thái (badge) cùng màu / biểu tượng / chữ như mục 3.2.

Cuối khung (mọi bước): câu `cau4` (chỉ Bước 4), khung đỏ lỗi dựng lệnh, các khung vàng cảnh báo, khung xanh dương "không gọi được model OCR", nút **▶ Chạy** (mục 3.9).

### 3.5 Trang Excel — từng bước

**Bước 0 và Bước 1 dùng chung các ô Excel (cùng key, chọn ở Bước 0 giữ sang Bước 1)** — CB:420–435:
- Chế độ kho: mục gập **"⬆ Tải Excel TDP từ máy này lên kho"** (mở sẵn khi chưa có Excel nào): ô tải nhiều file, nhãn *"Excel tổ dân phố → dau_vao/excel/ trên kho (tên đã có thì không đè)"*, loại `xlsx, xls, xlsm, ods`, help `HELP_TAI_LEN`; nút **"⬆ Tải lên kho"** (key `excel_tai_len_nut`, khóa khi chưa chọn file) → vòng quay *"Đang tải {n} file lên kho…"* → `KHO.tai_len_excel([(tên, bytes)])`. Kết quả từng file: khung xanh ``{tên} → `{đường dẫn trên kho}` `` hoặc khung vàng `{tên}: {ghi chú}`; lỗi cả lần → khung đỏ **"Không tải lên kho được: {câu}"**. Tải xong ô làm trống.
- Chưa có Excel: khung vàng — kho: *"Chưa có Excel trong `dau_vao/excel/` trên kho — tải lên ở khung trên."*; máy: *"Chưa có Excel trong `{đường dẫn tương đối dau_vao/excel}`."* (chế độ máy không có nút tải lên — chép file bằng Explorer).
- **"File TDP mới"** (key `excel_moi`, bắt buộc, help *"Ưu tiên khi trùng thửa với file cũ"*, danh sách rỗng hiện *"(chưa có file)"*) → `p['moi']`.
- **"File TDP cũ để gộp"** (key `excel_cu`, có mục *"— không —"*, help `HELP_CU`) → `p['cu']`.
- **"Tổng hợp thửa đã xử lý"** (key `excel_dxl`, có *"— không —"*, help `HELP_DA_XU_LY`) → `p['da_xu_ly']`.
- **"Sheet đã xử lý"** (key `excel_dxl_sheet`, mặc định `BIEU 01`) chỉ hiện khi đã chọn file tổng hợp → `p['da_xu_ly_sheet']`.
- Nguồn danh sách: `paths.list_raw_excel()` — máy: `dau_vao/excel/*.xls*` xếp theo tên; kho: `KHO.ds_excel()`. Giá trị là đường dẫn tuyệt đối (kho: đường dẫn "ảo" trong cây `data/`).
- Bố cục: Bước 1 đặt *File TDP mới* và *Tổ dân phố của phiên* một hàng hai cột; Bước 0 *File TDP mới* một mình; hàng dưới hai cột *File TDP cũ* | *Tổng hợp*.

| Bước | Ô thêm | `p` | Lệnh (`commands._build_argv`, CMD:163) |
|---|---|---|---|
| 0 | — | `dot = mã phiên`, `luong = 'excel'` | `0_kiem_tra.py --luong excel [--moi F] [--cu F] [--da-xu-ly F] --dot MÃ [--da-xu-ly-sheet S]` (sheet chỉ truyền khi khác `BIEU 01`). Thiếu File TDP mới **vẫn chạy được**, chỉ cảnh báo *"Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)"* |
| 1 | **"Tổ dân phố của phiên"** (key `excel_tdp1_<tên file bỏ dấu>`, help CB:458–459); chọn *"Khác…"* → ô chữ **"Tên tổ dân phố"** (key `excel_tdp1_khac_<…>`, gợi ý mờ *Bích Động*) | `run_id = mã phiên`, `tdp`, `lenh_vua_xong` | `1_process_land_data.py --moi F [--cu F] [--da-xu-ly F] [--da-xu-ly-sheet S] --dot MÃ --tdp TÊN`. Lỗi chặn: *"Bước 1 cần file TDP mới"*, *"Bước 1 cần mã phiên"*, *"Bước 1 cần tên tổ dân phố"*. Cảnh báo: *"Mã phiên "X" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới"* (kho: *"… đã có kết quả Bước 1 trên kho — …"*), *"Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp"*, *"Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý"* |
| 2 | **"Kết quả Bước 1 làm đầu vào"** (key `excel_run_id2`, help *"Sổ theo dõi của địa bàn dùng chung mọi phiên; chạy lại giữ dữ liệu nhập tay"*): phiên đang làm đứng đầu nếu đã có Bước 1, rồi các phiên có Bước 1 khác (`paths.list_runs()`). Không có phiên nào: khung vàng *"Chưa có phiên nào chạy Bước 1 — chạy Bước 1 (chọn 1 · Phân loại trên thanh bước) trước."* | `run_id = phiên chọn ở ô này` (không phải phiên đầu trang) | `2_gcn_tracker.py --input <dot/RUN/phan_loai/PHAN_LOAI_DAT.xlsx>`. Lỗi: *"Bước 2 cần chọn phiên Bước 1"*. Cảnh báo khi sổ đã có: *"Sổ theo dõi đã có: dữ liệu nhập tay được giữ, chỉ thêm thửa mới; bản cũ tự sao lưu"* |
| 3 | Dòng chú thích *"Chỉ tạo đơn cho dòng sổ theo dõi: Đã xác minh + Chưa cấp + Đồng sử dụng = Không + đủ chủ/CCCD/địa chỉ."* (câu này đã cũ so với quy tắc Bước 3 hiện hành — mục 13) | `run_id = mã phiên` | `3_generate_forms.py --dot MÃ`. Lỗi (chế độ máy, chưa có sổ): *"Chưa có sổ theo dõi (chạy Bước 2 trước)"*; *"Bước 3 cần mã phiên (đơn Word vào dot/<mã phiên>/bieu_mau/)"* |

Ô **Tổ dân phố của phiên** (CB:450–467): gợi ý `config.tdp_tu_ten_file(File TDP mới)`; có gợi ý → danh sách `[TDP đã có trùng gợi ý (so `chuan_tdp`) hoặc chính gợi ý] + các TDP khác (paths.list_tdp()) + ['Khác…']`; không gợi ý → `['Khác…'] + các TDP` (mặc định *Khác…*, phải gõ tay — không tự gán TDP của phiên khác). Key gắn với file đang chọn: **đổi file là ô tạo lại và nhận gợi ý mới**. Tên gõ tay: NFC, gộp khoảng trắng, trùng TDP đã có (khác hoa / thường, cách gõ dấu) thì dùng đúng tên đã có. Chưa có tên: khung vàng *"Cần tên tổ dân phố — nút Chạy chỉ bật khi đã có."*

### 3.6 Trang OCR — Bước 4 (CB:478–590)

Hàng thao tác ngang: ô **"Chế độ"** (key `ocr_mode4`, rộng 300 px, help = ba câu `CHE_DO4` nối bằng ` · `) với ba lựa chọn theo thứ tự: **"OCR mới"** (mặc định), **"OCR đơn ĐKĐĐ (chưa có GCN)"**, **"Chỉ tạo lại bảng rà soát"**; cùng hàng là nút 📎 và nút Tùy chọn (tùy chế độ).

**(a) OCR mới, đang ở một thôn / đơn vị** (CB:491–546):
- `tt_dv = paths.tinh_trang_don_vi(don_vi)`; `p['don_vi'] = đơn vị`, `p['batch_id'] = ocr_<…>`.
- **Nút 📎** (`_tai_len_ho_so`, CB:190; hộp bật chỉ có biểu tượng `attach_file`, key `ocr_nut_tai_len`, rê chuột: *"Tải lên hồ sơ đơn vị {tên}"*, kho: *"Tải lên kho hồ sơ đơn vị {tên}"*): menu hai dòng **"Chọn File"** (nhiều file; key `ocr_tai_len_<n>`) và **"Chọn Thư mục"** (cả thư mục, giữ đường dẫn tương đối; key `ocr_tai_len_tm_<n>`). Loại file: kho `pdf, zip`; máy thêm `jpg, jpeg, png, tif, tiff`. **Chọn xong là tải luôn** (không nút xác nhận): vòng quay *"Đang tải {n} file…"* (kho: *"… lên kho…"*) → `_luu_ho_so`. Lỗi cả lần (`KhoLoi`, `ValueError`, `OSError`) → khung đỏ **"Không tải lên được: {câu}"** / **"Không tải lên kho được: {câu}"**.
  - Khóa (`khoa_tai`): Bước 0 hoặc Bước 4 **của chính đơn vị này** đang chạy → nút và hai ô tắt, file lỡ chọn không lưu, chú thích *"Bước {N} đang chạy cho đơn vị {tên} — chờ xong rồi mới tải thêm: script đã liệt kê hồ sơ, file tải vào giữa chừng không được tính."*
  - Câu kết quả (`_ket_qua_tai_len_ho_so`): xanh dương *"Đã ghép ảnh thành {k} PDF:"* + tối đa 30 dòng ``- `{tên}`: {ghi chú}`` (+ `… (+N)`); xanh lá **"Đã nhận {n} file của {h} hồ sơ vào dau_vao/ho_so_quet/{đơn vị}/: HS1, HS2…"** (tối đa 30 mã, ` … (+N)`); vàng *"{c} hồ sơ vừa nhận file đã OCR từ trước ({tối đa 10 mã}): ▶ Chạy (OCR mới) KHÔNG OCR lại chúng nên file mới không được đọc — muốn OCR cả file mới: tích Ép chạy lại (OCR lại cả đơn vị)."*; vàng **"Bỏ qua {k} file:"** + tối đa 30 dòng ``- `{tên}`: {lý do}`` (+ `… (+N file)`).
- **Nút "Tùy chọn"** (hộp bật, biểu tượng `tune`, key `ocr_tuy_chon4`, help *"Số hồ sơ xử lý song song, tự xếp hồ sơ vào thư mục, ép chạy lại"*); đang tích Ép chạy lại thì nút đổi tên **"Tùy chọn · ép chạy lại"** và tô đen (kiểu nút chính). Bên trong:
  - Thanh trượt **"Hồ sơ xử lý song song"** 1 … số nhân CPU **của máy chủ** (`os.cpu_count()`), mặc định = số nhân (key `ocr_workers`, help *"Mặc định = số nhân CPU. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm."*). Máy 1 nhân / không đếm được: không vẽ thanh trượt, chú thích *"Máy 1 nhân: xử lý 1 hồ sơ một lúc."*, giá trị 1 → `p['workers']`.
  - Ô tích **"Tự xếp hồ sơ vào thư mục riêng"** (mặc định bật, key `ocr_sap_xep4`, help CB:507–509) → `p['sap_xep']`.
  - Chỉ khi `config.TESSERACT_ENABLED` (hiện tắt): nút chọn ngang **"Engine"** `llm` / `tesseract` (key `ocr_engine`); không thì `p['engine'] = 'llm'`.
  - Ô tích **"Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị"** (mặc định tắt, key `ocr_ghi_de4_<phiên>`, help CB:514–517) — **chỉ hiện khi** đơn vị đã có hồ sơ được OCR (`tt_dv['da_ocr']`) hoặc phiên đã có kết quả OCR → `p['ghi_de']`.
  - Chế độ máy, địa bàn đã khai danh sách đã làm và đọc được (`da_lam.hay_none()`): ô tích **"Kể cả hồ sơ đã làm (Biểu 1)"** (mặc định tắt, key `ocr_ke_ca_da_lam4`) → `p['ke_ca_da_lam']`; khai mà không đọc được: chú thích *"⚠ {câu cảnh báo}"*. Chế độ kho không đọc danh sách này.
- Đơn vị **có hồ sơ**: hàng ô số (key `ocr_so_lieu4`): **"Hồ sơ"**, **"Đã OCR"**, **"Chưa OCR xong"** (chỉ khi > 0; help *"Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ"*), **"Đã làm (Biểu 1)"** (chỉ khi > 0), **"Chờ OCR"**. Cách tính (CB:526–540): `làm = mọi hồ sơ` nếu Ép chạy lại, không thì `chưa OCR + chưa OCR xong`; trừ hồ sơ có mã trong danh sách đã làm (trừ khi tích *Kể cả*); `Chờ OCR = số hồ sơ còn lại`; `số PDF = tổng PDF của các hồ sơ đó`.
- Câu trên nút Chạy: `commands.cau_don_vi(tt_dv, ép)` (CMD:103) + (khi có PDF) ` · {n} PDF (~{n×2,2} trang) → ước OCR khoảng {thời gian} với {w} hồ sơ song song` + `.`; ước = `TT.uoc_thoi_gian_ocr(n×2,2, w)` = trang × 12 giây / (w × 4).
- Đơn vị **chưa có hồ sơ**: khung xanh dương *"Đơn vị chưa có hồ sơ — bấm 📎 cạnh ô Chế độ để tải lên."*
- Lệnh: `4_ocr_processor.py --don-vi TÊN --engine llm --workers N [--khong-sap-xep] [--ke-ca-da-lam] [--ghi-de]`; Ép chạy lại kèm cảnh báo vàng *"Ép chạy lại: kết quả OCR cũ của phiên "P" (nếu có) được dời vào dot/P/_cu_<thời gian>/ (không xóa)[ ngay trên Drive] rồi OCR lại tất cả hồ sơ của đơn vị TÊN (tốn hạn mức); phiên cũ theo ngày để nguyên"*.

**(b) OCR mới, đang ở "(cả xã)" của địa bàn có thon.json** (CB:485–490): không nút 📎, không Tùy chọn, không truyền `don_vi` → lỗi dựng lệnh *"Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô "Thôn / TDP" của thanh bên"*, nút Chạy khóa. Thư mục cả xã cũ còn hồ sơ: khung vàng *"{n} hồ sơ chưa chia vào thôn (trong `dau_vao/ho_so_quet/{đơn vị}/`) — chuyển vào `dau_vao/ho_so_quet/<Thôn>/` rồi OCR theo thôn."*

**(c) OCR đơn ĐKĐĐ (chưa có GCN)** (CB:547–585):
- "(cả xã)": khung vàng *"Chọn một thôn ở ô "Thôn / TDP" của thanh bên — đơn đăng ký cũng OCR theo từng thôn (`dau_vao/bieu_mau_da_ky/<Thôn>/`)."*
- Một thôn: `p['don_vi']`, `p['batch_id'] = ddk_<thôn>`, `p['loai'] = 'ddk'`. Chế độ kho: khung đỏ *"OCR đơn đăng ký chưa chạy được trên kho Drive — chạy trên máy."* (lệnh cũng bị chặn). Chế độ máy:
  - chưa khai mã xã: khung đỏ *"Địa bàn chưa khai mã xã — bấm bánh răng ⚙ ở dòng *Mã xã* dưới ô *Phường / xã* của thanh bên → **✎ Mã xã** (5 chữ số, Cẩm Lý `07519`). Mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cần mã này."*;
  - nút **"Tùy chọn"** (key `ocr_tuy_chon4d`, help *"Ép chạy lại"*): ô tích **"Ép chạy lại: OCR lại tất cả hồ sơ đơn của thôn"** (key `ocr_ghi_de4d_<phiên ddk>`) khi đã có kết quả, không thì chú thích *"Chưa có kết quả để chạy lại."*; `p['engine'] = 'llm'`;
  - chú thích nêu thư mục nguồn và quy tắc đặt mã (CB:568–571);
  - có file nằm rời: khung vàng *"{n} file nằm rời ngay trong thư mục thôn (không thuộc hồ sơ nào) sẽ bị bỏ qua: {5 tên đầu}…"*;
  - có hồ sơ: ba ô số (key `ocr_so_lieu4d`) **"Hồ sơ"**, **"Đã OCR"**, **"Chờ OCR"**; câu *"Thôn có {N} hồ sơ đơn, {M} đã OCR — lần này OCR {K} hồ sơ[ (ép chạy lại)]."*; chưa có: khung xanh dương *"Thôn chưa có hồ sơ đơn — chép thư mục hồ sơ vào thư mục trên rồi bấm ▶ Chạy."*
  - Không có nút 📎 cho chế độ này (hồ sơ chép bằng Explorer).
- Lệnh: `4_ocr_processor.py --don-vi TÊN --loai ddk --engine llm [--ghi-de]` (không truyền `--workers`). Lỗi chặn: *"OCR đơn đăng ký cần mã xã của địa bàn — …"*, *"OCR đơn đăng ký chưa chạy được trên kho Drive — chạy trên máy (KHO_BACKEND=local)"*.

**(d) Chỉ tạo lại bảng rà soát** (CB:586–590): cùng hàng ô Chế độ là ô **"Phiên cần dựng lại bảng rà soát"** (key `ocr_batch_id4b`, rộng 300 px): phiên của đơn vị đứng đầu nếu đã OCR, rồi mọi phiên đã chạy Bước 4 (`paths.list_batches()`, kể cả chưa xong). `p['batch_id']`, `p['chi_tao_ra_soat'] = True`. Lệnh `4_ocr_processor.py --dot PHIÊN --chi-tao-ra-soat`; không có phiên → *"Bước 4 cần chọn phiên đã OCR"*. Chế độ này không kiểm model OCR.

**Kiểm model OCR** (CB:640–646): Bước 4 có `p['engine'] == 'llm'` (chế độ a và c) → `commands.ket_noi_ocr()` (nhớ 30 giây); không gọi được → khung xanh dương **"Máy này không gọi được model OCR ({lý do}). OCR chỉ chạy ở máy có 9router — chạy chế độ này ở máy đó. Máy này vẫn chạy được Chỉ tạo lại bảng rà soát và rà soát."** và nút Chạy khóa.

### 3.7 Trang OCR — Bước 5 (CB:591–623)

- **Đang ở "(cả xã)" có thon.json** — báo cáo gom: thôn "xong" = phiên `ocr_<thôn>` có `tong_ket.json`. Ô chọn nhiều **"Thôn đưa vào báo cáo gom"** (key `ocr_thon5`, mặc định chọn hết, help CB:598–599) → `p['batch_ids']`. Chưa thôn nào xong: khung vàng *"Chưa thôn nào OCR xong — chọn một thôn ở ô "Thôn / TDP" của thanh bên và chạy Bước 4 trước."* Có thôn chưa xong: chú thích *"Thôn chưa OCR xong (không có trong báo cáo): {…}"*.
- **Còn lại**: hai ô một hàng — **"Phiên OCR đã rà soát"** (key `ocr_batch_id5`): phiên của đơn vị đứng đầu nếu đã xong, rồi mọi phiên Bước 4 đã xong (kể cả phiên `ddk_…`, phiên theo ngày cũ) → `p['batch_id']`; **"Bảng rà soát"** (key `ocr_ra_soat5`, hiện tên file): `paths.list_ra_soat(phiên)` mới nhất trước (`ra_soat.xlsx`, `ra_soat_moi_*.xlsx`) → `p['ra_soat']`. Chưa có phiên xong: khung vàng *"Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước."*
- Cả hai cách, hàng dưới hai ô: **"Chế độ xuất"** (key `ocr_mode5`): *"Chỉ xuất khi mọi dòng đạt chuẩn"* (mặc định) / *"Tách: dòng chưa đạt sang sheet riêng"* (help *"Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet "Chưa đạt chuẩn"."*) → `p['tach_chua_dat']`; **"Xuất kèm hồ sơ GCN/GT"** (key `ocr_xuat_ho_so5`): *"Không xuất"* (mặc định) / *"Mỗi hồ sơ một thư mục"* → `theo-ho-so` / *"Chung một thư mục"* → `chung` (help CB:619–622) → `p['xuat_ho_so']`; **chế độ kho: ô khóa và giá trị luôn `None`**.
- Lệnh: `5_export_ocr_report.py --dot PHIÊN [--ra-soat BẢNG] [--tach-chua-dat] [--xuat-ho-so …]` (`--ra-soat` chỉ truyền khi một phiên và tên bảng khác `ra_soat.xlsx`); gom: `--dot P1 P2 …`. Lỗi chặn: *"Bước 5 cần chọn phiên Bước 4"* (+ *" — chọn ít nhất một thôn"* ở chế độ gom), kho + nhiều thôn: *"Báo cáo gom nhiều thôn chưa chạy được trên kho Drive — chọn một thôn, hoặc chạy trên máy"*, kho + xuất hồ sơ: *"Xuất kèm thư mục hồ sơ chưa chạy được trên kho Drive — chọn "Không xuất", hoặc chạy trên máy"*. Cảnh báo chế độ tách: *"Dòng chưa đạt chuẩn (chưa kiểm hoặc thiếu C/D/I/J) sẽ nằm ở sheet "Chưa đạt chuẩn", không có trong BIEU 01"*.

### 3.8 Chế độ kho: bọc lệnh (CMD:137–160)

Mọi bước ở chế độ kho thành `chay_tren_kho.py --buoc N [--dot MÃ] -- <script> <tham số>`; tham số là đường dẫn tuyệt đối trong thư mục địa bàn đổi thành `kho:<đường dẫn trong địa bàn>`; đường dẫn ngoài địa bàn → lỗi *"{đường dẫn} nằm ngoài thư mục địa bàn — trên kho Drive chỉ dùng được file trong địa bàn"*. Luôn kèm cảnh báo vàng *"Chế độ kho Drive: kéo đầu vào về vùng tạm, chạy, đẩy kết quả lên kho rồi xóa bản trên máy"*. `--dot` của bộ chạy lấy từ `p['run_id']` / `p['dot']` / `p['batch_id']`.

### 3.9 Nút ▶ Chạy (CB:627–673)

- Nút chính **"▶ Chạy"** (key `<luồng>_chay`; viên đen cao 40 px, rộng theo chữ), không có chữ bên cạnh.
- Khóa khi: dựng lệnh lỗi (`ValueError` của `build_argv` → khung đỏ ngay trên nút), hoặc không gọi được model OCR, hoặc **đang có bất kỳ việc nào chạy**.
- Lý do khóa hiện khi rê chuột: việc của trang này đang chạy *"Đang có việc chạy — chờ xong hoặc dừng ở thanh trên."*; việc của trang khác *"Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó."*; không gọi được model *"OCR chỉ chạy ở máy có 9router."*
- Bấm: (kho + Bước 1) qua chốt `_ghi_de_buoc1_moi`; rồi `runner.start(commands.nhan_buoc(stage, luong), script, args, extra_env=commands.moi_truong_chay())`; ghi `viec_cuoi`; đặt cờ `chon_dot_sau` (đang ở Phiên mới) và `bo_ghi_de4` (đang tích Ép chạy lại); vẽ lại. `runner.start` từ chối (tab khác vừa chạy việc) → khung đỏ *"Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong."*

### 3.10 Khung kết quả lần chạy gần nhất (CB:678–737)

Chỉ khi runner có việc gần nhất, **không đang chạy**:

- **Việc thuộc luồng này, mã thoát 0** — khung viền:
  - chế độ máy: khung xanh **"{nhãn} — xong sau {đã trôi}"** + (khi tab này là tab đã bấm Chạy) **". Kết quả: `{đường dẫn tương đối}`"** và nút **"📂 Mở thư mục"** (key `<luồng>_mo_thu_muc`);
  - chế độ kho (và tab này đã bấm Chạy): **"{nhãn} — xong sau {đã trôi}. Kết quả trên kho: `{đường dẫn trên kho}`"**; có link → nút **"Mở trên Drive"** và nút tải **"⬇ Tải về"** (key `<luồng>_tai_ve_kho`, help *"Lưu {tên} về máy này — đọc thẳng từ kho lúc bấm, không cần mở Drive"*);
  - các dòng thống kê sau dòng ✅ của log (`tom_tat_log()['ket_qua'][1:]`, tối đa 3 dòng); kho: đường dẫn vùng tạm đổi sang đường dẫn trên kho (`KHO.bo_vung_tam`);
  - Bước 4 không phải chế độ chỉ tạo bảng: câu `TT.cau_ket_qua_ocr_don_vi(TT.tom_tat_ocr_don_vi(log))` (ví dụ *"Đã OCR thêm 2 hồ sơ, bỏ qua 3 đã có — phiên ocr_p có 5 hồ sơ. …"* / *"Không có hồ sơ mới cần OCR — bỏ qua 3 hồ sơ đã có. …"*) rồi **"Tiếp theo: **[Rà soát OCR](ra_soat_ocr)** đối chiếu từng dòng mới với ảnh, rồi chọn **Bước 5 — Báo cáo Excel** trên thanh bước để xuất (báo cáo gồm mọi hồ sơ của phiên; chọn "(cả xã)" ở thanh bên để gom nhiều thôn)."**;
  - Bước 2: *"Tiếp theo: nhập cột vàng ở trang [Sổ theo dõi](so_theo_doi) rồi chạy **Bước 3 — Đơn Word**."*; Bước 3: *"Luồng Excel xong — đơn Word trong bieu_mau/ của phiên."*; Bước 5: *"Xong — Bước 5 cũng đánh dấu "Đã thu GCN" vào sổ theo dõi theo mã tờ-thửa (kết quả ở mục [5] của Log). Bàn giao file báo cáo và thư mục hồ sơ của phiên (trang Hỏi đáp → Hướng dẫn chi tiết mục 7)."*;
  - còn bước kế (`commands.buoc_ke`) và thanh bước chưa ở bước đó: nút **"Sang {nhãn bước kế}"** (biểu tượng mũi tên, key `<luồng>_sang_buoc`) — bấm là thanh bước chuyển.
- **Việc thuộc luồng này, mã thoát khác 0** (kể cả bị Dừng): khung đỏ **"{nhãn} — dừng vì lỗi sau {đã trôi}. Dòng lỗi dưới đây và khối Log nói nguyên nhân — sửa rồi bấm ▶ Chạy lại."** + tối đa 3 dòng lỗi cuối của log (dòng `✗`, dòng cuối traceback; qua `thong_bao.dong_log`, bỏ dòng `Traceback`, bỏ trùng), mỗi dòng dạng mã.
- **Việc không phải một bước** (kể cả đang chạy): chú thích *"Việc {đang chạy|gần nhất} là "{nhãn}""* + *" — log ở khối Log bên dưới."* (việc Đẩy tiếp lên kho) hoặc *" — log ở trang [Báo cáo ngày](bao_cao_ngay)."* / *" — log ở trang Bản đồ."*
- **Bước của luồng kia đã xong**: chú thích *"Việc gần nhất là "{nhãn}" — kết quả và log ở trang {tên trang}."*

### 3.11 Khối Log (CB:742–765)

- Mục gập **"Log"**, mở sẵn khi có việc gần nhất thuộc luồng này.
- Thanh lọc (nhãn ẩn "Hiện", key `<luồng>_loc_log`): **"Tất cả"** (mặc định) / **"Chỉ cảnh báo & lỗi"**.
- Nút **"⬇ Tải log (.txt)"** (key `<luồng>_tai_log`) chỉ khi runner có file log; tên tải về = tên file log đổi đuôi `.txt`; nội dung UTF-8 có BOM, **đọc lúc bấm**.
- Khung log cao 520 px, nền tối, chữ đơn cách; nội dung = 3000 dòng cuối của log việc đang chạy / vừa xong **của cả ứng dụng** (có thể là việc của trang khác); tự làm mới 1 giây khi đang chạy. Chưa có gì: *"(chưa có)"*. Quy tắc hiển thị (LV):
  - ẩn dòng nhiễu chứa `UserWarning`, `warn(msg)`, `Multiple definitions in dictionary`, `site-packages`;
  - tô màu theo `classify` (LV:65): lỗi (`✗`, `Traceback`, `Error…`, `CHƯA ĐẠT`), cảnh báo (`⚠`), đạt (`✓`, `✅`), xong (`⏱`), bước (`[k] …`), kẻ (`===`, `---`), gạch đầu dòng (`•`, `-`, 📁 📄 📊);
  - Bước 4: gom dòng theo hồ sơ thành khối gập — tiêu đề là dòng tổng kết `• [i/N] <Mã>: …` kèm *"(K/N trang chưa OCR — nguyên nhân)"*, hoặc khi chưa xong *"• <Mã>: đang đọc… x/y trang, z trang lỗi"*; khối chỉ có dòng ✗ (đang lọc) hiện như dòng thường;
  - dòng `↳ …` gom vào khối gập của dòng ngay trên, tiêu đề thêm *"(N mục — bấm ▸ để xem)"*;
  - lọc *Chỉ cảnh báo & lỗi*: giữ dòng lỗi / cảnh báo / bước / đạt / xong; dòng `↳` giữ theo dòng nó thuộc về;
  - nhớ vị trí cuộn và khối đang mở qua mỗi lần làm mới; đang ở cuối (cách đáy dưới 40 px) thì tự theo dòng mới.

---

## 4. Trạng thái

### 4.1 `st.session_state` (theo từng phiên trình duyệt / tab)

| Khóa | Ý nghĩa | Mô hình mới |
|---|---|---|
| `excel_chon_dot`, `excel_ma_dot_moi` | Phiên đang làm / mã phiên mới | Trạng thái trình duyệt; kiểm mã ở API |
| `excel_chon_dot_sau` | Mã vừa chạy với Phiên mới — chờ phiên xuất hiện để chuyển ô | Trạng thái trình duyệt: sau khi việc xong tải lại danh sách phiên, có mã đó và ô còn ở Phiên mới thì chuyển; việc xong mà không có thì bỏ |
| `<luồng>_stage_sel` | Bước đang chọn | Trạng thái trình duyệt (có thể đưa lên query của route) |
| `excel_moi`, `excel_cu`, `excel_dxl`, `excel_dxl_sheet` | File và sheet (chung Bước 0–1) | Trạng thái trình duyệt; gửi **tên file**, máy chủ quy ra đường dẫn |
| `excel_tdp1_<file>`, `excel_tdp1_khac_<file>` | TDP của phiên, theo file đang chọn | Trạng thái trình duyệt; đổi file → gọi lại gợi ý và đặt lại ô |
| `excel_run_id2` | Phiên Bước 1 làm đầu vào Bước 2 | Trạng thái trình duyệt |
| `ocr_mode4`, `ocr_workers`, `ocr_sap_xep4`, `ocr_engine`, `ocr_ke_ca_da_lam4`, `ocr_batch_id4b` | Tùy chọn Bước 4 | Trạng thái trình duyệt → tham số API. Lưu ý: nội dung hộp Tùy chọn của Streamlit **luôn được tính dù hộp đóng**, nên `workers` / `sap_xep` / `engine` luôn có giá trị — Vue phải đặt mặc định rõ ràng (`workers` = số nhân CPU máy chủ, lấy từ API) |
| `ocr_ghi_de4_<phiên>`, `ocr_ghi_de4d_<phiên ddk>` | Ép chạy lại (theo phiên: đổi thôn là ô khác) | Trạng thái trình duyệt, khóa theo phiên |
| `ocr_bo_ghi_de4` | Cờ một lần: lượt sau bỏ tích Ép chạy lại | Bỏ — sau khi gọi chạy thành công đặt `ghi_de = false` |
| `ocr_thon5`, `ocr_batch_id5`, `ocr_ra_soat5`, `ocr_mode5`, `ocr_xuat_ho_so5` | Tham số Bước 5 | Trạng thái trình duyệt |
| `<luồng>_tai_len_n` | Bộ đếm đổi key ô tải file để làm trống | Bỏ |
| `<luồng>_tai_len_kq`, `<luồng>_tai_len_loi` | Kết quả lần tải vừa rồi, giữ qua một lượt vẽ lại | Bỏ — là thân phản hồi của lời gọi tải lên |
| `excel_b1_da_bao` | Chế độ kho: lượt vẽ trước đã cảnh báo ghi đè cho mã phiên nào | Trình duyệt gửi kèm lời gọi chạy "đã thấy cảnh báo ghi đè của phiên X" |
| `<luồng>_loc_log` | Bộ lọc log | Trạng thái trình duyệt |
| `<luồng>_was_running` | Cờ để chỉ vẽ lại cả trang một lần khi việc xong | Bỏ |
| `viec_cuoi` (chung hai trang) | `{luong, stage, ket_qua, chi_tao_ra_soat}` của lần bấm Chạy gần nhất **ở tab này** | Nên thành **dữ liệu kèm việc ở máy chủ** (mục 13, câu hỏi 1) |

Widget không được vẽ trong một lượt thì Streamlit bỏ trạng thái của nó. Hệ quả đang có: (a) rời trang rồi quay lại là mọi ô về mặc định (bước đầu, Phiên mới, file đầu…); (b) ngay trong trang, sang bước khác rồi quay lại thì các ô **của bước cũ** cũng về mặc định (ô *Chế độ* về *OCR mới*, *Ép chạy lại* bỏ tích, số hồ sơ song song về số nhân CPU, *File TDP mới* về file đầu — trừ khi bước mới vẫn vẽ ô đó, như Bước 0 ↔ Bước 1). Xem câu hỏi 2 ở mục 13.

`viec_cuoi` chỉ so **luồng + số bước** với việc gần nhất của runner (CB:682): tab này từng chạy Bước 4 cho thôn A, sau đó tab khác / trang Tiếp nhận chạy Bước 4 cho thôn B thì khung kết quả ở tab này gắn đường dẫn của thôn A cho việc của thôn B. Đưa đường dẫn kết quả về dữ liệu kèm việc ở máy chủ thì hết.

### 4.2 Trạng thái chung cả tiến trình máy chủ (mọi tab)

| Thứ | Ở đâu | Mô hình mới |
|---|---|---|
| Việc đang chạy / gần nhất: nhãn, argv, giờ bắt đầu / kết thúc, mã thoát, file log, 5000 dòng log cuối, số việc đã xong | `JobRunner` (RN:23) — trong bộ nhớ, **mất khi khởi động lại máy chủ** | Trạng thái tiến trình máy chủ, phục vụ qua API việc dùng chung |
| Địa bàn đang làm | `config.DIA_BAN` + `data/cau_hinh.json` | Trạng thái máy chủ; lời gọi ghi nên gửi kèm địa bàn mình đang thấy (mục 7.5) |
| Thôn / TDP đang chọn (= đơn vị OCR) | `data/cau_hinh.json["tdp"][địa bàn]` | Như trên |
| Kết quả kiểm model OCR | `commands._ket_noi_ocr` (CMD:88): nhớ 30 giây, khóa = bộ (địa chỉ, khóa API) của các nhà cung cấp đang có khóa | Giữ ở máy chủ, endpoint riêng (không chặn vẽ trang) |
| Nhớ đệm kho | `KHO._nho` (mục 4.3) | Giữ ở máy chủ |

### 4.3 Nhớ đệm chế độ kho (`KHO._nho_tam`, KHO:208) dùng cho trang này

| Khóa | Nội dung | Hạn | Bỏ nhớ khi |
|---|---|---|---|
| `('con', <thư mục>)` | Con trực tiếp của một thư mục (Excel TDP…) | 60 s | Tải Excel lên (`lam_moi(('con', goc))`); Bước 2 xong; ↻ |
| `('phien', <dot/>)` | Cây phiên: thư mục phiên, file trong phiên, `phan_loai/`, `bieu_mau/`, `bao_cao/` | 60 s | Bước 1, 3, 4, 5 xong; ↻ |
| `('tdp', <id file>)` | TDP của phiên từ `phan_loai.json` | 24 giờ, theo phiên bản file | — |
| `('buoc1', <đường dẫn>)` | Phiên đã có kết quả Bước 1 chưa | 60 s | Bước 1 xong; lúc bấm Chạy Bước 1 (`quen_buoc1`); ↻ |
| `('don_vi', địa bàn, đơn vị)` | `tinh_trang_don_vi` trên kho | 60 s | Tải hồ sơ lên; Bước 0 / 4 xong; ↻ |
| `('link', <đường dẫn>)` | URL mở trên Drive | 600 s (chưa có file: 60 s) | Mọi bước 1–5 xong; ↻ |

Việc chạy xong bỏ nhớ theo bảng `KHO._VIEC_DOI` (KHO:120) trong `lam_moi_sau_viec` — một lần cho cả tiến trình (mốc `(id(runner), số việc đã xong)`). Chế độ máy không nhớ gì: mỗi lượt vẽ đọc lại đĩa (`list_dot`, `tinh_trang_don_vi`…).

### 4.4 Dữ liệu chờ

Trang không giữ dữ liệu nhập dở cần lưu; thứ "chờ" duy nhất là file đang chọn trong ô tải lên (tải ngay khi chọn) và các cờ một lần ở 4.1.

---

## 5. Thao tác → hàm → API

Đề xuất sơ bộ; tiền tố trang `/api/chay-buoc`, việc dùng chung `/api/viec`. Mọi lỗi trả `{thong_bao}` đã qua `thong_bao.cau_loi`.

| # | Hành động | Hàm Python đang gọi | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|---|
| 1 | Mở trang; đổi địa bàn / thôn; việc vừa xong | `paths.list_dot` (PATHS:89) + `commands.loc_dot_theo_luong` (CMD:77); OCR: `paths.don_vi_ocr` (191), `config.loi_don_vi`, `config.phien_ocr_cua`, `paths.list_thon` (131), `paths.tdp_hien` (126), `paths.don_vi_trung_phien` (199); kho: `KHO.lam_moi_sau_viec`, `KHO.loi_gan_nhat` | Đọc `dot/*/` (có `phan_loai/PHAN_LOAI_DAT.xlsx`, `manifest.json`, `ho_so/`, `tong_ket.json`; đọc `phan_loai/phan_loai.json`), `thon.json`, `data/cau_hinh.json`; kho: liệt kê `dot/` trên Drive | `GET /api/chay-buoc/ngu-canh?luong=excel` hoặc `ocr` → `{che_do, dia_ban, loi_kho, buoc:[{so, ten, nhan}], phien:[{ma, tdp, tdp_suy, phan_loai, ocr, ocr_xong}], ma_phien_goi_y, don_vi:{ten, loi, phien, phien_ddk, ca_xa, thon:[…], trung_phien:[…]}, so_nhan_cpu, tesseract_bat}` |
| 2 | Chọn phiên / gõ mã phiên mới | `config.loi_ma_phien` (CFG:320); `tien_trinh.trang_thai_dot` (TT:45; kho `KHO.trang_thai_phien`, 531) | Đọc sự tồn tại file trong `dot/<mã>/`, `theo_doi/THEO_DOI_GCN.xlsx` | `GET /api/chay-buoc/trang-thai-phien?ma=…` → `{loi_ma, trang_thai:{0:null,1:'xong',…}}` |
| 3 | ↻ Đọc lại kho | `KHO.doc_lai` (112) | Bỏ nhớ đệm | `POST /api/kho/doc-lai` (dùng chung) |
| 4 | Vào Bước 0 / 1: danh sách Excel | `paths.list_raw_excel` (62), `_ten_hien` (CB:51) | Đọc `dau_vao/excel/*.xls*` (kho: liệt kê Drive) | `GET /api/chay-buoc/tep-excel` → `[{ten, ten_hien}]` |
| 5 | Chọn File TDP mới (Bước 1) | `config.tdp_tu_ten_file` (CFG:165), `paths.list_tdp` (112), `config.chuan_tdp` | Đọc như #1 | `GET /api/chay-buoc/goi-y-tdp?tep=…` → `{goi_y, lua_chon:[…], mac_dinh}`; quy tên gõ tay về TDP đã có làm ở máy chủ lúc kiểm lệnh |
| 6 | ⬆ Tải lên kho (Excel, chỉ chế độ kho) | `KHO.tai_len_excel` (790) | Ghi `dau_vao/excel/<tên>` trên kho (không đè; kho ≥ 95 % từ chối) | `POST /api/chay-buoc/tai-len-excel` (multipart nhiều file) → `[{ten, dich, ghi_chu}]`; 409 / 507 kèm `thong_bao` |
| 7 | Vào Bước 4 OCR mới; đổi tùy chọn | `paths.tinh_trang_don_vi` (217), `da_lam.hay_none` / `chia_theo_ma`, `commands.cau_don_vi` (CMD:103), `tien_trinh.uoc_thoi_gian_ocr` (TT:225), `tien_trinh.dinh_dang_giay` | Đọc `dau_vao/ho_so_quet/<đơn vị>/**`, `dot/*/ho_so/<Mã>/`, `dot/ocr_<…>/tong_ket.json`, `dia_ban.json` + file Biểu 1 | `GET /api/chay-buoc/ho-so-don-vi?ghi_de=&ke_ca_da_lam=&workers=` → `{co_ho_so, ho_so, da_ocr, chua_xong, da_lam, cho_ocr, so_pdf, uoc, cau, co_the_ep, da_lam:{ten_tep, canh_bao}, chua_chia_thon}` |
| 8 | 📎 Chọn File / Chọn Thư mục | `_luu_ho_so` (CB:108) → máy `ingest.luu_tai_len` (ingest:683), kho `KHO.tai_len_ho_so` (809); `_ket_qua_tai_len_ho_so` (CB:120) | Ghi `dau_vao/ho_so_quet/<đơn vị>/<Mã>/<file>` (máy: qua `.part` rồi đổi tên; ghép ảnh → PDF, ảnh gốc vào `<Mã>/_anh_da_ghep/`); không đè | `POST /api/chay-buoc/tai-len-ho-so` (multipart; mỗi phần kèm **đường dẫn tương đối**) → `{ghep:[…], nhan:{so_file, ho_so:[…]}, da_ocr_tu_truoc:[…], bo:[{ten, ly_do}]}`; 423 khi Bước 0 / 4 của đơn vị đang chạy |
| 9 | Vào Bước 4 OCR đơn ĐKĐĐ | `paths.tinh_trang_ddk` (210) → `config.tinh_trang_ddk` (CFG:662) | Đọc `dau_vao/bieu_mau_da_ky/<đơn vị>/`, `dia_ban.json` | `GET /api/chay-buoc/don-dkdd` → `{thu_muc, ma_xa, ho_so, da_ocr, cho_ocr, roi:[…], co_the_ep, phien}` |
| 10 | Bước 4 (engine llm): kiểm model | `commands.ket_noi_ocr` (CMD:91) → `llm_ocr.kiem_ket_noi` | Gọi `GET <base_url>/models` (3 s) | `GET /api/chay-buoc/ket-noi-ocr` → `{ok, ly_do}` |
| 11 | Vào Bước 4 tạo lại bảng / Bước 5 | `paths.list_batches` (175), `paths.list_ra_soat` (180) | Đọc `dot/*/`, `dot/<mã>/ra_soat*.xlsx` | Lấy từ #1 (`phien` có `ocr`, `ocr_xong`); `GET /api/chay-buoc/bang-ra-soat?ma=…` → `[ten]` |
| 12 | Đổi bất kỳ ô tham số (mỗi lượt vẽ) | `commands.build_argv(stage, p)` (CMD:137) | Đọc: tồn tại `PHAN_LOAI_DAT.xlsx` của phiên, sổ theo dõi, mã xã; kho: `KHO.co_ket_qua_buoc1` | `POST /api/chay-buoc/kiem-lenh` `{luong, buoc, tham_so}` → `{loi, canh_bao:[…], ket_qua_du_kien}` — không trả argv (giao diện không hiện lệnh) |
| 13 | ▶ Chạy | `_ghi_de_buoc1_moi` (CB:254), `commands.build_argv`, `commands.nhan_buoc`, `commands.moi_truong_chay` (CMD:293), `runner.start` (RN:66), `commands.ket_qua_duong_dan` (CMD:298) | Ghi `data/_he_thong/log_giao_dien/<yyyymmdd_HHMMSS>_<script>.log`; script ghi kết quả của bước | `POST /api/chay-buoc/chay` `{luong, buoc, tham_so, dia_ban, don_vi, da_thay_ghi_de}` → 200 `{nhan}`; 409 `{ly_do:'dang_chay' hoặc 'ghi_de_buoc1' hoặc 'ngu_canh_doi', thong_bao}`; 422 `{thong_bao}` (lỗi dựng lệnh, không gọi được model OCR) — máy chủ **tự dựng lại lệnh**, không nhận argv từ trình duyệt |
| 14 | Xem tiến độ (1 giây) | `runner.status` (RN:49), `runner.tail(400)`, `tien_trinh.doc_tien_do` (TT:109), `tien_trinh.thanh_pha_kho` (150), `commands.viec_thuoc` (CMD:52), `commands.don_vi_cua_viec` (67) | Bộ nhớ | `GET /api/viec/trang-thai` (hoặc SSE `/api/viec/su-kien`) → `{dang_chay, nhan, da_troi, ma_thoat, co_log, thuoc:{luong, buoc}, goc, qua_kho, don_vi, chi_tao_ra_soat, tien_do:{i, n, pha, pha_kho, thong_diep}, ket_qua:{…}}` |
| 15 | ⏹ Dừng → Xác nhận dừng | `runner.stop` (RN:107) | `taskkill /PID … /T /F`; log thêm `--- đã dừng theo yêu cầu ---` | `POST /api/viec/dung` |
| 16 | Xem log, đổi lọc | `runner.tail(3000)`, `logview.chi_canh_bao` (LV:159), `logview.render` (214) | Bộ nhớ | `GET /api/viec/log?tu=<số thứ tự dòng>` (hoặc SSE) → dòng mới; gom / tô màu ở Vue hoặc API trả cấu trúc từ `nhom_ho_so` + `nhom_chi_tiet` |
| 17 | ⬇ Tải log (.txt) | `_tai_log` (CB:233) → `logview.noi_dung_tai` (LV:200), `logview.ten_tai` (195) | Đọc file log; so với `runner.tail(5000)` | `GET /api/viec/tai-log` → file `.txt` UTF-8 có BOM |
| 18 | Khung kết quả | `tien_trinh.tom_tat_log` (TT:157), `tom_tat_ocr_don_vi` (183), `cau_ket_qua_ocr_don_vi` (206), `commands.buoc_ke` (CMD:43), `thong_bao.dong_log`, `KHO.bo_vung_tam` (711), `KHO.logic` (268), `KHO.link` (299) | Bộ nhớ; kho: hỏi ID file để dựng link | Trường `ket_qua` của #14: `{xong, duong_dan, dong_thong_ke:[…], dong_loi:[…], cau_ocr, buoc_ke, link_drive, ten_tai_ve}` |
| 19 | 📂 Mở thư mục | `_mo_thu_muc` (CB:226) | Mở Explorer trên máy chủ | `POST /api/chay-buoc/mo-thu-muc` (mở thư mục kết quả của việc gần nhất; không nhận đường dẫn tùy ý) |
| 20 | ⬇ Tải về (kho) | `KHO.tai_ve` (681) | Đọc kho vào RAM; thư mục → zip trong RAM (bỏ thư mục con `_…` và bản `_xem.xlsx`) | `GET /api/chay-buoc/tai-ve-ket-qua` → file hoặc `<phiên>_<thư mục>.zip`; Bước 1 tên `<phường/xã> phân loại đất.xlsx` |
| 21 | Sang Bước N; chọn bước | `_sang_buoc` (CB:249) | — | Không cần API |

---

## 6. Việc chạy lâu / chạy nền

### 6.1 Lệnh

`runner.start(nhãn, script, args, extra_env)` (RN:66): `<python> -X utf8 scripts/<script> <args>`, thư mục làm việc = gốc dự án, gộp stderr vào stdout, đọc từng dòng; môi trường thêm `PYTHONUNBUFFERED=1`, `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`, `GTDD_DIA_BAN=<địa bàn>` (`commands.moi_truong_chay`); khóa API kế thừa từ `os.environ` của máy chủ — **không** qua tham số, không vào log. Windows: nhóm tiến trình mới. Python chạy script: `GTDD_PYTHON` hoặc chính Python của máy chủ (PATHS:24).

Một việc một lúc cho **cả ứng dụng** (mọi trang, mọi tab): đang chạy mà gọi `start` → `RuntimeError("Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong.")`. Các trang khác cũng dùng runner này (Bản đồ, Báo cáo ngày, Quản trị kho, Đẩy tiếp lên kho ở thanh bên; trang Tiếp nhận tự gọi Bước 4 cho từng thôn bằng `commands.build_argv(4, {'don_vi', 'engine'})` — `ui/views/10_tiep_nhan.py:378`).

### 6.2 Tiến độ

`tien_trinh.doc_tien_do(runner.tail(400), giay_troi, kho)` (TT:109) trên 400 dòng cuối:
- `i/N` từ dòng `• [i/N]` cuối (chỉ Bước 4 in); pha từ dòng `[k] …` cuối; ước còn lại = đã trôi / i × (N − i);
- việc qua bộ chạy kho (argv[0] là `chay_tren_kho`): pha `keo` / `chay` / `day` / `kiem` / `don` theo dòng mốc `[kho] …` cuối (`TT.RE_PHA_KHO`, `PHA_THEO_DONG_KHO`); đoạn log không còn dòng mốc → `chay`, log trống → `keo`;
- thông điệp: ngoài pha `chay` là câu của bộ chạy (*"kéo đầu vào từ kho về máy"*, *"đẩy kết quả lên kho"*, *"kiểm kết quả trên kho"*, *"ghi trạng thái phiên, dọn vùng tạm"*); có i/N thì *"{i}/{N} hồ sơ — còn khoảng {thời gian}"*; không thì tên pha hoặc *"đang chạy"*.
- Bước 0, 1, 2, 3, 5 không có i/N — chỉ hiện tên pha.

### 6.3 Tự làm mới định kỳ

| Chỗ | Chu kỳ | Khi nào | Làm mới gì |
|---|---|---|---|
| `_tien_do` (CB:379) | 1 s | Đang chạy việc thuộc luồng này | Tiêu đề, dải pha, thanh tiến độ, hộp Dừng; thấy việc đã xong → vẽ lại **cả trang** |
| `_log` (CB:753) | 1 s | Đang chạy bất kỳ việc nào | Khung log (3000 dòng cuối); việc vừa xong và cờ `was_running` còn → vẽ lại cả trang (cờ bảo đảm chỉ một lần) |
| Khối trạng thái ở thanh bên (app.py:243) | 3 s | Đang chạy | *"Đang chạy: {nhãn} ({đã trôi})"*; rảnh: *"Việc gần nhất: {nhãn} — xong"* / *"… — dừng / có lỗi"* |

Khi việc xong, lượt vẽ lại cả trang làm: cập nhật trạng thái thanh bước, danh sách phiên / file, ô phiên chuyển sang phiên vừa tạo, khung kết quả, bỏ nhớ đệm kho. Mô hình mới: nhận sự kiện "việc xong" → tải lại ngữ cảnh **một lần**.

### 6.4 Trạng thái từng bước tính từ đâu

- **Thanh bước và nhãn cạnh tiêu đề** tính từ **file kết quả của phiên**, không từ runner (`tien_trinh.trang_thai_dot`, TT:45): Bước 0 luôn `None`; Bước 1 `xong` khi có `phan_loai/PHAN_LOAI_DAT.xlsx`; Bước 2 `xong` khi có sổ theo dõi của địa bàn (chung mọi phiên); Bước 3 `xong` khi `bieu_mau/` có `*/*.docx` hoặc `LY_DO_CHUA_TAO*.xlsx`; Bước 4 `xong` khi có `tong_ket.json`, `dang` khi mới có `manifest.json` hoặc `ho_so/`; Bước 5 `xong` khi `bao_cao/` có `*.xlsx`. Chế độ kho: `KHO.trang_thai_phien` (KHO:531) cùng quy tắc trên cây kho. Không có trạng thái "lỗi" hay "đang chạy" trên thanh bước; `dang` nghĩa là kết quả dở dang trên đĩa.
- **Đang chạy / xong / lỗi của lần chạy** lấy từ runner: `status()['running']`, `returncode` (0 = xong, khác 0 = "dừng vì lỗi", kể cả bị Dừng), nhận diện bước và luồng bằng `commands.viec_thuoc(argv)` (mở gói bộ chạy kho bằng `TT.mo_goi_kho`; bảng `TT.SCRIPT_BUOC`).
- Trang OCR ở "(cả xã)": thanh bước theo phiên `ocr_<xã>` (thường chưa có gì), không theo các phiên thôn.

### 6.5 Log

- Runner giữ 5000 dòng cuối trong bộ nhớ và ghi đủ ra `data/_he_thong/log_giao_dien/<yyyymmdd_HHMMSS>_<tên script>.log`; dòng cuối `--- kết thúc, mã thoát N ---`; bị dừng thêm `--- đã dừng theo yêu cầu ---`.
- Trang không liệt kê log các lần trước.
- File trên đĩa ghi qua bộ đệm nên có thể chậm hơn bộ nhớ vài KB — nút tải lấy bản nhiều dòng hơn; file mất → một dòng báo trong file tải về.

### 6.6 Dừng

- **Luôn qua xác nhận** (hộp ⏹ Dừng → nút Xác nhận dừng). `runner.stop()`: Windows `taskkill /PID <pid> /T /F` (cả cây con — Bước 4 dùng nhóm tiến trình), chờ 10 giây, không xong thì kill.
- Chỉ dừng được ở trang của luồng có việc (trang kia chỉ báo).
- Máy chủ tắt thì việc đang chạy bị dừng (`atexit.register(self.stop)`, RN:38) — phải giữ ở FastAPI (shutdown).
- Chế độ kho: dừng giữa chừng để lại vùng tạm và khóa — xử lý ở khối Kho Drive của thanh bên (*⬆ Đẩy tiếp lên kho*, *Giải phóng khóa của máy này*).
- Không có "chạy lại" riêng: bấm ▶ Chạy lần nữa (Bước 4 OCR mới chỉ làm hồ sơ chưa có kết quả / chưa xong).

---

## 7. Khác biệt theo chế độ

### 7.1 Kho Drive (`paths.tren_kho()`)

- Thêm nút **↻ Đọc lại kho** và khung lỗi **"Kho Drive: …"** ở hàng ngữ cảnh.
- Mọi danh sách (phiên, Excel, bảng rà soát, hồ sơ đơn vị, trạng thái bước) đọc từ kho, nhớ 60 giây (mục 4.3).
- Bước 0 / 1 có mục gập tải Excel lên kho (chế độ máy không có).
- Nút 📎: chỉ nhận PDF / ZIP (ảnh bị từ chối với lý do *"Ảnh chụp trên kho chưa được ghép thành PDF — ghép trên máy rồi tải PDF lên kho"*); rê chuột *"Tải lên kho hồ sơ đơn vị …"*; vòng quay *"… lên kho…"*.
- Lệnh bọc qua bộ chạy kho (mục 3.8); luôn có cảnh báo vàng "Chế độ kho Drive: …".
- Bước 1: cảnh báo ghi đè hỏi thẳng kho (nhớ 60 giây) + chốt kiểm lại lúc bấm Chạy (mục 9, điểm 9).
- Bước 3: không kiểm trước "chưa có sổ theo dõi" (bộ chạy tự báo).
- Bước 4: không ô *Kể cả hồ sơ đã làm (Biểu 1)*; chế độ đơn ĐKĐĐ chưa chạy được.
- Bước 5: ô *Xuất kèm hồ sơ* khóa; báo cáo gom nhiều thôn bị chặn.
- Đang chạy: khung tiến độ có dải pha Kéo về → Chạy → Đẩy lên → Kiểm; thanh i/N chỉ hiện ở pha Chạy.
- Xong: **Mở trên Drive** + **⬇ Tải về** thay *📂 Mở thư mục*; dòng thống kê đổi đường dẫn vùng tạm sang đường dẫn kho.
- Kho đã dùng ≥ 95 %: mọi lần tải lên bị từ chối (`KHO._chan_kho_day`, KHO:782) — khung đỏ *"Không tải lên kho được: Kho gần đầy …; chưa tải file nào lên — quản trị dọn xong thì tải lại"*; nút Chạy vẫn bấm được (bộ chạy tự không đẩy).
- Tên file tải lên: NFC; trùng tên đã có không đè; chỉ khác hoa / thường với file đã có bị từ chối; thư mục chỉ khác hoa / thường thì dùng thư mục đã có; hồ sơ cùng tên so md5 (*"đã có file này trên kho (cùng nội dung) — bỏ qua"* / *"đã có file cùng tên KHÁC nội dung trên kho — không đè; …"*).

### 7.2 `BAN_PHAT_HANH` (bản đóng gói)

`chay_buoc.py` không rẽ nhánh theo `BAN_PHAT_HANH`. Ảnh hưởng gián tiếp: bản đóng gói mặc định chế độ kho (`kho.che_do()`), nên hai trang chạy theo 7.1; thanh bên không có trang Quản trị kho. Bản `CHI_RA_SOAT` và `CHI_DOI_TEN` **không có** hai trang này (app.py:207–210).

### 7.3 Đang có việc chạy (`runner.is_running()`)

- Nút ▶ Chạy khóa ở mọi trang, mọi tab, kèm lý do khi rê chuột.
- Việc của luồng này: khung tiến độ + Dừng; việc của luồng kia: chỉ khung vàng trỏ sang trang kia; việc không phải bước: dòng chú thích.
- Nút 📎 khóa **chỉ khi** việc là Bước 0 / 4 của chính đơn vị đang chọn (so `config.chuan_tdp`); đơn vị khác vẫn tải được; tải Excel lên kho không bị khóa.
- Các ô tham số, thanh bước, ↻ Đọc lại kho vẫn dùng được.
- Thanh bên (app.py): ô Tỉnh, Phường / xã, Thôn / TDP và các nút Thêm / Danh sách / Lưu bị khóa → địa bàn và đơn vị không đổi được giữa lúc chạy.
- Khung log tự làm mới 1 giây.

### 7.4 Việc của luồng kia / việc không phải bước

Xem 3.3 và 3.10. Khung kết quả và "Tiếp theo" chỉ ở trang của luồng có việc. Khối Log thì hiện log của việc gần nhất bất kể của trang nào (mục gập đóng sẵn khi không phải việc của trang).

### 7.5 Nhiều tab cùng mở

- Runner và nhớ đệm kho chung mọi tab: tab nào cũng thấy việc đang chạy; tab cùng luồng đều dừng được.
- Hai tab bấm Chạy gần nhau: tab sau nhận *"Đang chạy: … Dừng việc đó hoặc chờ xong."*
- `viec_cuoi` theo tab: đường dẫn kết quả, nút Mở thư mục / Mở trên Drive / Tải về **chỉ hiện ở tab đã bấm Chạy**; tab khác chỉ thấy câu xong không kèm đường dẫn. Việc do trang Tiếp nhận khởi chạy cũng không có đường dẫn kết quả ở đây.
- Địa bàn và Thôn / TDP là của cả tiến trình: tab khác vừa đổi thì lần bấm kế tiếp ở tab này **bị bỏ**, trang nạp lại theo giá trị mới và báo vàng *"Địa bàn vừa được đổi ở tab khác: A → B. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần."* / *"Thôn / TDP vừa được đổi ở tab khác: …"* (app.py:619–628). **Phải giữ**: lời gọi chạy / tải lên gửi kèm địa bàn + đơn vị trình duyệt đang hiển thị, máy chủ khác thì trả 409 và không làm.
- Trạng thái ô chọn, bộ lọc log riêng từng tab.

### 7.6 Đơn vị OCR theo thôn / cả xã

| Tình huống | Bước 4 | Bước 5 |
|---|---|---|
| Địa bàn có `thon.json`, đang chọn một thôn | OCR mới và OCR đơn theo thôn đó (thư mục `dau_vao/ho_so_quet/<thôn>/`, `dau_vao/bieu_mau_da_ky/<thôn>/`; phiên `ocr_<thôn>`, `ddk_<thôn>`) | Chọn một phiên (mặc định phiên của thôn) |
| Có `thon.json`, đang chọn "(cả xã)" | OCR mới và OCR đơn **khóa**; cảnh báo hồ sơ chưa chia thôn; Chỉ tạo lại bảng vẫn dùng được | Ô chọn nhiều thôn → báo cáo gom |
| Không có `thon.json` | Đơn vị = TDP đang chọn (theo phiên Bước 1) hoặc cả phường / xã khi "(cả xã)" — OCR mới chạy được | Chọn một phiên |

---

## 8. Chỗ đang phải lách Streamlit

| Mẹo hiện tại | Ở đâu | Sang Vue |
|---|---|---|
| Hai `st.file_uploader` trong popover, CSS ẩn khung kéo thả và chữ tiếng Anh, thay bằng biểu tượng + chữ "Chọn File" / "Chọn Thư mục" (`CSS_MENU_TAI_LEN`, nhận ô thư mục qua `input[webkitdirectory]`) | CB:159–181, 204–210 | Menu thả với hai mục gọi `<input type="file" multiple>` và `<input type="file" webkitdirectory>` ẩn. **Giữ**: chọn thư mục phải gửi kèm đường dẫn tương đối (`webkitRelativePath`) để file chỉ tên loại (`GCN.pdf`) trong thư mục `<Mã>/` lấy được mã; chọn xong là tải ngay |
| Đổi key ô tải (`tai_len_n`) để làm trống; gỡ file khỏi bộ nhớ Streamlit bằng API nội bộ | CB:87–97, 202–220; KHO:721 | Không cần |
| Kết quả tải lên / lỗi đi qua `session_state` để sống qua `st.rerun()` | CB:73–79, 120–148 | Thân phản hồi của lời gọi |
| Chữ tiếng Anh cố định của ô tải ("Drag and drop files here", "Upload", "… per file") phải giải thích trong help | `HELP_TAI_LEN` (CB:45) | Hết; câu help và tài liệu nhắc chữ tiếng Anh viết lại |
| `maxUploadSize = 1024` MB, file nằm trong RAM máy chủ | `.streamlit/config.toml` | Tự đặt giới hạn ở FastAPI; cân nhắc ghi tạm ra đĩa thay vì RAM |
| CSS chèn tay cho thanh bước, nút Chạy, ô số; luật DOMPurify (trong `<style>` không viết `<` liền chữ, `/`, `!`) | app.py:132–149; CB:185–188 | Component + lớp CSS thường |
| Nhãn bước là markdown `:green[:material/check_circle:] 1 · Phân loại` | TT:83 | Biểu tượng + màu từ dữ liệu trạng thái |
| `segmented_control` cho phép bỏ chọn hết → tự về bước đầu | CB:366 | Thanh chọn một-trong-nhiều không bỏ chọn được |
| Gán `session_state` **trước khi vẽ ô** để đổi giá trị ô bằng code (`chon_dot_sau`, `bo_ghi_de4`), callback `_sang_buoc` | CB:326–338, 249 | Gán biến phản ứng trực tiếp |
| Key ô TDP gắn tên file để ô nhận gợi ý mới khi đổi file | CB:451–462 | `watch` file → gọi gợi ý, đặt lại ô |
| `_pick_file` bỏ giá trị cũ không còn trong danh sách | CB:64–66 | Kiểm khi danh sách đổi: giá trị mất → về file đầu (ô bắt buộc) |
| Nội dung popover luôn được tính dù đóng | CB:496–524 | Đặt mặc định tường minh |
| `st.stop()` giữa trang khi mã phiên / tên đơn vị sai | CB:315, 347 | Hiện lỗi, ẩn phần dưới |
| Hai fragment 1 giây + cờ `was_running` để việc xong chỉ vẽ lại cả trang một lần | CB:379, 742–763 | SSE / hỏi định kỳ; khi chuyển "đang chạy → xong" tải lại ngữ cảnh một lần |
| Nút tải nhận **hàm** để đọc file lúc bấm | CB:697, 749 | Đường link GET — máy chủ đọc lúc được gọi (giữ ý "đọc lúc bấm") |
| Khung log là HTML tự chứa trong iframe, JS nhớ cuộn / khối mở bằng `sessionStorage` | `nhung.html`; LV:23–55 | Component log thường. **Giữ**: tô màu, gom theo hồ sơ, gom `↳`, lọc, tự theo đuôi khi đang ở cuối, giữ vị trí cuộn và khối đang mở qua các lần cập nhật |
| Link sang trang khác bằng url (`ra_soat_ocr`, `so_theo_doi`, `luong_ocr`, `bao_cao_ngay`); trang Excel url rỗng nên chỉ ghi chữ | CB:239–243, 711–735 | Link router thật cho cả trang Excel |
| Mọi lượt bấm vẽ lại cả trang → danh sách file / phiên luôn mới (chế độ máy không có nút đọc lại) | toàn trang | Phải chủ động tải lại (mục 13, câu hỏi 3) |
| `📂 Mở thư mục` chạy `explorer` trên máy chủ | CB:226 | Giữ được vì máy chủ chỉ nghe 127.0.0.1 |

**Hành vi phải giữ nguyên**: toàn bộ nhãn, câu báo và điều kiện ở mục 3; các chốt an toàn mục 9; một việc một lúc; dừng có xác nhận; tải lên không đè; thứ tự và mặc định của các ô chọn; Bước 0 và Bước 1 chung lựa chọn file; ô Ép chạy lại chỉ có hiệu lực một lần bấm; ô phiên tự chuyển sang phiên vừa tạo; khung log theo quy tắc mục 3.11; giao diện không hiện lệnh dòng lệnh, mã thoát, tên lỗi Python.

---

## 9. Quy tắc nghiệp vụ và chốt an toàn đang nằm trong code giao diện

1. **Mã phiên mới** phải qua `config.loi_ma_phien` (rỗng, `.` / `..`, ký tự `/ \ : * ? " < > |`, dấu chấm cuối bị từ chối) — sai thì không vẽ thanh bước / nút Chạy (CB:345–347).
2. **Tên đơn vị OCR** phải qua `config.loi_don_vi` — sai thì trang OCR không vẽ tiếp (CB:313–315).
3. **Phiên theo luồng**: trang Excel chỉ liệt kê phiên có Bước 1 hoặc chưa có kết quả OCR (CMD:77).
4. **Một việc một lúc** cho cả ứng dụng; nút Chạy khóa khi có việc chạy; `runner.start` từ chối lần thứ hai.
5. **Dừng luôn qua xác nhận**, kèm lời dặn riêng cho Bước 4.
6. **Khóa tải hồ sơ** khi Bước 0 / 4 của chính đơn vị đang chạy; file lỡ chọn không lưu (CB:371–373, 212).
7. **Tải lên không bao giờ đè**: trùng nội dung → bỏ qua; khác nội dung → từ chối kèm cách đổi tên; tên sai cú pháp, ZIP hỏng / nguy hiểm, ZIP trong ZIP, file ẩn của Mac, ảnh không rõ mã → từ chối kèm lý do (ingest:612–719; KHO:809–852).
8. **Bước 1 cần tên tổ dân phố** (không để script tự suy); tên gõ tay quy về TDP đã có khi chỉ khác hoa / thường / cách gõ dấu; không tự gán TDP của phiên khác khi không suy được từ tên file.
9. **Cảnh báo ghi đè Bước 1**: phiên đã có `PHAN_LOAI_DAT.xlsx` → cảnh báo vàng; **chỉ bỏ** cảnh báo khi lệnh sắp chạy trùng hẳn lệnh Bước 1 vừa xong mã 0 trong runner (`lenh_vua_xong`, CMD:158–159); đổi file / TDP / mã phiên thì vẫn cảnh báo. Chế độ kho thêm chốt lúc bấm (`_ghi_de_buoc1_moi`): người dùng chưa thấy cảnh báo cho mã phiên này ở lượt vẽ trước → bỏ nhớ, hỏi thẳng kho; có kết quả → khung vàng *"{cảnh báo} (máy khác vừa chạy Bước 1 phiên này) — chưa chạy; kiểm lại rồi bấm ▶ Chạy lần nữa nếu vẫn muốn ghi đè."* và **không chạy**; bấm lần nữa mới chạy.
10. **Bước 2** cần một phiên có Bước 1; **Bước 3** (chế độ máy) cần sổ theo dõi.
11. **Bước 4 OCR mới / OCR đơn** chỉ chạy khi máy gọi được model OCR (`commands.ket_noi_ocr`, nhớ 30 giây).
12. **Cả xã có thon.json**: OCR mới và OCR đơn bị khóa — phải chọn một thôn.
13. **OCR đơn ĐKĐĐ**: cần mã xã; không chạy trên kho.
14. **Ép chạy lại**: chỉ hiện khi có kết quả để làm lại; có cảnh báo vàng nói rõ dời vào `_cu_` (không xóa) và tốn hạn mức; nút Tùy chọn đổi tên / tô đen khi đang tích; **tự bỏ tích sau một lần bấm Chạy** (CB:326–327, 669–670) — chỉ áp cho chế độ OCR mới (mục 13, câu hỏi 4).
15. **Hồ sơ đã làm (Biểu 1)** mặc định không OCR; số *Chờ OCR* và ước thời gian đã trừ; muốn OCR phải tích *Kể cả hồ sơ đã làm*.
16. **Hồ sơ vừa nhận file mà đã OCR từ trước**: cảnh báo OCR mới không đọc file mới — phải Ép chạy lại (CB:141–145).
17. **Đơn vị trùng mã phiên** (tên chỉ khác dấu / ký tự): cảnh báo vàng đầu trang.
18. **Bước 5**: cần phiên Bước 4 đã xong; `--ra-soat` chỉ truyền khi bảng khác `ra_soat.xlsx`; báo cáo gom và xuất kèm hồ sơ không chạy trên kho (ô khóa + lệnh chặn).
19. **Chế độ kho**: chỉ dùng file trong địa bàn; kho ≥ 95 % chặn tải lên.
20. **Chuẩn hóa**: mã phiên, tên sheet về NFC; TDP và đơn vị NFC + gộp khoảng trắng (`commands._chuan_p`, CMD:126); đường dẫn file giữ nguyên dạng trên đĩa; sheet đã xử lý chỉ truyền khi khác `BIEU 01`.
21. **Không lộ code**: lỗi qua `thong_bao.cau_loi`; dòng lỗi log qua `thong_bao.dong_log` (bỏ `Traceback`, bỏ trùng); không hiện lệnh, mã thoát, pid.
22. **Địa bàn truyền cho script qua `GTDD_DIA_BAN`**; khóa API không qua tham số / log.
23. **Máy 1 nhân** (hoặc không đếm được nhân): không thanh trượt, `--workers 1`.
24. **Tab khác vừa đổi địa bàn / thôn**: thao tác vừa bấm bị bỏ, có báo (app.py).
25. **Địa bàn / thôn không đổi được khi đang có việc chạy** (app.py khóa ô).
26. **Máy chủ tắt thì dừng việc đang chạy** (atexit).

---

## 10. Test hiện có

Tổng: **57 hàm test** chạm tới hai trang (đếm theo bảng dưới, không kể 1 test gián tiếp của trang Tiếp nhận và bộ kiểm tài liệu): khoảng **41 hàm dựng trang bằng `AppTest`** (phải viết lại thành test API) và **16 hàm thuần Python** (giữ). Test thuần của riêng `commands` / `tien_trinh` / `logview` / `runner` liệt kê ở cuối mục.

| File | Test liên quan | Hành vi canh | Sau khi chuyển |
|---|---|---|---|
| `tests/test_ui_pages.py` | 10: `test_pages_render_on_empty_project` (một phần), `test_chay_buoc_loc_phien_theo_luong`, `…_viec_cua_luong_kia`, `…_ocr_ten_don_vi_khong_dung_duoc`, `…_ocr_theo_don_vi_tren_may`, `…_ocr_ep_chay_lai_tu_bo_tich_sau_khi_chay`, `…_ocr_khoa_tai_len_khi_buoc4_cua_don_vi_dang_chay`, `…_thanh_buoc_bieu_tuong_va_nut_sang_buoc_ke`, `test_buoc4_may_khong_goi_duoc_model_khoa_nut_ocr`, `test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat` (một câu) | Trang trống vẽ được; lọc phiên theo luồng; một việc một lúc + câu trỏ sang trang kia + khung kết quả chỉ ở trang của luồng; tên đơn vị sai chặn trang; tải nhiều file + ZIP + thư mục vào đúng `<đơn vị>/<Mã>/`, không đè, câu kết quả; lệnh `--don-vi` / `--ghi-de` / `--chi-tao-ra-soat`; Ép chạy lại tự bỏ tích; khóa tải lên theo đơn vị; nút Sang bước kế; khóa nút khi không gọi được model | **Thành test API**: ngữ cảnh, tải lên, kiểm lệnh, chạy (lấy lệnh bằng runner giả như `lenh_khi_chay`), trạng thái việc. Bỏ phần canh nhãn widget / thuộc tính proto của Streamlit |
| `tests/test_rs_giao_dien.py` | 18: `TestC2cChayBuoc` (4 hàm, 11 trường hợp: máy 1 nhân, bảng rà soát hỏng không vỡ trang, file log mất, 6 mã phiên sai), `TestC4aChayBuoc` (9: CSS không có chuỗi giống thẻ, ô phiên chuyển sang phiên vừa chạy, vẫn cảnh báo ghi đè phiên đã có, việc xong chỉ vẽ lại một lần, Dừng có xác nhận, help ba ô Excel, cảnh báo Bước 1 nói tên ô, placeholder *(chưa có file)*, câu báo nói bước tiếp), `TestC4Rv` (3 test RV-1 về `lenh_vua_xong`), `TestC3ChuGiaoDien` (2: help ô Mã phiên mới, cảnh báo Ép chạy lại "không xóa") | Chốt an toàn mục 9 (điểm 1, 5, 9, 14, 23) và câu chữ | **Giữ dạng API**: mã phiên sai, máy 1 nhân, cảnh báo ghi đè + `lenh_vua_xong`, dừng, câu cảnh báo. **Bỏ** (mẹo Streamlit): `t6_101` (DOMPurify), `t5_106` (vẽ lại một lần), `t6_203` (placeholder proto), `t2_106` help đọc bằng AST của `chay_buoc.py` (đổi sang kiểm file nhãn mới) |
| `tests/test_log_buoc4_gon.py` | 2 trực tiếp: `test_noi_dung_tai_doc_luc_bam_utf8_bom_va_ten_txt`, `test_nut_tai_log_chay_buoc_la_ham_doc_luc_bam`; 4 gián tiếp ràng định dạng dòng log Bước 4 với `logview.classify` / `ERR_RE` / `_ma_cua_dong` | Tải log đọc lúc bấm, BOM, đuôi `.txt`, lấy bản nhiều dòng hơn | Test thuần giữ; test nút → test endpoint tải log |
| `tests/test_giao_dien_kho.py` | 12: 6 thuần (`test_excel_tren_kho_tai_len_chon_va_lenh`, `test_ho_so_quet_tren_kho_tai_len_va_tinh_trang_don_vi`, `test_phien_tren_kho_trang_thai_bang_ra_soat_it_truy_van`, `test_loi_kho_khong_vo_trang`, `test_buoc1_tren_kho_canh_bao_ghi_de_phien_da_co`, `test_lenh_buoc_ocr_theo_don_vi_tren_kho`) + 6 AppTest (`test_trang_chay_buoc_excel_che_do_kho`, `…_ocr_che_do_kho_theo_don_vi`, `…_ocr_ca_xa_la_don_vi_phuong`, `…_kho_tien_do_theo_pha`, `…_kho_tai_ve_ket_qua`, `…_kho_tai_ve_phan_loai_ten_phuong_xa`) | Danh sách từ kho, tải lên kho, lệnh bọc bộ chạy, dải pha, i/N chỉ ở pha Chạy, Tải về không ghi đĩa và chỉ đọc kho lúc bấm, tên file tải về | Thuần: giữ. AppTest → test API tương ứng. Các hàm `lenh_khi_chay`, `chu_tren_trang`, `CHU_CHE_DO_AN` (dùng chung nhiều file test) phải viết lại |
| `tests/test_thon.py` | 2: `test_ca_xa_khoa_buoc4_canh_bao_ho_so_chua_chia_buoc5_chon_thon` (AppTest), `test_build_argv_buoc5_nhieu_phien` (thuần) | Cả xã khóa Bước 4, cảnh báo hồ sơ chưa chia, Bước 5 chọn thôn | AppTest → test API ngữ cảnh + kiểm lệnh |
| `tests/test_xuat_ho_so.py` | 2: `test_build_argv_va_kho` (thuần), `test_giao_dien_o_xuat_ho_so` (AppTest) | Ba lựa chọn xuất hồ sơ → `--xuat-ho-so`; kho chặn | Như trên |
| `tests/test_rs_ddk_giao_dien.py` | 2: `test_build_argv_buoc4_loai_ddk` (thuần), `test_trang_chay_buoc_che_do_don` (AppTest) | Thiếu mã xã chặn; file rời cảnh báo; ba ô số; câu mã `CHUACOGIAY_…` | Như trên |
| `tests/test_hieu_nang_kho_ui.py` | 5: `test_tai_len_excel_chi_bo_nho_excel`, `test_viec_xong_bo_nho_truoc_thanh_ben_mot_lan`, `test_moi_luot_ve_khong_goi_kho`, `test_doi_dia_ban_khong_xoa_dem_van_dung_dia_ban`, `test_bam_chay_buoc1_kiem_lai_ket_qua_tren_kho` (2 trường hợp) | Trần số lời gọi Drive mỗi lượt vẽ; bỏ nhớ đúng phần; chốt kiểm lại Bước 1 lúc bấm Chạy | **Giữ ý, viết lại**: trần lời gọi Drive tính theo **mỗi lời gọi API** (hỏi định kỳ không được gọi Drive); chốt Bước 1 thành test API chạy |
| `tests/test_rs_kho.py` | 3: `test_t3_106b_trang_chay_buoc_nut_tai_len_bao_do_khong_tai`, `test_t9_204_tai_len_kho_xong_file_van_nam_trong_ram_tien_trinh`, `test_control_runner_dang_ky_atexit_dung_viec_khi_dong_app` (+ nhóm thuần `TestC5fKhoDayTaiLen`, `TestC5bTaiLen` T7-105) | Kho ≥ 95 % chặn tải lên; tải xong không giữ file trong RAM; đóng app thì dừng việc | Kho đầy + atexit: giữ dạng API. `t9_204` (bộ nhớ file của Streamlit): bỏ, thay bằng test "tải lên xong máy chủ không giữ bytes" nếu cần |
| `tests/test_ocr_lai_chua_xong.py` | 1: `test_rv4_giao_dien_san_sang_dem_chua_ocr_xong_va_cau_ket_qua` | Câu đếm có hồ sơ chưa OCR xong + ước thời gian; câu kết quả OCR lại | → test API hồ sơ đơn vị + trạng thái việc |
| `tests/test_tiep_nhan_ui.py` | 1 (gián tiếp): trang Tiếp nhận gọi `build_argv(4, …)` + `runner.start` | Dùng chung cách khởi chạy Bước 4 | Thuộc trang Tiếp nhận; nhắc để API chạy bước dùng chung được |
| `tests/test_tai_lieu_khop_ma.py` | Gián tiếp: `test_nhan_tai_lieu_neu_co_trong_giao_dien` + `test_bo_so_khop_nhan_bat_duoc_nhan_sai` (quét nhãn trong `ui/**/*.py` bằng AST theo tên hàm Streamlit), `test_tham_chieu_muc_huong_dan_chi_tiet_dung_muc` (câu "Hướng dẫn chi tiết mục 7" trong `chay_buoc.py`), `test_danh_so_buoc_theo_giao_dien` (`commands.STAGES`) | Tài liệu nêu nhãn nào thì giao diện có nhãn đó | **Bộ quét phải viết lại** để đọc nhãn ở mã Vue (đề xuất gom nhãn / câu báo của trang vào một file dễ quét) |

Test thuần Python giữ nguyên, không đổi: `tests/test_ui_core.py` (`test_build_argv_each_stage`, `test_runner_streams_log_and_rejects_parallel`, `test_runner_stop_kills_child_tree`, `test_cau_don_vi`, `test_luong_buoc_ke_nhan_viec_thuoc`, `test_build_argv_stage4_tesseract_off`, `test_logview_gom_dong_theo_ho_so`, `test_logview_danh_sach_duoi_canh_bao_thu_gon`), `tests/test_tien_trinh.py` (4 hàm; riêng câu khẳng định `nhan_thanh_buoc` sẽ đổi nếu bỏ markdown Streamlit).

---

## 11. Tài liệu phải sửa khi chuyển

| Tài liệu | Chỗ |
|---|---|
| `docs/giao-dien.md` | Tiêu đề và đoạn mở đầu (Streamlit); mục 1 (khởi động, điều hướng); **mục 3 toàn bộ** (3.1–3.7: tên file, key widget, `st.*`, fragment, CSS, DOMPurify, `session_state`); mục 9 các gạch đầu dòng về trang Chạy bước (nút ↻, Mở trên Drive / ⬇ Tải về, tải lên kho, đếm hồ sơ trên kho); mục 10 (nạp lại code, AppTest) |
| `docs/HUONG_DAN_SU_DUNG.md` | Mục 2b: đoạn khởi động, hai dòng bảng **Chạy bước Excel** (dòng 51) và **Chạy bước OCR** (dòng 55), câu "Vài chữ tiếng Anh của Streamlit không dịch được…" (dòng 63); mục 2c: đoạn **Chạy bước** (dòng 100–105); mục 4 và 5 các câu "Trên giao diện…" (dòng 153, 156, 206, 211, 213, 248, 288, 321, 336); bảng lỗi mục 6 các dòng nhắc ô tải file / chữ tiếng Anh; mục 8 Hỏi đáp (chép từ `huong_dan.HOI_DAP`) |
| `ui/core/huong_dan.py` | Mục 1–3 các câu nhắc tên trang (dòng ~39–42, 65, 84), mục `kho` (3b) dòng ~91–113, mục `buoc_0_4` (4) dòng ~121–141, mục `buoc_5` và `loi` các chỗ nhắc nút của trang (dòng ~186–266), các câu Hỏi đáp nhắc trang (dòng ~300–321, 393–402, 436, 454, 485, 497–500, 527–539). Phải khớp HUONG_DAN (test so từng chữ mục Hỏi đáp và hai dòng **Đang chạy** / **Chạy xong**) |
| `README.md` | Bảng thành phần dòng 22 (Streamlit, `ui/views/`, `ui/trang/`), cây mã dòng 83–84, đoạn test dòng 120 (số test, AppTest), mục lục docs dòng 129, ghi chú F5 / khởi động lại dòng 144 |
| `docs/bao-tri.md` | Mục 4 "Giao diện web" (quy ước key Streamlit, `st.html`, fragment, nhãn nút một họ — phần nhãn giữ, phần mẹo Streamlit bỏ) |
| `docs/kien-truc.md` | Mục 5 cây mã nguồn, mục 7 bảng thành phần (13 chỗ nhắc trang / file) |
| `docs/kho-drive.md` | Mục 8.2, 8.3, 8.4, 8.6, 8.10 (ô chọn đọc từ kho, tải lên từ trình duyệt, test giao diện kho, nhớ đệm theo lượt vẽ) |
| `docs/loi-thuong-gap.md` | 13 dòng nhắc trang Chạy bước (ô tải file, câu báo) |
| `CLAUDE.md` của dự án | Mục "Giao diện đang chạy" (F5, danh sách file phải khởi động lại) |

**Chỗ tài liệu đang lệch code (ghi theo code):**
1. HUONG_DAN dòng 55 và `docs/giao-dien.md` 3.7 (gạch "Bước 4 chỉ hai chế độ"), cùng docstring đầu `chay_buoc.py`: nói Bước 4 có **hai** chế độ — code có **ba** (`CHE_DO4`, test khẳng định ba lựa chọn).
2. HUONG_DAN dòng 105 và `huong_dan.py` dòng 109: nút **"⬇ Tải .log"** — code: **"⬇ Tải log (.txt)"** (CB:749).
3. HUONG_DAN dòng 51: thanh bước "có dấu ✓ … ● dở dang, ○ chưa chạy" — code dùng biểu tượng có màu (mục 3.2); ký tự ✓ ● ○ chỉ còn ở dải pha kho.
4. `docs/giao-dien.md` 3.6 (dòng 149): khung lỗi "… — dừng vì lỗi sau … **(mã thoát N)**" — code không in mã thoát (CB:726).
5. `docs/giao-dien.md` 3.6 (dòng 144): câu sau Bước 5 thiếu nửa đầu *"Bước 5 cũng đánh dấu "Đã thu GCN" vào sổ theo dõi…"* (CB:719); dòng 143 thiếu đuôi *"; chọn "(cả xã)" ở thanh bên để gom nhiều thôn"* (CB:711–713).
6. `docs/giao-dien.md` 3.7 (dòng 161): "chỉ sang ✎ Sửa ở dòng Mã xã" — câu trong code: *"bấm bánh răng ⚙ … → **✎ Mã xã**"* (CB:558).
7. `docs/giao-dien.md` 3.7 (dòng 155): "Bước 4 của chính đơn vị đang chạy → khóa" — code (`commands.don_vi_cua_viec`, CMD:71) còn xét cả **Bước 0** có `--don-vi`; từ khi luồng OCR bỏ Bước 0 khỏi giao diện thì không còn đường nào trên giao diện tạo ra việc đó (nhánh sót lại, vô hại).
8. RN:4 và RN:139: docstring nói `get_runner()` được bọc `st.cache_resource` ở `app.py` — `app.py:213` gọi thẳng `get_runner()` (singleton mức module).

---

## 12. Thành phần dùng chung trang cần nền móng cung cấp

1. **Dịch vụ việc** bọc `JobRunner` (một bản cho cả tiến trình): trạng thái, khởi chạy (đang bận → 409 với câu của runner), dừng, số việc đã xong / sự kiện "việc xong", dừng việc khi máy chủ tắt. Cần bổ sung vào runner: **số thứ tự dòng log tăng dần** (để gửi phần mới — bộ đệm 5000 dòng tự rụng dòng cũ), và **dữ liệu kèm việc** (trang / luồng / bước khởi chạy, đơn vị, đường dẫn kết quả, cờ chỉ tạo bảng) thay cho `viec_cuoi` theo tab. Máy chủ phải chạy **một tiến trình** (runner, `config.DIA_BAN`, nhớ đệm kho đều là biến tiến trình).
2. **Kênh đẩy trạng thái + log** (SSE hoặc hỏi 1 giây) dùng chung cho thanh bên và mọi trang có việc (Chạy bước, Bản đồ, Báo cáo ngày, Quản trị kho, Tiếp nhận).
3. **Khung đang chạy**: tiêu đề "Đang chạy … — … — …", thanh tiến độ i/N, dải pha (kho), nút ⏹ Dừng có hộp **Xác nhận dừng** (nhãn một họ cho cả app).
4. **Khung log**: tô màu theo loại dòng, khối gập theo hồ sơ và theo danh sách `↳`, lọc *Chỉ cảnh báo & lỗi*, tự theo đuôi, nhớ khối mở, nút tải `.txt`.
5. **Ô chọn file của địa bàn** (tên ngắn, mục *— không —*, chỗ trống *(chưa có file)*).
6. **Tải file lên**: nhiều file + cả thư mục (kèm đường dẫn tương đối), tải ngay khi chọn, vòng quay / tiến độ, giới hạn dung lượng, bảng kết quả (đã nhận / bỏ qua kèm lý do); tái dùng cho Excel (kho), hồ sơ quét, .dgn (trang Bản đồ).
7. **Tải về**: phản hồi luồng cho file và zip dựng trong RAM (kho).
8. **Hộp xác nhận** kiểu popover (đang dùng cho Dừng; Quản trị kho dùng cho mọi nút ghi).
9. **Bao lỗi thống nhất**: mọi lỗi qua `thong_bao.cau_loi` → `{thong_bao}`; không trả traceback, lệnh, mã thoát.
10. **Ngữ cảnh toàn cục** (store): chế độ máy / kho, địa bàn, thôn / TDP (đơn vị OCR), trạng thái đăng nhập kho, bản đóng gói; cơ chế "ngữ cảnh đã đổi ở tab khác" (gửi kèm địa bàn + đơn vị trong lời gọi ghi, 409 khi lệch); khóa đổi địa bàn / thôn khi có việc chạy.
11. **Phần kho dùng chung**: ↻ Đọc lại kho, khung lỗi "Kho Drive: …", link Mở trên Drive, nhớ đệm phía máy chủ để hỏi định kỳ không gọi Drive.
12. **Mở thư mục trên máy** (Explorer) từ một đường dẫn do máy chủ tự xác định.
13. **Biểu tượng / màu trạng thái bước** (`TRANG_THAI_BUOC`), ô số liệu (metric), nhãn trạng thái (badge), khung báo bốn mức (đỏ / vàng / xanh dương / xanh lá) nhận chữ có định dạng nhẹ (in đậm, mã, link trong ứng dụng).
14. **Đường dẫn trang ổn định** (`luong_excel`, `luong_ocr`, `ra_soat_ocr`, `so_theo_doi`, `bao_cao_ngay`) cho các link trong câu báo và đánh dấu trang cũ.
15. **Nơi gom nhãn và câu báo** để test "tài liệu khớp nhãn giao diện" quét được.

---

## 13. Độ lớn, thứ tự làm, rủi ro, câu hỏi mở

### Độ lớn: **L**

Lý do: một thân 765 dòng phục vụ 6 bước × nhiều chế độ (Bước 4 có ba chế độ, Bước 5 hai cách), hai luồng, hai chế độ máy / kho rẽ nhánh ở gần như mọi khối; tải lên file + thư mục + ZIP theo hai đường; tiến độ / log trực tiếp; 26 quy tắc / chốt an toàn rải trong code vẽ (mục 9); 57 test liên quan, trong đó khoảng 41 test dựng trang bằng AppTest phải viết lại. Bù lại phần lõi (`commands`, `tien_trinh`, `logview`, `runner`, `paths`, `kho_ui`) đã thuần Python và có test — nếu nền móng lo xong dịch vụ việc, khung log, tải lên thì phần riêng của trang cỡ M.

### Thứ tự làm đề xuất

1. Nền móng: dịch vụ việc + kênh trạng thái / log + khung log + ngữ cảnh toàn cục (dùng cho cả các trang khác).
2. API chỉ đọc của trang: ngữ cảnh, trạng thái phiên, danh sách Excel, gợi ý TDP, kiểm lệnh (chưa chạy gì) — test API từ các test `build_argv` sẵn có.
3. Luồng Excel chế độ máy trọn vòng: Bước 0 → 3, chạy, tiến độ, kết quả, Sang bước kế, ô phiên tự chuyển.
4. Luồng OCR chế độ máy: Bước 4 OCR mới (số liệu, Tùy chọn, 📎 tải lên, khóa tải, kiểm model), chế độ đơn ĐKĐĐ, Chỉ tạo lại bảng; Bước 5 (một phiên và gom).
5. Chế độ kho: ↻, tải Excel, tải hồ sơ lên kho, dải pha, Mở trên Drive / Tải về, chốt Bước 1, trần lời gọi Drive.
6. Chuyển test, viết lại bộ quét nhãn, sửa tài liệu (mục 11).

### Rủi ro

1. **Rơi chốt an toàn** vì chúng đang dựa vào "mỗi lượt bấm vẽ lại cả trang": cảnh báo ghi đè Bước 1 (kèm `lenh_vua_xong` và chốt kho), Ép chạy lại một lần, khóa tải lên, bỏ thao tác khi tab khác đổi địa bàn. Phải đưa về **máy chủ kiểm lại lúc chạy**, không tin tham số / argv từ trình duyệt.
2. **Trạng thái mức tiến trình** (`config.DIA_BAN`, thôn trong `cau_hinh.json`, runner, nhớ đệm kho, `ket_noi_ocr`) giả định một tiến trình, các luồng Streamlit; FastAPI phải một worker, lời gọi kho / đọc đĩa chặn phải chạy ở luồng phụ; không còn `nap_lai` (F5 nạp lại code).
3. **Tải lên lớn**: hiện tới 1 GB mỗi file nằm trong RAM, `ingest` nhận `bytes`, ZIP mở trong bộ nhớ; tải thư mục phải giữ đường dẫn tương đối — sai là file `GCN.pdf` mất mã hồ sơ.
4. **Tiến độ và câu kết quả đọc từ chữ trong log** (biểu thức ở `tien_trinh`, `logview`) trên cửa sổ 400 / 3000 / 5000 dòng cuối; đổi cách cấp log (gửi phần mới) dễ lệch kết quả — nên để máy chủ tính bằng đúng các hàm hiện có.
5. **Chế độ kho + hỏi định kỳ**: trước đây mỗi lượt vẽ mới đọc kho (nhớ 60 giây); nếu endpoint trạng thái bị gọi mỗi giây mà chạm Drive thì chậm và chạm hạn mức — cần trần lời gọi như `test_hieu_nang_kho_ui.py`.
6. **Test và bộ kiểm tài liệu**: khoảng 41 test AppTest mất hiệu lực; bộ quét nhãn (`test_tai_lieu_khop_ma.py`) đọc AST của lời gọi Streamlit; các hàm trợ giúp test dùng chung (`lenh_khi_chay`, `chu_tren_trang`) nằm trong file test của trang này.
7. **Đóng gói** (Nuitka, `BAN_PHAT_HANH`, `chay_giao_dien.bat`, khay hệ thống) đang gắn với lệnh chạy Streamlit — ngoài phạm vi trang nhưng chặn việc phát hành.

### Câu hỏi mở cần người quyết

1. **Đường dẫn kết quả và nút Mở thư mục / Tải về**: hiện chỉ tab đã bấm Chạy thấy (`viec_cuoi` theo tab, có thể gắn nhầm — mục 4.1). Chuyển thành dữ liệu kèm việc ở máy chủ thì mọi tab (và việc do trang Tiếp nhận khởi chạy) đều thấy đúng — chấp nhận thay đổi này?
2. **Rời trang / đổi bước rồi quay lại**: Streamlit đưa các ô không còn được vẽ về mặc định (mục 4.1). Vue giữ lựa chọn trong suốt phiên làm việc, hay đặt lại như cũ? (Đề xuất: giữ, riêng *Ép chạy lại* luôn về tắt khi rời bước / trang.)
3. **Làm mới danh sách ở chế độ máy**: hiện không có nút đọc lại vì mỗi lần bấm là vẽ lại (file vừa chép bằng Explorer hiện ngay ở lần bấm kế). Vue tải lại khi nào — khi cửa sổ lấy lại tiêu điểm / khi đổi bước, hay thêm nút ↻ cho cả chế độ máy?
4. **Ép chạy lại ở chế độ OCR đơn ĐKĐĐ không tự bỏ tích** sau khi chạy (cờ `bo_ghi_de4` chỉ đặt lại ô của OCR mới — CB:326–327 so với 563); nút Tùy chọn của chế độ này cũng không đổi tên / tô đen. Giữ nguyên hay cho giống OCR mới?
5. **Chú thích Bước 3** (CB:476) còn ghi "Đồng sử dụng = Không + đủ chủ/CCCD/địa chỉ" — quy tắc Bước 3 từ 06/11/2026 đã bỏ các điều kiện đó (`docs/cac-buoc.md` mục 4, `3_generate_forms.py`). Sửa câu khi chuyển?
6. **Việc bị Dừng** hiện ra khung đỏ "dừng vì lỗi" như lỗi thật. Giữ, hay tách câu "đã dừng theo yêu cầu"?
7. **Dòng trỏ việc không phải bước** ghi "log ở trang Bản đồ" cho mọi việc không phải Báo cáo ngày / Đẩy tiếp — sai với việc của trang Quản trị kho (CB:731–735). Khi việc có dữ liệu "trang khởi chạy" thì trỏ đúng trang?
8. **Câu "lần này OCR K hồ sơ"** (`commands.cau_don_vi`) không trừ hồ sơ đã làm (Biểu 1) trong khi ô *Chờ OCR* và ước thời gian có trừ — hai con số có thể lệch nhau. Thống nhất? — **Đã thống nhất 14/11/2026**: câu trừ hồ sơ đã làm, ghi "(bỏ D hồ sơ đã làm — Biểu 1)" (bảng mốc 14/11, [luu-tru/moc-quyet-dinh-2026-10-11.md](../luu-tru/moc-quyet-dinh-2026-10-11.md)).
9. **Tải Excel lên kho nhận `.ods`** nhưng danh sách file chỉ liệt kê `*.xls*` (PATHS:67, KHO:430) — file `.ods` tải lên không bao giờ hiện trong ô chọn. Bỏ `.ods` hay thêm vào danh sách?
10. **Chế độ kho + "(cả xã)" + chọn đúng một thôn ở Bước 5**: `p` chỉ có `batch_ids` nên lệnh bọc bộ chạy không có `--dot` (CMD:154 chỉ lấy `run_id` / `dot` / `batch_id`); đọc code thì bộ chạy sẽ dừng với *"Bước 5 trên kho cần mã phiên (--dot)"* (`scripts/kho/ke_hoach.py:114–115`). Lỗi tiềm ẩn có sẵn, chưa chạy thử để xác nhận — sửa ở `build_argv` (lấy `batch_ids[0]` khi chỉ một phiên) trước hay trong lúc chuyển?
11. **Hợp đồng API cho file**: trình duyệt gửi **tên file** (máy chủ quy ra đường dẫn trong `dau_vao/excel/`, từ chối tên lạ) thay vì đường dẫn tuyệt đối như `p` hiện nay — đồng ý?
12. **Kênh trạng thái**: SSE hay hỏi định kỳ 1 giây; tiến độ và câu kết quả tính ở máy chủ (đề xuất) hay ở trình duyệt?
13. **Chế độ máy có cần nút tải Excel lên** (hiện chỉ chép bằng Explorer; chỉ chế độ kho có khung tải)? Mặc định: giữ như cũ.
14. **Ô Engine (llm / tesseract)** chỉ hiện khi `TESSERACT_ENABLED` (đang tắt, đã chốt chỉ dùng LLM) — có cần mang sang không?
15. **Thanh bước ở "(cả xã)"** lấy trạng thái của phiên `ocr_<xã>` (thường trống) dù các thôn đã xong — giữ, hay hiện theo các phiên thôn?

---

# Bổ sung sau soát

Soát độc lập ngày 10/11/2026, đối chiếu mã ở commit 87b3579 (các file giao diện trong phạm vi giống hệt 958c9c2 — mục C). Viết tắt như đầu file; thêm **ING** = `scripts/ocr/ingest.py`, **APP** = `ui/app.py`.

## A. Sai cần sửa

1. **7.1 (và `docs/giao-dien.md`:155)** "nút 📎 trên kho từ chối ảnh với lý do *Ảnh chụp trên kho chưa được ghép…*" → sai. Trên kho `tai_len_ho_so` gọi `ingest.tep_tai_len(tep)` **không** `anh=True` (KHO:834) nên ảnh (trong ZIP hay thư mục) bị từ chối với câu **"chỉ nhận PDF hoặc ZIP"** (ING:629–630, 608). Câu `LY_DO_ANH_TREN_KHO` (ING:365) chỉ dùng khi Bước 4 phân tích nguồn đã nằm sẵn trên kho (ING:483–486).
2. **11, điểm 2** "HUONG_DAN dòng 105 và `huong_dan.py`:109 ghi nút *⬇ Tải .log*" → sai, bỏ điểm này. Hai dòng đó nói về **Mở trên Drive / ⬇ Tải về**. Tài liệu đã ghi đúng **⬇ Tải log (.txt)** (HUONG_DAN_SU_DUNG.md:51, 505; `huong_dan.py`:321).
3. **5, dòng #7**: phản hồi đề xuất có **hai khóa `da_lam`**, một khóa là số, một khóa là object `{ten_tep, canh_bao}`, nên JSON trùng khóa. Phải đổi tên, ví dụ `so_da_lam` và `ds_da_lam`.
4. **5 #15 và 6.5** "log thêm `--- đã dừng theo yêu cầu ---`" → dòng này chỉ vào bộ đệm trong bộ nhớ (RN:120–121), **không ghi ra file**: file chỉ được ghi trong `_pump` (RN:86–96). Tải log chỉ lấy bản trong bộ nhớ khi bản đó không ít dòng hơn file (LV:209), nên log dài quá 5000 dòng thì file tải về không có dòng này. Thứ tự giữa dòng "kết thúc" và dòng "đã dừng" cũng không cố định, vì hai luồng cùng ghi.
5. **7.5** "tab khác vừa đổi địa bàn / thôn thì lần bấm kế tiếp ở tab này **bị bỏ**" → chỉ đúng với nút. Với **📎 tải hồ sơ** thì sai: file trong ô tải lên vẫn còn sau `st.rerun()` của APP:593 / APP:335. CB:211–220 không xét `dia_ban_doi_luot_nay` (APP:620) nên file được lưu vào **đơn vị / địa bàn mới**. Trang Bản đồ có chốt này (`ui/views/5_ban_do.py`:826–832, test `tests/test_rs_giao_dien.py`:898), trang Chạy bước thì không. Đây là lỗi có sẵn; API mới phải chặn (409).
6. **3.1 / 7.1** khung **"Kho Drive: {câu lỗi}"**: khung chỉ bắt lỗi của lần đọc **trước** CB:306, thực tế chỉ `list_dot` ở CB:297. Lỗi của `trang_thai_dot` (CB:350; KHO:537–538 có ghi `_loi`), của `list_raw_excel` / `list_runs` / `list_batches` (CB:410–412), `tinh_trang_don_vi` (CB:487, 492) và `list_ra_soat` (CB:611) được ghi sau khi khung đã vẽ, rồi bị `xoa_loi()` ở lượt sau xóa mất (CB:289). Các lỗi này **không bao giờ hiện**.
7. **3.6(a)** điều kiện hiện ô *Ép chạy lại* còn cần `tt_dv` khác `None` (CB:512). Khi kho lỗi, `kho_ui.tinh_trang_don_vi` trả `None` (KHO:855, `@_an_toan(None)`). Hệ quả: không có ô Ép chạy lại, không có ô số, và trang hiện *"Đơn vị chưa có hồ sơ — bấm 📎…"* (CB:525, 546) dù đơn vị có hồ sơ. Câu báo này sai nguyên nhân.
8. **6.3** bảng tự làm mới: `_log` và `_tien_do` "khi đang chạy" → `run_every` và việc có vẽ `_tien_do` hay không được quyết định **lúc vẽ cả trang** (CB:378, 753). Tab đang rảnh khi việc khởi chạy ở tab / trang khác thì không tự làm mới, không thấy khung đang chạy, và nút ▶ Chạy vẫn bật tới lần bấm kế (bấm thì nhận lỗi của runner, CB:672–673).
9. **3.11** "Bước 4: gom dòng theo hồ sơ" → việc gom áp cho log của **mọi việc**: CB:758 gọi `render(text, True)`, đối số thứ hai là `hide_noise`, còn `gom_ho_so=True` là mặc định ở LV:214. Chỉ dòng khớp mẫu PAGE / START / ERR / DONE (LV:59–62) mới vào khối gập.
10. **6.4** "Chế độ kho: `KHO.trang_thai_phien` cùng quy tắc" → không cùng quy tắc. Trên kho, Bước 3 `xong` khi `bieu_mau/` có **bất kỳ** con nào không bắt đầu bằng `_` (KHO:544–545), không theo `*/*.docx` / `LY_DO_CHUA_TAO*.xlsx` (TT:61). Bước 5 trên kho chỉ tính file `.xlsx` nhị phân, bỏ Google Sheet (KHO:548).
11. **2** "`TESSERACT_ENABLED` (1040)": đúng ở 958c9c2, nhưng ở 87b3579 là **CFG:1041** (mục C).

## B. Sót

1. **Kiểm loại file phía máy chủ khi tải Excel lên kho**: `tai_len_excel` không kiểm đuôi (KHO:790–806). Giới hạn `xlsx, xls, xlsm, ods` hiện chỉ nằm ở `type=` của ô tải (CB:104), nên API phải tự lọc. Hồ sơ quét thì `ingest` tự từ chối loại lạ (ING:629–630).
2. **`workers` gửi từ trình duyệt phải kẹp trong 1…`os.cpu_count()`** (CB:499–505). `build_argv` truyền nguyên giá trị (CMD:256).
3. **`ke_ca_da_lam` chỉ hợp lệ ở chế độ máy và khi `da_lam.hay_none()` đọc được** (CB:518–524). `build_argv` vẫn thêm `--ke-ca-da-lam` ở chế độ kho (CMD:259–260), nên máy chủ phải tự bỏ cờ này ở kho.
4. **`ghi_de` chỉ nhận khi có kết quả để làm lại** (CB:512 cho OCR mới, CB:562 cho đơn ĐKĐĐ). Ô bị ẩn thì máy chủ cũng phải bỏ cờ.
5. **`runner.start` lỗi khác `RuntimeError`** (OSError khi tạo thư mục log, `Popen` không thấy Python của `GTDD_PYTHON`): CB:672 không bắt, trang vỡ. Runner đã gán nhãn / argv / giờ mới (RN:71–75) trước khi `Popen` lỗi, và `_proc` còn trỏ tiến trình cũ, nên `_reap` (RN:99–105) ghi mã thoát của việc cũ cho nhãn mới. Kết quả là khung có thể báo "{nhãn mới} — xong" dù việc không hề chạy.
6. **Ghép ảnh khi tải lên ở chế độ máy** chạy `ghep_anh_cay` cho **cả thư mục đơn vị** (ING:715–718), không chỉ cho file vừa nhận: ảnh cũ chưa ghép cũng được ghép lúc này.
7. **`_pick_file`**: chỉ ô bắt buộc mới bỏ giá trị đã mất và về file đầu (CB:64–66); hai ô *File TDP cũ*, *Tổng hợp* không xử lý trường hợp này.
8. **Bước 5 khi phiên không có bảng rà soát**: không vẽ ô *Bảng rà soát*, `p['ra_soat'] = None`, script dùng `ra_soat.xlsx` mặc định, và không có câu báo nào (CB:610–612).
9. **Kho + "(cả xã)" + Bước 5**: ô thôn mặc định chọn hết thôn đã xong (CB:597). Có từ 2 thôn xong trở lên thì trạng thái mặc định đã là lỗi dựng lệnh "Báo cáo gom nhiều thôn chưa chạy được trên kho Drive…" (CMD:272–273); người dùng phải bỏ bớt thôn.
10. **Mã phiên Excel có thể trùng phiên luồng OCR** (`ocr_…`, `ddk_…`): `loi_ma_phien` không chặn (CFG:320–331), lọc theo luồng (CMD:77–84) chỉ ẩn phiên khỏi ô chọn. Gõ tay thì Bước 1 ghi vào `dot/ocr_<…>/`. Help CB:342–344 hứa "hai luồng không đè kết quả của nhau" nhưng không có chốt nào.
11. **Bước 3 với "＋ Phiên mới…"** vẫn dựng lệnh được dù phiên chưa có Bước 1: CMD:226–231 chỉ kiểm sổ theo dõi. Bước 0 với Phiên mới truyền `--dot <mã mới>` (CMD:186).
12. **Câu và help chưa ghi nguyên văn**: help ô số *Đã làm (Biểu 1)* (CB:537–538), help ô *Kể cả hồ sơ đã làm* (CB:521–522), help ô *Ép chạy lại* của chế độ đơn (CB:564–565), chú thích thư mục ĐKĐĐ (CB:568–571: đường dẫn tương đối theo ROOT, ra ngoài ROOT thì ghi tuyệt đối), câu kho khi ghi tranh nhau *"đã có file cùng tên trên kho — đổi tên rồi tải lại (không đè)"* (KHO:777–778), câu kho *"tên không dùng được trên kho: …"* (KHO:841).
13. **`_mo_thu_muc` gọi cứng `explorer`** (CB:230) thay vì `paths.mo_thu_muc` (PATHS:277–280, chạy được nhiều hệ điều hành). Thư mục không còn thì im lặng, không báo gì (CB:229).
14. **Khung kết quả trên kho gọi `kho_ui.link` và `kho_ui.tai_ve` mỗi lượt vẽ** (CB:691, 696; link nhớ 600 s, KHO:315). Endpoint trạng thái việc mà bị gọi mỗi giây thì không được dựng link mỗi lần.
15. **"Xong" xét bằng `poll()`** (RN:41–42), trong khi luồng `_pump` có thể chưa đọc hết stdout (RN:87–97). Lượt vẽ lại ngay khi thấy xong (CB:382–383) tính `tom_tat_log(runner.tail(400))` (CB:680), nên có thể thiếu khối ✅ / dòng thống kê, và sau đó không còn lượt làm mới nào (nghi ngờ, chưa chạy thử). API nên báo "xong" khi luồng `_pump` đã kết thúc.
16. **ETA** dùng `runner.started_at` (CB:384): ở chế độ kho tính cả thời gian kéo về.
17. **Test bị sót ở mục 10**: `tests/test_ui_pages.py::test_app_tdp_doi_o_tab_khac_theo_tdp_moi_va_bao` (dòng 415) canh câu "Thôn / TDP vừa được đổi ở tab khác" và việc thao tác bị bỏ. Chưa có test nào cho 📎 khi tab khác đổi địa bàn (bản tương tự của Bản đồ: `tests/test_rs_giao_dien.py`:898).
18. **Câu lý do trong lõi nhắc nút không còn**: ING:639–640 viết *"…chọn thư mục bằng nút Upload directories của ô "Hoặc cả thư mục""*, nhưng giao diện hiện là menu 📎 → *Chọn Thư mục* (CB:176–180). Khi chuyển sang Vue phải sửa câu này (tính là chỗ tài liệu / câu báo lệch).

## C. Thay đổi trên nhánh chính (87b3579) so với 958c9c2

- `git diff --stat 958c9c2 87b3579 -- ui/trang ui/views/1_luong_excel.py ui/views/2_luong_ocr.py ui/core/commands.py ui/core/logview.py ui/core/tien_trinh.py` (và cả `ui/core/runner.py`, `ui/core/kho_ui.py`, `ui/app.py`, `ui/core/paths.py`) **rỗng**: số dòng CB / CMD / TT / LV / RN / KHO / PATHS / APP trong đặc tả vẫn đúng.
- Ngoài phạm vi nhưng có ảnh hưởng:
  - `scripts/config.py` thêm 1 dòng chú thích quanh dòng 998 (`DIA_DANH_KY`). Mọi số dòng CFG từ đó trở xuống lệch +1: `TESSERACT_ENABLED` 1040 → **1041**. Các số dòng CFG khác trong đặc tả (≤ 740) không đổi.
  - `scripts/3_generate_forms.py`: Bước 3 thay dòng "Kính gửi" và địa danh dòng ký theo địa bàn, in thêm một dòng log `Kính gửi: … — dòng ký: …`. Tham số dòng lệnh không đổi, trang không cần sửa. Câu chú thích Bước 3 ở CB:476 vẫn cũ (câu hỏi 5 vẫn còn).
  - `docs/HUONG_DAN_SU_DUNG.md` và `docs/cac-buoc.md` sửa chữ ở quy tắc Bước 3, không lệch số dòng. `docs/giao-dien.md` chỉ đổi mục 3c. README đổi số test 1236 → 1240 (dòng 120, mục 11 không lệch).
- Việc phải cập nhật trong đặc tả: sửa số dòng `TESSERACT_ENABLED`, và ghi chú rằng log Bước 3 có thêm một dòng `Kính gửi:` (không phải dòng ✅, không ảnh hưởng `tom_tat_log`).

## D. Danh sách kiểm hành vi phải giữ

Nhãn đầu dòng: [Chung] = khung dùng chung hai trang, [Excel], [OCR].

**Mất dữ liệu / ghi nhầm**
1. [Chung] Máy chủ tự dựng lệnh bằng `build_argv` từ tham số; không nhận argv hay đường dẫn tùy ý từ trình duyệt. Tên file Excel phải thuộc `list_raw_excel()` (CB:429–434).
2. [Chung] Lời gọi chạy / tải lên gửi kèm địa bàn + đơn vị mà trình duyệt đang thấy; lệch với máy chủ thì trả 409, không chạy, không ghi (APP:582–593, 318–335).
3. [OCR] 📎 khi tab khác vừa đổi địa bàn / thôn: không ghi file vào đơn vị mới (hiện là lỗi, mẫu chốt ở `5_ban_do.py`:826–832).
4. [OCR] 📎 bị từ chối (423) khi Bước 0 / 4 có `--don-vi` trùng đơn vị này (so `chuan_tdp`) đang chạy, kể cả khi bọc bộ chạy kho hay do trang Tiếp nhận khởi chạy. Kiểm ngay trước khi ghi (CB:371–373; CMD:67–74).
5. [OCR] Tải hồ sơ không bao giờ đè: cùng nội dung → "đã có file này (cùng nội dung) — bỏ qua"; khác nội dung → từ chối kèm gợi ý hậu tố (ING:700–704; KHO:843–845).
6. [OCR] Chế độ máy ghi qua `.part` rồi `os.replace` (ING:706–712).
7. [OCR] Kho: file chỉ khác hoa/thường với file đã có → từ chối; thư mục chỉ khác hoa/thường → dùng thư mục đã có (KHO:743–757).
8. [OCR] *Chọn Thư mục* gửi kèm đường dẫn tương đối; `GCN.pdf` trong `<Mã>/` lấy mã từ tên thư mục; thiếu thư mục → từ chối kèm lý do riêng (ING:633–641).
9. [OCR] ZIP qua `check_zip`; ZIP lồng trong ZIP bị từ chối; file ẩn của Mac bị bỏ (ING:631–632, 656–677).
10. [Chung] Kho ≥ 95 %: cả lần tải lên (Excel, hồ sơ) bị từ chối, không file nào lên, khung đỏ "Không tải lên kho được: …; chưa tải file nào lên — quản trị dọn xong thì tải lại" (KHO:782–787).
11. [Excel] Kho: Excel tải lên không đè (KHO:776–778), tên về NFC (KHO:462–464), máy chủ chỉ nhận `xlsx, xls, xlsm, ods`.
12. [OCR] *Ép chạy lại* chỉ có hiệu lực cho một lần chạy: khởi chạy thành công xong thì ô OCR mới về tắt (CB:326–327, 669–670).
13. [OCR] *Ép chạy lại* chỉ nhận khi có kết quả để làm lại; kèm cảnh báo vàng "… dời vào dot/P/_cu_<thời gian>/ (không xóa)… (tốn hạn mức)" (CB:512, 562; CMD:264–266).
14. [Excel] Bước 1 với phiên đã có `PHAN_LOAI_DAT.xlsx` → cảnh báo "sẽ bị ghi đè". Chỉ bỏ cảnh báo khi lệnh trùng hẳn lệnh Bước 1 vừa xong mã 0, lệnh đó do máy chủ lấy từ runner (CMD:158–159; CB:445–446).
15. [Excel] Kho: bấm Chạy Bước 1 mà trình duyệt chưa thấy cảnh báo ghi đè của mã phiên đó → bỏ nhớ, hỏi thẳng kho. Có kết quả → không chạy, khung vàng "(máy khác vừa chạy Bước 1 phiên này) — chưa chạy…"; bấm lần nữa mới chạy (CB:254–272, 637–639, 657–659).
16. [Excel] Mã phiên mới phải qua `loi_ma_phien`; sai → hiện lỗi, không thanh bước, không nút Chạy (CB:345–347).
17. [OCR] Tên đơn vị phải qua `loi_don_vi`; sai → không vẽ tiếp. Lời gọi tải lên kiểm lại ở máy chủ (CB:313–315; KHO:822–824).
18. [Excel] Bước 1 bắt buộc có TDP; tên gõ tay quy về TDP đã có (theo `chuan_tdp`); không tự gán TDP của phiên khác (CB:450–467).
19. [Chung] Kho: tham số đường dẫn nằm ngoài thư mục địa bàn → lỗi dựng lệnh (CMD:147–153).
20. [OCR] Bước 5 trên kho: lệnh chặn xuất kèm hồ sơ và gom nhiều thôn; ô xuất kèm khóa, giá trị luôn `None` (CMD:272–273, 285–286; CB:618–623).
21. [OCR] OCR đơn ĐKĐĐ bị chặn ở chế độ kho và khi thiếu mã xã (CMD:247–250; CB:554–559).
22. [Chung] Dừng chỉ qua hộp xác nhận; giết cả cây tiến trình, chờ 10 s rồi kill (RN:107–123).
23. [Chung] Máy chủ tắt → dừng việc đang chạy (RN:38).
24. [Chung] Một việc một lúc cho cả tiến trình: đang chạy mà gọi start → "Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong." (RN:69–70).
25. [Chung] Khóa API không vào argv, không vào log; địa bàn truyền qua `GTDD_DIA_BAN` (CMD:293–295; RN:76).
26. [Chung] Việc xong → bỏ đúng phần nhớ kho (`_VIEC_DOI`), một lần cho cả tiến trình, trước mọi lần đọc danh sách (KHO:120–151).

**Chặn thao tác**
27. [Chung] ▶ Chạy khóa khi: lỗi dựng lệnh, không gọi được model (Bước 4 engine llm), hoặc có bất kỳ việc nào chạy. Lý do khóa ở chú giải khi rê chuột (CB:649–655).
28. [OCR] Kết quả kiểm model nhớ 30 s theo (địa chỉ, khóa); chế độ *Chỉ tạo lại bảng* không kiểm (CMD:87–100; CB:641).
29. [OCR] "(cả xã)" có `thon.json`: OCR mới và OCR đơn khóa với câu "Bước 4 cần đơn vị OCR — chọn một thôn…"; *Chỉ tạo lại bảng* vẫn chạy được (CB:485–490, 547–549).
30. [OCR] Bước 5 cần phiên Bước 4 đã xong; chế độ gom cần ít nhất một thôn (CMD:268–270).
31. [Excel] Bước 2 cần phiên có Bước 1; Bước 3 (chế độ máy) cần sổ theo dõi (CMD:220–231).
32. [OCR] `workers` kẹp trong 1…số nhân CPU của máy chủ; máy 1 nhân → 1 và không có thanh trượt (CB:499–505).
33. [OCR] *Kể cả hồ sơ đã làm* chỉ ở chế độ máy, khi danh sách đọc được; hồ sơ đã làm bị trừ khỏi *Chờ OCR* và ước thời gian (CB:518–529).
34. [OCR] Engine `tesseract` bị từ chối khi `TESSERACT_ENABLED` tắt (CMD:253–254).
35. [Chung] Lỗi đi qua `thong_bao.cau_loi`; dòng lỗi log đi qua `dong_log` (bỏ Traceback, bỏ trùng); không hiện lệnh, mã thoát, pid (CB:632, 728).
36. [Chung] Lỗi kho khi đọc danh sách thì hiện "Kho Drive: …", không đổi thành câu "chưa có …" sai nguyên nhân (sửa A6, A7).
37. [Excel] Đổi *File TDP mới* → ô TDP tạo lại và nhận gợi ý mới (CB:451, 457).
38. [Excel] Phiên vừa chạy với Phiên mới: khi phiên xuất hiện thì ô phiên chuyển sang; người dùng đã chọn ô khác, hoặc việc xong mà không tạo phiên, thì bỏ cờ (CB:332–338).
39. [Chung] Tab khác đổi địa bàn / thôn → hai câu vàng "… vừa được đổi ở tab khác: A → B. … KHÔNG được thực hiện…" (APP:623–628).
40. [Chung] Địa bàn và thôn không đổi được khi có việc chạy (APP:341–343, 532–550).

**Hiển thị**
41. [Chung] Thanh bước và nhãn trạng thái lấy biểu tượng / màu / chữ từ `TRANG_THAI_BUOC`; trạng thái tính từ file kết quả của phiên, không từ runner (TT:45–79; KHO:531–550).
42. [Chung] Khung đang chạy: "Đang chạy {nhãn} — {thông điệp} — {m phút s giây}"; dải pha kho; thanh i/N chỉ khi không qua kho hoặc đang ở pha Chạy (CB:384–394).
43. [Chung] Việc của luồng kia: khung vàng trỏ sang trang đó (link router thật). Việc không phải một bước: chú thích một dòng (CB:403–404, 730–737).
44. [Chung] Khung xong: câu xong + đường dẫn kết quả; máy có *📂 Mở thư mục*, kho có *Mở trên Drive* + *⬇ Tải về* (đọc kho lúc bấm); tối đa 3 dòng thống kê, ở kho đường dẫn vùng tạm đổi thành đường dẫn trên kho (CB:684–704).
45. [Chung] Khung lỗi: "{nhãn} — dừng vì lỗi sau {…}. Dòng lỗi dưới đây…" + tối đa 3 dòng lỗi dạng mã; không in mã thoát (CB:724–729).
46. [OCR] Bước 4 xong: câu `cau_ket_qua_ocr_don_vi` + "Tiếp theo: Rà soát OCR…" (không hiện sau *Chỉ tạo lại bảng*) (CB:705–713).
47. [Excel] Câu "Tiếp theo" sau Bước 2, câu sau Bước 3 đúng nguyên văn (CB:714–717).
48. [Chung] Nút "Sang {bước kế}" khi còn bước kế và thanh bước chưa ở bước đó (CB:721–723).
49. [Chung] Log: 3000 dòng cuối, ẩn dòng nhiễu, tô màu, gom theo hồ sơ, gom `↳`, lọc *Chỉ cảnh báo & lỗi*, giữ vị trí cuộn và khối đang mở, tự theo đuôi khi cách đáy dưới 40 px (LV:37–55, 159–172, 214–222).
50. [Chung] Tải log: tên đuôi `.txt`, UTF-8 có BOM, đọc lúc bấm, lấy bản nhiều dòng hơn giữa bộ nhớ và file; file mất → một dòng báo trong file tải về (LV:195–211).
51. [OCR] Câu kết quả tải lên: ghép ảnh (≤30 dòng), đã nhận (≤30 mã), hồ sơ đã OCR từ trước (≤10 mã, trừ hồ sơ chưa OCR xong), bỏ qua (≤30 dòng) (CB:120–148).
52. [OCR] Ô số Bước 4: Hồ sơ, Đã OCR, Chưa OCR xong (chỉ khi > 0), Đã làm (chỉ khi > 0), Chờ OCR; câu `cau_don_vi` + ước tính theo PDF × 2,2 trang (CB:525–544).
53. [OCR] Nút Tùy chọn đổi thành "Tùy chọn · ép chạy lại", kiểu nút chính, khi đang tích Ép chạy lại (CB:495–497).
54. [OCR] Đơn vị trùng mã phiên → khung vàng (CB:321–325).
55. [Excel] Dòng "TDP … (suy từ tên file) · Đã có: Bước … (dở dang)" (CB:351–356).
56. [OCR] Ở "(cả xã)": dòng "Cả xã — N thôn…"; Bước 5 có chú thích các thôn chưa OCR xong (CB:317–319, 600–601).
57. [Chung] Giao diện không hiện lệnh dòng lệnh, mã thoát, tên lỗi Python.

## E. Độ tin cậy từng mục

| Mục | Mức | Lý do |
|---|---|---|
| 1 | cao | Khớp mã. |
| 2 / 2.1 / 2.2 | cao | Số dòng CB / CMD / TT / LV / RN / KHO / PATHS / CFG đều đúng ở 958c9c2. |
| 3.1 | vừa | Khung "Kho Drive" được tả như bắt mọi lỗi, thực tế chỉ bắt lỗi của `list_dot` (A6). |
| 3.2–3.5 | cao | Nhãn, key, điều kiện, lệnh đối chiếu từng dòng đều đúng. |
| 3.6 | vừa | Sót điều kiện `tt_dv` khác None (A7); câu từ chối ảnh trên kho ghi sai (A1, ở 7.1). |
| 3.7, 3.8 | cao | Đúng mã; câu hỏi 10 được xác nhận bằng đọc mã (`chay_tren_kho.py`:371 chỉ suy `--dot` cho Bước 4). |
| 3.9 | vừa | Bỏ qua nhánh `runner.start` lỗi khác RuntimeError (B5). |
| 3.10 | cao | Đúng mã. |
| 3.11 | vừa | Phạm vi gom theo hồ sơ tả sai (A9). |
| 4 | cao | Bảng trạng thái và nhớ đệm đúng. |
| 5 | vừa | Hướng đề xuất tốt, nhưng trùng khóa `da_lam` (A3) và thiếu yêu cầu kiểm phía máy chủ (B1–B4). |
| 6 | vừa | Sai dòng "đã dừng" (A4), sai điều kiện tự làm mới (A8), sai quy tắc trạng thái trên kho (A10). |
| 7 | vừa | 7.5 tả ngược hành vi 📎 khi tab khác đổi địa bàn (A5); 7.1 sai câu từ chối ảnh. |
| 8 | cao | Danh sách mẹo đầy đủ. |
| 9 | vừa | Đúng nhưng thiếu các chốt phía máy chủ (B1–B4, B10). |
| 10 | vừa | Số test xấp xỉ đúng, sót một test chặn tab khác (B17). |
| 11 | vừa | Điểm 2 sai (A2); còn sót hai chỗ lệch (A1, B18). |
| 12, 13 | cao | Hợp lý; các câu hỏi mở đều có căn cứ trong mã. |
