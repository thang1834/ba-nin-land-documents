# Bảng việc chung

Một chỗ theo dõi mọi việc còn lại của dự án (lập 29/11/2026 theo lời người dùng: "ghi lại kế hoạch và bàn giao vào 1 cái cho dễ quản lý, khi nào xong mục nào thì đánh dấu"). Gộp hai nguồn:

- [ke-hoach-cai-thien.md](ke-hoach-cai-thien.md) — 65 mục KT / CN / PC / UX / BM / VH (duyệt 28/11/2026). Lý do và cách kiểm của từng mục vẫn ở file đó; ở đây chỉ trạng thái.
- [ke-hoach-rust.md](ke-hoach-rust.md) — lộ trình chuyển sang Rust và gỡ Python; phần còn lại kiểm kê lại trên `main` f5d985d5 ngày 29/11/2026 (bàn giao phiên 25/11/2026 cộng các PR gộp sau đó).

**Quy ước:** `[x]` xong (kèm số PR), `[~]` làm một phần (ghi phần còn), `[ ]` chưa làm. PR nào làm xong một mục thì sửa dòng của mục đó **trong cùng PR**. Mục cần người dùng chốt hay làm tay nằm ở mục 1 — chốt xong thì chuyển dòng xuống mục tương ứng. Thứ tự trong mục 2 và 3 là thứ tự định làm. Bàn giao giữa các phiên (khi hạn mức dùng tới 90–95 %) không chép lại danh sách này — chỉ ghi trạng thái tức thời của phiên (việc dở, nhánh, lượt CI) ngoài kho và trỏ về đây.

<<<<<<< HEAD
Tổng 01/12/2026: kế hoạch cải thiện **49 xong · 8 một phần · 5 chưa làm · 2 chờ người dùng · 1 bỏ** (65); máy chủ **283 / 287** tuyến có bản Rust (đếm bằng `scripts/dem_tuyen.py`).
=======
Tổng 01/12/2026: kế hoạch cải thiện **49 xong · 8 một phần · 5 chưa làm · 2 chờ người dùng · 1 bỏ** (65); máy chủ **282 / 287** tuyến có bản Rust (đếm bằng `scripts/dem_tuyen.py`).
>>>>>>> origin/main

## 1. Cần người dùng

### 1.1 Cần chốt

- [ ] **VH-6** — trả lại lượt kiểm nhanh tự chạy mỗi PR trên máy riêng (sau BM-3).

Đã chốt 29/11/2026 (chuyển xuống mục 3.1):

