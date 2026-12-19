# Đề xuất dọn repo (rà soát 17/12/2026)

Rà soát cấu trúc kho mã để nhìn chuyên nghiệp hơn và tìm script/test thừa cũ.
Người phụ trách đã duyệt xoá cả bốn nhóm A–D ngày 17/12/2026; A–C đã xoá trong đợt này, D (nhánh đã gộp) xoá trên GitHub cùng đợt.

## Hiện trạng (main `f97177c`)

2.691 file theo git: `ba-nin-quet/` 760, `rust/` 721, `ui/` 491, `tests/` 332,
`trung_tam/` 134, `scripts/` 83, `docs/` 60, `vo_app/` 38, `tools/` 23, `.github/` 23.
Cấu trúc gốc đã rõ theo thành phần (máy chủ, giao diện, Rust, app Windows, app quét,
công cụ VBDLIS); không nên đổi tên/di chuyển thư mục lớn vì đường dẫn đã ăn vào
triển khai, máy thợ, CI và tài liệu.

Kiểm tra tham chiếu chéo: gần như mọi `scripts/*.py` đều còn được tài liệu, test
hoặc code khác nhắc tới — không có script mồ côi rõ ràng để xoá ngay. Test cũng vậy:
test cũ (từ 10–11/2026) vẫn canh hành vi đang chạy (Bước 1, Excel, OCR), xoá test
chỉ vì cũ sẽ mất lưới an toàn mà không gọn được bao nhiêu.

## Nhóm đã duyệt xoá (17/12/2026)

| Nhóm | Nội dung | Lý do | Rủi ro |
|---|---|---|---|
| A. Tài liệu lịch sử đợt chuyển giao diện | `docs/chuyen-giao-dien/` trừ `quy-uoc.md` (13 file, đặc tả Streamlit → Vue đã xong 11/2026) | Đợt chuyển đã xong; đặc tả từng trang nay ở `docs/giao-dien.md` | Mất ghi chép lịch sử (git vẫn giữ); phải sửa mục lục `docs/README.md` và chỗ nhắc tới |
| B. Tài liệu phần đã gỡ | `docs/dong-goi.md` (Nuitka, gỡ 24/11/2026), `docs/ke-hoach-tiep-nhan-giai-doan-2.md` (máy chủ LAN 8510, bỏ 16/11/2026) | Tính năng không còn; README đã ghi "Đã gỡ" | Mất lý do gỡ đã ghi trong file; cân nhắc chuyển vào `docs/luu-tru/` thay vì xoá |
| C. Script phân tích một lần | `scripts/ban_do/phan_tich_level_xu_dong.py` (chỉ còn tài liệu phân tích nhắc tới) | Việc phân tích level xứ đồng đã xong, kết quả ở `docs/phan-tich-level-ban-do-viet-yen.md` | Muốn phân tích lại phải lấy từ git |
| D. Nhánh đã gộp | 268 nhánh trên GitHub, phần lớn `claude/*` đã gộp | Danh sách nhánh gọn, đỡ nhầm khi chọn nhánh | Xoá nhánh không khôi phục dễ như file; duyệt theo đợt, giữ nhánh đang mở PR (#1113, #1124) |

## Không đề xuất xoá

- `scripts/da_lam.py`, `chuyen_cau_truc_du_lieu.py`, `don_word.py`, `don_cu.py`:
  cũ nhưng tài liệu vận hành/bảo trì còn nhắc, còn đường chạy tay khi cần.
- Test cũ theo tên bước (`test_stage1.py`…): vẫn chạy trong Kiểm tổng, canh hồi quy.
- `xuat_ban_do_ngam.bat` ở gốc: lối vào đọc bản đồ ngầm của quản trị viên, tài liệu còn hướng dẫn.
- `data/templates/` (gồm `vbdlis/`): mẫu nghiệp vụ đang dùng.

## Đã dọn an toàn trong đợt này (không xoá)

- `CONTRIBUTING.md`: quy ước nhánh/PR/kiểm tra/dữ liệu ở gốc kho.
- `.editorconfig`: thống nhất charset, xuống dòng, thụt lề cho mọi trình soạn thảo.
- `README.md`: cây thư mục bổ sung `tools/`, `.github/` còn thiếu.
