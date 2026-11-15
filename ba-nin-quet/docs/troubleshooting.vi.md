# Xử lý sự cố

## Menu không có iPhone, hoặc mục quét bị xám

1. Kiểm tra cùng Apple Account, bật Wi-Fi và Bluetooth, iPhone ở gần Mac. Giữ phím Option khi bấm nút để xem đủ menu.
2. Trong app, nhấn nút dấu hỏi **Không thấy iPhone trong menu?** ở góc phải khung quét. Finder mở thư mục `Nhận từ iPhone`.
3. Trong thư mục đó, bấm chuột phải vào vùng trống → **Insert from iPhone** → **Scan Documents**.
4. Nhấn Lưu trên iPhone. File về thư mục này sẽ tự vào app, đúng như quét bằng nút.

Nếu vừa đổi thư mục xuất trong Cài đặt, trên bản 1.0.21 hãy lưu xong các bản quét đang chờ, rồi đóng và mở lại app để nhận file ở vị trí mới. Từ bản 1.0.22, app nhận file ở vị trí mới ngay sau khi đổi. Bấm **Không thấy iPhone trong menu?** để mở đúng thư mục nhận. Nếu còn file ở thư mục cũ, hãy chọn lô cần nhập trước khi chuyển file sang thư mục mới.

Trên bản 1.0.21, nếu máy quét luôn tạo `Scanner.pdf`, hãy đặt tên riêng cho mỗi lần quét trước khi đưa file vào thư mục nhận, chẳng hạn `Lan-1.pdf` và `Lan-2.pdf`. Điều này đặc biệt quan trọng khi lượt trước còn đang chờ **Thử lại**.

Trên bản 1.0.21, khi chép JPEG hoặc PNG từ máy quét hay ổ khác, hãy chép xong vào thư mục tạm trên cùng ổ với **Nhận từ iPhone**, rồi chuyển file hoàn chỉnh vào thư mục nhận. Nếu trang đã lưu bị xám ở cuối ảnh hoặc mất nét chữ, đối chiếu với ảnh gốc và quét lại đúng trang đó.

Bản 1.0.22 giữ JPEG hoặc PNG chưa chép xong trong **Nhận từ iPhone**. Khi việc ghi hoàn tất, app tự nhập ảnh. Nếu file vẫn nằm đó sau khi máy quét đã dừng, hãy kiểm tra bản gốc trước khi quét lại.

Nếu máy quét tạo PDF bằng cách ghi thêm từng trang, hãy đợi máy ghi xong ở thư mục tạm trên cùng ổ, mở PDF kiểm tra số trang rồi chuyển vào **Nhận từ iPhone**. Nếu máy tạm dừng sau khi ghi xong trang đầu, app có thể nhận trang đó trước khi máy ghi các trang sau. Điều này vẫn có thể xảy ra ở 1.0.22.

Từ bản 1.0.22, nếu app báo PDF cần mật khẩu, hãy thay file trong thư mục nhận bằng bản đã mở khóa, giữ nguyên tên. Sau khi nhập thành công, app tự đóng thông báo mật khẩu của file đó.

Nhật ký chẩn đoán nằm ở `~/Library/Logs/SmartDocScanner/continuity.log`. File chỉ có kiểu dữ liệu và số lượng, không có nội dung hồ sơ.

## Quét từ nhiều iPhone: điện thoại không mở được trang, hoặc ảnh không về

1. iPhone phải cùng mạng Wi-Fi với Mac. Mạng khách (Guest) và Wi-Fi công ty thường chặn các máy nối với nhau; dùng cùng một mạng thường, hoặc phát Wi-Fi từ một iPhone cho Mac và các máy khác nối vào.
2. Liên kết dưới mã QR phải mở được bằng Safari. Nếu Safari báo không kết nối được, bấm **Dừng nhận** rồi bật lại để app lấy địa chỉ mới (Mac vừa đổi mạng thì địa chỉ cũng đổi). Mac có cả mạng dây và Wi-Fi thì app ưu tiên mạng dây; rút cáp hoặc tắt mạng không dùng nếu điện thoại không tới được.
3. Lần đầu bật, macOS có thể hỏi cho phép Bá Nin Quét nhận kết nối đến: chọn **Cho phép**. Lỡ chọn từ chối thì sửa trong Cài đặt hệ thống → Mạng → Tường lửa → Tùy chọn.
4. Trang báo "Mã QR này đã cũ": Mac đã dừng rồi bật lại, mỗi lần bật là một mã mới, quét lại mã trên màn hình Mac. "Mac đã đóng phiên của máy này": app vừa mở lại; bấm **Bắt đầu** để vào lại.
5. Ảnh về nhưng không được cắt: app chỉ giữ toàn ảnh khi không có cả khung gợi ý (không chắc mà có gợi ý thì tự cắt theo gợi ý, như ấn **Cắt**, ảnh gốc đi kèm), hay khi trong khung có hai giấy tờ ngang cỡ. Chụp lại với nền tối hơn, hoặc dùng **Cắt lại** trên Mac.
6. Trang khóa các nút trong lúc gửi và chỉ gửi xong khi thấy "Đã nhận…"; đừng đóng Safari trước đó. Gửi dở vì mất Wi-Fi thì trang báo còn bao nhiêu ảnh chưa gửi, bấm chụp lại hoặc **Thêm … từ Ảnh** để gửi tiếp.
7. Từ 1.0.56, ảnh nhỏ của trang đã lưu không hiện: kiểm tra điện thoại còn cùng Wi-Fi với Mac. Ảnh nhỏ chỉ xem được cho trang vừa lưu gần nhất của chính điện thoại đó. Mac vừa mở lại thì phiên của máy đã mất và trang quay về màn hình tham gia; bấm **Bắt đầu** để vào lại.
8. **Chụp lại** chỉ thay đúng trang đang hiện, các trang khác giữ nguyên. Lỡ bấm nhầm thì bấm **Chụp lại** một lần nữa và chụp lại trang đó, hoặc bấm **Thôi** trước khi chụp.
9. **Bỏ trang này** chỉ bỏ được trang điện thoại đó vừa gửi. Trang của máy khác hoặc các trang gửi trước đó phải xóa trên Mac.

## Camera trên bàn báo "Chưa thấy iPhone" hay "iPhone đang bị app khác dùng"

- **Camera iPhone chỉ cho một app trên Mac dùng một lúc.** CamScanner, FaceTime, Zoom… đang mở camera iPhone thì iPhone không hiện trong danh sách của app, hoặc hiện nhưng không mở được. Đóng app đó rồi bấm **Tìm lại iPhone** (từ 1.0.46; app cũng tự tìm lại mỗi 3 giây và nhận ra khi macOS báo camera đang bị app khác dùng).
- **Cắm cáp USB là chắc nhất** (thực tế 07/11/2026: không dây không thấy, cắm cáp là nhận ngay). Không dây cần iPhone khóa màn hình, gần Mac, cùng Apple ID, Wi-Fi và Bluetooth bật trên cả hai máy, và macOS có thể mất tới một phút mới thấy; iPhone mở khóa là Continuity Camera tạm dừng. App không ép macOS tìm không dây được.
- **Nhật ký:** `camera tren ban: thay N thiet bi, iphone X, desk view Y, ban Z` mỗi lần danh sách đổi; `ban` > 0 là iPhone có mặt nhưng app khác đang dùng.

