# Phần Rust

Workspace của việc chuyển dần sang Rust ([docs/ke-hoach-rust.md](../docs/ke-hoach-rust.md)). Mỗi phần nghiệp vụ một crate thư viện trong `crates/`, kèm nhị phân khi có lệnh để gọi; chỉ tạo crate khi có mã.

| Crate | Làm gì | Bản Python |
|---|---|---|
| `crates/loi` | Lõi nghiệp vụ thuần, không đọc ghi: chữ, mã, tờ / thửa, quy đổi tờ, địa chỉ 2 cấp, ngày, số, nhãn và hình học bản đồ; đọc chữ thẻ / GCN / đơn ĐKĐĐ và dựng dòng BIEU 01 (mục *Lõi nghiệp vụ*) | `scripts/config.py`, `scripts/ocr`, `scripts/ban_do`, `ui/core` — bảng hàm ở `crates/loi/ca/ca.py` |
| `crates/py` | Module Python `banin_loi` (PyO3, ABI ổn định từ Python 3.12) gọi `crates/loi` | `scripts/loi_rust.py` chọn bản |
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
```

`cargo build` trần không dựng `crates/py` (`default-members`): cdylib không dựng được cho musl tĩnh. CI chạy lại cả bốn và dựng hai nền dưới mỗi khi PR đổi `rust/**` (`.github/workflows/rust.yml`).

**Máy Oracle (Ubuntu 24.04 ARM64)** — dựng ngay trên Windows / Linux x64, không cần trình liên kết ngoài (`.cargo/config.toml` dùng `rust-lld` đi kèm Rust; musl tĩnh nên chạy được trên mọi Linux ARM64):

```text
rustup target add aarch64-unknown-linux-musl
cargo build --release --locked --target aarch64-unknown-linux-musl
```

File ra: `<CARGO_TARGET_DIR>/aarch64-unknown-linux-musl/release/banin-phu-phan-loai`. Đưa lên máy chủ: `dua_len.py … --rust <file đó>` (docs/may-chu-trung-tam.md mục 9).

## So với bản Python

`tests/may_chu_trung_tam/test_phu_rust.py` chạy hai bản trên cùng file giả rồi so bằng `trung_tam/so_xlsx.py` (cần nhị phân đã dựng: tìm ở `TRUNG_TAM_PHU_RUST`, `CARGO_TARGET_DIR`, `rust/target`; không có thì bỏ qua). So tay hai file:

```text
python -X utf8 -m trung_tam.so_xlsx <a.xlsx> <b.xlsx>
```

Chỉ in vị trí và loại lệch, không in giá trị ô — dùng được với file thật.

## Lõi nghiệp vụ: `crates/loi`, `crates/py`

Cùng đầu vào thì cùng kết quả với bản Python ở mọi ca; chỗ Python và Rust khác nhau (khoảng trắng, `\d`, `\w`, `isdigit`, `casefold`, `round`, `sum`, `float()`, thứ tự set…) ghi ở đầu `crates/loi/src/py.rs` và `tap.rs`. Cấu hình địa bàn là tham số, không có biến toàn cục. Đầu vào không chắc làm trùng (số quá 18 chữ số, "²" ở chỗ cần số, tên file có dấu đường dẫn, tọa độ quá lớn…) trả `Loi::KhongChac`, bên Python chạy bản cũ.

**Đọc giấy tờ** (`trang`, `the`, `gcn`, `bang_gcn`, `chu_gcn`, `don`, `quy_tac`, `dong`): kết quả là `gia::V` — dict lồng nhau giữ thứ tự khóa như bản Python, vì JSON hồ sơ và dòng rà soát dùng thẳng. Mẫu `re` chép nguyên văn vào `mau!(TEN, r"…", "cờ")`; `mau.rs` đổi `\s` `\w` `\b` `$` và IGNORECASE cho đúng nghĩa Python, vị trí tính theo ký tự, mẫu có nhìn trước / sau chạy bằng fancy-regex (đã tắt phần tối ưu của nó) sau khi lọc bằng crate regex. `$` ở cuối đoạn nhìn trước viết `\n?\z`. Trang có tọa độ từ (Tesseract) mà cần đọc lại dòng tên thì nhường bản Python.

**Bộ ca** (`crates/loi/ca/`, dữ liệu giả): `sinh.json` (ca biên, ca ngẫu nhiên; trang giấy tờ lấy từ `thu.json` rồi làm hỏng chữ) và `thu.json` (lời gọi thu từ bộ pytest), mỗi ca là [tham số, kết quả bản Python]. `cargo test` so bản Rust, `tests/test_loi_rust.py` so cả bản Python lẫn module `banin_loi`. Sửa một hàm Python đã chuyển thì test báo ca lệch: sửa cả bản Rust, rồi

```text
python -X utf8 rust/crates/loi/ca/sinh_ca.py
PYTHONPATH=rust/crates/loi/ca python -X utf8 -m pytest tests -q -p ca      # thu lại, khoảng 17 phút; chỉ khi cần ca mới
python -X utf8 rust/crates/loi/ca/sinh_ca.py loc
```

Chạy lại mọi ca bằng một module đã dựng, chỉ cần Python trần: `python -X utf8 rust/crates/loi/ca/ca.py so <file .dll / .so>`.

**Bật ở máy** (mặc định tắt): đặt rồi khởi động lại chương trình Python.

| Biến | Giá trị |
|---|---|
| `BANIN_LOI_RUST` | `0` / không đặt: bản Python, hàm không bị bọc. `1`: bản Rust. `so`: chạy cả hai, trả bản Python, ghi tên hàm và số lần lệch (không ghi giá trị) |
| `BANIN_LOI_RUST_TEP` | Đường dẫn file module đã dựng (`banin_loi.dll` / `libbanin_loi.so`, không phải đổi đuôi). Không đặt thì `import banin_loi` |

Hàm chỉ gắn `@loi_rust.chon` khi nhanh từ 2 lần kể cả vỏ chọn bản (khoảng 0,1 µs mỗi lời gọi); hàm quá nhỏ (`nfc`, `chuan_to`…) nhận bảng lớn mỗi lần gọi (`thon_cua_thua`, `to_thua_bddc`…), sửa tham số tại chỗ (`ap_dung_nguon_goc`, `merge_cards` — chế độ `so` chạy hai bản trên cùng đầu vào) hay tốn công đổi dict hơn công tính (`build_rows`, `ly_do_xem_lai`, `classify`…) có bản Rust và ca để các bước sau gọi thẳng, chưa nối vào Python.

**Dựng cho máy Oracle** (Ubuntu 24.04 ARM64): module phải liên kết glibc của Python đang chạy nên không dùng musl. Job `module Python ARM64` của `rust.yml` dựng trên máy `ubuntu-24.04-arm`, chạy lại mọi ca bằng Python 3.12 rồi để file ở mục Artifacts. Từ Windows mã biên dịch được (`--target aarch64-unknown-linux-gnu`) nhưng thiếu bộ liên kết kèm thư viện glibc ARM64 nên chưa ra file.

## `phu_phan_loai`: cách làm

Sửa thẳng XML trong gói zip, không nạp cả bảng tính: quét các dòng, chỉ viết lại dòng có quy chủ / hồ sơ; phần khác của sheet và mọi phần khác của gói chép nguyên từng byte (sheet không đổi không phải nén lại). Nhờ vậy nhanh và không mất những thứ openpyxl bỏ khi ghi lại (chữ nhiều định dạng ở ô không sửa, giá trị công thức đã tính, phần mở rộng của Excel).

Khác bản Python đã biết, đều là giữ nhiều hơn file gốc: các thứ vừa nêu còn lại; `docProps` không bị ghi lại; ô ngày ngoài giới hạn giữ số gốc thay vì thành `#VALUE!`. Chỗ nào không chắc trùng openpyxl thì báo lỗi, thoát mã 1, để `phan_loai_sheet._phu` lùi về Python: dòng phải sửa có ô gộp, mã / ô quy chủ là số có thể là ngày mà giá trị mới trùng, công thức dùng chung, hàng hay ô không đúng thứ tự, XML không phải UTF-8, tab quy chủ cũ có phần phụ, mã thửa rỗng.
