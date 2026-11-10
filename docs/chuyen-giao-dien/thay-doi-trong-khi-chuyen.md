# Thay đổi thêm vào giao diện Streamlit trong lúc chuyển

Trong lúc chuyển giao diện, hạn chế thêm tính năng vào các trang Streamlit. Nếu buộc phải thêm (PR vào `main` sửa `ui/app.py`, `ui/views/*`, `ui/trang/*` hay phần giao diện của `ui/core/*`), ghi một dòng vào bảng dưới để phiên làm trang đó port sang giao diện mới.

Phiên điều phối gộp `main` vào `claude/giao-dien-moi` định kỳ và bổ sung bảng này theo các PR mới.

| Ngày | PR / commit | Trang | Thay đổi | Phiên phải port | Đã port |
|---|---|---|---|---|---|
| 10/11/2026 | #131 (`0e27c75`) | Tiếp nhận hồ sơ; vỏ | Trang Tiếp nhận làm lại bố cục ba cột theo SmartDoc Scanner, nút mã QR ở góc, kéo dãn cột (`ui/views/10_tiep_nhan.py` đổi ~790 dòng, `ui/core/tiep_nhan.py`); toast kiểu sonner, biểu tượng thanh bên, thanh bên gọn (`ui/app.py`). Đặc tả 04 phần Tiếp nhận viết trước thay đổi này: đọc lại mã ở `335df54` | C5 (Tiếp nhận), C1 (vỏ) | |
| 10/11/2026 | #133 (`335df54`) | Rà soát OCR | GCN đã chuyển quyền → người nhận vào H–N, O/P/Q/R để trống; ô Ngày sinh gõ / dán tự do (`ui/core/ra_soat.py`, `ui/views/3_ra_soat_ocr.py`, lõi `scripts/ocr/validate.py`, `review.py`) | C3 | |
