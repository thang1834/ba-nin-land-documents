# Tính năng chính

Bá Nin Quét là bộ app quét hồ sơ đất đai: Giấy chứng nhận (GCN) và giấy tờ tùy thân (GT); mọi xử lý tài liệu chạy trên máy. Các mục từ *Quét* trở xuống tả app Mac (iPhone làm camera) và app iPhone — hai bản phát hành cùng nhau, đánh số kiểu Apple (`27.2`, `27.2.1`…, tính lúc dựng — [README](../README.md)). Bản Android và bản Windows mang số riêng (Android: `versionName` trong `App/Android/app/build.gradle.kts`; Windows: 1.0.26-preview.2) và khác tính năng — bảng ngay dưới. Cách dùng từng tính năng nằm ở [Bắt đầu nhanh](quick-start.vi.md).

## Tính năng theo nền tảng

Kiểm trên mã nguồn ngày 17/11/2026 (`App/Android`, `App/iOS`, `App/macOS`, `App/Windows`, `Packages/SmartDocCore`). ✓ có · — không có. Thêm / bỏ tính năng ở nền nào thì sửa dòng tương ứng.

| Tính năng | Android | iPhone | Mac | Windows |
| --- | --- | --- | --- | --- |
| **Chụp, nhập** | | | | |
| Chụp GCN / GT vào lô theo ngày | ✓ camera trong app | ✓ camera trong app | ✓ iPhone làm camera (Continuity Camera) | ✓ camera USB |
| Nhập ảnh có sẵn | ✓ | ✓ | ✓ | ✓ |
| Nhập PDF có sẵn vào hồ sơ | — | ✓ | ✓ | ✓ |
| Điện thoại khác chụp qua trang web mở từ mã QR | — | — | ✓ | — |
| **Xử lý ảnh** | | | | |
| Tự cắt, nắn theo mép giấy / thẻ | ✓ | ✓ | ✓ | — |
| Cắt lại bốn góc bằng tay | — (chỉ đổi bản cắt ↔ ảnh gốc) | ✓ | ✓ | — |
| Tự xếp trang vào GCN / GT | — (chọn trên camera) | ✓ | ✓ | — (chọn lúc thêm) |
| Làm rõ màu | — | ✓ | ✓ | — |
| Đọc số seri, đặt tên `<seri>-GCN.pdf` | ✓ ML Kit | ✓ Vision | ✓ Vision | ✓ Tesseract |
| Đọc mã QR căn cước (họ tên, số) | ✓ | ✓ | ✓ | — |
| Đọc thôn trên GCN để xếp lô theo thôn | — (chọn thôn) | ✓ | — | — |
| **Sửa hồ sơ** | | | | |
| Xoay, xóa trang | ✓ | ✓ | ✓ | ✓ |
| Đổi thứ tự trang, chuyển trang GCN ↔ GT | ✓ | ✓ | ✓ | — |
| Dùng lại GT của hồ sơ khác | ✓ chỉ qua máy chủ trung tâm | ✓ (có tự động) | ✓ | — |
| Tìm hồ sơ theo số seri | ✓ | ✓ | ✓ | ✓ |
| **Xuất, in, tải lên** | | | | |
| Xuất PDF / ZIP đúng chuẩn tên | ✓ | ✓ | ✓ | ✓ |
| In giấy tờ GCN / GT | — | ✓ | ✓ | — |
| Tải lô lên Google Drive (bấm tay) | ✓ | ✓ | ✓ | — |
| Tự tải lên Drive | — | ✓ | ✓ | — |
| **Đơn đăng ký đất đai** | | | | |
| Làm đơn (ba mẫu, bảng thửa), xem và in đơn | ✓ | ✓ | ✓ | — |
| Ký trên màn hình | ✓ | ✓ | ✓ ký trên iPhone | — |
| Đọc phiếu kê thửa bằng AI | — | ✓ | ✓ | — |
| Nhập đơn từ PDF đã có | — | ✓ | ✓ | — |
| **Bản đồ thửa** | | | | |
| Xem tờ, chạm thửa, tìm tờ / thửa / chủ | ✓ tờ lấy từ máy chủ trung tâm hay kho Drive (không đọc .dgn) | ✓ đọc .dgn lấy từ Mac | ✓ đọc .dgn | — |
| Ảnh nền dưới thửa | ✓ Google, Esri, OpenStreetMap | ✓ Apple, Google | ✓ Apple, Google | — |
| Chỉ vị trí GPS của máy trên bản đồ | — | — | — | — |
| **Kết nối** | | | | |
| Máy chủ trung tâm Bá Nin: đăng nhập Google / mã ghép, gửi hồ sơ tiếp nhận, CCCD + chữ ký cho trang Nhập đơn, chế độ tripod, bản đồ từ máy chủ | ✓ | — | — | — |
| Ghép Mac ↔ iPhone (`_smartdoc-sync`): đồng bộ lô quét, lô đơn | — | ✓ | ✓ | — |
| **Cập nhật** | | | | |
| Tự cập nhật (báo bản mới, người dùng bấm mới cài) | ✓ từ máy chủ trung tâm | ✓ nhờ Mac đã ghép | ✓ từ thư mục `release/` | — |

