# Bản web (GĐ9) — kế hoạch

Người dùng chốt ngày 16/11/2026 ([bao-tri.md](bao-tri.md) mục 7, đổi hướng so với 14/11 "không làm bản web"): ngoài app Windows và Bá Nin Quét, có **bản web** — mở trình duyệt vào `https://banin.id.vn`, đăng nhập Google, làm thẳng trên máy chủ trung tâm, không cài gì.

- Phần 1 (trang đầu `/` + tải app) **đã gộp** (PR #417) — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5k.
- Phần 2, bản web đầy đủ, làm theo các giai đoạn dưới. Mỗi giai đoạn là một PR.

Tài liệu này là kế hoạch. Giai đoạn nào xong thì ghi trạng thái ở mục 6 và chuyển phần mô tả sang tài liệu của khu vực đó.

## 1. Hiện trạng trước GĐ9 (16/11/2026)

Mục này tả chương trình **trước khi** làm bản web — cơ sở của kế hoạch, không cập nhật theo từng giai đoạn. Cái gì đã có trên bản web: xem mục 2 (dòng *Trang nào có trên web*) và mục 6.

**SPA `ui/web` chạy trong app qua máy chủ giao diện 8501.** Nơi làm = Máy chủ trung tâm thì trang gọi thẳng máy chủ trung tâm (`ui/web/src/api/trung-tam.ts`):

- chuỗi phiên lấy từ vỏ Tauri (lệnh `phien_trung_tam`), giữ trong bộ nhớ trang;
- mọi yêu cầu kèm `Authorization: Bearer`;
- luồng sự kiện đọc bằng fetch.

**Khung trang vẫn dựa vào máy chủ giao diện 8501**, kể cả khi Nơi làm = Máy chủ trung tâm:

| Phần | Gọi gì trên 8501 |
|---|---|
| Khởi động, danh sách trang thanh bên | `/api/he-thong/khoi-dong` |
| Ngữ cảnh, ô chọn Địa bàn / Thôn | `/api/ngu-canh`, `/api/dia-ban/*`, `/api/thon/*` — Nơi làm = Máy chủ trung tâm thì ghép địa bàn của máy chủ theo mã địa bàn đang chọn trên máy |
| Theo dõi việc chạy trên máy | `/api/viec/*` |

**Từng trang** — trang nào dùng được trên máy chủ trung tâm, trang nào còn cần máy:

| Trang | Trên máy chủ trung tâm | Còn cần máy |
|---|---|---|
| Rà soát OCR, Sổ theo dõi, Bản đồ, Tiếp nhận hồ sơ | Đủ | Mở PDF hồ sơ (chế độ trên máy) — trên web thay bằng tải / xem từ kho tệp (Sổ theo dõi: cột *Xem hồ sơ* từ 17/11/2026 — [giao-dien.md](giao-dien.md) mục 5) |
| Chạy bước Excel (Bước 0, Bước 1) | Máy chủ chạy ngay (Bước 1 từ 18/11/2026 — `trung_tam/buoc_1.py`, không qua máy thợ) | Không |
| Chạy bước OCR (Bước 4), Đổi tên theo mã GCN | Qua máy thợ | Không |
| Nhập đơn đăng ký | Lưu đơn lên máy chủ | Dựng tệp Word / PDF của đơn ở 8501 (`/api/nhap-don/dung-don`, ảnh điện thoại) |
| Quản trị | Bốn mục máy chủ trung tâm (`tt_*`, chỉ hiện trong app), Bộ bản đồ | Tỉnh / xã / thôn / tờ, kho Drive, Đóng gói |
| Cài đặt | — | Khối App Bá Nin (lệnh vỏ Tauri) |
| Tiến độ, Hướng dẫn | Không (lúc đó — Hỏi đáp có từ 16/11/2026, Tiến độ từ 17/11/2026, đủ năm tab từ lượt hai cùng ngày: mục 6) | Toàn bộ |

**Máy chủ trung tâm đã có gì cho web:**

- `POST /api/v1/dang-nhap/google` nhận ID token. Audience nằm trong `TRUNG_TAM_GOOGLE_CLIENT_IDS`, trên Oracle đã có client Web `957965304282-6ckrsvvga23c68g9r3dk4g9or81h28jd…` (client Bá Nin Quét dùng).
- Thiếu `X-BaNin-Ban` thì máy chủ không chặn 426, nên trình duyệt không bị chặn.
- Loại thiết bị chưa có `web`: hiện chỉ có `windows`, `mac`, `android`, `ios`, `khac`, `tho`.
- Mỗi tuyến tải lên tự giới hạn cỡ (413). Lớp chung `trung_tam/bao_mat.py` (GĐ9-4): giới hạn tần suất hai tuyến đăng nhập (429), trần thân yêu cầu chung (413), header / CSP cho trang HTML — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5o.
- `GET /` là trang đầu (CSP chặn mọi script). Liên kết ghép nối `/?ghep=` cũng trỏ vào `/`. Vì vậy SPA không đặt ở `/`.

## 2. Hướng chọn

| Việc | Chọn | Lý do / bỏ gì |
|---|---|---|
| Tên miền | **`https://banin.id.vn`** (tên gốc) là bản web — người dùng 16/11/2026: "bản web chắc để là https://banin.id.vn thôi nhỉ". Trang đầu `/` có nút chính *Vào làm việc* → `/lam-viec/` (màn đăng nhập Google) và nút tải app. `app.banin.id.vn` giữ cho app Windows / Android gọi API, cùng máy chủ sau Caddy; mở bằng trình duyệt thì `/` và `/lam-viec/…` chuyển 307 sang `banin.id.vn` (biến `TRUNG_TAM_WEB_GOC`) | Đăng nhập Google chỉ chạy ở nguồn gốc đã khai, nên trang chỉ ở một tên. API của app không chuyển; liên kết ghép `/?ghep=` không chuyển |
| Đặt SPA ở đâu | `https://banin.id.vn/lam-viec/`, cùng nguồn gốc với API (`banin.id.vn/api/v1/…`) | Không cần CORS, không đụng `/` và `/?ghep=`. Bỏ đặt SPA thẳng ở `/`: trang đầu (tải app) và liên kết ghép đã dùng `/` |
| Một bản dựng cho hai nơi | Vite `base: './'`. `index.html` có `<base href="/">`; máy chủ trung tâm thay thành `<base href="/lam-viec/">` lúc phục vụ. Router lấy gốc từ `document.baseURI` | Không dựng hai lần. `ui/web/dist` do CI dựng sau khi gộp vẫn dùng chung cho 8501 và máy chủ |
| Đưa bản dựng lên máy chủ | `dua_len.py` gói thêm `ui/web/dist` (đã có trong `main`) | Bỏ dựng trên Oracle: phải cài Node |
| Nhận biết chế độ web | Trang chạy dưới `/lam-viec/` → chế độ web: không gọi `/api/...` của 8501, Nơi làm luôn = Máy chủ trung tâm | — |
| Đăng nhập | Google Identity Services, nút *Đăng nhập bằng Google*, ra ID token → `POST /api/v1/dang-nhap/google`, `thiet_bi.loai = 'web'` | Client Web đã có. Client ID trang lấy từ `GET /api/v1/web/cau-hinh` (biến mới `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID`). Không có biến đó thì trang báo chưa bật đăng nhập web |
| Giữ phiên | Chuỗi phiên trong **sessionStorage** của thẻ trình duyệt: F5 còn, đóng thẻ là hết. Phiên web hạn **12 giờ** (máy chủ cắt theo `loai = 'web'`), nút Đăng xuất gọi `POST /api/v1/dang-xuat` (đã có) | Mọi tuyến đang dùng `Authorization`, nên không có CSRF. Bỏ cookie HttpOnly: phải sửa cách kiểm phiên của mọi tuyến + chống CSRF. Rủi ro XSS đọc chuỗi phiên chặn bằng CSP chặt (dưới) + Vue tự thoát chữ |
| Quyền | Không đổi: máy chủ kiểm quyền theo người + địa bàn như app | — |
| Trang nào có trên web | Rà soát OCR, Sổ theo dõi, Bản đồ, Tiếp nhận hồ sơ, Chạy bước Excel / Chạy bước OCR / Đổi tên theo mã GCN (qua máy thợ), Nhập đơn (GĐ9-3), Quản trị (năm mục địa bàn từ 16/11/2026 tối, Bộ bản đồ, ba mục máy chủ), Cài đặt (tài khoản, đăng xuất) | Không có: nhóm Kho Drive / Đóng gói của trang Quản trị. Tiến độ có từ 17/11/2026: số liệu, rồi tab Theo thời gian và tab Báo cáo ngày (mục 6). Khối App Bá Nin (trang Cài đặt) chỉ khi bản web chạy trong app 0.7.0. Hỏi đáp: có từ 16/11/2026 (mục 6) |

**CSP của `/lam-viec/`:**

```
default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client 'sha256-…' 'sha256-…';
style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style;
img-src 'self' data: blob: https://mt1.google.com https://server.arcgisonline.com https://tile.openstreetmap.org;
connect-src 'self' https://accounts.google.com/gsi/; frame-src 'self' blob: https://accounts.google.com/gsi/;
object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
```

`style-src 'unsafe-inline'` phải giữ vì Nuxt UI / Reka đặt style trong thẻ. Script ngoài nguồn gốc chỉ có thư viện của Google. Ảnh ngoài: ảnh nền trang Bản đồ. Trong mã: `trung_tam/bao_mat.py` `CSP_WEB` (tuyến `/lam-viec/` dùng chính hằng này).

## 3. Bảo mật khi mở ra Internet

Phần máy chủ dưới đây (header, giới hạn đăng nhập, cỡ yêu cầu, Caddy) đã làm ở GĐ9-4 — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5o; kết quả rà tuyến ở [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 8. Khác kế hoạch: tuyến chưa đăng nhập trần thân 1 MB (đã đăng nhập 300 MB); Caddy chặn ở 320 MiB; CSP thêm `img-src` ảnh nền Bản đồ + `blob:`, `frame-src 'self' blob:`; `/api/v1/dang-nhap/ma-ghep` cũng bị giới hạn tần suất.

- **Header** trên mọi trả lời HTML: CSP như trên, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Permissions-Policy` (tắt camera / micro / định vị; trang Tiếp nhận trên web không chụp ảnh). HSTS đặt ở Caddy.
- **Đăng nhập:**
  - giới hạn tần suất `POST /api/v1/dang-nhap/google` theo IP: 10 lần / phút, quá thì `429`. Đếm trong bộ nhớ, vì uvicorn chạy một tiến trình;
  - Gmail chưa được cấp vẫn trả `403` như cũ;
  - nhật ký ghi lần đăng nhập web.
- **Cỡ yêu cầu:**
  - giữ giới hạn của từng tuyến (lớn nhất 300 MB — `nhap.py`);
  - thêm một chặn chung trước khi đọc thân: `Content-Length` > 300 MB thì trả `413`;
  - Caddy `request_body max_size` 300 MB. Sửa `cai_dat.sh`: báo phiên GĐ2-C đang giữ file đó.
- **Lỗi:** giữ bộ bắt lỗi của `trung_tam/loi.py` — chỉ câu tiếng Việt + mã lỗi 6 ký tự, không đường dẫn hay lỗi Python. Thêm test cho tuyến tĩnh: đường dẫn `..`, tên lạ, thư mục.
- **Tệp tĩnh:**
  - chỉ phục vụ tệp trong `ui/web/dist`;
  - `assets/*` có băm trong tên: `Cache-Control: immutable`; `index.html`: `no-cache`;
  - đường dẫn không có tệp thì trả `index.html` (router của SPA), trừ `assets/*` → tìm trong bản dựng của bản trước (`TRUNG_TAM_WEB_DIST_CU`), không có → `404`; trang tải chunk lỗi thì tự tải lại một lần (16/11/2026 — tab mở trước lần đưa lên).
- **Không đổi:** CORS (danh sách nguồn gốc của app). Trang web cùng nguồn gốc nên không cần thêm vào danh sách.

## 4. Việc người dùng tự làm (Google Cloud Console)

Một lần, trước khi thử đăng nhập web (GĐ9-1):

1. Google Cloud Console → **APIs & Services → Credentials** → mở client OAuth loại *Web application* `957965304282-6ckrsvvga23c68g9r3dk4g9or81h28jd…` (client Bá Nin Quét dùng).
2. **Authorized JavaScript origins** → *Add URI* → `https://banin.id.vn` (không có `/` cuối, không đường dẫn) → **Save**. Đổi có hiệu lực sau vài phút đến vài giờ.
3. Không cần thêm *Authorized redirect URIs*: Google Identity Services trả ID token qua cửa sổ nổi, không chuyển trang.
4. DNS: bản ghi A `@` (tên gốc `banin.id.vn`) → `129.221.140.229` ở nhà đăng ký tên miền; Caddy phục vụ thêm tên `banin.id.vn` (phiên điều phối thêm khi DNS xong).
5. Máy chủ: thêm hai dòng vào `/etc/banin/trung_tam.env`, rồi chạy lại `banin-api`:
   - `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID=957965304282-6ckrsvvga23c68g9r3dk4g9or81h28jd.apps.googleusercontent.com` (client này đã có trong `TRUNG_TAM_GOOGLE_CLIENT_IDS`);
   - `TRUNG_TAM_WEB_GOC=https://banin.id.vn` — chỉ đặt **sau khi** `banin.id.vn` đã chạy (DNS + Caddy), không thì `app.banin.id.vn/` chuyển sang tên chưa có.

## 5. Các giai đoạn

| GĐ | Nội dung | Kiểm |
|---|---|---|
| **GĐ9-1 — khung web + đăng nhập** | **Máy chủ:** tuyến tĩnh `/lam-viec/` (thay `<base>`, CSP, cache, chặn `..`); `GET /api/v1/web/cau-hinh`; loại thiết bị `web` (migration), hạn phiên web 12 giờ; `dua_len.py` gói `ui/web/dist`; nút chính trang đầu *Vào làm việc* → `/lam-viec/`; chuyển tên của app sang tên của bản web (`TRUNG_TAM_WEB_GOC`). **SPA:** `base: './'` + `<base href="/">`; chế độ web; trang đăng nhập Google; `layPhien` đọc sessionStorage; khung trang không gọi 8501 (danh sách trang cố định, ô Địa bàn / Thôn từ `/api/v1/dia-ban`); ba trang Rà soát OCR, Sổ theo dõi, Bản đồ chạy được | pytest API (tĩnh, cấu hình, chuyển tên miền, loại web, hạn phiên); Vitest chế độ web + đăng nhập (GIS giả); Playwright với máy chủ thử + dữ liệu giả; 8501 vẫn chạy như cũ |
| **GĐ9-2 — các trang qua máy thợ + Tiếp nhận + Quản trị** | Chạy bước Excel, Chạy bước OCR, Đổi tên theo mã GCN chỉ phần máy thợ; Tiếp nhận hồ sơ; Quản trị: bốn mục máy chủ + Bộ bản đồ (bỏ điều kiện `trongApp()`); Cài đặt trên web: tài khoản, đăng xuất; mở PDF hồ sơ = tải từ kho tệp | Như trên, từng trang |
| **GĐ9-3 — Nhập đơn trên web** | Dựng xem trước / Word / PDF của đơn và Thông báo kết quả trên máy chủ (`trung_tam/routers/nhap_don.py`, cùng khuôn `/api/nhap-don/*` của 8501 — chốt: PDF bằng Chromium trên máy chủ, không LibreOffice, không máy thợ); ảnh điện thoại vào bản dựng; trang Nhập đơn trên web gọi các tuyến đó | pytest dựng đơn trên máy chủ; đo PDF trên Ubuntu 24.04; thử in |
| **GĐ9-4 — rà bảo mật + tài liệu người dùng** | Giới hạn tần suất đăng nhập (`429`), chặn `Content-Length` chung (`413`), header bảo mật chung — middleware `trung_tam/bao_mat.py` (phiên GĐ9-4 nhận, GĐ9-1 không làm); rà lại toàn bộ khi mở Internet (CSP thật trên Oracle, thử tuyến lạ); Caddy `request_body` + HSTS (cùng phiên giữ `cai_dat.sh`); Hướng dẫn sử dụng phần web; mục trên trang đầu | Thử trên Oracle sau khi người dùng nói "Đưa lên" |

Đưa lên Oracle: chỉ khi người dùng nói "Đưa lên" (`trung_tam/trien_khai/dua_len.py`). Phiên điều phối gộp PR.

## 6. Trạng thái

| GĐ | Trạng thái |
|---|---|
| Phần 1 — trang đầu + tải app | PR #417 đã gộp 16/11/2026; đã lên Oracle, đang phát app Windows 0.7.0 và APK Bá Nin Quét 0.1.0 |
| GĐ9-1 | 16/11/2026 — PR GĐ9-1 (khung web + đăng nhập + ba trang). Mô tả: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5p, [giao-dien.md](giao-dien.md) mục 2.10. Đã lên Oracle 16/11/2026 (việc ở mục 4 đã xong: DNS, Caddy, hai biến của bản web); người dùng đã đăng nhập Google thật ở `https://banin.id.vn` |
| GĐ9-2 | 16/11/2026 — PR GĐ9-2: thêm Chạy bước Excel, Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy bước OCR; trang Quản trị cho quản trị viên (Người dùng, Thiết bị, Nhật ký, Bộ bản đồ). Không làm (tự chốt): trang Cài đặt trên web — Gmail + Đăng xuất đã ở thanh bên; nút mở PDF hồ sơ — chỉ có ở chế độ trên máy, trang Rà soát trên máy chủ đã xem ảnh trang từ kho tệp. Mô tả: [giao-dien.md](giao-dien.md) mục 2.10 |
| GĐ9-3 | 16/11/2026 — phần máy chủ dựng giấy (PR #423 đã gộp, [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5q), cài Chromium + phông (PR #424 đã gộp), trang Nhập đơn trên web (PR #425 đã gộp — [giao-dien.md](giao-dien.md) mục 3c), ảnh CCCD / chữ ký (điện thoại, tripod, chọn file, Ký trên màn hình — máy chủ xử lý ảnh) + dấu phân loại Bước 1 (PR #426), trang ba cột (PR #428); đã lên Oracle 16/11/2026, người dùng đã in thử PDF ở đó |
| GĐ9-4 | Phần máy chủ (giới hạn tần suất, trần thân yêu cầu, header / CSP, Caddy HSTS + `request_body`, rà tuyến) đã làm 16/11/2026 và đã lên Oracle. Thử trên Oracle 16/11/2026 (header / CSP, đường lạ, chuyển tên miền, CORS, `429`, `413`) đều đúng — bảng kết quả ở [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5o. Hướng dẫn sử dụng phần web: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 2d. Mục trên trang đầu: ba dòng dưới các nút nói mỗi nút dùng khi nào (đã lên Oracle 16/11/2026). Trang Hỏi đáp trên bản web (16/11/2026 tối, người dùng: "Chắc chắn rồi phải có"): nội dung từ máy chủ trung tâm, mục Bản web đứng đầu — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5r, [giao-dien.md](giao-dien.md) mục 8; cùng lần: thẻ trình duyệt ghi *Bá Nin* từ màn đăng nhập, câu báo việc chưa có trên bản web đổi chữ. Đã lên Oracle 16/11/2026 (bản `03991a85`): tuyến có mặt, trả `401` khi chưa đăng nhập; gọi thẳng hàm tuyến trên máy chủ: 75 câu / 5 nhóm, tìm "ep chay lai" 15 câu, 8 mục hướng dẫn; chưa mở trang sau đăng nhập trên Oracle |
| Trang Quản trị: các mục địa bàn | 16/11/2026 tối — người dùng: "Phần quản trị chưa đầy đủ nhỉ" → "Tất cả". Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ (cả quy đổi tờ) làm trên máy chủ trung tâm bằng đúng màn hình của bản trên máy; máy chủ trả cùng khuôn `/api/v1/quan-tri-dia-ban/*`, ghi qua vùng tạm bằng chính các hàm của bản trên máy; bảng mới `tinh` (migration `9a4c2e7b1d53`) — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5s, [giao-dien.md](giao-dien.md) mục 2.10. pytest + Vitest + trình duyệt với máy chủ trung tâm chạy trên máy (CSDL riêng, dữ liệu giả). Đã lên Oracle 16/11/2026 (bản `03991a85`, migration `9a4c2e7b1d53` đã chạy): tuyến có mặt; các hàm đọc chạy đúng trên dữ liệu thật của Cẩm Lý (9 thôn, 245 tờ, tổng quan 0,6 giây); chạy thử đủ vòng ghi ngay trên máy chủ trong một giao dịch rồi hủy (mục 5s của [may-chu-trung-tam.md](may-chu-trung-tam.md)) — đều đúng, không lưu gì; chưa mở trang sau đăng nhập trên Oracle. Không làm: cất / xóa địa bàn, nhóm Kho Drive, Đóng gói. 17/11/2026: lượt `day_len` từ máy quản trị không ghi đè khai báo vừa sửa trên bản web nữa (`--keo-khai-bao` / `--ghi-de-khai-bao` — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5i); quản trị viên vào được bản web khi máy chủ chưa có địa bàn nào ([giao-dien.md](giao-dien.md) mục 2.10) — chưa lên Oracle |
| Ô Thôn / TDP ở đầu trang | 17/11/2026 — rà soát bản web so với bản trên máy: khung Địa bàn làm việc của bản web chỉ chọn địa bàn, thôn luôn là cả xã (trang Bản đồ liệt kê *Cần quy chủ* cả xã, không thửa nào xám "TDP khác"; trang Nhập đơn không điền sẵn địa chỉ theo thôn). Thêm ô **Thôn / TDP** cạnh ô địa bàn: thôn của địa bàn khai trên máy chủ (`GET /api/v1/dia-ban/{id}/thon` — tuyến sẵn có, không đổi máy chủ), nhớ thôn mở lần trước theo từng địa bàn trên máy, thôn bị xóa / đổi tên thì về cả xã; trang Bản đồ theo thôn mới cả khi đang mở. Tự chốt: thôn không còn trên máy chủ thì bỏ (bản trên máy giữ thôn đang lưu); tên thẻ trình duyệt vẫn chỉ ghi xã như bản trên máy. Kiểm bằng Vitest (máy chủ giả); chưa bấm trên trình duyệt, chưa lên Oracle — [giao-dien.md](giao-dien.md) mục 2.10, mục 6 |
| Trang Tiến độ: phần số liệu | 17/11/2026 — rà soát tính năng giữa các bản: trang Tiến độ đứng đầu thanh bên của bản web như bản trên máy. Sáu ô số, các thanh và ba tab *Quy chủ và phân loại*, *Hồ sơ OCR theo thôn*, *Mọi địa bàn* (chỉ địa bàn tài khoản được cấp) lấy từ máy chủ trung tâm, cùng khuôn với 8501, tính bằng chính các hàm của `ui/core/tien_do.py` trên dữ liệu đọc từ CSDL — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5t, [giao-dien.md](giao-dien.md) mục 7b. **Còn lại:** tab *Báo cáo ngày* — bản web ẩn tab đó. Số Bước 1 / quy chủ: từ 17/11/2026 Bước 1 chạy ở máy thợ xong là ghi bảng `phan_loai_thua` (hàng "Chạy bước Excel trên bản web" dưới đây) — không còn chờ quản trị viên đẩy lên. pytest (cùng địa bàn giả dựng bằng file và trong CSDL, hai máy chủ trả cùng số) + Vitest; chưa mở trên trình duyệt, chưa lên Oracle |
| Trang Tiến độ: tab Theo thời gian + báo cáo gom cả xã | 17/11/2026 lượt hai: tab *Theo thời gian* có trên bản web như bản trên máy — sự kiện (lần chạy Bước 4, lần xuất báo cáo) gom theo tuần / tháng từ dữ liệu sẵn có, **mốc chụp hàng ngày** lưu ở bảng mới `tien_do_moc` (migration `c7a2e4f9d1b3`), trang chụp một lần mỗi ngày mỗi phiên trình duyệt cho các địa bàn tài khoản được xem; báo cáo gom cả xã xuất trên máy chủ được tính vào ô *Báo cáo Bước 5*, danh sách dưới bảng *Các phiên của địa bàn* và sự kiện "(cả xã)" — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5t. Mốc đã chụp ở máy quản trị lúc đó chưa đẩy lên (từ lượt "đủ số như bản trên máy" cùng ngày `day_len` đẩy — hàng dưới). pytest (hai máy chủ trả cùng khuôn tab, cùng nội dung mốc) + Vitest; chưa mở trên trình duyệt, chưa lên Oracle (cần `alembic upgrade head`) |
| Trang Tiến độ: tab Báo cáo ngày | 17/11/2026 lượt hai: tab *Báo cáo ngày* có trên bản web như bản trên máy — bảng TỔNG HỢP + bảng từng thôn, **▶ Cập nhật hôm nay**, **💾 Lưu số nhập tay** (bàn giao VPĐK, phân khai theo năm), **Lưu kỳ**, **⬇ Tải file báo cáo**; từ 17/11/2026 Tổng phân khai tự tính từ danh sách phân loại theo thôn và có hai bảng tờ bản đồ thôn cũ / quy đổi tờ như bản trên máy. Phép tính vẫn là `scripts/bao_cao_ngay.py` với nguồn đọc CSDL; file BÁO CÁO CÔNG VIỆC nằm trong cây tệp của địa bàn trên máy chủ (không bảng mới, không migration; file ở máy quản trị đưa lên bằng `day_len --tep bao_cao_ngay`); cập nhật xong ngay trong lời gọi, không tính thử công thức bằng LibreOffice; xem = quyền xem địa bàn, lưu / cập nhật = quyền sửa — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5t, [giao-dien.md](giao-dien.md) mục 7. pytest (hai nguồn cho cùng số; hai máy chủ trả cùng khuôn cả vòng) + Vitest; chưa mở trên trình duyệt, chưa lên Oracle |
| Chạy bước Excel trên bản web: ngang với trang trên máy | 17/11/2026 — rà soát tính năng giữa các bản, lượt hai. (1) Bước 1 **Phân loại** ở máy thợ xong thì máy chủ ghi kết quả của phiên vào bảng `phan_loai_thua` bằng chính hàm của lệnh đẩy (thay phần của TDP vừa chạy) — trang Tiến độ, Bản đồ và app điện thoại thấy ngay; bỏ câu "Bước 1 vừa chạy … chưa tính vào đây" ở trang Tiến độ. (2) Trang: ô phiên ghi kèm TDP / bước đã có, kiểm mã phiên lúc gõ + dòng "TDP … · Đã có: Bước 1", ô *Tổ dân phố của phiên* bắt buộc có gợi ý, câu cảnh báo trước khi chạy (phiên đã có kết quả Bước 1 sẽ bị ghi đè…) do máy chủ dựng, hộp hỏi khi tải Excel trùng tên, khung kết quả lần chạy gần nhất (dòng thống kê, dòng lỗi, *Tiếp theo*), ô *Tổng hợp thửa đã xử lý* dùng được danh sách đã làm của địa bàn trên máy chủ — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n, [giao-dien.md](giao-dien.md) mục 3. **Còn lại:** ~~Bước 0 Kiểm tra trên web~~, ~~log trực tiếp từ máy thợ~~ (lượt ba, hai dòng dưới); lưu danh sách đã làm của địa bàn ngay từ ô *Tổng hợp thửa đã xử lý* (trên web quản trị viên đưa danh sách lên); `day_len` từ máy quản trị vẫn thay cả bảng Bước 1 bằng các phiên của máy quản trị. pytest + Vitest; chưa mở trên trình duyệt, chưa chạy với máy thợ thật, chưa lên Oracle |
| Bước 0 Kiểm tra trên bản web | 17/11/2026 — lượt ba. Nút **▶ Chạy Bước 0 — Kiểm tra** ở khung Bước 1 (chế độ Phân loại) — `POST /api/v1/dia-ban/{id}/buoc-0` chạy `scripts/0_kiem_tra.py --luong excel` không đổi NGAY TRÊN MÁY CHỦ (vùng tạm như Bước 5), không qua máy thợ: Bước 0 chỉ đọc file đã có trên máy chủ và xong trong vài giây. Kết quả + Log (lọc, tải log) hiện ngay trên trang — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n, [giao-dien.md](giao-dien.md) mục 3. pytest + Vitest; chưa mở trên trình duyệt, chưa lên Oracle |
| Nhật ký chạy trực tiếp từ máy thợ | 17/11/2026 — lượt ba. Máy thợ gửi dần nhật ký của script theo lô (≤ 500 dòng, 5 giây một lần khi có dòng mới) bằng `POST /api/v1/tho/viec/{id}/nhat-ky` — tuyến này kiêm gia hạn; máy chủ giữ ≤ 1000 dòng cuối ở cột `viec.nhat_ky_truc_tiep` (migration `d2b7f4a9c6e1`), xóa khi việc xong. Nút **Nhật ký** của bảng việc mở hộp `LogView.vue` tự cập nhật — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n, [giao-dien.md](giao-dien.md) mục 3. pytest + Vitest; chưa chạy với máy thợ thật, chưa lên Oracle |
| Làm nốt bốn chỗ còn lệch | 17/11/2026 — sau ba lượt rà soát tính năng giữa các bản. (1) Trang Chạy bước Excel: ô *Tổng hợp thửa đã xử lý* đang chọn một file Excel thì có nút **Lưu làm danh sách đã làm của địa bàn** (hộp xác nhận, quyền sửa địa bàn) — `PUT /api/v1/dia-ban/{id}/da-lam`; trước đó chỉ quản trị viên đưa danh sách lên được bằng lệnh đẩy. (2) Lệnh đẩy của máy quản trị (`day_len`) không âm thầm thay ba thứ làm được trên bản web: danh sách đã làm vừa lưu ở đó (`--ghi-de-da-lam` mới thay), phần Bước 1 của TDP vừa chạy ở máy thợ mà máy quản trị chỉ có bản chạy trước (giữ bản mới hơn, không cờ), file Báo cáo ngày vừa sửa ở tab của bản web (`--ghi-de-bao-cao-ngay` mới thay). (3) Trang Đổi tên theo mã GCN còn dòng đã sửa mà đổi địa bàn ở ô Địa bàn làm việc thì hỏi **Đổi địa bàn?** trước. (4) Dòng trạng thái Bản đồ ở README hết ghi "thẻ thửa chỉ xem" (quy chủ trên thẻ thửa có từ 16/11). Không migration — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5f, 5i; [giao-dien.md](giao-dien.md) mục 3, 3d. pytest + Vitest; chưa bấm trên trình duyệt, chưa lên Oracle, chưa chạy `day_len` thật tới Oracle |
| Nhập đơn: đơn của ai người đó thấy | 17/11/2026 — người dùng: "các user làm đơn thì chỉ xem được của họ, admin có thể xem tổng hợp của tất cả user, để có thể in ra". Cột *Theo ngày* của trang Nhập đơn chỉ có đơn do chính người đang đăng nhập lưu (mục cột ghi *Đơn của bạn · theo ngày*); quản trị viên thấy đơn của mọi người, có ô **Người làm** để xem / tìm / **In cả ngày** / chuyển đơn của một người, dòng phụ của đơn ghi tên người làm. Lọc ở máy chủ (đơn của người khác trả 404 ở mọi tuyến đơn — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5m), không migration. Cùng lượt: nút **Ghép điện thoại** lên hàng nút trên bản xem trước, cạnh nút *Đổi chỗ hai khung*. Test máy chủ + Vitest; đã bấm trên trình duyệt với máy chủ trung tâm chạy trên máy (ba tài khoản giả); chưa lên Oracle |
| Trang Tiến độ: đủ số như bản trên máy | 17/11/2026 — người dùng: "trang tiến độ bản web chưa đầy đủ như http://127.0.0.1:8501/tien_do". So số thật của Cẩm Lý giữa hai bản: khuôn giống, chỗ lệch là dữ liệu trên máy chủ thiếu. (1) *Hồ sơ quét* tính cả hồ sơ đã OCR của phiên thôn (trước đó 0 khi máy quản trị chỉ đẩy phiên; thanh *OCR hồ sơ*, cột và biểu đồ theo thôn theo đó). (2) Lệnh đẩy `day_len` mang **báo cáo Bước 5 đã xuất ở máy quản trị** (của phiên đi cùng phiên, báo cáo gom đi ở mọi lượt) vào bảng `bao_cao` với giờ xuất của máy — ô *Báo cáo Bước 5*, cột *Báo cáo gần nhất* / *Báo cáo*, dòng *Báo cáo gom cả xã*, biểu đồ *Lần xuất báo cáo Bước 5*; báo cáo đẩy lên cũng hiện ở hộp Báo cáo Bước 5 (tải, đánh dấu bàn giao). (3) `day_len` mang **mốc chụp hàng ngày** của máy quản trị (chỉ thêm ngày máy chủ chưa có) — đường theo ngày của tab Theo thời gian. (4) Cột *Xong lúc* của phiên Bước 1 có giờ chạy. Hai tuyến nhận mới `PUT /api/v1/nhap/dia-ban/{id}/bao-cao`, `…/tien-do-moc`; không cờ mới, không migration — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5i, 5t. **Còn lại:** hồ sơ quét **chưa OCR** ở máy quản trị phải đẩy `--moi-ho-so-quet` mới được tính. **Sau khi đưa lên Oracle, máy quản trị phải chạy lại `day_len` (kèm `--moi-phien`) thì bản web mới đủ số.** pytest (hai máy chủ trả cùng số trên cùng địa bàn giả; lượt đẩy giả rồi đọc trang Tiến độ); chưa lên Oracle, chưa chạy `day_len` thật |
| Thôn cũ giữ thứ tự khai | 17/11/2026 — chỗ lệch cuối của trang Tiến độ: cột *Thôn cũ gộp vào* (tab Quy chủ) xếp thôn cũ theo độ dài tên chứ không theo thứ tự khai trong `thon.json`; cùng lỗi làm mục Thôn / TDP của trang Quản trị liệt kê sai thứ tự và `day_len --keo-khai-bao` ghi sai thứ tự về máy quản trị. Cột `thon.thon_cu` đổi sang JSONB dạng danh sách (migration `e7a1c5d9b3f2`), mã và thân các tuyến vẫn là dict; chỉ đổi thứ tự cũng là đổi — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 4, 5i, 5s, 5t. **Sau khi đưa lên Oracle: `alembic upgrade head` rồi máy quản trị chạy lại `day_len`** (thứ tự thôn cũ đang có trên máy chủ đã mất, chỉ lượt đẩy mới ghi lại được). pytest (hai máy chủ trả cùng chuỗi; lượt đẩy giả rồi `--keo-khai-bao`; migration chuyển dữ liệu cũ, lùi lại được); chưa lên Oracle, chưa chạy `day_len` thật |
| Bước 1 chạy trên máy chủ, không qua máy thợ | 18/11/2026 — người dùng (trang Chạy bước Excel của bản web, khối "Bước 1 — ở máy thợ"): "chạy bước 1 này giữ nguyên như đang có local đi chứ không có máy thợ gì hết á". Việc `buoc_1` vẫn xếp bằng `POST /api/v1/dia-ban/{id}/buoc-1` nhưng máy làm việc của máy chủ (`python -m trung_tam.lam_viec`, dịch vụ `banin-tho` trên Oracle) nhận ngay và chạy `scripts/1_process_land_data.py` không đổi trên vùng tạm (`trung_tam/buoc_1.py` — cùng kế hoạch với máy thợ: file của cây tệp chép từ kho, kết quả về cây tệp, bảng `phan_loai_thua`, tự xếp Bước 2); máy thợ không được giao `buoc_1` nữa (`viec.CHI_MAY_CHU`; tác vụ máy thợ cũ ghi `--loai buoc_1` vẫn chạy, bỏ qua loại đó). Oracle có sẵn LibreOffice 24.2 (Bước 0, Bước 5 đã dùng) — không cài thêm gì. Trang: khung **Bước 1 — Gộp, lọc, phân loại** (nhãn bước như trên máy), nút **▶ Chạy Bước 1**, khung đang chạy `ViecDangChay.vue` (câu "Đang chạy … trên máy chủ", Log nhật ký máy chủ gửi dần 3 giây một lần, **⏹ Dừng** = hủy việc — máy chủ dừng script, không ghi file nào), bảng việc **Bước 1 và Bước 2 đã chạy trên máy chủ**. Test: `tests/may_chu_trung_tam/test_buoc_1.py` (cả một lượt `1_process_land_data.py` thật qua `lam_viec`), `ui/web/tests/buoc-1-trung-tam.test.ts`. Chưa lên Oracle (chờ người dùng nói "Đưa lên"). |
| App Windows 0.7.0 = cửa sổ của bản web | 16/11/2026 — người dùng chọn "Chỉ mở bản web": app mở thẳng `<máy chủ>/lam-viec/`, bản web dùng phiên của app (lệnh `phien_trung_tam`, không nút Google — Google chặn đăng nhập trong webview nhúng), đăng nhập / đăng xuất / cập nhật app xin trang của app; capability cho nguồn gốc từ xa chỉ bốn lệnh; không nới CSP (kênh lệnh của Tauri tự chuyển sang `postMessage`) — [app-windows.md](app-windows.md) mục 1, 5c. Đã phát hành 16/11/2026 (Oracle đang phát 0.7.0); chưa thử với Gmail thật trên Oracle và lượt cập nhật 0.6.x → 0.7.0 trên máy thật |
