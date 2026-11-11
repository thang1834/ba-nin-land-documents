> **Phần 07 — bốn trang Tiến độ, Báo cáo ngày, Hỏi đáp, Quản trị kho.** Đọc mã ở commit `958c9c2` (nhánh `claude/doi-ten-goi-y-theo-may`, 10/11/2026). Chỉ đọc mã, không chạy ứng dụng / test — chỗ nào là suy từ mã mà chưa chạy thử thì ghi rõ "(đọc mã, chưa chạy)".
>
> **Điều chung cho cả bốn trang (đọc trước):**
> - **Cổng của `ui/app.py` chạy trước mọi trang** (`ui/app.py:630-645`): (a) chế độ kho mà chưa đăng nhập Gmail → `st.info` "Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — …" rồi dừng; (b) địa bàn đang chọn không được chia sẻ cho Gmail này → `st.warning` "Gmail này chưa được chia sẻ địa bàn … trên kho …" rồi dừng; (c) chưa chọn địa bàn → `st.info` "Chọn địa bàn ở thanh bên (bấm **»** …)" rồi dừng. Ngoại lệ theo **tên trang**: (a)(b) miễn cho *Hỏi đáp*; (c) miễn cho *Hỏi đáp* và *Đổi tên theo mã GCN*. Nghĩa là Tiến độ, Báo cáo ngày, **cả Quản trị kho** đều chỉ mở được khi đã chọn địa bàn.
> - **Một việc một lúc cho cả tiến trình**: `JobRunner` đơn (`ui/core/runner.py:23`, `get_runner` `:138`). `status()` trả `{running, label, argv, elapsed ('N phút M giây'), returncode, log_file}` (`:49`), `tail(n)` (`:60`), `start(label, script, args, extra_env)` ném `RuntimeError('Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong.')` khi bận (`:66-70`), `stop()` diệt cả cây tiến trình bằng `taskkill /T /F` (`:107`), `finished_count()` (`:44`) là khóa vô hiệu nhớ đệm. Log mỗi việc: `data/_he_thong/log_giao_dien/<YYYYmmdd_HHMMSS>_<script>.log`, dòng cuối `--- kết thúc, mã thoát N ---`.
> - **Câu lỗi** hiện ra trang luôn đi qua `core/thong_bao.cau_loi(e)` (`ui/core/thong_bao.py:72`) — không lộ tên lỗi Python, lệnh, mã thoát, đường dẫn code. **Giờ** luôn qua `tien_trinh.gio_may` (`ui/core/tien_trinh.py:98`): giờ máy `dd/mm/yyyy HH:MM`, giờ Drive (UTC, đuôi `Z`) đổi sang giờ máy, không in chữ "UTC".
> - **Phần trăm** tính bằng `round()` của Python (làm tròn nửa về số chẵn): test hiện có đòi `13/40` → `32 %` (JS `Math.round(32.5)` ra 33). Tính phần trăm ở máy chủ, hoặc viết hàm làm tròn giống hệt ở trình duyệt.
> - **url hiện tại** của trang suy từ tên file bỏ số đầu (`ui/app.py:187`): `tien_do`, `bao_cao_ngay`, `huong_dan`, `quan_tri_kho`. `ui/trang/chay_buoc.py:733` có link markdown `[Báo cáo ngày](bao_cao_ngay)`; url `huong_dan` được giữ cố ý cho link cũ / đánh dấu (`ui/views/6_huong_dan.py:1`).
> - **Bản đóng gói một trang** (`config.CHI_RA_SOAT`, `config.CHI_DOI_TEN`, `ui/app.py:207-210`): không có trang nào trong bốn trang này.
> - Đường dẫn API trong tài liệu này là **đề xuất sơ bộ**; `/api/viec/...` (trạng thái / dừng việc của JobRunner) được giả định là của nền móng dùng chung.

# Trang Tiến độ — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Trang tổng quan (mục **Tổng quan**, đứng đầu thanh bên, biểu tượng `monitoring`) cho người vận hành, tổ trưởng và quản trị: nhìn một màn hình biết địa bàn đang chọn còn bao nhiêu việc (quy chủ, nộp hồ sơ, OCR, rà soát, báo cáo Bước 5), từng thôn phải làm gì tiếp, và tiến độ theo tuần / tháng; kèm bảng mọi địa bàn trong `data/`. Trang **chỉ đọc** kết quả đã có, không chạy bước nào; thứ duy nhất nó ghi là "mốc chụp" mỗi ngày. Chỉ chế độ máy.

## 2. File nguồn

| File | Dòng | Vai trò | Sang mô hình mới |
|---|---|---|---|
| `ui/views/9_tien_do.py` | 289 | Trang Streamlit: cổng chế độ kho, nhớ đệm, ô số, thanh tiến độ, 4 tab, biểu đồ Altair, vòng chụp mốc | Viết lại (Vue) + tách logic bên dưới ra máy chủ |
| `ui/core/tien_do.py` | 678 | Toàn bộ số liệu: `tinh` `:493`, `tong_quan` `:529`, `dau_vet` `:665`, `cac_phien` `:387`, `theo_thon` `:452`, `viec_tiep_theo` `:427`, `dem_trang_thai_ra_soat` `:69`, `dem_so_theo_doi` `:96`, `dem_phan_loai` `:229`, `phan_loai_dia_ban` `:258`, `theo_to_thon` `:293`, `chuoi_to3` `:365`, `su_kien` `:537`, `gom` `:578`, `chup_moc` `:605`, `doc_moc` `:628`, `chuoi_moc` `:646` | **Dùng lại nguyên** (thuần Python: `openpyxl`, `json`, `config`; `import quy_chu` nằm trong hàm `:262`). Đã tham số hóa theo `(dia_ban, root)` — không phụ thuộc `config.DIA_BAN` |
| `ui/core/tien_trinh.py` | 229 | Trang chỉ dùng `gio_may` `:98` | Dùng lại |
| `scripts/config.py` | — | `liet_ke_dia_ban` `:112`, `duong_dan` `:247`, `thu_muc_dot` `:334`, `doc_thon` `:401`, `chuoi_day_to` `:453`, `doc_to_thon` `:467`, `ten_co_dau` `:890` | Dùng lại |

**Ràng buộc ngầm phải giữ:** `scripts/bao_cao_ngay.py:72-78` (`_tien_do()`) tự thêm `<dự án>/ui` vào `sys.path` rồi `from core import tien_do` — script dòng lệnh (và lịch Task Scheduler) phụ thuộc vị trí `ui/core/tien_do.py`. Dời / đổi tên module này thì sửa cả script.

**Logic nghiệp vụ đang nằm trong file trang, phải tách ra hàm thuần (để API trả sẵn, có test):**
- `_thua_b1` (`9_tien_do.py:61-67`): chuỗi ô *Thửa Bước 1* của bảng mọi địa bàn — `0` khi chưa có; số trần khi log Bước 1 cũ không có `buoc.phan_loai`; không thì `"28631 — 19004 có chủ / 9627 cần quy chủ"`.
- `_ty_le` (`:40-41`): `"a/b (p %)"`, mẫu số 0 → `"—"`.
- `_bang_dia_ban` (`:77-91`): dựng dòng bảng *Mọi địa bàn* (kể cả `'chưa có sổ'`, `'chưa có dữ liệu'`, chuỗi `"N thửa, M đã thu GCN"`).
- Dòng bảng thôn (`:206-210`): ghép `"<n> hồ sơ, <m> dòng chưa kiểm"`, `"<giờ> · đạt" / " · chưa đạt"`.
- Dòng bảng phiên (`:235-240`): ánh xạ loại `{'ocr': 'OCR hồ sơ', 'ddk': 'OCR đơn ĐKĐĐ', 'phan_loai': 'Bước 1'}`, hậu tố `" (đang chạy)"`, `"x/y đã kiểm"`, `"N lần, gần nhất <giờ>"`.
- Dữ liệu các biểu đồ (list comprehension `:167-169`, `:197-200`, `:217-223`) và quy tắc thứ tự / màu của `_cot_chong` (`:44-58`).
- Vòng chụp mốc (`:101-106`) và câu "Mới có một mốc …" (`:277-280`).
- Phân nhánh trạng thái rỗng (`:114-118`).

## 3. Bố cục và thành phần, từ trên xuống

**0. Cổng chế độ kho** (`:24-27`): `paths.tren_kho()` → `st.info` nguyên văn: *"Trang Tiến độ hiện chỉ đọc dữ liệu trên máy (chế độ máy). Chế độ kho Drive chưa hỗ trợ — xem tiến độ trên máy quản trị hoặc máy đã kéo dữ liệu về."* rồi dừng (không gọi kho).

**1. Tính trước khi vẽ** (`:95-106`): với **mọi** địa bàn của `config.liet_ke_dia_ban` gọi `_tinh(db, TD.dau_vet(db))` (spinner *"Đang tính tiến độ…"*); lỗi `(OSError, ValueError, TypeError, KeyError)` của một địa bàn không làm vỡ trang — gom vào `loi_db`, hiện `st.warning` *"Không tính được tiến độ của {địa bàn}: {câu lỗi}"* dưới bảng mọi địa bàn. Rồi chụp mốc hôm nay cho từng địa bàn có dữ liệu (mục 4).

**2. Đầu trang** (`:109-113`): `#### <Tỉnh › Xã>` (tên có dấu `kq['ten']`; chữ *"Tiến độ"* khi địa bàn đang chọn không tính được) + nút **chỉ biểu tượng** `refresh` (không nhãn, key `td_doc_lai`), tooltip *"Đọc lại: tính lại từ file trên đĩa (bình thường trang tự tính lại khi file đổi)"*.

**3. Trạng thái rỗng** (`:114-118`): địa bàn đang chọn không có kết quả (`co_du_lieu` sai) → `st.info` *"Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay lại."* + bảng *Mọi địa bàn* (không trong tab) rồi dừng: không ô số, không tab; địa bàn không có dữ liệu không được chụp mốc (mốc của các địa bàn khác có dữ liệu vẫn đã chụp ở bước 1). Chưa có địa bàn nào: `st.info` *"Chưa có địa bàn nào trong `data/` — tạo địa bàn ở thanh bên."*

**4. Sáu ô số** (`st.metric`, `:121-141`):

| Nhãn | Giá trị | Dòng phụ (delta) | Tooltip |
|---|---|---|---|
| Thửa Bước 1 | `tong.thua_buoc1` hoặc `—` | `còn N cần quy chủ` (màu đỏ — `inverse`), chỉ khi N > 0 | "Thửa trong kết quả Bước 1, kể cả thửa UBND" + (khi biết) ": X có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), Y cần quy chủ (đất ở / nông nghiệp chưa có chủ + UBND + đất khác)" |
| Hồ sơ quét | `tong.ho_so` | — | "Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/" |
| Đã OCR | `tong.da_ocr` | `còn N` khi hồ sơ > đã OCR (đỏ) | "Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)" |
| Dòng đã kiểm | `"{đã kiểm + loại bỏ}/{dòng}"` | `còn N` (N = chưa kiểm > 0, đỏ) | "Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát" |
| Báo cáo Bước 5 | `tong.so_bao_cao` | — | "Số file báo cáo đã xuất; a/b thôn đã có báo cáo" |
| Đã thu GCN (sổ) | `tong.da_thu_gcn`, chưa có sổ → `—` | `+N ngoài phân loại` (xám — `off`) khi có sổ và N > 0 | "Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu)" + (có sổ) "; sổ S thửa, D đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh sách phân loại, tính riêng: …" / (chưa có sổ) " — chưa có sổ theo dõi" |

**5. Bốn thanh tiến độ** (`_thanh`, `:70-74`, `:143-148`) — chữ trên thanh `"<Nhãn>: a/b (p %)"`, dòng chú thích bên dưới; **mẫu số 0 / chưa có thì không vẽ thanh đó**; thanh kẹp ở 100 % nhưng chữ vẫn ghi số thật:

| Nhãn | a / b | Chú thích |
|---|---|---|
| Quy chủ | `b1_da_quy_chu` / `b1_can_quy_chu` | "thửa cần quy chủ đã có tên chủ" |
| Hồ sơ đã nộp | `da_thu_gcn + don_da_nop` / `b1_co_chu` | "thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)" |
| OCR hồ sơ | `da_ocr` / `ho_so` | "hồ sơ quét đã có kết quả Bước 4" |
| Rà soát OCR | `da_kiem + loai_bo` / `dong` | "dòng rà soát đã kiểm hoặc loại bỏ" |

**6. Bốn tab** (`:150`), nhãn nguyên văn và đúng thứ tự: **Quy chủ và phân loại** · **Hồ sơ OCR theo thôn** · **Theo thời gian** · **Mọi địa bàn**.

**Tab Quy chủ và phân loại** (`:155-200`)
- Khối `##### Phân loại Bước 1` (khi `kq['phan_loai']` có; không thì chú thích *"Chưa có kết quả Bước 1 — chạy Bước 1 ở trang Chạy bước Excel."*): hai cột 3:2.
  - Bảng: cột **Nhóm · Thửa · Có chủ · Cần quy chủ · Đã quy chủ · Chưa quy chủ** (= cần − đã); 4 dòng nhóm *Đất ở, Đất nông nghiệp, Đất UBND, Đất khác* + dòng **Tổng**.
  - Biểu đồ A (bảng dưới).
  - Chú thích dài giải nghĩa Có chủ / Cần quy chủ / Đã quy chủ (`:170-172`, giữ nguyên văn).
- Khối `##### Theo thôn và tờ bản đồ` (khi `kq['theo_to']` có):
  - Chưa thôn nào gán tờ → `st.info` *"Chưa gán tờ bản đồ cho thôn nào: bấm ✎ Danh sách cạnh ô Thôn / TDP của thanh bên, chọn tờ ở cột Tờ bản đồ của từng thôn để có thống kê theo thôn."*
  - **Bảng tĩnh rộng cả trang, đủ mọi dòng, không cuộn, ô tự xuống dòng** (`st.table`): cột **Thôn · Thửa · Chưa quy chủ · Đã thu GCN · Đã nộp đơn ĐKĐĐ · Còn thu hồ sơ / đơn · Tờ 2 cấp (sau quy đổi) · Tờ 3 cấp (trước quy đổi)**; cột số đứng trước hai cột tờ; dòng cuối `(chưa gán thôn)` khi có tờ chưa gán. Tờ 2 cấp qua `config.chuoi_day_to` ("1, 3", "4-6"); tờ 3 cấp qua `TD.chuoi_to3` ("Đan Hội: 18-19, 22; Vũ Xá: 5").
  - Chú thích giải nghĩa (`:193-196`, giữ nguyên văn), rồi biểu đồ B.

**Tab Hồ sơ OCR theo thôn** (`:203-243`)
- Chưa có thôn → chú thích *"Địa bàn chưa có thôn / TDP và chưa có hồ sơ quét — luồng OCR chưa bắt đầu."*
- Bảng thôn: **Thôn · Hồ sơ quét · Đã OCR · Dòng · Đã kiểm · Loại bỏ · Chưa kiểm · Đơn ĐKĐĐ** (`"n hồ sơ, m dòng chưa kiểm"`) **· Báo cáo gần nhất** (`"<giờ> · đạt"` / `" · chưa đạt"` / chỉ giờ khi không có file kiểm) **· OCR gần nhất · Việc tiếp theo**.
- Hai biểu đồ C, D cạnh nhau — chỉ các thôn có hồ sơ quét hoặc đã OCR.
- Khối gập **Việc tiếp theo theo thôn** (mở sẵn): mỗi thôn có việc một gạch đầu dòng `- **<thôn>**: <câu việc>` + (khi có) ` Đơn ĐKĐĐ: N dòng chưa kiểm.`; cuối khối chú thích *"Chưa có hồ sơ quét: A, B"*.
- Khối gập **Các phiên của địa bàn** (đóng sẵn): bảng **Phiên · Thôn / TDP · Loại · Hồ sơ / thửa · Lần chạy · Xong lúc · Rà soát · Báo cáo**; dưới bảng (khi có) chú thích *"Báo cáo gom cả xã (`bao_cao_ocr/`): <tên file> (<giờ>); …"*.

**Tab Theo thời gian** (`:246-289`)
- Nút gạt hai lựa chọn **Tuần** / **Tháng** (`segmented_control`, key `td_ky`, mặc định Tuần, nhãn ẩn; tooltip *"Gom biểu đồ theo tuần (thứ Hai → Chủ nhật, số tuần ISO) hoặc theo tháng"*). Bỏ chọn cả hai → coi như Tuần (`ky = ky or 'tuan'`).
- Với từng loại sự kiện **`ocr` rồi `bao_cao`** (loại `phan_loai` bị bỏ qua cố ý, `:252-253`), nếu có sự kiện: dòng `**<nhãn>** — cộng dồn <tổng> <đơn vị>` (*Hồ sơ OCR mới* / hồ sơ; *Lần xuất báo cáo Bước 5* / lần) + hai cột 3:2 biểu đồ E (cột chồng) và F (đường cộng dồn). Không loại nào có → `st.info` *"Chưa có lần chạy Bước 4 hay báo cáo Bước 5 nào có mốc giờ để vẽ."*
- `**Rà soát và sổ theo dõi theo mốc chụp hàng ngày**` + chú thích *"Rà soát và sổ theo dõi không có giờ, nên trang chụp mốc mỗi ngày khi mở (thư mục `tien_do/` của địa bàn) — đường bắt đầu từ ngày mốc đầu tiên."*
  - 0 mốc: *"Chưa có mốc nào — mốc đầu tiên được chụp khi mở trang lúc địa bàn đã có dữ liệu."*
  - 1 mốc: *"Mới có một mốc (dd/mm/yyyy): dòng đã kiểm X, đã thu GCN Y, hồ sơ đã OCR Z. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ."*
  - ≥ 2 mốc: biểu đồ G + chú thích *"Tăng trong tuần|tháng (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)"* + bảng **Kỳ** + 5 cột chỉ số (`TD.CHI_SO_MOC`, `tien_do.py:642`).

**Tab Mọi địa bàn** (`:151-152`, `_bang_dia_ban`): bảng **Địa bàn · Thửa Bước 1 · Hồ sơ quét · Đã OCR · Dòng đã kiểm · Thôn có báo cáo · Đã thu GCN (sổ) · Ngoài phân loại (HỒ SƠ OCR) · Cập nhật gần nhất**; rồi các cảnh báo `loi_db`.

**Biểu đồ** (Altair / Vega-Lite; màu chỉ đen – trắng – xám, `MAU_XAM` `:17`, `MAU_TRANG_THAI` `:18-20`; chú giải đặt dưới, không tiêu đề; tooltip 3 trường):

| | Loại | Trục phân loại (giữ thứ tự danh sách, không để thư viện xếp chữ cái) | Trục số | Chia màu |
|---|---|---|---|---|
| A | Cột chồng **ngang** | Nhóm (4 nhóm theo thứ tự bảng) | "Thửa" | Trạng thái: Có chủ `#0d0d0d`, Đã quy chủ `#6e6e6e`, Chưa quy chủ `#e0e0e0` |
| B | Cột chồng ngang | Thôn (thứ tự bảng, kể cả `(chưa gán thôn)`) | "Thửa" | Chưa quy chủ `#e0e0e0`, Đã thu GCN `#0d0d0d`, Đã nộp đơn ĐKĐĐ `#6e6e6e`, Còn thu hồ sơ / đơn `#bdbdbd` |
| C | Cột chồng ngang | Thôn có việc | "Hồ sơ quét" | Đã OCR `#0d0d0d`, Chưa OCR `#e0e0e0` (= max(0, hồ sơ − đã OCR)) |
| D | Cột chồng ngang | Thôn có việc | "Dòng rà soát" | Đã kiểm `#0d0d0d`, Loại bỏ `#a3a3a3`, Chưa kiểm `#e0e0e0` |
| E | Cột chồng **dọc** | Kỳ (`g['ky']`: mọi kỳ từ sự kiện đầu tới hôm nay, kể cả kỳ trống; nhãn `T45 · 02/11` hoặc `11/2026`; chữ trục nằm ngang) | "<nhãn> (<đơn vị>)" | Thôn — xếp không phân biệt hoa thường, màu xoay vòng `MAU_XAM` |
| F | Đường + điểm, màu `#0d0d0d` | Kỳ (cùng thứ tự E) | "Cộng dồn (<đơn vị>)" | — |
| G | Đường + điểm | Ngày (trục thời gian, nhãn `dd/mm`) | số | 5 chỉ số theo thứ tự `CHI_SO_MOC`, màu `MAU_XAM[:5]` |

Thứ tự loại của trục màu "Trạng thái" lấy theo thứ tự khóa của `MAU_TRANG_THAI`, lọc còn loại có trong dữ liệu (`:51-53`). Cao: cột ngang `max(220, 28 × số hàng)` px, còn lại 260 px; rộng hết cột. Đủ dữ liệu thì trang có 2 + 2 + 2×2 = 8 biểu đồ (+1 khi có ≥ 2 mốc).

## 4. Trạng thái

| Hiện tại | Nội dung | Mô hình mới |
|---|---|---|
| `st.cache_data` `_tinh(dia_ban, dau_vet)` (`:30-33`), `max_entries=8` | Khóa = địa bàn + `TD.dau_vet`: bộ `(đường dẫn, mtime)` của sổ, `dau_vao/ho_so_quet`, `thon.json`, `bao_cao_ocr/`, `dot/`, và với từng phiên: thư mục phiên, `tong_ket.json`, `manifest.json`, `ra_soat.xlsx`, `bao_cao/`, `log/`, `phan_loai/PHAN_LOAI_DAT.xlsx` (`tien_do.py:665-678` — vài chục `stat`, không đọc file). Vô hiệu khi mtime đổi; nút ↻ xóa hết; `app.py:174-175` xóa mọi `cache_data` khi mã đổi | Nhớ đệm **phía máy chủ** cùng khóa (dùng lại `dau_vet`), cấp tiến trình; tham số `lam_moi` để bỏ nhớ |
| `st.session_state['td_moc_<địa bàn>_<YYYYMMDD>']` (`:102-106`) | Đã chụp mốc hôm nay cho địa bàn đó trong **phiên trình duyệt** này | Trạng thái máy chủ (xem câu hỏi mở mục 13): "đã chụp mốc ngày N cho địa bàn X" — hoặc trình duyệt gọi một lần mỗi ngày |
| `st.session_state['td_ky']` | `'tuan'` / `'thang'` | Trạng thái trình duyệt → tham số `ky` của API |
| `config.DIA_BAN` (biến cấp tiến trình) | Địa bàn "đang chọn" | Tham số `dia_ban` của API (lõi `tien_do` đã nhận địa bàn tường minh) |
| `TD.doc_moc(...)` (`:273`) | Đọc lại `tien_do/moc_*.json` mỗi lượt vẽ, không nhớ | Đọc trong endpoint theo thời gian |

**Những thứ `dau_vet` không bắt được** (vì vậy mới có nút ↻): quy chủ còn nằm trong `ban_do/nhat_ky_quy_chu.xlsx` chưa ghi vào file Bước 1; thư mục hồ sơ thêm *bên trong* thư mục thôn (mtime của `ho_so_quet/` chỉ đổi khi thêm / bớt thư mục thôn).

**Lệch ý định ↔ mã (đọc mã, chưa chạy):** nút ↻ gọi `_tinh.clear()` ở dòng `:112-113`, **sau** khi lượt đó đã lấy số liệu từ nhớ đệm ở `:95-100`, và không `st.rerun()` — nên khi `dau_vet` không đổi, lượt bấm ↻ vẫn vẽ số cũ, lượt tương tác kế tiếp mới ra số mới. Test hiện có không bắt được (nó sửa file trước khi bấm nên `dau_vet` đã đổi). Bản mới: bấm ↻ = gọi API với `lam_moi` và hiện số mới ngay (đúng tooltip).

## 5. Thao tác → hàm → API

| Hành động của người dùng | Hàm Python đang gọi (file:dòng) | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| Mở trang: bảng mọi địa bàn | `config.liet_ke_dia_ban` (`scripts/config.py:112`); `TD.dau_vet` (`tien_do.py:665`); `TD.tinh` (`:493`) cho từng địa bàn | **Đọc** của mỗi địa bàn: `thon.json`; `dau_vao/ho_so_quet/<thôn>/*`; `dot/<phiên>/{phan_loai/PHAN_LOAI_DAT.xlsx, phan_loai/phan_loai.json, tong_ket.json, manifest.json, ra_soat.xlsx, ho_so/, bao_cao/*.xlsx, log/*_kiem.json}`; `theo_doi/THEO_DOI_GCN.xlsx` (sheet THEO DÕI + HỒ SƠ OCR); `ban_do/nhat_ky_quy_chu.xlsx`; `bao_cao_ocr/*.xlsx` + `log/`; `data/cau_hinh.json` (tên có dấu) | `GET /api/tien-do/tong-quan[?lam_moi=1]` → `{dia_ban: [{ma, ten, co_du_lieu, co_so, tong{…}, thua_buoc1_chu, cap_nhat}], loi: [{dia_ban, cau}]}` |
| Xem địa bàn đang chọn (ô số, thanh, tab 1–2) | như trên (`TD.tinh` một địa bàn) | như trên | `GET /api/tien-do/dia-ban?dia_ban=<tinh/xa>[&lam_moi=1]` → `{ten, co_du_lieu, co_so, tong, phan_loai{nhom[], tong}, theo_thon_to[{thon, so_thua, con_quy_chu, da_thu_gcn, da_nop_don, con_ho_so, to_2_cap, to_3_cap}], thon[{…, bao_cao_gan_nhat, ocr_gan_nhat, viec}], phien[], bao_cao_gom[]}` (giờ đã đổi `gio_may`, chuỗi tờ đã ghép) |
| Chụp mốc hôm nay (tự động khi mở trang) | `TD.chup_moc(kq)` (`tien_do.py:605`), gọi ở `9_tien_do.py:101-106` | **Ghi** `data/<địa bàn>/tien_do/moc_<YYYY-MM-DD>.json` (cùng ngày ghi đè) | `POST /api/tien-do/moc` (không thân: mọi địa bàn có dữ liệu) → `{da_chup: [địa bàn…]}`; hoặc máy chủ tự làm (câu hỏi mở) |
| Bấm ↻ | `_tinh.clear()` (`9_tien_do.py:112-113`) | — | `lam_moi=1` trên hai `GET` trên |
| Chọn Tuần / Tháng | `TD.gom(su_kien, loai, ky)` (`tien_do.py:578`) cho `ocr`, `bao_cao`; `TD.doc_moc` (`:628`), `TD.chuoi_moc` (`:646`) | **Đọc** `tien_do/moc_*.json` | `GET /api/tien-do/theo-thoi-gian?dia_ban=…&ky=tuan\|thang` → `{su_kien: [{loai, nhan, don_vi, ky[], thon[], bang[{ky, thon, so}], cong_don[[ky, tong]]}], moc: {so_moc, moc_dau{ngay, da_kiem, da_thu_gcn, da_ocr}, ngay[], tang_theo_ky[]}}` |
| Chuyển tab, mở / gập khối | — (Streamlit vẽ sẵn cả 4 tab mỗi lượt) | — | Không cần API |

