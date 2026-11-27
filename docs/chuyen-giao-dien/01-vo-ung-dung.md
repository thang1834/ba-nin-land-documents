# Vỏ ứng dụng, thanh bên, trạng thái chung — đặc tả chuyển đổi (commit 958c9c2)

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

Phạm vi: `ui/app.py` (650 dòng), `ui/core/paths.py`, `ui/core/kho_ui.py`, `ui/core/thong_bao.py`, `ui/core/tien_trinh.py`, phần địa bàn / thôn / mã xã / cờ bản phát hành của `scripts/config.py`, phần khai báo của `scripts/da_lam.py`, cùng `ui/core/runner.py`, `ui/core/nap_lai.py`, `scripts/kho/__init__.py`, `scripts/kho/xac_thuc.py`, `scripts/kho_dang_nhap.py` (đọc thêm vì vỏ gọi thẳng). Mọi file trên giống hệt bản commit `958c9c2` lúc đọc (so bằng `git show HEAD:<file>`).

Quy ước dẫn chiếu: `app.py:NNN` = `ui/app.py`; `kho_ui:NNN` = `ui/core/kho_ui.py`; `paths:NNN` = `ui/core/paths.py`; `config:NNN` = `scripts/config.py`; `da_lam:NNN` = `scripts/da_lam.py`. Chữ trong ngoặc kép / khối mã là NGUYÊN VĂN trên giao diện. Không mô tả file `.bat`, trang Quản trị kho, thân từng trang (người khác lo).

Mục "Phụ lục A" cuối file gom các chỗ tài liệu lệch code.

---

## 1. Điều hướng

### 1.1 Danh sách trang (bản đầy đủ)

Dựng ở `app.py:188–211` bằng `st.navigation(pages, expanded=True)`; `pages` là dict "tiêu đề mục → danh sách trang", thứ tự mục và trang đúng như bảng. Biểu tượng lấy từ `ICON` (`app.py:179–183`), đều là Material Symbols (`:material/<tên>:`).

| Mục (tiêu đề nhóm) | Tiêu đề trang | File | url hiện nay | Biểu tượng Material | Điều kiện hiện |
|---|---|---|---|---|---|
| Tổng quan | Tiến độ | `views/9_tien_do.py` | `/tien_do` | `monitoring` | luôn (bản đầy đủ) |
| Luồng Excel đất đai | Chạy bước Excel | `views/1_luong_excel.py` | `/` (trang mặc định, `default=True`) | `table_chart` | luôn |
| Luồng Excel đất đai | Sổ theo dõi | `views/4_so_theo_doi.py` | `/so_theo_doi` | `menu_book` | luôn |
| Luồng Excel đất đai | Bản đồ | `views/5_ban_do.py` | `/ban_do` | `map` | luôn |
| Luồng Excel đất đai | Báo cáo ngày | `views/7_bao_cao_ngay.py` | `/bao_cao_ngay` | `bar_chart` | luôn |
| Luồng hồ sơ quét (OCR) | Nhập đơn đăng ký | `views/12_nhap_don.py` | `/nhap_don` | `edit_document` | luôn |
| Luồng hồ sơ quét (OCR) | Tiếp nhận hồ sơ | `views/10_tiep_nhan.py` | `/tiep_nhan` | `photo_camera` | luôn |
| Luồng hồ sơ quét (OCR) | Đổi tên theo mã GCN | `views/11_doi_ten_gcn.py` | `/doi_ten_gcn` | `drive_file_rename_outline` | luôn |
| Luồng hồ sơ quét (OCR) | Chạy bước OCR | `views/2_luong_ocr.py` | `/luong_ocr` | `document_scanner` | luôn |
| Luồng hồ sơ quét (OCR) | Rà soát OCR | `views/3_ra_soat_ocr.py` | `/ra_soat_ocr` | `fact_check` | luôn |
| Quản trị | Quản trị kho | `views/8_quan_tri_kho.py` | `/quan_tri_kho` | `admin_panel_settings` | chỉ khi `paths.tren_kho() and not config.BAN_PHAT_HANH` (`app.py:204–205`) |
| Tài liệu | Hỏi đáp | `views/6_huong_dan.py` | `/huong_dan` | `help` | luôn |

- url do Streamlit suy từ tên file bỏ số đầu (chú thích `app.py:187`); trang mặc định có url rỗng. Tên file `6_huong_dan.py` cố ý giữ để url `huong_dan` không đổi ("link cũ / đánh dấu", `app.py:206`).
- Liên kết trong trang đang dựa vào url này: `ui/trang/chay_buoc.py:711` `[Rà soát OCR](ra_soat_ocr)`, `:715` `[Sổ theo dõi](so_theo_doi)`, `:733` `[Báo cáo ngày](bao_cao_ngay)`; `app.py:239` `st.page_link('views/5_ban_do.py', …)`; trang Sổ theo dõi đọc tham số truy vấn (`ui/views/4_so_theo_doi.py:28–32`, cột *Mở hồ sơ*). Bộ định tuyến Vue phải có đường dẫn tương đương (xem câu hỏi mở Q3).
- Mục "Quản trị" chèn TRƯỚC "Tài liệu" để Hỏi đáp luôn đứng cuối. (Mẹo Streamlit: mục có khóa `''` bị xếp lên đầu nên Hỏi đáp phải nằm dưới một mục có tên — `app.py:185–186`.)
- So sánh trang đang mở trong vỏ dùng TIÊU ĐỀ trang (`nav.title`): `'Bản đồ'` (`app.py:222`), `'Hỏi đáp'` (`:630`, `:635`, `:640`), `'Đổi tên theo mã GCN'` (`:640`).

### 1.2 Bản một trang

- `config.CHI_RA_SOAT` (`app.py:207–208`): `pages` = MỘT trang *Rà soát OCR* (`default=True`, url `/`). Streamlit không vẽ danh sách trang; dải thu gọn chỉ còn nút ». Thanh bên không có ô Thôn / TDP (`app.py:610`), không có khối Kho (chế độ luôn `local`, `scripts/kho/__init__.py:59–60`).
- `config.CHI_DOI_TEN` (`app.py:209–210`, xét SAU nên thắng nếu cả hai cùng bật — `dong_goi` không cho bật cả hai): MỘT trang *Đổi tên theo mã GCN*; thanh bên KHÔNG có khối địa bàn (`app.py:606`), không khối Kho.

### 1.3 Trang nào mở được khi thiếu điều kiện (ba cổng chặn của vỏ, theo thứ tự `app.py:630–645`)

| Tình huống | Trang vẫn mở | Trang bị chặn (thân trang thay bằng câu nhắc) |
|---|---|---|
| Chế độ kho, chưa đăng nhập / đang chờ đăng nhập / lỗi kho ở khối Kho (`_kho_ok is False`) | Hỏi đáp | mọi trang khác — kể cả Đổi tên theo mã GCN và Quản trị kho |
| Chế độ kho, địa bàn đang làm không nằm trong danh sách được chia sẻ (`_dia_ban_ok is False`) | Hỏi đáp | mọi trang khác |
| Chưa có địa bàn (`not config.DIA_BAN`) | Hỏi đáp, Đổi tên theo mã GCN | mọi trang khác (kể cả Tiến độ) |

Câu nhắc nguyên văn ở mục 2 bước 13. Danh sách trang ở thanh bên vẫn hiện đủ trong cả ba tình huống — bấm vào thì thấy câu nhắc.

Ghi chú: "chưa có địa bàn" chỉ xảy ra khi danh sách địa bàn RỖNG (hoặc bản chỉ Đổi tên): còn địa bàn trong danh sách mà `cau_hinh.json` chưa ghi thì vỏ tự chọn địa bàn đầu tiên (mục 3.3).

### 1.4 Cổng riêng của trang (ngoài vỏ — để người làm khung biết; chi tiết thuộc đặc tả từng trang)

- Chế độ kho, ba trang chỉ hiện lời nhắc rồi dừng: Tiến độ (`ui/views/9_tien_do.py:24–27`), Báo cáo ngày (`ui/views/7_bao_cao_ngay.py:26–29`), Tiếp nhận hồ sơ (`ui/views/10_tiep_nhan.py:28–31`).
- Quản trị kho: không phải chế độ kho → "Trang này chỉ dùng ở chế độ kho Drive."; không phải máy quản trị → lời nhắc (`ui/views/8_quan_tri_kho.py:25–32`).
- Nhập đơn đăng ký dùng được cả hai chế độ; Đổi tên theo mã GCN không theo địa bàn.

---

## 2. Trình tự một lượt chạy của `app.py`

Streamlit chạy lại CẢ `ui/app.py` cho tab đó mỗi lần người dùng tương tác (bấm, chọn, gõ). Callback `on_change` / `on_click` của widget chạy TRƯỚC bước 1. Thứ tự từ trên xuống:

1. **Nạp lại code** (`app.py:23–24`): `nap_lai.kiem_tra()` so mtime mọi module dưới `ui/`, `scripts/`; có file đổi → gỡ module cục bộ khỏi `sys.modules` (trừ `nap_lai.BO_QUA`: `core.nap_lai`, `core.runner`, `core.so_nen`, `kho.loi`, `__main__` — `ui/core/nap_lai.py:26–28`), xóa cache bytecode trang. Trả danh sách file đổi → `_code_doi`.
2. **Import** `core.paths` (đưa `scripts/` vào `sys.path`, nạp `config`), `core.thong_bao`, `core.runner.get_runner`, `da_lam`; `CA_XA = '(cả xã)'` (`app.py:26–31`).
3. **Cấu hình trang** (`app.py:36–37`): tiêu đề tab `GTDD — <paths.ten_hien_dia_ban()>` khi đã có địa bàn (ví dụ `GTDD — Bắc Ninh › Cẩm Lý`), không thì `GTDD`; biểu tượng tab `🗂️`; bố cục rộng (`layout='wide'`); thanh bên `initial_sidebar_state='collapsed'`.
4. **CSS chung** (`app.py:65–154`, một khối `st.html("<style>…")`) — toàn bộ kiểu dáng vỏ + vài kiểu của trang Chạy bước / Bản đồ đặt nhờ ở đây (mục 9, 10).
5. **JS thu gọn thanh bên** (`app.py:160–173`, `THU_GON_JS` trong `st.container(key='thanh_ben_js')` ẩn bằng CSS): chạy một lần mỗi lần tải trang.
6. **Code vừa đổi** (`app.py:174–176`): `st.cache_data.clear()` + toast "Đã cập nhật giao diện bản mới" (biểu tượng `autorenew`).
7. **Điều hướng** (`app.py:179–211`): dựng `pages` theo mục 1, `nav = st.navigation(...)`.
8. **Bộ chạy việc** (`app.py:213`): `runner = get_runner()` — một `JobRunner` cho cả tiến trình (`ui/core/runner.py:135–143`), mỗi lúc một việc.
9. **Phát hiện địa bàn đổi ở tab khác** (`app.py:598` → `_dia_ban_doi_o_tab_khac`, `app.py:582–593`): có thể `st.rerun()` NGAY — lượt này dừng ở đây, cú bấm của lượt bị bỏ (mục 5.2).
10. **Chế độ kho** (`app.py:599–601`): `_tren_kho = kho_ui.tren_kho()`; nếu kho: `kho_ui.lam_moi_sau_viec(runner)` (bỏ nhớ đệm phần mà việc vừa xong đã đổi — TRƯỚC khi vẽ thanh bên).
11. **Thanh bên** (`app.py:603–617`), theo thứ tự:
    a. chế độ kho: `_kho_ok = kho_ui.ve_thanh_ben(runner)` (khối ☁ Kho Drive; `False` khi chưa dùng được kho);
    b. nếu `_kho_ok is not False` và không phải bản chỉ Đổi tên: khối "Địa bàn làm việc" — `_dia_ban_ok = _chon_dia_ban(_tren_kho)`; rồi nếu đã có địa bàn và không phải bản chỉ Rà soát: `_chon_tdp()`. Hai hàm này có thể ghi cấu hình rồi `st.rerun()` (đổi địa bàn / thôn, hoặc phát hiện thôn đổi ở tab khác);
    c. trạng thái việc: đang chạy → `_trang_thai_tu_cap_nhat()` (fragment 3 giây), không thì `_trang_thai_chay()`;
    d. dòng phiên bản nếu `paths.phien_ban_ma()` khác rỗng.
12. **Cảnh báo "đổi ở tab khác"** ở đầu vùng trang (`app.py:619–628`), mỗi câu hiện đúng một lượt:
    - địa bàn: `st.warning` "Địa bàn vừa được đổi ở tab khác: {cũ} → {mới}. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần." — `{cũ}`, `{mới}` là tên có dấu dạng `Tỉnh › Phường` (`config.ten_co_dau`). Cùng lúc đặt `st.session_state['dia_ban_doi_luot_nay']` = cặp (cũ, mới) hoặc `None` (`app.py:620`) cho trang đọc.
    - thôn: `st.warning` "Thôn / TDP vừa được đổi ở tab khác: {cũ} → {mới}. Trang đã nạp lại theo thôn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần." — giá trị rỗng hiện là `(cả xã)`.
13. **Ba cổng chặn thân trang** (`st.stop()` sau câu nhắc):
    - `app.py:630–633` — `_kho_ok is False` và trang khác Hỏi đáp → `st.info` "Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — Google mở trang đăng nhập trong trình duyệt, mật khẩu chỉ gõ trên trang của Google."
    - `app.py:635–638` — `_dia_ban_ok is False` và trang khác Hỏi đáp → `st.warning` "Gmail này chưa được chia sẻ địa bàn {tinh/phuong} trên kho (vừa đổi Gmail, hoặc quản trị vừa thu quyền) — chọn địa bàn khác ở thanh bên, hoặc nhờ quản trị cấp quyền rồi tải lại trang."
    - `app.py:640–645` — chưa có địa bàn và trang không phải Hỏi đáp / Đổi tên theo mã GCN → `st.info`:
      - bản thường: "Chọn địa bàn ở thanh bên (bấm **»** ở mép trái để mở), hoặc bấm **Thêm địa bàn** ở thanh bên để tạo. Mỗi địa bàn là một thư mục data/<tinh>/<phuong>/ gồm dau_vao/ (Excel TDP, PDF quét, bản đồ .dgn) và kết quả từng phiên trong dot/<mã phiên>/."
      - bản chỉ Rà soát: "Chép thư mục phiên Bước 4 của máy chạy OCR vào `{DATA_ROOT}\data`, giữ nguyên đường dẫn `<tinh>/<phuong>/dot/<mã phiên>/` như trên máy đó, rồi tải lại trang (F5)."
14. **Chạy trang** (`app.py:647–650`): `nav.run()`; `finally: nap_lai.chup()`.

Quy tắc ngầm quan trọng: khối thanh bên vẽ TRƯỚC thân trang nên không được ném lỗi ra ngoài — một ngoại lệ ở đó làm mọi trang (cả Hỏi đáp) chỉ còn báo lỗi (`docs/bao-tri.md` mục 4). Trong ứng dụng một trang: API của thanh bên lỗi thì chỉ khối đó báo, trang vẫn dùng được.

---

## 3. Thanh bên

### 3.1 Bố cục, thu gọn / mở

Thứ tự từ trên xuống khi MỞ: (1) danh sách trang theo mục; (2) vạch ngăn; (3) khối **☁ Kho Drive** (chỉ chế độ kho); (4) khối **Địa bàn làm việc** (Tỉnh / thành phố, Phường / xã + nút Thêm, dòng "Mã xã … · Đã làm …" + bánh răng, Thôn / TDP + nút Danh sách); (5) trạng thái việc; (6) dòng phiên bản.

- **Luôn thu gọn mỗi lần mở / tải lại trang** (người dùng yêu cầu 04/11/2026), kể cả khi chưa có địa bàn; chuyển trang trong app KHÔNG thu lại thanh bên đang mở.
- **Thu gọn = dải 60 px** ở mép trái (không biến mất): trên cùng là nút **»** mở thanh bên (đặt cố định cách mép trên 16 px, mép trái 16 px), dưới là cột biểu tượng trang (20 px, canh giữa); rê chuột vào biểu tượng hiện tên trang trong nhãn nổi bên phải (nền `#1f2937`, chữ trắng, bo 6 px); tiêu đề mục, vạch ngăn và toàn bộ phần dưới (kho, địa bàn, trạng thái, phiên bản) ẩn. Bấm biểu tượng = chuyển trang.
- **Mở**: nút **«** nổi ở góc phải trên của thanh bên (không chiếm một hàng riêng); danh sách trang bắt đầu sát đầu (đệm 12 px).
- Bản một trang: dải 60 px chỉ có ».

### 3.2 Khối ☁ Kho Drive (`kho_ui.ve_thanh_ben`, `kho_ui:951–1059`) — chỉ chế độ kho

Tiêu đề `**☁ Kho Drive**`. Các nhánh, xét theo thứ tự; hàm trả `False` = chưa dùng được kho (vỏ sẽ ẩn khối địa bàn và chặn trang):

1. **Đang chờ đăng nhập** (có tiến trình `kho_dang_nhap.py` trong `kho_ui._dang_nhap['p']` chưa thoát): `st.info` "Đang chờ bạn đăng nhập Google trong cửa sổ trình duyệt vừa mở…" + nút **Hủy đăng nhập** (key `kho_huy_dang_nhap`, giết tiến trình). Khối tự kiểm 2 giây/lần, tiến trình thoát thì vẽ lại cả trang. → `False`.
2. **Tiến trình đăng nhập vừa thoát**: đọc toàn bộ output + mã thoát (chỉ MỘT tab đọc được, dưới khóa), cất vào `st.session_state['kho_dang_nhap_kq']` của tab đó, `lam_moi()` (bỏ hết nhớ đệm).
3. **Kết quả đăng nhập lỗi** (mã thoát khác 0, chỉ ở tab đã đọc kết quả; F5 là hết) — `st.error`:
   - có dòng bắt đầu bằng `✗` trong output → "Đăng nhập không xong: {câu sau dấu ✗ của dòng ✗ cuối}";
   - output rỗng (bị Hủy) → "Đăng nhập không xong: đã hủy — bấm "Đăng nhập Google" để làm lại.";
   - còn lại → "Đăng nhập không xong: lỗi chương trình — bấm "Đăng nhập Google" lại; vẫn lỗi thì gửi phần Chi tiết bên dưới cho quản trị." + mục gập **Chi tiết** chứa nguyên output.
4. **Chưa có token** (`xac_thuc.co_token('nguoi')` sai): `st.warning` "Máy này chưa đăng nhập Gmail của bạn." + nút chính **Đăng nhập Google** (key `kho_dang_nhap_nut`, rộng hết, tooltip "Mở trang đăng nhập Google trong trình duyệt; mật khẩu chỉ gõ trên trang của Google"). → `False`.
5. **Đọc số liệu lỗi** (`tom_tat()` ném `KhoLoi` — mất mạng, token hết hạn): `st.error` "Kho Drive: {câu lỗi}" + nút **Đăng nhập lại** (key `kho_dang_nhap_lai`, tooltip "Đăng nhập hết hạn (app đang ở chế độ thử: 7 ngày)"). → `False`.
6. **Đã đăng nhập** (→ `True`), lần lượt:
   - dòng "Gmail: **{email}**" + nút biểu tượng đăng xuất (`logout`, key `kho_dang_xuat`, tooltip "Đăng xuất — bỏ đăng nhập Gmail này trên máy này"; KHÓA khi đang chạy việc) → `xac_thuc.dang_xuat('nguoi')` + `lam_moi()`;
   - thanh dung lượng "Gmail của bạn: {đã dùng} / {giới hạn}" (hoặc dòng chữ "… (không giới hạn)") — `thanh_dung_luong`, `kho_ui:942`;
   - dung lượng kho: bản ghi hỏng → `st.warning` "Bản ghi dung lượng kho (_he_thong/dung_luong.json) không đọc được (máy quản trị chạy bản mã khác máy này, hoặc file bị sửa tay) — báo quản trị ghi lại; các việc khác vẫn làm bình thường."; chưa có bản ghi → chú thích "Chưa có số liệu dung lượng kho (máy quản trị chưa chạy việc nền)."; có → thanh "Kho: … / …" + câu đánh giá của `dung_luong.danh_gia_kho` (≥ 80 % vàng "Kho đã dùng N%: … — báo quản trị nâng gói Google One"; ≥ 95 % đỏ "Kho gần đầy (N%): … — quản trị nâng gói Google One hoặc dọn _cu_*/thùng rác trước khi đẩy thêm") + nếu bản ghi cũ quá 1 giờ: `st.warning` "Việc nền kho không cập nhật từ {giờ máy} — báo quản trị (file mới chưa về kho).";
   - có file chờ: chú thích "{N} file của bạn chờ kho nhận sở hữu (việc nền máy quản trị nhận 10 phút/lần).";
   - có khóa: mục gập "Khóa máy này đang giữ ({N})" — mỗi khóa một dòng "`{tên}` — hết hạn {giờ máy}" + nút **Giải phóng khóa của máy này** (key `kho_giai_phong`, khóa khi đang chạy việc, tooltip "Sau khi bấm Dừng hoặc máy treo: bỏ khóa để người khác làm được ngay, khỏi chờ 10 phút"): xong → toast "Đã giải phóng {N} khóa" (+ "; giữ {M} khóa của lần chạy đang chạy trên máy này"), biểu tượng `lock_open`; lỗi kho → `st.error` "Không giải phóng được khóa: {lỗi} — kiểm mạng rồi bấm lại (khóa không bỏ được tự hết sau 10 phút).";
   - có lần chạy dở (vùng tạm còn sót, không tính lần chạy đang sống): `st.warning` "{N} lần chạy trên máy này chưa đẩy xong kết quả lên kho." + nút **⬆ Đẩy tiếp lên kho** (key `kho_tiep_tuc`, khóa khi đang chạy việc) → `runner.start('Đẩy tiếp kết quả lên kho', 'chay_tren_kho.py', ['--tiep-tuc'], extra_env=commands.moi_truong_chay())`; runner bận (tab khác vừa chạy việc) → `st.error` với câu "Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong." và KHÔNG vẽ lại;
   - địa bàn đang làm có trong danh sách được chia sẻ: nút liên kết **Mở địa bàn trên Drive** → `https://drive.google.com/drive/folders/{ID thư mục địa bàn}`.

Số liệu (dung lượng, file chờ, khóa) nhớ kiểu nền 30 giây: quá hạn thì lượt vẽ dùng bản cũ, luồng nền đọc lại, lượt sau mới có số mới — không chặn trang (mục 6.8).

### 3.3 Khối "Địa bàn làm việc" (`app.py:607–611`, `_chon_dia_ban` `app.py:504–579`)

Tiêu đề khối: biểu tượng `location_on` + "Địa bàn làm việc" (đậm 13 px). Các ô KHÔNG có nút "?".

**Nguồn danh sách** (`ds`, mỗi phần tử là mã `tinh/phuong` không dấu):
- chế độ máy: `config.liet_ke_dia_ban(config.DATA_ROOT)` (`config:112`) — thư mục `data/<tinh>/<phuong>/dau_vao` tồn tại (bản chỉ Rà soát nhận cả `…/dot`);
- chế độ kho: `kho_ui.xoa_loi()` rồi `kho_ui.ds_dia_ban()` (địa bàn Gmail này được chia sẻ), lỗi lấy bằng `kho_ui.loi_gan_nhat()`;
- địa bàn đang làm (`config.DIA_BAN`) không có trong danh sách thì vẫn chèn lên đầu để người dùng chọn sang địa bàn khác.