## Camera trên bàn không có hình

- **Chưa thấy iPhone:** khóa iPhone, đặt cố định gần Mac, tốt nhất cắm cáp USB. Cùng Apple Account, bật Wi-Fi và Bluetooth.
- **Không thấy Desk View trong danh sách:** iPhone cần camera góc siêu rộng và macOS 13 trở lên; đặt iPhone nằm ngang trên giá, camera sau hướng về bàn. Không có Desk View thì app dùng camera chính của iPhone.
- **Đang dùng tự nhiên mất cả iPhone lẫn Desk View, chỉ còn camera của Mac:** iPhone chỉ làm Continuity Camera khi đang khóa và không app nào trên iPhone dùng camera. Mở khóa iPhone, hay mở CamScanner/Camera trên iPhone, là Mac mất camera ngay. Khóa iPhone, để yên trên giá; app tự chuyển lại Desk View khi iPhone về (kể cả khi bạn đã tạm chọn camera của Mac).
- **Chưa có quyền camera:** bật Bá Nin Quét trong System Settings → Privacy & Security → Camera.
- **Mất hình giữa chừng:** các trang đã báo lưu vẫn an toàn. Mở khóa iPhone có thể làm camera tạm dừng; khóa lại hoặc kiểm tra cáp, app nối lại đúng thiết bị đó. App không tự đổi sang camera khác.
- **Ảnh chưa lưu được:** nút Chụp khóa lại để giữ đúng thứ tự trang. Nhấn **Thử lại**. Đóng cửa sổ thì ảnh chuyển sang thông báo đỏ ở cửa sổ chính.
- **Trang còn cả nền bàn:** đọc dòng thông báo để biết lý do, rồi nhấn **Cắt lại**, kéo bốn góc vào mép giấy. Không cần chụp lại. Nếu lý do là "trong khung có nhiều vật giống giấy", thường là bóng giá đỡ hay vật khác trên bàn: phóng thanh **− +** cho giấy chiếm phần lớn khung rồi chụp lại.
- **"Mép giấy lẫn vào nền" dù sổ có màu:** thường vì sổ đang nằm trên một tờ giấy hay bìa trắng khác, bộ dò coi cả chồng là một tài liệu và mép ngoài của tờ trắng lẫn vào mặt bàn trắng. Đặt sổ trực tiếp lên bàn, không kê lên giấy khác; bàn sáng màu thì lót một tấm sẫm màu.
- **Tự chụp không chụp:** chip dưới khung nói vì sao: khung cam (giữ toàn ảnh), "Ảnh mờ", hay "nên đưa gần hơn" (trang nhỏ hơn mức tối thiểu của loại giấy); chỉ khung xanh, nét, đủ lớn và giấy đứng yên chừng một giây mới chụp. Sau một ảnh, tờ phải rời khung hay dời nhiều mới chụp lại. Cần bật Cắt theo giấy. Số đo nét mỗi lần chụp ghi ở `continuity.log` (`chup, net N`); báo lại nếu ảnh rõ mà app vẫn bảo mờ để chỉnh ngưỡng.
- **Ảnh mờ hoặc báo ảnh thấp:** chiếu sáng đều, đưa giấy kín khung hơn, hoặc dùng Scan Documents cho GCN.

## Sổ bìa đỏ không vừa khung Desk View, hoặc giơ iPhone cao thì mờ

- **Desk View không nhìn theo hướng máy:** Apple dựng hình từ camera góc siêu rộng với giả định iPhone đứng thẳng như gắn trên nắp Mac, rồi nắn phối cảnh thành hình nhìn từ trên xuống của mặt bàn *phía trước* máy. Nghiêng hay chúc máy xuống chỉ làm phối cảnh sai; dời giá đỡ thì vùng nhìn dời theo. Cách đặt: giá đỡ ở mép xa của chỗ làm việc, iPhone đứng, cao khoảng 20–30 cm; sổ đặt phẳng trước máy, cách 15–45 cm.
- **Sổ A4 không vừa khung:** khung Desk View là 4:3 nằm ngang, nên đặt sổ **nằm ngang** (cạnh dài song song với iPhone), app tự xoay chữ sau khi cắt. Kéo thanh **− +** để bỏ giá đỡ và vật ở rìa khỏi khung. Phần hình ở xa máy bị kéo giãn, nên đặt sổ gần máy hơn là xa.
- **Thẻ nhỏ chỉ còn 0,2 MP:** Desk View chỉ có một định dạng 1920×1440 (nhật ký `mo desk view, 1 format`), zoom là cắt vùng giữa nên không thêm điểm ảnh. Đặt thẻ gần chân máy hơn thì thẻ to hơn trong khung; chip và thông báo sau chụp cũng khuyên như vậy. Cần ảnh nét hơn hẳn thì dùng **Quét GT trước** qua iPhone.
- **Giơ iPhone cao bằng camera chính thì mờ:** camera qua Continuity chỉ cho ảnh 1920×1440 và Mac không điều khiển được lấy nét của iPhone, nên sổ A4 chụp từ cao chỉ còn khoảng 150 dpi và dễ mất nét. Với GCN, **Quét GCN** (Scan Documents trên iPhone) vẫn cho ảnh nét hơn hẳn; Camera trên bàn hợp với thẻ và giấy nhỏ.
- **Hiệu ứng video của macOS:** Portrait, Studio Light trong Control Center làm mờ nền hay đổi sáng; để tắt hết khi quét. "Reactions" cũng nên tắt, vì ra dấu tay trên bàn có thể kích hoạt hiệu ứng. **Center Stage của macOS** theo khuôn mặt nên giành khung với Tự canh giấy: từ 1.0.45 app dùng chế độ hợp tác của Apple (`centerStageControlMode = .cooperative`), tự tắt Center Stage khi bật Tự canh giấy; bạn bật lại Center Stage trong Control Center thì app nhường (tắt Tự canh giấy và nói lý do ở dòng trạng thái).

## Hình camera là một dải đứng hẹp giữa hai mảng đen

- **Trước 1.0.44:** nút **Xoay** cho xoay 90/270, hình đứng được đặt vừa khung ngang nên chỉ còn một dải hẹp (ảnh 07/11 với camera thường ở 270°). Từ 1.0.44 nút là **Lật hình** (180°), hình camera luôn nằm ngang đầy khung như Smart Scan của CamScanner; mức 90/270 đã nhớ được đưa về 0. Chữ nghiêng hay ngược trong preview không sao: trang lưu được tự xoay theo chữ.

## Hình camera tự phóng, tự dời, hoặc zoom bằng tay bị giật