Kết quả `TD.tinh` chứa kiểu không phải JSON: `datetime` (`luc`, `cap_nhat`, `ocr_luc`, `ra_soat_luc`, cặp `lan_chay`), `Path` (`bao_cao[].file`), `date` (mốc) — lớp API phải chuyển (giờ → chuỗi `gio_may`, file → tên file).

## 6. Việc chạy lâu / chạy nền

- Không có việc qua `JobRunner`, không `st.fragment`, **không tự làm mới định kỳ**.
- Việc lâu duy nhất là tính số liệu, chạy đồng bộ trong lượt vẽ: địa bàn lớn (Cẩm Lý, sổ 28 nghìn dòng) lần đầu ≈ 6 giây (`docs/giao-dien.md:425`; riêng đọc sổ ≈ 3 giây — docstring `tien_do.py:99-100`); trang tính **mọi** địa bàn rồi mới vẽ gì đó.
- Bản mới: endpoint đồng bộ chạy trong threadpool + nhớ đệm theo `dau_vet`; nên cho trình duyệt tải địa bàn đang chọn trước, bảng *Mọi địa bàn* tải sau (hoặc từng địa bàn) để một địa bàn lớn không chặn cả trang. Không cần hủy.

## 7. Khác biệt theo chế độ

| Chế độ | Hành vi |
|---|---|
| Kho Drive (`paths.tren_kho()`) | Chỉ một `st.info` (mục 3.0), dừng; không gọi kho |
| `BAN_PHAT_HANH` | Trang vẫn có trên thanh bên; nhưng bản phát hành mặc định chế độ kho (`scripts/kho/__init__.py:54-64`) nên người dùng bản đóng gói thường chỉ thấy lời nhắc |
| Máy quản trị / thành viên | Không phân biệt |
| Đang có việc chạy (`runner.is_running`) | Trang không khóa gì, không hiện gì riêng. Phiên Bước 4 đang chạy được nhận biết bằng **thiếu `tong_ket.json`** (`tien_do.py:408`), không phải bằng runner → cột *Xong lúc* có "(đang chạy)", câu việc *"Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR."* |
| Chưa chọn địa bàn | `app.py:640-645` chặn trước khi vào trang (dù bảng mọi địa bàn không cần địa bàn) |

## 8. Chỗ đang phải lách Streamlit

- **CSS chèn tay** để ô bảng thôn xuống dòng: `st.html('<style>.st-key-td_bang_thon [data-testid="stTable"] :is(td, th) { white-space: normal; }</style>')` (`:188`) + `st.table` thay `st.dataframe` vì dãy tờ dài làm bảng phải kéo ngang. Vue: bảng thường, ô tự xuống dòng. **Giữ:** bảng rộng cả trang, đủ dòng, không cuộn ngang, cột số trước cột tờ.
- **Nút chỉ biểu tượng** bằng `st.button('', icon=…)` + tooltip. Giữ: biểu tượng ↻, tooltip.
- **Tab vẽ eager**: mã của cả 4 tab chạy mỗi lượt. Vue: chỉ tải dữ liệu tab *Theo thời gian* khi mở / khi đổi kỳ.
- **`st.stop()`** để cắt trang ở trạng thái rỗng / chế độ kho → điều kiện hiển thị bình thường.
- **`segmented_control` có thể bị bỏ chọn** (trả `None`) → mã phải `or 'tuan'`. Vue: nút gạt luôn có một lựa chọn.
- **Khóa nhớ đệm tính lại mỗi lượt vẽ** (`dau_vet` cho mọi địa bàn mỗi rerun) và **session_state làm cờ "một lần mỗi ngày"**.
- **Màu / thứ tự biểu đồ đặt tay** để Vega không xếp theo chữ cái (`sort=thu_tu`, `scale=domain/range`). **Giữ:** thứ tự thôn / nhóm / kỳ đúng như bảng, kỳ trống vẫn có trên trục, tông đen – trắng – xám.
- Kiểu hiện số đang do Streamlit quyết: bảng `st.dataframe` tự định dạng cột số (mặc định có dấu ngăn nghìn kiểu en-US), còn `st.metric` in số trần (`28631`) — đây là theo hiểu biết về Streamlit, chưa chạy để xác nhận; bản mới cần chốt **một** kiểu số (trang Báo cáo ngày dùng `28.631`).

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

1. Chỉ chế độ máy; chế độ kho không được đọc gì trên kho.
2. Trang không ghi gì ngoài mốc; mốc chỉ ghi khi địa bàn `co_du_lieu`, mỗi ngày mỗi địa bàn (hiện: mỗi phiên trình duyệt một lần, cùng ngày ghi đè); lỗi ghi (ổ chỉ đọc) bỏ qua, trang vẫn hiện số (`tien_do.py:619-625`). Địa bàn trống không tạo thư mục `tien_do/` (test canh).
3. Một địa bàn tính lỗi không làm hỏng các địa bàn khác: bắt `(OSError, ValueError, TypeError, KeyError)`, báo *"Không tính được tiến độ của …"*.
4. Câu **Việc tiếp theo** (`viec_tiep_theo`, `tien_do.py:427-449`) là tiếng Việt trỏ **tên trang**, không lệnh, không `.py`, không `python` (test canh) — giữ nguyên từng câu.
5. Định nghĩa số liệu (ở lõi, nhưng nhãn / chú thích trên trang phải khớp): Thửa Bước 1 **tính cả UBND** (`_thua_buoc1`, `:370`); *có chủ* = Đất ở + NN có chủ; *cần quy chủ* = phần còn lại; *đã quy chủ* = thửa cần quy chủ có tên ở *Thông tin chủ* / *Tên chủ* (trống, `#N/A`, `Vắng chủ` không tính — `KHONG_CHU` `:184`; nhật ký quy chủ phủ lên); *Đã thu GCN (sổ)* chỉ sheet THEO DÕI, sheet HỒ SƠ OCR **tính riêng, không cộng vào mẫu số**; phiên đơn ĐKĐĐ (`ddk_`) không cộng vào hồ sơ GCN.
6. Biểu đồ theo kỳ **bỏ loại `phan_loai`** (người dùng chốt 09/11/2026) dù lõi vẫn trả.
7. Mỗi lần xuất báo cáo Bước 5 tính 1 (không cộng dòng); báo cáo gom ghi thôn `(cả xã)`; phiên đơn ghi `<thôn> (đơn)`.
8. Không lộ đường dẫn code / lệnh ở bất kỳ câu nào; lỗi qua `thong_bao.cau_loi`.

## 10. Test hiện có

| File | Số test liên quan | Canh gì | Sang bản mới |
|---|---|---|---|
| `tests/test_tien_do.py` | 6 (`test_dem_trang_thai_va_so`, `test_cac_phien_va_theo_thon`, `test_viec_tiep_theo`, `test_tinh_va_tong_quan`, `test_su_kien_gom_tuan_thang`, `test_chup_moc_va_chuoi`) | Toàn bộ lõi `tien_do` trên cây dữ liệu giả | **Giữ nguyên** (không dính Streamlit) |
| `tests/test_ui_pages.py::test_trang_tien_do_so_lieu_bieu_do_va_moc` (`:900`) | 1 | Bảng mọi địa bàn (từng ô), 6 ô số + delta, 4 thanh (`'Quy chủ: 13/40 (32 %)'` …), nhãn 4 tab, bảng thôn + tờ 2 / 3 cấp, bảng Phân loại + Tổng, câu việc không lộ lệnh, tiêu đề biểu đồ theo kỳ (không còn *Thửa phân loại Bước 1*), số biểu đồ = 8, đổi Tháng không lỗi, mốc chụp một lần, ↻ ra số mới | **Chuyển thành test API**: mọi con số / chuỗi → khẳng định trên JSON của 3 endpoint. Bỏ: đếm `vega_lite_chart`, đọc theo thứ tự cây tab (`at.dataframe[3]`), `at.table[0]` |
| `tests/test_ui_pages.py::test_pages_render_on_empty_project` (`:79-82`) | 1 (một phần) | Địa bàn trống: có dòng "chưa có dữ liệu", `st.info` "chưa có kết quả bước nào", không ô số, **không tạo `tien_do/`** | Test API: `co_du_lieu=false`, `POST moc` không ghi gì |
| `tests/test_thon.py::test_to_ban_do_cua_thon`, `test_hop_sua_thon_co_cot_to_ban_do` | 2 (gián tiếp) | `thon.json` `to_ban_do` — nguồn của bảng theo thôn | Thuộc phần thanh bên |

Cần thêm ở bản mới: test cho các hàm tách từ view (mục 2), test `lam_moi`, test làm tròn phần trăm.

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục **7b** (`:417-428`): thay `st.metric` / `st.progress` / `st.tabs` / `st.table` / `st.cache_data` / AppTest bằng mô tả API + thành phần Vue; mục 1 (`:33-34`, điều hướng, biểu tượng) và mục 10 (nạp lại code).
- `docs/HUONG_DAN_SU_DUNG.md` dòng bảng **Tiến độ** (`:50`), `:340`, `:503` (câu Hỏi đáp trỏ trang Tiến độ — sửa thì sửa cả `HOI_DAP`).
- `README.md`: `:19` (hàng Tiến độ), `:22` và `:106` (Streamlit, 11 trang), `:84` (cây `ui/`), `:120` (số test, AppTest).
- `docs/kien-truc.md`, `docs/bao-tri.md` (bảng thành phần, quy ước sửa giao diện).
- **Lệch tài liệu ↔ mã đang có (ghi theo mã):** (1) `HUONG_DAN_SU_DUNG.md:50` nói biểu đồ Tuần / Tháng có cả *thửa Bước 1* — mã đã bỏ (`9_tien_do.py:252-253`); (2) `docs/giao-dien.md:422` gọi hộp *✎ Sửa danh sách*, câu trên trang là *✎ Danh sách* (`9_tien_do.py:184`); (3) docstring test nói "năm ô số", mã có sáu.

## 12. Thành phần dùng chung trang cần nền móng cung cấp

- Ô số (giá trị + dòng phụ có màu đỏ / xám + tooltip); thanh tiến độ có chữ + chú thích.
- Bảng dữ liệu chỉ đọc (ẩn cột thứ tự, rộng hết khung, cuộn dọc; biến thể "tĩnh, ô xuống dòng, đủ dòng").
- Tab; khối gập (mở sẵn / đóng sẵn); hộp `info` / `warning`; chú thích nhỏ; nút gạt hai lựa chọn; nút biểu tượng có tooltip.
- **Biểu đồ**: cột chồng ngang / dọc và đường + điểm, giữ thứ tự phân loại do dữ liệu quy định, bảng màu xám, chú giải dưới, tooltip, trục thời gian.
- Lớp nhớ đệm máy chủ khóa theo "dấu vết mtime" + tham số `lam_moi`.
- Khuôn trả lỗi API đã qua `thong_bao.cau_loi`; hàm định dạng giờ `gio_may`; hàm phần trăm làm tròn kiểu Python.
- Cổng trang dùng chung (chưa chọn địa bàn / chế độ kho).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

- **Độ lớn: M.** Lõi dùng lại nguyên và đã có test; việc chính là lớp chuyển JSON (kèm ~8 hàm tách từ view), 7 kiểu biểu đồ (8–9 biểu đồ), 6 bảng, 6 ô số, 4 thanh. Không ghi dữ liệu nghiệp vụ, không việc nền.
- **Thứ tự đề xuất:** (1) endpoint `dia-ban` + ô số + thanh; (2) tab Quy chủ, tab OCR; (3) `tong-quan`; (4) `theo-thoi-gian` + mốc.
- **Rủi ro:** (a) thư viện biểu đồ mới vẽ khác (thứ tự chồng, màu, trục kỳ); (b) `GET` có tác dụng phụ (chụp mốc) — dễ rơi mất khi chuyển; hiện mốc chỉ có vào ngày có người mở trang; (c) tính mọi địa bàn chậm làm trang trắng lâu; (d) làm tròn phần trăm lệch 1 %; (e) `scripts/bao_cao_ngay.py` nhập `ui/core/tien_do` qua `sys.path`.
- **Câu hỏi mở:** (1) Biểu đồ: dùng thư viện nào — hay giữ Altair ở máy chủ, trả đặc tả Vega-Lite cho trình duyệt vẽ (giống hệt hiện tại, nhưng phải khai `altair` trong `requirements.txt` vì hiện đi kèm Streamlit)? (2) Chụp mốc: giữ "khi mở trang" (ai gọi: trình duyệt `POST` hay máy chủ tự làm lần tính đầu mỗi ngày), hay chuyển sang hẹn giờ ở máy chủ để ngày không ai mở vẫn có mốc? (3) Trang này có cần địa bàn đã chọn không (bảng mọi địa bàn không cần)? (4) Kiểu hiện số (28631 / 28.631)? (5) Sửa luôn lỗi ↻ chậm một lượt (mục 4) — coi là sửa lỗi hay giữ nguyên hành vi?

# Trang Báo cáo ngày — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Người vận hành (và máy quản trị theo lịch) dùng để có file Excel **BÁO CÁO HẰNG NGÀY** gửi xã / phường: file tự tạo theo mẫu trong code (sheet BÁO CÁO TỔNG + mỗi thôn / TDP một sheet, mỗi ngày một dòng); bấm **▶ Cập nhật hôm nay** để ghi số phát sinh trong ngày của từng thôn; trang hiện số lũy kế đọc từ file, lần cập nhật gần nhất, bảng tính thử và nút tải file. Chỉ chế độ máy.

## 2. File nguồn

| File | Dòng | Vai trò | Sang mô hình mới |
|---|---|---|---|
| `ui/views/7_bao_cao_ngay.py` | 206 | Trang Streamlit | Viết lại + tách logic bên dưới |
| `scripts/bao_cao_ngay.py` | 702 | Toàn bộ nghiệp vụ: `tao_mau` `:130`, `doc_tong_hop` `:327`, lớp `NguonMay` `:355` (`danh_sach_thon` `:369`, `co_bao_cao` `:417`, `doc_bao_cao` `:420`, `tao_bao_cao` `:423`, `_ghi` `:438`, `doc_tom_tat` `:453`), `so_lieu_thon` `:470`, `so_lieu_hien_tai` `:517`, `kiem_tinh_lai` `:539`, `chay` `:568`, `main` `:666` (cờ `--dia-ban`, `--khong-tinh-lai`, `--lich`, `--cai-lich`, `--go-lich`, `--gio`) | **Dùng lại nguyên**: máy chủ nhập module (`paths.load_script('bao_cao_ngay.py')`, `ui/core/paths.py:26`) để đọc; việc ghi vẫn chạy script như tiến trình con |
| `ui/core/runner.py` | 153 | `JobRunner` | Dùng lại (nền móng bọc thành API việc) |
| `ui/core/tien_trinh.py` | 229 | Trang dùng `gio_may` `:98`; `SCRIPT_BUOC['bao_cao_ngay'] = None` `:35` (để trang Chạy bước biết đây không phải bước) | Dùng lại |
| `ui/core/tien_do.py` | — | `dem_phan_loai`, `dem_so_theo_doi` — script gọi qua `_tien_do()` (`bao_cao_ngay.py:72`) | Dùng lại |

**Logic đang nằm trong file trang, phải tách ra hàm thuần:**
- Trình tự cổng (`7_bao_cao_ngay.py:26-52`): chế độ kho → danh sách thôn → chưa có file thì tạo.
- Tổng hợp (`:111-114`): tổng từng cột qua các thôn; `con = max(0, cần − đã)`; **mục tiêu = ô B3, trống thì tổng C4 các thôn**.
- Dòng bảng tổng hợp + dòng `TỔNG CỘNG` (`:123-132`); dòng theo ngày có **lũy kế cộng dồn** tính ở trang (`:140-148`) — openpyxl không tính công thức nên trang tự cộng.
- `_ty_le` (`:100-101`): `"p %"`, mẫu số 0 → `"—"`; định dạng số `f'{n:,}'.replace(',', '.')` (dấu chấm ngăn nghìn).
- Ghép dòng *Lần cập nhật gần nhất* và bảng của nó (`:164-177`); ánh xạ cột `COT` (`:19`).
- Điều kiện hiện kết quả việc vừa chạy (`:87-91`).

## 3. Bố cục và thành phần, từ trên xuống

1. **Chú thích đầu trang** (`:21-24`, giữ nguyên văn): *"File **BÁO CÁO HẰNG NGÀY** của địa bàn tự tạo theo mẫu (sheet BÁO CÁO TỔNG + mỗi thôn / TDP một sheet, mỗi ngày một dòng). Mỗi lần **▶ Cập nhật hôm nay** ghi số phát sinh trong ngày của từng thôn, tính như trang Tiến độ (thửa thuộc thôn theo tờ bản đồ): *đơn ĐKĐĐ* và *đã thu thập* theo sổ theo dõi, *cần quy chủ* / *đã quy chủ* theo Bước 1 và quy chủ trên bản đồ. Ô *Tổng số hồ sơ* (C4) và cột *Không sử dụng* sửa tay trong file."*
2. **Cổng** — mỗi cái hiện một hộp rồi dừng trang:
   - chế độ kho → `info`: *"Trang Báo cáo ngày hiện chỉ đọc dữ liệu trên máy (chế độ máy) — như trang Tiến độ. Chế độ kho Drive chưa hỗ trợ: dùng trên máy quản trị hoặc máy đã kéo dữ liệu về."*
   - không đọc được danh sách thôn → `error`: *"Không đọc được file báo cáo: {câu lỗi}"*
   - chưa có thôn → `warning`: *"Chưa có thôn / TDP nào trong thon.json của địa bàn — khai danh sách thôn (và tờ bản đồ của từng thôn) ở thanh bên (✎ Danh sách) rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu."* (không nút nào, không tạo file)
   - có thôn, chưa có file → tạo ngay (chờ *"Đang tạo file báo cáo theo mẫu…"*) → `success`: *"Đã tạo file báo cáo theo mẫu BÁO CÁO HẰNG NGÀY: N thôn / TDP (A, B, …). Bấm **▶ Cập nhật hôm nay** để ghi dòng đầu tiên."*; tạo lỗi → `error` *"Không tạo được file báo cáo: {câu lỗi}"* rồi dừng.
3. **Hàng file** (`:55-58`, hai cột 4:1): chú thích *"File báo cáo: `<đường dẫn tương đối thư mục dự án>` — sửa dd/mm/yyyy HH:MM"* (mtime của file) · nút **⬇ Tải file báo cáo** (tải về tên `BAO_CAO_HANG_NGAY.xlsx`, kiểu xlsx; nội dung đọc lúc bấm).
4. **Khối cập nhật** (`:61-91`):
   - *Việc của trang đang chạy* (`running` và nhãn = `Báo cáo ngày`): hộp `info` *"Đang cập nhật báo cáo… (N phút M giây)"* + khối mã 30 dòng log cuối (trống: *"(chưa có log)"*) + nút bật hộp **⏹ Dừng** chứa cảnh báo *"Dừng giữa chừng: file báo cáo có thể chưa ghi số liệu hôm nay — bấm ▶ Cập nhật hôm nay lại sau."* và nút chính **Xác nhận dừng**.
   - *Ngược lại* (hai cột 1:3): nút chính **▶ Cập nhật hôm nay** — **khóa khi có bất kỳ việc nào đang chạy**; cạnh nút: *"Đang có việc khác chạy — chờ xong rồi cập nhật."* (khi bận) hoặc *"Máy quản trị có thể đặt lịch tự cập nhật 2 giờ/lần (xem Hướng dẫn)."*
   - *Việc gần nhất của runner là của trang và đã xong*: `success` *"Cập nhật xong sau {thời gian}."* (mã 0) hoặc `warning` *"Cập nhật dừng / có lỗi sau {thời gian}."*; khối gập **Log lần cập nhật** (mở sẵn khi lỗi) với 60 dòng log cuối (*"(không có log)"*).
5. **`#### Báo cáo tổng (lũy kế đến dòng ngày cuối)`** (`:104-152`; file hỏng → `error` *"Không đọc được file báo cáo ({câu lỗi}) — file hỏng hoặc đang được ghi: xóa file để tạo lại theo mẫu, hoặc tải lại trang (F5)."*, bỏ cả khối):
   - Sáu ô số: **Mục tiêu (tổng số thửa)** · **Đã thu thập** (dòng phụ `"p % mục tiêu"`) · **Đơn ĐKĐĐ** · **Cần quy chủ** · **Đã quy chủ** (dòng phụ `"p % cần quy chủ"`) · **Còn cần quy chủ**. Số có dấu chấm ngăn nghìn; mục tiêu trống → `—`.
   - Bảng mỗi thôn một dòng: **STT · Thôn / TDP · Tổng hồ sơ · Đã thu thập · Đơn ĐKĐĐ · Cần quy chủ · Đã quy chủ · Không sử dụng · Còn cần quy chủ · Tỷ lệ thu thập · Tỷ lệ quy chủ · Ngày cuối** + dòng **TỔNG CỘNG**.
   - File chưa có dòng ngày nào → chú thích *"File chưa có dòng ngày nào — bấm **▶ Cập nhật hôm nay**."*
   - Ô chọn **Theo ngày của thôn / TDP** (key `bcn_thon`, các lựa chọn = tên sheet thôn), cạnh ô: *"N dòng ngày, tổng số hồ sơ (C4): <số | chưa điền>"* hoặc *"Sheet chưa có dòng ngày nào."*
   - Bảng dòng ngày của thôn chọn, **mới nhất trên cùng**, cao tối đa 400 px: **Ngày · Đơn ĐKĐĐ (+) · Đã thu thập (+) · Cần quy chủ (+) · Đã quy chủ (+) · Không sử dụng · Lũy kế đơn · Lũy kế thu thập · Lũy kế cần quy chủ · Lũy kế đã quy chủ · Còn cần quy chủ**.
6. **Lần cập nhật gần nhất** (`:155-179`, đọc `bao_cao_ngay.json`):
   - chưa có file json → `info` *"Chưa cập nhật lần nào — bấm **▶ Cập nhật hôm nay**."*
   - json hỏng → `warning` *"Không đọc được bao_cao_ngay.json (file cụt / hỏng: …) — bảng lần cập nhật gần nhất không hiện; bấm **▶ Cập nhật hôm nay** để ghi lại."* (không được nói "Chưa cập nhật lần nào")
   - có: dòng `**Lần cập nhật gần nhất:** dd/mm/yyyy HH:MM — ngày dd/mm/yyyy — máy <tên máy>[ (<email>)]`; khối gập **Số ghi vào dòng hôm nay của lần đó** (đóng sẵn): bảng **Thôn / TDP · Dòng · Đơn ĐKĐĐ (+) · Đã thu thập (+) · Cần quy chủ (+) · Đã quy chủ (+) · Lũy kế đơn đkđđ · Lũy kế đã thu thập · Lũy kế cần quy chủ · Lũy kế đã quy chủ**; chú thích *"Chưa có số liệu, giữ nguyên: A, B"*; mỗi cảnh báo của lần chạy một hộp `warning`; `tinh_lai.loi` có → `error` *"Công thức lỗi sau khi điền: …"* (tối đa 5 mục).
7. **Khối gập `Số liệu hiện tại theo thôn / TDP (tính thử, chưa ghi vào file)`** (`:182-206`; mở sẵn khi chưa có lần cập nhật nào): nút **↻ Tính lại** (tooltip *"Tính lại bảng dưới từ kết quả Bước 1, sổ theo dõi và quy chủ trên bản đồ hiện có (bình thường nhớ 10 phút); không ghi vào file báo cáo"*); bảng **Thôn / TDP · Tổng (C4) · Đơn ĐKĐĐ · Đã thu thập · Cần quy chủ · Đã quy chủ · Còn cần quy chủ**; không thôn nào có số liệu → `warning` *"Chưa thôn nào có thửa Bước 1 hay dòng sổ theo dõi — chạy Bước 1 / Bước 2 ở trang Chạy bước Excel và gán tờ bản đồ cho từng thôn ở thanh bên (✎ Danh sách)."*; chú thích *"Chưa có số liệu: A, B"*; từng cảnh báo một hộp `warning`; lỗi tính → `error` *"Không tính được: {câu lỗi}"*.

