# Phần Rust

Workspace của việc chuyển dần sang Rust ([docs/ke-hoach-rust.md](../docs/ke-hoach-rust.md)). Mỗi phần nghiệp vụ một crate thư viện trong `crates/`, kèm nhị phân khi có lệnh để gọi; chỉ tạo crate khi có mã.

| Crate | Làm gì | Bản Python |
|---|---|---|
| `crates/loi` | Lõi nghiệp vụ thuần, không đọc ghi: chữ, mã, tờ / thửa, quy đổi tờ, địa chỉ 2 cấp, ngày, số, nhãn và hình học bản đồ; đọc chữ thẻ / GCN / đơn ĐKĐĐ và dựng dòng BIEU 01 (mục *Lõi nghiệp vụ*) | `scripts/config.py`, `scripts/ocr`, `scripts/ban_do`, `ui/core` — bảng hàm ở `crates/loi/ca/ca.py` |
| `crates/xlsx` | Đọc / sửa / tạo file xlsx cho mọi bước Excel (mục *Thư viện xlsx*) | openpyxl, `scripts/excel_io.py` |
| `crates/buoc_1` | Phần tính của Bước 1: tiêu đề hai dòng, gộp / loại trùng, lọc thu hồi / UBND / đã xử lý, phân loại, các sheet PHAN_LOAI_DAT (ô, kiểu, gộp, độ rộng, danh sách chọn), tách theo thôn / thôn cũ; câu in, mã thoát, phan_loai.json. Không đọc ghi file — lệnh `banin buoc-1` đọc ghi (mục *Bước 1*) | `scripts/1_process_land_data.py` |
| `crates/bao_cao_5` | Báo cáo Bước 5: cổng kiểm mẫu, điền BIEU 01 / "Chưa đạt chuẩn" / DoiChieu, kiểm bản tính lại (mục *Báo cáo Bước 5*) | `scripts/ocr/excel_report.py` |
| `crates/buoc_2` | Phần tính của Bước 2: đọc nguồn / sổ cũ từ bảng ô (theo cách `pd.read_excel` hiểu ô), ghép, xung đột, sổ ghi ra dạng mô tả sheet, quy tắc đánh dấu của Bước 5 trên sổ dòng (máy chủ) hay bảng ô, `main()` một lượt; lệnh `banin buoc-2` đọc ghi file ([crates/buoc_2/README.md](crates/buoc_2/README.md)) | `scripts/2_gcn_tracker.py` |
| `crates/buoc_5` | Phần tính của Bước 5: ghép JSON hồ sơ với bảng rà soát, lọc đã làm / bàn giao, tách đạt chuẩn, dựng cập nhật sổ theo dõi, kế hoạch xuất thư mục hồ sơ, câu in và mã thoát của `main()` (mục *Bước 5: phần tính*) | `scripts/5_export_ocr_report.py` |
| `crates/bao_cao_ngay` | Phần tính của báo cáo công việc hằng ngày: số liệu lũy kế từng thôn, nội dung từng sheet (mẫu, điền, khung, ba sheet phụ, đọc lại cho trang) thành danh sách sửa ô cho crate `xlsx` (mục *Báo cáo ngày*) | `scripts/bao_cao_ngay.py` (trừ đọc ghi file, LibreOffice, lịch) |
| `crates/so_sach` | Sổ sách xlsx: bảng rà soát (đọc, tạo, sửa ô, thêm dòng tay, xóa dòng, nối dòng Bước 4), sổ bàn giao (ghi), nhật ký quy chủ và áp vào PHAN_LOAI_DAT.xlsx, chia bảng rà soát thành ZIP (mục *Sổ sách xlsx*) | `scripts/ocr/review.py`, `scripts/ban_giao.py`, `scripts/quy_chu.py`, `ui/core/chia_gop_ra_soat.py` |
| `crates/docx` | Sửa thẳng file Word: gói zip, cây XML, đoạn / run / bảng / ảnh / section, cùng kết quả với các hàm python-docx mà dự án dùng (mục *File Word*) | python-docx |
| `crates/don` | Đơn ĐKĐĐ, Thông báo kết quả, gộp, HTML xem trước, sổ số thông báo | `scripts/don_word.py`, `scripts/thong_bao_kq.py`, `ui/core/don_dang_ky.py` |
| `crates/py` | Module Python `banin_loi` (PyO3, ABI ổn định từ Python 3.12) gọi `crates/loi`, `crates/bao_cao_5`, `crates/so_sach`, `crates/don`, `crates/anh`, `crates/ocr` | `scripts/loi_rust.py`, `scripts/loi_rust_tep.py`, `scripts/anh_rust.py`, `scripts/ocr_rust.py` chọn bản |
| `crates/anh` | Ảnh của Tiếp nhận / Nhập đơn, Rust thuần: dò 4 góc GCN / thẻ, nắn, chiều thẻ, làm rõ thẻ, QR CCCD, thumbnail, xoay EXIF (mục *Ảnh và OCR*) | `scripts/may_chu/cat_giay.py`, `cccd.py`, `nan.py` |
| `crates/ocr` | RapidOCR (PP-OCRv6) qua onnxruntime nạp động — CPU, CUDA, DirectML; lệnh `banin-ocr`. Không thuộc `default-members` (cần glibc) | `scripts/ocr/toa_do.py` (`khung_dong`) |
| `crates/cau_hinh` | Cây dữ liệu và cấu hình địa bàn (`CauHinh` là tham số, không có biến toàn cục): đường dẫn, địa bàn đang chọn, `dia_ban.json` / `thon.json` / `bo_ban_do.json`, phiên, JSON kiểu Python trùng byte, đã làm, sổ bàn giao (đọc), tình trạng, tên file hồ sơ quét (mục *Cấu hình và lệnh*) | `scripts/config.py`, `da_lam.py`, `ban_giao.py`, `tinh_trang.py`, phần tên file của `ocr/ingest.py`, `excel_io.load_values` |
| `crates/banin` | Lệnh `banin buoc-0`, `buoc-1`, `buoc-2`, `buoc-5`, `bao-cao-ngay`, `tinh-trang`: cùng tham số, nhật ký, mã thoát, file ra với script; đầu vào chưa chắc làm trùng thì nhường bản Python (mã 75); mặc định tắt | `scripts/0_kiem_tra.py`, `1_process_land_data.py`, `2_gcn_tracker.py`, `5_export_ocr_report.py`, `bao_cao_ngay.py`, `tinh_trang.py`; `scripts/lenh_rust.py` chọn bản |
| `crates/may_chu` | Cửa `banin-may-chu` trước máy chủ trung tâm: tuyến đã chuyển thì Rust trả lời, còn lại chuyển tiếp sang Python (GĐ4, **chưa bật**; mục *Cửa máy chủ*) | `trung_tam/` |
| `crates/phu_phan_loai` | Lệnh `banin-phu-phan-loai <vào.xlsx> <quy_chu.json> <ra.xlsx>`: phủ quy chủ / hồ sơ lên danh sách phân loại ([docs/may-chu-trung-tam.md](../docs/may-chu-trung-tam.md) mục 5n) | `trung_tam/phan_loai_phu.py` |

## Quy tắc

- Phiên bản thư viện khai ở `[workspace.dependencies]` của `Cargo.toml`, crate dùng `<tên>.workspace = true`; `Cargo.lock` theo git.
- Cấm `unsafe`, `unwrap`, `expect`, `panic!` trong mã chạy thật (`[workspace.lints]`); test thì được (`clippy.toml`).
- Ưu tiên crate thuần Rust: có crate dựng mã C thì hết dựng chéo được như dưới.
- Câu lỗi không mang giá trị ô (họ tên, CCCD): vào nhật ký máy chủ. Riêng `crates/loi` trả `Loi::GiaTri` với đúng câu của bản Python (câu cho người dùng).
- `serde_json` bật `float_roundtrip`: mặc định đọc số thực lệch tới một đơn vị cuối so với Python.

## Dựng và kiểm

Đường dẫn dự án có dấu hay làm hỏng bước dựng: đặt `CARGO_TARGET_DIR` ra chỗ không dấu (ví dụ `C:\Users\<người>\dev\rust-target\banin`).

```text
cd rust
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cargo build --release
cargo build --release -p banin_loi_py
cargo build --release -p ocr          # lệnh banin-ocr
```

`banin-ocr --ort <onnxruntime.dll | libonnxruntime.so> --mo-hinh <thư mục mô hình của gói rapidocr> [--may cpu|cuda|dml] [--luong N] [--cuda <thư mục>] [--cudnn <thư mục>] <ảnh…>`: mỗi ảnh một dòng JSON `{"tep", "dong": [[chữ, x0, y0, x1, y1, điểm], …], "ms"}` (mục *Ảnh và OCR*).

`cargo build` trần không dựng `crates/py` và `crates/ocr` (`default-members`): cdylib không dựng được cho musl tĩnh, onnxruntime nạp động cần glibc. CI chạy lại cả bốn và dựng hai nền dưới mỗi khi PR đổi `rust/**` (`.github/workflows/rust.yml`, trên máy chạy riêng Windows — [docs/bao-tri.md](../docs/bao-tri.md) mục 3b).

**Máy Oracle (Ubuntu 24.04 ARM64)** — dựng ngay trên Windows / Linux x64, không cần trình liên kết ngoài (`.cargo/config.toml` dùng `rust-lld` đi kèm Rust; musl tĩnh nên chạy được trên mọi Linux ARM64):

```text
rustup target add aarch64-unknown-linux-musl
cargo build --release --locked --target aarch64-unknown-linux-musl
```

File ra ở `<CARGO_TARGET_DIR>/aarch64-unknown-linux-musl/release/`: `banin`, `banin-phu-phan-loai`, `banin-may-chu`.

**Đưa lên máy chủ:** không dùng file dựng ở máy quản trị nữa — bấm *Run workflow* của `rust.yml` trên `main` (từ 23/11/2026 job này chỉ chạy khi bấm tay vì máy `ubuntu-24.04-arm` của GitHub tính phí với kho riêng tư — kiểm thường chạy trên máy chạy riêng), job *module Python ARM64, bộ Oracle* dựng cả bộ: ba nhị phân musl trên, `libbanin_loi.so`, `crates/loi/ca/` (để máy chủ chạy lại `ca.py so`), `NGUON` (commit, mã cây `rust/`), `SHA256SUMS`; chạy thử ngay trên máy đó và để ở Artifacts 90 ngày tên `banin-rust-oracle-<12 ký tự đầu git rev-parse HEAD:rust>`. `dua_len.py … --rust-ci` tải đúng bộ của cây `rust/` đang đưa lên, kiểm rồi gửi kèm; máy chủ cài vào `/opt/banin/rust/<bản>/` ở trạng thái tắt, bật / tắt / lùi từng phần bằng `sudo banin-van-hanh rust …` ([docs/quan-tri-may-chu.md](../docs/quan-tri-may-chu.md) mục 7). Thêm tệp vào bộ: sửa bước *gói và chạy thử bộ Oracle* của `rust.yml`, `BO_RUST` (`dua_len.py`) và `NHI_PHAN` (`van_hanh.py`) cùng lần — `tests/may_chu_trung_tam/test_trien_khai_rust.py` báo khi lệch. Cách cũ `dua_len.py … --rust <banin-phu-phan-loai>` (một file dựng ở máy quản trị) vẫn chạy.

