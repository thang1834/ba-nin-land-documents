# SMARTDOC SCANNER — KẾ HOẠCH MVP DÙNG ĐƯỢC NGAY (APP MAC, IPHONE LÀM CAMERA)

> **Trạng thái:** Chưa triển khai; mọi ca kiểm thử đang là NOT RUN. Checklist bên dưới là tiêu chuẩn nghiệm thu, không đồng nghĩa đã PASS.
>
> **Mục tiêu:** Thay CamScanner bằng một app trên MacBook. iPhone chỉ làm camera qua tính năng có sẵn của Apple, không cài app nào. Quét GCN và giấy tờ, tự đặt tên theo số seri đúng chuẩn file đang dùng, kiểm tra và xuất lô. App phát hành dạng `.dmg` và bản portable, có nút cập nhật.
>
> **Cập nhật:** 06/11/2026. Viết lại từ kế hoạch Windows (lưu tại `plan.windows.md`) sau khi khảo sát file thật trong `jobs/cds_bn`. Bản Windows 1.0.0-rc.1 không dùng lại: kiến trúc đã đổi và source không có trên máy Mac (`jobs/scan_ai`, `jobs/scan` đều trống).
>
> **Cách triển khai (người dùng chốt 06/11/2026):** làm liên tục đến khi app chạy được và cài lên máy, không dừng để hỏi. Quyết định được ghi trong `docs/decisions.md`. Ca cần phần cứng hoặc người thật không chặn việc viết code nhưng ghi NOT RUN, và chưa tag v1.0.0 khi còn NOT RUN.
>
> **Quy tắc:** Phase 0–10 đều bắt buộc. Hoàn thành từng phase, chạy kiểm thử và đạt DoD rồi mới gọi là xong phase đó. Chỉ sau Phase 10 mới gọi là bản dùng ngay. Roadmap ở cuối không thuộc MVP. Không đưa dữ liệu hồ sơ thật vào Git, fixture, log hay báo cáo; kết quả trên dữ liệu thật chỉ ghi dạng thống kê.

---

## 0. Đầu ra thực tế và quyết định sản phẩm

### 0.1. Công việc hiện tại

Khảo sát 384 PDF trong `jobs/cds_bn` (30/10–05/11/2026) bằng siêu dữ liệu, cộng hai trang mẫu xem ở độ phân giải thấp rồi xóa. Thư mục `Bản đồ` không thuộc công việc này.

- **Quy trình đang dùng:** chụp bằng CamScanner trên iPhone → xuất cả lô một lần → nén ZIP → AirDrop sang MacBook. Căn cứ: mọi PDF có producer iOS 27.0.1, PDF trong một lô được tạo trong cùng một phút, ZIP vào Mac qua `sharingd`, và 37% số trang có thêm ảnh 240×90 px (mẫu xem được là logo CamScanner).
- **Một hồ sơ** gồm hai file đặt theo số seri GCN: `AB 123456-GCN.pdf` và `AB 123456-GT.pdf` (ví dụ giả).
- **Một lô** là một buổi: thư mục `5.11.26pm` và `5.11.26pm.zip` cùng tên; ZIP phẳng, không có thư mục con.
- **Số seri:** 1–2 chữ cái (có thể là Đ) + 6–8 chữ số. Mẫu: 120 hồ sơ 2 chữ + 6 số, 63 hồ sơ 1 chữ + 6 số, 9 hồ sơ 2 chữ + 8 số. Seri nằm ở trang 1 của GCN.
- **Khối lượng:** 192 hồ sơ, 949 trang trong 9 lô; 5–42 hồ sơ mỗi lô; ngày cao nhất 05/11 có 78 hồ sơ, 354 trang, ZIP khoảng 400 MB.
- **Điểm yếu hiện tại:** logo bên thứ ba trên PDF; căn cước và GCN đi qua app bên thứ ba; gõ tên tay nên có hai kiểu tên (`-` và ` - `); 1 hồ sơ thiếu file GT mà không có gì cảnh báo.

| Thuộc tính | GCN (193 file) | GT (191 file) |
| --- | --- | --- |
| Nội dung | GCN mở phẳng, hai mặt | Thẻ căn cước phóng đầy trang |
| Số trang | 2 (192 file), 3 (1 file) | 2 (100 file), 4 (91 file) |
| Khổ trang | A4, 367 trang ngang, 20 trang dọc | A4 ngang |
| Ảnh chính | JPEG 8-bit, 9,5 MP (p10 6,9, cao nhất 12,3) | JPEG 8-bit, 2,8 MP (p10 1,7, cao nhất 5,6) |
| Mật độ trên trang | 334 DPI (p10 272, p90 372) | 181 DPI (p10 144, p90 220) |
| Ảnh chiếm trang | 94% | 90% |
| Dung lượng | 3,7 MB/file | 1,6 MB/file |
| Lớp chữ | Không | Không |

GT 4 trang được hiểu là hai người, mỗi người hai mặt thẻ; xác nhận ở Phase 0.

### 0.2. Quyết định kiến trúc

| Hướng | Điểm mạnh | Vướng | Kết luận |
| --- | --- | --- | --- |
| iPhone làm webcam, Mac xem trực tiếp | Preview trên Mac, dùng giá đỡ | Tối đa 1920×1440 (2,8 MP), thấp hơn 3 lần so với GCN hiện tại | Loại |
| Files/Notes trên iPhone, không code | Có sẵn, miễn phí, không logo | Gõ tên tay, không ghép cặp, trang chưa chắc A4 | Dự phòng khi app lỗi |
| App iPhone riêng + app Mac | Chụp được khi không có Mac | Phải cài, ký, gia hạn app iPhone; người dùng không cần | Loại theo yêu cầu người dùng |
| **App Mac + Continuity Camera → Scan Documents** | iPhone chỉ là camera, không cài gì; dùng máy quét Apple; theo Apple bản scan không lưu trên iPhone | Mac phải ở gần, cùng Apple Account, bật Wi-Fi và Bluetooth; độ phân giải chưa đo | **Chọn** |

Người dùng đã chốt thêm Camera trên bàn song song với Scan Documents (06/11/2026), xem `docs/decisions.md`; kết luận "Loại" ở trên chỉ còn đúng cho vai trò luồng chính. Số 1920×1440 đo trực tiếp bằng AVFoundation trên MacBook M3 Pro với iPhone 15 Pro Max, cho chế độ webcam. Scan Documents là luồng khác, đo ở P0-T01. Nếu thấp hơn mốc, dùng Take Photo của Continuity Camera rồi cắt và nắn trên Mac bằng Vision và Core Image.

Tình trạng trên máy này: macOS đã thấy iPhone làm camera ngoài nên hai máy đủ điều kiện kết nối.

### 0.3. Tính năng Apple dùng tối đa

| Nhu cầu | Tính năng Apple | Thay cho |
| --- | --- | --- |
| iPhone làm camera, tìm mép, tự chụp, nắn phối cảnh, nhiều trang | Continuity Camera → Scan Documents | App camera, OpenCV, overlay tự viết |
| Đưa bản quét vào app | `NSMenuItem.importFromDeviceIdentifier`, `readSelection(from:)`. Mục chỉ được AppKit mở rộng nếu có mặt lúc gán `NSApp.mainMenu` | Server, cáp, cloud |
| Dự phòng ảnh chụp | Take Photo + `VNDetectDocumentSegmentationRequest` + `CIPerspectiveCorrection` | OpenCV |
| Đọc số seri trên máy | Vision `VNRecognizeTextRequest` (macOS 27 có `vi-VT`) | Gõ tay, OCR ngoài |
| Tạo và xem PDF | Core Graphics, PDFKit | img2pdf, PDF.js |
| Giao diện, biểu tượng | SwiftUI, SF Symbols, Dark Mode | React, Tailwind, Lucide |
| Đóng gói | `xcodebuild`, `hdiutil`, `ditto`, `codesign`, `notarytool` | PyInstaller, công cụ DMG ngoài |

Không có backend, không cổng mạng, không Python/Node/OpenCV và không thư viện ngoài.

### 0.4. Luồng sử dụng

1. Mở app trên MacBook. Lô hiện tại tự có tên theo ngày và buổi, ví dụ `6.11.26am`.
2. Chọn giấy quét trước: **Quét GCN** hoặc **Quét GT trước** → camera mở trên iPhone. Có nhiều thiết bị thì chọn trong menu.
3. Quét mặt ngoài GCN trước, rồi các mặt còn lại, nhấn **Lưu** trên iPhone → PDF về Mac.
4. App đọc số seri trên trang 1 và đặt tên. Nếu chắc chắn, hiện `AB 123456`, không hỏi gì. Tên chỉ hiện sau khi nhấn Lưu vì Scan Documents trả cả lượt quét một lần.
5. App chuyển sang bước còn lại → quét → Lưu. Quét GT trước thì app mở tab GT, hồ sơ hiện Chờ GCN thay vì báo lỗi, tên chỉ có sau khi quét GCN. GT luôn dùng chung số seri của hồ sơ. Nếu người này vừa có hồ sơ khác, nhấn **Dùng GT của …** thay vì quét lại.
6. Hồ sơ hiện trong danh sách. Quay lại bước 2.
7. Hết buổi: nhấn **Xuất lô** → app ghi thư mục và ZIP đúng chuẩn.