Tiêu đề cột *"Lũy kế đơn đkđđ"* là do mã viết `f'Lũy kế {n.lower()}'` (`:170`) — chữ thường hóa cả "ĐKĐĐ"; khác với bảng theo ngày (*"Lũy kế đơn"*). Giữ hay sửa: người quyết.

## 4. Trạng thái

| Hiện tại | Nội dung | Mô hình mới |
|---|---|---|
| `JobRunner` (cấp tiến trình) | Việc đang chạy / việc gần nhất, nhãn `Báo cáo ngày`, log, `returncode`, `elapsed`. Kết quả "Cập nhật xong / dừng / có lỗi" hiện **mãi** cho tới khi runner chạy việc khác (kể cả sau F5, ở mọi tab) | Trạng thái tiến trình máy chủ, đọc qua API việc |
| `st.cache_data` `_doc(tep, mtime)` (`:95-97`), `max_entries=4` | Nội dung file đã phân tích; khóa = đường dẫn + mtime → file đổi là đọc lại | Nhớ đệm máy chủ cùng khóa (hoặc đọc thẳng — file nhỏ) |
| `st.cache_data` `_tinh(dia_ban, lan, _ng)` (`:183-185`), `ttl=600`, `max_entries=4` | Bảng tính thử; khóa = địa bàn + `runner.finished_count()` (việc nào xong cũng tính lại); `_ng` không vào khóa; **↻ Tính lại** xóa. Không tự biết khi file Bước 1 / sổ đổi ngoài việc của runner — chờ 10 phút hoặc bấm ↻ | Nhớ đệm máy chủ: khóa địa bàn + số việc đã xong, hạn 10 phút, tham số `lam_moi` |
| `st.session_state['bcn_thon']` | Thôn đang xem bảng theo ngày | Trạng thái trình duyệt |
| mtime file báo cáo (`:55`) | Dòng "sửa …" và khóa `_doc` | Trường `sua_luc` trong API |
| Dữ liệu chờ | Không có (trang không có form nhập) | — |

## 5. Thao tác → hàm → API

| Hành động của người dùng | Hàm Python đang gọi (file:dòng) | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| Mở trang | `paths.tren_kho()`; `BC.NguonMay(dia_ban)` (`bao_cao_ngay.py:355`); `danh_sach_thon` (`:369`); `co_bao_cao` (`:417`); `runner.status()`; `doc_tom_tat` (`:453`) | Đọc `thon.json`; `bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx` (tên sheet khi chưa có `thon.json`); `bao_cao_ngay/bao_cao_ngay.json` | `GET /api/bao-cao-ngay/trang-thai?dia_ban=…` → `{che_do_kho, thon[], co_file, tep, sua_luc, viec{dang_chay, cua_trang, nhan, thoi_gian, ket_qua}, tom_tat{luc, ngay, may, email, tdp{}, bo_qua[], canh_bao[], cong_thuc_loi[]} \| loi_tom_tat}` |
| (tự động) tạo file theo mẫu khi chưa có | `ng.tao_bao_cao(thon)` (`:423`) → `so_lieu_thon` (`:470`) → `tao_mau` (`:130`) → `_ghi` (`:438`) | Đọc file Bước 1 của các phiên, `ban_do/nhat_ky_quy_chu.xlsx`, sổ theo dõi; **ghi** `BAO_CAO_HANG_NGAY.xlsx` qua file tạm `…<pid>.tmp` rồi `os.replace` | `POST /api/bao-cao-ngay/tao-file {dia_ban}` → `{thon[]}`; 409 nếu đã có; 422 nếu chưa có thôn. Trình duyệt tự gọi khi `co_file=false` và có thôn (giữ hành vi "mở trang là có file") |
| Xem Báo cáo tổng + bảng theo ngày | `BC.doc_tong_hop(bytes)` (`:327`) + tổng hợp ở trang (`7_bao_cao_ngay.py:111-148`) | Đọc `BAO_CAO_HANG_NGAY.xlsx` | `GET /api/bao-cao-ngay/tong-hop?dia_ban=…` → `{muc_tieu, tong{…}, thon[{stt, thon, tong, thu_thap, don, can_quy_chu, da_quy_chu, khong_su_dung, con, ty_le_thu_thap, ty_le_quy_chu, ngay_cuoi, ngay[{ngay, +4 số, khong_su_dung, 4 lũy kế, con}]}]}` (đổi thôn xem không cần gọi lại) |
| ⬇ Tải file báo cáo | `ng.doc_bao_cao` (`:420`) | Đọc file | `GET /api/bao-cao-ngay/tai-file?dia_ban=…` → file xlsx, tên `BAO_CAO_HANG_NGAY.xlsx` |
| ▶ Cập nhật hôm nay | `runner.start('Báo cáo ngày', 'bao_cao_ngay.py', ['--dia-ban', dia_ban], extra_env={'GTDD_DIA_BAN': dia_ban})` (`7_bao_cao_ngay.py:79`; `runner.py:66`) → script `chay` (`bao_cao_ngay.py:568`) | Script **ghi** `BAO_CAO_HANG_NGAY.xlsx` + `bao_cao_ngay.json` (file tạm theo pid); log `data/_he_thong/log_giao_dien/<giờ>_bao_cao_ngay.log`; thư mục tạm LibreOffice khi tính thử | `POST /api/bao-cao-ngay/cap-nhat {dia_ban}` → 202 `{nhan}`; 409 kèm câu *"Đang chạy: …"* khi bận |
| Theo dõi lúc đang chạy | `runner.status()`, `runner.tail(30)` trong `st.fragment(run_every='3s')` (`:62-74`) | — | `GET /api/viec/trang-thai?dong=30` (dùng chung) |
| ⏹ Dừng → Xác nhận dừng | `runner.stop()` (`runner.py:107`) | — | `POST /api/viec/dung` (dùng chung) |
| Xem log lần vừa chạy | `runner.tail(60)` | — | `GET /api/viec/trang-thai?dong=60` |
| Mở khối tính thử / ↻ Tính lại | `BC.so_lieu_hien_tai(ng)` (`:517`) qua `_tinh`; `_tinh.clear()` | Đọc file báo cáo (tên sheet, ô C4), file Bước 1, nhật ký quy chủ, sổ theo dõi, `thon.json` | `GET /api/bao-cao-ngay/so-lieu-hien-tai?dia_ban=…[&lam_moi=1]` → `{tdp[{thon, tong, don, thu_thap, can_quy_chu, da_quy_chu, con}], bo_qua[], canh_bao[]}` |

## 6. Việc chạy lâu / chạy nền

- **Việc nền duy nhất:** nhãn `Báo cáo ngày`; lệnh `<python> -X utf8 scripts/bao_cao_ngay.py --dia-ban <tinh/xa>`, thư mục làm việc = gốc dự án, môi trường thêm `GTDD_DIA_BAN`, `PYTHONUNBUFFERED=1`, `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1` (`runner.py:76-80`). Trang **không** truyền `--khong-tinh-lai` (máy có LibreOffice thì script tính thử công thức trên bản sao — lâu hơn; máy không có thì chỉ cảnh báo trong log).
- **Tiến độ:** không có thanh phần trăm — chỉ thời gian đã chạy và 30 dòng log cuối; mỗi thôn script in một dòng `✓ <thôn> dòng N[ mới]: đơn ĐKĐĐ +a, thu thập +b, …`.
- **Tự làm mới:** `st.fragment(run_every='3s')` chỉ khi việc của trang đang chạy — làm mới hộp trạng thái + log + nút Dừng; việc xong → `st.rerun()` vẽ lại **cả trang** (bảng tổng hợp, lần cập nhật gần nhất, bảng tính thử theo `finished_count`). Bản mới: hỏi trạng thái định kỳ (hoặc kênh đẩy), khi `dang_chay` chuyển sai → tải lại `trang-thai`, `tong-hop`, `so-lieu-hien-tai`.
- **Hủy:** ⏹ Dừng → Xác nhận dừng → `taskkill /T /F` cả cây; log thêm `--- đã dừng theo yêu cầu ---`; trang báo *"Cập nhật dừng / có lỗi sau …"*. File ghi qua file tạm + `os.replace` nên dừng giữa chừng không để lại file dở.
- **Mã thoát 1 mà file vẫn đã ghi:** khi tính thử phát hiện công thức lỗi (`bao_cao_ngay.py:613-615`) → trang báo "dừng / có lỗi" **và** khối Lần cập nhật gần nhất báo *"Công thức lỗi sau khi điền"*.
- **Việc đồng bộ trong lượt vẽ** (bản mới thành lời gọi API có biểu tượng chờ): tạo file theo mẫu (đọc Bước 1 + sổ, vài giây ở địa bàn lớn), đọc file, tính thử.
- **Lịch 2 giờ/lần** nằm ngoài giao diện (`--cai-lich` / `--go-lich` / `--lich`, `bao_cao_ngay.py:626-696`); lượt lịch và nút bấm có thể chạy **cùng lúc** và đều phải xong mã 0 (file tạm theo pid — rà soát T4-107). Lượt lịch bỏ qua địa bàn chưa có file (không tự tạo).

## 7. Khác biệt theo chế độ

| Chế độ | Hành vi |
|---|---|
| Kho Drive | Một `info`, dừng: không nút, không bảng, **0 lời gọi kho** (có test trần lời gọi) |
| `BAN_PHAT_HANH` | Trang có trên thanh bên; bản phát hành mặc định chế độ kho → thường chỉ thấy lời nhắc |
| Máy quản trị / thành viên | Trang không phân biệt; chữ "máy quản trị" chỉ là lời nhắc đặt lịch |
| Việc **khác** đang chạy | Nút ▶ khóa + *"Đang có việc khác chạy — chờ xong rồi cập nhật."*; các khối đọc vẫn hiện |
| Việc **của trang** đang chạy | Khối theo dõi 3 giây + ⏹ Dừng; nút ▶ không hiện |
| Chưa chọn địa bàn | `app.py` chặn trước |
| Chưa có thôn | `warning`, dừng; không tạo file |
| Ở trang khác khi việc này chạy | Thanh bên: *"Đang chạy: Báo cáo ngày (…)"* (`app.py:216-221`); trang Chạy bước: *'Việc đang chạy / gần nhất là "Báo cáo ngày" — log ở trang [Báo cáo ngày](bao_cao_ngay).'* (`ui/trang/chay_buoc.py:730-735`) |

## 8. Chỗ đang phải lách Streamlit

- `st.fragment(run_every='3s')` + `st.rerun()` khi xong để vẽ lại cả trang → trạng thái phản ứng + hỏi định kỳ.
- **Hộp bật (popover) làm bước xác nhận** cho ⏹ Dừng (nhãn và hộp dùng chung với trang Chạy bước — rà soát T6-102). **Giữ:** bấm ⏹ Dừng chưa dừng; phải **Xác nhận dừng**; câu cảnh báo.
- `download_button` nhận **hàm** để chỉ đọc file lúc bấm; lỗi đọc thì Streamlit in chữ Anh cố định *"Failed to generate file for download"*. Bản mới: link tải thẳng, lỗi trả câu tiếng Việt.
- Chuỗi `st.stop()` nối tiếp làm cổng; tạo file **ngay trong lượt vẽ** (đọc trang mà ghi đĩa).
- Mẹo đối số gạch dưới `_ng` để Streamlit không băm đối tượng vào khóa nhớ đệm; `finished_count()` làm khóa vô hiệu.
- `expanded=` tính theo trạng thái (log mở khi lỗi; bảng tính thử mở khi chưa có lần cập nhật) — **giữ**.
- `st.metric` dùng "delta" (mũi tên xanh) để hiện phần trăm → chỉ cần dòng phụ.
- Chiều cao bảng tính tay `min(400, 38 + 35 × số dòng)`.
- **Giữ nguyên:** mới nhất trên cùng; dấu chấm ngăn nghìn; một kiểu ngày giờ `dd/mm/yyyy [HH:MM]` trên cả trang (T6-201); nhãn họ nút **▶ … / ⏹ Dừng / ↻ Tính lại / ⬇ Tải …** (`docs/bao-tri.md:64`).

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

1. Chỉ chế độ máy.
2. Chưa có thôn thì không tạo file, không có nút; có thôn mà chưa có file thì **tự tạo** (ô C4 / B3 điền sẵn số thửa Bước 1 nếu tính được; nhật ký quy chủ hỏng vẫn tạo, ô tổng để trống — `bao_cao_ngay.py:425-428`).
3. Một việc một lúc: nút khóa khi bận; `runner.start` từ chối → hiện câu *"Đang chạy: …"*, không vẽ lại mất câu.
4. Dừng phải xác nhận, kèm cảnh báo hậu quả.
5. Trang **không bao giờ** ghi ô C4, cột *Không sử dụng*, sheet BÁO CÁO TỔNG (người dùng sửa tay trong file); trang chỉ đọc, script chỉ ghi cột B–E của dòng hôm nay.
6. Phân biệt ba trạng thái của `bao_cao_ngay.json`: chưa có → "Chưa cập nhật lần nào"; hỏng → cảnh báo nêu tên file; có → hiện (T2-207 / T2-302).
7. File báo cáo hỏng / đang ghi → câu lỗi nêu cách xử lý (xóa file để tạo lại, hoặc F5); nhật ký quy chủ hỏng → *"Không tính được: …"* nêu sheet thiếu (T2-205b), các khối khác vẫn hiện.
8. Không in "mã thoát": chỉ *"xong"* / *"dừng / có lỗi"*.
9. Cảnh báo của script hiện nguyên văn (thửa ở tờ chưa gán thôn kèm dãy tờ; thôn chưa có sheet → "xóa file để tạo lại theo mẫu (dòng ngày đã ghi sẽ mất)"; số âm; có số liệu ở dòng sau ngày hôm nay…).
10. Tên file tải về cố định `BAO_CAO_HANG_NGAY.xlsx`; đường dẫn hiển thị là tương đối so với thư mục dự án (`paths.rel`).
11. File đang mở trong Excel → script báo trong log *"✗ <địa bàn>: không ghi được file báo cáo — đang mở trong Excel? Đóng rồi chạy lại"* (`bao_cao_ngay.py:644-646`).

## 10. Test hiện có

| File | Số test liên quan | Canh gì | Sang bản mới |
|---|---|---|---|
| `tests/test_bao_cao_ngay.py` | 9 | Script: ghép tên sheet, mẫu + công thức, số liệu theo tờ, điền ngày / chạy lại / số âm, CLI, lịch | **Giữ nguyên** |
| `tests/test_ui_pages.py::test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat` (`:842`) | 1 | Tự tạo file (câu success, tên sheet), ô số *Mục tiêu* = 4, lựa chọn thôn, bảng tính thử, nút ▶ gọi `runner.start('Báo cáo ngày', 'bao_cao_ngay.py', ['--dia-ban', 't/p'], {'GTDD_DIA_BAN': 't/p'})`, trang Chạy bước trỏ sang trang này, "Cập nhật xong sau", dòng ngày hôm nay | **Test API**: `tao-file`, `tong-hop`, `so-lieu-hien-tai`, `cap-nhat` (đúng lệnh), `trang-thai` sau khi chạy |
| `tests/test_ui_pages.py::test_pages_render_on_empty_project` (`:77-78`) | 1 (một phần) | Chưa có thôn: cảnh báo, không nút, **không tạo file** | Test API (`tao-file` → 422, không ghi) |
| `tests/test_giao_dien_kho.py::test_trang_bao_cao_ngay_che_do_kho_chi_loi_nhac` (`:660`) | 1 | Chế độ kho: lời nhắc, không nút / bảng | Test API: mọi endpoint từ chối ở chế độ kho |
| `tests/test_hieu_nang_kho_ui.py::test_moi_luot_ve_khong_goi_kho` (`:349`) | 1 (một phần) | Chế độ kho: 0 lời gọi Drive / Sheets | Giữ ý (đếm lời gọi quanh endpoint) |
| `tests/test_rs_ban_do.py` (`:1092-1151`) | 5 | T2-205b, T2-207 (×3), T2-302: json hỏng / chưa có / hợp lệ có `tinh_lai.loi`, nhật ký hỏng, không chữ "mã thoát" | **Test API** (trạng thái + câu) |
| `tests/test_rs_cac_buoc.py::TestC4aBaoCaoGio` (`:698`, `:711`) | 2 | T6-201 một kiểu ngày; T6-102 ⏹ Dừng qua hộp + **Xác nhận dừng**, nút **↻ Tính lại** có tooltip | T6-201 → test API (định dạng chuỗi); T6-102 → test thành phần Vue (phần đọc `proto.popover` là mẹo AppTest, bỏ) |
| `tests/test_rs_giao_dien.py::TestC6GiaoDien::test_a_…/test_b_…` (`:1728-1734`) | 2 | T8-210: `st.cache_data` cấp tiến trình không được rò số giữa hai địa bàn tạm trùng mã | Ý nghĩa chuyển thành: nhớ đệm máy chủ phải khóa theo gốc dữ liệu / xóa giữa các test. Bản thân test là mẹo Streamlit |
| `tests/test_rs_kho.py::test_T4_107_…` (`:1706`) | 1 | Lịch và nút chạy cùng lúc: cả hai mã 0, không còn `.tmp` | **Giữ nguyên** (cấp script) |

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục **7** (`:406-415`) — viết lại theo API / Vue; `docs/cac-buoc.md` mục 9 (`:457-495`) chỉ sửa câu trỏ giao diện.
- `docs/HUONG_DAN_SU_DUNG.md`: dòng bảng **Báo cáo ngày** (`:59`), mục *Báo cáo ngày cho xã / phường* (`:195-202`), `:109`, `:135`, bảng lỗi `:346-348`, `:362-363`, `:405`, câu `:635`.
- `ui/core/huong_dan.py`: đoạn **Báo cáo ngày** của mục 3b (`:115`), bảng lỗi mục 8 và các câu Hỏi đáp nhắc trang (phải khớp `HUONG_DAN_SU_DUNG.md`).
- `README.md`: `:18`, `:22`, `:105`, `:120`.
- **Lệch tài liệu ↔ mã đang có:** (1) `docs/giao-dien.md:409` và `docs/kho-drive.md:678` còn nhắc `kho_ui.tai_len_bao_cao_ngay` — hàm không còn trong `ui/core/kho_ui.py`; (2) câu Hỏi đáp *Gặp "Kho đã dùng …%"…* (`ui/core/huong_dan.py:545`, `HUONG_DAN_SU_DUNG.md:671`) và `docs/loi-thuong-gap.md:259` còn kể "mẫu báo cáo ngày" trong các nút tải lên kho — đã bỏ 09/11/2026; (3) `scripts/config.py:60` chú thích "mẫu 18 TDP" là mẫu cũ.

## 12. Thành phần dùng chung trang cần nền móng cung cấp

- **Khung chạy việc**: nút chạy (khóa khi bận + câu lý do), hộp đang chạy (nhãn, thời gian), khối log cuộn (N dòng cuối), ⏹ Dừng + hộp **Xác nhận dừng**, hộp kết quả (xong / dừng / có lỗi), khối gập log; hook theo dõi việc gọi lại khi việc xong.
- Tải file xuống (tên file tiếng Việt / cố định, lỗi tiếng Việt).
- Ô số, bảng chỉ đọc (cao tối đa, mới nhất trên), ô chọn, khối gập, hộp `info / warning / error / success`, chú thích.
- Nhớ đệm máy chủ có hạn + khóa theo `finished_count`; khuôn lỗi qua `thong_bao.cau_loi`; `gio_may`.
- Cổng trang (chế độ kho, chưa chọn địa bàn).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

- **Độ lớn: S** nếu khung chạy việc + tải file của nền móng đã có (**M** nếu trang này là nơi dựng chúng lần đầu). Nghiệp vụ nằm trọn trong script đã có test; trang là 4 endpoint đọc + 2 lệnh.
- **Đây là trang phù hợp nhất làm "trang mẫu"**: nhỏ nhưng có đủ mọi mẫu hình của cả ứng dụng — cổng theo chế độ, đọc file + nhớ đệm theo mtime, chạy script qua `JobRunner` có log / dừng / xác nhận, khóa khi việc khác chạy, tải file, ba mức thông báo, bảng + ô số — mà không dính kho Drive.
- **Thứ tự:** `trang-thai` + cổng → `tong-hop` → `tai-file` → `cap-nhat` + khung việc → `so-lieu-hien-tai`.
- **Rủi ro:** (a) tạo file trong lúc *đọc* trang — chuyển thành `POST` phải giữ "mở trang là có file"; hai tab cùng mở lúc chưa có file → hai lượt tạo (hiện cũng vậy; ghi qua file tạm nên không hỏng, nhưng nên khóa ở máy chủ); (b) kết quả việc gần nhất sống theo tiến trình máy chủ — khởi động lại là mất, cần nhất quán với nền móng; (c) bảng tính thử có thể cũ tới 10 phút; (d) cộng lũy kế ở máy chủ phải khớp công thức SUMIF trong file.
- **Câu hỏi mở:** (1) Tạo file: trình duyệt tự gọi `POST` khi mở trang, hay để máy chủ tạo trong `GET trang-thai` như hiện nay? (2) Có đưa nút **Cài lịch / Gỡ lịch** 2 giờ/lần lên trang không (hiện chỉ dòng lệnh; tab lịch ở Quản trị kho đã bỏ 09/11/2026)? (3) Sửa tiêu đề *"Lũy kế đơn đkđđ"*? (4) Câu *"(xem Hướng dẫn)"* có thành link sang trang Hỏi đáp không? (5) Giữ url `bao_cao_ngay`?

# Trang Hỏi đáp — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Trang tài liệu trong ứng dụng cho **mọi** người dùng (người quét, người vận hành, người kiểm; bản đóng gói không kèm `docs/` nên đây là tài liệu duy nhất họ có): 76 câu hỏi thường gặp chia 5 nhóm, có ô tìm không cần gõ dấu; bên dưới là *Hướng dẫn chi tiết* nghiệp vụ Scan OCR và rà soát (8 mục + mục kho 3b). Trang không đọc / ghi dữ liệu, mở được cả khi chưa chọn địa bàn và khi chế độ kho chưa đăng nhập.

## 2. File nguồn

| File | Dòng | Vai trò | Sang mô hình mới |
|---|---|---|---|
| `ui/views/6_huong_dan.py` | 41 | Trang: ô tìm, nhóm + khối gập, ô Mục, cắt mục | Viết lại |
| `ui/core/huong_dan.py` | 582 | **Nội dung + logic, thuần Python** (`re`, `unicodedata`): `MUC` `:14-25` (10 mục), `noi_dung(dia_ban, hoi_dap, quan_tri)` `:28-276` (Markdown mục 1–8, f-string chỉ chèn `{dia_ban}` `:58` và `{db}` `:61`), `HOI_DAP_MO_DAU` `:280`, `HOI_DAP` `:286-546` (76 bộ `(nhóm, câu hỏi, trả lời Markdown)`), `NHOM_HOI_DAP` `:548`, `CAU_QUAN_TRI` `:550` (4 câu), `_khong_dau` `:554`, `tim_hoi_dap` `:560`, `hoi_dap_theo_nhom` `:567`, `hoi_dap_markdown` `:573` | **Dùng lại nguyên** |
| `docs/HUONG_DAN_SU_DUNG.md` | 671 | Tài liệu người vận hành; mục 8 = Hỏi đáp | Giữ; xem quan hệ dưới |

**Logic trong file trang cần chuyển về hàm thuần / API:** cắt một mục của hướng dẫn bằng `md.split('\n## ')` + `part.startswith(<tiêu đề>)` (`6_huong_dan.py:36-39`) — nên thay bằng trả sẵn danh sách mục theo khóa `MUC`; `quan_tri = not config.BAN_PHAT_HANH` (`:11`); địa bàn ví dụ mặc định `'bac_ninh/viet_yen'` khi chưa chọn địa bàn (`:10`).

**Quan hệ với `docs/HUONG_DAN_SU_DUNG.md` — nội dung nào trùng:**

| Phần trong ứng dụng | Phần trong `HUONG_DAN_SU_DUNG.md` | Mức trùng | Ai canh |
|---|---|---|---|
| `HOI_DAP` (qua `hoi_dap_markdown()`): câu mở đầu + 5 nhóm `###` + 76 câu `**câu hỏi** trả lời` | Mục `## 8. Hỏi đáp` (`:473` tới hết file) | **Giống từng chữ** | `tests/test_ui_pages.py:112-114` |
| Mục `3b. Kho dữ liệu chung (Google Drive)` | Mục `## 2c. Kho dữ liệu chung (Google Drive) — chế độ kho` | Cùng tên mục; hai dòng `- **Đang chạy**: …` và `- **Chạy xong**: …` giống từng chữ; phần còn lại viết riêng | `test_ui_pages.py:99-101`; `test_tai_lieu_khop_ma.py:398` |
| Mục 1 / 3 / 4 / 5 / 6 / 7 / 8 của Hướng dẫn chi tiết | `## 1` + `## 5`; `## 3`; `### Bước 4 — OCR hồ sơ`; `### Rà soát kết quả OCR` (×2); `### Bước 5 — Xuất báo cáo`; `## 6. Khi gặp lỗi` | **Tương ứng, không giống chữ** (ứng dụng viết cho người quét / kiểm; tài liệu viết cho người vận hành, có dòng lệnh) | bảng `MUC_HUONG_DAN` `test_tai_lieu_khop_ma.py:384-395` |
| Mục 2 (đặt tên file) | Câu Hỏi đáp *Quét và đặt tên file thế nào?* | Tương ứng | như trên |
| Số liệu và câu chốt: thời gian OCR cả phiên "N–M giờ", "30 ô dữ liệu" của form, câu V/W, đánh số Bước 0–5 (không có Bước 6), các câu lỗi mới | Cùng số / cùng câu ở cả hai nơi | Buộc khớp | `test_tai_lieu_khop_ma.py:421-494`; `test_rs_giao_dien.py:1467`; `test_rs_ra_soat_ocr.py:1199` |
| Nhãn nút / ô / khối in đậm, in nghiêng trong cả hai | Nhãn thật trong `ui/` | Buộc có thật | `test_tai_lieu_khop_ma.py::test_nhan_tai_lieu_neu_co_trong_giao_dien` (`:293`) |

