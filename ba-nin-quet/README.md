# Bá Nin Quét

App Mac quét hồ sơ đất đai với iPhone làm camera. Tự đặt tên theo số seri trên trang 1 GCN, kiểm tra lô và xuất đúng chuẩn file đang dùng. Mọi xử lý tài liệu chạy trên máy.

Bản Windows x64 dựa trên macOS 1.0.26 có bộ cài và bản portable. Xem [hướng dẫn cài Windows và chuyển lô từ Mac](docs/windows.vi.txt).

- Tính năng, và nền nào (Android / iPhone / Mac / Windows) có tính năng nào: [docs/features.vi.md](docs/features.vi.md)
- Kế hoạch: [plan.md](plan.md)
- Bắt đầu nhanh: [docs/quick-start.vi.md](docs/quick-start.vi.md)
- Xử lý sự cố: [docs/troubleshooting.vi.md](docs/troubleshooting.vi.md)
- Khu Bản đồ (Mac; iPhone lấy tờ từ máy chủ trung tâm Bá Nin — ghép ở Cài đặt › Máy chủ Bá Nin — hay bản đồ của giao diện Bá Nin từ Mac; xếp theo tờ 2 cấp như trang Bản đồ trên web; ảnh nền Apple / Google dưới các thửa): [docs/map-mode.vi.md](docs/map-mode.vi.md)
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
- `scripts/iphone-install.sh` dựng iPhone từ `main` của repo chung; nhánh chưa gộp vào `main` thì từ commit đang đứng (`SMARTDOC_PHONE_REF` để chọn khác). Lượt tự gia hạn (15 phút một lần) và lượt app Mac cài khi iPhone bấm Cập nhật ngay dùng bản nguồn đã chép trong `~/Library/Application Support/SmartDocPhoneInstall`, không phụ thuộc thư mục này.
- Nhánh còn ở repo cũ chưa gộp vào `main` của nó thì kéo sang bằng `git subtree pull --prefix=ba-nin-quet ~/Documents/jobs/scan_ai <nhánh>` (chạy từ gốc repo chung).

## Phát triển

```bash
swift test --package-path Packages/SmartDocCore
```

**Gửi bản mới như Apple đẩy bản cập nhật.** Không cài ép lên máy nào: lệnh dưới dựng bản mới cho cả Mac và iPhone từ cùng một commit, cùng số bản, rồi app tự thấy và báo; người dùng bấm **Cập nhật ngay** khi tiện:

```bash
./scripts/update-all.sh
```

Mặc định `origin/main` vừa fetch; truyền nhánh hay commit để chọn khác, bản chưa commit thì `"$(git stash create)"` sau khi `git add` file mới; tham số thứ hai là ghi chú hiện trong hộp cập nhật.