**Khi danh sách có phần tử:**
- Ô **Tỉnh / thành phố** (key `tinh_chon`): các thư mục cấp 1 của `ds`, nhãn là tên tỉnh có dấu (`config.ten_co_dau`: tên đã nhớ trong `cau_hinh.json["ten_dia_ban"]`, không có thì bảng `TEN_TINH_CHUAN` / `TEN_XA_CHUAN`, không có nữa thì mã thư mục).
- Hàng ngang (ô chọn giãn hết chỗ + nút cao bằng ô): ô **Phường / xã** (key `dia_ban_chon`, giá trị là `tinh/phuong`, nhãn là tên xã có dấu, chỉ liệt kê xã của tỉnh đang chọn) + nút chữ **Thêm** (biểu tượng `add`, key `dia_ban_them`) mở hộp *Thêm địa bàn*.
- Dòng phụ một hàng (chữ xám 12 px, tràn thì cắt "…"): "Mã xã: {mã}" hoặc "Mã xã: chưa khai", rồi " · ", rồi "Đã làm: {tên file}" hoặc "Đã làm: chưa khai" (`app.py:548`); cuối dòng nút bánh răng (`settings`, popover key `dia_ban_khai_bao`) chứa hai nút **Mã xã** (key `ma_xa_mo`) và **Danh sách đã làm** (key `da_lam_mo`), cả hai có biểu tượng `edit`, mở hộp thoại tương ứng.
- Cảnh báo dưới ô (chế độ kho): liệt kê lỗi → `st.warning` "Không đọc được danh sách địa bàn trên kho: {lỗi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại"." (KHÔNG chặn trang); địa bàn đang làm không có trong danh sách và liệt kê không lỗi → `st.warning` "Gmail này chưa được chia sẻ địa bàn {tinh/phuong} trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền." và hàm trả `False` (chặn trang).
- **Đổi địa bàn** (`app.py:562–565`): giá trị ô Phường / xã khác địa bàn đang làm → `config.dat_dia_ban(chon, root=config.DATA_ROOT, root_mau=config.MAU_ROOT, luu=True)` rồi vẽ lại. Đổi ô Tỉnh → ô Phường / xã về xã ĐẦU TIÊN của tỉnh đó → đổi địa bàn ngay (không hỏi). Máy có địa bàn mà `cau_hinh.json` chưa ghi địa bàn nào → tự chọn địa bàn đầu danh sách theo cùng đường này.
- Đổi địa bàn KHÔNG xóa nhớ đệm (khóa cache của các trang đã có địa bàn / ID file).

**Khi danh sách rỗng** (`app.py:566–576`): một câu + nút chính **Thêm địa bàn** (rộng hết, cùng key `dia_ban_them`):
- lỗi kho: `st.error` "Không đọc được danh sách địa bàn trên kho: {lỗi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại".";
- kho, rỗng thật: `st.error` "Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu cho quản trị, hoặc nhờ quản trị cấp quyền.";
- máy: `st.info` "Chưa có địa bàn nào — tạo địa bàn đầu tiên."

### 3.4 Ô Thôn / TDP (`_chon_tdp`, `app.py:318–352`) — không có ở bản chỉ Rà soát / chỉ Đổi tên, và khi chưa có địa bàn

- Hàng ngang: ô **Thôn / TDP** (key `tdp_chon`) + nút chữ **Danh sách** (biểu tượng `edit`, key `thon_mo`) mở hộp *Danh sách thôn / TDP*.
- Lựa chọn: `(cả xã)` + danh sách thôn. Danh sách thôn = `paths.list_thon()` (file `thon.json` của địa bàn) nếu có; không thì các TDP có phiên Bước 1 (`paths.list_tdp()`). Thôn đang lưu mà không còn trong danh sách vẫn được nối vào cuối (để không mất lựa chọn đang dùng).
- Giá trị đang chọn: `paths.tdp_hien()` = `config.chon_tdp(config.DIA_BAN)` — đọc `data/cau_hinh.json["tdp"][<địa bàn>]` MỖI LẦN gọi; `''` = cả xã.
- Đổi lựa chọn: so bằng `config.chuan_tdp` (NFC, gộp khoảng trắng, không phân biệt hoa thường); khác thì `config.luu_tdp(config.DIA_BAN, <tên NFC>)` (`config:218`) rồi vẽ lại. Không xóa nhớ đệm.
- Ý nghĩa cho các trang: là đơn vị OCR (`paths.don_vi_ocr()`), phạm vi lọc thửa (`paths.tdp_loc()` — chỉ lọc khi thôn có phiên Bước 1 riêng).

### 3.5 Trạng thái việc đang chạy (`_trang_thai_chay`, `app.py:216–223`)

- Đang chạy: `st.warning` "Đang chạy: {nhãn việc} ({N phút M giây})"; khối tự vẽ lại 3 giây/lần (`app.py:243`).
- Không chạy nhưng đã từng chạy việc trong tiến trình này: chú thích "Việc gần nhất: {nhãn} — xong" (mã thoát 0) hoặc "Việc gần nhất: {nhãn} — dừng / có lỗi".
- Riêng việc có nhãn `Đọc bản đồ` vừa xong mà người dùng KHÔNG ở trang Bản đồ (`_bao_doc_xong`, `app.py:226–239`): toast một lần "Đọc bản đồ xong — {câu tóm tắt}" (biểu tượng `check_circle` khi tốt, `error` khi có lỗi) + khối nhắc ở thanh bên "Đọc bản đồ xong: {câu tóm tắt}" (xanh hoặc vàng) + liên kết **Xem kết quả ở trang Bản đồ**. Câu tóm tắt = `ban_do.tom_tat_ket_qua(ban_do.ket_qua_doc(runner.tail(5000)), mã thoát, kho=…)` (`ui/core/ban_do.py:910`, `:966`). Thôi nhắc khi: trang Bản đồ đã hiện kết quả (trang đặt `session_state['doc_xong_da_xem'] = runner.finished_count()` — `ui/views/5_ban_do.py:1128`), hoặc việc xong quá 30 phút. "Đã toast" và "đã xem" là trạng thái THEO TAB.
- Vỏ không có nút Dừng; dừng việc nằm ở từng trang.

### 3.6 Dòng phiên bản (`app.py:616–617`)

Chú thích cuối thanh bên "GTDD · phiên bản {mã commit ngắn} {ngày commit yyyy-mm-dd}" từ `paths.phien_ban_ma()` (`paths:322`): `git log -1 --format=%h %cd --date=short` trong thư mục dự án; không có git thì dòng `Mã nguồn: …` của `PHIEN_BAN.txt`; không có cả hai thì ẩn dòng. Tính một lần mỗi tiến trình.

### 3.7 Điều kiện khóa (tất cả theo `runner.is_running()`)

| Thành phần | Khóa khi đang chạy việc | Điều kiện khác |
|---|---|---|
| Ô Tỉnh / thành phố, ô Phường / xã, nút Thêm, nút Thêm địa bàn | có | — |
| Bánh răng (Mã xã / Danh sách đã làm) | có | khóa khi chưa có địa bàn |
| Ô Thôn / TDP, nút Danh sách | có | — |
| Nút đăng xuất, Giải phóng khóa của máy này, ⬆ Đẩy tiếp lên kho | có | — |
| Nút Lưu / Tạo / Gửi trong bốn hộp thoại | có | thêm điều kiện hợp lệ của từng hộp (mục 4) |
| Đăng nhập Google, Đăng nhập lại, Hủy đăng nhập, Mở địa bàn trên Drive, nút Hủy của hộp | không | — |

Lý do khóa: địa bàn / thôn là đầu vào của việc đang chạy (đơn vị OCR không được đổi giữa lúc OCR). Hiện việc khóa CHỈ nằm ở widget — xem 5.3 và câu hỏi Q6.

### 3.8 Tự làm mới

- Trạng thái việc: 3 giây/lần khi đang chạy (chỉ vẽ lại khối đó; các ô bị khóa ở thanh bên chỉ mở lại ở lượt vẽ đầy đủ kế tiếp — do trang tự vẽ lại khi việc của nó xong, hoặc do người dùng bấm). Bản mới nên mở khóa ngay khi trạng thái việc báo xong.
- Chờ đăng nhập Google: 2 giây/lần.
- Số liệu kho: không hẹn giờ; "cũ thì trả bản cũ + đọc lại ở nền" theo từng lượt vẽ.
- Địa bàn / thôn đổi ở tab khác: KHÔNG tự phát hiện khi tab đứng yên; chỉ phát hiện ở lần tương tác kế tiếp của tab.

---

## 4. Các hộp thoại

Bốn hộp `st.dialog` đều ở `app.py`. Bấm **Hủy** = đóng hộp, không ghi gì. Mọi nút ghi khóa khi đang chạy việc.

### 4.1 Thêm địa bàn (`_hop_them_dia_ban(ds, tren_kho)`, `app.py:427–501`; tiêu đề "Thêm địa bàn", biểu tượng `add_location_alt`)

Ô nhập chung:
- **Tỉnh / thành phố** (key `dia_ban_tinh`, gợi ý mờ "Bắc Ninh");
- **Phường / xã** (key `dia_ban_phuong`, gợi ý mờ "Việt Yên");
- **Mã xã (5 chữ số, bỏ trống nếu chưa biết)** (key `dia_ban_ma_xa`, tối đa 5 ký tự).

Kiểm tra (`_ten_go`, `app.py:358–362`; `KY_TU_TEN = ' .,-()'`): tên về NFC, gộp khoảng trắng; chỉ nhận chữ (có dấu), số và các ký tự ` . , - ( )`. Sai → `st.error` "Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )". Mã xã có gõ mà sai → câu của `config.loi_ma_xa` (`config:523`): "Mã xã "{mã}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)". Đủ điều kiện (`du`) = hai tên hợp lệ, mã xã không lỗi, và `config.chuan_hoa_ten` của cả hai khác rỗng. Mã địa bàn = `chuan_hoa_ten(tỉnh)/chuan_hoa_ten(phường)` (bỏ dấu, chữ thường, ký tự khác → `_`); "đã có" = mã nằm trong danh sách `ds` đang hiện ở thanh bên.

**Nhánh chế độ máy** (`app.py:489–501`):
- Chú thích khi đủ điều kiện: đã có → "Đã có `data/{mã}/` — chuyển sang địa bàn này; tên vừa gõ sẽ hiện ở ô Địa bàn."; chưa có → "Thư mục sẽ tạo: `data/{mã}/dau_vao/` — nơi đặt Excel TDP, PDF quét, bản đồ .dgn." (bản chỉ Rà soát: "Thư mục sẽ tạo: `data/{mã}/` — chép thư mục phiên Bước 4 vào `data/{mã}/dot/`.").
- Nút chính (key `dia_ban_tao`): **Chuyển sang** khi đã có, **Tạo địa bàn** khi chưa; khóa khi chưa đủ điều kiện. Nút **Hủy** (key `dia_ban_huy`).
- Khi bấm: `config.tao_dia_ban(tinh, phuong, root=config.DATA_ROOT, ma_xa=…)` (`config:915` — tạo `dau_vao/{excel,ho_so_quet,ban_do,bieu_mau_da_ky}`, `README.md`, ghi `dia_ban.json` nếu có mã, nhớ tên có dấu vào `cau_hinh.json["ten_dia_ban"]` kể cả khi địa bàn đã có) → đánh dấu "tab này tự đổi" → `config.dat_dia_ban(mã, root=DATA_ROOT, root_mau=MAU_ROOT, luu=True)` → đóng hộp. Ô Thôn / TDP về `(cả xã)` (địa bàn mới chưa lưu thôn).
- Lưu ý: không có `try` quanh `tao_dia_ban` — lỗi ghi đĩa sẽ thành lỗi chưa bắt. "Chuyển sang" kèm mã xã sẽ GHI ĐÈ mã xã đang có của địa bàn đó.

**Nhánh chế độ kho** (`app.py:444–488`; không có nút Hủy, đóng bằng dấu ✕ của hộp):
- Đã có trong danh sách → `st.info` "Địa bàn này đã có trong ô Địa bàn — chọn ở đó." (không nút).
- **Máy quản trị** (`kho_ui.la_quan_tri()`): chú thích "Máy quản trị: tạo ngay trên kho bằng tài khoản kho, rồi cấp cho các Gmail dưới đây quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`."; ô **Chia sẻ cho Gmail** (key `dia_ban_chia_se`, điền sẵn Gmail đang đăng nhập; tooltip "Nhiều Gmail cách nhau dấu phẩy. App Google đang ở chế độ thử: Gmail mới phải có trong Test users (Google Auth Platform → Audience) mới đăng nhập được."); đủ điều kiện thì chú thích "Sẽ tạo `{mã}` — tên trên Drive "{Tỉnh}/{Phường}"."; nút chính **Tạo trên kho** (key `dia_ban_tao`). Khi bấm: `kho_ui.tao_dia_ban('{Tỉnh}/{Phường}', [các Gmail tách theo khoảng trắng , ;])` (`kho_ui:350`); lỗi (`KhoLoi`, `ValueError` — ví dụ "Gmail không hợp lệ: …") → `st.error`; xong → chuyển sang địa bàn mới (`dat_dia_ban(luu=True)`), có mã xã thì `config.luu_ma_xa` (file TRÊN MÁY), đóng hộp.
- **Máy thành viên**: chú thích "Chế độ kho: địa bàn mới do quản trị tạo trên kho rồi chia sẻ cho Gmail của bạn, app không tự tạo — bấm gửi yêu cầu, quản trị thấy ở trang Quản trị kho."; đã có yêu cầu cùng mã đang chờ (`kho_ui.yeu_cau_dia_ban_cua_toi()`) → `st.info` "Đã gửi yêu cầu tạo "{tên}" lúc {giờ máy} — đang chờ quản trị. Làm xong thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút." và nút khóa; chưa có → chú thích "Sẽ gửi quản trị yêu cầu tạo "{Tỉnh}/{Phường}" và chia sẻ cho Gmail {email}."; nút chính **Gửi yêu cầu cho quản trị** (key `dia_ban_gui`). Khi bấm: `kho_ui.gui_yeu_cau_dia_ban('{Tỉnh}/{Phường}')` (`kho_ui:367`); lỗi → `st.error` "Không gửi được yêu cầu ({lỗi}) — nhắn quản trị tên địa bàn "{Tỉnh}/{Phường}" và Gmail {email}."; xong → `st.success` "Đã gửi quản trị yêu cầu tạo "{Tỉnh}/{Phường}" cho Gmail {email}. Quản trị tạo và chia sẻ xong thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút." (hộp vẫn mở). Không tạo gì trên máy. Ô Mã xã không dùng ở nhánh này.
- Bản đóng gói (`BAN_PHAT_HANH`) luôn đi nhánh thành viên (`la_quan_tri()` trả `False`).

### 4.2 Danh sách thôn / TDP (`_hop_sua_thon`, `app.py:256–315`; biểu tượng `edit`)

- Chú thích đầu hộp (nguyên văn): "Mỗi thôn là một đơn vị OCR: hồ sơ quét để ở `dau_vao/ho_so_quet/<thôn>/`, mỗi thôn một phiên OCR. Thêm ở dòng cuối bảng, bấm đúp để đổi tên, tích ô đầu dòng rồi bấm thùng rác để bỏ. Cột Tờ bản đồ: bấm ô rồi chọn các tờ BĐĐC của thôn trong danh sách tờ đã đọc ở trang Bản đồ (tờ chưa có: gõ số rồi Enter, dãy ghi `234-236`) — trang Tiến độ thống kê còn quy chủ / thu hồ sơ theo thôn và tờ."
- Bảng sửa được, thêm / xóa dòng (key `thon_bang`), ba cột:
  - **Thôn / TDP** — chữ, bắt buộc;
  - **Tờ bản đồ** — chọn nhiều; lựa chọn = mọi tờ đã đọc của mọi bộ bản đồ của địa bàn (`paths.list_to_dia_ban()`, `paths:257`) hợp với các tờ đã khai, xếp theo số; cho gõ giá trị mới (phần tử `234-236` là dãy); tooltip "Các tờ bản đồ của thôn — chọn trong danh sách tờ đã đọc; tờ chưa có thì gõ số rồi Enter (dãy liền ghi 234-236).";
  - **Hồ sơ** — số, chỉ đọc, = số thư mục con trong `dau_vao/ho_so_quet/<thôn>/` (`paths.so_ho_so_thon`, `paths:137`), dòng mới = 0; tooltip "Số hồ sơ đã có trong thư mục của thôn".
- Dưới bảng (chỉ khi có gợi ý): dải nút chọn nhiều **Gợi ý — bấm để thêm** (key `thon_goi_y`) từ `paths.goi_y_thon()` (`paths:145`: thư mục con của `ho_so_quet/` đã chứa thư mục hồ sơ + TDP của các phiên Bước 1; bỏ tên đã có, tên trùng thư mục xã, thư mục bắt đầu `_`, tên không hợp lệ). Tên chọn được nối vào danh sách khi Lưu.
- Kiểm tra mỗi lần bảng đổi:
  - tên chuẩn hóa `config.ten_don_vi` (NFC, gộp khoảng trắng); tên không đặt được tên thư mục → `st.error` `"{tên}": {câu của config.loi_don_vi}` (`config:378`);
  - cột tờ sai → `st.error` `"{tên}" — Tờ bản đồ: {lỗi của config.doc_day_to}` (ví dụ `"a-b" không phải số tờ (ghi 232, 234-236)`, `dãy "240-232" không hợp lệ`);
  - trùng tên theo `config.chuan_tdp` → `st.warning` "Trùng tên (chỉ giữ một): {các tên}" (KHÔNG khóa Lưu);
  - thôn cũ đã có hồ sơ bị bỏ / đổi tên → `st.warning` "Bỏ / đổi tên "{thôn}": {N} hồ sơ trong `dau_vao/ho_so_quet/{thôn}/` và phiên OCR của thôn vẫn giữ nguyên, chỉ không còn trong ô Thôn / TDP." (KHÔNG khóa Lưu).
- Nút **Lưu** (key `thon_luu`, khóa khi có lỗi đỏ) → `config.luu_thon(<danh sách tên>, to_ban_do={tên: [tờ]})` (`config:488`): bỏ trùng, ghi `thon.json` (`{"thon": […], "to_ban_do": {…}}`) qua file tạm + `os.replace`, tạo sẵn `dau_vao/ho_so_quet/<thôn>/`. Xóa hết dòng = ghi danh sách rỗng → ô Thôn / TDP lùi về TDP của các phiên Bước 1. Bỏ thôn KHÔNG xóa thư mục hay phiên. Nút **Hủy** (key `thon_huy`).
- Chế độ kho: vẫn đọc / ghi `thon.json` TRÊN MÁY.

### 4.3 Mã xã (`_hop_ma_xa`, `app.py:365–389`; biểu tượng `edit`)

- Chú thích: "Mã đơn vị hành chính cấp xã sau sáp nhập, đúng 5 chữ số (Cẩm Lý `07519`). Máy điền vào cột B *Mã ĐVHC cấp xã* của báo cáo BIEU 01 và dùng đặt mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cho đơn đăng ký chưa có GCN."
- Ô **Mã xã** (key `ma_xa_o`, tối đa 5 ký tự), điền sẵn mã đang có (`config.doc_ma_xa()`, `config:541` — `dia_ban.json["ma_xa"]`, dự phòng bảng `config.DIA_CHI_2_CAP`).
- Có gõ mà sai → `st.error` câu của `config.loi_ma_xa`. Nút **Lưu** (key `ma_xa_luu`) khóa khi ô trống hoặc sai → `config.luu_ma_xa(mã)` (`config:553`, giữ các khóa khác của `dia_ban.json`); lỗi (`ValueError`, `OSError`) → `st.error(thong_bao.cau_loi(e))`. Nút **Hủy** (key `ma_xa_huy`).
- Không có cách xóa mã (ô trống thì Lưu khóa). Chế độ kho: ghi file trên máy.
- Nghi vấn (chưa chạy thử): mở hộp → Hủy → mở lại, ô có thể trống vì giá trị chỉ được gán lại khi (địa bàn, mã) đổi (`app.py:373–375`). Bản mới: luôn điền mã đang có khi mở.

### 4.4 Danh sách đã làm (`_hop_da_lam`, `app.py:392–424`; biểu tượng `edit`)

- Chú thích: "Báo cáo BIEU 01 của những hồ sơ GCN **đã thu, đã nhập trước đây** (Biểu 1), đặt trong `dau_vao/excel/` của địa bàn. Hồ sơ có mã trong file này: Bước 4 không OCR, Bước 5 không xuất và không đánh dấu sổ, trang Rà soát báo. Chọn *— không —* để bỏ."
- Ô chọn **File đã làm (trong dau_vao/excel/)** (key `da_lam_file`): `— không —` + tên các file `*.xls*` trong `config.INPUT_EXCEL` TRÊN MÁY (kể cả chế độ kho), xếp theo tên; mặc định file đang khai (`da_lam.doc_khai_bao()`, `da_lam:239`).
- Ô **Sheet** (key `da_lam_sheet`), mặc định sheet đang khai hoặc `BIEU 01` (`da_lam.SHEET_MAC_DINH`).
- Chọn file là đọc thử ngay: `da_lam.doc_file(<thư mục>/<file>, <sheet>)` (`da_lam:183`; lần đầu có thể ~10 giây vì qua LibreOffice, sau đó có đệm) → chú thích "Đọc được {N} mã GCN và {M} thửa (tờ/thửa bản đồ địa chính) trong {K} dòng." hoặc `st.error` (`DaLamLoi`: không thấy file, không có sheet, thiếu cột).
- Nút **Lưu** (key `da_lam_luu`): khóa khi file đã chọn mà không đọc được → `da_lam.luu_khai_bao(None nếu "— không —" | tên file, sheet)` (`da_lam:257`, ghi `dia_ban.json["da_lam"] = {"file", "sheet"}`, hoặc bỏ khóa); `OSError` → `st.error`. Nút **Hủy** (key `da_lam_huy`).
- Hộp này CHƯA có test giao diện (chỉ test hàm thuần ở `tests/test_da_lam.py`).

### 4.5 Khác

Vỏ không còn hộp thoại nào khác. Phần tử bật / gập còn lại: popover bánh răng (3.3), mục gập **Chi tiết** (lỗi đăng nhập) và "Khóa máy này đang giữ (N)" (3.2).

---

## 5. Trạng thái toàn cục

### 5.1 Cái gì sống ở đâu

**A. Biến của CẢ TIẾN TRÌNH giao diện** (mọi tab, mọi trình duyệt nối vào cùng máy chủ dùng chung):

| Thứ | Ở đâu | Đổi bằng |
|---|---|---|
| Địa bàn đang làm `config.DIA_BAN` và ~22 hằng đường dẫn đi theo (`INPUT_EXCEL`, `DOT_DIR`, `THEO_DOI_PATH`, `THON_PATH`, `DIA_BAN_PATH`…), `DATA_ROOT`, `MAU_ROOT` | biến module của `config` | `config.dat_dia_ban` (`config:850`) — `globals().update(…)`, không khóa, không nguyên tử |
| Bộ chạy việc (một việc một lúc; nhãn, argv, giờ bắt đầu / kết thúc, mã thoát, 5.000 dòng log cuối, số việc đã xong) | `core.runner._RUNNER` | `runner.start` / `stop` |
| Bộ ghi sổ nền của trang Rà soát | `core.so_nen` | trang Rà soát |
| Nhớ đệm kho `_nho`, kết nối `_kn`, tiến trình đăng nhập `_dang_nhap`, mốc việc `_viec`, câu lỗi gần nhất `_loi` | biến module của `kho_ui` (`kho_ui:57–66`) | mục 6 |
| `paths._PHIEN_BAN`, `da_lam._CACHE`, `kho._EMAIL_THEO_TOKEN`, mtime của `nap_lai` | biến module | — |
| Cờ `BAN_PHAT_HANH`, `CHI_RA_SOAT`, `CHI_DOI_TEN` | hằng của `config`, tính lúc import | không đổi lúc chạy |