**Có dùng được một nguồn duy nhất không?**
- **Hỏi đáp: được, nên làm.** Đã là một nguồn về bản chất (`HOI_DAP`), chỉ còn bước chép tay sang tài liệu được test canh. Đề xuất: `HOI_DAP` là nguồn duy nhất, API phục vụ trang, và một lệnh nhỏ sinh lại mục 8 của `HUONG_DAN_SU_DUNG.md` từ `hoi_dap_markdown()` (test giữ nguyên làm chốt). **Không** đảo chiều (lấy `docs/` làm nguồn cho ứng dụng): bản đóng gói không chép `docs/` (`dong_goi/dong_goi.py:58`) và mã bị biên dịch, nên nội dung phải nằm trong module Python hoặc file dữ liệu đi kèm gói.
- **Hướng dẫn chi tiết (mục 1–8, 3b): không, nếu không biên tập lại nội dung.** Hai văn bản khác nhau có chủ ý (người đọc khác nhau, tài liệu có dòng lệnh và phần quản trị). Việc chuyển giao diện giữ nguyên hai bản + các test khớp; gộp là việc biên tập riêng, cần người quyết.

## 3. Bố cục và thành phần, từ trên xuống

1. Ô nhập **Tìm câu hỏi** (key `hd_tim`): chữ mờ *"Gõ vài chữ của câu hỏi hoặc câu trả lời, không cần dấu — ví dụ: ep chay lai, khoa, ban do"*; tooltip *"Lọc theo chữ trong câu hỏi và câu trả lời; không phân biệt hoa thường, có dấu hay không"*; giá trị được cắt khoảng trắng hai đầu.
2. Dòng chú thích: không tìm → câu mở đầu `HOI_DAP_MO_DAU` (`huong_dan.py:280-281`); đang tìm, có kết quả → *'N câu khớp "<chuỗi>"'*; không có → *'Không có câu nào khớp "<chuỗi>" — thử ít chữ hơn.'*
3. Với từng nhóm còn câu (đúng thứ tự `NHOM_HOI_DAP`: *Chung* (12 câu) · *Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)* (13) · *Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)* (30) · *Bản đồ* (5) · *Kho dữ liệu chung (Google Drive)* (16)): tiêu đề nhóm, rồi mỗi câu một **khối gập** nhãn = câu hỏi, thân = câu trả lời Markdown. **Đóng sẵn; đang tìm thì mọi câu khớp mở sẵn.** Nhóm không còn câu thì ẩn cả tiêu đề.
4. Đường kẻ ngang.
5. Khối gập **📖 Hướng dẫn chi tiết — nghiệp vụ Scan OCR và rà soát** (đóng sẵn):
   - Ô chọn **Mục** (key `hd_muc`; tooltip *'Chọn một mục để xem riêng, hoặc "Toàn bộ hướng dẫn" để xem hết'*): *Toàn bộ hướng dẫn* (mặc định) + 9 mục: *1. Quy trình một phiên · 2. Chuẩn bị: quét và đặt tên file · 3. Thư mục địa bàn và phiên · 3b. Kho dữ liệu chung (Google Drive) · 4. Chạy Bước 4 · 5. Rà soát kết quả OCR · 6. Quy tắc dữ liệu khi rà soát · 7. Xuất báo cáo và bàn giao · 8. Lỗi thường gặp*. Mục *9. Hỏi đáp* **không** có trong ô (đã vẽ ở trên).
   - Thân: Markdown của mục chọn (bắt đầu bằng `## <tiêu đề>`), hoặc toàn bộ.

Không có nút tải, không bảng dữ liệu, không biểu đồ, không hộp thoại.

**Markdown trong nội dung dùng:** bảng (GFM), đậm, nghiêng, mã trong dòng, khối mã (cây thư mục), danh sách gạch và đánh số, ký hiệu ✓ ⚠ ✗ ▶ ⏹ 🔴 🟢 🟡 …; không có HTML, không có `$`, không có link dạng `[chữ](url)`; có vài URL trần (`http://127.0.0.1:8501` ở `huong_dan.py:330`, `http://localhost:20128/dashboard` ở `:454`) mà Streamlit tự biến thành link — bộ hiển thị mới cần bật tự nhận link. Có nhiều **chữ giữ chỗ dạng `<…>`** (`<Mã hồ sơ>`, `<thôn>`, `<file>`, `<script>`…), đa số trong dấu `` ` `` nhưng có chỗ nằm trong chữ nghiêng (ví dụ `huong_dan.py:167`) → bộ hiển thị Markdown mới **phải tắt HTML thô** (như Streamlit), nếu không các chữ này biến mất.

## 4. Trạng thái

| Hiện tại | Mô hình mới |
|---|---|
| `st.session_state['hd_tim']` — chuỗi tìm | Trạng thái trình duyệt (có thể đưa lên tham số url để chia sẻ link) |
| `st.session_state['hd_muc']` — mục đang xem | Trạng thái trình duyệt |
| Nhớ đệm: không có (nội dung là hằng trong module; `nap_lai` nạp lại module khi file đổi) | Nội dung tĩnh theo phiên bản mã: tải một lần |
| `config.DIA_BAN` (chỉ để điền ví dụ đường dẫn mục 3) | Tham số `dia_ban` (tùy chọn) |
| `config.BAN_PHAT_HANH` (lọc câu quản trị) | Trạng thái máy chủ; **lọc ở máy chủ**, không gửi câu quản trị về trình duyệt của bản phát hành |

## 5. Thao tác → hàm → API

| Hành động của người dùng | Hàm Python đang gọi (file:dòng) | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| Mở trang | `huong_dan.tim_hoi_dap('', quan_tri)` (`huong_dan.py:560`); `hoi_dap_theo_nhom` (`:567`) | Không | `GET /api/hoi-dap/cau-hoi` → `{mo_dau, so_cau, nhom: [{ten, cau: [{cau_hoi, tra_loi}]}]}` (Markdown thô; đã lọc theo `BAN_PHAT_HANH`) |
| Gõ ô Tìm | `tim_hoi_dap(chuoi, quan_tri)` → `_khong_dau` (`:554`) | Không | `GET /api/hoi-dap/cau-hoi?tim=<chuỗi>` (cùng dạng trả về) — hoặc lọc tại trình duyệt trên dữ liệu đã tải bằng đúng thuật toán (mục 9.2); máy chủ vẫn giữ làm chuẩn có test |
| Mở khối Hướng dẫn chi tiết / chọn Mục | `huong_dan.noi_dung(dia_ban, hoi_dap=False, quan_tri=…)` (`:28`); cắt mục (`6_huong_dan.py:34-41`) | Không | `GET /api/hoi-dap/huong-dan[?dia_ban=…]` → `{muc: [{khoa, tieu_de, markdown}]}` (9 mục; "Toàn bộ" = nối lại ở trình duyệt) |

## 6. Việc chạy lâu / chạy nền

Không có: không việc nền, không log, không tự làm mới. Lọc 76 câu là tức thì.

## 7. Khác biệt theo chế độ

| Chế độ | Hành vi |
|---|---|
| Kho Drive, **chưa đăng nhập** | Trang **vẫn mở** (ngoại lệ ở `app.py:630`, `:635`) — để người dùng đọc cách đăng nhập. Trang không gọi kho |
| Chưa chọn địa bàn | Trang **vẫn mở** (`app.py:640`); ví dụ đường dẫn dùng `bac_ninh/viet_yen` |
| `BAN_PHAT_HANH` | `quan_tri=False`: ẩn 4 câu trong `CAU_QUAN_TRI` (*Máy quản trị là máy nào, tạo địa bàn mới thế nào? · Trang Quản trị kho là gì, ai thấy? · Thêm hay bớt một người làm thế nào? · Việc nền của máy quản trị là gì, kiểm tra nó có chạy không ở đâu?*) → còn 72 câu; bỏ đoạn `**Máy quản trị — trang Quản trị kho** …` của mục 3b (`huong_dan.py:272-273`, cắt bằng biểu thức chính quy theo dòng) |
| Máy quản trị / thành viên | Không phân biệt (chỉ theo bản mã nguồn hay bản đóng gói) |
| Đang có việc chạy | Không ảnh hưởng |
| Bản một trang (`CHI_RA_SOAT` / `CHI_DOI_TEN`) | Không có trang này |

## 8. Chỗ đang phải lách Streamlit

- **Ô Mục là danh sách thả xuống thay dải nút**: chín mục tên dài không vừa một hàng, `segmented_control` bị cắt ở mép phải và mục bị cắt không chọn lại được (28/10/2026, chú thích `6_huong_dan.py:29-30`). Vue làm mục lục bên cạnh / neo cuộn tự nhiên được — nhưng đó là thiết kế lại; tối thiểu giữ ô chọn + lựa chọn *Toàn bộ hướng dẫn*.
- **Cắt mục bằng xử lý chuỗi** (`split('\n## ')` + `startswith`) phụ thuộc mỗi mục có đúng một dòng `## <tiêu đề>` (test canh) → trả sẵn theo khóa.
- **Ô tìm của Streamlit chỉ lọc khi Enter / rời ô** → Vue lọc ngay khi gõ được; kết quả lọc phải giữ nguyên.
- `expanded=bool(tim)` để mở sẵn câu khớp — **giữ**.
- Tên file `6_huong_dan.py` giữ để url vẫn là `huong_dan` dù trang đã đổi tên thành Hỏi đáp — **giữ url cũ** (hoặc chuyển hướng).
- **Giữ nguyên:** thứ tự nhóm và thứ tự câu như `HOI_DAP`; nhãn nguyên văn; nội dung Markdown không sửa.

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

1. **Ẩn phần quản trị ở bản phát hành** (cả câu hỏi lẫn đoạn mục 3b); `CAU_QUAN_TRI` phải là tập con của các câu trong `HOI_DAP` (test canh — đổi chữ câu hỏi thì sửa cả tập này).
2. **Thuật toán tìm** (`huong_dan.py:554-564`): chuẩn hóa = chữ thường (`casefold`) → tách dấu NFD → bỏ mọi ký tự loại `Mn` → `đ` thành `d`; tách chuỗi tìm theo khoảng trắng; câu khớp khi **mọi** từ đều xuất hiện (dạng chuỗi con) trong `câu hỏi + ' ' + trả lời` đã chuẩn hóa; chuỗi trống → mọi câu. Từ không cần liền nhau.
3. Trang mở được khi chưa đăng nhập kho và chưa chọn địa bàn (mục 7) — cổng của ứng dụng mới phải giữ ngoại lệ này.
4. Nội dung không chứa dữ liệu cá nhân (ghi chú `huong_dan.py:285`) — giữ quy ước khi sửa nội dung.
5. Hỏi đáp trong ứng dụng ≡ mục 8 của `HUONG_DAN_SU_DUNG.md` (từng chữ); Hướng dẫn chi tiết khớp các điểm ở bảng mục 2.
6. Mục *9. Hỏi đáp* không lặp lại trong Hướng dẫn chi tiết (`hoi_dap=False`).

## 10. Test hiện có

| File | Số test liên quan | Canh gì | Sang bản mới |
|---|---|---|---|
| `tests/test_ui_core.py` (`:173`, `:181`) | 2 | `noi_dung` đủ mục; `tim_hoi_dap` không dấu, AND các từ, giữ thứ tự nhóm | **Giữ nguyên** |
| `tests/test_ui_pages.py::test_huong_dan_moi_muc_co_dung_mot_tieu_de` (`:85`) | 1 | Mỗi mục đúng một `## <tiêu đề>`; mục 3b đủ ý và không còn chế độ đã gỡ; **Hỏi đáp ≡ mục 8 tài liệu từng chữ**; `hoi_dap=False` | **Giữ nguyên** (thuần, tên file test đặt nhầm chỗ) |
| `tests/test_ui_pages.py::test_hoi_dap_trang_tim_nhom_va_huong_dan_chi_tiet` (`:119`) | 1 | Nhóm = tiêu đề; mỗi câu một khối gập đóng; tìm `ep chay lai` → đúng câu, mở sẵn, câu đếm; không khớp → câu báo; ô Mục: lựa chọn, mặc định, chuyển qua lại; không nút tải | Phần dữ liệu → **test API** (`cau-hoi?tim=`, `huong-dan`); phần đóng / mở, ô chọn → test thành phần Vue; đọc `proto.expanded` là mẹo AppTest (bỏ) |
| `tests/test_ui_pages.py::test_pages_render_on_empty_project` (`:74-76`) | 1 (một phần) | Trang vẽ được trên dự án trống | Test API |
| `tests/test_dong_goi.py::test_hoi_dap_ban_phat_hanh_an_phan_quan_tri` (`:78`), `test_chon_file` (`:17`) | 2 | Bản phát hành ẩn 4 câu + đoạn quản trị; trang Hỏi đáp có trong gói, `HUONG_DAN_SU_DUNG.md` không | **Giữ**; thêm test API "bản phát hành không trả câu quản trị" |
| `tests/test_tai_lieu_khop_ma.py` (`:293`, `:398`, `:421`, `:438`, `:454`, `:488`) | 6 | Nhãn tài liệu ↔ nhãn giao diện; mục tương ứng; tham chiếu "Hướng dẫn chi tiết mục N"; đánh số bước; số liệu; câu V/W | Giữ; **`_nhan_ui()` (`:181-219`) đọc nhãn bằng AST từ `ui/*.py`** — nhãn chuyển sang file Vue thì phải viết lại bộ trích nhãn (ảnh hưởng cả đội) |
| `tests/test_rs_giao_dien.py` (`:1384`, `:1467`), `tests/test_rs_ra_soat_ocr.py` (`:1199`) | 3 | Hai bản hướng dẫn cùng nêu thông báo / nhãn mới | **Giữ nguyên** |
| `tests/test_hieu_nang_kho_ui.py::test_thanh_ben_qua_han_tra_ban_cu_doc_lai_o_nen` (`:213`) | 1 | Dùng trang này làm "trang nhẹ" để đo thanh bên | Thuộc phần thanh bên |

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục **8** (`:430-437`) và mục 1 (`:37`, url `huong_dan`); `README.md:5`, `:137`.
- `docs/HUONG_DAN_SU_DUNG.md` dòng bảng **Hỏi đáp** (`:61`); mục 8 chỉ đổi khi `HOI_DAP` đổi (và ngược lại).
- `ui/core/huong_dan.py`: **toàn bộ nội dung mô tả giao diện** (thanh bên, nút, phím tắt, "tải lại trang F5"…) phải rà lại theo giao diện mới — khối lượng biên tập lớn, phụ thuộc kết quả của sáu phần còn lại; làm cuối cùng. Nội dung còn ghi cứng địa chỉ `http://127.0.0.1:8501` (cổng của Streamlit, `huong_dan.py:330`) — đổi cổng thì sửa.
- `CLAUDE.md` của dự án (đoạn "ui/core/huong_dan.py … phải khớp với docs/HUONG_DAN_SU_DUNG.md") nếu đổi sang cơ chế sinh tự động.
- **Lệch nội dung ↔ mã đang có:** câu *Trang Quản trị kho là gì, ai thấy?* (`huong_dan.py:524`, `HUONG_DAN_SU_DUNG.md:657`) nói "**Năm tab** … *Lịch báo cáo ngày*" — trang chỉ có bốn tab (tab đó bỏ 09/11/2026); câu `:545` còn nhắc "mẫu báo cáo ngày".

## 12. Thành phần dùng chung trang cần nền móng cung cấp

- **Bộ hiển thị Markdown**: bảng GFM, khối mã, mã trong dòng, danh sách; **tắt HTML thô**, có làm sạch; bảng rộng cuộn ngang trong khung.
- Khối gập (điều khiển mở / đóng theo trạng thái), ô nhập có chữ mờ + tooltip, ô chọn, tiêu đề nhóm, đường kẻ.
- Cổng trang có **danh sách ngoại lệ** (trang không cần đăng nhập kho / không cần địa bàn).
- Hàm bỏ dấu tiếng Việt dùng chung (nếu lọc tại trình duyệt).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

- **Độ lớn: S.** Hai endpoint chỉ đọc, không trạng thái máy chủ, logic đã thuần và có test.
- **Thứ tự:** làm **đầu tiên** để thử khung (định tuyến, cổng ngoại lệ, bộ hiển thị Markdown) — nhưng không phải trang mẫu điển hình (không dữ liệu, không việc nền).
- **Rủi ro:** (a) Markdown hiển thị khác Streamlit (bảng, chữ giữ chỗ `<…>`); (b) nội dung mô tả giao diện Streamlit trở nên sai sau khi đổi giao diện — lượng chữ lớn (≈ 580 dòng dài), có test khớp nhãn canh; (c) bộ trích nhãn `_nhan_ui()` gãy khi nhãn rời khỏi `ui/*.py`; (d) đóng gói: nội dung phải đi kèm gói, không phụ thuộc `docs/`.
- **Câu hỏi mở:** (1) Lọc ở máy chủ hay ở trình duyệt (lọc khi gõ)? (2) Có sinh tự động mục 8 của tài liệu từ `HOI_DAP` không? (3) Có gộp Hướng dẫn chi tiết với `HUONG_DAN_SU_DUNG.md` không (việc biên tập, ngoài phạm vi chuyển giao diện)? (4) Giữ url `huong_dan`? (5) Ai rà lại nội dung mô tả giao diện và khi nào?

# Trang Quản trị kho — đặc tả chuyển đổi (commit 958c9c2)

## 1. Mục đích trang và ai dùng

Chỉ **quản trị**, trên **máy quản trị**, ở **chế độ kho Drive**: làm bằng nút những việc trước đây phải gõ lệnh với token kho — duyệt yêu cầu địa bàn mới của thành viên, xem ai có quyền gì và thêm / bỏ người, theo dõi và chạy việc nền của kho (nhận sở hữu file, dung lượng, lịch Task Scheduler), xem và dọn khóa trên toàn kho, xem máy đang ở chế độ nào. Máy khác mở ra chỉ thấy lời nhắc. Tạo địa bàn mới không ở trang này (hộp **Thêm địa bàn** của thanh bên).

## 2. File nguồn

| File | Dòng | Vai trò | Sang mô hình mới |
|---|---|---|---|
| `ui/views/8_quan_tri_kho.py` | 291 | Trang: cổng, khối việc, 4 tab, hộp xác nhận, thông báo kết quả | Viết lại + tách logic bên dưới |
| `ui/core/quan_tri_kho.py` | 76 | Thuần Python: `NHAN` `:12` (3 nhãn việc), `COT_LICH` `:14`, `KET_QUA_LICH` `:15`, `lan_chay_cuoi` `:18`, `doc_lich` `:34` (gọi `schtasks /Query`), `mo_ta_lich` `:57`, `gom_cho_chuyen` `:68` | **Dùng lại nguyên** |
| `ui/core/kho_ui.py` | 1131 | Phần trang gọi: `tren_kho` `:70`, `doc_lai` `:112`, `lam_moi_sau_viec` `:131`, `ket_noi` `:254`, `la_quan_tri` `:330`, `ket_noi_quan_tri` `:340`, `tao_dia_ban` `:350`, `yeu_cau_dia_ban_cho_quan_tri` `:393`, `lam_yeu_cau_dia_ban` `:402`, `tu_choi_yeu_cau_dia_ban` `:416`, `quan_tri_tom_tat` `:1063`, `quan_tri_quyen` `:1088`, `them_nguoi` `:1095`, `thu_quyen` `:1104`, `don_khoa_het_han` `:1121`; bộ nhớ đệm `_nho_tam` `:208`, `lam_moi` `:100` | Dùng lại (các hàm này **không** dính Streamlit). Riêng `thanh_dung_luong(st, nhan, dl)` `:942` nhận module `st` → viết lại phần vẽ, giữ công thức chữ |
| `scripts/kho/chia_se.py` | 91 | `TEN_VAI` `:13`, `liet_ke_quyen` `:29`, `email_hop_le` `:36`, `cap_quyen` `:40`, `GOI_NGUOI_LAM` `:58`, `them_nguoi` `:61`, `thu_quyen` `:77` | Dùng lại |
| `scripts/kho/yeu_cau.py` | 168 | `ten_dia_ban` `:41`, `gui` `:49`, `nguoi_gui_that` `:62`, `dang_cho` `:84`, `ket_thuc` `:89` | Dùng lại |
| `scripts/kho/khoa.py` | — | `Khoa` `:33`, `liet_ke_khoa` `:121`, `don_khoa_cua_minh` `:142` | Dùng lại |
| `scripts/kho/dung_luong.py` | 127 | `DungLuong` `:27`, `gb` `:44`, `doc` `:48`, `danh_gia_kho` `:61` (ngưỡng 80 % / 95 %), `doc_ban_ghi_kho` `:92` | Dùng lại |
| `scripts/kho/so_huu.py` | — | `cho_chuyen` `:86` | Dùng lại |
| `scripts/kho/__init__.py` | 110 | `che_do` `:54`, `nguon_che_do` `:67`, `mo_kho` `:80` | Dùng lại |
| `scripts/kho_nhan_so_huu.py` | 183 | Script việc nền: `TEN_LICH = 'GTDD kho nhan so huu'` `:38`, `TRANG_THAI = '_he_thong/viec_nen.json'` `:40`, `mot_luot` `:67`, cờ `--chi-xem`, `--lich`, `--cai-lich`, `--go-lich`, `--phut` | Dùng lại (chạy như tiến trình con) |

**Logic đang nằm trong file trang, phải tách ra máy chủ:**
- Cổng hai lớp + lấy hai email (`8_quan_tri_kho.py:25-37`).
- **Khóa nút khi bận** `khoa_lenh = status['running']` (`:102`) và danh sách nút nào bị khóa (mục 9).
- **Ghép câu kết quả** của từng thao tác (`:120-138`, `:172-181`, `:189-201`, `:272-279`) — chuỗi hiển thị do trang dựng, kể cả cảnh báo *Test users*.
- Lọc danh sách người bỏ quyền được: `loai == 'user'` và `vai != 'owner'` và có email (`:185`).
- Tách khóa còn hạn / hết hạn (`:262`); chọn mức hộp theo `danh_gia_kho` (`:244-245`); ánh xạ `NGUON_CHE_DO` (`:22-23`).
- Chọn địa bàn mặc định cho ô chọn (`:156-157`): địa bàn đang làm nếu có trên kho, không thì cái đầu.
- Nhận diện việc của trang: `status['label'] in QT.NHAN.values()` (`:67`).

## 3. Bố cục và thành phần, từ trên xuống

**0. Cổng** (mỗi cái một hộp rồi dừng):
- không ở chế độ kho → `info`: *"Trang này chỉ dùng ở chế độ kho Drive."*
- không phải máy quản trị → `info`: *"Trang **Quản trị kho** chỉ dùng được ở **máy quản trị** (máy đã đăng nhập tài khoản kho, hoặc Gmail đang đăng nhập chính là tài khoản kho). Máy này là máy thành viên — cần thêm người, địa bàn hay dọn kho thì báo quản trị."*
- không mở được kho → `error`: *"Không mở được kho bằng tài khoản kho: {câu lỗi}"*; không đọc được số liệu → `error`: *"Không đọc được kho bằng tài khoản kho: {câu lỗi}"*.

**1. Thông báo kết quả của thao tác lượt trước** (success / error / warning / caption), hiện một lần ở đầu trang.

**2. Hàng đầu trang** (6:1): chú thích *"Máy quản trị — tài khoản kho **{email kho}**. Tạo địa bàn mới: nút **Thêm** (＋) ở ô Phường / xã của thanh bên, hoặc từ yêu cầu của thành viên ở tab Địa bàn & thành viên."* · nút **↻ Đọc lại** (tooltip *"Đọc lại số liệu từ kho (bình thường nhớ 30 giây)"*).

**3. Khối việc** (`:75-95`):
- việc của trang đang chạy → hộp `warning` *"Đang chạy: {nhãn} ({thời gian})"* (cùng kiểu hộp với thanh bên) + khối mã 40 dòng log cuối (*"(chưa có log)"*) + nút bật hộp **⏹ Dừng**: cảnh báo *"Dừng giữa chừng: lệnh có thể mới làm được một phần — xem log rồi chạy lại."* + nút chính **Xác nhận dừng**.
- việc của trang vừa xong → `success` *"{nhãn}: xong sau {thời gian}."* hoặc `warning` *"{nhãn}: dừng / có lỗi sau {thời gian}."* + khối gập **Log lệnh vừa chạy** (mở sẵn khi lỗi), 80 dòng cuối (*"(không có log)"*).
- việc khác đang chạy → chú thích *"Đang có việc khác chạy ({nhãn}) — các lệnh ở trang này chờ xong mới bấm được."*

**4. Bốn tab**, nhãn nguyên văn: **👥 Địa bàn & thành viên** · **⚙️ Việc nền** · **🔒 Khóa** · **💽 Chế độ kho**.

