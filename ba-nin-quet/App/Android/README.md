# Bá Nin Quét cho Android

Bản chuyển của app iPhone **Bá Nin Quét** (trước là SmartDoc Scanner; dự án Xcode `SmartDocPhone`, `App/iOS`) sang Kotlin + Jetpack Compose. App độc lập: chụp GCN / GT theo lô ngày `dd.MM.yy`, cắt theo tờ giấy và thẻ, chấm chất lượng ảnh, đọc số seri trên máy, xuất PDF / ZIP.

## Trạng thái theo giai đoạn

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| 1 | Khung app, camera có khung giấy trực tiếp, cắt giấy / thẻ, chấm ảnh, lô ngày, đọc seri, sửa trang, xuất PDF / ZIP | Xong |
| 2 | Gửi hồ sơ lên máy chủ trung tâm Bá Nin qua Internet (đăng nhập Google, dự phòng mã QR ghép một lần; Hoàn tất, chụp bổ sung, GT hồ sơ khác, CCCD + chữ ký, ký bù, lô đơn, chế độ tripod). Máy chủ tiếp nhận 8510 trong Wi-Fi đã bỏ (16/11/2026) | 15–16/11/2026 — test đơn vị; chưa thử máy thật |
| 3 | Đơn đăng ký đất đai: địa bàn, ba mẫu đơn, bảng thửa, CCCD + đọc QR, chữ ký, xem / in PDF, xuất ZIP lô đơn | Xong |
| 4 | Bản đồ: tải tờ về máy từ máy chủ trung tâm (tờ 2 cấp mọi bộ, mặc định) hay kho Drive GTDD (theo bộ), xem tờ, chạm thửa, tìm tờ / thửa / chủ | Xong; tờ 2 cấp từ máy chủ 16/11/2026 — test đơn vị, chưa thử máy thật (tuyến `ban-do/dien-thoai` đã có trên máy chủ: `trung_tam/routers/ban_do.py` của kho chung) |
| 5 | Tải PDF lô / lô đơn lên Drive: gốc là thư mục xã của kho Bá Nin thì vào thẳng thư mục thôn, gốc khác như iPhone (bản Windows lấy về bằng nút Nhập dữ liệu cũ) | Xong (chưa thử tải lô thật lên Drive) |
| — | Tự cập nhật từ máy chủ trung tâm (mục *Tự cập nhật*): hỏi bản mới lúc mở app và ở ô Kiểm tra bản mới, bấm Cập nhật mới tải APK, so băm SHA-256 và hiện ghi chú phát hành khi máy chủ có, mở trình cài của Android; số bản ghi một nơi | 17/11/2026 — test đơn vị + máy ảo với máy chủ thật; chưa thử cài đè thật; so băm + ghi chú mới kiểm bằng test đơn vị |

App này khác app iPhone / Mac / Windows ở đâu: bảng **Tính năng theo nền tảng** trong [docs/features.vi.md](../../docs/features.vi.md).

## Bộ công cụ

- Android SDK (platform 37, build-tools 37), JDK 17+ (JBR của Android Studio dùng được). Gradle 9.9.1 qua `gradlew`.
- AGP 9.5.1, Kotlin 2.4.21 (Kotlin có sẵn của AGP 9 + plugin Compose), Compose BOM 2026.09.00, CameraX 1.6.2, ML Kit Text Recognition 16.0.1 và Barcode 17.3.0 (mô hình đóng gói trong app, chạy offline), OkHttp 5.5.1 (test: MockWebServer, okhttp-tls), Play Services Auth 22.0.0 (đăng nhập Google cho Drive).
- `minSdk 26`, `targetSdk 36`, mã gói `com.stephhoang.smartdoc.phone` (giữ tên cũ như bundle ID của iPhone; tên hiện là *Bá Nin Quét*).

## Lệnh

Chạy từ `ba-nin-quet/App/Android/` (Windows: `gradlew.bat`). Lần đầu tạo `local.properties` với `sdk.dir=<đường dẫn SDK>`.

```bash
./gradlew testDebugUnitTest      # test đơn vị (JVM)
./gradlew assembleDebug          # app/build/outputs/apk/debug/app-debug.apk
./gradlew installDebug           # cài lên máy / emulator đang cắm
```

Bản release ký bằng khóa phát hành riêng khi `local.properties` có `banin.signing=<đường dẫn file .properties>` (hoặc biến môi trường `BANIN_QUET_SIGNING`); file đó ghi `storeFile`, `storePassword`, `keyAlias`, `keyPassword` và nằm ngoài git (máy chính: `.secrets/ba-nin-quet-android.properties` + `.jks` của kho Bá Nin). Đường dẫn có dấu trong file `.properties` phải viết dạng `á` (Java đọc file `.properties` theo ISO-8859-1). Không có thì `assembleRelease` ra bản chưa ký.

```bash
./gradlew assembleRelease        # app/build/outputs/apk/release/app-release.apk
```

**Số bản** ghi một nơi — dòng `versionName` trong `app/build.gradle.kts`; `versionCode` tính từ đó. Cách tăng khi phát hành: mục *Số bản và phát hành*.

**Cấu hình địa bàn** đóng vào APK: `local.properties` có `banin.diaBan=<thư mục gốc Bá Nin có scripts/ và data/>` (hoặc biến môi trường `BANIN_DIA_BAN`; Python khác `python` thì `banin.python=`) → mỗi lần dựng, task `xuatDiaBan` chạy `python -X utf8 <gốc>/scripts/xuat_dia_ban_app.py --goc <gốc> --ra build/generated/diaBan/dia_ban/dia_ban.json` (mọi địa bàn trong `data/`, như trang Quản trị) và đóng thành `assets/dia_ban/dia_ban.json`. Không khai thì APK không kèm cấu hình: app chỉ có địa bàn sau khi ghép nối máy chủ trung tâm (`GET /api/v1/dia-ban/{id}/cau-hinh-app`). Script chạy lỗi thì dựng dừng.

AGP kiểm đường dẫn dự án và có thể từ chối dựng trên Windows khi đường dẫn có ký tự không phải ASCII (thư mục có dấu tiếng Việt). Bản này dựng trong worktree ở thư mục không dấu (`C:\Users\<tên>\dev\…`); chưa thử trong thư mục gốc có dấu.

## Cấu trúc

```
app/src/main/java/com/stephhoang/smartdoc/
  core/                 Kotlin thuần, test JVM được
    Naming.kt           Serial, tên lô dd.MM.yy, tên file <seri>-GCN.pdf
    Models.kt           Batch / CaseRecord / PageRecord — cùng trường với Models.swift
    ManifestCodec.kt    manifest.json như JSONEncoder của Swift (sortedKeys, ISO 8601 tròn giây, UUID hoa)
    SwiftJson.kt        bộ ghi JSON kiểu Swift
    BatchStore.kt       <gốc>/<UUID lô>/manifest.json + pages/, ghi qua file tạm + fsync + đổi tên
    SerialScan.kt       quy tắc đọc seri của SerialReader.swift (biến thể, phiếu, trang nội dung, bìa dọc, tự đặt / gợi ý)
    ExportCheck.kt      chặn / cảnh báo trước khi xuất lô
    image/Raster.kt     ảnh thuần Kotlin: Lab, Gauss, Otsu, hình thái, vùng liên thông, bao lồi, Douglas–Peucker,
                        gradient màu Lab + cạnh kiểu Canny (ColorGradient)
    image/PaperFinder.kt tìm tờ giấy (cat_giay.py của Bá Nin) và thẻ ID-1 (theo cạnh màu, mục "Cắt thẻ căn cước")
    image/Quality.kt    chấm ảnh (anh.cham_anh, cccd.danh_gia) + màu khung trực tiếp
  banin/                gửi lên máy chủ trung tâm Bá Nin (giai đoạn 2)
    BaNinProtocol.kt    liên kết ghép trong mã QR, JSON trả về, kế hoạch gửi một hồ sơ (tạo / xóa / gửi / thay / mã / Hoàn tất)
    BaNinApi.kt         BaNinError (câu `loi` + mã `ma` của máy chủ), phần API hàng gửi cần (để test bằng máy chủ giả)
    TrungTamClient.kt   API /api/v1/... qua OkHttp, phiên Bearer, khóa gửi lặp; cả lệnh chế độ tripod
    TrungTamTripod.kt   vòng chế độ tripod: bật, hỏi lệnh (long-poll), chụp + gửi, mất mạng thì hỏi lại, máy khác bật thì dừng
    TrungTamForms.kt    gửi lô đơn
    BaNinStore.kt       ghép nối + liên kết hồ sơ máy ↔ máy chủ (<gốc>/BaNin/, không ghi vào manifest)
    BaNinSync.kt        hàng gửi: tính lại việc từ lô + liên kết mỗi lần chạy, gửi lại an toàn nhờ khóa op
    BaNinService.kt     chạy hàng gửi ở nền, lùi dần khi mất mạng, dừng khi phải ghép nối lại
    AppUpdate.kt        tự cập nhật: so số bản, hỏi bản máy chủ đang phát (`ban-app/android-apk`), tải APK — Kotlin thuần
    AppUpdateService.kt tự cập nhật phần Android: trạng thái, kiểm APK đã tải, mở trình cài
  core/form/AreaConfig.kt  cấu hình địa bàn của Bá Nin (đọc JSON, ghép bản máy chủ với bản trong APK, ra `LandLocality` cho đơn)
  core/form/               đơn đăng ký đất đai (giai đoạn 3): LandForm / LandFormRecord / LandLocality như lõi Swift,
                        JSON trong manifest, đánh số đơn cùng thửa, gõ nhanh thửa, QR căn cước, kiểm trước khi xuất,
                        LandFormComposer (điền mẫu + dàn trang)
  core/docx/           bộ dựng đơn chuyển từ lõi Swift: DocxPackage (zip + DOM), DocxFiller (điền mẫu Word),
                        DocxBody (đọc thân văn bản), DocxLayout (ngắt dòng, căn đều, bảng, chia trang, thu nhỏ ≤ 18 %)
  core/drive/DriveClient.kt  Drive API v3 qua OkHttp (liệt kê có lật trang, tải về qua file tạm, tạo thư mục, tải lên resumable
                        từng khúc 5 MiB, thử lại lệnh đọc khi Drive bận)
  core/drive/DriveUploader.kt  đường thư mục (kho: dau_vao/…/<thôn>/, khác: <ngày>/<thôn>/), tìm / tạo, bỏ qua file cùng tên cùng md5, báo xung đột, không ghi đè / xóa
  core/drive/UploadCache.kt    giữ đúng byte PDF đã tải theo dấu vân nguồn (PDF dựng lại có giờ khác → md5 khác)
  drive/GoogleAccount.kt  đăng nhập Google (AuthorizationClient): drive.readonly cho bản đồ, drive khi tải lên
  drive/DriveUpload.kt  thư mục gốc theo Gmail, thôn của lô, dựng file + tải nền, đánh dấu lô đã tải
  core/map/             bản đồ (giai đoạn 4): MapData (đọc tờ JSON Bá Nin, chạm thửa, đỉnh theo chiều kim đồng hồ từ Tây Bắc,
                        tìm tờ/thửa/chủ không dấu, chỉ mục _chi_muc.json), MapSync (Drive: tìm địa bàn, bộ, tải tờ đổi theo md5),
                        ServerMap (máy chủ trung tâm: cách xem tờ 2 cấp / một bộ, tải tờ đổi theo phien_ban)
  map/MapService.kt     chọn nguồn (máy chủ / Drive), cách xem / bộ, tải tờ nền
  form/FormService.kt   địa bàn + những gì app nhớ, lô đơn theo ngày, đọc QR thẻ (ML Kit), PDF đơn, ZIP lô đơn
  media/                phần dùng Android: Images (giải mã, EXIF, nắn phối cảnh), PageProcessor, SerialOcr (ML Kit), PdfExport,
                        DocxPdf (vẽ bản dàn trang ra PDF bằng PdfDocument, đo chữ bằng Paint)
  ui/                   Compose: Root (4 khu), FloatingTabBar (thanh dưới nổi + nút chụp), Common (màu / chủ đề / nhóm ô iOS), Home, Lot, Case, Page, Camera, Settings, BaNinPair (QR), BaNinViews,
                        FormScreens (tab Đơn), FormsScreen (đơn trên máy tính Bá Nin), Signature, MapScreens (tab Bản đồ), DriveScreens (tải lên Drive),
                        AppUpdateViews (ô bản app ở Cài đặt, hộp Có bản mới)
  AppModel.kt           điều phối: lưu ảnh, đọc seri nền, sửa trang, xuất
app/src/main/assets/fonts/  Liberation Serif 2.1.5 (SIL OFL 1.1, giấy phép kèm bên cạnh)
```

