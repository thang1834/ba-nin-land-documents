# Kết quả kiểm thử

Ngày 06/11/2026. Máy: MacBook M3 Pro, 18 GB, macOS 27.2, Xcode 27.2. Số liệu trên hồ sơ thật chỉ ghi dạng thống kê. Trừ khi ghi rõ, các kết quả dưới đây chưa có iPhone thật. Camera trên bàn và Drive đã chạy thật, xem hai mục tương ứng.

## Tự động

| Hạng mục | Lệnh | Kết quả |
| --- | --- | --- |
| Test lõi | `swift test --package-path Packages/SmartDocCore` | PASS, 471 test |
| Build app Mac | `xcodebuild` | PASS |
| Kiểm tra gói | `scripts/verify-release.sh` | PASS |

## Trên dữ liệu thật trong `cds_bn`

| Hạng mục | Kết quả |
| --- | --- |
| Mở 9 ZIP cũ | 9/9, đủ 383 PDF |
| Kiểm tra 192 hồ sơ | Đúng 1 hồ sơ thiếu GT, 1 GCN 3 trang, 181 file tên kiểu cũ |

### Đọc số seri (192 GCN có tên sẵn, chỉ dùng trang 1)

| Trạng thái | Hồ sơ | Ghi chú |
| --- | --- | --- |
| Tự đặt tên, không hỏi | 100 (52,1%) | 100 đúng, 0 sai |
| Điền sẵn, chờ xác nhận | 62 (32,3%) | 57 đề xuất đúng |
| Không đọc được, nhập tay | 30 (15,6%) | |

- Theo dạng seri: chỉ tiền tố hai chữ được tự đặt. Tiền tố một chữ (63 hồ sơ) luôn cần xác nhận.
- 0 sai trên 100 vẫn cho phép tỷ lệ sai thật tới khoảng 3%. Quy tắc được chọn sau khi nhìn dữ liệu, nên chưa phải kiểm chứng độc lập.
- Số đo trên PDF đã qua CamScanner, không phải bản quét trực tiếp.

### Mẫu bìa dọc, số 2 chữ 8 số ở chân trái

Bản 1.0.8 chặn cả bìa thật của mẫu này, vì bìa có sẵn các chữ như thửa đất, diện tích. Bản 1.0.9 nhận bằng bố cục: QR trên cùng, tiêu đề, số ở chân trái.

| Trên 192 GCN | 1.0.8 | 1.0.9 |
| --- | --- | --- |
| Tự đặt | 100, sai 0 | 106, sai 0 |
| Gợi ý | 63, đúng 58 | 66, đúng 61 |
| Nhập tay | 29 | 20 |
| Mẫu 2 chữ 8 số tự đặt | 0/9 | 6/9, 3 còn lại là gợi ý hoặc nhập tay |
| Bìa bị coi là trang nội dung | 16 | 7 |
| Trang nội dung đặt nhầm làm bìa | 0/192 tự đặt | 0/192 tự đặt, 0/192 nhận là bìa dọc |

Codex đo độc lập trên 193 GCN: 107 tự đặt đều đúng, 66 gợi ý với 61 trùng, 20 nhập tay, 193/193 trang nội dung bị chặn. Tên đã xác nhận không bị thay. 0 sai trên 106 vẫn cho phép tỷ lệ sai thật khoảng 3%. Mẫu mới chỉ có 9 hồ sơ nên chưa đủ để kết luận tỷ lệ riêng.

### Quét ngược trang (trang nội dung nằm đầu)

| | Trước khi chặn | Sau khi chặn |
| --- | --- | --- |
| Tự đặt nhầm | 21/192, đều sai | 0/192 |
| Trang nội dung được nhận ra | | 192/192 |
| Bìa bị nhận nhầm là trang nội dung | | 16/192, chuyển sang nhập tay |

### Sổ cũ quét mặt ngoài: khung "cần chú ý" ở trang sau (10/11/2026)

Trang sau của sổ cũ nằm cạnh bìa khi quét mặt ngoài, và khung "người được cấp giấy chứng nhận … cần chú ý" nhắc tới diện tích thửa đất, mục đích, thời hạn sử dụng. Bìa vì thế bị coi là trang nội dung dù số seri đọc rõ. Bộ đọc nay bỏ các dòng nằm dưới tiêu đề khung khi đếm dấu hiệu.

| Trên 192 GCN của cds_bn, 0 lượt Vision lỗi | Trước | Sau |
| --- | --- | --- |
| Tự đặt | 106, sai 0 | 112, sai 0 |
| Gợi ý | 66, đúng 61 | 67, đúng 62 |
| Nhập tay | 20 | 13 |
| Bìa bị coi là trang nội dung | 7 | 0 |
| Bìa có đúng 1 dấu hiệu (dưới ngưỡng) | 68 | 1 |
| Trang nội dung bị chặn khi nằm đầu | 192/192 | 192/192, số dấu hiệu từng trang không đổi |

Trên trang 1 của 121 hồ sơ đã có tên trong thư viện app: bìa bị coi là trang nội dung 10 → 2 (một là trang nội dung thật quét lên đầu, một là bìa có chữ ghi thêm ở bảng thay đổi), không thêm ca tự đặt lệch tên đã lưu.

Lưu ý khi đo: chạy hai bộ đo Vision cùng lúc, hoặc cùng lúc với bộ test, Vision trả rỗng hoặc lỗi hàng loạt (một lượt 1049/1206 lượt đọc lỗi) và số đo sai hẳn. Chạy từng bộ một và xem dòng số lượt lỗi trước khi tin kết quả.

Còn mở: một hồ sơ trong thư viện app có chữ Q ở tiền tố hai chữ bị đọc thành O với 7 phiếu, độ tin cậy 1,0, tức đã tự đặt sai; người dùng đã sửa tay. Có từ trước thay đổi này.

## Cập nhật app, chạy trên app đã ký

| Ca | Kết quả |
| --- | --- |
| Bản mới ký đúng | Nhận |
| Cùng phiên bản | Từ chối |
| Ký ad-hoc giả | Từ chối |
| Bị sửa sau khi ký | Từ chối |
| Sai bundle ID | Từ chối |
| Sai SHA-256 | Từ chối, bản cũ giữ nguyên |
| Thay app thật 1.0.0 lên 1.0.1 | Thay xong, chữ ký hợp lệ, mở được, bản sao lưu tự dọn |

Bấm nút Cập nhật trong giao diện, qua Accessibility:

| Ca | Kết quả |
| --- | --- |
| Sheet hiện phiên bản và ghi chú | PASS |
| 1.0.0 lên 1.0.1 trên bản cài | Thay được, nhưng không tự mở lại vì AppKit không thoát khi còn sheet. Đã sửa |
| 1.0.2 lên 1.0.3 trên bản sao thử | Thay xong, mở lại sau 1 giây với tiến trình mới, bản sao lưu tự dọn |

## Quét GT trước và chuyển trang

Test lõi đều PASS: GT trước rồi GCN vào một hồ sơ; xuất đúng tên chung; chuyển trang giữ file, thứ tự, độ xoay; bìa đổi thì bỏ tên và đọc lại; kết quả đọc cũ bị bỏ; đổi chỗ GCN và GT; tên đã xác nhận được giữ; app chết trước khi ghi manifest.

Chạy `CodexDocumentRoutingTests`, `CodexRecoveryTests`, `CodexScanRoutingTests`, `AppViewedKindTests` trên `AppModel` bằng harness riêng, mỗi suite một tiến trình: 10/10 ca PASS. Giao diện dựng ngoài màn hình với dữ liệu giả: bản quét GT đầu tiên của lô mở tab GT, hồ sơ và thanh dưới hiện Chờ GCN, không báo đỏ.

Một lượt quét ghi manifest đúng một lần, gồm cả trang và trạng thái tên. Test đếm số lần ghi cho mọi đích quét; thay trang và xóa trang bìa cũng vậy. Lỗi ghi rồi Thử lại không tạo hồ sơ hay trang trùng.

Bản 1.0.5 đóng gói chưa bấm thử trong giao diện. Quét thật: NOT RUN.

## Camera trên bàn

Build 26 chạy trên iPhone thật do Codex thực hiện, dữ liệu giả, thư mục riêng:

| Ca | Kết quả |
| --- | --- |
| GT, tắt Cắt, giữ phím cách 1,5 giây | PASS, lưu đúng 1 ảnh |
| GCN, bật Cắt và Xoay, chụp 2 ảnh | PASS, cùng hồ sơ |
| Bấm Kết thúc lúc ảnh đang về | PASS, đủ 3/3 ảnh |
| Ảnh thật từ photo output | 3 lần đều 1920×1440 |
| Trang lưu | GT 1920×1440, GCN 1440×1920 |
| 1 GT có từ lượt trước | Giữ nguyên |
| Scan Documents | Vẫn còn |

Build 24 trước đó làm app thoát khi chụp vì yêu cầu kích thước ảnh không khớp format đang hoạt động; build 26 đã hết.

Trang GCN bật Cắt vẫn đủ khung 1440×1920, nên chưa chứng minh được Cắt theo giấy trên giấy thật. Đọc seri trên ảnh chụp thật: NOT RUN. Rút cáp và iPhone tạm dừng: NOT RUN.

Các dòng dưới dùng nguồn ảnh giả:

| Hạng mục | Kết quả |
| --- | --- |
| Đích ghim khi đổi sidebar, nhiều ảnh cùng hồ sơ, GT trước | PASS |
| Lỗi ghi: giữ ảnh, khóa chụp, Thử lại không tạo hồ sơ trùng | PASS |
| Đóng cửa sổ khi đang lưu, hoặc còn ảnh chưa lưu | PASS, ảnh chuyển vào danh sách bản quét chưa lưu |
| Mất camera giữa lúc chụp | PASS, ảnh đã về vẫn lưu, không đổi camera |
| Phím cách: giữ phím, đang gõ chữ, cửa sổ khác, có phím bổ trợ | PASS |
| Không có iPhone | PASS, không tự chọn camera của Mac hay Desk View |
| Cắt theo giấy trên ảnh giả thẳng, nghiêng, phối cảnh | PASS, còn đủ 4 góc |
| Giấy ra ngoài khung | PASS, giữ toàn ảnh |
| Cửa sổ dựng ngoài màn hình với nguồn giả | PASS, có thumbnail, số trang, thông báo đã lưu |
| Cập nhật khi đang mở camera | PASS, bị chặn |
| Đóng cửa sổ khi macOS đang hỏi quyền camera | PASS, không mở lại camera |
| Đổi xoay hoặc cắt sau khi bấm chụp | PASS, ảnh đó giữ lựa chọn lúc bấm |

Đo thiết bị bằng AVFoundation, phiên chụp chưa chạy: cả 8 format của iPhone và Desk View đều công bố tối đa 1920×1440 (2,8 MP), không format nào hỗ trợ ảnh chất lượng cao. Ảnh thật trên build 26 khớp số này: 1920×1440, không có mức 12 MP trên thiết bị và bản macOS đang dùng.

Mô phỏng đọc seri trên 192 bìa GCN, dựng lại ở độ phân giải thấp hơn, chỉ thống kê:

| Cạnh dài | Tự đặt | Sai | Gợi ý (đúng) | Nhập tay |
| --- | --- | --- | --- | --- |
| 3400 px | 100 | 0 | 63 (57) | 29 |
| 1920 px | 101 | 0 | 62 (56) | 29 |
| 1500 px | 101 | 0 | 63 (53) | 28 |

Đây là cận trên: bản quét đã qua CamScanner được thu nhỏ sạch, không có ống kính, ánh sáng hay phối cảnh như ảnh chụp thật.

## Cắt theo giấy với thẻ nhỏ

Người dùng báo chụp thẻ GT thì trang giữ cả nền, thẻ nhỏ khoảng 17% khung. Đo trên ảnh giả cùng cỡ: bộ nhận tài liệu định vị đúng thẻ nhưng độ tin cậy chỉ 0,25–0,31, dưới ngưỡng 0,8, nên build 26 giữ toàn ảnh kể cả khi Cắt theo giấy đang bật. Chưa xác định được lúc người dùng chụp công tắc đang bật hay tắt.

Trên ảnh giả, thẻ 17% khung lệch trái:

| Ca | Kết quả |
| --- | --- |
| Thẻ thẳng, nghiêng 4°, 7°, 12°, -9° | Cắt được, đủ 4 mép |
| Bàn xám, thẻ xanh nhạt trên bàn sáng | Cắt được, đủ 4 mép |
| Thẻ cạnh điện thoại, hai thẻ cùng khung | Giữ toàn ảnh, báo nhiều vật giống giấy |
| Thẻ ra ngoài khung | Giữ toàn ảnh |
| Mặt bàn trống | Giữ toàn ảnh, báo không thấy mép |
| Đường kẻ trên bàn tạo hình chữ nhật | Không coi là giấy |

Cắt lại trên trang đã lưu, Về ảnh gốc, lỗi ghi giữa chừng, xóa trang kèm ảnh gốc, tên đã xác nhận, GT không tạo tên: PASS. Trang PDF từ Scan Documents không có nút Cắt lại.

Codex xử lý lại file GT thật của lượt người dùng báo, chỉ đọc tại máy, chỉ lấy số liệu: bản 26 giữ toàn ảnh dù bật hay tắt Cắt, bộ nhận tài liệu chỉ tự tin 0,09 và sai vị trí. Bản mới cắt còn 615×899, tắt Cắt giữ 1920×1440. Đây mới là một ảnh, chưa phải tỷ lệ nhận thẻ. Thẻ 17% khung ở 1920×1440 còn khoảng 0,5 MP.

Codex nghiệm thu build 38 trên bản portable, dữ liệu giả: Cắt lại trang cũ 1440×1080 còn 437×680, hash ảnh gốc đúng; tắt Cắt hiện lý do; bật Cắt lưu bản cắt; kéo góc, Hủy và Về ảnh gốc sau khi mở lại đều PASS; PDF và ZIP xuất chỉ chứa bản cắt. Codex cũng tạo lô bằng binary build 26, cắt lại bằng build 38, rồi build 26 từ chối lô trước khi dọn, 2/2 file nguyên vẹn.

Lô có ảnh gốc dùng schema 2, lô có Làm rõ dùng schema 3. Chạy đúng mã `BatchStore` của build 26 trên lô giả do bản mới tạo: lô có ảnh gốc bị từ chối, 2/2 file còn nguyên; lô schema 1 không có ảnh gốc vẫn mở được. Vì vậy quay về bản 1.0.6 thì các lô có ảnh gốc sẽ không mở được, nhưng không mất file.

## Tự làm rõ màu

Toàn bộ trên ảnh giả và PDF giả. Chưa chạy trên PDF thật từ Quét tài liệu iPhone.

| Hạng mục | Kết quả |
| --- | --- |
| Phiếu giả của Codex: chênh mực và nền | 80 và 94 lên 160 và 162 |
| Giấy trong bóng | 191 lên 222, không tối đi |
| Lệch sáng trái phải | 33,7 còn 2,1 |
| Nền hồng, dấu đỏ, mực xanh | Giữ màu, độ phân biệt tăng |
| Trang đã đủ tương phản | Đổi trung bình 3,3% |
| Trang trống | Không xuất hiện chi tiết mới |
| Mảng tối như ảnh chân dung | Không bị nâng như bóng đổ |
| Cùng ảnh chạy hai lần | Giống hệt từng pixel |
| PDF chỉ có ảnh, có tô nền, có ảnh trong form, ảnh chia dải | Làm rõ được |
| PDF có lớp chữ ẩn | Làm rõ được, chữ vẫn tìm thấy sau xuất |
| PDF có chữ thật, nét vẽ, ghi chú, ảnh không kín trang | Giữ nguyên PDF, báo lý do |
| Tắt làm rõ | PDF giữ nguyên dữ liệu ảnh |
| Bật tắt | File trang và ảnh gốc giữ nguyên từng byte, không đổi tên, không đọc lại seri, xuất lại được đánh dấu cần xuất |
| Cắt, xoay, chuyển nhóm, Về ảnh gốc | Lựa chọn làm rõ giữ nguyên |
| Quét lại trang | Trang mới bắt đầu tắt |
| Xuất lô có trang bật và trang tắt | Mỗi trang đúng lựa chọn |

Nhận bản quét: Hủy chờ, đổi lô, tắt Tự làm rõ hay mở camera lần nữa sau khi app đã nhận bản quét đều không đổi nơi lưu và lựa chọn của bản đó, và không hủy lượt chờ mới. PASS trên dữ liệu giả.