## So với bản Python

`tests/may_chu_trung_tam/test_phu_rust.py` chạy hai bản trên cùng file giả rồi so bằng `trung_tam/so_xlsx.py` (cần nhị phân đã dựng: tìm ở `TRUNG_TAM_PHU_RUST`, `CARGO_TARGET_DIR`, `rust/target`; không có thì bỏ qua). So tay hai file:

```text
python -X utf8 -m trung_tam.so_xlsx <a.xlsx> <b.xlsx>
```

Chỉ in vị trí và loại lệch, không in giá trị ô — dùng được với file thật.

**GĐ3 (Bước 1, 2, 5, báo cáo ngày):** bộ ca dữ liệu giả và bộ so cả lệnh — mã thoát, log, cây file, xlsx từng ô, docx, JSON — ở [tests/so_buoc/](../tests/so_buoc/README.md). Nhị phân `banin` nhận `buoc-1 | buoc-2 | buoc-5 | bao-cao-ngay` với cùng tham số script (đã có `buoc-1`, `buoc-2` — mục *Cấu hình và lệnh*); `BANIN_LENH_RUST_TEP=<nhị phân> python -X utf8 tests/so_buoc/so_hai_lenh.py --buoc 1 2`.

## Lõi nghiệp vụ: `crates/loi`, `crates/py`

Cùng đầu vào thì cùng kết quả với bản Python ở mọi ca; chỗ Python và Rust khác nhau (khoảng trắng, `\d`, `\w`, `isdigit`, `casefold`, `round`, `sum`, `float()`, thứ tự set…) ghi ở đầu `crates/loi/src/py.rs` và `tap.rs`. Cấu hình địa bàn là tham số, không có biến toàn cục. Đầu vào không chắc làm trùng (số quá 18 chữ số, "²" ở chỗ cần số, tên file có dấu đường dẫn, tọa độ quá lớn…) trả `Loi::KhongChac`, bên Python chạy bản cũ.

**Đọc giấy tờ** (`trang`, `the`, `gcn`, `bang_gcn`, `chu_gcn`, `don`, `quy_tac`, `dong`): kết quả là `gia::V` — dict lồng nhau giữ thứ tự khóa như bản Python, vì JSON hồ sơ và dòng rà soát dùng thẳng. Mẫu `re` chép nguyên văn vào `mau!(TEN, r"…", "cờ")`; `mau.rs` đổi `\s` `\w` `\b` `$` và IGNORECASE cho đúng nghĩa Python, vị trí tính theo ký tự, mẫu có nhìn trước / sau chạy bằng fancy-regex (đã tắt phần tối ưu của nó) sau khi lọc bằng crate regex. `$` ở cuối đoạn nhìn trước viết `\n?\z`. Trang có tọa độ từ (Tesseract) mà cần đọc lại dòng tên thì nhường bản Python.

**Quy tắc của `ui/core`** (`ui_core/`: trang Rà soát OCR, Sổ theo dõi, chia / gộp bảng rà soát, Đối chiếu chủ và tự điền chủ khi lưu đơn, lọc văn bản OCR, Bản đồ, log đọc DGN, Tiến độ, ô form Nhập đơn): dòng, bản ghi là dict của `gia::V` cùng khóa và thứ tự khóa với bản Python. `V` không có datetime và set nên trong V chúng là dict một khóa `{"$gio": iso}`, `{"$s": […]}` (như file ca). FormSai / LoiForm (lỗi gắn với một ô) là `ui_core::LoiO`, ra Python thành `banin_loi.LoiO` (ValueError có thuộc tính `truong`). `ui_core::cua::goi(tên, tham số)` gọi theo tên ca với tham số dạng V — `cargo test` và module dùng chung, mỗi tên ca là một hàm của `banin_loi`. Hàm đọc ghi file (xlsx, JSON, ZIP, ảnh, PDF) ở lại Python; phần tính của `chia_gop_ra_soat.ap_dung` tách ra `ke_hoach_ghi` để có bản Rust.

**Bộ ca** (`crates/loi/ca/`, dữ liệu giả): `sinh.json` (ca biên, ca ngẫu nhiên; trang giấy tờ lấy từ `thu.json` rồi làm hỏng chữ) và `thu.json` (lời gọi thu từ bộ pytest), mỗi ca là [tham số, kết quả bản Python]; hàm của `ui/core` ở `sinh_ui.json` / `thu_ui.json` (`ca_ui.py`: tên ca → hàm, tham số của ca ↔ tham số thật; `sinh_ui.py` sinh ca). `cargo test` so bản Rust, `tests/test_loi_rust.py` so cả bản Python lẫn module `banin_loi`. Sửa một hàm Python đã chuyển thì test báo ca lệch: sửa cả bản Rust, rồi

```text
python -X utf8 rust/crates/loi/ca/sinh_ca.py
PYTHONPATH=rust/crates/loi/ca python -X utf8 -m pytest tests -q -p ca      # thu lại, khoảng 17 phút; chỉ khi cần ca mới
python -X utf8 rust/crates/loi/ca/sinh_ca.py loc
python -X utf8 rust/crates/loi/ca/sinh_ui.py                                  # hàm của ui/core
BANIN_CA_THU=ui PYTHONPATH=rust/crates/loi/ca python -X utf8 -m pytest tests -q -p ca   # thu lời gọi hàm ui/core → thu_ui.json
python -X utf8 rust/crates/loi/ca/sinh_ui.py loc
```

Chạy lại mọi ca bằng một module đã dựng, chỉ cần Python trần: `python -X utf8 rust/crates/loi/ca/ca.py so <file .dll / .so>`. So hàm `ui/core` trên dữ liệu thật của một địa bàn (chỉ đọc, chỉ in tên hàm và số đếm): `python -X utf8 rust/crates/loi/ca/so_that_ui.py <thư mục data> <tỉnh/xã> <file module>`.

**Bật ở máy** (mặc định tắt): đặt rồi khởi động lại chương trình Python.

| Biến | Giá trị |
|---|---|
| `BANIN_LOI_RUST` | `0` / không đặt: bản Python, hàm không bị bọc. `1`: bản Rust. `so`: chạy cả hai, trả bản Python, ghi tên hàm và số lần lệch (hàm ghi file: số chỗ lệch; không ghi giá trị) |
| `BANIN_LOI_RUST_TEP` | Đường dẫn file module đã dựng (`banin_loi.dll` / `libbanin_loi.so`, không phải đổi đuôi). Không đặt thì `import banin_loi` |

Hàm chỉ gắn `@loi_rust.chon` khi nhanh từ 2 lần kể cả vỏ chọn bản (khoảng 0,1 µs mỗi lời gọi); hàm quá nhỏ (`nfc`, `chuan_to`…) nhận bảng lớn mỗi lần gọi (`thon_cua_thua`, `to_thua_bddc`…), sửa tham số tại chỗ (`ap_dung_nguon_goc`, `merge_cards` — chế độ `so` chạy hai bản trên cùng đầu vào) hay tốn công đổi dict hơn công tính (`build_rows`, `ly_do_xem_lai`, `classify`…) có bản Rust và ca để các bước sau gọi thẳng, chưa nối vào Python. Hàm `ui/core` đã nối: `ra_soat.muc_canh_bao`, `dong_json`, `vi_tri_o`, `loc_thong_tin.loc`, `ban_do.tim_theo_chu` (đo trên dữ liệu thật Cẩm Lý 23/11/2026, kể cả đổi kiểu: nhanh 10,5 / 6,1 / 6,8 / 3,6 / 3,3 lần); hàm theo từng ô (`check_rules`, `khoa_tim`, `gia_tri_widget`) và `sap_xep` qua module chậm hơn nên chưa nối.

**Dựng cho máy Oracle** (Ubuntu 24.04 ARM64): module phải liên kết glibc của Python đang chạy nên không dùng musl. Job `module Python ARM64, bộ Oracle` của `rust.yml` (chỉ khi bấm *Run workflow* trên main — máy này tính phí) dựng trên máy `ubuntu-24.04-arm`, chạy lại mọi ca bằng Python 3.12 rồi đưa vào bộ Oracle (mục *Dựng và kiểm*); trên máy chủ bật bằng `sudo banin-van-hanh rust bat loi|don [so|1]` (đặt `BANIN_LOI_RUST` / `BANIN_DON_RUST` trong `/etc/banin/rust.env`, `BANIN_LOI_RUST_TEP` trỏ sẵn `/opt/banin/rust/hien_tai/libbanin_loi.so`). Từ Windows mã biên dịch được (`--target aarch64-unknown-linux-gnu`) nhưng thiếu bộ liên kết kèm thư viện glibc ARM64 nên chưa ra file.

## Ảnh và OCR: `crates/anh`, `crates/ocr` (GĐ5)

Từ hai thử nghiệm `thu-nghiem/anh` và `thu-nghiem/ocr` (đọc README của chúng cho cách viết lại số học OpenCV 5 / Pillow 13 / RapidOCR 3.10 và lý do từng chỗ). Bản Python là chuẩn; công tắc mặc định tắt.

- **`anh`** (thuần Rust, dựng được `aarch64-unknown-linux-musl`; phụ thuộc `image`, `rxing`): `goc_tu_do` (`cat_giay.goc_tu_do`: `tim_gcn`, `_the_kin_khung`, `cccd.tim_the` gồm LSD, GrabCut, bám mép, bù tỉ lệ), `xoay_the`, `lam_ro_the`, `doc_qr`, `nan` (`nan.nan`, BICUBIC của Pillow), `thumbnail`, `pil::mo` (mở + xoay EXIF). Ảnh vào là điểm ảnh đã giải nén.
- **`ocr`** (phụ thuộc `ort` =2.0.0-rc.15, `load-dynamic` + `api-31`: không tải gì lúc dựng, không mã C): `MayDoc::nap(CauHinh)` nạp thư viện onnxruntime theo **đường dẫn tuyệt đối** (để Windows tự tìm thì có thể vớ onnxruntime 1.17 của System32) và ba mô hình của gói `rapidocr`; `khung_dong` = `toa_do.khung_dong` (thu về cạnh 1.400 như `Image.thumbnail`, lọc điểm 0,5, làm tròn như `round` của Python, xếp theo y0, x0). CUDA: DLL CUDA / cuDNN nạp trước (bên Python gọi `onnxruntime.preload_dlls()`; lệnh `banin-ocr` nhận `--cuda` / `--cudnn`, nạp thêm `cudnn_engines_tensor_ir64_9.dll` mà `ort` thiếu); thiếu DLL thì báo lỗi, không lặng lẽ lùi CPU.
- **Cầu** (`crates/py/src/anh.rs`): `anh_goc_tu_do`, `anh_xoay_the`, `anh_lam_ro_the`, `anh_doc_qr`, `anh_nan`, `anh_thumbnail` nhận bytes điểm ảnh + rộng, cao; `ocr_nap` (một máy đọc mỗi tiến trình, giữ suốt tiến trình) và `ocr_khung_dong`. Mọi hàm nhả GIL khi tính. Không chắc trùng → `KhongChac`. Cũng `KhongChac` (kiểm chéo 23/11/2026): bản Rust panic giữa chừng (PanicException của PyO3 là BaseException, `except Exception` không bắt), ảnh dải hẹp bản Python ném lỗi ở `goc_tu_do` (thu về còn cạnh 0 — bản Rust từng lặp không dừng / đọc ngoài mảng), góc `anh_nan` không nằm trong 0–1 (NaN, vô cực, 1e6 làm cấp phát hỏng, dừng cả tiến trình). `nan` tính ba kênh một lượt, chia hàng cho tối đa 4 luồng: trước đó chậm hơn Pillow ~30 % (trang quét thật ~300 ms), nay nhanh hơn ~2 lần, kết quả trùng từng byte (60 trang thật).