**Dự phòng khi menu không có iPhone:** trong Finder, vào thư mục `Nhận từ iPhone`, dùng Insert from iPhone → Scan Documents. File về thư mục này tự vào app như một lần quét, và bị xóa khỏi thư mục sau khi lưu xong.

**Kiểm tra lô cũ:** kéo ZIP hoặc thư mục vào cửa sổ. App báo thiếu cặp, sai tên, số trang lạ, ảnh mờ; không sửa file nguồn.

### 0.5. Giao diện

Nguyên tắc: mỗi màn hình có một nút chính; trạng thái dùng cả biểu tượng, màu và chữ; nhãn tiếng Việt thường ngày, không dùng từ kỹ thuật; dùng control chuẩn của Apple; thao tác xóa luôn hỏi lại.

```text
┌────────────────────────────────────────────────────────────────────┐
│ [Mở lô]  [Xuất lô]  [Tải lên Drive]  [Cập nhật]                    │
├───────────┬──────────────────────────────┬─────────────────────────┤
│ Lô        │ Bước 2/2: Quét GT  [Quét]    │                         │
│ 6.11.26am │ Hồ sơ          GCN  GT       │     Xem trước PDF       │
│ 5.11.26pm │ ✓ AB 123456     2    2       │                         │
│           │ ✓ AB 123457     2    4       │                         │
│ Đã mở     │ ! AB 123458?    2    –       │                         │
│ 5.11.26am │ Cần xác nhận: 1 hồ sơ        │     Trang 1/2           │
└───────────┴──────────────────────────────┴─────────────────────────┘
```

### 0.6. Phạm vi MVP bắt buộc

- [ ] Giao diện tiếng Việt theo mục 0.5.
- [ ] Quét GCN và GT từ iPhone qua Continuity Camera; nhận đủ mọi trang.
- [ ] Tự đặt tên `<seri>-GCN.pdf`, `<seri>-GT.pdf` từ trang 1 GCN ngay khi bản quét về Mac, theo chính sách mục 1.6.
- [ ] Lô tự đặt tên theo ngày và buổi; xuất thư mục và ZIP phẳng cùng tên.
- [ ] PDF A4, ảnh giữ tỷ lệ, không logo, chất lượng không thấp hơn file hiện tại.
- [ ] Chặn seri trùng trong lô; cảnh báo thiếu GCN/GT và số trang lạ.
- [ ] Sửa tên, xoay, quét lại, xóa trang, xóa hồ sơ; không mất hồ sơ đã lưu khi app bị tắt.
- [ ] Quét GCN hoặc GT trước đều được; chuyển trang xếp nhầm giữa GCN và GT không mất file, thứ tự, độ xoay.
- [ ] Một người có nhiều GCN: dùng lại GT của hồ sơ khác, kể cả ở lô khác, không cần quét lại.
- [ ] Mở ZIP hoặc thư mục để kiểm tra lô, gồm cả ZIP cũ của CamScanner.
- [ ] Có `.dmg` và bản portable; không cần cài thêm gì.
- [ ] Có nút **Cập nhật app** theo mục 1.9.
- [ ] Có nút **Tải lên Drive** cho lô đã xuất theo mục 1.10.
- [ ] Không cần Internet để đọc seri và xuất PDF; ảnh hồ sơ chỉ rời máy khi người dùng bấm Tải lên Drive.
- [ ] Có hướng dẫn bắt đầu nhanh, xử lý sự cố và chính sách dữ liệu.

### 0.7. Ngoài MVP

App iPhone; Android; Windows; camera USB; xem trực tiếp camera trên Mac; OCR toàn văn; lớp tìm kiếm chữ trong PDF; đọc trường dữ liệu hoặc QR trên căn cước; đồng bộ iCloud; tải lên hệ thống khác ngoài thư mục Drive đã chốt; đọc file `.dgn` bản đồ; lưu lịch sử hồ sơ lâu dài.

### 0.8. Điều kiện gọi là “dùng được ngay”

- [ ] Một buổi thật từ 20 hồ sơ trở lên chạy trọn trên app, không cần CamScanner, và tốc độ không chậm hơn mốc đo được.
- [ ] Lô xuất ra có cấu trúc giống lô trong `cds_bn`: tên, số trang, A4, ZIP phẳng.
- [ ] Mọi tên trong lô đúng sau khi đối chiếu tay với GCN; ghi tỷ lệ tự đặt và số lần phải sửa.
- [ ] Chữ nhỏ trên GCN và thông tin trên thẻ đọc rõ trong PDF.
- [ ] App mở được bằng `.dmg` và bản portable trên máy đích.
- [ ] Tắt ngang app không mất hồ sơ đã lưu; xuất lỗi không mất dữ liệu.
- [ ] Không có test bắt buộc FAIL/NOT RUN/BLOCKED; không ghi PASS thay cho test phần cứng chưa làm.

---

## 1. Kiến trúc và hợp đồng triển khai

### 1.1. Stack

| Phần | Lựa chọn | Vai trò |
| --- | --- | --- |
| Ngôn ngữ, giao diện | Swift + SwiftUI + AppKit | App Mac |
| Lõi | Swift Package `SmartDocCore` | Tên, lô, nhận scan, PDF, ZIP, kiểm tra lô, đọc seri, cập nhật |
| Nhận scan | Continuity Camera | iPhone làm camera, không cài app |
| Đọc seri | Vision | Chạy trên máy, không mạng |
| PDF | Core Graphics, PDFKit | Dựng A4, xem trước |
| Lưu trữ | File + JSON manifest | Một người dùng, không cần cơ sở dữ liệu |
| Kiểm thử | Swift Testing | Lõi; camera thật kiểm thủ công |
| Nền tảng | macOS 15+, Apple Silicon | Chỉ công bố tổ hợp đã test |

Tổ hợp tham chiếu: MacBook M3 Pro 18 GB, macOS 27.2, Xcode 27.2, iPhone 15 Pro Max, iOS 27.0.1.

Giữ từ kế hoạch Windows: kỷ luật phase/DoD, trạng thái PASS/FAIL/NOT RUN, commit file nguyên tử, không mất trang đã lưu, quét lại không mất ảnh cũ, không dùng dữ liệu thật để kiểm thử tự động. Bỏ: FastAPI, React, OpenCV, PyInstaller, token local, kiểm tra Host/Origin, xử lý nhiều tab.

### 1.2. Sơ đồ luồng

```text
Quét hồ sơ mới → Continuity Camera → iPhone quét → Lưu
    → Mac nhận PDF nhiều trang → commit hồ sơ → đọc seri chạy nền
    → tự đặt tên hoặc hỏi → bước GT → hồ sơ đủ
    → Xuất lô → PDF A4 + ZIP phẳng

ZIP/thư mục cũ → giải nén an toàn → kiểm tra + đọc lại seri → báo lỗi, không sửa nguồn
```

### 1.3. Cấu trúc

```text
scan_ai/
├─ plan.md, plan.windows.md, COLLABORATION.md, CODEX_REVIEW.md
├─ Packages/SmartDocCore/
│  ├─ Sources/SmartDocCore/
│  ├─ Sources/{serial-eval,batch-check}/     # công cụ đo, chỉ in thống kê
│  └─ Tests/SmartDocCoreTests/               # chỉ dữ liệu giả
├─ App/SmartDocScanner.xcodeproj, App/macOS/
├─ scripts/{build-release,verify-release,eval-serial}.sh
├─ docs/{quick-start.vi.md,troubleshooting.vi.md,test-results.md,device-matrix.md,decisions.md}
└─ release/                                  # artifact, không commit
```

- Trạng thái ở `~/Library/Application Support/SmartDocScanner/`, log ở `~/Library/Logs/SmartDocScanner/`. Không ghi cạnh `.app`, nên bản portable chạy được từ bất kỳ thư mục nào.
- Lô xuất ra nằm ở thư mục người dùng chọn một lần, mặc định `~/Documents/SmartDoc`.

### 1.4. Mô hình dữ liệu

