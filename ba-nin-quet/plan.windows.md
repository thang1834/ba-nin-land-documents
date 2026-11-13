# SMARTDOC SCANNER — KẾ HOẠCH MVP DÙNG ĐƯỢC NGAY

> **Trạng thái:** Đã triển khai bản 1.0.0-rc.1 và đóng gói EXE. Kết quả thực thi/giới hạn xem [docs/test-results.md](docs/test-results.md) và [docs/PROGRESS.md](docs/PROGRESS.md). Checklist bên dưới là tiêu chuẩn nghiệm thu; không đồng nghĩa tất cả đã PASS.
>
> **Mục tiêu:** MVP 1.0 chạy local trên Windows, camera rời hướng từ trên xuống mặt bàn.
>
> **Cập nhật:** 06/11/2026.
>
> **Điều chỉnh khi triển khai được người dùng xác nhận:** Chưa có camera rời; kiểm thử bằng ảnh mẫu trước. Bổ sung chế độ Thử bằng ảnh. Tiếp tục hoàn thiện phần mềm và gói RC, ghi NOT RUN cho các ca camera thật/máy sạch; chưa tag bản chính thức v1.0.0 khi thiếu bằng chứng nghiệm thu cuối.
>
> **Quy tắc:** Phase 0–10 đều bắt buộc. Hoàn thành từng phase, chạy kiểm thử và đạt DoD rồi mới chuyển tiếp. Chỉ sau Phase 10 mới được gọi là bản MVP bàn giao dùng ngay. Roadmap ở cuối tài liệu không thuộc các phase MVP.

---

## 0. Sản phẩm và điều kiện bàn giao

### 0.1. Nhu cầu đã chốt

Người dùng gắn camera rời trên giá đỡ, hướng ống kính từ trên xuống mặt bàn. Khi đặt một giấy tờ trong vùng chụp, ứng dụng vẽ khung bốn góc quanh tài liệu. Người dùng bấm **Chụp**, ảnh được lưu vào khay tạm, rồi tiếp tục với trang tiếp theo. Khi hoàn tất, người dùng xem lại, đặt tên hồ sơ chung và xuất **một PDF nhiều trang**.

- **Camera hỗ trợ:** camera USB rời; camera điện thoại thông qua phần mềm webcam ảo đã được kiểm thử.
- **Không dùng camera tích hợp laptop:** không có luồng scan bằng webcam laptop, không đưa vào tiêu chí nghiệm thu và không tự chuyển sang camera này khi camera rời bị ngắt.
- **Bắt buộc có mục Chọn camera:** tên thiết bị, trạng thái, độ phân giải thực nhận, nút làm mới và kết nối/ngắt kết nối.
- **Cách đặt máy:** giá đỡ chắc chắn, camera hướng xuống bàn, tài liệu nằm phẳng, đủ bốn cạnh, ánh sáng đều; vị trí A4 và thẻ nhỏ có thể cần điều chỉnh chiều cao.
- **Điện thoại trong MVP:** chọn webcam ảo trong giao diện laptop; preview, khung bao và nút chụp đều ở laptop. Cần cài ứng dụng/driver webcam ảo bên ngoài một lần theo hướng dẫn.
- “Bảng tạm” là khay các trang trong ứng dụng, không phải Windows Clipboard.
- Tên chung dùng làm tên hồ sơ và tên PDF, ví dụ `Hồ sơ Nguyễn Văn A.pdf`. File nội bộ dùng UUID; xuất riêng ảnh JPEG/PNG theo tên chung nằm ngoài MVP.

### 0.2. Luồng sử dụng bản bàn giao

1. Giải nén gói phát hành và mở `SmartDocScanner.exe`; ứng dụng mở giao diện local trên Edge/Chrome, không cần terminal.
2. Chọn **Camera USB** hoặc **Điện thoại qua webcam ảo**, chọn thiết bị cụ thể rồi nhấn **Kết nối**.
3. Cấp quyền camera nếu cần; kiểm tra khung nhìn xuống mặt bàn và độ rõ bằng màn hình hướng dẫn đặt camera.
4. Đặt một tài liệu vào vùng chụp → xuất hiện khung bốn góc; vẫn cho chụp thủ công nếu nhận diện chưa tốt.
5. Bấm **Chụp** hoặc Space → khóa đúng frame hiện tại → lưu và xử lý → báo **Đã lưu Trang N**.
6. Thay tài liệu, tiếp tục chụp. Không phải đặt tên sau từng trang.
7. Xem trước, sửa góc, xoay, xóa, đổi thứ tự hoặc chụp lại một trang khi cần.
8. Nhấn **Hoàn tất** → xem lại khay → nhập tên hồ sơ → chọn bố cục → **Xuất PDF**.
9. Lưu PDF qua trình duyệt và mở kiểm tra. Có lựa chọn giữ phiên, bắt đầu phiên mới hoặc xóa ảnh tạm.
10. Dùng **Thoát ứng dụng** để dừng backend và camera. Chỉ đóng tab sẽ dừng camera; backend vẫn cho phép mở lại phiên.

### 0.3. Phạm vi MVP bắt buộc

- [ ] Giao diện tiếng Việt dùng được trên laptop từ 1366×768.
- [ ] Chọn camera rời rõ ràng; nhớ thiết bị đã chọn nhưng chỉ kết nối sau thao tác người dùng.
- [ ] Camera USB và ít nhất một tổ hợp điện thoại + ứng dụng webcam ảo hoạt động thật, có ghi model/phiên bản/cách kết nối.
- [ ] Camera đặt từ trên xuống bàn; có hướng dẫn vị trí, lấy nét, ánh sáng và lựa chọn độ phân giải.
- [ ] Live preview không mirror, overlay đa giác bốn góc, hiển thị trạng thái kết nối.
- [ ] Chụp thủ công; auto crop và chỉnh phối cảnh; chỉnh bốn góc thủ công; giữ nguyên ảnh gốc.
- [ ] Khay nhiều trang: preview, số trang, trạng thái lưu, xoay, sửa crop, xóa, sắp xếp và chụp lại.
- [ ] Chống trang trùng khi gửi lại yêu cầu; không mất cập nhật khi hai tab thao tác.
- [ ] Khôi phục những trang đã được backend xác nhận lưu sau refresh hoặc khởi động lại ứng dụng.
- [ ] Đặt tên một lần, xuất một PDF đúng thứ tự, tên tiếng Việt, bố cục giữ tỷ lệ hoặc A4 có lề.
- [ ] Không cần Internet khi scan/xuất PDF; frontend không phụ thuộc CDN, font hoặc dịch vụ cloud.
- [ ] Gói Windows tự chứa runtime; máy người dùng không cần cài Python/Node.js/npm.
- [ ] Có hướng dẫn bắt đầu nhanh, xử lý sự cố, chính sách dữ liệu tạm và cách thoát.
- [ ] Kiểm thử gói phát hành trên máy sạch và camera thật trước khi bàn giao.

### 0.4. Ngoài MVP

Camera laptop; điện thoại qua QR/trình duyệt trực tiếp; livestream WebRTC tự xây; OCR; tự chụp khi đứng yên; ghép hai mặt thẻ; nhận diện nhiều tài liệu cùng khung; cloud; xác minh pháp lý; làm phẳng trang sách cong; lưu lịch sử hồ sơ lâu dài.

Filter grayscale/b&w là tùy chọn sau MVP; MVP giữ màu và có xoay/chỉnh crop. Cảnh báo mờ/lóa cơ bản thuộc MVP nhưng không cam kết phát hiện mọi lỗi.

### 0.5. Điều kiện gọi là “dùng được ngay”

- [ ] Người dùng có máy Windows thuộc ma trận được kiểm thử, Edge/Chrome, camera rời và giá đỡ; điện thoại đã cài driver/app theo hướng dẫn.
- [ ] Giải nén → mở EXE → chọn camera rời → scan → xuất PDF, không sửa source hoặc chạy lệnh.
- [ ] Cả camera USB và tổ hợp điện thoại được công bố đều đạt hành trình 10 trang liên tục.
- [ ] Ít nhất 18/20 ảnh trong bộ dữ liệu có bốn cạnh rõ được crop không mất nội dung.
- [ ] Mọi ảnh đều cho chỉnh góc hoặc giữ ảnh gốc. Chữ bị che/mất do lóa hoặc ngoài khung phải chụp lại; không hứa phục hồi bằng crop.
- [ ] Tài liệu mẫu A4 có chữ 10–12 pt và thẻ giả đọc được nội dung ở PDF khi zoom hợp lý; không cắt chữ, méo tỷ lệ hoặc xoay sai.
- [ ] Đã lưu 10 trang → refresh/restart → còn đúng 10 trang, đúng thứ tự.
- [ ] Retry, chụp lại thất bại và export lỗi không làm mất trang đã lưu.
- [ ] Gói phát hành, checksum, hướng dẫn, báo cáo test và danh sách giới hạn đã có đủ.
- [ ] Không có test bắt buộc FAIL/NOT RUN/BLOCKED; không đánh dấu PASS thay cho test phần cứng chưa thực hiện.

