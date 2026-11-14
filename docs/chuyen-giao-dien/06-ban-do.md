# Bản đồ — đặc tả chuyển đổi (commit 958c9c2)

> Nguồn: đọc working tree lúc HEAD = `958c9c2` (10/11/2026); 11 file chính đã so khớp với `git show HEAD:<file>`. Số dòng ghi kèm là của commit này.
> Viết tắt: **V** = `ui/views/5_ban_do.py` · **BD** = `ui/core/ban_do.py` · **QC** = `scripts/quy_chu.py` · **XB** = `scripts/xuat_ban_do.py` · **XBN** = `scripts/xuat_ban_do_ngam.py` · **KU** = `ui/core/kho_ui.py`.
> "Chế độ máy" = `KHO_BACKEND=local` (dữ liệu trong `data/<tỉnh>/<phường>/`); "chế độ kho" = `KHO_BACKEND=drive` (Google Drive + Sheets).
> Code là chuẩn; chỗ tài liệu lệch code gom ở **Phụ lục A**.

---

## 1. Mục đích trang và ai dùng

Trang cho tổ công tác xem từng **tờ bản đồ địa chính** (ranh thửa đọc từ file `.dgn`) trên nền ảnh vệ tinh, thửa tô màu theo kết quả phân loại **Bước 1**, rồi **quy chủ** ngay trên thẻ thửa (gõ *Chủ sử dụng xác minh* + *Ghi chú*, tự lưu); có thể chồng một **bộ bản đồ** thứ hai (trước / sau quy hoạch) để so sánh. Người vận hành dùng tab thứ hai để quản lý bộ bản đồ, tải `.dgn` và cho MicroStation V8i (trên chính máy chủ giao diện) đọc thành JSON từng tờ. Trang chỉ cần Bước 1; không cần Bước 2, 3.

Trang là mục **Bản đồ** của nhóm "Luồng Excel đất đai" (`ui/app.py:193`), không có ở bản đóng gói `--chi-ra-soat` / `--chi-doi-ten` (`ui/app.py:207–210`).

---

## 2. File nguồn

### 2.1 Bảng file

| File | Dòng | Vai trò | Số phận khi chuyển |
|---|---|---|---|
| `ui/views/5_ban_do.py` | 1 744 | Trang Streamlit: lớp `BanDoTuongTac` (CSS + JS Leaflet nhúng, dòng 51–719), khối quản lý `.dgn` (`_khoi_dgn`, 968–1215), nạp dữ liệu + bản đồ + cột phải (1218–1738) | **Viết lại toàn bộ**. JS (157–703) chuyển gần nguyên văn thành component Leaflet; logic Python tách thành service (mục 2.4) |
| `ui/core/ban_do.py` | 999 | Lõi của trang: bộ bản đồ, nạp / gộp Bước 1, trạng thái + màu, ghép hai bộ, GeoJSON, bảng cập nhật (kho), bảng file `.dgn`, đọc log lần đọc | **Dùng lại nguyên** (không import streamlit) |
| `scripts/quy_chu.py` | 256 | Quy chủ chế độ máy: nhật ký `ban_do/nhat_ky_quy_chu.xlsx`, luồng nền ghi file phân loại Bước 1 | Dùng lại nguyên (lõi) |
| `scripts/xuat_ban_do.py` | 599 | Script đọc `.dgn` → JSON tờ (chạy tiến trình con qua `JobRunner`) | Giữ nguyên; trang chỉ gọi qua dòng lệnh + đọc log |
| `scripts/xuat_ban_do_ngam.py` | 250 | Chạy đọc tách rời (`.bat`); trang chỉ dùng `dang_doc_ngam()` (81–96) | Giữ nguyên |
| `scripts/chay_tren_kho.py` | — | Bộ chạy kho bọc `xuat_ban_do.py` (chế độ kho) | Giữ nguyên |
| `scripts/kho/to_ban_do.py` | 97 | Luật trạng thái file `.dgn` (`xep_dgn` 73–97), `CAN_DOC` (18), thuộc tính tờ trên kho | Giữ nguyên |
| `scripts/ban_do/doc_dgn.py` | — | `co_the_doc()` (48–58), `tat_microstation_da_ghi()` (93–111), `PID_MAU` | Giữ nguyên |
| `scripts/chuyen_cau_truc_du_lieu.py` | — | `bo_ban_do_phang` (140), `chuyen_bo_ban_do_phang` (153) | Giữ nguyên |
| `ui/core/logview.py` | 222 | Trang chỉ dùng `ten_tai` (195) và `noi_dung_tai` (200) cho nút tải log. **Không** dùng `render()` (khung log HTML là của trang Chạy bước) | Dùng lại 2 hàm |
| `ui/core/runner.py` | 153 | `JobRunner` một việc một lúc: `start` (66), `status` (49), `tail` (60), `stop` (107), `finished_count` (44), `is_running` (41), thuộc tính `label`, `started_at`, `ended_at` | Dùng lại (nền móng bọc thành API việc) |
| `ui/core/kho_ui.py` | 1 131 | Chế độ kho: các hàm trang gọi liệt kê ở mục 8.1 | Phần lớn thuần Python; `bo_file_tai_len` (721) là mẹo Streamlit — bỏ |
| `ui/core/paths.py` | — | `bo_ban_do` (226), `list_ban_do` (245), `sap_xep_to` (241), `tdp_loc` (163), `list_tdp` (112), `rel` (311), `load_script` (26) | Dùng lại |
| `ui/core/thong_bao.py` | — | `cau_loi` (72), `cau_chuoi` (51): đổi lỗi thành câu tiếng Việt không lộ code | Dùng lại ở tầng API |
| `ui/core/tien_trinh.py` | — | `bieu_tuong` (72: ✓ ● ○), `RE_LOI_PY` (29), `mo_goi_kho` (38) | Dùng lại |
| `ui/app.py` | — | Phần dính tới trang: CSS hàng bộ (150–152), thông báo "Đọc bản đồ xong" (216–239), cờ `dia_ban_doi_luot_nay` (620), `dia_ban_chon_cua` (530–590) | Viết lại ở khung ứng dụng mới |

Thư viện vẽ hiện tại: `folium` + `branca` (`MacroElement`, `Template`) + `streamlit_folium.st_folium` — bỏ cả ba khi chuyển; thay bằng Leaflet (folium đang sinh Leaflet 1.9.x, nên giữ dòng 1.9 để mã JS chạy như cũ: `L.svg({pane})`, `renderer._container`, `L.Control.extend`).

### 2.2 Thuần Python dùng lại được (đã có test)

- **BD**: `TRANG_THAI` (35–44), `cac_bo` (63), `ma_bo_tu_ten` (79), `tao_bo` (103), `doi_bo` (129), `dat_bo_chinh` (140), `xoa_bo` (154), `ma_to_thua` (187), `nap_gd1` (192), `duong_dan_gd1` (218), `gop_gd1_theo_tdp` (229), `ngoai_pham_vi` (248), `phu_nhat_ky` (255), `cap_nhat_tu_nhat_ky` (268), `kiem_cap_nhat` (301), `ket_noi_kho` (387), `cap_nhat_tren_kho` (400), `nap_cap_nhat_kho` (405), `luu_cap_nhat_kho` (416), `trang_thai` (434), `ghep` (454), `danh_sach_quy_chu` (488), `ghep_hai_bo` (585), `geojson` (639), `khung_bao_wgs84` (669), `danh_sach_dgn` (684), `danh_sach_dgn_kho` (731), `xoa_to` (738), `viec_doc` (827), `trang_thai_doc` (844), `ket_qua_doc` (910), `tom_tat_ket_qua` (966), `log_gon` (988), `tien_do_doc` (773).
- **QC**: `doc_nhat_ky` (74), `ghi_nhat_ky` (89), `moi_nhat` (118), `ap_dung` (155), `xep_ghi` (209), `trang_thai` (218), `moc_doc` (43), `COT_SUA` (33).
- Hàm còn trong BD nhưng **giao diện không gọi nữa** (giữ, không cần endpoint): `doi_chieu` (521), `so_sanh_bo` (620), `dem_trang_thai` (510), `xoa_dgn` (749), `nap_cap_nhat` / `luu_cap_nhat` (276 / 328 — bảng `CAP_NHAT_THUA.xlsx` trên máy, chỉ còn dùng khi chuyển dữ liệu lên kho), `scripts/ban_do/kml.py`.

### 2.3 Dính Streamlit — phải viết lại

Toàn bộ V: 10 hàm `st.cache_data` + 1 `st.cache_resource`, 1 `st.fragment(run_every='3s')`, 17 `st.rerun()`, 5 `st.stop()`, 4 popover, 2 expander, 2 nhóm `st.tabs`, 1 `st.dataframe(on_select='rerun')`, 1 `st.file_uploader(on_change=…)`, HTML chèn tay qua `st.markdown(unsafe_allow_html=True)`, `st_folium(...)`. Lớp `BanDoTuongTac` là một `MacroElement` của branca: template Jinja chèn CSS vào `<head>` iframe và một IIFE JavaScript nhận dữ liệu qua `tojson`.

### 2.4 Logic nghiệp vụ đang nằm trong V — phải tách thành service Python (không phải phần vẽ)

| Hàm / đoạn trong V | Dòng | Nội dung nghiệp vụ |
|---|---|---|
| `_tj` | 775–791 | Nạp tờ của một bộ (máy: file + mtime; kho: ID + phiên bản); lỗi JSON / kho → tờ rỗng mang `loi` (câu báo, không traceback) |
| `_dgn_doi_so` | 794–797 | Đối số `--dgn`: đường dẫn máy, hoặc `kho:<đường dẫn trong địa bàn>` |
| `_chay_doc` | 800–809 | Dựng lệnh đọc (máy / bọc `chay_tren_kho.py`), `extra_env GTDD_DIA_BAN`, nhớ `dot_doc` để dọn raw khi dừng |
| `_bat_dau_doc` | 817–870 | Nhận file tải lên: chốt địa bàn đổi ở tab khác, chốt đang có việc chạy, chỉ lấy tên trần, ghi đè cùng tên, kho: tải lên kèm tiến độ, máy không đọc được thì chỉ lưu, quy tắc `--to` |
| `_huy_doc`, `_huy_doc_kho` | 892–905, 873–889 | Dừng: `runner.stop()` + tắt MicroStation theo file PID + xóa raw dở; kho: tắt riêng script theo pha vùng tạm |
| `_khoa_ds` + `_ds_dgn` | 919–923, 912–916 | Khóa nhớ bảng file = (tên, mtime) mọi `.dgn` + mọi JSON + số việc đã xong |
| trong `_khoi_dgn` | 1068 | `can_doc` = file có trạng thái thuộc `CAN_DOC` |
| trong `_khoi_dgn` | 1095–1148 | Trạng thái lần đọc: đang đọc gì, kết quả, danh sách lỗi (tối đa 20), bảng chi tiết sắp tăng theo số tờ (1137–1143) |
| trong `_khoi_dgn` | 1152–1160 | Dựng bảng file (cột, "Đang đọc…", rút gọn danh sách tờ quá 8) |
| trong `_khoi_dgn` | 1178–1180 | Quy tắc ô *Số tờ* khi đọc lại đúng một file (không áp cho file tổng nhiều tờ) |
| đổi địa bàn | 1222–1227 | Bỏ tờ / thửa đang mở, thửa tô đỏ, lựa chọn Cần quy chủ, cảnh báo xung đột của địa bàn cũ |
| gộp Bước 1 | 1308–1338 | Phiên Bước 1 mới nhất mỗi TDP (`dot_theo_tdp`), khóa nhớ dùng `QC.moc_doc`, đếm thửa theo tờ của TDP |
| `_nhan_to` | 1341–1347 | Nhãn tờ: `81 (cả 2 bộ)` / `82 (chỉ <bộ>)` / `81` + ` · N thửa <TDP>` |
| bảng cập nhật | 1371–1394 | Kho: bảng `CAP_NHAT_THUA` + phủ bản vừa lưu (`cn_vua_luu`); máy: nhật ký phủ lên Bước 1 |
| ghép | 1396–1406 | Tờ không có ở bộ chính → tờ rỗng; ghép bộ phụ + `ghep_hai_bo` |
| chọn thửa | 1439–1461 | Từ cú bấm → thửa mới nhất; thửa bộ phụ đã ghép → chuyển sang thửa bộ chính; chưa ghép → thẻ "chỉ có ở bộ phụ" |
| `_dt_gop`, `_bang_dgn` | 1473–1505 | Quy tắc gộp dòng diện tích, bảng hai cột bộ phụ / bộ chính, ô khác nhau |
| `_quy_chu_may` | 1508–1550 | Lưu quy chủ chế độ máy: chỉ ô đổi (so sau chuẩn hóa) → nhật ký → xếp ghi nền |
| lưu quy chủ kho | 1670–1725 | Giá trị khởi tạo, kỳ vọng, xung đột, bỏ "Đã xác minh" khi xóa tên chủ |
| Cần quy chủ | 1571–1615 | Danh sách, gom theo tờ, nhãn mục, kiểm tờ đã đọc / thửa có trên bản vẽ trước khi mở |

---

## 3. Bố cục và thành phần (từ trên xuống)

Trang không có tiêu đề riêng (tên trang do thanh điều hướng). Trước khi vào trang, `ui/app.py` đã chặn: chưa chọn địa bàn (640–645), chế độ kho chưa đăng nhập (630–633), Gmail chưa được chia sẻ địa bàn (635–638).

### 3.0 Trạng thái đầu trang (trước khi chia tab)

| Tình huống | Hiện gì (nguyên văn) | Dòng |
|---|---|---|
| Chế độ máy, dữ liệu còn **nằm phẳng** (`.dgn` / JSON ở gốc, chưa chia bộ) | `st.warning`: *Dữ liệu bản đồ đang nằm phẳng (N file .dgn, M tờ). Từ nay bản đồ chia theo **bộ** (trước / sau quy hoạch…) để chồng lớp so sánh. Bấm để chuyển toàn bộ vào bộ "<tên>" (<đường dẫn>) — đổi chỗ file, không chép, vài giây.* + nút chính **Chuyển vào bộ "<tên>"** → toast *Đã chuyển N .dgn, M tờ*. Trang **dừng ở đây** (không vẽ gì khác) | 731–741 |
| Chế độ kho, lỗi đọc kho | `st.error`: *Không đọc được bản đồ trên kho: <câu lỗi>* | 758–759 |
| Chưa có bộ nào | Chỉ khối quản lý (mục 3.2), trong đó `st.info`: *Chưa có bộ bản đồ nào. Bấm ＋ để thêm bộ (ví dụ "Trước quy hoạch" / "Sau quy hoạch") rồi tải .dgn vào.* Không chia tab | 1232–1235, 998 |
| Có bộ, chưa có tờ nào | Khối quản lý + `st.warning` máy: *Chưa có tờ nào được đọc. Tải file .dgn ở trên, hoặc chép vào <thư mục .dgn bộ chính> rồi bấm "Đọc … file cần đọc" ở khối trên.* · kho: *Chưa có tờ nào trên kho. Tải file .dgn lên ở trên (đọc cần MicroStation trên máy này).* Không chia tab | 1236–1240 |
| Bình thường | Hai tab: **:material/map: Bản đồ** và **:material/folder_open: Quản lý bản đồ** (key `trang_ban_do_tab`, giữ tab đang xem qua các lượt vẽ lại). Đang đọc thì tab Bản đồ có `st.info`: *Đang đọc bản đồ — tiến độ và nút dừng ở tab **Quản lý bản đồ**.* | 1246–1250 |

### 3.1 Tab "Bản đồ"

Chia hai cột tỉ lệ 7 : 3 (`gap='small'`, 1314). Trái: bản đồ cao **560 px**. Phải: khung cao 560 px tự cuộn (key `cot_phai`, 1317).

Lỗi hiện ở **đầu cột bản đồ**: *Không đọc được kết quả Bước 1 trên kho: …* (1332, không dừng trang) · *Không đọc được bảng cập nhật trên kho: …* (1377, dừng trang) · *Không đọc được nhật ký quy chủ <đường dẫn>: …* (1391, dừng trang) · *Tờ N (<tên bộ>): <lỗi>* (1398, 1404; tờ khác vẫn chọn được). "Dừng trang" ở đây = phần còn lại của tab Bản đồ không vẽ, tab Quản lý vẫn dùng được.

#### 3.1.1 Cột trái — bản đồ Leaflet (toàn bộ chạy trong trình duyệt, V 157–703)

**Khởi tạo** (1420–1429): tâm = tâm khung tờ (mặc định `[21.27, 106.1]`), zoom 17, `max_zoom` 22, không lớp nền mặc định, không ghi nguồn (`attributionControl=False`), thước tỉ lệ chỉ mét (680).

**Nền** (`NEN`, 41–48; chọn ở nút *Loại bản đồ*):

| Tên (nguyên văn) | URL tile | Zoom gốc | Là vệ tinh |
|---|---|---|---|
| Vệ tinh (Google) — **mặc định** | `https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}` | 20 | có |
| Vệ tinh (Esri) | `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}` | 18 | có |
| Đường phố (Google) | `https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}` | 20 | không |
| Đường phố (OpenStreetMap) | `https://tile.openstreetmap.org/{z}/{x}/{y}.png` | 19 | không |
| Không nền | (rỗng) | 19 | không |

`L.tileLayer(url, {maxZoom: 22, maxNativeZoom: <zoom gốc>})` (193). Tile Google là địa chỉ không chính thức — người dùng chốt 23/10/2026 chỉ dùng nội bộ (chú thích 38–40).

**Hai lớp thửa**, mỗi lớp một pane + renderer SVG riêng (198–200): `pPhu` z 405, `pChinh` z 410.

- **Bộ chính** (`kieu`, 203–209) — theo lựa chọn *Màu trạng thái*:

| Chế độ màu | Viền | Tô |
|---|---|---|
| Tô trong thửa (`to`, mặc định) | trắng trên nền vệ tinh / `#333333` nền khác, nét 1.5 | màu trạng thái, đục .35 |
| Viền thửa (`vien`) | màu trạng thái, nét 2.5 | màu trạng thái, đục .08 |
| Tắt (`tat`) | trắng / `#333333`, nét 1.5 | trắng, đục .05 |
| Thửa trạng thái **TDP khác** (mọi chế độ) | `#e0e0e0` vệ tinh / `#b0bec5`, nét 1 | màu trạng thái, đục .12 (chế độ `to`) hoặc .04 |

  Thửa **đã cập nhật từ bản đồ** (`da_cap_nhat`): viền nét đứt `6 4`. Rê chuột: nét 4 màu `#ffeb3b`. Thửa tìm thấy (tô đỏ): viền + tô `#ff1744`, nét 4, đục .3.
- **Bộ phụ** (`kieuPhu`, 210–213): chỉ viền màu của bộ, nét 2.2, nét đứt dài `9 5`, không tô (tô đục .18 khi đang gạt so sánh). Rê chuột: nét 4.
- **Màu trạng thái** (BD 35–44, thứ tự này cũng là thứ tự chú giải): Đã xác minh `#2962ff` · Có chủ `#00c853` · Chưa có chủ `#ff9100` · Đất UBND `#aa00ff` · Cần rà soát `#e91e63` · Khác `#8d6e63` · Không có trong danh sách phân loại `#9e9e9e` · TDP khác `#cfd8dc`.
- **Nhãn trên thửa** (`nhan`, 253–258; `veLai`, 259–297): `divIcon` lớp `nhan-thua` đặt ở tâm thửa, không bắt chuột. Dòng 1 số thửa (đậm 11 px) khi bật *Hiện số thửa*; dòng 2 tên chủ (thường 10 px) khi bật *Hiện tên chủ* và thửa không phải "TDP khác". Chữ trắng bóng đen trên nền vệ tinh, đen bóng trắng nền khác. Nhãn bộ phụ: chỉ số thửa, màu của bộ, đặt lệch lên trên 12 px so với nhãn bộ chính (để hai số không đè nhau).
- **Tooltip** (`moTa`, 221–227; `sticky`): `Thửa <số|?> · tờ <tờ>[ · <tên bộ phụ>]` / `<chủ | (chưa có chủ)>` / `<loại đất> <diện tích nhãn | diện tích tính> m²` rồi với bộ chính: ` · <trạng thái>[ · TDP <tdp>][ · đã cập nhật <lúc>]` và nếu có bộ phụ: `Khác <bộ phụ>: <lý do>` hoặc `Không có ở <bộ phụ>`; với bộ phụ: `Khác <bộ chính>: …` / `Giống <bộ chính>` / `Không có ở <bộ chính>`. "Chủ" = chủ xác minh → chủ Bước 1 → chủ ghi trên bản vẽ (BD 654).
- **Thửa hiện / ẩn** (`hienThi`, 248–252): bộ chính hiện khi lớp chính bật **và** trạng thái không bị ẩn ở chú giải **và** không (bật *Chỉ thửa chưa cập nhật* mà thửa đã cập nhật) **và** không (bật *Chỉ thửa khác nhau* mà thửa giống bộ phụ). Bộ phụ hiện khi có bộ phụ, lớp phụ bật và không bị lọc "chỉ khác nhau". "Khác" = không có thửa đối ứng, hoặc có mà có lý do khác (`khac`, 247).

**Điều khiển trên bản đồ** (nhãn / title nguyên văn):

| Vị trí | Thành phần | Chi tiết | Dòng |
|---|---|---|---|
| Trên-phải | Ô tìm | chữ đệm *Số thửa hoặc tờ_thửa (145_74)*, rộng 270 px, kính lúp bên phải; Enter để tìm; xóa hết chữ thì bỏ tô đỏ | 392, 693–694 |
| Trên-phải | Nút tròn cài đặt | title *Cài đặt bản đồ (S)*; bật / tắt bảng dưới | 393, 404 |
| Trên-phải | Dòng báo đỏ dưới ô tìm | xem "Tìm thửa" bên dưới | 394 |
| Trên-phải | Bảng cài đặt (mặc định ẩn) | nhãn *Màu trạng thái (<tên bộ chính>)* + ô chọn *Tô trong thửa* / *Viền thửa* / *Tắt*; **chú giải**: mỗi trạng thái một chip màu `<trạng thái>: <số thửa trên tờ>`, title *Bấm để ẩn / hiện* (ẩn thì gạch ngang, mờ); ô đánh dấu *Hiện số thửa*, *Hiện tên chủ*, *Chỉ thửa chưa cập nhật*; câu *Viền nét đứt: thửa đã cập nhật từ bản đồ.* | 395–402, 285–294 |
| Trên-trái (dưới nút zoom) | Thanh 4 nút biểu tượng | *Toàn màn hình (F, Esc để thoát)* · *Bảng thửa bên phải khi toàn màn hình (P): ẩn để xem trọn bản đồ, bấm thửa thì tự hiện* · *Về trọn tờ đang mở* · *Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất)* | 594–623 |
| Trên-trái | Nút *Lớp bản đồ (L)* → hộp **Bộ bản đồ** | Mỗi bộ một dòng: nút mắt (title *Ẩn / hiện*), ô màu, tên, `N thửa · bộ chính` / `N thửa · chỉ viền`. Có bộ phụ: ô đánh dấu *Số thửa của <bộ phụ>*, *Chỉ thửa khác nhau (N)*, *Gạt so sánh: trái <bộ phụ>, phải <bộ chính> (W)*. Không có bộ phụ của tờ: *Chưa có bộ bản đồ thứ hai của tờ này để so sánh. Thêm bộ ở tab "Quản lý bản đồ".* Nút sáng khi đang gạt / lọc / tắt một lớp | 427–457, 414–426 |
| Trên-trái | Nút *Loại bản đồ (B)* → hộp chọn nền | 5 mục kèm ảnh mẫu (tile mức 15 tại tâm tờ, `tileMau` 461–467); mục đang chọn viền xanh | 469–492 |
| Dưới-phải | Nút **?** (title *Hướng dẫn (?)*) | Bảng hai cột *Nút trên bản đồ* (`NUT`, 503–508) và *Phím tắt* (`PHIM`, 495–502) + câu *Phím tắt dùng được cả khi chưa bấm vào bản đồ, trừ lúc đang gõ trong ô nhập. Bộ phụ chỉ vẽ viền (nét đứt dài); bộ chính tô màu trạng thái.* | 510–529 |
| Dưới-trái | Thước tỉ lệ | chỉ mét | 680 |

Bấm vào chỗ trống bản đồ đóng các hộp Lớp / Nền / Hướng dẫn (454, 486, 526).

**Tìm thửa** (`timThua`, 307–328; `tachToThua`, 302–306): chuỗi có ≥ 2 số → (tờ, thửa) (`145_74`, `145-74`, `tờ 145 thửa 74`); một số → thửa của tờ đang mở. Thông báo: *Không có tờ X* · *Đang mở tờ X…* (đổi tờ rồi tìm tiếp, cờ `timSau`) · *Thửa N chỉ có ở <bộ phụ>* (phóng tới thửa bộ phụ) · *Không thấy thửa N trên tờ này* · *Thửa N: <chủ | (chưa có chủ)> · <trạng thái>* (tô đỏ, phóng tới, `maxZoom` 20). Chỉ tìm trong các thửa đang hiện.

**Gạt so sánh** (`capNhatSwipe` 332–354, `taoSwipe` 355–377): thanh dọc kéo được (núm `⇔`), trái là bộ phụ, phải là bộ chính, làm bằng `clip-path` trên phần tử SVG của từng renderer; nhãn thửa ẩn theo bên; hai nhãn tên bộ ở đầu thanh; vị trí thanh 2–98 % lưu lại.

**Phím tắt** (`PHIM` 495–502, `phim` 545–567) — không nhận khi đang gõ trong ô nhập / vùng soạn thảo / ô chọn đang mở, hay giữ Ctrl / Alt / Meta:

| Phím | Tác dụng |
|---|---|
| Space | Về trọn tờ đang mở (trừ khi tiêu điểm đang ở nút, ô đánh dấu, radio, tiêu đề khối gập, tab… — khi đó Space thuộc về phần tử đó, `spaceCuaPhanTu` 538–544) |
| T | Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất) |
| F | Toàn màn hình |
| P | Ẩn / hiện bảng thửa bên phải (khi toàn màn hình) |
| / | Nhập ô tìm thửa |
| L | Bảng lớp |
| W | Bật / tắt gạt so sánh hai bộ (chỉ khi có bộ phụ) |
| B | Chọn nền bản đồ |
| M | Đổi cách tô màu trạng thái (to → vien → tat → to) |
| N | Bật / tắt số thửa |
| H | Bật / tắt tên chủ |
| U | Chỉ thửa chưa cập nhật |
| S | Bật / tắt bảng cài đặt |
| ? | Bảng hướng dẫn |
| Esc | Đóng hộp đang mở; đang gõ trong ô thì rời ô; đang toàn màn hình thì thoát; không thì bỏ tô đỏ thửa tìm |
| + / −, ← ↑ → ↓ | Của Leaflet |

