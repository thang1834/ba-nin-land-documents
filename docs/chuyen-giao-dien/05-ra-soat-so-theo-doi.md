# Rà soát OCR — đặc tả chuyển đổi (commit 958c9c2)

> Phạm vi: `ui/views/3_ra_soat_ocr.py` và mọi thứ trang gọi. Số dòng dẫn theo commit 958c9c2 (nhánh `claude/doi-ten-goi-y-theo-may`, đọc 10/11/2026). Ví dụ trong tài liệu này là giá trị giả (`AB 123456`, `NGUYỄN VĂN A`).
> Quy ước: "máy" = chế độ `local` (file trong `data/`), "kho" = `KHO_BACKEND=drive` (Google Drive + Sheets). ID dòng có ba dạng: `<Mã>#<n>` (n ≥ 1, máy đọc), `<Mã>#0` (dòng chờ của hồ sơ lỗi khi OCR), `<Mã>#tay<n>` (người kiểm thêm).

## 1. Mục đích trang và ai dùng

Người kiểm (cán bộ nhập liệu) đối chiếu từng dòng người × thửa của bảng rà soát (`ra_soat.xlsx` / Google Sheet) với ảnh trang GCN / giấy tờ, sửa ô sai, đặt *Đã kiểm* hoặc *Loại bỏ* rồi lưu; đây là bước bắt buộc giữa Bước 4 (OCR) và Bước 5 (xuất báo cáo). Trang còn cho thêm dòng chép, xóa dòng thừa và (chế độ máy) tự hẹn ghi sổ theo dõi ở nền sau mỗi lần lưu. Là trang dùng nhiều giờ liên tục nhất của bộ công cụ — tốc độ đổi dòng, phím tắt và việc không mất ô đang gõ là yêu cầu hàng đầu. Bản đóng gói `--chi-ra-soat` chỉ có đúng trang này.

## 2. File nguồn

| File | Số dòng | Vai trò | Dùng lại / viết lại |
|---|---|---|---|
| `ui/views/3_ra_soat_ocr.py` | 593 | Trang: chọn phiên / bảng / hồ sơ / dòng, bộ lọc, khung ảnh, form, lưu, xóa, thêm dòng chép | **Viết lại toàn bộ** (dính Streamlit). Logic nghiệp vụ còn nằm trong file phải tách ra tầng dịch vụ — xem danh sách dưới bảng |
| `ui/core/ra_soat.py` | 681 | Logic thuần Python của trang (điều hướng theo ID, nhãn, so thay đổi, bố cục form, danh sách ô chọn, vị trí ô trên ảnh, phần kho) | **Dùng lại** gần hết. Bỏ: `BO_CUC_JS` (:422), `TIEU_DIEM_JS` (:447), `widget_key` (:579), `thanh_trang_thai` (:206 — trả HTML; giữ phép đếm, bỏ HTML), `HUONG_DAN_NGAN` (:19 — markdown, chuyển thành nội dung popover phía Vue) |
| `ui/core/image_viewer.py` | 238 | `danh_sach_trang` (:31), `nhan_loai` (:44) thuần Python; phần còn lại là HTML + CSS + JS tự chứa của khung ảnh nhúng iframe (`render` :56, `CSS` :77, `BODY` :105, `VUA_JS` :124, `JS` :146) | Dùng lại `tach_file`, `danh_sach_trang`, `nhan_loai`, hằng `SIDE = 1600` (:23). JS khung ảnh (~90 dòng) **chuyển thành thành phần Vue** — thuật toán giữ nguyên |
| `ui/core/images.py` | 201 | Dựng JPEG từ PDF (pypdfium2), đọc JSON hồ sơ (góc xoay, văn bản, trang đã đọc ô, hộp ô), tải trước, tính tọa độ nền | **Dùng lại nguyên** (không import streamlit) |
| `ui/core/so_nen.py` | 180 | Bộ hẹn ghi sổ theo dõi nền (gom nhịp 60 s, tiến trình con Bước 5 `--chi-cap-nhat-so`) | **Dùng lại nguyên**; là trạng thái tiến trình máy chủ (một bản) |
| `ui/core/kho_ui.py` | 1131 | Trang chỉ gọi `moc_dang_nhap` (:246); gián tiếp `ds_phien` (:484), `ds_ra_soat` (:498) qua `paths` — **không dùng** ở trang này khi kho (trang tự liệt kê bằng `ra_soat.phien_kho`) | Dùng lại (thuần Python, không streamlit ở các hàm này) |
| `ui/core/paths.py` | 341 | `list_batches` (:175), `list_ra_soat` (:180), `thu_muc_dot` (:58), `config` | Dùng lại |
| `ui/core/runner.py` | 153 | `get_runner().is_running()` / `.status()['argv']` — rào "đang có việc chạy" | Dùng lại (singleton tiến trình) |
| `ui/core/thong_bao.py` | 104 | `cau_loi(e)` — câu lỗi tiếng Việt không lộ code | Dùng lại ở lớp lỗi API |
| `ui/trang/nhung.py` | 14 | Nhúng HTML vào iframe (`st.iframe` / `components.html`) | **Bỏ** |
| `scripts/ocr/review.py` | 994 | Đọc / ghi bảng: `read_review` (:325), `update_review` (:380), `xoa_dong_review` (:487), `doc_ra_soat_sheets` (:829), `sua_ra_soat_sheets` (:851), `xoa_dong_ra_soat_sheets` (:898), hằng cột (:28–51), `muc_canh_bao` (:170), `BangDaDoi` (:376) | Lõi, giữ nguyên |
| `scripts/ocr/toa_do.py` | 537 | Tính hộp ô (RapidOCR); trang chỉ dùng `co_rapidocr` (:60), `tinh_json` (:365) qua `images.tinh_toa_do_nen` | Lõi, giữ nguyên |
| `scripts/ocr/don_dkdd.py` | 442 | `la_dong_ddk` (:64), `c_tu_to_thua` (:75) | Lõi |
| `scripts/da_lam.py` | 299 | `hay_none` (:283) — danh sách hồ sơ đã làm (Biểu 1) | Lõi |
| `scripts/5_export_ocr_report.py` | 880 | `--chi-cap-nhat-so`, `chi_cap_nhat_so` (:436), tóm tắt `cap_nhat_so.json` (:425) | Lõi |
| `scripts/kho/bang.py` | 584 | Lớp bảng Google Sheets: `upsert_theo_khoa` (:157), `xoa_dong` (:404), `KetQua` (:60) | Lõi |

**Logic nghiệp vụ đang nằm trong file view, phải tách thành hàm dịch vụ phía máy chủ** (không được để rơi khi viết lại):

- `_bang_con_cho` (`3_ra_soat_ocr.py:387`) — kho: kiểm bảng còn đúng chỗ / đúng ID trước khi ghi.
- Khối xử lý nút gửi form (`:516–591`): đổi giá trị ô lịch / ô diện tích, tính C của dòng đơn, tính thay đổi, ba rào (không đổi gì / bảng sửa ngoài / runner đang chạy), dựng dòng chép, ghi hai pha trên kho (ô trước — sạch mới ghi trạng thái), gom xung đột + cảnh báo, hẹn ghi sổ nền, chọn dòng sau khi lưu, câu thông báo.
- Khối xóa dòng (`:401–437`): lý do không xóa, rào runner, chọn dòng kế, bắt lỗi.
- Chọn file ảnh cho dòng + dựng `spec` trang + `vi_tri` (`:336–357`), tải trước hồ sơ kế (`:360–371`), kích tính tọa độ nền (`:349–350`, `:367–368`).
- Bộ lọc (`:268–269`), nhóm dòng theo hồ sơ (`:295–298`), quy tắc "trạng thái ngoài danh mục → Chưa kiểm" (`:498`).
- Điều kiện bật ghi sổ nền `SO_NEN` (`:23`) và điều kiện hẹn (`:566–568`).

## 3. Bố cục và thành phần, từ trên xuống

### 3.0 Trước khi vẽ (dừng sớm)

| Điều kiện | Thông báo nguyên văn | Kiểu |
|---|---|---|
| Kho: lỗi kết nối / liệt kê phiên / đọc bảng | `Không đọc được kho Drive: <câu lỗi> — kiểm mạng rồi bấm ↻ Đọc lại hoặc tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên.` rồi dừng trang (`_dung_vi_loi_kho` :31) | lỗi |
| Không có phiên nào | `Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR.` — kho: `Chưa có phiên Bước 4 nào có bảng rà soát trên kho. …`; bản chỉ Rà soát: ``Chưa có phiên nào ở `<DOT_DIR>` — chép thư mục phiên (`dot/<mã phiên>/` của máy chạy Bước 4) vào đây rồi tải lại trang (F5).`` (:65–69) | cảnh báo |
| Phiên chưa có bảng | `Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" ở trang Chạy bước OCR.` (:163) | cảnh báo |
| Bảng hỏng / thiếu sheet / thiếu cột (`SystemExit` của `read_review`) | câu của `review.read_review` qua `thong_bao.cau_loi` (gợi ý lấy bản sao lưu `log/sao_luu_ra_soat/` hoặc chạy "Chỉ tạo lại bảng rà soát") (:236) — ô Phiên / Bảng đã vẽ nên vẫn đổi bảng được | lỗi |
| Bảng không có dòng | `Bảng rà soát trống — Bước 4 không ghi dòng nào cho phiên này; xem log Bước 4 (trang Chạy bước OCR → khối Log, hoặc file trong data/_he_thong/log_giao_dien/).` (:240) | thông tin |

Đầu trang còn hai thứ "nổi": toast của lượt trước (`ra_soat_flash`, biểu tượng check) và các cảnh báo lớp bảng trên kho (`rs_canh_bao`) hiện tới lần Lưu / ＋ / ↻ sau.

### 3.1 Hàng ô chọn (một hàng, tỉ lệ 2 : 2 : 3 : 4, :153–169, :290–318)

| Thứ tự | Nhãn | Kiểu | Lựa chọn / nhãn mục | Ghi chú |
|---|---|---|---|---|
| 1 | `Phiên` | ô chọn một | mã phiên; phiên chưa có `tong_ket.json` thêm đuôi ` (đang chạy / dở dang)` | Máy: mọi phiên đã có OCR (`paths.list_batches`), thư mục mới sửa trước. Kho: chỉ phiên đã có bảng, mới sửa trước, không có đuôi dở dang. Lựa chọn nhớ theo **mã phiên** (không theo vị trí — danh sách đổi thứ tự khi Bước 4/5 chạm thư mục khác); mã không còn trong danh sách → về mục đầu |
| 2 | `Bảng rà soát` | ô chọn một | tên file (`ra_soat.xlsx`, `ra_soat_moi_<giờ>.xlsx`) / tên bảng trên kho (`ra_soat.ten_bang` :617), mới nhất trước | Đổi phiên → bảng mới nhất của phiên mới |
| 3 | `Hồ sơ` | ô chọn một | `ra_soat.nhan_ho_so` (:197): `[👉 ]<chấm màu> <mã> — N dòng · x/N đã kiểm`; chấm = mức cảnh báo nặng nhất (🔴 🟢 🟡 ⚪), 👉 = hồ sơ đang xem | Chỉ hồ sơ có dòng **khớp bộ lọc**; N, x tính trên các dòng khớp lọc. Đổi hồ sơ → dòng đầu của hồ sơ đó |
| 4 | `Dòng người–thửa trong hồ sơ` | ô chọn một | `ra_soat.nhan_dong` (:192): `<chấm màu> <ID> — <H hoặc "(chưa có tên)"> — <trạng thái>` (ví dụ `🟡 AB 123456#1 — NGUYỄN VĂN A — Chưa kiểm`) | Các dòng khớp lọc của hồ sơ đang chọn |

Mặc định khi mở: phiên đầu danh sách, bảng mới nhất, bộ lọc *Chưa kiểm*, dòng đầu tiên khớp lọc.

### 3.2 Khối "hồ sơ đã làm" (chỉ chế độ máy, :243–256)

`ra_soat.da_lam_cua_phien(rows)` (:661). Khai danh sách đã làm mà không đọc được → một dòng chú thích `⚠ <câu>`. Có hồ sơ trùng → mục gập (biểu tượng task_alt) nhãn `N hồ sơ của phiên đã có trong <tên file> (đã làm) — Bước 5 không xuất, không đánh dấu sổ` + (nếu có) `; M dòng có tờ/thửa trùng dưới mã khác`; bên trong: mỗi mã một gạch đầu dòng `` `<mã>` — dòng a, b, c[ …] của <tên file> `` (tối đa 5 số dòng), rồi đoạn `Tờ/thửa V/W trùng một dòng của danh sách dưới **mã khác** (GCN cấp đổi? quy đổi tờ sai?) — vẫn xuất, chỉ báo:` kèm `` `<ID>`: thửa <tờ_thửa> — `<mã Biểu 1>` (dòng n) ``. Dòng *Loại bỏ* không xét. Chỉ hiển thị — không đổi dữ liệu.

### 3.3 Hàng trạng thái + nút biểu tượng (một hàng ngang, :260–287, :321–323)

Bên trái (chiếm phần còn lại): **thanh trạng thái** `ra_soat.thanh_trang_thai` (:206), tính trên **mọi dòng của bảng** (không theo bộ lọc): thanh tiến độ 140 px (xanh = Đã kiểm, xám = Loại bỏ; tooltip `Đã kiểm a · Loại bỏ b · Chưa kiểm c`), `Đã xong x/n` (xanh đậm khi không còn dòng chưa kiểm), `p %`, `✔ a đã kiểm · ✖ b loại bỏ · ○ c chưa kiểm`; trạng thái ngoài danh mục tính là chưa kiểm. Chế độ máy có sổ: nối cuối `· <câu ghi sổ nền>` (cắt "…" khi hẹp, tooltip đủ câu — các câu ở mục 6).

Bên phải, đúng thứ tự, **nút chỉ có biểu tượng, tên ở tooltip**:

| Biểu tượng | Tooltip nguyên văn | Kiểu | Hành vi |
|---|---|---|---|
| phễu (filter_alt) | `Bộ lọc` | popover | Ba ô: `Trạng thái` (chọn nhiều trong Chưa kiểm / Đã kiểm / Loại bỏ; mặc định `[Chưa kiểm]`; placeholder `Chọn trạng thái`; **để trống = mọi trạng thái**), `Mã hồ sơ` (chọn một: `(tất cả)` + mã hồ sơ xếp A–Z), ô tích `Chỉ dòng thiếu C/D/I/J` (= cột *Phân loại C,D,I,J (OCR)* không bắt đầu bằng "Đủ" — dòng đơn ĐKĐĐ "Đủ C, I, J, T, U" cũng tính là đủ) |
| thùng rác (delete) | `Xóa hẳn dòng người–thửa đang xem khỏi bảng (dòng thừa, trùng)` | popover; **khóa khi không có dòng khớp lọc** | Mục 3.7 |
| mũi tên vòng (refresh) | `Đọc lại bảng từ file sau khi sửa bằng Excel; bỏ các ô đang gõ chưa lưu` (kho: `Đọc lại bảng trên kho; bỏ các ô đang gõ chưa lưu`) | nút | Bỏ nhớ đệm bảng (kho: cả danh sách phiên, ảnh trang, JSON), nạp lại form, xóa cảnh báo lớp bảng |
| hai mũi tên ngang (swap_horiz) | `Đổi bên form ↔ khung ảnh (trình duyệt nhớ)` | nút | Đổi bên ngay phía trình duyệt, không tải lại gì; thứ tự phím Tab vẫn form trước |
| dấu hỏi (help) | `Hướng dẫn và phím tắt` | popover | Nội dung `ra_soat.HUONG_DAN_NGAN` (:19–59) |

Bộ lọc không còn dòng nào khớp → vẫn vẽ thanh trạng thái rồi `Không có dòng khớp bộ lọc.` và dừng (không form, không ảnh).

### 3.4 Chip vấn đề (:327–330)

Cột *Vấn đề tự phát hiện* của dòng (chuỗi nối bằng ` | `) → một hàng chip vàng: đầu hàng nhãn đậm `N vấn đề` (▸ khi thu, ▾ khi mở; tooltip `Bấm để xem hết / thu gọn`), các chip tràn mờ dần ở mép phải; bấm nhãn mở hết (xuống dòng), bấm lại thu. Mở / thu làm đổi chiều cao phần trên → khung ảnh + form phải tính lại chiều cao.

### 3.5 Hai cột: form (trái, mặc định 40 %) | khung ảnh (phải)

- Khe giữa hai cột kéo được (con trỏ ↔, vạch nắm xám, xanh khi kéo): độ rộng cột form 25–70 %, nhớ `localStorage['gtdd_rs_trai']`; nhấp đúp khe → về 40 % và xóa giá trị nhớ. Nút ⇄ đổi bên, nhớ `localStorage['gtdd_rs_doi']` (`'1'` / `'0'`).
- Hai khối cao bằng nhau và **tự cao vừa cửa sổ**: từ đỉnh khung tới đáy vùng nhìn, tối thiểu 420 px (`VUA_JS`, `image_viewer.py:124`); tính lại khi cửa sổ đổi cỡ và khi phần trên đổi cao. Form cuộn riêng.
- Đổi sang dòng khác → form cuộn về ô đầu; lưu tại chỗ (vẫn dòng đó) → giữ chỗ cuộn (:441).

### 3.6 Form dòng (`:441–515`; bố cục `ra_soat.hang_form` :291)

Nhãn mỗi ô dữ liệu = `<chữ cột> · <tên cột>` theo `review.DATA_COLUMNS` (`review.py:37`), thêm ` 🟨` khi ô đang tô vàng (máy đọc không chắc / trống ở cột quan trọng — `_yellow`). Thứ tự hàng là thứ tự phím Tab (đi ngang trong hàng). Ô cùng hàng căn đáy (nhãn dài xuống dòng không làm lệch ô).

**Dòng GCN thường — 30 ô, 12 hàng** (`HANG_NGUOI` :284 + `HANG_DAT` :276):

| Hàng | Tỉ lệ rộng | Ô (nhãn) | Kiểu ô |
|---|---|---|---|
| 1 | 1 : 1 : 1 | `C · Số phát hành GCN` | chữ |
| | | `D · Ngày cấp GCN` | lịch |
| | | `E · Số vào sổ GCN` | chữ |
| 2 | 2 : 1 | `H · Họ và tên` | chữ |
| | | `K · Giới tính` | chọn một ngang `Nam` / `Nữ` |
| 3 | 1 : 1 : 1 | `I · Số định danh / CCCD` | chữ |
| | | `J · Ngày sinh` | lịch |
| | | `AZ · Số CMND trên GCN` | chữ |
| 4 | 2 : 1 : 1 | `L · Địa chỉ thường trú` | chữ |
| | | `M · Pháp nhân trên GCN` | ô chọn gõ được |
| | | `N · Vai trò pháp nhân` | ô chọn gõ được |
| 5 | 2 : 1 | `O · Tên người SD hiện tại` | chữ |
| | | `P · CCCD người SD hiện tại` | chữ |
| 6 | 2 : 1 | `Q · Địa chỉ người SD hiện tại (2 cấp)` | chữ |
| | | `R · Lý do thay đổi` | ô chọn gõ được |
| 7 | 1 : 1 | `T · Số tờ ghi trên GCN`, `U · Số thửa ghi trên GCN` | chữ |
| 8 | 1 : 1 | `V · Số tờ BĐĐC`, `W · Số thửa BĐĐC` | chữ |
| 9 | 2 : 1 | `X · Địa chỉ thửa đất` | ô chọn gõ được (gợi ý) |
| | | `AY · Phân loại thửa đất` | chữ |
| 10 | 100 px : 116 px : giãn hết | `Z · Loại đất 1` | ô chọn mã gõ được |
| | | `AA · Diện tích 1` | chữ (số, dấu chấm) |
| | | `AB · Nguồn gốc 1` | ô chọn gõ được |
| 11 | như hàng 10 | `AE · Loại đất 2`, `AF · Diện tích 2`, `AG · Nguồn gốc 2` | như hàng 10 |
| 12 | như hàng 10 | `AJ · Loại đất 3`, `AK · Diện tích 3`, `AL · Nguồn gốc 3` | như hàng 10 |

Cột `_thoi_han` (*Thời hạn trên GCN*) không có ô trên form nhưng vẫn được chép khi thêm dòng chép.

**Dòng đơn ĐKĐĐ chưa có GCN** (`ra_soat.la_dong_don` :299 → `don_dkdd.la_dong_ddk`: C bắt đầu `CHUACOGIAY_`, hoặc mã hồ sơ dạng `CHUACOGIAY_…` / mã tạm `DDK_CHUA_RO_…`) — 21 ô, 9 hàng (`HANG_NGUOI_DON` :288 + `HANG_DAT`): hàng 1 (1 : 2) `C` (**khóa**, tooltip `Tự tính từ mã xã của địa bàn + T + U khi Lưu (sửa T/U là C đổi theo)`) · `H`; hàng 2 (1 : 1 : 1) `I` · `J` · `K`; hàng 3 `L` (một ô cả hàng); hàng 4 `T` · `U`; hàng 5 `V` · `W`; rồi bốn hàng phần đất như trên. Không có D, E, M, N, O, P, Q, R, AZ.

**Chi tiết từng kiểu ô:**

- *Ô chữ*: giá trị đầu `str(giá trị)`; không placeholder.
- *Ô lịch D / J* (:471–478): định dạng `DD/MM/YYYY`, năm 1800–2100 (`ra_soat.NGAY_MIN/MAX` :103), gõ tay được. Giá trị đầu theo `ra_soat.ngay_cho_lich` (:106): là ngày → hiện ngày; là **năm sinh trơn** (`1965` — GCN chỉ ghi năm) → lịch trống, tooltip `Năm sinh <năm> (GCN chỉ ghi năm) — giữ nguyên khi Lưu, chọn ngày để thay`; là chữ không đọc được thành ngày → lịch trống, tooltip `Giá trị cũ không đọc được thành ngày: "<chữ>" — chọn ngày đúng`.
- *Ô diện tích AA / AF / AK*: ô chữ; giá trị đầu `ra_soat.chuoi_dien_tich` (:134) — dấu chấm thập phân, không nhóm nghìn, bỏ số 0 thừa (`95`, `3.7606`), chữ OCR lạ giữ nguyên.
- *K · Giới tính*: `ra_soat.vi_tri_gioi_tinh` (:404) nhận `nam`, ` NỮ `, `Nu`…; trống hoặc giá trị lạ → **chưa chọn mục nào** và khi Lưu giữ nguyên giá trị cũ.
- *Loại đất Z / AE / AJ*: danh sách `ra_soat.lua_chon_loai_dat` (:336) = ô trống → mã đã dùng trong bảng đang mở (nhiều trước; `dem_loai_dat` :331) → mã phổ biến `ODT, ONT, LUK, LUC, RSX, CLN, NTS, BHK, DGT` → các mã còn lại của `land-classification-codes.json` xếp A–Z (`ma_loai_dat_mau` :386); giá trị đang có ngoài danh sách đứng ngay sau ô trống. Gõ mã khác rồi Enter để nhận (Enter trong ô chọn **không** gửi form). Giá trị ghi qua `chuan_loai_dat` (:410): 2–4 chữ cái → chữ hoa.
- *Ô chọn gõ được X, R, M, N, AB, AG, AL* (`COT_CHON` :356, `lua_chon` :379): ô trống → giá trị đang có nếu ngoài danh mục → danh mục. Danh mục cố định (`LUA_CHON_CO_DINH` :351): R = `Cho/ Tặng`, `Chuyển Nhượng`, `Thừa Kế`; M = `Hộ gia đình`, `Vợ chồng`, `Đồng sử dụng`, `Cộng đồng dân cư`, `Tổ chức`, `Cá nhân`; N = `Cá nhân`, `Chủ hộ`, `Chồng`, `Vợ`, `Người đại diện`, `Thành viên`; AB / AG / AL = bốn câu `validate.NGUON_GOC_MAU` (`scripts/ocr/validate.py:28`). X = địa chỉ đã có trong bảng (nhiều trước, bằng nhau A–Z) rồi `Thôn <thôn>, <xã mới>, <tỉnh mới>` của từng thôn trong `thon.json` (`dia_chi_thon` :359, `lua_chon_dia_chi` :372).

**Cuối form (hai hàng):**

1. `Trạng thái rà soát` (nhãn ẩn): ba ô đều nhau rộng hết hàng, cao như ô nhập, không vòng tròn radio — `Chưa kiểm` (biểu tượng đồng hồ, tô xám `#64748b` khi chọn), `Đã kiểm` (dấu tích, xanh `#16a34a`), `Loại bỏ` (cấm, đỏ `#dc2626`), chữ trắng đậm khi chọn. Giá trị đầu: trạng thái của dòng; **trạng thái ngoài danh mục → hiện Chưa kiểm**.
2. Một hàng tỉ lệ 5 : 1 : 1 : 1 — ô `Ghi chú người kiểm` (nhãn ẩn, là placeholder) và ba nút gửi chỉ có biểu tượng:

| Nút | Tooltip nguyên văn | Phím tắt | Ghi chú |
|---|---|---|---|
| đĩa mềm (save), nút chính | `Lưu (Ctrl / ⌘ + Enter)` | Ctrl+Enter | ở lại dòng (dòng rời bộ lọc thì dòng kế trượt vào đúng vị trí) |
| mũi tên phải (arrow_forward) | `Lưu và sang dòng kế (Ctrl / ⌘ + Shift + Enter)` | Ctrl+Shift+Enter | sang dòng kế trong danh sách đang lọc |
| dấu cộng (add) | `Thêm dòng chép: lưu ô đã sửa của dòng này (nếu có) rồi thêm dòng mới chép mọi ô đang hiện trên form (cùng hồ sơ, cùng ảnh, Chưa kiểm) và chuyển sang dòng đó để sửa — người thứ hai cùng thửa, thửa thứ hai cùng người` | — | |

Phím tắt chỉ có tác dụng khi tiêu điểm **ngoài khung ảnh**. Theo mặc định của `st.form`, Enter trong một ô chữ cũng gửi form (tương đương nút gửi đầu tiên = Lưu) — chưa kiểm được trên bản chạy, xem câu hỏi mở.

Phía trên các ô (chỉ kho, khi lần lưu trước có ô trùng): mỗi ô một cảnh báo `Không lưu "<cột>": <lý do>[ — trên Sheet giờ là "<giá trị>"][, bạn vừa nhập "<giá trị>"]. Form đã hiện giá trị trên Sheet — sửa lại nếu cần rồi Lưu.` (:442–444), giữ tới khi dòng lưu sạch.

### 3.7 Popover xóa dòng (:401–437)

- Câu hỏi: `Xóa hẳn dòng **<ID hoặc "(không ID)">** — <H hoặc "(chưa có tên)"> khỏi bảng rà soát?`
- Chú thích: `Chỉ cho dòng thừa (trùng): dòng đã xóa không còn trong bảng và không vào báo cáo Bước 5 — muốn giữ dấu vết trong báo cáo thì đặt Loại bỏ. ` + máy: `Bảng được sao lưu vào log/sao_luu_ra_soat/ trước khi xóa.` / kho: `Nội dung dòng ghi vào tab _NHAT_KY của Sheet.`
- Có lý do không xóa (`ra_soat.ly_do_khong_xoa` :227) → cảnh báo vàng nêu lý do và nút bị khóa. Ba lý do: `Dòng không có ID dòng — xóa bằng Excel.`; `<ID> là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.`; `<ID> là dòng máy đọc cuối cùng của hồ sơ <mã>: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay vì xóa.` Dòng tay `#tay<n>` luôn xóa được.
- Nút chính `Xóa dòng này` (rộng hết popover). Xóa xong: sang dòng kế (hết thì dòng trước), form nạp lại, toast `Đã xóa dòng <ID>` — không cần ↻.

### 3.8 Khung ảnh (thuật toán ở `image_viewer.py:146–238`)

**Dữ liệu vào** (`render` :56): danh sách trang theo thứ tự mọi trang GCN rồi mọi trang GT của dòng, mỗi trang `{label, kind ('gcn' hoặc 'gt'), k ('<tên file PDF>#<số trang>'), w, h, text, text_focus, ảnh JPEG}`; khóa nhớ trạng thái `gtdd_viewer:<phiên>/<tên bảng>`; ID dòng; `VI_TRI` = `{cột: {k, y, dong, bbox?}}`. Nhãn trang: `GCN i/n`, `GT i/n`; dòng đơn ĐKĐĐ: `Đơn ĐKĐĐ i/n`, `CCCD i/n` (`danh_sach_trang` :31, `nhan_loai` :44). Dòng tay không ghi *File GCN / File GT* → lấy của dòng đầu cùng hồ sơ có ghi (`ra_soat.file_anh` :261). Không có trang nào → chữ xám `Không có ảnh trang.`

**Thanh công cụ** (nền tối, trái sang phải; tooltip trong ngoặc):
nút loại giấy `GCN · n trang` / `GT (thẻ) · n trang` (nhảy tới trang đầu của loại đó, nút của loại đang xem tô xanh — nhãn hai nút này cố định theo loại, kể cả với dòng đơn ĐKĐĐ) · `◀` (`Trang trước (←)`) · nhãn trang (trang GT chữ vàng) · `▶` (`Trang sau (→)`) · `−` (`Thu nhỏ (−)`) · `+` (`Phóng to (+)`) · `Vừa` (`Vừa khung (0)`) · `1:1` (`Kích thước thật (1)`) · `⟳` (`Xoay 90° (R)`) · `Văn bản` (`Văn bản OCR của trang (T)`) · `⤢` (`Mở rộng: phủ kín cửa sổ trình duyệt (M), bấm lại hoặc Esc để thu`) · `⛶` (`Toàn màn hình (F), Esc để thoát`; ẩn khi trình duyệt không cho toàn màn hình) · dòng gợi ý mờ bên phải: `bấm ô của form: ảnh tới ô (khung đỏ; dải vàng = ước lượng) · bấm vào ảnh rồi: ← → trang · lăn chuột phóng · kéo di · 0 vừa · 1 thật · T văn bản · M mở rộng · F toàn màn hình`.

**Thao tác:**

| Việc | Cách | Chi tiết phải giữ |
|---|---|---|
| Chuyển trang | ◀ ▶, phím ← → / PageUp PageDown, nút loại giấy | Vòng tròn (qua trang cuối về trang đầu). Sang trang mới → vừa khung |
| Phóng | lăn chuột (quanh con trỏ), `+` / `=` / `−` (quanh tâm, ×1,25 / ×0,8), nhấp đúp (×2 tại con trỏ) | Hệ số lăn `exp(−Δ·ln1,2/100)`, mỗi sự kiện tối đa ×1,2 (bàn rê không phóng vọt); chụm hai ngón (`ctrlKey`) `exp(−Δ/100)`; giới hạn 0,05–8 lần |
| Di ảnh | kéo chuột (con trỏ bàn tay) | Không kéo khi bấm trong bảng văn bản |
| Vừa khung / thật | `Space` hoặc `0` / `1` | 19/11/2026 bỏ nút `−` `+` `Vừa` `1:1` và dòng gợi ý trên thanh công cụ |
| Xoay | `R`, nút ⟳ | Từng 90°, **phía trình duyệt**, nhớ riêng từng trang; xoay xong vừa khung lại |
| Văn bản máy đọc | `T`, nút `Văn bản` | Bảng trắng bên phải rộng 38 % khung, cuộn riêng; có `text_focus` thì đầu bảng `★ Đọc lại dòng viết tay:` + đoạn đó; trống → `(không có text)`. 19/11/2026: trang có `loc` (máy chủ lọc bằng `core/loc_thong_tin`) thì bảng là danh sách thông tin đưa được vào Excel, bấm một dòng là chép |
| Theo ô | nút 📍 | 19/11/2026: bật / tắt việc ảnh tới ô khi bấm ô form / bảng; nhớ `localStorage['gtdd_theo_o']`, mặc định bật |
| Mở rộng | `M` (bỏ nút ⤢ 19/11/2026) | Khung phủ kín cửa sổ trình duyệt (không cần quyền toàn màn hình); bấm lại / Esc thu về đúng cỡ cũ |
| Toàn màn hình | `F`, nút ⛶, Esc thoát | Bị chặn → thông báo nổi `Trình duyệt chặn toàn màn hình — bấm F11 của trình duyệt.` |

Phím chỉ có tác dụng khi khung ảnh đang giữ tiêu điểm (bấm vào ảnh trước; có tiêu điểm thì gạch xanh dưới thanh công cụ).

**Nhớ trạng thái** (`sessionStorage`, theo phiên + bảng): cùng dòng (trang vẽ lại) → giữ trang, mức phóng, vị trí (chỉ khi cỡ khung không đổi), góc xoay từng trang, bảng văn bản đang mở. Sang dòng khác → trang đầu của **cùng loại giấy** đang xem (đang xem GT thì mở GT của dòng mới), vừa khung, bỏ góc xoay tay.

**Ảnh đã xoay sẵn ở máy chủ** theo góc Bước 4 dò (`rotation` trong JSON hồ sơ) — nút ⟳ chỉ là xoay thêm bằng tay.

**Bấm ô form → ảnh tới ô** (hàm `__gtddO(cột)` :189): bấm / đưa tiêu điểm vào một ô dữ liệu của form → khung ảnh tra `VI_TRI[cột]`:

- không có mục → không làm gì;
- sang trang `k` (trang đã đọc ra ô);
- có `bbox` `[x0, y0, x1, y1]` (0–1 trên ảnh đã xoay như hiển thị) → vẽ **khung đỏ** (viền 3 px `#dc2626`, đệm 0,4 % trang) và phóng sao cho ô ở giữa khung, thấy ít nhất 35 % bề ngang trang, tối đa ×4;
- không có `bbox` mà có `y` (tâm dải ước lượng 0–1) → tô **dải vàng** ngang cao 12 % trang quanh `y`, phóng vừa bề ngang (ít nhất thấy nửa chiều cao trang, tối đa ×3), dải ở giữa khung;
- chỉ có `k` → chỉ sang trang;
- dòng văn bản khớp (`dong`) được tô nền vàng trong bảng Văn bản, bảng đang mở thì cuộn tới;
- trang đang xoay tay 90° / 270° → không vẽ, không phóng; sang trang khác thì ẩn dấu, quay lại trang `k` hiện lại. (Mã kiểm `góc % 180`, nên xoay tay 180° vẫn vẽ ở tọa độ chưa lật — sai sót nhỏ hiện có, nên sửa khi viết lại.)

Ô trạng thái và ô ghi chú không kích (chỉ ô có nhãn bắt đầu `<chữ cột> ·`).

## 4. Trạng thái

### 4.1 `session_state` (theo từng tab trình duyệt)

| Khóa | Nội dung | Ở mô hình mới |
|---|---|---|
| `rs_phien`, `rs_bang` | phiên và bảng đang chọn (bảng là đối tượng `Path` / `TepKho`) | trạng thái trình duyệt (nên đưa vào URL); gửi API bằng mã phiên + tên bảng. Lưu ý kho: `TepKho` so bằng mọi trường kể cả phiên bản, nên khi danh sách phiên nạp lại với phiên bản mới thì lựa chọn cũ "không còn trong danh sách" và ô về bảng sửa gần nhất — chọn theo tên / ID bảng sẽ hết hiện tượng này |
| `ra_soat_f_status`, `ra_soat_f_ma`, `ra_soat_f_thieu` | bộ lọc | trạng thái trình duyệt; lọc phía trình duyệt |
| `cur_<phiên>_<bảng>`, `pos_<phiên>_<bảng>` | ID dòng đang xem và vị trí của nó trong danh sách đã lọc | trạng thái trình duyệt — **nhớ theo ID, vị trí chỉ là dự phòng** (`ra_soat.chi_so_dong` :62) |
| `rs_hs_<phiên>_<bảng>`, `rs_dong_<phiên>_<bảng>`, `rs_nhay` | giá trị hai ô chọn Hồ sơ / Dòng và cờ "đặt lại ô theo dòng hiện tại sau khi lưu / xóa" | bỏ (mẹo Streamlit); Vue suy từ ID dòng hiện tại |
| `rs_nap` | bộ đếm nạp form: tăng khi **chính người này** Lưu / ＋ / xóa / ↻ | bỏ; thay bằng "nạp lại bản nháp form" tường minh sau các hành động đó |
| `rs_goc` | (khóa form, **dòng lúc vẽ form**, **mã phiên bản bảng lúc đó**) | trạng thái trình duyệt: bản gốc của dòng + mã phiên bản lúc mở form; gửi kèm khi Lưu |
| khóa ô form `<cột>_<phiên>\|<bảng>\|<ID>_<rs_nap>`, `_tt_…`, `_gc_…` | giá trị đang gõ | bản nháp form trong trình duyệt |
| `rs_xung_dot` | `{ID dòng: [ô bị trùng của lần lưu trước]}` (kho) | trạng thái trình duyệt, lấy từ phản hồi API |
| `rs_canh_bao` | danh sách cảnh báo lớp bảng (kho) tới lần Lưu / ＋ / ↻ sau | trạng thái trình duyệt, lấy từ phản hồi API |
| `ra_soat_flash` | câu toast cho lượt vẽ sau | bỏ (toast hiện ngay) |
| `rs_tai_truoc` | (phiên, bảng, mã hồ sơ kế) đã tải trước | bỏ / trình duyệt tự tải trước |

Trình duyệt hiện đã giữ: `localStorage['gtdd_rs_trai']`, `['gtdd_rs_doi']`; `sessionStorage['gtdd_viewer:<phiên>/<bảng>']` = `{row, i, kind, s, tx, ty, rot, txt, sw, sh}` — giữ nguyên ý nghĩa.

### 4.2 Nhớ đệm (`st.cache_data` / `cache_resource` — chung cả tiến trình, mọi tab)

| Hàm (dòng) | Khóa | Giới hạn | Vô hiệu khi | Ở mô hình mới |
|---|---|---|---|---|
| `_rows` (:175) | đường dẫn bảng, mtime | 2 bản | mtime đổi; chính trang Lưu / xóa / ↻ (`.clear()`) | nhớ đệm máy chủ theo (đường dẫn, mtime); trả `phien_ban` cho trình duyệt |
| `_rows_kho` (:195) | ID Sheet, phiên bản Drive | 2 bản | Lưu / xóa xóa đúng mục đó; ↻ | như trên. Lưu ý: phiên bản lấy từ danh sách phiên nhớ 60 s nên **sửa của người khác hiện chậm tới 60 s** |
| `_phien_kho` (:53) | địa bàn, mốc đăng nhập | 60 s | ↻; `_bang_con_cho` thấy bảng đã dời | nhớ đệm máy chủ 60 s |
| `_ket_noi_theo` (:43) | mốc đăng nhập (mtime file token), `id(lớp Kho)` | 30 phút | đăng nhập lại / đổi Gmail | kết nối kho của tiến trình, khóa theo mốc đăng nhập (phần `id(lớp)` chỉ phục vụ nạp lại code — bỏ) |
| `_ho_so` (:184) | đường dẫn JSON hồ sơ, mtime | 64 | mtime đổi (kể cả do tính tọa độ nền ghi lại JSON); ↻ | nhớ đệm máy chủ |
| `_ho_so_kho` (:210), `_trang_kho` (:216), `_pdf_kho` (:200), `_jpeg_kho` (:205) | đường dẫn logic + phiên bản Drive (+ trang, góc, cạnh); `_trang_kho` theo (địa bàn, phiên, mã, file GCN, file GT) 300 s | 64 / 64 / 16 PDF / 120 ảnh | phiên bản đổi; ↻ | nhớ đệm máy chủ (PDF nằm trong RAM, không ghi đĩa) |
| `images.jpeg_nho` (`images.py:50`) | đường dẫn PDF, mtime, trang, góc, cạnh | LRU 160, **chung tiến trình** (cả luồng tải trước) | mtime đổi | giữ nguyên + thêm nhớ đệm HTTP |
| `_viewer_html` (:221) | khóa bảng, ID dòng, spec trang, vị trí ô | 8 | — | **bỏ** (không còn HTML nhúng base64) |
| `_ma_loai_dat` (:190) | không | — | — | nạp một lần |

### 4.3 Trạng thái tiến trình máy chủ (một bản, phải sống suốt tiến trình)

- `so_nen.bo()` (`so_nen.py:124`): hẹn giờ + trạng thái ghi sổ nền theo phiên.
- `core.runner.get_runner()`: việc đang chạy (Bước 4/5…).
- `review._KHOA_GHI` (`review.py:373`): khóa luồng cho mọi lần ghi bảng xlsx.
- `images._toa_do_dang` (`images.py:150`): (JSON, mtime) đã kích tính tọa độ.
- `paths.config.DIA_BAN`: **địa bàn đang chọn là biến của cả tiến trình** — mọi hàm của trang đọc ngầm (đường dẫn phiên, sổ, mã xã, thôn).

Hệ quả cho FastAPI: các thứ trên chỉ đúng khi máy chủ chạy **một tiến trình** (không nhiều worker).

### 4.4 Dữ liệu chờ

Bản nháp form (ô đang gõ) chỉ nằm ở trình duyệt, chưa ghi đâu cho tới khi bấm một trong ba nút gửi. Không có đệm nhiều dòng: đổi dòng mà chưa Lưu là mất phần đang gõ của dòng đó (hành vi hiện có, không cảnh báo).

## 5. Thao tác → hàm → API

Đường dẫn đề xuất sơ bộ; `phien_ban` = mã phiên bản bảng (máy: mtime file — nên gửi dạng chuỗi nguyên vẹn; kho: phiên bản Drive của Sheet).

| Hành động | Hàm Python đang gọi (file:dòng) | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang: liệt kê phiên + bảng | máy `paths.list_batches` (`paths.py:175`), `paths.list_ra_soat` (:180); kho `ra_soat.phien_kho` (`ra_soat.py:623`) | đọc `data/<địa bàn>/dot/*/` (`manifest.json`, `ho_so/`, `tong_ket.json`, `ra_soat*.xlsx`); kho: liệt kê `<địa bàn>/dot/` | `GET /api/ra-soat/phien` → `[{ma, xong, bang: [{ten, phien_ban}]}]` |
| Chọn phiên / bảng: đọc bảng | `review.read_review(path, full=True)` (`review.py:325`); kho `review.doc_ra_soat_sheets` (:829) + `ra_soat.xep_dong` (:608); `ra_soat.da_lam_cua_phien` (:661); đếm trạng thái (`thanh_trang_thai` :206); danh sách ô chọn (`dem_loai_dat` :331, `lua_chon_dia_chi` :372, `ma_loai_dat_mau` :386, `LUA_CHON_CO_DINH` :351) | đọc `ra_soat*.xlsx` sheet `Rà soát` / Google Sheet; `dia_ban.json`, file Biểu 1, `thon.json`, `land-classification-codes.json` | `GET /api/ra-soat/bang?phien=&bang=` → `{phien_ban, dong: [...], thong_ke, da_lam, goi_y: {loai_dat, dia_chi, co_dinh}, so_nen}`; mỗi dòng: `_id, _ma_ho_so, _trang_thai, _ghi_chu_kiem`, các cột dữ liệu (ngày dạng ISO, năm trơn dạng chuỗi), `_phan_loai, _rel, _issues, _file_gcn, _file_gt, _yellow[]`, `muc` (đỏ / xanh / vàng / rỗng), `la_dong_don`, `ly_do_khong_xoa` |
| Lọc, chọn hồ sơ / dòng | `ra_soat.chi_so_dong` (:62), `nhan_ho_so` (:197), `nhan_dong` (:192) | — | phía trình duyệt (dữ liệu đã có) |
| Nạp ảnh + văn bản + vị trí ô của dòng | `ra_soat.file_anh` (:261); `image_viewer.danh_sach_trang` (`image_viewer.py:31`); `images.ho_so_json` (`images.py:93`), `ho_so_pages` (:177), `ho_so_nguon_o` (:117), `ho_so_khung_o` (:128), `thieu_khung` (:144); `ra_soat.vi_tri_o` (:529); kho `ra_soat.trang_kho` (:640) | đọc `dot/<phiên>/ho_so/<Mã>/*.pdf` và `<Mã>.json` (phiên cũ: `ho_so/<mã>.json`) | `GET /api/ra-soat/trang-anh?phien=&bang=&id=` → `{trang: [{k, kind, label, w, h, text, text_focus, url}], vi_tri: {cột: {k, y?, dong?, bbox?}}, dang_tinh_toa_do}` |
| Lấy ảnh một trang | `images.jpeg_nho` (`images.py:50`) → `thumb_bytes` (:71); kho `_jpeg_kho` (`3_ra_soat_ocr.py:205`) | đọc PDF | `GET /api/ra-soat/anh?phien=&ma=&file=&trang=&goc=&v=<mtime hoặc phiên bản>` → `image/jpeg`, cho trình duyệt nhớ lâu theo `v` |
| Bấm ô form → ảnh tới ô | JS `__gtddO` (`image_viewer.py:189`) | — | phía trình duyệt, dùng `vi_tri` |
| 💾 Lưu / → Lưu và sang dòng kế | `ra_soat.ngay_tu_lich` (:126), `dien_tich_tu_o` (:144), `c_dong_don` (:305), `chuan_loai_dat` (:410), `tinh_thay_doi` (:163), `dong_ke_id` (:73); máy `review.update_review` (`review.py:380`); kho `_bang_con_cho` (`3_ra_soat_ocr.py:387`) + `review.sua_ra_soat_sheets` (`review.py:851`) hai pha; `so_nen.bo().hen` (`so_nen.py:62`) | ghi `ra_soat*.xlsx` (qua file tạm + `os.replace`), sao lưu `dot/<phiên>/log/sao_luu_ra_soat/<phiên>_<tên bảng>_<giờ tới micro giây>.xlsx`; kho: ghi Google Sheet + tab `_NHAT_KY` | `POST /api/ra-soat/luu` vào `{phien, bang, phien_ban, id, goc: {…dòng lúc mở form…}, form: {cột: giá trị thô}, trang_thai, ghi_chu}` → 200 `{thay_doi, xung_dot[], canh_bao[], phien_ban, dong_moi, thong_bao, da_hen_so_nen}`; 409 bảng đã đổi; 423 đang có việc chạy / file đang mở; 422 ô diện tích sai. "Sang dòng kế" do trình duyệt quyết (tính ID dòng kế **trước** khi gửi; có xung đột thì ở lại) |
| ＋ Thêm dòng chép | như Lưu + `ra_soat.dong_chep` (:244), `id_tay_ke` (:255); `update_review(new_rows=…)` / `sua_ra_soat_sheets(new_rows=…)` | như Lưu (một lần ghi cho cả ô đã sửa lẫn dòng mới) | `POST /api/ra-soat/them-dong-chep` (cùng thân với Lưu) → thêm `id_moi` (ID thật máy chủ đặt) |
| 🗑 Xóa dòng này | `ra_soat.ly_do_khong_xoa` (:227); máy `review.xoa_dong_review` (`review.py:487`); kho `_bang_con_cho` + `review.xoa_dong_ra_soat_sheets` (:898) | ghi bảng + sao lưu như Lưu; kho: xóa dòng Sheet, nội dung dòng vào `_NHAT_KY` | `POST /api/ra-soat/xoa-dong` vào `{phien, bang, phien_ban, id}` → `{phien_ban, canh_bao[]}`; 409 / 423 / 422 (không được xóa, kèm lý do) |
| ↻ Đọc lại | `.clear()` các nhớ đệm, tăng `rs_nap`, bỏ `rs_canh_bao` (`3_ra_soat_ocr.py:272–278`) | — | `POST /api/ra-soat/doc-lai?phien=&bang=` (hoặc tham số `lam_moi=1` của `GET …/bang`); trình duyệt bỏ bản nháp form |
| Thanh trạng thái ghi sổ nền | `so_nen.bo().trang_thai` (`so_nen.py:105`), `doc_tom_tat` (:133), `cau_trang_thai` (:148) | đọc `dot/<phiên>/log/cap_nhat_so.json` | `GET /api/ra-soat/so-nen?phien=` → `{cau, cho, dang_chay}` |
| Tải trước hồ sơ kế (máy) | `images.tai_truoc` (`images.py:57`) | đọc PDF | bỏ endpoint: trình duyệt tự tải trước URL ảnh của hồ sơ kế |
| Tính tọa độ ô ở nền (máy) | `images.tinh_toa_do_nen` (`images.py:154`) → `toa_do.tinh_json` (`toa_do.py:365`) | **ghi lại** `ho_so/<Mã>/<Mã>.json` (qua `.json.tmp` + `os.replace`) | máy chủ tự kích khi phục vụ `trang-anh`; trả `dang_tinh_toa_do` để trình duyệt xin lại `vi_tri` sau |
| ⇄ đổi bên, kéo khe | JS `BO_CUC_JS` (`ra_soat.py:422`) | `localStorage` | phía trình duyệt |

**Ảnh trang được phục vụ từ đâu (hiện tại):**

