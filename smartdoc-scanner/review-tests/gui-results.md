# Kiểm thử GUI SmartDoc Scanner — 06/11/2026

Bản đã thực sự mở và thao tác: `/Applications/SmartDocScanner.app`, 1.0.0 build8. Dùng duy nhất hồ sơ giả trong lô `TEST-Codex-UI-06-11`; không sửa hoặc tải hồ sơ thật. Bộ nguồn `/tmp/SmartDoc-Codex-UI-5edxqwai`.

| Ca thực thi | Kết quả |
| --- | --- |
| Nhập GCN PDF2trang bằng menu Thêm file quét | PASS: giữ2trang, chuyển sang chờGT |
| Tự đọc tên bìa giả AB123456 | Gợi ý B123456, không tự chấp nhận; chưa đạt đọc đúng mẫu này |
| Xuất khi tên chưa xác nhận | PASS: chặn, báo1hồ sơ chờ xác nhận |
| Sửa tên giả và Xác nhận | PASS: lưuAB123456 |
| Nhập GT PDF4trang | PASS: cùng hồ sơ/mã, tổng6trang |
| Xem GT | PASS: đủ nhãnGT REVIEW PAGE1..4 |
| Xuất lô | PASS:2PDF vàZIP |
| Kiểm độc lập file xuất bằng PDFKit | PASS:GCN2trang,GT4trang; A4; nhãn đúng thứ tự |
| ZIP kiểm CRC và danh sách | PASS:2entry đúngGCN/GT |
| App mở lại ZIP vừa xuất | PASS kiểm cấu trúc:1hồ sơ/GCN2/GT4,1đạt/0cảnh báo/0lỗi |
| Nút quét iPhone của app | CHƯA ĐẠT: menu chỉ có placeholder disabled |
| Menu quét của Finder trên cùng máy | Scan Documents ENABLED; chưa kích hoạt camera |