Dữ liệu: `<filesDir>/SmartDoc/Batches/<UUID>/`, cùng bố cục và `manifest.json` (schema 9) với app iPhone / Mac.

## Giao diện (theo app iPhone)

Từ 14/11/2026 giao diện Compose làm theo SwiftUI của iPhone (`ui/Common.kt`, `ui/FloatingTabBar.kt`), chức năng và chữ giữ nguyên:

- **Thanh dưới nổi** dạng viên thuốc: Scan · Đơn | **nút chụp tròn ở giữa** | Bản đồ · Cài đặt. Khu đang mở đổi biểu tượng viền sang đặc, có viên nền mờ, rung nhẹ khi đổi khu; chạm lại khu đang mở là về màn gốc. Nút chụp: ở khu Đơn mở đơn mới và chụp căn cước, ở khu khác quét sổ vào lô đang mở (không thì lô hôm nay). **Giữ lâu nút chụp** mở việc của khu đang mở — Scan: *Quét sổ*, *Nhập ảnh GCN*, *Chụp bổ sung (Bá Nin)*, *Chế độ tripod* (hai mục sau khi đã ghép nối); Đơn: *Chụp căn cước làm đơn*, *Đơn mới để trống*, *Chế độ tripod* (khi đã ghép nối). Thanh hiện ở màn gốc các khu và màn lô / lô đơn.
- **Khu Scan** chỉ có ô *Tìm theo số seri* và danh sách lô (lô mới nhất trên cùng, "Hôm nay" màu nhấn, dòng phụ "N hồ sơ · M trang · K cần xem lại" màu cam). **Màn lô**: hồ sơ mới chụp trên cùng, ảnh bìa 44 × 60, dòng nhắc cam (Thiếu bìa GCN / Xác nhận seri / Chưa có seri), "GCN n · GT n" (GT 0 màu cam).
- **Khu Đơn** (như `FormListView`): ô *Họ tên, mã hồ sơ, số căn cước* ở đầu (tìm đơn trong mọi lô theo họ tên, mã hồ sơ, số CCCD, thôn, điện thoại; kết quả theo lô), các lô đơn (mới nhất trước, "Hôm nay"), dòng *Đơn trên máy tính (Bá Nin)*. Địa bàn làm đơn chuyển sang **Cài đặt › Đơn** (như "Cài đặt đơn" của iPhone) và menu "…" của màn đơn. **Khu Bản đồ**: ô tìm ở đầu, nhóm địa bàn (Tải lại / Đổi cách xem khi lấy từ máy chủ; Đổi địa bàn / Đổi Gmail khi lấy từ Drive), danh sách tờ.
- **Cài đặt** chia nhóm ô trắng kiểu iOS, mỗi ô có biểu tượng màu, chỉ những gì người dùng thường cần (gọn lại 16/11/2026): **Tài khoản** (Gmail đang đăng nhập, Địa bàn — chạm để đổi, Tự gửi hồ sơ mới, **Thôn** — thôn của hồ sơ quét mới, một dòng, chạm thả danh sách ngay dưới dòng rộng bằng thẻ, Chế độ tripod, Đăng nhập / Đăng xuất), Chụp (Cắt theo giấy), Đơn (Địa bàn làm đơn — **chỉ khi chưa đăng nhập máy chủ**; đã đăng nhập thì địa bàn làm đơn tự theo Địa bàn của Tài khoản, nhận từ `cau-hinh-app` mỗi lần đăng nhập / đổi địa bàn, nên Cài đặt chỉ còn một ô địa bàn), Ứng dụng, Lưu trữ, **Nâng cao**, bản app (ô *Bá Nin Quét* ghi bản đang chạy, ô **Kiểm tra bản mới**, và ô **Có bản mới: <bản>** khi máy chủ phát bản mới hơn — mục *Tự cập nhật*). Câu chú thích dài, địa chỉ máy chủ, tên máy, SHA-1 không còn ở màn chính. **Cài đặt › Nâng cao**: máy chủ, tên máy, *Đăng nhập bằng mã QR / liên kết*, Google Drive (thư mục tải lên, Đổi Gmail, tên gói, SHA-1, Chép SHA-1). **Tự quyết**: mục Nâng cao cho mọi người (không phân theo quyền quản trị viên — app không biết vai trò của Gmail, và người dùng thường đôi khi vẫn cần ghép bằng mã QR khi không đăng nhập Google được). Màn đăng nhập chỉ hiện *Đăng nhập bằng Google*; mã QR, liên kết ghép, địa chỉ máy chủ, tên máy sau nút **Cách khác (mã QR, máy chủ)** (bản dựng không có đăng nhập Google thì mở sẵn). Test `SettingsTextTest` kiểm trên mã nguồn: màn chính không còn chữ kỹ thuật. Nhóm *Ứng dụng*: **Chủ đề** *Giáng sinh* (mặc định: màu nhấn đỏ Noel, tuyết rơi nhẹ ở đầu khu Scan) / *Mặc định* (xanh dương iOS); **Giao diện** *Theo máy* / *Sáng* / *Tối*. Nhớ trong `SharedPreferences` `giao_dien`.
- **Màn lô đơn** (như `FormLotView`): tên lô giữa thanh trên; nút Xuất và chia sẻ, Drive, "…" (*Đơn mới vào lô này*, thứ tự *Mới nhất trước* / *Cũ nhất trước* / *Theo họ tên* — nhớ trong máy, *Xóa lô*). Đầu nhóm "N đơn · K cần sửa"; mỗi đơn: ảnh mặt trước căn cước (chưa có thì hình tờ đơn), họ tên đậm (chưa có: "Đơn chưa có tên"), "Tờ 5 · Thửa 317 · thôn", rồi ngày giờ + số trang — đơn chưa xuất được thì dòng cam nói thiếu gì (*Chưa chọn địa bàn*, *Thiếu tờ, thửa*, *Chưa chọn thôn*). Giữ lâu một đơn để *Xóa đơn*. Dưới nhóm: điều cả lô (chưa có GT, chưa ký, mã trùng…). Đơn mới bằng nút chụp giữa thanh dưới (bỏ nút "Đơn mới" ở đáy, bị thanh nổi che). Cuối mọi màn cuộn có thanh dưới đều chừa khoảng trống (`TabBarSpacer`) để ô cuối không nằm dưới thanh.
- **Màn hồ sơ** (như `CaseView` / `CaseNameSection`): nhóm *Số seri* là ô gõ điền sẵn số đã đọc hay số gợi ý, nút Đọc lại (khi chưa chắc), nút *Xác nhận* / *Lưu tên* chỉ hiện khi có gì để lưu, trạng thái đọc ở dưới nhóm; chưa có GCN thì "Chờ GCN". Nhóm *Máy chủ Bá Nin*. Mục GCN / GT là lưới trang cùng hình (số trang ở góc), ô viền đứt "+" cuối mục chụp thêm đúng loại; chia sẻ PDF, nhập ảnh ở đầu mục. Xóa hồ sơ trong menu "…".
- **Màn xem trang** (như `PageViewer`): nền đen, "GCN 1/3" giữa trên, nút đóng; dưới là Xoay, Sang GCN/GT, Sắp xếp (Trang lên trước / Trang xuống sau), Xóa trang, và nút mắt (bản cắt ↔ ảnh gốc) ở góc trên khi trang có cả hai bản.
- **Camera** (như `CameraScreen`): nền đen; trên là tên hồ sơ + "GCN n · GT n" và nút Đóng / Xong; chọn GCN / GT dạng phân đoạn, viên *Cắt theo giấy* (bật thì vàng); lời nhắc là viên nhỏ trên khung hình; dưới là ảnh vừa chụp, nút chụp vòng trắng (vòng quay khi đang lưu), *Hồ sơ kế* (đang tự gửi Bá Nin: *Hoàn tất + kế*).
- **Màn đơn** (như `FormEditorView`): nhóm đầu — dòng *Thôn* (chạm chọn trong danh sách, chưa chọn thì dấu cam), mã hồ sơ, mẫu đơn dạng phân đoạn *Đất ở · NN 1 thửa · NN nhiều thửa*; chưa có địa bàn thì dòng *Khai địa bàn*. Dải ba ô cỡ thẻ: mặt trước, mặt sau căn cước (ô trống viền đứt, chạm là chụp; có ảnh thì chạm để xem trang) và chữ ký (trống: chạm ký; đã ký: *Ký lại* / *Bỏ chữ ký*). Rồi các mục tiêu đề lớn *1. Người sử dụng đất*, *2. Thửa đất* (mẫu nhiều thửa: dòng mẫu chung + bảng Tờ · Thửa · Diện tích, nút bàn phím ở tiêu đề để dán / gõ nhanh), *3. Giấy tờ nộp kèm* (ba dòng), ngày làm đơn dưới nhóm. Mỗi ô có nhãn nhỏ phía trên, ô gõ không viền; ô có danh sách (địa chỉ theo thôn, thời hạn, nguồn gốc, mã loại đất) có nút mũi tên tròn. Thanh trên: họ tên ở giữa, "…" (*Xem đơn*, *Địa bàn làm đơn*, *Xóa đơn*), nút In. Vẫn tự lưu khi ngừng gõ (không có Sửa / Lưu như iPhone).
- **Ký** (như `FormSignaturePad`): cả màn là tờ giấy trắng xoay ngang, ẩn thanh hệ thống; dòng ký xám có dấu × và họ tên người làm đơn dưới dòng (chỉ để canh); trên cùng bốn nút tròn *Đóng*, *Hoàn tác*, *Xóa hết*, *Lưu* (màu nhấn). Đóng khi đã ký mà chưa lưu thì hỏi "Bỏ chữ ký chưa lưu?". Đóng xong app về dọc (máy nằm phẳng trên bàn cảm biến không xoay lại được, trước đây app kẹt ở ngang).
- **Đơn trên máy tính**: nhóm *Đơn đang mở* (họ tên · số CCCD đọc ở máy chủ, rồi ba dòng Mặt trước / Mặt sau / Chữ ký: Đạt xanh, nên chụp lại cam, chạm để chụp / ký), nhóm *Ký bù đơn đã lưu* (*Xem đơn chưa ký* rồi danh sách); mất kết nối là dòng lỗi cam ở đầu, đang hỏi máy tính có vòng quay. **Địa bàn làm đơn**: nhóm cập nhật từ máy chủ, các địa bàn (✓ đang làm), thôn của địa bàn đang làm. **Chọn địa bàn bản đồ**, **Thư mục Drive để tải lên**, **Chụp bổ sung** cũng thành các nhóm ô (bỏ thẻ và nút to ở đáy).
- **Bàn phím** mở: vùng nội dung thu lên trên bàn phím, ô đang gõ trong màn cuộn tự cuộn lên cho thấy (trước đây bàn phím che ô, ví dụ bảng thửa), thanh dưới nổi ẩn như iOS.
- Tiêu đề màn con nằm giữa thanh trên như thanh điều hướng của iPhone (trừ màn tờ bản đồ: thanh có ô tìm thửa).
- **Ghép nối máy chủ**: nhóm *Quét mã QR* (khung camera, lời nhắc dưới nhóm), nhóm *Hoặc dán liên kết ghép* (Liên kết / Tên máy), dòng *Ghép nối*; đang ghép nối và lỗi là nhóm trên cùng.
- **Thanh trạng thái, thanh điều hướng** theo giao diện của app (không theo máy): app tối thì biểu tượng sáng, thanh điều hướng đen; app sáng thì biểu tượng tối, thanh điều hướng xám nhạt như nền. Camera, xem trang luôn biểu tượng sáng trên nền đen (`DarkSystemBars`).
- Màu nền nhóm, màu ô, đường kẻ, chữ phụ theo bảng màu hệ thống của iOS (sáng / tối); cỡ chữ theo thang chữ iOS.