File không qua camera cũng được chốt lô lúc nhận. Hai file liên tiếp vẫn ghép GCN rồi GT vào một hồ sơ, kể cả khi đã sang lô khác. Bản lưu vào lô cũ không kéo màn hình hay bước đang làm của lô mới, chỉ báo đã lưu vào lô nào. PASS trên dữ liệu giả.

Chưa biết PDF thật của Quét tài liệu có lớp chữ thế nào: bản dùng được cả hai trường hợp, nhưng nếu trang bị chặn thì app sẽ báo lý do và giữ nguyên.

## Canh GCN theo hình giấy

Bản quét iPhone đặt ảnh giấy giữa một trang Letter trắng. Dựng theo cả trang thì một mặt ra A4 ngang, mặt còn lại nhỏ giữa A4 dọc. Bản 1.0.10 canh theo khung ảnh lúc xem và xuất, không đổi file đã lưu. Trên PDF giả cùng hình học Codex đo:

| Ca | Kết quả |
| --- | --- |
| Mặt dọc xoay 90° và mặt ngang của cùng GCN | Cùng khổ A4 ngang, đủ mép |
| Trang có chữ thật, lớp chữ ẩn, nét vẽ, ghi chú | Giữ nguyên khổ trang |
| Hai ảnh, ảnh nghiêng, lề có màu, ảnh quá nhỏ | Giữ nguyên khổ trang |
| Nét vẽ trước ảnh, kể cả sát mép 0,5 pt và đường viền mảnh | Giữ nguyên khổ trang |
| Ảnh có mặt nạ, bị cắt theo elip hoặc vùng nhỏ hơn ảnh | Giữ nguyên khổ trang |
| Nền trắng và vùng cắt cả trang trước ảnh | Vẫn canh theo giấy |
| Trang PDF khổ rất lớn, vượt 16 triệu điểm ảnh ở bước kiểm | Giữ nguyên khổ trang, không cấp bộ nhớ |
| GT | Không canh |
| Làm rõ trên trang có lề | Chạy được, giữ độ phân giải ảnh gốc |
| Giữ khổ trang gốc | Hoàn tác theo trang, không đổi xoay, làm rõ, tên |
| Lô đã xuất có trang PDF của GCN | Báo cần xuất lại, Drive chặn đến khi xuất lại, xuất lại không tính là đã tải |

Tải lại lên Drive sau khi xuất lại: file cùng tên khác nội dung được báo xung đột, không ghi đè. Trên hai file gốc, đo chỉ đọc, khung mới lấp 93,6% và 98,0% chiều rộng A4 ngang. Chưa xuất lô thật bằng bản này.

## Dùng lại GT

Test lõi đều PASS: file riêng, đúng thứ tự và độ xoay; khác lô; xóa hồ sơ gốc; không ghi đè GT đang có; thiếu file nguồn; app chết giữa lúc chép; mỗi hồ sơ xuất GT riêng; bản đã xuất được báo cần xuất lại.

Trên app với file giả, bản chạy riêng: nút Dùng GT ở bước 2 chép đủ 2 trang vào hồ sơ mới, tên file khác bản gốc, ghi nguồn, quay về bước quét hồ sơ mới. Bản 1.0.3 đã đóng gói chưa bấm thử trong giao diện.

## Lệnh ở thanh bên (1.0.11)

Nguyên nhân nút »: `.labelStyle(.titleAndIcon)` trên cả `NavigationSplitView` làm nút thu thanh bên của hệ thống hiện chữ, không đủ chỗ cạnh ba nút cửa sổ. Trên 1.0.10 ở cửa sổ 1180×620, cả bốn lệnh vẫn hiện, thứ bị đẩy vào » là nút thu thanh bên.

`review-tests/AppSidebarActionsTests.swift`, cửa sổ thật có toolbar, trong suốt, không lấy focus, dữ liệu giả:

| Trường hợp | Kết quả |
| --- | --- |
| Cửa sổ 1180, 1280, 1600 với thanh bên 170 và 200 | Không có », nút thu thanh bên hiện trực tiếp, không còn bốn lệnh trên toolbar |
| Ẩn thanh bên rồi mở lại | Nút hệ thống vẫn hiện khi ẩn, mở lại được |
| Thanh bên 170, 185, 200 ở chiều cao 620 | Đủ 5 nút, không cắt chữ, nút cao gần 29 pt, cần 148 pt chiều ngang, danh sách còn ít nhất 300 pt |
| Từ 40 lô trở lên, cuộn tới hàng cuối | Nút không đổi, hàng cuối đọc trọn phía trên vùng nút |
| Chưa chọn lô, lô kiểm tra, chưa xuất, đã xuất, đang xuất, đang tải lên | Bật tắt đúng điều kiện cũ |
| Bấm nút đang tắt | Không chạy lệnh |
| Bấm Xuất lô, Tải lên Drive, Cập nhật, Lô mới | Đúng lệnh cũ, giữ lô đang chọn; Lô mới tự chọn lô vừa tạo |

Trên code cũ bộ này đỏ 30 lỗi; 7 đột biến đều bị bắt, gồm đặt lại kiểu nhãn trên split view, bỏ từng điều kiện tắt, đổi lệnh, chữ quá dài, đưa nút vào lại vùng cuộn.

**Chưa kiểm:** không bấm **Mở lô** vì mở hộp thoại, không xuất thành công vì Finder nhảy lên trước, không chạm Drive thật. Lệnh của ba đường này giữ nguyên từ toolbar. Ảnh tại `review-tests/ui-1.0.11/`; `cacheDisplay` không chụp được hàng trong danh sách ở thanh bên, cả ở bản cũ, nên ảnh thấy danh sách trống, số hàng đã kiểm qua bảng.

## Tải Drive một lần bấm (1.0.15)

Chỉ dùng Drive giả và `DriveBackend` giả, PDF dựng thật từ ảnh giả.

| Trường hợp | Kết quả |
| --- | --- |
| Một lần bấm trên lô hợp lệ chưa xuất | Gửi ngay, không đánh dấu đã xuất, không đụng thư mục xuất, không mở Finder |
| Bấm lại, Thử lại cùng revision | Đúng byte cũ, Drive báo đã có; lỗi giữa chừng rồi Thử lại vẫn hoàn tất |
| Lô vừa sửa | PDF mới |
| Lô nhiều trang | Giữ đúng byte |
| Chưa chọn thư mục | Hỏi chọn, chọn xong tải tiếp, Hủy là dừng, không đoán thư mục |
| Đích mất quyền | Báo lý do, chọn lại, tải tiếp đúng lô đã chốt |
| Lý do chặn thật | Báo, không gửi |
| Thiếu GT và các cảnh báo mềm | Không hỏi, vẫn gửi, hiện trong kết quả |
| Bấm đúp, hủy khi kiểm, đăng xuất giữa chừng | Không chạy trùng, không gửi |
| Lô đổi trước khi gửi hoặc trong lúc gửi | Không gửi, hoặc không ghi đã tải |
| Tài khoản khác sau khi đăng xuất, Thử lại sau khi đổi tài khoản | Không dùng thư mục của tài khoản trước |
| Thư mục từ 1.0.14 chưa gắn tài khoản | Vẫn dùng được, sau đăng xuất thì gắn với tài khoản cũ |
| Cache thiếu file, file rỗng, bị sửa, thừa file, manifest hỏng | Dựng lại, không gửi file hỏng |
| Symlink ở file, thư mục khóa hay thư mục gốc của cache | Không đi theo, không gửi file ngoài lô, không dọn qua link |
| File khác trong thư mục `exports` | Không bị đụng |

**Đã thử rồi bỏ:** sửa ngày và `/ID` trong byte PDF. Lô dài có object Info cách cuối file hơn 10 KB nên không sửa được, và cách này đổi cả file xuất tay.

**Chưa kiểm:** Google Picker thật, Google Drive thật. Lô đã tải bằng 1.0.14 không có cache nên bấm lại sẽ báo trùng tên khác nội dung.

**Một lần đỏ không tái hiện:** `theSameRevision…` từng đỏ ở lần bấm thứ hai trên bản cache đầu. Trên code cuối, cả hai thứ tự OCR đều qua, bộ này được chạy nhiều lượt. Không xác định được nguyên nhân.

## Chọn thư mục Drive (1.0.14)

Chỉ dùng Drive giả và `DriveBackend` giả: không mạng, không Keychain, không trình duyệt, không đổi cấu hình thật.

