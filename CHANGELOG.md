# Changelog

Mọi thay đổi đáng chú ý của Bá Nin ghi ở đây, mới nhất ở trên. Nội dung rút từ
[docs/nhat-ky-thay-doi.md](docs/nhat-ky-thay-doi.md) (nhật ký theo đợt, nguồn từ bảng mốc
quyết định ở [docs/bao-tri.md](docs/bao-tri.md)); chi tiết từng đợt xem file đó.

Dự án chưa phát hành theo số version (không có tag version), nên các mục dưới đây giữ
theo **đợt làm việc** như nhật ký gốc, không tự đặt số version. Khi dự án chốt version
phát hành, mục mới ghi theo version đó ở đầu file.

Quy tắc tách file: khi file này dài quá khoảng 500 dòng hoặc 50 KB, giữ `Unreleased`
gần nhất ở đây, chuyển phần cũ sang `docs/changelog/` (một file cho mỗi version, hoặc
theo năm/khoảng ngày nếu chưa có version) và để lại mục lục liên kết ở cuối file.
Đã tách lần đầu 20/12/2026 (Đợt 1–18 sang `docs/changelog/2026.md`). Tách lần hai
28/12/2026 (#1674 phần 2) khi file tới 5.596 dòng / 354.270 byte: file này giữ mục
`Unreleased` ngày 28/12/2026, mục 23–27/12/2026 chuyển nguyên văn sang
[docs/changelog/2026-12-23-den-27.md](docs/changelog/2026-12-23-den-27.md), mục tới
22/12/2026 và Đợt 19 chuyển nguyên văn sang đầu
[docs/changelog/2026.md](docs/changelog/2026.md). Không xóa lịch sử, chỉ chuyển chỗ.

Từ 29/12/2026, bỏ `changelog.d/` (Walter chốt: chủ yếu cho Walter xem đã làm gì, ghi issue/PR/comment là đủ);
file này giữ lịch sử tới mốc đó, không ghi thêm mục mới.

## [Unreleased]

- Tên tiếng Anh đợt 159 (#1045, 28/12/2026): đổi identifier cấp module `ui/core/chia_gop_ra_soat.py` sang tiếng Anh (`SPLIT_TAB`/`SPLIT_DIR`/`BASE_FILE`/`SPLIT_FILE`/`COMPARE_COLUMNS`/`COLUMN_LABELS`/`BASE_SOURCE`/`MAIN_SOURCE`/`DELETE`/`KEEP`, `cell_value`/`cells_equal`/`display_text`/`table_records`/`_validate_assignments`/`filter_table`/`read_split_header`/`split_session`/`list_splits`/`split_json`/`mark_merged`/`base_candidates`/`display_time`/`base_path`/`compare_tables`/`table_label`/`result_json`/`summarize_list`/`unresolved_choices`/`write_plan`/`apply_merge`/`write_merge_log`), cập nhật caller `trung_tam/chia_gop.py`, `routers/ra_soat_chia_gop.py`, test chia/gộp + sổ sách Rust, ánh xạ ca parity `ca_ui.py` (tên ca/golden giữ nguyên) và comment Rust nhắc tên cũ. Giữ nguyên giá trị `_CHIA`/`chia`/`goc.xlsx`/`chia.json`/`goc`/`chinh`/`xoa`/`giu`, khóa JSON/API/DB, route, chuỗi hiển thị, tham số hàm.
- I18n đợt 87 (#1046, 28/12/2026): câu kết quả lưu/thêm/xóa dòng và khôi phục lịch sử (ô/dòng/cả lượt) ở Rà soát OCR máy chủ trả nay hiện theo ngôn ngữ qua 17 khóa `rs.tb_*` vi/en + helper `nhanThongBaoRaSoat` — mã dòng giữ nguyên, số định dạng theo ngôn ngữ, câu lạ nguyên văn, vi nguyên văn cũ. Không đổi API/DB.

- Tách CHANGELOG + nhật ký đợt 23–28/12 (#1674 phần 2, 28/12/2026): file chính giữ mục 28/12/2026 + mục lục, mục 23–27/12 chuyển nguyên văn sang `docs/changelog/2026-12-23-den-27.md`, mục tới 22/12 và Đợt 19 sang đầu `docs/changelog/2026.md`; `docs/nhat-ky-thay-doi.md` thêm Đợt 21 (23–28/12/2026). Không xóa lịch sử, không đổi mã/API; test khoá tài liệu thêm allowlist cờ Chromium `--no-sandbox` mà Đợt 21 nêu (#1033).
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

## Mục lục phần cũ

- [Unreleased 23–27/12/2026](docs/changelog/2026-12-23-den-27.md) — chuyển nguyên văn 28/12/2026 (#1674 phần 2).
- [Unreleased tới 22/12/2026 + Đợt 19 + Đợt 1–18](docs/changelog/2026.md) — Đợt 1–18 chuyển 20/12/2026, phần còn lại chuyển 28/12/2026.
