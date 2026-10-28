# data — dữ liệu dự án

Kho mã chỉ chứa `templates/` (trừ mẫu Excel, xem `templates/excel/README.md`) và các README; mọi thứ khác trong `data/` chứa dữ liệu cá nhân, nằm trong `.gitignore`.

- `templates/`: mẫu Word, mẫu Excel báo cáo, bảng tra TDP / địa chỉ 2 cấp (dùng chung, không sửa).
- `chuan/bo_chuan.json`: bộ chuẩn chấm OCR (xem `chuan/README.md`).
- `cau_hinh.json`: địa bàn đang làm, ghi khi chọn ở thanh bên giao diện.
- `<tỉnh>/<phường>/`: một địa bàn — tạo bằng ô Địa bàn ở thanh bên giao diện; `dau_vao/` là thứ duy nhất tự đặt vào.
- `_he_thong/`: log giao diện, tình trạng toàn trình, pid xuất bản đồ ngầm.

Cấu trúc chi tiết: `docs/kien-truc.md` mục 4.