- Nguồn: bản sao PDF quét trong `data/<địa bàn>/dot/<phiên>/ho_so/<Mã>/<tên file>.pdf` — tên file lấy từ cột *File GCN* / *File GT* của dòng (nhiều file cách nhau dấu phẩy), thư mục `<Mã>` theo `ingest.ten_thu_muc_ho_so` (`scripts/ocr/ingest.py:306`). **Không còn ảnh PNG** từng trang (bỏ từ 07/11/2026).
- Dựng: `images.thumb_bytes` (`images.py:71`) — pypdfium2 dựng đúng cỡ để cạnh dài = `SIDE` = **1600 px**, xoay theo `rotation` của trang trong JSON hồ sơ, JPEG chất lượng 80 (~350–450 KB/trang, ~0,05 s/trang).
- Truyền: hiện **nhúng base64 cả mọi trang của dòng vào HTML của iframe** — mỗi lần đổi dòng gửi lại toàn bộ (hồ sơ 6 trang ≈ 2–3 MB ảnh, chưa kể phần phình do base64). Mô hình mới nên trả URL từng trang + nhớ đệm HTTP.
- Kho: tải PDF về RAM (`Kho.doc_bytes`), không ghi đĩa; số trang đếm từ PDF.
- Văn bản máy đọc, góc xoay, trang đã đọc từng ô, hộp ô: từ `ho_so/<Mã>/<Mã>.json` — `documents[].pages[]` (`page`, `rotation`, `text`, `text_focus`, `khung`), `rows[]._fields_src[cột]` = `{file, page, conf, bbox?}`.

**Dữ liệu ra của `scripts/ocr/toa_do.py` mà trang dùng:** `documents[].pages[].khung` = `[[chữ, x0, y0, x1, y1, điểm], …]` chuẩn hóa 0–1 theo ảnh **đã xoay như hiển thị** (trang chưa có khóa `khung` = chưa tính; hộp do LLM trả thì `khung = []` kèm `hop_llm`); `rows[]._fields_src[cột].bbox` = `[x0, y0, x1, y1]` 0–1 (có thể kèm `'hop': 'llm'`, `'tu_khung': True`). Trang chỉ nhận hộp đủ 4 số trong 0–1 (`images.ho_so_khung_o` :128). `ra_soat.vi_tri_o` (:529) gộp: ước lượng theo văn bản (`khop_gia_tri` :492, `NEO_O` :461, `_y_uoc_luong` :566) và hộp thật khi có.

## 6. Việc chạy lâu / chạy nền

Trang không chạy việc nào qua `JobRunner`; có ba việc nền riêng:

1. **Ghi sổ theo dõi nền** (`ui/core/so_nen.py`) — chỉ khi `SO_NEN` (`3_ra_soat_ocr.py:23`): không kho **và** địa bàn đã có file sổ.
   - Kích: sau mỗi lần ghi bảng thành công (Lưu / Lưu-kế / ＋) mà trạng thái **đang chọn trên form** khác *Chưa kiểm* (:566) — kể cả khi lần lưu đó không đổi trạng thái. Xóa dòng không kích.
   - Gom nhịp: `GOM_GIAY` = 60 giây kể từ **lần lưu cuối** của phiên (lưu tiếp thì dời giờ); đang chạy mà có lưu mới → chạy lại ngay sau khi xong; runner đang chạy việc có mã phiên này trong tham số → hoãn thêm 60 giây.
   - Lệnh: `python -X utf8 scripts/5_export_ocr_report.py --dot <phiên> --chi-cap-nhat-so --ra-soat <đường dẫn bảng>` — tiến trình con riêng, không qua runner (nút Lưu không bị khóa, Bước 4/5 bấm tay vẫn chạy), biến `GTDD_DIA_BAN` = địa bàn lúc chạy.
   - Log: `dot/<phiên>/log/cap_nhat_so.log` (ghi đè mỗi lần). Tóm tắt: `dot/<phiên>/log/cap_nhat_so.json` (`thoi_gian`, `ho_so`, `ho_so_cho`, `cap_nhat_so` = số đếm hoặc `{'loi': …}` / `{'bo_qua': …}`). Lỗi sổ (đang mở Excel…) chỉ nằm trong tóm tắt, mã thoát vẫn 0.
   - Tiến độ / hủy: không có thanh tiến độ, không có nút hủy (thoát tiến trình thì hủy hẹn giờ).
   - Câu trên thanh trạng thái (`cau_trang_thai` :148): `Sổ theo dõi: đang ghi…`; `Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối`; `Sổ theo dõi: lần ghi nền không chạy được — xem log/cap_nhat_so.log của phiên`; `Sổ theo dõi HH:MM: không ghi được, <lý do>` (lý do: `sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi` / `sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi` / `sổ còn cấu trúc cũ — chạy Bước 2 một lần`); `Sổ theo dõi HH:MM: chưa có hồ sơ nào kiểm hết dòng`; `Sổ theo dõi HH:MM: a thửa đánh dấu[, b đã có từ trước][, c thêm vào HỒ SƠ OCR][, d không có trong sổ][, e dòng thiếu V/W][, f thửa đã có mã khác]`; mọi câu có thể thêm đuôi ` · n hồ sơ chờ kiểm hết dòng`.
   - **Câu chỉ đổi khi trang vẽ lại** (lần lưu / thao tác kế) — không tự làm mới.
2. **Tính tọa độ ô** (`images.tinh_toa_do_nen`): luồng nền tên `gtdd_toa_do_o`; kích khi mở hồ sơ mà JSON còn trang chưa có `khung` (và cho hồ sơ kế); mỗi (đường dẫn JSON, mtime) một lần trong tiến trình; máy không cài `rapidocr` → không làm gì; ~2 giây/trang; xong ghi lại JSON → lượt mở sau có khung đỏ (lượt này dùng dải vàng). Chế độ kho không tính.
3. **Tải trước ảnh hồ sơ kế** (`images.tai_truoc`): luồng nền `gtdd_tai_truoc_anh`, chỉ chế độ máy, mỗi hồ sơ kế một lần — để "Lưu và sang dòng kế" có ảnh ngay.

Tự làm mới định kỳ: **trang này không có**. Chỉ thanh bên (`ui/app.py:243`) tự làm mới 3 giây/lần khối "Đang chạy: …" khi runner đang chạy việc.

## 7. Khác biệt theo chế độ

| Chế độ | Khác gì |
|---|---|
| **Kho Drive** (`ra_soat.tren_kho()` :597) | Phiên + bảng liệt kê từ kho (chỉ phiên có bảng, nhớ 60 s theo Gmail đăng nhập); bảng là Google Sheet; ảnh + JSON tải vào RAM. **Không có**: khối hồ sơ đã làm, ghi sổ nền, tải trước, tính tọa độ lười (JSON trên kho đã có `bbox` thì vẫn vẽ khung đỏ), sao lưu file (thay bằng Lịch sử phiên bản + tab `_NHAT_KY`). **Có thêm**: kiểm bảng còn đúng chỗ trước khi ghi; ghi kèm giá trị lúc nạp theo **từng ô**; ghi hai pha (ô dữ liệu + ghi chú trước, sạch mới ghi trạng thái); cảnh báo xung đột trên form; cảnh báo lớp bảng đầu trang; mọi lỗi kho → một câu rồi dừng trang (`Không đọc được ảnh trang trên kho Drive: …` cho phần ảnh) |
| **Bản phát hành** (`config.BAN_PHAT_HANH`) | Trang không rẽ nhánh riêng; chế độ mặc định của bản phát hành là kho nên trang chạy nhánh kho |
| **Bản chỉ Rà soát** (`config.CHI_RA_SOAT`) | Ứng dụng chỉ có trang này; luôn chế độ máy (`kho.che_do()` ép `local`); thanh bên không có ô Thôn / TDP; câu "chưa có phiên" khác (mục 3.0); ghi sổ nền chỉ bật nếu máy đó có file sổ |
| **Đang có việc chạy** | Lưu / ＋ / xóa bị chặn với `Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.` khi runner đang chạy **và mã phiên là một phần tử của danh sách tham số** của việc đó. Lưu ý: Bước 5 và Bước 4 "Chỉ tạo lại bảng rà soát" / phân tích lại có `--dot <phiên>` nên bị bắt; **Bước 4 "OCR mới" theo đơn vị chỉ có `--don-vi <tên>`** (`ui/core/commands.py:244`) nên rào này không kích — khi đó chỉ còn rào mtime / `BangDaDoi` bảo vệ. Ghi sổ nền dùng cùng phép thử để hoãn. Đọc bảng, xem ảnh không bị chặn |
| **Nhiều tab / nhiều máy, chế độ máy** | Mọi lần ghi đi lần lượt qua `review._KHOA_GHI`; trong khóa so mtime file với mtime lúc mở form — khác → `BangDaDoi`, không ghi, báo `Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.` (khóa ở mức **cả file**: người khác lưu dòng khác cũng làm mình phải ↻). Form không tự nạp lại khi file đổi — ô đang gõ còn nguyên. Ghi qua file tạm tên riêng rồi `os.replace`; sao lưu trước mỗi lần ghi |
| **Nhiều người, chế độ kho** | Không khóa; so từng ô với giá trị lúc nạp (`_goc`), ô đã bị người khác sửa → không đè, trả xung đột kèm giá trị hiện tại trên Sheet và giá trị mình vừa nhập; ô mình không đụng không bị ghi trả giá trị cũ. Hai người thêm dòng tay cùng lúc → máy chủ lấy số kế (thử tối đa 5 lần). Người sắp xếp / chèn dòng trên web đúng lúc ghi → lớp bảng ghi lại đúng dòng và trả cảnh báo "ghi nhầm" |
| **Đổi địa bàn ở tab khác** | Địa bàn là biến tiến trình; `ui/app.py:582` phát hiện và **bỏ cú bấm** của lượt đó (không ghi vào địa bàn mới). Mô hình mới phải có rào tương đương (yêu cầu ghi mang theo địa bàn, máy chủ so) |

## 8. Chỗ đang phải lách Streamlit

| Lách hiện tại | Ở đâu | Sang Vue |
|---|---|---|
| Khung ảnh là HTML tự chứa trong iframe, ảnh base64; JS với ra ngoài iframe để tự đặt chiều cao, ghi biến CSS `--rs-cao` lên trang cha, tự phủ kín cửa sổ khi ⤢ | `image_viewer.py:124–144`, `:208–212`; `ui/trang/nhung.py` | Thành phần thường, ảnh qua URL, cao theo bố cục flex; ⤢ là lớp phủ |
| JS trang cha nghe `focusin` / `click`, đọc chữ cột ở **đầu nhãn ô** rồi gọi hàm trên `window` của iframe | `ra_soat.py:447–454` | Sự kiện focus của ô gọi thẳng phương thức của khung ảnh, truyền chữ cột |
| JS chặn cú bấm nút ⇄ ở pha capture để Streamlit không chạy lại trang; CSS `:has()` chọn hàng cột để làm khe kéo | `ra_soat.py:422–442`, `3_ra_soat_ocr.py:125–140` | Thành phần chia đôi có khe kéo + đổi bên |
| CSS vẽ lại radio thành ba ô màu; ẩn gợi ý phím tắt trong nút; ẩn ô chứa script; chỉnh lề markdown | `3_ra_soat_ocr.py:79–151` | Thành phần nút chọn phân đoạn; không cần mẹo |
| Bộ đếm `rs_nap` trong khóa ô để ép form nạp lại; `rs_goc` nhớ dòng lúc vẽ; khóa khung form theo ID dòng để cuộn về đầu | `:441–451`, `ra_soat.py:579` | Bản nháp form là trạng thái trình duyệt; nạp lại tường minh |
| Hai ô chọn Hồ sơ / Dòng phải có khóa, gán `session_state` trước khi vẽ, cờ `rs_nhay`, gán lại nhãn 👉 mỗi lượt | `:290–318` | Giá trị tính từ ID dòng hiện tại |
| Toast và cảnh báo phải đi qua `session_state` vì `st.rerun()` nuốt thông báo | `:25–28`, `:556`, `:573` | Hiện ngay từ phản hồi API |
| Popover xóa tạo trước, điền nội dung sau khi biết dòng | `:270`, `:401` | Không cần |
| `st.form` + ba nút gửi; ô lịch không hiện được "chỉ năm"; `number_input` hiện dấu phẩy theo ngôn ngữ trình duyệt nên dùng ô chữ; `selectbox(accept_new_options=True)` làm ô chọn gõ được | `:452–515` | Ô nhập tự do hơn — nhưng quy tắc giá trị ở mục 9 phải giữ |
| Nhớ đệm theo mtime + `.clear()` thủ công; kết nối kho khóa theo `id(lớp Kho)` vì nạp lại code | `:43–55`, `:175–228` | Nhớ đệm máy chủ thường |
| Chuỗi `<style>` / `<script>` phải tránh ký tự bị DOMPurify gỡ | chú thích `ui/app.py:44`, `:158` | Hết |

**Hành vi PHẢI giữ nguyên:**

1. Dòng hiện tại nhớ theo ID; lưu xong dòng rời bộ lọc thì dòng kế trượt vào đúng vị trí, không nhảy cách.
2. Ô đang gõ **không bao giờ** tự mất vì người khác / Excel / Bước 4 sửa bảng; chỉ mất khi chính mình Lưu, ＋, xóa, ↻ hoặc đổi dòng.
3. Thay đổi tính so với **dòng lúc mở form**, không so với bản vừa đọc lại.
4. Đổi sang bảng khác có dòng cùng ID → form hiện giá trị của bảng mới, không mang ô gõ dở của bảng cũ sang.
5. Thứ tự Tab đi ngang theo hàng; ⇄ đổi bên không đổi thứ tự Tab; đổi dòng cuộn form về đầu, lưu tại chỗ giữ chỗ cuộn.
6. Phím tắt: Ctrl+Enter, Ctrl+Shift+Enter ngoài khung ảnh; phím khung ảnh chỉ khi khung giữ tiêu điểm.
7. Khung ảnh: sang dòng khác mở trang đầu cùng loại giấy đang xem; cùng dòng giữ trang / phóng / vị trí / xoay / bảng văn bản; lăn chuột tối đa ×1,2 mỗi sự kiện; khung đỏ / dải vàng như 3.8.
8. Độ rộng cột form và phía đặt form nhớ theo trình duyệt.
9. Nút chỉ biểu tượng, tên + phím tắt ở tooltip; nhãn ô `<chữ cột> · <tên>` + 🟨.
10. Mọi câu thông báo ở mục 3 và mục 9 (người dùng và tài liệu hướng dẫn đang dựa vào nguyên văn, kể cả chữ `↻ Đọc lại`).

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

**Đổi giá trị form → giá trị ghi bảng (khi bấm một trong ba nút gửi, `:516–527`):**

1. Ô lịch D / J (`ngay_tu_lich` :126): chọn ngày → ngày; lịch trống mà giá trị cũ là năm trơn / chữ không đọc được → **giữ nguyên giá trị cũ**; lịch trống mà giá trị cũ là ngày → xóa ô.
2. Ô diện tích (`dien_tich_tu_o` :144): chữ không đổi so với lúc hiện → giữ nguyên giá trị gốc (kể cả chữ OCR lạ); trống → ô trống; có dấu phẩy → lỗi `"<chữ>" — dùng dấu chấm . cho phần thập phân (ví dụ 12.5), không dùng dấu phẩy`; không phải số → `"<chữ>" không phải số (ví dụ 12.5)`; âm / vô hạn → `"<chữ>" không phải diện tích (số từ 0 trở lên)`. Có lỗi → `Chưa lưu — ô diện tích sai: <cột>: <câu>; … . Sửa lại rồi Lưu (các ô đã gõ còn trên form).` và **không ghi gì**.
3. K: chưa chọn → giữ nguyên giá trị cũ (không xóa giá trị lạ).
4. Loại đất: `chuan_loai_dat` (chữ hoa cho mã 2–4 chữ cái; chưa chọn → trống). Ô chọn gõ được khác: cắt khoảng trắng hai đầu; giá trị máy đọc ngoài danh mục không bị đổi.
5. Dòng đơn ĐKĐĐ: C = `c_dong_don` (:305) = `CHUACOGIAY_<mã xã của địa bàn>_<T>_<U>`; thiếu mã xã, T hoặc U hợp lệ → C trống. Toast thêm ` — C thành <mã hoặc "(trống: thiếu tờ / thửa)">`.
6. `tinh_thay_doi` (:163): chỉ cột khác giá trị gốc; `None` và `''` coi như nhau; chuỗi so và ghi dạng **NFC**; trạng thái và ghi chú chỉ gửi khi đổi.

**Rào trước khi ghi (đúng thứ tự, `:528–535`):** ô diện tích sai → dừng; không có gì thay đổi và không phải ＋ → `Không có gì thay đổi.`; chế độ máy mà mtime file khác mtime lúc mở form → `Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.`; runner đang chạy trên phiên → `Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.`

**Ghi:**

- Máy: `update_review(bảng, {ID: thay đổi}, new_rows, backup_dir, mtime)` — khóa luồng, kiểm mtime lần nữa trong khóa, sao lưu, ghi nguyên tử; ô công thức của tab *Rà soát* đổi thành giá trị đang hiện (`review._mo_ghi` :250); bảng cũ thiếu cột mới (AJ / AK / AL, AZ) thì thêm cột khi có giá trị cần ghi.
- Kho: `_bang_con_cho()` → lỗi `bảng <tên> không còn ở phiên <phiên> (máy khác vừa chạy lại Bước 4, bảng cũ đã dời vào _cu_…) — chưa ghi gì; bấm ↻ Đọc lại để mở bảng hiện tại`. Rồi **hai pha**: khi lần lưu vừa đổi trạng thái vừa đổi ô khác (kể cả chỉ ghi chú) → ghi các ô khác trước; có ô trùng → **không ghi trạng thái**, thêm xung đột `"Trạng thái rà soát": chưa đổi vì có ô cùng dòng bị trùng` và ở lại dòng (hủy "sang dòng kế"); sạch → ghi trạng thái ở lần gọi thứ hai.
- Sau khi ghi (máy, có sổ, trạng thái ≠ Chưa kiểm): hẹn ghi sổ nền.

**Dòng chép** (`dong_chep` :244): mọi cột `DATA_COLUMNS` lấy từ `{dòng gốc + giá trị form}` (kể cả ô vừa gõ chưa lưu và `_thoi_han`), cùng mã hồ sơ, cùng *File GCN / File GT* (dòng tay cũ thiếu thì lấy của dòng đầu cùng hồ sơ), trạng thái *Chưa kiểm*, ghi chú `Chép từ dòng <ID>`; cột *Quan hệ theo tài liệu* = `Dòng người kiểm thêm tay`; ID `<Mã>#tay<số lớn nhất + 1>` (không đếm số dòng — xóa `tay1` rồi thêm không được trùng `tay2`). Ô đã sửa của dòng đang xem được lưu trong cùng lần ghi.

**Xóa dòng:** ba lý do chặn ở 3.7 hiện **chỉ được thi hành bằng việc khóa nút ở giao diện** — tầng `review.xoa_dong_review` không kiểm → API phải tự kiểm. Thêm: rào runner; ID không có → `KeyError`; ID có ở nhiều dòng → `ValueError` (không đoán dòng nào thừa); dòng kế tính **trước** khi xóa.

**Câu báo lỗi khi ghi / xóa** (đều giữ nguyên ô đang gõ):

| Tình huống | Câu |
|---|---|
| `BangDaDoi` (Lưu) | `Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.` |
| `BangDaDoi` (xóa) | `Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại rồi xóa lại.` |
| `PermissionError` (Lưu) | `Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên form).` |
| `PermissionError` (xóa) | `Không xóa được: bảng đang mở trong Excel. Đóng Excel rồi bấm Xóa dòng này lại.` |
| Lỗi kho / `ValueError` / `KeyError` khi Lưu, kho | `Không lưu được lên kho: <câu lỗi> (thay đổi vẫn còn trên form)` |
| như trên, máy | `Không lưu được: <câu lỗi> — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn còn trên form).` |
| `OSError` khác (Lưu) | `Không ghi được bảng: <câu lỗi> — thay đổi vẫn còn trên form, bấm Lưu lại.` |
| Lỗi khi xóa | `Không xóa được dòng: <câu lỗi>` |

**Thông báo thành công:** `Đã lưu <ID>`[` (có ô không lưu — xem cảnh báo)`][` — C thành …`]; `Đã thêm dòng <ID mới> (chép đủ các ô của <ID>[, ô đã sửa của dòng này cũng đã lưu]) — sửa rồi Lưu`; `Đã xóa dòng <ID>`. Cảnh báo lớp bảng (kho): `Lần lưu <ID> (<bảng>, phiên <phiên>): <cảnh báo>` / `Lần xóa dòng <ID> (<bảng>, phiên <phiên>): <cảnh báo>`.

**Khác:** trạng thái ngoài danh mục coi là *Chưa kiểm* (hiển thị và thống kê; lần lưu tới ghi lại giá trị đúng); chuỗi đọc từ bảng đã NFC; kho: dòng xếp lại theo (mã hồ sơ, số thứ tự, dòng tay sau dòng máy) vì Sheet không được sắp xếp lại (`xep_dong` :608); mọi lỗi hiện cho người dùng đi qua `thong_bao.cau_loi` (không tên lớp lỗi, không đường dẫn code, không lệnh dòng lệnh).

## 10. Test hiện có

| File | Số test | Canh gì |
|---|---|---|
| `tests/test_rs_ra_soat_ocr.py` | 45 | Trang (AppTest) + lớp ghi bảng: ô đang gõ không mất khi người khác sửa (T1-201), lưu Đã kiểm kèm ô trùng thì trạng thái chưa đổi (T1-203, RV-3), cảnh báo nhắc giá trị vừa gõ (T1-204), rào mtime chế độ máy (T1-209), hẹn ghi sổ nền; lớp bảng kho khi dòng bị dời lúc ghi (T1-202, RV-2, T1-208); `update_review` hai tab cùng lưu / tên tạm / mtime lệch (T4-105, T1-307, T1-308); lỗi đọc kho không ra traceback (T2-209), bảng cụt không vỡ trang, giữ phiên đã chọn khi thứ tự đổi, trạng thái ngoài danh mục; ＋ thêm dòng chép, ô lịch giữ năm trơn, ô loại đất, ô diện tích dấu chấm, radio giới tính giữ giá trị lạ, bố cục hàng, hàng nút biểu tượng, JS kéo khe / đổi bên, JS bấm ô → ảnh, nút chỉ biểu tượng + phím tắt, ba ô trạng thái (CSS), placeholder tiếng Việt, nhãn ↻ Đọc lại; đổi bảng cùng ID dòng (RV-1) |
| `tests/test_ra_soat_kho.py` | 7 | Bảng Sheet đọc ra giống xlsx; sửa có kỳ vọng + dòng tay + Bước 5 ghép; Bước 4 dựng bảng trên kho; ảnh trang + JSON đọc từ kho; trang chế độ kho; xóa dòng trên Sheet ghi nhật ký |
| `tests/test_ra_soat_core.py` | 25 | Thuần Python `ui/core/ra_soat.py`: điều hướng theo ID, nhãn, thay đổi, ô ngày / diện tích / giới tính / loại đất, bố cục hàng, dòng chép, ID tay, file ảnh dòng tay, lý do không xóa, danh sách ô chọn, vị trí ô theo văn bản |
| `tests/test_image_viewer.py` | 5 | Thứ tự trang GCN rồi GT, HTML khung ảnh, vừa cửa sổ + lăn chuột, nhớ JPEG + tải trước, `VI_TRI` |
| `tests/test_so_nen.py` | 11 | Gom nhịp, chạy lại khi lưu lúc đang chạy, hoãn khi Bước 4/5 chạy, lỗi tạo tiến trình, hủy hẹn, câu trạng thái, Bước 5 `--chi-cap-nhat-so` |
| `tests/test_toa_do.py` | 10 | Khung dòng 0–1, tìm hộp theo loại cột, ghi JSON nguyên tử, `images` đọc hộp + tính nền, `vi_tri_o` ưu tiên hộp thật |
| `tests/test_review_update.py`, `test_review_roundtrip.py` | 2 + 3 | Ghi / đọc lại bảng, xóa dòng có sao lưu, màu hàng |
| `tests/test_ui_pages.py` | 2 liên quan | `test_pages_render_on_empty_project` (câu "Chưa có phiên Bước 4"), `test_review_page_with_fake_batch` (:587 — thanh trạng thái, 👉, đổi hồ sơ, Lưu và sang dòng kế không bật ngược, xóa dòng tay, khóa xóa dòng máy cuối) |
| `tests/test_rs_giao_dien.py` | 2 liên quan | Kết nối + danh sách phiên theo Gmail đang đăng nhập (:323); nhớ đệm bảng tối đa 2 bản (:1568) |
| `tests/test_nfc.py` | 1 | `test_review_page_trang_thai_nfd_va_la` (:394) |
| `tests/test_hieu_nang_kho_ui.py` | 2 | Lưu không liệt kê lại phiên, đúng 1 lời gọi Drive + đọc lại bảng đúng một lần (:391); bảng bị dời thì không ghi vào bảng cũ (:418) |
| `tests/test_rs_ddk_giao_dien.py` | 1 | Dòng đơn: ô C khóa, tự tính từ T/U (:111) |
| `tests/test_rs_kho.py` (:801), `test_rs_he_thong.py` (:1435), `test_da_lam.py` (:260), `test_cachnhap.py` (:283), `test_dong_goi.py` (:184, :284, :314) | lẻ | Ảnh / JSON cũ sau ghi đè trên kho; tên sao lưu tới micro giây; hồ sơ đã làm; bảng cũ thêm cột mới khi lưu; bản chỉ Rà soát |
| `tests/test_tai_lieu_khop_ma.py` | — | Nhãn nút / ô trong tài liệu khớp mã nguồn trang (đọc thẳng file view) |