**B. File dùng chung (cả tiến trình khác cũng đọc)**:

| File | Khóa | Ai đọc ngoài giao diện |
|---|---|---|
| `data/cau_hinh.json` | `dia_ban`; `tdp` = {địa bàn: thôn}; `ten_dia_ban` = {địa bàn: [tỉnh, phường]}; `kho` (`local` hoặc `drive`, giao diện không ghi) | script dòng lệnh (`config.chon_dia_ban`), máy chủ tiếp nhận cổng 8510 đọc lại `dia_ban` MỖI yêu cầu (`scripts/may_chu/ung_dung.py:46–47`), `kho.che_do()` |
| `data/<tinh>/<xa>/thon.json` | `thon`, `to_ban_do` | Bước 4/5, trang Tiến độ, máy chủ tiếp nhận |
| `data/<tinh>/<xa>/dia_ban.json` | `ma_xa`, `da_lam` | Bước 4/5, báo cáo |

Thôn / TDP đang chọn KHÔNG có biến trong bộ nhớ: mỗi lần cần là đọc `cau_hinh.json` (`config.chon_tdp`, `config:182`). Ghi `cau_hinh.json` luôn dưới khóa luồng `config._KHOA_CAU_HINH` + file tạm + `os.replace` (`config:194–215`).

Tiến trình con (script bước) nhận địa bàn qua biến môi trường `GTDD_DIA_BAN` lúc khởi động (`commands.moi_truong_chay`, `ui/core/commands.py:293`) nên không bị ảnh hưởng khi giao diện đổi địa bàn sau đó; thôn đi qua tham số dòng lệnh.

**C. Theo tab (`st.session_state`, mất khi F5)**:

- giá trị ô: `tinh_chon`, `dia_ban_chon`, `tdp_chon`, các ô của hộp thoại (`dia_ban_tinh`, `dia_ban_phuong`, `dia_ban_ma_xa`, `dia_ban_chia_se`, `ma_xa_o`, `da_lam_file`, `da_lam_sheet`, `thon_bang`, `thon_goi_y`);
- dấu "tab này đang vẽ cho ngữ cảnh nào": `dia_ban_chon_cua` (địa bàn lượt trước của tab), `tdp_chon_cua`, `tdp_ve_cuoi` (thôn lượt trước của tab);
- cờ một lượt: `dia_ban_tu_doi`, `tdp_tu_doi` (tab này tự đổi), `dia_ban_bao_doi`, `tdp_bao_doi` (câu cảnh báo chờ hiện), `dia_ban_doi_luot_nay` (cho trang);
- `doc_xong_da_xem`, `doc_xong_toast` (nhắc Đọc bản đồ xong), `kho_dang_nhap_kq` (kết quả đăng nhập lỗi).

### 5.2 Cơ chế phát hiện "đổi ở tab khác" và việc bỏ cú bấm

**Địa bàn** (`_dia_ban_doi_o_tab_khac`, `app.py:582–593`, gọi ở `app.py:598` — trước thanh bên và trước thân trang):
1. Tab tự đổi thì đặt `session_state['dia_ban_tu_doi'] = <mới>` NGAY TRƯỚC `config.dat_dia_ban` (`app.py:463`, `:497`, `:563`).
2. Đầu mỗi lượt: lấy `cua = dia_ban_chon_cua` (địa bàn tab đã vẽ lượt trước), lấy-và-xóa `tu_doi`. Nếu `cua` chưa có (lượt đầu của tab), hoặc `cua == config.DIA_BAN`, hoặc `tu_doi == config.DIA_BAN` → không làm gì.
3. Ngược lại (tab khác vừa đổi): đặt các ô theo địa bàn mới, nhớ cặp (cũ, mới) vào `dia_ban_bao_doi`, rồi `st.rerun()`. Lượt đang chạy bị hủy TRƯỚC khi thân trang kịp xử lý cú bấm → thao tác vừa bấm (vẽ cho địa bàn cũ) không được thực hiện trên địa bàn mới. Lượt kế hiện cảnh báo (mục 2 bước 12).
4. Ngoại lệ phải tự canh: callback của widget chạy TRƯỚC `app.py`. Vì vậy vỏ đặt `dia_ban_doi_luot_nay` (khác `None` đúng một lượt) và trang có việc chờ do callback đặt phải tự kiểm — mẫu duy nhất hiện có: khung tải .dgn của trang Bản đồ (`ui/views/5_ban_do.py:826–835`: thấy cờ này hoặc `dia_ban_chon_cua` khác `config.DIA_BAN` thì không ghi, không đọc, bỏ file, báo "Địa bàn vừa được đổi ở tab khác — … chọn lại file").

Lỗi gốc cơ chế này sinh ra để chặn (rà soát T5-101, 29/10/2026): tab cũ bấm "Xóa hẳn bộ" bản đồ, lượt chạy lại đọc địa bàn mới của tab kia và xóa bộ cùng mã của ĐỊA BÀN KHÁC.

**Thôn / TDP** (trong `_chon_tdp`, `app.py:328–336`): cùng ý — nếu tab đã vẽ cho đúng địa bàn này (`tdp_chon_cua == config.DIA_BAN`), đã có `tdp_ve_cuoi`, thôn trong `cau_hinh.json` khác `tdp_ve_cuoi` (so bằng `chuan_tdp`) và không do tab này vừa đổi (`tdp_tu_doi`) → đặt ô theo thôn mới, nhớ cảnh báo, `st.rerun()`; KHÔNG ghi ngược thôn cũ vào cấu hình (trước 30/10/2026 hai tab giành nhau). Bản chỉ Rà soát không có ô thôn nên không kiểm thôn.

So sánh theo GIÁ TRỊ (không theo số lần đổi): tab khác đổi A → B → A trước khi tab này bấm thì không tính là đổi.

### 5.3 Giới hạn của cơ chế hiện nay (nên biết khi chuyển)

- Kiểm ở đầu lượt, hành động ở cuối lượt: giữa hai thời điểm tab khác vẫn có thể đổi địa bàn (khe hẹp, chưa từng báo lỗi).
- `dat_dia_ban` cập nhật hơn 20 biến module không nguyên tử; luồng khác đọc đúng lúc đó có thể thấy lẫn hai địa bàn.
- Việc "khóa khi đang chạy" chỉ là thuộc tính `disabled` tính lúc vẽ; tab vẽ trước khi việc bắt đầu vẫn gửi được lựa chọn mới. Theo đọc code (chưa chạy thử) không có chốt nào ở tầng hàm chặn đổi địa bàn / thôn khi `runner.is_running()`.
- `kho_ui._loi` (câu lỗi kho gần nhất) là một biến cho cả tiến trình: hai lượt vẽ song song có thể lấy nhầm câu lỗi của nhau.
- Tab đứng yên không biết ngữ cảnh đã đổi cho tới lần bấm kế.

### 5.4 Đề xuất giữ chốt an toàn khi giao diện là ứng dụng một trang gọi API

1. **Giữ địa bàn là biến tiến trình + `cau_hinh.json` như hiện nay.** Lõi (`scripts/`, phần thuần Python của `ui/core`, máy chủ tiếp nhận 8510, script con) đều dựa vào đó; làm địa bàn riêng từng tab là sửa lõi, ngoài phạm vi.
2. **Trình duyệt giữ "ngữ cảnh đang hiển thị"** (kho trạng thái Pinia/`useState`): `{dia_ban, tdp}` lấy từ `GET /api/ngu-canh` lúc tải trang và sau mỗi lần chính nó đổi.
3. **Mọi yêu cầu theo địa bàn gửi kèm ngữ cảnh đó** — bắt buộc với POST / PUT / PATCH / DELETE và lệnh chạy việc, nên có cả với GET: hai header `X-GTDD-Dia-Ban: <tinh/phuong>` (luôn ASCII) và `X-GTDD-TDP: <tên thôn mã hóa phần trăm UTF-8, rỗng = cả xã>`. Dùng header (không để trong thân) để máy chủ từ chối được TRƯỚC khi nhận thân yêu cầu tải file lớn.
4. **Máy chủ có một phụ thuộc chung "cần ngữ cảnh"** cho mọi route theo địa bàn: so `X-GTDD-Dia-Ban` với `config.DIA_BAN` (so chuỗi) và `X-GTDD-TDP` với `config.chon_tdp(config.DIA_BAN)` bằng `config.chuan_tdp` (bản chỉ Rà soát: bỏ qua thôn). Lệch → HTTP 409, thân `{"loi": "<đúng câu cảnh báo ở mục 2 bước 12>", "ma": "ngu_canh_doi", "loai": "dia_ban" hoặc "tdp", "ngu_canh": {…ngữ cảnh mới…}}`. Thiếu header ở route ghi → 400. Câu chữ dựng ở máy chủ (một nơi, có test).
5. **Kiểm và làm trong cùng một vùng găng**: một khóa "ngữ cảnh" ở tầng API — đổi địa bàn / thôn / tạo địa bàn giữ khóa ghi; handler ghi giữ khóa đọc từ lúc so header tới lúc xong (thao tác dài như đẩy file lên Drive thì chụp `config.can_dia_ban()` vào biến cục bộ ngay sau khi so rồi nhả khóa; lệnh chạy việc truyền `GTDD_DIA_BAN` tường minh như hiện nay). Việc này đóng luôn khe "kiểm đầu lượt, làm cuối lượt".
6. **Chặn ở máy chủ khi đang chạy việc**: đổi địa bàn / thôn, lưu thôn / mã xã / đã làm, tạo địa bàn, đăng xuất → 409 `{"loi": "Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong."}` (câu của `runner.start`, `ui/core/runner.py:70`) — không chỉ khóa nút.
7. **Tab tự đổi**: phản hồi của lệnh đổi trả ngữ cảnh mới, tab cập nhật kho trạng thái → các yêu cầu sau mang header mới, không có cảnh báo (đúng như `dia_ban_tu_doi`).
8. **Trình duyệt xử lý 409 `ngu_canh_doi` ở MỘT chỗ** (bộ bọc `$fetch`): cập nhật ngữ cảnh; hủy việc đang chờ của trang (form đang mở, file đang tải, hàng đợi lưu — tương đương `dia_ban_doi_luot_nay`); hiện dải cảnh báo vàng ở đầu vùng trang với nguyên văn `loi`; nạp lại dữ liệu trang; KHÔNG tự gửi lại yêu cầu vừa bị từ chối.
9. **(Tùy chọn, hỏi người quyết — Q2) báo sớm cho tab đứng yên**: gọi `GET /api/ngu-canh` khi cửa sổ lấy lại tiêu điểm và kèm trong nhịp hỏi trạng thái việc; hoặc `BroadcastChannel` giữa các tab. Chỉ là tiện ích hiển thị — chốt an toàn vẫn là bước 4.
10. **Trạng thái theo tab còn lại** chuyển thành trạng thái phía trình duyệt: "đã xem / đã toast Đọc bản đồ xong" (so với `so_viec_xong` máy chủ trả), kết quả đăng nhập lỗi (mục 6.2).
11. **Test API tương đương `TestC5bHaiTab`**: hai máy khách, B giữ header cũ; A đổi địa bàn; lệnh xóa / tải file của B nhận 409 và dữ liệu địa bàn mới còn nguyên; A không nhận cảnh báo.

---

## 6. Chế độ kho trên giao diện (`ui/core/kho_ui.py`)

### 6.1 Xác định chế độ

`kho_ui.tren_kho()` (`kho_ui:70`) = `kho.che_do() == 'drive'`. `kho.che_do()` (`scripts/kho/__init__.py:54–64`): bản chỉ Rà soát / chỉ Đổi tên → luôn `local`; còn lại biến môi trường `KHO_BACKEND` > `data/cau_hinh.json["kho"]` > mặc định (`drive` nếu `BAN_PHAT_HANH`, không thì `local`); giá trị lạ → `ValueError`. Đọc lại mỗi lần gọi (vỏ gọi mỗi lượt vẽ). Giao diện không tự đổi chế độ.

### 6.2 Đăng nhập / đăng xuất Gmail

- Mỗi người đăng nhập Gmail của mình trên từng máy; token mã hóa DPAPI ở `.secrets/google_token_nguoi.dpapi` (`config.KHO_TOKEN_FILES`, theo `PROJECT_ROOT`), không bao giờ đi qua biến môi trường / tham số / log (`scripts/kho/xac_thuc.py`).
- Bấm **Đăng nhập Google** / **Đăng nhập lại** → `_bat_dau_dang_nhap` (`kho_ui:931`): nếu chưa có tiến trình đang chờ thì mở `python -X utf8 scripts/kho_dang_nhap.py` làm tiến trình con (`_mo_dang_nhap`, `kho_ui:924`); script mở trang Google trong trình duyệt CỦA MÁY CHẠY GIAO DIỆN và chờ người dùng xong (không có hạn chờ).
- Tiến trình chờ giữ ở mức máy chủ (`_dang_nhap['p']`): F5 hay tab khác vẫn thấy "Đang chờ…" và Hủy được, không mở tiến trình thứ hai (rà soát T5-105 / T5-204).
- Kết quả: script in các dòng `✓ / ⚠ / ✗`; lỗi luôn là một dòng `✗ <câu tiếng Việt>` (kể cả bấm Hủy trên trang Google, thiếu quyền, mất mạng — `scripts/kho_dang_nhap.py:84–94`, `:116–121`). Câu lỗi chỉ hiện ở tab đọc được kết quả, F5 là hết (rà soát RV-7).
- Script từ chối lưu token khi Gmail vừa đăng nhập chính là tài khoản kho ("mỗi người đăng nhập bằng Gmail của mình…").
- Đăng xuất: `xac_thuc.dang_xuat('nguoi')` (xóa file token, không báo Google) + `lam_moi()`.
- "Mốc đăng nhập" = mtime file token (`moc_dang_nhap`, `kho_ui:246`): `ket_noi()` và kết nối riêng của các trang đều khóa theo mốc này → đổi Gmail / đăng nhập lại là mọi nơi dùng kết nối mới ngay (rà soát T7-101).

### 6.3 Tải lên, tải về, chạy bước, "đồng bộ"

- Giao diện KHÔNG đồng bộ thư mục. Chạy một bước ở chế độ kho là chạy qua bộ chạy `scripts/chay_tren_kho.py` (kéo đầu vào về vùng tạm → chạy script → đẩy kết quả lên → kiểm → dọn); vỏ chỉ có nút **⬆ Đẩy tiếp lên kho** cho lần chạy còn dở.
- Tải lên từ trình duyệt (file nằm trong RAM máy chủ, ghi qua file tạm rồi lên Drive): `tai_len_excel`, `tai_len_ho_so`, `tai_len_dgn`. Quy tắc chung: tên file về NFC; không đè file cùng tên (riêng `.dgn` cùng tên thì thay); tên chỉ khác hoa / thường với file đã có → từ chối; kho đã dùng ≥ 95 % → không tải file nào (`KhoLoi` với câu "… chưa tải file nào lên — quản trị dọn xong thì tải lại").
- Tải về: `tai_ve(lg)` trả (tên file, hàm đọc) — đọc thẳng vào RAM khi bấm; thư mục thì nén zip trong RAM; kết quả Bước 1 tải về tên "<phường/xã> phân loại đất.xlsx".
- `.streamlit/config.toml` cho tải lên tới 1.024 MB một lần (ZIP cả bộ hồ sơ).

### 6.4 Dung lượng

`scripts/kho/dung_luong.py`: ngưỡng cảnh báo 80 %, chặn 95 %; bản ghi dung lượng kho do máy quản trị ghi vào `_he_thong/dung_luong.json`, cũ quá 1 giờ coi là việc nền dừng; bản ghi không đọc được → `BanGhiHong` (một `KhoLoi`) → thanh bên chỉ cảnh báo, không vỡ.

### 6.5 Lỗi kho

- Hàm danh sách bọc `_an_toan` (`kho_ui:231`): gặp `KhoLoi` thì trả giá trị rỗng và ghi câu lỗi vào `_loi['cau']`; trang gọi `xoa_loi()` đầu lượt và `loi_gan_nhat()` sau khi đọc để hiện MỘT câu.
- Mọi câu lỗi đi qua `thong_bao.cau_loi` (mục 7.2): không lộ lệnh dòng lệnh, tên lớp lỗi, chữ Anh của thư viện.
- Lỗi ở luồng nền đọc lại số liệu thanh bên → bỏ bản cũ để lượt sau đọc ngay và báo lỗi thật (không giấu).

### 6.6 `la_quan_tri()` (`kho_ui:330`)

`False` nếu `config.BAN_PHAT_HANH`; ngược lại `True` khi Gmail đang đăng nhập chính là tài khoản kho, hoặc máy có token kho (`xac_thuc.co_token('kho')`). Quyết định: nhánh quản trị của hộp Thêm địa bàn, trang Quản trị kho. Hàm gọi `ket_noi()` nên có thể ném `KhoLoi` khi chưa đăng nhập.

### 6.7 Nhớ đệm (cả tiến trình, an toàn luồng bằng `_khoa`)

- `_nho`: khóa là tuple `(loại, …)`, giá trị (hạn, phiên bản, kết quả, kiểu nền). Thời hạn: danh sách 60 giây (`NHO_GIAY`), kết quả Bước 1 của phiên 60 giây (`NHO_NGAN_GIAY`), số liệu thanh bên 30 giây (`NHO_THANH_BEN_GIAY`, kiểu nền), liên kết Drive 600 giây (`NHO_LINK_GIAY`), mục nhớ theo phiên bản file 24 giờ.
- Quy ước "ghi gì bỏ nhớ phần đó": `lam_moi(<tiền tố>…)`; `lam_moi()` không đối số chỉ cho đăng nhập / đăng xuất; `doc_lai()` cho nút ↻ Đọc lại kho; `lam_moi_sau_viec(runner)` theo bảng `_VIEC_DOI` (`kho_ui:120–128`), giữ lại các tiền tố `GIU_KHI_VIEC_XONG` (`kho_ui:56`).
- Rào thế hệ (`_the_he`, `_bo_luc`): lần đọc bắt đầu TRƯỚC một lần bỏ nhớ đúng khóa đó không được ghi kết quả vào nhớ.
- Kiểu nền: quá hạn mà còn bản cũ → trả bản cũ ngay, một luồng `kho_ui_nen` đọc lại.
- Trần số lời gọi Drive / Sheets cho từng thao tác có test riêng (`tests/test_hieu_nang_kho_ui.py`).

### 6.8 Bảng từng hàm công khai của `kho_ui`

"Thuần" = không import Streamlit, gọi lại được từ máy chủ API. Lưu ý chung cho mọi hàm "thuần": (a) đọc địa bàn từ biến tiến trình `config.*`; (b) nhiều hàm trả đối tượng không chuyển thẳng thành JSON (`TepKho`, `Path`, `DungLuong`, `Khoa`, `VungTam`, hàm) — tầng API phải tự chuyển; (c) có thể ném `KhoLoi` trừ khi bọc `_an_toan`.

| Hàm (dòng) | Tác dụng | Phân loại |
|---|---|---|
| `tren_kho()` (70) | Chế độ kho Drive đang bật hay không | thuần |
| `lam_moi(*tien_to)` (100) | Bỏ nhớ đệm: tất cả, hoặc theo tiền tố khóa | thuần |
| `het_han(*tien_to)` (107) | Đánh dấu hết hạn nhưng giữ giá trị (cho mục kiểu nền) | thuần |
| `doc_lai()` (112) | ↻ Đọc lại kho: bỏ mọi danh sách, số liệu thanh bên chỉ hết hạn | thuần |
| `lam_moi_sau_viec(runner)` (131) | Việc vừa xong → bỏ phần nhớ việc đó đổi; một lần cho cả tiến trình; trả `True` nếu vừa bỏ | thuần (cần đối tượng runner) |
| `cho_nen(giay)` (154) | Chờ luồng nền đọc lại xong (cho test) | thuần |
| `loi_gan_nhat()` (162) / `xoa_loi()` (167) | Đọc / xóa câu lỗi kho gần nhất | thuần — nhưng là biến chung cả tiến trình (5.3) |
| `nho(khoa, ham, giay)` (226) | Nhớ kết quả một lời đọc kho cho trang | thuần |
| `moc_dang_nhap()` (246) | Mốc đăng nhập = mtime file token | thuần |
| `ket_noi()` (254) | (Kho, Bảng) bằng Gmail đang đăng nhập, dùng lại theo mốc đăng nhập | thuần |
| `logic(p)` (268) | Đường dẫn trong cây `data/` → đường dẫn logic trên kho | thuần |
| `la_thu_muc(p)` (279) | Đoán thư mục / file theo đuôi tên | thuần |
| `link(lg)` (299) | URL mở trên Drive của một đường dẫn logic (nhớ 10 phút) | thuần |
| `ds_dia_ban()` (320) | [(địa bàn, sửa được, ID thư mục)] Gmail này được chia sẻ | thuần, bọc `_an_toan` |
| `la_quan_tri()` (330) | Máy này làm được việc quản trị kho | thuần |
| `ket_noi_quan_tri()` (340) | Kho bằng tài khoản kho (máy quản trị) | thuần |
| `tao_dia_ban(ten, emails)` (350) | (Quản trị) tạo địa bàn trên kho + cấp quyền trọn gói cho từng Gmail → mã địa bàn | thuần |
| `gui_yeu_cau_dia_ban(ten)` (367) | (Thành viên) gửi yêu cầu tạo địa bàn; đã có yêu cầu chờ thì không gửi thêm | thuần |
| `yeu_cau_dia_ban_cua_toi()` (384) | Yêu cầu địa bàn của mình còn chờ | thuần, bọc `_an_toan` |
| `yeu_cau_dia_ban_cho_quan_tri()` (393) | (Quản trị) mọi yêu cầu địa bàn đang chờ kèm người gửi đã xác thực | thuần |
| `lam_yeu_cau_dia_ban(t, d, nguoi_gui)` (402) | (Quản trị) làm một yêu cầu: tạo + chia sẻ + kết thúc | thuần |
| `tu_choi_yeu_cau_dia_ban(t, d, ly_do)` (416) | (Quản trị) từ chối một yêu cầu | thuần |
| `ds_excel()` (424) | Excel trong `dau_vao/excel/` trên kho (đường dẫn ảo) | thuần, `_an_toan` |
| `ds_phien()` (484) | Danh sách phiên + trạng thái (như `paths.list_dot`) | thuần, `_an_toan` |
| `ds_ra_soat(ma)` (498) | Bảng rà soát của phiên, mới sửa trước | thuần, `_an_toan` |
| `co_ket_qua_buoc1(ma)` (507) / `quen_buoc1()` (517) | Phiên đã có kết quả Bước 1 chưa (nhớ 60 giây) / bỏ nhớ để kiểm lại lúc bấm Chạy | thuần |
| `co_so_theo_doi()` (523) | Đã có sổ theo dõi trên kho | thuần, `_an_toan` |
| `trang_thai_phien(ma)` (531) | {bước: xong / dang / chua / None} của phiên trên kho | thuần |
| `ban_do_kho()` (555) | (cấu hình bộ bản đồ, {bộ: {tờ: TepKho}}) | thuần, `_an_toan` |
| `ds_to(ma_bo)` (582), `tep_to(so_to, ma_bo)` (587), `to_cua_bo(ma_bo)` (592) | Tờ đã đọc của một bộ | thuần |
| `dgn_kho(ma_bo)` (598) | File .dgn của bộ trên kho | thuần, `_an_toan` |
| `da_tao_bo(ma_bo)` (607) | Ghi sẵn "bộ mới chưa có .dgn" vào nhớ | thuần |
| `sua_bo_ban_do(ham)` (616) | Đọc bản mới nhất của `bo_ban_do.json`, sửa, ghi kèm kiểm phiên bản (thử lại 3 lần) | thuần (nhận hàm) |
| `doc_json(file_id)` (660), `doc_bang(file_id, kieu)` (672) | Đọc JSON / xlsx của một file trên kho vào RAM | thuần |
| `tep_phan_loai(ma)` (667) | TepKho kết quả Bước 1 của phiên | thuần, `_an_toan` |
| `tai_ve(lg)` (681) | (tên file, hàm đọc bytes) cho nút ⬇ Tải về | thuần (trả hàm) |
| `bo_vung_tam(dong)` (711) | Đổi đường dẫn vùng tạm trong dòng log thành đường dẫn trên kho | thuần |
| `bo_file_tai_len(tep)` (721) | Bỏ file vừa tải khỏi bộ nhớ Streamlit | DÍNH Streamlit (API nội bộ `MemoryUploadedFileManager`) — bỏ hẳn khi chuyển |
| `tai_len_excel(tep)` (790) | [(tên, bytes)] → `dau_vao/excel/` trên kho | thuần (nhận bytes trong RAM) |
| `tai_len_ho_so(don_vi, tep)` (809) | Hồ sơ quét (PDF, thư mục, ZIP) → `ho_so_quet/<đơn vị>/<Mã>/` | thuần (bytes trong RAM) |
| `tinh_trang_don_vi(don_vi)` (856) | Hồ sơ của đơn vị và phần chưa OCR trên kho (nhớ 60 giây) | thuần, `_an_toan` |
| `tai_len_dgn(ma_bo, tep, tien_do)` (865) | .dgn → `dau_vao/ban_do/<bộ>/`, cùng tên thì thay | thuần (hàm báo tiến độ tùy chọn) |
| `tom_tat()` (891) | Số liệu khối Kho: Gmail, dung lượng mình / kho, file chờ, khóa, lần chạy dở | thuần (luồng song song + nhớ kiểu nền) |
| `thanh_dung_luong(st, nhan, dl)` (942) | Vẽ thanh dung lượng | DÍNH Streamlit (nhận module `st`, vẽ widget) — phần chữ tái dùng được |
| `ve_thanh_ben(runner)` (951) | Vẽ cả khối ☁ Kho Drive, trả đã dùng được kho chưa | DÍNH Streamlit (widget, `st.fragment`, `session_state`, `st.rerun`, `st.toast`) — viết lại thành API + thành phần Vue theo mục 3.2 |
| `quan_tri_tom_tat()` (1063), `quan_tri_quyen(dia_ban)` (1088), `them_nguoi` (1095), `thu_quyen` (1104), `don_khoa_het_han()` (1121) | Số liệu / thao tác trang Quản trị kho | thuần (người khác đặc tả trang) |

