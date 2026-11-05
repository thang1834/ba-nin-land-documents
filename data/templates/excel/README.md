# data/templates/excel — mẫu báo cáo Excel (Bước 5)

Bước 5 dùng `BaoCao_ThuThap_OCR_mau_trang.xlsx` (tên cố định trong `scripts/config.py`, `EXCEL_OCR_TEMPLATE`), có trong kho mã.

Từ 05/11/2026 đây là bản trắng của template `BaoCao_ThuThap_OCR.xlsx` người dùng gửi kèm quy định nhập `cachnhap.txt`: sheet **BIEU 01**
(dòng 1–3 tiêu đề, dòng 4 số thứ tự cột — BI4/BJ4 có công thức của mẫu; dòng 5 chỉ còn công thức + định dạng ở 14 cột Y, AC, AD, AH, AI,
AM, AN, AX, BA, BC, BD, BG, BI, BJ, 534 dòng dữ liệu người dân của file gửi đã bỏ), `TrangThaiXacThucSoGiayTo` (danh sách chọn),
`CachNhap` và ba sheet danh mục `LOAIMUCDICHSUDUNG`, `LOAINGUONGOCCHUYENQUYEN`, `LOAINGUONGOCSUDUNGDAT` giữ nguyên như file gửi; bỏ tên
người soạn trong thuộc tính file. Mẫu 20-10 cũ (Data gốc / Đã quét hoàn chỉnh / Xem lại thông tin / DoiChieu) không còn dùng; báo cáo tự
thêm sheet DoiChieu ở cuối.

Báo cáo thật và mọi `*.xlsx` khác ở đây vẫn bị `.gitignore` loại.

Thay mẫu khác: giữ sheet BIEU 01 / TrangThaiXacThucSoGiayTo / CachNhap, tiêu đề các cột (`excel_report.TIEU_DE`), công thức dòng 5 ở đủ
14 cột trên (cổng kiểm của `scripts/ocr/excel_report.py`), xóa dữ liệu từ dòng 6 và giá trị nhập ở dòng 5, rồi chạy
`test_mau_bao_cao_trang` và `test_write_report_structure`.