**Chuyển thành test API (hành vi phải còn):** mọi test về ghi bảng và xung đột (T1-203, T1-204, T1-209, RV-1, RV-3, T1-202 / RV-2 phần báo người dùng), bảng bị dời trên kho, số lời gọi kho khi Lưu, lỗi đọc kho / bảng cụt → mã lỗi + câu tiếng Việt, trạng thái NFD / ngoài danh mục, thêm dòng chép, ô lịch giữ năm trơn, ô diện tích, giới tính giữ giá trị lạ, C của dòng đơn, lý do không xóa (nay phải kiểm ở máy chủ), hẹn ghi sổ nền, danh sách phiên theo Gmail, nhớ đệm tối đa 2 bản. Test thuần Python (`test_ra_soat_core`, `test_so_nen`, `test_toa_do`, `test_review_*`, phần lớp bảng) giữ nguyên.

**Chỉ canh mẹo Streamlit (bỏ, hoặc thay bằng test thành phần Vue):** khóa / id widget không đổi (nửa đầu T1-201), `test_hang_nut_bieu_tuong_ben_phai` (cây phần tử), `test_bo_cuc_keo_khe_va_doi_ben`, `test_bam_o_form_anh_toi_vi_tri` (soi chuỗi JS), `test_t6_108…` (proto của nút), `test_trang_thai_ba_o_rong_het_hang` (soi CSS), `test_loai_dat_dien_tich_nguon_goc_mot_hang` (cây khối), `test_render_html` / `test_render_vua_cua_so_va_lan_chuot` / `test_render_vi_tri_o` (HTML iframe), `test_t2_202…` (kết nối sau nạp lại code), `test_doi_phien_giu_lua_chon_khi_thu_tu_phien_doi` (mẹo khóa — hành vi tự đúng khi chọn theo mã phiên).

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục 4 (dòng 203–243): viết lại toàn bộ phần cách dựng (iframe, `st.html`, khóa widget, `rs_nap`, CSS `st-key-…`); giữ phần hành vi. Mục 9 (dòng 450: kết nối kho của ba trang theo `st.cache_resource`) và mục 10 (dòng 470–471: `nap_lai`, AppTest).
- `docs/HUONG_DAN_SU_DUNG.md`: "Rà soát kết quả OCR" (dòng 302–318), mục 2b "Giao diện web", mục 6 "Khi gặp lỗi" (các dòng của trang), mục 8 Hỏi đáp nhóm *Luồng hồ sơ quét* — chỉ sửa nếu nhãn / vị trí nút / cách tải lại trang (F5) đổi.
- `ui/core/huong_dan.py`: mục "## 5. Rà soát kết quả OCR" (dòng 143–167), câu về ô chọn trong mục 6 (dòng 176), mục 8 lỗi thường gặp, `HOI_DAP` nhóm *Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)* (dòng 385–480) — phải khớp `HUONG_DAN_SU_DUNG.md`.
- `ui/core/ra_soat.py:19` `HUONG_DAN_NGAN` (nội dung nút ?).
- `README.md`: dòng 22 (thành phần "Giao diện web cục bộ — Streamlit…"), dòng 84 (cây `ui/`), dòng 120 (số test, AppTest).
- Khác: `docs/kien-truc.md`, `docs/kho-drive.md` mục 6.4 và 8.10, `docs/loi-thuong-gap.md` mục 7, `docs/bao-tri.md` mục 4, `docs/dong-goi.md` (bản chỉ Rà soát), `docs/cac-buoc.md` mục 6.

**Chỗ tài liệu đang lệch code (ghi theo code):**

- `docs/giao-dien.md` dòng 211 và 230 ghi JPEG cạnh dài **2200 px**, "nhớ 120 ảnh"; code: `SIDE = 1600` (`image_viewer.py:23`), chất lượng 80, nhớ 160 ảnh ở chế độ máy (`images.py:50`), 120 ở chế độ kho.
- `HUONG_DAN_NGAN` (`ra_soat.py:30`) ghi "T/U/V/W một hàng"; code là hai hàng T · U và V · W (`ra_soat.py:284–285`); chú thích `ra_soat.py:282` ghi "cả form 11 hàng", thực tế 12.
- Ghi chú trong `tests/test_tai_lieu_khop_ma.py:457` nói form 26 ô; thực tế 30 ô (dòng đơn 21 ô).

## 12. Thành phần dùng chung trang cần nền móng cung cấp

1. **Trình xem ảnh trang có đánh dấu**: nhận danh sách trang (URL ảnh, nhãn, loại, kích thước, văn bản), phóng / kéo / xoay / chuyển trang / bảng văn bản / mở rộng / toàn màn hình, phương thức "tới ô" nhận `{k, bbox}` hoặc `{k, y}`, nhớ trạng thái theo khóa, phím tắt khi giữ tiêu điểm.
2. **Dịch vụ ảnh trang từ PDF**: endpoint JPEG theo (phiên, mã hồ sơ, file, trang, góc, cạnh) có nhớ đệm máy chủ + HTTP; dùng chung với các trang khác xem hồ sơ quét.
3. **Bố cục hai khối có khe kéo + đổi bên**, nhớ theo trình duyệt, hai khối cao vừa cửa sổ.
4. **Ô nhập**: ô chọn gõ được (có giá trị ngoài danh mục), ô lịch dd/mm/yyyy khoảng năm rộng, nút chọn phân đoạn có màu, nút biểu tượng có tooltip + phím tắt.
5. **Toast, cảnh báo bền** (giữ tới hành động kế), **popover xác nhận**.
6. **Lớp lỗi API**: ánh xạ ngoại lệ → mã HTTP + câu tiếng Việt qua `thong_bao.cau_loi`; quy ước 409 (dữ liệu đã đổi) / 423 (đang bận, file đang mở) / 422 (giá trị sai).
7. **Trạng thái tiến trình dùng chung**: runner, bộ ghi sổ nền, địa bàn đang chọn, kết nối kho theo mốc đăng nhập; quy ước mã phiên bản dữ liệu (mtime / phiên bản Drive) đi kèm mọi yêu cầu ghi.
8. Mảnh "đang chạy: …" của thanh bên (trạng thái runner) để trang biết khi nào Lưu sẽ bị chặn.

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

**Độ lớn: XL** (L nếu hoãn chế độ kho). Lý do: trình xem ảnh tùy biến, form 30 ô với quy tắc giá trị riêng từng loại, hai mô hình chống ghi đè khác nhau (cả file / từng ô), ba việc nền, khoảng 110 test liên quan, và là trang dùng nhiều nhất nên sai lệch nhỏ cũng bị thấy ngay.

**Thứ tự đề xuất:** (1) endpoint ảnh + trình xem ảnh; (2) đọc: phiên → bảng → lọc → hồ sơ / dòng + thanh trạng thái + chip; (3) form + Lưu / Lưu-kế chế độ máy với đủ rào; (4) thêm dòng chép, xóa dòng; (5) bấm ô → ảnh tới ô, tính tọa độ nền, tải trước; (6) ghi sổ nền + câu trạng thái; (7) dòng đơn ĐKĐĐ, khối đã làm; (8) chế độ kho; (9) bản chỉ Rà soát.

**Rủi ro:**

1. Rơi chốt an toàn đang nằm trong file view (mục 9): rào mtime, ghi hai pha trên kho, kiểm bảng còn đúng chỗ, lý do không xóa, rào runner, điều kiện hẹn sổ nền.
2. Viết lại quy tắc giá trị bằng JavaScript làm mất dữ liệu âm thầm (năm sinh trơn, chữ OCR lạ ở ô diện tích, giới tính lạ, so chuỗi NFC) — nên để máy chủ làm, trình duyệt gửi giá trị thô + dòng gốc.
3. Giá trị kỳ vọng trên kho (`_goc`) phải đi-về không đổi kiểu (ngày, số); mtime dạng số thực so bằng nhau tuyệt đối — dễ lệch khi qua JSON.
4. Máy chủ nhiều tiến trình phá khóa ghi, bộ hẹn giờ, runner, địa bàn toàn cục.
5. Quy ước tọa độ: `bbox` theo ảnh đã xoay ở máy chủ; đổi cách xoay / cỡ ảnh là khung đỏ lệch.
6. Tốc độ đổi dòng: hiện đã tối ưu (nhớ JPEG, tải trước hồ sơ kế); bản mới không được chậm hơn.
7. Bộ ghi sổ nền đọc địa bàn **lúc đến giờ chạy** chứ không phải lúc hẹn (`so_nen._chay_script` :32): đổi địa bàn trong 60 giây chờ thì lệnh nền chạy theo địa bàn mới với bảng của địa bàn cũ — khi làm API nên chốt địa bàn ngay lúc hẹn.

**Câu hỏi mở:**

1. Địa bàn: giữ là biến của tiến trình (mọi tab chung) hay thành tham số của từng yêu cầu?
2. Chế độ máy: giữ khóa mức cả file (người khác lưu dòng khác → mình phải ↻) hay chuyển sang so từng ô như kho?
3. Câu trạng thái ghi sổ nền: tự làm mới (hỏi định kỳ) hay giữ "chỉ đổi khi lưu"?
4. Rào "đang có việc chạy" không bắt Bước 4 OCR mới theo đơn vị — giữ nguyên hay sửa cho đúng ý định?
5. Enter trong ô chữ có gửi form (lưu) như `st.form` hiện nay không? Có cần cảnh báo khi đổi dòng mà còn ô gõ dở?
6. Người khác sửa bảng trên kho hiện chậm tới 60 giây mới thấy — có cần nhanh hơn?
7. Bản chỉ Rà soát OCR có tiếp tục phát hành ở giao diện mới không?
8. Có sửa luôn lỗi nhỏ khung đỏ khi xoay tay 180° không?

---

# Sổ theo dõi — đặc tả chuyển đổi (commit 958c9c2)

> Phạm vi: `ui/views/4_so_theo_doi.py` và mọi thứ trang gọi. Khóa dòng là cột `Mã tờ-thửa`.

## 1. Mục đích trang và ai dùng

Cán bộ điều tra nhập kết quả thực địa vào sổ theo dõi của địa bàn (`THEO_DOI_GCN.xlsx` hoặc Google Sheet trên kho): lọc / tìm thửa, sửa các cột nhập tay ngay trên bảng rồi lưu, thay cho việc mở Excel. Trang cũng là nơi xem thửa nào đã nộp hồ sơ GCN / đơn đăng ký và mở nhanh bộ hồ sơ của một thửa. Sổ dùng chung mọi phiên, mọi thôn của địa bàn, gần 29 nghìn dòng ở địa bàn lớn nhất hiện nay.

## 2. File nguồn

| File | Số dòng | Vai trò | Dùng lại / viết lại |
|---|---|---|---|
| `ui/views/4_so_theo_doi.py` | 333 | Trang: nạp sổ, hàng lọc, bảng sửa ô, phân trang, đệm ô chưa lưu, lưu, mở hồ sơ | **Viết lại**. Logic cần tách — xem dưới bảng |
| `ui/core/tracker_io.py` | 260 | Đọc / ghi sổ: `load` (:83), `load_kho` (:235), `cac_sheet` (:74), `khoa_tim` (:30), `khop_loc_nop` (:50), `check_rules` (:63), `cot_thieu` (:57), `diff` (:116), `gop_sua` (:130), `doi_ngoai` (:148), `validate` (:155), `apply_changes` (:173), `apply_changes_kho` (:250), `so_kho_nho` (:222) | **Dùng lại nguyên** (không import streamlit). `gop_sua` / `diff` phục vụ bảng sửa theo vị trí — có thể thôi dùng khi trình duyệt gửi thẳng `{khóa: {cột: (gốc, mới)}}` |
| `scripts/2_gcn_tracker.py` | 850 | Định nghĩa cột (:70–97), dropdown (:101), `mo_so` (:437), `dat_o` (:452), `luu_so` (:459), `dau_so` (:316), `SoDaDoi` (:312), `cot_sheets` (:684), `mo_so_kho` (:697) | Lõi |
| `ui/core/kho_ui.py` | 1131 | `moc_dang_nhap` (:246), `nho` (:226), `lam_moi` (:100) | Dùng lại |
| `ui/core/paths.py` | 341 | `tracker_path` (:307), `thu_muc_ho_so` (:263), `mo_thu_muc` (:277) | Dùng lại |
| `ui/core/runner.py`, `ui/core/thong_bao.py` | 153, 104 | rào Bước 2 đang chạy; câu lỗi | Dùng lại |
| `scripts/kho/bang.py` | 584 | `upsert_theo_khoa` (:157), `KetQua` (:60) | Lõi |

**Logic trong file view cần tách ra máy chủ:** lọc + tìm + phân trang (`:160–175`); `_url_mo` (:206) và khối mở thư mục hồ sơ (`:28–41`); chuỗi rào khi lưu chế độ máy (`:310–333`: ô bị sửa ngoài → Bước 2 đang chạy → tách thửa không còn trong sổ → ghi); dựng kết quả lưu (`:274–287`); kiểm quy tắc trên dòng đã phủ thay đổi (`:290–297`); danh sách cột ẩn sẵn `AN_MAC_DINH` (:111) và nhãn sheet `TEN_SHEET` (:24).

## 3. Bố cục và thành phần, từ trên xuống

### 3.0 Dừng sớm

| Điều kiện | Thông báo nguyên văn |
|---|---|
| Máy: chưa có file sổ | `Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.` |
| Kho: chưa có sổ | `Chưa có sổ theo dõi trên kho. Chạy Bước 2 ở trang Chạy bước Excel.` |
| Kho: sổ còn là file .xlsx | `Sổ theo dõi trên kho còn là file .xlsx — chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây.` |
| Kho: lỗi kết nối / tìm sổ / đọc Sheet | `Không đọc được sổ trên kho Drive: <câu lỗi> — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên.` |
| Máy: sổ mất sheet `THEO DÕI` | `Sổ <tên file> không có sheet "THEO DÕI" (đã đổi tên hoặc xóa trong Excel?) — mở bằng Excel đặt lại tên sheet "THEO DÕI" (hoặc lấy bản trong theo_doi/sao_luu/) rồi tải lại trang (F5).` (`tracker_io.load` :95) |

### 3.1 Cảnh báo cấu trúc cũ (:133)

Sổ thiếu cột của cấu trúc hiện hành → `Sổ còn cấu trúc cũ, chưa có cột <danh sách> — chạy Bước 2 một lần (trang Chạy bước Excel[, bằng tài khoản kho]) để chuyển sổ sang cấu trúc mới; tới lúc đó các cột này để trống, không sửa được.` Các cột đó vẫn hiện nhưng trống và khóa.

### 3.2 Khung kết quả lần lưu trước (:136, :274–287)

Hiện phía trên hàng lọc, **giữ tới khi người dùng sửa tiếp** (có thay đổi mới thì bỏ):

- `Đã lưu N thửa lên Google Sheet.` (kho) / `Đã lưu N thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn).` (máy)
- mỗi ô trùng (kho): `<Mã tờ-thửa> — "<cột>": <lý do>[ (trên Sheet giờ là "<giá trị>")] — không ghi đè, xem lại rồi sửa nếu cần.`
- `Không còn trong sổ (ai đó đã xóa dòng?): <các Mã tờ-thửa>`
- các cảnh báo của lớp bảng (kho).

### 3.3 Hàng lọc (một hàng, tỉ lệ 1,1 : 1 : 1 : 2 : 1,3 : 0,3; :139–159)

| Thứ tự | Nhãn | Kiểu | Chi tiết |
|---|---|---|---|
| 1 | `Sheet` | ô chọn một | **Chỉ chế độ máy và chỉ khi sổ có sheet `HỒ SƠ OCR`**. Mục: `Thửa phân loại` (= sheet `THEO DÕI`), `Hồ sơ OCR` (= sheet `HỒ SƠ OCR`). Tooltip: `Thửa phân loại = sheet THEO DÕI (bảng phân loại Bước 1); Hồ sơ OCR = sheet HỒ SƠ OCR (thửa có hồ sơ GCN/GT mà bảng phân loại không có — Bước 5 thêm, Ghi chú ghi khác biệt)` |
| 2 | `Hồ sơ GCN/GT` | ô chọn một | `(tất cả)` / `Đã nộp` / `Chưa nộp`. Tooltip: `Đã nộp = có mã ở cột Hồ sơ GCN/GT hoặc Đã thu GCN = "Đã thu GCN"` |
| 3 | `Đơn ĐKĐĐ` | ô chọn một | như trên. Tooltip: `Đã nộp = có mã ở cột Đơn ĐKĐĐ hoặc Đã thu CCCD = "Đã thu CCCD"` |
| 4 | `Tìm Mã tờ-thửa / chủ / mã hồ sơ` | ô chữ | Tooltip: `Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ. Không cần gõ dấu; dấu gộp hay dấu rời đều khớp`. Khớp chuỗi con, không phân biệt dấu và hoa thường |
| 5 | `Chỉ dòng có cảnh báo` | ô tích | Chỉ dòng có cột `Kiểm tra` khác rỗng |
| 6 (góc phải) | biểu tượng mở tab mới — **chỉ kho** | liên kết | Tooltip: `Mở Google Sheet <đường dẫn sổ> trên kho (lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet)` → `https://docs.google.com/spreadsheets/d/<id>/edit` |
| 7 (góc phải) | biểu tượng mũi tên vòng | nút | Tooltip: `Đọc lại sổ từ file; bỏ các ô chưa lưu` (kho: `Đọc lại sổ trên kho; bỏ các ô chưa lưu`). Đọc lại sổ, **bỏ đệm ô chưa lưu**, bỏ khung kết quả |

Đổi sheet, bộ lọc, ô Tìm hoặc ô tích → về trang 1. Lọc áp trên **giá trị đã lưu trong sổ**, không trên ô đang sửa chưa lưu.

### 3.4 Dòng "còn thửa chưa lưu" (:271)

Ngay trên bảng khi đệm còn ô: `Còn n thửa chưa lưu — đổi lọc, ô Tìm hay trang vẫn giữ; bấm "Lưu vào sổ theo dõi" dưới bảng để ghi, "↻ Đọc lại" để bỏ.`

### 3.5 Bảng (:224–268)

- **Số dòng:** mọi thửa của sheet đang chọn; địa bàn lớn nhất hiện có 28.631 dòng ở `THEO DÕI` và vài trăm dòng ở `HỒ SƠ OCR`. Hiện 500 dòng mỗi trang (`PAGE` :15) sau khi lọc.
- **Số cột:** 30 = cột `Mở hồ sơ` + 29 cột của sổ (`T.ALL_COLUMNS`, `2_gcn_tracker.py:97`).
- **Chiều cao:** lấp hết khung nhìn tới thanh phân trang — `max(320px, 100vh − 200px)`.
- **Không thêm / xóa dòng** trên trang.

| Nhóm | Cột (đúng thứ tự) | Sửa được? | Ẩn sẵn |
|---|---|---|---|
| Liên kết | `Mở hồ sơ` — ghim đầu bảng, hẹp, ô hiện chữ `Mở`; dòng không có mã hồ sơ thì ô trống. Tooltip cột: `Bấm để mở bộ hồ sơ của dòng (theo mã ở Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ): ` + máy `thư mục dot/<phiên>/ho_so/<mã> trong Explorer` / kho `thư mục hồ sơ trên Drive` | không; không thuộc sổ | |
| Từ Bước 1 (xanh trong file Excel) | `STT`, `Mã tờ-thửa`, `Xã 2 cấp`, `Xã 3 cấp`, `Số tờ bản đồ`, `Số thứ tự thửa đất`, `Số tờ bản đồ (3 cấp)`, `Số thứ tự thửa đất (3 cấp)`, `Loại đất`, `Mã loại đất`, `Diện tích`, `Thông tin chủ`, `Địa chỉ thửa đất chi tiết`, `Sheet nguồn` | **khóa** | `Loại đất`, `Sheet nguồn` |
| Nhập tay (vàng trong file Excel) — ô chữ | `Chủ sử dụng xác minh`, `Lý do chưa thu`, `Tên file CCCD`, `Tên file GCN`, `Hồ sơ GCN/GT`, `Phiên GCN/GT`, `Đơn ĐKĐĐ`, `Phiên ĐKĐĐ`, `Ghi chú` | **sửa được** | `Chủ sử dụng xác minh`, `Phiên GCN/GT`, `Phiên ĐKĐĐ` |
| Nhập tay — ô chọn (để trống được) | `Xác minh chủ`: `Chưa xác minh`, `Đã xác minh` · `Tình trạng cấp GCN`: `Chưa xác minh`, `Đã cấp`, `Chưa cấp` · `Tình trạng giấy`: `Chưa rõ`, `Còn giữ`, `Báo mất`, `Hư hỏng` · `Đã thu CCCD`: `Chưa`, `Đã thu CCCD` · `Đã thu GCN`: `Chưa`, `Đã thu GCN`, `Không áp dụng` | **sửa được** | `Tình trạng cấp GCN` |
| Tính | `Kiểm tra` — tính lại bằng `tracker_io.check_rules` lúc nạp (không đọc công thức trong file) | **khóa** | |

Thứ tự cột nhập tay thật trong sổ (`MANUAL_COLUMNS`, `2_gcn_tracker.py:80`): `Chủ sử dụng xác minh`, `Xác minh chủ`, `Tình trạng cấp GCN`, `Tình trạng giấy`, `Đã thu CCCD`, `Đã thu GCN`, `Lý do chưa thu`, `Tên file CCCD`, `Tên file GCN`, `Hồ sơ GCN/GT`, `Phiên GCN/GT`, `Đơn ĐKĐĐ`, `Phiên ĐKĐĐ`, `Ghi chú`.

Sáu cột ẩn sẵn (`AN_MAC_DINH` :111) vẫn có trong bảng; người dùng bật lại ở menu hiện / ẩn cột trên thanh công cụ của bảng (chỉ ẩn trên trang, file vẫn đủ cột). Cột nhập tay mà sổ cấu trúc cũ chưa có → khóa. Bảng trên trang **không tô màu** xanh / vàng.

Thanh công cụ có sẵn của bảng Streamlit (không do trang viết nhưng người dùng đang có — liệt kê theo tính năng chuẩn của `st.data_editor`, chưa kiểm trên bản chạy): hiện / ẩn cột, sắp xếp theo cột (trong 500 dòng của trang), tìm trong bảng, tải CSV, phóng toàn màn hình — xem câu hỏi mở.

Ô đang sửa chưa lưu được **phủ lên** dòng hiển thị (kể cả sau khi đổi lọc / trang rồi quay lại).

### 3.6 Thanh phân trang dưới bảng (`_thanh_trang` :182)

Một hàng: bên trái (chỉ khi hơn một trang) nút `Trang đầu`, `Trang trước` (khóa ở trang 1), ô chọn `Trang p / n`, nút `Trang sau`, `Trang cuối` (khóa ở trang cuối) — bốn nút chỉ có biểu tượng, tên ở tooltip; bên phải chữ nhỏ `Dòng a–b / N` (N = số dòng khớp lọc, nhóm nghìn bằng dấu cách: `28 631`) hoặc `Không có dòng nào khớp bộ lọc.` Trang vượt quá số trang (lọc bớt dòng) → trang cuối.

### 3.7 Khối lưu (chỉ khi có ô chưa lưu, :288–298)

1. `n thửa có thay đổi chưa lưu: <tối đa 10 Mã tờ-thửa>[ …]`
2. Mỗi thửa có thay đổi vi phạm quy tắc (tính trên dòng **đã phủ thay đổi**): cảnh báo `<Mã tờ-thửa>: <câu>` — ba câu của `check_rules` (:63): `Chưa cấp GCN → Đã thu GCN phải là Không áp dụng`; `Báo mất: ghi lý do chưa thu, không đánh Không áp dụng`; `Đã xác minh nhưng trống chủ sử dụng`. **Chỉ cảnh báo, không chặn lưu.**
3. Lỗi kiểm giá trị (`validate` :155): `<Mã tờ-thửa>: cột "<cột>" không được sửa trên web`; `<Mã tờ-thửa>: "<cột>" phải là một trong [<danh sách>]`. **Có lỗi → nút Lưu khóa.**
4. Nút chính `Lưu vào sổ theo dõi`.

