# Quy ước tên tiếng Anh trong mã (issue #1045)

Walter chốt 14/12/2026: chuyển dần tên biến, hàm và comment sang tiếng
Anh chuyên nghiệp. Quy ước này bắt đầu ở giai đoạn 1 (mã mới + công cụ
kiểm tra tên mới), sau đó đổi tên mã hiện có theo từng đợt nhỏ: **đã tới
đợt gom routers nửa A + B, đợt gom PR1 scripts, đợt gom ui/core và đợt gom PR6
`trung_tam/` ngoài routers + `vo_app/` ngày 30/12/2026** (#1045; đợt 198–208, gom routers nửa A + B
và gom ui/core đã gộp vào main;
đợt 207 là hằng/hàm công khai của `scripts/ocr/tien_xu_ly.py`;
đợt 208 là hằng/hàm/tham số/biến cục bộ của `scripts/ban_do/khung_to.py`;
đợt gom routers đổi tên nội bộ (helper/class private, hằng nội bộ,
tham số phụ thuộc/thân `session`/`user`/`payload`/`replay`/`background`) của cả
`trung_tam/routers/` (nửa A `ban_app.py`–`quan_tri_dia_ban.py`, nửa B
`quan_tri_nguoi.py`–`viec.py`), giữ nguyên
handler/tên công khai ghim parity Rust, tuyến, khóa API/JSON và trường thân;
đợt gom PR1 ngày 30/12/2026 đổi toàn bộ định danh tiếng Việt còn lại của
22 module `scripts/ban_do/` (trừ `khung_to.py`), `scripts/kho/` và
`scripts/ocr/` (trừ `tien_xu_ly.py`) — hằng/hàm/lớp/method/tham số/biến
cục bộ, caller và test đi kèm; giữ nguyên khóa dict/JSON (kể cả field
`ManifestEntry` xuất manifest), tên file module, cờ CLI và chuỗi hiển thị;
đợt gom ui/core đổi tên hằng/hàm/lớp/phương thức của 10 module
`ui/core/` còn lại — `so_don`, `tien_do_hien`, `don_phien`, `nhap_don_form`,
`quan_tri_dia_ban`, `phieu_ke_thua`, `tracker_io`, `paths`, `ra_soat`, `tien_do`
(16/26 module đã đổi ở các đợt trước) — cập nhật caller/test/parity harness
`ca_ui.py`/`ca.py` (tên ca golden giữ nguyên) và `bang_py.py` (tên hằng Rust
sinh ra giữ nguyên), giữ nguyên trường Pydantic/khóa JSON/CSDL/query param,
chuỗi `loi_rust.chon(...)` và chuỗi hiển thị;
đợt gom PR6 ngày 30/12/2026 đổi toàn bộ định danh tiếng Việt còn lại của
`trung_tam/*.py` + `trung_tam/trien_khai/*.py` (ngoài `routers/`) và định
danh nội bộ của `vo_app/` (Rust + TypeScript/Vue) — hằng/hàm/lớp/method/
tham số/biến cục bộ, caller ở routers/`ui/core`/`scripts`/test/Rust đi
kèm; giữ nguyên tên file module, handler/tuyến, khóa API/JSON, tên cột/
thuộc tính CSDL đã ánh xạ, tên lệnh Tauri + tham số invoke + khóa JSON
trả về của vỏ desktop, capability, nhãn cửa sổ `vo` và chuỗi hiển thị).
Phạm vi còn lại gồm biến cục bộ/tham số ở một số module (ví dụ `cccd.py`) và
`scripts/` còn lại. Đổi tên chạm parity
Python/Rust, golden `sinh.json`, khóa API/JSON và tên cột CSDL nên vẫn
làm theo đợt nhỏ, giữ nguyên khóa API/JSON/DB và chuỗi hiển thị.

## Mã mới viết từ nay

- Định danh (biến, hàm, lớp, tham số, mô-đun, file mã mới): tiếng Anh
  chuyên nghiệp, đúng kiểu theo ngôn ngữ — Python/Rust `snake_case`,
  component Vue `PascalCase`, TypeScript/tài liệu `kebab-case`
  (xem thêm [quy-uoc-ten-file.md](quy-uoc-ten-file.md)).
- Comment và docstring của mã mới: tiếng Anh, giải thích *vì sao* chứ
  không nhắc lại mã làm gì; `TODO` kèm chủ việc hoặc số issue.
- Chuỗi hiển thị cho người dùng, thông báo lỗi nghiệp vụ, dữ liệu
  nghiệp vụ và tài liệu hướng dẫn: giữ tiếng Việt có dấu như hiện nay.
  Đây không phải định danh, không đổi theo quy ước này.
- Thuật ngữ nghiệp vụ không có bản dịch gọn (GCN, CCCD, ĐKĐĐ, VBDLIS)
  giữ nguyên dạng viết tắt không dấu trong định danh khi cần, ví dụ
  `gcn_number`, `vbdlis_batch_id`; giải thích ở docstring lần đầu.

## Không đổi trong giai đoạn này

- Khóa API/JSON, tên tuyến, tên cột/bảng CSDL, migration sqlx đã
  deploy: đổi là vỡ tương thích — cần quyết định riêng của Walter,
  kèm kế hoạch tương thích ngược, không gộp vào đợt đổi tên thường.
- Tên đã ghim trong golden/parity test: chỉ đổi khi sửa cả hai phía
  Python và Rust cùng lúc trong một PR, kèm Kiểm tổng.
- File đã xuất bản/đang dùng chung (docs viết hoa của #1041, file TDP
  trên Drive): không đổi tên khi chưa chắc chắn về link/tham chiếu.

## Công cụ kiểm tra tên mới

