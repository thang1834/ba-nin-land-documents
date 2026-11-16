# Tổng hợp bảy bản đặc tả chuyển giao diện (Streamlit → FastAPI + Vue 3 / Nuxt UI)

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

Nguồn: bảy bản tóm lược của người soát (01–07) và phần "# Bổ sung sau soát" của từng file. Số dòng mã đã đối chiếu ở 87b3579. Trôi so với 958c9c2 chỉ do PR #129: `scripts/config.py` từ dòng 999 trở đi cộng 1, README đổi từ 1236 thành 1240 test, `docs/loi-thuong-gap.md` lệch một dòng. Không trang nào đổi hành vi. Nên ghim SHA khi đọc file:dòng vì thư mục làm việc dùng chung.

Viết tắt: **M** = chế độ máy, **K** = chế độ kho Drive, **NC** = ngữ cảnh địa bàn/thôn.

---

## 1. Bảng tổng

### 1a. Theo bản đặc tả

| Bản | Sai | Sót | Lệch tài liệu | Test liên quan | Dòng kiểm | Độ tin cậy |
|---|---|---|---|---|---|---|
| 01 Vỏ ứng dụng | 6 | 27 | 12 | 131 | 130 | Hiện trạng cao. Hộp thoại, trạng thái toàn cục, K, API chỉ ở mức vừa: chốt "đổi ở tab khác" bị tả rộng hơn thực tế. |
| 02 Hạ tầng | 8 | 23 | 10 | 24 | 92 | Mô tả mã rất cao (>60 dẫn chứng). Đề xuất FastAPI chỉ vừa: kết luận về SystemExit sai với chính mẫu middleware được khuyên dùng. |
| 03 Chạy bước | 11 | 18 | 9 | 57 | 57 | Số dòng và nhãn khớp. Sai ở chốt tải lên khi đổi tab, lỗi kho bị nuốt, câu từ chối ảnh. |
| 04 Tiếp nhận / Nhập đơn / Đổi tên | 12 | 35 | 16 | 46 | 121 | Bố cục và câu chữ cao. Ghi đồng thời, giới hạn thời gian, chạy nền chỉ vừa. |
| 05 Rà soát / Sổ theo dõi | 11 | 32 | 12 | 227 | 234 | Cao. API (thiếu `_goc`, kiểm phía máy chủ, đường dẫn) và việc nền chỉ vừa. |
| 06 Bản đồ | 9 | 40 | 11 | 134 | 97 | Giao diện cao (44 thành phần, >120 dẫn chứng). API, chốt an toàn, test chỉ vừa. |
| 07 Tiến độ / Báo cáo / Hỏi đáp / Quản trị kho | 13 | 47 | 13 | 71 | 101 | Khoảng 200 dẫn chứng gần như khớp hết. Phần chung, quy tắc và API Quản trị kho chỉ vừa. |
| **Cộng** | **70** | **222** | **83** | **~690** | **~832** | |

Số test cộng theo từng mục nên có chỗ trùng giữa các bản.

### 1b. Theo phần / trang