### 3.8 Mở hồ sơ (:28–41, :206–220)

Chọn mã theo thứ tự ưu tiên: cột `Hồ sơ GCN/GT` + `Phiên GCN/GT`, không có thì `Đơn ĐKĐĐ` + `Phiên ĐKĐĐ`.

- **Máy:** ô là liên kết `?mo_ho_so=<mã>&phien=<phiên>` mở **tab mới**; tab đó tìm thư mục `dot/<phiên>/ho_so/<Mã>/` (phiên trống / sai → tìm trong mọi phiên của địa bàn, `paths.thu_muc_ho_so` :263), mở bằng trình quản lý file **của máy đang chạy máy chủ** (`explorer` / `open` / `xdg-open`), báo `Đã mở thư mục hồ sơ <mã> (phiên <phiên>) trong Explorer — tab này tự đóng, không đóng thì đóng tay.` rồi tự đóng tab sau 1,5 giây. Không thấy → `Không thấy thư mục hồ sơ <mã>[ trong phiên <phiên>] trên máy này (dot/<phiên>/ho_so/): hồ sơ chưa OCR, đã dời / xóa, hoặc mã gõ tay trong sổ sai — kiểm lại mã ở cột Hồ sơ GCN/GT / Đơn ĐKĐĐ.`
- **Kho:** liên kết thẳng tới thư mục hồ sơ trên Drive (`https://drive.google.com/drive/folders/<id>`); không thấy (phiên trống, mã gõ tay) → trang tìm kiếm Drive theo mã (`https://drive.google.com/drive/search?q=<mã>`).

Trang không có hộp thoại, không có tab, không có phím tắt riêng.

## 4. Trạng thái

### 4.1 `session_state`

| Khóa | Nội dung | Ở mô hình mới |
|---|---|---|
| `so_sua_cho` | `{sổ: {Mã tờ-thửa: {cột: (giá trị lúc bắt đầu sửa, giá trị mới)}}}` — **đệm ô chưa lưu**; "sổ" = ID Sheet (kho) hoặc `<đường dẫn>::<sheet>` (máy) | trạng thái trình duyệt, khóa theo Mã tờ-thửa; gửi nguyên cấu trúc khi Lưu |
| `so_nap` | bộ đếm Lưu / ↻ (nằm trong khóa bảng để bảng vẽ mới) | bỏ |
| `so_bang_truoc` | (bộ đếm, khóa bảng, Mã tờ-thửa theo vị trí dòng) của bảng lượt trước — để cứu ô vừa sửa khi tập dòng đổi | bỏ (bảng mới sửa theo khóa, không theo vị trí) |
| `so_trang`, `so_loc_truoc` | trang đang xem; bộ lọc lượt trước (đổi → trang 1) | trạng thái trình duyệt / tham số API |
| `so_sheet`, `so_loc_gcn`, `so_loc_don`, ô Tìm, ô tích | lựa chọn lọc | trạng thái trình duyệt / tham số API |
| `so_theo_doi_bao` | kết quả lần lưu trước | trạng thái trình duyệt, từ phản hồi API |
| tham số URL `mo_ho_so`, `phien` | yêu cầu mở thư mục của tab mới | bỏ; thay bằng lời gọi API |

Cột ẩn / hiện do người dùng bật tắt không được trang lưu ở đâu; bảng lại được vẽ mới (khóa mới) mỗi lần đổi lọc / trang / lưu nên nhiều khả năng lựa chọn đó mất theo (chưa kiểm trên bản chạy) — bản mới nên nhớ theo trình duyệt.

### 4.2 Nhớ đệm

| Hàm (dòng) | Khóa | Giới hạn | Vô hiệu khi |
|---|---|---|---|
| `_load` (:95) | đường dẫn sổ, mtime, sheet | 2 bản | mtime đổi (Bước 2, Bước 5, ghi sổ nền, Excel); Lưu; ↻ |
| `_cac_sheet` (:91) | đường dẫn, mtime | 4 | mtime đổi |
| `_load_kho` (:64) | ID Sheet, phiên bản Drive | 2 bản, 10 phút | phiên bản đổi; Lưu; ↻ |
| `tracker_io.so_kho_nho` (:222) | (`so_kho`, địa bàn, mốc đăng nhập) | **15 giây** | Lưu, ↻, Bước 2 chạy xong (`kho_ui.lam_moi_sau_viec`) — sửa của người khác hiện chậm tối đa 15 giây |
| `_ket_noi` (:58) | mốc đăng nhập, `id(lớp Kho)` | 30 phút | đăng nhập lại / đổi Gmail |
| `_thu_muc_ho_so_kho` (:50) | địa bàn, phiên | 10 phút | — |

Loader trả kèm **khóa tìm không dấu tính sẵn** cho từng dòng (`khoa_tim` :30) — gõ ô Tìm không tính lại.

Ở mô hình mới: nhớ đệm máy chủ theo (đường dẫn, mtime, sheet) / (ID, phiên bản); mỗi phản hồi đọc trả mã phiên bản.

### 4.3 Trạng thái tiến trình máy chủ

`tracker_io._KHOA_GHI` (:167 — khóa luồng cho mọi lần ghi sổ từ trang), runner (rào Bước 2), bộ nhớ `kho_ui`, địa bàn đang chọn. Ngoài trang còn hai nơi khác ghi cùng file sổ: Bước 2 / Bước 5 chạy qua runner hoặc dòng lệnh, và **bộ ghi sổ nền của trang Rà soát** (tiến trình con riêng) — đều kiểm dấu sổ trước khi ghi.

### 4.4 Dữ liệu chờ

Đệm ô chưa lưu sống trong tab trình duyệt: giữ qua đổi lọc, gõ Tìm, đổi trang, sổ bị ghi ngoài, phiên bản Sheet đổi; mất khi Lưu xong, ↻, đóng / tải lại trang. Ô sửa về đúng giá trị đang có trong sổ → tự rời đệm. Lưu ghi **cả đệm**, kể cả thửa đang bị lọc khuất.

## 5. Thao tác → hàm → API

| Hành động | Hàm Python đang gọi (file:dòng) | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang: cấu hình bảng | `tracker_io.cac_sheet` (:74), hằng `T.ALL_COLUMNS`, `T.MANUAL_COLUMNS`, `T.DROPDOWNS`, `AN_MAC_DINH`; kho `tracker_io.so_kho_nho` (:222) | đọc `data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx` (tên sheet) / thông tin file trên kho | `GET /api/so-theo-doi/cau-hinh` → `{che_do, sheets: [{ma, nhan}], cot: [{ten, sua, lua_chon?, an_san, thieu}], link_sheet?}` |
| Đọc sổ + lọc + tìm + trang | `tracker_io.load` (:83) / `load_kho` (:235), `khoa_tim` (:30), `khop_loc_nop` (:50), `config.khong_dau` (`scripts/config.py:150`), `_url_mo` (`4_so_theo_doi.py:206`) | đọc sheet `THEO DÕI` hoặc `HỒ SƠ OCR` của file sổ / Google Sheet | `GET /api/so-theo-doi/dong?sheet=&gcn=&don=&tim=&canh_bao=&trang=` → `{phien_ban, tong, so_khop, trang, so_trang, thieu_cot[], dong: [{…29 cột…, co_ho_so}]}` |
| Sửa ô | `tracker_io.gop_sua` (:130), `diff` (:116) | — | phía trình duyệt (đệm theo Mã tờ-thửa, nhớ giá trị lúc bắt đầu sửa) |
| Kiểm quy tắc + giá trị trước khi lưu | `tracker_io.check_rules` (:63), `validate` (:155) | — | làm ở trình duyệt theo `cau-hinh` để báo ngay; máy chủ kiểm lại khi lưu |
| `Lưu vào sổ theo dõi` — máy | `tracker_io.doi_ngoai` (:148) → rào runner → `tracker_io.apply_changes` (:173) → `T.mo_so` / `dat_o` / `luu_so` (`2_gcn_tracker.py:437–473`) | ghi file sổ qua `THEO_DOI_GCN.<ngẫu nhiên>.tmp` + `os.replace`; sao lưu `theo_doi/sao_luu/THEO_DOI_GCN_<giờ tới micro giây>.xlsx` | `POST /api/so-theo-doi/luu` vào `{sheet, thay_doi: {Mã tờ-thửa: {cột: {goc, moi}}}}` → 200 `{ghi_may, khong_co[]}`; 409 `{doi_ngoai: [[thửa, cột]…]}` hoặc sổ vừa bị ghi nơi khác; 423 Bước 2 đang chạy / file đang mở; 422 giá trị sai |
| `Lưu vào sổ theo dõi` — kho | `tracker_io.apply_changes_kho` (:250) → `Bang.upsert_theo_khoa` (`scripts/kho/bang.py:157`) | ghi Google Sheet tab `THEO DÕI` + tab `_NHAT_KY` | cùng endpoint → 200 `{ghi[], xung_dot[], khong_co[], canh_bao[]}` |
| ↻ Đọc lại | `_doc_lai` (`4_so_theo_doi.py:123`): `.clear()`, `tracker_io.quen_so_kho` (:230) | — | `POST /api/so-theo-doi/doc-lai`; trình duyệt bỏ đệm và khung kết quả |
| Mở hồ sơ — máy | `paths.thu_muc_ho_so` (`paths.py:263`), `paths.mo_thu_muc` (:277) | đọc cây `dot/*/ho_so/` ; mở Explorer trên máy chủ | `POST /api/so-theo-doi/mo-ho-so` vào `{ma, phien}` → `{da_mo, thu_muc}` hoặc 404 kèm câu |
| Mở hồ sơ — kho | `_thu_muc_ho_so_kho` (`4_so_theo_doi.py:50`), `ingest.ten_thu_muc_ho_so` | liệt kê `<địa bàn>/dot/<phiên>/ho_so` trên kho | `GET /api/so-theo-doi/link-ho-so?ma=&phien=` → `{url}` (hoặc trả sẵn trong từng dòng) |
| Mở Google Sheet (kho) | liên kết tĩnh | — | URL nằm trong `cau-hinh` |

Trang không hiện ảnh hồ sơ.

## 6. Việc chạy lâu / chạy nền

Trang không khởi chạy việc nền nào và không tự làm mới định kỳ. Việc nặng nhất là nạp sổ (khoảng 7 giây cho 28 nghìn dòng theo ghi chú ở `so_nen.py:26`) — hiện có vòng chờ `Đang đọc sổ…` / `Đang đọc sổ trên kho…` / `Đang kết nối kho Drive…`. Ghi sổ chế độ máy cũng nạp lại cả file trong khóa (không đo; nạp đủ định dạng để ghi lại nên có thể lâu hơn lần đọc) — endpoint Lưu cần thời hạn chờ đủ dài và trình duyệt phải hiện trạng thái "đang lưu".

Sổ có thể đổi dưới chân trang bởi: Bước 2, Bước 5, bộ ghi sổ nền của trang Rà soát, Excel, máy khác trên kho. Trang chỉ thấy khi vẽ lại (mtime mới → đọc lại; kho: tối đa 15 giây + phiên bản mới); đệm ô chưa lưu không bị ảnh hưởng.

## 7. Khác biệt theo chế độ

| Chế độ | Khác gì |
|---|---|
| **Kho Drive** (`tracker_io.tren_kho()` :203) | Sổ là Google Sheet; chỉ sheet `THEO DÕI` (không ô chọn Sheet — Bước 5 trên kho chưa ghi sổ); có nút ↗ mở Google Sheet; không sao lưu (Lịch sử phiên bản + tab `_NHAT_KY`, việc `so_theo_doi`); lưu kèm giá trị lúc **bắt đầu sửa** từng ô — ô người khác vừa sửa không bị đè mà báo trùng; **lưu được cả khi Bước 2 đang chạy** (không có rào runner); thửa không còn trong sổ → `khong_co`; cột Mở hồ sơ là liên kết Drive; lỗi lưu: `Không lưu được lên kho: <câu lỗi> (thay đổi vẫn còn trên bảng)` |
| **Máy** | File xlsx; có ô chọn Sheet khi sổ có `HỒ SƠ OCR`; sao lưu trước mỗi lần ghi; chuỗi rào ở mục 9; Mở hồ sơ mở Explorer trên máy chủ |
| **Bản phát hành** (`BAN_PHAT_HANH`) | Không rẽ nhánh riêng; mặc định chế độ kho |
| **Bản chỉ Rà soát** (`CHI_RA_SOAT`) | Không có trang này |
| **Đang có việc chạy** | Chế độ máy: runner đang chạy và tham số có chuỗi `2_gcn_tracker` → Lưu bị chặn `Bước 2 đang chạy trên sổ này, chờ xong.` Việc khác (kể cả Bước 5 đang ghi sổ) không bị rào này chặn — dựa vào dấu sổ (`SoDaDoi`) |
| **Nhiều tab, chế độ máy** | Ghi lần lượt qua `tracker_io._KHOA_GHI`; mỗi lần ghi **nạp lại sổ mới nhất trong khóa** rồi chỉ đặt các ô trong đệm → hai tab sửa hai thửa đều vào sổ. Ngay trước khi đổi tên file so dấu sổ (mtime ns, cỡ, số inode) với lúc nạp — khác → `SoDaDoi`, không ghi |
| **Sổ bị ghi ngoài giữa lúc sửa (máy)** | Chỉ chặn khi **đúng ô đang sửa** đã đổi khác giá trị lúc bắt đầu sửa (`doi_ngoai`); ô khác đổi (Bước 2 ghi cột máy, thêm thửa) thì vẫn lưu |
| **Nhiều người, kho** | So từng ô với giá trị lúc bắt đầu sửa; trùng → không đè, báo kèm giá trị hiện có trên Sheet |
| **Đổi địa bàn ở tab khác** | Như trang Rà soát: `ui/app.py:582` bỏ cú bấm của lượt đó — cần rào tương đương ở API |

## 8. Chỗ đang phải lách Streamlit

| Lách hiện tại | Ở đâu | Sang Vue |
|---|---|---|
| Bảng sửa ô báo thay đổi **theo vị trí dòng** → khóa bảng phải gồm bộ đếm + băm các Mã tờ-thửa đang hiện; đổi tập dòng là bảng mới | `:227–229` | Sửa theo khóa dòng; không cần băm |
| Nhớ bảng lượt trước để cứu ô vừa sửa khi tập dòng đổi đúng lượt đó | `:230–241`, `:267` | Không cần |
| Không phân trang phía máy chủ → tự cắt 500 dòng, thanh phân trang tự vẽ, đọc trang từ `session_state` trước khi vẽ bảng, nút đổi trang qua callback | `:165–201` | Phân trang hoặc cuộn ảo thật |
| Ẩn cột bằng cách gán thẳng `'hidden'` vào dict cấu hình cột | `:256–257` | Thuộc tính của bảng |
| CSS chọn bảng theo tiền tố khóa để bảng cao hết khung nhìn | `:261–265` | Bố cục flex |
| Ô liên kết + tham số URL + tab mới + tự đóng tab để mở thư mục (bảng không có nút từng dòng, trình duyệt không mở được thư mục máy) | `:28–41`, `:206–220`, `:245` | Nút trong dòng gọi API |
| Cột liên kết phải là `''` thay vì `None` (cột toàn None hiện chữ "None") | `:220` | Hết |
| Câu "Đã lưu" phải đi qua `session_state` vì `st.rerun()` nuốt | `:308`, `:322–323` | Hiện ngay |
| Giá trị ô Sheet đọc từ `session_state` trước khi nạp dữ liệu, ô vẽ sau | `:104–105`, `:142` | Tham số API |
| Bảng không tô màu cột, không có nút từng dòng | — | Có thể tô xanh / vàng như file Excel (tùy quyết định) |

**Hành vi PHẢI giữ nguyên:**

1. Ô đã sửa chưa lưu không mất khi đổi lọc, gõ Tìm, đổi trang, sổ bị ghi ngoài, phiên bản Sheet đổi; luôn có dòng nhắc "Còn n thửa chưa lưu".
2. Lưu ghi cả đệm (kể cả thửa đang khuất); ↻ Đọc lại bỏ đệm.
3. Chỉ 14 cột nhập tay sửa được; cột từ Bước 1, `STT`, `Kiểm tra` khóa; cột sổ chưa có thì khóa.
4. Ô chọn chỉ nhận giá trị trong danh sách (hoặc trống).
5. Tìm không dấu, dấu gộp / dấu rời đều khớp; lọc "Đã nộp" theo đúng hai điều kiện "có mã **hoặc** ô Đã thu".
6. Đổi lọc → trang 1; câu `Dòng a–b / N` với N là số dòng khớp lọc.
7. Sáu cột ẩn sẵn, bật lại được.
8. Kết quả lưu ở lại tới khi sửa tiếp; không bao giờ ghi đè ô người khác vừa sửa.
9. Mọi câu thông báo ở mục 3 và 9.

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

**Trước khi lưu:**

- `validate` (:155): cột ngoài `MANUAL_COLUMNS` → lỗi; giá trị ô chọn khác rỗng mà ngoài danh sách → lỗi; có lỗi thì nút khóa. `apply_changes` / `apply_changes_kho` kiểm lại và ném `ValueError`.
- `check_rules` (:63): ba quy tắc — chỉ cảnh báo.
- Giá trị so và ghi dạng NFC, cắt khoảng trắng hai đầu (`_s` :22); ô ghi `''` → ô trống; cột `Hồ sơ GCN/GT`, `Đơn ĐKĐĐ` ghi dạng chữ (giữ số 0 đầu).

**Chuỗi rào khi bấm Lưu, chế độ máy (đúng thứ tự, :310–333):**

1. Ô trong đệm đã bị ghi ngoài (`doi_ngoai`) → `File đã bị sửa ngoài (Excel?) sau khi nạp: <thửa> "<cột>", …[ …] — bấm ↻ Đọc lại rồi sửa lại.` (tối đa 10 ô), không ghi.
2. Bước 2 đang chạy → `Bước 2 đang chạy trên sổ này, chờ xong.`
3. Thửa trong đệm không còn trong sổ (bị xóa / đổi mã trong Excel) → **ghi các thửa còn lại**, bỏ đệm, báo `Không còn trong sổ (ai đó đã xóa dòng?): …`.
4. `apply_changes(path, thay_doi, sheet=…)`: trong khóa — nạp sổ, kiểm khóa, đặt ô, sao lưu, ghi file tạm, so dấu sổ, `os.replace`.

**Lỗi khi ghi (đều giữ đệm):**

| Lỗi | Câu |
|---|---|
| `PermissionError` | `Không ghi được: file đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).` |
| `SoDaDoi` | `Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại (thay đổi vẫn còn trên bảng).` |
| `KeyError` / `ValueError` | `Không lưu được: <câu> (chưa ghi gì; thay đổi vẫn còn trên bảng).` — câu gốc: `Dòng có Mã tờ-thửa trống trong sổ (gõ tay dưới bảng trong Excel?) không lưu được — điền Mã tờ-thửa cho dòng đó bằng Excel, hoặc bỏ sửa ở dòng đó ("↻ Đọc lại")`; `Không có thửa "<mã>" trong sổ theo dõi — sổ vừa bị sửa ngoài? Bấm "↻ Đọc lại" rồi sửa lại` |
| `OSError` khác | `Không ghi được sổ: <câu> — thay đổi vẫn còn trên bảng, bấm Lưu lại.` |
| Kho: lỗi kho / `ValueError` | `Không lưu được lên kho: <câu> (thay đổi vẫn còn trên bảng)` |

**Kho:** `apply_changes_kho(b, t, thay_doi, goc)` — `goc` = giá trị lúc bắt đầu sửa của **đúng các ô đang ghi**; chỉ ghi các cột có thay đổi; kết quả `ghi` (cặp khóa–cột), `xung_dot` (lý do `đã được sửa ở trình duyệt`, kèm `hien_tai`), `khong_co`, `canh_bao`. Sau khi lưu: bỏ nhớ sổ, bỏ đệm (kể cả ô bị trùng — người dùng xem cảnh báo rồi sửa lại).

**Khác:** dòng trống hoàn toàn bị bỏ khi đọc; `Kiểm tra` tính lại ở máy chủ (có thể khác công thức trong file với ô gõ dấu rời — chấp nhận); không có xóa / thêm dòng; không có hộp xác nhận trước khi ghi (đã có sao lưu / nhật ký).

## 10. Test hiện có

| File | Số test | Canh gì |
|---|---|---|
| `tests/test_rs_so_theo_doi.py` | 38 | Đệm sửa (`gop_sua`, `doi_ngoai`); phân trang + về trang 1 khi lọc; lọc Đã nộp / Chưa nộp; ô chọn Sheet xem và lưu đúng sheet; cột Mở hồ sơ (máy: tab mới mở thư mục; kho: liên kết Drive); sáu cột ẩn vẫn có trong bảng; ô sửa không mất khi gõ Tìm / đổi lọc / mtime đổi / phiên bản Sheet đổi (T1-101, T1-102, T1-107); ↻ bỏ đệm; ô bị ghi ngoài thì báo, không đè; kho lưu kèm giá trị lúc bắt đầu sửa; thông báo sau lưu (T1-103, T2-303); rào Bước 2 đang chạy; `PermissionError` giữ sửa; hai tab lưu cùng lúc (T1-108, T4-103); sổ bị ghi ngoài lúc lưu (`SoDaDoi`); Bước 2 không đè bản vừa lưu / dừng khi sổ đổi mãi / giữ cột vàng (T1-106, T4-108); Bước 2 bị dừng giữa chừng; dòng khóa trống (T1-105, T2-312); mất sheet THEO DÕI (T1-109); lỗi kho không traceback (T2-209, T5-201); kết nối mới sau nạp lại code (T2-202); thêm thửa cùng lượt với ô vừa sửa (RV-4); thửa đã bị xóa khỏi sổ (RV-5); nhớ đệm tối đa 2 bản |
| `tests/test_so_theo_doi_kho.py` | 8 | Bước 2 ghi Sheet giữ phần người sửa; chuyển sổ xlsx cũ thành Sheet; trang đọc / lưu kèm giá trị lúc nạp; nâng cấu trúc Sheet cũ; Bước 3 trên kho; trang chế độ kho; việc nền siết khóa tiêu đề |
| `tests/test_tracker_io.py` | 7 | Đọc – so – ghi, sổ cấu trúc cũ, cột thiếu, NFC |
| `tests/test_ui_pages.py` | 2 liên quan | "Chưa có sổ theo dõi"; `test_tracker_page_with_fake_tracker` (:829 — câu `Dòng 1–1 / 1`) |
| `tests/test_rs_giao_dien.py` | 3 | Đăng nhập lại / đổi Gmail thì trang dùng kết nối mới (:293, :309); lỗi kho giữa lượt nạp lại vẫn là câu lỗi (:746) |
| `tests/test_nfc.py` | 2 | `test_so_theo_doi_tim_khong_dau_nfd` (:429), `test_tracker_io_so_nfd` (:231) |
| `tests/test_hieu_nang_kho_ui.py` | 2 | Sửa ô không gọi kho trong 15 giây, Lưu bỏ nhớ (:367); đổi thôn không đọc lại sổ (:455) |
| `tests/test_rs_ra_soat_ocr.py` | 2 | Nhãn nút ↻ Đọc lại của Sổ (:1168); không nói "cột xanh / vàng" trên trang (:1189) |
| `tests/test_rs_he_thong.py` (:441), `test_rs_cac_buoc.py` (:92) | lẻ | Hai lần lưu cùng giây giữ hai bản sao lưu; sổ không có dòng trống khóa |

**Chuyển thành test API:** lọc / tìm không dấu / phân trang, chọn sheet và lưu đúng sheet, cột khóa / cột sửa được / dropdown (`validate`), lưu kèm giá trị gốc → `xung_dot` / `doi_ngoai`, `khong_co`, `SoDaDoi`, `PermissionError`, rào Bước 2, dòng khóa trống, mất sheet, lỗi kho → câu lỗi, kết nối theo Gmail đang đăng nhập, số lời gọi kho, nhớ đệm tối đa 2 bản, mở hồ sơ (máy / kho). Test hai tab / hai tiến trình ở tầng `tracker_io` + Bước 2 giữ nguyên.