- **Số bản kiểu Apple** (`scripts/next-version.sh`, theo cách iOS 26 / 26.1 / 26.0.1): `<mùa>.<tháng trong mùa>[.<lần trong tháng>]` — mùa là năm, lên năm sau từ tháng 9 như iOS 27 ra 9/2026; tháng 9 là `.0`, tháng 11 là `.2`; bản đầu của tháng không có số cuối (`27.2`), các bản sau `27.2.1`, `27.2.2`… Build (số trong ngoặc) vẫn là số commit. Bản Windows giữ số riêng trong `scripts/windows/build.py`.
- **Mac:** bản mới vào `release/` của thư mục chính (nguồn cập nhật của app đã cài); script báo app đang mở kiểm ngay (thông báo hệ thống, tên ở khóa `SDCheckRequest` của Info.plist). App cũng tự kiểm lúc mở, 30 phút một lần và khi được dùng lại sau 10 phút. Có bản mới thì nút **Cập nhật** trên thanh công cụ có chấm đỏ, icon Dock có số 1, Cài đặt › Chung › **Cập nhật phần mềm** báo bản mới, menu thành **Cập nhật phần mềm… (có bản mới)**; bấm vào là hộp cập nhật (kiểm chữ ký, ghi nốt đơn, thay app, mở lại).
- **iPhone:** `scripts/iphone-install.sh --publish` dựng sẵn bản iPhone vào `~/Library/Application Support/SmartDocPhoneInstall` của Mac này (ghi `published.json`). iPhone đã ghép hỏi Mac sau mỗi lượt đồng bộ (`/sync/app-update`); có bản mới thì đầu trang Cài đặt có dòng **Có bản cập nhật phần mềm** kèm số đỏ, dòng Chung và tab Cài đặt có dấu đỏ. Cài đặt › Chung › **Cập nhật phần mềm** › **Cập nhật ngay**: app iPhone không tự thay mình được nên nhờ Mac (`POST /sync/app-update`), app Mac chạy `iphone-install.sh --install <UDID>` ở nền, cài qua Wi‑Fi hay cáp như lần đầu; app iPhone tự đóng khi cài xong, Mac hiện thông báo. Mỗi bản dựng cho một máy mang mã máy ấy (`SD_DEVICE_ID` → khóa `SDDeviceID`) để Mac cài đúng máy. Cần: iPhone mở khóa, cùng Wi‑Fi, app Mac đang mở.
- **Gia hạn 7 ngày** (Apple ID miễn phí): launchd 15 phút kiểm một lần, máy nào chữ ký còn dưới 2 ngày thì cài lại bằng bản mới nhất đã gửi; máy còn bản cũ mà chưa tới hạn thì để yên. `scripts/iphone-install.sh --status` hiện máy nào chưa lên bản đã gửi.
- **Cài thẳng** (máy còn bản chưa có Cập nhật phần mềm — iPhone trước 27.2, Mac trước 27.2 —, hay cần gấp): `./scripts/update-all.sh --cai-ngay [ref]` gửi rồi cài luôn lên Mac (app đang mở được bảo tự cập nhật qua `SDInstallRequest`, đang tắt thì thay gói rồi mở) và mọi iPhone với tới được. `SMARTDOC_SKIP_MAC=1` / `SMARTDOC_SKIP_IPHONE=1` bỏ một bên khi chỉ thử. Mac và iPhone khác bản thì đồng bộ đơn báo "khác bản… Vào Cập nhật phần mềm trên cả hai máy".

```bash
./scripts/build-release.sh 27.2 "Ghi chú phiên bản"
```

```bash
./scripts/verify-release.sh
```

```bash
./scripts/eval-serial.sh ~/Documents/jobs/cds_bn
```

Build mới vào `release/` là nguồn của Cập nhật phần mềm trên máy này (`build-release.sh` không có số bản thì tự tính bằng `next-version.sh`).

Logo (trang giấy có bản đồ thửa, một thửa tô cam, khung quét, nền xanh lá) vẽ bằng mã trong `scripts/make-icon.swift`: sửa ở đó rồi chạy lại để ghi đè icon của Mac, iPhone (bản sáng, tối, tô màu, cùng hai icon phụ Giáng sinh `AppIcon-GiangSinh` và Tết `AppIcon-Tet` đổi theo Cài đặt › Giao diện › Chủ đề), Windows (`SmartDoc.ico`), Android (adaptive icon) và `site/assets/icon-128.png`; đầu script liệt kê các file nó ghi. Icon Mac (`App/macOS/Assets.xcassets/AppIcon.appiconset`) cũng là nguồn `.ico` của bản phát hành Windows (`scripts/windows/build.py`). Mùa Giáng sinh app Mac lấy bộ `AppIcon-GiangSinh` (cùng hình iPhone, trong thân bo góc của Mac) làm icon chính, đặt ở `ASSETCATALOG_COMPILER_APPICON_NAME` trong `App/SmartDocScanner.xcodeproj`; Mac không đổi được icon trong Finder lúc chạy như iPhone, nên hết mùa đổi lại `AppIcon` (hay `AppIcon-Tet`) rồi dựng bản mới. Cả ba bộ icon Mac vào gói app (`ASSETCATALOG_COMPILER_INCLUDE_ALL_APPICON_ASSETS`): Cài đặt › Chung › **Chủ đề** (Giáng sinh, Tết, Mặc định) đổi icon trên Dock, bảng ⌘Tab lúc app đang chạy; chưa chọn thì theo icon lúc dựng.