**Toàn màn hình** (`datFull` 657–676): bản đồ phủ cửa sổ; nếu bật bảng thửa thì bản đồ chiếm `100vw − 30vw`, cột phải ghim bên phải rộng `30vw` cao `100vh`, tự cuộn, có nút **×** (title *Ẩn bảng thửa (P) — bấm thửa hoặc nút bảng trên bản đồ để hiện lại*). Bấm thửa khi bảng đang ẩn thì bảng tự hiện (`hienCotKhiBam`, 246). Trạng thái `full` / `cot` lưu lại nên đổi tờ vẫn giữ toàn màn hình.

**Khung nhìn**: mỗi lần dừng kéo / zoom lưu `{lat, lng, z, to}` (682). Khi bản đồ dựng lại (700–701): nếu khung nhìn đã lưu là của **đúng tờ đang mở** thì khôi phục; tờ khác thì về trọn tờ (`fitBounds` khung tờ, đệm 20 px). Tức là: vẽ lại cùng tờ (bấm thửa, lưu) giữ nguyên chỗ đang xem; đổi tờ thì thấy trọn tờ mới.

**Lựa chọn lưu trong trình duyệt**: `localStorage['gtdd_ban_do']` = đối tượng `CAI` (168–169, 182–185) — xem mục 4.4.

#### 3.1.2 Cột phải (trong khung `cot_phai`)

Từ trên xuống:

1. **Ô *Tờ bản đồ*** (selectbox key `to_hien`, 1350): danh sách = hợp tờ của **mọi bộ**, sắp tăng theo số (`paths.sap_xep_to`); nhãn do `_nhan_to` (1341–1347): `81 (cả 2 bộ)`, `82 (chỉ Trước quy hoạch)`, địa bàn một bộ chỉ `81`; đang lọc TDP thêm ` · N thửa <TDP>`. Đổi tờ → bỏ thửa đang chọn (1351–1353).
2. **Ô *So với bộ*** (key `bo_phu`, 1356–1366) — chỉ khi địa bàn có ≥ 2 bộ; cùng hàng với ô Tờ (tỉ lệ 3 : 2). Mục đầu *Không so sánh*, rồi các bộ không phải bộ chính; mặc định bộ phụ đầu tiên; lựa chọn nhớ ở `bo_phu_nho`. Chỉ một bộ: thay bằng chú thích *Bộ chính: **<tên>** · chưa có bộ thứ hai* (1369).
3. **Thẻ *Cần quy chủ*** (viền, key `the_quy_chu`, 1574–1615) — chỉ hiện khi địa bàn có ít nhất một phiên Bước 1:
   - Tiêu đề `**Cần quy chủ** · <còn>/<tổng>` (còn = thửa chưa quy chủ; tổng = mọi thửa cần quy chủ trong phạm vi TDP).
   - Công tắc *Ẩn đã quy chủ* (mặc định bật, key `qc_an_xong`).
   - Không còn dòng nào: `st.success` *Không còn thửa nào cần quy chủ.*
   - Ô **Tờ** (nhãn ẩn, key `qc_to`): mục `Tờ 81 · 3 thửa`, thêm ` (chưa có bản đồ)` nếu tờ chưa đọc. Ô này tự theo ô *Tờ bản đồ* mỗi khi tờ đang xem đổi; người dùng tự chọn tờ khác thì giữ tới lần đổi sau.
   - Ô **Thửa** (nhãn ẩn, key `qc_thua`): mục đầu *Chọn thửa…*, mỗi thửa `<số thửa> · <mã loại đất> · <diện tích> m² · <sheet>` + ` · đã quy chủ: <tên>`.
   - Chọn một thửa (1598–1615): tờ chưa đọc ở bộ chính → `st.warning` *Tờ N chưa được đọc từ file bản đồ (<bộ chính>) nên chưa mở được trên bản đồ.*; thửa không có trên bản vẽ → *Thửa <mã> có trong Bước 1 nhưng không có trên bản vẽ tờ N (xem đối chiếu "Trong Bước 1, không thấy trên bản đồ" ở cuối trang).* (câu này trỏ tới bảng đã bỏ 03/11/2026 — Phụ lục A); còn lại → mở thẻ thửa đó, tô đỏ + phóng tới trên bản đồ, đổi tờ nếu cần. Chọn lại *Chọn thửa…* rồi chọn đúng thửa cũ vẫn mở được.
4. **Thẻ thửa** (viền, key `the_thua`, 1618–1738) — ba dạng:
   - **Chưa chọn thửa**: biểu tượng `touch_app` + *Bấm vào một thửa trên bản đồ để xem và cập nhật.*; có bộ phụ thì thêm chú thích *Viền <bộ phụ> nét đứt dài; bảng lớp (nút ▣ bên trái) để bật/tắt từng bộ, gạt so sánh.*
   - **Thửa chỉ có ở bộ phụ** (1619–1630): tiêu đề `Tờ N · thửa M|(không số)` + nhãn màu bộ phụ *chỉ có ở <bộ phụ>* + nút 📍; chú thích *Không ghép được với thửa nào của <bộ chính> (theo số thửa hay vị trí). Không có thông tin Bước 1 và không cập nhật được ở đây.*; mục *Bản đồ · <bộ phụ>*: Chủ ghi trên bản đồ, Loại đất, Diện tích (hoặc Diện tích nhãn + Diện tích tính), Địa chỉ, Cảnh báo. **Không có tab, không có ô nhập.**
   - **Thửa bộ chính** (1636–1738): tiêu đề `Tờ N · thửa M|(không số)` + nhãn tròn màu trạng thái ghi tên trạng thái; nút 📍 (`location_on`, help *Mở vị trí thửa trong Google Maps (ảnh vệ tinh)*) mở `https://www.google.com/maps?q=<lat>,<lon>&t=k`. Dưới là hai tab, key theo thửa (`the_tab_<tờ>_<thửa>`): mở thửa khác thì về tab đầu, tự lưu xong giữ tab đang xem.

**Tab *:material/info: Thông tin*** (mở sẵn, 1727–1738):
- Thửa có lý do rà soát → `st.warning` ghi lý do.
- Mục **BƯỚC 1** (thửa có trong Bước 1): Mã tờ-thửa · Chủ · Loại đất (`<mã> | <tên>`) · Diện tích (`X m²`) · Địa chỉ · Sheet · Tổ dân phố (`<TDP>` + ` (có cả ở <TDP khác>)` khi trùng). Không có trong Bước 1 → một dòng *Không có trong danh sách phân loại*. Giá trị trống hiện `—`.
- Mục **BẢN ĐỒ** (`_bang_dgn`, 1478–1505):
  - Không so sánh: tiêu đề *Bản đồ · <bộ chính>*; dòng Số thửa, Chủ ghi trên bản đồ, Loại đất, Diện tích (một dòng khi diện tích nhãn = diện tích tính, không thì *Diện tích nhãn* + *Diện tích tính*), Số khác, Cảnh báo — dòng trống bị bỏ, trừ *Chủ ghi trên bản đồ* và *Loại đất* luôn hiện.
  - Có bộ phụ: tiêu đề *Bản đồ · cùng số thửa* hoặc *Bản đồ · ghép theo vị trí (thửa N của <bộ phụ>)*, kèm ` · K khác` (đậm, cam) hoặc ` · giống nhau`; không có thửa đối ứng: *không có ở <bộ phụ>* (đỏ). Bảng ba cột: nhãn | bộ phụ (tiêu đề màu của bộ) | bộ chính; ô hai bên khác nhau nền vàng `#fff7d6` chữ đậm. Chú thích *Chữ ghi trên bản vẽ của từng bộ, không phải kết quả Bước 1.*

**Tab *:material/edit: Quy chủ*** (1647–1725):

| Điều kiện | Hiện gì |
|---|---|
| Thửa không có số (không có mã tờ-thửa) | `st.info` *Thửa không có số trên bản vẽ nên không có khóa để cập nhật. Đọc lại tờ hoặc sửa file .dgn.* — không có ô |
| Trạng thái "TDP khác" | `st.info` *Thửa thuộc TDP **<tên>** — ngoài phạm vi đang làm. Đổi *Thôn / TDP* ở thanh bên để cập nhật.* — không có ô |
| Bước 1 chưa có chủ | `st.warning` *Bước 1 chưa có chủ — cần điền từ thực địa.* rồi các ô |
| Bước 1 đã có chủ | chú thích *Bước 1 đã có chủ **<tên>** (sheet <sheet>) — chỉ sửa tên nếu thực địa khác.* rồi các ô |
| Chế độ máy, thửa không có trong file phân loại | `st.info` *Thửa không có trong file phân loại Bước 1 nên không có dòng để ghi tên chủ — thêm thửa vào Excel TDP rồi chạy lại Bước 1.* — không có ô (1514–1516) |

Các ô (cả hai chế độ): ô chữ **Chủ sử dụng xác minh** (chữ đệm *Gõ tên chủ sử dụng rồi Enter*) và vùng chữ **Ghi chú** (cao 70 px). Chế độ máy có dấu ? : *Ghi vào cột Tên chủ — sheet "<sheet>" (và TỔNG HỢP) của file phân loại phiên <phiên>* / *Ghi vào cột Ghi chú — …*. **Không có nút Lưu**: rời ô / Enter mà giá trị (sau chuẩn hóa NFC + bỏ khoảng trắng đầu cuối) khác lúc mở thẻ thì lưu ngay.

Dòng cuối tab:
- Máy: `[Đang ghi vào file phân loại… · ]Tự lưu khi đổi ô · sửa lần cuối lúc <giờ>` hoặc `… · chưa sửa trên bản đồ`; lỗi luồng nền hiện `st.warning` phía trên (1546–1550).
- Kho: *Tự lưu khi đổi ô · cập nhật lúc <giờ>* hoặc *Tự lưu khi đổi ô · chưa cập nhật* (1725); cảnh báo xung đột của lần lưu trước hiện trên các ô (1685–1687).

Giá trị điền sẵn: máy = cột **Tên chủ** / **Ghi chú** của dòng Bước 1 (đã phủ nhật ký); kho = bản ghi `CAP_NHAT_THUA` của thửa, chưa có bản ghi thì ô chủ điền sẵn tên chủ Bước 1 (Tên chủ, không có thì Thông tin chủ) — mở thẻ **không** tự lưu.

### 3.2 Tab "Quản lý bản đồ" (`_khoi_dgn`, 968–1215)

1. **Dòng chú thích đầu khối** (973): `File bản đồ (.dgn) của địa bàn — N bộ, M tờ đã đọc` (kho: `… trên kho — …`), thêm ` · ĐANG ĐỌC` khi đang đọc.
2. **Hàng bộ** (một hàng ngang, key `hang_bo_dgn`, 991–1059):
   - Ô chọn **bộ đang thao tác** (nhãn ẩn *Bộ đang thao tác*, key `bo_dgn`): mục `<tên> · N tờ` + ` · bộ chính`.
   - Popover chỉ biểu tượng **＋** (help *Thêm bộ*; **khóa khi đang đọc**): ô *Tên bộ (ví dụ Sau quy hoạch)* (help *Tên thư mục tự đặt theo tên, bỏ dấu: "Sau quy hoạch" → sau_quy_hoach*), ô chọn màu *Màu viền khi là bộ phụ*, nút chính **Tạo bộ**. Hai ô được gợi ý sẵn bộ kế tiếp (tên chưa dùng trong `BAN_DO_BO_TEN` = Trước quy hoạch → Sau quy hoạch; màu `BAN_DO_BO_MAU[số bộ % 5]`). Lỗi hiện đỏ trong hộp (*Tên bộ phải có ít nhất một chữ hoặc số*, *Đã có bộ tên "X"*, lỗi kho). Tạo xong ô chọn bộ nhảy sang bộ mới.
   - Popover chỉ biểu tượng **⚙** (help *Sửa bộ "<tên>": tên, màu viền, bộ chính, bỏ bộ*; **khóa khi đang đọc**), chỉ khi đã có bộ:
     - *Tên hiển thị của bộ* + *Màu viền* → nút **Lưu tên/màu** (khóa khi cả hai chưa đổi).
     - Radio *Chọn bộ chính* (mọi bộ) → nút chính **Đặt làm bộ chính** (chỉ hiện khi chọn bộ khác bộ chính hiện tại); đổi xong bỏ thửa đang chọn.
     - Phần bỏ bộ: kho → chú thích *Xóa bộ trên kho: nhờ quản trị (Drive).*; đang là bộ chính mà còn bộ khác → *Bộ chính không bỏ được khi còn bộ khác: đổi bộ chính trước.*; còn lại → chú thích *Bỏ bộ: dời **toàn bộ** file .dgn của bộ sang `dau_vao/ban_do/_cu_<giờ>/` (không xóa — chép về `dau_vao/ban_do/<bộ>/` là dùng lại) và bỏ N tờ đã đọc (đọc lại được từ .dgn).* (+ * CAP_NHAT_THUA.xlsx (theo địa bàn) giữ nguyên.* khi là bộ chính) và nút **Bỏ bộ, dời .dgn sang _cu_** — **bấm là làm ngay, không có bước xác nhận thứ hai** (1048–1056).
   - Chế độ kho thêm (`_hang_kho`, 955–965): nút biểu tượng ↻ (help *↻ Đọc lại kho — đọc lại bộ, tờ và file .dgn trên kho (tự đọc lại sau 1 phút)*) và nút liên kết biểu tượng thư mục (help *Mở ban_do/ trên Drive*, chỉ khi lấy được URL).
3. **Hàng tải lên** (hai cột 3 : 1, 1071–1085):
   - Ô tải file nhãn `Tải file .dgn vào bộ "<tên>"` (kho: `Tải file .dgn lên kho vào bộ "<tên>"`), chỉ nhận đuôi `.dgn`, nhiều file; help *Chọn là đọc ngay[ trên máy này]; cùng tên thì thay file cũ và đọc lại.* hoặc *Máy này chỉ lưu file, không đọc; cùng tên thì thay file cũ.*; **khóa khi đang đọc**. Chọn file xong là xử lý ngay (không có nút), ô trống lại.
   - Ô chữ *Số tờ (tùy chọn)* (key `so_to_nhap`, **khóa khi đang đọc**); help *Bỏ trống = số đầu tiên trong tên file (dc85-4.dgn → 85). Chỉ dùng khi tải lên đúng 1 file, hoặc chọn đúng 1 dòng ở bảng file rồi bấm "Đọc lại 1 file đã chọn thành tờ N" (tờ thật khác số trong tên file); file đã đọc ra nhiều tờ (file tổng) không nhận số tờ. Ô tự xóa sau lần đọc đã dùng nó.*
   - Ngay dưới hàng này, khi máy không đọc được `.dgn` (`DOC_DUOC` sai, 728, 1072–1073): `st.info` *<lý do>. Tờ đã đọc vẫn xem và cập nhật được; tải .dgn lên thì chỉ lưu file, đọc ở máy Windows.* — lý do là *Máy này không phải Windows — đọc .dgn cần máy Windows có MicroStation V8i* hoặc *Máy này thiếu thư viện pywin32 (cần để điều khiển MicroStation) — nhờ quản trị cài lại môi trường của app* (`scripts/ban_do/doc_dgn.py:44–45`).
   - Thông báo một lần sau khi xử lý file: đỏ `loi_doc`, xanh dương `tin_doc` (mục 8.3, 8.4, 10.3).
4. **Khối trạng thái lần đọc** (1095–1148) — một trong ba:
   - **Runner đang đọc**: dòng `**Đang đọc bộ "<tên>"**: N file — a.dgn, b.dgn…` (tối đa 8 tên rồi ` …`) hoặc `… mọi file của bộ`; popover **⏹ Dừng** → cảnh báo (máy: *Dừng hẳn lần đọc (kể cả MicroStation ngầm); các tờ đã đọc xong vẫn giữ, tờ đang đọc dở phải đọc lại.* · kho: *Dừng đọc; các tờ đã đọc xong vẫn được đẩy lên kho, tờ đang đọc dở phải đọc lại.*) → nút chính **Xác nhận dừng**; phần tự làm mới 3 giây: dải pha (ví dụ `✓ Đọc (MicroStation) → ● Dựng thửa`), câu đang làm gì kèm thời gian đã chạy — là thanh tiến độ khi đếm được, khung ⏳ khi không; khung gập **Log**.
   - **Đang đọc ngầm** (`.bat`): `st.warning` *Đang có lần đọc bản đồ ngầm (mở bằng xuat_ban_do_ngam.bat) — nút Đọc / Bỏ / tải .dgn khóa tới khi xong. Tiến độ hiện ở cửa sổ đen của lần đọc đó; cần dừng thì báo quản trị.*
   - **Việc gần nhất của runner là Đọc bản đồ** (đã xong / dừng): câu kết quả `Bộ "<tên bộ đã đọc>" — <câu> · <thời gian>` mức xanh / vàng / đỏ; danh sách lỗi (tối đa 20) `- **<file | tờ>**: <lý do> — *cách xử lý:* <gợi ý>`, quá 20 thêm *… và N lỗi nữa (xem log).*; kho có xung đột: `st.warning` *Lưu lên kho: <dòng "Đẩy lên…"> — xem log để biết file nào.*; đọc > 1 tờ: khung gập *Chi tiết N tờ* (bảng cột Tờ, File, Thửa, Có số thửa, Tờ ghi — help *"Tổng số thửa" ghi dưới khung tờ — đối chiếu với cột Có số thửa* —, Cảnh báo, Lỗi; tăng dần theo số tờ); khung gập **Log lần đọc vừa rồi**. Khối này còn nguyên tới khi runner chạy việc khác.
   - Khung log (`_khung_log`, 943–952): công tắc *Log đầy đủ*; nội dung dạng chữ đơn (80 dòng cuối của log gọn, hoặc 400 dòng cuối khi bật đầy đủ; rỗng thì *(chưa có log)*); nút **⬇ Tải file log** (file `.txt` UTF-8 có BOM, tên theo file log, mặc định `doc_ban_do.txt`).
5. **Bảng file `.dgn` của bộ** (1151–1197), chọn nhiều dòng; cao tối đa 420 px:

   | Cột | Nội dung |
   |---|---|
   | File | tên file |
   | Trạng thái | *Đã đọc* / *Chưa đọc* / *Cần đọc lại* / *Lỗi*; trong lúc runner đọc bộ này: *Đang đọc…* cho các file thuộc lần đọc |
   | Tờ | danh sách tờ đọc từ file; quá 8 tờ: `N tờ: a, b, c, d, e, f …` |
   | Thửa | tổng số thửa các tờ |
   | Đọc lúc | `YYYY-MM-DD HH:MM` |
   | Dung lượng | `x.x MB` / `N KB` |
   | File sửa lúc | `YYYY-MM-DD HH:MM` |
   | Lỗi | ghép `; `, cắt 200 ký tự |

   Hàng nút dưới bảng (key `hang_nut_dgn`):
   - **Đọc N file cần đọc** (nút chính, biểu tượng ▶, help *Chưa đọc, cần đọc lại (file mới hơn lần đọc) hoặc lỗi*) — khóa khi đang đọc / không có file cần đọc / máy không đọc được.
   - **Đọc lại N file đã chọn** — nhãn thành **Đọc lại 1 file đã chọn thành tờ <số>** khi chọn đúng 1 dòng, ô *Số tờ* có chữ và file đó chưa đọc ra nhiều tờ; help *Chọn đúng 1 file: dùng cả ô "Số tờ (tùy chọn)" ở trên nếu đã gõ (trừ file tổng nhiều tờ)*; khóa khi đang đọc / chưa chọn dòng / máy không đọc được.
   - **Đọc lại tất cả** (help *Đọc lại mọi file của bộ qua MicroStation, ghi đè tờ đã có*) — khóa khi đang đọc / máy không đọc được.
   - Lỗi khởi chạy hiện đỏ ngay dưới (ví dụ đang chạy việc khác).
   - Bộ chưa có file: `st.info` *Bộ "<tên>" chưa có file .dgn nào. Tải lên ở trên hoặc chép vào <thư mục>.* (kho: *… chưa có file .dgn nào trên kho. Tải lên ở trên.*)
   - **Không có nút bỏ từng file** (bỏ 04/11/2026).
6. **Tờ không rõ nguồn** (1203–1215): `**N tờ không rõ nguồn** (<lý do>, tờ vẫn hiện trên bản đồ): 81 (DC81.dgn), …` (tối đa 20). Lý do máy: *file .dgn đã bị xóa/đổi tên*; kho: *file .dgn đã đổi tên / không còn trên kho, hoặc tờ đưa lên kho khi chưa ghi nguồn — đọc lại file .dgn của tờ để cập nhật*. Chỉ chế độ máy: popover **Xóa N tờ không rõ nguồn** (khóa khi đang đọc) → *Xóa JSON + dữ liệu thô của các tờ này. Không hoàn tác được.* → nút chính **Xóa hẳn**.

### 3.3 Công tắc — về con số "16 `st.toggle`"

Tìm chuỗi `st.toggle` trong V ra 16 chỗ khớp, nhưng **15 chỗ là `classList.toggle` của JavaScript** (chuỗi "classLi**st.toggle**"), chỉ **1 chỗ là `st.toggle` thật** (946); còn một công tắc Streamlit nữa viết là `q2.toggle` (1579) nên phép tìm không thấy. Liệt kê đủ:

**Công tắc Streamlit (2 chỗ gọi, 3 widget):**

| Nhãn | Key | Dòng | Tác dụng |
|---|---|---|---|
| *Log đầy đủ* | `log_day_du_Log` (lúc đang đọc) và `log_day_du_Log lần đọc vừa rồi` (lúc xong) | 946 | Tắt: chỉ dòng mốc + lỗi (`BD.log_gon`), 80 dòng cuối. Bật: nguyên log, 400 dòng cuối |
| *Ẩn đã quy chủ* | `qc_an_xong` (mặc định bật) | 1579 | Danh sách Cần quy chủ bỏ thửa đã có tên chủ |

**15 chỗ `classList.toggle` trong JS (trạng thái hiển thị của điều khiển trên bản đồ):**

| Dòng | Lớp CSS | Ý nghĩa |
|---|---|---|
| 383 | `.bang.mo` | Mở / đóng bảng cài đặt (theo `CAI.bang`) |
| 384 | `.nut-caidat.bat` | Nút cài đặt sáng khi bảng mở |
| 418 | `.lop-dong.tat` | Dòng bộ gạch ngang khi lớp tắt |
| 425 | `.lop-nut.bat` | Nút Lớp sáng khi đang gạt / lọc khác nhau / tắt một lớp |
| 447 | `.lop-hop.mo` | Mở / đóng hộp Lớp (bấm nút) |
| 482 | `.lbd-hop.mo` | Mở / đóng hộp chọn nền (bấm nút) |
| 491 | `.lbd-muc.chon` | Đánh dấu nền đang chọn |
| 525 | `.hd-hop.mo` | Mở / đóng bảng hướng dẫn (bấm ?) |
| 555 | `.lbd-hop.mo` | Phím B |
| 556 | `.lop-hop.mo` | Phím L |
| 563 | `.hd-hop.mo` | Phím ? |
| 662 (2 lần) | `html.bdk-full`, `html.bdk-full-cot` trên trang cha | Toàn màn hình; toàn màn hình có cột phải |
| 673 | nút Toàn màn hình `.bat` | Nút sáng khi đang toàn màn hình |
| 674 | nút Bảng thửa `.bat` | Nút sáng khi cột phải đang hiện lúc toàn màn hình |

**Công tắc người dùng thấy trên bản đồ (bật / tắt, lưu trong `CAI`)**: Hiện số thửa (`nhan`) · Hiện tên chủ (`ten`) · Chỉ thửa chưa cập nhật (`chuaCN`) · mắt bộ chính (`lop.chinh`) · mắt bộ phụ (`lop.phu`) · Số thửa của bộ phụ (`nhanPhu`) · Chỉ thửa khác nhau (`chiKhac`) · Gạt so sánh (`swipe`) · Toàn màn hình (`full`) · Bảng thửa khi toàn màn hình (`cot`) · Bảng cài đặt (`bang`) · chip chú giải từng trạng thái (`an[]`).

---

## 4. Trạng thái

### 4.1 `st.session_state` (theo phiên trình duyệt)

