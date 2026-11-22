# Phần Rust

Workspace của việc chuyển dần sang Rust ([docs/ke-hoach-rust.md](../docs/ke-hoach-rust.md)). Mỗi phần nghiệp vụ một crate thư viện trong `crates/`, kèm nhị phân khi có lệnh để gọi; chỉ tạo crate khi có mã.

| Crate | Làm gì | Bản Python |
|---|---|---|
| `crates/phu_phan_loai` | Lệnh `banin-phu-phan-loai <vào.xlsx> <quy_chu.json> <ra.xlsx>`: phủ quy chủ / hồ sơ lên danh sách phân loại ([docs/may-chu-trung-tam.md](../docs/may-chu-trung-tam.md) mục 5n) | `trung_tam/phan_loai_phu.py` |

## Quy tắc

- Phiên bản thư viện khai ở `[workspace.dependencies]` của `Cargo.toml`, crate dùng `<tên>.workspace = true`; `Cargo.lock` theo git.
- Cấm `unsafe`, `unwrap`, `expect`, `panic!` trong mã chạy thật (`[workspace.lints]`); test thì được (`clippy.toml`).
- Ưu tiên crate thuần Rust: có crate dựng mã C thì hết dựng chéo được như dưới.
- Câu lỗi không mang giá trị ô (họ tên, CCCD): vào nhật ký máy chủ.

## Dựng và kiểm

Đường dẫn dự án có dấu hay làm hỏng bước dựng: đặt `CARGO_TARGET_DIR` ra chỗ không dấu (ví dụ `C:\Users\<người>\dev\rust-target\banin`).

```text
cd rust
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cargo build --release
```

CI chạy lại cả bốn và dựng hai nền dưới mỗi khi PR đổi `rust/**` (`.github/workflows/rust.yml`).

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

## `phu_phan_loai`: cách làm

Sửa thẳng XML trong gói zip, không nạp cả bảng tính: quét các dòng, chỉ viết lại dòng có quy chủ / hồ sơ; phần khác của sheet và mọi phần khác của gói chép nguyên từng byte (sheet không đổi không phải nén lại). Nhờ vậy nhanh và không mất những thứ openpyxl bỏ khi ghi lại (chữ nhiều định dạng ở ô không sửa, giá trị công thức đã tính, phần mở rộng của Excel).

Khác bản Python đã biết, đều là giữ nhiều hơn file gốc: các thứ vừa nêu còn lại; `docProps` không bị ghi lại; ô ngày ngoài giới hạn giữ số gốc thay vì thành `#VALUE!`. Chỗ nào không chắc trùng openpyxl thì báo lỗi, thoát mã 1, để `phan_loai_sheet._phu` lùi về Python: dòng phải sửa có ô gộp, mã / ô quy chủ là số có thể là ngày mà giá trị mới trùng, công thức dùng chung, hàng hay ô không đúng thứ tự, XML không phải UTF-8, tab quy chủ cũ có phần phụ, mã thửa rỗng.