## Khác app iPhone (giai đoạn 1)

- Không có Vision: tìm giấy bằng thuật toán của máy chủ Bá Nin viết lại bằng Kotlin (không OpenCV), tìm thẻ bằng bộ tìm theo cạnh riêng (mục dưới), đọc chữ bằng ML Kit.
- Chọn rõ GCN / GT trên camera, chưa tự xếp loại giấy; chưa làm rõ màu, chưa cắt lại bốn góc bằng tay (có đổi bản cắt ↔ ảnh gốc).
- Quy tắc tự đặt tên giữ nguyên của iPhone (một ứng viên, ≥ 2 phiếu, tin cậy ≥ 0,99, tiền tố 2 chữ). Độ tin cậy ML Kit thường thấp hơn Vision nên phần lớn hồ sơ sẽ ở mức *gợi ý*, người dùng bấm Xác nhận; chỉnh ngưỡng sau khi đo trên máy thật.
- Lời nhắc chất lượng (ít điểm ảnh / mờ / tối, lóa / thẻ nhỏ / chạm mép) chỉ giữ trong phiên chạy, không ghi vào manifest.

## Cắt thẻ căn cước

Ảnh GT cắt theo thẻ ID-1 (85,6 × 54 mm) về 1012 × 638 (`PageProcessor`); khung trực tiếp trên camera dùng cùng bộ tìm ở 360 px. Bản đầu chuyển khung theo màu nền của `cccd.py` (màu nền = trung vị dải mép ảnh); trên điện thoại thật (14/11/2026) nó không cắt được thẻ đặt trên vải trắng sáng không đều có sàn tối ở mép, hay trên tranh nhiều màu. `PaperFinder.findCard` nay tìm theo cạnh:

- Tìm trên ảnh 500 px: gradient màu Lab (thẻ xanh nhạt trên nền trắng chênh màu nhiều hơn chênh sáng), cạnh kiểu Canny ở năm ngưỡng, không dưới 3 × mức vân tại chỗ — trung vị gradient của ô ~16 px chứa điểm, không quá trung vị cả ảnh (vân vải, gỗ, cỏ trong tranh không thành cạnh, mà mép mờ giữa thẻ và lề giấy trắng trên trang tranh rậm vẫn giữ). Mỗi ngưỡng cho hai mặt nạ: viền cạnh khép kín và vùng kín giữa các cạnh.
- Mỗi vùng → tứ giác diện tích lớn nhất trên bao lồi. Vùng không ra tứ giác (viền thẻ dính ngón tay, cả khi tay đi từ ngoài khung vào) thì thử lại sau khi "mở" hình thái cắt phần lồi mảnh; vùng kín chạm mép khung qua một đoạn ngắn (thẻ liền dải lề giấy trắng chạy suốt khung) cũng thử bản đã cắt. Rồi bám từng cạnh vào đường thẳng có nhiều điểm gradient cùng hướng nhất (cạnh thẻ chạy suốt thắng hàng chữ, ô ảnh, rìa bóng đổ) → nhận khi tỉ lệ gần 1,585, hai cạnh đối lệch ≤ 12° và cả bốn cạnh có cạnh thật (trung bình ≥ 85 %, cạnh yếu nhất ≥ 65 % điểm mẫu).
- Khung bao một khung khác to gần bằng mà hai đầu dải chênh không có cạnh thật (thẻ + dải lề giấy, vệt nền chạy dài quá thẻ) → bỏ khung bao.
- Thẻ nhạt trên tường trắng có vân (ca hỏng thứ ba trên S22, 14/11 21:08): mép thẻ chỉ gấp 3–5 lần vân tường, đáy thẻ trùng màu tường. Chuỗi cạnh yếu không nối tới điểm mạnh vẫn giữ khi trải dài ≥ 4 % cạnh ngắn ảnh; ngưỡng thấp nhất thêm một mặt nạ viền đóng khe 17 px (mép đứt quãng gộp với chữ, ô ảnh thành một khối thẻ). Khung lệch tỉ lệ 4,5–20 % (cả tỉ lệ thật lẫn trên ảnh) thì kéo cạnh có chữ chạm sát phía trong ra cho đủ 85,6 : 54 — như `_bu_ti_le` của `cccd.py`: mép dưới mờ bám vào dòng chữ cuối. Thẻ nằm riêng trên nền trơn (dải nền cách mép 6–12 % ngoài mỗi cạnh yếu gần như không có cạnh) thì nhận với ngưỡng đỡ cạnh thấp hơn (trung bình ≥ 70 %, cạnh yếu nhất ≥ 50 %, không kể cạnh đã kéo; hai cạnh đối lệch ≤ 5°); bằng chứng yếu nên tỉ lệ phải gần đúng (lệch ≤ 2,5 %, lệch 2,5–4,5 % thì bù tỉ lệ trước) — ảnh thật 22:33 có khung lệch 3,5 % mép dưới nằm trên dòng địa chỉ cuối, không bù thì cắt mất dòng đó. Ứng viên có cạnh yếu mà ngay ngoài lại có cạnh (mép thật nằm ngoài) xếp sau. Ảnh chụp không thấy thẻ ở 500 px thì tìm lại ở 360 px (mép mờ có khi liền nét ở ảnh nhỏ) rồi vẫn bám lại ở 1000 px.
- Chọn ứng viên đỡ cạnh tốt nhất; khung to hơn hẳn bao trọn nó thì lên khung đó (ô ảnh trên thẻ cũng ra tứ giác); khung to hơn ít mà dải chênh cùng màu phía trong thẻ thì cũng lên (khung nhỏ bám nhầm dòng chữ gần mép — cắt mất chữ tệ hơn thừa nền); hai thẻ rời cỡ tương đương → không đoán. Ảnh chụp bám lại cạnh ở 1000 px cho góc chính xác.
- Không chắc thì giữ toàn ảnh như trước (lý do hiện trên trang: "không thấy viền thẻ", "có hai vật cỡ tương đương").