- **KT-1** — người dùng: "khi những phần nào đã kiểm chứng, so sánh chạy ổn rồi thì chuyển từng phần sang chạy bằng rust luôn" — không chờ một ngày chung; từng tuyến đủ điều kiện thì chuyển.
- **PC-2** — "Đặt khoá mã hoá bản sao lưu CSDL trước khi tải lên drive": khóa đặt ở máy chủ trước (gợi ý của kế hoạch, mục 11).
- **BM-3** — "cách ly máy chạy CI khỏi dữ liệu thật": tài khoản Windows riêng cho máy chạy trên máy chính (gợi ý của kế hoạch). Tạo tài khoản cần quyền quản trị Windows — người dùng chạy script.
- **Caddyfile HSTS** (29/11/2026 tối) — áp dụng ở lượt đưa lên tối 29/11, giữ `max-age=31536000; includeSubDomains` (#833): sinh lại Caddyfile bằng `cai_dat.sh --cai-dat`; trước đó kiểm banin.id.vn không có tên miền con nào chạy HTTP thuần.
- **`pg_stat_statements`** (29/11/2026 tối) — bật ở lượt đưa lên tối 29/11 (`shared_preload_libraries`, khởi động lại PostgreSQL vài giây, rồi `CREATE EXTENSION`); phần còn của PC-1 (mục 3.1) không đổi.
- **GĐ7** (29/11/2026 tối) — hoãn tới sau GĐ6 (gỡ Python); phần *Dọn cấu trúc sau GĐ6* vẫn làm sau khi gỡ Python như [ke-hoach-rust.md](ke-hoach-rust.md).
- **Alembic → sqlx** (29/11/2026 tối) — duyệt cả 4 bước của `rust/README.md` mục *CSDL: migration sqlx* (#924): song song ngay khi gộp #924; sau 1–2 tuần không lệch thì `banin-csdl danh-dau` (#928) + `cap_nhat.sh` / `cai_dat.sh` gọi `banin-csdl len`, ngừng revision Alembic; gỡ Alembic cùng đợt gỡ Python.
- **BM-13** — "ok, nhưng trên drive thì giữ alll nhé": ảnh Tiếp nhận đã chuyển / hủy 30 ngày, bản cũ `_cu_*` / `_xoa` / `_thu_hoi` 90 ngày (ntfy), `tn_lich_su` 90 ngày, `nhat_ky` 24 tháng; hồ sơ chính giữ suốt dự án, xóa ảnh 12 tháng sau bàn giao bằng lệnh quản trị viên; lệnh xóa theo hồ sơ (ẩn danh); Drive giữ tất cả; mọi phần tự xóa có chạy thử, mặc định tắt.

- **Ảnh / PDF / OCR của máy chủ** (01/12/2026) — đẩy sang máy thợ, duyệt cả 5 khuyến nghị: mờ / tối Rust trên máy chủ, đọc vùng mã `banin-ocr` trên máy chủ, không có máy thợ thì chỉ cảnh báo, ảnh CCCD / GCN qua máy thợ có điều kiện (không LLM, xóa ngay, BitLocker), In PDF Nhập đơn Rust gọi Chromium (`docs/ke-hoach-rust.md` GĐ5).

### 1.2 Làm tay / thử trên máy thật

- [ ] **CN-6** — nghiệm thu các phần "chưa thử / thí điểm": Chia / Gộp với phiên thật, trang chụp trên iPhone thật, Phiếu kê thửa với chữ viết tay thật (cả phiếu nhiều trang, #861), Đổi tên theo mã GCN, cắt giấy / làm rõ PDF.
- [ ] Đọc bản đồ trên máy có MicroStation thật.
- [ ] Máy quản trị: `git pull` rồi `cai-tu-chay` (#841); KT-7: BitLocker, lượt kéo bản sao đầu, đăng ký lịch 01:30 (#843).
- [ ] **VH-8** — máy quản trị: sinh khóa ký (`python trung_tam/trien_khai/phat_hanh_tho.py --sinh-khoa-ky`), sao khóa bí mật cất ngoại tuyến, PR thêm dòng khóa công khai vào `rust/crates/tho/khoa_ky.txt`, chờ `rust.yml` dựng rồi phát bộ đầu có chữ ký; xem một máy thợ lên được bộ đó và lần phát sau vẫn nhận (#912).
- [ ] Cập nhật các máy thợ sau lần đưa lên tới (#832, #839, #840, #847, #850, #883); máy thợ mới cài bằng *Mã cài máy thợ* (#859).
- [ ] Dọn rác trên máy chính: CSDL thử thừa (`DemoProj`, `DemoProj_Fresh_Test`, `banin_thu_gd8`, `banin_web_thu`, `banin_thu_1..4` và các bản `_gwN` khi không phiên nào dùng), thư mục dựng / worktree cũ (script dọn rác ngày 29/11/2026 ở thư mục `dev` của máy chính), thư mục tạm `sb_*` trong `%TEMP%`.
- [ ] Máy chính, việc thử kiểm đầu-cuối trình duyệt (PC-6, 29/11/2026): đã cài `playwright` 1.65.2 + `greenlet` 3.5.6 vào **Python chung** của máy (không phải môi trường riêng) và Chromium headless shell của nó (`%LOCALAPPDATA%\ms-playwright\chromium_headless_shell-1255` khoảng 290 MB, `ffmpeg-1013`; các thư mục khác ở đó là của công cụ khác). Giữ nếu còn chạy kiểm này trên máy; không thì gỡ hai gói (`pip uninstall playwright greenlet`) và xóa hai thư mục đó.

## 2. Lộ trình Rust còn lại

Đã xong tới 29/11/2026: mọi PR của bàn giao 25/11/2026 (#741 #742 #743 #745 #747 #748 #749 #750 #751 #753 #754 #756); SQL ghép tên bảng của `van_hanh`; `banin buoc-4` OCR; `banin doi-ten-gcn` (#847); `xuat-ban-do` bằng Rust (bật bằng biến); máy thợ tự cập nhật nhị phân Rust + tuyến tải bản cho khóa thợ; gói cài một tệp `banin-cai`; tuyến Google Sheet / chia sẻ, đồng bộ Sheet nền, sao lưu Drive bằng Rust; cửa bật `so *` trên máy chủ thật.

- [x] `PUT dia-ban/{id}/da-lam` (ô Tổng hợp thửa đã xử lý — file phải qua LibreOffice thì Python).
- [ ] Nhập đơn còn lại: `GET don/in`, nhóm `nhap-don` (ảnh, pdf, dựng đơn, lưu hồ sơ, mở đơn đã lưu, Word / PDF / đọc phiếu kê thửa — sinh PDF / xử lý ảnh không trùng byte, ở lại Python). Xong: Word đơn đã lưu, phiên đơn (hỏi / mở khi không còn ảnh phải xử lý), HTML phiếu kê thửa, mở đơn đã lưu (trừ đơn điện thoại gửi / chỉ có GT.pdf), dựng đơn (cả lượt in PDF), PDF đơn / phiếu (Chromium từ Rust — GĐ F mục 1). In cả ngày (ghép bằng `lopdf` — GĐ F mục 2). Lưu vào hồ sơ đơn ĐKĐĐ (`nhap_don_ho_so.rs`, 02/12/2026 — kiểm / đếm trang PDF bằng `lopdf`; đơn đang mở còn ảnh phải xử lý / thẻ phải đọc lại bằng OCR thì Python). Nạp ảnh (02/12/2026, nhánh `claude/rust-nhap-don-anh`): thẻ cắt trên trình duyệt, QR + chữ ký trên cửa Rust, việc `anh_don` của máy thợ (làm rõ, chữ in) + vùng mã QR cắt từ ảnh gốc gửi kèm (đọc trước thẻ 1012 px), câu nhắc có / chưa có máy thợ, `anh_don` nhận mặc định. **CHƯA BẬT** trên máy chủ thật (người dùng chốt 02/12/2026): chỉ thêm dòng công tắc `rust POST /api/v1/dia-ban/{id}/nhap-don/anh` sau khi đã đo trên điện thoại thật tỉ lệ đọc được mã QR (thẻ 1012 px + vùng mã QR gốc) không kém bản Python; tới lúc đó trang gửi ảnh gốc như trước (cờ header `X-BaNin-Anh-Don` của cửa); ảnh chưa cắt / PDF / ảnh thô app gửi vẫn Python. Word phiếu xong (crates/docx, so C14N); đọc phiếu xong 02/12/2026 — việc `doc_phieu` của máy thợ (bản Rust của tuyến chỉ bật đích danh sau khi cài máy thợ Rust).
- [x] Hai tuyến `nhap` còn lại: `PUT nhap/dia-ban`, `PUT nhap/dia-ban/{id}/don`.
- [x] Tuyến máy thợ của `trung_tam/routers/tho.py` — đã chuyển 29/11/2026: `PUT …/ho-so-quet`, `PUT …/ban-do/dgn`, `GET …/tep/tai`, `GET /viec/{id}/anh/{sha256}`, `PUT …/tep-excel`, xếp việc `day-len`, `ocr/tao-lai`, `ban-do/doc`, `doi-ten/doc`, `doi-ten/doi`, Bước 1 `buoc-1/ngu-canh`, `buoc-1/kiem`, `buoc-1`, Bước 4 `ocr/tinh-trang`, `ocr`, kế hoạch đổi tên `doi-ten/ke-hoach`; 01/12/2026: báo xong OCR `ocr-xong`, báo xong tệp `tep-xong` (việc Bước 1 nhường Python). 07/12/2026 (nhóm E+B): `GET /quan-tri/so-do` (số đo — xem PC-1 mục 3.2) và `PUT …/ho-so-quet/zip` (giải nén ZIP hồ sơ quét). Ở lại Python có lý do: Bước 0 `buoc-0` (chạy script + LibreOffice — thành việc của máy thợ, không làm tuyến Rust trung tâm, người dùng chốt 07/12/2026).
- [x] Đăng nhập Google và mã ghép bằng Rust (29/11/2026, `tuyen_ghi/dang_nhap_vao.rs`; giới hạn tần suất chung bảng `gioi_han_dang_nhap` với Python — #856).
- [x] Lịch 23:00 đầy đủ: `banin-may-chu lich-nen bao-cao-ngay` cả lượt (timer `banin-bao-cao-ngay`, khóa lượt chung với Python, Google Sheet, địa bàn nhường gọi Python) — mặc định tắt, bật `banin-van-hanh rust bat lich` (#909); #783 là phần cập nhật từng địa bàn.
- [~] Ảnh / PDF / OCR của máy chủ: người dùng chốt 01/12/2026 **đẩy sang máy thợ** (máy chủ chỉ nhận / lưu byte; mờ / tối và đọc vùng mã bằng Rust trên máy chủ; In PDF Nhập đơn Rust gọi Chromium) — kế hoạch 7 giai đoạn A–G, khoảng 5–7 tuần, ở `docs/ke-hoach-rust.md` GĐ5 mục *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*. Gồm cả phần PDF / ảnh của Nhập đơn còn ở Python. GĐ A khung phía máy chủ xong 01/12/2026: loại việc ảnh (`viec.LOAI_ANH`), `viec_tep` lúc giao việc ảnh, tuyến chỉ-Rust `POST /tho/viec/{id}/anh-xong`, đếm việc ảnh chờ ở thanh bên + `kiem-tra` báo khi chờ quá 4 giờ. Phía `banin-tho` (khung việc `anh_trang`, chỉ nhận khi khai `--loai anh_trang`, test đầu-cuối qua cửa) xong 01/12/2026. GĐ B phần chạy song song (dò thẻ GT + đọc bìa: `TRUNG_TAM_ANH_SO`, việc so + `anh-so`, `python -m trung_tam.anh_so`) xong mã 01/12/2026 — chờ một tuần chạy trên máy chủ thật rồi chuyển hẳn. GĐ G (đọc vùng mã bằng `banin-ocr` qua cửa, #967): mã + test xong 01/12/2026, chưa cài trên máy chủ (`cai_ocr.sh`), chưa so trên bìa thật / đo trên ARM. Còn: GĐ C–F, cài + đo GĐ G. GĐ E (Rà soát) xong phần tuyến (01/12/2026): `trang-anh` bản Rust trùng byte (cỡ từ hộp trang PDF), `anh` trả luồng JPEG nhúng + `x-banin-xoay` (trình duyệt xoay); còn dựng sẵn / dựng bù `anh_ra_soat` trên máy thợ cho trang không phải một ảnh — làm trên khung việc ảnh GĐ A ở PR sau.
- [~] Máy thợ: đã bỏ `trung_tam/tho_phu.py` (#901 — đọc bảng rà soát / hồ sơ gửi, tóm tắt nhật ký, kiểm 9router https bằng Rust). Còn (việc làm tay, mã đã có — `banin-tho cai-tu-chay` ở `rust/crates/tho/src/nen.rs`, gói `banin-cai`): chạy `cai-tu-chay` thay tác vụ Task Scheduler trên máy thợ thật; thử tự cập nhật nhị phân trên máy thợ thật.
- [~] Alembic → sqlx migrate: phần nền xong (#924 — `rust/crates/csdl`: migration gốc = Alembic head, `banin-csdl len|xem`, test so lược đồ). Cách chuyển đã chốt 29/11/2026 tối (rust/README.md mục *CSDL: migration sqlx*): song song từ khi gộp #924 (mỗi revision Alembic kèm một migration sqlx); sau 1–2 tuần song song không lệch mới chạy `banin-csdl danh-dau` trên CSDL thật (lệnh đã viết — #928, chưa nối `cap_nhat.sh`) và cho `cap_nhat.sh` / `cai_dat.sh` gọi `banin-csdl len`, ngừng revision Alembic; gỡ `trung_tam/migrations` + `alembic` cùng đợt gỡ Python. Còn: hai bước sau đó, và bỏ venv / pip (làm cuối, khi mọi tuyến và việc nền đã có Rust).
- [ ] Gỡ Python khỏi máy chủ thật sau 30 ngày chạy Rust ổn; tạo nhánh `python-cuoi` ngay trước PR gỡ Python đầu tiên.
- [x] Công cụ một lần bản Rust — ưu tiên thấp: `dang_nhap_drive.py` → `banin dang-nhap-drive` (#936), `scripts/doi_ten_bang_ra_soat.py` → `banin doi-ten-bang-ra-soat` (#947), `don_anh_trang.py` → `banin don-anh-trang`, `don_cu.py` → `banin don-cu` (#950; lịch Task Scheduler, ntfy nhường bản Python); bật bằng `BANIN_LENH_RUST`, kiểm kê `scripts/*` ở mô tả #947. Không chuyển: `chuyen_cau_truc_du_lieu.py` — chỉ dùng cho cây dữ liệu trước 24/10/2026, gỡ cùng đợt gỡ Python (chốt 01/12/2026); công cụ đo (`danh_gia_ocr.py`, `cham_anh_dien_thoai.py`, `dem_tuyen.py`) không thuộc mục này. Thêm (người dùng bảo 01/12/2026): `xuat_dia_ban_app.py` → `banin xuat-dia-ban-app` (#957), `kho_dang_nhap.py` → `banin kho-dang-nhap` (01/12/2026).

## 3. Kế hoạch cải thiện

### 3.1 Đang làm / làm tiếp (theo thứ tự)

- [ ] **KT-1** — chuyển cửa Rust sang `rust` từng tuyến (đọc trước, ghi sau). Điều kiện một tuyến: bật `so` ít nhất 3 ngày, ít nhất 20 lần so, không lệch, không lỗi 5xx của cửa. Phiên đưa lên làm ở mỗi lần đưa lên: đọc số so / lệch trên máy chủ, thêm dòng `rust <tuyến>` vào `cua_tuyen.txt`, ghi danh sách tuyến đã chuyển vào đây. Lùi: bỏ dòng hay `banin-van-hanh rust tat cua`.
- [~] **PC-2** — mã hóa bản dump trước khi lên Drive, khóa ở máy chủ (root, 600); khôi phục giải mã được; lượt thử khôi phục Chủ nhật đạt với bản đã mã hóa. Mã xong (bản dump + gói cấu hình mã hóa, lệnh `khoa`, hai bản Python / Rust). Còn: chờ sinh khóa trên Oracle khi đưa lên (`cai_van_hanh.sh`; dựng lại `banin-van-hanh-rust` trước nếu bản Rust đang bật), cất bản sao khóa ở máy quản trị rồi ghi `SAO_LUU_VAN_TAY` vào `van_hanh.env`, `sao-luu` + `khoi-phuc --thu` đạt với bản mã hóa.
- [x] **BM-13** — tự dọn theo tuổi, mặc định tắt (#930): máy chủ `python -m trung_tam.han_luu` (timer `banin-han-luu` 02:40, `TRUNG_TAM_HAN_LUU` = `tat` / `thu` / `bat`) — ảnh Tiếp nhận 30 ngày, `tn_lich_su` 90 ngày, `nhat_ky` 24 tháng qua hàm `nhat_ky_xoa_qua_han` (trigger chỉ-thêm nhận đúng đường đó); máy quản trị `scripts/don_cu.py --tu-dong` mỗi tháng + ntfy; sao lưu thôi bỏ bản cũ vào thùng rác Drive. Lệnh xóa theo hồ sơ (ẩn danh, không xóa Drive) và xóa ảnh 12 tháng sau bàn giao ở trang Quản trị → Hạn lưu, mặc định chỉ đếm, hỏi lại hai bước, mỗi lần xóa một dòng nhật ký (#941: tuyến `routers/quan_tri_xoa.py`, migration Alembic `dcb436a69fc2` + sqlx `0005_an_danh_ho_so.sql`; cửa Rust `tuyen_ghi/quan_tri_xoa.rs` (02/12/2026) làm Xóa ảnh đã bàn giao + xem trước, xóa thật của Xóa theo hồ sơ ở Python; sửa theo kiểm chéo: nhật ký chỉ bỏ dòng gắn với hồ sơ, xóa ảnh bàn giao cần Drive + tệp có trước lần bàn giao, chặn khi có việc OCR mở; lịch sử Thông tin chủ đơn đã tự điền; dòng sổ hai mã chỉ bỏ mã; trigger theo danh sách id). Tệp bỏ khỏi đĩa dưới khóa theo sha256 như Dọn ảnh cũ (#938). Còn (người dùng): bật công tắc trên Oracle và máy quản trị.
- [~] **BM-3** — script `scripts/ci/cach_ly_may_chay.ps1` (#895: tài khoản `banin-ci`, dịch vụ, Deny hẹp ở `.secrets/` + `data/`, tự kiểm hồ sơ người dùng không đọc được; sửa theo kiểm chéo 10 điểm; [bao-tri.md](bao-tri.md) mục 3b). Còn: người dùng chạy script với quyền quản trị (xem trước bằng `-WhatIf`) rồi chạy lại một lượt CI để kiểm; phần (b)–(e) của BM-3 (khóa action, script cài đặt npm…) chưa làm. Sau đó mới tới **VH-6**.

- [x] **PC-5** — lượt nhanh dưới 3 phút, chạy song song 4 tiến trình (cả bộ 30 phút), so Bước 5 hai lượt so được cả tệp kiểm lượt 1 (#866 #877 #890 #894). Ghi chú: tên tệp tới giây của Bước 1 / 4 về lý thuyết cũng có thể chập chờn kiểu này, chưa gặp.
- [x] Test chặn thẻ HTML thuần, ESLint cấu hình Nuxt UI (cuối đợt Nuxt UI 2; người dùng đã chốt có): test `ui/web/tests/thanh-phan-chuan.test.ts` (#897), `npm run lint` trong `npm run check` (#908).
- [x] **UX-10** — rút chữ dài (#889) + câu ghép động dài (17 câu rút, Vitest chặn câu ghép > 100 ký tự; hai câu của báo cáo Bước 5 giữ vì cùng chữ với Python / Rust) và gợi ý phím trong template lấy từ bảng phím (UX-4 sót; `TiepNhanTrungTam.vue` còn chờ).
- [x] **UX-5** — tách tệp giao diện lớn: bước 1 `LuoiHoSo.vue` 789 → 689 dòng (nhớ cột `cot-luoi.ts`, hoàn tác `hoan-tac-luoi.ts` — #919); bước 2 `nhap_don.vue` 1.643 → 1.244 dòng (lưới nhiều thửa `luoi-thua.ts`, nhịp hỏi phiên `hoi-phien-don.ts`, xem PDF `xem-pdf.ts`, tripod `tiep_nhan/dung-tripod.ts` — #927); bước 3 `TiepNhanTrungTam.vue` 904 → 828 dòng (lời gọi máy chủ `api-tiep-nhan.ts`, ảnh trang `anh-trang.ts`, tripod chung, hộp Ghép điện thoại chung với `DonTrungTam.vue` — `chung/HopGhepDienThoai.vue` — #929); bước 4 `ra_soat_ocr.vue` 1.277 → 992 dòng (phần thuần chế độ Bảng `luoi-ra-soat.ts`, ảnh `anh-ra-soat.ts`, lịch sử `lich-su-ra-soat.ts`, phím `phim-ra-soat.ts`, ai đang làm `useDangLamRaSoat`, `HangNutBang.vue`, `HopXoaDongLuoi.vue` — #940); chú thích lịch sử sang [giao-dien.md](giao-dien.md).
- [x] **UX-6** — bố cục màn hẹp và máy tính bảng: thanh bên thành ngăn trượt dưới 860 px, Tiến độ / Sổ theo dõi / Bản đồ dùng được ở 1024 / 768 / 390 px (#896); trang nhập liệu (#949): Rà soát OCR xếp form / lưới trên, ảnh dưới dưới 860 px; Nhập đơn hàng nút xem trước xuống dòng (1024 px trước đó mất nút In / Lưu), hàng ô form giãn khi khung hẹp, tab mẫu đơn cuộn ngang; Tiếp nhận chỉ thêm nút 40 px trên màn cảm ứng; sửa quy tắc xếp của `SplitPane` bắt nhầm thành phần lồng bên trong. Chưa thử máy tính bảng / điện thoại thật, Safari iOS; trang Quản trị (thanh bên riêng 248 px) chưa làm.
- [x] **VH-8** — máy thợ một tệp Rust tự cập nhật (#782 #787 #812 #883), kiểm chữ ký Ed25519 bộ cập nhật + không lùi bản + bộ cài dừng bản cũ theo PID (#912); việc tay ở mục 1.2.
- [ ] **CN-8** — độ tin cậy theo từng trường để giảm rà tay (sau PC-8 bước hai). Đã có: số đo tỷ lệ người sửa theo trường từ lịch sử Rà soát `scripts/ty_le_sua.py` (#958; chỉ đọc, chỉ số tổng hợp; số thật chưa chạy); đối chiếu LLM ↔ RapidOCR từng trường trong Bước 4 Rust, ghi vấn đề "Cần xem theo RapidOCR" (cờ `DOI_CHIEU_TRUONG` tắt sẵn, #960); tô ô "cần xem" ở form / lưới Rà soát OCR (cờ `TO_O_CAN_XEM` tắt sẵn). Còn: chạy số đo thật, chốt ngưỡng rồi bật hai cờ.

### 3.2 Một phần — phần còn lại

- [x] **KT-5** — việc nền ra khỏi tiến trình API (#864; lịch 23:00 cả lượt Rust #909; dò thẻ GT, báo tripod, đồng bộ Sheet Báo cáo ngày qua hàng việc khi `TRUNG_TAM_NEN_HANG_VIEC=1` — #921, xóa ảnh Dọn ảnh cũ — #931; mặc định tắt). Còn việc vận hành trên máy chủ thật: bật ba timer lịch nền (`banin-bao-cao-ngay`, `banin-so-theo-doi-sheet`, `banin-phan-loai-sheet`) và `TRUNG_TAM_NEN_HANG_VIEC=1` — [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 8.
- [~] **PC-1** — quan sát tối thiểu (#819 #911; `kiem-tra` đọc số đo + bảng 10 tuyến chậm nhất mỗi tuần — #935, mặc định tắt): mã yêu cầu, yêu cầu / truy vấn chậm, việc tồn, tuyến số đo, top truy vấn `pg_stat_statements`, *Chép lỗi* kèm mã yêu cầu, báo 5xx / 503 quá ngưỡng; 07/12/2026 (nhóm E+B, người dùng chốt: số đo đưa xuống PostgreSQL, bỏ tệp `TRUNG_TAM_SO_DO_TEP`): cửa đếm mọi yêu cầu rồi ghi bảng `so_do_tuyen` / `so_do_meta` (migration Alembic `25a9fd3e1aa9` + sqlx `0007_so_do_postgresql.sql`), `kiem-tra` đọc từ đó, còn tệp cũ chỉ là đường lui; còn việc vận hành: bật `pg_stat_statements` trên máy chủ thật (khởi động lại PostgreSQL — người dùng chốt làm lúc đưa lên) và chạy migration mới trên CSDL thật.
- [~] **PC-8** — đo chi phí LLM (#796 #850 #855); bước hai có mã sau ba cờ tắt sẵn (nhớ đệm câu lệnh, model nhỏ cho hỏi hướng / trang GT, dải cắt viết tay — 29/11/2026, số ước tính trên dữ liệu giả ở cac-buoc.md mục 5); đo trên hồ sơ thật 01/12/2026 (32 hồ sơ / 161 trang, cac-buoc.md mục 5): (a) không trúng nhớ đệm → không bật, (c) bớt ~10 % token vào trang GCN, E −1 trong dao động → chưa bật (cần lượt lặp), (b) chưa đo — chưa có model nhỏ cùng nhà cung cấp trong 9router.
- [~] **PC-10** — ngân sách cỡ gói, nâng Nuxt UI, đo lại bảng lớn (#836 #868; số đo ở nang-nuxt-ui-4-13.md mục 7); ô chọn hồ sơ của Rà soát OCR đã bật `virtualize` (#915).
- [x] **BM-8** — phiên web trần tuyệt đối, xoay vòng, header cách ly (#833); cookie HttpOnly + chống CSRF (`SameSite=Strict` + `Sec-Fetch-Site` / `Origin`), phiên header cũ tự đổi sang cookie (01/12/2026).
- [~] **BM-10** — giảm ảnh gửi LLM (#850; #855 không đạt, cờ tắt); danh sách loại ảnh được gửi `config.LLM_DUOC_GUI` + cổng ở mọi lời gọi model, hai bản (PR bảng loại ảnh, 01/12/2026). Còn việc tay: người quản trị điền số / ngày văn bản cho phép ([bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 7) và bớt loại ảnh văn bản không gồm.
- [~] **VH-9** — sổ tay sự cố (#800); còn diễn tập khôi phục lên máy mới mỗi quý.

### 3.3 Chưa làm (chưa xếp lịch)

- [ ] **KT-11** — tách file quá lớn khi đụng tới; crate kho SQL cho tuyến mới.
- [ ] **PC-3** — khôi phục tới từng phút (lưu WAL) — chỉ khi cần.
- [ ] **PC-9** — sẵn sàng cho xã / phường thứ hai — khi có xã thứ hai.

### 3.4 Đã xong

- [x] **KT-2** #790 · **KT-3** #862 · **KT-4** #842 · **KT-6** #856 · **KT-7** #843 (việc tay ở mục 1.2) · **KT-8** #789 · **KT-9** #789 · **KT-10** #830
- [x] **CN-1** #799 · **CN-2** #811 · **CN-3** #799 · **CN-4** #841 #920 (bàn giao: ô Đánh dấu khi xuất xong, mặc định tắt) · **CN-5** #869 #900 (Rà soát OCR, lưới nhiều thửa không gắn) · **CN-7** #808 · **CN-9** #795 · **CN-10** #846 (cờ tắt sẵn) · **CN-11** #903
- [x] **PC-4** #837 #867 · **PC-6** #857 #797 #906 · **PC-7** #815 · **PC-11** #820 #838
- [x] **UX-1** #792 · **UX-2** #885 #892 · **UX-3** #788 · **UX-4** #887 #891 · **UX-7** #788 · **UX-8** #828 · **UX-9** #814
- [x] **BM-1** #791 · **BM-2** #797 · **BM-4** #816 #818 · **BM-5** #859 · **BM-6** #791 #923 · **BM-7** #875 · **BM-9** #803 #809 · **BM-11** #861 · **BM-12** #802
- [x] **VH-2** #798 · **VH-3** #801 · **VH-4** #805 · **VH-5** #868 #870 · **VH-7** #872
- Bỏ: **VH-1** (chuyển app OAuth sang In production — người dùng để lại 28/11/2026).

## 4. Đưa lên máy chủ thật

Nhịp chốt 29/11/2026: ban ngày gộp PR liên tục (kiểm chéo + test liên quan trên máy); khi việc hòm hòm (thường buổi tối) báo người dùng, được đồng ý mới chạy một lượt CI đủ trên `main` mới nhất rồi đưa lên. Sửa gấp theo yêu cầu người dùng thì đưa lên ngay với test liên quan.

- Máy chủ thật đang chạy `c6d103af` (29/11/2026 sáng). Lượt tới mang: #877 #879 #881 #882 #883 #884 #885 #886 #887 #888 #889 #890 #891 #892.
- Lượt đưa lên tối 29/11/2026 làm thêm (người dùng chốt): sinh lại Caddyfile (HSTS) và bật `pg_stat_statements` — mục 1.1 *Đã chốt*.

