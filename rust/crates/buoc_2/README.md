# `buoc_2` — phần tính của Bước 2 (sổ theo dõi GCN)

Bản Rust của phần **tính** trong `scripts/2_gcn_tracker.py` (GĐ3, [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md)). Không đọc ghi file, không biến môi trường, không biến toàn cục; đường dẫn và địa bàn là tham số. Bản Python là chuẩn: chỗ lạ của script và của pandas làm y như vậy (mục cuối).

## Có gì

| Phần | Bản Python | Ghi chú |
|---|---|---|
| `khung` | `pd.read_excel` (engine openpyxl, trình đọc Python), `concat`, `dropna(how='all')`, `nfc_khung` | Đọc trên bảng ô đã đọc (như `iter_rows(values_only=True)` của sổ read_only, ô lỗi là `O::Loi`) |
| `nguon` | `_doc_sheet`, `_cot_khoa`, `read_source`, `read_dien`, `read_existing`, `chuyen_cau_truc_cu` | Đầu vào `BangSo` = các sheet của một file đã đọc thành bảng ô |
| `ghep` | `merge`, `_dien_trong` | Xung đột nguồn giữ khóa nguyên giá trị (NaN của dòng thiếu khóa) |
| `ghi` | `write_tracker`, `_ghi_tab`, `la_dong_ocr`, `_cong_thuc_dong` | Ra `Vec<SheetRa>`: giá trị như Python gán vào ô (ô dữ liệu "=…" là ô chữ; ô công thức cố ý — cột Kiểm tra — ghi ở `cong_thuc`), kiểu ô (đậm, nền, canh, viền, định dạng "@"), độ rộng cột, chiều cao dòng, khóa khung, lọc, danh sách chọn — để crate `xlsx` ghi file |
| `danh_dau` | `danh_dau`, `SoDong`, `_cung_ten`, `_ghi_chu_them`, `_ghi_chu_lech`, `_o_tep`, `_so_m2`, `_m2`, `_so`, `_mot_gia_tri` | Trait `SoDanhDau` là giao tiếp sổ; `SoDong::o_doi()` = ô đổi + dòng thêm để máy chủ áp vào CSDL như `theo_doi.ap_so` |
| `so_bang` | `SoXlsx`, `mo_so`, `_doc_tab`, `dat_o`, `_them_dong`, phần tính của `danh_dau_da_thu` | Sổ đã nạp (`load_workbook`) dạng bảng ô + ô định dạng "@" + vùng danh sách chọn; `sua` cho biết có phải sao lưu và ghi file |
| `lenh` | `main()` một lượt | Cùng dòng in ra, câu lỗi (SystemExit → mã 1), số đếm; sổ ghi ra dạng mô tả |
| `cua` | — | Gọi theo tên với JSON (bộ ca, bộ so, nơi nối sau này) |
| `o`, `tu`, `cot` | `text`, `chuan_so`, `_s`, `config.nfc_o`; dict của Python; hằng | |

Việc đọc ghi file của `main()` (đọc xlsx thành bảng ô như pandas, ghi file tạm + `os.replace`, dấu sổ `dau_so` và vòng thử lại khi sổ bị ghi ở nơi khác `SoDaDoi`, sao lưu sổ cũ, tham số dòng lệnh / `config.ap_dung_dia_ban`) ở lệnh `banin buoc-2` (`crates/banin/src/buoc_2.rs`). Chưa chuyển: `luu_so` / `danh_dau_da_thu` (Bước 5 đánh dấu sổ file, `config.don_sao_luu`), ghi CSDL của `ap_so`. Định dạng ngày openpyxl tự đặt khi gán ngày giờ vào ô là việc của phần ghi ô (crate `xlsx`), không có trong `SheetRa`.

## Kiểm

```text
cargo test -p buoc_2                                                     # mọi ca trong ca/sinh.json
python -X utf8 rust/crates/buoc_2/ca/sinh_ca.py                          # sinh lại ca từ bản Python (dữ liệu bịa)
python -X utf8 rust/crates/buoc_2/ca/sinh_ca.py kiem                     # bản Python hiện tại còn ra đúng sinh.json không
python -X utf8 rust/crates/buoc_2/ca/so_ngau_nhien.py --so 5000 --hat 7  # so hai bản trên ca ngẫu nhiên có cấu trúc
python -X utf8 rust/crates/buoc_2/ca/kiem_cheo.py                        # sinh lại ca/kiem_cheo.json (lệch gặp khi kiểm chéo)
python -X utf8 rust/crates/buoc_2/ca/do.py                               # đo danh_dau: sổ 30.000 thửa, 5.000 cập nhật
```