**Hai điều kiện của thử nghiệm ảnh, cách giải:**

1. *Giải nén JPEG trùng libjpeg-turbo*: không có crate thuần Rust nào trùng (đã thử `image` / `zune-jpeg` 14 % điểm ảnh khác, `jpeg-decoder` 6 %); viết lại libjpeg-turbo (IDCT ISLOW, nội suy sắc độ, bảng YCbCr) chưa làm. **Nhường**: phía Python giải nén bằng OpenCV / Pillow như cũ rồi đưa điểm ảnh sang Rust — trên máy chủ không còn lệch do giải nén. Ghi JPEG cũng ở Python (bộ ghi của `image` to hơn 25–43 %, chậm hơn 7–8 lần). Lệnh `banin-ocr` (không có Python) giải nén bằng `image`: có thể lệch vài dòng chữ so với bản Python trên ảnh JPEG.
2. *Dò vị trí mã QR không giải được yếu hơn zxing-cpp*: **nhường**. `xoay_the` không thấy ba dòng MRZ rõ ở một phía thì chỉ tự trả lời khi giải được mã QR (vị trí lúc đó trùng zxing-cpp); không thì `KhongChac` → bản Python. Trên 179 ảnh thẻ thật: Rust tự trả lời 77, nhường 102 (nên thời gian chiều thẻ ngang bản Python). Viết bộ dò ô định vị kiểu OpenCV (đường viền lồng nhau) để bớt nhường: chưa làm. **Kiểm chéo 23/11/2026** (1.052 ảnh thẻ thật của Nhập đơn × 4 chiều): bản Rust nhường 618 lần, chế độ 1 tính hai lần nên chậm hơn bản Python ~55 % (bỏ hẳn phần mã QR, chỉ dựa MRZ: vẫn chậm hơn ~45 %), và 2 lần khác chiều bản Python (một thẻ lộn ngược: rxing giải được mã, zxing-cpp không thấy — bản Rust đúng, bản Python sai). Nên `scripts/anh_rust.py` để chiều thẻ ở bản Python cả khi `BANIN_ANH_RUST=1`; chế độ `so` vẫn so.

**Công tắc** (đặt rồi khởi động lại; module tìm như `BANIN_LOI_RUST_TEP`): `BANIN_ANH_RUST` (`scripts/anh_rust.py`, gắn ở `trung_tam/tiep_nhan.py`: `_goc_tu_do`, `_nhan_gt` / `_ghi_lam_ro`, `_the_bgr`, `jpeg_trang` — phần ảnh của đọc mã bìa) và `BANIN_OCR_RUST` (`scripts/ocr_rust.py`, bọc `toa_do.khung_dong`; thư viện onnxruntime của gói Python, hay `BANIN_ORT_TEP`). `0` / không đặt: bản Python, không nạp gì; `1`: bản Rust, lỗi / không chắc → Python; `so`: trả bản Python, chỉ đếm lệch (góc khác kết luận, góc lệch > 0,002, chiều khác, ảnh lệch > 3 ở > 0,01 % điểm; OCR: lời gọi và dòng lệch). Bảng đầy đủ: [docs/cac-buoc.md](../docs/cac-buoc.md) mục 5c. QR (`anh_doc_qr`) và `thumbnail` có trong module, chưa nối (Nhập đơn đọc QR trên máy quản trị).

**Cổng GĐ5 trên ảnh thật** (23/11/2026, máy quản trị Ryzen 9 5900HS, Windows 11, CPU; máy đang có 4–5 phiên khác dịch mã / chạy test nên thời gian chỉ để so hai bên, dao động ± 30 %). `python -X utf8 rust/so_gd5.py <data> --so-trang 40 --luong 8`: chỉ đọc `data/`, ảnh không chép ra đĩa, chỉ in số tổng hợp. Trang GT / GCN: ảnh JPEG nhúng trong trang đầu PDF hồ sơ quét, bốc ngẫu nhiên; thẻ: ảnh mặt trước / sau đã cắt của 132 đơn Nhập đơn.

| Trường (đáp án) | Số ảnh | Đúng / trùng Python – Rust | ms mỗi ảnh một luồng Python → Rust | nhiều luồng (8) Python → Rust |
|---|---:|---|---:|---:|
| Góc trang GT (`goc_tu_do`; không có đáp án: so hai bên) | 40 | cùng kết luận 40/40 (9 có góc), lệch 0 px | 2.242 → 1.107 | 461 → 298 |
| Góc trang GCN (như trên) | 40 | cùng kết luận 40/40 (0 có góc: trang quét kín) | 1.724 → 354 | 1.614 → 92 |
| Góc thẻ thật ghép nền giả (góc thật, ≤ 15 px) | 80 | đúng 63 / 63 | — | — |
| Góc GCN thật ghép nền giả (góc thật, ≤ 15 px sau khi bỏ phần nới 1,5 % xấp xỉ quanh tâm) | 40 | đúng 12 / 12 | — | — |
| Chiều thẻ `xoay_the` (thẻ đúng chiều xoay 0 / 90 / 180 / 270) | 179 | đúng 133 / 133, trùng 179/179 (Rust tự trả lời 77) | 292 → 290 (gồm nhường); kiểm chéo 1.052 ảnh: 119 → 184 (chế độ 1 gồm nhường) — chế độ 1 nay vẫn bản Python | — |
| Làm rõ thẻ `lam_ro_the` (so điểm ảnh) | 80 | 1 điểm lệch > 3 trên 155 triệu (lớn nhất 4), 0 ảnh vượt ngưỡng | 881 → 121 | 297 → 24 |
| Số CCCD từ QR (số CCCD đã lưu trong đơn) | 132 | đúng 103 / 103, cùng kết quả 130/132 | 1.593 → 136 | — |
| Chữ RapidOCR `khung_dong` (so ký tự, CPU 8 luồng onnxruntime) | 80 trang (40 GCN, 40 GT) | 1.566 / 1.566 dòng, ký tự trùng 99,998 % (1 sửa / 42.417), dòng trùng hệt cả khung và điểm 98,9 % | 3.156 → 1.659 (1 luồng onnxruntime) | 8.672 → 5.510 |
| Mã bìa `doc_ma` (mã trong tên file PDF) | 40 | đúng 32 / 32; "chắc" 25 / 25, chắc mà sai 0 / 0; cùng mã và cùng "cần kiểm" 40/40 | — | 9,53 → 8,93 s (8 luồng onnxruntime, đo xen kẽ từng trang) |

**Kết luận: cổng GĐ5 đạt trên máy Windows x86** — không trường nào đúng ít hơn bản Python, không việc nào chậm hơn — sau kiểm chéo 23/11/2026: chiều thẻ chế độ 1 chậm hơn nên để bản Python, `nan` từng chậm hơn Pillow ~30 % nay nhanh hơn ~2 lần (mục *Cầu*). Kiểm chéo trên ảnh khác bộ của tác giả: góc 230 ảnh trang thật (120 PDF, GT / GCN, cả dò chéo loại) cùng kết luận, lệch góc 0; nắn 230 trùng; làm rõ 263 thẻ + 110 trang GT không ảnh nào vượt ngưỡng; QR 132 thẻ đúng 103 / 103 như Python; RapidOCR 80 trang CPU 1.584 / 1.584 dòng, 6 dòng lệch (5 ký tự / 45.264), CUDA 40 trang 6 dòng lệch (6 / 23.666; Python với Python trùng hệt cả CPU lẫn CUDA); 240 cảnh giả biến dạng trùng hết; ảnh lạ (rỗng, rác, 1 px, dải 1–2 px, 8000 × 6000, PNG alpha / 16 bit, CMYK, EXIF xoay) không còn panic / treo. **Chưa đo trên Oracle ARM64**: chưa có `libbanin_loi.so` bản mới (job ARM của `rust.yml` chỉ chạy khi bấm tay) và gói onnxruntime aarch64 của pip có thể không kèm `libonnxruntime.so` (đặt `BANIN_ORT_TEP`); hàm toán học của glibc ARM có thể khác bit cuối (thử nghiệm ảnh mục 6).

Phần còn lại của GĐ5: Bước 4 (tiến trình con RapidOCR + LLM, `gan_khung`) và Đổi tên theo mã GCN (`doi_ten_gcn.py`: nhận loại trang, bỏ phiếu biến thể — đã chạy được qua `BANIN_OCR_RUST` vì gọi `toa_do.khung_dong`, chưa có bản Rust cả đường); `goi_y_ma` bằng Rust; `quet_the` / `cat_the` của Nhập đơn (nắn + lẹm + `_bo_goc` + `danh_gia`), `chuan_chu_ky`; bộ dò QR kiểu OpenCV; bộ ghi JPEG thuần Rust đủ tốt; nối `banin-van-hanh rust bat anh|ocr`.

**Kiểm:** `cargo test -p anh -p ocr` (số chuẩn lấy từ OpenCV / Pillow, không cần Python); `tests/test_anh_rust.py` (công tắc với module giả; dò góc, chiều thẻ, làm rõ, nắn trùng bản Python trên ảnh dựng — cần module đã dựng; bộ pytest không chạy RapidOCR thật).

## Thư viện xlsx: `crates/xlsx`

Sửa thẳng XML trong gói zip: phần không đụng tới giữ nguyên từng byte, ô không sửa chép nguyên đoạn XML. Cách hiểu ô, kiểu ô, vùng gộp, dời dòng, sao sheet theo đúng openpyxl (cả chỗ lạ); chỗ chưa làm trùng được thì trả lỗi để nơi gọi dùng bản Python.

