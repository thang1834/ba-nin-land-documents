# Bá Nin Quét

App Mac quét hồ sơ đất đai với iPhone làm camera. Tự đặt tên theo số seri trên trang 1 GCN, kiểm tra lô và xuất đúng chuẩn file đang dùng. Mọi xử lý tài liệu chạy trên máy.

Bản Windows x64 dựa trên macOS 1.0.26 có bộ cài và bản portable. Xem [hướng dẫn cài Windows và chuyển lô từ Mac](docs/windows.vi.txt).

- Kế hoạch: [plan.md](plan.md)
- Bắt đầu nhanh: [docs/quick-start.vi.md](docs/quick-start.vi.md)
- Xử lý sự cố: [docs/troubleshooting.vi.md](docs/troubleshooting.vi.md)
- Khu Bản đồ (Mac, iPhone lấy bản đồ của giao diện Bá Nin từ Mac): [docs/map-mode.vi.md](docs/map-mode.vi.md)
- Kết quả kiểm thử: [docs/test-results.md](docs/test-results.md)
- Quyết định: [docs/decisions.md](docs/decisions.md)

Không đưa hồ sơ thật vào repo, log hay báo cáo.

## Tên và vị trí mã nguồn

Từ 13/11/2026 app tên **Bá Nin Quét** (trước là SmartDoc Scanner) và nằm trong thư mục `ba-nin-quet/` của repo ba-nin-land-documents, tách riêng khỏi phần Python / giao diện web ở đó (không dùng chung mã, test, gói đóng gói hay CI). Lịch sử của repo cũ `stephhoang30/smartdoc-scanner` (đến 1.0.109, build 362, commit `24189dd`) giữ nguyên, nhập bằng `git subtree`. Mọi lệnh dưới đây chạy từ thư mục `ba-nin-quet/`.

- Tên mới hiện ở: tên app trên Mac (thanh menu, cửa sổ), iPhone (màn hình chính, thẻ Live Activity, thư mục trong app Tệp), Windows (cửa sổ, Start, Gỡ cài đặt), trang web điện thoại mở từ mã QR, lời nhắc và thông báo lỗi. File phát hành: `BaNinQuet.app`, `BaNinQuet.exe`, `BaNinQuet-<bản>-macos-arm64.dmg` / `-portable.zip`, `BaNinQuet-<bản>-win-x64-setup.exe` / `-portable.zip`.
- Giữ tên cũ (mã định danh nội bộ, đổi là mất dữ liệu đã cài hay hết ghép được Mac ↔ iPhone): bundle ID `com.stephhoang.smartdocscanner` / `com.stephhoang.smartdoc.phone`, thư mục dữ liệu `~/Library/Application Support/SmartDocScanner`, thư mục xuất mặc định `~/Documents/SmartDoc` (Windows `Documents\SmartDoc`, `%LOCALAPPDATA%\SmartDocScanner`), dịch vụ ghép nối `_smartdoc-sync._tcp` / `smartdoc-sync://`, khóa Keychain `SmartDocScanner.ai`, gói `SmartDocCore`, dự án Xcode `SmartDocScanner` / `SmartDocPhone`, dự án .NET `SmartDoc.*`, biến môi trường `SMARTDOC_*`, thư mục cài Windows `SmartDoc Scanner` và khóa gỡ cài.
- App Mac đã cài vẫn là `SmartDocScanner.app`: nút Cập nhật thay app tại chỗ (kiểm theo bundle ID) nên tên file giữ nguyên, bên trong là bản mới. Muốn file cũng mang tên mới thì cài tay từ `.dmg` rồi xóa `SmartDocScanner.app` cũ (dữ liệu không mất, cùng bundle ID). Bộ cài Windows đè đúng thư mục cũ, bỏ `SmartDocScanner.exe` và lối tắt *SmartDoc Scanner* trong Start.
- Số build (`CURRENT_PROJECT_VERSION`) vẫn là số commit, nay đếm trên cả repo chung nên nhảy từ 362 lên khoảng 1300 — vẫn tăng dần, nút Cập nhật so số build vẫn đúng.
- Nút Cập nhật đọc `release/latest.json` theo đường dẫn thư mục lúc build. App dựng từ chỗ cũ (`~/Documents/jobs/scan_ai`, hay `smartdoc-scanner/` trước khi đổi tên) vẫn đọc `release/` ở đó: bản đầu tiên dựng ở `ba-nin-quet/` thì cài tay (mở `.dmg` trong `release/`), hoặc chép `latest.json`, `SHA256SUMS.txt` và gói `-portable.zip` mới sang `release/` cũ để app cũ tự cập nhật một lần; từ đó app đọc `release/` ở chỗ mới.
- `scripts/iphone-install.sh` dựng iPhone từ `main` của repo chung; nhánh chưa gộp vào `main` thì từ commit đang đứng (`SMARTDOC_PHONE_REF` để chọn khác). Lượt tự gia hạn (15 phút một lần) dùng bản nguồn đã chép trong `~/Library/Application Support/SmartDocPhoneInstall`, không phụ thuộc thư mục này; nó cài lại cả máy nào còn bản cũ hơn bản nguồn đó.
- Nhánh còn ở repo cũ chưa gộp vào `main` của nó thì kéo sang bằng `git subtree pull --prefix=ba-nin-quet ~/Documents/jobs/scan_ai <nhánh>` (chạy từ gốc repo chung).