- **Tự canh giấy đang bật** (từ 1.0.43, bật sẵn): vùng xem đi theo tờ giấy như Center Stage. Muốn hình đứng yên thì tắt công tắc **Tự canh giấy** cạnh thanh zoom; kéo thanh zoom hay pinch cũng tắt nó.
- **Giật khi kéo zoom ở bản trước 1.0.43:** mỗi nấc zoom ghi lưu xuống đĩa và dựng lại cả cửa sổ camera. Từ 1.0.43 nấc zoom chỉ vẽ lại thanh zoom và lớp preview, ghi lưu sau khi tay dừng 0,4 giây; pinch trên trackpad dùng cùng đường.
- **Khung xanh nằm ở chỗ khác giấy, hay là một tam giác ở mép (1.0.43):** bộ nhận nhanh bắt nhầm bóng chân giá hay vật khác, trong khi chip "sẽ cắt" là lời của bộ cắt thật đã thấy giấy; tự canh đi theo khung sai và khi mất giấy không về khung đầy. Từ 1.0.44 khung vẽ, số MP và tự canh theo tứ giác của bộ cắt thật khi lời còn tươi (3 giây), và mất giấy được báo đều để về khung đầy rồi tìm lại.
- **Nhật ký:** mỗi lần chụp ghi `zoom Z tam (x, y)`; tâm khác (0,50, 0,50) nghĩa là ảnh được cắt theo vùng tự canh. Mỗi 2 giây có dòng `tu canh: hop (x, y, w, h), zoom Z tam (x, y)` hay `tu canh: mat giay` để đối chiếu.

## Khung giấy trên hình camera lệch hay lật so với giấy

- **Từ 1.0.40** khung được dò lại theo mép màu ngay trên hình live (như bước cuối của bộ cắt) nên bám đúng mép thẻ, và được đặt lên hình bằng phép tính riêng, cùng góc xoay và không lật gương với luồng video; trước đó khung có thể lật dọc hay lệch vài % so với giấy dù ảnh cắt ra vẫn đúng.
- **Vẫn lệch:** gửi `~/Library/Logs/SmartDocScanner/continuity.log`, dòng `khung giay: goc tren trai theo api … tu tinh …` và `preview xoay … luong video xoay …` cho biết API và app đặt khung khác nhau ở đâu.

## Chụp xong trang nằm ngang hay lộn ngược

- **Trước 1.0.41:** khi hình camera đã xoay bằng nút **Xoay** (nay là **Lật hình**; Desk View thường cần 180° cho đúng chiều người ngồi), app bỏ qua bước nhận chiều chữ, nên thẻ đặt dọc trong khung được lưu nằm ngang. Từ 1.0.41 app đo chiều chữ trên ảnh đã xoay theo hình camera, nên góc xoay của hình không còn tắt việc tự xoay. Đo trên hai mặt căn cước chụp qua Desk View (0,2 MP): đúng ở cả bốn chiều, điểm đọc 93–228 so với ngưỡng 8.
- **"Chưa đọc được chữ để tự xoay":** trang quá ít chữ hay chữ quá nhỏ (dưới chừng 10 điểm ảnh một dòng). Đặt giấy gần iPhone hơn rồi chụp lại, hoặc xoay tay bằng nút xoay của trang. Thẻ có ảnh chân dung thì ảnh cũng được tính, nên mặt trước căn cước ít khi rơi vào trường hợp này.
- **Nhật ký:** `~/Library/Logs/SmartDocScanner/continuity.log`, dòng `camera tren ban: cat …, preview xoay …, chieu chu xoay N (diem X, phan Y)` cho biết góc đã xoay thêm, tổng điểm chữ và phần của hướng thắng; `chua ro` là không đủ điểm hoặc hai chiều ngang nhau.

## Chụp GCN mà trang vào GT, hồ sơ thành "Chờ GCN"

**Vì sao:** Tự xếp đoán loại giấy. Trước 1.0.58, trang không có ảnh chân dung hay dòng mã `<<<` chỉ còn được xét theo tỷ lệ cạnh: tờ GCN nằm hơi xiên dưới camera, sau khi nắn thẳng, hay dài ra tới tỷ lệ của thẻ (đo 80 trang GCN một ngày: 1,43…1,59, trong khi thẻ là 1,52…1,66), nên bị xếp vào GT và hồ sơ mở ra ở trạng thái Chờ GCN.

**Từ 1.0.58:** app xét chữ trên trang trước: có "giấy chứng nhận", "sử dụng đất", "thửa đất", "cơ sở pháp lý"… là GCN, bất kể tỷ lệ. Thông báo dưới khung ghi "Tự xếp vào GCN (chữ trên GCN)".

**Nếu vẫn xảy ra** (ảnh mờ, tối, không đọc được chữ): trong bảng hồ sơ cạnh khung hình, rê vào trang rồi bấm **Chuyển sang GCN**; ở cửa sổ chính cũng có nút Chuyển sang (⇧⌘M). Hoặc tắt **Tự xếp** trên thanh camera và chọn tab GCN trước khi chụp. Dòng `chieu chu … chu GCN n` trong `continuity.log` cho biết app đọc được mấy dòng chữ của GCN trên trang đó.

## Khung cam "mép giấy lẫn vào nền" với giấy ngà, sổ bìa nhạt trên bàn trắng

- **Vì sao:** trang ngà trên bàn trắng chênh màu rất ít (ảnh Desk View 07/11/2026: cạnh trái sổ học bạ chênh 0,024 trên thang 0–1, dưới ngưỡng 0,03 của phép đo màu). Từ 1.0.36 app vẫn cắt khi bộ nhận tài liệu và mặt nạ vật thể cùng chỉ một vật nằm gọn trong khung, mỗi cạnh tách khỏi nền ở ít nhất 40 % đường đo (bóng mép giấy) và mọi dòng chữ nằm trọn bên trong. Con dấu, hình in trên trang không còn bị coi là "vật thứ hai".
- **Vẫn không cắt:** đặt sổ lên **tấm lót tối, lì** (bìa đen, vải sẫm): mọi bộ dò đều chắc hơn, CamScanner cũng khuyên vậy. Tránh để vệt chói của đèn đè lên mép sổ (vùng trắng lóa làm mặt nạ vật thể mất một góc). App không chắc mà có khung gợi ý thì tự cắt theo gợi ý; cắt lệch hay vẫn giữ toàn ảnh thì bấm **Cắt lại** kéo bốn góc, hoặc **Về ảnh gốc**.

## Trang GCN có mảng sẫm loang lổ sau khi Làm rõ

- **Vì sao (trước 1.0.63):** bóng của tay hay giá đỡ đổ lên giấy hồng làm vùng đó ngả màu; công thức cũ (`color3`) coi vùng ngả màu là "giấy màu", chỉ cân sáng nhẹ ở đó trong khi phần còn lại được nâng sáng mạnh, rồi đường cong tông và độ đậm màu làm vùng bóng thành mảng nâu sẫm có mép răng cưa.
- **Từ 1.0.63:** trang GCN mới dùng `color4`, đo bóng trên kênh sáng nhất và san phẳng mượt tới từng điểm ảnh. Đo trên trang thật: chênh sáng giữa vùng bóng và vùng sạch từ 78 mức (công thức cũ) còn 4 mức.
- **Trang đã lưu:** vẫn giữ công thức cũ. Bấm chuột phải vào ngày ở thanh bên → **Làm rõ lại n trang theo công thức mới**; lô đã xuất hay đã tải lên thì xuất, tải lại để có bản mới.
- **Vẫn còn dấu vết:** bóng rất đậm có mép sắc mà không chạm mép trang được giữ như cũ (app không phân biệt được với mảng in xám); chụp lại với tay ra khỏi giấy.

## Ảnh thẻ căn cước loang lổ sau khi Làm rõ

