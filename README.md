# Bá Nin Land Documents

Hệ thống xử lý hồ sơ đất đai cấp xã / phường.
Từ Excel địa chính ra danh sách phân loại thửa và sổ theo dõi.
Từ PDF quét GCN + CCCD qua OCR, rà soát theo ảnh, ra báo cáo thu thập.
Kèm nhập đơn đăng ký đất đai (ĐKĐĐ) và bản đồ địa chính để quy chủ thửa.
Mọi trang chạy trên máy chủ trung tâm https://banin.id.vn.

> Máy chỉ hỗ trợ đọc: mọi giá trị đưa vào báo cáo đều qua người rà soát theo ảnh.

## Bối cảnh và người dùng

Bắt đầu cho phường Việt Yên; mỗi địa bàn, mỗi thôn / tổ dân phố làm với bộ file riêng.

- **Người vận hành** (cán bộ địa chính, tổ công tác): tiếp nhận hồ sơ, nhập đơn, rà soát OCR, xuất báo cáo.
- **Quản trị viên**: khai địa bàn, người dùng, bộ bản đồ; vận hành máy chủ và máy thợ.
- **Nhà phát triển**: sửa mã Python / Vue / Rust, chạy test, đưa bản mới lên máy chủ.

## Tính năng chính

- **Luồng Excel** (Bước 0 → 1, tự chạy Bước 2): kiểm tra, gộp / lọc / phân loại thửa, sổ theo dõi từng thửa.
- **Tiếp nhận hồ sơ**: điện thoại Bá Nin Quét chụp GCN / GT gửi qua Internet; máy chủ chuẩn hóa ảnh, đọc mã bìa.
- **OCR hồ sơ quét** (Bước 4): GPT qua 9router đọc GCN + CCCD, ghép người ↔ thửa thành bảng rà soát.
- **Rà soát OCR**: nhiều người cùng rà một bảng theo ảnh, khóa theo dòng; chia / gộp bảng.
- **Báo cáo** (Bước 5): BIEU 01 theo mẫu Excel, Thông báo kết quả, sổ bàn giao, gói hồ sơ lên Drive.
- **Nhập đơn đăng ký**: điền mẫu Word, in kèm CCCD và chữ ký; phiếu kê thửa cho đơn nhiều thửa.
- **Bản đồ**: tờ địa chính đọc từ .dgn, tô màu theo phân loại, quy chủ thửa; trong app Bá Nin (Windows) và Bá Nin Quét (Android) xem được khi mất mạng — trình duyệt thường cần mạng.
- **Sổ theo dõi**: sửa theo dòng, xem PDF hồ sơ, Google Sheet theo thôn để chia sẻ.
- **Tiến độ và báo cáo ngày**: số liệu từng thôn, file BÁO CÁO CÔNG VIỆC, bản Google Sheet cố định.
- **Quản trị**: tỉnh / xã / thôn, bộ bản đồ, người dùng, thiết bị, nhật ký.

## Kiến trúc

```mermaid
flowchart LR
  WEB["Trình duyệt<br/>banin.id.vn/lam-viec<br/>(cả điện thoại: /lam-viec/chup)"] --> API
  APP["App Bá Nin<br/>(Windows)"] --> API
  BNQ["Bá Nin Quét<br/>(Android)"] --> API
  subgraph MC["Máy chủ trung tâm (Oracle)"]
    API["FastAPI trung_tam/<br/>+ SPA Vue ui/web/dist"]
    CUA["Cửa Rust axum banin-may-chu<br/>(81/85 tuyến đọc + bước 1/2 đã bật)"] -.->|tuyến còn lại| API
  end
  API --> PG[("PostgreSQL")]
  API --> GG["Google Drive / Sheets"]
  THO["Máy thợ Windows<br/>OCR, đọc mã GCN, đọc .dgn"] -->|nhận việc từ hàng đợi| API
```