**Tab 👥 Địa bàn & thành viên** (`:107-209`)
- *(khi có yêu cầu)* dòng `**N yêu cầu địa bàn mới** của thành viên (hộp Thêm địa bàn → *Gửi yêu cầu cho quản trị*; file trong `_he_thong/yeu_cau/`). *Tạo và chia sẻ* = tạo thư mục trên kho bằng tài khoản kho rồi cấp trọn gói cho người gửi.` Mỗi yêu cầu một hàng (4 : 1.4 : 1.1):
  - mô tả: `` `<mã>` — "<tên>" cho **<người gửi>** (máy <máy>, lúc <giờ máy>) `` + (khi không xác thực được người gửi) *" — ⚠ không xác thực được người gửi: chủ file yêu cầu trên Drive khác tên khai, chỉ từ chối được"*.
  - nút bật hộp **Tạo và chia sẻ** — **chỉ hiện khi người gửi xác thực được**; trong hộp: *"Tạo `<mã>` (tên trên Drive "<tên>"; đã có thì chỉ chia sẻ) bằng tài khoản kho và cấp cho **<người gửi>** quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`."* + nút chính **Xác nhận**.
  - nút bật hộp **Từ chối**: *"Không tạo `<mã>`; yêu cầu chuyển sang `da_xu_ly/` với kết quả "tu_choi"."* + **Xác nhận**.
  - rồi đường kẻ.
- Kho chưa có địa bàn → `warning` *"Kho chưa có địa bàn nào — tạo bằng nút **Thêm** (＋) ở ô Phường / xã của thanh bên."*; có thì:
  - Bảng mọi địa bàn: **Địa bàn · Tên trên Drive · Drive** (cột link, chữ hiển thị *Mở*, tới `https://drive.google.com/drive/folders/<id>`).
  - Ô chọn **Địa bàn** (key `qt_dia_ban`; tooltip *"Xem ai có quyền với thư mục địa bàn này trên kho; thêm / bỏ người ở dưới."*).
  - `**Ai có quyền với `<địa bàn>`**` + bảng **Gmail · Quyền** (*chủ sở hữu / sửa / nhận xét / xem*) **· Chờ nhận sở hữu** (✓). Lỗi đọc → `error` *"Không đọc được quyền của <địa bàn>: …"*, bảng rỗng.
  - Hai cột:
    - trái: ô nhập **Gmail người làm mới** (chữ mờ `ten@gmail.com`; tooltip *"Cấp trọn gói như kho_chia_se.py --them-nguoi: sửa địa bàn này và _he_thong, xem templates và chuan."*) + nút bật hộp **Thêm người** — khóa khi ô trống hoặc đang bận; trong hộp: *"Sẽ cấp cho **<email>**: quyền sửa `<địa bàn>` và `_he_thong`, quyền xem `templates` và `chuan`. Nhớ thêm Gmail này vào Test users của app Google."* + **Xác nhận**.
    - phải: ô chọn **Người cần bỏ quyền** (chỉ vẽ khi có người; tooltip *"Chỉ bỏ quyền trên địa bàn đang chọn; tích ô trong hộp xác nhận để bỏ cả ở thư mục chung."*) + nút bật hộp **Bỏ quyền** — khóa khi không có ai hoặc đang bận; trong hộp: cảnh báo *"Trước khi bỏ quyền người nghỉ: bấm **Chạy ngay** ở tab Việc nền để file người đó tạo đã về kho — file họ chưa đề nghị chuyển vẫn thuộc Gmail của họ sau khi bỏ quyền."*, ô tích *"Bỏ cả quyền ở thư mục chung `_he_thong`, `templates`, `chuan` (người này không còn địa bàn nào)"*, chú thích *"Sẽ bỏ quyền của **<email>** với `<địa bàn>`"* + (*" và các thư mục chung."* | *"."*), nút **Xác nhận**.

**Tab ⚙️ Việc nền** (`:212-257`)
- Đoạn mô tả (`:213-215`, giữ nguyên văn): *"**Việc nền máy quản trị** — `scripts/kho_nhan_so_huu.py`, Task Scheduler gọi 10 phút/lần: nhận sở hữu file mọi người đã đề nghị, làm yêu cầu bỏ đầu ra cũ, siết khóa dòng tiêu đề Google Sheet về tài khoản kho, dọn khóa hết hạn của kho, ghi dung lượng kho cho mọi máy đọc. Chỉ chạy khi tài khoản Windows này đang đăng nhập máy."*
- Dòng trạng thái lịch (`QT.mo_ta_lich`): *'○ **Chưa cài lịch** "GTDD kho nhan so huu" trên máy này (cài thì chạy mỗi 10 phút).'* / *'● **Đã cài lịch** "…" — <chu kỳ> (<Enabled/Disabled>, <trạng thái>); chạy tiếp <giờ>; lần cuối <giờ> → <thành công | script báo lỗi (mã 1) | đang chạy | chưa chạy lần nào | mã N>.'* / *'● Có lịch "…" nhưng không đọc được chi tiết: `<dòng thô>`'*. Giờ ở đây là chuỗi nguyên của Windows (theo ngôn ngữ máy), không qua `gio_may`.
- Lượt chạy theo lịch gần nhất (đọc log trên máy): `success` (không lỗi) / `error` (có lỗi) *"Lần chạy theo lịch gần nhất trên máy này: **<giờ>** — <có lỗi | không lỗi> (`<đường dẫn log>`)."* + khối gập **Log lượt đó** (mở sẵn khi lỗi); chưa có log → `info` *"Chưa có log lịch trên máy này (`data/_he_thong/kho_nhan_so_huu/`) — lịch chưa chạy lần nào, hoặc chưa cài."*
- Chú thích: *"Dung lượng kho ghi lần cuối <giờ máy>"* / *"Việc nền chưa ghi dung lượng kho lần nào"* + (*"; siết khóa tiêu đề Sheet tới <mốc>."* | *"."*).
- Ba nút bật hộp, mỗi hộp một câu + **Xác nhận**:
  - **▶ Chạy ngay**: *"Chạy một lượt việc nền ngay bây giờ bằng tài khoản kho (vài chục giây tới vài phút); log hiện ở đầu trang."*
  - **Cài lịch**: *'Đăng ký Task Scheduler "GTDD kho nhan so huu" chạy 10 phút/lần dưới tài khoản Windows đang đăng nhập (`--cai-lich`); đã có thì ghi đè.'*
  - **Gỡ lịch** (khóa thêm khi chưa cài lịch): *'Gỡ lịch "GTDD kho nhan so huu" (`--go-lich`): file mới của mọi người sẽ không về kho cho tới khi cài lại.'*
- Đường kẻ; `**Dung lượng tài khoản kho** (đo trực tiếp)`: thanh *"Kho: <đã dùng> GB / <giới hạn> GB"* (không giới hạn → một dòng *"Kho: x GB (không giới hạn)"*) + hộp `success` / `warning` (≥ 80 %) / `error` (≥ 95 %) với câu của `dung_luong.danh_gia_kho`.
- `**N file app tạo chưa thuộc kho** (của mọi người)`: có → bảng **Gmail · Số file · Đã đề nghị chuyển · Chưa đề nghị** (nhiều file trước) + chú thích (`:251-252`, giữ nguyên văn) + khối gập **Từng file** với bảng **Tên · Chủ · Tạo lúc · Đã đề nghị**; không → chú thích *"Mọi file app tạo đã thuộc tài khoản kho."*

**Tab 🔒 Khóa** (`:260-282`)
- Dòng: *"**A khóa đang giữ, B khóa hết hạn chưa dọn** (`_he_thong/khoa/`). Khóa hết hạn chỉ chủ khóa bỏ được: máy của người đó tự dọn ở lần chạy bước sau, việc nền dọn khóa của kho; muốn người khác làm ngay thì chủ khóa bấm **Giải phóng khóa của máy này** ở thanh bên."*
- Bảng **Khóa · Máy · Gmail · Hết hạn** (giờ máy) **· Trạng thái** (*còn hạn* / *hết hạn*); trống → *"Không có file khóa nào trên kho."*
- Nút bật hộp **Dọn khóa hết hạn** — khóa khi không có khóa hết hạn: *"Bỏ vào thùng rác các file khóa đã hết hạn mà tài khoản kho (và Gmail đang đăng nhập máy này) sở hữu — như bước dọn của việc nền nhưng không chờ 1 ngày. Khóa hết hạn của người khác giữ nguyên."* + **Xác nhận**.

**Tab 💽 Chế độ kho** (`:285-291`, chỉ đọc)
- *"Máy này đang ở chế độ **<local|drive>** — đặt bằng <biến môi trường `KHO_BACKEND` | `data/cau_hinh.json` (khóa `"kho"`) | mặc định (không đặt gì → `local`)>. App không tự đổi biến môi trường."*
- Chú thích + khối mã hai lệnh `setx KHO_BACKEND drive` / `setx KHO_BACKEND local` (kèm ghi chú) + chú thích về `data/cau_hinh.json` và lệnh đăng nhập token kho (`:287-291`, giữ nguyên văn).

## 4. Trạng thái

| Hiện tại | Nội dung | Mô hình mới |
|---|---|---|
| `st.session_state['qt_thong_bao']` (`:39-44`) | Danh sách `(mức, câu)` kết quả thao tác, mang qua `st.rerun()` rồi hiện một lần | Kết quả trả trong phản hồi của `POST` → trình duyệt hiện |
| `qt_dia_ban`, `qt_email`, `qt_bo_email`, `qt_bo_chung` | Lựa chọn / ô nhập của tab thành viên | Trạng thái trình duyệt |
| Nhớ đệm `kho_ui._nho` (cấp tiến trình, mọi tab chung) | `('quan_tri_tom_tat',)` 30 s; `('quan_tri_quyen', <địa bàn>)` 30 s; `('yeu_cau_dia_ban_qt',)` 30 s; `('quan_tri',)` kết nối bằng token kho 60 s. **Vô hiệu:** thêm / bỏ người bỏ `quan_tri_quyen`, `quan_tri_tom_tat`, `dia_ban`; duyệt / từ chối yêu cầu bỏ `yeu_cau_dia_ban_qt`, `quan_tri_tom_tat` (duyệt còn bỏ `dia_ban`, `quan_tri_quyen` qua `tao_dia_ban`); dọn khóa bỏ `quan_tri_tom_tat`, `tom_tat`; ↻ Đọc lại (`doc_lai`) bỏ mọi danh sách, số liệu thanh bên chỉ đánh dấu hết hạn; việc của runner xong (`lam_moi_sau_viec`) bỏ mọi danh sách trừ `GIU_KHI_VIEC_XONG` | **Giữ nguyên ở máy chủ** (đã thuần Python, có khóa luồng); API thêm tham số / lệnh `lam_moi` |
| `JobRunner` | Việc của trang (3 nhãn `QT.NHAN`) hoặc việc khác | Trạng thái tiến trình máy chủ |
| Không nhớ: `QT.doc_lich` (chạy `schtasks /Query` **mỗi lượt vẽ**, `:216`), `QT.lan_chay_cuoi` (đọc file log mỗi lượt), `kho.che_do()` | | Endpoint riêng, chỉ gọi khi mở tab Việc nền |
| Token `kho` / `nguoi` trong `.secrets/` (mã hóa DPAPI) | Quyết định `la_quan_tri` | Trạng thái máy chủ; không bao giờ ra trình duyệt |

## 5. Thao tác → hàm → API

Mọi endpoint dưới đây phải tự kiểm `kho_ui.tren_kho()` **và** `kho_ui.la_quan_tri()` ở máy chủ (403 kèm đúng câu nhắc của mục 3.0).

| Hành động của người dùng | Hàm Python đang gọi (file:dòng) | Đọc / ghi | Endpoint đề xuất |
|---|---|---|---|
| Mở trang (cổng) | `kho_ui.tren_kho` (`kho_ui.py:70`); `la_quan_tri` (`:330`); `ket_noi_quan_tri().ai.email` (`:340`); `ket_noi()[0].ai.email` (`:254`); `runner.status()`; `lam_moi_sau_viec(runner)` (`:131`) | Đọc token `.secrets/`; 1 lời gọi Drive `about` khi chưa nhớ | `GET /api/quan-tri-kho/trang-thai` → `{che_do_kho, la_quan_tri, kho_email, nguoi_email, viec{dang_chay, cua_trang, nhan, thoi_gian, ket_qua}}` |
| Xem số liệu (cả 3 tab đầu) | `kho_ui.quan_tri_tom_tat()` (`:1063`) → `Kho.liet_ke_dia_ban`, `so_huu.cho_chuyen` (`so_huu.py:86`), `dung_luong.doc` (`dung_luong.py:48`), `doc_ban_ghi_kho` (`:92`), `khoa.liet_ke_khoa` (`khoa.py:121`), `yeu_cau_dia_ban_cho_quan_tri` (`kho_ui.py:393`) | **Đọc trên Drive**: thư mục địa bàn; `_he_thong/viec_nen.json`; `_he_thong/dung_luong.json`; `_he_thong/khoa/*`; `_he_thong/yeu_cau/*.json`; quyền của từng file chưa thuộc kho | `GET /api/quan-tri-kho/tom-tat[?lam_moi=1]` → `{yeu_cau[{id, ma, dia_ban, tu, may, luc, nguoi_gui \| null}], dia_ban[{duong_dan, ten_drive, link}], cho_chuyen{theo_nguoi[], tung_file[]}, dung_luong{da_dung, gioi_han, ty_le, muc, cau}, ban_ghi_luc, siet_khoa_den, khoa[{ten, may, email, het_han, con_han}]}` — nên tách `…/cho-chuyen` riêng vì chậm (mục 6) |
| Chọn địa bàn → xem quyền | `kho_ui.quan_tri_quyen(db)` (`:1088`) → `chia_se.liet_ke_quyen` (`chia_se.py:29`) | Đọc quyền thư mục địa bàn | `GET /api/quan-tri-kho/quyen?dia_ban=…` → `[{email, vai, ten_vai, loai, cho_nhan}]` |
| Tạo và chia sẻ → Xác nhận | `kho_ui.lam_yeu_cau_dia_ban(t, d, nguoi_gui)` (`:402`) → `tao_dia_ban` (`:350`) → `Kho.dam_bao_diem_vao`, `chia_se.them_nguoi`; `yeu_cau.ket_thuc(…, 'xong')` (`yeu_cau.py:89`) | **Ghi Drive**: tạo thư mục `<tinh>/<phuong>`; cấp quyền địa bàn + `_he_thong` (sửa), `templates` + `chuan` (xem); ghi kết quả vào file yêu cầu rồi dời sang `_he_thong/yeu_cau/da_xu_ly/` | `POST /api/quan-tri-kho/yeu-cau-dia-ban/{id}/tao-chia-se` (không thân) → `{ma, da_co, nguoi_gui, cau}`. **Máy chủ tự tra lại yêu cầu theo `id` và tự xác thực người gửi; không nhận `nguoi_gui` / nội dung yêu cầu từ trình duyệt** |
| Từ chối → Xác nhận | `kho_ui.tu_choi_yeu_cau_dia_ban(t, d)` (`:416`) → `yeu_cau.ket_thuc(…, 'tu_choi: quản trị từ chối')` | Ghi + dời file yêu cầu | `POST /api/quan-tri-kho/yeu-cau-dia-ban/{id}/tu-choi` → `{cau}` |
| Thêm người → Xác nhận | `kho_ui.them_nguoi(db, email)` (`:1095`) → `chia_se.them_nguoi` (`chia_se.py:61`) → `cap_quyen` ×4 (`:40`) | Ghi quyền 4 thư mục; đặt `writersCanShare=false` | `POST /api/quan-tri-kho/them-nguoi {dia_ban, email}` → `{goi[[thu_muc, vai]], cau, nhac_test_users}`; 422 khi email sai |
| Bỏ quyền → (tích ô) → Xác nhận | `kho_ui.thu_quyen(db, email, ca_chung)` (`:1104`) → `chia_se.thu_quyen` (`chia_se.py:77`) | Bỏ quyền trên địa bàn (+ `_he_thong`, `templates`, `chuan`) | `POST /api/quan-tri-kho/bo-quyen {dia_ban, email, ca_chung}` → `{ket_qua[[thu_muc, co_quyen_de_bo]], cau}` |
| Xem tab Việc nền (lịch + lượt cuối) | `QT.doc_lich(VN.TEN_LICH)` (`quan_tri_kho.py:34`); `QT.mo_ta_lich` (`:57`); `QT.lan_chay_cuoi(config.HE_THONG_DIR / 'kho_nhan_so_huu')` (`:18`) | Chạy `schtasks /Query /TN … /FO CSV /V /NH`; **đọc máy** `data/_he_thong/kho_nhan_so_huu/<ngày>.log` | `GET /api/quan-tri-kho/viec-nen` → `{lich{da_cai, mo_ta}, lan_chay_cuoi{luc, loi, tep, dong[]} \| null}` |
| ▶ Chạy ngay → Xác nhận | `runner.start('Việc nền kho — chạy ngay', 'kho_nhan_so_huu.py', [])` (`8_quan_tri_kho.py:47-53`, `:231-232`) | Script: nhận sở hữu file, làm yêu cầu thùng rác, siết khóa tiêu đề Sheet, dọn khóa cũ của kho, **ghi** `_he_thong/dung_luong.json`, `_he_thong/viec_nen.json` trên Drive; log `data/_he_thong/log_giao_dien/…_kho_nhan_so_huu.log` | `POST /api/quan-tri-kho/viec-nen/chay-ngay` → 202; 409 khi bận |
| Cài lịch → Xác nhận | `runner.start('Việc nền kho — cài lịch', 'kho_nhan_so_huu.py', ['--cai-lich'])` | Script gọi `schtasks /Create /F /SC MINUTE /MO 10 …` (đổi Task Scheduler của Windows) | `POST /api/quan-tri-kho/viec-nen/cai-lich` → 202 |
| Gỡ lịch → Xác nhận | `runner.start('Việc nền kho — gỡ lịch', 'kho_nhan_so_huu.py', ['--go-lich'])` | `schtasks /Delete /F` | `POST /api/quan-tri-kho/viec-nen/go-lich` → 202 |
| Theo dõi / dừng lệnh | `runner.status()`, `runner.tail(40)` trong `st.fragment(run_every='2s')`; `runner.stop()` | — | `GET /api/viec/trang-thai?dong=40`, `POST /api/viec/dung` (dùng chung) |
| Dọn khóa hết hạn → Xác nhận | `kho_ui.don_khoa_het_han()` (`:1121`) → `khoa.don_khoa_cua_minh` (`khoa.py:142`) bằng tài khoản kho và bằng Gmail đang đăng nhập (nếu khác) | Bỏ file khóa hết hạn vào thùng rác Drive | `POST /api/quan-tri-kho/don-khoa-het-han` → `{so, cau}` |
| ↻ Đọc lại | `kho_ui.doc_lai()` (`:112`) + `st.rerun()` | — | `POST /api/quan-tri-kho/doc-lai` (hoặc `lam_moi=1` trên các `GET`) |
| Xem tab Chế độ kho | `kho.che_do()` (`kho/__init__.py:54`), `kho.nguon_che_do()` (`:67`) | Đọc biến môi trường, `data/cau_hinh.json` | `GET /api/quan-tri-kho/che-do` → `{che_do, nguon}` |

Đối tượng lõi không phải JSON: `TepKho` (dataclass, `scripts/kho/kho.py:140`), `Khoa`, `DungLuong`; yêu cầu là bộ `(TepKho, dict, email|None)` — trang nhận diện bằng `t.id` (ID file Drive).

## 6. Việc chạy lâu / chạy nền

- **Ba lệnh qua `JobRunner`** (đều là `scripts/kho_nhan_so_huu.py`, không truyền gì ngoài cờ; script tự đọc token kho trong `.secrets/`): *chạy ngay* (vài chục giây tới vài phút), *cài lịch*, *gỡ lịch* (vài giây). Nhãn riêng `QT.NHAN` để trang chỉ theo dõi việc của chính nó.
- **Tự làm mới:** `st.fragment(run_every='2s')` chỉ khi việc của trang đang chạy: hộp "Đang chạy", 40 dòng log cuối, nút ⏹ Dừng; xong → vẽ lại cả trang. Việc xong: `kho_ui.lam_moi_sau_viec` bỏ nhớ mọi danh sách (lệnh quản trị không có trong `_VIEC_DOI`, `kho_ui.py:120-128`) — `app.py:600-601` gọi trước khi vẽ thanh bên, trang gọi lại (`:68`). Bản mới: máy chủ gọi `lam_moi_sau_viec` khi việc kết thúc (hoặc ở đầu mỗi lời gọi đọc), trình duyệt tải lại `tom-tat` + `viec-nen`.
- **Hủy:** ⏹ Dừng → Xác nhận dừng → `taskkill` cả cây; lệnh có thể mới làm một phần.
- **Thao tác đồng bộ gọi Drive trong lượt bấm** (không qua runner, không có biểu tượng chờ riêng): duyệt / từ chối yêu cầu, thêm / bỏ người (mỗi thư mục 2–3 lời gọi, ≈ 0,4 s mỗi lời), dọn khóa. Bản mới: `POST` đồng bộ + trạng thái chờ trên nút, chặn bấm lặp.
- **Mở trang chậm:** `quan_tri_tom_tat` khoảng **89 lời gọi Drive** khi chưa nhớ (`docs/kho-drive.md:694`: `so_huu.cho_chuyen` gọi một `permissions.list` cho mỗi file chưa thuộc kho) — hiện chặn cả trang. Bản mới nên tách phần *file chờ về kho* thành lời gọi riêng, tải sau.
- **`schtasks /Query` chạy mỗi lượt vẽ** (mọi lần bấm bất kỳ nút nào trên trang), vì Streamlit chạy mã cả 4 tab → bản mới chỉ gọi khi mở tab Việc nền / sau lệnh cài - gỡ.
- **Lịch Task Scheduler** tự chạy `--lich` 10 phút/lần ngoài ứng dụng, ghi `data/_he_thong/kho_nhan_so_huu/<YYYY-MM-DD>.log` (mỗi lượt mở đầu bằng dòng `--- <giờ>`); lượt lịch và **▶ Chạy ngay** có thể chồng nhau (script đã chịu được).

## 7. Khác biệt theo chế độ

| Chế độ | Hành vi |
|---|---|
| Chế độ máy (`KHO_BACKEND=local`) | Trang **không có** trên thanh bên (`app.py:204-205`); mở thẳng chỉ thấy *"Trang này chỉ dùng ở chế độ kho Drive."* |
| Chế độ kho, **máy thành viên** (bản mã nguồn) | Trang **có** trên thanh bên nhưng chỉ hiện lời nhắc máy quản trị; không tab, không bảng |
| Chế độ kho, **máy quản trị** | Đủ chức năng. Máy quản trị = Gmail đang đăng nhập là tài khoản kho, **hoặc** máy có token `kho` (`kho_ui.py:330-337`) |
| `BAN_PHAT_HANH` | Không có mục **Quản trị** (`app.py:204`); `la_quan_tri()` luôn `False` kể cả máy có token kho (`kho_ui.py:334-335`); các file `ui/views/8_quan_tri_kho.py`, `ui/core/quan_tri_kho.py`, `scripts/kho_chia_se.py`, `scripts/kho_nhan_so_huu.py`… **không vào gói** (`dong_goi/dong_goi.py:64-66`) và mã phát hành không được nhập chúng ở cấp module (có test) |
| Chưa đăng nhập Gmail (chế độ kho) | `app.py:630-633` chặn trước |
| Chưa chọn địa bàn / địa bàn không được chia sẻ cho Gmail này | `app.py:635-645` chặn trước — kể cả với quản trị (quản trị muốn vào trang lần đầu phải tạo / chọn một địa bàn) |
| Việc **khác** đang chạy | Khóa: Tạo và chia sẻ, Từ chối, Thêm người, Bỏ quyền, ▶ Chạy ngay, Cài lịch, Gỡ lịch. **Không khóa**: Dọn khóa hết hạn, ↻ Đọc lại, các bảng |
| Việc **của trang** đang chạy | Như trên + khối theo dõi 2 giây ở đầu trang |
| Gmail đăng nhập = tài khoản kho | Dùng luôn kết nối đó; câu kết quả dọn khóa không có đuôi *" và của Gmail đang đăng nhập"* |

## 8. Chỗ đang phải lách Streamlit

- **Hộp bật (popover) làm hộp xác nhận** thay hộp thoại (`_xac_nhan`, `:56-63`) — lý do ghi trong tài liệu là để AppTest bấm thẳng nút theo key (`docs/giao-dien.md:460`). Vue dùng hộp thoại xác nhận chuẩn được. **Phải giữ:** mọi thao tác ghi có bước xác nhận; hộp nói rõ sắp làm gì (đúng địa bàn, đúng Gmail); cảnh báo vàng nếu có.
- **Thông báo "nhảy qua rerun"** bằng `st.session_state['qt_thong_bao']` → trả thẳng trong phản hồi.
- **`st.rerun()` sau mỗi thao tác** để bảng cập nhật → cập nhật trạng thái cục bộ / tải lại đúng phần đổi.
- **Đối số mặc định trong vòng lặp** (`def _lam(t=t_yc, …)`) để đóng gói đúng yêu cầu; **key động** `qt_yc_tao_<id>`.
- **Gán `st.session_state['qt_dia_ban']` trước khi vẽ ô** để lựa chọn cũ không còn hợp lệ không gây lỗi.
- **Ô chọn *Người cần bỏ quyền* không vẽ khi rỗng** (tránh ô chọn rỗng của Streamlit).
- `thanh_dung_luong(st, …)` nhận module `st`; cột link của `st.dataframe` (`LinkColumn`).
- Cả bốn tab chạy mỗi lượt (kể cả `schtasks`).
- Ô Gmail không tự xóa sau khi thêm xong (đọc mã, chưa chạy) — người quyết giữ hay xóa.
- **Giữ nguyên:** nhãn bốn tab (kể cả biểu tượng), họ nhãn **↻ Đọc lại / ⏹ Dừng → Xác nhận dừng / ▶ Chạy ngay**, hộp "Đang chạy: …" cùng kiểu với thanh bên (T2-310), giờ máy không chữ UTC (T6-105).