- **Vì sao:** công thức Làm rõ của tờ giấy (`color3`) san phẳng nền: mảng hoa văn nhạt trên mặt thẻ bị coi là nền giấy và kéo lên trắng, mảng đậm giữ nguyên, thành loang (ảnh 07/11/2026). Từ 1.0.47 trang GT dùng công thức bù sáng theo vùng (`color2`), không san phẳng; từ 1.0.68 là `color5` (bỏ bóng, không san phẳng). GCN dùng `color3` (từ 1.0.63 là `color4`). Bấm Làm rõ ở cửa sổ chính cũng theo loại giấy.
- **Trang đã lưu:** bấm chuột phải vào ngày ở thanh bên → **Làm rõ lại n trang theo công thức mới**, hoặc tắt rồi bật lại Làm rõ cho trang GT, app sẽ chọn `color5`. Trắng nền (`white1`) vẫn chọn được nếu muốn.

## Ảnh chân dung trên thẻ bạc màu sau khi Làm rõ

- **Vì sao:** bước bỏ bóng của tờ giấy (`color4`) có thể coi tóc, áo tối hay nền ảnh nhạt trong ảnh chân dung là bóng và kéo sáng lên: tóc ra xám, mặt nhạt đi (ảnh căn cước 10/11/2026). Vì vậy thẻ không dùng `color4`.
- **Từ 1.0.68:** thẻ dùng `color5`, tìm khuôn mặt trước rồi giữ nguyên vùng ảnh in quanh mặt; bóng ngoài ảnh vẫn được bỏ. Đo trên 24 ảnh thẻ thật: tóc ở ca tệ nhất sáng thêm 0,2 % thay vì 14 %.
- **Vẫn bạc:** app không thấy khuôn mặt (ảnh quá nhỏ, mờ, bị chói che) nên làm như `color4`. Tắt Làm rõ cho trang đó, hoặc chụp lại cho thẻ to hơn trong khung.

## Làm rõ không bỏ được chói, vết bẩn đậm, ngón tay

- **Bóng, nếp gấp, vết ố nhạt, chữ hằn mặt sau:** từ 1.0.37 làm rõ tự san phẳng trên giấy trắng, ngà, xám. Nếu bóng còn, bóng đó quá sâu (tối hơn 2,2 lần) hoặc có mép sắc như vật đặt sát giấy: dời nguồn sáng hoặc vật rồi chụp lại.
- **Vệt chói:** vùng đã cháy trắng không còn chữ để khôi phục; app chỉ làm nền quanh nó đều hơn. Nghiêng giấy hay dời đèn để vệt chói ra khỏi chữ, với thẻ ép nhựa thì tắt đèn chiếu thẳng.
- **Vết bẩn đậm màu, ngón tay đè lên giấy:** app coi là nội dung (như dấu, ảnh) nên không xóa; CamScanner xóa bằng mô hình vẽ bù trên máy chủ, app này chạy hoàn toàn trên máy. Chụp lại không có tay, hoặc để nguyên.
- **Giấy màu (trang hồng GCN) không được san phẳng:** đúng chủ ý, san phẳng mịn trên hoa văn in làm bìa loang lổ; giấy màu chỉ cân sáng như trước.
- **Muốn nền trắng hẳn như CamScanner trên giấy trắng:** chọn **Trắng nền** trong mũi tên cạnh Làm rõ (từ 1.0.38). Chạy trên GPU bằng mô hình của Apple nên cùng ảnh có thể lệch vài giá trị giữa máy; không dùng cho trang hồng.

## Quét căn cước mà app xếp vào GCN

Bấm **Quét GCN** rồi quét căn cước thì trang vào mục GCN. Chọn hồ sơ, nhấn **Chuyển sang GT** dưới trang, hoặc menu **Trang → Đổi chỗ GCN và GT**. Lần sau chọn **Quét GT trước**.

## Thẻ của vợ đứng trước thẻ của chồng

App chỉ tự đổi chỗ hai thẻ khi GT vừa đủ bốn trang (hai thẻ, cặp trang 1–2 và 3–4) và đọc được giới tính của cả hai thẻ: thẻ đầu nữ, thẻ sau nam. Không tự đổi khi:

- GT có từ ba thẻ (hộ gia đình): thứ tự không suy ra được từ giới tính.
- Thẻ không in giới tính (CMND cũ), hay chỗ "Giới tính" ở mặt trước và dòng mã ở mặt sau đều mờ, chói, bị che. Hai mặt của một thẻ đọc ra trái nhau thì app cũng không đoán.
- Bạn đã tự sắp GT của hồ sơ (Lên trước / Xuống sau, chuyển hay xóa trang giữa GT, các lệnh Sắp xếp trên iPhone): từ đó app không tự xếp GT hồ sơ ấy nữa, kể cả với trang chụp sau.
- Trang GT lưu từ trước bản này, trang từ file PDF, hay trang thêm bằng **Thêm GT từ file** trên Mac: các trang ấy không có giới tính đã đọc (app chỉ đọc lúc nhận chiều chữ của ảnh chụp hay ảnh nhập), nên app không xếp theo chúng.

Đổi tay: trên Mac, mở trang 3 bấm **Lên trước** (⌥⌘←) hai lần, rồi trang 4 cũng hai lần; thẻ sau lên đầu, đủ hai mặt. Trên app iPhone, bấm **Đổi chỗ hai thẻ** ở đầu mục GT, hoặc giữ lâu một trang → **Sắp xếp** → **Cả thẻ lên trước** / **Cả thẻ xuống sau**. App lỡ đổi chỗ hai thẻ không phải của vợ chồng thì đổi lại cũng bằng cách này.

## Hồ sơ không có tên

- Trên bản 1.0.21, nếu đang gõ số seri, hãy đối chiếu xong rồi bấm **Xác nhận** hoặc **Lưu tên** trước khi đổi tab GCN/GT. Đổi tab khi còn gõ có thể làm ô nhập trở về số cũ.
- Mặt ngoài GCN phải là trang đầu tiên của lượt quét. Nếu quét ngược thứ tự, nhấn **Quét lại trang** ở trang 1 hoặc nhập số seri.
- App không lấy số từ trang nội dung, vì trang đó có các mã khác.
- Bìa rõ, đúng trang đầu mà vẫn "không đọc được": bấm nút **Đọc lại** (mũi tên vòng, cạnh ô số seri) để app đọc lại đúng bìa đang có, không cần chụp lại. Nút chỉ hiện ở hồ sơ chưa có tên; tên đã chốt không bị đụng tới.
- Dòng trạng thái ghi **Bộ đọc chữ của macOS đang lỗi**, hoặc app báo **Ổ đĩa gần đầy**: bìa không có lỗi gì, đừng chụp lại. Nguyên nhân đo được ngày 10/11/2026 là ổ đĩa của Mac gần đầy (lúc đó còn 6,9 GB trên 460 GB): macOS tự dọn bộ nhớ đệm vài phút một lần và xóa luôn phần bộ đọc chữ mà app đang dùng, nên app đang mở mất đọc chữ cho tới khi mở lại. Việc cần làm: **dọn bớt ổ đĩa** (nên còn trống trên 20 GB), rồi thoát hẳn và mở lại app. Từ 1.0.67 app tự đọc lại từng bìa bằng một tiến trình mới (tiến trình mới thì đọc được, cho tới đợt dọn kế tiếp), nên tên vẫn tự có, chỉ chậm hơn vài giây; hồ sơ nào còn thiếu tên thì bấm **Đọc lại**. Trong lúc bộ đọc lỗi, tự xoay trang theo chiều chữ không chạy: xem lại chiều trang và bấm **Xoay** nếu cần.

