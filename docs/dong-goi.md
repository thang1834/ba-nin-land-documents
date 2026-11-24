# Đóng gói phát cho máy khác — đã gỡ 24/11/2026

`dong_goi/dong_goi.py` (Nuitka biên dịch `scripts/` và `ui/` thành `.pyd`, kèm Python, ra file ZIP `BaNin_<ngày>_<commit>.zip`; các bản một trang `BaNin_RaSoat`, `BaNin_DoiTen`, bản macOS) và mục **Đóng gói** của trang Quản trị đã **gỡ ngày 24/11/2026**, cùng giao diện cục bộ 8501 (`scripts/may_chu_giao_dien.py`, `ui/api/`, `chay_giao_dien.bat` / `.command`, chế độ "Trên máy này").

**Vì sao:** gói chỉ để chạy máy chủ giao diện 8501 trên máy khác. Từ 16/11/2026 mọi trang đã làm được trên máy chủ trung tâm (https://banin.id.vn, giao diện ở `/lam-viec/` — [may-chu-trung-tam.md](may-chu-trung-tam.md), [ban-web.md](ban-web.md)); app Windows Bá Nin từ 0.7.0 chỉ mở bản web ([app-windows.md](app-windows.md)). Người dùng chốt gỡ 8501 ngày 24/11/2026 ([ke-hoach-rust.md](ke-hoach-rust.md) mục 8). Gói một file dựng bằng Rust làm sau ở GĐ6 của kế hoạch Rust.

**Máy mới cần gì bây giờ:** người làm việc chỉ cần trình duyệt (đăng nhập Gmail được cấp quyền) hoặc app Bá Nin. Máy chạy việc nặng (OCR, đọc mã GCN, đọc .dgn bằng MicroStation) là **máy thợ** của quản trị viên, chạy từ mã nguồn ([may-chu-trung-tam.md](may-chu-trung-tam.md), [cai-dat.md](cai-dat.md)).

**Còn lại trong mã:** máy chủ trung tâm vẫn phát gói mã đã phát trước đây cho app cũ tự cập nhật (`trung_tam/goi_ma.py`, `trung_tam/routers/goi_ma.py`, `trung_tam/trien_khai/phat_hanh_goi.py`) — không còn cách dựng gói mới. `ui/web/dist/dau_nguon.txt` (dấu nguồn của bản dựng, `ui/web/dau-nguon.mjs`) nay chỉ để máy chủ trung tâm làm mã bản dựng (báo trang có bản mới).

**Lấy lại cách đóng gói cũ:** toàn bộ mã và tài liệu đóng gói còn trong lịch sử git — commit `783a3b8f` (trước khi gỡ) có `dong_goi/`, `dong_goi/huong_dan/*.md` và bản đầy đủ của tài liệu này.
