# Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2)

Trạng thái: **thí điểm — mới có lõi chạy thử (dry-run), chưa ghi sheet thật** (15/12/2026).
Kế hoạch gốc: đánh dấu trạng thái đơn trên bản đồ (D1–D6 đã chốt 13/12/2026); tài liệu này là giai đoạn 4
(đồng bộ CSDL → sheet, Hướng 2: job trên máy quản trị kèm lượt kéo `day_len`).

## 1. Vì sao cần đồng bộ

- Trạng thái đơn đánh dấu trên bản đồ nằm ở CSDL máy chủ trung tâm: bảng `quy_chu_sua`, `gia_tri` gồm
  `Trạng thái đơn` (6 giá trị: đã thu đơn, đã thu hồi, đã scan gcn, đã kiểm chưa ký, bán, đất đấu thầu),
  `In lại` (đã in / chưa in) và `Ghi chú đơn` (`trung_tam/ban_do.py` `O_TRANG_THAI_DON`, migration
  0008/0009). Tuyến ghi: `PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don` và `.../trang-thai-don/hang-loat`.
- Sheet TDP trên Drive (Mỏ Thổ, Ngân Xuân, Minh Đức, Dục Quang, Như Thiết) vẫn là nơi luồng làm đơn ĐKĐĐ
  và báo cáo tiến độ đọc cột `Trạng thái` / `In lại`. Máy chủ không ghi vào các sheet này; không đồng bộ
  thì hai bên lệch ngay sau lần đánh dấu đầu tiên trên bản đồ.
- `day_len` đã kéo sẵn các ô trạng thái đơn về nhật ký quy chủ của máy quản trị
  (`ban_do/nhat_ky_quy_chu.xlsx`, qua `dong_nhat_ky_tu_may_chu`), nhưng `quy_chu.moi_nhat` bỏ qua chúng
  (`COT_SUA` chỉ có Tên chủ / Ghi chú / Thông tin chủ) nên chúng chưa đi đâu tiếp. Job D2 đọc chính nhật
  ký đó — không cần tuyến máy chủ mới, không cần quyền Sheets trên máy chủ.

## 2. Lõi dry-run hiện có: `scripts/dong_bo_trang_thai_don.py`

Chỉ lập **kế hoạch ghi** và in báo cáo; không ghi Drive, không ghi sheet, không sửa file đầu vào.

```powershell
python -X utf8 scripts/dong_bo_trang_thai_don.py --liet-ke-file
python -X utf8 scripts/dong_bo_trang_thai_don.py --nhat-ky <ban_do/nhat_ky_quy_chu.xlsx> --tep "Mỏ Thổ=<file .xlsx tải về>" --bao-cao bao-cao-d2.json
```

Tham số của `dong_bo_trang_thai_don.py`:

| Cờ | Ý nghĩa |
|---|---|
| `--nhat-ky` | Nhật ký quy chủ máy quản trị sau `day_len` (nguồn phía CSDL mặc định) |
| `--json-may-chu` | Bản xuất `quy_chu_sua` dạng JSON (`ds_quy_chu_sua`) thay cho `--nhat-ky`, để dry-run thẳng từ dữ liệu máy chủ |
| `--tep TDP=DUONG_DAN` | Bản sao `.xlsx` sheet của một TDP tại máy; lặp lại cho từng TDP |
| `--moc` | File mốc JSON của lần đồng bộ trước: `{"o": {"TDP\|mã\|Cột": "giá trị sheet lúc đồng bộ trước"}}` |
| `--cau-hinh` | JSON ánh xạ TDP → `{drive_id, ten_file}` ghi đè/thêm vào ánh xạ mặc định |
| `--tdp` | Chỉ xét TDP này (lặp lại được) |
| `--bao-cao` | Ghi báo cáo kế hoạch đầy đủ (JSON, gồm `moc_de_xuat`) vào đường dẫn này |
| `--liet-ke-file` | In ánh xạ TDP → file Drive rồi thoát |

Mã thoát: `0` không có mục bỏ qua; `3` có bỏ qua/xung đột cần xem; `2` lỗi đầu vào.

### Ánh xạ TDP → file

Mặc định trong code (`FILE_TDP_MAC_DINH`, xem bằng `--liet-ke-file`): Mỏ Thổ, Ngân Xuân, Minh Đức,
Dục Quang, Như Thiết — 5 TDP đã có file sheet trạng thái riêng trên Drive. TDP khác (kể cả Đức Liễn đã
nhập CSDL nhưng chưa có file sheet trạng thái) **chưa ánh xạ**: thửa của chúng bị bỏ qua và liệt kê
(`tdp_chua_co_file`), không ghi nhầm sang file TDP khác. Thêm TDP mới bằng `--cau-hinh` sau khi có file.

### Luật an toàn của kế hoạch

- Chỉ đồng bộ `Trạng thái đơn` → cột `Trạng thái` và `In lại` → cột `In lại` của **sheet nguồn**
  (`Đất ở`, `Đất NN`, `Đất khác` nếu có — Như Thiết). Không bao giờ ghi `Chi tiết` (công thức lookup,
  ghi đúng sheet nguồn là Chi tiết tự hiện), `Tổng hợp`, `Danh mục`, `Đã loại bỏ`, hay sheet trùng như
  `Đất NN trừ tờ 126` của Dục Quang. `Ghi chú đơn` không đồng bộ (D5: cột Ghi chú của sheet giữ nguyên).