---

## 1. Kiến trúc và hợp đồng triển khai

### 1.1. Stack và chế độ chạy

| Phần | Lựa chọn | Vai trò |
| --- | --- | --- |
| Frontend | React + TypeScript + Vite | Giao diện, camera, khay trang, dialog PDF |
| UI | Tailwind CSS + Lucide React | Giao diện tiếng Việt; asset được đóng gói local |
| Camera | Browser MediaDevices + Canvas 2D | Chọn thiết bị, preview, capture, overlay |
| Backend | Python + FastAPI + Uvicorn | Phiên, ảnh, PDF, file local |
| Xử lý ảnh | OpenCV headless + NumPy + Pillow | Detect, crop, phối cảnh, xoay, thumbnail |
| PDF | img2pdf | Ghép ảnh, bố cục giữ tỷ lệ/A4; ưu tiên không nén lại JPEG |
| Lưu trữ | Filesystem + JSON manifest | Một người dùng local, không cần SQLite |
| Đóng gói | PyInstaller onedir + launcher Windows | EXE và runtime trong một thư mục phát hành |
| Kiểm thử | pytest/httpx, Vitest/RTL, Playwright | Backend, UI, E2E; kiểm thử camera thật riêng |

- **Dev:** Vite tại `http://localhost:5173`, proxy `/api` tới backend `127.0.0.1:8000`.
- **Release:** backend phục vụ frontend đã build và API cùng origin `http://127.0.0.1:8765`; không chạy Vite dev server.
- Release dùng **một backend process, một Uvicorn worker**, không reload; launcher ngăn hai tiến trình cùng dùng data root. Đây là điều kiện của mô hình khóa trong MVP.
- Chốt phiên bản Node LTS, Python và dependencies ở Phase 0 theo yêu cầu thực tế của công cụ. Lưu lockfile và phiên bản build, không để release phụ thuộc `latest`.
- PyInstaller được build trên Windows đúng kiến trúc đích; kiểm tra bundle trên máy sạch. Runtime Python được kèm gói; người dùng không phải cài riêng. [Tài liệu PyInstaller](https://pyinstaller.org/en/stable/operating-mode.html).
- Backend phục vụ asset tĩnh từ bundle. [Tài liệu FastAPI StaticFiles](https://fastapi.tiangolo.com/tutorial/static-files/).
- Mục tiêu phát hành: Windows 10/11 x64; chỉ công bố phiên bản Windows/Edge/Chrome đã test. Chưa hỗ trợ Windows ARM trong MVP.

### 1.2. Sơ đồ luồng

```text
Camera USB / Điện thoại qua webcam ảo, đặt trên giá hướng xuống bàn
    → Chọn camera cụ thể → getUserMedia(deviceId exact)
    → Live preview + frame nhỏ → /api/detect → overlay
    → Bấm Chụp → giữ blob frame đầy đủ + capture_id
    → Upload → validate → detect lại → crop/giữ gốc
    → Commit ảnh + manifest + idempotency → trả "Đã lưu Trang N"
    → Khay tạm → sửa/xoay/chụp lại/sắp xếp
    → Hoàn tất → tên chung + bố cục
    → Khóa thay đổi phiên trong lúc export → PDF snapshot → tải xuống
```

Ảnh gốc nghĩa là frame ở độ phân giải video thực nhận tại thời điểm chụp, không phải ảnh có toàn bộ số megapixel của cảm biến. Preview detection và ảnh capture là hai luồng kích thước khác nhau; không xuất PDF từ thumbnail.

### 1.3. Cấu trúc dự kiến

```text
smartdoc-scanner/
├─ plan.md
├─ README.md
├─ .gitignore
├─ frontend/
│  ├─ src/{app,components,hooks,services,types,utils}/
│  ├─ tests/
│  └─ e2e/
├─ backend/
│  ├─ requirements.txt
│  ├─ requirements-dev.txt
│  ├─ app/{api,models,services,utils}/
│  └─ tests/fixtures/              # chỉ giấy tờ giả/ẩn danh
├─ launcher/
│  ├─ main.py
│  └─ SmartDocScanner.spec
├─ scripts/{start-dev,build-release,verify-release}.ps1
├─ docs/
│  ├─ quick-start.vi.md
│  ├─ camera-setup.vi.md
│  ├─ troubleshooting.vi.md
│  ├─ test-results.md
│  ├─ device-matrix.md
│  └─ release-checklist.md
├─ data/                          # dev, không commit
└─ release/                       # artifact, không commit
```

- Data release: `%LOCALAPPDATA%\SmartDocScanner\data\sessions\<uuid>\`; gồm `manifest.json`, `originals/`, `pages/`, `thumbs/`, `exports/`, `staging/`.
- Log và cấu hình nằm trong thư mục người dùng tương ứng; không ghi dữ liệu vào thư mục EXE.
- Không mount data root thành public static directory. Mọi truy cập ảnh/PDF đi qua API kiểm tra session/page.
- Không đưa ảnh hồ sơ thật hiện có trong workspace vào Git, fixture, release, log hoặc ảnh demo.

### 1.4. Mô hình session và trang

- Session: `schema_version, session_id, revision, name, status, created_at, updated_at, last_activity_at, pages, operations, exports`.
- `status = active | closed`. Xuất PDF không tự đóng hoặc xóa session. Export có trạng thái riêng `building | ready | failed`.
- Page: `page_id, page_version, sort_order, original_file, processed_file, thumbnail_file, width, height, corners, rotation, crop_mode, quality_warnings`.
- `crop_mode = auto | manual | original`; thêm `needs_review` khi chưa xác nhận crop/giữ gốc.
- Góc lưu normalized theo ảnh gốc chưa xoay, thứ tự TL/TR/BR/BL. Pipeline cố định: đọc original → crop/warp nếu có → xoay → thumbnail.
- Mọi thay đổi render lại từ original, không liên tục nén/chỉnh ảnh processed.
- Chụp lại giữ nguyên `page_id` và vị trí, tăng `page_version`; thay original/processed/thumbnail cùng một lần commit. Góc cũ không áp vào ảnh mới.
- Tên hồ sơ chỉ là metadata/tên tải xuống; đường dẫn nội bộ dùng UUID do server tạo.
- Bộ nhớ trình duyệt giữ blob pending cho retry; localStorage chỉ giữ tham chiếu phiên/cấu hình thiết bị, không giữ ảnh.

### 1.5. Tính nhất quán, retry và khôi phục

1. **Khóa và phiên bản:** mọi commit ghi/xóa/reorder dùng khóa theo session trong backend; request thay đổi mang `expected_revision`. Dữ liệu stale trả 409 và UI tải lại, không âm thầm ghi đè.
2. **File và manifest:** ghi ảnh vào staging, hoàn tất file phiên bản mới, flush trước khi atomic replace manifest. Chỉ trả thành công sau commit. Không ghi đè file ảnh cũ trước commit; crash trước commit để lại file mồ côi có thể dọn.
3. **Idempotency:** upload/chụp lại/xuất có `operation_id` duy nhất. Backend lưu fingerprint nội dung/tham số và kết quả trong cùng commit metadata; gửi lại cùng key/nội dung trả kết quả cũ. Key trùng nhưng nội dung khác trả 409.
4. **Thứ tự kiểm tra:** tra operation đã hoàn tất trước khi từ chối revision cũ, để retry sau mất phản hồi vẫn lấy được kết quả đã lưu. Với commit mới, kiểm tra revision và trạng thái busy dưới khóa.
5. **Chụp:** frontend tạo `capture_id` cho một frame, giữ nguyên blob và ID khi retry. Không lấy frame live mới thay ảnh pending. Chỉ tăng số trang “đã lưu” sau xác nhận backend.
6. **Export:** dưới khóa, chốt revision và danh sách file theo thứ tự, đánh dấu busy rồi tạo PDF ra file tạm. Trong lúc building, API sửa/chụp/xóa/cleanup phiên trả 409 `session_busy` hoặc bỏ qua cleanup. Chỉ công bố file sau khi hoàn tất; luôn bỏ busy khi thành công/thất bại.
7. **Restart:** tải manifest committed; xử lý export building thành failed/retryable; dọn staging/file không còn được tham chiếu sau kiểm tra. Không tự xóa phiên vì parse lỗi; cô lập và báo lỗi phục hồi.
8. **Giới hạn cam kết:** trang đã xác nhận lưu phải phục hồi sau refresh/restart thông thường. Frame chưa được server xác nhận có thể mất khi đóng tab; UI cảnh báo đang lưu/chưa lưu. Không cam kết chống hỏng ổ đĩa/mất điện ở mọi thiết bị.

### 1.6. API tối thiểu

Các API dữ liệu đều chịu kiểm soát local Origin/Host và token của ứng dụng; UUID không thay thế quyền truy cập.

| Method | Endpoint | Hợp đồng |
| --- | --- | --- |
| GET | `/api/health` | Version/ready, không trả thông tin hồ sơ |
| POST | `/api/app/quit` | Token + Origin hợp lệ; ngừng job mới, thoát có kiểm soát |
| GET | `/api/sessions` | Danh sách phiên còn lưu, số trang, cập nhật cuối; khôi phục khi mất localStorage |
| POST | `/api/sessions` | Tạo session, trả id và revision |
| GET | `/api/sessions/{id}` | Manifest công khai cho UI, không lộ đường dẫn tuyệt đối |
| POST | `/api/sessions/{id}/heartbeat` | Gia hạn hoạt động; không tăng content revision |
| POST | `/api/detect` | Frame nhỏ + frame_id/camera_generation; không lưu ảnh |
| POST | `/api/sessions/{id}/pages` | Multipart ảnh + capture_id + expected_revision; trả trang và revision |
| GET | `/api/sessions/{id}/pages/{page_id}/original` | Ảnh gốc để sửa crop sau refresh |
| GET | `/api/sessions/{id}/pages/{page_id}/preview?variant=thumbnail\|processed` | Biến thể hợp lệ, version/cache rõ ràng |
| PUT | `/api/sessions/{id}/pages/{page_id}/capture` | Chụp lại: ảnh + capture_id + expected_revision; giữ page_id/thứ tự |
| PATCH | `/api/sessions/{id}/pages/{page_id}` | Góc/rotation/crop_mode + expected_revision; render từ original |
| PATCH | `/api/sessions/{id}/order` | Toàn bộ page_ids đúng tập, không trùng, expected_revision |
| DELETE | `/api/sessions/{id}/pages/{page_id}` | expected_revision; cập nhật manifest trước dọn file |
| POST | `/api/sessions/{id}/export` | operation_id, expected_revision, name, layout; trả export_id |
| GET | `/api/sessions/{id}/exports/{export_id}` | Trạng thái building/ready/failed và URL tải nếu ready |
| GET | `/api/sessions/{id}/exports/{export_id}/download` | Stream PDF attachment; chỉ file ready |
| PATCH | `/api/sessions/{id}` | Tên/status + expected_revision; closed muốn sửa phải mở lại rõ ràng |
| DELETE | `/api/sessions/{id}` | expected_revision; xóa session và file nội bộ, không xóa Downloads |

- Lỗi chuẩn: `{code, message, retryable, current_revision?}`; UI dịch ra tiếng Việt.
- Mã cần chốt: `invalid_image, image_too_large, session_not_found, revision_conflict, duplicate_key_mismatch, session_busy, storage_full, page_limit, export_failed`.
- Ngưỡng ban đầu: 15 MiB/ảnh capture, 24 megapixel giải mã, 100 trang/phiên; detect có giới hạn riêng nhỏ hơn. Kiểm tra trước các xử lý tốn RAM.
- PATCH góc phải kiểm tra bốn điểm hữu hạn, trong biên, không trùng, tạo tứ giác lồi không tự cắt và đủ diện tích.
- Export job API giữ chung trong một backend process; restart không tự coi job cũ là đã thành công.

Ví dụ detect:

```json
{
  "frame_id": 42,
  "camera_generation": 3,
  "found": true,
  "corners": [[0.14, 0.08], [0.84, 0.09], [0.86, 0.92], [0.12, 0.91]],
  "confidence": 0.87,
  "warnings": []
}
```

Không có tài liệu: `found=false, corners=null`. Confidence là điểm heuristic, không phải xác suất chính xác. Bỏ kết quả trả muộn của camera/frame cũ.

### 1.7. Camera rời, độ phân giải và tọa độ

- Không tự mở camera đầu tiên, không tự dùng `facingMode` để chọn thiết bị. Người dùng chọn camera rời rồi gọi `getUserMedia` với `deviceId: {exact: selectedId}`.
- Danh sách do trình duyệt cung cấp có thể gồm camera tích hợp; không suy đoán loại thiết bị chỉ bằng tên. Cho đánh dấu/ẩn camera không dùng; không trình bày webcam laptop như lựa chọn scan được hỗ trợ.
- Trước cấp quyền, tên/danh sách thiết bị có thể bị giới hạn. Hiện nhãn tạm và hướng dẫn chọn/cấp quyền camera rời trong trình duyệt, làm mới sau cấp quyền; không ngầm mở `video:true` để dùng webcam mặc định.
- Nếu camera đã nhớ không còn tồn tại, hiển thị “Chọn lại camera rời”; không fallback sang thiết bị khác.
- Ban đầu yêu cầu profile mong muốn 1920×1080, cho chọn chất lượng cao hơn như 3840×2160 nếu thiết bị/driver hỗ trợ. Giá trị là mong muốn, không bảo đảm; đọc `getSettings()` để hiển thị độ phân giải thật.
- Dùng `getCapabilities()` khi có hỗ trợ để đưa lựa chọn phù hợp, thử fallback profile trên **cùng thiết bị**. Không suy ra mọi tổ hợp width/height/frameRate đều dùng được.
- JPEG capture quality 0.92–0.95; độ phân giải phải được nghiệm thu bằng chữ trong PDF, không chỉ số pixel. Không quảng cáo “300 DPI” khi không có đủ chi tiết ảnh.
- Camera không mirror; xử lý videoWidth/videoHeight, object-fit contain, letterbox, devicePixelRatio và hướng xoay. Góc normalized phải quy đổi đúng cho từng ảnh.
- Frame detect cạnh dài tối đa 960 px, 2–4 lần/giây, một request in-flight; dừng khi tab ẩn/camera tắt và bỏ phản hồi cũ sau đổi camera.
- Rút camera/điện thoại, track ended hoặc stream đứng: báo tình trạng, khóa chụp khi không có frame hợp lệ, giữ nguyên các trang đã lưu.
- Cấu hình và hành vi giới hạn của API theo [getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia), [getSettings](https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/getSettings) và [getCapabilities](https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/getCapabilities).

### 1.8. Dữ liệu tạm và bảo mật local

- Backend chỉ bind 127.0.0.1; Host allowlist chặt, kiểm tra Origin/Sec-Fetch-Site theo loại request, CORS dev chính xác, không mở LAN trong MVP.
- Token ngẫu nhiên cho mỗi lần chạy; bootstrap/token chỉ cấp cho UI local hợp lệ. Bảo vệ cả đọc ảnh/PDF và thao tác ghi/xóa/thoát; không cho trang web khác lấy token qua CORS. Thiết kế cụ thể và ca cross-site phải chốt ở Phase 0, triển khai cùng API ở Phase 2.
- Không log ảnh, base64, tên hồ sơ hoặc thông tin giấy tờ; chỉ request ID, status, thời gian và mã lỗi.
- Mặc định dọn phiên sau 24 giờ **không hoạt động**; UI hiển thị thời hạn. Heartbeat khi phiên mở; khi tab bị suspend phải tải lại trạng thái trước thao tác, xử lý session đã hết hạn rõ ràng.
- Cleanup lấy cùng khóa phiên, kiểm tra heartbeat/TTL và bỏ qua upload/commit/export đang chạy; không dựa riêng vào status active.
- Xóa phiên bằng tombstone/đổi trạng thái nội bộ dưới khóa rồi dọn file; restart phải hoàn tất việc dọn. Lỗi quyền file không được báo đã xóa thành công.
- Xóa phiên không xóa PDF người dùng đã tải về; không cam kết secure erase ở mức phần cứng.
- Core app không gửi hồ sơ ra ngoài. Phần mềm webcam điện thoại bên thứ ba phải được kiểm thử đường kết nối local/offline riêng và ghi rõ điều kiện sử dụng.

---

## 2. PHASE 0 — Khởi tạo, chốt môi trường và hợp đồng

**Phụ thuộc:** Không.  
**Đầu ra:** Repo chạy dev, cấu hình test, API schema và hướng build Windows đã kiểm tra.

### Công việc

- [ ] Khởi tạo React/TypeScript/Vite và FastAPI; chốt Python/Node/dependencies tương thích, khóa phiên bản.
- [ ] Thiết lập lint/type-check, pytest/httpx, Vitest/RTL và Playwright; thêm scripts rõ ràng trong README.
- [ ] Tạo health endpoint, dev proxy, cấu hình origin/host và data root.
- [ ] Định nghĩa schema session/page/operation/export, mã lỗi, revision, đơn vị tọa độ và giới hạn ảnh.
- [ ] Chốt cách cấp token local, kiểm tra cross-site và điều kiện bootstrap; không chỉ dựa vào CORS.
- [ ] Tạo .gitignore cho venv, node_modules, data, release, log, báo cáo có ảnh và các ảnh hồ sơ thật trong workspace.
- [ ] Tạo docs/test-results.md và device-matrix.md; ghi phần cứng cần dùng ở Phase 1/9.
- [ ] Thử bundle tối thiểu launcher + Python + FastAPI + OpenCV bằng PyInstaller trên Windows để phát hiện sớm thiếu DLL; chưa cần app hoàn chỉnh.
- [ ] Tạo script start-dev; script build/verify release được hoàn thiện ở Phase 8.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P0-T01 | Khởi động dev | UI và /api/health hoạt động qua proxy |
| P0-T02 | Build/type-check/lint | Không lỗi |
| P0-T03 | Backend và frontend smoke test | Chạy được bằng lệnh đã ghi |
| P0-T04 | Kiểm tra Git | Không track ảnh riêng tư/data/runtime |
| P0-T05 | Bundle thử | EXE chạy health và import OpenCV thành công |
| P0-T06 | Kiểm tra hợp đồng | Có schema/API/lỗi và quy tắc token/revision/idempotency |

**DoD:** P0-T01..06 PASS; lưu phiên bản môi trường và commit. Chưa gọi đây là bản dùng được.

---

## 3. PHASE 1 — Chọn camera rời và bố trí chụp từ trên xuống

**Phụ thuộc:** Phase 0.  
**Đầu ra:** Chọn đúng camera USB hoặc webcam ảo điện thoại, preview rõ tài liệu trên mặt bàn.

### Công việc

- [ ] Tạo CameraSelector với loại nguồn, danh sách thiết bị, Làm mới, Kết nối, Ngắt kết nối, profile độ phân giải và thông số thực nhận.
- [ ] Ban đầu chưa kết nối; giữ camera đã chọn như tùy chọn, không tự mở nguồn video.
- [ ] Xử lý tên thiết bị chưa có trước khi cấp quyền; hướng dẫn quyền camera và làm mới danh sách; cho ẩn camera không dùng.
- [ ] Chỉ mở deviceId được chọn bằng exact; không có nhánh tự chọn camera laptop hoặc tự fallback sang camera khác.
- [ ] Chuyển thiết bị phải stop track cũ, hủy detect pending; hỗ trợ devicechange và nút làm mới thủ công.
- [ ] Xử lý NotAllowed/NotFound/NotReadable/Overconstrained, camera đang bị app khác chiếm và track ended.
- [ ] Yêu cầu/đọc lại độ phân giải; fallback chỉ trên cùng camera; cảnh báo chất lượng thấp.
- [ ] Thêm màn hình hướng dẫn cố định giá đỡ, chiều cao cho A4/thẻ, lấy nét, tránh bóng tay/lóa; khung hướng dẫn toàn bàn không thay cho khung detect.
- [ ] Chốt ít nhất một camera USB và một tổ hợp điện thoại + app/driver webcam ảo; ghi phiên bản, nền tảng, cách kết nối.
- [ ] Ưu tiên USB cho điện thoại để kiểm thử không Internet; Wi-Fi là lựa chọn thêm nếu app hỗ trợ và được kiểm thử. Không hứa tương thích mọi điện thoại.
- [ ] Xác nhận độ rõ bằng frame xem thử; chưa phụ thuộc session hoặc PDF ở phase này.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P1-T01 | Mở màn hình | Chưa bật camera, có mục Chọn camera rời |
| P1-T02 | Chọn USB rời | Đúng thiết bị, hình hướng xuống bàn, không mirror |
| P1-T03 | Chọn điện thoại webcam ảo | Preview ở laptop từ đúng camera điện thoại |
| P1-T04 | Camera laptop cùng tồn tại | Không tự kết nối/fallback sang laptop |
| P1-T05 | Rút/cắm lại camera rời | Báo mất nguồn, cho chọn/kết nối lại rõ ràng |
| P1-T06 | Đổi USB ↔ điện thoại | Track cũ dừng, không có hai nguồn cùng chạy |
| P1-T07 | Từ chối quyền/camera bị chiếm | Có hướng dẫn khắc phục, UI không crash |
| P1-T08 | Profile độ phân giải | Hiển thị giá trị thực; lỗi profile không đổi thiết bị |
| P1-T09 | A4 và thẻ trên bàn | Đủ bốn cạnh, chữ mẫu nhìn rõ ở frame thực |
| P1-T10 | Tắt camera/đóng tab | Giải phóng stream, không còn gọi camera |

**DoD:** P1-T01..10 PASS với thiết bị thật; chốt ma trận camera hỗ trợ. Thiếu phần cứng phải ghi NOT RUN, không thay bằng fake-camera test.

---

## 4. PHASE 2 — Session và lưu trữ an toàn trước khi chụp

**Phụ thuộc:** Phase 0–1.  
**Đầu ra:** Session service, API nền, commit file/manifest, revision, retry và recovery đã kiểm thử bằng fixture.

### Công việc

- [ ] Tạo/list/get/update/delete session; frontend tìm phiên cũ trước khi tạo phiên mới.
- [ ] Viết storage service staging → file phiên bản → commit manifest; ảnh test có thể dùng pipeline identity trước khi tích hợp detector.
- [ ] Tạo khóa theo session, expected_revision và xử lý 409; giới hạn một backend instance/data root.
- [ ] Lưu operation fingerprint và kết quả cùng manifest; kiểm tra idempotency trước revision của retry.
- [ ] Tạo API original/preview và contract upload/replace; trả revision/page_version.
- [ ] Validate file, giới hạn byte/pixel và kiểm tra path/ID; áp dụng token/Host/Origin cho các API dữ liệu.
- [ ] Viết startup recovery cho staging/manifest/export dở, tombstone xóa và heartbeat/TTL cleanup.
- [ ] Session corrupt được báo và giữ để phục hồi, không tự tạo rỗng ghi đè.
- [ ] Giao diện cơ bản cho tiếp tục phiên hoặc tạo mới; backend là nguồn dữ liệu chính.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P2-T01 | Tạo/list/get/restart | Metadata còn nguyên sau restart |
| P2-T02 | Hai commit cùng revision | Một commit thắng, một 409; không mất cập nhật |
| P2-T03 | Gửi lại cùng capture_id | Một trang, trả lại kết quả đã commit |
| P2-T04 | Cùng key nhưng đổi ảnh | 409, không thay dữ liệu đã lưu |
| P2-T05 | Mất phản hồi rồi restart/retry | Nhận lại trang cũ dù revision request đã cũ |
| P2-T06 | Crash giữa ghi file/manifest | Phiên cũ hợp lệ; chỉ dọn file chưa tham chiếu |
| P2-T07 | Đầy ổ/không có quyền ghi | Không báo lưu thành công; dữ liệu cũ nguyên vẹn |
| P2-T08 | Cleanup và heartbeat | Chỉ dọn đúng phiên hết hạn, không đụng phiên đang bận |
| P2-T09 | Path traversal/ID sai/cross-site | Từ chối; không lộ hoặc sửa file |
| P2-T10 | Xóa dở rồi restart | Hoàn tất tombstone đúng phạm vi |
| P2-T11 | Manifest lỗi | Báo lỗi phục hồi, không tự xóa/ghi đè |
| P2-T12 | Hai backend dùng cùng data root | Instance sau bị chặn an toàn |

**DoD:** P2-T01..12 PASS. Phase chụp tiếp theo dùng storage đã có; không phụ thuộc phase tương lai.

---

## 5. PHASE 3 — Nhận diện tài liệu và khung bao

**Phụ thuộc:** Phase 0–2.  
**Đầu ra:** Overlay bốn góc bám tài liệu trong bố trí camera hướng xuống bàn.

### Công việc

- [ ] Detector: decode → resize giữ tỷ lệ → grayscale/blur → Canny hoặc adaptive threshold → contours.
- [ ] Lọc tứ giác lồi theo diện tích/biên/tỷ lệ; chọn ứng viên theo điểm; không ép mọi giấy tờ thành A4.
- [ ] Không đủ tin cậy thì found=false; không tạo góc giả khi mép tài liệu ngoài khung.
- [ ] Trả góc normalized, heuristic score, cảnh báo tối/mờ/lóa/quá nhỏ/cắt mép khi phát hiện được.
- [ ] Gửi frame nhỏ 2–4 FPS, một request in-flight, backpressure; không chặn event loop bằng công việc xử lý ảnh dài.
- [ ] Smoothing khung; xanh khi ổn định qua ba lần hợp lệ, vàng khi chưa ổn định; vẫn cho chụp thủ công.
- [ ] Khi không có giấy hoặc đổi camera, xóa khung cũ; bỏ phản hồi có generation cũ.
- [ ] Map tọa độ qua contain/letterbox/resize/devicePixelRatio; không mirror.
- [ ] Chuẩn bị đủ 20 ảnh cạnh rõ độc lập; thêm bộ khó riêng, không trộn để che kết quả.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P3-T01 | A4 trên bàn tương phản | Khung ôm đủ bốn góc |
| P3-T02 | Thẻ nhỏ | Khung đúng thẻ nếu đủ pixel/độ rõ |
| P3-T03 | Giấy nghiêng nhẹ/camera lệch | Đa giác theo phối cảnh |
| P3-T04 | Không giấy/tay che/mép cắt | Không giữ khung cũ; fallback rõ ràng |
| P3-T05 | Resize/letterbox/hướng camera | Khung không lệch |
| P3-T06 | Đổi camera khi detect pending | Phản hồi cũ không vẽ lên nguồn mới |
| P3-T07 | Tab ẩn/camera dừng | Dừng gửi detect |
| P3-T08 | 20 ảnh cạnh rõ | Ít nhất 18/20 khung không cắt nội dung |

**DoD:** P3-T01..08 PASS; lưu bộ mẫu giả/ẩn danh và kết quả. Trường hợp khó có fallback, không cam kết nhận diện tuyệt đối.

---

## 6. PHASE 4 — Chụp, sửa crop, xoay và chụp lại

**Phụ thuộc:** Phase 0–3.  
**Đầu ra:** Từ một frame tạo trang đã lưu, chỉnh sửa được và thay ảnh an toàn.

### Công việc

- [ ] Nút Chụp/Space; không kích hoạt hotkey khi đang nhập tên, mở dialog hoặc key-repeat.
- [ ] Khóa frame ở videoWidth × videoHeight, tạo capture_id và giữ blob cho đến khi xác nhận.
- [ ] Khóa nút khi đang lưu; lỗi cho Retry cùng ảnh/cùng ID hoặc Bỏ ảnh pending có xác nhận.
- [ ] Backend detect lại trên ảnh capture; warpPerspective với góc hợp lệ; nếu dùng resize nội bộ phải quy đổi về original.
- [ ] Nếu detect sai/thất bại, lưu original và cho chỉnh góc/giữ gốc; không khóa khả năng sửa chỉ vì score cao.
- [ ] CropEditor tải original từ API, cả sau refresh; mặc định bốn góc an toàn, không cam kết tái tạo phần đã bị che.
- [ ] Có Xoay 90°, Sửa góc, Giữ ảnh gốc; quy tắc crop rồi xoay cố định, validate cả client và server.
- [ ] API PUT capture thay trang chỉ sau khi toàn bộ ảnh mới sẵn sàng; lỗi giữ trang cũ.
- [ ] Thêm thumbnail và cảnh báo chất lượng; hoàn tất chỉ sau commit, không coi upload xong là lưu xong.
- [ ] Nghiệm thu cơ bản với trang đơn; khay nhiều trang hoàn thiện ở Phase 5.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P4-T01 | Chụp A4 và thẻ | Đủ nội dung, đúng màu/hướng |
| P4-T02 | Detect thất bại/sai | Sửa bốn góc hoặc giữ gốc được |
| P4-T03 | Refresh rồi sửa crop | Có original, lấy lại được phần bị crop nhầm |
| P4-T04 | Xoay bốn lần 90° | Về hướng cũ, không nén ảnh qua nhiều thế hệ |
| P4-T05 | Điểm trùng/tự cắt/ngoài biên | Từ chối rõ ràng, giữ trang cũ |
| P4-T06 | Bấm nhanh/giữ Space | Không tạo trang ngoài ý muốn |
| P4-T07 | Backend lưu nhưng mất response | Retry cùng blob/ID chỉ có một trang |
| P4-T08 | Chụp lại thành công | Giữ page_id/thứ tự, đổi ảnh và tăng page_version |
| P4-T09 | Chụp lại lỗi/disk full | Trang cũ vẫn mở được đầy đủ |
| P4-T10 | Rút camera khi đang lưu | Frame đã khóa vẫn lưu được hoặc retry đúng frame |
| P4-T11 | Ảnh hỏng/vượt byte/pixel | 4xx, không file rác/manifest hỏng |
| P4-T12 | Đóng tab khi còn pending | Cảnh báo khi trình duyệt cho phép; chỉ cam kết trang đã xác nhận |

**DoD:** P4-T01..12 PASS. Nội dung bị che/mờ/lóa không cứu được thì hướng dẫn chụp lại, không đánh dấu crop là đã khôi phục chữ.

---

## 7. PHASE 5 — Khay nhiều trang và hoàn tất phiên

**Phụ thuộc:** Phase 0–4.  
**Đầu ra:** Chụp liên tiếp, xem lại và quản lý phiên mà không mất trang đã lưu.

### Công việc

- [ ] Khay thumbnail: số trang, pending/saved/needs_review/error, xem lớn và menu thao tác.
- [ ] Chụp liên tiếp vào cùng session; không yêu cầu tên cho từng trang.
- [ ] Đổi thứ tự bằng kéo thả và nút Lên/Xuống; backend kiểm tra đúng tập page_ids.
- [ ] Xóa trang/xóa phiên có xác nhận; giải phóng object URL khi không dùng.
- [ ] Sau revision conflict, tải lại manifest và yêu cầu thực hiện lại thao tác trên trạng thái mới.
- [ ] Refresh/reopen khôi phục phiên; nếu localStorage mất, lấy danh sách phiên backend để chọn tiếp tục.
- [ ] Hoàn tất chỉ khi có trang và không còn upload/chỉnh sửa pending; trang needs_review phải sửa hoặc xác nhận giữ gốc.
- [ ] Bắt đầu phiên mới không xóa phiên cũ; xóa là hành động riêng.
- [ ] Hiển thị số trang, thời hạn dữ liệu tạm và thông báo phiên đã hết hạn.
- [ ] Chuyển camera rời không đổi session.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P5-T01 | Chụp liên tục 10 trang | 10 trang đúng thứ tự |
| P5-T02 | Refresh và restart app | Khôi phục đủ trang đã lưu |
| P5-T03 | Xóa localStorage | Tìm lại được phiên qua backend |
| P5-T04 | Đưa trang 10 lên đầu | UI và backend cùng thứ tự |
| P5-T05 | Xóa trang 3 rồi chụp lại trang 5 | Còn 9 trang, đúng trang được thay |
| P5-T06 | Hai tab cùng sửa | Không mất cập nhật, xung đột được báo |
| P5-T07 | Hoàn tất khi pending/needs_review | Hướng dẫn xử lý trước khi xuất |
| P5-T08 | Phiên hết TTL | Thông báo hết hạn, không giả hiện dữ liệu còn lưu |
| P5-T09 | Đổi camera USB/điện thoại | Không mất hoặc tạo mới session |

**DoD:** P5-T01..09 PASS; người dùng có thể hoàn thành và kiểm tra một khay 10+ trang.

---

## 8. PHASE 6 — Đặt tên chung và xuất PDF

**Phụ thuộc:** Phase 0–5.  
**Đầu ra:** Một PDF nhiều trang từ revision đã chốt, giữ đúng thứ tự và nội dung.

### Công việc

- [ ] Dialog gồm tên hồ sơ chung, số trang, bố cục, trạng thái và nút xuất/tải.
- [ ] Tên tiếng Việt: trim, giới hạn độ dài, lọc ký tự cấm/tên Windows dành riêng, xử lý tên rỗng, thêm .pdf đúng một lần; không dùng tên làm đường dẫn nội bộ.
- [ ] Chế độ Giữ tỷ lệ gốc: mỗi ảnh một trang, quy tắc kích thước trang/DPI metadata được chốt, không tuyên bố kích thước vật lý chính xác của thẻ.
- [ ] Chế độ A4: lề mặc định 10 mm, giữ tỷ lệ, orientation theo trang; không kéo méo ảnh hoặc ép thẻ thành tỷ lệ A4.
- [ ] Dùng img2pdf với layout trang phù hợp; ưu tiên nhúng JPEG hiện có, không rasterize/nén lại chỉ để thêm lề. [Tài liệu img2pdf](https://pypi.org/project/img2pdf/).
- [ ] Chốt revision, thứ tự và file đầu vào; giữ session busy xuyên suốt export để edit/delete/cleanup không làm thay đổi PDF giữa chừng.
- [ ] Tạo job export, ghi PDF vào file tạm rồi công bố ready; UI polling trạng thái và có Retry khi lỗi.
- [ ] Header download hỗ trợ filename/filename* cho tên Unicode; không nhận đường dẫn do client truyền.
- [ ] Chỉ báo “PDF đã tạo” khi file ready. Trình duyệt tải xuống không đồng nghĩa ứng dụng biết người dùng đã mở/đọc thành công; yêu cầu người dùng tự kiểm tra.
- [ ] Export không xóa ảnh; sau đó có Giữ phiên/Bắt đầu phiên mới/Xóa ảnh tạm.
- [ ] PDF gồm ảnh, chưa có lớp OCR/tìm kiếm chữ; ghi rõ trong hướng dẫn.
- [ ] Không nạp toàn bộ ảnh giải mã của 100 trang vào RAM cùng lúc.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P6-T01 | 1/10/100 trang → PDF | Đúng số trang và mở được |
| P6-T02 | Reorder rồi export | Thứ tự PDF đúng manifest đã chốt |
| P6-T03 | A4 dọc/ngang/thẻ | Đúng hướng, lề và tỷ lệ |
| P6-T04 | Tên Hồ sơ Nguyễn Văn A | Tải đúng tên tiếng Việt và một đuôi .pdf |
| P6-T05 | Tên rỗng/CON/../../abc:*? | Chuẩn hóa an toàn, không ghi ngoài data root |
| P6-T06 | Phiên rỗng/needs_review | Không xuất nhầm; hướng dẫn xử lý |
| P6-T07 | Sửa/xóa/cleanup khi export | Bị chặn hoặc bỏ qua đúng quy tắc, PDF nhất quán |
| P6-T08 | Mất response/retry export | Trả lại operation cũ, không job trùng |
| P6-T09 | Lỗi/dừng backend giữa export | Không công bố PDF hỏng, không mất ảnh, retry được |
| P6-T10 | Mở bằng Edge/Chrome và PDF reader | Đủ nội dung, đọc được chữ mẫu |
| P6-T11 | Xóa session sau khi tải | File nội bộ bị xóa; PDF tại Downloads vẫn còn |

**DoD:** P6-T01..11 PASS. Đây là bản tích hợp chạy dev; chưa phải bản MVP bàn giao dùng ngay.

---

## 9. PHASE 7 — Chất lượng, hiệu năng và xử lý sự cố

**Phụ thuộc:** Phase 0–6.  
**Đầu ra:** Bản tích hợp đủ ổn định để đóng gói, có chỉ số đo và các nhánh lỗi quan trọng.

### Công việc

- [ ] Cảnh báo ảnh quá nhỏ, mờ, thiếu sáng/lóa theo heuristic; người dùng có thể giữ ảnh hoặc chụp lại.
- [ ] Dùng mẫu A4/thẻ có chữ nhỏ, số/ký tự Việt; kiểm tra chất lượng PDF với camera trên giá hướng xuống.
- [ ] Ghi máy benchmark, CPU/RAM/SSD, camera, độ phân giải và số lần đo; ngưỡng mặc định ở mục 14.
- [ ] Ưu tiên thao tác chụp trước detect nền; giảm tần suất detect khi tải cao; giới hạn worker/thread xử lý ảnh.
- [ ] Timeout và retry có trạng thái; không retry vô hạn hoặc tạo hàng đợi frame.
- [ ] Hoàn thiện lỗi storage full, backend offline, camera bị chiếm/mất nguồn và trang đã hết hạn.
- [ ] Kiểm tra bảo mật Origin/Host/token, ảnh lớn, symlink/path traversal, log và việc cleanup cùng export.
- [ ] Kiểm tra giao diện tiếng Việt, focus/hotkey, nút đủ dễ bấm và bố cục 1366×768.
- [ ] Chạy scan liên tục và nhiều phiên; giám sát RAM, file handle, blob URL, stream bị bỏ quên.
- [ ] Kiểm tra app không gọi mạng ngoài; app/driver webcam điện thoại được kiểm tra riêng trong điều kiện offline đã công bố.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P7-T01 | A4/thẻ dưới ánh sáng chuẩn | Chữ mẫu đọc được, không mất góc/nội dung |
| P7-T02 | Mờ/lóa/tay che/cắt mép | Có cách xem lại/chụp lại; không hứa khôi phục chữ |
| P7-T03 | 50 trang qua nhiều phiên | Không crash, tài nguyên được giải phóng |
| P7-T04 | 100 trang và trang thứ 101 | 100 trang dùng được; vượt ngưỡng báo lỗi rõ |
| P7-T05 | Đo detect/capture/export | Có p95/thời gian/RAM, đạt ngưỡng đã chốt |
| P7-T06 | Storage full/backend offline | Không báo lưu giả, retry không mất/trùng trang |
| P7-T07 | Trang web khác gọi API local | Không đọc ảnh hoặc ghi/xóa/thoát app trái phép |
| P7-T08 | Camera rời bị ngắt | Không fallback camera laptop, phiên còn nguyên |
| P7-T09 | Không Internet | UI, USB và cấu hình điện thoại offline đã chọn vẫn scan/export |
| P7-T10 | Edge/Chrome, UI nhỏ và phím tắt | Luồng dùng được, không lỗi nghiêm trọng |
| P7-T11 | Xóa/TTL trong khi app bận | Đúng phạm vi, không xóa file còn đang dùng |

**DoD:** P7-T01..11 PASS; không còn lỗi mất/trùng dữ liệu, xuất sai trang hoặc lỗi bảo mật nghiêm trọng. Chưa tag v1.0.0.

---

## 10. PHASE 8 — Đóng gói Windows và mở bằng một thao tác

**Phụ thuộc:** Phase 0–7.  
**Đầu ra:** Gói portable ZIP có EXE, runtime, frontend build và tài liệu; không yêu cầu công cụ lập trình trên máy dùng.

### Công việc

- [ ] Build frontend production; backend phục vụ UI/API cùng origin; SPA fallback không nuốt đường dẫn lỗi /api.
- [ ] Bundle launcher GUI nhỏ (ví dụ Python/Tkinter), backend, Python runtime, OpenCV/NumPy/Pillow/img2pdf và native DLL cần thiết bằng PyInstaller onedir.
- [ ] Launcher có Mở giao diện/Thoát; chạy không bật console. Đợi health ready rồi mở Edge/Chrome hoặc hướng dẫn chọn trình duyệt hỗ trợ.
- [ ] Dùng port cố định 8765; nếu app đã chạy, mở lại giao diện cùng instance. Nếu port thuộc ứng dụng khác, hiển thị lỗi/hướng dẫn, không kill process khác.
- [ ] Kiểm tra single-instance/data-root lock; không chạy nhiều Uvicorn workers.
- [ ] Dùng data/log/config trong LocalAppData; giải nén/thay thư mục chương trình không làm mất phiên.
- [ ] Thêm nút Thoát ứng dụng qua API local đã bảo vệ; dừng nhận job mới, chờ/hủy có kiểm soát job đang chạy rồi tắt backend. Không cắt ngang commit.
- [ ] Đóng tab dừng stream nhưng giữ backend; launcher cho mở lại hoặc thoát. Các tab còn lại phải báo backend đã dừng và giải phóng camera khi phát hiện.
- [ ] Thiếu quyền ghi, DLL, port conflict, startup timeout hoặc trình duyệt không phù hợp phải có thông báo GUI và log không chứa PII.
- [ ] Đóng gói toàn bộ font/icon/asset; không yêu cầu mạng ở lần mở đầu của core app.
- [ ] Kiểm tra tài khoản Windows thường, tên người dùng/đường dẫn tiếng Việt, thư mục chương trình chỉ đọc và không có quyền admin.
- [ ] Build script tạo ZIP, version, SHA-256 và third-party notices. Không bundle driver/app điện thoại nếu chưa có quyền phân phối; hướng dẫn cài riêng.
- [ ] Không yêu cầu tắt antivirus/SmartScreen để nghiệm thu; nếu bundle bị chặn, xử lý cách đóng gói/ký/phân phối và kiểm thử lại.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P8-T01 | Mở EXE | Có UI sau health ready, không cần terminal |
| P8-T02 | Máy không Python/Node/npm | Core app mở và xử lý fixture được |
| P8-T03 | Mở EXE hai lần | Một backend, một data root nhất quán |
| P8-T04 | Port do app khác chiếm | Lỗi rõ, không mở nhầm app/kill process |
| P8-T05 | Đường dẫn tiếng Việt/quyền user thường | Chạy/lưu dữ liệu bình thường |
| P8-T06 | Mất mạng từ trước khi mở lần đầu | UI local và xử lý PDF fixture hoạt động |
| P8-T07 | Thoát khi idle/đang ghi/đang export | Dừng có kiểm soát, mở lại không hỏng phiên |
| P8-T08 | Thay thư mục phiên bản chương trình | Phiên cũ còn nguyên, schema được kiểm tra |
| P8-T09 | Máy thiếu DLL/quyền ghi | Báo lỗi hữu ích, không đóng im lặng |
| P8-T10 | Quét/kiểm tra bảo vệ mặc định Windows | Không cần vô hiệu hóa cơ chế bảo vệ để chạy |

**DoD:** P8-T01..10 PASS; có gói release candidate dùng được độc lập. Việc chứng minh camera/PDF trên máy sạch thuộc Phase 9.

---

## 11. PHASE 9 — Nghiệm thu gói phát hành trên máy sạch và camera thật

**Phụ thuộc:** Phase 0–8.  
**Đầu ra:** Bằng chứng bản ZIP/EXE hoạt động trong môi trường người dùng, không chỉ trên máy lập trình.

### Công việc

- [ ] Dùng máy Windows sạch hoặc tài khoản/môi trường sạch không có dependency dev; test camera thật trên máy vật lý. VM dùng bổ sung cho test đóng gói.
- [ ] Kiểm thử đúng ZIP có checksum của Phase 8; không sửa file trong bundle hoặc dùng backend từ source.
- [ ] Theo quick-start như người dùng mới: giải nén, mở EXE, cấp quyền, chọn camera rời, đặt giá hướng xuống bàn.
- [ ] Chạy hành trình 10 trang với USB và một tổ hợp điện thoại webcam ảo riêng biệt; cả hai điều khiển chụp ở laptop.
- [ ] Bộ 10 trang gồm A4, trang ngang và thẻ giả; đánh số/marker để kiểm tra thứ tự, thêm chữ nhỏ tiếng Việt.
- [ ] Giữa phiên: refresh/restart, sửa crop, xoay, chụp lại, đổi thứ tự; thay một trang chứ không tự tăng số trang.
- [ ] Rút camera/ngắt kết nối điện thoại rồi kết nối lại; phiên còn nguyên, không mở camera laptop.
- [ ] Xuất tên tiếng Việt; mở PDF bằng trình duyệt và PDF reader; kiểm tra count, marker, hướng, nội dung, lề và độ rõ.
- [ ] Scan/xuất trong điều kiện không Internet với cấu hình điện thoại local đã chọn.
- [ ] Kiểm tra xóa phiên, dữ liệu temp, PDF Downloads và chức năng thoát; người dùng tìm được file theo hướng dẫn.
- [ ] Nếu lỗi cần sửa source hoặc bundle: quay lại phase liên quan, build candidate mới và chạy lại test bị ảnh hưởng; không ghi PASS cho bản đã bị thay.

### Kiểm thử nghiệm thu

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P9-T01 | Máy sạch, account thường | Mở app bằng EXE, không cài công cụ dev |
| P9-T02 | Camera USB top-down, 10 trang | Đủ 10 trang, đọc rõ và đúng thứ tự |
| P9-T03 | Điện thoại webcam ảo top-down, 10 trang | Đạt như USB, bấm chụp trên laptop |
| P9-T04 | Chỉ camera laptop còn hoạt động | Yêu cầu chọn lại camera rời, không tự dùng laptop |
| P9-T05 | Refresh/restart sau trang 5 | Trang đã lưu còn đủ, chụp tiếp được |
| P9-T06 | Sửa crop/xoay/chụp lại/reorder | PDF phản ánh đúng thao tác cuối |
| P9-T07 | Mất kết nối rồi phục hồi | Không mất/trùng trang đã xác nhận |
| P9-T08 | PDF tên Việt trong hai trình đọc | Đúng tên/count/marker, chữ mẫu đọc được |
| P9-T09 | Không Internet | Mở app, scan và xuất trên cấu hình được công bố |
| P9-T10 | Xóa phiên rồi mở PDF đã tải | Dữ liệu app bị xóa; PDF tải về vẫn đọc được |
| P9-T11 | Thoát và mở lại | Không process/stream bỏ quên; phiên giữ lại phục hồi được |
| P9-T12 | Người dùng theo quick-start | Tự hoàn thành luồng, không cần hướng dẫn bằng lệnh |

**DoD:** P9-T01..12 PASS trên artifact cụ thể; ghi Windows/browser/camera/app điện thoại, checksum và người test. Thiếu thiết bị hoặc người nghiệm thu thì ghi NOT RUN/BLOCKED, chưa phát hành.

---

## 12. PHASE 10 — Chốt MVP 1.0 và bàn giao

**Phụ thuộc:** Phase 0–9.  
**Đầu ra:** Bộ phát hành dùng ngay và hướng dẫn đầy đủ.

### Công việc

- [ ] Tổng hợp toàn bộ DoD, regression và UAT; mọi test bắt buộc PASS, không còn lỗi chặn scan/lưu/khôi phục/xuất.
- [ ] Gói cuối phải đúng artifact đã được nghiệm thu ở Phase 9; nếu build lại dù cùng source, có checksum mới và phải kiểm tra lại artifact tương ứng.
- [ ] Chuẩn bị `SmartDocScanner-1.0.0-win-x64.zip`, `SHA256SUMS.txt`, `RELEASE-NOTES.vi.md`, `THIRD-PARTY-NOTICES.txt`.
- [ ] Kèm quick-start, hướng dẫn camera USB/điện thoại, chính sách temp, xử lý sự cố và cách thoát; tài liệu mở offline được.
- [ ] Công bố ma trận thiết bị/Windows/browser đã test, điều kiện ánh sáng/giá đỡ và giới hạn còn lại.
- [ ] Chốt backup/migration khi đổi schema trong tương lai; bản hiện tại từ chối schema mới không hỗ trợ thay vì ghi đè.
- [ ] Kiểm tra ZIP không có ảnh người dùng, log nhạy cảm, venv/source thừa hoặc credentials.
- [ ] Lưu báo cáo test với commit hash và checksum artifact; chỉ sau đó tag v1.0.0.
- [ ] Bàn giao vị trí tải/mở ZIP và hướng dẫn 5 bước; xác nhận người dùng biết PDF được lưu ở đâu.

### Kiểm thử bàn giao

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P10-T01 | Đối chiếu phase và regression | Mọi test bắt buộc PASS, không còn NOT RUN |
| P10-T02 | Checksum/gói bàn giao | Trùng artifact UAT, đủ EXE/runtime/asset/docs |
| P10-T03 | Kiểm tra nội dung ZIP | Không có dữ liệu hồ sơ thật/secret |
| P10-T04 | Mở tài liệu offline | Đủ hướng dẫn cài driver, chọn camera, scan, xuất, thoát |
| P10-T05 | Kiểm tra release manifest | Version/commit/checksum/device matrix/test report khớp |

**DoD cuối:** P10-T01..05 PASS. Người dùng mở EXE, chọn camera rời hướng xuống bàn, chụp nhiều trang và xuất PDF ngay theo hướng dẫn. Đây mới là mốc MVP 1.0 hoàn tất.

---

## 13. Tổng hợp phase và thứ tự thực hiện

| Phase bắt buộc | Kết quả | Điều kiện chuyển tiếp |
| --- | --- | --- |
| 0 | Môi trường và hợp đồng | Dev/test/build thử hoạt động |
| 1 | Chọn camera rời top-down | USB + một cấu hình điện thoại thật PASS |
| 2 | Session/storage/retry | Khóa, revision, recovery và idempotency PASS |
| 3 | Overlay bốn góc | Bộ cạnh rõ đạt ít nhất 18/20 |
| 4 | Chụp và sửa trang | Crop, original, xoay, chụp lại, retry PASS |
| 5 | Khay nhiều trang | 10 trang, reorder, refresh/restart PASS |
| 6 | Tên chung và PDF | PDF đúng trang/thứ tự, snapshot và lỗi PASS |
| 7 | Độ ổn định | Chất lượng, hiệu năng, bảo mật, offline PASS |
| 8 | Gói Windows EXE | Không cần Python/Node/terminal |
| 9 | Máy sạch + camera thật | UAT trên chính artifact release candidate PASS |
| 10 | MVP bàn giao | ZIP/checksum/docs/test report đầy đủ và khớp |

- Chỉ bắt đầu task khi đầu vào và dependency đã có, mục tiêu/API/đầu ra rõ, có tiêu chí chấp nhận.
- Chỉ hoàn thành task khi code/build/check phù hợp PASS, nhánh lỗi được xử lý và kết quả ghi lại.
- Không đánh dấu [x] vì đã viết code/test; phải có bằng chứng thực thi.
- Trạng thái hợp lệ: PASS, FAIL, NOT RUN, BLOCKED. Ghi nguyên nhân khi thiếu thiết bị/phần mềm/quyền kiểm thử.
- Các thay đổi code sau nghiệm thu phải chạy lại test liên quan; thay đổi artifact phải cập nhật checksum và test bản mới.

---

## 14. Dữ liệu kiểm thử, hiệu năng và regression

### 14.1. Fixture

- 20 ảnh cạnh rõ: A4 dọc/ngang, giấy nhỏ, thẻ giả, các độ lệch phối cảnh nhẹ; đánh mã riêng, không nhân bản một ảnh để đủ số lượng.
- Bộ khó riêng: tay che góc/chữ, nền cùng màu, nền nhiều họa tiết, thiếu sáng, mờ, lóa, mép giấy ngoài khung, không giấy.
- Bộ lỗi: file không phải ảnh, corrupt, gần/vượt byte limit, gần/vượt pixel limit, polygon lỗi.
- Bộ PDF 1/10/100 trang có marker để đối chiếu số lượng, hướng và thứ tự.
- Mẫu chữ tiếng Việt 10–12 pt trên A4 và mẫu thẻ giả; xác định các dòng phải đọc rõ trước khi chạy UAT.
- Ảnh thật người dùng chỉ kiểm tra thủ công trên máy khi cần; không commit, upload CI hoặc dùng trong tài liệu công khai.
- Fake camera/fixture cho test tự động không thay thế test camera USB/điện thoại thật.

### 14.2. Mục tiêu hiệu năng

Ghi máy tham chiếu cụ thể từ Phase 1: Windows x64, SSD, ít nhất 8 GB RAM, model CPU, camera/driver và độ phân giải. Ngưỡng dưới đây là mục tiêu nghiệm thu, chưa phải kết quả đã đo.

| Tác vụ | Mục tiêu ban đầu |
| --- | --- |
| Detect frame cạnh dài ≤960 px | p95 ≤500 ms trong điều kiện chuẩn, không tích hàng đợi |
| Chụp ảnh khoảng 2 MP → trang đã lưu | p95 ≤3 giây |
| Chụp ảnh khoảng 8 MP nếu hỗ trợ | p95 ≤6 giây |
| Xuất PDF 10 trang khoảng 2 MP/trang | ≤10 giây |
| Xuất PDF 100 trang khoảng 2 MP/trang | ≤60 giây, không treo UI |
| Chạy 50 trang nhiều phiên | Không crash; giải phóng stream/blob/file handle sau đóng/xóa |
| Bộ nhớ khi xuất 100 trang | Không giữ toàn bộ ảnh đã giải mã trong RAM; ghi peak RAM và đối chiếu máy tham chiếu |

Đo tối thiểu 30 lần detect/capture cho p95 và ba lần mỗi ca export. Nếu phần cứng mục tiêu không đạt, xử lý bottleneck hoặc công bố giới hạn cấu hình trước nghiệm thu; không âm thầm hạ chuẩn rồi ghi PASS.

### 14.3. Lệnh kiểm thử

Các lệnh chỉ dành cho người triển khai; người dùng cuối dùng EXE. Scripts/dependencies phải được tạo ở Phase 0.

Backend tại thư mục backend, trong virtual environment:

```powershell
python -m pytest -q
python -m ruff check app tests
```

Frontend tại thư mục frontend:

```powershell
npm run typecheck
npm run lint
npm run test -- --run
npm run build
npx playwright test
```

Build/verify release tại root, sau khi hoàn thiện scripts ở Phase 8:

```powershell
.\scripts\build-release.ps1
.\scripts\verify-release.ps1
```

### 14.4. Regression bắt buộc trước bàn giao

- [ ] Backend unit/API/storage/concurrency/retry/export/security PASS.
- [ ] Frontend type-check/lint/component/build PASS.
- [ ] E2E: chụp 10 trang, chỉnh, chụp lại, reorder, refresh, đặt tên Việt, xuất PDF PASS.
- [ ] Manual USB và điện thoại top-down PASS; không fallback laptop.
- [ ] Mất phản hồi, mất camera, backend restart, disk full và export lỗi PASS.
- [ ] Cleanup/TTL/xóa phiên giữ đúng phạm vi; PDF Downloads không bị xóa.
- [ ] Core và cấu hình điện thoại được công bố hoạt động không Internet.
- [ ] ZIP/EXE trên máy sạch PASS; đóng/mở/thoát không cần terminal.
- [ ] Không có dữ liệu thật/PII trong source, log, artifact hoặc báo cáo công khai.
- [ ] UAT và artifact cuối cùng có cùng checksum.

---

## 15. Mẫu nhật ký kiểm thử

Lưu trong docs/test-results.md; ma trận thiết bị riêng trong docs/device-matrix.md.

```text
Phase:
Ngày kiểm thử:
Commit:
Artifact/version/SHA-256 (nếu có):
Windows/browser:
CPU/RAM/ổ đĩa:
Camera USB hoặc điện thoại/app/driver:
Cách nối và bố trí giá đỡ:
Độ phân giải yêu cầu / thực nhận:
ID test và trạng thái PASS/FAIL/NOT RUN/BLOCKED:
Automated test commands và kết quả:
Manual/UAT: người kiểm thử, dữ liệu mẫu, kết quả:
Chỉ số thời gian/RAM:
Lỗi còn lại và mức độ:
DoD: PASS/FAIL:
Được chuyển phase tiếp theo: Có/Không:
```

Không ghi tên hồ sơ thật, nội dung giấy tờ hoặc ảnh nhạy cảm trong nhật ký.

---

## 16. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý đã chốt |
| --- | --- |
| Thiết bị camera laptop xuất hiện trong danh sách | Người dùng chọn camera rời; cho ẩn nguồn không dùng; không tự fallback |
| Camera trên cao chụp thẻ quá ít pixel | Hạ giá/đổi vị trí hoặc profile; kiểm tra chữ, không chỉ phóng lớn ảnh |
| Giấy/nền cùng màu, tay che góc | Manual crop/giữ gốc; nội dung bị che phải chụp lại |
| Ảnh video độ phân giải thấp | Yêu cầu profile, đọc settings thật, test chữ trên PDF |
| Overlay lệch hoặc phản hồi camera cũ | Mapping tọa độ và camera_generation/frame_id |
| Retry tạo trang trùng | capture_id + fingerprint + kết quả durable; retry cùng blob |
| Hai tab ghi đè | Session lock + expected_revision + UI xử lý 409 |
| Chụp lại lỗi làm mất ảnh cũ | File mới theo version, commit manifest cuối |
| PDF khác khay lúc xuất | Chốt revision và chặn sửa/xóa/cleanup khi building |
| Refresh/mất localStorage | Session/backend persistence + API danh sách phiên |
| Hết TTL/đầy ổ | Thông báo thời hạn, heartbeat, quota, lỗi rõ; không báo lưu giả |
| Bundle chạy dev được nhưng máy khác lỗi | Bundle thử sớm, UAT máy sạch trên ZIP thật |
| Điện thoại lệ thuộc app/driver bên ngoài | Chốt và kiểm thử một cấu hình; hướng dẫn cài riêng, ghi giới hạn |
| Đóng tab nhưng backend vẫn chạy | Launcher có Mở giao diện/Thoát; hướng dẫn rõ vòng đời |
| Camera/giấy cong ngoài khả năng MVP | Hướng dẫn bố trí phẳng; không hứa dewarp trang sách |

---

## 17. Roadmap sau MVP — không thuộc Phase 0–10

Các mục dưới đây chỉ triển khai khi có yêu cầu tiếp theo; không phải điều kiện hoàn thành MVP.

- **Điện thoại qua QR:** ghép đôi bằng token ngắn hạn, HTTPS tin cậy, auth session và thu hồi token; mobile preview/chụp rồi gửi trang vào laptop. QR không tự mang lại live preview và nút chụp trên laptop.
- **Điều khiển điện thoại trực tiếp từ laptop:** nếu cần, bổ sung WebRTC/signaling hoặc cơ chế phù hợp, kiểm thử reconnect/độ trễ/độ phân giải riêng.
- **Auto capture:** tài liệu ổn định, đủ nét, cooldown chống trùng, không chụp khi đang thay giấy.
- **Grayscale/b&w và cải thiện ánh sáng:** luôn render từ ảnh gốc, kiểm tra không mất dấu/chữ.
- **OCR offline:** lớp tìm kiếm chữ, không thay ảnh hồ sơ.
- **Ghép hai mặt thẻ, xuất ảnh rời có tên chung, lịch sử lâu dài:** từng tính năng có scope và tiêu chí riêng.
- **Installer/MSIX hoặc desktop shell riêng:** cải thiện phân phối về sau; MVP đã có portable EXE dùng được độc lập, không đợi mục này.

---

## 18. Tài liệu chính thức để triển khai

- [Vite Getting Started](https://vite.dev/guide/)
- [MDN getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)
- [MDN enumerateDevices](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/enumerateDevices)
- [MDN getSettings](https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/getSettings)
- [MDN getCapabilities](https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/getCapabilities)
- [OpenCV contours](https://docs.opencv.org/4.x/d4/d73/tutorial_py_contours_begin.html)
- [OpenCV geometric transforms](https://docs.opencv.org/4.x/da/d54/group__imgproc__transform.html)
- [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/)
- [img2pdf package/documentation](https://pypi.org/project/img2pdf/)
- [PyInstaller operating mode](https://pyinstaller.org/en/stable/operating-mode.html)
- [Vitest](https://vitest.dev/guide/)
- [Playwright](https://playwright.dev/docs/intro)

**Mốc cuối:** Chỉ đóng Phase 10 khi bản ZIP/EXE đã được nghiệm thu: mở ứng dụng → chọn camera rời hướng xuống bàn → chụp vào khay tạm → đặt tên chung → xuất và mở PDF.
