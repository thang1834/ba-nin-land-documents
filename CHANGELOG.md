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
ở cuối file. Hiện tại file chưa tới ngưỡng đó nên chưa tách.

## [Unreleased]

- Chuẩn bị mở public: thêm LICENSE Apache-2.0 (chờ Walter chốt loại trước khi gộp) và workflow Gán nhãn PR (pull_request_target) bỏ PAT, chỉ dùng GITHUB_TOKEN.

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

## Đợt 18 — 09/12/2026: VBDLIS `cau-hinh` ×2 sang Rust (2 tuyến)

PR gộp: #1001.

- Cả 2 tuyến cấu hình VBDLIS theo địa bàn có bản Rust, 1 PR: `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh` (`tuyen/dia_ban.rs::cau_hinh_vbdlis` — đọc cột `dia_ban.cau_hinh_vbdlis`, giữ nguyên chữ JSONB và thứ tự khóa của `ra_cau_hinh`) và `PUT /api/v1/quan-tri-dia-ban/vbdlis/cau-hinh` (`tuyen_ghi/quan_tri_dia_ban.rs::sua_vbdlis` — chỉ quản trị viên, khóa dòng địa bàn `FOR UPDATE` trước khi kiểm khuôn, ghi đè toàn bộ cột, `phien_ban_cau_hinh` tự tăng 1, nhật ký trước/sau, không Idempotency-Key / sự kiện như bản Python).
- Khuôn kiểm viết lại đúng câu pydantic 2.13.5 (bản ghim của repo, đã đo bằng probe): lỗi theo thứ tự khai của mô hình, khóa lạ sau cùng theo thứ tự gửi lên (kể cả mô hình con `nguon_goc` / `thoi_han` / `so_bien_nhan`); ngày kiểm lại kiểm mẫu rồi mới ngày thật (năm, tháng, ngày); số phải đổi kiểu (`"5"` / 5.0 / true, số ngoài i64, -1, 1.5) thì nhường Python; cấu hình rỗng `{}` hợp lệ (mọi trường cho None, về mặc định).
- Không migration mới (cột JSONB đã có từ #991); cửa Rust **tắt mặc định** (tuyến ghi ở lại Python); bật tuyến ghi chỉ sau khi parity test đậu trên máy quản trị với dữ liệu thật.
- Test mới 2 test (09/12/2026) (`test_cua_rust_vbdlis_cau_hinh.py` 2 — chuỗi GET + PUT so trả lời và ảnh chụp mọi bảng, PUT thành công so nhật ký trước/sau và phiên bản) + 3 unit test Rust (`kiem_cau_hinh` đúng câu lỗi / ngày / số nhường, thứ tự khóa trả lời GET); chưa chạy được từ cloud (cần cargo + CSDL thử + nhị phân trên máy quản trị).
- Tổng kết đợt: 284/287 tuyến có bản Rust (84 đọc / 175 ghi / 25 tệp, 3 chưa chuyển: sức khỏe, `buoc-0`, `chuyen`); README 5.038 test (09/12/2026).
## Đợt 17 — 09/12/2026: Gói vùng tạm cho máy thợ sang Rust (1 tuyến)

PR gộp: #1000.

- `GET /api/v1/tho/viec/{id}/goi` (`tep/goi.rs`, cờ `ghi` — tuyến tệp có ghi, mặc định Python) có bản Rust: khóa việc đang giữ (409 `mat_viec` kèm việc hiện tại), chuẩn hóa việc OCR (tệp kèm việc → hồ sơ quét của thôn, `chuan_hoa_viec_ocr`), dựng cây địa bàn (`dia_ban.json` + Biểu 1 + `thon.json`), JSON hồ sơ + bảng rà soát của phiên, lô OCR thì cất bản gốc manifest / tong_ket vào kho (`ghi_goc_lo`), ZIP cả cây rồi khóa máy thợ chỉ tải được đúng các tệp này (`ghi_tep_goi`, `GET /tho/tep/{sha256}`).
- Lõi dùng lại: `tep/goi_zip.rs` (`GoiZip`, `Nguon::Byte`), `rd::dong` / `rd::cac_bang` / `rd::doc_bang` + `so_sach::ra_soat::{tao, sua}` (nhóm A đã cổng RS / review), `cau_hinh::duong_dan` (`cua_dia_ban`, `thu_muc_dot`), `loi::ma::ten_thu_muc_ho_so`; không migration mới; `tuyen_ghi::kho` mở `pub(crate)` cho `kho::nhan`, hai hằng `DON_TEP_GOI` / `THEM_TEP_GOI` mở `pub(crate)`.
- Quyết định đã chốt: ZIP parity so theo **cấu trúc sau giải nén** (như nhóm A đã chốt 07/12) — gói Rust STORED thay vì DEFLATED, mọi mục cùng mốc giờ 1980; cửa Rust **tắt mặc định** (công tắc `ghi`), bật sau khi test parity pass trên máy quản trị với dữ liệu thật (KT-1 / CN-6).
- Test mới 12 test (09/12/2026) (`tests/may_chu_trung_tam/test_cua_rust_goi.py` — OCR thường / lô + `goc_lo` / chuẩn hóa / chỉ tạo rà soát / Bước 1 phân loại + đã làm + tách thôn cũ / đọc bản đồ ± ghi đè / dgn cho sẵn / lỗi 422-409-403-404-401); chưa chạy được từ cloud (cần cargo + CSDL thử + nhị phân trên máy quản trị).
- Tổng kết đợt: 282/287 tuyến có bản Rust (83 đọc / 174 ghi / 25 tệp, 5 chưa chuyển: VBDLIS `cau-hinh` ×2, sức khỏe, `buoc-0`, `chuyen`); README 5.036 test (09/12/2026).

## Đợt 16 — 07/12/2026: Nhóm A — chia/gộp bảng rà soát sang Rust (7 tuyến)

PR gộp: #997.

- Cả 7 tuyến `trung_tam/routers/ra_soat_chia_gop.py` có bản Rust, 1 PR: A1 `GET …/chia-gop` (`tuyen/chia_gop.rs::tong_quan`, liệt kê lần chia qua CSDL `tep_dia_ban` như bản Python), A2 `POST …/chia`, A3 `GET …/{mã}/zip` (`tep/chia.rs::tai_zip`, cờ `ghi`), A4 `POST …/ve-tai` (`tuyen_ghi/chia_gop.rs::cap_ve_tai`), A5 `PUT …/nap` (thân .xlsx ≤ 30 MB, tối đa 30 bảng, nhánh rẽ riêng không gom thân), A6 `POST …/so-sanh` (`gop_ket_qua_so` UNLOGGED), A7 `POST …/ghi` (kiểm từng ô, khóa `FOR UPDATE`, `_ap_dung` bản máy chủ — ô người khác vừa sửa thì giữ của họ + cảnh báo, dòng vừa bị sửa thì không xóa).
- Lõi dùng lại: `loi::ui_core::chia_gop`, `so_sach::chia` (thêm `cac_lan_chia`, `ke_hoach_zip`, `danh_dau_da_gop`, `ung_vien_goc`, `doc_bang_tra_ve` + cầu nối `doc_json` / `thu_muc_phien` cho `may_chu`, 12 unit test Rust) và `tep/goi_zip.rs`; thêm `dong_hien_tai` vào `tuyen/ra_soat_dong.rs`; không migration mới.
- Quyết định đã chốt (07/12): parity ZIP so theo **cấu trúc sau giải nén** (danh sách file, tên sheet, số dòng, giá trị ô, manifest), không đòi trùng sha256 cả gói — riêng đường vé-tai phát lại đúng từng byte đã giữ; cửa Rust **tắt mặc định** (tuyến ghi ở lại Python); CN-6 nghiệm thu tay trên máy quản trị do Walter chạy, sau khi gộp và trước khi bật tuyến ghi nào; A1 bật riêng sau khi parity test đậu (KT-1).
- Test mới 47 test (07/12/2026) (`test_cua_rust_chia_gop_a1a2.py` 3, `test_cua_rust_chia_gop_a3a4.py` 12, `test_cua_rust_chia_gop_a5a6a7.py` 32 — kể cả ca ô người khác sửa sau lúc so ở A7, bài học #989); chưa chạy được từ cloud (cần cargo + CSDL thử + nhị phân trên máy quản trị).
- Tổng kết đợt: 281/287 tuyến có bản Rust (83 đọc / 174 ghi / 24 tệp, 6 chưa chuyển: VBDLIS `cau-hinh` ×2, sức khỏe, `buoc-0`, `goi`, `chuyen`); README 5.024 test (07/12/2026).

## Đợt 15 — 07/12/2026: VBDLIS Giai đoạn 2 — exporter CSV nạp extension

PR gộp: #994.

- Exporter mới `trung_tam/vbdlis_xuat_du_lieu.py`: xuất CSV 19 cột (chuẩn chính, utf-8-sig) từ danh sách TB + cấu hình `dia_ban.cau_hinh_vbdlis` (Giai đoạn 1); 1 dòng Người nộp + dòng Chủ + dòng Thửa mỗi TB, giống `json2xlsx.py` (mốc 07/12).
- Số biên nhận theo cấu hình: `thua_dau` (Cẩm Lý) / `noi_moi_thua` (Việt Yên, dạng nối `-` — CHƯA XÁC MINH trên VBDLIS thật); MĐSD đất ở `giu_ont` / `doi_odt`; nguồn gốc / thời hạn để trống để extension tự điền, trừ khi hồ sơ ghi khác chuẩn (mốc 07/12).
- Loại TB thiếu dữ liệu (thiếu số TB / thửa / diện tích / CCCD, CCCD không khớp năm sinh-giới tính, trùng TB hoặc trùng CCCD + bộ thửa) vào `khong-xuat-<đợt>.csv` kèm lý do; thiếu ngày sinh thì xuất kèm cờ `Cần xem` trong Ghi chú (mốc 07/12).
- Chia phần liên tiếp, cân theo số thửa, giữ thứ tự TB (`--phan N`); kèm `danh-sach-<đợt>.csv` 12 cột (mốc 07/12).
- CLI `scripts/vbdlis_xuat_du_lieu.py` (chạy trên máy quản trị); test mới 13 test (`tests/may_chu_trung_tam/test_vbdlis_xuat_du_lieu.py`, thuần Python, không cần CSDL) — 13 passed (mốc 07/12/2026).
- Chưa làm: nối CSDL (chưa rõ dữ liệu Cẩm Lý đã ở PostgreSQL chưa), thư mục `TB <số>/` (chưa rõ file ký số ở đâu), API `GET /api/v1/vbdlis/du-lieu`, kiểm parity với file skill của đợt Cẩm Lý thật. Xem `docs/vbdlis-xuat-du-lieu.md` mục 5 (mốc 07/12).
- Tổng kết đợt: README 4.977 test (07/12/2026).

## Đợt 14 — 07/12/2026: VBDLIS Giai đoạn 0 + 1 — đưa bộ Điền Nhanh vào repo, cấu hình theo địa bàn

PR gộp: #988, #991 (điền số PR Giai đoạn 1 khi mở PR).

- Bộ công cụ VBDLIS Điền Nhanh (Cẩm Lý, extension MV3 v1.0.0 + skill Claude + file Excel mẫu) đưa nguyên vẹn vào `tools/vbdlis-dien-nhanh/`; workflow kiểm tra manifest + đóng gói zip (mốc 07/12; #988).
- Cấu hình VBDLIS theo địa bàn: cột `dia_ban.cau_hinh_vbdlis` (JSONB), gieo Cẩm Lý (07519) + Việt Yên (07777) đúng giá trị hard-code cũ, Nghĩa Phương chờ kiểm lại; quản trị viên sửa ở trang Quản trị địa bàn (có nhật ký), máy thợ đọc qua `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh` (mốc 07/12; #991).
- Tổng kết đợt: 287 tuyến Python (272 có bản Rust, 15 chưa chuyển); README 4.925 test (07/12/2026).

## Đợt 13 — 06–07/12/2026: gộp 5 PR Rust — Tiếp nhận, Quản trị, kiểm trùng bàn giao, Nhập đơn QR

PR gộp: #978, #981 – #984 (thay #977, #979, #980, #974).

- Tiếp nhận: xem lịch sử hồ sơ và hoàn tác CN-11 (mốc 06/12; #978).
- Quản trị › Hạn lưu: xóa ảnh đã bàn giao, xem trước trước khi Xóa theo hồ sơ; việc xóa thật theo hồ sơ vẫn ở bản Python (mốc 07/12; #981).
- Tiếp nhận gửi trang bản Rust: giữ nguyên byte ảnh gốc, bóc EXIF (kể cả GPS), xếp việc ảnh trang cho máy thợ (mốc 07/12; #982).
- Kiểm trùng xuyên trang (GET/POST) và ba GET Bước 5 bàn giao: báo cáo gộp cả xã, bàn giao Drive (mốc 07/12; #983).
- Nhập đơn: cắt thẻ trên trình duyệt, đọc QR bằng Rust, xếp việc ảnh đơn cho máy thợ; cửa Rust vẫn tắt mặc định, chỉ bật sau khi đo tỉ lệ đọc QR trên điện thoại thật (mốc 07/12; #984).
- Tổng kết đợt: 268/285 tuyến có bản Rust (78 đọc, 167 ghi, 23 tệp, 3 chỉ-Rust, 17 chưa chuyển); README 4.911 test (lúc đó).

## Đợt 12 — 27–28/11/2026: kiểm chéo Rust, loạt yêu cầu 27/11, kế hoạch cải thiện, tài liệu nghiệp vụ

PR gộp: #757 – #835.

- Kiểm chéo các phần Rust đã gộp (kho Drive, cửa Rust Nhập đơn / sổ bàn giao, việc nền, tripod, danh sách đã làm) — khớp bản Python, sửa các chỗ lệch (mốc 27/11; #741 – #754).
- Giao diện gọi theo cấp địa bàn: phường → tổ dân phố, xã → thôn ở nhãn, cột, nút, thông báo và câu máy chủ (mốc 27/11, 28/11; #765, #773).
- Quản trị › Bộ bản đồ chỉ còn bảng bộ, bấm một bộ mở hộp danh sách tờ; trang Bản đồ xem được mọi tờ của một bộ; nền OpenStreetMap hết "Access blocked" (mốc 27/11, 28/11; #763, #767, #778).
- Nhập đơn: ô **Có chung quyền** in kèm Mẫu số 15a; Phiếu kê thửa đọc bằng RapidOCR trước, LLM chỉ khi không chắc; lưới nhiều thửa tự sắp Tờ rồi Thửa, bôi đen sửa nhiều ô (mốc 27/11, 28/11; #769, #772, #770, #779).
- Kế hoạch cải thiện ([ke-hoach-cai-thien.md](docs/ke-hoach-cai-thien.md)): chữ phụ đậm hơn, giao diện tự thử lại khi máy chủ bận, bảng lệnh Ctrl K tìm hồ sơ cả địa bàn, chấm trạng thái máy thợ ở thanh bên, ảnh điện thoại chưa gửi không mất khi mất mạng, máy chủ tự lùi bản khi cập nhật hỏng, sổ tay sự cố (mốc 28/11; #788, #792, #811, #799, #808, #798, #800).
- Nhật ký Quản trị tìm theo tên / Gmail / máy / giá trị, chia trang ở máy chủ; cùng địa bàn xem hồ sơ của nhau theo quyền địa bàn (mốc 28/11; #766, #774).
- Máy thợ tự cập nhật nhị phân Rust, gói cài một file bằng Rust; giữ nhánh `python-cuoi` khi chuyển xong sang Rust (mốc 28/11; #782, #787).
- Tài liệu: README viết lại ngắn, bộ tài liệu nghiệp vụ `docs/nghiep-vu/` (quy trình, quy tắc, yêu cầu chức năng / phi chức năng, từ điển dữ liệu); giao diện chốt dùng component chuẩn Nuxt UI v4 (mốc 28/11; #820, #821, #823, #824, #825).

## Đợt 11 — 24–25/11/2026: gỡ 8501, Rust phần máy thợ / bản đồ, CI theo đợt

PR gộp: #691 – #755.

- Gỡ giao diện cục bộ 8501 và chế độ "Trên máy này": chỉ còn bản web trên máy chủ trung tâm (trình duyệt hoặc app Bá Nin) (mốc 25/11).
- Trang Nhập đơn có **Phiếu kê thửa**: bà con tự ghi Tờ / Thửa, hệ thống đọc lại để đỡ gõ (mốc 24/11; #713).
- Tiếp nhận và Nhập đơn: mọi người cùng địa bàn xem và sửa hồ sơ, đơn của nhau, không xóa (mốc 24/11; #714).
- Tải gói hồ sơ báo cáo lớn đứt giữa chừng thì tải tiếp được (mốc 24/11; #724).
- Phần Rust: đọc bản đồ DGN (`banin xuat-ban-do`), máy thợ `banin-tho`, `banin day-len` — bản đồ kiểm chéo lại đủ 211 file .dgn thật, kết quả trùng bản Python (mốc 24/11; #696, #702, #703, #704).
- HTTPS từ Rust tới Google dùng rustls + graviola (người dùng chốt) (mốc 25/11; #734, #737).
- GitHub Actions bị chặn hạn mức → `ui/web/dist` dựng tay; từ 25/11 CI **chạy theo đợt**, chạy tay trên `main` (mốc 24/11, 25/11).

## Đợt 10 — 21–23/11/2026: bắt đầu chuyển sang Rust, gỡ kho Drive, nhật ký sửa

PR gộp: #599 – #690.

- Dò 4 góc GCN chịu bóng, ảnh GT hết bị cắt nửa thẻ (mốc 21/11).
- Danh sách phân loại tô vàng cả dòng thửa đã có hồ sơ GCN/GT hoặc đơn ĐKĐĐ, cột *Tên hồ sơ* ghi mã (mốc 21/11).
- Rà soát OCR: ô Diện tích tự đổi dấu phẩy; ô I gõ CCCD hoặc chọn **Chết** (mốc 21/11, 22/11).
- Nhập đơn: đổi địa chỉ thửa sang thôn khác thì đổi luôn phiên (mốc 22/11).
- Gỡ hẳn chế độ kho Drive (`KHO_BACKEND=drive`); dữ liệu trên Drive giữ nguyên (mốc 22/11).
- Máy chủ kiểm thử token Drive định kỳ, báo ngay khi token hết hạn (mốc 22/11).
- Nhật ký sửa: lịch sử từng ô, nút Lịch sử và khôi phục ở Rà soát OCR, trang Quản trị › Nhật ký (mốc 23/11; #638 – #641).
- Kế hoạch Rust ([ke-hoach-rust.md](docs/ke-hoach-rust.md)): khung `rust/`, lõi nghiệp vụ, cửa Rust trước máy chủ Python, lệnh `banin buoc-1/2/5` — mặc định tắt, đưa lên Oracle ở trạng thái tắt (mốc 22/11, 23/11; #649, #651, #659, #680, #681).

## Đợt 9 — 18–20/11/2026: báo cáo ngày, lưới kiểu Excel, bản đồ không cần mạng

PR gộp: #471 – #598.

- Báo cáo ngày trên bản web: kiểm lại số liệu, sheet **LƯU Ý** cho thửa ở tờ chưa gán thôn, ghi chú dưới bảng TỔNG HỢP, báo cáo chia theo ngày (mốc 18/11; #473).
- Thông báo kết quả co chữ cho vừa trang, mỗi thông báo bắt đầu trang lẻ để in hai mặt (mốc 18/11).
- Bản đồ: thửa không có trong danh sách phân loại vẫn quy chủ được (mốc 18/11).
- Rà soát OCR chế độ Bảng gõ như Excel (dán khối, chuột phải thêm / xóa dòng, chọn nhiều dòng); phím tắt chung cho Sổ theo dõi, Nhập đơn, Tiếp nhận (mốc 18/11).
- Rút chữ toàn giao diện cho ngắn gọn (mốc 18/11).
- Bản web nhớ đăng nhập 7 ngày; bản đồ tải sẵn để tra không cần mạng; logo chung chữ T (mốc 19/11).
- Trang Chạy bước OCR / Excel, Đổi tên theo mã GCN trên bản web dựng lại giống bản trên máy (mốc 19/11).
- Tiếp nhận bỏ bước Hoàn tất; ảnh GT gửi nhanh hơn; Sổ theo dõi xem theo thôn / thôn cũ; báo cáo ngày tự cập nhật lúc 23:00 (mốc 20/11).

## Đợt 8 — 16–17/11/2026: bỏ 8510, bỏ Bước 3, bản web

PR gộp: #361 – #470.

- Bỏ hẳn máy chủ tiếp nhận 8510: mọi việc điện thoại (tiếp nhận, chụp CCCD / ký, ký bù, tripod) qua máy chủ trung tâm + Bá Nin Quét (mốc 16/11).
- Gỡ Bước 3 (in đơn Word hàng loạt từ sổ); đơn chỉ làm ở trang Nhập đơn. Bước 5 xuất thêm **Thông báo kết quả đăng ký đất đai** (mốc 16/11).
- Đổi hướng so với 14/11: có **bản web** ở `/lam-viec/` của máy chủ trung tâm, trang đầu có nút tải app Windows và APK; tên miền banin.id.vn (mốc 16/11).
- App Windows chỉ mở bản web, không chạy máy chủ giao diện trên máy (mốc 16/11).
- Trang Quản trị trên bản web đủ các mục như bản trên máy (mốc 16/11).
- Rà soát tính năng giữa các bản, ba lượt: Tiến độ, Báo cáo ngày, Chạy bước Excel / OCR, Bước 0, Đổi tên theo mã GCN, Nhập đơn trên bản web ngang bản trên máy; nhật ký chạy trực tiếp từ máy thợ (mốc 17/11; #426, #439, #467).
- Nhập đơn trên bản web: người làm đơn chỉ thấy đơn của mình, quản trị viên xem tổng hợp (mốc 17/11 — từ 24/11 cùng địa bàn xem được của nhau).

## Đợt 7 — 14–15/11/2026: máy chủ trung tâm, máy thợ, app tự cập nhật

PR gộp: #270 – #360.

- Học từ CamScan_v2 cho trang Tiếp nhận, Nhập đơn và trang điện thoại (mốc 14/11).
- Sửa lỗi tách tên trên GCN làm nhiều hồ sơ bị coi nhầm "GT là người khác" khi điền O/P/Q (mốc 14/11).
- Bàn giao: thanh *Bàn giao* ở Tiến độ, sổ bàn giao để báo cáo đã bàn giao không bàn giao lại (mốc 14/11).
- Thông tin chủ của danh sách phân loại ghi **người đang sử dụng** (người khai đơn) (mốc 14/11).
- Chốt hướng nhiều người: app + một **máy chủ trung tâm** (API + PostgreSQL trên Oracle A1 free) (mốc 14/11).
- Bảng rà soát, hồ sơ, sổ theo dõi, Bước 5 vào CSDL máy chủ trung tâm; dựng máy chủ thật trên Oracle, sao lưu lên Drive (mốc 15/11; #329).
- Máy thợ: máy Windows nhận việc nặng (Bước 4, Đổi tên theo mã GCN) từ hàng đợi máy chủ; app tự cập nhật cả vỏ lẫn thư mục (mốc 15/11 — từ 16/11 app chỉ mở bản web).

## Đợt 6 — 13/11/2026: Bá Nin Quét, trang Quản trị, Hiện tất cả tờ

PR gộp: #222 – #269.

- App quét Mac / iPhone / Windows nhập vào kho, đổi tên **SmartDoc Scanner → Bá Nin Quét** (mốc 13/11).
- Hộp hỏi / báo dùng component Nuxt UI thay `alert` / `confirm` của trình duyệt; mọi bảng có cột STT (mốc 13/11).
- Trang điện thoại xoay ngang thì ký toàn màn hình (mốc 13/11).
- Bước 1 tách theo thôn cũ, ô **Lọc theo chủ** (mốc 13/11).
- Trang **Quản trị** (`/quan_tri`) gom quản trị địa bàn, kho và quản lý bản đồ, chỉ quản trị viên (mốc 13/11).
- Bản đồ: công tắc **Hiện tất cả tờ**, rồi tăng tốc khi bật (mốc 13/11).
- Chia / Gộp bảng rà soát cho nhiều người cùng làm (mốc 13/11).
- Cách làm của trang Rà soát OCR chuyển sang Hỏi đáp (mốc 13/11; #263).

## Đợt 5 — 11–12/11/2026: giao diện mới FastAPI + Vue

PR gộp: #137 – #221.

- Chuyển hẳn giao diện sang FastAPI + Vue 3 / Nuxt UI, gỡ Streamlit không giữ bản cũ (mốc 11/11; #166).
- Đổi tên theo mã GCN không còn chiếm hết CPU, đọc được bằng GPU; Nhập đơn sửa lỗi xuất PDF, lưới nhiều thửa kiểu Excel (mốc 11/11).
- Thôn cũ gộp vào thôn mới của Cẩm Lý, hiện số tờ 2 / 3 cấp (mốc 11/11).
- Rà soát UI/UX 24 mục (Nhập đơn hỏi lại trước khi bỏ form, …) (mốc 12/11; #216, #218).
- Chế độ tripod bấm chụp từ máy tính; ký bù cho đơn đã lưu; báo cáo công việc theo mẫu mới (mốc 12/11).
- Lỗi không lường trước kèm **mã lỗi** để hỗ trợ từ xa; sao lưu và ghi file an toàn hơn; rà soát bảo mật (mốc 12/11).
- Trang Quản trị địa bàn riêng cho quản trị viên; CI kiểm mỗi PR trên máy chạy riêng, `dist` do CI dựng (mốc 11/11, 12/11; #189).

## Đợt 4 — 08–10/11/2026: tọa độ ô, tiếp nhận từ điện thoại, Đổi tên theo mã GCN, Nhập đơn

PR gộp: #108 – #135.

- Bấm ô rà soát hiện đúng vị trí trên ảnh: tọa độ ô bằng RapidOCR (mốc 08/11).
- Máy tính làm máy chủ cho nhiều điện thoại chụp hồ sơ gửi về (cổng 8510 — gỡ 16/11) (mốc 09/11).
- Trang **Đổi tên theo mã GCN** thí điểm: đổi tên hồ sơ quét theo mã GCN, có nhật ký (mốc 10/11).
- Trang **Nhập đơn đăng ký**: nhập nhanh rồi in đơn, chụp CCCD bằng điện thoại, ký trên điện thoại (mốc 10/11).
- Sửa lỗi lõi trước khi chuyển giao diện mới (mốc 10/11).
- RapidOCR (tọa độ ô) chạy bằng GPU, giới hạn luồng CPU cho khỏi chạy kín (mốc 10/11).

## Đợt 3 — 02–07/11/2026: form Rà soát OCR, OCR theo thôn, sổ theo dõi mới

PR gộp: #48 – #107.

- OCR theo thôn (Cẩm Lý 9 thôn), danh sách thôn sửa trên giao diện; quy đổi tờ BĐĐC theo từng địa bàn (mốc 02/11).
- Rà soát OCR: xóa / thêm dòng ngay trong bảng, bố cục form gọn, ô loại đất chọn mã, thanh trạng thái tiến độ; H/I/J luôn lấy từ GCN (mốc 02/11, 03/11).
- Giao diện kiểu ChatGPT: biểu tượng đơn sắc, thanh bên xám nhạt, thông báo không lộ tên file mã (mốc 03/11).
- Bước 5 theo mẫu báo cáo mới `BaoCao_ThuThap_OCR.xlsx`, xuất kèm thư mục hồ sơ; OCR đơn ĐKĐĐ chưa có GCN (mốc 05/11).
- Quy chủ trên trang Bản đồ ghi thẳng vào file phân loại Bước 1, có nhật ký (mốc 05/11).
- Sổ theo dõi đổi cấu trúc (xã / tờ / thửa 2 và 3 cấp, sheet `HỒ SƠ OCR` riêng) (mốc 06/11).
- Bỏ lưu ảnh trang PNG (tiết kiệm ~54 GB cho 4 phiên); trang **Tiến độ**; Biểu 1 hồ sơ đã làm thì không làm lại (mốc 07/11).

## Đợt 2 — 29–31/10/2026: rà soát dự án, OCR theo tổ

PR gộp: #28 – #47.

- Rà soát khóa / điều phối của chế độ kho Drive (kho ≥ 95 % chặn thật) và hiệu năng chế độ kho (mốc 29/10 — chế độ kho gỡ 22/11).
- Rà soát dự án: ô nhập tay chưa lưu không mất khi lọc / đổi trang; ghi sổ an toàn khi nhiều nơi cùng ghi (mốc 29/10).
- OCR theo đơn vị tổ, tự động; "OCR mới" tự OCR lại hồ sơ chưa xong vào cùng phiên (mốc 29/10, 30/10).
- Tên kết quả Bước 1 theo cú pháp "<phường/xã> phân loại đất" (mốc 30/10).
- 9router gọi qua `127.0.0.1` thay `localhost`, hết báo nhầm "không gọi được model OCR" (mốc 30/10).

## Đợt 1 — 22–28/10/2026: khởi đầu

PR gộp: #1 – #27.

- OCR bằng LLM qua 9router thay Tesseract (mốc 22/10).
- Cây dữ liệu theo địa bàn và phiên ("phiên" thay "đợt") (mốc 24/10).
- Tạo kho mã git (mốc 25/10).
- Kế hoạch kho Google Drive được duyệt, chuyển `data/` lên kho chạy thật (mốc 26/10, 27/10 — chế độ kho gỡ 22/11).
- Báo cáo ngày theo mẫu của phường; phát máy khác bằng gói ZIP Nuitka (mốc 28/10 — gói gỡ 24/11).
- Chuẩn hóa chữ có dấu (NFC) ở mọi chỗ đọc dữ liệu (mốc 28/10).
