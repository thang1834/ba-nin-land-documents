# Thử nghiệm (a): điền mẫu Excel báo cáo Bước 5 bằng Rust

Kế hoạch: [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md) GĐ0. Đo ngày 22/11/2026, Windows 11 16 luồng, lúc nhiều phiên khác đang chạy (thời gian chỉ để so với nhau). Không phải bản dùng thật.

## Kết luận: ĐẠT — sửa thẳng XML

| Cách | Kết quả |
|---|---|
| **Sửa thẳng XML** (`src/sua_xml.rs`, quick-xml + zip) | **ĐẠT.** Mẫu thật theo git: **không khác ô nào** so bản Python ở 43, 500 và 3.000 dòng (cộng sheet "Chưa đạt chuẩn" và DoiChieu). Excel thật mở được không báo sửa lỗi, tính ra cùng giá trị mọi ô. |
| **umya-spreadsheet 3.1.1** (`src/qua_umya.rs`) | **KHÔNG ĐẠT.** Chỉ mở rồi lưu đã hỏng: xem mục "umya mất gì". |

Khuyến nghị GĐ3: mở–sửa–lưu file có sẵn (báo cáo Bước 5, báo cáo ngày, sổ theo dõi, bảng rà soát) đều sửa thẳng XML; đọc bằng calamine, tạo file mới hoàn toàn bằng rust_xlsxwriter như kế hoạch. Không dùng umya.

## Cách làm

Chỉ phân tích `sheet1.xml`, `styles.xml`, `workbook.xml` của mẫu; viết lại `<sheetData>` từ dòng 5 của BIEU 01, nối thêm kiểu vào cuối `styles.xml` (mỗi tổ hợp kiểu dòng mẫu + định dạng số + nền vàng một `xf`, không sinh trùng), thêm hai sheet. Mọi phần khác của gói giữ nguyên từng byte, nên thứ Rust không hiểu cũng không mất. Phần khó đã chạy: chép dòng mẫu, dời công thức theo dòng, tô vàng dòng cần bổ sung, danh sách chọn kéo tới dòng cuối (và sửa `$A$56:$A$57`), vùng gộp, định dạng có điều kiện, chiều cao dòng trống có sẵn phía dưới, sao sheet, khóa khung, bỏ `calcChain`.

Phần KHÔNG viết lại ở đây: `validate.ly_do_xem_lai` (lõi GĐ2) — ca thử mang sẵn kết quả của bản Python.

## So với bản Python (`excel_report.write_report`)

So từng ô qua openpyxl: giá trị, kiểu dữ liệu, phông, nền, viền, canh lề, định dạng số, khóa ô; dòng, cột, vùng gộp, danh sách chọn, định dạng có điều kiện, ghi chú, liên kết, ảnh, khung nhìn, in ấn, tên định nghĩa (`so/so_sanh.py`).

Mẫu trắng hiện tại **không có** ghi chú ô, vùng in, tiêu đề lặp, ảnh, đầu / chân trang. Để thử các thứ đó (người dùng có thể gửi mẫu mới) dựng thêm "mẫu khó" có đủ, rồi một bản lưu lại bằng LibreOffice và một bản lưu lại bằng Excel thật (sharedStrings, calcChain, `x14ac`, printerSettings).

| Mẫu | Dòng | Khác so Python (3 sheet) | Excel thật | Cổng kiểm LibreOffice của Bước 5 |
|---|---:|---|---|---|
| Mẫu trắng theo git | 43 + 4 chưa đạt | **0** | mở được, cùng giá trị | cùng kết quả |
| Mẫu trắng | 500 + 50, 3.000 + 300 | **0** | mở được, cùng giá trị | chưa chạy ở cỡ này |
| Mẫu khó | 43 + 4 | 1 (liên kết ô H2 của sheet "Chưa đạt chuẩn") | mở được, cùng giá trị, ghi chú, vùng in, tiêu đề lặp, ảnh | cùng kết quả |
| Mẫu khó lưu bằng Excel | 43 + 4 | 1 (như trên) | như trên | cùng kết quả |
| Mẫu trắng lưu bằng LibreOffice | 43 + 4 | 2 (phông, viền ô tiêu đề cột lý do) | mở được, cùng giá trị | cùng kết quả |

Bộ ca có cả ký tự điều khiển, `=SUM(1)` gõ thành chữ, xuống dòng, biểu tượng, diện tích chữ "12,5", năm sinh dạng số, I = "Chết", CMND 9 số.

Dời công thức: 3.014 công thức (3.000 ngẫu nhiên + 14 của mẫu) × 3 độ dời, **0 khác** với `openpyxl.Translator` (`so/so_cong_thuc.py`).

PDF qua LibreOffice (mẫu trắng 84 trang, mẫu khó 53 trang): số trang bằng nhau. Vài trang lệch điểm ảnh, nhưng **chính LibreOffice dựng không ổn định**: cùng một file dựng 5 lần ra 2 bản (file Python) và 3 bản (file Rust) khác nhau ở ô có xuống dòng, kể cả ở sheet CachNhap mà hai file giống nhau từng byte; phần lớn lượt dựng hai file ra ảnh trùng nhau. So PDF ở cổng GĐ3 phải lấy nhiều lần hoặc so bằng Excel.

