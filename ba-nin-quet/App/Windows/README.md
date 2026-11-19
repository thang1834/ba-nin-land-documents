# Bá Nin Quét cho Windows x64

Bản chuyển từ Mac 1.0.26 (đã đóng băng). Mã sản phẩm Windows nằm trọn trong thư mục này; không đụng tới `App/macOS` hay `Packages/SmartDocCore`.

## Bộ công cụ

- .NET 10 SDK, C#. `SmartDoc.Core` (net10.0, không phụ thuộc Windows) và `SmartDoc.App` (WPF, `net10.0-windows10.0.19041.0`).
- `EnableWindowsTargeting=true` trong `Directory.Build.props`: biên dịch và publish được trên macOS, nhưng WPF, camera, xem PDF chỉ chạy được trên Windows.
- Gói: PDFsharp 6.2.2 (ghép, đọc, tách PDF), `System.Security.Cryptography.Pkcs` ghim 10.0.13 (GHSA-2fmv-rv2c-59x7). Xem PDF bằng `Windows.Data.Pdf`; camera bằng `Windows.Media.Capture` + `MediaFrameReader` (chạy không cần MSIX); ảnh PNG/HEIC/TIFF qua WIC.
- Không dùng `Windows.Media.Ocr` (chỉ hỗ trợ app có danh tính gói MSIX). Đọc seri qua bộ đọc offline ngoài tiến trình, xem mục OCR.

## Điểm vào và lệnh

- Giải pháp: `SmartDocWindows.slnx`. App: `SmartDoc.App/SmartDoc.App.csproj`, `App.xaml` → `MainWindow.xaml`.
- Test lõi (chạy được trên Mac và Windows):

      dotnet test App/Windows/SmartDoc.Core.Tests/SmartDoc.Core.Tests.csproj

- Publish một file tự chứa:

      dotnet publish App/Windows/SmartDoc.App/SmartDoc.App.csproj -c Release -r win-x64 -o App/Windows/publish/win-x64

  Ra `publish/win-x64/BaNinQuet.exe` (~160 MB, chưa ký nên SmartScreen sẽ hỏi). Codex ghim runtime 10.0.13 khi đóng gói.

## Bố cục chạy

    BaNinQuet.exe
    ocr/
      tesseract.exe        ← bộ đọc offline do Codex cung cấp, cùng các DLL phụ thuộc
      tessdata/
        eng.traineddata
        vie.traineddata

- Dữ liệu: `%LOCALAPPDATA%\SmartDocScanner\{batches,library,settings.json}`.
- Thư mục xuất mặc định `Documents\SmartDoc`; thư mục nhận là `<thư mục xuất>\Nhận file`, quét mỗi 0,8 s, chỉ xóa file sau khi lưu xong và đúng bản đã lưu.
- Lô từ app Android (giai đoạn 5, tải lên Google Drive `<gốc>/<d/m>/<thôn>/`): dùng nút **Nhập dữ liệu cũ** trên thư mục ngày đã đồng bộ bằng Google Drive cho máy tính, không trỏ thư mục Nhận file vào Drive (Nhận file xóa file đã nhận). Xem `App/Android/README.md`.
- Một phiên bản chạy mỗi người dùng (mutex `Local\SmartDocScanner.SingleInstance`); bản thứ hai báo rồi thoát.

## OCR (`SmartDoc.Core/TesseractOcr.cs`, `SerialPolicy.cs`, `SmartDoc.App/SerialOcr.cs`)

