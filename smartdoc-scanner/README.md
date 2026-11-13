# SmartDoc Scanner

App Mac quét hồ sơ đất đai với iPhone làm camera. Tự đặt tên theo số seri trên trang 1 GCN, kiểm tra lô và xuất đúng chuẩn file đang dùng. Mọi xử lý tài liệu chạy trên máy.

Bản Windows x64 dựa trên macOS 1.0.26 có bộ cài và bản portable. Xem [hướng dẫn cài Windows và chuyển lô từ Mac](docs/windows.vi.txt).

- Kế hoạch: [plan.md](plan.md)
- Bắt đầu nhanh: [docs/quick-start.vi.md](docs/quick-start.vi.md)
- Xử lý sự cố: [docs/troubleshooting.vi.md](docs/troubleshooting.vi.md)
- Kết quả kiểm thử: [docs/test-results.md](docs/test-results.md)
- Quyết định: [docs/decisions.md](docs/decisions.md)

Không đưa hồ sơ thật vào repo, log hay báo cáo.

## Vị trí mã nguồn

Từ 13/11/2026 app nằm trong thư mục `smartdoc-scanner/` của repo ba-nin-land-documents, tách riêng khỏi phần Python / giao diện web ở đó (không dùng chung mã, test, gói đóng gói hay CI). Lịch sử của repo cũ `stephhoang30/smartdoc-scanner` (đến 1.0.109, build 362, commit `24189dd`) giữ nguyên, nhập bằng `git subtree`. Mọi lệnh dưới đây chạy từ thư mục `smartdoc-scanner/`.

- Số build (`CURRENT_PROJECT_VERSION`) vẫn là số commit, nay đếm trên cả repo chung nên nhảy từ 362 lên khoảng 1300 — vẫn tăng dần, nút Cập nhật so số build vẫn đúng.
- Nút Cập nhật đọc `release/latest.json` theo đường dẫn thư mục lúc build. App đã cài từ chỗ cũ (`~/Documents/jobs/scan_ai`) vẫn đọc `release/` ở đó: bản đầu tiên dựng ở đây thì cài tay (mở `.dmg` trong `release/`), hoặc chép `latest.json`, `SHA256SUMS.txt` và gói `-portable.zip` mới sang `scan_ai/release/` để app cũ tự cập nhật một lần; từ đó app đọc `release/` ở chỗ mới.
- `scripts/iphone-install.sh` dựng iPhone từ `main` của repo chung; nhánh chưa gộp vào `main` thì từ commit đang đứng (`SMARTDOC_PHONE_REF` để chọn khác).
- Nhánh còn ở repo cũ chưa gộp vào `main` của nó thì kéo sang bằng `git subtree pull --prefix=smartdoc-scanner ~/Documents/jobs/scan_ai <nhánh>` (chạy từ gốc repo chung).

## Phát triển

```bash
swift test --package-path Packages/SmartDocCore
```

```bash
./scripts/build-release.sh 1.0.1 "Ghi chú phiên bản"
```

```bash
./scripts/verify-release.sh
```

```bash
./scripts/eval-serial.sh ~/Documents/jobs/cds_bn
```

Build mới vào `release/` là nguồn của nút Cập nhật app trên máy này.

### Bản Android

Bản chuyển của app iPhone sang Kotlin + Jetpack Compose, ở `App/Android/` (đang làm theo giai đoạn). Xem [App/Android/README.md](App/Android/README.md).

```bash
cd App/Android && ./gradlew testDebugUnitTest assembleDebug
```

### Dựng bản Windows trên Mac

Dùng .NET SDK 10.0.113 hoặc bản .NET 10 mới hơn có runtime từ 10.0.13, Python 3.11+, CMake, Ninja, MinGW-w64, NSIS và 7-Zip.

```bash
dotnet test App/Windows/SmartDoc.Core.Tests
dotnet test review-tests/windows
bash scripts/windows/build-ocr.sh
python3 scripts/windows/build.py
```

Gói Windows và mã SHA-256 nằm trong `release/windows/1.0.26-preview.2/`. Quá trình đóng gói giải nén lại cả bộ cài và ZIP để so từng tệp.