| Trường hợp | Kết quả |
| --- | --- |
| Tải thẳng vào thư mục chọn | Parent đúng thư mục, không tạo thư mục nào |
| So trùng | Chỉ trong đúng thư mục; file giống ở thư mục ngày cũ hay thư mục khác không tính |
| Tiếp tục tải sau khi đổi thư mục | Mở phiên mới, không nối phiên của thư mục cũ |
| Drive đặt file chỗ khác, kể cả `parents` rỗng | Báo lỗi, không tính đã tải. Vắng `parents` thì chấp nhận |
| Picker: hủy, không chọn, chọn file, không có quyền ghi, khác tài khoản | Giữ đích và tài khoản, không gửi |
| Chọn rồi Hủy, kết quả Picker đến muộn | Không đổi gì |
| Lô, revision, file hoặc tài khoản đổi trước khi xác nhận | Không gửi, không ghi đã tải, không nhớ đích |
| Đổi lô trong lúc đăng nhập | Vẫn là lô lúc bấm nút |
| Đăng xuất giữa chừng | Hủy mọi lượt, token về muộn không được ghi |
| Tải chưa xong | Không ghi đã tải |
| Thử lại sau khi đổi lô đang chọn và đổi cài đặt | Đúng lô và thư mục của lượt lỗi, vẫn phải xác nhận, vẫn đổi được đích |
| Thử lại khi lô đã xóa hoặc đã đổi | Báo rõ, không gửi |

**Chưa kiểm:** Google Picker thật, Google Drive thật, tải dữ liệu thật. Tài liệu Google không nói Picker cấp quyền cho file tạo bên trong thư mục được chọn; đã chạy được trên Drive thật ở thư mục TEST từ bản 1.0.6, nhưng chưa kiểm lại với bản này.

## Cửa sổ chính sau khi chụp (1.0.13)

Nguyên nhân do Codex cô lập: `fixedSize` dọc trên dòng trạng thái của `serialBar`. Khi không đọc được số seri, thông báo dài bị đo ở bề rộng gần 0 nên cao bất thường, kéo chiều cao gốc lên khoảng 1461 pt. `PDFView` không ép kích thước, `intrinsicContentSize` là -1. Đi qua Camera trên bàn chỉ là đường hay gặp; mọi hồ sơ có thông báo đó đều bị.

Đo trên SwiftUI `Window` thật, ảnh giả 1920×1440 và 1440×1920 qua đường desk, `review-tests/SceneProbe.swift`:

| | 1.0.12 | 1.0.13 |
| --- | --- | --- |
| `PDFView` ở cửa sổ 1280×780 | cao 1190 pt, tràn | 579×575 pt, trong khung |
| Sidebar, banner, thanh tên, nút | ngoài khung ở cả ba khổ | trong khung ở 1180×672, 1280×780, 1600×900 |
| Tỷ lệ mặc định | vừa toàn ảnh | vừa toàn ảnh |
| Thông báo ở cột 479 pt | | hai dòng, đủ chữ |

`review-tests/AppDetailLayoutTests.swift` đỏ trên code cũ, xanh trên bản sửa.

**Chưa kiểm phía Claude:** thu phóng bằng tay, trạng thái cửa sổ chính thành key sau khi đóng camera thật, camera thật. `DeskView` chưa đo riêng; đọc code thấy ảnh thu nhỏ nằm trong khung 112×112, xem trực tiếp là layer và không có `fixedSize` dọc.

## Nhập dữ liệu cũ (1.0.12)

Chỉ dùng dữ liệu giả. Với `cds_bn` chỉ đếm tên và đuôi file để thiết kế, không đọc nội dung, không nhập.

| Trường hợp | Kết quả |
| --- | --- |
| Lô tên chuẩn, tên kiểu cũ, ZIP trùng thư mục, PDF tự do ở gốc, thư mục không có PDF | Đúng số liệu, ZIP gộp vào lô cùng tên |
| Nhập lại, đổi tên nguồn rồi nhập lại, nguồn đã xóa | Không nhân bản, thư viện mở đủ |
| Hai lô chung GT, mỗi lô có GCN riêng | Lô nào cũng đủ GCN và GT |
| Hai file khác tên cùng byte; cùng tên khác nội dung | Giữ cả hai, bản đã có không đổi, nhập lại không sinh bản 3 |
| Lỗi ở từng điểm trước khi chốt, thiếu dung lượng, hết chỗ khi đang chép | Lô đang làm không để lại gì, lô đã chốt còn nguyên, nhập lại được |
| Symlink ở `lots/<uuid>`, `files`, `lot.json`, file trong manifest, `.staging`, `lots` | Không dọn, không ghi qua link, kể cả khi bị thay giữa lượt |
| `Imported` là file có sẵn hoặc link hỏng | App vẫn mở, quét vẫn chạy, sửa xong nhập lại được |
| FIFO trong nguồn, nguồn bị thay bằng FIFO sau khi quét | Bỏ qua, không treo |
| Mở GCN, GT, PDF rời từ thư viện | Mỗi tài liệu bắt đầu ở trang 1, một lần bấm tăng đúng một trang |
| Màn hình quét đổi GCN sang GT khi đang ở trang 2 | Về trang 1, lỗi này có từ trước và đã sửa ở `PDFKitView` |

Mỗi chốt an toàn đã được thử gỡ riêng và test đỏ đúng chỗ: 5 quy tắc đồng bộ trang, đọc ZIP từ bản chép, không theo symlink, kiểm trước khi ghi, FIFO, chống trùng theo lô.

**Chưa kiểm:** bấm nút mở `NSOpenPanel` thật, nhập trên ổ ngoài thật, nhập dữ liệu thật. Ở harness, mở cửa sổ thứ hai sau khi bật `NSApplication` và trợ năng làm trình chạy test dừng run loop chính rồi thoát mã 0, chưa rõ ai gọi dừng; app thật không đi qua đường này, và bộ test được chạy riêng từng tiến trình.

## Tải lên Drive

Đã chạy với máy chủ giả trong bộ nhớ: tạo và dùng lại thư mục ngày, chống trùng, xung đột, rớt mạng, mất phản hồi, 429, 503, phiên hết hạn, tắt app giữa chừng, token hết hạn, thiếu quyền, hết dung lượng, MD5 sai. Đều PASS.

Đăng nhập Google thật từ SmartDoc Scanner 1.0.5 build 18 qua Desktop OAuth và Picker đã thành công với quyền `drive.file`. App tải hai PDF giả vào thư mục TEST, kiểm MD5 do Drive trả về và báo 2 mới, 0 lỗi. Tải lại cùng lô cho kết quả 0 mới, 2 đã có. Mở trên Drive kiểm GCN 2 trang, GT 4 trang, nhãn giả đúng thứ tự tới trang cuối. Chưa thử so trùng với file riêng của đồng nghiệp nằm ngoài quyền đã cấp.

## Nghiệm thu giao diện (Codex, bản cài 1.0.2 build 14, dữ liệu giả)

Chi tiết tại `review-tests/gui-results.md`.

| Ca | Kết quả |
| --- | --- |
| Giữ lô cũ sau khi cập nhật | PASS, còn 1 hồ sơ, 6 trang |
| Lô trống | PASS, chặn xuất và Drive |
| Lô cũ phải xuất lại | PASS |
| Drive chưa có Client ID | PASS, báo đúng |
| Đổi lô sau khi xuất | PASS, chặn Drive |
| Nút quét mở Scan Documents thật | PASS, đã Hủy, chưa nhận ảnh từ iPhone |
| Xuất PDF 2 + 4 trang | PASS, đúng thứ tự, A4 |
| Binary khớp bản portable, chữ ký, 10 kiểm tra gói | PASS |

Google Cloud đã xác nhận project `smartdoc-scanner-513820` (SmartDoc Scanner) ở trạng thái `ACTIVE`, `billingEnabled: false`. Đã bật và kiểm tra `drive.googleapis.com` và `picker.googleapis.com`. Google Auth đã lưu cấu hình External/Testing với một test user. Client Desktop `SmartDoc Scanner for Mac` đã được cấu hình trên máy, secret lưu trong Keychain.

## Trạng thái phần cứng và người thật