| Key | Ý nghĩa | Dòng | Ở mô hình mới |
|---|---|---|---|
| `to_hien` (ô), `to_truoc`, `to_doi` | Tờ đang xem; tờ lượt trước (để lấy lại khi nhãn mục đổi); tờ bản đồ / Cần quy chủ yêu cầu đổi ở lượt sau | 1319–1323, 1350–1353, 1432–1435 | Trạng thái trình duyệt (một biến `to`; nên đưa lên URL) |
| `bo_phu` (ô), `bo_phu_nho` | Bộ so sánh; bản nhớ khi rời trang | 1360–1366 | Trạng thái trình duyệt (có thể localStorage) |
| `thua_truoc`, `thua_doi` | Thuộc tính thửa đang chọn (giữ thẻ sau khi lưu); thửa cần mở ở lượt sau | 1351–1355, 1414, 1445 | Trạng thái trình duyệt (`ma_to_thua` đang chọn) |
| `tim_thua` | `{to, thua}` cần tô đỏ khi mở bản đồ | 1408–1411, 1612 | Lời gọi trực tiếp tới component bản đồ |
| `qc_to`, `qc_thua`, `qc_chon_truoc`, `qc_an_xong` | Ô Tờ / Thửa / thửa vừa xử lý / công tắc của thẻ Cần quy chủ | 1579–1603 | Trạng thái trình duyệt |
| `_goc_<key>` | Mốc "giá trị trên đĩa lần vẽ trước" của `_theo_goc` | 930–940 | Bỏ (form khởi tạo từ dữ liệu máy chủ mỗi lần mở) |
| `cn_nap` | Số lần đã lưu trong phiên — nằm trong key ô nhập để ô nạp lại giá trị vừa lưu | 1519, 1543, 1671, 1716 | Bỏ (form đặt lại từ phản hồi API) |
| `qc_goc` | (key ô, giá trị Tên chủ / Ghi chú **lúc vẽ thẻ**) — chế độ máy | 1522–1525 | Trình duyệt giữ "giá trị lúc mở thẻ" và gửi kèm khi lưu |
| `cn_goc` | (key ô, giá trị khởi tạo, bản ghi lúc vẽ thẻ) — chế độ kho | 1681–1684 | Như trên (gửi làm giá trị kỳ vọng) |
| `cn_vua_luu` | Kho: `((ID bảng, phiên bản), {mã: bản ghi vừa lưu})` phủ lên bảng đã nạp | 1381–1383, 1708–1711 | Trạng thái máy chủ (nhớ đệm bảng) hoặc trình duyệt tự vá |
| `cn_xung_dot_<mã>` | Kho: ô không lưu được ở lần lưu trước của thửa | 1685, 1715 | Trả trong phản hồi lưu, trình duyệt giữ tới lần lưu sau |
| `ban_do_cua` | Địa bàn của lượt trước (phát hiện đổi địa bàn) | 1222–1227 | Bỏ nếu địa bàn là tham số / store: đổi địa bàn → đặt lại store trang |
| `bo_dgn` (ô), `bo_dgn_moi`, `bo_dgn_nho` | Bộ đang thao tác; bộ cần chọn ở lượt sau (vừa tạo / bỏ); bản nhớ khi nhãn đổi | 981–995 | Trạng thái trình duyệt (một biến) |
| `bo_moi_ten`, `bo_moi_mau`, `ten_bo_<mã>`, `mau_bo_<mã>`, `chon_bo_chinh` | Ô trong hai popover | 1001–1031 | Trạng thái form cục bộ |
| `up_dgn_<n>`, `up_dgn_n` | Ô tải lên (key đổi sau mỗi lần dùng để ô trống lại) | 812–814, 825 | Bỏ (component tải lên tự xóa sau khi gửi) |
| `doc_cho` | **Cờ chờ**: `on_change` của ô tải lên chỉ đặt cờ; lượt vẽ kế tiếp `_bat_dau_doc()` mới lưu file + chạy đọc (để vẽ được thanh tiến độ tải lên kho) | 1079, 1086 | Bỏ — một lời gọi `POST` tải lên rồi máy chủ tự chạy đọc |
| `so_to_nhap`, `so_to_xoa` | Ô Số tờ; cờ "xóa ô ở lượt sau" sau lần đọc đã dùng số | 863–869, 1080–1085, 1189 | Trường form; xóa khi lời gọi đọc thành công |
| `loi_doc`, `tin_doc` | Thông báo một lần sau khi xử lý file tải lên | 829–867, 1088–1092 | Nội dung phản hồi API |
| `dot_doc` | (mã bộ, [số tờ dự kiến theo tên file]) của lần đọc — để ⏹ Dừng xóa raw dở | 806, 898 | **Trạng thái máy chủ** gắn với việc đang chạy (hiện gắn phiên trình duyệt: tab khác bấm Dừng thì không có danh sách này, rơi về bộ chính + không dọn raw) |
| `bang_dgn_<mã>` | Dòng đang chọn ở bảng file | 1162–1164 | Trạng thái trình duyệt |
| `doc_xong_da_xem`, `doc_xong_toast` | Số việc đã xong lúc trang Bản đồ đã hiện kết quả / lúc đã bật thông báo nổi | 1128, `app.py:231–237` | Trạng thái trình duyệt (store dùng chung của khung) |
| `dia_ban_doi_luot_nay`, `dia_ban_chon_cua` | Do `app.py` đặt: lượt này vừa nạp lại vì tab khác đổi địa bàn / địa bàn mà ô chọn của tab đang theo | `app.py:530–620`, V 826 | Xem mục 8.4 |
| `log_day_du_*`, `khung_log_*`, `tai_log_*`, `trang_ban_do_tab`, `the_tab_<tờ>_<thửa>`, `btn_*` | Trạng thái widget | — | Trạng thái component |

### 4.2 Nhớ đệm — về con số "14 `st.cache_data`"

Chuỗi `st.cache_data` xuất hiện trên 14 dòng: **10 dòng là decorator thật**, 4 dòng là chú thích (765, 915, 1254, 1290). Ngoài ra có 1 `st.cache_resource`. `app.py:174–175` còn xóa toàn bộ `st.cache_data` khi phát hiện code đổi.

| Hàm (dòng) | Khóa nhớ | Hạn / số mục | Hết hiệu lực khi | Ở mô hình mới |
|---|---|---|---|---|
| `_nap_to(path_str, mtime)` (762) | đường dẫn JSON tờ + mtime | 120 s | file đổi; xóa tay `_nap_to.clear()` sau Bỏ bộ (1051) và Xóa tờ không rõ nguồn (1214) | Nhớ đệm máy chủ theo (đường dẫn, mtime); HTTP `ETag` |
| `_nap_to_kho(file_id, phien_ban)` (769) | ID Drive + phiên bản | 600 s, 40 mục | tờ được đọc lại (phiên bản đổi) | Như trên theo (ID, phiên bản) |
| `_ds_dgn(dgn_dir, json_dir, khoa, nonce)` (912) | hai thư mục + bộ (tên, mtime) của mọi `.dgn` và mọi JSON + `runner.finished_count()` | 120 s | tải lên, đọc xong, bỏ, đổi địa bàn | Nhớ đệm máy chủ cùng khóa (hàm gốc đọc **mọi** JSON tờ của bộ — bộ Cẩm Lý 28 MB — nên bắt buộc phải nhớ) |
| `_gd1(path_str, mtime)` (1255) | đường dẫn `PHAN_LOAI_DAT.xlsx` + mtime **đã qua `QC.moc_doc`** | 600 s, 40 mục | Bước 1 chạy lại. File do chính luồng quy chủ ghi thì **không** tính là đổi (QC 43–47) | Nhớ đệm máy chủ, giữ nguyên mẹo `moc_doc` (đọc file ~5 s với Cẩm Lý) |
| `_gd1_kho(file_id, phien_ban, kieu)` (1260) | ID + phiên bản + kiểu (Sheet / xlsx) | 600 s, 40 mục | phiên bản đổi | Như trên |
| `_nap_gd1(cac, tdp_chon)` (1266) | tuple (TDP, đường dẫn, mtime) mọi phiên + TDP đang chọn | 600 s, 4 mục | bất kỳ file nào đổi, đổi TDP (chỉ gộp lại, không đọc file) | Nhớ đệm máy chủ theo tham số `tdp` |
| `_nap_gd1_kho(cac, tdp_chon)` (1272) | tuple (TDP, ID, phiên bản, kiểu) + TDP | 600 s, 4 mục | như trên | Như trên |
| `_nap_nhat_ky(path_str, mtime)` (1278) | đường dẫn nhật ký + `st_mtime_ns` (0 khi chưa có file) | 600 s | mỗi lần ghi nhật ký | Nhớ đệm máy chủ theo mtime |
| `_tep_cap_nhat(dia_ban)` (1297, chỉ kho) | địa bàn | **20 s** | hết hạn; xóa tay sau lần lưu có xung đột / bảng vừa tạo (1713) | Nhớ đệm máy chủ ngắn hạn |
| `_nap_cap_nhat_kho(file_id, phien_ban)` (1301, chỉ kho) | ID bảng + phiên bản | 600 s | phiên bản bảng đổi; xóa tay như trên (1714) | Như trên |
| `_ket_noi_kho_theo(lop_kho, moc)` (1287, `cache_resource`) | `id` lớp `Kho` đang nạp + mốc đăng nhập (`KU.moc_dang_nhap`) | 1800 s | đăng nhập / đăng xuất / đổi Gmail; nạp lại code `scripts/kho` | Một kết nối kho trong tiến trình (nền móng) |

### 4.3 Trạng thái sống theo tiến trình máy chủ (không thuộc Streamlit — giữ nguyên)

| Trạng thái | Ở đâu | Ghi chú cho mô hình mới |
|---|---|---|
| Việc đang chạy + log 5 000 dòng cuối + số việc đã xong | `JobRunner` đơn thể (`runner.py`) | Một việc một lúc cho **cả tiến trình** (mọi tab, mọi trang) |
| Hàng chờ ghi nền file phân loại, lỗi lần ghi gần nhất, giờ xong | `QC._TT`, luồng daemon `gtdd-quy-chu` (QC 204–256) | Sống trong tiến trình FastAPI; cần chạy **một worker** |
| Mốc mtime file phân loại do luồng nền ghi | `QC._MOC` | Dùng cho khóa nhớ `_gd1` |
| Khóa ghi nhật ký / file phân loại | `QC._KHOA_NK`, `QC._KHOA_FILE` | Luồng FastAPI + luồng nền + Bước 1 cùng tiến trình |
| Nhớ đệm danh sách trên kho (60 s), câu lỗi kho gần nhất | `KU._nho`, `KU._loi` | Giữ; `KU.lam_moi_sau_viec(runner)` bỏ phần `ban_do`, `dgn`, `link` khi việc `xuat_ban_do` xong (KU 120–151) |
| Lần đọc ngầm đang chạy | file `data/_he_thong/ban_do/dang_chay.pid` (XBN 34, 81–96) | Hỏi lại mỗi lần cần |
| PID MicroStation ngầm | `ban_do/<bộ>/microstation_<pid>.pid` | Dùng khi dừng |
| **Địa bàn và TDP đang chọn** | Biến của cả tiến trình (`config.DIA_BAN`, `config.chon_tdp`) | Câu hỏi mở 1 (mục 14.4) |

### 4.4 Trạng thái trong trình duyệt hiện có — `localStorage['gtdd_ban_do']` (V 168–185)

`{nen: 'Vệ tinh (Google)', mau: 'to', nhan: true, ten: false, an: [], view: null, bang: false, chuaCN: false, lop: {chinh: true, phu: true}, nhanPhu: true, chiKhac: false, swipe: false, swipeX: 50, full: false, cot: true}` + khóa tạm `timSau` (thửa tìm tiếp sau khi đổi tờ) và `timDaXong` (đã phóng tới thửa nào, để không phóng lại mỗi lượt vẽ). Không có bộ phụ thì `swipe` và `chiKhac` bị ép tắt (184). Giữ nguyên cấu trúc và mặc định này ở bản mới (cùng tên khóa cũng được; origin đổi thì lựa chọn cũ không theo sang).

---

## 5. Thao tác → hàm → API

Endpoint là **đề xuất sơ bộ** (tiền tố `/api/ban-do`). Mọi endpoint ngầm nhận địa bàn + TDP đang làm theo quy ước chung do người điều phối chốt. Lỗi trả câu tiếng Việt đã qua `thong_bao.cau_loi` (không lộ đường dẫn `.py`, tên lớp lỗi, lệnh).

### 5.1 Xem bản đồ

| Hành động | Hàm đang gọi (file:dòng) | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| Mở trang | `BD.cac_bo` (BD:63) → `paths.bo_ban_do` (paths:226); `paths.list_ban_do` (245) từng bộ; `bo_ban_do_phang` (`scripts/chuyen_cau_truc_du_lieu.py:140`); `doc_dgn.co_the_doc` (doc_dgn:48); `XBN.dang_doc_ngam` (XBN:81); `runner.status` (runner:49); `paths.tdp_loc` (163); `paths.list_tdp` (112); kho: `KU.xoa_loi`, `KU.lam_moi_sau_viec`, `KU.loi_gan_nhat` | Đọc `ban_do/bo_ban_do.json`, liệt kê `ban_do/<bộ>/*.json`, `dau_vao/ban_do/` | `GET /tong-quan` → `{che_do, doc_duoc, ly_do_khong_doc, phang: null hoặc {so_dgn, so_to, ten_bo_dich}, bo: {chinh, ds: [{ma, ten, mau, so_to}]}, to: [{to, co_o_bo: [mã], so_thua_tdp}], tdp, co_buoc_1, dang_doc: null hoặc {nguon: runner / ngam}, loi_kho}` |
| Bấm **Chuyển vào bộ "…"** | `chuyen_bo_ban_do_phang` (`scripts/chuyen_cau_truc_du_lieu.py:153`) | Dời `.dgn`, JSON, `raw/`, file PID vào thư mục bộ; ghi `bo_ban_do.json` | `POST /chuyen-bo-phang` → `{so_dgn, so_to}` |
| Chọn tờ / chọn *So với bộ* / mở trang có tờ | `_tj` (V:775) → `_nap_to` / `_nap_to_kho`; `_nap_gd1` (V:1266) → `BD.nap_gd1` (BD:192), `BD.gop_gd1_theo_tdp` (229); máy: `_nap_nhat_ky` (V:1278) → `QC.doc_nhat_ky` (QC:74), `QC.moi_nhat` (118), `BD.phu_nhat_ky` (255), `BD.cap_nhat_tu_nhat_ky` (268); kho: `_tep_cap_nhat`, `_nap_cap_nhat_kho` → `BD.nap_cap_nhat_kho` (405); rồi `BD.ghep` (454), `BD.ghep_hai_bo` (585), `BD.khung_bao_wgs84` (669), `BD.geojson` (639) | Đọc `ban_do/<bộ>/<tờ>.json`, `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` của phiên mới nhất mỗi TDP, `ban_do/nhat_ky_quy_chu.xlsx` (kho: Sheet `CAP_NHAT_THUA`) | `GET /to/{so_to}?bo_phu=<mã hoặc rỗng>` → `{to, bo: {chinh: {ma, ten, mau}, phu hoặc null}, khung, tam, chinh: FeatureCollection, phu: FeatureCollection, mau_trang_thai, loi: [{bo, cau}]}`; hỗ trợ `ETag` |
| Gõ `tờ_thửa` ở ô tìm rồi Enter (tờ khác) | JS `timThua` → `doiTo` (V:299–301) gửi `{doi_to}` về trang → đặt `to_doi` (V:1432–1435) | — | Không cần endpoint: trình duyệt đổi `to` rồi gọi `GET /to/{so_to}` |
| Bấm một thửa | Trang nhận `last_active_drawing` rồi tìm lại thửa mới nhất (V:1439–1461) | — | Không cần endpoint nếu thuộc tính thẻ nằm sẵn trong feature (như hiện nay). Phần ô Quy chủ cần thêm `qc` — xem dưới |
| Bấm 📍 | liên kết ngoài `https://www.google.com/maps?q=<lat>,<lon>&t=k` | — | Không cần |

### 5.2 Quy chủ

| Hành động | Hàm đang gọi | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| Hiện thẻ *Cần quy chủ* | `BD.danh_sach_quy_chu(gd1, cap_nhat, tdp_chon, tu_ban_do=…)` (BD:488; V:1571) | Như đọc tờ (Bước 1 + nhật ký / bảng cập nhật) | `GET /can-quy-chu` → `{con, tong, to: [{to, co_ban_do, thua: [{ma, thua, loai_dat, dien_tich, sheet, da_quy_chu, chu}]}]}` |
| Chọn thửa ở *Cần quy chủ* | kiểm `_tj(to, chinh)` và `BD.ma_to_thua` (V:1604–1615) | Đọc JSON tờ | Trình duyệt tự kiểm sau `GET /to/{to}` (tờ không có trong `co_o_bo` của bộ chính / không tìm thấy feature) rồi hiện đúng hai câu cảnh báo |
| Mở tab *Quy chủ* của một thửa | máy: `gd1[khoa]` (đã phủ nhật ký), `QC.trang_thai` (QC:218); kho: `cap_nhat[khoa]`, `BD.DROPDOWNS` | — | Đưa vào feature, hoặc `GET /thua/{ma}` → `{duoc_sua, ly_do_khong_sua: khong_so / tdp_khac / khong_co_trong_phan_loai, chu, ghi_chu, chu_buoc_1, sheet, tdp, phien, sua_luc, ghi_nen: {cho, dang, loi}}` |
| Đổi ô *Chủ sử dụng xác minh* / *Ghi chú* — **máy** | `_quy_chu_may` (V:1508) → `QC.ghi_nhat_ky` (QC:89) → `QC.xep_ghi(BD.duong_dan_gd1(phien), nhật ký, tdp)` (QC:209) | Ghi ngay 1 dòng / ô đổi vào `ban_do/nhat_ky_quy_chu.xlsx` (sheet `NHAT KY`); luồng nền ghi `PHAN_LOAI_DAT.xlsx` (sheet của thửa + TỔNG HỢP), sao lưu đầu ngày vào `phan_loai/sao_luu/` | `PUT /thua/{ma}/quy-chu` vào `{doi: {chu?, ghi_chu?}, goc: {chu, ghi_chu}}` → `{da_luu: [cột], thua: <thuộc tính mới>, ghi_nen}`; lỗi: file nhật ký đang mở trong Excel, nhật ký hỏng |
| Đổi ô — **kho** | `BD.kiem_cap_nhat` (BD:301) → `_ket_noi_kho` → `BD.luu_cap_nhat_kho(k, b, địa bàn, mã, tờ, thửa, ghi, ky_vong, t=t_cn)` (BD:416) | Ghi Sheet `ban_do/CAP_NHAT_THUA` (tạo nếu chưa có) + tab `_NHAT_KY` | Cùng endpoint → thêm `xung_dot: [{cot, ly_do, hien_tai}]` |
| Xem "đang ghi vào file phân loại" | `QC.trang_thai()` (QC:218) | — | `GET /quy-chu/ghi-nen` → `{cho, dang, loi, xong_luc}` |

### 5.3 Quản lý bản đồ

| Hành động | Hàm đang gọi | Đọc / ghi file | Endpoint đề xuất |
|---|---|---|---|
| **Tạo bộ** | `BD.tao_bo(ten, mau)` (BD:103) | Ghi `bo_ban_do.json`; tạo `dau_vao/ban_do/<mã>/`, `ban_do/<mã>/` (kho: sửa JSON trên kho qua `KU.sua_bo_ban_do` KU:616, `KU.da_tao_bo` 607) | `POST /bo` vào `{ten, mau}` → `{ma, bo}` |
| **Lưu tên/màu** | `BD.doi_bo(ma, ten, mau)` (BD:129) | Ghi `bo_ban_do.json` | `PATCH /bo/{ma}` vào `{ten?, mau?}` |
| **Đặt làm bộ chính** | `BD.dat_bo_chinh(ma)` (BD:140) | Ghi `bo_ban_do.json` | `PUT /bo-chinh` vào `{ma}` |
| **Bỏ bộ, dời .dgn sang _cu_** | `BD.xoa_bo(ma)` (BD:154) + `_nap_to.clear()` | Dời `dau_vao/ban_do/<mã>/` → `dau_vao/ban_do/_cu_<YYYYmmdd_HHMMSS>/<mã>/`; **xóa** `ban_do/<mã>/` (JSON + raw); ghi `bo_ban_do.json` | `DELETE /bo/{ma}` → `{bo, chinh}`; chế độ kho trả lỗi *Chế độ kho: bộ trên Drive do quản trị xóa* |
| Xem bảng file của bộ | máy: `_ds_dgn` (V:912) → `BD.danh_sach_dgn` (BD:684); kho: `BD.danh_sach_dgn_kho(KU.dgn_kho(ma), KU.to_cua_bo(ma))` (BD:731) | Liệt kê `.dgn`; đọc `nguon`, `xuat_luc`, `loi`, `thong_ke.so_da_giac`, `sha_nguon` của mọi JSON tờ; có khi băm sha256 `.dgn` | `GET /bo/{ma}/file` → `{file: [{ten, trang_thai, to: [], so_thua, doc_luc, kich_thuoc, sua_luc, loi: []}], khong_ro: [{to, nguon}], can_doc: [tên]}` |
| Chọn file `.dgn` để tải lên | `_bat_dau_doc` (V:817) → ghi file / `KU.tai_len_dgn` (KU:865) → `_chay_doc` (V:800) → `runner.start('Đọc bản đồ', …)` | Ghi `dau_vao/ban_do/<bộ>/<tên>` (ghi đè cùng tên); kho: tải lên kho | `POST /bo/{ma}/file` (multipart `file[]`, `so_to?`) → `{da_luu: [tên], khong_luu: [{ten, ly_do}], da_chay_doc: bool, tin, loi}` |
| **Đọc N file cần đọc** | `_chay_doc(ma, ['--dgn', …, '--ghi-de', '--doc-lai'], can_doc)` (V:1170) | Tiến trình con ghi `ban_do/<bộ>/<tờ>.json`, `raw/` | `POST /bo/{ma}/doc` vào `{kieu: can_doc}` |
| **Đọc lại N file đã chọn** [thành tờ N] | `_chay_doc(…, + ['--to', số])` (V:1184) | như trên | `POST /bo/{ma}/doc` vào `{kieu: chon, ten: [..], so_to?}` |
| **Đọc lại tất cả** | `_chay_doc(ma, ['--ghi-de', '--doc-lai'], mọi file)` (V:1193) | như trên | `POST /bo/{ma}/doc` vào `{kieu: tat_ca}` |
| Theo dõi lần đọc (3 giây) | `runner.status`, `BD.viec_doc` (BD:827), `BD.trang_thai_doc(runner.tail(400), kho)` (844) | — | `GET /doc` → `{tinh_trang: ranh / dang_doc / ngam / xong, bo, file, dai_pha, cau, ti_le, da_chay, so_viec_xong}` (hoặc luồng sự kiện của nền móng) |
| Xem kết quả lần đọc | `BD.ket_qua_doc(runner.tail(5000))` (910), `BD.tom_tat_ket_qua` (966) | — | Trong `GET /doc`: `ket_qua: {cau, muc, loi: [{ten, ly_do, goi_y}], to: [{to, file, so_thua, co_so, tong_ghi, canh_bao, loi}], luu_kho, xung_dot}` |
| Xem log / **Log đầy đủ** | `runner.tail(5000)`, `BD.log_gon` (988) | — | `GET /doc/log?day_du=0 hoặc 1` → văn bản |
| **⬇ Tải file log** | `logview.noi_dung_tai` (logview:200), `logview.ten_tai` (195) | Đọc file log `data/_he_thong/log_giao_dien/<giờ>_<script>.log` | `GET /doc/log/tai` → `.txt` UTF-8 có BOM |
| **⏹ Dừng → Xác nhận dừng** | `_huy_doc` (V:892): `runner.stop` (runner:107) + `doc_dgn.tat_microstation_da_ghi` (doc_dgn:93) + xóa raw dở; kho: `_huy_doc_kho` (V:873) | Xóa `raw/<tờ>.raw.json` của tờ chưa có JSON; xóa file PID | `POST /doc/dung` |
| **Xóa N tờ không rõ nguồn → Xóa hẳn** | `BD.xoa_to(to, ma_bo=…)` (BD:738) từng tờ + `_nap_to.clear()` | Xóa `ban_do/<bộ>/<tờ>.json` và `raw/<tờ>.raw.json` | `DELETE /bo/{ma}/to-khong-ro-nguon` → `{da_xoa: [tờ]}` |
| Kho: **↻** | `KU.doc_lai` (KU:112) | — | `POST /kho/doc-lai` |
| Kho: mở thư mục Drive | `KU.link(KU.logic(cfg.BAN_DO_DIR))` (KU:299, 268) | — | `GET /kho/link` → `{url}` |

Các endpoint việc (`/doc`, `/doc/log`, `/doc/dung`) có thể là endpoint chung của nền móng (`/api/viec/...`); trang cần thêm phần diễn giải riêng (`BD.trang_thai_doc`, `BD.ket_qua_doc`).

---

## 6. Dữ liệu bản đồ

### 6.1 JSON một tờ — `data/<địa bàn>/ban_do/<bộ>/<tờ>.json` (XB 245–270 ghi; một dòng, không thụt)

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `to` | số | Số tờ |
| `level_ranh` | chuỗi | Các level dùng làm ranh, nối `+` |
| `xuat_luc` | ISO tới giây | Lúc đọc |
| `kinh_tuyen_truc` | số | Kinh tuyến trục VN-2000 đã dùng |
| `thua` | danh sách | Xem dưới |
| `thong_ke` | đối tượng | `dinh`, `canh`, `canh_cut`, `so_da_giac`, `co_so_thua`, `trung_so_thua`, `nhan_ngoai_da_giac`, `level_so_thua`, `bo_manh_vun`, `bo_level`, `bo_canh_khung`, `tong_so_thua_ghi`, `lech_so_ghi` (`{thieu, so_moi, khong_so, trung}` hoặc null — 14/11/2026), `ghep_nhan_dat_nho` (số thửa lấy số từ nhãn đặt nhờ), có khi `bo_ngoai_khung` |
| `loi` | chuỗi | Lỗi của tờ (rỗng = không lỗi) |
| `nguon` | chuỗi | Tên file `.dgn` nguồn |
| `sha_nguon` | chuỗi | sha256 của `.dgn` lúc đọc (tờ đọc trước 04/11/2026 không có) |
| `to_ung_vien` | danh sách số | Các số trong tên file |
| `khung_vn2000` | danh sách | Chỉ tờ tách từ file tổng |

Mỗi phần tử `thua` (`scripts/ban_do/ghep.py:147–151` + XB 231–237): `so_thua` (số hoặc null), `so_khac` (danh sách số), `ma_loai_dat`, `dien_tich` (nhãn; số hoặc null), `dien_tich_tinh` (số, 1 chữ số thập phân), `chu`, `dia_chi`, `ghi_chu`, `canh_bao` (chuỗi), `vn2000` (`[[x, y], …]`, 3 chữ số thập phân), `wgs84` (`[[lon, lat], …]`, 7 chữ số thập phân), `tam` (`[lon, lat]`).

Trang chỉ đọc: `to`, `thua[]`, `loi` (để vẽ) và `nguon`, `xuat_luc`, `loi`, `thong_ke.so_da_giac`, `sha_nguon` (bảng file).

### 6.2 Hệ tọa độ

VN-2000 (múi 3°, kinh tuyến trục `config.VN2000_KINH_TUYEN_TRUC` = 107.0) → WGS84 **làm một lần lúc đọc `.dgn`**, trong `XB.xu_ly` (231–237) bằng `scripts/ban_do/toa_do.vn2000_sang_wgs84` (pyproj, tham số 7 theo QĐ 05/2007/QĐ-BTNMT). JSON tờ đã có sẵn `wgs84` và `tam` → máy chủ giao diện và trình duyệt **không phải chiếu lại**. `vn2000` chỉ còn dùng ở máy chủ để ghép hai bộ theo vị trí (`BD.ghep_hai_bo`, `_khac_nhau`).

### 6.3 Cỡ dữ liệu (đếm trên dữ liệu đang có ở máy này, chỉ số liệu gộp)

| Bộ (địa bàn Cẩm Lý) | Số tờ | Số đa giác thửa | Tổng JSON | Trung bình / tờ | Tờ lớn nhất | Nhiều thửa nhất / tờ | File `.dgn` |
|---|---|---|---|---|---|---|---|
| Cẩm Lý (bộ chính) | 127 | 39 399 | 28 MB | 222 KB · 310 thửa | 638 KB | 959 | 129 file, 79 MB |
| Vũ Xá | 45 | 7 419 | 6,4 MB | 142 KB · 164 thửa | 584 KB | 507 | 45 file, 11 MB |
| Đan Hội-Ở | 21 | 7 843 | 6,2 MB | 294 KB · 373 thửa | 835 KB | 1 152 | 21 file, 16 MB |
| Đan Hội-NN | 15 | 3 959 | 3,3 MB | 217 KB · 263 thửa | 527 KB | 706 | 15 file, 6 MB |