Chi tiết bản Android: [App/Android/README.md](../App/Android/README.md); bản Windows: [App/Windows/README.md](../App/Windows/README.md), [windows.vi.txt](windows.vi.txt).

## Quét

- **Quét qua iPhone (Continuity Camera):** bấm nút chụp tròn giữa thanh dưới (hay Enter), chụp trên iPhone, ảnh về Mac. Trang GCN kế, GT, mặt sau thẻ thì camera tự mở lại; thẻ bước ở đáy danh sách nói đang chụp gì. Chụp GT trước, Hồ sơ mới từ file ở chuột phải nút chụp hay nút **…**. Không cần cài gì lên iPhone.
- **Thêm từ file:** PDF, JPG, PNG, HEIC, TIFF vào GCN/GT, hoặc tạo hồ sơ mới từ file.
- **Chụp trên app iPhone:** camera chụp ảnh của Apple; bấm Dùng ảnh là camera mở lại ngay cho trang kế, không chờ trang vừa chụp. Ảnh đã chụp vào hàng chờ, app cắt, xoay, tự xếp GCN / GT và lưu ở nền, lần lượt đúng thứ tự chụp (tối đa 3 ảnh chờ; đầy thì nút chụp quay vòng tới khi có chỗ). Trang chưa lưu được thì camera thôi mở lại, các ảnh sau chờ tới khi bấm **Thử lưu lại** hay **Bỏ ảnh**; ảnh không đọc được thì màn chụp báo để chụp lại trang đó. **Xong** đợi các ảnh đang chờ lưu xong rồi mới đóng. Bấm nút chụp giữa thanh dưới là màn chụp trượt lên và camera hiện ngay trên đó (một lượt trượt, không trượt lên hai lần). Nút chụp vào lô đang xem: đứng ở màn một lô, hay ở một hồ sơ của lô đó, thì hồ sơ mới vào lô ấy; đứng ở danh sách lô (hay khu khác) thì vào lô hôm nay; chụp vào lô không phải lô hôm nay thì màn chụp ghi tên lô dưới chữ **Hồ sơ mới**. Bấm Hủy là về màn chụp (ảnh vừa lưu ở giữa): **Hồ sơ kế** sang hồ sơ sau và mở camera luôn, không phải bấm thêm nút chụp. Xong thì vuốt màn xuống như đóng ảnh trong app Ảnh (màn đi theo ngón tay, nền mờ dần thấy app phía sau; thả quá 1/5 màn hay hất nhanh là màn trượt hẳn ra khỏi đáy rồi đóng, không còn gì nằm lại trên thanh dưới; không thì bật về), hoặc bấm **Xong** ở góc phải (chưa lưu trang nào thì là **Đóng**).
- **Nhập ảnh, tệp trên app iPhone** (nút chụp giữ lâu › Nhập ảnh / Nhập tệp, hay màn lô › … › Thêm từ Ảnh / Thêm từ Tệp): mọi ảnh chọn một lượt thành một hồ sơ mới, từng trang tự xếp như ảnh chụp: thẻ căn cước vào GT (làm rõ kiểu thẻ), tờ giấy vào GCN, trang không đoán được theo trang trước. Ảnh thẻ cắt sẵn (gửi qua Zalo) mất ảnh chân dung, không có dòng mã thì app nhận qua nhãn tiếng Anh in trên thẻ hay mã QR căn cước. Nhập ở nút chụp giữ lâu cũng vào lô đang xem như nút chụp.

## Xử lý tự động

