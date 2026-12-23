# Checklist đọc lại .dgn — nhầm số thửa Việt Yên (#1115)

Rà soát 16/12/2026 trên 313 tờ / 97.071 đa giác Việt Yên tìm 48 mẫu gán sai chắc chắn
(đa giác `so_thua` không có trong `phan_loai_thua` nhưng một số trong `so_khac` có và diện tích khớp):
Hồng Thái 8, Minh Đức 9, Bích Động 31 — nằm trên 21 tờ dưới đây. Riêng Bích Động tờ 100
(`dc100-19.dgn`) hỏng nặng hơn: 183/194 đa giác cùng `so_thua=19` (14 trong 48 mẫu nằm ở tờ này),
nên tờ 100 phải đọc lại toàn bộ chứ không chỉ sửa 14 mẫu liệt kê.

## Quy trình (máy quản trị, không sửa tay CSDL)

1. **Dry-run trước** để lấy checklist hiện tại của máy (chỉ đọc file máy quản trị, không cần
   `--may-chu`/phiên đăng nhập, không đẩy, không sửa CSDL; còn mẫu/tờ lỗi thì mã thoát 1):

   ```powershell
   python -X utf8 -m trung_tam.day_len bac_ninh/viet_yen --kiem-nham-so-thua --xuat-csv checklist-nham-so-thua-1115.csv
   ```

   `--xuat-csv <file>` (chỉ dùng cùng `--kiem-nham-so-thua`, 20/12/2026) ghi thêm checklist
   ra file CSV để mở Excel lọc theo tờ mà đọc lại (ghi đè file cũ, tạo thư mục cha nếu chưa
   có; utf-8-sig + CRLF nên Excel Windows mở đúng tiếng Việt; mã thoát vẫn theo dry-run —
   còn mẫu/tờ lỗi 1, sạch 0 và file chỉ còn dòng tiêu đề; không ghi được file thì mã thoát 1).
   Bỏ `--xuat-csv` thì lệnh chỉ in ra màn hình như trước, không ghi file nào. Cột CSV:
   *Địa bàn, Bộ bản đồ, Tờ hiện, Tờ trong bộ, Nguồn .dgn, Loại cảnh báo* (Mẫu nghi nhầm số
   thửa / Tờ mang lỗi / Không đối chiếu được), *Thửa đang gán, Số khớp phân loại, Mã tờ-thửa
   đang gán, Mã tờ-thửa khớp phân loại, Diện tích đối chiếu (m²), Số mẫu gộp, Cảnh báo,
   Lỗi tờ, Hành động đọc lại* và hai cột trống *Đã đọc lại (điền tay), Ghi chú kiểm tra
   (điền tay)* để tick/ghi khi đọc lại xong từng tờ. Dòng trùng hệt nhau gộp một dòng, cột
   *Số mẫu gộp* đếm đủ (tổng cột này ở các dòng mẫu = số mẫu dry-run báo); thứ tự dòng ổn
   định theo tờ/bộ/thửa. Tờ mang lỗi mà không mẫu nào khớp (kiểu Bích Động tờ 100) vẫn có
   một dòng riêng *Tờ mang lỗi* — hành động là đọc lại toàn bộ tờ. CSV chỉ có ở bản Python:
   dry-run này vốn chỉ đọc file của máy quản trị và bản Rust `day-len` đã nhường
   `--kiem-nham-so-thua` cho Python (mã 75), nên không có bản Rust của CSV để giữ parity —
   tiêu chí hậu kiểm hai bản vẫn khóa nhau như mục Ghi chú tiêu chí dưới.

   Đối chiếu với bảng 48 mẫu dưới: mẫu nào dry-run không còn báo (đã đọc lại ở lượt trước,
   phân loại đã đổi…) thì ghi lại lý do cạnh ô tích, không đọc lại thừa.
