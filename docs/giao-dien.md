# Giao diện web cục bộ (Streamlit)

Giao diện khởi động bằng `chay_giao_dien.bat`; Streamlit (`ui/app.py`) chỉ bind 127.0.0.1:8501. Bảy trang gom theo luồng trên thanh bên (chế độ kho thêm trang Quản trị kho cho máy quản trị); giao diện không có bước xử lý riêng mà chỉ dựng lệnh và gọi lại đúng các script dòng lệnh mô tả ở [cac-buoc.md](cac-buoc.md). Chế độ kho (Google Drive) xem [kho-drive.md](kho-drive.md); hướng dẫn cho người vận hành là [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) — file này là tài liệu kỹ thuật.

Mục lục

1. [Khởi động, cấu hình và điều hướng](#1-khởi-động-cấu-hình-và-điều-hướng)
2. [Thanh bên](#2-thanh-bên)
3. [Hai trang Chạy bước (Excel, OCR)](#3-hai-trang-chạy-bước-excel-ocr)
4. [Trang Rà soát OCR](#4-trang-rà-soát-ocr)
5. [Trang Sổ theo dõi](#5-trang-sổ-theo-dõi)
6. [Trang Bản đồ](#6-trang-bản-đồ)
7. [Trang Báo cáo ngày](#7-trang-báo-cáo-ngày)
8. [Trang Hỏi đáp](#8-trang-hỏi-đáp)
9. [Chế độ kho trên giao diện](#9-chế-độ-kho-trên-giao-diện)
10. [Nạp lại code, kiểm thử lớp core và khóa API](#10-nạp-lại-code-kiểm-thử-lớp-core-và-khóa-api)

---

## 1. Khởi động, cấu hình và điều hướng

```bash
chay_giao_dien.bat
```

- Streamlit (`ui/app.py`, cấu hình `.streamlit/config.toml`, chỉ bind 127.0.0.1:8501).
- `.streamlit/config.toml` đặt `toolbarMode = "minimal"`, `showErrorDetails = "type"` (lỗi chưa bắt: trình duyệt chỉ hiện tên lỗi và câu chung "This app has encountered an error…", traceback + câu lỗi đầy đủ in ở cửa sổ đen của `chay_giao_dien.bat`) và theme. `requirements.txt` ghim `streamlit>=1.52` (`shortcut=` của `form_submit_button`, `download_button` nhận hàm); `chay_giao_dien.bat` kiểm mức này trước khi chạy.
- Bảy trang, thanh bên gom theo luồng:
  - **Luồng Excel đất đai**: Chạy bước Excel, Sổ theo dõi, Bản đồ, Báo cáo ngày;
  - **Luồng hồ sơ quét (OCR)**: Chạy bước OCR, Rà soát OCR;
  - Hỏi đáp dưới mục **Tài liệu** (file `views/6_huong_dan.py` giữ tên — url `huong_dan` được các trang liên kết);
  - chế độ kho (`KHO_BACKEND=drive`): thêm mục **Quản trị** với trang Quản trị kho (`views/8_quan_tri_kho.py`, chỉ máy quản trị dùng được — [mục 9.1](#91-trang-quản-trị-kho)); `app.py` chèn mục này trước Tài liệu để Hỏi đáp vẫn đứng cuối. Bản đóng gói phát người dùng (`config.BAN_PHAT_HANH`, [dong-goi.md](dong-goi.md)) không có mục này, và hộp Thêm địa bàn chỉ ghi tên địa bàn với Gmail để gửi quản trị.
- `st.navigation` dạng dict mục → trang.
- Tiêu đề mục `[data-testid="stNavSectionHeader"]` ẩn bằng CSS khi thanh bên thu gọn nên dải biểu tượng 60 px vẫn như cũ.
- Streamlit 1.66 không có tùy chọn ngôn ngữ: chữ cố định tiếng Anh của khung (*Drag and drop files here*, nút *Upload*, *… per file*, *Press Enter to apply*, *Running…* / *Stop*, *Download as CSV*, *Failed to generate file for download*) không dịch được — bảng nghĩa ở HUONG_DAN_SU_DUNG.md mục 6 / trang Hỏi đáp → Hướng dẫn chi tiết mục 8. Chữ tránh được thì app tự đặt tiếng Việt: `placeholder` của ô chọn file (`chay_buoc._pick_file`: *(chưa có file)* thay *No options to select* khi danh sách rỗng), của bộ lọc Trạng thái (*Chọn trạng thái* thay *Choose options*); `help` tiếng Việt cho ô tải file (29/10/2026, rà soát T2-309 / T6-203).
- Trang Bản đồ mô tả ở [mục 6](#6-trang-bản-đồ); trang Hỏi đáp ở [mục 8](#8-trang-hỏi-đáp).

## 2. Thanh bên

### 2.1 Thu gọn / mở

- Mặc định `initial_sidebar_state="collapsed"`, mở sẵn khi chưa có địa bàn.
- Thu gọn thì CSS trong `app.py` — `st.html` chỉ có `<style>`, không chiếm chỗ — giữ `section[data-collapsed="true"]` thành dải 60 px chỉ có biểu tượng trang, rê chuột hiện tên, nằm dưới header để nút » vẫn bấm được.
- `st.html` không bật JavaScript nên frontend lọc nội dung bằng DOMPurify: trong `<style>` (kể cả chú thích CSS) không được có `<` liền chữ, `/` hay `!` — DOMPurify gỡ cả thẻ style, CSS không vào trang. Từ 25/10 tới 29/10/2026 một chú thích `<header data-testid=…>` làm dải 60 px không bao giờ hiện, thanh bên thu gọn chỉ còn nút » (rà soát T6-101; test `test_rs_c4a_chay_buoc` và `test_app_thanh_ben_thu_gon_con_bieu_tuong` canh).
- Streamlit nhớ lựa chọn thu/mở trong `localStorage["stSidebarCollapsed-"]` và ưu tiên nó hơn mặc định.

### 2.2 Dòng Mã nguồn

- Dòng **Mã nguồn** cuối thanh bên: `paths.phien_ban_ma()` = `git log -1` của thư mục dự án; không có git (máy cài từ gói đóng gói, [dong-goi.md](dong-goi.md)) thì lấy dòng `Mã nguồn:` của `PHIEN_BAN.txt`; không có cả hai thì ẩn.

### 2.3 Ô Địa bàn và hộp thoại Thêm địa bàn

- Ô **Địa bàn**: `config.liet_ke_dia_ban` → `config.dat_dia_ban(luu=True)`, tiến trình con nhận `GTDD_DIA_BAN`.
- Địa bàn là biến của cả tiến trình (`config` sửa `globals()`): **mọi tab của một giao diện dùng chung một địa bàn**. Tab tự đổi thì đặt `session_state['dia_ban_tu_doi']` ngay trước `dat_dia_ban`; đầu mỗi lượt `app._dia_ban_doi_o_tab_khac` so `dia_ban_chon_cua` (địa bàn lượt trước của tab) với `config.DIA_BAN` — khác mà không do tab này đổi (tab khác vừa đổi) thì đặt ô theo địa bàn mới, nhớ cảnh báo và `st.rerun()` trước khi vẽ thanh bên / trang: cú bấm của lượt đó (vẽ cho địa bàn cũ) bị bỏ, lượt sau hiện `st.warning` "Địa bàn vừa được đổi ở tab khác: … → …. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện…". Trước 29/10/2026 tab cũ lặng lẽ theo địa bàn mới và cú bấm chạy luôn trên đó (rà soát T5-101: **Xóa hẳn bộ** ở tab cũ xóa bộ cùng mã của địa bàn tab kia vừa chọn). Callback của widget (`on_change` / `on_click`) chạy **trước** thân `app.py`, và việc chờ do callback đặt (ví dụ cờ `doc_cho` của ô tải .dgn) còn nguyên qua `st.rerun()` của bước kiểm trên: lượt nạp lại đó `app.py` đặt `session_state['dia_ban_doi_luot_nay']` (khác `None` đúng một lượt), khung tải .dgn trang Bản đồ (`5_ban_do._bat_dau_doc`) thấy cờ này (hoặc `dia_ban_chon_cua` khác `config.DIA_BAN`) thì không ghi / tải .dgn lên, không đọc, bỏ file khỏi bộ nhớ và báo "Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc…" (rà soát RV-1). Thêm việc chờ ghi dữ liệu thì kiểm như vậy. Không làm địa bàn riêng từng tab: `st.cache_data` và các hàm đọc `config.DIA_BAN` bên trong là chung tiến trình.
- Chế độ kho, danh sách là địa bàn Gmail đang đăng nhập được chia sẻ (`kho_ui.ds_dia_ban`, lỗi kho → danh sách rỗng + `loi_gan_nhat`). `_chon_dia_ban` gọi `kho_ui.xoa_loi()` trước rồi đọc `loi_gan_nhat()` (29/10/2026, rà soát T2-301/T2-104): liệt kê lỗi (mất mạng, hết hạn đăng nhập) → "Không đọc được danh sách địa bàn trên kho: … — kiểm mạng rồi tải lại trang (F5)…" (`st.error` khi chưa có địa bàn, `st.warning` dưới ô khi đã có — không chặn trang), không còn nói nhầm "Chưa có địa bàn nào được chia sẻ…"; danh sách rỗng thật → "Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu…". Địa bàn đang làm (`cau_hinh.json`) không có trong danh sách và liệt kê không lỗi (vừa đổi Gmail, quản trị vừa thu quyền — T7-104): ô vẫn giữ địa bàn đó để chọn sang địa bàn khác, dưới ô `st.warning` "Gmail này chưa được chia sẻ địa bàn … trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền.", hàm trả `False` và `app.py` dừng thân trang (trừ Hỏi đáp) ở cùng lời nhắc — trước đó thanh bên im lặng còn trang Sổ theo dõi báo sai "Chưa có sổ theo dõi trên kho. Chạy Bước 2".
- Nhãn là tên có dấu gõ lúc tạo — `config.ten_dia_ban`, `cau_hinh.json["ten_dia_ban"]` — chưa có thì tên thư mục. Dòng **Địa bàn** đầu trang Chạy bước và tiêu đề tab trình duyệt (`GTDD — <tên>`) dùng cùng tên (`paths.ten_hien_dia_ban`; 29/10/2026, rà soát T6-111 — trước đó hiện mã thư mục `bac_ninh/cam_ly` cạnh *Bắc Ninh › Cẩm Lý* ở thanh bên).
- Hai tab cùng lưu lựa chọn (tab này đổi Tổ dân phố, tab kia đổi / tạo địa bàn): `config.luu_tdp` / `luu_dia_ban` / `luu_ten_dia_ban` đọc-sửa-ghi `cau_hinh.json` dưới một khóa luồng nên cả hai lựa chọn đều còn (rà soát T3-308 / T4-101, 29/10/2026; trước đó bên ghi sau đè mất khóa bên kia, lần mở lại hiện địa bàn / TDP cũ).
- Nút **＋** cạnh ô mở hộp thoại `st.dialog` **Thêm địa bàn**. Tên chỉ nhận chữ, số, dấu cách và `. , - ( )` — tên thành tên thư mục trên Drive và nằm trong yêu cầu gửi quản trị, nên không để lọt ký tự lệnh.
  - Chế độ máy: `config.tao_dia_ban` rồi chuyển sang; gõ tên một địa bàn đã có thì nút thành *Chuyển sang* và nhớ tên có dấu.
  - Chế độ kho: máy quản trị (`kho_ui.la_quan_tri` — Gmail đang đăng nhập là tài khoản kho, hoặc máy có token kho) tạo luôn trên kho bằng tài khoản kho và cấp trọn gói cho các Gmail trong ô *Chia sẻ cho Gmail* (`kho_ui.tao_dia_ban` = `--tao` rồi `--them-nguoi`); máy thành viên bấm **Gửi yêu cầu cho quản trị** (`kho_ui.gui_yeu_cau_dia_ban` → `kho/yeu_cau.py` loại `dia_ban`, file trong `_he_thong/yeu_cau/` trên kho — 29/10/2026, trước đó hộp chỉ ghi sẵn lệnh `kho_chia_se.py --tao` / `--them-nguoi`): đã có yêu cầu đó của mình đang chờ (`kho_ui.yeu_cau_dia_ban_cua_toi`, nhớ 60 s) thì báo "đang chờ quản trị" và khóa nút; không ghi được `_he_thong` thì `st.error` kèm điều cần nhắn quản trị. Quản trị làm ở trang Quản trị kho ([9.1](#91-trang-quản-trị-kho)).
  - Nút ＋ và nút đăng xuất dùng biểu tượng Material `:material/add:` / `:material/logout:` thay ký tự.

### 2.4 Ô Tổ dân phố

- Ô **Tổ dân phố** — *profile* theo mô hình Tỉnh › Xã › TDP: mỗi TDP một phiên Bước 1 (`--tdp`, ghi `phan_loai.json["tdp"]` + cột `TDP`), `paths.list_tdp()` gom phiên theo TDP, lựa chọn lưu `data/cau_hinh.json["tdp"][địa bàn]` (`config.chon_tdp/luu_tdp`).
- Bản đồ gộp phiên mới nhất của mỗi TDP (`ban_do.nap_gd1_theo_tdp`); thửa thuộc TDP khác tô xám trạng thái "TDP khác" (không cập nhật được); Cần quy chủ và đối chiếu chỉ tính TDP đang chọn; nhãn tờ ghi số thửa của TDP — tờ bản đồ không thuộc riêng TDP nào nên lọc ở mức thửa.
- "(cả xã)" gộp mọi TDP; thửa có ở nhiều TDP ghi "Trùng TDP".
- Tên TDP so bằng khóa `config.chuan_tdp` (NFC, gộp khoảng trắng, không phân biệt hoa/thường) và lưu `cau_hinh.json` dạng NFC; `paths.tdp_tu_log` trả tên NFC gọn khoảng trắng — `phan_loai.json` của phiên cũ ghi TDP bằng dấu tổ hợp (NFD) không còn sinh hai mục trông giống nhau trong ô, và chọn mục đó không còn làm app `st.rerun()` vô hạn (lỗi 28/10/2026: "chọn ≠ đã lưu" mãi vì so chuỗi thô với chuỗi đã chuẩn hóa). Tên TDP gõ tay ở Bước 1 trùng TDP đã có (khác hoa/thường, cách gõ dấu) thì dùng đúng tên đã có, không sinh TDP thứ hai.

## 3. Hai trang Chạy bước (Excel, OCR)

### 3.1 Hai trang, một thân chung

- Chạy bước Excel (`views/1_luong_excel.py`, trang mặc định, url `luong_excel`; thanh bước `0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word`).
- Chạy bước OCR (`views/2_luong_ocr.py`, url `luong_ocr`; thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`).
- Hai trang dùng chung thân `ui/trang/chay_buoc.ve(luong)` (gói `ui/trang/` = thân trang cần streamlit, không thuộc `core/`; file trang chỉ gọi `ve('excel')` / `ve('ocr')`).
- Số bước giữ theo tên script để khớp log và tài liệu.
- Mô hình luồng `commands.LUONG` (tên, trang, url, `buoc`) + `LUONG_CUA_BUOC`.
- Mọi key widget có tiền tố luồng (`excel_stage_sel`, `ocr_inc`…) nên hai trang không giẫm trạng thái nhau.
- Tham số đầy đủ của từng bước (`--luong`, `--tdp`…) xem [cac-buoc.md](cac-buoc.md).

### 3.2 Mã phiên đang làm và thanh bước

- Hàng **Mã phiên đang làm** chỉ liệt kê phiên của luồng (`commands.loc_dot_theo_luong`: Excel = đã có Bước 1 hoặc chưa có gì, OCR = đã có Bước 4 hoặc chưa có gì; help: Excel "một mã dùng chung Bước 1–3, mỗi tổ dân phố một phiên", OCR "Bước 4–5, mỗi bộ hồ sơ quét một phiên").
- Dòng "Đã có:" chỉ kể bước của luồng (trang Excel kèm TDP).
- Ô **Mã phiên mới** kiểm bằng `config.loi_ma_phien` (29/10/2026, rà soát T8-105): mã trống, `.` / `..`, có `/ \ : * ? " < > |` hay dấu chấm cuối → `st.error` "Mã phiên "…" không dùng được: …" ngay dưới hàng này và `st.stop()` (không vẽ thanh bước, nút Chạy) — `config.thu_muc_dot` từ chối mã đó; trước đó `29/10` lồng thư mục, `..` ghi vào thư mục địa bàn.
- Bấm **▶ Chạy** với **＋ Phiên mới…**: cờ `<luồng>_chon_dot_sau` = mã vừa chạy; lượt vẽ sau, khi phiên đã có trong danh sách, ô *Mã phiên đang làm* chuyển sang phiên đó (gán `session_state` trước khi vẽ ô — [bao-tri.md](bao-tri.md) mục 4); người dùng chọn ô khác, hoặc việc xong mà không tạo phiên (Bước 0, lỗi) thì bỏ cờ. Việc gần nhất của runner là Bước 1 xong (mã 0) thì trang truyền argv của việc đó (`p["lenh_vua_xong"]`); `build_argv` chỉ bỏ cảnh báo "đã có kết quả Bước 1 — sẽ bị ghi đè" khi lệnh dựng ra **trùng hẳn** lệnh đó (chạy lại y hệt, như lúc ô vừa chuyển sang phiên vừa tạo) — 29/10/2026 (rà soát T6-202; trước đó ô còn ở Phiên mới và cảnh báo vàng "nên dùng mã mới" hiện ngay trên khung xanh về chính phiên vừa tạo). Đổi File TDP mới, TDP, file gộp / lọc hay mã phiên (kể cả chọn lại **＋ Phiên mới…** với mã mặc định trùng phiên vừa chạy) thì vẫn cảnh báo — bản sửa đầu chỉ so mã phiên nên đổi sang file TDP khác ghi đè kết quả TDP trước không một lời (rà soát RV-1 của C4).
- Trạng thái thanh bước từ `ui/core/tien_trinh.trang_thai_dot`.

### 3.3 Bước 0 của từng luồng

- Bước 0 của từng luồng chỉ hiện ô của luồng đó:
  - Excel: *File TDP mới* bắt buộc, *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* + sheet — hai ô sau có help nói khi nào để trống (T6-106); chưa có Excel thì ô bắt buộc ghi *(chưa có file)*;
  - OCR: *Hồ sơ quét định OCR* bắt buộc + ô *Sắp xếp*, mặc định bật.
- `build_argv(0, p)` với `p['luong']` sinh `--luong` — nút Chạy luôn bấm được, thiếu đầu vào chính thì cảnh báo vàng và script báo ✗.
- Bước 1 không chọn file cũ / bảng tổng hợp → cảnh báo vàng nói tên ô trên trang: "Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp", "Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý" (29/10/2026, rà soát T6-107; trước đó nhắc `--cu` / `--da-xu-ly` — script dòng lệnh vẫn in câu theo tham số).

### 3.4 Khung Sẵn sàng? và Bước này làm gì

- Khung **Sẵn sàng?** = `commands.readiness(stage, luong)`:
  - Bước 0 Excel: số Excel trong dau_vao/excel;
  - OCR: số PDF/ZIP + dòng *Model OCR* — `commands.ket_noi_ocr` gọi `llm_ocr.kiem_ket_noi`, nhớ 30 s theo (địa chỉ, khóa); máy không gọi được model thì Bước 4 chế độ *OCR mới* / *Tham gia* khóa nút Chạy kèm `st.info` — OCR chỉ chạy ở máy có 9router, 28/10/2026;
  - Bước 5: bảng rà soát đầu tiên của phiên OCR xong mới nhất — "… n dòng, m đạt chuẩn, k chưa đạt (… chưa kiểm, … thiếu C/D/I/J)"; như Bước 5 (`merge_review`), mọi trạng thái khác *Đã kiểm* — kể cả gõ tay ngoài danh mục như "đã kiểm" — là chưa kiểm (29/10/2026, rà soát T2-206; trước đó chỉ đếm "Chưa kiểm" nên khung báo ✅ rồi Bước 5 từ chối); bảng hỏng / thiếu sheet, cột (`read_review` ném `SystemExit`) → ❌ "Bảng rà soát của <phiên>: … — đổi tên file đó rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát", hoặc chọn phiên khác" như Bước 3 với sổ hỏng (29/10/2026, rà soát T2-102; trước đó traceback `BadZipFile` hoặc trang cụt lặng lẽ sau "Sẵn sàng?");
  - chế độ kho: thêm dòng ❌ "Kho gần đầy (…%) … — bộ chạy KHÔNG đẩy kết quả lên kho" khi bản ghi dung lượng của máy quản trị (còn mới, nhớ 30 s như thanh bên) ≥ 95 % (`commands.dong_dung_luong_kho`, quyết định 29/10/2026) — nút Chạy vẫn bấm được, bộ chạy giữ kết quả ở vùng tạm.
- **Bước này làm gì** = `commands.thong_tin_buoc(stage, luong)` (Bước 0 lấy `KIEM_TRA_INFO[luong]`, các bước khác `STAGE_INFO`).

### 3.5 Dựng lệnh, chạy script, một việc một lúc

- Dựng lệnh bằng `ui/core/commands.py`, chạy script qua `ui/core/runner.py` với nhãn `commands.nhan_buoc(stage, luong)` — tiến trình con `python -X utf8` nhận `GTDD_DIA_BAN`, log stream, một việc một lúc cho cả ứng dụng.
- `commands.viec_thuoc(status)` nhận diện (luồng, bước) của việc đang chạy từ argv của runner (thay cách so nhãn); đang chạy bước của luồng kia → trang này hiện cảnh báo "Đang chạy <bước> — xem/dừng ở trang Chạy bước OCR/Excel" và nút Chạy khóa; khung kết quả lần chạy gần nhất chỉ hiện ở trang của luồng đó.
- Dừng = `taskkill /T` (cả cây tiến trình con; `soffice` là con nên tắt theo). MicroStation đọc bản đồ do DCOM sinh, không thuộc cây: nút ⏹ Dừng (→ Xác nhận dừng) trang Bản đồ tắt theo PID đã ghi; đóng cửa sổ giao diện giữa lúc đọc (atexit → Dừng) thì MicroStation ngầm còn chạy tới lượt đọc sau trong cùng bộ (chế độ kho: lượt đọc bộ nào cũng được — quét các vùng tạm sót của bước Đọc bản đồ) — lượt đó tự tắt nó trước khi khởi động (rà soát T4-209 / RV-1).
- Dòng *Lệnh:* dưới nút Chạy = `commands.display_command` — chuỗi để chép chạy tay trong PowerShell (lệnh thật của runner là danh sách argv, không qua shell): tham số có ký tự ngoài chữ / số / `_ . / : \ = + -` (dấu cách và & ' | ; ( ) $ { } , dấu backtick …) bọc nháy đơn, nháy đơn trong tên nhân đôi — 29/10/2026 (rà soát T4-206; trước đó chỉ bọc nháy kép khi có dấu cách: tên `A&B(1).xlsx` dán vào là lỗi cú pháp, `A$B.xlsx` thành `A.xlsx`).
- Tham số gõ tay (mã phiên mới, tên sheet đã xử lý, tên TDP) về NFC trước khi dựng lệnh (`commands._chuan_p`, các ô nhập cũng gọi `config.nfc`); đường dẫn file giữ nguyên dạng trên đĩa.

### 3.6 Tiến độ, kết quả, Tiếp theo và Lịch sử chạy

- Khi chạy có thanh tiến độ i/N + ETA đọc từ log; xong có khung kết quả + nút Mở thư mục + "Tiếp theo" theo thanh bước của luồng (`commands.buoc_ke`):
  - sau Bước 2 → "nhập cột vàng ở trang Sổ theo dõi rồi chạy Bước 3";
  - sau Bước 3 → "Luồng Excel xong — đơn Word trong bieu_mau/";
  - sau Bước 4 OCR mới → link Rà soát OCR (không hiện sau chế độ "Chỉ tạo lại bảng rà soát"; sau "Tiếp nhận cho nhiều máy" → chọn chế độ Tham gia trên mỗi máy; sau "Chấm điểm theo bộ chuẩn" → chỉ chỗ file điểm `danh_gia/<mã phiên>.md`);
  - sau Bước 5 → "Xong — bàn giao (Hướng dẫn mục 7)".
- Log trong expander có lọc/tải; Lịch sử chạy từ `data/_he_thong/log_giao_dien` (Bước 0 ghi kèm luồng đọc từ tiêu đề log). Nút **⬇ Tải** của Lịch sử chạy nhận hàm `read_bytes` (đọc file khi bấm, không đọc 20 file mỗi lượt vẽ): log bị xóa giữa lúc liệt kê và lúc bấm thì nút báo lỗi tải, trang không vỡ (29/10/2026, rà soát T2-108).
- Đang chạy: nút **⏹ Dừng** mở hộp, bấm **Xác nhận dừng** mới dừng — cùng nhãn và hộp xác nhận ở trang Báo cáo ngày, Quản trị kho (29/10/2026, rà soát T6-102; trước đó "⏹ Dừng việc đang chạy" ở đây, "■ Dừng" bấm là dừng ở hai trang kia). Hai fragment 1 s (`_tien_do`, `_log`): lượt vẽ cả trang lúc rảnh hạ cờ `was_running`, nên việc xong chỉ vẽ lại cả trang một lần (rà soát T5-106; trước đó `_log` gọi `st.rerun()` thêm một lần sau lượt `_tien_do` gọi).
- Câu báo nói bước tiếp: "Chưa có phiên nào chạy Bước 1 — chạy Bước 1 (chọn 1 · Phân loại trên thanh bước) trước.", "Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước.", khung lỗi "… — dừng vì lỗi sau … (mã thoát N). Dòng lỗi dưới đây và khối Log nói nguyên nhân — sửa rồi bấm ▶ Chạy lại." (rà soát T2-310).
- Bước 4 *OCR mới* / *Tham gia*: thanh trượt **Hồ sơ xử lý song song** (1 … số nhân CPU, mặc định số nhân CPU); máy 1 nhân (hoặc `os.cpu_count()` trả None) không vẽ thanh trượt (Streamlit từ chối min = max) mà ghi "Máy 1 nhân: xử lý 1 hồ sơ một lúc." — `--workers 1` (29/10/2026, rà soát T2-101; trước đó khung tham số vỡ, không có nút Chạy).

## 4. Trang Rà soát OCR

- Chưa có phiên Bước 4 → "Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR."; phiên chưa có bảng → "Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" ở trang Chạy bước OCR."; bảng không có dòng → "Bảng rà soát trống — …" (rà soát T2-310).
- Nút đọc lại bảng là **↻ Đọc lại** (cùng họ nhãn ↻ Đọc lại của Sổ theo dõi, Quản trị kho, ↻ Đọc lại kho của Chạy bước / Bản đồ — 29/10/2026, rà soát T6-103; trước đó "Làm mới"); câu báo nhắc nút dùng đúng nhãn này. Bộ lọc **Trạng thái** có placeholder *Chọn trạng thái* (bỏ hết lựa chọn không còn chữ Anh *Choose options*).
- Chế độ kho: phiên, bảng Google Sheet và ảnh trang đọc từ kho — xem [kho-drive.md](kho-drive.md) (mục 6 Giai đoạn 3 Google Sheets, mục 8 Giai đoạn 5).
- `ocr.review.read_review(full=True)` + `update_review` ghi theo ID dòng.
- Khung ảnh `ui/core/image_viewer.py` nhúng mọi trang GCN/GT của dòng dạng JPEG cạnh dài 2200 px trong iframe (`ui/trang/nhung.py`: `st.iframe`, Streamlit cũ chưa có thì `components.html` — bản mới báo khấu hao `components.html` trên console); zoom/kéo/chuyển trang/toàn màn hình chạy ở trình duyệt không rerun, trạng thái nhớ qua sessionStorage.
- Nút "Mở rộng" mở cùng khung trong `st.dialog`.
- Chọn hai cấp Hồ sơ → Dòng người–thửa (`ra_soat.nhan_ho_so`); dòng hiện tại nhớ theo `_id` (`ui/core/ra_soat.py`) nên "Lưu và sang dòng kế" đúng cả khi dòng vừa lưu rời bộ lọc.
- Phần đầu trang gọn một hàng, vấn đề dạng chip, nút **?** hướng dẫn (`ra_soat.HUONG_DAN_NGAN`).
- Form cuộn riêng cao bằng khung ảnh.
- Phím tắt Ctrl+Enter / Ctrl+Shift+Enter. Hai nút **Lưu** / **Lưu và sang dòng kế** đặt `wrap=True`: ở 1366×768 nửa cột form còn khoảng 66 px cho nhãn (gợi ý phím tắt vẽ trong nút) — nhãn xuống dòng thay vì cắt thành "Lưu và s…" (29/10/2026, rà soát T6-108; cần kiểm bằng mắt trên màn 1366×768).
- Bảng đọc vào đã NFC (`review.read_review`; trên kho `kieu.chuoi`): trạng thái gõ dấu tổ hợp trong Excel vẫn lọc / thống kê đúng. Trạng thái ngoài danh mục (sửa tay) → ô radio về *Chưa kiểm* thay vì `ValueError` vỡ trang; lưu lần tới ghi lại giá trị đúng. `ra_soat.tinh_thay_doi` so và ghi chuỗi dạng NFC (dán chữ dấu rời vào ô không thành "sửa").
- Ô đang gõ không mất giữa chừng (29/10/2026): khóa widget của form theo bộ đếm `rs_nap` trong `session_state` — chỉ tăng khi chính người kiểm **Lưu**, **Thêm dòng** hay bấm **↻ Đọc lại** — không theo mtime file / phiên bản Drive. Người khác sửa bảng (dòng khác hay cùng dòng), Excel ghi file, bấm ⛶ Mở rộng hay đổi bộ lọc đều không làm form nạp lại. Dòng lúc vẽ form và mtime lúc đó nhớ ở `rs_goc`: thay đổi tính so với dòng đó (ô người khác vừa sửa mà mình không đụng không bị ghi trả giá trị cũ), trên kho cũng là giá trị lúc nạp gửi kèm. Khóa gồm cả phiên + bảng + ID dòng (`ra_soat.widget_key(c, "<phiên>|<bảng>|<ID>", rs_nap)`): đổi ô **Bảng rà soát** sang bảng có dòng cùng ID (`ra_soat_moi_<giờ>`) thì form hiện giá trị của bảng mới, không giữ ô (và giá trị gõ dở) của bảng trước rồi ghi nhầm sang.
- Chế độ máy: lúc Lưu, file đổi mtime so với lúc vẽ form → `st.error` "Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại." (giá trị đang gõ còn trên form); `review.update_review(mtime=…)` kiểm lại trong khóa ghi nên hai tab lưu gần nhau thì tab sau nhận đúng câu này (không mất sửa của tab trước, không traceback). Lỗi ghi file khác (`OSError`) → "Không ghi được bảng: … — thay đổi vẫn còn trên form, bấm Lưu lại."
- Chế độ kho: ô bị người khác sửa → cảnh báo "Không lưu "<cột>": đã được sửa ở trình duyệt — trên Sheet giờ là "…", bạn vừa nhập "…". Form đã hiện giá trị trên Sheet — sửa lại nếu cần rồi Lưu." (giá trị vừa gõ lấy từ `xung_dot[…]['moi']` của `review.sua_ra_soat_sheets`). Lưu kèm đổi trạng thái mà có ô trùng (kể cả chỉ *Ghi chú người kiểm*) thì trạng thái **không** đổi (dòng giữ *Chưa kiểm*, ở lại bộ lọc, thêm cảnh báo "Trạng thái rà soát": chưa đổi vì có ô cùng dòng bị trùng) — trang ghi ô trước, sạch mới ghi trạng thái.
- Chế độ kho, cảnh báo của lớp bảng (`kq.canh_bao` của `review.sua_ra_soat_sheets` — ví dụ có người sắp xếp / chèn dòng trên web đúng lúc lưu: "Dòng N của "Rà soát" đổi chỗ trong lúc ghi nên bị ghi nhầm — xem lịch sử phiên bản của Sheet") của nút **Lưu** và **Thêm dòng** giữ ở `session_state['rs_canh_bao']` và hiện `st.warning` đầu trang ("Lần lưu <ID> (<bảng>, phiên …): …") qua `st.rerun()` tới lần Lưu / Thêm dòng / **↻ Đọc lại** sau — 29/10/2026 (rà soát T1-202 / RV-2); trước đó trang chỉ đọc `xung_dot`, toast "Đã lưu" trong khi ô của dòng khác mang giá trị sai.
- Form **Thêm dòng tay** (29/10/2026, rà soát T1-205 / T2-203 / T2-307 / T1-207 / T1-206): `st.form('them_dong', enter_to_submit=False)` — Enter trong ô không bấm Thêm dòng; *Họ và tên*, *Số định danh / CCCD*, *Ngày sinh* đều trống → "Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh — điền ít nhất một ô (H, I hoặc J) rồi bấm Thêm dòng.", không ghi (dòng tay mặc định *Đã kiểm* nên bộ lọc *Chưa kiểm* không hiện và Bước 5 đưa thẳng vào báo cáo — trước đó một lần Enter lỡ tay thêm dòng người không tên); ô *Mã hồ sơ* trống → "Không thêm được dòng: ô Mã hồ sơ trống — …", runner đang chạy Bước 4/5 trên phiên → "Đang có việc chạy trên phiên này (Bước 4/5), chờ xong." như nút Lưu — cả hai không ghi gì; bảng đang mở trong Excel → "Không thêm được dòng: bảng đang mở trong Excel. Đóng Excel rồi bấm Thêm dòng lại."; lỗi kho → "Không lưu được lên kho: … (dòng vẫn còn trên form)". Các ô đã gõ còn trên form. Trước đó chỉ bắt `PermissionError`: thiếu mã hay mất mạng ra traceback.
- Nút **Lưu** chế độ máy: dòng không còn trong bảng (`KeyError` của `update_review`) → "Không lưu được: Không có dòng ID "…" trong … — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn còn trên form)." (trước đó raise lại thành traceback). Bảng đang mở trong Excel → "Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên form)."
- Chế độ kho, mọi lời đọc kho của lượt nằm trong `try/except KhoLoi` (29/10/2026, rà soát T2-209): kết nối, liệt kê phiên, đọc bảng (`_rows_kho`) → "Không đọc được kho Drive: … — kiểm mạng rồi bấm ↻ Đọc lại hoặc tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên."; ảnh trang / JSON hồ sơ (`_trang_kho`, `_ho_so_kho`, `_jpeg_kho`) → "Không đọc được ảnh trang trên kho Drive: …"; rồi dừng trang (trước đó lỗi lúc đọc bảng / ảnh ra traceback).
- Bảng rà soát không đọc được (`review.read_review` ném `SystemExit` '✗ …': file cụt / ghi dở, không phải xlsx, thiếu sheet "Rà soát" hay cột bắt buộc) → `st.error` "Không đọc được bảng rà soát … — lấy bản sao lưu trong log/sao_luu_ra_soat/ của phiên (nếu có), hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát"…" rồi dừng — 29/10/2026 (rà soát T8-203); trước đó traceback `BadZipFile`, thiếu sheet thì trang cụt không báo. Ô *Bảng rà soát* vẽ trước nên vẫn đổi sang bảng khác được.
- Kết nối kho của trang (`_ket_noi_theo(mốc đăng nhập, id(lớp Kho))`) khóa thêm theo lớp `kho.kho.Kho` đang nạp như trang Bản đồ: sửa code + F5 (`core/nap_lai` gỡ gói kho) thì mở kết nối mới — trước 29/10/2026 (rà soát T2-202) `_phien_kho` trả `TepKho` của lớp cũ, `st.cache_data` không pickle được → trang vỡ `UnserializableReturnValueError … _phien_kho()` tới 30 phút.

## 5. Trang Sổ theo dõi

- Chưa có sổ → "Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel."
- `ui/core/tracker_io.py`: chỉ sửa cột vàng theo Mã tờ-thửa, giữ công thức/dropdown, sao lưu.
- `st.data_editor` không tô màu cột (column_config của Streamlit không có màu nền): chú thích trên bảng nói cột từ Bước 1 (STT … Sheet nguồn) và cột Kiểm tra bị khóa — xanh trong file Excel; cột nhập tay (Đồng sử dụng … Ghi chú, vàng trong file Excel) sửa ngay trên bảng (29/10/2026, rà soát T6-204; trước đó "cột xanh … cột vàng" trong khi bảng trên trang cùng một màu). Nút **↻ Đọc lại** (help: đọc lại sổ từ file / trên kho; bỏ các ô chưa lưu — trước 29/10/2026 "Làm mới từ file" / "Làm mới từ kho", rà soát T6-103).
- Chế độ kho: đọc/ghi Google Sheet trên kho kèm giá trị lúc nạp, nút "Mở Google Sheet" (xem [kho-drive.md](kho-drive.md) mục 6 Giai đoạn 3 Google Sheets).
- Chuỗi đọc vào là NFC (`tracker_io.load` / `load_kho` dùng `T.chuan_so`; `_s` NFC) nên `check_rules`, `diff`, `validate`, khớp tiêu đề không lệch vì cách gõ dấu; giá trị người sửa ghi ra cũng NFC. Công thức cột `Kiểm tra` trong xlsx / Sheet so chuỗi thô nên với ô gõ dấu rời có thể khác cảnh báo `check_rules` trên trang — chấp nhận.
- Ô **Tìm Mã tờ-thửa / Tên chủ / Thông tin chủ** gấp dấu hai phía (`config.khong_dau`: NFD → bỏ dấu tổ hợp → đ→d → chữ thường): gõ `pham van sac`, `Phạm Văn Sắc` hay dạng dấu rời đều khớp; khóa tìm của từng dòng tính sẵn trong loader có cache (`tracker_io.khoa_tim`), không tính lại mỗi lượt gõ.
- Loader có cache (`_load(đường dẫn, mtime)` chế độ máy, `_load_kho(file_id, phiên bản, …)` chế độ kho, `ttl` 10 phút) giữ tối đa 2 bản (`max_entries=2`): sổ đổi ngoài trang nhiều lần (Bước 2 chạy lại, Excel lưu, người khác sửa Sheet) không giữ thêm bản đầy đủ trong RAM (rà soát RV-4, như T5-103 của trang Rà soát OCR).
- Ô đã sửa chưa lưu nằm ở đệm theo Mã tờ-thửa trong `session_state['so_sua_cho']` (theo từng sổ; `tracker_io.gop_sua`: mỗi ô nhớ giá trị lúc bắt đầu sửa và giá trị mới), phủ lên bảng trước khi vẽ — gõ ô Tìm, đổi bộ lọc, đổi trang, sổ được ghi ngoài (Bước 2 xong, Excel lưu) hay Google Sheet có người sửa đều **không** xóa ô đang sửa (29/10/2026; trước đó key bảng gồm bộ lọc + mtime / phiên bản nên mọi thao tác đó bỏ ô vừa sửa không báo). Còn đệm thì trên bảng có `st.warning` "Còn n thửa chưa lưu — đổi lọc, ô Tìm hay trang vẫn giữ…"; **Lưu vào sổ theo dõi** ghi cả đệm (cả thửa đang bị lọc khuất); Lưu xong hoặc **↻ Đọc lại** bỏ đệm. Key bảng = bộ đếm Lưu / ↻ Đọc lại + dấu các Mã tờ-thửa đang hiện (bảng ghi ô sửa theo vị trí dòng nên tập dòng đổi là bảng mới). Tập dòng đổi đúng lượt có ô vừa sửa (Bước 2 / máy khác vừa thêm thửa khớp lọc) thì ô đó chỉ còn trong trạng thái bảng cũ: trang nhớ bảng vẽ lượt trước (`session_state['so_bang_truoc']`: bộ đếm, key, Mã tờ-thửa theo vị trí dòng) và gộp `edited_rows` của nó vào đệm trước khi vẽ bảng mới (29/10/2026; trước đó ô ấy mất không báo).
- Chế độ máy: lúc Lưu, ô đang sửa mà sổ vừa nạp không còn giữ giá trị lúc bắt đầu sửa (`tracker_io.doi_ngoai`) → `st.error` "File đã bị sửa ngoài (Excel?) sau khi nạp: <thửa> "<cột>" — bấm ↻ Đọc lại rồi sửa lại.", không ghi; sổ chỉ đổi ở ô khác (Bước 2 ghi cột máy, thêm thửa) thì vẫn lưu. Thửa trong đệm không còn trong sổ (dòng bị xóa / đổi Mã tờ-thửa trong Excel) → ghi các thửa còn lại, bỏ đệm, báo "Không còn trong sổ (ai đó đã xóa dòng?): …" như chế độ kho (29/10/2026; trước đó Lưu ném `KeyError`, lần Lưu nào cũng lỗi tới khi bấm đọc lại). Chế độ kho: giá trị lúc bắt đầu sửa là giá trị gửi kèm (`apply_changes_kho` báo ô người khác vừa sửa, không đè).
- Chế độ máy, ghi sổ (`tracker_io.apply_changes`): mọi lần lưu trong tiến trình đi lần lượt qua một `threading.Lock` (hai tab là hai luồng của cùng tiến trình) — nạp sổ, áp ô đã sửa, sao lưu, ghi file tạm riêng (`THEO_DOI_GCN.<ngẫu nhiên>.tmp`, dọn khi lỗi) rồi `os.replace`, tất cả trong khóa nên hai tab lưu hai thửa cùng lúc đều vào sổ (29/10/2026; trước đó tên tạm cố định `THEO_DOI_GCN.tmp.xlsx` làm mất sửa của một tab, tab kia traceback `FileNotFoundError`). Ngay trước khi đổi tên, dấu sổ (`T.dau_so`: mtime ns, cỡ, id file) khác lúc nạp — Bước 2 chạy từ dòng lệnh / app khác hay Excel vừa ghi — thì không ghi, ném `tracker_io.SoDaDoi`; trang báo "Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại (thay đổi vẫn còn trên bảng)." Lỗi ghi khác (`OSError` ngoài `PermissionError`) → "Không ghi được sổ: … — thay đổi vẫn còn trên bảng, bấm Lưu lại." Bước 2 phía bên kia cũng kiểm dấu sổ trước khi ghi ([cac-buoc.md](cac-buoc.md) mục 3).
- Chế độ máy, Lưu xong: câu "Đã lưu N thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn)." đi qua `session_state['so_theo_doi_bao']` (khóa `ghi_may`) như kết quả Lưu của chế độ kho, hiện ở khung trên bảng sau `st.rerun()` và còn tới khi sửa tiếp — 29/10/2026 (rà soát T1-103 / T2-303; trước đó `st.success` ngay trước `st.rerun()` không bao giờ tới trình duyệt). Lưu gặp `KeyError` / `ValueError` của `apply_changes` — dòng Mã tờ-thửa trống (gõ tay dưới bảng trong Excel), thửa không còn trong sổ — → "Không lưu được: … (chưa ghi gì; thay đổi vẫn còn trên bảng)." (rà soát T1-105; trước đó traceback).
- Sổ không có sheet *THEO DÕI* (đổi tên / xóa trong Excel): `tracker_io.load` ném `ValueError` "Sổ … không có sheet "THEO DÕI" … — mở bằng Excel đặt lại tên sheet … rồi tải lại trang (F5)."; trang `st.error` rồi dừng (rà soát T1-109; trước đó traceback `KeyError: 'Worksheet THEO DÕI does not exist.'`).
- Chế độ kho: kết nối, tìm sổ và đọc Google Sheet (`_load_kho`) cùng một `try/except KhoLoi` → "Không đọc được sổ trên kho Drive: … — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên." (rà soát T2-209; trước đó lỗi lúc đọc Sheet ra traceback). Kết nối `_ket_noi(mốc đăng nhập, id(lớp Kho))` khóa thêm theo lớp Kho đang nạp như trang Rà soát / Bản đồ (rà soát T2-202).

## 6. Trang Bản đồ

Trang **Bản đồ** (`ui/views/5_ban_do.py`, logic `ui/core/ban_do.py`). Script đọc DGN `scripts/xuat_ban_do.py` (MicroStation qua COM, thuật toán chọn level, khung tờ file tổng) mô tả ở [cac-buoc.md](cac-buoc.md) mục 10 Đọc bản đồ địa chính DGN; mục này chỉ nói về trang.

### 6.1 Chế độ kho

- Chế độ kho (`KHO_BACKEND=drive`): bảng cập nhật thửa là Google Sheet `ban_do/CAP_NHAT_THUA` trên kho dùng chung cả nhóm (`ban_do.nap_cap_nhat_kho` / `luu_cap_nhat_kho`; lần lưu đầu tạo bảng) — lưu một thửa kèm giá trị lúc nạp, ô người khác vừa sửa không bị đè mà báo dưới thẻ thửa tới lần lưu sau, tab `_NHAT_KY` ghi email.
- Bộ bản đồ (`ban_do/bo_ban_do.json` + thư mục bộ có tờ — `config.bo_ban_do_tu` dùng chung cho máy và kho), tờ (`ban_do/<bộ>/<tờ>.json`, nhớ theo ID + phiên bản Drive, tối đa 40 tờ) và kết quả Bước 1 (Google Sheet `PHAN_LOAI_DAT` của phiên mới nhất mỗi TDP, xuất xlsx vào bộ nhớ cho `nap_gd1`) cũng đọc từ kho (`paths.bo_ban_do` / `list_ban_do` → `core/kho_ui`; hai lượt liệt kê cho cả `ban_do/`, nhớ 60 s).
- Khối file DGN ở chế độ kho:
  - thêm bộ / tên, màu / bộ chính sửa `ban_do/bo_ban_do.json` trên kho từ bản mới nhất (`kho_ui.sua_bo_ban_do`, `ban_do._sua_bo` — hai người cùng sửa không đè nhau);
  - tải .dgn lên `dau_vao/ban_do/<bộ>/` trên kho (`kho_ui.tai_len_dgn`, cùng tên thì thay file cũ; `on_change` của ô chỉ đặt cờ `doc_cho`, việc tải chạy ở lượt vẽ sau ngay dưới ô để hiện thanh *Đang tải lên kho i/N* qua `tien_do` — trong callback trang không vẽ được gì; `chay_tren_kho._ket_thuc` in *Đang đề nghị chuyển sở hữu…* trước `de_nghi_so_huu` / `so_huu.de_nghi_cua_toi`, file đã đề nghị thì bỏ qua nhờ lấy quyền kèm lượt liệt kê — xem [kho-drive.md](kho-drive.md); trước 29/10/2026 bước này hỏi lại từng file, 125 file ≈ 7 phút) là đọc ngay qua bộ chạy (`chay_tren_kho.py --buoc ban_do -- xuat_ban_do.py --bo <bộ> --dgn kho:…`, xem [kho-drive.md](kho-drive.md) mục 8.8);
  - bảng file .dgn dựng từ thuộc tính tờ trên kho, một lượt liệt kê, không tải tờ (`ban_do.danh_sach_dgn_kho`; *Cần đọc lại* so sha256 .dgn lúc đọc với .dgn bây giờ — Drive đổi giờ sửa của .dgn cả khi chỉ chuyển sở hữu; tờ chưa có thuộc tính là *không rõ nguồn*);
  - **⏹ Dừng** → **Xác nhận dừng** tắt riêng script đọc theo PID bộ chạy ghi trong vùng tạm (`pid_script`) và MicroStation theo file PID trong vùng tạm (`microstation_<pid>.pid`) — bộ chạy vẫn đẩy tờ đã đọc, trả khóa, xóa vùng tạm (đang kéo .dgn về thì dừng cả bộ chạy, đang đẩy thì để làm nốt); chỉ xét vùng tạm tạo từ lúc runner bắt đầu (vùng tạm cũ treo lại có `pid_script` đã chết, PID có thể đã cấp cho chương trình khác — rà soát T4-203);
  - dải pha có thêm *Kéo về* (chờ khóa, kéo .dgn về) và *Lưu lên kho* (đẩy, kiểm, đề nghị chuyển sở hữu, dọn vùng tạm — mỗi bước một câu, từ dòng mốc `[kho]`); kết quả ghi *đã lưu lên kho* hoặc báo xung đột;
  - không có nút xóa bộ / file (thành viên không bỏ được file của kho vào thùng rác);
  - **↻ Đọc lại kho**, mở `ban_do/` trên Drive;
  - khối "bố cục phẳng" không hiện.
- Cách kho hoạt động chung (bộ chạy, khóa, vùng tạm): [kho-drive.md](kho-drive.md) mục 8 (Giai đoạn 5) và 8.8 (đọc bản đồ trên kho).

### 6.2 Bộ bản đồ, bộ chính và bộ phụ

- **Bộ bản đồ** (24/10/2026, người dùng có bản trước và sau quy hoạch): mỗi bộ một thư mục con `dau_vao/ban_do/<bộ>/*.dgn` và `ban_do/<bộ>/<tờ>.json` (`config.thu_muc_bo_ban_do`), cấu hình `ban_do/bo_ban_do.json` (`config.doc_bo_ban_do` suy thêm bộ từ thư mục có JSON; bộ chính thiếu → `sau_quy_hoach` nếu có, không thì bộ đầu). JSON tờ hỏng (chép dở, sửa tay) → `_tj` trả tờ rỗng mang `loi`, trang hiện `st.error` "Tờ N (<bộ>): không đọc được N.json (…) — … đọc lại file .dgn của tờ…" và vẫn chọn được tờ khác (29/10/2026, rà soát T2-204; trước đó traceback `JSONDecodeError`).
- **Bộ chính** tô màu Bước 1, nhận cập nhật thực địa (CAP_NHAT_THUA.xlsx theo tờ-thửa của bộ chính — không thêm cột bộ), KML, đối chiếu; tạo bộ `sau_quy_hoach` thì tự thành bộ chính (`ban_do.tao_bo`), đổi được trên trang.
- **Bộ phụ** (một bộ được chọn khi có nhiều) chỉ vẽ viền màu của bộ, nét đứt dài, pane + renderer SVG riêng.
- Ô *Tờ bản đồ* là hợp tờ mọi bộ; nhãn gọn để không cắt chữ ở 1366 px (29/10/2026, rà soát T6-109; trước đó luôn liệt kê tên mọi bộ có tờ): `81 (cả 2 bộ)`, thiếu ở bộ nào thì `82 (chỉ Trước quy hoạch)`, địa bàn một bộ chỉ `81`; lọc TDP thì thêm `· N thửa <TDP>`. Cột ô Tờ rộng 1,3 phần của hàng đầu trang (`st.columns([1, 1.3, 1, 2.7])`).
- Bố cục phẳng cũ (dgn/json ở gốc) → trang hiện nút chuyển vào bộ `truoc_quy_hoach` (`chuyen_cau_truc_du_lieu.chuyen_bo_ban_do_phang`, cũng có `--bo-ban-do`); `xuat_ban_do.py --bo <mã>`.
- Cache tờ trên trang khóa theo đường dẫn + mtime (không chỉ số tờ) để đổi địa bàn/bộ không lẫn.
- Tên bộ lưu dạng NFC gọn khoảng trắng (`tao_bo`, `doi_bo`); trùng tên xét bằng `config.chuan_tdp` (không phân biệt hoa/thường, cách gõ dấu). So hai bộ (`_khac_nhau`): tên chủ so cùng khóa đó.

### 6.3 Ghép hai bộ và so sánh

- `ban_do.ghep_hai_bo` ghép thửa hai bộ cùng tờ: cùng số thửa trước, không khớp thì theo vị trí (tâm thửa này trong đa giác thửa kia, `hinh_hoc`); gắn `doi_ung` {số thửa, cách, khác: loại đất / chủ / diện tích tính lệch > 1 m² và > 1 % / tâm dịch > 0,5 m}.
- `so_sanh_bo` → ba bảng (khác nhau, chỉ ở chính, chỉ ở phụ) + Excel.
- Trên bản đồ: nút **Lớp** (▣, phím L) có icon mắt bật/tắt từng bộ, số thửa bộ phụ, *Chỉ thửa khác nhau*, *Gạt so sánh* (W: thanh kéo tự viết bằng `clip-path` trên SVG từng renderer, trái bộ phụ phải bộ chính, nhãn ẩn theo bên; không dùng plugin).
- Thẻ thửa: khối DGN hai cột (bộ phụ | bộ chính), ô khác nền vàng, dòng đầu ghi cách ghép; bấm thửa bộ phụ đã ghép → chuyển sang thửa bộ chính, chưa ghép → thẻ "chỉ có ở bộ phụ" không có form.

### 6.4 Khối File bản đồ (.dgn) của địa bàn

- Khối **File bản đồ (.dgn) của địa bàn — N bộ, M tờ đã đọc** (chế độ kho: *… trên kho …*; cuối trang; lên đầu khi chưa có tờ): radio bộ đang thao tác, popover *Thêm bộ* (chỉ nhập TÊN + màu; mã thư mục tự sinh bằng `ban_do.ma_bo_tu_ten` = `config.chuan_hoa_ten`: bỏ dấu, chữ thường, `_`, trùng thêm `_2`; người dùng không quản lý mã — chốt 24/10/2026; mã không bao giờ là thư mục hệ thống `raw` / `sao_luu` — tên "Sao lưu" ra mã `sao_luu_2`, `ban_do.MA_HE_THONG`; bộ cũ đã mang mã đó thì *Bỏ bộ* từ chối), *Bộ chính*, đổi tên/màu, *Bỏ bộ …* (popover xác nhận, nút **Bỏ bộ, dời .dgn sang _cu_**: `ban_do.xoa_bo` dời cả thư mục .dgn của bộ sang `dau_vao/ban_do/_cu_<giờ>/<bộ>/` — không xóa, chốt 29/10/2026 — và xóa thư mục tờ đã đọc của bộ; không bỏ bộ chính khi còn bộ khác).
- Các ô có key của khối nhận giá trị trên đĩa qua `_theo_goc` (29/10/2026, rà soát T6-302 / T6-303 — Streamlit bỏ qua `index=` / `value=` khi có key): *Thêm bộ* gợi ý bộ kế tiếp (tên chưa dùng trong `BAN_DO_BO_TEN` + màu `BAN_DO_BO_MAU[số bộ]`) — tạo xong *Trước quy hoạch* thì hai ô sang *Sau quy hoạch* / màu thứ hai, không báo "Đã có bộ tên"; radio *Chọn bộ chính* và ô *Tên hiển thị của bộ* / *Màu viền* theo bộ chính, tên, màu trên đĩa khi chúng đổi (tab / máy khác, `tao_bo` tự đặt *Sau quy hoạch* làm bộ chính) nên nút *Đặt làm bộ chính* / *Lưu tên/màu* không bật sẵn để đổi ngược; người dùng đang sửa ô mà đĩa không đổi thì giữ. Địa bàn chưa có bộ: chỉ một câu "Chưa có bộ bản đồ nào. Thêm bộ…" trong khối (trước 29/10/2026 thêm một khung vàng gần trùng chữ bên dưới — T6-110).
- Trên giao diện gọi việc này là **đọc** (không dùng chữ "xuất", người dùng chốt 24/10/2026: không có bản sao nào ghi đi nơi khác, chỉ sinh JSON tờ trong `ban_do/`).
- Tải .dgn lên (lưu vào `data/<địa bàn>/dau_vao/ban_do/`, chọn là đọc ngay qua `JobRunner`, nhãn việc `Đọc bản đồ`).
- Bảng mọi file .dgn với trạng thái tính theo trường `nguon` trong JSON tờ (`ban_do.danh_sach_dgn`: Đã đọc kèm danh sách tờ và số thửa, Chưa đọc, Cần đọc lại khi file .dgn mới hơn `xuat_luc`, Lỗi; file tổng không có số trong tên vẫn nhận đúng 26 tờ — cách cũ suy số tờ từ tên file báo nhầm "chưa xuất").
- Chọn dòng (`st.dataframe` multi-row) rồi *Đọc lại N file đã chọn* hoặc *Bỏ N file đã chọn* (popover xác nhận, nút **Dời sang _cu_**; `ban_do.xoa_dgn` dời file .dgn sang `dau_vao/ban_do/_cu_<giờ>/<bộ>/` — không xóa file trong `dau_vao/` — và xóa JSON + raw của các tờ đọc từ nó, giữ CAP_NHAT_THUA.xlsx; thư mục `_cu_…` không thành bộ khi quét); *Đọc N file cần đọc*, *Đọc lại tất cả* (`--ghi-de --doc-lai`).
- Ô *Số tờ (tùy chọn)* (cạnh ô tải lên) thêm `--to <số>` khi tải lên đúng 1 file, **hoặc** khi chọn đúng 1 dòng rồi bấm *Đọc lại 1 file đã chọn* (người dùng chốt 29/10/2026, rà soát T10-109: sửa tờ nhận sai số vì tên file không chứa đúng số tờ, không phải tải lại file); chọn nhiều dòng, *Đọc N file cần đọc*, *Đọc lại tất cả* thì bỏ qua ô (mỗi file theo số trong tên). Khi số sẽ áp, nhãn nút thành *Đọc lại 1 file đã chọn thành tờ N*; file đã đọc ra nhiều tờ (file tổng, `len(f["to"]) > 1`) không nhận `--to` (`--to` tắt tách khung tờ, cả file thành một tờ); lần đọc đã dùng số thì cờ `so_to_xoa` xóa ô ở lượt sau, trước khi vẽ ô — số cũ không áp nhầm vào file khác (rà soát RV-2 của C4). Chưa có tờ nào thì câu nhắc chỉ nút *Đọc … file cần đọc* (trước đó nói nút "Đọc" không có trên trang).
- Tờ có JSON mà file nguồn không còn liệt kê là *không rõ nguồn*, xóa được (`xoa_to`).
- Khi đang đọc (thông báo theo kế hoạch 29/10/2026 — mọi nút Đọc / Đọc lại / tải lên đi chung một trình tự pha), tự làm mới 3 s:
  - dòng *Đang đọc bộ "…": N file — …* (hoặc *mọi file của bộ*) suy từ argv của việc (`ban_do.viec_doc`, cả khi bọc qua `chay_tren_kho.py`); bảng file ghi *Đang đọc…* cho các file đó;
  - dải pha `✓ Đọc (MicroStation) → ● Dựng thửa` và một câu thường nói đang làm gì (`ban_do.trang_thai_doc`: *Đang mở MicroStation ngầm (lần đầu mất khoảng 30 giây)…*, *Đang đọc dc79.dgn (tờ 79) — file 1/56*, *Đang dựng thửa — xong 3/56 tờ · tờ 79: 241 thửa*…); thanh tiến độ chỉ hiện ở pha đếm được (đọc file i/N, dựng tờ i/N), pha khác là khung ⏳ để không có thanh đứng 0 % hay đầy 100 % mà việc chưa xong;
  - popover **⏹ Dừng** → nút **Xác nhận dừng** (key `btn_huy`, như trang Chạy bước — rà soát RV-3 của C4, trước 29/10/2026 nút *Hủy* dừng ngay không hỏi; tắt MicroStation theo file PID của bộ (`microstation_<pid>.pid`, mỗi phiên một file), chỉ PID còn là `ustation.exe` — `doc_dgn.tat_microstation_da_ghi`); khung **Log** (có `key` để không tự đóng khi khung làm mới): mặc định chỉ dòng mốc và dòng lỗi (`ban_do.log_gon`), công tắc *Log đầy đủ*, nút *⬇ Tải file log* (toàn bộ log trong bộ nhớ của `JobRunner`, kể cả lúc đang chạy).
- Đọc xong: câu kết quả `ban_do.tom_tat_ket_qua(ban_do.ket_qua_doc(log))` (*Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo · đã lưu lên kho · 5 phút 38 giây*; xanh / vàng khi có lỗi, xung đột, hủy / đỏ khi không có tờ nào), danh sách lỗi theo file / tờ kèm cách xử lý (`GOI_Y_LOI` theo câu lỗi), bảng *Chi tiết N tờ* khi đọc nhiều tờ, khung Log như trên.
- Đọc xong lúc đang ở trang khác (`app._bao_doc_xong`): thông báo nổi một lần và khối nhắc ở thanh bên kèm link sang trang Bản đồ, tới khi trang Bản đồ hiện kết quả (`doc_xong_da_xem` = `runner.finished_count()`); việc xong quá 30 phút trước thì không nhắc.
- "Đang đọc" (`dang_doc`, khóa Thêm bộ / Bộ chính / Bỏ / tải .dgn / các nút Đọc) = runner đang chạy việc `Đọc bản đồ` (`doc_runner`) **hoặc** lần đọc ngầm `xuat_ban_do_ngam` đang chạy (`xuat_ban_do_ngam.dang_doc_ngam()`: PID trong `data/_he_thong/ban_do/dang_chay.pid` còn là python và ra đời trước lúc ghi file — rà soát T4-201, 29/10/2026). Đọc ngầm thì không có tiến độ / ⏹ Dừng của runner, chỉ `st.warning` "Đang có lần đọc bản đồ ngầm (xuat_ban_do_ngam, pid N)…" kèm lệnh `--trang-thai` / `--dung`; bản đồ vẫn xem được.
- Máy đang mở MicroStation (người dùng, hay lượt đọc khác) thì lượt đọc báo `✗ MicroStation đang mở trên máy này…` cho từng file, không đụng MicroStation đó ([cac-buoc.md](cac-buoc.md) mục 10); xong lượt đọc trang hiện đủ câu đó bằng `st.error` (cách đóng; bản ngầm còn sót thì ⏹ Dừng / `ustation.exe` trong Task Manager — người dùng chốt 29/10/2026), không bắt mở Log.
- Chế độ kho, kho đã dùng ≥ 95 %: tải .dgn báo đỏ "Không tải lên kho được: … KHÔNG đẩy (kho từ 95%)…", không tải, không đọc ([kho-drive.md](kho-drive.md) mục 4.5).

### 6.5 Nhúng tờ đang chọn và tương tác trong trình duyệt

- Bản đồ chỉ nhúng **tờ đang chọn** ở đầu trang (quyết định 24/10/2026: địa bàn có 137 tờ ≈ 38 000 thửa, nhúng cả thì mỗi lần Streamlit chạy lại — bấm thửa, lưu — mất nhiều giây và bản đồ biến mất; một tờ vài trăm thửa thì gần tức thì; đổi tờ là một lần chạy lại, khóa component theo tờ).
- Tương tác còn lại chạy trong trình duyệt bằng JS (lớp `BanDoTuongTac`, một `MacroElement` của branca) nên đổi nền/màu không tải lại trang.
- Khung bản đồ (`st_folium`) cao 560 px: ở 1366×768 khung bắt đầu khoảng y=202, 720 px (trước 29/10/2026) để đáy — thước tỉ lệ, nút "?" — khuất dưới nếp gấp (rà soát T6-109); xem lớn hơn dùng toàn màn hình (F). Key của khung gồm địa bàn + bộ chính + bộ phụ + tờ.
- Chữ dữ liệu ghép vào HTML được escape (29/10/2026, rà soát T9-101 / T6-304): trong JS hàm `esc()` cho chủ thửa (cả *Chủ sử dụng xác minh* người dùng gõ), TDP, số thửa, tên / màu bộ ở tooltip, nhãn trên thửa (`divIcon`), bảng lớp, gạt so sánh, bảng cài đặt; phía Python `html.escape` cho mọi giá trị dữ liệu và tên / màu bộ trong `st.markdown(unsafe_allow_html=True)` của thẻ thửa. Trước đó `Lê Văn Giả <chua ro>` hiện mất phần trong ngoặc nhọn, tên bộ có `<img onerror>` chạy được trong iframe.
- Các nút trên bản đồ:
  - góc trên-phải: ô tìm số thửa tròn kiểu kính mờ đứng riêng, rộng 270 px vừa chữ đệm *Số thửa hoặc tờ_thửa (145_74)* (29/10/2026, rà soát T6-205: ô 200 px cắt chữ đệm ở `(14`) + kính lúp bên trong; gõ số thửa hoặc `tờ_thửa` như `145_74` rồi Enter — khác tờ thì gửi `doi_to` về trang để mở tờ đó; viền đỏ + phóng tới) và nút tròn cài đặt riêng bật/tắt bảng nâng cao (mặc định ẩn) gồm màu trạng thái, chú giải, nhãn;
  - nút lớp bản đồ góc trên-trái (dưới nút zoom) kiểu Google Maps mở hộp chọn nền kèm ảnh mẫu (tile mức 15 đúng khu vực);
  - nút "?" góc dưới-phải mở bảng hướng dẫn hai cột (nút | phím tắt; một cột thì cao quá khung bản đồ, mất phần đầu; cao quá thì cuộn trong bảng);
  - nút biểu tượng SVG dưới nút zoom: toàn màn hình giả — iframe bản đồ phủ cửa sổ 70 % và cột phải ghim 30 % (không dùng Fullscreen API vì đổi tờ vẽ lại iframe là mất; trạng thái `CAI.full`/`CAI.cot` trong localStorage), phím P hoặc nút *Bảng thửa* ẩn/hiện cột phải, về trọn tờ, về thửa vừa bấm (bấm chỗ trống thì thửa gần nhất);
  - góc bản đồ chỉ thước mét, không ghi nguồn (người dùng chốt).
- Phím tắt: Space về tờ, T về thửa, F toàn màn hình, P bảng thửa, / tìm, B nền, M màu, N số thửa, H tên chủ, U chỉ thửa chưa cập nhật, S cài đặt, Esc đóng. Chỉ khi không gõ trong ô nhập — iframe nghe thêm keydown của trang cha ở pha capture (`window.parent.__gtddPhimBanDo`, vẽ lại iframe thì thay, iframe bị gỡ thì tự gỡ); ô chọn đang đóng không tính là đang gõ, nên vừa chọn tờ ở ô chọn rồi bấm F vẫn chạy, không cần bấm vào bản đồ trước. Space khi tiêu điểm ở phần tử bật bằng Space (ô đánh dấu, radio, nút, tiêu đề expander `<summary>`, `role` button / checkbox / radio / switch / tab / menuitem / option — `spaceCuaPhanTu`) thì để tới phần tử đó, không về trọn tờ (29/10/2026, rà soát T9-105: trước đó bộ nghe pha capture chặn Space, "Ẩn đã quy chủ" không bật được bằng bàn phím); chữ cái vẫn là phím tắt.
- Nền: vệ tinh/đường phố Google qua địa chỉ tile không chính thức — trái điều khoản Google, có thể bị chặn, người dùng chọn 23/10/2026 chỉ dùng nội bộ; Esri; OpenStreetMap; trắng. Nền cần internet, thửa vẫn vẽ khi offline.
- Màu trạng thái (tô trong / viền / tắt) với chú giải đếm theo tờ, bấm từng chip để ẩn/hiện trạng thái đó; bật tắt nhãn số thửa và tên chủ.
- Lựa chọn và khung nhìn lưu `localStorage` của iframe nên khi Streamlit vẽ lại bản đồ (mỗi lần bấm thửa) vẫn giữ nguyên.
- streamlit-folium gắn sự kiện bấm vào lớp có mặt lúc khởi tạo nên lớp thửa tạo bằng JS vẫn báo `last_active_drawing` về trang.

### 6.6 Nguồn dữ liệu là Bước 1

- **Nguồn dữ liệu là Bước 1, không cần Bước 2/3** (quyết định 24/10/2026: Bước 2, 3 về sau là tùy chọn).
- Phiên lấy theo **Tổ dân phố** ở thanh bên — `paths.list_tdp` gom phiên theo TDP (không phân biệt hoa/thường), phiên Bước 1 chạy gần nhất (mtime `PHAN_LOAI_DAT.xlsx`, không phải mtime thư mục phiên vì lưu rà soát/Bước 4-5 cũng đổi nó); `ban_do.nap_gd1_theo_tdp` gộp mọi TDP.
- `nap_gd1` đọc các sheet thửa của `PHAN_LOAI_DAT.xlsx` (header hai dòng) và gắn lý do từ sheet *Cần rà soát*; chuỗi về NFC (`T.chuan_so`). `nap_gd1_theo_tdp` và nhãn `TDP … · phiên …` so TDP đang chọn bằng `config.chuan_tdp`.
- Thửa tô màu theo sheet nguồn ghép bằng `Mã tờ-thửa` (Đã xác minh / Có chủ / Chưa có chủ / Đất UBND / Cần rà soát / Khác / Không có trong Bước 1).

### 6.7 Cập nhật từ thực địa ngay trên bản đồ

- Bố cục hai cột, bản đồ trái.
- Cột phải có khối **Cần quy chủ** (ô Tờ → ô Thửa, chỉ thửa trong phạm vi TDP, chỉ mở được thửa có trên bản vẽ; giá trị cũ của trình duyệt không còn trong danh sách thì bỏ qua; ô Tờ theo *Tờ bản đồ* mỗi khi tờ đang xem đổi — tự chọn tờ khác ở đây thì giữ tới lần đổi sau, rà soát T6-303) và thẻ thửa khi bấm thửa (thông tin Bước 1, thông tin DGN, ô cập nhật: chủ sử dụng xác minh, xác minh chủ, tình trạng cấp GCN, số điện thoại, ghi chú).
- Ô cập nhật **tự lưu khi đổi giá trị** (rời ô nhập / chọn xong), không có nút Lưu (người dùng chốt 24/10/2026):
  - key widget gồm địa bàn + TDP + thửa + số lần lưu của chính phiên (`session_state['cn_nap']`) và so sánh sau khi chuẩn hóa như lúc ghi — đổi địa bàn/TDP hay lưu xong là ô tạo lại từ giá trị gốc, không tự ghi dữ liệu cũ, không lặp lưu;
  - key **không** theo mtime file / phiên bản Drive (29/10/2026; trước đó tab hay máy khác lưu bất kỳ thửa nào thì lần đổi ô kế tiếp ở đây bị bỏ, không ghi, không báo): giá trị lúc vẽ thẻ nhớ ở `session_state['cn_goc']` — ô đã đổi so với giá trị đó; khi lưu chỉ ô đã đổi lấy giá trị trên thẻ, ô khác lấy giá trị mới nhất trong bảng (ô người khác vừa lưu không bị ghi trả về cũ); trên kho giá trị kỳ vọng của ô đã đổi là giá trị lúc vẽ thẻ (người khác sửa đúng ô đó → báo trùng, không đè);
  - chế độ kho: lưu đủ (không ô nào xung đột) thì bản ghi vừa lưu nằm trong `session_state['cn_vua_luu']` (khóa = ID + phiên bản bảng lúc nạp) và đè lên bảng đã nạp — không xóa `_tep_cap_nhat` / `_nap_cap_nhat_kho`, lượt vẽ lại không đọc lại cả bảng (rà soát T7-201, 29/10/2026: trước đó mỗi ô 3 đọc + 2 ghi Sheets, nay 2 đọc + 2 ghi — phần còn lại là `upsert_theo_khoa`); hết 20 s nhớ `_tep_cap_nhat` mà phiên bản bảng đổi (người khác lưu) thì đọc lại cả bảng như cũ. Bảng vừa tạo hoặc có ô không ghi được thì vẫn đọc lại ngay;
  - giá trị sai danh mục hoặc "Đã xác minh" mà trống chủ thì báo đỏ và chưa ghi;
  - dropdown dùng danh mục của `2_gcn_tracker.py` để sau này khớp sổ;
  - giá trị gốc đọc từ `CAP_NHAT_THUA.xlsx` đã NFC (`nap_cap_nhat`), và giá trị khởi tạo ô cũng chính là giá trị gốc đã chuẩn hóa ấy — ô so với giá trị khởi tạo nên mở thẻ không tự lưu; giá trị dropdown ngoài danh mục (sửa tay trong Excel) → ô trống + cảnh báo thay vì `ValueError` vỡ trang, cũng không tự lưu.
- Ghi vào `data/<địa bàn>/ban_do/CAP_NHAT_THUA.xlsx` (file riêng theo địa bàn, khóa Mã tờ-thửa, ghi lại cả file nhỏ, sao lưu `ban_do/sao_luu/CAP_NHAT_THUA_<ngày>_<giờ>_<micro giây>.xlsx` — hai lần tự lưu trong một giây không đè bản sao lưu của nhau (T1-309), không bị Bước 1 chạy lại ghi đè; Bước 2 có thể đọc thêm về sau). `ban_do.luu_cap_nhat` nạp–thêm thửa–ghi trong một `threading.Lock` của tiến trình, qua file tạm riêng mỗi lần (`CAP_NHAT_THUA.<ngẫu nhiên>.tmp`) rồi `os.replace`: hai tab tự lưu hai thửa cùng lúc đều còn (29/10/2026; trước đó mất thửa của tab ghi trước, tab sau traceback `FileNotFoundError`). Lỗi ghi khác `PermissionError` → "Không ghi được bảng cập nhật: … — giá trị vẫn còn trong ô, sửa lại ô để lưu lại." Hai tab sửa CÙNG một ô của một thửa thì lần lưu sau đè (chế độ máy không so giá trị lúc nạp như chế độ kho); ô khác của thửa mà tab kia đã lưu trước đó thì giữ. File phải có sheet `CAP NHAT`: bị đổi tên / xóa trong Excel thì `nap_cap_nhat` ném `ValueError` nêu file + cách sửa, trang dừng ở `st.error` "Không đọc được bảng cập nhật …" như lỗi kho (29/10/2026, rà soát T2-205; trước đó traceback `KeyError`).
- Thửa đã cập nhật viền nét đứt; "Xác minh chủ = Đã xác minh" phủ trạng thái.
- Thẻ giữ nguyên thửa sau khi lưu (trang vẽ lại) nhờ `session_state`.
- Đổi địa bàn (thanh bên hay tab khác) thì bỏ tờ / thửa đang mở, thửa tô đỏ (`tim_thua`), chọn ở Cần quy chủ và cảnh báo lưu `cn_xung_dot_*` của địa bàn cũ (`session_state['ban_do_cua']` nhớ địa bàn của lượt trước) — mỗi địa bàn đánh số tờ từ 1 nên cùng mã tờ-thửa ở địa bàn mới là thửa khác (29/10/2026, rà soát T5-102; trước đó thẻ tự mở thửa cùng mã ở địa bàn mới).
- Bảng cài đặt có ô *Chỉ thửa chưa cập nhật* (phím U).

### 6.8 Phần dưới của tờ đang chọn

- Thông tin xuất; tải KML (Google Earth).
- Bảng đối chiếu bản đồ ↔ Bước 1 (trên bản đồ mà không có trong Bước 1, trong Bước 1 mà không thấy trên bản đồ, lệch loại đất/diện tích; cột Đã cập nhật) tải được Excel.
- Ba nút tải (**⬇ Tải KML tờ này (…)**, **⬇ Tải bảng đối chiếu Bước 1 (Excel)**, **⬇ Tải bảng so sánh hai bộ (Excel)** — nhãn ⬇ như các trang khác từ rà soát RV-3 của C4) nhận hàm (`data=lambda …`, Streamlit ≥ 1.52 gọi khi bấm): KML / workbook chỉ dựng lúc bấm tải, không ở mọi lượt chạy lại (bấm thửa, tự lưu ô, đổi tờ) như trước 29/10/2026 (rà soát T9-102); bảng đối chiếu / so sánh vẫn tính mỗi lượt vì các tab trong khối cần.
- Khối tải/xuất DGN chuyển xuống cuối trang (lên đầu khi chưa có tờ).
- Vẽ bằng folium + streamlit-folium (pydeck không có nền vệ tinh miễn phí).

## 7. Trang Báo cáo ngày

- Trang **Báo cáo ngày** (`ui/views/7_bao_cao_ngay.py`; logic là `scripts/bao_cao_ngay.py` nạp qua `paths.load_script`): điền số liệu hôm nay của từng TDP vào file mẫu BÁO CÁO HẰNG NGÀY của phường — script và cách tính xem [cac-buoc.md](cac-buoc.md) mục 9 Báo cáo ngày cho phường.
- Chưa có file → ô tải mẫu `.xlsx` lên (máy: ghi `bao_cao_ngay/`; kho: `kho_ui.tai_len_bao_cao_ngay`, thay nội dung giữ ID; kho ≥ 95 % → `st.error` câu chặn, không tải); dùng xong thì bỏ file khỏi bộ nhớ Streamlit (`kho_ui.bo_file_tai_len`).
- Lượt lịch và nút **▶ Cập nhật hôm nay** chạy trùng lúc (chế độ máy không có khóa) không còn làm bên sau báo mã 1: script ghi qua tên tạm theo tiến trình ([cac-buoc.md](cac-buoc.md) mục 9).
- Có file → dòng mô tả, **⬇ Tải file báo cáo** (kho: `doc_noi_dung` nhớ theo phiên bản), **Mở trên Drive** / **Mở bản xem (Sheet)** (T6-104), nút **▶ Cập nhật hôm nay** chạy `bao_cao_ngay.py --dia-ban` qua `JobRunner` (nhãn `Báo cáo ngày`; chế độ kho script tự đọc / ghi kho, không qua bộ chạy) với khung theo dõi 3 s + **⏹ Dừng** → **Xác nhận dừng** (T6-102). Chế độ kho, lỗi kho lúc mở trang → "Không đọc được kho Drive: … — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên." (T2-310).
- Khối *Lần cập nhật gần nhất* đọc `bao_cao_ngay.json` (dòng, số tăng, lũy kế, TDP chưa có Bước 1, cảnh báo); giờ và ngày hiện `dd/mm/yyyy HH:MM` / `dd/mm/yyyy` như dòng "sửa …" của file báo cáo ngay trên (`tien_trinh.gio_may`; chế độ kho giờ sửa của Drive là UTC → đổi sang giờ máy) — 29/10/2026, rà soát T6-201 / T6-105; trước đó cùng một mốc giờ hai kiểu ngày trên một trang, chế độ kho lệch 7 giờ. Chưa có file → "Chưa cập nhật lần nào — bấm ▶ Cập nhật hôm nay"; file có mà cụt / hỏng hay kho lỗi lúc đọc → `st.warning` "Không đọc được bao_cao_ngay.json (file cụt / hỏng hoặc lỗi kho: …) — … bấm ▶ Cập nhật hôm nay để ghi lại" (29/10/2026, rà soát T2-207; trước đó báo nhầm "Chưa cập nhật lần nào"). Khối *Số liệu hiện tại* báo "Không tính được: …" khi `CAP_NHAT_THUA.xlsx` thiếu sheet `CAP NHAT`.
- Khối gập *Số liệu hiện tại* tính thử bằng `so_lieu_hien_tai` (`st.cache_data` 10 phút, khóa theo `finished_count`, nút **↻ Tính lại** có help — tính lại từ Bước 1 và bảng cập nhật thửa, không ghi file).
- `tien_trinh.SCRIPT_BUOC['bao_cao_ngay'] = None` nên trang Chạy bước gọi việc này là "log ở trang Báo cáo ngày".
- Test: `tests/test_ui_pages.py::test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat`, `tests/test_giao_dien_kho.py::test_trang_bao_cao_ngay_che_do_kho_tai_mau_va_so_lieu`.

## 8. Trang Hỏi đáp

- Hướng dẫn cho người vận hành: [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) — mục 8 **Hỏi đáp** (mỗi bước cần gì / ra gì, logic xử lý, chế độ kho, lỗi hay gặp) là trang **Hỏi đáp** của giao diện.
- `ui/core/huong_dan.py`: `HOI_DAP` theo nhóm, ô tìm không dấu; Markdown mục 8 dựng từ cùng danh sách, test `test_huong_dan_moi_muc_co_dung_mot_tieu_de` giữ khớp từng chữ.
- Trang nằm dưới mục **Tài liệu** của thanh bên (file `views/6_huong_dan.py` giữ tên — url `huong_dan` được các trang liên kết, xem [mục 1](#1-khởi-động-cấu-hình-và-điều-hướng)).
- Ô *Tìm câu hỏi* (`tim_hoi_dap` — bỏ dấu, chữ thường, mọi từ gõ phải có trong câu hỏi hoặc trả lời).
- Câu hỏi theo nhóm, mỗi câu một `st.expander` (đang tìm thì mở sẵn).
- Bên dưới: expander *Hướng dẫn chi tiết* nghiệp vụ Scan OCR và rà soát với ô **Mục** là `st.selectbox` (mục đầu *Toàn bộ hướng dẫn*, rồi các mục của `huong_dan.MUC` trừ Hỏi đáp; nội dung cắt theo `## <tiêu đề>`). Trước là `segmented_control` + nút tải .md: chín mục tên dài bị cắt ở mép phải và không chọn lại được, bỏ ngày 28/10/2026.

## 9. Chế độ kho trên giao diện

Chế độ kho (`KHO_BACKEND=drive`):

- thêm khối **☁ Kho Drive** ở thanh bên;
- ô chọn và "Sẵn sàng?" đọc từ kho;
- tải file lên kho (tên file từ trình duyệt về NFC — `kho_ui._ten_tep` — để không thành bản trùng với file cùng tên trên kho; mã phiên tra trong danh sách kho bằng khóa NFC `_khoa_phien`);
- chế độ nhiều máy của Bước 4 và bảng điều phối;
- trang **Quản trị kho** cho máy quản trị ([9.1](#91-trang-quản-trị-kho));
- kết nối kho theo Gmail đang đăng nhập: thanh bên (`kho_ui.ket_noi`) và kết nối riêng của trang Sổ theo dõi, Rà soát OCR, Bản đồ (`st.cache_resource`) cùng nhớ theo `kho_ui.moc_dang_nhap()` = mtime file token `nguoi` (29/10/2026) — đăng xuất, đổi Gmail hay đăng nhập lại sau khi token hết hạn thì lượt kế tiếp các trang mở kết nối mới, không còn đọc / ghi bằng Gmail trước tới 30 phút. Danh sách phiên của trang Rà soát (nhớ 60 s) cũng khóa theo mốc này. Kết nối của ba trang khóa thêm theo `id(kho.kho.Kho)` đang nạp: sửa code + F5 là kết nối mới bằng lớp vừa nạp (rà soát T2-202);
- khối **☁ Kho Drive** ở thanh bên (`kho_ui.ve_thanh_ben`) vẽ trước `nav.run()` nên không được ném lỗi ra ngoài (29/10/2026): bản ghi `_he_thong/dung_luong.json` lạ dạng (máy quản trị chạy bản mã khác, sửa tay, JSON cụt) → `st.warning` "Bản ghi dung lượng kho … không đọc được … — báo quản trị ghi lại" (`tom_tat()['kho_hong']`, rà soát T7-102; trước đó mọi trang của mọi máy thành viên chỉ còn traceback); **Giải phóng khóa của máy này** gặp lỗi kho → "Không giải phóng được khóa: … — kiểm mạng rồi bấm lại…" (T2-103 / T2-304); **⬆ Đẩy tiếp lên kho** bị runner từ chối (tab khác vừa chạy việc) → câu "Đang chạy: …" ở lại, chỉ `st.rerun()` khi bắt đầu được (T7-103); đăng nhập không xong → câu của dòng `✗ …` cuối mà `kho_dang_nhap.py` in (bấm Hủy trên trang Google, thiếu quyền, mất mạng…), không có dòng ✗ (lỗi lúc khởi động script) thì "lỗi chương trình — … gửi phần Chi tiết" kèm expander *Chi tiết* chứa toàn bộ output, không in dòng traceback tiếng Anh (T2-105 / T2-311).

Chi tiết ở [kho-drive.md](kho-drive.md) mục 8 (Giai đoạn 5 — giao diện chế độ kho; mục 7 Giai đoạn 4 nhiều máy). Phần chế độ kho của từng trang nằm trong mục của trang đó: ô Địa bàn ([2.3](#23-ô-địa-bàn-và-hộp-thoại-thêm-địa-bàn)), Rà soát OCR ([4](#4-trang-rà-soát-ocr)), Sổ theo dõi ([5](#5-trang-sổ-theo-dõi)), Bản đồ ([6.1](#61-chế-độ-kho)), Báo cáo ngày ([7](#7-trang-báo-cáo-ngày)).

### 9.1 Trang Quản trị kho

Trang **Quản trị kho** (`ui/views/8_quan_tri_kho.py`; mục **Quản trị** của thanh bên, `app.py` chỉ thêm khi `paths.tren_kho()`): những việc trước đây chỉ làm bằng dòng lệnh với token kho (`kho_chia_se.py`, `kho_nhan_so_huu.py --cai-lich`, `bao_cao_ngay.py --cai-lich --vai kho`). Chỉ máy quản trị dùng được — `kho_ui.la_quan_tri` (Gmail đang đăng nhập là tài khoản kho, hoặc máy có token kho); máy khác mở ra chỉ thấy `st.info` nhắc; chế độ máy mở thẳng file trang cũng chỉ thấy một dòng nhắc. Mọi lời gọi kho bằng `Kho` của tài khoản kho (`kho_ui.ket_noi_quan_tri`: Gmail đăng nhập là tài khoản kho thì dùng luôn kết nối đó, không thì `kho.mo_kho('kho')` nhớ 60 s — `lam_moi()` bỏ). Phần kho của trang mô tả ở [kho-drive.md](kho-drive.md) mục 8.9; dưới đây là bố cục.

- **Đầu trang:** dòng tài khoản kho + nút **↻ Đọc lại** (`kho_ui.lam_moi`); khối việc của trang đang chạy / vừa xong trong `JobRunner` (nhãn riêng `quan_tri_kho.NHAN`: *Việc nền kho — chạy ngay / cài lịch / gỡ lịch*, *Báo cáo ngày — cài lịch / gỡ lịch*): đang chạy → `st.fragment` 2 s với `st.warning` "Đang chạy: …" (cùng kiểu hộp với thanh bên), log và **⏹ Dừng** → **Xác nhận dừng** (29/10/2026, rà soát T6-102 / T2-310); xong → kết quả + expander *Log lệnh vừa chạy*, rồi `kho_ui.lam_moi()` một lần (session_state `qt_da_lam_moi` = `finished_count`); việc khác đang chạy → một dòng nhắc, các nút ghi khóa. Thông báo kết quả thao tác giữ trong `st.session_state['qt_thong_bao']` qua `st.rerun()`.
- **Xác nhận:** mọi thao tác ghi là `st.popover(<nhãn>)` chứa câu nói rõ sắp làm gì (và cảnh báo vàng nếu có) + nút **Xác nhận** `type='primary'` — không dùng `st.dialog` (AppTest phải bấm lại nút mở mỗi lượt; popover thì `at.button(key=…)` bấm thẳng được).
- **Tab Địa bàn & thành viên:** đầu tab là khối **yêu cầu địa bàn mới** (`tt['yeu_cau_dia_ban']` = `kho_ui.yeu_cau_dia_ban_cho_quan_tri`: `yeu_cau.dang_cho(kq, 'dia_ban')` kèm người gửi xác thực bằng `nguoi_gui_that`), mỗi yêu cầu một dòng với popover **Tạo và chia sẻ** (`kho_ui.lam_yeu_cau_dia_ban` → `tao_dia_ban` cho người gửi rồi `yeu_cau.ket_thuc(…, 'xong')`; không hiện khi không xác thực được người gửi) và **Từ chối** (`tu_choi_yeu_cau_dia_ban`), khóa nút `qt_yc_tao_<id>` / `qt_yc_tu_choi_<id>`; rồi `st.dataframe` mọi địa bàn trên kho (cột Drive là `LinkColumn`), ô chọn địa bàn (mặc định địa bàn đang làm), bảng ai có quyền gì (`chia_se.TEN_VAI`: chủ sở hữu / sửa / nhận xét / xem, cột chờ nhận sở hữu); cột trái ô Gmail + popover **Thêm người** (khóa khi ô trống), cột phải ô chọn người (không gồm chủ sở hữu) + popover **Bỏ quyền** với cảnh báo chạy việc nền trước và ô tích *Bỏ cả quyền ở thư mục chung*. Tạo địa bàn: hộp Thêm địa bàn ([2.3](#23-ô-địa-bàn-và-hộp-thoại-thêm-địa-bàn)) hoặc từ yêu cầu ở đầu tab.
- **Tab Việc nền:** dòng mô tả lịch (`quan_tri_kho.mo_ta_lich` từ `doc_lich`), khối lượt chạy gần nhất (`lan_chay_cuoi`: `st.success` / `st.error` + expander log), dòng bản ghi dung lượng và mốc siết khóa, ba popover **▶ Chạy ngay** / **Cài lịch** / **Gỡ lịch** (Gỡ khóa khi chưa có lịch), thanh dung lượng kho (`kho_ui.thanh_dung_luong`) + câu `danh_gia_kho`, bảng file chưa thuộc kho theo Gmail và expander *Từng file*.
- **Giờ:** mọi mốc giờ của Drive / khóa / bản ghi dung lượng (UTC) hiện theo giờ máy `dd/mm/yyyy HH:MM` qua `tien_trinh.gio_may` — cột *Tạo lúc* của file chờ về kho, cột *Hết hạn* của bảng khóa, dòng "Dung lượng kho ghi lần cuối …", giờ gửi yêu cầu địa bàn (29/10/2026, rà soát T6-105; trước đó cắt chuỗi ISO UTC, bảng khóa ghi "(UTC)").
- **Tab Khóa:** bảng mọi khóa (tên, máy, Gmail, hết hạn theo giờ máy, còn hạn / hết hạn) + popover **Dọn khóa hết hạn** (khóa khi không có khóa hết hạn).
- **Tab Lịch báo cáo ngày:** dòng mô tả lịch `GTDD bao cao ngay` + popover **Cài lịch** / **Gỡ lịch**.
- **Tab Chế độ kho:** `kho.che_do()` và nguồn (`kho.nguon_che_do()`: biến môi trường / `cau_hinh.json` / mặc định), khối lệnh `setx KHO_BACKEND drive|local`; app không tự đổi.
- Phần thuần Python ở `ui/core/quan_tri_kho.py`; test `tests/test_quan_tri_kho.py` (xem [kho-drive.md](kho-drive.md) mục 8.9).

## 10. Nạp lại code, kiểm thử lớp core và khóa API

- `ui/core/nap_lai.py`: đầu mỗi lượt chạy so mtime module cục bộ (ui/ kể cả `ui/trang/`, scripts/), đổi thì gỡ khỏi `sys.modules` → sửa code chỉ cần F5. Không gỡ (`BO_QUA`): chính nó, `core.runner` (giữ tiến trình con; `_reap` kiểm-gán dưới khóa nên một việc chỉ tăng `finished_count` một lần), `kho.loi` (lớp lỗi kho dùng chung giữa các tab đang chạy lượt). `app.py` chỉ xóa `st.cache_data` khi code đổi; đối tượng giữ trong `st.cache_resource` mà mang lớp của module cục bộ (kết nối kho của Sổ theo dõi, Rà soát OCR, Bản đồ) phải khóa theo `id(<lớp>)` đang nạp để F5 tạo lại bằng lớp mới.
- Lớp `ui/core/` thuần Python, test bằng pytest (`tests/test_ui_core.py`, `test_ra_soat_core.py`, `test_image_viewer.py`, `test_review_update.py`, `test_tracker_io.py`); trang Streamlit khói thử bằng `AppTest` (`tests/test_ui_pages.py`).
- Khóa API: không nhập trên giao diện; `config.load_local_secrets()` nạp `.secrets/khoa_api.env` khi khởi động, tiến trình con kế thừa `os.environ`, khóa không bao giờ vào tham số hay log.
- Quy ước sửa giao diện (logic trong core, thêm bước mới, bẫy key Streamlit): [bao-tri.md](bao-tri.md).