| Phần | Có gì |
|---|---|
| `So` | mở byte xlsx / sổ mới (`So::moi`, phông và theme mặc định của openpyxl), danh sách sheet, thêm / bỏ / đổi tên / ẩn / sao sheet, tab đang mở, tính lại khi mở, tên định nghĩa, ngày sửa, ghi ra byte. `so.sheet(i)` để đọc, `so.sua(i)` → (`Sheet`, `Kieu`) để sửa |
| `Sheet` | `gia_tri` (công thức) / `gia_tri_nho` (data_only), `dong`, `dong_cuoi`, `cot_cuoi`, `pham_vi_du_lieu`; `dat`, `doi_kieu`, `chep_kieu`, `them_dong` (append), `xoa_dong` / `chen_dong` (như `delete_rows` / `insert_rows`: công thức, vùng gộp, chiều cao dòng không dời), `gop`, chiều cao dòng, độ rộng / ẩn cột, khóa khung, lọc, kiểm dữ liệu, định dạng có điều kiện "ô bằng…", ghi chú ô, trang in; phần khác của `<worksheet>` qua `khoi` / `khoi_mut` |
| `GiaTri` | cùng kiểu như `cell.value`: chữ, số nguyên, số thực, đúng / sai, ngày giờ theo định dạng số, ô lỗi, công thức. `GiaTri::tu_chu` như gán chuỗi cho ô ("=…" thành công thức, mã lỗi thành ô lỗi, ký tự điều khiển thì lỗi) |
| `Kieu`, `Doi` | styles.xml: kiểu mới = kiểu cũ + phông / nền / viền / canh lề / dạng số, không sinh trùng. `None` là ô vừa tạo (kiểu trắng của openpyxl), khác `Some(0)` là xf 0 của file |
| `doc_nhanh` (`so.dong_ro`, `so.dong_nhanh`) | đọc theo luồng: `cac_dong` = `iter_rows(values_only=True)` của sổ read_only (đệm theo `<dimension>`), `dong_nhanh` = `excel_io.dong_nhanh`, đếm công thức chưa tính |
| `excel_io` | `load_values`, gọi LibreOffice (tiến trình ngoài, chờ tối đa 300 giây, chạy lại một lần, hồ sơ riêng `r<pid>`), `chuan_hoa_ten_cot` |
| `cong_thuc`, `toa_do`, `ngay`, `xml`, `goi` | dời công thức, tọa độ, ngày của Excel, XML theo vị trí byte / cây nhỏ, gói zip |

Khác openpyxl đã biết: giữ nhiều hơn (sharedStrings, `docProps/custom.xml`, `x14ac`, phông riêng từng đoạn ở ô không sửa, kiểu ô bị gộp); ô không sửa giữ nguyên văn nên không mất như openpyxl khi ghi lại (số quá 16 chữ số, `inf`, `-0.0`, `1.0` thành `1`, ô `t="d"`, ô kiểu "trắng" `s≠0` bị openpyxl ghi bỏ `s` thành kiểu xf 0); số thứ tự `dxfId` của định dạng có điều kiện không bị đánh lại; độ rộng một cột nằm giữa dải `<col>` thì tách dải, phần tách giữ thuộc tính của dải (openpyxl ghi hai dải chồng nhau, Excel báo sửa file); dời dòng có ghi chú ô, liên kết hay vùng gộp ở đoạn dời thì lỗi; vùng gộp khổng lồ không dựng từng ô (openpyxl treo). `doc_nhanh::dong_nhanh` đọc như `iter_rows`; bản Python `excel_io.dong_nhanh` coi ô thiếu thuộc tính `s` là không có định dạng ngày dù xf 0 là ngày (lệch `iter_rows`, chưa sửa bên Python). Biểu đồ, bảng (`tableParts`), bảng xoay: giữ nguyên nhưng không có hàm sửa.

Làm giống cả chỗ lạ của openpyxl: dời công thức dùng chung theo đúng bộ tách từ của openpyxl (`cong_thuc.rs`: khoảng trắng liền nhau còn một ký tự, `Sheet1!Ten` mất tên sheet, `A1:INDEX(` / `@A1` / `A1:tax` không dời phần tên, công thức dời ra ngoài trang tính hay hỏng thì nhường); ô thiếu `r` không dời; `append` theo `_current_row`; `freeze_panes` giữ vùng chọn đầu; ưu tiên định dạng có điều kiện mới = số quy tắc + 1; không có `<calcPr>` thì không thêm (trừ sổ mới); tab đang mở là sheet ẩn thì chuyển dù sổ không sửa gì; ô trống chỉ ghi khi kiểu không "trắng" theo `has_style`.

Đầu vào độc thì nhường bản Python, không làm chết tiến trình: phần giải nén quá 256 MB (zip bom), XML lồng quá 256 tầng, dòng ngoài 1–1.048.576 / cột quá XFD, `<dimension>` giả làm `dong_ro` phải dựng quá 50 triệu ô, thực thể XML (DOCTYPE) không mở rộng. Gói mà openpyxl đọc theo cách khác cũng nhường (kiểm lúc `So::mo`): workbook / sharedStrings trong `[Content_Types].xml` khác quan hệ, styles không ở `xl/styles.xml`, .xlsm / .xltx, styles / sharedStrings sai không gian tên, phần tử lạ trong `<sheets>` / `<fonts>` / `<fills>` / `<cellXfs>`, `r:id` không thuộc không gian tên quan hệ, sheet trỏ phần không có, fontId / fillId ngoài bảng.

`tests/test_xlsx_rust.py` làm cùng việc bằng openpyxl và bằng `examples/thu.rs` rồi so từng ô (`cargo build --release -p xlsx --examples`; chưa dựng thì bỏ qua).

## Bước 1: `crates/buoc_1`

Làm trùng `main()` (chế độ phân loại) và `chay_tach_theo_thon` của script trên bảng ô trong bộ nhớ: đầu vào là sheet như openpyxl đọc (`data_only`; sổ read_only khi tách), file đã xử lý như `da_lam.doc_file` trả, cấu hình thôn / thôn cũ và danh mục loại đất là tham số; đầu ra là dòng in, mã thoát, phan_loai.json và mô tả từng sheet (`trang::Trang`: ô, kiểu, dạng số, vùng gộp, chiều cao, độ rộng, danh sách chọn, ghi chú, định dạng có điều kiện) để nối vào `crates/xlsx`. Hai pha: `phan_loai` (tới hết "✓ Sheet …") rồi `ket_thuc` (sau khi bên gọi ghi sổ và áp quy chủ). Hành vi pandas 3 / openpyxl phải làm theo (kiểu cột suy từ giá trị, nan thay None ở cột chuỗi, `.loc` trả vô hướng numpy, concat, bảng rỗng sau lọc làm bản Python chết…) ghi ở đầu `src/lib.rs`; tên cột trùng sau khi đánh số thì nhường bản Python.

**Kiểm:** `cargo test -p buoc_1` so mọi ca trong `ca/*.json` (dữ liệu giả; `ca/sinh_ca.py` sinh bằng cách gọi thẳng hàm của script qua `ca/py_b1.py`, chỉ thay phần đọc ghi file). So ngẫu nhiên hàng nghìn ca qua ví dụ `so_json`:

```text
cargo build --release -p buoc_1 --examples
python -X utf8 rust/crates/buoc_1/ca/so_ngau_nhien.py --so 3000 --hat 1
```

## Báo cáo Bước 5: `crates/bao_cao_5`

`kiem_mau` (check_template), `ghi` (write_report), `kiem_tinh_lai` (phần đọc của recalc_check; mở LibreOffice vẫn ở bên gọi). Quy tắc dòng lấy ở `crates/loi`. Lộ qua `banin_loi` (`kiem_mau_5`, `ghi_bao_cao_5`, `kiem_tinh_lai_5`), chọn bằng công tắc `BANIN_LOI_RUST` ở trên. Chế độ `so`: file Python là file thật, bản Rust ghi file tạm, so từng ô rồi xóa, nhật ký chỉ có số chỗ lệch. Mẫu không đạt, đã có file báo cáo, ngày kèm giờ ở ô, khóa lạ, liên kết ở ô trống của mẫu: nhường bản Python.

`tests/test_bao_cao_5_rust.py` so hai bản trên dữ liệu giả với mẫu trắng và mẫu khó. Đo 23/11/2026, mẫu trắng kèm 10 % dòng chưa đạt: 500 dòng 1,65 → 0,07 giây, 3.000 dòng 8,3 → 0,42 giây.

## Báo cáo ngày: `crates/bao_cao_ngay`