## 9. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

1. **Hai lớp cổng**: chế độ kho + máy quản trị; bản phát hành không bao giờ là máy quản trị. Ở bản mới cổng này phải nằm ở **máy chủ, trên từng endpoint** — ẩn trang ở trình duyệt là không đủ.
2. **Mọi lời gọi kho của trang dùng tài khoản kho** (`ket_noi_quan_tri`), không dùng Gmail thành viên.
3. **Mọi thao tác ghi phải qua Xác nhận** (7 thao tác + Dừng).
4. **Khóa nút khi có việc đang chạy** (danh sách ở mục 7); khóa **Thêm người** khi ô Gmail trống; khóa **Bỏ quyền** khi không có ai; khóa **Gỡ lịch** khi chưa cài lịch; khóa **Dọn khóa hết hạn** khi không có khóa hết hạn.
5. **Yêu cầu không xác thực được người gửi** (chủ file trên Drive ≠ người sửa cuối ≠ trường `tu` — `yeu_cau.nguoi_gui_that`, `yeu_cau.py:62-69`): **không có nút Tạo và chia sẻ**, chỉ Từ chối, kèm dòng ⚠. Người được cấp quyền luôn là email xác thực từ Drive, không phải email khai trong file.
6. **Kiểm Gmail** ở lõi (`chia_se.email_hop_le`, `cap_quyen` → `ValueError('Email không hợp lệ: …')`) → *"Không thêm được <email>: …"*, không cấp gì. Lỗi giữa chừng (ví dụ thiếu thư mục `templates` → `KhoKhongCo`) có thể để lại quyền đã cấp ở các thư mục trước đó (hành vi hiện có; bấm lại là đủ gói).
7. **Chủ sở hữu không bỏ quyền được**: không có trong ô chọn; lõi cũng chặn (*"Không bỏ được quyền chủ sở hữu …"*). Chỉ liệt kê quyền loại `user`.
8. **Cảnh báo trước khi bỏ quyền**: chạy việc nền trước để file người đó tạo về kho. Bỏ quyền mặc định chỉ trên địa bàn đang chọn; thư mục chung chỉ khi tích ô; thư mục chung không có trên kho tính là "không có quyền để bỏ", không lỗi.
9. **Sau khi thêm người luôn nhắc Test users**: *"App Google đang ở chế độ Testing: thêm <email> vào **Test users** (Google Auth Platform → Audience) trước khi người đó đăng nhập; token hết hạn sau 7 ngày thì đăng nhập lại."*
10. **Dọn khóa** chỉ bỏ khóa **đã hết hạn** của tài khoản kho và của Gmail đang đăng nhập; khóa của người khác giữ nguyên. Không xóa vĩnh viễn — vào thùng rác.
11. **Từ chối / duyệt không xóa yêu cầu**: ghi kết quả (`xong` / `tu_choi: …`, `xu_ly_luc`, `xu_ly_boi`) rồi dời sang `da_xu_ly/`. Duyệt lỗi giữa chừng → yêu cầu vẫn chờ. Địa bàn đã có → chỉ chia sẻ, câu kết quả nói *"Địa bàn đã có từ trước"*.
12. **Tab Chế độ kho chỉ đọc**: ứng dụng không tự đổi biến môi trường / cấu hình.
13. **Câu kết quả** (giữ nguyên văn): *"Đã tạo `<mã>` (tên trên Drive "<tên>") và cấp cho **<email>** quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`; yêu cầu chuyển sang `da_xu_ly/`."* · *"Không làm được yêu cầu `<mã>`: …"* · *"Đã từ chối yêu cầu `<mã>` của <email>; yêu cầu chuyển sang `da_xu_ly/`."* · *"Không từ chối được yêu cầu `<mã>`: …"* · *"Đã cấp cho **<email>**: sửa `<địa bàn>`, sửa `_he_thong`, xem `templates`, xem `chuan`."* · *"Đã bỏ quyền của **<email>** với `<a>`, `<b>`."* / *"<email> vốn không có quyền riêng với `<địa bàn>`."* (+ chú thích *"Vốn không có quyền riêng: …"*) · *"Không bỏ được quyền của <email>: …"* · *"Đã bỏ N khóa hết hạn của tài khoản kho[ và của Gmail đang đăng nhập] vào thùng rác."* · *"Không dọn được: …"*.
14. Bản ghi dung lượng kho lạ dạng không làm vỡ trang (`quan_tri_tom_tat` bắt `KhoLoi, ValueError, TypeError` → coi như chưa ghi).

## 10. Test hiện có

| File | Số test liên quan | Canh gì | Sang bản mới |
|---|---|---|---|
| `tests/test_quan_tri_kho.py` | 12 | **4 hàm thuần** (`lan_chay_cuoi`; `doc_lich` trên dòng CSV thật của `schtasks` + `mo_ta_lich`; `gom_cho_chuyen`; nguồn chế độ kho) · **3 trên Drive giả** (`liet_ke_khoa` + `don_khoa_het_han`; `them_nguoi` / `thu_quyen` cả thư mục chung; máy thành viên không mở được kết nối quản trị) · **5 AppTest** (máy thành viên chỉ nhắc; chế độ máy chỉ nhắc; bảng địa bàn + quyền, thêm người đúng / Gmail sai, nhắc Test users, bỏ quyền cả thư mục chung; yêu cầu địa bàn: liệt kê, người gửi xác thực, Tạo và chia sẻ, Từ chối, yêu cầu giả danh không có nút Tạo; tab Việc nền / Khóa / Chế độ kho: lịch chưa cài - đã cài, log lượt cuối có lỗi, file chờ theo Gmail, đúng lệnh `runner.start`, Dọn khóa) | 7 test đầu **giữ nguyên**. 5 AppTest → **test API** trên cùng Drive giả (fixture `kg` của `tests/test_giao_dien_kho.py`): thay "bấm `qt_them_xac_nhan`" bằng `POST …/them-nguoi` và giữ mọi khẳng định trên Drive giả + câu kết quả. Bỏ: chỉ số `at.dataframe[1]`, key nút, monkeypatch `QT.doc_lich` theo kiểu AppTest (vẫn cần giả `schtasks`) |
| `tests/test_rs_cac_buoc.py::test_t6_105_quan_tri_gio_may_va_dung_co_xac_nhan` (`:741`) | 1 | Giờ máy ở *Tạo lúc*, *Hết hạn*, "ghi lần cuối" (không chữ UTC); ⏹ Dừng qua **Xác nhận dừng**; hộp "Đang chạy" | Giờ → test API; Dừng → test thành phần |
| `tests/test_rs_giao_dien.py::test_control_t7_102_quan_tri_tom_tat_chiu_ban_ghi_la` (`:430`) | 1 | `dung_luong.json` cụt → `ban_ghi` rỗng, không vỡ | **Giữ** (+ test API) |
| `tests/test_dong_goi.py` (`:17`, `:39`, `:69`) | 3 | File quản trị không vào gói; mã phát hành không nhập phần quản trị ở cấp module; bản phát hành không là quản trị | **Giữ và mở rộng**: bộ định tuyến API quản trị cũng phải nằm ngoài gói / không bị nhập ở cấp module |
| `tests/test_giao_dien_kho.py` (`:454`, `:475`, `:513`) | 3 | Bản phát hành không có mục Quản trị; thành viên gửi yêu cầu; quản trị tạo địa bàn từ hộp Thêm địa bàn | Thuộc phần thanh bên, nhưng dùng chung `kho_ui.tao_dia_ban` / `gui_yeu_cau_dia_ban` |
| `tests/test_chay_tren_kho.py::test_yeu_cau_dia_ban_viec_nen_chi_bao_quan_tri_ket_thuc` (`:406`) | 1 | Việc nền không tự làm yêu cầu địa bàn | **Giữ nguyên** |
| `tests/test_tai_lieu_khop_ma.py` (`:264`) | (ngoại lệ) | Nhãn "yêu cầu địa bàn mới" là tiêu đề dựng lúc chạy | Sửa theo bộ trích nhãn mới |

Cần thêm: test **quyền truy cập** từng endpoint (chế độ máy, máy thành viên, bản phát hành → 403), test "không nhận người gửi từ trình duyệt", test chặn bấm lặp.

## 11. Tài liệu phải sửa khi chuyển

- `docs/giao-dien.md` mục **9.1** (`:455-466`) và mục 1 (`:38`); `docs/kho-drive.md` mục **8.9** (`:662-671`), **8.10** (`:673-694`, quy ước nhớ đệm — đổi chữ "lượt vẽ" thành "lời gọi API").
- `docs/HUONG_DAN_SU_DUNG.md`: dòng bảng **Quản trị kho** (`:60`), đoạn *Máy quản trị — trang Quản trị kho* của mục 2c (`:93-98`), các câu Hỏi đáp nhóm Kho (`:653-661`).
- `ui/core/huong_dan.py`: đoạn *Máy quản trị — trang Quản trị kho* của mục 3b (`:103`), bốn câu `CAU_QUAN_TRI` (`:519-530`).
- `README.md:22`, `:46`, `:106`; `docs/dong-goi.md` (danh sách file quản trị không vào gói).
- **Lệch tài liệu ↔ mã đang có (ghi theo mã — trang có 4 tab, 3 nhãn việc):** (1) `docs/giao-dien.md:459` kể nhãn *"Báo cáo ngày — cài lịch / gỡ lịch"* trong `quan_tri_kho.NHAN` — không còn (`quan_tri_kho.py:12`); (2) `HUONG_DAN_SU_DUNG.md:60` còn liệt kê *lịch **Báo cáo ngày*** trong trang; (3) câu Hỏi đáp `huong_dan.py:524` / `HUONG_DAN_SU_DUNG.md:657` nói "Năm tab … *Lịch báo cáo ngày*"; (4) `docs/kho-drive.md:670` và docstring `tests/test_quan_tri_kho.py:4` còn nhắc "lịch báo cáo ngày qua runner". Quyết định bỏ tab đó ghi ở `docs/bao-tri.md:194` và `docs/cac-buoc.md:459`. (Không lệch, để khỏi nhầm: kết nối bằng token kho nhớ 60 s — `NHO_GIAY`; số liệu của trang nhớ 30 s.)

## 12. Thành phần dùng chung trang cần nền móng cung cấp

- **Hộp xác nhận dùng chung** (tiêu đề = nhãn nút, câu mô tả, cảnh báo vàng tùy chọn, ô tích tùy chọn, nút chính **Xác nhận**, trạng thái chờ, chặn bấm lặp).
- **Khung chạy việc** (như trang Báo cáo ngày) với biến thể hộp vàng "Đang chạy: …".
- Thông báo kết quả thao tác (bốn mức + chú thích) hiện ở đầu trang.
- Bảng chỉ đọc có **cột link** mở tab mới; tab; khối gập; thanh dung lượng có chữ; khối mã (lệnh, log).
- **Cổng quyền phía máy chủ** dùng lại được (phụ thuộc "chế độ kho", "máy quản trị", "không phải bản phát hành") + cổng trang phía trình duyệt đọc cùng trạng thái.
- Lớp nhớ đệm kho (`kho_ui._nho_tam` / `lam_moi` / `lam_moi_sau_viec`) nối vào vòng đời việc của máy chủ.
- Khuôn lỗi qua `thong_bao.cau_loi` (lỗi Drive → *"Google Drive báo lỗi (mã N) — thử lại sau ít phút; lặp lại thì báo quản trị"*); `gio_may`.
- **Chống giả mạo yêu cầu từ trang web khác** cho mọi `POST` (xem rủi ro).

## 13. Độ lớn, thứ tự, rủi ro, câu hỏi mở

- **Độ lớn: M** (nghiêng về L nếu tính cả cổng quyền + chống giả mạo + viết lại 5 AppTest thành test API). Nghiệp vụ đã nằm trọn trong `kho_ui` / `quan_tri_kho` / `scripts/kho` và có Drive giả để test; trang là 4 tab bảng + 8 thao tác ghi có xác nhận + một khung việc.
- **Thứ tự:** làm **sau cùng** trong bốn trang (cần khung việc, hộp xác nhận, cổng quyền, phần chế độ kho của nền móng): (1) `trang-thai` + cổng; (2) tab Khóa và Chế độ kho (đọc là chính); (3) tab Việc nền + ba lệnh; (4) tab Địa bàn & thành viên.
- **Rủi ro:**
  1. **An toàn**: hiện cổng nằm trong mã trang và giao thức riêng của Streamlit; sang API, mỗi `POST` cấp / thu quyền Drive là một điểm vào. Máy chủ nghe 127.0.0.1 vẫn có thể bị một trang web bất kỳ trong trình duyệt gửi yêu cầu tới → cần kiểm nguồn gốc / mã chống giả mạo, chỉ nhận JSON, không mở CORS.
  2. Tin dữ liệu từ trình duyệt (người gửi, nội dung yêu cầu, địa bàn) thay vì tra lại ở máy chủ → cấp quyền nhầm người.
  3. Bấm lặp / hai tab cùng duyệt một yêu cầu (hiện Streamlit tuần tự hóa phần nào; lõi chịu được "địa bàn đã có", nhưng `ket_thuc` lần hai sẽ lỗi vì file đã dời).
  4. Mở trang chậm (≈ 89 lời gọi Drive) nếu gộp mọi thứ vào một endpoint.
  5. Đóng gói: bộ định tuyến quản trị lọt vào bản phát hành, hoặc bị nhập ở cấp module làm bản phát hành hỏng lúc mở.
  6. Không kiểm sống được: cần token kho thật (`docs/kho-drive.md:671` ghi trang chưa từng "chạy sống" đầy đủ lúc viết).
- **Câu hỏi mở:** (1) Trang quản trị có được miễn cổng "phải chọn địa bàn" không? (2) Máy thành viên (bản mã nguồn): ẩn hẳn mục Quản trị hay giữ lời nhắc như hiện nay? (3) Cơ chế chống giả mạo / xác thực cho API cục bộ — nền móng chốt chung. (4) Hộp xác nhận: giữ hộp bật cạnh nút hay hộp thoại giữa màn hình? (5) Có đưa lại **lịch Báo cáo ngày** vào trang không (đã bỏ 09/11/2026 nhưng ba tài liệu còn nhắc)? (6) Sau khi thêm người có xóa ô Gmail không? (7) Giờ trong dòng trạng thái lịch đang là chuỗi của Windows theo ngôn ngữ máy — có chuẩn hóa `dd/mm/yyyy HH:MM` không?

# Bổ sung sau soát

> Soát độc lập ngày 10/11/2026, chỉ đọc mã: không chạy ứng dụng, không chạy test. Riêng lớp lỗi openpyxl ném ra khi file hỏng và cách `round()` làm tròn được thử bằng một đoạn Python rời, nằm ngoài dự án. Chỗ nào chỉ suy từ mã thì ghi "(đọc mã, chưa chạy)".
>
> Đường dẫn rút gọn như phần trên: `9_tien_do.py`, `7_bao_cao_ngay.py`, `6_huong_dan.py`, `8_quan_tri_kho.py` là file trong `ui/views/`; `tien_do.py`, `huong_dan.py`, `quan_tri_kho.py`, `kho_ui.py`, `runner.py` là file trong `ui/core/`; `bao_cao_ngay.py` là `scripts/bao_cao_ngay.py`; `app.py` là `ui/app.py`. "A.3", "B.17" trỏ tới dòng tương ứng của mục A, B dưới đây.

## A. Sai cần sửa

1. **Điều chung — "Câu lỗi hiện ra trang luôn đi qua `thong_bao.cau_loi(e)`"** → không luôn. `7_bao_cao_ngay.py:161` in thẳng `{loi_tt}`, mà chuỗi đó do `bao_cao_ngay.py:462` dựng kèm `type(e).__name__` (ra chữ kiểu "JSONDecodeError: Expecting value…") — lộ tên lớp lỗi Python ngay trên trang. Cũng in thẳng, không qua `cau_loi`: cảnh báo của script (`7_bao_cao_ngay.py:174-175, 205-206`), `tinh_lai.loi` (`:176-177`), log lượt lịch (`8_quan_tri_kho.py:223`), dòng thô của `schtasks` (`quan_tri_kho.py:62-63`).
2. **Điều chung — "Giờ luôn qua `tien_trinh.gio_may`"** → không luôn. `8_quan_tri_kho.py:228` in thẳng `tt['siet_khoa_den']`, là chuỗi UTC đuôi `Z` do việc nền ghi (`scripts/kho_nhan_so_huu.py:47, 63`; `scripts/kho/khoa.py:47-48`) — lệch 7 giờ so với giờ máy, trái nguyên tắc T6-105. `8_quan_tri_kho.py:220` in thẳng `lc['luc']` dạng `YYYY-MM-DD HH:MM:SS` lấy từ dòng `--- …` của log (`quan_tri_kho.py:29`). Giờ "sửa …" của file báo cáo và các cột ngày dùng `strftime` trực tiếp (`7_bao_cao_ngay.py:57, 127, 145`; `9_tien_do.py:278`) — cùng định dạng nhưng không qua `gio_may`.
3. **Tiến độ, mục 3.3** — "địa bàn đang chọn không có kết quả → `st.info` …" chỉ đúng khi `kq` có mà `co_du_lieu` sai. Khi địa bàn đang chọn **tính lỗi** (`kq is None`) thì không có `st.info` (`9_tien_do.py:114-116`): chỉ còn tiêu đề "Tiến độ", bảng mọi địa bàn và cảnh báo "Không tính được tiến độ của …" (`:90-91`).
4. **Tiến độ, mục 3.4, ô *Đã thu GCN (sổ)*** — dòng phụ `+N ngoài phân loại`: N là `ngoai_da_thu_gcn` (thửa ngoài phân loại **đã thu GCN**), không phải số thửa ngoài phân loại (`9_tien_do.py:137`).
5. **Tiến độ, mục 4 (đề xuất "trạng thái máy chủ: đã chụp mốc ngày N cho địa bàn X")** → lệch hành vi đang có. Hiện cờ nằm trong phiên trình duyệt (`9_tien_do.py:102-106`) và mốc cùng ngày ghi đè (`tien_do.py:608-609, 621-622`): mỗi phiên trình duyệt mới (kể cả F5) chụp lại, nên mốc của một ngày là số ở lần mở phiên **cuối** trong ngày; trong một phiên thì không chụp lại dù số đã đổi (test khóa: `tests/test_ui_pages.py:951-956`). Cờ cấp máy chủ "mỗi ngày một lần" sẽ đóng băng mốc ở lần mở **đầu** ngày.
6. **Tiến độ, mục 9.3** — "một địa bàn tính lỗi không làm hỏng các địa bàn khác" chỉ đúng với bốn lớp lỗi `(OSError, ValueError, TypeError, KeyError)` (`9_tien_do.py:21, 97-100`). File `.xlsx` hỏng hoặc 0 byte (sổ theo dõi, `ra_soat.xlsx`, `PHAN_LOAI_DAT.xlsx`) làm openpyxl ném `zipfile.BadZipFile` — lớp con trực tiếp của `Exception`, không thuộc bộ trên và cũng không thuộc các `except (OSError, ValueError, KeyError)` của lõi (`tien_do.py:75, 108, 239`; trái với docstring "hỏng → mọi số 0" ở `:70-71`). Lỗi lọt ra ngoài vòng lặp nên **cả trang vỡ, mọi địa bàn** (đã thử riêng openpyxl 3.1.5: bytes rỗng / không phải zip → `BadZipFile`; chưa chạy trang).
7. **Báo cáo ngày, mục 3.5 và 9.7** — "file hỏng → `error` 'Không đọc được file báo cáo (…) — file hỏng hoặc đang được ghi'" chỉ đúng với `ValueError` / `OSError` (`LOI`, `7_bao_cao_ngay.py:18`). File không phải zip → `BadZipFile` lọt ở `:105` (từ `bao_cao_ngay.py:331`), ở `:36` khi chưa có `thon.json` (từ `bao_cao_ngay.py:373`), ở `:191` (từ `bao_cao_ngay.py:521`) → trang vỡ, không có câu nêu cách xử lý. Không test nào canh file báo cáo hỏng (T2-302 dùng workbook trắng hợp lệ — `tests/test_rs_ban_do.py:1118`).
8. **Báo cáo ngày, mục 3.6** — chú thích "Chưa có số liệu, giữ nguyên: …", các hộp cảnh báo của lần chạy và hộp "Công thức lỗi sau khi điền" nằm **ngoài** khối gập *Số ghi vào dòng hôm nay của lần đó* (`7_bao_cao_ngay.py:172-177` ngang cấp với `with st.expander` ở `:167`) — luôn thấy; chỉ có bảng nằm trong khối gập.
9. **Báo cáo ngày, mục 3.7** — khối tính thử "mở sẵn khi chưa có lần cập nhật nào": điều kiện là `expanded=not tt` (`7_bao_cao_ngay.py:182`) nên cũng mở sẵn khi `bao_cao_ngay.json` **hỏng**.
10. **Báo cáo ngày, mục 9.5** — "script chỉ ghi cột B–E của dòng hôm nay" chưa đúng. Script còn: ghi lại công thức 6 ô `O_TONG` (E4, G4, I4, E5, G5, C5) khi ô trống (`bao_cao_ngay.py:277-280`); thêm dòng ngày mới = ghi ngày cột A, chép định dạng và công thức G–L (`:254-270, 296-303`); đặt `fullCalcOnLoad` (`:323`); và **lưu lại cả workbook** qua openpyxl (`:578, 587-589`). Lúc tạo file thì điền C4 và B3 (`:429-430`). Điều phải giữ, đúng như docstring `:316`: không đụng sheet BÁO CÁO TỔNG, cột F, ô C4 đã có.
11. **Báo cáo ngày, mục 6 (Hủy)** — (a) "log thêm `--- đã dừng theo yêu cầu ---`": dòng này chỉ thêm vào bộ đệm dòng trong bộ nhớ (`runner.py:120-121`), không ghi vào file log. (b) "dừng giữa chừng không để lại file dở": đúng với file chính, nhưng xlsx và json ghi **lần lượt** (`bao_cao_ngay.py:449-451`) nên dừng giữa hai lần ghi để lại xlsx đã có dòng hôm nay mà json còn của lần trước; file tạm `<tên>.<pid>.tmp` chỉ được dọn khi `PermissionError` (`:441-447`) nên có thể sót lại.
12. **Hỏi đáp, mục 4** — "nội dung tĩnh theo phiên bản mã: tải một lần" không đúng cho mục 3 của Hướng dẫn chi tiết: mục này chèn địa bàn đang chọn (`huong_dan.py:58, 61`; `6_huong_dan.py:10`) → đổi địa bàn phải tải lại `huong-dan` (hoặc khóa nhớ theo `dia_ban`).
13. **Quản trị kho, mục 13, rủi ro 3** — "`ket_thuc` lần hai sẽ lỗi vì file đã dời": cơ chế thật nặng hơn (đọc mã, chưa chạy). Trang gọi `ket_thuc` không kèm `neu_phien_ban` (`kho_ui.py:411, 419`); `ghi_bytes` khi không thấy file ở chỗ cũ thì **tạo file mới** ở đó (`scripts/kho/kho.py:601, 616-623, 629-630`; `thong_tin` trả `None` vì file đã đổi thư mục cha — `:387-389`), rồi `di_chuyen` mới ném `KhoXungDot` vì đích đã có (`:645-646`). Kết quả: một yêu cầu "ma" nằm lại trong `_he_thong/yeu_cau/`, chủ file là tài khoản kho nên `nguoi_gui_that` trả `None` (`scripts/kho/yeu_cau.py:62-69`) — không duyệt được, và bấm Từ chối cũng vấp `KhoXungDot`. Hiện Streamlit che gần hết: cú bấm chỉ được nhận sau khi trang vẽ lại từ số liệu vừa bỏ nhớ, nút của yêu cầu đã xử lý không còn. API không trạng thái sẽ mất lớp che này.

## B. Sót

### Chung cho bốn trang