**Chỉ canh mẹo Streamlit (bỏ hoặc thay bằng test thành phần):** các test "ô sửa không mất khi…" ở dạng gửi `WidgetStates` theo vị trí dòng (T1-101, T1-102, T1-107 phần trang; RV-4) — hành vi vẫn phải đúng nhưng nay là việc của trạng thái trình duyệt; T1-103 / T2-303 (thông báo qua `st.rerun`); T2-202 (kết nối sau nạp lại code); `test_sau_cot_an_san_van_con_trong_bang` (soi cấu hình cột); phần "tab mới tự đóng" của test Mở hồ sơ.

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục 5 (dòng 245–266): viết lại phần cách dựng (`st.data_editor`, khóa bảng, `so_bang_truoc`, CSS `st-key-editor_`, tab mới `?mo_ho_so=`); giữ phần hành vi. Mục 9 dòng 444 (phiên bản sổ nhớ 15 giây) và 450 (kết nối kho).
- `docs/HUONG_DAN_SU_DUNG.md`: "Bước 2 — Sổ theo dõi" (dòng 175–185, đoạn cuối về trang web), mục 2b, mục 6 "Khi gặp lỗi", mục 8 Hỏi đáp nhóm *Luồng Excel đất đai*.
- `ui/core/huong_dan.py`: `HOI_DAP` câu "Nhập sổ theo dõi ở đâu?" (dòng 353–354 — tả ô lọc, phân trang, cột Mở hồ sơ "qua một tab mới tự đóng") và câu "Sổ theo dõi (Bước 2) có làm mất phần đã nhập không?" (dòng 350–351).
- `README.md`: dòng 22, 84, 120 (như trang Rà soát).
- Khác: `docs/kho-drive.md` mục 6.3 và 8.10, `docs/loi-thuong-gap.md` mục 7, `docs/kien-truc.md`, `docs/bao-tri.md` mục 4.

Không thấy chỗ tài liệu lệch code đáng kể ở trang này (mục 5 của `docs/giao-dien.md` khớp các hằng, nhãn và câu báo đã đối chiếu). Lưu ý nhỏ: dòng nhắc trên trang viết `"↻ Đọc lại"` trong khi nút chỉ có biểu tượng mũi tên vòng (tên ở tooltip) — tài liệu đã ghi rõ điều này.

## 12. Thành phần dùng chung trang cần nền móng cung cấp

1. **Bảng lớn sửa được**: ~29 nghìn dòng × 30 cột (hiện cắt 500 dòng mỗi trang); cột ghim đầu bảng; cột khóa / cột sửa được; ô chữ và ô chọn có danh sách (cho để trống); ẩn / hiện cột có mặc định (6 cột ẩn); đánh dấu ô đã sửa chưa lưu; sửa theo **khóa dòng**; nút hành động trong dòng (Mở hồ sơ); nếu giữ: sắp xếp theo cột, tải CSV, toàn màn hình.
   - Bộ lọc của trang: ô chọn Sheet (2 mục), hai ô chọn ba mức (tất cả / Đã nộp / Chưa nộp), ô tìm không dấu trên 5 cột, ô tích "chỉ dòng có cảnh báo".
2. **Thanh phân trang** (đầu / trước / chọn trang / sau / cuối + "Dòng a–b / N").
3. **Đệm thay đổi chưa lưu** theo khóa dòng, có giá trị gốc từng ô, sống qua lọc / trang — có thể dùng chung cho các trang sửa bảng khác.
4. **Khung kết quả bền** (thành công / xung đột / không còn trong sổ) và lớp lỗi API như trang Rà soát (409 / 423 / 422 + câu tiếng Việt).
5. **Hành động phía máy chủ "mở thư mục trên máy"** (dùng chung với các trang có nút Mở thư mục).
6. Trạng thái runner (để biết Bước 2 đang chạy), kết nối kho theo mốc đăng nhập, địa bàn đang chọn.

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

**Độ lớn: M** nếu nền móng cung cấp bảng lớn sửa được và đệm thay đổi; **L** nếu trang phải tự dựng bảng. Lý do: phần Python gần như dùng lại nguyên, ít thành phần, nhưng bảng 29 nghìn dòng có sửa ô + đệm + hai mô hình chống ghi đè là phần khó, và có khoảng 60 test liên quan.

**Thứ tự đề xuất:** (1) `cau-hinh` + đọc có lọc / tìm / phân trang, bảng chỉ xem; (2) sửa ô + đệm + cảnh báo quy tắc + kiểm giá trị; (3) Lưu chế độ máy với đủ chuỗi rào + khung kết quả; (4) ô chọn Sheet, cột ẩn, Mở hồ sơ; (5) chế độ kho. Nên làm **trước** trang Rà soát: nhỏ hơn và kiểm được nền móng bảng, lỗi API, mã phiên bản dữ liệu.

**Rủi ro:**

1. Hiệu năng: nạp sổ ~7 giây, JSON cả sổ nặng nếu gửi hết xuống trình duyệt; lọc phía máy chủ thì mỗi phím gõ ô Tìm là một lời gọi.
2. Mất ô đang sửa khi viết lại đệm (đổi lọc, đổi trang, sổ đổi dưới chân) — phải có test thành phần thay cho các test T1-101 / T1-102 / T1-107.
3. Ghi đè lẫn nhau với Bước 2 / Bước 5 / bộ ghi sổ nền nếu bỏ sót `doi_ngoai`, khóa ghi hoặc kiểm dấu sổ; máy chủ nhiều tiến trình làm khóa luồng vô nghĩa.
4. "Mở hồ sơ" chỉ đúng khi trình duyệt chạy trên chính máy chủ — sai ngầm nếu sau này cho máy khác trong mạng truy cập.
5. Tính năng có sẵn của bảng Streamlit (sắp xếp, tải CSV, tìm trong bảng) có thể đang được dùng mà không ai ghi lại.

**Câu hỏi mở:**

1. Giữ phân trang 500 dòng hay chuyển sang cuộn ảo? Lọc / tìm ở máy chủ hay tải cả sổ về trình duyệt?
2. Có giữ sắp xếp theo cột, tải CSV, tìm trong bảng của thanh công cụ bảng hiện nay không?
3. Mở hồ sơ ở chế độ máy: vẫn mở Explorer trên máy chủ, hay hiện danh sách file / xem PDF ngay trong trình duyệt?
4. Có tô màu cột xanh / vàng trên trang như trong file Excel không (trước đây không làm được)?
5. Có cần cảnh báo khi rời trang mà còn ô chưa lưu, và có nhớ đệm qua lần tải lại trang không?
6. Lựa chọn ẩn / hiện cột có nhớ theo trình duyệt không?
7. Lọc hiện áp trên giá trị đã lưu (ô đang sửa không làm dòng rời / vào bộ lọc) — giữ nguyên?
8. Địa bàn là biến tiến trình hay tham số yêu cầu (chung với trang Rà soát)?

---

# Bổ sung sau soát

> Soát độc lập ngày 10/11/2026, **chỉ đọc mã** (không chạy test, không chạy ứng dụng) ở commit 87b3579; bảy file trong phạm vi giống hệt 958c9c2 (mục C) nên số dòng dẫn dưới đây đúng cho cả hai. Chỗ ghi "đọc mã" là suy từ mã, chưa tái lập trên bản chạy. Ví dụ là giá trị giả (`AB 123456#1`, `HS1`).
> Đã đối chiếu: 29 lời gọi thành phần của `ui/views/3_ra_soat_ocr.py` và 12 của `ui/views/4_so_theo_doi.py` (bản đặc tả có đủ, không sót thành phần nào); mọi `st.error / warning / info / toast / stop` và mọi `disabled=`; hơn 60 dẫn `file:dòng` của bản đặc tả mở ra đều đúng chỗ. Phần dưới chỉ ghi chỗ sai, chỗ sót và danh sách kiểm.

## A. Sai cần sửa

**Trang Rà soát OCR**

- **A1 — ô lịch D / J, "chữ không đọc được → giữ nguyên" (mục 3.6, mục 9 ý 1).** Chỉ đúng ở mức hàm `ngay_tu_lich` (`ui/core/ra_soat.py:126–131`). Trên đường đọc – ghi thật: chữ không phải ngày / năm đã thành `''` ngay lúc đọc (`scripts/ocr/review.py:291–299`; kho cũng qua `_norm_read` — `review.py:840`) nên form không biết ô có chữ (lịch trống, không tooltip) và Lưu không đụng ô đó. Nhánh "chữ cũ" chỉ còn xảy ra với **ngày ngoài 1800–2100** (`ra_soat.py:112–113` trả chuỗi ISO): Lưu gửi chuỗi đó, `tinh_thay_doi` coi là thay đổi (`ra_soat.py:166–168`), `_cell_value` đổi chuỗi không phải năm thành `None` (`review.py:126–129`) → **ô bị xóa ở mọi lần Lưu dòng đó**, kể cả khi không đụng ô ngày. Tooltip `Giá trị cũ không đọc được thành ngày: "…" — chọn ngày đúng` (`ui/views/3_ra_soat_ocr.py:477`) chỉ hiện cho đúng trường hợp này. Lỗi có sẵn (đọc mã) — bản mới không được chép lại.
- **A2 — "trạng thái ngoài danh mục coi là Chưa kiểm (hiển thị và thống kê)" (mục 3.6, mục 9 "Khác").** Chỉ đúng với radio (`3_ra_soat_ocr.py:498`) và thanh trạng thái (`ra_soat.py:212–214`). Bộ lọc so chuỗi thô (`3_ra_soat_ocr.py:268`) nên dòng đó **không hiện** dưới bộ lọc mặc định `[Chưa kiểm]` — chỉ hiện khi để trống bộ lọc (test phải bỏ hết lựa chọn mới thấy: `tests/test_rs_ra_soat_ocr.py:895`); nhãn ô Hồ sơ đếm nó vào "x/N đã kiểm" (`ra_soat.py:202`); nhãn ô Dòng in chữ thô (`ra_soat.py:194`). Lưu dòng đó dù không sửa gì cũng ghi `Chưa kiểm` (`ra_soat.py:169–170`) nên không bao giờ ra "Không có gì thay đổi."
- **A3 — "mọi lỗi hiện cho người dùng đi qua `thong_bao.cau_loi`" (mục 9 "Khác").** Không phải mọi lỗi: Lưu chế độ máy với `KhoLoi / ValueError / KeyError` in nguyên `e.args[0]` (`3_ra_soat_ocr.py:589`), xóa dòng cũng in nguyên (`:435`); chỉ nhánh kho của Lưu (`:587`), `OSError` (`:437`, `:591`) và lỗi đọc (`:33`, `:237`) qua `cau_loi`. Trang Sổ theo dõi tương tự: `ui/views/4_so_theo_doi.py:331` in nguyên; `:82`, `:108`, `:303`, `:333` qua `cau_loi`. Lớp lỗi API phải giữ đúng nhánh nào in nguyên văn (câu gốc đã là tiếng Việt), nhánh nào qua `cau_loi`.
- **A4 — "đang chạy mà có lưu mới → chạy lại ngay sau khi xong" (mục 6 việc nền 1).** Sau khi xong, bộ hẹn **đặt lại một nhịp `gom_giay` = 60 giây** rồi mới chạy (`ui/core/so_nen.py:99–103` gọi `_dat_gio` `:73–80`); trong lúc đó câu trạng thái là "ghi sau 60 giây kể từ lần lưu cuối". `docs/giao-dien.md:218` và docstring `so_nen.py:8–9` cũng ghi "ngay".
- **A5 — "mọi câu có thể thêm đuôi ` · n hồ sơ chờ kiểm hết dòng`" (mục 6).** Chỉ ba dạng dựng từ tóm tắt có đuôi: "không ghi được, …", "chưa có hồ sơ nào kiểm hết dòng", câu đếm (`so_nen.py:161–167`, `:180`); "đang ghi…", "ghi sau 60 giây…", "lần ghi nền không chạy được…" không có (`so_nen.py:150–155`). Danh sách câu còn thiếu ba câu: `Sổ theo dõi HH:MM: không ghi được, xem log/cap_nhat_so.log` (lỗi ngoài `_LY_DO` — `so_nen.py:164`), `Sổ theo dõi HH:MM: chưa có sổ theo dõi (Bước 2 tạo sổ)` và `Sổ theo dõi HH:MM: chế độ kho chưa tự đánh dấu` (`so_nen.py:145`, `:168`; hai câu này không có đuôi). Thứ tự ưu tiên: đang chạy > đang chờ > lỗi chạy > tóm tắt trên đĩa (`so_nen.py:150–157`) — tóm tắt đọc từ file nên câu còn sau khi khởi động lại máy chủ.
- **A6 — xóa dòng với `phien_ban` / "409 bảng đã đổi" (mục 5 hàng 🗑, mục 9).** Hiện xóa truyền `mtime` đọc ở **đầu chính lượt chạy sau cú bấm** (`3_ra_soat_ocr.py:422` dùng `mtime` của `:231`), không phải mtime lúc mở form như Lưu (`:564` dùng `mtime_nap`). Tức xóa **không** bị chặn vì bảng đổi trước cú bấm; `BangDaDoi` khi xóa chỉ xảy ra khi tab khác ghi xen đúng trong lượt đó. Lý do không xóa và dòng kế tính trên bảng vừa đọc lại. API gửi `phien_ban` lúc tải bảng sẽ chặn chặt hơn hiện nay (người khác lưu dòng khác → mình không xóa được) — phải quyết.
- **A7 — nhãn trang của dòng đơn ĐKĐĐ (mục 3.8).** `Đơn ĐKĐĐ i/n` / `CCCD i/n` chỉ có ở chế độ máy (`ui/core/image_viewer.py:38–48`); chế độ kho nhãn luôn `GCN i/n` / `GT i/n` (`ra_soat.py:657`).
- **A8 — số test (mục 10).** `tests/test_rs_ddk_giao_dien.py` có 2 test liên quan (`:57` bố cục + nhãn ảnh dòng đơn, `:111`), không phải 1; `tests/test_nfc.py` có 2 (`:305`, `:394`). Tổng test liên quan trang khoảng 125, không phải khoảng 110.

**Trang Sổ theo dõi**

- **A9 — tab Mở hồ sơ (mục 3.8).** Lệnh tự đóng nằm ngoài `if / else` (`4_so_theo_doi.py:40`): tab báo **lỗi cũng tự đóng sau 1,5 giây** (gần như không kịp đọc), không chỉ tab báo thành công. Tên phiên trong câu thành công là phiên **tìm thấy thư mục** (`d.parent.parent.name`, `:36`), có thể khác cột Phiên của sổ.
- **A10 — "không bao giờ ghi đè ô người khác vừa sửa" (mục 8 "Hành vi PHẢI giữ" ý 8).** Chế độ máy chỉ gần đúng: phép so `doi_ngoai` làm ở trang, trên bản sổ nạp đầu lượt chạy (`4_so_theo_doi.py:310`), còn `apply_changes` nạp lại sổ trong khóa rồi đặt ô **không so giá trị gốc** (`ui/core/tracker_io.py:184–198`). Tab khác lưu đúng ô đó trong khe giữa lúc nạp và lúc ghi → bị đè lặng lẽ (dấu sổ lấy sau lần ghi kia nên `SoDaDoi` không bắt). API nên so giá trị gốc ngay trong khóa ghi.
- **A11 — số test (mục 10).** `tests/test_rs_giao_dien.py` có 5 test liên quan (thêm `:224` T7-101c, `:246`), không phải 3. Tổng khoảng 66.

## B. Sót

### B.1 Chốt an toàn và kiểm phía máy chủ

- **B1 (Rà soát) — trạng thái và cột được ghi chỉ do widget bảo đảm.** Radio chỉ có ba giá trị (`3_ra_soat_ocr.py:502`), form chỉ có cột của `hang_form` (`ra_soat.py:291–296`); tầng ghi nhận **bất kỳ** chuỗi trạng thái và mọi khóa có trong bảng (`review.py:428–441`, `:862–873`). API phải tự kiểm: trạng thái thuộc `review.STATUSES`; khóa của `form` thuộc cột form của loại dòng; không nhận `_id`, `_ma_ho_so`, `_file_*`, `_trang_thai`, `_ghi_chu` trong `form`; với dòng đơn bỏ qua `C` trình duyệt gửi (máy chủ tính lại — `3_ra_soat_ocr.py:525–526`).
- **B2 (Rà soát) — thao tác phải áp vào đúng ID người dùng đang nhìn.** Hiện dòng bị xóa là dòng tính lại ở lượt chạy sau cú bấm (`3_ra_soat_ocr.py:291`, `:318`, `:410–422`): dòng đang xem vừa rời bộ lọc hoặc bị xóa ở nơi khác thì `chi_so_dong` lùi về vị trí cũ (`ra_soat.py:70`) → nút `Xóa dòng này` áp vào **dòng kế**, không phải dòng trong câu hỏi xác nhận (đọc mã). API nhận `id` tường minh, ID không còn → lỗi; không suy theo vị trí.
- **B3 (Rà soát, kho) — `_goc`.** Giá trị thô theo tiêu đề cột lúc nạp (`review.py:846`) là kỳ vọng từng ô khi ghi (`review.py:866–870`); danh sách trường của `GET …/bang` ở mục 5 không có `_goc`. Thiếu thì kỳ vọng thành `''` → ô nào đang có giá trị cũng báo trùng (`scripts/kho/bang.py:209–210`). `_goc` chứa `date` / số / chuỗi theo kiểu cột (`scripts/kho/kieu.py:151–164`); qua JSON đổi kiểu là lệch `kieu.bang_nhau` (`kieu.py:167–169`). Nên giữ ảnh chụp dòng lúc mở form **ở máy chủ** (theo mã mở form), trình duyệt chỉ gửi giá trị thô của form. Chế độ máy: Lưu chỉ đi tiếp khi mtime chưa đổi nên dòng lúc mở form chính là dòng máy chủ đọc ở mtime đó — không cần tin `goc` do trình duyệt gửi.
- **B4 (Rà soát, kho) — dòng không còn trên Sheet.** `upsert_theo_khoa` trả `khong_co` (`bang.py:186–187`), trang không đọc trường này (`3_ra_soat_ocr.py:547–561`) → toast "Đã lưu <ID>" dù không ghi gì (đọc mã; không có test). Chế độ máy cùng tình huống báo `Không lưu được: Không có dòng ID "…" …` (`review.py:424–426`). API phải trả lỗi khi `khong_co` khác rỗng.
- **B5 (Rà soát, kho) — ghi không nguyên tử.** Pha ô và pha trạng thái là hai lời gọi (`3_ra_soat_ocr.py:547`, `:552`); thêm dòng tay chạy sau khi ô đã ghi (`review.py:874` rồi `:880–894`). Lỗi kho ở bước sau → trang báo "Không lưu được lên kho … (thay đổi vẫn còn trên form)" trong khi ô đã ghi và bộ đếm nạp form chưa tăng; lần Lưu lại, kỳ vọng cũ lệch → chính ô mình vừa ghi báo "đã được sửa ở trình duyệt". Phản hồi API phải nêu phần đã ghi và nạp lại ảnh chụp dòng.
- **B6 (Rà soát, kho) — ＋ có ô trùng.** Dòng mới vẫn được thêm (`:547`), người dùng bị chuyển sang dòng mới (`:575–578`), toast "ô đã sửa của dòng này cũng đã lưu" đè câu "(có ô không lưu — xem cảnh báo)" (`:573` → `:577`); cảnh báo ô trùng chỉ thấy khi quay lại dòng gốc (`:442`).
- **B7 (Rà soát) — ID dòng mới do trang đoán.** `id_tay_ke(rows, …)` tính trên bảng đang nhớ (`:576`), không phải ID tầng ghi đặt (`review.py:448–449`; kho lấy số kế tối đa 5 lần `:888–894`). Kho có người vừa thêm `#tay<n>` → trang nhảy sang dòng của người kia, toast sai ID. `update_review` / `sua_ra_soat_sheets` không trả ID mới (`review.py:484`, `:895`) → muốn có `id_moi` thật phải đọc lại bảng sau khi ghi hoặc sửa lõi (trái ràng buộc "lõi giữ nguyên" — cần quyết).
- **B8 (Rà soát) — ＋ khi bộ lọc không chứa *Chưa kiểm*.** Dòng mới không thuộc danh sách lọc → form ở lại dòng cũ theo vị trí (`ra_soat.py:62–70`) trong khi toast nói "Đã thêm dòng … — sửa rồi Lưu" (đọc mã) — người kiểm có thể sửa nhầm dòng gốc.
- **B9 (Rà soát) — việc nền tính tọa độ ghi JSON hồ sơ không có rào.** `ui/core/images.py:154–174` → `scripts/ocr/toa_do.py:365–380`: không kiểm runner, không so mtime trước `os.replace`, tên tạm cố định `<Mã>.json.tmp`. Bước 4 (OCR lại, phân tích lại, `--toa-do`) ghi cùng file trong vài giây đó thì bản mới bị đè bằng bản cũ + khung. Xem ảnh không bị rào runner nên tình huống xảy ra được.
- **B10 (ghi sổ nền) — khóa trạng thái và bảng.** Trạng thái hẹn khóa theo **mã phiên**, không gồm địa bàn (`so_nen.py:66`); bảng truyền cho script là bảng của **lần lưu cuối** (`:67`) — lưu ở `ra_soat.xlsx` rồi `ra_soat_moi_<giờ>.xlsx` trong cùng nhịp thì chỉ bảng sau được ghi sổ. Cùng gốc với rủi ro 7 của bản đặc tả (địa bàn đọc lúc chạy `:34–39`). Xóa dòng không hẹn (`3_ra_soat_ocr.py:416–429`) dù có thể làm hồ sơ thành "kiểm hết dòng".
- **B11 (Rà soát) — endpoint ảnh nhận `ma`, `file`, `goc` từ trình duyệt.** Hiện tên file lấy từ ô *File GCN / File GT* của bảng (`image_viewer.py:36–37`), góc từ JSON hồ sơ (`3_ra_soat_ocr.py:352`), đường dẫn ghép thẳng `ho_so/<Mã>/<file>` (`images.py:32–36`) — không kiểm đường dẫn vì dữ liệu không đến từ trình duyệt. API phải: chỉ nhận (phiên, bảng, ID dòng, số thứ tự trang) hoặc đối chiếu `file` với danh sách file của dòng; từ chối `/`, `\`, `..`; góc xoay lấy ở máy chủ (khung đỏ tính theo ảnh đã xoay). ID dòng và khóa trang có `#` và dấu cách (`AB 123456#1`, `<tên file>#<trang>`) → mã hóa URL hoặc gửi trong thân.
- **B12 (cả hai, kho) — nhớ đệm không được vượt quyền Gmail.** Hiện bảo đảm nhờ mọi lượt vẽ đi qua danh sách / tìm sổ khóa theo mốc đăng nhập (`3_ra_soat_ocr.py:53–59`; `tracker_io.py:222–227`) trước khi tới nhớ đệm nội dung khóa theo (ID, phiên bản) (`3_ra_soat_ocr.py:195–197`; `4_so_theo_doi.py:64–68`). Test canh: `tests/test_rs_giao_dien.py:224` (T7-101c), `:323`. API nhận thẳng `phien` / `bang` / ID file mà trả từ nhớ đệm nội dung là vượt chia sẻ Drive.
- **B13 (cả hai) — ba rào cấp ứng dụng chạy trước mọi trang** (`ui/app.py:630–645`): kho chưa đăng nhập → `Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên…`; Gmail chưa được chia sẻ địa bàn → `Gmail này chưa được chia sẻ địa bàn <…> trên kho…`; chưa chọn địa bàn → câu hướng dẫn (bản chỉ Rà soát có câu riêng `:641–642`). Câu khi tab khác đổi địa bàn: `Địa bàn vừa được đổi ở tab khác: A → B. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.` (`ui/app.py:623–624`; Thôn / TDP tương tự `:626–628`). API hai trang phải trả lỗi tương ứng thay vì "chưa có phiên / chưa có sổ".
- **B14 (Sổ) — cột sổ chưa có chỉ bị khóa ở bảng.** `4_so_theo_doi.py:248–250`; `validate` không biết cột thiếu (`tracker_io.py:155–164`) → API nhận thay đổi cho cột đó ra `KeyError(<tên cột>)` trần (máy, `scripts/2_gcn_tracker.py:452–453`) hoặc `KhoLoi` "thiếu cột … chạy dam_bao_cau_truc trước" (kho, `bang.py:171–173`). Máy chủ phải kiểm và trả câu của mục 3.1.
- **B15 (Sổ) — đệm theo từng sheet.** Khóa đệm là `<đường dẫn>::<sheet>` (`4_so_theo_doi.py:106`, `:224`): đổi ô Sheet thì ô chưa lưu của sheet kia vẫn giữ nhưng **không được nhắc** ("Còn n thửa…" chỉ đếm sheet đang xem `:270–273`), Lưu chỉ ghi sheet đang xem (`:319`), ↻ chỉ bỏ đệm sheet đang xem (`:117–120`).
- **B16 (Sổ) — Mở hồ sơ là yêu cầu GET có tác dụng phụ** (mở trình quản lý file trên máy chủ) với mã lấy từ URL (`4_so_theo_doi.py:28–35`); `ten_thu_muc_ho_so` chỉ bỏ ký tự cấm, `..` lọt (`scripts/ocr/ingest.py:306–308`, `ui/core/paths.py:263–274`) → mở được thư mục cha `dot/<phiên>/`. API: POST, từ chối `.` / `..`, chỉ mở thư mục con trực tiếp của `ho_so/`.
- **B17 (cả hai) — gửi trùng.** Ứng dụng một trang có thể gửi hai yêu cầu ghi chồng nhau: bấm đúp ＋ → hai dòng `#tay`; bấm đúp 💾 ở kho → lần hai báo trùng chính ô mình. Cần khóa nút trong lúc chờ phản hồi.