Google Drive: tạo folder TEST-SmartDoc-Codex-2026-11-06 bên trong folder người dùng chỉ định. [Mở thư mục thử](https://drive.google.com/drive/folders/1JUdyJr6w1hn6E1eu00xjJolJhvR0vUJQ). Tải PDF GCN giả14KB bằng Chrome: **1 upload complete**; mở preview trênDrive đủ2trang, đúng nhãn SYNTHETIC và PAGE1/2. Không tải vào thư mục ngày làm việc. **Đây là kiểm quyền ghi bằng trình duyệt; OAuth và upload trực tiếp từ app chưa được nghiệm thu.**

Lỗi tìm thêm khi review Drive có ca tái hiện: R19/R20/R21 tại CODEX_REVIEW.md. Build8 có trước các bản sửa này, nên kết quả GUI không chứng nhận bản cài mới sau sửa.

## Kiểm lại bản cài 1.0.2 build 14

Đã thực thi trên `/Applications/SmartDocScanner.app` sau khi Claude bàn giao. Binary trùng portable 1.0.2 build 14; chữ ký verify PASS; 10 kiểm tra artifact PASS. Log `/tmp/scan-ai-codex-release-1.0.2-build14-check.log`. Gatekeeper trên máy khác vẫn cần Developer ID/notarize.

- Lô trống: Drive disabled; Xuất lô báo chưa có hồ sơ — PASS.
- Lô mẫu từ build 8 còn nguyên 1 hồ sơ, 6 trang, tên đã xác nhận — PASS.
- Lô cũ chưa có revision xuất: Drive buộc Xuất lô trước — PASS.
- Đổi tên lô mẫu thành TEST-Codex-M6-06-11, xuất 2 PDF mới — PASS.
- Drive chưa cấu hình: báo thiếu Google Client ID — PASS.
- Đổi tiếp tên thành TEST-Codex-M6-EDIT-06-11, bấm Drive: chặn vì lô đã thay đổi sau lần xuất — PASS.
- Nút quét đã mở hộp thoại Scan Documents trên iPhone. Đã Hủy; chưa chụp hoặc nhận ảnh thật. Không còn placeholder disabled. Chưa nghiệm thu phím Option qua automation vì click có modifier vẫn khởi động lượt quét.
- Đã xuất lại TEST-Codex-M6-EDIT-06-11, để lô mẫu kết thúc hợp lệ. PDFKit kiểm GCN 2 / GT 4 trang, đúng thứ tự và A4 — PASS.

Google Cloud: chưa có project SmartDoc trong kết quả tìm. Đã chuẩn bị form New Project tên SmartDoc Scanner, ID gợi ý smartdoc-scanner-513820. **Chưa bấm Create**, chưa tạo client/token hoặc cấp quyền. Form bắt buộc chọn tài khoản thanh toán và không có lựa chọn No Billing; đã hỏi user tự hoàn tất bước này hoặc cung cấp cấu hình có sẵn. Không đụng project khác. Upload từ app vẫn chưa được nghiệm thu.

## 1.0.5 build 18 — sửa giấy tờ quét trước GCN

- Bản thử riêng, dữ liệu giả: hai nút Quét GCN/Quét GT trước hiện đúng; chuyển 1 trang GCN sang GT và đổi chỗ hai nhóm bằng menu Chuyển thành công; mở lại giữ đúng trang.
- Bản sửa R24: chọn hồ sơ GT-only tự mở GT, hiển thị đồng hồ và Chờ GCN, không báo lỗi OCR; xuất khi thiếu GCN bị chặn.
- Gói 1.0.5: 10/10 artifact checks PASS. Codex bấm Cập nhật ngay trong bản cài 1.0.2; app tự thoát/mở lại 1.0.5 build 18. Chữ ký verify PASS, binary trùng Release.
- Dữ liệu app thật đã sao lưu trước cập nhật. Theo bug người dùng báo, chuyển đúng hồ sơ 1 trang từ GCN sang GT. App còn 2 hồ sơ/7 trang; 7/7 file trang nguyên checksum, hồ sơ giả GCN 2+GT 4 không đổi. Để sẵn tab GT(1), trạng thái Chờ GCN. Không lưu ảnh/định danh thật và không upload.
- Kiểm tự động độc lập: 171 core test/33 suite + 5 AppModel test PASS. Không coi fault-injection ở core là test ổ đầy qua GUI; chưa quét lượt camera mới trên 1.0.5 hoặc OAuth Drive thật.

## 1.0.6 — Camera trên bàn, đang nghiệm thu

Bản UI riêng `SmartDoc-Codex-Desk-UI-dp14id8k` dùng nguồn ảnh giả trễ 700 ms, giữ nguyên DeskView/AppModel, chỉ thay bootstrap để không bật camera. Dữ liệu hoàn toàn riêng.

- Space một lần lưu GT 1; giữ Space 1,8 giây chỉ thêm một trang, GT 2 — PASS.
- Chuyển GCN, chụp 2 lần: cùng hồ sơ có GCN 2 + GT 2; đọc mã giả AB 123456 — PASS.
- Hồ sơ tiếp theo trở về GT theo lựa chọn đầu tiên — PASS.
- Space rồi bấm Kết thúc khi ảnh đang về: vẫn lưu GT 1 cho hồ sơ thứ hai. Manifest và UI đều có 2 hồ sơ/5 trang — PASS.
- Quay về cửa sổ chính còn cả Quét GCN, Quét GT trước và Camera trên bàn — PASS.
- Đây là sự kiện phím và lưu ảnh giả qua UI thật; không chứng nhận chất lượng ảnh iPhone.

Portable **build 24**, bản chép `SmartDoc-Codex-Camera-Live-f34r1a0q` (bundle ID/root riêng): preview iPhone thật hiện được; chụp GT bằng Space làm app SIGABRT vì kích thước ảnh không khớp active format. Chưa có ảnh lưu. **R25 đang chặn phát hành**, chi tiết CODEX_REVIEW.md. Không sửa dữ liệu app đang cài, không đưa hình camera vào tài liệu/fixture.

**Bản sửa build 26, commit `0690207`:** GUI từ đúng source, `SmartDoc-Codex-UI-B26-_swwa7zy`, chỉ thay bootstrap bằng ảnh giả trễ 2,5 s. Khi bấm Space, bộ chọn camera/Xoay/Cắt và nút Chụp đều disabled trong lúc chụp, mở lại sau lưu. Khi camera vẫn mở, chuyển sang cửa sổ chính, gõ `AB`, Space, `123456` trong ô seri: hiện `AB 123456`, manifest vẫn 1 GT/0 GCN, không chụp thêm. Chọn gói cập nhật lúc camera đang mở: báo bận và không cài — PASS. Bản GUI giả đã đóng.

Retest thật build 26 đã mở đúng portable trong vùng dữ liệu riêng. macOS đang chờ người dùng cho phép camera cho build mới; **chưa có callback ảnh thật hoặc số đo độ phân giải cho build 26**. Không phát hành chỉ dựa trên test giả.

### Hoàn tất kiểm tra trên iPhone và cài bản 1.0.6

Sau khi quyền camera có hiệu lực, Codex chạy lại R25 trên iPhone thật bằng portable build 26 với dữ liệu riêng. Giữ Space ở GT, chuyển GCN, bật Cắt và Xoay, đóng lúc ảnh cuối đang về. Ba ảnh trong lượt này đều có callback 1920×1440 và lưu được, GT 1 + GCN 2 cùng hồ sơ. Một ảnh GT từ trước ở hồ sơ khác vẫn nguyên. Tắt camera, trở về hai nút quét cũ và Camera trên bàn. Chưa thử rút cáp hay đo độ nét/cắt biên trên giấy GCN thật.

Codex cập nhật bản cài qua nút Cập nhật ngay từ 1.0.5 (18) lên 1.0.6 (26). Bản cài có chữ ký hợp lệ, executable trùng portable. Đã kiểm 7 lô, 3 hồ sơ, 13 trang và 21/21 file Batches/Drive khớp bản sao lưu trên máy trước cập nhật. Đường dẫn sao lưu riêng là `~/Library/Application Support/SmartDocScanner Backups/Before-1.0.6-b26-20261106-073559`.

### Drive thật qua SmartDoc

1. Google xác nhận tạo Desktop OAuth client cho Mac. Client ID đã lưu trong Cài đặt, Keychain có mục client-secret. Google Auth ở chế độ Testing, một tester là tài khoản chủ project.
2. Bắt đầu đăng nhập từ app cài 1.0.5, chọn duy nhất thư mục TEST qua Picker, nhận callback và thấy tài khoản đã đăng nhập ở quyền tối thiểu `drive.file`.
3. Lô riêng `TEST-Drive-SmartDoc-20261106` chứa đúng hai PDF từ fixtures giả. Xác nhận lại seri mẫu trước xuất. Các PDF xuất có 2 và 4 trang. Lượt đầu tải mới 2, lỗi 0. Lượt hai tải mới 0, đã có 2, xung đột 0, lỗi 0.
4. Kiểm độc lập trong Google Drive. Thư mục `6/11` bên trong TEST có đúng hai file. Preview GCN hiện trang 1–2 và GT hiện trang 1–4 đúng nhãn mẫu đến trang cuối. [Mở kết quả trên Drive](https://drive.google.com/drive/folders/1qjBLWYyQtS3H1WVGIN4koCmG1E76iItK).
5. Sau cập nhật 1.0.6, app nhận lại tài khoản và đúng thư mục TEST. Tải lại được 0 mới, 2 đã có, 0 lỗi. Đã trả giao diện về lô người dùng đang mở trước khi thử. Chưa thực hiện tải lô thật.

### R26 — kiểm công cụ cắt lại trên ứng viên

Codex dựng cửa sổ thật từ snapshot `scan-ai-codex-card-ui-src-fqb1fc1j`, bundle ID và thư mục riêng. Lô do build 26 tạo, GT một trang giả 1440×1080 trên nền xanh. Mở Cắt lại, khung gợi ý ôm đúng thẻ. Kéo góc trái trên một đoạn nhỏ thấy chỉ góc đó di chuyển theo con trỏ. Tự nhận lại → Áp dụng, trang còn 437×680, ảnh toàn khung được giữ riêng. Thoát và mở lại, Về ảnh gốc khôi phục 1440×1080 và đúng SHA-256 của ảnh trước khi hoàn tác. Vẫn chỉ 1 hồ sơ, 1 trang. Editor lần mở đầu có thời gian chờ khởi tạo Vision; lần sau đã sẵn sàng khi mở.

Bài kiểm xuất độc lập trên lõi ứng viên dùng một trang giả tự cắt 438×681 trong GCN và GT. Kiểm ảnh nhúng bên trong hai PDF đều là 438×681; ZIP chứa đúng hai PDF và không chứa JPEG toàn khung. Kiểm này dùng toàn ảnh giả.

Đã cài **1.0.7 build 38** bằng updater sau khi người dùng xác nhận bỏ lượt iPhone. Đã kiểm nút Hủy chờ, app mở lại và cả Quét GCN/Camera trên bàn hiện trong giao diện chính. Chữ ký và executable khớp gói đã nghiệm thu. 23/23 file Batches/Drive giữ nguyên SHA-256, đủ 3 lô, 6 hồ sơ, 19 trang tại thời điểm cập nhật.
