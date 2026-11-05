# Quyết định đã chốt

Người dùng yêu cầu tự quyết và làm liên tục (06/11/2026). Mỗi mục ghi lý do để đổi được về sau.

| Quyết định | Lý do |
| --- | --- |
| Chỉ có app Mac, iPhone làm camera | Người dùng chốt. Không phải cài, ký hay gia hạn app iPhone |
| Dùng Scan Documents, không dùng chế độ webcam | Webcam tối đa 1920×1440 (2,8 MP), GCN hiện tại 9,5 MP |
| Không backend, không Python/OpenCV | Framework Apple đã đủ; luồng tài liệu không cần mạng |
| Chỉ trang 1 GCN cấp tên | Người dùng chốt. Trang nội dung có mã khác |
| Tiền tố một chữ luôn cần xác nhận | Mọi ca đọc sai đều ở nhóm này, số phiếu không tách được |
| Tên chuẩn `<CHỮ> <SỐ>-GCN.pdf` | Theo các lô mới nhất 04–05/11 |
| Đích quét chốt lúc bắt đầu | Đổi lô trong lúc chờ GT không được làm mất bản quét |
| Giữ `NSTextView` ẩn làm bộ nhận | Apple nêu `NSTextView` được hỗ trợ sẵn Continuity Camera |
| Có thư mục nhận từ Finder | Đường dự phòng nếu menu trong app không hiện iPhone |
| Không tự xóa lô theo thời gian | Mất hồ sơ nghiêm trọng hơn giữ thêm vài ngày |
| Xuất đè cần xác nhận, bản cũ vào Thùng rác | Không bao giờ xóa bản xuất cũ mà không có đường khôi phục |
| Nguồn cập nhật mặc định là `release/` trên máy | Không có gì được phát hành lên Internet khi chưa được yêu cầu |
| Ký Apple Development | Đủ cho máy này. Máy khác cần Developer ID, chưa có |
| Xác thực cập nhật bằng Team ID | SHA-256 chỉ phát hiện hỏng, không chứng minh nguồn gốc |
| Tải PDF rời vào thư mục ngày, không tải ZIP | Theo đúng quy ước đang có trên Drive |
| Scope `drive` đầy đủ | `drive.file` không ghi được vào thư mục app không tạo |
| Client OAuth loại iOS + PKCE | Không có client secret trong app |
| Không ghi đè, không xóa trên Drive | Thư mục dùng chung nhiều người |
