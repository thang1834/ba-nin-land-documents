# data/chuan — bộ chuẩn để chấm điểm OCR

`bo_chuan.json`: giá trị đúng của từng hồ sơ (GCN: C, D, E, T, U, Z, AA, AE, AF; mỗi người: H, I, J, K, L) do `scripts/danh_gia_ocr.py` tạo.

- Nguồn tốt nhất: `--tao-chuan-tu-ra-soat <ra_soat.xlsx>` — lấy các dòng người rà soát đã đặt **Đã kiểm** (đã đối chiếu ảnh).
- Nguồn tạm: `--tao-chuan-tu-dot <mã đợt>` — lấy kết quả một đợt OCR; chỉ dùng khi đã tự đối chiếu ảnh. Khóa `_nguon` trong file ghi rõ nguồn.
- Chấm một đợt: `--dot <mã đợt>` → `data/<địa bàn>/dot/<mã đợt>/danh_gia/<mã đợt>.md`.

Mỗi lần người rà soát kiểm xong một đợt, tạo lại bộ chuẩn từ bảng đó để bộ chuẩn lớn dần theo dữ liệu thật của tổ.
Thư mục này chứa dữ liệu cá nhân (tên, số CCCD): đã nằm trong `.gitignore` cùng `data/`, không gửi ra ngoài.