1. **Chốt "đổi địa bàn ở tab khác"** không được nhắc. `app.py:582-593, 598` so địa bàn của tab với địa bàn cấp tiến trình; khác thì `st.rerun()` **trước khi** trang chạy — cú bấm của lượt đó bị bỏ, hiện cảnh báo "Địa bàn vừa được đổi ở tab khác … thao tác vừa bấm KHÔNG được thực hiện" (`:619-624`). Kèm theo: hai ô chọn địa bàn bị khóa khi có việc đang chạy (`app.py:532, 539`). Với bốn trang này, hệ quả là ▶ Cập nhật hôm nay không thể chạy cho địa bàn khác địa bàn đang thấy, và việc đang chạy luôn thuộc địa bàn đang chọn. API nhận `dia_ban` theo tham số phải giữ được hai ý đó.
2. **`dia_ban` trở thành dữ liệu từ trình duyệt.** Hiện địa bàn chỉ đến từ cấu hình phía máy chủ. Lõi có kiểm dạng (`scripts/config.py:105-109`: đúng hai cấp, không dấu, chữ thường) nên không leo thư mục được, nhưng API vẫn phải đối chiếu danh sách địa bàn (`scripts/config.py:112-122`) trước khi đọc / ghi.
3. **Cổng (a) rộng hơn "chưa đăng nhập Gmail"**: `_kho_ok is False` (`app.py:604-605, 630`) còn gồm đang chờ đăng nhập (`kho_ui.py:957-970`) và đọc kho lỗi — mất mạng, token hết hạn (`kho_ui.py:998-1005`); cả ba ra cùng một câu ở thân trang.
4. **Dữ liệu người dùng nằm trong chuỗi Markdown.** Nhiều câu ghép thẳng dữ liệu vào chuỗi đưa cho `st.markdown` / `st.success` / `st.warning`: mã, tên, máy, người gửi **khai** của yêu cầu địa bàn — file do bất kỳ thành viên nào có quyền ghi `_he_thong` tạo (`8_quan_tri_kho.py:115-118, 126-128, 137`); tên thôn (`9_tien_do.py:227`; `7_bao_cao_ngay.py:51`); cảnh báo có tên sheet (`7_bao_cao_ngay.py:175, 206`). Streamlit tắt HTML thô nên hiện chỉ lọt được link / ảnh Markdown. Bản mới không được đưa các chuỗi này qua `v-html` hay bộ hiển thị Markdown; nếu API trả sẵn "câu" có Markdown (trường `cau` ở mục 5 của trang Quản trị kho) thì phải thoát phần dữ liệu trước khi ghép.
5. **Bảng `st.dataframe` có sẵn sắp xếp theo cột, tìm trong bảng, phóng to, tải CSV** (thanh công cụ của Streamlit; nội dung Hỏi đáp có nhắc *Download as CSV* — `huong_dan.py:261`). Mục 12 của các trang chỉ đòi "bảng chỉ đọc" — chưa nói bảng mới có giữ các việc đó không. Riêng bảng thôn của Tiến độ là `st.table`, vốn không có.
6. **Bộ test còn chạy trên gói đã biên dịch**: `tests/conftest.py:19` bỏ `test_quan_tri_kho.py` khi `BAN_PHAT_HANH`; dấu `ngoai_goi` (`tests/test_rs_cac_buoc.py:740`); trang Hỏi đáp test theo `quan_tri = not config.BAN_PHAT_HANH` (`tests/test_ui_pages.py:123-126`). Test API mới của phần quản trị phải theo cùng quy ước.
7. **Trang mặc định (url rỗng) là *Chạy bước Excel***, không phải Tiến độ dù Tiến độ đứng đầu thanh bên (`app.py:189-191`).

### Trang Tiến độ

8. **Ghi mốc không nguyên tử**: `chup_moc` dùng `write_text` thẳng vào `moc_<ngày>.json` (`tien_do.py:619-623`). Hiện vô hại (một luồng vẽ; file hỏng bị bỏ qua khi đọc — `:628-639`). Máy chủ nhiều luồng hoặc hai tab cùng `POST moc` có thể ghi chồng → mất mốc của ngày. Nên ghi qua file tạm + `os.replace`, hoặc khóa.
9. **Nhãn "Dòng đã kiểm" có hai nghĩa trên cùng trang**: ô số = Đã kiểm + Loại bỏ (`9_tien_do.py:133`); mốc, biểu đồ G, bảng tăng theo kỳ và câu "Mới có một mốc … dòng đã kiểm X" = chỉ `da_kiem` (`tien_do.py:642, 651`; `9_tien_do.py:278`). Test khóa cả hai (ô số `5/7`, mốc "dòng đã kiểm 4" — `tests/test_ui_pages.py:913-916, 945`). Khi chuyển giữ nguyên hai con số; đổi nhãn là việc người quyết.
10. **Thanh thiếu mẫu số để trống cột**: bốn thanh nằm trong bốn cột cố định (`9_tien_do.py:143-148`); thanh không vẽ thì cột đó trống, các thanh khác không dồn sang.
11. **Khối *Các phiên của địa bàn* luôn được vẽ** (`9_tien_do.py:234`), kể cả khi chưa có thôn / chưa có phiên (bảng rỗng). Bảng theo thôn vẫn vẽ sau `st.info` "Chưa gán tờ bản đồ cho thôn nào" (`:183-192`) — khi đó chỉ có dòng `(chưa gán thôn)` và các thôn số 0.
12. **Nhật ký quy chủ hỏng bị nuốt im lặng** ở Tiến độ: `phan_loai_dia_ban` bắt lỗi rồi coi như không có nhật ký (`tien_do.py:261-265`) → *Đã quy chủ* lùi về theo file, không cảnh báo; trong khi trang Báo cáo ngày báo "Không tính được: …" cho cùng file hỏng.
13. **`max_entries=8`** (`9_tien_do.py:30`): quá 8 địa bàn thì mỗi lượt vẽ tính lại phần bị đẩy ra. Nút ↻ xóa nhớ của **mọi** địa bàn (`:113`), không riêng địa bàn đang chọn.
14. **Cột *Thửa Bước 1* của bảng Mọi địa bàn trộn kiểu**: số `0`, số trần, hoặc chuỗi "N — a có chủ / b cần quy chủ" (`9_tien_do.py:61-67`) — API nên trả chuỗi hiển thị tách khỏi số.
15. **Thứ tự chồng trong một cột** không được đặt tường minh (không có kênh `order`, chỉ `sort` của kênh màu — `9_tien_do.py:54-57`); hiện do Vega-Lite quyết. Cần chụp ảnh bản hiện tại để đối chiếu trước khi chốt thư viện mới.
16. **Hai `GET` tách rời** (`tong-quan`, `dia-ban`) phải giữ được ba điều của một lượt vẽ hiện nay: (a) địa bàn đang chọn lỗi nhưng bảng mọi địa bàn vẫn hiện; (b) `lam_moi=1` không làm địa bàn lớn bị tính hai lần; (c) mốc được chụp cho **mọi** địa bàn có dữ liệu, không riêng địa bàn đang chọn (`9_tien_do.py:102-106`).
17. **Không có test nào canh trang Tiến độ ở chế độ kho** (chỉ Báo cáo ngày có: `tests/test_giao_dien_kho.py:660`, `tests/test_hieu_nang_kho_ui.py:349`). Cần thêm khi viết API: chế độ kho → từ chối, 0 lời gọi kho, không ghi mốc.

### Trang Báo cáo ngày

18. **Việc đang chạy / kết quả việc không phân biệt địa bàn**: chỉ so nhãn `Báo cáo ngày` (`7_bao_cao_ngay.py:33, 87`). Chạy cho địa bàn A rồi chuyển sang B thì trang của B vẫn hiện "Cập nhật xong sau …" và log của A. API nên trả kèm địa bàn của việc (đọc từ `argv`); giữ hay sửa hành vi là việc người quyết.
19. **"Công thức lỗi sau khi điền" hiện cả khi không phải lỗi công thức**: LibreOffice không chạy được thì script ghi `tinh_lai = {'engine': None, 'loi': [<câu lỗi>]}` và vẫn thoát mã 0 (`bao_cao_ngay.py:594-595, 611-612`); trang chỉ xét `tinh_lai.loi` (`7_bao_cao_ngay.py:176-177`) nên báo đỏ "Công thức lỗi…" ngay cạnh "Cập nhật xong". Bản mới nên tách theo `engine`.
20. **Các trường hợp mã thoát 1 mà không ghi gì** — trang chỉ báo "dừng / có lỗi", lý do nằm ở dòng `✗` trong log: chưa có thôn (`bao_cao_ngay.py:574-575`); chưa thôn nào có số liệu (`:580-584`); sheet thiếu dòng hôm nay mà có dòng ngày sau (`:295`); sheet hết chỗ ở dòng 1196 (`:298`); nhật ký quy chủ hỏng, lỗi ghi (`:644-652`). Bản đặc tả chỉ nêu trường hợp file đang mở trong Excel.
21. **Script cũng tự tạo file khi thiếu** (`bao_cao_ngay.py:571-577`) — `cap-nhat` trên địa bàn chưa có file vẫn chạy được, không cần `tao-file` trước.
22. **Tạo file gặp file Bước 1 / sổ hỏng thì vỡ**: `tao_bao_cao` chỉ bắt `ValueError` (`bao_cao_ngay.py:425-428`); `BadZipFile` từ `dem_phan_loai` / `dem_so_theo_doi` lọt ra, `7_bao_cao_ngay.py:48` cũng không bắt → mở trang lần đầu là lỗi, không tạo được file.
23. **Giao tiếp của script chưa ghi đủ**: biến môi trường `GTDD_NGUOI` → trường `email` của json (`bao_cao_ngay.py:642`) — không nơi nào trong `ui/`, `scripts/` đặt biến này nên phần "(<email>)" thực tế luôn trống; ở chế độ kho script tự dừng bằng `SystemExit` (`scripts/config.py:948-958, 964`) — lớp chặn thứ hai sau cổng của trang, nhưng nhánh `--lich` không đi qua lớp này (`bao_cao_ngay.py:690-698`); json có `phien_ban: 2` (`:597`) và `tinh_lai` là `None` khi chạy `--khong-tinh-lai`; log lịch ở `data/_he_thong/bao_cao_ngay/<YYYY-MM-DD>.log` (`:691-696`); tên lịch `GTDD bao cao ngay` (`:58`).
24. **Ô là công thức thì trang coi như trống**: `doc_tong_hop` mở file không `data_only` (`bao_cao_ngay.py:331`) nên B3 / C4 do người dùng đổi thành công thức → `None` ("chưa điền"; mục tiêu lùi về tổng C4 — `:336-340`); ô số của dòng ngày là công thức → 0 (`:237-241, 344`).
25. **Chú thích đầu trang hiện cả ở chế độ kho** (đứng trước cổng — `7_bao_cao_ngay.py:21-29`).
26. **Dòng phụ khi mẫu số 0**: "— mục tiêu", "— cần quy chủ" (`7_bao_cao_ngay.py:100-101, 118, 121`).
27. **`tao-file` trả 409 "đã có" không phải lỗi với người dùng** (tab khác vừa tạo): trình duyệt coi như xong, không hiện hộp đỏ. Tạo file hiện xảy ra cả khi runner đang chạy việc khác (`7_bao_cao_ngay.py:44-47` không xét `status`).
28. **Hai trang đếm phiên Bước 1 khác nhau** dù chú thích nói "tính như trang Tiến độ": Tiến độ cộng **mọi** phiên Bước 1 (`tien_do.py:266-286, 507-510`); Báo cáo ngày lấy phiên **mới nhất của từng TDP** và khử trùng thửa (`bao_cao_ngay.py:383-407, 481-490`). Một TDP có hơn một phiên Bước 1 thì số *cần quy chủ* của hai trang lệch nhau (nghi ngờ; chưa có dữ liệu như vậy để kiểm).

### Trang Hỏi đáp

29. **Tìm chạy trên Markdown thô** của câu hỏi + trả lời (`huong_dan.py:564`), không phải chữ đã hiển thị, và không tìm trong tên nhóm. Nếu lọc ở trình duyệt thì phải lọc trên cùng chuỗi thô; `casefold()` của Python khác `toLowerCase()` ở vài ký tự ngoài tiếng Việt — cần test đối chiếu với `tim_hoi_dap` trên cả 76 câu.
30. **Nội dung không dùng cú pháp riêng của Streamlit** (đã quét `huong_dan.py` bằng AST + biểu thức chính quy: không có `:material/…:`, không `:màu[…]`, không `$`, không link `[chữ](url)`, không HTML; `--` ngoài dấu mã chỉ ở dòng kẻ bảng) → bộ hiển thị GFM chuẩn là đủ. Ba chỗ chữ giữ chỗ `<…>` nằm ngoài dấu mã, trong chữ nghiêng: `huong_dan.py:113, 167, 187`. Hai URL trần: `:330` (nằm trong chữ đậm) và `:454` (nằm trong ngoặc đơn) — cần kiểm bộ tự nhận link không nuốt `**` / `)`.
31. **Trạng thái mở / đóng của từng câu đặt lại** mỗi lần chuỗi tìm đổi (`expanded=bool(tim)`, `6_huong_dan.py:23`).

### Trang Quản trị kho

32. **Khóa "đang có việc chạy" của bốn thao tác đồng bộ chỉ nằm ở nút** (`disabled=khoa_lenh` — `8_quan_tri_kho.py:102, 143, 146, 183, 202`); các hàm `kho_ui.lam_yeu_cau_dia_ban`, `tu_choi_yeu_cau_dia_ban`, `them_nguoi`, `thu_quyen` không tự xét runner. Bảng mục 5 chỉ ghi "409 khi bận" cho *chạy ngay*. API phải tự trả 409 cho cả bốn (hoặc người quyết bỏ khóa này).
33. **`bo-quyen` và `quyen` phải kiểm tham số ở máy chủ**: `chia_se.thu_quyen` / `liet_ke_quyen` nhận **mọi** thư mục khác gốc (`scripts/kho/chia_se.py:17-26, 29-33, 77-86`), không đòi là địa bàn. Hiện an toàn vì `db` và `bo` lấy từ ô chọn do máy chủ dựng (`8_quan_tri_kho.py:155-158, 185-187`). API phải đối chiếu `dia_ban` với danh sách địa bàn của kho và `email` với danh sách quyền (loại `user`, khác `owner`) đọc lại lúc đó.
34. **Duyệt / từ chối phải đọc lại danh sách chờ ngay lúc làm** (bỏ nhớ 30 giây của `yeu_cau_dia_ban_qt` — `kho_ui.py:398-399`), không còn chờ thì 409; nên truyền `neu_phien_ban=t.phien_ban` cho `ket_thuc` như việc nền đã làm (`scripts/kho/yeu_cau.py:162`). Xem A.13.
35. **Cột Gmail của bảng quyền hiện loại quyền khi không có email** (`q['email'] or q['loai']` — `8_quan_tri_kho.py:165`): nhờ vậy quản trị thấy được quyền kiểu `anyone` / `domain` / `group`. Phải giữ.
36. **`doc_lich` trả `None` cho cả "chưa cài" lẫn "không hỏi được"** (không có `schtasks`, mã trả về khác 0 vì lý do khác — `quan_tri_kho.py:39-47`) → trang ghi "Chưa cài lịch" và khóa *Gỡ lịch* trong cả hai trường hợp.
37. **Nhớ đệm không được bỏ khi thêm / bỏ người lỗi giữa chừng**: `lam_moi` nằm sau lời gọi có thể ném lỗi (`kho_ui.py:1099-1100, 1110-1117`) → bảng quyền hiện bản cũ tới 30 giây dù một phần quyền đã đổi. API nên bỏ nhớ trong `finally`.
38. **Ô tích và ô chọn giữ trạng thái qua các lần** (đọc mã, chưa chạy): `qt_bo_chung` vẫn tích sau một lần bỏ quyền; `qt_bo_email` nhảy sang người đầu danh sách; `qt_email` không tự xóa. Hộp xác nhận mới phải luôn nêu rõ email + địa bàn + có / không thư mục chung như hiện nay (`8_quan_tri_kho.py:207`); có đặt lại ô tích mỗi lần mở hay không là việc người quyết.
39. **Chi tiết của `cap_quyen`** phải giữ: không gửi thư mời (`gui_thu=False` — `scripts/kho/chia_se.py:40, 53`); người đã có quyền thì **đổi vai** theo gói (`:46-51`); thêm chính tài khoản kho → lỗi "… là chủ sở hữu …" (`:48-49`).
40. **Lệnh bị runner từ chối** (tab khác vừa chạy việc): `_chay` đưa câu "Đang chạy: …" vào `qt_thong_bao` rồi vẫn vẽ lại (`8_quan_tri_kho.py:47-53`) — câu hiện ở đầu trang lượt sau.
41. **Trang cần cả Gmail đăng nhập lẫn tài khoản kho**: `kho_ui.ket_noi()` lỗi cũng ra câu "Không mở được kho bằng tài khoản kho: …" (`8_quan_tri_kho.py:33-37`).
42. **Câu "Đã từ chối yêu cầu … của <email>" dùng người gửi khai** (`d.get('tu')` — `8_quan_tri_kho.py:137`), không phải email xác thực.
43. **Log lượt lịch trống → "(trống)"** (`8_quan_tri_kho.py:223`); số liệu dung lượng ghi là "đo trực tiếp" nhưng là bản nhớ tới 30 giây (`kho_ui.py:1082-1085`).
44. **Việc của trang nhìn từ nơi khác**: thanh bên ghi "Việc gần nhất: <nhãn> — xong | dừng / có lỗi" (`app.py:220-221`); trang Chạy bước ghi 'Việc … là "<nhãn>" — log ở trang **Bản đồ**' cho mọi việc không phải bước và không phải báo cáo ngày — sai với ba lệnh quản trị (`ui/trang/chay_buoc.py:731-735`). Khung việc dùng chung của bản mới cần bảng ánh xạ nhãn → trang có cả Quản trị kho.

### Tài liệu lệch mã (thêm vào các điểm bản đặc tả đã nêu ở các mục 11)

45. `docs/giao-dien.md:457` viết `app.py` thêm trang Quản trị "khi `paths.tren_kho()`" — mã còn điều kiện `not config.BAN_PHAT_HANH` (`app.py:204`).
46. `docs/giao-dien.md:463` viết mọi mốc giờ của trang Quản trị kho đều qua `gio_may` — `siet_khoa_den` thì không (A.2).
47. `docs/giao-dien.md:421` viết `dem_phan_loai` đọc "chỉ ba cột" — mã đọc năm cột (`tien_do.py:208`).

## C. Thay đổi trên nhánh chính (87b3579) so với 958c9c2

- **Tám file trong phạm vi không đổi** (`git diff --stat 958c9c2 87b3579 -- <8 file>` rỗng). Các file phụ thuộc mà bản đặc tả dẫn số dòng cũng không đổi: `ui/app.py`, `ui/core/kho_ui.py`, `runner.py`, `tien_trinh.py`, `thong_bao.py`, `paths.py`, `ui/trang/chay_buoc.py`, `scripts/kho/`, `scripts/kho_nhan_so_huu.py`, `dong_goi/`, `docs/kho-drive.md` và mọi file test nêu ở các mục 10.
- Giữa hai commit chỉ có PR #129 (Bước 3: Kính gửi / địa danh dòng ký theo địa bàn) — 12 file ngoài phạm vi. Ảnh hưởng tới số dòng dẫn trong bản đặc tả:
  - `docs/loi-thuong-gap.md:259` (dòng nhắc "mẫu báo cáo ngày") → nay là `:260` (thêm một dòng ở `:54`).
  - `README.md:120`: số test `1236` → `1240`.
  - `scripts/config.py`: thêm một dòng chú thích ở `:999`; mọi số dòng `config.py` trong bản đặc tả (`:60` … `:890`) đứng trước chỗ đó nên giữ nguyên.
  - `docs/giao-dien.md` (mục 3c), `docs/HUONG_DAN_SU_DUNG.md` (mục Bước 3), `docs/cac-buoc.md`, `docs/kien-truc.md`: đổi tại chỗ, không đổi số dòng của các mục 7, 7b, 8, 9.1 và của mục 8 Hỏi đáp; `docs/bao-tri.md` thêm một dòng ở `:202`, sau hai chỗ được dẫn (`:64`, `:194`).
- **Việc phải cập nhật trong bản đặc tả**: đổi `docs/loi-thuong-gap.md:259` thành `:260` (mục 11 của Báo cáo ngày); đổi dòng mở đầu thành "đọc ở 958c9c2, đối chiếu lại ở 87b3579 — phạm vi không đổi". Không phải sửa gì về hành vi.
- Ghi chú: trong lúc soát, thư mục làm việc được phiên khác chuyển từ nhánh `claude/doi-ten-goi-y-theo-may` (958c9c2) sang `main` (87b3579); vì các file trên giống hệt nhau ở hai commit nên số dòng trong phần bổ sung này đúng cho cả hai.

## D. Danh sách kiểm hành vi phải giữ

Nhãn đầu dòng: [QT] Quản trị kho, [BCN] Báo cáo ngày, [TĐ] Tiến độ, [HĐ] Hỏi đáp, [Chung] cả bốn trang. Dòng có chữ "(mới)" là chốt chưa có trong mã hiện tại nhưng bắt buộc phải có khi cổng và trạng thái rời khỏi Streamlit.

### I. Mất dữ liệu, ghi nhầm, cấp nhầm quyền

1. [QT] Mọi endpoint của trang tự kiểm ở máy chủ: chế độ kho và `kho_ui.la_quan_tri()`; sai → 403 kèm đúng câu nhắc của chế độ máy / máy thành viên. (`8_quan_tri_kho.py:25-32`)
2. [QT] Bản phát hành (`BAN_PHAT_HANH`) không bao giờ là máy quản trị, kể cả khi máy có token kho. (`kho_ui.py:334-335`; `tests/test_dong_goi.py:69`)
3. [QT] Module và bộ định tuyến quản trị không vào gói phát hành, mã phát hành không nhập chúng ở cấp module. (`dong_goi/dong_goi.py:62-65`; `tests/test_dong_goi.py:17, 39`)
4. [QT] Mọi lời gọi kho của trang dùng kết nối tài khoản kho; token không bao giờ ra trình duyệt. (`kho_ui.py:340-347`)
5. [QT] Duyệt yêu cầu: người được cấp quyền là email xác thực từ Drive; API không nhận người gửi hay nội dung yêu cầu từ trình duyệt. (`scripts/kho/yeu_cau.py:62-69`; `kho_ui.py:393-413`)
6. [QT] Yêu cầu không xác thực được người gửi: không có nút Tạo và chia sẻ, API từ chối duyệt, chỉ Từ chối được, có dòng ⚠. (`8_quan_tri_kho.py:115-118, 140`; `tests/test_quan_tri_kho.py:231`)
7. [QT] (mới) Duyệt / từ chối một yêu cầu không còn trong danh sách chờ → 409, không gọi `ket_thuc`, không sinh lại file yêu cầu ở chỗ cũ. (`scripts/kho/yeu_cau.py:89-95`; `scripts/kho/kho.py:629-646`)
8. [QT] Duyệt / từ chối không xóa yêu cầu: ghi `ket_qua` (`xong` / `tu_choi: …`), `xu_ly_luc`, `xu_ly_boi` rồi dời sang `da_xu_ly/`. (`scripts/kho/yeu_cau.py:93-95`; `tests/test_quan_tri_kho.py:243-247`)
9. [QT] Duyệt khi địa bàn đã có → chỉ chia sẻ, câu kết quả mở đầu "Địa bàn đã có từ trước"; duyệt lỗi giữa chừng → yêu cầu vẫn chờ. (`kho_ui.py:408-411`; `8_quan_tri_kho.py:126`)
10. [QT] Thêm người cấp đúng gói bốn thư mục (sửa địa bàn và `_he_thong`, xem `templates` và `chuan`), tắt `writersCanShare`, không gửi thư mời. (`scripts/kho/chia_se.py:40-74`; `tests/test_quan_tri_kho.py:126`)
11. [QT] Gmail sai dạng → không cấp gì, câu "Không thêm được <email>: …". (`scripts/kho/chia_se.py:43-44`; `tests/test_quan_tri_kho.py:186-189`)
12. [QT] (mới) Bỏ quyền: máy chủ kiểm `dia_ban` thuộc danh sách địa bàn của kho và `email` thuộc danh sách quyền loại `user`, khác `owner`; chủ sở hữu không bỏ được. (`8_quan_tri_kho.py:185`; `scripts/kho/chia_se.py:77-86`)
13. [QT] Bỏ quyền mặc định chỉ trên địa bàn đang chọn; thư mục chung chỉ khi tích ô; thư mục chung không có trên kho → tính "không có quyền để bỏ", không lỗi. (`kho_ui.py:1104-1118`; `tests/test_quan_tri_kho.py:129-135`)
14. [QT] Hộp Bỏ quyền nêu đúng email, địa bàn và có / không "và các thư mục chung" theo ô tích tại lúc bấm Xác nhận. (`8_quan_tri_kho.py:205-209`)
15. [QT] Dọn khóa chỉ đưa vào thùng rác khóa đã hết hạn của tài khoản kho và của Gmail đang đăng nhập; khóa còn hạn và khóa của người khác giữ nguyên. (`scripts/kho/khoa.py:142-152`; `tests/test_quan_tri_kho.py:117-118, 300-303`)
16. [QT] Tám thao tác ghi (Tạo và chia sẻ, Từ chối, Thêm người, Bỏ quyền, ▶ Chạy ngay, Cài lịch, Gỡ lịch, Dọn khóa hết hạn) chỉ chạy sau bước Xác nhận nêu rõ sắp làm gì. (`8_quan_tri_kho.py:56-63`)
17. [QT] (mới) Chuỗi do thành viên ghi trên kho (mã, tên, máy, người gửi khai của yêu cầu; tên khóa; tên file; Gmail) hiện dạng văn bản thuần, không qua HTML / Markdown. (`8_quan_tri_kho.py:115-118, 137, 254, 267`)
18. [QT] Tab Chế độ kho chỉ đọc: ứng dụng không đổi biến môi trường hay `data/cau_hinh.json`. (`8_quan_tri_kho.py:285-291`)
19. [BCN] ▶ Cập nhật hôm nay gọi đúng `('Báo cáo ngày', 'bao_cao_ngay.py', ['--dia-ban', <địa bàn>], {'GTDD_DIA_BAN': <địa bàn>})` cho địa bàn tab đang hiển thị, không kèm `--khong-tinh-lai`. (`7_bao_cao_ngay.py:79`; `tests/test_ui_pages.py:866`)
20. [BCN] Trang và API không ghi ô C4 đã có, cột Không sử dụng, sheet BÁO CÁO TỔNG. (`bao_cao_ngay.py:316`)
21. [BCN] Chưa có thôn: cảnh báo, không tạo file, không có nút chạy. (`7_bao_cao_ngay.py:40-43`; `tests/test_ui_pages.py:77-78`)
22. [BCN] Có thôn, chưa có file: mở trang là có file theo mẫu (sheet tổng + mỗi thôn một sheet, đúng thứ tự) kèm câu "Đã tạo file báo cáo theo mẫu … N thôn / TDP (…)". (`7_bao_cao_ngay.py:44-52`; `tests/test_ui_pages.py:857-858`)
23. [BCN] File đã có thì mở trang không tạo lại, không ghi đè — kể cả khi hai tab cùng mở. (`7_bao_cao_ngay.py:44`; `tests/test_ui_pages.py:863-864`)
24. [BCN] File ghi qua file tạm theo pid + `os.replace`; lượt lịch và nút bấm chạy cùng lúc đều mã 0, không còn `.tmp`. (`bao_cao_ngay.py:438-447`; `tests/test_rs_kho.py:1706`)
25. [BCN] Chế độ kho: chỉ lời nhắc; mọi endpoint từ chối; 0 lời gọi Drive / Sheets. (`7_bao_cao_ngay.py:26-29`; `tests/test_giao_dien_kho.py:660`; `tests/test_hieu_nang_kho_ui.py:349`)
26. [TĐ] Trang chỉ ghi mốc; chỉ ghi cho địa bàn có dữ liệu; địa bàn trống không sinh thư mục `tien_do/`. (`tien_do.py:610-611`; `tests/test_ui_pages.py:82`)
27. [TĐ] Mốc cùng ngày ghi đè; trong một phiên trình duyệt không chụp lại khi số đổi; phiên mới thì chụp lại. (`9_tien_do.py:102-106`; `tests/test_ui_pages.py:951-956`)
28. [TĐ] Lỗi ghi mốc không làm hỏng trang; file mốc hỏng bị bỏ qua khi đọc. (`tien_do.py:619-625, 628-639`; `tests/test_tien_do.py:267-271`)
29. [TĐ] Chế độ kho: chỉ lời nhắc, không đọc kho, không ghi mốc. (`9_tien_do.py:24-27`)
30. [Chung] (mới) `dia_ban` nhận từ trình duyệt phải đúng dạng `<tinh>/<phuong>` không dấu và thuộc danh sách địa bàn; sai → 422, không đọc / ghi gì. (`scripts/config.py:105-109, 112-122`)
31. [Chung] Tab đang xem địa bàn A không chạy được thao tác lên địa bàn B do tab khác vừa đổi địa bàn. (`app.py:582-593, 619-624`)
32. [Chung] (mới) `POST` chỉ nhận từ chính ứng dụng: kiểm nguồn gốc / mã chống giả mạo, chỉ nhận JSON, không mở CORS. (rủi ro 1, mục 13 trang Quản trị kho)