Thử trên cảnh dựng giả (`CardScenes` trong test: thẻ khối màu, không chữ / ảnh / số thật; vải trắng sáng không đều có sàn tối, mặt sau thẻ trên vải trắng, gỗ, tranh nhiều màu, thẻ 5 % trên thảm, ngón tay che mép, tay cầm thẻ từ ngoài khung, ảnh nhòe, thẻ 35 %, ca hỏng thứ hai trên S22: ảnh dọc, thẻ ~85 % bề ngang nằm trên trang sách tranh màu đậm, mép trên sát dải lề giấy trắng chạy suốt khung, vệt lóa — thêm bản cỏ phủ kín, vân đậm; ca thứ ba: thẻ nhạt ~36 % bề ngang trên tường trắng có hạt vân, đáy thẻ trùng màu tường, dải tối ngang phía trên, vệt tối bên phải, dây trắng cong phía dưới, lóa): ảnh chụp lệch góc ≤ 2 px / 1000 px, khung 360 px ≤ 3,5 px (quy về 1000 px); vải / tranh / gỗ / thảm / trang sách tranh / tường không thẻ, thẻ chạm mép khung, hai thẻ → giữ toàn ảnh. 120 cảnh ngẫu nhiên (nền × mặt × cỡ 5–15 % × xoay ±35° × phối cảnh × ngón tay): ảnh chụp đúng 114, lệch 5–8 px 2, cắt sai 0, giữ toàn ảnh 4 (trước ca thứ ba: 110 / 1 / 0 / 9; bộ cũ theo màu nền: đúng 45, cắt sai 21, giữ 54); khung 360 px đúng 98, lệch 7–10 px 5, cắt sai 0, giữ 17 (trước: 96 / 3 / 3 / 18). Ảnh khung xem trước chụp trên S22 (thẻ thật, ngoài repo): trước "không thấy viền thẻ", nay cả ảnh lẫn khung 360 px ôm sát bốn mép thẻ. Thử tay (ngoài repo) bằng 20 mặt thẻ căn cước thật đã cắt, dán lên nền giả: 60 cảnh → đúng 40, sai 0, giữ toàn ảnh 20 (gần hết là tranh hoặc ngón tay). Khung 360 px trên JVM trung bình 45 ms, nặng nhất 88 ms (nền tranh); bản trước ca thứ ba 43 / 85 ms đo cùng lượt. Ảnh chụp trung bình ~170 ms (trước ~145 ms). Còn yếu: tranh rối và ngón tay che sâu thường giữ toàn ảnh. Test: `CardFinderTest` (cùng `PaperFinderTest` cũ).

## Gửi lên máy chủ trung tâm Bá Nin (giai đoạn 2)

Máy chủ: `trung_tam/` của Bá Nin (Internet, HTTPS chứng chỉ công khai: `https://app.banin.id.vn` từ 16/11/2026; tên cũ `https://129-221-140-229.sslip.io` vẫn chạy song song, cùng máy) — gửi từ bất cứ đâu, không cần cùng Wi-Fi, không cần máy quản trị bật. Cài đặt → Tài khoản (địa chỉ máy chủ ở Cài đặt › Nâng cao). Máy chủ tiếp nhận 8510 trong Wi-Fi (ghép PIN, `BaNinClient`) đã bỏ khỏi app (16/11/2026): điện thoại đã ghép 8510 mở bản mới thì coi như chưa ghép, quét mã QR của máy chủ trung tâm để ghép lại; liên kết hồ sơ đã gửi lên 8510 bị bỏ lúc ghép, hồ sơ chưa gửi được gửi lên máy chủ trung tâm. App chỉ đi HTTPS (bỏ `usesCleartextTraffic`). **Đổi tên miền** (16/11/2026): máy chủ trung tâm có tên `app.banin.id.vn`, tên `129-221-140-229.sslip.io` vẫn chạy (cùng máy Oracle, cùng phiên). App đọc tên cũ ra tên mới ở mọi chỗ (`BaNinProtocol.currentServer`): máy đã đăng nhập bằng tên cũ, mã QR / liên kết ghép `https://<máy chủ>/?ghep=…` của tên nào cũng được, ô Máy chủ gõ tên cũ. **Tự quyết**: tự chuyển, không bắt đăng nhập lại — phiên ở máy chủ là một, chỉ tên miền đổi; máy chủ khác (tự gõ) giữ nguyên.

- **Đăng nhập bằng Google** (16/11/2026, nút chính của màn đăng nhập): Credential Manager (`GetSignInWithGoogleOption`, người dùng tự chọn Gmail) lấy ID token có audience = client Web của máy chủ, gửi `POST /api/v1/dang-nhap/google` `{id_token, thiet_bi: {ten, loai: "android"}, thiet_bi_id?}` → phiên Bearer. Trả lời không kèm địa bàn: app đọc `GET /api/v1/dia-ban` — một địa bàn thì chọn luôn, nhiều thì hiện danh sách để chọn, không có thì báo "Gmail chưa được cấp địa bàn nào — nhờ quản trị cấp". Gmail chưa có trong danh sách người dùng → 403 `chua_duoc_cap`, hiện nguyên câu `loi` kèm Gmail đang thử. Ô **Máy chủ** (chạm để sửa, sau nút *Cách khác*) mặc định theo bản dựng. Cài đặt → Tài khoản hiện Gmail đang đăng nhập, **Địa bàn** (chạm để đổi, giữ phiên) và **Đăng xuất** (`POST /api/v1/dang-xuat` ở nền).
  - Cấu hình bản dựng (`gradle.properties`, ghi đè được trong `local.properties`): `banin.googleServerClientId` = client "Web application" của dự án Google Cloud chứa máy chủ (mã công khai; trống → ẩn nút Google, chỉ còn mã QR), `banin.trungTamUrl` = máy chủ mặc định (`https://app.banin.id.vn`). Vào `BuildConfig.GOOGLE_SERVER_CLIENT_ID` / `TRUNG_TAM_URL`.
  - Google nhận app theo OAuth client loại **Android** (tên gói `com.stephhoang.smartdoc.phone` + SHA-1 khóa ký, hiện ở Cài đặt › Nâng cao → Google Drive) trong **cùng dự án** với client Web — cùng cơ chế với đăng nhập Drive. Thiếu thì app báo "Google chưa nhận app này để đăng nhập…". Máy chủ phải có client Web này trong `TRUNG_TAM_GOOGLE_CLIENT_IDS`.