| ID | Ca | Trạng thái | Lý do |
| --- | --- | --- | --- |
| P0-T01, P0-T02 | Độ phân giải Scan Documents | NOT RUN | Cần quét bằng iPhone |
| P0-T03 | App nhận bản quét thật | NOT RUN | Đã gọi được máy quét, chưa có ai quét trên iPhone |
| P0-T06 | Nơi nhận xác nhận chuẩn file | BLOCKED | Cần người dùng hỏi nơi nhận |
| P2-T02, P2-T03 | Seri trên lô mới và quét trực tiếp | NOT RUN | Chưa có dữ liệu mới |
| P4-T01..09 | Quét thật qua iPhone | NOT RUN | Cần iPhone và thao tác người |
| P4-T16..P4-T20 | Camera trên bàn với iPhone thật | Đã chạy một phần | R25 đã qua trên build 26. Giữ Space với GT không cắt lưu đúng 1 ảnh, chụp tiếp 2 GCN với cắt và xoay, đóng trong lúc chụp vẫn giữ đủ 3 trang. Callback thật 1920×1440. Chưa đo OCR trên GCN giấy hoặc thử rút cáp. |
| P7A-T06 | Đăng nhập Google và chọn thư mục | PASS | App cài 1.0.5 nhận đúng tài khoản thử và đúng ID thư mục TEST qua Picker. |
| P7A-T07 | Tải PDF giả lên Drive thật | PASS cho lô đã thử | 2 file, kiểm MD5 trong uploader, tải lại không tạo bản sao, mở trên Drive đủ 2 + 4 trang. Chưa thử file của người khác ngoài phạm vi đã cấp. |
| P7A-T08 | Tải lô thật | NOT RUN | Người dùng chỉ xác nhận thử bằng PDF giả trong thư mục TEST. |
| P9-T03 | Máy khác | NOT RUN | Chưa có máy, chưa có Developer ID |
| P9-T05..T09 | Buổi làm việc thật | NOT RUN | Cần người dùng |

## Menu iPhone trong app

Đã sửa. Đo bằng app AppKit tối giản: AppKit chỉ mở rộng mục Continuity Camera nếu mục có mặt lúc gán `NSApp.mainMenu`; pop-up và mục chèn muộn đều bị xám.

Trên app thật: bấm Quét hồ sơ mới, macOS hiện hộp thoại quét tài liệu bằng iPhone. Chưa có ai quét trên iPhone nên phần nhận bản quét thật vẫn NOT RUN.

Đường dự phòng đã chạy với file giả: thư mục `Nhận từ iPhone`, GCN và GT vào đúng một hồ sơ, file nguồn bị xóa sau khi lưu.

`~/Library/Logs/SmartDocScanner/continuity.log` ghi trạng thái menu và kiểu dữ liệu nhận được, không có nội dung hồ sơ.

### Bản cài khắc phục thẻ còn cả nền

Đã cập nhật app trên máy từ 1.0.6 (26) sang 1.0.7 (38) sau khi người dùng xác nhận hủy lượt quét đang chờ. Codex xác minh chữ ký, binary trùng gói đã nghiệm thu và 23/23 file dữ liệu khớp bản sao lưu trước cập nhật.

### Nghiệm thu độc lập tính năng làm rõ màu — 1.0.8 build 55

Codex chạy 344 test lõi trong 57 suite, 41 test mô hình app trong 9 suite, dựng app Debug thành công từ snapshot riêng. Hai ca camera và ba ca nhập file khi đổi lô đều lưu đúng nơi. Gói ký qua 14/14 kiểm tra và được bộ xác thực cập nhật chấp nhận khi so với 1.0.7 đang cài. Portable SHA-256: `8d10f56ac6b2ca5a5a779885927dcd66d724e1d1413e3f1cd51f8defa814f5f8`.

Trên PDF ảnh giả, làm rõ tăng tương phản hai nét thử, giảm chênh sáng giữa hai vùng giấy từ 33,66 xuống 2,24/255; phân biệt được họa tiết hồng, dấu đỏ và mực xanh. OCR ẩn còn tìm được sau xuất. Bốn kiểu PDF có chữ/vector/chú thích được giữ nguyên hình hiển thị so với khi tắt làm rõ. Bốn trang ảnh khác nhau (~9,49 MP/trang) cho PDF đủ bốn trang sau 0,76 giây, so với 0,21 giây khi tắt, với lõi biên dịch tối ưu trên máy này. Không kiểm màu trên hồ sơ thật hoặc đánh dấu đã thử camera thật ở phiên bản này. Không cài hoặc khởi động lại bản người dùng đang mở.

### Bìa GCN dọc, số seri ở chân trái và nút lưu tên — 1.0.9

- Kiểm trên trang bìa được báo, hoàn toàn tại máy và chỉ đọc. Bộ đọc cũ tìm được đúng mã qua năm lượt nhưng loại nhầm bìa là trang nội dung. Bộ đọc mới tự đặt đúng, giữ các số 0 đầu. Trang 2 cùng hồ sơ bị chặn.
- Trên 193 GCN của cds_bn: 107 tự đặt đúng, 0 tự đặt sai; 66 gợi ý (61 trùng tên file, 5 lệch); 20 cần nhập tay. Cả 193 trang 2 đều bị chặn. Đã kiểm 384 PDF nguồn không bị ghi thay đổi. Xem `review-tests/ocr-portrait-results.json`. Không sao chép nội dung/định danh vào báo cáo.
- 365 test / 61 suite qua trên snapshot riêng; build Debug thành công. Bìa xuôi, ngược và xoay ngang, giữ số 0, số vào sổ, trang 2, trường hợp mơ hồ và giữ tên đã xác nhận có ca hồi quy.
- View thực dựng ngoài màn hình bằng dữ liệu giả: kiểm 4 trạng thái ở 2 chiều rộng, tâm ô nhập và nút cách 1 pt thay cho 8–16,5 pt; tích tròn của tên tự đặt và đã xác nhận trùng nhau. Đã bấm nút Xác nhận trong môi trường riêng và kiểm tên gợi ý được lưu đúng.

## Cắt theo giấy trên ảnh thật iPhone (14/11/2026)

Chạy `DocumentCrop.analyze` trên ảnh toàn khung của mọi trang ảnh trong các lô quét trên máy (không tính trang PDF), chỉ đọc tại máy, chỉ lấy số liệu; ảnh không ra khỏi máy. Bộ đo chạy 3 tiến trình song song, mỗi trang so trạng thái cắt / giữ và bốn góc với lượt trước; mọi trang đổi trạng thái đều đã xem ảnh. Gốc: 584 trang; sau: 665 trang (người dùng chụp thêm trong ngày), so trên 580 trang chung.

| Nhóm | Số trang | Trước | Sau |
| --- | --- | --- | --- |
| Ảnh thẻ đã cắt sẵn, nhập vào (kín khung) | 111 | 1 cắt theo ô vân tay, 11 gợi ý Cắt lại theo ô vân tay / chân dung / mã QR | 0 cắt sai, 0 gợi ý ô con; 106 báo "Giấy đã gần kín khung" (5 ảnh nhỏ vẫn "cắt" đúng cả khung như trước) |
| Thẻ, GCN trên khăn hoa văn | 70 | 69 cắt | 70 cắt |
| Mép bàn (sàn, quần người ngồi, mép kính chạy qua khung) | 41 | 40 cắt | 41 cắt |
| Nhiều vật trong khung (laptop, xấp giấy khác, chân người, khay) | 49 | 48 cắt | 49 cắt |
| Giấy tờ hiện trên màn hình điện thoại | 19 | 12 cắt, 7 giữ | không đổi |
| Ảnh chụp trên bàn (cả lô) | 469 | 441 cắt | 445 cắt; 0 trang cắt đúng thành sai hay thành giữ, 0 trang dời góc quá 2 % cạnh |

Bốn trang đổi từ giữ sang cắt (thẻ dưới laptop có chữ nổi, trang GCN ở mép bàn có xấp giấy khác bị khung cắt) đều cắt đúng mép khi xem ảnh.

Lần đo đầu cho số khác hẳn: 42 trang thẻ trên khăn hoa văn bị giữ vì "nhiều vật giống giấy" thay vì 6. Nguyên nhân: mô hình đọc chữ chính xác của Vision nạp lỗi (e5rt) trong tiến trình đo khi máy đang tải, rồi lỗi suốt tiến trình; bộ cắt coi lỗi đọc là còn chữ. Trang đầu của mỗi tiến trình mất 38–95 giây là lúc nạp mô hình này, không phải luật cắt (cùng trang chạy lại 0,3–0,7 giây). Ép lỗi trên 659 trang:

| Ép lỗi | Trang đang cắt bị giữ cả khung |
| --- | --- |
| Bộ đọc chữ lỗi cả hai mức (như bản cũ khi mô hình nạp lỗi) | 47 |
| Bộ đọc chính xác lỗi, đọc lại bằng mức nhanh (bản mới) | 9 |
| 10 tiến trình chạy cùng lúc, không ép lỗi | 0 trên 69 trang nhạy, trung bình 0,96 giây / trang |

Luật ảnh cắt sẵn chỉ áp cho ảnh không có khung camera (4:3, 16:9): trên Simulator iOS, ảnh mẫu tờ giấy trắng trên nền nâu trơn bị giữ cả khung vì bộ nhận tài liệu của Simulator trả cả khung với độ tin gần 0 (Mac: 0,99, bản trước luật này cắt được trên cùng Simulator). Cả 134 ảnh luật này bắt trên ảnh thật đều không có tỉ lệ khung camera, nên số ở bảng trên không đổi.

Ảnh dựng bằng mã (`HardSceneCropTests`, 20 test, 40 ca): ảnh thẻ cắt sẵn ngang, dọc, nhỏ không bao giờ bị cắt theo ô con (bản cũ cắt 2/6 theo ô chân dung); điện thoại trên bàn hiện ảnh thẻ hay trang giấy không bao giờ bị cắt theo thân máy (bản cũ cắt cả 4), và nay cắt đúng giấy tờ trên màn hình tối / sáng (3 ca; bản trước vòng 2 giữ cả khung); thẻ, trang giấy trên khăn hoa văn và sát hay chờm mép bàn cắt đúng mép; trang GCN ở mép bàn dưới sổ đỏ, xấp giấy hồng, bàn tay bị khung cắt và thẻ trên bìa sổ đỏ cắt đúng (bản trước giữ cả khung); hai thẻ, thẻ cạnh trang giấy, hai trang ở mép bàn, các vật có chữ nằm trọn trong khung giữ cả khung.

### Vòng 2: mép bàn nhiều vật, giấy tờ trên màn hình điện thoại

Đo lại trên 873 trang (người dùng chụp thêm suốt ngày), gốc là bản vòng 1 chạy trên đúng các trang đó.

| Nhóm | Số trang | Trước | Sau |
| --- | --- | --- | --- |
| Trang GCN nằm trọn ở mép bàn, sổ đỏ / túi giấy / xấp giấy hồng / tay người ở mép trên | 8 | giữ cả 8 (gợi ý đúng) | cắt đúng cả 8 |
| Giấy tờ trên màn hình điện thoại có chữ của app | 8 | giữ cả 8 | cắt đúng 2 (ảnh thẻ trong tin nhắn trên màn tối), 6 vẫn giữ |
| Ảnh chụp trên bàn (cả lô) | 686 | 638 cắt, 15 giữ vì nhiều vật | 648 cắt, 5 giữ vì nhiều vật; 0 trang cắt đúng thành sai hay thành giữ, 0 trang dời góc quá 2 % cạnh |

Mười trang đổi trạng thái đều đã xem ảnh, đều cắt đúng mép. Lượt cuối chạy trên mã đã gỡ log tạm cho kết quả trùng từng trang với lượt có log.

Chưa xử lý:
- Màn hình app căn cước (thông tin thẻ, xuất trình giấy tờ) nền trắng chạm khung, ảnh chụp lại màn hình đã phóng to, ảnh thẻ nằm trong một ảnh khác trên màn hình (6 trang cũ, 2 trang mới): bộ dò hình không thấy ảnh thẻ, hoặc vật nổi là cả màn hình trắng chứ không phải chiếc máy. Vẫn giữ cả khung.
- Thẻ đặt trên trang GCN hồng có chữ in lớn (4 trang mới): bộ dò hình và bộ nhận tài liệu không thấy tấm thẻ; mặt nạ vật nổi thấy nhưng mép của nó không khớp được thành tứ giác. Giữ cả khung, không có gợi ý.
- Trang có chữ của vật khác nằm sát mép trang (trong 2 % khoảng tới tâm), trang chạm hay vượt mép khung: vẫn giữ cả khung, có chủ ý.
- Thẻ trong túi nhựa ôm sát khung, bìa cong vênh lẹm lề 2–3 %, một thẻ trên kính đen loe góc 3–4 %.

### Tự cắt theo gợi ý trên iPhone

Trên 873 trang của vòng 2, 32 trang giữ cả khung có gợi ý Cắt lại. App iPhone nay tự cắt theo gợi ý ở 17 trang ảnh camera, ảnh gốc đi kèm; 15 ảnh đã cắt sẵn (gợi ý sát khung) giữ nguyên.

| Gợi ý trên 17 ảnh camera | Số trang |
| --- | --- |
| Đúng giấy tờ (trang GCN ở mép bàn, chạm mép khung; thẻ trên màn hình điện thoại) | 12 |
| Cảnh hai giấy tờ: cắt theo một tờ, tờ kia còn ở ảnh gốc | 2 |
| Lấy rộng (cả màn hình điện thoại, hai trang GCN gộp): không mất phần giấy tờ nào, cần Cắt lại | 3 |

Test: `PhonePayloadTests` thêm 3 test (gợi ý chỉ dùng trên ảnh khung camera và khi không chắc; gợi ý lố khung kéo về mép, hình kín khung / tí hon / bắt chéo bị bỏ; cảnh thẻ cạnh trang giấy chụp bằng app ra trang đã cắt kèm ảnh gốc đủ khung).

### Mọi đường nhận ảnh tự cắt theo gợi ý (15/11/2026)

Chạy `DocumentCrop.analyze` (bản release) trên 967 ảnh toàn khung của mọi trang ảnh trong 14 lô trên Mac (ảnh gốc của trang đã cắt, chính trang của trang giữ nguyên; không tính PDF), chỉ đọc tại máy, chỉ lấy số liệu; mọi trang không đủ chắc đều đã xem ảnh có vẽ khung gợi ý.

| Nhóm | Số trang | Kết quả |
| --- | --- | --- |
| Đủ chắc, tự cắt (không đổi) | 722 | — |
| Ảnh đã cắt sẵn kín khung, không có gợi ý | 198 | giữ nguyên (không đổi) |
| Ảnh camera không đủ chắc, có gợi ý tin được | 19 | tự cắt theo gợi ý: 12 đúng giấy tờ; 4 lấy cả màn hình điện thoại thay vì tấm thẻ; 2 có một góc kéo chéo ra mép khung (trang GCN ở mép bàn, góc trên bị vật khác che); 1 bản đồ cạnh GCN chỉ lấy GCN. Không trang nào mất phần giấy tờ đang thấy, ngoài tờ bản đồ (còn ở ảnh gốc) |
| Có gợi ý mà không tự cắt | 19 | 17 ảnh đã cắt sẵn không có khung camera và 1 ảnh 16:9 kín khung (gợi ý sát mép thẻ / trang), 1 thẻ trên phong bì xanh (gợi ý méo, bị loại) |
| Ảnh camera không có gợi ý (bấm Cắt ra cả khung) | 7 | 4 thẻ đặt trên trang GCN hồng, 3 thẻ trên màn hình điện thoại: vẫn phải cắt tay |
| Ảnh đã cắt sẵn không có gợi ý, lý do khác | 2 | giữ nguyên |

Trước bản này chỉ đường chụp lô của iPhone tự cắt theo gợi ý; trong 19 trang trên, 1 trang chụp ở mặt thẻ của Đơn (lô 12.11.26) trước đây giữ cả khung. Nay mặt thẻ của Đơn (iPhone chọn từ Ảnh, Mac nhận từ điện thoại), ảnh iPhone gửi sang Mac, Camera trên bàn và ảnh nhập trên Mac đi cùng luật.

Luật hai giấy tờ (`CropAnalysis.rivals`): bản đầu đếm mọi vật ngang cỡ mép rõ thì bỏ oan 2 trang đang cắt đúng (thẻ trên màn hình điện thoại: mặt sau thẻ bị mép khung cắt dở; thanh tiêu đề trắng của app Ảnh dẹt 3:1) và không bắt được cảnh bản đồ cạnh GCN (đi đường chữ ngoài tờ giấy). Bản cuối chỉ đếm vật nằm trọn trong khung, khổ giấy tờ (cạnh dài không quá 2 lần cạnh ngắn): 0 trang thật đổi so với không có luật, còn hai thẻ ngang cỡ, thẻ cạnh trang giấy (ảnh dựng) vẫn giữ cả khung.