Chủ đề Tết (iPhone: Cài đặt › Giao diện › Chủ đề; Mac: Cài đặt › Chung › Chủ đề): icon nền đỏ son, khung quét vàng, thửa vàng, cành đào nở trên góc khung quét. iPhone thêm màu nhấn đỏ son và hoa, cánh đào rơi thưa ở đầu khu Scan (`AppTheme.swift`, tắt khi bật Giảm chuyển động); Mac giữ màu nhấn của hệ thống.

```bash
swift scripts/make-icon.swift
```

### Dựng bản iPhone không cần Mac

Workflow `.github/workflows/ba-nin-quet-iphone.yml` (18/11/2026) chạy trên máy macOS của GitHub mỗi khi PR sửa `App/iOS/`, dự án
`SmartDocPhone.xcodeproj` hay `Packages/SmartDocCore/` (hoặc bấm tay ở tab Actions › Bá Nin Quét iPhone › Run workflow): test lõi
(`swift test`), dựng app iPhone bản Release **không ký**, gói thành `BaNinQuet-iPhone-<commit>.ipa` ở mục Artifacts của lượt chạy
(giữ 7 ngày). Lỗi dựng thì tải `xcodebuild-log`. Bản này không có `SD_GOOGLE_CLIENT_ID` (đăng nhập Google Drive trên iPhone không
dùng được); máy chủ trung tâm, bản đồ, quét, làm đơn vẫn chạy.

Cài lên iPhone từ máy Windows (iPhone không nhận app chưa ký, cắm cáp thôi chưa đủ): cài **Apple Devices** (Microsoft Store) cho
Windows nhận iPhone, rồi **Sideloadly** → cắm cáp, chọn tệp `.ipa`, đăng nhập Apple ID (nên dùng một Apple ID riêng; tài khoản miễn
phí được), **Start**. Lần đầu trên iPhone: Cài đặt › Quyền riêng tư & Bảo mật › **Chế độ nhà phát triển** bật, và Cài đặt › Cài đặt
chung › VPN & Quản lý thiết bị › tin cậy Apple ID đó. Apple ID miễn phí: app hết hạn sau **7 ngày** — cài lại bằng Sideloadly (cùng
Apple ID thì giữ dữ liệu), tối đa 3 app tự ký mỗi máy. Sideloadly có thể đổi mã gói khi mã `com.stephhoang.smartdoc.phone` đã thuộc
team khác: khi đó là một app riêng, không chung dữ liệu với bản cài từ Mac.

### Bản Android

Bản chuyển của app iPhone sang Kotlin + Jetpack Compose, ở `App/Android/` (đang làm theo giai đoạn). Xem [App/Android/README.md](App/Android/README.md).

Đơn ĐKĐĐ làm trọn trên điện thoại (chụp căn cước, điền, ký, lưu) **tự gửi lên máy chủ trung tâm khi lưu** (18/11/2026), không cần máy tính: mỗi đơn hiện *Đã gửi máy chủ* / *Chờ gửi* / *Lỗi gửi*, mất mạng thì tự gửi lại; nút máy chủ của lô đơn là *Gửi lại tất cả* — mục *Lô đơn — tự gửi khi lưu* trong README của bản Android.

Bản Android nối máy chủ trung tâm Bá Nin và **tự cập nhật** từ đó (17/11/2026): máy chủ phát APK mới thì app báo lúc mở (khi đã đăng nhập) hay khi bấm *Kiểm tra bản mới* ở Cài đặt; người dùng bấm **Cập nhật** mới tải, rồi trình cài của Android hỏi lại trước khi cài. Số bản ghi một nơi (`versionName` trong `App/Android/app/build.gradle.kts`, `versionCode` tính từ đó); mỗi lần phát hành tăng số đó rồi chạy `trung_tam/trien_khai/phat_hanh_android.py` của kho chung — mục *Tự cập nhật* và *Số bản và phát hành* trong README của bản Android.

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