- **Ghép nối bằng mã QR một lần** (đường dự phòng, giữ nguyên): trang Tiếp nhận / Nhập đơn của app Bá Nin trên máy tính (Nơi làm = Máy chủ trung tâm) hiện mã QR `https://<máy chủ>/?ghep=<mã>` (hạn 10 phút, dùng một lần, gắn địa bàn đang chọn); quét ở màn Ghép nối (hoặc dán liên kết vào ô Liên kết). Mã khác (QR căn cước, trang web) báo "không phải mã ghép của Bá Nin" ngay dưới khung. Điện thoại nhận phiên của chính người tạo mã (`POST /api/v1/dang-nhap/ma-ghep`), phiên gửi bằng `Authorization: Bearer`; phiên hết hạn (401) → app báo ghép nối lại. Đăng nhập Google ngay trên điện thoại cần OAuth client loại Web — chưa có.
- **Quét mã QR ghép nối**: khung phân tích ~1280×720 và tự phóng to khi mã nhỏ (ML Kit đề xuất mức phóng) — quét được mã trên màn hình máy tính từ xa hơn. Đọc đúng mã thì rung, hiện "Đang ghép nối với <địa chỉ>…" ở đầu màn; lỗi hiện thành thẻ ở đầu màn. Không mở được camera thì báo, dán liên kết vẫn được.
- **Lưu lô trước, gửi từng trang sau** (người dùng chốt 14/11/2026): bật *Tự gửi hồ sơ mới* và chọn thôn; mỗi hồ sơ mới chụp được tạo trên máy chủ, từng trang gửi ngay khi đã lưu (`BaNinSync`). Mất mạng → ảnh vẫn ở lô, tự gửi lại (khóa `op` theo trang + nội dung, không tạo trang trùng; tạo hồ sơ mang `Idempotency-Key` theo id hồ sơ trên máy). Hồ sơ cũ: nút **Gửi về Bá Nin** trong màn hồ sơ, hoặc nút **Gửi về máy chủ** (biểu tượng máy chủ) ở thanh trên của lô: đưa mọi hồ sơ chưa gửi của lô vào hàng gửi với thôn đang chọn.
- Sửa trên máy được gửi theo: xóa trang → xóa trên máy chủ; xoay / đổi bản cắt / chuyển GCN↔GT → gửi lại thay chỗ (`thay`); seri đã xác nhận / tự đặt → đặt mã. Máy chủ không có lệnh sắp lại trang từ điện thoại nên **đổi thứ tự không gửi đi**.
- **Hoàn tất** trong màn hồ sơ, hoặc **Hoàn tất + kế** (nút Hồ sơ kế) trên camera. Sửa sau khi Hoàn tất → **Mở lại để gửi bổ sung**.
- **Chụp bổ sung (Bá Nin)** (giữ lâu nút chụp ở khu Scan): hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi điện thoại (`/dia-ban/{id}/tiep-nhan/bo-sung`) → mở lại trên máy chủ (`mo-lai`), chụp thêm vào hồ sơ mới trên máy gắn với nó.
- **GT của hồ sơ khác** (hồ sơ chưa có GT; `/tiep-nhan/{id}/nguon-gt`, `/gt-tu/{nguồn}`): máy chủ chép GT của hồ sơ chọn.
- Tab **Đơn → Đơn trên máy tính (Bá Nin)**: CCCD mặt trước / mặt sau (chụp gửi thẳng `POST /don-mo/{id}/anh`, app máy tính cắt thẻ + đọc QR rồi báo lại) và chữ ký cho đơn đang mở trên trang Nhập đơn của máy tính (`GET /dia-ban/{id}/don-mo`, hỏi mỗi 2 giây); **Ký bù đơn đã lưu** (`/dia-ban/{id}/don/chua-ky`, `POST /don/{id}/chu-ky-cho` — chữ ký chờ, app máy tính ghép vào đơn khi mở trang Nhập đơn).
- **Lô đơn**: nút **Gửi lên máy chủ trung tâm** ở thanh trên của lô đơn (`TrungTamForms`): mỗi đơn đủ mã + thôn → PDF đơn (trang đã chụp, hoặc đơn dựng từ mẫu kèm chữ ký), PDF CCCD (khi có) và ảnh chữ ký; tệp tải theo sha256 (hỏi máy chủ thiếu tệp nào rồi chỉ tải phần đó), rồi lưu đơn theo `ma_khach` = id hồ sơ trên máy — gửi lại / sửa rồi gửi cập nhật đúng đơn đó, không tạo đơn thứ hai. Dòng tiến độ / kết quả dưới thanh tiêu đề.
- **Cấu hình địa bàn làm đơn** (xã, mã xã, xã cũ, thôn, thôn cũ, tờ): lúc ghép, lúc mở app và khi bấm *Cập nhật từ máy chủ Bá Nin*, app lấy `GET /api/v1/dia-ban/{id}/cau-hinh-app` của địa bàn đã ghép thay bản đóng trong APK cho địa bàn đó.
- Lời nhắc chụp lại máy chủ trả (ít điểm ảnh / mờ / tối) hiện trong nhóm Máy chủ Bá Nin của màn hồ sơ.
- Đổi sang máy chủ / địa bàn khác: liên kết của hồ sơ đã gửi lên máy chủ cũ bị bỏ (id không dùng được ở máy mới); hồ sơ chưa gửi được gửi lên máy mới.

### Chế độ tripod (16/11/2026)

Điện thoại gắn trên giá, người vận hành bấm **Chụp** trên trang Tiếp nhận / Nhập đơn của app máy tính — điện thoại tự chụp và gửi, không ai chạm vào nó. Mở: Cài đặt → Tài khoản → *Chế độ tripod*, hoặc giữ lâu nút chụp (khu Scan / Đơn) khi đã ghép nối. Màn `TripodScreen`: camera xem trước toàn màn hình (đúng khung ảnh sẽ chụp), màn hình luôn sáng; dưới là trạng thái (chờ lệnh / đang chụp + nhãn đích / đã gửi / lỗi cam / mất kết nối).

- Bật: `POST /api/v1/dia-ban/{id}/tripod/bat` `{rong, cao, kieu: "anh"}` (cỡ ảnh ImageCapture, chưa xoay theo EXIF) → `thay` = tên máy tripod bị thay (hiện một dòng).
- Hỏi lệnh: `GET /api/v1/dia-ban/{id}/tripod/lenh` (máy chủ giữ ≤ 25 giây) → `{lenh: {id, kieu: ho_so|don, nhan} | null}`; null thì hỏi lại ngay. Mất mạng / 5xx → hiện "Mất kết nối máy chủ — đang thử lại…", hỏi lại sau 1,5 giây (không lùi dần: máy chủ coi máy đã rời tripod khi hai lượt hỏi cách nhau quá vài giây).
- Có lệnh: hiện `nhan` (vd "AB 12345678 · GCN trang 2"), chụp một ảnh tĩnh độ phân giải đầy đủ (ImageCapture chất lượng cao nhất, JPEG gốc của máy ảnh kèm EXIF hướng ảnh — máy chủ tự xoay), gửi `POST /api/v1/tripod/lenh/{id}/anh` (multipart `anh` image/jpeg + `kieu=anh`). Đích ảnh do máy tính chọn, điện thoại không chọn hồ sơ. Lệnh hết hạn (409 `het_han`) → bỏ ảnh, hiện dòng cam. Chụp hỏng → `POST /api/v1/tripod/lenh/{id}/loi` `{loi}` để máy tính đang chờ biết.
- Máy khác bật tripod (409 `bi_thay`) hay phiên hết hạn (401) → màn tự đóng, báo nguyên câu `loi` của máy chủ. Thoát màn → cắt lượt hỏi lệnh đang chờ và `POST /api/v1/dia-ban/{id}/tripod/tat`.
- Test: `TrungTamClientTest.tripodCalls` / `tripodErrorsCarryCode` (đường gọi, thân JSON, multipart, mã lỗi), `TrungTamTripodTest` (vòng với máy chủ giả: lệnh rỗng, chụp + gửi, hết hạn, mất mạng rồi có lại, chụp hỏng báo máy tính, bị thay, phiên hết hạn). Chưa thử trên điện thoại thật / máy chủ thật.

Thử với máy chủ trung tâm chạy trên máy dev (HTTP cổng 8650): dựng bản có `network_security_config` cho phép HTTP tới `127.0.0.1` (bản phát hành chỉ đi HTTPS), `adb reverse tcp:8650 tcp:8650`, dán `http://127.0.0.1:8650/?ghep=<mã>` vào ô Liên kết (mã lấy bằng `POST /api/v1/ma-ghep` với phiên quản trị của CSDL dev). Test: `TrungTamClientTest` (MockWebServer: liên kết ghép, đường gọi, Bearer, khóa gửi lặp, lỗi 401), `BaNinStoreTest` (ghép nối 8510 cũ đọc ra như chưa ghép), `BaNinSyncTest` (hàng gửi với máy chủ giả).

## Tự cập nhật (17/11/2026)

App tự lấy bản mới từ máy chủ trung tâm — nơi `trung_tam/trien_khai/phat_hanh_android.py` của kho chung chép APK lên (cùng bản với nút *Tải Bá Nin Quét (Android)* ở trang đầu của máy chủ). Cách báo cho người dùng theo app Bá Nin trên Windows (`docs/app-windows.md` mục 5d của kho chung): lúc mở thì lặng lẽ, tự bấm mới hiện câu lỗi; không tải ngầm, không tự cài.