## Phát triển

```bash
swift test --package-path Packages/SmartDocCore
```

**Mac và iPhone luôn cùng bản.** Đồng bộ đơn báo "Bá Nin Quét trên Mac và iPhone khác bản" khi một bên có trường mới mà bên kia chưa biết, nên mọi lần đưa bản mới lên máy đều cài cả hai bằng một lệnh, không cài riêng một bên:

```bash
./scripts/update-all.sh
```

Lệnh dựng app Mac (vào `release/` của thư mục chính) và cài mọi iPhone đã ghép từ cùng một commit, cùng số build (mặc định `origin/main` vừa fetch; truyền nhánh hay commit để chọn khác, bản chưa commit thì `"$(git stash create)"` sau khi `git add` file mới). App Mac đang mở thì được bảo tự cập nhật (thông báo hệ thống trong máy, tên ở khóa `SDInstallRequest` của Info.plist): app làm như bấm Cập nhật app… › Cập nhật ngay — kiểm chữ ký, ghi nốt đơn, thay app, mở lại; đang quét thì hộp Cập nhật báo bận. App đang tắt thì script thay gói app rồi mở. iPhone đang khóa hay khác Wi‑Fi thì lượt tự gia hạn cài cho nó khi máy sẵn sàng (`scripts/iphone-install.sh --status` hiện máy nào "còn bản cũ"). `SMARTDOC_SKIP_MAC=1` / `SMARTDOC_SKIP_IPHONE=1` bỏ một bên khi chỉ thử.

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

Logo (trang giấy có bản đồ thửa, một thửa tô cam, khung quét, nền xanh lá) vẽ bằng mã trong `scripts/make-icon.swift`: sửa ở đó rồi chạy lại để ghi đè icon của Mac, iPhone (bản sáng, tối, tô màu, cùng icon phụ Giáng sinh `AppIcon-GiangSinh` đổi theo Cài đặt › Chủ đề), Windows (`SmartDoc.ico`), Android (adaptive icon) và `site/assets/icon-128.png`; đầu script liệt kê các file nó ghi. Icon Mac (`App/macOS/Assets.xcassets/AppIcon.appiconset`) cũng là nguồn `.ico` của bản phát hành Windows (`scripts/windows/build.py`). Mùa Giáng sinh app Mac lấy bộ `AppIcon-GiangSinh` (cùng hình iPhone, trong thân bo góc của Mac) làm icon chính, đặt ở `ASSETCATALOG_COMPILER_APPICON_NAME` trong `App/SmartDocScanner.xcodeproj`; Mac không đổi được icon trong Finder lúc chạy như iPhone, nên hết mùa đổi lại `AppIcon` rồi dựng bản mới.

```bash
swift scripts/make-icon.swift
```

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
