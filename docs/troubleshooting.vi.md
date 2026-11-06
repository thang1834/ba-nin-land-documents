# Xử lý sự cố

## Menu không có iPhone, hoặc mục quét bị xám

1. Kiểm tra cùng Apple Account, bật Wi-Fi và Bluetooth, iPhone ở gần Mac. Giữ phím Option khi bấm nút để xem đủ menu.
2. Trong app, nhấn **Không thấy iPhone trong menu?**. Finder mở thư mục `Nhận từ iPhone`.
3. Trong thư mục đó, bấm chuột phải vào vùng trống → **Insert from iPhone** → **Scan Documents**.
4. Nhấn Lưu trên iPhone. File về thư mục này sẽ tự vào app, đúng như quét bằng nút.

Nhật ký chẩn đoán nằm ở `~/Library/Logs/SmartDocScanner/continuity.log`. File chỉ có kiểu dữ liệu và số lượng, không có nội dung hồ sơ.

## Camera trên bàn không có hình

- **Chưa thấy iPhone:** khóa iPhone, đặt cố định gần Mac, tốt nhất cắm cáp USB. Cùng Apple Account, bật Wi-Fi và Bluetooth.
- **Chưa có quyền camera:** bật SmartDoc Scanner trong System Settings → Privacy & Security → Camera.
- **Mất hình giữa chừng:** các trang đã báo lưu vẫn an toàn. Mở khóa iPhone có thể làm camera tạm dừng; khóa lại hoặc kiểm tra cáp, app nối lại đúng thiết bị đó. App không tự đổi sang camera khác.
- **Ảnh chưa lưu được:** nút Chụp khóa lại để giữ đúng thứ tự trang. Nhấn **Thử lại**. Đóng cửa sổ thì ảnh chuyển sang thông báo đỏ ở cửa sổ chính.
- **Trang còn cả nền bàn:** đọc dòng thông báo để biết lý do, rồi nhấn **Cắt lại**, kéo bốn góc vào mép giấy. Không cần chụp lại.
- **Ảnh mờ hoặc báo ảnh thấp:** chiếu sáng đều, đưa giấy kín khung hơn, hoặc dùng Scan Documents cho GCN.

## Quét căn cước mà app xếp vào GCN

Bấm **Quét GCN** rồi quét căn cước thì trang vào mục GCN. Chọn hồ sơ, nhấn **Chuyển** để chuyển sang GT hoặc đổi chỗ hai loại. Lần sau chọn **Quét GT trước**.

## Hồ sơ không có tên

- Mặt ngoài GCN phải là trang đầu tiên của lượt quét. Nếu quét ngược thứ tự, nhấn **Quét lại trang** ở trang 1 hoặc nhập số seri.
- App không lấy số từ trang nội dung, vì trang đó có các mã khác.

## Hai mặt GCN khác cỡ, hoặc lô báo cần xuất lại

Từ 1.0.10 app canh trang GCN theo hình giấy. Lô đã xuất trước đó có biểu tượng mũi tên tròn, hãy **Xuất lô** lại. Nếu đã tải lên Drive, app báo trùng tên khác nội dung và không ghi đè; hãy xóa bản cũ trên Drive rồi tải lại.

Muốn giữ khổ trang như cũ: mở trang, nhấn mũi tên ở **Chuyển**, chọn **Giữ khổ trang gốc**.

## Không thấy nút Xuất lô, Tải lên Drive

Từ 1.0.11 các nút chính nằm cố định ở cuối thanh bên trái, gồm **Lô mới**, **Mở lô**, **Xuất lô**, **Tải lên Drive** và **Cập nhật**. Nếu thanh bên đang ẩn, nhấn nút thanh bên cạnh ba nút đóng, thu nhỏ, phóng to của cửa sổ.

## Nhập dữ liệu cũ

- **Báo không đủ dung lượng:** phần đã nhập vẫn giữ nguyên. Giải phóng dung lượng rồi nhập lại, app tiếp tục phần còn thiếu, không tạo bản trùng.
- **Có file bị bỏ qua:** app chỉ nhận PDF mở được và ZIP đọc được. PDF có mật khẩu, PDF hỏng, file loại khác và thư mục không có PDF đều bị bỏ qua và được đếm trong thông báo.
- **Thấy tên kiểu `(bản 2)`:** file cùng tên nhưng khác nội dung với bản đã có. App giữ cả hai, bản này nằm ở nhóm **PDF rời**.
- **Thanh bên báo Chưa dùng được dữ liệu đã nhập:** thư mục thư viện có vấn đề, lô đang quét không bị ảnh hưởng. Hết lỗi thì nhấn **Nhập dữ liệu cũ** lại để thử.