- **Khi nào hỏi:** lúc mở app nếu đã đăng nhập máy chủ (mất mạng / máy chủ lỗi thì im lặng), và ô **Kiểm tra bản mới** ở cuối Cài đặt, dưới ô *Bá Nin Quét* ghi bản đang chạy — chưa đăng nhập cũng hỏi được (hỏi máy chủ đã đăng nhập, chưa có thì máy chủ mặc định của bản dựng). Tự bấm mà không có gì mới → dòng *Đang dùng bản mới nhất*; không hỏi được → *Không hỏi được máy chủ về bản mới — kiểm mạng rồi thử lại*.
- **Hỏi gì:** trước hết `GET /api/v1/ban-app/android-apk?ban=0.0.0` (không cần đăng nhập; hỏi như bản thấp nhất để máy chủ có bản là trả) → `{version, notes, url, size, sha256}` của bản đang phát (máy chủ từ 17/11/2026 — `docs/may-chu-trung-tam.md` mục 5k của kho chung). Thiếu `version` / `url`, tên tệp ở `url` không phải `BaNinQuet_<bản>.apk` hay băm sai dạng → coi như máy chủ trả dữ liệu lạ. Trả `204` (máy chủ cũ, hay chưa phát bản nào) thì hỏi như bản 0.2.0: `GET …/bo-cai` (app không tự theo chuyển hướng) → 307 tới `…/tep/BaNinQuet_<bản>.apk`, số bản đọc ở tên tệp, cỡ bằng byte đầu của tệp (`Range: bytes=0-0`, đọc tổng ở `Content-Range`), không băm, không ghi chú; 404 = chưa phát bản nào. Số bản so với `versionName` đang chạy từng số một như `so_ban` của máy chủ (`0.10.0` mới hơn `0.9.9`; máy chủ phát bản bằng hay cũ hơn thì không mời). App chỉ lấy **tên tệp** ở `url` / `Location`; địa chỉ tải tự dựng từ địa chỉ máy chủ đang dùng (luôn HTTPS).
- **Có bản mới:** hộp **Có bản mới: Bá Nin Quét <bản>** ghi bản đang dùng, cỡ bản mới, ghi chú phát hành (`--ghi-chu` của script phát hành; máy chủ cũ không có thì không có dòng này), nút **Cập nhật** / **Để sau**; Cài đặt có thêm ô **Có bản mới: <bản>** (mở lại hộp). Chưa bấm **Cập nhật** thì app không tải gì.
- **Tải:** APK về `<cacheDir>/update/BaNinQuet_<bản>.apk` (bộ nhớ riêng của app) qua tệp `.part`; hộp hiện *Đang tải 12,3 / 79,8 MB*, bấm **Ẩn** thì vẫn tải tiếp và tiến độ hiện ở ô Có bản mới. Thiếu byte so với `Content-Length` (đứt mạng) → *Không tải được bản mới — kiểm mạng rồi bấm Cập nhật lại*, không để lại tệp dở.
- **Kiểm tệp:** máy chủ cho `sha256` thì tải đủ byte xong app băm tệp `.part` và so; khác → xóa, báo *Tệp tải về không khớp bản máy chủ phát (hỏng khi tải) — bấm Cập nhật lại*, không đụng tệp đã tải trước (APK đã tải từ lần trước cũng phải khớp băm mới được dùng lại). Máy chủ cũ không cho băm thì bỏ bước này. Rồi app kiểm bằng chính APK: Android đọc được, đúng tên gói của app, `versionCode` lớn hơn bản đang chạy. Sai → xóa tệp, báo *Tệp tải về không cài đè được lên bản đang dùng — báo quản trị phát hành lại bản mới*. Chữ ký do Android kiểm lúc cài: APK không cùng khóa ký với bản đang cài thì Android từ chối.
- **Cài:** tải xong (hộp còn mở) app mở trình cài của Android (`ACTION_VIEW` qua `FileProvider`, quyền `REQUEST_INSTALL_PACKAGES`); Android hỏi lại rồi mới cài, hồ sơ trên máy giữ nguyên. Android chưa cho app cài ứng dụng thì hộp dẫn: **Mở cài đặt** → màn *Cài ứng dụng không rõ nguồn* của đúng app → bật *Cho phép từ nguồn này* → quay lại là trình cài mở. Đã ẩn hộp hay đóng app giữa chừng: lần kiểm sau thấy APK đã tải còn dùng được thì hộp hiện nút **Cài đặt** luôn, khỏi tải lại. Lên bản mới rồi thì lần kiểm kế xóa thư mục `update/`.
- **Bản 0.1.0** (phát trước 17/11/2026) chưa có phần này: cài tay bản mới một lần (nút tải ở trang đầu của máy chủ), từ đó app tự báo.
- Bản debug ký bằng khóa khác bản phát hành: bấm Cập nhật trên bản debug thì Android từ chối cài (khác chữ ký).

Test: `AppUpdateTest` (so số bản như máy chủ, số bản trong tên tệp, đọc thông tin của tuyến hỏi bản mới — đủ / thiếu băm và cỡ / dữ liệu lạ, máy chủ cũ trả 204 thì đọc như bản 0.2.0: 307 / 404 / 5xx / mất mạng, cỡ qua `Content-Range` hay `Content-Length`; tải qua `.part`, so băm, sai băm hay đứt giữa chừng không đụng tệp đã có, số bản của bản dựng ghi một nơi), `SettingsTextTest.appUpdateAskedInSettingsDownloadedOnlyOnTap`. Phần đọc thông tin + so băm (17/11/2026, sau bản 0.2.0) mới kiểm bằng test đơn vị, chưa thử với máy chủ thật (máy chủ cần bản mã có tuyến mới và APK phát lại bằng script mới). Thử trên máy ảo Pixel 8 API 36 với máy chủ thật đang phát 0.1.0 (17/11/2026): bản dựng thử mang số 0.0.1 → **Kiểm tra bản mới** → hộp *Có bản mới: Bá Nin Quét 0.1.0*, 79,8 MB → **Cập nhật** tải đủ → APK 0.1.0 mang mã bản 1, không lớn hơn mã của bản thử → báo đúng câu "không cài đè được"; đặt sẵn một APK mã bản cao hơn vào `update/` → hộp hiện **Cài đặt** → **Mở cài đặt** mở đúng màn *Install unknown apps* của app; bản 0.2.0 → *Đang dùng bản mới nhất*, `update/` được dọn. **Chưa thử:** bật quyền rồi cài đè thật (cần bản ký cùng khóa mang số cao hơn trên máy chủ), lượt hỏi lúc mở app khi đã đăng nhập, điện thoại thật.

### Số bản và phát hành

- Số bản ghi **một nơi**: dòng `versionName = "<lớn>.<nhỏ>.<vá>"` trong `app/build.gradle.kts`. `versionCode` tính từ đó (`lớn × 10000 + nhỏ × 100 + vá`, mỗi số 0–99; sai dạng thì Gradle dừng dựng): `0.2.0` → 200, `0.2.1` → 201, `0.3.0` → 300, `1.0.0` → 10000. Số bản tăng thì mã bản tăng theo, Android mới cho cài đè; bản 0.1.0 đã phát mang mã 1 nên mọi bản từ 0.2.0 cài đè được lên nó.
- Phát hành (máy quản trị, từ thư mục dự án chính — `docs/may-chu-trung-tam.md` mục 5k của kho chung): tăng `versionName`, gộp vào `main`, rồi chạy `python trung_tam/trien_khai/phat_hanh_android.py <người>@<máy> --khoa <khóa SSH>`. Script đọc đúng dòng `versionName` đó làm số bản, dựng `assembleRelease` (cần `banin.signing`) và chép `BaNinQuet_<bản>.apk` lên máy chủ; app đã cài thấy bản mới ở lần kiểm kế. Phát lại mà không tăng số bản thì app coi như chưa có gì mới.
- Luôn ký bằng cùng một khóa phát hành: đổi khóa là Android không cho cài đè, người dùng phải gỡ app (mất lô chưa gửi).
- Script ghi `sha256`, cỡ và ghi chú (`--ghi-chu "…"`, hiện trong hộp *Có bản mới*) vào `ban.json` của máy chủ. APK phát bằng script cũ (trước 17/11/2026) không có băm: app tải như bản 0.2.0 cho tới lần phát kế tiếp.

## Đơn đăng ký đất đai (giai đoạn 3)

Như tab Đơn của iPhone, làm hẳn trên điện thoại, không cần máy chủ.

- **Địa bàn** (Cài đặt › Đơn › Địa bàn làm đơn, hay "…" trong đơn): chọn trong cấu hình trang Quản trị của Bá Nin (tên, cấp, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ của thôn), không gõ tay. Cấu hình đóng vào APK lúc dựng (mục *Cấu hình địa bàn* dưới); đã ghép nối máy chủ trung tâm thì app lấy bản của máy chủ lúc mở app, lúc ghép nối và khi bấm **Cập nhật từ máy chủ Bá Nin** (bản máy chủ thay địa bàn cùng mã). Đơn đã làm theo cấu hình mới nhất của địa bàn đó.
- **Đơn mới** (nút chụp giữa thanh dưới ở khu Đơn) vào lô đơn của hôm nay — hay vào lô đang mở (menu "…" của lô: *Đơn mới vào lô này*) — (`kind = landForm`, cùng `manifest.json` schema 10 với iPhone / Mac). Ba mẫu: *Đất ở*, *Nông nghiệp 1 thửa*, *Nông nghiệp nhiều thửa*; đổi mẫu giữ số liệu thửa. Chọn thôn điền địa chỉ người và thửa (ô còn là địa chỉ thôn cũ thì đổi theo). Tự lưu sau 0,7 giây ngừng gõ (rời màn hình cũng lưu).
- **Bảng thửa** (mẫu nhiều thửa): dòng mẫu chung (địa chỉ chung, loại đất, thời hạn, nguồn gốc) áp cho mọi thửa có số liệu; mỗi dòng chỉ tờ / thửa / diện tích, luôn có một dòng trống cuối; nút bàn phím ở tiêu đề *2. Thửa đất* (**Gõ nhanh nhiều thửa**) nhận `tờ thửa diện tích` mỗi dòng (dán được bảng Excel).
- **Căn cước**: chụp mặt trước / mặt sau trong đơn (camera chỉ GT, không gửi Bá Nin); app đọc mã QR thẻ (ML Kit Barcode) điền họ tên + số CCCD khi ô còn trống. **Ký** trên màn hình ký, chữ ký lưu vào hồ sơ.
- **Mã hồ sơ** `<GCN hoặc CHUACOGIAY>_<mã xã>_<tờ>_<thửa>` như lõi; đơn cùng thửa trong lô được đánh số `(2)`, `(3)`.
- **Xem đơn**: PDF dựng trên máy (kèm trang căn cước nếu có), **In** qua máy in của Android (A4), chia sẻ PDF.
- **Xuất ZIP lô đơn** (Lô đơn → nút chia sẻ): `Đơn đăng ký <dd.MM.yy>.zip`, trong đó `<thôn>/<mã>/<mã>_GCN.pdf` (trang quét nếu có, không thì đơn app dựng) và `<mã>_GT.pdf` khi có ảnh căn cước. Kiểm trước khi xuất như lõi (chặn khi đơn chưa đủ mã, nhắc khi chưa có GT / chưa ký).