- Lô: `schemaVersion, id, name, createdAt, updatedAt, exportedAt, cases`.
- Hồ sơ: `id, serial, serialStatus, suggestion, gcnVersion, serialVersion, gtCopiedFrom, gcnPages, gtPages, createdAt`.
- `serialStatus = pending | auto | suggested | confirmed | missing`; chỉ `auto` và `confirmed` được coi là có tên.
- Trang: `id, file, width, height, rotation`; `file` là JPEG hoặc PDF một trang.
- Tên lô lấy theo thời điểm tạo: trước 12:00 là `am`, từ 12:00 là `pm`; ngày và tháng không có số 0 đầu; người dùng đổi được.
- Hồ sơ định danh bằng `id`; số seri chỉ là metadata cho đến lúc xuất. GCN và GT ghép theo hồ sơ, không ghép theo tên.

**Giới hạn của Scan Documents:** app chỉ nhận bản đã nắn phối cảnh, không có ảnh gốc. Chỉnh góc nằm trên màn hình iPhone trước khi lưu; sau khi lưu chỉ còn xoay hoặc quét lại.

### 1.5. Tính nhất quán và khôi phục

1. Ghi vào `staging/`, flush bằng `F_FULLFSYNC`, chuyển vào `pages/`, rồi thay `manifest.json` nguyên tử. Chỉ báo đã lưu sau bước cuối.
2. Quét lại một trang tạo file mới trước; manifest trỏ sang file mới rồi mới xóa file cũ. Lỗi giữa chừng giữ trang cũ.
3. Mở lại app: đọc manifest đã commit, dọn `staging/` và file không còn được tham chiếu. Manifest lỗi thì báo và giữ nguyên thư mục, không tự tạo rỗng. Schema mới hơn thì từ chối.
4. Ghi hồ sơ sau mỗi bước GCN và GT, nên tắt app giữa hai bước vẫn còn phần đã lưu.
5. Mọi thay đổi manifest đi qua một actor nên không mất cập nhật.
6. **Kết quả OCR cũ không ghi đè thao tác mới:** job OCR mang `id`, `gcnVersion`, `serialVersion` của hồ sơ. Chỉ áp dụng khi cả ba còn khớp và hồ sơ vẫn `pending`. Hồ sơ đã xóa không được tạo lại.
7. Hồ sơ được lưu trước, tên đến sau; OCR lỗi không đụng ảnh.
8. Xuất lô dựng file ở thư mục tạm rồi mới công bố. Xuất không xóa dữ liệu lô.
9. Nhận scan: đọc PDF trực tiếp để giữ đủ trang; không đi qua `NSImage` vì chỉ còn một trang. Giữ nguyên bản nguồn cho đến khi commit xong.
10. Giới hạn cam kết: hồ sơ đã báo lưu phải còn sau khi tắt app hoặc khởi động lại máy. Bản quét chưa về Mac có thể mất.

### 1.6. Tự đặt tên theo số seri

**Tên chuẩn** lấy theo các lô mới nhất (04–05/11): `<CHỮ> <SỐ>-GCN.pdf`, `<CHỮ> <SỐ>-GT.pdf`; chữ IN HOA, một khoảng trắng giữa chữ và số, dấu `-` không có khoảng trắng. Mẫu tên giữ trong một cấu hình để đổi được nếu nơi nhận yêu cầu khác.

**Đã đo trên 192 GCN thật có tên sẵn** (Vision trên MacBook, đọc từ PDF đã qua CamScanner):

| Cách đọc | Tự đặt | Đúng | Sai |
| --- | --- | --- | --- |
| Đọc một lần, lấy kết quả đầu tiên | 168/192 | 158 | 10 |
| 8 biến thể, 1 ứng viên, ≥2 phiếu, độ tin cậy tối đa | 146/192 | 145 | 1 |
| Như trên, chỉ tiền tố hai chữ, chỉ trang 1 | 115/192 | 115 | 0 |
| **Như trên, thêm chặn trang nội dung (quy tắc đang dùng)** | **100/192 (52%)** | **100** | **0** |

Còn lại: 62 hồ sơ điền sẵn chờ xác nhận (57 đề xuất đúng), 30 hồ sơ nhập tay. Số đọc được sẽ khác trên bản quét trực tiếp, chưa đo.

**Quét ngược trang:** nếu trang nội dung nằm đầu, trước khi chặn có 21/192 ca tự đặt sai vì trang đó có mã cùng dạng. Trang có từ 2 dấu hiệu nội dung trở lên (thửa đất, tờ bản đồ, diện tích…) không được cấp tên, kể cả đề xuất. Kết quả: nhận ra 192/192 trang nội dung, 0 tự đặt nhầm; đổi lại 16/192 bìa bị nhận nhầm và chuyển sang nhập tay.

Tám biến thể: toàn trang xuôi và ngược; vùng góc dưới phải xuôi và ngược; kênh màu đỏ xuôi và ngược; toàn trang xoay trái và phải. Kênh đỏ giúp đọc chữ tối trên bìa đỏ.

**Định nghĩa phiếu:** mỗi biến thể ảnh góp tối đa một phiếu cho một ứng viên; `topCandidates` trong cùng một lần đọc không cộng thêm phiếu. Các biến thể cùng đi từ một ảnh và một engine nên không độc lập thật sự; “2 phiếu” không có nghĩa là hai bằng chứng độc lập. Tỷ lệ tự đặt sai (false-accept) được tính riêng: số hồ sơ tự đặt sai chia cho số hồ sơ được tự đặt.

**Chính sách:**

| Trạng thái | Điều kiện | App làm gì |
| --- | --- | --- |
| Xanh, `auto` | Đạt quy tắc đang dùng | Tự đặt tên, không hỏi, hiện số seri, sửa được |
| Vàng, `suggested` | Có ứng viên nhưng chưa đạt, gồm mọi tiền tố một chữ | Điền sẵn đề xuất cạnh ảnh trang 1, một bước để xác nhận |
| Đỏ, `missing` | Không có ứng viên | Lưu dưới dạng Chưa có tên, nhập tay sau; không chặn việc chụp tiếp |

- **Không hứa đúng 100%.** Quy tắc được chọn trên chính 192 mẫu này; 0 sai trên 100 vẫn cho phép tỷ lệ sai thật tới khoảng 3%. Phải đo lại trên lô mới và ảnh chụp trực tiếp ở Phase 2.
- **Lưới an toàn:** số seri luôn hiện ngay sau khi đặt; seri trùng trong lô bị chặn; app Mac đọc lại lần hai và cảnh báo nếu khác tên file; không xuất được khi còn hồ sơ Chưa có tên.
- 8 biến thể mất khoảng 1,2 giây/file ở 6 luồng trên M3 Pro, chạy nền nên không chặn bước tiếp theo.
- GT nhận seri từ GCN cùng hồ sơ, không đọc gì trên căn cước.
- Luôn chạy đủ 8 biến thể; không dừng sớm, vì ứng viên mâu thuẫn ở biến thể cuối phải chặn được `auto`. Biến thể lỗi tính là thiếu bằng chứng và không được `auto`.
- Tiền tố một chữ không bao giờ `auto`, vì mọi ca sai đều ở nhóm này và số phiếu không tách được.
- Chỉ trang 1 (mặt ngoài GCN) cấp tên. Không tải được trang 1 hoặc không có ứng viên thì về Đỏ, không xét trang sau, vì trang nội dung có mã khác.

### 1.7. Chuẩn PDF và ZIP

- Trang A4; nội dung ngang dùng A4 ngang, nội dung dọc dùng A4 dọc.
- Ảnh giữ tỷ lệ, căn giữa, lề trắng 3 mm, không kéo méo; nền trắng. Không thêm logo hay chữ.
- Trang từ Scan Documents được giữ nguyên dữ liệu ảnh, dựng lại vào A4, không nén lại.
- **Ghi ZIP:** phương thức store, phẳng, tên UTF-8 dạng NFC, không thêm thư mục con hay `.DS_Store`.
- **Đọc ZIP:** hợp đồng riêng, nhận store và deflate để mở được ZIP cũ. Chỉ lấy file `.pdf`. Từ chối cả ZIP khi có đường dẫn thoát, symlink, entry trùng sau NFC và case folding, mã hóa, CRC sai, hoặc vượt giới hạn tính theo dữ liệu thực giải nén. Giải nén vào thư mục tạm; từ chối thì không để lại gì. Không đổi file nguồn.
- Giới hạn: 100 trang/file, 100 hồ sơ/lô; không nạp mọi ảnh vào RAM cùng lúc.

### 1.8. Dữ liệu và bảo mật