Hàm riêng đáng biết: `_mo_dang_nhap()` (924, thuần — mở tiến trình đăng nhập), `_bat_dau_dang_nhap()` (931, dính `st.session_state`), `_nho_tam` (208), `_an_toan` (231), `_phien_kho` (433), `_chan_kho_day` (782).

---

## 7. `core/paths.py`, `core/thong_bao.py`, `core/tien_trinh.py`

Cả ba KHÔNG import Streamlit. `paths` nạp `config` lúc import (đưa `scripts/` vào `sys.path`); các hàm đọc địa bàn từ biến tiến trình.

### 7.1 `paths` (`ui/core/paths.py`)

| Tên (dòng) | Tác dụng |
|---|---|
| `ROOT` (17), `SCRIPTS` (18), `PYTHON` (24), `config` | Thư mục dự án, `scripts/`, Python chạy script (biến `GTDD_PYTHON` hoặc `sys.executable`), module cấu hình |
| `load_script(name)` (26) | Nạp script có tên bắt đầu bằng số theo tên module |
| `co_dia_ban()` (33) | Đã chọn địa bàn chưa |
| `ten_hien_dia_ban()` (37) | "Tỉnh › Phường" có dấu, không biết tên thì mã thư mục |
| `tren_kho()` (44), `la_thu_muc(p)` (50) | Chế độ kho; đường dẫn (thật / ảo) là thư mục |
| `thu_muc_dot(ma_dot)` (58) | Thư mục / file của một phiên |
| `list_raw_excel()` (62) | Excel đầu vào của địa bàn (máy hoặc kho) |
| `tdp_cua_dot(td)` (70), `tdp_tu_log(log)` (80) | TDP của một phiên từ `phan_loai.json` |
| `list_dot()` (89) | Mọi phiên + trạng thái (Bước 1, OCR, OCR xong, TDP, mốc Bước 1) |
| `list_tdp(ca_chua_gan)` (112) | {TDP: [phiên có Bước 1]} |
| `tdp_hien()` (126) | Thôn / TDP đang chọn (`''` = cả xã) |
| `list_thon()` (131) | Thôn trong `thon.json` |
| `so_ho_so_thon(ten)` (137), `goi_y_thon()` (145) | Cột Hồ sơ và gợi ý của hộp Danh sách thôn |
| `tdp_loc()` (163) | TDP dùng để lọc thửa (chỉ khi có phiên Bước 1 riêng) |
| `list_runs()` (170), `list_batches()` (175), `list_ra_soat(ma_dot)` (180) | Phiên có Bước 1; phiên có Bước 4; bảng rà soát của phiên |
| `don_vi_ocr()` (191), `don_vi_trung_phien(don_vi)` (199) | Đơn vị OCR đang chọn; đơn vị khác trùng mã phiên |
| `tinh_trang_ddk(don_vi)` (210), `tinh_trang_don_vi(don_vi)` (217) | Tình trạng hồ sơ đơn ĐKĐĐ / hồ sơ quét của đơn vị |
| `bo_ban_do()` (226), `list_ban_do(ma_bo)` (245), `list_to_dia_ban()` (257), `sap_xep_to()` (241) | Bộ bản đồ, tờ đã đọc |
| `thu_muc_ho_so(ma, phien)` (263) | Thư mục hồ sơ đã OCR của một mã |
| `mo_thu_muc(p)` (277) | Mở thư mục trong Explorer / Finder CỦA MÁY CHẠY GIAO DIỆN |
| `chon_thu_muc(tieu_de, bat_dau)` (291) | Mở hộp chọn thư mục của hệ điều hành (tkinter ở tiến trình con), chờ tới 15 phút |
| `tracker_path()` (307), `rel(p)` (311) | Đường dẫn sổ theo dõi; đường dẫn tương đối thư mục dự án để hiện |
| `phien_ban_ma()` (322) | "<commit ngắn> <ngày>" của mã đang chạy |

Lưu ý cho API: `mo_thu_muc` và `chon_thu_muc` tác động lên màn hình máy chủ — chỉ đúng khi trình duyệt và máy chủ là cùng một máy (hiện chỉ nghe 127.0.0.1); `chon_thu_muc` giữ một luồng xử lý tới 15 phút.

### 7.2 `thong_bao` (`ui/core/thong_bao.py`)

| Tên (dòng) | Tác dụng |
|---|---|
| `LOI_CHUNG` (14) | "lỗi chương trình — chụp màn hình gửi quản trị (chi tiết in ở cửa sổ đen của chay_giao_dien.bat)" |
| `cau_chuoi(s)` (51) | Chuỗi lỗi → câu cho người dùng: bỏ `✗`, lệnh `python -X utf8 scripts/…` (lệnh đăng nhập → "bấm "Đăng nhập lại" ở thanh bên"; có `--kho` → "nhờ quản trị đăng nhập lại tài khoản kho"; lệnh khác → "nhờ quản trị xử lý"), `[Errno …]`, mã HTTP thô, ngoặc chữ Anh kỹ thuật, tên lớp lỗi đầu câu; còn lại không có chữ tiếng Việt → `LOI_CHUNG` |
| `cau_loi(e)` (72) | Ngoại lệ → câu: `KhoLoiHttp` 404 / mã khác, `PermissionError` ("file đang mở ở chương trình khác (Excel?)…"), `FileNotFoundError`, `KeyError`, còn lại qua `cau_chuoi` |
| `dong_log(ln)` (98) | Dòng lỗi trong log → câu hiện dưới khung lỗi; dòng `Traceback` → bỏ |

Chi tiết kỹ thuật in ra stderr (`_ghi`, dòng 27). Quy tắc phải giữ ở tầng API: MỌI câu lỗi trả cho trình duyệt đi qua `cau_loi`; lỗi chưa lường → `LOI_CHUNG` + in traceback ra cửa sổ lệnh (hiện `.streamlit/config.toml` đặt `showErrorDetails = "type"` cho cùng mục đích).

### 7.3 `tien_trinh` (`ui/core/tien_trinh.py`)

| Tên (dòng) | Tác dụng |
|---|---|
| `TEN_BUOC` (33), `SCRIPT_BUOC` (34) | Tên ngắn 6 bước; script → số bước |
| `mo_goi_kho(argv)` (38) | Bỏ lớp bọc `chay_tren_kho.py … --` để lấy argv của script bên trong |
| `trang_thai_dot(ma_dot)` (45) | {bước: xong / dang / chua / None} của một phiên (máy hoặc kho) |
| `bieu_tuong(trang_thai)` (72), `TRANG_THAI_BUOC` (78), `nhan_thanh_buoc(s, trang_thai)` (83) | Ký hiệu, màu + biểu tượng + chữ trạng thái của thanh bước; `nhan_thanh_buoc` trả chuỗi cú pháp markdown RIÊNG của Streamlit (`:green[:material/check_circle:] 1 · Phân loại`) — bản mới nên trả dữ liệu có cấu trúc (màu, biểu tượng, nhãn) |
| `dinh_dang_giay(s)` (89) | "N giây / N phút / N giờ M phút" |
| `gio_may(luc, dang)` (98) | Mốc giờ ISO (UTC của Drive hoặc giờ máy) → giờ máy `dd/mm/yyyy HH:MM` — một hàm cho mọi nơi hiện giờ |
| `doc_tien_do(lines, giay_troi, kho)` (109) | Đọc log → i / n hồ sơ, pha, pha bộ chạy kho, ước còn lại, câu tiến độ |
| `thanh_pha_kho(pha_kho)` (150) | Dải "✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm" |
| `tom_tat_log(lines, so_loi)` (157) | Dòng lỗi cuối, dòng kết quả, mã thoát |
| `tom_tat_ocr_don_vi(lines)` (183), `cau_ket_qua_ocr_don_vi(kq)` (206) | Kết quả Bước 4 theo đơn vị và câu hiện |
| `uoc_thoi_gian_ocr(...)` (225) | Ước giây OCR |

---

## 8. `scripts/config.py`

### 8.1 Gốc dữ liệu và địa bàn

- `PROJECT_ROOT` (`config:16`) = thư mục chứa `scripts/`.
- `DATA_ROOT = Path(os.environ.get('GTDD_DATA_ROOT') or PROJECT_ROOT)` (`config:976–977`) — gốc chứa `data/`; `MAU_ROOT = PROJECT_ROOT` (`config:978`) — gốc chứa `data/templates`. Lúc import, `config` tự nạp mọi hằng đường dẫn: `globals().update(duong_dan(DATA_ROOT, chon_dia_ban(DATA_ROOT), root_mau=MAU_ROOT))` (`config:979`).
- `chon_dia_ban(root)` (`config:125`): biến môi trường `GTDD_DIA_BAN` > `<root>/data/cau_hinh.json["dia_ban"]` > `None`.
- `duong_dan(root, dia_ban, root_mau)` (`config:247`): hàm THUẦN trả dict mọi đường dẫn — không đụng biến module (máy chủ tiếp nhận dùng cách này mỗi yêu cầu).
- `dat_dia_ban(dia_ban, root=None, root_mau=None, luu=False)` (`config:850`): đổi địa bàn của tiến trình lúc chạy; `luu=True` ghi `cau_hinh.json`. CẨN THẬN: `root=None` nghĩa là `PROJECT_ROOT`, không phải `DATA_ROOT` hiện hành — giao diện luôn truyền `root=config.DATA_ROOT, root_mau=config.MAU_ROOT`. Tương tự các hàm mặc định `PROJECT_ROOT` khi không truyền `root`: `liet_ke_dia_ban`, `chon_dia_ban`, `luu_dia_ban`, `tao_dia_ban`. Các hàm mặc định `DATA_ROOT`: `chon_tdp`, `luu_tdp`, `ten_dia_ban`, `luu_ten_dia_ban`.
- `can_dia_ban()` (`config:838`): chưa chọn địa bàn → `SystemExit('✗ Chưa chọn địa bàn: …')`. Rất nhiều hàm gọi ngầm (`doc_thon()`, `thu_muc_dot()`, `luu_ma_xa()`…) — tầng API phải chặn "chưa có địa bàn" trước và bắt `SystemExit`.
- `cau_hinh.json` có `dia_ban` sai dạng → `ValueError` ngay lúc import `config` (`_tach_dia_ban`, `config:105`).
- Tên: `chuan_hoa_ten` (`config:96`), `ten_co_dau` (`config:890`), `TEN_TINH_CHUAN` / `TEN_XA_CHUAN` (`config:876–887`), `nfc` (`config:137`), `chuan_tdp` (`config:158`), `khong_dau` (`config:150`).
- Thôn / mã xã: `doc_thon` (401), `doc_to_thon` (467), `luu_thon` (488), `doc_day_to` (427), `chuoi_day_to` (453), `ten_don_vi` (373), `loi_don_vi` (378), `loi_ma_xa` (523), `doc_ma_xa` (541), `luu_ma_xa` (553), `don_vi_ocr` (570), `phien_ocr_cua` (622).

### 8.2 Biến môi trường

| Biến | Tác dụng |
|---|---|
| `GTDD_DATA_ROOT` | Gốc chứa `data/` (bộ chạy kho đặt = vùng tạm cho script bước) |
| `GTDD_DIA_BAN` | Địa bàn cho script (giao diện đặt cho tiến trình con); thắng `cau_hinh.json` |
| `GTDD_TDP` | Thôn / TDP (thắng `cau_hinh.json`) |
| `KHO_BACKEND` | `local` hoặc `drive` |
| `GTDD_KHO_EMAIL`, `GTDD_KHO_GOC_ID`, `GTDD_KHO_TAM` | Đè Gmail kho, ID thư mục gốc, gốc vùng tạm (mặc định ghi sẵn trong `config:1081–1084`) |
| `GTDD_KHO_VIEC`, `GTDD_KHO_VAI` | Bộ chạy kho đặt cho script bước |
| `GTDD_MAY` | Tên máy (mặc định `COMPUTERNAME`) |
| `GTDD_PYTHON` | Python chạy script con (`paths:24`) |
| `NINE_ROUTER_API_KEY` | Khóa OCR; cũng đọc từ `.secrets/khoa_api.env` (`load_local_secrets`, `config:23`, không ghi đè biến đã có) |

Không được đặt `GTDD_DIA_BAN` / `GTDD_TDP` trong môi trường của CHÍNH tiến trình máy chủ giao diện: `chon_dia_ban` / `chon_tdp` sẽ luôn trả giá trị đó, ô chọn mất tác dụng.

### 8.3 Cờ bản phát hành (tính lúc import, không đổi lúc chạy; test đổi bằng `monkeypatch`)

- `BAN_PHAT_HANH` (`config:1069`) = có file `PHIEN_BAN.txt` ở `PROJECT_ROOT` (do `dong_goi/dong_goi.py` ghi). Hệ quả: không có trang Quản trị kho, `la_quan_tri()` luôn sai, chế độ kho mặc định `drive`, trang Hỏi đáp ẩn câu của quản trị, trang Đổi tên ẩn hai cột.
- `CHI_RA_SOAT` (`config:1073`) = `BAN_PHAT_HANH` và `PHIEN_BAN.txt` chứa dòng "Bản: chỉ Rà soát OCR".
- `CHI_DOI_TEN` (`config:1078`) = `BAN_PHAT_HANH` và chứa dòng "Bản: chỉ Đổi tên theo mã GCN".

### 8.4 Cái gì đổi được lúc chạy

Đổi được: địa bàn (`dat_dia_ban`), thôn (`luu_tdp`), tên có dấu (`luu_ten_dia_ban`), `thon.json`, `dia_ban.json`; chế độ kho được đọc lại mỗi lần gọi `kho.che_do()`. Không đổi: `PROJECT_ROOT`, các cờ bản phát hành, đường dẫn `.secrets/`.

### 8.5 Trỏ `data/` sang thư mục khác (chạy thử trong git worktree không có `data/`)

Có hai cách, đều không sửa lõi:
1. Đặt biến môi trường `GTDD_DATA_ROOT=<thư mục CHỨA data/>` trước khi khởi động máy chủ. Tiến trình con thừa hưởng (runner truyền `os.environ`).
2. Gọi `config.dat_dia_ban(<địa bàn hoặc None>, root=<thư mục>, root_mau=config.PROJECT_ROOT)` lúc khởi động (đúng cách fixture `dia_ban_tam` của `tests/conftest.py:142–151` làm; tạo cây mẫu bằng `config.tao_dia_ban('t', 'p', root=<thư mục>)`). Nên có tham số dòng lệnh `--data-root` cho máy chủ mới.

Lưu ý khi dùng:
- `data/templates/**` (mẫu Word / Excel, bảng tra, trang điện thoại) có trong git nên worktree có sẵn; `MAU_ROOT` vẫn là worktree.
- `.secrets/` (khóa OCR, OAuth client, token Google) theo `PROJECT_ROOT` và bị `.gitignore` → worktree không có: OCR phải truyền khóa qua biến môi trường; chế độ kho không thử được nếu không chép `.secrets/`.
- Trỏ thẳng vào `data/` THẬT thì mọi thao tác ghi (đổi địa bàn → `cau_hinh.json`, log ở `data/_he_thong/log_giao_dien/`, `thon.json`…) là ghi dữ liệu thật, và giao diện đang chạy thật + máy chủ tiếp nhận sẽ đổi địa bàn theo. Nên chạy thử trên BẢN SAO hoặc cây mẫu.
- Có `GTDD_DATA_ROOT` thì `config.chan_chay_thang_tren_kho()` coi như đang ở trong bộ chạy kho và không chặn (`config:948–958`) — chỉ ảnh hưởng chế độ kho.
- Gọi hàm thiếu `root=` (xem 8.1) sẽ lặng lẽ rơi về `data/` rỗng của worktree. `scripts/may_chu_tiep_nhan.py:54` gọi `config.dat_dia_ban(args.dia_ban)` không truyền `root` khi có `--dia-ban`.
- Worktree không có `PHIEN_BAN.txt` → không phải bản phát hành (đúng ý).

---

## 9. Kiểu dáng phải giữ (design tokens)

Nguồn: `.streamlit/config.toml` (theme) và khối CSS `app.py:65–154`. Phong cách "kiểu ChatGPT" do người dùng yêu cầu 03–04/11/2026: đen / trắng / xám trung tính, nút viên thuốc, không màu nhấn.

**Màu**

| Vai trò | Giá trị |
|---|---|
| Màu chính (nút chính, liên kết, ô đang chọn) | `#0d0d0d` |
| Nền trang | `#ffffff` |
| Nền phụ (rãnh, khối) | `#f4f4f4` |
| Chữ | `#0d0d0d` |
| Viền | `#e5e5e5` |
| Nền thanh bên | `#f9f9f9`; viền phải `1px solid #ececec` |
| Mục trang rê chuột / nút phụ rê chuột | nền `#ececec` |
| Mục trang đang mở | nền `#e6e6e6` |
| Chữ phụ (tiêu đề mục, nhãn ô ở thanh bên, dòng phụ) | `#6b6b6b` (từ 28/11/2026 — đủ tương phản 4,5 : 1; trước `#8f8f8f`) |
| Biểu tượng / chữ nút phụ | `#5d5d5d` (đang mở / rê chuột: `#0d0d0d`) |
| Nhãn nổi của dải thu gọn | nền `#1f2937`, chữ `#ffffff` |
| Toast | nền `#2f2f2f`, chữ và biểu tượng `#ffffff`, nút đóng `#b4b4b4` (rê chuột `#ffffff`) |

**Bo góc**: ô và khung 12 px; nút bo tròn hẳn (viên thuốc, 999 px); mục trang ở thanh bên 8 px; nhãn nổi 6 px; toast 12 px.

**Chữ**: phông không chân mặc định; mục trang 14 px (đang mở đậm 500); tiêu đề mục và nhãn ô ở thanh bên 12 px đậm 500; tiêu đề khối "Địa bàn làm việc" 13 px đậm 600; nút chữ Thêm / Danh sách 13 px; dòng phụ 12 px một hàng, tràn thì "…"; số của ô chỉ số 26 px; toast 14 px, giãn dòng 1,45.

**Biểu tượng**: Material Symbols đơn sắc nét mảnh (`FILL 0`, `wght 300`, `opsz 20`); ở thanh bên mở 18 px, ở dải thu gọn 20 px, trong nút Thêm / Danh sách 17 px, tiêu đề khối và bánh răng 16 px; toast 18 px (`wght 400`). Không dùng emoji cho biểu tượng trang / toast. Tên biểu tượng từng trang: bảng mục 1.1. Biểu tượng khác của vỏ: `location_on`, `add`, `edit`, `settings`, `logout`, `add_location_alt`, `autorenew`, `check_circle`, `error`, `lock_open`.

**Thanh bên**: dải thu gọn rộng đúng 60 px, đệm trên 60 px (chừa nút »), mục canh giữa đệm dọc 8 px; nút » cố định cách trên 16 px, trái 16 px; thanh bên mở: đệm trên 12 px, mục trang đệm `6px 10px`, cách nhau 1 px, khoảng cách biểu tượng–chữ 10 px; tiêu đề mục đệm `14px 10px 4px`; khối địa bàn các hàng cách nhau 12 px; ô chọn nền trắng viền `#e5e5e5`.

**Nút trong khối địa bàn**: Thêm / Danh sách cao 40 px (bằng ô chọn), đệm `0 12px 0 8px`, viên thuốc, không viền, không xuống dòng; bánh răng 28 × 24 px, không mũi tên.

**Vùng trang**: đệm `1.5rem 1.5rem 2rem`; bố cục rộng hết.

**Toast**: góc trên phải (cách trên 14 px, phải 16 px), rộng tối đa `min(420px, 92vw)`, đệm `10px 10px 10px 14px`, bóng `0 6px 24px rgba(0,0,0,.22)`, biểu tượng cách chữ 10 px.

**Đặt nhờ trong CSS của vỏ nhưng thuộc trang khác** (người làm trang cần biết chúng đang ở `app.py`): thanh bước của trang Chạy bước (rãnh `#f4f4f4` bo tròn hẳn đệm 4 px; nút cao 40 px không viền chữ `#5d5d5d` 15 px, biểu tượng 20 px; bước đang chọn là viên trắng bóng `0 1px 3px rgba(0,0,0,.12)`) — `app.py:132–138`, `:147–148`; nút ▶ Chạy cao 40 px đệm `8px 22px` đậm 500 — `app.py:149`; hàng bộ của khối File bản đồ, nút biểu tượng 40 × 40 — `app.py:150–152`; ẩn gợi ý "Press Enter to apply" trong ô nhập — `app.py:139`.

