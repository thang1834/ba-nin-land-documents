# Kế hoạch: chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

## Bối cảnh

Streamlit trói giao diện: mỗi cú bấm chạy lại cả trang, phải lách bằng CSS/JS chèn tay (303 `session_state`, 77 `st.rerun`, 12 `<script>`), bảng / bản đồ / form bị giới hạn. Mục tiêu: viết lại **riêng giao diện**. Lõi `scripts/` (~28 nghìn dòng), định dạng dữ liệu, nhãn tiếng Việt và hành vi nghiệp vụ giữ nguyên.

Đã làm trước khi lập kế hoạch (thư mục nháp `…\scratchpad\chuyen-giao-dien\`):
- 7 bản đặc tả chuyển đổi (01 vỏ, 02 hạ tầng, 03 Chạy bước, 04 Tiếp nhận / Nhập đơn / Đổi tên, 05 Rà soát / Sổ, 06 Bản đồ, 07 Tiến độ / Báo cáo / Hỏi đáp / Quản trị kho). Mỗi bản dẫn file:dòng và có phần "Bổ sung sau soát" do người soát độc lập viết: 70 chỗ sai, 222 chỗ sót, ~830 dòng danh sách kiểm hành vi phải giữ.
- `10-tong-hop.md`: thành phần và dịch vụ dùng chung, quy ước API, chốt an toàn, ~50 lỗi sẵn có.
- `00-cong-nghe.md`: 148 nhận định công nghệ đã kiểm với nguồn chính thức.

Bạn đã chốt: **thay hẳn khi xong** (thử ở cổng 8502 trên dữ liệu tạm, Streamlit vẫn dùng hằng ngày tới lúc đổi); **chế độ máy và chế độ kho làm cùng lúc** ở mỗi trang; **phiên điều phối tự gộp PR vào nhánh tích hợp** (gộp vào `main` vẫn chờ bạn); **lỗi lõi sửa bằng PR riêng vào main trước**.

## Kiến trúc đích

```
Trình duyệt: Vue 3 + Vite + Nuxt UI 4.12 (SPA, build ra ui/web/dist)
      │  JSON qua /api/*, hỏi định kỳ trạng thái việc (1 s khi chạy, 3 s khi rảnh)
      ▼
FastAPI (một tiến trình uvicorn, một worker, 127.0.0.1, không --reload)
      │  app.frontend("/", fallback="index.html") phục vụ SPA, giữ url cũ (/so_theo_doi…)
      ▼
ui/core/* (phần thuần Python, dùng lại) + scripts/* (lõi, không đổi)
Máy chủ tiếp nhận 8510 (scripts/may_chu) giữ tách riêng, chỉ máy chủ giao diện gọi hộ.
```

Chọn công nghệ (theo `00-cong-nghe.md`):
- **Giao diện:** plugin `@nuxt/ui/vite`, không dùng framework Nuxt. Locale `vi`, `colorMode: false`, biểu tượng đóng gói sẵn (`icon.clientBundle` + `@iconify-json/*`) để chạy không mạng. Vue Router `createWebHistory` định tuyến theo file. TypeScript ghim 6.0.x (vue-tsc chưa chạy với TS 7). Vitest + vue-tsc.
- **Bản đồ:** Leaflet 1.9.4. Trang hiện tại đã là JS Leaflet viết tay qua folium, nên chép gần nguyên văn; không cần WebGL2.
- **Biểu đồ:** `UChart` (Nuxt UI 4.12 + `@tanstack/charts`, ghim chính xác), bỏ Altair. Riêng cột chồng ngang dùng `definition`; nếu không được thì dùng Chart.js 4.6.
- **Bảng lớn:** `UTable` với `virtualize`, `getRowId`, `watch-options deep:false`. Sổ phân trang 500 dòng, lọc và tìm ở máy chủ.
- **npm:** `.npmrc` gồm `save-exact`, `engine-strict`, `devEngines`; mỗi worktree tự `npm ci`. Không dùng chung `node_modules`, không dùng subst / junction.

## Bố cục mã mới

- `ui/api/`: FastAPI. `ung_dung.py` (`tao_ung_dung(root, root_mau)`), `ranh_gioi.py` (middleware ASGI thuần), `loi.py`, `ngu_canh.py`, `viec.py`, `kho.py`, `routers/<trang>.py`. Router tự phát hiện theo thư mục, để các phiên song song không cùng sửa một danh sách.
- `ui/web/`: Vite + Vue. `src/pages/<url cũ>.vue`, `src/components/chung/`, `src/api/`. `dist/` không commit trên nhánh trang (xem Gộp và build).
- `ui/core/*`, `scripts/*`: dùng lại. Chỉ tách hàm nghiệp vụ ra khỏi file view Streamlit khi cần.
- `tests/api/test_<trang>.py`: test API bằng TestClient trên cây dữ liệu tạm.
- `docs/chuyen-giao-dien/`: chép 7 bản đặc tả + tổng hợp + ghi chú công nghệ + `quy-uoc.md` (quy ước API, cách thêm trang, danh sách kiểm chung). Đây là tài liệu mọi phiên đọc.

## Quy ước API (theo `10-tong-hop.md` mục 4b)

- **Đường dẫn:** `/api/<nhóm-kebab>/<tài-nguyên>`, JSON snake_case. Handler `def` thường. GET không có tác dụng phụ.
- **Lỗi:** luôn `{"loi": <câu qua thong_bao.cau_loi>, "ma": <mã máy>}`. Không traceback, không đường dẫn .py; `SystemExit` của lõi đổi thành 4xx.
- **Mã trạng thái:** 422 `du_lieu_sai` · 401 `chua_dang_nhap_kho` · 403 `ranh_gioi` / `khong_du_quyen` / `dia_ban_chua_chia_se` · 409 `ngu_canh_doi` / `chua_co_dia_ban` / `du_lieu_doi` · 423 `dang_chay_viec` / `dang_khoa` / `file_dang_mo` · 507 `kho_gan_day` · 503 `may_chu_ban` · 202 cho việc nền.
- **Header:** mọi yêu cầu ghi gửi `X-GTDD: 1`, `X-GTDD-Dia-Ban`, `X-GTDD-TDP`. Lệch ngữ cảnh với máy chủ thì trả 409 và không làm gì; trình duyệt không tự gửi lại.
- **Phiên bản dữ liệu:** `phien_ban` cho dữ liệu (mtime_ns + cỡ, hoặc phiên bản Drive); `ma_ban` cho bản phát hành của ứng dụng.

## Các đợt và phiên

### Đợt 0: chuẩn bị (phiên này, ngay sau khi duyệt)
1. Tạo nhánh `giao-dien-moi` từ `origin/main` mới nhất (ghim SHA). Commit `docs/chuyen-giao-dien/` (đặc tả + tổng hợp + ghi chú công nghệ + `quy-uoc.md` + bảng câu hỏi Q đã chốt), rồi push.
2. **Phiên A, sửa lỗi lõi → PR vào `main`** (song song với đợt 1, không chung file với nền móng). Gồm:
   - `so_nen`: chốt địa bàn / phiên / bảng lúc hẹn chứ không lúc chạy; thêm timeout.
   - `runner.start`: lỗi Popen không lệch trạng thái.
   - `build_argv`: thêm `--dot` cho Bước 5 kho + một thôn.
   - Rào "đang chạy" bắt cả Bước 4 `--don-vi`.
   - `may_chu_tiep_nhan --dia-ban` truyền đúng root.
   - Ghi khóa + nguyên tử + không đọc JSON hỏng thành rỗng cho `dia_ban.json`, `thon.json`, `bo_ban_do.json`, mốc Tiến độ.
   - Hết giờ 8510 thì báo bận, không ghi chồng.
   - Đổi tên: lỗi sau `os.rename` không còn báo "Chưa đổi tên file nào".
   - `BadZipFile` không làm vỡ Tiến độ / Báo cáo ngày.

   Mỗi lỗi kèm một test. Các lỗi chỉ nằm trong code giao diện Streamlit thì không sửa ở đây; giao diện mới làm đúng luôn.

### Đợt 1: nền móng (phiên B, tuần tự, là đường găng)
Nhánh `nen-mong` từ `giao-dien-moi`, PR vào `giao-dien-moi`. Thứ tự:
1. **Thử khói build** ngay trong đường dẫn có dấu: `npm ci`, `vite build`, `vue-tsc`, `vitest run`. Lỗi thì đổi sang worktree đường dẫn ASCII cùng ổ C:.
2. **Máy chủ:**
   - Vỏ ASGI + `ranh_gioi` (Host mọi yêu cầu; Origin + `X-GTDD` cho yêu cầu ghi; giới hạn thân; no-store; tắt /docs; không CORS).
   - `ErrorMapper`, bắt cả `SystemExit`; có test tuyến ném `SystemExit` mà máy chủ không sập.
   - `StartupChecks`: một worker; cấm `GTDD_DIA_BAN` / `GTDD_TDP` trong env; phát hiện Streamlit đang chạy trên cùng `data/`.
   - `/api/he-thong/*`.
3. **Dịch vụ dùng chung:**
   - `ContextService`: ba cổng; so ngữ cảnh theo giá trị; khóa đọc-ghi quanh đổi địa bàn.
   - `BusyGuard`; `IdentifierValidator`.
   - `JobService` + `/api/viec/*`: bọc `JobRunner` (ui/core/runner.py) đúng một bản; log có số thứ tự dòng; móc dừng theo loại.
   - `KhoFacade`: trạng thái + lỗi theo từng yêu cầu, hỏi định kỳ không chạm Drive.
   - `ConfigStore`.
4. **Hạ tầng test:** fixture TestClient trên cây tạm (`tao_ung_dung(root=…)`, tắt nạp lại, tiến trình con nhận `GTDD_DATA_ROOT`); bộ quét nhãn Vue thay `test_tai_lieu_khop_ma`.
5. **SPA:**
   - `ApiClient`: header ngữ cảnh, xử lý 409/423, chống bấm đúp.
   - `AppShell`: thanh bên luôn thu gọn, dải 60 px, nhóm trang do máy chủ trả.
   - `ContextChangedBanner`, `BlockedPageNotice`, Toast / Alert, token kiểu dáng ChatGPT (đen / trắng / xám, viên thuốc).
   - `JobPanel` + `LogView` + `ConfirmPopover`.
6. **Trang mẫu: Báo cáo ngày** (cỡ S, đủ mẫu hình: cổng trang, đọc file, chạy việc có log / dừng / xác nhận, tải file), cả chế độ máy lẫn kho, kèm test API. Các phiên sau chép theo trang này.
7. **Gói Nuitka thử** từ khung này (đúng một trang) để dò rủi ro đóng gói sớm.
8. `docs/chuyen-giao-dien/quy-uoc.md` hoàn chỉnh: cách thêm trang, mẫu test, danh sách kiểm "chốt máy chủ" khi soát PR.

### Đợt 2: các trang (5 phiên song song sau khi nền móng gộp)
Mỗi phiên một worktree từ `giao-dien-moi`, PR vào `giao-dien-moi`; chế độ máy và kho cùng lúc. Mỗi phiên tự làm thành phần dùng chung mà nhóm mình cần nhất, đặt ở `src/components/chung/` để nhóm khác dùng lại.

| Phiên | Trang | Thành phần nhóm này dựng | Đặc tả |
|---|---|---|---|
| C1 | Vỏ: thanh bên, 4 hộp thoại, khối kho + đăng nhập Gmail; Quản trị kho | DiaBanPicker, ThonPicker, bảng thôn | 01, 07 (Quản trị) |
| C2 | Chạy bước Excel + OCR | Uploader + UploadService (cả thư mục, 1 GB), ThanhBuoc, Metric | 03 |
| C3 | Sổ theo dõi → Rà soát OCR (XL) | EditableGrid, Paginator, ImageViewer + ImageService, SplitPane, ghi sổ nền | 05 |
| C4 | Bản đồ: A xem → B quy chủ → C quản lý bộ / đọc .dgn | MapView (Leaflet), thẻ thửa | 06 |
| C5 | Tiến độ, Hỏi đáp; sau đó Nhập đơn → Tiếp nhận → Đổi tên | Chart (UChart), SafeMarkdown, PrintFrame, LocalTaskService (việc nền trong tiến trình có Dừng) | 07, 04 |

Mỗi PR trang bắt buộc có:
- Test API cho 409 / 423 / 422 ở mọi endpoint ghi.
- Đánh dấu đủ danh sách kiểm của trang trong đặc tả (mục D "Bổ sung sau soát").
- Port thay đổi mà `main` đã thêm vào trang Streamlit tương ứng sau commit 87b3579: `git diff 87b3579 origin/main -- <file trang>`.
- Cập nhật tài liệu theo CLAUDE.md: `docs/giao-dien.md`, `docs/HUONG_DAN_SU_DUNG.md`, `ui/core/huong_dan.py`.

### Đợt 3: chuyển hẳn (phiên D, sau khi đủ trang)
- Giữ "sửa .py → F5": vỏ ASGI dựng lại app, việc đang chạy và ghi nền không mất.
- `chay_giao_dien.bat` / khay / khởi động cùng Windows chạy uvicorn ở cổng 8501. Máy chủ 8510 vẫn chạy kèm.
- `dong_goi.py` cho ba bản: đầy đủ, chỉ Rà soát, chỉ Đổi tên (router quản trị không có trong gói).
- Gỡ Streamlit, `ui/app.py`, `ui/views`, `ui/trang`, test AppTest cũ (thay đã có).
- README (số test), `docs/`, CLAUDE.md (dòng "giao diện đang chạy").
- Đo hiệu năng so với bản Streamlit: Sổ 29 nghìn dòng, Bản đồ, đổi dòng Rà soát.
- Kết thúc: PR `giao-dien-moi` → `main`, **chờ bạn duyệt và gộp**.

## Gộp và build (phiên điều phối)
- Phiên điều phối (phiên này) soát từng PR theo danh sách kiểm "chốt máy chủ". Test Python + `vitest run` + `vue-tsc` xanh thì gộp vào `giao-dien-moi`.
- Mỗi lần gộp, chỉ phiên điều phối build `ui/web/dist` và commit (`.gitattributes` đánh dấu binary, một người ghi nên không xung đột). Nhánh trang không commit `dist`.
- Định kỳ gộp `main` vào `giao-dien-moi` để nhận PR lỗi lõi và thay đổi mới của các trang Streamlit. Báo phiên trang nào bị ảnh hưởng.
- Tránh thêm tính năng mới vào trang Streamlit trong thời gian chuyển; nếu buộc phải thêm thì ghi vào `docs/chuyen-giao-dien/thay-doi-trong-khi-chuyen.md` để phiên trang port.

## Các quyết định còn lại: lấy mặc định, bạn sửa khi duyệt nếu muốn
- **Q1:** địa bàn / thôn vẫn chung mọi tab; lệnh ghi lệch thì 409 kèm câu "đổi ở tab khác".
- **Q3:** giữ "sửa .py → F5", làm ở đợt 3; trong lúc chuyển thì chấp nhận khởi động lại máy chủ thử.
- **Q5:** hàng đợi OCR của trang Tiếp nhận chuyển về máy chủ (không mất khi đóng tab), có nút hủy.
- **Q6:** Tiếp nhận tự làm mới danh sách mà không xóa ô đang gõ; xếp hàng OCR mọi thôn đã chuyển trong ngày.
- **Q7:** Đổi tên GCN: đọc mã thành việc nền có Dừng, giữ phần đã đọc. Bản gói chỉ Đổi tên giữ Streamlit tới đợt 3.
- **Q8:** "Chuyển sang" địa bàn đã có thì vẫn ghi đè tên / mã xã, nhưng báo rõ.
- **Q9:** Nhập đơn: đổi mẫu thì giữ ô đã gõ; đổi địa bàn thì đặt lại Kính gửi / Địa danh / thôn / loại đất và báo.
- **Q11:** "Xóa hẳn" bộ bản đồ tính lại lúc bấm và cảnh báo nếu lệch số tờ đã thấy; Bỏ bộ giữ không xác nhận.
- **Q12:** các bảng đang là `st.dataframe` giữ sắp xếp + tải CSV.
- **Q13:** ảnh hồ sơ lỗi chỉ khung ảnh báo lỗi, form vẫn dùng được.
- **Q14:** giữ bản macOS chỉ Rà soát.
- **Q15:** giữ nguyên ba điểm nhỏ (tiền tố mã phiên, tích Ép chạy lại OCR đơn, Báo cáo ngày hiện việc địa bàn khác).

## Kiểm chứng
- **Mỗi PR:** `python -X utf8 -m pytest tests/ -q`; trong `ui/web`: `npm ci`, `npx vue-tsc`, `npx vitest run`, `npm run build`; `graphify update .`.
- **Chạy thật mỗi trang:** `uvicorn` ở cổng 8502 với `GTDD_DATA_ROOT` trỏ bản sao dữ liệu tạm (không dùng `data/` thật). Mở bằng trình duyệt trong ứng dụng, đi đủ danh sách kiểm, chụp ảnh. Thử hai tab đổi địa bàn chéo nhau: lệnh ghi ở tab cũ phải trả 409.
- **Không mạng:** rút mạng, Network không gọi ra ngoài trừ nền bản đồ.
- **Trước khi chuyển hẳn:** chạy song song bản Streamlit và bản mới trên hai bản sao dữ liệu giống nhau, làm cùng thao tác, so file kết quả (sổ, bảng rà soát, nhật ký quy chủ). Đo thời gian mở Sổ / Bản đồ / Rà soát. Dựng thử ba gói Nuitka trên máy sạch.
