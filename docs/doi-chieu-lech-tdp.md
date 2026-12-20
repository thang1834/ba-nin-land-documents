# Đối chiếu lệch Chi tiết ↔ sheet phụ TDP Việt Yên (#1079)

## Vì sao có lệnh này

Từ 20/12/2026, file TDP Mỏ Thổ đổi Chi tiết cột Trạng thái / Ghi chú / In lại từ lookup sang
giá trị cố định đồng bộ từ sheet phụ Đất ở / Đất NN để hết lag cuộn (chỉ còn cột Thông tin chủ
là ArrayFormula tra sheet Quy chủ). Hệ quả: sửa một bên không còn tự sang bên kia. Báo cáo ngày
20/12/2026 thấy 60 ô lệch giữa Chi tiết và sheet phụ (Trạng thái 26, In lại 11, Ghi chú 5,
Thông tin chủ tĩnh 18). Lệnh dưới đây bắt đúng dạng lệch đó trước khi in đơn / làm báo cáo,
theo khóa tờ_thửa, phân loại theo cột và sheet nguồn (loại đất). Chỉ đọc file .xlsx tại máy:
không ghi CSDL, không ghi sheet, không gọi Drive, không tự sửa ô nào — người quản trị tự quyết
sửa bên nào rồi chạy lại để xác nhận hết lệch. Khác kiểm tra khô trước import ở
[nhap-tdp-thiet-son.md](nhap-tdp-thiet-son.md): lệnh đó kiểm khuôn file và coi ô lookup gõ trực
tiếp là lỗi, lệnh này so giá trị hai bên cho file đã vận hành với cột cố định kiểu Mỏ Thổ
(chạy trên TDP còn lookup vẫn được: ô công thức so bằng giá trị đã lưu trong file).

## Chạy `scripts/doi_chieu_lech_tdp.py`

```powershell
python -X utf8 scripts/doi_chieu_lech_tdp.py TDP_Mo_Tho.xlsx --csv lech.csv --bao-cao lech.json
```

- Tham số vị trí: file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức).
- `--csv <đường dẫn>`: ghi danh sách ô lệch đầy đủ (mã tờ-thửa, cột, sheet nguồn, mã loại đất,
  giá trị hai bên, dạng tĩnh/công thức, số dòng hai bên) dạng utf-8-sig cho Excel mở đúng
  tiếng Việt. Màn hình chỉ in tối đa 200 dòng lệch đầu.
- `--bao-cao <đường dẫn>`: ghi báo cáo đầy đủ dạng JSON (ô lệch + lỗi cấu trúc + cảnh báo +
  thống kê phân loại theo cột, theo sheet nguồn, theo cột × sheet).
- `--an-gia-tri`: che giá trị ô lệch (tên chủ, ghi chú) trong mọi đầu ra, chỉ còn mã tờ-thửa +
  cột + số đếm, để dán vào issue/PR. Không có cờ này, báo cáo chứa giá trị thật để sửa tay —
  chỉ giữ tại máy, không dán công khai.

Mã thoát: 0 = không lệch và không lỗi cấu trúc; 1 = có ô lệch hoặc lỗi cấu trúc; 2 = không đọc
được file. Cột dò theo tiêu đề dòng 2, không ghim chữ cái (Mỏ Thổ Trạng thái/Ghi chú/In lại là
C/O/P, TDP khác In lại là Q). Bốn cột đối chiếu: Trạng thái, Ghi chú, In lại, Thông tin chủ.
So sánh sau chuẩn hoá NFC và cắt khoảng trắng đầu/cuối, phân biệt hoa/thường (`Đã in` lệch
`đã in` vì danh mục viết thường).

## Đọc kết quả

- **LỆCH**: một ô khác giá trị giữa Chi tiết và sheet nguồn của cùng thửa, kèm giá trị hai bên,
  dạng ô (tĩnh/công thức) và số dòng để mở sheet sửa tay. Tổng kết đầu báo cáo đếm theo cột và
  theo sheet nguồn để biết lệch dồn ở đâu.
- **LỖI CẤU TRÚC**: thiếu sheet/cột, mã tờ-thửa trùng trong một sheet hoặc giữa Đất ở / Đất NN,
  thửa thiếu ở Chi tiết, thửa thừa ở Chi tiết, dòng hỏng khóa (thiếu một nửa khóa, tờ/thửa
  không phải số nguyên). Dòng/thửa lỗi bị loại khỏi phần so giá trị, không làm lệnh crash.
  Dòng ngăn mục và dòng trống được bỏ qua, có đếm trong thống kê.
- **CẢNH BÁO `khong_doc_duoc_gia_tri`**: ô công thức chưa có giá trị lưu trong file (file chưa
  từng được Excel/Google Sheets tính) nên chưa kết luận lệch/khớp được. Mở file bằng
  Excel/Google Sheets cho tính lại rồi tải bản tươi và chạy lại.
- **CẢNH BÁO `chu_tinh`**: Thông tin chủ ở Chi tiết là giá trị tĩnh trong khi các dòng khác
  dùng công thức tra Quy chủ, hiện khớp sheet nguồn nhưng quy chủ sau sẽ không tự cập nhật
  (dạng 18 ô chủ tĩnh ở Mỏ Thổ ngày 20/12/2026). TDP mà cột chủ Chi tiết tĩnh toàn bộ thì
  không cảnh báo này.

Lõi ở `trung_tam/doi_chieu_lech_tdp.py`, kiểm bằng `tests/test_doi_chieu_lech_tdp.py` (6 test)
trên fixture tổng hợp bố cục Mỏ Thổ, không dữ liệu thật. Chưa chạy trên file Mỏ Thổ thật —
lần chạy đầu trên bản tải tươi từ Drive cần người quản trị đối chiếu số ô lệch với báo cáo
ngày 20/12/2026 (60 ô) rồi mới tin làm cổng trước in đơn.