## Quét lên nhầm hồ sơ

Chọn hồ sơ, dùng **Xóa trang** hoặc **Quét lại trang**.

## Bản quét chưa lưu được

App hiện thông báo đỏ phía trên và vẫn giữ bản quét. Nhấn **Thử lại**. Nếu ổ đầy, giải phóng dung lượng trước.

## Không xuất được lô

Hộp thoại nêu rõ lý do. Mở từng hồ sơ có dấu cam hoặc đỏ để xử lý. Nếu đã có lô cùng tên ở thư mục xuất, app hỏi trước khi thay; bản cũ vào Thùng rác.

## macOS chặn app trên máy khác

App hiện ký bằng chứng chỉ Apple Development. Trên máy khác, vào **System Settings → Privacy & Security → Open Anyway**. Muốn mở thẳng, cần Developer ID và notarize. Không cần tắt Gatekeeper.

## Không cập nhật được

- Báo không có quyền ghi: chuyển app vào Applications rồi thử lại.
- Báo gói không hợp lệ: gói bị hỏng hoặc không phải bản do bạn phát hành. App cũ vẫn giữ nguyên.
- Dữ liệu nằm ngoài app nên không bị ảnh hưởng.

## Không tải được lên Drive

- **Chưa có Google Client ID:** nhập trong Cài đặt, xem phần Kết nối Google Drive bên dưới.
- **Không có quyền ghi hoặc không thấy thư mục:** app hiện lý do, nhấn **Chọn thư mục** và chọn thư mục tài khoản này ghi được, app tự tải tiếp. Muốn dùng tài khoản khác thì đăng xuất trong Cài đặt.
- **Báo khác tài khoản khi chọn thư mục:** trang Google đang dùng tài khoản khác với tài khoản hiện trong app. Chưa có gì bị đổi, hãy chọn lại đúng tài khoản.
- **Tải lại báo trùng tên khác nội dung:** lô đã tải bằng bản 1.0.14 trở về trước, hoặc lô đã sửa, tạo PDF mới khác file trên Drive. App không ghi đè; hãy xem file nào đúng.
- **Cần đăng nhập lại:** quyền đã hết hạn. Nếu lặp lại mỗi 7 ngày, ứng dụng OAuth còn ở trạng thái Testing.
- **Mất mạng:** nhấn Thử lại, app đi tiếp từ chỗ dừng và không tạo file trùng.

## Kết nối Google Drive

Làm một lần trong Google Cloud Console:

1. Tạo project, bật **Google Drive API** và **Google Picker API**.
2. Tạo OAuth consent screen loại External, thêm tài khoản của bạn làm test user. Muốn đăng nhập không hết hạn sau 7 ngày thì Publish.
3. Tạo OAuth client loại **Desktop app**.
4. Dán Client ID vào Cài đặt của app. Client secret chỉ cần nhập nếu app báo Google yêu cầu.

Mức quyền trong Cài đặt:

| Mức | App thấy gì | Đánh đổi |
| --- | --- | --- |
| Tối thiểu (mặc định) | Thư mục bạn chọn trong Google Picker và file app tạo | Có thể không thấy file đồng nghiệp tải lên, nên có thể không phát hiện được trùng với họ |
| Toàn bộ Drive | Mọi file của tài khoản | So trùng được với đồng nghiệp, nhưng cấp quyền rộng hơn nhiều |

## Ở đâu lưu gì

| Dữ liệu | Vị trí |
| --- | --- |
| Lô đang làm | `~/Library/Application Support/SmartDocScanner/Batches` |
| Dữ liệu cũ đã nhập | `~/Library/Application Support/SmartDocScanner/Imported` |
| Lô đã xuất | `~/Documents/SmartDoc` |
| PDF đã tải lên Drive, giữ để tải lại không trùng | Trong thư mục của lô, xóa cùng lô |
| Thư mục Drive đang nhớ, tài khoản | Cài đặt của app |
| Thư mục nhận từ Finder | `~/Documents/SmartDoc/Nhận từ iPhone` |
| Nhật ký chẩn đoán | `~/Library/Logs/SmartDocScanner` |
| Phiên tải lên dở | `~/Library/Application Support/SmartDocScanner/Drive` |
| Quyền đăng nhập Google | Keychain |

Thư mục lô đang làm và dữ liệu đã nhập không vào Time Machine. Hãy giữ bản gốc của dữ liệu cũ.