- Căn cước và GCN là dữ liệu cá nhân. Ảnh nằm trên Mac của người dùng; theo Apple bản scan không lưu trên iPhone. Quét, đặt tên, xuất không gọi mạng. PDF chỉ rời máy khi người dùng bấm Tải lên Drive và xác nhận.
- Thư mục trạng thái đặt `isExcludedFromBackup`, nên không vào Time Machine.
- Không log ảnh, số seri, tên người. Log chỉ có mã lỗi, thời gian, số lượng.
- Không đọc trường dữ liệu hay QR trên căn cước.
- Không tự xóa lô theo thời gian vì mất hồ sơ nghiêm trọng hơn. Lô đã xuất hiện nhắc xóa sau 7 ngày; xóa luôn hỏi lại.
- Việc ngừng dùng CamScanner không tự xóa dữ liệu đã nằm trong tài khoản CamScanner; kiểm tra và dọn riêng theo quy định nơi làm việc.

### 1.9. Cập nhật app

- **Tách khỏi luồng tài liệu:** chỉ chạy khi người dùng bấm, chỉ tải về, không gửi seri hay dữ liệu hồ sơ. Không tự kiểm tra ngầm.
- **Nguồn:** `latest.json` gồm `version, build, file, sha256, notes`. Mặc định là thư mục `release/` của dự án trên máy; đổi được sang HTTPS trong Cài đặt. Luôn có lựa chọn **Chọn gói cập nhật…** từ file ZIP cục bộ. Không phát hành lên Internet khi chưa được yêu cầu.
- **Xác thực:** SHA-256 chỉ phát hiện file hỏng, không chứng minh nguồn gốc. Niềm tin nằm ở chữ ký: bản mới phải cùng bundle ID, cùng Team ID, chữ ký hợp lệ, đúng kiến trúc, phiên bản mới hơn.
- **Thay app:** kiểm tra quyền ghi trước; đổi tên app cũ sang bản sao lưu, chuyển app mới vào, lỗi thì khôi phục; mở lại rồi mới xóa bản sao lưu. Không báo thành công nếu chưa thay được. Không cập nhật khi đang quét hoặc xuất.
- **Không mất dữ liệu:** dữ liệu nằm ngoài `.app`.
- **iPhone:** không có app nên không cần cập nhật.

### 1.10. Tải lên Google Drive

Người dùng yêu cầu tải lô đã xuất vào thư mục dùng chung `scan an duc` (ID `1j4ve1tBdi3_bnvCcGWVDCSLUZj7oESMw`).

- **Quy ước theo thư mục thật:** `scan an duc/<d/m>/<PDF rời>`, ví dụ `5/11/AB 123456-GCN.pdf`. Không tải ZIP. Lô `5.11.26pm` vào `5/11`; hai buổi cùng ngày chung một thư mục.
- **Thư mục ngày:** khớp theo giá trị ngày/tháng nên `02/11` và `2/11` là một. Nhiều thư mục cùng ngày thì ưu tiên của tài khoản đang dùng rồi tới thư mục cũ nhất. Chưa có thì tạo `d/m`.
- **Chống trùng:** đối chiếu với mọi file app thấy được trong các thư mục cùng ngày. Trùng tên và MD5 thì bỏ qua. Trùng tên khác MD5 thì báo xung đột, không tải, không ghi đè.
- **An toàn:** chỉ dùng GET, POST, PUT nên không sửa hay xóa file Drive. File trên máy giữ nguyên. Lô đã đổi so với bản đã xuất thì phải xuất lại; so bằng revision, không so thời gian. Không xuất lại trong lúc đang tải.
- **Mạng lỗi:** resumable upload, thử lại có giới hạn với lỗi mạng, 429, 5xx. Mất phản hồi thì hỏi trạng thái phiên, không tải lại. URL phiên ghi vào `Drive/uploads.json` để đi tiếp sau khi tắt app; phiên hết hạn thì mở phiên mới. Sau khi tải so `md5Checksum`.
- **Đăng nhập:** client Desktop, trình duyệt hệ thống, chuyển hướng về `127.0.0.1` cổng ngẫu nhiên, PKCE. Secret là tùy chọn. Refresh token nằm trong Keychain. Tạo thư mục không tự gửi lại khi mất phản hồi, mà đọc lại trước.
- **Mức quyền:** mặc định `drive.file` + Google Picker (`trigger_onepick`, `allow_folder_selection`). Tài liệu Google không nói việc chọn thư mục có cho thấy file của người khác không, nên ở mức này app chỉ cam kết so trùng với file nó thấy, và có thể tạo thêm thư mục ngày nếu không thấy thư mục của đồng nghiệp. Muốn so trùng đầy đủ thì người dùng tự chọn mức `drive` trong Cài đặt; đây là restricted scope, cho app thấy toàn bộ Drive.
- **Luôn hỏi lại:** hộp xác nhận nêu số file, tên thư mục đọc từ Drive, thư mục đích và tài khoản.

---

## 2. PHASE 0 — Cổng kỹ thuật

**Phụ thuộc:** Không.
**Đầu ra:** Biết chắc Scan Documents đạt chất lượng và app nhận được đủ trang; có mốc tốc độ.

### Công việc

- [ ] Giấy test giả: bản in mô phỏng GCN mở phẳng có seri giả và chữ nhỏ, thẻ giả.
- [ ] Bấm giờ 10 hồ sơ giả bằng CamScanner làm mốc tốc độ.
- [ ] Đo Finder → Insert from iPhone or iPad → Scan Documents: số trang và kích thước ảnh trong PDF.
- [ ] Đo app Mac nhận scan: kiểu dữ liệu trên pasteboard, scan nhiều trang có về đủ không.
- [ ] Nếu thấp hơn mốc: dùng Take Photo + cắt nắn trên Mac.
- [ ] Hỏi nơi nhận: mẫu tên, A4, PDF không còn logo CamScanner, ý nghĩa GT 4 trang.
- [x] Tạo Git, `.gitignore`, package `SmartDocCore`, project Xcode.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P0-T01 | Scan Documents GCN giả vào Finder | Đủ trang, ≥7 MP (p10 hiện tại), chữ nhỏ đọc rõ |
| P0-T02 | Scan Documents thẻ giả | ≥1,7 MP (p10 hiện tại), thông tin đọc rõ |
| P0-T03 | App Mac nhận scan thật | Nhận đủ mọi trang; ghi kiểu dữ liệu |
| P0-T04 | Build app Mac | Chạy trên máy tham chiếu |
| P0-T05 | Kiểm tra Git | Không track dữ liệu thật |
| P0-T06 | Nơi nhận xác nhận chuẩn file | Có xác nhận, hoặc ghi BLOCKED và ai quyết định |

**DoD:** P0-T01..06 PASS. P0-T01..03 và P0-T06 cần phần cứng hoặc người thật: ghi NOT RUN, không chặn việc viết code.

---

## 3. PHASE 1 — Lõi `SmartDocCore`

**Phụ thuộc:** Phase 0.
**Đầu ra:** Thư viện tên, lô, nhận scan, PDF, ZIP, kiểm tra lô; kiểm chứng trên cấu trúc file thật.

### Công việc

- [ ] Model lô/hồ sơ/trang; đọc và ghi manifest.
- [ ] Chuẩn hóa seri, sinh tên file và tên lô; đọc cả tên kiểu cũ ` - `.
- [ ] Nhận scan: PDF nhiều trang, ảnh đơn, pasteboard; cắt nắn ảnh chụp.
- [ ] Dựng PDF A4 theo mục 1.7.
- [ ] Ghi ZIP phẳng; đọc ZIP theo hợp đồng an toàn.
- [ ] Kiểm tra lô: thiếu cặp, trùng seri, sai mẫu tên, số trang lạ, không phải A4, ảnh quá thấp.
- [ ] Công cụ `serial-eval`, `batch-check` chỉ in thống kê.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P1-T01 | Đọc tên 383 file trong 9 lô thật | Tách đúng seri và loại, cả kiểu cũ |
| P1-T02 | Sinh tên | Đúng mẫu; chữ thường thành HOA; seri có Đ; từ chối seri sai dạng |
| P1-T03 | Tên lô | 08:00 ngày 6/11/2026 ra `6.11.26am`; 14:00 ra `6.11.26pm` |
| P1-T04 | PDF A4 | Đúng hướng, giữ tỷ lệ, lề 3 mm, không lớp chữ |
| P1-T05 | Ghi ZIP | Phẳng, tên tiếng Việt nguyên vẹn, `unzip -t` và `ditto` đọc được |
| P1-T06 | Đọc ZIP | Store, deflate, Đ đạt; trùng tên, `../`, symlink, CRC sai, vượt giới hạn bị từ chối và không để lại gì |
| P1-T07 | Kiểm tra 9 lô thật | Báo đúng 1 hồ sơ thiếu GT, không báo nhầm thiếu cặp |
| P1-T08 | Nhận PDF giả 2/3/4 trang | Đúng số trang, thứ tự, hướng |
| P1-T09 | Kiểm tra Git và log | Không có dữ liệu thật |

**DoD:** P1-T01..09 PASS; test lõi chạy bằng một lệnh.

---

## 4. PHASE 2 — Tự đọc số seri