Chỉ phần TÍNH của `scripts/bao_cao_ngay.py`, không đọc ghi file: workbook đang sửa là `bang::So` (dựng từ bảng ô hiện có: giá trị, kiểu, vùng gộp, cao dòng, cột, khóa khung, trang in), mỗi hàm ghi (`tao_mau`, `dien_sheet_thon`, `cap_nhat_khung`, `dien_ky_tu_dong`, `dien_bao_cao`, `dung_sheet_dia_ban`, `dung_sheet_luu_y`, `ghi_nhap_tay`, `ghi_ky`) áp vào mô hình và ghi danh sách `bang::Sua` theo thứ tự (đặt giá trị / công thức, thay thành phần kiểu, gộp ô, cao dòng, rộng / ẩn cột, khóa khung, trang in, thêm / xóa / đổi tên sheet, sheet mở, tính lại khi mở) — mỗi lệnh đúng nghĩa lệnh openpyxl tương ứng, để nối vào crate `xlsx`. Nguồn số liệu (`NguonMay` / `NguonCsdl`) là trait `so_lieu::Nguon`; câu `config.cau_khai_dia_ban` là trait `CauKhai`. Đọc lại cho trang (`doc_noi_dung`) và phần đọc của `kiem_tinh_lai` nhận sổ đã mở (LibreOffice vẫn ở bên gọi). `chay` (tường thuật, mã thoát), `NguonMay`, đọc / ghi `bao_cao_ngay.json` ở lệnh `banin bao-cao-ngay` (crate `banin`); lịch Task Scheduler và nguồn CSDL của máy chủ vẫn là bản Python. Ghi vào ô bị gộp, tên sheet có `\` / `:`, số vượt i64: nhường bản Python.

**Kiểm:** `cargo test -p bao_cao_ngay` chạy mọi ca của `ca/ham.json`, `ca/so.json` (sinh bằng chính hàm Python trên dữ liệu giả, gồm file người dùng sửa tay và file khung cũ; ca workbook kiểm thêm áp lại danh sách sửa ra đúng sổ). Sinh lại sau khi sửa script: `python -X utf8 rust/crates/bao_cao_ngay/ca/sinh_ca.py`. So ngẫu nhiên hàng nghìn ca qua ví dụ `goi` (JSON từng dòng qua stdin; chỉ in tên hàm và số đếm):

```text
cargo build --release -p bao_cao_ngay --example goi
python -X utf8 rust/crates/bao_cao_ngay/ca/so_ngau_nhien.py --hat 1 --so-hat 10
```

`tests/test_bao_cao_ngay_rust.py` chạy lại bản Python trên đầu vào của `ca/ham.json` (script đổi mà quên sinh lại ca thì hỏng) và so ngẫu nhiên một hạt khi đã dựng ví dụ `goi`.

## Sổ sách xlsx: `crates/so_sach`

Trên `crates/xlsx`, cùng kết quả từng ô và cùng câu lỗi với bản Python (bảng hỏng → SystemExit, ID không có → KeyError, file đang mở trong Excel → PermissionError, bảng đổi giữa chừng → BangDaDoi). Khóa trong tiến trình (`_KHOA_GHI`, `_KHOA_NK`, `_KHOA_FILE`), kiểm giờ sửa của trang Rà soát và luồng ghi nền quy chủ vẫn ở bản Python; bản Rust làm phần thân bên trong khóa.

| Module | Hàm | Bản Python | Nối công tắc |
|---|---|---|---|
| `ra_soat` | `doc`, `cac_id`, `tao`, `sua` / `cap_nhat`, `xoa_dong` / `xoa`, `noi` | `read_review`, `cac_id_review`, `write_review`, `_ghi_review` / `update_review`, `_xoa_dong` / `xoa_dong_review`, `_noi` / `noi_review` | có (`doc_ra_soat`, `cac_id_ra_soat`, `tao_ra_soat`, `sua_ra_soat`, `xoa_dong_ra_soat`, `noi_ra_soat`) |
| `quy_chu` | `doc_nhat_ky`, `ghi_nhat_ky`, `moi_nhat`, `ngoai_danh_sach`, `ap_file` | cùng tên; `_ghi_nk`, `_ap_file` là thân của `ghi_nhat_ky`, `ap_dung` | `ghi_nhat_ky_quy_chu`, `ap_quy_chu` |
| `chia` | `loc_bang`, `doc_dau_chia`, `chia_phien`, `ghi_gop` (phần ghi của `ap_dung`, nhận kết quả so ba chiều) | `chia_gop_ra_soat` | `loc_bang_ra_soat` |
| `ban_giao` | `noi_dung`, `ghi`, `ghi_bao_cao`, `bo_bao_cao` | `ban_giao.py` (đọc ở `cau_hinh::ban_giao`) | không (sổ nhỏ) |

Chỉ nối công tắc ở chỗ chậm (đo trên bảng rà soát thật lớn nhất, nhật ký và PHAN_LOAI_DAT thật, máy đang bận): xem bảng đo trong `docs/cac-buoc.md` mục *Bảng rà soát, nhật ký quy chủ bản Rust*. Phần không nối (`doc_nhat_ky` 0,2 s, sổ bàn giao, `doc_dau_chia`) để sẵn cho lệnh `banin`.

Công tắc là `BANIN_LOI_RUST` ở trên; hàm ghi dùng `loi_rust.chon_sua`: chế độ `so` chép file trước, bản Python ghi thật, bản Rust chạy trên bản chép (cùng tên file và thư mục cha) ra file tạm, so kết quả trả về, có / không ghi, và từng ô; bản Rust ném lỗi khi bản Python chạy được cũng tính là lệch, không chuẩn bị được bản chép / thư mục tạm thì chỉ chạy bản Python. Bản Rust nhường bản Python (KhongChac) khi: đuôi file openpyxl không nhận, sổ hỏng kiểu khác "không phải zip" / "thiếu [Content_Types].xml", ô công thức mảng, giá trị không ghi được vào ô (ký tự điều khiển ở chỗ không `sach`, số không hữu hạn, danh sách), dời dòng có vùng gộp / ghi chú / liên kết, giờ ghi nhật ký dạng lạ (tuần ISO, múi giờ, giờ viết liền), lỗi file khác FileNotFound / Permission / FileExists / IsADirectory.

`tests/test_so_sach_rust.py` so hai bản trên dữ liệu giả (bảng sạch và bảng "đã qua tay Excel": công thức, NFD, ô vàng, số ở cột chữ, ID trùng, dòng không ID).

## Bước 5: phần tính — `crates/buoc_5`

Bản Rust của mọi hàm tính trong `scripts/5_export_ocr_report.py`: `merge_review` (ghép giá trị người kiểm vào dòng máy đọc, cột vắng khác ô trống, ID trùng / mất JSON / trạng thái lạ), `ghep_bang`, `_ghep_don_vi`, `bang_tao_sau`, `_loc_da_lam`, `_loc_ban_giao`, `tach_dat_chuan`, `ho_so_chua_kiem_het`, `khoa_dong`, `cap_nhat_so` (hàm đánh dấu sổ là tham số), `cap_nhat_so_thang` (máy chủ trung tâm), `tep_ho_so`, `tep_theo_c`, kế hoạch chép thư mục hồ sơ (không tự chép), `_cong_stats`, khai báo tham số và câu `parser.error`, và `main()` (`chay::chay`). Không đọc ghi file: dòng, JSON hồ sơ, manifest là `loi::gia::V`; `main()` gọi phần đọc ghi (file phiên, bảng rà soát, mẫu, sổ, chép, thông báo, file kiểm) qua trait `chay::Nguon` đúng thứ tự như script, nên chữ in ra và mã thoát trùng. Quy tắc trên một dòng lấy ở `crates/loi`, đã làm / sổ bàn giao / tên bảng ở `crates/cau_hinh`. Ô kiểu lạ (danh sách ở cột dữ liệu, mã hồ sơ không phải chuỗi, `_issues` không phải danh sách, số quá 18 chữ số…) trả `Loi::KhongChac` để dùng bản Python. Lệnh `banin buoc-5` (crate `banin`, mục *Cấu hình và lệnh*) nối phần đọc ghi thật; `trung_tam/so_nen.py` (máy chủ, CSDL) chưa nối.

Làm giống cả chỗ lạ của bản Python: `_same(None, 'None')` là cùng (so `str`); `date.fromisoformat` của Python 3.11+ nhận ngày tuần ISO (`2021-W03-2`) và dạng liền `YYYYMMDD` dài 10 byte bỏ hai byte cuối (`_ngay_vn('20261120xx')`); `strptime('%d/%m/%Y')` của `--tb-ngay` nhận ngày có khoảng trắng đầu (`' 5/3/2026'`) và chữ số Unicode ở chỗ `\d`; `_fmt` in năm dưới 1000 không thêm số 0 (`02/01/5`, như glibc); `xuat_ho_so_theo_c` tránh trùng tên nhờ file vừa chép đã nằm trên đĩa — kế hoạch Rust nhớ file đã định chép (Windows không phân biệt hoa thường). Bản Python tự ngã (Rust nhường): `_thu_tu_to_thua` / `to_thua_bddc` với chữ số mũ (`'²'`: `isdigit` đúng mà `int` lỗi), `_cong_stats` khi một khóa lúc là chữ lúc là số.

**Kiểm:** `cargo test -p buoc_5` chạy mọi ca trong `crates/buoc_5/ca/*.json` (dữ liệu giả; mỗi ca [hàm, tham số, kết quả bản Python]; ca `chay` chạy cả `main()` của script trên cây thư mục giả, so chữ in ra, mã thoát và mọi lần gọi phần đọc ghi). Sinh lại ca và so hai bản trên hàng nghìn ca ngẫu nhiên qua ví dụ `so` (JSON stdin → stdout):

```text
python -X utf8 rust/crates/buoc_5/ca/sinh_ca.py
cd rust && cargo build --release -p buoc_5 --examples
python -X utf8 rust/crates/buoc_5/ca/so_ngau_nhien.py 3000 <hạt giống>
```

Sửa một hàm của script đã chuyển thì `cargo test` báo ca lệch: sửa cả bản Rust rồi sinh lại ca.

## Cấu hình và lệnh: `crates/cau_hinh`, `crates/banin`

`CauHinh::nap()` làm việc của lúc nạp `config.py`: gốc dự án (biến `BANIN_GOC`, không có thì thư mục gần nhất chứa `data/templates` tính từ thư mục đang chạy rồi từ file chạy), `.secrets/khoa_api.env`, `GTDD_DATA_ROOT`, địa bàn theo `GTDD_DIA_BAN` / `data/cau_hinh.json`; mỗi lệnh gọi `ap_dung_dia_ban` như script. Lỗi (`Loi`) mang loại ngoại lệ và đúng câu của bản Python. Ghi JSON qua file tạm rồi thay thế, cùng byte với `config.ghi_json` (trên Windows xuống dòng CRLF như `write_text`). Chưa có: khóa trong tiến trình quanh lượt đọc-sửa-ghi (`khoa_json`), các hằng của OCR / máy chủ / bản đồ chưa bước nào cần.

Đọc xlsx qua trait `bang_tinh::So` trên crate `xlsx` (`bang_tinh::mo_so` mở sổ, lỗi "không phải zip" / thiếu phần như openpyxl). LibreOffice là tiến trình ngoài như bản Python; hồ sơ riêng tên `r<pid>` vì bản Python dọn `p<pid>` của tiến trình không phải python. PDF đọc bằng lopdf: file tốt, rỗng, cụt (thiếu %%EOF / startxref), có mật khẩu kết luận và câu như pypdf; số trang đếm theo cây trang như pypdf (không tin /Count); hỏng kiểu khác thì câu trong ngoặc khác và có file một bên sửa được mà bên kia không (đo trên PDF giả hỏng ngẫu nhiên). Khác đã biết: thư mục là junction (Windows) trong cây hồ sơ quét thì bản Python đi vào, bản Rust bỏ qua như liên kết; dòng cảnh báo pypdf / openpyxl in ra stderr chỉ có ở bản Python.

**`banin buoc-1`, `banin buoc-2`** (`buoc_1.rs`, `buoc_2.rs`): phần tính của crate `buoc_1` / `buoc_2` nối với đọc ghi file. Đọc (`doc_xlsx.rs`): sổ của crate `xlsx` qua `cau_hinh::bang_tinh::load_values_xlsx` (LibreOffice như `excel_io.load_values`), ô đúng kiểu openpyxl — Bước 1 `ws.cell().value` (ô bị gộp là None, ô lỗi là chuỗi mã lỗi như openpyxl trả), tách theo thôn `iter_rows` của sổ read_only, Bước 2 như pandas (`reset_dimensions` — `So::dong_ro_het`, ô lỗi `O::Loi`). Đọc lười như script: file `--cu` chỉ đọc khi `--moi` qua được `read_raw_file`, file đã xử lý chỉ đọc khi cả hai qua; file đệm `da_lam` (`doc_file_hoan`) ghi sau khi chắc không nhường. Ghi (`ghi_xlsx.rs`): sổ mới bằng `xlsx::So::moi` từ `trang::Trang` / `ghi::SheetRa` (gộp trước, rồi kiểu + giá trị; số nan / inf thành ô trống như openpyxl ghi `<v></v>`), file tạm rồi thay; Bước 2 kèm dấu sổ (giờ sửa, cỡ, mã file — Windows: giờ tạo), vòng thử lại 3 lần, sao lưu `THEO_DOI_GCN_<giờ>.xlsx` vào `THEO_DOI_BACKUP` của địa bàn đang chọn. Quy chủ: nhật ký đọc trước khi ghi sổ (dạng chưa chắc thì nhường lúc chưa ghi gì; lỗi như bản Python báo sau khi ghi như script), áp sau khi ghi sổ bằng `so_sach::quy_chu::ap_file`. `--roi-buoc-2`: chạy chính nhị phân `buoc-2` — trừ khi `BANIN_LENH_RUST` có đặt mà không bật `buoc-2` —, nhường hay không bật thì chạy `scripts/2_gcn_tracker.py` bằng `BANIN_PYTHON` (lớp bọc đặt). Nguồn Bước 2 không phải zip / xls (cả file rỗng) là "không có sheet nào" như `pd.read_excel` đoán định dạng theo byte đầu. Nhật ký in một lần lúc xong (`nhuong.rs`: chưa in thì còn nhường được); lỗi Python chết (traceback) in một dòng `TênLỗi: câu`, cùng mã thoát.

**`banin buoc-5`** (`buoc_5.rs`, `so_theo_doi.rs`): `buoc_5::chay::Nguon` trên máy — file phiên (`tong_ket.json`, `manifest.json`, JSON hồ sơ), bảng rà soát (`so_sach::ra_soat::doc`), mẫu và BIEU 01 (`bao_cao_5`), tính lại bằng LibreOffice (`cau_hinh::bang_tinh::tinh_lai_libreoffice`, hồ sơ `r<pid>`, chờ 600 giây, chạy lại một lần) rồi `bao_cao_5::kiem_tinh_lai`, sổ theo dõi (`buoc_2::so_bang::danh_dau_da_thu` trên bảng ô nạp bằng `xlsx`, chỉ ghi lại ô đổi + định dạng `@` + vùng danh sách chọn; sao lưu `theo_doi/sao_luu/` giữ giờ sửa như `shutil.copy2`, `don_sao_luu`, file tạm + đổi tên, sổ đổi giữa chừng thì nạp lại tới 3 lần), chép hồ sơ, `_kiem.json` / `cap_nhat_so.json` cùng byte. Nhường: `--thong-bao` (Word, `thong_bao_kq.xuat`), JSON hỏng, bảng / mẫu / sổ hỏng kiểu thư viện Python báo câu riêng, địa bàn chưa khai mã xã (phải tra bảng địa chỉ 2 cấp Việt Yên), sổ phải thêm sheet HỒ SƠ OCR, ô ngày giờ / công thức mảng trong sổ, lỗi đọc ghi lạ.

**`banin bao-cao-ngay`** (`bao_cao_ngay.rs`, `bang_xlsx.rs`): `NguonMay` trên máy (thon.json, quy đổi tờ, sổ bàn giao, nhật ký quy chủ, phiên Bước 1 mới nhất của từng TDP, sheet Rà soát của mọi phiên OCR); `bang_xlsx` dựng mô hình `bao_cao_ngay::bang::So` từ file (giá trị, kiểu, vùng gộp, cao dòng, cột, khóa khung, trang in) và áp danh sách `bang::Sua` vào crate `xlsx` (`Sua::Kieu` thay nguyên thành phần kiểu — `xlsx::Kieu::thay`); chưa có file thì dựng từ `So::moi` như `openpyxl.Workbook()`; ghi file tạm + đổi tên; tính thử bằng LibreOffice (`chuyen_libreoffice`); `bao_cao_ngay.json` cùng byte. Nhường: `--lich` / `--cai-lich` / `--go-lich`, chỗ bản Python chết bằng traceback ("lỗi chương trình") hay lỗi đọc ghi khác PermissionError, sửa không dịch được sang xlsx (gộp vùng đã gộp, ô giờ).

**Nhường bản Python** (`nhuong::MA_NHUONG` = 75): ô ngày không kèm giờ (`t="d"`), ô khoảng thời gian, số nguyên quá 64 bit, ô công thức không có giá trị lưu ở chỗ không qua LibreOffice, sổ crate `xlsx` không đọc / ghi như openpyxl, chartsheet trong sổ Bước 2, nguồn Bước 2 dạng xls hay zip không mở được như xlsx, `Loi::KhongChac` của crate tính (tên cột trùng sau khi đánh số…), quy chủ `KhongChac`; Bước 5 và báo cáo ngày: các mục *Nhường* ở hai đoạn trên. Lệnh trả `Ngung::Nhuong(lý do)` → `nhuong::ket` thoát mã 75 mà không để lại gì khác bản Python: Bước 1, 2 nhường trước khi in / ghi; Bước 5 và báo cáo ngày chỉ biết nhường sau khi đã ghi nên ghi qua `SoGhi` (file mới xóa, file sửa ghi lại nội dung cũ, thư mục mới xóa, kể cả đệm `_he_thong/da_lam/`) và hoàn tác trước khi thoát; mọi lệnh nhường được gom chữ in ra tới cuối lượt. `scripts/lenh_rust.py` chạy lệnh trong `NHUONG` qua lớp bọc (`python lenh_rust.py <nhị phân> <lệnh> <script> <tham số>`): mã 75 → chạy script. `BANIN_LENH_NHUONG=<file>` ghi `<lệnh>	<lý do>` mỗi lần nhường (lý do không có giá trị ô). Bộ so `tests/so_buoc/` làm như lớp bọc (mã 75 → chạy bản Python) và đếm số lệnh nhường. Biến `BANIN_KHONG_LIBREOFFICE=1` (bộ so): như máy không cài LibreOffice.

Thêm một bước: viết module trong `crates/banin/src`, thêm dòng vào `BANG` (`main.rs`) và `LENH` (`scripts/lenh_rust.py`; lệnh có thể nhường thêm vào `NHUONG`) — test báo thiếu nếu quên một bên. Tham số khai bằng `tham_so::mot`, đọc đúng kiểu argparse (viết tắt, `--a=b`, lặp lấy lần cuối, nhóm loại trừ, câu lỗi, mã 2).

**Kiểm:** `cargo test -p cau_hinh -p banin`; `tests/test_cau_hinh_rust.py` gọi từng hàm của hai bản trên cùng cây giả qua ví dụ `goi` (`cargo build --release -p cau_hinh --examples`), so kết quả và byte mọi file ghi ra; `tests/test_banin_lenh.py` so từng dòng in ra và mã thoát, lớp bọc nhường. Không có nhị phân thì bỏ qua. Bước 1 / 2: bộ so cả lệnh `tests/so_buoc/` (`BANIN_LENH_RUST_TEP=<nhị phân> BANIN_SO_BUOC=1,2 python -X utf8 -m pytest tests/so_buoc -q`; dữ liệu thật: `du_lieu_that.py --cong-buoc-1-2`).

## File Word: `crates/docx`, `crates/don`

**Cách làm.** `docx` đọc gói như python-docx (chỉ phần tới được theo quan hệ), đọc mỗi `document.xml` thành cây rồi sửa tại chỗ; phần khác chép nguyên byte, không nén lại, nên nhanh và không mất gì của mẫu. Không dùng docx-rs (mở rồi lưu đã mất nội dung — `thu-nghiem/mau-word`). Chỗ python-docx làm lạ thì làm theo: ô gộp lặp lại trong `row.cells`, thứ tự chèn thẻ theo danh sách chứ không theo vị trí, ảnh trùng nội dung dùng chung phần, số ảnh / rId trống đầu tiên. `don` nhận ô đơn dạng `gia::Tu` (dict), địa bàn / ngày hôm nay / mẫu Word / hàm tra Bước 1 là tham số; thông báo dựng từ `src/mac_dinh.docx` (mẫu trắng của python-docx 1.2, giấy phép MIT), ước chiều cao trên mô hình rồi mới ghi XML.

**Nhường bản Python** (`KhongChac`): gói / XML hỏng (kể cả CRC sai, phần kiểu chữ / cài đặt / đầu trang… sai cú pháp — python-docx đọc các phần đó lúc mở), tiền tố XML khác thường hay chưa khai, XML không UTF-8 hay có ký tự cấm, file độc (XML quá 250 tầng, một phần quá 64 MB, quá 2.000 phần, quan hệ quá 100 bước, ô gộp quá 1.000 cột — không tràn ngăn xếp, không hết bộ nhớ), lề trang 0 (python-docx coi như thiếu), khoảng trắng cạnh chú thích trong `w:t` (lxml bỏ lúc đọc), ảnh không phải PNG / JPEG hay dpi 0, mẫu thiếu kiểu *Table Grid* / khổ giấy, diện tích dạng `1e3` hay quá 14 chữ số, ngày dạng tuần ISO, JSON sổ số hỏng. Ký tự điều khiển trong chữ là ValueError cùng câu với bản Python (câu của lxml).

**Bật ở máy** (mặc định tắt, đặt rồi khởi động lại): `BANIN_DON_RUST` = `1` (bản Rust; nhường thì Python) hay `so` (chạy cả hai, trả bản Python, ghi tên hàm + số phần lệch, không ghi giá trị); module tìm như `BANIN_LOI_RUST_TEP` ở trên. Gắn vào `tao_don`, `tao_thong_bao`, `html_don` (`ui/core/don_dang_ky.py`) và `gop` (`scripts/thong_bao_kq.py`); bật thì các hàm đó trả `loi_rust_tep.TaiLieu` thay cho Document của python-docx. Hàm sổ số (`tb_cap_so`, `tb_xuat`…) có trong module nhưng chưa nối vào Python.

**Kiểm:** `cargo test -p docx -p don`; `tests/test_don_rust.py` so hai bản trên dữ liệu giả (file Word từng phần C14N, HTML từng byte). Sửa `_CSS` / `_JS` của `html_don` thì chép sang `crates/don/src/html/`; sửa hàm Python đã chuyển thì sửa cả bản Rust (test báo lệch). Nâng python-docx thì chép lại `mac_dinh.docx` (test báo).

## `phu_phan_loai`: cách làm

Sửa thẳng XML trong gói zip, không nạp cả bảng tính: quét các dòng, chỉ viết lại dòng có quy chủ / hồ sơ; phần khác của sheet và mọi phần khác của gói chép nguyên từng byte (sheet không đổi không phải nén lại). Nhờ vậy nhanh và không mất những thứ openpyxl bỏ khi ghi lại (chữ nhiều định dạng ở ô không sửa, giá trị công thức đã tính, phần mở rộng của Excel).

Khác bản Python đã biết, đều là giữ nhiều hơn file gốc: các thứ vừa nêu còn lại; `docProps` không bị ghi lại; ô ngày ngoài giới hạn giữ số gốc thay vì thành `#VALUE!`. Chỗ nào không chắc trùng openpyxl thì báo lỗi, thoát mã 1, để `phan_loai_sheet._phu` lùi về Python: dòng phải sửa có ô gộp, mã / ô quy chủ là số có thể là ngày mà giá trị mới trùng, công thức dùng chung, hàng hay ô không đúng thứ tự, XML không phải UTF-8, tab quy chủ cũ có phần phụ, mã thửa rỗng; gói mà openpyxl đọc theo cách khác (workbook / sharedStrings trong `[Content_Types].xml` khác quan hệ, styles không ở `xl/styles.xml`, file .xlsm / .xltx, phần tử lạ trong `<sheets>` hay `<cellXfs>`, `r:id` không thuộc không gian tên quan hệ, sheet trỏ phần không có, chỉ số phông / nền ngoài bảng); hai mã quy chủ trùng nhau sau chuẩn hóa, số nguyên vượt 64 bit trong quy chủ; `s=` / `style=` không phải chỉ số trong bảng cellXfs; `<col>` hỏng (min / max không phải số, max < min). Phần đọc gói (`[Content_Types].xml`, không gian tên của workbook / styles / sharedStrings / worksheet, `<sheets>`, `r:id`, phần không có, `<Relationship>` có thẻ đóng riêng, quan hệ Type lạ đọc là worksheet) và danh sách `<fonts>` / `<fills>` / `<cellXfs>` kiểm ở `crates/xlsx` (`So::mo`, `Kieu::doc`) nên báo cáo Bước 5 cũng nhường; `s=` / `<col>` / worksheet kiểm ở `sheet.rs` của crate này; quy chủ ở `quy_chu.rs`. Còn một chỗ khác: file không có `<calcPr>` hay có `fullCalcOnLoad="0"` vẫn được đặt tính lại khi mở (giá trị công thức cũ còn trong file, openpyxl thì bỏ hết giá trị đó).

## Cửa máy chủ: `crates/may_chu`

```text
banin-may-chu [--dia-chi 127.0.0.1] [--cong 8600] [--python http://127.0.0.1:8601]
```

Trên máy chủ thật: đơn vị `banin-cua.service` (`trung_tam/trien_khai/`) chạy `--cong 8602 --python http://127.0.0.1:8600`, cài sẵn nhưng chỉ chạy sau `sudo banin-van-hanh rust bat cua` — lệnh này mới trỏ Caddy vào, Caddy tự về Python khi cửa chết ([docs/quan-tri-may-chu.md](../docs/quan-tri-may-chu.md) mục 7).

Cấu hình lấy từ các biến `TRUNG_TAM_*` như bản Python (biến môi trường, rồi `.secrets/trung_tam.env` của thư mục đang chạy). Biến riêng:

| Biến | Nghĩa |
|---|---|
| `BANIN_CUA_TUYEN` | File công tắc từng tuyến (UTF-8, có BOM cũng được), đọc lại trong một giây sau khi sửa, không khởi động lại. Mỗi dòng `[python \| so \| rust] <tuyến>`, ví dụ `GET /api/v1/toi` (tuyến này về Python), `so *` (Python trả lời, Rust chạy kèm rồi ghi chỗ lệch; trả lời quá 16 MB thì chuyển nguyên, không so), `rust GET /api/v1/dia-ban/{id}/viec`, `rust PATCH /api/v1/thon/{id}`; `*` là mọi tuyến đọc (GET), `ghi *` là mọi tuyến ghi, dòng đích danh thắng. Tuyến đọc: không đặt file thì Rust chạy. **Tuyến ghi mặc định về Python**, chỉ Rust làm khi có dòng `rust <tuyến>` / `rust ghi *`; chế độ `so` của tuyến ghi là Python (một lệnh ghi không chạy hai lần). Đặt mà không đọc được file: **mọi tuyến về Python** |
| `BANIN_CUA_TAT` | Dòng công tắc cố định, phân cách dấu phẩy |
| `BANIN_CUA_SO_KET_NOI` | Số kết nối PostgreSQL (mặc định 5) |
| `BANIN_CUA_HAN_GIAY` | Chờ Python trả lời tối đa, tính từ khúc thân yêu cầu cuối cùng nhận được — tải tệp lớn trên mạng chậm không bị cắt (mặc định 600 giây; luồng đã mở thì không giới hạn) |
| `BANIN_CUA_MUI_GIO` | Múi giờ của phiên CSDL (mặc định: theo `log_timezone` của máy chủ CSDL) |

**Cách làm**

- Bảng tuyến đọc: `src/tuyen/mod.rs` (`BANG`). Chỉ GET, đường dẫn và tham số viết thường; mọi thứ khác — phương thức khác, `%` trong đường dẫn, số viết lạ, tham số lặp, lọc theo ngày giờ — chuyển sang Python, nên câu 422 luôn do Python viết. Tuyến gặp lỗi CSDL, dữ liệu dạng lạ hay quá 15 giây thì cũng chuyển sang Python (một dòng `nhường Python` trong nhật ký). Mọi kết nối CSDL của cửa đặt `statement_timeout` = 15 giây (`HAN_TUYEN`): câu cửa đã bỏ không chạy tiếp trong PostgreSQL (tải gấp đôi, giữ khóa dòng trong lúc Python làm lại).
- Tuyến ghi: `src/tuyen_ghi/` (`BANG`; dưới đây). Phương thức khác GET không có trong bảng thì chuyển Python. GET có ghi CSDL (lượt hỏi lệnh của tripod) cũng nằm ở bảng này — công tắc coi là tuyến ghi.
- Xác thực (`src/xac_thuc.rs`) như `trung_tam/xac_thuc.py`: cùng thứ tự kiểm, cùng câu lỗi, cùng hai lệnh ghi (lần dùng cuối của thiết bị, hạn phiên web) với cùng điều kiện — dòng đang bị yêu cầu khác giữ thì bỏ qua (`FOR NO KEY UPDATE SKIP LOCKED`), không chờ; tuyến trả lỗi thì lệnh ghi bị hủy theo, như giao dịch của bản Python. Chỉ mở giao dịch khi có gì phải ghi.
- Trả lời mang đủ header của các lớp Python (CORS, `nosniff`, `Referrer-Policy`, `X-BaNin-Ban-Web`) và thêm `x-banin-cua: rust` để biết bản nào trả lời. JSONB chép nguyên văn, không đọc rồi viết lại; FastAPI (`jsonable_encoder`) bỏ mọi khóa dict bắt đầu bằng `_sa`, nên JSONB / khóa tự dựng mang chữ đó thì nhường Python (`csdl::json`, `csdl::khoa_py`). Giờ in theo múi giờ của máy chủ CSDL như psycopg (sqlx ép phiên về UTC nên cửa đặt lại).
- Bảng hằng của bản Python (tên việc, tên cột, câu) nằm ở `src/bang_py.rs`, sinh bằng `python -X utf8 rust/crates/may_chu/bang_py.py`; test báo khi bảng ở Python đổi. JSONB cần đọc theo quy tắc Python thì qua `src/json_py.rs` (giữ thứ tự khóa và chữ của số: `1` khác `1.0`).
- Truy vấn dùng `sqlx::query` không macro: macro cần CSDL lúc biên dịch hoặc thư mục `.sqlx` phải dựng lại mỗi lần Alembic đổi bảng; ở đây kiểm bằng cách chạy thật hai bản rồi so.
- Chuyển tiếp (`src/chuyen_tiep.rs`): thân và trả lời dạng luồng, không gom vào bộ nhớ; Host, `X-Forwarded-*` giữ nguyên khi kết nối đến từ chính máy (Caddy); cỡ thân như `bao_mat.py` (413 cùng câu); Python không trả lời thì 502 / 504 mã `may_chu_dang_ban`. Giới hạn tần suất đăng nhập vẫn ở Python.
- Trang Bản đồ (`src/tuyen/ban_do.rs`, quy tắc của `loi::ui_core::ban_do`): `gia::V` có `Rc` nên không qua điểm chờ, không nhớ chung giữa các luồng — đọc CSDL ở phần async, dữ liệu nhớ ở dạng `J` (bản Send + Sync, `ban_do/json.rs`, đọc / in JSON như module `json` của Python; JSON có khóa `$gio` — dạng giờ nội bộ của `loi::ui_core` — thì nhường Python), đổi sang `V` trong phần tính đồng bộ (`block_in_place`; các tờ thiếu của lớp tất cả tờ tính song song tối đa 4 luồng). Nhớ đệm và cách làm mất hiệu lực ở đầu `ban_do/du_lieu.rs`: mốc của ba bảng Bước 1 / quy chủ như bản Python, thân từng tờ kèm dấu dữ liệu ghép của chính các thửa trong tờ — sửa quy chủ một thửa chỉ tính lại tờ đó; nhiều lượt cùng gặp mốc mới thì một lượt tính dữ liệu ghép (khóa `tokio::sync::Mutex` theo địa bàn + TDP), lứa thân từng tờ trần 2.000 tờ / 128 MB. Đo: `tests/may_chu_trung_tam/do_ban_do.py`.
- Trang Tiến độ (`src/tuyen/tien_do.rs`): đọc CSDL như `routers/tien_do.tinh`, tính bằng `loi::ui_core::tien_do`; phần dựng khuôn trả lời (`ui/core/tien_do_hien.py`) và sổ bàn giao (`so_sach.doc_so` + `ban_giao.theo_ma`) chưa có bản Rust ở `crates/loi` nên viết phần cần ngay trong file đó — sửa `tien_do_hien.py` thì sửa cả bản này. Không nhớ đệm, như bản Python; đọc CSDL xong thì trả kết nối về bể rồi mới tính (bể 5 kết nối, chờ quá 2 giây là nhường Python). Đo: `tests/may_chu_trung_tam/do_tien_do.py`. Hai câu không ORDER BY của bản Python (`phien_ocr`, `ho_so_quet`) giữ nguyên điều kiện để CSDL trả cùng thứ tự: thứ tự đó quyết định thứ tự và tên hiện của thôn chỉ có ở hồ sơ quét / phiên OCR.
- `GET /api/v1/suc-khoe` cố ý để Python trả lời: `cap_nhat.sh` và tự kiểm dùng nó để biết cả đường còn chạy.

**Tuyến ghi** (`src/tuyen_ghi/`, 50 tuyến: quản trị người dùng / quyền / thiết bị, địa bàn, thôn, Cất địa bàn, đăng xuất, tạo mã ghép, trang Rà soát OCR; trang Tiếp nhận `tiep_nhan.rs`, đơn đang mở `don_mo.rs`, tripod `tripod.rs`; trang Nhập đơn — lưu / hủy / ký bù / bổ sung CCCD đơn ĐKĐĐ, tệp thiếu, hai tuyến Đối chiếu chủ; sửa ô sổ theo dõi; quy chủ trên thẻ thửa):

- Một giao dịch mỗi yêu cầu như `trung_tam/csdl.py`: xác thực (`xac_thuc::vao_ghi`, hai lệnh ghi lần dùng cuối / hạn phiên nằm trong cùng giao dịch), đặt `banin.*` (người, email, thiết bị, nguồn `tay`, lượt UUID mới) như `lich_su.dat` để trigger điền `nhat_ky` / `lich_su`, việc của tuyến, `nhat_ky` cùng cột (trước / sau `None` là JSON null như cột JSONB của SQLAlchemy), sự kiện (`pg_advisory_xact_lock(731420001)` rồi thêm `su_kien`), lưu phản hồi cho `Idempotency-Key` — commit xong mới trả lời. Lỗi ở bước nào thì rollback hết.
- Khóa lạc quan, `Idempotency-Key` (bảng `khoa_lap`, băm `"<phương thức> <đường>\n" + thân` như `dong_bo.doc_khoa_lap`, giữ chỗ bằng `INSERT … ON CONFLICT DO NOTHING`, giữ 48 giờ) dùng đúng câu SQL của bản Python, nên hai bản xen kẽ nhau vẫn đúng: lần đầu ở Python, gửi lại qua cửa (hay ngược lại) nhận phản hồi đã lưu; hai lần cùng lúc thì lần sau chờ ở ràng buộc duy nhất. Phản hồi phát lại viết gọn lại từ chữ của JSONB (`", "` → `","`, số qua int / float) như `JSONResponse` của bản Python — trùng từng byte.
- Thứ tự kiểm như FastAPI: JSON hỏng (422 kèm vị trí ký tự / 400) có trước cả xác thực → nhường Python; xác thực, quyền admin → header `Idempotency-Key` → thân / tham số (422 gộp, dạng `loi.gan_bo_bat_loi`) → thân hàm tuyến. Đọc thân (`than.rs`) chỉ tự trả 422 chỗ chắc trùng pydantic (thiếu trường, chữ sai độ dài / mẫu, kiểu khác hẳn); số pydantic tự đổi kiểu (`"5"`, `5.0`, `true`), lỗi lồng trong danh sách, Content-Type FastAPI không coi là JSON (thiếu, kiểu khác, có hai dấu `/` như `application/a/b+json`), chữ có NUL, thân quá 1 MB → nhường Python.
- Nhường Python chỉ trước khi commit (đã rollback, Python làm lại từ đầu): lỗi CSDL, quá 15 giây, dữ liệu dạng lạ. Commit hỏng thì trả 500 `loi_chuong_trinh` kèm mã như Python, không chuyển (có thể đã ghi).
- Thân lớn: mỗi tuyến một trần, mặc định 1 MB; tuyến nhận ảnh của đơn đang mở 26 MB (`tuyen_ghi!(…, form TRAN_ANH)`). Không có `Authorization` thì trần là 1 MB như `bao_mat.TRAN_KHONG_DANG_NHAP`. Quá trần → chuyển nguyên sang Python (nó trả 413).
- Nhận ảnh (`POST /don-mo/{id}/anh`): thân multipart đọc bằng `nhieu_phan.rs`, chỉ dạng thường (Content-Disposition `form-data; name` + `filename`, Content-Type, không phần thừa, trường không lặp) — dạng khác, thiếu trường, `loai` lạ → nhường Python (Starlette báo 400 / FastAPI 422 theo cách của nó). Ảnh ghi nguyên byte vào kho tệp như `KhoTep.nhan` (`kho.rs`: `<TRUNG_TAM_KHO_TEP>/<2>/<2>/<sha256>`, tên tạm `tmp….tam` quyền 0600 rồi đổi tên); chưa đặt `TRUNG_TAM_KHO_TEP` → nhường (Python trả 503). FastAPI đọc form TRƯỚC xác thực (multipart hỏng → 400 kể cả khi chưa đăng nhập): tuyến có form (`tuyen_ghi!(…, form tran)`) mà thân multipart bản Rust không đọc chắc được, hay form urlencoded, thì nhường trước khi xác thực (`nhieu_phan::hong_truoc_xac_thuc`).
- Phần sau commit (`TraLoi::sau`): lượt chờ dài của tripod chạy sau khi giao dịch đã commit, ngoài hạn 15 giây, mỗi 0,1 giây một câu ngắn ở bể chung (không giữ kết nối). Hỏi lệnh (≤ 25 giây): khách ngắt thì tương lai bị bỏ, không lấy lệnh cho kết nối đã chết, nhịp cuối vẫn gửi (`Drop`). Chụp (≤ 30 giây): `tokio::spawn` — chạy hết rồi bỏ lệnh dù máy tính đã ngắt, như bản Python. Lỗi CSDL ở phần này → 500 như Python (đã commit, không chuyển được nữa).
- Tiếp nhận: nhường Python khi việc của bản Python kéo theo phần bản Rust không làm — bìa (trang GCN 1) đổi hình mà máy chủ sẽ đọc lại mã từ bìa (`_hen_doc_bia`, RapidOCR nền), điện thoại xóa trang / lấy GT cho hồ sơ đã chuyển (tự Thu hồi). JSON hồ sơ trả về đọc lại trong giao dịch bằng `tuyen::tiep_nhan::json_mot` (cùng khuôn với tuyến đọc).
- Ở lại Python: `POST /api/v1/dang-nhap/google`, `/dang-nhap/ma-ghep` (đếm lần đăng nhập mỗi IP trong tiến trình Python), `POST /ma-ghep` có `goc` (mã QR PNG), mọi tuyến ghi của trang Quản trị địa bàn trừ `POST /cat` (gọi quy tắc `ui/core`); tải tệp lên (`PUT …/tep/{sha256}` — thân thường quá 1 MB), chữ ký chờ (multipart), In cả ngày (ghép PDF), Chuyển vào OCR (xếp việc máy thợ), mọi tuyến `…/nhap-don/*` dựng giấy / ảnh / PDF / phiên OCR, Google Sheet / chia sẻ của sổ theo dõi (gọi Drive), chia / gộp bảng rà soát (kho tệp, xlsx, ZIP). Tiếp nhận: gửi trang (chuẩn hóa ảnh, tự dò góc ngay trong tuyến), Chỉnh 4 góc, đọc vùng (RapidOCR), Thu hồi (gỡ kết quả OCR bằng `4_ocr_processor`), Chuyển (ghép PDF), dọn ảnh cũ, xem ảnh trang. Đơn đang mở: tải ảnh gốc (`GET /don-mo/{id}/anh/{loai}`, trả tệp). Tripod: nhận ảnh của lệnh, báo lỗi (`/tripod/lenh/{id lệnh chữ}/…`).
- Trang Nhập đơn / quy chủ (`don.rs`, `chu_don.rs`, `quy_chu.rs`, `so_theo_doi.rs`; `tra_v.rs` dựng thân / nhật ký / sự kiện bằng `loi::gia::V` rồi in chữ JSON TRƯỚC điểm chờ — `V` có `Rc`): mọi lần ghi ô Thông tin chủ / Tên chủ / Ghi chú đi qua `quy_chu::ghi_quy_chu_sua` như `ban_do.ghi_quy_chu_sua` (khóa tư vấn theo thửa, `quy_chu_sua`, nhật ký, sự kiện `quy_chu`); tự điền Thông tin chủ khi lưu / hủy đơn và bảng Đối chiếu chủ dùng `loi::ui_core::chu_don`. Dữ liệu ghép Bước 1 + quy chủ đọc qua `tuyen/ban_do/ghi.rs`: sau khi giao dịch đã ghi quy chủ thì KHÔNG cất vào nhớ đệm (như `du_lieu(…, nho=False)`). Bảng Giữ nguyên chỉ có băm của khóa: lập bảng một lượt không Giữ nguyên, băm khóa từng dòng rồi lập lại. Kho tệp (`TRUNG_TAM_KHO_TEP`; chưa đặt → 503 như Python, đường dẫn tương đối → nhường) chỉ kiểm có tệp (`KhoTep.co`: trên đĩa, hay dấu `.drive/` khi có token Drive). Nhường Python: đơn đã chuyển vào OCR mà lần ghi phải gỡ / thay phần của đơn ở OCR (`_go_ocr`, `_thay_don_ocr`), số pydantic tự đổi kiểu, lỗi lồng (sha256 sai trong `tep`, id dòng quá 200 ký tự), `form` có NUL / khóa `_sa…`, `don_id` là chữ số Unicode. So `điện thoại gửi lại đúng bản cũ` bằng phép `=` của JSONB (Python so dict: khác ở `True == 1`, số thực rất dài).
- Trang Rà soát OCR (`src/tuyen/ra_soat_dong.rs` đọc + phần dùng chung, `src/tuyen_ghi/ra_soat.rs` lưu / chép / xóa / đang làm, `khoi_phuc.rs` khôi phục ô / dòng / cả lượt): bản ghi `ra_soat_dong` đọc thành dữ liệu thô (JSONB đọc như `json.loads`), đổi sang dòng bảng `V` và gọi `loi::ui_core::ra_soat` (gia_tri_form, tinh_thay_doi, dong_chep, ly_do_khong_xoa, dong_json, da_lam_cua_phien…) chỉ trong hàm đồng bộ — kết quả ra chữ JSON / SQL rồi mới qua điểm chờ. Thứ tự kiểm như bản Python: dòng (404) → quyền → Ép chạy lại (423) → `Idempotency-Key` → form (422); gửi lại DELETE đã xóa xong → 404 (tìm dòng trước khi tra khóa). Hẹn ghi sổ nền (`so_nen.hen`): tạo việc `cap_nhat_so` trong savepoint (trùng khóa thì thôi), dời giờ việc đang chờ, đánh dấu `lai` việc đang chạy. Mã loại đất của ô chọn đọc `data/templates/reference/land-classification-codes.json` từ thư mục đang chạy (cửa chạy ở gốc dự án như Python); không đọc được thì nhường. Đo: `tests/may_chu_trung_tam/do_ra_soat.py`.

**Kiểm:** `cargo test -p may_chu` (chuyển tiếp, ngắt hai chiều, SSE, 206, 413, tắt êm; không cần CSDL); `tests/may_chu_trung_tam/test_cua_rust.py` (so từng tuyến với Python trên CSDL thử, ghi CSDL khi xác thực, công tắc); `test_cua_rust_ghi.py`, `test_cua_rust_ra_soat.py` (tuyến ghi: cùng chuỗi yêu cầu chạy lần lượt qua Python rồi qua cửa từ cùng dữ liệu gieo, so trả lời và mọi dòng CSDL; Idempotency-Key xen kẽ, hai lần cùng lúc, chế độ `so`); cả bộ test đứng sau cửa — [docs/may-chu-trung-tam.md](../docs/may-chu-trung-tam.md) mục 7. `test_cua_rust_ghi_nhap_don.py` (cùng cách, chuỗi riêng có kho tệp giả, bản đồ / Bước 1, sổ theo dõi, đơn — so thêm từng byte của thân); đo `tests/may_chu_trung_tam/do_nhap_don.py`; Tiếp nhận / đơn đang mở / tripod: `test_cua_rust_tiep_nhan.py` (cùng cách so, thêm các tệp trong kho; hai lượt chờ tripod gặp tuyến nhận ảnh của Python qua bảng `tripod`); đo: `tests/may_chu_trung_tam/do_tiep_nhan.py`. So hai máy chủ đang chạy: `tests/may_chu_trung_tam/so_cua.py`. Đo tải: `cargo run --release -p may_chu --example do_tai`.

**Thêm một tuyến:** viết hàm trong `src/tuyen/`, thêm dòng vào `BANG`, thêm đường dẫn vào `so_cua.cac_tuyen` (test báo thiếu nếu quên) và dữ liệu giả phủ mọi nhánh vào `test_cua_rust.py`. Sửa một tuyến Python đã chuyển thì sửa bản Rust trong cùng lần sửa rồi chạy `test_cua_rust.py` (cần nhị phân đã dựng); chưa kịp sửa thì bỏ dòng của nó khỏi `BANG`. Tuyến ghi: hàm trong `src/tuyen_ghi/`, dòng `tuyen_ghi!` vào `BANG`, các bước vào `BUOC` của `test_cua_rust_ghi.py` (test báo tuyến chưa được bản Rust làm lần nào) — tuyến của `tiep_nhan` / `don_mo` / `tripod` vào `BUOC` của `test_cua_rust_tiep_nhan.py`.

**TLS:** chưa crate nào cần (PostgreSQL và Python ở cùng máy), nên dựng chéo ARM64 musl không vướng mã C. Phần gọi Google (đăng nhập, Drive) sẽ cần rustls; `ring` và `aws-lc-rs` đều dựng mã C, Windows không có bộ dịch C cho ARM64 Linux → khi tới đó dựng nhị phân trên máy `ubuntu-24.04-arm` của CI (đã có job `python-arm64`), không dựng từ Windows nữa.