- Tiến trình `ocr\tesseract.exe`, thư mục làm việc là chính `ocr\`, tham số cố định `stdin stdout --tessdata-dir tessdata -l eng+vie --psm 11`. PNG đi qua stdin rồi đóng stdin, không shell, không cửa sổ, quá 40 s thì diệt cả cây tiến trình. Không có file tạm nào, nên đường dẫn có dấu của người dùng không đi qua dòng lệnh.
- Mỗi lần đọc chạy ba biến thể PNG của trang đầu GCN theo độ xoay đang xem: như đang xem, lộn ngược 180°, kênh đỏ (cạnh dài 3400 px). Mỗi biến thể góp tối đa một phiếu.
- Quy tắc gợi ý, chỉ gợi ý: không bao giờ tự đặt tên (`SerialStatus.Auto` không xảy ra trên Windows). Một ứng viên dẫn đầu rõ → `Suggested`, người dùng đối chiếu rồi bấm Xác nhận. Hai ứng viên ngang phiếu, trang nội dung (≥ 2 dấu hiệu `thửa đất`, `tờ bản đồ`, `diện tích`…), hay không đọc được → `Missing`, nhập tay. Thiếu thư mục `ocr` → mọi hồ sơ `Missing` và có dòng báo ở chân cửa sổ.
- Khác Mac: mẫu bìa dọc (số seri ở chân trái, có chữ thửa đất trên bìa) trên Mac nhận bằng bố cục qua Vision; ở đây không có vị trí chữ nên bìa đó rơi vào `Missing` và cần nhập tay.

## Giao diện (`SmartDoc.App`)

- `Theme.xaml` là bộ giao diện dùng chung, gộp vào `App.xaml`: một màu nhấn xanh, mặt phẳng dịu, góc bo 6–8 px, icon vector dạng `Geometry` (không dùng font ký hiệu), nút `IconButton` (`Icon` + `Text`), ô nhập, combo, danh sách, nút phân đoạn GCN/GT, thanh cuộn mảnh.
- `MainWindow.xaml`: thanh lệnh (lô, dữ liệu cũ, xuất), thanh bước bắt đầu hồ sơ với nút nhấn duy nhất "Chụp bằng camera", thanh điều hướng ngày nền nhạt bên trái, danh sách hồ sơ với hai cột GCN/GT thẳng hàng, khung xem trang có bóng và pager. Cột kéo được; tối thiểu 1024×640.
- Phím: Ctrl+F tìm, Ctrl+N lô mới, Ctrl+K camera, Ctrl+I file, Ctrl+O mở thư mục, Ctrl+E xuất, Ctrl+R xoay, Ctrl+Enter xác nhận seri, ←/→ lật trang, Esc xóa tìm.
- Số seri: hồ sơ chưa có tên luôn thấy ô nhập + "Xác nhận"; hồ sơ đã xác nhận hiện dòng gọn chỉ đọc, bút chì mở ô sửa (Enter hoặc "Lưu" để lưu, Esc hoặc "Hủy" để giữ số cũ). Xóa trang / xóa hồ sơ nằm trong menu "Khác", vẫn hỏi lại trước khi xóa.
- Dấu app cạnh tiêu đề vẽ bằng vector cùng hình với logo (chữ T trắng trong ô đen bo góc, logo Bá Nin); `Assets/SmartDoc.ico` (do `scripts/make-icon.py` vẽ cùng icon Mac) gắn vào exe qua `ApplicationIcon` cho taskbar và thanh tiêu đề khi dựng từ mã nguồn, còn bản phát hành dựng lại `.ico` từ icon Mac trong `scripts/windows/build.py`. `IconButton` đặt tên truy cập theo nhãn, nút chỉ có icon lấy theo ToolTip, đổi theo khi nhãn đổi.
- `CameraWindow.xaml`: chọn camera rõ ràng; không có thiết bị thì khung giữa nói rõ lý do và việc tiếp theo. `RepairWindow.xaml`: bảng tên hiện tại → tên mới.

## Những gì đã kiểm trên Mac

- `dotnet test`: toàn bộ lõi, gồm cả Tesseract thật qua stdin trên ảnh dựng sẵn trong `SmartDoc.Core.Tests/Fixtures` (chữ giả, số giả `AB 12345678`); thiếu Tesseract trên máy thì các test đó trả về sớm.
- `dotnet build` và `dotnet publish` của app WPF.

## Chưa kiểm được trên Mac, cần Windows x64

- Giao diện WPF, kéo thả, hộp chọn thư mục, Thùng rác (`SHFileOperationW`), xem PDF, camera USB (chọn thiết bị rõ ràng, nhớ lần sau), đọc seri với `tesseract.exe` thật, HEIC (cần codec Microsoft Store).