Bộ dựng: mẫu Word lấy thẳng từ lõi `Packages/SmartDocCore/Sources/SmartDocCore/Resources/LandForms` (gradle thêm thư mục đó vào assets, không chép), điền bằng DOM rồi dàn trang bằng bộ Kotlin chuyển từ lõi Swift (cùng cỡ chữ, lề, độ rộng cột bảng thửa, thu nhỏ tối đa 18 % để đơn vừa một trang) và vẽ ra PDF bằng `PdfDocument`. Phông Liberation Serif cùng số đo với Times New Roman của mẫu. Test JVM (`LandFormDocxTest`) đo chữ bằng AWT trên đúng các file phông đó; `XEM_DON=1 ./gradlew testDebugUnitTest` ghi ảnh xem thử vào `app/build/xem-thu-don/`.

Khác iPhone / chưa làm: chưa nhập đơn từ PDF / docx đã có, chưa xuất file Word (.docx), chưa gợi ý thôn theo địa chỉ, chưa nhập thửa từ bản đồ (giai đoạn 4).

## Bản đồ (giai đoạn 4)

Tờ bản đồ đã đọc từ .dgn (app không đọc .dgn), lấy từ một trong hai nguồn rồi tải về máy để xem không cần mạng.

**Từ máy chủ trung tâm** (16/11/2026; khi đã đăng nhập máy chủ Bá Nin — Cài đặt → Tài khoản): tuyến `GET /api/v1/dia-ban/{id}/ban-do/dien-thoai` (cách xem + danh sách tờ kèm `phien_ban`) và `…/dien-thoai/to?so_to=…` (tờ kèm tọa độ VN-2000 + WGS84, màu trạng thái) — `docs/may-chu-trung-tam.md` mục 5j của kho chung.

- **Tờ 2 cấp** là mặc định, như trang Bản đồ trên máy tính: số tờ sau sáp nhập, gồm **mọi bộ** của các xã cũ (Cẩm Lý: 4 bộ, 198 tờ). Danh sách tờ ghi tờ cũ của xã cũ dưới số tờ (`Tờ 25` / *Nam Giả 5*). **Đổi cách xem** chọn tờ 2 cấp hoặc **một bộ** bất kỳ (kể cả bộ không thuộc xã cũ nào); bộ chính có nhãn *Bộ chính*.
- Chủ trên thẻ thửa là **chủ đã ghép** như trang trên máy tính (chủ xác minh → Bước 1 + quy chủ → bản vẽ), kèm *Chủ trên bản đồ* khi bản vẽ ghi khác. Chỉ tờ 2 cấp và bộ chính ghép Bước 1; bộ khác hiện chủ trên bản vẽ. Tìm theo tên chủ tìm trên chủ đã ghép.
- Tải về `<filesDir>/SmartDoc/Maps/tt_<id địa bàn>/<hai_cap | bo_<mã bộ>>/`, lô 20 tờ, chỉ tờ có `phien_ban` khác lần trước (`phien_ban` đổi khi bản vẽ, Bước 1 hay quy chủ trên máy chủ đổi). Mất mạng giữa chừng: tờ cũ giữ nguyên, lần sau tải tiếp.
- Tab Bản đồ chưa có bản đồ: đã đăng nhập máy chủ → nút **Tải bản đồ từ máy chủ Bá Nin** (kèm *Hoặc lấy từ kho Drive*); chưa đăng nhập → nút **Đăng nhập máy chủ Bá Nin** (kèm cách Drive). Đang xem bản Drive mà đã đăng nhập máy chủ → dòng **Dùng bản đồ trên máy chủ Bá Nin (tờ 2 cấp)**.
- **Tự quyết** (16/11/2026, chưa hỏi người dùng): không tự chuyển bản Drive đã tải sang máy chủ (tải lại tốn dung lượng mạng — người dùng bấm); chưa đăng nhập máy chủ thì vẫn giữ cách Drive theo bộ (không thêm tờ 2 cấp cho Drive); tuyến riêng cho app thay vì GeoJSON của trang (lúc làm app cần VN-2000 cho bảng tọa độ đỉnh, nay đã bỏ bảng; VN-2000 còn dùng để vẽ tờ không có WGS84); lớp nền mặc định Vệ tinh (Google) như máy tính (tốn dung lượng mạng; chọn *Không nền* thì không tải ảnh), chỉ tô màu trạng thái (chưa có bảng chú giải / đổi cách tô như trang).

**Từ kho Drive GTDD** (chưa đăng nhập máy chủ, hay chọn *lấy từ kho Drive*): tờ JSON của Bá Nin (`xuat_ban_do.py` → `<tỉnh>/<xã>/ban_do/<bộ>/<tờ>.json`, `ban_do/bo_ban_do.json`), theo bộ — chỉ xem được bộ có thư mục trên kho Drive.

- **Đăng nhập Google và chọn địa bàn** (tab Bản đồ): Gmail của người làm, đã được quản trị chia sẻ địa bàn (như Bá Nin trên máy tính). Quyền xin là `drive.readonly`. App tìm thư mục `ban_do` của mình, rồi trong các thư mục *Được chia sẻ với tôi* (ngay trong đó hoặc sâu một cấp — tìm theo tên trên cả Drive không ra thư mục nằm *trong* thư mục được chia sẻ; hỏi gộp 30 thư mục cha mỗi lượt cho nhanh), bỏ `dau_vao/ban_do` (file .dgn nguồn), lấy thư mục cha làm địa bàn (đường dẫn `bac_ninh/cam_ly` hiện khi Drive cho đọc thuộc tính `gv`). Chọn địa bàn rồi chọn bộ (bộ chính đánh dấu theo `bo_ban_do.json`). Không thấy địa bàn nào thì app nói rõ Gmail đang dùng, kèm nút **Đăng nhập Gmail khác**; **Đổi Gmail** còn ở thẻ bản đồ và Cài đặt › Nâng cao → Google Drive (thu hồi quyền đã cấp, lần sau Google hỏi chọn tài khoản lại; bản đồ đã tải vẫn giữ).
- **Tải về máy** `<filesDir>/SmartDoc/Maps/<ID thư mục địa bàn>/<mã bộ>/`: chỉ tải tờ đổi (so md5 của Drive, ghi ở `_tai.json`), xóa tờ không còn trên kho, dựng chỉ mục tìm `_chi_muc.json` (số tờ, khung, số thửa + chủ). Xem được khi không có mạng. **Tải lại** để lấy bản mới.
- **Tìm** (ô ở tab Bản đồ và ở màn xem tờ, như ô tìm của trang Bản đồ web): mã tờ_thửa `3_11` (cũng `3/11`, `3-11`, `3 11`, `tờ 3 thửa 11`, `t3_11`), số thửa trần (ở tab: mọi tờ; ở màn xem tờ: tờ đang xem, nhảy ngay khi gõ), tên chủ có dấu hay không dấu (mỗi chữ gõ là đầu một chữ trong tên: `hoang gia` thấy *Hoàng Văn Giả*) → danh sách thửa mọi tờ đã tải (tối đa 100 ở màn xem tờ). Bấm một dòng: mở đúng tờ (tờ khác thì thay màn đang xem), phóng tới thửa, chọn thửa (thẻ thửa hiện). Tìm trên các tờ đã tải về máy (chủ đã ghép Bước 1 + quy chủ khi tờ từ máy chủ), không cần mạng — **Tự quyết** (16/11/2026): không gọi tuyến `ban-do/tim-chu` của máy chủ (tìm cả Bước 1, cần mạng), vì tờ đã tải có đủ chủ và tìm được khi ngoài đồng không sóng.
- **Xem tờ**: ranh thửa, bắc lên trên; kéo / chụm để di / phóng, chạm đúp phóng to, **Cả tờ**; số thửa (và loại đất khi đủ lớn) hiện khi thửa đủ lớn trên màn hình; thước tỉ lệ. Phóng tới thửa (tìm, mở từ kết quả) giữ thửa vừa khung khi khung nhìn đổi cỡ (bàn phím đóng, thẻ thửa hiện) cho tới khi tự kéo / chụm.
- **Tên chủ** (16/11/2026, công tắc cạnh nút lớp nền, nhớ trên máy `maps` → `showOwner`, mặc định tắt như web): ghi tên chủ dưới số thửa, chữ nhỏ như ô "tên chủ" của bảng cài đặt trang web — không phải bấm vào thửa. Thửa phải đủ lớn trên màn hình (thu nhỏ xa thì không ghi); tên dài hơn bề ngang thửa thì viết tắt họ + đệm (`N. V. An`), chật nữa chỉ tên gọi, không vừa thì bỏ; dòng tên chủ / loại đất đè lên số thửa khác hay tên chủ khác thì bỏ (thửa lớn được ưu tiên) — phóng to thì hiện thêm.
- **Lớp nền** (16/11/2026, nút góc trên trái màn xem tờ): cùng năm lựa chọn, cùng nguồn ảnh với trang Bản đồ của app máy tính (`NEN` trong `ui/web/src/components/chung/ban-do/ban-do-leaflet.ts`) — *Vệ tinh (Google)* (mặc định như máy tính), *Vệ tinh (Esri)*, *Đường phố (Google)*, *Đường phố (OpenStreetMap)*, *Không nền*; nhớ trên máy (`maps` → `basemap`). Thửa vẽ theo **WGS84** của tờ, chiếu Web Mercator như ảnh nền (ô 256 px `z/x/y`, mức ô theo độ phóng; phóng quá mức có ảnh của nguồn thì phóng to ảnh mức đó; ô chưa tải tạm lấy phần của ô cấp trên). Tờ của máy chủ tô màu **trạng thái Bước 1** 35 % như trang (`mau` của `dien-thoai/to`); trên ảnh vệ tinh viền và số thửa màu trắng. Thước tỉ lệ đổi về mét thật (Mercator phóng 1/cos vĩ độ). Ảnh nền cần mạng: ô đã xem nằm trong bộ đệm 200 MB của app; mất mạng vẫn vẽ thửa trên nền trống kèm dòng *Không tải được ảnh nền — kiểm mạng*. Tờ không có WGS84 (tờ máy chủ tải trước khi máy chủ có trường này) vẽ theo VN-2000 như trước, không có nút lớp nền — **Tải lại** để lấy bản mới (máy chủ đổi `phien_ban` mọi tờ). Góc dưới ghi nguồn ảnh (© Google / Esri / OpenStreetMap); ô OSM gửi User-Agent `BaNinQuet/<phiên bản>` theo chính sách của OSM.
- **Chạm thửa**: số thửa · tờ, trạng thái Bước 1 (tờ của máy chủ), loại đất, diện tích nhãn (kèm diện tích theo ranh khi lệch > 5 % hoặc không có nhãn), chủ và địa chỉ, số khác, ghi chú, cảnh báo của bộ đọc. Không có bảng toạ độ đỉnh / nút chép toạ độ (người dùng bỏ 16/11/2026 — app chỉ để xem thông tin thửa).