### B.2 Thành phần, thông báo, khác biệt theo chế độ

- **B18 — sáu câu vòng chờ của trang Rà soát:** `Đang kết nối kho Drive…` (`3_ra_soat_ocr.py:43`), `Đang liệt kê phiên trên kho…` (`:53`), `Đang đọc bảng rà soát…` (`:175`), `Đang đọc bảng rà soát trên kho…` (`:195`), `Đang tìm ảnh trang trên kho…` (`:216`), `Đang dựng ảnh…` (`:221`).
- **B19 — khung ảnh:** tooltip hai nút loại giấy `Xem GCN` / `Xem GT (thẻ)` (`image_viewer.py:162`); lăn chuột quy `deltaMode` dòng × 16 px, trang × chiều cao khung (`:219`); sang dòng khác bảng Văn bản **đóng lại** (`:235`); vào / thoát toàn màn hình thì vừa khung lại (`:232`), đang toàn màn hình thì đổi cỡ không vừa khung lại (`:233`).
- **B20 — lỗi ảnh chặn cả form:** lỗi kho khi dựng ảnh dừng trang trước khi vẽ form (`3_ra_soat_ocr.py:372–373`, form ở `:441`); PDF trên kho quá 64 MB cũng thành lỗi này (`scripts/kho/kho.py:44`, `:517–518`); chế độ máy lỗi dựng ảnh (PDF mở được nhưng trang không dựng được, file vừa bị dời) không có `except` — chỉ bắt `KhoLoi` (`:372`). Bản mới nên để form dùng được khi ảnh lỗi — cần quyết.
- **B21 — cảnh báo ô trùng trên form (`rs_xung_dot`)** nhớ theo **riêng ID dòng**, không gồm phiên / bảng (`3_ra_soat_ocr.py:557–560`, hiện ở `:442`) → dòng cùng ID ở bảng khác (`ra_soat.xlsx` ↔ `ra_soat_moi_<giờ>.xlsx`) hiện cảnh báo của bảng kia; ↻ không xóa (`:272–278` chỉ bỏ `rs_canh_bao`). Bản mới khóa theo (phiên, bảng, ID).
- **B22 —** khi bộ lọc không còn dòng, thanh trạng thái **không** có câu ghi sổ nền (`3_ra_soat_ocr.py:285`).
- **B23 — ô K** đã chọn thì không bỏ chọn / xóa trắng được trên form (`3_ra_soat_ocr.py:482–483`).
- **B24 — dòng đơn:** C tính lại ở **mọi** lần Lưu / ＋ (`3_ra_soat_ocr.py:525–526`) từ mã xã của địa bàn đang chọn (`ra_soat.py:305–312`); thiếu mã xã hay T / U không hợp lệ thì C đang có bị thay bằng trống, toast `… — C thành (trống: thiếu tờ / thửa)` (kể cả khi nguyên nhân là thiếu mã xã).
- **B25 — bản chỉ Rà soát:** hai câu "Phiên này chưa có bảng rà soát…" (`3_ra_soat_ocr.py:164–165`) và "Bảng rà soát trống…" (`:240–241`) vẫn chỉ sang "trang Chạy bước OCR" không có trong bản đó; chỉ câu "chưa có phiên" được viết riêng (`:66–68`).
- **B26 — `read_review` có ba câu, không phải một:** file hỏng (có gợi ý sao lưu / tạo lại), `<đường dẫn> không có sheet "Rà soát"`, `Bảng rà soát thiếu cột "<tên>"` (`review.py:335–344`); hai câu sau không có cách xử lý.
- **B27 — lý do xung đột của lớp bảng (cả hai trang):** ngoài `đã được sửa ở trình duyệt` còn `khóa trùng trong bảng — sửa trên Sheet trước` (`bang.py:184–185`) và `dòng không còn trong bảng khi ghi` (`bang.py:262`); hai lý do này không có `hien_tai`.
- **B28 — chế độ và điều kiện ghi sổ nền đọc lại mỗi lượt vẽ:** `KHO = ra_soat.tren_kho()` (`3_ra_soat_ocr.py:20`) và `SO_NEN` (`:23`) tính lại mỗi lần — đổi `data/cau_hinh.json["kho"]` hay Bước 2 vừa tạo sổ có hiệu lực không cần khởi động lại. Máy chủ mới phải quyết: tính theo từng yêu cầu (giữ hành vi) hay lúc khởi động.
- **B29 (Sổ) —** dòng theo thứ tự trong sổ, không sắp xếp (`tracker_io.py:105–113`, `4_so_theo_doi.py:161–164`); ô Tìm khớp trên chuỗi nối năm cột bằng dấu cách (`tracker_io.py:27–33`); ô Mở hồ sơ tính trên giá trị **đã lưu**, không theo ô đang sửa (`4_so_theo_doi.py:242`).
- **B30 (Sổ) — ba nguồn câu nữa của khung `Không lưu được: … (chưa ghi gì; …)`:** `Sổ <tên file> không có sheet "<sheet>"` (`2_gcn_tracker.py:444–446` — sheet HỒ SƠ OCR mất giữa lúc nạp và lúc lưu), các câu `validate` nối bằng `; ` (`tracker_io.py:177–179`), `KeyError(<tên cột>)` trần (B14).
- **B31 (Sổ) —** sổ chỉ còn sheet `HỒ SƠ OCR` (mất `THEO DÕI`): trang mở sheet đó, không báo gì (`4_so_theo_doi.py:104–106`); sổ không đọc được như xlsx không có `except` — chỉ bắt `ValueError` (`:107`).
- **B32 (Sổ) — ô đệm bị ghi ngoài:** cách duy nhất câu báo nêu là ↻, tức bỏ **cả** đệm (`4_so_theo_doi.py:311–312`, `:123–130`); gõ lại đúng giá trị đang có trong sổ thì ô tự rời đệm (`tracker_io.py:140–144`) nhưng trang không nói.

### B.3 Tài liệu lệch mã (ngoài ba chỗ bản đặc tả đã nêu)