Test: `PhonePayloadTests` (mọi đường nhận ảnh cắt theo gợi ý như ấn Cắt, kể cả khi xoay trước khi cắt; hai giấy tờ trọn khung không bao giờ bị cắt còn một). Các test của đường ảnh đơn trước đây chờ "giữ cả khung" khi không chắc (giấy chạm hay ra ngoài mép khung, chữ sát mép tờ giấy, vật có chữ trọn trong khung, thẻ trùng màu bàn, thẻ cạnh điện thoại) nay kiểm trang ra đúng cỡ giấy tờ theo gợi ý và ảnh gốc đủ khung đi kèm.

### Ca khó nhất: thẻ trên trang GCN hồng, thẻ trên màn hình, góc kéo chéo, hai giấy tờ (15/11/2026)

Cùng 47 trang chưa đủ chắc của bộ ảnh trên (đọc tại máy, chỉ số liệu), so với bản tự cắt theo gợi ý ở mục trên; mọi trang đổi đều đã xem ảnh có vẽ khung:

| Ca | Trước | Sau |
| --- | --- | --- |
| Thẻ căn cước đặt trên trang GCN hồng chữ đỏ lớn | 4 trang giữ cả khung, không gợi ý | 4 cắt đúng tấm thẻ (kể cả thẻ xiên) |
| Thẻ trên màn hình điện thoại (ảnh căn cước trong app, trong tin nhắn) — 6 trang | 4 tự cắt cả màn hình, 1 tự cắt đúng tấm thẻ, 1 giữ cả khung | 5 cắt đúng tấm thẻ (mặt trước, mặt sau); 1 (mặt sau thẻ có thanh "1 trên 1") vẫn lấy cả màn hình |
| Trang GCN ở mép bàn bị sổ đè một góc (gợi ý kéo chéo ra mép khung) | 2 tự cắt lấy thừa một góc | 1 cắt đúng mép trang; 1 vẫn thừa một góc (cạnh phải không có đoạn thẳng tựa) |
| Bản đồ cạnh trang GCN chụp chung | tự cắt còn GCN, mất bản đồ | gợi ý bao cả hai, cắt theo cả hai |
| Thẻ nằm trong một tấm ảnh hiện trên Zalo | 2 giữ cả khung | vẫn như cũ: Vision không thấy hình chữ nhật nào của tấm thẻ, phải cắt tay |

0 trang khác đổi. Cuốn sổ GCN mở chạm mép khung (gợi ý cũ đúng) thử một bản luật góc kéo chéo đã bị đổi sang khung hụt mất góc in số seri — bản cuối đòi đoạn thẳng EDLines tựa cạnh mới nên giữ gợi ý cũ. Thẻ đặt trên phong bì xanh (mép mờ) lúc chạy cùng tải nặng có lần được cứu, có lần không: phép đọc chữ của Vision lỗi khi máy tải nặng thì bỏ qua, giữ cách cũ.

Thời gian thêm chỉ ở trang chưa đủ chắc: một lượt mặt nạ vật nổi, một lượt dò hình chữ nhật trong vật nổi, đọc chữ trên tối đa 4 ảnh thẻ đã nắn (0,5–3 giây trên Mac lúc máy bận).

Test: `CardRescueTests` (chữ căn cước có / không; khổ thẻ; tờ giấy bên trong gợi ý kéo chéo; thẻ nghiêng trên trang GCN hồng dựng bằng mã được cắt đúng, ảnh chụp bằng app ra trang thẻ kèm ảnh gốc). `ContainerTests` (khay đựng thẻ) dùng để chặn luật nhóm lấy cả cái khay.

## Tên người trên GT lấy từ mã QR căn cước (14/11/2026)

Lô 14.11.26, 79 hồ sơ, so tên đã lưu (đọc chữ in) với cách đọc mới (mã QR trước, ở cả hai mặt thẻ):

| | Bộ GT |
| --- | --- |
| Đổi sang tên trong mã QR, cùng người, đủ dấu đúng ("Nguyên"→"Nguyễn", "Pham"→"Phạm", "Vù"→"Vũ", "Hoang Thi Thao"→"Hoàng Thị Thảo") | 38 |
| Dòng mã đọc lẫn chữ thành tên khác ("Nguyen Thi Deuk"), nay đúng "Nguyễn Thị Đều" | 4 |
| Mất tên, thêm người, đổi sang người khác | 0 |

Thẻ mẫu 2024 in mã ở mặt sau: chỉ đọc mã ở trang đầu thì 6 bộ GT của "Phạm Văn Ka" vẫn ra "Pham Văn Ka", vì mặt trước có dấu (chữ "Văn") nên bộ đọc đã dừng. Test: `HolderNameReadingTests` thêm 3 test (tên trong mã thắng chữ in sai dấu; thắng dòng mã đọc lẫn chữ của mặt kia; mã ở mặt sau thắng tên có dấu của mặt trước).

## Chụp liên tục trên iPhone, camera mở lại ngay (15/11/2026)

Bộ đo bản release trên Mac M3 Pro, ảnh gốc 12 MP thật trong kho (`ScanImport.phonePayload` như app iPhone):

| Bước | Thời gian / trang |
|---|---|
| Dựng đứng + nén JPEG 0,95 (trước ở lúc bấm Dùng ảnh, nay ở nền) | 0,11 giây |
| Cắt + nắn | 0,65 giây (chậm nhất 1,03) |
| Xoay theo chiều chữ | 0,15 giây |
| Lưu vào kho | 0,01 giây |

Máy đang tải nặng (phiên khác nén file, load 25) thì cắt 3–4 giây, có ảnh 6,7 giây. Lần đầu Vision chạy sau khi dựng lại mô hình: 36,8 giây cho trang đầu, lần sau 0,16 giây.

Simulator iPhone 17 (iOS 27.2, bản Debug, camera giả tự bấm `SMARTDOC_FAKE_AUTOSHOOT=1.5`, 5 ảnh 12 MP thật): 5 trang vào một hồ sơ đúng thứ tự (4 GCN, thẻ tự xếp vào GT). Từ lúc bấm chụp tới khi camera mở lại hẳn chừng 1 giây (trượt xuống, trượt lên), không còn chờ trang cắt xong (3–5 giây mỗi trang trên simulator lúc đó). Trang đầu lưu sau 20 giây vì Vision nguội trên máy đang tải nặng; trong lúc ấy hàng chờ đầy 3 ảnh, nút chụp quay vòng tới khi trang đầu lưu xong rồi camera tự mở lại. Chưa đo trên iPhone thật.

Thử đưa thẳng điểm ảnh camera vào bộ cắt (bỏ nén JPEG rồi giải mã lại), 30 ảnh thật: cùng kết quả cắt / giữ cả 30, 28 ảnh khổ trang lệch dưới 1 %, 2 ảnh lệch 3–4 %: một ảnh đủ viền trang hơn, một ảnh còn nền bàn ở mép phải và mép dưới. Cùng ảnh đó, chỉ đổi cách giải mã JPEG (thumbnail hay giải mã đầy đủ) cũng lật giữa hai kết quả, nên không đổi đầu vào bộ cắt.

## Giảm dung lượng kho (15/11/2026)

Đo trên kho Mac thật (`Batches/`, 6,05 GB, 15 lô), chỉ đọc tại máy:

| Thành phần | Dung lượng | Tỷ lệ |
| --- | --- | --- |
| Ảnh toàn khung (`originalFile`, ~3,5 MB/trang) | 2,27 GB | 37,5 % |
| PDF đã gửi Drive (`drive-cache`) | 2,10 GB | 34,8 % |
| Trang đã cắt (JPEG 0,88, ~1,5 MB/trang) | 1,35 GB | 22,3 % |
| Trang PDF từ Scan Documents | 0,33 GB | 5,4 % |

Thử bộ nén trên 40 cặp trang của lô 14.11.26 (không đưa vào app): JPEG XL chuyển mã −19 % (trang đã cắt), −21 % (ảnh toàn khung), dựng lại trùng md5; MozJPEG tối ưu không mất −9…−10 %; zstd / brotli / xz / LZFSE / bzip2 0…−1,6 %. Ở cùng điểm SSIMULACRA2 với JPEG ImageIO 0,88 (≈ 90, 16 trang thu nhỏ 2×): HEIC 101–110 %, AVIF (ImageIO) 100 %, JPEG 2000 98–105 %, JPEG XL mất mát 78 %.