- Cả địa bàn: 208 tờ, ~58 600 đa giác, ~44 MB JSON. Tài liệu ghi một địa bàn khác 137 tờ ≈ 38 000 thửa (quyết định 24/10/2026, `docs/giao-dien.md` mục 6.5).
- JSON tờ chứa cả `vn2000` lẫn `wgs84`; phần gửi trình duyệt chỉ cần `wgs84` + thuộc tính ⇒ một tờ điển hình ~150–250 KB GeoJSON chưa nén, tờ nặng nhất ~0,6–1 MB (ước lượng).
- Bước 1 của Cẩm Lý: `PHAN_LOAI_DAT.xlsx` 4,5 MB (đo trên máy này), khoảng 50 000 dòng tính cả sheet TỔNG HỢP; đọc ~5 giây, ghi lại ~15 giây (theo chú thích QC dòng 10 và 44–45).
- Quyết định 24/10/2026 (giữ): **mỗi lần chỉ vẽ một tờ**, không vẽ cả địa bàn.

### 6.4 Hiện Python tính lại ở **mỗi lượt vẽ** (mỗi cú bấm thửa, mỗi lần lưu, mỗi lần đổi ô)

| Việc | Dòng | Chi phí |
|---|---|---|
| Đọc cấu hình bộ, liệt kê tờ từng bộ | 757, 1230–1231 | nhẹ (glob) |
| Phiên Bước 1 mới nhất mỗi TDP | 1309 | nhẹ |
| Gộp Bước 1 theo TDP | 1326–1337 | có nhớ đệm; lần đầu ~5 s |
| Phủ nhật ký lên Bước 1 (`BD.phu_nhat_ky`) | 1393 | chép dict cả xã mỗi lượt (hàng chục nghìn mục) |
| Đếm thửa theo tờ của TDP (nhãn ô Tờ) | 1338 | duyệt cả Bước 1 khi đang lọc TDP |
| Nạp tờ bộ chính (+ bộ phụ) | 1396, 1402 | có nhớ đệm 120 s |
| `BD.ghep`: mỗi thửa → mã tờ-thửa, trạng thái, màu, trường Bước 1 / cập nhật | 1399, 1405 | theo số thửa của tờ |
| `BD.ghep_hai_bo`: theo số thửa, còn lại theo vị trí (điểm trong đa giác) | 1406 | tệ nhất O(n × m) |
| `BD.geojson` × 2, khung bao, tâm | 1415–1423 | theo số thửa |
| `BD.danh_sach_quy_chu` | 1571 | duyệt cả Bước 1 |
| Dựng `folium.Map` + chèn GeoJSON vào chuỗi JS | 1420–1429 | tuần tự hóa cả tờ |
| Khối quản lý: khóa nhớ bảng file | 1067 | `stat` mọi `.dgn` + JSON của bộ |

### 6.5 Trình duyệt cần nhận gì để tự vẽ bằng Leaflet (đề xuất)

Giữ đúng hình dạng `BD.geojson` hiện có (BD 639–666) để chuyển JS gần nguyên văn:

- `FeatureCollection`; mỗi feature `geometry` = `Polygon` một vòng `[lon, lat]` khép kín (điểm đầu lặp lại ở cuối); thửa không có `wgs84` bị bỏ.
- `properties` (bộ chính): `bo`, `to`, `so_thua` (rỗng nếu không số), `ma_to_thua`, `trang_thai`, `mau`, `tdp`, `trung_tdp`, `chu` (xác minh → Bước 1 → bản vẽ), `chu_ban_do`, `chu_gd1`, `sheet_nguon`, `ly_do_ra_soat`, `loai_dat`, `loai_dat_gd1`, `ten_loai_dat_gd1`, `dien_tich`, `dien_tich_tinh`, `dien_tich_gd1`, `dia_chi`, `so_khac`, `ghi_chu`, `canh_bao`, `tam_lon`, `tam_lat`, `da_cap_nhat`, `chu_xac_minh`, `cap_nhat_luc`, `doi_ung` (`{so_thua, cach: 'so' hoặc 'vi_tri', khac: [..], chu, ma_loai_dat, dien_tich, dien_tich_tinh, so_khac, canh_bao}` hoặc null), `khac` (các lý do nối `; `). Bốn thuộc tính `xac_minh`, `tinh_trang_gcn`, `dien_thoai`, `ghi_chu_cap_nhat` hiện vẫn gửi nhưng không còn chỗ nào hiện — có thể bỏ.
- `properties` (bộ phụ): như trên nhưng không có dữ liệu Bước 1; `doi_ung` = `{so_thua, cach, khac}` hoặc null.
- Kèm theo: `bo` (`{chinh: {ma, ten, mau}, phu hoặc null}` — `phu` là null khi **tờ này** không có ở bộ phụ, V 1417–1418), `mau_trang_thai` (bảng `TRANG_THAI` theo thứ tự), `khung` (`[[lat_min, lon_min], [lat_max, lon_max]]`), `tam`, danh sách tờ (cho ô tìm `tờ_thửa`).
- Thêm so với hiện nay: khối `qc` cho ô Quy chủ (giá trị cột Tên chủ / Ghi chú hiện hành, sheet, phiên, TDP, lý do không sửa được) — hiện Python lấy thẳng từ `gd1`, không nằm trong feature.
- Sau khi lưu quy chủ, phản hồi trả thuộc tính mới của **một** thửa để trình duyệt vá tại chỗ (viền nét đứt "đã cập nhật", tên chủ trong nhãn / tooltip, bộ lọc *Chỉ thửa chưa cập nhật*) — không tải lại cả tờ.
- Trình duyệt **không** tự tính trạng thái / màu / ghép hai bộ: các luật đó ở BD và có test.

---

## 7. Việc chạy lâu / chạy nền

### 7.1 Đọc bản đồ (nhãn việc cố định `'Đọc bản đồ'`, V 746)

**Lệnh** (`runner.start(nhãn, script, args, extra_env={'GTDD_DIA_BAN': <địa bàn>})`, V 800–809):

| Thao tác | Chế độ máy: `xuat_ban_do.py …` |
|---|---|
| Tải lên N file | `--bo <mã> --dgn <đường dẫn 1> … [--to <số>]` (`--to` chỉ khi đúng 1 file và ô Số tờ có chữ; **không** kèm `--ghi-de --doc-lai`) |
| Đọc N file cần đọc | `--bo <mã> --dgn <…> --ghi-de --doc-lai` |
| Đọc lại file đã chọn | `--bo <mã> --dgn <…> --ghi-de --doc-lai [--to <số>]` |
| Đọc lại tất cả | `--bo <mã> --ghi-de --doc-lai` (không `--dgn` = mọi `.dgn` của bộ) |

Chế độ kho: script là `chay_tren_kho.py`, đối số `--buoc ban_do -- xuat_ban_do.py --bo <mã> …`, mỗi file là `kho:dau_vao/ban_do/<bộ>/<tên>` (V 794–797, 803).

**Kết quả**: `ban_do/<bộ>/<tờ>.json` (mục 6.1), dữ liệu thô `ban_do/<bộ>/raw/<tờ>.raw.json`, file PID `ban_do/<bộ>/microstation_<pid>.pid`. Mã thoát 1 khi có lỗi. Log giao diện: `data/_he_thong/log_giao_dien/<YYYYmmdd_HHMMSS>_xuat_ban_do.log` (hoặc `…_chay_tren_kho.log`).

**Tiến độ đọc từ log** — hợp đồng dòng log giữa script và giao diện, phải giữ nguyên (BD 773–999):

| Dòng log | Dùng để |
|---|---|
| `GIAI ĐOẠN 1/2: …` / `GIAI ĐOẠN 2/2: …` | Chuyển pha Đọc (MicroStation) → Dựng thửa |
| `[i/n] [<file>] tờ <X> (ứng viên …)` (+ ` — phiên k, N giây` khi đọc song song) | Đếm file giai đoạn 1; câu *Đang đọc <file> (tờ X) — file i/n* |
| `khởi động MicroStation`, `MicroStation đã mở file`, `sẵn sàng (ustation` | Câu *Đang mở MicroStation ngầm (lần đầu mất khoảng 30 giây)…* |
| `[i/n] tờ <X> (<file>): level "…", N thửa, M có số thửa, …, K cảnh báo[, tờ ghi T thửa]` | Tờ dựng xong; đếm giai đoạn 2; bảng Chi tiết |
| `[i/n] ✗ tờ <X> (<file>): <lỗi>`, dòng `✗ …` | Danh sách lỗi theo file / tờ |
| `XONG: a/b tờ ghi vào …[, k lỗi]` | Tổng kết |
| `Không có file .dgn …`, `✗ Máy này …`, `Traceback` + dòng lỗi Python cuối | Lỗi chung của lượt đọc |
| `--- đã dừng theo yêu cầu ---` (runner tự thêm khi Dừng) | Kết quả *Đã hủy…* |
| `--- kết thúc, mã thoát N ---` (runner tự thêm) | — |
| Kho: `[kho] ✓/⚠/✗ Giữ khóa… / Kéo về… / Script xong… / Đẩy lên… / Kiểm trên kho… / Đang đề nghị chuyển sở hữu… / Đã xóa vùng tạm…` | Pha *Kéo về* và *Lưu lên kho*, câu trong `CAU_LUU_KHO` (BD 809–811), lỗi kho, xung đột |

`BD.trang_thai_doc(log, kho)` trả `{pha, dai_pha, cau, ti_le}`: dải pha máy = *Đọc (MicroStation) → Dựng thửa*; kho = *Kéo về → Đọc (MicroStation) → Dựng thửa → Lưu lên kho* (biểu tượng ✓ ● ○). `ti_le` chỉ có ở pha đếm được; pha khác là `None` → vẽ khung ⏳, không vẽ thanh đứng 0 % hay đầy 100 %.

`BD.tom_tat_ket_qua` trả câu + mức: *Đã hủy[ — N tờ dựng xong trước đó vẫn giữ]* · *Không đọc được tờ nào[ — xem Log]* · *Đọc xong tờ X: N thửa (M có số)[, K cảnh báo]* · *Đọc xong a/b tờ: …*, nối ` · K lỗi (xem bên dưới)`, kho nối ` · đã lưu lên kho` / ` · có xung đột khi lưu lên kho (xem bên dưới)`. Mức: đỏ khi không có tờ nào và không phải hủy; vàng khi có lỗi / mã thoát ≠ 0 / xung đột / hủy; xanh còn lại. Gợi ý xử lý theo câu lỗi: `GOI_Y_LOI` (BD 812–820).

**Dừng** (V 892–905): `runner.stop()` (`taskkill /T /F` cả cây) → `doc_dgn.tat_microstation_da_ghi(<thư mục JSON của bộ>)` (MicroStation ngầm không phải tiến trình con; chỉ tắt PID còn là `ustation.exe`) → với mỗi tờ dự kiến (theo `dot_doc`) chưa có JSON thì xóa `raw/<tờ>.raw.json` để lần sau không dùng nhầm dữ liệu thô dở. Tờ đã đọc xong giữ nguyên.

**Dừng ở chế độ kho** (V 873–889): tìm vùng tạm của bước `ban_do` tạo **từ lúc runner bắt đầu** (vùng tạm cũ treo lại thì bỏ qua — không `taskkill` nhầm PID đã cấp cho chương trình khác); pha `chay` → tắt riêng script đọc theo `pid_script` + MicroStation của vùng tạm, bộ chạy vẫn đẩy tờ đã xong lên kho; chưa tới pha đọc → dừng cả bộ chạy; đang đẩy / kiểm → để làm nốt.

**Đọc ngầm** (`xuat_ban_do_ngam.bat`): không qua runner, trang không có tiến độ / log / nút dừng của nó; chỉ biết "đang có" qua `XBN.dang_doc_ngam()` và khóa như khi runner đang đọc.

### 7.2 Tự làm mới định kỳ

- Trong trang: **một** fragment `_theo_doi` chạy 3 giây / lần, **chỉ khi runner đang đọc** (V 1107–1120). Nó làm mới: dải pha, câu / thanh tiến độ + thời gian đã chạy, khung Log. Khi thấy việc đã hết thì ra lệnh vẽ lại **cả trang** → hiện khối kết quả, bảng file mới (khóa nhớ có `finished_count`), danh sách tờ mới; chế độ kho `KU.lam_moi_sau_viec` bỏ nhớ phần `ban_do` / `dgn` / `link`.
- Ngoài fragment **không** tự làm mới: cột *Trạng thái* "Đang đọc…" của bảng file, dòng "Đang ghi vào file phân loại…" của thẻ thửa (chỉ đổi khi có thao tác kế tiếp), danh sách tờ khi lần đọc ngầm xong.
- Thanh bên (`app.py:242–243`): khối *Đang chạy: <nhãn> (<thời gian>)* cũng tự làm mới 3 giây khi có việc.

### 7.3 Thông báo "Đọc bản đồ xong" ở trang khác (`app.py:216–239`)

Khi việc gần nhất của runner là `Đọc bản đồ`, đã kết thúc, người dùng đang ở **trang khác**, và trang Bản đồ chưa hiện kết quả của việc đó (`doc_xong_da_xem` ≠ số việc đã xong), và việc xong chưa quá 30 phút:
- thông báo nổi **một lần**: *Đọc bản đồ xong — <câu tóm tắt>*;
- khối ở thanh bên (xanh / vàng): *Đọc bản đồ xong: <câu tóm tắt>* + liên kết *Xem kết quả ở trang Bản đồ*.

Trang Bản đồ đặt `doc_xong_da_xem` ngay khi vẽ khối kết quả (V 1128). Lưu ý: Streamlit chạy code của **cả hai tab** mỗi lượt, nên chỉ cần mở trang Bản đồ (đang ở tab nào cũng vậy) là coi như đã xem — bản mới cần chốt lại thời điểm "đã xem".

### 7.4 Ghi nền file phân loại (quy chủ chế độ máy, QC 203–256)

`QC.xep_ghi` đưa file vào hàng chờ; luồng daemon chờ 2 giây để gom các ô sửa liền nhau rồi `ap_dung`: ghi giá trị **mới nhất** của từng (mã, cột) trong nhật ký vào mọi sheet có cột `Mã tờ-thửa`. File đang mở trong Excel → giữ trong hàng chờ, thử lại sau 15 giây, lỗi *<file> đang mở trong Excel — đóng Excel, app tự ghi lại sau ít giây*; file vừa bị ghi lại giữa lúc áp (Bước 1 chạy lại) → *Chưa ghi được vào <file>: … — app tự thử lại*. Trang chỉ đọc `QC.trang_thai()` lúc vẽ thẻ.

---

## 8. Khác biệt theo chế độ

### 8.1 Chế độ kho Drive (`KHO = BD.tren_kho()`, V 36)

| Mặt | Chế độ máy | Chế độ kho |
|---|---|---|
| Bộ, danh sách tờ | file trên máy | `KU.ban_do_kho()` (KU:555): hai lượt liệt kê + `bo_ban_do.json` trên kho, nhớ 60 s |
| Nạp tờ | file + mtime | `KU.tep_to` (587) → `KU.doc_json(ID)` (660), nhớ theo ID + phiên bản, tối đa 40 tờ |
| Kết quả Bước 1 | `PHAN_LOAI_DAT.xlsx` | `KU.tep_phan_loai(phiên)` (667) → `KU.doc_bang(ID, kiểu)` (672): Google Sheet xuất xlsx vào bộ nhớ |
| Nơi lưu quy chủ | nhật ký + file phân loại Bước 1 | Google Sheet `ban_do/CAP_NHAT_THUA` dùng chung cả nhóm, tab `_NHAT_KY` ghi email |
| "Đã quy chủ" trong Cần quy chủ | cột Tên chủ có tên (và thửa đã sửa trên bản đồ) | có *Chủ sử dụng xác minh* trong bảng |
| Xung đột | chỉ ghi ô đã đổi; lần lưu sau đè | gửi giá trị kỳ vọng; ô người khác vừa sửa không bị đè, báo *Không lưu "<cột>": <lý do> — trên kho giờ là "<giá trị>". Ô đã nạp lại giá trị mới, sửa lại nếu cần.* |
| Sửa cấu hình bộ | ghi file | `KU.sua_bo_ban_do` (616): đọc bản mới nhất, ghi kèm kiểm phiên bản, thử lại 3 lần |
| Tải `.dgn` | ghi thẳng thư mục bộ | `KU.tai_len_dgn` (865) kèm thanh *Đang tải lên kho i/N: <tên>*; kho đã dùng ≥ 95 % → *Không tải lên kho được: …*, không tải, không đọc; file không phải `.dgn` → *chỉ nhận file .dgn* |
| Đọc | `xuat_ban_do.py` | qua bộ chạy `chay_tren_kho.py --buoc ban_do --`; thêm pha *Kéo về*, *Lưu lên kho*; khóa theo bộ trên kho (máy khác đang đọc cùng bộ → lỗi *Đang có người giữ…*) |
| Bảng file | đọc JSON tờ | từ thuộc tính tờ trên kho, không tải tờ (`KU.dgn_kho` 598, `KU.to_cua_bo` 592) |
| Bỏ bộ | được (dời sang `_cu_`) | không: *Xóa bộ trên kho: nhờ quản trị (Drive).* |
| Xóa tờ không rõ nguồn | được | không có nút |
| Bố cục phẳng | có khối chuyển | không xét |
| Nút thêm | — | ↻ Đọc lại kho, mở `ban_do/` trên Drive |
| Kết nối | — | `BD.ket_noi_kho()` (387), nhớ theo mốc đăng nhập; lỗi kho ở danh sách → danh sách rỗng + câu lỗi (`KU.loi_gan_nhat`) |

Các hàm KU trang gọi: `xoa_loi` (167), `lam_moi_sau_viec` (131), `loi_gan_nhat` (162), `doc_json` (660), `tep_to` (587), `to_cua_bo` (592), `dgn_kho` (598), `tep_phan_loai` (667), `doc_bang` (672), `tai_len_dgn` (865), `bo_file_tai_len` (721 — mẹo Streamlit), `logic` (268), `link` (299), `doc_lai` (112), `moc_dang_nhap` (246); gián tiếp qua BD: `sua_bo_ban_do` (616), `da_tao_bo` (607); qua `paths`: `ban_do_kho` (555), `ds_to` (582).

### 8.2 `BAN_PHAT_HANH` (bản đóng gói)

V và BD **không có nhánh nào** theo `BAN_PHAT_HANH`. Tác động gián tiếp: (1) bản đóng gói mặc định `KHO_BACKEND=drive` (`scripts/kho/__init__.py:56–64`) nên trang chạy chế độ kho trừ khi đặt `local`; (2) bản `--chi-ra-soat` / `--chi-doi-ten` không có trang này; (3) vài test đọc mã nguồn trang bị bỏ qua trên bản đóng gói.

### 8.3 Đang có việc chạy

| Tình huống | Hành vi |
|---|---|
| Runner đang chạy **Đọc bản đồ** hoặc có **đọc ngầm** (`dang_doc`, V 748–752) | Khóa: popover Thêm bộ, popover Sửa bộ, ô tải lên, ô Số tờ, ba nút Đọc, popover Xóa tờ không rõ nguồn. Bản đồ và quy chủ vẫn dùng bình thường |
| Runner đang chạy **việc khác** (Bước 1, Bước 4…) | Nút **không** khóa. Tải file: file **không được lưu**, báo đỏ *Đang chạy "<nhãn>", chờ xong hoặc bấm ⏹ Dừng rồi chọn file lại.* (V 833–836). Bấm nút Đọc: báo đỏ câu của runner *Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong.* Thêm / sửa / bỏ bộ vẫn làm được |
| Bước 1 đang chạy lại lúc quy chủ | Nhật ký vẫn ghi; luồng nền không đè file vừa bị ghi lại, tự thử lại; Bước 1 tự áp lại nhật ký khi xong |
| Máy không đọc được `.dgn` | Ba nút Đọc khóa; tải lên chỉ lưu file, báo *Đã lưu N file .dgn vào bộ "<tên>" — chưa đọc: <lý do>.* |

### 8.4 Địa bàn / TDP đổi ở tab khác

Địa bàn và TDP là biến của **cả tiến trình**, mọi tab dùng chung. `app.py` (582–624) phát hiện tab khác vừa đổi → nạp lại trang theo địa bàn mới, bỏ cú bấm của lượt đó, cảnh báo *Địa bàn vừa được đổi ở tab khác: A → B. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.* Riêng trang Bản đồ:

- **Chốt không ghi `.dgn`** (V 826–832): file vừa chọn ở ô tải lên mà địa bàn đã đổi → không lưu, không đọc, báo *Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc. Kiểm lại địa bàn và bộ rồi chọn lại file.*
- **Bỏ ngữ cảnh địa bàn cũ** (V 1222–1227): tờ / thửa đang mở, thửa tô đỏ, lựa chọn Cần quy chủ, cảnh báo xung đột — vì mỗi địa bàn đánh số tờ từ 1, cùng mã tờ-thửa là thửa khác.
- Khung bản đồ có key gồm địa bàn (V 1429) để không nhận lại cú bấm của địa bàn cũ.
- Đổi TDP: key ô quy chủ gồm địa bàn + TDP + thửa nên ô được dựng lại từ giá trị gốc; không xóa nhớ đệm file (chỉ gộp lại).

### 8.5 Thửa thuộc TDP khác

Đang lọc một TDP (`paths.tdp_loc()` ≠ rỗng): thửa có trong Bước 1 của TDP khác nhận trạng thái **TDP khác** (xám nhạt `#cfd8dc`, viền mảnh, tô rất nhạt), không hiện tên chủ trên nhãn, vẫn xem được thẻ Thông tin nhưng tab Quy chủ chỉ có câu nhắc đổi *Thôn / TDP*. Danh sách Cần quy chủ và số thửa trong nhãn tờ chỉ tính TDP đang chọn. Phiên chưa gắn TDP luôn coi là trong phạm vi. Thôn không có phiên Bước 1 riêng (Cẩm Lý) → coi như cả xã. Thửa có ở Bước 1 của nhiều TDP: giữ bản của TDP đang chọn, thẻ ghi *(có cả ở <TDP khác>)*.

---

## 9. Chỗ đang phải lách Streamlit

| Mẹo hiện tại | Vì sao phải làm | Sang Vue + Leaflet |
|---|---|---|
| Bản đồ là iframe của `st_folium`; toàn bộ tương tác viết bằng JS chuỗi trong template Jinja (V 61–705) | Mỗi cú bấm ở Streamlit chạy lại cả script; phải đẩy tương tác vào trình duyệt để không tải lại | Một component Leaflet thật, dữ liệu qua props / API; không còn iframe |
| "Toàn màn hình giả": JS trong iframe gắn lớp `bdk-full` / `bdk-full-cot` lên `<html>` **trang cha** và chèn CSS vào `<head>` trang cha để ghim iframe + cột phải; ép `[data-stale]` không mờ; tạo lại nút × mỗi lần (V 628–677) | Đổi tờ → Streamlit thay iframe mới → mất Fullscreen API; cột phải là widget Streamlit ở trang cha | Bố cục toàn màn hình là CSS / trạng thái của chính trang (hoặc Fullscreen API); đổi tờ chỉ thay dữ liệu lớp. **Giữ**: lưu `full` / `cot`, cột phải 30 % vẫn thao tác được, P / × ẩn hiện, bấm thửa tự hiện, Esc thoát |
| Lưu khung nhìn + lựa chọn vào `localStorage` rồi khôi phục khi iframe dựng lại (V 182–185, 682, 696–701) | Lưu quy chủ làm GeoJSON đổi → bản đồ dựng lại từ đầu | Bản đồ không dựng lại; vẫn **giữ** lưu lựa chọn giữa các lần mở |
| `m._id = 'bando'`, `tt._id = 'tt'` (V 1421–1424) | Giữ HTML không đổi để bấm thửa không vẽ lại iframe | Bỏ |
| Sự kiện bấm thửa đi qua `returned_objects=['last_active_drawing']`; yêu cầu đổi tờ từ ô tìm giả làm một "drawing" có `properties.doi_to` gửi bằng `window.Streamlit.setComponentValue` (V 299–301, 1432–1435) | Kênh duy nhất từ iframe về Python. Giá trị này "dính" qua các lượt nên code phải lọc (khác tờ thì bỏ; ưu tiên so với thửa chọn từ Cần quy chủ **chưa kiểm chứng được** nếu không chạy thật) | Sự kiện component bình thường (`@chon-thua`, `@doi-to`); một nguồn sự thật cho thửa đang chọn |
| Nghe phím ở **trang cha** pha capture, tự gỡ khi iframe bị thay (V 572–593) | Tiêu điểm ở trang cha thì phím không vào iframe | Một bộ nghe phím ở trang; **giữ** luật "không khi đang gõ", luật Space |
| `_theo_goc` (V 930–940) | Ô có key bỏ qua `value=` / `index=`; phải gán `session_state` trước khi vẽ | Form khởi tạo từ dữ liệu máy chủ; bỏ |
| `bo_dgn_nho`, `to_truoc` (V 984–989, 1321–1323) | Trình duyệt gửi lại **nhãn** mục; nhãn đổi (số tờ, TDP) thì ô nhảy về mặc định | Ô chọn tách giá trị khỏi nhãn; bỏ |
| `bo_dgn_moi`, `to_doi`, `thua_doi`, `so_to_xoa` | Không được gán key của ô sau khi ô đã vẽ → ghi "ý định" rồi áp ở lượt sau | Gán thẳng trạng thái |
| `doc_cho` + key ô tải lên đổi `up_dgn_<n>` + `KU.bo_file_tai_len` | Trong callback không vẽ được tiến độ; ô không tự trống; Streamlit giữ bytes file tới khi đóng tab | `POST` multipart + tiến độ tải lên của trình duyệt; bỏ cả ba |
| `cn_nap` trong key ô nhập + `qc_goc` / `cn_goc` | Ô giữ giá trị theo key; muốn nạp giá trị vừa lưu phải đổi key | Form điều khiển bằng state. **Giữ** ngữ nghĩa "so với giá trị lúc mở thẻ" |
| `st.rerun()` 17 chỗ, `st.stop()` 5 chỗ | Mô hình chạy lại script | Cập nhật state cục bộ; "dừng trang" thành trạng thái lỗi của khu vực |
| Fragment 3 giây gọi `st.rerun()` khi việc xong | Không có đẩy sự kiện | Hỏi định kỳ hoặc SSE của nền móng |
| Khối quản lý vẽ **trước** bản đồ dù là tab thứ hai (V 1242–1248) | `st.stop()` ở tab Bản đồ sẽ làm mất tab quản lý | Hai tab độc lập |
| HTML thẻ thửa ghép chuỗi + `html.escape` (V 1464–1505, 1557–1569); CSS hàng bộ đặt ở `app.py` vì `st.html` tại chỗ đè toast | Không có component | Template Vue tự escape. **Lưu ý**: tooltip / `divIcon` / `innerHTML` của Leaflet vẫn là chuỗi HTML → vẫn phải giữ hàm `esc()` (V 216–220) |
| `ResizeObserver` gọi `invalidateSize` (V 679) | iframe dựng lúc tab ẩn đo cỡ 0 | Vẫn cần `invalidateSize` khi tab bản đồ hiện lại / đổi bố cục |
| `st.cache_data` nhiều tầng + `st.cache_data.clear()` khi code đổi | Chạy lại script mỗi lượt | Nhớ đệm phía máy chủ theo (file, mtime / phiên bản) |

