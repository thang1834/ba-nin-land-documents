# Kế hoạch cải thiện toàn dự án

Trạng thái: **đã duyệt 28/11/2026, đang triển khai theo đợt** (trạng thái từng mục theo dõi ở [bang-viec.md](bang-viec.md)) — người dùng: "VH-1 (P0) bỏ lại còn đâu triển khai hết", "Bộ cài Windows: giữ như cũ", "có đổi màu chữ phụ đậm hơn. Có thể sẽ có người dùng máy tính bảng" (mục 11 ghi từng chốt; lập 28/11/2026 theo yêu cầu "sử dụng last30days để plan cải thiện src, về tất cả khía cạnh từ system design, architecture, ui/ux design, kiểm thử bảo mật, non functional, functional requirement"). Tài liệu này chỉ là kế hoạch: chưa sửa dòng mã nào. Nó **không thay** [ke-hoach-rust.md](ke-hoach-rust.md) — lộ trình chuyển sang Rust (GĐ4–GĐ6) vẫn chạy song song; ở đây chỉ nêu việc cần làm thêm quanh nó. Số dòng trong các dẫn chứng `file:dòng` theo `main` bản `29b7fb4a` (28/11/2026); mã đổi thì số dòng lệch dần.

**Cập nhật trạng thái 29/12/2026 (#1674):** thân bài dưới đây là ảnh chụp số đo và ràng buộc ngày 28/11/2026, giữ nguyên làm lịch sử — một số ràng buộc ở mục 2–3 đã bị thay, không còn là trạng thái hiện tại: cửa Rust đã có bản Rust cho 293/297 tuyến Python (4 tuyến chưa có: `buoc-0` giữ Python + 3 tuyến Chỉ in CCCD mới 29/12/2026), 81/85 tuyến đọc + lệnh bước 1/2 đã mở trên production từ 24/12/2026 (không còn "190 tuyến, chưa bật ở máy nào"); đổi cấu trúc CSDL bằng migration sqlx `rust/crates/csdl/migrations/` 0001–0011, không còn Alembic; CI chạy gần như toàn bộ trên máy GitHub-hosted — Kiểm nhanh bắt buộc mỗi PR, Kiểm tổng chạy tay với 3 shard pytest, máy chính chỉ còn Excel COM thật (không còn CI theo đợt trên máy chạy riêng); sáng/tối đã làm (#1047, vỏ app Windows theo hệ thống 28/12/2026 — bỏ dòng "không đề xuất chế độ tối" ở mục 3); đồng bộ sheet TDP hai chiều đã deploy 18/12/2026 và Mỏ Thổ đã gỡ ánh xạ 26/12/2026. Mốc mới nhất 29/12/2026: `main` `3e6e8d1b`, VPS vẫn `be39821` deploy 08:34 28/12/2026 chưa deploy đợt sau (Chỉ in CCCD #1767 + một nút Chụp CCCD #1768 đã gộp chưa lên production), i18n tới đợt 145 đã gộp (#1815; còn đợt 137 #1803 đỏ và đợt 144 #1814 đang kiểm), tên tiếng Anh đợt 202 đã gộp (#1800; đợt 200–201/203 đang mở chưa gộp), docs audit #1674 phần 1–8 và phần 10 đã gộp (phần 9 chưa push/gộp tại thời điểm recount — không nhảy số, phần 11 làm độc lập), bookkeeping #1715–#1720 đã bổ sung. Trạng thái hiện tại xem [bang-viec.md](bang-viec.md), [trang-thai.md](trang-thai.md), [ke-hoach-rust.md](ke-hoach-rust.md) và [bao-tri.md](bao-tri.md) mục 3b; khi hai nơi lệch nhau thì các tài liệu đó thắng.

Mục lục

1. [Cách lập và giới hạn](#1-cách-lập-và-giới-hạn)
2. [Hiện trạng bằng số](#2-hiện-trạng-bằng-số)
3. [Ràng buộc đã chốt](#3-ràng-buộc-đã-chốt)
4. [System design và kiến trúc](#4-system-design-và-kiến-trúc)
5. [Yêu cầu chức năng](#5-yêu-cầu-chức-năng)
6. [Phi chức năng](#6-phi-chức-năng)
7. [UI/UX](#7-uiux)
8. [Bảo mật và kiểm thử bảo mật](#8-bảo-mật-và-kiểm-thử-bảo-mật)
9. [Vận hành / DevOps](#9-vận-hành--devops)
10. [Lộ trình theo đợt hai tuần](#10-lộ-trình-theo-đợt-hai-tuần)
11. [Việc cần người dùng chốt](#11-việc-cần-người-dùng-chốt)
12. [Nguồn tra cứu 30 ngày](#12-nguồn-tra-cứu-30-ngày)

Cách đọc một mục đề xuất: **mã** (KT kiến trúc, CN chức năng, PC phi chức năng, UX giao diện, BM bảo mật, VH vận hành) · **ưu tiên** P0 (làm ngay, rủi ro mất dữ liệu / lộ dữ liệu / dừng việc) → P3 (khi rảnh) · **công** S (≤ 1 ngày), M (2–5 ngày), L (hơn một tuần) — ước lượng theo nhịp làm hiện tại, chưa đo.

---

## 1. Cách lập và giới hạn

- **Khảo sát mã (chỉ đọc):** bốn lượt đọc độc lập theo mảng (kiến trúc / Rust, bảo mật, vận hành / kiểm thử, giao diện / chức năng) trên `main` `29b7fb4a`, dùng đồ thị `graphify-out/` rồi mới grep; các dữ kiện mức P0–P1 được mở lại file để kiểm trước khi ghi vào đây. Không chạy cả bộ pytest, không dựng Rust, không nối máy chủ thật hay Google thật, không đọc `.secrets/` và dữ liệu thật trong `data/`.
- **Tra cứu 30 ngày (28/10 → 27/11/2026):** skill `last30days` (engine 4.8.0) cho 12 chủ đề kỹ thuật chung — chuyển FastAPI sang axum + sqlx kiểu strangler, Vue 3 + Nuxt UI v4, PWA ngoại tuyến, OCR tài liệu, bảo mật ứng dụng web, chuỗi cung ứng phần mềm, PostgreSQL một máy, máy chạy CI riêng, Tauri, bản đồ nhiều đa giác, kiểm bản viết lại, chi phí LLM. Truy vấn chỉ dùng từ khóa chung, không có tên dự án, tên miền, địa danh hay dữ liệu của người dùng.
- **Giới hạn của lượt tra cứu:** chế độ `doctor` của skill báo nguồn chạy được là Reddit, Hacker News, GitHub; tìm trực tiếp trên Reddit bị từ chối kết nối và ba máy tìm web của engine bị giới hạn tần suất nên Reddit lấy qua kho lưu trữ; X và YouTube chưa bật (cần người dùng cho phép đọc cookie trình duyệt / cài công cụ tải — không tự bật). Hai chủ đề (strangler, kiểm bản viết lại) không có mục nào qua vòng xếp hạng. Phần thiếu được bù bằng tra web thường, ưu tiên nguồn gốc (ghi chú phát hành, blog chính thức). Mỗi nguồn ở mục 12 ghi ngày và mức tin cậy; chỗ chưa xác nhận từ nguồn gốc ghi rõ "chưa xác nhận".
- **Không phải kiểm toán:** phần bảo mật là rà soát tĩnh có lấy mẫu (31 tuyến có tham số id), chưa chạy công cụ quét hay thử xâm nhập — việc đó là mục 8.3.

---

## 2. Hiện trạng bằng số

| Phần | Số đo (28/11/2026) |
|---|---|
| Python | `scripts/` 26.940 dòng, `ui/core/` 9.765, `trung_tam/` 28.546; `tests/` 62.711 dòng trong 179 file, khoảng 1.880 hàm kiểm (README ghi 2.739 ca sau tham số hóa) |
| Tuyến API Python | 268 (108 GET, 101 POST, 39 PUT, 15 DELETE, 5 PATCH) trong 34 file `trung_tam/routers/` |
| Rust | 24 crate, 138.762 dòng (`may_chu` 38.557); 433 `#[test]` + 89 `#[tokio::test]` |
| Cửa Rust | 190 tuyến đã có bản Rust: 69 đọc (`rust/crates/may_chu/src/tuyen/mod.rs:73`), 104 ghi (`tuyen_ghi/mod.rs:142-264`), 17 phát tệp (`tep/mod.rs:75`) — **chưa bật ở máy nào** (`docs/may-chu-trung-tam.md:1295`) |
| Kiểm so hai bản | 54 file (18 `tests/*_rust*.py`, 36 trong `tests/may_chu_trung_tam/`) + bộ ca `rust/crates/loi/ca` |
| Giao diện | 97 file `.vue` (17.479 dòng), 90 file `.ts`; Vitest 76 file, khoảng 614 ca; gói dựng 2,9 MB / 89 tệp; không có kiểm đầu-cuối bằng trình duyệt |
| CSDL | PostgreSQL một máy, 30 migration Alembic; Rust gọi sqlx bằng 522 chuỗi SQL động |
| Máy chủ | một máy ảo ARM 2 nhân / 12 GB: Caddy → `banin-api` (uvicorn một tiến trình, `trung_tam/__main__.py:31`; bể kết nối 5 + 5, `trung_tam/csdl.py:16`) + `banin-tho` + PostgreSQL |
| Sao lưu | `pg_dump` mỗi giờ lên Drive, thử khôi phục tự động mỗi Chủ nhật, báo qua ntfy + Healthchecks (`docs/quan-tri-may-chu.md` mục 3, 4) |
| CI | ba workflow, chạy tay theo đợt từ 25/11/2026 trên máy chạy riêng Windows; cả bộ pytest khoảng 13 phút |

Điểm mạnh nên giữ: sao lưu có thử khôi phục thật; nhật ký chỉ thêm; phiên chỉ lưu sha256; CSP không mở script nội tuyến; kiểm quyền theo địa bàn của đối tượng ở mọi tuyến lấy mẫu; công tắc về Python theo tuyến; bộ kiểm so hai bản dày; mọi nút chỉ có biểu tượng đều có nhãn.

---

## 3. Ràng buộc đã chốt

Các đề xuất dưới đây đã lọc theo những quyết định còn hiệu lực trong [bao-tri.md](bao-tri.md) mục 7 (mốc trước 21/11/2026 ở [luu-tru/moc-quyet-dinh-2026-10-11.md](luu-tru/moc-quyet-dinh-2026-10-11.md)) và [ke-hoach-rust.md](ke-hoach-rust.md):

- Một máy chủ trung tâm trên gói miễn phí; Drive của tài khoản kho giữ bản gốc kho tệp (16/11/2026) và bản sao lưu (15/11/2026, mỗi giờ từ 18/11/2026); báo bằng ntfy + Healthchecks.
- Thay dần sang Rust sau một cửa, công tắc mặc định tắt, đóng băng tính năng ở phần đang chuyển; không làm Clean Architecture đủ bốn lớp (23/11/2026); HTTPS từ Rust dùng rustls + graviola, không ring / aws-lc (25/11/2026); Alembic là nơi duy nhất đổi cấu trúc CSDL tới hết GĐ6.
- Giao diện: chỉ thành phần Nuxt UI, không `alert` / HTML thuần (12/11/2026); mọi bảng có cột STT + sắp / lọc / phân trang (13/11/2026); gọn, đen / trắng / xám, bỏ đường dẫn và câu giải thích dài (12–13/11/2026); gọi theo cấp địa bàn thôn / TDP (27/11/2026).
- OCR bằng LLM qua 9router, RapidOCR trước rồi LLM cho chỗ không chắc (22/10, 27/11/2026); máy chỉ hỗ trợ đọc, người rà soát theo ảnh.
- Cùng địa bàn xem và sửa hồ sơ của nhau, không xóa (24/11/2026).
- CI chạy theo đợt là **tạm thời** tới khi hạn mức GitHub Actions sang kỳ mới (25/11/2026); máy chạy riêng do người dùng chọn (12/11/2026).
- App `ba-nin-quet/` tách riêng, không dùng chung mã.

**Không đề xuất** (đã cân nhắc, không hợp quy mô hoặc trái chốt): nhiều máy chủ / Kubernetes; Prometheus + Grafana đầy đủ; Pinia; chế độ tối; nâng Leaflet 2.0 (còn beta) hay đổi sang MapLibre; TanStack Table v9 (chờ Nuxt UI); PostgreSQL 19 ngay khi mới ra; tự chạy mô hình OCR trên GPU của máy chủ; fail2ban (đã có lý do ở `docs/quan-tri-may-chu.md` mục 5).

---

## 4. System design và kiến trúc

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| KT-1 | Bật cửa Rust trên máy chủ thật theo ba nấc | P0 | M | VH-2, PC-1 |
| KT-2 | Chặn cạn bể kết nối của API Python | P0 | S | — |
| KT-3 | Một nguồn cho logic nhận việc (đang có ba bản) | P1 | M | — |
| KT-4 | Hàng việc: quét việc quá hạn, tách làn ngắn / dài, dừng êm | P1 | M | — |
| KT-5 | Đưa việc nền ra khỏi tiến trình API | P1 | M | KT-4 |
| KT-6 | Giới hạn đăng nhập và nhớ đệm ra khỏi bộ nhớ tiến trình | P2 | S | — |
| KT-7 | Kho tệp: bản sao thứ hai ngoài Drive, chế độ suy giảm khi Drive hỏng | P1 | M | VH-1 |
| KT-8 | Bảng theo dõi tuyến sinh từ mã + tiêu chí "xong" của một tuyến | P1 | S | — |
| KT-9 | Dọn mã sót sau khi gỡ 8501 / đóng gói | P2 | S | — |
| KT-10 | Kiểm mọi câu SQL của Rust chuẩn bị được trên CSDL thử | P2 | S | PC-4 |
| KT-11 | Tách file quá lớn khi đụng tới; crate kho SQL cho tuyến mới | P3 | L | sau GĐ6 |

**KT-1 — Bật cửa Rust theo nấc.**
- Hiện trạng: 190 / 268 tuyến đã có bản Rust nhưng cửa chưa chạy ở đâu (`docs/may-chu-trung-tam.md:1295`, `rust/README.md:23`). Cửa có sẵn công tắc ba chế độ `python | so | rust` đọc lại mỗi giây (`rust/crates/may_chu/src/cong_tac.rs:1-123`), chạy kèm để so cho tuyến đọc (`src/so.rs:1-19`), nhường Python khi lỗi hoặc quá 15 giây (`src/lib.rs:118-136`), và Caddy tự về Python khi cửa chết (`trung_tam/trien_khai/van_hanh.py:688-694`).
- Vấn đề: đang trả đủ chi phí hai bản (mỗi sửa Python phải sửa thêm Rust) mà chưa nhận lợi ích nào; càng để lâu bản Rust càng dễ lệch. Bài tổng kết viết lại curl (17/11/2026) ghi nhận đúng rủi ro này: trong ba tuần bản gốc nhận hơn 300 commit mà bản viết lại không có.
- Đề xuất: nấc 1 — bật cửa, mọi tuyến đọc ở chế độ `so` 7 ngày (người dùng vẫn nhận câu trả lời của Python, cửa ghi chỗ lệch dạng băm, không ghi dữ liệu cá nhân); nấc 2 — 69 tuyến đọc + 17 tuyến tệp sang `rust`; nấc 3 — tuyến ghi theo nhóm trang (Sổ theo dõi → Rà soát → Tiếp nhận → Nhập đơn → Quản trị), mỗi nhóm 7 ngày. Thứ tự trong mỗi nấc xếp theo số đo (tần suất gọi, độ trễ) chứ không theo thứ tự viết.
- Kiểm xong: mỗi nấc 7 ngày không lệch, p95 không chậm hơn Python, không có lỗi 5xx do cửa; lùi được bằng một lệnh `banin-van-hanh rust tat cua`.

**KT-2 — Chặn cạn bể kết nối.**
- Hiện trạng: tài liệu ghi "Chưa sửa": 60 yêu cầu cùng lúc → 40 yêu cầu lỗi 500 sau 32–38 giây vì `QueuePool` hết chỗ (`docs/may-chu-trung-tam.md:1456`); gặp khi nhiều tab cùng tải lại sau lúc đưa bản mới.
- Đề xuất: (a) semaphore bất đồng bộ trước khi mượn luồng (cách tài liệu đã nêu), quá tải thì trả 503 kèm thời gian thử lại thay vì treo rồi 500; (b) giao diện tự thử lại GET có giãn cách (UX-1) và tải lại lệch ngẫu nhiên sau khi có bản mới (UX-8). KT-1 nấc 2 giải gốc cho tuyến đọc.
- Kiểm xong: lặp lại đúng phép đo 60 yêu cầu → không còn lỗi 500.

**KT-3 — Một nguồn cho logic nhận việc.**
- Hiện trạng: câu nhận việc `FOR UPDATE SKIP LOCKED` có ba bản — `trung_tam/viec.py:78-105`, `rust/crates/may_chu/src/tuyen_ghi/viec.rs:414`, `src/viec_nen/lam_viec.rs:153,174`.
- Đề xuất: gom nhận / gia hạn / trả việc vào một chỗ — hàm trong PostgreSQL (thêm bằng Alembic, cả hai bản cùng gọi) hoặc một mô-đun Rust dùng chung cho hai nơi phía Rust và giữ bản Python làm chuẩn tới khi gỡ. Chọn cách một nếu KT-1 kéo dài quá hai tháng.
- Kiểm xong: các file kiểm so hai bản về việc vẫn xanh; đổi quy tắc thuê chỉ sửa một nơi.

**KT-4 — Hàng việc chắc hơn.**
- Hiện trạng: không có tiến trình quét việc quá hạn — việc chỉ về hàng khi có máy hỏi (`docs/may-chu-trung-tam.md:423`); máy làm việc của máy chủ làm từng việc một (`trung_tam/lam_viec.py:93-96`), dừng dịch vụ thì việc treo tới hết hạn thuê 30 phút (`trung_tam/bo_chay.py:75`). Ngày 24/11/2026 người dùng đã gặp "Máy thợ mất liên lạc" với một việc Bước 5 dài.
- Đề xuất: (a) lượt quét định kỳ trả việc hết thuê về hàng và báo khi có việc chờ quá ngưỡng (nối vào `kiem-tra`, PC-1); (b) hai làn — việc ngắn (ghi sổ nền, Bước 2) không xếp sau báo cáo Bước 5 dài; (c) nhận tín hiệu dừng thì trả việc ngay thay vì chờ hết thuê.
- Kiểm xong: dừng dịch vụ giữa một việc → việc được nhận lại trong một phút; ca kiểm cho ba điều trên.

**KT-5 — Việc nền ra khỏi tiến trình API.**
- Hiện trạng: đọc mã bìa chạy bằng `BackgroundTasks` (`trung_tam/routers/tiep_nhan.py:181`) — tiến trình chết là mất việc; ba luồng nền sống trong API (`trung_tam/lich_bao_cao_ngay.py:97`, `so_theo_doi_sheet.py:226`, `phan_loai_sheet.py:237`).
- Đề xuất: đọc mã bìa thành một việc trong bảng `viec`; hai lượt Google Sheet 5 phút và lịch 23:00 thành timer systemd gọi lệnh (bản Rust của khung lịch đã có, mặc định tắt). Đây cũng là điều kiện để API chạy được hơn một tiến trình.
- Kiểm xong: khởi động lại API giữa lúc đọc mã bìa → mã vẫn được đọc.

**KT-6 — Trạng thái còn trong bộ nhớ.** Giới hạn đăng nhập đếm trong tiến trình (`trung_tam/bao_mat.py:67-90`) — hai tiến trình thì giới hạn rộng gấp đôi và chặn việc chuyển tuyến đăng nhập sang Rust; nhớ đệm bản đồ (`trung_tam/ban_do.py:53-56`). Đề xuất: đưa bộ đếm xuống bảng UNLOGGED như các trạng thái đã chuyển (`docs/may-chu-trung-tam.md:1427-1440`). Kiểm xong: ca kiểm giới hạn chạy qua cả hai bản.

**KT-7 — Kho tệp không phụ thuộc một token.**
- Hiện trạng: tệp kho chỉ có một bản trên Drive, vừa là bản gốc vừa là bản sao lưu (`trung_tam/kho_drive.py:21-24`, `docs/quan-tri-may-chu.md:90`); đĩa máy chủ chỉ giữ tệp việc còn dở. Token hỏng thì tệp đã rời đĩa không mở được và sao lưu cũng ngừng — đã xảy ra 22/11/2026.
- Đề xuất: (a) VH-1 trước; (b) bản sao thứ hai của kho tệp + bản dump ở một nơi không dùng chung tài khoản Google (kho đối tượng của nhà cung cấp máy chủ, hoặc ổ của máy quản trị kéo về mỗi đêm) — cần chốt nơi chứa; (c) khi Drive không tới được, trang báo rõ "tệp đang ở kho, chưa tải được" và tự thử lại (lỗi `KhongTaiDuocTep`, `trung_tam/kho_tep.py:193-196`).
- Kiểm xong: tắt token trên máy thử → trang vẫn chạy với tệp trong bộ đệm, báo đúng câu; khôi phục được từ bản sao thứ hai.

**KT-8 — Bảng theo dõi tuyến sinh từ mã.** Tài liệu đã lệch với mã: `docs/may-chu-trung-tam.md:1305` ghi 68 tuyến đọc, `:1332` ghi 97 tuyến ghi; mã có 69 và 104. Đề xuất: một script đếm decorator Python và ba bảng `BANG` của cửa, in bảng "tuyến — có bản Rust — chế độ đang bật", kèm một ca trong `tests/test_tai_lieu_khop_ma.py`; ghi tiêu chí "xong" cho một tuyến (qua bộ ca gốc, 7 ngày `so` không lệch, 7 ngày `rust`, rồi mới xóa bản Python — theo bài về tiêu chí viết lại libexpat, 10/11/2026). 78 tuyến chưa có bản Rust gồm đăng nhập, gửi trang và chuẩn hóa ảnh, chia / gộp, đẩy / kéo tệp máy thợ, Google Sheet (`rust/README.md:536,551`).

**KT-9 — Dọn mã sót.** CORS còn nguồn gốc `http://127.0.0.1:8501` (`trung_tam/cau_hinh.py:41`); `scripts/config.py:1683-1705` còn tham chiếu `dong_goi` và `ui/api`; lệnh phát hành gói vẫn đòi gói do `dong_goi.py` dựng (`rust/crates/banin/src/phat_hanh_goi/tach.rs:216-300`); `docs/kien-truc.md:275` còn nêu `ui/api/routers/nhap_don_phieu.py`; `8501` còn trong 15 tệp tài liệu. Kiểm xong: grep `8501` chỉ còn ở bảng mốc lịch sử.

**KT-10 — SQL của Rust.** 522 lời gọi sqlx dùng chuỗi động, không kiểm lúc biên dịch (`rust/Cargo.toml:66`). Không bật macro kiểm lúc dựng (cần CSDL khi dựng, dựng lâu thêm); thay bằng một ca kiểm chạy `PREPARE` cho mọi câu trên CSDL thử — lỗi cột / bảng lộ ra ngay ở CI.

**KT-11 — File quá lớn.** Python: `scripts/4_ocr_processor.py` 2.058 dòng, `scripts/config.py` 1.734, `scripts/ocr/extract.py` 1.694, `trung_tam/may_tho.py` 1.388 — không tách (sắp chuyển Rust). Rust: `tuyen_ghi/quan_tri_dia_ban.rs` 1.789, `tuyen/ban_do.rs` 1.684, `tuyen/tien_do.rs` 1.604, `tuyen_ghi/nhap.rs` 1.481 — tách theo nhóm tuyến khi đụng tới; crate kho SQL dùng chung đã ghi ở [ke-hoach-rust.md](ke-hoach-rust.md) mục "Sau GĐ6", áp dụng sớm cho tuyến viết mới.

---

## 5. Yêu cầu chức năng

Luồng một ngày hiện nay: điện thoại gửi hồ sơ → **Tiếp nhận** (sửa mã, sửa trang) → *Chuyển vào OCR* → **Bước 4** ở máy thợ → **Rà soát** → **Báo cáo Bước 5** → bàn giao; song song là **Nhập đơn** (phiếu kê thửa, CCCD, ký, in, lưu) và luồng Excel (Bước 1 → Sổ theo dõi → Bản đồ / quy chủ → Tiến độ / Báo cáo ngày).

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| CN-1 | Trạng thái máy thợ và hàng việc cho mọi người dùng; báo khi việc xong | P1 | S | KT-4 |
| CN-2 | Tìm toàn cục theo mã GCN / tên chủ / tờ–thửa trong bảng lệnh | P1 | M | BM-7 |
| CN-3 | Nhắc việc tồn (hồ sơ chưa chuyển, dòng chưa kiểm, báo cáo chờ bàn giao) | P1 | S | — |
| CN-4 | Bớt việc tay của quản trị viên: đẩy dữ liệu, tách theo tổ, bàn giao | P1 | M | — |
| CN-5 | Kiểm trùng xuyên trang (mã GCN, tờ–thửa, CCCD) | P1 | M | CN-2 |
| CN-6 | Nghiệm thu các phần "chưa thử / thí điểm": đạt, sửa hoặc gỡ | P1 | M | người dùng chốt |
| CN-7 | Trang chụp trên trình duyệt điện thoại ngang app Android ở phần gửi | P2 | M | — |
| CN-8 | Giảm rà tay bằng độ tin cậy theo từng trường | P2 | M | PC-8 |
| CN-9 | Giữ bản nháp Rà soát qua lần tải lại | P2 | S | — |
| CN-10 | Tiền xử lý ảnh điện thoại có điều kiện trước RapidOCR | P2 | S | bộ chuẩn |
| CN-11 | Hoàn tác / lịch sử ở trang Tiếp nhận | P3 | M | — |

- **CN-1.** Người thường không biết máy thợ có đang chạy không; khi chưa có máy thợ giao diện hiện cả lệnh bật (`docs/giao-dien.md:188`); việc xong chỉ có thông báo nổi trong trang. Đề xuất: chấm trạng thái máy thợ + số việc chờ + việc của tôi ở thanh bên; thông báo của trình duyệt khi việc xong hay lỗi (xin quyền một lần); lệnh bật chỉ hiện cho quản trị viên. Kiểm xong: tắt máy thợ thử → chấm đổi trong 30 giây.
- **CN-2.** `Ctrl K` chỉ tìm trang và lệnh (`ui/web/src/components/chung/AppShell.vue:65-79`); tìm theo mã chỉ có trong cột của từng trang. Đề xuất: một tuyến tìm (viết bằng Rust luôn) trả kết quả gộp từ Tiếp nhận, Nhập đơn, Rà soát, Sổ theo dõi, giới hạn theo quyền địa bàn; số CCCD chỉ tìm khớp đủ số và có ghi nhật ký. Kiểm xong: gõ một mã GCN → nhảy tới đúng dòng ở từng trang.
- **CN-3.** Chưa có nhắc hồ sơ tồn; chỉ có thư mục "Trùng mã" (`ui/web/src/components/tiep_nhan/TiepNhanTrungTam.vue:604`). Đề xuất: huy hiệu số ở thanh bên và khối việc tiếp theo ở trang Tiến độ: hồ sơ ở Tiếp nhận quá N ngày chưa chuyển, dòng *Chưa kiểm*, báo cáo chờ bàn giao.
- **CN-4.** Trang Tiến độ chỉ đủ số khi máy quản trị đã chạy lệnh đẩy ([trang-thai.md](trang-thai.md) mục 1, *Bản web*); tách theo tổ khác phải chạy dòng lệnh (`docs/giao-dien.md:150`); bàn giao đánh dấu tay. Đề xuất: nút cho quản trị viên xếp việc đẩy dữ liệu cho máy thợ và lịch tự đẩy sau Bước 1; đưa tham số tách theo tổ lên trang Chạy bước Excel.
- **CN-5.** Chưa có kiểm trùng giữa Tiếp nhận, Nhập đơn và danh sách đã làm. Đề xuất: cảnh báo ngay lúc nhập mã / tờ–thửa / số CCCD khi đã có ở trang khác, kèm liên kết mở bản kia.
- **CN-6.** README và `docs/` có khoảng 62 chỗ ghi "chưa thử", 34 chỗ "chưa lên Oracle", 17 chỗ "thí điểm". Đề xuất một đợt nghiệm thu theo danh sách, mỗi mục kết thúc bằng đạt / sửa / gỡ; ưu tiên: Chia / Gộp với phiên thật ([trang-thai.md](trang-thai.md) mục 1, *Chia phiên Rà soát*), trang chụp trên iPhone thật ([trang-thai.md](trang-thai.md) mục 1, *Trang Bá Nin · Điện thoại*), Phiếu kê thửa với chữ viết tay thật ([trang-thai.md](trang-thai.md) mục 1, *Nhập đơn đăng ký*), Đổi tên theo mã GCN — nối vào Tiếp nhận hay gỡ ([trang-thai.md](trang-thai.md) mục 1, *Đổi tên PDF hồ sơ quét theo mã GCN*), cắt giấy / làm rõ PDF đang tắt mặc định ([trang-thai.md](trang-thai.md) mục 1, *Tiếp nhận hồ sơ từ điện thoại qua máy chủ LAN cổng 8510*). Kiểm xong: bảng "Trạng thái các phần" không còn dòng "chưa thử" cũ hơn 30 ngày.
- **CN-7.** iPhone chỉ có trang chụp trên trình duyệt; ảnh chỉ được gửi lại một lần trong bộ nhớ (`ui/web/src/components/chup/chup.ts:41`), mất mạng giữa buổi là mất ảnh chưa gửi. Đề xuất: hàng đợi gửi bền bằng IndexedDB, tự gửi khi có mạng, hiện số ảnh đang chờ; sau đó mới tới cắt 4 góc tay và đọc QR căn cước.
- **CN-8.** Mọi ô đều phải rà như nhau. Đề xuất: đối chiếu từng trường giữa LLM và RapidOCR; đặt ngưỡng theo trường từ dữ liệu đã có (bảng `lich_su` giữ trước / sau từng ô → tỷ lệ sửa theo trường); tô ô cần xem, trường định danh (số CCCD, số phát hành) dùng ngưỡng chặt hơn. Một bài đo thực tế (14/10/2026) báo giảm 41 % số trường phải rà mà vẫn bắt hơn 80 % lỗi đã biết; một so sánh cộng đồng (19/11/2026) nhắc rằng giá trị sai nhưng hợp lý vẫn lọt qua kiểm lược đồ — nên phải đối chiếu chéo, không chỉ kiểm dạng. Người vẫn là người chốt.
- **CN-9.** "Bản nháp không nhớ qua lần tải lại" (`ui/web/src/pages/ra_soat_ocr.vue:994`) trong khi Nhập đơn và Sổ theo dõi đã có nháp. Làm như Sổ theo dõi.
- **CN-10.** Ảnh điện thoại nghiêng, tối làm đọc mã bìa và phiếu kê thửa kém. Đề xuất: chỉ khi điểm tin cậy thấp mới thử xoay bốn hướng, kéo giãn tương phản, phóng chữ nhỏ (cách trong bài 07/11/2026); đo trên bộ chuẩn trước khi bật.

---

## 6. Phi chức năng

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| PC-1 | Quan sát tối thiểu: mã yêu cầu, truy vấn chậm, số đo, cảnh báo việc tồn | P0 | M | — |
| PC-2 | Mã hóa bản dump trước khi lên Drive | P1 | S | người dùng chốt nơi giữ khóa |
| PC-3 | Khôi phục tới từng phút (lưu WAL) — chỉ khi cần | P3 | M | KT-7 |
| PC-4 | CI chạy đủ: có CSDL thử và nhị phân Rust, báo số ca bị bỏ qua | P1 | M | — |
| PC-5 | Rút thời gian bộ kiểm: lượt nhanh dưới 3 phút, chạy song song | P1 | M | PC-4 |
| PC-6 | Thêm tầng kiểm còn thiếu: đầu-cuối trình duyệt, theo thuộc tính | P1 | M | PC-4 |
| PC-7 | Lint lỗi thật cho Python (không định dạng lại) | P2 | S | — |
| PC-8 | Đo rồi giảm chi phí LLM | P1 | S rồi M | — |
| PC-9 | Sẵn sàng cho xã / phường thứ hai | P2 | M | người dùng chốt thời điểm |
| PC-10 | Ngân sách cỡ gói giao diện; nâng Nuxt UI rồi đo lại bảng lớn | P2 | S | VH-5 |
| PC-11 | Gọn tài liệu: tách bảng trạng thái, lưu trữ bảng mốc cũ, nhật ký thay đổi theo đợt | P2 | M | sau đợt gộp PR đang mở |

**PC-1 — Quan sát tối thiểu.**
- Hiện trạng: nhật ký dạng chữ, không có mã tương quan theo yêu cầu (`trung_tam/__main__.py:23`), chỉ lỗi 500 có mã lỗi (`trung_tam/loi.py:77`); không theo dõi truy vấn chậm, không số đo; tự kiểm 5 phút không xem việc tồn, RAM, độ trễ (`trung_tam/trien_khai/van_hanh.py:585-623`).
- Đề xuất (không dựng thêm hệ thống giám sát): (a) mã yêu cầu sinh ở cửa, ghi vào nhật ký của cả hai bản và trả về trong header để đối chiếu với nút "Chép lỗi"; (b) bật `pg_stat_statements` và ghi truy vấn chậm hơn 500 ms; (c) một tuyến số đo chỉ nghe trong máy (số yêu cầu và độ trễ theo tuyến, bể kết nối, độ dài hàng việc, số lần nhường của cửa) để `kiem-tra` đọc và báo qua ntfy khi vượt ngưỡng. **Đã làm 07/12/2026 (nhóm E+B, người dùng chốt: số đo đưa xuống PostgreSQL, bỏ tệp `TRUNG_TAM_SO_DO_TEP`):** cửa đếm mọi yêu cầu qua cửa rồi ghi bảng `so_do_tuyen` / `so_do_meta` (migration Alembic `25a9fd3e1aa9` + sqlx `0007_so_do_postgresql.sql`), tuyến `GET /api/v1/quan-tri/so-do` có bản Rust (`tuyen/so_do.rs`), `kiem-tra` đọc từ đó; còn lại: số lần nhường của cửa trong số đo.
- Kiểm xong: tạo một việc chờ quá ngưỡng trên máy thử → nhận tin báo; có bảng 10 tuyến chậm nhất mỗi tuần.

**PC-2 — Mã hóa bản dump.** Bản dump chứa họ tên, số định danh nằm trên Drive không mã hóa. Đề xuất: mã hóa trước khi tải lên; khóa đặt ở máy chủ (root, 600) đủ chống trường hợp tài khoản Drive lộ, không chống máy chủ bị chiếm — muốn chống cả hai thì dùng khóa công khai và giữ khóa riêng ở máy quản trị, khi đó lượt thử khôi phục tự động phải chạy ở máy quản trị. Kho tệp không mã hóa (người dùng xem tệp trực tiếp trên Drive qua lối tắt — chốt 18/11/2026). Kiểm xong: lượt thử khôi phục Chủ nhật đạt với bản đã mã hóa.

**PC-3 — Khôi phục tới từng phút.** Mất tối đa một giờ CSDL (`docs/quan-tri-may-chu.md:86`) là chấp nhận được với quy mô này. Công cụ lưu WAL phổ biến (pgBackRest 2.60.1, 16/11/2026) không ghi thẳng lên Google Drive mà cần kho kiểu S3, nên chỉ làm khi đã có nơi chứa ở KT-7 và người dùng muốn giảm mức mất dữ liệu xuống vài phút.

**PC-4 — CI chạy đủ.** Máy chạy CI chưa có CSDL thử nên mọi ca dùng CSDL — gồm các ca API và phần lớn 54 file so hai bản — tự bỏ qua (`.github/workflows/kiem.yml:47-54`, `docs/may-chu-trung-tam.md:1141`, `tests/may_chu_trung_tam/conftest.py:67`). Đề xuất: cài PostgreSQL thử trên máy chạy riêng và đặt `TRUNG_TAM_DB_THU`; dựng nhị phân Rust trước bước pytest; lượt CI in số ca bị bỏ qua và đỏ khi vượt số cho phép. Kiểm xong: lượt CI trên `main` không còn ca nào bỏ qua vì thiếu CSDL hay thiếu nhị phân.

**PC-5 — Bộ kiểm nhanh hơn.** Cả bộ khoảng 13 phút, không chạy song song, không đánh dấu ca chậm; 80 lời gọi `time.sleep` trong 30 file. Đề xuất: đánh dấu ca chậm; chạy song song theo file (mỗi tiến trình một CSDL thử tên có khúc `thu`, quy tắc đã có); đồng hồ giả thay chờ thật; lượt nhanh dưới 3 phút cho mỗi PR, lượt đủ theo đợt.

**PC-6 — Tầng kiểm còn thiếu.** (a) Chưa có kiểm đầu-cuối bằng trình duyệt: thêm 6–8 kịch bản khói Playwright chạy qua **cửa Rust với đúng header production** trên dữ liệu giả — đăng nhập, Tiếp nhận → chuyển, Rà soát lưu, Nhập đơn in, Sổ theo dõi sửa, Bản đồ mất mạng (một lỗi kiểu CSP chặn im lặng service worker, 23/11/2026, chỉ lộ ra với header thật); (b) kiểm theo thuộc tính và sinh đầu vào ngẫu nhiên so hai bản cho lõi `loi` (chuẩn hóa tên, địa chỉ, mã GCN) — một trường hợp chuyển thư viện sang Rust (05/08/2026) chỉ lộ lỗi sau 133.000 đầu vào sinh ngẫu nhiên; (c) ma trận phân quyền (BM-2).

**PC-7 — Lint Python.** Không có ruff, kiểm kiểu hay pre-commit cho khoảng 65.000 dòng Python. Vì Python sẽ gỡ dần: chỉ bật ruff với nhóm quy tắc bắt lỗi thật (tên chưa định nghĩa, biến che nhau, `except` nuốt lỗi), không định dạng lại để khỏi tạo xung đột với PR đang mở.

**PC-8 — Chi phí LLM.** `scripts/ocr/llm_ocr.py` không ghi số token, số trang hay chi phí, không dùng nhớ đệm (`:260,296`). Bước một (S): ghi `usage` của từng lời gọi, cộng theo hồ sơ / phiên / ngày, hiện cho quản trị viên. Bước hai (M), làm theo số đo: đặt phần hướng dẫn + lược đồ cố định ở đầu prompt để trúng nhớ đệm (bảng giá đọc ngày 28/11/2026: đầu vào nhớ đệm chỉ 5–10 % giá thường); mô hình nhỏ cho trang dễ (trang trắng, mặt sau); chỉ gửi vùng cắt của trường không chắc (cách của Phiếu kê thửa 27/11/2026); chế độ lô giảm 50 % cho việc không gấp nếu 9router chuyển tiếp được. Kiểm xong: có số "chi phí mỗi hồ sơ" theo tuần và mục tiêu giảm cụ thể.

**PC-9 — Xã / phường thứ hai.** Mô hình CSDL đã theo địa bàn (`trung_tam/mo_hinh.py:88-131`) nhưng logic còn bảng viết cứng: `QUY_DOI_TO`, `DIA_CHI_2_CAP` (`scripts/config.py:73-93`), và địa bàn lạ thì tra bảng hai cấp của một phường cụ thể (`scripts/config.py:86`) — dễ ra địa chỉ sai mà không báo. Đề xuất: đưa hai bảng vào `dia_ban.cau_hinh` và trang Quản trị; địa bàn thiếu cấu hình thì báo rõ, không dự phòng sang địa bàn khác; viết bảng kiểm "thêm một xã mới" và thử với một địa bàn giả.

**PC-10 — Hiệu năng giao diện.** Gói dựng 2,9 MB, đã tách theo trang; tệp lớn nhất 287 KB. Đề xuất: ngưỡng cỡ tệp trong `npm run check`; nâng Nuxt UI lên 4.13.1 (bảng ảo hóa không còn vẽ lại mỗi lần cuộn, 18/11/2026) rồi đo lại lưới Rà soát và Sổ theo dõi.

**PC-11 — Tài liệu.** `README.md` dòng 97 và 101 dài hơn 4.000 ký tự mỗi dòng (đã xử lý 28/11/2026 — README viết lại, chi tiết sang `docs/trang-thai.md`, #820); bảng mốc của `bao-tri.md` khoảng 445 dòng; `docs/may-chu-trung-tam.md:3` còn ghi "không làm bản web"; không có nhật ký thay đổi. Đề xuất: bảng trạng thái ngắn một dòng mỗi phần (chi tiết sang file riêng); bảng mốc cũ hơn 30 ngày chuyển sang file theo tháng; một nhật ký thay đổi theo từng lần đưa lên máy chủ. Làm sau khi đợt PR đang mở gộp xong vì các file này đang bị sửa nhiều. **Đã xử lý 28/11/2026:** bảng mốc trước 21/11/2026 (334 dòng) chuyển nguyên văn sang [luu-tru/moc-quyet-dinh-2026-10-11.md](luu-tru/moc-quyet-dinh-2026-10-11.md) — một file cho cả 22/10 – 20/11, không chia theo tháng; `bao-tri.md` giữ từ 21/11; nhật ký thay đổi [nhat-ky-thay-doi.md](nhat-ky-thay-doi.md) theo **đợt làm việc** (không theo từng lần đưa lên máy chủ — bảng mốc không ghi lần đưa lên); `may-chu-trung-tam.md` dòng 3 đã ghi rõ đổi hướng bản web 16/11 từ trước. Còn lại: chuyển tiếp mốc sang lưu trữ khi bảng lại dài.

---

## 7. UI/UX

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| UX-1 | Lớp xử lý lỗi chung: câu theo mã lỗi, tự thử lại, bắt lỗi chưa xử lý | P1 | S | — |
| UX-2 | Thống nhất nhãn nút và thuật ngữ | P1 | S | người dùng chốt chữ |
| UX-3 | Nền khả năng truy cập: tương phản, cỡ chữ, giảm chuyển động | P1 | S | người dùng chốt màu |
| UX-4 | Mọi phím tắt qua một sổ đăng ký | P1 | M | — |
| UX-5 | Tách các tệp giao diện quá lớn theo đường tự nhiên | P1 | L | sau đợt gộp PR giao diện |
| UX-6 | Bố cục màn hẹp và máy tính bảng | P2 | M | người dùng chốt nhu cầu |
| UX-7 | Trang chụp trên điện thoại: vùng an toàn, ô nhập không tự phóng to | P1 | S | — |
| UX-8 | Cập nhật bản mới êm hơn | P2 | S | — |
| UX-9 | Rà các bảng tắt phân trang; ghi ngoại lệ vào quy ước | P2 | S | — |
| UX-10 | Rút chữ dài, bỏ thuật ngữ kỹ thuật lộ ra | P2 | S | — |

- **UX-1.** `ui/web/src/api/trung-tam.ts:104` hiện nguyên câu máy chủ gửi cho mọi mã ngoài 401; không có xử lý riêng cho 403, 413, 429, 5xx; không thử lại ngoài trang chụp (`chup/chup.ts:43`); không có `app.config.errorHandler`; 81 chỗ `catch` nuốt lỗi, 19 chỗ chưa ghi lý do. Đề xuất: bảng câu theo mã (429 kèm số giây chờ, 413 kèm cỡ tối đa, 503 "máy chủ đang bận, đang thử lại"), GET tự thử lại có giãn cách, một chỗ bắt lỗi chưa xử lý → thông báo có nút *Chép lỗi*. Kiểm xong: ca Vitest cho từng mã.
- **UX-2.** Nút hủy đang có bốn nhãn (Hủy 15, Thôi 12, Bỏ 6, Đóng 4), nút nạp lại ba nhãn (Tải lại 4, Đọc lại 3, Thử lại 1); nhãn tiếng Anh "Log" ở `Buoc1TrungTam.vue:464`, `KetQuaBuoc0.vue:23`, `Ocr4TrungTam.vue:319`. Đề xuất: bảng thuật ngữ nút trong [quy-uoc.md](chuyen-giao-dien/quy-uoc.md) + một ca Vitest quét nhãn; sửa kèm HUONG_DAN và `ui/core/huong_dan.py`.
- **UX-3.** Màu chữ phụ `#8f8f8f` (`ui/web/src/assets/main.css:27`) dùng ở 153 chỗ, tương phản trên nền trắng khoảng 3,3 : 1 — dưới mức 4,5 : 1 của WCAG AA; 10 chỗ chữ 10–11 px; chưa có `prefers-reduced-motion`; ô nhập trong lớp phủ bản đồ dựng tay (`ui/web/src/components/chung/ban-do/ban-do-leaflet.ts:640-690`) thiếu nhãn. Đề xuất: đổi sang khoảng `#6b6b6b` (vẫn là xám), chữ tối thiểu 12 px, tắt chuyển động khi hệ điều hành yêu cầu. Đang tốt: 68 / 68 nút chỉ có biểu tượng có nhãn, trang khai `lang="vi"`.
- **UX-4.** Đã có sổ đăng ký `usePhimTrang` và hộp trợ giúp mở bằng `?` (`ui/web/src/api/phim-trang.ts:61`, `AppShell.vue:96-101`) nhưng các trang lớn vẫn tự gắn `keydown` (`ra_soat_ocr.vue:1001`, `so_theo_doi.vue:362`, `TiepNhanTrungTam.vue:307,486`, `LuoiHoSo.vue:603`, `nhap_don.vue:386`), nên hộp trợ giúp không liệt kê đủ và dễ trùng phím trình duyệt (Ctrl+D, Ctrl+P, `/`). Đề xuất: chuyển hết về sổ đăng ký, kiểm trùng tự động.
- **UX-5.** `pages/nhap_don.vue` 1.412 dòng (48 hàm, 43 dòng chú thích lịch sử ở đầu), `pages/ra_soat_ocr.vue` 1.213, `TiepNhanTrungTam.vue` 845 (19 lời gọi API nằm trong thành phần), `LuoiHoSo.vue` 787. Đề xuất tách theo chỗ đang trùng: hộp *Ghép điện thoại* (hai bản ở `DonTrungTam.vue:175,365` và `TiepNhanTrungTam.vue:465,805`), composable tripod, composable gọi API của Tiếp nhận, lưới thửa dùng chung cho Nhập đơn và Rà soát; chú thích lịch sử chuyển sang `docs/`. Không thêm thư viện quản lý trạng thái.
- **UX-6.** Thanh bên cố định 60 px, chỉ 5 `@media` (mốc 859 px); Rà soát, Bản đồ, Sổ theo dõi không có bố cục cho màn hẹp. Đề xuất: dưới 860 px thanh bên thành ngăn trượt; ưu tiên Tiến độ, Sổ theo dõi, Bản đồ (đi thực địa) — chỉ làm nếu có người dùng máy tính bảng.
- **UX-7.** Trang chụp chưa có `viewport-fit=cover` và vùng an toàn (`ui/web/index.html:7`, `TrangChup.vue:91`); ô nhập cỡ dưới 16 px làm iOS tự phóng to (`MucHoSo.vue:336`, `MucKyBu.vue:64`).
- **UX-8.** Đã có thông báo "Có bản mới" và tự tải lại khi lỗi nạp tệp (`AppShell.vue:172-179`, `tai-lai-chunk.ts:38`). Thêm: nút tải bản mới xóa bộ đệm khung trang nhưng giữ bộ đệm bản đồ; các tab tải lại lệch nhau ngẫu nhiên vài chục giây (đỡ cho KT-2).
- **UX-9.** 8 bảng tắt phân trang (`ViecMayTho.vue:99`, `MucNhatKy.vue:133`, `BaoCaoTrungTam.vue:311,345`, `Buoc1TrungTam.vue:451`…) — rà theo quy ước 13/11/2026; 5 `<table>` thuần là lưới sửa có chủ đích, ghi thành ngoại lệ trong quy ước; hai chỗ dùng thẳng biểu tượng lucide (`DauPhanLoai.vue:15`, `nhap_don.vue:1200`).
- **UX-10.** 10 đoạn chữ dài hơn 100 ký tự (`MucTripod.vue:155`, `Buoc1TrungTam.vue:372`, `DonTrungTam.vue:366`, `ra_soat_ocr.vue:1171`, `TheThua.vue:165`) → rút, phần giải thích sang trang Hỏi đáp; 14 mã màu xám viết cứng → biến màu chung.

---

## 8. Bảo mật và kiểm thử bảo mật

### 8.1 Mô hình đe dọa

| Tài sản | Ở đâu |
|---|---|
| Ảnh và PDF giấy tờ (CCCD, GCN, đơn đã ký) | kho tệp máy chủ, Drive tài khoản kho, bộ đệm trình duyệt |
| Dòng rà soát, sổ theo dõi, nhật ký trước / sau từng ô | PostgreSQL, bản dump trên Drive |
| Phiên đăng nhập, khóa máy thợ, token Drive, khóa ký cập nhật | trình duyệt / Credential Manager, `/etc/banin/`, `.secrets/` máy quản trị |
| Máy chính (dữ liệu thật, `.secrets/`, máy thợ, máy chạy CI) | một máy Windows |

| Tác nhân | Đường tấn công chính | Lớp chặn hiện có | Chỗ hở chính |
|---|---|---|---|
| T1 — người ngoài không có tài khoản | 9 tuyến không đăng nhập, đoán phiên, tải tệp độc | giới hạn tần suất, chuỗi 256 bit, CSP, trần cỡ thân | BM-11 |
| T2 — người dùng địa bàn A xem địa bàn B | đổi id trên tuyến | kiểm quyền theo địa bàn của đối tượng | chưa có ma trận kiểm tự động (BM-2) |
| T3 — thiết bị mất (điện thoại đã ghép, máy có phiên nhớ) | dùng lại phiên | thu hồi thiết bị có hiệu lực ngay | phiên điện thoại toàn quyền (BM-5), bộ đệm bản đồ (BM-12) |
| T4 — chuỗi cung ứng (gói npm / pip / crate, action, tài khoản GitHub) | mã chạy lúc cài, lúc dựng, trong CI | ghim phiên bản, `Cargo.lock`, không nhận PR từ fork | máy chạy CI trên máy chính (BM-3), chưa kiểm phụ thuộc (BM-4) |
| T5 — máy chủ bị chiếm | ra lệnh cho máy thợ, phát gói cập nhật | gói cập nhật có chữ ký, khóa riêng không ở máy chủ | máy thợ tin tham số của máy chủ (BM-1) |
| T6 — tài khoản Gmail kho bị lộ | đọc kho tệp và bản dump | token phạm vi `drive.file` | bản dump chưa mã hóa (PC-2) |

### 8.2 Đề xuất

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| BM-1 | Máy thợ kiểm mọi thứ máy chủ gửi: script trong danh sách cho phép, đường dẫn trong vùng tạm | P0 | S | — |
| BM-2 | Ma trận phân quyền tự động cho mọi tuyến có id, chạy trên cả hai bản | P0 | M | PC-4 |
| BM-3 | Cách ly máy chạy CI khỏi dữ liệu thật; khóa action; không chạy script cài đặt | P0 | S–M | người dùng chốt cách cách ly |
| BM-4 | Kiểm phụ thuộc theo đợt (crate, pip, npm, workflow) + tuổi tối thiểu khi nâng bản | P1 | S | — |
| BM-5 | Phiên của điện thoại chỉ gọi được nhóm tuyến chụp / gửi / ký | P1 | M | người dùng chốt |
| BM-6 | Khóa máy thợ: chỉ đọc tệp của việc đang giữ, hạn ngắn, không in ra màn hình | P1 | S | — |
| BM-7 | Ghi nhật ký lượt xem ảnh / PDF giấy tờ | P1 | M | người dùng chốt |
| BM-8 | Phiên web: trần tuyệt đối, xoay vòng, thêm header cách ly; về sau cookie HttpOnly | P1 rồi P2 | S rồi M | bước hai cần chốt |
| BM-9 | Chặn tiêm công thức ở mọi ô Excel nhận chữ từ người / OCR | P1 | S | sửa cả hai bản |
| BM-10 | Giảm ảnh gửi LLM bên ngoài; điền bảng văn bản cho phép | P2 | M | PC-8, người dùng |
| BM-11 | Giải mã tệp không tin cậy ngoài tiến trình API; kiểm quyền trước khi đọc thân | P2 | S | — |
| BM-12 | Bộ đệm bản đồ ngoại tuyến tự xóa khi phiên bị thu hồi / lâu không mở | P2 | S | — |
| BM-13 | Hạn lưu và lệnh xóa theo hồ sơ | P2 | S | người dùng chốt hạn |

- **BM-1.** Máy thợ chạy `scripts/<script>` với tên `script` do máy chủ gửi mà không có danh sách cho phép (`trung_tam/tho.py:505-511`, `rust/crates/tho/src/viec.rs:597-599`); bản Python ghi tệp theo `t['duong']` và đẩy lên theo `tho['day']`, `thu_muc_dia_ban` không kiểm (`trung_tam/tho.py:436-443,529-541`) — đường dẫn tuyệt đối hay `..` thoát khỏi vùng tạm; bản Rust đã kiểm đường dẫn tệp (`viec.rs:62-67`). Máy thợ là máy chính giữ dữ liệu thật, nên máy chủ bị chiếm (T5) là máy chính bị chiếm. Đề xuất: danh sách script cố định trong mã máy thợ; một hàm chuẩn hóa đường dẫn dùng cho mọi giá trị máy chủ gửi; ca kiểm với gói `_tho.json` độc ở cả hai bản.
- **BM-2.** 31 tuyến lấy mẫu đều tra đối tượng → địa bàn → quyền người gọi (vd `trung_tam/routers/don_dkdd.py:178-184`, `tiep_nhan.py:128-131`, `ra_soat_anh.py:38-41`; Rust `tuyen/don.rs:427-430`), nhưng kiểm chéo địa bàn nằm rải rác ở 7 file. Lỗi phân quyền vẫn đứng đầu OWASP Top 10:2025. Đề xuất: một bộ ca sinh từ bảng tuyến — với mỗi tuyến có tham số id, người địa bàn khác / người chỉ xem / khóa máy thợ / phiên đã thu hồi gọi vào phải nhận 403 hoặc 404; tuyến mới chưa khai trong ma trận thì ca đỏ. Chạy ở chế độ HTTP thật cho cả Python và cửa Rust.
- **BM-3.** Máy chạy CI là máy chính, chạy bằng tài khoản Windows hằng ngày ([bao-tri.md](bao-tri.md) mục 3b); `npm ci` chạy script cài đặt của gói (`.github/workflows/dung-dist.yml:42`); workflow dựng `dist` có quyền ghi và đẩy thẳng `main` (`dung-dist.yml:22-23,60`); action ghim theo thẻ (`kiem.yml:32`, `rust.yml:36,64`). Chiến dịch đánh cắp bí mật CI công bố 12/11/2026 (cập nhật 24/11) có bước thu thập riêng cho máy chạy tự quản và cấy qua script cài đặt của gói. Đề xuất: (a) chạy máy CI bằng một tài khoản Windows riêng, không quyền quản trị, không đọc được thư mục dự án thật và `.secrets/` — hoặc máy ảo riêng; (b) khóa action bằng tệp khóa workflow của GitHub (phát hành chung 28/10/2026) và thêm công cụ rà workflow; (c) cài gói npm không chạy script ngoài danh sách `allowScripts` (npm 12 tắt script cài đặt theo mặc định); (d) bật chặn đẩy bí mật, soát dấu hiệu của chiến dịch trên (nhánh lạ, PR lạ, số lượt chạy hụt); (e) giữ quy tắc không nhận PR từ fork khi trả lại trigger `pull_request`.
- **BM-4.** Không có `deny.toml`, kiểm lỗ hổng crate, pip hay npm trong CI; `constraints.txt` ghim bản nhưng không có băm; không có cảnh báo tự động. Đề xuất cho lượt CI theo đợt: cargo-deny (lỗ hổng, nguồn, và biến quy tắc "không ring / aws-lc" thành kiểm tự động), pip-audit, `npm audit` mức cao; khi nâng bản áp tuổi tối thiểu 7 ngày (một phân tích 5.400 gói npm độc, 23/11/2026: gói độc bị gỡ sau trung vị 7 ngày); cảnh báo bảo mật tự động chỉ cho action và lỗ hổng, không mở PR nâng bản hằng ngày.
- **BM-5.** Mã ghép QR cấp phiên đầy đủ của người tạo mã, kể cả quản trị viên (`trung_tam/routers/dang_nhap.py:145-156`); loại thiết bị do máy khách tự khai ([bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 8). Đề xuất: phiên tạo từ mã ghép chỉ gọi được danh sách tuyến của điện thoại (cách đã dùng cho khóa máy thợ, `trung_tam/xac_thuc.py:34-42`), hạn ngắn hơn; loại thiết bị do máy chủ gán theo đường đăng nhập.
- **BM-6.** Khóa máy thợ hạn 10 năm, gắn với tài khoản quản trị viên (`trung_tam/may_tho.py:45,52-62`); `GET /tho/tep/{sha256}` trả bất kỳ tệp nào trong kho (`trung_tam/routers/tho.py:463-472`); khóa bị in ra màn hình khi không ghi được Credential Manager (`trung_tam/tho.py:983`).
- **BM-7.** Lượt tải về có ghi nhật ký (`trung_tam/routers/bao_cao.py:318`) nhưng lượt xem ảnh CCCD / PDF thì không (`don_dkdd.py:666-683`, `tiep_nhan.py:324-336`, `ra_soat_anh.py:67-79`, `don_mo.py:184-196`). Đề xuất: ghi lượt xem gộp theo người + hồ sơ + giờ để bảng không phình; xem ở Quản trị → Nhật ký.
- **BM-8.** Phiên web nằm trong `localStorage` khi chọn nhớ máy (`ui/web/src/api/web.ts:17-29`); hạn 168 giờ trượt, không có trần tuyệt đối và không xoay vòng (`trung_tam/xac_thuc.py:183-189`); lệnh lấy phiên của app cấp cho nguồn từ xa (`vo_app/src-tauri/capabilities/giao-dien.json`); chưa có COOP / CORP, HSTS chưa có `includeSubDomains` (`trung_tam/trien_khai/cai_dat.sh:65`); `style-src` còn `unsafe-inline` do Nuxt UI (`trung_tam/bao_mat.py:45`). Bước một: trần 30 ngày, xoay chuỗi phiên định kỳ, thêm ba header. Bước hai (cần chốt, đụng app và cả hai bản xác thực): bản web dùng cookie HttpOnly + SameSite — cùng nguồn gốc nên làm được, theo hướng dẫn hiện hành cho ứng dụng chạy trong trình duyệt. CSP đã chặn script nội tuyến nên bước hai không gấp.
- **BM-9.** Chuỗi bắt đầu bằng `=` thành công thức khi ghi ô (`rust/crates/xlsx/src/o.rs:166-172`, theo đúng hành vi của thư viện Python); `trung_tam/phan_loai_phu.py:48` chỉ chặn `=`; riêng xuất nhật ký đã chặn đủ (`trung_tam/nhat_ky_xem.py:246-252`). Chữ từ OCR và người nhập đi vào báo cáo Bước 5 mà người nhận mở bằng Excel. Đề xuất: một hàm "chữ an toàn" (chặn `=`, `+`, `-`, `@` ở đầu) cho mọi ô nhận chữ tự do ở cả hai bản; công thức của mẫu đi đường riêng.
- **BM-10.** Ảnh nguyên trang GCN / CCCD đi qua 9router tới nhà cung cấp mô hình (`scripts/config.py:1593-1605`) — người dùng đã duyệt 22/10/2026, nhưng bảng văn bản cho phép của đơn vị còn trống ([bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 7). Đề xuất: người quản trị điền bảng đó; về kỹ thuật, RapidOCR trước rồi chỉ gửi vùng cắt của trường không chắc, căn cước ưu tiên mã QR + đọc cục bộ — vừa giảm dữ liệu ra ngoài vừa giảm chi phí; đo trên bộ chuẩn trước khi đổi.
- **BM-11.** PDF và ảnh tải lên được giải mã ngay trong tiến trình API (trần điểm ảnh và kiểm ZIP đã tốt: `scripts/may_chu/anh.py:41-57`, `scripts/ocr/ingest.py:77-105`); một tuyến đọc tới 25 MB trước khi kiểm quyền (`trung_tam/routers/don_dkdd.py:754-759`). Đề xuất: giải mã PDF trong tiến trình con có giới hạn thời gian và bộ nhớ; kiểm quyền trước khi đọc thân.
- **BM-12.** Bản đồ ngoại tuyến lưu phản hồi có tên chủ vào bộ đệm của app và chỉ xóa khi đăng xuất (`ui/web/src/api/ngoai-tuyen.ts:22-27`). Thêm xóa khi nhận 401 và khi quá N ngày không mở.
- **BM-13.** Chỉ ảnh Tiếp nhận có hạn 30 ngày và phải dọn tay (`trung_tam/tiep_nhan.py:1094`); nhật ký giữ không hạn. Đề xuất: một trang chính sách lưu trữ và lệnh liệt kê / xóa theo hồ sơ.

### 8.3 Kế hoạch kiểm thử bảo mật tự làm

- **Chuẩn soát:** OWASP ASVS 5.0 (các chương phân quyền, phiên, tệp) và OWASP Top 10:2025 (lỗi phân quyền, chuỗi cung ứng, xử lý tình huống bất thường).
- **Môi trường:** chỉ máy chủ thử chạy trên máy (Python + cửa Rust) với dữ liệu giả; với máy chủ thật chỉ kiểm thụ động header và TLS.
- **Công cụ:** schemathesis sinh yêu cầu theo lược đồ API (bật lược đồ ở máy thử) và bắn vào cả hai bản; OWASP ZAP lượt nền thụ động; nuclei cho header / TLS; semgrep cho Python, TypeScript, Rust; công cụ rà workflow; cargo-deny, pip-audit, `npm audit`.

| Nhóm | Ca thử |
|---|---|
| A. Xác thực và phiên | ID token sai `aud`, hết hạn, thuật toán lạ; mã ghép dùng lại / hết hạn; phiên sau khi thu hồi thiết bị, khóa người; vượt giới hạn 10 lần / phút; phiên điện thoại gọi tuyến quản trị (sau BM-5) |
| B. Phân quyền | ma trận BM-2; người chỉ xem gọi tuyến ghi; khóa máy thợ gọi tuyến ngoài danh sách; vé tải của người đã bị khóa; id của địa bàn khác trong thân yêu cầu chứ không chỉ trên đường dẫn |
| C. Tệp | ZIP bom, ZIP có `..` và đường dẫn tuyệt đối; ảnh vượt trần điểm ảnh; PDF hỏng; tên tệp lạ; khai sai loại nội dung; `Range` bất thường |
| D. Tiêm | tham số sắp / lọc của bảng; công thức trong ô Excel (BM-9); thẻ HTML trong tên chủ, địa chỉ → xem trước đơn, bản đồ, Hỏi đáp |
| E. Header và trình duyệt | so CSP của Python và của cửa; nhúng trang vào khung; nguồn gốc lạ với CORS; phản hồi có dữ liệu cá nhân có bị nhớ đệm không |
| F. Lệch giữa hai bản | cùng yêu cầu bất thường (đường dẫn mã hóa `%2F`, header lặp, hai `Content-Length`, thân chia khúc) vào Python và vào cửa phải ra cùng mã — chỗ lệch là chỗ lách được kiểm tra |
| G. Máy thợ và app | gói `_tho.json` độc (BM-1); gói cập nhật sai chữ ký, hạ phiên bản |
| H. Chuỗi cung ứng và CI | BM-3, BM-4; thử một PR sửa workflow xem máy chạy riêng có chạy không |
| I. Máy chủ | cổng mở, quyền tệp trong `/etc/banin/`, nhật ký hệ thống có lộ token hay dữ liệu cá nhân không |

- **Nhịp:** trước mỗi lần đưa lên — lượt tự động (ma trận phân quyền, kiểm phụ thuộc, semgrep); mỗi quý — một ngày thử tay theo bảng trên; kết quả ghi vào [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 8 kèm ngày.
- **Quy trình vá:** mức cao — vá trong 48 giờ và đưa lên ngay; mức vừa — trong đợt hai tuần kế; mức thấp — theo lộ trình. Mỗi lỗi có ca tái hiện chạy trên cả hai bản, một dòng ở bảng mốc, và một lượt xem lại nhật ký xem đã bị khai thác chưa. Theo dõi bản vá của nền: PostgreSQL (đợt 12/11/2026 vá cả `pg_dump` / `pg_restore`), nhân Linux (đã có cập nhật tự động), Nuxt UI (4.12.2 vá một lỗi bảo mật), Starlette và python-multipart.

---

## 9. Vận hành / DevOps

| Mã | Đề xuất | Ưu tiên | Công | Phụ thuộc |
|---|---|---|---|---|
| VH-1 | Chuyển app OAuth sang In production, cấp lại token Drive — **để lại (chốt 28/11/2026)** | P0 | S | chỉ người dùng làm được |
| VH-2 | Đưa bản lên: migration trước khi dừng, kiểm khói, tự lùi | P0 | M | — |
| VH-3 | Kiểm hợp lệ cấu hình lúc khởi động; một bảng biến sinh từ mã | P1 | S | — |
| VH-4 | Giới hạn tài nguyên và siết quyền của dịch vụ systemd | P1 | S | — |
| VH-5 | Đợt cập nhật nền theo tra cứu 30 ngày | P1 | S | — |
| VH-6 | Trả lại kiểm tự động mỗi PR bằng lượt nhanh trên máy riêng | P1 | M | BM-3, PC-5, người dùng chốt |
| VH-7 | Phát hành app: kênh thử; ký số bộ cài **giữ như cũ (chốt 28/11/2026)** | P2 | M | — |
| VH-8 | Máy thợ một file Rust tự cập nhật có chữ ký | P2 | M | theo lộ trình đã chốt 28/11/2026 |
| VH-9 | Sổ tay sự cố một trang + diễn tập khôi phục lên máy mới mỗi quý | P2 | S | — |

- **VH-1.** Token Drive chỉ sống 7 ngày khi app OAuth còn ở chế độ Testing; ngày 22/11/2026 máy chủ đã mất quyền Drive vì vậy; tự kiểm mới chỉ nhắc từ ngày thứ 5 (`docs/quan-tri-may-chu.md:147,159`). Drive đang là bản gốc kho tệp nên đây là rủi ro lớn nhất về dữ liệu. Việc phải làm ở Google Cloud Console bằng tài khoản của người dùng.
- **VH-2.** `cap_nhat.sh` dừng dịch vụ (`trung_tam/trien_khai/cap_nhat.sh:47`), đổi thư mục, rồi mới chạy migration (`:55`), khởi động lại và chờ `/suc-khoe` 20 giây; hỏng thì chỉ thoát mã 1 (`:76-77`) — dịch vụ nằm chết tới khi có người xử lý. Đề xuất: (a) chạy migration trong lúc bản cũ còn phục vụ — muốn vậy nâng "chỉ thêm, không xóa / đổi tên cột" thành quy tắc cho mọi migration và thêm ca kiểm "bản mã trước chạy được trên cấu trúc mới"; (b) sau khi khởi động, kiểm khói vài tuyến có CSDL chứ không chỉ `/suc-khoe`; (c) không đạt thì tự đổi về `/opt/banin/cu` và báo; (d) khi cửa Rust đã bật, khởi động lại Python sau cửa để người dùng gần như không thấy gián đoạn.
- **VH-3.** 46 tên biến môi trường phía Python và 56 phía Rust; lúc khởi động chỉ kiểm thiếu chuỗi kết nối (`trung_tam/cau_hinh.py:104`). Đề xuất: kiểm kiểu, khoảng giá trị, tệp tồn tại ngay lúc khởi động; một lệnh vận hành in các biến đang hiệu lực (ẩn bí mật); bảng biến trong tài liệu sinh từ mã.
- **VH-4.** Dịch vụ đã có `NoNewPrivileges`, `ProtectSystem=full` (`trung_tam/trien_khai/banin-api.service:21-28`) nhưng chưa có trần bộ nhớ — LibreOffice và Chromium in PDF chạy cùng máy 12 GB. Đề xuất: `MemoryHigh` / `MemoryMax` cho API và máy làm việc, `ProtectSystem=strict` kèm danh sách thư mục được ghi.
- **VH-5.** Việc nên làm: kiểm bản vá PostgreSQL 12/11/2026 đã vào máy chủ và máy quản trị (nơi chạy khôi phục); Nuxt UI 4.12.0 → 4.13.1 (từ 30/11/2026 theo tuổi tối thiểu 7 ngày của BM-4; thay đổi của bản mới, bảng rà các chỗ tự dựng thay bằng component Nuxt UI v4 chuẩn và thứ tự PR chuyển đổi ở `nang-nuxt-ui-4-13.md` (đã xoá 17/12/2026), 28/11/2026); soát cấu hình trước khi nâng Vite 8.4.0 (hai khóa cấu hình bị bỏ); tauri-cli từ 2.12.5 và plugin cập nhật từ 2.14.1 (báo được lý do cài hỏng). Đã ở bản mới, không phải làm: sqlx 0.9.1, tokio 1.54.1, axum 0.8.9 (`rust/Cargo.lock`), starlette 1.9.0, python-multipart 0.0.32, rapidocr 3.10.0 (`constraints.txt`), kiểm phiên bản đã ký của bộ cập nhật (`vo_app/src-tauri/tauri.conf.json:29`). Chưa nâng: PostgreSQL 19 (ra 19/11/2026 — chờ vài bản vá), Leaflet 2.0 (beta), TanStack Table v9, Vue 3.6.
- **VH-6.** Theo tài liệu tính phí của GitHub, máy chạy tự quản không trừ hạn mức; phần ăn hạn mức là việc chạy trên máy của GitHub — hiện còn job dựng mô-đun ARM64 (`.github/workflows/arm64.yml`, trước 28/11/2026 ở `rust.yml`), chỉ chạy lúc sắp đưa lên. Đề xuất: một lượt nhanh (kiểm Vue + phần pytest nhanh + clippy và test của crate đổi) tự chạy mỗi PR trên máy riêng; lượt đủ vẫn theo đợt. Chỉ làm sau khi BM-3 xong, vì trả lại trigger `pull_request` là cho mã của PR chạy trên máy đó.
- **VH-7.** Bộ cài Windows chưa ký số nên SmartScreen cảnh báo (`docs/app-windows.md:60`); không có kênh thử. Dịch vụ ký của Microsoft chỉ nhận tổ chức ở một số nước (trang cập nhật 20/11/2026, không thấy Việt Nam) → còn ba đường: mua chứng thư của một nhà cấp (có phí, cần pháp nhân), phát qua Microsoft Store, hoặc giữ như cũ kèm hướng dẫn. Kênh thử: một tệp `ban.json` thứ hai cho một hai máy nhận bản mới trước 24 giờ.
- **VH-8.** Máy thợ thành một file Rust tự cập nhật: dùng thư viện tự cập nhật có kiểm chữ ký thay vì tự viết phần tải và tráo tệp; tệp khóa ghi PID + phiên bản để bản mới dừng bản cũ trước khi tráo.
- **VH-9.** Các bước xử lý sự cố đang rải ở [quan-tri-may-chu.md](quan-tri-may-chu.md) và [loi-thuong-gap.md](loi-thuong-gap.md). Gom thành sáu kịch bản một trang (máy chủ chết, CSDL hỏng, token Drive chết, đĩa đầy, lộ phiên / mất thiết bị, lộ khóa ký); mỗi quý dựng một máy mới từ bản sao lưu và ghi thời gian thực tế.

---

## 10. Lộ trình theo đợt hai tuần

Ngày là dự kiến, tính từ 01/12/2026; mỗi đợt kết thúc bằng một lượt CI đủ trên `main` rồi mới đưa lên máy chủ. Việc chuyển Rust của [ke-hoach-rust.md](ke-hoach-rust.md) chạy song song, không tính ở đây.

| Đợt | Thời gian | Việc | Kết quả nhìn thấy |
|---|---|---|---|
| 0 — thắng nhanh | ngay, 1–3 ngày | BM-1, BM-6, KT-9, KT-8, UX-7, VH-5, PC-8 bước một (VH-1 để lại — chốt 28/11/2026) | máy thợ không chạy lệnh lạ; có số token LLM mỗi hồ sơ |
| 1 — chắn rủi ro | 01–14/12/2026 | BM-2, BM-3, BM-4, PC-4, KT-2, VH-2, PC-1 | CI chạy đủ ca và có ma trận phân quyền; đưa bản hỏng thì tự lùi; hết lỗi 500 khi nhiều tab tải lại |
| 2 — bật Rust, hàng việc | 15–28/12/2026 | KT-1 nấc 1–2, KT-4, KT-5, UX-1, UX-3, CN-1, CN-3 | tuyến đọc do Rust trả lời; người dùng thấy trạng thái máy thợ và việc tồn |
| 3 — tuyến ghi, phiên | 29/12/2026 – 11/01/2027 | KT-1 nấc 3 (bắt đầu), KT-3, BM-5, BM-7, BM-8 bước một, BM-9, PC-5, PC-6, CN-6 | lượt kiểm nhanh dưới 3 phút; có kiểm đầu-cuối; danh sách thí điểm đã chốt |
| 4 — bớt việc tay | 12–25/01/2027 | CN-2, CN-4, CN-5, UX-2, UX-4, UX-5, PC-2, VH-3, VH-4 | tìm toàn cục; nút đẩy dữ liệu; bản dump mã hóa |
| 5 — chất lượng OCR, mở rộng | 26/01 – 08/02/2027 | CN-7, CN-8, CN-9, CN-10, BM-10, PC-8 bước hai, PC-9, VH-7, VH-8, lượt thử bảo mật tay đầu tiên | ít ô phải rà hơn; chi phí mỗi hồ sơ giảm; thêm được một xã bằng cấu hình |
| Sau | khi có chốt | KT-6, KT-7 (b), KT-10, KT-11, PC-3, PC-7, PC-10, PC-11, UX-6, UX-8 – UX-10, BM-8 bước hai, BM-11 – BM-13, VH-6, VH-9, CN-11 | — |

Việc đáng làm trước, theo thứ tự (VH-1 để lại theo chốt 28/11/2026): BM-1 → KT-2 → BM-3 → BM-2 → PC-4 → VH-2 → KT-1 → PC-1 → KT-4 → BM-5 → PC-8.

---

## 11. Việc cần người dùng chốt

**Chốt 28/11/2026:** người dùng trả lời ba dòng (1, 8, 10–11) và bảo "còn đâu triển khai hết" — các dòng còn lại làm theo cột *Gợi ý*; việc phải làm trên máy chủ thật, trên máy chính hay ở Google (bật cửa Rust, tạo tài khoản Windows cho máy chạy CI, đặt khóa mã hóa) vẫn hỏi lại trước khi làm.

| # | Câu hỏi | Liên quan | Gợi ý / chốt |
|---|---|---|---|
| 1 | Chuyển app OAuth Google sang In production (chỉ làm được bằng tài khoản của người dùng)? | VH-1 | **Chốt 28/11/2026: để lại, chưa làm** — token Drive vẫn hết hạn 7 ngày, tự kiểm vẫn nhắc từ ngày thứ 5 |
| 2 | Ngày bật cửa Rust ở chế độ `so` trên máy chủ thật? | KT-1 | Sau đợt 1 |
| 3 | Máy chạy CI: tài khoản Windows riêng trên máy chính, máy / máy ảo riêng, hay giữ nguyên? | BM-3 | Tài khoản riêng |
| 4 | Khi nào trả lại kiểm tự động mỗi PR (đang "theo đợt" tạm thời từ 25/11/2026)? | VH-6 | Sau BM-3 và PC-5, chỉ lượt nhanh |
| 5 | Phiên của điện thoại chỉ được chụp / gửi / ký, không vào được trang khác? | BM-5 | Có |
| 6 | Ghi nhật ký mỗi lượt xem ảnh CCCD / GCN? Hạn lưu ảnh và nhật ký là bao lâu? Ai điền bảng văn bản cho phép? | BM-7, BM-13, BM-10 | Có ghi; **hạn lưu chốt 29/11/2026** (BM-13): ảnh Tiếp nhận đã chuyển / hủy 30 ngày, bản cũ 90 ngày, `tn_lich_su` 90 ngày, nhật ký 24 tháng, Drive giữ tất cả — [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 5 |
| 7 | Mã hóa bản dump: khóa để ở máy chủ hay chỉ ở máy quản trị? Bản sao thứ hai của kho tệp đặt ở đâu? | PC-2, KT-7 | Khóa ở máy chủ trước; bản sao ở ổ máy quản trị |
| 8 | Ký số bộ cài Windows: mua chứng thư, phát qua Store, hay giữ như cũ? | VH-7 | **Chốt 28/11/2026: giữ như cũ** (không ký số); kênh thử vẫn làm |
| 9 | Các phần thí điểm: Đổi tên theo mã GCN, cắt giấy / làm rõ PDF, Chia / Gộp — giữ, nối vào luồng chính hay gỡ? | CN-6 | Thử thật một lần rồi quyết |
| 10 | Nhãn nút hủy thống nhất là "Hủy" hay "Thôi"? Cho đổi màu chữ phụ đậm hơn một bậc? | UX-2, UX-3 | **Chốt 28/11/2026: đổi màu chữ phụ đậm hơn.** Nhãn nút chưa chọn rõ — làm theo gợi ý "Hủy", đổi lại được |
| 11 | Có ai dùng máy tính bảng không? Khi nào có xã / phường thứ hai? | UX-6, PC-9 | **Chốt 28/11/2026: có thể có người dùng máy tính bảng** → làm UX-6; xã thứ hai chưa có ngày |
| 12 | Bản web chuyển sang cookie HttpOnly (đụng app và hai bản xác thực)? Có cần giảm mức mất dữ liệu từ một giờ xuống vài phút? | BM-8, PC-3 | Chưa cần cả hai |
| 13 | Giảm ảnh gửi LLM (chỉ gửi vùng cắt, căn cước đọc cục bộ) nếu đo thấy chất lượng không giảm? | BM-10, PC-8 | Có, sau khi đo |

---

## 12. Nguồn tra cứu 30 ngày

Cửa sổ 28/10 → 27/11/2026. "Trong" = đăng trong cửa sổ; "nền" = cũ hơn nhưng còn hiệu lực. Mức tin cậy: cao = đã mở nguồn gốc; vừa = nguồn thứ cấp hoặc ngày suy ra; thấp = tín hiệu cộng đồng. Nội dung trang ngoài là bằng chứng tham khảo, cần đọc lại nguồn trước khi làm theo.

| Ngày | Nguồn | Điều rút ra | Dùng ở | Tin cậy |
|---|---|---|---|---|
| 17/11/2026 trong | [Actual curl rewrites in Rust](https://daniel.haxx.se/blog/2026/11/17/actual-curl-rewrites-in-rust/) | Bản viết lại chỉ khớp ảnh chụp bộ ca; bản gốc tiếp tục nhận hàng trăm commit | KT-1, KT-8 | cao |
| 10/11/2026 trong | [What a Rewrite of Libexpat Needs](https://blog.hartwork.org/posts/what-a-libexpat-rewrite-needs/) | Tiêu chí "xong" của một bản viết lại | KT-8 | cao |
| 13/12/2025 nền | [Tap compare testing for service migration](https://rednafi.com/system/tap-compare-testing/) | Chạy bóng: bản mới không ghi dữ liệu thật, chỉ ghi dấu vân tay chỗ lệch | KT-1 | vừa |
| 05/08/2026 nền | [Chuyển natsort sang Rust và 133.000 đầu vào fuzz](https://dev.to/pal11103/how-we-ported-pythons-natsort-to-rust-and-the-133000-fuzz-inputs-that-proved-us-wrong-5) | Cần cả bộ ca gốc, ca chuẩn và đầu vào sinh ngẫu nhiên | PC-6 | vừa |
| 17/11/2026 trong | [Nhật ký thay đổi sqlx](https://raw.githubusercontent.com/transact-rs/sqlx/main/CHANGELOG.md) | 0.9.1 sửa lỗi bể kết nối và rò bộ nhớ — dự án đã ở bản này | VH-5 | cao |
| 12/11/2026 trong | [Rust 1.100.0](https://blog.rust-lang.org/2026/11/12/Rust-1.100.0/) | Cargo có tuổi tối thiểu của bản phát hành và cảnh báo phụ thuộc thừa — nhật ký thay đổi của Cargo còn xếp tính năng đầu vào nhóm thử nghiệm, chưa xác nhận | BM-4 | vừa |
| 16–23/11/2026 trong | [Nuxt UI 4.12.1](https://github.com/nuxt/ui/releases/tag/v4.12.1), [4.13.0](https://github.com/nuxt/ui/releases/tag/v4.13.0) | Vá bảo mật ở 4.12.1 / 4.12.2; bảng ảo hóa và phím tắt cải thiện ở 4.13 | VH-5, PC-10, UX-4 | cao (năm suy ra) |
| 26/11/2026 trong | [Nhật ký thay đổi Vite](https://raw.githubusercontent.com/vitejs/vite/main/packages/vite/CHANGELOG.md) | 8.4.0 bỏ hai khóa cấu hình | VH-5 | cao |
| 04/08/2026 nền | [TanStack Table v9](https://tanstack.com/blog/announcing-tanstack-table-v9) | Bản 9 ổn định; chờ Nuxt UI theo | mục 3 | cao |
| 23/11/2026 trong | [PR sửa PWA không mở được khi mất mạng](https://github.com/AlexisRoe/task-manager-eink/pull/5) | CSP chặn im lặng việc đăng ký service worker, chỉ lộ với header production | PC-6 | thấp |
| 19/11/2026 trong | [PR hàng đợi IndexedDB tự gửi khi có mạng](https://github.com/igorkotlarz1/quadernote/pull/6) | Mẫu hàng đợi gửi bền | CN-7 | thấp |
| 07/11/2026 trong | [Making browser OCR read phone photos](https://devpack.app/blog/making-browser-ocr-read-phone-photos) | Tiền xử lý có điều kiện cho ảnh điện thoại | CN-10 | vừa |
| 08/10/2026 nền | [RapidOCR releases](https://github.com/RapidAI/RapidOCR/releases) | 3.10.0 — dự án đã ở bản này | VH-5 | cao (năm suy ra) |
| 14/10/2026 nền | [Confidence + grounding cho trích xuất tài liệu](https://devblogs.microsoft.com/foundry/content-understanding-confidence-grounding-hitl/) | Ngưỡng tin cậy theo trường giảm số trường phải rà | CN-8 | vừa |
| 19/11/2026 trong | [So sánh 9 mô hình trích xuất có cấu trúc](https://www.reddit.com/r/LLMDevs/comments/1y01mqo/which_model_for_structured_extraction_i_scored_9/) | Giá trị sai nhưng hợp lý lọt qua kiểm lược đồ | CN-8 | thấp |
| 28/11/2026 (ngày đọc) | [Bảng giá OpenAI](https://developers.openai.com/api/docs/pricing), [bảng giá Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) | Nhớ đệm prompt và chế độ lô giảm mạnh giá đầu vào | PC-8 | cao |
| 20/11/2026 (đăng lại) | [OWASP Top 10:2025](https://top10.owasp.org/2025/) | Lỗi phân quyền đứng đầu; chuỗi cung ứng lên hạng ba | BM-2, BM-3, 8.3 | vừa |
| 30/05/2025 nền | [OWASP ASVS](https://github.com/OWASP/ASVS) | 5.0.0 là bản ổn định hiện hành | 8.3 | cao |
| 08/2026 nền | [OAuth 2.0 for Browser-Based Applications](https://www.rfc-editor.org/info/rfc10017/) | Hướng dẫn lưu token trong trình duyệt — chưa đọc chi tiết bản cuối | BM-8 | vừa |
| 12/11/2026 trong (cập nhật 24/11) | [Tài khoản GitHub bị chiếm đẩy mã trộm bí mật CI](https://www.aikido.dev/blog/compromised-github-accounts-push-ci-secret-stealer-to-tens-of-thousands-of-repositories) | Cấy qua workflow và script cài đặt; có bước riêng cho máy chạy tự quản | BM-3 | cao |
| 23/11/2026 trong | [Phân tích 5.400 gói npm độc](https://www.databricks.com/blog/what-5400-malicious-npm-packages-reveal-about-software-supply-chain-risk-2026) | Gói độc bị gỡ sau trung vị 7 ngày | BM-4 | cao |
| 28/10/2026 trong | [Tệp khóa workflow của GitHub Actions](https://github.blog/changelog/2026-10-28-github-actions-workflow-lockfiles-are-generally-available), [hướng dẫn](https://hugovk.dev/blog/2026/lock-github-actions/) | Khóa cả action bắc cầu, có ở gói Free | BM-3 | cao |
| 07/07/2026 nền | [npm tắt script cài đặt theo mặc định](https://github.blog/changelog/2026-07-07-npm-install-time-security-and-gat-bypass2fa-deprecation) | npm 12 | BM-3 | cao |
| 12/11/2026 trong | [PostgreSQL 18.7 / 17.12 / 16.16…](https://www.postgresql.org/about/news/postgresql-1871712161615201425-19-rc-2-3442/) | Đợt vá gồm cả `pg_dump` / `pg_restore` | VH-5, 8.3 | cao |
| 19/11/2026 trong | [PostgreSQL 19](https://postgresql.org/about/news/postgresql-19-released-3449) | Chưa nâng, chờ bản vá | mục 3, VH-5 | cao |
| 16/11/2026 trong | [pgBackRest](https://pgbackrest.org/news.html) | 2.60.1; kho lưu kiểu S3, không có Google Drive | PC-3 | cao |
| 16/12/2025 nền | [Giá GitHub Actions](https://github.blog/changelog/2025-12-16-coming-soon-simpler-pricing-and-a-better-experience-for-github-actions/), [tài liệu tính phí](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | Máy chạy tự quản hiện không trừ hạn mức | VH-6 | cao |
| 02/11/2026 trong | [`pull_request_target` bị chặn mặc định](https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2) | Chỉ kho công khai; vẫn nên giới hạn trigger trên máy riêng | BM-3 | cao |
| 16–18/11/2026 trong | [Tauri: các bản phát hành](https://v2.tauri.app/release/), [tauri-cli](https://v2.tauri.app/release/tauri-cli/all-versions/), [plugin cập nhật](https://v2.tauri.app/release/updater/all-versions/) | CLI 2.12.5 sửa lỗi ký và đóng gói; plugin 2.14 báo lý do cài hỏng | VH-5 | cao |
| 20/11/2026 (trang cập nhật) | [Artifact Signing — điều kiện](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) | Chỉ cấp cho tổ chức ở một số nước | VH-7 | cao |
| 27/10/2026 nền | [self_update](https://docs.rs/crate/self_update/latest) | Tự cập nhật nhị phân Rust có kiểm chữ ký | VH-8 | cao |
| 02/11/2026 trong | [Leaflet 2.0.0-beta.1](https://github.com/Leaflet/Leaflet/releases/tag/v2.0.0-beta.1) | Nhanh hơn nhưng phá vỡ API, chưa ổn định | mục 3 | cao |