### Khác biệt còn lại

| Khác biệt | Sửa được không |
|---|---|
| Sao sheet "Chưa đạt chuẩn" không chép liên kết ô của mẫu (openpyxl có) | Được, nhỏ; mẫu thật không có liên kết |
| Mẫu từng qua LibreOffice: ô tiêu đề cột lý do lấy đúng phông ô BJ2; Python lấy phông mặc định vì openpyxl coi BJ2 là ô gộp | Rust đúng hơn; giữ |
| Rust giữ các phần openpyxl bỏ (`sharedStrings.xml`, `docProps/custom.xml`, thuộc tính `x14ac`) | Giữ |
| `docProps/core.xml` không đổi ngày sửa | Được, vài dòng |
| Chuỗi bắt đầu "=" ở DoiChieu: Python thành công thức, Rust ghi chữ | Rust đúng hơn; giữ |
| Số ghi 16 chữ số có nghĩa như openpyxl (0,1 + 0,2 → 0,3) | Đã làm giống |

### umya mất gì (mở rồi lưu, không sửa)

- **Excel không mở được** file có ảnh do openpyxl ghi (`prstGeom prst=""`): "Open method of Workbooks class failed".
- Câu báo của danh sách chọn bị mã hóa hai lần: người dùng thấy `Ch&#7885;n m&#7897;t gi&#225; tr&#7883;` thay "Chọn một giá trị".
- Mất `showZeros="0"`: công thức trả 0 (AH, AM, BA, BD…) sẽ hiện số 0 trên BIEU 01.
- Mất công thức của danh sách chọn (mẫu lưu bằng LibreOffice, cả 8 vùng), mất dòng tiêu đề lặp khi in (mẫu lưu bằng Excel), mất nhóm cột, mất một phần `dxf` của định dạng có điều kiện, mất tùy chọn in.
- Muốn dùng phải sửa thư viện; sửa XML trực tiếp rẻ hơn.

## Tốc độ (chỉ phần ghi file, mẫu trắng, kèm 10 % dòng chưa đạt)

| Dòng | Python | Rust sửa XML | umya (chỉ BIEU 01) | Nhanh hơn Python | Bộ nhớ Python / XML / umya |
|---:|---:|---:|---:|---:|---|
| 500 | 17,5 s | 0,08 s | 0,78 s | ~230 lần | 94 / 24 / 101 MB |
| 3.000 | 147 s | 0,26 s | 2,3 s | ~560 lần | 204 / 96 / 302 MB |
| 10.000 | 489 s | 0,98 s | 9,0 s | ~500 lần | 505 / 293 / 874 MB |

Phần lớn thời gian Python là `_style_row` chép từng kiểu (phông, viền, nền…) của 62 ô mỗi dòng. Thử chép thẳng `_style` (đổi `_capture_styles` và `_style_row`, khoảng 6 dòng): 500 dòng **17,5 s → 2,0 s, không khác ô nào**. Nên làm ngay ở bản Python, không phải chờ Rust.

## Công cho GĐ3

Ước lượng theo nhịp của thử nghiệm (phần Excel: 1.320 dòng Rust + 400 dòng dùng chung, dựng và chạy đúng trong một buổi):

| Việc | Công |
|---|---|
| Tách `chung/` + `Kieu` + `cong_thuc` thành thư viện "sửa xlsx" có test | 2–3 ngày |
| Bước 5 trọn vẹn (đọc bảng rà soát, ghép JSON, kiểm, sổ, bàn giao; phần ghi BIEU 01 đã có) | 4–6 ngày |
| Báo cáo ngày, Bước 1, Bước 2, bảng rà soát, quy chủ, sổ bàn giao (phần lớn là tạo mới hoặc sửa ô) | 6–9 ngày |
| Bộ so từng ô + cổng 11 phiên Cẩm Lý (dữ liệu thật, trên máy quản trị) | 2–3 ngày |

Tổng phần Excel khoảng **3–4 tuần**, vừa khung 4–5 tuần của GĐ3 (kèm Word). Rủi ro chính không còn ở định dạng mà ở quy tắc nghiệp vụ (GĐ2) và khác biệt cách hiểu file do người dùng sửa bằng Excel.

Chưa thử: dữ liệu thật của các phiên Cẩm Lý, file người dùng sửa dở bằng Excel, Google Sheets xuất xlsx, công thức dùng chung (`t="shared"`) ở dòng mẫu (mẫu hiện tại không có), Excel trên Mac, LibreOffice ARM64.

## Chạy lại

```bash
export CARGO_TARGET_DIR=<thư mục không dấu>
cd rust/thu-nghiem/mau-excel && cargo build --release
bash so/chay.sh <thư mục làm việc> 40                                   # dữ liệu giả, Python, hai cách Rust, so từng ô
python -X utf8 so/so_cong_thuc.py <exe> <mẫu.xlsx> <thư mục tạm>
python -X utf8 so/do_toc_do.py <exe> <thư mục làm việc> 500 3000 10000
python -X utf8 so/mo_that.py excel <chuẩn.xlsx> <thử.xlsx>              # Excel thật (phiên ẩn riêng)
python -X utf8 so/mo_that.py pdf <chuẩn> <thử> <thư mục>                # LibreOffice
```