## Hai mặt GCN khác cỡ, hoặc lô báo cần xuất lại

Từ 1.0.10 app canh trang GCN theo hình giấy. Lô đã xuất trước đó có biểu tượng mũi tên tròn, hãy **Xuất lô** lại. Nếu đã tải lên Drive, app báo trùng tên khác nội dung và không ghi đè; hãy xóa bản cũ trên Drive rồi tải lại.

Nếu trên bản 1.0.21 bạn thấy một phần dấu hoặc nét mực sát mép PDF GCN bị cắt, mở đúng trang, bật **Giữ khổ trang gốc** (công tắc dưới trang, hay menu **Trang**). So lại nét mực trong bản xem trước rồi **Xuất lô** lại. Bạn cũng có thể dùng tùy chọn này cho từng trang muốn giữ nguyên khổ.

## Không thấy nút Xuất lô, Tải lên Drive

Các nút chính nằm ở góc trên bên phải cửa sổ và chỉ có biểu tượng, gồm **Lô mới**, **Mở lô**, **Nhập dữ liệu cũ**, **Xuất lô**, **Tải lên Drive** và **Cập nhật**. Rê chuột lên biểu tượng để xem tên.

## Nhập dữ liệu cũ

- **Báo không đủ dung lượng:** phần đã nhập vẫn giữ nguyên. Giải phóng dung lượng rồi nhập lại, app tiếp tục phần còn thiếu, không tạo bản trùng.
- **Có file bị bỏ qua:** app chỉ nhận PDF mở được và ZIP đọc được. PDF có mật khẩu, PDF hỏng, file loại khác và thư mục không có PDF đều bị bỏ qua và được đếm trong thông báo.
- **Thấy tên kiểu `(bản 2)`:** file cùng tên nhưng khác nội dung với bản đã có. App giữ cả hai, bản này nằm ở nhóm **PDF rời**.
- **Thanh bên báo Chưa dùng được dữ liệu đã nhập:** thư mục thư viện có vấn đề, lô đang quét không bị ảnh hưởng. Hết lỗi thì nhấn **Nhập dữ liệu cũ** lại để thử.

## Quét lên nhầm hồ sơ

Chọn hồ sơ, dùng **Xóa trang** hoặc **Quét lại trang**.

## Khung ôm quanh cái khay, hoặc "trong khung có nhiều vật giống giấy"

- **Khung cam ôm quanh cái khay (trước 1.0.66):** bộ nhận lấy cái khay, vật trơn lớn nhất trong khung, làm tờ giấy rồi báo "giấy chạm mép khung". Từ 1.0.66 khay, tấm lót và mặt bàn trơn không được coi là giấy tờ; app tìm giấy tờ nằm bên trong.
- **Khay trống mà vẫn không thấy gì sau khi đặt thẻ vào:** thẻ ở mức zoom 1 chỉ chiếm vài phần trăm khung. Giữ tay ra khỏi thẻ nửa giây để bộ cắt nhìn thấy đủ bốn mép; bật **Tự canh giấy** để khung tự phóng vào thẻ.
- **Tài liệu to gần kín cái khay** (hơn chừng nửa sàn khay) chưa được xử lý riêng: bỏ khay ra hoặc kéo góc bằng **Cắt lại**.
- **"Trong khung có nhiều vật giống giấy":** từ 1.0.66 chỉ còn khi thật sự có hai tờ ngang cỡ nhau, một vật có chữ nằm trọn trong khung, hay một vật chạm vào tờ giấy. Dời vật kia ra khỏi khung, hoặc chụp rồi bấm **Cắt lại**.
- **Chụp rõ, chỉ có một tờ giấy mà vẫn báo "nhiều vật giống giấy" (bản sau 1.0.71 đã sửa):** trên bàn gỗ, vết xước và vân gỗ sát mép giấy từng bị coi là chữ của một trang khác; cuốn sổ mở (bìa đỏ và trang trong) từng bị coi là hai tờ. Nay vài vết nhỏ không đọc ra chữ không còn chặn, và các trang của một cuốn sổ mở được cắt thành một trang. Có chữ đọc được nằm ngay ngoài mép giấy (ví dụ chụp màn hình điện thoại có dòng chữ quanh tấm thẻ) thì app chưa chắc, cắt theo khung gợi ý (từ 15/11/2026, ảnh gốc đi kèm); hai tờ giấy rời ngang cỡ nằm trọn trong khung thì vẫn giữ toàn ảnh.
- **Giấy nằm trọn trong khung mà vẫn báo "giấy chạm mép khung" (bản sau 1.0.71 đã sửa):** khi mép giấy cách mép khung chưa tới 1 % chiều khung. Nay app đo dải mặt bàn giữa mép giấy và mép khung; còn thấy dải đó thì cắt bình thường. Vẫn báo chạm mép khi giấy chạm hay vượt mép khung thật, khi ảnh nhận sẵn có giấy kín khung, và khi tờ giấy sát mép khung nằm chồng trên một tờ khác lớn hơn: lùi máy ra một chút hoặc bấm **Cắt lại**.
- **Ảnh thẻ trong khay nhỏ và mờ:** camera iPhone nối vào Mac chỉ cho 1920×1440; khay chiếm cả khung thì thẻ chỉ còn chừng 420×260 điểm ảnh. Đưa iPhone lại gần cho thẻ to hơn trong khung, hoặc chụp thẻ bằng chế độ mã QR.
- **Tờ A4 ra hơi rộng hơn thật (khoảng 4 %):** phần do nắn phối cảnh đã sửa ở 1.0.66 (1,50 còn 1,47; A4 đúng là 1,414). Phần còn lại chưa rõ nguyên nhân, chưa sửa.

## Trang còn dải nền mỏng dọc mép

- **Từ 1.0.68:** app nắn theo mép giấy thật: đọc mép từng cạnh trên ảnh gốc rồi kéo thành cạnh thẳng, nên dải nền do mép cong nhẹ, hai trang sổ lệch nhau ở gáy hay phần nới an toàn quanh tờ giấy được bỏ hẳn. Đo trên 22 trang GCN thật: nền tối ở dải viền còn 0,16 % (cắt bốn góc của 1.0.66 là 1,7 %).
- **Vẫn còn nền:** mép giấy rách hay góc khuyết (phần đó được tô trắng từ 1.0.65), giấy gần cùng màu mặt bàn, hay cả một cạnh nằm trong bóng: app không đủ bằng chứng ở mép nên cắt theo bốn góc. Đặt giấy lên nền tối, lì hơn rồi chụp lại, hoặc dùng **Cắt lại**.
- **Trang đã lưu** không tự nắn lại. **Cắt lại** bằng tay giữ đúng bốn góc bạn kéo, không nắn theo mép.
- **Chưa làm:** nếp gấp và chỗ phồng giữa trang (sổ không nằm phẳng) vẫn còn; nắn theo mép chỉ làm thẳng bốn cạnh.

## iPhone không tự nhận ra giấy khi Quét GCN / Quét GT

Màn hình quét trên iPhone (Scan Documents) là của Apple; app chỉ mở nó rồi chờ bản quét trả về. Nếu iPhone không bắt được tờ giấy, app hiện **Đang chờ bản quét từ iPhone** mà không có gì về. Từ 1.0.60, bấm dấu hỏi cạnh **Hủy chờ** để xem các cách dưới đây ngay trong app.