- Cột dò theo dòng tiêu đề từng sheet, không ghim chữ cái: `In lại` là cột P ở file Mỏ Thổ, cột Q ở 4 file
  còn lại. Tờ/thửa lấy cặp `Số tờ bản đồ`/`Số thứ tự thửa đất` đầu tiên (2 cấp), khớp mã tờ-thửa của CSDL.
- **Ô phía CSDL trống** (chưa đánh dấu trên bản đồ) mà chưa có mốc thì bỏ qua (`chua_danh_dau`), **không
  xóa** trạng thái sẵn có trên sheet — sheet đang giữ trạng thái của hàng trăm thửa chưa từng đánh dấu.
- **Có mốc** (giá trị sheet ở lần đồng bộ trước): chỉ ghi đè khi ô sheet hiện tại vẫn bằng mốc; khác mốc
  nghĩa là đã sửa tay từ lần trước → bỏ qua, liệt kê `xung_dot_sua_tay`, giữ nguyên cho người xử lý tay.
  Có mốc thì phía CSDL xóa trắng cũng đồng bộ được (xóa ô sheet).
- **Chưa có mốc** (lần đầu): chỉ đề xuất ghi vào ô sheet đang trống; ô đã có giá trị khác phía CSDL →
  `xung_dot_chua_co_moc` (cần chốt tay hoặc gieo mốc); ô đã giống nhau → đếm `giong_nhau` và đưa vào
  `moc_de_xuat` để gieo mốc.
- Thửa không thấy ở sheet nguồn (`khong_thay_tren_sheet`), trùng từ hai dòng nguồn (`trung_dong_nguon`),
  TDP chưa có file / chưa cung cấp bản sao, không rõ TDP, giá trị phía CSDL ngoài danh mục
  (`gia_tri_la`), ô sheet là công thức (`o_cong_thuc`): bỏ qua + liệt kê lý do, không đoán.
- `moc_de_xuat` trong báo cáo là mốc **sau khi ghi thành công**; chỉ lưu thành file mốc khi đã ghi thật và
  kiểm chứng xong. Dry-run không tự lưu mốc (lưu sớm sẽ làm mất khả năng phát hiện sửa tay).

## 3. Đã kiểm chứng (15/12/2026)

- `tests/test_dong_bo_trang_thai_don.py`: 21 ca dữ liệu giả (ghi ô trống, cột P/Q theo tiêu đề, không đè
  giá trị sẵn có khi chưa mốc, CSDL trống không xóa, có mốc ghi đè/xóa, sửa tay xung đột, gieo mốc, không
  ghi Chi tiết/sheet trùng, trùng dòng nguồn, Đất khác là sheet nguồn, giá trị lạ/ô công thức, TDP chưa có
  file, đọc nhật ký lấy mới nhất + bỏ Ghi chú đơn, đọc JSON máy chủ, CLI dry-run không sửa file đầu vào).
- Đọc thử bản sao tại máy của cả 5 file TDP thật (bản 14/12/2026, chỉ đọc): Mỏ Thổ 3.779 thửa, Ngân Xuân
  2.173, Minh Đức 1.067, Dục Quang 6.601, Như Thiết 3.528 — khớp số thửa đã biết, 0 thửa trùng dòng
  nguồn, cột `In lại` dò đúng P (Mỏ Thổ) / Q (còn lại), `Đất khác` của Như Thiết được tính, các sheet
  `Chi tiết`/`Đã loại bỏ`/`Đất NN trừ tờ 126` không bị tính trùng.
- Chưa kiểm: dry-run với nhật ký thật sau `day_len` (cần máy quản trị), và toàn bộ phần ghi thật ở mục 4.

## 4. Bước tiếp theo — ghi thật (chưa làm, cần duyệt riêng)

1. **Dry-run trên dữ liệu thật trước**: chạy `day_len` kéo nhật ký, tải tươi 5 file TDP từ Drive, chạy
   dry-run, duyệt báo cáo (đặc biệt các `xung_dot_chua_co_moc` lần đầu — chốt từng nhóm: lấy phía CSDL,
   lấy phía sheet, hay gieo mốc bằng giá trị sheet hiện tại).
2. **Phần ghi** (PR sau): với từng TDP có ô sẽ ghi — tải tươi từ Drive, kiểm tra lại kế hoạch trên bản vừa
   tải (ô nào đổi từ lúc dry-run thì bỏ qua), sao lưu bản gốc, ghi đúng các ô sheet nguồn trong kế hoạch,
   khôi phục nguyên văn `autoFilter`/`customSheetViews`/`extLst` mà openpyxl làm mất, tải lên Drive, tải
   lại kiểm chứng từng ô + kiểm Chi tiết không có ô ghi thẳng, rồi mới lưu `moc_de_xuat` thành file mốc.
   Một TDP lỗi thì dừng TDP đó, các TDP đã xong giữ nguyên; báo cáo từng TDP.
3. **Nhịp chạy**: kèm lượt `day_len` trên máy quản trị hoặc chạy tay trước mỗi đợt làm đơn/báo cáo; chưa
   đặt lịch tự động cho tới khi vài lượt ghi thật sạch xung đột.
4. **Mở rộng ánh xạ**: Đức Liễn và các TDP còn lại chỉ thêm khi có file sheet trạng thái riêng và đã
   dry-run sạch; cân nhắc thêm `đất đấu thầu` vào danh sách chọn trên bản đồ (CSDL đã nhận từ migration
   0009, giao diện hiện chưa liệt kê).