2. **Đọc lại .dgn** từng tờ trong checklist ở trang Quản trị → Bộ bản đồ (guard chọn số theo
   diện tích #1114 + hậu kiểm tờ trùng số đa số #1120 đã có trong bản đọc hiện tại). Tờ nào
   đọc lại vẫn mang `loi` hoặc dry-run vẫn báo mẫu thì dừng ở tờ đó, ghi nguyên văn lỗi/mẫu
   còn lại vào issue #1115 — không sửa tay JSON tờ, không sửa tay CSDL.
3. **Dry-run lại** cùng lệnh trên, thêm `--so-sanh-csv checklist-nham-so-thua-1115.csv`
   (file checklist lượt trước — muốn xuất bản mới cùng lượt thì `--xuat-csv` ghi file khác,
   đừng ghi đè file đang so) để máy in đối chiếu trước–sau: đã hết / còn / mới phát sinh
   theo trọng số *Số mẫu gộp*, hai cột điền tay không tính vào so sánh; kỳ vọng đã hết đúng
   phần đã đọc lại, mới phát sinh xử như mẫu gốc; sạch hẳn
   (mã thoát 0, không tờ lớp chính nào mang lỗi) mới sang bước đẩy. Còn mẫu ngoài 48 mẫu
   gốc thì cũng xử như trên — checklist là sàn, dry-run là số hiện tại.
4. **Đẩy thật** bằng `day_len` như thường lệ; hậu kiểm máy chủ `canh_bao_nham_so_thua` trong
   trả lời import + dòng in của `day_len` phải về 0 (hoặc chỉ còn mẫu đã ghi lý do ở bước 2).
   Lệch với dry-run bước 3 thì báo lại kèm nguyên văn hai kết quả, không đẩy lại mù.
5. Tích ô từng tờ dưới đây kèm ngày/giờ đọc lại + kết quả dry-run sau đó; đủ 21 tờ và hậu
   kiểm máy chủ 0 thì mới đóng phần việc máy quản trị của #1115.

## 48 mẫu theo tờ (16/12/2026)

Cột *Đang gán sai → số đúng* là `so_thua` hiện tại → số trong `so_khac` khớp phân loại + diện tích.

- [ ] **Hồng Thái tờ 27** (tờ 3 cấp 345, nguồn `DC27-345.DGN`): 3 mẫu
  - 246 → 249 (473.5 m², CLN)
  - 419 → 475 (117.5 m²)
  - 308 → 346 (156.2 m²)

- [ ] **Hồng Thái tờ 32** (tờ 3 cấp 350, nguồn `DC32-350.DGN`): 3 mẫu
  - 303 → 1105 (178.4 m², ONT)
  - 1191 → 355 (237.8 m², ONT)
  - 4 → 48 (105.5 m²)

- [ ] **Hồng Thái tờ 40** (tờ 3 cấp 358, nguồn `DC40-358.DGN`): 1 mẫu
  - 158 → 163 (428.2 m², ONT)

- [ ] **Hồng Thái tờ 41** (tờ 3 cấp 359, nguồn `DC41-359.DGN`): 1 mẫu
  - 191 → 210 (124.4 m²)

- [ ] **Minh Đức tờ 6** (tờ 3 cấp 236, nguồn `DC 6-236.dgn`): 1 mẫu
  - 89 → 69 (635.9 m², ONT)

- [ ] **Minh Đức tờ 22** (tờ 3 cấp 252, nguồn `DC 22-252.dgn`): 1 mẫu
  - 558 → 561 (1393.8 m², ODT+CLN)

- [ ] **Minh Đức tờ 32** (tờ 3 cấp 262, nguồn `DC 32-262.dgn`): 1 mẫu
  - 271 → 272 (370.1 m², LUC)

- [ ] **Minh Đức tờ 34** (tờ 3 cấp 264, nguồn `DC 34-264.dgn`): 1 mẫu
  - 111 → 119 (849.2 m², ONT)

- [ ] **Minh Đức tờ 38** (tờ 3 cấp 268, nguồn `DC 38-268.dgn`): 1 mẫu
  - 442 → 289 (2054.6 m², ONT+CLN)

- [ ] **Minh Đức tờ 45** (tờ 3 cấp 275, nguồn `DC 45-275.dgn`): 1 mẫu
  - 83 → 369 (175.0 m², ONT+CLN)

- [ ] **Minh Đức tờ 48** (tờ 3 cấp 278, nguồn `DC 48-278.dgn`): 1 mẫu
  - 0 → 276 (212.0 m², ONT)

- [ ] **Minh Đức tờ 49** (tờ 3 cấp 279, nguồn `DC 49-279.dgn`): 1 mẫu
  - 509 → 204 (1413.8 m², ONT)

- [ ] **Minh Đức tờ 53** (tờ 3 cấp 283, nguồn `DC 53-283.dgn`): 1 mẫu
  - 317 → 329 (475.6 m², ONT)

- [ ] **Bích Động tờ 99** (tờ 3 cấp 99, nguồn `dc99-18.dgn`): 1 mẫu
  - 1 → 12 (607.4 m², ODT)

- [ ] **Bích Động tờ 100** (tờ 3 cấp 100, nguồn `dc100-19.dgn`): 14 mẫu — **tờ hỏng: 183/194 đa giác cùng số 19, đọc lại toàn bộ**
  - 19 → 132 (214.9 m², ODT)
  - 19 → 220 (124.5 m², ODT)
  - 19 → 102 (493.5 m², ODT)
  - 19 → 63 (89.6 m², ODT)
  - 19 → 341 (241.9 m², ODT)
  - 19 → 103 (342.6 m², ODT)
  - 19 → 83 (253.1 m², ODT)
  - 19 → 90 (183.5 m², ODT)
  - 19 → 89 (456.3 m², ODT)
  - 19 → 113 (422.4 m², ODT)
  - 19 → 21 (187.6 m², ODT)
  - 19 → 156 (162.4 m², ODT)
  - 19 → 50 (870.0 m², ODT)
  - 19 → 40 (383.4 m², ODT)

- [ ] **Bích Động tờ 124** (tờ 3 cấp 124, nguồn `dc124-43.dgn`): 2 mẫu
  - 773 → 786 (232.7 m²)
  - 1046 → 1047 (201.6 m²)

- [ ] **Bích Động tờ 127** (tờ 3 cấp 127, nguồn `dc127-46.dgn`): 1 mẫu
  - 940 → 938 (142.8 m², LUK)

- [ ] **Bích Động tờ 131** (tờ 3 cấp 131, nguồn `dc131-50.dgn`): 1 mẫu
  - 169 → 5 (69.5 m², LUK)

- [ ] **Bích Động tờ 132** (tờ 3 cấp 132, nguồn `dc132-51.dgn`): 6 mẫu
  - 79 → 80 (237.3 m², LUK)
  - 232 → 238 (230.5 m², LUC)
  - 857 → 973 (510.8 m², LUC)
  - 856 → 905 (353.6 m², LUC)
  - 479 → 480 (108.2 m², LUK)
  - 482 → 483 (116.5 m², LUK)

- [ ] **Bích Động tờ 133** (tờ 3 cấp 133, nguồn `dc133-52.dgn`): 5 mẫu
  - 13 → 68 (158.3 m²)
  - 71 → 136 (238.3 m²)
  - 148 → 149 (108.6 m², LUK)
  - 233 → 234 (254.5 m²)
  - 332 → 365 (156.9 m²)

- [ ] **Bích Động tờ 134** (tờ 3 cấp 134, nguồn `dc134-53.dgn`): 1 mẫu
  - 480 → 504 (157.7 m², LUC)

## Ghi chú tiêu chí

- Hậu kiểm chỉ cảnh báo, không chặn import: số đúng nằm ở `so_khac` thì đọc lại `.dgn` rồi đẩy
  lại. Tiêu chí khớp diện tích: lệch ≤ 1 m² hoặc ≤ 1 %; không có diện tích nhãn thì đối chiếu
  `dien_tich_tinh` (hình học đa giác). Hai bản Python/Rust cùng tiêu chí, test biên khóa parity
  (`test_ban_do.py::test_hau_kiem_nham_so_thua_trong_to`,
  `nhap_hau_kiem.rs::bien_nguong_va_dang_so`).
- Dry-run ở máy quản trị dùng đúng lớp chính + tiêu chí của hậu kiểm máy chủ
  (`ban_do.kiem_nham_so_thua_may`), trả đủ danh sách gom theo tờ kèm nguồn `.dgn` (máy chủ cắt
  100 dòng đầu) và liệt kê cả tờ lớp chính đang mang `loi` dù không mẫu nào khớp diện tích.
  `--xuat-csv` chỉ trình bày lại đúng kết quả đó thành CSV (`ban_do.checklist_nham_so_thua_csv`),
  không xét lại mẫu, không sửa JSON tờ/CSDL; ô nguồn/lỗi chứa dấu phẩy/ngoặc kép/xuống dòng
  được quote chuẩn CSV, ô bắt đầu bằng `= + - @` được trung hòa để Excel không chạy công thức.
