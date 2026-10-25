# Bá Nin Land Documents — quy ước làm việc

## Tài liệu đi cùng code
Mỗi khi sửa code làm thay đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi, **cập nhật tài liệu trong cùng lần sửa**:
- `README.md` — kiến trúc, mô tả từng bước/trang, bảng lỗi thường gặp, số test.
- `HUONG_DAN_SU_DUNG.md` — hướng dẫn cho người vận hành (mô tả trang, nút, phím tắt, lỗi và cách xử lý).
- `ui/core/huong_dan.py` — nội dung trang Hướng dẫn trong giao diện (phải khớp với HUONG_DAN_SU_DUNG.md).
- `--help` của script và docstring đầu file khi thêm/bỏ tham số.
Bỏ nút, phím tắt hay tham số thì xóa luôn chỗ nhắc đến nó trong tài liệu; đừng để tài liệu tả thứ không còn.

## Giao diện đang chạy
- Sửa `ui/core/*.py`, `ui/views/*.py`, `ui/app.py`, `scripts/**` → người dùng chỉ cần F5 (app.py gọi `core/nap_lai`: gỡ module đổi, xóa cache bytecode trang). Sửa `ui/core/runner.py`, `ui/core/nap_lai.py` hay `.streamlit/config.toml` thì phải khởi động lại `chay_giao_dien.bat` — nói rõ trong câu trả lời.

## Kiểm tra
- Chạy `python -X utf8 -m pytest tests/ -q` sau khi sửa; thêm/sửa test đi kèm thay đổi.
- Sau khi sửa code chạy `graphify update .` (xem CLAUDE.md thư mục cha).