- **Đặt tên theo số seri:** đọc seri trên trang 1 GCN, đặt tên `<seri>-GCN.pdf` và `<seri>-GT.pdf`. Seri chưa chắc thì yêu cầu đối chiếu và xác nhận. Bộ đọc chữ của macOS lỗi thì app tự đọc lại bằng một tiến trình mới; nút **Đọc lại** đọc lại bìa đang có mà không cần chụp lại.
- **Tên chủ dưới số seri** (dòng tên trong danh sách, tìm theo tên; Mac và iPhone): đọc từ mã QR trên căn cước (mặt trước thẻ gắn chip, mặt sau thẻ mẫu 2024) nên đủ dấu đúng; thẻ không có mã thì đọc chữ in.
- **Cắt và nắn theo mép giấy**, kể cả giấy nhạt trên bàn trắng. Mép cong hay hai trang sổ lệch nhau được kéo thẳng để không còn dải nền ở bốn cạnh. Chọn đúng giấy tờ khi cạnh tờ giấy có vật nhỏ hay khi giấy tờ nằm trong khay, và giữ đúng tỷ lệ trang khi chụp xiên. Cắt đúng cả trang ở mép bàn có sổ, túi, xấp giấy khác hay tay người phía trên, và thẻ đang hiện trên màn hình điện thoại (chữ của app không làm giữ cả khung). Ảnh đã cắt sẵn (Zalo, Album) giữ nguyên, không bị cắt theo ô chân dung hay mã QR. Trang chưa đủ chắc mà có gợi ý thì tự cắt theo gợi ý, như ấn **Cắt** rồi nhận khung gợi ý, ảnh gốc đi kèm để **Cắt lại** hay **Về ảnh gốc**: trên mọi đường nhận ảnh khung camera — chụp lô trên iPhone, mặt thẻ của Đơn (iPhone và Mac), ảnh iPhone gửi sang Mac, ảnh nhập trên Mac. Thẻ căn cước đặt trên trang GCN hồng nhiều chữ đỏ, và thẻ hiện trên màn hình điện thoại, được cắt theo đúng tấm thẻ (chỉ khi đọc ra chữ riêng của căn cước); trang GCN ở mép bàn bị vật khác đè một góc thì khung gợi ý theo mép trang, không kéo chéo ra mép khung; hai giấy tờ chụp chung đặt sát nhau (bản đồ cạnh GCN) thì cắt theo cả hai. Chỉ ca không có gợi ý nào mới phải cắt tay.
- **Tự xoay** theo chiều chữ.
- **Tự xếp** trang vào GCN hay GT theo nội dung: chữ của GCN, ảnh chân dung, dòng mã thẻ, nhãn tiếng Anh in trên thẻ căn cước (Citizen Identity Card, Full name, Personal identification…: GCN không có chữ tiếng Anh), tỷ lệ thẻ.
- **Thẻ chồng trước, vợ sau** (Mac và iPhone): lúc lưu trang GT, app đọc giới tính in trên căn cước (mặt trước "Giới tính: Nam / Nữ", mặt sau chữ M / F ở dòng mã). GT vừa đủ hai thẻ (bốn trang, cặp 1–2 và 3–4) mà thẻ đầu của nữ, thẻ sau của nam thì app đổi chỗ cả hai thẻ và báo "Đã xếp thẻ chồng trước, vợ sau." GT từ ba thẻ (hộ gia đình), thẻ không đọc được giới tính (CMND cũ không in), hai mặt một thẻ đọc trái nhau, hay GT bạn đã tự sắp thì để nguyên.
- **Lô theo thôn** (iPhone): đóng camera hay nhập xong là app đọc thôn trên các trang GCN (ưu tiên địa chỉ thửa, không có mới dùng địa chỉ thường trú), đổi thôn cũ sang thôn mới (Kiệu Bắc, Kiệu Đông, Hồ Dầu → Tam Kiệu; Hồ Chúc → Trung Tâm; xã Đan Hội cũ → Đan Hội) rồi đưa hồ sơ vào lô `dd.MM.yy_<Thôn>` của hôm nay, ví dụ `15.11.26_TamKieu`. Lô của ngày mà mọi hồ sơ cùng một thôn thì đổi tên tại chỗ. Thôn không chắc, thôn cũ chưa có trong bảng hay danh sách thôn ở Cài đặt › Địa bàn còn trống thì hồ sơ ở lại lô `dd.MM.yy`. Hồ sơ đã lên Mac không chuyển lô; đồng bộ chờ đọc xong thôn rồi mới gửi. Nút chụp sau đó vào lô của thôn vừa đọc. Mac đọc được ngày của tên lô có thôn nhưng chưa tự xếp theo thôn.
- **Tự dùng lại GT khi một người có nhiều GCN** (iPhone): hồ sơ hôm nay chỉ có GCN, đóng camera xong, mà chủ trên GCN là người vừa chụp căn cước ở hồ sơ khác trong vòng mười phút (tên chủ GCN có trong tên đọc trên căn cước, hoặc hai GCN cùng chủ) thì app chép GT của hồ sơ ấy sang, như bấm Dùng GT của hồ sơ khác. Hai người khác nhau cùng khớp, hay chưa đọc được tên, thì để bạn chọn như trước. GT do app chép có ô chụp: chụp hay thêm ảnh thẻ thật vào hồ sơ ấy thì thẻ thật thay chỗ. Bỏ GT ấy đi thì app không chép lại cho hồ sơ đó.
- **Làm rõ màu tự động:** lúc lưu, app làm rõ theo loại giấy: bỏ bóng đổ, giữ màu và hoa văn cho cả GCN lẫn thẻ (thẻ giữ nguyên ảnh chân dung). Ảnh gốc không bị sửa; trên Mac bật **Xem bản gốc** để so. Từ 15/11/2026 bản Mac không còn bật tắt làm rõ tay hay Trắng nền.