- Giao diện là SPA Vue 3 / Nuxt UI dựng sẵn, máy chủ trung tâm phục vụ ở `/lam-viec/`.
- Máy chủ giữ dữ liệu trong PostgreSQL, tệp hồ sơ trong kho tệp (sao lưu và Sheet trên Drive).
- Việc nặng chạy ở máy chủ (Bước 1) hoặc máy thợ Windows (Bước 4, đọc mã GCN, đọc .dgn).
- Cửa Rust đã bật production từ 24/12/2026: 81/85 tuyến đọc và lệnh bước 1/2 (`BANIN_LENH_RUST=buoc-1,buoc-2`) do Rust trả lời thật, 4 tuyến đọc giữ so (`quan-tri/so-do`, `quan-tri/truy-van-cham`, `suc-khoe`, `su-kien`), tuyến ghi phần lớn vẫn Python. 294/295 tuyến Python đã có bản Rust (đọc 83, ghi 186, tệp 25); tuyến chưa có còn `buoc-0` giữ Python theo chốt của Walter — 3 tuyến Chỉ in CCCD có bản Rust parity 30/12/2026 nhưng chỉ bật bằng dòng đích danh, production vẫn Python ([kế hoạch Rust](docs/ke-hoach-rust.md)).
- Chi tiết: [docs/kien-truc.md](docs/kien-truc.md), [docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md).

## Bắt đầu nhanh

**Người vận hành:** mở https://banin.id.vn, bấm *Vào làm việc*, đăng nhập Gmail được cấp quyền (hoặc app Bá Nin).

- Hướng dẫn từng trang, nút, phím tắt, lỗi: [docs/HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md).
- Bản web và đăng nhập: [docs/ban-web.md](docs/ban-web.md).

**Nhà phát triển** (Windows):

```bash
pip install -r requirements.txt -r requirements-cpu.txt -r trung_tam/requirements.txt -c constraints.txt   # máy GPU: bỏ requirements-cpu.txt
python -X utf8 -m pytest tests/ -q
python -m trung_tam                # máy chủ trung tâm thử, cổng 8600 — cần PostgreSQL + TRUNG_TAM_DB_URL
cd ui/web ; npm ci ; npm run dev   # Vite, proxy /api sang máy chủ thử (biến GTDD_API)
```