**Phụ thuộc:** Phase 0–1.  
**Đầu ra:** Bộ đọc seri có số đo trên dữ liệu chưa dùng để chọn ngưỡng.

### Công việc

- [ ] Đưa 8 biến thể và quy tắc mục 1.6 vào `SmartDocCore`; luôn chạy đủ 8 biến thể, chỉ trên trang 1.
- [ ] Nhận Đ trong mẫu seri; tiền tố một chữ luôn về Vàng.
- [ ] Trả về trạng thái, ứng viên và ảnh cắt vùng seri cho bước xác nhận.
- [ ] Chạy nền, không chặn giao diện.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P2-T01 | 192 GCN có tên sẵn | ≥50% tự đặt, 0 sai |
| P2-T02 | Lô mới ≥50 hồ sơ, chưa dùng để chọn ngưỡng | 0 sai trong nhóm tự đặt; ghi tỷ lệ |
| P2-T03 | ≥30 lần quét trực tiếp seri giả qua iPhone | 0 sai trong nhóm tự đặt; ghi tỷ lệ |
| P2-T04 | GCN xoay ngược hoặc 90° | Vẫn đọc được hoặc về Vàng/Đỏ, không ra tên sai |
| P2-T05 | Không có seri trong ảnh | Trạng thái Đỏ, không tạo tên giả |
| P2-T06 | Hai ứng viên khác nhau | Trạng thái Vàng, không tự chọn |
| P2-T07 | Tắt Wi-Fi | Đọc seri vẫn chạy |
| P2-T08 | Thời gian trên Mac | p95 ≤5 giây, giao diện không đứng |
| P2-T09 | Biến thể lỗi hoặc ứng viên mâu thuẫn ở biến thể cuối | Không `auto`; kết quả không phụ thuộc thứ tự |
| P2-T10 | Bìa trắng hoặc hỏng, trang 2 có mã rõ | Không lấy mã trang 2; về Đỏ để xử lý |
| P2-T11 | Quét ngược, trang nội dung nằm đầu | Không tự đặt tên |

**DoD:** P2-T01..11 PASS. Có một ca sai trong nhóm tự đặt thì siết quy tắc và chạy lại, không hạ tiêu chí.

---

## 5. PHASE 3 — Lưu trữ an toàn

**Phụ thuộc:** Phase 0–1.
**Đầu ra:** Dịch vụ lưu lô/hồ sơ với commit nguyên tử, khôi phục và chống ghi đè.

### Công việc

- [ ] Viết luồng staging → commit theo mục 1.5 trong một actor.
- [ ] Khôi phục khi mở app; dọn file không còn được tham chiếu.
- [ ] Loại khỏi backup; báo lỗi rõ khi hết dung lượng.
- [ ] Manifest lỗi: báo rõ, giữ nguyên.
- [ ] Áp kết quả OCR có kiểm tra phiên bản.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P3-T01 | Tạo lô/hồ sơ rồi tắt app | Còn đủ dữ liệu |
| P3-T02 | Dừng ở mọi điểm giữa ghi file và manifest | Lô vẫn hợp lệ, dọn file thừa |
| P3-T03 | Hết dung lượng | Báo lỗi, không báo lưu giả, dữ liệu cũ nguyên vẹn |
| P3-T04 | Quét lại lỗi giữa chừng | Trang cũ còn nguyên |
| P3-T05 | Manifest hỏng hoặc schema mới hơn | Báo lỗi, không tự xóa |
| P3-T06 | Thuộc tính thư mục | Loại khỏi backup |
| P3-T07 | Trùng seri | Bị chặn, không mất hồ sơ cũ |
| P3-T08 | OCR cũ về sau khi sửa tên, quét lại hoặc xóa hồ sơ | Tên và ảnh mới được giữ; hồ sơ đã xóa không tạo lại |

**DoD:** P3-T01..08 PASS.

---

## 6. PHASE 4 — App Mac: quét qua iPhone

**Phụ thuộc:** Phase 0–3.
**Đầu ra:** Quét liên tục nhiều hồ sơ, tên tự có, không phải gõ.

### Công việc

- [ ] Project Xcode và cửa sổ ba vùng theo mục 0.5.
- [ ] Nút Quét hồ sơ mới: mở menu Continuity Camera, nhận scan qua `readSelection(from:)`.
- [ ] Luồng hai bước có banner rõ ràng, chọn được GCN hoặc GT trước; đọc seri chạy nền; có Bỏ qua GT.
- [ ] Chốt đích lúc mở camera: đổi lô, đổi bước hay dùng lại GT sau đó không chuyển hướng bản quét đang về.
- [ ] Chuyển một trang hoặc tất cả giữa GCN và GT, đổi chỗ hai loại; bìa đổi thì bỏ tên đọc từ bìa cũ và đọc lại.
- [ ] Thông báo tên vừa đặt kèm nút Sửa; ô xác nhận khi Vàng/Đỏ.
- [ ] Chặn seri trùng; cảnh báo GT số trang lẻ hoặc GCN khác 2 trang, không chặn.
- [ ] Hiện điều kiện khi không thấy iPhone: cùng Apple Account có xác thực hai yếu tố, bật Wi-Fi và Bluetooth, trong khoảng 10 m.
- [ ] Nhận thêm file PDF/ảnh bằng kéo thả; thư mục `Nhận từ iPhone` tự nhận file quét qua Finder.
- [ ] Đích quét (lô + hồ sơ) chốt lúc bắt đầu, không theo lô đang chọn; lưu lỗi thì giữ bản quét để thử lại.
- [ ] Dùng lại GT: chép thành file riêng, không ghi đè GT đang có; nút ở bước GT lấy hồ sơ gần nhất, có danh sách hồ sơ khác; ghi rõ nguồn và cho bỏ.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P4-T01 | Quét hồ sơ chuẩn GCN 2 + GT 2 qua iPhone | Đủ hai tài liệu, đúng tên, không gõ phím |
| P4-T02 | GCN đạt quy tắc | Không có câu hỏi nào, số seri hiện rõ |
| P4-T03 | GCN chưa đạt quy tắc | Hỏi xác nhận, sửa được |
| P4-T04 | GT 4 trang | Hồ sơ hiện GT 4 |
| P4-T05 | Seri trùng | Bị chặn, không ghi đè hồ sơ cũ |
| P4-T06 | Bỏ qua hoặc hủy bước GT | GCN còn, hồ sơ báo thiếu GT |
| P4-T07 | iPhone tắt Bluetooth, ở xa, hoặc hủy trên iPhone | Thông báo rõ, không treo, quay lại trạng thái chờ |
| P4-T08 | Không có Internet, vẫn bật Wi-Fi/Bluetooth | Ghi rõ chạy được hay không |
| P4-T09 | 10 hồ sơ giả liên tục | Không chậm hơn mốc CamScanner |
| P4-T10 | Đổi lô khi đang chờ GT rồi nhận bản quét | GT vào đúng hồ sơ ban đầu, không mất |
| P4-T11 | File vào thư mục nhận | Vào đúng bước quét, file nguồn bị xóa sau khi lưu |
| P4-T12 | Dùng lại GT của hồ sơ trước và hồ sơ ở lô khác | File riêng, đúng thứ tự và độ xoay; mỗi hồ sơ xuất GT riêng |
| P4-T13 | Xóa hồ sơ gốc, app chết giữa lúc chép, hồ sơ đích đã có GT | Bản chép còn nguyên; hồ sơ đích không dở dang; không ghi đè |
| P4-T14 | Quét GT trước rồi GCN | Một hồ sơ, tên đọc từ bìa GCN, GT dùng chung số |
| P4-T15 | Lỗi ghi khi lưu GT trước hoặc GCN bổ sung, rồi Thử lại | Không tạo hồ sơ hay trang trùng, không báo lỗi cho lượt đã lưu |
| P4-T16 | Camera trên bàn: nhận ảnh thật từ iPhone | Có preview, ảnh từ photo output, ghi kích thước thật trong nhật ký |
| P4-T17 | Chụp bìa GCN rồi GT bằng phím cách | Một hồ sơ, tên từ bìa, đủ trang đúng thứ tự |
| P4-T18 | Rút cáp giữa lúc đang dùng | Báo mất hình, trang đã lưu còn nguyên, không đổi sang camera Mac |
| P4-T19 | Giữ phím cách, gõ chữ ở cửa sổ chính | Không chụp thừa, không chụp khi đang nhập |
| P4-T20 | So đọc seri ảnh chụp thật với Scan Documents | Ghi tỷ lệ tự đặt, số đọc sai |
| P4-T21 | Thẻ nhỏ lệch khung, Cắt theo giấy bật | Cắt sát, đủ mép, hoặc giữ toàn ảnh kèm lý do |
| P4-T22 | Cắt lại và Về ảnh gốc trên trang đã lưu | Không chụp lại, trang và ảnh gốc còn nguyên khi lỗi |
| P4-T23 | Tự làm rõ với PDF thật từ Quét tài liệu | Rõ hơn, giữ nền hồng và dấu đỏ, hoặc giữ nguyên kèm lý do |
| P4-T24 | Bật tắt Làm rõ trang đã lưu, xuất PDF | File xuất đúng lựa chọn, tắt về đúng bản cũ |
| P4-T25 | Bìa dọc thật, số 2 chữ 8 số ở chân trái | Tự đặt đúng, giữ số 0 đầu; trang 2 không cấp tên |
| P4-T26 | Hai mặt GCN thật từ Quét tài liệu | Cùng khổ A4, đủ mép, xuất đúng như xem trước |
| P4-T27 | Không đọc được số seri sau khi chụp, cửa sổ tối thiểu và rộng | Sidebar, banner, thanh tên, nút và ảnh đều trong khung, ảnh vừa toàn trang, thông báo đủ chữ |
| P4-T15 | Đổi lô sau khi mở camera | Bản quét về đúng lô đã chốt |
| P4-T16 | Bản GT về muộn sau khi đã dùng lại GT | Không tạo hồ sơ mới, không trộn GT; bản quét được giữ để xử lý |
| P4-T17 | Chuyển trang, đổi chỗ GCN và GT | Giữ file, thứ tự, độ xoay; bìa đổi thì đọc lại; kết quả đọc cũ bị bỏ |