**Hành vi PHẢI giữ nguyên** (người dùng đã chốt, có test hoặc tài liệu):

1. Mỗi lần chỉ vẽ một tờ; ô Tờ là hợp tờ mọi bộ; nhãn `81 (cả 2 bộ)` / `82 (chỉ …)` / ` · N thửa <TDP>`.
2. Năm nền, thứ tự và mặc định; không ghi nguồn; thước chỉ mét; `maxZoom` 22 với `maxNativeZoom` theo nền.
3. Màu tám trạng thái, ba cách tô, kiểu "TDP khác", nét đứt thửa đã cập nhật, kiểu bộ phụ, nhãn và tooltip đúng nội dung.
4. Chú giải đếm theo tờ, bấm chip để ẩn / hiện; lọc *Chỉ thửa chưa cập nhật*, *Chỉ thửa khác nhau (N)*, mắt từng bộ, gạt so sánh trái phụ – phải chính.
5. Ô tìm: cú pháp, năm câu báo, tự mở tờ khác rồi tìm tiếp.
6. Toàn bộ phím tắt và các luật bỏ qua; bảng hướng dẫn `?` liệt kê đúng `NUT` + `PHIM`.
7. Lựa chọn bản đồ và khung nhìn theo tờ được nhớ giữa các lần mở.
8. Bấm thửa → thẻ; thửa bộ phụ đã ghép → thẻ của thửa bộ chính; chưa ghép → thẻ "chỉ có ở bộ phụ" không có ô nhập.
9. Thẻ hai tab *Thông tin* (mở sẵn mỗi khi sang thửa khác) → *Quy chủ*; tự lưu khi đổi ô, **không có nút Lưu**; lưu xong thẻ giữ nguyên thửa và tab; mở thẻ không tự lưu.
10. Thẻ *Cần quy chủ*: `còn/tổng`, *Ẩn đã quy chủ* mặc định bật, ô Tờ theo tờ đang xem.
11. Chọn file `.dgn` là lưu + đọc ngay; cùng tên thay file cũ; ô tải lên trống lại.
12. Chữ gọi việc là **đọc**, không dùng "xuất" (chốt 24/10/2026).
13. Khung bản đồ vừa màn 1366×768 (cao 560 px), cột phải cao bằng và tự cuộn.
14. Mọi câu thông báo nguyên văn ở mục 3 và mục 10; thông báo không lộ đường dẫn code, tên lỗi Python, PID, lệnh.

---

## 10. Quy tắc nghiệp vụ và chốt an toàn nằm trong code giao diện

### 10.1 Trạng thái thửa (`BD.trang_thai`, 434–451) — xét **theo thứ tự**

1. Thửa Bước 1 thuộc TDP khác TDP đang chọn → **TDP khác**.
2. Bản ghi cập nhật có *Xác minh chủ = Đã xác minh* (dữ liệu cũ / sửa tay trên bảng kho) → **Đã xác minh**.
3. Không có trong Bước 1 → **Không có trong danh sách phân loại**.
4. Có lý do ở sheet *Cần rà soát* → **Cần rà soát**.
5. Sheet nguồn chứa *Chưa có chủ* → **Chưa có chủ**; chứa *Có chủ* → **Có chủ**; chứa *UBND* → **Đất UBND**; còn lại → **Khác**.

Sheet Bước 1 đọc vào: *Đất ở - Có chủ*, *Đất ở - Chưa có chủ*, *NN - Có chủ*, *NN - Chưa có chủ*, *Đất UBND*, *Đất khác* (tiêu đề ở dòng 2); khóa lặp giữa các sheet giữ dòng đầu; mọi chuỗi về NFC. Khóa ghép = `Mã tờ-thửa` dạng `<tờ>_<thửa>` (`make_key`, `scripts/1_process_land_data.py:86`).

Hệ quả cần biết: từ 04/11/2026 thẻ không còn ô *Xác minh chủ*, nên **quy chủ không đổi màu trạng thái** ở cả hai chế độ (chế độ máy dòng còn giữ nguyên sheet — người dùng chọn 05/11/2026). Thửa vừa quy chủ chỉ thêm viền nét đứt "đã cập nhật" và tên chủ mới trong nhãn / tooltip; trạng thái *Đã xác minh* chỉ còn đến từ dữ liệu cũ hoặc sửa tay trên bảng kho.

### 10.2 Cần quy chủ (`BD.danh_sach_quy_chu`, 480–507)

Thửa thuộc sheet *Đất ở - Chưa có chủ*, *NN - Chưa có chủ*, hoặc *Đất khác* không có Tên chủ lẫn Thông tin chủ; chỉ thửa trong phạm vi TDP. Chế độ máy: thửa *Đất khác* đã quy chủ trên bản đồ vẫn nằm trong danh sách (đánh dấu đã quy chủ). Sắp theo tờ rồi thửa (số trước chữ).

### 10.3 Tải lên và đọc