- Máy chủ thử cần PostgreSQL, `TRUNG_TAM_DB_URL`, `banin-csdl len` và một quản trị viên: [docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 2.
- Luôn chạy Python với `python -X utf8` (console Windows mặc định cp1252).
- Công cụ ngoài: LibreOffice (tính lại công thức báo cáo), MicroStation V8i (chỉ để đọc .dgn), Node 24 + npm 11 (chỉ khi sửa Vue).
- OCR cần 9router và khóa trong `.secrets/khoa_api.env`; GPU cho RapidOCR là tùy chọn — máy GPU không cài `requirements-cpu.txt` (onnxruntime bản CPU, đè mất bản GPU), cài bản GPU theo [docs/cai-dat.md](docs/cai-dat.md) mục 1.
- Cài đặt đầy đủ: [docs/cai-dat.md](docs/cai-dat.md). Lệnh từng bước: [docs/cac-buoc.md](docs/cac-buoc.md).

## Cây thư mục

```text
trung_tam/     máy chủ trung tâm (FastAPI + PostgreSQL), máy thợ, triển khai
ui/web/        giao diện Vue: src/ nguồn, dist/ bản dựng (CI dựng sau khi gộp)
ui/core/       logic Python dùng chung với trung_tam/
scripts/       Bước 0, 1, 2, 4, 5, OCR, bản đồ, báo cáo ngày, mô-đun ảnh dùng chung
rust/          workspace Rust: lõi nghiệp vụ, cửa máy chủ, máy thợ, lệnh banin
vo_app/        app Bá Nin trên Windows (Tauri, mở bản web)
data/          mẫu Word / Excel, bộ chuẩn OCR; dữ liệu thật theo địa bàn (không theo git)
tests/         pytest, chỉ dữ liệu giả
docs/          tài liệu kỹ thuật và hướng dẫn sử dụng
ba-nin-quet/   app Bá Nin Quét riêng (Mac / iPhone / Android / Windows)
```

Cây đầy đủ kèm mô tả từng file: [docs/kien-truc.md](docs/kien-truc.md) mục 4 và 5.

## Trạng thái

| Phần | Trạng thái |
|---|---|
| Bước 0, 1 (kèm 2), 4, 5, tình trạng toàn trình | Ổn định · 23/10/2026 |
| Bản đồ: đọc .dgn, trang Bản đồ, bộ bản đồ | Ổn định · 24/10/2026 |
| Báo cáo ngày theo mẫu trong code | Ổn định · 12/11/2026 |
| Nhập đơn đăng ký, phiếu kê thửa | Mới · 10/11/2026 |
| Chia / Gộp bảng rà soát | Mới · 13/11/2026 |
| Rà soát OCR trên máy chủ trung tâm | Mới · 15/11/2026 |
| Bản đồ trên máy chủ trung tâm | Mới · 15/11/2026 |
| Tiếp nhận hồ sơ + đơn ĐKĐĐ qua máy chủ trung tâm | Mới · 15/11/2026 |
| Bản web `/lam-viec/` | Mới · 16/11/2026 |
| Trang Bá Nin · Điện thoại (`/lam-viec/chup`) | Mới · 18/11/2026 |
| Bản đồ không cần mạng trong app | Mới · 19/11/2026 |
| Trang vỏ app Windows sáng/tối theo hệ thống + nút chọn tay (#1047) | Mới · 30/12/2026 |
| Bản web chống nháy sáng khi tải trang + đồng bộ sáng/tối giữa các tab, meta trang đầu (#1047) | Mới · 30/12/2026 |
| Đổi tên PDF hồ sơ quét theo mã GCN | Thí điểm · 10/11/2026 |
| Đồng bộ hai chiều CSDL ↔ sheet TDP (D2, DB thắng; Mỏ Thổ gỡ ánh xạ 26/12, chờ file riêng hệ thống) | Thí điểm · 28/12/2026 |
| Cửa Rust KT-1: 81/85 tuyến đọc + lệnh bước 1/2 chạy Rust thật, 4 tuyến giữ so | Ổn định · 24/12/2026 |
| VBDLIS: tiến độ máy chủ + xuất CSV + bản Rust tien-do đã gộp, chưa bật đích danh, để sau theo chốt 28/12 | Thí điểm · 28/12/2026 |
| i18n rà cuối đã gộp (#1835), tên tiếng Anh Python gom nguyên thư mục đã gộp xong (#1857 tại `main` `6200d57a`), token đóng sau đợt 79 | Mới · 01/01/2027 |
| Chỉ in CCCD + một nút Chụp CCCD (đã deploy production `6200d57a` 01/01/2027, kèm cam desktop #1845 + mobile #1848; 3 tuyến Chỉ in CCCD vẫn Python phục vụ, bản Rust parity chưa bật đích danh) | Mới · 01/01/2027 |
| Kiểm tổng 3 shard pytest song song trên máy GitHub | Mới · 28/12/2026 |
| Bản đồ TV | Đã gỡ · 22/12/2026 |
| Máy chủ tiếp nhận LAN cổng 8510 | Đã gỡ · 16/11/2026 |
| Giao diện cục bộ 8501, gói đóng gói Nuitka | Đã gỡ · 24/11/2026 |

Trạng thái từng phần ở bảng trên; chi tiết kỹ thuật ở [docs/README.md](docs/README.md), thay đổi từng đợt ở issue/PR/comment (Project #8).

## Kiểm thử

```bash
python -X utf8 -m pytest tests/ -q
cd ui/web && npm ci && npm run check
```

5449 test, chỉ dữ liệu giả, không cần MicroStation hay token Google thật.

- Máy chủ trung tâm (`tests/may_chu_trung_tam/`) cần PostgreSQL thử `TRUNG_TAM_DB_THU`; không có thì tự bỏ qua ([docs/may-chu-trung-tam.md](docs/may-chu-trung-tam.md) mục 7).
- Lớp `ui/core/` test thuần Python; thêm / bỏ test thì sửa số ở trên trong cùng PR.
- `tests/test_tai_lieu_khop_ma.py` kiểm tài liệu ↔ mã ↔ giao diện (cờ dòng lệnh, nhãn nút, số test này, Hướng dẫn chi tiết, phím tắt Bản đồ).
- `npm run check` = dựng + `vue-tsc` + ESLint + Vitest (không đếm vào số trên).
- CI chạy trên máy GitHub (hosted từ #1185, 26/12/2026): Kiểm nhanh mỗi PR là kiểm bắt buộc, Kiểm tổng (`kiem.yml`) chạy tay trên đúng head/`main` với 3 shard pytest song song; máy chính của Walter chỉ còn chạy Excel COM thật. CodeQL chạy theo tuần và chạy tay (#1407), không chạy mỗi PR.
- `ui/web/dist` không commit trong kho: workflow `dung-dist.yml` dựng sau khi gộp vào `main` có đổi `ui/web/`, giữ artifact `banin-dist-<mã cây ui/web/>` 90 ngày cho deploy tải đúng bản (#1676, [docs/bao-tri.md](docs/bao-tri.md) mục 3b).

## Tài liệu

Mục lục đầy đủ, mỗi file một dòng: [docs/README.md](docs/README.md).

| Người đọc | Tài liệu |
|---|---|
| Vận hành | [HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md), [loi-thuong-gap.md](docs/loi-thuong-gap.md), [ban-web.md](docs/ban-web.md) |
| Quản trị máy chủ | [quan-tri-may-chu.md](docs/quan-tri-may-chu.md), [so-tay-su-co.md](docs/so-tay-su-co.md), [app-windows.md](docs/app-windows.md) |
| Kỹ thuật | [kien-truc.md](docs/kien-truc.md), [cac-buoc.md](docs/cac-buoc.md), [giao-dien.md](docs/giao-dien.md), [may-chu-trung-tam.md](docs/may-chu-trung-tam.md), [bao-tri.md](docs/bao-tri.md) |
| Nghiệp vụ | [docs/nghiep-vu/](docs/nghiep-vu/README.md) — tài liệu nghiệp vụ (BA): tổng quan dự án, thuật ngữ, vai trò, quy trình, quy tắc nghiệp vụ… |
| Kế hoạch | [ke-hoach-cai-thien.md](docs/ke-hoach-cai-thien.md), [ke-hoach-rust.md](docs/ke-hoach-rust.md), [ke-hoach-tich-hop-vbdlis.md](docs/ke-hoach-tich-hop-vbdlis.md) (chỉ phần còn lại; việc đang làm theo dõi ở issue/Project #8) |

App **Bá Nin Quét** là app riêng (Swift, Kotlin, C#; không dùng chung mã, test hay bản dựng): [ba-nin-quet/README.md](ba-nin-quet/README.md).

## Đóng góp

- Nhánh, commit, PR, gộp: [.claude/rules/GIT_WORKFLOW_RULES.md](.claude/rules/GIT_WORKFLOW_RULES.md).
- Tài liệu đi cùng code, kiểm tra, giao diện đang chạy: [CLAUDE.md](CLAUDE.md).
- Sửa mã chỉ có hiệu lực với người dùng sau khi đưa lên máy chủ trung tâm.
- Không commit `ui/web/dist` trong PR; cách thêm một trang: trang Vue theo [quy-uoc.md](docs/chuyen-giao-dien/quy-uoc.md) mục 3.2 + tuyến ở `trung_tam/routers/`.
- Sau khi sửa: `graphify update .` (đồ thị `graphify-out/`, không sửa tay, không commit; `.graphifyignore` bỏ `ba-nin-quet/`).
- Tiếng Việt có dấu trong tài liệu và thông báo; tên file, thư mục, định danh không dấu.
  Thuật ngữ hiển thị là "phiên" (thư mục `dot/` và `--dot` giữ tên cũ).

## Bảo mật dữ liệu

- Hồ sơ thật (họ tên, CCCD, GCN) nằm trong `data/` và trên máy chủ; không vào kho mã.
- Không commit `data/` (trừ mẫu và README), `.secrets/` (khóa API, token Google).
- Chi tiết: [docs/bao-mat-luu-tru.md](docs/bao-mat-luu-tru.md).

## Giấy phép

Mã nguồn Bá Nin dùng giấy phép **ApacheNC-1.0** (Apache License 2.0 cộng mục 10
loại trừ Anthropic, PBC và Claude) — xem [LICENSE](LICENSE). Đây là giấy phép
source-available, không phải open source theo định nghĩa OSI. Các bản đã phát
hành trước khi chuyển đổi vẫn giữ Apache-2.0. Thư viện bên thứ ba giữ giấy phép
gốc của chúng.
