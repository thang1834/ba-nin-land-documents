---
name: du-lieu-tool-cam-ly
description: Xử lý data thô xã Cẩm Lý (TBXN + đơn đăng ký đã ký số, PDF) thành file Excel + thư mục TB để nạp tiện ích “VBDLIS Điền Nhanh – Cẩm Lý”.
---

# Data chạy tool – Xã Cẩm Lý

Dùng khi người dùng đưa thư mục **TBXN đã ký** (thông báo xác nhận kết quả đăng ký) và **đơn đăng ký (DDK) đã ký số** của xã Cẩm Lý và nói kiểu “xử lí data”, “tạo data chạy tool”, “chia N tab”.

Đầu ra là data cho tiện ích Chrome **VBDLIS Điền Nhanh – Cẩm Lý** (phím tắt Alt+W):
- **file Excel .xlsx**, mỗi phần 1 file;
- thư mục hồ sơ **TB <số>/** chứa TBXN và DDK.

Không dùng JSON. Không trộn với data xã khác.

Kèm theo skill:
- `scripts/mrz.py`: đọc ngày sinh, giới tính từ CCCD.
- `scripts/json2xlsx.py`: ghi danh sách TB ra file Excel đúng mẫu.

## 0. Thông số Cẩm Lý
- Mã xã: **07519** (QĐ 19/2025/QĐ-TTg). Ô Phường/Xã trên VBDLIS: `7519`.
- Số biên nhận: `KH2959.07519.<tờ>.<thửa>`, lấy tờ/thửa của **thửa đầu** trong TBXN, không có dấu cách.
- Nguồn gốc / thời hạn (tool tự điền nếu Excel để trống):
  - Thửa đất ở (ONT, kể cả ONT+CLN): “có thu tiền”, Lâu dài.
  - Thửa đất NN: “không thu tiền”, năm 2076.
- Ghi địa chỉ đúng như TBXN, dạng “Thôn …, xã Cẩm Lý”. Không tự đoán tên thôn.

## 1. Lấy file
- Thư mục nằm trên máy người dùng: dùng device bridge.
  - `device_list_dir` để liệt kê.
  - `device_stage_files` tối đa 50 file mỗi lần, đường dẫn **chép nguyên** từ kết quả list (tên có dấu dạng NFD thì giữ đúng dạng đó).
- Kiểm từng file:
  - **Đã ký số:** trong file có chuỗi `/ByteRange`.
  - **File hỏng:** PDF trắng (~200 KB, không chữ), hoặc “PDF” thật ra là trang HTML lỗi (vài trăm byte, có “Gateway Time-out”). Báo người dùng để tải lại.
- **Không làm, chỉ báo lại:**
  - TB chưa có đơn đã ký (liệt kê theo thôn để người dùng ký bổ sung);
  - TB không có số (“Số: /TB-UBND” bỏ trống).

## 2. Đọc TBXN
- Dùng `pdftotext -layout`. Nếu không ra chữ thì render ảnh rồi OCR / xem ảnh.
- Lấy ra:
  - số TB;
  - chủ: họ tên, số CCCD, năm sinh, địa chỉ;
  - danh sách thửa: số tờ, số thửa, diện tích, mục đích sử dụng (MĐSD), địa chỉ thửa, nguồn gốc.
- TB 1 thửa đọc khung thửa. TB nhiều thửa đọc bảng “DANH SÁCH”.
- Dòng “(ONT) +” bị xuống dòng thì hay bị đọc nhầm thành CLN → sửa thành `ONT+CLN`.
- Diện tích dùng dấu chấm thập phân (56.5).
- **Chống trùng:**
  - so với data các đợt trước của Cẩm Lý theo số TB, hoặc theo CCCD + bộ thửa;
  - TB trùng thì bỏ và báo lại.

## 3. Ghép đơn đăng ký
- Tên file đơn thường là `HỌ TÊN - <CCCD>.pdf`. Ghép theo CCCD, không có thì theo tên.
- Một người có nhiều đơn (`(2)`, `(ở)`, `(nn)`…): mở đơn, so tờ/thửa để chọn đúng đơn, rồi ghi lại đã chọn đơn nào.

## 4. Ngày sinh, giới tính (từ CCCD kẹp trong đơn)
1. Chạy `python3 scripts/mrz.py "<đơn.pdf>" <CCCD>`. Script OCR dòng MRZ ở mặt sau thẻ bằng tesseract, kiểm chữ số kiểm tra (trọng số 7,3,1) và năm phải khớp số CCCD.
2. Không ra MRZ thì tìm `dd/mm/yyyy` có năm khớp CCCD trong chữ OCR mặt trước. Vẫn không ra thì **xem ảnh thẻ** (phóng to vùng ngày sinh).
3. Đối chiếu với số CCCD:
   - chữ số thứ 4: 0 = Nam 19xx, 1 = Nữ 19xx, 2 = Nam 20xx, 3 = Nữ 20xx;
   - số thứ 5–6 = 2 số cuối năm sinh.
4. Thẻ kẹp trong đơn là của **người khác** (tên hoặc số không khớp TBXN) → không làm TB đó, báo người dùng.
5. CCCD trên TBXN sai, thẻ đúng → nhập theo thẻ, ghi vào Ghi chú.

## 5. File Excel nạp tool
- Trang tính đầu tiên. Mỗi TB gồm:
  - 1 dòng `Người nộp` (thường là chủ 1). Các ô của cả TB ghi ở dòng này: Số biên nhận, Địa chỉ tài sản, Giấy tờ, Ghi chú.
  - các dòng `Chủ 1`, `Chủ 2`…;
  - các dòng `Thửa 1`, `Thửa 2`….
- Cột (đúng tên): `TB | Dòng | Họ tên | Ngày sinh | Năm sinh | Giới tính | Loại giấy tờ | Số giấy tờ | Số tờ | Số thửa | Diện tích | MĐSD | Nguồn gốc | Thời hạn | Địa chỉ | Số biên nhận | Địa chỉ tài sản | Giấy tờ | Ghi chú`.
- Giá trị:
  - Loại giấy tờ: `Căn cước công dân`.
  - Ngày sinh: `dd/mm/yyyy`.
  - Giấy tờ: `Đơn đăng ký; Thông báo xác nhận kết quả đăng ký`.
  - Nguồn gốc / Thời hạn: để trống thì tool tự điền theo mục 0. Chỉ ghi khi TBXN ghi khác chuẩn (đồng thời ghi vào Ghi chú).
- **Mọi ô kiểu chữ** để giữ số 0 đầu CCCD và dấu chấm diện tích.
- Cách ghi: dựng danh sách TB dạng
  `{tb, soBienNhan, diaChiTaiSan, ghiChu, giayTo[], nguoiNop{hoTen,soGiayTo,diaChi}, chu[{hoTen,ngaySinh,namSinh,gioiTinh,loaiGiayTo,soGiayTo,diaChi}], thua[{soTo,soThua,dienTich,mdsd,nguonGoc,thoiHan,diaChi}]}`
  rồi gọi `scripts/json2xlsx.py`:
  - từ dòng lệnh: `python3 scripts/json2xlsx.py ds.json out.xlsx`;
  - hoặc import rồi gọi `write(ds, out)`.
- File mẫu: `mau-du-lieu-cam-ly.xlsx` (dòng mẫu xóa trước khi nạp).

## 6. Chia phần và thư mục hồ sơ
- Người dùng nói “chia N” / “nạp N tab” → chia đúng N phần, cân theo **số thửa**, giữ thứ tự TB. Không tách riêng đất ở (tool tự xử lý thửa ONT).
- Thư mục kết quả trên máy: `…\chay tool <tên đợt>\`. Trong đó:
  - `du-lieu-<tên đợt>-Phan-k.xlsx`;
  - `<tên đợt> - Phan k\TB <số>\KH 2959.07519.<tờ.thửa>-<tờ.thửa>….TBXN.pdf` và `….DDK.pdf` (cùng tên gốc);
  - `danh-sach-<tên đợt>.csv` (utf-8-sig) với các cột TB, Phần, Thôn, Họ tên, CCCD, Ngày sinh, Giới tính, Số thửa, Số biên nhận, File TBXN, File đơn, Ghi chú.
- Đường dẫn đầy đủ trên máy vượt ~225 ký tự → đổi tên thành `KH 2959.07519.<tờ.thửa đầu> (+n thua).TBXN.pdf` (Windows giới hạn 260).
- Đưa lên máy:
  - `device_commit_files` tối đa 50 file mỗi lần;
  - sửa rồi chép lại thì dùng thư mục staged **mới**;
  - stage lại 1–2 file, so md5 để chắc đã lên đúng bản.

## 7. Báo người dùng (tiếng Việt, ngắn)
- Bảng các phần: số TB / số thửa của từng phần.
- Số TB và thửa theo thôn × đất ở / đất NN.
- TB không làm, kèm lý do: không số, chưa có đơn ký, file hỏng, kẹp nhầm CCCD, trùng.
- Các chỗ đã chọn đơn khi một người có nhiều đơn; các cờ trong Ghi chú.
- Đường dẫn thư mục. Cách nạp: mở bảng tool (Alt+W) → Dữ liệu → Mở file… → chọn file Excel của phần tương ứng.