- Chỉ nhận đuôi `.dgn`; chỉ dùng **tên trần** của file gửi lên (`Path(name).name`, V 856) — tên có `..\` hay ổ đĩa không ghi ra ngoài thư mục bộ.
- Cùng tên → ghi đè file cũ rồi đọc lại.
- File vào **bộ đang chọn** ở ô chọn bộ (không theo thư mục gốc của file).
- `--to` chỉ khi đúng **một** file; file đã đọc ra nhiều tờ (file tổng) không nhận; dùng xong xóa ô để số cũ không áp nhầm.
- Runner bận việc khác → **không lưu file**.
- "Cần đọc" = *Chưa đọc*, *Cần đọc lại*, *Lỗi*. *Cần đọc lại* so sha256 nội dung `.dgn` với `sha_nguon` của tờ (tờ không ghi sha thì so giờ sửa); *Lỗi* khi mọi tờ của file đều lỗi (`xep_dgn`).
- Đọc ngầm đang chạy → khóa như đang đọc (hai lượt chồng nhau bám chung một MicroStation).
- Máy đang mở MicroStation → lượt đọc báo cho từng file câu *MicroStation đang mở trên máy này…* và trang hiện đủ câu đó trong danh sách lỗi, không bắt mở Log.

### 10.4 Không xóa vĩnh viễn file người dùng

- **Bỏ bộ**: thư mục `.dgn` **dời** sang `dau_vao/ban_do/_cu_<giờ>/<bộ>/`; chỉ xóa thư mục tờ đã đọc (dữ liệu suy ra, đọc lại được). Không bỏ bộ chính khi còn bộ khác (*Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới xóa*). Bộ mang mã thư mục hệ thống `raw` / `sao_luu` → từ chối (*Bộ "<mã>" trùng thư mục hệ thống … — không bỏ từ trang; sửa tay ban_do/bo_ban_do.json*). Chế độ kho: từ chối.
- Mã bộ sinh từ tên (bỏ dấu, chữ thường, `_`, tối đa 40 ký tự), không bao giờ là `raw` / `sao_luu`, trùng thì thêm `_2`, `_3`. Tên bộ lưu NFC gọn khoảng trắng; trùng tên xét không phân biệt hoa thường / cách gõ dấu. Bộ đầu tiên hoặc bộ có mã `sau_quy_hoach` tự thành bộ chính.
- **Xóa tờ không rõ nguồn** là chỗ duy nhất xóa hẳn (JSON + raw — dữ liệu suy ra), có hộp xác nhận ghi rõ *Không hoàn tác được.*
- **Dừng đọc** phải qua **Xác nhận dừng**.
- Lưu ý khi chuyển: nút **Bỏ bộ…** hiện **không** có hộp xác nhận riêng (chỉ có câu giải thích ngay trên nút) — câu hỏi mở 3.

### 10.5 Quy chủ

- Chỉ ghi **ô đã đổi** so với giá trị lúc mở thẻ, so sau khi chuẩn hóa như lúc ghi (`T.chuan_so`: thành chuỗi, NFC, bỏ khoảng trắng đầu cuối).
- Máy: mỗi ô đổi = một dòng nhật ký (Thời điểm, Máy, TDP, Phiên, Sheet, Mã tờ-thửa, Cột, Cũ, Mới); cột sửa được: **Tên chủ**, **Ghi chú**. Phiên = phiên Bước 1 mới nhất của TDP của thửa; không có phiên thì chỉ ghi nhật ký. Thông báo nổi *Đã lưu thửa <mã> — đang ghi vào file phân loại*.
- Lỗi: *Không ghi được: nhat_ky_quy_chu.xlsx đang mở trong Excel. Đóng Excel rồi sửa lại ô.* · *Không ghi được nhật ký quy chủ: … — giá trị vẫn còn trong ô, sửa lại ô để lưu lại.*
- Chuỗi bắt đầu bằng `=` ghi thành chữ, không thành công thức.
- Kho: `BD.kiem_cap_nhat` — lỗi nối * — chưa lưu.*; xóa tên chủ của thửa đang *Đã xác minh* thì bỏ luôn *Xác minh chủ*; giá trị danh mục lạ thành rỗng; ba cột không còn ô (*Xác minh chủ*, *Tình trạng cấp GCN*, *Số điện thoại*) ghi lại giá trị đang có. Thông báo *Đã lưu thửa <mã>* (+ * (có ô không lưu — xem cảnh báo)*). Lỗi: *Không lưu được lên kho: … (giá trị vẫn còn trong ô)* · *Không ghi được bảng cập nhật: … — giá trị vẫn còn trong ô, sửa lại ô để lưu lại.* Mỗi lần đổi một ô giữ đúng 2 lượt đọc + 2 lượt ghi Sheets (hạn mức 60 đọc / phút / người).

### 10.6 Khác

- Đổi tờ → bỏ thửa đang chọn. Đổi bộ chính / bỏ bộ → bỏ thửa đang chọn.
- Tờ không có ở bộ chính vẫn mở được (chỉ có lớp bộ phụ).
- JSON tờ hỏng: *không đọc được <tờ>.json (…) — file hỏng / chép dở: đọc lại file .dgn của tờ ở tab "Quản lý bản đồ" (chọn file → Đọc lại)*; kho: *không đọc được trên kho (…)* / *không đọc được JSON tờ trên kho (…) — …*.
- Ghép hai bộ (`BD.ghep_hai_bo`): cùng số thửa trước, còn lại theo vị trí; "khác" = loại đất, chủ (so sau khi về NFC, không phân biệt hoa thường và khoảng trắng — vẫn phân biệt dấu), diện tích tính lệch > 1 m² **và** > 1 %, hoặc tâm dịch > 0,5 m khi diện tích không lệch (*ranh khác (tâm dịch)*).
- Mọi chữ dữ liệu ghép vào HTML phải escape.
- Chưa có phiên Bước 1 nào: mọi thửa là *Không có trong danh sách phân loại*, không có thẻ Cần quy chủ.

---

## 11. Test hiện có

| File | Tổng | Liên quan trang | Canh hành vi gì | Khi chuyển |
|---|---|---|---|---|
| `tests/test_ban_do.py` | 37 | 37 | Lõi: dựng đa giác, nhãn, `xu_ly`; `ghep` / trạng thái / GeoJSON / khung; `nap_gd1`; `danh_sach_quy_chu`; bảng cập nhật; `danh_sach_dgn`, sha; thông báo theo pha, `ket_qua_doc`, `log_gon`; tạo / đổi / bỏ bộ; ghép hai bộ; phạm vi TDP | **Giữ nguyên** |
| `tests/test_quy_chu.py` | 6 | 6 | Nhật ký, `ap_dung`, `moc_doc`, không đè file vừa ghi lại, Bước 1 áp lại, phủ nhật ký | **Giữ nguyên** |
| `tests/test_rs_ban_do.py` | 49 | 44 (5 test của Báo cáo ngày) | Xem bảng dưới | Phần lớn viết lại |
| `tests/test_rs_microstation.py` | 15 | 6 | Đọc ngầm khóa trang, không hiện PID (T4-201 + đối chứng); dừng chế độ kho không `taskkill` PID vùng tạm cũ (T4-203 + đối chứng); kết quả hiện đủ câu MicroStation đang mở (T9-901b + đối chứng). 9 test còn lại là `doc_dgn` / `xuat_ban_do_ngam` | 6 test → test API / service; 9 test giữ |
| `tests/test_bang_kho_loai_b.py` | 8 | 3 | `test_cap_nhat_thua_tren_sheet`, `test_bo_ban_do_tu` (giữ); `test_trang_ban_do_che_do_kho_doc_tu_kho` (trang đọc bộ, tờ, Bước 1 từ kho) | Cái cuối → test API chế độ kho với kho giả |
| `tests/test_ui_pages.py` | 29 | 10 | Trang dựng được khi rỗng; chỉ thấy tờ của địa bàn đang chọn; bố cục phẳng; hai bộ + tạo / bỏ bộ; giữ bộ / tờ khi nhãn đổi; *Không so sánh*; tải lên xong ô trống + kết quả ghi tên bộ + bảng sắp theo tờ; thẻ điền sẵn chủ Bước 1, mở thẻ không tự lưu, Cần quy chủ; toàn màn hình (đọc chuỗi nguồn); thông báo Đọc bản đồ xong | Xem dưới |
| `tests/test_tai_lieu_khop_ma.py` | 21 | 4 | Phím trong `PHIM` khớp hai tài liệu; màu `TRANG_THAI` khớp HUONG_DAN; hộp *Xóa hẳn* ghi *Không hoàn tác được*; ô *So với bộ* có từ hai bộ | Giữ ý, trỏ sang nguồn mới (đang regex trên V) |
| `tests/test_hieu_nang_kho_ui.py` | 17 | 4 | Số lời gọi kho: tạo bộ ≤ 8; mỗi lượt vẽ không gọi kho; tự lưu không hỏi lại bảng; đổi TDP không tải lại Bước 1 | → đếm lời gọi ở tầng API |
| `tests/test_giao_dien_kho.py` | 22 | 1 | Kho: đọc qua bộ chạy, dừng riêng script | → test API |
| `tests/test_rs_giao_dien.py` | 68 | 3 | T5-101: tab cũ bấm bỏ bộ / chọn file `.dgn` sau khi tab khác đổi địa bàn → không làm trên địa bàn mới (+ đối chứng) | → test API theo quy ước địa bàn mới |
| `tests/test_rs_kho.py` | 67 | 3 | Kho 96 % → tải `.dgn` báo đỏ, không tải, không đọc; tải lên kho xong bỏ file khỏi RAM; `_ghi_json` hai bên cùng tờ | 1 → API; 1 bỏ (mẹo Streamlit); 1 giữ |
| `tests/test_nfc.py` | 14 | 1 | Nhật ký gõ dấu rời → thẻ không vỡ, không tự lưu | → test API |
| `tests/test_dong_goi.py` | 23 | 1 | Danh sách file bản `--chi-ra-soat` (không kèm trang) | Sửa theo cấu trúc mới |

**`tests/test_rs_ban_do.py` chi tiết:**

| Lớp (số test) | Hành vi | Chuyển thành |
|---|---|---|
| `TestC4bBanDo` (11) | Số tờ chỉ áp khi đọc lại đúng 1 file; gợi ý bộ kế tiếp + bộ chính tự đổi; ô theo giá trị trên đĩa khi tab khác đổi; ô Tờ của Cần quy chủ theo tờ đang xem; đổi địa bàn không mở thửa cùng mã; một câu khi chưa có bộ; cỡ khung / nhãn ô Tờ; bề rộng ô tìm; thẻ thửa escape chữ dữ liệu; tài liệu gọi đúng nhãn nút | **API**: quy tắc số tờ, gợi ý bộ, lỗi trùng tên, đặt lại ngữ cảnh khi đổi địa bàn. **Component**: escape, ô Tờ theo tờ, một câu. **Bỏ**: đo px / regex CSS trên nguồn Streamlit |
| `TestC4bBanDoJs` (3) | Chạy JS thật trong node với Leaflet giả: tooltip / nhãn / bảng lớp không dựng thẻ từ dữ liệu; chủ xác minh gõ tay hiện đúng; Space không bị bản đồ nuốt | **Test component** (vitest) cho `esc()` và bộ xử lý phím |
| `TestC1bBanDoXoa` (3) | `xoa_dgn` / `xoa_bo` dời sang `_cu_`; nhãn nút không còn "Xóa hẳn" cho bộ | 2 giữ (lõi); 1 → component |
| `TestC1bCapNhatThua` (8) | Hai tab lưu cùng lúc không mất thửa, không lỗi file tạm; kho báo xung đột; trang bắt lỗi ghi khác; mã bộ không trùng thư mục hệ thống | Lõi giữ; "trang bắt lỗi ghi" → **API** trả câu lỗi, không 500 |
| `TestC5bTuLuuBanDo` (6) | Kho: tự lưu mỗi ô không đọc lại cả bảng; giữ 2 đọc + 2 ghi; 429 báo vượt hạn mức; người khác lưu xen vẫn báo xung đột | **API** + lõi kho |
| `TestC2cBanDoBaoCaoNgay` (2 của trang) | JSON tờ hỏng → câu lỗi; nhật ký hỏng → câu lỗi nêu sheet | **API** |
| `TestC1Rv` (5) | Tab khác vừa lưu thửa khác thì ô vừa đổi vẫn lưu; ô không đổi không ghi trả về cũ; kho: báo trùng không đè; xóa chủ của thửa Đã xác minh | **API** (`PUT …/quy-chu` với `goc`) |
| `TestC4Rv` (6) | Dùng số tờ xong ô tự xóa (đọc lại, tải lên); file tổng không nhận số tờ; dừng phải qua xác nhận; nút tải có ⬇; tài liệu gọi đúng nút | 3 → **API**; 1 → component; 2 → nhãn / tài liệu |

**Chỉ canh mẹo Streamlit — bỏ khi chuyển**: giữ bộ / tờ khi nhãn mục đổi (`bo_dgn_nho`, `to_truoc`); ô tải lên đổi key; bỏ file khỏi RAM Streamlit; các phép kiểm chuỗi nguồn về `bdk-full`, `[data-stale]`, `cot_phai`; `_theo_goc`; key ô có `cn_nap`; kết nối kho mới sau khi nạp lại code; cỡ px iframe.

---

## 12. Tài liệu phải sửa khi chuyển

| File | Chỗ |
|---|---|
| `docs/giao-dien.md` | **Cả mục 6** (dòng 268–404): 6.1 chế độ kho, 6.2 bộ + bố cục tab, 6.3 so sánh, 6.4 khối file `.dgn` (đầy key Streamlit: `_theo_goc`, `up_dgn_<n>`, `bo_dgn_nho`, fragment, `doc_cho`), 6.5 nhúng + JS (`BanDoTuongTac`, `st_folium`, `bdk-full`), 6.7 quy chủ (`session_state['qc_goc']`, `cn_nap`, `cn_vua_luu`), 6.8. Câu phím tắt ở 6.5 đang bị test khóa định dạng (*- Phím tắt …: Space về tờ, …*). Mục 9 (kho trên giao diện) và mục 10 (nạp lại code) cũng nhắc tới trang, sửa cùng lúc |
| `docs/HUONG_DAN_SU_DUNG.md` | Mục 2b: hàng `**Bản đồ**` (dòng 58 — rất dài; câu phím tắt *Space về tờ, …* và câu *Màu: …* bị test khóa) và các dòng 49–50, 59, 61, 69; mục 2c (111, 114); mục 3 (131, 141); mục 6 bảng lỗi (403–404, 425–431, 461); Hỏi đáp nhóm **Bản đồ** (627–637) và các câu 489, 491, 515–528 |
| `ui/core/huong_dan.py` | Phải khớp từng chữ với HUONG_DAN: dòng 113, 239 (bảng lỗi), 297 (bảng thư mục), 483–497 (năm câu Hỏi đáp nhóm *Bản đồ*) |
| `README.md` | Dòng 17 (hàng **Bản đồ**: danh sách file), 22 (hàng *Giao diện web cục bộ*: "Streamlit…"), 104, 106 (bảng trạng thái), 120 (số test + câu về `AppTest`), 129 |
| `docs/kien-truc.md` | Cây mã nguồn + bảng thành phần (dòng 89–90, 119, 124, 144, 159, 177–178) |
| `docs/bao-tri.md` | Mục 4 (quy ước ô có key / `_theo_goc`) và các mốc quyết định của trang (dòng 45–173) |
| `docs/loi-thuong-gap.md` | Các dòng lỗi của trang (29, 51, 161–164, 205–224, 246–251, 259, 278) — câu giữ, chỗ tả giao diện sửa |
| `docs/cac-buoc.md` | Mục 10: các câu nhắc nút ⏹ Dừng và trang khóa nút (515–516, 540–545) |
| `docs/kho-drive.md` | Mục 8.8 (dòng 654) và phần "nhớ đệm và số lời gọi kho của giao diện" |

---

## 13. Thành phần dùng chung và thành phần riêng

**Cần nền móng cung cấp:**

1. **Khung chạy việc**: bắt đầu việc (nhãn, script, đối số, biến môi trường `GTDD_DIA_BAN`), trạng thái (đang chạy, nhãn, argv, thời gian đã chạy, mã thoát, file log, giờ bắt đầu / kết thúc, số việc đã xong), đọc N dòng cuối, dừng; luật "một việc một lúc" kèm câu lỗi; cập nhật 3 giây hoặc đẩy sự kiện. Trang cần thêm hai chỗ móc: hàm diễn giải log riêng và hành động dừng riêng (tắt MicroStation, dọn raw).
2. **Khung log**: xem log gọn / đầy đủ, nút tải `.txt` UTF-8 có BOM (đọc lúc bấm).
3. **Tải file lên**: nhiều file, lọc đuôi, tiến độ, tự trống sau khi gửi, giới hạn dung lượng (file tổng cỡ 12 MB); kho: tiến độ từng file.
4. **Hộp xác nhận / popover** (Dừng → Xác nhận dừng; Xóa hẳn) và **popover form** nhỏ (Thêm bộ, Sửa bộ) có ô chọn màu.
5. **Bảng** chọn nhiều dòng, sắp theo cột số, cột có chú thích, chiều cao giới hạn.
6. **Thông báo**: toast, khung info / warning / error / success, thông báo "một lần".
7. **Ngữ cảnh địa bàn + TDP** dùng chung và cách xử lý "đổi ở tab khác".
8. **Thông báo việc xong ở trang khác** (toast một lần + khối nhắc kèm liên kết, cờ "đã xem").
9. **Chuẩn hóa câu lỗi** ở tầng API (`thong_bao.cau_loi`), không trả traceback.
10. **Chế độ kho**: trạng thái đăng nhập, câu lỗi kho gần nhất, nút "Đọc lại kho", liên kết mở trên Drive.
11. Tab, ô chọn tách giá trị / nhãn, công tắc, thanh tiến độ, khung gập.

**Riêng của trang:**

- Component **bản đồ Leaflet** (chuyển từ `BanDoTuongTac`): nền, hai lớp + pane, kiểu, nhãn, tooltip, chú giải, ô tìm, bảng cài đặt, bảng lớp, gạt so sánh, chọn nền có ảnh mẫu, bảng hướng dẫn, phím tắt, toàn màn hình, lưu lựa chọn. Giao diện ra ngoài: sự kiện chọn thửa, yêu cầu đổi tờ; lệnh "tô đỏ + phóng tới thửa", "vá thuộc tính một thửa".
- **Thẻ thửa** (ba dạng; tab Thông tin / Quy chủ; bảng hai bộ) và **thẻ Cần quy chủ**.
- **Khối lần đọc** (dải pha, câu, kết quả, danh sách lỗi kèm cách xử lý, bảng chi tiết tờ) và **bảng file `.dgn`**.
- Service Python của trang (mục 2.4).

---

## 14. Độ lớn, cách chia, rủi ro, câu hỏi mở

### 14.1 Độ lớn: **rất lớn (XL)** — trang lớn nhất

- 1 744 dòng trang, trong đó ~650 dòng CSS + JS Leaflet viết tay; ~35 điểm tương tác; ~20 endpoint.
- Hai chế độ lưu trữ (máy / kho) với ngữ nghĩa lưu khác nhau.
- Một việc chạy lâu có dừng nhiều bước (tiến trình con + MicroStation ngoài cây tiến trình) và một luồng ghi nền.
- Bù lại: lõi (BD 999 dòng, QC, script) dùng lại nguyên, đã có 43 test thuần Python; JS bản đồ gần như chép sang được.

### 14.2 Đề xuất chia ba phần làm nối tiếp

| Phần | Phạm vi | Ranh giới | Độ lớn |
|---|---|---|---|
| **A. Xem bản đồ** (chỉ đọc) | `GET /tong-quan`, `GET /to/{to}`; component bản đồ đầy đủ; ô Tờ, *So với bộ*; thẻ thửa tab *Thông tin*, thẻ "chỉ có ở bộ phụ", thẻ trống; các trạng thái lỗi / rỗng của mục 3.0–3.1 | Không ghi gì. Tab *Quy chủ* tạm chỉ hiện ba câu "không sửa được". Xong khi: mở được mọi tờ đang có trên đĩa, so hai bộ, phím tắt + toàn màn hình + lưu lựa chọn chạy đúng | L |
| **B. Quy chủ** | `GET /can-quy-chu`, `PUT /thua/{ma}/quy-chu`, `GET /quy-chu/ghi-nen`; thẻ *Cần quy chủ*; tab *Quy chủ* (máy trước, kho sau); vá thuộc tính thửa sau khi lưu | Dựa vào A qua hai lệnh của component bản đồ (mở / tô đỏ thửa, vá thuộc tính). Không đụng tab quản lý | M (máy) + M (kho) |
| **C. Quản lý bản đồ** | Bộ (tạo / sửa / bộ chính / bỏ), bảng file, tải lên, ba nút đọc, tiến độ + dừng + log + kết quả, tờ không rõ nguồn, bố cục phẳng, phần kho, thông báo "Đọc bản đồ xong" | Dựa vào nền móng (việc, log, tải lên). Chỉ chung với A ở `GET /tong-quan`; có thể làm song song với A–B khi hợp đồng đó đã chốt | L |

Thứ tự A → B → C dùng được ngay vì dữ liệu tờ đã có sẵn trên đĩa; C là phần phụ thuộc nền móng nhiều nhất.

### 14.3 Rủi ro

1. **Trạng thái cả tiến trình**: địa bàn / TDP, runner đơn thể, luồng ghi nền, `QC._MOC`, nhớ đệm kho đều giả định một tiến trình — FastAPI phải chạy một worker, và các chốt "đổi ở tab khác" phải thiết kế lại theo quy ước địa bàn mới.
2. **Hiệu năng**: lần đầu đọc Bước 1 ~5 s; `danh_sach_dgn` đọc mọi JSON của bộ (28 MB); `phu_nhat_ky` / `danh_sach_quy_chu` duyệt cả xã mỗi lần — thiếu nhớ đệm theo mtime thì mỗi cú bấm chậm hơn bản Streamlit.
3. **Ngữ nghĩa tự lưu**: so với giá trị lúc mở thẻ, chỉ ghi ô đổi, giá trị kỳ vọng ở kho, hạn mức Sheets — dễ làm sai mà không thấy ngay (mất dữ liệu của người khác / lưu lặp).
4. **Dừng đọc và MicroStation**: MicroStation không nằm trong cây tiến trình; bộ đang đọc + danh sách tờ dự kiến (`dot_doc`) hiện nằm ở phiên trình duyệt — F5 hoặc bấm Dừng từ tab khác thì mất, code rơi về thư mục bộ chính (đọc bộ khác thì MicroStation của bộ đó không được tắt, raw dở không được dọn); bản mới phải giữ thông tin này ở máy chủ cùng với việc. Tắt máy chủ giữa lúc đọc để lại `ustation.exe` mồ côi.
5. **Chuyển JS**: `clip-path` trên `renderer._container`, pane riêng, bắt phím toàn trang, Space với component Nuxt UI; hàm `esc()` vẫn bắt buộc cho tooltip / `divIcon`.
6. **Hợp đồng dòng log** giữa script và giao diện (mục 7.1) không có kiểu dữ liệu — đổi chữ trong script là vỡ tiến độ.
7. **Tile Google không chính thức** có thể bị chặn bất cứ lúc nào; chính sách nội dung (CSP) của ứng dụng mới phải cho phép ba máy chủ tile (`mt1.google.com`, `server.arcgisonline.com`, `tile.openstreetmap.org`).
8. **Khối lượng test phải viết lại**: khoảng 60 test đang đi qua `AppTest` hoặc đọc chuỗi nguồn của trang (mục 11).

### 14.4 Câu hỏi mở cần người quyết

1. **Địa bàn / TDP** là tham số của từng lời gọi API, hay vẫn là biến của cả tiến trình như hiện nay? (quyết định cách giữ các chốt mục 8.4.)
2. **Chế độ kho** có nằm trong đợt chuyển đầu không? (máy vận hành đang chạy chế độ máy; bản đóng gói mặc định kho.) Nếu chưa, phần B-kho và các nhánh kho của C lùi lại.
3. Nút **Bỏ bộ, dời .dgn sang _cu_** hiện bấm là làm ngay: giữ vậy hay thêm hộp xác nhận như nút Dừng?
4. Có giữ tile **Google** không chính thức làm nền mặc định không?
5. **Tờ đang xem / bộ so sánh** có cần nhớ qua lần mở sau (URL hoặc localStorage) không? Hiện chỉ nhớ trong phiên; hướng dẫn sử dụng lại nói lựa chọn tờ "được ghi nhớ cho lần sau".
6. Câu cảnh báo *… (xem đối chiếu "Trong Bước 1, không thấy trên bản đồ" ở cuối trang)* trỏ tới bảng đã bỏ: giữ nguyên văn hay sửa?
7. Thời điểm coi là **"đã xem" kết quả đọc**: mở trang Bản đồ (như hiện nay) hay phải mở tab Quản lý?
8. Khung log của trang dùng **khung log chung** (tô màu) của nền móng, hay giữ chữ đơn như hiện nay?
9. Dòng *Đang ghi vào file phân loại…* và cột *Đang đọc…* có nên tự cập nhật (hỏi định kỳ) không? Hiện chỉ đổi khi có thao tác kế tiếp.
10. Các hàm không còn giao diện (`doi_chieu`, `so_sanh_bo`, `xoa_dgn`, KML): tiếp tục không lộ ra API?

---

## Phụ lục A — Chỗ tài liệu / chú thích lệch code (đã ghi theo code)

| Chỗ | Tài liệu / chú thích nói | Code |
|---|---|---|
| `docs/giao-dien.md` mục 6.4 (dòng 323), `docs/cac-buoc.md` (dòng 541) | Cảnh báo đọc ngầm có `pid N` và kèm lệnh `--trang-thai` / `--dung` | V 1122–1123: không PID, không lệnh — *… Tiến độ hiện ở cửa sổ đen của lần đọc đó; cần dừng thì báo quản trị.* (test T4-201 kiểm không hiện PID) |
| Docstring đầu V (dòng 1–12) | Còn tả khối "thông tin tờ, KML, đối chiếu Bước 1, so sánh hai bộ", "bỏ file", cập nhật vào `CAP_NHAT_THUA.xlsx` | Các khối đó đã bỏ 03–04/11/2026; chế độ máy ghi nhật ký + file phân loại từ 05/11/2026 |
| V 1608–1609 (câu cảnh báo) | Trỏ tới bảng đối chiếu "ở cuối trang" | Bảng đã bỏ 03/11/2026 (V 1740–1742) |
| V 1047 (chú thích nút Bỏ bộ) | *CAP_NHAT_THUA.xlsx (theo địa bàn) giữ nguyên.* | Chế độ máy không còn dùng file này (chỉ hiện ở chế độ máy vì kho không có nút) |
| `docs/HUONG_DAN_SU_DUNG.md` dòng 58 | *Nút **Tờ**/**Thửa** dưới nút zoom*; *Lựa chọn tờ, nền, màu và vị trí được ghi nhớ cho lần sau* | Hai nút chỉ có biểu tượng (title *Về trọn tờ đang mở* / *Về thửa vừa bấm…*); tờ đang xem chỉ nhớ trong phiên, còn nền / màu / vị trí mới lưu `localStorage` |
| Đề bài khảo sát | "16 `st.toggle`", "14 `st.cache_data`", "xác nhận trước khi xóa bộ" | 2 công tắc Streamlit thật (15 chỗ còn lại là `classList.toggle` của JS); 10 decorator `st.cache_data` + 1 `st.cache_resource` (4 dòng là chú thích); Bỏ bộ không có bước xác nhận riêng |

# Bổ sung sau soát

> Soát độc lập ngày 10/11/2026, đối chiếu với mã ở `958c9c2` và `87b3579` (các file trong phạm vi giống hệt nhau ở hai commit — mục C). Đã đọc trọn `ui/views/5_ban_do.py`, `ui/core/ban_do.py`, `ui/core/logview.py`, `scripts/xuat_ban_do.py`, `scripts/quy_chu.py`, `ui/core/runner.py` và `docs/giao-dien.md` mục 6; đọc phần liên quan của `ui/app.py`, `ui/core/kho_ui.py`, `ui/core/paths.py`, `ui/core/thong_bao.py`, `scripts/config.py`, `scripts/kho/to_ban_do.py`, `scripts/ban_do/doc_dgn.py`, `scripts/xuat_ban_do_ngam.py`, `scripts/chuyen_cau_truc_du_lieu.py` và các file test. **Không chạy test, không chạy ứng dụng**: mọi nhận định về hành vi là từ đọc mã.
> Viết tắt như đầu file (V, BD, QC, XB, XBN, KU); thêm **CCT** = `scripts/chuyen_cau_truc_du_lieu.py`, **RN** = `ui/core/runner.py`.
> Kết quả chung: 44 lời gọi thành phần tương tác của V (kể cả `st_folium`, popover, khung gập, bảng chọn dòng, nút liên kết) đều đã có trong bản đặc tả với nhãn đúng; hơn 120 chỗ dẫn file:dòng mở lại đều khớp, trừ các điểm ở mục A. Chỗ yếu của bản đặc tả không nằm ở mô tả giao diện mà ở các **chốt an toàn đang "nhờ" cơ chế của Streamlit** (nút `disabled`, bộ lọc đuôi file của ô tải lên, ô chọn chỉ nhận giá trị trong danh sách, lượt chạy lại bỏ cú bấm khi địa bàn đổi): sang REST chúng biến mất nếu không dựng lại ở máy chủ.

## A. Sai cần sửa (ý trong bản đặc tả → điều đúng theo mã)

1. **Mục 3.0, hàng "nằm phẳng"** — "(.dgn / JSON ở gốc, chưa chia bộ)" → Điều kiện thật **không xét đã có bộ hay chưa** và có ba nhánh: có `.dgn` ngay trong `dau_vao/ban_do/`, HOẶC có `*.json` khác `bo_ban_do.json` ngay trong `ban_do/`, HOẶC có thư mục `ban_do/raw/` (CCT:140–150; V:730–732). Địa bàn đã chia bộ mà ai đó chép nhầm một file `.dgn` vào gốc `dau_vao/ban_do/` thì cả trang (cả tab Quản lý) dừng ở cảnh báo này. Đích chuyển **luôn là bộ mặc định `truoc_quy_hoach`** (`scripts/config.py:64`; V:733, 738; CCT:156), không phải bộ chính hay bộ đang chọn; file trùng tên ở đích bị ghi đè (cách làm của `shutil.move`, CCT:163–175 — chưa có test canh); nút không khóa theo `dang_doc`, không có bước xác nhận.
2. **Mục 3.1.2 (3), ô Tờ của Cần quy chủ** — "thêm ` (chưa có bản đồ)` nếu tờ chưa đọc" → Nhãn xét theo hợp tờ của **mọi bộ** (`t in to_list`, V:1592), còn cảnh báo lúc chọn thửa xét riêng **bộ chính** (`to_qc in to_theo_bo[chinh]`, V:1604–1606). Tờ chỉ có ở bộ phụ: nhãn KHÔNG ghi "(chưa có bản đồ)" nhưng chọn thửa vẫn ra *Tờ N chưa được đọc từ file bản đồ (<bộ chính>)…*. Trường `co_ban_do` đề xuất ở `GET /can-quy-chu` phải tách hai ý (có ở bộ nào đó / có ở bộ chính).
3. **Mục 3.2 (5), cột Trạng thái** — "trong lúc runner đọc bộ này: *Đang đọc…*" → Điều kiện thật là `dang_doc and viec_bo == ma_bo` (V:1152–1155), trong đó `dang_doc` gồm cả **đọc ngầm** (V:752) và `viec_bo` lấy từ việc `Đọc bản đồ` **gần nhất** của runner dù đã xong (V:1095). Đang đọc ngầm mà việc runner gần nhất là đọc bộ này thì bảng ghi "Đang đọc…" cho file của lần đọc CŨ (lỗi có sẵn L4).
4. **Mục 10.3** — "`--to` chỉ khi đúng một file; file đã đọc ra nhiều tờ (file tổng) không nhận" → Vế sau chỉ đúng với nút *Đọc lại … đã chọn* (V:1178–1180). Lối **tải lên** đúng 1 file có ô Số tờ thì LUÔN thêm `--to`, không xét file tổng (V:863–864); test chỉ canh nhánh đọc lại (`tests/test_rs_ban_do.py:1425–1442`).
5. **Mục 4.3, hàng khóa** — "`QC._KHOA_NK`, `QC._KHOA_FILE` … Luồng FastAPI + luồng nền + Bước 1 cùng tiến trình" → Bước 1 chạy ở **tiến trình con** của runner (`ui/trang/chay_buoc.py:664`) và tự gọi `quy_chu.ap_dung` trong tiến trình đó (`scripts/1_process_land_data.py:684–689`), nên hai khóa luồng (QC:38–39) không che được giữa giao diện và Bước 1. Chốt liên tiến trình duy nhất là so `mtime + cỡ` trước khi ghi (QC:193–195) và ghi qua file tạm — còn cửa sổ đua (lỗi có sẵn L15).
6. **Mục 10.5** — "`T.chuan_so`: thành chuỗi, NFC, bỏ khoảng trắng đầu cuối" → Còn **bỏ đuôi ".0" của chuỗi toàn số** (`scripts/2_gcn_tracker.py:240–251`: `text()` đổi "12.0" thành "12"). Phép so "ô đã đổi" phải làm ở máy chủ bằng chính hàm này, không viết lại ở trình duyệt.
7. **Mục 3.1.2, dòng cuối tab Quy chủ (máy)** — "sửa lần cuối lúc <giờ>" → Giá trị là mốc đủ ngày giờ `YYYY-MM-DD HH:MM:SS` của dòng nhật ký (QC:93; BD:271; V:1550).
8. **Mục 11, hàng `tests/test_dong_goi.py`** — "Danh sách file bản `--chi-ra-soat` (không kèm trang)" → Bản `--chi-ra-soat` **vẫn đóng gói** `ui/views/5_ban_do.py`; test canh việc chỉ bỏ `xuat_ban_do_ngam.bat` (`dong_goi/dong_goi.py:72`; `tests/test_dong_goi.py:184–188`). Trang chỉ vắng ở thanh điều hướng (`ui/app.py:207–210`).
9. **Mục 11, cột "Liên quan trang"** đếm thiếu ở năm file:
   - `tests/test_giao_dien_kho.py`: 3 chứ không phải 1 — thêm `test_bo_ban_do_tren_kho_sua_tu_ban_moi_nhat` (dòng 558) và `test_tai_dgn_len_kho_cung_ten_thi_thay_file` (578).
   - `tests/test_nfc.py`: 2 — thêm `test_ban_do_cap_nhat_tdp_bo_nfd` (259).
   - `tests/test_tai_lieu_khop_ma.py`: 5 — thêm `test_thuat_ngu_ban_do_goi_la_doc` (642), chính là test canh "hành vi PHẢI giữ" số 12.
   - `tests/test_hieu_nang_kho_ui.py`: 5 — thêm `test_tao_bo_dau_tien_link_ban_do_hien_ngay` (306).
   - `tests/test_rs_kho.py`: 5 — thêm `test_t3_106b_kho_96_phan_tram_cac_ham_tai_len_khong_tai` (541, có `tai_len_dgn`) và `test_t7_105_…` (1991; dòng 2005–2007 canh `.dgn` chỉ khác hoa / thường bị từ chối).

## B. Sót

### B.1 Chốt an toàn chỉ tồn tại nhờ Streamlit — phải dựng lại ở máy chủ

1. **Khóa "đang đọc" hiện chỉ là `disabled=` của widget** (V:999, 1017, 1079, 1082, 1168, 1182, 1192, 1209). Bản đặc tả tả nó như trạng thái nút (mục 8.3). Ở API mới phải kiểm `dang_doc` (runner chạy `Đọc bản đồ` HOẶC `XBN.dang_doc_ngam()`, V:748–752) trong chính các endpoint `POST /bo`, `PATCH /bo/{ma}`, `PUT /bo-chinh`, `DELETE /bo/{ma}`, `POST /bo/{ma}/file`, `POST /bo/{ma}/doc`, `DELETE /bo/{ma}/to-khong-ro-nguon`. Lý do ghi ở V:749–750: hai lượt đọc chồng nhau bám chung một MicroStation; Bỏ bộ thì dời thư mục bên kia đang ghi.
2. **Chốt địa bàn cho MỌI thao tác ghi, không riêng tải `.dgn`.** Hiện Bỏ bộ, Xóa hẳn, Đặt bộ chính, Lưu tên/màu, Tạo bộ, ba nút Đọc, Dừng, Chuyển bố cục phẳng và tự lưu quy chủ được bảo vệ gián tiếp: `app._dia_ban_doi_o_tab_khac()` gọi `st.rerun()` trước khi trang chạy nên cú bấm bị bỏ (`ui/app.py:582–593`), cộng key ô quy chủ có địa bàn + TDP (V:1519, 1671). REST không có "lượt chạy lại bỏ cú bấm" → từng endpoint ghi phải nhận địa bàn + TDP trình duyệt đang hiển thị và từ chối khi lệch. Test gốc `tests/test_rs_giao_dien.py:850` chính là "tab cũ bấm Bỏ bộ xóa bộ cùng mã của địa bàn tab kia vừa chọn"; 898 và 927 là lối tải `.dgn`. (Đặc tả `01-vo-ung-dung.md` dòng 317–325, 682 đề xuất header `X-GTDD-Dia-Ban` / `X-GTDD-TDP` và mã 409 `ngu_canh_doi` — mọi route ghi của trang này phải gắn phụ thuộc đó.)
3. **Giá trị hiện do widget giới hạn sẽ thành chuỗi tự do.** Số tờ (ô chọn, V:1350), mã bộ (V:993, 1364), tên file `.dgn` để đọc lại (chọn dòng, V:1164), tờ cần xóa (V:1212) đều được ghép thẳng vào đường dẫn (`cfg.thu_muc_bo_ban_do(ma)`, `f'{so_to}.json'` V:786, `tm['DGN'] / ten` V:796, BD:742). API phải đối chiếu từng giá trị với danh sách thật (bộ trong `bo_ban_do.json`, tờ của `paths.list_ban_do`, file trong bảng file, tờ trong danh sách không rõ nguồn) trước khi dùng; giá trị lạ (`..`, đường dẫn) → từ chối.
4. **Kiểm đuôi `.dgn` ở chế độ máy chỉ nằm trong widget** (`type=['dgn']`, V:1076); mã lưu file ghi thẳng mọi thứ nhận được (V:855–858). API phải tự kiểm (chế độ kho đã có, không phân biệt hoa / thường — KU:878).
5. **TDP đổi ở tab khác** cũng bỏ cú bấm và báo câu riêng (bản đặc tả mới chép câu của địa bàn): *Thôn / TDP vừa được đổi ở tab khác: A → B. Trang đã nạp lại theo thôn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.* (`ui/app.py:325–335, 625–628`; `tests/test_ui_pages.py:415`).
6. **Khi runner đang chạy bất kỳ việc gì, ô Tỉnh / Phường-xã / Thôn-TDP và nút Thêm ở thanh bên đều khóa** (`ui/app.py:341–343, 532, 539–542, 550, 576`) → trong lúc Đọc bản đồ không đổi được địa bàn; `_huy_doc` (V:899) và `dot_doc` dựa vào điều đó (dùng `cfg` hiện hành). Đọc NGẦM thì không khóa địa bàn.
7. **Dừng việc `Đọc bản đồ` chỉ có ở trang này**: các trang khác chỉ dừng việc của mình (`ui/trang/chay_buoc.py:378–404`, `ui/views/7_bao_cao_ngay.py`, `ui/views/8_quan_tri_kho.py`). Nếu nền móng có `POST /api/viec/dung` chung (đặc tả `03-chay-buoc.md` dòng 291 = `runner.stop`) thì với nhãn `Đọc bản đồ` phải đi qua `_huy_doc` (V:892–905); `runner.stop()` trần ở chế độ kho giết bộ chạy đang đẩy tờ, ở chế độ máy để lại MicroStation mồ côi.

### B.2 Tab Quản lý bản đồ

8. **"Đọc lại tất cả" và "Đọc N file cần đọc" không có bước xác nhận** dù ghi đè tờ đã có (V:1168–1197). Ghi nhận hành vi hiện tại.
9. **Tải lên chế độ kho — các nhánh chưa nêu**: (a) tên chỉ khác hoa / thường với file đã có → từ chối, câu *đã có <tên> trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại* (KU:743–757, 881; `tests/test_rs_kho.py:2005–2007`); (b) tên về NFC + tên trần (KU:462–464, 875); (c) một phần file bị từ chối → khung đỏ *Không tải lên: <tên> — <lý do>; …* nhưng các file tải được VẪN được đọc (V:849–853), và nếu sau đó lệnh đọc lỗi thì câu này bị câu lỗi chạy đè mất (V:865–867); (d) thanh đầu *Đang tải N file .dgn lên kho…* (V:840) rồi mới *Đang tải lên kho i/N: <tên>* (V:843); (e) lỗi kho giữa chừng → *Không tải lên kho được: …*, file đã lên kho ở lại với trạng thái Chưa đọc, không chạy đọc (V:844–846).
10. **Ô Số tờ không được kiểm là số**: chuỗi gõ đưa thẳng vào `--to` (V:863–864, 1178–1185) trong khi script khai `--to type=int` (XB:276). Gõ chữ → script thoát mã 2 với dòng lỗi tiếng Anh của argparse, trang báo *Không đọc được tờ nào — xem Log*, ô vẫn bị xóa (V:868–869, 1189), nhãn nút vẫn ghi *thành tờ <chữ đã gõ>*; với tải lên thì file đã được lưu.
11. **Lỗi hiện KHÔNG được bắt** — chép nguyên sang API sẽ thành HTTP 500: `KeyError` của `BD.doi_bo` / `dat_bo_chinh` / `xoa_bo` khi bộ vừa bị tab khác bỏ (BD:131–132, 142–143, 161–162; V:1027, 1037, 1055 chỉ bắt `KhoLoi` / `ValueError`); `OSError` của `shutil.move` / `rmtree` trong `xoa_bo` (BD:169–174), của `BD.xoa_to` (BD:742–745; V:1212–1213), của `write_bytes` khi lưu `.dgn` (V:857–858 — lúc đó ô tải lên đã bị xóa, V:825), của `chuyen_bo_ban_do_phang` (V:738); `OSError` khi đọc JSON tờ (V:787–791 chỉ bắt `ValueError`); `ValueError` của `BD._ban_ghi` (BD:317–320). Tất cả phải ra câu qua `thong_bao.cau_loi`.
12. **`Lưu tên/màu`**: `BD.doi_bo` không kiểm trùng tên (BD:129–137) dù `tao_bo` có (BD:111–112); tên chỉ toàn khoảng trắng → giữ tên cũ không báo (BD:133) trong khi nút đã bật (V:1023).
13. **`Tạo bộ` có thể đổi bộ chính** (mã `sau_quy_hoach`, BD:115–116) nhưng trang không bỏ thửa đang chọn như `Đặt làm bộ chính` / `Bỏ bộ` (V:1006–1012 so với 1035, 1053).
14. **Bỏ bộ cuối cùng được phép** (BD:163 chỉ chặn khi còn bộ khác) → `chinh = None` (BD:176–177), trang về trạng thái "Chưa có bộ".
15. **`Xóa hẳn` xóa MỌI tờ không rõ nguồn của bộ, tính lại ngay lúc bấm** (V:1212–1213), không phải 20 tờ đang hiện (V:1207). Tờ chép JSON từ máy khác mà máy này không có `.dgn` (đúng cách `GOI_Y_LOI` gợi ý cho máy không đọc được, BD:817) đều là "không rõ nguồn" → một lần xác nhận là mất cả bộ tờ và máy này không đọc lại được.
16. **Dừng chế độ kho còn một nhánh**: pha `chay` mà chưa có `pid_script` → Xác nhận dừng không làm gì (V:884–889), phải bấm lại.
17. **Ý nghĩa `--ghi-de` với file tổng**: tải lên (không `--ghi-de`) thì tờ tách từ file tổng KHÔNG đè tờ đã có từ file riêng (XB:538–543), ba nút Đọc (có `--ghi-de`) thì đè; cùng lượt có cả file riêng và file tổng của một tờ → file riêng thắng (XB:535–537). File tên không có số: dữ liệu thô đặt `_tong_<tên>.raw.json` (XB:331); không phải file tổng → lỗi *không đoán được số tờ…* (XB:519–521) kèm gợi ý (BD:812).
18. **Khối kết quả lần đọc không gắn địa bàn**: địa bàn chỉ nằm trong biến môi trường của việc (V:805), `runner.status()` không trả (RN:57–58) → sau khi đổi địa bàn vẫn hiện "Bộ "…" — Đọc xong…" và log của địa bàn cũ, tên bộ tra theo địa bàn mới (V:1124–1127). `GET /doc` nên trả kèm địa bàn của việc.
19. **Bảng file**: cột *Thửa* để trống khi 0 (V:1157); bảng *Chi tiết N tờ* chỉ có khi đọc hơn 1 tờ (V:1135), cột *Tờ* là số chỉ khi mọi tờ là số (V:1137–1145); dòng đang chọn lưu theo CHỈ SỐ dòng (V:1164) — bản mới nên chọn theo tên file. Dòng *Đang đọc bộ "<tên>"* dùng bộ của việc, không phải bộ đang chọn (V:1097).
20. **Tham số và biến môi trường của `xuat_ban_do.py` mà trang không dùng** (XB:275–293): `--level`, `--out`, `--dia-ban` (trang truyền qua `GTDD_DIA_BAN`), `--tu-raw`, `--cach`, `--song-song`, `--phien-ms` (mặc định `config.BAN_DO_PHIEN_MS` = 1, `scripts/config.py:990`). Trang chỉ dùng `--bo`, `--dgn`, `--to`, `--ghi-de`, `--doc-lai`. Runner tự đặt `PYTHONUNBUFFERED`, `PYTHONIOENCODING`, `PYTHONUTF8` (RN:76) và đăng ký dừng việc khi tiến trình thoát (`atexit`, RN:38); `GTDD_PYTHON` chọn Python chạy script (`ui/core/paths.py:24`). Dòng `--- đã dừng theo yêu cầu ---` chỉ thêm vào log trong bộ nhớ, không ghi vào file log (RN:120–121).

### B.3 Tab Bản đồ và quy chủ

21. **Kho, thửa chưa có bản ghi mà chỉ sửa *Ghi chú***: ô không đổi lấy từ `khoi_tao` (V:1695) mà `khoi_tao['Chủ sử dụng xác minh']` là tên chủ Bước 1 điền sẵn (V:1670, 1676) → bản ghi mới mang luôn tên chủ Bước 1 ở cột *Chủ sử dụng xác minh* (thửa thành "đã cập nhật" / "đã quy chủ"). Giá trị kỳ vọng gửi kho: ô đã đổi = bản ghi lúc vẽ thẻ (`cn_ve`, rỗng nếu chưa có), ô khác = bản ghi mới nhất (V:1705).
22. **Kho: thửa KHÔNG có trong Bước 1 vẫn có ô nhập** và lưu được vào `CAP_NHAT_THUA` (V:1662–1664 không qua `_quy_chu_may`); máy thì không. Chế độ máy hiện đồng thời hai khung cho thửa đó: cảnh báo *Bước 1 chưa có chủ…* (V:1659) rồi info *Thửa không có trong file phân loại…* (V:1515).
23. **Máy: ô *Chủ sử dụng xác minh* chỉ điền sẵn cột Tên chủ** (V:1524). Thửa Bước 1 chỉ có *Thông tin chủ* thì chú thích vẫn ghi "Bước 1 đã có chủ **<Thông tin chủ>**" (V:1655–1661; BD:469) nhưng ô TRỐNG; chế độ kho điền sẵn cả hai trường hợp (V:1670).
24. **Thông báo nổi *Đã lưu thửa <mã> — đang ghi vào file phân loại*** hiện cả khi thửa thuộc TDP chưa có phiên Bước 1, tức không có gì được xếp ghi (V:1541–1544).
25. **Luồng ghi nền**: việc đang chờ mất khi tắt máy chủ (luồng daemon, QC:213). Nhật ký vẫn có, nhưng file phân loại chỉ được bù ở lần quy chủ kế tiếp cùng file (`ap_dung` áp mọi giá trị mới nhất, QC:161–186) hoặc khi Bước 1 chạy lại; trong khoảng đó Bước 2 / 3 đọc file phân loại không thấy tên vừa quy chủ. `QC._chay` chỉ bắt `PermissionError` / `RuntimeError` / `OSError` (QC:246–251): nhật ký hay file phân loại hỏng (`ValueError`, `BadZipFile`) làm luồng chết im, mục đã bị lấy khỏi hàng chờ (QC:239), thẻ không báo.
26. **Nhật ký quy chủ và bảng cập nhật là hợp đồng liên trang**: sheet `NHAT KY` + 9 cột (QC:31–32) được đọc bởi trang Tiến độ (`ui/core/tien_do.py:260–263`), Báo cáo ngày (`scripts/bao_cao_ngay.py:410–412`) và Bước 1 (`scripts/1_process_land_data.py:684–693`); cấu trúc bảng `CAP_NHAT_THUA` dùng cho việc chuyển dữ liệu lên kho (`scripts/kho/chuyen.py:183–184`). Endpoint mới không được đổi định dạng.
27. **Cột `Máy` của nhật ký** = `GTDD_MAY` → `COMPUTERNAME` → tên máy (QC:54–56), tức tên máy CHỦ; nhiều người dùng chung một máy chủ qua trình duyệt thì mọi dòng cùng một tên máy (hiện cũng vậy).
28. **Sau khi lưu ở chế độ kho**: bảng vừa được tạo hoặc có xung đột → xóa nhớ `_tep_cap_nhat` + `_nap_cap_nhat_kho` (V:1712–1714); biểu tượng thông báo nổi đổi thành lỗi khi có xung đột (V:1717–1718); `cn_xung_dot_<mã>` bị thay bằng danh sách rỗng ở lần lưu sau (V:1715) nên cảnh báo tự mất.
29. **Thẻ Cần quy chủ**: tờ có JSON hỏng → chọn thửa ra câu *Thửa … có trong Bước 1 nhưng không có trên bản vẽ tờ N…* (vì `_tj` trả `thua: []`, V:1604–1609) — sai nguyên nhân; hai câu cảnh báo chỉ hiện đúng một lượt (cờ `qc_chon_truoc`, V:1602–1603); sau khi quy chủ xong mà *Ẩn đã quy chủ* đang bật thì thửa rời danh sách, ô Thửa tự về *Chọn thửa…* (V:1595–1601) còn thẻ thửa vẫn mở. Sau mỗi lần lưu, `còn/tổng` và nhãn ` · đã quy chủ: <tên>` phải đổi theo — phản hồi `PUT …/quy-chu` cần đủ dữ liệu để vá cả thẻ này, không riêng feature trên bản đồ.
30. **Kho: lỗi đọc Bước 1 không dừng trang** (V:1329–1332) → `gd1` rỗng: mọi thửa xám "Không có trong danh sách phân loại", thẻ Cần quy chủ ghi `0/0` + *Không còn thửa nào cần quy chủ.* (V:1574–1582) — lỗi có sẵn L3.
31. **Thẻ thửa giữ thuộc tính CŨ** khi thửa không còn trong tờ (tờ vừa đọc lại) nhưng `p` còn `so_thua` (V:1456–1461). Key tab thẻ `the_tab_<tờ>_<thửa>`: mọi thửa không số của một tờ dùng chung key (V:1645–1646) → chuyển giữa hai thửa không số không về tab Thông tin.
32. **Câu chờ khi nạp** (chưa có trong danh sách câu nguyên văn): *Đang đọc tờ…* (V:762), *Đang đọc tờ trên kho…* (769), *Đang đọc kết quả Bước 1…* (1255), *Đang đọc kết quả Bước 1 trên kho…* (1260), *Đang kết nối kho Drive…* (1287), *Đang đọc bảng cập nhật trên kho…* (1301).
33. **Lựa chọn lưu trong trình duyệt**: `swipe` / `chiKhac` bị ép tắt khi tờ không có bộ phụ (V:184) rồi bị LƯU luôn ở lần `ghi()` kế tiếp (dừng kéo bản đồ, V:682) → quay lại tờ có bộ phụ thì gạt so sánh / lọc khác nhau đã tắt; `bang` chỉ nhận đúng `true` (V:183); khung nhìn và `timDaXong` chỉ khóa theo SỐ TỜ (V:682, 698–700) — lỗi có sẵn L1.
34. **Luật phím**: trong iframe mọi `input` (kể cả ô đánh dấu của bảng cài đặt) bị coi là đang gõ (V:568–571), khác luật `dangGo` của trang cha (V:575–581) — trang mới chỉ còn một tài liệu, dùng luật `dangGo`. Esc được xử lý trước khi xét Ctrl / Alt / Meta và không chặn mặc định (V:546–547); phím P đổi `cot` cả khi không toàn màn hình (V:605).
35. **Chi tiết nút và ô tìm**: *Về thửa vừa bấm* — thửa vừa bấm đang bị ẩn thì rơi về thửa bộ chính đang hiện gần điểm bấm cuối (V:607–620), điểm bấm ghi ở mọi cú bấm trên bản đồ (V:681); ô tìm so chuỗi chính xác với số thửa (V:318) nên "074" không khớp thửa 74, và chỉ lấy hai số đầu (V:304–305).

### B.4 Lõi, ghi nguyên tử, test, tài liệu

36. **Hàm / hằng công khai của BD chưa có trong mục 2.2**: `bo_chinh` (BD:68), `nap_to` (182), `nap_gd1_theo_tdp` (222), `tren_kho` (382), `cot_cap_nhat_sheets` (393); hằng `MA_HE_THONG` (76), `GD1_SHEETS` (49), `CAP_NHAT_SUA` (57), `DROPDOWNS` (59), `QUY_CHU_SHEETS` (480), `PHA_DOC` (803), `CAU_LUU_KHO` (809), `GOI_Y_LOI` (812), `LECH_DIEN_TICH_M2` / `LECH_DIEN_TICH_TY_LE` (45–46), `DICH_TAM_M` (564), `PHIEN_BAN_CAP_NHAT` (379).
37. **Ghi nguyên tử đã có, phải giữ nguyên ở lõi**: tờ và dữ liệu thô ghi qua `<tên>.<pid>.tmp` rồi `os.replace` (XB:44–49); nhật ký và file phân loại qua file tạm + `os.replace` (QC:135–143). **Riêng `bo_ban_do.json` chế độ máy** ghi thẳng `write_text`, đọc-sửa-ghi không khóa (`scripts/config.py:832–835`; BD:91–100) — lỗi có sẵn L9; chế độ kho thì đã có kiểm phiên bản + thử lại (KU:616–641).
38. **Test canh hành vi của phạm vi mà mục 11 chưa nêu**: `tests/test_log_buoc4_gon.py:48–62` (`logview.noi_dung_tai` / `ten_tai`: BOM, lấy bản nhiều dòng hơn giữa file và bộ nhớ, file mất → một dòng báo, tên mặc định `doc_ban_do.txt`); `tests/test_ui_core.py:90, 106` (runner: một việc một lúc, dừng giết cả cây); `tests/test_rs_he_thong.py:916, 940` (T9-904: dòng `XONG: a/b` — hợp đồng log), `1054–1118` (T4-202: `dang_doc_ngam` không tin PID cũ, trang không bị khóa mãi), `1190` (T4-204: file PID mỗi phiên); `tests/test_chay_tren_kho.py:432–587` (đọc bản đồ qua bộ chạy kho, đọc ngầm chế độ kho); `tests/conftest.py:94, 118–131` (giả máy đọc được `.dgn`; dừng ghi nền sau mỗi ca — bộ test API mới cần fixture tương đương).
39. **Tài liệu / chú thích lệch code, bổ sung Phụ lục A** (6 chỗ): `docs/giao-dien.md:310` ghi lưu vào `dau_vao/ban_do/`, thiếu `<bộ>/` (V:855–858); `docs/giao-dien.md:327` ghi "nhãn ô tải lên đổi thành *máy này chỉ lưu file…*" trong khi nhãn giữ nguyên, chỉ dòng trợ giúp đổi (V:1076–1078); docstring `scripts/xuat_ban_do.py:4` ghi "mặc định 3" phiên MicroStation, cấu hình là 1 (`scripts/config.py:990`); chú thích V:1431 nói "ô Tờ trên bản đồ" — không có, đó là ô tìm (V:299–314); chú thích V:1150 còn chữ "Xóa" (nút bỏ file đã bỏ, V:1191); câu thông báo nổi ở V:1544 (điểm 24).
40. **`thong_bao.cau_loi` ghi chi tiết kỹ thuật ra `stderr`** (`ui/core/thong_bao.py:27–29`) và câu chung nhắc "cửa sổ đen của chay_giao_dien.bat" (dòng 14) — máy chủ mới phải giữ kênh log này, nếu không câu chung trỏ vào chỗ không có gì.

### B.5 Lỗi có sẵn trong code hiện tại (giữ hay sửa do người quyết)

| # | Lỗi | Bằng chứng | Độ chắc |
|---|---|---|---|
| L1 | Khung nhìn và `timDaXong` chỉ khóa theo số tờ: sang địa bàn khác (hoặc đổi bộ chính) mở tờ cùng số thì bản đồ đứng ở tọa độ cũ; chọn cùng mã thửa ở Cần quy chủ không tô đỏ / phóng tới | V:682, 698–701 | khá chắc |
| L2 | Thửa bộ phụ KHÔNG SỐ đã ghép theo vị trí: bấm vào ra thẻ "chỉ có ở <bộ phụ> … Không ghép được" (so `None` với `''`) | V:1448, 1452–1453; BD:614, 652 | khá chắc |
| L3 | Kho: Bước 1 đọc lỗi mà thẻ Cần quy chủ báo "Không còn thửa nào cần quy chủ" | V:1329–1332, 1574–1582 | khá chắc |
| L4 | Cột "Đang đọc…" sai khi đọc ngầm (dùng bộ / file của việc runner gần nhất) | V:1095, 1152–1155 | khá chắc |
| L5 | Kết quả và log lần đọc hiện ở địa bàn khác | V:805, 1124–1127; RN:57–58 | khá chắc |
| L6 | Ô Số tờ không kiểm số nguyên | V:863–864, 1178–1185; XB:276 | chắc |
| L7 | Dừng sau F5 / từ tab khác: mất `dot_doc` → tắt MicroStation theo thư mục BỘ CHÍNH, bộ đang đọc khác bộ chính thì MicroStation không bị tắt, dữ liệu thô dở không dọn; đọc có `--to` thì dọn nhầm số tờ đoán từ tên file | V:806, 898–905; XB:328–331 | chắc |
| L8 | `doi_bo` không kiểm trùng tên / tên rỗng im lặng; `KeyError`, `OSError` chưa bắt ở Lưu tên-màu, Đặt bộ chính, Bỏ bộ, Xóa hẳn | BD:129–145, 161–174; V:1024–1056, 1212–1213 | chắc |
| L9 | `bo_ban_do.json` chế độ máy ghi không nguyên tử, không khóa: hai lời gọi cùng lúc mất thay đổi; ghi dở → file hỏng, lần đọc sau suy bộ từ thư mục (mất tên, màu, bộ chính) | `scripts/config.py:806–812, 832–835`; BD:91–100 | khá chắc |
| L10 | Luồng ghi nền chết im với lỗi ngoài ba loại đã bắt; câu lỗi ghép chuỗi lỗi thô, không qua `cau_loi` | QC:239–251; V:1547–1548 | khá chắc |
| L11 | Dòng log *Không có file .dgn nào (đặt vào <đường dẫn tuyệt đối> hoặc truyền --dgn)* được đưa nguyên lên danh sách lỗi — lộ đường dẫn và tham số dòng lệnh | XB:304; BD:935–936 | khá chắc |
| L12 | Thông báo "đang ghi vào file phân loại" khi không có gì được xếp ghi | V:1541–1544 | chắc |
| L13 | Tạo bộ làm đổi bộ chính nhưng thẻ thửa của bộ chính cũ còn mở | BD:115–116; V:1006–1012 | nghi ngờ |
| L14 | Thửa không số dùng chung key tab thẻ | V:1645–1646 | chắc |
| L15 | Cửa sổ đua giữa luồng ghi nền và Bước 1 (tiến trình con): phép so `mtime + cỡ` đứng TRƯỚC lần lưu file kéo dài nhiều giây (`wb.save` rồi mới `os.replace`), Bước 1 ghi xong đúng lúc đó thì bị bản cũ đè; `ap_dung` trong Bước 1 ném `RuntimeError` không được bắt | QC:193–196, 135–140; `scripts/1_process_land_data.py:684–689` | khá chắc (chưa tái hiện) |

### B.6 Câu hỏi cần quyết bổ sung (nối mục 14.4)

11. Ô Số tờ gõ không phải số nguyên: kiểm ở API trước khi lưu file / chạy đọc, hay giữ như nay (script báo lỗi, file đã lưu)?
12. Tải lên 1 file kèm Số tờ khi file cùng tên đã từng đọc ra nhiều tờ: giữ `--to` như nay hay chặn như nút Đọc lại?
13. Kho: sửa riêng Ghi chú của thửa chưa có bản ghi có ghi luôn tên chủ Bước 1 điền sẵn (như nay) không?
14. `Xóa hẳn` tờ không rõ nguồn: xóa theo danh sách máy chủ tính lại lúc bấm (như nay) hay chỉ phần giao với danh sách người dùng đã thấy?
15. Khung nhìn đã nhớ: thêm địa bàn + bộ chính vào khóa (sửa L1) hay giữ theo số tờ?
16. Khối kết quả lần đọc: gắn địa bàn vào việc và chỉ hiện ở đúng địa bàn (sửa L5) hay giữ như nay?
17. Tắt máy chủ khi hàng chờ ghi nền còn việc: chờ ghi xong (có hạn) hay bỏ như nay?
18. `Lưu tên/màu`: kiểm trùng tên / tên rỗng như `Tạo bộ` hay giữ như nay?
19. Bố cục phẳng: giữ nguyên điều kiện (một file `.dgn` lạc ở gốc là chặn cả trang) và đích `truoc_quy_hoach`?

## C. Thay đổi trên nhánh chính (`87b3579`) so với `958c9c2`

- `git diff --stat 958c9c2 87b3579 -- ui/views/5_ban_do.py ui/core/ban_do.py scripts/xuat_ban_do.py scripts/ban_do` → **trống**. `87b3579` là hậu duệ trực tiếp của `958c9c2` (5 commit: PR #129 "Bước 3 Kính gửi theo địa bàn", PR #130).
- Kiểm rộng thêm, cũng **không đổi**: `ui/core/logview.py`, `ui/core/runner.py`, `ui/core/kho_ui.py`, `ui/core/paths.py`, `ui/core/thong_bao.py`, `ui/core/tien_trinh.py`, `ui/app.py`, `scripts/quy_chu.py`, `scripts/xuat_ban_do_ngam.py`, `scripts/kho/to_ban_do.py`, `scripts/chuyen_cau_truc_du_lieu.py`, `tests/test_ban_do.py`, `tests/test_quy_chu.py`, `tests/test_rs_ban_do.py`, `tests/test_ui_pages.py`. `scripts/config.py` chỉ đổi chú thích của `DIA_DANH_KY` (dòng 998–999), nằm sau mọi hằng `BAN_DO_*` nên số dòng đã dẫn không lệch.
- Tài liệu: `docs/giao-dien.md` đổi 3 dòng ở mục 3c, mục 6 (dòng 268–404) nguyên vẹn; `docs/loi-thuong-gap.md` thêm 1 dòng sau dòng 53 → các dòng mục 12 dẫn từ 54 trở đi **lệch +1** (161–164 → 162–165, 205–224 → 206–225, 246–251 → 247–252, 259 → 260, 278 → 279); `README.md:120` đổi số test (1236 → 1240); `docs/bao-tri.md` đổi dòng 83 và thêm 1 dòng sau 201 (khoảng 45–173 mục 12 dẫn không lệch); `docs/cac-buoc.md` (123, 128–129), `docs/kien-truc.md` (133, 163, 213), `docs/HUONG_DAN_SU_DUNG.md` (193) đổi tại chỗ, không lệch dòng.
- **Việc phải cập nhật**: chỉ sửa số dòng `docs/loi-thuong-gap.md` ở mục 12 và số test README; không nội dung hành vi nào của bản đặc tả phải viết lại vì trôi mã. Lưu ý thư mục làm việc lúc soát đã ở `87b3579`.

## D. Danh sách kiểm hành vi phải giữ

Nhãn đầu dòng: **[BĐ]** tab Bản đồ (xem + thẻ thửa + quy chủ) · **[QL]** tab Quản lý bản đồ · **[chung]** cả trang. Xếp theo mức nghiêm trọng.

**Nhóm 1 — mất dữ liệu / ghi nhầm**

1. [chung] Mọi lời gọi ghi của trang (quy chủ; tạo / sửa / đặt chính / bỏ bộ; tải `.dgn`; ba lệnh đọc; dừng; xóa tờ không rõ nguồn; chuyển bố cục phẳng) mang địa bàn + TDP trình duyệt đang hiển thị; lệch với địa bàn / TDP hiện hành thì máy chủ KHÔNG làm gì và báo câu "… thao tác vừa bấm KHÔNG được thực hiện…" (`ui/app.py:582–628`).
2. [chung] Mã bộ, số tờ, tên file `.dgn`, danh sách tờ trong mọi lời gọi được đối chiếu với danh sách thật của địa bàn trước khi ghép vào đường dẫn; giá trị lạ (`..`, đường dẫn, bộ / tờ không có) bị từ chối — không đọc, ghi, xóa gì ngoài thư mục bộ (B.1 điểm 3).
3. [QL] Tab cũ bấm Bỏ bộ sau khi tab khác đổi địa bàn: bộ cùng mã của địa bàn mới còn nguyên (`tests/test_rs_giao_dien.py:850`).
4. [QL] Tab cũ chọn file `.dgn` sau khi tab khác đổi địa bàn: file không được ghi, không chạy đọc, báo *Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc. Kiểm lại địa bàn và bộ rồi chọn lại file.* (V:826–832; test dòng 898).
5. [BĐ] Tab cũ đổi ô quy chủ sau khi tab khác đổi địa bàn / TDP: không có dòng nhật ký, không ghi bảng kho nào trên địa bàn / TDP mới (V:1519, 1671).
6. [BĐ] Mở thẻ thửa, đổi thửa, đổi tab thẻ, đổi TDP, tải lại trang: KHÔNG ghi gì (`tests/test_ui_pages.py:815`, `tests/test_nfc.py:360`).
7. [BĐ] Chỉ ô đã đổi so với giá trị lúc mở thẻ (so bằng `T.chuan_so` ở máy chủ) mới được ghi; ô không đổi không bị ghi trả về giá trị cũ khi tab / máy khác vừa sửa nó (V:1530, 1693–1695; `tests/test_rs_ban_do.py:1242`).
8. [BĐ] Máy: mỗi ô đổi thêm đúng một dòng nhật ký `ban_do/nhat_ky_quy_chu.xlsx` (9 cột, `Cũ` = giá trị lúc mở thẻ) TRƯỚC khi xếp ghi nền; ghi nhật ký lỗi thì không xếp ghi, báo đúng câu, giá trị còn trong ô (V:1531–1542; QC:89–115).
9. [BĐ] Máy: ghi nền chỉ sửa cột Tên chủ / Ghi chú của đúng thửa, ở mọi sheet có `Mã tờ-thửa` của file phân loại thuộc phiên Bước 1 mới nhất của TDP của thửa; dòng giữ nguyên sheet; sao lưu bản đầu ngày vào `phan_loai/sao_luu/` (V:1517–1518, 1542; QC:155–200; `tests/test_quy_chu.py:60`).
10. [BĐ] Máy: thửa thuộc TDP chưa có phiên Bước 1 → chỉ ghi nhật ký, không xếp ghi nền (V:1518, 1541–1542).
11. [BĐ] Máy: file phân loại vừa bị ghi lại giữa lúc áp → KHÔNG đè, giữ hàng chờ, thử lại sau 15 giây; file đang mở trong Excel → giữ hàng chờ, thẻ báo *… đang mở trong Excel — đóng Excel, app tự ghi lại sau ít giây* (QC:193–195, 246–256; `tests/test_quy_chu.py:99`).
12. [BĐ] Hai tab tự lưu hai thửa khác nhau cùng lúc: cả hai còn, không lỗi file tạm (QC:38, 94, 135–143; `tests/test_rs_ban_do.py:1225`).
13. [BĐ] Kho: lưu gửi kèm giá trị kỳ vọng (ô đã đổi = bản ghi lúc mở thẻ, ô khác = bản ghi mới nhất); ô người khác vừa sửa KHÔNG bị đè, thẻ báo *Không lưu "<cột>": <lý do> — trên kho giờ là "<giá trị>". Ô đã nạp lại giá trị mới, sửa lại nếu cần.* và ô nạp lại giá trị trên kho (V:1685–1687, 1705–1707; `tests/test_rs_ban_do.py:1332`).
14. [BĐ] Kho: ba cột không còn ô (Xác minh chủ, Tình trạng cấp GCN, Số điện thoại) được ghi lại đúng giá trị đang có; giá trị danh mục lạ thành rỗng; xóa tên chủ của thửa "Đã xác minh" thì bỏ luôn "Đã xác minh" (V:1676–1679, 1695–1697; test dòng 1310, 1321).
15. [BĐ] Kho: thửa chưa có bản ghi mà chỉ sửa Ghi chú → bản ghi mới mang cả tên chủ Bước 1 điền sẵn (V:1670, 1676, 1695) — giữ đúng, hoặc đổi có chủ đích theo câu hỏi 13.
16. [BĐ] Chuỗi bắt đầu bằng `=` được ghi thành chữ, không thành công thức, ở nhật ký và file phân loại (QC:111–113, 183–184).
17. [BĐ] Tắt / khởi động lại máy chủ lúc hàng chờ ghi nền còn việc: nhật ký không mất dòng nào; lần quy chủ kế tiếp cùng file hoặc Bước 1 chạy lại áp đủ mọi giá trị mới nhất (QC:161–186, 209–215).
18. [chung] Định dạng nhật ký (sheet `NHAT KY`, 9 cột) và bảng `CAP_NHAT_THUA` không đổi: Bước 1 chạy lại vẫn áp lại quy chủ, Báo cáo ngày và Tiến độ vẫn đếm đúng "đã quy chủ" (`tests/test_quy_chu.py:117`, `tests/test_bao_cao_ngay.py:144–147`, `tests/test_tien_do.py:113`).
19. [QL] Bỏ bộ: thư mục `.dgn` của bộ được DỜI nguyên sang `dau_vao/ban_do/_cu_<YYYYmmdd_HHMMSS>/<bộ>/`, không file `.dgn` nào bị xóa; chỉ thư mục tờ đã đọc `ban_do/<bộ>/` bị xóa (BD:168–174; `tests/test_rs_ban_do.py:532`).
20. [QL] Bỏ bộ bị từ chối với đúng câu khi: là bộ chính mà còn bộ khác; mã bộ là `raw` / `sao_luu`; chế độ kho (BD:158–167; test dòng 775, 789).
21. [QL] Tạo bộ không bao giờ sinh mã `raw` / `sao_luu` hay mã trùng bộ đã có (thêm `_2`, `_3`); tên trùng (không phân biệt hoa thường / cách gõ dấu) → *Đã có bộ tên "X"*; tên không có chữ / số → *Tên bộ phải có ít nhất một chữ hoặc số* (BD:79–88, 107–112; test dòng 761).
22. [QL] Xóa hẳn: chỉ chế độ máy, chỉ xóa `ban_do/<bộ>/<tờ>.json` + `raw/<tờ>.raw.json` của tờ không rõ nguồn thuộc bộ đang chọn, chỉ sau hộp xác nhận có câu *Không hoàn tác được.*; không đụng file `.dgn` (V:1208–1215; BD:738–746; `tests/test_tai_lieu_khop_ma.py:665`).
23. [QL] Tải lên: chỉ nhận `.dgn` (kiểm ở máy chủ cả chế độ máy), chỉ dùng tên trần — tên có `..\`, `/`, ổ đĩa không ghi ra ngoài `dau_vao/ban_do/<bộ đang chọn>/`; cùng tên thì thay file cũ (V:855–858; KU:462–464, 875–882; `tests/test_giao_dien_kho.py:578`).
24. [QL] Kho: file `.dgn` tên chỉ khác hoa / thường với file đã có bị từ chối, file cũ không đổi; kho đã dùng ≥ 95 % → không tải file nào, không đọc, báo *Không tải lên kho được: …* (KU:743–757, 782–787, 870–871; `tests/test_rs_kho.py:584, 2005–2007`).
25. [QL] Runner đang chạy việc khác: file `.dgn` vừa chọn KHÔNG được lưu, báo *Đang chạy "<nhãn>", chờ xong hoặc bấm ⏹ Dừng rồi chọn file lại.* (V:833–836).
26. [QL] `--to` chỉ được thêm khi đúng một file; đọc lại file đã ra nhiều tờ không thêm `--to`; chọn nhiều dòng / Đọc N file cần đọc / Đọc lại tất cả không bao giờ có `--to` (V:864, 1178–1185; `tests/test_rs_ban_do.py:145, 159, 1425`).
27. [QL] Lần đọc đã dùng số tờ thì ô Số tờ tự xóa; lần đọc sau theo số trong tên file (V:868–869, 1080–1081, 1189; test dòng 1389, 1409).
28. [QL] Tải lên KHÔNG kèm `--ghi-de --doc-lai` (tờ tách từ file tổng không đè tờ có từ file riêng); ba nút Đọc luôn kèm `--ghi-de --doc-lai` (V:864, 1170, 1184, 1193; XB:538–543).
29. [QL] Tờ ghi vào bộ theo `--bo` = bộ đang chọn ở ô chọn bộ lúc bấm, không theo thư mục gốc của file; lệnh chạy mang `GTDD_DIA_BAN` = địa bàn lúc bấm (V:805, 837; XB:8–9; `tests/test_ui_pages.py:764`).
30. [QL] Dừng (máy): giết cả cây tiến trình; tắt MicroStation chỉ theo PID ghi trong thư mục của BỘ ĐANG ĐỌC và chỉ khi PID còn là `ustation.exe`; tờ đã có JSON giữ nguyên; dữ liệu thô của tờ dự kiến chưa có JSON bị xóa — kể cả khi bấm Dừng từ tab khác hoặc sau khi tải lại trang (bộ + tờ dự kiến phải lưu ở máy chủ cùng việc) (V:892–905; `scripts/ban_do/doc_dgn.py:93–112`; `tests/test_rs_microstation.py:303, 314`).
31. [QL] Dừng (kho): chỉ xét vùng tạm tạo từ lúc việc bắt đầu; pha `chay` → tắt riêng script + MicroStation của vùng tạm, bộ chạy vẫn đẩy tờ đã xong; chưa tới pha đọc → dừng cả bộ chạy; đang đẩy / kiểm → để làm nốt; không `taskkill` PID của vùng tạm cũ (V:873–889; `tests/test_rs_microstation.py:382, 390`; `tests/test_giao_dien_kho.py:618`).
32. [chung] Việc `Đọc bản đồ` không bao giờ bị dừng bằng `runner.stop()` trần từ nơi khác (thanh bên, trang khác, endpoint dừng chung) — luôn qua hành động dừng riêng ở dòng 30–31.
33. [QL] Chuyển bố cục phẳng: file được đổi chỗ (không chép) vào bộ `truoc_quy_hoach`, `bo_ban_do.json` có bộ đó, không file nào mất (CCT:153–181; `tests/test_ui_pages.py:660`).
34. [QL] Kho: hai người cùng sửa cấu hình bộ không đè mất thay đổi của nhau (đọc bản mới nhất, ghi kèm kiểm phiên bản, thử lại 3 lần) (KU:616–641; `tests/test_giao_dien_kho.py:558`, `tests/test_hieu_nang_kho_ui.py:283`).
35. [QL] Chế độ máy: hai lời gọi sửa cấu hình bộ đồng thời không làm mất bộ, không làm hỏng `bo_ban_do.json` (hiện chưa có khóa — bản mới phải tuần tự hóa và ghi qua file tạm; L9).

**Nhóm 2 — chặn thao tác**

36. [QL] Đang đọc (runner chạy `Đọc bản đồ` HOẶC có đọc ngầm): máy chủ từ chối tạo bộ, lưu tên / màu, đặt bộ chính, bỏ bộ, tải `.dgn`, ba lệnh đọc, xóa tờ không rõ nguồn; giao diện khóa đúng các nút đó và ô Số tờ (V:748–752, 999, 1017, 1079, 1082, 1168, 1182, 1192, 1209).
37. [QL] Đọc ngầm đang chạy: không có tiến độ / log / nút Dừng, hiện đúng câu cảnh báo, không lộ PID hay lệnh (V:1121–1123; `tests/test_rs_microstation.py:333`); PID cũ bị Windows cấp lại cho tiến trình python khác KHÔNG khóa trang (XBN:81–96; test dòng 359).
38. [QL] Runner bận việc khác: ba nút Đọc không khóa nhưng bấm thì báo *Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong.* và không chạy gì; thêm / sửa / bỏ bộ vẫn làm được (RN:69–70; V:1170–1172).
39. [QL] Lệnh đọc không khởi chạy được (runner bận, lỗi khác): ô Số tờ GIỮ nguyên số — chỉ xóa khi lệnh đã chạy (V:866–869, 1186–1189).
40. [QL] Máy không đọc được `.dgn`: ba nút Đọc khóa, khung info nêu lý do, tải lên chỉ lưu và báo *Đã lưu N file .dgn vào bộ "<tên>" — chưa đọc: <lý do>.* (V:728, 1072–1073, 860–862, 1168–1192).
41. [QL] *Đọc N file cần đọc* khóa khi N = 0; *Đọc lại … đã chọn* khóa khi chưa chọn dòng; *Lưu tên/màu* khóa khi tên và màu chưa đổi; *Đặt làm bộ chính* chỉ hiện khi chọn bộ khác bộ chính (V:1023, 1032, 1168, 1182; `tests/test_rs_ban_do.py:206`).
42. [QL] Dừng đọc phải qua ⏹ Dừng → Xác nhận dừng; không có nút dừng ngay (V:1100–1105; test dòng 1444).
43. [QL] Chế độ kho: không có nút Bỏ bộ (chú thích *Xóa bộ trên kho: nhờ quản trị (Drive).*), không có nút Xóa tờ không rõ nguồn, không xét bố cục phẳng (V:731, 1040–1041, 1208).
44. [QL] Bố cục phẳng (chế độ máy): cả trang chỉ có cảnh báo + nút *Chuyển vào bộ "…"*; không tab, không bản đồ (V:731–741).
45. [QL] Chưa có bộ: chỉ khối quản lý với đúng MỘT câu *Chưa có bộ bản đồ nào…*; có bộ chưa có tờ: khối quản lý + câu *Chưa có tờ nào…* theo chế độ; cả hai không chia tab (V:998, 1232–1240; test dòng 271).
46. [BĐ] Lỗi đọc bảng cập nhật (kho) / nhật ký quy chủ (máy): tab Bản đồ dừng ở khung đỏ đúng câu, tab Quản lý bản đồ vẫn dùng được (V:1376–1378, 1390–1392; `tests/test_rs_ban_do.py:1078`).
47. [BĐ] JSON tờ hỏng / lỗi kho khi nạp tờ: khung đỏ *Tờ N (<bộ>): …* đúng câu theo chế độ, tờ khác vẫn chọn được, không traceback (V:775–791, 1397–1404; test dòng 1069).
48. [BĐ] Tab Quy chủ không có ô nhập khi: thửa không số; trạng thái TDP khác; (máy) thửa không có trong file phân loại — mỗi trường hợp đúng câu; ở kho thửa ngoài Bước 1 vẫn có ô (V:1649–1652, 1514–1516, 1662–1664).
49. [BĐ] Thửa chỉ có ở bộ phụ: thẻ không có tab, không có ô nhập (V:1619–1630).
50. [BĐ] Chọn thửa ở Cần quy chủ: tờ chưa có ở bộ chính → cảnh báo, không đổi tờ; thửa không có trên bản vẽ → cảnh báo; hợp lệ → đổi tờ nếu cần, mở thẻ, tô đỏ + phóng tới (kể cả khi trước đó đã bấm một thửa khác trên bản đồ) (V:1598–1615; `tests/test_ui_pages.py:825–826`).
51. [BĐ] Đổi địa bàn: bỏ tờ / thửa đang mở, thửa tô đỏ, lựa chọn Cần quy chủ, cảnh báo xung đột của địa bàn cũ; không tự mở thửa cùng mã ở địa bàn mới (V:1222–1227; `tests/test_rs_ban_do.py:249`).
52. [BĐ] Kho: lỗi kiểm giá trị → từng câu + * — chưa lưu.*, không ghi; lỗi kho / lỗi ghi → đúng câu, giá trị còn trong ô (V:1698–1701, 1720–1724; test dòng 728).
53. [BĐ] Kho: mỗi lần lưu một ô dùng đúng 2 lượt đọc + 2 lượt ghi Sheets, không đọc lại cả bảng; hết lượt thử vì 429 thì báo vượt hạn mức (`tests/test_rs_ban_do.py:890, 949, 972`; `tests/test_hieu_nang_kho_ui.py:444`).
54. [BĐ] Đổi TDP ở thanh bên không đọc lại file Bước 1 nào (chỉ gộp lại); file phân loại vừa do luồng quy chủ ghi không làm đọc lại (V:1255–1275, 1335; `tests/test_hieu_nang_kho_ui.py:455`; `tests/test_quy_chu.py:85`).
55. [chung] Mọi câu lỗi trả về qua `thong_bao.cau_loi`: không đường dẫn `.py`, tên lớp lỗi Python, traceback, PID, lệnh dòng lệnh; các lỗi hiện chưa bắt (B.2 điểm 11) trả câu tiếng Việt, không 500 trần.

**Nhóm 3 — hiển thị**

56. [BĐ] Mỗi lần chỉ vẽ một tờ; ô Tờ = hợp tờ mọi bộ, tăng theo số; nhãn `81 (cả 2 bộ)` / `82 (chỉ <bộ>)` / `81` + ` · N thửa <TDP>`; chỉ thấy tờ của địa bàn đang chọn (V:1231, 1341–1350; `tests/test_ui_pages.py:561, 690`).
57. [BĐ] Tờ không có ở bộ chính vẫn mở được (chỉ lớp bộ phụ); tờ không có ở bộ phụ thì bảng lớp ghi *Chưa có bộ bản đồ thứ hai của tờ này để so sánh. Thêm bộ ở tab "Quản lý bản đồ".* (V:1396, 1417–1418, 443).
58. [BĐ] Ô *So với bộ* có từ hai bộ, mục đầu *Không so sánh*, mặc định bộ phụ đầu, lựa chọn giữ khi rời trang rồi quay lại; một bộ thì chú thích *Bộ chính: **<tên>** · chưa có bộ thứ hai* (V:1356–1369; `tests/test_ui_pages.py:731`).
59. [BĐ] Trạng thái thửa xét đúng thứ tự: TDP khác → Đã xác minh → Không có trong danh sách phân loại → Cần rà soát → Chưa có chủ / Có chủ / Đất UBND / Khác; tám màu đúng mã (BD:35–44, 434–451; `tests/test_ban_do.py:401`; `tests/test_tai_lieu_khop_ma.py:555`).
60. [BĐ] Quy chủ xong: thửa có viền nét đứt "đã cập nhật", tên chủ mới ở nhãn / tooltip, KHÔNG đổi màu trạng thái; thẻ giữ nguyên thửa và tab đang xem; ô nạp lại giá trị vừa lưu (V:204, 1543–1545, 1716–1719).
61. [BĐ] Ba cách tô (Tô trong thửa / Viền thửa / Tắt), kiểu riêng của TDP khác, kiểu bộ phụ (viền màu bộ nét đứt dài, không tô; tô .18 khi gạt), rê chuột, thửa tìm thấy tô đỏ — đúng số đo ở V:203–213, 241, 268.
62. [BĐ] Nhãn thửa: số thửa khi bật *Hiện số thửa*; tên chủ khi bật *Hiện tên chủ* và không phải TDP khác; nhãn bộ phụ màu bộ, lệch lên 12 px; màu chữ theo nền vệ tinh / không (V:253–283).
63. [BĐ] Tooltip đúng nội dung và thứ tự (V:221–227); "chủ" = chủ xác minh → chủ Bước 1 → chủ ghi trên bản vẽ (BD:654).
64. [BĐ] Mọi chữ dữ liệu (chủ, TDP, tên / màu bộ, số thửa…) trong tooltip, nhãn, bảng lớp, gạt so sánh, thẻ thửa đều được escape — `<b>`, `<img onerror>` hiện thành chữ (V:216–220, 1464–1466; `tests/test_rs_ban_do.py:300, 453, 464`).
65. [BĐ] Chú giải: tám chip theo thứ tự `TRANG_THAI`, đếm trên MỌI thửa bộ chính của tờ, bấm để ẩn / hiện; lọc *Chỉ thửa chưa cập nhật*; *Chỉ thửa khác nhau (N)* với N = thửa bộ chính khác hoặc không có đối ứng + thửa bộ phụ không ghép được (V:247–252, 259–295).
66. [BĐ] Ghép hai bộ tính ở máy chủ: cùng số thửa trước, còn lại theo vị trí; "khác" = loại đất, chủ (không phân biệt hoa thường / khoảng trắng), diện tích tính lệch > 1 m² và > 1 %, hoặc tâm dịch > 0,5 m khi diện tích không lệch (BD:567–617; `tests/test_ban_do.py:705`).
67. [BĐ] Gạt so sánh: trái bộ phụ, phải bộ chính, thanh kéo 2–98 %, nhãn ẩn theo bên, vị trí được lưu (V:332–377).
68. [BĐ] Năm nền đúng tên, thứ tự, URL, zoom gốc; mặc định Vệ tinh (Google); `maxZoom` 22; không ghi nguồn; thước chỉ mét; hộp chọn nền có ảnh mẫu tile mức 15 (V:41–48, 193, 461–492, 680, 1420).
69. [BĐ] Ô tìm: `145_74` / `145-74` / `tờ 145 thửa 74` / một số; năm câu báo đúng nguyên văn; tờ khác thì tự mở tờ rồi tìm tiếp; chỉ tìm trong thửa đang hiện; xóa hết chữ thì bỏ tô đỏ (V:302–328, 693–701; `tests/test_rs_ban_do.py:292`).
70. [BĐ] Phím tắt đúng bảng `PHIM`; không nhận khi đang gõ trong ô nhập / vùng soạn thảo / ô chọn đang mở hoặc giữ Ctrl / Alt / Meta; Space ở nút, ô đánh dấu, radio, tiêu đề khối gập, tab thuộc về phần tử đó; Esc theo thứ tự đóng hộp → rời ô → thoát toàn màn hình → bỏ tô đỏ (V:495–502, 538–581; `tests/test_rs_ban_do.py:477`; `tests/test_tai_lieu_khop_ma.py:533`).
71. [BĐ] Bảng hướng dẫn `?` liệt kê đúng `NUT` + `PHIM` hai cột và câu chú thích cuối (V:503–529).
72. [BĐ] Toàn màn hình: bản đồ phủ cửa sổ, cột phải 30vw vẫn thao tác được, P / × ẩn hiện, bấm thửa tự hiện cột, Esc thoát, đổi tờ vẫn giữ toàn màn hình (V:246, 604–605, 657–677; `tests/test_ui_pages.py:186`).
73. [BĐ] Lựa chọn bản đồ (`gtdd_ban_do`: nền, màu, nhãn, lọc, lớp, gạt, toàn màn hình) được nhớ giữa các lần mở với đúng mặc định; vẽ lại cùng tờ giữ khung nhìn, đổi tờ về trọn tờ (V:168–185, 682, 696–701).
74. [BĐ] Khung nhìn đã nhớ không được áp cho tờ cùng số của địa bàn khác / bộ chính khác (sửa L1; nếu người quyết chọn giữ nguyên thì bỏ dòng này).
75. [BĐ] Bấm thửa bộ phụ đã ghép → thẻ của thửa bộ chính tương ứng; chưa ghép → thẻ "chỉ có ở <bộ phụ>" (V:1446–1454).
76. [BĐ] Thẻ thửa: tiêu đề `Tờ N · thửa M` hoặc `(không số)` + nhãn màu trạng thái + nút 📍 mở `https://www.google.com/maps?q=<lat>,<lon>&t=k`; hai tab Thông tin (mở sẵn mỗi khi sang thửa khác) → Quy chủ; không có nút Lưu (V:1636–1646; `tests/test_ui_pages.py:810–813`).
77. [BĐ] Tab Thông tin: mục BƯỚC 1 đủ 7 dòng, ô trống hiện `—`, thửa ngoài Bước 1 hiện *Không có trong danh sách phân loại*; mục BẢN ĐỒ một cột / ba cột, ô khác nhau nền `#fff7d6`, quy tắc gộp dòng diện tích, tiêu đề cách ghép (V:1473–1505, 1727–1738).
78. [BĐ] Tab Quy chủ: câu *Bước 1 chưa có chủ…* / *Bước 1 đã có chủ **<tên>** (sheet …)…*; ô điền sẵn theo chế độ (máy: cột Tên chủ / Ghi chú đã phủ nhật ký; kho: bản ghi, chưa có thì tên chủ Bước 1); dòng cuối đúng mẫu theo chế độ (V:1527–1529, 1546–1550, 1655–1661, 1725; `tests/test_ui_pages.py:803, 819`).
79. [BĐ] Máy: thông báo nổi *Đã lưu thửa <mã> — đang ghi vào file phân loại*; kho: *Đã lưu thửa <mã>* (thêm * (có ô không lưu — xem cảnh báo)* khi có xung đột) (V:1544, 1717).
80. [BĐ] Thẻ Cần quy chủ chỉ hiện khi có phiên Bước 1: tiêu đề `còn/tổng`, *Ẩn đã quy chủ* mặc định bật, ô Tờ theo tờ đang xem (tự chọn tờ khác thì giữ tới lần đổi sau), nhãn mục đúng mẫu, hết thửa thì *Không còn thửa nào cần quy chủ.* (V:1574–1597; `tests/test_rs_ban_do.py:234`; `tests/test_ui_pages.py:820–824`).
81. [BĐ] Danh sách Cần quy chủ: ba sheet đúng luật, chỉ trong phạm vi TDP, sắp tờ rồi thửa; máy: Đất khác đã quy chủ trên bản đồ vẫn còn trong danh sách; "đã quy chủ" tính theo chế độ (BD:480–507; `tests/test_ban_do.py:449`; `tests/test_quy_chu.py:136`).
82. [BĐ] Lọc TDP: thửa TDP khác xám nhạt, không tên chủ trên nhãn, tab Quy chủ chỉ có câu nhắc; phiên chưa gắn TDP coi là trong phạm vi; thôn không có phiên riêng → cả xã; thửa trùng TDP ghi *(có cả ở <TDP khác>)* (BD:229–251; `ui/core/paths.py:163–167`; `tests/test_ban_do.py:740`).
83. [BĐ] Khung bản đồ cao 560 px vừa màn 1366×768, cột phải cao bằng và tự cuộn; hai cột 7 : 3 (V:1314–1317, 1428; `tests/test_rs_ban_do.py:277`).
84. [BĐ] Đang đọc: tab Bản đồ có dòng *Đang đọc bản đồ — tiến độ và nút dừng ở tab **Quản lý bản đồ**.*; bản đồ và quy chủ vẫn dùng được (V:1249–1250).
85. [QL] Dòng đầu khối *File bản đồ (.dgn) của địa bàn — N bộ, M tờ đã đọc* (kho: *… trên kho — …*), thêm * · ĐANG ĐỌC*; ô chọn bộ mục `<tên> · N tờ` + ` · bộ chính`, giữ bộ đang chọn khi số tờ đổi; tạo bộ xong nhảy sang bộ mới, bỏ bộ xong về bộ chính (V:973, 981–995, 1009, 1052; `tests/test_ui_pages.py:695–705, 717`).
86. [QL] Thêm bộ gợi ý sẵn tên + màu bộ kế tiếp; bộ đầu tiên hoặc mã `sau_quy_hoach` tự thành bộ chính; ô tên / màu / lựa chọn bộ chính theo giá trị mới khi tab khác đổi (V:1001–1002, 1018–1019, 1030; BD:115; `tests/test_rs_ban_do.py:188, 206`).
87. [QL] Chọn file `.dgn` là lưu + đọc ngay vào bộ đang chọn, ô tải lên trống lại; nhãn và dòng trợ giúp của ô theo chế độ và khả năng đọc (V:1076–1079, 825; `tests/test_ui_pages.py:748`).
88. [QL] Bảng file: tám cột đúng định dạng; trạng thái Đã đọc / Chưa đọc / Cần đọc lại (so sha256; tờ không ghi sha thì so giờ sửa) / Lỗi (mọi tờ của file đều lỗi); rút gọn danh sách tờ quá 8; cao tối đa 420 px; chọn nhiều dòng (V:1151–1164; `scripts/kho/to_ban_do.py:73–97`; `tests/test_ban_do.py:488, 610, 632`).
89. [QL] Nhãn nút đúng: *Đọc N file cần đọc* · *Đọc lại N file đã chọn* / *Đọc lại 1 file đã chọn thành tờ <số>* · *Đọc lại tất cả*; bộ chưa có file thì câu info theo chế độ (V:1168–1200).
90. [QL] Đang đọc: dòng *Đang đọc bộ "<tên>": N file — …* (tối đa 8 tên) hoặc *mọi file của bộ*; dải pha ✓ ● ○ (máy 2 pha, kho 4 pha); thanh tiến độ chỉ ở pha đếm được, pha khác là khung ⏳; kèm thời gian đã chạy; cập nhật trong 3 giây; việc xong thì tự hiện kết quả, bảng file mới, danh sách tờ mới (V:1096–1120; BD:844–903; `tests/test_ban_do.py:551`).
91. [QL] Kết quả: câu `Bộ "<bộ đã đọc>" — <tóm tắt> · <thời gian>` đúng mức xanh / vàng / đỏ; danh sách lỗi tối đa 20 kèm *cách xử lý*; cảnh báo xung đột kho; bảng *Chi tiết N tờ* tăng theo số tờ khi hơn 1 tờ; câu *MicroStation đang mở…* hiện đủ, không bắt mở Log (V:1124–1148; BD:910–985; `tests/test_ui_pages.py:776–778`; `tests/test_rs_microstation.py:447`).
92. [QL] Hợp đồng dòng log giữa script và giao diện giữ nguyên (`GIAI ĐOẠN 1/2`, `2/2`; `[i/n] [file] tờ X`; `[i/n] tờ X (file): …`; `✗`; `XONG: a/b`; `[kho] …`; `--- đã dừng theo yêu cầu ---`) (BD:773–999; `tests/test_ban_do.py:583`; `tests/test_rs_he_thong.py:916`).
93. [QL] Khung log: mặc định log gọn 80 dòng cuối, *Log đầy đủ* 400 dòng cuối, rỗng thì *(chưa có log)*; *⬇ Tải file log* trả `.txt` UTF-8 có BOM đọc lúc bấm, lấy bản nhiều dòng hơn giữa file và bộ nhớ, tên theo file log (mặc định `doc_ban_do.txt`) (V:943–952; `ui/core/logview.py:195–211`; `tests/test_log_buoc4_gon.py:48`).
94. [QL] Tờ không rõ nguồn: dòng liệt kê tối đa 20 mục `tờ (nguồn)`, lý do theo chế độ, có chữ "tờ vẫn hiện trên bản đồ" (V:1203–1207).
95. [QL] Kho: nút ↻ Đọc lại kho và nút mở `ban_do/` trên Drive (chỉ khi có URL; hiện ngay sau khi tạo bộ đầu tiên); mỗi lượt mở trang không gọi kho; tạo bộ tối đa 8 lời gọi kho (V:955–965; `tests/test_hieu_nang_kho_ui.py:283, 306, 349`).
96. [QL] Đọc xong lúc đang ở trang khác: thông báo nổi một lần + khối nhắc ở thanh bên kèm liên kết, tới khi trang Bản đồ hiện kết quả; quá 30 phút thì thôi nhắc (`ui/app.py:216–239`; V:1128; `tests/test_ui_pages.py:199`).
97. [chung] Giao diện và tài liệu gọi việc là "đọc", không dùng "xuất"; nhãn nút tải bắt đầu bằng "⬇ Tải" (`tests/test_tai_lieu_khop_ma.py:642`; `tests/test_rs_ban_do.py:1463`).