**DoD:** P4-T01..17 PASS với iPhone thật; đường nhận file giả được test tự động.

---

## 7. PHASE 5 — App Mac: danh sách, sửa và xuất lô

**Phụ thuộc:** Phase 0–4.
**Đầu ra:** Quản lý trọn một buổi và xuất đúng chuẩn.

### Công việc

- [ ] Danh sách hồ sơ có trạng thái; xem PDF; đếm hồ sơ cần xử lý.
- [ ] Sửa tên, xoay, quét lại trang, xóa trang, xóa hồ sơ.
- [ ] Danh sách các lô; tạo lô mới; đổi tên lô.
- [ ] Xuất lô: chỉ `auto` và `confirmed`; liệt kê hồ sơ còn `pending`, `suggested`, `missing`; cảnh báo thiếu GT và cho xuất có xác nhận.
- [ ] Thư mục đích đã có lô cùng tên thì hỏi lại; hiện trong Finder sau khi xong.
- [ ] Sau xuất: giữ lô, đánh dấu đã xuất, nhắc xóa sau 7 ngày.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P5-T01 | Lô 42 hồ sơ giả | Xuất đủ 84 file, đúng tên |
| P5-T02 | Xoay và quét lại rồi xuất | PDF phản ánh thao tác cuối |
| P5-T03 | Đổi tên hồ sơ | Cả GCN và GT đổi theo |
| P5-T04 | Còn hồ sơ `suggested`, `missing`, `pending` | Không xuất được, chỉ rõ hồ sơ nào |
| P5-T05 | Tên ZIP và thư mục | Trùng tên lô, ZIP phẳng, `unzip -t` đạt |
| P5-T06 | Tắt app khi đang xuất | Không mất dữ liệu, xuất lại được |
| P5-T07 | Thư mục đích đã có lô cùng tên | Hỏi lại, không ghi đè im lặng |
| P5-T08 | Xóa lô | Hỏi lại; file đã xuất không bị ảnh hưởng |
| P5-T09 | Lệnh ở thanh bên, rộng 170–200 pt, chiều cao tối thiểu | Đủ nút, không cắt chữ, không cuộn theo danh sách, toolbar không có », vẫn mở lại được thanh bên |
| P5-T10 | Nhập dữ liệu cũ từ thư mục lô hoặc thư mục cha, có ZIP và PDF rời | Bản sao riêng mở được khi mất nguồn, nhập lại không nhân bản hay ghi đè, báo số liệu, lỗi và thiếu dung lượng không để lại lô dở |

**DoD:** P5-T01..10 PASS.

---

## 8. PHASE 6 — App Mac: mở và kiểm tra lô

**Phụ thuộc:** Phase 0–2.
**Đầu ra:** Mở lô cũ hoặc ZIP, chỉ rõ lỗi, không sửa nguồn.

### Công việc

- [ ] Kéo thả ZIP/thư mục; nút Mở; nhiều lô đã mở trong thanh bên.
- [ ] Bảng hồ sơ: GCN, GT, trạng thái; dòng tổng hợp lỗi.
- [ ] Xem PDF bằng PDFKit; phím mũi tên chuyển hồ sơ.
- [ ] Đọc lại seri trên trang 1 GCN và cảnh báo nếu khác tên file; đây chỉ là cảnh báo.
- [ ] Hiện trong Finder; mở bằng Preview.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P6-T01 | Mở ZIP deflate kiểu cũ | Hiện đủ hồ sơ, không cần giải nén tay |
| P6-T02 | Mở 9 lô thật trong `cds_bn` | Báo đúng 1 hồ sơ thiếu GT; dữ liệu nguồn không đổi |
| P6-T03 | Đọc lại seri trên 192 GCN | Mọi khác biệt hiện là cảnh báo; ghi số cảnh báo |
| P6-T04 | ZIP độc hại hoặc hỏng | Báo lỗi rõ, không crash, không để lại file |
| P6-T05 | Giao diện | Người chưa dùng tìm được Mở, cảnh báo, Xuất lô không cần hướng dẫn |

**DoD:** P6-T01..05 PASS.

---

## 9. PHASE 7 — Cập nhật app

**Phụ thuộc:** Phase 0–1.
**Đầu ra:** Nút Cập nhật an toàn theo mục 1.9.

### Công việc

- [ ] Đọc `latest.json`, so phiên bản, hiện ghi chú, xác nhận.
- [ ] Tải về hoặc chọn gói cục bộ; kiểm SHA-256; giải nén vào thư mục tạm.
- [ ] Xác thực bundle ID, Team ID, chữ ký, kiến trúc, phiên bản.
- [ ] Thay app có khôi phục khi lỗi; mở lại; xóa bản sao lưu.
- [ ] Chặn khi đang quét, xuất hoặc còn bản quét chưa lưu; trong lúc cập nhật không mở lượt quét mới; kiểm tra lại ngay trước khi thay app; báo khi không có quyền ghi hoặc đang chạy từ ổ chỉ đọc.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P7-T01 | Có bản mới | Thay app, mở lại đúng phiên bản, lô cũ còn nguyên |
| P7-T02 | SHA-256 sai, gói hỏng | Từ chối, bản cũ vẫn chạy |
| P7-T03 | Sai bundle ID, sai Team ID, chữ ký hỏng, sai kiến trúc | Từ chối |
| P7-T04 | `file` trong `latest.json` có `..` hoặc URL lạ | Từ chối |
| P7-T05 | Không có bản mới, mất nguồn cập nhật | Báo rõ, không làm gì thêm |
| P7-T06 | Không có quyền ghi, ổ chỉ đọc | Báo rõ, không báo thành công |
| P7-T07 | Đang xuất lô | Không cho cập nhật |
| P7-T08 | Lỗi khi thay app | Khôi phục bản cũ |

**DoD:** P7-T01..08 PASS.

---

## 9A. PHASE 7A — Tải lô lên Google Drive

**Phụ thuộc:** Phase 0–1 và Phase 5.
**Đầu ra:** Nút Tải lên Drive theo mục 1.10.

### Công việc

- [ ] Lõi: OAuth PKCE, Keychain, Drive API, resumable upload, chống trùng, nhật ký phiên.
- [ ] App: đăng nhập, cài đặt, xác nhận, tiến độ, dừng, kết quả, thử lại.
- [ ] Người dùng tạo OAuth client và dán Client ID vào Cài đặt.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P7A-T01 | Máy chủ giả: tạo và dùng lại thư mục ngày, `02/11` khớp `2/11` | Đúng thư mục, không tạo trùng |
| P7A-T02 | Máy chủ giả: trùng nội dung, trùng tên khác nội dung | Bỏ qua, hoặc báo xung đột và không tải |
| P7A-T03 | Máy chủ giả: rớt mạng, mất phản hồi, 429, 503, phiên hết hạn, tắt app giữa chừng | Không tải trùng, không gửi lại phần đã có |
| P7A-T04 | Máy chủ giả: token hết hạn, bị thu hồi, không có quyền ghi, hết dung lượng | Xử lý đúng, thông báo rõ |
| P7A-T05 | Chỉ dùng GET, POST, PUT; file trên máy không đổi | Không có DELETE, PATCH |
| P7A-T06 | Đăng nhập Google thật, chọn thư mục qua Picker | Lấy được token, hiện đúng tài khoản và thư mục |
| P7A-T07 | Tải file giả vào thư mục TEST trên Drive thật | Đúng thư mục, MD5 khớp, chạy lại không trùng; ghi rõ `drive.file` thấy được file của người khác không |
| P7A-T08 | Tải một lô thật | Người dùng xác nhận trên Drive |
| P7A-T09 | Chọn hoặc đổi thư mục | Lô và revision chốt lúc bấm; hủy, lỗi hay khác tài khoản không gửi và không đổi gì |
| P7A-T10 | Tải trực tiếp vào thư mục chọn | Parent đúng ID đã xác nhận, không tạo thư mục con, so trùng và tiếp tục tải theo đúng parent |
| P7A-T11 | Một lần bấm trên lô chưa xuất, lô vừa sửa, bấm lại, Thử lại | Gửi không cần Xuất lô, cùng revision đúng byte cũ, không đánh dấu đã xuất |
| P7A-T12 | Chưa chọn thư mục, đích mất quyền, đổi tài khoản | Không gửi vào thư mục chưa chọn hay của tài khoản khác; chọn xong đi tiếp, Hủy là dừng |