`scripts/check_new_identifiers.py` quét định danh và báo tên trông như
tiếng Việt không dấu hoặc có dấu: Python qua AST (hàm, lớp, tham số,
biến gán); Rust (`.rs`: `fn`/`struct`/`enum`/`trait`/`type`/`const`/
`static`/`let`) và Vue/TypeScript/JavaScript (`.vue` chỉ khối
`<script>`, `.ts`/`.js`: `function`/`class`/`const`/`let`/`var`/
`interface`/`enum`/`type`) qua mẫu định nghĩa sau khi xóa comment và
chuỗi. Chuỗi hiển thị và comment không bị quét. Công cụ chỉ báo, không
tự sửa mã; mặc định thoát 0 (tư vấn), `--strict` mới thoát 1 khi có tên bị báo; tệp thiếu/không đọc được, đuôi không hỗ trợ hoặc lỗi cú pháp Python thoát 2 kèm câu rõ (không traceback) và các tệp còn lại trong cùng lượt vẫn được kiểm (31/12/2026, #1045).

```bash
# Kiểm các file sắp commit; --base chỉ báo tên mới so với bản cũ,
# không báo lại toàn bộ tên cũ trong file legacy vừa chạm vào.
python -X utf8 scripts/check_new_identifiers.py --base HEAD <file.py>...
# Tên đã ghim bởi API/golden thì cho qua tường minh:
python -X utf8 scripts/check_new_identifiers.py --allow cac_thua <file.py>
```

Viết tắt miền đất đai GCN/CCCD/ĐKĐĐ/VBDLIS không bị báo (31/12/2026,
#1045): quy ước ở mục trên giữ nguyên các viết tắt này trong định danh
mới (`gcn_number`, `vbdlis_batch_id`), checker trước đây vẫn báo chúng
nên `--strict` trên vùng đã đổi tên (`scripts/` + `ui/core/`) ra 82 tên,
72 tên chỉ vì bốn viết tắt này; sau sửa còn 10 tên là trường đã ghim
khóa JSON/manifest (`cac_thua`, `ma_ho_so`, `trang_thai`…) qua bằng
`--allow` tường minh khi chạy strict. Giới hạn đã biết: Rust/Vue quét bằng mẫu định nghĩa (không phải trình
phân tích cú pháp đầy đủ — tham số hàm và tên destructure chưa quét).
Danh sách token trong script là
từ miền đất đai hay gặp, không phải từ điển đầy đủ — tên không bị báo
không có nghĩa là đã đúng tiếng Anh chuyên nghiệp.

## Lộ trình các đợt sau (chưa làm)

1. Đợt theo mô-đun nhỏ, ít chạm parity trước (script độc lập, test),
   mỗi đợt một PR, chạy Kiểm tổng trước khi gộp/deploy. Đợt đầu
   (19/12/2026): `scripts/dem_tuyen.py` + `tests/test_dem_tuyen.py` —
   định danh/comment/docstring sang tiếng Anh, khóa nội bộ của kết quả
   đếm (`counts`/`python_only`/`unmatched_rust`/`rust_only`,
   `rust_read`/`rust_write`/`rust_file`) đổi theo, chỗ gọi duy nhất còn
   lại (`tests/test_tai_lieu_khop_ma.py`) cập nhật cùng lúc; tên file,
   tham số CLI (`tom-tat`/`markdown`/`tuyen`), chuỗi in ra và câu báo
   lỗi giữ nguyên từng byte (tài liệu mục 10 trích nguyên văn). Đợt 2
   (19/12/2026): `scripts/cham_anh_dien_thoai.py`. Đợt 3 (20/12/2026):
   `scripts/ty_le_sua.py` + `tests/may_chu_trung_tam/test_ty_le_sua.py` —
   định danh/comment nội bộ sang tiếng Anh (`EditCounter`/`count_edits`/
   `render_table`, khóa đếm `filled`/`edited`/`added`/`case_only`, nhóm
   `identity`/`numeric`/`text`); tên file, `--help`, bảng in ra, giá trị
   CSDL (`them`/`sua`/`xoa`, nguồn `tay`/`gop`/`khoi_phuc`, trạng thái
   `Đã kiểm`) giữ nguyên. Đợt 4 (21/12/2026):
   `scripts/so_dgn_khong_microstation.py` +
   `tests/test_dgn_khong_microstation.py` — định danh/comment/docstring nội
   bộ sang tiếng Anh (`compare_raw`/`_segment_key`/`_polygon_area`/
   `_load_saved_raw`); tên file, cờ CLI + metavar `duong_dan`, chuỗi in ra,
   `--help` (giống hệt từng byte), khóa JSON báo cáo và khóa schema raw dùng
   chung với `ban_do` giữ nguyên, tên nhập từ `ban_do` chờ đợt của mô-đun đó.
   Đợt 5 (21/12/2026): `scripts/doi_chieu_lech_tdp.py` +
   `tests/test_doi_chieu_lech_tdp.py` — định danh/comment/docstring nội bộ
   sang tiếng Anh (`_mask_values`/`MAX_PRINTED_ROWS`/`CSV_COLUMNS`,
   `_row`/`_make_file`/`_attach_cached_values`, tên test tiếng Anh); tên file,
   cờ CLI + metavar `tep`/`BAO_CAO`, chuỗi in ra, `--help` (giống hệt từng
   byte), khóa CSV/JSON báo cáo và tên nhập từ `trung_tam.doi_chieu_lech_tdp`
   (`doi_chieu` — chờ đợt riêng của mô-đun đó) giữ nguyên. Đợt 7
   (21/12/2026): `scripts/tinh_trang.py` + `tests/test_tinh_trang.py` —
   định danh/comment/docstring nội bộ sang tiếng Anh (`LocalSource`/
   `LOCAL`, `exists`/`subdirectories`/`files`/`count_suffix`/
   `modified_label`, khóa nội bộ `after_merge`/`owner_verification`/
   `review_sheet`/`passed`/`errors`, tham số `locality`/`source`/`paths`);
   tên file, cờ CLI `--khong-ghi`/`--root`/`--dia-ban`, `--help` (giống hệt
   từng byte), báo cáo in ra, khóa JSON nhật ký các bước, tên sheet/cột và
   tên nhập từ `config` (`duong_dan`/`thu_muc_dot`/`chon_dia_ban`… — chờ
   đợt riêng của mô-đun đó) giữ nguyên. Đợt 9 (21/12/2026):
   `scripts/kt1_so.py` + `tests/test_kt1_so.py` — định danh nội bộ sang
   tiếng Anh (`ALLOWED_ROUTES`/`RouteStats`/`count_log`/
   `plan_controlled_runs`/`run_controlled`); tên file, cờ CLI tiếng Việt
   (ghim `dest=`/`metavar=`, `--help` giống hệt từng byte), cột CSV,
   biến môi trường `BANIN_KT1_*`, header `X-Banin-KT1` và chuỗi báo cáo
   giữ nguyên.
   Đợt 10 (21/12/2026): `scripts/don_anh_trang.py` +
   `tests/test_don_anh_trang.py` — định danh nội bộ sang tiếng Anh
   (`scan`/`_page_count`, `batch_id`/`all_batches`/`dry_run`); tên
   file, cờ CLI `--dot`/`--phien`/`--tat-ca`/`--thu`, dòng in và mã
   thoát giữ nguyên, tên nhập từ `config`/`lenh_rust` chờ đợt riêng.
   Đợt 11 (22/12/2026): `scripts/kiem_tra_sheet_tdp.py` +
   `tests/test_kiem_tra_sheet_tdp.py` — định danh nội bộ sang tiếng
   Anh (`expected_total`/`expected_per_sheet`/`report_path`, `HEADERS`/
   `CATALOG_VALUES`, `_row`/`_make_file`); tên file, cờ CLI + metavar
   `tep`/`TONG_KY_VONG`/`KY_VONG_TO`/`BAO_CAO`, `--help` (giống hệt
   từng byte), dòng in, mã thoát, khóa báo cáo JSON và tên nhập từ
   `trung_tam.kiem_tra_sheet_tdp` (`kiem_tra`) giữ nguyên.
   Đợt 13 (22/12/2026): `scripts/doi_ten_bang_ra_soat.py` +
   `tests/test_doi_ten_bang_ra_soat.py` (3 test đơn vị mới) — định
   danh nội bộ sang tiếng Anh (`rename_jobs`, `old_path`/`new_path`/
   `skip_reason`, `locality`/`run`); tên file, cờ CLI + metavar
   `DIA_BAN`, `--help` (giống hệt từng byte), dòng in, mã thoát, tên
   bảng đích và tên nhập từ `config`/`lenh_rust` giữ nguyên.



   Đợt 15 (22/12/2026): `scripts/kiem_cong_van_hanh.py` +
   `tests/test_kiem_cong_van_hanh.py` — định danh nội bộ sang tiếng
   Anh (`check_gates`/`read_env`, `PRINTABLE_SWITCHES`/
   `BACKGROUND_TIMERS`/`GATE_CODES`/`REAL_MACHINE_TASKS`); tên file,
   cờ CLI + metavar `GOC`/`TEP_ENV`/`TRANG_THAI`/`CHI`, `--help`
   (giống hệt từng byte), khóa JSON trạng thái/kết quả, dòng in và
   mã thoát giữ nguyên.
   Đợt VBDLIS export (22/12/2026): `scripts/vbdlis_xuat_du_lieu.py` —
   định danh/docstring nội bộ sang tiếng Anh (`notices_json`/
   `config_json`/`batch_name`/`part_count`/`output_dir`/
   `exported_json`, `notices`/`config`/`already_exported`/`report`);
   tên file, cờ CLI + metavar `TU_JSON`/`CAU_HINH`/`DOT`/`PHAN`/`RA`/
   `DA_XUAT`, `--help` (giống hệt từng byte), dòng in, mã thoát, khóa
   JSON/báo cáo, tên file CSV và tên nhập từ
   `trung_tam.vbdlis_xuat_du_lieu` (`xuat_dot`) giữ nguyên.
   Đợt 12 (22/12/2026): `scripts/dong_bo_trang_thai_don.py` +
   `tests/test_dong_bo_trang_thai_don.py` — định danh nội bộ sang tiếng
   Anh (`print_report`/`report`/`limit`, `db_side`/`sheets_by_tdp`/
   `paths_by_tdp`, `_row`/`_make_tdp_file`/`_plan`, tên test tiếng Anh);
   tên file, cờ CLI + metavar (ghim `dest=`/`metavar=`, `--help` giống
   hệt từng byte), dòng in, mã thoát, khóa báo cáo JSON và tên nhập từ
   `trung_tam.dong_bo_tdp` (`lap_ke_hoach`/`ghi_that`…) giữ nguyên.
   `scripts/ci/dau_cache.py` + `tests/test_dau_cache_ci.py`
   (22/12/2026) — định danh/comment/docstring nội bộ sang tiếng Anh
   (`hash_files`/`stamp_matches`/`write_stamp`/`run_npm`,
   `lock_file`/`cache_dir`/`target_dir`/`ci_command`/`stamp_file`);
   tên file, lệnh con/cờ CLI + metavar `KHOA`/`KHO`/`DICH`/`LENH_CI`/
   `DAU`, `--help` (giống hệt từng byte), dòng in, mã thoát, thuật
   toán băm, file dấu `dau.txt` và `NODEV` giữ nguyên.
   Đợt 14 (22/12/2026): `scripts/kho_dang_nhap.py` + phần test tương
   ứng trong `tests/test_kho_drive_rest.py` — định danh nội bộ sang
   tiếng Anh (`sign_in`/`show_status`/`_external_error_message`,
   `vault_email`/`used`/`limit`/`account`/`quota`, `parser`/`group`/
   `args` với `dest=` tường minh `vault`/`show_status`/`sign_out`/
   `revoke`, `FakeCreds`/`_fake_sign_in`, tên test tiếng Anh; tham
   chiếu comment ở `rust/README.md` + `kho_dang_nhap.rs` cập nhật
   theo); tên file, cờ CLI `--kho`/`--trang-thai`/`--dang-xuat`/
   `--thu-hoi`, `--help` (giống hệt từng byte), dòng in tiếng Việt,
   mã thoát và tên nhập từ `config`/`kho.xac_thuc`/`lenh_rust`
   (`kho_email`/`dang_nhap_trinh_duyet`/`chay_lenh`… — chờ đợt riêng)
   giữ nguyên.
   Đợt 16 (22/12/2026): `scripts/llm_rust.py` — định danh nội bộ
   sang tiếng Anh (`ENV_NAME`/`MODE`, `_rust_providers`/
   `provider_list`/`namespace`, `fallback_errors`/`_warn_fallback`,
   `wrapped_transcribe`/`wrapped_test_model`/
   `wrapped_check_connection`, `mode`); tên file, hàm `chon`, biến
   môi trường `BANIN_LLM_RUST`, tên hàm Rust `llm_*` và chuỗi log
   giữ nguyên.
   Đợt 17 (22/12/2026): `scripts/danh_gia_ocr.py` — định danh nội bộ
   sang tiếng Anh (`PERSON_FIELDS`/`DEFAULT_BENCHMARK`,
   `_normalize`/`_equal`, `rows_to_benchmark`/`read_benchmark`/
   `write_benchmark`/`score`/`render_report`, `benchmark`/`scores`/
   `diffs`/`totals`); chỗ gọi ở test + `rust/so_buoc4.py` cập nhật
   theo, selector ánh xạ script đo tay đó sang test OCR. Tên file, cờ
   CLI + metavar `DOT`/`CHUAN`/`XLSX`/`MA_PHIEN`, `--help` (giống hệt
   từng byte), khóa JSON bộ chuẩn, dòng in và tên nhập từ
   `config`/`ocr.*` giữ nguyên.

   Đợt 18 (22/12/2026): `scripts/chuyen_cau_truc_du_lieu.py` +
   `tests/test_chuyen_cau_truc.py` — định danh nội bộ sang tiếng Anh
   (`plan`/`execute`/`flat_map_layout`/`move_flat_map_layout`/
   `render_table`, loại việc `move`/`delete`/`create`); tên file,
   cờ CLI + metavar `TINH/PHUONG` (`--help` giống hệt từng byte),
   dòng in, khóa cấu hình và tên nhập từ `config` giữ nguyên.
   Đợt 20 (22/12/2026): `scripts/anh_rust.py` — định danh nội bộ
   sang tiếng Anh (`ENV_NAME`/`MODE`, `CORNER_TOLERANCE`/
   `PIXEL_TOLERANCE`/`PIXEL_RATIO`, `_choose`/`_count_mismatch`,
   tham số `name`/`compare`/`module`/`mode`/`kind`/`corners`), chỗ
   gọi ở `tests/test_anh_rust.py` + `rust/so_gd5.py` cập nhật theo,
   selector ánh xạ script đo tay `rust/so_gd5.py` sang test phần
   ảnh. Tên file, hàm công khai (`bat`/`goc_tu_do`/`xoay_the`/
   `lam_ro_the`/`nan`/`so_goc`/`so_anh`), bộ đếm `LECH`/`NHUONG` +
   khóa lệch (`ket_luan`/`goc`/`chieu`/`co`/`diem`/`loi`/`so_hong`),
   biến môi trường `BANIN_ANH_RUST`, tên hàm Rust `anh_*`, chuỗi
   log và tên nhập từ `loi_rust` giữ nguyên.


   Đợt 19 (22/12/2026): `scripts/xuat_dia_ban_app.py` — định danh
   nội bộ sang tiếng Anh (`exit_code`/`parser`/`args`,
   `output`/`root` qua `dest=`/`metavar=` tường minh,
   `config_data`/`temp`/`item`); tên file, cờ CLI `--ra`/`--goc` +
   metavar `RA`/`GOC` (`--help` giống hệt từng byte), khóa JSON,
   dòng in, mã thoát, hậu tố file tạm `.tam` và tên nhập từ
   `config`/`lenh_rust` giữ nguyên.

   Đợt 21 (22/12/2026): `trung_tam/kiem_tra_sheet_tdp.py` — định
   danh nội bộ sang tiếng Anh (`validate_sheet`/`expected_total`/
   `expected_per_sheet`, `_column_index`/`_parcel_code`/
   `_read_sheet`, `REQUIRED_SHEETS`/`SOURCE_SHEETS`/`HEADER_KEYS`);
   chỗ gọi ở `scripts/kiem_tra_sheet_tdp.py`,
   `trung_tam/doi_chieu_lech_tdp.py` và test cập nhật theo, selector
   Kiểm nhanh ánh xạ hai mô-đun TDP sang test gốc. Tên file, cờ
   CLI, khóa báo cáo JSON, loại lỗi/cảnh báo, tên sheet/tiêu đề
   cột, khóa cột nội bộ dùng chung, dòng in và mã thoát giữ nguyên.

   Đợt 22 (22/12/2026): `scripts/don_word.py` — định danh nội bộ
   sang tiếng Anh (`recipient`/`new_commune`, `edges`/`borders`,
   `day`/`month`/`year`/`place`/`address_color`, `value`/`number`);
   chỗ gọi keyword ở `ui/core/don_dang_ky.py` cập nhật theo. Tên
   file, hàm công khai parity Rust/UI (`dat_kinh_gui`/`kinh_gui_*`/
   `dia_danh_mac_dinh`/`bo_vien_o`/`dien_tich_in`…), khóa thửa và
   chữ in trên đơn giữ nguyên.

   Đợt 23 (22/12/2026): `scripts/quy_chu.py` — định danh nội bộ
   sang tiếng Anh (`BATCH_WAIT_SECONDS`/`RETRY_SECONDS`,
   `_JOURNAL_LOCK`/`_FILE_LOCK`/`_MARKS`, `_open_journal`/
   `_write_journal`/`_by_time`/`_save_temp`/`_backup_daily`/
   `_header_row`/`_apply_file`, `_STATE`/`_EVENT`/`_THREAD`/`_run`);
   test cập nhật `_THREAD`/`_MARKS`, chỗ gọi ở `trung_tam/ban_do.py`
   + `tests/test_so_sach_rust.py` cập nhật theo. Tên file, hàm/hằng công khai
   (`doc_nhat_ky`/`ghi_nhat_ky`/`moi_nhat`/`ngoai_danh_sach`/`ap_dung`/
   `xep_ghi`/`trang_thai`/`dung_ghi_nen`, `COT_SUA`/`COT_MA`/
   `NGOAI_DS`), khóa cột nhật ký, tên sheet, khóa kết quả và câu
   lỗi giữ nguyên.
Đợt 24 (22/12/2026): `scripts/buoc4_rust.py` — định danh nội bộ
   sang tiếng Anh (`ENV_NAME`/`MODE`/`DIFFS`, `_load`/
   `_fallback_errors`/`_warn_diff`/`diff_record`/`wrap_read`/
   `wrap_assign_cells`/`_apply_assign`, tham số `mode`); chỗ gọi ở
   `scripts/4_ocr_processor.py`, `scripts/ocr/toa_do.py`,
   `rust/so_buoc4.py` và test cập nhật theo. Tên file, biến môi
   trường `BANIN_BUOC4_RUST`, chữ ký hàm được bọc
   (`tai_lieu`/`bao_gop`/`cot_bo`…), khóa đếm lệch, tên hàm Rust
   và câu log giữ nguyên.
   Đợt 25 (22/12/2026): `scripts/loi_rust_tep.py` — định danh nội
   bộ sang tiếng Anh (`ENV_NAME`/`MODE`/`DIFFS`, `RustDocument`/
   `is_pristine`, `_wrap`/`_record_diff`/`_canonicalize`/
   `_relationships`/`_content_types`, tham số `call`/`diff_count`/
   `wrap_result`/`mode`); chỗ gọi ở `tests/test_don_rust.py` và
   `rust/README.md` cập nhật theo. Tên file, hàm công khai `chon`/
   `chon_html`/`chon_gop`/`so_docx`, biến môi trường
   `BANIN_DON_RUST`, tên hàm Rust và câu log giữ nguyên.
   Đợt 26 (22/12/2026): `scripts/loi_rust.py` — định danh nội bộ
   sang tiếng Anh (`ENV_NAME`/`ENV_FILE`/`MODE`/`DIFFS`,
   `_call_with_output`/`_file_stamp`/`_xlsx_compare`/`_record_diff`,
   tham số `name`/`call`/`file_index`/`mode`/`path`, biến
   `wrap`/`run`/`compare`/`fallback`/`result`/`rust_result`/
   `diff_count`/`written`); chỗ gọi ở test + `ui/core/chia_gop_ra_soat.py`
   (`ENV_FILE`/`DIFFS`, `mode=`/`file_index=`) cập nhật theo. Tên file, hàm công khai
   `nap`/`chon`/`chon_doc`/`chon_ghi`/`chon_sua`, biến môi trường
   `BANIN_LOI_RUST`/`BANIN_LOI_RUST_TEP` + giá trị `0`/`1`/`so`,
   khóa `ra=` truyền cho hàm Rust, tên hàm Rust
   (`KhongChac`/`PanicException`) và câu log giữ nguyên.

   Đợt 27 (22/12/2026): `scripts/ocr_rust.py` — định danh nội bộ
   sang tiếng Anh (`ENV_NAME`/`ENV_ORT`/`MODE`/`DIFFS`,
   `FRAME_TOLERANCE`/`SCORE_TOLERANCE`, `_ort_library`/
   `_load_reader`/`_wrap_code`/`_frame_differs`, `ENV_CODE`/
   `CODE_MODE`/`CODE_DIFFS`/`CODE_FALLBACKS`, tham số
   `mode`/`namespace`/`name`/`diff_kinds`/`thread_count`); chỗ gọi
   ở `scripts/doi_ten_gcn.py`, `scripts/may_chu/goi_y_ma.py`,
   `rust/so_buoc4.py`, `rust/so_gd5.py` và test cập nhật theo. Tên
   file, hàm công khai `chon_khung_dong`/`chon_doc_ma`/
   `chon_doc_ma_vung`/`chon_nhan_trang`/`so_dong`, biến môi trường
   `BANIN_OCR_RUST`/`BANIN_MA_RUST`/`BANIN_ORT_TEP`, khóa đếm lệch,
   khóa không gian tên `toa_do`, tên hàm Rust và câu log giữ nguyên.
   Đợt 28 (22/12/2026): `scripts/thong_bao_kq.py` — định danh nội
   bộ sang tiếng Anh (`_text`/`_json_value`/`_export_rust`/`_ranges`/
   `_print_details`, `ledger`/`record_ids`/`by_record`/
   `next_number`/`issued`/`skipped`, `lookup_type`/
   `map_sheet_parcel`/`filled`/`rows_of_record`, `payload`/
   `command`/`summary`/`still_blank`/`reused`); chỗ gọi ở
   `tests/test_don_rust.py`, `tests/test_thong_bao_kq.py`,
   `tests/test_thong_bao_rust.py` và comment ở `trung_tam/day_len.py`
   cập nhật theo. Tên file, hàm công khai parity Rust/chỗ gọi
   (`xuat`/`du_lieu_don`/`du_lieu_dong`/`cap_so`/`doc_so`/
   `don_da_luu`/`bu_o_trong`/`gop`/`ten_file`/`duong_dan`), khóa sổ
   số/tóm tắt JSON, tên file Word, dòng in và câu lỗi giữ nguyên.
   Đợt 29 (22/12/2026): `scripts/da_lam.py` — định danh nội bộ
   sang tiếng Anh (`LOCALITY_KEY`/`DEFAULT_SHEET`/
   `HEADER_SEARCH_ROWS`, `CODE_COLUMN`/`MAP_SHEET_COLUMN`/
   `PARCEL_COLUMN`/`ADDRESS_COLUMN`/`OWNER_COLUMN`,
   `_normalize_name`/`_number_text`/`parcel_key`/`_find_header`/
   `_cache_file`/`_locality_json`, tham số `sheet`/`parcel`/
   `locality_path`); chỗ gọi ở `trung_tam/bo_chay.py`,
   `trung_tam/so_sach.py` và test cập nhật theo. Tên file, hàm/
   thuộc tính công khai (`doc`/`doc_file`/`doc_tu_wb`/`hay_none`/
   `khoa_ma`/`theo_to_thua`…), khóa `da_lam` trong dia_ban.json,
   khóa dòng/khóa đệm JSON, tiêu đề cột BIEU 01, câu lỗi và tên
   nhập từ `config`/`excel_io` giữ nguyên.
   Đợt 30 (22/12/2026): `trung_tam/kiem_trung.py` — định danh
   nội bộ sang tiếng Anh (`_ID_NUMBER_RE`, `_merge`/`_intake`/
   `_forms`/`_review`/`_tracking`/`_done_list`/`_HANDLERS`,
   tham số `code`/`map_parcel`/`id_number`/`session`/
   `locality_id`/`keys`/`skip`/`actor`); test cập nhật
   `_HANDLERS`. Tên file, hàm/hằng công khai parity Rust
   (`KhoaSai`/`chuan_khoa`/`che_cccd`/`kiem_trung`, `NHOM`/
   `SO_MOI_NHOM`/`HAN_TRUY_VAN`/`_KHOA_CCCD`), khóa JSON/trả
   lời, mã nhóm, câu lỗi và tên nhập giữ nguyên.
   Đợt 31 (22/12/2026): `trung_tam/viec_ton.py` — định danh
   nội bộ sang tiếng Anh (`_PENDING_REPORT_CODES`,
   `_worker_status`/`_jobs`/`_intake_backlog`/
   `_unchecked_rows`/`_pending_reports`, tham số `session`/
   `locality_id`/`user_id`); comment parity ở
   `rust/crates/may_chu/src/tuyen/viec_ton.rs` cập nhật theo.
   Tên file, hàm/hằng công khai parity Rust (`tinh`,
   `NGAY_TON_TIEP_NHAN`/`VIEC_NEN`/`SO_VIEC_CUA_TOI`/
   `CHUA_CHUYEN`), khóa JSON trả lời, câu SQL và tên nhập từ
   `bo_chay`/`may_tho`/`mo_hinh`/`ra_soat`/`so_nen`/
   `tiep_nhan`/`viec` giữ nguyên.
   Đợt 32 (22/12/2026): `trung_tam/lich_su.py` — định danh
   nội bộ sang tiếng Anh (`_VARIABLES`/`_STATEMENT`,
   `_restore_context`, tham số `user`/`user_id`/
   `_transaction`/`connection`, biến `context`/`previous`).
   Tên file, hàm/hằng công khai (`dat`/`dat_viec`/
   `voi_nguon`/`NGUON`), khóa ngữ cảnh, biến phiên CSDL
   `banin.*`, giá trị nguồn và câu lỗi giữ nguyên.
   Đợt 33 (22/12/2026): `trung_tam/lich_nen.py` — định danh
   nội bộ sang tiếng Anh (`ENABLED_DIR`, `_run_job`, tham số
   `job`, biến `link`/`parser`/`group`/`args`/`village_count`/
   `progress_router`, `dest='locality_id'` cho `--dia-ban`);
   test cập nhật chuỗi monkeypatch `ENABLED_DIR`. Tên file,
   hàm/hằng công khai (`da_bat_timer`/`TIMER`/`main`), khóa
   việc, cờ CLI + `--help` từng byte, khóa JSON
   `dia_ban_id`/`so_thon` và tên nhập giữ nguyên.
   Đợt 34 (22/12/2026): `trung_tam/tai_len.py` — định danh
   nội bộ sang tiếng Anh (`_validate`, tham số `model`/
   `path`/`limit`/`too_large`, biến `values`/`name`/`field`/
   `value`/`chunk`/`handle`/`size`/`digest`). Tên file, hàm
   công khai (`Form`/`nhan`/`cac_khuc`/`than_tam`), tham số
   khóa `hau_to`, tiền tố tệp tạm `banin_than_`, câu lỗi và
   vị trí lỗi `('body', …)` giữ nguyên.
   Đợt 35 (22/12/2026): `trung_tam/viec_tam.py` — định danh
   nội bộ sang tiếng Anh (tham số `root`/`session`/
   `device_id`/`keep`/`now`/`session_factory`, biến `jobs`/
   `job`/`removed`/`info`/`row`/`count`). Tên file, hàm/hằng
   công khai parity Rust (`THU_MUC`/`LOAI`/`GIU_GIAY`/
   `MOI_GIAY`/`CAU_QUA_GIO`/`SQL_DANG_DUNG`/`SQL_CHI_PHIEU`/
   `SQL_CUA_VIEC`, `duong`/`tep_cua_viec`/`chi_qua_phieu`/
   `het_gio`/`don_tep`/`don`), thư mục `.viec_tam`, loại việc
   `doc_phieu`, câu SQL và câu lỗi giữ nguyên. Selector
   ánh xạ `viec_tam` sang test `doc_phieu`/`lam_viec_rust`
   (không có test riêng, glob cũ không khớp file nào).
   Đợt 38 (22/12/2026): `trung_tam/ban_tho.py` — định danh
   nội bộ sang tiếng Anh (`SOURCE_NAME`/`VERSION_RE`/
   `NAME_RE`/`LINE_RE`, tham số `data`/`root`/`version`,
   biến `text`/`lines`/`entries`/`values`/`directory`/
   `bundle`/`sums_bytes`/`digest`/`files`/`listing`/`source`).
   Tên file, hàm/hằng công khai parity Rust (`doc_bo`/
   `doc_ke`/`doc_nguon`, `THU_MUC`/`TEN_HIEN_TAI`/`TEN_KE`/
   `CAN`), khóa mô tả (`ban`/`dau`/`commit`/`cay_rust`/
   `tep`/`ten`/`sha256`/`co`), tên thư mục/tệp trên đĩa
   (`ban_tho`/`HIEN_TAI`/`SHA256SUMS`/`NGUON`) và định dạng
   SHA256SUMS giữ nguyên.
   Đợt 36 (22/12/2026): `scripts/ban_giao.py` — định danh nội bộ
   sang tiếng Anh (`_text`, `BACKUP_HINT`, `by_record`/`entries`/
   `report`/`records`/`handover_date`/`note`/`check`/`record_id`);
   tên file, hàm công khai (`doc`/`ghi_bao_cao`/`dau_ho_so`/
   `COT_DU_LIEU` — parity Rust + nhiều chỗ gọi), khóa dict,
   sheet/cột sổ, câu lỗi và tên nhập từ `config`/`excel_io`/
   `ocr.review` giữ nguyên.
   Đợt 37 (22/12/2026): `scripts/lenh_rust.py` — định danh
   nội bộ sang tiếng Anh (`ENV_NAME`/`ENV_FILE`,
   `_no_window`, tham số `name`/`args`/`root`, biến
   `binary`/`code`); test cập nhật thuộc tính
   `ENV_NAME`/`ENV_FILE`. Tên file, hàm/hằng công khai
   (`LENH`/`NHUONG`/`MA_NHUONG`/`MA_NHUONG_TIEP`/
   `nhi_phan`/`chay_lenh`/`lenh`/`chay_boc`/`main`), biến
   môi trường `BANIN_LENH_RUST`/`BANIN_LENH_RUST_TEP`/
   `BANIN_LENH_NHUONG`, tên lệnh Rust, mã nhường 75/76 và
   câu cảnh báo giữ nguyên.
   Đợt 39 (22/12/2026): `trung_tam/ve_tai.py` — định danh nội
   bộ sang tiếng Anh (`_NOW`/`_NO_SYNC`/`_ticket_hash`/
   `_TICKET_IN_PATH`, tham số `session`/`kind`/`payload`/
   `ttl_seconds`/`ticket`/`start_byte`/`target_type`/
   `target_id`/`user_id`/`match`, biến `conditions`/`args`);
   test cập nhật `VT._ticket_hash`, comment parity ở
   `rust/crates/may_chu/src/chuyen_tiep.rs` cập nhật theo;
   selector ánh xạ `ve_tai` sang test `goi_zip`/
   `hai_tien_trinh`/`bao_cao` thay glob `test_*ve_tai*.py`
   không khớp file nào. Tên file, hàm/lớp công khai parity
   Rust (`cap`/`doc`/`luot_moi`/`AnVeTrongNhatKy`), tham số
   `dia_ban_id`, cột/bảng `ve_tai` (`bam`/`loai`/`du_lieu`/
   `het_han_luc`), khóa JSON trong vé, hành động nhật ký
   `tai_zip` và mẫu đường dẫn vé giữ nguyên.
   Đợt 40 (22/12/2026): `trung_tam/han_luu.py` — định danh
   nội bộ sang tiếng Anh (`IMAGE_DAYS`/`TN_HISTORY_DAYS`/
   `LOG_MONTHS`, `_expired_images`/`_old_tn_history`, tham số
   `session`/`before`/`store`/`config`, biến `cutoff`/
   `moved_at`/`query`/`rows`/`images`/`summary`/`to_delete`/
   `counts`). Tên file, hàm công khai (`luot`/`che_do`/
   `co_drive`/`main`), tham số khóa `thu`, cờ CLI `--thu`,
   biến `TRUNG_TAM_HAN_LUU`, khóa JSON tóm tắt, hành động
   nhật ký `han_luu`, hàm CSDL `nhat_ky_xoa_qua_han` và câu
   in giữ nguyên.
   Đợt 41 (22/12/2026): `trung_tam/khoa_chung.py` — định danh
   nội bộ sang tiếng Anh (`_own_engine`, tham số `parts`/
   `connection`/`name`, biến `connection`, thuộc tính
   `_number`/`_mutex`/`_connection`); comment parity Rust cập
   nhật `so(*parts)`/`giu(engine, *parts)`; selector ánh xạ
   `khoa_chung` sang test `hai_tien_trinh`/`bao_cao_drive`
   thay glob `test_*khoa_chung*.py` không khớp file nào. Tên
   file, hàm/lớp công khai parity Rust (`so`/`ket_noi_rieng`/
   `khoa_tren`/`giu`/`thu_giu`/`MotMinh`/`la_minh`/`nha`),
   tên khóa (`sheet:…`/`thu_muc_bang`/`chia_se:…`/`nen`/
   `lich_bao_cao_ngay`/`tep:…`), công thức số khóa và câu
   SQL advisory lock giữ nguyên.
   Đợt 42 (22/12/2026): `trung_tam/dang_lam.py` — định
   danh nội bộ sang tiếng Anh (`_NOW`/`_KEY`/`_NO_SYNC`,
   tham số `session`/`user_id`/`entry`/`exclude_user_id`,
   biến `values`/`query`/`row`); selector ánh xạ `dang_lam`
   sang test `ra_soat` thay glob `test_*dang_lam*.py` không
   khớp file nào. Tên file, hàm/lớp công khai
   (`HET_HAN`/`Muc`/`dat`/`cua_dia_ban`), trường `Muc` =
   cột bảng `dang_lam` (`ten`/`phien_ocr_id`/`phien`/`bang`/
   `ma_ho_so`/`ma_dong`/`luc`), khóa upsert và hành vi
   ghi/dọn dòng quá hạn giữ nguyên.
   Đợt 43 (22/12/2026): `trung_tam/tep_dia_ban.py` — định
   danh nội bộ sang tiếng Anh (`VN_TZ`, tham số `session`/
   `prefix`/`path`/`files`/`paths`/`user_id`/`job_id`/`at`,
   biến `query`/`result`/`row`/`file_id`/`current`/`before`);
   selector ánh xạ `tep_dia_ban` sang test `buoc_1`/
   `chia_gop` thay glob `test_*tep_dia_ban*.py` không khớp
   file nào. Tên file, hàm công khai parity Rust (`doc`/
   `mot`/`ghi`/`xoa`/`ten_xung_dot`/`ghi_ket_qua`), tham số
   `dia_ban_id`, cột/bảng `tep_dia_ban`, khóa kết quả
   (`them`/`thay`/`giu`/`xung_dot`) và tên xung đột giữ
   nguyên.
   Đợt 44 (22/12/2026): `trung_tam/theo_doi_thon.py` — định
   danh nội bộ sang tiếng Anh (`_modules`, thuộc tính
   `_by_sheet`/`_old_to_new`/`_cache`, tham số `mode`/
   `session`/`sheet`/`sheet3`/`name`, biến `step1`/`rows`/
   `sheets`/`old`/`villages`/`counts`/`unassigned`/`order`/
   `values`); glob `test_*theo_doi_thon*.py` đã khớp
   `test_so_theo_doi_thon.py` nên selector giữ nguyên. Tên
   file, hằng/hàm/lớp công khai parity Rust (`THEO`/
   `COT_TO`/`COT_TO3`/`chua_gan`/`PhanThon` và các phương
   thức), tham số `dia_ban_id`/`cap_xa`, cột bảng `thon`,
   giá trị `thon`/`thon_cu`, khóa kết quả (`ten`/`tong`/
   `gcn`/`don`/`thieu`) và hành vi chia nhóm giữ nguyên.
   Đợt 45 (22/12/2026): `trung_tam/cap_dia_ban.py` — định
   danh nội bộ sang tiếng Anh (`PROJECT_ROOT`, `_config`
   kèm chỗ gọi ở `tiep_nhan.py`, tham số `locality`/
   `session`, biến `path`/`config`/`address`); selector ánh
   xạ `cap_dia_ban` sang test `bao_cao`/`quan_tri_dia_ban`
   thay glob `test_*cap_dia_ban*.py` không khớp file nào.
   Tên file, hàm công khai parity Rust (`cap_xa`/
   `cap_xa_id`/`thon`/`thon_dau`), tham số `dia_ban_id`,
   cột `cau_hinh`/`ma`, khóa `dia_chi_2_cap`/`xa_moi` và
   chữ thôn/TDP trả về giữ nguyên.
   Đợt 46 (22/12/2026): `trung_tam/kiem_office.py` — định
   danh nội bộ sang tiếng Anh (`MAX_TOTAL_BYTES`/
   `MAX_ENTRY_BYTES`/`MAX_ENTRIES`, tham số `source`, biến
   `entries`/`total`/`entry`); selector ánh xạ
   `kiem_office` sang `tests/test_kiem_office.py` thay glob
   `tests/may_chu_trung_tam/test_*kiem_office*.py` không khớp
   file nào.
   Tên file, hàm công khai `kiem_office_zip`, các trần
   200 MB/100 MB/10.000 mục và câu lỗi giữ nguyên.
   Đợt 47 (22/12/2026): `trung_tam/nhat_ky.py` — định
   danh nội bộ sang tiếng Anh (`_VIEW_LOCK`/`_VIEW_INSERT`,
   tham số `session`/`actor`/`action`/`target`/`target_id`/
   `paper`/`record`/`columns`, biến `after`/`sql`); glob
   selector đã khớp test `nhat_ky_du`/`nhat_ky_trang`/
   `nhat_ky_xem`. Tên file, hàm công khai parity Rust
   (`anh`/`ghi`/`ghi_xem`), hằng `KHOA_XEM`/`CAU_XEM`,
   tham số khóa `truoc`/`sau`/`dia_ban_id`/`ma`, cột bảng
   `nhat_ky`, khóa JSON `giay`/`ma` và hành vi ghi nhật
   ký/gộp lượt xem theo giờ giữ nguyên.
   Đợt 48 (22/12/2026): `trung_tam/loi.py` — định
   danh nội bộ sang tiếng Anh (`PoolTimeout`, `logger`,
   `_CODE_ALPHABET`, `_is_drive_error`, handler
   `_api_error`/`_pool_timeout`/`_validation_error`/
   `_disconnect`/`_unexpected`, tham số `body`, biến
   `cause`/`fields`/`message`/`code`/`route_path`/
   `request_code`/`response`); selector ánh xạ `loi`
   sang test `bao_mat`/`ban_sao_may_quan_tri` thay glob
   `test_*loi*.py` chỉ khớp test tripod. Tên file, hằng
   mã lỗi công khai (`DU_LIEU_SAI`/`KHONG_CO`/
   `SAI_PHUONG_THUC`/`DU_LIEU_DOI`/`DA_CO`/
   `CHUA_DANG_NHAP`/`TOKEN_SAI`/`CHUA_DUOC_CAP`/
   `KHONG_DU_QUYEN`/`DA_CHUYEN_COOKIE`/`KHAC_NGUON`/
   `CAN_CAP_NHAT`/`CSDL_LOI`/`QUA_TAI`/
   `KHO_CHUA_TAI_DUOC`/`LOI_CHUONG_TRINH`/
   `THU_LAI_SAU_GIAY`), lớp/hàm công khai (`LoiApi`/
   `qua_tai`/`chua_tai_duoc`/`gan_bo_bat_loi`, thuộc
   tính `status`/`ma`/`loi`/`chi_tiet`, phương thức
   `than`), khóa JSON (`loi`/`ma`/`ma_loi`/`truong`/
   `thu_lai_sau`), giá trị mã lỗi, câu cho người dùng,
   header và hành vi bắt lỗi giữ nguyên.
   Đợt 49 (22/12/2026): `trung_tam/dau_tep.py` — định
   danh nội bộ sang tiếng Anh (tham số `name`/
   `disposition`, biến `ascii_name`/`char`); selector ánh
   xạ `dau_tep` sang test `dau_tai_ve` thay glob
   `test_*dau_tep*.py` không khớp file nào. Tên file, hàm
   công khai parity Rust `dau_ten_file`, định dạng header
   Content-Disposition RFC 5987 (`filename` ASCII dự
   phòng + `filename*` UTF-8), tên dự phòng `tai_ve` và
   hành vi bỏ dấu/nháy/gạch chéo ngược/ký tự điều khiển
   giữ nguyên.
   Đợt 55 (22/12/2026): `trung_tam/tai_len.py` — định
   danh nội bộ còn lại sang tiếng Anh (tham số
   `hau_to` → `suffix` kèm 2 chỗ gọi keyword, biến
   `f` → `stream`); selector glob `test_*tai_len*.py`
   đã khớp test riêng nên không cần ánh xạ. Tên file,
   hàm công khai `nhan`/`cac_khuc`/`than_tam`/`Form`,
   trần thân, tiền tố tệp tạm và mã/câu lỗi giữ nguyên.
   Đợt 51 (22/12/2026): `trung_tam/so_xlsx.py` — định
   danh nội bộ sang tiếng Anh (`MAX_PRINTED`/
   `STYLE_ATTRIBUTES`, `_cell_value`/`_xml_text`/
   `_style_reader`/`style_of`/`_cells`/
   `_sheet_attributes`/`_hyperlink_of` kèm chỗ gọi ở
   `tests/so_buoc/so_tep.py`, tham số `cell`/`value`/
   `workbook`/`sheet`/`first`/`second`, biến `cache`/
   `style`/`differences`/`first_book`/`second_book`/
   `first_cell`/`second_cell`); selector ánh xạ
   `so_xlsx` sang test `phu_rust` thay glob
   `test_*so_xlsx*.py` không khớp file nào. Tên file,
   hàm công khai `so`/`main`, khóa thuộc tính sheet,
   nhãn chỗ lệch và câu in giữ nguyên.
   Đợt 54 (22/12/2026): `trung_tam/phan_loai_phu.py` —
   định danh nội bộ sang tiếng Anh (`_TAB_COLUMNS`/
   `_TAB_WIDTHS`, `_text`/`_force_text`/`_header_columns`, tham số
   `data`/`inside`/`outside`/`records`, biến `found`/
   `records_found`/`header_row`/`columns`/`row`/`code`/
   `cell`/`column`/`new_value`/`status`/`buffer`); selector
   ánh xạ `phan_loai_phu` sang test `phan_loai_sheet`/
   `phu_rust` thay glob `test_*phan_loai_phu*.py` không
   khớp file nào. Tên file, hàm công khai `phu`/`main`,
   hằng công khai parity Rust (`COT_MA`/`COT_SUA`/
   `COT_HO_SO`/`TAB_QUY_CHU`/`TO_VANG`/`CHU_QUY_CHU`/
   `CO`/`KHONG_THAY`/`NGOAI`),
   khóa JSON vào (`can`/`ngoai`/`ho_so`), khóa kết quả
   (`o`/`thua`/`thieu`/`ho_so`), tên cột/tab và chữ
   trạng thái trên sheet giữ nguyên.
   Đợt 58 (22/12/2026): `trung_tam/ung_dung.py` — định
   danh nội bộ sang tiếng Anh (`ROUTERS`, tham số
   `config`, biến `module`); selector ánh xạ `ung_dung`
   sang test `bao_mat`/`cau_hinh` thay glob
   `test_*ung_dung*.py` không khớp file nào. Tên file,
   hàm công khai `tao_ung_dung`, thuộc tính
   `app.state.cau_hinh`/`engine`/`nha_may_phien`/`cong`/
   `kho_tep`/`drive_kho`/`nen`/`chuong_su_kien`/`so_do`,
   thứ tự router/middleware và hành vi dựng app giữ
   nguyên.
   Đợt 59 (22/12/2026): `trung_tam/anh_so.py` — định
   danh nội bộ sang tiếng Anh (`_compare_gt`/
   `_compare_cover`/`_compare_label`, tham số `session`/
   `params`/`worker`/`first`/`second`/`measures`/`days`,
   biến `page_id`/`open_job`/`logs`/`server`/`status`/
   `result`/`query`/`section`/`row`/`detail`); selector
   glob `test_*anh_so*.py` đã khớp test riêng nên không
   cần ánh xạ. Tên file, hằng/hàm công khai, khóa
   JSON/kết quả, cột CSDL, câu in và hành vi so/dọn
   việc giữ nguyên.
   Đợt 52 (22/12/2026): `trung_tam/sheet_tdp.py` — định
   danh nội bộ sang tiếng Anh (`DEFAULT_TDP_FILES` kèm mọi
   chỗ gọi ở `dong_bo_tdp.py`/`kiem_tra_sheet_tdp.py`/
   `scripts/dong_bo_trang_thai_don.py`/
   `scripts/kiem_tra_sheet_tdp.py`/test đồng bộ, biến
   `entry`); selector ánh xạ `sheet_tdp` sang test gốc
   `test_kiem_tra_sheet_tdp`/`test_dong_bo_trang_thai_don`
   thay glob `may_chu_trung_tam` không khớp file nào.
   Tên file, hàm công khai `sheet_drive`, khóa
   `drive_id`/`ten_file`/`tdp`/`url`, Drive ID, tên TDP và
   URL Google Sheets giữ nguyên.
   Đợt 53 (22/12/2026): `trung_tam/tai_len.py` — định
   danh nội bộ sang tiếng Anh (tham số `suffix` kèm chỗ
   gọi ở `routers/ra_soat_chia_gop.py` và test
   `test_bao_mat_1029_1033_1034.py`, biến `stream`, đã gộp ở đợt 55);
   selector ánh xạ `tai_len` sang test
   `bao_mat_1029_1033_1034` + `bao_mat` thay glob
   `test_*tai_len*.py` không khớp file nào. Tên file,
   hàm công khai `nhan`/`cac_khuc`/`than_tam`, lớp
   `Form`, trần thân, câu lỗi và hành vi nhận
   multipart/thân thô giữ nguyên.
   Đợt 64 (22/12/2026): `trung_tam/tho_doi_ten.py` — định
   danh nội bộ sang tiếng Anh (`PROJECT_ROOT`/
   `MAX_LOG_LINES`, tham số `edits`/`existing_names`/
   `core`/`directory`, dest argparse `command`/
   `directory`/`output`/`edits`/`parallel`/`reread`,
   biến `cleaned`/`kept`/`memory`/`log`/`plan`/`entries`/
   `stats`/`result`/`files`/`warning`/`results`/`state`);
   selector glob `test_*tho_doi_ten*.py` đã khớp test
   riêng nên không cần ánh xạ. Tên file, hàm công khai
   `sua_sach`/`trang_thai`/`main`/`_dt` (parity Rust/test
   dùng), cờ CLI, khóa JSON/kết quả, câu in và hành vi
   đọc/đổi tên/nhường Rust giữ nguyên.
   Đợt 61 (22/12/2026): `trung_tam/tripod.py` — định
   danh nội bộ sang tiếng Anh (`STEP_SECONDS`/
   `HEARTBEAT_SECONDS`/`COMMAND_TTL_SECONDS` kèm chỗ gọi
   ở `routers/tripod.py`, `_NOW`/`_COMMAND_OPEN`/
   `_CAPTURING`/`_READY`/`_CLEAR_COMMAND`, `_scope`/
   `_update`/`_insert`, tham số `session`/`locality_id`/
   `user_id`/`device`/`specs`/`device_id`/`command_id`/
   `session_factory`/`result`/`error`/`kind`/`target`/
   `label` kèm 2 chỗ gọi keyword `error=` ở router);
   selector ánh xạ `tripod` sang test `tripod` +
   `hai_tien_trinh` thay glob chỉ khớp test cửa Rust.
   Tên file, hàm công khai `bat`/`tat`/`vao_cho`/`nhip`/
   `hoi`/`lenh_cua`/`xong`/`xong_trong`/`tom_tat`/
   `ra_lenh`/`ket_qua`/`bo`, cột bảng `tripod`, khóa
   JSON và hạn chờ giữ nguyên.
   Đợt 60 (22/12/2026): `trung_tam/lich_su.py` — định
   danh nội bộ sang tiếng Anh (tham số `session`/`actor`
   trong `dat`/`dat_viec`/`voi_nguon`/`_restore_context`,
   mọi chỗ gọi truyền vị trí); selector glob
   `test_*lich_su*.py` đã khớp test riêng nên không cần
   ánh xạ. Tên file, hàm công khai `dat`/`dat_viec`/
   `voi_nguon`, hằng `NGUON`, tham số khóa `nguon`/
   `bo_them`/`user`, biến phiên CSDL `banin.*`, khóa
   ngữ cảnh và hành vi đặt/khôi phục ngữ cảnh lịch sử
   giữ nguyên.
   Đợt 57 (22/12/2026): `trung_tam/viec_ton.py` + bản
   Rust parity `tuyen/viec_ton.rs` — 4 hằng sang tiếng Anh
   (`INTAKE_BACKLOG_DAYS`/`MAX_MY_JOBS`/
   `BACKGROUND_JOB_TYPES`/`UNCONVERTED_STATUSES`) kèm chỗ
   dùng ở test; selector glob `test_*viec_ton*.py` đã khớp
   test riêng. Tên file, hàm công khai `tinh`, khóa JSON
   (`may_tho`/`viec`/`ton`…), giá trị 3 ngày/5 việc và
   hành vi đếm việc tồn giữ nguyên.
   Đợt 56 (22/12/2026): `trung_tam/goi_ma.py` — định
   danh nội bộ sang tiếng Anh (tham số `version_text`/
   `entries`/`root`/`file_path`/`hashes`/`text`/`archive`/
   `bin_names`/`source_zip`/`output_dir`/`kind`, biến
   `line`/`name`/`size`/`listing`/`match`/`listing_bytes`/
   `mismatch`/`infos`/`total_size`/`compressed_size`/
   `seen`/`key`/`files`/`version_bytes`/`python_stamp`/
   `label`/`rust_stamp`/`code_zip`/`python_zip`/
   `rust_zip`/`written`/`stack`/`target`/`new_info`/
   `source`/`target_stream`/`chunk`/`digest`/
   `description`/`kind_dir`/`part`); selector glob
   `test_*goi_ma*.py` đã khớp test riêng nên không cần
   ánh xạ. Tên file, hằng/hàm/lớp công khai (`DAU_*`/
   `TEN_*`/`THU_MUC_RUST`/`DONG_KE`/`PHAN`/`TRAN_GOI_*`/
   `LOAI`/`TEP`, `LoiGoi`/`loai_goi`/`ma_nguon`/
   `dau_python`/`dau_python_thu_muc`/`sha256_tep`/
   `ghi_ke_rust`/`doc_ke_rust`/`ke_rust`/`tach_goi`/
   `doc_goi`), khóa goi.json (`loai`/`ma_nguon`/
   `phien_ban_sha`/`tep`/`co`/`dau`/`chu_ky`), tên tệp
   ZIP tách, trần gói và câu lỗi giữ nguyên.
   Đợt 91 (22/12/2026): `trung_tam/routers/ra_soat_anh.py` —
   định danh nội bộ sang tiếng Anh (`IMAGE_CACHE_SECONDS`/
   `DEFAULT_SIZE`, `_store`/`_pages`, tham số `session`/
   `user`, biến `store`/`record`/`batch`/`pages`/
   `cell_source`/`cell_frame`/`review`/`result`/`index`/
   `page`/`error`/`width`/`height`/`positions`/`data`);
   selector ánh xạ `ra_soat_anh` sang test `ra_soat_anh` +
   `ho_so` (glob chỉ khớp test cửa Rust); chú thích parity
   Rust trỏ tên mới. Tên file, handler `trang_anh`/`anh`,
   đường dẫn, tham số truy vấn `trang`, khóa JSON
   (`trang`/`vi_tri`/`loi`…), mã/câu lỗi, header
   Cache-Control và hành vi ảnh trang giữ nguyên.
   Đợt 80 (22/12/2026): `trung_tam/routers/suc_khoe.py`
   — định danh nội bộ sang tiếng Anh (`VERSION_QUERY`,
   `_is_internal`, biến `last`/`session`/`version` kèm
   chỗ dùng ở test cửa Rust/test bảo mật và comment
   parity Rust); selector ánh xạ `routers/suc_khoe`
   sang test cửa Rust `suc_khoe` + test bảo mật gốc
   thay glob generic thiếu test gốc. Tên file, tuyến
   `/api/v1/suc-khoe`, handler `suc_khoe`, khóa JSON
   `ok`/`ban_csdl`, quy tắc nội bộ và câu lỗi giữ
   nguyên.
   Đợt 79 (22/12/2026): `trung_tam/bao_cao_drive.py` —
   định danh nội bộ sang tiếng Anh (`_locks_guard`/
   `_locks`/`_lock_for`, `_read_memory`/`_write_memory`/
   `_known_sheet`/`_find_sheet`/`_is_not_found`, tham số
   `drive`/`key`/`locality_id`/`sheet_id`/`mark`/
   `commune_name`/`sheet_name`/`version`/`store`/
   `send_mail` kèm chỗ gọi keyword ở ba router, biến
   `connection`/`known`/`query`/`content`/`data`/
   `uploaded`/`folder`/`digest`/`viewers`/`permission`/
   `permission_email`); selector glob
   `test_*bao_cao_drive*.py` đã khớp test riêng nên không
   cần ánh xạ. Tên file, hằng/hàm công khai parity Rust
   (`KHOA_*`/`MIME_*`/`EMAIL`/`NHO_GIAY`, `url`/
   `co_sheet`/`dong_bo_chung`/`dong_bo`/`nguoi_xem`/
   `them_nguoi_xem`/`bo_nguoi_xem`), khóa properties
   Drive, cột bảng `sheet_nho`, khóa JSON, tên khóa
   chung và hành vi đồng bộ/chia sẻ Sheet giữ nguyên.
   Đợt 75 (22/12/2026): `trung_tam/lich_bao_cao_ngay.py`
   — định danh nội bộ sang tiếng Anh
   (`RUST_COMMAND`/`RUST_TIMEOUT_SECONDS` kèm test
   parity, `_loop`, tham số `now`/`locality_id`, biến
   `slot`/`session`/`source`/`lines`/`result`/`binary`/
   `server_binary`/`completed`/`exit_code`/`output`/
   `error`/`done`/`line`/`entry`/`locality_ids`/
   `results`/`acquired`/`wait_seconds`); selector ánh
   xạ `lich_bao_cao_ngay` sang test parity Rust + tiến
   độ báo cáo ngày + lịch nền. Tên file, hàm công khai,
   hằng parity Rust (`GIO_CHAY`/`EMAIL`/`KHOA_LUOT`),
   tên khóa lượt, giờ chạy 23:00, câu log và hành vi
   lịch giữ nguyên.
   Đợt 99 (22/12/2026): `trung_tam/routers/nhap_don_phieu.py`
   — định danh nội bộ sang tiếng Anh
   (`MAX_CONCURRENT_READS`/`READ_WAIT_SECONDS`/
   `_READ_SEMAPHORE`, `_form_module`/`_render_form`/
   `_form_html`/`_ReadForm`/`_read_form`, tham số
   `payload`/`user`/`session`/`files`, biến `document`/
   `name`/`pdf_name`/`core`/`form`/`file_streams`/
   `result`/`error`); selector glob
   `test_*nhap_don_phieu*.py` đã khớp test riêng nên
   không cần ánh xạ. Tên file, route, tên handler
   `phieu`/`word`/`pdf`/`doc_phieu`, lớp thân `Phieu`
   với trường `ho_ten`/`so_trang`, trường multipart
   `tep`, khóa JSON, trần đọc đồng thời/chờ, câu lỗi
   và hành vi in/đọc phiếu giữ nguyên.
   Đợt 96 (22/12/2026): `trung_tam/routers/so_sach.py` —
   định danh nội bộ sang tiếng Anh (`_require_access`,
   tham số `session`/`user`/`locality_id`/`permission`/
   `payload`/`replay`, biến `done_list`/`source`/`store`/
   `handover`/`rows`/`reports`/`name`/`details`/`row`/
   `cached`/`code`/`entry`/`day`/`count`); selector glob
   `test_*so_sach*.py` đã khớp test riêng nên không cần
   ánh xạ. Tên file, tuyến/hàm endpoint, lớp/trường thân
   yêu cầu, tham số truy vấn `bao_cao`, khóa JSON, quyền
   xem/sửa, Idempotency-Key và hành vi hai sổ giữ nguyên.
   Đợt 95 (22/12/2026): `trung_tam/routers/goi_ma.py` —
   định danh nội bộ sang tiếng Anh (`_NOT_RELEASED`,
   tham số phụ thuộc `_user`, biến `package`/`bundle`/
   `metadata`/`result`/`key`/`part`/`entry`); selector
   ánh xạ `goi_ma` sang test `goi_ma`/`ban_tho`. Tên
   file, tuyến/handler, tham số đường dẫn `loai`/`ten`/
   `ban`, khóa JSON, header và câu lỗi giữ nguyên.
   Đợt 93 (22/12/2026): `trung_tam/routers/quan_tri_ban_do.py`
   — định danh nội bộ sang tiếng Anh (`CODE_QUERY`/
   `SET_COLOR_PATTERN`, `_require_locality`, tham số
   `session`/`user`/`payload`, biến `locality`/`job`/
   `sheet_number`); selector glob
   `test_*quan_tri_ban_do*.py` đã khớp test riêng nên
   không cần ánh xạ. Tên file, route, tên handler,
   lớp/trường thân gửi, tham số truy vấn `ma`/`da_thay`,
   khóa JSON, quyền quản trị, câu lỗi và hành vi quản
   trị bộ bản đồ giữ nguyên.
   Đợt 90 (22/12/2026): `trung_tam/routers/nhat_ky.py` —
   định danh nội bộ sang tiếng Anh (`_filters`/`Filters`,
   tham số phụ thuộc `filters`/`user`/`session`, biến
   `conditions`/`query`/`row`/`total`/`content`/
   `row_count`/`key`/`value`/`filename`); selector glob
   `test_*nhat_ky*.py` đã khớp test nhật ký riêng nên
   không cần ánh xạ. Tên file, tên handler, tham số truy
   vấn bộ lọc, khóa JSON, header no-store và hành vi
   nhật ký quản trị giữ nguyên.
   Đợt 88 (22/12/2026): `trung_tam/routers/quan_tri_xoa.py` — định
   danh nội bộ sang tiếng Anh (`DeleteRecordRequest`/
   `DeleteDeliveredImagesRequest`, `_require_locality`/
   `_after_delete`, tham số `payload`/`background`/`user`/
   `session`/`locality_id`/`deleted`, biến `code`/`open_job`/
   `counts`/`kept_note`/`store`/`summary`); selector ánh xạ
   `quan_tri_xoa` sang test `quan_tri_xoa` + `xoa_ho_so` (glob
   cũ chỉ khớp test cửa Rust). Tên file, tên handler
   `xoa_ho_so`/`xoa_anh_ban_giao`, đường dẫn, trường thân
   `ma`/`ly_do`/`thu`, khóa JSON, mã/câu lỗi và hành vi
   xóa/xem trước giữ nguyên.
   Đợt 85 (22/12/2026): `trung_tam/routers/ban_app.py` — định
   danh nội bộ sang tiếng Anh (`MANIFEST_NAME`/`MEDIA_TYPES`/
   `PLATFORM_RE`/`TEST_SUFFIX`, tham số `version`/`platform`,
   biến `root`/`directory`/`manifest`/`installer`/
   `candidates`/`channel_platform`/`release`/
   `published_platform`/`payload`); selector glob
   `test_*ban_app*.py` đã khớp test riêng nên không cần
   ánh xạ. Tên file, hàm/hằng công khai `so_ban`/`doc_ban`/
   `NEN_WINDOWS`/`NEN_ANDROID` (trang đầu dùng chung, parity
   Rust), tuyến/tham số `nen`/`ban`/`kenh`/`ten`, khóa
   ban.json (`ban`/`tep`/`chu_ky`/`ghi_chu`/`luc`/`co`/
   `sha256`), khóa trả về Tauri/Android và hành vi tự cập
   nhật giữ nguyên.
   Đợt 77 (22/12/2026): `trung_tam/routers/kiem_trung.py`
   — định danh nội bộ sang tiếng Anh (`_check`, tham số
   `session`/`user`/`locality_id`/`code`/`map_parcel`/
   `id_number`/`skip_form`/`skip_intake`/`body`, biến
   `keys`/`error`); selector glob `test_*kiem_trung*.py`
   đã khớp test kiểm trùng riêng nên không cần ánh xạ.
   Tên file, route GET/POST `kiem-trung`, tên handler
   `kiem_trung`/`kiem_trung_than`, lớp thân
   `HoiKiemTrung` cùng trường `ma`/`to_thua`/`cccd`/
   `bo_qua_don`/`bo_qua_tn`, tham số truy vấn/path,
   khóa JSON/kết quả, quyền xem và câu lỗi giữ nguyên.
   Đợt 76 (22/12/2026): `trung_tam/routers/doi_chieu_chu.py`
   — định danh nội bộ sang tiếng Anh (`NO_STORE_HEADERS`,
   `RowId`, `_require_locality`, tham số
   `session`/`actor`/`payload`/`replay`, biến `cached`);
   selector ánh xạ `doi_chieu_chu` sang test `chu_don`
   thay glob `test_*doi_chieu_chu*.py` không khớp file
   nào. Tên file, tuyến/hàm endpoint, trường `ids`,
   khóa JSON, quyền sửa, Idempotency-Key, header
   no-store và hành vi đối chiếu chủ giữ nguyên.
   Đợt 73 (22/12/2026): `trung_tam/vbdlis_cau_hinh.py` —
   định danh nội bộ sang tiếng Anh
   (`RECEIPT_NUMBER_MODES`/`OWNER_TYPES`/
   `RESIDENTIAL_LAND_USE_MODES`, validator `_real_date`
   với tham số `value`, tham số `locality` của
   `ra_cau_hinh`); selector glob
   `test_*vbdlis_cau_hinh*.py` đã khớp test riêng + test
   cửa Rust nên không cần ánh xạ. Tên file, lớp/trường
   Pydantic (`CauHinhVbdlis`/`NguonGoc`/`ThoiHan`/
   `SoBienNhan` và mọi trường), hằng mẫu `MAU_*`, hàm
   công khai `ra_cau_hinh`, khóa JSON/cột CSDL, giá trị
   enum và hành vi kiểm khuôn giữ nguyên.
   Đợt 72 (22/12/2026): `trung_tam/routers/su_kien.py` —
   định danh nội bộ sang tiếng Anh (`_POOL`/`_frame`/
   `_in_pool`/`_read_once`/`_Listener`/`wake`/`join`/
   `leave`/`_poll`/`_run`/`_open`, tham số
   `session_factory`/`token`/`cursor`/`bell`/`since`/
   `once`, biến `event`/`payload`/`listener`/`latest`/
   `usable`/`mark`/`ping_deadline`); selector ánh xạ
   `su_kien` sang test `dong_bo`/`cua_rust_su_kien` thay
   glob chỉ khớp test cửa Rust. Tên file, lớp/hàm công
   khai `Chuong`/`luong_su_kien`, hằng `LO`/`NHIP_GIAY`/
   `PING_GIAY`/`SO_LUONG` (parity Rust), tham số truy
   vấn `tu`/`mot_lan`, khóa JSON, sự kiện `het_phien`
   và hành vi luồng SSE giữ nguyên.
   Đợt 70 (22/12/2026): `trung_tam/routers/trang_dau.py` — định
   danh nội bộ sang tiếng Anh (`TEMPLATE`/`WEB_ITEM`/`_button`,
   tham số `platform`/`label`/`kind`/`css_class`, biến
   `release`/`version`/`redirect`/`has_web`/`web_button`);
   selector ánh xạ `trang_dau` sang test `ban_app` thay glob
   `test_*trang_dau*.py` không khớp file nào. Tên file, hàm công
   khai `trang_dau`, khóa placeholder HTML (`nut_web`/`dong_web`/
   `nut_windows`/`nut_android`), class CSS, đường dẫn tải, header
   bảo mật và nội dung trang giữ nguyên.
   Đợt 71 (22/12/2026): `trung_tam/routers/so_do.py` — định
   danh nội bộ sang tiếng Anh (`SQL_JOBS`,
   `_PG_STAT_BY_SORT`, `_pool_stats`, tham số
   `user`/`session`, biến `state`/`routes`/`waiting`/
   `oldest_wait_minutes`/`running`/`lease_expired`/
   `rows`/`error`/`code`/`reason`/`query`/`calls`/
   `total_ms`/`mean_ms`/`max_ms`/`row_count`); selector
   glob `test_*so_do*.py` đã khớp test riêng nên không
   cần ánh xạ. Tên file, route, tham số truy vấn
   `gioi_han`/`xep`, khóa JSON, hằng công khai
   `SQL_PG_STAT`/`CAU_CHUA_CAI`/`CAU_CHUA_NAP`/
   `CAU_KHONG_DOC`, câu báo và hành vi số đo/truy vấn
   chậm giữ nguyên.
   Đợt 69 (22/12/2026): `trung_tam/csdl.py` — định
   danh nội bộ sang tiếng Anh (`POOL_TIMEOUT_SECONDS`/
   `WARN_INTERVAL_SECONDS` kèm chỗ gọi ở test chặn cạn
   bể, `_lock`/`_active`/`_queue`/
   `_rejected_since_warn`/`_last_warn_at`/
   `total_rejected` kèm chỗ gọi ở `ung_dung.py`,
   `_warn`/`_release`, tham số `text`/`route`/`release`/
   `session`, biến `waiter`/`granted`/`release_box`/
   `now`/`rejected`/`active`/`waiting`); selector ánh xạ
   `csdl` sang test `chan_can_be`/`thoat_like` thay glob
   `test_*csdl*.py` không khớp file nào. Tên file, hàm/
   lớp công khai (`tao_engine`/`tao_nha_may`/
   `thoat_like`/`Cong`/`giu_cho`/`phien_csdl`/`PHIEN`/
   `nha`/`tra_cho`), thuộc tính `so_cho`/`cho_giay`,
   khóa `tra_cho` và khóa số đo `so_cho`/`dang_giu`/
   `dang_cho`/`tu_choi`, trần chờ bể/cảnh báo và hành
   vi cổng phiên giữ nguyên.
   Đợt 68 (22/12/2026): `trung_tam/routers/tim.py` — định
   danh nội bộ sang tiếng Anh (tham số `actor`/`session`,
   biến `query_text`); selector glob `test_*tim*.py` đã
   khớp test `tim`/`cua_rust_tim` nên không cần ánh xạ.
   Tên file, hàm route `tim`, đường dẫn, tham số API
   `id_`/`q`, quyền `xem`, mã/câu lỗi, khóa kết quả và
   hành vi tìm toàn cục giữ nguyên.
   Đợt 67 (22/12/2026): `trung_tam/routers/hoi_dap.py`
   — định danh nội bộ sang tiếng Anh (`_content`, tham
   số `user`, biến `guide`/`items`/`group_name`/
   `questions`/`question`/`answer`); selector glob
   `test_*hoi_dap*.py` đã khớp test riêng nên không cần
   ánh xạ. Tên file, route, tham số truy vấn `tim`,
   khóa JSON (`tim`/`mo_dau`/`so_cau`/`nhom`/`ten`/`cau`/
   `cau_hoi`/`tra_loi`/`muc`), hàm công khai của lõi
   hướng dẫn và nội dung Hỏi đáp giữ nguyên.
   Đợt 66 (22/12/2026): `trung_tam/dong_bo.py` — định
   danh nội bộ sang tiếng Anh (`_raise_conflict`, tham số
   `session`/`model`/`read_version`/`changes`/`to_json`/
   `actor`/`replay`/`status_code`/`body`/`kind`/`target`/
   `target_id`/`data`/`after_id`/`limit`, biến `current`/
   `result`/`existing`/`key`/`digest`/`query`/`permitted`);
   selector glob `test_*dong_bo*.py` đã khớp test riêng
   nên không cần ánh xạ. Tên file, hàm/hằng/lớp công khai,
   cột CSDL, khóa JSON, header Idempotency-Key và câu lỗi
   giữ nguyên.
   Đợt 100 (23/12/2026): `trung_tam/routers/quan_tri_nguoi.py`
   — định danh nội bộ sang tiếng Anh (`USER_COLUMNS`,
   `CreateUserRequest`/`UpdateUserRequest`/
   `SetPermissionRequest`, `_require_user`/
   `_require_locality`, `INSTALLER_REVOKE_MESSAGE`, tham số
   `actor`/`session`/`payload`, biến `permissions`/`user`/
   `locality`/`permission`/`changes`/`before`/`savepoint`/
   `query`/`device`); chỗ gọi ở test phiên điện thoại và
   comment parity Rust `tuyen_ghi/nguoi.rs` cập nhật theo;
   selector ánh xạ `quan_tri_nguoi` sang test
   `danh_tinh`/`ma_tran_phan_quyen`/`phien_dien_thoai` thay
   glob `test_*quan_tri_nguoi*.py` không khớp file nào. Tên
   file, tên handler, đường dẫn, tham số API
   `dia_ban`/`nguoi_dung_id`, trường thân yêu cầu, khóa
   JSON, mã/câu lỗi và hành vi quản trị người dùng/quyền/
   thiết bị giữ nguyên.
   Đợt 101 (23/12/2026): `trung_tam/giai_ma.py` — định
   danh nội bộ sang tiếng Anh (`ROOT`/`TIMEOUT_SECONDS`/
   `MEMORY_LIMIT_BYTES`/`MAX_CONCURRENT`/`WAIT_SECONDS`/
   `_SLOTS`/`TIMEOUT_CODE`/`MEMORY_CODE`/
   `TIMEOUT_MESSAGE`/`MEMORY_MESSAGE`/`BROKEN_MESSAGE`/
   `_KEPT_ENV_VARS`/`_SINGLE_THREAD_ENV`/`JOBS`,
   `_run_child`/`_first_page_pdf`/`_card_from_gt_pdf`/
   `_form_page_images`/`_windows_memory_limit`/
   `_child_main`/`Extended`, tham số `job`/`data`/
   `timeout`/`memory_limit`, biến `temp_dir`/`env`/
   `process`/`output`/`stderr_data`/`line`/`rest`/
   `header`/`sizes`/`blocks`/`result`/`images`/
   `kernel32`/`job_handle`/`info`/`result_stream`/
   `cause`); chỗ gọi ở `routers/nhap_don.py`, test giải
   mã/tải lên trước quyền (kể cả monkeypatch hằng) và
   docs máy chủ cập nhật theo; selector ánh xạ
   `giai_ma` sang `tests/test_giai_ma.py` +
   `test_tai_len_truoc_quyen` thay glob
   `test_*giai_ma*.py` ở `may_chu_trung_tam` không khớp
   file nào. Tên file, hàm/lớp công khai (`chay`/
   `trang_dau_pdf`/`the_tu_gt_pdf`/`anh_trang_phieu`/
   `QuaHan`/`QuaNang`/`Hong`), khóa việc tiến trình con,
   khóa JSON trả lời, mã/câu lỗi và hành vi giải mã
   PDF ngoài tiến trình giữ nguyên.
   Đợt 102 (23/12/2026): `trung_tam/doi_chieu_lech_tdp.py`
   — định danh nội bộ sang tiếng Anh (`DETAIL_SHEET`/
   `SOURCE_SHEETS`/`REQUIRED_SOURCE_SHEETS`/
   `COMPARE_COLUMNS`/`REQUIRED_COLUMN_TITLES`/`LIST_LIMIT`,
   `_cell`/`_read_sheet`/`_code_key`/`_listed_codes`, tham
   số `formula_ws`/`value_ws`/`row`/`column`/`name`/
   `errors`/`path`, biến `rows`/`cells`/`detail`/`source`/
   `mismatches`/`warnings`/`stats`); selector đã ánh xạ sẵn
   sang test đối chiếu + kiểm tra sheet TDP nên không đổi.
   Tên file, hàm công khai `doi_chieu`, tên sheet/cột TDP,
   khóa JSON báo cáo và hành vi đối chiếu khô giữ nguyên.
   Đợt 103 (24/12/2026): `trung_tam/quan_sat.py` — định
   danh nội bộ sang tiếng Anh (`logger`, `SCOPE_KEY`/
   `VALID_REQUEST_ID`/`MAX_SQL_LENGTH`/`KNOWN_METHODS`/
   `_SQL_LITERAL`/`REQUEST_ID`/`SNAPSHOT_ENV_VAR`/
   `SNAPSHOT_INTERVAL_SECONDS`, `_accept_request_id`/
   `_route_pattern`, `SoDo.snapshot_path`/`started_at`/
   `record`/`snapshot`/`_write_snapshot`, tham số
   `slow_ms`/`metrics`/`rejected_count`/`statement`,
   `_THRESHOLDS`/`_before_execute`/`_after_execute`); nơi
   gọi, test và comment parity Rust cập nhật theo,
   selector đã ánh xạ sẵn sang `test_quan_sat` nên không
   đổi. Tên file, lớp/hàm công khai (`SoDo`/
   `GanMaYeuCau`/`AnTruyVanTrongNhatKy`/`rut_gon`/
   `gan_truy_van_cham`), header, khóa scope, biến môi
   trường, khóa JSON số đo, câu nhật ký và hành vi giữ
   nguyên.
   Đợt 104 (24/12/2026): `trung_tam/ban_giao_drive.py` —
   định danh nội bộ sang tiếng Anh (`ROOT_NAME`/
   `LOCALITY_PROPERTY`/`REPORT_PROPERTY`/`PATH_PROPERTY`/
   `FOLDER_MIME`/`WORKERS`/`MAX_MISSING_KEPT`, `_path_key`/
   `_root_folder`/`_deliver_one`, tham số/biến `session`/
   `store`/`report`/`drive`/`items`/`existing`/`needed`/
   `waiting`/`missing`/`errors`); test bàn giao cập nhật
   hằng đã đổi tên, selector đã ánh xạ sẵn sang
   `test_ban_giao_drive` nên không đổi. Tên file, hàm công
   khai (`danh_sach`/`ra`/`dong_bo`/`url`, `CHO`/`XONG`), tên
   thư mục bàn giao, thuộc tính Drive, khóa JSON
   `kiem.drive`, câu in và hành vi chép Drive giữ nguyên.
   Đợt 105 (24/12/2026): `trung_tam/ho_so.py` — định danh
   nội bộ sang tiếng Anh (`_image_core`, tham số/biến
   `session`/`locality_id`/`session_code`/`summary`/`record`/
   `code`/`result`/`files`/`existing`/`counts`/`batch_dir`/
   `records`/`errors`/`seen`/`store`/`locality`/`row_record`/
   `same_record_rows`/`pages`/`entries`/`by_page`/`stored`);
   nơi gọi `_loi_anh` ở `day_len`/`don_phien`/
   `routers/ra_soat_anh` và test hồ sơ cập nhật theo, selector
   đã ánh xạ sẵn glob `test_*ho_so*.py` nên không đổi. Tên
   file, hàm công khai (`lay_phien_ocr`/`ap_ho_so`/
   `ghi_tom_tat`/`doc_json_phien`/`doc_thu_muc_ho_so`/
   `nhap_ho_so_phien`/`trang_dong`/`jpeg`), khóa JSON, chuỗi
   trả về `them`/`sua`/`khong_doi`, câu lỗi và hành vi nhập
   hồ sơ/trang ảnh giữ nguyên.
   Đợt 106 (25/12/2026): `trung_tam/tim.py` — định danh
   nội bộ sang tiếng Anh (`MAP`/`MODELS`/`TRACKING`/`INTAKE`,
   `_SHEET_PARCEL_RE`/`_PARCEL_JSONPATH`/`_COMBINING_MARKS`/
   `_GROUP_HANDLERS`, `_config`/`_name_conditions`/
   `_strip_spaces`/`_trim`/`_format_date`/`_join_parts`/
   `_normalize_number`/`_normalize_number_sql`/
   `_intake_group`/`_registration_group`/`_review_group`/
   `_tracking_group`, tham số/biến `session`/`locality_id`/
   `kind`/`params`/`query`/`word`/`words`/`column`/`rows`/
   `items`/`has_more`/`conditions`/`order`/`sheet`/`parcel`/
   `variables`/`groups`/`code`/`classes`/`normalized`/
   `strip_diacritics`/`tracker`/`label`); nơi gọi helper ở
   `kiem_trung.py` và test tìm cập nhật theo, selector ánh xạ
   `tim` sang test tìm + kiểm trùng. Tên file, hàm/hằng công
   khai (`tim`/`doan_kieu`/`bang_bo_dau`/`mau_tu`/
   `SO_MOI_NHOM`/`NHOM`/`TT_TIEP_NHAN`/`TT_DON`), khóa JSON
   (`kieu`/`nhom`/`ma`/`ds`/`con_nua`/`nhan`/`phu`…), mã
   nhóm/kiểu, nhãn trạng thái và hành vi tìm toàn cục giữ
   nguyên.
   Đợt 107 (25/12/2026): `trung_tam/lich_su_doc.py` — định
   danh nội bộ sang tiếng Anh (alias `MODELS`/`REVIEW`/
   `VN_TZ`, `HIDDEN_CELLS`/`APPLICATION_LABELS`/
   `APPLICATION_VALUE_LABELS`/`APPLICATION_FIELD_LABELS`/
   `VISIBLE_FORM_BRANCHES`/`DATE_RE`/`DATETIME_RE`/
   `_HAS_VISIBLE_CELL_SQL`/`_EDITED_CELLS_SQL`, `_text`/
   `_application_text`/`_leaves`/`_application_field_name`/
   `_application_leaves`/`_application_cells`/
   `_person_name`/`_timestamp`, tham số/biến `session`/
   `conditions`/`before_id`/`limit`/`query`/`ocr_session`/
   `table`/`record_code`/`row_code`/`scope`/`before`/
   `after`/`old`/`new`/`replaced`/`column`/`columns`/
   `formatter`/`path`/`pairs`/`parts`/`snapshot`/`result`/
   `root`/`name`/`full_name`/`moment`/`batches`/`batch`/
   `entry`/`device_name`/`has_more`/`still_present`/
   `latest_ids`/`status`/`note`/`review_module`/
   `aliased_row`); test lịch sử API cập nhật `limit=`,
   selector ánh xạ `lich_su_doc` sang test lịch sử API
   (glob `test_*lich_su_doc*.py` không khớp file nào). Tên
   file, hàm/hằng công khai (`cot_ra_soat`/`hien_o`/
   `cac_o`/`cac_luot`/`dieu_kien_ra_soat`/`o_da_sua`/
   `dong_da_xoa`/`gia_tri_tho`/`bang_nhau`/`o_cua_lan`/
   `phan_dong`, `SO_DONG_TRANG`/`CHU_TOI_DA`/
   `DONG_DA_XOA_TOI_DA`/`BANG_CUA`/`TEN_RA_SOAT`), khóa
   JSON (`luot`/`truoc_id`/`cot`/`ten`/`cu`/`moi`…), tên
   cột/bảng CSDL, tham số SQL (`:an`/`:po`/`:bang`/`:cot`)
   và hành vi đọc lịch sử từng ô giữ nguyên.
   Đợt 108 (25/12/2026): `trung_tam/kho_tep.py` — định
   danh nội bộ sang tiếng Anh (`CHUNK_SIZE`/`CRC_DIR_NAME`,
   `_crc_path`/`_drive_client`/`_download`/
   `_thread_local`/`drive_client`, tham số/biến `path`/
   `root`/`content`/`source`/`chunks`/`hasher`/`size`/
   `chunk`/`stream`/`crc`/`crc_path`/`marker_path`/
   `temp_path`/`temp_dir`/`destination`/
   `already_present`/`error`); selector ánh xạ `kho_tep`
   sang test kho Drive + gói ZIP (glob
   `test_*kho_tep*.py` không khớp file nào), thêm ca khóa
   trong `tests/test_chon_test_nhanh.py`. Tên file, lớp/
   hàm/hằng công khai (`KhoTep`/`KhongCoTep`/
   `KhongTaiDuocTep`/`bam_file`, `dau`/`id_drive`/
   `giu_cho_ban_sao`/`da_keo`/`crc32_da_luu`/`crc32`/
   `ghi_dau`/`duong`/`co`/`nhap`/`nhan`/`mo`,
   `THU_MUC_DAU`/`THU_MUC_BAN_SAO`/`CHAM_LAI_GIAY`/
   `CAU_CHUA_TAI_DUOC`, thuộc tính `goc`/`drive`), tên
   thư mục dấu (`.drive`/`.crc`/`.ban_sao`), hậu tố tạm
   `.tam`, tiền tố `.tai_`, câu lỗi và hành vi kho tệp
   giữ nguyên.
   Đợt 109 (25/12/2026): `trung_tam/buoc_2.py` — định
   danh nội bộ sang tiếng Anh (alias `MODELS`/`BOOKS`/
   `LOCALITY_FILES`/`TRACKING`/`JOBS`,
   `SCRIPT_TIMEOUT_SECONDS`/`MAX_CONFLICT_ROWS_KEPT`/
   `logger`, `_build_workspace`, tham số/biến `batch`/
   `session`/`creator_id`/`locality_id`/`waiting`/`store`/
   `root`/`locality`/`config`/`file_entry`/`stored_path`/
   `dirs`/`source`/`tracker_path`/`locality_code`/
   `command`/`process`/`error`/`tracker`/`result`/
   `workbook`/`row`/`value`/`session_factory`/`job_id`/
   `claim`/`run_step`/`temp_dir`/`job`/`tracker_before`/
   `exit_code`/`clean_log`/`conflicts`/`summary`/
   `message`/`error_log`); test Bước 2 cập nhật hằng
   `MAX_CONFLICT_ROWS_KEPT`, selector glob
   `test_*buoc_2*.py` đã khớp test riêng nên không đổi.
   Tên file, hàm/hằng công khai (`LOAI_VIEC`/
   `duong_nguon`/`xep`/`chay_buoc_2`/`doc_xung_dot`/
   `lam`), khóa JSON/tham số việc (`dot`/`buoc_2`/
   `so_theo_doi`/`so_moi`/`xung_dot`/`tong`/
   `khong_con_trong_nguon`/`cot`/`dong`/`nhat_ky`…),
   tên cột/bảng CSDL, đường dẫn cây tệp
   (`dot/<phiên>/phan_loai/…`), biến môi trường, câu
   lỗi/nhật ký và hành vi Bước 2 giữ nguyên.
   Đợt 111 (25/12/2026): `trung_tam/viec_ton.py` — 8
   alias import nội bộ sang tiếng Anh (`RUNNER`/
   `WORKER`/`MODELS`/`REVIEW`/`BACKGROUND`/`INTAKE`/
   `JOBS`/`SHEET_JOB_TYPE`; hằng/tham số/biến cục bộ
   đã tiếng Anh từ trước); test việc tồn cập nhật
   `viec_ton.WORKER`, selector glob
   `test_*viec_ton*.py` đã khớp test riêng nên không
   đổi. Tên file, hàm/hằng công khai (`tinh`,
   `INTAKE_BACKLOG_DAYS`/`BACKGROUND_JOB_TYPES`/
   `MAX_MY_JOBS`/`UNCONVERTED_STATUSES`), khóa JSON
   thanh bên (`may_tho`/`viec`/`ton`…), tên cột/bảng
   CSDL, câu tiếng Việt và hành vi đếm việc tồn giữ
   nguyên.
   Đợt 113 (25/12/2026): `trung_tam/__main__.py` —
   định danh nội bộ sang tiếng Anh
   (`GRACEFUL_SHUTDOWN_SECONDS`, alias
   `daily_report_schedule`/`classification_sheet`/
   `tracking_sheet`/`HideQueryInLog`/
   `HideTicketInLog`/`create_app`, biến
   `parser`/`args`, `dest='host'`/`'port'` ghim
   metavar `DIA_CHI`/`CONG`); test nền/quan sát cập
   nhật alias, selector ánh xạ `__main__` sang test
   `nen`/`quan_sat` thay glob `test_*__main__*.py`
   không khớp file nào, kèm ca khóa trong
   `tests/test_chon_test_nhanh.py`. Tên file, hàm
   `main`, cờ CLI `--dia-chi`/`--cong` + mặc định
   `127.0.0.1`/`8600`, `--help` từng byte, tên công
   khai của mô-đun được import (`tao_ung_dung`/
   `bat_dau`/`AnTruyVanTrongNhatKy`/
   `AnVeTrongNhatKy`), hạn dừng 5 giây, ba luồng
   nền và hành vi giữ nguyên.
   Đợt 114 (25/12/2026):
   `trung_tam/trien_khai/thu_rust.py` — định danh
   nội bộ sang tiếng Anh (`PROJECT_ROOT`,
   `OWNER_ASSIGNMENTS`, alias
   `CLASSIFICATION_OVERLAY`/`xlsx_compare`, biến
   `program`/`workbook`/`sheet_name`/`sheet`/
   `buffer`/`python_output`/`expected_result`/
   `temp_dir`/`input_path`/`assignments_path`/
   `output_path`/`result`/`error`/`differences`);
   selector ánh xạ `thu_rust` sang test phủ Rust
   (glob `test_*thu_rust*.py` không khớp file nào),
   kèm ca khóa trong `tests/test_chon_test_nhanh.py`.
   Tên file, hàm `main`, khóa JSON quy chủ
   (`can`/`ngoai`/`ho_so`), tên sheet/cột, tên file
   tạm (`vao.xlsx`/`qc.json`/`ra.xlsx`), tiền tố thư
   mục tạm, câu in ra, mã thoát và hành vi so từng
   ô với bản Python giữ nguyên.
   Đợt 115 (25/12/2026):
   `trung_tam/trien_khai/dang_nhap_drive.py` — định
   danh nội bộ sang tiếng Anh (`PROJECT_ROOT`/`SCOPES`/
   `TOKEN_DESTINATION`/`WRITE_COMMAND`, alias
   `config`/`store_auth`/`rust_command`, biến
   `response`/`store_credentials`/`exit_code`/`parser`/
   `args`/`store_gmail`/`credentials`/`payload`, dest
   CLI `host`/`key`/`other_account` ghim metavar
   `may`/`KHOA`); test vận hành cập nhật
   `WRITE_COMMAND`/`TOKEN_DESTINATION`, selector ánh
   xạ riêng file này sang parity Rust + so Gmail kho
   ở gốc `tests/` và test vận hành (glob generic
   `may_chu_trung_tam/test_*dang_nhap_drive*.py` không
   khớp file nào), kèm ca khóa trong
   `tests/test_chon_test_nhanh.py`. Tên file, hàm
   `main`/`gmail_kho`/`chay_rust`, cờ CLI
   `--khoa`/`--client`/`--tai-khoan-khac` + `--help`
   từng byte, phạm vi OAuth, đường token đích, lệnh
   ssh ghi token (root:banin 640), câu in/dừng, mã
   thoát và hành vi so Gmail kho giữ nguyên.
   Đợt 116 (25/12/2026):
   `trung_tam/trien_khai/phat_hanh_android.py` —
   định danh nội bộ sang tiếng Anh
   (`PROJECT_ROOT`/`BUILT_APK`/`PLATFORM`, alias
   `SERVER_PORT`/`run`/`run_rust`/
   `upload_release`, tham số/biến `version`/
   `notes`/`released_at`/`response_text`/
   `release_manifest`/`payload`/`hasher`/
   `staged_apk`/`release_name`, dest CLI
   `host`/`key`/`notes`/`skip_build` ghim metavar
   `may`/`KHOA`/`GHI_CHU`); selector ánh xạ riêng
   file này sang `test_ban_app` + parity
   `test_trien_khai_lenh_rust` (glob generic
   `test_*phat_hanh_android*.py` không khớp file
   nào), kèm ca khóa trong
   `tests/test_chon_test_nhanh.py`. Tên file, hàm
   `main`/`so_ban`/`dung`/`tao_ban_json`/
   `dang_phat_dung`, cờ CLI
   `--khoa`/`--ghi-chu`/`--khong-dung`/`--apk` +
   `--help` từng byte, khóa `ban.json`
   (`ban`/`tep`/`sha256`/`co`/`ghi_chu`/`luc`),
   nền `android-apk`, tên APK
   `BaNinQuet_<bản>.apk`, câu in/dừng, mã thoát
   và hành vi dựng/chép/hỏi lại máy chủ giữ
   nguyên.
   Đợt 117 (25/12/2026):
   `trung_tam/trien_khai/phat_hanh_goi.py` —
   định danh nội bộ sang tiếng Anh
   (`PROJECT_ROOT`/`TAURI_APP_DIR`/
   `SERVER_PACKAGE_DIR`/`SERVER_TEMP_DIR`/
   `SERVER_PORT`, hàm `run`/`run_rust`/
   `default_signing_key`/`sign_file`, tham
   số/biến `manifest`/`signatures`/`notes`/
   `released_at`/`payload`/`part`/`binary`/
   `exit_code`/`parser`/`args`/`temp_dir`/
   `file_names`/`package_type`/
   `server_target_dir`/`install_prefix`/
   `keep_filter`/`commands`/`response_text`,
   dest CLI `host`/`package`/`key`/`notes`/
   `signing_key`/`package_type` ghim metavar
   `may`/`goi`/`KHOA`/`GHI_CHU`/`KHOA_KY`/
   `LOAI`); selector ánh xạ riêng file này
   sang `test_goi_ma` + parity
   `test_phat_hanh_goi_rust` (glob generic chỉ
   khớp parity, sót `test_goi_ma`), kèm ca
   khóa trong `tests/test_chon_test_nhanh.py`.
   Tên file, hàm `main`/`phan_cua`/
   `tao_goi_json`, cờ CLI `--khoa`/`--ghi-chu`/
   `--khoa-ky`/`--loai` + `--help` từng byte,
   khóa `goi.json` (`loai`/`ma_nguon`/`ma`/
   `python`/`rust`/`tep`/`co`/`chu_ky`/
   `ghi_chu`/`luc`), đường máy chủ
   `/var/lib/banin/goi_ma`, thư mục tạm
   `/tmp/banin-goi-ma`, chuỗi lệnh ssh/scp/
   install/find/curl, câu in/dừng, mã thoát và
   hành vi tách/ký/chép/hỏi lại máy chủ giữ
   nguyên.
   Đợt 118 (26/12/2026):
   `trung_tam/chu_don.py` — định danh nội bộ
   sang tiếng Anh (`MAP`/`OWNER_COLUMN`/
   `PARCEL_CODE_KEY`/`NO_STEP1_MESSAGE`, hàm
   `_core`/`_compact`/`_code_of`/`_write`/
   `_hash`/`_KeptSet`/`_pick`, tham số/biến
   `session`/`locality_id`/`actor`/`form`/
   `forms`/`rows`/`data`/`body`/`pairs`/
   `phone_form`/`previous`/`parcels`/`result`/
   `name`/`computed`/`updated`/`view`/`key`/
   `digest`/`query`/`form_rows`/`kept`/`hidden`/
   `counts`/`wanted`/`picked`/
   `names_by_parcel`/`conflicts`/`write_rows`,
   alias `clean` cho `nhap_don_form.sach`).
   Tên file, hàm công khai `thua_cua`/
   `dem_ngoai_ds`/`dien_chu` (kèm kwarg `xoa`)/
   `bang`/`ra_bang`/`dung_ten_don`/
   `giu_nguyen`, khóa dict (`to`/`thua`/`than`/
   `dien`/`tra`/`lech`/`dong`/`dem`/`da_giu`/
   `so_thua`/`so_dong`/`bo_qua`), cột/bảng CSDL
   (`bam`, `doi_chieu_giu`), câu lỗi và hành vi
   giữ nguyên; selector glob
   `test_*chu_don*.py` đã khớp sẵn.
   Đợt 119 (26/12/2026):
   `trung_tam/don_phien.py` — định danh nội bộ
   sang tiếng Anh (`MAIN_TABLE`, hàm `_core`,
   alias `SYNC`/`RECORDS`/`SCAN_RECORDS`/
   `MODELS`/`REVIEW`/`BACKGROUND_BOOK`/
   `TRACKING`/`INTAKE`/`WORKER`/`REGISTRATION`/
   `FORM_SESSION`/`STEP4`, tham số/biến
   `session`/`ocr_session`/`form_kind`/`data`/
   `code_key`/`locality_id`/`code`/`village`/
   `store`/`actor`/`locality`/`form_record`/
   `id_card`/`commune_code`/`session_code`/
   `unit_name`/`unit_label`/`form_files`/
   `sha_by_id`/`temp_dir`/`source_dir`/
   `folder_name`/`record_dir`/`tracking_path`/
   `parcel_keys`/`has_tracking`/`record`/
   `result`/`record_files`/`record_counts`/
   `now`/`run_info`/`old_manifest`/
   `old_summary`/`source_name`/`manifest`/
   `all_entries`/`all_groups`/`summary`/
   `table_path`/`table_rows`/`table_names`/
   `applied`/`size_by_id`/`scan_result`).
   Tên file, hàm công khai `khoa_thua`/
   `so_dong_lon_nhat`/`cac_bang_ghi`/
   `kiem_truoc`/`ghi_phien`, khóa dict
   (`phien`/`so_dong`/`bang`/`tep`/`ten`/
   `nguon`/`ho_so`/`don_vi`/`ma_xa`/`thon`…),
   thuộc tính/kwarg gọi ra ngoài, câu lỗi và
   hành vi giữ nguyên; selector thêm ánh xạ
   `don_phien` → test `nhap_don` (glob
   `test_*don_phien*.py` không khớp file nào)
   kèm ca khóa trong
   `tests/test_chon_test_nhanh.py`.
   Đợt 120 (26/12/2026):
   `trung_tam/ho_so_quet.py` — định danh nội bộ
   sang tiếng Anh (`RECORD_SUFFIXES`, alias
   `MODELS`/`BOOKS`/`chunks`, tham số/biến
   `path`/`session`/`size`/`locality_id`/`kind`/
   `unit`/`files`/`user_id`/`remove_others`/
   `removed`/`added`/`store`/`text`/`parts`/
   `file_id`/`row`/`counts`/`entry`/`current`/
   `result`/`seen`/`remove_ids`/`sha_by_id`/
   `delete_ids`/`errors`/`skipped`/
   `total_actual`/`archive`/`entries`/`roots`/
   `strip_root`/`index`/`name`/`handle`/
   `temp_path`/`entry_size`/`digest`/`too_big`/
   `source`/`chunk`/`reason`/`rest_name`).
   Tên file, hàm công khai `chuan_duong`/
   `tep_id`/`doc`/`cac_don_vi`/`ghi`/`ap_doi`/
   `giai_nen_zip`, hằng công khai
   `CO_ZIP_TOI_DA`/`CO_TEP_TRONG_ZIP`/
   `CO_TONG_TRONG_ZIP` (nơi gọi + monkeypatch
   test), khóa dict (`loai`/`don_vi`/`so_tep`/
   `so_ho_so`/`them`/`thay`/`giu`/`bo`/
   `giu_cua_nguoi_khac`/`loi`/`tep`/`ten`/
   `ly_do`), thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector đã
   có ánh xạ `ho_so_quet.py` → test trần ZIP +
   test cửa Rust ZIP kèm ca khóa sẵn.
   Đợt 121 (26/12/2026):
   `trung_tam/viec.py` — định danh nội bộ sang
   tiếng Anh (alias `MODELS`, hàm nội bộ
   `_iso_time`, tham số/biến `session`/`job`/
   `creator_id`/`device_id`/`job_id`/`claim`/
   `savepoint`/`existing`/`jobs`/`target_device`/
   `target_owner`/`filters`/`expired`/`due`/
   `files`/`changed`/`value`/`kind`). Tên file,
   hàm công khai `nen_qua_hang`/`ra_viec`/`tao`/
   `tra_qua_han`/`nhan`/`tep_viec_anh`/`gia_han`/
   `xong`/`bao_loi`/`tra_lai`/`huy` và `_phat`/
   `_dang_giu` (nơi gọi ngoài module), hằng công
   khai `SO_LAN_TOI_DA`/`GIAY_THUE_MAC_DINH`/
   `DANG_MO`/`MAT_VIEC`/`DA_KET_THUC`/`CHI_MAY_CHU`/
   `TRA_SAU_GIAY`/`CAU_VE_HANG`/`CAU_DUNG`/
   `NEN_HANG_VIEC`/`LOAI_ANH`/`LOAI_ANH_MAY_THO`,
   tham số gọi bằng kwarg (`tham_so`/
   `phien_ocr_id`/`khoa_trung`/`khong_truoc`/
   `dia_ban_id`/`giay_thue`/`nguoi_dung_id`/
   `tien_do`/`thong_bao`/`ket_qua`/`cau`/
   `thu_lai`/`sau_giay`/`cac_loai`/`loai`), khóa
   dict của `ra_viec`, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi và hành vi giữ nguyên; selector
   đã có ánh xạ `viec` → test `viec` + `cua_rust`.
   Đợt 122 (26/12/2026):
   `trung_tam/lam_viec.py` — định danh nội bộ
   sang tiếng Anh (alias `INTAKE`/`MODELS`/
   `DAILY_REPORT`, hằng `SCAN_SECONDS`,
   `logger`, hàm nội bộ `_raise_stop`/
   `_return_to_queue`, tham số/biến
   `session_factory`/`store`/`job_id`/`claim`/
   `kind`/`run_step`/`claimed`/`result`/
   `session`/`job`/`changed`/`last_scan`/
   `idle_seconds`/`config`/`parser`/`args`/
   `held`/`short_lane`, thuộc tính nội bộ
   `_command`/`_stop_event`/`_lock`/`_watch`).
   Tên file, hàm/lớp công khai `Dung`/
   `dat_tin_hieu`/`lam_mot_viec`/`lam_da_nhan`/
   `quet`/`vong`/`LanNgan`/`main`, hằng
   `CAC_LOAI`/`LAN_DAI`/`LAN_NGAN`/
   `NGHI_MO_LAI`, alias `V` (test monkeypatch
   `lam_viec.V.tra_qua_han`), tham số kwarg
   (`cac_loai`/`mot_lan`/`lenh`/`cho_giay`),
   thuộc tính `con`/`thoi`, cờ CLI
   `--mot-lan`/`--nghi`/`--chi-viec-ngan`/
   `--viec`/`--lan`, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi/nhật ký và hành vi giữ
   nguyên; selector glob `test_*lam_viec*.py`
   khớp test làn việc + parity Rust.
   Đợt 123 (26/12/2026):
   `trung_tam/phan_loai_sheet.py` — định danh
   nội bộ sang tiếng Anh (alias `MAP`/
   `DAILY_REPORT_DRIVE`/`MODELS`/
   `LOCALITY_FILES`/`TRACKING`/`DRIVE_STORE`,
   hằng `OVERLAY_VERSION`/
   `SYNC_INTERVAL_SECONDS`/
   `OVERLAY_TIMEOUT_SECONDS`/
   `RUST_TIMEOUT_SECONDS`/`PROJECT_ROOT`/
   `OPENED_WITHIN_DAYS`, `logger`, `_cache`/
   `_lock`, hàm nội bộ `latest_batches`/
   `batch_tdp`/`owner_overrides`/
   `dossier_records`/`fingerprint`/
   `_cached_overlay`/`batches_to_sync`/
   `run_rust`/`_loop`/`compact`/`build`/
   `run_overlay`, tham số/biến `batch`/
   `session`/`locality_id`/`locality_name`/
   `base_name`/`config`/`uploaded`/`edited`/
   `inside`/`outside`/`parcel_code`/
   `row_values`/`tracker`/`records`/`store`/
   `command`/`timeout`/`rust_binary`/
   `result`/`error`/`overlay`/`locality`/
   `drive`/`timestamp`/`batches`/`results`).
   Tên file, hàm công khai `khoa`/`ten`/
   `duong`/`ban_phu`/`dong_bo`/`da_mo`/
   `chay_mot_luot`/`luot`/`bat_dau`, `_phu`
   (test gọi) và hằng `PHU_RUST` (test
   monkeypatch), khóa JSON `can`/`ngoai`/
   `ho_so`, thuộc tính/kwarg gọi ra ngoài
   (`ngoai=`/`lenh=`/`phien=`), câu
   lỗi/nhật ký và hành vi giữ nguyên;
   selector glob `test_*phan_loai_sheet*.py`
   khớp test riêng.
   Đợt 124 (26/12/2026):
   `trung_tam/chia_gop.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/`REVIEW`/
   `BOOKS`/`LOCALITY_FILES`, hằng
   `UNREADABLE_MESSAGE`, hàm nội bộ
   `_store_content`/`_as_xlsx`, tham số/biến
   `session`/`store`/`actor`/`ocr_session`/
   `split_id`/`table`/`assignments`/`records`/
   `parts`/`now`/`existing_ids`/`suffix`/
   `temp_dir`/`original_path`/`row_counts`/
   `existing_dossiers`/`people`/`result`/
   `directory`/`merged`/`merged_at`/`person`/
   `locality`/`part_name`/`config`/`paths`/
   `prefix`/`header`/`table_path`/`entries`/
   `missing`/`dossiers`/`dossier`/`files`/
   `data`/`path`/`query`/`rows`/`splits`).
   Tên file, hàm công khai `loi`/`thu_muc`/
   `cac_lan_chia`/`chia`/`danh_dau_da_gop`/
   `ke_hoach_zip`/`doc_bang_tra_ve`/`doc_goc`/
   `dong_hien_tai`/`ung_vien_goc` và `_bay_gio`
   (router `ra_soat_chia_gop` gọi), tham số
   kwarg `khoa=`, khóa JSON chia.json/đầu chia
   (`id`/`phien`/`luc`/`bang`/`nguoi`/`ten`/
   `ma`/`so_dong`/`zip`/`thieu_ho_so`/`gop`/
   `_goc`/`khoa`/`nhan`), thuộc tính/kwarg gọi
   ra ngoài (`dot_dir=`/`full=`), câu lỗi và
   hành vi giữ nguyên; selector glob
   `test_*chia_gop*.py` khớp test chia/gộp.
   Đợt 125 (26/12/2026):
   `trung_tam/ra_soat.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/`SYNC`/
   `AUDIT_LOG`, hằng `PROJECT_ROOT`/
   `MACHINE_COLUMNS`, hàm nội bộ `_sort_key`,
   tham số/biến `session`/`record`/`row`/
   `table`/`locality`/`ocr_session`/
   `session_code`/`table_name`/`values`/
   `counts`/`existing`/`existing_codes`/
   `duplicates`/`missing`/`machine`/
   `same_dossier`/`dossier_code`/`row_code`/
   `summary`/`now`). Tên file, hàm công khai
   `loi`/`ma_hoa`/`giai_ma`/`dong_ra_json`/
   `dong_tu_json`/`gia_tri_tu_dong`/
   `may_tu_dong`/`dong_tu_ban_ghi`/`ra_dong`/
   `anh`/`doc_bang`/`cung_ho_so`/
   `ma_dong_tay`/`cac_bang`/`dia_chi_thon`/
   `nhap_bang`, hằng `KHONG_COT`/
   `REL_THEM_TAY` (module khác dùng), tham số
   kwarg `khoa=`/`ghi_de=`, khóa JSON dòng
   bảng/bản ghi/nhật ký (`_id`/`_ma_ho_so`/
   `_trang_thai`/`_khong_cot`/`ngay`/`ten`/
   `tong`/`da`/`loai`/`chua`/`them`/`sua`/
   `xoa`…), thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   glob `test_*ra_soat*.py` khớp test rà soát.
   Đợt 126 (26/12/2026):
   `trung_tam/so_theo_doi_sheet.py` — định
   danh nội bộ sang tiếng Anh (alias
   `MODELS`/`TRACKING`/`VILLAGE_TRACKING`/
   `DAILY_REPORT_DRIVE`/`LOCALITY_LEVEL`/
   `BOOKS`/`DRIVE_STORE`/
   `BACKGROUND_SCHEDULE`/`EXCEL_IO`, hàm nội
   bộ `_number_cell`/`_sort_key`/`_tab_name`,
   tham số/biến `session`/`locality`/
   `drive`/`now`/`rows`/`missing_rows`/
   `by_village`/`by_tab`/`whole_commune`/
   `village_split`/`village_word`).
   Tên file, hàm công khai `ten`/`dau`/
   `co_so`/`dung_xlsx`/`dong_bo`/
   `dong_bo_neu_co`/`chay_mot_luot`/
   `chay_rust`/`luot`/`bat_dau`/`_vong`
   (test gọi trực tiếp), hằng
   `KHOA_DIA_BAN`/`PHIEN_BAN`/`CHU_KY`/
   `TAB_TONG`/`COT_TONG`/`COT_THUA`/
   `COT_SO`/`RONG`, khóa dict `ten`/`tong`/
   `gcn`/`don`/`thieu`, thuộc tính/kwarg gọi
   ra ngoài, chữ trên Sheet và hành vi giữ
   nguyên; selector khớp
   `test_*so_theo_doi_thon*.py` (test sổ theo
   dõi theo thôn).
   Đợt 127 (26/12/2026):
   `trung_tam/so_nen.py` — định danh nội bộ
   sang tiếng Anh (alias `STEP_RUNNER`/`SYNC`/
   `HISTORY`/`AUDIT_LOG`/`MODELS`/`REVIEW`/
   `BOOKS`/`TRACKING`/`JOBS`, hằng
   `BATCH_SECONDS`/`BATCH_MAX_SECONDS`/
   `SCRIPT_TIMEOUT`, `logger`, hàm nội bộ
   `_after`/`_latest_job`/`_read_summary`/
   `_vn_time`/`_file_round`/
   `_locality_config`/`_direct_round`,
   tham số/biến `session`/`ocr_session`/
   `table`/`actor`/`job`/`root`/`locality`/
   `summary`/`clean_log`/`apply`/`compute`/
   `session_factory`/`store`/`job_id`/
   `claim`/`run_step`…). Tên file, hàm công
   khai `khoa`/`bat`/`hen`/`cau`/
   `chay_cap_nhat_so`/`lam`, hằng
   `LOAI_VIEC`/`TOM_TAT`/`DUONG_CU`/
   `CAU_LOI`, khóa dict/tham số việc
   `bang`/`lai`/`tom_tat`/`so_theo_doi`/
   `nhat_ky`, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên.
   Đợt 128 (26/12/2026):
   `trung_tam/tiep_nhan_hoan_tac.py` — định
   danh nội bộ sang tiếng Anh (alias
   `HISTORY`/`AUDIT_LOG`/`MODELS`/
   `AUDIT_VIEW`/`INTAKE`, hằng `UNDOABLE`/
   `AUTOMATIC`/`SKIPPED`/`ROW_LIMIT`/
   `RECORD_COLUMNS`/`PAGE_COLUMNS`/
   `TIME_COLUMNS`/`OWN_NAMES`/
   `CLEANED_MESSAGE`/`OLD_MESSAGE`/
   `NONE_MESSAGE`/`PAGE_ACTIONS`, hàm nội bộ
   `_groups`/`_undone`/`_latest`/`_reason`/
   `_detail`/`_changed`/`_current`/`_value`/
   `_restore_columns`/`_restore`, tham số/
   biến `session`/`actor`/`record`/`action`/
   `group`/`row`/`rows`/`by_turn`/`undone`/
   `page_labels`/`user_names`/`allowed`/
   `record_id`/`store`/`turn`/`cover_before`/
   `cover_changed`…). Tên file, hàm công khai
   `ten`/`lich_su_ho_so`/`trang_da_bo`/
   `hoan_tac`, hằng `KHONG_DUOC`/
   `CAU_DA_CHUYEN` (test gọi trực tiếp), khóa
   dict/JSON `luot`/`dong`/`hanh_dong`/`ai`/
   `ho_so_id`…, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi và hành vi giữ nguyên;
   selector khớp
   `test_*tiep_nhan_hoan_tac*.py`.
   Đợt 151 (27/12/2026):
   `ui/core/tracker_io.py` +
   `nhap_don_form.py` + `don_phien.py`, định
   danh nội bộ sang tiếng Anh (hàm `_text`/
   `matches`/`_write_tracker`, hằng
   `_NUMBER_RE`/`_DIGITS_RE`/`_WRITE_LOCK`,
   biến `record`/`certificate_filter`/
   `form_filter`/`filter_value`/`submitted`/
   `code`/`session`/`column`/`descending`/
   `keyed`/`filled`/`headers`/`header`/
   `records`/`changed`/`header_map`/
   `row_by_key`/`stamp`; hằng `CONTROL_RE`/
   `_LAND_CODE_RE`, hàm `_tidy`, biến `body`/
   `texts`/`exact_date`/`parsed_date`/
   `warnings`/`summary`/`is_open`/`step1`/
   `has_step1`/`items`/`parts`/`documents`/
   `unconverted`/`extra_documents`; hàm
   `_field`/`_parse_date`/`key`, biến
   `parcels`/`since`/`form`/`number`/`source`/
   `tracker_matches`/`record`/`hamlet`/
   `locality`/`session`/`batch`/
   `commune_code`/`source_dir`/`folder`/
   `pdf_names`/`result_dir`/`now`/
   `old_manifest`/`old_summary`/`run`/
   `environment`/`manifest`/`all_entries`/
   `all_groups`/`summary`/`tables`/
   `new_entry`/`card_entry`/`old_rows`/`note`/
   `changes`/`certificate`/`destination`/
   `temp`/`root`). Tên file, hàm/hằng/lớp
   công khai (`KEY`/`COT_TIM`/`TEN_SHEET`/
   `AN_MAC_DINH`/`LOC_NOP`/`COT_MO_HO_SO`/
   `COT_KIEM_TRA`/`khoa_tim`/`da_nop_gcn`/
   `khop_loc_nop`/`khoa_sap`/`sap_xep`/
   `check_rules`/`load`/`diff`/`validate`/
   `apply_changes`/`DoiNgoai`…,
   `Chu`/`SO_THANH_VIEN_TOI_DA`/
   `CANH_BAO_*`/`LoiForm`/`Thua`/`DuLieu`/
   `DonForm`/`sach`/`chuan_bi`/`canh_bao_anh`/
   `gan_anh`/`trang_thai_phien`/
   `dien_tich_don`/`ket_qua_thua`/`thong_bao`/
   `MAU_DIEN_THOAI`/`CHI_NAM`/
   `la_don_dien_thoai`/`_loai` (test gọi trực
   tiếp)/`form_dien_thoai`,
   `GHI_CHU_NHAP_DON`/`NGUON`/`LoiGhiPhien`/
   `don_tu_form`/`nguoi_tu_cccd`/
   `dung_ho_so`/`ghi_phien`/`bo_sung_gt`/
   `thay_don`), tham số kwarg
   (`hoac`/`thieu`/`goc`/`hen_so`…), khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_tracker_io.py`/
   `test_nhap_don_form_dien_thoai.py`/
   `test_nhap_don.py`.
   Đợt 152 (27/12/2026):
   `ui/core/paths.py` + `tien_do_hien.py`,
   định danh nội bộ sang tiếng Anh (hàm
   `_map_set`, hằng `_FOLDER_PICKER_CODE`,
   biến `folder`/`entry`/`result`/`inferred`/
   `step1_file`/`code`/`info`/`key`/`names`/
   `base_dir`/`commune`/`seen`/`units`/
   `session`/`command`/`chosen`/`resolved`/
   `proc`/`lines`/`line`; hàm `_bar`/
   `_latest_report`/`total_of`, biến
   `present`/`kinds`/`kind_name`/`has_register`/
   `step1_hint`/`register_hint`/`totals`/
   `classification`/`table`/`chart`/`by_sheet`/
   `old_hamlets`/`hamlets`/`with_work`/`names`/
   `result`/`is_step1`/`events`/`grouped`/
   `snapshots`/`metrics`/`label`/`unit`/`row`/
   `progress_cols`/`summary`/`hamlet_rows`/
   `declared_2026`/`declared_2027`/`inside`/
   `rows`/`remaining`/`with_declaration`/
   `grand_total`/`extra_tables`/`recalc`/
   `formula_errors`). Tên file, hàm/hằng
   công khai (`ROOT`/`SCRIPTS`/`PYTHON`/
   `load_script`/`co_dia_ban`/`thu_muc_dot`/
   `list_raw_excel`/`tdp_cua_dot`/`tdp_tu_log`/
   `list_dot`/`list_tdp`/`tdp_hien`/`list_thon`/
   `so_ho_so_thon`/`goi_y_thon`/`tdp_loc`/
   `list_runs`/`list_batches`/`list_ra_soat`/
   `don_vi_ocr`/`don_vi_trung_phien`/
   `tinh_trang_ddk`/`tinh_trang_don_vi`/
   `bo_ban_do`/`sap_xep_to`/`list_ban_do`/
   `list_to_dia_ban`/`mo_thu_muc`/`chon_thu_muc`/
   `tracker_path`/`rel`/`_PHIEN_BAN` (test
   monkeypatch trực tiếp)/`phien_ban_ma`,
   `CAU_CHUA_CO_KQ`/`CHUA_GAN`/`MAU_XAM`/
   `MAU_TRANG_THAI`/`LOAI_PHIEN`/`so`/`ty_le`/
   `gio`/`thua_b1`/`bieu_do`/`o_so`/`thanh`/
   `phan_loai`/`theo_to`/`thon`/`phien`/
   `theo_thoi_gian`/`them_moc`/
   `COT_SO_BAO_CAO`/`MA_NGOAI`/`bao_cao_ngay`/
   `tom_tat_bao_cao_ngay`/`dong_dia_ban`/
   `than_dia_ban`), tham số kwarg, khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_ui_core.py`/`test_tien_do*.py`.
   Đợt 154 (27/12/2026):
   `ui/core/chia_gop_ra_soat.py` +
   `phieu_ke_thua.py`, định danh nội bộ
   sang tiếng Anh (hàm `_row_key`, hằng
   `_MANUAL_ROW_RE`/`_LOG_DIR`, biến
   `numeric`/`result`/`code`/`data`/`name`/
   `safe_name`/`seen_names`/`owner_of`/
   `dropped`/`kept`/`runs`/`hidden_ws`/
   `lines`/`head`/`assignments`/`split_id`/
   `prefix`/`people`/`temp`/`row_count`/
   `zip_name`/`missing`/`record_dir`/
   `person`/`backup_dir`/`kind`/`order`/
   `main_manual`/`cells`/`added`/`deleted`/
   `warnings`/`source`/`scope`/`base`/
   `base_no_id`/`seen`/`outside`/`gone`/
   `unknown`/`dup_ids`/`already`/`changed`/
   `item`/`key`/`present`/`absent`/
   `cell_list`/`distinct`/`main_changed`/
   `delete_list`/`owner_names`/`new_rows`/
   `new_row`/`cell_count`/`has_status`/
   `reason`/`plan`; hàm `_raw`/
   `_tidy_number`/`_make_row`/`_crop_row`/
   `_fold_text`/`_read_rapidocr`/`_merge`,
   hằng `_SHEET_RE`/`_PARCEL_RE`/
   `_VALID_NUMBER_RE`, biến `first`/
   `cell_props`/`start`/`end`/`row`/`name`/
   `section`/`style`/`center`/`width`/
   `height`/`scale`/`raw`/`suspect`/`items`/
   `tmp_dir`/`answered`/`layout`/`box`/
   `images`/`same_row`/`headers`/
   `centers_mm`/`missing`/`sheet_x`/
   `parcel_x`/`half`/`top`/`sheet_left`/
   `mid`/`parcel_right`/`marks`/`steps`/
   `offset`/`nearest`/`column`/
   `suspect_cols`/`by_stt`/`remaining`/
   `rows`/`sources`/`llm_state`/
   `still_suspect`/`ask`/`result`/
   `rapid_failed`/`replacements`/
   `warnings`/`has_rapid`). Tên file,
   hàm/hằng/lớp công khai (`TAB_CHIA`/
   `THU_MUC`/`TEP_GOC`/`TEP_CHIA`/`COT_SO`/
   `NHAN_COT`/`NGUON_GOC`/`NGUON_CHINH`/
   `XOA`/`GIU`/`gia_tri`/`bang_nhau`/
   `chu_hien`/`ho_so_cua_bang`/`_kiem_giao`
   (test gọi trực tiếp)/`loc_bang`/
   `doc_dau_chia`/`chia_phien`/
   `cac_lan_chia`/`lan_chia_json`/
   `danh_dau_da_gop`/`ung_vien_goc`/
   `gio_hien`/`duong_goc`/`so_sanh`/
   `nhan_ban`/`ket_qua_json`/`rut_gon`/
   `chua_chon`/`ke_hoach_ghi`/`ap_dung`/
   `ghi_nhat_ky`, `TIEU_DE`/`COT`/`RONG_MM`/
   `CAO_DONG_MM`/`CHO_TEN`/`SO_*`/`TEP_TOI_DA`/
   `CANH_TOI_DA`/`DIEM_ANH_TOI_DA`/
   `SO_DONG_CAT_TOI_DA`/`LAN_LLM_TOI_DA`/
   `PROMPT`/`PROMPT_DONG`/`LoiPhieu`/
   `so_dong`/`tao_phieu`/`ten_file`/
   `anh_trang`/`doc_json`/`doc_json_dong`/
   `co_llm`/`_goi_llm` (test gọi trực
   tiếp)/`dong_tu_khung`/`doc_khung`/
   `doc_tep`/`doc_phieu`), tham số kwarg,
   khóa dict/JSON, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi và hành vi giữ nguyên;
   selector khớp `test_chia_gop_ra_soat.py`/
   `test_phieu_ke_thua.py`.
   Đợt 153 (27/12/2026):
   `ui/core/quan_tri_dia_ban.py` +
   `commands.py`, định danh nội bộ sang
   tiếng Anh (hằng `ARCHIVE_DIR`/
   `PROVINCE_FILE`/`NAME_CHARS`, hàm
   `_sheet_key`, biến `paths_map`/
   `records_dir`/`sessions_dir`/
   `record_count`/`declaration`/`address`/
   `province`/`commune`/`source`/`dest`/
   `by_sheet`/`hamlet`/`shared`/
   `unassigned`/`notes`/`sorted_sheets`/
   `number`/`offset`/`by_set`/`set_name`/
   `by_key`/`errors`/`by_hamlet`/`sheets`/
   `hamlet_name`/`result`/`locality`/
   `old_province`/`old_level`/
   `new_province`/`data`/`data_dir`/
   `province_file`/`temp`/`code`/`sheets`/
   `map_set`/`json_dir`/`found`/
   `session_paths`/`classification_file`/
   `tdp_name`/`seen`/`found_name`/
   `records_base`/`commune_code`/
   `candidates`/`candidate`/`char`/`old`/
   `new_value`/`new_hamlet`/`existing`/
   `pairs`/`row`/`key_set`/`items`/
   `renamed`/`names`/`sheets_by_name`/
   `sheet_errors`/`old_by_name`/`has_old`/
   `old_row`/`old_name`/`remaining_keys`/
   `duplicates`/`warnings`/
   `province_level`/`commune_name`; hằng
   `STEP1_SESSION_CODE`/
   `OCR_CONNECTION_SECONDS`/
   `OWNER_FILTERS`, hàm `_add_opt`/
   `_normalize_params`, biến
   `_ocr_connection_cache`/`step`/`steps`/
   `index`/`arg`/`flow`/`config`/`unit`/
   `is_ddk`/`by_tdp`/`seen`/`session_code`/
   `tdp_name`/`suggested`/`entry`/
   `normalize_tdp`/`cache_key`/`provider`/
   `cached`/`skipped`/`total`/`done_count`/
   `retry_count`/`pending_count`/
   `unfinished_count`/`record_id`/
   `skipped_note`/`retry_note`/
   `unfinished`/`sessions`/`retryable`/
   `result`/`to_run`/`done_map`/`wanted`/
   `raw`/`chosen`/`chosen_id`/
   `stat_boxes`/`run_count`/`key`/
   `warning`/`by_old_hamlet`/`kind_label`/
   `classification_dir`/`sheets_by_hamlet`/
   `owner_label`/`missing`/`hamlet`/
   `pattern`/`mismatch`/`session_codes`/
   `review_path`). Tên file, hàm/hằng công
   khai (`so_lieu`/`cat`/`ghi_chu_to`/
   `nguon_to`/`bang_to`/`to_thon_tu_bang`/
   `doi_tinh`/`tinh_path`/`doc_tinh`/
   `ds_tinh_rieng`/`luu_tinh`/`tao_tinh`/
   `so_ho_so_thon`/`to_da_doc`/
   `tdp_buoc_1`/`goi_y_thon`/`CAU_TEN_SAI`/
   `ten_go`/`cap_doi`/`thon_doi_moi`/
   `kiem_thon`/`dia_chi_xa`, `STAGES`/
   `LUONG`/`LUONG_CUA_BUOC`/`nhan_buoc`/
   `buoc_cua`/`buoc_ke`/`viec_thuoc`/
   `don_vi_cua_viec`/`viec_tren_phien`/
   `CAU_GHI_DE_B1`/`danh_sach_buoc_1`/
   `tdp_theo_file`/`canh_bao_lech_tdp`/
   `ket_noi_ocr`/`cau_don_vi`/
   `ho_so_ocr_lai_duoc`/`tom_tat_don_vi`/
   `tom_tat_ddk`/`build_argv`/`_build_argv`
   (test gọi trực tiếp)/`ket_qua_duong_dan`),
   tham số kwarg, khóa dict/JSON, thuộc
   tính/kwarg gọi ra ngoài, câu lỗi và
   hành vi giữ nguyên; selector khớp
   `test_ui_core.py`/
   `test_quan_tri_dia_ban.py`.
   Đợt 155 (27/12/2026): `ui/core/loc_thong_tin.py` + `ra_soat.py`,
   định danh nội bộ sang tiếng Anh (hằng
   `_UNREADABLE_RE`/`_TRIM_CHARS`/`_SKIP_RE`/`_MAP_LABEL_RE`/`_SECTIONS`/`_HEADING_RE`/`_SIGNER_RE`/`_SERIAL_RE`/`_DATE_CELL_RE`/`_LABEL_BOUNDARY`/`_LABEL_SEP`/`_LABEL_SEP_REQUIRED`/`_LABELS`/`_MULTILINE_LIMITS`/`_ADDRESS_CODES`/`_ADMIN_UNIT_RE`/`_ADDRESS_START_RE`/`_NOT_NAME_WORDS`/`_BIRTH_PAIRS`/`_TABLE_COLUMNS`/`_CHANGE_START_RE`/`_CHANGE_DATE_RE`/`_MORTGAGE_RE`/`_TRANSFER_RE`/`_REASONS`/`_COLUMN_LABELS`,
   hàm
   `_number_text`/`_tidy`/`_find_labels`/`_line_labels`/`_name_from`/`_is_name`/`_honorific_name_ok`/`_date_from`/`_address_text`/`_land_parts`/`_emit`/`_parse`/`finish_change`/`add_item`/`handle_label`,
   biến
   `folded`/`folded_raw`/`folded_cells`/`folded_value`/`text`/`value`/`match`/`char`/`upper`/`entries`/`code`/`pattern`/`has_id`/`word`/`words`/`next_word`/`section`/`labels_only`/`result`/`pending`/`open_item`/`kept_open`/`open_index`/`new_items`/`after_signer`/`table_header`/`wait_serial`/`after_person`/`is_change`/`change_parts`/`segments`/`is_transfer`/`key`/`reason`/`column`/`label`/`issued`/`has_date`/`content`/`row_cells`/`before`/`new_section`/`name`/`area`/`area_count`/`land_count`/`joiner`/`address_continuation`/`issue_dates`/`item`/`extra`/`seen`/`start`/`end`/`next_start`/`index`;
   hàm `_date_parts`, biến
   `year`/`month`/`day`/`parsed`/`year_only`/`old_text`/`number_text`/`decimal_pos`/`amount`/`copy_row`/`issues`/`record_code`/`machine_re`/`other`/`new_row`/`gcn_file`/`gt_file`/`get_value`/`column`/`base_list`/`positions`/`frequent`/`options`/`settings`/`hamlets`/`address_cfg`/`commune`/`province`/`unit_word`/`hamlet`/`hamlet_names`/`hamlet_addresses`/`counts`/`address`/`year_text`/`old_value`/`out_row`/`hint`/`form_columns`/`unknown`/`area_errors`/`original`/`error`/`date_parts`/`whole`/`fraction`/`folded_value`/`land_name`/`compact`/`words`/`page_keys`/`page_lines`/`anchors`/`best`/`ordered_pages`/`page`/`lines`/`line`/`folded_line`/`score`/`box_info`/`bbox`/`entry`/`coord`/`section1_index`/`done_list`/`warning`/`done_rows`/`done_row`).
   Tên file, hàm/hằng công khai (`PHIEN_BAN`/`kd`/`loc`;
   `HUONG_DAN_NGAN`/`doc_ngay`/`NGAY_MIN`/`NGAY_MAX`/`COT_NGAY_SINH`/`ngay_sinh_tu_o`/`ngay_cho_lich`/`ngay_tu_lich`/`chuoi_dien_tich`/`dien_tich_tu_o`/`tinh_thay_doi`/`hang_cho_canh_bao`/`muc_canh_bao`/`ly_do_khong_xoa`/`dong_chep`/`file_anh`/`HANG_DAT`/`HANG_NGUOI`/`HANG_NGUOI_DON`/`hang_form`/`la_dong_don`/`c_dong_don`/`COT_LOAI_DAT`/`LOAI_DAT_PHO_BIEN`/`dem_loai_dat`/`lua_chon_loai_dat`/`LUA_CHON_CO_DINH`/`dia_chi_thon`/`dia_chi_cac_thon`/`dia_chi_cua_thon`/`lua_chon_dia_chi`/`dia_chi_cua_phien`/`lua_chon`/`ma_loai_dat_mau`/`COT_GIOI_TINH`/`GIOI_TINH`/`vi_tri_gioi_tinh`/`chuan_loai_dat`/`COT_FORM`/`FormSai`/`o_ngay_D`/`dong_json`/`gia_tri_D`/`gia_tri_form`/`NEO_O`/`TEN_LOAI_DAT`/`UU_TIEN_GT`/`khop_gia_tri`/`vi_tri_o`/`gia_tri_widget`/`da_lam_cua_phien`),
   hàm `_gon`/`_y_uoc_luong`/`_nfc` (test gọi trực tiếp), tham số
   kwarg, khóa dict/JSON, thuộc tính/kwarg gọi ra ngoài, câu lỗi và
   hành vi giữ nguyên; selector khớp
   `test_loc_thong_tin.py`/`test_ra_soat_core.py`.
   Đợt 156 (27/12/2026): `ui/core/huong_dan.py` + `tien_do.py`,
   định danh nội bộ sang tiếng Anh (hàm `_question_markdown`, biến
   `area_path`/`parts`/`title`/`first`/`words`/`group`/`items`/`question`/`answer`/`key`;
   hàm
   `_time`/`_subdirs`/`_tracker_rows`/`_session_unit`/`_read_sheet`/`_sheet_key`/`_step1_parcels`,
   biến
   `header`/`status`/`positions`/`candidates`/`report_dir`/`log_dir`/`check`/`when`/`unit`/`group`/`owned_sheet`/`unowned_sheet`/`owned`/`unowned`/`log_entry`/`results`/`items`/`hamlet_of`/`sheet_of`/`add_sheet3`/`main_rows`/`outside`/`sheet`/`row`/`tracker`/`sort_rows`/`merge_sheet3`/`merged`/`hamlet`/`include_empty`/`old`/`target`/`result`/`total`/`parcel_count`/`classification`/`owned_count`/`sentences`/`report`/`waiting`/`hamlet_name`/`review`/`field`/`checked`/`marks`/`events`/`periods`/`counts`/`cumulative`/`snapshot_dir`/`last`/`previous`/`table`/`cell`/`column`).
   Tên file, hàm/hằng công khai (`MUC`/`noi_dung`/`BAN_WEB`/`HOI_DAP`/`tim_hoi_dap`…;
   `dem_trang_thai_ra_soat`/`dem_so_theo_doi`/`tinh`/`theo_thon`/`chuoi_moc`…),
   hàm `_khong_dau`/`_co_ten`/`_bao_cao`/`_json` (nơi khác/test gọi
   trực tiếp), tham số kwarg, khóa dict/JSON, thuộc tính/kwarg gọi
   ra ngoài, chuỗi tiếng Việt và hành vi giữ nguyên; selector khớp
   `test_huong_dan.py`/`test_tien_do.py`.
   Đợt 150 (27/12/2026):
   `ui/core/so_don.py` + `logview.py` +
   `so_nen.py`, định danh nội bộ sang tiếng
   Anh (hằng `_LOCK`/`_CACHE`, hàm
   `_timestamp`/`_write_json`/`_fingerprint`/
   `_save`/`_write_images`, biến `temp`/
   `stamp`/`name`/`key`/`cached`/`entry`/
   `record`/`count`/`folder`/`kept`/`kind`/
   `data`/`path`; biến `noise`/`code`/`kind`/
   `line`/`group`/`err_note`/`read_count`/
   `err`; hằng `_REASONS`/`_INSTANCE`, hàm
   `_new_state`/`_schedule`/`_fire`, thuộc
   tính `_run`/`_snapshot_fn`/`_jobs`, biến
   `snapshot`/`key`/`state`/`defer`/`code`/
   `error`/`waiting`/`path`/`time`/`summary`/
   `suffix`/`name`/`parts`/`err`). Tên file,
   hàm/hằng/lớp công khai (`TEP`/`DA_LUU`/
   `DA_XOA`/`TEP_ANH`/`_ID`/`KhongCo`/
   `nhan_ngay`/`SoDon` và phương thức,
   `classify`/`ERR_RE`/`START_RE`/
   `_ma_cua_dong`/`nhom_ho_so`/
   `nhom_chi_tiet`/`ten_tai`/`noi_dung_tai`/
   `render`, `GOM_GIAY`/`GIOI_HAN_GIAY`/
   `TOM_TAT`/`LOG`/`chot`/`_chay_script`/
   `GhiSoNen`/`bo`/`doc_tom_tat`/
   `cau_trang_thai`), tham số kwarg, khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_so_nen.py`/`test_log_buoc4_gon.py`/
   `test_ui_core.py`.
   Đợt 149 (27/12/2026):
   `ui/core/image_viewer.py` +
   `doi_chieu_chu.py` + `tien_trinh.py`, định
   danh nội bộ sang tiếng Anh (biến `pages`/
   `label`; hằng `OWNER_INFO_COLUMN`/
   `KEEP_FILE`/`_TONE_MARKS`/`_OLD_TONE_RE`/
   `_HONORIFIC_RE`, biến `new`/`temp`/
   `by_parcel`/`entries`/`current`/`names`/
   `many`/`seen`/`kind`/`hidden`/`rows`/
   `session`; hằng `RE_PHASE`/`RE_END`/
   `SECONDS_PER_PAGE`/`PARALLEL_PAGES`/
   `REPORT_STALE_SECONDS`/`RE_OCR_UNIT`/
   `RE_OCR_UNIT_SKIPPED`/
   `RE_ALREADY_OCR_IN_SESSION`/
   `RE_NO_NEW_CHANGED`/`RE_OCR_RETRY`, biến
   `reports`/`reviews`/`phase`/`done`/
   `errors`/`result`/`exit_code`/`changed`/
   `retry`/`session`). Tên file, hàm/hằng
   công khai (`tach_file`/`danh_sach_trang`/
   `nhan_loai`/`SIDE`, `gon`/`chuan`/
   `khong_dau`/`co_ten`/`kieu_lech`/
   `khoa_giu`/`doc_giu`/`ghi_giu`/`lap_bang`/
   `dem_lech`/`dong_ghi`/`dung_ten_don`/
   `luc_nay`/`KIEU`, `trang_thai_dot`/
   `bieu_tuong`/`dinh_dang_giay`/`gio_may`/
   `doc_tien_do`/`tom_tat_log`/
   `tom_tat_ocr_don_vi`/
   `cau_ket_qua_ocr_don_vi`/
   `uoc_thoi_gian_ocr`/`RE_DONE`/`RE_LOI_PY`/
   `TEN_BUOC`/`SCRIPT_BUOC`/
   `TRANG_THAI_BUOC`), tham số kwarg, khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_image_viewer.py`/
   `test_tien_trinh.py`.
   Đợt 148 (26/12/2026):
   `ui/core/don_chu.py` + `the_pdf.py` +
   `images.py`, định danh nội bộ sang tiếng
   Anh (hằng `OWNER_SHEETS`/`OWNER_COLUMN`,
   hàm lồng `write_row`, biến `old_name`/
   `kept`/`filled`/`restored`/`rows`/`code`/
   `row`/`before`/`result`/`session`; biến
   `page`/`scale`/`buf`/`image`/`background`/
   `out`/`index`/`page_obj`/`embedded`/
   `largest`; hàm `_read_json`, biến
   `pdf_path`/`long_side`/`ratio`/`new_path`/
   `old_path`/`content`/`path_obj`/`data`/
   `row`/`column`/`source`/`cells`/`box`).
   Tên file, hàm/hằng công khai (`tinh`/
   `cap_nhat`, `TI_LE_THE`/`trang_dau_pdf`/
   `the_tu_gt_pdf`, `so_trang`/`page_images`/
   `jpeg_nho`/`thumb_bytes`/`jpeg_size`/
   `ho_so_json`/`ho_so_nguon_o`/
   `ho_so_khung_o`/`thieu_khung`/
   `ho_so_pages`/`page_text`/`page_rotation`/
   `batch_dir`), tham số kwarg, khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_image_viewer.py`/`test_giai_ma.py`.
   Đợt 147 (26/12/2026):
   `ui/core/thong_bao.py` + `go_phien.py` +
   `ky_bu.py`, định danh nội bộ sang tiếng
   Anh (hằng `_PY_ERROR_RE`/`_TECHNICAL_RE`/
   `_COMMAND_RE`/`_PATH_RE`, hàm
   `_has_vietnamese`/`_strip_file_names`/
   `_log_detail`/`_strip_technical_parens`;
   `_code_key`/`_ids_of`/`_old_dir`, biến
   `largest`/`owned`/`changes`/`source`/
   `dest`/`old_manifest`/`manifest`/
   `old_summary`/`summary`/`run`/`kept`/
   `stamp`/`now`/`old_name`; hằng `EVENT`/
   `LOCK_FILE`/`STALE_LOCK_SECONDS`, hàm
   `_form_data`/`_lock`, biến `record_dir`/
   `folder`/`folder_name`/`cert_pdf`/`temp`/
   `images`/`form_date`/`root`). Tên file,
   hàm/hằng/lớp công khai (`cau_chuoi`/
   `cau_loi`/`dong_log`/`LOI_CHUNG`,
   `cac_bang`/`so_dong_lon_nhat`/`phien_co`/
   `go_ho_so`, `LoiKyBu`/`chua_ky`/`ngay_don`/
   `ky_bu`), tham số kwarg, khóa dict/JSON,
   thuộc tính/kwarg gọi ra ngoài (`lan=`,
   `anh=`, `so.anh`), câu lỗi và hành vi giữ
   nguyên; selector khớp `test_thong_bao.py`.
   Đợt 146 (26/12/2026):
   `scripts/may_chu/cccd.py`, hằng/hàm nội bộ
   sang tiếng Anh (`EDGE_TRIM_PX`/
   `ID_NUMBER_RE`/`NAME_LABEL_RE`/
   `CONFIDENT_SCORE`/`BACKGROUND_THRESHOLDS`/
   `MIN_SCORE`/`RATIO_FIX_RANGE`/
   `CORNER_RADIUS_RATIO`/`FIND_PX`/`SNAP_PX`/
   `COLOR_PX`/`RATIO_TOLERANCE`/
   `WHITE_BALANCE_STRENGTH`/
   `SHARPNESS_THRESHOLD`/`GLARE_THRESHOLD`/
   `SMALL_CARD_PX`/`DARK_THRESHOLD`/
   `MRZ_ID_RE`/`MRZ_DATE_RE`/
   `BIRTH_DATE_LABEL_RE`, hàm `_quad`/
   `_contour_score`/`_best_contour`/
   `_otsu_mask`/`_grabcut_mask`/
   `_card_corners`/`_detail_inside`/
   `_mrz_inside`/`_segment_angle`/`_covers`/
   `_color_map`/`_color_edge`/
   `_confirm_edges`/`_line_frame`/
   `_snap_to_segments`/`_mrz_line`/
   `_qr_position`/`_upside_down`/
   `_percentile`/`_paper_background`/
   `_decode_qr`/`_qr_variants`/`_is_name`/
   `_number_in`/`_fix_surname`/
   `_compact_name`/`_mrz_birth_date`/
   `_birth_date_in_text`/`_ocr_lines`…).
   Tên file, hàm/hằng công khai
   (`tim_the`/`xoay_the`/`lam_ro_the`/
   `danh_gia`/`quet_the`/`cat_the`/
   `the_cat_san`/`la_the_cat_san`/
   `tach_qr`/`doc_qr`/`tach_mrz`/
   `tach_chu`/`doc_chu`/`doc_mrz`/
   `doc_cccd`/`chuan_chu_ky`/`ChuaKy`,
   `THE_PX`/`TY_LE_THE`) và nội bộ nơi
   khác/test gọi trực tiếp (`_cv`/`_giai`/
   `_kc_nen`/`_mat_na_canh`/
   `_mat_na_nguong`/`_xep_vong`/
   `_ty_le_that`/`_gom_duong`/`_giao`/
   `_doan_thang`/`_bu_ti_le`/`_can_trang`/
   `_bo_goc`/`_xoay_dung`), tham số kwarg,
   khóa dict/JSON, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi và hành vi giữ nguyên;
   selector khớp `test_cccd_don.py` +
   `test_anh_rust.py`.
   Đợt 145 (26/12/2026):
   `scripts/may_chu/kho_tam.py`, định danh nội
   bộ sang tiếng Anh (hằng `REMOVED_DIR`/
   `RECALLED_DIR`/`REOPEN_FILE`, khóa
   `_ROOT_LOCKS`/`_ROOT_LOCKS_GUARD`/
   `_lock_for`, alias `IMAGE`/`CROP`, hàm nội
   bộ `_save` thay `_luu`, `_cover`,
   `_update_cover`, `_read_reopened`/
   `_write_reopened`, `_check_rev`,
   `_move_to_removed`, `_renumber`,
   `_reorder`, `_editable_record`,
   `_require_certificate_page`,
   `_mark_same_day_duplicate`, `_unknown_code`,
   hằng lớp `PAGE_ACTIONS`, tham số/biến cục
   bộ `path`/`data`/`temp`/`attempt`/`root`/
   `key`/`text`/`error`/`day_dir`/`records`/
   `folder`/`candidate`/`entry`/`page`/
   `old_cover`/`from_ui`/`record_id`/`flag`/
   `record`/`device_code`/`record_dir`/`char`/
   `original`/`crop`/`warning`/`old_page`/
   `position`/`file_name`/`thumb_temp`/
   `already_done`/`kind`/`pages`/`changed`/
   `thumb`/`new_positions`/`same_kind`/
   `other_kind`/`index`/`other_index`/`target`/
   `has_gt`/`source`/`source_dir`/
   `source_page`/`destination`/`op_id`/
   `clean_code`/`code_key`/
   `found_duplicate`/`other`/`old_code`/`day`/
   `existing`/`number`/`old_village`/
   `certificate_count`/`id_page_count`/`part`/
   `active`/`summary`/`status`/`device_name`/
   `event`/`status_key`…). Tên file, lớp/hàm/
   hằng công khai (`KhoTam`/`KhongCo`/`RevCu`/
   `SaiTrangThai`, `TEP_HO_SO`/
   `THU_MUC_THU_NHO`/`THU_MUC_CHUYEN`/
   `DANG_CHUP`/`CHO_CHUYEN`/`DA_CHUYEN`/
   `TRUNG`/`LOI_CHUYEN`/`HUY`/`TRANG_THAI`/
   `CHO`/`TEN_TRANG_THAI`/`LOAI`/`CHUA_RO`/
   `LOI_MA`, `_gio`/`_ghi_json` — nơi khác/test
   gọi trực tiếp), phương thức công khai,
   thuộc tính `goc`/`_khoa`, tham số kwarg
   (`ho_so_id`/`trang_id`/`ngay`/`ho_so`/
   `trang`/`thon`/`thiet_bi`/`dia_ban`/`luc`/
   `loai`/`rong`/`cao`/`op`/`thay`/
   `giao_dien`/`viec`/`rev`/`goc`/`nguon_id`/
   `ma`/`can_kiem`/`ung_vien`/`diem`/`ly_do`/
   `bia_rev`/`boi`/`chi_tiet`/`su_kien`/
   `trang_thai`/`chuyen`/`ds`…), khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài
   (`config.ten_don_vi`/`khoa_ma_ho_so`,
   `ingest.ma_tu_thu_muc`, `IMAGE.cham_anh`/
   `thu_nho`, `CROP.cat_trang`/`ten_goc`,
   `nan.kiem_goc`, `don_vung_cho.tra_anh`),
   câu lỗi và hành vi giữ nguyên; comment ở
   `trung_tam/tiep_nhan.py` cập nhật tên hàm
   nội bộ mới; selector khớp
   `test_may_chu_kho_tam.py` +
   `test_may_chu_kiem_sua_don.py` +
   `test_may_chu_cat_giay.py` +
   `test_ra_soat_11_11.py`.
   Đợt 144 (26/12/2026): gom hai mô-đun
   `scripts/may_chu/goi_y_ma.py` +
   `cat_giay.py`, định danh nội bộ sang tiếng
   Anh (hằng `CONFIDENT_SCORE`/
   `CONFIDENT_VOTES`/`CONTENT_KEYWORD_MIN`/
   `CONTENT_KEYWORDS`/`PREPROCESS_RETRY_REASONS`/
   `MIN_REGION`/`CROP_PX`/`MIN_AREA`/
   `PEER_RATIO`/`EDGE_MARGIN`/`SOLIDITY`/
   `EDGE_RATIO`/`EDGE_SIDE_RATIO`/`COLOR_DIFF`/
   `POINTS_PER_SIDE`/`OUTSIDE_BAND`/
   `OUTSIDE_EDGE_RATIO`/`BG_THRESHOLD`/
   `OUTSIDE_OBJECT_RATIO`/`OUTSIDE_DENSITY`/
   `EXPAND`/`AUTO_MAX_AREA`/`CARD_RATIO_TOL`/
   `FILL_PX`/`WHITE_MARGIN_RATIO`/`WHITE_V`/
   `WHITE_S`/`CARD_FILL`/`CARD_FILL_RATIO_TOL`/
   `FILL_MAX_AREA`/`GCN_RATIO`/`GCN_COLOR_DIFF`/
   `GCN_MIN_SCORE`/`GCN_NEAR_BEST`/
   `GCN_MIN_SIDE`/`GCN_MIN_AREA`/`GCN_STEP`/
   `GCN_END_TRIM`/`GCN_BRIGHT`/`GCN_CHROMA`/
   `GCN_RED`/`GCN_SHADOW_BRIGHT`/
   `GCN_SHADOW_CHROMA`/`GCN_SHADOW_DIFF`, alias
   `FLATTEN`, hàm/lớp nội bộ
   `_candidates_in_line` thay
   `_ung_vien_trong_dong`, `_is_content_page`/
   `_variants`/`_rotated_variants`/
   `_reread_preprocessed`/`_inside_region`/
   `_quad`/`_diff_ratios`/`_has_outside`/
   `_flatten_page`/`_expand_quad`/`_is_paper`/
   `_shadow_paper`/`_EdgeMeter`/`_side_value`/
   `_EdgeLine`/`_quad_sides`/`_quad_score`/
   `_region_quads`/`_line_quads`, phương thức
   `measure`/`side`, trường `paper`/
   `inside_paper`/`origin`/`direction`/
   `normal`/`sides`, tham số/biến cục bộ
   `lines`/`votes`/`code`/`fixed`/`counts`/
   `scores`/`clean`/`ranked`/`reason`/`result`/
   `mode`/`window`/`marked`/`mask`/`objects`/
   `small`/`gray`/`bright`/`perimeter`/
   `center`/`inside`/`outside`/`candidates`/
   `best`…). Tên file, hàm/hằng công khai
   (`doc_ma`/`doc_ma_vung`/`goi_y_ma`/
   `cua_so_vung`, `cat_giay`/`cat_trang`/
   `goc_tu_do`/`ten_goc`/`tim_giay`/`tim_gcn`,
   `MA_GCN_RE`/`TEN_LY_DO`/`LY_DO`, alias `THE`,
   `_phieu_cua_bien_the`/`_khung_cua_ma`/
   `_quyet_dinh`/`_doc_ma_mot_luot`/`_mat_na`/
   `_xet`/`_the_kin_khung` — router/test gọi
   trực tiếp), tham số kwarg `dong`, khóa
   dict/JSON (`ma`/`can_kiem`/`ung_vien`/
   `ly_do`/`phieu`/`khung`, `anh`/`ok`/`rong`/
   `cao`…), thuộc tính/kwarg gọi ra ngoài
   (`toa_do.khung_dong`, `cccd._cv`/`_giai`/
   `_kc_nen`/`tim_the`, `nan.kiem_goc`/
   `dien_tich`), câu lỗi và hành vi giữ
   nguyên; test cập nhật tên hằng monkeypatch
   `GCN_SHADOW_DIFF`; selector khớp
   `test_may_chu_goi_y_ma.py` +
   `test_may_chu_cat_giay.py` +
   `test_ma_rust.py` + `test_anh_rust.py`.
   Đợt 143 (26/12/2026): gom ba mô-đun nhỏ
   `scripts/may_chu/anh.py` + `tripod.py` +
   `don.py`, định danh nội bộ sang tiếng Anh
   (hằng `ACCEPTED_FORMATS`/`MEASURE_EDGE`/
   `POLL_STEP`/`DIR_NAME`/`KIND_NAMES`/
   `FILE_NAMES`, alias `IMAGE`, hàm nội bộ
   `_too_large_message` thay `_cau_qua_lon`,
   `_now_text`/`_write_json`/`_folder`, trường
   `device`/`original`/`_lock`/`_now`, tham
   số/biến cục bộ `data`/`width`/`height`/
   `edge`/`output`/`command`/`device_id`/
   `session`/`folder`/`images`/`warnings`…).
   Tên file, hàm/hằng/lớp công khai
   (`kiem_diem_anh`/`mo_anh`/`la_heic`/
   `chuan_hoa_anh`/`kich_thuoc`/`do_anh`/
   `cham_anh`/`nhan_anh`/`thu_nho`, `Tripod`/
   `cho`, `KhoDon`/`gon`, `DIEM_ANH_IT`/
   `NGUONG_NET`/`NGUONG_TOI`, `CHO_LENH`/
   `CHO_ANH`/`SONG`/`CAU_*`, `HIEN_TAI`/
   `LOAI`/`GIU_GIO`, `_thong_so`/`_hop_le` —
   router/test gọi trực tiếp), tham số kwarg
   `anh_qr`/`giu`/`gio`, khóa dict/JSON
   (`rong`/`cao`/`net`/`sang`, `tb`/`trang_thai`,
   `anh`/`cccd`/`cat`…), thuộc tính/kwarg gọi
   ra ngoài, câu lỗi và hành vi giữ nguyên;
   selector khớp `test_may_chu_tripod.py` +
   `test_cccd_don.py` + `test_anh_rust.py`.
   Đợt 142 (26/12/2026): gom ba mô-đun nhỏ
   `scripts/may_chu/mang.py` + `lam_ro.py` +
   `nan.py`, định danh nội bộ sang tiếng Anh
   (alias `CARD`, hằng `JPEG_QUALITY`, hàm
   nội bộ `_rotate_point` thay `_xoay_diem`,
   `_coefficients` thay `_he_so`, tham số/
   biến cục bộ `content`/`scale`/`output`/
   `images`/`folder`/`destination`/
   `enhanced`/`corners`/`points`/`rotation`/
   `turns`/`to_original`/`output_width`/
   `output_height`/`data`/`page`…). Tên file,
   hàm/hằng công khai (`qr_png`/`lam_ro`/
   `lam_ro_vao`/`kiem_goc`/`dien_tich`/
   `doi_khung`/`nan`/`anh_trang`,
   `DIEN_TICH_TOI_THIEU`/`CANH_TOI_THIEU`/
   `CAU_THU_TU` — router/test gọi trực tiếp),
   tham số kwarg `ve_goc`, khóa dict
   `goc`/`xoay`, thuộc tính/kwarg gọi ra
   ngoài (`cccd._cv`/`_giai`/`lam_ro_the`),
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_may_chu_nan_doc_vung.py` +
   `test_may_chu_lam_ro.py`.
   Đợt 141 (26/12/2026): rà soát phần còn
   lại ngoài `trung_tam/*.py` — gom ba
   mô-đun nhỏ `scripts/may_chu/chuyen.py` +
   `don_vung_cho.py` + `kiem_lo.py`, định
   danh nội bộ sang tiếng Anh (alias
   `TEMP_STORE`/`CODE_SUGGESTION`/`flatten`/
   `enhance`, hàm nội bộ `_page_image` thay
   `anh_ghep`, `_has_images` thay `_con_anh`,
   `_has_real_code` thay `_co_ma_that`, biến
   cục bộ `record`/`folder_name`/`code_key`/
   `source_root`/`sessions`/`temp_root`/
   `pdf_names`/`destination`/`cutoff`/
   `remaining`/`trash_dir`/`issues`/
   `pages_by_kind`/`by_code`/`others`…; tham
   chiếu comment ở `may_chu/nan.py` cập nhật
   theo). Tên file, hàm/hằng công khai
   (`kiem_trung`/`chuyen_vao_ho_so_quet`/
   `thu_muc_rac`/`ngay_don_duoc`/`don_ngay`/
   `tra_anh`/`tim_anh`/`dung_dang`/
   `kiem_ho_so`/`kiem_lo`/`muc`/
   `chuyen_duoc`/`tong`, `LOI`/`KIEM`/
   `CANH_BAO`/`THU_TU`, `THU_MUC_THUNG_RAC`/
   `NGAY_GIU`/`XONG` — router/test gọi trực
   tiếp), tham số kwarg (`bo_qua_id`/`ddk`/
   `bo_qua_phien`/`hom_nay`/`liet_ke`/`nho`/
   `trung`/`ca_chua_kiem`), khóa dict/JSON
   (`ngay`/`so_ho_so`/`so_tep`/`ly_do`/
   `dich`/`pdf`…), thuộc tính gọi ra ngoài
   (`kho.goc`/`kho._khoa`…), câu lỗi và hành
   vi giữ nguyên; selector khớp
   `test_may_chu_kiem_sua_don.py` +
   `test_may_chu_kho_tam.py`.
   Đợt 140 (26/12/2026):
   `trung_tam/mo_hinh.py` — hai hàm phụ nội
   bộ duy nhất sang tiếng Anh
   (`_timestamp_column` thay `_luc`,
   `_in_constraint(column, values)` thay
   `_trong(ten, gia_tri)`, biến cục bộ
   `listed`/`value`/`name`/`sheets`/`entry`);
   48 dòng chạm, toàn bộ còn lại là khai
   báo ORM công khai. Tên file, lớp/hàm/hằng
   công khai (54 lớp, `giong_ca_thu_tu` mà
   `quan_tri.py` gọi trực tiếp, `NAMING`,
   các hằng `VAI_*`/`TRANG_THAI_*`…), tên
   cột/bảng/ràng buộc CSDL, khóa dict/JSON
   (`ten`/`to` của `thon_cu`), thuộc
   tính/kwarg gọi ra ngoài và hành vi giữ
   nguyên; selector khớp
   `test_*mo_hinh*.py`.
   Đợt 139 (26/12/2026):
   `trung_tam/may_tho.py` — định danh nội
   bộ sang tiếng Anh (alias `STEP_RUNNER`/
   `DB`/`SYNC`/`HISTORY`/`AUDIT_LOG`/
   `SCAN_RECORDS`/`MODELS`/`REVIEW`/`BOOKS`/
   `JOBS`/`AUTH`, `logger`, hằng nội bộ
   `SOURCE_DIRS`/`DELETE_JOB_FILES_SQL`/
   `HAS_WORKER_SQL`/`START_WORKER_COMMAND`/
   `START_WORKER_MESSAGE`/`STEP1_KINDS`/
   `STEP1_OWNER_FILTERS`/`STEP0_TIMEOUT`/
   `_STEP0_SLOTS`/`STEP0_LABEL`/
   `LOG_CHAR_LIMIT`/`LOG_LINE_CHAR_LIMIT`/
   `UPLOAD_LOCK_KEY`, hàm nội bộ
   `_device_name`/`_is_active`/
   `_already_ocred`/`_has_result`/
   `_candidate_code`/`_flatten`/
   `_flatten_record`/`_unflatten_record`/
   `_batch_base`/`_dash_error`/`_has_value`/
   `_capacity`/`_absolute_path`, biến cục bộ
   `present`/`result`/`items`/`status`/
   `total`/`source`/`summary`/`group`/
   `batch`/`records`/`file_entry`/`key`/
   `reason`/`needed`/`data`/`worker`/
   `before`/`value`/`error`/`missing`/
   `warnings`/`candidate`/`parent`/
   `source_dir`/`tables`/`table_name`/
   `by_id`/`existing`/`count`/`chosen`/
   `body`/`tree`/`village`/`filtered`/
   `mismatch`/`sessions`/`target`/
   `command`/`temp`/`started`/`seconds`/
   `classification`/`other`/`sheets`…).
   Tên file, hàm/hằng công khai và tham số
   của chúng (router/test gọi trực tiếp, kể
   cả `_phang_dong` mà `tho.py` gọi, hằng
   mã lỗi `CHI_QUAN_TRI_LLM`/
   `CHUA_CO_MAY_THO`/`DANG_EP_CHAY_LAI`/
   `GHI_DE_BUOC_1`/`LOAI_BAN_DO`), khóa
   dict/JSON, thuộc tính/kwarg gọi ra
   ngoài, câu lỗi và hành vi giữ nguyên;
   selector khớp `test_*may_tho*.py`.
   Đợt 138 (26/12/2026):
   `trung_tam/kho_drive.py` — định danh nội
   bộ sang tiếng Anh (alias `INDEX`/
   `HANDOVER`, hằng nội bộ
   `VAULT_FOLDER_NAME`/
   `INSTALLED_OPS_SCRIPT`/`DRIVE_SCOPES`/
   `KEEP_RECENT_SECONDS`/`DEFAULT_CAP_GB`/
   `KEEP_RATIO`/`_KEEP_SQL`/`_SHA256_RE`, hàm
   nội bộ `_create_folder`/
   `_vault_folder_read_only`/
   `_backup_markers`/`create`/`upload_one`,
   biến cục bộ `drive`/`folders`/`root`/
   `children`/`vault_folders`/`unknown`/
   `should_rename`/`files`/`level1`/`level2`/
   `entry`/`vault_folder_id`/`on_drive`/
   `already_there`/`to_upload`/
   `thread_local`/`file_path`/`total`/
   `errors`/`uploaded`/`target`/`count`/
   `deleted_bytes`/`awaiting_pull`/
   `remaining`/`started_at`/`pending`/
   `uploaded_count`/`uploaded_bytes`/
   `deleted_done`/`deleted_over_cap`/
   `result`/`markers`/`invalid`/`drive_id`/
   `dead`/`mismatched_ids`/`timestamp`/
   `new_markers`/`binary_path`/
   `server_binary`/`exit_code`/`parser`/
   `subparsers`/`args`/`config`/
   `connection`/`tree`/`sheet_tree`/
   `cap_bytes`/`db_errors`…). Tên file,
   hàm/hằng công khai (`TEN_GOC`/
   `CON_HE_THONG`/`SO_LUONG`/`CHAM_GIO`,
   `tao_drive`/`tao_kho`/
   `LoiThuMucHeThong`/`goc_he_thong`/
   `thu_muc_kho`/`doi_ten_he_thong`/
   `tep_tren_dia`/`chua_len`/`dua_len`/
   `don_bo_dem`/`tep_can_giu`/`don_da_xong`/
   `dong_bo`/`dau_tren_dia`/`don_dau_chet`/
   `danh_dau_lai`/`chay_rust`/`main` — test,
   router, timer gọi trực tiếp, kể cả kwarg
   `tran_byte`/`giu`/`so_luong`/`thu`/`xoa`/
   `xac_nhan`/`sao_luu`/`lenh`), khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_*kho_drive*.py`.
   Đợt 137 (26/12/2026):
   `trung_tam/xoa_ho_so.py` — định danh nội
   bộ sang tiếng Anh (alias `MODELS`/
   `INTAKE`/`HISTORY`/`AUDIT_LOG`/
   `OWNER_FORM`/`SYNC`/`REVIEW`/`TRACKING`/
   `JOBS`, hằng nội bộ `PERSONAL_COLUMNS`/
   `TRACKER_CODE_COLUMNS`/
   `TRACKER_PERSONAL_COLUMNS`/`OWNER_COLUMN`/
   `HISTORY_TABLES`/`COMMAND_AUDIT_ACTIONS`/
   `DELETED_NOTE`/`PAIRED_COLUMNS`/
   `FILE_NAME_COLUMNS`, hàm nội bộ
   `_coarse_filter`/`_path_matches`/
   `_remove_code_from_tracker`/
   `_codes_in_cell`/`_open_form_ids`/
   `_file_ids`/`_records`/
   `_trace_conditions`/`_trace_scope`/
   `_count_trace`/`_detach_files`/
   `_clear_trace`/`_set_flag`/
   `_removed_status`/`_emit_form`/
   `_handover_candidates`, biến cục bộ
   `key_fn`/`segment`/`path`/`values`/
   `paired`/`remaining`/`cell`/`body`/
   `ocr_sessions`/`intake_records`/
   `ocr_record_ids`/`review_ids`/`scan_ids`/
   `tree_ids`/`forms`/`open_forms`/
   `tracker_ids`/`shared_tracker_ids`/
   `done_ids`/`codes`/`params`/`matched`/
   `intake_ids`/`detached_pages`/`moment`/
   `file_row`/`savepoint`/`file_id`/
   `deleted`/`images`/`open_form`/`parcels`/
   `names`/`turns`/`trace`/
   `history_conditions`/`audit_conditions`/
   `history_ids`/`audit_ids`/`scope`/`table`/
   `conditions`/`flag`/`counts`/`overdue`/
   `cutoff`/`query`/`candidates`/`skipped`/
   `summary`…). Tên file, hàm/hằng công khai
   (`_khoa`/`ma_hop_le`/`tim`/`khoa_ocr`/
   `viec_ocr_mo`/`dau_vet`/`dem`/`xoa_dia`/
   `xoa_theo_yeu_cau`/`ma_ban_giao_qua_han`/
   `xem_anh_ban_giao`/`xoa_anh_ban_giao`/
   `GIO_VN`/`THANG_BAN_GIAO`/`CAU_DRIVE` —
   router gọi trực tiếp), khóa dict/JSON,
   thuộc tính/kwarg gọi ra ngoài, câu lỗi và
   hành vi giữ nguyên; selector khớp
   `test_*xoa_ho_so*.py`.
   Đợt 136 (26/12/2026):
   `trung_tam/quan_tri.py` — định danh nội
   bộ sang tiếng Anh (alias `MODELS`/
   `SYNC`/`HISTORY`/`AUDIT_LOG`/`REVIEW`/
   `RECORDS`/`BOOKS`/`TRACKING`, hằng nội bộ
   `USER_COLUMNS`/`LOCALITY_COLUMNS`/
   `VILLAGE_COLUMNS`/`DECLARATION_KEYS`, hàm
   nội bộ `_user_by_email`/`_write_record`/
   `_locality_in_db`, biến cục bộ `user`/
   `before`/`locality`/`grant`/`key`/
   `remaining`/`query`/`device`/`paths`/
   `province`/`commune`/`commune_code`/
   `sheets`/`old_villages`/`villages`/
   `config_data`/`existing`/`action`/
   `result`/`entry`/`differences`/`old`/
   `new`/`current`/`sent`/`by_name`/`common`/
   `folder`/`tables`/`done_list`/
   `file_path`/`rows`/`by_tab`/`missing`/
   `tracker_io`/`parser`/`subparsers`/
   `args`…). Tên file, hàm/hằng công khai
   (`them_nguoi`/`dat_quyen`/`khoa_nguoi`/
   `ds_thiet_bi`/`thu_hoi_thiet_bi`/
   `doc_dia_ban_may`/`nhap_dia_ban`/
   `ap_dia_ban`/`nguoi_sua_khai_bao`/
   `khac_khai_bao`/`nhap_ra_soat`/
   `nhap_ho_so`/`nhap_da_lam`/
   `nhap_ban_giao`/`nhap_so_theo_doi`/
   `main`/`GOC_DU_AN` — router/test/day_len
   gọi trực tiếp, kể cả kwarg `vai`/
   `ca_da_thu_hoi`/`xoa_thua`/`ghi_de`/
   `thu_muc_kho`), khóa dict/JSON, thuộc
   tính/kwarg gọi ra ngoài, câu lỗi và hành
   vi giữ nguyên; selector khớp
   `test_*quan_tri*.py`.
   Đợt 135 (26/12/2026):
   `trung_tam/muc_luc_drive.py` — định danh
   nội bộ sang tiếng Anh (alias
   `LEDGER`/`CLASSIFICATION_SHEET`/
   `REPORT_DRIVE`/`TRACKING_SHEET`, hàm nội
   bộ `_segment_name`/
   `_classification_sessions`/
   `_locality_file_place`/`segment_hash`/
   `folder_segment_hash`/`_parent`/
   `_find_root`/`_folder_meta`/
   `_list_sheets`/`_match_folders`, biến cục
   bộ `tree`/`path`/`connection`/`villages`/
   `cache`/`seen`/`record_of`/`code_names`/
   `locality`/`session`/`village`/`folders`/
   `shortcuts`/`assigned`/`used`/`votes`/
   `actual_parent`/`thread_local`/
   `count_lock`/`folder_ids`/`remaining`/
   `keep`/`drop`/`result`…). Tên file, hàm/
   hằng công khai (`cay_mong_muon`/
   `sheet_mong_muon`/`thu_muc_bang`/
   `dong_bo_muc_luc`/`_them` — nơi khác/test
   gọi trực tiếp, kể cả kwarg `so_luong`/
   `thu`), khóa dict/JSON/thuộc tính Drive
   (`khuc`/`khoa`/`banin_muc_luc`…), thuộc
   tính/kwarg gọi ra ngoài, câu lỗi và hành
   vi giữ nguyên; selector khớp
   `test_*muc_luc_drive*.py`.
   Đợt 134 (26/12/2026):
   `trung_tam/xac_thuc.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/`HISTORY`/
   `AUDIT_LOG`/`SECURITY`, hàm nội bộ
   `_route_key`/`_valid_conditions`/
   `_old_still_valid`/`_rotate`/
   `_current_user`, biến cục bộ `claims`/
   `minimum`/`value`/`version`/`user`/
   `device`/`token`/`installer`/`phone`/
   `lifetime`/`session_row`/`scheme`/`cookie`/
   `Session`/`new_token`/`result`/`row`/
   `digest`/`new_headers`/`role`/`digests`/
   `from_cookie`). Tên file, lớp/hàm/hằng
   công khai (kể cả bảng tuyến/hạn phiên cửa
   Rust chép cùng), khóa dict/JSON, thuộc
   tính/kwarg gọi ra ngoài, câu lỗi và hành
   vi giữ nguyên; selector khớp
   `test_*xac_thuc*.py`.
   Đợt 133 (26/12/2026):
   `trung_tam/theo_doi.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/`REVIEW`,
   hằng nội bộ `KEY_BATCH`/`WRITE_LOCK_KEY`,
   hàm nội bộ `_row_values`/`_compare_with_db`/
   `_read_sorted`/`_apply_tab`, biến cục bộ
   `tracker`). Tên file, hàm/hằng công khai
   (`loi`/`cot_gia_tri`/`dong_tu_ban_ghi`/
   `ra_dong`/`nhap_so`/`COT_GHI`/`cac_tab`/
   `doc`/`kiem_thay_doi`/`gia_tri_sau`/
   `ho_so_dia_ban`/`ho_so_theo_c`/`tim_ho_so`/
   `gan_mo`/`tep_ho_so`/`dung_file`/
   `khoa_ghi_so`/`ap_tu_file`/`doc_so`/`ap_so`
   — router/test gọi trực tiếp), khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài,
   câu lỗi và hành vi giữ nguyên; selector
   khớp `test_*theo_doi*.py`.
   Đợt 132 (26/12/2026):
   `trung_tam/buoc_1.py` — định danh nội bộ
   còn lại sang tiếng Anh (alias
   `STEP_RUNNER`/`HISTORY`/`CannotRun`/
   `MissingFile`/`hash_file`/`ApiError`/
   `RUST_COMMAND`, hàm nội bộ
   `build_temp_area`/`collect_result_files`).
   Tên file, hàm/hằng công khai
   `LOAI_VIEC`/`lam`/`chay_buoc_1`/
   `RUNNING_MESSAGE` (lam_viec/test gọi trực
   tiếp), khóa dict/JSON của kế hoạch
   (`tep`/`duong`/`thu_muc_dia_ban`/`day`/
   `bo_qua`/`truoc`…), thuộc tính/kwarg gọi
   ra ngoài (`GOC_DU_AN`/`cau_loi`/`dat_viec`/
   `thong_bao`/`ket_qua`…), câu lỗi và hành
   vi giữ nguyên; selector khớp
   `test_*buoc_1*.py`.
   Đợt 131 (26/12/2026):
   `trung_tam/bao_mat.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/
   `PoolTimeout`/`logger`, hằng nội bộ
   `RATE_LIMITED_ROUTES`/`COUNT_SLOTS`/
   `COUNT_WAIT_SECONDS`/`COUNT_LOCK_TIMEOUT`/
   `CLEANUP_INTERVAL_SECONDS`/`_DB_NOW`/
   `_COOKIE_ATTRS`/`COOKIE_CLEAR`/
   `LOGOUT_ROUTE`, hàm nội bộ `_count_error`/
   `_send_json`/`_too_large`/`_count_once`/
   `_count`, thuộc tính `_blocked`/
   `_large_bodies`/`_cleaned_at`/`_count_gate`,
   tham số/biến `value`/`seconds`/`origin`/
   `sep`/`rest`/`last`/`session`/`key`/`row`/
   `cutoff`/`attempts`/`wait`/`table`/`path`/
   `has_cookie`/`limit`/`clear_cookie`/
   `length`/`held`/`claim_slot`/`read_bytes`/
   `too_big`/`sent`/`no_slot`/`new_session`/
   `message`/`kind`/`payload`…). Tên file,
   lớp/hàm công khai `LopBaoMat`/`ip_that`/
   `thu`/`don`/`cung_nguon`/`cookie_phien`/
   `cookie_cua`, phương thức `_con_chan`/
   `_nho_chan` (test gọi trực tiếp), hằng
   công khai `TIN_PROXY`/`TRAN_THAN`/
   `TRAN_KHONG_DANG_NHAP`/`SO_THAN_LON`/
   `SO_LAN`/`CUA_SO_GIAY`/`TRAN_NHO_CHAN`
   (test monkeypatch)/`SCRIPT_XEM_TRUOC`/
   `CSP_WEB`/`CSP_IMAGE`/`PERMISSIONS_WEB`/
   `COOP`/`CORP`/`KHOA_PHIEN_MOI`/
   `HEADER_PHIEN_MOI`/`HEADER_PHIEN_CU`/
   `TEN_COOKIE`, tham số kwarg `so_lan`/
   `cua_so`, thuộc tính/kwarg cột CSDL
   (`tuyen`/`ip`/`lan`/`luc`), khóa dict/JSON,
   header và hành vi giữ nguyên; selector khớp
   `test_*bao_mat*.py`.
   Đợt 130 (26/12/2026):
   `trung_tam/nhat_ky_xem.py` — định danh nội bộ
   sang tiếng Anh (alias `MODELS`/`REVIEW`, hàm
   nội bộ `_review_columns`/`_flatten`/
   `_summary`/`_history_by_turn`/`_excel_rows`/
   `_cell`, biến `conditions`/`matching_turns`/
   `users`/`devices`/`localities`/`order`/
   `total`/`by_turn`/`emitted`/`cell_count`/
   `record_id`/`own_key`/`cell_action`/
   `action_name`/`has_cell`/`workbook`/`sheet`/
   `label`…). Tên file, hàm công khai
   `ten_o`/`chu`/`cac_o`/`ma_co_ten`/
   `dieu_kien`/`dong`/`chi_tiet`/`xuat_excel`,
   hằng `GIO_VN`/`TRAN_*`/`TRANG_TOI_DA`/
   `TEN_*`/`BANG_CUA`/`COT_EXCEL`, lớp
   `QuaNhieu` (router/test gọi trực tiếp), khóa
   dict/JSON, thuộc tính/kwarg gọi ra ngoài, câu
   lỗi và hành vi giữ nguyên.
   Đợt 129 (26/12/2026):
   `trung_tam/goi_zip.py` — định danh nội bộ
   sang tiếng Anh (alias
   `content_disposition`, hằng `CHUNK_SIZE`/
   `READ_WHOLE_LIMIT`/`VERSION`, lớp nội bộ
   `_Entry`/`_PackageStream`, hàm nội bộ
   `_dos_datetime`/`_read_whole`/
   `_local_header`/`_central_directory`/
   `_body`/`_chunks`, trường
   `name`/`name_bytes`/`size`/`data`/
   `offset`/`zip64_offset`/
   `version_needed`/`flags`/`local_extra`/
   `central_extra`, tham số/biến
   `moment`/`source`/`entry`/`index`/
   `offset`/`count`/`central_offset`/
   `central_size`/`seed`/`content`/
   `headers`/`package`/`byte_range`/
   `stream`…). Tên file, lớp/hàm công khai
   `GoiZip`/`TepThieu`/`chon_khoang`/
   `tra_loi`, thuộc tính `co`/`etag`/`luc`/
   `so_tep`/`_phan` (test gọi trực tiếp),
   phương thức `phat`/`ra_json`/`tu_json`,
   tham số `muc`/`luc`/`kho`/`ten`/
   `tai_tiep`, khóa JSON `luc`/`muc`, thuộc
   tính/kwarg gọi ra ngoài
   (`crc32_da_luu`/`mo`), header và hành vi
   giữ nguyên; selector khớp
   `test_*goi_zip*.py`.
2. Mô-đun có parity Python/Rust: đổi cả hai phía cùng PR, cập nhật
   golden trong cùng lần, ghi rõ trong mô tả PR.
3. Quyết định riêng của Walter cho khóa API/JSON và tên CSDL trước
   khi chạm vào chúng; migration đã deploy không sửa.
4. ~~Mở rộng công cụ kiểm tra sang Rust/Vue~~ — xong 16/12/2026
   (quét định nghĩa `.rs`/`.vue`/`.ts`/`.js`, cùng `--base`/`--allow`/
   `--strict`).
