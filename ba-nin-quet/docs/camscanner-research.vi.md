# CamScanner làm gì, và SmartDoc nên học gì

Ngày 07/11/2026. Mục đích: hiểu CamScanner đủ sâu để biết phần nào đáng đưa vào Camera trên bàn của SmartDoc, phần nào không, và theo thứ tự nào. CamScanner không công bố thuật toán; phần kỹ thuật dưới đây lấy từ các SDK quét tài liệu mở tài liệu (Dynamsoft, scannerpro), bài kỹ thuật của Readdle (Scanner Pro) và docutain, cộng với quan sát trực tiếp app CamScanner trên iPhone của người dùng.

## 1. Vòng quét của CamScanner nhìn từ người dùng

Quan sát trên iPhone (ảnh chụp màn hình 07/11/2026) và tài liệu công khai:

1. **Màn chụp:** khung xanh bám theo tờ giấy ngay trên hình live; chọn **Single / Batch**; nút HD (chụp ở độ phân giải gốc của camera); thanh chế độ Scan / ID Cards / Book… Ở chế độ Batch có **tự chụp**: app chờ giấy đứng yên rồi tự bấm, người dùng chỉ lật trang. Nhược điểm được chính hướng dẫn của họ thừa nhận: tờ không đổi có thể bị chụp lại, phải kéo tờ cũ ra khỏi khung hoặc chuyển sang thủ công.
2. **Màn sau khi chụp:** ảnh đã cắt và nắn phẳng; dải bộ lọc **No Handwriting · Lighten · Enhance · Eco · Grayscale** (và B&W); nút **Compare** xem trước/sau; thanh nút **Retake · Left · Crop · Extract Text · Sign · ✓**.
3. **Chế độ đặc biệt:** *ID Card Mode* chụp mặt trước rồi mặt sau trong cùng một lượt (trang ghép hai mặt); *Book Mode* tách trang đôi, nắn cong, giảm bóng gáy; *Turn Page to Auto Capture* (iOS, 08/2025) nhận ra tay lật trang bằng học sâu, chờ trang "ổn định, không bị che, rõ" rồi mới chụp để tránh ảnh mờ, trang trùng và ngón tay che chữ; *Mega Scan* ghép nhiều khung thành ảnh 4K cho vật lớn.
4. **Lời khuyên của họ cho ảnh đẹp:** giấy phẳng, camera thẳng trên giấy, thấy đủ bốn mép, không ngón tay, sáng đều, không chói lên chữ, phóng to kiểm tra trước khi lưu.