- `ca/ca_b2.py` dựng đầu vào bịa (file xlsx thật bằng openpyxl cho phần đọc file), gọi đúng hàm của script, mã hóa [tham số, kết quả] theo dạng của `src/cua.rs`. Tham số đọc file là bảng ô đọc lại từ chính file đó như pandas đọc.
- `ca/sinh.json`: hằng của script, ca dựng tay theo từng nhánh, ca ngẫu nhiên (hạt giống cố định). Sửa hàm Python đã chuyển thì `cargo test` báo lệch: sửa cả bản Rust rồi sinh lại.
- `so_ngau_nhien.py` chạy ví dụ `so_json` (một ca JSON mỗi dòng stdin → một dòng kết quả), in số ca / lệch / "không chắc" theo hàm.
- Bản Rust trả `Loi::KhongChac` (nơi gọi dùng bản Python) khi không chắc làm trùng: số nguyên quá 64 bit hay chuỗi số quá 18 chữ số, chuỗi số thực quá 15 chữ số hay mũ quá ±22 (pandas đọc bằng `precise_xstrtod`, không chắc trùng từng bit), cột bool ghép với cột số, khóa là cột ngày có ô trống, `isdigit()` đúng mà `int()` hỏng ("²"), NaT phải ghi vào ô, tên chủ không phải danh sách chữ.

## Chỗ lạ của bản Python (làm giống, chưa sửa bên Python)

- **Chữ NA của pandas thành ô trống** ở cả nguồn lẫn sổ (`dtype=str` vẫn áp `na_values` mặc định): ô sổ ghi đúng "NA", "N/A", "None", "nan", "null", "#N/A"… (kể cả ở Ghi chú) bị đọc là trống và mất khi Bước 2 ghi lại sổ.
- **`sanitize_objects` của pandas:** ở cột lẫn kiểu, giá trị bằng một giá trị gặp trước (`0` sau `False`, `1.0` sau `1`) bị thay bằng giá trị đó; với `dtype=str` ô `1` sau ô `TRUE` thành "True".
- **`nfc_khung` đổi kiểu số:** `map(...).astype(dtype)` đoán lại kiểu — cột object chỉ có số mà có NaN (thường do một sheet thiếu ô) thành số thực: số tờ 12 ghi lại vào sổ là 12.0; cột chữ có None thành NaN; cột ngày có NaN thành NaT.
- **`concat`:** cột số nguyên mà một sheet khác không có cột đó → số thực (12 → 12.0); bool ghép số nguyên → 1 / 0.
- **Khóa là cột ngày có ô trống:** `fillna('')` không thay NaT nên dòng không bị bỏ như "thiếu Mã tờ-thửa" (bản Rust nhường Python).
- **Khóa là cột ngày không ô trống:** `astype(str)` của cột datetime64 định dạng chung cả cột — mọi ô nửa đêm thì chỉ còn ngày
  ("2026-01-01"), có phần lẻ giây thì cả cột cùng số chữ số lẻ (khác `str()` từng ô; ca ở `ca/kiem_cheo.json`).
- **Chuỗi số trong nguồn:** cả cột là chuỗi số thì thành số (" 12 " → 12, "1e3" → 1000.0, "047" → 47); tiêu đề trùng so bằng `==` (`1 == True` → "True.1").
- **Sheet nguồn chỉ có một dòng** (thiếu dòng tiêu đề) bị coi như không có sheet ("⚠ Không có sheet …").
- **Dòng sổ thiếu Mã tờ-thửa** vào "Xung đột nguồn" với khóa NaN (ô số NaN trong sheet).
- **`text()`** bỏ ".0" cả khi phần trước là chữ số không phải ASCII ("١٢.0" → "١٢"); `SO_RE` dùng `\d` Unicode sau chữ số đầu ASCII nên "1٢" ở cột số ghi thành số 12 ("١٢" thì không: chữ số đầu phải là `[1-9]`).
- **`_so()` / STT của `SoXlsx.them`:** `isdigit()` đúng nhưng `int()` hỏng với "²" → ValueError giữa chừng (Bước 5 in "Không cập nhật được sổ (ValueError: …)").
- **`_so_m2`** nhận mọi chuỗi `float()` nhận ("inf", "1_000", chữ số Ả Rập); diện tích "nan" khác mọi số kể cả chính nó nên `_ghi_chu_lech` luôn báo lệch "sổ ghi nan m²".
- **`SoXlsx.doc` / `ghi`** ném KeyError khi sheet thiếu cột (ví dụ "Diện tích", "Ghi chú"), còn `SoDong.co_cot` luôn đúng; `chuyen_cau_truc_cu` so "CHUACOGIAY_" sau `upper()`; "cùng xã cũ" là `f' {xa} ' in f' {xã 3 cấp} '`.

## Số đo

`ca/do.py`, sổ giả 30.000 thửa, 4.657 cập nhật (2.462 đánh dấu, 154 thêm vào HỒ SƠ OCR, 3.000 ghi chú lệch), máy cloud x86-64, 23/11/2026: bản Python (`SoDong` + `danh_dau` + phần so của `ap_so`) 0,54–0,56 giây; bản Rust phần tính (dựng `SoDong` nhận dữ liệu + `danh_dau` + `o_doi` + bỏ `SoDong`) 0,23 giây — nhanh khoảng 2,4 lần; qua JSON (đổi JSON ↔ cấu trúc) 0,45 giây. Phần lớn thời gian bản Rust là cấp phát / giải phóng chuỗi của sổ (mỗi ô một `String`).