Tiêu đề tab: `GTDD — Tỉnh › Phường` hoặc `GTDD`; biểu tượng tab 🗂️.

Nhãn nút một họ cho cả ứng dụng (`docs/bao-tri.md` mục 4): **↻ Đọc lại** (chỉ đọc kho: **↻ Đọc lại kho**), **⏹ Dừng** luôn qua **Xác nhận dừng**, **⬇ Tải …**, **⬆ …**, **Mở …**; "Hủy" chỉ để đóng hộp thoại.

---

## 10. Chỗ đang lách Streamlit ở vỏ

| Mẹo hiện có (vị trí) | Vì sao có | Sang Vue |
|---|---|---|
| CSS chèn tay qua `st.html` nhắm `data-testid` / `.st-key-*` của Streamlit (`app.py:65–154`) | Streamlit không cho tùy biến thanh bên, toast, nút | BỎ; viết thành kiểu dáng của thành phần theo mục 9 |
| Luật DOMPurify: trong `<style>` / `<script>` không viết `<` liền chữ, `/`, `!` (`app.py:44–45`, `:158–159`) | frontend Streamlit lọc và gỡ cả thẻ, không báo | BỎ (cùng hai test canh) |
| `THU_GON_JS` ghi `localStorage["stSidebarCollapsed-…"]` và bấm nút « (`app.py:160–173`) | Streamlit nhớ lần thu / mở trước và ưu tiên hơn mặc định | BỎ mẹo; GIỮ hành vi: tải trang là thu gọn, điều hướng trong ứng dụng giữ nguyên trạng thái mở |
| Giữ dải 60 px bằng cách đè `transform` / `width` của thanh bên thu gọn (`app.py:72–87`) | Streamlit thu gọn là trượt hẳn ra ngoài | BỎ mẹo; GIỮ dải biểu tượng + nhãn nổi |
| Header trong suốt, tắt chuột trừ nút » và ô Running/Stop (`app.py:66–70`) | header Streamlit che hàng đầu trang | BỎ |
| Mục "Tài liệu" để Hỏi đáp đứng cuối; `expanded=True` để không gập "View more" (`app.py:185–186`, `:211`) | quy tắc xếp mục của `st.navigation` | BỎ; chỉ GIỮ thứ tự |
| Gán `st.session_state[key]` TRƯỚC khi vẽ ô (`dia_ban_chon`, `tinh_chon`, `tdp_chon`, `ma_xa_o`) + dấu `*_cua` (`app.py:246–249`, `:337–339`, `:530–537`, `:373–375`) | ô có `key` bỏ qua `index` / `value`; không gán thì ô "đổi ngược" địa bàn (lỗi 25/10/2026) | BỎ; ô chọn đọc thẳng kho trạng thái |
| `st.rerun()` sau mỗi lần đổi địa bàn / thôn / lưu hộp | Streamlit vẽ theo lượt | BỎ; cập nhật kho trạng thái rồi nạp lại dữ liệu |
| Cờ `dia_ban_tu_doi`, `tdp_tu_doi`, `dia_ban_chon_cua`, `tdp_ve_cuoi`, `dia_ban_bao_doi`, `tdp_bao_doi`, `dia_ban_doi_luot_nay` | phát hiện tab khác đổi; callback chạy trước thân trang | BỎ cờ; GIỮ chốt an toàn theo 5.4 |
| `st.container(key=…)` chỉ để có lớp CSS (`thanh_ben_js`, `khoi_dia_ban`, `o_xa`, `o_thon`, `o_khai_bao`) | móc CSS | BỎ |
| Popover bánh răng chứa hai nút mở hộp thoại | thanh bên hẹp ~280 px, hai nút Sửa chồng nhau | GIỮ cách trình bày (một dòng phụ + bánh răng) |
| `st.fragment(run_every='3s')` cho trạng thái việc; `run_every=2` chờ đăng nhập | không có đẩy từ máy chủ | Thay bằng hỏi định kỳ hoặc SSE; GIỮ nhịp cập nhật |
| `nap_lai.kiem_tra()` / `chup()`, `BO_QUA`, xóa cache bytecode trang, toast "Đã cập nhật giao diện bản mới" (`app.py:23–24`, `:174–176`, `:650`) | sửa code chỉ cần F5; Streamlit không theo dõi `scripts/` | BỎ được ở giao diện; NHƯNG phải GIỮ ý "runner, so_nen, kho.loi một bản suốt tiến trình" (xem rủi ro R5) |
| `st.cache_data.clear()` khi code đổi; kết nối kho của trang trong `st.cache_resource` khóa theo mốc đăng nhập + `id(lớp Kho)` | cache của Streamlit | BỎ; GIỮ quy tắc "kết nối theo mốc đăng nhập" (`kho_ui.ket_noi` đã làm) |
| `kho_ui.bo_file_tai_len` (API nội bộ Streamlit) | Streamlit giữ file tải lên trong RAM tới khi đóng tab | BỎ; tầng tải lên mới tự giải phóng |
| `showErrorDetails = "type"`, `toolbarMode = "minimal"`, ẩn `InputInstructions` | giấu traceback / menu lập trình viên / chữ Anh của khung | BỎ cấu hình; GIỮ nguyên tắc không lộ lỗi kỹ thuật, không chữ Anh của khung |
| Thông báo trước `st.rerun()` phải cất vào `session_state` | rerun xóa thông báo vừa vẽ | BỎ |
| Hộp `st.dialog` phải bấm lại nút mở mỗi lượt trong test | AppTest chạy lại cả trang | BỎ |

Hành vi PHẢI giữ (không phải mẹo): thanh bên luôn thu gọn khi tải trang, dải 60 px có biểu tượng + tên khi rê chuột; mỗi lúc một việc, khóa đổi địa bàn / thôn khi đang chạy; cảnh báo và bỏ thao tác khi ngữ cảnh đổi ở tab khác; ba cổng chặn và câu nhắc; tự chọn địa bàn đầu tiên khi chưa ghi cấu hình; tên có dấu ở ô chọn và tiêu đề tab; thông báo tiếng Việt không lộ code; toast kiểu tối góc trên phải; dòng phiên bản; nhắc "Đọc bản đồ xong" khi ở trang khác; tiến trình đăng nhập chung mọi tab, kết quả lỗi không dính mãi.

---

## 11. Test hiện có canh phần vỏ

"API" = cần test API tương đương; "Vue" = cần test thành phần / đầu-cuối phía trình duyệt; "Bỏ" = chỉ canh mẹo Streamlit; "Giữ" = test hàm thuần, không đổi.

**A. Vỏ, điều hướng, kiểu dáng**

| Test | Canh gì | Sau chuyển |
|---|---|---|
| `tests/test_ui_pages.py::test_app_thanh_ben_thu_gon_con_bieu_tuong` | thu gọn khi tải, CSS dải 60 px, luật DOMPurify, script localStorage | Bỏ phần mẹo; Vue: tải trang là thu gọn, dải có biểu tượng |
| `tests/test_ui_pages.py::test_bieu_tuong_trang_la_material` | mọi trang lấy biểu tượng Material từ `ICON` | API: danh sách trang trả đủ biểu tượng, không emoji |
| `tests/test_ui_pages.py::test_app_bao_doc_ban_do_xong_o_trang_khac` | toast một lần + khối nhắc + thôi nhắc khi đã xem / quá 30 phút | API (trạng thái việc trả câu tóm tắt + giờ kết thúc + số việc xong) + Vue (một lần, đã xem) |
| `tests/test_rs_giao_dien.py::TestC4aChayBuoc::test_t6_101_css_st_html_khong_co_chuoi_giong_the` | DOMPurify | Bỏ |
| `tests/test_rs_giao_dien.py::TestC4aChayBuoc::test_t6_111_tieu_de_tab_ten_dia_ban_co_dau` | tiêu đề tab có dấu | API (ngữ cảnh trả tiêu đề) |
| `tests/test_rs_giao_dien.py::TestC2bKhoiDongLai::test_t2_305_*`, `::test_t2_306_*` | mức Streamlit tối thiểu; `showErrorDetails` | Bỏ; thay bằng API: lỗi chưa lường trả `LOI_CHUNG`, không traceback |
| `tests/test_rs_giao_dien.py::TestC2bKhoiDongLai::test_t4_109_reap_tu_hai_luong_chi_dem_mot_lan` | runner đếm một việc một lần | Giữ |
| `tests/test_rs_giao_dien.py::TestC2bKhoiDongLai::test_t5_203_*`, `tests/test_nap_lai.py` | nạp lại code, `kho.loi` một bản | Bỏ nếu bỏ `nap_lai` |
| `tests/test_rs_giao_dien.py::TestC6GiaoDien::test_t6_301_*` | không dùng `use_container_width` | Bỏ |
| `tests/test_dong_goi.py::test_app_ban_chi_ra_soat`, `::test_app_ban_chi_doi_ten` | bản một trang: danh sách trang, thanh bên, không đòi đăng nhập, câu nhắc chép phiên | API (khởi động trả đúng danh sách trang / cờ) + Vue |
| `tests/test_dong_goi.py::test_ban_phat_hanh_mac_dinh_che_do_kho_drive`, `::test_ban_phat_hanh_khong_la_quan_tri`, `::test_ban_chi_ra_soat_luon_che_do_may`, `::test_ban_chi_doi_ten_che_do_may_va_khong_may_chu_tiep_nhan` | cờ → chế độ kho, quyền quản trị | Giữ |
| `tests/test_giao_dien_kho.py::test_app_ban_phat_hanh_khong_co_quan_tri` | bản đóng gói: không mục Quản trị, hộp Thêm địa bàn là hộp thành viên | API |
| `tests/test_ui_core.py::test_phien_ban_ma` | dòng phiên bản | Giữ |
| `tests/test_thong_bao.py` (6 test), `tests/test_tien_trinh.py` (4 test) | câu lỗi không lộ code; tiến độ | Giữ |
| `tests/test_tai_lieu_khop_ma.py::test_nhan_tai_lieu_neu_co_trong_giao_dien`, `::test_cay_ma_kien_truc_neu_du_file_ui` | nhãn tài liệu nêu phải có trong mã `ui/*.py`; tài liệu liệt kê đủ file `ui/` | PHẢI SỬA nguồn quét (nhãn sẽ nằm trong file `.vue`) |

**B. Địa bàn**

| Test | Canh gì | Sau chuyển |
|---|---|---|
| `tests/test_ui_pages.py::test_app_tao_dia_ban_chuyen_sang_dia_ban_moi` | tạo → chuyển hẳn, ô không đổi ngược, tên có dấu, thôn về (cả xã), `cau_hinh.json`, đổi tỉnh → xã đầu, kiểm ký tự tên | API (trừ ý "không đổi ngược" là mẹo key) |
| `tests/test_ui_pages.py::test_app_hop_them_dia_ban_gap_dia_ban_da_co_thi_chuyen_sang` | "Chuyển sang", tên chuẩn / tên thư mục | API |
| `tests/test_thon.py::test_thanh_ben_hop_ma_xa` | dòng "Mã xã … · Đã làm …", hộp Mã xã, Thêm địa bàn kèm mã | API + Vue |
| `tests/test_config_dia_ban.py` (cả file), `tests/test_nfc.py::test_config_nfc_khong_dau_va_cau_hinh` | hàm thuần của `config` | Giữ |
| `tests/test_rs_giao_dien.py::TestC5bHaiTab` (4 test) | tab cũ không xóa / ghi vào địa bàn tab kia vừa chọn; tab tự đổi không cảnh báo; callback tải .dgn | API BẮT BUỘC (5.4 điểm 11) |
| `tests/test_hieu_nang_kho_ui.py::test_doi_dia_ban_khong_xoa_dem_van_dung_dia_ban` | đổi địa bàn không xóa nhớ đệm, vẫn đúng dữ liệu | API |
| `tests/test_giao_dien_kho.py::test_app_kho_hop_them_dia_ban_gui_yeu_cau_quan_tri`, `::test_app_kho_may_quan_tri_tao_dia_ban_va_chia_se` | hai nhánh kho của hộp Thêm địa bàn | API |
| `tests/test_rs_giao_dien.py::TestC2aThanhBen::test_t7_104_*`, `::test_t2_301_*`, `::test_t2_104_*` (2), `::test_t2_an_toan_*` | báo đúng nguyên nhân: chưa chia sẻ / lỗi kho / rỗng thật; chặn hay không chặn trang | API |

**C. Thôn / TDP**

| Test | Canh gì | Sau chuyển |
|---|---|---|
| `tests/test_thon.py::test_doc_luu_thon`, `::test_to_ban_do_cua_thon`, `::test_goi_y_va_so_ho_so_thon`, `::test_tdp_loc_ca_xa_khi_thon_khong_co_phien_buoc1` | hàm thuần | Giữ |
| `tests/test_thon.py::test_thanh_ben_ba_cap_va_hop_sua_thon`, `::test_hop_sua_thon_co_cot_to_ban_do` | ba cấp ô chọn, nhãn nút, bảng thôn, gợi ý, lỗi / cảnh báo, Lưu | API (kiểm + lưu) + Vue (bảng) |
| `tests/test_ui_pages.py::test_app_tdp_doi_o_tab_khac_theo_tdp_moi_va_bao` | thôn đổi ở tab khác: theo thôn mới, cảnh báo, không ghi ngược | API |
| `tests/test_nfc.py::test_app_tdp_nfd_trong_log_khong_lap_va_luu_nfc` | tên NFD không sinh hai mục, lưu NFC, không lặp vô hạn | API (danh sách thôn chỉ một mục, lưu NFC); phần "lặp vô hạn" là mẹo |
| `tests/test_hieu_nang_kho_ui.py::test_doi_tdp_khong_tai_lai_ket_qua_buoc1` | đổi thôn không gọi kho | API |

**D. Khối Kho, đăng nhập, nhớ đệm**

| Test | Canh gì | Sau chuyển |
|---|---|---|
| `tests/test_giao_dien_kho.py::test_thanh_ben_kho`, `::test_app_che_do_kho_chua_dang_nhap_chi_nhac_dang_nhap`, `::test_loi_kho_khong_vo_trang` | số liệu khối, giải phóng khóa, chưa đăng nhập, lỗi kho không vỡ | API |
| `tests/test_rs_giao_dien.py::TestC2aThanhBen::test_t7_102_*` (4 trường hợp), `::test_t7_103_*`, `::test_t2_103_*`, `::test_t2_304_*`, `::test_t2_105_*` (2), `::test_t2_311_*` (3) | bản ghi dung lượng hỏng; Đẩy tiếp bị từ chối; giải phóng khóa lúc mất mạng; câu lỗi đăng nhập | API (`test_t2_311` là test script, Giữ) |
| `tests/test_rs_giao_dien.py::TestC1aKetNoiKho` (7 test) | đổi Gmail / đăng nhập lại → mọi nơi dùng kết nối mới | API (kết nối theo mốc đăng nhập); `test_control_t7_101_*` Giữ |
| `tests/test_rs_giao_dien.py::TestC6GiaoDien::test_f5_luc_cho_dang_nhap_*`, `::test_t5_204_*`, `::test_control_huy_dang_nhap_*`; `::TestC6SauReview::test_rv_7_*` | một tiến trình đăng nhập cho mọi tab, Hủy được từ tab khác, câu lỗi không dính mãi | API |
| `tests/test_rs_kho.py::TestC5aVungTam::test_t4_210_*` | lần chạy còn sống không tính "chưa đẩy xong" | API / Giữ |
| `tests/test_hieu_nang_kho_ui.py::test_thanh_ben_*` (2), `::test_rao_*`, `::test_loi_doc_nen_*`, `::test_lam_moi_theo_tien_to_*`, `::test_viec_xong_bo_nho_truoc_thanh_ben_mot_lan`, `::test_moi_luot_ve_khong_goi_kho` | nhớ kiểu nền, rào, trần số lời gọi kho | Giữ phần thuần; phần đếm theo "lượt vẽ" viết lại thành đếm theo lời gọi API |

---

## 12. Đề xuất API cho vỏ (sơ bộ)

Quy ước đề xuất, theo đúng tiền lệ của máy chủ tiếp nhận đã có (`scripts/may_chu/ung_dung.py:80–125`): lỗi trả JSON `{"loi": "<câu tiếng Việt>"}` (thêm `"ma"` khi trình duyệt cần rẽ nhánh); yêu cầu không phải GET phải có header `X-GTDD: 1` và `Origin` cùng máy chủ; phản hồi `Cache-Control: no-store`; tắt trang tài liệu tự sinh. Route theo địa bàn gắn phụ thuộc "cần ngữ cảnh" (5.4) — đánh dấu **NC** ở cột cuối. Mã lỗi dùng chung: 401 `chua_dang_nhap_kho`, 403 `dia_ban_chua_chia_se`, 409 `chua_co_dia_ban`, 409 `ngu_canh_doi`, 409 `dang_chay_viec`.

| Phương thức + đường dẫn | Vào | Ra (tóm tắt) | NC |
|---|---|---|---|
| GET `/api/he-thong/khoi-dong` | — | `phien_ban`; cờ `ban_phat_hanh`, `chi_ra_soat`, `chi_doi_ten`; `che_do_kho` (`local` / `drive`); `trang`: [{`nhom`, `tieu_de`, `duong_dan`, `bieu_tuong`, `mac_dinh`, `can_dia_ban`, `can_kho`}] do MÁY CHỦ dựng theo mục 1; `thu_muc_data` (cho câu nhắc bản chỉ Rà soát) | — |
| GET `/api/ngu-canh` | — | `dia_ban` (mã hoặc null), `ten`: {`tinh`, `xa`}, `tieu_de_tab`, `tdp` (rỗng = cả xã), `ma_xa`, `da_lam`: {`file`, `sheet`} hoặc null, `dang_chay` (để khóa ô) | — |
| GET `/api/dia-ban/danh-sach` | — | `ds`: [{`ma`, `tinh`, `ten_tinh`, `ten_xa`}] (đã chèn địa bàn đang làm nếu thiếu), `chua_chia_se` (bool), `loi` (câu lỗi kho hoặc rỗng), `drive_url` của địa bàn đang làm | — |
| PUT `/api/dia-ban/dang-chon` | `dia_ban` | ngữ cảnh mới (như GET `/api/ngu-canh`) | — (đây là lệnh đổi) |
| POST `/api/dia-ban/kiem-ten` | `tinh`, `phuong`, `ma_xa` | `hop_le`, `loi`: […], `ma`, `da_co`, `nhanh` (`may` / `kho_quan_tri` / `kho_thanh_vien`), câu chú thích, `yeu_cau_dang_cho` (nếu có), `email` | — |
| POST `/api/dia-ban/tao` | `tinh`, `phuong`, `ma_xa` | chế độ máy: tạo hoặc chuyển sang → ngữ cảnh mới | — |
| POST `/api/dia-ban/tao-tren-kho` | `tinh`, `phuong`, `ma_xa`, `chia_se`: [Gmail] | (quản trị) tạo + chia sẻ → ngữ cảnh mới | — |
| POST `/api/dia-ban/yeu-cau` | `tinh`, `phuong` | (thành viên) yêu cầu đã gửi + câu báo | — |
| GET `/api/dia-ban/yeu-cau-cua-toi` | — | các yêu cầu còn chờ | — |
| PUT `/api/dia-ban/ma-xa` | `ma_xa` | mã đã lưu | NC |
| GET `/api/dia-ban/da-lam` | — | `khai_bao`, `tep`: [tên file `.xls*` trên máy], `sheet_mac_dinh` | NC |
| POST `/api/dia-ban/da-lam/doc-thu` | `file`, `sheet` | `so_ma`, `so_thua`, `so_dong` hoặc 422 `{"loi"}` (có thể chậm ~10 giây) | NC |
| PUT `/api/dia-ban/da-lam` | `file` (null = bỏ), `sheet` | khai báo đã lưu | NC |
| GET `/api/thon/danh-sach` | — | `lua_chon`: [tên] (không gồm "(cả xã)"), `dang_chon`, `nguon` (`thon_json` / `buoc_1`) | NC |
| PUT `/api/thon/dang-chon` | `tdp` (rỗng = cả xã) | ngữ cảnh mới | chỉ so địa bàn |
| GET `/api/thon/bang` | — | `dong`: [{`ten`, `to_ban_do`: […], `so_ho_so`}], `to_chon`: […], `goi_y`: […] | NC |
| POST `/api/thon/kiem` | `dong`: [{`ten`, `to_ban_do`}], `them`: […] | `loi`: […], `trung`: […], `canh_bao`: […] (đúng câu ở 4.2) | NC |
| PUT `/api/thon/bang` | như trên | danh sách thôn đã ghi | NC |
| GET `/api/viec/trang-thai` | — | `dang_chay`, `nhan`, `da_chay` ("N phút M giây"), `ket_qua` (`xong` / `loi` / null), `so_viec_xong`, `ket_thuc_luc`, `doc_ban_do`: {`cau`, `muc`} khi việc gần nhất là Đọc bản đồ | — |
| GET `/api/kho/trang-thai` | — | `che_do`, `da_dang_nhap`, `dang_cho_dang_nhap`, `loi` (câu lỗi kho), `email`, `la_quan_tri` | — |
| POST `/api/kho/dang-nhap` | — | 202 `{"lan": <mã lượt>}`; đã có lượt đang chờ thì trả lượt đó | — |
| GET `/api/kho/dang-nhap/{lan}` | — | `xong`, `thanh_cong`, `loi` (câu sau ✗ / "đã hủy…" / "lỗi chương trình…"), `chi_tiet` | — |
| POST `/api/kho/dang-nhap/huy` | — | đã hủy (bất kỳ tab nào cũng hủy được) | — |
| POST `/api/kho/dang-xuat` | — | trạng thái mới | — |
| GET `/api/kho/tom-tat` | — | `email`; `ca_nhan` và `kho`: {`da_dung`, `gioi_han`, `ty_le`, `chu`}; `kho_hong`, `kho_cu`, `kho_luc`; `danh_gia`: {`muc`, `cau`}; `cho_chuyen`; `khoa`: [{`ten`, `het_han` giờ máy}]; `chay_do`: số lần chạy chưa đẩy xong | — |
| POST `/api/kho/giai-phong-khoa` | — | `da_bo`, `con_giu`, câu toast | — |
| POST `/api/kho/day-tiep` | — | bắt đầu việc "Đẩy tiếp kết quả lên kho" hoặc 409 `dang_chay_viec` | NC |
| POST `/api/kho/doc-lai` | — | đã bỏ nhớ danh sách | — |

Ghi chú:
- `kiem-ten`, `thon/kiem` có thể gộp vào lệnh ghi (trả 422 kèm danh sách lỗi); tách ra để hộp thoại kiểm tức thì mà mọi câu chữ vẫn do Python sinh.
- Kết quả đăng nhập theo mã lượt giữ được hai yêu cầu cũ: tab khác / F5 vẫn thấy "đang chờ" và Hủy được; câu lỗi chỉ tab bấm đăng nhập nhận, tải lại là hết.
- Máy chủ tiếp nhận (cổng 8510) đã có `/api/thon`, `/api/ho-so/…` cho điện thoại — là ứng dụng khác, cổng khác; đừng gộp (rủi ro R4).

---

## 13. Rủi ro và câu hỏi mở

### Rủi ro