Nguồn: [dev.camscanner.com](https://dev.camscanner.com/) (API nhận mép và bỏ nền, năm chế độ làm rõ), [blog CamScanner về ID Card Mode](https://blog.camscanner.com/?p=561), [thông cáo Turn Page to Auto Capture](https://www.prnewswire.com/news-releases/camscanner-introduces-turn-page-to-auto-capture-feature-for-effortless-document-digitization-302541705.html), [tổng kết 2025](https://www.prnewswire.com/news-releases/camscanner-releases-2025-annual-summary-highlighting-breakthrough-innovation-and-a-global-user-base-exceeding-300-million-302646286.html), [App Store](https://apps.apple.com/ai/app/camscanner-pdf-scanner-app/id388627783), [bài 2012 về các chế độ Gray / High enhance / B&W](https://pocketables.com/2012/08/camscanner-for-android-update-adds-awesome-bw-document-mode.html).

## 2. Bên trong các mảnh ấy được làm thế nào (theo nguồn mở tài liệu)

### 2.1 Tự chụp khi giấy đứng yên

- **Dynamsoft** ([bài hướng dẫn](https://www.dynamsoft.com/codepool/build-android-document-scanner-app-dynamsoft-capture-vision.html)): so tứ giác giữa hai khung liên tiếp bằng IoU ≥ 0,85 và chênh diện tích ≤ 15 %; đủ 3 khung liên tiếp ổn định thì chụp; sau khi chụp nghỉ 1,5 s và đặt lại bộ đếm. Chỉ nhận tứ giác đã qua kiểm chéo nhiều khung. Không có kiểm mờ.
- **scannerpro SDK** ([AutoCaptureStateMachine](https://pub.dev/documentation/scannerpro/3.0.0/core_engine_auto_capture_state_machine/AutoCaptureStateMachine-class.html)): máy trạng thái idle → detecting → stabilizing → captured. Cổng theo thứ tự: có tứ giác hợp lệ → **độ nét** bằng phương sai Laplacian ≥ 75 (×0,6 khi thiếu sáng) → **độ phủ** ≥ 15 % khung ("Move closer") → **chói** ≤ 5 % (chỉ trừ điểm, không đặt lại) → **ổn định**: góc dời ≤ 15 px giữa hai khung, 5 khung liên tiếp; khung lệch trừ 1 thay vì đặt lại, để tay run nhẹ không làm đếm lại từ đầu.
- **CamScanner** chỉ nói: chụp khi trang "ổn định, không bị che, rõ"; dùng học sâu để nhận tay lật trang.

### 2.2 Bỏ bóng, cân sáng, "Magic Color"

- **docutain** ([bài về bộ lọc](https://sdk.docutain.com/blogartikel/scanner-filter)): mô hình Retinex N = R·I. Giấy coi là nền đồng nhất; bỏ chữ (lọc thông thấp, lọc trung vị theo cỡ chữ, lọc phân vị cao hay giãn hình thái) để ước lượng nền N_BG; kết quả R = (M / N_BG)·N với M là màu giấy mong muốn (trắng, hoặc ước lượng từ nền). Vùng hình ảnh thì tách nền rồi nội suy (Telea).
- **Readdle, Scanner Pro** ([bài kỹ thuật](https://readdle.com/blog/scanner-pro-shadow)): bỏ cân bằng histogram và Retinex thuần vì phá chi tiết; giả định bề mặt Lambert, ước lượng nền sáng mượt B(x, y) theo kiểu **thô-đến-mịn** (bắt đầu 32×32, nâng dần, bỏ qua vùng đã hội tụ, có bước kiểm lệch giữa các mức để tránh viền quanh chữ), chạy trên Metal, từ 10 s xuống ~400 ms cho ảnh 12 MP. Quan trọng nhất: **bỏ bóng triệt để chỉ dùng cho đen trắng**, vì với ảnh màu nó làm bạc logo, dấu, ảnh chân dung nằm trong bóng; bản màu dùng biến thể nhẹ, có mô-đun tìm vùng đậm màu để không cân mạnh lên đó. Họ chấp nhận để lại một phần bóng để giữ màu.
- Các bằng sáng chế cũ (Xerox [US6806980](https://patents.google.com/patent/US6806980), [US5278674](https://patents.google.com/patent/US5278674)) và [ScannerNet (BMVC 2022)](https://bmvc2022.mpi-inf.mpg.de/345) cùng hướng: ước lượng bản đồ bóng từ tỷ số nền cục bộ / nền toàn cục, rồi chia ra.

Kết luận cho SmartDoc: "Magic Color" về bản chất là *chia ảnh cho nền sáng ước lượng rồi kéo tương phản*, phần khó là bảo vệ màu. `ImageEnhancer` của SmartDoc đã đi đúng hướng ấy ở mức vừa: đường cong sáng tính từ chính trang, bù sáng theo vùng (mức giấy từng ô làm mượt mạnh, chỉ theo bóng rộng, chỉ làm sáng), nâng sáng toàn trang `color2`, làm nét nhẹ. Cái thiếu so với Readdle là ước lượng nền thô-đến-mịn và bảo vệ vùng đậm màu; cái không nên thiếu là nguyên tắc **giữ màu hơn phẳng nền**, vì GCN và căn cước có dấu đỏ, hoa văn, ảnh chân dung và bản xuất phải là màu như chuẩn `cds_bn`.

### 2.3 Các mảnh khác

- **Nhận mép, nắn phẳng, tự xoay theo chữ:** SmartDoc đã có (Vision + mặt nạ vật thể + đo mép theo màu, `autoOriented`), 1.0.34 thêm khung trực tiếp do đúng bộ cắt thật chấm.
- **HD:** CamScanner chụp bằng camera gốc 12 MP. SmartDoc qua Continuity chỉ nhận 1920×1440 (2,8 MP), không đổi được; đường **Quét GCN** (Scan Documents trên iPhone) mới là đường HD của SmartDoc.
- **No Handwriting, B&W, Grayscale, Eco:** xóa nét tay hay bỏ màu là phá chứng từ; không đưa vào.
- **ID Card Mode (hai mặt một trang):** chuẩn đầu ra hiện là từng trang riêng trong `GT.pdf`; chỉ làm nếu nơi nhận yêu cầu.
- **Book Mode, nắn cong:** GCN mở đôi được giữ nguyên hai nửa; nắn cong chỉ có ý nghĩa khi sổ không ép phẳng được. Để sau.
- **Compare:** SmartDoc có "Xem bản trước khi làm rõ" ở cửa sổ chính.

## 3. Đối chiếu với SmartDoc 1.0.34 và thứ tự ưu tiên

| Việc CamScanner làm | SmartDoc 1.0.34 | Đáng làm? | Ưu tiên |
| --- | --- | --- | --- |
| Khung bám giấy trên hình live | Có, kèm màu xanh/cam và lý do từ bộ cắt thật | đã có | – |
| Tự chụp khi giấy đứng yên | Chưa | **Có**: mỗi ngày hàng trăm tờ, bỏ được thao tác bấm | **1** |
| Chặn ảnh mờ trước khi chụp | Chưa | Có: Mac không ép nét được iPhone, nên phải báo để người dùng giữ yên/đưa gần | **1** (đi cùng tự chụp) |
| Báo giấy quá nhỏ trong khung | Sau khi chụp mới báo "còn x MP" | Có: tính ngay từ khung live, báo trước khi chụp | **1** |
| Không chụp lại tờ chưa đổi | CamScanner tự nhận là yếu | Có: chỉ tái vũ trang khi giấy rời khung hay dời nhiều | **1** |
| Retake / Left / Crop / filter sau chụp | Có từ 1.0.34 | đã có | – |
| Bỏ bóng kiểu Magic Color, giữ màu | Có bù sáng theo vùng mức vừa | Có, nhưng cần ảnh thật để đo trước/sau, dễ làm bạc dấu đỏ | **2** |
| Chói (glare) | Chưa | Vừa: thẻ căn cước bóng; đo tỷ lệ điểm bão hòa trong khung | **3** |
| Nhận tay lật trang | Chưa | Thấp: tự chụp theo đứng yên đã đủ với giấy rời | 4 |
| ID hai mặt một trang, Book mode, No Handwriting, B&W | Chưa | Không hoặc chờ yêu cầu nơi nhận | – |
| HD 12 MP | Giới hạn Continuity | Không làm được; dùng Quét GCN | – |

## 4. Thiết kế mục ưu tiên 1 cho SmartDoc (đã làm ở 1.0.35)

Nằm trong `LiveFrameWatcher`, dùng lại khung và lời của bộ cắt thật đã có:

- **Độ nét:** phương sai Laplacian trên vùng giấy (hộp bao của tứ giác) thu về ~480 px. Dưới ngưỡng thì chip báo "Ảnh mờ, giữ yên hoặc đưa gần hơn" và không tự chụp. Ngưỡng đặt thấp lúc đầu, mỗi lần chụp ghi số đo vào `continuity.log` để chỉnh theo máy thật.
- **Độ phủ:** diện tích tứ giác × điểm ảnh vùng zoom ≈ số MP của trang sau khi cắt; dưới ngưỡng của loại giấy (`BatchValidator.lowMegapixels`: GCN 2,0, GT 0,5) thì báo "đưa iPhone gần giấy hơn" ngay trên chip.
- **Ổn định:** góc dời ≤ 0,8 % khung giữa hai khung liên tiếp, khung lệch trừ 1 như scannerpro; đủ 6 khung yên sau khung mốc (7 khung nhìn thấy, ~0,85 s) và lời bộ cắt là "sẽ cắt" trên tứ giác gần vị trí hiện tại thì chụp. Vòng tiến độ hiện trên chip trong lúc đếm.
- **Không chụp trùng:** sau mỗi lần chụp (tự hay bấm tay) khóa lại; chỉ mở khi giấy rời khung hai khung liền hoặc dời quá 25 % khung. Đây là chỗ CamScanner bị chê và SmartDoc làm khác.
- **Tắt được:** công tắc "Tự chụp" trên thanh camera, nhớ lựa chọn; bản xem lớn đang mở thì không tự chụp.

Bước 2 (chưa làm): bỏ bóng theo kiểu Readdle cho bản màu, tức ước lượng nền thô-đến-mịn và bảo vệ vùng đậm màu, so trước/sau trên đúng ảnh chụp từ giá đỡ của người dùng rồi mới quyết định thay `color2`.

## Cập nhật 07/11/2026 — ưu tiên 2 đã làm (1.0.37)

Công thức làm rõ `color3` (`ImageEnhancer.fineBackground`): nền giấy hai mức (ô thô 1/32 như `color2` + ô mịn 1/96 chỉ tin khi gần mức thô hoặc xuống dốc từ từ từ ô đã tin, ô có sắc lệch xa giấy không bao giờ là nền), mức tham chiếu riêng cho từng loại giấy gom theo sắc không đổi theo ánh sáng (trang hồng không bị kéo về trang ngà), bù sáng tới 2,2 lần, phẳng phần giấy chênh dưới 5 % so với nền, kéo sắc lệch nhẹ về màu giấy, và chỉ áp dụng mịn cho giấy gần trung tính. Đo trước/sau bằng `EnhancerBackgroundTests` (bóng sâu 0,55×, nếp gấp 0,82×, chữ hằn 2 %, vết ố nhạt, ảnh tối, giấy hồng, dấu đỏ) và trên ảnh học bạ thật qua Desk View. Chưa làm, đúng như dự kiến: xóa ngón tay, vết bẩn đậm (cần mô hình vẽ bù), khôi phục chữ dưới chói.

**1.0.38 — Trắng nền:** `PageEnhancement.white1` gọi `CIDocumentEnhancer` (Core Image, mức 1), chính là bộ lọc của Notes: nền mọi màu thành trắng, chữ đậm như Magic Color. Thử trên ảnh học bạ thật: hết bóng và nếp, chữ viết tay nét hơn `color3`, 12–18 ms một trang sau lần nạp đầu 480 ms, nhưng trang hồng thành trắng và kết quả GPU không chốt byte, nên là lựa chọn trong menu Làm rõ (từng trang hay cả tài liệu), không phải mặc định. Mô hình mở xem xét nhưng chưa làm: DocRes (CVPR 2024, năm việc trong một mô hình), DocShadow-Lite và LP-IOANet (bỏ bóng nhẹ), DocTr/UVDoc (nắn trang cong), LaMa (vẽ bù cho ngón tay, thiếu bộ nhận ngón tay mở); tất cả phải chuyển Core ML và bỏ quy ước chốt byte.


## Cập nhật 07/11/2026 — đối chiếu bản CamScanner cho Mac 1.90 (1.0.41)

Người dùng cài CamScanner Desktop 1.90.0 (`/Applications/CamScanner.app`, app Electron). Không bấm thử (không chiếm màn hình); đọc gói cài: chuỗi giao diện `src/locales/ViVn.json` + `EnUs.json` trong `app.asar`, và bộ xử lý ảnh chạy tại máy `@ccint/pageScan` (Rust/napi, 19 MB, dùng Accelerate + Metal).

**CamScanner Mac làm gì tại máy:** `documentCrop` + `adjustCorners` (tìm và sửa bốn góc), `dewarpImagePos` và `bookCropDewarpImagePos` (làm phẳng trang sách cong, tách hai trang `bookSplitLrBoundary`), `getRotateDirection` (mô hình phân loại chiều chữ bốn hướng, có hai tầng `firstDirectionId`/`secondDirectionId`), `bookFingerFill` (xóa ngón tay giữ sách), `pageCode`. Bộ lọc màu (brighten, enhance, deshadow, sharpen, B&W, grayscale, ink save, smart HD) không nằm trong gói này, nghĩa là chạy trên máy chủ của họ. Cửa sổ Smart Scan: chọn camera (Continuity, không có Desk View), nút Rotate Image, nút chụp; không có khung giấy live, không tự chụp, không báo mờ hay quá nhỏ. Tự chụp, nhắc "Front side captured. Please flip the ID card." và "Place your book in the scanner frame" chỉ có ở máy quét phần cứng của họ.

| Việc | CamScanner Mac 1.90 | SmartDoc 1.0.41 |
| --- | --- | --- |
| Chiều chữ sau chụp | Mô hình riêng `getRotateDirection` | Vision: góc dòng chữ đọc được + ảnh chân dung trên thẻ (`ScanOrientation.measure`); đo trên hai mặt căn cước 0,2 MP qua Desk View đúng cả bốn chiều, 0,05 s một trang sau lần nạp đầu. Lỗi 1.0.40 trở về trước: xoay hình camera tắt bước này |
| Khung giấy live, màu, lý do, tự chụp, chặn mờ | Không (trên Mac) | Có từ 1.0.35, nắn mép từ 1.0.40 |
| Nhắc việc kế tiếp (lật thẻ) | Chỉ máy quét phần cứng | Dòng nhỏ dưới thông báo sau mặt trước GT |
| Lời khuyên khi thẻ nhỏ | Không | "đặt giấy gần iPhone hơn" với Desk View (iPhone đứng yên trên giá), "đưa iPhone gần giấy hơn" với camera thường |
| Làm phẳng trang sách, tách hai trang | Có (`dewarp`, `bookSplit`) | Không cần: hồ sơ là tờ rời và thẻ |
| Xóa ngón tay | Có cho sách (`bookFingerFill`) | Không; giá đỡ đã bỏ tay khỏi khung |
| Ghép hai mặt thẻ lên một trang A4 ("Jigsaw mode") | Có | Có ở bản in (11/11/2026): thẻ đúng cỡ thật, hai mặt chung một tờ; file xuất vẫn hai trang GT riêng như chuẩn nộp |
| Bộ lọc màu | Trên máy chủ | Tại máy: `color3` giữ màu, `white1` trắng nền |

**Ưu tiên kế tiếp theo thứ tự:** (1) ghép hai mặt thẻ lên một trang khi nơi nhận yêu cầu, xuất từ hai trang GT sẵn có không cần chụp lại; (2) báo chói trên thẻ (tỷ lệ điểm bão hòa trong khung) trước khi chụp; (3) lưu trữ số đo chiều chữ theo lô để chỉnh ngưỡng `minimumVotes` theo giấy thật; (4) tự nhận mặt trước/mặt sau thẻ (ảnh chân dung = mặt trước, dòng mã `IDVNM…<<` = mặt sau): **đã làm phần tự đặt mặt trước lên trước** khi lỡ chụp mặt sau trước (11/11/2026, `CardSide`, chưa ra bản); còn lại đặt tên trang và cảnh báo chụp trùng mặt.

## Cập nhật 07/11/2026 — đọc luồng Smart Scan của CamScanner cho Mac từ bundle (1.0.42)

Người dùng gợi ý dùng REA (`github.com/morluto/rea`, bộ công cụ dịch ngược cho agent) trên CamScanner. Lệnh chạy gói npm của REA bị bộ lọc quyền của phiên chặn, nên phần phân tích tĩnh (mô-đun, lời gọi, ranh giới Electron) được làm tay trên các bundle đã trích từ `app.asar` (787 file JS/HTML/JSON, renderer `main-*.js` 8,3 MB, main process `build/main-*.js` 4,1 MB). Chỉ đọc để hiểu luồng và giao diện; không chép mã, mô hình hay tài sản. Bằng chứng là vị trí trong bundle (offset byte) ghi kèm.

**Luồng Smart Scan trên Mac, theo mã:**

1. **Chụp** (renderer @7244904, @7246755): `getUserMedia` với `width.ideal 1920, height.ideal 1080`, chọn `deviceId` nhớ trong `localStorage`; video vẽ liên tục vào `canvas`, bấm chụp là `canvas.toBlob("image/jpeg", 1)`. Nghĩa là ảnh chụp là **một khung video 1080p**, không phải ảnh tĩnh; nút Rotate Image chỉ xoay CSS của video. SmartDoc chụp ảnh tĩnh 1920×1440 qua `AVCapturePhotoOutput` của Desk View, nhiều điểm ảnh hơn 1,33 lần và không qua nén video.
2. **Cắt** (renderer `handleLocalCut` @7247986 → IPC `setImageCut{page_id, corners, width, height}`; main `autoCutImage` @2133109): `sharp` đọc metadata, `initDocCropContext(4)`, `documentCrop(ctx, path, 0, stride)` trả bốn góc (kết quả âm thì lấy cả khung), ghi `-origin.jpg`, rồi `cropDewarpImagePos(ctx, path, corners, out, true, 2, false)` nắn phối cảnh kèm **làm phẳng cong** ra `-dewarp.jpg`. Người dùng luôn qua màn CLIP: kéo góc, nút đổi giữa khung tự nhận (`border_position`) và cả khung (`clipMode ALL/AUTO`). SmartDoc: cắt tự động ngay khi lưu, Cắt lại có "Tự nhận lại" và "Về ảnh gốc" tương đương; chưa làm phẳng cong (hồ sơ là tờ rời và thẻ).
3. **Lọc màu** (`handleEnhance` @7242824): gửi ảnh lên máy chủ (`cs8.intsig.net/sync`, `d82.intsig.net/sync`), bộ lọc id −1 gốc, 14 smart HD, 1 enhance, 0 brighten, 13 deshadow, 11 B&W, 12 tiết kiệm mực, 10 xám; "Apply to All Pages"; lựa chọn nhớ trong `localStorage`; trả về 33 byte là **hết hạn mức lọc** (`showFilterRunningOut`, chuỗi `cs_654_web_drtp04`). SmartDoc lọc tại máy, không hạn mức, không gửi hồ sơ đi đâu.
4. **Chiều chữ:** không có lời gọi `getRotateDirection` nào từ JS (hàm có trong engine nhưng không dùng trên Mac); xoay là việc tay (Rotate Image trước chụp, Xoay trái/phải trong hộp cắt). SmartDoc tự xoay theo chữ và ảnh chân dung.
5. **Sách:** `autoCutBookImage` (tách hai trang, làm phẳng, xóa ngón tay) chỉ Windows x64 và macOS; không cần cho hồ sơ.
6. **Thoát:** hộp "Exit the document? The captured image and any edits you've made can't be recovered." vì ảnh chỉ nằm trong bộ nhớ tới khi Upload. SmartDoc lưu từng trang ngay sau khi chụp nên đóng cửa sổ không mất gì.

**Áp dụng (1.0.42):** trang dưới 1 MP (thẻ qua Desk View) lưu JPEG ở 0,95 thay vì 0,88 (`ScanImport.jpegQuality(for:)`), vì với 0,2 MP mỗi điểm ảnh đều quý và file vẫn nhỏ; trang lớn giữ 0,88. Các việc khác CamScanner Mac làm thì SmartDoc đã có hoặc không cần. Muốn REA chạy thật (đồ thị mô-đun, so sánh phiên bản), người dùng chạy tay: `npx -y rea-agents@latest analyze-javascript-application /Applications/CamScanner.app/Contents/Resources/app.asar --json > camscanner-evidence.json` rồi đưa file cho agent đọc.

### REA chạy thật trên app.asar (07/11/2026, sau khi người dùng cho phép)

Lệnh `npx -y rea-agents@latest analyze-javascript-application …/app.asar --json` (rea-agents 6.8.0, Node 22.22 dưới mức yêu cầu nhưng vẫn chạy). Ba điều cần biết để chạy lại:

- **Gói đã ký lại sau khi đóng asar:** REA từ chối ngay (`artifact_integrity_mismatch`, binary `adb` và 25 file native khác không khớp mã băm khai báo). Phải thêm `--integrity-policy record-and-continue`; REA ghi các file đó là "quan sát được nhưng không tin".
- **Hạn 300 giây mỗi file nguồn:** bundle main process 4,1 MB hết hạn ở pha static (file 16/2693). Dùng `--source-path` để chỉ phân tích đúng vài file và `--analysis-timeout-ms` nới hạn; bundle renderer 8,3 MB chạy riêng xong trong khoảng 3 phút, bằng chứng 113 MB, `--detail summary --evidence_output` để lấy tóm tắt 20 KB.
- **Dò vết tính năng:** đầu vào phải là bản ghi Evidence (`records[0]` trong bundle đã xuất), không phải cả bundle; cờ `--evidence-bundle` trong tài liệu không có ở bản CLI này.

**REA cho gì trên bundle renderer:** kiểm kê 2.693 file, 2,16 triệu nút AST, đồ thị 9.233 nút (asar-entry, module, asset, 169 "endpoint", 32 native addon) và 10.948 cạnh; bảng 33 route của giao diện (trong đó `/capture` là cửa sổ quét, `/file/*`, `/tools/*`, `/sign/home`); phần Electron của renderer: 0 kênh IPC literal, 0 API qua contextBridge (cầu `ze.ipc.sync.*` là động nên không thấy), 1 quan sát kiểm tra sender. Đồ thị ngữ nghĩa bị cắt (120.076 lời gọi động không giải được), nên dò vết với hạt giống `setImageCut`, `getUserMedia`, `cs_645_webcamera_14` đều **không khớp nút nào** ("không phải bằng chứng là tính năng không có"). Danh sách "endpoint" phần lớn là chuỗi tùy chọn của pdf.js; vài đường API thật (`/ai_agent/*`, `/csai/v1/agent/*`, `/v1/doc_desens/*`) thuộc trợ lý AI và che thông tin, không thuộc luồng quét.

**Lượt main process** (6 file: `main-EQwQKdy1.js` 4,1 MB, `main-CICWgjeP.js`, `preload.js`, worker xử lý ảnh, `utilityProcessChildIpcService`, binding `pageScan/index.js`; hạn 40 phút, xong sau ~14 phút, bằng chứng 191 MB): 1,1 triệu nút AST, 7 kênh IPC nhưng chỉ 1 literal và 6 động (cầu RPC chung trong `utilityProcessChildIpcService`, nên tên kênh như `setImageCut` không xuất hiện tĩnh), 3 handler `on`/`once` trong preload, 1 API qua contextBridge, 0 BrowserWindow nhận ra, 32 addon native chỉ định danh theo mã băm nội dung và 0 liên kết addon được giải (REA không nối `pageScan/index.js` với `pageScan.darwin-arm64.node`); 3 trong 6 nguồn bị "limited" vì giới hạn ngữ nghĩa.

**Kết luận:** với bundle Vite đã nén tên và cầu IPC động, REA xác nhận được cấu trúc và tính toàn vẹn của gói nhưng không lần được luồng quét; phần có giá trị (chụp 1080p từ canvas, cắt tại máy có làm phẳng cong, lọc trên máy chủ có hạn mức, không tự xoay) vẫn đến từ việc đọc cửa sổ mã quanh các tên hàm trong bundle (mục 1.0.42 ở trên). Tài sản của họ (engine `pageScan.node`, mô hình) không được mổ sâu, đúng giới hạn đã đặt.

### Mổ engine `pageScan.node` đến mức kiến trúc (07/11/2026)

Công cụ: `size`, `otool -l/-L`, `nm` + `c++filt`, `strings`, quét byte bằng Python. Không dịch ngược mã máy, không trích mô hình: engine và mô hình là tác phẩm có bản quyền của Intsig, chép vào SmartDoc là vi phạm; việc hợp lệ là biết họ dùng họ thuật toán nào rồi tự làm từ nguồn công khai.

**Cấu tạo:** file 19 MB là `libpageScan.dylib` do napi-rs (Rust) bọc phần C++ liên kết tĩnh. Ký hiệu C++ theo namespace: `MNN` 2.213 (bộ suy luận MNN của Alibaba, backend CPU và Metal, mô hình dạng FlatBuffers), `cv` 2.180 + `carotene_o4t` 152 (OpenCV với HAL NEON), `pagescan` 63 (mã riêng), `ccied` 20 (dò cạnh Edge Drawing), `direction` 14 (phân loại chiều). Đoạn `__TEXT,__const` 7,3 MB với ~7,0 MB không phải chuỗi là trọng số các mô hình MNN nhúng; có tên tensor kiểu PyTorch (`tasks.cls.linear.bias`, `MatMul45`, `Reshape44`), nghĩa là vài mạng nhỏ cỡ MobileNet/U-Net nhẹ, tổng dưới 7 MB. Đường nguồn còn sót: `pagescan-book/src/pageSplit.cpp`. Phần Rust kèm bộ giải mã ảnh (png, jpeg, tiff, avif).

**Giai đoạn, theo tên hàm:**

1. **Tìm bốn góc (`documentCrop`):** `resizeMaxSide` → `pagescan_net` (mạng phân đoạn trang qua `InferNet::to_tensor/forward`) → `getEdge`/`getEdge_new` → `findLines_EDLine` với `ccied::ED`, `EDPF`, `EDLines` (thuật toán Edge Drawing / EDLines của Topal & Akinlar, đã công bố 2011–2012, có mã nguồn mở) và `HoughLinesStandard` → `calcSupportRatio4Line`, `traceSupportAndFit`, `determineLineType` → `formQuandrangles` → `refineQuand` → `reSortPointsClockWise`. Kèm `cardCut`, `expand_polygon`, `EvaluationIllumination`. Mô hình MNN còn chứa toán tử `DetectionOutput`/`CropAndResize` (hậu xử lý kiểu SSD), tức có thể có thêm mạng phát hiện.
2. **Nắn và làm phẳng (`cropDewarpImagePos`):** `dewarp_net` (`to_tensor_dewarp`) dự đoán lưới dịch chuyển, `grid_sample` + `cv_remap_adjust` lấy mẫu lại ảnh (họ DewarpNet/DocTr/UVDoc), `getTargetPointsForPerspectiveTransform`, `transformCut`, `enlargeImage`/`shrinkImage`; tham số từ JS: chỉ phối cảnh hay có làm phẳng, vá mép, vá ngón tay.
3. **Chiều chữ (`getRotateDirection`):** `direction_net` phân loại bốn hướng (`get_doc_direction`, `rotate_img`), hai tầng theo tên trường JS.
4. **Sách:** `pagesplit_net`, `TopBottomBoundaryFinder` (dò đường ngang trên dưới), `CutPosFinderByInterModalVariance` (tìm gáy bằng phương sai liên mốt), `bookSplitLRBoundary`, `bookfingerFill`; nền bằng `RollingBall`/`rollingBallBackground` (thuật toán rolling ball của ImageJ, miền công cộng).

**Đối chiếu SmartDoc:** cùng họ với (1): Vision rectangles + phân đoạn tài liệu + xác nhận bằng chữ + `EdgeRefiner` theo mép màu, kèm luật `decide/outermost/clearShares`; cùng họ với (4) phần nền: `color3` ước lượng nền hai mức. Khác: họ có mạng làm phẳng cong (2) và mạng phân loại chiều (3); SmartDoc nắn phối cảnh phẳng (đủ cho tờ rời và thẻ) và đo chiều bằng chữ + chân dung của Vision (đúng trên thẻ thật).

**Có thể làm hợp lệ, theo thứ tự đáng làm:** (a) dò đường thẳng kiểu EDLines từ bài báo/mã mở (ED_Lib, giấy phép MIT) để tìm mép giấy nhạt chính xác hơn Hough trên ảnh Desk View, so trên bộ ảnh giả và ảnh thật trước khi thay; (b) làm phẳng trang cong bằng mô hình mở (UVDoc hay DocTr, kiểm tra giấy phép, chuyển Core ML) chỉ khi hồ sơ có trang sách cong; (c) nền rolling ball như lựa chọn thứ ba cạnh `color3` và `white1`, đo trên ảnh thật như hai công thức trước.

## Cập nhật 07/11/2026 — dựng lại từ nguồn công khai (1.0.43)

Người dùng: "áp dụng hết vào app". Ba việc trong danh sách hợp lệ ở mục trên, cộng hai yêu cầu giao diện tới cùng lúc (zoom trackpad giật, tự canh giấy như Center Stage).

1. **Mép giấy EDLines (đã làm).** `EdgeDrawing.swift`: Edge Drawing + EDLines viết lại từ bài báo của Topal & Akinlar (không chép ED_Lib): Gaussian 5×5, Sobel, điểm neo là cực đại gradient theo hướng, vẽ cạnh bằng cách đi theo láng giềng mạnh nhất, chia chuỗi thành đoạn thẳng bằng khớp trục chính với sai số ≤ 1 px, kiểm Helmholtz NFA = N⁴·B(n, k, 1/8) ≤ 1 (độ dài tối thiểu 13 px trên ảnh 1000×750). Ngưỡng gradient 12 (bậc 4 mức xám sau làm mờ) để bắt mép giấy ngà: phép đo màu của bộ cắt dùng khoảng cách kênh lớn nhất với ngưỡng 0,03 = 7,65 mức, nên bậc 4–7 mức là vùng màu bỏ sót mà đoạn thẳng còn thấy (sổ học bạ thật chênh 0,024 = 6 mức nằm đúng trong vùng này). Nối vào bộ cắt ở hai chỗ: `corroborated` nhận cạnh có đoạn thẳng cùng hướng phủ ≥ 50 % chiều dài thay cho phần màu ≥ 40 %, và `EdgeRefiner.refine(_:in:lines:)` lấy khoảng cách tới đoạn thẳng khi màu không thấy mép. Test: thẻ giả ra ≥ 4 đoạn dài thẳng trục phủ ≥ 70 % mỗi cạnh; ảnh phẳng và nhiễu 0–3 đoạn; tờ trơn sáng hơn bàn 6 mức xám bị màu bỏ qua nhưng được đoạn thẳng tựa đủ bốn cạnh và nắn về đúng mép trong 0,5 % khung. Chi phí: chỉ chạy khi mép nhạt cần tựa hay màu không nắn được (`lazy`), ảnh làm việc 1000 px.
2. **Nền rolling ball (đã đo, không đưa vào).** Viết `ball1` đủ (co dãn theo lưới 1/240 lấy điểm sáng nhất mỗi ô, đóng hình thái với hàm cấu trúc hình cầu như ImageJ, nâng dần mảng tối rộng, phóng lên, bù tới 2,2 lần) rồi đo cùng bộ lỗi giả với `color3`: bóng sâu còn 0,020 (color3 0,004); nếp gấp 60 px còn 0,17 với bán kính 1/40 cạnh dài và 0,24 với 1/24 (color3 0,00). Lý do có tính nguyên lý: quả cầu giữ lại mọi vệt tối hẹp hơn nó nên bóng nếp gấp hẹp bị coi là nét vẽ; thu nhỏ quả cầu để theo nếp thì ảnh chân dung bị nâng sáng, đúng chỗ `color3` đã giải bằng hai mức tin cậy và quy tắc sắc. Không thắng ở ca nào nên gỡ khỏi mã: không thêm công thức phải giữ mãi và không đẩy schema lô lên 8 vô ích.
3. **Làm phẳng trang cong (bị chặn).** UVDoc là MIT, mô hình `model/best_model.pkl` 32 MB, đầu vào 488×712, đầu ra lưới 45×31 toạ độ lấy mẫu. Đã tạo venv (torch 2.15, coremltools 9.0) và script chuyển sang Core ML trong scratchpad (`uvdoc/convert.py`), nhưng lệnh chạy bị bộ lọc quyền chặn vì phải chạy mã Python của repo ngoài và nạp file pickle. Chưa làm; người dùng có thể tự chạy script rồi đưa `UVDoc.mlpackage` để nối tiếp. Với tờ rời và thẻ, việc này vẫn không cấp thiết.
4. **Zoom mượt và tự canh giấy (đã làm).** Nguyên nhân giật: mỗi nấc zoom ghi UserDefaults và phát `objectWillChange` của controller, dựng lại cả cửa sổ camera. Nay zoom, tâm và công tắc nằm trong `DeskFramingState` riêng, chỉ `ZoomControl` và `DeskPreview` quan sát; ghi lưu sau 0,4 s; pinch trackpad (`MagnifyGesture`) đi cùng đường. Vùng zoom có tâm (`DeskZoom.region(width:height:zoom:center:)`), ảnh chụp cắt đúng vùng ấy (tâm quay về chiều ảnh gốc). `DeskFraming` là Center Stage theo giấy: giấy chiếm 80 % cạnh vùng xem, đi 35 % quãng đường mỗi khung nhận (~8 lần/giây), vùng chết ở đích (zoom 0,03, tâm 0,6 %) nên không rung, về khung đầy sau 12 lần không thấy giấy (~1,5 s). Khung giấy vẽ theo vùng đã đo (`LiveOutline.region`) nên không trượt khi vùng dời. Bật sẵn; kéo zoom hay pinch là về zoom tay. Chưa thử trên camera thật.

**1.0.44 — tự canh theo bộ cắt thật.** Thử trên máy thật ở 3× cho thấy bộ nhận nhanh (`VNDetectDocumentSegmentationRequest` trên vùng zoom) bắt nhầm bóng chân giá thành một tứ giác ở mép, trong khi bộ cắt thật (`DocumentCrop.analyze`) vẫn tìm thấy thẻ; khung vẽ và tự canh đi theo bộ nhanh nên sai, và khi mất giấy chỉ được báo một lần nên tự canh không bao giờ về khung đầy. Sửa: `LiveFrameWatcher` giữ tứ giác của bộ cắt thật cùng vùng lúc phân tích; khi lời còn tươi (3 giây) và là "sẽ cắt" thì khung vẽ, số MP và tự canh theo tứ giác ấy (bám mép như ảnh cắt sẽ ra); mất giấy báo đều mỗi khung để `DeskFraming` đếm và về khung đầy rồi tìm lại; nhật ký `tu canh:` mỗi 2 giây. Đây cũng là cách engine CamScanner làm: khung hiển thị là kết quả `documentCrop`, không có bộ nhận nhanh riêng.

**1.0.45 — tự canh theo cách Center Stage của Apple cư xử, và sống chung với Center Stage của macOS.** Đọc từ header `AVCaptureDevice.h` (SDK macOS, mục `AVCaptureDeviceCenterStage`): `centerStageControlMode` là thuộc tính lớp, mặc định `.user` (app đặt `centerStageEnabled` là ném `NSInvalidArgumentException`); `.app` giành độc quyền và làm xám nút trong Control Center; `.cooperative` cho app đặt nhưng "the onus is on you, the app developer, to honor user intent" vì người dùng đổi được bất kỳ lúc nào; `centerStageActive` (thuộc tính thể hiện, chỉ đọc) cho biết thiết bị đang chạy Center Stage, khi đó zoom và tốc độ khung bị giới hạn; `centerStageRectOfInterest` (macOS 13.3) chỉ đặt được khi Center Stage đang bật nên không dùng cho giấy. Center Stage của Apple chỉ theo người, không bảo nó theo giấy được; app giữ khung riêng và sống chung theo chế độ hợp tác: đặt `.cooperative` khi khởi tạo, tắt Center Stage khi bật Tự canh giấy, người dùng bật lại trong Control Center thì app tắt Tự canh giấy và nói lý do. Cách cư xử của khung (`DeskFraming`) học theo Center Stage: không đuổi theo chuyển động nhỏ (vùng thoải mái: giấy cách mép ≥ 10 % và chiếm 45–90 % vùng xem thì giữ khung), chỉ dời khi giấy đã đứng ở đích mới 3 lần nhận liên tiếp (tay đang đặt giấy thì chưa đuổi), dời chậm dần với tốc độ tối đa 0,35 khung/giây và 1,0 zoom/giây, zoom tự tối đa 2,5×, về khung rộng sau 2 giây mất giấy. Phép dời tâm của lớp preview chuyển vào lõi (`DeskZoom.previewTransform`) và được kiểm bằng `CALayer.convert` trên lớp thật, vì bản 1.0.44 để lộ dải đen phía trên: tâm vùng xem được kéo vào trong khung theo mức zoom ở mọi bước.

**1.0.47 — tự xếp loại giấy, công thức theo loại giấy, Lật hình an toàn.** (1) `DocumentKindGuess`: đoán GT/GCN từ bằng chứng đã có sẵn trong lần đo chiều chữ (`OrientationMeasure.faces`, `codeLines` kiểu MRZ `IDVNM…<<0`) và tỷ lệ cạnh của trang đã cắt (thẻ ID-1 1,52–1,66; tờ A4/A3 mở 1,25–1,48); ảnh giữ toàn khung không dùng tỷ lệ. `DeskSession.autoSort` đổi đích ngay lúc lưu, tab theo trang, chụp lại không xếp lại; thông báo nói "Tự xếp vào GT vì ảnh chân dung". Đây là chỗ app khác CamScanner: họ không có loại giấy, người dùng tự gom. (2) Thẻ nhựa in hoa văn bị `color3` san phẳng thành loang lổ: `PageEnhancement.standard(for:)` cho GT là `color2`; áp ở chụp trên bàn, nhận từ iPhone, nhập file và nút Làm rõ. (3) Lật hình làm tự canh trôi lên mép và khung lật: luồng video cho bộ nhận từng xoay theo preview nên lệch một nhịp với app khi đổi góc; nay luồng giữ góc 0 (cùng chiều ảnh chụp), mỗi `LiveOutline` mang góc và cỡ khung lúc đo, đổi góc thì `forget()` kết quả cũ và tâm về giữa.


## Cập nhật 08/11/2026 — khảo sát các app quét đầu bảng (REA tại chỗ + nguồn công khai), ưu điểm đáng học cho SmartDoc

Yêu cầu: "tiếp tục REA các ứng dụng top về scan và tìm những ưu điểm để tối ưu app". Phần A là những gì kiểm được ngay trên máy; phần B là khảo sát qua trang sản phẩm, tài liệu hỗ trợ, App Store "What's New", tài liệu SDK và bài đánh giá 2025–2026 (mỗi ý có nguồn; ý không có nguồn ghi rõ). Phần C đối chiếu với SmartDoc 1.0.54 và xếp ưu tiên.

### Phần A — REA trên máy này và API Apple mới (đã kiểm tại chỗ)

**App quét có trên máy để REA:** ngoài CamScanner (đã phân tích ở các mục trên) chỉ còn PDFgear 2.29 (native Swift/ObjC, không phải Electron). REA 6.8.0 `decode-interface-builder` đọc được 64 nib; `analyze` trên binary báo `provider_unavailable` vì máy chưa có engine phân tích binary (Hopper, Ghidra 12.1 hay IDA MCP; `rea doctor` liệt kê), nên chưa dịch ngược được mã native. Chuỗi trong binary và tên lớp đủ kết luận: mục "Scan Document to PDF" của PDFgear cho Mac chỉ mở cửa sổ `PGShareScannerWindowController` với mã QR "Scanner for mobile", tức Mac không quét mà đẩy việc chụp sang app điện thoại. Cùng mô hình với SmartDoc (Mac là trung tâm, iPhone là camera) nhưng SmartDoc giữ cả vòng chụp trên Mac qua Continuity/Desk View, không cần app trên điện thoại.

**API Apple mới dùng được ngay (kiểm trong SDK macOS 27.2 của Xcode trên máy, app đang đặt đích macOS 15, máy chạy 27.2):**
- `DetectLensSmudgeRequest` (Vision, macOS 26+): điểm tin cậy 0–1 cho "ống kính bẩn". Chưa app quét nào trong khảo sát nhắc tới; với iPhone đặt trên giá nhìn xuống bàn, vân tay trên ống kính là lý do ảnh mờ đều mà phương sai Laplacian (`LiveOutline.sharpness`, ngưỡng 30) không phân biệt được với giấy ít chi tiết. Dùng được dưới `#available(macOS 26, *)`: chip "Lau ống kính iPhone" khi điểm cao qua vài khung.
- `RecognizeDocumentsRequest` (Vision, macOS 26+): đọc tài liệu có cấu trúc (đoạn, bảng, danh sách, dữ liệu phát hiện được), 26 ngôn ngữ. Hợp cho đọc số seri trên bìa GCN theo ô/bảng thay vì dòng rời, và để đối chiếu trường trên căn cước nếu sau này cần tên hồ sơ từ GT.
- `DetectDocumentSegmentationRequest` (macOS 15+) đã dùng.
Nguồn: WWDC25 phiên 272 "Read documents using the Vision framework" (https://developer.apple.com/videos/play/wwdc2025/272/), ghi chú https://wwdcnotes.com/documentation/wwdc25-272-read-documents-using-the-vision-framework/; dòng `@available` đọc từ `Vision.swiftinterface` trong SDK.

**Continuity Camera ở macOS 26:** không thấy tính năng camera mới cho nhà phát triển trong các bài tổng hợp WWDC25 (Continuity mới là app Điện thoại và Live Activities), Desk View vẫn là API từ macOS 13; không có gì mới để đón.

### Phần B — các app đầu bảng làm gì tốt (tháng 11/2026)

Trên Mac không có app quét đầu bảng nào có bản native để REA: Adobe Scan, Genius Scan, Scanner Pro, vFlat chỉ có iPhone/iPad; SwiftScan có mục "macOS 12.0, Mac M1" trên App Store tức bản iPad chạy trên Apple silicon; Microsoft Lens đã ngừng (gỡ khỏi store 9/2/2026, hết quét 9/3/2026, thay bằng OneDrive). Vì vậy phần này dựa vào tài liệu công khai.

**Adobe Scan** (iOS/Android, 26.11.04): tự chụp mặc định với trạng thái hướng dẫn rõ ("Looking for document" → "Capturing… hold steady" → "No document found. Capture manually"); chế độ theo loại giấy (Document, Whiteboard, Form, Book, Business Card, **ID Card: chụp mặt trước, app nhắc mặt sau, hai mặt gộp một trang**; Book: một lần chụp = hai trang); Straighten nắn trang cong cả khi trang bị cắt một phần (25.11–26.02); Magic Eraser tự phát hiện ngón tay và bóng ngón tay (26.04); Resize về khổ giấy áp cả tài liệu; nhập từ thư viện ảnh có lọc "chỉ tài liệu". Phàn nàn: auto-capture quá nhanh tay nên chụp dư trang; dò mép kém trên nền tương phản; bắt đăng nhập Adobe. Nguồn: https://www.adobe.com/devnet-docs/adobescan/ios/en/scan.html , https://www.adobe.com/devnet-docs/adobescan/ios/en/modify.html , https://apps.apple.com/us/app/adobe-scan-pdf-scanner-ocr/id1199564834 , https://unstar.app/blog/adobe-scan-camscanner-microsoft-lens-genius-scan-swiftscan-pdf-scanner-apps-ranked-2026 , https://zapier.com/blog/best-mobile-scanning-ocr-apps/

**Microsoft Lens** (đã ngừng): đáng học là Whiteboard mode làm nền bớt chói để nét mực rõ, Actions trích Text/Table/Contact, tới 100 ảnh một lượt. Nguồn: https://support.microsoft.com/en-gb/topic/retirement-of-microsoft-lens-fc965de7-499d-4d38-aeae-f6e48271652d , https://support.microsoft.com/en-us/lens/microsoft-lens-for-android

**Genius Scan** (iOS/Android, 8.16.1): dò mép được khen "tốt nhất", xóa nền, bỏ bóng và làm sạch khuyết điểm; curvature correction thành mặc định (8.11–8.12); đặt tên theo mẫu, tag, Spotlight/Siri/Shortcuts; xuất tự động chạy nền tới WebDAV/FTP/cloud; xử lý on-device. Phàn nàn: dò mép hỏng trên nền tối/tương phản thấp, crash với 30–50 trang. Nguồn: https://apps.apple.com/us/app/genius-scan-pdf-scanner/id377672876 , https://www.thegrizzlylabs.com/

**Scanner Pro** (Readdle, iOS, 9.0.4): "Improved color scanning that reduces deep shadows" (8.34, 2/2026); **Auto Name đặt tên theo nội dung** (8.39); Smart filters nhóm theo loại và ngày; tự nhận khổ giấy khi in; Eraser 2.0; Scan Radar tìm ảnh đáng quét trong thư viện; Workflows đổi tên → tải cloud → email một bước. Phàn nàn: watermark bản free, cài đặt khó tìm. Nguồn: https://apps.apple.com/us/app/scanner-pro-scan-documents/id333710667 , https://support.readdle.com/scannerpro/tips-tricks/workflows

**vFlat Scan** (VoyagerX, iOS/Android, 1.34.2): AI làm phẳng trang cong sách dày; **tự xóa ngón tay giữ sách**; chụp hai trang mở, tự tách đúng thứ tự; **tự chụp khi giữ yên hoặc khi lật trang**. Phàn nàn: quét sách hỏng chừng 25% (chữ gần gáy), viền đen ở mép. Nguồn: https://apps.apple.com/us/app/vflat-scan-pdf-scanner-ocr/id1540238220 , https://www.vflat.com/

**SwiftScan** (Maple Media, 9.6.83): tự chụp "200+ dpi", 5 chế độ màu tự tối ưu; khổ quét sẵn cho ID, hóa đơn, hộ chiếu; **Crop tất cả trang một lần** (9.6.82); tên thông minh theo tag + AI; WebDAV/FTP/SFTP, nhớ thư mục lần cuối. Nguồn: https://apps.apple.com/us/app/swiftscan-ai-document-scanner/id834854351

**Apple**: Notes/Files tự chụp khi tài liệu vào khung, iOS 26 thêm flash và bộ lọc; Continuity Camera "Scan Documents" từ Finder/Preview/Notes; Desk View cần iPhone 11 trở lên (trừ 16e, SE), "landscape offers a wider view". VisionKit (`VNDocumentCameraViewController`, `DataScannerViewController` có `isGuidanceEnabled`) chỉ iOS/Catalyst, không có macOS native. Nguồn: https://support.apple.com/en-us/108963 , https://support.apple.com/guide/mac-help/mchl9aebdc99/mac , https://support.apple.com/121541 , https://developer.apple.com/documentation/visionkit/datascannerviewcontroller

**CamScanner, chỉ phần mới 2025–2026**: Omnifix (6/2025) một chạm xóa bóng kể cả bóng ngón tay, chói, moiré, nắn mặt cong, khôi phục chữ méo; **Turn Page to Auto Capture** (11/2025, Book mode): chỉ chụp khi trang đã ổn định, không bị che, rõ, và sau đúng một động tác lật nên không chụp trùng; Deep Image Intelligence (2/2026): dò mép trên nền lộn xộn, OCR đọc chữ bị dấu mộc đè. Nguồn: https://technode.global/prnasia/camscanner-upgrades-magic-pro-filter-to-omnifix-for-one-click-document-perfection/ , https://blog.camscanner.com/2025/11/10/camscanner-introduces-turn-page-to-auto-capturefeature-for-effortless-document-digitization/ , https://technode.global/prnasia/ai-powered-document-scanning-camscanner-launches-deep-image-intelligence-for-reliable-recognition-in-complex-real-world-scenarios/

**SDK (chuẩn ngành)**: Scanbot SDK (thuộc Apryse từ 7/2025) có **User Guidance có trạng thái** (không thấy tài liệu, quá tối, quá nhỏ "move closer", góc xấu, lệch tâm, **tài liệu bị cắt mép**, giữ yên, sẵn sàng) và **Document Quality Analyzer** chấm Acceptable/Unacceptable/Uncertain (ngưỡng 0,5, tối thiểu 20 ký tự, có heatmap), shadow removal, làm phẳng trang cong, cleanup thủ công. Dynamsoft: ba chế độ Border Detection / Auto-Crop / Smart Capture, `minVerifiedFramesForSmartCapture` (mặc định 2 khung xác nhận cùng biên), 11/2025 cải thiện **dò tài liệu trắng trên nền trắng**. Genius Scan SDK: nắn perspective + curvature, bộ lọc làm sạch mép giấy, trích dữ liệu có cấu trúc. Nguồn: https://scanbot.io/products/document-scanner-sdk/ , https://api-docs.scanbot.io/web/types/Config.DocumentQualityAssessment.html , https://api-docs.scanbot.io/document-scanner-sdk/capacitor/v9.0.0/classes/UserGuidanceStates.html , https://github.com/Dynamsoft/document-scanner-javascript , https://dynamsoft.com/mobile-web-capture/docs/releasenotes , https://geniusscansdk.com/

**Bảng tính năng × app** (✓ có nguồn, ◐ có nhưng giới hạn, — không thấy nguồn; Lens đã ngừng):

| Tính năng | Adobe | Genius | ScannerPro | vFlat | SwiftScan | Apple | CamScanner | SDK | SmartDoc 1.0.54 |
|---|---|---|---|---|---|---|---|---|---|
| Tự cắt mép + nắn phối cảnh | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (Vision + EDLines, Desk View) |
| Tự chụp khi ổn định | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (giữ yên ~1 s, đổi tờ mới chụp tiếp) |
| Trạng thái hướng dẫn trên khung | ✓ | — | — | — | — | API | — | ✓ Scanbot | ◐ (mờ, ít điểm ảnh, đang kiểm mép, không thấy iPhone) |
| Bỏ bóng / san nền | ✓ | ✓ | ✓ | — | — | — | ✓ | ✓ | ✓ (`color3` san phẳng nền giữ màu) |
| Bỏ chói (thẻ ép nhựa) | ◐ Omnifix-like | — | — | — | — | — | ✓ | — | — |
| Nắn trang cong | ✓ | ✓ | ✓ | ✓ | — | — | ✓ | ✓ | — (UVDoc chưa chuyển được) |
| Xóa ngón tay tự động | ✓ | — | ◐ | ✓ | — | — | ◐ | ◐ | — (không cần: giấy đặt trên bàn) |
| Thẻ ID: 2 mặt → 1 trang | ✓ | — | ◐ | — | ◐ | — | — | — | — (GT là hai trang) |
| Phát hiện lật/đổi tờ để không chụp trùng | — | — | — | ✓ | — | — | ✓ | — | ✓ (phải đưa tờ ra khỏi khung) |
| Đặt tên tự động | ◐ | ✓ mẫu | ✓ nội dung | — | ✓ | — | — | — | ✓ (số seri đọc từ bìa GCN) |
| Tự xếp loại giấy | — | — | ◐ nhóm | — | — | — | — | — | ✓ (GCN/GT theo chân dung, MRZ, tỷ lệ) |
| OCR → PDF tìm kiếm được | ✓ | ✓ | ✓ | ✓ | ✓ | API | ✓ | ✓ | — (chuẩn đầu ra là PDF ảnh, không lớp chữ) |
| Chấm chất lượng bản quét | — | — | — | — | — | — | — | ✓ Scanbot | ◐ (nét Laplacian, MP) |
| Ống kính bẩn | — | — | — | — | — | API macOS 26 | — | — | — |
| Góc nhìn từ trên xuống, tự canh giấy | — | — | — | — | — | ✓ Desk View | — | — | ✓ (Desk View + tự canh như Center Stage) |
| Bản macOS native | ✗ | ✗ | ✗ | ✗ | ◐ iPad-on-Mac | ✓ | ✓ (Electron) | ✗ | ✓ |

### Phần C — đối chiếu với SmartDoc và thứ tự ưu tiên

SmartDoc đã có đủ "chuẩn ngành" cho giấy đặt trên bàn (cắt mép, tự chụp, bỏ bóng, nhiều trang → PDF, đặt tên theo seri) và vài điểm chưa app nào có (Mac native với Desk View, tự canh giấy, tự xếp GCN/GT). Những ưu điểm còn thiếu, xếp theo giá trị cho việc quét GCN/GT trên bàn chia cho công sức:

1. **Hướng dẫn có trạng thái trên khung như Scanbot/Adobe** (công sức thấp, giá trị cao, không cần mô hình): thêm vào chip hiện có các trạng thái "Giấy bị cắt mép khung · đưa vào giữa" (tứ giác chạm biên khung), "Quá tối · bật đèn" (độ sáng trung bình vùng giấy), "Chói · nghiêng thẻ" (mảng sáng bão hòa trên thẻ), "Nghiêng nhiều · đặt thẳng" (góc tứ giác lệch quá ngưỡng), và nói rõ khi nào sẽ tự chụp. Hiện mới có mờ, ít điểm ảnh, đang kiểm mép.
2. **Cảnh báo ống kính bẩn** (`DetectLensSmudgeRequest`, macOS 26; công sức thấp): iPhone trên giá, vân tay trên ống kính làm cả ảnh mờ đều mà phương sai Laplacian không tách được với giấy ít chi tiết; chip "Lau ống kính iPhone" khi điểm cao qua vài khung. Chưa app nào trong khảo sát có.
3. **Bỏ chói cho thẻ ép nhựa** (công sức vừa): căn cước phản đèn thành mảng trắng; công thức làm rõ cho GT (`color2`) chưa xử lý; cần đo trên thẻ thật trước (CamScanner Omnifix làm việc này).
4. **Thẻ ID hai mặt gộp một trang** (công sức vừa, nhưng đụng chuẩn đầu ra `cds_bn`): Adobe ID Card mode; với hồ sơ hành chính Việt Nam bản photo căn cước thường là hai mặt trên một trang A4. Chỉ làm nếu chuẩn đầu ra cho phép, dưới dạng lựa chọn khi xuất GT.
5. **Chấm chất lượng bản quét trước khi lưu** (công sức vừa): như Scanbot Document Quality Analyzer, dùng độ tin cậy nhận dạng chữ trên vài vùng mẫu của trang vừa chụp (`RecognizeDocumentsRequest` hay `VNRecognizeTextRequest`) để cảnh báo "chữ khó đọc, chụp lại" thay vì chỉ đo nét.
6. **Nắn trang cong** cho GCN gập đôi (công sức cao): UVDoc vẫn chờ chuyển mô hình; cách cổ điển nắn theo độ cong dòng chữ có thể làm trước ở mức vừa.
7. **Đọc tài liệu có cấu trúc** (`RecognizeDocumentsRequest`): nâng đọc số seri theo ô trên bìa và mở đường đặt tên hồ sơ theo tên trên căn cước khi quét GT trước (Scanner Pro Auto Name).
Không theo: OCR lớp chữ trong PDF (trái chuẩn đầu ra), chế độ sách/whiteboard/card visit (không có trong việc), xóa ngón tay (giấy đặt trên bàn), xuất workflow cloud khác Drive.

## Cập nhật 10/11/2026 — che nền còn sót theo mép giấy thật (1.0.65)

CamScanner và các app trong khảo sát chỉ cắt theo tứ giác: với sổ rách mép hay hai trang lệch nhau, nêm mặt bàn nằm trong tứ giác vẫn còn trên trang. SmartDoc từ 1.0.65 đi thêm một bước sau khi đã có tứ giác (`PaperMatte.swift`):

- Dò mép giấy thật theo từng đường đọc vuông góc với cạnh tứ giác, từ cạnh đi vào tới 14 % chiều trang. Nền của mỗi đường là bảng vài màu lấy ở vành 1–4 % ngoài tứ giác, nên mặt gỗ, nẹp bàn, khay nhựa đều tự thành "nền" mà không cần biết trước màu.
- Phần nền giữa cạnh tứ giác và mép giấy được tô trắng trên ảnh gốc trước khi nắn; tứ giác thu vào sát giấy. Chữ không xê dịch, khác với nắn theo mép.
- Không bao giờ tô thứ không mang màu nền; màu nào cũng là màu bên trong trang thì không được làm nền (ca thật: góc bìa đỏ thò ra ngoài tứ giác).

Số đo trên 196 ảnh gốc thật (127 trang GCN, 69 thẻ) và các giới hạn ghi trong `COLLABORATION.md`, mục 1.0.65. Thẻ căn cước được lợi thêm: bốn góc bo tròn không còn tam giác nền.

Việc kế tiếp cùng hướng: (1) lệnh cắt lại theo mép giấy cho trang đã lưu, từ ảnh gốc còn giữ (như "Làm rõ lại n trang"), chờ người dùng quyết; (2) nắn mép cong về cạnh thẳng (`PaperFlattener`, phiên khác đang làm), chạy sau bước tô này; (3) bảng trên ghi "Xóa ngón tay tự động: không cần", nhưng bước tô đã bỏ được ngón tay thò từ ngoài vào ở mức thô (tô trắng), cần xem trên ảnh thật trước khi coi là tính năng.