## Sửa trang và hồ sơ

- Xoay, cắt lại bốn góc, quét lại đúng một trang, đổi thứ tự (kéo thả trong cột trang, hay Đưa trang lên trước / xuống sau khi lỡ chụp mặt sau trước), đưa một trang lên trang 1, chuyển trang giữa GCN và GT, đổi chỗ GCN/GT, xem bản gốc, xóa trang hoặc hồ sơ.
- **Dùng lại GT** của hồ sơ khác khi một người có nhiều GCN, có tìm kiếm nguồn GT.
- **Cột trang kiểu Preview (Mac):** cột ảnh nhỏ mọi trang bên trái khung xem, chia GCN / GT (khu Đơn: Đơn / GT / Chữ ký), có số trang, trang đang xem viền màu nhấn. Bấm để xem, kéo thả để đổi thứ tự hay chuyển loại, chuột phải để xoay, cắt lại, quét lại, chuyển loại, xóa trang; loại chưa có trang là ô viền đứt có dấu +.
- Lệnh nằm ở viên nút nổi trên đáy khung xem (như app Ảnh), ở cột trang và ở menu **Trang** kèm phím tắt.
- **Sắp thứ tự trên app iPhone:** giữ lâu một trang trong màn hồ sơ → **Sắp xếp** → **Trang lên trước** / **Trang xuống sau**; GT có từ hai thẻ còn **Cả thẻ lên trước** / **Cả thẻ xuống sau** (hai mặt đi cùng nhau). GT đúng hai thẻ có nút **Đổi chỗ hai thẻ** ở đầu mục GT. Sắp tay xong thì app thôi tự xếp GT của hồ sơ đó. Trong bản xem lớn cũng có nút **Sắp xếp** (↑↓) ở hàng nút dưới, cùng các mục ấy; dời xong vẫn đứng ở trang vừa dời.
- **Xem lớn trên app iPhone:** chạm ảnh trang trong hồ sơ để xem lớn (tiêu đề ghi loại giấy và số trang, vd `GCN 1/2`). Vuốt ngang lật trang, chụm hay chạm hai lần để phóng, chạm một lần ẩn hiện hàng nút. Đóng như app Ảnh: kéo trang xuống (trang theo ngón tay, nền mờ dần lộ hồ sơ phía sau; thả chưa đủ xa thì trang bật về) hay chụm nhỏ lại, ngoài nút ×. Đang phóng to thì kéo là xem chỗ khác của trang, không đóng; lật sang trang khác rồi quay lại thì trang về cỡ vừa màn hình. Hàng nút dưới: Xoay, Cắt lại, Chụp lại, Chuyển sang GT / GCN, Sắp xếp, Xóa trang; không có nút làm rõ vì ảnh chụp đã tự làm rõ (menu giữ lâu ô trang cũng vậy). Ô số seri: gõ số rồi chạm ra ngoài hay bấm quay lại là số hợp lệ được lưu, không phải bấm Lưu tên.

## Quản lý, xuất và tải lên