- **R1 — Ngữ cảnh toàn tiến trình.** Ứng dụng một trang gửi nhiều yêu cầu song song và tab cũ không còn bị "chạy lại cả trang" chặn tự nhiên. Không có cổng ngữ cảnh ở máy chủ ngay từ đầu thì lỗi kiểu T5-101 (thao tác của tab cũ rơi vào địa bàn khác) quay lại ở MỌI endpoint ghi.
- **R2 — Lõi là mã đồng bộ, chậm.** Mỗi lời gọi Drive ~0,4 giây, đọc file "đã làm" ~10 giây, hộp chọn thư mục chờ tới 15 phút. Endpoint phải là hàm thường chạy trong nhóm luồng (không `async def` gọi thẳng lõi), có đủ luồng; việc dài đi qua runner.
- **R3 — `SystemExit` và lỗi lúc import.** `config.can_dia_ban()` và nhiều hàm script ném `SystemExit`; `kho.che_do()` ném `ValueError` khi cấu hình lạ; `config` ném `ValueError` lúc import nếu `cau_hinh.json` sai dạng. Tầng API phải bắt `SystemExit` (không phải lớp con của `Exception`) và đổi thành lỗi có câu tiếng Việt.
- **R4 — An toàn trên localhost.** Streamlit có sẵn chống giả mạo yêu cầu; API tự viết thì không. Các endpoint này xóa dữ liệu, chạy tiến trình, mở Explorer / hộp thoại / trang đăng nhập trên máy → chỉ nghe 127.0.0.1, kiểm `Host` / `Origin` + header riêng, không dùng chung cổng nghe với máy chủ tiếp nhận (đang mở ra mạng LAN).
- **R5 — Đối tượng một bản suốt tiến trình.** Runner (đang giữ tiến trình con), bộ ghi sổ nền, nhớ đệm và tiến trình đăng nhập của `kho_ui`, lớp lỗi `kho.loi` phải đúng một bản: một tiến trình máy chủ, một worker; `config` chỉ được import dưới tên `config` (qua `core.paths`), không `scripts.config`. Chế độ tự nạp lại của uvicorn sẽ giết việc đang chạy.
- **R6 — Trạng thái dùng chung không an toàn khi gọi song song.** `kho_ui._loi` là một biến cho cả tiến trình; `dat_dia_ban` không nguyên tử.
- **R7 — Test và tài liệu.** Vài chục test AppTest của vỏ (ước 45–55, liệt kê ở mục 11) mất tác dụng; `test_tai_lieu_khop_ma.py` quét nhãn trong `ui/*.py` sẽ đỏ; quy ước dự án buộc sửa README / docs / Hướng dẫn cùng lần.
- **R8 — Đường dẫn và phụ thuộc ngầm.** `scripts/bao_cao_ngay.py:74–77` và `scripts/kho/chuyen.py:180–183` import `core.tien_do`, `core.ban_do` từ `<dự án>/ui` — dời `ui/core` là gãy; `requirements.txt` đang "đi nhờ" Streamlit cho `uvicorn`, `starlette`, `python-multipart`.
- **R9 — Chạy thử lẫn dữ liệu thật** (8.5): trỏ `GTDD_DATA_ROOT` vào `data/` thật là ghi dữ liệu thật.
- **R10 — Chế độ kho: file theo máy.** `thon.json`, `dia_ban.json`, tên có dấu là file trên từng máy kể cả ở chế độ kho; danh sách file "đã làm" cũng đọc trên máy. Giữ nguyên, nhưng đừng "sửa" thành dữ liệu kho khi viết API.
- **R11 — Biểu tượng khi không có mạng.** Streamlit tự kèm phông Material Symbols; Nuxt UI lấy biểu tượng qua Iconify — phải đóng gói bộ biểu tượng cùng ứng dụng.

### Câu hỏi cần người quyết

- **Q1.** Địa bàn / thôn vẫn CHUNG mọi tab như hiện nay (đề xuất: giữ, kèm cổng ngữ cảnh 5.4), hay muốn mỗi tab một địa bàn (phải sửa lõi, ngoài phạm vi)?
- **Q2.** Tab đứng yên có cần được báo NGAY khi tab khác đổi địa bàn / thôn không? Nếu có, câu chữ lúc đó là gì (không có "thao tác vừa bấm" nào bị bỏ)?
- **Q3.** Giữ nguyên url cũ (`/so_theo_doi`, `/ra_soat_ocr`, `/huong_dan`…, trang mặc định `/`) cho đánh dấu của người dùng, hay đổi sang gạch ngang kèm chuyển hướng?
- **Q4.** Máy chủ giao diện mới nghe cổng nào (giữ 8501?), và quan hệ với máy chủ tiếp nhận 8510 (đề xuất: hai ứng dụng, hai cổng như hiện nay).
- **Q5.** Thanh bên: giữ đúng "luôn thu gọn mỗi lần tải trang, không nhớ lần mở trước"?
- **Q6.** Khi đang chạy việc, máy chủ TỪ CHỐI đổi địa bàn / thôn / lưu thôn / mã xã / đăng xuất (đề xuất: có) — hiện chỉ khóa nút.
- **Q7.** Chấp nhận kết quả đăng nhập gắn theo "mã lượt" của tab bấm (thay cho "tab nào vẽ lại trước thì nhận")?
- **Q8.** Chế độ kho đọc lại mỗi yêu cầu như hiện nay, hay chốt một lần lúc khởi động?
- **Q9.** Có giữ thói quen "sửa code xong chỉ cần F5" cho người bảo trì không (ảnh hưởng mục *Giao diện đang chạy* của CLAUDE.md dự án), hay chấp nhận khởi động lại máy chủ?
- **Q10.** Trình duyệt mở khi máy chủ đã lên bản mới: có nhắc "Đã cập nhật giao diện bản mới — tải lại trang" (so `phien_ban`) không?
- **Q11.** "Chuyển sang" một địa bàn đã có kèm mã xã đang ghi đè mã cũ, hộp Mã xã không xóa được mã — giữ nguyên hay sửa nhân dịp này?

---

## Phụ lục A — chỗ tài liệu lệch code (ghi theo code)

1. Câu cảnh báo thôn: code "Thôn / TDP vừa được đổi ở tab khác: … theo thôn mới …" (`app.py:627`); `docs/giao-dien.md` mục 2.4 và `docs/HUONG_DAN_SU_DUNG.md` (mục *Thôn / tổ dân phố*) còn ghi "Tổ dân phố vừa được đổi ở tab khác … theo tổ mới".
2. `docs/giao-dien.md` mục 1 liệt kê `app.ICON` thiếu trang Đổi tên theo mã GCN (`drive_file_rename_outline`, `app.py:182`).
3. `docs/HUONG_DAN_SU_DUNG.md` mục 2b, dòng *Thanh bên → Địa bàn*: danh sách trang luồng OCR thiếu "Đổi tên theo mã GCN"; ghi nút Thêm "ở góc phải nhãn ô Phường / xã" (code: cùng hàng với ô chọn, `app.py:538–542`); ghi "Dưới dòng Mã xã là dòng Đã làm" (code: MỘT dòng "Mã xã: … · Đã làm: …", `app.py:548`).
4. `docs/kho-drive.md` mục 8.1: "máy thành viên nhận lệnh nhờ quản trị (`kho_chia_se.py --tao` …)" — code là nút **Gửi yêu cầu cho quản trị** (`app.py:468–487`; `docs/giao-dien.md` mục 2.3 ghi đúng).
5. `docs/kho-drive.md` mục 8.10 còn nhắc `tai_len_bao_cao_ngay` và phần nhớ `bao_cao_ngay` — `kho_ui.py` không còn hàm / khóa này (trang Báo cáo ngày bỏ chế độ kho 09/11/2026).
6. `docs/giao-dien.md` mục 9.1: "`app.py` chỉ thêm (mục Quản trị) khi `paths.tren_kho()`" — code còn điều kiện `not config.BAN_PHAT_HANH` (`app.py:204`).
7. `ui/core/runner.py:4`, `:139` (docstring): "get_runner() bọc st.cache_resource ở tầng app" — `app.py:213` gọi thẳng `get_runner()`; runner một bản nhờ biến module + `nap_lai.BO_QUA`.
8. `tests/test_tai_lieu_khop_ma.py:252` (chú thích allowlist) mô tả nút ＋ là `button("", icon=…, help="Thêm địa bàn")` — code hiện là nút có chữ **Thêm**, không tooltip (`app.py:541`).
9. CSS: `padding-right: 36px` của tiêu đề mục (`app.py:92`, "chừa chỗ cho nút «") bị quy tắc `padding: 14px 10px 4px` cùng bộ chọn ở `app.py:94` đè — thực tế đệm phải là 10 px.
10. Docstring `_hop_ma_xa` ("mở lại hộp → mã đang có") — xem nghi vấn ở 4.3.

---

# Bổ sung sau soát

Soát độc lập ngày 10/11/2026, đối chiếu với mã ở `958c9c2` (commit của bản đặc tả) và `87b3579` (nhánh chính). Không sửa gì ở phần trên; mọi điều chỉnh nằm trong phần này.

- **Cách soát:** đọc trọn bảy file trong phạm vi và các file vỏ gọi thẳng (`ui/core/runner.py`, `ui/core/nap_lai.py`, `scripts/kho/__init__.py`, `scripts/kho/xac_thuc.py`, `scripts/kho/dung_luong.py`, `scripts/kho_dang_nhap.py`); đếm 46 thành phần tương tác của `app.py` + `kho_ui.ve_thanh_ben` — bản đặc tả không thiếu thành phần nào, nhãn / key / điều kiện khóa đều khớp; đối chiếu mọi `st.error` / `st.warning` / `st.info` / `st.toast` / `st.stop` (đủ, đúng nguyên văn); mở lại hơn 60 chỗ dẫn dòng (bảng 6.8, 7.1–7.3, 8.1, mục 11 đều đúng dòng, đúng tên test). Không chạy ứng dụng, không chạy test: nhận định về hành vi Streamlit dựa trên mã Streamlit 1.66.1 đang cài và chú thích trong test, chỗ nào vậy thì ghi "đọc mã".
- **Số dòng:** sáu file `ui/app.py`, `ui/core/paths.py`, `ui/core/kho_ui.py`, `ui/core/thong_bao.py`, `ui/core/tien_trinh.py`, `scripts/da_lam.py` trùng từng dòng giữa hai commit; `scripts/config.py` ở `87b3579` lệch +1 kể từ dòng 999 (mục C). Số dòng `config` trong phần này theo `87b3579`.
- **Quy ước dẫn chiếu** như phần trên; thêm `runner:NNN` = `ui/core/runner.py`, `dung_luong:NNN` = `scripts/kho/dung_luong.py`, `xac_thuc:NNN` = `scripts/kho/xac_thuc.py`.

Nhận xét chung: phần mô tả "cái đang có" (nhãn, câu chữ, thứ tự, điều kiện khóa, bảng hàm) chính xác cao. Chỗ yếu: (1) coi mọi cú bấm đều chạy lại cả `app.py` — sai với hộp thoại, nên đánh giá chốt "đổi ở tab khác" rộng hơn thực tế; (2) vài hành vi biên của hộp Đã làm, tải lên kho, biến môi trường; (3) vài việc ngầm của vỏ chưa có chỗ đặt trong bảng API.

## A. Sai cần sửa

1. **Mục 2 (câu đầu: "chạy lại CẢ `ui/app.py` … mỗi lần người dùng tương tác") và 5.2 bước 3–4 ("lượt đang chạy bị hủy TRƯỚC khi thân trang kịp xử lý cú bấm"; ngoại lệ nêu ra chỉ có callback)** → Chỉ đúng với lượt chạy đầy đủ. Widget nằm trong `st.dialog` / `st.fragment` chỉ làm chạy lại RIÊNG hàm đó: bốn hộp thoại (`app.py:256`, `:365`, `:392`, `:427`), khối trạng thái 3 giây (`app.py:243`), khối chờ đăng nhập (`kho_ui:962`). Ở các lượt đó `_dia_ban_doi_o_tab_khac()` (`app.py:598`) và phần kiểm thôn (`app.py:328–335`) KHÔNG chạy. Bằng chứng: `tests/test_ui_pages.py:437–438` ("trình duyệt chỉ chạy lại hộp khi gõ, còn AppTest chạy lại cả trang"), `tests/test_rs_giao_dien.py:886–887` (hộp thoại không thử được trong test hai tab), `streamlit/elements/dialog_decorator.py:111–123` (thân hộp bọc `_fragment`). Hệ quả: nút Lưu của hộp thôn / mã xã / đã làm (`app.py:312`, `:383`, `:418`) và `luu_ma_xa` của nhánh quản trị (`app.py:466`) ghi theo `config.DIA_BAN` HIỆN HÀNH của tiến trình, không qua chốt "đổi ở tab khác" — xem B1.
2. **4.4 "mặc định file đang khai (`da_lam.doc_khai_bao()`…)"** → Chỉ khi tên file đang khai có trong `dau_vao/excel/` của máy (`app.py:403`). File đã xóa / đổi tên, khai bằng đường dẫn tuyệt đối (`da_lam:248–254` cho phép), hoặc chế độ kho (thư mục trên máy thường trống) → ô chọn về "— không —"; bấm **Lưu** lúc đó là BỎ khai báo (`app.py:418` → `da_lam:263–267`) mà không có câu nào báo. Trong khi đó dòng phụ ở thanh bên vẫn ghi "Đã làm: {tên file}" (`app.py:548`).
3. **6.3 "kho đã dùng ≥ 95 % → không tải file nào" (và 6.4)** → Chỉ chặn khi bản ghi dung lượng kho CÓ, đọc được và CÒN MỚI (≤ 1 giờ); chưa có bản ghi, bản ghi cũ hay hỏng thì KHÔNG chặn (`dung_luong:116–127`). Tỷ lệ tính cả kích thước các file sắp tải (`kho_ui:786`). Câu đầy đủ: "{câu của `danh_gia_kho`} — KHÔNG đẩy (kho từ 95%); chưa tải file nào lên — quản trị dọn xong thì tải lại" (`dung_luong:127`, `kho_ui:787`).
4. **6.8, dòng `co_ket_qua_buoc1(ma)` ghi "thuần"** → Hàm bọc `@_an_toan(False)` (`kho_ui:506–514`): lỗi kho → trả `False` và ghi câu lỗi. "Không hỏi được kho" vì vậy trông giống "phiên chưa có kết quả Bước 1"; nơi dùng nó để cảnh báo ghi đè phải đọc `loi_gan_nhat()` (bản mới: trả ba trạng thái có / chưa / không biết).
5. **8.2, câu cuối ("đặt `GTDD_DIA_BAN` / `GTDD_TDP` … ô chọn mất tác dụng")** → Hai biến khác nhau. `GTDD_DIA_BAN`: vỏ đọc `config.DIA_BAN` trong bộ nhớ (`app.py:518`, `:562–564`), biến chỉ thắng lúc import (`config:979`), nên ô chọn VẪN đổi được trong tiến trình; tiến trình con của runner nhận địa bàn mới vì `extra_env` đè lên `os.environ` (`runner:76`); cái bị kẹt là lần khởi động sau và tiến trình khác thừa hưởng biến (máy chủ tiếp nhận, script chạy tay). `GTDD_TDP`: `chon_tdp` trả biến ở MỌI lần gọi (`config:185–186`) → chọn thôn khác thì ô luôn khác "thôn đang lưu", `app.py:348–352` lưu rồi `st.rerun()` lặp mãi (đọc mã, chưa chạy) — nặng hơn "mất tác dụng".
6. **8.5, gạch đầu dòng thứ ba ("giao diện đang chạy thật + máy chủ tiếp nhận sẽ đổi địa bàn theo")** → Giao diện Streamlit đang chạy KHÔNG đổi địa bàn theo: địa bàn nạp từ `cau_hinh.json` một lần lúc import (`config:979`), sau đó chỉ `dat_dia_ban` trong chính tiến trình đó mới đổi (`config:850–859`). Cái đổi theo ngay là máy chủ tiếp nhận (`scripts/may_chu/ung_dung.py:46–47`) và THÔN (đọc file mỗi lần — `config:182–191`; tab Streamlit sẽ hiện "Thôn / TDP vừa được đổi ở tab khác"); giao diện cũ chỉ theo địa bàn mới sau lần khởi động lại. Hai tiến trình giao diện dùng chung `data/` vì vậy có thể mang hai địa bàn khác nhau mà không bên nào báo — xem B6.

## B. Sót

**Chốt an toàn và việc ngầm của vỏ**

1. **Chốt "đổi ở tab khác" hiện không phủ cú bấm trong hộp thoại** (hệ quả của A1). Kịch bản đọc từ mã: tab 1 mở hộp *Danh sách thôn / TDP* cho địa bàn X; tab 2 đổi sang Y; tab 1 bấm **Lưu** → `config.luu_thon` ghi `thon.json` và tạo thư mục thôn theo đường dẫn của Y (`app.py:312`, `config:504–519`). Bảng trong hộp tự về trạng thái gốc khi dữ liệu nền khác đi (bảng `num_rows='dynamic'` nhận diện theo dữ liệu — `streamlit/elements/widgets/data_editor.py:1417–1454`, đọc mã), nên ghi nhầm thật sự xảy ra khi X và Y có bảng thôn giống hệt — điển hình hai địa bàn mới đều chưa có thôn; hộp Đã làm ghi nhầm khi hai địa bàn có file cùng tên; hộp Mã xã tình cờ được che vì ô bị gán lại theo `(địa bàn, mã)` (`app.py:373–375`). Chưa có test nào. Việc phải làm ở bản mới: lệnh ghi của CẢ bốn hộp qua cổng ngữ cảnh (bảng mục 12 đã đánh dấu NC cho `ma-xa`, `da-lam`, `thon/bang` — giữ; trình duyệt chụp ngữ cảnh LÚC MỞ hộp và gửi đúng ngữ cảnh đó), kèm test API "B giữ header X, A đổi sang Y, B lưu thôn / mã xã / đã làm → 409, file của Y không đổi". Đây là chỗ bản mới cố ý CHẶT hơn hiện trạng — đừng lấy hành vi hiện tại làm chuẩn.
2. **Thôn đổi ở tab khác không có cờ một-lượt cho trang.** Địa bàn có `dia_ban_doi_luot_nay` để trang bỏ việc chờ do callback đặt (`app.py:619–620`, mẫu ở `ui/views/5_ban_do.py:826–832`); thôn chỉ có câu cảnh báo (`app.py:625–628`), không có cờ tương đương. Việc chờ do callback đặt (ví dụ tải hồ sơ của đơn vị OCR) vì vậy không được canh khi THÔN đổi. Bản mới: header `X-GTDD-TDP` phải có ở mọi lệnh ghi theo đơn vị OCR, kể cả tải file.
3. **Tự chọn địa bàn đầu tiên là một lệnh GHI ngầm, chưa có chỗ trong bảng API.** Máy có địa bàn mà cấu hình chưa ghi → ngay lượt vẽ đầu `dat_dia_ban(…, luu=True)` (`app.py:535–536`, `:562–564`), kể cả khi đang chạy việc (ô khóa nhưng nhánh `chon != hien` vẫn chạy); chế độ kho chọn địa bàn được chia sẻ ĐẦU TIÊN theo thứ tự kho trả. Mục 1.3 cũng thiếu trường hợp thứ ba của "chưa có địa bàn": chế độ kho chưa đăng nhập / lỗi kho thì khối địa bàn không vẽ (`app.py:606`) nên không có bước tự chọn. Cần quyết endpoint nào làm (đề xuất: `GET /api/ngu-canh` tự chọn rồi trả cờ `vua_tu_chon`).
4. **`kho_ui.lam_moi_sau_viec(runner)` chưa có chỗ trong bảng API.** Hiện gọi ở mọi lượt vẽ trước thanh bên (`app.py:600–601`) và các trang gọi lại (`ui/trang/chay_buoc.py:288`, `ui/views/5_ban_do.py:756`, `ui/views/8_quan_tri_kho.py:68`). Không gọi thì sau khi việc xong các danh sách kho cũ tới 60 giây. Đặt ở một chỗ: móc lúc runner kết thúc việc, hoặc phụ thuộc chung của mọi route đọc kho.
5. **Danh sách "máy chủ từ chối khi đang chạy việc" ở 5.4 bước 6 thiếu so với bảng 3.7:** *Giải phóng khóa của máy này*, *Gửi yêu cầu cho quản trị*, *Tạo trên kho* (đều đang khóa bằng `disabled` — `kho_ui:1032`, `app.py:479`, `:457`). *Đẩy tiếp* đã được runner tự từ chối (`runner:68–70`).
6. **Chạy song song hai tiến trình giao diện trên cùng `data/`** (Streamlit cũ cổng 8501 + máy chủ mới trong giai đoạn chuyển, hoặc máy chủ mới nhiều worker): mỗi tiến trình một runner → hai việc chạy cùng lúc trên cùng dữ liệu (chế độ máy không có khóa liên tiến trình); mỗi tiến trình một `config.DIA_BAN` (A6); thôn chung file nên bên này đổi thì bên kia báo "đổi ở tab khác". Mục R5 mới nói "một tiến trình, một worker" cho máy chủ mới, chưa nói cấm chạy kèm bản cũ.
7. **File JSON của địa bàn: đọc-sửa-ghi không khóa, không so phiên bản.** `cau_hinh.json` có `_KHOA_CAU_HINH` + thử lại 20 lần × 50 ms khi `PermissionError` (`config:194–215`); `dia_ban.json` thì KHÔNG: `luu_ma_xa` (`config:560–566`) và `da_lam.luu_khai_bao` (`da_lam:260–271`) cùng sửa một file, hai yêu cầu song song có thể mất một khóa; `os.replace` của `luu_thon` / `luu_ma_xa` / `luu_khai_bao` không thử lại (file tạm `.tmp` nằm lại khi lỗi — `config:515–517`). File hỏng được đọc thành rỗng (`config:406–409`, `:533–538`; `da_lam:232–236`) → lần lưu kế tiếp ghi đè mất các khóa khác (ví dụ `thon.json` hỏng: hộp mở ra bảng RỖNG, Lưu là mất danh sách thôn và tờ cũ). `thon.json` ghi đè cả file: hai tab cùng sửa thì bên lưu sau thắng (`config:514–517`).

**Hộp thoại**