Tổng 97 dòng: [BĐ] 51 · [QL] 40 · [chung] 6.

## E. Độ tin cậy của bản đặc tả theo từng mục

| Mục | Độ tin cậy | Lý do |
|---|---|---|
| 1. Mục đích | cao | Khớp `ui/app.py:193, 207–210` và docstring của trang. |
| 2. File nguồn | cao | Mọi số dòng hàm đã mở lại (BD 36 hàm, QC 8, paths 7, KU 19, RN 6) đều đúng; chỉ thiếu vài hàm / hằng công khai của BD (B.4 điểm 36). |
| 3. Bố cục và thành phần | cao | Đủ 44 thành phần tương tác, câu nguyên văn khớp; lệch nhỏ ở điều kiện "nằm phẳng", nhãn "(chưa có bản đồ)", cột "Đang đọc…" (A.1–A.3). |
| 4. Trạng thái | cao | Khóa session, nhớ đệm, `localStorage` khớp từng dòng; sai một ý về khóa "cùng tiến trình" với Bước 1 (A.5). |
| 5. Thao tác → hàm → API | vừa | Cột hàm + dòng đúng; phần endpoint chưa mang địa bàn, chưa nêu kiểm khóa và đối chiếu tham số ở máy chủ, chưa thống nhất với `/api/viec/*`, `/api/kho/*` của các phần khác. |
| 6. Dữ liệu bản đồ | cao (6.3: vừa) | Cấu trúc JSON, GeoJSON, hệ tọa độ khớp mã; số liệu cỡ dữ liệu ở 6.3 không kiểm lại (không đọc dữ liệu thật). |
| 7. Việc chạy lâu | cao | Lệnh, hợp đồng log, dừng, ghi nền khớp; thiếu nhánh dừng kho "chưa có `pid_script`" và quan hệ với endpoint dừng chung. |
| 8. Khác biệt theo chế độ | vừa | Điều đã viết đều đúng; chốt địa bàn mới nêu cho tải `.dgn`, thiếu từ chối tên khác hoa / thường, thiếu câu TDP, thiếu các khác biệt máy / kho ở tab Quy chủ (B.3 điểm 21–23). |
| 9. Lách Streamlit | cao | Từng mẹo đều tìm thấy đúng dòng. |
| 10. Quy tắc và chốt an toàn | vừa | Quy tắc đã nêu đúng (trừ A.4, A.6), nhưng sót chính những chốt đang nhờ widget của Streamlit, các lỗi chưa bắt và việc kiểm ô Số tờ. |
| 11. Test | vừa | Tổng số test mỗi file đúng; đếm thiếu ở năm file, tả sai test đóng gói, sót bốn nhóm test của logview / runner / đọc ngầm / bộ chạy kho. |
| 12. Tài liệu phải sửa | vừa | Đúng theo `958c9c2`; lệch +1 dòng ở `docs/loi-thuong-gap.md` trên `87b3579`; số dòng của `HUONG_DAN_SU_DUNG.md`, `huong_dan.py`, `README.md`, `kien-truc.md` chưa được soát lại từng dòng. |
| 13. Thành phần dùng chung | cao | Danh sách hợp lý; cần thêm "kiểm ngữ cảnh địa bàn ở mọi route ghi" và "hành động dừng riêng theo nhãn việc". |
| 14. Độ lớn, chia, rủi ro, câu hỏi | cao | Nhận định XL và cách chia A → B → C đứng được; thiếu rủi ro "khóa chỉ ở giao diện" và 9 câu hỏi ở B.6. |
| Phụ lục A | cao | Đã mở lại 4 / 6 dòng (docs dòng 323, docstring V, V:1608, V:1047) đều đúng; còn 6 chỗ lệch khác ở B.4 điểm 39. |