- **Bấm tay:** bấm nút chụp trên iPhone, kéo bốn góc vào mép giấy, chọn giữ bản quét rồi **Lưu**. Bản quét vẫn về app như thường.
- **Đưa iPhone lại gần:** tờ giấy phải chiếm phần lớn khung, nằm trên nền khác màu giấy và không bị chói. iPhone gắn trên giá ở xa (tư thế dùng cho Camera trên bàn) thì tờ giấy quá nhỏ trong khung: đây là ca hay gặp nhất.
- **iPhone đang trên giá:** dùng **Camera trên bàn** hoặc **mã QR**. Hai cách này do app tự tìm mép giấy, không phụ thuộc máy quét của Apple.
- **Take Photo:** giữ **Option** khi bấm nút Quét để thấy đủ menu, chọn Take Photo. Ảnh đủ độ phân giải nên nét hơn bản quét, app tự cắt theo giấy; mỗi lần một trang.

Xem có phải ca này không: trong `continuity.log`, dòng `vao thang quet tai lieu` mà sau đó không có dòng `nhan ban quet` nghĩa là máy quét đã mở nhưng không trả gì.

## Bản quét chưa lưu được

App hiện thông báo đỏ phía trên và vẫn giữ bản quét. Nhấn **Thử lại**. Nếu ổ đầy, giải phóng dung lượng trước.

Từ bản 1.0.22, bấm **Thử lại** nhiều lần cũng chỉ lưu mỗi bản quét một lần. **Bỏ một bản** bỏ bản đầu tiên còn chờ. Trong lúc bản đó đang ghi xuống đĩa, nút này tạm khóa. Từ 1.0.59 nút này hỏi lại trước khi bỏ, vì bản quét chỉ còn trong bộ nhớ và bỏ rồi không lấy lại được.

Nếu trang đã được sửa trong lúc chờ quét lại, app giữ trang hiện tại và đưa lượt trả về vào danh sách chờ. Với bản quét lại ở đầu danh sách, chọn **Lưu bản sao PDF…** rồi chọn một thư mục riêng trên máy, bên ngoài thư viện Bá Nin Quét và thư mục **Nhận từ iPhone**. PDF chứa các trang của lượt quét theo đúng thứ tự. Mở bản sao để kiểm tra trước khi chọn **Bỏ một bản**.

### App iPhone: trang chụp chưa lưu được

Từ 15/11/2026 camera của app iPhone mở lại ngay sau mỗi lần bấm **Dùng ảnh**; trang vừa chụp được cắt, lưu ở nền. Trang nào không lưu được thì camera thôi mở lại, màn chụp hiện lời báo với hai nút **Thử lưu lại** và **Bỏ ảnh**. Các ảnh chụp sau trang đó vẫn được giữ trong hàng chờ, lưu tiếp ngay khi trang ấy lưu được hay bị bỏ, để không đảo thứ tự trang.

- **"Còn ảnh chờ sau trang chưa lưu: bấm Thử lưu lại hay Bỏ ảnh trước khi đóng."**: bấm **Xong** hay vuốt màn xuống lúc đó sẽ làm mất các ảnh chờ, nên app không đóng. Bấm **Thử lưu lại** (ổ iPhone đầy thì dọn bớt trước) hoặc **Bỏ ảnh**, rồi mới đóng.
- **"Có ảnh không đọc được nên chưa lưu, chụp lại trang đó."**: một ảnh hỏng không vào hồ sơ; các ảnh khác vẫn lưu bình thường. Xem lại hồ sơ, chụp bổ sung trang còn thiếu.
- Bấm **Xong** mà nút đổi thành vòng quay: app đang đợi các ảnh vừa chụp lưu xong, chờ một chút là màn tự đóng.

## Tên GCN hoặc GT chưa đúng mẫu

Chọn hồ sơ, rồi chọn **Sửa tên…** trong phần xem PDF. Nếu app báo trong lô đã có file trùng tên, chưa có file nào bị đổi. Sửa số seri hoặc xử lý file đó rồi thử lại.

## Không xuất được lô

Hộp thoại nêu rõ lý do. Mở từng hồ sơ có dấu cam hoặc đỏ để xử lý. Nếu đã có lô cùng tên ở thư mục xuất, app hỏi trước khi thay; bản cũ vào Thùng rác.

Từ bản 1.0.22, nếu **Xuất lô** hoặc **Tải lên Drive** báo một trang không đọc được, chọn **Mở trang lỗi**. Ví dụ, với trang 2 của `AB 100002-GT.pdf`, app mở tab **GT** của hồ sơ **AB 100002**. Chọn **Quét lại trang 2**, rồi bấm **Quét lại** và quét riêng trang vừa báo. Sau khi sửa các trang hỏng, chọn lại **Xuất lô** hoặc **Tải lên Drive**.

Nếu đang gõ số seri ở hồ sơ khác, chọn **Đóng** để tiếp tục sửa hoặc **Bỏ nháp và mở hồ sơ** để chuyển sang trang lỗi. Nếu bạn bắt đầu tìm hồ sơ khác hoặc gõ nháp mới trong lúc app kiểm tra lại trang, app giữ phần bạn vừa nhập. Bạn có thể bấm xuất lại khi sẵn sàng.

Nếu thông báo là **Chưa ghi được** một PDF hay file ZIP của lô, hoặc **Bộ nhớ đã đầy**, trang quét không có vấn đề, nên không cần quét lại. App không thay file đã xuất trước đó. Giải phóng chỗ trống hoặc kiểm tra quyền ghi của thư mục xuất, rồi chọn lại **Xuất ngày**, **Xuất lô** hoặc **Tải lên Drive**.

Nếu **Xuất ngày** báo một file của lô đã nhập hoặc đã mở không còn là PDF đọc được, file đó đã mất, đã đổi nội dung hoặc cần mật khẩu. App không xuất cả ngày, và bản xuất trước vẫn còn nguyên. Mở lại lô, xử lý file đó rồi xuất lại.

## Bản in thẻ to hay nhỏ hơn thẻ thật, hoặc mặt sau in lên trước

- Trong hộp in, để **Tỷ lệ 100 %** và khổ giấy **A4**. Chọn "Vừa khổ giấy" hay đổi tỷ lệ thì thẻ không còn 85,6 × 54 mm. Bản in PDF của app đã đúng cỡ; nếu mở file đó bằng Xem trước rồi in, cũng giữ 100 %.
- Thẻ căn cước đặt trên trang GCN hay hiện trên màn hình điện thoại: app cắt theo tấm thẻ khi đọc được chữ của căn cước trên đó (thẻ quá nhỏ, mờ, lóa thì không). Thẻ nằm trong một tấm ảnh trên Zalo thường chưa nhận ra: bấm **Cắt lại** kéo bốn góc.
- Thẻ chỉ in cỡ thật khi trang GT đã được cắt sát mép thẻ. Trang giữ cả khung ảnh (cắt không được) in vừa một tờ A4: bấm **Cắt lại** kéo bốn góc vào mép thẻ rồi in lại.
- Mặt nào in ở trên là theo thứ tự trang. Mặt sau đứng trước thì mở trang đó, bấm **Xuống sau** (⌥⌘→) rồi in lại; trên app iPhone giữ lâu trang đó → **Sắp xếp** → **Trang xuống sau**.
- Máy in báo xong mà không ra giấy: kiểm cáp và giấy của máy in; app chỉ gửi lệnh in cho macOS.

