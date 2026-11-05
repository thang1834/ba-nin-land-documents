# Bắt đầu nhanh

SmartDoc Scanner chạy trên MacBook. iPhone chỉ làm camera qua tính năng có sẵn của Apple, không cần cài gì lên iPhone.

## Trước khi dùng

- MacBook và iPhone đăng nhập cùng một Apple Account có xác thực hai yếu tố.
- Bật Wi-Fi và Bluetooth trên cả hai máy, để hai máy gần nhau.

## Cài app

Chọn một trong hai cách:

- **Bản cài:** mở file `.dmg`, kéo SmartDocScanner vào Applications.
- **Bản portable:** giải nén file `-portable.zip`, mở app ở bất kỳ thư mục nào.

Trên chính máy đã build, app đã nằm sẵn trong Applications.

## Quét một hồ sơ

1. Mở app. Lô hiện tại tự có tên theo ngày và buổi, ví dụ `6.11.26am`.
2. Nhấn **Quét hồ sơ mới**, chọn quét tài liệu trong menu. Camera mở trên iPhone.
3. Quét **mặt ngoài GCN trước**, rồi các mặt còn lại. Nhấn **Lưu** trên iPhone.
4. Bản quét về Mac, app đọc số seri trên trang 1 rồi đặt tên. Tên hiện sau khi nhấn Lưu, không hiện trong lúc đang chụp.
5. App chuyển sang bước GT. Nhấn **Quét GT**, quét, nhấn **Lưu**. GT tự nhận cùng số seri.
6. Lặp lại với hồ sơ tiếp theo.

## Ý nghĩa trạng thái

| Biểu tượng | Ý nghĩa | Việc cần làm |
| --- | --- | --- |
| Dấu tích xanh | Đã có tên | Không cần làm gì |
| Dấu hỏi cam | App đọc được nhưng chưa chắc | Đối chiếu với GCN, nhấn Xác nhận |
| Tam giác đỏ | Không đọc được trên trang 1 | Nhập số seri, hoặc quét lại |

Hồ sơ có tiền tố một chữ, ví dụ `Q 123456`, luôn cần xác nhận một lần vì nhóm này dễ đọc nhầm.

## Xuất lô

Nhấn **Xuất lô**. App ghi thư mục và ZIP cùng tên lô vào `Documents/SmartDoc`, ví dụ:

```text
6.11.26am/AB 123456-GCN.pdf
6.11.26am/AB 123456-GT.pdf
6.11.26am.zip
```

App không cho xuất khi còn hồ sơ chưa có tên hoặc chưa xác nhận.

## Kiểm tra lô cũ

Kéo ZIP hoặc thư mục vào cửa sổ app. App báo thiếu cặp, tên sai, số trang lạ và đọc lại số seri. File gốc không bị đổi.

## Cập nhật app

Nhấn **Cập nhật app** trên thanh công cụ. Dữ liệu lô không bị ảnh hưởng.