| Phần | Bản | Cỡ | Cách chia (rút gọn) | Phụ thuộc chính | Test | Kiểm |
|---|---|---|---|---|---|---|
| Vỏ: điều hướng, ba cổng chặn, bản một trang | 01 | M | AppShell + bộ định tuyến giữ url cũ / máy chủ dựng danh sách trang / cổng chặn | /api khởi động, ngữ cảnh, kho | 14 | 20 |
| Thanh bên: Địa bàn + Thôn + cổng 409 | 01 | L | phụ thuộc NC + khóa / bộ bọc $fetch / ô chọn | dịch vụ NC, runner | 22 | 22 |
| Bốn hộp thoại (Thêm địa bàn ×3 nhánh, Thôn, Mã xã, Đã làm) | 01 | L | tách 4 hộp; bảng thôn nặng nhất | cổng NC, config, da_lam, kho_ui | 12 | 34 |
| Khối Kho Drive + đăng nhập Gmail | 01 | L | trình quản lý tiến trình đăng nhập / tóm tắt / thành phần 5 trạng thái | kho_dang_nhap.py, runner | 30 | 21 |
| Dịch vụ kho_ui (tải lên / tải về / nhớ đệm) | 01 | L | API tải lên chung, zip, móc lam_moi_sau_viec | kho_ui, dung_luong | 20 | 11 |
| Trạng thái việc + nhắc Đọc bản đồ xong | 01 | M | GET trạng thái 3 s hoặc SSE | runner | 6 | 8 |
| Cấu hình, gốc dữ liệu, env, khởi động | 01 | M | --data-root, cấm env, một worker | config, runner | 12 | 7 |
| Middleware lỗi | 01 | S | cau_loi, bắt SystemExit | thong_bao | 12 | 5 |
| Kiểu dáng (token, toast, dải 60 px, biểu tượng offline) | 01 | M | token / toast / gói Material Symbols | Nuxt UI + Iconify | 3 | 2 |
| [VỎ] ASGI, ranh giới, lớp lỗi | 02 | L | middleware ASGI thuần / bộ xử lý lỗi / sức khỏe + index.html | thong_bao, mẫu may_chu | 3 | 12 |
| [ĐỊA BÀN] Ngữ cảnh | 02 | M | ba cổng + so NC / kiểm định danh / khóa đọc-ghi | config | 1 | 8 |
| [VIỆC] Chạy việc, log, tiến độ | 02 | XL | GET trạng thái / POST chạy / dừng theo loại / log tăng dần / hàng đợi | runner, commands, logview | 7 | 29 |
| [GHI NỀN] so_nen, quy chủ, tọa độ | 02 | M | hẹn + trạng thái / sửa 2 lỗi so_nen / gom về module một bản | [VIỆC], [NẠP LẠI] | 2 | 11 |
| [NẠP LẠI] F5 dưới FastAPI | 02 | L | vỏ không nạp lại + dựng lại app / chup() / mã bản | nap_lai | 1 | 8 |
| [KHỞI ĐỘNG] .bat, khay, launch.json | 02 | M | uvicorn + kiểm sức khỏe / sửa test | [VỎ], [ĐÓNG GÓI] | 3 | 9 |
| [TIẾP NHẬN] ghép 8510 | 02 | S | giữ 2 tiến trình, gọi hộ /quan-tri/* | tiep_nhan | 4 | 5 |
| [ĐÓNG GÓI] dong_goi cho FastAPI + web tĩnh | 02 | M | requirements / chép bản dựng / bước [7] / chặn tuyến theo cờ | [VỎ], [KHỞI ĐỘNG] | 1 | 6 |
| [TEST] Hạ tầng test API | 02 | M | TestClient + dia_ban_tam / dọn luồng / quét nhãn Vue | conftest | 2 | 4 |
| Khung chung Chạy bước | 03 | L | dịch vụ việc + log → khung chạy + Dừng → kết quả → log | JobRunner, NC, kho | 20 | 23 |
| Chạy bước Excel (0–3) | 03 | M | mã phiên → Bước 0/1 + cảnh báo ghi đè → 2/3 → K | khung chung, tải lên | 15 | 10 |
| Chạy bước OCR (4–5) | 03 | L | OCR mới → 📎 → OCR đơn → Bước 5 → K | khung chung, kiểm model | 22 | 24 |
| Hạ tầng ba trang 04 | 04 | M | bảo vệ API / lỗi / trạng thái ứng dụng / quét nhãn | nền móng | 10 | 7 |
| Nhập đơn đăng ký | 04 | M | mặc định + form + xem trước → In + Word → Đơn mới → nhiều thửa | ô chọn gõ-lọc, in srcdoc | 10 | 26 |
| Tiếp nhận hồ sơ | 04 | L | tách hàm thuần → danh sách + mã → phiên → chuyển + khóa → hàng đợi OCR | JobRunner + hàng đợi, 8510 | 4 | 44 |
| Đổi tên theo mã GCN | 04 | L | thư mục → kế hoạch + đổi → chọn/mở thư mục → việc nền đọc → bản gói | việc nền trong tiến trình, bảng sửa được | 22 | 44 |
| Rà soát OCR | 05 | XL (L nếu hoãn K) | 9 bước: ảnh → bảng/lọc → form + Lưu → thêm/xóa → tới ô → ghi nền → đơn ĐKĐĐ → K → bản chỉ Rà soát | trình xem ảnh, ô nhập, làm SAU Sổ | 125 | 134 |
| Sổ theo dõi | 05 | M (L nếu tự dựng bảng) | đọc + lọc → sửa + đệm → Lưu M → Sheet/cột/Mở hồ sơ → K | bảng lớn sửa được | 66 | 73 |
| Trình xem ảnh + endpoint JPEG | 05 | L | endpoint nhớ đệm → thành phần Vue | images, image_viewer | 15 | 19 |
| Ghi sổ nền + tọa độ nền | 05 | M | dùng lại so_nen, chốt địa bàn lúc hẹn, rào + mtime | runner | 21 | 8 |
| Bản đồ A: Xem (Leaflet, chỉ đọc) | 06 | L | dịch vụ đọc + ETag; chép JS gần nguyên văn | NC, Leaflet 1.9.x, CSP tile | 36 | 29 |
| Bản đồ B: Quy chủ (M rồi K) | 06 | L | PUT quy-chu + ghi nền / K kỳ vọng | Phần A, một worker | 39 | 22 |
| Bản đồ C: Quản lý bộ, .dgn, Đọc, dừng, K | 06 | L | C1 bộ + bảng / C2 tải + đọc + dừng riêng / C3 K | khung việc, tải multipart | 55 | 40 |
| Hạ tầng trang Bản đồ | 06 | M | phụ thuộc NC, kiểm whitelist, chặn dừng trần | 01, 03 | 4 | 6 |
| Hạ tầng bốn trang 07 | 07 | M | cổng có ngoại lệ / việc / xác nhận / nhớ đệm / chống giả mạo | nền móng | 0 | 6 |
| Tiến độ | 07 | M | ô số + thanh → tab → tổng quan → thời gian + mốc | biểu đồ, nhớ đệm dau_vet | 10 | 23 |
| Báo cáo ngày | 07 | S (M nếu dựng khung việc ở đây) | trạng thái → tổng hợp → tải → cập nhật | khung việc, tải file | 23 | 24 |
| Hỏi đáp | 07 | S | cau-hoi?tim → huong-dan → Markdown | bộ hiển thị Markdown | 17 | 10 |
| Quản trị kho | 07 | M | trạng thái + cổng → Khóa/Chế độ → Việc nền → Địa bàn & thành viên | làm cuối | 21 | 38 |

---

## 2. Thành phần giao diện dùng chung (đã gộp trùng)

| Tên thống nhất | Trang cần | Yêu cầu tối thiểu |
|---|---|---|
| **ApiClient** (bộ bọc $fetch) | tất cả | Gắn `X-GTDD: 1`, header NC (mục 4); xử lý 409 ngu_canh_doi ở một chỗ (cập nhật store, KHÔNG gửi lại); hiện `loi`; khóa nút trong lúc chờ (chống bấm đúp); phát hiện mã bản đổi để nhắc tải lại; giữ nguyên bản nháp form/đệm khi lỗi |
| **AppShell + Sidebar + PageNav** | tất cả | Luôn thu gọn khi tải; dải 60 px; nhóm/thứ tự do máy chủ trả; bản một trang chỉ có » |
| **DiaBanPicker / DiaBanMetaLine / ThonPicker** | vỏ | Khóa khi đang chạy việc; ba câu danh sách rỗng; dòng Mã xã · Đã làm + bánh răng |
| **ContextChangedBanner** | tất cả | Dải vàng, nguyên văn câu "đổi ở tab khác", hiện đúng một lần |
| **BlockedPageNotice** (cổng trang) | tất cả, ngoại lệ Hỏi đáp / Đổi tên | Ba câu nhắc; đọc cùng trạng thái với cổng máy chủ |
| **JobPanel**: thanh trạng thái + KhungDangChay + Dừng có xác nhận + khối việc thanh bên | 01, 02, 03, 06, 07, 04 | `Đang chạy {nhãn} — {thông điệp} — {M phút S giây}`, i/N, ETA, dải pha K; ⏹ Dừng → Xác nhận dừng (nhãn chung); nhắc Đọc bản đồ xong một lần, hết sau 30 phút; mọi tab luôn theo dõi trạng thái (03: không quyết lúc vẽ) |
| **LogView** (thay iframe logview) | 02, 03, 06, 07 | Tô màu theo classify; gom theo hồ sơ và ↳; lọc "Chỉ cảnh báo & lỗi"; bám đuôi khi cách đáy <40 px; giữ cuộn/khối mở; nhận phần tăng; thoát ký tự; tải .txt có BOM lúc bấm |
| **Uploader** | 03, 06, 01 | Nhiều file + cả thư mục (gửi `webkitRelativePath`); lọc đuôi ở cả hai phía; tiến độ; gửi kèm NC/đơn vị; kết quả theo file kèm lý do |
| **ConfirmPopover** | 03, 04, 06, 07 | Câu mô tả, cảnh báo vàng, ô tích tùy chọn, trạng thái chờ, chặn bấm lặp |
| **Toast + Alert 4 mức + khung kết quả bền** | tất cả | Toast tối góc trên phải; info/warning/error/success nhận **đậm**, `mã`, link nội bộ; câu báo hàng đợi phải ở lại tới khi đóng |
| **SafeMarkdown** | 02, 03, 07 | GFM, tắt HTML thô, tự nhận URL, liên kết nội bộ theo url cũ; dữ liệu do thành viên ghi luôn hiển thị như văn bản thuần, không v-html |
| **EditableGrid** (bảng lớn sửa được) | 05 Sổ, 05 Rà soát, 04 Đổi tên/Nhập đơn, 01 bảng thôn | ~29 nghìn × 30 cột, phân trang 500 hoặc cuộn ảo; cột ghim/khóa; cột chọn (nhiều); cột ảnh nạp lười; sửa theo KHÓA dòng; đệm thay đổi theo (sổ+sheet, khóa, cột) giữ gốc; thứ tự dòng không nhảy |
| **ReadonlyTable** | 06, 07 | Chọn nhiều theo tên (không theo chỉ số); sắp xếp; link mở tab mới; có quyết định riêng về tải CSV (Q-K6) |
| **Paginator** | 05 | Đầu/trước/trang/sau/cuối + "Dòng a–b / N" |
| **ImageViewer** | 05, 04 | Phóng/kéo/xoay/vòng trang; bảng văn bản; toàn màn hình; tới ô theo {bbox} hoặc {y}; nhớ theo khóa; ảnh qua URL endpoint |
| **SplitPane** | 05 | Khe kéo 25–70 %, nhấp đúp về 40 %, nhớ localStorage |
| **Ô nhập chuyên dụng** | 04, 05, 03 | Ô chọn gõ-lọc (mục trống đầu, Enter không tạo giá trị mới, biến thể "Khác — gõ tay"); ô lịch DD/MM/YYYY 1800–2100; nút phân đoạn; OChonFile (tên ngắn, "— không —") |
| **ThanhBuoc + NhanTrangThai** | 03 | Chọn một, không bỏ chọn |
| **Metric, ProgressBar có chữ, CapacityBar** | 03, 04, 07, 01 | Kẹp 100 %, ẩn khi mẫu 0, một chữ số thập phân; số kiểu Việt |
| **Chart** (Vega-Lite) | 07 | 7 kiểu, giữ thứ tự chồng/màu |
| **MapView** (Leaflet) | 06 | Chép JS gần nguyên văn, esc() mọi chữ, localStorage gtdd_ban_do |
| **PrintFrame + tải blob** | 04 | srcdoc tự đo cao, CSP cho script nội tuyến, tên file tiếng Việt |
| **Poller** (theo dau_vet / ETag) | 01, 03, 04, 07 | Một cơ chế chung cho việc, hàng đợi OCR, đọc mã, đăng nhập |

---

## 3. Dịch vụ máy chủ dùng chung (đã gộp trùng)

| Tên | Trang cần | Yêu cầu |
|---|---|---|
| **Boundary middleware** (ASGI thuần, KHÔNG BaseHTTPMiddleware) | tất cả | Chỉ nghe 127.0.0.1; kiểm Host với MỌI yêu cầu (chống DNS rebinding); với yêu cầu ghi thì kiểm Origin + `X-GTDD`; giới hạn thân kể cả gửi từng khúc; no-store/nosniff/no-referrer; tắt /docs, /openapi; không CORS |
| **ErrorMapper** | tất cả | Mọi ngoại lệ đổi thành `{loi, ma}` qua `cau_loi`; SystemExit đổi thành 4xx ngay ở lớp gọi lõi; bắt thêm BadZipFile, KeyError, TimeoutExpired; LOI_CHUNG + traceback ra stderr; 404/405/422 của starlette cũng theo dạng này; giữ nhánh in nguyên văn `e.args[0]` (05 A3) |
| **ContextService** | tất cả trang ghi | Ba cổng (đăng nhập K, chia sẻ, đã chọn địa bàn); so header NC với `config.DIA_BAN`/`chon_tdp` theo GIÁ TRỊ; khóa đọc-ghi quanh đổi địa bàn; tự chọn địa bàn đầu tiên (cờ vua_tu_chon) |
| **IdentifierValidator** | 02, 03, 05, 06, 07 | Địa bàn, phiên, thôn, bộ, tờ, bảng, tên file, ID dòng: chỉ nhận giá trị nằm trong danh sách máy chủ tự liệt kê; từ chối `..`, `/`, `\`, đường dẫn tuyệt đối |
| **JobService** (bọc JobRunner, đúng một bản) | 01, 02, 03, 04, 06, 07 | Máy chủ tự dựng lệnh (build_argv) và kiểm lại lúc bấm; trạng thái không lộ argv nhưng kèm dữ liệu việc (địa bàn, đơn vị, phiên, bộ, dot_doc, đường dẫn kết quả, qua bộ chạy K); log có số thứ tự dòng; "xong" tính khi `_pump` kết thúc; bắt mọi lỗi Popen mà không lệch trạng thái; truyền GTDD_DIA_BAN + GTDD_DATA_ROOT; móc dừng theo loại (Đọc bản đồ → _huy_doc; K → không dừng lúc đang đẩy); móc lam_moi_sau_viec; atexit dừng cả cây tiến trình |
| **BusyGuard** | tất cả lệnh ghi | Đang chạy việc thì từ chối đổi NC và mọi lệnh ghi cấu hình. Thêm khóa theo phiên (Rà soát), theo đơn vị (📎), theo bộ (Bản đồ, kể cả đọc ngầm), theo Bước 2 (Sổ) |
| **LocalTaskService** (việc nền trong tiến trình) | 04 Đổi tên, 05/06 tọa độ, quy chủ | Luồng riêng, tiến độ có cấu trúc, Dừng bằng ngoại lệ riêng, khóa theo thư mục / file |
| **BackgroundWriters** (so_nen, hàng chờ quy_chu, luồng tọa độ) | 02, 05, 06 | Giữ một bản; so_nen chốt (địa bàn, phiên, bảng) lúc hẹn, khóa theo (địa bàn, phiên); tọa độ có rào runner + so mtime + tên tạm riêng |
| **KhoFacade** (mặt tiền kho_ui) | 01, 03, 05, 06, 07 | Chuyển TepKho/DungLuong/Khoa sang JSON; lỗi theo từng yêu cầu, không thành rỗng; kết quả ba trạng thái; nhớ đệm 30/60/600 s theo mốc đăng nhập, không vượt quyền Gmail; hỏi định kỳ không chạm Drive |
| **UploadService** | 01, 03, 06 | Không đè; trên K từ chối tên chỉ khác hoa/thường; ≥95 % thì từ chối cả lần tải; M ghi `.part` + os.replace; NFC; giữ đường dẫn tương đối |
| **ConfigStore** (cau_hinh / dia_ban / thon / bo_ban_do / mốc) | 01, 06, 07 | Luôn truyền root=DATA_ROOT; khóa + file tạm + os.replace; JSON hỏng thì báo lỗi, KHÔNG đọc thành rỗng rồi ghi đè |
| **KhoLoginManager** | 01 | Một tiến trình kho_dang_nhap; mã lượt; cờ Hủy ghi ở máy chủ; trạng thái lấy từ /api/kho/trang-thai |
| **TiepNhanBridge** | 02, 04 | Gọi hộ 8510 kèm X-GTDD; chỉ ghi thẳng khi bị TỪ CHỐI KẾT NỐI; hết giờ thì báo bận; khóa ghi theo vùng chờ |
| **ImageService** | 05, 04 | JPEG 1600 px xoay theo JSON; LRU 160 (M) / 120 (K); chỉ nhận (phiên, bảng, id, chỉ số trang) |
| **OpenFolder / ChooseFolder** | 03, 04, 05 | POST; đích do máy chủ tự xác định; kiểm is_dir; chạy được ngoài Windows; mỗi loại hộp chỉ một lần tại một thời điểm |
| **OcrModelCheck** | 03, 04 | ket_noi_ocr nhớ 30 s, endpoint riêng, chạy ngoài vòng sự kiện |
| **StartupChecks** | 01, 02 | Một tiến trình, một worker, không --reload; cấm GTDD_DIA_BAN/GTDD_TDP trong env; phát hiện Streamlit cũ chạy trên cùng data/; tự kiểm root == config.DATA_ROOT |
| **ReleaseGating** | 02, 04, 07 | Ba bản (đầy đủ / chỉ Rà soát / chỉ Đổi tên); cấm bật cả hai cờ; router quản trị không import ở cấp module, không có trong gói |

---

## 4. Quy ước API

### 4a. Chỗ các bản đang lệch nhau

| Chủ đề | Lệch |
|---|---|
| Thân lỗi | 01: `{"loi","ma"}`. 02, 04: `{"loi"}`. **03: `{thong_bao}`**. 05/06/07: chỉ ghi "câu qua cau_loi", không nói tên trường. |
| "Đang bận" | 01, 02, 07: **409** `dang_chay_viec`. 03 (📎 khi Bước 0/4 cùng đơn vị đang chạy) và 05 (đang bận / file đang mở): **423**. Hai bên mâu thuẫn. |
| Dữ liệu đã đổi | 02, 04, 05: 409 (rev / phien_ban cũ). Mã 409 vì thế đang gánh bốn nghĩa: ngu_canh_doi, dang_chay_viec, chua_co_dia_ban (01), du_lieu_doi. |
| Kho đầy ≥95 % | Chỉ 03 nêu mã (**507**); các bản khác chỉ nói "chặn". |
| Chạy nền | Chỉ 07 nêu 202. |
| Gửi NC | 01, 06: header `X-GTDD-Dia-Ban` (ASCII) + `X-GTDD-TDP` (mã hóa phần trăm). **07: `?dia_ban=` trên query**. 03: "địa bàn + đơn vị" (không nói kênh). 05: "mọi yêu cầu ghi mang địa bàn" (không nói kênh). |
| Mã phiên bản | 05: `phien_ban` = chuỗi mtime (M) hoặc phiên bản Drive (K), so bằng tuyệt đối. 02/04: `rev`. 06: ETag. 07: dau_vet / finished_count. **01 dùng `phien_ban` cho bản phát hành của app (Q10)**, trùng tên với 05. 02 gọi là "mã bản". |
| Đường dẫn việc | 01/07: `GET /api/viec/trang-thai`. 02: `GET/POST /api/viec`, `/api/viec/log/tai`. 03: `/api/viec/su-kien`, `/api/viec/tai-log` + `POST /api/chay-buoc/chay`. **06: `/api/ban-do/doc`, `/doc/log`, `/doc/dung` riêng**. |
| Đọc lại K | 03: `/api/kho/doc-lai`. 06: `/api/ban-do/kho/doc-lai`. 05: `/api/ra-soat/doc-lai`, `/api/so-theo-doi/doc-lai`. 07: `/api/quan-tri-kho/doc-lai` + `lam_moi=1` trên GET. |
| Khởi động / sức khỏe | 01: `/api/he-thong/khoi-dong`. 02: `/api/suc-khoe`. |
| Ghi sổ nền | 02: `GET /api/ghi-so/{phien}`. 05: `GET /api/ra-soat/so-nen`. |
| GET có tác dụng phụ | 02: cấm, đang có 3 ngoại lệ (mốc Tiến độ, tọa độ nền, nạp lại). **01 đề xuất GET /api/ngu-canh tự chọn địa bàn đầu tiên, tức GHI cau_hinh.json**, trái quy tắc của 02. 05: Mở hồ sơ phải chuyển sang POST. |
| Đẩy trạng thái | 02: thăm dò HTTP, không WebSocket. 01/03/04/06: thăm dò hoặc SSE, chưa chốt. |
| Định danh trong URL | 05: ID dòng có `#` và dấu cách nên phải để trong thân. 04: không đưa đường dẫn/tên file vào URL. 06: `/to/{so_to}`, `/thua/{ma}` để trong path. |

### 4b. Đề xuất một quy ước thống nhất

1. **Đường dẫn**: `/api/<nhóm-kebab-không-dấu>/<tài-nguyên>`; trường JSON và query dùng snake_case không dấu. Trang SPA giữ url cũ (`/so_theo_doi`, `/ra_soat_ocr`, …). Fallback `index.html` không được nuốt 404 của `/api/*`. Handler khai `def` thường (chạy trong nhóm luồng), không async gọi thẳng lõi.
2. **Nhóm dùng chung**: `/api/he-thong/*` (khởi động, sức khỏe, mã bản), `/api/ngu-canh`, `/api/dia-ban/*`, `/api/viec/*` (trang-thai, log, log/tai, dung) là của nền móng. Việc riêng từng trang chỉ có POST khởi chạy (`/api/<trang>/chay`, `/api/ban-do/doc`). `/api/viec/dung` rẽ theo loại việc ở máy chủ, nên bỏ `/api/ban-do/doc/dung` riêng hoặc cho nó chuyển tiếp. `/api/kho/*` là của kho (doc-lai, trang-thai, link). Trang chỉ gọi `lam_moi=1` hoặc `/api/kho/doc-lai`; chọn một trong hai.
3. **Thân lỗi**: luôn `{"loi": "<câu đã qua cau_loi>", "ma": "<mã máy>", ...chi_tiet}`. Bản 03 đổi `thong_bao` thành `loi`.
4. **Mã trạng thái** (phân biệt bằng `ma`):

| Tình huống | HTTP | `ma` |
|---|---|---|
| Tham số / giá trị sai | 422 | `du_lieu_sai` (+ `truong`) |
| Chưa đăng nhập kho | 401 | `chua_dang_nhap_kho` |
| Gmail chưa được chia sẻ / không phải quản trị / Host-Origin sai | 403 | `dia_ban_chua_chia_se` / `khong_du_quyen` / `ranh_gioi` |
| Chưa chọn địa bàn | 409 | `chua_co_dia_ban` |
| NC lệch với máy chủ | 409 | `ngu_canh_doi` (câu riêng cho địa bàn và cho thôn) |
| Phiên bản dữ liệu cũ / xung đột ô | 409 | `du_lieu_doi` (+ danh sách xung đột, giá trị hiện tại) |
| Đang chạy việc / khóa theo phiên-đơn vị-bộ / file đang mở | **423** | `dang_chay_viec` / `dang_khoa` / `file_dang_mo` |
| Kho ≥95 % | 507 | `kho_gan_day` |
| Đã nhận việc chạy nền | 202 | — |
| Máy chủ tiếp nhận bận (hết giờ chờ) | 503 | `may_chu_ban` |

Bảng trên tách "đang khóa" sang 423 để 409 chỉ còn nghĩa dữ liệu/ngữ cảnh lệch. Như vậy 01/02/07 phải đổi mã bận từ 409 sang 423. Nếu điều phối muốn ít sửa hơn thì giữ 409 cho cả hai và chỉ phân biệt bằng `ma`.

5. **Header**: mọi yêu cầu ghi gửi `X-GTDD: 1` + `X-GTDD-Dia-Ban` (mã ASCII của thư mục) + `X-GTDD-TDP` (mã hóa phần trăm, rỗng = cả xã). Bản 07 bỏ `?dia_ban=` cho lệnh ghi. Lệnh đọc có thể vẫn nhận `?dia_ban=` cho trang "Mọi địa bàn", nhưng phải qua IdentifierValidator. Mọi phản hồi đọc kèm `dia_ban` mà nó đã tính theo. Lệnh lưu trong hộp thoại gửi NC chụp **lúc mở hộp**.
6. **Phiên bản dữ liệu**: trường `phien_ban` (chuỗi mờ, so bằng tuyệt đối; M = mtime_ns+cỡ, K = phiên bản Drive). Có thể kèm `ETag`/`If-Match` cho GET tờ bản đồ, ảnh. Bản phát hành app gọi là `ma_ban`, không dùng `phien_ban`.
7. **GET không có tác dụng phụ**. Tự chọn địa bàn đầu, chụp mốc, tạo file Báo cáo ngày, tính tọa độ, mở thư mục đều thành POST do SPA gọi.
8. **Thăm dò HTTP** theo `dau_vet` (1 s khi đang chạy, 3 s khi rảnh); không WebSocket. SSE chỉ thêm sau nếu cần.
9. **Định danh dòng/file** đặt trong thân POST hoặc dùng khóa băm phía máy chủ (như tep_kho_nho 16 ký tự), không để đường dẫn thô trên URL.

---

## 5. Chốt an toàn xuyên suốt (xếp theo mức nghiêm trọng)

**Mức 1: mất / ghi nhầm dữ liệu, không hoàn tác được**
1. Lệnh ghi/chạy/xóa/tải lên mang NC lệch thì 409, không làm gì, trình duyệt không tự gửi lại. Áp cho cả lưu trong hộp thoại, 📎, PUT quy chủ, dừng (01, 02, 03, 05, 06, 07).
2. Mọi định danh từ trình duyệt được đối chiếu với danh sách thật trước khi ghép đường dẫn. Không đọc/ghi/xóa/mở ngoài thư mục của địa bàn/phiên/bộ (02, 05, 06, 07).
3. Mọi lệnh ghi đều kiểm khóa bận ở máy chủ, không chỉ khóa nút (tất cả).
4. Không đè: tải lên, chuyển hồ sơ, đổi tên GCN đều từ chối khi trùng. Bỏ bộ / .dgn / đơn Word thì dời sang `_cu_`. Xóa hẳn chỉ ở M, có xác nhận "Không hoàn tác được." (03, 04, 06).
5. Chỉ ghi ô thực sự đổi, so với giá trị lúc mở (NFC, None = ''), và so giá trị gốc NGAY TRONG khóa ghi. K ghi kèm giá trị kỳ vọng, trả xung đột; dòng không còn thì báo lỗi, không toast "Đã lưu" (05, 06).
6. Đổi tên: máy chủ tự tính lại kế hoạch; `sua` chỉ gồm dòng đã chạm và bị bỏ mỗi khi nền đổi (04).
7. Xóa dòng theo ID tường minh, máy chủ tự kiểm lý do không được xóa (05).
8. Ghi file cấu hình/JSON/sổ: khóa + file tạm tên riêng + os.replace + sao lưu. File hỏng thì báo lỗi, không đọc thành rỗng (01, 05, 06, 07).
9. Mỗi `ho_so.json` chỉ có một bên ghi. Chỉ ghi thẳng khi 8510 từ chối kết nối (04).
10. Máy chủ tự kiểm giá trị mà widget đang giới hạn hộ: trạng thái thuộc STATUSES, cột theo loại dòng, ô chọn thuộc danh sách, đuôi .dgn/Excel, workers 1..cpu, ke_ca_da_lam, ghi_de chỉ khi có kết quả (03, 05, 06).

**Mức 2: hỏng tiến trình, chạy chồng, test chạm data thật**
11. Một tiến trình uvicorn, một worker, không --reload, không chạy kèm Streamlit cũ trên cùng data/. Runner, so_nen, quy_chu, tọa độ, kho_ui mỗi thứ một bản (01, 02, 05, 06).
12. SystemExit/lỗi lõi không được làm sập máy chủ (02).
13. Tiến trình con nhận GTDD_DIA_BAN + GTDD_DATA_ROOT đúng cây. Test không bao giờ chạy trên data/ thật, test tắt nạp lại (02).
14. Dừng việc qua xác nhận và theo loại: tắt MicroStation theo PID, dọn raw dở, không dừng K lúc đang đẩy. Tắt máy chủ thì dừng cả cây (02, 03, 06).
15. Mỗi lúc một việc. Cảnh báo ghi đè Bước 1 và Ép chạy lại một lần đều kiểm ở máy chủ lúc chạy (03).

**Mức 3: an ninh / quyền**
16. Kiểm Host (mọi yêu cầu) + Origin + X-GTDD (yêu cầu ghi), no-store cho PIN/ảnh/đơn, giới hạn cỡ thân. Không gọi thẳng 8510 từ SPA; 8510 vẫn tách (02, 04).
17. Quản trị kho: kiểm `la_quan_tri` trên từng endpoint. Email cấp quyền lấy từ Drive, không lấy từ trình duyệt. Duyệt lại yêu cầu không còn chờ thì 409. Bỏ quyền phải đối chiếu loại user, khác owner (07).
18. Token, khóa OCR không vào phản hồi/log/argv. Phản hồi không chứa traceback, đường dẫn .py, argv, pid, mã thoát, tên lớp lỗi (tất cả).
19. Dữ liệu người dùng (tên yêu cầu, thôn, sheet, tên điện thoại, mã hồ sơ) không qua v-html/Markdown chưa thoát; Leaflet esc() mọi chữ (04, 06, 07).
20. Nhớ đệm K không trả dữ liệu cho Gmail chưa được chia sẻ (05).

**Mức 4: hành vi**
21. Ô đang gõ/đệm chưa lưu không bao giờ tự mất vì nguồn khác (05).
22. Một địa bàn lỗi (kể cả xlsx hỏng) không kéo các địa bàn khác (07).
23. Hợp đồng dòng log và định dạng NHAT KY 9 cột / CAP_NHAT_THUA giữ nguyên (06).

---

## 6. Quyết định cần người quyết

### 6a. Phải hỏi người dùng (nghiệp vụ / cách làm việc)

| # | Câu hỏi | Lựa chọn | Mặc định đề xuất | Bản |
|---|---|---|---|---|
| Q1 | Địa bàn/thôn vẫn chung mọi tab hay mỗi tab một địa bàn? | Chung + cổng 409 / mỗi tab (sửa lõi) | Chung mọi tab, mọi lệnh ghi gửi NC, lệch thì 409 | 01, 05, 06, 02 |
| Q2 | Cổng và cách chuyển giao | Giữ 8501 thay hẳn khi xong / chạy song song cổng mới | Giữ 8501, chạy thử ở 8502 trên máy phát triển, KHÔNG chạy song song trên cùng data/; 8510 tách hẳn | 01, 02 |
| Q3 | Giữ "sửa .py → F5 là có bản mới"? **Mâu thuẫn**: 01 đề xuất chấp nhận khởi động lại; 02 đề xuất giữ bằng vỏ ASGI dựng lại app | Giữ (vỏ ASGI) / chỉ máy phát triển / bỏ | Giữ hành vi (cách của 02), làm ở đợt cuối; trong lúc làm thì chấp nhận khởi động lại; sửa CLAUDE.md theo kết quả | 01, 02 |
| Q4 | Cho phép sửa nhóm lỗi đang có mà sửa sẽ đổi điều người dùng thấy (mục 7, nhóm A) trong đợt chuyển? Gồm: 📎 bị chặn khi tab khác đổi NC; lỗi kho hiện ra thay câu "chưa có hồ sơ"; ô D/J ngoài 1800–2100 không còn bị xóa; Đã làm giữ khai báo cũ; hết giờ 8510 thì báo bận; siet_khoa_den theo giờ máy; ↻ Tiến độ ra số mới ngay; Bước 5 K một thôn có --dot | Sửa cả nhóm / từng cái / giữ nguyên | Sửa cả nhóm, mỗi lỗi một test | 01, 03, 04, 05, 07 |
| Q5 | Hàng đợi OCR sau khi chuyển ở trang Tiếp nhận sống ở đâu? **Mâu thuẫn**: 02 giữ ở trình duyệt; 04 đưa về máy chủ | Theo tab (đóng là mất) / máy chủ / máy chủ + nút hủy | Giữ theo tab (hành vi hiện tại), nhưng hỏi người dùng vì câu trên trang đã hứa "sang Chạy bước OCR xem tiếp" | 02, 04 |
| Q6 | Trang Tiếp nhận: tự làm mới danh sách? ô "Chuyển cả hồ sơ chưa kiểm mã" tự bỏ tích sau khi chuyển? xếp hàng OCR cho mọi thôn trong ngày hay chỉ thôn vừa chuyển? thêm xác nhận trước Chuyển? | — | Tự làm mới theo dau_vet (không xóa ô đang gõ); ô tích giữ như cũ nhưng hỏi (lô sau có CHUARO_ đi luôn); mọi thôn trong ngày; không thêm xác nhận | 04 |
| Q7 | Đổi tên GCN: đọc mã thành việc nền ở máy chủ có nút Dừng? Bản gói CHI_DOI_TEN chuyển cùng đợt? | — | Việc nền + Dừng (giữ phần đã đọc); gói CHI_DOI_TEN giữ Streamlit tới khi bản Vue qua DT-29 | 04 |
| Q8 | "Chuyển sang" địa bàn đã có kèm tên/mã xã gõ khác thì ghi đè; hộp Mã xã không xóa được mã. Từ PR #129 tên có dấu được in lên đơn Word | Giữ / hỏi xác nhận khi ghi đè | Giữ hành vi, thêm câu báo rõ khi ghi đè; nhánh quản trị K gọi luu_ten_dia_ban | 01 |
| Q9 | Nhập đơn: đổi mẫu có giữ giá trị đã gõ? Đổi địa bàn khi form đang mở? | — | Giữ giá trị; đặt lại Kính gửi/Địa danh/địa chỉ thôn/loại đất theo địa bàn mới và báo | 04 |
| Q10 | Chế độ kho có nằm trong đợt đầu? | Có / làm M trước, K sau | M trước cho mọi trang, hợp đồng API chừa trường K; K phải xong trước khi đóng gói phát hành (bản gói mặc định K) | 06, 05 |
| Q11 | Bản đồ: "Xóa hẳn" xóa mọi tờ không rõ nguồn tính lại lúc bấm (kể cả tờ chép từ máy khác); Bỏ bộ không có xác nhận | Giữ / chỉ xóa phần đã thấy / thêm xác nhận | Giữ cách tính lúc bấm, gửi kèm số tờ đã thấy để máy chủ cảnh báo khi lệch; Bỏ bộ giữ không xác nhận | 06 |
| Q12 | Bảng mới giữ sắp xếp / tìm / tải CSV như st.dataframe? (Hỏi đáp có nhắc Download as CSV) | Giữ / bỏ | Giữ tải CSV + sắp xếp ở các bảng đang là st.dataframe | 07 |
| Q13 | Lỗi dựng ảnh ở Rà soát chặn cả form hay chỉ khung ảnh báo lỗi? | Dừng trang / form vẫn dùng | Giữ câu lỗi nguyên văn; mức chặn để người dùng quyết | 05 |
| Q14 | Có tiếp tục hỗ trợ bản macOS chỉ Rà soát (.command)? | Tiếp tục / bỏ | Tiếp tục tới khi người dùng chốt bỏ | 02 |
| Q15 | Mã phiên Excel trùng tiền tố `ocr_`/`ddk_`; Ép chạy lại ở OCR đơn không tự bỏ tích; Báo cáo ngày hiện việc của địa bàn khác | Giữ / sửa | Giữ cả ba, ghi vào câu hỏi mở | 03, 07 |

### 6b. Người điều phối tự quyết được (kỹ thuật)

| # | Câu hỏi | Mặc định đề xuất | Bản |
|---|---|---|---|
| T1 | Lệnh ghi cấu hình khi đang chạy việc: từ chối ở máy chủ? | Từ chối (423) + giữ khóa nút | 01 Q6, 02 |
| T2 | Kết quả đăng nhập gắn theo mã lượt của tab bấm? | Theo mã lượt | 01 Q7 |
| T3 | Chế độ kho đọc lại mỗi yêu cầu? | Đọc lại mỗi yêu cầu | 01 Q8 |
| T4 | Url cũ | Giữ (01, 02 đồng ý) | 01, 02 |
| T5 | Toast "Đã cập nhật giao diện bản mới" | Có, so `ma_ban` | 01, 02 |
| T6 | Báo sớm cho tab đứng yên | Không; chỉ báo ở lần yêu cầu kế | 01 Q2 |
| T7 | Thanh bên luôn thu gọn | Giữ (người dùng đã chốt 04/11) | 01 Q5 |
| T8 | Bản dựng Vue đặt ở đâu | Commit dưới data/templates/, thêm .gitattributes | 02 |
| T9 | Quản trị kho: một bản dựng SPA, máy chủ không gắn router quản trị trong gói phát hành | Có (02 và 07 khớp nhau) | 02, 07 |
| T10 | Ba GET có tác dụng phụ + tự chọn địa bàn đầu | Thành POST do SPA gọi (mục 4b.7) | 01, 02, 07 |
| T11 | Mốc Tiến độ | SPA POST một lần mỗi phiên trang, cùng ngày ghi đè (giữ "lần mở cuối"), ghi nguyên tử. KHÔNG dùng cờ máy chủ | 07 |
| T12 | Tạo file Báo cáo ngày | SPA POST khi co_file=false; khóa tuần tự; 409 "đã có" coi như xong | 07 |
| T13 | Sửa hai lỗi so_nen + runner.start + root của may_chu_tiep_nhan + build_argv --dot | PR riêng TRƯỚC đợt chuyển, có test | 02, 03 |
| T14 | Rào runner bỏ sót Bước 4 `--don-vi`. **Mâu thuẫn**: 02 muốn sửa trước hoặc cùng lúc; 05 muốn giữ ở lượt chuyển, sửa riêng | Sửa ở PR riêng trước đợt chuyển (cùng nhóm T13) | 02, 05 |
| T15 | Sổ: 500 dòng/trang, lọc + tìm ở máy chủ | Có | 05 |
| T16 | Chế độ máy giữ khóa mức file (mtime) cho Rà soát; Sổ thêm so gốc trong khóa | Có | 05 |
| T17 | Xóa dòng: không kiểm phien_ban; bắt buộc ID + kiểm lý do trên bảng vừa đọc | Có | 05 |
| T18 | ID dòng mới của ＋ | Đọc lại bảng sau khi ghi | 05 |
| T19 | Hỏi đáp lọc ở máy chủ (`casefold`) | Có | 07 |
| T20 | Biểu đồ Vega-Lite; kiểu số giữ như từng trang; tiêu đề "Lũy kế đơn đkđđ" giữ | Có | 07 |
| T21 | Trạng thái việc "xong" khi `_pump` kết thúc; đường dẫn kết quả lưu ở máy chủ | Có | 03 |
| T22 | Rev khi sửa mã ở Tiếp nhận | Không gửi, để cải tiến sau | 04 |
| T23 | Hết giờ 8510 | Báo bận 503, không ghi (nằm trong Q4 nếu người dùng muốn duyệt) | 04 |
| T24 | Giữ hành vi hiển thị nhỏ của Bản đồ (khung nhìn L1, kết quả L5 nhưng API trả địa bàn, Số tờ không kiểm, --to khi tải 1 file, tắt máy chủ bỏ hàng chờ, "đã xem" khi mở trang, tile Google) | Giữ hết | 06 |
| T25 | Enter trong ô chữ gửi form Rà soát; câu trạng thái ghi nền chỉ đổi khi lưu; Mở hồ sơ thành POST và báo lỗi đủ lâu | Có, kiểm trên bản chạy trước khi chốt | 05 |
| T26 | Quản trị kho giữ cổng "phải chọn địa bàn"; xác nhận dạng hộp bật; máy thành viên giữ lời nhắc | Giữ | 07 |
| T27 | Mục 8 HUONG_DAN chép tay + test khớp | Giữ | 07 |

---

## 7. Lỗi sẵn có trong code (phát hiện khi đọc mã, chưa chạy thử trừ chỗ ghi rõ)

**A. Ghi nhầm / mất dữ liệu**

| Lỗi | Bằng chứng | Độ chắc | Bản |
|---|---|---|---|
| Lưu trong hộp Thôn/Mã xã/Đã làm ghi theo `config.DIA_BAN` hiện hành, không qua chốt "đổi ở tab khác" | ui/app.py:312, 383, 418, 598; config:504–519 | vừa | 01 |
| 📎 tải hồ sơ không bị bỏ khi tab khác đổi NC, nên file vào đơn vị mới (trang Bản đồ thì có chốt) | ui/trang/chay_buoc.py:211–220; app.py:593, 335; so với 5_ban_do.py:826–832 | khá chắc | 03 |
| Hộp Đã làm lặng lẽ bỏ khai báo khi file đang khai không có trong dau_vao/excel/ | app.py:403, 418; da_lam.py:248–254, 263–267 | cao | 01 |
| dia_ban.json / thon.json đọc-sửa-ghi không khóa; JSON hỏng đọc thành rỗng rồi bị ghi đè | config.py:406–409, 515–517, 560–566; da_lam.py:232–236, 260–271 | vừa | 01 |
| bo_ban_do.json (M) ghi không nguyên tử, không khóa | config.py:806–812, 832–835; ui/core/ban_do.py:91–100 | khá chắc | 06 |
| Ô D/J có ngày ngoài 1800–2100 bị xóa ở mọi lần Lưu dòng đó | ui/core/ra_soat.py:112–113; review.py:126–129 | vừa | 05 |
| Sổ (M): apply_changes không so giá trị gốc, nên ô tab khác vừa lưu bị đè lặng lẽ | 4_so_theo_doi.py:310; tracker_io.py:184–198 | vừa | 05 |
| "Xóa dòng này" có thể xóa dòng kế (suy theo vị trí) | 3_ra_soat_ocr.py:410–422; ra_soat.py:70 | vừa | 05 |
| K: dòng không còn trên Sheet mà vẫn toast "Đã lưu"; ghi hai pha không nguyên tử | 3_ra_soat_ocr.py:547–561; bang.py:186–187; review.py:874–894 | vừa | 05 |
| so_nen tính địa bàn/bảng lúc chạy (60 s sau) chứ không lúc hẹn; giữ config cũ sau nạp lại; khóa theo mã phiên | so_nen.py:24, 34–39, 66–67, 135; nap_lai.py:26–28 | chắc | 02, 05 |
| Tính tọa độ nền ghi đè JSON hồ sơ mà Bước 4 vừa ghi (không rào, không so mtime, tên tạm cố định) | images.py:154–174; toa_do.py:365–380 | nghi ngờ / vừa | 02, 05 |
| Rào "đang chạy việc" bỏ sót Bước 4 chạy theo `--don-vi` (Lưu/Xóa không bị chặn, ghi nền không hoãn) | commands.py:239–244; 3_ra_soat_ocr.py:411, 534, 568 | cao | 02, 05 |
| Hết giờ chờ 8510 bị coi là máy chủ tắt, nên hai tiến trình cùng ghi ho_so.json / dựng gói chuyển | ui/core/tiep_nhan.py:41–42, 248–254, 269–276 | cao | 04 |
| Mỗi TN.kho() tạo KhoTam có khóa riêng, ghi thẳng từ hai luồng có thể đè da_chuyen | tiep_nhan.py:182–184; kho_tam.py:67–69 | vừa | 04 |
| Đổi tên: lỗi ghi bộ nhớ/nhật ký SAU os.rename vẫn báo "Chưa đổi tên file nào"; mất chot | doi_ten_gcn.py:628, 652–657; 11_doi_ten_gcn.py:208–212 | cao | 04 |
| Duyệt/từ chối lặp một yêu cầu địa bàn sinh yêu cầu "ma" không xử lý được | kho_ui.py:411, 419; kho.py:601–646 | vừa | 07 |
| Luồng ghi nền quy chủ đua với Bước 1 (so mtime đứng trước wb.save) | quy_chu.py:193–196; 1_process_land_data.py:684–689 | khá chắc | 06 |
| Dừng sau F5/tab khác mất dot_doc: tắt MicroStation sai bộ, dọn nhầm tờ | 5_ban_do.py:806, 898–905; xuat_ban_do.py:328–331 | chắc | 06 |
| viec_cuoi gắn đường dẫn kết quả của việc trước | chay_buoc.py:681–683 | chắc | 03 |
| Ghi mốc Tiến độ không nguyên tử | tien_do.py:619–623 | vừa | 07 |
| Nhánh quản trị K không nhớ tên có dấu, nên đơn in ra mã thư mục | app.py:465–466; 3_generate_forms.py:127 | cao | 01 |
| Mở hồ sơ: `..` lọt qua ten_thu_muc_ho_so | ingest.py:306–308 | vừa | 05 |

**B. Sập / vỡ trang / treo**

| Lỗi | Bằng chứng | Độ chắc | Bản |
|---|---|---|---|
| BaseHTTPMiddleware: tuyến ném SystemExit làm cả uvicorn thoát (mẫu của máy chủ tiếp nhận) | ung_dung.py:106; starlette base.py:144–153 | **đã thử thật** | 02 |
| xlsx hỏng / 0 byte (BadZipFile) làm vỡ trang Tiến độ và Báo cáo ngày, mọi địa bàn | 9_tien_do.py:21, 97–100; 7_bao_cao_ngay.py:36, 48, 105, 191 | cao | 07 |
| runner.start lỗi Popen: trang vỡ, nhãn mới gán cho tiến trình cũ, có thể báo "xong" giả | runner.py:71–80, 99–105; chay_buoc.py:663–673 | chắc | 02, 03 |
| Kho + (cả xã) + Bước 5 một thôn thiếu --dot, bộ chạy dừng | commands.py:154; ke_hoach.py:113–115; chay_tren_kho.py:371 | khá chắc | 03 |
| GTDD_TDP trong env làm lưu + st.rerun lặp mãi | config.py:185–186; app.py:348–352 | vừa | 01 |
| Không bắt OSError/KhoLoi/KeyError quanh luu_thon, tao_dia_ban, doi_bo, xoa_bo, xoa_to… | app.py:311–313, 449–501; 5_ban_do.py:1024–1056 | cao | 01, 06 |
| so_nen subprocess.run không timeout, cờ dang_chay bật mãi | so_nen.py:45, 95–98 | chắc | 02 |
| TimeoutExpired (UAC) không bắt khi mở tường lửa | tiep_nhan.py:81–107 | cao | 04 |
| dia_chi_thon / can_dia_ban ném SystemExit khi chưa chọn địa bàn (đang bị app.py che) | ra_soat.py:367; config.py:838–843 | cao | 04 |
| may_chu_tiep_nhan --dia-ban gọi dat_dia_ban thiếu root, bỏ qua GTDD_DATA_ROOT | may_chu_tiep_nhan.py:54 | chắc | 01, 02 |
| Luồng ghi nền quy chủ chết im với lỗi ngoài ba loại | quy_chu.py:239–251 | khá chắc | 06 |

**C. Sai hiển thị / câu chữ (rút gọn)**: lỗi kho bị nuốt thành "Đơn vị chưa có hồ sơ" (chay_buoc.py:289, 546; 03); co_ket_qua_buoc1 `_an_toan(False)` che lỗi kho (kho_ui.py:506–514; 01); K: Bước 1 lỗi nhưng thẻ báo 0/0 (5_ban_do.py:1329; 06); hộp Mã xã mở lần hai thì ô trống (app.py:373–375; 01, cao); ↻ Tiến độ chậm một lượt (9_tien_do.py:95–113; 07); lộ `type(e).__name__` (bao_cao_ngay.py:462; 07); siet_khoa_den in giờ UTC (8_quan_tri_kho.py:228; 07); hộp đỏ "Công thức lỗi" khi không có LibreOffice (bao_cao_ngay.py:594; 07); `--- đã dừng ---` không vào file log (runner.py:120–121; 03, 07); chú thích log "ở trang Bản đồ" sai (chay_buoc.py:731–735; 03, 07); 8510 trả `{detail}` cho 404/405 (ung_dung.py:81–83; 02, đã thử); .ods nhận nhưng không liệt kê (03); câu nhắc nút "Upload directories" không còn (ingest.py:639; 03); Số tờ không kiểm số nguyên nên ra lỗi argparse tiếng Anh (06); khung đỏ sai khi xoay 180° (image_viewer.py:189; 05); câu báo hàng đợi OCR biến mất sau 3 s (04); GTDD_NGUOI không được đặt (07); doc_lich gộp "chưa cài" với "lỗi" (07). Còn khoảng 15 lỗi nhỏ khác trong các file đặc tả.

---

## 8. Rủi ro lớn nhất (xếp hạng)

| # | Rủi ro | Cách giảm |
|---|---|---|
| 1 | **Rơi các chốt hiện đang "nhờ" Streamlit**: rerun bỏ cú bấm khi NC đổi, disabled khi chạy, selectbox chỉ cho chọn trong danh sách, `type=['dgn']`, tuần tự cú bấm. Hệ quả là ghi/xóa nhầm địa bàn hoặc ngoài thư mục (lỗi thật T5-101). Cả 7 bản đều nêu | Dựng ContextService + BusyGuard + IdentifierValidator ở nền móng TRƯỚC mọi trang. Mỗi endpoint ghi có test bắt buộc cho 409/423/422. Có danh sách kiểm "chốt máy chủ" khi duyệt PR |
| 2 | **Trạng thái một tiến trình** (runner, DIA_BAN, so_nen, quy_chu, kho_ui, QC._MOC): nhiều worker / --reload / chạy kèm Streamlit cũ sẽ chạy hai việc cùng lúc, lệch địa bàn, giết việc đang chạy | StartupChecks từ chối khởi động sai cấu hình; khóa file "đang chạy" trên data/; không chạy song song hai giao diện |
| 3 | **Máy chủ sập vì SystemExit / lỗi chưa bắt** (BaseHTTPMiddleware, BadZipFile, TimeoutExpired); atexit giết việc đang chạy | Middleware ASGI thuần; ErrorMapper bắt SystemExit ở lớp gọi lõi; test có tuyến ném SystemExit |
| 4 | **Lộ API localhost**: DNS rebinding, CSRF, đường dẫn tùy ý, PIN/ảnh GCN, cấp quyền Drive, chèn Markdown | Boundary middleware; no-store; SafeMarkdown; tách 8510; kiểm quyền quản trị trên từng endpoint |
| 5 | **Ghi đồng thời bị lộ ra** (ho_so.json, dia_ban/bo_ban_do.json, bộ nhớ đọc mã, JSON tọa độ, sổ, mốc) | ConfigStore khóa + nguyên tử; khóa theo vùng chờ/thư mục; so gốc trong khóa; sửa các lỗi ở mục 7A trước hoặc cùng đợt |
| 6 | **Quy tắc giá trị viết lại bằng JS, `_goc`/`sua` đi qua JSON**: mất dữ liệu âm thầm (năm trơn, NFC, date/số), đổi tên nhầm (không hoàn tác được) | Quy tắc ở máy chủ (Python cũ); ảnh chụp dòng giữ ở máy chủ; chỉ gửi ô/dòng đã chạm |
| 7 | **Test chạm data thật**: root= không tự tách, tiến trình con thiếu GTDD_DATA_ROOT, nạp lại giữa lúc pytest chạy | Fixture TestClient trên dia_ban_tam; tao_ung_dung tự kiểm root; nap_lai=False trong test |
| 8 | **Bộ test và tài liệu gắn Streamlit**: ~45–55 (01) + ~41 (03) + ~60 (06) test AppTest, test_tai_lieu_khop_ma, ~580 dòng huong_dan.py, 83 chỗ tài liệu lệch | Viết test API song song với từng trang; viết lại bộ quét nhãn cho Vue ở nền móng; cập nhật tài liệu theo từng PR (quy ước CLAUDE.md) |
| 9 | **Dừng việc theo loại** (MicroStation ngoài cây tiến trình, K đang đẩy) và việc nền hàng giờ (Đổi tên, ProcessPool spawn dưới uvicorn/Nuitka) | Móc dừng theo loại trong JobService; lưu dot_doc ở máy chủ; thử ProcessPool dưới uvicorn và bản gói sớm |
| 10 | **Đóng gói**: Nuitka chưa có tiền lệ với pydantic/APIRouter/lifespan; ba bản; bản dựng tĩnh phải nằm ngoài thư mục gói và có trong git; bộ test chạy bằng Python của máy dựng | Dựng gói thử sớm từ khung rỗng (đợt 1); bước [7] khởi động máy chủ thật bằng Python của gói |
| 11 | **Hiệu năng**: Sổ 29 nghìn dòng (~7 s), Bản đồ (~28 MB JSON, Bước 1 ~5 s), Rà soát đổi dòng | Nhớ đệm theo (file, mtime); phân trang máy chủ; ETag; đo so với bản Streamlit trước khi nhận |
| 12 | **Tên có dấu / mã xã theo máy** nay in lên đơn Word (PR #129); hai máy có thể in hai tên khác nhau | Q8; sửa nhánh K để nhớ tên |

---

## 9. Thứ tự làm đề xuất

**Đợt 0 (trước khi code, tuần tự)**
- Chốt Q1–Q15 với người dùng; điều phối chốt T1–T27 và quy ước API (mục 4b) thành một trang chung để mọi bản đặc tả sửa theo (03 đổi `thong_bao`, 07 đổi `?dia_ban=` cho lệnh ghi, 06 bỏ `/doc/dung` riêng, 01 bỏ ghi trong GET).
- PR riêng sửa lỗi lõi nhỏ, có test: build_argv --dot, runner.start, hai lỗi so_nen, rào --don-vi, root của may_chu_tiep_nhan, ConfigStore khóa + chống đọc hỏng thành rỗng.

**Đợt 1 (nền móng, phải có trước, chủ yếu tuần tự)**
- Vỏ ASGI + Boundary middleware + ErrorMapper + StartupChecks + `/api/he-thong`.
- ContextService + BusyGuard + IdentifierValidator.
- JobService + `/api/viec/*` (có móc dừng theo loại, log tăng dần).
- Hạ tầng test API (TestClient, dia_ban_tam) + bộ quét nhãn Vue mới.
- Phía SPA: ApiClient, AppShell/Sidebar/PageNav, token kiểu dáng, Toast/Alert, BlockedPageNotice, ContextChangedBanner.
- Một bản gói thử từ khung rỗng để dò rủi ro Nuitka.

**Đợt 2 (thành phần dùng chung, song song nhiều người)**
- JobPanel + LogView + ConfirmPopover; Uploader + UploadService; KhoFacade; EditableGrid + Paginator; ImageViewer + ImageService; SafeMarkdown; ô nhập chuyên dụng; Poller.

**Đợt 3 (trang, song song; chế độ máy trước)**
- Vỏ: thanh bên + bốn hộp thoại + khối Kho/đăng nhập (01).
- Chạy bước Excel rồi OCR (03).
- Sổ theo dõi rồi Rà soát OCR (05). Rà soát là phần lớn nhất (XL); BackgroundWriters đi cùng.
- Bản đồ A rồi B, C1/C2 (06).
- Tiến độ, Báo cáo ngày, Hỏi đáp (07).
- Nhập đơn (04).

**Đợt 4 (cần khung việc / việc nền đã ổn định)**
- Tiếp nhận (hàng đợi OCR, TiepNhanBridge); Đổi tên (LocalTaskService, ProcessPool); nhánh chế độ kho của 03/05/06; Quản trị kho làm cuối trong đợt này.

**Đợt 5 (làm cuối)**
- Nạp lại F5 (theo Q3); .bat/khay/launch.json; đóng gói ba bản; tài liệu (README số test, docs/, HUONG_DAN, huong_dan.py); gỡ Streamlit và test AppTest cũ; đo hiệu năng so với bản cũ.
