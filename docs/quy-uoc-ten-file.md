# Quy ước đặt tên file và file xuất

Chốt 14/12/2026 sau rà soát toàn repo (issue #1041). Quy ước này ghi lại
hiện trạng đang nhất quán và chuẩn cho file xuất; đổi mẫu tên file người
dùng đã quen phải hỏi Walter trước.

## Trong repo

- Không dấu tiếng Việt, không khoảng trắng.
- Python và Rust: `snake_case`. Component Vue: `PascalCase`. TypeScript,
  trang và tài liệu: `kebab-case`.
- Nhánh: `claude/<kebab-case>`; tiêu đề PR/issue tiếng Việt có dấu.
- Script một lần: `build_<yyyy-mm-dd>_<việc>.py`, xong việc chuyển vào
  thư mục lưu trữ theo tháng, không chồng hậu tố `_v2`, `_v3` vô hạn.

## File xuất cho máy đọc (CLI, CSV, nhật ký, sao lưu)

- Không dấu, một kiểu `snake_case` hoặc `kebab-case` trong cùng một luồng.
- Ngày giờ ISO ở cuối tên để sắp xếp theo thời gian:
  `<tên>_<yyyy-mm-dd>_<HHmm>.<đuôi>`. Không xuất file không ngày khi file
  có thể nằm lẫn bản cũ trong thư mục Downloads.
- Tên đợt do người dùng đặt (ví dụ CSV VBDLIS) phải làm sạch khi tạo file:
  bỏ dấu, bỏ ký tự cấm của Windows, khoảng trắng thành `-`, giới hạn độ
  dài; tên hiển thị đầy đủ giữ trong báo cáo/nội dung file. Đã áp dụng cho
  CSV VBDLIS (`clean_batch_name` trong `trung_tam/vbdlis_xuat_du_lieu.py`).

Tên định danh trong mã mới theo [quy-uoc-ten-tieng-anh.md](quy-uoc-ten-tieng-anh.md)
(issue #1045); đổi tên mã cũ làm theo đợt nhỏ — tới 29/12/2026 đợt
198–199 và 201–204 đã gộp vào main, đợt 200 và 205 chưa gộp.

## File xuất cho người đọc (đơn, bảng rà soát theo thôn)

- Tên hiển thị giữ dấu và khoảng trắng, ví dụ
  `<thôn> phân loại đất.xlsx`.
- Header tải xuống luôn mã hóa chuẩn RFC 5987: kèm bản ASCII bỏ dấu đúng
  (không cụt chữ) trong `filename="..."` và tên đầy đủ trong
  `filename*=UTF-8''<percent-encoded>`. Không đặt tên có dấu thẳng vào
  `filename=` không mã hóa — trình duyệt và proxy có thể làm mojibake.
  Tuyến tải file cây tệp địa bàn (`GET /dia-ban/{id}/tep/tai`, hai bản
  Python/Rust) áp dụng mẫu này từ 18/12/2026 (#1041); gói ZIP (gói hồ sơ
  báo cáo, ZIP phần Chia phiên, cả tải bằng vé), xem tệp của một đơn
  inline, tải báo cáo / thông báo, xem PDF hồ sơ sổ theo dõi inline, bộ
  cài app và gói mã / bộ nhị phân Rust máy thợ áp dụng từ 19/12/2026 —
  header dựng chung ở `trung_tam/dau_tep.py` / Rust
  `tep/mod.rs dau_ten_file` (một phần qua `file_response`). Phía web, thiếu
  header thì tên dự phòng phải có đuôi (`tai_ve.bin`), không để file
  không đuôi trong thư mục Downloads.
- Đơn ĐKĐĐ giao in: một PDF gộp tên
  `Don_DKDD_<TDP>_<yyyy-mm-dd>_<HHmm>_<n>_don.pdf`; bản sửa lại thêm
  `_ban2`, `_ban3` thay vì `_v2` không rõ giờ.

## File TDP trên Drive

- Cấu trúc chốt 28/12/2026 (#1675, đã gộp): file chính thức thuộc tài
  khoản kho của hệ thống — một file tổng địa bàn (chỉ đọc) + file TDP
  riêng từng tổ (hệ thống ghi); người khác xem chỉ đọc, quyền sửa theo
  địa bàn và thu hồi cùng quyền xử lý. File cá nhân của Walter chỉ để
  import ở phiên khác, hệ thống không ghi vào đó nữa (#1515).
- Mỗi TDP một file chính duy nhất: `TDP_<Tên>.xlsx`.
- Bản làm việc để thư mục riêng, hậu tố `_lam-<yyyy-mm-dd>`; không dùng
  hậu tố trạng thái rời rạc kiểu `work`, `move`, `print` cạnh bản chính
  để tránh mở nhầm bản.

## Rà soát 20/12/2026

- Đã sửa: Excel nhật ký quản trị `nhat_ky_<yyyy-mm-dd>_<HHmm>.xlsx`
  (trước `dd-mm-yyyy`, cả Python/Rust); CSV tải từ bảng web thêm
  `_<yyyy-mm-dd>_<HHmm>` cuối tên; CSV đối chiếu tiến độ VBDLIS
  (`GET /dia-ban/{id}/vbdlis/tien-do/xuat`, #1080) đổi từ
  `vbdlis-tien-do-<đợt>[-<trạng thái>].csv` thành
  `vbdlis-tien-do-<đợt>[-<trạng thái>]_<yyyy-mm-dd>_<HHmm>.csv` (giờ Việt
  Nam, #1041).
- Đã đổi 21/12/2026 (#1041): tên báo cáo OCR
  `BaoCao_ThuThap_OCR_..._<yyyy-mm-dd>_<HHmm>.xlsx` và thư mục ngày báo
  cáo gom `bao_cao_ocr/<yyyy-mm-dd>/`; bộ đọc (Tiến độ/`day_len`/máy chủ,
  cả Python/Rust) đọc cả tên/thư mục cũ `_<dd-mm-yyyy>_<HHhMM>` /
  `<dd-mm-yyyy>/` nên báo cáo đã xuất không cần đổi tên.
- Giữ nguyên có chủ đích: `BAO_CAO_CONG_VIEC.xlsx` và `ra_soat.xlsx` là
  tên lưu trữ cố định trong cây tệp (không phải bản xuất rời);
  `viec_<id>.zip`/`don_<yyyy-mm-dd>.pdf` đã có định danh/ngày nội dung;
  bộ file đợt VBDLIS của exporter (`du-lieu-<đợt>-Phan-k.csv`,
  `danh-sach-<đợt>.csv`, `khong-xuat-<đợt>.csv`) là tên hợp đồng với
  skill/tool nạp và nằm trong thư mục đợt riêng (mã đợt đã chứa ngày),
  zip extension/skill đã mang `<version>`; file extension tự tải
  (`tien-do-vbdlis-cl-<yyyymmdd>-<HHmm>.csv/.json`,
  `tb-loi-vbdlis-cl-…`, `du-lieu-tb-…`) đã có ngày/giờ sắp xếp được ở
  cuối tên — đổi sang ISO có gạch phải kèm đợt nâng version extension.
