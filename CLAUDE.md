# Bá Nin Land Documents — quy ước làm việc

## Tài liệu đi cùng code
Mỗi khi sửa code làm thay đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi, **cập nhật tài liệu trong cùng lần sửa**:
- `README.md` — phần cốt lõi: kiến trúc vài dòng, cài đặt / chạy nhanh, bảng trạng thái, số test, mục lục `docs/`.
- `docs/` — tài liệu kỹ thuật chi tiết, sửa đúng file tương ứng: `kien-truc.md` (luồng xử lý, cây thư mục, cấu hình `config.py`, bảng thành phần), `cac-buoc.md` (tham số và quy tắc từng bước, báo cáo ngày, chấm điểm OCR, đọc bản đồ DGN), `giao-dien.md` (từng trang, thanh bên, chế độ kho trên giao diện), `kho-drive.md` (kho Google Drive + Sheets), `loi-thuong-gap.md` (bảng lỗi và thông báo), `bao-mat-luu-tru.md`, `bao-tri.md` (quy ước sửa code, mốc quyết định).
- `docs/HUONG_DAN_SU_DUNG.md` — hướng dẫn cho người vận hành (mô tả trang, nút, phím tắt, lỗi và cách xử lý).
- `ui/core/huong_dan.py` — nội dung trang Hướng dẫn trong giao diện (phải khớp với docs/HUONG_DAN_SU_DUNG.md).
- `--help` của script và docstring đầu file khi thêm/bỏ tham số.
Bỏ nút, phím tắt hay tham số thì xóa luôn chỗ nhắc đến nó trong tài liệu; đừng để tài liệu tả thứ không còn.

## Giao diện đang chạy
- Sửa `ui/core/*.py`, `ui/views/*.py`, `ui/app.py`, `scripts/**` → người dùng chỉ cần F5 (app.py gọi `core/nap_lai`: gỡ module đổi, xóa cache bytecode trang). Sửa `ui/core/runner.py`, `ui/core/nap_lai.py`, `ui/core/so_nen.py`, `scripts/quy_chu.py`, `scripts/kho/loi.py`, `ui/api/vo_nap_lai.py` (giữ một bản suốt tiến trình, `nap_lai.BO_QUA`) hay `.streamlit/config.toml` thì phải khởi động lại `chay_giao_dien.bat` — nói rõ trong câu trả lời. Máy chủ giao diện mới cũng vậy, thêm: đổi thuộc tính khởi tạo của dịch vụ được giữ qua nạp lại (`ui/api/dich_vu.py`: JobService, LocalTaskService, KhoFacade, ConfigStore, Khoa*) hay sửa `ui/api/khoi_dong.py`, `scripts/may_chu_giao_dien.py` thì khởi động lại.

## Kiểm tra
- Chạy `python -X utf8 -m pytest tests/ -q` sau khi sửa; thêm/sửa test đi kèm thay đổi.
- Sau khi sửa code chạy `graphify update .` (xem CLAUDE.md thư mục cha).
