# Bộ tài liệu nghiệp vụ — Bá Nin Land Documents

| Mục | Nội dung |
|---|---|
| Mục đích | Mô tả hệ thống từ phía nghiệp vụ: việc gì, ai làm, theo quy tắc nào. Không thay tài liệu kỹ thuật trong `docs/`. |
| Người đọc | Người dùng chốt yêu cầu, quản trị viên, người mới vào dự án, người viết test chấp nhận. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

## Mục lục

| Số | File | Nội dung | Trạng thái |
|---|---|---|---|
| 01 | [01-tong-quan-du-an.md](01-tong-quan-du-an.md) | Bối cảnh, mục tiêu, phạm vi, các bên liên quan, chỉ số thành công đề xuất, ràng buộc | Đợt 2 — bản nháp |
| 02 | [02-thuat-ngu.md](02-thuat-ngu.md) | Bảng thuật ngữ A–Z: nghĩa và nơi xuất hiện trong hệ | Đợt 2 — bản nháp |
| 03 | [03-vai-tro-phan-quyen.md](03-vai-tro-phan-quyen.md) | Chân dung người dùng, ma trận vai trò × chức năng, quyền theo địa bàn | Đợt 2 — bản nháp |
| 04 | [04-quy-trinh-nghiep-vu.md](04-quy-trinh-nghiep-vu.md) | Năm quy trình chính: sơ đồ Mermaid + bảng bước | Đợt 2 — bản nháp |
| 05 | [05-yeu-cau-chuc-nang.md](05-yeu-cau-chuc-nang.md) | Đặc tả yêu cầu chức năng kiểm được, căn cứ nghiệm thu/viết test | Bản nháp — chờ duyệt |
| 06 | [06-quy-tac-nghiep-vu.md](06-quy-tac-nghiep-vu.md) | Quy tắc nghiệp vụ BR-01…: phát biểu, lý do, nơi thực thi, test kiểm | Đợt 2 — bản nháp |
| 07 | [07-yeu-cau-phi-chuc-nang.md](07-yeu-cau-phi-chuc-nang.md) | Yêu cầu phi chức năng đo được: tốc độ, tải, mất dữ liệu, bảo vệ dữ liệu cá nhân | Bản nháp — chờ duyệt |
| 08 | [08-tu-dien-du-lieu.md](08-tu-dien-du-lieu.md) | Từ điển dữ liệu: thực thể, khóa, trường chính, nơi lưu, trường dữ liệu cá nhân | Bản nháp — chờ duyệt |
| 09 | [09-ma-tran-truy-vet.md](09-ma-tran-truy-vet.md) | Ma trận truy vết FR ↔ trang giao diện, tuyến API, file mã, file test | Bản nháp — chờ duyệt |
| 10 | [10-rui-ro-gia-dinh.md](10-rui-ro-gia-dinh.md) | Rủi ro đang mở, giả định, phụ thuộc bên ngoài, quyết định chờ người dùng | Bản nháp — chờ duyệt |

## Cách đọc

- Đọc 01 → 02 trước; 03, 04, 06 tra theo việc cần.
- Mỗi file mở đầu bằng bảng *Mục đích / Người đọc / Phiên bản / Trạng thái* và kết thúc bằng mục **Cần người dùng xác nhận** — chỗ người viết suy ra từ mã hay tài liệu kỹ thuật mà chưa có câu chốt của người dùng.
- Con số chỉ lấy từ tài liệu hoặc mã đã có. Không thấy số thì ghi "chưa đo".
- Tên trang, nút, ô viết **đúng chữ trên giao diện** (đậm hoặc nghiêng như [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md)).

## Nguồn

| Nguồn | Dùng cho |
|---|---|
| [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) | Trang, nút, luồng làm việc của người vận hành |
| [cac-buoc.md](../cac-buoc.md) | Quy tắc từng bước, quy tắc đọc và trích trường |
| [giao-dien.md](../giao-dien.md) | Hành vi từng trang |
| [kien-truc.md](../kien-truc.md) | Hai luồng, địa bàn / phiên / thôn |
| [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) | Dữ liệu cá nhân, không xóa / không ghi đè, chữ trong ô Excel |
| [may-chu-trung-tam.md](../may-chu-trung-tam.md) | Đăng nhập, quyền, nhật ký, tuyến API |
| [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) | Ràng buộc đã chốt, mô hình đe dọa |
| `trung_tam/xac_thuc.py`, `trung_tam/may_tho.py`, `trung_tam/tiep_nhan.py`, `trung_tam/routers/` | Kiểm quyền thật trong mã |
| `tests/may_chu_trung_tam/test_ma_tran_phan_quyen.py` (PR #797, **chưa gộp** lúc viết) | Bảng khai nhóm quyền của mọi tuyến |

## Cần người dùng xác nhận

- Tên và nội dung các file 05, 07, 08, 09, 10 của đợt 3 (bảng trên ghi tên dự kiến do người viết đặt).
- Bộ tài liệu nghiệp vụ có phải giữ khớp với mã như `docs/*.md` không. Hiện `tests/test_tai_lieu_khop_ma.py` chỉ quét `docs/*.md` (không vào thư mục con), nên cờ script hay số test nhắc trong `docs/nghiep-vu/` **không** được test kiểm.