### II. Chặn thao tác

33. [Chung] Một việc một lúc: bắt đầu việc khi đang bận → 409 kèm "Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong.", câu còn trên màn hình. (`runner.py:66-70`; `7_bao_cao_ngay.py:81-82`; `8_quan_tri_kho.py:49-53`)
34. [Chung] Cổng chung chặn Tiến độ, Báo cáo ngày, Quản trị kho bằng đúng ba câu: chưa đăng nhập kho / địa bàn chưa được chia sẻ / chưa chọn địa bàn. (`app.py:630-645`)
35. [BCN] Nút ▶ khóa khi có bất kỳ việc nào đang chạy, kèm "Đang có việc khác chạy — chờ xong rồi cập nhật." (`7_bao_cao_ngay.py:77, 83-84`)
36. [BCN] ⏹ Dừng chỉ dừng sau khi bấm Xác nhận dừng, kèm câu cảnh báo hậu quả. (`7_bao_cao_ngay.py:69-73`; `tests/test_rs_cac_buoc.py:711`)
37. [BCN] Ba trạng thái của `bao_cao_ngay.json`: chưa có → "Chưa cập nhật lần nào"; hỏng → cảnh báo nêu tên file, không có câu kia; hợp lệ → hiện. (`7_bao_cao_ngay.py:155-179`; `tests/test_rs_ban_do.py:1101-1133`)
38. [BCN] File báo cáo hỏng (kể cả không phải file zip — A.7) → câu lỗi tiếng Việt nêu cách xử lý; các khối khác vẫn hiện. (`7_bao_cao_ngay.py:104-109`)
39. [BCN] Nhật ký quy chủ hỏng → "Không tính được: …" nêu sheet `NHAT KY`; các khối khác vẫn hiện. (`7_bao_cao_ngay.py:190-194`; `tests/test_rs_ban_do.py:1092-1099`)
40. [BCN] Kết quả việc: mã 0 → "Cập nhật xong sau …"; khác 0 → "Cập nhật dừng / có lỗi sau …", không chữ "mã thoát"; log mở sẵn khi lỗi. (`7_bao_cao_ngay.py:87-91`; `tests/test_rs_ban_do.py:1150`)
41. [BCN] `tinh_lai.loi` có → hộp đỏ "Công thức lỗi sau khi điền: …" (tối đa 5 mục). (`7_bao_cao_ngay.py:176-177`; `tests/test_rs_ban_do.py:1151`)
42. [BCN] Cảnh báo của lần chạy và của bảng tính thử hiện nguyên văn, mỗi cái một hộp, luôn thấy (không nằm trong khối gập đóng). (`7_bao_cao_ngay.py:172-175, 203-206`)
43. [QT] Có việc đang chạy: khóa Tạo và chia sẻ, Từ chối, Thêm người, Bỏ quyền, ▶ Chạy ngay, Cài lịch, Gỡ lịch — ở nút và (mới) ở máy chủ bằng 409. (`8_quan_tri_kho.py:102, 143, 146, 183, 202, 232, 236, 239`)
44. [QT] Có việc đang chạy vẫn bấm được Dọn khóa hết hạn và ↻ Đọc lại. (`8_quan_tri_kho.py:72, 282`)
45. [QT] Thêm người khóa khi ô Gmail trống; Bỏ quyền khóa khi không có ai; Gỡ lịch khóa khi chưa cài lịch; Dọn khóa khóa khi không có khóa hết hạn. (`8_quan_tri_kho.py:183, 202, 239, 282`)
46. [QT] ⏹ Dừng lệnh quản trị qua Xác nhận dừng, kèm cảnh báo "lệnh có thể mới làm được một phần". (`8_quan_tri_kho.py:83-87`; `tests/test_rs_cac_buoc.py:766-768`)
47. [QT] Ba lệnh chạy đúng script, tham số, nhãn: `kho_nhan_so_huu.py` với `[]`, `['--cai-lich']`, `['--go-lich']`. (`8_quan_tri_kho.py:231-239`; `tests/test_quan_tri_kho.py:287, 293, 310`)
48. [QT] Hộp Bỏ quyền có cảnh báo chạy việc nền trước; sau Thêm người luôn có cảnh báo Test users. (`8_quan_tri_kho.py:179-180, 203-204`; `tests/test_quan_tri_kho.py:194, 199`)
49. [QT] Chế độ máy → "Trang này chỉ dùng ở chế độ kho Drive."; máy thành viên → lời nhắc máy quản trị, không tab, không bảng. (`tests/test_quan_tri_kho.py:164-173`)
50. [QT] Lỗi mở kho và lỗi đọc số liệu → hai câu lỗi riêng, không vỡ trang; lỗi đọc quyền một địa bàn → câu riêng, bảng rỗng, phần còn lại vẫn dùng được. (`8_quan_tri_kho.py:35-37, 99-101, 161-163`)
51. [QT] Bản ghi dung lượng lạ dạng → coi như chưa ghi, không vỡ. (`kho_ui.py:1078-1081`; `tests/test_rs_giao_dien.py:430`)
52. [TĐ] Một địa bàn tính lỗi (kể cả file `.xlsx` hỏng — A.6) không làm hỏng địa bàn khác: cảnh báo "Không tính được tiến độ của <địa bàn>: …". (`9_tien_do.py:96-100, 90-91`)
53. [TĐ] Địa bàn đang chọn chưa có dữ liệu → "Địa bàn chưa có kết quả bước nào — …" + bảng mọi địa bàn; không ô số, không tab. (`9_tien_do.py:114-118`; `tests/test_ui_pages.py:79-81`)
54. [TĐ] Địa bàn đang chọn tính lỗi → tiêu đề "Tiến độ" + bảng mọi địa bàn + cảnh báo, không có câu của dòng 53. (`9_tien_do.py:109-117`)
55. [HĐ] Trang mở được khi chế độ kho chưa đăng nhập và khi chưa chọn địa bàn. (`app.py:630, 635, 640`)
56. [HĐ] Bản phát hành: máy chủ không trả 4 câu `CAU_QUAN_TRI` (còn 72 câu) và đoạn "Máy quản trị — trang Quản trị kho" của mục 3b. (`huong_dan.py:272-273, 550-551, 564`; `tests/test_dong_goi.py:78`)
57. [Chung] Không câu nào trên trang lộ đường dẫn code, lệnh, tên lớp lỗi Python, mã thoát. (`ui/core/thong_bao.py:51-95`; ngoại lệ đang có: A.1)

### III. Hiển thị và số liệu

58. [TĐ] Phần trăm làm tròn kiểu Python: `13/40` → `32 %`, `2/70` → `3 %`, `5/7` → `71 %`, `1/3` → `33 %`. (`9_tien_do.py:40-41, 73`; `tests/test_ui_pages.py:911-912, 930`)
59. [TĐ] Sáu ô số đúng nhãn, giá trị, dòng phụ: Thửa Bước 1 (`còn N cần quy chủ`), Hồ sơ quét, Đã OCR (`còn N`), Dòng đã kiểm `a/b` (`còn N`), Báo cáo Bước 5, Đã thu GCN (sổ) (`+N ngoài phân loại`). (`9_tien_do.py:121-141`; `tests/test_ui_pages.py:913-917`)
60. [TĐ] Bốn thanh: chữ "<Nhãn>: a/b (p %)"; thanh kẹp ở 100 % nhưng chữ ghi số thật; mẫu số 0 thì không vẽ thanh đó. (`9_tien_do.py:70-74, 143-148`)
61. [TĐ] Bốn tab đúng nhãn và thứ tự: Quy chủ và phân loại · Hồ sơ OCR theo thôn · Theo thời gian · Mọi địa bàn. (`9_tien_do.py:150`; `tests/test_ui_pages.py:929`)
62. [TĐ] Bảng Phân loại Bước 1: bốn nhóm + dòng Tổng; Chưa quy chủ = cần quy chủ − đã quy chủ. (`9_tien_do.py:162-165`; `tests/test_ui_pages.py:941-943`)
63. [TĐ] Bảng theo thôn: rộng cả trang, đủ dòng, ô tự xuống dòng, cột số trước hai cột tờ, dòng `(chưa gán thôn)` ở cuối; tờ 2 cấp dạng "1, 3" / "4-6", tờ 3 cấp dạng "<xã cũ>: 11, 13". (`9_tien_do.py:186-192`; `tests/test_ui_pages.py:934-937`)
64. [TĐ] Chưa thôn nào gán tờ → câu chỉ cách gán ở ✎ Danh sách; bảng vẫn hiện. (`9_tien_do.py:183-185`)
65. [TĐ] Định nghĩa số: Thửa Bước 1 tính cả UBND; Đã thu GCN (sổ) chỉ sheet THEO DÕI; sheet HỒ SƠ OCR tính riêng; phiên `ddk_` không cộng vào hồ sơ GCN. (`tien_do.py:96-136, 370-384, 472-475`; `tests/test_tien_do.py:136-137, 153-155, 162`)
66. [TĐ] Câu Việc tiếp theo giữ nguyên từng câu, không có `.py`, `python`. (`tien_do.py:427-449`; `tests/test_tien_do.py:170-182`; `tests/test_ui_pages.py:920-922`)
67. [TĐ] Bảng thôn của tab OCR đủ 11 cột; ô Đơn ĐKĐĐ "n hồ sơ, m dòng chưa kiểm"; ô Báo cáo gần nhất "<giờ> · đạt" / "<giờ> · chưa đạt" / chỉ giờ. (`9_tien_do.py:206-211`)
68. [TĐ] Bảng Mọi địa bàn: ô Thửa Bước 1 dạng "110 — 70 có chủ / 40 cần quy chủ"; "chưa có sổ"; "chưa có dữ liệu"; "1 thửa, 1 đã thu GCN". (`9_tien_do.py:77-89`; `tests/test_ui_pages.py:80, 911-912`)
69. [TĐ] Biểu đồ: thứ tự nhóm / thôn / kỳ theo danh sách (không xếp chữ cái); kỳ trống vẫn có trên trục tới hôm nay; màu theo `MAU_TRANG_THAI` / `MAU_XAM`; không có biểu đồ Thửa phân loại Bước 1 theo kỳ; đủ dữ liệu có 8 biểu đồ (thêm 1 khi có từ 2 mốc). (`9_tien_do.py:17-20, 44-58, 251-253`; `tests/test_ui_pages.py:927, 950`)
70. [TĐ] Tiêu đề theo kỳ dạng "**Hồ sơ OCR mới** — cộng dồn 7 hồ sơ", "**Lần xuất báo cáo Bước 5** — cộng dồn 2 lần"; Tuần là mặc định; đổi sang Tháng không lỗi. (`9_tien_do.py:247-258`; `tests/test_ui_pages.py:925-927, 948-950`)
71. [TĐ] 0 mốc / 1 mốc / từ 2 mốc: đúng ba cách hiện; câu một mốc ghi "dòng đã kiểm" = chỉ Đã kiểm (B.9). (`9_tien_do.py:273-289`; `tests/test_ui_pages.py:945`)
72. [TĐ] ↻ cho số mới ngay trong lượt bấm và không chụp lại mốc. (`9_tien_do.py:112-113`; `tests/test_ui_pages.py:953-956`)
73. [TĐ] Mọi giờ hiện `dd/mm/yyyy HH:MM` theo giờ máy; phiên thiếu `tong_ket.json` có đuôi "(đang chạy)". (`9_tien_do.py:36-37, 238`; `tien_do.py:408`)
74. [BCN] Sáu ô số: Mục tiêu = B3, trống thì tổng C4; dấu chấm ngăn nghìn; "—" khi không có; dòng phụ "p % mục tiêu", "p % cần quy chủ". (`7_bao_cao_ngay.py:111-122`; `tests/test_ui_pages.py:861`)
75. [BCN] Bảng tổng hợp mỗi thôn một dòng + dòng TỔNG CỘNG; Còn cần quy chủ = max(0, cần − đã). (`7_bao_cao_ngay.py:123-133`)
76. [BCN] Bảng theo ngày: mới nhất trên cùng; lũy kế cộng dồn khớp SUMIF của file; chú thích "N dòng ngày, tổng số hồ sơ (C4): <số | chưa điền>". (`7_bao_cao_ngay.py:136-152`; `tests/test_ui_pages.py:878`)
77. [BCN] Một kiểu ngày giờ `dd/mm/yyyy [HH:MM]` trên cả trang. (`7_bao_cao_ngay.py:57, 164`; `tests/test_rs_cac_buoc.py:698-709`)
78. [BCN] Dòng "Lần cập nhật gần nhất: <giờ> — ngày <ngày> — máy <máy>[ (<email>)]" + bảng số ghi (đóng sẵn) + "Chưa có số liệu, giữ nguyên: …". (`7_bao_cao_ngay.py:163-173`; `tests/test_ui_pages.py:876-877`)
79. [BCN] Khối tính thử: mở sẵn khi chưa có lần cập nhật hoặc json hỏng; ↻ Tính lại có tooltip và tính lại ngay; nhớ 10 phút và theo số việc đã xong; "Chưa có số liệu: …". (`7_bao_cao_ngay.py:182-206`; `tests/test_ui_pages.py:860, 862`; `tests/test_rs_cac_buoc.py:723`)
80. [BCN] Tải file: tên `BAO_CAO_HANG_NGAY.xlsx`, nội dung đọc lúc bấm, lỗi bằng câu tiếng Việt. (`7_bao_cao_ngay.py:58`)
81. [BCN] Đang chạy: "Đang cập nhật báo cáo… (N phút M giây)" + 30 dòng log cuối, tự làm mới trong 3 giây; xong thì cả ba khối đọc được tải lại. (`7_bao_cao_ngay.py:61-74`)
82. [BCN] Nơi khác biết việc này: thanh bên "Đang chạy: Báo cáo ngày (…)"; trang Chạy bước trỏ "log ở trang Báo cáo ngày". (`app.py:216-221`; `ui/trang/chay_buoc.py:731-735`; `tests/test_ui_pages.py:870-871`)
83. [HĐ] 76 câu (bản phát hành 72), 5 nhóm đúng thứ tự, số câu 12 / 13 / 30 / 5 / 16; mỗi câu một khối gập đóng sẵn. (`huong_dan.py:286-551`; `tests/test_ui_pages.py:103-105, 128-130`)
84. [HĐ] Tìm: không dấu, không phân biệt hoa thường, mọi từ đều phải có (chuỗi con) trong câu hỏi + trả lời; ra đúng tập của `tim_hoi_dap`; câu khớp mở sẵn; nhóm rỗng ẩn. (`huong_dan.py:554-570`; `tests/test_ui_core.py:181-202`; `tests/test_ui_pages.py:137-141`)
85. [HĐ] Chú thích dưới ô tìm: câu mở đầu / 'N câu khớp "<chuỗi>"' / 'Không có câu nào khớp "<chuỗi>" — thử ít chữ hơn.' (`6_huong_dan.py:16-19`; `tests/test_ui_pages.py:142-144`)
86. [HĐ] Ô Mục: "Toàn bộ hướng dẫn" + 9 mục (không có 9. Hỏi đáp); chọn một mục chỉ hiện mục đó, bắt đầu bằng "## <tiêu đề>". (`6_huong_dan.py:31-41`; `tests/test_ui_pages.py:134-154`)
87. [HĐ] Hỏi đáp trong ứng dụng ≡ mục 8 của `docs/HUONG_DAN_SU_DUNG.md` từng chữ. (`tests/test_ui_pages.py:112-114`)
88. [HĐ] Markdown: bảng, khối mã, danh sách hiện đúng; chữ giữ chỗ `<…>` ngoài dấu mã vẫn hiện; hai URL trần thành link. (`huong_dan.py:113, 167, 187, 330, 454`)
89. [HĐ] Ví dụ đường dẫn của mục 3 theo địa bàn đang chọn; chưa chọn → `bac_ninh/viet_yen`. (`6_huong_dan.py:10`; `huong_dan.py:58, 61`)
90. [HĐ] url `huong_dan` vẫn mở được trang. (`app.py:206`; `6_huong_dan.py:1`)
91. [QT] Bốn tab đúng nhãn kể cả biểu tượng. (`8_quan_tri_kho.py:104`; `tests/test_quan_tri_kho.py:179`)
92. [QT] Khối việc: hộp vàng "Đang chạy: <nhãn> (<thời gian>)" + 40 dòng log, làm mới trong 2 giây; xong → "<nhãn>: xong sau …" / "<nhãn>: dừng / có lỗi sau …" + log 80 dòng, mở sẵn khi lỗi; việc khác chạy → một dòng nhắc. (`8_quan_tri_kho.py:75-95`; `tests/test_quan_tri_kho.py:288, 297-298`)
93. [QT] Câu kết quả của các thao tác giữ nguyên văn (mục 9.13 phía trên). (`8_quan_tri_kho.py:124-128, 135-137, 176-180, 193-200, 276-278`)
94. [QT] Giờ của Drive / khóa / bản ghi dung lượng / giờ gửi yêu cầu hiện theo giờ máy, không chữ UTC. (`8_quan_tri_kho.py:116, 227, 254, 267`; `tests/test_rs_cac_buoc.py:754-760`)
95. [QT] Bảng quyền: tên vai tiếng Việt, ✓ chờ nhận sở hữu, quyền không có email hiện loại; ô chọn bỏ quyền không gồm chủ sở hữu. (`8_quan_tri_kho.py:165-166, 185`; `tests/test_quan_tri_kho.py:183-184`)
96. [QT] Dòng lịch đủ ba dạng: chưa cài / đã cài kèm chu kỳ, trạng thái, lần cuối → kết quả / có lịch nhưng không đọc được chi tiết. (`quan_tri_kho.py:57-65`; `tests/test_quan_tri_kho.py:273, 307`)
97. [QT] Lượt chạy theo lịch gần nhất: hộp xanh / đỏ theo có lỗi hay không, kèm khối gập log (mở sẵn khi lỗi); chưa có log → câu nhắc. (`8_quan_tri_kho.py:218-225`; `tests/test_quan_tri_kho.py:274`)
98. [QT] Dung lượng: thanh "Kho: x GB / y GB" (không giới hạn → một dòng) + hộp theo mức 80 % / 95 % với câu của `danh_gia_kho`. (`8_quan_tri_kho.py:241-245`; `scripts/kho/dung_luong.py:61-70`)
99. [QT] File chờ về kho: "N file app tạo chưa thuộc kho", bảng theo Gmail (nhiều file trước) + khối Từng file; không có → "Mọi file app tạo đã thuộc tài khoản kho." (`8_quan_tri_kho.py:246-257`; `quan_tri_kho.py:68-76`; `tests/test_quan_tri_kho.py:276-278`)
100. [QT] Tab Khóa: "A khóa đang giữ, B khóa hết hạn chưa dọn", bảng 5 cột với trạng thái còn hạn / hết hạn; trống → "Không có file khóa nào trên kho." (`8_quan_tri_kho.py:261-270`; `tests/test_quan_tri_kho.py:279-281`)
101. [QT] Sau mỗi thao tác, bảng liên quan cập nhật ngay; ↻ Đọc lại bỏ mọi danh sách; lệnh quản trị xong thì số liệu kho được đọc lại. (`kho_ui.py:112-115, 131-151, 363, 412, 420, 1100, 1117, 1130`; `tests/test_quan_tri_kho.py:197, 206, 248-249`)

## E. Độ tin cậy của bản đặc tả theo từng mục

Đã mở mã đối chiếu khoảng 200 chỗ dẫn `file:dòng` của bản đặc tả (toàn bộ số dòng hàm trong `tien_do.py`, `bao_cao_ngay.py`, `huong_dan.py`, `quan_tri_kho.py`, `kho_ui.py`, `scripts/kho/*.py`, `runner.py`, `config.py`; các dòng `app.py`; mọi tên và số dòng test ở các mục 10; các dòng tài liệu ở các mục 11). Số dòng đều khớp, trừ `dong_goi/dong_goi.py:64-66` (thực tế `:62-65`) và một dòng tài liệu trôi ở 87b3579 (mục C). Về nội dung: 13 khẳng định sai hoặc thiếu chính xác (mục A), còn lại xác nhận đúng — trong đó có các khẳng định then chốt: lệnh và môi trường của ▶ Cập nhật hôm nay; ba nhãn `QT.NHAN` và tham số ba lệnh; danh sách nút bị khóa khi bận; điều kiện ẩn nút Tạo và chia sẻ; thuật toán tìm không dấu; 76 câu / 5 nhóm / 4 câu quản trị (đếm lại bằng AST); cổng `app.py:630-645` và ngoại lệ theo tên trang; khóa nhớ đệm theo `dau_vet` và thứ tự "đọc trước, xóa nhớ sau" của nút ↻; `13/40` → `32 %`.

| Mục của bản đặc tả | Độ tin cậy | Lý do |
|---|---|---|
| Điều chung (đầu file) | vừa | Cổng, runner, url đúng từng dòng; hai câu "luôn" sai (A.1, A.2) và thiếu chốt đổi địa bàn ở tab khác (B.1). |
| Tiến độ — mục 1–3, 8 (bố cục, nhãn, biểu đồ) | cao | Nhãn, tooltip, cột, màu khớp `9_tien_do.py`; sót nhánh địa bàn đang chọn tính lỗi (A.3). |
| Tiến độ — mục 4–7 (trạng thái, API, việc lâu, chế độ) | vừa | Nhớ đệm và lỗi ↻ tả đúng; đề xuất cờ mốc cấp máy chủ đổi hành vi (A.5). |
| Tiến độ — mục 9 (quy tắc) | vừa | Quy tắc 3 không đúng với file hỏng (A.6); thiếu ghi mốc không nguyên tử (B.8). |
| Tiến độ — mục 10–13 (test, tài liệu, độ lớn) | cao | Tên test, số dòng, điều test canh đều khớp. |
| Báo cáo ngày — mục 1–3 (bố cục, chuỗi) | cao | Chuỗi nguyên văn khớp; lệch vị trí cảnh báo (A.8) và điều kiện mở khối (A.9). |
| Báo cáo ngày — mục 4–8 | cao | Lệnh, môi trường, nhớ đệm, bảng chế độ khớp mã; thiếu chuyện địa bàn của việc (B.18). |
| Báo cáo ngày — mục 9 (quy tắc) | vừa | Điểm 5 và điểm 7 sai một phần (A.10, A.7); thiếu các trường hợp mã thoát 1 (B.20). |
| Báo cáo ngày — mục 10–13 | cao | Bảng test đủ và đúng; rủi ro nêu xác đáng. |
| Hỏi đáp — cả phần | cao | Số liệu đếm lại khớp, thuật toán tìm, ngoại lệ cổng, bảng quan hệ với tài liệu đều đúng; chỉ sai chi tiết "tải một lần" (A.12). |
| Quản trị kho — mục 1–4 (bố cục, chuỗi, trạng thái) | cao | Mọi chuỗi và điều kiện khóa nút khớp `8_quan_tri_kho.py`; quy ước bỏ nhớ khớp `kho_ui.py`. |
| Quản trị kho — mục 5–9 (API, chế độ, quy tắc) | vừa | Đúng hướng (cổng ở máy chủ, không tin người gửi từ trình duyệt) nhưng thiếu ba chốt phía máy chủ (B.32–B.34). |
| Quản trị kho — mục 10–13 (test, tài liệu, rủi ro) | vừa | Bảng test đúng; rủi ro 3 tả sai cơ chế (A.13); thiếu rủi ro chèn dữ liệu thành viên vào Markdown / HTML (B.4). |
