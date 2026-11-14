# Quyết định đã chốt

Người dùng yêu cầu tự quyết và làm liên tục (06/11/2026). Mỗi mục ghi lý do để đổi được về sau.

| Quyết định | Lý do |
| --- | --- |
| Chỉ có app Mac, iPhone làm camera | Người dùng chốt. Không phải cài, ký hay gia hạn app iPhone |
| Scan Documents là luồng chính | Ảnh camera thật đo được 1920×1440 (2,8 MP), GCN hiện tại 9,5 MP |
| Thêm Camera trên bàn song song, không thay Scan Documents | Người dùng chốt: iPhone cố định, xem trực tiếp, phím cách chụp. Đổi độ nét lấy tốc độ |
| Mỗi ảnh camera lưu ngay một lần | Đóng cửa sổ hay mất iPhone không ảnh hưởng trang đã báo lưu |
| Ảnh chưa lưu được thì khóa chụp | Chụp tiếp sẽ đảo trang, hoặc tạo thêm hồ sơ khi trang đầu lỗi |
| Không tự chọn camera ngoài iPhone | Mất iPhone mà đổi âm thầm sang camera Mac sẽ tạo ảnh sai |
| Kích thước ảnh lấy từ format đang chạy ngay lúc chụp | Phiên chụp có thể tự đổi format; yêu cầu sai kích thước làm framework dừng app |
| Không tự chụp khi giấy đổi | Chưa cần trong đợt này; người dùng chủ động bấm |
| Nhận thẻ bằng bộ nhận hình chữ nhật, kiểm mép trên ảnh | Bộ nhận tài liệu tin cậy thấp với thẻ nhỏ và có lúc trả tứ giác sai |
| Có nhiều vật giống giấy thì giữ toàn ảnh | Tự chọn một vật có thể bỏ mất giấy cần giữ |
| Giữ ảnh toàn khung khi đã cắt, không xuất | Hoàn tác được, cắt lại không cần chụp lại |
| Làm rõ là lựa chọn của từng trang, áp dụng lúc dựng PDF | Không có file mới để lệch với vùng cắt hay độ xoay; tắt là về đúng bản cũ; OCR vẫn đọc ảnh gốc nên tên không đổi |
| Tự làm rõ mặc định tắt | Đổi hình của hồ sơ nộp đi nên người dùng phải tự bật |
| Lưu tên công thức (`color1`) trong trang | Sửa công thức sau này không đổi hình của lô đã làm |
| Chỉ làm rõ PDF khi trang chỉ gồm ảnh | Dựng lại trang chứa chữ thật hay nét vẽ sẽ làm mất chúng |
| Giữ nền giấy, chỉ kéo đậm nét tối trung tính | Tách nền hay làm trắng giấy sẽ mất sắc hồng; mực màu kéo theo đường cong sẽ thành gần đen |
| Mọi bản quét chốt lô ngay lúc app nhận | Tiếp dân liên tục, chuyển sang người sau không được làm bản của người trước đi theo |
| Lưu vào lô đã rời thì không kéo màn hình về | Không làm gián đoạn hồ sơ đang xử lý |
| Lô có Làm rõ nâng lên schema 3 | Bản cũ bỏ qua lựa chọn này nên sẽ xuất sai và xóa nó khi ghi lại |
| Lô có ảnh gốc nâng lên schema 2 ngay trong lần ghi đầu tiên có ảnh gốc | Bản cũ không biết file gốc và sẽ dọn nó như file rác; schema 2 khiến bản cũ từ chối lô thay vì xóa |
| Cắt theo giấy tự bật lại mỗi lần mở camera | Tắt từ lần trước dễ bị quên; đã có ảnh gốc nên bật an toàn |
| Không backend, không Python/OpenCV | Framework Apple đã đủ; luồng tài liệu không cần mạng |
| Chỉ trang 1 GCN cấp tên | Người dùng chốt. Trang nội dung có mã khác |
| Tiền tố một chữ luôn cần xác nhận | Mọi ca đọc sai đều ở nhóm này, số phiếu không tách được |
| Nhận bìa dọc bằng bố cục, không đếm chữ | Bìa mẫu này có đúng các chữ của trang nội dung; QR, tiêu đề và vị trí số mới phân biệt được |
| Bìa dọc chỉ lấy số 2 chữ 8 số ở chân trái, bỏ số vào sổ | Trang có nhiều mã cùng dạng |
| Thiếu QR thì chỉ gợi ý | Chưa đủ chắc là bìa |
| Canh theo khung ảnh lúc dựng PDF, không sửa file trang | Hồ sơ đang lưu được sửa ngay, tắt là về như cũ |
| Chỉ canh GCN có đúng một ảnh, thẳng trục, lề trắng, không chữ, không nét vẽ, không mặt nạ | Phần bị bỏ có thể là nội dung; đọc lệnh PDF trước, dựng thử trang làm lưới cuối |
| Lô xuất trước đây có PDF GCN phải xuất lại, không mở từng file để xét | Xuất lại thừa không hại, gửi nhầm bản cũ thì hại |
| Tên chuẩn `<CHỮ> <SỐ>-GCN.pdf` | Theo các lô mới nhất 04–05/11 |
| Đích quét chốt lúc bắt đầu | Đổi lô trong lúc chờ GT không được làm mất bản quét |
| Gán tạm `mainMenu` để AppKit nhận mục Continuity Camera | Đo bằng app tối giản: pop-up và mục chèn muộn đều bị xám; mục có mặt lúc gán `mainMenu` mới được mở rộng |
| Một thiết bị thì vào thẳng Scan Documents | Quét hàng chục hồ sơ mỗi buổi; giữ Option để xem đủ menu |
| Có thư mục nhận từ Finder | Đường dự phòng nếu menu trong app không hiện iPhone |
| Không tự xóa lô theo thời gian | Mất hồ sơ nghiêm trọng hơn giữ thêm vài ngày |
| Xuất đè cần xác nhận, bản cũ vào Thùng rác | Không bao giờ xóa bản xuất cũ mà không có đường khôi phục |
| Nguồn cập nhật mặc định là `release/` trên máy | Không có gì được phát hành lên Internet khi chưa được yêu cầu |
| Ký Apple Development | Đủ cho máy này. Máy khác cần Developer ID, chưa có |
| Xác thực cập nhật bằng Team ID | SHA-256 chỉ phát hiện hỏng, không chứng minh nguồn gốc |
| Tải PDF rời vào thư mục ngày, không tải ZIP | Theo đúng quy ước đang có trên Drive |
| Mặc định `drive.file` + Google Picker, `drive` chỉ bật khi người dùng tự chọn | `drive.file` không nhạy cảm, `drive` là restricted scope. Google không nêu Picker có cho thấy file của người khác không, nên mức chống trùng phải đo thật |
| Client OAuth Desktop, loopback, PKCE | Google khuyến nghị cho macOS. Secret là tùy chọn |
| Đánh dấu xuất và tải lên theo revision | Thời gian không cho biết file trên đĩa ứng với bản nào, và mất phần lẻ giây khi lưu |
| Không ghi đè, không xóa trên Drive | Thư mục dùng chung nhiều người |
| Chọn rõ GCN hay GT trước, không đoán loại giấy | Đoán từ ảnh có thể sai; chọn rõ thì đích quét chắc chắn |
| Một lượt quét ghi manifest một lần | Ghi hai lần thì lỗi giữa chừng báo thất bại cho trang đã lưu, Thử lại sẽ tạo bản trùng |
| GT-only hiện Chờ GCN, không đỏ | Đỏ dành cho đọc seri thất bại; chờ bìa là trạng thái hợp lệ |
| Chốt đích lúc mở camera | Bản quét về sau khi người dùng đã đổi lô hoặc đổi bước vẫn phải vào đúng chỗ |
| Bản GT về muộn sau khi dùng lại GT được giữ, không trộn | Trộn hai bộ giấy tờ nguy hiểm hơn một thông báo |
| Bìa đổi thì bỏ tên đọc từ bìa cũ, giữ tên đã xác nhận | Tên tự đọc phụ thuộc bìa; tên người dùng nhập thì không |
| Dùng lại GT bằng cách chép thành file riêng | Hồ sơ gốc có xóa hay quét lại cũng không ảnh hưởng; mỗi hồ sơ xuất GT riêng |
| Dùng lại GT không hỏi lại, mở GT ngay và báo tên nguồn một lần; không ghi chú cố định ở hàng hay khung chi tiết (từ 1.0.64) | Một người nhiều GCN cần nhanh; GT vừa chép mở ra ngay nên gắn nhầm căn cước nhìn thấy được và bỏ được. Biểu tượng ở hàng và dòng "GT dùng lại từ …" người dùng thấy thừa (10/11/2026) |
| Sáu lệnh chính nằm ở góc trên bên phải, chỉ có biểu tượng, tên hiện khi rê chuột | Người dùng muốn thấy thẳng, không phải mở menu, và không mất chỗ ở thanh bên; không có chữ nên toolbar không tràn |
| Kiểu nhãn `.titleAndIcon` đặt trong từng cột, không đặt trên `NavigationSplitView` | Đặt trên cả split view thì nút thu thanh bên của hệ thống hiện chữ, quá rộng và bị đẩy vào nút » |
| Dữ liệu cũ chép vào thư viện riêng, không tham chiếu nguồn | Phải mở được khi nguồn đổi tên hoặc rút ổ; bản gốc không bị đụng |
| Trùng xét theo tên lô, tên gốc và SHA-256, trong từng lô | Hai lô khác tên có thể chung một GT, mỗi lô phải mở được bản của mình |
| Thư mục đổi tên chỉ được nhận ra khi trùng khít cả lô và lô cũ không còn trong lần chọn | Ưu tiên giữ cấu trúc nguồn, không gộp đoán |
| Cùng tên khác nội dung: giữ cả hai, không ghi đè | Nhập dữ liệu không được làm mất bản đã có |
| Khởi tạo thư viện không đụng đĩa | Thư viện lỗi không được làm mất khả năng mở app và quét |
| Không dọn hay ghi qua symlink trong thư viện | Dọn file theo link có thể xóa dữ liệu ngoài thư viện |
| Không đọc lại seri bằng OCR trên dữ liệu đã nhập | Mục đích là xem lại, OCR hàng trăm PDF tốn máy mà không đổi gì |
| Đồng bộ trang trong `PDFKitView`: bỏ thông báo lúc áp state, closure chỉ ghi nếu mọi thứ còn khớp | Gán tài liệu mới làm PDFView báo trang theo số trang cũ, từng khiến tài liệu mới mở ở trang 2 |
| Không dùng `fixedSize` dọc cho chữ trong cột của split view | Cột được đo ở bề rộng gần 0, chữ dài cao hơn cả cửa sổ và đẩy toàn bộ cửa sổ chính ra ngoài khung |
| PDF nằm trực tiếp trong thư mục người dùng chọn, không tạo thư mục ngày | Người dùng chọn. So trùng và tiếp tục tải chỉ theo đúng thư mục đó |
| Lô chốt lúc bấm nút, trước cả đăng nhập | Người dùng có thể đổi lô trong lúc chờ trình duyệt |
| Picker luôn dùng `drive.file`; ở quyền toàn bộ, token Picker bị bỏ sau khi kiểm | Google không cho `drive.file` đi cùng scope khác, và không được đổi mức quyền đang có |
| Token Picker không vào phiên trước khi kiểm tài khoản | Chọn nhầm tài khoản trên trình duyệt không được đổi tài khoản âm thầm |
| Một lần bấm là tải: không đòi Xuất lô, không có bước xác nhận (thay quyết định ở 1.0.14) | Người dùng muốn "ấn tải lên là lên luôn" |
| Giữ nguyên byte PDF theo revision thay vì dựng lại hay sửa byte | PDF mang thời điểm tạo và mã ngẫu nhiên nên MD5 đổi mỗi lần dựng; sửa byte hỏng ở lô lớn và đụng file xuất tay |
| Cache kiểm bằng manifest cỡ và SHA-256, chỉ file thường | Không gửi file ngoài lô hay file hỏng chỉ vì đúng tên |
| Thư mục đã nhớ gắn với tài khoản | Không có bước xác nhận nên tài khoản khác không được dùng nhầm thư mục của người trước |
| Không có thư mục mặc định trong app | Chưa chọn thì không gửi đi đâu |
| Cảnh báo mềm không chặn tải, chỉ hiện trong tiến trình và kết quả; lý do chặn thật vẫn chặn | Giữ một lần bấm mà không bỏ kiểm tra lô |
| Thử lại lô đã đổi thì báo, không tự gửi bản mới | Nút chính là nơi chủ động gửi bản mới |
| Một hàng ngày và một danh sách cho cả ngày, chỉ giữ ngày trên giao diện; ngày có nhiều lô có ô **Lô đang dùng**, thay cho đầu nhóm trước đây | Người dùng chốt (07/11/2026). Lô mới đã chỉ mang tên ngày, đuôi sáng/chiều chỉ còn ở dữ liệu cũ. Lô trên đĩa giữ nguyên, nên quét, xuất, xóa vẫn cần biết đúng một lô, và lô trống không có hàng để bấm |
| Ngày hiện `dd.MM.yy`, tên lô mới và ZIP ngày cũng dạng đó | Người dùng chốt (07/11/2026). Lô cũ `4.11.26` giữ nguyên tên trên đĩa; app so theo ngày nên vẫn mở lại đúng lô hôm nay và không tạo lô trùng |
| Sửa tên hồ sơ cũ ngay trong phần xem PDF; lô mở từ ngoài được lưu một bản vào Dữ liệu đã nhập, không sửa tại nơi mở | File gốc ở thư mục hoặc ZIP của người dùng không được đụng tới. Đổi tên bằng liên kết cứng rồi mới ghi manifest, nên dừng giữa chừng vẫn còn đúng một tên hợp lệ và nội dung không bị chép lại |
| Đổi tên SmartDoc Scanner → Bá Nin Quét (13/11/2026), thư mục `ba-nin-quet/`; chỉ đổi tên hiện và tên file phát hành, giữ bundle ID, thư mục dữ liệu, dịch vụ ghép nối, tên gói và dự án | Người dùng chọn tên khớp dự án Bá Nin. Đổi bundle ID làm iPhone thành app mới (mất dữ liệu trên máy), đổi dịch vụ ghép nối làm bản cũ và mới không thấy nhau, đổi thư mục dữ liệu làm mất lô đã quét |
| Có app Android, bản chuyển của app iPhone, viết bằng Kotlin + Jetpack Compose ở `App/Android/` (thay quyết định "chỉ có app Mac" cho phía điện thoại) | Người dùng chốt (13/11/2026): app độc lập như iPhone, đồng bộ với bản Windows, thêm bản đồ JSON từ Drive và gửi hồ sơ về máy chủ tiếp nhận Bá Nin. Làm theo giai đoạn, mỗi giai đoạn một PR |
| Android làm trong kho chung ba-nin-land-documents (`ba-nin-quet/App/Android`, trước khi đổi tên là `smartdoc-scanner/App/Android`), không ở repo cũ | Người dùng chốt (13/11/2026), theo quy tắc mục 9 của kho chung |
| Android đọc seri bằng ML Kit Text Recognition (mô hình đóng gói, offline), giữ nguyên quy tắc tự đặt tên của iPhone | Không có Vision trên Android; ML Kit nhẹ và cho vị trí dòng chữ. Độ tin cậy của ML Kit thấp hơn Vision nên phần lớn hồ sơ dừng ở mức gợi ý — chỉnh ngưỡng sau khi đo trên máy thật, không hạ quy tắc khi chưa đo |
| Android tìm tờ giấy / thẻ bằng thuật toán của máy chủ Bá Nin (`cat_giay.py`, khung theo màu của `cccd.py`) viết lại bằng Kotlin thuần, không OpenCV | Cùng quy tắc bỏ cắt khi không chắc như Bá Nin; không thêm ~10 MB thư viện mỗi kiến trúc; test được trên JVM bằng ảnh dựng sẵn |
| Góc tứ giác lấy bằng giao hai cạnh khớp lại theo điểm viền, không lấy thẳng điểm Douglas–Peucker | Góc bo của thẻ ID-1 kéo điểm DP vào cung bo, ảnh thẻ bị nắn lệch (thấy trên emulator) |
| Android chọn rõ GCN / GT trên camera, chưa tự xếp loại giấy | Giữ quyết định "Chọn rõ GCN hay GT trước, không đoán loại giấy"; tự xếp của iPhone dùng Vision |
| Lời nhắc chất lượng ảnh trên Android chỉ giữ trong phiên chạy, không ghi manifest | Giữ `manifest.json` đúng định dạng của lõi Swift (schema 9) để iPhone / Mac / Windows đọc được |
| Android gửi về Bá Nin: lưu lô trên máy trước, tự gửi từng trang sau | Người dùng chốt (14/11/2026). Mất mạng hay máy chủ tắt không mất ảnh; gửi lại an toàn nhờ khóa `op` |
| Ghim CA tự ký của máy chủ Bá Nin lúc ghép nối (tải `/ca.crt` một lần), không tin chứng chỉ khác | Máy chủ dùng CA nội bộ; tin mọi chứng chỉ thì máy lạ trong Wi-Fi đóng vai được. Ghép nối vẫn cần PIN của máy chủ |
| Android kiểm vân tay SHA-256 của CA **trước khi gửi PIN**: theo `fp=` trong mã QR, không có thì người dùng so vân tay trên màn hình rồi xác nhận (14/11/2026) | Rà soát bảo mật: tải CA qua kết nối chưa kiểm rồi gửi PIN ngay là tin lần đầu không kiểm — máy lạ đứng giữa đưa CA của nó là lấy được PIN và cookie. Mã QR trên màn hình máy chủ là kênh máy lạ không sửa được. Lần ghép lại vẫn kiểm lại (không nhớ CA cũ: CA ghim trước bản này chưa từng được kiểm) |
| Liên kết hồ sơ máy ↔ máy chủ lưu riêng ở `BaNin/`, không ghi vào `manifest.json` | Giữ lô đúng định dạng lõi Swift |
| Việc cần gửi tính lại từ lô + liên kết mỗi lần chạy, không giữ hàng đợi riêng | Tắt app, xóa trang, sửa trang giữa chừng đều tự đúng; không có hàng đợi lệch với lô |
| Đổi thứ tự trang trên máy không gửi lên Bá Nin | API điện thoại của máy chủ không có lệnh sắp trang; người ở máy tính sắp ở trang Tiếp nhận |
| Cho phép HTTP trần (`usesCleartextTraffic`) | Máy chủ Bá Nin chạy được `--khong-https`; mặc định vẫn HTTPS |
| Android dựng đơn đăng ký bằng bộ dựng docx chuyển từ lõi Swift (điền mẫu Word + dàn trang + vẽ PDF bằng `PdfDocument`), không qua thư viện docx / PDF ngoài | Người dùng chốt (14/11/2026, "Chuyển bộ dựng docx"). Cùng mẫu Word của lõi nên đơn in ra giống iPhone / Mac; không thêm thư viện lớn |
| Android đóng kèm phông Liberation Serif 2.1.5 (SIL OFL 1.1) cho đơn | Mẫu dùng Times New Roman, không được đóng kèm; Liberation Serif cùng số đo nên dòng ngắt như Word. Test JVM đo chữ trên đúng file phông này |
| Mẫu đơn Android đọc thẳng thư mục `Resources/LandForms` của lõi qua `sourceSets.assets` | Một bản mẫu cho mọi app, sửa mẫu ở lõi là Android theo |
| Bản đồ Android lấy tờ JSON của Bá Nin trên kho Drive GTDD bằng Gmail của người làm (không đọc .dgn trên điện thoại) | Người dùng chốt (14/11/2026). Bá Nin đã đọc .dgn ra JSON có toạ độ, diện tích, chủ; chia sẻ theo địa bàn đã có trên kho |
| Đăng nhập Google trên Android bằng `AuthorizationClient` của Play Services, quyền `drive.readonly`, gọi Drive REST bằng OkHttp | Không cần mã client trong app (Google nhận theo tên gói + SHA-1); Google không cho client Android chuyển hướng tự chọn như PKCE của iPhone. Không kéo thư viện Drive Java |
| Android tải PDF lên Drive như iPhone (`<gốc>/<d/m>/<thôn>/`, lô đơn `<thôn>_DKDD/<mã>/`), không ghi đè, không xóa; quyền `drive` chỉ xin khi tải lên | Người dùng chốt (14/11/2026): thêm quyền khi cần, ai chỉ xem bản đồ chỉ cấp quyền đọc |
| Bản Windows nhận lô Android qua Drive bằng nút **Nhập dữ liệu cũ** sẵn có, không sửa Windows, không dùng thư mục Nhận file | Người dùng chốt (14/11/2026). Nhận file xóa file sau khi nhận (Drive cho máy tính xóa luôn trên Drive) và ghép GCN / GT theo thứ tự file; Nhập dữ liệu cũ chỉ đọc nguồn, mỗi thư mục con một lô, nhập lại không trùng |
| App Android lấy địa bàn (tỉnh, xã, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ) từ cấu hình trang Quản trị của Bá Nin, không tự mang hay cho gõ tay: đóng vào APK lúc dựng (`scripts/xuat_dia_ban_app.py`), ghép nối máy chủ tiếp nhận thì lấy bản mới (`GET /api/dia-ban`) | Người dùng chốt (14/11/2026): "dữ liệu địa bàn từ admin config … import vào app luôn", chọn đóng vào APK + cập nhật từ máy chủ. Bỏ bảng mã xã viết cứng trong app |
| APK release ký bằng khóa phát hành riêng để ngoài git (`.secrets/` của kho Bá Nin), Gradle đọc qua `banin.signing` | Người dùng chốt (14/11/2026): APK dựng ở đâu cũng cùng SHA-1 để đăng nhập Google |
| Logo mới cho app Mac (14/11/2026): trang giấy có bản đồ thửa, một thửa tô cam, khung quét bao ngoài, nền xanh lá, thân bo góc theo lưới icon macOS; vẽ bằng `scripts/make-icon.swift` | Người dùng chọn phương án "Thửa trên trang" trong bốn phương án vẽ phác. Logo cũ (trang trong khung quét, nền xanh dương) giống app quét chung chung, không nói được là hồ sơ đất. Vẽ bằng mã nên đổi màu hay hình chỉ sửa một chỗ rồi chạy lại. Mac đổi trước theo yêu cầu người dùng; bản phát hành Windows lấy `.ico` từ icon Mac nên đổi theo |
| Bản xem lớn iPhone đóng bằng kéo xuống / chụm nhỏ tự làm trong `PageZoomView` (UIKit), màn phủ nền trong suốt, mở và đóng bằng mờ dần; không dùng hiệu ứng phóng từ ảnh nhỏ của hệ thống (`navigationTransition(.zoom)`) | Người dùng báo (14/11/2026): "gạt xuống không được, phải ấn X". Cử chỉ đóng của hiệu ứng hệ thống không chặn được khi đang phóng trang và giành cử chỉ với khung lật trang; tự làm thì chỉ nhận kéo xuống ở cỡ vừa màn hình, khung lật trang chờ nó hỏng |
| Logo mới (14/11/2026): trang giấy có bản đồ thửa, một thửa tô cam, khung quét bao ngoài, nền xanh lá; một script `scripts/make-icon.swift` vẽ cho Mac, iPhone (kèm bản tối và bản tô màu của iOS 18+), Windows, Android và trang tải. iPhone có thêm icon phụ Giáng sinh (nền xanh thông có tuyết, thửa đỏ Noel, mũ ông già Noel trên góc khung quét), tự đổi theo Cài đặt › Chủ đề bằng `setAlternateIconName` | Người dùng chọn phương án "Thửa trên trang" trong bốn phương án vẽ phác, rồi muốn bản Giáng sinh. Logo cũ (trang trong khung quét, nền xanh dương) giống app quét chung chung, không nói được là hồ sơ đất. Vẽ bằng mã nên đổi màu hay hình chỉ sửa một chỗ rồi chạy lại; iOS chỉ nhận đổi icon khi app đang hoạt động và báo một dòng mỗi lần đổi |
| iPhone: thanh dưới tự vẽ thay thanh tab của hệ thống (14/11/2026): Scan, Đơn, nút chụp tròn nổi ở giữa, Bản đồ, Cài đặt; khu được chọn đổi biểu tượng viền sang đặc, nảy nhẹ, viên sáng trượt theo, rung khi đổi khu; chạm lại khu đang mở là về màn gốc. Giữ lâu nút chụp mở việc của đúng khu đang mở (Scan: quét sổ, nhập ảnh, nhập tệp; Đơn: chụp căn cước, đơn trống, nhập đơn PDF); khu Scan không có dòng Làm đơn hay In giấy tờ (in chủ yếu ở khu Đơn; in một hồ sơ quét vẫn có khi vuốt phải, giữ lâu, trong màn hồ sơ). Mọi biểu tượng là SF Symbols | Người dùng muốn lại nút chụp ở giữa như trước bản giao diện gốc Apple (13/11) và chuyển động mượt như thanh dưới của Facebook / Instagram, mọi thứ dùng đồ gốc của Apple. Khoảng chừa đáy đặt một lần trên `UITabBarController` (vùng an toàn thêm), nên mọi màn trong khu, kể cả màn thêm sau, tự chừa đúng chỗ, không phải gắn từng màn như thanh nổi cũ |
| iPhone: không có tab Tìm; ô tìm ghim ở đầu các khu (Scan, Đơn, Bản đồ) | Người dùng chốt: thanh tìm ở trên cùng các trang. Bỏ nút Tìm thì nút chụp nằm đúng giữa thanh |
| iPhone: trang chính khu Scan chỉ hiện các lô quét theo ngày (như khu Đơn hiện các lô đơn); không còn Gần đây, Xem tất cả hay các dòng việc. Nhập ảnh, nhập tệp, kiểm tra lô cũ, nhập dữ liệu cũ, chọn lô nằm trong nút "…" | Người dùng chốt: "trang chính hiển thị các lô thôi", trang Scan chỉ có việc của Scan, làm đơn và in ở khu Đơn |
| iPhone: màn gốc các khu và danh sách lô quét không hiện tiêu đề (`toolbar(removing: .title)`), tên vẫn đặt cho trình đọc màn hình; màn một lô, một hồ sơ, một đơn giữ tên nhỏ cạnh nút quay lại | Người dùng chốt: bỏ các dòng tiêu đề chữ lớn, thanh dưới đã ghi tên khu. Tên lô, seri, họ tên trên màn chi tiết là chỗ biết đang xem gì nên giữ |
| iPhone: chủ đề màu chọn ở Cài đặt › Ứng dụng › Chủ đề; mặc định Giáng sinh: màu nhấn đỏ Noel (đi cùng logo xanh lá), tuyết rơi thưa ở đầu khu Scan bằng hạt `CAEmitterLayer` và SF Symbol `snowflake`, tắt khi bật Giảm chuyển động. Mặc định: màu nhấn xanh của iOS | Người dùng chốt (14/11/2026): theme chủ đạo Giáng sinh. Chỉ đổi màu nhấn của hệ thống nên nút, tab, liên kết, hộp hỏi đều theo, không vẽ lại gì riêng; hết mùa lễ đổi về Mặc định ở Cài đặt |
| iPhone: kéo danh sách xuống (Scan, lô quét, một lô, Đơn) là đồng bộ ngay với Mac đã ghép, không bật thẻ Dynamic Island như nút Đồng bộ ngay | Như Mail kéo để tải thư; vòng quay của danh sách đã báo đang chạy. Chưa ghép thì danh sách không kéo làm mới |
| iPhone: lô xếp mới nhất trước theo ngày ghi trong tên lô (`dd.MM.yy`), không theo lúc tạo | Lô 12.11 đồng bộ từ Mac về sau lô 13.11 từng đứng trên lô 13.11. Lô đặt tên tay lấy ngày tạo |
| iPhone: bấm In mở ngay màn in, bản in dựng ở nền và hiện vào màn (máy in tìm song song), bỏ ô quay giữa màn hình | Ô quay nổi giữa màn không phải kiểu iOS, và hai việc chờ (dựng bản in, tìm máy in) chạy nối nhau. Nút In chỉ sáng khi đã có bản in, máy in và trang được chọn; chưa bấm thì không gửi gì |
| Tên lô có thể kèm thôn viết liền không dấu (`06.11.26_TamKieu`, `12.11.26_AnDuc`); khi tải lên Drive, thôn của lô quét đoán theo tên lô bỏ qua hoa thường, dấu, chữ đ và dấu cách (`DriveLayout.hamlet(inLotName:among:)`, dùng chung Mac và iPhone), nên `06.11.26_TamKieu` vào `6/11/Tam Kiệu` mà không hỏi | Người dùng (14/11/2026) muốn lô đặt theo thôn `dd.MM.yy_TenThon`. Cấu trúc Drive giữ nguyên: `<gốc>/<d/M>/<Thôn có dấu>/<seri>-GCN.pdf`, đơn vào `<Thôn>_DKDD`. Trước đây chỉ bỏ qua dấu và hoa thường nên "TamKieu" không khớp "Tam Kiệu", "DanHoi" không khớp "Đan Hội" |
| iPhone: khung ký mở ra là xoay ngang (`OrientationLock`: khóa ngang và `requestGeometryUpdate`, kể cả máy đang khóa xoay màn hình), đóng thì về dọc | Người dùng chốt (14/11/2026): ký trên màn ngang. Cầm máy lệch hướng vẫn lưu đúng chiều nhờ `SignatureOrientation` như trước |
| iPhone: mọi lần chụp (GCN / GT, căn cước của đơn, phiếu kê thửa) dùng camera chụp ảnh mặc định của Apple (`UIImagePickerController`, Chụp ảnh / Dùng ảnh, như khi chụp qua mã QR): không khung giấy, không gì vẽ thêm lên hình, lấy nét, đèn, phím âm lượng đều của Apple. Bấm Dùng ảnh là app cắt, nắn, tô nền, xoay theo chiều chữ, tự xếp GCN / GT rồi lưu; loại giấy luôn tự nhận (thẻ vào GT, tờ giấy vào GCN; trang không đoán được vào cùng loại với trang trước), không còn ô chọn GCN / GT trên màn chụp hay công tắc Tự xếp trong Cài đặt; màn chụp của app chỉ còn bảng điều khiển (Hồ sơ kế, nút Ảnh lấy ảnh có sẵn vào hồ sơ đang mở theo đúng đường của ảnh chụp, trang vừa lưu) và camera tự mở lại cho trang kế tới khi bấm Hủy; căn cước của đơn đủ hai mặt là tự đóng. Phiếu kê thửa đi `ScanImport.phonePage` (cắt, nắn, xoay, làm rõ theo Cài đặt › Làm rõ khi chụp vào thẳng điểm ảnh) trước khi gửi AI. Bỏ camera riêng của app (AVFoundation, ảnh 48 MP) và khung giấy trực tiếp; Camera trên bàn của bản Mac giữ nguyên | Người dùng chốt (14/11/2026): "chụp như cách chụp mà dùng mã QR, chỉ cần chụp ảnh thôi, không hiện viền xung quanh, sau đó app tự cắt", "để chế độ chụp ảnh mặc định của Apple, như take photo thôi", "auto nhận diện, không phải chọn GCN / GT". Đổi lại: camera của Apple mở trong app cho ảnh 12 MP thay vì 48 MP, và mỗi trang thêm một chạm Dùng ảnh |
| iPhone: màn Đọc phiếu chỉ còn chụp / chọn ảnh và kết quả; chọn AI, model, khóa API chỉ ở Cài đặt › Đọc phiếu bằng AI. Chưa có khóa thì một dòng mở thẳng trang đó; có khóa thì chỉ ghi "Ảnh phiếu được gửi tới AI để đọc" | Người dùng chốt (14/11/2026): không cần hiện chi tiết dùng AI, model nào. Vẫn nói rõ ảnh rời máy vì ảnh có thông tin người dân |
| iPhone: Cài đặt › Google Drive làm lại kiểu trang tài khoản của iOS (biểu tượng, một câu, nút "Đăng nhập bằng Google"; đã đăng nhập thì tài khoản ở đầu, thư mục gốc, Đăng xuất đỏ ở cuối). iPhone đã ghép lấy kết nối Google của Mac qua đồng bộ (`GET /sync/google`, `FormSyncGoogleClient`) lúc bấm Đăng nhập và sau lượt đồng bộ đầu mỗi lần mở app; thứ tự dùng: Client ID nhập tay ở Nâng cao, của Mac, của bản dựng | Người dùng (14/11/2026) muốn làm lại phần đăng nhập Drive: màn cũ để hai ô Client ID / secret lên đầu và nút đăng nhập tắt tới khi dán xong. Secret của client Desktop Google coi là không giữ kín được trên app cài máy, và kênh đồng bộ đã chở cả hồ sơ quét. Mac bản cũ trả 404, iPhone giữ nguyên cái đang có |
| Đơn iPhone: Địa chỉ thửa đất (mẫu một thửa) và địa chỉ chung của bảng thửa chép theo ô Địa chỉ mục 1 khi ô thửa còn trống hay còn đúng chữ cũ của ô mục 1 (`LandFormRecord.followHolderAddress`, `LandForm.isCopy`); ô đã sửa tay giữ nguyên; đổi từ mẫu nhiều thửa sang mẫu một thửa thì ô trống lấy địa chỉ chung của bảng, rồi Địa chỉ mục 1, rồi địa chỉ của thôn (`fillParcelAddress`). Bản Mac giữ cách điền theo thôn | Người dùng báo (14/11/2026): "đơn đất ở với đất 1 thửa, địa chỉ thửa đất chưa tự điền", rồi chọn "Theo Địa chỉ mục 1": chép theo, trừ khi đã sửa tay, chạy cả khi chưa chọn thôn |