8. **Hộp Danh sách thôn / TDP:** (a) không `try` quanh `luu_thon` (`app.py:311–313`) → `OSError` thành lỗi chưa bắt (bản đặc tả chỉ nêu cho `tao_dia_ban`); (b) cột *Hồ sơ* và cảnh báo "Bỏ / đổi tên …" tính từ thư mục TRÊN MÁY kể cả chế độ kho (`paths:137–142`, `app.py:267`, `:306–309`) → ở chế độ kho cảnh báo có thể không hiện dù kho có hồ sơ; gợi ý cũng lấy thư mục trên máy cộng TDP của Bước 1 (`paths:145–160`); (c) `luu_thon` tạo thư mục thôn TRÊN MÁY kể cả chế độ kho (`config:518–519`); (d) dòng không có tên bị bỏ qua cùng tờ của nó (`app.py:288–291`); hai dòng trùng tên: tờ của dòng sau thắng (`config:509–513`); (e) thôn đang chọn bị bỏ khỏi danh sách vẫn là đơn vị OCR hiện hành cho tới khi người dùng đổi ô (`app.py:324`, `tests/test_thon.py:155`), và phép so "còn trong danh sách" là so chuỗi thô, không qua `chuan_tdp`; (f) độ rộng cột 180 / 200 / 70 (`app.py:279–284`).
9. **Hộp Đã làm:** (a) "đọc thử" có tác dụng phụ GHI file đệm `data/_he_thong/da_lam/<băm>.json` (`da_lam:170–180`, `:211–219`) và bộ nhớ đệm trong tiến trình chỉ giữ MỘT mục (`da_lam:220–221`) — endpoint `doc-thu` không phải thuần đọc; (b) `doc_file` chỉ đổi `SystemExit` / `RuntimeError` thành `DaLamLoi` (`da_lam:206–209`); lỗi khác (file hỏng, sai định dạng) thoát ra ngoài hộp (đọc mã); (c) tên sheet lưu ở dạng đã chuẩn hóa (`da_lam:265`), mỗi tên sheet mới là một lần đọc lại file; (d) chưa có test giao diện nào (bản đặc tả đã nêu) — kèm A2.
10. **Hộp Thêm địa bàn:** (a) nhánh thành viên: mã xã gõ sai vẫn khóa nút **Gửi yêu cầu** dù nhánh này không dùng mã xã (`app.py:438–441`, `:478–479`); (b) nhánh quản trị: `luu_ma_xa` không `try` (`app.py:465–466`) và KHÔNG nhớ tên có dấu (không gọi `luu_ten_dia_ban`) → nhãn ô là bảng tên chuẩn hoặc mã thư mục; (c) `la_quan_tri()` / `ket_noi()` gọi trong hộp không bọc `try` (`app.py:449`, `:452`, `:469`); (d) Gmail tài khoản kho trong ô *Chia sẻ cho Gmail* bị bỏ qua lặng lẽ (`kho_ui:361`); (e) "Chuyển sang" luôn gọi `tao_dia_ban` → tạo đủ `dau_vao/*` + `README.md` cho địa bàn đã có (`config:928–935`); (f) tên tỉnh gõ "Chuẩn" / "Templates" cho mã `chuan/…`, `templates/…` trùng thư mục hệ thống và bị `liet_ke_dia_ban` loại (`config:93`, `:118`) — không có kiểm nào.
11. **Tên có dấu đã nhớ và tên thôn không chỉ để hiển thị.** `config.ten_co_dau` đi vào nội dung file: tên xã trong báo cáo ngày (`scripts/bao_cao_ngay.py:367`), địa chỉ gợi ý ở form Rà soát (`ui/core/ra_soat.py:366`), và từ `87b3579` là địa danh dòng ký của đơn Word (`scripts/3_generate_forms.py:127`). Vì vậy "Chuyển sang" kèm tên gõ khác (kể cả gõ sai) là đổi chữ in trên giấy tờ; tên chỉ có trên máy đã gõ (R10) nên hai máy có thể in hai tên.
12. **Hộp Mã xã — nghi vấn ở 4.3 là lỗi khá chắc.** Streamlit bỏ trạng thái của widget không được vẽ trong một lượt đầy đủ (`streamlit/runtime/state/session_state.py:1416–1493`); dấu `ma_xa_o_cua` thì còn. Mở hộp lần hai khi `(địa bàn, mã)` chưa đổi → không gán lại (`app.py:373–375`) → ô trống, **Lưu** khóa. Sau khi lưu mã mới thì lần mở kế đúng một lần rồi lại trống. Chưa có test (`tests/test_thon.py:467–486` chỉ mở một lần).

**Khối Kho và dịch vụ kho**

13. **"Đăng nhập không xong" có thể đi kèm trạng thái ĐÃ đăng nhập:** script lưu token rồi mới kiểm địa bàn; kiểm lỗi thì in `✗ …` và thoát mã 1 (`scripts/kho_dang_nhap.py:51–58`, `:116–118`; test `tests/test_rs_giao_dien.py:1753–1804`). `GET /api/kho/dang-nhap/{lan}` chỉ nên coi `loi` là câu để hiện; trạng thái đăng nhập lấy từ `/api/kho/trang-thai`.
14. **"Đã hủy" đang được SUY từ output rỗng** (`kho_ui:984–985`). Thư viện đăng nhập in dòng "Mở trang này để đăng nhập Google: {url}" (`xac_thuc:137`, `google_auth_oauthlib/flow.py:462–464`); dòng này không tới được giao diện chỉ vì stdout của tiến trình con đang đệm khối và bị mất khi giết. Máy chủ mới mà chạy script không đệm (như runner đặt `PYTHONUNBUFFERED` — `runner:76`) thì bấm Hủy sẽ rơi vào nhánh "lỗi chương trình" kèm mục *Chi tiết* chứa URL đăng nhập. Nên ghi cờ "đã bấm Hủy" ở máy chủ thay vì suy.
15. **Chi tiết hiển thị của khối Kho chưa nêu:** dung lượng dạng một chữ số thập phân `N.N GB` (`dung_luong:44–45`), thanh không vượt 100 % (`kho_ui:946`); số lần chạy dở đọc ĐĨA ở mọi lượt, không nhớ (`kho_ui:920`); `ds_dia_ban()` được gọi hai lần mỗi lượt (ô địa bàn và nút *Mở địa bàn trên Drive* — `app.py:514`, `kho_ui:1056`); trường "sửa được" của địa bàn không dùng ở đâu trong vỏ — địa bàn chia sẻ chỉ-xem hiện như thường; sau đăng nhập xong / đăng xuất `lam_moi()` bỏ HẾT nhớ (`kho_ui:976`, `:1011`).
16. **Tải lên kho — câu từ chối theo từng file phải giữ nguyên văn** (API tải lên dùng chung): "đã có {tên} trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại" (`kho_ui:756`); "đã có file cùng tên trên kho — đổi tên rồi tải lại (không đè)" (`:778`); "tên không dùng được trên kho: …" (`:841`); "đã có file này trên kho (cùng nội dung) — bỏ qua" (`:844`); "đã có file cùng tên KHÁC nội dung trên kho — không đè; đổi tên (hậu tố ghi chú, ví dụ "_2") rồi tải lại" (`:845`); "chỉ nhận file .dgn" (`:879`); tên đơn vị sai → `ValueError` với câu của `config.loi_don_vi` (`:823–824`). Sau mỗi lần tải bỏ đúng phần nhớ: `('con', excel)` (`:805`), `('don_vi',)` (`:851`), `('dgn', bộ)` (`:886`).
17. **Tải về:** file nén bỏ thư mục con bắt đầu `_` và bản xem `*_xem.xlsx`; tên `<phiên>_<thư mục>.zip` (`kho_ui:697–708`).
18. **Mọi lần bỏ nhớ cũng xóa câu lỗi kho đang chờ hiện** (`_bo` đặt `_loi['cau'] = ''` — `kho_ui:90`): bổ sung cho ý "biến chung cả tiến trình" ở 5.3; bản mới trả lỗi theo từng yêu cầu thay cho biến này.
19. **Ba hàm cùng tên `tren_kho`, hai nghĩa:** `kho_ui.tren_kho()` / `paths.tren_kho()` = chế độ kho của máy; `kho.tren_kho()` = đang chạy TRONG bộ chạy kho (có `GTDD_KHO_VIEC` — `scripts/kho/__init__.py:101–103`). Tầng API không được lẫn.

**Trạng thái việc, môi trường, hạ tầng**

20. **Runner:** file log mỗi việc ở `data/_he_thong/log_giao_dien/<giờ>_<script>.log` (`runner:74–75`); thư mục log được chụp LÚC IMPORT `core.runner` (`runner:20`, `:24`) — theo cách 2 của mục 8.5 (gọi `dat_dia_ban(root=…)` lúc khởi động) phải gọi TRƯỚC khi import runner, không thì log vẫn vào gốc cũ; `atexit` dừng việc khi máy chủ tắt (`runner:38`); thời gian luôn dạng "N phút M giây" (`runner:52–56`), khác `tien_trinh.dinh_dang_giay`; một việc chỉ tăng số việc đã xong một lần (`runner:99–105`).
21. **Chế độ máy không có cảnh báo "địa bàn đang làm không còn thư mục":** địa bàn trong cấu hình mà thư mục đã mất vẫn được chèn vào danh sách, trang chạy tiếp trên đường dẫn không tồn tại (`app.py:519–521`). Tên ở ô Tỉnh lấy theo địa bàn ĐẦU TIÊN của tỉnh trong danh sách (`app.py:528`); địa bàn bị chèn đầu kéo tỉnh của nó lên đầu ô Tỉnh (`app.py:520–521`, `:527`).
22. **Chỉ báo "đang xử lý" và "mất kết nối máy chủ":** Streamlit có sẵn ô Running / Stop (vỏ cố ý giữ bấm được — `app.py:68–69`) và lớp phủ báo mất kết nối khi cửa sổ đen tắt. Bản đặc tả chưa nêu tương đương.
23. **Biến môi trường, cổng, tham số chưa có trong 8.2:** `GTDD_MAY_CHU_IP` (`scripts/may_chu/mang.py:13`), `GTDD_NGUOI` (`scripts/bao_cao_ngay.py:642`), `GTDD_DON_VI` (`scripts/ocr/validate.py:624`), `COMPUTERNAME` (`scripts/kho/__init__.py:74`), `PYTHONUTF8` (`chay_giao_dien.bat:16`) — thuộc phần khác nhưng máy chủ mới truyền nguyên `os.environ` cho tiến trình con nên phải giữ. Cổng: đăng nhập Google mở máy chủ tạm ở `127.0.0.1` cổng ngẫu nhiên (`xac_thuc:136`); OCR gọi `127.0.0.1:20128` (`config:1024`); `MAY_CHU_CONG = 8510` (`config:1055`). Tham số `--dia-ban` của mọi script (`config:941–945`) và thứ tự ưu tiên `--dia-ban` > `GTDD_DIA_BAN` > `cau_hinh.json` (`config:961–973`).
24. **Hàm / hằng công khai trong phạm vi chưa được nhắc:** `config.tdp_tu_ten_file` (`:165`, nguồn tên TDP khi phiên cũ không ghi khóa `tdp`), `config.chuan_to` (`:419`), `config.nfc_o` (`:145`), `_TEN_KHONG_DIA_BAN` (`:93`), `THU_MUC_DAU_VAO` (`:92`), câu lỗi của `can_dia_ban` liệt kê địa bàn theo `PROJECT_ROOT` chứ không theo `DATA_ROOT` (`:843`); `da_lam.hay_none` (`da_lam:283–288`, câu "… chạy tiếp, KHÔNG bỏ qua hồ sơ đã làm"), `da_lam.duong_dan` (`:248`), `da_lam.doc` (`:275`); `tien_trinh.PHA_KHO` / `MO_TA_PHA_KHO` (`tien_trinh.py:26–28`), `TRANG_SONG_SONG = 4` ghi cứng trùng `config.LLM_PAGE_WORKERS` (`tien_trinh.py:31`); `thong_bao.dong_log` giữ tiền tố "✗ " (`thong_bao.py:104`), các nhánh `OSError` của `cau_loi` (`thong_bao.py:83–92`); `paths.chon_thu_muc` trả `''` khi bấm Hủy, `None` khi không mở được hộp (`paths:291–304`).
25. **Đóng gói chưa có trong rủi ro:** `dong_goi/dong_goi.py` và `tests/test_dong_goi.py` (biến file trang thành hàm, chọn file theo bản, ghi `PHIEN_BAN.txt`, cấm bật cả hai cờ — `dong_goi/dong_goi.py:293–294`) dựa trên cấu trúc `ui/views/*.py`. Bản mới cần quy trình đóng gói riêng (bản dựng tĩnh của Nuxt + máy chủ) mà vẫn giữ ba bản: đầy đủ, chỉ Rà soát, chỉ Đổi tên.
26. **Test canh hành vi quan trọng mà mục 11 chưa liệt kê:**
    - `tests/test_rs_he_thong.py::TestC6CauHinh` (3 hàm, 5 trường hợp — hai luồng cùng ghi `cau_hinh.json` giữ đủ cập nhật) → Giữ + test API hai yêu cầu song song.
    - `tests/test_rs_kho.py::TestC5fKhoDayTaiLen` (2 test — kho 96 % không tải file nào), `::TestC5bTaiLen` (3 test — file tải lên không nằm lại RAM) → API tải lên.
    - `tests/test_giao_dien_kho.py::test_excel_tren_kho_tai_len_chon_va_lenh`, `::test_ho_so_quet_tren_kho_tai_len_va_tinh_trang_don_vi`, `::test_phien_tren_kho_trang_thai_bang_ra_soat_it_truy_van`, `::test_bo_ban_do_tren_kho_sua_tu_ban_moi_nhat`, `::test_tai_dgn_len_kho_cung_ten_thi_thay_file` → Giữ (hàm thuần của `kho_ui`).
    - `tests/test_hieu_nang_kho_ui.py::test_tao_bo_ban_do_toi_da_8_loi_goi_khong_de_bo_may_khac`, `::test_tao_bo_dau_tien_link_ban_do_hien_ngay`, `::test_tai_len_excel_chi_bo_nho_excel`, `::test_bam_chay_buoc1_kiem_lai_ket_qua_tren_kho`; `tests/test_rs_giao_dien.py::TestC6GiaoDien::test_t7_203_*`, `::test_t7_204_*` → Giữ.
    - `tests/test_ui_pages.py::test_pages_render_on_empty_project` (mọi trang với địa bàn trống) → API + Vue.
    - `tests/test_ui_core.py::test_runner_streams_log_and_rejects_parallel`, `::test_runner_stop_kills_child_tree`, `::test_duong_dan_la_nguon_duy_nhat` → Giữ.
    - `tests/test_da_lam.py::test_dem_trong_tien_trinh_va_file_dem`, `::test_khai_bao_trong_dia_ban_json` → Giữ.
    - `tests/test_dong_goi.py::test_ma_phat_hanh_khong_import_quan_tri_o_cap_module`, `::test_hoi_dap_ban_phat_hanh_an_phan_quan_tri`, `::test_trang_thanh_ham_*`, `::test_chon_file*` → viết lại theo quy trình đóng gói mới.
    - `tests/test_rs_he_thong.py::TestC5aCauHinh::test_T3_309_*` (chế độ kho tới được tiến trình con) → Giữ.
    - Chỗ CHƯA có test nào: hộp Đã làm trên giao diện; mở lại hộp Mã xã; hai tab với hộp thoại đang mở (B1); `GTDD_TDP` trong môi trường (A5); hai yêu cầu song song trên `dia_ban.json` (B7).
27. **Bất biến chưa ghi thành lời:** khóa OCR không bao giờ nhập hay hiện trên giao diện (`app.py:9`, `config:18–19`) — bản mới không có endpoint nào nhận / trả khóa.

## C. Thay đổi trên nhánh chính (`87b3579`) so với `958c9c2` trong phạm vi

`git diff --stat 958c9c2 87b3579` trên bảy file trong phạm vi: chỉ `scripts/config.py` đổi (2 dòng thêm, 1 dòng bớt); sáu file kia không đổi. `docs/giao-dien.md` chỉ đổi ở mục 3c (dòng 181, 187) — ngoài mục 1, 2, 9.