## macOS chặn app trên máy khác

App hiện ký bằng chứng chỉ Apple Development. Trên máy khác, vào **System Settings → Privacy & Security → Open Anyway**. Muốn mở thẳng, cần Developer ID và notarize. Không cần tắt Gatekeeper.

## Không cập nhật được

- Báo không có quyền ghi: chuyển app vào Applications rồi thử lại.
- **iPhone không thấy dòng Cập nhật phần mềm:** app iPhone là bản trước 27.2, chưa có mục này; trên Mac chạy `scripts/update-all.sh --cai-ngay` một lần (iPhone mở khóa, cùng Wi‑Fi). Mục ở Cài đặt › Chung › Cập nhật phần mềm; báo "Ghép iPhone với Mac…" thì ghép ở Cài đặt › Đồng bộ với Mac.
- **iPhone bấm Cập nhật ngay mà quá 10 phút app chưa đóng:** Mac chưa cài được (iPhone khóa màn hình, khác Wi‑Fi, chưa bật Chế độ nhà phát triển); Mac có thông báo nói lý do, chi tiết ở `~/Library/Application Support/SmartDocPhoneInstall/install.log`. Mở khóa iPhone rồi kéo trang Cập nhật phần mềm xuống để bấm lại. "Bá Nin Quét trên Mac là bản cũ": cập nhật app Mac trước. "Mac chưa có bản iPhone để cài": trên Mac chạy `scripts/update-all.sh`.
- **Mac không báo có bản mới:** Cài đặt › Chung › Cập nhật phần mềm › **Kiểm tra…**; báo "Chưa có nguồn cập nhật" thì điền ô Nguồn cập nhật ở Cài đặt › Nâng cao (đường dẫn tới `release/latest.json`).
- Báo gói không hợp lệ: gói bị hỏng hoặc không phải bản do bạn phát hành. App cũ vẫn giữ nguyên.
- Dữ liệu nằm ngoài app nên không bị ảnh hưởng.

## Không tải được lên Drive

- **Chưa có Google Client ID:** nhập ở Cài đặt › Nâng cao › Ứng dụng Google, xem phần Kết nối Google Drive bên dưới.
- **iPhone báo "Bá Nin Quét trên Mac chưa kết nối Google Drive":** iPhone lấy kết nối Google của Mac đã ghép; kết nối trên Mac trước (phần dưới), rồi bấm **Đăng nhập bằng Google** lại trên iPhone. Báo "Không thấy Mac": mở Bá Nin Quét trên Mac, nối cùng Wi-Fi rồi bấm lại.
- **iPhone không lấy được bản đồ từ Mac** (khu Bản đồ › … › Lấy bản đồ từ <Mac>): "Không thấy Mac" là Mac chưa mở Bá Nin Quét hay khác Wi‑Fi. "…là bản cũ, chưa đưa được bản đồ": cập nhật cả hai (Cập nhật phần mềm trên Mac và iPhone). "…chưa tìm thấy thư mục Bá Nin": trên Mac vào Cài đặt › Đồng bộ › Bản đồ cho iPhone, bấm **Chọn…** chọn thư mục Bá Nin (thư mục có `data/`). "Giao diện Bá Nin trên Mac chưa có bản đồ .dgn nào": thêm .dgn vào `data/<địa bàn>/dau_vao/ban_do/<bộ>/` như trang Bản đồ của giao diện web.
- **Không có quyền ghi hoặc không thấy thư mục:** bảng chọn thư mục gốc mở lại kèm lý do; chọn thư mục tài khoản này ghi được (nhờ chủ thư mục cấp quyền sửa nếu cần), app tự tải tiếp. Muốn dùng Gmail khác thì bấm **Đổi Gmail** trong Cài đặt.
- **Không thấy thư mục trong bảng chọn:** thư mục người khác chia sẻ nằm ở **Được chia sẻ với tôi**, không ở **Drive của tôi**. Không tìm được thì mở thư mục trên trang Drive, chép link rồi dán vào ô cuối bảng.
- **Báo khác tài khoản khi chọn thư mục:** phiên Google vừa đổi sang Gmail khác với Gmail hiện trong app. Chưa có gì bị đổi; bấm **Đổi Gmail** để đăng nhập lại đúng Gmail rồi chọn thư mục.
- **Tải lại báo trùng tên khác nội dung:** lô đã tải bằng bản 1.0.14 trở về trước, hoặc lô đã sửa, tạo PDF mới khác file trên Drive. App không ghi đè; hãy xem file nào đúng.
- **iPhone báo "Google từ chối mã đăng nhập (invalid_client: The provided client secret is invalid.)":** secret đang dùng không đúng với Client ID. Thường do ô Cài đặt › thẻ tài khoản trên cùng › Nâng cao trên iPhone còn Client ID / secret dán tay từ trước, secret đã cũ. Từ bản sửa 15/11/2026, Client ID dán tay trùng của Mac thì app tự dùng secret của Mac; client khác thì sửa secret hoặc xóa trống hai ô để dùng kết nối của Mac.
- **Báo "Google từ chối mã đăng nhập (invalid_grant…)":** mã đăng nhập không dùng được (hết hạn, đã dùng, hay bị cắt). Bấm Đăng nhập bằng Google lại; lặp lại thì gửi ảnh câu báo.
- **Cần đăng nhập lại:** quyền đã hết hạn. Nếu lặp lại mỗi 7 ngày, ứng dụng OAuth còn ở trạng thái Testing. Từ 1.0.60, khi phiên hết giữa lúc tải, app tự mở trang đăng nhập và tải tiếp đúng lô đó sau khi bạn đăng nhập xong, không phải bấm lại; Google từ chối lần nữa thì app mới dừng và báo.
- **Mất mạng:** nhấn Thử lại, app đi tiếp từ chỗ dừng và không tạo file trùng.
- **Báo "Chưa có quyền xem Drive" hoặc đăng nhập không thành công vì chưa cho phép:** ở trang đồng ý của Google phải tích ô cho phép app xem và sửa file trên Drive (trang đồng ý ghi tên app khai ở Google Cloud). App cần quyền này để thấy thư mục ngày và thôn do người khác tạo; thiếu nó app sẽ tạo trùng `12/11`.
- **Có hai thư mục `12/11` hay hai thư mục thôn cùng tên:** app dùng thư mục của chính tài khoản đang đăng nhập, không có thì thư mục cũ nhất. Gộp tay trên Drive rồi tải lại; file đã có đúng nội dung được báo "đã có sẵn".
- **File vào nhầm thôn:** lô quét nhớ thôn theo từng lô. Mũi tên cạnh nút Tải lên Drive → bấm đúng tên thôn, rồi tải lại; file ở thư mục cũ không bị xóa.
- **Thông báo tự tải "…: chưa chọn thôn":** lượt tự tải không hỏi thôn. Bấm Tải lên Drive ở lô đó một lần để chọn thôn (app nhớ cho lô), hay đặt tên lô có tên thôn (`15.11.26_TamKieu`).
- **Mac không tự tải lúc 18:00:** xem công tắc ở Cài đặt › Tài khoản. App tắt mà 18:00 không thấy gì: Cài đặt hệ thống › Chung › Mục đăng nhập & tiện ích mở rộng › Cho phép trong nền, mục nền thêm lúc bật công tắc phải đang bật (macOS có thể ghi tên là `sh`). Kiểm việc nền: `launchctl print gui/$(id -u)/com.stephhoang.smartdocscanner.drive-auto`. Tắt rồi bật lại công tắc là ghi lại việc nền.
- **iPhone không tự tải tối qua:** iOS tự chọn lúc chạy nền và có thể bỏ qua một đêm; app bị vuốt tắt, Làm mới ứng dụng trong nền tắt hay Chế độ nguồn điện thấp thì iOS không chạy. Mở app sau 18:00 là app chạy bù ngay. Lô quét iPhone đã gửi lên Mac thì Mac (nếu bật) cũng tải.
- **Tự tải báo trùng tên khác nội dung ở lô đơn:** máy kia (Mac hay iPhone) đã tải bản của nó trước. Không có gì bị ghi đè; xem hai file nếu cần, và chỉ bật tự tải ở một máy.