**Việc làm một lần trong Google Cloud** (cùng project có client *Desktop app* của kho Bá Nin — `docs/kho-drive.md` mục 2 của kho chung — để app đọc được thuộc tính thư mục kho):

1. Credentials → Create credentials → OAuth client ID → loại **Android**, tên gói `com.stephhoang.smartdoc.phone`, SHA-1 của khóa phát hành `B6:C6:FB:F7:D3:0E:7E:F5:77:44:4F:B4:65:8B:70:EF:54:04:E9:EC`.
2. Thêm một client Android nữa với SHA-1 khóa debug của máy dựng thử (`keytool -list -v -keystore ~/.android/debug.keystore -storepass android`; máy chính hiện là `6A:A8:C1:F1:A8:DE:DC:38:0B:37:B8:55:68:89:D9:AB:0B:1A:A6:3C`).
3. Màn hình đồng ý: thêm phạm vi `.../auth/drive.readonly` (bản đồ) và `.../auth/drive` (tải lên, giai đoạn 5) (app đang *In production* thì không hết hạn sau 7 ngày như *Testing*).

App không chứa mã client nào: Google nhận app theo tên gói + SHA-1 của khóa ký. **Cài đặt › Nâng cao → Google Drive** hiện tên gói và SHA-1 của đúng bản đang cài (nút **Chép SHA-1**) — bản debug và bản phát hành khác SHA-1, đăng ký đúng bản đang dùng. Lỗi đăng nhập giữ thành dòng chữ cam dưới nút đăng nhập (tab Bản đồ, Cài đặt › Nâng cao → Google Drive), không chỉ thông báo nổi: chưa đăng ký tên gói + SHA-1 → "Google chưa nhận app này … (mã lỗi 10)"; màn chọn tài khoản / đồng ý tự đóng mà chưa xong → nhắc kiểm OAuth client Android và Test users; không mạng, thiếu Play Services, mã khác → nói rõ kèm mã. Logcat ghi mã lỗi với nhãn `BaNinGoogle` (không ghi email). Điện thoại cần Google Play Services.

Màn chọn địa bàn đưa địa bàn đang làm (cấu hình Bá Nin, mục Đơn → Địa bàn) lên đầu, có nhãn **Đang làm**.

Khác iPhone / Mac: không đọc .dgn và sổ Excel, chưa có level, nền tối, dòng sổ cấp giấy; chưa chỉ vị trí GPS; Drive một bộ một lúc (máy chủ: tờ 2 cấp gồm mọi bộ).

**Màn "Chọn địa bàn" của tab Bản đồ là luồng Drive** (Google cấp quyền `drive.readonly` cho app, không gọi máy chủ trung tâm): chọn ở đó không đăng nhập máy chủ, máy chủ không ghi thiết bị / phiên nào. Đăng nhập máy chủ là màn **Đăng nhập máy chủ Bá Nin** (Cài đặt → Tài khoản → Đăng nhập, hoặc nút trên tab Bản đồ / Đơn) → `POST /api/v1/dang-nhap/google`.

## Tải lên Google Drive, sang bản Windows (giai đoạn 5)

Như nút Drive của app iPhone (`PhoneDrive.swift`), bấm tay từng lô. Thư mục gốc là **thư mục xã của kho Bá Nin** (có thư mục con `dau_vao`, vd *Được chia sẻ với tôi → Cẩm Lý*) thì lô vào thẳng thư mục thôn, nơi Bước 4 của Bá Nin đọc (người dùng chốt 15/11/2026):

- lô quét: `<xã>/dau_vao/ho_so_quet/<thôn>/<seri>/<seri>-GCN.pdf`, `-GT.pdf`;
- lô đơn: `<xã>/dau_vao/bieu_mau_da_ky/<thôn>/<mã>/<mã>_GCN.pdf` (+ `_GT.pdf`) — Bước 4 nhận cả dấu `_`, `-` hay cách trước loại.

Thôn so tên không phân biệt hoa thường (giữ dấu) với thư mục thôn có sẵn; không có ngày trong đường. Màn chọn thư mục ghi rõ cách này khi thư mục đang mở có `dau_vao`. Gốc khác giữ cách cũ của iPhone dưới đây (`<d/m>/<thôn>/`).

- **Cài đặt › Nâng cao → Google Drive** hoặc lần đầu bấm nút đám mây của lô: đăng nhập Google (lần đầu tải lên Google hỏi thêm quyền `drive` — đủ để thấy thư mục ngày / thôn đồng nghiệp đã tạo; ai chỉ xem bản đồ vẫn chỉ cấp quyền đọc), chọn **thư mục gốc** trong *Drive của tôi* / *Được chia sẻ với tôi* hoặc dán liên kết thư mục (phải được thêm file vào). Nhớ theo Gmail, kèm 8 thư mục gần đây.
- **Lô quét** (nút đám mây ở màn lô): `<gốc>/<d/m>/<thôn>/<seri>-GCN.pdf`, `-GT.pdf`, chỉ hồ sơ đã có seri (hồ sơ chưa đặt tên báo lại số bỏ qua). Ngày lấy từ tên lô `dd.MM.yy` (không số 0 đầu, `5/11`). Thôn: thôn đã chọn cho lô, thôn có trong tên lô, không thì hỏi — chọn trong các thôn của địa bàn đang làm (cấu hình Bá Nin), không gõ tay.
- **Lô đơn** (nút đám mây ở màn lô đơn): `<gốc>/<d/m>/<thôn>_DKDD/<mã>/<mã>_GCN.pdf` (+ `_GT.pdf` khi có ảnh căn cước), cùng nội dung ZIP lô đơn; chặn khi còn đơn chưa đủ mã.
- Thư mục so tên không phân biệt hoa thường, giữ dấu, `02/11` = `2/11`; trùng tên dùng thư mục của mình rồi thư mục cũ nhất; thiếu thì tạo. File cùng tên **cùng nội dung** (md5) đã có thì bỏ qua; **khác nội dung** thì báo xung đột, không ghi đè. App không xóa, không sửa gì trên Drive.
- Byte PDF đã tải được giữ ở `<filesDir>/SmartDoc/DriveCache/<lô>/` theo dấu vân nguồn (trang + ảnh, hoặc chữ đơn + chữ ký): tải lại lô không đổi là "đã có sẵn", sửa một hồ sơ thì chỉ file đó dựng lại.
- Thanh tiến độ dưới tiêu đề lô (file i/n, MB) với **Dừng**; xong hiện số đã tải / đã có / xung đột / lỗi. Lô đổi trong lúc tải thì không đánh dấu "đã tải" (`uploadedRevision`, như iPhone).
- Tải lên chạy theo khúc 5 MiB, khúc hỏng thì hỏi Drive đã nhận tới đâu rồi gửi tiếp (trong cùng lượt; tắt app giữa chừng thì lần sau tải lại file đó từ đầu).

**Sang máy Windows** (người dùng chốt 14/11/2026, không sửa bản Windows): máy Windows cài *Google Drive cho máy tính*, mở thư mục gốc đã đồng bộ, trong Bá Nin Quét Windows bấm **Nhập dữ liệu cũ** (nút nhập thư mục: mỗi thư mục con thành một lô ở *Dữ liệu đã nhập*) và chọn thư mục ngày (tên `5/11` trên Drive; Windows không cho `/` trong tên nên Drive cho máy tính hiện tên khác — chưa kiểm trên máy thật): mỗi thư mục thôn thành một lô ở thư viện nhập, nguồn chỉ đọc, nhập lại không trùng. Không trỏ thư mục **Nhận file** của Windows vào Drive: Nhận file xóa file sau khi nhận (xóa luôn trên Drive) và ghép GCN / GT theo thứ tự file.

Chưa làm: nhật ký tải dở qua lần mở app sau (iPhone có), tự tải khi lưu lô, đồng bộ hai chiều với Windows.