- **Lô theo ngày:** thanh bên mỗi ngày một hàng, tìm theo tên file trên mọi ngày (⌘F), chọn nhiều dòng, đổi tên hoặc xóa lô.
- **Dòng hồ sơ như bản iPhone (Mac):** dấu trạng thái, ảnh bìa nhỏ (trang 1 GCN, chưa có thì mặt trước thẻ; đơn: tờ đơn đã ký hay ảnh căn cước), số seri với tên người ở dòng dưới, số trang GCN / GT. Dòng tóm tắt ở đầu danh sách đếm cả ngày; bấm Cần xử lý tên / Chờ GCN để mở hồ sơ kế cần làm.
- **Mở hồ sơ nhanh (Mac):** bản xem của khoảng 12 hồ sơ gần nhất được giữ lại, loại giấy còn lại và hồ sơ kề trên / dưới dựng sẵn ở nền, nên lướt danh sách bằng phím mũi tên mở gần như ngay (trước đây 0,5–1 giây mỗi hồ sơ).
- **In giấy tờ (⌘P):** in như đem đi photo. Thẻ căn cước in đúng cỡ thật, mặt trước và mặt sau chung một tờ A4; mỗi trang GCN một tờ A4. In loại giấy đang xem, cả hồ sơ, hay nhiều hồ sơ đã chọn một lượt; lưu được bản in thành PDF để in sau.
- **Xuất ngày / Xuất lô:** ghi thư mục và ZIP đúng chuẩn. App chặn xuất khi còn hồ sơ chưa có tên hoặc chưa xác nhận, và mở đúng hồ sơ cần sửa.
- **Tải lên Google Drive một lần bấm:** chọn thư mục gốc một lần ngay trong app (Drive của tôi, Được chia sẻ với tôi, thư mục đã dùng hay dán link, như bản iPhone và Android), app tự vào thư mục ngày `d/m` (chưa có thì tạo) rồi thư mục thôn của lô; không ghi đè file trùng tên khác nội dung, thử lại từ chỗ dừng. Nút **Đổi Gmail** trên Mac và iPhone; iPhone cài bằng `update-all.sh` đăng nhập Google không phải hỏi Mac.
- **Tự tải lên Drive** (iPhone, lô quét): lô sạch (mọi hồ sơ đã có tên, không lỗi chặn, không cảnh báo khi xuất, không hồ sơ nào đang đọc seri), biết thôn (từ tên lô), đứng yên 45 giây và camera đã đóng thì app tự tải lên như bấm tay, có thẻ Dynamic Island. File máy kia (Mac hay iPhone khác) đã tải bỏ qua: so MD5, hoặc dấu nội dung tính từ các trang của PDF (`baNinQuetContent` trong thuộc tính file trên Drive), vì hai máy dựng PDF khác byte. Cùng tên khác bản thì để nguyên, không ghi đè, không tạo bản thứ hai. Lỗi mạng thì lặng lẽ thử lại sau; chỉ báo khi phải đăng nhập lại, thư mục gốc không dùng được, hay Drive hết chỗ. Lô đơn vẫn bấm tay. Tắt ở Cài đặt › Google Drive › **Tự tải lên khi lô xong**.
- **Tự tải lên Drive sau 18:00** (Mac và iPhone, mỗi máy một công tắc, mặc định tắt): lô hôm nay và hôm qua chưa có trên Drive tự được gửi như bấm Tải lên Drive, không hỏi gì; lô thiếu thôn, lô bị chặn hay trùng tên khác nội dung thì bỏ qua và báo trong một thông báo. Mac: app tắt thì macOS mở app ẩn lúc 18:00, máy ngủ thì chạy khi thức. iPhone: iOS chọn lúc chạy nền sau 18:00, mở app sau 18:00 thì chạy bù ngay. Xem mục Tự tải lên sau 18:00 ở [Bắt đầu nhanh](quick-start.vi.md).
- **Lô quét trên app iPhone:** hồ sơ mới chụp nằm trên cùng (chụp xong mà đang cuộn ở dưới thì tự cuộn lên). Thứ tự lưu, xuất, in cả lô và đồng bộ vẫn là thứ tự chụp.
- **Đồng bộ app iPhone với Mac** (cùng Wi-Fi, ghép một lần bằng mã QR): **lô đơn** đồng bộ hai chiều mọi ngày, sửa hay xóa ở máy nào máy kia theo. **Lô quét** lấy Mac làm kho chính: iPhone chỉ giữ lô quét tạo hôm nay, lô ngày trước tự bỏ khỏi iPhone khi Mac đã nhận đủ, lô ngày cũ của Mac không tải về; ảnh gốc (toàn khung, để cắt lại) của hồ sơ quét đã lên Mac thì iPhone bỏ, Mac giữ; xóa lô hay hồ sơ quét trên iPhone chỉ xóa ở iPhone, Mac giữ nguyên; lô quét hôm nay trên iPhone luôn giống Mac (thứ iPhone đã xóa mà Mac còn thì về lại ở lần đồng bộ sau); xóa trên Mac thì iPhone xóa theo. Xem mục Đồng bộ app iPhone với Mac ở [Bắt đầu nhanh](quick-start.vi.md).
- **Đồng bộ khi app ở nền** (iPhone): rời app thì app xin iOS lượt nền (làm mới, và lượt dài hơn khi cắm sạc) để gửi nốt lên Mac khi cùng Wi‑Fi; iOS tự chọn lúc chạy, sớm nhất 15 phút. Lượt nền không hiện thẻ. Cần bật Làm mới ứng dụng trong nền.
- **Lối tắt mở camera** (iPhone): **Quét hồ sơ** (chụp vào lô hôm nay) và **Đơn mới từ căn cước** (đơn mới trong lô đơn hôm nay, mở camera chụp thẻ). Có trong Spotlight, app Phím tắt, gán được vào nút Tác vụ, thêm được vào Trung tâm điều khiển và màn khóa. Siri chưa nói tiếng Việt nên không gọi được bằng giọng.
- **Dynamic Island và màn khóa trên app iPhone:** việc chạy lâu (đồng bộ với Mac, AI đọc phiếu, tải lên Drive, xuất lô, in) hiện trên đảo khi bạn sang app khác. Một tờ hồ sơ đầy dần theo tiến độ như ly nước (xong thì đầy xanh có dấu ✓). Thu gọn: tờ hồ sơ bên trái camera, đồng hồ đếm ngược thời gian còn lại bên phải (chưa ước được thì số file `8/12`). Giữ lâu đảo để mở rộng: tên việc, số file lớn, đồng hồ **Còn lại**, hàng ô mỗi file một ô (trên 24 file thì là thanh tiến độ), nút **Mở lô** / **Mở đơn**, nơi file vào. Thẻ màn khóa kính mờ, cùng bố cục. Chạm đảo hay thẻ là mở app ở đúng khu của việc (Drive, xuất, in → Scan; đọc phiếu → Đơn; đồng bộ → Cài đặt). Việc xong mà còn phải làm tiếp, hay hỏng, thì đảo tự bung ra kèm tiếng báo; xong hẳn thì chỉ đổi dấu xanh vài giây rồi tắt.
- **Bản đồ trên app iPhone:** khu Bản đồ tự lấy các bộ bản đồ .dgn của giao diện Bá Nin từ Mac đã ghép (Cẩm Lý, Vũ Xá, Đan Hội…, kèm sổ cấp giấy cùng tên), chỉ tải tờ mới hay tờ đổi; nút **…** góc trên có **Lấy bản đồ từ <Mac>**, **Chép từ app Tệp** và **Xóa mọi bản đồ**. Thư mục Bá Nin chọn ở Cài đặt › Đồng bộ trên Mac. Xem [Khu Bản đồ](map-mode.vi.md).
- **Bản đồ theo tờ 2 cấp như web (Mac, iPhone):** danh sách tờ là số tờ sau sáp nhập của xã Cẩm Lý (1–250, chia theo xã cũ), giống cách xem "Tờ 2 cấp" của trang Bản đồ trên giao diện web (đã bỏ cách xếp theo thư mục). Tờ có bản vẽ ở hai bộ (Đan Hội-Ở, Đan Hội-NN) thì vẽ chồng bộ kia để so, như ô **So với bộ** của web; ô tìm nhận số tờ 2 cấp (`140/5`). Xem mục Tờ 2 cấp ở [Khu Bản đồ](map-mode.vi.md).
- **Ảnh nền bản đồ (Mac, iPhone):** đặt ảnh Apple hay Google (Bản đồ, Vệ tinh, Vệ tinh có nhãn) dưới các thửa, khớp toạ độ VN-2000 như trang Bản đồ của giao diện web. Mac: nút **Nền bản đồ** trên thanh công cụ; iPhone: **…** › **Nền bản đồ**. Xem [Khu Bản đồ](map-mode.vi.md#ảnh-nền-mac-iphone).
- **Kiểm tra lô cũ:** kéo ZIP hoặc thư mục vào cửa sổ app để báo thiếu cặp, tên sai, số trang lạ.
- **Nhập dữ liệu cũ:** chép PDF vào thư viện riêng, không tạo bản trùng, sửa tên file chưa đúng mẫu.
- **Cập nhật phần mềm** như của Apple, trên cả Mac và iPhone: app tự thấy bản mới và báo (chấm đỏ, số 1), không tự cài; bấm Cập nhật ngay khi tiện. iPhone nhờ Mac đã ghép cài qua Wi‑Fi. Số bản kiểu Apple (`27.2`, `27.2.1`).
- **Cài đặt trên iPhone:** chạm lại Cài đặt hay Bản đồ trên thanh dưới là về trang gốc. **Dung lượng** chỉ liệt kê loại đang chiếm chỗ; chạm dòng **Bản xuất** mở app Tệp; nút **Dọn tệp tạm** chỉ hiện khi có tệp tạm và không có việc nào đang chạy. **Địa bàn**: thêm bằng dòng **Thêm địa bàn** cuối danh sách. **Đọc phiếu bằng AI**: bút chì để dán khóa mới (Return khi ô trống là thôi), thùng rác hỏi trước khi xóa khóa. **Đồng bộ với Mac**: nút **Quét mã QR trên Mac** chỉ hiện khi chưa ghép hoặc lượt đồng bộ gần nhất hỏng.

## Đơn đăng ký đất đai

- **Khu riêng trong cùng cửa sổ** (từ 1.0.72): thanh dưới kiểu iPhone (từ 15/11/2026: **Scan · Đơn · nút chụp · Bản đồ · Cài đặt**, thay công tắc khu trên thanh công cụ), hoặc menu Xem → Quét hồ sơ (⇧⌘H), Đăng ký đất đai (⇧⌘D), Bản đồ (⇧⌘K), chuyển giữa khu quét GCN, khu Đăng ký đất đai và khu Bản đồ. Có bản mới thì mục Cài đặt có chấm đỏ. **Cài đặt** là trang riêng trong cửa sổ chính (cột mục bên trái có ô biểu tượng màu như Cài đặt hệ thống), không còn cửa sổ Cài đặt rời. Mỗi khu có lô theo ngày của riêng mình; danh sách, tìm kiếm, quét, in và xuất dùng đúng giao diện quét. Cửa sổ Đơn rời của 1.0.71 không còn.
- **Hồ sơ đơn cho người chưa có GCN:** mỗi người một hồ sơ, tên là mã `CHUACOGIAY_<mã xã>_<tờ>_<thửa>`, cột trang chia nhóm Đơn, GT (hai mặt căn cước), Chữ ký. Gõ ở phần điền đơn, app điền vào mẫu Đất ở, Nông nghiệp 1 thửa hoặc Nông nghiệp nhiều thửa; ô tờ Đơn ở cột trang hiện đúng bản sẽ in. Ô bỏ trống in thành dòng chấm để viết tay. Người dân ký xong thì quét tờ đơn đã ký vào nhóm Đơn như quét GCN. Cửa sổ hẹp: ô Thông tin đầu cột trang đưa phần điền đơn vào chỗ khung xem.
- **Nhiều thửa, gõ nhanh:** một dòng mẫu chung (địa chỉ, loại đất, thời hạn, nguồn gốc), mỗi thửa chỉ gõ tờ, thửa, diện tích (xứ đồng không vào đơn, địa chỉ thửa là địa chỉ chung). Dán được cả bảng từ Excel, hoặc gõ mỗi dòng một thửa (⌘↩ đưa vào đơn).
- **Đọc phiếu kê thửa bằng AI:** mở ra là camera iPhone mở để chụp phiếu (Continuity Camera, Chụp ảnh), và lượt Chụp ảnh của đơn nhiều thửa tự sang bước này sau hai mặt thẻ; chọn file hay dán ảnh cũng được. AI (Claude, ChatGPT hoặc Grok, dùng khóa API của bạn) đọc thành các dòng thửa để đối chiếu, sửa rồi đưa vào đơn (⌘↩). Mặc định dùng loại model tiết kiệm. Ảnh đưa vào sheet là được đọc ngay khi đã có khóa; chưa có khóa thì không gửi gì.
- **Làm liền nhiều người bằng iPhone:** ở khu Đơn, nút chụp giữa thanh dưới mở đơn mới từ ảnh mặt trước căn cước (không đè thẻ người trước), camera tự mở lại cho mặt sau; đơn nhiều thửa tự sang Đọc phiếu bằng AI để chụp phiếu; **Chụp đơn mới** trong sheet Đọc phiếu sang người kế tiếp trong lúc AI còn đọc; In là Lưu.
- **Nhập đơn có sẵn:** kéo file PDF đơn vào cửa sổ (in từ trang Nhập đơn, hoặc do app xuất). Mỗi file thành một hồ sơ đơn trong lô đơn của ngày làm file; trang đơn và trang căn cước tự tách; file tải trùng "(1)" thay cho bản tải trước.
- **Căn cước và chữ ký bằng iPhone (Mac):** chụp hai mặt căn cước qua Continuity Camera; họ tên và số CCCD tự điền từ mã QR hay chữ in trên thẻ. Bấm ô ký ở nhóm Chữ ký của cột trang là người dân ký trên iPhone; có chữ ký rồi thì bấm ra menu Ký lại, Chọn file, Dán, Bỏ chữ ký.
- **Đơn trên app iPhone (khu Đơn):** ô **Địa chỉ thửa đất** (mẫu Đất ở, NN 1 thửa) và địa chỉ chung của bảng thửa (NN nhiều thửa) chép theo ô **Địa chỉ** của người sử dụng đất (mục 1) khi gõ hay chọn ô đó, có chọn thôn hay không; ô thửa đã sửa tay thì giữ nguyên. Chọn thôn vẫn điền cả hai ô theo thôn như trước. Đơn mới mở bằng mẫu NN nhiều thửa rồi đổi sang mẫu một thửa: ô Địa chỉ thửa đất còn trống lấy địa chỉ chung của bảng, không có thì Địa chỉ mục 1, rồi địa chỉ của thôn. Ô **Sử dụng từ** để trống, không có chữ mờ gợi ý. Tấm **Đọc phiếu** chỉ có chụp / chọn ảnh và kết quả; chọn AI, model, khóa API ở **Cài đặt › Đọc phiếu bằng AI** (chưa có khóa thì một dòng mở thẳng trang đó). Tấm **Gõ nhanh** đã có chữ, tấm **Đọc phiếu** đang đọc hay đã có dòng thì vuốt xuống không đóng (lỡ tay mất cả bảng hay lượt AI đã trả tiền); đóng bằng nút ×. **Hủy sửa** (menu …) chỉ có ở đơn đã có từ trước: các ô về như lúc bấm Sửa, đã sửa gì thì hỏi lại **Bỏ thay đổi**; đơn vừa tạo không có mục này (bản lúc bấm Sửa là đơn trống, Hủy sửa chỉ xóa sạch cả họ tên, số căn cước vừa đọc từ thẻ). Nút chụp giữa thanh dưới và **Đơn mới để trống** làm đơn vào lô đơn đang xem (màn lô hay một đơn của lô), không thì lô đơn hôm nay. Khung ký đóng (Lưu hay ×) thì về dọc trên tờ trắng trước rồi mới trượt xuống, màn đơn hiện ra đã đúng chiều.
- **Diện tích, loại đất lấy từ bản đồ** (khu Đơn iPhone): gõ tờ + thửa (đơn một thửa, bảng nhiều thửa, gõ nhanh, dòng đọc phiếu bằng AI) thì ô Diện tích / Loại đất còn trống tự lấy số trên nhãn thửa của bản đồ đã có trên máy; xã có bảng quy đổi (Cẩm Lý) thì số tờ là tờ 2 cấp. Ô đã có số khác bản đồ thì chữ cam kèm biểu tượng bản đồ, chạm vào thấy số của bản đồ để lấy. Đơn đang khóa chỉ đánh dấu, không điền. Thửa không có trên bản đồ, hay nhiều bản vẽ ghi khác nhau, thì để yên.
- **Xuất riêng:** mỗi lô đơn xuất ra `Đơn đăng ký/<tên lô>/<thôn>/<mã>/` với `<mã>_GCN.pdf` (đơn) và `<mã>_GT.pdf` (căn cước), kèm ZIP. Tải lên Drive vào `<ngày>/<thôn>_DKDD/<mã>/` cạnh thư mục thôn của hồ sơ quét; đơn chưa sửa gửi lại đúng file cũ nên Drive báo đã có.

## Bản Windows

Bản Windows x64 có bộ cài và bản portable, dựa trên macOS 1.0.26 nên chưa có các tính năng thêm sau đó; quét từ nhiều điện thoại (1.0.55) là một ví dụ. Xem [hướng dẫn cài Windows](windows.vi.txt).