- `docs/giao-dien.md:218` và `so_nen.py:8–9`: "chạy lại ngay sau khi xong" → hẹn lại 60 giây (A4).
- `ra_soat.py:34` (`HUONG_DAN_NGAN`): dòng đơn "không có D, E, O–R" → còn thiếu M, N, AZ (`ra_soat.py:288`).
- `ra_soat.py:29–30`: chỉ nhắc Z / AE và hai hàng loại đất → có cả AJ / AK / AL (`ra_soat.py:276–277`).
- `ra_soat.py:31`: "Trạng thái, Ghi chú người kiểm và ba nút cùng hàng cuối form" → trạng thái một hàng riêng, ghi chú + ba nút ở hàng dưới (`3_ra_soat_ocr.py:502–512`).
- `ra_soat.py:47`: "lăn chuột · + − | Phóng quanh con trỏ" → `+` / `−` phóng quanh tâm khung (`image_viewer.py:199–200`).
- `tests/test_ra_soat_core.py:113`: docstring "11 hàng" trong khi khẳng định 12 (`:122`).
- `scripts/ocr/review.py:737`: "giao diện đọc thẳng hai cột này" → trang chỉ đọc `Ô vàng (máy)` (`review.py:845`); mức cảnh báo tính lại (`ra_soat.py:188–189`).
- `docs/giao-dien.md:205`: chép câu bản chỉ Rà soát với `dot\<mã phiên>\`; mã in `dot/<mã phiên>/` (`3_ra_soat_ocr.py:66`).
- `docs/giao-dien.md:260`: `_load(đường dẫn, mtime)` → mã là `_load(path_str, mtime, sheet)` (`4_so_theo_doi.py:96`).

## C. Thay đổi trên nhánh chính (87b3579) so với 958c9c2

- `git diff --stat 958c9c2 87b3579 -- ui/views/3_ra_soat_ocr.py ui/core/ra_soat.py ui/core/image_viewer.py ui/core/images.py ui/core/so_nen.py ui/views/4_so_theo_doi.py ui/core/tracker_io.py` → **rỗng**. Các file hai trang gọi cũng không đổi: `ui/core/kho_ui.py`, `ui/core/paths.py`, `ui/core/runner.py`, `ui/core/thong_bao.py`, `ui/core/commands.py`, `ui/app.py`, `ui/core/huong_dan.py`, `scripts/ocr/review.py`, `scripts/ocr/toa_do.py`, `scripts/ocr/don_dkdd.py`, `scripts/da_lam.py`, `scripts/2_gcn_tracker.py`, `scripts/5_export_ocr_report.py`, `scripts/kho/bang.py`.
- 87b3579 = gộp PR #130 (chính nhánh 958c9c2) + PR #129 (Bước 3: Kính gửi / địa danh theo địa bàn). File đổi: `scripts/3_generate_forms.py`, `ui/core/don_dang_ky.py`, `scripts/config.py:998–999` (chỉ chú thích `DIA_DANH_KY`), hai file test, sáu file tài liệu.
- Việc phải cập nhật trong bản đặc tả: (1) `README.md:120` số test 1236 → 1240; (2) `docs/giao-dien.md` chỉ đổi ba dòng của mục 3c (181, 187, 188), số dòng mục 4 (203–243), mục 5 (245–266), mục 9, mục 10 không dịch; `docs/HUONG_DAN_SU_DUNG.md` đổi một dòng (193), các khoảng dòng bản đặc tả dẫn không dịch; `docs/loi-thuong-gap.md` thêm một dòng (bản đặc tả dẫn theo mục, không theo dòng). Mọi số dòng dẫn mã nguồn giữ nguyên giá trị.

## D. Danh sách kiểm hành vi phải giữ

Xếp theo mức nghiêm trọng trong từng trang. Dẫn `:NNN` trần ở phần Rà soát là `tests/test_rs_ra_soat_ocr.py`, ở phần Sổ theo dõi là `tests/test_rs_so_theo_doi.py`. Dòng ghi "theo quyết định" chờ người quyết (xem kết quả trả về).

### D.1 Trang Rà soát OCR (dòng 1–134)

**Mất dữ liệu / ghi nhầm**

1. Thay đổi tính so với dòng lúc mở form: người khác sửa ô I của chính dòng đang mở, mình chỉ sửa H rồi Lưu → chỉ H được ghi, ô I của người kia còn nguyên (T1-201, `:201`).
2. Chế độ máy: file bảng đổi mtime sau lúc mở form → Lưu / ＋ không ghi gì, báo `Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.`, ô đang gõ còn nguyên (T1-209, `:273`).
3. Chế độ máy: mtime kiểm lại trong khóa ghi — hai yêu cầu lưu sát nhau thì yêu cầu sau nhận lỗi bảng đã đổi, sửa của yêu cầu trước không mất (T4-105 `:695`, T1-307 `:630`).
4. Lưu của chính mình không bị coi là "sửa ngoài": lưu hai lần liên tiếp cùng dòng đều ghi (`:293`).
5. Mỗi lần ghi / xóa xlsx có bản sao lưu `log/sao_luu_ra_soat/<phiên>_<tên bảng>_<giờ tới micro giây>.xlsx` tạo trước khi ghi (`tests/test_rs_he_thong.py:1435`).
6. Ghi xlsx qua file tạm tên riêng rồi `os.replace`; lỗi giữa chừng không để lại file tạm, bảng cũ còn nguyên (T1-308 `:672`, T8-203 `:873`).
7. Lưu / ＋ / xóa áp vào đúng ID dòng trình duyệt gửi; ID không còn trong bảng → lỗi, không lùi sang dòng cùng vị trí.
8. Đổi sang bảng khác có dòng cùng ID → form hiện giá trị của bảng mới; Lưu không ghi giá trị gõ dở của bảng cũ (RV-1 `:1241`).
9. Ô lịch trống mà giá trị cũ là năm sinh trơn → Lưu ô khác giữ nguyên năm (`:943`).
10. Ô lịch: chọn ngày thay năm trơn → ghi ngày; xóa ngày đang có → ô trống (`tests/test_ra_soat_core.py:181`).
11. Ô D / J đang là ngày ngoài 1800–2100: Lưu ô khác không xóa ngày đó (hiện đang xóa — A1; theo quyết định).
12. Ô diện tích không đổi chữ so với lúc hiện → cột đó không nằm trong thay đổi (`tests/test_ra_soat_core.py:76`).
13. Ô diện tích sai (dấu phẩy / không phải số / âm / vô hạn) → không ô nào của lần lưu được ghi, mtime file không đổi, báo `Chưa lưu — ô diện tích sai: <cột>: <câu>; … . Sửa lại rồi Lưu (các ô đã gõ còn trên form).` (`:991`).
14. Ô K chưa chọn → Lưu giữ nguyên giá trị cũ kể cả giá trị lạ (`:1091`).
15. Giá trị ngoài danh mục ở ô chọn gõ được và ô Loại đất hiện ngay sau mục trống và không đổi khi Lưu ô khác (`tests/test_ra_soat_core.py:286`).
16. Loại đất: mã 2–4 chữ cái gõ thường ghi chữ hoa; chữ khác giữ nguyên; chưa chọn ghi trống (`tests/test_ra_soat_core.py:152`).
17. Chuỗi so và ghi dạng NFC, `None` coi như `''`: dán chữ dấu rời giống giá trị cũ không thành thay đổi (`tests/test_nfc.py:305`).
18. Trạng thái và ghi chú chỉ ghi khi khác giá trị lúc mở form (`tests/test_ra_soat_core.py:40`).
19. Máy chủ từ chối trạng thái ngoài `Chưa kiểm / Đã kiểm / Loại bỏ` và cột không thuộc form của loại dòng (B1).
20. Dòng đơn: C do máy chủ tính từ mã xã + T + U ở mỗi lần Lưu / ＋, bỏ qua C trình duyệt gửi (`tests/test_rs_ddk_giao_dien.py:111`).
21. Dòng đơn thiếu mã xã / T / U hợp lệ → C trống, toast có ` — C thành (trống: thiếu tờ / thửa)`.
22. ＋: dòng mới đủ mọi cột `DATA_COLUMNS` (kể cả `_thoi_han`) lấy từ dòng lúc mở form phủ giá trị form, kể cả ô vừa gõ chưa lưu (`:926`).
23. ＋: dòng mới cùng mã hồ sơ, cùng File GCN / File GT (dòng tay cũ thiếu → của dòng đầu cùng hồ sơ có ghi), `Chưa kiểm`, ghi chú `Chép từ dòng <ID>`, *Quan hệ theo tài liệu* = `Dòng người kiểm thêm tay` (`tests/test_ra_soat_core.py:200`).
24. ＋: ID `<Mã>#tay<số lớn nhất + 1>` — xóa `tay1` rồi thêm ra `tay3` khi còn `tay2` (`tests/test_ra_soat_core.py:238`).
25. ＋: ô đã sửa của dòng đang xem được ghi cùng lần ghi với dòng mới (`:926`).
26. ＋: form chuyển sang đúng dòng mới theo ID tầng ghi đặt; dòng mới bị bộ lọc khuất thì báo rõ (B7, B8).
27. Gửi ＋ hai lần liên tiếp không tạo hai dòng ngoài ý muốn (B17).
28. Xóa: máy chủ từ chối dòng không ID với `Dòng không có ID dòng — xóa bằng Excel.`
29. Xóa: máy chủ từ chối dòng chờ `<Mã>#0` với câu "… là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ."
30. Xóa: máy chủ từ chối dòng máy đọc cuối cùng của hồ sơ với câu "… là dòng máy đọc cuối cùng của hồ sơ <mã>: … đặt Loại bỏ thay vì xóa."; dòng `#tay<n>` luôn xóa được (`tests/test_ra_soat_core.py:274`).
31. Xóa: ID có ở nhiều dòng → lỗi, không xóa dòng nào (`tests/test_review_update.py:55`).
32. Xóa trên kho: nội dung dòng ghi vào tab `_NHAT_KY` (`tests/test_ra_soat_kho.py:175`).
33. Bảng cũ thiếu cột AJ / AK / AL / AZ: lưu giá trị cho cột đó thì cột được thêm cuối bảng, không bỏ lặng lẽ (`tests/test_cachnhap.py:283`).
34. Ô công thức của tab *Rà soát* giữ giá trị đang hiện sau khi trang ghi bảng (`tests/test_ra_soat_core.py:221`).
35. Kho: ô đã bị người khác sửa sau lúc nạp không bị đè; phản hồi kèm giá trị trên Sheet và giá trị vừa nhập (T1-204 `:256`).
36. Kho: lưu Đã kiểm kèm ô khác bị trùng (kể cả chỉ ghi chú) → trạng thái không đổi, có mục `"Trạng thái rà soát": chưa đổi vì có ô cùng dòng bị trùng` (T1-203 `:223`, RV-3 `:1262`).
37. Kho: lưu Đã kiểm kèm ô khác không trùng → ghi cả hai (`:244`, `:1281`).
38. Kho: bảng đã dời khỏi `dot/<phiên>/` hoặc khác ID → không ghi / không xóa, báo "bảng <tên> không còn ở phiên <phiên> … bấm ↻ Đọc lại để mở bảng hiện tại" (`tests/test_hieu_nang_kho_ui.py:418`).
39. Kho: dòng không còn trên Sheet khi lưu → báo lỗi, không toast "Đã lưu" (B4).
40. Kho: lỗi giữa hai pha ghi → phản hồi nêu phần đã ghi; lần lưu lại không báo trùng chính ô mình vừa ghi (B5).
41. Kho: dòng bị chèn / dời trên web lúc ghi → ghi lại đúng dòng, cảnh báo `Lần lưu <ID> (<bảng>, phiên <phiên>): …` hiện tới lần Lưu / ＋ / 🗑 / ↻ sau (T1-202 `:449`, RV-2 `:485`).
42. Kho: hai người thêm dòng tay cùng lúc nhận hai ID khác nhau.
43. Kho: Gmail không được chia sẻ địa bàn không nhận được danh sách phiên / bảng / ảnh từ nhớ đệm của Gmail trước (`tests/test_rs_giao_dien.py:323`).
44. Ghi sổ nền được hẹn sau Lưu / Lưu-kế / ＋ thành công khi trạng thái trên form là Đã kiểm hoặc Loại bỏ (máy, địa bàn có sổ) (`:326`).
45. Ghi sổ nền không hẹn khi lưu Chưa kiểm, khi xóa dòng, khi địa bàn chưa có sổ, ở chế độ kho (`:326`).
46. Ghi sổ nền gom 60 giây từ lần lưu cuối: nhiều lần lưu trong nhịp → một lần chạy (`tests/test_so_nen.py:33`).
47. Lưu lúc bộ ghi đang chạy → chạy thêm một lần sau khi xong (`tests/test_so_nen.py:45`).
48. Runner đang chạy việc có mã phiên → bộ ghi hoãn thêm một nhịp (`tests/test_so_nen.py:62`).
49. Bộ ghi chạy đúng địa bàn và đúng bảng của lần hẹn kể cả khi địa bàn đổi trong 60 giây chờ (B10).
50. Việc nền tính tọa độ không đè JSON hồ sơ vừa được ghi lại ở nơi khác; mỗi (JSON, mtime) một lần; không có `rapidocr` → không làm gì (`tests/test_toa_do.py:181`, B9).
51. Đổi địa bàn ở tab khác → yêu cầu ghi của tab cũ bị từ chối, không ghi vào địa bàn mới.
52. Ô đang gõ không mất khi người khác sửa bảng, Excel ghi file, đổi bộ lọc mà dòng còn trong danh sách, bấm ⇄ (T1-201 `:178`).
53. Endpoint ảnh chỉ trả trang của file thuộc dòng trong `ho_so/<Mã>/` của phiên; tên file có `/`, `\`, `..` bị từ chối (B11).

**Chặn thao tác**

54. Runner đang chạy và mã phiên là một phần tử tham số → Lưu / ＋ / xóa trả `Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.`
55. Runner đang chạy: đọc bảng và xem ảnh vẫn được.
56. Thứ tự rào khi Lưu: ô diện tích sai → `Không có gì thay đổi.` (không đổi gì và không phải ＋) → mtime → runner.
57. ＋ không có thay đổi vẫn thêm dòng.
58. Bảng đang mở trong Excel, Lưu → `Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên form).`
59. Bảng đang mở trong Excel, xóa → `Không xóa được: bảng đang mở trong Excel. Đóng Excel rồi bấm Xóa dòng này lại.`
60. Lưu lỗi kho → `Không lưu được lên kho: <câu> (thay đổi vẫn còn trên form)`; máy, dòng không còn → `Không lưu được: Không có dòng ID "<ID>" trong <bảng> — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn còn trên form).`
61. `OSError` khác khi Lưu → `Không ghi được bảng: <câu> — thay đổi vẫn còn trên form, bấm Lưu lại.`; lỗi khi xóa → `Không xóa được dòng: <câu>`.
62. Sau mọi lỗi ghi / xóa, form giữ nguyên giá trị đang gõ.
63. Nút 🗑 khóa khi không có dòng khớp lọc; nút `Xóa dòng này` khóa kèm cảnh báo lý do (`tests/test_ui_pages.py:634`).
64. Ô C của dòng đơn khóa, tooltip `Tự tính từ mã xã của địa bàn + T + U khi Lưu (sửa T/U là C đổi theo)`.
65. Có ô trùng (kho) → "Lưu và sang dòng kế" ở lại dòng (`:223`).
66. Lỗi đọc kho (kết nối, liệt kê phiên, đọc bảng) → `Không đọc được kho Drive: <câu> — kiểm mạng rồi bấm ↻ Đọc lại hoặc tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên.`, không traceback (T2-209 `:803`).
67. Lỗi đọc ảnh trên kho → `Không đọc được ảnh trang trên kho Drive: …` (`:816`).
68. Chưa có phiên → đúng một trong ba câu (máy / kho / bản chỉ Rà soát) (`tests/test_ui_pages.py:35`).
69. Phiên chưa có bảng → câu "Phiên này chưa có bảng rà soát — …".
70. Bảng hỏng / thiếu sheet / thiếu cột → câu của `read_review`, ô Phiên và Bảng vẫn đổi được (`:829`).
71. Bảng không có dòng → câu "Bảng rà soát trống — …".
72. Kho chưa đăng nhập / Gmail chưa được chia sẻ địa bàn / chưa chọn địa bàn → câu cấp ứng dụng tương ứng, không phải "chưa có phiên" (B13).

**Điều hướng**

73. Dòng hiện tại nhớ theo ID; lưu xong dòng rời bộ lọc → dòng kế trượt vào đúng vị trí, không nhảy cách (`tests/test_ra_soat_core.py:24`).
74. "Lưu và sang dòng kế": sang đúng dòng kế trong danh sách đang lọc, không bật ngược về dòng vừa lưu (`tests/test_ui_pages.py:625`).
75. Dòng cuối danh sách + "Lưu và sang dòng kế" → kẹp về dòng cuối, không lỗi.
76. Xóa xong → dòng kế (hết thì dòng trước), form nạp lại, toast `Đã xóa dòng <ID>` (`tests/test_ui_pages.py:642`).
77. Ô Phiên giữ lựa chọn khi danh sách đổi thứ tự; mã không còn → mục đầu (`:838`).
78. Đổi phiên → bảng mới nhất của phiên đó; đổi hồ sơ → dòng đầu của hồ sơ đó (`tests/test_ui_pages.py:618`).
79. Mặc định khi mở: phiên đầu, bảng mới nhất, bộ lọc `[Chưa kiểm]`, dòng đầu khớp lọc.
80. Bộ lọc trạng thái để trống = mọi trạng thái; `Chỉ dòng thiếu C/D/I/J` = phân loại không bắt đầu bằng "Đủ" (dòng đơn "Đủ C, I, J, T, U" tính là đủ).
81. Bộ lọc không còn dòng → thanh trạng thái + `Không có dòng khớp bộ lọc.`, không form, không ảnh.
82. ↻ đọc lại bảng (kho: cả danh sách phiên, trang ảnh, JSON), bỏ ô đang gõ, bỏ cảnh báo lớp bảng (`:1149`).
83. Lưu tại chỗ giữ chỗ cuộn form; sang dòng khác form cuộn về ô đầu.

**Hiển thị**

84. Phiên chưa có `tong_ket.json` có đuôi ` (đang chạy / dở dang)`; kho chỉ liệt kê phiên có bảng, mới sửa trước.
85. Nhãn Hồ sơ `[👉 ]<chấm> <mã> — N dòng · x/N đã kiểm` tính trên dòng khớp lọc; chấm = mức nặng nhất; 👉 ở hồ sơ đang xem (`tests/test_ui_pages.py:617`, `tests/test_ra_soat_core.py:33`).
86. Nhãn Dòng `<chấm> <ID> — <H hoặc "(chưa có tên)"> — <trạng thái>` (`tests/test_ra_soat_core.py:49`).
87. Thanh trạng thái tính trên mọi dòng: `Đã xong x/n`, `p %` (bản web bỏ `p %` và chữ trên ba nhãn 19/11/2026), `✔ a đã kiểm · ✖ b loại bỏ · ○ c chưa kiểm`; trạng thái ngoài danh mục tính chưa kiểm (`tests/test_ra_soat_core.py:127`).
88. Câu ghi sổ nền nối cuối thanh trạng thái đúng từng trường hợp, kể cả ba câu ở A5 (`tests/test_so_nen.py:91`).
89. Trạng thái ngoài danh mục: trang không vỡ, radio hiện Chưa kiểm (`:888`, `tests/test_nfc.py:394`).
90. Dòng có trạng thái ngoài danh mục dưới bộ lọc `[Chưa kiểm]`: hiện hay không theo quyết định (hiện nay không hiện — A2).
91. Chip vấn đề: `N vấn đề` + từng mục của chuỗi tách ` | `; thu một hàng, bấm mở hết (`:969`).
92. Khối hồ sơ đã làm (máy) — **19/11/2026 bỏ mục gập trên trang, chỉ giữ dòng ⚠**: nhãn mục gập, tối đa 5 số dòng mỗi mã, đoạn tờ / thửa trùng dưới mã khác; `⚠ <câu>` khi khai mà không đọc được; dòng Loại bỏ không xét (`tests/test_da_lam.py:260`).
93. Form GCN 30 ô / 12 hàng đúng thứ tự và tỉ lệ (`tests/test_ra_soat_core.py:111`).
94. Form dòng đơn 21 ô / 9 hàng, không có D, E, M, N, O–R, AZ (`tests/test_rs_ddk_giao_dien.py:57`).
95. Tab đi ngang theo hàng; ⇄ không đổi thứ tự Tab.
96. Nhãn ô `<chữ cột> · <tên cột>` + ` 🟨` khi ô tô vàng.
97. Ô lịch `DD/MM/YYYY`, khoảng 1800–2100, gõ tay được; năm trơn → lịch trống + tooltip `Năm sinh <năm> (GCN chỉ ghi năm) — giữ nguyên khi Lưu, chọn ngày để thay` (`:943`).
98. Ô diện tích hiện dấu chấm, không nhóm nghìn, bỏ số 0 thừa (`95`, `3.7606`), không placeholder (`:991`).
99. Danh sách Loại đất: trống → mã đã dùng trong bảng (nhiều trước) → mã phổ biến → mã còn lại A–Z (`tests/test_ra_soat_core.py:99`).
100. Danh sách X: địa chỉ đã có trong bảng (nhiều trước, A–Z) rồi `Thôn <thôn>, <xã mới>, <tỉnh mới>`; R / M / N / AB / AG / AL đúng danh mục (`tests/test_ra_soat_core.py:286`).
101. Enter trong ô chọn chỉ nhận giá trị, không gửi form; Enter trong ô chữ theo quyết định (hiện nay = Lưu).
102. Ba ô trạng thái đều nhau rộng hết hàng, màu xám / xanh / đỏ khi chọn, có biểu tượng (`tests/test_ra_soat_core.py:92`).
103. Ô ghi chú có placeholder `Ghi chú người kiểm`; ba nút chỉ biểu tượng với tooltip nguyên văn.
104. Ctrl / ⌘ + Enter = Lưu; Ctrl / ⌘ + Shift + Enter = Lưu và sang dòng kế, khi tiêu điểm ngoài khung ảnh.
105. Toast `Đã lưu <ID>`[` (có ô không lưu — xem cảnh báo)`][` — C thành …`].
106. Toast `Đã thêm dòng <ID mới> (chép đủ các ô của <ID>[, ô đã sửa của dòng này cũng đã lưu]) — sửa rồi Lưu`.
107. Cảnh báo ô trùng trên form đúng câu, giữ tới khi dòng lưu sạch, chỉ hiện ở đúng (phiên, bảng, ID) (B21).
108. Hàng nút: phễu → thùng rác → ↻ → ⇄ → ?, tooltip nguyên văn (↻ khác câu giữa máy và kho).
109. Popover xóa: câu hỏi `Xóa hẳn dòng <ID hoặc "(không ID)"> — <H hoặc "(chưa có tên)"> khỏi bảng rà soát?` + chú thích theo chế độ.
110. Khe kéo 25–70 %, nhớ `localStorage['gtdd_rs_trai']`, nhấp đúp về 40 %.
111. ⇄ đổi bên không tải lại dữ liệu, nhớ `localStorage['gtdd_rs_doi']`.
112. Form và khung ảnh cao bằng nhau, vừa cửa sổ, tối thiểu 420 px, tính lại khi cửa sổ đổi cỡ và khi chip mở / thu.
113. Khung ảnh: mọi trang GCN rồi GT; nhãn `GCN i/n`, `GT i/n`; dòng đơn `Đơn ĐKĐĐ i/n`, `CCCD i/n` (`tests/test_image_viewer.py:22`).
114. Dòng tay thiếu File GCN / GT vẫn có ảnh của hồ sơ; không có trang → `Không có ảnh trang.` (`tests/test_ra_soat_core.py:213`).
115. Ảnh xoay sẵn theo `rotation` của JSON hồ sơ, cạnh dài 1600 px.
116. Chuyển trang vòng tròn bằng ◀ ▶, ← →, PageUp / PageDown, nút loại giấy; sang trang mới vừa khung.
117. Lăn chuột phóng quanh con trỏ, tối đa ×1,2 mỗi sự kiện; giới hạn 0,05–8 lần (`tests/test_image_viewer.py:57`).
118. `+` / `−` phóng quanh tâm ×1,25 / ×0,8; nhấp đúp ×2 tại con trỏ; `0` vừa khung; `1` kích thước thật.
119. Kéo chuột di ảnh; không kéo khi bấm trong bảng văn bản.
120. `R` xoay 90° phía trình duyệt, nhớ riêng từng trang, xoay xong vừa khung.
121. `T` bảng văn bản 38 % bên phải; có `text_focus` → `★ Đọc lại dòng viết tay:`; trống → `(không có text)`.
122. `M` / ⤢ phủ kín cửa sổ, bấm lại / Esc thu về cỡ cũ; `F` / ⛶ toàn màn hình, bị chặn → `Trình duyệt chặn toàn màn hình — bấm F11 của trình duyệt.`
123. Phím khung ảnh chỉ có tác dụng khi khung giữ tiêu điểm (gạch xanh dưới thanh công cụ).
124. Cùng dòng: giữ trang, mức phóng, vị trí (khi cỡ khung không đổi), góc xoay, bảng văn bản.
125. Sang dòng khác: trang đầu cùng loại giấy đang xem, vừa khung, bỏ xoay tay, đóng bảng văn bản.
126. Bấm / đưa tiêu điểm vào ô dữ liệu có `bbox` → sang trang, khung đỏ, phóng vào ô (thấy ít nhất 35 % bề ngang trang, tối đa ×4) (`tests/test_toa_do.py:202`).
127. Ô chỉ có `y` → dải vàng cao 12 % trang, phóng vừa bề ngang (tối đa ×3); chỉ biết trang → chỉ sang trang (`tests/test_ra_soat_core.py:311`).
128. Dòng văn bản khớp tô vàng trong bảng Văn bản, bảng đang mở thì cuộn tới.
129. Trang đang xoay tay 90° / 270° → không vẽ, không phóng; ô trạng thái / ghi chú không kích.
130. Hồ sơ còn trang chưa có `khung` → lượt này dải vàng, lượt mở sau có khung đỏ (máy có `rapidocr`).
131. Ảnh hồ sơ kế được tải trước (máy); đổi dòng không chậm hơn hiện nay (`tests/test_image_viewer.py:74`).
132. Bản chỉ Rà soát: chỉ trang này, luôn chế độ máy, không ô Thôn / TDP (`tests/test_dong_goi.py:284`, `:314`).
133. Nhớ đệm bảng tối đa 2 bản khi bảng đổi ngoài nhiều lần (`tests/test_rs_giao_dien.py:1568`).
134. Kho: Lưu không liệt kê lại phiên — đúng một lời gọi Drive, đọc lại bảng đúng một lần (`tests/test_hieu_nang_kho_ui.py:391`).

### D.2 Trang Sổ theo dõi (dòng 135–207)

**Mất dữ liệu / ghi nhầm**

135. Chỉ 14 cột nhập tay được ghi; cột khác bị máy chủ từ chối `<Mã tờ-thửa>: cột "<cột>" không được sửa trên web`.
136. Ô chọn chỉ nhận giá trị trong danh sách hoặc trống; sai → `<Mã tờ-thửa>: "<cột>" phải là một trong [...]`, không ghi gì.
137. Cột nhập tay mà sổ chưa có (cấu trúc cũ) bị máy chủ từ chối bằng câu tiếng Việt, không ra lỗi thô (B14).
138. Lưu ghi đúng sheet đang chọn; sheet kia không đổi (`:185`).
139. Lưu ghi cả đệm của sheet đang xem, kể cả thửa đang bị lọc / ở trang khác (`:292`).
140. Máy: ô trong đệm mà sổ không còn giữ giá trị lúc bắt đầu sửa → không ghi gì, báo `File đã bị sửa ngoài (Excel?) sau khi nạp: <thửa> "<cột>", …[ …] — bấm ↻ Đọc lại rồi sửa lại.` (tối đa 10 ô), đệm còn (`:339`).
141. Phép so giá trị lúc bắt đầu sửa được làm trong khóa ghi, trên bản sổ vừa nạp để ghi (A10).
142. Máy: sổ đổi ở ô khác (Bước 2 ghi cột máy, thêm thửa, tab khác lưu thửa khác) → vẫn lưu được (`:339`).
143. Máy: hai yêu cầu lưu hai thửa cùng lúc đều vào sổ, không lỗi, không để file tạm (T1-108 `:688`, T4-103 `:733`).
144. Máy: sao lưu `theo_doi/sao_luu/THEO_DOI_GCN_<giờ tới micro giây>.xlsx` trước khi ghi; hai lần lưu cùng giây giữ hai bản (`tests/test_rs_he_thong.py:441`).
145. Máy: sổ bị ghi ở nơi khác giữa lúc nạp và lúc đổi tên → không ghi, báo `Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại (thay đổi vẫn còn trên bảng).` (`:747`).
146. Bước 2 chạy ngoài ứng dụng không đè ô trang vừa lưu (T1-106 `:788`, T4-108 `:851`).
147. Máy: thửa trong đệm không còn trong sổ → ghi các thửa còn lại, bỏ đệm, báo `Không còn trong sổ (ai đó đã xóa dòng?): …` (RV-5 `:1121`).
148. Máy: dòng Mã tờ-thửa trống → không ghi, câu "Dòng có Mã tờ-thửa trống trong sổ…" (T1-105 `:982`).
149. Giá trị so và ghi dạng NFC, cắt khoảng trắng hai đầu; `''` → ô trống (`tests/test_nfc.py:231`).
150. `Hồ sơ GCN/GT`, `Đơn ĐKĐĐ` ghi dạng chữ, giữ số 0 đầu.
151. Ghi sổ giữ công thức `Kiểm tra`, dropdown, định dạng và các sheet khác (`tests/test_tracker_io.py:33`).
152. Kho: ghi kèm giá trị lúc bắt đầu sửa từng ô; ô người khác vừa sửa không bị đè, ô khác vẫn ghi (T1-107 `:374`).
153. Kho: thửa không còn trong sổ → báo trong "Không còn trong sổ…"; sau lưu bỏ nhớ sổ và bỏ đệm (kể cả ô trùng).
154. Kho: Gmail không được chia sẻ địa bàn không thấy sổ qua nhớ đệm của Gmail trước (T7-101c `tests/test_rs_giao_dien.py:224`).
155. Kho: đăng nhập lại / đổi Gmail → dùng kết nối mới ngay (`tests/test_rs_giao_dien.py:293`, `:309`).
156. Đệm không mất khi gõ ô Tìm (`:279`).
157. Đệm không mất khi đổi lọc / đổi trang rồi quay lại (`:292`).
158. Đệm không mất khi sổ đổi mtime (`:325`) hoặc phiên bản Sheet đổi (`:354`).
159. Đệm không mất khi Bước 2 thêm thửa đúng lượt vừa sửa (RV-4 `:1099`).
160. Giá trị gốc của một ô trong đệm là giá trị sổ lúc lần đầu sửa ô đó; sửa tiếp không đổi giá trị gốc (`:117`).
161. Ô sửa về đúng giá trị đang có trong sổ → tự rời đệm (`:117`).
162. Đệm tách theo sổ + sheet; ô chưa lưu của sheet kia không bị ghi nhầm sang sheet đang xem (B15).
163. ↻ Đọc lại: đọc lại sổ, bỏ đệm, bỏ khung kết quả (`:314`).
164. Đổi địa bàn ở tab khác → yêu cầu lưu của tab cũ bị từ chối.

**Chặn thao tác**

165. Thứ tự rào khi Lưu (máy): ô bị ghi ngoài → Bước 2 đang chạy → tách thửa không còn → ghi.
166. Máy: runner đang chạy và tham số có `2_gcn_tracker` → `Bước 2 đang chạy trên sổ này, chờ xong.`, đệm còn, file không đổi (`:416`).
167. Kho: lưu được cả khi Bước 2 đang chạy.
168. Có lỗi kiểm giá trị → nút `Lưu vào sổ theo dõi` khóa.
169. Ba câu quy tắc (`Chưa cấp GCN → Đã thu GCN phải là Không áp dụng`, `Báo mất: ghi lý do chưa thu, không đánh Không áp dụng`, `Đã xác minh nhưng trống chủ sử dụng`) chỉ cảnh báo, không chặn lưu.
170. File đang mở trong Excel → `Không ghi được: file đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).`, đệm còn (`:432`).
171. `KeyError / ValueError` → `Không lưu được: <câu> (chưa ghi gì; thay đổi vẫn còn trên bảng).`; `OSError` khác → `Không ghi được sổ: <câu> — thay đổi vẫn còn trên bảng, bấm Lưu lại.` (`:772`).
172. Kho: lỗi lưu → `Không lưu được lên kho: <câu> (thay đổi vẫn còn trên bảng)`, đệm còn.
173. Chưa có sổ → `Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.` (kho: `Chưa có sổ theo dõi trên kho. …`) (`tests/test_ui_pages.py:35`).
174. Sổ trên kho còn là .xlsx → câu "… chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây."
175. Lỗi đọc sổ trên kho → `Không đọc được sổ trên kho Drive: <câu> — kiểm mạng rồi tải lại trang (F5); …`, không traceback (T2-209 `:1026`).
176. Sổ mất sheet `THEO DÕI` → câu `Sổ <tên file> không có sheet "THEO DÕI" …`, không traceback (T1-109 `:1012`).
177. Cột từ Bước 1, `STT`, `Kiểm tra`, `Mở hồ sơ` khóa; không thêm / xóa dòng trên trang.
178. Mở hồ sơ (máy) chỉ mở thư mục `ho_so/<Mã>/` của một phiên thuộc địa bàn; mã `.` / `..` bị từ chối (B16).

**Hiển thị**

179. Sổ cấu trúc cũ → cảnh báo "Sổ còn cấu trúc cũ, chưa có cột <danh sách> — …" (kho thêm `, bằng tài khoản kho`); cột thiếu hiện trống và khóa (`tests/test_tracker_io.py:199`).
180. Ô Sheet chỉ ở máy và chỉ khi sổ có `HỒ SƠ OCR`; mục `Thửa phân loại` / `Hồ sơ OCR` (`:185`).
181. Lọc `Hồ sơ GCN/GT`: Đã nộp = có mã hoặc `Đã thu GCN` = "Đã thu GCN" (`:159`).
182. Lọc `Đơn ĐKĐĐ`: Đã nộp = có mã hoặc `Đã thu CCCD` = "Đã thu CCCD"; hai ô cùng Chưa nộp = chưa nộp gì (`:159`).
183. Ô Tìm: năm cột, không dấu, dấu gộp / rời đều khớp, không phân biệt hoa thường (`tests/test_nfc.py:429`).
184. `Chỉ dòng có cảnh báo` = `Kiểm tra` khác rỗng.
185. Lọc, ô Mở hồ sơ và `Kiểm tra` tính trên giá trị đã lưu; ô đang sửa không làm dòng rời / vào bộ lọc.
186. Đổi sheet / lọc / Tìm / ô tích → về trang 1; trang vượt số trang → trang cuối (`:135`).
187. 500 dòng mỗi trang; thanh phân trang chỉ khi hơn một trang; nút đầu / trước khóa ở trang 1, sau / cuối khóa ở trang cuối; ô `Trang p / n` (`:135`).
188. Câu `Dòng a–b / N` (N = số dòng khớp lọc, nhóm nghìn bằng dấu cách); không khớp → `Không có dòng nào khớp bộ lọc.` (`tests/test_ui_pages.py:829`).
189. 30 cột đúng thứ tự: `Mở hồ sơ` ghim đầu, `STT`, 13 cột Bước 1, 14 cột nhập tay theo `MANUAL_COLUMNS`, `Kiểm tra`; dòng theo thứ tự trong sổ.
190. Sáu cột ẩn sẵn vẫn có trong bảng và bật lại được (`:268`).
191. Năm ô chọn đúng danh sách, để trống được.
192. `Kiểm tra` tính lại bằng `check_rules` lúc nạp.
193. Ô đang sửa chưa lưu phủ lên dòng hiển thị, kể cả sau khi đổi lọc / trang rồi quay lại (`:292`).
194. Dòng nhắc `Còn n thửa chưa lưu — đổi lọc, ô Tìm hay trang vẫn giữ; bấm "Lưu vào sổ theo dõi" dưới bảng để ghi, "↻ Đọc lại" để bỏ.` khi đệm có ô.
195. Khối lưu: `n thửa có thay đổi chưa lưu: <tối đa 10 mã>[ …]`; cảnh báo quy tắc tính trên dòng đã phủ thay đổi.
196. Sau lưu: `Đã lưu N thửa lên Google Sheet.` / `Đã lưu N thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn).`, giữ tới khi sửa tiếp (T1-103 `:957`, `:398`).
197. Khung kết quả có từng ô trùng `<Mã tờ-thửa> — "<cột>": <lý do>[ (trên Sheet giờ là "…")] — không ghi đè, xem lại rồi sửa nếu cần.` và cảnh báo lớp bảng.
198. Mở hồ sơ: ưu tiên `Hồ sơ GCN/GT` + `Phiên GCN/GT`, không có thì `Đơn ĐKĐĐ` + `Phiên ĐKĐĐ`; không mã → ô trống (`:213`).
199. Mở hồ sơ (máy): mở thư mục trong trình quản lý file của máy chủ, phiên trống / sai → tìm mọi phiên; báo `Đã mở thư mục hồ sơ <mã> (phiên <phiên>) …` (`:213`).
200. Mở hồ sơ (máy) không thấy → câu "Không thấy thư mục hồ sơ <mã>[ trong phiên <phiên>] trên máy này…" hiện đủ lâu để đọc (A9).
201. Mở hồ sơ (kho): liên kết thư mục Drive; không thấy → trang tìm kiếm Drive theo mã (`:249`).
202. Kho: nút mở Google Sheet với tooltip `Mở Google Sheet <đường dẫn sổ> trên kho (lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet)`; chỉ sheet `THEO DÕI`.
203. Tooltip ↻: `Đọc lại sổ từ file; bỏ các ô chưa lưu` / `Đọc lại sổ trên kho; bỏ các ô chưa lưu` (`tests/test_rs_ra_soat_ocr.py:1168`).
204. Nạp sổ có vòng chờ `Đang đọc sổ…` / `Đang đọc sổ trên kho…` / `Đang kết nối kho Drive…`; lưu có trạng thái "đang lưu".
205. Kho: sửa ô không gọi kho trong 15 giây; Lưu bỏ nhớ phiên bản sổ (`tests/test_hieu_nang_kho_ui.py:367`).
206. Nhớ đệm sổ tối đa 2 bản khi sổ đổi ngoài nhiều lần (`:1165`).
207. Trang không nói "cột xanh / cột vàng" khi bảng không tô màu (`tests/test_rs_ra_soat_ocr.py:1189`).

## E. Độ tin cậy của bản đặc tả theo từng mục

**Rà soát OCR**

| Mục | Mức | Lý do |
|---|---|---|
| 1. Mục đích | cao | Khớp mã và tài liệu. |
| 2. File nguồn, logic phải tách | cao | Số dòng và mọi dẫn hàm đã mở đều đúng; danh sách logic trong file view đủ. |
| 3. Bố cục, thành phần | cao | Đủ 29 lời gọi thành phần, nhãn và tooltip nguyên văn; thiếu sáu câu vòng chờ và vài chi tiết khung ảnh (B18, B19). |
| 4. Trạng thái, nhớ đệm | cao | Khóa, giới hạn, điều kiện vô hiệu khớp; thiếu việc `rs_xung_dot` chỉ khóa theo ID (B21). |
| 5. Thao tác → hàm → API | vừa | Dẫn hàm đúng; phần API thiếu `_goc`, kiểm phía máy chủ, an toàn đường dẫn ảnh, ID thật của dòng mới, và lệch ngữ nghĩa `phien_ban` khi xóa (A6, B1, B3, B7, B11). |
| 6. Việc nền | vừa | Sai "chạy lại ngay" và "mọi câu có đuôi", thiếu ba câu; chưa thấy rủi ro đè JSON và khóa theo phiên (A4, A5, B9, B10). |
| 7. Khác biệt theo chế độ | cao | Phân tích rào runner (kể cả lỗ `--don-vi`) đúng; thiếu nhãn ảnh dòng đơn ở kho và ba rào cấp ứng dụng (A7, B13). |
| 8. Chỗ lách Streamlit | cao | Khớp mã; mười hành vi phải giữ đều có căn cứ. |
| 9. Quy tắc nghiệp vụ, chốt an toàn | vừa | Thứ tự rào và câu chữ đúng; sai ở ô ngày "chữ không đọc được", trạng thái ngoài danh mục, "mọi lỗi qua cau_loi"; thiếu các lỗ của chế độ kho (A1–A3, B4–B6). |
| 10. Test | cao | Bao phủ đúng, đếm lệch nhỏ (A8). |
| 11. Tài liệu | cao | Dòng dẫn đúng; còn chín chỗ lệch chưa nêu (B.3). |
| 12–13. Thành phần dùng chung, độ lớn, rủi ro | vừa | Hợp lý; rủi ro thiếu gửi trùng, quyền Gmail trên nhớ đệm, đúng ID khi xóa. |

**Sổ theo dõi**

| Mục | Mức | Lý do |
|---|---|---|
| 1–2. Mục đích, file nguồn | cao | Khớp mã, mọi dẫn hàm đúng. |
| 3. Bố cục, thành phần | cao | Đủ 12 thành phần, câu nguyên văn; sót việc tab báo lỗi cũng tự đóng (A9). |
| 4. Trạng thái | cao | Khớp; thiếu "đệm theo từng sheet, sheet kia không được nhắc" (B15). |
| 5. Thao tác → API | vừa | Đúng hàm; chưa nói phép so giá trị gốc phải nằm trong khóa, cột sổ chưa có, an toàn Mở hồ sơ (A10, B14, B16). |
| 6–7. Việc nền, chế độ | cao | Khớp mã và test. |
| 8. Chỗ lách, hành vi phải giữ | cao | Riêng ý 8 "không bao giờ ghi đè" mạnh hơn mã ở chế độ máy (A10). |
| 9. Quy tắc, chốt an toàn | cao | Thứ tự rào và câu lỗi đúng; thiếu ba nguồn câu và hai lý do xung đột (B27, B30). |
| 10–11. Test, tài liệu | cao | Đếm lệch nhỏ (A11); mục 5 `docs/giao-dien.md` khớp mã. |
| 12–13. Thành phần dùng chung, độ lớn | cao | Hợp lý; nên thêm rủi ro gửi trùng và quyền Gmail trên nhớ đệm. |
