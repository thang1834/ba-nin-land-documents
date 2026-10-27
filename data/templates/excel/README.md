# data/templates/excel — mẫu báo cáo Excel (Bước 5)

Bước 5 dùng `BaoCao_ThuThap_OCR_mau_trang.xlsx` (tên cố định trong `scripts/config.py`, `EXCEL_OCR_TEMPLATE`), có trong kho mã.

Đây là bản trắng (28/10/2026) của báo cáo thật ngày 20-10: ba sheet dữ liệu (Data gốc, Đã quét hoàn chỉnh, Xem lại thông tin) chỉ còn
dòng 1–3 tiêu đề và dòng 4 công thức + định dạng; DoiChieu chỉ còn tiêu đề, dòng 5 header và định dạng dòng 6; CachNhap,
TrangThaiXacThucSoGiayTo giữ nguyên như mẫu cấp trên. Báo cáo xuất từ bản trắng giống hệt báo cáo xuất từ bản thật (đã so từng ô).

Báo cáo thật `BaoCao_ThuThap_OCR_20-10-2026.xlsx` (họ tên, CCCD, địa chỉ) và mọi `*.xlsx` khác ở đây vẫn bị `.gitignore` loại.

Thay mẫu khác: giữ 6 sheet, header, công thức dòng 4 (cổng kiểm của `scripts/ocr/excel_report.py`), xóa dữ liệu thu thập từ dòng 5
(DoiChieu từ dòng 7), rồi chạy `test_mau_bao_cao_trang` và `test_write_report_structure`.