**DoD:** P7A-T01..12 PASS.

---

## 10. PHASE 8 — Chất lượng, hiệu năng và độ bền

**Phụ thuộc:** Phase 0–7.
**Đầu ra:** Bản đủ ổn định cho một buổi làm việc thật.

### Công việc

- [ ] Đo các mục tiêu ở mục 14.2 trên máy tham chiếu.
- [ ] Tối ưu bộ nhớ khi dựng PDF và ZIP lớn.
- [ ] Hoàn thiện lỗi hết dung lượng, thiếu quyền ghi.
- [ ] Rà VoiceOver cơ bản, Dark Mode, nhãn tiếng Việt.
- [ ] Rà code: luồng tài liệu không gọi mạng, không log dữ liệu nhạy cảm.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P8-T01 | 42 hồ sơ, 192 trang giả liên tục | Không crash, đạt mốc thời gian |
| P8-T02 | Hai lô liền nhau, tổng 78 hồ sơ | Không tăng bộ nhớ bất thường |
| P8-T03 | Xuất 200 trang | ≤60 giây, có tiến độ, giao diện không đứng |
| P8-T04 | Ánh sáng yếu, lóa, bóng tay | Có cách quét lại; không hứa khôi phục chữ |
| P8-T05 | Tắt Internet | Đọc seri, xuất ZIP đều chạy |
| P8-T06 | Rà mạng và log | Chỉ updater và Tải lên Drive có kết nối, log không có dữ liệu nhạy cảm |
| P8-T07 | Giao diện | Dark Mode, 1440×900 điểm không vỡ bố cục |

**DoD:** P8-T01..07 PASS; không còn lỗi mất dữ liệu hoặc sai tên.

---

## 11. PHASE 9 — Đóng gói và nghiệm thu với công việc thật

**Phụ thuộc:** Phase 0–8.
**Đầu ra:** `.dmg`, bản portable, app đã cài, bằng chứng trên một buổi thật.

### Công việc

- [ ] `build-release.sh` archive app, tạo `SmartDocScanner-<version>-macos-arm64.dmg` bằng `hdiutil` có lối tắt Applications và `...-portable.zip` bằng `ditto`; xuất SHA-256 và `latest.json`.
- [ ] `verify-release.sh` kiểm chữ ký, kiến trúc, nội dung gói.
- [ ] Mức ký: dùng trên máy này thì ký Apple Development, file không có quarantine nên Gatekeeper không chặn. Dùng trên máy khác cần Developer ID, hardened runtime, notarize và staple; chưa có thì người nhận phải vào System Settings → Privacy & Security → Open Anyway. Không hướng dẫn tắt Gatekeeper.
- [ ] Cài vào `/Applications`.
- [ ] Chạy một buổi thật song song với CamScanner; dữ liệu thật chỉ nằm trên máy, báo cáo chỉ ghi thống kê.

### Kiểm thử

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P9-T01 | `.dmg` | Mở, kéo vào Applications, chạy được |
| P9-T02 | Bản portable | Giải nén ở Desktop hoặc USB, chạy không cần cài, không ghi cạnh `.app` |
| P9-T03 | Máy hoặc tài khoản macOS khác | Mở được theo đúng mức ký; ghi rõ thao tác cần thiết |
| P9-T04 | Chữ ký | `verify-release.sh` đạt đúng mức ký |
| P9-T05 | Buổi thật ≥20 hồ sơ | Chạy trọn không cần CamScanner; ghi tỷ lệ tự đặt, số lần sửa, thời gian |
| P9-T06 | Đối chiếu tên | 100% tên đúng sau kiểm tra tay; mọi lỗi tự đặt được ghi và sửa quy tắc |
| P9-T07 | So với lô CamScanner | Chữ rõ tương đương hoặc hơn, dung lượng cùng cỡ |
| P9-T08 | Nơi nhận nhận lô | Nơi nhận chấp nhận file |
| P9-T09 | Người dùng theo quick-start | Tự làm xong, không cần trợ giúp bằng lệnh |

**DoD:** P9-T01..09 PASS trên artifact cụ thể; ghi checksum, thiết bị, người test.

---

## 12. PHASE 10 — Chốt MVP 1.0 và bàn giao

**Phụ thuộc:** Phase 0–9.  
**Đầu ra:** Bộ phát hành và hướng dẫn đầy đủ.

### Công việc

- [ ] Tổng hợp DoD và regression; mọi test bắt buộc PASS.
- [ ] Gói cuối phải đúng artifact đã nghiệm thu; build lại thì đổi checksum và kiểm tra lại.
- [ ] Chuẩn bị `.dmg`, bản portable, `latest.json`, `SHA256SUMS.txt`, `RELEASE-NOTES.vi.md`.
- [ ] Kèm quick-start, xử lý sự cố, chính sách dữ liệu; mở được khi không có mạng.
- [ ] Công bố thiết bị đã test, tỷ lệ tự đặt tên đo được và giới hạn còn lại.
- [ ] Kiểm tra gói không có dữ liệu thật hay credentials; tag v1.0.0 sau khi lưu báo cáo.

### Kiểm thử bàn giao

| ID | Ca kiểm thử | Đạt khi |
| --- | --- | --- |
| P10-T01 | Đối chiếu phase và regression | Mọi test bắt buộc PASS, không còn NOT RUN |
| P10-T02 | Checksum | Trùng artifact đã nghiệm thu |
| P10-T03 | Nội dung gói | Không có dữ liệu thật/secret |
| P10-T04 | Tài liệu offline | Đủ hướng dẫn cài, chụp, sửa tên, chuyển, xuất, xử lý lỗi |
| P10-T05 | Nút cập nhật | Bản bàn giao cập nhật được lên bản thử |

**DoD cuối:** P10-T01..05 PASS. Người dùng quét hồ sơ từ MacBook với iPhone làm camera, tên tự có, xuất đúng chuẩn file đang dùng.

---

## 13. Tổng hợp phase

| Phase | Kết quả | Điều kiện chuyển tiếp |
| --- | --- | --- |
| 0 | Cổng kỹ thuật | Scan Documents đạt mốc chất lượng |
| 1 | Lõi | Tên, nhận scan, PDF, ZIP, kiểm tra lô đúng |
| 2 | Tự đọc seri | 0 sai trong nhóm tự đặt trên dữ liệu mới |
| 3 | Lưu trữ | Commit, khôi phục, chống ghi đè PASS |
| 4 | Quét qua iPhone | Hồ sơ đủ, tên tự có, không chậm hơn mốc |
| 5 | Danh sách, xuất | Lô 42 hồ sơ đạt |
| 6 | Mở, kiểm tra lô | Mở lô thật và báo đúng lỗi |
| 7 | Cập nhật app | Cập nhật an toàn, lỗi không hỏng app |
| 7A | Tải lên Drive | Đúng thư mục, không trùng, không ghi đè |
| 8 | Độ ổn định | Hiệu năng, không mạng PASS |
| 9 | Đóng gói, buổi thật | `.dmg`, portable, buổi thật PASS |
| 10 | Bàn giao | Gói, checksum, tài liệu khớp |

- Code không phụ thuộc phần cứng làm liên tục. Ca cần iPhone thật, người thật hoặc Windows Explorer ghi NOT RUN/BLOCKED, không ghi PASS.
- Chỉ hoàn thành task khi build/test PASS, nhánh lỗi được xử lý và kết quả được ghi lại.
- Không đánh dấu [x] vì đã viết code; phải có bằng chứng thực thi.
- Trạng thái hợp lệ: PASS, FAIL, NOT RUN, BLOCKED; ghi nguyên nhân khi thiếu thiết bị hoặc quyền.
- Code đổi sau nghiệm thu phải chạy lại test liên quan; artifact đổi phải có checksum mới.