1. **`scripts/config.py`:** chú thích của `DIA_DANH_KY` từ một dòng thành hai dòng (dòng 998–999: "từ 10/11/2026 chỉ dùng khi chưa chọn địa bàn"). Không đổi hành vi của hàm nào trong phạm vi. Việc phải cập nhật: mọi dẫn dòng `config` từ 999 trở đi cộng 1 — `config:1069` → 1070 (`BAN_PHAT_HANH`), `config:1073` → 1074 (`CHI_RA_SOAT`), `config:1078` → 1079 (`CHI_DOI_TEN`), `config:1081–1084` → 1082–1085 (mặc định kho). Dẫn dòng dưới 999 và của sáu file kia giữ nguyên.
2. **Thay đổi ngoài phạm vi nhưng chạm vào dữ liệu do vỏ quản lý** (PR #129, `scripts/3_generate_forms.py`, `ui/core/don_dang_ky.py`): địa danh dòng ký của đơn Word nay là `config.ten_co_dau(config.DIA_BAN)[1]` (`scripts/3_generate_forms.py:124–127`), dòng "Kính gửi" theo `config.DIA_CHI_2_CAP` (`:117–121`). Việc phải cập nhật trong bản đặc tả: mục 3.3 / 4.1 / R10 ghi rõ tên có dấu đã nhớ (`cau_hinh.json["ten_dia_ban"]`) là DỮ LIỆU đi vào giấy tờ in (B11), không chỉ nhãn ô chọn; câu hỏi Q11 ("Chuyển sang" ghi đè) nặng hơn trước. Lưu ý kèm: địa bàn không có tên đã nhớ và không có trong `TEN_XA_CHUAN` thì địa danh in ra là mã thư mục (`config:890–897`) — chế độ kho không nhớ tên khi tạo (B10b).
3. **Tài liệu / test đổi theo cùng PR** (`README.md`, `docs/bao-tri.md`, `docs/cac-buoc.md`, `docs/kien-truc.md`, `docs/loi-thuong-gap.md`, `tests/test_buoc3.py`, `tests/test_nhap_don.py`): không chạm phần vỏ; số test trong README đổi — ai sửa mục R7 thì đếm lại.
4. Tiêu đề bản đặc tả ghi "(commit 958c9c2)": thêm "đã đối chiếu với 87b3579, không lệch hành vi trong phạm vi".

## D. Danh sách kiểm hành vi phải giữ

Nhãn đầu dòng: **[NC]** ngữ cảnh địa bàn / thôn · **[HT]** bốn hộp thoại · **[KHO]** khối Kho Drive ở thanh bên · **[KU]** dịch vụ `kho_ui` · **[VIEC]** chạy việc / trạng thái việc · **[CFG]** file cấu hình và gốc dữ liệu · **[LOI]** lỗi, thông báo, giờ · **[VO]** vỏ, điều hướng, cổng chặn · **[KD]** kiểu dáng. "(MỚI)" = chặt hơn hiện trạng một cách có chủ ý; "(QĐ)" = chờ người quyết.

**I. Mất dữ liệu / ghi nhầm**

1. [NC] Yêu cầu ghi mang địa bàn khác địa bàn hiện hành của máy chủ → 409 `ngu_canh_doi`; không ghi, không xóa, không chạy việc nào trên địa bàn mới (`app.py:582–593`; `TestC5bHaiTab`).
2. [NC] Sau khi bị từ chối vì ngữ cảnh đổi, trình duyệt KHÔNG tự gửi lại yêu cầu đó.
3. [NC] Việc đang chờ của trang (file đã chọn để tải, form đang mở, hàng đợi lưu) bị bỏ khi ngữ cảnh đổi: file `.dgn` chọn ở tab cũ không ghi vào địa bàn mới, không chạy đọc, không nằm lại bộ nhớ (`ui/views/5_ban_do.py:826–832`).
4. [NC] Yêu cầu ghi mang thôn khác thôn đang lưu → từ chối, và KHÔNG ghi ngược thôn cũ vào `cau_hinh.json` (`app.py:328–335`).
5. [HT] Lệnh lưu của hộp thôn / mã xã / đã làm qua cùng cổng ngữ cảnh: hộp mở cho địa bàn X, tab khác đổi sang Y, bấm Lưu → `thon.json` / `dia_ban.json` của Y không đổi (MỚI — B1).
6. [NC] Tab tự đổi địa bàn / thôn: yêu cầu kế tiếp của chính nó không bị từ chối, không cảnh báo (`app.py:563`, `:350`).
7. [NC] So ngữ cảnh theo GIÁ TRỊ: tab khác đổi A → B → A trước khi tab này bấm thì không từ chối.
8. [CFG] Hai yêu cầu song song cùng ghi `cau_hinh.json` (đổi thôn + đổi địa bàn / nhớ tên) → file giữ đủ cả hai cập nhật và khóa `kho` (`config:194–244`; `TestC6CauHinh`).
9. [CFG] `cau_hinh.json` ghi qua file tạm + `os.replace`: người đọc không bao giờ thấy file rỗng; `PermissionError` thử lại tới 20 lần (`config:198–215`).
10. [CFG] Mỗi hàm lưu chỉ sửa khóa của mình, giữ nguyên khóa khác của file (`config:223–231`, `:238–244`, `:904–912`, `:561–566`; `da_lam:260–271`).
11. [CFG] Hai yêu cầu song song lưu mã xã và lưu "đã làm" → `dia_ban.json` giữ cả hai khóa (MỚI — thêm khóa, B7).
12. [HT] Bỏ / đổi tên thôn KHÔNG xóa, không đổi tên thư mục `dau_vao/ho_so_quet/<thôn>/` hay phiên OCR (`app.py:306–309`; `tests/test_thon.py:152`).
13. [HT] Lưu danh sách thôn tạo sẵn `dau_vao/ho_so_quet/<thôn>/` cho mọi thôn trong danh sách — trên máy, kể cả chế độ kho (`config:518–519`).
14. [HT] Lưu thôn có tên sai → không ghi gì (`config:494–500`).
15. [HT] `thon.json` ghi nguyên tử; thôn không có tờ thì không có khóa trong `to_ban_do`; không thôn nào có tờ thì bỏ hẳn khóa `to_ban_do` (`config:506–517`; `tests/test_thon.py:60–61`).
16. [HT] Đổi tên thôn trong bảng giữ các tờ bản đồ của dòng đó (`app.py:292–295`).
17. [HT] Lưu mã xã: sai → không ghi; đúng → chỉ sửa khóa `ma_xa`, giữ số 0 đầu (`config:553–567`).
18. [HT] Hộp Đã làm: file đã chọn mà đọc thử lỗi → không lưu được; chọn "— không —" → bỏ khóa `da_lam`, giữ `ma_xa` (`app.py:415–418`; `da_lam:263–267`).
19. [HT] Hộp Đã làm không tự bỏ khai báo khi file đang khai không còn trong danh sách (QĐ — hiện tại bấm Lưu là bỏ, A2).
20. [HT] Thêm địa bàn (máy) với mã xã sai → không tạo thư mục nào (`config:924–925`).
21. [HT] Thêm địa bàn (máy) với tên đã có: không tạo địa bàn thứ hai, chuyển sang địa bàn đó; tên có dấu vừa gõ và mã xã (nếu gõ) thay cho giá trị cũ (QĐ Q11; `app.py:494–499`; `config:930–937`).
22. [HT] Tạo địa bàn xong: `cau_hinh.json["dia_ban"]` là địa bàn mới; thôn của địa bàn cũ không bị ghi sang địa bàn mới (`tests/test_ui_pages.py:478–479`).
23. [HT] Thành viên kho gửi yêu cầu: không tạo gì trên máy; đã có yêu cầu cùng mã đang chờ thì không sinh yêu cầu thứ hai, kể cả bấm hai lần liền (`kho_ui:375–380`; `tests/test_giao_dien_kho.py:497–502`).
24. [HT] Quản trị tạo trên kho với một Gmail sai → không tạo gì trên kho (`kho_ui:355–357`; `tests/test_giao_dien_kho.py:532`).
25. [HT] Tên tỉnh / phường chỉ nhận chữ, số, dấu cách và `. , - ( )` — kiểm ở MÁY CHỦ, không chỉ ở trình duyệt (`app.py:355–362`).
26. [KHO] Một tiến trình đăng nhập cho cả máy chủ: hai tab bấm gần nhau hay F5 không mở tiến trình thứ hai (`kho_ui:935–938`).
27. [KHO] Token không xuất hiện trong phản hồi API, log, biến môi trường, tham số dòng lệnh (`xac_thuc:8`).
28. [KHO] Đăng nhập bằng chính tài khoản kho ở vai người dùng → không lưu token (`scripts/kho_dang_nhap.py:47–50`).
29. [KHO] Đăng xuất / đổi Gmail / đăng nhập lại: mọi kết nối kho mở lại theo Gmail mới ngay, không đọc / ghi bằng Gmail cũ (`kho_ui:246–264`; `TestC1aKetNoiKho`).
30. [KHO] Giải phóng khóa không bỏ khóa của lần chạy còn sống trên máy (`scripts/kho/khoa.py:175–180`).
31. [KHO] *Đẩy tiếp* khi runner bận → không chạy việc thứ hai; câu "Đang chạy: …" còn trên màn hình (`kho_ui:1050–1053`).
32. [VIEC] Mỗi lúc một việc cho cả máy chủ: lệnh chạy thứ hai nhận "Đang chạy: {nhãn}. Dừng việc đó hoặc chờ xong." (`runner:68–70`).
33. [VIEC] Một tiến trình máy chủ, một worker, không tự nạp lại làm chết việc đang chạy; tắt máy chủ thì dừng cả cây tiến trình con (`runner:38`, `:107–123`).
34. [VIEC] Không chạy kèm giao diện Streamlit cũ trên cùng `data/` (MỚI — chặn lúc khởi động hoặc cảnh báo rõ, B6).
35. [VIEC] Tiến trình con nhận `GTDD_DIA_BAN` của lúc bấm chạy; đổi địa bàn sau đó không ảnh hưởng việc đang chạy (`ui/core/commands.py:293–295`; `runner:76`).
36. [VIEC] Một việc chỉ tăng "số việc đã xong" đúng một lần dù nhiều luồng cùng hỏi trạng thái (`runner:99–105`).
37. [KU] Tải lên kho không đè file cùng tên; riêng `.dgn` cùng tên thì thay nội dung, giữ ID (`kho_ui:768–779`, `:882`).
38. [KU] Tên chỉ khác hoa / thường với file đã có → từ chối; thư mục chỉ khác hoa / thường → dùng đúng tên đã có (`kho_ui:743–757`).
39. [KU] Hồ sơ quét trùng tên: cùng nội dung → báo "đã có … bỏ qua"; khác nội dung → không đè (`kho_ui:843–845`).
40. [KU] Kho ≥ 95 % (bản ghi còn mới, tính cả file sắp tải) → không tải file nào; bản ghi thiếu / cũ / hỏng → không chặn (`kho_ui:782–787`; `dung_luong:116–127`).
41. [KU] Tên file tải lên về NFC trước khi so và ghi (`kho_ui:462–464`).
42. [KU] Sửa `bo_ban_do.json` trên kho: đọc bản mới nhất, ghi kèm kiểm phiên bản, xung đột thì làm lại tối đa 3 lần (`kho_ui:616–641`).
43. [KU] Lần đọc kho bắt đầu TRƯỚC một lần bỏ nhớ không được ghi kết quả cũ vào nhớ (`kho_ui:93–97`, `:172–181`).
44. [KU] Ghi gì bỏ nhớ phần đó: tải Excel, tải hồ sơ, tải `.dgn`, tạo địa bàn (`kho_ui:805`, `:851`, `:886`, `:363`).
45. [KU] Việc chạy xong → bỏ nhớ phần việc đó đổi, đúng một lần cho cả máy chủ, trước khi trả số liệu thanh bên (`kho_ui:131–151`).
46. [CFG] Gốc `data/` theo `GTDD_DATA_ROOT` / `--data-root`; mọi lời gọi `config` của máy chủ truyền `root=config.DATA_ROOT`, không rơi về `PROJECT_ROOT` (`config:112–134`, `:850–859`).
47. [CFG] Môi trường của máy chủ không có `GTDD_DIA_BAN` / `GTDD_TDP` (có thì báo lúc khởi động) (A5).
48. [LOI] Không endpoint nào nhận hay trả khóa OCR (`app.py:9`).

**II. Chặn thao tác**

49. [VO] Chế độ kho chưa đăng nhập / đang chờ đăng nhập / lỗi kho: mọi trang trừ Hỏi đáp thay bằng câu "Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên…" (`app.py:630–633`).
50. [VO] Địa bàn đang làm không còn được chia sẻ (liệt kê không lỗi): mọi trang trừ Hỏi đáp thay bằng câu "Gmail này chưa được chia sẻ địa bàn …" (`app.py:635–638`).
51. [VO] Liệt kê địa bàn LỖI (mất mạng, hết hạn) thì KHÔNG chặn trang và không nói "chưa được chia sẻ" (`app.py:519`, `:557–559`).
52. [VO] Chưa có địa bàn: mọi trang trừ Hỏi đáp và Đổi tên theo mã GCN thay bằng câu "Chọn địa bàn ở thanh bên…"; bản chỉ Rà soát dùng câu chép thư mục phiên có đường dẫn `<gốc>\data` (`app.py:640–645`).
53. [VO] Thứ tự xét ba cổng: kho → chia sẻ → chưa có địa bàn.
54. [VO] Mục Quản trị chỉ có khi chế độ kho và không phải bản phát hành (`app.py:204–205`).
55. [VO] Bản chỉ Rà soát: một trang Rà soát OCR, không ô Thôn, không khối Kho, không đòi đăng nhập dù `KHO_BACKEND=drive` (`app.py:207–208`; `scripts/kho/__init__.py:59–60`).
56. [VO] Bản chỉ Đổi tên: một trang, không khối địa bàn, mở được khi chưa có địa bàn, không đòi đăng nhập (`app.py:209–210`, `:606`).
57. [VO] Bị chặn thì danh sách trang vẫn đủ; bấm trang nào cũng thấy câu nhắc.
58. [VO] Bản phát hành chạy được khi không có các script quản trị (không import ở cấp module — `tests/test_dong_goi.py:39`).
59. [VO] API ghi chỉ nhận yêu cầu cùng nguồn gốc kèm header riêng; chỉ nghe 127.0.0.1; không chung cổng với máy chủ tiếp nhận 8510 (R4).
60. [NC] Đang chạy việc: ô Tỉnh, Phường / xã, Thôn / TDP, nút Thêm, Thêm địa bàn, Danh sách, bánh răng đều khóa (`app.py:532–550`, `:341–343`).
61. [NC] Đang chạy việc: máy chủ từ chối đổi địa bàn / thôn (MỚI, QĐ Q6).
62. [NC] Việc xong thì các ô mở khóa mà không cần tải lại trang (MỚI — đề xuất ở 3.8).
63. [NC] Đổi ô Tỉnh → chuyển ngay sang xã đầu tiên của tỉnh đó, không hỏi (`app.py:534–536`, `:562–565`).
64. [NC] Máy có địa bàn mà cấu hình chưa ghi → tự chọn địa bàn đầu danh sách và ghi `cau_hinh.json` (B3).
65. [NC] Đổi địa bàn / thôn không xóa nhớ đệm, không gọi kho thêm (`tests/test_hieu_nang_kho_ui.py:455`, `:470`).
66. [HT] Đang chạy việc: nút Lưu / Tạo địa bàn / Chuyển sang / Tạo trên kho / Gửi yêu cầu của bốn hộp khóa (`app.py:311`, `:381`, `:415–416`, `:457`, `:479`, `:495`).
67. [HT] Bánh răng khóa khi chưa có địa bàn (`app.py:550`).
68. [HT] Thêm địa bàn: nút chính khóa tới khi hai tên hợp lệ, mã xã (nếu gõ) đúng 5 chữ số và tên chuẩn hóa khác rỗng (`app.py:441`).
69. [HT] Thêm địa bàn (kho) với tên đã có trong danh sách: chỉ câu "Địa bàn này đã có trong ô Địa bàn — chọn ở đó.", không nút (`app.py:447–448`).
70. [HT] Thành viên đã có yêu cầu đang chờ: câu "Đã gửi yêu cầu tạo … lúc {giờ máy} — đang chờ quản trị…" và nút khóa (`app.py:472–479`).
71. [HT] Bản phát hành ở chế độ kho luôn là hộp thành viên, kể cả máy có token kho (`kho_ui:334–335`).
72. [HT] Hộp thôn: tên không đặt được thư mục hoặc tờ sai → lỗi đỏ từng dòng và Lưu khóa (`app.py:299–311`).
73. [HT] Hộp thôn: trùng tên, bỏ / đổi tên thôn đã có hồ sơ → cảnh báo vàng, Lưu KHÔNG khóa (`app.py:304–309`).
74. [HT] Hộp Mã xã: trống hoặc không đúng 5 chữ số → Lưu khóa (`app.py:377–381`).
75. [KHO] Đang chạy việc: Đăng xuất, Giải phóng khóa, Đẩy tiếp khóa; Đăng nhập Google, Đăng nhập lại, Hủy đăng nhập, Mở địa bàn trên Drive không khóa (bảng 3.7).
76. [KHO] Câu lỗi đăng nhập chỉ tab đã bấm thấy; tải lại là hết; tab khác không thấy (`tests/test_rs_giao_dien.py:1791–1804`).
77. [KHO] Tab khác / F5 trong lúc chờ đăng nhập thấy "Đang chờ…" và Hủy được.
78. [KHO] Lỗi ở khối thanh bên (kho, địa bàn) không làm hỏng trang: chỉ khối đó báo (`docs/bao-tri.md:60`).
79. [KHO] Bản ghi dung lượng hỏng → chỉ một cảnh báo, các số liệu khác vẫn hiện (`kho_ui:906–907`, `:1014–1016`).
80. [KHO] Giải phóng khóa gặp lỗi kho → câu "Không giải phóng được khóa: …", bỏ nhớ số liệu, khối không vỡ (`kho_ui:1037–1040`).
81. [KU] Số liệu khối Kho nhớ 30 giây: quá hạn trả bản cũ ngay + đọc lại ở nền; lần đọc nền lỗi thì lần hỏi sau báo lỗi thật (`kho_ui:184–223`).
82. [KU] Không có gì đổi thì một lượt nạp thanh bên + trang không gọi kho (`tests/test_hieu_nang_kho_ui.py:349`).
83. [LOI] Mọi câu lỗi trả cho trình duyệt đi qua `thong_bao.cau_loi`: không lệnh `python …`, tên lớp lỗi, `[Errno …]`, chữ Anh của thư viện (`thong_bao.py:51–95`).
84. [LOI] Lỗi chưa lường → câu `LOI_CHUNG`, traceback chỉ ra cửa sổ lệnh (`thong_bao.py:14`, `:27–29`).
85. [LOI] `SystemExit` của lõi (ví dụ chưa chọn địa bàn) được bắt thành câu tiếng Việt, máy chủ không chết (`config:838–843`).
86. [CFG] Cấu hình sai dạng (`dia_ban` không phải `tinh/phuong`, `KHO_BACKEND` lạ) → máy chủ vẫn lên và báo câu tiếng Việt (MỚI — hiện là lỗi lúc import, `config:105–109`, `scripts/kho/__init__.py:62–63`).

**III. Hiển thị**

87. [VO] Thanh bên thu gọn mỗi lần tải trang, kể cả chưa có địa bàn; chuyển trang trong ứng dụng giữ nguyên trạng thái mở.
88. [VO] Thu gọn = dải 60 px có nút » và biểu tượng trang; rê chuột hiện tên trang; bản một trang chỉ có ».
89. [VO] Thứ tự mục và trang đúng bảng 1.1; Hỏi đáp đứng cuối; Quản trị đứng trước Tài liệu.
90. [VO] Biểu tượng trang là Material Symbols đúng tên ở bảng 1.1; không emoji.
91. [VO] Tiêu đề tab `GTDD — Tỉnh › Phường` (tên có dấu) hoặc `GTDD`; cả tỉnh lẫn phường không biết tên thì hiện mã `tinh/xa` (`paths:37–41`).
92. [VO] Đường dẫn trang cũ (`/`, `/so_theo_doi`, `/ra_soat_ocr`, `/bao_cao_ngay`, `/huong_dan`…) còn mở được hoặc được chuyển hướng (QĐ Q3).
93. [VO] Cuối thanh bên "GTDD · phiên bản {commit ngắn} {yyyy-mm-dd}"; không có git thì lấy dòng "Mã nguồn:" của `PHIEN_BAN.txt`; không có cả hai thì ẩn (`paths:322–341`).
94. [VO] Có chỉ báo đang xử lý và câu báo mất kết nối máy chủ (B22).
95. [VO] Máy chủ lên bản mới: thông báo "Đã cập nhật giao diện bản mới" (QĐ Q10).
96. [NC] Thứ tự khối ở thanh bên mở: trang → Kho Drive → Địa bàn làm việc → trạng thái việc → phiên bản (`app.py:603–617`).
97. [NC] Nhãn ô Tỉnh / Phường là tên có dấu (đã nhớ → bảng tên chuẩn → mã thư mục); ô Phường chỉ liệt kê xã của tỉnh đang chọn (`app.py:525–540`).
98. [NC] Địa bàn đang làm không có trong danh sách vẫn hiện ở đầu danh sách (`app.py:520–521`).
99. [NC] Dòng phụ một hàng "Mã xã: {mã | chưa khai} · Đã làm: {tên file | chưa khai}", tràn thì cắt "…"; mã xã dự phòng của `DIA_CHI_2_CAP` hiện cả khi chưa có file (`app.py:548`; `config:541–550`).
100. [NC] Ô Thôn / TDP: "(cả xã)" + thôn của `thon.json`; danh sách rỗng thì TDP có phiên Bước 1; thôn đang lưu không còn trong danh sách vẫn hiện ở cuối (`app.py:322–324`).
101. [NC] Tên thôn gõ dấu tổ hợp / khác hoa thường không sinh hai mục, lưu dạng NFC, không lặp vô hạn (`tests/test_nfc.py:335`).
102. [NC] Cảnh báo địa bàn đổi ở tab khác: nguyên văn ở mục 2 bước 12, tên dạng `Tỉnh › Phường`, hiện đúng một lần (`app.py:623–624`).
103. [NC] Cảnh báo thôn đổi ở tab khác: nguyên văn "Thôn / TDP vừa được đổi ở tab khác: {cũ} → {mới}…", giá trị rỗng hiện "(cả xã)", đúng một lần (`app.py:627–628`).
104. [NC] Danh sách địa bàn rỗng: ba câu theo ba nguyên nhân (lỗi kho / kho rỗng thật / máy) + nút chính "Thêm địa bàn" (`app.py:566–576`).
105. [NC] Chế độ kho, đã có địa bàn: liệt kê lỗi hoặc địa bàn chưa chia sẻ → cảnh báo vàng dưới ô, đúng câu (`app.py:557–561`).
106. [HT] Thêm địa bàn (máy): chú thích ba biến thể (đã có / sẽ tạo `dau_vao/` / bản chỉ Rà soát `dot/`); nút "Chuyển sang" hoặc "Tạo địa bàn" (`app.py:489–495`).
107. [HT] Tạo xong: hộp đóng, ô chọn sang địa bàn mới, ô Thôn theo thôn đã lưu của địa bàn đó (địa bàn mới: "(cả xã)"), tên có dấu đã bỏ khoảng trắng thừa (`tests/test_ui_pages.py:472–480`).
108. [HT] Quản trị: ô "Chia sẻ cho Gmail" điền sẵn Gmail đang đăng nhập, tách theo khoảng trắng / phẩy / chấm phẩy; chú thích "Sẽ tạo `{mã}` — tên trên Drive "{Tỉnh}/{Phường}"." (`app.py:452–459`).
109. [HT] Thành viên: gửi xong hiện câu thành công nguyên văn, hộp vẫn mở; lỗi → "Không gửi được yêu cầu (…) — nhắn quản trị tên địa bàn … và Gmail …" (`app.py:480–487`).
110. [HT] Hộp thôn: ba cột (Thôn / TDP bắt buộc; Tờ bản đồ chọn nhiều + gõ mới, `234-236` là dãy; Hồ sơ chỉ đọc, dòng mới 0); lựa chọn tờ = tờ đã đọc của mọi bộ hợp với tờ đã khai, xếp theo số (`app.py:269–284`).
111. [HT] Gợi ý thôn chỉ hiện khi có; bỏ tên đã có, thư mục xã, thư mục `_…`, tên sai; tên chọn được nối vào khi Lưu (`paths:145–160`; `app.py:285–298`).
112. [HT] Xóa hết dòng rồi Lưu → ô Thôn / TDP lùi về TDP của các phiên Bước 1.
113. [HT] Hộp Mã xã mở ra luôn điền mã đang có (sửa lỗi mở lại bị trống — B12).
114. [HT] Hộp Đã làm: "— không —" + file `*.xls*` trong `dau_vao/excel/` TRÊN MÁY xếp theo tên; sheet mặc định đang khai hoặc `BIEU 01`; chọn file là đọc thử ngay → "Đọc được N mã GCN và M thửa (tờ/thửa bản đồ địa chính) trong K dòng." hoặc câu lỗi (`app.py:397–413`).
115. [HT] Chú thích đầu mỗi hộp đúng nguyên văn (thôn, mã xã, đã làm, hai chú thích nhánh kho).
116. [VIEC] Đang chạy: "Đang chạy: {nhãn} ({N phút M giây})", cập nhật 3 giây/lần; rảnh: "Việc gần nhất: {nhãn} — xong" hoặc "— dừng / có lỗi"; chưa chạy việc nào thì không có dòng (`app.py:216–221`).
117. [VIEC] Đọc bản đồ xong lúc ở trang khác: toast một lần + khối nhắc (xanh khi tốt, vàng khi có lỗi) + liên kết "Xem kết quả ở trang Bản đồ" (`app.py:226–239`).
118. [VIEC] Thôi nhắc khi trang Bản đồ đã hiện kết quả hoặc việc xong quá 30 phút; đang ở trang Bản đồ thì không nhắc (`app.py:222`, `:231`).
119. [KHO] Khối Kho theo năm trạng thái (chờ đăng nhập / chưa có token / lỗi đọc số liệu / đã đăng nhập, cộng câu kết quả đăng nhập lỗi) với câu nguyên văn ở 3.2.
120. [KHO] Lỗi đăng nhập: có dòng ✗ → câu sau ✗ của dòng ✗ CUỐI; output rỗng → "đã hủy…"; còn lại → "lỗi chương trình…" + mục gập *Chi tiết* (`kho_ui:981–990`).
121. [KHO] Thanh "Gmail của bạn: X GB / Y GB" (một chữ số thập phân) hoặc dòng "… (không giới hạn)"; thanh không vượt 100 % (`kho_ui:942–948`).
122. [KHO] Dung lượng kho: ≥ 80 % câu vàng, ≥ 95 % câu đỏ; bản ghi cũ quá 1 giờ → "Việc nền kho không cập nhật từ {giờ máy}…"; chưa có bản ghi → chú thích (`kho_ui:1017–1025`).
123. [KHO] "{N} file của bạn chờ kho nhận sở hữu…" chỉ khi N > 0 (`kho_ui:1026–1027`).
124. [KHO] Khóa: mục gập "Khóa máy này đang giữ (N)", mỗi khóa "`tên` — hết hạn {giờ máy}"; giải phóng xong toast "Đã giải phóng N khóa[; giữ M khóa của lần chạy đang chạy trên máy này]" (`kho_ui:1028–1045`).
125. [KHO] Lần chạy dở (không tính lần còn sống): cảnh báo + nút "⬆ Đẩy tiếp lên kho" (`kho_ui:1046–1055`).
126. [KHO] Nút "Mở địa bàn trên Drive" chỉ khi địa bàn đang làm có trong danh sách được chia sẻ (`kho_ui:1056–1058`).
127. [KHO] Chờ đăng nhập tự kiểm 2 giây/lần; tiến trình đăng nhập thoát thì cả giao diện nạp lại (`kho_ui:962–969`).
128. [LOI] Mọi mốc giờ của Drive (UTC) hiện theo giờ máy `dd/mm/yyyy HH:MM` (`tien_trinh.py:98–106`).
129. [KD] Màu, bo góc, cỡ chữ, khoảng cách, toast tối góc trên phải đúng mục 9.
130. [KD] Không chữ Anh của khung, không menu lập trình viên, biểu tượng đóng gói kèm (dùng được khi không có mạng).

## E. Độ tin cậy của bản đặc tả theo từng mục

| Mục | Mức | Lý do |
|---|---|---|
| 1. Điều hướng | cao | Bảng trang, biểu tượng, điều kiện hiện, ba cổng đều khớp `app.py:179–211`, `:630–645`; chỉ thiếu trường hợp "chưa có địa bàn" ở chế độ kho chưa đăng nhập (B3). |
| 2. Trình tự một lượt | cao | 14 bước đúng thứ tự và đúng nguyên văn; riêng câu mở đầu "mọi tương tác chạy lại cả `app.py`" sai với hộp thoại (A1). |
| 3. Thanh bên | cao | Mọi nhãn, key, câu, điều kiện khóa đối chiếu đủ 46 thành phần; thiếu vài chi tiết hiển thị (B15, B21). |
| 4. Hộp thoại | vừa | Nhãn và câu chữ đúng; hành vi biên sai / sót: mặc định hộp Đã làm (A2), hộp thôn ở chế độ kho và khi lưu lỗi (B8), lỗi mở lại hộp Mã xã (B12). |
| 5. Trạng thái toàn cục | vừa | Bảng "cái gì sống ở đâu" đúng; cơ chế "đổi ở tab khác" được mô tả rộng hơn thực tế (không phủ hộp thoại, thôn không có cờ cho trang); đề xuất 5.4 dùng được nhưng phải bổ sung B1–B6. |
| 6. Chế độ kho | vừa | Khối thanh bên và bảng hàm (số dòng) chính xác; phần tải lên thiếu câu từ chối theo file và điều kiện chặn 95 % chỉ đúng khi bản ghi còn mới (A3, B16); một hàm ghi sai loại (A4). |
| 7. `paths` / `thong_bao` / `tien_trinh` | cao | Ba bảng hàm đúng tên, đúng dòng; thiếu vài hằng và giá trị trả về biên (B24). |
| 8. `config` | vừa | 8.1, 8.3, 8.4 đúng; 8.2 và 8.5 mỗi mục một câu sai về việc "đổi theo" (A5, A6); thiếu vài biến môi trường và tham số (B23). |
| 9. Kiểu dáng | cao | Đối chiếu từng giá trị với khối CSS `app.py:65–154` và `.streamlit/config.toml`: khớp. |
| 10. Chỗ lách Streamlit | cao | Đủ và đúng; cần thêm dòng "hộp thoại là fragment — chốt đầu lượt không phủ" (A1). |
| 11. Test | cao | Tên test và lớp đều tồn tại, mô tả đúng; chưa đủ — thiếu khoảng 25 test liệt kê ở B26. |
| 12. API | vừa | 28 endpoint phủ hết thao tác nhìn thấy được; chưa có chỗ cho tự chọn địa bàn (B3), `lam_moi_sau_viec` (B4), cờ hủy đăng nhập (B14), kết quả ba trạng thái (A4). |
| 13. Rủi ro và câu hỏi | vừa | 11 rủi ro đúng; thiếu chạy song song hai giao diện (B6), đóng gói (B25), tên có dấu thành dữ liệu in (B11). |
| Phụ lục A | cao | Kiểm lại 10 chỗ đều đúng; thêm hai chỗ: `docs/giao-dien.md:470` còn ghi toast "♻️ Đã cập nhật giao diện bản mới" (mã dùng biểu tượng Material, `app.py:176`); chú thích `scripts/config.py:980–983` liệt kê hằng theo địa bàn thiếu `DIA_BAN_PATH`, `TIEP_NHAN_DIR`. |
