# Bá Nin Quét cho Android

Bản chuyển của app iPhone **Bá Nin Quét** (trước là SmartDoc Scanner; dự án Xcode `SmartDocPhone`, `App/iOS`) sang Kotlin + Jetpack Compose. App độc lập: chụp GCN / GT theo lô ngày `dd.MM.yy`, cắt theo tờ giấy và thẻ, chấm chất lượng ảnh, đọc số seri trên máy, xuất PDF / ZIP.

## Trạng thái theo giai đoạn

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| 1 | Khung app, camera có khung giấy trực tiếp, cắt giấy / thẻ, chấm ảnh, lô ngày, đọc seri, sửa trang, xuất PDF / ZIP | Bản này |
| 2 | Gửi hồ sơ về máy chủ tiếp nhận Bá Nin (PIN / QR, Hoàn tất, chụp bổ sung, GT hồ sơ khác, CCCD + chữ ký) | Chưa |
| 3 | Đơn đăng ký đất đai | Chưa |
| 4 | Bản đồ từ tờ JSON tải trên Google Drive | Chưa |
| 5 | Tải lên Drive, đồng bộ với bản Windows | Chưa |

## Bộ công cụ

- Android SDK (platform 37, build-tools 37), JDK 17+ (JBR của Android Studio dùng được). Gradle 9.9.1 qua `gradlew`.
- AGP 9.5.1, Kotlin 2.4.21 (Kotlin có sẵn của AGP 9 + plugin Compose), Compose BOM 2026.09.00, CameraX 1.6.2, ML Kit Text Recognition 16.0.1 (mô hình đóng gói trong app, chạy offline).
- `minSdk 26`, `targetSdk 36`, mã gói `com.stephhoang.smartdoc.phone` (giữ tên cũ như bundle ID của iPhone; tên hiện là *Bá Nin Quét*).

## Lệnh

Chạy từ `ba-nin-quet/App/Android/` (Windows: `gradlew.bat`). Lần đầu tạo `local.properties` với `sdk.dir=<đường dẫn SDK>`.

```bash
./gradlew testDebugUnitTest      # test đơn vị (JVM)
./gradlew assembleDebug          # app/build/outputs/apk/debug/app-debug.apk
./gradlew installDebug           # cài lên máy / emulator đang cắm
```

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
    image/Raster.kt     ảnh thuần Kotlin: Lab, Gauss, Otsu, hình thái, vùng liên thông, bao lồi, Douglas–Peucker
    image/PaperFinder.kt tìm tờ giấy (cat_giay.py của Bá Nin) và thẻ ID-1 (khung theo màu của cccd.py)
    image/Quality.kt    chấm ảnh (anh.cham_anh, cccd.danh_gia) + màu khung trực tiếp
  media/                phần dùng Android: Images (giải mã, EXIF, nắn phối cảnh), PageProcessor, SerialOcr (ML Kit), PdfExport
  ui/                   Compose: Root (4 tab), Home, Lot, Case, Page, Camera, Settings
  AppModel.kt           điều phối: lưu ảnh, đọc seri nền, sửa trang, xuất
```

Dữ liệu: `<filesDir>/SmartDoc/Batches/<UUID>/`, cùng bố cục và `manifest.json` (schema 9) với app iPhone / Mac.

## Khác app iPhone (giai đoạn 1)

- Không có Vision: tìm giấy / thẻ bằng thuật toán của máy chủ Bá Nin viết lại bằng Kotlin (không OpenCV), đọc chữ bằng ML Kit.
- Chọn rõ GCN / GT trên camera, chưa tự xếp loại giấy; chưa làm rõ màu, chưa cắt lại bốn góc bằng tay (có đổi bản cắt ↔ ảnh gốc).
- Quy tắc tự đặt tên giữ nguyên của iPhone (một ứng viên, ≥ 2 phiếu, tin cậy ≥ 0,99, tiền tố 2 chữ). Độ tin cậy ML Kit thường thấp hơn Vision nên phần lớn hồ sơ sẽ ở mức *gợi ý*, người dùng bấm Xác nhận; chỉnh ngưỡng sau khi đo trên máy thật.
- Lời nhắc chất lượng (ít điểm ảnh / mờ / tối, lóa / thẻ nhỏ / chạm mép) chỉ giữ trong phiên chạy, không ghi vào manifest.
