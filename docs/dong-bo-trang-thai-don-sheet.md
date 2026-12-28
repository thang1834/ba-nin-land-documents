# Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2)

Trạng thái cập nhật 28/12/2026: **đồng bộ hai chiều tự động CSDL ↔ sheet TDP đã deploy từ 18/12/2026 (#1127), DB thắng khi xung đột** (Walter chốt 15/12/2026). Từ 26/12/2026 **Mỏ Thổ đã gỡ khỏi ánh xạ Drive** (#1515 gộp 27/12, deploy 28/12): hệ thống **không ghi vào file sheet cá nhân của Walter** nữa, đồng bộ sheet Mỏ Thổ tạm dừng, CSDL là nguồn; file riêng của hệ thống chưa ánh xạ/chưa chia sẻ cho tài khoản dịch vụ, chờ cấu trúc file tổng theo địa bàn + file TDP riêng từng tổ trên tài khoản kho (#1675). Đẩy sheet thật vào file riêng hệ thống (#1290) chưa làm. Phần lõi dry-run/ghi bản sao tại máy ở mục 2–4 giữ nguyên cho kiểm chứng.
Kế hoạch gốc: đánh dấu trạng thái đơn trên bản đồ (D1–D6 đã chốt 13/12/2026); tài liệu này là giai đoạn 4
(đồng bộ CSDL → sheet, Hướng 2: job trên máy quản trị kèm lượt kéo `day_len`).

## 1. Vì sao cần đồng bộ

- Trạng thái đơn đánh dấu trên bản đồ nằm ở CSDL máy chủ trung tâm: bảng `quy_chu_sua`, `gia_tri` gồm
  `Trạng thái đơn` (6 giá trị: đã thu đơn, đã thu hồi, đã scan gcn, đã kiểm chưa ký, bán, đất đấu thầu),
  `In lại` (đã in / chưa in) và `Ghi chú đơn` (`trung_tam/ban_do.py` `O_TRANG_THAI_DON`, migration
  0008/0009). Tuyến ghi: `PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don` và `.../trang-thai-don/hang-loat`.
- Sheet TDP trên Drive (Ngân Xuân, Minh Đức, Dục Quang, Như Thiết đang ánh xạ; Mỏ Thổ đã gỡ ánh xạ 26/12/2026, xem trạng thái ở đầu file) vẫn là nơi luồng làm đơn ĐKĐĐ
  và báo cáo tiến độ đọc cột `Trạng thái` / `In lại`. Máy chủ không ghi vào các sheet này; không đồng bộ
  thì hai bên lệch ngay sau lần đánh dấu đầu tiên trên bản đồ.
- `day_len` đã kéo sẵn các ô trạng thái đơn về nhật ký quy chủ của máy quản trị
  (`ban_do/nhat_ky_quy_chu.xlsx`, qua `dong_nhat_ky_tu_may_chu`), nhưng `quy_chu.moi_nhat` bỏ qua chúng
  (`COT_SUA` chỉ có Tên chủ / Ghi chú / Thông tin chủ) nên chúng chưa đi đâu tiếp. Job D2 đọc chính nhật
  ký đó — không cần tuyến máy chủ mới, không cần quyền Sheets trên máy chủ.

## 2. Lõi hiện có: `scripts/dong_bo_trang_thai_don.py`

Mặc định lập **kế hoạch ghi** (dry-run) và in báo cáo, không sửa file đầu vào. `--ghi-that` (kèm `--xac-nhan-ghi-that` + `--thu-muc-sao-luu`) mới ghi vào bản sao .xlsx tại máy; không ghi thẳng Drive.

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
| `--ma` | Chỉ xét mã tờ-thửa này (lặp lại được; thử một chủ) |
| `--ghi-that` | Ghi thật vào bản sao .xlsx tại máy theo kế hoạch; mặc định chỉ dry-run |
| `--xac-nhan-ghi-that` | Xác nhận đã duyệt bảng diff; bắt buộc kèm `--ghi-that` |
| `--thu-muc-sao-luu` | Thư mục sao lưu file trước ghi (bắt buộc khi `--ghi-that`) |
| `--moc-ra` | Lưu `moc_de_xuat` thành file mốc sau ghi thật + đối chiếu đạt |

Mã thoát: `0` không có mục bỏ qua; `3` có bỏ qua/xung đột cần xem; `2` lỗi đầu vào.

### Ánh xạ TDP → file

Một nguồn duy nhất ở `trung_tam/sheet_tdp.py` (`DEFAULT_TDP_FILES`, script D2 nhập chung, xem bằng `--liet-ke-file`): Ngân Xuân, Minh Đức,
Dục Quang, Như Thiết — 4 TDP đang ánh xạ file sheet trên Drive. **Mỏ Thổ đã gỡ khỏi ánh xạ cả Python lẫn Rust (#1515)** để không ghi vào file cá nhân của Walter; file riêng của hệ thống chưa ánh xạ. TDP khác (Bích Động, Đức Liễn, Thiết Sơn) **chưa ánh xạ** chính thức: thửa của chúng bị bỏ qua và liệt kê
(`tdp_chua_co_file`), không ghi nhầm sang file TDP khác. Thêm TDP mới bằng `--cau-hinh` sau khi có file chính thức trên tài khoản kho (#1675).

### Luật an toàn của kế hoạch

- Chỉ đồng bộ `Trạng thái đơn` → cột `Trạng thái` và `In lại` → cột `In lại` của **sheet nguồn**
  (`Đất ở`, `Đất NN`, `Đất khác` nếu có — Như Thiết). Không bao giờ ghi `Chi tiết` (công thức lookup,
  ghi đúng sheet nguồn là Chi tiết tự hiện), `Tổng hợp`, `Danh mục`, `Đã loại bỏ`, hay sheet trùng như
  `Đất NN trừ tờ 126` của Dục Quang. `Ghi chú đơn` không đồng bộ (D5: cột Ghi chú của sheet giữ nguyên).
- Cột dò theo dòng tiêu đề từng sheet, không ghim chữ cái: `In lại` là cột P ở file Mỏ Thổ cũ, cột Q ở 4 file
  còn lại. Tờ/thửa lấy cặp `Số tờ bản đồ`/`Số thứ tự thửa đất` đầu tiên (2 cấp), khớp mã tờ-thửa của CSDL.
- **Ô phía CSDL trống** (chưa đánh dấu trên bản đồ) mà chưa có mốc thì bỏ qua (`chua_danh_dau`), **không
  xóa** trạng thái sẵn có trên sheet — sheet đang giữ trạng thái của hàng trăm thửa chưa từng đánh dấu.
- **DB thắng khi xung đột** (Walter chốt 15/12/2026): giá trị phía CSDL đã đánh dấu ghi đè ô sheet kể cả
  chưa có mốc hay ô sheet đã sửa tay từ lần đồng bộ trước. Ô bị đè vẫn đánh dấu `xung_dot`
  (`chua_co_moc` / `sua_tay_sau_moc`) trong kế hoạch để bảng diff duyệt trước ghi thật thấy rõ.
  Ô đã giống nhau → đếm `giong_nhau`, đưa vào `moc_de_xuat` để gieo mốc.
- DB thắng **không** áp cho lệnh xóa trắng khi ô sheet đã sửa tay khác mốc (`xung_dot_xoa_trang`, giữ
  nguyên xử lý tay); có mốc và ô sheet còn bằng mốc thì CSDL xóa trắng đồng bộ được.
- Thửa không thấy ở sheet nguồn (`khong_thay_tren_sheet`), trùng từ hai dòng nguồn (`trung_dong_nguon`),
  TDP chưa có file / chưa cung cấp bản sao, không rõ TDP, giá trị phía CSDL ngoài danh mục
  (`gia_tri_la`), ô sheet là công thức (`o_cong_thuc`): bỏ qua + liệt kê lý do, không đoán.
- `moc_de_xuat` trong báo cáo là mốc **sau khi ghi thành công**; chỉ lưu thành file mốc khi đã ghi thật và
  kiểm chứng xong. Dry-run không tự lưu mốc (lưu sớm sẽ làm mất khả năng phát hiện sửa tay).

## 3. Đã kiểm chứng (15/12/2026)

- `tests/test_dong_bo_trang_thai_don.py`: 26 ca dữ liệu giả (ghi ô trống, cột P/Q theo tiêu đề, DB thắng
  khi chưa mốc/sửa tay, CSDL trống không xóa, xóa trắng khi sửa tay thì giữ, gieo mốc, ghi thật sao lưu/
  dừng khi ô đổi/giữ autoFilter, không
  ghi Chi tiết/sheet trùng, trùng dòng nguồn, Đất khác là sheet nguồn, giá trị lạ/ô công thức, TDP chưa có
  file, đọc nhật ký lấy mới nhất + bỏ Ghi chú đơn, đọc JSON máy chủ, CLI dry-run không sửa file đầu vào).
- Đọc thử bản sao tại máy của cả 5 file TDP thật (bản 14/12/2026, chỉ đọc): Mỏ Thổ 3.779 thửa, Ngân Xuân
  2.173, Minh Đức 1.067, Dục Quang 6.601, Như Thiết 3.528 — khớp số thửa đã biết, 0 thửa trùng dòng
  nguồn, cột `In lại` dò đúng P (Mỏ Thổ) / Q (còn lại), `Đất khác` của Như Thiết được tính, các sheet
  `Chi tiết`/`Đã loại bỏ`/`Đất NN trừ tờ 126` không bị tính trùng.
- Chưa kiểm: dry-run với nhật ký thật sau `day_len` (cần máy quản trị), và toàn bộ phần ghi thật ở mục 4.

## 4. Ghi thật — đã có phần ghi bản sao tại máy, chờ deploy + duyệt chủ thử

1. **Dry-run trên dữ liệu thật trước**: chạy `day_len` kéo nhật ký, tải tươi file TDP từ Drive, chạy
   dry-run giới hạn một TDP/một chủ (`--tdp` + `--ma`), duyệt bảng diff (ô `xung_dot` bị DB đè liệt kê rõ).
2. **Phần ghi** (`ghi_that`): kiểm ô hiện tại còn đúng kế hoạch (đổi từ lúc dry-run thì dừng cả TDP),
   sao lưu bản gốc kèm checksum, ghi đúng các ô sheet nguồn, khôi phục nguyên văn
   `autoFilter`/`customSheetViews`/`extLst`, đọc lại đối chiếu từng ô (lệch thì khôi phục gốc), rồi mới
   lưu mốc qua `--moc-ra`. Tải lên Drive + tải lại kiểm chứng Chi tiết là bước tay riêng sau đó.
   Chưa ghi sheet thật cho tới khi deploy xong và Walter duyệt chủ thử.
3. **Nhịp chạy**: kèm lượt `day_len` trên máy quản trị hoặc chạy tay trước mỗi đợt làm đơn/báo cáo; chưa
   đặt lịch tự động cho tới khi vài lượt ghi thật sạch xung đột.
4. **Mở rộng ánh xạ**: Đức Liễn và các TDP còn lại chỉ thêm khi có file sheet trạng thái riêng và đã
   dry-run sạch; cân nhắc thêm `đất đấu thầu` vào danh sách chọn trên bản đồ (CSDL đã nhận từ migration
   0009, giao diện hiện chưa liệt kê).

## 5. Nút "Mở sheet Drive" trên bản đồ (15/12/2026)

Tab Tiến độ đơn của thẻ thửa có nút **Mở Google Sheets** mở tab mới đúng file sheet của TDP thửa đang
chọn, qua `GET /api/v1/dia-ban/{id}/ban-do/sheet-drive?tdp=` (TDP chưa ánh xạ trả `url: null`, giao diện
hiện ghi chú chưa có file). Production chạy Python qua gateway; bản Rust (24/12/2026) cùng đăng ký
`CHI_DICH_DANH` với tuyến đồng bộ, chưa tự bật, parity cùng hợp đồng dưới đây.

**Ma trận quyền file TDP hệ thống (#1675, Walter chốt 28/12/2026)** — quyền địa bàn đọc lại từ CSDL ở
mỗi yêu cầu, thu hồi/hạ quyền có hiệu lực ngay ở lượt kế, không chờ hết phiên:

| Quyền địa bàn | Link sheet | `quyen`/`sua_duoc` | Nút đẩy + tự đồng bộ | API đồng bộ |
|---|---|---|---|---|
| Không có | — (403) | — | ẩn | 403 |
| `xem` | `/view` (chỉ xem) | `xem`/`false` | ẩn, không tự gọi | 403 |
| `sua` hoặc admin | `/edit` | `sua`/`true` | hiện, tự đồng bộ | được phép |

Cấp/thu hồi quyền địa bàn ghi nhật ký `cap_quyen`/`bo_quyen`; lượt đồng bộ ghi thật ghi nhật ký
`sheet_tdp_drive` (người bấm, TDP, số ô, md5 trước/sau). Cấu trúc đích trên tài khoản kho: file tổng
theo địa bàn (chỉ đọc/tổng hợp) + file TDP riêng từng tổ (hệ thống ghi file riêng); người khác mặc định
Viewer, Editor chỉ theo quyền `sua` của địa bàn và mất khi thu hồi. Phần tạo file trên tài khoản kho,
cấp service account từng file, chia sẻ/thu hồi quyền Google Drive theo email và ánh xạ file mới
(Mỏ Thổ/Bích Động trước) chưa làm trong PR code này — không ghi file cá nhân của Walter.

## 5. Nút "Đẩy lên Drive" trên bản đồ (15/12/2026)

Lõi dùng chung `trung_tam/dong_bo_tdp.py` (script CLI là wrapper, một bản logic). Endpoint
`POST /api/v1/dia-ban/{id}/ban-do/dong-bo-sheet` (quyền sửa địa bàn; production chạy Python qua gateway —
bản Rust đã viết 24/12/2026 ở `rust/crates/may_chu/src/tuyen_ghi/dong_bo_sheet.rs`, ghi .xlsx sửa thẳng XML
giữ autoFilter/filter views, đăng ký `CHI_DICH_DANH` nên chưa tự bật, kể cả `rust ghi *`; chỉ bật từng tuyến
bằng dòng đích danh trong file công tắc sau khi đẩy thử sheet thật có kiểm chứng — việc #1290):

- `che_do: "thu"`: khóa theo TDP, đọc `modifiedTime`/`md5Checksum`/`capabilities.canEdit`, tải .xlsx
  tươi, lập kế hoạch D2 với mốc máy chủ (`/var/lib/banin/dong-bo-tdp/moc-<tdp>.json`), trả tóm tắt
  diff + `ma_ke_hoach` (hash md5 nguồn + diff). Không ghi gì.
- `che_do: "ghi"` kèm `ma_ke_hoach`: kiểm lại md5 + kế hoạch, lệch (sheet bị sửa sau lượt thử) thì
  dừng 409 yêu cầu xem diff mới; ghi bản tạm + sao lưu `sao-luu/`, upload thay nội dung cùng file ID,
  tải lại kiểm chứng ô nguồn + Chi tiết còn công thức lookup, rồi mới lưu mốc + nhật ký hệ thống
  (người bấm, TDP, số ô, md5 trước/sau).
- Drive bằng service account riêng: khóa JSON ở `BANIN_TDP_DRIVE_KHOA` (mặc định
  `/etc/banin/tdp_drive.json`, root:banin 640), JWT RS256 tự ký bằng `cryptography` + `httpx` sẵn có,
  scope `drive`; 5 file TDP chia sẻ Editor cho service account (token kho `drive.file` không ghi được
  file của tài khoản khác). Thư mục mốc/sao lưu đổi bằng `BANIN_DONG_BO_TDP_THU_MUC`.
- UI tab Tiến độ đơn: nút "Đẩy lên Drive" cạnh "Mở sheet Drive" (TDP chưa ánh xạ như Đức Liễn không
  hiện nút), bấm → hộp diff → xác nhận mới ghi; lỗi/hết quyền hiện rõ trong hộp.

## 6. Đồng bộ realtime hai chiều (17/12/2026)

Walter hỏi link Drive có realtime không: trước đây **không** — web sửa chỉ vào CSDL, phải bấm
"Đẩy lên Drive" xem diff rồi xác nhận mới ghi sheet; sửa trên sheet không tự về web. Nay:

- `POST …/dong-bo-sheet` thêm `che_do: "tu_dong"` (quyền sửa địa bàn): **kéo trước** — ô sheet đổi so mốc
  mà CSDL chưa đổi thì kéo về CSDL (chưa có mốc mà CSDL trống cũng kéo, sheet là nơi giữ trạng thái);
  cả hai cùng đổi khác nhau thì xung đột, **DB thắng** giữ giá trị web và liệt kê; **đẩy sau** — ghi CSDL
  lên sheet như lượt `ghi` (sao lưu, kiểm chứng, lưu mốc). Giá trị sheet ngoài danh mục / ô công thức /
  trùng dòng nguồn: bỏ qua + lý do, không đoán.
- Giao diện tự gọi `tu_dong`: sau khi đổi trạng thái đơn/In lại trên web (một thửa hay hộp "Thửa của chủ
  này"), và khi mở tab Tiến độ đơn (ghìm 60 giây/TDP/phiên trình duyệt để không tải file liên tục).
  Nút "Đẩy lên Drive" xem diff tay vẫn giữ.
- Hộp "Thửa của chủ này" (cùng ngày): hiện tên chủ, tick từng thửa (mặc định tất cả), chọn trạng thái đơn
  và/hoặc In lại mới rồi Áp dụng thật cho các thửa đã chọn — bỏ luật cũ chỉ chuyển thửa "đã kiểm, chưa ký"
  sang "đã thu đơn" (không thửa nào ở trạng thái đó là nút chết). Tuyến hàng loạt nhận
  `{ma, trang_thai?, in_lai?}`, Python + Rust parity.
