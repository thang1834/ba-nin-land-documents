> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

> **Phần 04 — ba trang "Tiếp nhận hồ sơ", "Nhập đơn đăng ký", "Đổi tên theo mã GCN".**
> Đặc tả chuyển giao diện Streamlit → máy chủ FastAPI + ứng dụng một trang Nuxt UI (Vue 3). Chỉ mô tả cái đang có và hành vi phải giữ; không thiết kế lại.
>
> **Commit đã đọc: `958c9c2`** (`git rev-parse --short HEAD`, nhánh `claude/doi-ten-goi-y-theo-may`, 10/11/2026). File trên đĩa lúc đọc trùng HEAD (so `git show HEAD:<file>` với file trên đĩa, kiểm lại lần hai ngay trước khi ghi đặc tả) cho mọi file nêu ở mục 2 của từng trang.
> `origin/main` lúc đọc ở `87b3579` (đã gộp PR #130 = chính nhánh này, và PR #129). So với `origin/main`: file của trang **Tiếp nhận** và **Đổi tên** giống hệt; riêng trang **Nhập đơn** có `ui/core/don_dang_ky.py`, `scripts/3_generate_forms.py`, `tests/test_nhap_don.py` đã khác (PR #129, commit `2ed385f`) — chi tiết ở phần Nhập đơn, mục 2. Người viết code mới nên lấy `origin/main` làm gốc và đối chiếu lại số dòng.
>
> Quy ước trong tài liệu này: `file:dòng` theo commit `958c9c2`. **PHẢI GIỮ** = hành vi nghiệp vụ / chốt an toàn không được rơi khi chuyển. **Mẹo Streamlit** = chỉ có vì giới hạn của Streamlit, sang Vue làm tự nhiên, không cần chép. Endpoint là đề xuất sơ bộ (`/api/<trang>/<việc>`), người điều phối chốt quy ước chung.

---

# Tiếp nhận hồ sơ — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Người vận hành ngồi tại máy tính (máy này cũng là "máy chủ tiếp nhận" trong Wi-Fi cơ quan) dùng trang để: mở / đóng phiên nhận hồ sơ cho điện thoại (PIN dùng chung + mã QR), xem hồ sơ điện thoại gửi về theo ngày, **kiểm và sửa mã hồ sơ** (số phát hành GCN do máy tự đọc từ ảnh bìa), rồi **chuyển** hồ sơ đã Hoàn tất vào thư mục quét của thôn và chạy Bước 4 (OCR) lần lượt từng thôn. Người chụp dùng một trang web khác trên điện thoại (`data/templates/may_chu/`, do máy chủ tiếp nhận phục vụ — **không thuộc phần viết lại này**). Trang chỉ dùng ở chế độ máy (không kho Drive).

## 2. File nguồn

| File | Dòng | Vai trò | Dùng lại / viết lại |
|---|---|---|---|
| `ui/views/10_tiep_nhan.py` | 393 | Trang Streamlit: CSS, thẻ kết nối, danh sách + khung chi tiết, khối chuyển, hàng đợi OCR | **Viết lại toàn bộ** (Vue). Logic nghiệp vụ lẫn trong file cần tách ra — xem dưới |
| `ui/core/tiep_nhan.py` | 290 | Phần thuần (không import streamlit): gọi máy chủ tiếp nhận ở `127.0.0.1:<MAY_CHU_CONG>`, đọc vùng chờ, sửa mã, chuyển, mở tường lửa, khởi động máy chủ | **Dùng lại nguyên** làm lớp dịch vụ của các endpoint mới |
| `ui/core/commands.py` | 313 | Dựng lệnh Bước 4 (`build_argv` :137, `_build_argv` nhánh bước 4 :232–266), nhãn bước (`nhan_buoc` :36), kiểm model OCR (`ket_noi_ocr` :91, nhớ 30 giây), biến môi trường địa bàn (`moi_truong_chay` :293) | Dùng lại (thuần Python) |
| `ui/core/runner.py` | 153 | `JobRunner` một việc một lúc (`status` :49, `start` :66, `stop` :107), `get_runner` :138 | Dùng lại; thuộc nền móng (khung chạy việc) |
| `ui/core/paths.py` | 341 | `tren_kho` :44, `co_dia_ban` :33, `ten_hien_dia_ban` :37, `rel` :311 | Dùng lại |
| `ui/core/thong_bao.py` | 104 | `cau_loi` :72, `cau_chuoi` :51 — câu lỗi tiếng Việt không lộ code | Dùng lại ở tầng API (mọi lỗi trả `{"loi": "<câu>"}`) |
| `scripts/may_chu_tiep_nhan.py` | 71 | Tiến trình máy chủ tiếp nhận (uvicorn, `0.0.0.0:8510`), `kiem_moi_truong` :40 từ chối chế độ kho / bản chỉ Rà soát / bản chỉ Đổi tên | **Giữ nguyên**, không gộp vào FastAPI giao diện |
| `scripts/may_chu/ung_dung.py` | 360 | Ứng dụng FastAPI cho điện thoại (`/api/…`, cookie thiết bị) + API quản trị chỉ nhận từ chính máy (`/quan-tri/…`) | Giữ nguyên |
| `scripts/may_chu/kho_tam.py` | 367 | Vùng chờ `data/<địa bàn>/tiep_nhan/<YYYY-MM-DD>/<id>/ho_so.json` + ảnh; trạng thái, `dat_ma` :290, `tom_tat` :352 | Giữ nguyên |
| `scripts/may_chu/chuyen.py` | 82 | `kiem_trung` :17, `chuyen_vao_ho_so_quet` :43 (dựng PDF rồi một lệnh `rename`) | Giữ nguyên |
| `scripts/may_chu/thiet_bi.py` | 194 | Sổ thiết bị + phiên (PIN dùng chung): `mo_phien` :89, `dong_phien` :99, `danh_sach` :172 | Giữ nguyên |
| `scripts/may_chu/mang.py` | 41 | `ip_lan` :9, `url_dien_thoai` :23, `qr_png` :28 (segno) | Giữ nguyên |
| `scripts/may_chu/goi_y_ma.py` | 169 | Đọc mã bằng RapidOCR; trang chỉ dùng `TEN_LY_DO` :29 (câu lý do cần kiểm) | Giữ nguyên |
| `mo_cong_tiep_nhan.ps1`, `chay_giao_dien.bat` | — | Mở cổng tường lửa (`-TuDong`); bat chạy kèm máy chủ tiếp nhận | Giữ; bat do người điều phối xử lý khi đổi cách khởi động |

**Logic nghiệp vụ đang nằm trong file view, phải tách ra thành hàm thuần (đặt vào `ui/core/tiep_nhan.py` hoặc tầng API) trước khi viết Vue:**

- `_thuoc(r, loc)` (`10_tiep_nhan.py:205–214`) — quy tắc lọc: *Cần kiểm mã* = `can_kiem`; *Chờ chuyển* = trạng thái `Chờ chuyển` / `Trùng mã` / `Lỗi chuyển`; *Đang chụp*; *Đã chuyển*.
- Chọn hồ sơ mở sẵn (`:221–223`): hồ sơ đang chọn không còn trong danh sách lọc → hồ sơ **cần kiểm đầu tiên**; không có thì hồ sơ đầu tiên **đã có ảnh** (GCN hoặc GT > 0); không có thì dòng đầu.
- Hồ sơ kế tiếp sau khi lưu mã (`:306–307`): hồ sơ cần kiểm kế tiếp trong danh sách đang lọc, **vòng lại từ đầu** (`hang[vi_tri+1:] + hang[:vi_tri]`); hết cần kiểm thì dòng kế (`ids[min(vi_tri+1, len-1)]`).
- Mã điền sẵn trong ô (`:289`): mã hiện tại, trừ khi mã bắt đầu `CHUARO_` → điền mã máy đọc (`ma_goi_y`) hoặc để trống.
- Dấu ⚠ ở dòng danh sách (`:242`): số trang GCN không thuộc (0, 2) và trạng thái khác `Đang chụp`.
- Điều kiện khóa nút Chuyển và câu lý do (`:317–339`).
- Vòng chuyển từng hồ sơ + dựng bảng kết quả (`:340–348`).
- Hàng đợi OCR từng thôn (`:359–385`, đang là `st.fragment` chạy trong tab trình duyệt).
- Số "Chờ chuyển" của dải số (`:184`): `cho_chuyen + trung + loi_chuyen`.

**Quan hệ với máy chủ điện thoại (đủ để viết tầng API mới):**

- Trang **gọi** máy chủ qua `tiep_nhan.goi_may_chu` (`tiep_nhan.py:28`; header `X-GTDD: 1`, timeout 2 giây, riêng chuyển 60 giây; không nối được → ngoại lệ `MayChuTat` :20): `GET /api/suc-khoe` (`ung_dung.py:180` — công khai, **không có PIN**), `GET|POST|DELETE /quan-tri/phien` (`:315–327` — có PIN), `GET /quan-tri/thiet-bi` (`:329`), `DELETE /quan-tri/thiet-bi/{id}` (`:333`), `PUT /quan-tri/ho-so/{id}/ma` (`:345`), `POST /quan-tri/ho-so/{id}/chuyen` (`:354`).
- Trang **không gọi**: `POST /quan-tri/pin` (PIN một lần — `tiep_nhan.tao_pin` :54 có nhưng view không dùng), `GET /quan-tri/qr.png` (trang tự vẽ QR bằng `mang.qr_png`), `GET /quan-tri/ho-so` (trang đọc thẳng file).
- Trang **đọc thẳng đĩa**: `ho_so.json` của từng hồ sơ trong `cfg.can_dia_ban()['TIEP_NHAN_DIR'] / <ngày>` (`tiep_nhan.kho` :182, `kho_tam.liet_ke_ngay` :99) và ảnh trang `GCN n.jpg` / `GT n.jpg`, ảnh nhỏ `_thu_nho/` (`kho_tam.duong_dan_anh` :118, `duong_dan_thu_nho` :121).
- **Một người ghi**: máy chủ đang chạy → sửa mã / chuyển đi qua API cục bộ (tiến trình máy chủ ghi `ho_so.json`); máy chủ tắt → gọi thẳng `kho_tam.dat_ma` / `chuyen.chuyen_vao_ho_so_quet` trong tiến trình giao diện (`tiep_nhan.sua_ma` :243, `chuyen` :262). Không bao giờ hai tiến trình cùng ghi một `ho_so.json`. **PHẢI GIỮ.**
- Ranh giới của máy chủ (`ung_dung.ranh_gioi` :106–125): yêu cầu không phải GET phải có `X-GTDD: 1` và `Origin` (nếu có) cùng host với `Host`; `/quan-tri/*` chỉ nhận từ `127.0.0.1` / `::1` (`may_nay` :134). Hệ quả: **trang Vue trong trình duyệt không gọi thẳng cổng 8510 được** (khác origin → 403 "Yêu cầu đến từ trang web khác, không nhận"; không có CORS) — mọi thao tác phải đi qua FastAPI giao diện, tầng này gọi `core/tiep_nhan.py` như Streamlit hiện làm.
- Chuyển hồ sơ: dựng gói trong `tiep_nhan/_chuyen/<id>/<Mã>/` (`<Mã> - GCN.pdf`, `<Mã> - GT.pdf` bằng `ingest.ghep_pdf`) rồi **một lệnh `rename`** sang `dau_vao/ho_so_quet/<thôn>/<Mã>/` (`chuyen.py:55–75`); ảnh gốc ở lại vùng chờ. Kết quả: `da_chuyen` / `trung` (kèm lý do) / `loi_chuyen`.

## 3. Bố cục và thành phần (từ trên xuống)

**Chặn đầu trang** (`:28–34`):
- `paths.tren_kho()` → khung thông tin: "Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy: ảnh chụp từ điện thoại lưu trên máy chủ rồi ghép thành PDF; chế độ kho Drive chưa hỗ trợ." rồi dừng.
- Chưa chọn địa bàn → cảnh báo: "Chưa chọn địa bàn — chọn ở thanh bên rồi tải lại trang." rồi dừng.

**A. Tiêu đề `Nhận hồ sơ từ điện thoại`** (`:102`). Ngay dưới: kết quả lần bấm *Mở nhận hồ sơ* vừa rồi, mỗi bước một khung xanh / đỏ dạng `<Bước>: <câu>` (`:109–110`; bước = `Tường lửa` / `Máy chủ` / `Phiên`, câu lấy từ `tiep_nhan.py:99–174`).

**B. Thẻ kết nối** (khung viền bo 16 px, `:112–170`) — hai trạng thái:

*B1. Đang nhận* (máy chủ trả lời **và** `phien.mo`):
- Hàng đầu: chấm xanh `#10a37f` có quầng + chữ đậm **Đang nhận hồ sơ** + chữ nhỏ xám `từ HH:MM · N điện thoại · <tên địa bàn có dấu>` (`:115`); góc phải nút popover **Đóng nhận hồ sơ** → trong popover: cảnh báo "Đóng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; hồ sơ đã nhận vẫn còn. Điện thoại muốn chụp tiếp phải ghép nối lại sau khi mở." + nút chính **Xác nhận đóng** (`:117–125`) → thông báo nổi "Đã đóng nhận hồ sơ, thu hồi N điện thoại".
- Hai cột 3 : 1. Trái: nhãn nhỏ "PIN dùng chung cho mọi điện thoại"; **PIN 6 ô số** (mỗi chữ số một ô 46 × 58 px, chữ 30 px, đọc được từ xa); danh sách đánh số ba bước: "Trên điện thoại cùng Wi-Fi, mở app Camera và quét mã QR bên phải" / "Bấm liên kết hiện ra — trang chụp hồ sơ mở với PIN điền sẵn" / "Đặt tên điện thoại rồi bấm **Ghép nối** (giữ 12 giờ)"; dòng phụ "Không quét được: mở `<URL máy chủ>` rồi gõ PIN." (`:128–133`). Nếu máy chủ không đọc mã tự động (`sk.goi_y_ma` sai): chú thích "Máy chủ không đọc mã tự động (RapidOCR tắt hoặc chưa cài) — mã hồ sơ sẽ là CHUARO_… chờ sửa ở dưới." (`:134–135`). Phải: ảnh **mã QR** (URL `http://<IP LAN>:8510/?pin=<PIN>`) trong khung trắng viền (`:136–140`).
- Dưới một đường kẻ, chỉ khi có thiết bị còn hạn (`con_han`): nhãn "Điện thoại đang ghép nối (N)"; mỗi máy một hàng `**<tên>** · <IP> · dùng lần cuối HH:MM` + nút chữ **Thu hồi** (chú giải: "Điện thoại này phải ghép nối lại bằng PIN") — không có bước xác nhận (`:141–154`).

*B2. Chưa mở* (`:155–170`):
- Máy chủ chạy nhưng phiên đóng: chấm xám + **Chưa mở nhận hồ sơ** + tên địa bàn; đoạn "Máy chủ tiếp nhận đang chạy nhưng điện thoại chưa ghép nối được. Bấm **Mở nhận hồ sơ** để tạo PIN dùng chung và mã QR."
- Máy chủ tắt: chấm xám + **Máy chủ tiếp nhận chưa chạy** + tên địa bàn; đoạn "Bấm **Mở nhận hồ sơ**: tự mở cổng trên tường lửa Windows (lần đầu Windows hỏi quyền quản trị — bấm Yes), khởi động máy chủ và tạo PIN dùng chung cho điện thoại. Hồ sơ đã nhận vẫn xem và chuyển được ở dưới."
- Nút chính **Mở nhận hồ sơ** → vòng chờ "Đang mở cổng tường lửa, khởi động máy chủ…" → kết quả từng bước hiện ở mục A.

**C. Hàng tiêu đề `Hồ sơ nhận được` + ô `Ngày`** (ô ngày `DD/MM/YYYY`, mặc định hôm nay, không giới hạn khoảng; `:175–177`). Đọc hồ sơ lỗi → khung đỏ (câu qua `thong_bao.cau_loi`) rồi dừng.

**D. Dải số** (khung viền, năm ô số; `:185–190`): **Hồ sơ** (chú giải "Hồ sơ điện thoại tạo trong ngày (không tính đã hủy)"), **Chờ chuyển** ("Đã Hoàn tất trên điện thoại, chưa vào thư mục quét (kể cả trùng mã / lỗi chuyển)"), **Đã chuyển**, **Cần kiểm mã** ("Máy đọc mã chưa chắc hoặc không đọc được — đối chiếu ảnh bìa rồi sửa"), **Điện thoại**. Khi có hồ sơ: một dòng chú thích `Theo thôn: <thôn> <n> · … | Theo điện thoại: <tên> <n> · … | <a> trang GCN, <b> trang GT` và ` · <k> mã đã sửa tay` nếu có (`:191–194`).
Ngày không có hồ sơ → chữ xám rồi **dừng trang** (không vẽ phần dưới): hôm nay "Chưa có hồ sơ nào hôm nay. Bấm Mở nhận hồ sơ, điện thoại quét QR để ghép nối, chọn thôn, chụp GCN rồi GT, bấm Hoàn tất."; ngày khác "Chưa có hồ sơ nào trong ngày này." (`:195–199`).

**E. Dải lọc** (nút chọn một, nhãn cố định, không ghi số): **Tất cả** / **Cần kiểm mã** / **Chờ chuyển** / **Đang chụp** / **Đã chuyển** (`LOC` :26, `:217`).

**F. Hai cột 2 : 3.**

*F1. Danh sách hồ sơ* (trái; cuộn trong khung cao 560 px khi quá 9 dòng; `:232–246`). Thứ tự của `tiep_nhan.ho_so_ngay` (`tiep_nhan.py:200–206`): cần kiểm (chưa chuyển) → chờ chuyển / trùng / lỗi chuyển → đang chụp → đã chuyển; trong mỗi nhóm theo giờ tạo **tăng dần** (cũ trước). Mỗi dòng là một nút chữ canh trái: `**<mã hoặc (chưa có mã)>** <thôn> · <HH:MM> · GCN <n> · GT <m>` (+ ` ⚠`), chữ dài cắt "…"; bên phải là **viên trạng thái**: hồ sơ cần kiểm → viên đen đặc chữ trắng **Cần kiểm**; còn lại theo trạng thái (`VIEN` :25): *Chờ chuyển* viền đậm, *Đang chụp* viền gạch, *Đã chuyển* nền xám chữ nhạt, *Trùng mã* / *Lỗi chuyển* viền đen. Dòng đang mở nền xám `#ececec`. Mục lọc rỗng: "Không có hồ sơ nào ở mục <tên mục>."

*F2. Khung chi tiết* (phải; khung viền bo 16 px; `:248–312`):
- Chưa chọn được hồ sơ: "Chọn một hồ sơ ở danh sách bên trái."
- Hàng đầu: mã cỡ 26 px (chưa có → "(chưa có mã)" xám) + viên trạng thái **thật** (không thay bằng "Cần kiểm") + nút **‹ Trước** / **Sau ›** (đi theo danh sách đang lọc; khóa ở hai đầu).
- Hộp xám lý do, hiện khi hồ sơ cần kiểm, hoặc có ghi chú và chưa chuyển (`:263–264`): nội dung `ghi_chu` của `tiep_nhan.bang` (`tiep_nhan.py:209–224`) — câu của `goi_y_ma.TEN_LY_DO` ("Trang GCN đầu là trang nội dung — chụp lại bìa trước", "Đọc ra nhiều mã khác nhau", "Chỉ một lần đọc ra mã", "Chữ mờ, máy đọc không chắc", "Mã có chữ bị đoán thành số (O→0…)", "Mã chỉ có một chữ cái đầu — kiểm lại", "Một phần ảnh không đọc được", "Trùng mã với hồ sơ khác trong ngày", "Máy chủ không có RapidOCR", "Không đọc được mã trên ảnh bìa"); hồ sơ cũ không có lý do: "Mã máy đọc chưa chắc — đối chiếu ảnh bìa rồi sửa" / "Không đọc được mã — gõ mã từ ảnh bìa"; nối thêm `; <lý do trùng / lỗi chuyển>` nếu có; không có gì thì "Cần kiểm mã".
- Ảnh trang: các trang xếp GCN trước rồi theo số thứ tự; hơn một trang → dải chọn trang `GCN 1`, `GCN 2`, `GT 1`… (mặc định trang đầu = GCN 1); ảnh **gốc** của trang (thiếu thì ảnh nhỏ), nền xám, cao tối đa 460 px giữ tỉ lệ; không thấy file: "Không thấy ảnh <loại> <số>"; hồ sơ chưa có trang: "Điện thoại chưa gửi trang nào."
- Hồ sơ **đã chuyển**: chỉ chú thích "Đã chuyển vào `<thư mục đích>` — đổi mã sau khi chuyển: đổi tên thư mục trong `dau_vao/ho_so_quet/<thôn>/` trước khi OCR." — không có ô sửa mã.
- Hồ sơ **chưa chuyển** (mọi trạng thái khác, kể cả đang chụp): form một hàng — ô **Mã hồ sơ** (chữ mờ "Ví dụ: AA 00305474"; chú giải "Số phát hành GCN in ở góc bìa (2 chữ cái + 6 hoặc 8 chữ số)") + nút chính **Lưu mã**. **Phím tắt: Enter trong ô = Lưu mã.** Dưới form: chú thích `Máy đọc: <mã máy đọc | (không đọc được)>` + ` · ứng viên khác: a, b` (nếu có) + ` · Enter để lưu và sang hồ sơ cần kiểm kế tiếp`. Lưu lỗi → khung đỏ tại chỗ (câu của máy chủ / `kho_tam.LOI_MA` :32: "Mã hồ sơ phải có chữ số, không chứa \ / : * ? " < > |, tối đa 40 ký tự (ví dụ AA 00305474)"). Lưu được → thông báo nổi "Đã lưu mã <mã>", tự mở hồ sơ kế; nếu mã trùng nơi khác → khung vàng `<mã>: <câu cảnh báo của chuyen.kiem_trung>` (hiện một lần).
- Dòng cuối: `<tên điện thoại> · <HH:MM tạo> · <n> trang · ảnh ở <đường dẫn thư mục hồ sơ tương đối thư mục dự án>`.

**G. Khối hành động** (nền xám, viền, bo 14 px; `:317–348`):
- Ô tích **Chuyển cả hồ sơ chưa kiểm mã** (mặc định tắt; **khóa khi không có hồ sơ chờ nào cần kiểm**; chú giải "Hồ sơ mã CHUARO_… hoặc máy đọc chưa chắc vẫn chuyển — sau này đổi tên thư mục trong ho_so_quet trước khi OCR").
- Nút chính **Chuyển vào thư mục quét và OCR** (rộng 1/3) + chú thích bên phải. Nút **khóa** kèm lý do (cũng là chú giải của nút), xét theo thứ tự:
  1. đang có việc chạy: "Đang chạy <nhãn việc> — chờ xong rồi chuyển."
  2. không có hồ sơ chờ: "Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất)."
  3. mọi hồ sơ chờ đều cần kiểm mà chưa tích ô: "Còn N hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã"."
- Không khóa: "Chuyển A hồ sơ; B hồ sơ cần kiểm mã để lại." hoặc "Chuyển A hồ sơ vào thư mục quét của thôn rồi chạy Bước 4 cho từng thôn."; thêm dòng "N hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển." nếu có.
- **Không có hộp xác nhận** trước khi chuyển.

**H. Kết quả chuyển** (`:350–357`): dòng `**Kết quả chuyển:** N đã chuyển` (+ `, M không chuyển (xem Ghi chú)`), bảng cột **Mã / Thôn / Kết quả / Ghi chú** (Kết quả: `✓ Đã chuyển` / `✗ Trùng — không chuyển` / `✗ Lỗi` / hoặc nguyên câu lỗi của máy chủ), nút **Ẩn kết quả**. Bảng còn đó tới khi bấm Ẩn hoặc tải lại trang.

**I. Dòng trạng thái hàng đợi OCR** (chỉ khi hàng đợi còn thôn; `:359–385`): "Đang chạy <nhãn> — <thời gian>; còn N thôn chờ OCR: <thôn…>. Xem chi tiết ở trang Chạy bước OCR."; hoặc khung vàng "Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR (<lý do>) — chạy Bước 4 cho thôn <…> ở trang Chạy bước OCR khi có kết nối."; hoặc khung đỏ câu lỗi.

**K. Mục gập `Hồ sơ đã chuyển trong ngày (N)`** (đóng sẵn; `:387–393`): bảng **Mã / Thôn / Thư mục / Lúc** + chú thích "Đổi mã sau khi đã chuyển: đổi tên thư mục trong `dau_vao/ho_so_quet/<thôn>/` trước khi OCR; đã OCR rồi thì theo quy tắc Ép chạy lại của Bước 4."

Phím tắt của trang: chỉ có Enter trong ô Mã hồ sơ.

## 4. Trạng thái

| Hiện tại | Nội dung | Mô hình mới |
|---|---|---|
| `session_state['tn_kq_mo']` | Kết quả ba bước của lần bấm Mở, hiện một lần sau khi vẽ lại | Dữ liệu trả về của lời gọi API → trạng thái trong trình duyệt |
| `tn_ngay` | Ngày đang xem | Trạng thái trình duyệt, đi thành tham số `ngay` của API (nên để trên URL trang) |
| `tn_loc` | Mục lọc | Trạng thái trình duyệt |
| `tn_chon` | Id hồ sơ đang mở | Trạng thái trình duyệt |
| `tn_trang_<id>` | Trang ảnh đang xem của từng hồ sơ | Trạng thái trình duyệt |
| `tn_ma_<id>` | Chữ trong ô Mã hồ sơ, khóa theo id để đổi hồ sơ là ô mới | Trạng thái trình duyệt (đặt lại khi đổi hồ sơ) |
| `tn_canh_bao` | Cảnh báo trùng sau khi lưu mã, hiện một lần | Dữ liệu trả về của `PUT …/ma` |
| `tn_ca_chua_kiem` | Ô tích chuyển cả hồ sơ chưa kiểm | Trạng thái trình duyệt → tham số API |
| `tn_ket_qua` | Bảng kết quả lần chuyển gần nhất | Dữ liệu trả về của API chuyển, giữ trong trình duyệt |
| `tn_hang_doi` | Danh sách thôn chờ chạy Bước 4 — **đang sống trong tab trình duyệt** | **Trạng thái tiến trình máy chủ** (đề xuất; xem mục 6 và câu hỏi mở) |
| `JobRunner` (đơn thể theo tiến trình) | Việc đang chạy, nhãn, thời gian, log | Trạng thái tiến trình máy chủ (nền móng) |
| `commands._ket_noi_ocr` | Kết quả kiểm model OCR, khóa = (địa chỉ, khóa API) của các nhà cung cấp, nhớ 30 giây | Giữ nguyên ở máy chủ |
| Tiến trình máy chủ tiếp nhận | Phiên + PIN dùng chung và sổ thiết bị ở `data/_he_thong/tiep_nhan/thiet_bi.json` (đọc một lần vào bộ nhớ tiến trình đó); PIN một lần chỉ trong bộ nhớ | Không đổi |
| Vùng chờ trên đĩa | `ho_so.json` (mỗi lần ghi tăng `rev`), ảnh | Không đổi |

Trang **không dùng `st.cache_data`**: mỗi lượt vẽ đọc lại mọi `ho_so.json` của ngày và gọi máy chủ 4 lần (`suc_khoe`, `phien`, `suc_khoe` lần nữa trong `qr_png → ip_hien`, `thiet_bi`). `tiep_nhan.dau_vet(ngay)` (`:187`) = (ngày, mtime lớn nhất của các `ho_so.json`) được viết sẵn làm khóa nhớ đệm nhưng view chưa dùng — dùng làm ETag / dấu thay đổi cho việc hỏi lại định kỳ ở mô hình mới.

## 5. Thao tác → hàm → API

| Hành động | Hàm Python đang gọi | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang, làm mới thẻ kết nối | `TN.suc_khoe` (`tiep_nhan.py:45`), `TN.phien` (:137), `TN.thiet_bi` (:72), `paths.ten_hien_dia_ban` | Đọc: HTTP `127.0.0.1:8510` | `GET /api/tiep-nhan/ket-noi` → `{may_chu_chay, goi_y_ma, url, phien:{mo, pin, mo_luc, so_thiet_bi}, thiet_bi:[{id, ten, ip, lan_cuoi}], ten_dia_ban}` (một lời gọi thay bốn) |
| Xem mã QR | `TN.qr_png(pin)` (:58) → `mang.qr_png` | — | `GET /api/tiep-nhan/qr.png` → PNG (theo PIN phiên đang mở) |
| Bấm **Mở nhận hồ sơ** | `TN.bat_dau_nhan` (:156) → `luat_tuong_lua_co` (:88), `mo_tuong_lua` (:99), `khoi_dong_may_chu` (:114), `mo_phien` (:148) | Ghi: luật tường lửa Windows (hộp UAC); khởi động tiến trình `may_chu_tiep_nhan.py` (nhật ký `data/_he_thong/log_giao_dien/tiep_nhan.log`); `thiet_bi.json["phien"]` | `POST /api/tiep-nhan/phien` → `{buoc:[{ten, ok, cau}]}` — **có thể mất tới ~3 phút** (mục 6) |
| **Xác nhận đóng** | `TN.dong_phien` (:152) | Ghi `thiet_bi.json` (thu hồi mọi thiết bị, bỏ PIN) | `DELETE /api/tiep-nhan/phien` → `{da_thu_hoi}`; máy chủ không trả lời → `{loi}` |
| **Thu hồi** một điện thoại | `TN.thu_hoi(id)` (:177) | Ghi `thiet_bi.json` | `DELETE /api/tiep-nhan/thiet-bi/{id}` |
| Chọn ngày / tải danh sách | `TN.ho_so_ngay` (:200), `TN.tom_tat` (:227), `TN.bang` (:209) | Đọc `tiep_nhan/<ngày>/*/ho_so.json` | `GET /api/tiep-nhan/ho-so?ngay=YYYY-MM-DD` → `{ngay, dau_vet, tom_tat, ho_so:[{id, gio, thon, thiet_bi, ma, ma_goi_y, ma_ung_vien, can_kiem, so_gcn, so_gt, trang_thai, ten_trang_thai, ghi_chu, trang:[{id, loai, stt}], chuyen:{dich, luc}, thu_muc}]}` đã xếp thứ tự |
| Xem ảnh một trang | `TN.kho().duong_dan_anh` / `duong_dan_thu_nho` (`kho_tam.py:118/121`) | Đọc file JPEG | `GET /api/tiep-nhan/ho-so/{id}/trang/{trang_id}/anh` → JPEG (gốc; thiếu thì ảnh nhỏ; 404 kèm câu) |
| **Lưu mã** (Enter) | `TN.sua_ma` (:243) → máy chủ `PUT /quan-tri/ho-so/{id}/ma`, hoặc `kho_tam.dat_ma` (`kho_tam.py:290`) + `TN.canh_bao_trung` (:257) | Ghi `ho_so.json` | `PUT /api/tiep-nhan/ho-so/{id}/ma` `{ma}` → 200 `{ma, trang_thai, can_kiem, canh_bao}`; 4xx `{loi}` |
| **Chuyển vào thư mục quét và OCR** | Vòng `TN.chuyen(id)` (:262) → `chuyen.chuyen_vao_ho_so_quet` (`chuyen.py:43`); rồi `TN.thon_can_ocr(TN.ho_so_ngay(ngay))` (:279) | Ghi: `dau_vao/ho_so_quet/<thôn>/<Mã>/<Mã> - GCN.pdf` (+ `- GT.pdf`), `ho_so.json` | `POST /api/tiep-nhan/ho-so/{id}/chuyen` → `{trang_thai, ly_do}` gọi lần lượt từ trình duyệt (có tiến độ), hoặc `POST /api/tiep-nhan/chuyen` `{ngay, ca_chua_kiem}` → `{ket_qua:[{ma, thon, ket_qua, ghi_chu}], thon_can_ocr:[…]}` |
| Chạy Bước 4 từng thôn sau khi chuyển | `commands.ket_noi_ocr` (`commands.py:91`), `commands.build_argv(4, {'don_vi': thôn, 'engine': 'llm'})` (:137), `commands.nhan_buoc(4, 'ocr')` (:36), `commands.moi_truong_chay` (:293), `runner.start` (`runner.py:66`) | Chạy `scripts/4_ocr_processor.py --don-vi <thôn> --engine llm` (biến `GTDD_DIA_BAN`) | `POST /api/tiep-nhan/hang-doi-ocr` `{ngay}` (máy chủ tự tính thôn và tự xếp hàng); `GET /api/tiep-nhan/hang-doi-ocr` → `{dang_chay:{nhan, da_chay}, con_cho:[thôn], thong_bao}` |
| **Ẩn kết quả** | xóa `tn_ket_qua` | — | Không cần API |

## 6. Việc chạy lâu / chạy nền

- **Mở nhận hồ sơ** — chạy **đồng bộ** trong lượt trang, có vòng chờ. Giới hạn thời gian từng phần: hỏi luật tường lửa bằng PowerShell ≤ 20 giây; chạy `mo_cong_tiep_nhan.ps1 -TuDong` ≤ 120 giây (chờ người bấm Yes ở hộp UAC, hộp hiện trên chính máy này); hỏi lại luật ≤ 20 giây; chờ máy chủ lên ≤ 20 giây (`khoi_dong_may_chu(cho_giay=20)`). Không hủy được. Mô hình mới: lời gọi API phải cho phép chờ dài (hoặc việc nền trả kết quả từng bước); nút khóa trong lúc chờ.
- **Chuyển** — đồng bộ, lần lượt từng hồ sơ, mỗi hồ sơ tối đa 60 giây (dựng PDF), **không có vòng chờ / tiến độ**. Hàng trăm hồ sơ sẽ lâu. Mô hình mới nên gọi từng hồ sơ để có tiến độ và kết quả từng dòng.
- **Bước 4 từng thôn** — qua `JobRunner` (tiến trình con, một việc một lúc). Hàng đợi hiện là `st.fragment(run_every='3s')` (`:361`), **chỉ tồn tại khi hàng đợi còn thôn**; mỗi 3 giây: việc đang chạy → vẽ lại dòng trạng thái; rỗi → kiểm `ket_noi_ocr`, không gọi được model thì **bỏ cả hàng đợi** và báo; gọi được thì `runner.start` cho thôn đầu, bớt hàng đợi, vẽ lại cả trang. `runner.start` báo đang bận (`RuntimeError`) hoặc tên thôn sai (`ValueError`) → bỏ hàng đợi, báo lỗi.
  - Log và nút dừng của Bước 4 **không có ở trang này** — xem ở trang Chạy bước OCR. Hàng đợi không có nút hủy.
  - Hệ quả của cách làm hiện tại (**hành vi do Streamlit, cần người quyết khi chuyển**; suy từ code và cách fragment hoạt động, chưa chạy thử): hàng đợi nằm trong tab; đóng tab / tải lại trang là mất phần chưa chạy; sang trang khác trong cùng tab thì hàng đợi **đứng lại** tới khi quay về trang Tiếp nhận (dù dòng trạng thái bảo "Xem chi tiết ở trang Chạy bước OCR").
  - Hàng đợi gồm **mọi thôn có hồ sơ "đã chuyển" trong ngày đang xem** (`thon_can_ocr`), kể cả thôn đã chuyển từ lần bấm trước, và kể cả khi lần bấm này không chuyển được hồ sơ nào. Bước 4 chỉ OCR hồ sơ chưa OCR nên chạy lại thôn cũ không tốn hạn mức, nhưng vẫn là một lượt chạy.
- **Tự làm mới định kỳ**: ngoài fragment hàng đợi nói trên, trang **không tự làm mới** — hồ sơ điện thoại vừa gửi chỉ hiện khi người dùng thao tác hoặc tải lại trang. Khối trạng thái việc ở thanh bên (`app.py:243`, 3 giây/lần khi có việc chạy) thuộc nền móng.

## 7. Khác biệt theo chế độ

- **Kho Drive** (`paths.tren_kho()`): trang chỉ hiện câu thông tin rồi dừng (mục 3). Máy chủ tiếp nhận cũng từ chối chạy ở chế độ kho (`may_chu_tiep_nhan.kiem_moi_truong` :40). Không có gì của trang đi lên kho.
- **`BAN_PHAT_HANH`**: không có nhánh riêng trong trang. Bản đóng gói mặc định chế độ kho (`kho.che_do`, `scripts/kho/__init__.py:54–64`) nên trang rơi vào nhánh "chỉ dùng ở chế độ máy" trừ khi máy đặt `KHO_BACKEND=local`. `mo_cong_tiep_nhan.ps1` đi kèm gói Windows.
- **`CHI_DOI_TEN`** / **`CHI_RA_SOAT`**: không có trang này; máy chủ tiếp nhận thoát ngay khi được gọi.
- **Đang có việc chạy** (`runner.status()['running']`): nút Chuyển khóa kèm lý do; hàng đợi OCR chờ. Sửa mã, mở / đóng phiên, thu hồi vẫn làm được.
- **Chưa chọn địa bàn**: `app.py:640–645` chặn trước (khung "Chọn địa bàn ở thanh bên…"); trang còn tự chặn lần nữa (`:32–34`). Máy chủ tiếp nhận đọc địa bàn đang chọn **mỗi yêu cầu** (`ung_dung.CauHinh.dia_ban` :46) — đổi địa bàn ở giao diện là hồ sơ mới của điện thoại vào vùng chờ của địa bàn mới ngay.
- **Nhiều tab cùng mở**: mỗi tab một bộ `tn_*`; hai tab cùng bấm Chuyển → tab sau nhận câu `Hồ sơ đang ở trạng thái "Đã chuyển", chỉ chuyển hồ sơ Chờ chuyển` cho hồ sơ tab trước đã chuyển (an toàn, không chuyển hai lần); cả hai tab cùng xếp hàng OCR cho cùng thôn → Bước 4 chạy hai lượt nối tiếp (lượt sau không còn gì để OCR). Đổi địa bàn ở tab khác: `app.py` nạp lại trang và báo "thao tác vừa bấm KHÔNG được thực hiện" (nền móng).
- **Máy chủ tiếp nhận tắt**: phần hồ sơ theo ngày vẫn xem, sửa mã, chuyển được (ghi thẳng file).

## 8. Chỗ đang phải lách Streamlit

| Mẹo Streamlit hiện tại | Sang Vue |
|---|---|
| Khối `<style>` chèn tay theo lớp `.st-key-…` (`:36–87`), chữ HTML qua `st.markdown(unsafe_allow_html=True)` phải tự `escape` | Thành phần + CSS thường; dữ liệu nối bằng `{{ }}` tự thoát ký tự |
| Dòng danh sách = `st.button` nhãn markdown + viên trạng thái là khối markdown riêng; dòng đang chọn tô màu bằng một quy tắc CSS chèn theo id mỗi lượt (`:237`) | Danh sách có trạng thái chọn; có thể thêm phím ↑ ↓ (không bắt buộc) |
| Nhãn dải lọc không ghi số vì đổi nhãn làm ô về mặc định | Có thể hiện số trên từng mục lọc (cải tiến tự do, không bắt buộc) |
| `st.form(enter_to_submit=True)` + khóa ô theo id để có Enter = lưu và ô mới cho hồ sơ mới (`:290–294`) | `@keydown.enter`; đặt lại ô khi đổi hồ sơ, đưa con trỏ vào ô |
| Thông báo "một lần sau khi vẽ lại" qua `session_state.pop` (`tn_kq_mo`, `tn_canh_bao`) + `st.rerun()` | Dùng thẳng dữ liệu trả về |
| Popover làm hộp xác nhận Đóng | Hộp xác nhận chung |
| `st.spinner` chặn cả trang khi mở phiên | Nút ở trạng thái đang chạy, phần còn lại của trang vẫn dùng được |
| `st.fragment(run_every='3s')` làm hàng đợi OCR trong tab | Hàng đợi ở máy chủ + trình duyệt hỏi trạng thái |
| Ảnh đưa cho Streamlit bằng đường dẫn file | Endpoint trả ảnh; có thể thêm phóng to / kéo (hiện chỉ co vừa khung 460 px) |
| Trang không tự làm mới | Hỏi lại định kỳ theo `dau_vet` (cần người quyết, câu hỏi mở) |

Lỗi nhỏ sẵn có nên sửa luôn khi viết lại (không phải hành vi cần giữ; đọc từ code, chưa chạy thử): `st.error` rồi `st.rerun()` ở nhánh Đóng khi máy chủ không trả lời (`:123–125`) khiến câu lỗi không kịp hiện; `TN.thu_hoi` không bắt `MayChuTat` (`:153`); cảnh báo trùng `tn_canh_bao` chỉ hiện khi hồ sơ kế tiếp là hồ sơ chưa chuyển (`:309–310`); ô Mã hồ sơ không cập nhật khi máy đọc xong mã sau lần vẽ đầu.

**PHẢI GIỮ:**
1. Thứ tự danh sách (cần kiểm trước), hồ sơ cần kiểm đầu tiên **mở sẵn**, Enter / Lưu mã → **tự sang hồ sơ cần kiểm kế tiếp, vòng lại từ đầu**; ‹ Trước / Sau › theo danh sách đang lọc. Đây là luồng kiểm một loạt "gõ + Enter".
2. Mã `CHUARO_…` không điền sẵn vào ô (điền mã máy đọc hoặc trống). Lưu lại đúng mã máy đọc = xác nhận (hết cần kiểm).
3. Ảnh trang lớn nằm cạnh ô mã; mặc định trang GCN 1.
4. Viên trạng thái phân biệt bằng **chữ + kiểu viên**, không chỉ bằng màu; "Cần kiểm" là viên đen đặc.
5. PIN 6 ô số to, ba bước, QR; PIN chỉ lấy qua API quản trị cục bộ.
6. Một nút Mở làm cả ba việc và báo kết quả **từng bước**; Đóng có xác nhận.
7. Quy tắc khóa nút Chuyển và nguyên văn câu lý do (mục 3G).
8. "Một người ghi" (mục 2) và chuyển bằng một lệnh `rename`.
9. Bước 4: đúng lệnh `4_ocr_processor.py --don-vi <thôn> --engine llm`, một thôn một lúc, kiểm `ket_noi_ocr` trước mỗi thôn; không gọi được model thì hồ sơ **vẫn đã chuyển**, chỉ bỏ phần OCR và báo.

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

- Chỉ chế độ máy; phải có địa bàn (mục 3, 7).
- Chỉ chuyển hồ sơ ở nhóm chờ (`cho_chuyen`, `trung`, `loi_chuyen`); hồ sơ `dang_chup` không bao giờ chuyển; hồ sơ **cần kiểm bị để lại** trừ khi tích ô *Chuyển cả hồ sơ chưa kiểm mã* (`:317–323`).
- Hồ sơ `trung` / `loi_chuyen` có trong lô chuyển nhưng máy chủ từ chối (`chuyen.py:46–47`: chỉ chuyển hồ sơ Chờ chuyển) — phải **Lưu mã** trước (kể cả lưu lại đúng mã đó) để hồ sơ về `cho_chuyen` (`kho_tam.dat_ma` :303–304). Cột Kết quả khi đó là nguyên câu của máy chủ.
- Không chuyển khi đang có việc chạy.
- Trùng mã **từ chối, không tự thêm " (2)"** (`chuyen.kiem_trung` :17–40: thôn đã có thư mục cùng mã; mã đã OCR ở phiên nào của địa bàn; hồ sơ khác trong vùng chờ cùng mã đang chờ / đã chuyển).
- Sửa mã: mã phải qua `ingest.ma_tu_thu_muc` (có chữ số, không ký tự Windows cấm, ≤ 40 ký tự) — sai thì báo `LOI_MA`; hồ sơ đã chuyển / đã hủy không sửa được ("Hồ sơ đã … — đổi mã theo quy tắc của thư mục quét"); sửa xong `can_kiem = False`, `ma_nguon = tay_giao_dien`; cảnh báo trùng **không chặn lưu**, chỉ báo.
- Giao diện **không gửi `rev`** khi sửa mã (API máy chủ có hỗ trợ; điện thoại có gửi) — người trên máy ghi đè lần sửa của điện thoại mà không báo. Mô hình mới có thể gửi `rev` (409 "Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp"); cần người quyết.
- Đóng phiên phải qua xác nhận; Thu hồi từng máy thì không.
- Không xóa gì: trang không có nút xóa / hủy hồ sơ; ảnh ở lại vùng chờ sau khi chuyển; đổi mã sau khi chuyển là việc tay (đổi tên thư mục trước khi OCR).
- Không có xác nhận trước khi Chuyển (chuyển không hoàn tác được từ giao diện).
- Câu báo lỗi đi qua `thong_bao.cau_loi` / `cau_chuoi` (không lộ tên lớp lỗi, đường dẫn code, lệnh). Riêng câu của `bat_dau_nhan` nêu tên file `mo_cong_tiep_nhan.ps1`, `chay_giao_dien.bat`, `tiep_nhan.log` — nếu cách khởi động đổi thì sửa câu.
- Hộp UAC và tiến trình máy chủ khởi động trên **máy chạy giao diện** — đúng vì giao diện chỉ nghe `127.0.0.1`.

## 10. Test hiện có

`tests/test_tiep_nhan_ui.py` — 4 test (3 AppTest, 1 thuần):

| Test | Canh hành vi | Khi chuyển |
|---|---|---|
| `test_trang_trong_va_may_chu_tat` | Máy chủ tắt → câu "Máy chủ tiếp nhận chưa chạy", có nút Mở, không nút Đóng; ngày trống → "Chưa có hồ sơ nào hôm nay"; bấm Mở → từng bước thành khung xanh / đỏ `<Bước>: <câu>`; phiên mở → PIN 6 ô + ba bước, hết nút Mở, "Điện thoại đang ghép nối (1)", nút Thu hồi | Test API `GET ket-noi` (ba trạng thái), `POST phien` (danh sách bước); phần hiển thị thành test thành phần Vue |
| `test_bang_can_kiem_khoa_nut_roi_chuyen_va_chay_buoc_4` | Dải số `1/1/0/1`; nút Chuyển khóa khi toàn hồ sơ cần kiểm; hồ sơ cần kiểm mở sẵn, ô mã trống với `CHUARO`; thêm hồ sơ chắc → mở khóa, chú thích "Chuyển 1 hồ sơ; 1 hồ sơ cần kiểm mã để lại"; chuyển → có `AA 00305474/AA 00305474 - GCN.pdf`, trạng thái đã chuyển; `runner.start` nhận `['4_ocr_processor.py', '--don-vi', 'An Đức', '--engine', 'llm']`; hàng đợi rỗng; mục gập "Hồ sơ đã chuyển trong ngày (1)" | Test API: tóm tắt ngày, điều kiện chuyển, chuyển, hàng đợi gọi đúng lệnh Bước 4 |
| `test_sua_ma_thang_file_khi_may_chu_tat` | `TN.sua_ma` ghi thẳng file khi máy chủ tắt, mã sai → câu có "chữ số", `bang`, `dau_vet`, `cac_ngay` | Giữ nguyên (thuần core) |
| `test_sua_ma_trong_khung_chi_tiet_roi_sang_ho_so_can_kiem_ke` | Lưu mã → `tay_giao_dien`, hết cần kiểm, tự chọn hồ sơ cần kiểm còn lại; lọc "Cần kiểm mã" chỉ còn một dòng; mã sai → khung đỏ, vẫn cần kiểm | Test API `PUT …/ma` (đúng / sai) + test hàm thuần "hồ sơ kế tiếp" và "lọc" (tách từ view) |

Chỉ canh mẹo Streamlit, sẽ bỏ: vá `streamlit.env_util.is_repl`, nạp `pandas` trước, lấy module bằng `importlib` vì `core.nap_lai`, thời hạn 60 giây của AppTest, đọc `at.markdown` tìm lớp CSS `tn-dot` / `tn-pin` / `tn-ly-do`.

Giữ nguyên, không liên quan giao diện: `tests/test_may_chu_api.py` (6), `tests/test_may_chu_kho_tam.py` (8), `tests/test_may_chu_goi_y_ma.py` (7). `tests/test_dong_goi.py::test_chay_giao_dien_bat_polyglot_cmd_powershell` canh bat / ps1 / cổng 8510 và `--server.port 8501` của Streamlit — phải sửa khi đổi cách khởi động (người điều phối).

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md`: **mục 3b** (dòng 165–176) viết lại — hiện tả `st.container`, `st.form`, `st.fragment`, khóa `tn_*`, DOMPurify; mục mở đầu và mục 1 (dòng 3, 36, 44: Streamlit cổng 8501, danh sách trang, biểu tượng).
- `docs/HUONG_DAN_SU_DUNG.md`: bảng trang mục 2b (dòng 53); mục 5 "Chụp hồ sơ bằng điện thoại" (dòng 219–231 — bước 6 nói "các thôn vừa có hồ sơ", xem chỗ lệch dưới); bảng lỗi mục 6 (dòng 349–355); mục 7 (dòng 471); Hỏi đáp (dòng 619–621).
- `ui/core/huong_dan.py`: hai câu Hỏi đáp "Chụp hồ sơ bằng điện thoại gửi về máy thế nào?" và câu về điện thoại không mở được trang / PIN sai (dòng 471–476) — phải khớp HUONG_DAN.
- `README.md`: dòng 14 (tính năng), 22 (Streamlit, mười một trang), 58 (bat chạy kèm máy chủ), 84–91 (cây mã), 108 (trạng thái), 120 (số test).
- Khác: `docs/cac-buoc.md` mục 5c (dòng 361–362 nhắc "trang Streamlit"), `docs/kien-truc.md` (dòng 124, 237), `docs/loi-thuong-gap.md` mục 7 (dòng 178–186), `docs/bao-mat-luu-tru.md` mục 6.
- `tests/test_tai_lieu_khop_ma.py::test_nhan_tai_lieu_neu_co_trong_giao_dien` so nhãn in đậm trong tài liệu với nhãn trong `ui/` — khi chữ nút chuyển sang mã Nuxt thì test phải quét thêm mã mới (nền móng).

**Chỗ tài liệu lệch code (ghi theo code):**
- Docstring `tiep_nhan.ho_so_ngay` ghi "mới nhất trước" — code xếp giờ tạo tăng dần trong từng nhóm.
- Docstring `tiep_nhan.bang` và hằng `TIEU_DE` còn nói "bảng data_editor" — trang không còn bảng đó; `TIEU_DE`, `anh_bia`, `tao_pin`, `cac_ngay`, `dau_vet` không được view dùng.
- `giao-dien.md` 3b: "Hồ sơ đang mở không còn trong mục lọc → tự chọn hàng đầu" — code chọn hồ sơ cần kiểm đầu tiên, rồi hồ sơ đầu có ảnh, rồi mới tới hàng đầu.
- `giao-dien.md` 3b / HUONG_DAN: "⚠ khi GCN không phải 2 trang" — code không cảnh báo khi 0 trang và khi đang chụp. Khối hành động bo 14 px (tài liệu ghi 12 px).
- HUONG_DAN bước 6 "Bước 4 chạy lần lượt cho các thôn vừa có hồ sơ" — code chạy cho mọi thôn có hồ sơ đã chuyển trong ngày đang xem.
- Docstring `runner.py` nói `get_runner()` được bọc `st.cache_resource` ở `app.py` — `app.py:213` gọi thẳng.

## 12. Thành phần dùng chung cần nền móng cung cấp

- Trạng thái ứng dụng: địa bàn đang chọn + tên hiển thị, chế độ kho, việc đang chạy (nhãn, thời gian) — và chặn trang theo chế độ (chỉ chế độ máy, chưa chọn địa bàn).
- Khung chạy việc: chạy một bước (Bước 4) với đúng tham số của `commands.build_argv`, **hàng đợi nhiều việc nối tiếp** ở máy chủ, trạng thái việc để trang khác đọc.
- Quy ước lỗi API `{"loi": "<câu tiếng Việt>"}` qua `thong_bao.cau_loi`.
- Thông báo nổi, khung thông báo (thông tin / cảnh báo / lỗi / thành công), hộp xác nhận.
- Danh sách chọn một + khung chi tiết; viên trạng thái; dải nút chọn một; ô số (metric) có chú giải; ô ngày `DD/MM/YYYY`.
- Trình xem ảnh (co vừa khung, nên có phóng to).
- Hiển thị PNG mã QR từ máy chủ.
- Hỏi lại định kỳ (polling) có dấu thay đổi.

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

**Độ lớn: L.** Lõi và API quản trị đã có và thuần Python; phần nặng là giao diện nhiều trạng thái (thẻ kết nối 3 trạng thái, danh sách + chi tiết, luồng kiểm mã một loạt), tách sáu khối logic khỏi view, và đưa hàng đợi OCR từ tab trình duyệt về máy chủ.

**Thứ tự đề xuất:** (1) tách hàm thuần + endpoint đọc (`ket-noi`, `ho-so`, ảnh); (2) danh sách + chi tiết + lưu mã; (3) mở / đóng phiên, thu hồi; (4) chuyển; (5) hàng đợi OCR — làm sau khi nền móng có khung chạy việc.

**Rủi ro:**
- Hàng đợi OCR đổi nơi sống → đổi hành vi (chạy tiếp khi đóng tab); dùng chung `JobRunner` với trang Chạy bước OCR.
- Hai máy chủ FastAPI trên một máy (giao diện `127.0.0.1`, tiếp nhận `0.0.0.0:8510`): gộp nhầm là mở API giao diện ra mạng LAN.
- Mở phiên có hộp UAC và chờ tới ~3 phút trong một lời gọi.
- Kế hoạch giai đoạn 2 (`docs/ke-hoach-tiep-nhan-giai-doan-2.md`, đợt B–E chưa làm) sẽ thêm vào đúng trang này: bảng kiểm trước khi chuyển thay ô *Chuyển cả hồ sơ chưa kiểm mã*, lướt mọi trang + bấm mở ảnh lớn, sửa trang từ máy (xoay, đổi GCN ↔ GT, xóa), dọn vùng chờ. Nên để chỗ cho các phần này (khung chi tiết, API `/quan-tri/ho-so/{id}/trang/…`).
- Chưa thử điện thoại thật (ghi ở README) — không phải rủi ro của việc chuyển giao diện nhưng làm khó nghiệm thu.

**Câu hỏi mở:**
1. Hàng đợi OCR: đưa về máy chủ (chạy tiếp khi đóng tab / đổi trang) hay giữ theo tab như hiện nay? Có cần nút hủy hàng đợi?
2. Có giữ việc xếp hàng mọi thôn "đã chuyển trong ngày đang xem", hay chỉ thôn vừa chuyển ở lần bấm này?
3. Danh sách có tự làm mới khi điện thoại gửi hồ sơ mới không (hiện không)?
4. Có thêm hộp xác nhận trước khi Chuyển không? Có gửi `rev` khi sửa mã không?
5. Xác nhận: máy chủ tiếp nhận vẫn là tiến trình riêng cổng 8510, FastAPI giao diện gọi nó qua `core/tiep_nhan.py`.

---

# Nhập đơn đăng ký — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Người vận hành (cán bộ thu hồ sơ tại thôn) gõ nhanh thông tin người kê khai và thửa đất; máy điền vào một trong ba mẫu Word của Bước 3 và **in ngay từ trình duyệt** (khổ A4) để người dân chỉ còn ký, thay cho viết tay; tải được file Word đã điền. Trang **không ghi gì** vào dữ liệu địa bàn, không chạy bước nào; dùng được ở cả chế độ máy và chế độ kho.

## 2. File nguồn

| File | Dòng | Vai trò | Dùng lại / viết lại |
|---|---|---|---|
| `ui/views/12_nhap_don.py` | 150 | Trang Streamlit: form, xem trước, ba nút | **Viết lại** (Vue) |
| `ui/core/don_dang_ky.py` | 390 (ở `origin/main`: 374) | Phần thuần: mặc định theo địa bàn, danh mục loại đất, điền mẫu Word (`tao_don`), tên file, dựng HTML in (`html_don`) | **Dùng lại nguyên** |
| `ui/core/ra_soat.py` | 681 | Trang chỉ dùng `dia_chi_thon()` (:359–369): "Thôn <thôn>, <xã mới>, <tỉnh mới>" theo `thon.json` + `config.DIA_CHI_2_CAP` | Dùng lại |
| `scripts/3_generate_forms.py` | — | Bước 3: `safe_filename` :54, `replace_placeholders` :81, `remaining_placeholders` :94, `create_land_table(doc, land_list, ngay, thang, nam, dia_danh=None, mau_dia_chi=RGBColor(255,0,0))` :106 — nạp theo tên qua `paths.load_script` (`paths.py:26`) | Dùng lại |
| `scripts/ocr/validate.py` | — | `DAT_O` :34, `NGUON_GOC_DANH_SACH` :36 | Dùng lại |
| `ui/core/thong_bao.py` | 104 | `cau_loi` cho câu lỗi mẫu | Dùng lại |
| `data/templates/word/` | — | `Mẫu đất ở.docx`, `Mẫu đất nông nghiệp 1 chủ 1 thửa.docx`, `Mẫu đất nông nghiệp 1 chủ nhiều thửa.docx` (`config.WORD_DAT_O` / `WORD_NN_1_THUA` / `WORD_NN_NHIEU_THUA`, `config.py:274–276`) | Không đổi |
| `data/templates/reference/land-classification-codes.json` | — | Danh mục mã loại đất (`config.LAND_CODES_JSON`) | Không đổi |

**Khác biệt ở `origin/main` (PR #129, commit `2ed385f` — chưa có trong thư mục đang đọc):** `kinh_gui_mac_dinh` / `dia_danh_mac_dinh` của `don_dang_ky.py` chuyển sang gọi hàm cùng tên trong `3_generate_forms.py` (ở `origin/main`: dòng 117, 124); `_thay_doan` / `_dat_kinh_gui` dời sang Bước 3 thành `thay_doan` :99 / `dat_kinh_gui` :109; `create_land_table` mặc định địa danh theo địa bàn; một test đổi tên thành `test_buoc3_bang_thua_mac_dinh_to_do_va_dia_danh_theo_dia_ban`. **Tên hàm, tham số và kết quả mà trang dùng không đổi** (`MAU`, `THOI_HAN`, `NGUON_GOC`, `LOI_MAU`, `MIME_DOCX`, `nhan_mau`, `kinh_gui_mac_dinh`, `dia_danh_mac_dinh`, `loai_dat`, `loai_dat_mac_dinh`, `tao_don`, `ten_file`, `docx_bytes`, `html_don`); `ui/views/12_nhap_don.py` giống hệt. Số dòng `don_dang_ky.py` ở dưới là của `958c9c2`.

**Hàm thuần của `don_dang_ky.py` (đều dùng lại được):** `MAU` :27 (`dat_o` "Đất ở", `nn1` "Nông nghiệp 1 thửa", `nnN` "Nông nghiệp nhiều thửa"); `CHO_DAI` :29 (24 dấu …), `CHO_NGAN` :30 (8 dấu …), `DONG_CHAM` :31 (136 dấu chấm); `THOI_HAN` :32 ("Lâu dài", "50 năm"); `NGUON_GOC` :33; `kinh_gui_mac_dinh` :64; `dia_danh_mac_dinh` :79; `loai_dat(mau)` :85; `loai_dat_mac_dinh(mau)` :109; `cac_thua(d)` :118; `tao_don(mau, d)` :155; `ten_file(mau, d)` :193; `docx_bytes(doc)` :203; `html_don(doc, tieu_de, tu_in=False)` :368 (CSS in `_CSS` :335–352, script `_JS` :359–364 và `_JS_IN` :365).

**Logic trong file view cần tách / chép sang Vue** (ít, đều là quy tắc của form):
- `DON_MOI` (`12_nhap_don.py:26–28`) — tập ô mà **↺ Đơn mới** đặt lại và giá trị đặt lại.
- `_chon` (:31–34) và `_chon_hoac_go` (:37–41) — quy tắc ô chọn có mục trống "—" và mục "Khác — gõ tay…".
- Ghép `du_lieu` (:83–131): mẫu nhiều thửa gửi `cac_thua`, mẫu một thửa gửi các ô thửa; ngày trống → hôm nay (:130).
- Mã loại đất đang chọn không còn trong danh mục → về trống (:112–113).

## 3. Bố cục và thành phần (từ trên xuống)

Dòng chú thích đầu trang (:59–60): "Gõ thông tin người kê khai và thửa đất — máy điền vào mẫu **đơn đăng ký đất đai** (ba mẫu Word của Bước 3) để in ngay, người dân chỉ còn ký. Ô bỏ trống in thành dòng chấm để viết tay. Ô chọn: gõ vài chữ để lọc rồi Enter; Tab sang ô kế."

Hai cột 6 : 5 (:61). **Cột trái = form**, **cột phải = nút + bản xem trước**.

**Cột trái:**

1. **Mẫu đơn** — dải nút chọn một, rộng hết cột, bắt buộc có một lựa chọn, mặc định **Đất ở**: *Đất ở* / *Nông nghiệp 1 thửa* / *Nông nghiệp nhiều thửa* (:63–64).
2. Hàng ba ô (5 : 3 : 3): **Kính gửi** (mặc định `kinh_gui_mac_dinh()`: địa bàn có "xã mới" trong `config.DIA_CHI_2_CAP` → "Ủy ban nhân dân xã Cẩm Lý"; không có → chữ sẵn trong mẫu đất ở "Ủy ban nhân dân phường Việt Yên"), **Địa danh (dòng ký)** (mặc định tên có dấu của xã / phường đang làm), **Ngày làm đơn** (mặc định hôm nay, `DD/MM/YYYY`) (:65–68).
3. **1. Người sử dụng đất** (:70–78): **Họ và tên** (chữ mờ "Gõ thường, đơn tự in hoa") · **Số CCCD** (hàng 3 : 2); **Địa chỉ** (ô chọn — xem quy tắc dưới; chọn "Khác — gõ tay…" thì hiện ô chữ **Địa chỉ (gõ tay)** ngay dưới); **Điện thoại** · **Hộp thư điện tử**.
4. **2. Thửa đất đăng ký** — hai dạng theo mẫu:
   - *Đất ở* và *Nông nghiệp 1 thửa* (:105–122): hàng ba ô **Thửa đất số** · **Tờ bản đồ số** · **Diện tích (m²)** (chữ mờ "Ví dụ: 150,5"); **Địa chỉ thửa đất** (ô chọn như Địa chỉ, + **Địa chỉ thửa đất (gõ tay)**); hàng hai ô **Mục đích sử dụng (loại đất)** (ô chọn mã, hiện `<mã> — <tên>`; mẫu đất ở chỉ có ONT, ODT; mẫu nông nghiệp là mọi mã nhóm đất nông nghiệp NNP theo thứ tự file danh mục) · **Sử dụng từ thời điểm** (chữ mờ "Ví dụ: 1993"); hàng hai ô (2 : 3) **Thời hạn đề nghị** (gợi ý *Lâu dài*, *50 năm*, + "Khác — gõ tay…") · **Nguồn gốc sử dụng** (gợi ý là danh sách Nguồn gốc của báo cáo BIEU 01, + "Khác — gõ tay…").
   - *Nông nghiệp nhiều thửa* (:84–104): **bảng sửa được**, mỗi dòng một thửa, mở sẵn hai dòng trống, thêm dòng ở cuối bảng, xóa được dòng; bảy cột: **Thửa** (rộng 60, chú giải "Thửa đất số"), **Tờ** (50, "Tờ bản đồ số"), **Địa chỉ** (125; ô chọn trong danh sách địa chỉ thôn, **hiện rút gọn phần trước dấu phẩy** — "Thôn An Đức" — nhưng đơn in đủ "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"; địa bàn chưa có thôn thì là ô chữ; chú giải "Địa chỉ thửa đất (chọn thôn)"), **DT (m²)** (80, "Diện tích (m²)"), **Mục đích** (85; ô chọn mã loại đất; chú giải liệt kê "Mã loại đất: <mã> — <tên>, …"), **Thời hạn** (85; ô chữ; chú giải "Thời hạn đề nghị, ví dụ: Lâu dài, 50 năm"), **Nguồn gốc** (150; ô chữ; "Nguồn gốc sử dụng"). Dưới bảng: "Mỗi dòng một thửa; thêm dòng ở cuối bảng. Thửa ghi ở trang **Danh sách các thửa đất** của đơn, tổng số thửa tự đếm."
   - Địa bàn chưa có danh sách thôn (:123–124): "Địa bàn chưa có danh sách thôn — khai ở thanh bên (ô Thôn / TDP → ✎ Danh sách) để chọn địa chỉ theo thôn."
5. **3. Giấy tờ nộp kèm** (:126–128): ba ô một hàng **(1)** (mặc định `CCCD`), **(2)**, **(3)**.

**Quy tắc ô chọn** (mọi ô chọn của form): mục đầu là mục trống, hiện "—"; gõ vài chữ để lọc rồi **Enter chọn mục khớp đầu tiên**; **Tab sang ô kế, không có điểm dừng thừa** (không nút × xóa giá trị, không nút "?" cạnh nhãn — vì vậy ô trong form không có chú giải, gợi ý để ở chữ mờ trong ô); các ô Địa chỉ, Địa chỉ thửa đất, Thời hạn đề nghị, Nguồn gốc sử dụng có mục cuối **Khác — gõ tay…** mở ô chữ `<nhãn> (gõ tay)` ngay dưới.

**Cột phải** (:132–150):

- Mẫu Word thiếu / hỏng / còn ô `{{…}}` lạ → khung đỏ: `Không điền được mẫu đơn: <câu> — kiểm ba mẫu Word trong data/templates/word/ (đúng tên như Bước 3, còn đủ ô {{…}}).` và **không vẽ nút, không vẽ bản xem trước**.
- Hàng ba nút bằng nhau: **🖨 In đơn** (nút chính; chú giải "Mở hộp in của trình duyệt (khổ A4) với đúng bản xem trước bên dưới"), **⬇ Tải Word** (tải `.docx`; chú giải "Tải file .docx để sửa thêm trong Word"), **↺ Đơn mới** (chú giải "Xóa thông tin người, thửa và giấy tờ để nhập đơn tiếp theo; giữ mẫu, kính gửi, địa danh, ngày và địa chỉ thôn").
- **Bản xem trước**: khung nhúng chứa HTML dựng từ chính file Word đã điền; mỗi trang giấy một tờ A4 nền trắng trên nền xám; tự thu nhỏ vừa bề rộng cột; khung cao theo nội dung. Mẫu nhiều thửa có hai tờ (đơn + *Danh sách các thửa đất*).

Phím tắt: Tab đi hết form; Enter trong ô chọn; trong bảng nhiều thửa bấm đúp ô để gõ, Enter để lưu ô.

## 4. Trạng thái

Toàn bộ trạng thái là trạng thái của form trong **trình duyệt**; máy chủ không giữ gì; **không có cache**; tải lại trang (F5) là form trống lại — giữ như vậy.

| `session_state` | Nội dung | `↺ Đơn mới` |
|---|---|---|
| `nd_mau` | Mẫu đang chọn | Giữ |
| `nd_kinh_gui`, `nd_dia_danh`, `nd_ngay` | Kính gửi, địa danh, ngày | Giữ |
| `nd_dia_chi` (+ `nd_dia_chi_go`), `nd_dia_chi_thua` (+ `nd_dia_chi_thua_go`) | Địa chỉ người, địa chỉ thửa | **Giữ** (đơn thường thu theo thôn) |
| `nd_ho_ten`, `nd_cccd`, `nd_dien_thoai`, `nd_email` | Người | Về trống |
| `nd_thua`, `nd_to`, `nd_dien_tich`, `nd_thoi_diem` | Thửa | Về trống |
| `nd_thoi_han` (+ `_go`), `nd_nguon_goc` (+ `_go`) | Thời hạn, nguồn gốc | Về trống |
| `nd_loai_dat_o`, `nd_loai_nn1`, `nd_loai_nnN` | Mã loại đất, riêng từng mẫu | Về mặc định của mẫu (`loai_dat_mac_dinh`: mẫu đất ở → ONT nếu xã, ODT nếu phường; mẫu khác trống) |
| `nd_gt1`, `nd_gt2`, `nd_gt3` | Giấy tờ nộp kèm | (1) về `CCCD`; (2), (3) trống |
| `nd_bang_<n>` + `nd_lan_bang` | Bảng nhiều thửa (đổi khóa để bảng trống lại) | Bảng trống lại |
| `nd_lan_in` | Số lần bấm In (để khung tự in nạp lại) | — (mẹo Streamlit) |

Mô hình mới: một đối tượng form phản ứng (reactive) ở trình duyệt; mỗi lần đổi, gửi cả form cho API xem trước. Dữ liệu chỉ đọc lấy một lần khi mở trang (danh sách thôn, danh mục loại đất, mặc định theo địa bàn) — phải lấy lại khi địa bàn đổi.

Ghi chú (suy từ cơ chế Streamlit, chưa chạy thử): trong Streamlit, ô không được vẽ ở một lượt thì mất giá trị (đổi sang mẫu nhiều thửa rồi quay lại là mất các ô thửa; mã loại đất của mẫu vừa rời về lại mặc định). Đây là hệ quả của Streamlit, không phải quy tắc nghiệp vụ, test không canh — sang Vue giữ giá trị là tự nhiên (câu hỏi mở 3).

## 5. Thao tác → hàm → API

| Hành động | Hàm Python đang gọi | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang | `DD.kinh_gui_mac_dinh` (`don_dang_ky.py:64`), `DD.dia_danh_mac_dinh` (:79), `DD.loai_dat(mau)` (:85), `DD.loai_dat_mac_dinh(mau)` (:109), `ra_soat.dia_chi_thon` (`ra_soat.py:359`), hằng `DD.MAU`, `DD.THOI_HAN`, `DD.NGUON_GOC` | Đọc `thon.json` của địa bàn (trên máy), `land-classification-codes.json`, `Mẫu đất ở.docx` (chữ Kính gửi sẵn) | `GET /api/nhap-don/mac-dinh` → `{mau:[{ma, nhan}], kinh_gui, dia_danh, hom_nay, dia_chi_thon:[…], loai_dat:{dat_o:[[ma, ten]], nn1:[…], nnN:[…]}, loai_dat_mac_dinh:{dat_o, nn1, nnN}, thoi_han:[…], nguon_goc:[…], giay_to_mac_dinh:["CCCD","",""]}` |
| Gõ / chọn bất kỳ ô nào → bản xem trước đổi | `DD.tao_don(mau, du_lieu)` (:155), `DD.ten_file` (:193), `DD.html_don(doc, tên không đuôi)` (:368) | Đọc mẫu Word tương ứng | `POST /api/nhap-don/xem-truoc` `{mau, du_lieu}` → `{html, ten_file}`; mẫu lỗi → 422 `{loi}` |
| **⬇ Tải Word** | `DD.docx_bytes(doc)` (:203) — hiện tính sẵn ở **mỗi** lượt vẽ | — | `POST /api/nhap-don/word` `{mau, du_lieu}` → file `.docx` (kiểu `DD.MIME_DOCX`, tên `ten_file`) — chỉ tính khi bấm |
| **🖨 In đơn** | `DD.html_don(doc, …, tu_in=True)` (:150) | — | Không cần API riêng: in khung xem trước ngay trong trình duyệt, sau khi bản xem trước đã khớp form hiện tại |
| **↺ Đơn mới** | `_don_moi` (`12_nhap_don.py:44–50`) | — | Không cần API |

`du_lieu` gửi lên (khóa đúng như `tao_don` nhận): `kinh_gui`, `dia_danh`, `ngay` (ISO), `ho_ten`, `cccd`, `dia_chi`, `dien_thoai`, `email`, `giay_to` (mảng 3 chuỗi); mẫu một thửa thêm `thua`, `to`, `dia_chi_thua`, `dien_tich`, `loai_dat`, `thoi_diem`, `thoi_han`, `nguon_goc`; mẫu nhiều thửa thêm `cac_thua: [{thua, to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}]`. Ô có "Khác — gõ tay…" gửi chữ gõ tay.

## 6. Việc chạy lâu / chạy nền

Không có. Mỗi thay đổi ô là một lượt điền Word + dựng HTML (nhanh, đồng bộ). Không dùng `JobRunner`, không log, không tự làm mới định kỳ. Mô hình mới: gọi API xem trước có trễ ngắn (debounce) khi đang gõ; bỏ kết quả của lời gọi cũ về muộn.

## 7. Khác biệt theo chế độ

- **Kho Drive**: trang dùng được như chế độ máy — danh sách thôn đọc `thon.json` **trên máy** (như thanh bên), mẫu Word và danh mục đọc trên máy. Chưa đăng nhập Gmail ở chế độ kho thì `app.py:630–633` chặn mọi trang trừ Hỏi đáp (nền móng).
- **`BAN_PHAT_HANH`**: không có nhánh riêng; `3_generate_forms` nạp theo **tên module** (`paths.load_script`) vì bản đóng gói chỉ còn file vỏ — tầng API mới phải giữ cách nạp này.
- **`CHI_DOI_TEN`** / **`CHI_RA_SOAT`**: không có trang này.
- **Đang có việc chạy**: không ảnh hưởng.
- **Chưa chọn địa bàn**: `app.py:640–645` chặn trước khi vào trang. (Hàm thuần vẫn chạy được không có địa bàn: thôn rỗng, địa danh = `config.DIA_DANH_KY`, Kính gửi = chữ trong mẫu.)
- **Nhiều tab**: mỗi tab một form độc lập; không có gì dùng chung. Đổi địa bàn ở tab khác → mặc định Kính gửi / Địa danh / thôn của tab này chỉ đổi khi nạp lại.

## 8. Chỗ đang phải lách Streamlit

| Mẹo Streamlit hiện tại | Sang Vue |
|---|---|
| **In**: lượt chạy của cú bấm vẽ thêm một khung nhúng cao 1 px chứa cùng HTML + script tự gọi `window.print()` sau khi nạp 150 ms; nối chú thích `<!-- số lần in -->` để bấm lại cùng nội dung vẫn nạp lại khung (:148–150) | Gọi thẳng `contentWindow.focus(); contentWindow.print()` trên khung xem trước khi bấm nút |
| Nút In đặt **ngoài** khung xem trước để ô vừa gõ (chưa Enter) được ghi nhận trước cú bấm | Trước khi in: chờ lời gọi xem trước của **đúng trạng thái form hiện tại** trả về rồi mới in |
| Ô chọn dùng mục trống `''` hiện "—" thay vì cho phép bỏ trống (bỏ trống thì Streamlit thêm nút "Clear value" = một điểm dừng Tab) (:31–34) | Ô chọn gõ-lọc tự viết / cấu hình: không nút xóa trong thứ tự Tab |
| Không dùng "thêm lựa chọn mới" của ô chọn (Enter khi đang lọc sẽ chọn mục "Add: <chữ đang gõ>") → dùng mục "Khác — gõ tay…" + ô chữ (:37–41) | Có thể vẫn giữ đúng mẫu "Khác — gõ tay…" (an toàn nhất), hoặc ô chọn cho gõ tự do — nhưng **Enter khi đang lọc phải chọn mục khớp đầu, không tạo giá trị mới** |
| Ô trong form không có chú giải (nút "?" là điểm dừng Tab) | Chú giải không nằm trong thứ tự Tab thì dùng được |
| Mặc định khác trống đặt qua `session_state` trước khi vẽ, không truyền `value=` (tránh cảnh báo vàng của Streamlit) (:53–54) | Giá trị khởi tạo bình thường |
| `↺ Đơn mới` chạy ở `on_click` (trước lượt vẽ), gán lại từng khóa thay vì xóa khóa; bảng nhiều thửa đổi khóa để trống lại (:44–50) | Gán lại đối tượng form |
| `docx_bytes` tính ở mọi lượt vẽ cho nút tải | Tải theo yêu cầu |
| Khung nhúng cao theo nội dung (`height='content'`), script trong HTML tự `zoom` cho vừa bề rộng | Khung nhúng `srcdoc` + tự đo chiều cao; giữ nguyên script `zoom` của `html_don` |
| Ô chữ chỉ ghi nhận khi rời ô / Enter nên bản xem trước đổi theo từng ô | Có thể cập nhật khi đang gõ (có trễ) |

**PHẢI GIỮ:**
1. **Bản in = đúng bản xem trước**, cả hai là HTML do `html_don` dựng từ chính file Word đã điền. Không dựng lại mẫu đơn bằng Vue.
2. Quy cách in của `html_don`: `@page { size: A4; margin: 0 }` (trình duyệt không in đầu / chân trang), lề giấy là padding của tờ theo lề của mẫu (trái 30 mm, còn lại 20,1 mm) với `box-decoration-break: clone`, dòng bảng không cắt ngang trang, mỗi tờ một trang giấy, `zoom` về 1 khi in, giãn dòng tối thiểu 1,2 — đơn một thửa **vừa một trang A4, còn chỗ ký**.
3. Tiêu đề tài liệu của khung in = tên file đơn bỏ đuôi (`Don_<tên>_To<tờ>_Thua<thửa>`): view truyền `ten.removesuffix('.docx')` (:147). (Suy đoán mục đích: tên lệnh in / tên file khi "Lưu thành PDF" — nên thử lại trên Chrome sau khi chuyển.)
4. **Ô vừa gõ phải có trong bản in** dù chưa Enter / chưa rời ô.
5. Luồng bàn phím: Tab qua hết form không điểm dừng thừa; ô chọn gõ lọc + Enter.
6. Mặc định: ngày hôm nay; Kính gửi / Địa danh theo địa bàn; (1) = CCCD; loại đất mẫu đất ở theo cấp xã / phường; địa chỉ theo thôn của `thon.json`.
7. Tập ô `↺ Đơn mới` xóa và giữ (mục 4).
8. Trang không ghi gì vào dữ liệu địa bàn.

## 9. Quy tắc nghiệp vụ và chốt an toàn

Hầu hết nằm trong `don_dang_ky.py` (dùng lại), liệt kê để không rơi khi viết API:

- Ô bỏ trống → dòng chấm để viết tay: ô dài 24 dấu …, ô ngắn (thửa, tờ, diện tích, mã loại đất, thời điểm, thời hạn, địa danh) 8 dấu …; **hộp thư điện tử trống để trống**; ô trong bảng nhiều thửa để trống; dòng giấy tờ trống in `(i)` + 136 dấu chấm (`tao_don` :155–190, `_dat_giay_to` :140–152).
- Họ tên **in hoa**; mọi ô gộp khoảng trắng và về NFC (`_gon` :47); mã loại đất gõ thường 2–4 chữ cái → chữ hoa (`_ma` :58).
- Dòng "Kính gửi" của mẫu (ghi cứng "phường Việt Yên") thay bằng ô nhập.
- Mẫu nhiều thửa: dòng bảng không có chữ nào bị bỏ (`cac_thua` :118); `Tổng số thửa đất` tự đếm, không có thửa nào → 8 dấu …; bảng thửa dựng bằng `create_land_table` với **địa danh theo ô nhập** và **địa chỉ không tô đỏ** (`mau_dia_chi=None`) — khác Bước 3 (Bước 3 tô đỏ).
- Sau khi điền, mẫu còn ô `{{…}}` chưa thay → lỗi "Mẫu "<tên>" còn ô chưa điền được: …"; thiếu mẫu → "Thiếu mẫu Word "<tên>" trong data/templates/word/" (`LOI_MAU` :35 gồm cả mẫu hỏng không phải .docx).
- Tên file tải về như Bước 3 (`ten_file` :193): `Don_<tên>_To<tờ>_Thua<thửa>.docx`; thiếu tờ hoặc thửa → `Don_<tên>.docx`; nhiều thửa → `Don_<tên>_<n>_thua.docx`; chưa có tên → `Don_dang_ky…`.
- **Mọi chữ người gõ đi qua `html.escape`** trước khi vào HTML xem trước / in (`_doan` :294, tiêu đề :389) — chữ gõ không thành thẻ HTML. Khung nhúng `srcdoc` ở Vue phải dùng nguyên HTML này, không ghép thêm chuỗi chưa thoát.
- Không kiểm tra định dạng đầu vào (CCCD, điện thoại, diện tích là ô chữ tự do, "ghi như trên đơn") — cố ý; đừng thêm ràng buộc.
- Ngày để trống → hôm nay (view :130).
- Mã loại đất đang chọn không còn trong danh mục → về trống (view :112–113).
- Trong bảng nhiều thửa, Địa chỉ chỉ chọn được trong danh sách thôn (không có "Khác") khi địa bàn có thôn; Mục đích chỉ chọn mã trong danh mục.
- Không có thao tác ghi / xóa nào nên không có bước xác nhận.

## 10. Test hiện có

`tests/test_nhap_don.py` — 10 test (ở `origin/main` cũng 10, một test đổi tên):

| Nhóm | Test | Khi chuyển |
|---|---|---|
| Thuần (7) | `test_mau_dat_o_dien_theo_o_nhap`, `test_o_trong_in_dong_cham_de_viet_tay`, `test_mau_nhieu_thua_dem_thua_bang_va_dia_danh`, `test_buoc3_bang_thua_van_to_do_va_dia_danh_cu`, `test_html_in_kho_a4_tach_trang_va_thoat_chu`, `test_loai_dat_theo_mau`, `test_mac_dinh_theo_dia_ban` | **Giữ nguyên** |
| AppTest | `test_trang_xem_truoc_in_don_va_don_moi` | Chia: test API `mac-dinh` (ô Địa chỉ = `['—', 'Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t', 'Khác — gõ tay…']`, (1) = CCCD, ngày hôm nay) và `xem-truoc` (tên in hoa, địa chỉ thôn, địa chỉ gõ tay, mẫu nhiều thửa ra 2 tờ); test thành phần Vue cho **Đơn mới** (xóa tên / thửa, giữ (1) = CCCD và địa chỉ thôn) và cho việc bấm In |
| AppTest | `test_trang_chua_co_danh_sach_thon` | Test API: thôn rỗng → ô chỉ còn "—" và "Khác — gõ tay…", có câu "chưa có danh sách thôn" |
| AppTest | `test_trang_bao_loi_khi_thieu_mau` | Test API `xem-truoc` → 422, câu có "Không điền được mẫu đơn" và tên file mẫu; không có HTML |

Chỉ canh mẹo Streamlit, sẽ bỏ: đếm số khung nhúng (1 → 2 khi bấm In → 1 ở lượt sau), `window.print()` nằm trong khung thứ hai, `not at.warning` (cảnh báo vàng khi gán `session_state` cho ô có `value=`), đọc `proto.srcdoc`.

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` **mục 3c** (dòng 178–188) viết lại: bỏ `segmented_control`, `data_editor`, `st.iframe`, `session_state`, `on_click`, lý do `index=None` / `accept_new_options`; giữ phần mô tả quy cách in.
- `docs/HUONG_DAN_SU_DUNG.md`: bảng trang (dòng 52); mục 5 "Nhập và in đơn đăng ký (thay cho viết tay)" (dòng 264–276 — bước 4 tả thao tác bảng "bấm đúp ô để gõ, Enter để lưu ô" là thao tác của bảng Streamlit); Hỏi đáp (dòng 558).
- `ui/core/huong_dan.py`: dòng 141 và câu Hỏi đáp "In đơn đăng ký cho người dân mà không phải viết tay thế nào?" (dòng 386–387).
- `README.md`: dòng 15, 22, 107, 120.
- Khác: `docs/kien-truc.md` (dòng 236), `docs/loi-thuong-gap.md` (dòng 195–196).

Chỗ lệch: không thấy lệch đáng kể giữa `giao-dien.md` 3c và code ở `958c9c2`; lưu ý tài liệu ở `origin/main` đã sửa theo PR #129.

## 12. Thành phần dùng chung cần nền móng cung cấp

- **Ô chọn gõ-lọc** đúng quy tắc mục 3 (mục trống "—", Enter chọn mục khớp đầu, không điểm dừng Tab thừa) và biến thể "Khác — gõ tay…" — trang Rà soát OCR cũng có ô chọn gõ được, nên làm chung.
- **Bảng sửa được** nhỏ: cột chữ, cột chọn có hàm hiển thị rút gọn, thêm / xóa dòng, chú giải ở tiêu đề cột.
- Ô ngày `DD/MM/YYYY`; dải nút chọn một.
- **In trang**: khung nhúng `srcdoc` + gọi in + tự đo chiều cao; **tải file** từ API (blob, tên file tiếng Việt).
- Trạng thái ứng dụng: địa bàn đang chọn (để nạp lại mặc định khi đổi).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

**Độ lớn: M.** Lõi dùng lại nguyên, chỉ ba endpoint, không trạng thái máy chủ, không việc nền. Công sức nằm ở form nhiều ô với hành vi bàn phím chính xác, bảng nhiều thửa, và in.

**Thứ tự đề xuất:** làm **đầu tiên** trong ba trang — không ghi dữ liệu, ít phụ thuộc, là chỗ thử ô chọn gõ-lọc, bảng sửa được, in và tải file của nền móng. Trong trang: (1) `mac-dinh` + form một thửa + xem trước; (2) in + tải Word; (3) Đơn mới; (4) mẫu nhiều thửa.

**Rủi ro:**
- Hành vi Tab / Enter của ô chọn trong thư viện giao diện mới khác Streamlit → người nhập hằng ngày thấy ngay.
- In từ khung nhúng: khổ giấy, lề, tiêu đề tài liệu, co giãn — chỉ mới thử Chrome in ra PDF, **chưa in máy in thật** (README dòng 107).
- Bản xem trước cập nhật khi đang gõ → nhiều lời gọi; in nhầm bản cũ nếu không chờ đúng lời gọi cuối.
- Gốc code: phải lấy `origin/main` (PR #129) chứ không phải thư mục ở `958c9c2`.

**Câu hỏi mở:**
1. Giữ in bằng HTML trong trình duyệt (như hiện nay), hay muốn thêm đường PDF dựng ở máy chủ?
2. Bản xem trước cập nhật khi đang gõ, hay chỉ khi rời ô như hiện nay?
3. Đổi mẫu có giữ giá trị các ô đã gõ không (Streamlit hiện làm mất)?
4. Bảng nhiều thửa có cần "Khác — gõ tay…" cho Địa chỉ không (hiện chỉ chọn được thôn)?

---

# Đổi tên theo mã GCN — đặc tả chuyển đổi (commit 958c9c2)

> Trang đang được một phiên khác sửa. Đặc tả theo commit `958c9c2` ("gợi ý số luồng theo nhân thật + tốc độ đo thật của từng máy; bản đóng gói chỉ trang này (--chi-doi-ten)"); lúc đọc, `ui/views/11_doi_ten_gcn.py`, `scripts/doi_ten_gcn.py`, `tests/test_doi_ten_gcn_ui.py`, `tests/test_doi_ten_gcn.py`, `ui/core/paths.py` trùng cả HEAD lẫn `origin/main` (`87b3579`). Trước khi viết code mới, chạy lại `git log -3 -- ui/views/11_doi_ten_gcn.py scripts/doi_ten_gcn.py` để biết có commit mới hơn không.

## 1. Mục đích trang và ai dùng

Trang **thí điểm**: người vận hành chọn một thư mục bất kỳ trên máy chứa PDF hồ sơ quét mang tên số thứ tự / tên sai (`061.pdf`); máy đọc số phát hành GCN ở trang đầu từng file (RapidOCR, ngoại tuyến), người dùng soát bằng ảnh cắt dòng mã, sửa mã nếu cần, rồi đổi tên file thành `<Mã>.pdf` (hoặc `<Mã>-GCN.pdf`) kèm nhật ký. **Không theo địa bàn**, không tách file, không sửa nội dung, chưa nối vào Bước 0 / Bước 4. Đây cũng là **trang duy nhất của bản đóng gói `--chi-doi-ten`**.

## 2. File nguồn

| File | Dòng | Vai trò | Dùng lại / viết lại |
|---|---|---|---|
| `ui/views/11_doi_ten_gcn.py` | 247 | Trang Streamlit | **Viết lại** (Vue) |
| `scripts/doi_ten_gcn.py` (import `doi_ten_gcn as DT`, view :22) | 661 | Lõi thuần: liệt kê PDF, bộ nhớ kết quả đọc, đọc mã (tuần tự / song song), cấu hình máy, số đo tốc độ, kế hoạch đổi tên, nhật ký đọc, nhật ký đổi tên, đổi tên | **Dùng lại nguyên** |
| `ui/core/paths.py` | 341 | `chon_thu_muc(tieu_de, bat_dau)` :291 (hộp chọn thư mục của hệ điều hành, tiến trình con Python + tkinter), `mo_thu_muc(p)` :277 (mở Explorer), `config.BAN_PHAT_HANH` | Dùng lại |
| `ui/core/commands.py` | 313 | `ket_noi_ocr()` :91 — máy có gọi được model OCR không (nhớ 30 giây) | Dùng lại |
| `scripts/ocr/toa_do.py` | — | `co_rapidocr()` :60 | Dùng lại |
| `scripts/may_chu/goi_y_ma.py` | 169 | `doc_ma` :136 (bỏ phiếu đa biến thể), `_khung_cua_ma` :88 | Dùng lại (qua `DT.doc_ma_pdf`) |
| `ui/core/thong_bao.py` | 104 | `cau_loi` | Dùng lại |

**Hàm của `scripts/doi_ten_gcn.py` mà trang dùng:** `thu_muc_gan_nhat(moi=None)` :91; `ds_pdf` :84; `doc_kho_nho` :109; `ke_hoach(thu_muc, kho, sua=None, gcn=False)` :467; `TEN_TINH_TRANG` :67; `cau_hinh_may()` :234; `doc_toc_do()` :279; `goi_y_song_song(may, so_file, toc_do)` :304; `RAM_MOI_TIEN_TRINH_GB` :52; `SO_FILE_DO_TOC_DO` :54; `doc_lai_tu_dau` :126; `doc_thu_muc(thu_muc, llm, tien_do, transcribe, luong, sau, song_song, thong_ke)` :354; `thoi_gian(giay)` :512; `dong_doc(ten, muc)` :522; `nhat_ky_doc(thu_muc, kho)` :537; `doc_nhat_ky(thu_muc)` :593; `doi_ten(thu_muc, cac_dong)` :618; `TIEN_TO_NHAT_KY` :46; `COT` :48.

**Logic trong file view cần tách thành hàm thuần / đưa vào tầng API:**
- Chuẩn hóa đường dẫn gõ vào (:54): cắt khoảng trắng, **bỏ nháy kép** của *Copy as path*, cắt lại.
- Thứ tự dòng của bảng `THU_TU` (:25, :168): `ma_sai` / `trung` 0 → `khong_ma` / `can_kiem` 1 → `sua_tay` 2 → `chac` 3 → `chua_doc` 4 → `da_dung` 5; sắp ổn định (trong nhóm giữ thứ tự tên kiểu tự nhiên của `ds_pdf`).
- `chua_hoi` / `can_doc` (:98–100): số file đã đọc, có ảnh cắt dòng mã mà chưa hỏi model (chỉ tính khi bật đối chiếu); `can_doc = chưa đọc + chua_hoi`.
- Dựng câu cấu hình máy (:103–117) và định dạng số kiểu Việt (dấu phẩy thập phân, bỏ ",0" — `so` :106).
- Kẹp giá trị thanh trượt khi mức tối đa tụt (:119–120).
- Hàm gọi lại `_sau` (:141–145): câu tiến độ + ước lượng thời gian còn lại + 15 dòng vừa xong.
- Ánh xạ bảng đã sửa → `sua = {tên: {ma, doi}}` cho **mọi** dòng (:181), và các số đếm `se_doi`, `dem2`, `chua_tick` (:182–185).
- Cột ẩn ở bản đóng gói `COT_AN_KHI_DONG_GOI = ['Nguồn mã', 'Máy đọc']` (:26).
- Dựng câu tóm tắt nhật ký đọc mã (:222–231).

## 3. Bố cục và thành phần (từ trên xuống)

**A. Tiêu đề `Đổi tên hồ sơ theo mã GCN`** + đoạn chữ nhỏ xám (:34–37): "Thí điểm. Mỗi PDF trong thư mục là một hồ sơ quét: máy đọc số phát hành GCN ở trang đầu rồi đổi tên file thành **<Mã>.pdf** (ví dụ 061.pdf → CI540241.pdf; bật Nối -GCN vào tên thì CI540241-GCN.pdf). Không tách file, không sửa nội dung; mỗi lần bấm Đổi tên ghi một file nhật ký riêng trong chính thư mục đó."

**B. Hàng chọn thư mục** (ngang, canh đáy; :52–56): ô chữ **Thư mục chứa PDF** (chữ mờ "Bấm Chọn thư mục, hoặc dán đường dẫn thư mục vào đây"; điền sẵn thư mục dùng lần trước; Enter để nhận) + nút **Chọn thư mục** (biểu tượng `folder_open`; **nút chính khi ô còn trống, nút phụ khi đã có**; chú giải "Mở hộp chọn thư mục của Windows trên máy này. Không thấy hộp thoại thì nó đang nằm sau cửa sổ trình duyệt — xem thanh tác vụ.").
- Bấm nút: hộp chọn thư mục của Windows mở **trên máy chạy giao diện**, mở sẵn ở thư mục đang ghi trong ô (nếu tồn tại) hoặc thư mục lần trước; chọn xong → điền vào ô; bấm Hủy → giữ nguyên; máy không mở được hộp thoại → cảnh báo "Máy này không mở được hộp chọn thư mục — dán đường dẫn thư mục vào ô Thư mục chứa PDF." (:40–47).

**C. Thông báo của thao tác vừa rồi** (:57–58): danh sách (loại, câu) hiện một lần — kết quả đổi tên, cảnh báo sau khi đọc.

**D. Các điểm dừng sớm** (:59–75):
- Ô trống → trang dừng ở đây (chỉ còn A, B).
- Không phải thư mục → cảnh báo "Không thấy thư mục này trên máy — kiểm tra lại đường dẫn."
- Liệt kê lỗi → khung đỏ "Không đọc được thư mục: <câu>".
- Không có PDF nằm ngay trong thư mục → "Thư mục chưa có file PDF nào nằm ngay bên trong (trang không đọc thư mục con)."
- Thư mục hợp lệ và khác lần trước → ghi lại làm "thư mục gần nhất".

**E. Hàng đọc mã** (ngang; :86–97): chữ `**N** file PDF · đã đọc **M**`; công tắc **Nối -GCN vào tên** (tắt sẵn; chú giải "Tắt: tên mới là <Mã>.pdf, ví dụ CI540241.pdf. Bật: thêm đuôi -GCN, ví dụ CI540241-GCN.pdf. Đổi công tắc thì bảng dưới tính lại theo kiểu tên mới (các ô vừa sửa trong bảng bị bỏ)."); công tắc **Đối chiếu bằng model OCR** (tắt sẵn; **khóa khi máy không gọi được model**; chú giải "Tắt: chỉ máy này đọc mã (RapidOCR, không gửi gì ra ngoài). Bật để so sánh: gửi RIÊNG ảnh cắt dòng mã (chỉ có số sê-ri, không có tên hay số CCCD) cho model OCR đọc lại — trùng nhau thì Chắc, khác nhau thì Cần kiểm và Ghi chú ghi mã model đọc; mã đề xuất vẫn là mã máy đọc." + khi khóa: "Máy này chưa gọi được model OCR (<lý do>)."); nút **Mở thư mục** (mở Explorer tại thư mục).

**F. Dòng cấu hình máy — LUÔN hiện, kể cả khi đã đọc hết** (:102–117): `Máy này: <tên CPU | CPU> · <K nhân / >N luồng CPU · RAM x GB (đang trống y GB). Gợi ý đọc **g** luồng song song, tối đa **m** (mỗi luồng đọc cần khoảng 0,6 GB RAM).` rồi một trong ba câu:
- có số đo nhiều mức: ` Đã đo trên máy này: 1 luồng 4,9 giây/file (62 file) · 8 luồng 4,3 giây/file (62 file). Gợi ý lấy mức nhanh nhất đã đo.`
- mới đo một mức: `… Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác.`
- chưa đo: ` Máy này chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ 10 file trở lên trang sẽ ghi tốc độ thật của máy.`

**G. Thanh trượt `Số luồng đọc song song`** (:118–124): từ 1 tới mức tối đa, mặc định = mức gợi ý; **chỉ vẽ khi tối đa > 1** (không vẽ thì dùng 1); giá trị đang chọn lớn hơn mức tối đa mới thì hạ xuống. Chú giải: "Số file được đọc cùng lúc (mỗi luồng là một tiến trình đọc riêng). Bộ đọc chữ vốn đã dùng nhiều nhân CPU cho một file, nên tăng quá mức gợi ý thường không nhanh thêm mà chỉ tốn RAM; máy đang làm việc khác thì giảm xuống. Số này dùng cho lần bấm Đọc mã kế tiếp."

**H. Nút đọc — một trong ba nhánh** (:125–160):
1. Còn file chưa đọc mà máy không có RapidOCR → khung đỏ "Máy này chưa cài bộ đọc chữ RapidOCR nên không đọc được mã — báo quản trị cài rồi mở lại trang." (không có nút).
2. Không còn gì để đọc → popover **Đọc lại từ đầu** (chú giải "Thư mục này đã đọc hết. Đọc lại cả thư mục — để thử số luồng đọc song song khác hay đo lại thời gian."); trong popover: "Bỏ kết quả máy đọc đã nhớ của N file trong thư mục này rồi cho đọc lại. Không đổi tên file nào; mã bạn đã duyệt khi đổi tên vẫn được giữ." + nút chính **Xác nhận đọc lại N file**.
3. Còn việc → nút chính **Đọc mã N file** (N = chưa đọc + chưa đối chiếu) hoặc, khi không còn file chưa đọc mà còn file chưa hỏi model, **Đối chiếu N file bằng model OCR** (chú giải "Khoảng 5 giây mỗi file; đọc tới đâu nhớ tới đó — rời trang giữa chừng thì lần sau đọc tiếp phần còn lại."). Bấm:
   - **Thanh tiến độ**: lúc đầu "Đang đọc… (bắt đầu các luồng đọc mất vài giây)" (song song) hoặc "Đang đọc file đầu tiên…"; sau mỗi file "Đã đọc i/N file (vừa xong <tên>) · còn khoảng <thời gian>" (ước lượng = thời gian đã trôi ÷ số file xong × số file còn; file cuối không có phần "còn khoảng").
   - **Bảng chạy trực tiếp**: 15 file vừa xong, mới nhất trên cùng; cột **Tên file / Mã máy đọc / Kết quả / Phiếu / Điểm / Trang / Model OCR đọc / Giây**.
   - Xong: cảnh báo (nếu có) "Model OCR không trả lời nên K file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi lại được thì bấm nút đối chiếu để hỏi tiếp." và / hoặc "Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file."; mục gập *Kết quả đọc từng file* mở sẵn ở lượt ngay sau.
   - Lỗi giữa chừng → khung đỏ "Đọc mã dừng giữa chừng: <câu>".

**Chưa đọc file nào → trang dừng ở đây** (:162–163).

**I. Bảng** (:168–180; cao tối đa 620 px, dòng cao 56 px, không thêm / xóa dòng):

| Cột | Sửa được | Nội dung |
|---|---|---|
| **Đổi** | Có (ô tick) | Chú giải "Tick dòng sẽ được đổi tên. Dòng Cần kiểm: so ảnh với mã rồi mới tick." |
| **Tên hiện tại** | Không | Tên file |
| **Ảnh mã** | Không | Ảnh JPEG cắt quanh dòng mã (rộng); không ra mã thì ảnh cả trang thu nhỏ; **bấm đúp để phóng to** |
| **Mã GCN** | Có (ô chữ) | Mã đề xuất (mã RapidOCR, hoặc mã đã duyệt lần trước). Chú giải "Sửa được: gõ mã đúng (ví dụ CI 540241). Sửa mã là đồng ý đổi tên theo mã vừa sửa." |
| **Tình trạng** | Không | *Chưa đọc*, *Đã đúng tên*, *Chắc*, *Cần kiểm*, *Chưa có mã*, *Sửa tay*, *Mã gõ sai dạng*, *Trùng tên mới* |
| **Ghi chú** | Không | Lý do cần kiểm |

Dòng cần xem xếp trên (thứ tự mục 2). Chỉ dòng **Chắc** (và chưa đúng tên) được tick sẵn. Cột Tình trạng / Ghi chú trong bảng là **của máy đọc, không đổi khi người dùng sửa** — kết quả sau khi sửa hiện ở khối K; thứ tự dòng cũng không đổi khi sửa.

**K. Khối đổi tên** (nền xám, viền; :190–217):
- Dòng tóm tắt, các phần nối bằng " · ": `Sẽ đổi tên **K** file`; `n dòng Cần kiểm chưa tick`; `n chưa có mã`; `n mã gõ sai dạng`; `n trùng tên mới`; `n đã đúng tên`; `n chưa đọc` (phần nào bằng 0 thì bỏ).
- Mỗi dòng sai dạng / trùng một chú thích `<tên file>: <lý do>` ("Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241" / "Thư mục đã có file <tên>" / "Cùng mã với <file khác>").
- Mục gập **Xem trước K tên mới** (khi K > 0): bảng **Tên hiện tại / Tên mới / Nguồn mã** (bản đóng gói: không có cột Nguồn mã).
- Nút chính **Đổi tên K file**, khóa khi K = 0. **Không có hộp xác nhận.** Kết quả (hiện ở C sau khi vẽ lại): khung xanh "Đã đổi tên K file — nhật ký của lần này: nhat_ky_doi_ten_<ngày>_<giờ>.xlsx." (chỉ khi có file đổi được) và mỗi file không đổi được một khung đỏ "Không đổi được <cũ> → <mới>: <lý do>." Thư mục không ghi được → khung đỏ "Chưa đổi tên file nào — không ghi được vào thư mục này: <câu>".

**L. Nhật ký đọc mã** (:222–233): một dòng luôn hiện `**Nhật ký đọc mã** — đã đọc **M/N** file · ra mã **K** (Chắc a, Cần kiểm b) · không ra mã **c** · tổng **<thời gian>**, trung bình x giây/file` (+ ` (k file đọc trước đó chưa đo thời gian)`; không có số đo: `thời gian: các file này đọc trước khi có số đo`); mục gập **Kết quả đọc từng file (M)**: bảng **Tên file / Mã máy đọc / Kết quả / Phiếu / Điểm / Trang / Model OCR đọc / Giây / Đọc lúc** (Kết quả: *Chắc* / *Cần kiểm: <lý do>* / *Chưa có mã: <lý do>* / *Đã đổi tên theo mã <mã>*). Bảng này **không ẩn cột nào** ở bản đóng gói.

**M. Nhật ký đổi tên** (:238–247; chỉ khi có): mục gập **Nhật ký đổi tên (N dòng, K lần đổi, mới nhất trước)**: bảng **Thời điểm / Máy / Tên cũ / Tên mới / Mã GCN / Nguồn mã / Máy đọc / Kết quả / File nhật ký** (bản đóng gói ẩn *Nguồn mã*, *Máy đọc*) + chú thích "Mỗi lần bấm Đổi tên ghi một file nhat_ky_doi_ten_<ngày>_<giờ>.xlsx trong thư mục <đường dẫn> (cột File nhật ký)." Đọc nhật ký lỗi → cảnh báo, coi như chưa có.

Phím tắt: Enter trong ô thư mục; bấm đúp ảnh để phóng to; thao tác sửa ô của bảng.

## 4. Trạng thái

| Hiện tại | Nội dung | Mô hình mới |
|---|---|---|
| `session_state['dt_thu_muc']` | Đường dẫn thư mục; khởi tạo từ `gan_nhat.txt` | Trạng thái trình duyệt; là tham số của mọi lời gọi API |
| `dt_kq` | Thông báo một lần của thao tác vừa rồi | Dữ liệu trả về của lời gọi |
| `dt_gcn`, `dt_llm` | Hai công tắc (đều tắt sẵn) | Trạng thái trình duyệt → tham số API |
| `dt_song_song` | Số luồng đọc | Trạng thái trình duyệt → tham số của lệnh đọc |
| `dt_lan` | Số đếm tăng sau mỗi lần đổi tên, nằm trong khóa bảng | Mẹo Streamlit — thay bằng "xóa các ô đã sửa sau khi đổi tên" |
| `dt_bang_<lần>_<0 hoặc 1>` | Các ô người dùng đã sửa (tick, mã) trên nền kế hoạch chưa sửa; khóa có kiểu tên nên đổi công tắc Nối -GCN là bảng mới | Trạng thái trình duyệt: `sua = {tên file: {ma, doi}}`; **xóa khi đổi công tắc Nối -GCN và sau khi đổi tên** |
| `dt_vua_doc` | Mở sẵn mục gập kết quả đọc đúng một lần sau khi đọc | Trạng thái trình duyệt |
| Việc đọc đang chạy | Chạy ngay trong lượt trang của tab | **Trạng thái tiến trình máy chủ** (việc nền, mục 6) |
| `data/_he_thong/doi_ten/gan_nhat.txt` | Thư mục dùng lần trước (theo máy) | Giữ nguyên |
| `data/_he_thong/doi_ten/<16 ký tự sha1 của đường dẫn thư mục>.json` | **Bộ nhớ kết quả đọc** của một thư mục: `{tên file: {dau:[cỡ, mtime_ns], ma, can_kiem, ly_do, ung_vien, phieu, trang, khung, anh (JPEG base64), llm, giay, giay_llm, giay_thuc, luc, chot}}` | Giữ nguyên |
| `data/_he_thong/doi_ten/toc_do.json` | Số đo tốc độ của máy: `{số luồng: {file, giay}}`, cộng dồn | Giữ nguyên |
| `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx` trong chính thư mục | Nhật ký từng lần đổi tên | Giữ nguyên |
| `commands._ket_noi_ocr` | Nhớ 30 giây | Giữ nguyên |

**Bộ nhớ kết quả đọc — khóa và vô hiệu:** khóa file = sha1 của đường dẫn thư mục đã `resolve` + `normcase` (`tep_kho_nho` :104). Mục còn dùng được khi `dau == [cỡ file, mtime_ns]` (`_con_dung` :143) — file đổi cỡ / mtime thì đọc lại riêng file đó; file không còn thì bỏ mục ở lần đọc sau; **Đọc lại từ đầu** bỏ `dau` của mọi mục (giữ `chot`); đổi tên chuyển mục sang tên mới kèm `chot` = mã đã dùng (lần sau là *Đã đúng tên*, không đọc lại, không đề xuất ngược về mã máy đọc). Ghi bằng file tạm + `os.replace` **sau từng file**.

Mỗi lượt vẽ hiện tại tính lại: `ds_pdf`, `doc_kho_nho`, `ke_hoach` hai lần (nền và có sửa), `ket_noi_ocr`, `cau_hinh_may` (đọc RAM trống **mỗi lượt**), `doc_toc_do`, `nhat_ky_doc`, `doc_nhat_ky` (mở mọi file xlsx nhật ký).

## 5. Thao tác → hàm → API

| Hành động | Hàm Python đang gọi | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang | `DT.thu_muc_gan_nhat()` (`doi_ten_gcn.py:91`) | Đọc `gan_nhat.txt` | `GET /api/doi-ten/gan-nhat` → `{thu_muc}` |
| **Chọn thư mục** | `paths.chon_thu_muc('Chọn thư mục chứa PDF hồ sơ quét', bat_dau)` (`paths.py:291`) | Mở hộp thoại của hệ điều hành trên máy chủ | `POST /api/doi-ten/chon-thu-muc` `{bat_dau}` → `{thu_muc}` với ba giá trị: đường dẫn đã chọn, chuỗi rỗng khi bấm Hủy, `null` khi máy không mở được hộp thoại — **chờ tới khi người dùng đóng hộp thoại (tối đa 15 phút)** |
| Nhận thư mục / đổi công tắc → vẽ trang | `DT.ds_pdf` (:84), `DT.doc_kho_nho` (:109), `DT.ke_hoach(tm, kho, gcn=…)` (:467), `commands.ket_noi_ocr` (`commands.py:91`), `toa_do.co_rapidocr`, `DT.cau_hinh_may` (:234), `DT.doc_toc_do` (:279), `DT.goi_y_song_song` (:304), `DT.nhat_ky_doc` (:537), `DT.doc_nhat_ky` (:593), `DT.thu_muc_gan_nhat(go)` | Đọc thư mục, bộ nhớ, `toc_do.json`, các xlsx nhật ký; ghi `gan_nhat.txt` | `POST /api/doi-ten/thu-muc` `{thu_muc, gcn, llm}` → `{so_pdf, da_doc, dem, co_rapidocr, co_llm, ly_do_llm, may, toc_do, goi_y, toi_da, chua_hoi, can_doc, bang:[dòng nền đã xếp], nhat_ky_doc:{tom_tat, dong}, nhat_ky_doi_ten:[…], cot_an:[…]}`; lỗi → `{loi}` với đúng các câu ở mục 3D |
| **Mở thư mục** | `paths.mo_thu_muc(tm)` (`paths.py:277`) | Mở Explorer | `POST /api/doi-ten/mo-thu-muc` `{thu_muc}` |
| **Đọc mã N file** / **Đối chiếu…** | `DT.doc_thu_muc(tm, llm=…, sau=_sau, song_song=…, thong_ke=…)` (:354) | Ghi bộ nhớ sau từng file; ghi `toc_do.json` (lượt ≥ 10 file, không có model, song song không hỏng) | `POST /api/doi-ten/doc` `{thu_muc, llm, song_song}` → bắt đầu việc nền; `GET /api/doi-ten/doc/tien-do` (hỏi lại hoặc luồng sự kiện) → `{dang_chay, i, n, ten, con_khoang_giay, vua_xong:[≤ 15 dòng], ket_thuc:{llm_hong, song_song_hong, loi}}`; `POST /api/doi-ten/doc/dung` |
| **Xác nhận đọc lại N file** | `DT.doc_lai_tu_dau(tm)` (:126) | Ghi bộ nhớ (bỏ `dau`) | `POST /api/doi-ten/doc-lai` `{thu_muc}` → `{so_muc}` |
| Tick / sửa mã trong bảng | `DT.ke_hoach(tm, kho, sua, gcn)` (:467) | Đọc | `POST /api/doi-ten/ke-hoach` `{thu_muc, gcn, sua}` → `{dong:[{ten, ma, ten_moi, tinh_trang, ghi_chu, doi, nguon}], se_doi, chua_tick, dem}` |
| **Đổi tên K file** | `DT.doi_ten(tm, ke_hoach)` (:618) | `os.rename` các PDF trong thư mục; ghi `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx`; ghi bộ nhớ | `POST /api/doi-ten/doi-ten` `{thu_muc, gcn, sua}` → `{ket_qua:[{cu, moi, loi}], nhat_ky}`. **Máy chủ tự tính lại kế hoạch từ `sua`**, không nhận danh sách tên mới từ trình duyệt |
| Xem ảnh mã (đề xuất mới) | (hiện nhúng base64 vào bảng) | Đọc bộ nhớ | `GET /api/doi-ten/anh?…` → JPEG — để bảng lớn không phải tải mọi ảnh cùng lúc |

## 6. Việc chạy lâu / chạy nền

- **Đọc mã** là việc lâu duy nhất: khoảng 4–6 giây mỗi file (62 file ≈ 5 phút; thư mục vài nghìn file là hàng giờ). Hiện chạy **đồng bộ trong lượt trang**, **không qua `JobRunner`**, tiến độ đẩy ra bằng hàm gọi lại `sau(i, n, tên, mục)` sau từng file. Không có log file, **không có nút dừng**; rời trang giữa chừng thì phần đã đọc còn (ghi sau từng file), lần sau đọc tiếp.
- **Song song**: `song_song = k > 1` → `ProcessPoolExecutor` k **tiến trình con** (RapidOCR giữ khóa cả tiến trình nên luồng không song song được), mỗi tiến trình (số nhân thật ÷ k) luồng onnxruntime, ít nhất 1 (`doc_thu_muc` :396–415). Tiến trình con không chạy được → phần còn lại đọc lần lượt, `thong_ke['song_song_hong'] = True`. Mỗi tiến trình đọc đỉnh khoảng 0,6 GB RAM.
- `_khong_nap_lai_module_chinh` (:323–339) giấu `__file__` / `__spec__` của `__main__` trong lúc tạo tiến trình con: dưới Streamlit `__main__` là `ui/app.py`, không giấu thì mỗi tiến trình con chạy lại cả ứng dụng. **Dưới uvicorn / FastAPI phải thử lại đúng chỗ này** (`__main__` sẽ là trình khởi động máy chủ mới).
- **Đối chiếu model OCR**: 1–2 giây mỗi ảnh, chạy trong tiến trình chính sau khi file đọc xong; model không trả lời một lần → ngừng hỏi cho phần còn lại của lượt (không chờ thử lại từng file).
- **Chọn thư mục**: lời gọi chờ người dùng tới 15 phút.
- Không có fragment `run_every` ở trang này.

Mô hình mới: đọc mã thành **việc nền ở máy chủ** (một luồng chạy `doc_thu_muc`, hàm `sau` đẩy tiến độ vào trạng thái việc), trình duyệt nhận tiến độ và bảng 15 dòng, **có nút dừng** (đóng bộ tiến trình con, giữ phần đã đọc), và phải **khóa mỗi thư mục một việc đọc** — hiện hai tab cùng đọc một thư mục sẽ ghi đè bộ nhớ của nhau (mỗi lượt giữ một bản `kho` riêng và ghi cả file).

## 7. Khác biệt theo chế độ

- **Chưa chọn địa bàn**: trang **vẫn mở được** — `app.py:640` miễn chặn cho đúng hai trang "Hỏi đáp" và "Đổi tên theo mã GCN". Trang không đọc gì của địa bàn. **PHẢI GIỮ.**
- **Kho Drive**: trang không theo chế độ kho (làm trên thư mục của máy). Nhưng ở bản đầy đủ chạy chế độ kho mà chưa đăng nhập Gmail, `app.py:630–633` chặn mọi trang trừ Hỏi đáp — kể cả trang này (tài liệu ghi "không theo chế độ kho" là nói về bản thân trang).
- **`BAN_PHAT_HANH`**: ẩn hai cột **Nguồn mã** và **Máy đọc** ở bảng *Xem trước* và bảng *Nhật ký đổi tên* (`COT_AN_KHI_DONG_GOI` :26); file xlsx nhật ký vẫn đủ cột; bảng *Kết quả đọc từng file* không ẩn gì.
- **`CHI_DOI_TEN`** (`config.py:1077–1078`, `dong_goi.py --chi-doi-ten`): ứng dụng **chỉ có trang này** (`app.py:209–210`), thanh bên không có khối địa bàn (`app.py:606`), chế độ kho luôn `local` kể cả máy còn `KHO_BACKEND=drive`, không đăng nhập Google, máy chủ tiếp nhận không chạy. Chữ trên trang **không được bảo người dùng sang trang khác hay chọn địa bàn**. Gói không kèm `data/` của máy dựng nên số đo tốc độ là của máy nhận.
- **Đang có việc chạy** (`runner`): trang **không xét** — đọc mã chạy được song song với Bước 4 (tranh CPU / RAM; `goi_y_song_song` chỉ nhìn RAM đang trống).
- **Nhiều tab**: `gan_nhat.txt`, bộ nhớ, `toc_do.json` dùng chung theo máy. Hai tab đổi tên cùng thư mục → tab sau nhận "không còn file này trong thư mục" cho file đã đổi (không ghi đè, có ghi vào nhật ký).
- **Máy không có RapidOCR** → không đọc được, có câu báo. **Máy không gọi được model OCR** → công tắc đối chiếu khóa, mọi thứ khác bình thường.

## 8. Chỗ đang phải lách Streamlit

| Mẹo Streamlit hiện tại | Sang Vue |
|---|---|
| Nút Chọn thư mục chạy ở `on_click` (trước lượt vẽ) để gán được giá trị ô (:40–47) | Gán thẳng kết quả API vào ô |
| Thông báo một lần qua `dt_kq` + `st.rerun()` | Dùng dữ liệu trả về |
| Bảng `st.data_editor` phải dựng trên **kế hoạch chưa sửa** để ô đã sửa không mất qua các lượt; vì vậy cột Tình trạng / Ghi chú không theo kịp ô vừa sửa và phải có khối tóm tắt riêng | Có thể cho Tình trạng / Ghi chú / tên mới của từng dòng đổi theo ngay (lấy từ `ke-hoach`) — **nhưng thứ tự dòng không được nhảy khi đang sửa** |
| Ô tick của dòng "sửa mã = đồng ý đổi" **không tự hiện dấu tick** trong bảng dù dòng được tính vào "Sẽ đổi tên" | Hiện đúng trạng thái `doi` trả về |
| Khóa bảng `dt_bang_<lần>_<kiểu tên>` để bỏ các ô đã sửa | Xóa `sua` ở hai thời điểm đã nêu |
| Ảnh nhúng `data:image/jpeg;base64` trong cột ảnh; bấm đúp phóng to là hành vi có sẵn của bảng | Ảnh qua URL, nạp lười; tự làm hộp phóng to |
| Đọc mã chạy trong lượt trang, `st.progress` + `st.empty().dataframe` cập nhật qua hàm gọi lại; không dừng được; cả trang bị chặn | Việc nền + tiến độ + nút dừng; trang vẫn dùng được |
| Popover làm hộp xác nhận Đọc lại | Hộp xác nhận chung |
| Thanh trượt cần min < max nên không vẽ khi tối đa = 1; tự kẹp giá trị trong `session_state` | Điều kiện hiển thị thường |
| `st.stop()` để dừng sớm | Hiển thị theo điều kiện |
| `_khong_nap_lai_module_chinh` | Giữ trong lõi, thử lại dưới máy chủ mới |

**PHẢI GIỮ:**
1. Không cần địa bàn; chỉ PDF nằm **ngay trong** thư mục; đường dẫn và tên file dùng nguyên văn (tiếng Việt dấu gộp / dấu rời đều được — không chuẩn hóa Unicode đường dẫn).
2. **Hộp chọn thư mục của hệ điều hành mở trên máy** (người dùng yêu cầu: không chép đường dẫn thủ công); vẫn dán đường dẫn được (bỏ nháy kép); nhớ thư mục lần trước. Trình duyệt không lấy được đường dẫn thật của thư mục nên phần này phải ở máy chủ.
3. RapidOCR là máy đọc chính; đối chiếu model **tắt sẵn**, chỉ gửi **ảnh cắt dòng mã**; mã đề xuất luôn là mã RapidOCR.
4. Nối -GCN **tắt sẵn**; đổi công tắc thì bảng tính lại và ô vừa sửa bị bỏ (chú giải của công tắc nói vậy).
5. Dòng cấu hình máy + thanh trượt **luôn hiện**, số liệu của **chính máy đang chạy**, đọc lại mỗi lần vẽ; số đo tốc độ thật; nút Đọc lại từ đầu khi đã đọc hết.
6. Đọc tới đâu nhớ tới đó; tiến độ có ước lượng thời gian còn lại; bảng 15 file vừa xong.
7. Bảng: ảnh mã nằm cạnh mã; dòng cần xem xếp trên; chỉ *Chắc* tick sẵn; **sửa mã ở dòng chưa tick sẵn = đồng ý đổi**; gõ `ci540198` hay `CI 540198` đều được.
8. Đổi tên: không ghi đè; mỗi lần bấm một file nhật ký riêng; thư mục không ghi được thì **chưa đổi file nào**; từng file không đổi được báo riêng kèm lý do.
9. Hai nhật ký ở cuối trang (đọc mã, đổi tên).
10. Bản đóng gói ẩn cột *Nguồn mã* / *Máy đọc*; bản `CHI_DOI_TEN` chỉ có trang này.

## 9. Quy tắc nghiệp vụ và chốt an toàn

Trong lõi (dùng lại, liệt kê để tầng API không làm rơi):
- Tình trạng đổi được: chỉ `chac`, `can_kiem`, `sua_tay` (`DOI_DUOC` :69) **và** dòng có `doi`; mọi tình trạng khác bị ép `doi = False` (`ke_hoach` :506–507).
- Mã hợp lệ: 1–2 chữ cái (kể cả Đ) + 6 hoặc 8 chữ số (`chuan_ma` :72); gõ sai dạng → *Mã gõ sai dạng*; xóa trắng mã → *Chưa có mã*.
- **Không ghi đè**: tên mới trùng file đã có trong thư mục, hoặc hai file ra cùng tên mới → *Trùng tên mới*, không đổi (`ke_hoach` :496–505); lúc đổi kiểm lại lần nữa "thư mục đã có file cùng tên" (`doi_ten` :638). So tên không phân biệt hoa thường.
- Lý do không đổi được từng file: "không còn file này trong thư mục" / "thư mục đã có file cùng tên" / "file đang mở ở chương trình khác" / "máy không cho đổi tên file" (`doi_ten` :636–646).
- **File tạm của nhật ký được tạo trước khi đổi bất kỳ file nào** (`doi_ten` :628) — thư mục chỉ đọc / ổ đầy thì ném lỗi khi chưa đổi gì.
- Tiền tố lẻ: chữ đầu mã chỉ gặp một lần trong thư mục trong khi có chữ đầu khác gặp ≥ 3 lần → *Cần kiểm* (`tien_to_le` :436) — lớp chặn khi không có model.
- Model đọc khác → *Cần kiểm* kèm "Model OCR đọc khác: <mã>", mã đề xuất vẫn là mã RapidOCR; model đọc trùng → *Chắc*.
- Mã đã duyệt ở lần đổi trước (`chot`) được đề xuất lại nguyên, không hỏi lại.
- Không có hoàn tác: đổi nhầm thì theo cột Tên cũ / Tên mới của nhật ký mà đổi lại tay.

Trong view:
- Đường dẫn phải là thư mục tồn tại; phải có PDF ngay bên trong (mục 3D).
- Nút Đổi tên khóa khi không có dòng nào để đổi; **không có hộp xác nhận** (chỉ có mục gập Xem trước, không bắt buộc mở).
- Đọc lại từ đầu **có** bước xác nhận.
- Công tắc đối chiếu khóa khi máy không gọi được model; dù trạng thái công tắc là bật, `llm = llm and co_llm` (:95).
- Dòng chưa tick sẵn mà đã sửa mã thì **luôn được đổi**, bỏ tick cũng không loại được (`ke_hoach` :495) — muốn loại phải trả mã về như cũ. Dòng *Chắc* (tick sẵn) đã sửa mã thì theo ô tick.
- Câu lỗi qua `thong_bao.cau_loi`. Riêng lý do không gọi được model ở chú giải công tắc đang đưa thẳng chuỗi của `ket_noi_ocr`, chưa qua `cau_chuoi` (trang Tiếp nhận thì có) — nên thống nhất.

Chốt an toàn **cần thêm ở tầng API mới** (Streamlit đang che bằng cơ chế của nó): các endpoint của trang nhận **đường dẫn bất kỳ trên máy**, đổi tên file, mở hộp thoại và Explorer. Máy chủ FastAPI phải chỉ nghe `127.0.0.1` (như `.streamlit/config.toml` hiện đặt) và phải chặn trang web lạ trong trình duyệt gọi vào (đầu mục riêng + kiểm `Origin`, kiểu `ung_dung.ranh_gioi` của máy chủ tiếp nhận).

## 10. Test hiện có

`tests/test_doi_ten_gcn_ui.py` — 7 test (6 AppTest, 1 thuần):

| Test | Canh hành vi | Khi chuyển |
|---|---|---|
| `test_trang_chua_co_thu_muc_va_thu_muc_sai` | Ô trống → chỉ có nút Chọn thư mục; thư mục sai → đúng câu cảnh báo; đường dẫn kèm nháy kép vẫn nhận; thư mục rỗng → câu "chưa có file PDF nào" | Test API `thu-muc` (ba lỗi + bỏ nháy kép) |
| `test_nut_chon_thu_muc_dien_vao_o_va_model_ocr_tat_san` | Chọn thư mục điền vào ô, gọi với tiêu đề "Chọn thư mục chứa PDF hồ sơ quét"; Hủy giữ nguyên và mở lại ở thư mục cũ; không mở được → câu nhắc dán đường dẫn; công tắc model tắt sẵn dù máy gọi được | Test API `chon-thu-muc` (ba kết quả); test Vue cho công tắc tắt sẵn. Bỏ: kiểu nút `primary` / `secondary` đọc từ `proto` |
| `test_chon_thu_muc_chay_tien_trinh_con_utf8` | `paths.chon_thu_muc`: tiến trình con `-X utf8`, đường dẫn tiếng Việt nguyên vẹn, Hủy → `''`, lỗi → `None` | **Giữ nguyên** (thuần) |
| `test_doc_ma_sua_ma_doi_ten_va_nhat_ky` | Luồng đầy đủ: nhãn "Đọc mã 5 file"; công tắc model khóa; thứ tự dòng `4, 5, 1, 2, 3`; tình trạng; tick sẵn; ghi chú tiền tố lẻ; ảnh `data:image/jpeg`; "Đổi tên 3 file"; câu tóm tắt; sửa mã = đồng ý đổi, bỏ tick, mã sai dạng; file sau khi đổi; câu thành công; nhật ký 3 dòng 1 lần; cột hai bảng nhật ký; dòng tóm tắt nhật ký đọc; "Đã đổi tên theo mã CI 540198"; bảng mới *Đã đúng tên*; không đọc lại | Test API nối tiếp: `doc` → `thu-muc` → `ke-hoach` với `sua` → `doi-ten` → `thu-muc`. Bỏ: mẹo `WidgetStates` giả lập sửa ô |
| `test_thu_muc_khong_ghi_duoc_bao_ro_va_khong_doi` | Đúng một khung đỏ "Chưa đổi tên file nào — …", file còn nguyên | Test API `doi-ten` → `{loi}` |
| `test_cong_tac_noi_gcn_tat_san_va_ban_dong_goi_an_cot` | Mặc định `<Mã>.pdf`; bật → `<Mã>-GCN.pdf`; file đã mang tên kiểu kia được đề xuất đổi; bản đóng gói: cột bảng nhật ký và bảng xem trước thiếu *Nguồn mã* / *Máy đọc*, xlsx vẫn đủ | Test API với `gcn` và với `BAN_PHAT_HANH` (`cot_an`) |
| `test_cau_hinh_may_goi_y_va_so_luong_doc_song_song` | Nguyên văn câu cấu hình máy (ba biến thể); thanh trượt (nhãn, mặc định = gợi ý, 1…tối đa); số chọn chuyển cho `doc_thu_muc`; cảnh báo song song hỏng; đọc xong vẫn còn câu cấu hình + thanh trượt; Đọc lại từ đầu → đọc lại | Test API `thu-muc` (`may`, `goi_y`, `toi_da`, `toc_do`), `doc` (tham số `song_song`), `doc-lai`; câu chữ thành test hàm dựng câu |

`tests/test_doi_ten_gcn.py` — 15 test lõi: **giữ nguyên**. `tests/test_may_chu_goi_y_ma.py::test_khung_cua_ma_doi_ve_anh_goc`: giữ.
`tests/test_dong_goi.py`: `test_chon_file_chi_doi_ten`, `test_ban_chi_doi_ten_che_do_may_va_khong_may_chu_tiep_nhan` giữ; `test_app_ban_chi_doi_ten` (AppTest cả `app.py`: chỉ một trang, không ô địa bàn, không nút đăng nhập, có ô *Thư mục chứa PDF* và nút *Chọn thư mục*) phải viết lại cho ứng dụng mới.

Thêm test mới cần có: việc nền đọc mã (tiến độ, dừng giữa chừng giữ phần đã đọc, một thư mục một việc); tiến trình con khởi động được dưới máy chủ mới.

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` **mục 3d** (dòng 190–200) viết lại (hiện tả `st.text_input`, `on_click`, `st.slider`, `st.data_editor`, `ImageColumn`, `st.progress`, `st.empty`, khóa `dt_*`); mục 1 dòng 40 (bản chỉ Đổi tên) và dòng 44 (danh sách biểu tượng).
- `docs/HUONG_DAN_SU_DUNG.md`: bảng trang (dòng 54); mục 5 "Đổi tên hồ sơ quét theo mã GCN (thí điểm)" (dòng 234–244); bảng lỗi (dòng 356–361); Hỏi đáp (dòng 625).
- `ui/core/huong_dan.py`: câu Hỏi đáp về đổi tên theo mã GCN (dòng 480–481).
- `README.md`: dòng 16, 22, 89, 109, 120.
- Khác: `docs/dong-goi.md` mục 7b (dòng 189–211: "một trang nên Streamlit không vẽ danh sách trang"), `docs/bao-tri.md` (dòng 225), `docs/kien-truc.md` (dòng 124, 238), `docs/cac-buoc.md` mục 5d (dòng 383: `_khong_nap_lai_module_chinh` "dưới Streamlit"), `docs/loi-thuong-gap.md` (dòng 187–194).

**Chỗ tài liệu lệch code:**
- `giao-dien.md` dòng 44 liệt kê biểu tượng các trang nhưng thiếu trang này (`drive_file_rename_outline` chỉ nêu ở mục 3d).
- `giao-dien.md` 3d ghi trang "không theo chế độ kho" — đúng với bản thân trang, nhưng ở bản đầy đủ chạy chế độ kho chưa đăng nhập thì `app.py` vẫn chặn trang.
- `giao-dien.md` 3d ghi khóa bảng một chỗ là `dt_bang_<lần>`, chỗ khác `dt_bang_<lần>_<0|1>` — code là dạng sau (:175).

## 12. Thành phần dùng chung cần nền móng cung cấp

- **Khung việc nền chạy trong tiến trình máy chủ** (không phải script con của `JobRunner`): bắt đầu, tiến độ có cấu trúc (i / n, tên, thời gian còn lại, các dòng vừa xong), kết thúc kèm cảnh báo, **dừng**, khóa theo tài nguyên (thư mục). Kênh đẩy tiến độ (hỏi lại định kỳ hoặc luồng sự kiện).
- **Bảng sửa được có ảnh**: cột tick, cột chữ sửa được, cột chỉ đọc, cột ảnh nạp lười + phóng to; cuộn ảo cho thư mục hàng trăm – hàng nghìn file.
- **Hộp chọn thư mục của hệ điều hành** và **mở thư mục trong Explorer** qua API (trang Sổ theo dõi cũng có mở thư mục hồ sơ).
- Hộp xác nhận; thông báo; công tắc có trạng thái khóa kèm lý do; thanh trượt số nguyên; mục gập; thanh tiến độ.
- **Cờ cấu hình cho ứng dụng**: `ban_phat_hanh`, `chi_doi_ten` — bộ định tuyến chỉ còn trang này, không khối địa bàn; và cơ chế ẩn cột theo bản.
- **Bảo vệ API cục bộ** (chỉ `127.0.0.1` + chống gọi từ trang web khác).
- Định dạng số và thời gian kiểu Việt ("4,9 giây/file", "5 phút 10 giây" — `DT.thoi_gian` đã có ở máy chủ).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

**Độ lớn: L.** Lõi dùng lại nguyên và đã có test dày, nhưng: phải dựng việc nền có tiến độ + dừng mà hiện chưa có khuôn (khác `JobRunner`); bảng sửa được có ảnh và quy tắc tick tinh tế; nhiều nhánh trạng thái của khối đọc; hai biến thể bản đóng gói; trang còn đang thay đổi.

**Thứ tự đề xuất:** làm **sau cùng** trong ba trang (đang bị sửa — chốt lại commit ngay trước khi làm). Nếu muốn có một bản chạy thử ngăn xếp mới gọn nhất để đóng gói thì chính trang này (`CHI_DOI_TEN`: một trang, không địa bàn, không kho) là ứng viên — khi đó đẩy lên trước, chấp nhận sửa lại theo phiên kia. Trong trang: (1) `thu-muc` + bảng chỉ đọc + hai nhật ký; (2) `ke-hoach` + sửa bảng + `doi-ten`; (3) chọn / mở thư mục; (4) việc nền đọc mã + tiến độ + dừng; (5) bản đóng gói.

**Rủi ro:**
- `ProcessPoolExecutor` kiểu spawn dưới uvicorn và dưới bản đóng gói (dưới Streamlit đã từng khiến mỗi tiến trình con chạy lại cả ứng dụng — lý do có `_khong_nap_lai_module_chinh`); việc nền sống lâu trong tiến trình máy chủ web.
- Quy mô: bộ nhớ JSON chứa ảnh base64 của mọi file và bị ghi lại **cả file sau từng PDF**; bảng nhúng mọi ảnh — thư mục vài nghìn PDF sẽ nặng cả ở máy chủ lẫn trình duyệt (trang mới được đo trên 62 PDF, theo `docs/cac-buoc.md` mục 5d).
- API nhận đường dẫn tùy ý + đổi tên file: thiếu lớp bảo vệ cục bộ là lỗ hổng thật.
- Hộp thoại tkinter chặn lời gọi tới 15 phút và có thể nằm sau cửa sổ trình duyệt.
- Trang đang được phiên khác sửa và còn là thí điểm: đặc tả có thể lỗi thời.
- Hai việc đọc cùng thư mục ghi đè bộ nhớ của nhau nếu không khóa.

**Câu hỏi mở:**
1. Việc đọc mã có đi chung quy tắc "một việc một lúc" với Bước 4, hay chạy độc lập như hiện nay?
2. Có thêm nút **Dừng** khi đang đọc không? F5 / đóng tab giữa chừng: việc đọc chạy tiếp ở máy chủ (đề xuất) hay dừng?
3. Có thêm hộp xác nhận trước **Đổi tên K file** không (hiện không có)?
4. Cột Tình trạng / Ghi chú và ô tick trong bảng có đổi theo ngay khi sửa không (hiện không, thứ tự dòng cũng không đổi)? Dòng đã sửa mã có cho bỏ tick để loại không (hiện không loại được)?
5. Bản `CHI_DOI_TEN` có chuyển sang ngăn xếp mới cùng đợt không, hay tạm giữ bản Streamlit tới khi trang hết thí điểm?

---

# Phụ lục — tổng hợp cho người điều phối

**Danh sách endpoint đề xuất (sơ bộ):**

| Trang | Endpoint |
|---|---|
| Tiếp nhận | `GET /api/tiep-nhan/ket-noi` · `GET /api/tiep-nhan/qr.png` · `POST` / `DELETE /api/tiep-nhan/phien` · `DELETE /api/tiep-nhan/thiet-bi/{id}` · `GET /api/tiep-nhan/ho-so?ngay=` · `GET /api/tiep-nhan/ho-so/{id}/trang/{trang_id}/anh` · `PUT /api/tiep-nhan/ho-so/{id}/ma` · `POST /api/tiep-nhan/ho-so/{id}/chuyen` (hoặc `POST /api/tiep-nhan/chuyen`) · `GET` / `POST /api/tiep-nhan/hang-doi-ocr` |
| Nhập đơn | `GET /api/nhap-don/mac-dinh` · `POST /api/nhap-don/xem-truoc` · `POST /api/nhap-don/word` |
| Đổi tên | `GET /api/doi-ten/gan-nhat` · `POST /api/doi-ten/chon-thu-muc` · `POST /api/doi-ten/thu-muc` · `POST /api/doi-ten/mo-thu-muc` · `POST /api/doi-ten/doc` · `GET /api/doi-ten/doc/tien-do` · `POST /api/doi-ten/doc/dung` · `POST /api/doi-ten/doc-lai` · `POST /api/doi-ten/ke-hoach` · `POST /api/doi-ten/doi-ten` · `GET /api/doi-ten/anh` |

**Điểm cắt ngang phát hiện khi đọc ba trang:**
1. Ba kiểu "việc lâu" khác nhau, nền móng cần phủ cả ba: script con qua `JobRunner` (Bước 4 của Tiếp nhận), việc nền trong tiến trình có hàm gọi lại (đọc mã của Đổi tên), lời gọi đồng bộ dài chờ người dùng (mở tường lửa có UAC, hộp chọn thư mục).
2. Streamlit đang cho sẵn ba thứ mà FastAPI mới phải tự làm: chỉ nghe `127.0.0.1`, chống gọi chéo từ trang web khác, và giấu chi tiết lỗi (`showErrorDetails = "type"`).
3. `ui/core/*` và `scripts/config.py` dùng trạng thái toàn cục theo tiến trình (địa bàn đang chọn) — các hàm thuần của ba trang đọc `config.DIA_BAN` lúc gọi; tầng API chạy nhiều luồng phải giữ nguyên giả định "một người dùng, một địa bàn tại một thời điểm".
4. `tests/test_tai_lieu_khop_ma.py` buộc nhãn in đậm trong tài liệu phải có trong mã giao diện và số test của README phải khớp — mọi trang chuyển sang Nuxt đều đụng hai test này.
5. Thư mục làm việc đang ở `958c9c2`, chậm hơn `origin/main` (`87b3579`) một commit nội dung (`2ed385f`, PR #129 — đụng trang Nhập đơn) cùng bốn commit gộp; nên cập nhật trước khi bắt đầu viết.

---

# Bổ sung sau soát

> **Soát độc lập ngày 10/11/2026** — chỉ đọc mã, không chạy test, không chạy ứng dụng. Kết luận về hành vi lúc chạy của Streamlit (fragment, ô có `key`, bảng sửa) là suy từ mã, có ghi "chưa chạy thử" tại chỗ. Số dòng theo `958c9c2`; chỗ ghi "(main)" là theo `87b3579`.
>
> Đã đọc trọn: ba file view, `ui/core/tiep_nhan.py`, `ui/core/don_dang_ky.py`, `scripts/doi_ten_gcn.py`, `scripts/may_chu/` (`ung_dung`, `kho_tam`, `chuyen`, `thiet_bi`, `mang`, `goi_y_ma`), `scripts/may_chu_tiep_nhan.py`, `ui/core/runner.py`, `commands.py`, `paths.py`, `thong_bao.py`; phần liên quan của `scripts/config.py`, `scripts/3_generate_forms.py`, `ui/app.py`, `ui/core/ra_soat.py`; `docs/giao-dien.md` mục 3b–3d; các file test của ba trang.
>
> Kết quả đối chiếu: (1) thành phần tương tác — 17 lời gọi ở `10_tiep_nhan.py`, 28 ở `12_nhap_don.py`, 14 ở `11_doi_ten_gcn.py`: bản đặc tả **không sót thành phần nào**, nhãn / chú giải / điều kiện khóa khớp mã; (2) hơn 60 khẳng định có dẫn `file:dòng` (bảng file nguồn, bảng thao tác → hàm, mục 9, mục 10 của cả ba trang) đúng số dòng và nội dung ở `958c9c2`; (3) số test khớp (4 / 10 / 7 / 15 / 6 / 8 / 7). Chỗ sai và sót nằm ở các **bảo đảm an toàn** và ở những việc Streamlit đang làm hộ mà bản đặc tả chưa gọi tên — đúng loại sẽ rơi mất khi chuyển.

## A. Sai cần sửa

Mỗi mục: ý trong bản đặc tả → điều đúng theo mã.

- **A1 — Tiếp nhận §2 "Một người ghi", §8 PHẢI GIỮ 8.** «Không bao giờ hai tiến trình cùng ghi một `ho_so.json`» → Đó là ý định, mã không bảo đảm. `goi_may_chu` đổi mọi lỗi nối thành `MayChuTat`, **kể cả hết giờ chờ** khi máy chủ còn sống nhưng bận (`ui/core/tiep_nhan.py:41–42`; giờ chờ 2 giây, riêng chuyển 60 giây — `:28`, `:265`); `sua_ma` / `chuyen` gặp `MayChuTat` là ghi thẳng file (`:248–254`, `:269–276`). Máy chủ tiếp nhận chạy việc chuyển và xử lý ảnh tải lên ngay trong vòng lặp sự kiện (`scripts/may_chu/ung_dung.py:354–358`, `:239–260`) nên bận quá 2 giây là có thật. Hậu quả: hai tiến trình cùng đọc–sửa–ghi một `ho_so.json` (mất trang vừa thêm, mất gợi ý mã) hoặc cùng dựng gói trong `tiep_nhan/_chuyen/<id>/` (`scripts/may_chu/chuyen.py:57–60`). Tầng API mới: chỉ ghi thẳng khi máy chủ **thật sự tắt** (bị từ chối kết nối); hết giờ chờ → trả câu "máy chủ tiếp nhận đang bận", không ghi.
- **A2 — Tiếp nhận §6.** «Chuyển … mỗi hồ sơ tối đa 60 giây (dựng PDF)» → 60 giây là giờ chờ HTTP phía giao diện (`ui/core/tiep_nhan.py:265`), không phải giới hạn của việc chuyển: quá 60 giây giao diện coi máy chủ đã tắt rồi tự chuyển thẳng lần nữa (A1), không giới hạn thời gian; máy chủ tắt thì từ đầu đã không có giới hạn (`:269–276`).
- **A3 — Tiếp nhận §7 "Nhiều tab".** «hai tab cùng bấm Chuyển … (an toàn, không chuyển hai lần)» → Thư mục đích đúng là không bị ghi hai lần (`scripts/may_chu/chuyen.py:71–75`), nhưng **trạng thái có thể sai** khi ghi thẳng: mỗi lời gọi `TN.kho()` tạo một `KhoTam` mới với khóa riêng (`ui/core/tiep_nhan.py:182–184`, `scripts/may_chu/kho_tam.py:67–69`) nên hai luồng của tiến trình giao diện không loại trừ nhau, và `chuyen_vao_ho_so_quet` không giữ khóa suốt hàm (`chuyen.py:45–82`): lượt về sau ghi `trung` ("Thư mục … vừa xuất hiện", `:71–74`) hoặc `loi_chuyen` đè lên `da_chuyen`. Chỉ khi đi qua máy chủ tiếp nhận mới được tuần tự hóa. FastAPI chạy nhiều luồng nên phải có một khóa ghi cho mỗi vùng chờ.
- **A4 — Tiếp nhận §6.** «Bước 4 chỉ OCR hồ sơ chưa OCR nên chạy lại thôn cũ không tốn hạn mức» → Không đúng hẳn: Bước 4 `--don-vi` OCR **mọi** hồ sơ chưa OCR của thôn (cả hồ sơ đưa vào bằng đường khác, không riêng hồ sơ vừa chuyển), tự OCR lại hồ sơ "chưa OCR xong" và mỗi lượt gửi một yêu cầu thử tới model (`scripts/4_ocr_processor.py:25`, `:72`, `:784–812`). Ghi lại cho đúng: bấm Chuyển = chạy Bước 4 cho cả phần tồn của mọi thôn có hồ sơ đã chuyển trong ngày đang xem.
- **A5 — Tiếp nhận §3-A, §6, §8 PHẢI GIỮ 6.** «báo kết quả từng bước (Tường lửa / Máy chủ / Phiên)», «≤ 20 giây … ≤ 120 giây» → (a) Số dòng kết quả không cố định: luật tường lửa đã có thì **không có** dòng Tường lửa; không kiểm được thì dòng Tường lửa là khung xanh kèm câu nhắc (`ui/core/tiep_nhan.py:159–164`); mở tường lửa hỏng **vẫn làm tiếp** máy chủ và phiên (`:160–166`); máy chủ không lên thì dừng, không có dòng Phiên (`:167–168`). (b) Các mốc 20 / 120 giây là `timeout` của `subprocess.run` (`:81–85`): quá hạn ném `subprocess.TimeoutExpired`, không thuộc `(OSError, ValueError)` đang bắt (`:90–93`, `:104–107`) → người dùng để hộp UAC quá 2 phút là trang báo lỗi không bắt, không phải dòng "Tường lửa: …". API mới phải bắt và trả thành một bước lỗi.
- **A6 — Tiếp nhận §3-I.** «khung vàng "Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR…"; hoặc khung đỏ câu lỗi» → Hai khung này chỉ tồn tại tới nhịp 3 giây kế của fragment: nhịp sau `hd` đã rỗng, hàm `return` mà không vẽ gì nên khung biến mất (`ui/views/10_tiep_nhan.py:364–366`, `:372–376`, `:382–384`; chưa chạy thử). Bản mới phải giữ câu báo tới khi người dùng đóng — đây là câu duy nhất cho biết OCR **không** chạy.
- **A7 — Nhập đơn §7.** «Hàm thuần vẫn chạy được không có địa bàn: thôn rỗng…» → Sai với danh sách thôn: `ra_soat.dia_chi_thon()` gọi `config.doc_thon()` → `can_dia_ban()` ném `SystemExit` (`scripts/config.py:405`, `:838–843`); `except Exception` ở `ui/core/ra_soat.py:367` không bắt `SystemExit`. Hiện bị che vì `ui/app.py:640` chặn trước. `GET /api/nhap-don/mac-dinh` (và mọi endpoint Tiếp nhận qua `tiep_nhan.kho()`, `ui/core/tiep_nhan.py:184`) khi chưa chọn địa bàn sẽ ném `SystemExit` trong tiến trình máy chủ.
- **A8 — Nhập đơn §9.** «`LOI_MAU` :35 gồm cả mẫu hỏng không phải .docx» → `tao_don` đưa cho python-docx một đối tượng `Path` (`ui/core/don_dang_ky.py:162–165`); bản python-docx cài trên máy này chỉ ném `PackageNotFoundError` khi tham số là chuỗi, còn `Path` thì mở thẳng bằng `ZipFile` → file mẫu không phải zip ném `zipfile.BadZipFile`, **không** thuộc `LOI_MAU` (đã đọc mã thư viện, chưa chạy thử). Test chỉ canh trường hợp thiếu file (`tests/test_nhap_don.py:170–176`). API `xem-truoc` / `word` phải tự bắt rộng hơn và trả đúng câu "Không điền được mẫu đơn…".
- **A9 — Đổi tên §9, §8 PHẢI GIỮ 8.** «thư mục chỉ đọc / ổ đầy thì ném lỗi khi chưa đổi gì», «thư mục không ghi được thì chưa đổi file nào» → Chỉ đúng khi `mkstemp` hỏng (`scripts/doi_ten_gcn.py:628`). Bộ nhớ và nhật ký được ghi **sau** vòng đổi tên (`:652–657`); lỗi ở đó (ổ đầy lúc ghi xlsx, `data/_he_thong/doi_ten/` không ghi được, `os.replace` bị khóa) ném `OSError` khi file **đã** đổi, vậy mà trang vẫn báo "Chưa đổi tên file nào — …" (`ui/views/11_doi_ten_gcn.py:208–212`), không có nhật ký, mục bộ nhớ không theo sang tên mới (mất `chot`). Endpoint `doi-ten` không được dịch mọi `OSError` thành "chưa đổi file nào".
- **A10 — Đổi tên §2 (logic trong view), §4, §8.** «`sua = {tên: {ma, doi}}` cho mọi dòng … xóa khi đổi công tắc Nối -GCN và sau khi đổi tên» → Thiếu, và là chỗ dễ đổi nhầm tên nhất khi chuyển. Ở Streamlit ô đã sửa chỉ là phần chênh do người dùng chạm, đặt trên **nền tính lại mỗi lượt** (`ui/views/11_doi_ten_gcn.py:79`, `:169–181`); dòng không ai chạm luôn theo nền mới. Nếu Vue giữ ảnh chụp `{ma, doi}` của mọi dòng rồi gửi lại sau khi nền đổi (đọc thêm, đối chiếu model, đọc lại, file đổi bên ngoài) thì `ke_hoach` coi đó là ý người dùng: dòng vừa thành *Cần kiểm* vẫn mang `doi = True` cũ và bị đổi (`scripts/doi_ten_gcn.py:495`, `:506–507`); mã đề xuất cũ khác mã mới thì thành *Sửa tay* và bị ép đổi (`:486–495`). Phải gửi **chỉ dòng người dùng đã chạm** — lõi nhận `sua` thiếu dòng, thiếu khóa (`:476`, `:486`, `:495`; `tests/test_doi_ten_gcn.py:200–201`) — và bỏ `sua` mỗi khi nền đổi.
- **A11 — Đổi tên §3-D.** Thứ tự «Thư mục hợp lệ và khác lần trước → ghi lại làm thư mục gần nhất» đặt cuối danh sách → Mã ghi ngay sau khi qua kiểm `is_dir` (`ui/views/11_doi_ten_gcn.py:65–66`), **trước** khi liệt kê PDF: thư mục không có PDF hay không đọc được vẫn được nhớ.
- **A12 — Phần đầu và Phụ lục 5.** «Thư mục làm việc đang ở `958c9c2`» → Lúc soát `git rev-parse HEAD` = `87b3579`, nhánh `main` (phiên khác đã chuyển nhánh giữa chừng). Chi tiết ở mục C.

## B. Sót

### B.1 Chung cho cả ba trang (nền móng phải lo)

- **B1.** Lõi dùng `SystemExit` làm câu lỗi cho người dùng (`config.can_dia_ban`, `scripts/config.py:838–843`). Tầng API phải (a) tự kiểm `co_dia_ban()` trước khi gọi, (b) bắt cả `SystemExit` rồi trả `{loi}` qua `thong_bao.cau_loi` — bộ bắt lỗi `Exception` mặc định không bắt được (xem A7).
- **B2.** Bảo vệ API cục bộ: ngoài "chỉ nghe `127.0.0.1` + kiểm `Origin` cho yêu cầu ghi" (bản đặc tả đã nêu), phải kiểm đầu mục `Host` cho **cả yêu cầu GET** (chống trang web lạ trỏ tên miền về 127.0.0.1): GET của phần này trả PIN (`ket-noi`, `qr.png`), ảnh GCN / giấy tờ, ảnh dòng mã, danh sách file của thư mục bất kỳ. Phản hồi loại này đặt `Cache-Control: no-store` như máy chủ tiếp nhận đang làm (`scripts/may_chu/ung_dung.py:120–124`).
- **B3.** Tham số đường dẫn: `ngay` phải qua `date.fromisoformat` (như `ung_dung.py:342`) vì `KhoTam.thu_muc_ngay` nhận chuỗi bất kỳ (`scripts/may_chu/kho_tam.py:86–87`); `id` / `trang_id` phải qua `KhoTam.thu_muc` / `trang_cua` (`:80–84`, `:124–129`), không tự ghép đường dẫn. `GET /api/doi-ten/anh?…` đừng đưa đường dẫn thư mục và tên file (có thể có tên người) vào URL — dùng khóa 16 ký tự của `tep_kho_nho` (`scripts/doi_ten_gcn.py:104–106`) hoặc thân POST.
- **B4.** Biến môi trường / tham số bản đặc tả chưa liệt kê: `GTDD_PYTHON` (Python chạy hộp chọn thư mục và JobRunner — `ui/core/paths.py:24`, `:297`; riêng `khoi_dong_may_chu` dùng `sys.executable`, `ui/core/tiep_nhan.py:126`); `GTDD_MAY_CHU_IP` (IP in vào QR — `scripts/may_chu/mang.py:13–14`); `GTDD_MAY` (cột Máy của nhật ký đổi tên — `scripts/quy_chu.py:54–56`); `GTDD_DIA_BAN` (đè `cau_hinh.json` — `scripts/config.py:128–129`); tham số máy chủ tiếp nhận `--cong --dia-chi --ip --dia-ban --khong-goi-y-ma --in-qr` (`scripts/may_chu_tiep_nhan.py:29–37`); tên luật tường lửa `GTDD tiep nhan ho so (8510)` phải trùng file ps1 (`ui/core/tiep_nhan.py:77–78`).
- **B5.** Test sẽ bị đụng mà bản đặc tả chưa nêu: `tests/test_tai_lieu_khop_ma.py::test_cay_ma_kien_truc_neu_du_file_ui` (:635), `::test_so_test_tung_file_neu_trong_docs_khop` (:349), `::test_tham_chieu_muc_huong_dan_chi_tiet_dung_muc` (:421); `tests/test_thong_bao.py` (6 test — canh `cau_loi` mà tầng API dùng); `tests/test_buoc3.py::test_kinh_gui_va_dia_danh_theo_dia_ban`, `::test_mac_dinh_chua_chon_dia_ban` (main — canh hai hàm mặc định trang Nhập đơn gọi).

### B.2 Tiếp nhận hồ sơ

- **B6.** Chốt "cần kiểm" và "đang có việc chạy" **chỉ nằm ở view** (`ui/views/10_tiep_nhan.py:323`, `:325–326`). `TN.chuyen` / `chuyen_vao_ho_so_quet` không xét `can_kiem`, và mã `CHUARO_…` vẫn là tên thư mục hợp lệ (`scripts/may_chu/chuyen.py:46–54`, `scripts/may_chu/kho_tam.py:31`). Endpoint chuyển — nhất là kiểu từng hồ sơ — phải tự kiểm ở máy chủ: không có việc chạy; trạng thái thuộc nhóm chờ; hồ sơ cần kiểm chỉ đi khi yêu cầu mang rõ `ca_chua_kiem`.
- **B7.** Ô tích *Chuyển cả hồ sơ chưa kiểm mã* giữ nguyên trạng thái đã tích sau lần chuyển (ô có `key`, lúc khóa vẫn giữ giá trị — `:321`; chưa chạy thử) → lô sau có hồ sơ cần kiểm sẽ đi luôn mà không ai tích lại. Cần người quyết.
- **B8.** Chú giải ô tích hứa "sau này đổi tên thư mục trong ho_so_quet trước khi OCR" (`:322`) nhưng chính cú bấm đó xếp hàng Bước 4 ngay (`:346–347`, `:370–381`): trên máy gọi được model, hồ sơ mã tạm được OCR luôn dưới mã `CHUARO_…`, không có khoảng nào để đổi tên.
- **B9.** Hàng đợi OCR không xét mã thoát của thôn trước (`:363–381` chỉ xét `running`), và `ket_noi_ocr` chỉ là kiểm kết nối (`scripts/ocr/llm_ocr.py:77–81`): Bước 4 dừng ngay (tài khoản model mất đăng nhập) thì các thôn còn lại vẫn lần lượt chạy rồi hỏng, trang không báo gì. Việc đang chạy của trang khác chỉ làm hàng đợi đứng chờ.
- **B10.** Lệnh Bước 4 của hàng đợi **không có `--workers`** → mặc định 1 hồ sơ một lúc (`scripts/4_ocr_processor.py:947`), khác trang Chạy bước OCR (thanh trượt mặc định bằng số nhân — `ui/trang/chay_buoc.py:501`); cũng không có `--khong-sap-xep` nên Bước 4 tự xếp file rời trong thư mục thôn (`ui/core/commands.py:256–258`). Giữ đúng như vậy trừ khi người dùng quyết khác.
- **B11.** Chốt chỉ một chiều: đang có việc thì không chuyển, nhưng trong lúc vòng chuyển đang chạy (không phải việc của JobRunner) không có gì chặn trang khác bấm chạy Bước 4 cho cùng thôn.
- **B12.** Nhánh phụ của thẻ kết nối: `TN.phien()` hỏng mà `/api/suc-khoe` trả lời → dùng `sk['phien']` không có PIN (`:104–108`), trang vẫn vẽ "Đang nhận hồ sơ" với dãy ô PIN rỗng và QR không kèm `?pin=` (`:128`, `:138`); QR không vẽ được → chú thích câu lỗi thay ảnh (`:139–140`); `TN.thiet_bi()` hỏng → coi như không có máy nào (`:141–144`).
- **B13.** Máy chủ do nút Mở khởi động là tiến trình tách rời (`ui/core/tiep_nhan.py:123–127`): không tắt theo giao diện, vẫn nghe `0.0.0.0:8510` với phiên còn mở. IP trong QR cố định từ lúc máy chủ khởi động (`scripts/may_chu_tiep_nhan.py:58–59`, `scripts/may_chu/ung_dung.py:66–67`) — máy đổi mạng thì QR sai tới khi khởi động lại máy chủ.
- **B14.** Đổi địa bàn ở giao diện khi đang nhận: máy chủ theo địa bàn mới ngay (`ung_dung.py:46–53`) nên hồ sơ điện thoại đang chụp dở (ở vùng chờ của địa bàn cũ) nhận 404 ở lần gửi kế. Trang không so `sk['dia_ban']` với địa bàn của giao diện.
- **B15.** Hai lần bấm Mở chồng nhau (hai tab, hoặc bấm lại khi giao diện mới không còn bị `st.spinner` chặn) → hai hộp UAC, hai tiến trình máy chủ tranh cổng. Máy chủ phải giữ "một lần mở tại một thời điểm".
- **B16.** "Hôm nay" là ngày của máy chủ (`ui/core/tiep_nhan.py:289–290`); hai câu "chưa có hồ sơ" chọn theo `ngay != hom_nay()` (`ui/views/10_tiep_nhan.py:196`). API phải trả `hom_nay`, không lấy giờ trình duyệt.
- **B17.** Ô *Điện thoại* của dải số là số **tên thiết bị khác nhau có hồ sơ trong ngày** (`scripts/may_chu/kho_tam.py:363–364`, `ui/views/10_tiep_nhan.py:190`), không phải số máy đang ghép nối. Hồ sơ có `ho_so.json` hỏng bị bỏ qua không báo (`kho_tam.py:105–109`).
- **B18.** Câu lý do của bước chuyển và của `bat_dau_nhan` chèn nguyên văn chữ của ngoại lệ (`scripts/may_chu/chuyen.py:78`; `ui/core/tiep_nhan.py:107`, `:129`, `:173`) — không qua `thong_bao`, có thể lộ đường dẫn. Tên điện thoại và mã đưa vào nhãn markdown không thoát ký tự (`ui/views/10_tiep_nhan.py:151`, `:243`) — sang Vue tự hết, đừng dùng `v-html` cho hai chỗ này.
- **B19.** Sau khi chuyển, `dau_vao/ho_so_quet/<thôn>/` có thư mục mới: nếu nền móng thêm nhớ đệm phía máy chủ cho các trang đọc thư mục này (tình trạng đơn vị OCR, Tiến độ) thì endpoint chuyển phải làm mới nhớ đệm đó.
- **B20.** Mã hồ sơ còn hai điều kiện bản đặc tả chưa ghi: không bắt đầu bằng `_` hay `.`, không kết thúc bằng `.` (`scripts/ocr/ingest.py:332`).

### B.3 Nhập đơn đăng ký

- **B21.** Đổi địa bàn khi form đang mở: *Kính gửi*, *Địa danh*, địa chỉ thôn đã chọn là của địa bàn cũ. Bản đặc tả chỉ ghi "lấy lại mặc định"; phải nói rõ giá trị đã gõ xử lý thế nào (mục quyết định) — sai là in đơn gửi nhầm Ủy ban hoặc địa chỉ thôn của xã khác.
- **B22.** Chữ người gõ có ký tự điều khiển, hoặc đúng dạng `{{CHU_HOA}}`, cũng rơi vào câu "Không điền được mẫu đơn … kiểm ba mẫu Word" dù mẫu không hỏng (`ui/core/don_dang_ky.py:181`, `:187–189`; mẫu so khớp ở `scripts/3_generate_forms.py:42` — main `:47`) — nghi ngờ, chưa chạy thử. `d['ngay']` không phải kiểu ngày thì lỗi ngoài `LOI_MAU` (`:166–170`): API phải đổi chuỗi ISO sang `date` trước.
- **B23.** Danh mục loại đất thiếu / hỏng → `loai_dat` trả `[]` (`ui/core/don_dang_ky.py:88–91`): ô *Mục đích sử dụng* chỉ còn mục trống, không nhập được mã (`ui/views/12_nhap_don.py:115`).
- **B24.** Khung `srcdoc` mang `<script>` nội tuyến của `html_don` (`ui/core/don_dang_ky.py:359–365`, `:390`): ứng dụng mới đặt chính sách nội dung cấm script nội tuyến, hoặc gắn `sandbox` thiếu `allow-scripts allow-same-origin allow-modals`, thì mất tự co vừa cột và không gọi được `contentWindow.print()`.
- **B25.** Thân yêu cầu xem trước / tải Word chứa họ tên, số giấy tờ, địa chỉ: máy chủ không ghi thân yêu cầu vào nhật ký; tên file tải về có tên người (`ten_file`, `:193–200`).

### B.4 Đổi tên theo mã GCN

- **B26.** Một thư mục chỉ **một bên ghi bộ nhớ**. Việc đọc giữ bản `kho` riêng và ghi đè cả file sau từng PDF (`scripts/doi_ten_gcn.py:365`, `:389–390`); `doi_ten` (`:631`, `:647–652`) và `doc_lai_tu_dau` (`:130–134`) đọc–sửa–ghi độc lập. Bản đặc tả chỉ khóa "một thư mục một việc đọc"; phải khóa cả **Đổi tên** và **Đọc lại từ đầu** khi thư mục đó đang đọc (giao diện mới không còn bị lượt trang chặn). Không khóa thì mục `chot` vừa ghi bị việc đọc ghi đè → file vừa đổi thành *Chưa đọc*, đọc lại là đề xuất đổi **ngược** về mã máy đọc. File tạm của bộ nhớ đặt tên theo pid (`:121`, `:299`) nên hai luồng cùng tiến trình còn giẫm file tạm của nhau.
- **B27.** `mo-thu-muc`: máy chủ phải tự kiểm `is_dir()` trước khi gọi `explorer` (`ui/core/paths.py:277–280`) — view chỉ gọi sau khi đã qua kiểm ở `ui/views/11_doi_ten_gcn.py:62`; đưa đường dẫn file thì Explorer mở file bằng chương trình mặc định.
- **B28.** Nút **Dừng** (đề xuất mới) chưa có điểm hủy trong lõi. Cách không sửa lõi: ném ngoại lệ riêng từ hàm `sau` — **không** kế thừa `OSError` / `ImportError`, nếu không sẽ bị coi là tiến trình con hỏng rồi đọc tiếp lần lượt (`scripts/doi_ten_gcn.py:408–413`); phần đã đọc còn vì bộ nhớ ghi trước khi gọi `sau` (`:390–392`); tiến trình con đang đọc dở không bị giết (`shutdown(wait=False)`, `:415`).
- **B29.** Mức tối đa của thanh trượt còn bị chặn bởi số file: view truyền `dem['chua_doc'] or len(tep)` (`ui/views/11_doi_ten_gcn.py:105`; `scripts/doi_ten_gcn.py:312–313`).
- **B30.** `sua[tên].ma = null` bị hiểu là "xóa trắng mã" (`config.nfc(None)` là chuỗi rỗng → *Chưa có mã*, `scripts/doi_ten_gcn.py:486–490`): khi không sửa mã thì bỏ hẳn khóa `ma`.
- **B31.** Đổi tên chỉ khác hoa / thường được phép (`ab123456.pdf` → `AB123456.pdf`): *Đã đúng tên* so phân biệt hoa thường (`:493`), kiểm trùng thì không (`:496–501`), lúc đổi dùng `os.path.samefile` (`:638`).
- **B32.** File không ra mã (ảnh là cả trang, có thể có tên người) **không** gửi model: chỉ mục có `khung` mới được hỏi (`:378`; `ui/views/11_doi_ten_gcn.py:98`). Ảnh cả trang vẫn nằm trong bộ nhớ JSON và đi ra endpoint ảnh — thuộc dữ liệu phải bảo vệ ở B2.
- **B33.** `OSError` ngoài chỗ view đang bắt: file biến mất giữa `ds_pdf` và `stat` (`scripts/doi_ten_gcn.py:143–144`), ghi `gan_nhat.txt` (`ui/views/11_doi_ten_gcn.py:65–66`); việc đọc gặp file bị đổi tên giữa chừng dừng với "Đọc mã dừng giữa chừng" (`scripts/doi_ten_gcn.py:138–140`, `:372`). Endpoint `thu-muc` phải bọc cả phần tính kế hoạch.
- **B34.** Đường dẫn tương đối được chấp nhận và hiểu theo thư mục chạy của tiến trình (`ui/views/11_doi_ten_gcn.py:61`); ứng dụng mới nên đổi về tuyệt đối trước khi nhớ. Hộp chọn thư mục cần "một hộp một lúc" (lời gọi chờ tới 15 phút — `ui/core/paths.py:297`).
- **B35.** Chặn thứ hai của `app.py`: chế độ kho mà Gmail chưa được chia sẻ địa bàn đang chọn cũng chặn trang Đổi tên và Nhập đơn (`ui/app.py:635–638`), ngoài chặn "chưa đăng nhập" (`:630–633`) bản đặc tả đã nêu. Dòng trung bình của Nhật ký đọc mã giữ ",0" ("4,0 giây/file", `ui/views/11_doi_ten_gcn.py:226`), khác hàm `so` của dòng cấu hình máy (`:106`).

### B.5 Tài liệu / chú thích lệch mã — thêm 7 chỗ ngoài danh sách của bản đặc tả

1. `docs/giao-dien.md:173` ghi Bước 4 của trang Tiếp nhận là "đúng lệnh của trang Chạy bước OCR" — thiếu `--workers` nên chạy 1 hồ sơ một lúc (B10).
2. Chú giải ô tích *Chuyển cả hồ sơ chưa kiểm mã* (`ui/views/10_tiep_nhan.py:322`) hứa đổi tên thư mục trước khi OCR — OCR chạy ngay (B8).
3. Docstring `tiep_nhan.thon_can_ocr` ghi "đã chuyển hôm nay" (`ui/core/tiep_nhan.py:280`) — hàm tính theo ngày đang xem.
4. Chú thích ở `ui/core/ra_soat.py:367` ("chưa chọn địa bàn" → trả rỗng) — thực tế `SystemExit` không được bắt (A7).
5. Docstring `don_dang_ky.loai_dat` ghi file danh mục hỏng thì "ô vẫn gõ được mã" (`ui/core/don_dang_ky.py:87`) — ô chọn không gõ được giá trị mới (B23); chú thích `LOI_MAU` (`:35`) ghi phủ cả mẫu hỏng (A8).
6. Câu của máy chủ tiếp nhận "thêm thôn ở thanh bên giao diện (Sửa danh sách)" (`scripts/may_chu/ung_dung.py:214`) — nút thật tên **Danh sách** (`ui/app.py:342`).
7. Chú thích `scripts/config.py` (main `:1054`, `:1058`) còn tả "ghép nối bằng PIN một lần" — trang dùng PIN phiên dùng chung; PIN một lần không còn được trang gọi.

## C. Thay đổi trên nhánh chính (`87b3579`) so với `958c9c2`

`958c9c2` là tổ tiên trực tiếp của `87b3579` (năm commit: `2ed385f` — PR #129 "Kính gửi / địa danh dòng ký theo địa bàn" — và bốn commit gộp). `git diff --stat 958c9c2 87b3579` trong phạm vi:

| File | Đổi | Ảnh hưởng tới bản đặc tả |
|---|---|---|
| `ui/core/don_dang_ky.py` | 390 → 374 dòng | Hành vi trang **không đổi**; số dòng lệch (bảng dưới). `kinh_gui_mac_dinh` gọi `3_generate_forms.kinh_gui_mac_dinh` trước, rỗng mới đọc chữ trong mẫu; `dia_danh_mac_dinh` gọi thẳng hàm Bước 3; `_thay_doan` / `_dat_kinh_gui` bỏ, dùng `thay_doan` / `dat_kinh_gui` của Bước 3 |
| `scripts/3_generate_forms.py` | 481 → 523 dòng | Thêm `thay_doan` :99, `dat_kinh_gui` :109, `kinh_gui_mac_dinh` :117, `dia_danh_mac_dinh` :124; `create_land_table` mặc định địa danh theo địa bàn (chữ ký không đổi); `person_data(row, now, dia_danh)`, `generate(…, kinh_gui='')`; `--dia-ban` luôn được áp |
| `scripts/config.py` | +1 dòng ở khoảng :998 | Mọi số dòng sau đó +1: `CHI_DOI_TEN` `:1077–1078` → `:1078–1079`; `MAY_CHU_CONG` → `:1055` |
| Không đổi | — | `ui/views/10_tiep_nhan.py`, `ui/core/tiep_nhan.py`, `ui/views/12_nhap_don.py`, `ui/views/11_doi_ten_gcn.py`, `scripts/doi_ten_gcn.py`, `scripts/may_chu/*`, `ui/core/paths.py`, `commands.py`, `runner.py`, `ui/app.py` |

Số dòng `ui/core/don_dang_ky.py` cần cập nhật (958c9c2 → main): `_gon` 47 → 48; `_ma` 58 → 59; `kinh_gui_mac_dinh` 64 → 65; `dia_danh_mac_dinh` 79 → 80; `loai_dat` 85, `loai_dat_mac_dinh` 109, `cac_thua` 118 giữ nguyên; `_dat_giay_to` 140–152 → 123–136; `tao_don` 155–190 → 139–174; `ten_file` 193 → 177; `docx_bytes` 203 → 187; chỗ `html.escape` trong `_doan` 294 → 278; `_CSS` 335–352 → 319–336; `_JS` 359–364 → 343–348; `_JS_IN` 365 → 349; `html_don` 368 → 352; chỗ thoát tiêu đề 389 → 373. Số dòng `scripts/3_generate_forms.py`: `safe_filename` 54 → 59; `replace_placeholders` 81 → 86; `remaining_placeholders` 94 → 130; `create_land_table` 106 → 142.

Việc phải cập nhật trong bản đặc tả:
1. Dòng đầu và Phụ lục 5: thư mục làm việc nay đã ở `87b3579` — bỏ lời nhắc "chậm hơn `origin/main`"; trước khi viết code vẫn chạy lại `git log -3` cho các file trong phạm vi.
2. Bảng file nguồn trang Nhập đơn và mọi `don_dang_ky.py:<dòng>` / `3_generate_forms.py:<dòng>` theo bảng trên.
3. Mục 10 trang Nhập đơn: tên test là `test_buoc3_bang_thua_mac_dinh_to_do_va_dia_danh_theo_dia_ban` (`tests/test_nhap_don.py:80`, main); thêm hai test của `tests/test_buoc3.py` (:77, :99) canh `kinh_gui_mac_dinh` / `dia_danh_mac_dinh` mà trang gọi.
4. `GET /api/nhap-don/mac-dinh` nay nạp module Bước 3 (`paths.load_script`) ngay ở lời gọi đầu — giữ cách nạp theo tên module.
5. `docs/giao-dien.md` mục 3c đã đổi ba dòng (181, 187, 188) ở main; khoảng dòng 178–188 bản đặc tả dẫn vẫn đúng. `README.md`, `docs/cac-buoc.md`, `docs/kien-truc.md`, `docs/bao-tri.md`, `docs/loi-thuong-gap.md`, `docs/HUONG_DAN_SU_DUNG.md` cũng đổi vài dòng — kiểm lại số dòng ở mục 11 của trang Nhập đơn trước khi sửa tài liệu.

## D. Danh sách kiểm hành vi phải giữ

Mỗi dòng một hành vi kiểm được bằng mắt hoặc bằng test. Mức: **[M]** mất dữ liệu / ghi nhầm · **[C]** chặn thao tác · **[H]** hiển thị. Trong từng nhóm xếp [M] → [C] → [H].

### Chung cho cả ba trang (7 dòng)

- [ ] **C-01** [M] Mọi endpoint của ba trang chỉ nhận từ `127.0.0.1`; yêu cầu ghi thiếu đầu mục riêng hoặc `Origin` khác host → 403; `Host` lạ → 403 kể cả GET.
- [ ] **C-02** [M] Lõi ném `SystemExit` hay ngoại lệ bất kỳ → phản hồi `{loi: <câu tiếng Việt>}` qua `thong_bao.cau_loi`; máy chủ không dừng, không lộ traceback / đường dẫn mã / lệnh.
- [ ] **C-03** [M] `ngay`, `id`, `trang_id`, `thu_muc` được kiểm ở máy chủ (ngày ISO; id qua `KhoTam.thu_muc`; trang qua `trang_cua`; thư mục phải `is_dir`) trước khi đụng đĩa.
- [ ] **C-04** [M] Phản hồi mang PIN, ảnh hồ sơ, ảnh dòng mã, đơn đã điền có `Cache-Control: no-store`; tên người / đường dẫn không nằm trong URL; thân yêu cầu không vào nhật ký.
- [ ] **C-05** [C] Chưa chọn địa bàn: Tiếp nhận và Nhập đơn trả câu nhắc chọn địa bàn (không lỗi 500); Đổi tên vẫn dùng được.
- [ ] **C-06** [C] Chế độ kho chưa đăng nhập Gmail, hoặc Gmail chưa được chia sẻ địa bàn đang chọn: cả ba trang bị chặn như mọi trang khác (trừ Hỏi đáp).
- [ ] **C-07** [H] Mọi nhãn in đậm trong tài liệu vẫn tìm thấy trong mã giao diện mới; số test README khớp.

### Tiếp nhận hồ sơ (44 dòng)

- [ ] **TN-01** [M] Sửa mã / chuyển: máy chủ tiếp nhận trả lời thì đi qua nó; chỉ khi bị từ chối kết nối mới ghi thẳng file; hết giờ chờ → báo bận, **không** ghi thẳng.
- [ ] **TN-02** [M] Ghi thẳng file trong tiến trình giao diện được tuần tự hóa bằng một khóa cho mỗi vùng chờ; hai yêu cầu đồng thời không làm mất nội dung `ho_so.json`.
- [ ] **TN-03** [M] Chuyển = dựng trọn gói ở `tiep_nhan/_chuyen/<id>/<Mã>/` rồi **một** lệnh rename sang `dau_vao/ho_so_quet/<thôn>/<Mã>/`; thư mục thôn không bao giờ có hồ sơ dở.
- [ ] **TN-04** [M] Trùng mã (thư mục cùng mã trong thôn / mã đã OCR ở phiên nào của địa bàn / hồ sơ khác trong vùng chờ đang chờ hoặc đã chuyển) → từ chối, không ghi đè, không tự thêm " (2)".
- [ ] **TN-05** [M] Hồ sơ đang chụp, đã chuyển, đã hủy không bao giờ được chuyển; hồ sơ trùng / lỗi chuyển chỉ chuyển được sau khi Lưu mã lại.
- [ ] **TN-06** [M] Hồ sơ cần kiểm không được chuyển trừ khi yêu cầu mang rõ `ca_chua_kiem` — kiểm ở máy chủ, không chỉ ở nút.
- [ ] **TN-07** [M] Không chuyển khi JobRunner đang chạy việc — kiểm ở máy chủ lúc nhận yêu cầu.
- [ ] **TN-08** [M] Ảnh gốc ở lại vùng chờ sau khi chuyển; trang không có thao tác xóa / hủy hồ sơ.
- [ ] **TN-09** [M] Gói chuyển gồm `<Mã> - GCN.pdf` và `<Mã> - GT.pdf` (chỉ loại có trang), trang xếp theo số thứ tự.
- [ ] **TN-10** [M] Lưu mã không hợp lệ (rỗng / không có chữ số / có `\ / : * ? " < > |` / quá 40 ký tự / bắt đầu bằng `_` hay `.` / kết thúc bằng `.`) → từ chối với nguyên văn câu `LOI_MA`, hồ sơ giữ nguyên.
- [ ] **TN-11** [M] Lưu mã thành công: hết cần kiểm, nguồn mã `tay_giao_dien`; hồ sơ trùng / lỗi chuyển về chờ chuyển; lưu lại đúng mã máy đọc = xác nhận.
- [ ] **TN-12** [M] Hồ sơ đã chuyển / đã hủy không sửa mã được (câu "… đổi mã theo quy tắc của thư mục quét").
- [ ] **TN-13** [M] Mã `CHUARO_…` không bao giờ được điền sẵn vào ô Mã hồ sơ (điền mã máy đọc hoặc để trống).
- [ ] **TN-14** [M] Bước 4 của hàng đợi chạy đúng `4_ocr_processor.py --don-vi <thôn> --engine llm` (không tham số khác) với `GTDD_DIA_BAN` của địa bàn đang chọn, một thôn một lúc.
- [ ] **TN-15** [M] Trước mỗi thôn kiểm `ket_noi_ocr`; không gọi được model → bỏ phần OCR còn lại, hồ sơ vẫn ở trạng thái đã chuyển, câu báo còn trên màn hình tới khi người dùng đóng.
- [ ] **TN-16** [M] Đóng nhận hồ sơ thu hồi mọi điện thoại và hủy PIN; hồ sơ đã nhận không đổi.
- [ ] **TN-17** [M] PIN chỉ lấy qua `/quan-tri/phien` từ chính máy; endpoint giao diện trả PIN không mở ra mạng LAN.
- [ ] **TN-18** [M] Hai máy chủ tách rời: API giao diện chỉ `127.0.0.1`; máy chủ tiếp nhận `0.0.0.0:8510` vẫn là tiến trình riêng.
- [ ] **TN-19** [C] Chế độ kho → chỉ có câu "Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy…", không thao tác nào chạy.
- [ ] **TN-20** [C] Nút Chuyển khóa theo đúng thứ tự ba lý do và nguyên văn câu (đang chạy việc / chưa có hồ sơ chờ / còn N hồ sơ cần kiểm mã).
- [ ] **TN-21** [C] Ô tích *Chuyển cả hồ sơ chưa kiểm mã* mặc định tắt, khóa khi không có hồ sơ chờ nào cần kiểm.
- [ ] **TN-22** [C] Đóng nhận hồ sơ phải qua bước xác nhận; Thu hồi từng máy thì không.
- [ ] **TN-23** [C] Nút Mở: tường lửa (bỏ qua khi đã có luật; không kiểm được thì nhắc) → máy chủ → phiên; tường lửa hỏng vẫn làm tiếp, máy chủ không lên thì dừng; trả kết quả từng bước `<Bước>: <câu>`.
- [ ] **TN-24** [C] Mở nhận hồ sơ chờ được tới khoảng 3 phút (hộp UAC); quá hạn → một bước lỗi có câu, không phải lỗi không bắt; không chạy hai lần mở chồng nhau.
- [ ] **TN-25** [C] Máy chủ tiếp nhận tắt: vẫn xem danh sách, sửa mã, chuyển được.
- [ ] **TN-26** [C] Lưu mã không bị chặn khi trùng — chỉ hiện cảnh báo `<mã>: <câu>`.
- [ ] **TN-27** [C] Hàng đợi OCR chờ khi đang có việc khác chạy; `runner.start` báo bận hoặc tên thôn sai → bỏ hàng đợi và báo.
- [ ] **TN-28** [H] Thứ tự danh sách: cần kiểm (chưa chuyển) → chờ chuyển / trùng / lỗi chuyển → đang chụp → đã chuyển; trong nhóm giờ tạo tăng dần.
- [ ] **TN-29** [H] Mở trang / đổi lọc / đổi ngày: mở sẵn hồ sơ cần kiểm đầu tiên; không có thì hồ sơ đầu có ảnh; không có thì dòng đầu.
- [ ] **TN-30** [H] Enter trong ô Mã hồ sơ = Lưu mã → tự sang hồ sơ cần kiểm kế tiếp trong danh sách đang lọc, vòng lại từ đầu; hết thì dòng kế.
- [ ] **TN-31** [H] ‹ Trước / Sau › đi theo danh sách đang lọc, khóa ở hai đầu.
- [ ] **TN-32** [H] Lọc: Tất cả / Cần kiểm mã (cần kiểm, chưa chuyển) / Chờ chuyển (gồm trùng, lỗi chuyển) / Đang chụp / Đã chuyển.
- [ ] **TN-33** [H] Dải số: Hồ sơ (không tính đã hủy), Chờ chuyển (= chờ + trùng + lỗi), Đã chuyển, Cần kiểm mã, Điện thoại; dòng "Theo thôn … | Theo điện thoại … | a trang GCN, b trang GT · k mã đã sửa tay".
- [ ] **TN-34** [H] Viên trạng thái phân biệt bằng chữ + kiểu viên; "Cần kiểm" là viên đen đặc ở danh sách, khung chi tiết hiện trạng thái thật.
- [ ] **TN-35** [H] Dấu ⚠ khi số trang GCN không phải 0 hay 2 và hồ sơ không còn đang chụp.
- [ ] **TN-36** [H] Hộp lý do cần kiểm hiện đúng câu của `TEN_LY_DO`, nối "; <lý do trùng / lỗi chuyển>" nếu có.
- [ ] **TN-37** [H] Ảnh trang lớn cạnh ô mã, mặc định GCN 1, chuyển trang GCN n / GT n; thiếu ảnh gốc dùng ảnh nhỏ; không có → "Không thấy ảnh …".
- [ ] **TN-38** [H] Dòng "Máy đọc: … · ứng viên khác: …" dưới ô mã; dòng cuối thiết bị · giờ · số trang · thư mục ảnh.
- [ ] **TN-39** [H] Thẻ kết nối ba trạng thái (đang nhận / chưa mở / máy chủ chưa chạy) với nguyên văn câu; PIN 6 ô số to, ba bước, QR `http://<IP>:8510/?pin=<PIN>`, dòng "Không quét được: mở <URL> rồi gõ PIN".
- [ ] **TN-40** [H] Danh sách điện thoại đang ghép nối chỉ gồm máy còn hạn: tên · IP · dùng lần cuối HH:MM.
- [ ] **TN-41** [H] Ngày không có hồ sơ: hai câu khác nhau cho hôm nay (theo ngày máy chủ) và ngày khác; không vẽ phần dưới.
- [ ] **TN-42** [H] Bảng Kết quả chuyển (Mã / Thôn / Kết quả / Ghi chú) còn tới khi bấm Ẩn kết quả; dòng tổng "N đã chuyển, M không chuyển (xem Ghi chú)".
- [ ] **TN-43** [H] Mục gập "Hồ sơ đã chuyển trong ngày (N)" (Mã / Thôn / Thư mục / Lúc) kèm câu đổi mã sau khi chuyển.
- [ ] **TN-44** [H] Dòng trạng thái hàng đợi: "Đang chạy <nhãn> — <thời gian>; còn N thôn chờ OCR: … Xem chi tiết ở trang Chạy bước OCR."

### Nhập đơn đăng ký (26 dòng)

- [ ] **ND-01** [M] Trang không ghi gì vào dữ liệu địa bàn; không endpoint nào của trang tạo hay sửa file.
- [ ] **ND-02** [M] Bản in = đúng bản xem trước của trạng thái form hiện tại: ô vừa gõ (chưa Enter, chưa rời ô) có trong bản in; không in bản của lời gọi cũ về muộn.
- [ ] **ND-03** [M] Bản in và bản xem trước đều là HTML của `html_don` dựng từ chính file Word đã điền; phía Vue không tự dựng lại mẫu đơn.
- [ ] **ND-04** [M] Đổi địa bàn: Kính gửi, Địa danh, danh sách địa chỉ thôn, loại đất mặc định theo địa bàn mới; không in đơn mang Kính gửi / địa chỉ thôn của địa bàn cũ mà không báo.
- [ ] **ND-05** [M] Mọi chữ người gõ được thoát ký tự trong HTML xem trước / in và trong tiêu đề tài liệu.
- [ ] **ND-06** [M] Họ tên in hoa; mọi ô gộp khoảng trắng và về NFC; mã loại đất 2–4 chữ cái gõ thường → chữ hoa.
- [ ] **ND-07** [M] Ô trống → dòng chấm (24 dấu …; ô ngắn 8 dấu …); hộp thư điện tử trống để trống; giấy tờ trống → "(i)" + 136 dấu chấm; ô bảng nhiều thửa để trống.
- [ ] **ND-08** [M] Dòng "Kính gửi" của mẫu được thay bằng ô nhập (không còn chữ ghi cứng của mẫu).
- [ ] **ND-09** [M] Mẫu nhiều thửa: dòng bảng không có chữ bị bỏ; Tổng số thửa tự đếm (không có thửa → 8 dấu …); địa danh cuối bảng theo ô nhập; địa chỉ không tô đỏ.
- [ ] **ND-10** [M] Tên file Word: `Don_<tên>_To<tờ>_Thua<thửa>.docx` / `Don_<tên>.docx` (thiếu tờ hoặc thửa) / `Don_<tên>_<n>_thua.docx` / `Don_dang_ky…` (chưa có tên).
- [ ] **ND-11** [M] Không thêm ràng buộc định dạng cho số giấy tờ, điện thoại, diện tích (ô chữ tự do, in như gõ).
- [ ] **ND-12** [C] Mẫu Word thiếu / hỏng / còn ô `{{…}}` → câu "Không điền được mẫu đơn: … — kiểm ba mẫu Word trong data/templates/word/ …"; không có nút, không có bản xem trước.
- [ ] **ND-13** [C] Module Bước 3 nạp theo tên (`paths.load_script`) — chạy được ở bản đóng gói.
- [ ] **ND-14** [C] Dùng được ở chế độ kho (thôn đọc `thon.json` trên máy) và khi đang có việc chạy.
- [ ] **ND-15** [H] Mặc định: mẫu Đất ở; ngày hôm nay (ngày máy chủ); Kính gửi / Địa danh theo địa bàn; (1) = CCCD; loại đất mẫu đất ở = ONT (xã) / ODT (phường).
- [ ] **ND-16** [H] Ô chọn: mục trống "—" đứng đầu; gõ lọc + Enter chọn mục khớp đầu tiên (không tạo giá trị mới); không điểm dừng Tab thừa (không nút ×, không nút ?).
- [ ] **ND-17** [H] Địa chỉ, Địa chỉ thửa đất, Thời hạn đề nghị, Nguồn gốc sử dụng có mục cuối "Khác — gõ tay…" mở ô `<nhãn> (gõ tay)` ngay dưới; đơn in chữ gõ tay.
- [ ] **ND-18** [H] Mục đích sử dụng: mẫu đất ở chỉ ONT, ODT; mẫu nông nghiệp mọi mã nhóm NNP theo thứ tự file; hiện `<mã> — <tên>`; mã không còn trong danh mục → về trống.
- [ ] **ND-19** [H] Bảng nhiều thửa: 7 cột (Thửa, Tờ, Địa chỉ, DT (m²), Mục đích, Thời hạn, Nguồn gốc), mở sẵn 2 dòng trống, thêm / xóa dòng; Địa chỉ chọn trong danh sách thôn, hiện rút gọn phần trước dấu phẩy, in đủ; chưa có thôn → ô chữ.
- [ ] **ND-20** [H] Địa bàn chưa có thôn: ô địa chỉ chỉ còn "—" và "Khác — gõ tay…", kèm câu "Địa bàn chưa có danh sách thôn — …".
- [ ] **ND-21** [H] ↺ Đơn mới: xóa người, thửa, thời hạn, nguồn gốc, giấy tờ (2) (3), bảng nhiều thửa; (1) về CCCD; loại đất về mặc định của mẫu; **giữ** mẫu, Kính gửi, Địa danh, ngày, Địa chỉ và Địa chỉ thửa đất (kể cả ô gõ tay).
- [ ] **ND-22** [H] Quy cách in: `@page { size: A4; margin: 0 }`, lề là padding của tờ (trái 30 mm, còn lại 20,1 mm) với `box-decoration-break: clone`, dòng bảng không cắt ngang trang, mỗi tờ một trang giấy, zoom về 1 khi in, giãn dòng tối thiểu 1,2; đơn một thửa vừa một trang A4.
- [ ] **ND-23** [H] Mẫu nhiều thửa xem trước ra 2 tờ (đơn + Danh sách các thửa đất); mẫu một thửa 1 tờ.
- [ ] **ND-24** [H] Tiêu đề tài liệu của khung in = tên file đơn bỏ đuôi `.docx`.
- [ ] **ND-25** [H] Bản xem trước tự thu nhỏ vừa bề rộng cột, khung cao theo nội dung.
- [ ] **ND-26** [H] Ba nút 🖨 In đơn (chính), ⬇ Tải Word, ↺ Đơn mới với chú giải nguyên văn; bảy nhãn ô và chữ mờ nguyên văn.

### Đổi tên theo mã GCN (44 dòng)

- [ ] **DT-01** [M] Không bao giờ ghi đè: tên mới trùng file đã có trong thư mục, hoặc hai file ra cùng tên → *Trùng tên mới*, không đổi; lúc đổi kiểm lại từng file.
- [ ] **DT-02** [M] Máy chủ tự tính lại kế hoạch từ thư mục + bộ nhớ + `sua` lúc bấm; không nhận tên mới từ trình duyệt.
- [ ] **DT-03** [M] `sua` gửi lên chỉ gồm dòng người dùng đã chạm; mỗi lần nền đổi (đọc mã, đối chiếu, đọc lại, đổi tên, đổi công tắc Nối -GCN, đổi thư mục) ô đã sửa bị bỏ — dòng vừa thành *Cần kiểm* không còn dấu tick cũ.
- [ ] **DT-04** [M] Chỉ dòng *Chắc* / *Cần kiểm* / *Sửa tay* có tick mới được đổi; mọi tình trạng khác bị ép không đổi.
- [ ] **DT-05** [M] Chỉ dòng *Chắc* (chưa đúng tên, không trùng) được tick sẵn; *Cần kiểm* phải do người tick.
- [ ] **DT-06** [M] Một thư mục một bên ghi bộ nhớ: đang đọc thì Đổi tên và Đọc lại từ đầu của thư mục đó bị khóa; hai việc đọc cùng thư mục không chạy song song.
- [ ] **DT-07** [M] Đổi tên xong: mục bộ nhớ theo sang tên mới kèm mã đã duyệt; lần sau file là *Đã đúng tên*, không đọc lại, không bị đề xuất ngược về mã máy đọc (kể cả sau Đọc lại từ đầu).
- [ ] **DT-08** [M] Mỗi lần bấm Đổi tên ghi đúng một file `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx` (cùng giây thêm `_2`) trong chính thư mục, đủ 8 cột kể cả ở bản đóng gói; file không đổi được cũng có dòng "Không đổi: <lý do>".
- [ ] **DT-09** [M] Thư mục không ghi được (không tạo được file tạm) → chưa file nào bị đổi, câu "Chưa đổi tên file nào — không ghi được vào thư mục này: …".
- [ ] **DT-10** [M] Lỗi ghi bộ nhớ / nhật ký **sau** khi đã đổi → báo đúng là đã đổi những file nào, không báo "chưa đổi file nào".
- [ ] **DT-11** [M] Từng file không đổi được báo riêng: "không còn file này trong thư mục" / "thư mục đã có file cùng tên" / "file đang mở ở chương trình khác" / "máy không cho đổi tên file".
- [ ] **DT-12** [M] Đọc tới đâu nhớ tới đó (ghi bộ nhớ sau từng file bằng file tạm + thay thế); ngắt / dừng giữa chừng không mất phần đã đọc.
- [ ] **DT-13** [M] Mục bộ nhớ chỉ dùng khi cỡ file và giờ sửa khớp; file đổi thì đọc lại riêng file đó.
- [ ] **DT-14** [M] Đối chiếu model: chỉ gửi ảnh cắt dòng mã; file không ra mã (ảnh cả trang) không gửi; công tắc tắt sẵn; mã đề xuất luôn là mã RapidOCR.
- [ ] **DT-15** [M] Model đọc khác → *Cần kiểm* + "Model OCR đọc khác: <mã>"; trùng → *Chắc*; chữ đầu mã chỉ gặp một lần trong khi chữ đầu khác gặp ≥ 3 lần → *Cần kiểm*.
- [ ] **DT-16** [M] Mã hợp lệ = 1–2 chữ cái (kể cả Đ) + 6 hoặc 8 chữ số; gõ thường / liền đều nhận; sai dạng → *Mã gõ sai dạng*; xóa trắng → *Chưa có mã*.
- [ ] **DT-17** [M] Sửa mã ở dòng chưa tick sẵn = đồng ý đổi (bỏ tick không loại được); dòng tick sẵn đã sửa mã thì theo ô tick.
- [ ] **DT-18** [M] Chỉ PDF nằm ngay trong thư mục; đường dẫn và tên file dùng nguyên văn (dấu gộp / dấu rời đều đọc và đổi được).
- [ ] **DT-19** [M] Mở thư mục chỉ gọi Explorer cho đường dẫn là thư mục có thật.
- [ ] **DT-20** [M] Đọc lại từ đầu chỉ bỏ dấu cỡ / giờ sửa của các mục, giữ mã đã duyệt, không đổi tên file nào.
- [ ] **DT-21** [C] Trang dùng được khi chưa chọn địa bàn; bản `CHI_DOI_TEN` chỉ có trang này, không khối địa bàn, không đăng nhập Google, chữ trên trang không bảo sang trang khác.
- [ ] **DT-22** [C] Ô trống → dừng; không phải thư mục → "Không thấy thư mục này trên máy — …"; lỗi liệt kê → "Không đọc được thư mục: …"; không có PDF → "Thư mục chưa có file PDF nào nằm ngay bên trong …".
- [ ] **DT-23** [C] Chọn thư mục mở hộp thoại của hệ điều hành trên máy chủ, mở sẵn ở thư mục đang ghi / lần trước; Hủy giữ nguyên; không mở được → câu nhắc dán đường dẫn; một hộp thoại một lúc.
- [ ] **DT-24** [C] Dán đường dẫn kèm nháy kép vẫn nhận; thư mục hợp lệ được nhớ làm "gần nhất" (kể cả khi chưa có PDF).
- [ ] **DT-25** [C] Công tắc Đối chiếu khóa khi máy không gọi được model (kèm lý do); không gọi được thì không đối chiếu dù công tắc đang bật.
- [ ] **DT-26** [C] Máy không có RapidOCR mà còn file chưa đọc → câu lỗi, không có nút đọc.
- [ ] **DT-27** [C] Đã đọc hết → nút Đọc lại từ đầu, có bước xác nhận "Xác nhận đọc lại N file".
- [ ] **DT-28** [C] Nút Đổi tên K file khóa khi K = 0.
- [ ] **DT-29** [C] Đọc song song bằng tiến trình con chạy được dưới máy chủ mới (tiến trình con không khởi động lại ứng dụng); hỏng thì đọc lần lượt kèm cảnh báo.
- [ ] **DT-30** [C] Model không trả lời một lần → ngừng hỏi phần còn lại, cảnh báo "… K file chưa được đối chiếu …".
- [ ] **DT-31** [C] Số đo tốc độ chỉ ghi cho lượt từ 10 file, không model, song song không hỏng; cộng dồn theo số luồng.
- [ ] **DT-32** [H] Dòng cấu hình máy + thanh trượt luôn hiện (kể cả đã đọc hết), số của chính máy đang chạy, đọc lại mỗi lần tải; ba biến thể câu tốc độ nguyên văn.
- [ ] **DT-33** [H] Thanh trượt 1…tối đa, mặc định = gợi ý, ẩn khi tối đa = 1, tự hạ khi tối đa tụt; tối đa không quá số file phải đọc.
- [ ] **DT-34** [H] Nhãn nút: "Đọc mã N file" (N = chưa đọc + chưa đối chiếu) / "Đối chiếu N file bằng model OCR".
- [ ] **DT-35** [H] Tiến độ: "Đã đọc i/N file (vừa xong <tên>) · còn khoảng <thời gian>"; bảng 15 file vừa xong, mới nhất trên cùng, 8 cột.
- [ ] **DT-36** [H] Bảng: Đổi / Tên hiện tại / Ảnh mã / Mã GCN / Tình trạng / Ghi chú; nhóm sai dạng, trùng → chưa có mã, cần kiểm → sửa tay → chắc → chưa đọc → đã đúng tên; trong nhóm theo tên kiểu tự nhiên; thứ tự không nhảy khi đang sửa.
- [ ] **DT-37** [H] Ảnh mã nằm cạnh mã, phóng to được.
- [ ] **DT-38** [H] Dòng tóm tắt "Sẽ đổi tên K file" + tối đa sáu phần phụ đúng thứ tự, bỏ phần bằng 0; mỗi dòng sai dạng / trùng một chú thích `<file>: <lý do>`.
- [ ] **DT-39** [H] Mục gập Xem trước K tên mới (Tên hiện tại / Tên mới / Nguồn mã).
- [ ] **DT-40** [H] Kết quả: "Đã đổi tên K file — nhật ký của lần này: <file>." chỉ khi K > 0; mỗi file hỏng một câu "Không đổi được <cũ> → <mới>: <lý do>."
- [ ] **DT-41** [H] Nối -GCN tắt sẵn; bật → `<Mã>-GCN.pdf`; *Đã đúng tên* / *Trùng tên mới* tính theo kiểu tên đang chọn.
- [ ] **DT-42** [H] Nhật ký đọc mã: dòng tóm tắt luôn hiện + bảng 9 cột, mở sẵn một lần ngay sau khi đọc; không ẩn cột ở bản đóng gói.
- [ ] **DT-43** [H] Nhật ký đổi tên: "(N dòng, K lần đổi, mới nhất trước)", gộp mọi file nhật ký; file hỏng bỏ qua.
- [ ] **DT-44** [H] Bản đóng gói ẩn cột Nguồn mã, Máy đọc ở bảng Xem trước và bảng Nhật ký đổi tên.

## E. Độ tin cậy của bản đặc tả theo từng mục

| Trang | Mục | Độ tin cậy | Lý do |
|---|---|---|---|
| Tiếp nhận | 1–2 Mục đích, file nguồn, quan hệ máy chủ | Vừa | Số dòng, tên hàm, đường API đều đúng; riêng bảo đảm "một người ghi" nói quá so với mã (A1) |
| Tiếp nhận | 3–4 Bố cục, trạng thái | Cao | Nhãn, câu chữ, điều kiện khóa khớp từng dòng mã; chỉ sót việc câu báo của hàng đợi biến mất (A6) |
| Tiếp nhận | 5 Thao tác → API | Vừa | Hàm gọi đúng; đề xuất endpoint chuyển chưa đưa chốt "cần kiểm" / "đang chạy việc" về máy chủ (B6) |
| Tiếp nhận | 6–7 Việc chạy lâu, chế độ | Vừa | Sai ba chỗ về giới hạn thời gian, hạn mức, an toàn nhiều tab (A2–A5) |
| Tiếp nhận | 8–9 Lách Streamlit, quy tắc | Cao | Đủ và đúng; thiếu ô tích dính (B7), chú giải trái hành vi (B8), không xét mã thoát (B9) |
| Tiếp nhận | 10–13 Test, tài liệu, đánh giá | Cao | Số test và nội dung test khớp; danh sách tài liệu đúng dòng |
| Nhập đơn | 1–6 | Cao | Khớp mã từng ô, từng mặc định; trang đơn giản, không ghi dữ liệu |
| Nhập đơn | 7 Chế độ | Vừa | Sai về hành vi khi chưa chọn địa bàn (A7); chưa nêu việc đổi địa bàn giữa chừng (B21) |
| Nhập đơn | 8–9 | Cao | Quy cách in và quy tắc điền khớp `don_dang_ky.py`; riêng phạm vi `LOI_MAU` nói quá (A8) |
| Nhập đơn | 10–13 | Cao | Khớp; cần cập nhật theo main (mục C) |
| Đổi tên | 1–3 Mục đích, file, bố cục | Cao | Khớp mã, kể cả ba biến thể câu cấu hình máy và thứ tự bảng |
| Đổi tên | 4–5 Trạng thái, API | Vừa | Mô hình `sua` ở trình duyệt thiếu điều kiện bỏ khi nền đổi (A10); thiếu khóa ghi bộ nhớ và kiểm `is_dir` (B26, B27) |
| Đổi tên | 6–7 | Cao | Mô tả đọc song song, bản đóng gói, các chế độ đều đúng |
| Đổi tên | 8–9 | Vừa | Bảo đảm "chưa đổi file nào" nói quá (A9); phần còn lại đúng |
| Đổi tên | 10–13 | Cao | Khớp test và tài liệu |
| Phụ lục | — | Vừa | Danh sách endpoint khớp các mục; ghi chú commit đã cũ (A12) |
