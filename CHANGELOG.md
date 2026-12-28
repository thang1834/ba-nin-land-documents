# Changelog

Mọi thay đổi đáng chú ý của Bá Nin ghi ở đây, mới nhất ở trên. Nội dung rút từ
[docs/nhat-ky-thay-doi.md](docs/nhat-ky-thay-doi.md) (nhật ký theo đợt, nguồn từ bảng mốc
quyết định ở [docs/bao-tri.md](docs/bao-tri.md)); chi tiết từng đợt xem file đó.

Dự án chưa phát hành theo số version (không có tag version), nên các mục dưới đây giữ
theo **đợt làm việc** như nhật ký gốc, không tự đặt số version. Khi dự án chốt version
phát hành, mục mới ghi theo version đó ở đầu file.

Quy tắc tách file: khi file này dài quá khoảng 500 dòng hoặc 50 KB, giữ `Unreleased`
và đợt/version gần nhất ở đây, chuyển các đợt/version cũ sang `docs/changelog/`
(một file cho mỗi version, hoặc theo năm nếu chưa có version) và để lại mục lục liên kết
ở cuối file. Đã tách lần đầu 20/12/2026 khi file tới 518 dòng / 52.044 byte: file này
giữ `Unreleased` + Đợt 19 (đợt gần nhất), Đợt 1–18 chuyển nguyên văn sang
[docs/changelog/2026.md](docs/changelog/2026.md) (chưa có version nên tách theo năm),
mục lục ở cuối file. Lần tách sau cũng vậy: không xóa lịch sử, chỉ chuyển chỗ.

## [Unreleased]

- Bỏ `ui/web/dist` khỏi kho (#1676, 28/12/2026): xóa 81 file bản dựng đã commit; `dung-dist.yml` dựng từ `main` (Node 24.16.0 / npm 11.17.0 ghim như cũ) và giữ artifact `banin-dist-<mã cây ui/web/>` (`dist/` + `NGUON` + `SHA256SUMS`) 90 ngày thay PR dist. `dua_len.py` + bản Rust `banin dua-len` tải đúng artifact theo mã cây `ui/web/` của bản đưa lên (kiểm nguồn gốc lần chạy + sha256 + `NGUON`), gửi kèm gói riêng giải nén vào `/opt/banin/moi/ui/web/dist`; chưa có artifact thì dừng trước khi gửi gì, dựng tay thay thế bằng `--dist ui/web/dist`. Bản cũ trước #1676 còn `dist` đã commit thì `git archive` gói kèm như cũ (lùi bản không đổi); tự lùi `cap_nhat.sh` giữ nguyên. Kiểm đầu-cuối trình duyệt tùy chọn của `kiem.yml` tự dựng bản web từ nguồn. README 5366 → 5367 test (thêm khoá `kiem_dist`/gói tiền tố). Cập nhật PR lên main `1ba73eb` (sau docs #1674 + deslop #1672): gỡ conflict CHANGELOG giữ cả hai phía, README 5368 test (deslop + khoá dist).
- deslop-please weekly (#1672, 28/12/2026): workflow `.github/workflows/deslop.yml` chạy hằng tuần + chạy tay, 3 job gốc `rust/`/Python/`ui/web`, binary v0.3.0 ghim sha256, `--ignore wide-directory,time-in-test`, baseline `--allow` ở `ci/deslop/` (42 + 8 + 9 = 59 mục nợ kiến trúc), SARIF artifact, lỗi mới ngoài baseline làm lượt tuần đỏ; không chặn PR/Kiểm tổng, không kiểm bắt buộc. Thêm `AGENTS.md` mục deslop-please (sửa từ nguyên lý, không dịch chuyển cơ học), test khoá `test_deslop_chi_chay_tuan_va_tay_khong_chan_pr`, selector Kiểm nhanh ánh xạ workflow + baseline sang test cấu hình GitHub, README 5366 → 5367 test. Sửa gợi ý đường dẫn subset dùng dấu `/` trên Windows (`as_posix`) để `test_kiem_tra_duong_dan_subset` không đỏ theo hệ điều hành.
- Docs bảo trì mục 3b viết lại (#1674 phần 3, 28/12/2026): thay mô tả CI cũ trên máy chạy riêng ("Bốn workflow", kho riêng tư, hạn mức Actions, cài/cách ly runner dài) bằng trạng thái hiện tại — 12 workflow, Kiểm nhanh bắt buộc mỗi PR + selector, Kiểm tổng chạy tay 3 shard pytest hosted + subset, máy chính chỉ Excel COM thật, CodeQL tuần, bộ Oracle ARM64, dựng dist mở PR riêng, cổng deploy exact main/tree giống hệt. Không đổi mã/test/API.

- Docs trạng thái hiện tại (#1674 phần 1, 28/12/2026, sau deploy `be39821`): README sơ đồ/bảng trạng thái/CI, CLAUDE.md đoạn CI hosted + Kiểm nhanh + shard + CodeQL tuần, bang-viec bỏ điều kiện 30 ngày và cập nhật trạng thái, dong-bo sheet Mỏ Thổ gỡ ánh xạ, VBDLIS để sau, ke-hoach-rust số 293/294 + 81/85, trang-thai mục cập nhật 28/12, mục lục docs đủ 5 file thiếu, mở đầu quy-uoc-ten-tieng-anh tới đợt 158. Không đổi mã/test/API.

- Cập nhật PR #1218 lên main `cc626c4` (28/12/2026, sau #1407 gộp): gỡ conflict CHANGELOG giữ cả hai phía; số test README theo main 5366 (5365 của #1665 + 1 test khoá CodeQL của #1407), PR này không đổi mã/test nên không cộng thêm. Kiểm đầy đủ #793 đã xanh trên head cũ `620281f` trước khi main tiến.
- Cập nhật PR #1407 lên main đóng băng `1171cd7` (28/12/2026, sau #1665 gộp): gỡ conflict README, số test 5365 (main, Kiểm đầy đủ #791) + 1 test khoá CodeQL `test_codeql_chi_chay_tuan_va_tay` của PR này = 5366. CHANGELOG tự gộp giữ cả hai phía.
- Cập nhật PR #1218 lên main đóng băng `1171cd7` (28/12/2026, sau #1665 gộp): gỡ conflict CHANGELOG/README giữ cả hai phía; số test README theo main 5365 (Kiểm đầy đủ #791), PR này không đổi mã/test nên không cộng thêm.
- Sửa Kiểm đầy đủ #789 (#1671): shard 1 đỏ 8 ca `test_rust_trung_python[0–7]` (shard 2/3 xanh), lệch duy nhất `bao_cao_ngay.json.luc` — Rust đã ghi giờ Việt Nam +07 từ #787 nhưng Python còn `datetime.now()` giờ máy và khung che giờ của bộ so bước theo giờ máy runner UTC nên chỉ một phía được che. Python `luc` nay cũng +07; `che_gio` che cả mốc +07 nằm trong khung chạy; khoá trong `test_che_gio_va_loi_python`.
- Sửa Kiểm đầy đủ #787 (#1671): 3 shard đỏ 52 ca — lệch ngày Việt Nam/UTC 00–07h (Rust `bao-cao-ngay`/`thong-bao` dùng `Local::now` trên runner UTC trong khi Python dùng +07; test `date.today()` gieo/so ngày UTC), test thân lớn còn đặt `lop._than_lon` sau đổi tên `_large_bodies` nên 200 thay 503, ca PDF quá hạn 0,3 s kịp giải mã xong trên runner nhanh (hạ 0,01 s cho xác định). Ngày mặc định nay cố định +07 ở cả hai bản và test.
- Sửa job tổng hợp shard xanh giả (Kiểm #784, #1671): shard 1 đỏ nhưng `pytest (tổng hợp 3 shard)` vẫn xanh vì `if: !cancelled()` bỏ điều kiện `needs` thành công mặc định rồi echo vô điều kiện. Bước tổng hợp nay kiểm `needs.pytest.result`, khác `success` là `exit 1` (subset chỉ shard 1 cũng đỏ theo); khoá trong `tests/test_luot_nhanh.py`.
- Sửa subset Kiểm #784 (#1671): 1 ca khoá docs đỏ — `docs/bao-tri.md:71` nêu `--dist` (tham số pytest-xdist của shard) chưa có trong allowlist cờ không phải argparse; thêm `--dist` kèm lý do vào `tests/test_tai_lieu_khop_ma.py`. 36 ca còn lại của subset xanh.

- Sửa subset Kiểm #783 (#1671): dispatch nhầm `tests/may_chu_trung_tam/test_day_drive_tdp.py` (file thật `tests/test_day_drive_tdp.py`) nên pytest collected 0 sau 21 phút dựng Rust, không ca test nào đỏ. `chay_subset.py --kiem-tra` + bước đầu workflow kiểm đường dẫn subset tồn tại (gợi ý file cùng tên) trước PostgreSQL/pip/dựng Rust; dispatch lại đúng `tests/test_day_drive_tdp.py tests/test_tai_lieu_khop_ma.py`.

- Sửa startup failure Kiểm #782 (#1671): `job.if` của việc pytest trong `kiem.yml` dùng `matrix.shard` — GitHub không cho `job.if` đọc `matrix` nên workflow không khởi động được. Subset chỉ shard 1 nay bằng matrix động theo `inputs` (`duong_dan_test` trống = `[1,2,3]`, subset = `[1]`); khoá trong `tests/test_luot_nhanh.py` chống tái phát.
- Kiểm tổng 3 shard pytest (#1671, Walter chốt 28/12/2026, gộp vào #1665): mỗi shard một máy `windows-latest` riêng vẫn `-n 2 --dist loadgroup`, chia file cân bằng ước lượng ở `scripts/ci/chon_shard_pytest.py`, `--durations=50` + artifact log từng shard, annotation gắn số shard, job tổng hợp `needs` cả 3, subset chỉ shard 1, so ngẫu nhiên/ruff/e2e chỉ shard 1. Chuyển 107 hàm khoá docs/workflow (9 file) khỏi Kiểm tổng, giữ ở Kiểm nhanh (selector ánh xạ docs/workflow/CI/Vue i18n sang các file đó). Sửa 10 ca Kiểm tổng #780: test đẩy Drive mẫu chuyển Mỏ Thổ → Ngân Xuân + khoá Mỏ Thổ 422 (#1515), khoá docs cập nhật chuỗi Vue i18n/token (`PHIM`/`STATUS_COLORS`/`chu('bbd.*')`/`chu('bdo.*')`, nhãn Đọc lại file thành thật), README 5362 → 5364 test. Rà parity Rust/Python: không bỏ ca nào — 81/85 tuyến đọc đã mở Rust nhưng Python còn là đường lùi, tuyến ghi phần lớn vẫn Python production, parity là cổng mở tuyến; bỏ bây giờ mất bằng chứng lùi an toàn.

- Sửa sót đổi tên (#1045, Kiểm tổng #779): `than.giay` → `than.documents` ở `trung_tam/routers/nhap_don.py` (đợt 151 đổi trường `DonForm.giay` → `documents` sót caller, xem trước/Word/PDF trả 500); trường `documents` nhận khóa JSON cũ `giay` qua `validation_alias` để giữ nguyên hợp đồng API giao diện/Rust.
- Sửa sót đổi tên (#1045, Kiểm tổng #774/#775/#778): `core.ban_do.ma_to_thua` → `parcel_key` ở `trung_tam/chu_don.py`/`kiem_trung.py`/`tim.py` (đợt 157 sót caller, lưu đơn/tìm/kiểm trùng/đối chiếu chủ trả 500); `BD.map_sets` → `BD.cac_bo` ở `routers/quan_tri_dia_ban.py`; `TD._gio` → `TD._time` ở `routers/tien_do.py`; `TD._don_vi_cua_phien` → `TD._session_unit` ở `routers/tien_do_bao_cao_ngay.py` (tiến độ/tổng quan/báo cáo ngày trả 500).
- Annotation pytest đỏ trong Kiểm tổng lấy đầu + đuôi mục lỗi thay vì chỉ 3500 ký tự đầu (Kiểm tổng #774/#775: traceback máy chủ bị cắt trước khung ứng dụng nên không thấy nguyên nhân 500 qua annotation).
- Sửa sót đổi tên (#1045, Kiểm tổng #773): `tracker._s`/`tio._s` → `_text` ở `trung_tam/theo_doi.py` + `routers/so_theo_doi.py` (đợt 151 đổi tên trong `tracker_io` sót caller, pytest đỏ 10 ca); `except Exception as e` → `as error` ở `scripts/may_chu/cat_giay.py` (ruff F821/F841).
- Tên tiếng Anh đợt 158 (#1045, 27/12/2026): đổi identifier cấp
  module của `ui/core/don_dang_ky.py` sang tiếng Anh
  (`create_form`, `create_notice`, `form_html`, `pdf_from_html`,
  `split_pdf`, `find_browser`, `FORM_TYPES`, `TERM_OPTIONS`,
  `ORIGIN_OPTIONS`, `PdfError`…) và cập nhật mọi caller
  (`trung_tam/`, `ui/core/`, `scripts/`, test, `bang_py.py`,
  hợp đồng giả lập `gia_lap`). Giữ nguyên khóa JSON/API/DB
  (`cac_thua`, `loai_dat`, `hom_nay`, hành động nhật ký
  `luu_ho_so`), tên hàm Rust, chuỗi hiển thị, tham số hàm.
- I18n đợt 86 (#1046, 27/12/2026): câu kết quả máy
  chủ trả ở ba màn sang theo ngôn ngữ — tạo file /
  cập nhật / lưu số nhập tay ở tab Báo cáo ngày
  (Tiến độ), chia sẻ Google Sheet ở hộp Chia sẻ dùng
  chung (Sổ theo dõi, Danh sách phân loại, Báo cáo
  ngày) và xóa theo hồ sơ / xóa ảnh đã bàn giao ở
  mục Hạn lưu (Quản trị trung tâm) (13 khóa vi/en mới
  `bcn.cau_*`/`bcn.chu_*`, `cs.cau_*`, `qthl.cau_*`;
  helper `nhanCauBaoCaoNgay` trong `bao-cao-ngay.ts`,
  `nhanCauChiaSe` mới trong `nhan-chia-se.ts`,
  `nhanCauXoaHanLuu` trong `han-luu.ts`; tên thôn/
  danh sách, email, mã hồ sơ giữ nguyên, số định dạng
  theo ngôn ngữ, câu lạ hiện nguyên văn; không đổi
  API/hành vi).
- Sửa `bang_py.py` theo tên hằng mới (27/12/2026):
  `START_WORKER_COMMAND`/`START_WORKER_MESSAGE` (máy thợ) và
  `DIR_NAME`/`FILE_NAMES` (phiên đơn) — các đợt đổi tên tiếng Anh
  26/12 đổi hằng Python nhưng chưa cập nhật script sinh
  `bang_py.rs`, làm `test_bang_hang_khop_ban_python` đỏ.
  Sinh lại `bang_py.rs` không đổi giá trị.
- Chặn ghi sheet Mỏ Thổ của Walter (26/12/2026):
  gỡ Mỏ Thổ khỏi ánh xạ `DEFAULT_TDP_FILES`
  (Python) và `TEP_TDP` (Rust) — đồng bộ tự động,
  nút đẩy Drive và quy chủ không còn đường ghi
  vào file Drive TDP Mỏ Thổ của anh nữa; dữ liệu
  hệ thống ở CSDL + file riêng của hệ thống.
  Test sheet-drive chuyển sang Ngân Xuân và khoá
  Mỏ Thổ là chưa ánh xạ.
- Tên tiếng Anh đợt 157 (#1045, 27/12/2026): đổi identifier cấp
  module của `ui/core/ban_do.py` sang tiếng Anh (`map_sets`,
  `create_set`, `load_step1`, `merge_parcels`, `parcel_status`,
  `search_by_owner`, `read_result`…) và cập nhật mọi caller
  (`trung_tam/`, `ui/core/`, `scripts/`, test, bảng ca Rust).
  Giữ nguyên khóa JSON/API/DB (`ma_to_thua`, `trang_thai`,
  `to_doi_thua`), tên route Rust `tim_theo_chu`, chuỗi hiển thị.

- I18n đợt 85 (#1046, 27/12/2026): câu lỗi + chú thích
  kiểm tên hộp Thêm xã / phường và lỗi/cảnh báo/ghi chú
  kiểm bảng thôn ở mục Thôn / TDP Quản trị địa bàn máy
  chủ trả sang theo ngôn ngữ (26 khóa vi/en mới `tdb.loi_*`/
  `tdb.ct_*`, `qtth.loi_*`/`qtth.cb_*`/`qtth.gc_*` +
  `qtth.chu_*`; helper `nhanLoiThemDiaBan`/
  `nhanChuThichThemDiaBan`/`nhanLoiThon`/`nhanCanhBaoThon`/
  `nhanGhiChuThon` trong `quan-tri.ts`, nối vào
  `HopThemDiaBan.vue`/`MucThon.vue`; tên thôn/xã, mã địa
  bàn, tờ/danh sách giữ nguyên, số định dạng theo ngôn
  ngữ, câu lạ hiện nguyên văn; không đổi API/hành vi).
- I18n đợt 84 (#1046, 27/12/2026): câu kết quả +
  cảnh báo thiếu hồ sơ khi chia phiên Rà soát OCR,
  thông báo kết quả ghi gộp bảng trả về, và cảnh báo
  sổ bàn giao hỏng ở trang Tiến độ máy chủ trả sang
  theo ngôn ngữ (11 khóa vi/en mới `rscp.da_chia`/
  `rscp.cb_thieu_ho_so`, `rsgb.tb_*`, `td.cb_so_*` +
  `td.goi_y_sao_luu_so`; helper `nhanCauChia`/
  `nhanCanhBaoChia`/`nhanThongBaoGop` trong
  `nhan-gop.ts`, `nhanCanhBaoBanGiao` trong
  `nhan-tien-do.ts`; tên phiên/bảng/file/sheet, danh
  sách rút gọn, loại lỗi giữ nguyên, câu lạ hiện
  nguyên văn, số định dạng theo ngôn ngữ). Không đổi
  API/dữ liệu/hành vi chia/gộp/bàn giao.
- Token đợt 79 (#1049, 27/12/2026): rà soát cuối hằng số JS còn
  sót — số điểm bao lồi tối đa khi vét tứ giác thẻ chụp (90, hằng
  số tại chỗ `MAX_HULL_POINTS` theo mẫu hằng số thuật toán
  `tim_giay.ts`), số mục bộ đệm thời gian tải tài nguyên trình
  duyệt (3000) và bề rộng dòng khung chờ chữ (nền 100 %, bước
  giảm 12 % theo vòng 3 dòng) còn viết thẳng tại chỗ dùng, đã
  thành hằng số dùng chung đúng giá trị cũ trong
  `ui/web/src/gioi-han.ts`; test `ui-token` khoá hằng số + quét
  toàn `src`. Phần còn lại của #1049 (lớp cấu trúc Tailwind,
  điểm ngắt `@media`/`@container`, `ease-linear`) giữ nguyên
  theo rà soát trước, đủ điều kiện xét đóng #1049 sau đợt này.
  Không đổi giao diện/API.
- I18n đợt 83 (#1046, 27/12/2026): cảnh báo chất
  lượng ảnh từng trang ở Tiếp nhận/Điện thoại, lỗi +
  cảnh báo phiên gom báo cáo Bước 5, lý do bỏ qua bảng
  + cảnh báo so sánh/ghi gộp bảng máy chủ trả sang theo
  ngôn ngữ (15 khóa vi/en mới `rsgb.ly_do_*`/`rsgb.cb_*`/
  `rsbc.gom_loi_chua_bang`, helper mới `nhan-gop.ts` +
  `nhanLoiGom`, dùng lại khóa cảnh báo ảnh/ép chạy lại/
  tên cột/lý do không xóa; nhãn bản, mã dòng, danh sách
  rút gọn, giá trị giữ nguyên, câu lạ hiện nguyên văn).
- Token đợt 78 (#1049, 27/12/2026): giới hạn lô/danh sách + đệm
  khung JS còn lại — lô sha256 hỏi tệp thiếu (500), số việc máy
  thợ tải mỗi lần (100), ký tự ngữ cảnh trích đoạn hỏi đáp (40),
  số tờ tối đa một dãy gõ tay (500), đệm dưới vùng trang khi tính
  cao khung vừa cửa sổ (36 px, cao tối thiểu tiếp nhận dùng hằng
  số 420 sẵn có) và ngưỡng chỗ trống mở danh sách chọn lưới lên
  trên (200 px) còn viết thẳng tại chỗ dùng, đã thành hằng số
  dùng chung đúng giá trị cũ trong `ui/web/src/gioi-han.ts` +
  `kich-thuoc.ts`; test `ui-token` khoá hằng số + quét toàn `src`
  không còn số viết thẳng ở các chỗ đó. Không đổi giao diện/API.
- Tối ưu workflow (#1347, 27/12/2026): Tự cập nhật
  branch chỉ cập nhật PR đã xanh Kiểm nhanh (sắp gộp),
  bỏ qua PR parked/đỏ/đang chạy để main tiến không
  kích hoạt lại CI vô ích; Kiểm nhanh setup theo khu
  vực thay đổi — job chọn test xuất nhu cầu pip/Node/
  Rust + JSON selector, job chạy test không chạy lại
  selector/fetch toàn bộ lịch sử và chỉ cài phần cần.
  Không đổi cổng gộp/tên check bắt buộc.

- I18n đợt 82 (#1046, 27/12/2026): câu + lý do hộp
  hàng loạt / đẩy Drive của thẻ thửa máy chủ trả sang
  theo ngôn ngữ — câu đã đổi/bỏ qua kèm mô tả trạng
  thái đơn/In lại, 2 lý do bỏ qua thửa, 10 lý do bỏ
  qua ô trong diff đẩy Drive (không rõ TDP, chưa có
  file/bản sao, không thấy/trùng dòng nguồn, thiếu cột,
  giá trị lạ, ô công thức, chưa đánh dấu, xung đột xóa
  trắng) + tên cột/dòng nguồn, câu đã khớp/đã đẩy kèm
  số ô (21 khóa vi/en mới `tt.hl_*`/`tt.db_*`, helper
  `nhanCauHangLoat`/`nhanLyDoHangLoat`/`nhanLyDoDiff`/
  `nhanCauDayDrive`); mã thửa/TDP/sheet/file/giá trị
  giữ nguyên, số định dạng theo ngôn ngữ, câu/lý do lạ
  hiện nguyên văn, không đổi API.
- I18n đợt 81 (#1046, 27/12/2026): tên thao tác + chi
  tiết + lý do không hoàn tác của lịch sử hồ sơ tiếp
  nhận máy chủ trả sang theo ngôn ngữ — tạo/thêm/xóa/
  xoay/sửa trang, đổi nhóm/thôn/mã, hoàn tất/mở lại,
  chép GT, tự dò thẻ GT/đọc mã bìa, dọn ảnh, hủy/
  chuyển/thu hồi/hoàn tác; mảnh thay trang cũ/từ file/
  đổi GCN ↔ GT/lên/xuống một chỗ/lấy lại ảnh gốc/trống,
  số trang GT, tên trạng thái, 8 lý do không hoàn tác
  + mẫu tên thao tác (41 khóa vi/en mới `tn.ls_*`,
  helper `nhanTenViecLs`/`nhanTenHoanTac`/
  `nhanChiTietLs`/`nhanLyDoHoanTac`). Thôn/mã/trang/
  góc giữ nguyên, câu lạ hiện nguyên văn. #1046 giữ mở.
- I18n đợt 80 (#1046, 27/12/2026): câu kiểm lô + lý
  do chuyển hồ sơ tiếp nhận máy chủ trả sang theo
  ngôn ngữ — chưa có trang GCN/GT, trùng mã trong
  ngày, trạng thái trùng/lỗi chuyển, 11 lý do cần
  kiểm mã, mã sai dạng, số trang GCN/GT, lời nhắc
  chất lượng ảnh từng trang, lý do không chuyển được
  (29 khóa vi/en mới `tn.kl_*`/`tn.ly_do_*`, helper
  `nhanCauKiemLo`/`nhanLyDoChuyen`/`nhanLyDoKiemMa`;
  trang Điện thoại thôi hiện mã lý do thô). Giờ/thôn/
  mã/phiên giữ nguyên, câu lạ hiện nguyên văn. #1046
  giữ mở.
- I18n đợt 79 (#1046, 27/12/2026): câu chưa có máy thợ
  nhận việc + lý do 9router không sẵn sàng máy chủ/
  máy thợ trả sang theo ngôn ngữ — máy thợ im hơn 10
  phút, đăng ký Gmail khác, máy này chưa chạy máy thợ,
  chưa có máy thợ nào (kèm câu bật máy thợ), chưa có
  khóa/không kết nối được/HTTP/không kiểm được (10
  khóa vi/en mới `vmt.chua_may_tho_*`/`vmt.router_*`,
  helper `nhanCauChuaMayTho`/`nhanLyDoRouter`). Tên
  máy/URL/tên khóa/lệnh giữ nguyên, câu lạ hiện nguyên
  văn. #1046 giữ mở.

- Token đợt 77 (#1049, 27/12/2026): thời gian thông báo + thử
  lại/đồng bộ JS còn lại — thời gian/số thông báo nổi tối đa
  (5000 ms, 5/2), giây hiện thông báo mặc định/dài/ngắn (5/8/4),
  nhịp chờ khung + thử lại tripod điện thoại (100/2000 ms, 20
  lượt, camera lý tưởng 4096×3072) và cách tối thiểu tự đồng bộ
  Drive thẻ thửa (60.000 ms) còn viết thẳng tại chỗ dùng, đã
  thành hằng số dùng chung đúng giá trị cũ trong
  `ui/web/src/thoi-gian.ts` + `gioi-han.ts` + `kich-thuoc.ts`;
  test `ui-token` khoá hằng số + quét toàn `src` không còn số
  viết thẳng ở các chỗ đó. Không đổi giao diện/API.
- I18n đợt 78 (#1046, 27/12/2026): câu tiến độ việc
  máy chủ / máy thợ báo (`thong_bao`) sang theo ngôn
  ngữ — Máy chủ đang chạy Bước 1, dựng báo cáo Excel,
  lấy hồ sơ GCN/GT từ kho, OCR/kéo hồ sơ, tải vùng
  tạm, chạy Bước 4/script, đẩy kết quả/dữ liệu, đọc
  mã/đổi tên/gửi kế hoạch và câu việc về hàng đợi
  (16 khóa vi/en mới `vmt.tb_*`, helper
  `nhanThongBaoViec`). Tên script giữ nguyên, số định
  dạng theo ngôn ngữ, câu lạ hiện nguyên văn; hiện ở
  bảng việc, nhật ký việc, khung Bước 1 và câu xuất
  báo cáo. #1046 giữ mở.

- I18n đợt 77 (#1046, 27/12/2026): ô số + gợi ý + câu
  tình trạng Bước 4 OCR máy chủ trả sang theo ngôn ngữ
  — nhãn Hồ sơ/Đã OCR/Chưa OCR xong/Đã làm (Biểu 1)/
  Có PDF mới/Chờ OCR, gợi ý ba ô phụ và câu đơn vị/
  thôn (thường, chưa OCR xong, không cần OCR, ép chạy
  lại, đơn ĐKĐĐ; 19 khóa vi/en mới). Số/tên phiên/tên
  danh sách giữ nguyên, câu lạ hiện nguyên văn, giá
  trị gốc để tra ô số không đổi. #1046 giữ mở.
- Token đợt 76 (#1049, 27/12/2026): số dòng/mục khung chờ
  (skeleton) JS còn lại — thang 3/4/5/6, mặc định 8, 10 và 12
  ở KhungCho (mặc định, ô số/thanh tổng quan, ô lọc), các trang
  truyền `:dong` và skeleton thẻ chụp/lịch sử/tiếp nhận còn viết
  thẳng tại chỗ dùng, đã thành hằng số dùng chung đúng giá trị cũ
  trong `ui/web/src/gioi-han.ts`; test `ui-token` khoá hằng số +
  quét toàn `src` không còn số viết thẳng ở các chỗ đó. Không đổi
  giao diện/API.
- Token đợt 75 (#1049, 27/12/2026): giới hạn nhập liệu + số dòng
  ô chữ JS còn lại — độ dài mã ĐVHC (5), ghi chú bàn giao (300),
  kỳ báo cáo ngày (80), số máy OCR tối đa (8), workers OCR mặc
  định (4) và số dòng textarea ghi chú/thôn cũ/điền nhanh/thông
  báo/nơi nhận (3/2/6/3/2) còn viết thẳng tại chỗ dùng, đã thành
  hằng số dùng chung đúng giá trị cũ trong `ui/web/src/gioi-han.ts`;
  test `ui-token` khoá hằng số + quét toàn `src` không còn số viết
  thẳng ở các chỗ đó. Không đổi giao diện/API.
- Token đợt 74 (#1049, 27/12/2026): hình học phóng ảnh/in/bản đồ/ký
  JS còn lại — tỉ lệ phóng khung xem ảnh (0,05–8, bước 1,25/0,8, nhấp
  đúp ×2, lăn tối đa ×1,2, tới ô ×4/×3, đệm/lề hộp), cao khung in
  (400/200), tỉ lệ điểm ảnh canvas nhãn bản đồ (tối đa 2), giới hạn
  thanh vuốt so sánh (2–98 %) và bề dày nét ký (2,8–4,5, mẫu số 70)
  còn viết thẳng tại chỗ dùng, đã thành hằng số dùng chung đúng giá
  trị cũ trong `ui/web/src/kich-thuoc.ts`; test `ui-token` khoá hằng
  số + quét toàn `src` không còn số viết thẳng ở các chỗ đó. Không
  đổi giao diện/API.
- Token đợt 73 (#1049, 27/12/2026): giới hạn hiển thị
  JS còn lại — số mục liệt kê tối đa trong thông
  báo/mô tả (5/10/20), số việc máy thợ gần nhất (30),
  số ký tự chép lỗi (4000) và cỡ logo thanh bên/đăng
  nhập (24/40) còn viết thẳng tại chỗ dùng, đã thành
  hằng số dùng chung đúng giá trị cũ trong
  `src/gioi-han.ts` + `src/kich-thuoc.ts` (cắt chuỗi
  ngày ISO `slice(0, 10)` là định dạng ngày, giữ
  nguyên). Test `ui-token` khoá hằng số + quét toàn
  src không còn số viết thẳng ở giới hạn hiển thị/cỡ
  logo. Không đổi giao diện/API. #1049 giữ mở tới khi
  xét đóng.
- I18n đợt 76 (#1046, 27/12/2026): chuỗi máy chủ màn
  Đổi tên theo mã GCN sang theo ngôn ngữ — tình trạng
  + ghi chú dòng kế hoạch, tóm tắt kế hoạch, chú thích,
  xem trước, tóm tắt + kết quả nhật ký đọc mã, kết quả
  nhật ký đổi tên, câu thành công/lỗi/cảnh báo sau việc
  và dòng cấu hình máy thợ (105 khóa vi/en mới). Tên
  file/mã/số giữ nguyên, câu lạ hiện nguyên văn, giá
  trị gốc để chọn/sửa/gửi máy chủ không đổi. #1046
  giữ mở.

- Token đợt 72 (#1049, 27/12/2026): kích thước JS còn
  lại — chiều cao khung bảng/log/bản đồ, bề rộng cột
  theo ngày và tỉ lệ/cao tối thiểu SplitPane truyền qua
  prop số trực tiếp còn viết thẳng tại chỗ dùng, đã
  thành hằng số dùng chung đúng giá trị cũ trong
  `src/kich-thuoc.ts`; trễ tooltip 150 dùng chung
  `TRE_TOOLTIP_MS` trong `src/thoi-gian.ts` (App + Nhập
  đơn). Test `ui-token` khoá hằng số + quét toàn src
  không còn số viết thẳng ở prop kích thước/trễ
  tooltip. Không đổi giao diện/API. #1049 giữ mở tới
  khi xét đóng.
- Token đợt 71 (#1049, 27/12/2026): độ trễ/nhịp JS còn
  lại — gộp nạp/tìm/lưu nháp, xoá dấu đã chép, đo khung
  in, cập nhật bản đồ, nhịp một giây và thu hồi URL tải
  xuống còn số viết thẳng ở `setTimeout`/`setInterval`
  toàn src, đã thành hằng số dùng chung đúng giá trị cũ
  trong `src/thoi-gian.ts` (JS nhận số mili giây trực
  tiếp, không đọc `var()` CSS; trễ 0 chờ lượt dựng kế
  tiếp giữ literal). Test `ui-token` khoá hằng số + quét
  toàn src không còn số viết thẳng ở độ trễ. Không đổi
  giao diện/API. #1049 giữ mở tới khi xét đóng.
- Token đợt 70 (#1049, 27/12/2026): hình học JS còn lại
  ngoài Leaflet/biểu đồ — mức phóng bản đồ (mặc định 17,
  tối đa 22, nhảy xứ đồng), rộng cột STT + cao/đệm dòng
  cuộn ảo bảng sửa được, rộng nút Google, cao mặc định
  khung bản đồ/log, thời gian/số thông báo nổi và trễ
  tooltip còn số viết thẳng, đã thành hằng số JS đúng giá
  trị cũ (Leaflet/TanStack/Google/Nuxt UI nhận số trực
  tiếp, không đọc `var()` CSS). Kèm sửa khai báo CSS hỏng
  `padding-top:0var(--gtdd-khoang-60)` ở thanh bên thu
  gọn (trình duyệt bỏ qua) thành
  `padding-top: var(--gtdd-khoang-60)` đúng đệm trên
  60px dự định. Test `ui-token` khoá hằng số + quét toàn
  src không còn số viết thẳng ở các chỗ trên và không
  khai báo nào dính số vào `var()`. Không đổi API.
  #1049 giữ mở tới khi xét đóng.
- Token đợt 69 (#1049, 27/12/2026): hình học biểu đồ
  còn lại — cao biểu đồ (cột ngang tối thiểu 220, mỗi
  hàng 28, mặc định 260), khe cột, đệm trục bảng/điểm,
  độ dày đường và tỉ lệ nhạt màu bản "(đơn)" còn số
  viết thẳng trong `bieu-do.ts`, đã thành hằng số JS
  đúng giá trị cũ (TanStack Charts nhận số trực tiếp,
  không đọc `var()` CSS). Test `ui-token` khoá hằng số
  + quét toàn src không còn số viết thẳng ở
  inset/strokeWidth/đệm trục biểu đồ. Không đổi giao
  diện/API. #1049 giữ mở tới khi xét đóng.

- I18n đợt 75 (#1046, 27/12/2026): lý do không xóa dòng
  + cảnh báo phiên Ép chạy lại Rà soát OCR máy chủ trả
  sang theo ngôn ngữ ở dải báo đầu trang, hộp xóa dòng
  và cột Lưu ý màn Gộp bảng (5 khóa vi/en mới). Mã
  dòng/hồ sơ giữ nguyên, câu lạ hiện nguyên văn.
  #1046 giữ mở.

- Tên tiếng Anh đợt 156 (#1045, 27/12/2026): hai mô-đun
  `ui/core/huong_dan.py` + `tien_do.py` — định danh nội bộ sang
  tiếng Anh (hàm `_question_markdown`, biến
  `area_path`/`parts`/`title`/`first`/`words`/`group`/`items`/`question`/`answer`/`key`;
  hàm
  `_time`/`_subdirs`/`_tracker_rows`/`_session_unit`/`_read_sheet`/`_sheet_key`/`_step1_parcels`,
  biến
  `header`/`status`/`positions`/`candidates`/`report_dir`/`log_dir`/`check`/`when`/`unit`/`group`/`owned_sheet`/`unowned_sheet`/`owned`/`unowned`/`log_entry`/`results`/`items`/`hamlet_of`/`sheet_of`/`add_sheet3`/`main_rows`/`outside`/`sheet`/`row`/`tracker`/`sort_rows`/`merge_sheet3`/`merged`/`hamlet`/`include_empty`/`old`/`target`/`result`/`total`/`parcel_count`/`classification`/`owned_count`/`sentences`/`report`/`waiting`/`hamlet_name`/`review`/`field`/`checked`/`marks`/`events`/`periods`/`counts`/`cumulative`/`snapshot_dir`/`last`/`previous`/`table`/`cell`/`column`).
  Tên file, hàm/hằng công khai, hàm
  `_khong_dau`/`_co_ten`/`_bao_cao`/`_json` (nơi khác/test gọi trực
  tiếp), tham số kwarg, khóa dict/JSON, thuộc tính/kwarg gọi ra
  ngoài, chuỗi tiếng Việt và hành vi giữ nguyên.
- Token đợt 68 (#1049, 27/12/2026): kiểu nét / hình học
  nhãn Leaflet còn lại — độ dày viền, độ mờ tô, nét đứt,
  ô nhãn thửa/xứ đồng/tờ, tầng pane và lề khung nhìn của
  bản đồ + bản in còn số viết thẳng trong
  `ban-do-leaflet.ts`/`in-to.ts`, đã thành hằng số JS
  đúng giá trị cũ (Leaflet nhận số trực tiếp, không đọc
  `var()` CSS; bản in nhân hệ số nét in trên cùng hằng
  số thay vì chép số riêng). Test `ui-token` khoá hằng
  số + quét toàn src không còn số viết thẳng ở kiểu
  nét/ô nhãn Leaflet. Không đổi giao diện/API. #1049 giữ
  mở, xét tiêu chí đóng ở đợt sau.
- I18n đợt 74 (#1046, 27/12/2026): tên cột Rà soát OCR
  máy chủ trả (30 cột dữ liệu) sang theo ngôn ngữ ở nhãn
  form một dòng + tiêu đề lưới Bảng, gồm gợi ý cột thửa
  (30 khóa vi/en mới, dạng ngắn cũ dùng lại khóa). Chữ
  cột và giá trị ô giữ nguyên, tên cột lạ hiện nguyên
  văn. #1046 giữ mở.
- Token đợt 67 (#1049, 27/12/2026): giá trị thân
  `@keyframes` còn lại — spin/pulse/ping/bounce trong
  `main.css` còn góc quay 360deg, độ mờ 0.5, tỉ lệ phóng 2,
  độ nảy dọc -25% và đường cong cubic-bezier(0.8, 0, 1, 1)
  viết thẳng, đã qua token `--gtdd-xoay-360`/
  `--gtdd-phong-loang-2`/`--gtdd-nay-doc`/
  `--gtdd-nay-xuong` đúng mặc định Tailwind 4; độ mờ 50/0
  và ease-out dùng chung `--gtdd-do-mo-50`/
  `--gtdd-do-mo-0`/`--gtdd-di-ra`.
  Mốc phần trăm của selector giữ literal vì selector
  `@keyframes` không nhận `var()`. Test `ui-token` khoá
  token + quét mọi `@keyframes` trong src không còn literal
  số trong khai báo. Không đổi giao diện/API. #1049 giữ
  mở, xét tiêu chí đóng ở đợt sau.
- I18n đợt 73 (#1046, 27/12/2026): giá trị dòng ba bảng
  phụ cuối file Báo cáo ngày sang theo ngôn ngữ — nhãn +
  giải thích bảng Lưu ý (gồm câu khai tờ lồng trong giải
  thích tờ chưa gán thôn, cả bản quản trị lẫn bản đóng
  gói) và "(chưa khai)"/"(cả địa bàn)" hai bảng kia (26
  khóa vi/en mới). Tên thôn, danh sách tờ và số giữ
  nguyên, câu lạ hiện nguyên văn. #1046 giữ mở.
- Token đợt 66 (#1049, 27/12/2026): trang đo bảng + bề mặt tĩnh
  còn lại — `scripts/do-bang/do-bang.ts` ngoài src nhưng đã nạp
  `main.css`, còn khung lưới 620px và khung đo 1400px viết thẳng
  trong inline style, đã qua token `--gtdd-khoang-620`/
  `--gtdd-khoang-1400` đúng giá trị cũ để số đo so được với các
  lượt trước, không đổi giao diện/API. Build trang đo lộ lỗi
  thật: 4 comment trong `main.css` chứa dấu đóng sớm (mẫu lớp
  `max-w-*/min-w-*`, `border-*/`, `flex-*/` hai chỗ) làm
  LightningCSS lỗi tại đó và CSS sinh ra rơi 276 khai báo token
  `:root` (kể cả `--gtdd-chinh` sáng, `--gtdd-khoang-4`,
  `--gtdd-khoang-356`) dù test đọc thẳng `main.css` vẫn xanh —
  đã viết cách ra (`max-w-* / min-w-*`…), build lại đủ 843/843
  token `:root`, test khoá mẫu đóng sớm trong mọi CSS/Vue.
  Test `ui-token` mở rộng kiểm kê token khai/dùng + arbitrary
  số sang `scripts`, và rà
  `index.html` + `public` + `scripts`: không bề mặt chạy nào còn
  màu/độ dài cứng ngoài `favicon.svg` tĩnh (không đọc được
  `var()` của trang, hai màu khoá khớp `--gtdd-chinh`/
  `--gtdd-trang`, hình học là hệ toạ độ riêng của SVG). #1049
  giữ mở, xét tiêu chí đóng ở đợt sau.
- I18n đợt 72 (#1046, 27/12/2026): chú thích + nhãn cột
  ba bảng phụ cuối file Báo cáo ngày (Tờ bản đồ thôn cũ /
  Quy đổi tờ bản đồ / Lưu ý) sang theo ngôn ngữ, gồm hai
  vế tùy chọn của chú thích (16 khóa vi/en mới, cột Thôn /
  TDP + Lưu ý dùng lại khóa cũ). Tên thôn/xã, ngày giữ
  nguyên, câu/cột lạ hiện nguyên văn. #1046 giữ mở.
- Token đợt 65 (#1049, 27/12/2026): rà soát cuối toàn cục —
  arbitrary số cuối cùng ngoài src là toast trong
  `vite.config.ts` (thẻ 356px, trần 92vw, chữ tiêu đề
  13.5px, biểu tượng 18px) đã qua token
  `--gtdd-khoang-356`/`--gtdd-khoang-92-vw`/
  `--gtdd-co-chu-13-5`/`--gtdd-khoang-18`, không đổi giao
  diện/API. Sửa kiểm kê khối `@theme` ghi sai 468 thành 446
  ánh xạ đúng thực tế (468 là tổng toàn file `main.css`,
  test `ui-token` trên main đang đỏ 1 ca vì số này). Test
  khoá rà soát cuối: mọi token `--gtdd-*` khai đều có nơi
  dùng qua `var()` trừ 5 mốc điểm ngắt tham chiếu, mọi
  `var()` dùng đều đã khai trừ 2 biến chiều cao SplitPane
  khai lúc chạy, và không lớp arbitrary nào còn số cứng
  trong src + `vite.config.ts` (còn lại chỉ biến `--ui-*`
  của Nuxt UI, `data-[...]` và `inherit`). #1049 giữ mở,
  xét tiêu chí đóng ở đợt sau.
- I18n đợt 71 (#1046, 27/12/2026): nhãn máy chủ tab Báo
  cáo ngày sang theo ngôn ngữ — bảy dòng loại đất của
  bảng thôn (dòng chưa khớp dùng lại khóa cũ), tên ba
  bảng phụ cuối file và câu ghi chú cách tính Tổng phân
  khai kèm chi tiết lý do chưa khớp (18 khóa vi/en mới).
  Số giữ nguyên cách ghi máy chủ, nhãn/câu lạ hiện
  nguyên văn. #1046 giữ mở.
- I18n đợt 70 (#1046, 27/12/2026): giá trị dòng bốn bảng
  trang Tiến độ sang theo ngôn ngữ — nhóm đất + Tổng
  (Phân loại Bước 1), "(chưa gán thôn)" (Theo thôn/tờ),
  cột đơn + đạt/chưa đạt + câu việc tiếp theo (Hồ sơ OCR
  theo thôn), chuỗi kèm số + chưa có sổ/dữ liệu (Mọi địa
  bàn) (19 khóa vi/en mới, nhóm dùng lại khóa đợt 69).
  Tên thôn/địa bàn, số, ngày giờ giữ nguyên, câu lạ hiện
  nguyên văn. #1046 giữ mở.
- Token đợt 64 (#1049, 27/12/2026): rà soát cuối điểm ngắt —
  đã thử ánh xạ 5 `--breakpoint-*` còn lại của `theme.css`
  Tailwind 4 sang token và build thật: Tailwind sinh
  `@media (width >= var(...))` không hợp lệ, LightningCSS báo
  lỗi, build đỏ, nên 5 điểm ngắt mặc định (40/48/64/80/96rem)
  là ngoại lệ duy nhất còn lại (414/419 biến đã qua token ở
  đợt 63), không đổi giao diện/API. Test `ui-token` khoá kiểm
  kê biến thể điểm ngắt (`sm`/`md`/`lg`/`xl`/`max-sm`/
  `max-lg`/`max-2xl`), `@media`/`@container` cứng toàn src
  (859px, 1023px, container nd-form 440/520/640px,
  pointer/reduced-motion/print) và `ease-linear` 0 chỗ dùng;
  giữ kiểm kê cuối khối `@theme` 468 ánh xạ đúng thực tế trên head đã gộp main. #1049 giữ mở, xét tiêu
  chí đóng ở đợt sau.
- I18n đợt 69 (#1046, 27/12/2026): nhãn máy chủ của biểu
  đồ trang Tiến độ + tab Theo thời gian sang theo ngôn
  ngữ — loại/trục/nhóm bốn biểu đồ (kể cả nhóm đất,
  "(chưa gán thôn)"), nhãn + đơn vị sự kiện, trục cộng
  dồn, chỉ số mốc, cột bảng tăng theo kỳ, câu một mốc
  và chú thích kỳ (24 khóa vi/en mới, còn lại dùng lại
  khóa td.cot_*). Tên thôn/nhãn kỳ giữ nguyên, nhãn lạ
  hiện nguyên văn. #1046 giữ mở.
- I18n đợt 68 (#1046, 27/12/2026): gợi ý dài của sáu ô
  số trang Tiến độ + câu địa bàn chưa có kết quả bước
  nào sang theo ngôn ngữ (11 khóa vi/en mới; câu kèm số
  tách số giữ nguyên cách ghi máy chủ). Tiếng Việt
  nguyên văn, gợi ý/câu lạ hiện nguyên văn. #1046 giữ mở.
- Token đợt 63 (#1049, 27/12/2026): mặc định phông còn lại + rà
  soát cuối — đặc trưng/biến thể phông preflight
  (`--default-font-feature-settings`/
  `--default-font-variation-settings` và bản mono) qua token
  `--gtdd-dac-trung-phong-mac-dinh`/
  `--gtdd-bien-the-phong-mac-dinh` (giá trị `normal`, đúng mặc
  định Tailwind 4), giữ nguyên tên lớp, không đổi giao diện/API.
  Đối chiếu `theme.css` Tailwind 4: 414/419 biến mặc định đã qua
  token, chỉ còn 5 `--breakpoint-*` giữ nguyên vì điều kiện
  `@media` không nhận `var()`; lớp cấu trúc
  `col-span`/`row-span`/`col-start`/`row-start`/`flex-1`/
  `flex-none`/`shrink`/`grow` và `ease-linear` không có thang
  `@theme` nên giữ nguyên. Test `ui-token` khoá ánh xạ, kiểm kê
  cuối khối `@theme` (468 ánh xạ) + kiểm kê lớp cấu trúc toàn
  src. #1049 giữ mở, xét tiêu chí đóng ở đợt sau.
- I18n đợt 67 (#1046, 27/12/2026): nhãn máy chủ của sáu ô
  số + thanh trang Tiến độ sang theo ngôn ngữ — nhãn ô
  (Thửa Bước 1/Hồ sơ quét/Đã OCR/Dòng đã kiểm/Báo cáo
  Bước 5/Đã thu GCN (sổ), dùng lại khóa td.cot_* + 1 khóa
  mới), dòng phụ (còn N cần quy chủ/còn N/N hồ sơ đã bàn
  giao/+N ngoài phân loại, 4 khóa mới), chữ thanh (Quy
  chủ/Hồ sơ đã nộp/OCR hồ sơ/Rà soát OCR/Bàn giao) và chú
  thích thanh (10 khóa mới). Tiếng Việt nguyên văn, nhãn
  lạ hiện nguyên văn; gợi ý dài của ô số còn nguyên văn,
  để đợt sau. #1046 giữ mở.

- Token đợt 62 (#1049, 27/12/2026): hoàn thiện màu biểu đồ —
  `blue/violet/amber/rose/cyan` bổ sung 45 bậc còn lại
  (50/100/200/300/600/700/800/900/950; 400/500 đã ánh xạ đợt 55)
  sang token `--gtdd-xanh-duong-*`/`--gtdd-tim-*`/
  `--gtdd-ho-phach-*`/`--gtdd-hong-*`/`--gtdd-luc-lam-*` (giá trị
  oklch chép nguyên mặc định Tailwind 4), giữ nguyên tên lớp,
  không đổi giao diện/API; sau đợt này toàn bộ họ màu mặc định
  Tailwind 4 đã qua token đủ bậc 50–950. Test `ui-token` khoá
  ánh xạ đủ 55 bậc + kiểm kê lớp màu biểu đồ toàn src.
  #1049 giữ mở.

- I18n đợt 66 (#1046, 27/12/2026): nhãn máy chủ còn hiện
  nguyên văn ở ba màn sang theo ngôn ngữ — trạng thái hồ sơ
  ở mục Hồ sơ trang Điện thoại (chip Đã chuyển/Đã hủy + câu
  không chụp thêm, dùng lại khóa chup.tt_*), nút chính hộp
  Thêm xã / phường Quản trị (Chuyển sang/Đưa lại, thêm 2
  khóa vi/en; Tạo địa bàn/không nút vẫn Lưu) và tiêu đề cột
  Tên thôn/Tên TDP bảng Báo cáo ngày (thêm 2 khóa vi/en,
  trước bản English hiện "thôn name"/"TDP name"). Giá trị
  gốc máy chủ giữ nguyên, nhãn lạ hiện nguyên văn.
  #1046 giữ mở.

- Token đợt 61 (#1049, 27/12/2026): bảng màu còn lại cuối cùng —
  `taupe/mauve/mist/olive` đủ bậc 50–950 ánh xạ `@theme` sang
  token `--gtdd-nau-xam-*`/`--gtdd-tim-khoi-*`/
  `--gtdd-suong-mu-*`/`--gtdd-xanh-reu-*` (giá trị oklch chép
  nguyên mặc định Tailwind 4), giữ nguyên tên lớp, không đổi
  giao diện/API; đây là 4 họ màu cuối của bảng màu mặc định
  Tailwind 4. Test `ui-token` khoá ánh xạ + kiểm kê lớp màu
  còn lại toàn src. #1049 giữ mở.
- I18n đợt 65 (#1046, 27/12/2026): nhãn trạng thái máy chủ còn
  hiện nguyên văn sang theo ngôn ngữ — trạng thái file .dgn ở
  mục Bộ bản đồ Quản trị (Đã đọc/Chưa đọc/Cần đọc lại/Đang
  đọc…/Lỗi, thêm 5 khóa vi/en; ô bảng + ô lọc trạng thái) và
  trạng thái dòng Rà soát OCR (Chưa kiểm/Đã kiểm/Loại bỏ dùng
  lại khóa FormDong; ô lọc trạng thái, nhãn ô chọn Dòng, cột
  Trạng thái bảng Dòng thêm ở So sánh/Gộp bảng). Giá trị gốc
  tiếng Việt giữ nguyên để lọc/gửi máy chủ, trạng thái lạ hiện
  nguyên văn. #1046 giữ mở.

- Token đợt 60 (#1049, 27/12/2026): bảng màu xám còn lại —
  `slate/gray/zinc/stone` đủ bậc 50–950 ánh xạ `@theme` sang
  token `--gtdd-da-phien-*`/`--gtdd-xam-tro-*`/`--gtdd-kem-*`/
  `--gtdd-da-*` (giá trị oklch chép nguyên mặc định
  Tailwind 4), giữ nguyên tên lớp, không đổi giao diện/API;
  bảng màu còn lại (taupe/mauve/mist/olive) để đợt sau.
  Test `ui-token` khoá ánh xạ + kiểm kê lớp màu xám toàn src.
  #1049 giữ mở.
- Token đợt 59 (#1049, 27/12/2026): bảng màu tím/hồng còn lại —
  `indigo/purple/fuchsia/pink` đủ bậc 50–950 ánh xạ `@theme` sang
  token `--gtdd-xanh-tim-*`/`--gtdd-tia-*`/`--gtdd-van-anh-*`/
  `--gtdd-phan-hong-*` (giá trị oklch chép nguyên mặc định
  Tailwind 4), giữ nguyên tên lớp, không đổi giao diện/API;
  bảng màu còn lại (slate/gray/zinc/stone, taupe/mauve/mist/
  olive) để đợt sau. Test `ui-token` khoá ánh xạ + kiểm kê lớp
  màu tím/hồng toàn src. #1049 giữ mở.
- I18n đợt 64 (#1046, 27/12/2026): nhãn trạng thái máy chủ còn
  hiện nguyên văn sang theo ngôn ngữ — 8 trạng thái phân loại
  thửa (Đã xác minh/Có chủ/Chưa có chủ/Đất UBND/Cần rà soát/
  Khác/Không có trong danh sách phân loại/TDP khác) thêm khóa
  vi/en; chip thẻ thửa, chip Đơn, danh sách thửa của chủ, cột
  Sheet bảng Cần quy chủ, tooltip + chú giải + dòng tìm thửa
  bản đồ hiện nhãn trạng thái đơn/In lại/phân loại qua helper
  mới. Giá trị gốc tiếng Việt giữ nguyên để so sánh/gửi máy
  chủ, trạng thái lạ hiện nguyên văn. La bàn bản in tờ dùng
  khóa chữ Bắc (en "N") như la bàn trên bản đồ. #1046 giữ mở.

- Token đợt 58 (#1049, 27/12/2026): bảng màu xanh còn lại —
  `green/emerald/teal/sky` đủ bậc 50–950 ánh xạ `@theme` sang
  token `--gtdd-xanh-la-*`/`--gtdd-ngoc-luc-*`/
  `--gtdd-mong-ket-*`/`--gtdd-xanh-troi-*` (giá trị oklch chép
  nguyên mặc định Tailwind 4), giữ nguyên tên lớp, không đổi
  giao diện/API; bảng màu còn lại (indigo/purple/fuchsia/pink,
  slate/gray/zinc/stone, taupe/mauve/mist/olive) để đợt sau.
  Test `ui-token` khoá ánh xạ + kiểm kê lớp màu xanh toàn src.
  #1049 giữ mở.
- I18n đợt 63 (#1046, 27/12/2026): nhãn cột viết tắt còn cứng
  sang khóa vi/en — tiêu đề STT lưới hồ sơ/Báo cáo ngày/Nhập đơn
  dùng lại khóa `bang.stt` (en "No."), cột Sheet Đối chiếu chủ,
  cột PL/DT (m²) lưới thửa (en "Cls"/"Area (m²)"), cột File Bộ
  bản đồ, cột Gmail Thiết bị, chữ <Mã>.pdf Đổi tên (en
  "<Code>.pdf") và nhãn Tripod/GCN/GT Tiếp nhận. Tiếng Việt
  nguyên văn, mã loại GCN/GT và ID giữ nguyên; test kiểm kê
  chặn chữ cứng trong template và nhãn cột `nhan: '…'` mới
  ngoài danh sách giữ riêng (Bá Nin + ID). #1046 giữ mở.

- Token đợt 57 (#1049, 27/12/2026): bảng màu ấm còn lại —
  `red/orange/yellow/lime` đủ bậc 50–950 ánh xạ `@theme` sang
  token `--gtdd-do-*`/`--gtdd-cam-*`/`--gtdd-vang-*`/
  `--gtdd-chanh-*` (giá trị oklch chép nguyên mặc định
  Tailwind 4), giữ nguyên tên lớp, không đổi giao diện/API;
  bảng màu còn lại (green/emerald/teal/sky/indigo/purple/
  fuchsia/pink, slate/gray/zinc/stone, taupe/mauve/mist/olive)
  để đợt sau. Test `ui-token` khoá ánh xạ + kiểm kê lớp màu ấm
  toàn src. #1049 giữ mở.
- I18n đợt 62 (#1046, 27/12/2026): nhãn còn cứng cuối template
  sang 7 khóa vi/en mới — chữ File ở dòng ZIP Đưa hồ sơ quét lên,
  cột/nút File .dgn Bộ bản đồ, nút Word/PDF Phiếu kê thửa, nút
  Drive Báo cáo Rà soát OCR, nhãn Gmail Quản trị người dùng và
  placeholder dd/mm/yyyy lưới hồ sơ. Tên thương hiệu và định
  dạng ngày giữ nguyên hai ngôn ngữ; test kiểm kê chặn thuộc
  tính nhãn/title/placeholder/aria-label cứng mới ngoài danh
  sách giữ riêng (Bá Nin + ví dụ số/mã mẫu). #1046 giữ mở.

- Token đợt 56 (#1049, 27/12/2026): thang lưới + phông mặc định
  còn lại — cột `grid-cols-7/8/9/11/12/none/subgrid` và hàng
  `grid-rows-1…12/none/subgrid` ánh xạ `@theme` sang token
  `--gtdd-luoi-*`/`--gtdd-hang-luoi-*` (mẫu `repeat(n, minmax(0,
  1fr))` chép nguyên mặc định Tailwind 4), phông mặc định
  preflight trỏ thẳng token phông sans/mono đợt 49/50, giữ nguyên
  tên lớp, không đổi giao diện/API; `col-span`/`row-span`/
  `flex-1`/`shrink-0` không có thang `@theme` nên giữ nguyên. Test
  `ui-token` khoá ánh xạ + kiểm kê lưới toàn src. #1049 giữ mở.
- I18n đợt 61 (#1046, 27/12/2026): định dạng số/ngày giờ hiển thị
  theo ngôn ngữ đang chọn — helper `dinhDangSo`/`dinhDangNgayGio`
  (vi → vi-VN, en → en-US/en-GB) thay các chỗ cố định `vi-VN` ở
  việc tồn, vỏ ứng dụng, in tờ bản đồ, bảng/biểu đồ dùng chung,
  Bước 1/máy thợ, Báo cáo Rà soát OCR, Sổ theo dõi, Báo cáo ngày
  Tiến độ và giờ Nhập đơn. Bản vi giữ nguyên từng ký tự; số gửi
  máy chủ, sắp xếp/chữ thường tiếng Việt và định dạng dd/mm/yyyy
  tự ghép (Nhật ký Quản trị) giữ nguyên. #1046 giữ mở.

- Token đợt 55 (#1049, 27/12/2026): màu biểu đồ Nuxt UI —
  `--ui-chart-2…6` lấy `blue/violet/amber/rose/cyan` bậc 500
  (sáng) và 400 (tối) kèm fallback oklch cứng, ánh xạ 10 bậc đó
  `@theme` sang token `--gtdd-xanh-duong-*`/`--gtdd-tim-*`/
  `--gtdd-ho-phach-*`/`--gtdd-hong-*`/`--gtdd-luc-lam-*` (giá trị
  chép nguyên mặc định Tailwind 4), giữ nguyên tên lớp, không
  đổi giao diện/API; bảng màu Tailwind còn lại chưa nơi nào dùng
  nên giữ nguyên. Test `ui-token` khoá ánh xạ + kiểm kê lớp màu
  toàn src. #1049 giữ mở.
- I18n đợt 60 (#1046, 27/12/2026): thẻ thửa bản đồ còn sót (tiêu đề
  Bước 1, tên cột Tên chủ/Ghi chú trong gợi ý quy chủ) và placeholder
  ví dụ Quản trị địa bàn (thôn cũ, tên tỉnh, tên xã/phường) sang 6
  khóa vi/en mới. Tiếng Việt nguyên văn, tên cột sheet và giá trị
  gửi máy chủ giữ nguyên.

- Token đợt 54 (#1049, 27/12/2026): mặc định Tailwind còn lại —
  bậc neutral 50/300/500/600 (đủ thang neutral 50–950), bóng chữ
  `text-shadow-2xs/xs/sm/md/lg`, mặc định trần `blur`/`shadow`/
  `drop-shadow`/`rounded` và `max-w-prose` ánh xạ `@theme` sang
  token `--gtdd-xam-*`/`--gtdd-bong-chu-*`/`--gtdd-bong-do`/
  `--gtdd-khung-chua-van-ban` (giá trị chép nguyên mặc định
  Tailwind 4; `blur`/`shadow`/`rounded` trần dùng chung token
  `blur-sm`/`shadow-sm`/bo góc 4px sẵn có), giữ nguyên tên lớp,
  không đổi giao diện/API. Test `ui-token` khoá ánh xạ + kiểm kê
  neutral toàn src. #1049 giữ mở.
- I18n đợt 59 (#1046, 27/12/2026): nhãn nhóm kết quả tìm toàn cục
  Ctrl K và cảnh báo trùng xuyên trang dùng tên trang theo ngôn ngữ
  (`tenTrang`) thay tiêu đề tiếng Việt cứng; dòng hồ sơ trang
  Điện thoại ghi trạng thái theo mã qua 4 khóa `chup.tt_*` vi/en
  mới (mã lạ giữ tên máy chủ trả). Giá trị/mã gửi máy chủ giữ
  nguyên.

- Token đợt 53 (#1049, 27/12/2026): thang hiệu ứng + container
  Tailwind còn lại `max-w-3xs/2xs/xs/7xl`, `font-serif`,
  `animate-ping/bounce`, `blur-md…3xl`, `inset-shadow-2xs/xs/sm`,
  `drop-shadow-xs…2xl`, `aspect-video` và `perspective-*` ánh xạ
  `@theme` sang token `--gtdd-*` (giá trị chép nguyên mặc định
  Tailwind 4, kèm `@keyframes ping/bounce`), giữ nguyên tên lớp,
  không đổi giao diện/API. Test `ui-token` khoá ánh xạ + kiểm kê
  toàn src. #1049 giữ mở.
- I18n đợt 58 (#1046, 27/12/2026): câu lỗi helper Rà soát OCR còn sót
  (chưa đăng nhập khi tải hồ sơ/Tải ZIP, lỗi trình duyệt khi nạp
  bảng trả về, quá hạn xuất báo cáo qua khóa `loi.qua_han` đã có)
  và aria-label kiểu thời điểm Nhập đơn sang 5 khóa vi/en mới.
  Tiếng Việt nguyên văn, mã LoiApi và giá trị kiểu thời điểm gửi
  máy chủ giữ nguyên.

- Token đợt 52 (#1049, 27/12/2026): thang chữ Tailwind còn lại
  `text-4xl…9xl` kèm line-height, đậm
  `thin/extralight/light/extrabold/black`, `tracking-*` và
  `leading-*` còn lại ánh xạ `@theme` sang token
  `--gtdd-co-chu-*`/`--gtdd-dam-*`/`--gtdd-gian-chu-*`/`--gtdd-dong-*`
  (giá trị chép nguyên mặc định Tailwind 4), giữ nguyên tên lớp,
  không đổi giao diện/API. Test `ui-token` khoá ánh xạ + kiểm kê
  thang chữ toàn src. #1049 giữ mở.
- I18n đợt 57 (#1046, 27/12/2026): helper Quản trị trung tâm (việc
  Thêm/Sửa/Xóa ở chi tiết nhật ký, câu đã thu hồi máy) và lỗi tải
  sẵn bản đồ khi bản lưu bị dọn sang 5 khóa vi/en mới; dọn hằng
  chết `NHAN_*` (cap-don-vi) và `HAU_TO_NHAP` (ra-soat) không còn
  nơi dùng. Tiếng Việt nguyên văn, tên bảng/máy và giá trị gửi
  máy chủ giữ nguyên.

- Token đợt 51 (#1049, 27/12/2026): thang bóng Tailwind còn lại
  `shadow-2xs/xs/sm/lg/xl/2xl/inner`, `animate-pulse` và
  `blur-xs/sm` (`backdrop-blur-xs/sm`) ánh xạ `@theme` sang token
  `--gtdd-bong-*`/`--gtdd-nhip-mo`/`--gtdd-mo-nen-*` (giá trị chép
  nguyên mặc định Tailwind 4, kèm `@keyframes pulse`), giữ nguyên
  tên lớp, không đổi giao diện/API. Test `ui-token` khoá ánh xạ +
  kiểm kê lớp `shadow-*`/`animate-*`/`blur-*` toàn src. #1049 giữ
  mở.
- I18n đợt 56 (#1046, 27/12/2026): câu lỗi helper còn sót — Nhập đơn
  (đang đọc địa bàn, ký bù thiếu form/chưa ký, bổ sung CCCD chưa thẻ),
  Sổ theo dõi (chưa có sổ) và Tiến độ (không có địa bàn) sang 5 khóa mới (câu đang đọc địa bàn dùng lại khóa đã có)
  vi/en; tiếng Việt nguyên văn, mã `LoiApi` giữ nguyên, mức cảnh báo
  Sổ theo dõi nhận theo mã `chua_co_so` thay vì đầu câu tiếng Việt.

- Token đợt 50 (#1049, 27/12/2026): mặc định Tailwind còn lại —
  chồng phông sans (`font-sans`/preflight), đường cong
  `ease-in`/`ease-in-out` và thời lượng/đường cong `transition`
  mặc định ánh xạ `@theme` sang token
  `--gtdd-phong-sans-mac-dinh`/`--gtdd-di-vao`/`--gtdd-di-vao-ra`/
  `--gtdd-thoi-luong-nhanh` (giá trị chép nguyên mặc định Tailwind
  4), giữ nguyên tên lớp, không đổi giao diện/API. Test `ui-token`
  khoá ánh xạ + kiểm kê lớp `ease-*`/`font-sans` toàn src. #1049
  giữ mở.
- I18n đợt 55 (#1046, 27/12/2026): nhãn trạng thái đơn/In lại thẻ thửa + câu xung đột lưu ô, helper Sổ theo dõi (lý do trùng/sửa liên tục, câu dòng, đã lưu thửa) và helper Bộ bản đồ (tải .dgn: chỉ nhận/lớn quá/đã đưa/đã xếp đọc) sang 19 khóa vi/en; tiếng Việt nguyên văn, giá trị trạng thái/In lại gửi máy chủ giữ nguyên.
- Token đợt 49 (#1049, 27/12/2026): thang container Tailwind còn lại
  `max-w-sm/md/lg/xl/2xl/3xl/4xl/5xl/6xl` và `font-mono` ánh xạ
  `@theme` sang token `--gtdd-khung-chua-*`/`--gtdd-phong-mono-mac-dinh`
  (giá trị chép nguyên mặc định Tailwind 4), giữ nguyên tên lớp,
  không đổi giao diện/API; điểm ngắt `sm/md/lg/xl/2xl` giữ nguyên
  vì điều kiện `@media` không nhận `var()`. Test `ui-token` khoá
  ánh xạ + kiểm kê `max-w-*` toàn src. #1049 giữ mở.
- Tên tiếng Anh đợt 155 (#1045, 27/12/2026): hai mô-đun
  `ui/core/loc_thong_tin.py` + `ra_soat.py` — định danh nội bộ sang
  tiếng Anh (hằng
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
  hành vi giữ nguyên.
- Token đợt 48 (#1049, 27/12/2026): lưới cột Tailwind còn lại
  `grid-cols-1/2/3/4/5/6/10` ánh xạ `@theme` sang token
  `--gtdd-luoi-*` (1/2/3 có từ đợt 40, khai thêm 4/5/6/10 cùng mẫu
  `repeat(N, minmax(0, 1fr))`), giữ nguyên tên lớp, không đổi giao
  diện/API; `col-span`/`row-span`/`flex-1`/`shrink-0` không có thang
  `@theme` trong Tailwind 4 nên giữ nguyên lớp cấu trúc. Test
  `ui-token` khoá ánh xạ + kiểm kê `grid-cols-*` toàn src. #1049 giữ mở.
- I18n đợt 54 (#1046, 27/12/2026): in tờ bản đồ (tiêu đề/phụ đề/thước tỷ lệ, nền theo khóa) + cắt ảnh điện thoại (lý do tìm giấy, lỗi giải mã/cắt, hàng đợi gửi, nhãn mục) + lỗi API/việc web (chưa cấp địa bàn, lỗi trình duyệt/lỗi lạ, nhãn Bước 5, câu nhắc Đọc bản đồ) sang 31 khóa vi/en; tiếng Việt nguyên văn, giá trị lưu/máy chủ giữ nguyên.
- Token đợt 47 (#1049, 27/12/2026): mặc định Tailwind còn lại
  `rounded-full`/`rounded-none`, `animate-spin`, `ease-out` ánh xạ
  `@theme` sang token `--gtdd-bo-goc-day`/`-bo-goc-0`/`-quay`/`-di-ra`
  (giữ nguyên tên lớp); `line-clamp-2` và `ease-out` trong CSS hướng
  dẫn qua `--gtdd-cat-dong-2`/`--gtdd-di-ra`. Giá trị chép nguyên mặc
  định Tailwind 4, không đổi giao diện/API; test `ui-token` khoá
  ánh xạ + không còn viết thẳng. #1049 giữ mở.
- Tên tiếng Anh đợt 154 (#1045, 27/12/2026): hai mô-đun
  `ui/core/chia_gop_ra_soat.py` + `phieu_ke_thua.py` — định
  danh nội bộ sang tiếng Anh (hàm `_row_key`, hằng
  `_MANUAL_ROW_RE`/`_LOG_DIR`, biến `result`/`code`/`name`/
  `safe_name`/`assignments`/`split_id`/`people`/`zip_name`/
  `missing`/`record_dir`/`backup_dir`/`order`/`main_manual`/
  `cells`/`added`/`deleted`/`warnings`/`source`/`scope`/
  `base`/`seen`/`outside`/`gone`/`unknown`/`dup_ids`/
  `changed`/`item`/`present`/`absent`/`cell_list`/
  `distinct`/`main_changed`/`delete_list`/`owner_names`/
  `new_rows`/`cell_count`/`has_status`/`reason`/`plan`;
  hàm `_raw`/`_tidy_number`/`_make_row`/`_crop_row`/
  `_fold_text`/`_read_rapidocr`/`_merge`, hằng `_SHEET_RE`/
  `_PARCEL_RE`/`_VALID_NUMBER_RE`, biến `start`/`end`/`row`/
  `name`/`section`/`style`/`center`/`width`/`height`/
  `scale`/`raw`/`suspect`/`items`/`tmp_dir`/`answered`/
  `layout`/`box`/`images`/`same_row`/`headers`/`centers_mm`/
  `sheet_x`/`parcel_x`/`half`/`top`/`sheet_left`/`mid`/
  `parcel_right`/`marks`/`steps`/`offset`/`nearest`/
  `column`/`suspect_cols`/`by_stt`/`remaining`/`rows`/
  `sources`/`llm_state`/`still_suspect`/`ask`/`result`/
  `rapid_failed`/`replacements`/`warnings`/`has_rapid`).
  Tên file, hàm/hằng/lớp công khai (`TAB_CHIA`/`COT_SO`/
  `NGUON_GOC`/`NGUON_CHINH`/`XOA`/`GIU`/`gia_tri`/
  `bang_nhau`/`chu_hien`/`_kiem_giao`/`loc_bang`/
  `chia_phien`/`so_sanh`/`ket_qua_json`/`ke_hoach_ghi`/
  `ap_dung`…, `TIEU_DE`/`COT`/`RONG_MM`/`SO_*`/`PROMPT`/
  `LoiPhieu`/`so_dong`/`tao_phieu`/`anh_trang`/`doc_json`/
  `_goi_llm`/`doc_khung`/`doc_phieu`…), tham số kwarg,
  khóa dict/JSON, thuộc tính/kwarg gọi ra ngoài, câu lỗi
  và hành vi giữ nguyên.
- Tên tiếng Anh đợt 153 (#1045, 27/12/2026): hai mô-đun
  `ui/core/quan_tri_dia_ban.py` + `commands.py` — định
  danh nội bộ sang tiếng Anh (hằng `ARCHIVE_DIR`/
  `PROVINCE_FILE`/`NAME_CHARS`, hàm `_sheet_key`, biến
  `paths_map`/`records_dir`/`record_count`/
  `declaration`/`address`/`province`/`commune`/
  `source`/`dest`/`by_sheet`/`hamlet`/`shared`/
  `unassigned`/`notes`/`number`/`offset`/`by_set`/
  `by_key`/`errors`/`by_hamlet`/`hamlet_name`/
  `result`/`locality`/`old_province`/`new_province`/
  `data_dir`/`temp`/`code`/`map_set`/`found`/`seen`/
  `candidates`/`candidate`/`existing`/`pairs`/`row`/
  `renamed`/`names`/`sheets_by_name`/`old_by_name`/
  `duplicates`/`warnings`/`province_level`; hằng
  `STEP1_SESSION_CODE`/`OCR_CONNECTION_SECONDS`/
  `OWNER_FILTERS`, hàm `_add_opt`/
  `_normalize_params`, biến `_ocr_connection_cache`/
  `step`/`steps`/`index`/`arg`/`flow`/`config`/
  `unit`/`is_ddk`/`by_tdp`/`session_code`/
  `suggested`/`normalize_tdp`/`cache_key`/
  `provider`/`cached`/`skipped`/`total`/
  `done_count`/`pending_count`/`unfinished_count`/
  `record_id`/`retryable`/`to_run`/`done_map`/
  `wanted`/`chosen`/`stat_boxes`/`run_count`/
  `warning`/`by_old_hamlet`/`kind_label`/
  `classification_dir`/`owner_label`/`missing`/
  `pattern`/`mismatch`/`session_codes`/
  `review_path`). Tên file, hàm/hằng công khai
  (`so_lieu`/`cat`/`ghi_chu_to`/`bang_to`/
  `doi_tinh`/`doc_tinh`/`tao_tinh`/`goi_y_thon`/
  `CAU_TEN_SAI`/`ten_go`/`kiem_thon`/`dia_chi_xa`…,
  `STAGES`/`LUONG`/`nhan_buoc`/`buoc_ke`/
  `viec_thuoc`/`CAU_GHI_DE_B1`/`danh_sach_buoc_1`/
  `ket_noi_ocr`/`cau_don_vi`/`tom_tat_don_vi`/
  `build_argv`/`_build_argv`/`ket_qua_duong_dan`…),
  tham số kwarg, khóa dict/JSON, thuộc tính/kwarg
  gọi ra ngoài, câu lỗi và hành vi giữ nguyên.
- Tên tiếng Anh đợt 151 (#1045, 27/12/2026): ba mô-đun
  `ui/core/tracker_io.py` + `nhap_don_form.py` +
  `don_phien.py` — định danh nội bộ sang tiếng Anh
  (hàm `_text`/`matches`/`_write_tracker`, hằng
  `_NUMBER_RE`/`_DIGITS_RE`/`_WRITE_LOCK`, biến
  `record`/`certificate_filter`/`form_filter`/
  `code`/`session`/`column`/`descending`/`records`/
  `changed`/`header_map`/`row_by_key`/`stamp`; hằng
  `CONTROL_RE`/`_LAND_CODE_RE`, hàm `_tidy`, biến
  `body`/`texts`/`exact_date`/`warnings`/`summary`/
  `is_open`/`step1`/`has_step1`/`items`/`documents`/
  `unconverted`; hàm `_field`/`_parse_date`/`key`,
  biến `parcels`/`since`/`form`/`number`/`source`/
  `tracker_matches`/`record`/`hamlet`/`locality`/
  `session`/`batch`/`commune_code`/`source_dir`/
  `folder`/`pdf_names`/`result_dir`/`now`/
  `old_manifest`/`manifest`/`all_entries`/`tables`/
  `new_entry`/`old_rows`/`changes`/`certificate`/
  `destination`/`temp`/`root`). Tên file,
  hàm/hằng/lớp công khai (`COT_TIM`/`TEN_SHEET`/
  `LOC_NOP`/`khop_loc_nop`/`apply_changes`…,
  `CANH_BAO_*`/`LoiForm`/`DonForm`/`chuan_bi`/
  `_loai`/`form_dien_thoai`…, `GHI_CHU_NHAP_DON`/
  `LoiGhiPhien`/`ghi_phien`/`bo_sung_gt`/
  `thay_don`…), tham số kwarg, khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- Token đợt 46 (#1049, 27/12/2026): lớp Tailwind bare-value còn
  lại (`z-10`/`z-60`, `opacity-30`/`opacity-50`, `rotate-180`,
  `ring-0`/`ring-2`) đổi sang lớp arbitrary qua token `--gtdd-*`
  (`--gtdd-tang-goi-y-anh`/`-tang-ky-toan-man`/`-xoay-180`/
  `-vong-0`/`-vong-2`, độ mờ dùng token sẵn có);
  `tracking-tight`/`leading-tight` ánh xạ `@theme` sang
  `--gtdd-gian-chu-chat`/`--gtdd-dong-1-25`. Giá trị chép nguyên
  mặc định Tailwind 4, không đổi giao diện/API; test `ui-token`
  khoá không còn lớp bare-value viết thẳng. #1049 giữ mở.
- Tên tiếng Anh đợt 152 (#1045, 27/12/2026): hai mô-đun
  `ui/core/paths.py` + `tien_do_hien.py` — định danh nội
  bộ sang tiếng Anh (hàm `_map_set`, hằng
  `_FOLDER_PICKER_CODE`, biến `folder`/`entry`/`result`/
  `inferred`/`step1_file`/`code`/`info`/`key`/`names`/
  `base_dir`/`commune`/`seen`/`units`/`session`/
  `command`/`chosen`/`resolved`/`proc`/`lines`/`line`;
  hàm `_bar`/`_latest_report`/`total_of`, biến
  `present`/`kinds`/`has_register`/`step1_hint`/
  `register_hint`/`totals`/`classification`/`table`/
  `chart`/`by_sheet`/`old_hamlets`/`hamlets`/
  `with_work`/`is_step1`/`events`/`grouped`/
  `snapshots`/`metrics`/`progress_cols`/`summary`/
  `hamlet_rows`/`inside`/`remaining`/`grand_total`/
  `extra_tables`/`recalc`/`formula_errors`). Tên file,
  hàm/hằng công khai (`load_script`/`list_dot`/
  `list_tdp`/`sap_xep_to`/`chon_thu_muc`/`rel`/
  `_PHIEN_BAN`/`phien_ban_ma`…, `CAU_CHUA_CO_KQ`/
  `MAU_TRANG_THAI`/`bieu_do`/`o_so`/`thanh`/`thon`/
  `theo_thoi_gian`/`them_moc`/`bao_cao_ngay`/
  `than_dia_ban`…), tham số kwarg, khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành vi
  giữ nguyên.
- i18n đợt 53 (#1046, 27/12/2026): gom
  helper Nhập đơn còn sót (câu chưa ghi
  phiên ĐKĐĐ, xem/in PDF, toast lệch chủ,
  phím cột đơn đã lưu, câu ghi quy chủ) +
  helper Rà soát OCR còn sót (chưa có phiên,
  bảng trống, câu người đang làm hồ sơ) +
  thông báo chép lỗi / tìm toàn cục / lỗi
  app Bá Nin sang 22 khóa vi/en mới
  (`nd.*` tiếp/`rs.*` tiếp/`chung.chep_*`/
  `vo.tim_*`/`app.*`, dùng lại
  `dcc.cau_ghi`); tiếng Việt nguyên văn,
  câu lỗi máy chủ và tên người/hồ sơ giữ
  nguyên.

- Tên tiếng Anh đợt 150 (#1045, 27/12/2026): ba mô-đun
  `ui/core/so_don.py` + `logview.py` + `so_nen.py` — định
  danh nội bộ sang tiếng Anh (hằng `_LOCK`/`_CACHE`, hàm
  `_timestamp`/`_write_json`/`_fingerprint`/`_save`/
  `_write_images`, biến `temp`/`stamp`/`name`/`key`/
  `cached`/`entry`/`record`/`count`/`folder`/`kept`/
  `kind`/`data`/`path`; biến `noise`/`code`/`kind`/
  `line`/`group`/`err_note`/`read_count`/`err`; hằng
  `_REASONS`/`_INSTANCE`, hàm `_new_state`/`_schedule`/
  `_fire`, thuộc tính `_run`/`_snapshot_fn`/`_jobs`, biến
  `snapshot`/`key`/`state`/`defer`/`code`/`error`/
  `waiting`/`path`/`time`/`summary`/`suffix`/`name`/
  `parts`/`err`). Tên file, hàm/hằng/lớp công khai
  (`TEP`/`DA_LUU`/`DA_XOA`/`TEP_ANH`/`_ID`/`SoDon`…,
  `classify`/`ERR_RE`/`_ma_cua_dong`/`nhom_ho_so`/
  `render`…, `GOM_GIAY`/`GIOI_HAN_GIAY`/`GhiSoNen`/
  `cau_trang_thai`…), khóa dict/JSON, thuộc tính/kwarg
  gọi ra ngoài, câu lỗi và hành vi giữ nguyên.

- i18n đợt 52 (#1046, 26/12/2026): gom
  helper Chạy bước / máy thợ còn sót (ô Tổ
  dân phố + tổ mới Bước 1, câu xác nhận lưu
  danh sách đã làm, nhật ký việc, khung địa
  bàn, nhãn ô thôn Bước 4) + lưới sửa dùng
  chung (EditableGrid, câu dán khối, cảnh báo
  kiểm quy tắc Sổ theo dõi) sang 22 khóa
  vi/en mới (`b1tt.*` tiếp/
  `vmt.loi_doc_nhat_ky`/`bang.*` tiếp/
  `std.kiem_*`); tiếng Việt nguyên văn, giá
  trị NONE/DIA_BAN và giá trị cột sổ giữ
  nguyên, chỉ nhãn hiện theo ngôn ngữ.

- Tên tiếng Anh đợt 149 (#1045, 27/12/2026): ba mô-đun
  `ui/core/image_viewer.py` + `doi_chieu_chu.py` +
  `tien_trinh.py` — định danh nội bộ sang tiếng Anh
  (biến `pages`/`label`; hằng `OWNER_INFO_COLUMN`/
  `KEEP_FILE`/`_TONE_MARKS`/`_OLD_TONE_RE`/
  `_HONORIFIC_RE`, biến `new`/`temp`/`by_parcel`/
  `entries`/`current`/`names`/`many`/`seen`/`kind`/
  `hidden`/`rows`/`session`; hằng `RE_PHASE`/`RE_END`/
  `SECONDS_PER_PAGE`/`PARALLEL_PAGES`/
  `REPORT_STALE_SECONDS`/`RE_OCR_UNIT`/
  `RE_OCR_UNIT_SKIPPED`/`RE_ALREADY_OCR_IN_SESSION`/
  `RE_NO_NEW_CHANGED`/`RE_OCR_RETRY`, biến `reports`/
  `reviews`/`phase`/`done`/`errors`/`result`/
  `exit_code`/`changed`/`retry`/`session`). Tên file,
  hàm/hằng công khai (`tach_file`/`danh_sach_trang`/
  `nhan_loai`/`SIDE`, `chuan`/`lap_bang`/`dem_lech`/
  `dong_ghi`/`khoa_giu`/`KIEU`…, `trang_thai_dot`/
  `gio_may`/`doc_tien_do`/`tom_tat_log`/
  `uoc_thoi_gian_ocr`/`TEN_BUOC`/`SCRIPT_BUOC`/
  `TRANG_THAI_BUOC`…), khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành vi giữ
  nguyên.
- Sửa sót đổi tên `_tu_dong` → `_row_values` (#1045,
  26/12/2026): đợt 133 đổi tên hàm trong
  `trung_tam/theo_doi.py` nhưng còn sót hai chỗ gọi
  `TRACKING._tu_dong(...)` trong `trung_tam/xoa_ho_so.py`
  (xóa hồ sơ sẽ lỗi `AttributeError` khi đụng dòng sổ
  theo dõi) và năm chỗ trong test gieo dữ liệu
  (`test_cua_rust_ban_giao_kiem_trung.py`,
  `test_cua_rust_tim.py`, `test_kiem_trung.py`,
  `test_so_nen_thang.py`, `test_tim.py`); nay đổi hết
  sang `_row_values`, hành vi giữ nguyên.
- Tên tiếng Anh đợt 148 (#1045, 26/12/2026): ba mô-đun
  `ui/core/don_chu.py` + `the_pdf.py` + `images.py` — định
  danh nội bộ sang tiếng Anh (hằng `OWNER_SHEETS`/
  `OWNER_COLUMN`, hàm lồng `write_row`, biến `old_name`/
  `kept`/`filled`/`restored`/`rows`; biến `page`/`scale`/
  `buf`/`image`/`background`/`out`/`embedded`/`largest`;
  hàm `_read_json`, biến `pdf_path`/`long_side`/`ratio`/
  `new_path`/`old_path`/`content`/`cells`/`box`). Tên file,
  hàm/hằng công khai (`tinh`/`cap_nhat`, `TI_LE_THE`/
  `trang_dau_pdf`/`the_tu_gt_pdf`, `so_trang`/`jpeg_nho`/
  `thumb_bytes`/`ho_so_*`…), khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành vi giữ
  nguyên.
- Tên tiếng Anh đợt 147 (#1045, 26/12/2026): ba mô-đun
  `ui/core/thong_bao.py` + `go_phien.py` + `ky_bu.py` — định
  danh nội bộ sang tiếng Anh (hằng `_PY_ERROR_RE`/
  `_TECHNICAL_RE`/`_COMMAND_RE`/`_PATH_RE`, hàm
  `_has_vietnamese`/`_strip_file_names`/`_log_detail`/
  `_strip_technical_parens`; `_code_key`/`_ids_of`/`_old_dir`,
  biến `largest`/`owned`/`changes`/`source`/`dest`/
  `old_manifest`/`manifest`/`old_summary`/`summary`/`run`/
  `kept`/`stamp`/`now`/`old_name`; hằng `EVENT`/`LOCK_FILE`/
  `STALE_LOCK_SECONDS`, hàm `_form_data`/`_lock`, biến
  `record_dir`/`folder`/`folder_name`/`cert_pdf`/`temp`/
  `images`/`form_date`/`root`). Tên file, hàm/hằng/lớp công
  khai (`cau_chuoi`/`cau_loi`/`dong_log`/`LOI_CHUNG`,
  `cac_bang`/`so_dong_lon_nhat`/`phien_co`/`go_ho_so`,
  `LoiKyBu`/`chua_ky`/`ngay_don`/`ky_bu`), khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành vi giữ
  nguyên.
- i18n đợt 51 (#1046, 26/12/2026): gom vỏ
  trang (tiêu đề/nhóm trang thanh bên, Tìm
  trang, hộp Phím tắt) + API helper
  (`web.ts`/`trung-tam.ts` câu lỗi, tên thiết
  bị; `viec-ton.ts` câu máy thợ/việc tồn;
  `bao-viec.ts`/`bao-he-thong.ts` câu việc
  xong) sang 43 khóa vi/en mới
  (`vo.trang_*`/`vo.nhom_*`/`loi.*` tiếp/
  `api.*`/`vt.*`/`bv.*`/`bht.*`); tiếng Việt
  nguyên văn, nhãn việc máy chủ và tên địa
  bàn giữ nguyên.

- Tên tiếng Anh đợt 146 (#1045, 26/12/2026): mô-đun
  `scripts/may_chu/cccd.py` — hằng/hàm nội bộ sang tiếng Anh
  (`EDGE_TRIM_PX`/`ID_NUMBER_RE`/`NAME_LABEL_RE`/
  `CONFIDENT_SCORE`/`BACKGROUND_THRESHOLDS`/`MIN_SCORE`/
  `RATIO_FIX_RANGE`/`CORNER_RADIUS_RATIO`/`FIND_PX`/`SNAP_PX`/
  `COLOR_PX`/`RATIO_TOLERANCE`/`WHITE_BALANCE_STRENGTH`/
  `SHARPNESS_THRESHOLD`/`GLARE_THRESHOLD`/`SMALL_CARD_PX`/
  `DARK_THRESHOLD`, hàm `_quad`/`_contour_score`/
  `_best_contour`/`_otsu_mask`/`_grabcut_mask`/`_card_corners`/
  `_detail_inside`/`_mrz_inside`/`_segment_angle`/`_covers`/
  `_color_map`/`_color_edge`/`_confirm_edges`/`_line_frame`/
  `_snap_to_segments`/`_mrz_line`/`_qr_position`/
  `_upside_down`/`_percentile`/`_paper_background`/
  `_decode_qr`/`_qr_variants`/`_is_name`/`_number_in`/
  `_fix_surname`/`_compact_name`/`_mrz_birth_date`/
  `_birth_date_in_text`/`_ocr_lines`…). Tên file, hàm/hằng
  công khai và nội bộ nơi khác/test gọi trực tiếp
  (`THE_PX`/`TY_LE_THE`, `_cv`/`_giai`/`_kc_nen`/
  `_mat_na_canh`/`_mat_na_nguong`/`_xep_vong`/`_ty_le_that`/
  `_gom_duong`/`_giao`/`_doan_thang`/`_bu_ti_le`/
  `_can_trang`/`_bo_goc`/`_xoay_dung`), khóa dict/JSON,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi và hành vi giữ
  nguyên.
- Tên tiếng Anh đợt 145 (#1045, 26/12/2026): mô-đun
  `scripts/may_chu/kho_tam.py` — định danh nội bộ sang tiếng Anh
  (hằng `REMOVED_DIR`/`RECALLED_DIR`/`REOPEN_FILE`, khóa
  `_ROOT_LOCKS`/`_ROOT_LOCKS_GUARD`/`_lock_for`, alias
  `IMAGE`/`CROP`, hàm nội bộ `_save`/`_cover`/`_update_cover`/
  `_read_reopened`/`_write_reopened`/`_check_rev`/
  `_move_to_removed`/`_renumber`/`_reorder`/`_editable_record`/
  `_require_certificate_page`/`_mark_same_day_duplicate`/
  `_unknown_code`, hằng lớp `PAGE_ACTIONS`, biến cục bộ
  `path`/`data`/`temp`/`records`/`page`/`old_cover`/`record_id`/
  `record_dir`/`original`/`crop`/`warning`/`position`/
  `file_name`/`pages`/`changed`/`new_positions`/`same_kind`/
  `target`/`source`/`destination`/`clean_code`/`code_key`/
  `summary`/`status`…); tên file, lớp/hàm/hằng công khai,
  `_gio`/`_ghi_json`, thuộc tính `goc`/`_khoa`, tham số kwarg,
  khóa dict/JSON, câu lỗi và hành vi giữ nguyên. Comment ở
  `trung_tam/tiep_nhan.py` cập nhật tên hàm nội bộ mới.
- i18n đợt 50 (#1046, 26/12/2026): gom
  component Bản đồ leaflet
  (`ban-do-leaflet.ts`: nền, phím, tooltip
  thửa, cài đặt/lớp, la bàn, nút, tìm thửa/
  tên chủ) sang khóa `bdo.*` vi/en tiếp
  (giá trị nền đã lưu, tên bộ/trạng thái và
  câu máy chủ giữ nguyên) + helper Rà soát
  OCR (`ra-soat.ts` nhãn dòng/hồ sơ/câu rời
  trang, `bang-ho-so.ts` câu lệch thửa,
  `luoi-ra-soat.ts` cột lưới/lý do không xóa,
  `anh-ra-soat.ts`, `lich-su-ra-soat.ts`,
  `nhap-nho.ts` câu khôi phục) sang khóa
  `rs.*` vi/en tiếp; trạng thái dòng và giá
  trị gửi máy chủ giữ nguyên.
- Tên tiếng Anh đợt 144 (#1045, 26/12/2026): gom hai mô-đun
  `scripts/may_chu/goi_y_ma.py` + `cat_giay.py` — định danh nội bộ
  sang tiếng Anh (hằng `CONFIDENT_SCORE`/`CONFIDENT_VOTES`/
  `CONTENT_KEYWORDS`/`MIN_REGION`/`CROP_PX`/`MIN_AREA`/
  `EDGE_RATIO`/`COLOR_DIFF`/`OUTSIDE_BAND`/`EXPAND`/`GCN_RATIO`/
  `GCN_MIN_SCORE`/`GCN_SHADOW_DIFF`…, alias `FLATTEN`, hàm/lớp nội
  bộ `_candidates_in_line`/`_is_content_page`/`_variants`/
  `_rotated_variants`/`_inside_region`/`_quad`/`_diff_ratios`/
  `_has_outside`/`_is_paper`/`_shadow_paper`/`_EdgeMeter`/
  `_EdgeLine`/`_quad_score`/`_region_quads`/`_line_quads`, trường
  `paper`/`inside_paper`/`origin`/`direction`/`normal`/`sides`,
  biến cục bộ `code`/`votes`/`counts`/`scores`/`ranked`/`result`/
  `window`/`mask`/`objects`/`small`/`candidates`…); tên file,
  hàm/hằng công khai, tham số kwarg `dong`, khóa dict/JSON, câu
  lỗi và hành vi giữ nguyên. Test `test_may_chu_cat_giay.py` cập
  nhật tên hằng monkeypatch `GCN_SHADOW_DIFF` theo đợt.
- Tên tiếng Anh đợt 143 (#1045, 26/12/2026): gom ba mô-đun nhỏ
  `scripts/may_chu/anh.py` + `tripod.py` + `don.py` — định danh
  nội bộ sang tiếng Anh (hằng `ACCEPTED_FORMATS`/`MEASURE_EDGE`/
  `POLL_STEP`/`DIR_NAME`/`KIND_NAMES`/`FILE_NAMES`, alias `IMAGE`,
  hàm nội bộ `_too_large_message`/`_now_text`/`_write_json`/
  `_folder`, trường `device`/`original`, biến cục bộ `data`/
  `width`/`height`/`command`/`session`/`folder`/`images`…); tên
  file, hàm/hằng công khai, tham số kwarg `anh_qr`/`giu`/`gio`,
  khóa dict/JSON, câu lỗi và hành vi giữ nguyên.
- i18n đợt 49 (#1046, 26/12/2026): trang
  Rà soát OCR chính (`pages/ra_soat_ocr.vue`:
  hàng ô chọn Phiên/Bảng/Hồ sơ/Dòng, bộ lọc,
  nút Xóa/Chia-Gộp/Báo cáo/Lịch sử/Đọc lại/
  đổi chế độ, khung rỗng, thông báo sửa/xóa/
  lưu/thêm dòng) sang 64 khóa `rs.*` vi/en
  + nhóm phím Bản đồ và câu chưa chọn địa bàn
  (`bdo.nhom_phim`/`bdo.chua_chon_dia_ban`);
  trạng thái dòng, giá trị lọc `(tất cả)` và
  câu máy chủ giữ nguyên.

- Tên tiếng Anh đợt 142 (#1045, 26/12/2026): gom ba mô-đun nhỏ
  `scripts/may_chu/mang.py` + `lam_ro.py` + `nan.py` — định danh
  nội bộ sang tiếng Anh (alias `CARD`, hằng `JPEG_QUALITY`,
  `_rotate_point`/`_coefficients`, biến cục bộ `content`/`output`/
  `destination`/`corners`/`points`/`rotation`…); tên file, hàm/hằng
  công khai, tham số kwarg `ve_goc`, khóa dict `goc`/`xoay`, câu
  lỗi và hành vi giữ nguyên.
- Token rà soát đợt 45 (#1049, 26/12/2026): test `ui-token` thêm
  rà soát toàn bộ `ui/web/src` — `.vue`/`.css` ngoài `main.css`
  không còn literal độ dài/tỉ lệ/thời gian (trừ điểm ngắt
  `@media`/`@container` đợt 44), `.ts`/`.vue` ngoài
  `mau-du-lieu.ts` không còn hex/rgba/hsla viết thẳng, lớp
  arbitrary Tailwind đều qua `var(--…)` (trừ `data-*`/`inherit`).
  Không đổi giao diện/API; là bằng chứng rà soát tiêu chí đóng
  #1049 sau đợt 43–44.
- Tên tiếng Anh đợt 141 (#1045, 26/12/2026): rà soát phần còn lại
  ngoài `trung_tam/*.py`, gom ba mô-đun nhỏ
  `scripts/may_chu/chuyen.py` + `don_vung_cho.py` + `kiem_lo.py` —
  định danh nội bộ sang tiếng Anh (alias `TEMP_STORE`/
  `CODE_SUGGESTION`, `_page_image`/`_has_images`/`_has_real_code`,
  biến cục bộ `record`/`destination`/`cutoff`/`issues`/`by_code`…);
  tên file, hàm/hằng công khai, khóa dict/JSON, thuộc tính/kwarg gọi
  ra ngoài, câu lỗi và hành vi giữ nguyên.
- i18n đợt 48 (#1046, 26/12/2026): gom
  thân hộp Lưu lên máy chủ / Lưu vào hồ sơ /
  Bỏ đơn Nhập đơn (`pages/nhap_don.vue`) +
  helper `don.ts` (câu khóa mẫu/đổi địa bàn/
  chưa đọc CCCD/điền QR/phân loại Bước 1) +
  lưới nhiều thửa `luoi-thua.ts` (cột/gợi ý/
  menu dòng) + `don-tt.ts` câu mã đã có +
  điền nhanh/xem PDF sang 76 khóa `nd.*`
  + trang Bản đồ (`pages/ban_do.vue`: cách
  xem/tờ/so với bộ/phạm vi, tiến độ nạp tờ,
  khung chưa có bộ/tờ, nhãn cột phải) sang
  41 khóa `bdo.*` vi/en mới, tiếng Việt
  nguyên văn; hằng câu thành khóa
  `KhoaChu`, giá trị ô chọn gửi máy chủ
  (thời hạn/nguồn gốc/kiểu thời điểm), tên
  bộ/thôn/địa bàn và câu máy chủ giữ nguyên.
- Token đợt 44 (#1049, 26/12/2026): điểm ngắt `@media`/`@container`
  (màn hẹp 859, hướng dẫn 1023, khung form Nhập đơn 440/520/640) khai
  token tham chiếu `--gtdd-diem-ngat-*` một chỗ ở `main.css`; điều kiện
  CSS không nhận `var()` nên literal ở từng luật giữ nguyên, test
  `ui-token` khoá kiểm kê literal khớp đúng các mốc token (kể cả
  `MOC_HEP` matchMedia) — không đổi hình/API.
- i18n đợt 47 (#1046, 26/12/2026): hàng
  nút/xem trước/thông báo/phím tắt Nhập đơn
  (`pages/nhap_don.vue` — nút In/Lưu/Lưu vào
  hồ sơ/Đơn mới/Chụp/Ghép điện thoại, giấy
  đang xem, ký bù, thông báo lưu/bỏ đơn/hoàn
  tác/nạp ảnh, nhãn phím tắt) sang 74 khóa
  `nd.*` vi/en mới, tiếng Việt nguyên văn;
  hằng nhãn thành `computed` để đổi ngôn ngữ
  vẽ lại. Thân hộp Lưu và câu máy chủ giữ
  nguyên.
- i18n đợt 46 (#1046, 26/12/2026): thân
  form Nhập đơn (`pages/nhap_don.vue` — mục
  Người sử dụng đất/chung quyền Mẫu 15a,
  Thửa đất đăng ký cả lưới nhiều thửa và mẫu
  một thửa, Giấy tờ nộp kèm, ô Thông báo kết
  quả) sang 54 khóa `nd.*` vi/en mới, tiếng
  Việt nguyên văn; hằng nhãn/cột chung quyền/
  nút gạt Năm–Ngày thành `computed` để đổi
  ngôn ngữ vẽ lại. Tên thôn/mã loại đất/giá
  trị ô chọn và câu máy chủ giữ nguyên.
- i18n đợt 45 (#1046, 26/12/2026): thẻ thửa
  bản đồ (`components/chung/TheThua.vue` —
  tab Thông tin/Quy chủ/Tiến độ đơn, hộp
  Thửa của chủ này, hộp Đẩy lên Drive) và nút
  Đẩy dữ liệu trang Tiến độ
  (`components/tien_do/DayDuLieu.vue`) sang
  107 khóa `tt.*`/`td.day_*` vi/en mới, tiếng
  Việt nguyên văn; tab/lựa chọn thành
  `computed` để đổi ngôn ngữ vẽ lại. Tên
  chủ/thôn/TDP/sheet/trạng thái đơn và câu
  máy chủ giữ nguyên.
- i18n đợt 44 (#1046, 26/12/2026): helper
  Tiếp nhận (`components/tiep_nhan/trung-tam.ts`
  nhãn nhóm lọc/dấu hồ sơ/câu Chuyển/kết quả/
  thu hồi, `tripod.ts` nhãn điện thoại/câu đã
  chụp/chưa có tripod) sang 34 khóa `tn.*`
  vi/en mới, tiếng Việt nguyên văn;
  `TEN_NHOM`/`KHOA_CHUA_CO_TRIPOD` thành khóa
  để đổi ngôn ngữ vẽ lại. Mã/thôn/tên người
  làm/điện thoại và câu máy chủ giữ nguyên.
- i18n đợt 43 (#1046, 26/12/2026): cột
  chính trang Tiếp nhận
  (`components/tiep_nhan/TiepNhanTrungTam.vue`)
  sang 108 khóa `tn.*` vi/en mới (cột hồ sơ
  theo ngày/lọc/tìm, chi tiết/mã/gợi ý, menu
  sửa trang, tripod/chụp, chuyển vào OCR,
  hộp Hủy/Xóa trang/Thu hồi/Dọn ảnh, phím
  tắt), tiếng Việt nguyên văn. Mã/thôn/tên
  người làm/điện thoại, nhãn nhóm/ngày và
  câu máy chủ (helper `trung-tam.ts`/
  `tripod.ts`) giữ nguyên, để đợt sau.
- Token đợt 43 (#1049, 26/12/2026): màu dữ liệu JS (bản đồ/canvas,
  biểu đồ phân loại, hình tròn người đang làm, vòng Tiến độ, màu bộ
  phụ mặc định, mực ký) gom một chỗ ở `ui/web/src/mau-du-lieu.ts`
  đúng giá trị cũ; ngoài file đó `ui/web/src` không còn hex/rgba
  literal. Không đổi hình/API. Còn breakpoint `@media`/`@container`
  giữ literal vì điều kiện CSS không nhận `var()`.

- i18n đợt 42 (#1046, 26/12/2026): trang
  Tiếp nhận khung chấm ảnh + Lịch sử hồ sơ
  (`pages/tiep_nhan.vue`,
  `components/tiep_nhan/ChamAnh.vue`/
  `LichSuHoSo.vue` + helper `cham-anh.ts`/
  `lich-su-ho-so.ts`) sang 33 khóa `tn.*`
  vi/en mới (khoanh vùng đọc mã, chỉnh 4
  góc/nắn phẳng, hoàn tác/lịch sử, đọc địa
  bàn), tiếng Việt nguyên văn. Tên việc/
  người làm/mã hồ sơ và câu máy chủ giữ
  nguyên.
- i18n đợt 41 (#1046, 26/12/2026): cột đơn
  đã lưu máy chủ trang Nhập đơn
  (`components/nhap_don/DonTrungTam.vue` +
  nhãn helper `don-tt.ts`/`da-luu.ts`) sang
  74 khóa `ndt.*` vi/en mới (ô Người làm,
  tìm/theo ngày, dòng phụ đơn, menu chuột
  phải, số liệu đáy cột, hộp Chuyển/Hủy,
  Ghép điện thoại), tiếng Việt nguyên văn.
  Họ tên/mã/thôn/người làm và câu máy chủ
  giữ nguyên.
- Tên tiếng Anh đợt 140 (#1045, 26/12/2026):
  hai hàm phụ nội bộ duy nhất của
  `trung_tam/mo_hinh.py` sang tiếng Anh
  (`_timestamp_column`, `_in_constraint`,
  biến cục bộ `listed`/`value`/`name`/
  `sheets`/`entry`); 48 dòng chạm, còn lại
  là khai báo ORM công khai. Tên file,
  lớp/hàm/hằng công khai (kể cả
  `giong_ca_thu_tu`), tên cột/bảng/ràng
  buộc CSDL, khóa dict/JSON, thuộc
  tính/kwarg gọi ra ngoài và hành vi giữ
  nguyên.
- Tên tiếng Anh đợt 139 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/may_tho.py`
  sang tiếng Anh (alias `STEP_RUNNER`/`DB`/
  `SYNC`/`HISTORY`/`AUDIT_LOG`/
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
  tiếng Anh). Tên file, hàm/hằng công khai
  và tham số của chúng (kể cả `_phang_dong`
  mà `tho.py` gọi trực tiếp, hằng mã lỗi),
  khóa dict/JSON, thuộc tính/kwarg gọi ra
  ngoài, câu lỗi và hành vi giữ nguyên.
- Tên tiếng Anh đợt 138 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/kho_drive.py`
  sang tiếng Anh (alias `INDEX`/`HANDOVER`,
  hằng nội bộ `VAULT_FOLDER_NAME`/
  `INSTALLED_OPS_SCRIPT`/`DRIVE_SCOPES`/
  `KEEP_RECENT_SECONDS`/`DEFAULT_CAP_GB`/
  `KEEP_RATIO`/`_KEEP_SQL`/`_SHA256_RE`, hàm
  nội bộ `_create_folder`/
  `_vault_folder_read_only`/
  `_backup_markers`/`create`/`upload_one`).
  Tên file, hàm/hằng công khai (kể cả
  `TEN_GOC`, `CON_HE_THONG`, `SO_LUONG`,
  `CHAM_GIO`, kwarg `tran_byte`/`giu`/
  `so_luong`/`thu`/`xoa`/`xac_nhan`/
  `sao_luu`/`lenh` — test, router, timer gọi
  trực tiếp), khóa dict/JSON, thuộc
  tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- i18n đợt 40 (#1046, 26/12/2026): tab
  Báo cáo ngày Tiến độ
  (`components/tien_do/BaoCaoNgay.vue`)
  sang 73 khóa `bcn.*` vi/en mới (hàng
  file/Google Sheets/chia sẻ, cập nhật hôm
  nay + ghi chú lần cập nhật, bảng Tổng hợp
  + kỳ theo dõi, bảng theo thôn + số nhập
  tay, khung chờ/lỗi), tiếng Việt nguyên
  văn. Tên thôn/loại đất/sheet phụ, số liệu
  và câu máy chủ giữ nguyên.
- i18n đợt 39 (#1046, 26/12/2026): trang
  Tiến độ (`pages/tien_do.vue`) + câu khai
  địa bàn dùng chung (`api/trang-thai.ts`)
  sang 74 khóa `td.*`/`chung.khai_*` vi/en
  mới (tab, cột bảng mọi địa bàn/phân loại/
  theo thôn/tờ/bàn giao, thanh Rà soát cả
  địa bàn, khung trống Bước 1/OCR, kỳ
  Tuần/Tháng, mốc chụp hàng ngày, câu khai
  địa bàn), tiếng Việt nguyên văn. Ô số/
  thanh/nhãn sự kiện/cột kỳ do máy chủ trả
  và câu máy chủ giữ nguyên.
- i18n đợt 38 (#1046, 26/12/2026): trang
  Sổ theo dõi (`pages/so_theo_doi.vue`) sang
  59 khóa `std.*` vi/en mới (nhãn lọc
  Đã nộp/Chưa nộp + Xem theo/thôn, tìm kiếm,
  nút Google Sheets/Chia sẻ/Đọc lại, khối
  chưa lưu + hộp đọc lại, cột Xem hồ sơ/
  Lịch sử, thông báo khôi phục đệm, phím
  tắt lưu/bảng), tiếng Việt nguyên văn.
  Giá trị lọc gửi máy chủ, tên cột/dòng của
  sổ, câu máy chủ giữ nguyên.
- i18n đợt 37 (#1046, 26/12/2026): trang
  Đổi tên theo mã GCN qua máy thợ
  (`DoiTenTrungTam.vue` + helper dùng chung
  `doi_ten/sua.ts`) sang 99 khóa `dtt.*`
  vi/en mới (giới thiệu, ô thư mục/máy thợ,
  công tắc/số luồng/Đọc mã/Dừng/Đọc lại,
  bảng kế hoạch + cột/aria, hộp xác nhận
  đổi tên, nhật ký đọc/đổi tên, thông báo,
  phím tắt ô mã), tiếng Việt nguyên văn.
  Tên máy/thư mục/file, khóa dữ liệu nhật ký,
  câu máy chủ giữ nguyên.
- Token đợt 42 (#1049, 26/12/2026): biến `--ui-*` còn lại của Nuxt UI
  (`--ui-radius`, `--ui-success`/`warning`/`error`/`info`,
  `--ui-text-dimmed`) alias sang token `--gtdd-bo-goc-ui`,
  `--gtdd-mau-thanh-cong`/`canh-bao`/`loi`/`thong-tin`,
  `--gtdd-chu-mo` đúng giá trị cũ ở cả sáng và tối; test tương phản
  đọc hex từ token `--gtdd-*`. Không đổi hình/API. Còn breakpoint
  `@media`/`@container` giữ literal vì điều kiện CSS không nhận
  `var()`.

- i18n đợt 36 (#1046, 26/12/2026): mục
  Bộ bản đồ trang Quản trị
  (`MucBoBanDo.vue` + nhãn nút Đọc ở
  `bo-ban-do.ts`) sang 70 khóa `bbd.*`
  vi/en mới (bảng bộ + thao tác, hộp
  File .dgn tải lên/bảng file/ba nút Đọc/
  tờ không rõ nguồn, hộp Thêm/Sửa/Bỏ bộ,
  thông báo), tiếng Việt nguyên văn.
  Tên bộ/xã cũ/file/màu, trạng thái file
  + câu máy chủ giữ nguyên.
- Tên tiếng Anh đợt 137 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/xoa_ho_so.py`
  sang tiếng Anh (alias `MODELS`/`INTAKE`/
  `HISTORY`/`AUDIT_LOG`/`OWNER_FORM`/`SYNC`/
  `REVIEW`/`TRACKING`/`JOBS`, hằng nội bộ
  `PERSONAL_COLUMNS`/`TRACKER_CODE_COLUMNS`/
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
  `_handover_candidates`). Tên file, hàm/hằng
  công khai (kể cả `_khoa`, `THANG_BAN_GIAO`,
  `CAU_DRIVE` — router gọi trực tiếp), khóa
  dict/JSON, thuộc tính/kwarg gọi ra ngoài,
  câu lỗi và hành vi giữ nguyên.
- Tên tiếng Anh đợt 136 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/quan_tri.py`
  sang tiếng Anh (alias `MODELS`/`SYNC`/
  `HISTORY`/`AUDIT_LOG`/`REVIEW`/`RECORDS`/
  `BOOKS`/`TRACKING`, hằng nội bộ
  `USER_COLUMNS`/`LOCALITY_COLUMNS`/
  `VILLAGE_COLUMNS`/`DECLARATION_KEYS`, hàm
  nội bộ `_user_by_email`/`_write_record`/
  `_locality_in_db`). Tên file, hàm/hằng
  công khai (kể cả `GOC_DU_AN`, kwarg
  `vai`/`ca_da_thu_hoi`/`xoa_thua`/`ghi_de`/
  `thu_muc_kho`), khóa dict/JSON, thuộc
  tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- i18n đợt 35 (#1046, 26/12/2026): khung
  Bước 1 trang Chạy bước Excel
  (`Buoc1TrungTam.vue`) sang 72 khóa
  `b1tt.*` vi/en mới (ô tổ dân phố/tổ mới,
  ba chế độ + gợi ý, file đầu vào/tải lên/
  thay file trùng tên, danh sách đã làm,
  lọc theo chủ, nhãn trạng thái, nút Chạy/
  mở/chia sẻ danh sách phân loại, bảng kết
  quả, khối Nhật ký), tiếng Việt nguyên
  văn. Tên tổ/file, câu máy chủ + gợi ý
  dùng chung (`HELP_TDP`…) giữ nguyên.
- Tên tiếng Anh đợt 135 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/muc_luc_drive.py`
  sang tiếng Anh (alias `LEDGER`/
  `CLASSIFICATION_SHEET`/`REPORT_DRIVE`/
  `TRACKING_SHEET`, hàm nội bộ
  `_segment_name`/`_classification_sessions`/
  `_locality_file_place`/`segment_hash`/
  `folder_segment_hash`/`_parent`/
  `_find_root`/`_folder_meta`/`_list_sheets`/
  `_match_folders`). Tên file, hàm/hằng công
  khai (kể cả `_them`, kwarg `so_luong`/`thu`),
  khóa dict/JSON/thuộc tính Drive, thuộc
  tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- Token giao diện đợt 41 (#1049, 26/12/2026):
  thang Tailwind mặc định còn lại
  (spacing `.25rem`, cỡ chữ xs–3xl
  kèm line-height, đậm normal–bold)
  ánh xạ qua `@theme inline` sang
  token `--gtdd-*` đúng giá trị cũ,
  không đổi hình/API. Breakpoint
  `@media`/`@container` giữ literal
  vì điều kiện CSS không nhận `var()`.


- Tên tiếng Anh đợt 134 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/xac_thuc.py`
  sang tiếng Anh (alias `MODELS`/`HISTORY`/
  `AUDIT_LOG`/`SECURITY`, hàm nội bộ
  `_route_key`/`_valid_conditions`/
  `_old_still_valid`/`_rotate`/
  `_current_user`). Tên file, lớp/hàm/hằng
  công khai, khóa dict/JSON, thuộc
  tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- Tên tiếng Anh đợt 133 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/theo_doi.py`
  sang tiếng Anh (alias `MODELS`/`REVIEW`,
  hằng `KEY_BATCH`/`WRITE_LOCK_KEY`, hàm
  nội bộ `_row_values`/`_compare_with_db`/
  `_read_sorted`/`_apply_tab`). Tên file,
  hàm/hằng công khai (kể cả `COT_GHI`),
  khóa dict/JSON, thuộc tính/kwarg gọi ra
  ngoài, câu lỗi và hành vi giữ nguyên.
- i18n đợt 34 (#1046, 26/12/2026): khung
  Bước 4 trang Chạy bước OCR
  (`Ocr4TrungTam.vue`) sang 59 khóa
  `ocr4.*` vi/en mới (ba thẻ chế độ + gợi ý,
  ô thôn/phiên, câu hồ sơ đơn/file rời,
  nhãn trạng thái, nút Chạy/Tùy chọn + toàn
  bộ tùy chọn lần chạy, lý do khóa, thông
  báo xếp việc, khối Nhật ký), tiếng Việt
  nguyên văn. Tên thôn/đơn vị/file, ô số +
  câu tình trạng máy chủ giữ nguyên.
- Tên tiếng Anh đợt 132 (#1045, 26/12/2026):
  định danh nội bộ còn lại
  `trung_tam/buoc_1.py` sang tiếng Anh
  (alias `STEP_RUNNER`/`HISTORY`/
  `CannotRun`/`MissingFile`/`hash_file`/
  `ApiError`/`RUST_COMMAND`, hàm nội bộ
  `build_temp_area`/`collect_result_files`).
  Tên file, `LOAI_VIEC`/`lam`/
  `chay_buoc_1`/`RUNNING_MESSAGE`, khóa
  kế hoạch, thuộc tính/kwarg gọi ra
  ngoài, câu lỗi và hành vi giữ nguyên.
- Token đợt 40 (#1049, 26/12/2026):
  lưới repeat/minmax còn lại
  (mẫu 1/2/3 cột co giãn, 3 cột
  đều, lịch sử, tự động; 15 lượt
  CSS/arbitrary), thời lượng
  giảm chuyển động .01ms +
  lặp 1, và alias
  --ui-primary/bg/text/border
  sáng/tối sang token --gtdd-*
  cùng giá trị. Breakpoint
  @media/@container và màu
  trạng thái --ui-* giữ nguyên.
  Không đổi hình/API.

- i18n đợt 33 (#1046, 26/12/2026): bảng
  Việc ở máy thợ (`ViecMayTho.vue`, gồm
  tiêu đề/trạng thái trống do trang Bước 1
  và Bộ bản đồ truyền vào) + mô tả/trạng
  thái việc (`moTa`/`cauTrangThai`/`cauSo`/
  `cau9Router`/`cauMayDich`/`cauDaXepOcr` ở
  `may-tho.ts`, nhãn loại việc/kiểu Bước 1)
  sang 64 khóa `vmt.*` vi/en mới (cột bảng,
  nút Nhật ký/Hủy/Đọc lại, công tắc Báo khi
  xong, câu chờ/đang làm/xong/lỗi, phần sổ
  theo dõi, câu máy thợ nhận việc/9router,
  câu sau khi xếp OCR), tiếng Việt nguyên
  văn. Tên đơn vị/file/máy, thông điệp/lỗi
  máy chủ giữ nguyên.

- Token đợt 39 (#1049, 26/12/2026):
  họ chữ/đậm/dòng trong font
  shorthand + font-family còn lại
  (7 token --gtdd-phong-*; đậm
  600/700/bold 7 lượt, dòng /1.2
  + /1.35 4 lượt), bo góc ô nhập
  calc theo --ui-radius (2 lượt),
  nền kính in rgba .9 (2 lượt),
  gradient thước in + flex
  CotTheoNgay 0 (3 lượt), lặp
  animation câu đèn và
  leading-[1.3] sang token đúng
  giá trị cũ. Chuỗi font canvas
  JS và font: inherit giữ nguyên.
  Không đổi hình/API.

- Tên tiếng Anh đợt 131 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/bao_mat.py`
  sang tiếng Anh (alias `MODELS`/`PoolTimeout`/
  `logger`, hằng nội bộ `RATE_LIMITED_ROUTES`/
  `COUNT_SLOTS`/`COUNT_WAIT_SECONDS`/
  `COUNT_LOCK_TIMEOUT`/
  `CLEANUP_INTERVAL_SECONDS`/`COOKIE_CLEAR`/
  `LOGOUT_ROUTE`, hàm nội bộ `_count_error`/
  `_send_json`/`_too_large`/`_count_once`/
  `_count`, thuộc tính `_blocked`/
  `_large_bodies`/`_cleaned_at`/`_count_gate`,
  biến nội bộ…). Tên file, lớp/hàm/hằng công
  khai router/test gọi trực tiếp
  (`LopBaoMat`/`ip_that`/`thu`/`don`/
  `cung_nguon`/`cookie_phien`/`cookie_cua`/
  `_con_chan`/`_nho_chan`/`TRAN_NHO_CHAN`…),
  tham số kwarg `so_lan`/`cua_so`, thuộc
  tính/kwarg cột CSDL, khóa dict/JSON, header
  và hành vi giữ nguyên.
- Token đợt 38 (#1049, 26/12/2026):
  thành phần 0 trong shorthand còn lại
  (153 lượt/21 file: box-shadow 49,
  padding 34, margin 29, border-width
  18, inset 15, transform-origin 6,
  border-radius 2) sang token
  `--gtdd-khoang-0` sẵn có đúng giá
  trị cũ. minmax(0, ...) lưới, flex
  0 0 var cục bộ, font/animation/
  background giữ nguyên. Không đổi
  hình/API.

- Sửa đỏ Kiểm tổng #768 (#1185, 26/12/2026): tuyến `so-nen` 500 do
  router còn gọi `SN.bo_chay` sau đợt tên Anh 127 đổi alias
  `STEP_RUNNER` (8 test so hai bản + ma trận quyền); test sổ nền
  thẳng gọi tên mới `_direct_round`/`_file_round`; assert log
  nhường Python quá 15 giây nhận cả lý do `CSDL — SQLSTATE 57014`
  (statement_timeout) bên cạnh `quá giờ`.

- Sửa đỏ Kiểm tổng #766/#767 (#1185, 26/12/2026): test vòng nền/lượt
  sheet gọi tên mới `run_rust`/`_loop` của `phan_loai_sheet` (đợt tên
  Anh 123), test nhãn nguồn so khóa `ls.nguon_*` + chữ vi trong
  `ngon-ngu.ts` với `TEN_NGUON` (i18n đợt 22).
- Sửa đỏ Kiểm tổng #765 (#1185/#1497, 26/12/2026): ngày ký hồ sơ nhập đơn
  bản Rust (`nhap_don_ho_so.rs`) lấy ngày Việt Nam từ CSDL thay
  `chrono::Local::now()` (UTC trên runner hosted, lệch 1 ngày 00–07h VN,
  10 test so hai bản); test cấu hình cập nhật pypdf 7.4.1 và job Kiểm
  nhanh `windows-latest` hosted. Nhóm 500 `bo_khac` hết nhờ gộp main
  chứa #1502.
- Sửa lệch ngày theo múi giờ máy chủ (Kiểm tổng #761/#763, #1185, 26/12/2026):
  `hom_nay`/`ngay` của nhập đơn, ngày in trên đơn/thông báo (`core/don_dang_ky`
  + ký bù, sổ đơn, tiến độ, báo cáo ngày) và ngày mặc định bàn giao sổ/báo cáo
  lấy theo giờ Việt Nam thay `date.today()` — runner GitHub-hosted chạy UTC
  nên 00–07h giờ Việt Nam lệch một ngày so với bản Rust, đỏ test so hai bản.
- Token đợt 37 (#1049, 26/12/2026):
  literal 0 đơn vị trí/viền còn lại
  (71 lượt/16 file: top/border-radius
  12 mỗi loại, border/inset 8, right/left
  7, bottom 5, border-spacing 3,
  margin-top/outline 2, còn lại 1 mỗi
  loại) sang token `--gtdd-khoang-0`
  sẵn có đúng giá trị cũ. Shorthand
  nhiều thành phần và transform-origin
  0 0 giữ nguyên. Không đổi hình/API.
- i18n đợt 32 (#1046, 26/12/2026): khung
  Đang chạy + Kết quả Bước 1 trang Chạy
  bước Excel (`ViecDangChay.vue` +
  `KetQuaBuoc1.vue` + `khungKetQuaBuoc1`/
  `nhomKetQuaBuoc1`/`thoiGian` ở
  `may-tho.ts`) sang 28 khóa `b1.*` vi/en
  mới (câu chờ/đang chạy, nút Dừng + cảnh
  báo, câu xong/cảnh báo/lỗi, câu Tiếp
  theo, đơn vị thời gian, nhóm file kết
  quả), tiếng Việt nguyên văn. Tên việc
  `moTa`, thông điệp/lỗi máy chủ giữ
  nguyên.
- Token đợt 36 (#1049, 26/12/2026):
  min-width/min-height/padding/margin 0
  còn lại (48 lượt: 17/10/15/6) sang token
  `--gtdd-khoang-0` đúng giá trị cũ.
  Shorthand padding/margin kèm var()/auto
  và literal 0 vị trí/border giữ nguyên.
  Không đổi hình/API.
- i18n đợt 31 (#1046, 26/12/2026): hộp Đưa
  hồ sơ quét lên trang Chạy bước OCR
  (`DuaHoSoQuet.vue` + câu tiến độ
  `cauTienDo` ở `may-tho.ts` dùng chung)
  sang 29 khóa `dhq.*` vi/en mới (nút mở,
  chọn thư mục/file/ZIP, loại hồ sơ, cảnh
  báo quá lớn/bỏ qua, câu đã đưa, tiến độ),
  tiếng Việt nguyên văn. Tên file/đơn vị và
  lý do bỏ qua của máy chủ giữ nguyên.
- Token đợt 35 (#1049, 26/12/2026): flex
  none còn lại (13 lượt), flex 1 1 kèm token
  bề rộng 56, flex-shrink 0 và opacity 0/1
  (4 lượt) sang token `--gtdd-khong-gian`/
  `--gtdd-gian-56`/`--gtdd-khong-co`/
  `--gtdd-do-mo-0`/`--gtdd-do-mo-100` đúng
  giá trị cũ. flex kèm biến cục bộ --dl-rong
  và lớp Tailwind giữ nguyên. Không đổi
  hình/API.
- i18n đợt 30 (#1046, 26/12/2026): hộp Phiếu
  kê thửa Nhập đơn (`PhieuKeThua.vue` +
  `phieu-ke-thua.ts` + nút mở ở
  `nhap_don.vue`) sang 43 khóa `pkt.*` vi/en
  mới (in phiếu trắng, đọc phiếu, cột bảng,
  câu chờ máy thợ, hỏi đè thửa, câu áp dụng/
  lỗi), tái dùng `chung.huy`, tiếng Việt
  nguyên văn. Cảnh báo/lỗi máy chủ giữ nguyên.
- Token đợt 34 (#1049, 26/12/2026): flex
  shorthand số còn lại (13 lượt: 1, 1 1 0,
  1 1 auto, 0 0 auto), grid-column toàn
  hàng/span 2/4/6 (5), filter nền bản đồ
  chế độ tối, stroke-dasharray nét vẽ và
  order -1 sang token `--gtdd-gian-*`/
  `--gtdd-cot-*`/`--gtdd-loc-nen-ban-do-toi`/
  `--gtdd-net-dut-ve`/`--gtdd-thu-tu-truoc`
  đúng giá trị cũ. flex kèm var() bề rộng,
  flex none/auto, flex-shrink 0 và lớp
  Tailwind giữ nguyên. Không đổi hình/API.
- Token đợt 33 (#1049, 26/12/2026): phần lưới
  `fr` còn lại (26 lượt: CSS, arbitrary
  Tailwind, chuỗi lưới động FormDong) sang
  thang `--gtdd-phan-*` và `line-height`
  không đơn vị (19 lượt) sang thang
  `--gtdd-dong-*` đúng giá trị cũ. `fr` tính
  từ dữ liệu giữ nguyên. Không đổi hình/API.
- i18n đợt 29 (#1046, 26/12/2026): hộp Đối
  chiếu chủ Nhập đơn (`DoiChieuChu.vue` +
  câu ghi ở `doi-chieu-nguon.ts`) sang 36
  khóa `dcc.*` vi/en mới (tiêu đề, cột bảng,
  gợi ý kiểu lệch, nút/câu hỏi dùng tên trên
  đơn/giữ nguyên, thông báo, trạng thái
  trống), tái dùng `chung.huy`, tiếng Việt
  nguyên văn. Tên chủ/đơn và kiểu lệch từ
  máy chủ giữ nguyên.
- Token đợt 32 (#1049, 26/12/2026): hex trắng/đen
  phần in bản đồ (8 lượt) sang token sẵn
  `--gtdd-nen-giay`/`--gtdd-den`; góc 90deg (2),
  tỉ lệ ô ảnh 3/4 + khung ký 3/1, nét SVG
  biểu tượng/chấm ảnh 2 (4) sang token mới
  `--gtdd-goc-90`/`--gtdd-ti-le-anh`/
  `--gtdd-ti-le-ky`/`--gtdd-net-bieu-tuong` đúng
  giá trị cũ. Canvas/SVG thuộc tính giữ nguyên.
  Không đổi hình/API.
- i18n đợt 28 (#1046, 26/12/2026): khung xem
  ảnh dùng chung (`ImageViewer.vue`) sang 21
  khóa `anh.*` vi/en mới (loại trang/số trang,
  trang trước/sau, xoay, theo ô, văn bản OCR,
  toàn màn hình, lỗi tải ảnh/chép, bảng thông
  tin Excel), tiếng Việt nguyên văn. Nhãn
  trang và nội dung `loc`/văn bản máy chủ giữ
  nguyên.
- Tên tiếng Anh đợt 130 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/nhat_ky_xem.py`
  sang tiếng Anh (alias `MODELS`/`REVIEW`, hàm
  nội bộ `_review_columns`/`_flatten`/
  `_summary`/`_history_by_turn`/`_excel_rows`/
  `_cell`, biến nội bộ…). Tên file, hàm/hằng
  công khai router/test gọi trực tiếp, khóa
  dict/JSON và hành vi giữ nguyên.
- Token đợt 31 (#1049, 26/12/2026): toàn bộ
  `font-weight` số còn lại (50 lượt, 16 file)
  sang thang `--gtdd-dam-400/500/600/700` đúng
  giá trị cũ; `normal`/`bold` và thuộc tính
  SVG giữ nguyên. Không đổi hình/API.
- i18n đợt 27 (#1046, 26/12/2026): trang Hướng
  dẫn & Hỏi đáp (`pages/huong_dan.vue`) sang
  23 khóa `hd.*` vi/en mới (hai tab, mục lục,
  ô tìm câu hỏi, nhóm, mở/thu hết, chép liên
  kết, trạng thái trống/đang nạp), tái dùng
  `qtto.loc_tat_ca`, tiếng Việt nguyên văn.
  Nội dung hướng dẫn, câu hỏi/trả lời và tên
  nhóm từ máy chủ giữ nguyên tiếng Việt.
- Tên tiếng Anh đợt 129 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/goi_zip.py`
  sang tiếng Anh (alias
  `content_disposition`, hằng `CHUNK_SIZE`/
  `READ_WHOLE_LIMIT`/`VERSION`, lớp nội bộ
  `_Entry`/`_PackageStream`, hàm nội bộ
  `_dos_datetime`/`_read_whole`/
  `_local_header`/`_central_directory`/
  `_body`/`_chunks`); giữ tên file, hợp đồng
  công khai `GoiZip`/`TepThieu`/
  `chon_khoang`/`tra_loi`, khóa JSON và
  hành vi. Chi tiết:
  `docs/quy-uoc-ten-tieng-anh.md` đợt 129.
- Token đợt 30 (#1049, 26/12/2026): phông/kích thước
  canvas nhãn bản đồ và đo chữ cột lưới thành hằng số
  JS đúng giá trị cũ (canvas không đọc `var()` CSS);
  breakpoint `@media`/`@container` giữ literal vì điều
  kiện CSS không nhận `var()`. Không đổi hình/API.
- Tên tiếng Anh đợt 128 (#1045, 26/12/2026):
  định danh nội bộ
  `trung_tam/tiep_nhan_hoan_tac.py` sang tiếng
  Anh (alias `HISTORY`/`AUDIT_LOG`/`MODELS`/
  `AUDIT_VIEW`/`INTAKE`, hằng `UNDOABLE`/
  `AUTOMATIC`/`SKIPPED`/`ROW_LIMIT`/
  `RECORD_COLUMNS`/`PAGE_COLUMNS`/
  `TIME_COLUMNS`/`OWN_NAMES`/`PAGE_ACTIONS`,
  hàm nội bộ `_groups`/`_undone`/`_latest`/
  `_reason`/`_detail`/`_changed`/`_current`/
  `_value`/`_restore_columns`/`_restore`,
  tham số/biến `session`/`actor`/`record`/
  `group`/`row`/`turn`/`store`…). Tên file,
  hàm công khai `ten`/`lich_su_ho_so`/
  `trang_da_bo`/`hoan_tac`, hằng `KHONG_DUOC`/
  `CAU_DA_CHUYEN` (test gọi trực tiếp), khóa
  dict/JSON, thuộc tính/kwarg gọi ra ngoài,
  câu lỗi và hành vi giữ nguyên.
- Token hoá đợt 29 (#1049, 26/12/2026): toàn
  bộ literal mm in ấn còn lại (19 lượt, trang
  in bản đồ `#in-ban-do`: đẩy ngoài màn hình,
  tiêu đề/phụ đề, khung, thước tỉ lệ, la bàn)
  sang thang `--gtdd-khoang-*-mm` và
  `--gtdd-co-chu-*-mm` (10 token mới), chép
  nguyên giá trị cũ, không đổi hiển thị/API.
  Còn lại breakpoint `@media`/`@container`
  (CSS không nhận `var()` trong điều kiện),
  canvas/đo chữ JS.
- i18n đợt 26 (#1046, 26/12/2026): mục Hồ sơ
  (`MucHoSo.vue`), khung ký toàn màn
  (`KyToanMan.vue`) và vỏ trang Điện thoại
  (`TrangChup.vue`, nhãn bốn mục + câu đang
  cắt/gửi ảnh trong `chup.ts`) sang 70 khóa
  `chup.*` vi/en mới (nút chụp/hồ sơ, hàng đợi
  gửi ảnh, chụp bổ sung/GT hồ sơ khác, hộp hủy
  hồ sơ, quét mã ghép), tiếng Việt nguyên văn.
  Nhãn/trạng thái/cảnh báo từ máy chủ giữ
  nguyên tiếng Việt.
- Tên tiếng Anh đợt 127 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/so_nen.py`
  sang tiếng Anh (alias `STEP_RUNNER`/`SYNC`/
  `HISTORY`/`AUDIT_LOG`/`MODELS`/`REVIEW`/
  `BOOKS`/`TRACKING`/`JOBS`, hằng
  `BATCH_SECONDS`/`BATCH_MAX_SECONDS`/
  `SCRIPT_TIMEOUT`, hàm nội bộ `_after`/
  `_latest_job`/`_read_summary`/`_vn_time`/
  `_file_round`/`_locality_config`/
  `_direct_round`, tham số/biến `session`/
  `ocr_session`/`table`/`actor`/`job`/
  `root`/`locality`/`summary`/`apply`/
  `compute`/`session_factory`/`claim`…).
  Tên file, hàm công khai `khoa`/`bat`/
  `hen`/`cau`/`chay_cap_nhat_so`/`lam`,
  hằng `LOAI_VIEC`/`TOM_TAT`/`DUONG_CU`/
  `CAU_LOI`, khóa dict/tham số việc,
  thuộc tính/kwarg gọi ra ngoài, câu lỗi
  và hành vi giữ nguyên.
- Token hoá UI đợt 28 (#1049, 26/12/2026): literal
  phần trăm còn lại trong khai báo CSS, chuỗi rộng
  cột bảng, color-mix, gradient và calc sang thang
  `--gtdd-khoang-*-phan-tram` đúng giá trị cũ
  (87 lượt dùng, 27 file nguồn; thêm 20 token),
  không đổi hình/API. Độ sáng oklch trong định
  nghĩa màu giữ nguyên.
- Token hoá UI đợt 27 (#1049, 26/12/2026): literal
  viewport vh/vw/dvh còn lại trong khai báo CSS,
  chuỗi chiều cao bảng/khối chia và calc — bản đồ
  toàn màn hình, ký toàn màn, khung xem hồ sơ,
  tiếp nhận, nhập đơn, rà soát OCR — sang thang
  `--gtdd-khoang-*` đúng giá trị cũ (34 lượt dùng,
  12 file nguồn; thêm 16 token gồm px trong cùng
  calc), không đổi hình/API.
- Tên tiếng Anh đợt 126 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/so_theo_doi_sheet.py`
  sang tiếng Anh (alias `MODELS`/`TRACKING`/
  `VILLAGE_TRACKING`/`DAILY_REPORT_DRIVE`/
  `LOCALITY_LEVEL`/`BOOKS`/`DRIVE_STORE`/
  `BACKGROUND_SCHEDULE`/`EXCEL_IO`, hàm nội bộ
  `_number_cell`/`_sort_key`/`_tab_name`,
  tham số/biến `session`/`locality`/`drive`/
  `now`/`rows`/`missing_rows`/`by_village`/
  `by_tab`/`whole_commune`…). Tên file, hàm
  công khai `ten`/`dau`/`co_so`/`dung_xlsx`/
  `dong_bo`/`dong_bo_neu_co`/`chay_mot_luot`/
  `chay_rust`/`luot`/`bat_dau`/`_vong` (test
  gọi trực tiếp), hằng `KHOA_DIA_BAN`/
  `PHIEN_BAN`/`CHU_KY`/`TAB_TONG`/`COT_TONG`/
  `COT_THUA`/`COT_SO`/`RONG`, khóa dict
  `ten`/`tong`/`gcn`/`don`/`thieu`, thuộc
  tính/kwarg gọi ra ngoài, chữ trên Sheet và
  hành vi giữ nguyên.
- i18n đợt 25 (#1046, 26/12/2026): ba mục
  trang Điện thoại — CCCD + ký (`MucDon.vue`),
  Ký bù (`MucKyBu.vue`), Tripod
  (`MucTripod.vue`) — cùng nhãn loại ảnh/trạng
  thái trong `chup.ts` sang 43 khóa `chup.*`
  vi/en (nút chụp/ký, trạng thái trống/lỗi,
  thông báo gửi, hướng dẫn tripod), tiếng
  Việt nguyên văn. Nhãn/cảnh báo từ máy chủ
  giữ nguyên tiếng Việt.
- i18n đợt 24 (#1046, 26/12/2026): mục Nhật ký
  Quản trị trung tâm (`MucNhatKy.vue`) sang
  37 khóa `qtnk.*` vi/en (cột bảng, bộ lọc,
  phân trang, khung chi tiết từng ô, trạng
  thái trống/lỗi), tái dùng khóa `ls.*`/
  `qtnd.*` sẵn có, cột bảng thành computed
  để đổi ngôn ngữ vẽ lại ngay, tiếng Việt
  nguyên văn. Nhãn việc/loại từ máy chủ
  (`nhan`) giữ nguyên tiếng Việt.
- Token hoá UI đợt 26 (#1049, 26/12/2026): literal
  rem/em còn lại trong khai báo CSS/style — đệm vỏ
  trang, khoảng cách/cỡ chữ markdown và hướng dẫn,
  giãn chữ, nhãn bản đồ, cột lịch sử, flex rà soát
  OCR, calc nửa bề rộng sổ theo dõi — sang thang
  `--gtdd-khoang-*`/`--gtdd-co-chu-*` đúng giá trị
  cũ (43 lượt dùng, 11 file nguồn; thêm 27 token
  rem/em, tái dùng token rem đợt 18), không đổi
  hình/API.

- Tên tiếng Anh đợt 125 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/ra_soat.py`
  sang tiếng Anh (alias `MODELS`/`SYNC`/
  `AUDIT_LOG`, hằng `PROJECT_ROOT`/
  `MACHINE_COLUMNS`, hàm nội bộ `_sort_key`,
  tham số/biến `session`/`record`/`row`/
  `table`/`locality`/`ocr_session`/`values`/
  `counts`/`existing`/`missing`…). Tên file,
  hàm công khai `loi`/`ma_hoa`/`giai_ma`/
  `dong_ra_json`/`dong_tu_json`/
  `gia_tri_tu_dong`/`may_tu_dong`/
  `dong_tu_ban_ghi`/`ra_dong`/`anh`/
  `doc_bang`/`cung_ho_so`/`ma_dong_tay`/
  `cac_bang`/`dia_chi_thon`/`nhap_bang`, hằng
  `KHONG_COT`/`REL_THEM_TAY` (module khác
  dùng), tham số kwarg `khoa=`/`ghi_de=`,
  khóa JSON dòng bảng/bản ghi/nhật ký, thuộc
  tính/kwarg gọi ra ngoài, câu lỗi và hành
  vi giữ nguyên.
- i18n đợt 23 (#1046, 26/12/2026): mục Người dùng
  Quản trị trung tâm (`MucNguoiDung.vue` +
  `quan-tri-trung-tam.ts`) sang 42 khóa `qtnd.*`
  vi/en (bảng, hộp Thêm/Sửa, cấp/bỏ quyền,
  khóa/mở khóa, thông báo xong/lỗi), nhãn
  vai/quyền dùng chung khóa `app.*`, tiếng Việt
  nguyên văn.

- Token hoá UI đợt 25 (#1049, 26/12/2026): literal
  px còn lại trong khai báo CSS/style — blur kính
  bản đồ, `text-shadow` nhãn bản đồ, độ dày gạch
  chân, `vertical-align`, bo góc từng góc bảng,
  `flex` shorthand, bề rộng cột ngày mặc định và
  arbitrary Tailwind còn sót (24 lượt dùng, 9 file
  nguồn) sang token đúng giá trị cũ; bổ sung
  `--gtdd-khoang-240/250`. Breakpoint, canvas/đo
  chữ JS và mm in ấn giữ nguyên; không đổi hình/API.
- Tên tiếng Anh đợt 124 (#1045, 26/12/2026):
  định danh nội bộ `trung_tam/chia_gop.py`
  sang tiếng Anh (alias `MODELS`/`REVIEW`/
  `BOOKS`/`LOCALITY_FILES`, hằng
  `UNREADABLE_MESSAGE`, hàm nội bộ
  `_store_content`/`_as_xlsx`, tham số/biến
  `session`/`store`/`actor`/`ocr_session`/
  `table`/`assignments`/`split`/`person`/
  `records`/`rows`/`entries`/`missing`…).
  Tên file, hàm công khai `loi`/`thu_muc`/
  `cac_lan_chia`/`chia`/`danh_dau_da_gop`/
  `ke_hoach_zip`/`doc_bang_tra_ve`/`doc_goc`/
  `dong_hien_tai`/`ung_vien_goc` và `_bay_gio`
  (router gọi), tham số kwarg `khoa=`, khóa
  JSON `id`/`phien`/`luc`/`bang`/`nguoi`/`ten`/
  `ma`/`so_dong`/`thieu_ho_so`/`gop`/`_goc`/
  `khoa`/`nhan`, thuộc tính/kwarg gọi ra
  ngoài, câu lỗi và hành vi giữ nguyên.
- i18n đợt 21 (#1046, 26/12/2026): Quản trị địa
  bàn — thanh bên (tên mục/nhóm `MUC`, trang
  `quan_tri.vue`) sang khóa `qtb.muc_*/qtb.nhom_*`
  và nhãn việc khai `viecKhai` sang 18 khóa
  `qtk.*` vi/en, tiếng Việt nguyên văn.
- Sửa lỗi 500 hồ sơ quét (#1501, 26/12/2026):
  router nhập gọi `ho_so_quet.ghi(...,
  bo_khac=...)` trong khi đợt đổi tên tiếng Anh
  đã đổi tham số thành `remove_others` —
  `TypeError` biến thành HTTP 500 cho mọi
  `PUT /dia-ban/{id}/ho-so-quet` (24 test đỏ
  Kiểm tổng #762/#764). Router gọi đúng
  `remove_others=vao.bo_khac`; trường API
  `bo_khac` và ngữ nghĩa gỡ file khác giữ
  nguyên.
- Token hoá UI đợt 24 (#1049, 26/12/2026): px
  trong `line-height`/`box-shadow`/
  `flex-basis` còn lại (35 khai báo) sang thang
  `--gtdd-khoang-*` và cỡ chữ px trong
  `font:` shorthand (14 khai báo) sang thang
  `--gtdd-co-chu-*` đúng giá trị cũ, bổ sung
  cỡ chữ 9/11px và âm 1/3px; line-height
  không đơn vị, `box-shadow: none`/token bóng
  sẵn có, `font: inherit` và mm in ấn giữ
  nguyên, không đổi hình. Test khoá mới trong
  `ui/web/tests/ui-token.test.ts`.
- i18n đợt 22 (#1046, 26/12/2026): khung Lịch sử
  (`components/lich_su/LichSu.vue` + `lich-su.ts` +
  `nhan-nguon.ts`) sang 47 khóa `ls.*` vi/en, tiếng
  Việt nguyên văn; nhãn nguồn dùng chung mục Nhật
  ký (`MucNhatKy.vue`) đổi theo ngôn ngữ; Hủy dùng
  `chung.huy`. Tiêu đề khung / nhãn phạm vi do
  trang truyền còn tiếng Việt.
- Tên tiếng Anh đợt 123 (#1045, 26/12/2026):
  `trung_tam/phan_loai_sheet.py` — định danh
  nội bộ (alias module, hằng/hàm nội bộ, tham
  số/biến) sang tiếng Anh; tên file, hàm/hằng
  công khai, khóa JSON, thuộc tính/kwarg, câu
  lỗi và hành vi giữ nguyên.
- Sửa số test trong README 5362 → 5363
  (Kiểm tổng #762/#764 collect 5363 ca;
  test_tai_lieu_khop_ma đỏ lệch 1).
- Tên tiếng Anh đợt 122 (#1045, 26/12/2026):
  `trung_tam/lam_viec.py` — định danh nội bộ
  (alias module, hằng/hàm nội bộ, tham
  số/biến) sang tiếng Anh; tên file, hàm/hằng
  công khai, tham số kwarg, cờ CLI, thuộc
  tính/kwarg, câu lỗi và hành vi giữ nguyên.
- Token hoá UI đợt 23 (#1049, 26/12/2026): kích
  thước px trong `width`/`height` còn lại
  (99 khai báo, 18 file, 100 lượt dùng, kể cả
  inline style, `min()`/`calc()` của bản đồ
  và `max-width` calc còn sót) trong
  `ui/web/src` sang thang `--gtdd-khoang-*`
  đúng giá trị cũ, bổ sung 18 token
  18/30/31/32/33/34/41/42/44/52/56/64/72/76/
  150/232/270/300px; kích thước 0/%/vw/vh,
  breakpoint `@media`/`@container` và mm in
  ấn giữ nguyên, không đổi hình. Test khoá
  mới trong `ui/web/tests/ui-token.test.ts`.
- CodeQL tuần (#1347, 25/12/2026): workflow `codeql.yml` chỉ
  `schedule` hằng tuần + `workflow_dispatch`, không
  push/pull_request; matrix actions/csharp/javascript-typescript/
  python/rust build-mode none, ghim SHA v4.39.7. Default setup
  đã tắt 25/12/2026, nhắc chạy CodeQL trước deploy.

- i18n đợt 20 (#1046, 26/12/2026): Quản trị địa
  bàn — tab Quy đổi tờ (`TabQuyDoiTo.vue`) sang
  36 khóa `qtqd.*` vi/en, tiếng Việt nguyên văn;
  nhãn việc khai `viecKhai` còn tiếng Việt.
- Tên tiếng Anh đợt 121 (#1045, 26/12/2026):
  `trung_tam/viec.py` — định danh nội bộ
  (alias module, hàm nội bộ, tham số/biến)
  sang tiếng Anh; tên file, hàm/hằng công
  khai, tham số kwarg, khóa dict, thuộc
  tính/kwarg, câu lỗi và hành vi giữ nguyên.
- Token hoá UI đợt 22 (#1049, 26/12/2026): độ
  dày px trong `border`/`border-*`/
  `border-width`/`outline`/`outline-offset`
  còn lại (84 khai báo, 29 file, 93 lượt dùng)
  trong `ui/web/src` sang thang
  `--gtdd-khoang-*` đúng giá trị cũ, bổ sung
  token 1.5px; viền 0/none, bo góc và mm in
  ấn giữ nguyên, không đổi hình. Test khoá
  mới trong `ui/web/tests/ui-token.test.ts`.
- Token hoá UI đợt 21 (#1049, 26/12/2026): vị trí
  `top/left/right/bottom` px còn lại và `opacity`
  lẻ trong `ui/web/src` sang thang
  `--gtdd-khoang-*` / `--gtdd-do-mo-*` đúng giá
  trị cũ, không đổi hình; vị trí 0/auto/%/vh, mm
  in ấn và opacity 0/1 giữ nguyên.
- i18n đợt 19 (#1046, 26/12/2026): Quản trị địa
  bàn — mục Thôn / TDP (`MucThon.vue`, bảng mọi
  xã + hộp Thêm/Sửa + hộp Bỏ) và mục Tờ bản đồ
  tab Bảng tờ (`MucTo.vue` + nhãn lọc `LOC` của
  `to-ban-do.ts`) qua 73 khóa `qtth.*`/`qtto.*`
  vi/en; tiếng Việt giữ nguyên, chữ thôn/TDP
  theo cấp qua `cap.*`, nút Lưu/Bỏ đủ chữ theo
  cấp xã của hộp; tab Quy đổi tờ
  (`TabQuyDoiTo.vue`) còn tiếng Việt.
- Tên tiếng Anh đợt 120 (#1045, 26/12/2026):
  `trung_tam/ho_so_quet.py` — định danh nội bộ
  (hằng nội bộ, alias module, tham số/biến)
  sang tiếng Anh; tên file, hàm/hằng công
  khai, khóa dict, thuộc tính/kwarg, câu lỗi
  và hành vi giữ nguyên.

- Token hoá đợt 20 (#1049, 26/12/2026): toàn bộ
  thành phần px trong khai báo `padding`/
  `padding-*`/`scroll-padding-*` còn lại của
  `ui/web/src` (116 khai báo, 29 file, 198 lượt
  dùng, gồm calc/max cộng env vùng an toàn) sang
  thang token `--gtdd-khoang-*` đúng giá trị cũ;
  bổ sung token 9/20/22/24/26/36/38/40/60px,
  phần còn lại tái dùng token đợt 18/19.
  `padding` 0, env() thuần và đệm Leaflet giữ
  nguyên; không đổi giao diện/hành vi/API. Test
  khoá mới trong `ui/web/tests/ui-token.test.ts`
  (+2 ca Vitest, README giữ nguyên số test).
- Tên tiếng Anh đợt 119 (#1045, 26/12/2026):
  `trung_tam/don_phien.py` — định danh nội bộ
  (hằng, alias module, tham số/biến) sang tiếng
  Anh; tên file, hàm công khai, khóa dict,
  thuộc tính/kwarg, câu lỗi và hành vi giữ
  nguyên. Selector Kiểm nhanh thêm ánh xạ
  `don_phien` → test nhập đơn kèm ca khóa.

- i18n đợt 18 (#1046, 26/12/2026): Quản trị địa
  bàn — mục Xã / phường (`MucXa.vue`, bảng địa
  bàn + hộp Sửa + hộp Cất) qua 34 khóa `qtxa.*`
  vi/en; tiếng Việt giữ nguyên, giá trị cấp xã
  gửi máy chủ vẫn `Xã`/`Phường`/`Đặc khu` (chỉ
  nhãn ô chọn dịch qua `cap.*`), nhãn việc khai
  từ `quan-tri.ts` còn tiếng Việt.
- TypeScript 7.1.2 cho `ui/web` chạy song song
  TypeScript 6 API (#1463, 26/12/2026):
  `@typescript/native` alias
  `npm:typescript@7.1.2` cung cấp lệnh `tsc`
  7.1.2, còn `typescript` alias
  `npm:@typescript/typescript6@6.0.2` giữ API
  6.0.3 cho `vue-tsc` và `typescript-eslint`
  (cả hai chưa hỗ trợ API TypeScript 7).
  Kiểm nhanh của #1463 đỏ vì bump thẳng
  `typescript` lên 7.1.2 làm `vue-tsc` vỡ
  `ERR_PACKAGE_PATH_NOT_EXPORTED ./lib/tsc`
  và ESLint dừng với
  `typescript-eslint does not support TS 7.0`.
- i18n đợt 17 (#1046, 26/12/2026): Quản trị địa
  bàn — mục Tổng quan (`MucTongQuan.vue`), khung
  Thử quy đổi tờ (`ThuQuyDoiTo.vue`), thanh bên
  Quản trị (`ThanhBenQuanTri.vue`) và mục Tỉnh /
  thành phố (`MucTinh.vue`) qua 54 khóa
  `qttq.*`/`qtqd.*`/`qtb.*`/`qtti.*` vi/en; tiếng
  Việt giữ nguyên, giá trị cấp gửi máy chủ vẫn
  `Tỉnh`/`Thành phố` (chỉ nhãn ô chọn dịch), nhãn
  việc khai/menu/lý do máy chủ còn tiếng Việt.
- Token hoá đợt 19 (#1049, 26/12/2026): toàn bộ
  thành phần px trong khai báo `margin`/`margin-*`
  còn lại của `ui/web/src` (39 khai báo, 15 file,
  gồm inline style chuỗi JS của bản đồ) sang thang
  token `--gtdd-khoang-*` đúng giá trị cũ; bổ sung
  token 3/5/7/14px và giá trị âm 4/6/13/18/22px,
  phần còn lại tái dùng token đợt 18. `margin`
  0/auto, cỡ em của markdown và mm in ấn giữ
  nguyên; không đổi giao diện/hành vi/API. Test
  khoá mới trong `ui/web/tests/ui-token.test.ts`
  (+2 ca Vitest, README giữ nguyên số test).
- Tên tiếng Anh đợt 118 (#1045, 26/12/2026):
  định danh nội bộ của `trung_tam/chu_don.py`
  (thông tin chủ theo đơn, 191 dòng) sang
  tiếng Anh (`MAP`/`OWNER_COLUMN`/
  `PARCEL_CODE_KEY`/`NO_STEP1_MESSAGE`,
  `_core`/`_compact`/`_code_of`/`_write`/
  `_hash`/`_KeptSet`/`_pick`,
  `session`/`locality_id`/`actor`/`form`/
  `parcels`/`computed`/`names_by_parcel`…).
  Tên file, hàm công khai + kwarg `xoa`, khóa
  dict, cột/bảng CSDL, câu lỗi và hành vi giữ
  nguyên.

- Tên tiếng Anh đợt 117 (#1045, 25/12/2026):
  định danh nội bộ của
  `trung_tam/trien_khai/phat_hanh_goi.py` (phát
  hành gói mã cho app tự cập nhật, 148 dòng)
  sang tiếng Anh (`PROJECT_ROOT`/
  `TAURI_APP_DIR`/`SERVER_PACKAGE_DIR`/
  `SERVER_TEMP_DIR`/`SERVER_PORT`,
  `run`/`run_rust`/`default_signing_key`/
  `sign_file`, `manifest`/`signatures`/
  `notes`/`released_at`/`payload`/`part`/
  `binary`/`exit_code`/`parser`/`args`/
  `temp_dir`/`file_names`/`package_type`/
  `server_target_dir`/`install_prefix`/
  `keep_filter`/`commands`/`response_text`,
  dest CLI `host`/`package`/`key`/`notes`/
  `signing_key`/`package_type` ghim metavar
  giữ `--help` từng byte); selector Kiểm
  nhanh ánh xạ riêng file này sang
  `test_goi_ma` + parity
  `test_phat_hanh_goi_rust` kèm ca khóa. Tên
  file, hàm `main`/`phan_cua`/`tao_goi_json`,
  cờ CLI, khóa `goi.json`, đường máy chủ/
  tạm, chuỗi lệnh ssh/scp/install/find/curl,
  câu in/dừng, mã thoát giữ nguyên. #1045
  giữ mở.

- i18n đợt 16 (#1046, 25/12/2026): cụm còn lại của
  Rà soát OCR — lưới hồ sơ chế độ Bảng
  (`LuoiHoSo.vue`: thông báo hoàn tác/chép/ngày
  sai/khối dán, menu cột/dòng, gợi ý kéo chép) qua
  21 khóa `rslh.*` và hộp Báo cáo Bước 5 / bàn giao
  (`BaoCaoTrungTam.vue` + helper `bao-cao.ts`,
  `bao-cao-tt.ts`, `cauDangTai` ở
  `chia-gop-nguon.ts`: ô chọn, khối (cả xã), kèm
  Thông báo, ô số, bảng báo cáo/hồ sơ, hộp đánh
  dấu, câu việc/ước gói/Drive/tải gói) qua 123
  khóa `rsbc.*` vi/en (Hủy dùng lại `chung.huy`);
  tiếng Việt giữ nguyên từng chữ, đổi ngôn ngữ vẽ
  lại ngay. Ô Chế độ xuất chọn theo mã
  dat-chuan/tach thay vì nhãn tiếng Việt (gửi máy
  chủ vẫn `tach_chua_dat`); tên
  phiên/bảng/báo cáo/thôn/file, ghi chú, câu máy
  chủ và giá trị gửi máy chủ giữ nguyên. #1046 giữ
  mở chờ rà soát tổng thể ngoài Rà soát OCR.

- Băm ZIP tách gói phát hành theo khúc ở Rust
  (#1029, 25/12/2026): `tach_goi` ghi từng mục
  ZIP theo khúc 1 MiB hai bản và Python băm tệp
  tách bằng `goi_ma.sha256_tep` theo khúc, nhưng
  Rust `phan()` còn `fs::read` trọn ZIP tách
  (`python_*.zip` vài trăm MB, trần gói giải nén
  2 GiB) vào RAM chỉ để lấy sha256 + cỡ. Nay
  `phan()` đọc/băm theo khúc 1 MiB, đếm cỡ thực;
  sha256/cỡ/tên/dấu và câu nhường khi không đọc
  lại được giữ nguyên, không hạ trần nào. Unit
  test Rust mới (tệp >2 khúc + tệp thiếu), test
  parity sẵn có mở rộng, README giữ 5362. #1029
  giữ mở phần hạ trần ZIP ingest/thân theo tuyến
  sau khi đo payload thật.

- Token khoảng gap đợt 18 (#1049,
  25/12/2026): 11 token thang
  `--gtdd-khoang-*` (1/2/4/6/8/10/12/16px và
  .5/.75/1rem giữ nguyên rem) cho toàn bộ
  64 khai báo `gap: <literal>` còn lại ở
  26 file trong `ui/web/src` (5 khai báo hai
  giá trị hàng/cột, 69 lượt dùng) — giá trị
  nguyên trạng, không đổi hình/API; thang
  `gap-*` của Tailwind giữ nguyên. Test khoá
  ui-token +2 (Vitest, README giữ 5362).
  #1049 giữ mở.

- Kiểm nhanh PR docs không chờ may-chinh
  (#1347 lát 3, 25/12/2026): job chọn test
  của `kiem-nhanh.yml` chạy hosted
  (`ubuntu-latest`), selector xuất thêm
  `can_chay_may_chinh`; selector hoàn toàn
  rỗng (docs/changelog trừ README) thì job
  trên máy chạy riêng bị bỏ qua, cổng
  "Kiểm nhanh phần thay đổi" (tên check bắt
  buộc giữ nguyên) xanh hosted, Tự động hoá
  sau CI báo/tự gộp như cũ. PR sửa code,
  `can_kiem_tong` và phụ thuộc vẫn chạy/đỏ
  trên may-chinh nguyên trạng; không
  paths-ignore docs, không đụng
  `codeql.yml`/`kiem.yml`. Audit workflow:
  vòng đời PR changelog-only còn 4 lượt
  workflow (≤6 theo tiêu chí #1347). Test
  khoá mới
  `test_kiem_nhanh_docs_khong_cho_may_chinh`,
  README 5361 → 5362. #1347 giữ mở phần
  CodeQL weekly (PR #1407 parked).

- i18n đợt 14 (#1046, 25/12/2026): hộp Chia phiên
  Rà soát OCR (`ChiaPhien.vue` + hai câu chặn nút
  Chia trong `chia-gop.ts` — tiêu đề, Chia thành/
  Số phần, công tắc Chỉ giao hồ sơ còn dòng Chưa
  kiểm, Chia đều lại, huy hiệu đếm phần, nhãn cột,
  Các lần đã chia, menu/nút Tải ZIP) qua 29 khóa
  `rscp.*` vi/en (Hủy dùng lại `chung.huy`); tiếng
  Việt giữ nguyên từng chữ, tên phần gửi máy chủ
  (`tenPhan`/`thanGiao`) và tên phần/câu máy chủ
  trả giữ nguyên. README giữ 5361 (Vitest không
  đếm). #1046 giữ mở (LuoiHoSo.vue, BaoCaoTrungTam.vue
  còn chuỗi cứng; GopBang.vue đã xong ở đợt 15 dưới đây).

- Token cỡ chữ px đợt 17 (#1049, 25/12/2026):
  8 token thang `--gtdd-co-chu-*` (12/12.5/13/14/
  15/16/20/26px) cho toàn bộ 82 chỗ cỡ chữ px
  literal còn lại trong `ui/web/src` (79 chỗ
  `font-size: …px` + 3 lớp `text-[…px]`, lớp
  arbitrary ghi `text-[length:var(--gtdd-co-chu-…)]`
  để Tailwind không hiểu thành màu chữ) — giá trị
  nguyên trạng, không đổi hình/API; `font:`
  shorthand (nhãn bản đồ, panel ảnh), cỡ em/rem
  tương đối và cỡ mm in ấn giữ nguyên. Test khoá
  ui-token +2, README giữ 5361. #1049 giữ mở.
- Tên tiếng Anh đợt 116 (#1045, 25/12/2026):
  `trung_tam/trien_khai/phat_hanh_android.py` —
  định danh nội bộ sang tiếng Anh
  (`PROJECT_ROOT`/`BUILT_APK`/`PLATFORM`, alias
  `SERVER_PORT`/`run`/`run_rust`/`upload_release`,
  tham số/biến `version`/`notes`/`released_at`/
  `response_text`/`release_manifest`/`payload`/
  `hasher`/`staged_apk`…, dest CLI
  `host`/`key`/`notes`/`skip_build` ghim metavar
  `may`/`KHOA`/`GHI_CHU`); selector ánh xạ riêng
  file này sang `test_ban_app` +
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
  nguyên. Không thêm/bớt test (chỉ thêm assert
  vào test selector sẵn có; README giữ nguyên
  số test).
- Nâng `actions/cache` 4.3.0 → 6.1.0 trong
  `.github/workflows/arm64.yml` (#1454 Dependabot,
  25/12/2026; ghim SHA đầy đủ kèm chú thích phiên
  bản như cũ, chỗ dùng duy nhất của cache trong
  workflow) và sửa đỏ Kiểm nhanh của chính PR đó:
  selector chọn test bắt `can_kiem_tong` cho mọi
  diff `arm64.yml` dù Kiểm tổng không chạy workflow
  này (chỉ `workflow_dispatch` / push `main` đổi
  `rust/**` trên `ubuntu-24.04-arm`). Nay `arm64.yml`
  ánh xạ tới `test_cau_hinh_github.py` (YAML hợp lệ,
  ghim SHA, permissions) như `vbdlis.yml` từ
  16/12/2026; workflow cổng/dựng còn lại
  (`kiem.yml`, `rust.yml`, workflow lạ) vẫn bắt
  Kiểm tổng. Không đổi mã sản xuất, không thêm test
  mới (sửa ca khoá trong `test_chon_test_nhanh.py`).
- Sửa 2 test đỏ Kiểm tổng #760 (25/12/2026): xuất
  Excel nhật ký bản Rust (`nhat_ky_xuat.rs`) còn tự
  dựng `Content-Disposition` chỉ `filename="..."`
  trong khi Python qua `dau_ten_file` (#1434/#1442)
  kèm `filename*=UTF-8''...` — nay Rust dùng chung
  `tep::dau_ten_file`, khớp từng byte kể cả tên
  ASCII; kỳ vọng cũ trong
  `test_tai_file_header_va_nhat_ky` (báo cáo ngày)
  cập nhật theo header đủ hai bản. Không thêm/bớt
  test (README giữ nguyên số), không deploy; #1185
  cập nhật main + Kiểm tổng lại sau khi phần này
  gộp.
- i18n đợt 15 (#1046, 25/12/2026): hộp So sánh /
  Gộp bảng trả về của Rà soát OCR (`GopBang.vue`)
  qua 81 khóa `rsgb.*` vi/en — tiêu đề, màn chọn
  bảng, ba tab Ô khác nhau/Dòng thêm/Dòng xóa,
  lọc, menu lấy hết, nhãn cột bốn bảng, huy hiệu,
  tooltip lấy giá trị, khối thêm/xóa, chân hộp và
  hộp xác nhận Ghi; tiếng Việt nguyên chữ, đổi
  ngôn ngữ vẽ lại ngay. Tên bảng/phiên/file/phần,
  nhãn nguồn, câu máy chủ và giá trị chọn gửi máy
  chủ giữ nguyên. #1046 giữ mở (còn `LuoiHoSo.vue`,
  `BaoCaoTrungTam.vue`).
- Băm Idempotency-Key không sao chép cả thân lớn
  (#1029, 25/12/2026): rà phần stream thân lớn còn
  tồn sau #1429/#1439 — thân thô/form/JSON đã
  stream hoặc gom theo trần tuyến, trần đồng thời
  6 chỗ hai bản; chỗ còn sửa ngay là băm chống gửi
  trùng sao chép cả thân để nối đầu băm (Python
  `encode() + body`, thân tới 300 MB; Rust
  `extend_from_slice(self.than)`, tuyến 64 MB
  ocr-xong/tep-xong). Nay băm tăng dần hai bản
  (`hasher.update` / `ban_web::bam_hex_phan`), giá
  trị băm không đổi, không hạ trần nào. Test mới
  `test_bam_khoa_lap_khong_sao_chep_than_hai_ban`
  + unit test Rust, README 5360 → 5361 test
  (sau khi gộp main chứa #1347).
  #1029 giữ mở phần hạ trần ZIP ingest / thân theo
  tuyến sau khi đo payload thật.
- Sửa test đỏ Kiểm tổng #759 (25/12/2026): regex
  `Content-Disposition` trong test xuất CSV VBDLIS
  (Python + Rust) và xuất Excel nhật ký cập nhật theo
  header RFC 5987 hiện tại (`filename="..."` kèm
  `filename*=UTF-8''...` cùng tên, từ #1434/#1442);
  trước đó regex chỉ nhận `filename=` nên
  `test_xuat_csv_doi_chieu_loc_va_thu_tu` đỏ. Không đổi
  mã sản xuất.

- Tên tiếng Anh đợt 115 (#1045, 25/12/2026):
  `trung_tam/trien_khai/dang_nhap_drive.py` (cấp token
  Drive `drive.file` cho sao lưu máy chủ) chuyển định
  danh nội bộ sang tiếng Anh (`PROJECT_ROOT`/`SCOPES`/
  `TOKEN_DESTINATION`/`WRITE_COMMAND`, alias
  `config`/`store_auth`/`rust_command`, biến
  `response`/`store_credentials`/`exit_code`/`parser`/
  `args`/`store_gmail`/`credentials`/`payload`, dest
  CLI `host`/`key`/`other_account` ghim metavar
  `may`/`KHOA`); test vận hành cập nhật
  `WRITE_COMMAND`/`TOKEN_DESTINATION`, selector Kiểm
  nhanh ánh xạ riêng file này sang parity Rust + so
  Gmail kho ở gốc `tests/` và test vận hành (glob
  generic `may_chu_trung_tam/test_*dang_nhap_drive*.py`
  không khớp file nào), kèm ca khóa trong
  `tests/test_chon_test_nhanh.py`. Tên file, hàm
  `main`/`gmail_kho`/`chay_rust`, cờ CLI
  `--khoa`/`--client`/`--tai-khoan-khac` + `--help`
  từng byte, phạm vi OAuth, đường token đích, lệnh
  ssh ghi token (root:banin 640), câu in/dừng, mã
  thoát và hành vi so Gmail kho giữ nguyên. Không
  thêm/bớt test (README giữ nguyên số test).
- Phủ Dependabot + quét bảo mật tuần cho vỏ
  desktop `vo_app/` (#1347, 25/12/2026): trước
  đây gói npm (`vo_app/`) và crate Tauri
  (`vo_app/src-tauri/`) sót khỏi Dependabot
  (chỉ `/ui/web` + `/rust`) lẫn workflow *Quét
  bảo mật* (npm/cargo audit + Semgrep không
  chạm `vo_app`). Nay Dependabot thêm npm
  `/vo_app` + cargo `/vo_app/src-tauri` (monthly,
  cooldown 7 ngày, nhóm riêng), quét tuần thêm
  cargo audit `vo_app/src-tauri`, npm audit
  `vo_app` mức cao, Semgrep thêm `vo_app/src`;
  test khoá mới
  `test_quet_va_dependabot_phu_vo_app`, README
  5359 → 5360. Không đụng `kiem.yml` (cargo
  deny vẫn chỉ `rust/`), không đổi code sản
  phẩm/bản gói. #1347 giữ mở phần CodeQL
  (PR #1407 parked, chỉ lịch tuần + trước
  deploy theo chốt Walter).
- Token bề rộng arbitrary đợt 16 (#1049,
  25/12/2026): 8 token mới cho toàn bộ 11 chỗ
  lớp `w-/max-w-/min-w-[literal]` còn lại trong
  `ui/web/src` (hộp thoại 96vw, tuỳ chọn OCR 90vw,
  ô Hồ sơ/Dòng rà soát 22/28rem, ô tìm sổ theo dõi
  18rem, khai báo xã 250px, ô chủ phiếu kế thừa
  220px, quyền người dùng 200px; slideover thanh
  bên dùng lại `--gtdd-thanh-ben-rong` 280px) —
  giá trị nguyên trạng, không đổi hình/API, test
  khoá ui-token +2, README giữ 5360. #1049 giữ mở.
- Sửa test đỏ Kiểm tổng #758 (25/12/2026):
  `test_lam_viec_rust_trung_python` lệch `su_kien` phần
  tử 0 — `doi_tuong_id` là varchar id việc dạng chuỗi,
  hai lượt Python/Rust lệch theo bộ đếm `don_bang` giữ
  (69/89) mà `_anh` chỉ chuẩn hoá id dạng int. Nay map
  chuỗi số sang nhãn việc như `id` trong `du_lieu`
  (chặt hơn, không nới parity; `dia_ban_id` hai phía
  đều có giá trị). Không đổi mã sản xuất.
- i18n đợt 13 (#1046, 25/12/2026): form một dòng
  Rà soát OCR (`FormDong.vue` — câu xung đột khi
  Lưu, huy hiệu Cần xem, gợi ý ô J/C, nhãn
  Nam/Nữ và ba trạng thái, Ghi chú người kiểm,
  ba nút Lưu / Lưu và sang dòng kế / Thêm dòng
  chép) qua 17 khóa `rsfd.*` vi/en; tiếng Việt
  giữ nguyên từng chữ, giá trị gửi máy chủ
  (Nam/Nữ, Chưa kiểm/Đã kiểm/Loại bỏ), tên cột
  máy chủ trả, lý do xung đột và gợi ý ô D giữ
  nguyên. README giữ 5360 (Vitest không đếm).
  #1046 giữ mở (LuoiHoSo.vue còn chuỗi cứng).
- Thống nhất Content-Disposition qua `dau_ten_file`
  (#1033, 25/12/2026): còn 2 chỗ dựng header tự chế —
  `nhap_don._tai` (đơn/thông báo DOCX/PDF) lọc ASCII
  bằng `encode('ascii','ignore')` xóa hẳn chữ có dấu
  khỏi `filename` dự phòng và viết `filename*=utf-8''`
  thường lệch quy ước, `don_dkdd.in_ca_ngay` là
  `filename="don_<ngày>.pdf"` thô cuối cùng trong
  routers. Nay cả hai qua `dau_ten_file` RFC 5987
  (thêm tham số `fallback` giữ tên dự phòng
  `Don_dang_ky.*`/`Thong_bao.*`); parity Rust
  `tep::dau_ten_file_du_phong` (`nhap_don_giay::tai`,
  tách `loi::chu::ten_ascii`) và `don_in.rs` inline.
  Tên hiển thị/nội dung/quyền/cache giữ nguyên, test
  khóa cập nhật trong test sẵn có, README giữ 5360.
  #1033 giữ mở phần `--no-sandbox` chờ Walter.
- Token chiều cao tối thiểu đợt 15 (#1049,
  25/12/2026): 16 token `--gtdd-*-cao-toi-thieu` cho
  toàn bộ 16 chỗ `min-height` literal khác 0 còn lại
  trong CSS (vỏ trang/đăng nhập 100vh, trang chụp
  100dvh, khung tripod 200px, nút đăng nhập 44px,
  hàng đầu/mục/ô 28–40px, thông báo bản đồ 14px) —
  giá trị nguyên trạng, không đổi hình/API;
  `min-height: 0` và thang `min-h-*` Tailwind giữ
  nguyên. Test khoá ui-token +2 (Vitest, README giữ
  5359). #1049 giữ mở.
- Cổng vận hành nhận timer kho `masked-runtime` (#1078,
  25/12/2026): `cai_van_hanh.sh` đã giữ nguyên timer
  kho Drive `masked`/`masked-runtime` qua deploy, nhưng
  `scripts/kiem_cong_van_hanh.py` chỉ nhận
  `disabled`/`masked` — khai đúng `masked-runtime` từ
  `systemctl is-enabled` thật bị báo "chưa khai trạng
  thái" và hướng dẫn kiểm `disabled`. Nay cổng nhận cả
  ba trạng thái tắt, việc tay của masked ghi bước cuối
  `unmask` + chạy lại `cai_van_hanh.sh` thay vì
  `enable` thẳng (systemctl từ chối unit masked);
  `docs/quan-tri-may-chu.md` mục 9 bổ sung giá trị
  `kho_timer`. Mở rộng test #1078 sẵn có, README giữ
  5359 test. Không bật timer, không xóa marker;
  #1078 giữ mở chờ Walter duyệt số dấu chết.
- Tên tiếng Anh đợt 114 (#1045, 25/12/2026):
  `trung_tam/trien_khai/thu_rust.py` (chạy thử nhị
  phân Rust phủ phân loại trước khi bật) chuyển định
  danh nội bộ sang tiếng Anh (`PROJECT_ROOT`,
  `OWNER_ASSIGNMENTS`, alias
  `CLASSIFICATION_OVERLAY`/`xlsx_compare`, biến
  `program`/`workbook`/`sheet_name`/`sheet`/`buffer`/
  `python_output`/`expected_result`/`temp_dir`/
  `input_path`/`assignments_path`/`output_path`/
  `result`/`error`/`differences`); selector Kiểm
  nhanh ánh xạ `thu_rust` sang test phủ Rust (glob
  `test_*thu_rust*.py` không khớp file nào), kèm ca
  khóa trong `tests/test_chon_test_nhanh.py`. Tên
  file, hàm `main`, khóa JSON quy chủ
  (`can`/`ngoai`/`ho_so`), tên sheet/cột, tên file
  tạm (`vao.xlsx`/`qc.json`/`ra.xlsx`), tiền tố thư
  mục tạm, câu in ra, mã thoát và hành vi so từng ô
  với bản Python giữ nguyên. README giữ 5360 test
  (không thêm/bớt test).
- Flake connection reset đường may_khach (#1140, họ
  #1139/#1192, 25/12/2026): `_Duong.handle_request`
  (`tests/may_chu_trung_tam/http_that.py`, đường gọi
  chính của bộ test HTTP thật) trước đây không thử
  lại khi vỡ kết nối pool như `http_that.goi` — nay
  GET/HEAD không thân vỡ ReadError/WriteError/
  RemoteProtocolError (WinError 10053/10054, máy chủ
  đóng kết nối rỗi đúng lúc pool tái dùng) thử lại
  đúng một lần trên kết nối mới với yêu cầu dựng mới
  không mang stream cũ; phương thức ghi/GET có thân
  (có thể đã ghi xong), Timeout (test chủ ý ngắt),
  ConnectError (máy chủ chết thật) và lỗi lần hai
  ném nguyên, `truoc()` chỉ chạy một lần. Thêm 1
  test khóa trong `test_gioi_han_keepalive.py`,
  README 5358 → 5359 test. #1140 giữ mở tới khi
  Kiểm tổng gom xanh không tái diễn flake socket.
- Trần đồng thời thân lớn ở cửa Rust (#1029,
  25/12/2026): thân thô 30–300 MB đã stream theo
  khúc hai bản và Python giữ trần đồng thời
  `SO_THAN_LON = 6` cho thân > 1 MB, nhưng tuyến
  Rust xử lý trực tiếp (thân JSON gom tới 64 MB,
  form ảnh 26 MB, thân thô stream tới 300 MB ra
  đĩa) không qua `bao_mat.LopBaoMat` nên mở được
  vô hạn thân lớn cùng lúc, header `Authorization`
  giả cũng nâng được trần. Nay cửa Rust đếm cùng
  trần 6 chỗ ở cửa vào (`than_lon.rs`): khai độ
  dài > 1 MB xin chỗ ngay, chunked đếm byte thực
  vượt ngưỡng mới xin, hết chỗ trả `503 qua_tai`
  + `Retry-After: 3` đúng thân lỗi Python, chỗ giữ
  tới khi trả lời gửi xong; thân quá trần vẫn
  `413` đi trước, hai tuyến đăng nhập miễn ở cửa
  (đếm tần suất trước như Python). Không hạ trần
  nào; unit test Rust mới + test parity hằng hai
  bản trong `test_bao_mat_cum_d.py`, README giữ
  5358. #1029 giữ mở phần hạ trần ZIP ingest /
  thân theo tuyến sau khi đo payload thật.
- i18n đợt 12 (#1046, 25/12/2026): mục Hạn lưu
  Quản trị trung tâm (`MucHanLuu.vue` + `han-luu.ts`
  — xóa theo hồ sơ, xóa ảnh đã bàn giao quá hạn,
  hộp hỏi hai bước, 13 nhãn số đếm, câu bỏ qua)
  qua 42 khóa `qthl.*` vi/en; tiếng Việt giữ
  nguyên từng chữ, câu máy chủ trả (`tt.loi`/
  `tt.xong`), mã hồ sơ và lý do gửi máy chủ giữ
  nguyên. README giữ 5358 (Vitest không đếm).
  #1046 giữ mở (LuoiHoSo.vue/FormDong.vue còn
  chuỗi cứng).
- Token tầng xếp đợt 14 (#1049, 25/12/2026): 14 token
  `--gtdd-tang-*` cho toàn bộ 21 chỗ `z-index` literal
  còn lại trong CSS (thanh bên/quản trị 20, nút thu/
  đóng bản đồ 1, lớp in bản đồ/ảnh mở rộng 1000, lưới
  rà soát 5/4/6/3, danh sách ô chọn 50, điều hướng
  hướng dẫn 5, nhập đơn 3/2) — giá trị nguyên trạng,
  không đổi hình/API; `zIndex` pane Leaflet (JS) và
  thang `z-*` Tailwind giữ nguyên. Test khoá ui-token
  +2 (Vitest, README giữ 5358). #1049 giữ mở.
- Tên tiếng Anh đợt 113 (#1045, 25/12/2026):
  `trung_tam/__main__.py` — định danh nội bộ sang
  tiếng Anh (`GRACEFUL_SHUTDOWN_SECONDS`, alias
  `daily_report_schedule`/`classification_sheet`/
  `tracking_sheet`/`HideQueryInLog`/
  `HideTicketInLog`/`create_app`, biến
  `parser`/`args`, `dest='host'`/`'port'` ghim
  metavar `DIA_CHI`/`CONG`); test nền/quan sát cập
  nhật alias, selector Kiểm nhanh ánh xạ
  `__main__` sang test `nen`/`quan_sat` (glob cũ
  không khớp file nào) kèm ca khóa. Tên file, hàm
  `main`, cờ CLI `--dia-chi`/`--cong` + mặc định
  `127.0.0.1`/`8600`, `--help` từng byte, tên công
  khai của mô-đun được import, hạn dừng 5 giây, ba
  luồng nền và hành vi giữ nguyên. #1045 giữ mở.
- Tên tiếng Anh đợt 112 (#1045, 25/12/2026):
  `trung_tam/ban_tho.py` — 4 hằng nội bộ sang tiếng
  Anh (`THU_MUC`→`BUNDLE_DIR`, `TEN_HIEN_TAI`→
  `CURRENT_NAME`, `TEN_KE`→`SUMS_NAME`, `CAN`→
  `REQUIRED`; `SOURCE_NAME`/regex/biến cục bộ đã
  tiếng Anh từ trước); test bộ máy thợ cập nhật theo.
  Tên file/thư mục trên đĩa (`ban_tho/`, `HIEN_TAI`,
  `SHA256SUMS`, `NGUON`), hàm công khai
  (`doc_ke`/`doc_nguon`/`doc_bo`), khóa JSON mô tả
  (`ban`/`dau`/`tep`…) và hành vi giữ nguyên.
  #1045 giữ mở.
- i18n đợt 11 (#1046, 25/12/2026): phím/lệnh Rà soát
  OCR (`phim-ra-soat.ts` — hộp Phím tắt `?`/Ctrl K)
  qua 43 khóa `rsph.*` vi/en; tiếng Việt giữ
  nguyên từng chữ, tên trạng thái `TRANG_THAI` và
  phím tắt giữ nguyên. README giữ 5358 (Vitest không
  đếm). #1046 giữ mở (LuoiHoSo.vue/FormDong.vue còn
  chuỗi cứng).
- Token bề rộng đợt 13 (#1049, 25/12/2026): 13 token
  `--gtdd-*-rong-toi-da/toi-thieu` cho bề rộng
  tối đa/tối thiểu literal còn lại trong CSS
  (thẻ đăng nhập 400px, trang chụp 520px, gợi ý
  nhập đơn 420px, nhãn/hộp bản đồ 232/230px, ô số
  110px, ô lưới 7rem, danh sách ô chọn 12rem, nhãn
  ảnh 64px, số ngày/ảnh chụp 22/20px, ô nhập nhiều
  56px, ô bảng hướng dẫn 7.5em) — giá trị nguyên
  trạng, không đổi hình/API; `min-width: 0/%`,
  breakpoint và thang Tailwind giữ nguyên. Test khoá
  ui-token +2 (Vitest, README giữ 5358). #1049 giữ mở.
- httpx limits mã sản xuất (#1192, 25/12/2026): 3
  `httpx.Client` thật còn thiếu `limits=` sau #1413
  (`day_len.tao_gui`, `dong_bo_tdp` Drive,
  `tho.tao_may_chu`) nay dùng keep-alive hạn 1 giây
  như tests — mặc định 5 giây đua hạn keep-alive
  uvicorn, pool tái dùng kết nối máy chủ vừa đóng
  (WinError 10053/10054). Chốt AST
  `test_gioi_han_keepalive.py` mở rộng quét cả
  `trung_tam/`. Timeout/header/hành vi giữ nguyên;
  #1192 giữ mở chờ Kiểm tổng gom.
- Quote filename + nosniff/CSP tệp inline (#1033,
  25/12/2026): 3 tuyến tải tệp còn `filename="…"` thô
  (CSV VBDLIS `dia_ban.py`, xuất nhật ký, tải báo cáo
  ngày) nay qua `dau_ten_file` RFC 5987
  (`filename` ASCII + `filename*=UTF-8''…` quote) như
  `tho.py`; xuất nhật ký + tải báo cáo ngày thêm
  `nosniff` tường minh; ảnh kế hoạch inline
  (`tho.anh_ke_hoach`) gắn `nosniff` + CSP `sandbox`
  ngay tại tuyến. Bản Rust VBDLIS/báo cáo ngày đổi
  cùng kỳ vọng. Phần `--no-sandbox` Chromium chờ
  Walter, #1033 giữ mở. README 5358 → 5358 test.

- Tên tiếng Anh đợt 111 (#1045, 25/12/2026):
  `trung_tam/viec_ton.py` — 8 alias import nội bộ sang
  tiếng Anh (`RUNNER`/`WORKER`/`MODELS`/`REVIEW`/
  `BACKGROUND`/`INTAKE`/`JOBS`/`SHEET_JOB_TYPE`; hằng/
  tham số/biến cục bộ của module đã tiếng Anh từ
  trước); test việc tồn cập nhật `viec_ton.WORKER`,
  selector glob `test_*viec_ton*.py` đã khớp test riêng
  nên không đổi. Tên file, hàm/hằng công khai (`tinh`,
  `INTAKE_BACKLOG_DAYS`/`BACKGROUND_JOB_TYPES`/
  `MAX_MY_JOBS`/`UNCONVERTED_STATUSES`), khóa JSON
  thanh bên (`may_tho`/`viec`/`ton`…), tên cột/bảng
  CSDL, câu tiếng Việt và hành vi đếm việc tồn giữ
  nguyên. #1045 giữ mở.
- Chip trạng thái đủ tương phản sáng/tối (#1047,
  25/12/2026): chip trạng thái thửa (thẻ thửa), chip
  chú giải bản đồ và chip màu bộ trước đây chữ trắng
  cố định trên nền màu nghiệp vụ — chỉ 2,24 : 1 trên
  xanh lá "Có chủ" #00c853, 2,26 : 1 trên cam "Chưa
  có chủ" #ff9100, 1,45 : 1 trên xám nhạt "TDP khác"
  #cfd8dc (AA chữ 12 px là 4,5 : 1) ở cả hai chế độ.
  Nay `chuTrenMau` (`components/chung/mau-chip.ts`)
  chọn chữ đen/trắng theo độ sáng nền, nền/ý nghĩa
  màu giữ nguyên; mọi nền #rrggbb đạt ≥ 4,58 : 1.
  Chip `UBadge` subtle (nền màu/10 + chữ cùng màu)
  sáng chỉ 3,3–4,4 : 1 nên `--ui-success/warning/
  error` đậm thêm một bậc cùng họ màu
  (#166534/#92400e/#b91c1c), thêm `--ui-info`
  #1d4ed8 sáng / #93c5fd tối, `--ui-error` tối
  #f87171 → #fca5a5 (subtle trên nền phụ tối
  4,48 → 6,17 : 1); `UAlert` dùng chung biến nên
  đổi theo. Chip "Đơn:"/cột ẩn đã đạt AA cả hai chế
  độ, bảng màu biểu đồ phân loại ≥ 3,5 : 1 trên nền
  tối — khóa bằng test Vitest mới
  `chip-trang-thai-1047` (21 test, không tính vào số
  test README 5358). Còn lại của #1047: vỏ desktop
  `vo_app` vẫn chỉ sáng (không có chip), app quét
  riêng, kiểm thị giác thiết bị thật; issue giữ mở.
- Trần giải nén gói máy thợ (#1029, 25/12/2026): rà
  soát cho thấy `tho.giai_nen` (Python + Rust `viec.rs`)
  và `goi_ma.tach_goi` đã có trần 50.000 mục / 2 GiB /
  tỷ lệ 200×, nhưng phần nhị phân Rust `thay_bin.rs`
  còn đọc `read_to_end` không trần vào RAM — nay áp
  đúng các trần đó (không hạ trần hiện có, chờ đo gói
  thật), xét mục lục trước khi đọc/ghi, đọc từng mục
  có trần đếm byte thực, bản kê ghi đúng byte đã kiểm.
  Cộng dồn cỡ mục lục ở `viec.rs`/`tach.rs` chuyển
  sang bão hòa (header zip64 gần u64::MAX không tràn
  vòng qua trần). Gói hỏng/header khai cỡ sai và lỗi
  trần/symlink/trùng tên ở bản Rust là GoiLa như
  Python (báo lỗi không thử lại, thay vì lỗi chung bị
  xếp lại mãi). Test zip-bomb tổng hợp mới khóa số
  mục/tỷ lệ/header nói dối cho `tho.giai_nen` và biên
  trần/số mục/tổng/tỷ lệ/header nói dối cho
  `thay_bin`; số test README 5356→5357. Không làm lại
  đếm byte ZIP hồ sơ quét #1343; #1029 giữ mở phần hạ
  trần sau đo payload thật.
- i18n đợt 10 (#1046, 25/12/2026): hộp Xem hồ sơ
  của trang Sổ theo dõi (`XemHoSo.vue`, component
  cuối của `so_theo_doi/` chưa qua i18n) chuyển
  tiêu đề/mô tả hộp, câu chờ, cảnh báo chưa có
  PDF, số trang, nút Mở ở thẻ mới/Tải về và câu
  lỗi dự phòng sang 11 khóa `xhs.*` vi/en trong
  `ngon-ngu.ts`; tiếng Việt mặc định giữ nguyên
  từng chữ, mã hồ sơ/phiên/tên file/số liệu giữ
  nguyên. Test `ngon-ngu-che-do.test.ts` khóa cả
  11 khóa hai ngôn ngữ. #1046 giữ mở cho các đợt
  sau.
- Token hoá chiều cao tối đa đợt 12 (#1049,
  25/12/2026): `max-h-[60vh]` danh sách cuộn
  (`ChipVanDe.vue`, `TiepNhanTrungTam.vue`),
  `max-h-[70vh]` ảnh mã phóng to
  (`DoiTenTrungTam.vue`), `lg:max-h-[780px]` cột phải
  bản đồ (`ban_do.vue`) và `max-height` literal trong
  CSS (hàng loạt thẻ thửa 40vh, danh sách tìm tên bản
  đồ 320px, video tripod 55dvh, danh sách ô chọn lưới
  260px) sang token `--gtdd-*-cao-toi-da` đúng giá trị
  cũ, một giá trị cho cả hai chế độ — không đổi hình.
  `max-height: none` và thang `max-h-48/80/96` của
  Tailwind giữ nguyên. Thêm test khoá trong
  `ui-token.test.ts`; số test README giữ nguyên
  (Vitest không đếm vào số đó).
- KT-1 so nội dung SSE `su-kien` ở chế độ `so` bằng dữ
  liệu tổng hợp (#1073, 25/12/2026): PR #1397 đã xây
  cách so `mot_lan` từng byte + đếm `kt1_so_ngay`
  nhưng test KT-1 chỉ đi qua thân rỗng
  `tu=999999999`; test mới
  `test_kt1_so_su_kien_noi_dung.py` gieo sự kiện tổng
  hợp (chung/địa bàn có quyền/không quyền, `du_lieu`
  JSONB viết lạ, 450 sự kiện qua trang 200, con trỏ
  `tu`/`Last-Event-ID`, lỗi mở luồng 401/403) qua cửa
  `so *`, khẳng định Python vẫn trả lời, thân SSE
  trùng nguyên văn kỳ vọng và bộ đếm tăng khớp nguồn
  `kiem_soat` với 0 lệch/5xx. Số test README
  5354→5356 (sau gộp main fc5cd60). Không bật tuyến
  production, không deploy; #1073 giữ mở.
- KT-1 so `quan-tri/so-do` (#1073, 25/12/2026): sửa
  `lech_so_do` (`rust/crates/may_chu/src/so.rs`) đòi
  `be_ket_noi.vuot` số nguyên không âm — bản Python là
  `pool.overflow()` của SQLAlchemy, âm khi bể chưa tạo đủ
  `pool_size` kết nối (mới tạo -5, mượn 1 còn -4), nên
  lượt so ở chế độ `so` luôn kết luận "so-do: sai dạng"
  (Kiểm tổng #757: `test_bon_tuyen_so_noi_dung_o_che_do_so`
  lệch 1, khớp 0 cho tuyến này, 3 tuyến còn lại khớp).
  Nay `vuot` chỉ đòi số nguyên/null như ngữ nghĩa gốc;
  ba trường bể còn lại vẫn không âm, `nguong_cham_ms` vẫn
  so bằng nhau. Test đơn vị Rust thêm ca `vuot: -4` (Python)
  so `vuot: 0` (Rust) phải khớp và `vuot: 0.5` vẫn sai
  dạng; không thêm test mới nên số test README giữ nguyên.
  Chưa chạy lại Kiểm tổng trong lát này — bằng chứng cuối
  là lượt Kiểm tổng gom sau, test bốn tuyến xanh.
- Sửa 2 test đỏ Kiểm tổng #757 (25/12/2026):
  `ke_hoach` bản Rust (`tep/goi.rs`) đọc loại việc trong
  `tham_so` — khóa `loai` không tồn tại ở việc `buoc_1` /
  `doc_ban_do` nên mọi việc chạy trên cây tệp rơi vào nhánh
  422, thân `buoc_1` báo câu lỗi chung thay vì câu thiếu tệp
  như bản Python (`test_lam_viec_rust_trung_python` lệch ở
  phần tử 11, việc `buoc_1_thieu_tep`); nay lấy `viec.loai`
  như `may_tho.ke_hoach`. Test sheet_bcn: chuẩn hoá đúng id
  địa bàn của từng lượt trong cả ảnh Drive lẫn `yeu_cau`
  (thuộc tính `banin_bang_theo_doi`/`banin_bao_cao_ngay` và
  truy vấn `key='…' and value='<id>'`) — trước đây `yeu_cau`
  không chuẩn hoá nên lệch 75/74 theo bộ đếm; `_anh` chuẩn
  hoá thêm id ở giữa `khoa_trung` (`so_nen:<id>:<bảng>`).
- Flake test giải mã quá hạn (25/12/2026):
  `test_pdf_treo_qua_han_giet_tien_trinh_con`
  (`tests/test_giai_ma.py`) đỏ ở Kiểm tổng #757 —
  hạn 0,3 giây đua nạp thư viện/giải mã của tiến
  trình con thật trên hosted, con xong đúng lúc
  `communicate` quá hạn nên `kill()` thành no-op,
  `returncode=0` dù `QuaHan` vẫn ném. Nay test ép
  tiến trình con ngủ 30 giây xác định (giữ nguyên
  cwd/env/ống của `_run_child`) cho cả hai lượt
  0,3 giây (`QuaHan`) và 0,05 giây (`LoiPhieu`
  422): quá hạn chắc chắn khi con còn treo, khẳng
  định bị giết (`returncode != 0`) và thư mục tạm
  đã xóa giữ nguyên, chặt hơn ở lượt hai. Không
  đổi code sản phẩm/API/route/schema, không thêm
  test (số test README giữ nguyên).
- Flake `lan_chia.luc` (Kiểm tổng #757, 25/12/2026):
  `test_chia_201_nhat_ky_va_goc` đỏ vì hai lượt
  Python/Rust vắt ranh giới phút (`luc` hiển thị
  `DD/MM/YYYY HH:MM` 08:50 vs 08:51) mà chuẩn hoá
  `_chuan_chia` chỉ phủ giờ ISO có giây; nay riêng
  trường `luc` đúng định dạng phút được chuẩn hoá
  khi so, mọi trường còn lại vẫn so nguyên văn.
  Test đơn vị mới
  `test_chuan_chia_chi_chuan_hoa_luc_phut` khóa cả
  hai phía (README 5353 → 5354 test).
- i18n đợt 9 (#1046, 25/12/2026): bảng tổng hợp
  theo thôn của trang Sổ theo dõi
  (`TongHopThon.vue`) chuyển nhãn cột, gợi ý cột và
  aria-label nút Còn thiếu sang 12 khóa `tht.*`
  vi/en trong `ngon-ngu.ts`; tiếng Việt mặc định
  giữ nguyên từng chữ, tên thôn/số liệu và chữ cấp
  thôn/TDP (`cap.*`) giữ nguyên. Test
  `ngon-ngu-che-do.test.ts` khóa cả 12 khóa hai
  ngôn ngữ. #1046 giữ mở cho các đợt sau.
- Flake socket (#1164, kèm #1139/#1140/#1192, 25/12/2026):
  hai `httpx.Client` mới (`test_cua_rust_vbdlis_tien_do.py`,
  `test_kt1_so_bon_tuyen.py`) thiếu `limits=` nên dùng mặc
  định keepalive_expiry 5 giây — bằng hạn keep-alive của
  uvicorn, pool có thể tái dùng kết nối máy chủ vừa đóng
  (WinError 10053/10054); nay cả hai dùng hạn ngắn 1 giây
  như 83 chỗ còn lại. Test chó canh
  `test_moi_httpx_client_deu_co_limits_hoac_transport` quét
  AST toàn `tests/` khóa mọi `httpx.Client`/`AsyncClient`
  socket thật phải có `limits=` (transport trong tiến trình
  được miễn) — trước đây chó canh chỉ kiểm `Limits` đã viết
  ra nên chỗ thiếu hẳn lọt qua. README 5349 → 5353 test (sau gộp main: +1 test chó canh này, +3 test validator Thiết Sơn #1416 đã gộp mà chưa cập nhật số README).
  Issue giữ mở tới khi Kiểm tổng gom xanh không tái diễn
  flake socket.
- Token hoá chiều cao khối trống/lỗi đợt 11 (#1049,
  25/12/2026): `min-h-[40vh]`/`min-h-[50vh]`/`min-h-[60vh]`
  còn lại ở `AppShell.vue`, `TrangChup.vue`, `MucDon.vue`,
  `MucKyBu.vue` và `[...duong_dan].vue` (9 chỗ) sang token
  `--gtdd-khung-trong-cao-toi-thieu` (60vh),
  `--gtdd-khung-trong-cao-toi-thieu-vua` (50vh),
  `--gtdd-khung-trong-cao-toi-thieu-thap` (40vh) đúng giá
  trị cũ, một giá trị cho cả hai chế độ — không đổi hình.
  Thêm test khoá trong `ui-token.test.ts`.
- i18n hàng nút Bảng Rà soát OCR đợt 8 (#1046,
  25/12/2026): tooltip/aria-label Bảng ngang/dọc,
  Thêm dòng + ô số dòng thêm, Đồng bộ thửa và
  Lưu/Đã kiểm cả hồ sơ của `HangNutBang.vue` chuyển
  sang 11 khóa `hnb.*` vi/en trong `ngon-ngu.ts`;
  nhãn ô số dòng thành `computed` để đổi ngôn ngữ
  không tải lại trang; props, phím tắt, biểu tượng
  và hành vi hàng nút giữ nguyên; tiếng Việt mặc
  định giữ nguyên từng chữ; không đổi API/route/
  schema. Thêm 1 ca Vitest khóa hai ngôn ngữ.
- Kho Drive tắt có chủ đích, phần masked (#1078,
  25/12/2026): `cai_van_hanh.sh` đọc trạng thái timer
  `banin-kho-drive` thẳng từ `systemctl is-enabled`,
  bỏ gác `[ -f tệp unit ]` — timer masked là symlink
  trỏ `/dev/null` nên `-f` sai, masked bị coi như cài
  lần đầu và deploy lại `enable` (systemctl từ chối
  unit masked). Nay `masked`/`masked-runtime` giữ
  nguyên qua deploy (chỉ `stop` lượt đang chạy, không
  ghi đè unit symlink, thông báo cách bật lại bằng
  `unmask` + chạy lại script); tệp dấu
  `/etc/banin/kho-drive-tat` và `disabled` giữ tắt như
  #1084, cài lần đầu (`not-found`) và `enabled` bật
  như cũ, `banin-muc-luc`/`banin-ban-giao` vẫn theo
  token. Test `test_don_vi_systemd.py` khóa thêm ca
  masked/masked-runtime/not-found. Không bật timer,
  không đụng marker/dữ liệu kho.
- Validator sheet TDP Thiết Sơn (#1079, 25/12/2026):
  kiểm tra khô chặn thêm tờ có ở nguồn nhưng ngoài
  danh sách `--ky-vong-to` (`to_ngoai_ky_vong`, vd
  lẫn thửa tờ 326–327 phần Ngân Xuân khi kiểm
  328–331 dù tổng khớp do bù trừ); cảnh báo không
  chặn công thức lookup Trạng thái/Ghi chú/In lại ở
  Chi tiết không nhắc sheet nguồn nào
  (`lookup_khong_tro_nguon`). Test khóa đúng 3 lỗi
  file thật 15/12/2026 (thiếu `329_3`, 7 lệch chủ
  `328_9/11/32/46/49/69/88`, Danh mục thiếu
  `đất đấu thầu`). Chưa import/ánh xạ Thiết Sơn,
  lỗi dữ liệu thật còn nguyên chờ sửa file + duyệt.
- Harness đuổi nhớ đệm tim-chu + sửa LRU dữ liệu ghép (#1340, 25/12/2026):
  `dem_duoi_nho` trong `tests/may_chu_trung_tam/do_tim_chu.py` chạy mã thật
  `tim_chu` qua phiên giả đếm đuổi của ba nhớ 4 mục
  (`_NHO_DL`/`_NHO_TIM`/`_NHO_XD`, khóa theo địa bàn, không TTL): vòng tròn
  4 địa bàn ấm hẳn từ vòng hai, 5–8 địa bàn vòng tròn không lượt nào ấm
  (mỗi lượt lạnh cả ba nhớ), một địa bàn sửa 4 lần để 4 bản chỉ mục theo
  mốc chiếm hết `_NHO_TIM`. Harness bắt bug thật: `_NHO_DL` không
  `move_to_end` khi trúng như mọi nhớ khác + `lay_dl` của Rust nên địa bàn
  nóng nhất bị đuổi trước (kịch bản nóng: lạnh dữ liệu ghép 11→9 lượt,
  SQL 78→72 sau sửa); kèm làm mới thứ tự khi cất
  `_NHO_TO`/`_NHO_TIM`/`_NHO_XD`. Không đổi hợp đồng API/JSON/sức chứa.
  Thêm 2 test khóa (`test_tim_chu_duoi_nho_dem_khoa`,
  `test_du_lieu_nho_lru_khong_duoi_dia_ban_nong`), số test README
  5347→5349, bảng số ở `docs/benchmark-tim-chu.md`. #1340 giữ mở chờ
  baseline HTTP đầu-cuối trên máy có CSDL thử + bản release Rust.
- Tên tiếng Anh đợt 110 (#1045, 25/12/2026):
  `trung_tam/buoc_1.py` — định danh nội bộ sang tiếng
  Anh (alias `WORKER`/`MODELS`/`BOOKS`/`JOBS`,
  `SCRIPT_TIMEOUT_SECONDS`/
  `LOG_FLUSH_INTERVAL_SECONDS`/`LEASE_SECONDS`/
  `MAX_LOG_CHARS_KEPT`/`RUNNING_MESSAGE`/`logger`,
  `_stop_process_tree`, tham số/biến `session`/`store`/
  `root`/`job`/`plan`/`file_entry`/`destination`/
  `source`/`send_log`/`config`/`locality_dir`/
  `argument`/`command`/`spawn_options`/`process`/
  `lines`/`read_output`/`line`/`reader_thread`/
  `started_at`/`sent_count`/`finished`/`line_count`/
  `results`/`prefix`/`push_root`/`path`/
  `relative_path`/`pattern`/`session_factory`/
  `job_id`/`claim`/`run_step`/`temp_dir`/
  `strip_prefixes`/`strip_paths`/`text`/`new_lines`/
  `first_line`/`creator_id`/`variant`/`exit_code`/
  `trimmed_log`/`result_files`/`files`/`size`/
  `error`/`message`/`error_log`); test Bước 1 cập nhật
  `RUNNING_MESSAGE`, monkeypatch
  `LOG_FLUSH_INTERVAL_SECONDS`/
  `SCRIPT_TIMEOUT_SECONDS`, selector glob
  `test_*buoc_1*.py` đã khớp test riêng nên không đổi.
  Tên file, hàm/hằng công khai (`LOAI_VIEC`/
  `dung_vung_tam`/`chay_buoc_1`/`cac_tep_ket_qua`/
  `lam`), khóa JSON kế hoạch/kết quả (`tep`/`duong`/
  `script`/`doi_so`/`thu_muc_dia_ban`/`ma_dia_ban`/
  `day`/`bo_qua`/`truoc`, `nhat_ky`/`ma_thoat`/
  `dong_loi`/`canh_bao`/`giay`), tên cột/bảng CSDL,
  biến môi trường (`GTDD_DIA_BAN`, `PYTHONIOENCODING`,
  `PYTHONUNBUFFERED` và khóa cấu hình), câu lỗi/nhật
  ký/thông báo và hành vi Bước 1 giữ nguyên.
- CI GitHub-hosted (#1185, cập nhật 25/12/2026): gộp main
  `5d4902ec` (gồm #1445 sửa lệch `dia_ban_id` trong
  `su_kien`, test đỏ duy nhất còn lại của Kiểm tổng
  #758) vào branch `claude/github-hosted-runner-2012`,
  merge sạch không conflict. Thiết kế giữ nguyên:
  Kiểm nhanh/pytest/Rust `windows-latest`, Vue/Kiểm phụ
  thuộc/Dựng dist `ubuntu-latest`, `may-chinh` chỉ còn
  Excel COM thật. Chưa gộp: chạy lại Kiểm tổng exact
  head mới một lượt theo chốt Walter 08:28 25/12/2026,
  không deploy.

- Token hoá kích thước khung chờ đợt 10 (#1049,
  25/12/2026): kích thước arbitrary còn lại của
  `KhungCho.vue` (ô lọc co giãn `min-w-[12rem]`, khung
  chia hai khối `h-[60vh] min-h-[320px]`) sang token
  `--gtdd-khung-cho-loc-rong-toi-thieu`,
  `--gtdd-khung-cho-chia-cao`,
  `--gtdd-khung-cho-chia-cao-toi-thieu` đúng giá trị cũ,
  một giá trị cho cả hai chế độ — không đổi hình. Tỉ lệ
  cột `md:grid-cols-[2fr_3fr]` là tỉ lệ bố cục, giữ
  nguyên. Thêm test khoá trong `ui-token.test.ts`.

- Tên tiếng Anh đợt 109 (#1045, 25/12/2026):
  `trung_tam/buoc_2.py` — định danh nội bộ sang tiếng
  Anh (alias `MODELS`/`BOOKS`/`LOCALITY_FILES`/
  `TRACKING`/`JOBS`, `SCRIPT_TIMEOUT_SECONDS`/
  `MAX_CONFLICT_ROWS_KEPT`/`logger`,
  `_build_workspace`, tham số/biến `batch`/`session`/
  `creator_id`/`locality_id`/`waiting`/`store`/`root`/
  `locality`/`config`/`file_entry`/`stored_path`/`dirs`/
  `source`/`tracker_path`/`locality_code`/`command`/
  `process`/`error`/`tracker`/`result`/`workbook`/`row`/
  `value`/`session_factory`/`job_id`/`claim`/`run_step`/
  `temp_dir`/`job`/`tracker_before`/`exit_code`/
  `clean_log`/`conflicts`/`summary`/`message`/
  `error_log`); test Bước 2 cập nhật hằng
  `MAX_CONFLICT_ROWS_KEPT`, selector glob
  `test_*buoc_2*.py` đã khớp test riêng nên không đổi.
  Tên file, hàm/hằng công khai (`LOAI_VIEC`/
  `duong_nguon`/`xep`/`chay_buoc_2`/`doc_xung_dot`/
  `lam`), khóa JSON/tham số việc (`dot`/`buoc_2`/
  `so_theo_doi`/`so_moi`/`xung_dot`/`tong`/
  `khong_con_trong_nguon`/`cot`/`dong`/`nhat_ky`…),
  tên cột/bảng CSDL, đường dẫn cây tệp, biến môi
  trường, câu lỗi/nhật ký và hành vi Bước 2 giữ nguyên.

- Tên tiếng Anh đợt 108 (#1045, 25/12/2026):
  `trung_tam/kho_tep.py` — định danh nội bộ sang tiếng
  Anh (`CHUNK_SIZE`/`CRC_DIR_NAME`, `_crc_path`/
  `_drive_client`/`_download`/`_thread_local`, tham
  số/biến `path`/`root`/`content`/`source`/`chunks`/
  `hasher`/`size`/`chunk`/`stream`/`crc`/`crc_path`/
  `marker_path`/`temp_path`/`temp_dir`/`destination`/
  `already_present`/`error`); selector ánh xạ `kho_tep`
  sang test kho Drive + gói ZIP (glob
  `test_*kho_tep*.py` không khớp file nào), thêm ca khóa
  selector. Tên file, lớp/hàm/hằng công khai (`KhoTep`/
  `KhongCoTep`/`KhongTaiDuocTep`/`bam_file`, `dau`/
  `id_drive`/`giu_cho_ban_sao`/`da_keo`/`crc32_da_luu`/
  `crc32`/`ghi_dau`/`duong`/`co`/`nhap`/`nhan`/`mo`,
  `THU_MUC_DAU`/`THU_MUC_BAN_SAO`/`CHAM_LAI_GIAY`/
  `CAU_CHUA_TAI_DUOC`, thuộc tính `goc`/`drive`), tên
  thư mục dấu (`.drive`/`.crc`/`.ban_sao`), hậu tố tạm
  `.tam`, tiền tố `.tai_`, câu lỗi và hành vi kho tệp
  giữ nguyên.

- i18n chip vấn đề Rà soát OCR (#1046, 25/12/2026):
  nhãn "Hồ sơ đã làm", nút "N vấn đề" + aria-label liệt
  kê vấn đề, nhãn/tooltip "<tên> cũng đang mở hồ sơ này"
  của `ChipVanDe.vue` chuyển sang 5 khóa `cvd.*` vi/en
  trong `ngon-ngu.ts`; nội dung `issues`/`daLam`, tên
  người, props và hành vi chip giữ nguyên; tiếng Việt
  mặc định giữ nguyên từng chữ; không đổi API/route/
  schema. Thêm 1 ca Vitest khóa hai ngôn ngữ.
- Token hoá màu/bóng khe chủ đề toast/tooltip đợt 9
  (#1049, 25/12/2026): hex kèm biến thể `dark:` và bóng
  arbitrary còn lại ở khe chủ đề Nuxt UI trong
  `ui/web/vite.config.ts` (thẻ thông báo nổi, gợi ý nổi)
  sang token `--gtdd-*` hai bản sáng/tối đúng giá trị cũ
  — nền toast tối `--gtdd-toast`, viền/nút ×
  `--gtdd-toast-vien/-dong`, chữ `--gtdd-chu/-bieu-tuong`,
  nền/chữ tooltip `--gtdd-nhan-noi/-chu-nhan-noi`, bóng
  `--gtdd-bong-toast` qua lớp `shadow-toast` ở `@theme`;
  không đổi hình ở cả hai chế độ. Bo góc `rounded-xl/md`
  của hai khe đã qua thang `@theme` từ đợt 8, giữ nguyên
  tên lớp. Thêm test khoá trong `ui-token.test.ts`.
- Tối ưu bản đồ/tìm-chu (#1221/#1235, 25/12/2026): chỉ mục
  từ riêng cho tên chủ + xứ đồng của `tim-chu` (Python
  `trung_tam/ban_do.py` + Rust `loi/ui_core/ban_do.rs` gương
  nhau) — mỗi lượt gõ chỉ quét từ riêng rồi giao danh sách
  vị trí thay vì quét tuyến tính ~15.600 tên + ~2.500 tên xứ
  đồng; từ riêng quá nhiều so với số mục thì quét thẳng như
  cũ; khóa xếp tờ xứ đồng tính sẵn lúc dựng chỉ mục.
  `_moc` Python gộp 3 câu SQL thành 1 như cửa Rust (mọi lượt
  đọc bản đồ qua `du_lieu`/`dien_thoai` bớt hai vòng hỏi
  CSDL, hình dạng mốc giữ nguyên). Không đổi hợp đồng
  API/thân trả lời/thứ tự/tổng khớp. Đo trong bộ nhớ cỡ L
  15.650 thửa cùng phiên: ấm `nguyen` 7,78 → 1,53 ms,
  không khớp 7,08 → 0,06 ms, `dong cua` 7,53 → 0,51 ms, gõ
  phím 20×5 666 → 314 ms; SQL/lượt gõ ấm admin 7 → 5, người
  thường 8 → 6, lạnh dữ liệu ghép 6 → 4. Thêm test khóa chỉ
  mục từ/fallback hai phía + cập nhật khóa đếm SQL; chi tiết
  số đo ở `docs/benchmark-tim-chu.md`. Kèm sửa
  `rust/crates/may_chu/bang_py.py` còn trỏ tên cũ sau các
  đợt đổi tên 106/107 (#1045): `tim._DAU_ROI`/
  `tim._DUONG_THUA` → `_COMBINING_MARKS`/`_PARCEL_JSONPATH`,
  `lich_su_doc.AN`/`TEN_DON`/`CHU_DON`/`TEN_KHOA_DON` →
  `HIDDEN_CELLS`/`APPLICATION_LABELS`/
  `APPLICATION_VALUE_LABELS`/`APPLICATION_FIELD_LABELS` —
  nguyên nhân `test_bang_hang_khop_ban_python` đỏ Kiểm
  nhanh PR này (bảng sinh `bang_py.rs` không đổi giá trị).

- i18n thanh trạng thái Rà soát OCR (#1046, 25/12/2026):
  tooltip/aria-label của `ThanhTrangThai.vue` (đã xong x/n
  dòng, số dòng đã kiểm / loại bỏ / chưa kiểm) chuyển sang
  8 khóa `rstt.*` vi/en trong `ngon-ngu.ts`; số đếm `tk.*`,
  props, biểu tượng/màu và hành vi thanh giữ nguyên; tiếng
  Việt mặc định giữ nguyên từng chữ; không đổi
  API/route/schema. Thêm 1 ca Vitest khóa hai ngôn ngữ.
- Token hoá thang Tailwind đợt 8 (#1049, 25/12/2026): bo
  góc/màu/bóng qua lớp tiện ích Tailwind trong template
  `ui/web/src` (`rounded-sm/md/xl`, `bg/text/ring-neutral-*`
  của tooltip biểu đồ + chấm máy thợ tắt, `bg/text-white`,
  `shadow-md`) còn là thang mặc định Tailwind — ánh xạ thang
  đó ở `@theme inline` trong `main.css` sang token
  `--gtdd-bo-goc-2/-4/-nho/-bo-goc/-lon/-16/-24/-32`,
  `--gtdd-trang/-den`, `--gtdd-xam-100/-200/-400/-700/-800/
  -900/-950` (nguyên oklch Tailwind 4), `--gtdd-bong-md`
  đúng giá trị cũ, không đổi hình; giữ nguyên tên lớp (lớp
  arbitrary `rounded-[var(--gtdd-…)]` xếp trước lớp đặt tên
  cùng họ, chỗ ghi đè nội bộ Nuxt UI có thể thua). Ba chỗ
  `rounded` trần (0.25rem cứng) đổi sang `rounded-sm`;
  `rounded-full/-none` không qua thang theme, giữ nguyên.
  Thêm test khoá trong `ui-token.test.ts`.
- Tên tiếng Anh đợt 107 (#1045, 25/12/2026):
  `trung_tam/lich_su_doc.py` — định danh nội bộ sang tiếng
  Anh (alias `MODELS`/`REVIEW`/`VN_TZ`,
  `HIDDEN_CELLS`/`APPLICATION_LABELS`/
  `APPLICATION_VALUE_LABELS`/`APPLICATION_FIELD_LABELS`/
  `VISIBLE_FORM_BRANCHES`/`DATE_RE`/`DATETIME_RE`/
  `_HAS_VISIBLE_CELL_SQL`/`_EDITED_CELLS_SQL`, `_text`/
  `_application_text`/`_leaves`/`_application_field_name`/
  `_application_leaves`/`_application_cells`/
  `_person_name`/`_timestamp`, tham số/biến `session`/
  `conditions`/`before_id`/`limit`/`ocr_session`/`table`/
  `record_code`/`row_code`/`before`/`after`/`column`/
  `columns`/`formatter`/`batches`/`entry`/`has_more`/
  `still_present`); test lịch sử API cập nhật `limit=`,
  selector ánh xạ `lich_su_doc` sang test lịch sử API
  (glob cũ không khớp file nào). Tên file, hàm/hằng công
  khai (`cot_ra_soat`/`hien_o`/`cac_o`/`cac_luot`/
  `dieu_kien_ra_soat`/`o_da_sua`/`dong_da_xoa`/
  `gia_tri_tho`/`bang_nhau`/`o_cua_lan`/`phan_dong`,
  `SO_DONG_TRANG`/`CHU_TOI_DA`/`DONG_DA_XOA_TOI_DA`/
  `BANG_CUA`/`TEN_RA_SOAT`), khóa JSON, tên cột/bảng CSDL,
  tham số SQL và hành vi đọc lịch sử giữ nguyên.
- Token hoá bo góc/màu literal còn lại đợt 7 (#1049,
  25/12/2026): bo góc cỡ còn lại trong `ui/web/src`
  (2/3/4/7/10/16px, ô tìm bản đồ 19/20px, viên 999/9999px,
  tròn 50%) sang token `--gtdd-bo-goc-2/-3/-4/-7/-10/-16`,
  `--gtdd-bo-goc-tim/-tim-cham/-vien/-vien-rong/-tron`; màu
  trắng/đen/mờ còn lại trong CSS (chữ trên chip màu/nhãn
  ảnh-bản đồ, nền giấy ký/xem PDF, nhãn mờ trên ảnh-bản đồ,
  vạch kéo bản đồ, khung quay tripod, viền tay nắm chép lưới,
  viền/bóng chấm ảnh) sang token một giá trị
  `--gtdd-chu-tren-mau`, `--gtdd-nen-giay`,
  `--gtdd-nen-nhan-anh/-mo/-ban-do`, `--gtdd-vach-keo-ban-do`,
  `--gtdd-nen-khung-quay`, `--gtdd-vien-nam-chep`,
  `--gtdd-anh-vien-cham/-bong-cham` — đúng giá trị cũ, không
  đổi hình ở cả hai chế độ. Chỉ bo góc 0/calc `--ui-radius`,
  phần in `#in-ban-do` và nét canvas chữ ký giữ literal.
  Thêm test khoá trong `ui-token.test.ts`.
- Tên tiếng Anh đợt 106 (#1045, 25/12/2026):
  `trung_tam/tim.py` — định danh nội bộ sang tiếng Anh
  (`_SHEET_PARCEL_RE`/`_PARCEL_JSONPATH`/`_COMBINING_MARKS`/
  `_GROUP_HANDLERS`, `_config`/`_name_conditions`/
  `_strip_spaces`/`_trim`/`_format_date`/`_join_parts`/
  `_normalize_number`/`_normalize_number_sql`/
  `_intake_group`/`_registration_group`/`_review_group`/
  `_tracking_group`, tham số/biến `session`/`locality_id`/
  `kind`/`params`/`query`/`conditions`/`order`/`sheet`/
  `parcel`/`groups`/`normalized`); nơi gọi helper ở
  `kiem_trung.py` và test tìm cập nhật theo, selector ánh xạ
  `tim` sang test tìm + kiểm trùng. Tên file, hàm/hằng công
  khai (`tim`/`doan_kieu`/`bang_bo_dau`/`mau_tu`/
  `SO_MOI_NHOM`/`NHOM`/`TT_TIEP_NHAN`/`TT_DON`), khóa JSON,
  mã nhóm/kiểu, nhãn trạng thái và hành vi tìm toàn cục giữ
  nguyên.
- i18n mục Thiết bị Quản trị trung tâm (#1046, 25/12/2026):
  chữ của `MucThietBi.vue` (tiêu đề cột Máy/Loại/Bản app/Dùng
  cuối/Thu hồi, mã cài máy thợ + chép + hạn dùng một lần, số
  máy, nhãn Đã thu hồi, nút Thu hồi hai lần bấm + aria, câu
  chưa có máy đăng nhập, thông báo đã chép mã) chuyển sang
  15 khóa `qttb.*` vi/en trong `ngon-ngu.ts`; định nghĩa cột
  thành `computed` để đổi ngôn ngữ vẽ lại ngay; lỗi/kết quả
  máy chủ trả (`tt.loi`, `tt.xong`) và cột Gmail giữ nguyên;
  tiếng Việt mặc định giữ nguyên từng chữ; không đổi luồng
  thu hồi/cấp mã cài/API/route/schema. Thêm 1 ca Vitest khóa
  hai ngôn ngữ.

- CI GitHub-hosted (#1185, cập nhật 24/12/2026): gộp main
  `6d1c2f1` (gồm #1390 sửa 5 test đỏ Kiểm tổng #755)
  vào branch `claude/github-hosted-runner-2012`,
  giải conflict giữ thiết kế Kiểm nhanh/pytest/Rust
  `windows-latest`, Vue/Kiểm phụ thuộc/Dựng dist
  `ubuntu-latest`, `may-chinh` chỉ còn Excel COM thật.
  `dung-dist.yml` giữ luồng đẩy branch mở PR của main
  (không đẩy thẳng `HEAD:main`) + setup-node ghim
  Node 24.16.0/npm 11.17.0 của branch; nhật ký VBDLIS
  lấy bản main (`hanh_dong='day_len'`, không ghi trùng);
  `kiem.yml` giữ pip-audit dạng ubuntu của branch và
  ignore Pillow CVE-2026-137940 của main (#1341), khớp
  `quet-bao-mat.yml`. Chưa gộp: chỉ gộp sau Kiểm tổng
  xanh exact head mới theo lời Walter.

- i18n hộp Thêm xã / phường (#1046, 24/12/2026): chữ của
  `HopThemDiaBan.vue` (tiêu đề, cảnh báo chưa có tỉnh, nút mở
  mục Tỉnh / thành phố, nhãn/placeholder tỉnh–xã–mã ĐVHC, nút
  Lưu; Hủy dùng khóa chung `chung.huy`) chuyển sang 9 khóa
  `tdb.*` vi/en trong `ngon-ngu.ts`; câu lỗi/chú thích/nhãn
  nút máy chủ trả (`kq.loi`, `kq.chu_thich`, `kq.ghi_de`,
  `kq.nut`) giữ nguyên; tiếng Việt mặc định giữ nguyên từng
  chữ; không đổi luồng tạo/chuyển địa bàn/API/route/schema.
  Thêm 1 ca Vitest khóa hai ngôn ngữ.

- Token hoá bo góc đợt 6 (#1049, 24/12/2026): 10 bo góc literal
  6/12px còn lại trong `ui/web/src` (ô số `main.css`, `MapView`,
  `PrintFrame`, `BaoCaoNgay`, khung chi tiết `TiepNhanTrungTam`
  sang `--gtdd-bo-goc-lon`; `MarkdownNhe`, `SafeMarkdown`,
  `MucHoSo`, `KhungKy`, dải ảnh `TiepNhanTrungTam` sang
  `--gtdd-bo-goc-nho`) đúng giá trị cũ, không đổi hình; hai file
  đợt 5 (`ThanhBenQuanTri`, `XemHoSo`) không đụng để tránh trùng
  lát đang chờ gộp. Thêm test khoá trong `ui-token.test.ts`.
- Tên tiếng Anh đợt 105 (#1045, 24/12/2026):
  `trung_tam/ho_so.py` — định danh nội bộ sang tiếng Anh
  (`_image_core`, tham số/biến `session`/`locality_id`/
  `session_code`/`summary`/`record`/`code`/`result`/`files`/
  `existing`/`counts`/`batch_dir`/`records`/`errors`/`seen`/
  `store`/`locality`/`row_record`/`same_record_rows`/`pages`/
  `entries`/`by_page`/`stored`); nơi gọi `_loi_anh` ở
  `day_len`/`don_phien`/`routers/ra_soat_anh` và test hồ sơ
  cập nhật theo `_image_core`. Tên file, hàm công khai
  (`lay_phien_ocr`/`ap_ho_so`/`ghi_tom_tat`/`doc_json_phien`/
  `doc_thu_muc_ho_so`/`nhap_ho_so_phien`/`trang_dong`/`jpeg`),
  khóa JSON, chuỗi trả về `them`/`sua`/`khong_doi`, câu lỗi
  và hành vi nhập hồ sơ/trang ảnh giữ nguyên.

- KT-1 bốn tuyến còn giữ `so` so được nội dung (#1073,
  24/12/2026): cửa Rust ở chế độ `so` so `quan-tri/so-do`
  theo hình dạng + ngưỡng chậm, `quan-tri/truy-van-cham`
  theo `bat`/`ly_do` + tập câu rút gọn + thứ tự sắp xếp
  (số đo sống/`pg_stat_statements` trôi không còn thành
  lệch oan), `suc-khoe` nguyên văn, `su-kien?mot_lan=1`
  chạy kèm bản Rust chỉ đọc so từng byte SSE (luồng mở vẫn
  Python, không đếm); chuẩn hoá chỉ khi cả hai cùng 200.
  `scripts/kt1_so.py --tao-luot` thêm ba tuyến vào kế
  hoạch lượt kiểm soát (mặc định `--so-lan 2`, 5 tuyến vừa
  trần 10/lần chạy, cookie phiên quản trị viên). Test đơn
  vị Rust + `test_kt1_so_bon_tuyen.py` (đếm `kt1_so_ngay`
  tăng khớp `kiem_soat`, không lệch/5xx). Không bật tuyến
  production, không đổi `cua_tuyen.txt` trên VPS — mở từng
  tuyến vẫn chờ Walter chốt sau gate đếm
  (docs/kt1-so-rust.md).
- Gọn workflow sau CI (#1347, 24/12/2026): ba workflow `workflow_run`
  (báo kết quả Kiểm nhanh vào PR, tự gộp PR khi xanh, tạo/comment issue
  flake khi CI đỏ) gộp thành một run trong `tu-gop-pr.yml` (tên hiển thị
  "Tự động hoá sau CI"), xoá `bao-ci-pr.yml` + `tao-issue-flake.yml`;
  mỗi lượt Kiểm nhanh xong còn 1 run thay vì 3. Ba job `bao`/`gop`/
  `flake` chạy song song không `needs` lẫn nhau (job báo/flake đỏ không
  chặn tự gộp), từng job tự lọc đúng trigger gốc và giữ nguyên
  concurrency + quyền `GITHUB_TOKEN` tối thiểu riêng; không đặt
  concurrency cấp workflow để run báo/flake không đẩy mất run tự gộp
  đang chờ. Chốt an toàn tự gộp (branch `claude/*`, tác giả thang1834,
  không draft, head đúng commit xanh, không behind main) và required
  check Kiểm nhanh giữ nguyên. Tắt khẩn cấp workflow này là tắt cả ba
  job. Thêm 1 test khoá hợp đồng gộp, README 5342 → 5343 test.

- Token hoá bo góc đợt 5 (#1049, 24/12/2026): thanh bên quản trị
  địa bàn (`ThanhBenQuanTri`) và khung xem hồ sơ (`XemHoSo`) bỏ
  bo góc literal 8px sang token `--gtdd-bo-goc`, không đổi hình;
  test khoá `ui-token.test.ts`.

- Flake CI socket/COM đợt tiếp (24/12/2026, issue
  #1192/#1164/#1155/#1140/#1139; phần pool dùng chung + chó canh
  trần cứng đã sửa 21/12): `http_that.goi` thử lại đúng một lần
  GET/HEAD vỡ kết nối pool (ReadError/WriteError/
  RemoteProtocolError — WinError 10053/10054 máy chủ đóng kết nối
  rỗi đúng lúc tái dùng), không thử lại phương thức ghi (có thể đã
  ghi xong), Timeout (test chủ ý ngắt) hay ConnectError (máy chủ
  chết thật). Máy chủ thử (`_May`) và cửa Rust (`Cua`) chết sớm vì
  cổng dò trống bị lấy mất (nhật ký đúng lượt ghi WinError
  10048/address already in use) thì thử lại tối đa 2 lần với cổng
  mới; chết vì lý do khác/quá hạn bật ném nguyên kèm nhật ký.
  Dọn tiến trình máy chủ/cửa chờ có hạn 10 giây thay `wait()`
  không hạn; giết Excel COM: `taskkill` có hạn 30 giây, con không
  chết thì giết thẳng — teardown không treo tới trần cứng chó
  canh. `chon_test_nhanh` ánh xạ `http_that.py` thêm test khóa
  flake. Thêm 1 test (README 5342 → 5343; sau merge main 5aaf127 tổng 5346).

- i18n hộp Ghép điện thoại (#1046, 24/12/2026): chữ của
  `HopGhepDienThoai.vue` (thông báo đã chép liên kết, alt mã
  QR, câu quét mã kèm đếm ngược, mã hết hạn, nút Chép liên
  kết/Tạo mã mới/Xong) chuyển sang 7 khóa `gd.*` vi/en trong
  `ngon-ngu.ts`; tiêu đề/câu trang truyền riêng giữ nguyên;
  tiếng Việt mặc định giữ nguyên từng chữ; không đổi luồng
  ghép/API/route/schema. Thêm 1 ca Vitest khóa hai ngôn ngữ.

- Sửa 5 test đỏ Kiểm tổng #755 trên GitHub-hosted (24/12/2026):
  `do_gt` so tuple nhật ký (id trang hai lượt), metadata Drive
  `sheet_bcn` chuẩn hóa cả `banin_bao_cao_ngay`, snapshot
  `lam_viec` chuẩn hóa đệ quy id/giờ, `bao_cao_that` bỏ qua khi
  máy không có LibreOffice + sửa nốt `KeyError: '_ma_ho_so'`
  Bước 5, tiến độ thôn `ORDER BY id` hai bản Python/Rust cho
  thứ tự xác định (`dau_vao_la`).

- Sửa 6 test đỏ Kiểm tổng #754 trên GitHub-hosted (24/12/2026):
  chuẩn hóa id/khóa việc xếp thêm giữa hai lượt Python/Rust
  (`lam_viec`, `doc_bia`, metadata Drive `sheet_bcn`), thẻ lộn
  ngược `do_gt` thêm QR rõ để dò chiều chắc, test OCR Bước 4
  chạy `--workers 1` cho số lời gọi xác định; sửa lỗi thật
  Bước 5 `KeyError: '_ma_ho_so'` khi dòng rà soát không có JSON
  hồ sơ (`bao_cao`).

- Token hoá bo góc khung tripod (#1049 đợt 4, 24/12/2026):
  `MucTripod.vue` bo góc literal 8px sang `var(--gtdd-bo-goc)`
  đúng giá trị cũ, không đổi hình; thêm test khoá trong
  `ui-token.test.ts`.

- Sửa 8 test đỏ Kiểm tổng #753 trên GitHub-hosted (24/12/2026):
  chuẩn hóa id địa bàn trong khóa `sheet_bcn`, dùng chung dòng
  `tep` theo sha256 ở test `do_gt`, kỳ vọng `phien_ban` đúng
  mặc định + 1 ở test `doc_bia`, chỉ so lượt `tn_lich_su` gieo
  tay ở test `han_luu`, đường dẫn token cắt 120 ký tự ở test
  cấu hình, chờ cửa nhả kết nối thay chốt cứng 1,5 giây; assert
  kèm trạng thái việc/stderr để log đỏ nói rõ lý do. Chỉ sửa
  test, không đổi mã chạy/parity.

- i18n hộp Xóa dòng lưới Rà soát OCR (#1046, 24/12/2026):
  chữ của `HopXoaDongLuoi.vue` (tiêu đề một/nhiều dòng,
  câu mở đầu, chưa có tên, không xóa kèm lý do, lưu ý,
  nút xóa một/nhiều dòng) chuyển sang 8 khóa `xd.*` vi/en
  trong `ngon-ngu.ts`, nút Hủy dùng khóa chung `chung.huy`
  có sẵn; lý do không xóa từ máy chủ giữ nguyên; tiếng
  Việt mặc định giữ nguyên từng chữ; không đổi luồng
  xóa/API/route/schema. Thêm 1 ca Vitest khóa hai ngôn ngữ.
- Token hoá form dòng Rà soát OCR (#1049, 24/12/2026): thanh
  Giới tính/Trạng thái trong `FormDong.vue` chuyển
  `border-radius: 8px` sang `var(--gtdd-bo-goc)` đúng giá
  trị cũ, giao diện không đổi; Vitest `ui-token.test.ts`
  thêm ca khoá.

- Sửa 9 test đỏ Kiểm tổng #752 (24/12/2026, #1382): khai
  đuôi QueryBuilder `buoc_2` trong harness kiểm SQL; chuẩn
  hoá CRLF nhật ký việc con Windows khi so hai bản; kỳ
  vọng cắt đường dẫn 120 ký tự theo tmp_path dài trên
  GitHub-hosted; gắn `nhieu_ket_noi` cho test cap_nhat_so
  Rust (commit thật, hết trùng dia_ban); tách lại thân
  test bao_cao/do_gt bị trộn khi giải conflict (bao_cao
  trước đây chạy rỗng); bảng route thêm 2 tuyến TDP sheet
  #1367; kỳ vọng khoa_ma casefold và sheet_nho có dòng
  thu_muc_bang như bản Python. Chỉ sửa test, không đổi
  hành vi production/API/schema.

- Thân việc nền `buoc_1` sang Rust (24/12/2026, lát 5 gỡ
  Python): vòng nhận việc bản Rust (`banin-may-chu lam-viec`,
  chỉ chạy khi `BANIN_VIEC_RUST=1`, mặc định vẫn Python)
  tự làm việc Bước 1 như `trung_tam/buoc_1.lam` — gói vùng
  tạm cùng kế hoạch máy thợ (`dung_goi_buoc`), chép tệp kế
  hoạch từ kho, chạy Bước 1 đúng lệnh bản Python chạy
  (`banin buoc-1` qua lớp bọc khi `BANIN_LENH_RUST` bật
  buoc-1, nhường thì script Python; không bật thì
  `scripts/1_process_land_data.py`, hạn 30 phút), nhật ký
  gửi dần kiêm gia hạn, áp file kết quả vào cây tệp (xung
  đột sang tên khác), ghi bảng phân loại + hậu kiểm nhầm
  số thửa + xếp Bước 2 / đẩy dữ liệu như
  `may_tho.ap_ket_qua_tep`. Nay 8/8 loại việc nền có thân
  Rust (`bao_cao` đã gộp trước đó).
  Dạng lạ (gói kế hoạch nhường, tệp đã rời bộ đệm mà nối
  Drive) giao cả việc cho bản Python trước khi ghi gì.
  Không đổi API/route/schema, không bật công tắc nào.
  Test so hai bản `test_lam_viec_rust.py` thêm việc Bước 1
  thiếu tệp; thêm 3 test đơn vị Rust (câu lỗi, tóm tắt
  nhật ký, fnmatch mẫu bỏ qua).
- Tự dọn theo hạn lưu sang Rust (24/12/2026, lát gỡ
  Python): lệnh `banin-may-chu han-luu [--thu]` parity
  `python -m trung_tam.han_luu` — cùng chế độ
  `TRUNG_TAM_HAN_LUU` (mặc định `tat` không làm gì, `thu`
  chỉ liệt kê, `bat` xóa thật), cùng dòng JSON tóm tắt,
  ba luật theo tuổi (ảnh Tiếp nhận đã chuyển/hủy 30 ngày
  chỉ khi Drive giữ bản gốc và mọi ảnh đã có dấu lên
  Drive, `tn_lich_su` 90 ngày, `nhat_ky` 24 tháng qua
  `nhat_ky_xoa_qua_han`), nhật ký `don_anh`/`han_luu` +
  sự kiện như bản Python, không gọi Drive. Dạng lạ
  (`chuyen` không phải dict, sha256 lạ, tham số lạ)
  nhường mã 75 trước khi ghi gì. Timer `banin-han-luu`
  vẫn chạy bản Python, chưa nối lịch, không bật công
  tắc nào, không đổi API/route/schema. Thêm test so hai
  bản `test_han_luu_rust.py` (bat/thu/tat) + 3 test đơn
  vị Rust; README 5339 → 5342 test (thêm test khóa dựng
  `banin-may-chu` trước pytest trong Kiểm nhanh —
  không thì test so hai bản dùng nhị phân cũ chưa có
  lệnh mới).
- Thân việc nền `bao_cao` sang Rust (24/12/2026, lát 5 gỡ
  Python): vòng nhận việc bản Rust (`banin-may-chu lam-viec`,
  chỉ chạy khi `BANIN_VIEC_RUST=1`, mặc định vẫn Python)
  tự làm việc Bước 5 như `trung_tam/bo_chay.lam_bao_cao` —
  dựng vùng tạm cây data/ từ CSDL (dia_ban.json / thon.json /
  Biểu 1, sổ theo dõi dựng lại, sổ số thông báo, sổ bàn giao,
  từng phiên manifest / tổng kết / JSON hồ sơ / bảng rà soát),
  gia hạn thuê kèm câu "dựng báo cáo Excel", chạy Bước 5 đúng
  lệnh bản Python chạy (`banin buoc-5` qua lớp bọc khi
  `BANIN_LENH_RUST` bật buoc-5, nhường thì script Python;
  không bật thì `scripts/5_export_ocr_report.py`), cất báo
  cáo (+ Word thông báo) vào kho tệp, áp sổ theo dõi mọi cột
  (ô người khác vừa sửa giữ của họ), nhật ký + sự kiện + kết
  quả việc như bản Python, kể cả báo cáo gom nhiều phiên.
  Việc xuất kèm hồ sơ GCN/GT và đánh dấu bàn giao khi xuất
  xong, cùng dạng lạ (tham_so/mã dạng lạ, ô sổ không phải
  chữ), giao cả việc cho bản Python trước khi ghi gì. Không
  đổi API/route/schema, không bật công tắc nào. Nay 7/8 loại
  việc nền có thân Rust. Test so hai bản
  `test_lam_viec_rust.py` thêm việc Bước 5 thật; thêm 3 test
  đơn vị Rust (câu lỗi, tên file thông báo, bool Python).

- Thân việc nền `doc_bia` sang Rust (24/12/2026, lát 5 gỡ
  Python): vòng nhận việc bản Rust (`banin-may-chu lam-viec`,
  chỉ chạy khi `BANIN_VIEC_RUST=1`, mặc định vẫn Python) tự
  làm việc đọc mã bìa như `tiep_nhan.lam_doc_bia` — đọc mã
  bằng `banin-ocr --bia` (chế độ mới của crate `ocr`: cả
  trang, `--xoay`) chạy tiến trình con như tuyến doc-vung
  của cửa, cùng biến `BANIN_CUA_OCR*`, ghi gợi ý mã như
  `ghi_goi_y` (mã người / điện thoại đặt không bị đè, kết
  quả như cũ không tăng rev), xóa việc, bìa đổi trong lúc
  đọc thì xếp lượt mới. Chưa đặt `BANIN_CUA_OCR*`, bìa có
  góc nắn, tệp không trên đĩa, so bìa song song đang bật
  hay ảnh bản Rust chưa chắc đọc như bản Python thì giao
  cả việc cho bản Python như trước. Nay 6/8 loại việc nền
  có thân Rust (thêm `buoc_1` ở mục trên thành 7/8, còn
  `bao_cao`).

- Thân việc nền `do_gt` sang Rust (24/12/2026, lát 5 gỡ
  Python): vòng nhận việc bản Rust tự dò thẻ trang GT như
  `tiep_nhan.lam_do_gt` + `xu_ly_gt_nen` — góc thẻ + chiều
  thẻ bằng crate `anh`, làm rõ sẵn vào cache `.lam_ro_gt`
  (khóa cache như bản Python), ghi góc / xoay + nhật ký
  `tu_do_gt` + sự kiện `tn_ho_so`, xong xóa việc khỏi
  bảng; nay 5/8 loại việc nền có thân Rust (thêm
  `buoc_1` ở mục trên thành 6/8, còn `bao_cao` /
  `doc_bia`). Chiều thẻ không chắc,
  không giải được ảnh, ảnh đã rời bộ đệm kho tệp (phải
  tải Drive) thì giao cả việc cho bản Python trước khi
  ghi gì. Vẫn chỉ chạy khi `BANIN_VIEC_RUST=1`, mặc định
  Python; chưa bật production.

- Token hoá trang quản trị (#1049, 24/12/2026): hai khung bảng
  `.gtdd-qt-bang` / `.gtdd-qt-bang-nho` trong `quan_tri.vue`
  chuyển `border-radius: 12px` sang `var(--gtdd-bo-goc-lon)`
  đúng giá trị cũ, giao diện không đổi; Vitest
  `ui-token.test.ts` thêm ca khoá.

- Thân việc nền `buoc_2` sang Rust (24/12/2026, lát 5 gỡ
  Python): vòng nhận việc bản Rust (`banin-may-chu lam-viec`,
  chỉ chạy khi `BANIN_VIEC_RUST=1`, mặc định vẫn Python)
  tự làm việc Bước 2 như `trung_tam/buoc_2.lam` — dựng vùng
  tạm (dia_ban.json / thon.json / Biểu 1, danh sách phân
  loại từ cây tệp, sổ theo dõi dựng lại từ CSDL), chạy
  Bước 2 đúng lệnh bản Python chạy (`banin buoc-2` qua lớp
  bọc khi `BANIN_LENH_RUST` bật buoc-2, nhường thì script
  Python; không bật thì `scripts/2_gcn_tracker.py`), đọc
  Xung đột nguồn, áp thửa mới + ô xã/tờ-thửa 3 cấp vào sổ
  (ô người khác vừa sửa giữ của họ), nhật ký + sự kiện +
  kết quả việc như bản Python. Dạng lạ (tham_so/mã dạng lạ,
  ô sổ không phải chữ, tệp nguồn đã rời bộ đệm mà nối
  Drive) giao cả việc cho bản Python trước khi ghi gì.
  Không đổi API/route/schema, không bật công tắc nào.
  Test so hai bản `test_lam_viec_rust.py` phủ việc Bước 2
  thật + thiếu tệp; thêm 2 test đơn vị Rust (câu lỗi,
  _tu_dong).

- Tên tiếng Anh đợt 104 theo mô-đun (#1045, 24/12/2026):
  `trung_tam/ban_giao_drive.py` chuyển định danh nội bộ sang
  tiếng Anh (`ROOT_NAME`/`LOCALITY_PROPERTY`/`REPORT_PROPERTY`/
  `PATH_PROPERTY`/`FOLDER_MIME`/`WORKERS`/`MAX_MISSING_KEPT`,
  `_path_key`/`_root_folder`/`_deliver_one`, tham số/biến
  `session`/`store`/`report`/`drive`/`items`/`existing`/
  `needed`/`waiting`/`missing`/`errors`); test bàn giao cập
  nhật hằng đã đổi tên, selector đã ánh xạ sẵn sang
  `test_ban_giao_drive` nên không đổi. Tên file, hàm công khai
  (`danh_sach`/`ra`/`dong_bo`/`url`, `CHO`/`XONG`), tên thư mục
  bàn giao, thuộc tính Drive, khóa JSON `kiem.drive`, câu in
  và hành vi chép Drive giữ nguyên.

- i18n hộp Ký trên màn hình (#1046, 24/12/2026):
  chữ của `KhungKy.vue` (tiêu đề/mô tả, aria khung
  ký, câu nhắc có nét/chưa có nét, nút Hoàn tác/Xóa
  hết/Dùng chữ ký) chuyển sang 8 khóa `kk.*` vi/en
  trong `ngon-ngu.ts`, nút Hủy dùng khóa chung
  `chung.huy` có sẵn; tiếng Việt mặc định giữ nguyên
  từng chữ; không đổi luồng ký/PNG/API/route/schema.
  Thêm 1 ca Vitest khóa hai ngôn ngữ.

- Gỡ Python, lát 5 thân việc nền tiếp (24/12/2026): vòng
  nhận việc bản Rust tự làm thân `cap_nhat_so` (ghi sổ
  theo dõi nền) đường thẳng CSDL như `so_nen.lam` — đọc
  bảng rà soát / JSON hồ sơ / danh sách đã làm / sổ từ
  CSDL, tính bằng `buoc_5::cap_nhat_so_thang` +
  `buoc_2::SoDong`, áp ô đổi giữ ô người khác vừa sửa,
  nhật ký + sự kiện `theo_doi`, việc xong kèm
  `ket_qua` không xóa khỏi bảng, cờ `lai` xếp lượt mới
  sau 60 giây; lỗi nghiệp vụ (không phiên, chưa tổng
  kết, chưa bảng, Bước 5 dừng) báo lỗi việc đúng câu,
  đường cũ qua file `TRUNG_TAM_SO_NEN_CU=1` và dạng
  chưa chắc vẫn giao cả việc cho bản Python. Chưa bật
  `BANIN_VIEC_RUST` production. Test parity Python ↔
  Rust trên dữ liệu giả đầy đủ của `test_so_nen_thang`
  (thêm 1 test, README 5335 → 5336) + test đơn vị
  tham số / nhật ký / áp sổ giữ ô người khác.

- Tên tiếng Anh đợt 103 theo mô-đun (#1045, 24/12/2026):
  `trung_tam/quan_sat.py` chuyển định danh nội bộ sang
  tiếng Anh (`logger`, `_HEADER_NAME`/`_ROUTE_HEADER_NAME`,
  `SCOPE_KEY`, `VALID_REQUEST_ID`, `MAX_SQL_LENGTH`,
  `KNOWN_METHODS`, `_SQL_LITERAL` với nhóm `tag`/`number`,
  `REQUEST_ID`, `SNAPSHOT_ENV_VAR`,
  `SNAPSHOT_INTERVAL_SECONDS`, `_accept_request_id`,
  `_route_pattern`, `SoDo.snapshot_path`/`started_at`/
  `record`/`snapshot`/`_write_snapshot`, tham số
  `slow_ms`/`metrics`/`rejected_count`/`route`/
  `status_code`/`elapsed_ms`/`slow`/`statement`,
  `_THRESHOLDS`/`_before_execute`/`_after_execute`);
  nơi gọi (`loi.py`, `ung_dung.py`, `routers/so_do.py`),
  test `test_quan_sat` (kể cả monkeypatch) và comment
  parity Rust (`ma_yeu_cau.rs`, `so_do.rs` hai crate)
  cập nhật theo; selector Kiểm nhanh đã ánh xạ sẵn
  `quan_sat` sang `tests/may_chu_trung_tam/test_quan_sat.py`
  nên không đổi. Tên file, lớp/hàm công khai (`SoDo`/
  `GanMaYeuCau`/`AnTruyVanTrongNhatKy`/`rut_gon`/
  `gan_truy_van_cham`/`HEADER`), header `X-Request-Id` và
  `x-banin-tuyen`, khóa scope `banin.ma_yeu_cau`, biến môi
  trường `TRUNG_TAM_SO_DO_TEP`/`TRUNG_TAM_CHAM_MS`, khóa
  JSON số đo/ảnh tệp (`tuyen`/`so`/`loi_5xx`/`cham`/
  `tb_ms`/`lon_nhat_ms`, `pid`/`tu_luc`/`luc`/`tu_choi`),
  nhãn `KHAC`, câu nhật ký và hành vi quan sát giữ nguyên
  (đối chiếu AST chuỗi trước/sau: chỉ docstring nhắc tên
  mới và tên nhóm regex nội bộ). Không thêm/bớt test nên
  README giữ nguyên số test.

- Token hoá bo góc lịch sử thao tác (#1049, 24/12/2026):
  `LichSu.vue` bỏ `border-radius: 12px` literal,
  dùng token `--gtdd-bo-goc-lon` đúng giá trị cũ,
  không đổi hình sáng/tối, không đổi API/route/schema.
  Thêm 1 ca Vitest khóa trong `ui-token.test.ts`.
  PR không kèm dist (workflow dung-dist dựng sau gộp).

- Bản đồ, tab "không có số thửa trong tờ bản đồ"
  (24/12/2026): hết toast "Có lỗi ngoài dự kiến" khi mở ô
  Lọc theo tờ — mục "Tất cả tờ" của `TheCanQuyChu.vue`
  từng mang `value: ''`, Reka SelectItem ném lỗi khi mở
  danh sách (bảng vẫn hiện vì là thành phần anh em, lỗi
  chưa ai bắt thành toast chung ở `loi-chua-bat.ts`).
  Nay dùng sentinel `__tat_ca_to__` như các ô chọn khác
  (`__chua__`, `__ca_xa__`); dòng thiếu số tờ vẫn hiện ở
  "Tất cả tờ" nhưng không sinh mục lọc value rỗng. Thêm
  test khóa `the-can-quy-chu.test.ts` mount thẻ thật: bấm
  tab, mở ô lọc, chọn tờ, về Tất cả tờ — đỏ trên code cũ
  đúng lỗi SelectItem, xanh sau sửa. Không đổi API/route/
  schema, PR không kèm dist.

- Lát 3 gỡ Python (24/12/2026): viết Rust hai tuyến sheet TDP
  trên Drive — `GET …/ban-do/sheet-drive` và
  `POST …/ban-do/dong-bo-sheet` (thu/ghi/tu_dong hai chiều,
  parity `dong_bo_tdp.py`: DB thắng, mốc, khóa theo TDP,
  `ma_ke_hoach`, sao lưu + kiểm chứng sau upload, Chi tiết
  còn lookup). Drive qua service account JWT RS256 tự ký ở
  crate `google` (`TokenDichVu` mới), header `Authorization`
  gộp cùng `Content-Type` khi upload (ca lỗi hai header
  #1290 có test tổng hợp với Drive giả, không dữ liệu/Drive
  thật); ghi .xlsx sửa thẳng XML giữ nguyên autoFilter/filter
  views. Hai tuyến đăng ký `CHI_DICH_DANH`: không tự bật ở
  production kể cả `rust ghi *`, chỉ bật bằng dòng đích danh
  sau khi đẩy thử sheet thật có kiểm chứng (#1290). Số tuyến:
  ghi 181 → 183, Python chưa có bản Rust 3 → 1 (còn `buoc-0`).

- Gỡ Python, lát 5 thân việc nền (24/12/2026): vòng nhận
  việc bản Rust (`banin-may-chu lam-viec`) tự làm thân hai
  loại việc nhỏ `xoa_anh` (xóa ảnh đã dọn khỏi đĩa dưới
  khóa theo sha256, trừ tệp đã có lại dòng `tep`) và
  `sheet_bcn` (đưa file Báo cáo ngày lên Google Sheet,
  file đổi trong lúc đưa thì xếp lượt mới) đúng hành vi
  bản Python, thay vì giao cả hai cho
  `python -m trung_tam.lam_viec --viec … --lan …` như sáu
  loại còn lại; dạng phần Sheet nhường (file đã rời bộ
  đệm, token Drive đọc hỏng) vẫn giao cả việc cho bản
  Python. Chưa bật `BANIN_VIEC_RUST` production — bật
  từng nấc là quyết định riêng sau đo lệch. Test parity
  Python ↔ Rust trên CSDL thử + Drive giả (thêm 1 test,
  README 5334 → 5335).

- Rust tiến độ VBDLIS (24/12/2026, lát 2 gỡ Python): viết bản Rust
  ba tuyến `POST`/`GET /api/v1/dia-ban/{id}/vbdlis/tien-do` +
  `GET …/tien-do/xuat` (`tuyen_ghi/vbdlis_tien_do.rs`) parity bản
  Python — tối đa 500 TB/lần, chỉ ghi đè bản `cap_nhat_luc` mới
  hơn (TB trùng trong lượt: bản mới nhất thắng), trường lạ
  (tên/CCCD/địa chỉ/`ly_do_tam_hoan`/`can_xem`) 422 đúng loc
  lồng, nhật ký kiểm toán `day_len`/`vbdlis_tien_do` cùng giao
  dịch khi có ghi, CSV cột trắng UTF-8 BOM + CRLF trung hòa ô
  công thức, tên file ngày ISO giờ Việt Nam. `than.rs` giữ thứ
  tự khóa gửi lên + lỗi trường động/lồng cho `extra='forbid'`.
  Cả ba tuyến chỉ bật bằng dòng đích danh trong file công tắc
  (`CHI_DICH_DANH`): `rust ghi *`/`so *` của production không
  tự bật, chưa deploy/bật production. Tuyến Python chưa có bản
  Rust 6 → 3 (còn `buoc-0` + 2 tuyến TDP sheet). Thêm 2 test
  parity/công tắc (`test_cua_rust_vbdlis_tien_do.py`), README
  5332 → 5334 test.

- CI/phụ thuộc (23/12/2026): Kiểm tổng #748 trên main
  `fb7e697` đỏ Kiểm phụ thuộc vì hai CVE pip — nâng
  `pypdf` 6.21.4 → 7.2.0 (CVE-2026-150312, đã có bản
  vá; sàn `requirements.txt` + ghim `constraints.txt`
  khớp nhau) và đưa ignore `CVE-2026-137940` của
  Pillow 13.0.0 vào `kiem.yml` (chưa có bản vá, tách
  khỏi #1336 sau Kiểm nhanh #630 đỏ CẦN KIỂM TỔNG theo
  thiết kế), khớp `quet-bao-mat.yml`; test cấu hình
  khóa cả hai workflow cùng bản ghim pypdf/Pillow.
  Chỉ gộp sau Kiểm tổng xanh exact head, chưa deploy.
  Kèm sửa số test README 5331 → 5332: Kiểm tổng #748
  pytest đỏ đúng 1 test
  `test_so_test_readme_khop_collect_only` (README ghi
  5331, collect-only đếm 5332; 5308 passed, 1 failed,
  23 skipped) nên sửa số cho khớp trước khi chạy lại.

- Giấy phép: chuyển LICENSE từ Apache-2.0 sang ApacheNC-1.0
  (Apache-2.0 mục 1–9 nguyên văn + mục 10 loại trừ Anthropic,
  PBC và Claude; source-available, không phải open source OSI).
  README thêm mục Giấy phép; `package.json` khai
  `SEE LICENSE IN LICENSE`. Bản phát hành trước giữ Apache-2.0,
  thư viện bên thứ ba giữ giấy phép gốc.

- Token hoá bo góc lịch sử hồ sơ (#1049, 23/12/2026):
  `LichSuHoSo.vue` bỏ `border-radius: 12px` literal,
  dùng token `--gtdd-bo-goc-lon` đúng giá trị cũ,
  không đổi hình sáng/tối, không đổi API/route/schema.
  Thêm 1 ca Vitest khóa trong `ui-token.test.ts`.

- i18n hộp Chia sẻ Sheet (#1046, 23/12/2026): chữ mặc
  định của `ChiaSeSheet.vue` (tiêu đề/mô tả theo
  thôn/TDP, đang đọc, chép link + thông báo chép,
  vai chủ/xem/sửa, nút Bỏ/Chia sẻ, placeholder/aria
  ô Gmail) chuyển sang 14 khóa `cs.*` vi/en trong
  `ngon-ngu.ts`, tiếng Việt mặc định giữ nguyên từng
  chữ; tiêu đề/mô tả trang truyền riêng, câu máy chủ
  và email giữ nguyên; không đổi API/route/schema.
  Thêm 1 ca Vitest khóa hai ngôn ngữ, cập nhật
  `docs/giao-dien.md`.

- Tên tiếng Anh đợt 102 theo mô-đun (#1045, 23/12/2026):
  `trung_tam/doi_chieu_lech_tdp.py` chuyển định danh nội bộ
  sang tiếng Anh (`DETAIL_SHEET`, `SOURCE_SHEETS`,
  `REQUIRED_SOURCE_SHEETS`, `COMPARE_COLUMNS`,
  `REQUIRED_COLUMN_TITLES`, `LIST_LIMIT`, `_cell`,
  `_read_sheet`, `_code_key`, `_listed_codes`, tham số
  `formula_ws`/`value_ws`/`row`/`column`/`name`/`errors`/
  `path`, biến `rows`/`cells`/`detail`/`source`/
  `mismatches`/`warnings`/`stats`); rà soát tĩnh toàn cây
  không còn tên cũ của mô-đun này; selector Kiểm nhanh đã
  ánh xạ sẵn `doi_chieu_lech_tdp` sang
  `tests/test_doi_chieu_lech_tdp.py` +
  `test_kiem_tra_sheet_tdp.py` nên không đổi. Tên file, hàm
  công khai `doi_chieu`, tên sheet/cột TDP, khóa JSON báo
  cáo (`lech`/`loi_cau_truc`/`canh_bao`/`thong_ke` và khóa
  con) và hành vi đối chiếu khô giữ nguyên (đối chiếu AST
  chuỗi trước/sau: chỉ khóa nội bộ `dong`/`o` →
  `row`/`cells` và docstring). Không thêm/bớt test nên
  README giữ nguyên số test.

- Tên tiếng Anh đợt 101 theo mô-đun (#1045, 23/12/2026):
  `trung_tam/giai_ma.py` chuyển định danh nội bộ sang
  tiếng Anh (`ROOT`, `TIMEOUT_SECONDS`,
  `MEMORY_LIMIT_BYTES`, `MAX_CONCURRENT`,
  `WAIT_SECONDS`, `_SLOTS`, `TIMEOUT_CODE`/
  `MEMORY_CODE`, `TIMEOUT_MESSAGE`/`MEMORY_MESSAGE`/
  `BROKEN_MESSAGE`, `_KEPT_ENV_VARS`,
  `_SINGLE_THREAD_ENV`, `JOBS`, `_run_child`,
  `_first_page_pdf`/`_card_from_gt_pdf`/
  `_form_page_images`, `_windows_memory_limit`,
  `_child_main`, tham số `job`/`data`/`timeout`/
  `memory_limit`, biến `temp_dir`/`env`/`process`/
  `output`/`header`/`sizes`/`blocks`/`cause`); chỗ gọi
  ở `routers/nhap_don.py`, test giải mã/tải lên trước
  quyền (kể cả monkeypatch hằng) và docs máy chủ cập
  nhật theo, rà soát tĩnh toàn cây không còn tên cũ của
  mô-đun này (kể cả truy cập động/monkeypatch);
  selector Kiểm nhanh ánh xạ `giai_ma` sang
  `tests/test_giai_ma.py` + `test_tai_len_truoc_quyen`
  thay glob `test_*giai_ma*.py` ở `may_chu_trung_tam`
  không khớp file nào. Tên file, hàm/lớp công khai,
  khóa việc tiến trình con, khóa JSON trả lời, mã/câu
  lỗi và hành vi giữ nguyên (đối chiếu AST chuỗi
  trước/sau: chỉ docstring nhắc tên hằng và placeholder
  `{giay}` → `{seconds}` trong câu quá hạn, câu hiển
  thị không đổi). Không thêm/bớt test nên README giữ
  nguyên số test.

- Token hoá bo góc thanh trạng thái Rà soát OCR (#1049, 23/12/2026):
  `ThanhTrangThai.vue` bỏ bo góc literal 8px, dùng token
  `--gtdd-bo-goc` đúng giá trị cũ (không đổi hình sáng/tối); test
  Vitest `ui-token.test.ts` khoá không tái diễn.

- i18n thẻ Cần quy chủ bản đồ (#1046, 23/12/2026): chuỗi của
  `TheCanQuyChu.vue` (tab Cần quy chủ/không có số thửa, ô Tờ/Thửa,
  nhãn cột, cảnh báo tờ chưa đọc/thửa không trên bản vẽ) qua 21 khóa
  `qc.*` vi/en trong `ngon-ngu.ts`; nhãn cột nay là computed gọi
  `chu()` lúc vẽ nên đổi ngôn ngữ không tải lại trang. Tiếng Việt
  mặc định giữ nguyên từng chữ; câu máy chủ, tên chủ, loại đất và
  tên sheet giữ nguyên.

- Benchmark tìm-chu đếm SQL/lượt gõ (#1340, 23/12/2026): phiên giả
  chạy qua mã thật trong `do_tim_chu.py` — ấm admin 7 câu, người
  thường 8, lạnh dữ liệu ghép 6, lạnh xứ đồng `doc_to` từng tờ;
  test khóa số đếm, docs benchmark cập nhật. Baseline HTTP
  Python ↔ Rust vẫn chờ máy có CSDL thử + bản release Rust.

- Gọn workflow lát 2 (#1347, 23/12/2026): ba workflow `pull_request`
  (gán nhãn PR, đồng bộ Project #8, comment xác nhận đóng issue) gộp
  thành một run trong `gan-nhan-pr.yml` (tên hiển thị "Tự động hoá PR"),
  xoá `dong-bo-project.yml` + `dong-issue.yml`; từng job tự lọc theo
  `github.event.action` đúng trigger gốc và giữ quyền `GITHUB_TOKEN`
  tối thiểu riêng, không đổi hành vi cổng. Đường tự gộp PR
  (`bao-ci-pr`/`tu-gop-pr`/`tao-issue-flake`) chưa đụng ở lát này.
- i18n khối App Bá Nin trang Cài đặt (#1046, 23/12/2026): chuỗi
  của `KhoiApp.vue` + `khoi-app.ts` (Tài khoản/vai/quyền, Thư mục
  Bá Nin + dòng trạng thái gói mã, App bản/Kiểm tra bản mới/Cập
  nhật, câu lỗi dự phòng) qua 29 khóa `app.*` vi/en trong
  `ngon-ngu.ts`; nhãn vai/quyền/gói mã nay là khóa, gọi `chu()`
  lúc vẽ nên đổi ngôn ngữ không tải lại trang. Tiếng Việt mặc
  định giữ nguyên từng chữ; câu máy chủ, tên người/địa bàn giữ
  nguyên. Thêm 1 ca Vitest khóa hai ngôn ngữ.
- Token hoá bo góc cột theo ngày (#1049, 23/12/2026): `CotTheoNgay.vue`
  bỏ bo góc literal 12/8 px, dùng token `--gtdd-bo-goc-lon` /
  `--gtdd-bo-goc` đúng giá trị cũ (không đổi hình sáng/tối, pill 999px
  giữ literal); test Vitest `ui-token.test.ts` khoá không tái diễn.

- Bảo mật #1034 phần an toàn còn lại (23/12/2026): rà `.gitignore` bổ sung
  mẫu bí mật còn thiếu — `.env.*`/`*.env.*` (giữ ngoại lệ `*.env.example`),
  `*.p12`/`*.pfx`/`*.keystore`/`*.jks`/`*.ppk`, `id_ecdsa*`, `.netrc`,
  `credentials.json`, `*.dpapi`; kiểm chứng không file nào đang theo dõi bị
  mẫu mới che. Test khoá
  `test_cors_sao_canh_bao_va_gitignore_bi_mat` mở rộng danh sách mẫu. Header
  lớp chung Python/Rust (nosniff/Referrer-Policy/COOP/CORP/CSP/Permissions-
  Policy/no-store JSON, kể cả đường lỗi 500) đã đủ từ các đợt trước, không
  sửa. Phần chờ Walter chốt giữ nguyên: CORS `*`, `suc-khoe`, `x-banin-cua`,
  vé ZIP.
- Benchmark baseline tìm-chu (#1340, 23/12/2026): file đo mới
  `tests/may_chu_trung_tam/do_tim_chu.py` — dữ liệu tổng hợp seed
  `20261123`, 3 cỡ S 300 / M 30.000 / L 15.650 thửa, bộ truy vấn cố
  định, lạnh + trung vị/p95 ấm, lạnh sau sửa, gõ phím 20 người × 5;
  phần HTTP Python ↔ Rust dùng lại fixture `hai`/`_gieo` của
  `do_ban_do.py`, thiếu CSDL thử/bản dựng Rust thì tự bỏ qua. Baseline
  trong bộ nhớ đo 23/12/2026 ghi ở `docs/benchmark-tim-chu.md`: cỡ L
  trung vị ấm ~7,0–11,0 ms/lượt (quét tuyến tính toàn bộ chỉ mục là
  chi phí chính, truy vấn không khớp vẫn ~7,0 ms), dựng lại chỉ mục
  sau sửa ~141 ms; baseline đầu-cuối HTTP còn chờ máy có CSDL thử +
  bản release Rust, #1340 giữ mở. Thêm 1 test hồi quy khóa đường đo
  với `BD.tim_theo_chu`/`BD.tim_xu_dong`; README 5328 → 5329 test.
  Không đổi hành vi production.

- Tên tiếng Anh đợt 100 theo mô-đun (#1045, 23/12/2026):
  `trung_tam/routers/quan_tri_nguoi.py` chuyển định danh nội
  bộ sang tiếng Anh (`USER_COLUMNS`, `CreateUserRequest`/
  `UpdateUserRequest`/`SetPermissionRequest`,
  `_require_user`/`_require_locality`,
  `INSTALLER_REVOKE_MESSAGE`, tham số `actor`/`session`/
  `payload`, biến `permissions`/`user`/`locality`/
  `permission`/`changes`/`before`/`savepoint`/`query`/
  `device`, comment phiên bộ cài sang tiếng Anh); chỗ gọi
  ở `tests/may_chu_trung_tam/test_phien_dien_thoai.py` và
  comment parity Rust `tuyen_ghi/nguoi.rs` cập nhật theo,
  rà soát tĩnh toàn cây không còn tên cũ (kể cả truy cập
  động/monkeypatch); selector Kiểm nhanh ánh xạ
  `quan_tri_nguoi` sang test `danh_tinh`/
  `ma_tran_phan_quyen`/`phien_dien_thoai` thay glob
  `test_*quan_tri_nguoi*.py` không khớp file nào. Tên file,
  tên handler, đường dẫn, tham số API
  `dia_ban`/`nguoi_dung_id`, trường thân yêu cầu, khóa
  JSON, mã/câu lỗi và hành vi giữ nguyên từng byte (đối
  chiếu AST chuỗi + route trước/sau). Không thêm/bớt test
  (README 5328 test sau khi gộp main chứa #1238/#1115).
- So sánh checklist nhầm số thửa trước–sau (#1115, 23/12/2026): dry-run
  `day_len --kiem-nham-so-thua` thêm `--so-sanh-csv <checklist lượt trước.csv>`
  đối chiếu checklist lượt này với file `--xuat-csv` lần trước, in đã hết /
  còn / mới phát sinh theo trọng số Số mẫu gộp (hai cột điền tay bỏ qua khi
  so, ô trung hòa công thức khớp hai phía) — hậu kiểm sau khi đọc lại .dgn
  trên máy quản trị, kỳ vọng đã hết đúng phần đã đọc lại. File cũ không phải
  checklist thì mã thoát 1; mã thoát còn lại vẫn theo dry-run. Chỉ đọc máy
  quản trị, không sửa CSDL; phần đọc lại .dgn thật của #1115 vẫn chờ máy
  quản trị.
- Khoá test workflow đồng bộ Project + gán nhãn PR (#1238/#1236,
  23/12/2026): thêm 2 test khoá trigger/types exact, không
  `pull_request_target`, permissions exact, không checkout mã PR,
  không tên Status tiếng Việt cũ trong `dong-bo-project.yml` +
  `docs/ci/tu-dong-hoa.md`, và `sync-labels: false` cho labeler.
  Sửa `gan-nhan-pr.yml` về đúng tiêu chí #1236 đã chốt:
  `sync-labels: true` → `false` (không gỡ nhãn gắn tay), bỏ
  `issues: write` thừa. README 5323 → 5325 test.

- Flake so-do-viec timeout 5000 ms (#1052, 23/12/2026): tuyến đọc
  `GET /api/v1/quan-tri/so-do` của cửa Rust thôi ghi số đo xuống
  PostgreSQL rồi đọc lại trong đường yêu cầu — mỗi lần đọc trước
  đây chờ `khoa_ghi`, mượn thêm kết nối bể (hạn chờ 2 giây) và
  commit giao dịch DELETE + INSERT + meta, nên máy CI đang tải
  (4 worker xdist) đủ chậm để chạm timeout 5000 ms của khách test
  trên Kiểm nhanh. Nay tuyến đọc thẳng ảnh đếm trong bộ nhớ của
  tiến trình cửa (`SoDo::anh`, số còn mới hơn bản trong bảng);
  ghi định kỳ 60 giây và lúc tắt êm vẫn giữ `so_do_tuyen` /
  `so_do_meta` cho `kiem-tra`. Không đổi hình dạng trả lời, không
  nới timeout, không bỏ test. Thêm 1 test hồi quy đọc mã nguồn
  khóa tuyến đọc không ghi xuống CSDL (README 5322 → 5323 test sau khi gộp main chứa #1029/#1033).

- Ảnh inline có CSP sandbox (#1033, 23/12/2026): bốn tuyến ảnh
  hiện inline còn thiếu `Content-Security-Policy` (ảnh đơn đang
  mở `don-mo/{id}/anh/{loai}`, ảnh trang rà soát
  `ra-soat-dong/{id}/anh`, ảnh trang tiếp nhận
  `tiep-nhan/{id}/trang/{trang_id}/anh`, ảnh kế hoạch đổi tên
  `viec/{id}/anh/{sha256}`) nay được lớp header chung gắn
  `Content-Security-Policy: sandbox` cho mọi trả lời `image/*`
  chưa tự đặt CSP — Python `bao_mat.LopBaoMat` (`CSP_IMAGE`) và
  cửa Rust `tep/mod.rs::ra` cùng header, `nosniff` giữ nguyên;
  mở thẳng URL ảnh (SVG mang script, tệp giả dạng ảnh) không
  chạy script cùng nguồn gốc, thẻ `<img>`/Cache-Control không
  đổi, CSP tuyến tự đặt (tệp đơn, PDF hồ sơ) được giữ. Thêm
  test khóa `test_anh_inline_co_csp_sandbox_hai_ban`
  (5321 → 5322 test sau khi gộp main chứa #1029).

- Bảng UI 15 dòng, lát còn thiếu (#1049, 23/12/2026): rà toàn bộ
  bảng `ui/web/src` theo quy ước mặc định 15, chọn 15/30/50/100
  (Sổ theo dõi 500 dòng cuộn ảo là ngoại lệ; các bảng ngắn tắt
  phân trang `co-trang` 0 và lưới sửa giữ nguyên theo danh sách
  UX-9 đã khóa test). Bảng Hồ sơ của bảng trong hộp Báo cáo Bước 5
  (`BaoCaoTrungTam.vue`) còn ghi cứng `co-trang` 20 của quy ước cũ,
  ngoài danh sách chọn — bỏ để về mặc định 15. `BangDuLieu` thêm
  `coTrangChuan`: prop cỡ trang ngoài danh sách tự về 15 (0 vẫn là
  không chia trang), ô chọn không hiện giá trị lạ. Test Vitest
  `bang-du-lieu` thêm khóa helper, dựng thật `coTrang` 20 → 15
  dòng và quét mã nguồn mọi `:co-trang` ghi cứng thuộc 0 hoặc
  15/30/50/100. Tài liệu còn ghi 20/50/100 mặc định 50 sửa về
  15/30/50/100 mặc định 15 (`docs/giao-dien.md`,
  `docs/HUONG_DAN_SU_DUNG.md`, `ui/core/huong_dan.py`,
  `docs/nghiep-vu/05-yeu-cau-chuc-nang.md`). Không commit
  `ui/web/dist` trong PR — workflow Dựng dist dựng sau khi gộp.

- CI: hết đỏ giả workflow Đồng bộ Project 8 (lát 1/5 gọn workflow quanh
  PR, 23/12/2026): secret `TU_DONG_HOA_PAT` có tồn tại nhưng PAT thiếu
  quyền Account Projects read/write nên nhánh "chưa có secret thì dừng
  êm" không kích, GraphQL ném lỗi quyền và run đỏ ở mọi PR mở/gộp.
  `dong-bo-project.yml` nay bọc cả 3 lệnh GraphQL trong try/catch: lỗi
  quyền (403 / "Resource not accessible" / `FORBIDDEN`, trừ rate limit)
  thì warning vàng rõ "PAT thiếu quyền Projects, bỏ qua đồng bộ,
  bookkeeping tay" rồi dừng êm; lỗi khác vẫn ném ra để run đỏ thật.
  Cấp đủ quyền Projects cho PAT thì đồng bộ tự chạy lại, không sửa code
  thêm. Thêm 1 test khóa (`tests/test_cau_hinh_github.py`), cập nhật
  `docs/ci/tu-dong-hoa.md`; không đổi trigger/permissions/cổng gộp.
- Sửa Kiểm tổng #746 (22/12/2026, 27 failed ở
  cua_rust/kiem_trung/quan_tri_xoa/ma_tran_phan_quyen/
  xoa_ho_so): ba gốc — `kiem_trung._done_list` còn gọi
  `da_lam.khoa_to_thua` đã đổi tên `parcel_key` (mọi
  kiểm trùng theo tờ–thửa 500); `xoa_ho_so` dùng
  `func.make_interval(months=...)` mà SQLAlchemy
  không nhận kwarg đó (xem/xóa ảnh bàn giao 500) →
  `make_interval(0, THANG_BAN_GIAO)`; khóa nhớ thân
  `can-quy-chu` thiếu tên bộ chính + tờ 2 cấp nên đổi
  tên/màu bộ vẫn trả `ten_bo_chinh` cũ, lệch bản Rust.
  Kiểm tổng #747 xanh trên exact head dfdc5dcac.

- Sửa Kiểm tổng #745 (22/12/2026): pip-audit bỏ qua
  `CVE-2026-137940` của Pillow 13.0.0 kèm lý do/ngày
  ở `quet-bao-mat.yml` vì bản vá 13.1.0 chưa phát
  hành và repo không dùng `ImageMath`; test cấu hình
  khóa ignore + điều kiện gỡ khi nâng Pillow. Phần
  ignore tương ứng trong `kiem.yml` tách khỏi PR
  #1336: đó là workflow cổng nên Kiểm nhanh #630 đỏ
  CẦN KIỂM TỔNG theo thiết kế, chờ PR riêng + Kiểm
  tổng thay vì làm yếu selector. Rà soát tĩnh toàn cây
  tìm thêm 8 nhóm tham chiếu cũ sót sau các đợt đổi tên
  tiếng Anh và sửa hết: `TT._ma()` → `_modules()` ở
  router sổ theo dõi (mọi GET sổ theo dõi 500),
  `CD._cfg()` → `_config()` ở sheet sổ theo dõi,
  `lich_su._BIEN` → `_VARIABLES`, `MotMinh._kn` →
  `_connection`, vòng nền `_vong`/`_loop`, import
  `NEN` → `PLATFORM_RE`, kwarg `exclude_user_id`,
  `ngam.stop()`, `da_lam.parcel_key` ở bộ sinh ca Rust;
  monkeypatch `Chuong._hoi` → `_poll`. Selector Kiểm
  nhanh bổ sung ánh xạ sổ theo thôn/lịch nền để bắt
  các sót này. Kiểm tổng #747 xanh trên exact head dfdc5dcac.

- Trần tổng byte thực ZIP hồ sơ quét (#1029, 23/12/2026):
  ZIP hồ sơ quét đưa lên máy chủ (`ho_so_quet.giai_nen_zip`
  Python + Rust `zip_ho_so_quet`) trước đây chỉ xét trần
  tổng giải nén 4 GB theo header khai báo ở `check_zip` và
  trần 60 MB byte thực từng mục; nay đếm thêm byte thực
  cộng dồn đã vào kho theo đúng trần tổng 4 GB hiện có
  (`CO_TONG_TRONG_ZIP` = `ZIP_MAX_TOTAL_BYTES`, không hạ
  trần gói thật) — mục làm tổng vượt trần và mọi mục còn
  lại bị bỏ kèm lý do, không giải nén tiếp, không vào kho,
  hai bản cùng câu lý do. Selector Kiểm nhanh ánh xạ
  `ho_so_quet.py` sang test bảo mật gốc + test cửa Rust
  ZIP. Thêm 1 test pytest (README 5320 → 5321 sau khi gộp main #1342/#1344) + 1 test
  đơn vị Rust cho biên trần tổng. Còn tồn của #1029: hạ
  trần ZIP ingest 4 GB/5.000 mục/200× và trần thân theo
  tuyến sau khi đo gói/payload thật.

- Báo cáo dry-run validator TDP dễ đọc hơn (#1337, 22/12/2026):
  báo cáo kiểm tra khô sheet TDP (`trung_tam/kiem_tra_sheet_tdp.py`,
  CLI `scripts/kiem_tra_sheet_tdp.py`) thêm tóm tắt đầu (tổng thửa
  nguồn / Chi tiết, nhóm lỗi chặn, cảnh báo, kết luận đạt / chưa đạt);
  mỗi mục lỗi/cảnh báo kèm giải thích tiếng Việt và gợi ý sửa; liệt
  kê tối đa 100 mã kèm số mã còn lại chưa liệt kê; lỗi chặn tách rõ
  với cảnh báo không chặn trong kết luận. JSON báo cáo chỉ thêm field
  (`tom_tat`, `giai_thich`, `goi_y`, `con_lai`), mã thoát 0/1 không
  đổi; không đổi quy tắc kiểm tra/import, không dữ liệu thật. Thêm 7
  test dữ liệu tổng hợp (`tests/test_kiem_tra_sheet_tdp.py` 5 → 12
  test).

- Tên tiếng Anh đợt 91 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/ra_soat_anh.py` chuyển định danh nội
  bộ sang tiếng Anh (`IMAGE_CACHE_SECONDS`/`DEFAULT_SIZE`,
  `_store`/`_pages`, tham số `session`/`user`, biến
  `store`/`record`/`batch`/`pages`/`cell_source`/
  `cell_frame`/`review`/`result`/`index`/`page`/`error`/
  `width`/`height`/`positions`/`data`); selector ánh xạ
  `ra_soat_anh` sang test `ra_soat_anh` + `ho_so` (glob
  chỉ khớp test cửa Rust); chú thích parity Rust trỏ tên
  mới. Không đổi tên file, handler `trang_anh`/`anh`,
  đường dẫn, tham số truy vấn `trang`, khóa JSON, mã/câu
  lỗi, header Cache-Control hay hành vi ảnh trang.
- Tên tiếng Anh đợt 80 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/suc_khoe.py` chuyển định danh nội
  bộ sang tiếng Anh (`CAU_BAN` → `VERSION_QUERY`,
  `_noi_bo` → `_is_internal`, biến `last`/`session`/
  `version` kèm chỗ dùng ở test cửa Rust/test bảo mật
  và comment parity Rust); selector ánh xạ
  `routers/suc_khoe` sang test cửa Rust `suc_khoe` +
  test bảo mật gốc thay glob generic thiếu test gốc.
  Không đổi tên file, tuyến `/api/v1/suc-khoe`, handler
  `suc_khoe`, khóa JSON `ok`/`ban_csdl`, quy tắc chỉ
  yêu cầu nội bộ thấy `ban_csdl` hay câu lỗi.

- Tên tiếng Anh đợt 79 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/bao_cao_drive.py` chuyển định danh nội bộ
  sang tiếng Anh (`_locks_guard`/`_locks`/`_lock_for`,
  `_read_memory`/`_write_memory`/`_known_sheet`/
  `_find_sheet`/`_is_not_found`, tham số `drive`/`key`/
  `locality_id`/`sheet_id`/`mark`/`commune_name`/
  `sheet_name`/`version`/`store`/`send_mail` kèm chỗ
  gọi keyword ở ba router, biến `connection`/`known`/
  `query`/`content`/`data`/`uploaded`/`folder`/`digest`/
  `viewers`/`permission`/`permission_email`); selector
  glob `test_*bao_cao_drive*.py` đã khớp test riêng nên
  không cần ánh xạ. Không đổi tên file, hằng/hàm công
  khai parity Rust, khóa properties Drive, cột bảng
  `sheet_nho`, khóa JSON, tên khóa chung hay hành vi
  đồng bộ/chia sẻ Sheet.
- Tên tiếng Anh đợt 75 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/lich_bao_cao_ngay.py` chuyển định danh nội
  bộ sang tiếng Anh (`RUST_COMMAND`/
  `RUST_TIMEOUT_SECONDS` kèm test parity, `_loop`, tham
  số `now`/`locality_id`, biến `slot`/`session`/`source`/
  `lines`/`result`/`binary`/`server_binary`/`completed`/
  `exit_code`/`output`/`error`/`done`/`line`/`entry`/
  `locality_ids`/`results`/`acquired`/`wait_seconds`);
  selector ánh xạ `lich_bao_cao_ngay` sang test parity
  Rust + tiến độ báo cáo ngày + lịch nền. Không đổi tên
  file, hàm công khai, hằng parity Rust
  (`GIO_CHAY`/`EMAIL`/`KHOA_LUOT`), tên khóa lượt, giờ
  chạy 23:00, câu log hay hành vi lịch.
- Tên tiếng Anh đợt 99 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/nhap_don_phieu.py` chuyển định
  danh nội bộ sang tiếng Anh
  (`MAX_CONCURRENT_READS`/`READ_WAIT_SECONDS`/
  `_READ_SEMAPHORE`, `_form_module`/`_render_form`/
  `_form_html`/`_ReadForm`/`_read_form`, tham số
  `payload`/`user`/`session`/`files`, biến `document`/
  `name`/`pdf_name`/`core`/`form`/`file_streams`/
  `result`/`error`); selector glob
  `test_*nhap_don_phieu*.py` đã khớp test riêng nên
  không cần ánh xạ. Không đổi tên file, route, tên
  handler, trường thân/multipart, khóa JSON, trần đọc
  đồng thời/chờ, câu lỗi hay hành vi in/đọc phiếu.
- Tên tiếng Anh đợt 96 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/so_sach.py` chuyển định danh nội bộ
  sang tiếng Anh (`_require_access`, tham số `session`/
  `user`/`locality_id`/`permission`/`payload`/`replay`,
  biến `done_list`/`source`/`store`/`handover`/`rows`/
  `reports`/`name`/`details`/`row`/`cached`/`code`/
  `entry`/`day`/`count`); selector glob
  `test_*so_sach*.py` đã khớp test riêng nên không cần
  ánh xạ. Không đổi tên file, tuyến/hàm endpoint, lớp/
  trường thân yêu cầu, tham số truy vấn `bao_cao`, khóa
  JSON, quyền xem/sửa, Idempotency-Key hay hành vi hai sổ.
- Tên tiếng Anh đợt 95 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/goi_ma.py` chuyển định danh nội bộ
  sang tiếng Anh (`_NOT_RELEASED`, tham số phụ thuộc
  `_user`, biến `package`/`bundle`/`metadata`/`result`/
  `key`/`part`/`entry`); selector ánh xạ `goi_ma` sang
  test `goi_ma`/`ban_tho` để phủ tuyến bộ Rust máy thợ.
  Không đổi tên file, tuyến/handler, tham số đường dẫn
  `loai`/`ten`/`ban`, khóa JSON, header hay câu lỗi.
- Tên tiếng Anh đợt 93 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/quan_tri_ban_do.py` chuyển định
  danh nội bộ sang tiếng Anh (`CODE_QUERY`/
  `SET_COLOR_PATTERN`, `_require_locality`, tham số
  `session`/`user`/`payload`, biến `locality`/`job`/
  `sheet_number`); selector glob
  `test_*quan_tri_ban_do*.py` đã khớp test riêng nên
  không cần ánh xạ. Không đổi tên file, route, tên
  handler, lớp/trường thân gửi, tham số truy vấn
  `ma`/`da_thay`, khóa JSON, quyền quản trị, câu lỗi
  hay hành vi quản trị bộ bản đồ.
- Tên tiếng Anh đợt 90 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/nhat_ky.py` chuyển định danh nội bộ
  sang tiếng Anh (`_filters`/`Filters`, tham số phụ thuộc
  `filters`/`user`/`session`, biến `conditions`/`query`/
  `row`/`total`/`content`/`row_count`/`key`/`value`/
  `filename`); selector glob `test_*nhat_ky*.py` đã khớp
  test nhật ký riêng nên không cần ánh xạ. Không đổi tên
  file, tên handler, tham số truy vấn bộ lọc, khóa JSON,
  header `Cache-Control: private, no-store` hay hành vi
  nhật ký quản trị.
- Tên tiếng Anh đợt 88 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/quan_tri_xoa.py` chuyển định danh nội
  bộ sang tiếng Anh (`DeleteRecordRequest`/
  `DeleteDeliveredImagesRequest`, `_require_locality`/
  `_after_delete`, tham số `payload`/`background`/`user`/
  `session`, biến `code`/`open_job`/`counts`/`kept_note`/
  `store`/`summary`); selector ánh xạ `quan_tri_xoa` sang
  test `quan_tri_xoa` + `xoa_ho_so`. Không đổi tên file,
  tên handler, đường dẫn, trường thân `ma`/`ly_do`/`thu`,
  khóa JSON, mã/câu lỗi hay hành vi xóa/xem trước.
- Tên tiếng Anh đợt 85 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/ban_app.py` chuyển định danh nội bộ
  sang tiếng Anh (`MANIFEST_NAME`/`MEDIA_TYPES`/
  `PLATFORM_RE`/`TEST_SUFFIX`, tham số `version`/
  `platform`, biến `root`/`directory`/`manifest`/
  `installer`/`candidates`/`channel_platform`/`release`/
  `published_platform`/`payload`); selector glob
  `test_*ban_app*.py` đã khớp test riêng nên không cần
  ánh xạ. Không đổi tên file, hàm/hằng công khai
  `so_ban`/`doc_ban`/`NEN_WINDOWS`/`NEN_ANDROID`, tuyến/
  tham số `nen`/`ban`/`kenh`/`ten`, khóa ban.json, khóa
  trả về Tauri/Android hay hành vi tự cập nhật.
- Tên tiếng Anh đợt 77 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/kiem_trung.py` chuyển định danh nội
  bộ sang tiếng Anh (`_check`, tham số `session`/`user`/
  `locality_id`/`code`/`map_parcel`/`id_number`/
  `skip_form`/`skip_intake`/`body`, biến `keys`/`error`);
  selector glob `test_*kiem_trung*.py` đã khớp test kiểm
  trùng riêng nên không cần ánh xạ. Không đổi tên file,
  route GET/POST `kiem-trung`, tên handler, lớp/trường
  thân yêu cầu, tham số truy vấn/path, khóa JSON/kết
  quả, quyền xem hay câu lỗi.
- Tên tiếng Anh đợt 76 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/doi_chieu_chu.py` chuyển định danh
  nội bộ sang tiếng Anh (`NO_STORE_HEADERS`, `RowId`,
  `_require_locality`, tham số `session`/
  `actor`/`payload`/`replay`, biến `cached`); selector
  ánh xạ `doi_chieu_chu` sang test `chu_don` thay glob
  `test_*doi_chieu_chu*.py` không khớp file nào. Không
  đổi tên file, tuyến/hàm endpoint, trường `ids`, khóa
  JSON, quyền sửa, Idempotency-Key, header no-store hay
  hành vi đối chiếu chủ.
- Tên tiếng Anh đợt 73 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/vbdlis_cau_hinh.py` chuyển định danh nội bộ
  sang tiếng Anh (`RECEIPT_NUMBER_MODES`/`OWNER_TYPES`/
  `RESIDENTIAL_LAND_USE_MODES`, validator `_real_date`
  với tham số `value`, tham số `locality` của
  `ra_cau_hinh`); selector glob
  `test_*vbdlis_cau_hinh*.py` đã khớp test riêng + test
  cửa Rust nên không cần ánh xạ. Không đổi tên file,
  lớp/trường Pydantic, hằng mẫu `MAU_*`, hàm công khai
  `ra_cau_hinh`, khóa JSON/cột CSDL, giá trị enum hay
  hành vi kiểm khuôn cấu hình VBDLIS.
- Tên tiếng Anh đợt 72 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/su_kien.py` chuyển định danh nội bộ
  sang tiếng Anh (`_POOL`/`_frame`/`_in_pool`/
  `_read_once`/`_Listener`/`wake`/`join`/`leave`/`_poll`/
  `_run`/`_open`, tham số `session_factory`/`token`/
  `cursor`/`bell`/`since`/`once`); selector ánh xạ
  `su_kien` sang test `dong_bo`/`cua_rust_su_kien`. Không
  đổi tên file, `Chuong`/`luong_su_kien`, hằng parity
  Rust, tham số `tu`/`mot_lan`, khóa JSON hay hành vi
  luồng SSE.
- Tên tiếng Anh đợt 70 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/trang_dau.py` chuyển định danh nội bộ
  sang tiếng Anh (`TEMPLATE`/`WEB_ITEM`/`_button`, tham số
  `platform`/`label`/`kind`/`css_class`, biến `release`/
  `version`/`redirect`/`has_web`/`web_button`); selector
  ánh xạ `trang_dau` sang test `ban_app` thay glob
  `test_*trang_dau*.py` không khớp file nào. Không đổi tên
  file, hàm công khai `trang_dau`, khóa placeholder HTML,
  class CSS, đường dẫn tải, header bảo mật hay nội dung trang.
- Tên tiếng Anh đợt 71 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/so_do.py` chuyển định danh nội bộ
  sang tiếng Anh (`SQL_JOBS`, `_PG_STAT_BY_SORT`,
  `_pool_stats`, tham số `user`/`session`, biến
  `state`/`routes`/`waiting`/`oldest_wait_minutes`/
  `running`/`lease_expired`/`rows`/`error`/`code`/
  `reason`/`query`/`calls`/`total_ms`/`mean_ms`/
  `max_ms`/`row_count`); selector glob
  `test_*so_do*.py` đã khớp test riêng nên không cần
  ánh xạ. Không đổi tên file, route, tham số truy vấn
  `gioi_han`/`xep`, khóa JSON, hằng công khai
  `SQL_PG_STAT`/`CAU_CHUA_CAI`/`CAU_CHUA_NAP`/
  `CAU_KHONG_DOC`, câu báo hay hành vi số đo/truy vấn
  chậm.

- Tên tiếng Anh đợt 69 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/csdl.py` chuyển định danh nội bộ sang
  tiếng Anh (`POOL_TIMEOUT_SECONDS`/
  `WARN_INTERVAL_SECONDS`, `_lock`/`_active`/`_queue`/
  `_rejected_since_warn`/`_last_warn_at`/
  `total_rejected`, `_warn`/`_release`, tham số
  `text`/`route`/`release`/`session`, biến `waiter`/
  `granted`/`release_box`/`now`/`rejected`/`active`/
  `waiting` kèm chỗ gọi ở `ung_dung.py` và test chặn
  cạn bể); selector ánh xạ `csdl` sang test
  `chan_can_be`/`thoat_like` thay glob
  `test_*csdl*.py` không khớp file nào. Không đổi tên
  file, hàm/lớp công khai, thuộc tính `so_cho`/
  `cho_giay`, khóa số đo hay hành vi cổng phiên CSDL.
- Tên tiếng Anh đợt 68 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/tim.py` chuyển định danh nội bộ sang
  tiếng Anh (tham số `actor`/`session`, biến
  `query_text`); selector glob `test_*tim*.py` đã khớp
  test `tim`/`cua_rust_tim` nên không cần ánh xạ. Không
  đổi tên file, hàm route `tim`, đường dẫn, tham số API
  `id_`/`q`, quyền `xem`, mã/câu lỗi, khóa kết quả hay
  hành vi tìm toàn cục.
- Tên tiếng Anh đợt 67 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/routers/hoi_dap.py` chuyển định danh nội
  bộ sang tiếng Anh (`_content`, tham số `user`, biến
  `guide`/`items`/`group_name`/`questions`/`question`/
  `answer`); selector glob `test_*hoi_dap*.py` đã khớp
  test riêng nên không cần ánh xạ. Không đổi tên file,
  route, tham số truy vấn `tim`, khóa JSON, hàm công
  khai của lõi hướng dẫn hay nội dung Hỏi đáp.
- Tên tiếng Anh đợt 66 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/dong_bo.py` chuyển định danh nội bộ sang
  tiếng Anh (`_raise_conflict`, tham số `session`/`model`/
  `read_version`/`changes`/`to_json`/`actor`/`replay`/
  `status_code`/`body`/`kind`/`target`/`target_id`/`data`/
  `after_id`/`limit`, biến `current`/`result`/`existing`/
  `key`/`digest`/`query`/`permitted`); selector glob
  `test_*dong_bo*.py` đã khớp test riêng nên không cần
  ánh xạ. Tên file, hàm/hằng/lớp công khai
  (`cap_nhat`/`xoa`/`doc_khoa_lap`/`lap_lai`/`tra_loi`/
  `phat`/`doc_su_kien`/`id_su_kien_moi_nhat`,
  `HEADER_KHOA_LAP`/`KHOA_LAP_TOI_DA`/`GIU_KHOA_LAP`/
  `KHOA_SU_KIEN`/`KHOA_LAP`, `YeuCauLap`), cột CSDL,
  khóa JSON, header Idempotency-Key và câu lỗi giữ nguyên.
- Tên tiếng Anh đợt 64 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tho_doi_ten.py` chuyển định danh nội bộ sang
  tiếng Anh (`PROJECT_ROOT`/`MAX_LOG_LINES`, tham số
  `edits`/`existing_names`/`core`/`directory`, dest
  argparse `command`/`directory`/`output`/`edits`/
  `parallel`/`reread`, biến `cleaned`/`kept`/`memory`/
  `log`/`plan`/`entries`/`stats`/`result`/`files`/
  `warning`/`results`/`state`); selector glob
  `test_*tho_doi_ten*.py` đã khớp test riêng nên không
  cần ánh xạ. Không đổi tên file, hàm công khai
  `sua_sach`/`trang_thai`/`main`/`_dt`, cờ CLI
  (`--thu-muc`/`--ra`/`--sua`/`--song-song`/`--doc-lai`/
  `--gcn`/`--llm`), khóa JSON/kết quả, câu in hay hành
  vi đọc/đổi tên/nhường Rust.
- Tên tiếng Anh đợt 61 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tripod.py` chuyển định danh nội bộ sang
  tiếng Anh (`STEP_SECONDS`/`HEARTBEAT_SECONDS`/
  `COMMAND_TTL_SECONDS` kèm chỗ gọi ở `routers/tripod.py`,
  `_scope`/`_update`/`_insert`, tham số `session`/
  `locality_id`/`user_id`/`device`/`specs`/`command_id`/
  `result`/`error`/`kind`/`target`/`label` kèm chỗ gọi
  keyword `error=`); selector ánh xạ `tripod` sang test
  `tripod` + `hai_tien_trinh`. Không đổi tên file, hàm
  công khai, cột bảng `tripod`, khóa JSON hay hạn chờ.

- Bỏ trang Bản đồ TV (`/lam-viec/ban_do_tv`, 22/12/2026,
  Walter chốt không khả thi): gỡ trang trình chiếu chỉ xem,
  mục điều hướng và phím tắt `g v`, logic remote/trình chiếu
  luân phiên tờ (`tv-kiosk`), chế độ TV của trang Bản đồ,
  `MapView`/Leaflet và CSS nhãn lớn. Trang Bản đồ thường giữ
  nguyên tìm kiếm, chọn tờ/phạm vi, thẻ thửa, quy chủ, lịch sử
  và phím tắt; không đổi API/CSDL. Test Vitest của kiosk TV
  đã gỡ, danh sách trang và test xứ đồng cập nhật theo.

- Tên tiếng Anh đợt 60 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/lich_su.py` chuyển định danh nội bộ sang
  tiếng Anh (tham số `session`/`actor` trong
  `dat`/`dat_viec`/`voi_nguon`/`_restore_context`).
  Không đổi tên file, hàm công khai, hằng `NGUON`,
  tham số khóa `nguon`/`bo_them`/`user`, biến phiên
  CSDL `banin.*` hay hành vi ngữ cảnh lịch sử.
- Tên tiếng Anh đợt 57 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/viec_ton.py` + bản Rust parity
  `rust/crates/may_chu/src/tuyen/viec_ton.rs` đổi 4 hằng
  sang tiếng Anh (`INTAKE_BACKLOG_DAYS`/`MAX_MY_JOBS`/
  `BACKGROUND_JOB_TYPES`/`UNCONVERTED_STATUSES`) kèm chỗ
  dùng ở test `test_viec_ton.py`/`test_cua_rust_nhom_d.py`;
  selector glob `test_*viec_ton*.py` đã khớp test riêng.
  Không đổi tên file, hàm công khai `tinh`, khóa JSON,
  giá trị 3 ngày/5 việc hay hành vi đếm việc tồn.
- Tên tiếng Anh đợt 54 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/phan_loai_phu.py` chuyển định danh nội bộ
  sang tiếng Anh (`_TAB_COLUMNS`/`_TAB_WIDTHS`, `_text`/
  `_force_text`/`_header_columns`, tham số `data`/
  `inside`/`outside`/`records`, biến `found`/`code`/
  `cell`/`column`/`status`/`buffer`); selector ánh xạ
  `phan_loai_phu` sang test `phan_loai_sheet`/`phu_rust`
  thay glob `test_*phan_loai_phu*.py` không khớp file
  nào. Không đổi tên file, hàm/hằng công khai parity
  Rust, khóa JSON vào/kết quả, tên cột/tab hay chữ
  trạng thái trên sheet.
- Tên tiếng Anh đợt 58 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/ung_dung.py` chuyển định danh nội bộ sang
  tiếng Anh (`CAC_ROUTER` → `ROUTERS`, tham số
  `cau_hinh` → `config`, biến `mod` → `module` kèm
  docstring `routers/__init__.py`); selector ánh xạ
  `ung_dung` sang test `bao_mat`/`cau_hinh` thay glob
  `test_*ung_dung*.py` không khớp file nào. Không đổi
  tên file, hàm công khai `tao_ung_dung`, thuộc tính
  `app.state.*`, thứ tự router/middleware hay hành vi
  dựng app.
- Tên tiếng Anh đợt 56 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/goi_ma.py` chuyển định danh nội bộ sang
  tiếng Anh (tham số `version_text`/`entries`/`root`/
  `file_path`/`hashes`/`text`/`archive`/`bin_names`/
  `source_zip`/`output_dir`/`kind`, biến `line`/`name`/
  `size`/`listing`/`match`/`listing_bytes`/`mismatch`/
  `infos`/`total_size`/`compressed_size`/`seen`/`key`/
  `files`/`version_bytes`/`python_stamp`/`label`/
  `rust_stamp`/`code_zip`/`python_zip`/`rust_zip`/
  `written`/`stack`/`target`/`new_info`/`source`/
  `target_stream`/`chunk`/`digest`/`description`/
  `kind_dir`/`part`); selector glob `test_*goi_ma*.py`
  đã khớp test riêng nên không cần ánh xạ. Không đổi
  tên file, hằng/hàm/lớp công khai, khóa goi.json, tên
  tệp ZIP tách, trần gói hay câu lỗi.
- Tên tiếng Anh đợt 59 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/anh_so.py` chuyển định danh nội bộ sang
  tiếng Anh (`_compare_gt`/`_compare_cover`/
  `_compare_label`, tham số `session`/`params`/`worker`/
  `first`/`second`/`measures`/`days`, biến `page_id`/
  `open_job`/`logs`/`server`/`status`/`result`/`query`/
  `section`/`row`/`detail`); selector glob
  `test_*anh_so*.py` đã khớp test riêng nên không cần
  ánh xạ. Không đổi tên file, hằng/hàm công khai
  (`NGUONG_*`/`SAT_*`/`GIO_VN`/`lech_goc`/`sat_nguong`/
  `so`/`don`/`main`), khóa JSON/kết quả, cột CSDL, câu
  in hay hành vi so/dọn việc.
- Tên tiếng Anh đợt 52 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/sheet_tdp.py` chuyển định danh nội bộ sang
  tiếng Anh (`DEFAULT_TDP_FILES` kèm mọi chỗ gọi ở
  `dong_bo_tdp.py`/`kiem_tra_sheet_tdp.py`/script đồng bộ
  trạng thái đơn/script kiểm tra sheet/test, biến
  `entry`); selector ánh xạ `sheet_tdp` sang test gốc
  `test_kiem_tra_sheet_tdp`/`test_dong_bo_trang_thai_don`.
  Không đổi tên file, hàm `sheet_drive`, khóa
  `drive_id`/`ten_file`/`tdp`/`url`, Drive ID, tên TDP
  hay URL Google Sheets.

- Tên tiếng Anh đợt 53 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tai_len.py` chuyển định danh nội bộ sang
  tiếng Anh (tham số `suffix` kèm chỗ gọi ở
  `routers/ra_soat_chia_gop.py` và test
  `test_bao_mat_1029_1033_1034.py`, biến `stream`, đã gộp ở đợt 55);
  selector ánh xạ `tai_len` sang test
  `bao_mat_1029_1033_1034` + `bao_mat` thay glob
  `test_*tai_len*.py` không khớp file nào. Không đổi
  tên file, hàm công khai `nhan`/`cac_khuc`/`than_tam`,
  lớp `Form`, trần thân hay câu lỗi.
- Tên tiếng Anh đợt 55 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tai_len.py` chuyển định danh nội bộ còn lại
  sang tiếng Anh (tham số `hau_to` → `suffix` kèm 2 chỗ
  gọi keyword ở `routers/ra_soat_chia_gop.py` và
  `tests/test_bao_mat_1029_1033_1034.py`, biến `f` →
  `stream`); selector glob `test_*tai_len*.py` đã khớp
  `test_tai_len_truoc_quyen.py` nên không cần ánh xạ.
  Không đổi tên file, hàm công khai `nhan`/`cac_khuc`/
  `than_tam`/`Form`, trần thân, tiền tố tệp tạm
  `banin_than_`, mã/câu lỗi hay hành vi đọc form/thân thô.

- Tên tiếng Anh đợt 51 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/so_xlsx.py` chuyển định danh nội bộ sang
  tiếng Anh (`MAX_PRINTED`/`STYLE_ATTRIBUTES`,
  `_cell_value`/`_xml_text`/`_style_reader`/`style_of`/
  `_cells`/`_sheet_attributes`/`_hyperlink_of` kèm chỗ
  gọi ở `tests/so_buoc/so_tep.py`, tham số `cell`/
  `value`/`workbook`/`sheet`/`first`/`second`, biến
  `cache`/`style`/`differences`); selector ánh xạ
  `so_xlsx` sang test `phu_rust` thay glob
  `test_*so_xlsx*.py` không khớp file nào. Không đổi tên
  file, hàm công khai `so`/`main`, khóa thuộc tính
  sheet, nhãn chỗ lệch hay câu in.
- Tên tiếng Anh đợt 49 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/dau_tep.py` chuyển định danh nội bộ sang
  tiếng Anh (tham số `name`/`disposition`, biến
  `ascii_name`/`char`); selector ánh xạ `dau_tep` sang
  test `dau_tai_ve` thay glob `test_*dau_tep*.py` không
  khớp file nào. Không đổi tên file, hàm công khai
  parity Rust `dau_ten_file`, định dạng header
  Content-Disposition RFC 5987, tên dự phòng `tai_ve`
  hay hành vi bỏ dấu/ký tự nguy hiểm.

- Tên tiếng Anh đợt 48 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/loi.py` chuyển định danh nội bộ sang
  tiếng Anh (`PoolTimeout`, `logger`, `_CODE_ALPHABET`,
  `_is_drive_error`, handler `_api_error`/
  `_pool_timeout`/`_validation_error`/`_disconnect`/
  `_unexpected`, tham số `body`, biến `cause`/`fields`/
  `message`/`code`/`route_path`/`request_code`/
  `response`); selector ánh xạ `loi` sang test
  `bao_mat`/`ban_sao_may_quan_tri` thay glob
  `test_*loi*.py` chỉ khớp test tripod. Không đổi tên
  file, hằng mã lỗi công khai, `LoiApi`/`qua_tai`/
  `chua_tai_duoc`/`gan_bo_bat_loi`, khóa JSON, giá trị
  mã lỗi, câu cho người dùng hay hành vi bắt lỗi.

- Tên tiếng Anh đợt 47 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/nhat_ky.py` chuyển định danh nội bộ sang
  tiếng Anh (`_VIEW_LOCK`/`_VIEW_INSERT`, tham số
  `session`/`actor`/`action`/`target`/`target_id`/`paper`/
  `record`/`columns`, biến `after`/`sql`); glob selector
  đã khớp `test_nhat_ky_du.py`/`test_nhat_ky_trang.py`/
  `test_nhat_ky_xem.py`. Không đổi tên file, hàm công khai
  parity Rust (`anh`/`ghi`/`ghi_xem`), hằng `KHOA_XEM`/
  `CAU_XEM`, tham số khóa `truoc`/`sau`/`dia_ban_id`/`ma`,
  cột bảng `nhat_ky`, khóa JSON `giay`/`ma` hay hành vi
  ghi nhật ký/gộp lượt xem theo giờ.
- Tên tiếng Anh đợt 46 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/kiem_office.py` chuyển định danh nội bộ sang
  tiếng Anh (`MAX_TOTAL_BYTES`/`MAX_ENTRY_BYTES`/
  `MAX_ENTRIES`, tham số `source`, biến `entries`/`total`/
  `entry`); selector ánh xạ `kiem_office` sang
  `tests/test_kiem_office.py` thay glob
  `tests/may_chu_trung_tam/test_*kiem_office*.py` không khớp
  file nào. Không đổi tên file, hàm công khai
  `kiem_office_zip`, các trần 200 MB/100 MB/10.000 mục hay
  câu lỗi tiếng Việt.
- Tên tiếng Anh đợt 45 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/cap_dia_ban.py` chuyển định danh nội bộ sang
  tiếng Anh (`PROJECT_ROOT`, `_config` kèm chỗ gọi ở
  `tiep_nhan.py`, tham số `locality`/`session`, biến
  `path`/`config`/`address`); selector ánh xạ
  `cap_dia_ban` sang test `bao_cao`/`quan_tri_dia_ban`
  thay glob không khớp file nào. Không đổi tên file, hàm
  công khai parity Rust (`cap_xa`/`cap_xa_id`/`thon`/
  `thon_dau`), tham số `dia_ban_id`, cột/khóa cấu hình
  hay chữ thôn/TDP trả về.

- Tên tiếng Anh đợt 44 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/theo_doi_thon.py` chuyển định danh nội bộ sang
  tiếng Anh (`_modules`, thuộc tính `_by_sheet`/
  `_old_to_new`/`_cache`, tham số `mode`/`session`/`sheet`/
  `sheet3`/`name`, biến `step1`/`rows`/`sheets`/`old`/
  `villages`/`counts`/`unassigned`/`order`/`values`); glob
  selector đã khớp `test_so_theo_doi_thon.py`. Không đổi tên
  file, hằng/hàm/lớp công khai parity Rust, tham số
  `dia_ban_id`/`cap_xa`, cột bảng `thon`, giá trị
  `thon`/`thon_cu`, khóa kết quả hay hành vi chia nhóm.

- Sửa lỗi đẩy sheet TDP lên Drive luôn trả 500 (mã lỗi
  2ZYJX2, 22/12/2026): `DriveServiceAccount._goi` trong
  `trung_tam/dong_bo_tdp.py` truyền `headers` Authorization
  kèm `**kw` chứa `headers` Content-Type của `cap_nhat`
  nên httpx ném `TypeError: got multiple values for keyword
  argument 'headers'` trước khi gọi Drive. Nay `_goi` gộp
  header của chỗ gọi với Authorization. Thêm test đi qua
  `_goi` thật với http giả (test cũ giả lập cả `cap_nhat`
  nên không bắt được). Không đổi API, câu lỗi hay hành vi
  đồng bộ; bản trên VPS chỉ hết lỗi sau deploy đợt tới.

- Tên tiếng Anh đợt 43 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tep_dia_ban.py` chuyển định danh nội bộ sang
  tiếng Anh (`VN_TZ`, tham số `session`/`prefix`/`path`/
  `files`/`paths`/`user_id`/`job_id`/`at`, biến `query`/
  `result`/`row`/`file_id`/`current`/`before`); selector
  Kiểm nhanh ánh xạ `tep_dia_ban` sang test Bước 1/chia-gộp
  thay glob không khớp file nào. Không đổi tên file, hàm
  công khai (`doc`/`mot`/`ghi`/`xoa`/`ten_xung_dot`/
  `ghi_ket_qua`), tham số `dia_ban_id`, cột/bảng
  `tep_dia_ban`, khóa kết quả và tên xung đột.

- Tên tiếng Anh đợt 42 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/dang_lam.py` chuyển định danh nội bộ sang
  tiếng Anh (`_NOW`/`_KEY`/`_NO_SYNC`, tham số `session`/
  `user_id`/`entry`/`exclude_user_id`, biến `values`/
  `query`/`row`); selector Kiểm nhanh ánh xạ `dang_lam`
  sang test rà soát thay glob không khớp file nào. Không
  đổi tên file, hàm/lớp công khai (`HET_HAN`/`Muc`/`dat`/
  `cua_dia_ban`), trường `Muc`/cột bảng `dang_lam`, khóa
  upsert và hành vi ghi/dọn dòng quá hạn.

- Tên tiếng Anh đợt 41 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/khoa_chung.py` chuyển định danh nội bộ sang
  tiếng Anh (`_own_engine`, tham số `parts`/`connection`/
  `name`, biến `connection`, thuộc tính `_number`/`_mutex`/
  `_connection`); comment parity Rust cập nhật theo; selector
  Kiểm nhanh ánh xạ `khoa_chung` sang test hai tiến trình/
  báo cáo Drive thay glob không khớp file nào. Không đổi tên
  file, hàm/lớp công khai parity Rust (`so`/`ket_noi_rieng`/
  `khoa_tren`/`giu`/`thu_giu`/`MotMinh`/`la_minh`/`nha`),
  tên khóa, công thức số khóa và câu SQL advisory lock.
- Tên tiếng Anh đợt 40 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/han_luu.py` chuyển định danh nội bộ sang tiếng
  Anh (`IMAGE_DAYS`/`TN_HISTORY_DAYS`/`LOG_MONTHS`,
  `_expired_images`/`_old_tn_history`, tham số `session`/
  `before`/`store`/`config`, biến `cutoff`/`moved_at`/
  `query`/`rows`/`images`/`summary`/`to_delete`/`counts`).
  Không đổi tên file, hàm công khai (`luot`/`che_do`/
  `co_drive`/`main`), tham số khóa `thu`, cờ CLI `--thu`,
  biến `TRUNG_TAM_HAN_LUU`, khóa JSON tóm tắt, hành động
  nhật ký `han_luu`, hàm CSDL `nhat_ky_xoa_qua_han` và
  câu in.

- Tên tiếng Anh đợt 37 theo mô-đun (#1045, 22/12/2026):
  `scripts/lenh_rust.py` chuyển định danh nội bộ sang tiếng
  Anh (`ENV_NAME`/`ENV_FILE`, `_no_window`, tham số
  `name`/`args`/`root`, biến `binary`/`code`); test cập nhật
  thuộc tính `ENV_NAME`/`ENV_FILE`. Không đổi tên file, hàm/
  hằng công khai (`LENH`/`NHUONG`/`MA_NHUONG`/
  `MA_NHUONG_TIEP`/`nhi_phan`/`chay_lenh`/`lenh`/`chay_boc`/
  `main`), biến môi trường `BANIN_LENH_RUST`/
  `BANIN_LENH_RUST_TEP`/`BANIN_LENH_NHUONG`, tên lệnh Rust,
  mã nhường 75/76 và câu cảnh báo.

- Tên tiếng Anh đợt 39 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/ve_tai.py` chuyển định danh nội bộ sang tiếng Anh
  (`_NOW`/`_NO_SYNC`/`_ticket_hash`/`_TICKET_IN_PATH`, tham số
  `session`/`kind`/`payload`/`ttl_seconds`/`ticket`/`start_byte`/
  `target_type`/`target_id`/`user_id`/`match`); test cập nhật
  `VT._ticket_hash`, comment parity Rust cập nhật theo, selector
  Kiểm nhanh ánh xạ `ve_tai` sang test `goi_zip`/`hai_tien_trinh`/
  `bao_cao` thay glob không khớp file nào. Giữ nguyên tên file,
  hàm/lớp công khai parity Rust (`cap`/`doc`/`luot_moi`/
  `AnVeTrongNhatKy`), cột/bảng `ve_tai`, khóa JSON trong vé và
  hành vi cấp/đọc vé tải.
- Tên tiếng Anh đợt 38 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/ban_tho.py` chuyển định danh nội bộ sang tiếng
  Anh (`SOURCE_NAME`/`VERSION_RE`/`NAME_RE`/`LINE_RE`, tham
  số `data`/`root`/`version`, biến `entries`/`bundle`/
  `digest`/`files`/`listing`/`source`). Không đổi tên file,
  hàm/hằng công khai parity Rust (`doc_bo`/`doc_ke`/
  `doc_nguon`, `THU_MUC`/`TEN_HIEN_TAI`/`TEN_KE`/`CAN`),
  khóa mô tả, tên thư mục/tệp trên đĩa và định dạng
  SHA256SUMS.

- Tên tiếng Anh đợt 36 theo mô-đun (#1045, 22/12/2026):
  `scripts/ban_giao.py` đổi định danh nội bộ sang tiếng Anh
  (`_text`, `BACKUP_HINT`, `by_record`/`entries`/`report`/`records`/
  `handover_date`/`note`/`check`/`locality`/`record_id`…); giữ nguyên
  tên file, hàm công khai (`doc`/`ghi_bao_cao`/`dau_ho_so`… — parity
  Rust + nhiều chỗ gọi), khóa dict (`ma`/`phien`/`bao_cao`/`dau`…),
  sheet/cột sổ, câu lỗi và tên nhập từ `config`/`excel_io`/`ocr.review`.

- Tên tiếng Anh đợt 35 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/viec_tam.py` chuyển định danh nội bộ sang tiếng
  Anh (tham số `root`/`session`/`device_id`/`keep`/`now`/
  `session_factory`, biến `jobs`/`job`/`removed`/`info`/
  `row`/`count`). Không đổi tên file, hàm/hằng công khai
  parity Rust (`THU_MUC`/`LOAI`/`GIU_GIAY`/`MOI_GIAY`/
  `CAU_QUA_GIO`/`SQL_*`, `duong`/`tep_cua_viec`/
  `chi_qua_phieu`/`het_gio`/`don_tep`/`don`), thư mục
  `.viec_tam`, loại việc `doc_phieu`, câu SQL và câu lỗi.
  Selector ánh xạ `viec_tam` sang test `doc_phieu`/
  `lam_viec_rust` (glob cũ không khớp file nào).

- Giao diện: lát i18n #1046 đợt 6 — chữ mặc định của thành phần dùng chung `NhacDocBanDo`
  (nhắc đọc bản đồ xong + Xem kết quả), `CotTheoNgay` (Theo ngày/Chọn ngày/Kết quả tìm/khe kéo
  cột), `SplitPane` (gợi ý khe kéo), `PrintFrame` (tên đọc Bản xem trước) và `HopInTo` + câu
  tiến độ `in-to.ts` (hộp In tờ bản đồ, khổ/hướng giấy, Hủy/In, lỗi và tiến độ dựng bản in) qua
  24 khóa `chung.*` vi/en trong `ngon-ngu.ts`. Giữ nguyên câu máy chủ gửi, nhãn trang truyền
  riêng (`mucNgay`/`tieuDe`) và nội dung bản in (tiêu đề tờ, thước tỷ lệ). Vitest
  `ngon-ngu-che-do` thêm ca English cho lát này.

- Tên tiếng Anh đợt 34 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/tai_len.py` chuyển định danh nội bộ sang tiếng
  Anh (`_validate`, tham số `model`/`path`/`limit`/
  `too_large`, biến `values`/`name`/`field`/`value`/`chunk`/
  `handle`/`size`/`digest`). Không đổi tên file, hàm công
  khai (`Form`/`nhan`/`cac_khuc`/`than_tam`), tham số khóa
  `hau_to`, tiền tố tệp tạm `banin_than_`, câu lỗi và vị trí
  lỗi `('body', …)`.

- Tên tiếng Anh đợt 33 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/lich_nen.py` chuyển định danh nội bộ sang tiếng
  Anh (`ENABLED_DIR`, `_run_job`, tham số `job`, biến
  `link`/`parser`/`group`/`args`/`village_count`/
  `progress_router`, `dest='locality_id'` cho `--dia-ban`);
  test cập nhật chuỗi monkeypatch `ENABLED_DIR`. Không đổi tên
  file, hàm/hằng công khai (`da_bat_timer`/`TIMER`/`main`),
  khóa việc, cờ CLI + `--help` từng byte, khóa JSON
  `dia_ban_id`/`so_thon` và tên nhập.

- Tên tiếng Anh đợt 32 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/lich_su.py` chuyển định danh nội bộ sang tiếng
  Anh (`_VARIABLES`/`_STATEMENT`, `_restore_context`, tham số
  `user`/`user_id`/`_transaction`/`connection`, biến
  `context`/`previous`). Không đổi tên file, hàm/hằng công
  khai (`dat`/`dat_viec`/`voi_nguon`/`NGUON`), khóa ngữ cảnh,
  biến phiên CSDL `banin.*`, giá trị nguồn và câu lỗi.

- Tên tiếng Anh đợt 31 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/viec_ton.py` chuyển định danh nội bộ sang tiếng
  Anh (`_PENDING_REPORT_CODES`, `_worker_status`/`_jobs`/
  `_intake_backlog`/`_unchecked_rows`/`_pending_reports`,
  tham số `session`/`locality_id`/`user_id`); comment parity
  ở `rust/crates/may_chu/src/tuyen/viec_ton.rs` cập nhật theo.
  Không đổi tên file, hàm/hằng công khai parity Rust (`tinh`,
  `NGAY_TON_TIEP_NHAN`/`VIEC_NEN`/`SO_VIEC_CUA_TOI`/
  `CHUA_CHUYEN`), khóa JSON trả lời, câu SQL và tên nhập.

- Tên tiếng Anh đợt 30 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/kiem_trung.py` chuyển định danh nội bộ sang tiếng
  Anh (`_ID_NUMBER_RE`, `_merge`/`_intake`/`_forms`/`_review`/
  `_tracking`/`_done_list`/`_HANDLERS`, tham số `code`/
  `map_parcel`/`id_number`/`session`/`locality_id`/`keys`/
  `skip`/`actor`); chỗ gọi test cập nhật `_HANDLERS`. Không đổi
  tên file, hàm/hằng công khai parity Rust (`KhoaSai`/
  `chuan_khoa`/`che_cccd`/`kiem_trung`, `NHOM`/`SO_MOI_NHOM`/
  `HAN_TRUY_VAN`/`_KHOA_CCCD`), khóa JSON/trả lời, mã nhóm,
  câu lỗi và tên nhập từ `tim`/`mo_hinh`/…

- Tên tiếng Anh đợt 29 theo mô-đun (#1045, 22/12/2026):
  `scripts/da_lam.py` chuyển định danh nội bộ sang tiếng Anh
  (`LOCALITY_KEY`/`DEFAULT_SHEET`/`HEADER_SEARCH_ROWS`,
  `CODE_COLUMN`/`MAP_SHEET_COLUMN`/`PARCEL_COLUMN`/
  `ADDRESS_COLUMN`/`OWNER_COLUMN`, `_normalize_name`/
  `_number_text`/`parcel_key`/`_find_header`/`_cache_file`/
  `_locality_json`, tham số `sheet`/`parcel`/`locality_path`);
  chỗ gọi ở `trung_tam/bo_chay.py`, `trung_tam/so_sach.py` và
  test cập nhật theo. Không đổi tên file, hàm/thuộc tính công
  khai, khóa `da_lam` trong dia_ban.json, khóa dòng/khóa đệm
  JSON, tiêu đề cột BIEU 01, câu lỗi và tên nhập từ
  `config`/`excel_io`.

- Tên tiếng Anh đợt 26 theo mô-đun (#1045, 22/12/2026):
  `scripts/loi_rust.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`ENV_FILE`/`MODE`/`DIFFS`, `_call_with_output`/
  `_file_stamp`/`_xlsx_compare`/`_record_diff`, tham số
  `name`/`call`/`file_index`/`mode`/`path`, biến
  `wrap`/`run`/`compare`/`fallback`/`result`/`rust_result`/
  `diff_count`/`written`); chỗ gọi ở test + `ui/core/chia_gop_ra_soat.py` cập nhật
  theo (`loi_rust.ENV_FILE`/`loi_rust.DIFFS`, `mode=`/`file_index=`).
  Không đổi tên file, hàm công khai `nap`/`chon`/`chon_doc`/
  `chon_ghi`/`chon_sua`, biến môi trường `BANIN_LOI_RUST`/
  `BANIN_LOI_RUST_TEP` + giá trị `0`/`1`/`so`, khóa `ra=` truyền
  cho hàm Rust, tên hàm Rust (`KhongChac`/`PanicException`), câu
  log và hành vi nhường bản Python/chế độ `so`.

- Tên tiếng Anh đợt 28 theo mô-đun (#1045, 22/12/2026):
  `scripts/thong_bao_kq.py` chuyển định danh nội bộ sang tiếng Anh
  (`_text`/`_json_value`/`_export_rust`/`_ranges`/`_print_details`,
  `ledger`/`record_ids`/`by_record`/`next_number`/`issued`/`skipped`,
  `lookup_type`/`map_sheet_parcel`/`filled`/`rows_of_record`,
  `payload`/`command`/`summary`/`still_blank`/`reused`); chỗ gọi ở
  `tests/test_don_rust.py`, `tests/test_thong_bao_kq.py`,
  `tests/test_thong_bao_rust.py` và comment ở `trung_tam/day_len.py`
  cập nhật theo. Tên file, hàm công khai parity Rust/chỗ gọi
  (`xuat`/`du_lieu_don`/`du_lieu_dong`/`cap_so`/`doc_so`/
  `don_da_luu`/`bu_o_trong`/`gop`/`ten_file`/`duong_dan`), khóa sổ
  số/tóm tắt JSON, tên file Word, dòng in và câu lỗi giữ nguyên.
  Không thêm/bỏ test (README giữ nguyên).

- Tên tiếng Anh đợt 27 theo mô-đun (#1045, 22/12/2026):
  `scripts/ocr_rust.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`ENV_ORT`/`MODE`/`DIFFS`, `FRAME_TOLERANCE`/
  `SCORE_TOLERANCE`, `_ort_library`/`_load_reader`/`_wrap_code`/
  `_frame_differs`, `ENV_CODE`/`CODE_MODE`/`CODE_DIFFS`/
  `CODE_FALLBACKS`, tham số `mode`/`namespace`/`name`/
  `diff_kinds`/`thread_count`); chỗ gọi ở `scripts/doi_ten_gcn.py`,
  `scripts/may_chu/goi_y_ma.py`, `rust/so_buoc4.py`,
  `rust/so_gd5.py` và test cập nhật `mode=`/`namespace=` theo. Tên
  file, hàm công khai `chon_*`/`so_dong`, biến môi trường
  `BANIN_OCR_RUST`/`BANIN_MA_RUST`/`BANIN_ORT_TEP`, khóa đếm lệch,
  khóa không gian tên `toa_do`, tên hàm Rust và câu log giữ nguyên.
  Không thêm/bỏ test (README giữ nguyên).

- Tên tiếng Anh đợt 20 theo mô-đun (#1045, 22/12/2026):
  `scripts/anh_rust.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`MODE`, `CORNER_TOLERANCE`/`PIXEL_TOLERANCE`/
  `PIXEL_RATIO`, `_choose`/`_count_mismatch`, tham số
  `name`/`compare`/`module`/`mode`/`kind`/`corners`); chỗ gọi ở
  `tests/test_anh_rust.py` + `rust/so_gd5.py` cập nhật `module=`/
  `mode=`, selector Kiểm nhanh ánh xạ script đo tay
  `rust/so_gd5.py` sang `tests/test_anh_rust.py` thay vì chặn Kiểm
  tổng. Tên file, hàm công khai, bộ đếm `LECH`/`NHUONG` + khóa
  lệch, biến môi trường `BANIN_ANH_RUST`, tên hàm Rust `anh_*`,
  chuỗi log và tên nhập từ `loi_rust` giữ nguyên. Không thêm/bỏ
  test (README giữ nguyên).

- Tên tiếng Anh đợt 25 theo mô-đun (#1045, 22/12/2026):
  `scripts/loi_rust_tep.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`MODE`/`DIFFS`, `RustDocument`/`is_pristine`,
  `_wrap`/`_record_diff`/`_canonicalize`/`_relationships`/
  `_content_types`, tham số `call`/`diff_count`/`wrap_result`/`mode`);
  chỗ gọi ở `tests/test_don_rust.py` và `rust/README.md` cập nhật
  theo. Không đổi tên file, hàm công khai `chon`/`chon_html`/
  `chon_gop`/`so_docx`, biến môi trường `BANIN_DON_RUST` + giá trị
  `0`/`1`/`so`, tên hàm Rust (`don_tao`/`docx_mo`/`tb_gop`/`ghi`/
  `html`), câu log và hành vi nhường bản Python/chế độ `so`.

- Tên tiếng Anh đợt 24 theo mô-đun (#1045, 22/12/2026):
  `scripts/buoc4_rust.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`MODE`/`DIFFS`, `_load`/`_fallback_errors`/
  `_warn_diff`/`diff_record`/`wrap_read`/`wrap_assign_cells`/
  `_apply_assign`, tham số `mode`, biến `fallback`/`result`/`diff`/
  `fresh`/`valid_box`/`no_search`); chỗ gọi ở
  `scripts/4_ocr_processor.py`, `scripts/ocr/toa_do.py`,
  `rust/so_buoc4.py` và test Bước 4 cập nhật theo. Không đổi tên
  file, biến môi trường `BANIN_BUOC4_RUST`, chữ ký hàm được bọc
  (`ma`/`tai_lieu`/`id_dau`/`bao_gop`, `rows`/`trang`/`cot_bo`),
  khóa đếm lệch (`ho_so`/`o:<cột>`/`nguoi`/`gcn`/`khung`/`loi`),
  tên hàm Rust `buoc4_doc_ho_so`/`buoc4_gan_o`, câu log hay hành
  vi chọn bản Python/Rust.
- Tên tiếng Anh đợt 23 theo mô-đun (#1045, 22/12/2026):
  `scripts/quy_chu.py` chuyển định danh nội bộ sang tiếng Anh
  (`BATCH_WAIT_SECONDS`/`RETRY_SECONDS`, `_JOURNAL_LOCK`/`_FILE_LOCK`/
  `_MARKS`, `_text`/`_open_journal`/`_write_journal`/`_by_time`/
  `_save_temp`/`_backup_daily`/`_header_row`/`_apply_file`, `_STATE`/
  `_EVENT`/`_THREAD`/`_run`, tham số/biến `rows`/`journal`/
  `journal_path`/`seconds`/`wanted`/`present`/`changed`/`cells`);
  test `tests/test_quy_chu.py` cập nhật `_THREAD`/`_MARKS`, chỗ gọi
  `_by_time` ở `trung_tam/ban_do.py`, `_write_journal`/`_apply_file`
  ở `tests/test_so_sach_rust.py` và `rust/README.md` cập nhật theo.
  Không đổi
  tên file, hàm/hằng công khai (`doc_nhat_ky`/`ghi_nhat_ky`/`moi_nhat`/
  `ngoai_danh_sach`/`ap_dung`/`xep_ghi`/`trang_thai`/`dung_ghi_nen`/
  `moc_doc`/`ten_may`, `SHEET`/`COT`/`COT_SUA`/`COT_MA`/`NGOAI_DS`),
  khóa cột nhật ký, tên sheet, khóa kết quả (`o`/`thua`/`thieu`,
  `cho`/`dang`/`loi`/`xong_luc`), câu lỗi hay hành vi ghi nền.
- Tên tiếng Anh đợt 22 theo mô-đun (#1045, 22/12/2026):
  `scripts/don_word.py` chuyển định danh nội bộ sang tiếng Anh
  (`recipient`/`new_commune`/`level`/`name`, `edges`/`cell_props`/
  `borders`, `day`/`month`/`year`/`place`/`address_color`,
  `value`/`text`/`number`, `paragraph`/`run`/`table`/`fixed`); chỗ
  gọi keyword ở `ui/core/don_dang_ky.py` và tên test
  `tests/test_don_word.py` cập nhật theo. Không đổi tên file, hàm
  công khai parity Rust/UI (`dat_kinh_gui`/`kinh_gui_*`/
  `dia_danh_mac_dinh`/`chuan_dong_ngay`/`bo_vien_o`/`so_ngay`/
  `so_thang`/`so_dien_tich`/`dien_tich_in`, hằng `KHOI_KY_*`), khóa
  thửa (`so_thua`/`so_to`/`dia_chi`/`dien_tich`…), chữ in trên đơn
  hay hành vi điền mẫu.
- Tên tiếng Anh đợt 21 theo mô-đun (#1045, 22/12/2026):
  `trung_tam/kiem_tra_sheet_tdp.py` chuyển định danh nội bộ sang
  tiếng Anh (`validate_sheet`/`expected_total`/`expected_per_sheet`,
  `_column_index`/`_parcel_code`/`_read_sheet`, `REQUIRED_SHEETS`/
  `SOURCE_SHEETS`/`HEADER_KEYS`); chỗ gọi ở
  `scripts/kiem_tra_sheet_tdp.py`, `trung_tam/doi_chieu_lech_tdp.py`
  và test cập nhật theo, selector Kiểm nhanh ánh xạ hai mô-đun TDP
  này sang test gốc `tests/test_kiem_tra_sheet_tdp.py` +
  `tests/test_doi_chieu_lech_tdp.py` (trước đây nhánh `trung_tam/`
  chỉ tìm test máy chủ nên không khớp file nào). Không đổi tên file,
  cờ CLI, khóa báo cáo JSON (`ok`/`loi`/`canh_bao`/`thong_ke` và các
  khóa con), loại lỗi/cảnh báo, tên sheet/tiêu đề cột, khóa cột nội
  bộ dùng chung với đối chiếu lệch, dòng in hay mã thoát. Không
  thêm/bỏ test, README giữ nguyên.

- Tên tiếng Anh đợt 19 theo mô-đun (#1045, 22/12/2026):
  `scripts/xuat_dia_ban_app.py` chuyển định danh nội bộ sang tiếng
  Anh (`exit_code`/`parser`/`args`, `output`/`root` qua
  `dest=`/`metavar=` tường minh, `config_data`/`temp`/`item`).
  Không đổi tên file, cờ CLI `--ra`/`--goc` + metavar `RA`/`GOC`
  (`--help` giống hệt từng byte), khóa JSON, dòng in, mã thoát,
  hậu tố file tạm `.tam` hay tên nhập từ `config`/`lenh_rust`.
  Không thêm/bỏ test, README giữ nguyên.

- Khử HTML bộ ghi VBDLIS lặp tới ổn định (CodeQL, 22/12/2026):
  `sanitizeHtml`/`mask` của `recorder.js` tách sang
  `extension/recorder-sanitize.js` (nạp trước recorder ở manifest +
  background; thiếu module thì bộ ghi không chạy thay vì lưu chuỗi chưa
  che). Khử lặp tới khi chuỗi ổn định nên thẻ lồng kiểu
  `<scr<script>ipt>` không ghép lại thành thẻ thật, cắt cả
  script/style/comment chưa đóng, bỏ thêm thuộc tính sự kiện `on*` và
  URL `javascript:`; giữ nguyên che số dài, bỏ value ô mật khẩu/mã một
  lần, cắt data URI/thuộc tính dài. Thêm
  `tests/recorder-sanitize.test.js` (6 test node). Không đổi định dạng
  bản ghi/file xuất, README giữ nguyên.

- i18n log/tải lên/biểu đồ dùng chung (#1046, 22/12/2026): chữ mặc định
  của `LogView` (lọc cảnh báo/lỗi, tải log, đang đọc trang, số mục,
  khung trống), `Uploader` (Chọn File/Thư mục, nút và câu đang tải,
  tên đọc nút) và `BieuDo` (tên đọc biểu đồ/chú giải) qua 14 khóa
  `chung.*` vi/en. Chữ log, dữ liệu biểu đồ và nhãn trang truyền riêng
  (`trong`/`nhanNut`/`cauDang`/`goiY`/`moTa`) giữ nguyên. Test Vitest
  `ngon-ngu-che-do` thêm ca English. Không thêm test Python (README
  giữ nguyên).
- Sửa đếm mục xóa sót sau đợt 18 (#1045, 22/12/2026): dòng tổng kết
  của `scripts/chuyen_cau_truc_du_lieu.py` sau `--xac-nhan` còn so
  loại việc với chuỗi cũ `"xoa"` trong khi `plan()` đã trả
  `"delete"`, nên số "mục xóa" in ra luôn là 0 (việc xóa thật vẫn
  đúng). Sửa thành `"delete"` và thêm test
  `test_main_summary_counts_deleted_jobs` chạy `main --xac-nhan`
  khóa số mục giữ/xóa trong dòng tổng kết theo kế hoạch. README
  5308 → 5309 test.

- Tên tiếng Anh đợt 17 theo mô-đun (#1045, 22/12/2026):
  `scripts/danh_gia_ocr.py` chuyển định danh nội bộ sang tiếng Anh
  (`PERSON_FIELDS`/`DEFAULT_BENCHMARK`, `_normalize`/`_equal`,
  `rows_to_benchmark`/`read_benchmark`/`write_benchmark`/`score`/
  `render_report`, `benchmark`/`benchmark_path`/`record_id`/`scores`/
  `diffs`/`totals`, khóa điểm nội bộ `correct`/`wrong`/`missing`);
  chỗ gọi cập nhật ở `tests/test_ocr_modules.py`, `tests/test_nfc.py`,
  `rust/so_buoc4.py` và `docs/cac-buoc.md`. Selector Kiểm nhanh ánh xạ
  `rust/so_buoc4.py` (script đo tay ngoài workspace/bản dựng) sang
  `tests/test_ocr_modules.py` thay vì tự chặn Kiểm tổng. Không đổi tên
  file, cờ CLI (`--dot`/`--phien`/`--chuan`/`--tao-chuan-tu-ra-soat`/
  `--tao-chuan-tu-dot` qua `dest=`/`metavar=` tường minh, `--help`
  giống hệt từng byte), khóa JSON bộ chuẩn (`gcn`/`nguoi`/`_nguon`/
  `_tao_luc`), dòng in/báo cáo tiếng Việt, mã thoát hay tên nhập từ
  `config`/`ocr.review`/`ocr.validate`. Không thêm/bỏ test, README
  giữ nguyên.

- Tên tiếng Anh đợt 18 theo mô-đun (#1045, 22/12/2026):
  `scripts/chuyen_cau_truc_du_lieu.py` + `tests/test_chuyen_cau_truc.py`
  chuyển định danh nội bộ sang tiếng Anh (`plan`/`execute`/
  `flat_map_layout`/`move_flat_map_layout`/`render_table`,
  `MOVE_DIRS`/`DELETE`, loại việc `move`/`move_file`/`delete`/
  `create`, `locality`/`confirm`/`map_set` qua `dest=` tường minh,
  tên test tiếng Anh). Không đổi tên file, cờ CLI
  (`--dia-ban`/`--root`/`--xac-nhan`/`--bo-ban-do`, `--help` giống
  hệt từng byte), dòng in tiếng Việt, khóa cấu hình
  `bo`/`ten`/`chinh` hay tên nhập từ `config`. Không thêm/bỏ test,
  README giữ nguyên.

- i18n bảng dùng chung (#1046, 22/12/2026): chữ mặc định của
  `BangDuLieu`/`BangChiDoc` (STT, tìm/lọc/sắp, Tải CSV, ẩn/hiện cột,
  chọn/mở rộng/kéo dòng, cỡ trang, câu số dòng và khung trống mặc định)
  qua 18 khóa `bang.*` vi/en; số trong câu số dòng theo locale
  `vi-VN`/`en-US`. Nhãn cột, chữ trống riêng và tên dòng do trang truyền
  vào giữ nguyên để chuyển theo từng trang. Test Vitest `bang-du-lieu`
  thêm ca English. Không thêm test Python (README giữ nguyên).

- Tên tiếng Anh đợt 16 theo mô-đun (#1045, 22/12/2026):
  `scripts/llm_rust.py` chuyển định danh nội bộ sang tiếng Anh
  (`ENV_NAME`/`MODE`, `_rust_providers`/`provider_list`/`namespace`/
  `for_transcribe`, `fallback_errors`/`_warn_fallback`,
  `wrapped_transcribe`/`wrapped_test_model`/
  `wrapped_check_connection`, tham số `test_model`/
  `check_connection`/`mode`); chỗ gọi trong test cập nhật
  `che_do=` → `mode=`. Không đổi tên file, hàm công khai `chon`,
  biến môi trường `BANIN_LLM_RUST`, tên hàm Rust `llm_*`, chuỗi log
  tiếng Việt hay tên nhập từ `loi_rust`/`ocr.llm_ocr`. Không
  thêm/bỏ test, README giữ nguyên.

- Tên tiếng Anh đợt 15 theo mô-đun (#1045, 22/12/2026):
  `scripts/kiem_cong_van_hanh.py` + `tests/test_kiem_cong_van_hanh.py`
  chuyển định danh nội bộ sang tiếng Anh (`check_gates`/`read_env`,
  `PRINTABLE_SWITCHES`/`BACKGROUND_TIMERS`/`GATE_CODES`/
  `REAL_MACHINE_TASKS`, `root`/`state`/`today`/`only`/`strict` qua
  `dest=`/`metavar=` tường minh, tên test tiếng Anh). Không đổi tên
  file, cờ CLI (`--goc`/`--tep-env`/`--trang-thai`/`--chi`/`--json`/
  `--ngat`, `--help` giống hệt từng byte), khóa JSON trạng thái/kết
  quả (`ma`/`trang_thai`/`chi_tiet`/`viec_tay`, giá trị
  `dat`/`cho_nguoi`/`chua_dat`/`loi`/`hoan`), dòng in và mã thoát.

- Tên tiếng Anh đợt 14 theo mô-đun (#1045, 22/12/2026):
  `scripts/kho_dang_nhap.py` + phần test tương ứng trong
  `tests/test_kho_drive_rest.py` chuyển định danh nội bộ sang tiếng
  Anh (`sign_in`/`show_status`/`_external_error_message`,
  `vault_email`/`used`/`limit`/`account`/`quota`, `parser`/`group`/
  `args` với `dest=` tường minh, `FakeCreds`/`_fake_sign_in`, tên
  test tiếng Anh); tham chiếu comment ở `rust/README.md` +
  `rust/crates/banin/src/kho_dang_nhap.rs` cập nhật theo. Không đổi
  tên file, cờ CLI (`--kho`/`--trang-thai`/`--dang-xuat`/
  `--thu-hoi` — `--help` giống hệt từng byte), dòng in tiếng Việt,
  mã thoát hay tên nhập từ `config`/`kho.xac_thuc`/`lenh_rust`.
  Không thêm/bỏ test, README giữ nguyên.

- Tên tiếng Anh đợt 13 theo mô-đun (#1045, 22/12/2026):
  `scripts/doi_ten_bang_ra_soat.py` chuyển định danh nội bộ sang
  tiếng Anh (`rename_jobs`, `batch_dir`/`session_dir`, `old_path`/
  `new_path`/`skip_reason`, `parser`/`args`, `locality`/`run` qua
  `dest=`/`metavar=` tường minh, `renamed`/`kept`); thêm
  `tests/test_doi_ten_bang_ra_soat.py` 3 test đơn vị (kế hoạch đổi
  tên + lý do bỏ qua, dry-run chỉ in, `--chay` đổi thật một địa bàn)
  để Kiểm nhanh có bằng chứng cả khi không có nhị phân `banin` cho
  test parity Rust. Không đổi tên file, cờ CLI (`--dia-ban`/
  `--data-root`/`--chay`, `--help` giống hệt từng byte), dòng in
  tiếng Việt, mã thoát, tên bảng đích hay tên nhập từ `config`/
  `lenh_rust` (`TEN_BANG_CU`/`ten_bang_ra_soat`/`don_vi_phien`/
  `chay_lenh` — chờ đợt riêng của mô-đun đó). README 5305 → 5308 test.

- Tên tiếng Anh đợt 12 theo mô-đun (#1045, 22/12/2026):
  `scripts/dong_bo_trang_thai_don.py` +
  `tests/test_dong_bo_trang_thai_don.py` chuyển định danh nội bộ sang
  tiếng Anh (`print_report`/`report`/`limit`, `parser`/`args` với
  `dest=` tường minh `journal`/`server_json`/`files`/`baseline`/
  `config`/`report_path`/`list_files`/`codes`/`write`/`confirm_write`/
  `backup_dir`/`baseline_out`, `db_side`/`sheets_by_tdp`/
  `paths_by_tdp`/`selected`/`selected_codes`, `_row`/
  `_make_tdp_file`/`_plan`, tên test tiếng Anh). Không đổi tên file,
  cờ CLI + metavar (`--nhat-ky NHAT_KY`, `--tep TDP=DUONG_DAN`,
  `--moc MOC`, `--ghi-that`… — `--help` giống hệt từng byte), dòng in
  tiếng Việt, mã thoát, khóa báo cáo JSON (`se_ghi`/`bo_qua`/
  `moc_de_xuat`…) hay tên nhập từ `trung_tam.dong_bo_tdp`
  (`lap_ke_hoach`/`doc_sheet_tdp`/`ghi_that`… — chờ đợt riêng của mô-đun
  lõi). Không thêm/bỏ test (26 ca), README giữ nguyên.

- Tên tiếng Anh theo mô-đun (#1045, 22/12/2026):
  `scripts/vbdlis_xuat_du_lieu.py` chuyển định danh nội bộ sang tiếng
  Anh (`parser`/`args`, `notices_json`/`config_json`/`batch_name`/
  `part_count`/`output_dir`/`exported_json`, `notices`/`config`/
  `already_exported`/`report`/`part`/`skipped`) và docstring sang tiếng
  Anh; thêm test CLI khóa cờ tiếng Việt + mã thoát 0/2. Không đổi tên
  file, cờ CLI (`--tu-json`/`--cau-hinh`/`--dot`/`--phan`/`--ra`/
  `--da-xuat` qua `dest=`/`metavar=` tường minh, `--help` giống hệt
  từng byte), dòng in tiếng Việt, khóa JSON/báo cáo, tên file CSV hay
  tên nhập từ `trung_tam.vbdlis_xuat_du_lieu` (`xuat_dot` — chờ đợt
  riêng của mô-đun lõi). README 5304 → 5305 test.
  `scripts/ci/dau_cache.py` + `tests/test_dau_cache_ci.py` chuyển định
  danh/comment/docstring nội bộ sang tiếng Anh (`hash_files`/
  `stamp_matches`/`write_stamp`/`run_npm`, `_is_link`/`_remove_link`/
  `_create_link`/`_run_ci_command`, `lock_file`/`cache_dir`/
  `target_dir`/`ci_command`/`stamp_file`, tên test tiếng Anh). Không
  đổi tên file, lệnh con/cờ CLI (`npm`/`pip-kiem`/`pip-ghi`, `--khoa`/
  `--kho`/`--dich`/`--lenh-ci`/`--dau` qua `dest=`/`metavar=` tường
  minh, `--help` giống hệt từng byte), dòng in tiếng Việt, mã thoát,
  thuật toán băm, tên file dấu `dau.txt` hay biến môi trường `NODEV`;
  workflow gọi script không phải sửa. Không thêm/bỏ test, README giữ
  nguyên.

- i18n cảnh báo trùng (#1046, 21/12/2026): tên nhóm (Tiếp nhận/
  Nhập đơn/Rà soát OCR/Sổ theo dõi/Đã làm), khớp mã/tờ–thửa/CCCD,
  nhãn nút, aria-label và "… còn nữa" của kiểm trùng xuyên trang
  qua khóa `trung.*` vi/en; nhóm/khóa lạ giữ mã máy chủ. Test
  Vitest `kiem-trung` thêm ca English. Không thêm test Python
  (README giữ nguyên).

- Tên tiếng Anh đợt 11 theo mô-đun (#1045, 22/12/2026):
  `scripts/kiem_tra_sheet_tdp.py` + `tests/test_kiem_tra_sheet_tdp.py`
  chuyển định danh nội bộ sang tiếng Anh (`parser`/`args`,
  `expected_total`/`expected_per_sheet`/`report_path`, `HEADERS`/
  `CATALOG_VALUES`, `_row`/`_make_file`, tên test tiếng Anh). Không đổi
  tên file, cờ CLI (`tep`/`--tdp`/`--tong-ky-vong`/`--ky-vong-to`/
  `--bao-cao` qua `dest=`/`metavar=` tường minh, `--help` giống hệt
  từng byte), dòng in tiếng Việt, mã thoát, khóa báo cáo JSON
  (`thong_ke`/`loi`/`canh_bao`/`loai`…) hay tên nhập từ
  `trung_tam.kiem_tra_sheet_tdp` (`kiem_tra` — chờ đợt riêng của mô-đun
  lõi). Không thêm/bỏ test, README giữ nguyên.

- Dựng dist mở PR thay đẩy thẳng `main` (21/12/2026): ruleset
  Protect main bắt PR + Kiểm nhanh nên `dung-dist.yml` đẩy branch
  `claude/dung-dist-<sha nguồn>` bằng `TU_DONG_HOA_PAT` để Tự mở
  PR/Kiểm nhanh/Tự gộp PR xử lý như mọi PR `claude/*`; selector
  Kiểm nhanh ánh xạ workflow này tới test cấu hình `.github` kèm
  test khóa không còn `HEAD:main`. README cập nhật số lượng 5303 → 5304.
  Kèm sửa `test_tai_lieu_khop_ma`: token CSS `--gtdd-*` trong
  `docs/giao-dien.md` không còn bị hiểu là cờ argparse (loại theo tiền
  tố, bỏ allowlist từng token).

- Tên tiếng Anh đợt 10 theo mô-đun (#1045, 21/12/2026):
  `scripts/don_anh_trang.py` + `tests/test_don_anh_trang.py` chuyển
  định danh nội bộ sang tiếng Anh (`scan`/`_page_count`, tham số
  `batch_id`/`all_batches`/`dry_run`, tên test tiếng Anh). Không đổi
  tên file, cờ CLI (`--dot`/`--phien`/`--tat-ca`/`--thu` qua `dest=`
  tường minh), dòng in tiếng Việt, mã thoát hay quy tắc chỉ xóa ảnh
  dựng lại được từ PDF; tên nhập từ `config`/`lenh_rust` giữ nguyên
  chờ đợt riêng. Không thêm/bỏ test, README giữ nguyên.

- Tên tiếng Anh đợt 8 theo mô-đun (#1045, 21/12/2026):
  `scripts/don_cu.py` + `tests/test_don_cu.py` chuyển định danh nội bộ
  sang tiếng Anh (`find_old_copies`/`measure`/`expired`/`clean`/
  `read_auto_config`/`send_ntfy`/`run_auto`/`schedule_command`,
  `RETENTION_DAYS`/`MODES`/`TASK_NAME`/`NTFY_BODY_LIMIT`, tham số
  `older_than_days`/`confirm`/`sender`/`opener`/`run_command`).
  Không đổi tên file, cờ CLI (`--cu-hon`/`--xac-nhan`/`--tu-dong`/
  `--dang-ky-lich`/`--go-lich` qua `dest=` tường minh, `--help` giữ
  nguyên), khóa cấu hình `don_cu_tu_dong`/`ntfy_url`, giá trị
  `tat`/`thu`/`bat`, tên Task Scheduler, đường dẫn log, dòng in
  tiếng Việt hay mã thoát; tên nhập từ `config`/`lenh_rust` giữ
  nguyên chờ đợt riêng. Không thêm/bỏ test, README giữ nguyên.

- Token màu cứng còn sót + chữ phụ popup bản đồ tối (#1049/#1047,
  21/12/2026): khung log (luôn nền tối) và chấm ảnh (trên ảnh) chuyển
  sang token `--gtdd-log-*` / `--gtdd-anh-vien-dung|sai` một giá trị ở
  `main.css`, LogView bỏ hex trùng; bóng danh sách xổ ô chọn lưới thành
  `--gtdd-bong-noi-nhat`; viền cảnh báo dải ảnh tiếp nhận theo
  `--gtdd-mau-canh-vang` (có bản tối); chữ phụ trong popup bản đồ bỏ
  inline `#555` cứng (chìm trên kính tối) sang lớp `chu-phu-ban-do`
  dùng `--gtdd-chu-phu`. Không thêm test Python, README giữ nguyên;
  Vitest `ui-token` thêm 2 test khóa; `chu-gon-mau-xam` bỏ LogView khỏi danh sách giữ màu riêng (đã dùng token).

- English identifiers đợt 6 (21/12/2026, issue #1045):
  `scripts/xuat_ban_do_ngam.py` identifier/comment/docstring nội bộ
  sang tiếng Anh (`background_read`/`show_status`/`stop`/`start`),
  test + docs trỏ theo tên mới; giữ nguyên tên file, cờ CLI
  `--trang-thai`/`--dung`, file `dang_chay.pid` và chuỗi in.
  README giữ nguyên (không thêm/bỏ test).
- Tên tiếng Anh đợt 7 theo mô-đun (#1045, 21/12/2026):
  `scripts/tinh_trang.py` + `tests/test_tinh_trang.py` chuyển định
  danh/comment/docstring nội bộ sang tiếng Anh (`LocalSource`/`LOCAL`,
  `exists`/`subdirectories`/`files`/`count_suffix`/`modified_label`,
  khóa nội bộ `after_merge`/`owner_verification`/`certificate_status`/
  `review_sheet`/`running`/`passed`/`errors`, tham số
  `locality`/`source`/`paths`, tên test tiếng Anh); chỗ gọi duy nhất
  ngoài test (`tests/test_cau_hinh_rust.py`, gọi `build` theo vị trí)
  không đổi. Không đổi tên file, cờ CLI (`--khong-ghi` qua
  `dest='no_write'`, `--root`, `--dia-ban` từ `config`), `--help`
  (giống hệt từng byte trước/sau), báo cáo Markdown in ra, khóa JSON
  nhật ký các bước (`buoc`/`sau_gop`/`tong_ket`/`kiem_cong_thuc`/
  `dat`/`loi`/`dong`…), tên sheet/cột hay tên nhập từ `config`
  (`duong_dan`/`thu_muc_dot`/`chon_dia_ban` — chờ đợt riêng của
  mô-đun đó). Không thêm/bỏ test, README giữ nguyên.

- English identifiers đợt 9 (21/12/2026, issue #1045):
  `scripts/kt1_so.py` + `tests/test_kt1_so.py` định danh nội bộ sang
  tiếng Anh (`ALLOWED_ROUTES`/`MAX_REQUESTS_PER_RUN`/`RouteStats`/
  `LogCounts`, `count_log`/`kt1_verdict`/`kt1_csv_verdict`/
  `read_kt1_csv`/`plan_controlled_runs`/`run_controlled`, tên test
  tiếng Anh); giữ nguyên tên file, cờ CLI tiếng Việt (ghim `dest=` +
  `metavar=` nên `--help` giống hệt từng byte), cột CSV
  `tuyen,ngay,nguon,so_khop,so_lech,so_5xx`, biến môi trường
  `BANIN_KT1_CHOT`/`BANIN_KT1_COOKIE`, header `X-Banin-KT1` và toàn bộ
  chuỗi báo cáo tiếng Việt. Không thêm/bỏ test (14 test), README giữ
  nguyên.

- Nhãn PR tự động sang tiếng Anh (21/12/2026): toàn bộ nhãn repo đã đổi
  sang tiếng Anh (ban-do→map, giao-dien→ui, tai-lieu→documentation…),
  labeler + workflow *Gán nhãn PR* + docs/ci/github-flow.md cập nhật
  theo để không tạo lại nhãn tiếng Việt cũ; test cấu hình GitHub khóa
  bộ nhãn {rust, python, ui, documentation, ci, map, vbdlis}
  (không thêm test, README giữ nguyên).

- Quét bảo mật hằng tuần đỏ 21/12/2026 (issue #1210): triage 21 finding
  Semgrep + 12 finding gitleaks. Sửa thật: `dau_cache.py` bỏ `shell=True`
  (chạy lệnh CI bằng danh sách tham số), 6 câu `sqlalchemy.text` dựng
  động chuyển sang bind `set_config`/câu hằng dựng sẵn/`make_interval`,
  mã bản web escape HTML khi chèn meta, thước/mũi bắc in bản đồ dựng
  bằng DOM API + `textContent` thay `insertAdjacentHTML`, MD5 đối chiếu
  checksum Drive khai `usedforsecurity=False`. Suppress từng chỗ kèm lý
  do: SHA1 khóa/dấu định danh tương thích dữ liệu cũ trên Drive (đổi
  thuật toán là mất khớp thư mục/appProperties đã có, không dùng cho bảo
  mật), thư mục dấu `.ban_sao` 755 chỉ chứa tên sha256 rỗng, nodeid
  subset CI đã lọc regex và chạy không shell. Gitleaks: 12 finding
  `generic-api-key` đều là dữ liệu giả trong test (test Swift đã gỡ khỏi
  cây + dòng TestClient), liệt kê fingerprint trong `.gitleaksignore`;
  finding mới vẫn đỏ. Không thêm test (README giữ nguyên). `.gitleaksignore` ánh xạ vào test cấu hình .github trong `chon_test_nhanh.py` (Kiểm nhanh #1220 đỏ CẦN KIỂM TỔNG vì chưa ánh xạ). Kiểm nhanh còn đỏ ca khôi phục `test_van_hanh_rust` vì chỉ bản Python `van_hanh.py` đổi (comment suppress) nên selector chọn test so hai bản mà không dựng lại nhị phân Rust — `chay_test_nhanh.py` nay dựng `van_hanh` cả khi pytest chọn `test_*van_hanh*`.

- Token khung ảnh (#1049/#1047, 21/12/2026): màu cứng còn lại của
  khung xem ảnh luôn tối `ImageViewer` (nền khung/thanh nút/chữ
  thanh/nền nút/chữ nút/sân kéo/nền trang) chuyển sang token
  `--gtdd-anh-nen-khung`/`-nen-thanh`/`-chu-thanh`/`-nen-nut`/
  `-chu-nut`/`-nen-san`/`-nen-trang` ở `main.css`, một giá trị
  cho cả sáng/tối như nút thanh ảnh, giá trị nguyên trạng; bo góc
  khung/dải lỗi theo token. Test Vitest `ui-token` khóa token +
  không còn hex cứng trong `ImageViewer.vue` + tương phản AA.
  Không thêm test Python (README giữ nguyên).

- Đồng bộ Project #8 theo Status tiếng Anh (21/12/2026): Walter đổi
  toàn bộ Status/view Project sang tiếng Anh (Waiting CI, Done...);
  workflow dong-bo-project còn đặt tên cũ Chờ CI/Xong nên không tìm
  thấy option. Nay đặt Waiting CI khi PR mở, Done khi gộp, có test
  khóa trong test_cau_hinh_github.
- Tối ưu ba tuyến bản đồ chậm còn lại (21/12/2026; ntfy 00:18:
  `nhieu-to` trung bình 516 ms, `dien-thoai/to` 611 ms,
  `can-quy-chu` 340 ms): `can-quy-chu` và từng tờ của
  `dien-thoai/to` nay nhớ thân JSON đã đóng gói theo mốc dữ liệu
  ghép + dấu vân tay/sha256 tờ (Python + Rust parity; Rust đóng gói
  tờ thiếu song song như `nhieu-to`), `nhieu-to` tra tờ hợp lệ bằng
  tập hợp thay vì quét tuyến tính. Đo giả lập quy mô Việt Yên
  (15.622 thửa, 40 tờ × 50 thửa): quét/xếp Cần quy chủ ~69 ms +
  JSON ~65 ms và ghép/JSON điện thoại ~57 ms mỗi lượt → lượt nhớ
  chỉ nối bytes đã đóng gói. Kết quả/thứ tự/quyền giữ nguyên, dữ
  liệu hay bản vẽ đổi là khóa nhớ đổi. Thêm 1 test (README
  5299 → 5300; recount khi gộp nếu PR chờ đã đổi số).

- Community standards (21/12/2026): thêm `CODE_OF_CONDUCT.md` (theo
  Contributor Covenant 2.1, kèm quy tắc không đăng dữ liệu đất đai thật) và
  `ACCESSIBILITY.md` (mục tiêu WCAG 2.2 AA, giới hạn đã biết, cách báo lỗi
  tiếp cận), đều tiếng Anh. Hai mục còn thiếu trong checklist Community
  standards của GitHub; các mục Description/README/Contributing/License/
  Security policy/issue + PR template đã có sẵn. Không đổi code/hành vi.
- Gán nhãn PR tự động chạy lại được (21/12/2026): workflow *Gán nhãn PR*
  dùng `pull_request_target`, GitHub chặn trigger này mặc định ở repo
  public nên mọi lượt kết thúc `startup_failure` trước khi job chạy —
  PR mới không được gắn nhãn theo thư mục. Nay chuyển sang
  `pull_request`, chỉ chạy PR cùng repo (PR fork token chỉ đọc nên bỏ
  qua), vẫn không checkout mã PR và chỉ dùng `GITHUB_TOKEN` quyền tối
  thiểu. Test cấu hình GitHub khóa trigger + điều kiện cùng repo
  (không thêm test, README giữ nguyên).
- i18n cấp đơn vị hành chính (#1046, 21/12/2026): `cap-don-vi.ts`
  dùng chung nhiều trang (Tiến độ, Sổ theo dõi, Quản trị, máy thợ,
  Nhập đơn, Tiếp nhận, Rà soát OCR…) nay qua khóa `cap.*` của
  `ngon-ngu.ts` — Tỉnh/Thành phố, Xã/Phường/Đặc khu, Thôn/TDP,
  cả xã/cả phường dịch đủ English, tiếng Việt nguyên văn, cấp lạ
  máy chủ trả giữ nguyên chữ máy chủ, tên truy cập `NHAN_*` giữ ổn
  định; nhãn ô thôn cần OCR ở trang Chạy bước OCR theo ngôn ngữ.
  Không thêm test Python (README giữ 5300); test Vitest
  `cap-don-vi` thêm ca English.
- VBDLIS extension kiểm cấu hình địa bàn khớp lược đồ máy chủ
  (21/12/2026, issue #1080): `chuanHoaMot` nay chặn trường lạ ở mọi
  cấp (như `extra: forbid` của `CauHinhVbdlis`), `ngay_kiem_lai`
  không phải ngày thật, `phien_ban_cau_hinh` âm/thập phân/chuỗi và
  giá trị không phải chuỗi bị ép kiểu lặng lẽ trước đây. Thêm test
  node khóa các trường hợp; README giữ nguyên (test node không tính
  vào số test Python).

- Flake/treo Kiểm #717 (21/12/2026, issue #1155; rà soát kèm
  #1156/#1157/#1052 — các gốc ở đó đã sửa ở đợt trước: keep-alive
  socket, chuẩn hoá `luc`, INSERT theo lô so-do-viec): chó canh treo
  test nay có trần cứng. Trước đây watchdog trong `tests/conftest.py`
  chỉ in stack mỗi 240 giây, test kẹt COM Excel vẫn treo tới
  timeout-minutes của job (150 phút). Nay quá
  `BANIN_TEST_TREO_CUNG_GIAY` (mặc định 1200 giây, gấp 5 ngưỡng dump,
  dài hơn mọi test hợp lệ đã đo; 0 = tắt) thì in stack ra fd 2 rồi
  thoát worker mã 3 — xdist ghi test lỗi, thay worker, lượt kiểm đỏ
  rõ ràng thay vì treo. `chon_test_nhanh` ánh xạ `tests/conftest.py`
  tới test chó canh mới thay vì tự chặn CẦN KIỂM TỔNG. Thêm 1 test
  (README 5299 → 5300).

- Tên tiếng Anh đợt 5 theo mô-đun (#1045, 21/12/2026):
  `scripts/doi_chieu_lech_tdp.py` + `tests/test_doi_chieu_lech_tdp.py`
  chuyển định danh/comment/docstring nội bộ sang tiếng Anh
  (`_mask_values`/`MAX_PRINTED_ROWS`/`CSV_COLUMNS`/`VALUE_KIND_LABELS`,
  `_row`/`_make_file`/`_attach_cached_values`, tên test tiếng Anh); chỗ gọi
  duy nhất là test cập nhật cùng lúc. Không đổi tên file, cờ CLI
  (`--csv`/`--bao-cao`/`--an-gia-tri`, metavar `tep`/`BAO_CAO` giữ qua
  `metavar=`), chuỗi in ra, `--help` (giống hệt từng byte trước/sau), khóa
  CSV/JSON báo cáo (`lech`/`thong_ke`/`gia_tri_chi_tiet`…) hay tên nhập từ
  `trung_tam.doi_chieu_lech_tdp` (`doi_chieu` — chờ đợt riêng của mô-đun đó).
  Không thêm/bỏ test, README giữ 5299 test.

- i18n vi/en — lát đăng nhập/tài khoản/ô địa bàn (#1046, 21/12/2026):
  thêm 28 khóa `dn.*` + `chung.*` vào `ui/web/src/ngon-ngu.ts` cho màn
  đăng nhập (`DangNhapWeb.vue`, nút Google vẽ theo locale đang chọn,
  câu lỗi/chưa bật đăng nhập qua khóa — gỡ hằng `CHUA_BAT_DANG_NHAP`),
  nút Đăng xuất (`TaiKhoanWeb.vue`), ô Địa bàn làm việc
  (`ChonDiaBanWeb.vue`: nhãn cấp tỉnh/xã/thôn, (cả xã)/(cả phường),
  cấp đơn vị máy chủ trả dịch theo bảng, cấp lạ giữ nguyên) và nút
  Thử lại (`HangDiaBanTt.vue`). Mặc định tiếng Việt nguyên văn,
  English đủ cả lát; không đổi hành vi/backend. Thêm 1 test Vitest
  khóa lát (không đếm vào README, giữ 5299). Chuỗi các trang còn lại
  và `cap-don-vi.ts` dùng chung chuyển ở lát sau.

- Sửa 2 test đỏ Kiểm tổng #744 (21/12/2026): (1)
  `test_khong_so_thua_trong_to_ban_do` kỳ vọng sai — 25_2 có ở nguồn
  đầu tờ 25 cách xem 2 cấp (Nam Giả-Ở tờ 5) nên danh sách thiếu ở
  2 cấp là rỗng, đúng thiết kế nguồn đầu; sửa kỳ vọng + ghi rõ
  fixture. (2) Nhịp tiến độ OCR 90% rồi 88%: luồng nền gia hạn chụp
  88% gửi chậm tới sau mốc 90% của luồng chính. Nay `GiuViec`
  (Python + Rust parity) gửi gia hạn từng lượt một (khóa gửi, chụp
  tiến độ trong khóa) và `bao` không cho tiến độ đi lùi.
- DoS đường tệp, trần giải nén còn thiếu (#1029, 21/12/2026): rà mọi
  đường giải nén — gói vùng tạm máy thợ, ZIP hồ sơ quét, file Office và
  thân lớn đã có trần/stream từ các đợt trước; hai chỗ chưa có trần
  nay đã chặn ở cả Python lẫn Rust: JSON một tờ bản đồ gzip giải nén
  tối đa 64 MB (tờ thật vài trăm KB, đọc có trần không nạp RAM), gói
  phát hành `tach_goi` tối đa 50.000 mục / 2 GB giải nén / tỉ lệ nén
  200× như gói máy thợ (gói thật ~256 MB), đếm byte thực khi tách nên
  header khai nhỏ cũng bị chặn. Trần ZIP ingest 4 GB/5.000 mục/200× và
  trần thân theo tuyến giữ nguyên — hạ tiếp cần số đo gói/payload thật,
  chưa đoán. Thêm 1 test khóa trần hai bản (README 5299 → 5300 sau khi gộp main #1219/#1222).
- Flake CI cạn socket WinError 10048/10053/10054 (21/12/2026, issue
  #1164/#1192/#1140/#1139): 25 lời gọi `httpx.get/post` một lần trong
  tests (vòng chờ máy chủ thử bật gọi mỗi 50 ms là nguồn chính) tạo
  Client + kết nối TCP mới mỗi lần, phía khách đóng trước để lại
  TIME_WAIT cạn cổng ephemeral trên Windows. Nay mọi lời gọi một lần
  đi qua `http_that.goi` — pool dùng chung của tiến trình test,
  keep-alive hạn 1 giây như các khách socket thật khác; test hồi quy
  cấm `httpx.get/post/...` ngoài pool. Thêm 1 test (README 5298 →
  5299 sau khi gộp main #1219).

- Tối ưu `GET …/ban-do/tim-chu` chậm (21/12/2026; báo cáo ntfy:
  trung bình 4.535 ms, tối đa 16.435 ms, 44 lượt — số đo trên bản
  trước khi nhớ đệm xứ đồng lên VPS): tên chủ và tên xứ đồng nay
  bỏ dấu + xếp một lần thành chỉ mục nhớ theo mốc dữ liệu ghép /
  dấu vân tay danh sách tờ (Python + Rust parity), mỗi lượt gõ chỉ
  quét chuỗi đã bỏ dấu. Đo giả lập 15.622 thửa + 313 tờ: quét tên
  chủ ~207–242 ms → ~15–18 ms/lượt, xứ đồng ~178 ms → ~15 ms/lượt;
  kết quả/thứ tự/tổng giữ nguyên (test khóa so với bản quét trực
  tiếp). Thêm 1 test (README 5297 → 5298).
- Đánh giá chrono hết người bảo trì (21/12/2026, issue #1209,
  RUSTSEC-2026-0543): không phải lỗ hổng. Mã nhà dùng chrono ở
  57 file/10 crate, nhưng `rxing` 0.9.4 (đọc QR CCCD) phụ thuộc
  chrono bắt buộc không qua feature, nên chuyển mã nhà sang
  jiff/time lúc này cũng không gỡ được chrono khỏi `Cargo.lock`
  hay hết advisory. Giữ bỏ qua có lý do đồng bộ ở `rust/deny.toml`
  và bước cargo audit của workflow *Quét bảo mật* (trước đây chỉ
  deny.toml có, quét tuần vẫn mở issue); chuyển đổi để đợt riêng
  khi rxing bỏ chrono hoặc thay thư viện QR, kèm test parity định
  dạng ngày giờ (docs/bao-tri.md mục 3c). Rà lại 24/12/2026
  khi cập nhật PR #1218 lên main: blocker còn nguyên
  (chrono 0.4.45, rxing 0.9.4 vẫn phụ thuộc chrono trực
  tiếp trong Cargo.lock). Không đổi mã/test, không đổi
  số test README.

- Khôi phục CSDL, lỗi `COMMENT ON EXTENSION` (21/12/2026, issue #1076):
  sau deploy ac20db61, `khoi-phuc --thu` qua được `CREATE EXTENSION`
  (tạo trước bằng `postgres` ở #1206) nhưng dừng ở
  `COMMENT ON EXTENSION pg_stat_statements` — `pg_restore --role banin`
  không phải owner của extension (owner là `postgres`). Nay cả bản
  Python lẫn Rust đọc danh sách `pg_restore -l` trước khi tạo CSDL,
  bỏ mục `COMMENT - EXTENSION` (chỉ là mô tả, không mất dữ
  liệu/quyền), ghi danh sách đã lọc ra tệp tạm `postgres` đọc được và
  khôi phục bằng `-L`; dump không có mục đó thì khôi phục như cũ.
  Thêm 1 test parity hai bản (README 5296 → 5297 sau khi gộp main #1216). Chưa chứng minh
  trên máy chủ thật: cần gộp + deploy rồi chạy lại `khoi-phuc --thu`.
- Sheet con "không có số thửa trong tờ bản đồ" trong thẻ Cần quy chủ
  của trang Bản đồ (21/12/2026, Walter yêu cầu cho TDP Mỏ Thổ — làm
  trong hệ thống, không sửa file Drive): tab thứ hai cạnh Cần quy
  chủ, liệt kê thửa trong sheet TDP (Bước 1, mọi sheet, theo TDP /
  cách xem đang chọn) mà mã tờ-thửa không có trong số thửa trên tờ
  bản đồ (bộ chính, hoặc nguồn đầu từng tờ ở cách xem 2 cấp), lọc
  theo tờ, bảng dùng chung BangDuLieu (phân trang mặc định 15 dòng).
  Máy chủ so trong
  `GET …/ban-do/can-quy-chu` (`khong_so_thua`, Python + Rust parity,
  tập mã bản đồ nhớ theo dấu vân tay nguồn tờ). Thêm 1 test
  (README 5295 → 5296 sau khi gộp main #1213–#1215).
- Tên báo cáo OCR sang ISO (21/12/2026, #1041 phần còn lại): Bước 5
  (Python + Rust) xuất `BaoCao_ThuThap_OCR_..._<yyyy-mm-dd>_<HHmm>.xlsx`,
  báo cáo gom vào thư mục ngày `bao_cao_ocr/<yyyy-mm-dd>/` thay
  `_<dd-mm-yyyy>_<HHhMM>` / `<dd-mm-yyyy>/`. Bộ đọc giờ trong tên
  (`core/tien_do.gio_tu_ten_bao_cao`, Rust `day_len::gio_trong_ten`) và
  `file_bao_cao`/`thu_muc_ngay` (Python + Rust) đọc cả mẫu cũ nên báo cáo
  đã xuất giữ nguyên tên vẫn hiện đúng giờ. Sinh lại ca chuẩn
  `buoc_5` (`sinh_ca.py`, 414 ca) theo tên ISO; ca mới lộ hai cờ
  Python `--excel-dia-chinh`/`--ban-giao-hai-bo` chưa có ở Rust nên
  khai báo parity và lệnh Rust nhường Python khi truyền hai cờ này
  (như `--thong-bao`), logic đóng gói/đối chiếu chưa port. Không
  thêm/bớt test (README giữ 5295 theo main).
- Khóa hồi quy issue #1145 (21/12/2026): nhiễu traceback
  `AttributeError` mỗi 5 phút trong log Kiểm do `test_nen` để luồng
  nền thật chạy với `app='app'` đã sửa ở PR #1141 (mock đủ 3 luồng
  nền, gộp 19/12/2026); nay test khẳng định thêm `chay.main` không
  để lại luồng nền thật nào, để luồng nền mới thêm sau này mà quên
  mock sẽ đỏ ngay tại test thay vì rò sang test khác. Không
  thêm/bớt test (README giữ 5295 theo main).
- Bảo mật #1033/#1034 phần còn lại (21/12/2026): đối chiếu mã hiện tại,
  phần lớn đã sửa ở các đợt trước (nosniff + CSP sandbox tệp inline/PDF
  hồ sơ, filename quote, header lỗi 500 + cửa Rust, Cache-Control
  no-store mặc định JSON API, cảnh báo CORS `*`, .gitignore mẫu bí mật,
  CSP + cờ tắt mạng Chromium in PDF). Còn thật: `GET /api/v1/suc-khoe`
  lộ `ban_csdl` cho chưa đăng nhập — nay chỉ trả `ban_csdl` cho yêu cầu
  nội bộ (không X-Forwarded-For như cap_nhat.sh gọi 127.0.0.1, hoặc
  phần tử cuối X-Forwarded-For là loopback), qua Caddy từ Internet chỉ
  còn `{ok: true}`; bản Rust xét cùng quy tắc. Để lại có chủ đích:
  `--no-sandbox` Chromium Linux (đơn vị systemd AppArmor/
  RestrictNamespaces) + JS co trang in (CSP default-src 'none' đã chặn
  mạng), `x-banin-cua`/`/api/v1/web/ban` (vận hành/so parity cần), vé
  tải ZIP 12 giờ. Thêm 1 test (README 5294 → 5295).

- Sửa 3 test cửa Rust đỏ Kiểm tổng #742 (21/12/2026, run 50764349128
  trên main d632474: 3 failed / 5268 passed / 23 skipped): đợt sửa
  #741 khai tên đối tượng/ô VBDLIS trong `nhat_ky_xem.py` nhưng chưa
  sinh lại bảng hằng Rust, nên `bang_py.rs` thiếu 4 dòng và
  `GET /api/v1/nhat-ky/loc` phía Rust trả `doi_tuong` lệch bản
  Python. Sinh lại bằng `python -X utf8 rust/crates/may_chu/bang_py.py`
  (thêm `vbdlis_tien_do` vào `TEN_DOI_TUONG`, `dot`/`ghi`/`bo_qua`
  vào `TEN_O`). Không thêm/bớt test (README giữ 5294).

- Sửa 4 test đỏ Kiểm tổng #741 (21/12/2026, run 50750902073 trên main
  3d964c9: 4 failed / 5267 passed / 23 skipped): tuyến đẩy tiến độ
  VBDLIS `POST .../vbdlis/tien-do` (#1182) thiếu nhật ký kiểm toán —
  nay ghi một dòng `day_len` / `vbdlis_tien_do` trong cùng giao dịch
  khi có TB được ghi (chỉ mã đợt + số TB ghi/bỏ qua, không dữ liệu
  cá nhân), khai tên đối tượng/ô trong `nhat_ky_xem.py`; 2 test Excel
  nhật ký kỳ vọng `cache-control` cũ `no-store`, sửa thành
  `private, no-store` đúng header tuyến xuất đang trả như các export
  khác; test tỷ lệ sửa còn `ten_count=` sau đợt đổi tên English, sửa
  thành `ten_tinh=`. Không thêm/bớt test (README giữ 5294).

- Sửa khôi phục CSDL hỏng vì `pg_stat_statements` (21/12/2026): thử khôi
  phục 20/12/2026 (`banin-thu-khoi-phuc.service`) hỏng vì dump mang
  `CREATE EXTENSION pg_stat_statements` mà `pg_restore --role banin`
  không phải superuser nên không tạo được — dump không hỏng, quy trình
  thiếu bước. `khoi_phuc_csdl` (Python + Rust `sao_luu.rs`) nay sau
  `createdb` tạo trước extension bằng `postgres` nếu máy có gói
  extension (câu trong dump thành no-op), rồi mới `pg_restore`; máy
  không có gói thì bỏ qua, dump cũ vẫn khôi phục như trước. Khóa thứ
  tự lệnh trong test parity `test_khoi_phuc_vao_csdl_moi_va_kho_tep`,
  docs `quan-tri-may-chu.md` mục 3. Kiểm nhanh đầu tiên đỏ 23 ca parity
  vì `chay_test_nhanh.py` không dựng lại `banin-van-hanh` (test dùng nhị
  phân cũ trên máy chạy) — nay crate `van_hanh` được chọn thì dựng
  bins+examples trước pytest và trỏ `BANIN_VAN_HANH_RUST` vào bản mới,
  thêm 1 test khóa thứ tự này, README 5293 → 5294. Kiểm nhanh lượt sau
  đỏ 1 test tài liệu khớp mã: docs nêu `--role` (cờ `pg_restore`) và 6
  biến CSS token `--gtdd-*` của #1205 mà allowlist chưa khai — khai bổ
  sung kèm lý do. Sau deploy chạy lại `sudo banin-van-hanh khoi-phuc --thu` để
  chứng minh khôi phục đạt.

- Docs bookkeeping token #1049 (21/12/2026): `docs/giao-dien.md` bổ sung mục
  token bóng/thời lượng/chạm + `focus-visible` toàn cục + `pointer: coarse` 40
  px của PR #1202 (`--gtdd-bong-keo`/`--gtdd-bong-nut-keo`/`--gtdd-bong-cot-duoi`, `--gtdd-thoi-luong-nhanh` 150 ms, `--gtdd-thoi-luong-nhan` 2,4 s,
  `--gtdd-cham-toi-thieu` 40 px) — phần docs còn thiếu khi #1202 gộp. Chỉ sửa
  docs, không đổi code/test, README giữ 5293 test.

- i18n vi/en — lát thành phần chung (#1046, 21/12/2026): thêm 15 khóa
  `chung.*` vào `ui/web/src/ngon-ngu.ts` (chỉ thêm khóa, mặc định tiếng
  Việt, English đủ cả lát) cho chuỗi còn cứng của hộp rời trang / đổi địa
  bàn (`HopHoiRoiTrang.vue` + `hoi-roi-trang.ts`, nhãn mặc định qua
  computed nên đổi ngôn ngữ lúc hộp đang mở vẫn vẽ lại; chỗ gọi truyền
  nhãn riêng giữ nguyên), câu mặc định của khung chờ (`KhungCho.vue`),
  tên đọc phân trang (`Paginator.vue`) và hộp Phím tắt (`HopPhimTat.vue`
  tiêu đề / mô tả / tab Chung / mục Sang trang / nhóm mặc định Trang này
  + nhãn 4 phím chung ở `api/phim-trang.ts`, `PHIM_CHUNG` thành computed
  theo ngôn ngữ, phím giữ nguyên từ bảng `bang-phim.ts`). Không đổi
  hành vi / phím / màu CSS, không sửa backend; chuỗi các trang còn lại
  và nhãn truyền từ trang (vd Hủy / Hoàn tác) chuyển ở lát sau. Thêm
  1 test Vitest khóa lát này trong `ngon-ngu-che-do.test.ts` (Vitest
  không đếm vào số test README, giữ 5293).

- Tên tiếng Anh đợt 4 theo mô-đun (#1045, 21/12/2026):
  `scripts/so_dgn_khong_microstation.py` + `tests/test_dgn_khong_microstation.py`
  chuyển định danh/comment/docstring nội bộ sang tiếng Anh
  (`compare_raw`/`_segment_key`/`_text_key`/`_polygon_area`/`_load_saved_raw`,
  `reference`/`candidate`/`tolerance`); chỗ gọi duy nhất là test cập nhật cùng
  lúc. Không đổi tên file, cờ CLI (`--cach-microstation`/`--sai-so`/`--raw-dir`/
  `--json`, metavar `duong_dan` giữ qua `metavar=`), chuỗi in ra, `--help`
  (giống hệt từng byte trước/sau), khóa JSON báo cáo (`khop`/`doan`/`texts`/
  `dien_tich_shape`/`meta_cadkit`/`so`/`loi`), khóa schema raw dùng chung với
  `ban_do` hay tên nhập từ `ban_do` (`doc_dgn`/`LoiCadkit`/`doc_cadkit` — chờ
  đợt riêng của mô-đun đó). Không thêm/bỏ test, README giữ 5293 test.

- Bản tối cho token trạng thái lưới / ảnh (#1047, 21/12/2026): token màu trạng
  thái của lưới sửa (LuoiHoSo, nhap_don, EditableGrid) và panel văn bản ảnh
  (ImageViewer) trước đây chỉ khai giá trị sáng nên ở chế độ tối nền ô vẫn
  sáng trong khi chữ đã sáng; nay khai bản tối ở khối `.dark` của
  `ui/web/src/assets/main.css` (nền trầm cùng họ màu — vàng đã sửa/tô, cam
  lệch/cảnh báo, xanh dương chọn/rê, xanh lá vừa chép, chàm chip cột ẩn —
  giữ nguyên ý nghĩa màu trạng thái), panel văn bản ImageViewer hết literal
  sáng cứng sang token `--gtdd-anh-*-van-ban`. Token trên thanh ảnh luôn tối
  và vệt/khung trên ảnh giữ một giá trị. Thêm 3 test Vue tương phản/token
  (`mau-toi-luoi-anh-1047`); không thêm test Python, README giữ 5293 test.

- UI token bóng/thời lượng/chạm + focus-visible (#1049 phần còn lại, 21/12/2026):
  thêm token `--gtdd-bong-keo`/`--gtdd-bong-nut-keo`/`--gtdd-bong-cot-duoi`
  (giá trị chép nguyên trạng bóng kéo so sánh + cột phải màn hẹp ở
  `ban-do.css`), `--gtdd-thoi-luong-nhanh` 150 ms (chuyển tiếp rê chuột thanh
  bên / nút tròn bản đồ), `--gtdd-thoi-luong-nhan` 2,4 s (nháy nền câu hướng
  dẫn) và `--gtdd-cham-toi-thieu` 40 px. `main.css` thêm vòng
  `:focus-visible` toàn cục cho phần tử dựng tay (trong `@layer base`, độ ưu
  tiên thấp để vòng riêng của Nuxt UI/lưới sửa vẫn thắng) và khối
  `pointer: coarse` nâng nút/ô nhập/ô chọn lên cao tối thiểu 40 px (trừ ô
  đánh dấu/chọn một/chọn tệp/ẩn); ô tìm bản đồ vẽ vòng tiêu điểm quanh khung
  (`:focus-within`), nút mắt lớp bản đồ khi chạm 36 → 40 px. Thanh bên và câu
  hướng dẫn bỏ literal bo góc 6/8 px sang token. Không đụng màu sắc (#1047),
  chuỗi i18n (#1046) hay Python (#1045); bảng 15 dòng giữ nguyên. Test Vue
  `ui-token` thêm 4 test khóa token/focus/touch (Vitest không đếm vào số test
  README, giữ 5293).

- CI giảm tải máy chính (20/12/2026, kho mở public): Kiểm nhanh/pytest/Rust sang
  `windows-latest`, Vue/Kiểm phụ thuộc/Dựng dist sang `ubuntu-latest` của GitHub
  (miễn phí kho public, cache pip/npm/cargo); pytest tự bật PostgreSQL trên máy
  CI tạo CSDL thử `banin_thu_ci`. Máy chạy riêng `may-chinh` chỉ còn việc Excel
  COM thật trong `kiem.yml`. Không thêm/bỏ test. Kiểm tổng #737 đỏ 10 test trên
  máy hosted, truy vết từng test (không phải WinError 10054 như issue flake
  #1192 đoán): sửa symlink thư mục trên Windows (`_dat_lien_ket` rename đè bị
  WinError 5), giờ lần chia Rust ghim +07 như Python `GIO_VN` thay vì giờ máy
  UTC, múi giờ phiên CSDL của Rust đọc múi ghim ở mức database
  (`pg_db_role_setting`) trước `log_timezone` của cụm, và kỳ vọng
  `Cache-Control: private, no-store` của Excel nhật ký. Ba test còn lại
  (cấu hình, chuỗi ghi, kiểm chéo quản trị) xanh khi chạy riêng đúng 10 test
  trên `windows-latest`. Kiểm tổng #738 (head `4e3d9ef`) vẫn đỏ, danh sách
  trong #1192 bị trần 10 của workflow flake cắt (nay trần 50 + ghi tổng số):
  truy vết thật gồm 4 test tĩnh đỏ chắc chắn — `test_nhat_ky_du` (tuyến POST
  VBDLIS `tien-do` chưa ghi nhật ký, nay ghi một dòng tóm tắt đợt/số đếm),
  `test_cach_ly_may_chay` (kỳ vọng cũ còn đòi `pip-audit-venv` dạng Windows),
  `test_trien_khai_rust` (kỳ vọng cũ `rust.yml` còn self-hosted),
  `test_dem_tuyen` (đã hết sau khi gộp main `e5a7512`) — và các test HTTP/DB
  đỏ lẻ khác nhau mỗi lượt khớp WinError 10054: `windows-latest` kho public
  chỉ 4 vCPU/16 GB mà pytest chạy `-n 4`, mỗi tiến trình bật tới 4 máy chủ
  thử + cửa Rust, quá tải CPU; hạ mặc định `PYTEST_WORKERS` 4 → 2 (Kiểm tổng
  và Kiểm nhanh, biến kho đặt 4 thì phải hạ/xóa biến). Không thêm/bỏ test,
  README 5293 test sau khi cập nhật main `24b428f` (#1200). Walter đã chốt chạy lại Kiểm tổng trên head cập nhật này, xanh thì gộp.
  Kiểm tổng #739 (head `f4aff4b`) đỏ 4 test, truy vết: `test_moi_viec_trong_ma_deu_co_ten`
  (đối tượng nhật ký mới `vbdlis_tien_do` chưa có tên tiếng Việt trong `TEN_DOI_TUONG`),
  `test_doc_lich_su_do_trigger_ghi` (`ten_count=` sai tên trường `DiaBan.ten_tinh`, sót của
  đợt đổi tên tiếng Anh), `test_so_trang_pdfium_tien_trinh_con_bang_python` (venv CI nằm
  ngoài PATH/`.venv` nên bản Rust không tìm thấy `pdfium.dll` — test chỉ rõ
  `BANIN_PYTHON=sys.executable` như các test Rust khác), `test_token_va_thu_muc_khong_dung_duoc_van_khoi_dong`
  (xanh khi chạy riêng trên `windows-latest`, đỏ trong cả bộ `-n 2`: test nay chỉ xét
  cảnh báo/khối nhật ký mang đường `tmp_path` của chính nó, luồng nền của test trước ghi
  khối cấu hình vào `caplog` không còn làm đỏ). Bước pytest của `kiem.yml` tee log +
  annotation traceback test đỏ (đọc qua API công khai, khỏi dựng workflow tạm truy vết).
  Không thêm/bỏ test, README giữ 5293.
- DoS đường tệp — stream thân lớn (#1029, 20/12/2026): 4 tuyến thân thô Python
  còn gom cả thân vào RAM (`PUT nhap/tep/{sha256}` 300 MB, `PUT dia-ban/{id}/tep/{sha256}`
  60 MB, `PUT tep-excel` 60 MB, `PUT chia-gop/nap` 30 MB) nay ghi theo khúc ra
  tệp tạm qua `tai_len.than_tam` (đếm byte thực giữa chừng kể cả chunked, băm
  trong lúc nhận, vượt trần tuyến → 413 ngay, tệp tạm luôn xóa kể cả ngắt giữa
  chừng; trần đồng thời `SO_THAN_LON` của bao_mat giữ nguyên), vào kho theo
  khúc `tai_len.cac_khuc`; bảng chia-gộp đọc thẳng từ tệp tạm `.xlsx`
  (`chia_gop.doc_bang_tra_ve` nhận đường dẫn). Mục ZIP hồ sơ quét
  (`ho_so_quet.giai_nen_zip`) chép theo khúc ra tệp tạm + đếm byte thực thay
  đọc trọn mục ≤ 60 MB vào RAM. Bản Rust tương ứng: `tep-excel` nhận thân theo
  khúc ra tệp tạm (trước `to_bytes` cả 60 MB), mục ZIP hồ sơ quét chép theo
  khúc + đếm byte thực (trước `read_to_end` cả mục; giải nén thật vượt trần nay
  bỏ mục vào `bo_qua` như Python thay lỗi 500), kho tệp thêm `nhan_tu_tep` chép
  theo khúc 1 MiB. Trần ZIP ingest 4 GB/5.000 mục/200× và trần thân theo tuyến
  giữ nguyên — hạ trần vẫn cần số đo gói/payload thật (issue giữ mở phần đó).
  Thêm 3 test biên (than_tam đúng trần/vượt trần/ngắt + dọn tệp tạm, mục ZIP
  vượt trần thực bị bỏ, khóa hai bản không gom thân vào RAM), README
  5290 → 5293 test.

- Tên file CSV VBDLIS theo quy ước (#1041, 20/12/2026): CSV đối chiếu
  tiến độ `GET /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat` (#1080) đổi tên
  file tải về từ `vbdlis-tien-do-<đợt>[-<trạng thái>].csv` thành
  `vbdlis-tien-do-<đợt>[-<trạng thái>]_<yyyy-mm-dd>_<HHmm>.csv` (giờ Việt
  Nam) theo quy ước file máy đọc `docs/quy-uoc-ten-file.md`, tránh lẫn bản
  cũ trong thư mục Downloads; test khóa mẫu tên bằng regex (không thêm
  test, README giữ 5290). Rà soát các file VBDLIS còn lại: bộ file đợt của
  exporter (`du-lieu-<đợt>-Phan-k.csv`/`danh-sach-<đợt>.csv`/
  `khong-xuat-<đợt>.csv`) giữ nguyên vì là tên hợp đồng với skill/tool nạp
  trong thư mục đợt riêng, zip extension/skill đã mang version, file
  extension tự tải đã có dấu ngày/giờ cuối tên — ghi rõ trong
  `docs/quy-uoc-ten-file.md`. Không đổi nội dung CSV/quyền/tuyến, không
  sửa migration, chưa có bản Rust/không bật route Rust production.
- VBDLIS CSV đối chiếu tiến độ (#1080, 20/12/2026): thêm tuyến Python
  `GET /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat?dot=…&trang_thai=…` (quyền
  xem địa bàn như GET `tien-do`, lọc đợt/trạng thái chua|tn|xong|hoan, xếp
  theo số TB) xuất CSV đúng cột trắng
  `dia_ban_id,dot,tb,so_bien_nhan,trang_thai,gio_tiep_nhan,gio_nhap_don,gio_chuyen_ld,gio_tra,cap_nhat_luc,nguon`
  — không tên/CCCD/địa chỉ/`ly_do_tam_hoan`/`can_xem`. UTF-8 BOM + CRLF qua
  `viet_csv` dùng chung của exporter VBDLIS (quote ô dấu phẩy/nháy/xuống
  dòng, trung hòa ô công thức), `Cache-Control: private, no-store`, tên
  file `vbdlis-tien-do-<đợt>[-<trạng thái>]_<yyyy-mm-dd>_<HHmm>.csv`
  (hậu tố ngày ISO bổ sung ở lát #1041 ngay trên); mã đợt/trạng thái lạ →
  422, đợt trống → file chỉ có tiêu đề. Không sửa migration 0001–0011,
  chưa có bản Rust/không bật route Rust production (bảng số tuyến
  `docs/may-chu-trung-tam.md`: Python 293 → 294, chưa có bản Rust 5 → 6;
  `tests/test_dem_tuyen.py` bổ sung cả 3 tuyến VBDLIS vào kỳ vọng
  Python-only — 2 tuyến `tien-do` của lát trước còn thiếu ở đó).
  Thêm 3 test biên (lọc/thứ tự/đợt trống, quyền xem + 401/403/404/422,
  escape dữ liệu bẩn trong CSDL + không lộ trường cấm), README 5287 → 5290
  test.
- Hậu kiểm nhầm số thửa #1115 — xuất checklist CSV đọc lại .dgn (20/12/2026):
  `day_len --kiem-nham-so-thua --xuat-csv <file>` ghi thêm checklist dry-run ra
  CSV (`ban_do.checklist_nham_so_thua_csv`, ghi đè/tạo thư mục cha, utf-8-sig +
  CRLF mở Excel Windows) để máy quản trị lọc theo tờ mà đọc lại `.dgn` theo danh
  sách — cột địa bàn/bộ/tờ hiện/tờ trong bộ/nguồn `.dgn`/loại cảnh báo/thửa
  đang gán/số khớp phân loại/mã tờ-thửa hai phía/diện tích đối chiếu/số mẫu
  gộp/cảnh báo/lỗi tờ/hành động đọc lại + hai cột trống điền tay; dòng trùng
  hệt gộp một dòng (Số mẫu gộp đếm đủ), thứ tự ổn định theo tờ/bộ/thửa, tờ
  mang lỗi không mẫu vẫn một dòng đọc lại toàn bộ, chỗ không đối chiếu được
  cũng một dòng, sạch chỉ còn tiêu đề; mã thoát vẫn theo dry-run (còn mẫu 1,
  sạch 0, không ghi được file 1), `--xuat-csv` đứng một mình thì báo lỗi không
  đẩy gì. Không đổi logic hậu kiểm; CSV chỉ bản Python vì dry-run
  `--kiem-nham-so-thua` vốn nhường Python (bản Rust `day-len` mã 75) — tiêu chí
  hai bản vẫn khóa parity như trước. Lệnh máy quản trị + cột CSV ở
  `docs/kiem-nham-so-thua-1115.md`. Thêm 3 test (2 test biên CSV: escaping/trung hòa công thức, rỗng,
  trùng gộp, thứ tự ổn định, ghi file/mã thoát; 1 ca tham số khóa bản Rust
  nhường `--kiem-nham-so-thua --xuat-csv` cho Python), README 5284 → 5287 test. Chưa deploy, chưa đọc lại .dgn thật — vẫn cần máy quản trị.
- TDP dry-run đối chiếu lệch Chi tiết ↔ sheet phụ (#1079, 20/12/2026): thêm
  `scripts/doi_chieu_lech_tdp.py` (lõi `trung_tam/doi_chieu_lech_tdp.py`, chỉ đọc
  .xlsx — không ghi CSDL/sheet/Drive, không tự sửa ô nào) so Trạng thái / Ghi chú /
  In lại / Thông tin chủ giữa Chi tiết và Đất ở / Đất NN (Đất khác nếu có) theo khóa
  tờ_thửa, cột dò theo tiêu đề, ô công thức/ArrayFormula so bằng giá trị đã lưu.
  Đáp ứng dạng lệch sau khi Mỏ Thổ đổi C/O/P sang giá trị cố định 20/12/2026 (báo cáo
  ngày thấy 60 ô: Trạng thái 26, In lại 11, Ghi chú 5, chủ tĩnh 18): báo cáo phân loại
  theo cột + sheet nguồn, xuất CSV/JSON, che giá trị khi chia sẻ, mã thoát 0 không
  lệch / 1 có lệch hoặc lỗi cấu trúc / 2 không đọc được file. Dòng hỏng khóa, mã trùng,
  thửa thiếu/thừa báo lỗi cấu trúc và loại khỏi phần so, không crash; cảnh báo riêng
  chủ tĩnh lẫn giữa công thức Quy chủ và ô công thức chưa có giá trị lưu. Hướng dẫn
  `docs/doi-chieu-lech-tdp.md`. Thêm 6 test fixture tổng hợp, README 5278 → 5284 test.
  Chưa chạy trên file Mỏ Thổ thật — chờ bản tải tươi từ Drive đối chiếu số 60 ô.
- TDP Thiết Sơn sẵn sàng import an toàn (#1079, 20/12/2026): thêm kiểm tra khô
  `scripts/kiem_tra_sheet_tdp.py` (lõi `trung_tam/kiem_tra_sheet_tdp.py`, chỉ đọc
  .xlsx — không ghi CSDL/sheet/Drive, báo cáo chỉ mã tờ-thửa + số đếm) kiểm khuôn
  sheet TDP, mã trùng, Chi tiết ↔ sheet nguồn, ô lookup gõ trực tiếp, danh mục
  trạng thái/in lại, tổng + từng tờ theo kỳ vọng, ánh xạ Drive. Chạy trên file
  Thiết Sơn chuẩn hoá tại máy (227 thửa tờ 328–331): chưa đạt — Chi tiết thiếu
  `329_3` (226/227), 7 thửa lệch Thông tin chủ Chi tiết ↔ Đất NN, Danh mục thiếu
  `đất đấu thầu`; cảnh báo filter thừa tới Q1074, 122 chủ trống, chưa ánh xạ
  Drive (không đoán file TDP khác). Checklist sửa file → kiểm lại → đối chiếu
  CSDL chống import trùng → sao lưu → import một giao dịch → hậu kiểm ở
  `docs/nhap-tdp-thiet-son.md`; chưa import thật, chưa thêm ánh xạ Drive. Thêm
  5 test, README 5272 → 5277 test (sau khi gộp main 69fbf04).
- Hậu kiểm nhầm số thửa #1115 — dry-run/checklist đọc lại .dgn (20/12/2026):
  `day_len --kiem-nham-so-thua` chỉ đọc tờ bản đồ + Bước 1 + quy đổi tờ của máy
  quản trị (`ban_do.kiem_nham_so_thua_may`, đúng lớp chính/tiêu chí
  `canh_bao_nham_so_thua` máy chủ), không cần `--may-chu`/phiên, không đẩy,
  không sửa CSDL; in checklist theo tờ kèm nguồn `.dgn` + tờ lớp chính mang
  `loi` (kiểu Bích Động tờ 100), còn mẫu/tờ lỗi mã thoát 1, sạch 0. Bản Rust
  `day-len` nhường cờ này cho Python như `--keo-ra-soat`. Checklist 48 mẫu
  Việt Yên trên 21 tờ + Bích Động tờ 100 (183/194 đa giác cùng số 19) ở
  `docs/kiem-nham-so-thua-1115.md`. Test biên ngưỡng (đúng 1 m² / đúng 1 % /
  quá ngưỡng), nhãn "0", dạng số chữ/float/bool, hai `so_khac` cùng khớp,
  diện tích chữ kiểu Việt, số tờ 0 đầu/`.0` khóa parity Python/Rust. Thêm 2
  test, README 5270 → 5272 test. Chưa deploy, chưa đọc lại .dgn thật — phần
  đó cần máy quản trị/Walter theo checklist.

- Bản đồ xứ đồng tờ rộng/TV/cả xã (#1079, 20/12/2026): `GET ban-do/nhieu-to`
  trả nhãn xứ đồng gọn (tên + tâm, bỏ ranh) cho mọi tờ ở cả Python và Rust —
  bật "Hiện xứ đồng" ở phạm vi Cả xã/thôn/bộ nay mọi tờ đều có nhãn (trước chỉ
  tờ đang mở). Nhãn chồng nhau ở tờ rộng/nhìn xa/TV (chữ 22 px) chỉ giữ nhãn
  đầu theo px màn hình (`locNhanXuDong`, tránh cả nhãn "Tờ N"), phóng gần
  hiện lại đủ, ranh vùng tờ đang mở vẫn vẽ đủ; in tờ kèm nhãn + ranh xứ đồng
  khi đang bật (trước bản in thiếu hẳn), lọc chồng theo khổ giấy. Thêm 1 test
  Python + test UI, README 5270 → 5271 test. Phần còn của #1079 cần máy thật
  (`.dgn` Minh Đức 97, 101–106, level xứ đồng thật, quy chủ) giữ nguyên gate.
- CodeQL đợt 3 (20/12/2026, 7 alert còn lại sau dismiss 50 false positive):
  trình gọi Google Rust từ chối gửi cleartext ngoài máy giả test
  127.0.0.1/localhost (cả `gui`/`gui_tep`, thêm 1 test Rust); `van_hanh.py`
  ghi tường minh `verify=True`/`CERT_REQUIRED`+`check_hostname` cho
  health-check/chứng thư; `ImportLibrary.cs` thêm guard Zip Slip
  `Path.GetFullPath` nằm ngay trong thư mục giải nén. Còn lại là false
  positive đã ghi chứng minh tại chỗ: DOMParser `application/xml` đọc xlsx
  chỉ lấy textContent, câu lỗi báo cáo ngày đã cắt/không stack cho người có
  quyền xem, prototype-pollution `dem-sua.ts` đã sửa ở đợt 2 chờ scan đóng.
  Không thêm/bỏ test Python, README giữ 5270 test (sau #1182/#1186).
- VBDLIS Cẩm Lý Giai đoạn 4 phần server (20/12/2026): bảng `vbdlis_tien_do`
  (migration sqlx `0011`, khóa địa bàn + đợt + số TB) + tuyến Python
  `POST`/`GET /api/v1/dia-ban/{id}/vbdlis/tien-do` (quyền sửa/xem theo địa
  bàn, tối đa 500 TB/lần, chỉ đè khi `cap_nhat_luc` mới hơn). Chỉ số TB / số
  biên nhận / trạng thái / giờ từng bước — trường lạ (tên, CCCD, lý do tự do)
  bị chặn 422, bảng không có cột dữ liệu cá nhân. Chưa có tuyến Rust, chưa
  deploy; extension tự đẩy + trang web xem tiến độ còn chờ chốt xác thực máy
  thợ (Giai đoạn 3). Thêm 5 test, README 5265 → 5270 test (sau khi gộp main c677638).
  Sửa đỏ Kiểm nhanh #323 (20/12/2026): bảng số tuyến mục 10
  `docs/may-chu-trung-tam.md` cập nhật theo `scripts/dem_tuyen.py` — Python
  291 → 293 tuyến, tuyến Python chưa có bản Rust 3 → 5 (hai tuyến VBDLIS
  mới; Rust giữ 85 đọc / 178 ghi / 25 tệp); migration `0011` đặt tên index
  `ix_vbdlis_tien_do_dia_ban_id_dot_trang_thai` và khóa ngoại
  `fk_vbdlis_tien_do_dia_ban_id_dia_ban` đúng quy ước đặt tên SQLAlchemy
  (giữ `ON DELETE CASCADE`).

- Bản đồ/DGN không MicroStation (thử nghiệm, 20/12/2026): backend `cadkit`
  (`scripts/ban_do/doc_dgn_cadkit.py`, gói `pycadkit==0.5.8` cài riêng, chưa vào
  requirements vì metadata giấy phép PyPI trống) đọc DGN V7/V8 ra đúng schema raw,
  giữ level/shape/text node/complex và gốc text `dgn.origin`, đếm kiểu bị bỏ qua.
  `scripts/so_dgn_khong_microstation.py` đối chiếu với raw MicroStation đã lưu hoặc
  đọc MicroStation trực tiếp theo level/số đoạn/nhãn/diện tích shape, sai số mặc định
  1e-6 m. Chưa đổi mặc định, chưa gỡ MicroStation: cần đối chiếu DGN thật (48 mẫu
  #1115, Bích Động tờ 100, Minh Đức, file tổng) trước. Thêm 3 test, README
  5262 → 5265 test (sau khi gộp main 78aae13).

- Rà soát tên file xuất/tải (20/12/2026): Excel nhật ký quản trị đổi
  `dd-mm-yyyy` → ngày ISO `yyyy-mm-dd` (Python + Rust, test khóa mẫu tên);
  CSV tải từ bảng web thêm ngày giờ ISO cuối tên. Tên lưu trữ cố định
  (`BAO_CAO_CONG_VIEC.xlsx`, `ra_soat.xlsx`) và tên báo cáo OCR đọc ngược
  ngày giữ nguyên, ghi rõ trong `docs/quy-uoc-ten-file.md`. Không thêm/bỏ
  test, README giữ 5262 test.

- CodeQL đợt 2 (20/12/2026): `dem-sua.ts` từ chối khóa dòng/cột
  `__proto__`/`constructor`/`prototype` (prototype pollution từ dữ liệu sổ),
  `so_theo_doi.vue` giữ đệm theo sheet trong object không prototype (sheet
  tên `__proto__` vẫn là khóa riêng). Thêm 1 test Vue; README giữ 5262 test
  Python.
- CodeQL đợt 1 (20/12/2026, repo vừa public, 56 alert mở): sửa thật ReDoS đa
  thức — `EMAIL` (bao_cao_drive, 3 tuyến chia sẻ Sheet) và `NEN` (ban-app)
  chuyển lượng từ possessive, nghĩa nhận/từ chối giữ nguyên; `doc_ban`/
  `doc_goi` từ chối symlink bộ cài/gói trỏ ra ngoài thư mục phát hành,
  `doc_bo` từ chối tên bản kê không nằm ngay trong thư mục bộ. Phần còn lại
  của 56 alert là test/script hoặc đã có guard (regex fullmatch, resolve +
  is_relative_to, chmod tệp thực thi/marker, health-check 127.0.0.1) — triage
  để dismiss false positive có lý do, không sửa code. Thêm 2 test, README
  5260 → 5262 test.
- Sửa đỏ Kiểm nhanh #324 (20/12/2026): `docs/bang-viec.md` ghi rõ "3 test đỏ
  lúc đó" của #1180/Kiểm tổng #736, khớp
  `test_so_test_cu_trong_docs_ghi_ro_la_luc_do` (số test cũ trong tài liệu
  phải kèm ngày hoặc chữ "lúc đó" cùng dòng). Không thêm/bỏ test, README giữ
  5260 test.
- Bản đồ/TDP ca biên (#1079/#1115, 20/12/2026): test guard khung bao ở ngưỡng
  5 km hai bản Python/Rust (đúng 5.000 m giữ, 5.001 m bỏ khi còn level khác,
  chỉ cao > 5 km cũng bỏ, mọi level đều khổng lồ thì giữ nguyên + hậu kiểm
  đặt `loi`); hậu kiểm nhầm số thửa: diện tích nhãn không hợp lệ (0) đối
  chiếu `dien_tich_tinh`, nhãn hợp lệ thì nhãn thắng diện tích tính.
  `docs/bang-viec.md` cập nhật trạng thái theo `main` `c97d38f` (#1177–#1181
  và #1183 bảo mật gói cập nhật đã gộp, chưa deploy — VPS `879f054a5`, Kiểm
  tổng gần nhất #736 đỏ trên `e768239`, chưa có Kiểm tổng trên `main` hiện
  tại). Thêm 1 test, README 5259 → 5260 test.
- Bảo mật gói cập nhật (#1029/#1034, 20/12/2026): rà các đường tải/giải nén còn
  lại — header `private, no-store`/`nosniff` đã đủ ở mọi tuyến tệp có đăng nhập
  hai bản (bộ cài app công khai có chữ ký, tên tệp theo bản, giữ nguyên không
  gắn). Chỗ hở thật còn lại ở gói mã: `tach_goi` (Python `trung_tam/goi_ma.py`
  + Rust `phat_hanh_goi/tach.rs`) từ chối mục symlink và tên trùng không phân
  biệt hoa/thường (kể cả lặp nguyên văn) trước khi ghi tệp tách nào, bản kê
  `bin/SHA256.txt` từ chối tên nhị phân trùng khác hoa/thường; phía nhận
  `thay_bin` (Rust `tho`) từ chối mục symlink, tên trùng khác hoa/thường và
  bản kê trùng tên khác hoa/thường trước khi đụng `bin/`. Thêm 4 test,
  README 5255 → 5259 test.
- Bảo mật phụ thuộc: xử lý 12 Dependabot alerts. `zip` 8.6.0 (10 alerts) trong
  hai crate thử nghiệm `rust/thu-nghiem/mau-word`/`mau-excel` bị kéo qua
  docx-rs 0.4.22/umya-spreadsheet 3.1.1 — docx-rs ghim rev master đã lên
  zip 9.0.5, umya-spreadsheet lên 4.0.0-beta.1, zip trực tiếp 9.8→9.10, cả hai
  lockfile chỉ còn zip 9.10.0. `glib` 0.18.5 ở vỏ app: tauri 2.12.5→2.13.1
  (gtk 0.19/glib 0.22.11), tauri-build 2.8.1, plugin dialog 2.9.0,
  @tauri-apps/api 2.13.0/cli 2.13.1. `esbuild` 0.27.7 ở vo_app: vite
  8.3.7→8.4.2 + overrides esbuild ^0.28.2 (lock 0.28.2).
- Bảo mật/đặt tên còn lại (#1029/#1034/#1045/#1077/#1081, 20/12/2026): gói vùng
  tạm máy thợ (`trung_tam/tho.py` + Rust `tho/viec.rs`) từ chối mục symlink và
  tên trùng không phân biệt hoa/thường trước khi ghi tệp nào, như
  `ingest.check_zip`; xuất nhật ký quản trị xlsx gắn
  `Cache-Control: private, no-store` ở cả Python/Rust như báo cáo tải về.
  Cổng kiểm khô PC-8/CN-8 (#1077) báo `chua_dat` khi không thấy hằng cờ ở một
  bản thay vì kết luận cờ đang tắt. Tên tiếng Anh đợt 3 (#1045):
  `scripts/ty_le_sua.py` + test chuyển định danh/comment nội bộ sang tiếng Anh
  (`EditCounter`/`count_edits`/`render_table`, khóa đếm
  `filled`/`edited`/`added`/`case_only`), giữ nguyên tên file, `--help`, bảng
  in ra, giá trị CSDL (`them`/`sua`/`xoa`, nguồn, trạng thái) và kết nối chỉ
  đọc. KT-11 (#1081): bảng việc ghi rõ `nhap.rs` đã tách hồ sơ quét 19/12/2026,
  còn `quan_tri_dia_ban.rs`/`ban_do.rs`/`tien_do.rs` chỉ tách khi đụng tới.
  Thêm 2 test, README 5252 → 5254 test (sau #1180).
- Bản đồ/TDP (#1079, #1115, #1072, phần code): exporter Rust bổ sung guard bỏ level
  khung bao > 5 km nghi quy hoạch/toàn xã như bản Python (tờ 167; trước bản Rust chỉ
  có hậu kiểm `loi` nên tự chọn level vẫn dựng tờ khổng lồ) + ca tờ 167 vào bộ parity
  `test_ban_do_rust.py`; hậu kiểm nhầm số thửa sau import đối chiếu thêm
  `dien_tich_tinh` khi đa giác không có diện tích nhãn (hai bản Python/Rust); cổng khô
  deploy `--chi 1072` từ chối mã commit khai không phải hex 7–40 ký tự (mã quá ngắn
  khớp tiền tố oan). Phần còn cần máy thật/Walter giữ nguyên: `.dgn` Minh Đức
  97, 101–106 + xứ đồng + quy chủ (#1079), đọc lại `.dgn` 48 mẫu gán sai + Bích Động
  tờ 100 rồi `day_len` (#1115), Kiểm tổng xanh đúng commit + chốt deploy + kiểm mắt
  sau deploy + thử D2 một chủ (#1072).
- Kiểm: sửa 3 FAILED Kiểm tổng #736 trên main `e768239` (5225 passed/3 failed).
  `test_a7_ghi_da_gop_ghi_gio_gop`: `_chuan` chưa chuẩn hóa giờ dạng hiện
  `dd/mm/yyyy HH:MM` của `luc`/`gop`/`da_gop` nên hai lượt py/rs qua ranh giới
  phút là lệch — nay chuẩn hóa cả dạng này (vẫn phân biệt `''` chưa gộp).
  `test_xem_giay_to_ghi_nhat_ky_nhu_python`: GET thử lại tối đa 3 lượt khi
  `httpx.ReadError` WinError 10054 (kết nối pool bị đóng giữa chừng; GET
  idempotent, nhật ký gộp theo giờ nên không trùng dòng). README số test
  5248 → 5252 (collect thật 5250 ở #736 + 2 test hồi quy mới cho hai sửa trên).
- VBDLIS Giai đoạn 5 (đóng gói, issue #1080): `scripts/dong_goi.py` trong
  `tools/vbdlis-dien-nhanh/` kiểm tra manifest MV3/PANEL_VERSION/host duy nhất
  `bgi.mplis.gov.vn`, quét file dữ liệu thật + chuỗi giống CCCD/số biên nhận
  cụ thể, đóng gói tất định zip extension + skill kèm version và `.sha256`;
  CI `vbdlis.yml` chạy test node + python đóng gói, tag `vbdlis-v<version>`
  khớp manifest mới tạo GitHub Release. Chưa đẩy tag, chưa deploy, extension
  vẫn không gọi backend/API.

- Bảo mật phụ thuộc: bump cookie 0.18.2→0.18.4 (vo_app/src-tauri) và cross-spawn 7.0.6→7.1.2 (vo_app) thay PR Dependabot #1172/#1173 conflict sau rewrite lịch sử; Kiểm nhanh ánh xạ lockfile vo_app tới kiểm phụ thuộc + vitest.
- Cấu trúc: gộp `mau/` (3 file ví dụ VBDLIS Cẩm Lý) vào `data/templates/vbdlis/`,
  sửa đường dẫn trong docs và thêm ngoại lệ `.gitignore` cho thư mục con này.
- Kiểm: sửa gốc 4 FAILED subset #734.
  `test_don_anh_xoa_tep_duoi_khoa_theo_sha`: test ghép `classid`/`objid` của `pg_locks`
  trong SQL thành bigint có dấu rồi so với số khóa không dấu — `khoa_chung.so` âm thì
  không bao giờ khớp, dù `pg_stat_activity` thấy luồng cửa đang chờ advisory lock;
  nay ghép hai nửa 32-bit ở Python (và `_cho_khoa_tep` của `test_nen_hang_viec` so từng
  nửa, cùng mẫu lỗi tiềm ẩn). `test_rust_trung_python[0]`/`[1]`/`[6]`: tiến trình con
  Excel COM đọc JSON stdin theo locale Windows (không thừa hưởng `-X utf8` của pytest
  cha) làm mojibake tên sheet tiếng Việt → `Worksheets(tên)` `DISP_E_BADINDEX` tất
  định, thử lại không cứu được; nay cha gửi JSON ASCII thuần + spawn `-X utf8`, con tự
  giải mã `stdin.buffer` UTF-8, lỗi COM còn lại in danh sách sheet thật. Thêm 1 test
  đơn vị cho đường đọc yêu cầu này, README 5247 → 5248 test.

- Chuẩn bị mở public: thêm LICENSE Apache-2.0 (chờ Walter chốt loại trước khi gộp) và workflow Gán nhãn PR (pull_request_target) bỏ PAT, chỉ dùng GITHUB_TOKEN.

- Tài liệu: tách `CHANGELOG.md` (518 dòng / 52.044 byte, quá ngưỡng 500 dòng / 50 KB)
  theo quy tắc đã ghi ở đầu file — giữ `Unreleased` + Đợt 19 ở file chính, Đợt 1–18
  chuyển nguyên văn sang `docs/changelog/2026.md`, mục lục liên kết ở cuối file chính;
  `docs/bang-viec.md` cập nhật trạng thái tới `main` `4192b86` (#1169 gộp 00:03
  20/12/2026, subset Kiểm #734 đang chạy, chưa deploy — VPS vẫn `879f054a5`).

- Kiểm: sửa 5 FAILED subset #733 trên main 99a4af1 (3 passed/5 failed).
  `test_chuoi_nhap_trung_ban_python`: kỳ vọng `to_them` cập nhật hậu kiểm #1115 —
  cả hai bản luôn trả `canh_bao_nham_so_thua` (rỗng `{'so': 0, 'ds': []}` khi không
  nhầm), test cũ chưa theo. `test_rust_trung_python[0]`/`[1]`/`[6]`: tiến trình con
  Excel COM thử lại DISP_E_EXCEPTION khi mã trong là DISP_E_BADINDEX (Worksheets chưa
  nạp xong lúc Excel vừa khởi động lại), lỗi COM thật khác vẫn ném ngay.
  `test_don_anh_xoa_tep_duoi_khoa_theo_sha`: Rust `xoa_tep_neu_bo` thử lại cả giao
  dịch tối đa 3 lượt giãn 1/3 giây khi lỗi CSDL thoáng qua (trước lỗi bị nuốt ở chỗ
  gọi, tệp còn trên đĩa dù trả lời 200); test chờ xóa tệp tối đa 30 giây và in trạng
  thái từng sha khi đỏ. README giữ 5247 test.

- Kiểm: sửa nốt 4 FAILED còn lại của Kiểm tổng #731 (log cuối 8 FAILED, huỷ ở 63%).
  `test_a5_nap_them_bang_vao_token_cu` (qua `_so_hai_ban`) và
  `test_chuoi_nhap_trung_ban_python` lệch py/rs thì chạy lại cả cặp một lần từ dữ
  liệu gieo mới — flake theo thời gian/trạng thái máy (ranh giới phút/giờ, layout
  heap, Excel COM kẹt sinh `excel_com_ket`/`chi_tiet` không có nguyên văn trong repo)
  tự hết; lệch parity thật lặp lại và assert in khóa/bước lệch. Phần
  `test_rust_trung_python[1]`/`[6]` dùng chung Excel COM thử lại 3 lần giãn 5/15/30
  giây đã gộp ở #1167. README giữ 5247 test.

- Kiểm: subset + sửa test đỏ Kiểm tổng #731 (huỷ giữa chừng theo chốt Walter 23:23
  19/12/2026, đã thấy 4 FAILED ở 60%). `kiem.yml` thêm input `duong_dan_test`:
  điền nodeid cách nhau khoảng trắng thì chỉ chạy subset đó trên runner may-chinh
  (bỏ Vue/phụ thuộc/so ngẫu nhiên, `scripts/ci/chay_subset.py` từ chối ký tự shell);
  để trống vẫn Kiểm tổng đầy đủ — cổng xanh duy nhất trước deploy.
  `test_xem_giay_to_ghi_nhat_ky_nhu_python` chạy lại cặp py/rs một lần nếu qua ranh
  giới giờ (nhật ký gộp theo giờ). `test_chu_thon_theo_cap_trung_python` so tập hợp
  nhóm thôn thay thứ tự (không ORDER BY). `test_don_anh_xoa_tep_duoi_khoa_theo_sha`
  nhận cả hai dạng khóa advisory trong `pg_locks` và in `pg_stat_activity` khi đỏ.
  Excel COM thử lại 3 lần giãn 5/15/30 giây (phần [0] vẫn đỏ sau 3 lượt ở #731).
  README 5245 → 5247 test.

- Kiểm: sửa flake Kiểm tổng #730 (8 failed / 1 error trên main `ef03935`). Excel COM thật
  (`ca_kiem_cheo_b5.excel`) thử lại tối đa 2 lần nữa, giãn cách 5/15 giây, khôi phục file mỗi
  lượt, cả khi tiến trình con lỗi lẫn quá hạn đã giết cây; tiến trình con thử lại thêm mã COM
  `CO_E_CLASSSTRING` (0x800401F3) và `CO_E_SERVER_EXEC_FAILURE` (0x80080005). Hai test khóa
  tệp theo sha (`test_don_anh_xoa_tep_duoi_khoa_theo_sha`,
  `test_gui_anh_cho_viec_xoa_cung_noi_dung`) fail-fast khi luồng xong sớm và in `kq`/khóa
  advisory đang chờ khi đỏ thay vì `assert False` trần; trần join luồng 60 giây.
  `test_quan_tri_rust_trung_python[quyen_cap_moi]`: ảnh chụp quyền sắp xếp trước khi so
  (câu không ORDER BY, vị trí vật lý khác giữa hai lượt) và cửa sổ "vừa tạo" nới 5 phút →
  1 ngày. Teardown `khach_moi` trần đóng TestClient 30 → 90 giây (máy tải nặng).

- Kiểm: Kiểm tổng #721 kẹt ở 99% tại `test_tao_so_moi` 52 phút rồi huỷ — test này không
  dùng Excel COM, nó gọi nhị phân Rust `xlsx thu` qua `subprocess.run` không hạn, nhị phân
  treo là treo cả worker. Nay helper `thu` hạn 120 giây (`BANIN_TEST_XLSX_GIAY`), quá hạn
  giết con và đỏ rõ lệnh; rà nốt helper gọi nhị phân Rust còn thiếu hạn (`test_phu_rust`,
  `test_banin_lenh`). Ca Excel COM thật duy nhất trong tests vẫn là `ca_kiem_cheo_b5` đã
  chạy tiến trình con hạn 120 giây (các chỗ `win32com` còn lại đều là giả). Chó canh
  faulthandler nay ghi thẳng fd 2 thật (dump ghi `sys.stderr` bị capture của pytest/xdist
  nuốt, huỷ giữa chừng là mất — #721 không dump nào lọt ra log) và phủ cả setup/teardown.
  Test đỏ duy nhất thấy được ở #721 (`test_gui_anh_cho_viec_xoa_cung_noi_dung`) nay bắt
  lỗi của luồng con vào kết quả để assert in nguyên nhân thay vì chỉ thấy `kq` rỗng.

- Kiểm: bước pytest của Kiểm tổng chạy `-v --tb=short` thay `-q` — in tên + kết quả từng test
  ngay khi xong (xdist song song giữ nguyên). Kiểm tổng #720 đứng ở 41% hơn 1 giờ với ~174 F +
  31 E dồn ở đoạn 8–13%, huỷ giữa chừng thì summary không kịp in, log `-q` không cho biết test
  nào đỏ/treo; `-v` để lần sau đọc log là thấy ngay test đỏ và test cuối cùng trước chỗ đứng.

- Kiểm: tắt keep-alive cho mọi `httpx.Client` socket thật trong `tests/` (73 chỗ còn lại +
  transport của `http_that.may_khach`; 4 chỗ đã tắt từ #1092/#714) — máy khách sống qua khoảng
  nghỉ gieo/so ảnh/chạy tiến trình con vượt hạn keep-alive của uvicorn (5 giây) thì kết nối pool
  đã bị đóng, yêu cầu ghi kế tiếp vỡ `WinError 10053` (`test_dau_vao_la_nhu_python`, Kiểm tổng
  #716; trước đó #714 đỏ cùng họ ở file khác). Kèm lọc đúng khóa + đúng CSDL cho 3 chỗ soi
  `pg_locks` còn lại (`test_cua_rust_tiep_nhan_anh`, `test_lich_bao_cao_ngay_rust`,
  `test_nen_hang_viec`) theo mẫu `CHO_KHOA_SU_KIEN` — `pg_locks` là của cả cụm PostgreSQL, tiến
  trình song song ở CSDL thử khác chờ cùng khóa cũng lọt vào câu đếm không lọc.

- Kiểm: sửa flake biên phút `test_a6_so_nhieu_bang` (Kiểm tổng #715 đỏ duy nhất test này, lệch
  trường `luc` 22:26/22:27) — `_chuan` trong `test_cua_rust_chia_gop_a5a6a7.py` nay chuẩn hóa cả
  giờ hiện `DD/MM/YYYY HH:MM` của `gio_hien` (`luc`/`gop`/`da_gop`, nhãn "Bảng lúc chia …") theo
  mẫu `PHUT` của `test_cua_rust_bao_cao_ngay.py`, không chỉ `HH:MM` trần như lượt sửa flake trước.

- Bản đồ: danh sách tên dropdown tìm lấy lại nền kính đặc .98 (token `--gtdd-nen-kinh-dac`, sáng
  `rgba(255,255,255,.98)` / tối `rgba(33,33,33,.98)`) — chế độ tối bản đồ (#1047) từng gộp vào kính
  thường .88 khiến tên lại mờ trên ảnh vệ tinh; kính thường giữ .88. Sửa test nền kính tra token cho
  danh sách tên (Kiểm tổng #714).
- Tối ưu cache workflow CI (19/12/2026): `node_modules` giữ trong tool cache
  theo dấu hash `package-lock.json` + bản Node (job Giao diện Vue của
  `kiem.yml` và `dung-dist.yml` dùng chung kho), lock không đổi thì nối lại
  thay vì `npm ci` xoá cài lại từ đầu; `pip install` bỏ qua khi dấu hash
  requirements/constraints trong venv khớp (kể cả bước Playwright e2e);
  `arm64.yml` cache cargo registry + `rust/target` theo `Cargo.lock`. Lệch
  dấu bất kỳ đều rơi về đường cài/dựng đầy đủ như cũ. `CARGO_TARGET_DIR`
  cho bước pytest giữ hậu tố target triple có chủ đích (test tìm nhị phân ở
  `<CARGO_TARGET_DIR>/release/...`), ghi rõ trong `kiem.yml`. Thêm script
  `scripts/ci/dau_cache.py` + 4 test, README 5236 → 5240 test (khi cập nhật lên main db504296f0ec).
  Khi gộp #1113 BM-3 lên trên: `actions/cache` ghim SHA v4.3.0 như mọi action,
  `npm ci` qua dau_cache vẫn `--ignore-scripts` (mặc định script), README 5240 → 5245
  test (+5 test BM-3), pytest Kiểm tổng giữ `-v --tb=short`.
- Test hồi quy keepalive (Kiểm nhanh #288, PR #1165): kiểm tra lại file
  thật trên main/branch — regex `httpx\.Limits\(([^)]*)\)` đúng escape,
  quét được 78 chỗ và test xanh khi chạy trực tiếp; tên test/lỗi regex
  trong báo cáo checking không khớp file trong repo. Thêm chốt đếm số
  chỗ quét được (`dem > 0`) để test không bao giờ xanh rỗng nếu mẫu
  regex hỏng.
- Chẩn đoán 9 test đỏ không phải WinError 10048 của Kiểm tổng #729
  (19/12/2026): 3 chuỗi dài socket thật (test_buoc_1_xong_ghi_bang_phan_loai,
  test_chuoi_nhap_trung_ban_python, test_chuoi_nhap_don_trung_ban_python)
  cùng họ flake kết nối #1139/#1140, gốc cạn cổng đã sửa ở mục dưới
  (keep-alive hạn 1 giây) — không sửa thêm. Hai test chờ khóa tep
  (test_don_anh_xoa_tep_duoi_khoa_theo_sha trần chờ 10 s,
  test_gui_anh_cho_viec_xoa_cung_noi_dung trần 30 s) nâng trần chờ khóa
  lên 60 s: máy tải nặng luồng tới khóa chậm hơn trần cũ. Excel COM
  tiến trình con thoát lỗi (RuntimeError, 4 phần test_rust_trung_python
  [0,1,6,7]) thử lại đúng một lần với Excel mới, file khôi phục nguyên
  trạng trước lượt thử lại; quá hạn không thử lại. Thêm 1 test hồi quy
  retry Excel COM (5235 → 5236 test).

- Sửa WinError 10048 làm Kiểm tổng #729 đỏ 147 test (19/12/2026):
  tắt hẳn keep-alive ở mọi httpx.Client socket thật (#1158) khiến mỗi
  yêu cầu một kết nối TCP mới, TIME_WAIT cạn cổng ephemeral Windows
  khi 4 worker xdist gọi hàng chục nghìn yêu cầu localhost. Đổi 77 chỗ
  sang keep-alive hạn 1 giây (ngắn hơn hạn 5 giây của uvicorn nên pool
  tự đóng kết nối rỗi trước máy chủ, vẫn tránh WinError 10053/10054
  của #714/#716) + test hồi quy quét mọi httpx.Limits trong tests
  (5234 → 5235 test). 5 AssertionError và 4 RuntimeError Excel COM
  test_so_buoc của #729 không cùng gốc, chưa sửa ở đợt này.

- Sửa 2 điểm treo Kiểm tổng #728 (19/12/2026, py-spy trên máy runner):
  teardown fixture `khach_moi` đóng TestClient trong luồng daemon trần
  30 s, quá trần fail rõ tên thay vì treo vô hạn ở portal anyio
  (Thread.join, portal idle); lệnh LibreOffice chạy qua
  `excel_io._chay_co_tran` giết cả cây tiến trình khi hết giờ
  (soffice.bin cháu giữ ống stdout làm `subprocess.run(timeout)` treo
  ở communicate), `recalc_check` dùng chung; test hai lệnh soffice
  chồng nhau hạ trần khởi tạo hồ sơ 60 s và lệnh file lớn 120 s kèm
  giết cây + fail rõ tên. Thêm 1 test hồi quy cháu giữ ống
  (5233 → 5234 test). Đụng conftest máy chủ nên selector bắt
  CẦN KIỂM TỔNG.

- Mở thẳng Google Sheets + quy chủ đồng bộ sang spreadsheet (19/12/2026,
  Walter chốt): nút ở tab Tiến độ đơn đổi nhãn "Mở Google Sheets" và
  `sheet_drive()` trả `docs.google.com/spreadsheets/d/<id>/edit` thay
  trang xem trước Drive. Đồng bộ D2 thêm 'Tên chủ' (quy chủ trên bản đồ)
  → cột 'Thông tin chủ' sheet nguồn (Đất ở/Đất NN/Đất khác), DB thắng
  khi xung đột như Trạng thái/In lại, quy chủ lưu xong tự đồng bộ như
  Tiến độ đơn. Tên chủ chỉ đẩy CSDL → sheet, không kéo ngược (sheet giữ
  tên ghi cũ của hầu hết thửa, kéo ngược sẽ thành quy chủ hàng loạt);
  Tên chủ DB trống luôn bỏ qua, không xóa tên trên sheet; thửa
  thiếu/trùng dòng nguồn/ô công thức/thiếu cột chủ bỏ qua + liệt kê.
  Không ghi Chi tiết/Tổng hợp/Danh mục/Đã loại bỏ/sheet 'Quy chủ' của
  Mỏ Thổ (cấu trúc riêng, Chi tiết lookup trỏ vào đó cho thửa liệt kê —
  giới hạn đã ghi, tên chủ vẫn vào sheet nguồn); 'Ghi chú' quy chủ và
  'Ghi chú đơn' giữ nguyên không đồng bộ (D5).

- Chống treo Excel COM đưa từ #1113 lên main (19/12/2026): Kiểm tổng #725
  treo ở 99% từ 14:54, faulthandler `0x80010108` ở
  `test_rust_trung_python` — bản sửa còn nằm trên nhánh #1113 đang gác.
  Ca Excel COM chạy tiến trình con `tests/so_buoc/excel_com_con.py`, hạn
  120s (`BANIN_TEST_EXCEL_GIAY`) quá hạn giết EXCEL.EXE theo PID + cả cây,
  khóa file một Excel COM tại một thời điểm; timeout subprocess nhị phân
  xlsx thu 120s (`BANIN_TEST_XLSX_GIAY`), `test_phu_rust` 120s/60s,
  `test_banin_lenh` 60s; helper luồng bắt lỗi cho test khóa tep. Nội dung
  trùng nhánh #1113 để gộp sau tự khớp. Bỏ lại có chủ đích: watchdog
  faulthandler trong `tests/conftest.py` và pytest `-v --tb=short` trong
  workflow (selector bắt Kiểm tổng, chặn tự gộp) — chờ quyết riêng.

- Sửa Kiểm tổng #723 (19/12/2026): đưa bản quét tắt keep-alive mọi
  `httpx.Client` socket thật trong tests + lọc `pg_locks` đúng khóa/CSDL
  (trước nằm trên nhánh #1113 đang gác) lên main, bổ sung nốt
  `test_cua_rust_ghi_nhap_don.py` — họ flake WinError 10053/connection reset
  #1139/#1140 tái phát ở `test_buoc_1_xong_ghi_bang_phan_loai` và
  `test_chuoi_nhap_trung_ban_python`. Dropdown tìm tên bản đồ dùng lại nền
  kính đặc `--gtdd-nen-kinh-dac` .98 (token hoá #1135 làm tụt xuống .88,
  `test_nen_kinh_du_dac_doc_tren_anh_ve_tinh` đỏ xác định; test nay tra token
  qua `_gia_tri` như các nút khác). Test no-store báo cáo đếm chính header
  `Cache-Control` thay vì nguyên dict (dict nay kèm `Content-Disposition`
  #1041) — hành vi no-store hai bản không đổi.

- KT-11 tách mô-đun nhập hồ sơ quét (#1081, 19/12/2026): khối hồ sơ quét/cây
  tệp chuyển từ `rust/crates/may_chu/src/tuyen_ghi/nhap.rs` sang file mới
  `nhap_ho_so_quet.rs`, re-export giữ nguyên đường `nhap::…` ở
  `tuyen_ghi/mod.rs` nên chỗ gọi không đổi. Chỉ di chuyển code, không đổi
  logic, tuyến API hay hành vi ghi.

- Tên tiếng Anh đợt đầu theo mô-đun (#1045, 19/12/2026): `scripts/dem_tuyen.py`
  và `tests/test_dem_tuyen.py` chuyển định danh, comment, docstring sang tiếng
  Anh chuyên nghiệp (`count_routes`/`python_routes`/`rust_routes`/`route_table`/
  `summary`, khóa nội bộ `counts`/`python_only`/`unmatched_rust`/`rust_only`);
  chỗ gọi còn lại trong `tests/test_tai_lieu_khop_ma.py` cập nhật cùng lúc.
  Không đổi tên file, tham số CLI (`tom-tat`/`markdown`/`tuyen`), chuỗi in ra,
  câu báo lỗi, tuyến API, khóa JSON hay cột CSDL — output ba chế độ + `--help`
  giống hệt từng byte trước/sau.

- Tên tiếng Anh đợt 2 theo mô-đun: `cham_anh_dien_thoai` (#1045, 19/12/2026): định danh và
  comment trong script chấm ảnh điện thoại chuyển sang tiếng Anh, cờ CLI tiếng Việt giữ
  nguyên (chỉ `dest`/metavar đổi nên `--help` đổi nhẹ ở metavar), khóa JSON/tên phương
  pháp/bảng in giữ nguyên hợp đồng tiếng Việt với file kết quả trên đĩa. Thêm 20 test,
  README 5209 → 5229 test.

- Cổng LLM hai bản PC-8/CN-8/BM-10 (#1077, 19/12/2026): script cổng kiểm khô
  `scripts/kiem_cong_van_hanh.py` xét cả hằng Rust bên cạnh Python — PC-8 báo lỗi nếu cờ
  LLM bật trước số đo ở bản Python hay hằng Rust `buoc_4/trang.rs` (kể cả `LLM_MODEL_NHO`
  nháy kép), CN-8 báo lỗi nếu bật một trong hai cờ `DOI_CHIEU_TRUONG`/`TO_O_CAN_XEM` trước
  khi khai đủ số đo + ngưỡng, BM-10 đối chiếu `LLM_DUOC_GUI` Python với hằng Rust `llm_ocr`
  (lệch hai bản là lỗi, thiếu một bản là chưa đạt). Chỉ script cổng kiểm, không đổi hành vi
  gửi LLM. Thêm 4 test, README 5205 → 5209 test.

- Màu sáng cứng còn lại theo token tối (#1047 đợt 2, 19/12/2026): nền/viền/chữ trạng thái viết
  cứng ở CotTheoNgay, TheThua, FormDong, ThanhTrangThai, LichSu, SplitPane, MapView,
  SafeMarkdown/ChuTo và các trang còn lại chuyển sang 15 token `--gtdd-*` mới trong `main.css` —
  giá trị sáng chép nguyên trạng đang dùng nên chế độ sáng không đổi hình, bản tối khai ở khối
  `.dark` (nền trầm cùng họ màu, chữ trạng thái bậc sáng). Màu trên ảnh/bản đồ/phần in/chữ ký
  giấy trắng/bảng màu biểu đồ-phân loại giữ literal vì đọc được ở cả hai chế độ hoặc là dữ liệu.
  Thêm test Vitest `mau-toi-con-lai-1047`; không đổi số test Python (5205). Còn nợ kiểm thị giác
  chế độ tối sau deploy: tương phản bản tối mới ghi trong comment, chưa kiểm bằng mắt.

- Dịch English nốt mã lỗi máy chủ + trình duyệt còn sót (#1046 đợt 2, 19/12/2026): bổ sung
  85 mã lỗi nghiệp vụ chưa có bản dịch (tổng 111 mã trong `KHOA_THEO_MA_LOI`) vào bảng vi/en,
  gồm cả mã phía trình duyệt; trước đây các mã này rơi xuống câu suy theo HTTP status nên dịch
  sai. Tiếng Việt giữ nguyên câu gốc chi tiết của máy chủ, mã lạ vẫn fallback theo status rồi
  câu gốc. Test duyệt mọi mã trong bảng không rơi fallback. Không đổi số test Python (5205).

- Header tên file gói ZIP và xem tệp đơn đủ bản ASCII dự phòng (#1041, 19/12/2026): hai chỗ còn lại
  chỉ có `filename*` — gói ZIP (`trung_tam/goi_zip.py`; Rust `tep/chia.rs` + `tep/ho_so.rs`, gồm cả
  tải bằng vé) và xem tệp của một đơn inline (`routers/don_dkdd.py`; Rust `tep/kho.rs`) — nay kèm
  `filename="…"` bỏ dấu đúng + `filename*=UTF-8''…` giữ nguyên tên hiển thị như tuyến tải file cây
  tệp địa bàn. Helper dựng header gom một chỗ: Python `trung_tam/dau_tep.py`, Rust
  `tep/mod.rs dau_ten_file`. Không đổi tên file hiển thị, không đổi byte gói ZIP / ETag / Range.
  README số test 5204 → 5205.

- Tên file còn lại đủ bản ASCII dự phòng + `filename*` UTF-8 (#1041, 19/12/2026): báo cáo,
  thông báo, PDF hồ sơ sổ theo dõi (inline), bộ cài và gói mã/bản Rust thôi dùng `filename=`
  của FileResponse (tên có dấu chỉ có `filename*`, thiếu bản ASCII dự phòng) — nay cả Python
  lẫn Rust cùng mẫu `dau_ten_file` luôn kèm `filename="…"` bỏ dấu đúng +
  `filename*=UTF-8''…` giữ nguyên tên hiển thị, bản ASCII lọc dấu nháy/gạch chéo ngược/ký tự
  điều khiển. Gói mã vẫn giữ `Cache-Control: private, no-store` (#1034). README số test
  5203 → 5204.

- Regression test so-do-viec lệch số vẫn qua shape check (#1052, 19/12/2026): thêm 12 ca
  test đơn vị thuần cho `so_cua.so` ở `tests/may_chu_trung_tam/test_cua_rust_so_do.py` —
  số việc (`viec`) là số sống từ CSDL chung nên hai bản Python/Rust lệch cả bốn số vẫn
  không phải chỗ lệch, nhưng `viec` sai dạng (thiếu/thừa khóa, âm, bool, thực, chuỗi, null,
  không phải dict) vẫn bị bắt, và nới lỏng chỉ dành cho tuyến `/quan-tri/so-do`, tuyến khác
  vẫn so đủ nội dung. Không đổi code sản phẩm; README số test 5191 → 5203.

- Test nền thôi để luồng thật chạy với app giả (19/12/2026): `test_luong_su_kien_khong_bi_nen_va_may_chu_dung_nhanh`
  mock `tao_ung_dung` → `'app'` nhưng chỉ mock `lich_bao_cao_ngay.bat_dau`, thiếu
  `so_theo_doi_sheet.bat_dau`/`phan_loai_sheet.bat_dau` nên hai luồng nền thật chạy với `app='app'`,
  ngủ 300 giây rồi log traceback `AttributeError: 'str' object has no attribute 'state'`
  (`so_theo_doi_sheet._vong`/`phan_loai_sheet._vong`) mỗi 5 phút suốt lượt Kiểm (thấy ở Kiểm #717;
  nhiễu log, không đỏ test). Nay mock cả ba `bat_dau` và khẳng định cả ba nhận đúng app; rà soát:
  `test_quan_sat` đã mock đủ ba, các test mock `tao_ung_dung` còn lại gọi `lich_nen.main` (không bật
  luồng nền) nên không thiếu.

- UI đợt 2 phần còn lại (#1049, 19/12/2026): màu trạng thái viết thẳng ở lưới Rà soát OCR, lưới Nhập đơn,
  Sổ theo dõi và khung xem ảnh chuyển sang token `--gtdd-*` với đúng giá trị cũ (chưa đổi màu chế độ tối);
  màu trạng thái bản đồ Leaflet thành hằng số JS dùng chung; bỏ token thời gian `--gtdd-thoi-gian*` không
  nơi nào dùng và prop `loi`/`onThuLai` của BangDuLieu không nơi gọi nào dùng (các trang vẫn hiện lỗi bằng
  cảnh báo riêng như trước). Không đổi hình hay hành vi.

- Kiểm tổng #717 treo pytest ở ~60% (19/12/2026): worker in Windows fatal exception
  0x80010108 (RPC_E_DISCONNECTED, COM) rồi đứng yên gần 2 giờ không rõ test nào. Chó canh
  faulthandler trong tests/conftest.py in stack mọi luồng khi một test chạy quá 240 giây
  (BANIN_TEST_TREO_GIAY), và ca Excel COM thật (so_buoc) nay khóa một Excel tại một thời điểm
  trên cả máy qua file lock + tắt macro/link/sự kiện để không hộp thoại modal chặn Open/Save.
  Khóa chưa đủ: #718 treo lặp đúng mẫu, #719 faulthandler chỉ rõ test_rust_trung_python kẹt
  trong ca Excel COM (ca_kiem_cheo_b5) từ đầu — lệnh COM kẹt không ném lỗi. Nay COM chạy trong
  tiến trình con riêng (tests/so_buoc/excel_com_con.py) hạn 120 giây
  (BANIN_TEST_EXCEL_GIAY), quá hạn tiến trình cha giết cả con lẫn EXCEL.EXE (PID con ghi ra
  file) rồi ném TimeoutError: test đỏ rõ ràng thay vì treo cả Kiểm tổng (#1155).

- Header tải file cây tệp địa bàn đúng RFC 5987 (#1041, 18/12/2026): `GET /dia-ban/{id}/tep/tai`
  nhánh thường (cả Python `routers/tho.py` và Rust `tep/tho.rs`) thôi dùng `filename=` của
  FileResponse (tên có dấu như `<thôn> phân loại đất.xlsx` chỉ có `filename*`, thiếu bản ASCII dự
  phòng) — nay luôn kèm `filename="…"` bỏ dấu đúng + `filename*=UTF-8''…` giữ nguyên tên hiển thị,
  bản ASCII lọc dấu nháy/gạch chéo ngược/ký tự điều khiển. Web: tên dự phòng khi thiếu header đổi
  `tai_ve` → `tai_ve.bin`, đọc tên từ header không vỡ vì `%` không hợp lệ. Không đổi mẫu tên file
  xuất người dùng đang quen (báo cáo ngày, nhật ký, OCR, đơn in giữ nguyên chờ chốt riêng).

- UI đợt 2 phần còn thiếu (#1049, 18/12/2026): ba lưới sửa viết thẳng (Sổ theo dõi, Rà soát OCR chế độ Bảng, Nhập đơn) có touch target 40 px trên màn cảm ứng như BangDuLieu, bo góc theo token, nền ô theo token nền (chế độ tối không còn ô trắng), EditableGrid thêm `aria-busy` khi đang tải.

- Dịch thông báo lỗi máy chủ theo mã ổn định `ma` (#1046, 18/12/2026): English có bản dịch cho nhóm lỗi chung (phiên/quyền/dữ liệu/xung đột/quá tải/mất mạng…), tiếng Việt giữ nguyên chi tiết gốc, mã chưa dịch fallback câu gốc hoặc suy theo HTTP status.

- Chế độ tối cho bản đồ Leaflet và biểu đồ (#1047, 18/12/2026): token kính/chữ bản đồ có bản tối, ảnh nền giảm sáng, nhãn/viền thửa tự đổi sáng khi đổi chế độ, tooltip/ghi nguồn Leaflet và tooltip biểu đồ theo nền tối; in tờ vẫn nền trắng.

- Hậu kiểm nhầm số thửa sau import bản đồ (#1115, 18/12/2026): đối chiếu tờ lớp
  chính với `phan_loai_thua` — đa giác `so_thua` không có trong phân loại nhưng
  `so_khac` có và diện tích nhãn khớp cột Diện tích (lệch ≤ 1 m² hoặc ≤ 1 %) thì
  trả `canh_bao_nham_so_thua` {so, ds} kèm `PUT ban-do/to` / `PUT ban-do/phan-loai`
  và kết quả máy thợ đọc bản đồ / Bước 1, ghi nhật ký khi có, `day_len` in cảnh
  báo (hai bản Python/Rust). Chỉ cảnh báo, không chặn import; đọc lại `.dgn`
  các tờ bị cảnh báo rồi đẩy lại, không sửa tay CSDL.
- Thêm `CHANGELOG.md` ở gốc repo (17/12/2026), gom nhật ký thay đổi theo đợt 1–19
  (22/10–09/12/2026) từ `docs/nhat-ky-thay-doi.md`.

## Đợt 19 — 09/12/2026: Chuyển hồ sơ vào OCR sang Rust (1 tuyến)

PR gộp: #1002 (chưa gộp).

- `POST /api/v1/dia-ban/{id}/tiep-nhan/chuyen` (`tuyen_ghi/tiep_nhan_chuyen.rs` + `tep/ghep_pdf.rs` — ghép PDF bằng lopdf, không migration mới): khóa hồ sơ trong ngày `FOR UPDATE`, lọc hồ sơ chuyển được (chờ chuyển, hoặc đang chụp mà 120 giây không có trang mới; kiểm lô; lọc `ids` / `nguoi`), chặn `409 dang_ocr` khi thôn đang chạy OCR, mỗi hồ sơ ghép `"<Mã> - GCN.pdf"` / `"<Mã> - GT.pdf"` từ ảnh trang trong kho rồi xếp 1 việc OCR mỗi thôn.
- Quyết định đã chốt (người dùng 09/12/2026, lật quyết định cũ "Ở lại Python cả tuyến: Chuyển" với điều kiện Rust đủ tốt): chuẩn parity PDF và warp/xoay — cái nào tốt hơn thì dùng cái đó; thiếu cache `.lam_ro_gt` thì chuyển qua Rust nếu làm được. Đánh giá giai đoạn 1: Rust dùng cho toàn tuyến, không nhường Python ở đâu — ghép PDF Rust tốt hơn hoặc bằng Python (trang không cần biến đổi thì nhúng nguyên byte JPEG gốc, không tái mã hóa; trang biến đổi tái mã hóa JPEG quality 92, ≥ 90 của Python), warp/xoay tương đương (nắn phối cảnh `anh::nan` = Pillow PERSPECTIVE+BICUBIC đã kiểm trên 860 ảnh thật; xoay 90° là hoán vị điểm ảnh chính xác), thiếu cache GT làm được tương đương trong Rust (đủ các bước: giải mã + EXIF, nắn, resize Lanczos, làm rõ thẻ, JPEG quality 92, khóa cache trùng Python). Kiểm chứng trên 9 PDF thật (5 GCN + 4 GT, 26 trang): số trang / khổ trang / kích thước ảnh trùng hệt Python; ảnh Rust trùng từng byte với ảnh gốc (lệch điểm ảnh 0), Python tái mã hóa lệch trung bình 0,12–0,21/kênh; file Rust nhỏ hơn Python ~35–40%.
- Parity PDF so theo cấu trúc (số trang, khổ trang, nội dung ảnh xấp xỉ) chứ không so sha256 byte — JPEG Rust khác Pillow từng byte ở trang tái mã hóa; `MAY_CHU_LAM_RO_PDF = False` nên cả hai bên cùng bỏ nhánh làm nét khi ghép PDF; `luc` trong `chuyen` chỉ khác giờ gọi nên test không so từng giây.
- Cửa Rust **tắt mặc định**; bật sau khi parity test đậu trên máy quản trị với dữ liệu thật.
- Test mới 9 test (09/12/2026) (`tests/may_chu_trung_tam/test_cua_rust_chuyen.py` — thường có xoay/nắn + đang chụp cũ, thẻ GT thiếu cache, rỗng → 409, thôn đang OCR → 409, lọc `ids`/`nguoi`, trùng mã + thiếu mã, `can_kiem`, đang chụp mới, thiếu ảnh trang) + 10 unit test Rust (`tep/ghep_pdf.rs` 4, `tuyen_ghi/tiep_nhan_chuyen.rs` 6); chưa chạy được từ cloud (cần cargo + CSDL thử + nhị phân trên máy quản trị).
- Tổng kết đợt: 285/287 tuyến có bản Rust (84 đọc / 176 ghi / 25 tệp, 2 chưa chuyển: sức khỏe, `buoc-0`); README 5.047 test (09/12/2026).

## Mục lục các đợt cũ

Các đợt dưới đây đã chuyển nguyên văn sang [docs/changelog/2026.md](docs/changelog/2026.md) ngày 20/12/2026:

- Đợt 18 — 09/12/2026: VBDLIS `cau-hinh` ×2 sang Rust (2 tuyến)
- Đợt 17 — 09/12/2026: Gói vùng tạm cho máy thợ sang Rust (1 tuyến)
- Đợt 16 — 07/12/2026: Nhóm A — chia/gộp bảng rà soát sang Rust (7 tuyến)
- Đợt 15 — 07/12/2026: VBDLIS Giai đoạn 2 — exporter CSV nạp extension
- Đợt 14 — 07/12/2026: VBDLIS Giai đoạn 0 + 1 — đưa bộ Điền Nhanh vào repo, cấu hình theo địa bàn
- Đợt 13 — 06–07/12/2026: gộp 5 PR Rust — Tiếp nhận, Quản trị, kiểm trùng bàn giao, Nhập đơn QR
- Đợt 12 — 27–28/11/2026: kiểm chéo Rust, loạt yêu cầu 27/11, kế hoạch cải thiện, tài liệu nghiệp vụ
- Đợt 11 — 24–25/11/2026: gỡ 8501, Rust phần máy thợ / bản đồ, CI theo đợt
- Đợt 10 — 21–23/11/2026: bắt đầu chuyển sang Rust, gỡ kho Drive, nhật ký sửa
- Đợt 9 — 18–20/11/2026: báo cáo ngày, lưới kiểu Excel, bản đồ không cần mạng
- Đợt 8 — 16–17/11/2026: bỏ 8510, bỏ Bước 3, bản web
- Đợt 7 — 14–15/11/2026: máy chủ trung tâm, máy thợ, app tự cập nhật
- Đợt 6 — 13/11/2026: Bá Nin Quét, trang Quản trị, Hiện tất cả tờ
- Đợt 5 — 11–12/11/2026: giao diện mới FastAPI + Vue
- Đợt 4 — 08–10/11/2026: tọa độ ô, tiếp nhận từ điện thoại, Đổi tên theo mã GCN, Nhập đơn
- Đợt 3 — 02–07/11/2026: form Rà soát OCR, OCR theo thôn, sổ theo dõi mới
- Đợt 2 — 29–31/10/2026: rà soát dự án, OCR theo tổ
- Đợt 1 — 22–28/10/2026: khởi đầu
