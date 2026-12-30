# Phân tích level bản đồ — 4 bộ Việt Yên (xứ đồng)

Mốc phương pháp: `docs/phan-tich-level-ban-do.md` (Cẩm Lý: Level 45 = ranh + tên xứ đồng, Level 22/42 = tên thôn
+ tên xứ đồng, Vũ Xá Level 25 = tên xứ đồng).

## 1. Tên xứ đồng có sẵn trong dữ liệu đã xử lý (khảo sát máy chủ 12/12/2026)

Tên xứ đồng nằm trong `thua.ghi_chu` / `thua.chu` / `thua.dia_chi` của JSON tờ đã xử lý (chữ ghi trên bản đồ rơi
vào thửa khi ghép nhãn). Đếm trên toàn bộ 313 tờ:

| Bộ | Tờ | Thửa (có số / không số) | Tờ có tên | Tên riêng | Tổng lượt tên | Kiểu tên |
|---|---|---|---|---|---|---|
| Bích Động | 111 | 27.574 (26.297 / 1.277) | 19 / 111 | 202 | 10.062 | `xứ đồng X` |
| Hồng Thái | 32 | 18.926 (18.699 / 227) | 24 / 32 * | 36 | 51 | `đồng X` rời rạc |
| Minh Đức | 95 | 24.690 (24.233 / 457) | 81 / 95 | 152 | 7.112 | `Đồng X` (không tiền tố) |
| Nghĩa Trung | 75 | 26.922 (25.622 / 1.300) | 66 / 75 | 258 | 22.213 | cả `Xứ đồng X` và `Đồng X` |

\* Hồng Thái: 24 tờ có ≥ 1 lượt nhưng tổng chỉ 51 lượt trên 18.926 thửa — thực chất **không có lớp xứ đồng**
(đô thị / KCN Đình Trám; `ghi_chu` nhiều nhất là `BHK` 4.038, `b2` 1.344, `mương` 253…).

Tên thường gặp (số thửa mang tên): Bích Động — `xứ đồng Năm Sống` 1.242, `xứ đồng Non Đường` 808,
`xứ đồng Địa Kỳ` 624, `xứ đồng Đồng Trên` 553; Minh Đức — `Đồng Cửa` 600, `Đồng Mương` 341, `Đồng Chóa` 288;
Nghĩa Trung — `Đồng Chõ` 1.521, `Đồng Tá` 1.014, `Xứ đồng Đồi Xoan` 566. Lưu ý trùng tên khác kiểu viết
(`Đồng Thóc` / `ĐỒNG THÓC`, `Xứ đồng Bãi Cháy` / `Đồng Bãi Cháy`) — khi gom theo tên cần chuẩn hóa hoa/thường
+ tiền tố (xem `ui/core/ban_do.py` `xu_dong_tu_thua`).

## 2. Ranh đa giác: KHÔNG có trong dữ liệu đã xử lý

Tên xứ đồng gắn vào **thửa có số** là chính (diện tích trung vị thửa mang tên chỉ 125–327 m²) — tên nằm trong
thửa đất, không phải vùng riêng. Đa giác không số mang tên chỉ là mảnh vụn (Bích Động 335 đa giác, trung vị
18 m², chỉ 2 ≥ 1.000 m²). Muốn có ranh đa giác phải đọc lại nét theo level từ `raw`/`.DGN`.

**Bất thường ngoài phạm vi:** tờ 12 Nghĩa Trung (1.217 thửa, chỉ 165 có số, 360 đa giác không số ≥ 10.000 m²,
lớn nhất ~760 ha, không tên, không loại đất) — giống tờ tổng / tờ xuất lỗi, không phải xứ đồng. Cần kiểm tra
riêng trước khi dùng bộ này dựng lớp vùng.

## 3. Bảng level xứ đồng theo bộ — CHƯA XÁC ĐỊNH (cần chạy trên máy quản trị)

Dữ liệu thô (`raw/<tờ>.raw.json`, chữ + nét theo level) **không có trên máy chủ**: 0 file `.dgn`, 0 file
`*.raw.json`; file `.DGN` gốc chỉ còn trên Drive; máy chủ không có MicroStation/GDAL. JSON tờ trên máy chủ
là bản đã xử lý theo schema cũ, chỉ có `{to, loi, thua}` — mọi thông tin level đã mất khi xuất (25/11/2026).
File raw chỉ có trên máy quản trị, ở `data/bac_ninh/viet_yen/ban_do/<bộ>/raw/`.

| Bộ | Level tên xứ đồng | Level ranh xứ đồng | Ghi chú |
|---|---|---|---|
| Bích Động | *(chưa xác định)* | *(chưa xác định)* | |
| Hồng Thái | — | — | Không có lớp xứ đồng (mục 1) |
| Nghĩa Trung | *(chưa xác định)* | *(chưa xác định)* | Kiểm tra tờ 12 trước (mục 2) |
| Minh Đức | *(chưa xác định)* | *(chưa xác định)* | |

### Cách xác định (máy quản trị)

Script `scripts/ban_do/phan_tich_level_xu_dong.py` (đã xoá 17/12/2026 sau khi phân tích xong; cần chạy lại thì lấy từ git, cùng môi trường Python với `xuat_ban_do.py`):
đọc mọi `*.raw.json` của một bộ, giải mã chữ TCVN3, thống kê chữ + nét theo level, đếm chữ khớp tên xứ đồng,
gợi ý level ứng viên. Chạy trên nhánh PR (script chưa có trên main):

```powershell
cd "C:\Users\ducth\Desktop\Bá Nin Land Documents"
git fetch
git checkout claude/xu-dong
git pull
Get-ChildItem data\bac_ninh\viet_yen\ban_do
python -X utf8 scripts\ban_do\phan_tich_level_xu_dong.py data\bac_ninh\viet_yen\ban_do\bich_dong\raw
python -X utf8 scripts\ban_do\phan_tich_level_xu_dong.py data\bac_ninh\viet_yen\ban_do\hong_thai\raw
python -X utf8 scripts\ban_do\phan_tich_level_xu_dong.py data\bac_ninh\viet_yen\ban_do\nghia_trung\raw
python -X utf8 scripts\ban_do\phan_tich_level_xu_dong.py data\bac_ninh\viet_yen\ban_do\minh_duc\raw
```

(Nếu tên thư mục bộ khác với `bich_dong` / `hong_thai` / `nghia_trung` / `minh_duc`, xem kết quả
`Get-ChildItem` ở trên rồi sửa đường dẫn cho khớp. Nếu thư mục `raw` không còn, script báo rõ — cần chạy lại
`xuat_ban_do.py` từ `.dgn` để có file raw trước.)

Điền kết quả vào bảng trên rồi điền vào `ghep.FIELD_LINE_LEVELS` (`scripts/ban_do/ghep.py` +
`rust/crates/ban_do/src/ghep.rs`); xuất lại 313 tờ (`--tu-raw`, không cần MicroStation nếu file raw còn)
rồi đẩy lên máy chủ (day_len) — lúc đó trang Bản đồ tự dùng lớp có ranh, không cần đổi code
(`mot_to` ưu tiên `field_lines` của tờ đã xuất lại; tờ cũ thì tính nhãn từ tên trong thửa).
