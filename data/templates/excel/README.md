# data/templates/excel — mẫu báo cáo Excel (Bước 5)

Cần file `BaoCao_ThuThap_OCR_20-10-2026.xlsx` (tên cố định trong `scripts/config.py`, `EXCEL_OCR_TEMPLATE`).

File này **không có trong kho mã**: mẫu đang dùng là báo cáo thật ngày 20-10 nên chứa họ tên, CCCD, địa chỉ (`.gitignore` loại mọi `*.xlsx` ở đây).
Sau khi clone, chép file từ máy đang chạy dự án vào thư mục này. Thiếu file thì Bước 5 không chạy và 3 test báo cáo Excel tự bỏ qua.

Thay mẫu khác: giữ 6 sheet, header, công thức dòng 4 (cổng kiểm của `scripts/ocr/excel_report.py`), rồi chạy `test_write_report_structure`.