---

## 14. Dữ liệu kiểm thử, hiệu năng và regression

### 14.1. Dữ liệu

- **Dữ liệu giả, được commit:** ảnh GCN và thẻ giả ở nhiều độ phân giải, gồm bản dưới 2 MP; đủ ba dạng seri và có chữ Đ; ảnh hỏng, ảnh không có seri.
- **Dữ liệu thật trong `cds_bn`:** chỉ đọc, chỉ chạy trên máy, không copy vào repo, chỉ ghi thống kê.
- **Tên file thật là nhãn đúng** cho 192 GCN, nhưng có thể chính nó gõ sai; khác biệt phải xem tay trước khi kết luận OCR sai.
- Đường nhận file PDF/ảnh bằng kéo thả dùng cho kiểm thử tự động; không thay thế test iPhone thật.

### 14.2. Mục tiêu hiệu năng

Máy tham chiếu ở mục 1.1. Ngưỡng dưới đây là mục tiêu nghiệm thu, chưa phải kết quả đã đo.

| Tác vụ | Mục tiêu ban đầu |
| --- | --- |
| Một hồ sơ GCN 2 + GT 2, nhấn đến lưu | Không chậm hơn mốc CamScanner |
| Đọc seri một GCN trên Mac | p95 ≤5 giây, chạy nền |
| Tự đặt tên, không hỏi | ≥50% hồ sơ, 0 sai |
| Lưu một trang | p95 ≤1 giây |
| Xuất lô 200 trang | ≤60 giây |
| Mở lô 84 file | ≤5 giây, đọc lại seri chạy nền |
| Dung lượng một ngày cao điểm | Khoảng 400 MB, giống hiện tại |

Đo tối thiểu 30 lần cho p95 và ba lần cho mỗi ca xuất. Không đạt thì xử lý hoặc công bố giới hạn; không âm thầm hạ chuẩn.

### 14.3. Lệnh kiểm thử

Chỉ dành cho người phát triển; người dùng cuối không cần Terminal.

```bash
swift test --package-path Packages/SmartDocCore
```

```bash
./scripts/eval-serial.sh ~/Documents/jobs/cds_bn
```

```bash
./scripts/build-release.sh
```

```bash
./scripts/verify-release.sh
```

### 14.4. Regression bắt buộc trước bàn giao

- [ ] Test lõi về tên, lô, PDF, ZIP, kiểm tra lô PASS.
- [ ] Đánh giá seri trên 192 GCN: 0 sai trong nhóm tự đặt.
- [ ] Hành trình quét: quét, tự đặt tên, sửa, quét lại, xuất PASS.
- [ ] Hành trình kiểm tra: mở lô, phát hiện lỗi PASS.
- [ ] Cập nhật app: hợp lệ, gói xấu, lỗi giữa chừng PASS.
- [ ] Tải lên Drive: mạng lỗi, trùng, xung đột, hết phiên PASS; không ghi đè file Drive.
- [ ] Tắt app, hết dung lượng, xuất lỗi không mất dữ liệu.
- [ ] Không Internet: quét, đọc seri, xuất PASS.
- [ ] Không có dữ liệu thật trong source, log, artifact, báo cáo.
- [ ] Artifact nghiệm thu và artifact cuối cùng checksum.

---

## 15. Mẫu nhật ký kiểm thử

Lưu trong `docs/test-results.md`; ma trận thiết bị trong `docs/device-matrix.md`.

```text
Phase:
Ngày kiểm thử:
Commit:
Artifact/version/SHA-256 (nếu có):
iPhone/iOS:
Mac/macOS/Xcode:
Cách kết nối iPhone:
Mức ký (máy này / Developer ID):
ID test và trạng thái PASS/FAIL/NOT RUN/BLOCKED:
Lệnh tự động và kết quả:
Kiểm thử tay: người làm, loại dữ liệu (giả/thật), kết quả:
Tỷ lệ tự đặt tên / đúng / sai / phải sửa:
Chỉ số thời gian/RAM/pin:
Lỗi còn lại và mức độ:
DoD: PASS/FAIL:
Được chuyển phase tiếp theo: Có/Không:
```

Không ghi số seri, tên người, số căn cước hay ảnh nhạy cảm trong nhật ký.

---

## 16. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý đã chốt |
| --- | --- |
| Scan Documents cho ảnh thấp hơn GCN hiện tại | Đo ở P0-T01; chuyển sang Take Photo + cắt nắn trên Mac |
| App chỉ nhận được một trang | Đọc PDF trực tiếp, không qua `NSImage`; test 2/3/4 trang; đo thật ở P0-T03 |
| Tự đặt sai tên mà không ai biết | Quy tắc chặt, hiện số seri ngay, chặn trùng, đo trên dữ liệu mới |
| Tỷ lệ tự đặt trên bản quét trực tiếp khác số đã đo | Số 52% đo trên PDF đã qua CamScanner; đo lại ở P2-T03, không công bố trước |
| Tiền tố một chữ cái đọc kém | Không bao giờ tự đặt, luôn về Vàng để xác nhận |
| Quét ngược thứ tự trang | Chỉ trang 1 cấp tên; hướng dẫn quét mặt ngoài trước; đo ở P2-T11 |
| Cách đăng ký mục Continuity Camera đổi theo macOS | Dựa vào hành vi đã đo; dự phòng bằng thư mục `Nhận từ iPhone` qua Finder; nhật ký `continuity.log` |
| Kết quả OCR cũ ghi đè thao tác mới | Kiểm tra phiên bản và trạng thái trước khi áp |
| Không có ảnh gốc từ Scan Documents | Chỉnh góc trên iPhone trước khi lưu; sau đó quét lại |
| Nơi nhận yêu cầu đúng dạng cũ | Hỏi ở P0-T06; mẫu tên để trong cấu hình |
| Mac không thấy iPhone | Hướng dẫn điều kiện kết nối; dự phòng bằng Files/Notes rồi kéo PDF vào app |
| ZIP độc hại hoặc hỏng | Hợp đồng đọc riêng, từ chối cả ZIP, không để lại file |
| Gói cập nhật giả | Xác thực bằng chữ ký, không chỉ checksum |
| Tải nhầm chỗ hoặc ghi đè file đồng nghiệp | Thư mục đích hiện trong hộp xác nhận; chỉ tạo mới, không sửa, không xóa |
| Hai người tải cùng hồ sơ | So tên và MD5 trên mọi thư mục cùng ngày; khác nội dung thì báo xung đột |
| OAuth ở trạng thái Testing, token hết hạn sau 7 ngày | Publish ứng dụng; app báo đăng nhập lại khi token hết hạn |
| Mở `.dmg` trên máy khác bị Gatekeeper chặn | Cần Developer ID nếu phát hành cho người khác |
| Lộ dữ liệu cá nhân | Luồng tài liệu không mạng, không backup, không log; giữ quy tắc dữ liệu thật |

---

## 17. Roadmap sau MVP

Chỉ làm khi có yêu cầu tiếp theo; không phải điều kiện hoàn thành MVP.

- **App iPhone riêng:** chỉ khi cần quét lúc không có Mac; phải cài và ký.
- **OCR thêm trường trên GCN:** chỉ khi nơi nhận cần; phải xem lại phạm vi dữ liệu cá nhân.
- **`RecognizeDocumentsRequest`:** thử nếu cần cấu trúc tài liệu; yêu cầu macOS 26 trở lên.
- **Phân phối cho đồng nghiệp:** cần Developer ID và quy định dữ liệu.
- **Tải trực tiếp lên hệ thống nơi nhận:** scope riêng.

---

## 18. Tài liệu chính thức để triển khai

- [Vision VNRecognizeTextRequest](https://developer.apple.com/documentation/vision/vnrecognizetextrequest)
- [Vision VNDetectDocumentSegmentationRequest](https://developer.apple.com/documentation/vision/vndetectdocumentsegmentationrequest)
- [Supporting Continuity Camera in Your Mac App](https://developer.apple.com/documentation/appkit/supporting-continuity-camera-in-your-mac-app)
- [Apple: Scan documents from iPhone on Mac](https://support.apple.com/en-us/102332)
- [Apple: Insert sketches, photos, and scans on Mac](https://support.apple.com/guide/mac-help/insert-sketches-photos-scans-iphone-ipad-mchl9aebdc99/mac)
- [Apple: Continuity features and requirements](https://support.apple.com/en-us/108046)
- [Notarizing macOS software before distribution](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)

**Mốc cuối:** Chỉ đóng Phase 10 khi đã làm xong một buổi thật: quét từ MacBook với iPhone làm camera → tên tự có → kiểm tra → xuất đúng chuẩn, và nơi nhận chấp nhận file.
