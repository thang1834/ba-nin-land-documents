# Quy tắc Rust idiomatic (tham khảo BeautifulRust)

Tham khảo [morganlinton/BeautifulRust](https://github.com/morganlinton/BeautifulRust)
(MIT) — bộ skill dạy agent viết/review/port Rust đúng phong cách bản địa.
Áp dụng cho Bá Nin từ 16/12/2026; LMS dùng cùng chuẩn.

## Lint đã bật (rust/Cargo.toml, workspace.lints.clippy)

| Lint | Mức | Ý nghĩa |
|---|---|---|
| `dbg_macro` | deny | Không để sót `dbg!` trong code |
| `redundant_clone` | warn | Clone thừa — mượn (`&`) thay vì sao chép |
| `clone_on_ref_ptr` | warn | `Arc/Rc::clone(&x)` rõ ý thay vì `x.clone()` |
| `string_add` | warn | Cộng chuỗi bằng `+` tốn cấp phát; dùng `format!`/`push_str` |

CI `rust.yml` chạy clippy `-D warnings` nên warn cũng chặn gộp như deny.
Lint có sẵn từ trước: `unwrap_used`, `expect_used`, `panic`, `todo`,
`unimplemented` đều deny; `unsafe_code` forbid.

## Quy tắc viết

1. **Mượn trước, clone sau**: tham số `&str`/`&[T]` thay vì `String`/`Vec<T>`
   khi chỉ đọc; chỉ clone khi cần sở hữu thật và ghi lý do nếu không rõ.
2. **Result/enum thay mã lỗi/cờ**: lỗi là enum có kiểu, trạng thái là enum
   thay vì chuỗi/`bool` rời; không `unwrap` ngoài test.
3. **Iterator thay vòng lặp chỉ số**: `iter().map/filter/collect`, tránh
   `for i in 0..len` và clone trong vòng lặp.
4. **Port giữ hành vi**: chuyển Python → Rust phải port test/ca chuẩn trước,
   so parity (bộ ca `sinh.json`/`thu.json`) rồi mới đổi ruột.
5. **Review theo rule**: mỗi nhận xét review trích quy tắc bị vi phạm và
   cách sửa, như skill `rust-review` của BeautifulRust.

## Không áp dụng

- Không cài skill/plugin ngoài vào repo; chỉ học quy tắc + lint.
- Không nới lint cũ; thêm lint mới phải kiểm vi phạm hiện có trước.