## Kết nối Google Drive

Làm một lần trong Google Cloud Console:

1. Tạo project, bật **Google Drive API** (từ khi chọn thư mục ngay trong app, không cần **Google Picker API** nữa).
2. Tạo OAuth consent screen loại External, thêm tài khoản của bạn làm test user. Muốn đăng nhập không hết hạn sau 7 ngày thì Publish.
3. Tạo OAuth client loại **Desktop app**.
4. Dán Client ID vào Cài đặt › Nâng cao của app Mac, rồi đăng nhập ở tab Tài khoản. Client secret chỉ cần nhập nếu app báo Google yêu cầu.

iPhone không cần làm lại bước 4: `scripts/update-all.sh` (qua `iphone-install.sh`) chép Client ID của app Mac và secret trong Keychain của Mac vào bản cài iPhone. Lần đầu đọc secret, macOS có thể hỏi cho `security` đọc Keychain: bấm **Luôn cho phép**; secret giữ ở `~/Library/Application Support/SmartDocPhoneInstall/google-client` (chỉ chủ máy đọc được) cho các lượt sau. Không đọc được thì bản cài không có kết nối và iPhone hỏi Mac như dưới. iPhone đã ghép với Mac cũng nhận Client ID cùng secret của Mac qua kênh đồng bộ khi bấm **Đăng nhập bằng Google** (và mỗi lần mở app, sau lượt đồng bộ đầu). Mac đổi client thì iPhone theo và phải đăng nhập lại. Muốn iPhone dùng client riêng thì nhập ở Cài đặt › thẻ tài khoản trên cùng › Nâng cao trên iPhone; ô đó có client khác thì thắng kết nối của Mac. Ô đó dán đúng Client ID của Mac (bản cũ phải dán tay) thì app dùng secret của Mac, không dùng secret gõ tay.

Từ 1.0.92 app xin quyền **xem và sửa file trên Drive** (scope `drive`): tự tìm thư mục ngày và thôn cần thấy cả thư mục người khác tạo. App vẫn chỉ tạo thư mục và tải file mới, không xóa, không ghi đè. Phiên đăng nhập của bản cũ (quyền tối thiểu `drive.file`) được hỏi đăng nhập lại một lần. Thư mục gốc (ví dụ Hồ Sơ Scan) chọn trong bảng chọn thư mục của app: Cài đặt › Tài khoản › **Thư mục gốc** › **Chọn…**, dán được cả link thư mục.

## Trên iPhone, Cắt lại chỉ hiện trang đã cắt, không có nút Về ảnh gốc

Hồ sơ quét đó đã đồng bộ lên Mac, nên iPhone đã bỏ ảnh gốc (ảnh toàn khung) để nhẹ máy; Mac vẫn giữ. Trên iPhone vẫn cắt tiếp được trên trang đang có. Muốn cắt lại từ ảnh toàn khung hay về ảnh gốc: mở hồ sơ trên Mac, nhấn **Cắt lại**; kết quả đồng bộ về iPhone. Hồ sơ vừa chụp, chưa đồng bộ, thì iPhone còn đủ ảnh gốc.

## Lỡ xóa lô trên Mac vì đồng bộ (bản cũ)

App iPhone trước 14/11/2026 xóa lô quét trên iPhone thì Mac xóa theo ở lần đồng bộ sau. Bản mới chỉ xóa ở iPhone, Mac giữ (mục Đồng bộ app iPhone với Mac ở [Bắt đầu nhanh](quick-start.vi.md)); cài lại app iPhone (`scripts/iphone-install.sh`) để lần xóa sau không lan sang Mac.

Lô Mac xóa theo iPhone chưa mất hẳn: app cất cả thư mục lô vào thùng rác đồng bộ, giữ 30 ngày (quá hạn thì app tự dọn lúc mở). Khôi phục trên Mac:

1. Thoát Bá Nin Quét trên Mac (⌘Q).
2. Trong Finder bấm ⇧⌘G, mở `~/Library/Application Support/SmartDocScanner/Batches/.sync-trash/`. Mỗi mục tên `<mốc>-<mã lô>`: mốc là lúc xóa, mã lô là phần sau dấu `-` đầu tiên; tên lô ghi ở dòng `"name"` trong `manifest.json` của mục.
3. Chuyển mục cần lấy về `Batches/` và đổi tên thành `<mã lô>` (bỏ phần `<mốc>-`).
4. Mở lại app: lô hiện lại ở thanh bên.

Cả lô có `manifest.json`, `pages/`, `staging/`, `exports/`. Mục chỉ có `manifest.json` và `pages/` là bản cất hồ sơ lẻ (hồ sơ hay trang bị bỏ khi gộp), không phải cả lô: đừng chuyển về `Batches/`.

## Ở đâu lưu gì

| Dữ liệu | Vị trí |
| --- | --- |
| Lô đang làm | `~/Library/Application Support/SmartDocScanner/Batches` |
| Lô, hồ sơ bỏ đi khi đồng bộ với iPhone (giữ 30 ngày) | `~/Library/Application Support/SmartDocScanner/Batches/.sync-trash` |
| Dữ liệu cũ đã nhập | `~/Library/Application Support/SmartDocScanner/Imported` |
| Lô đã xuất | `~/Documents/SmartDoc` |
| PDF dựng để tải lên Drive | Thư mục `drive-cache` của lô, chỉ tới khi lô có đủ trên Drive; sau đó còn `sent.json` (mã kiểm các file đã gửi, để tải lại không báo trùng) |
| Ảnh gốc iPhone đã bỏ vì Mac giữ (chỉ trên iPhone) | Danh sách tên trong `released-originals.json` của lô |
| Thư mục gốc trên Drive, thôn của từng lô quét, tài khoản | Cài đặt của app |
| Thư mục nhận từ Finder | Thư mục con `Nhận từ iPhone` tại vị trí xuất đã chọn. Mặc định là `~/Documents/SmartDoc/Nhận từ iPhone` |
| Nhật ký chẩn đoán | `~/Library/Logs/SmartDocScanner` |
| Phiên tải lên dở | `~/Library/Application Support/SmartDocScanner/Drive` |
| Quyền đăng nhập Google | Keychain |

Thư mục lô đang làm và dữ liệu đã nhập không vào Time Machine. Hãy giữ bản gốc của dữ liệu cũ.