Test: `DriveUploadReleaseTests` 11 test (gửi đủ thì xóa PDF và giữ MD5; gửi lại sau khi xóa vẫn "đã có", file khác trên Drive vẫn là trùng tên; lô đổi thì quên MD5 cũ; mở app dọn lô đã gửi và revision cũ, giữ lô gửi dở, lượt dựng đang chạy và lô đơn). `FormSyncOriginalsTests` 12 test (iPhone bỏ ảnh toàn khung khi Mac đã có, sổ ghi hai bên không đổi; lô của Mac về không kèm ảnh toàn khung; sửa hai chiều sau đó vẫn đi, Mac giữ ảnh toàn khung; Mac về ảnh gốc thì iPhone tải lại file; Mac đã xóa hồ sơ thì không kẹt; ảnh đang mở trong khung Cắt lại được giữ; lô đơn không bỏ; chuyển hồ sơ sang lô khác). Chưa thử trên iPhone và Drive thật.

## Lô quét hôm nay trên iPhone giống Mac (16/11/2026)

Dữ liệu thật trước khi sửa: lô 16.11.26 trên Mac 42 hồ sơ, trên iPhone duow 41 (rev Mac 66, iPhone 86). Thiếu đúng hồ sơ AH 034832 (tạo 10:20); sổ ghi nhớ đồng bộ của iPhone (`FormSync/base-<mã Mac>.json`) giữ nó trong `hidden` của lô, nên iPhone không tải lại. Không có ở lô khác trên iPhone, không có trong thùng rác đồng bộ của iPhone.

Test: `FormSyncTests` 43 test qua (`swift test --no-parallel --disable-xctest --filter FormSyncTests`), trong đó `FormSyncScanKeepTests`: xóa cả lô hôm nay trên iPhone thì Mac giữ, lần sau iPhone có lại đúng như Mac và nhận tiếp trang Mac thêm; xóa hồ sơ giữa lô và sửa hồ sơ khác cùng lúc thì Mac nhận bản sửa, không mất gì, iPhone có lại hồ sơ đúng chỗ; ghi nhớ `hidden` / `dropped` của bản cũ ở lô hôm nay được quên và tải về lại, Mac không đổi; lô ngày cũ còn trên iPhone mà iPhone xóa bớt thì Mac giữ, không tải lại, lần sau bỏ khỏi iPhone; xóa lô hôm nay rồi chụp tiếp thì lô mới gộp vào lô Mac và hồ sơ cũ về lại. Chưa thử trên iPhone thật sau khi cài bản mới.

## Đồng bộ gửi tiếp phần dở (17/11/2026)

Dữ liệu thật trước khi sửa (15:30): lô quét 17.11.26 trên Đạt 99 95 hồ sơ, trên Mac và duow 81; 62 hồ sơ của Đạt 99 (14:20–15:17, 460 file, ~1 GB) chưa lên Mac. Mac đang nhận dở 181/460 file trong `.sync-incoming` (thư mục tạo lại lúc 15:27, ngay sau lượt ghi của duow) thì kết nối đứt. Cả ba máy cùng bản 27.2.18.

Test: `FormSyncResumeTests` 4 test (`swift test --no-parallel --filter FormSyncResumeTests`): đứt sau 5/12 file thì lượt sau gửi đúng 7; Mac bản cũ (404) thì gửi đủ; hai iPhone cùng lô, máy đầu ghi xong không xóa 2 file máy hai gửi dở, file bỏ dở từ hôm trước bị dọn, máy hai chỉ gửi 2 file còn thiếu; Mac không kể file tạm đang ghi. Đặt lại code cũ thì test đứt mạng và test hai iPhone hỏng đúng chỗ. Cả bộ lõi `swift test --no-parallel`: 1784 test qua (800 giây). Chưa thử trên iPhone thật.

## Android: đơn tự gửi lên máy chủ trung tâm khi lưu (18/11/2026)

Test đơn vị: `./gradlew testDebugUnitTest` 154 test qua (thêm `FormOutboxTest` 5 test: trạng thái chưa đủ / chưa ký / chờ gửi / đã gửi / lỗi; sửa đơn đã gửi thì chờ gửi lại; đơn có trước khi có tự gửi không tự gửi; mất mạng giữ chờ gửi, 401 dừng, lỗi 4xx ghi vào đơn; Gửi lại tất cả; gửi qua máy chủ giả chỉ tải tệp thiếu rồi lưu đơn theo `ma_khach`). `assembleDebug` dựng được.

Máy ảo Pixel_8_API_36 + máy chủ trung tâm chạy trên máy (PostgreSQL riêng, địa bàn giả mã xã 07432, hai thôn; HTTP qua `adb reverse`, cấu hình mạng cho HTTP chỉ dựng tại chỗ, không commit), không có app máy tính nào mở đơn:
- Ghép bằng liên kết `?ghep=` → đơn cũ trên máy (lô 14.11.26) hiện *Chưa gửi*, không tự gửi; *Gửi lại tất cả* gửi chúng, máy chủ trả 422 (thôn không có trong địa bàn giả) → *Đã gửi 0 đơn · 2 đơn lỗi*, từng đơn dòng cam *Lỗi gửi: Thôn "…" không có…*.
- Đơn mới để trống → chọn thôn, gõ họ tên, tờ 5 thửa 317 → mã `CHUACOGIAY_07432_5_317`, *Chưa ký · chưa gửi* → ký toàn màn hình, Lưu → *Chờ gửi* → ~3 giây sau *Đã gửi máy chủ*: `don_dkdd` có một đơn (nguồn `dien_thoai`, PDF đơn + chữ ký).
- Gõ số điện thoại → tự gửi lại: cùng đơn, `phien_ban` 2.
- Tắt máy chủ, gõ email → *Chờ gửi · mất mạng, tự thử lại* (qua `adb reverse` lượt gọi treo tới ~25 giây trước khi báo lỗi) → bật lại máy chủ → trong 10 giây tự gửi, `phien_ban` 3, vẫn một đơn.
- Chụp hai mặt căn cước bằng camera máy ảo → gửi lại kèm `<Mã> - GT.pdf` (`tep_cccd` có), vẫn một đơn.

Chưa thử: điện thoại thật, máy chủ Oracle thật, tắt hẳn app khi đang chờ gửi rồi mở lại (mã đi cùng đường lúc mở app sau cập nhật đã thử ở trên).

## Đơn trên điện thoại: địa chỉ thửa đổi thì Thôn đổi theo (22/11/2026)

Test đơn vị Android: `./gradlew testDebugUnitTest assembleDebug` 160 test qua (`LandFormTest` thêm 4: thôn khớp đúng địa chỉ; mẫu một thửa; dòng thửa đầu của mẫu nhiều thửa; thôn tự chọn không bị kéo lại). SmartDocCore thêm `theHamletFollowsTheParcelAddress` trong `LandFormStoreTests` — **chưa chạy, chưa dựng**: sửa trên máy Windows, không có Swift.

Máy ảo Pixel_8_API_36 (bản debug kèm cấu hình Cẩm Lý, không đăng nhập máy chủ):
- Đất ở: chọn Thôn Tam Kiệu → đổi *Địa chỉ* của chủ sang Vũ Xá: Thôn vẫn Tam Kiệu → đổi *Địa chỉ thửa đất* sang Trung Tâm: Thôn thành Trung Tâm. Chọn Thôn An Đức: địa chỉ thửa dời sang An Đức.
- Địa chỉ thửa Trung Tâm rồi đổi sang NN nhiều thửa: *Địa chỉ chung* là Trung Tâm, gõ dòng đầu Thôn giữ Trung Tâm; *Địa chỉ chung* sang Liên Phong: Thôn thành Liên Phong; chọn Thôn Vũ Xá: *Địa chỉ chung* dời sang Vũ Xá.
- Đơn mới mẫu nhiều thửa, Thôn Vũ Xá, địa chỉ chủ Đan Hội, sang camera rồi quay lại: *Địa chỉ chung* vẫn Vũ Xá; đổi sang Trung Tâm rồi gõ nhanh `7 10 300`: Thôn thành Trung Tâm, lô đơn ghi "Tờ 7 · Thửa 10 · Trung Tâm".

Chưa thử: điện thoại thật, gửi lên máy chủ, app iPhone.
