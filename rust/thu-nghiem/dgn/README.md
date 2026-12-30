# Thử nghiệm (d): đọc .dgn qua MicroStation bằng Rust

Thử nghiệm quyết định (d) của [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md), làm 22/11/2026. Mã để trả lời được / không được, **không phải bản dùng thật**; crate đứng riêng, không thuộc workspace `rust/`. Phần thuần (đọc DXF, ghép nhãn, đổi tọa độ, dựng tờ) đã thành crate `rust/crates/ban_do` và lệnh `banin xuat-ban-do` (24/11/2026, [rust/README.md](../../README.md) mục *Bản đồ*); phiên MicroStation qua COM thành crate `rust/crates/microstation` (24/11/2026, GĐ6; bỏ phần quét từng phần tử).

## Kết luận: ĐẠT, có điều kiện

Rust thay được pywin32, ezdxf và pyproj cho việc đọc bản đồ. Trên 3 file thật (một V7, hai V8; một file chữ chuyển mã hai lần) JSON tờ trùng hệt bản Python. Đường đang dùng (MicroStation xuất DXF rồi đọc) xong mỗi file trong 0,7–2,0 giây kể cả mở file, bản Python 2,8–6,0 giây.

Điều kiện trước khi bật ở GĐ6:

1. Chạy đủ 211 file .dgn của Cẩm Lý qua cả hai bản và so từng tờ. Mới có 3 file qua MicroStation bằng Rust.
2. Chốt cách xếp cạnh cùng góc khi dựng đa giác (mục *Phần thuần*): 45 / 209 tờ có vài đa giác khác nếu dùng mọi nét của bản vẽ. Qua `xu_ly` thật thì chỉ một tờ khác, một thửa không nhãn.
3. Canh giờ cả lúc khởi động MicroStation (hộp thoại bản quyền). Bản thử chỉ canh từ lúc đã có phiên.
4. Máy đọc vẫn là Windows có MicroStation V8i, như hiện nay. Không bỏ được MicroStation (mục *Đọc thẳng DGN*).

## Bằng chứng

Máy chính, MicroStation 08.11.09.578 (32 bit), chương trình Rust 64 bit, file .dgn chép sang thư mục tạm, mở chỉ đọc. Trước và sau mỗi lượt không có `ustation.exe` nào.

### So JSON và tốc độ

| File (số đoạn / nhãn) | Xuất + đọc DXF: Python | Rust | Quét COM: Python | Rust, gọi như Python | Rust, lấy cả lô |
|---|---:|---:|---:|---:|---:|
| DC30 Vũ Xá, V7 (931 / 476) | 5,27 + 0,72 s | 0,85 + 0,004 s | 31,3 s | 12,3 s | 15,2 s |
| DC 90 Cẩm Lý, V8 (1.526 / 629) | 3,44 + 0,17 s | 0,47 + 0,004 s | 68,6 s | 40,6 s | 16,8 s |
| to51 Đan Hội, V8 (2.375 / 1.083) | 2,59 + 0,24 s | 0,24 + 0,006 s | 40,3 s | 15,3 s | 21,5 s |

Mỗi ô đo một lần; mở file 0,5–1,3 s (Rust) và 0,4–3,9 s (Python, lượt đầu máy còn nguội). Cột Python gồm lượt mở lại file bên trong `xuat_dxf` / `doc_com`; cột Rust không gồm lượt mở file.

- **Dữ liệu thô** (level, kiểu, số đỉnh, tọa độ, chữ, thứ tự) trùng hệt ở cả ba cách, cả ba file: 0 lệch, tọa độ lệch 0.
- **JSON tờ** sau `xuat_ban_do.xu_ly` (số thửa, chủ, level ranh, VN-2000, WGS84) trùng hệt; cách DXF còn trùng tờ đang dùng trong `data/`: 60, 60, 165 thửa.
- **Vì sao DXF nhanh hơn:** `SendKeyin` chạy đồng bộ, trả về khi DXF đã ghi xong. Bản Python ngủ từng giây và đợi cỡ file bằng nhau hai lượt. Rust kiểm "kết thúc bằng EOF và mở độc quyền được". Sửa được ngay ở bản Python, khoảng 2–4 giây mỗi file.
- **Quét COM không đáng dùng làm đường chính** dù bằng Rust: 8.000–26.000 lượt đi-về, mỗi lượt 0,6–1,8 ms nằm ở phía MicroStation. Lấy cả lô (`BuildArrayFromContents`, hỏi `Type` một lần) giảm 45 % số lượt, thời gian thì lúc nhanh lúc chậm hơn. Quét COM của to51 ra 1.690 đoạn so với 2.375 của DXF ở **cả hai** bản; chưa tìm nguyên nhân.
- Gọi muộn qua IDispatch làm được hết: BSTR Unicode, bool, số, đối tượng con, `Point3d` (VT_RECORD), mảng `Point3d` (SAFEARRAY), mảng đối tượng, IUnknown phải hỏi lại IDispatch (`CreateObjectInMicroStation`), EXCEPINFO. Thư viện kiểu của MicroStation là dual nên sinh sẵn lớp gọi sớm cũng được, không cần vì COM không phải đường chính.

### Lỗi, hết giờ, dọn phiên (thử trên MicroStation thật)

| Tình huống | Kết quả |
|---|---|
| Quét đang chạy, hết 3 giây | 3,2 giây thì trả lỗi `HetGio`, ustation đã tắt |
| Giết chương trình Rust (`taskkill /F`) giữa phiên | Windows tắt luôn ustation (Job `KILL_ON_JOB_CLOSE`). Bản Python phải ghi file PID, lượt sau mới dọn |
| Đang có `ustation.exe` | Từ chối **trước** khi gọi COM (`DangMo`), không đụng phiên kia. Bản Python gọi `DispatchEx` rồi mới biết |
| Xong việc | `Quit`, tự thoát trong 0,2–0,4 giây, không sót tiến trình, DXF tạm đã xóa |
| File DXF cụt, số hỏng, không phải UTF-8 | Lỗi có số dòng, không sập (test) |
| Sai tên hàm, lỗi do ứng dụng ném, sai kiểu trả về | Phân biệt được từng loại (test với `Scripting.Dictionary`) |

Giữ tay nắm tiến trình suốt phiên nên không lo Windows cấp lại PID.

### Phần thuần, so với Python

`so_voi_python.py` chạy trên dữ liệu giả; đưa thêm raw.json thì so cả trên đó.

| Phần | Kết quả | Tốc độ Python → Rust |
|---|---|---|
| `dung_da_giac` (nối đầu mút, tách chỗ cắt, dựng mặt), lưới giả 8², 25², 60² | 4.891 đa giác trùng từng bit | 0,29 → 0,024 s (60²) |
| Như trên, 209 tờ raw thật, dùng **mọi** nét | 164 tờ trùng, 45 tờ lệch vài đa giác | 111,8 → 13,1 s |
| Giải mã nhãn (TCVN3, mã kép, ký tự thay), 4.000 nhãn giả | Trùng | 0,063 → 0,006 s |
| Như trên, 209 tờ raw thật | Trùng cả 209 | |
| VN-2000 → WGS84 (`proj4rs`), 20.000 điểm | Lệch xa nhất 3·10⁻⁶ mm, 0 điểm khác sau làm tròn 7 số lẻ | 0,23 → 0,007 s |
| Đọc DXF giả: block xoay, co giãn, lật, lồng ba lớp, MTEXT nhiều mã | Trùng, tọa độ lệch ≤ 5·10⁻¹⁰ m | |

45 tờ lệch: Python giữ hàng xóm của đỉnh bằng `set`, hai cạnh cùng góc xếp theo thứ tự băm; Rust theo thứ tự chèn. Đổi bản Python sang giữ thứ tự chèn thì trùng hệt Rust ở cả 45 tờ. Chạy `xu_ly` hai cách trên 45 tờ đó: 44 tờ không đổi thửa nào, Cẩm Lý tờ 27 bớt một thửa không nhãn 25.767 m². Nên sửa bản Python sang thứ tự chèn trước rồi mới so.

## Bẫy gặp phải

- **`serde_json` mặc định đọc số thực lệch tới một đơn vị cuối.** Phải bật `float_roundtrip`, không thì so "trùng" với Python luôn lệch. Áp dụng cho mọi phần Rust đọc JSON có số thực.
- `GetIDsOfNames` cũng là một lượt sang MicroStation: phải xếp lỗi "máy chủ RPC chết" ở cả đó, không thì lượt quét chạy tiếp hàng nghìn phần tử lỗi.
- Nhớ DISPID theo loại giao diện, không theo tên: `Origin` của cell, chữ, text node là ba DISPID khác nhau.
- Crate `dxf` 0.6 (bảng mục 4 của kế hoạch) không dùng: không trải block, không bóc mã MTEXT. Bộ đọc riêng khoảng 350 dòng là đủ.
- `towgs84` của `proj4rs` dùng được nguyên chuỗi PROJ hiện nay.

## Thấy thêm ở bản Python (chưa sửa)

Phần tử bị lật (extrusion 0,0,−1: cell lật gương) được `doc_dgn.read_dxf` trả nguyên hệ OCS nên x đổi dấu. Raw đang có 29 nhãn và 14 đoạn như vậy ở 6 tờ: Cẩm Lý 111, 112; Đan Hội-NN và Đan Hội-Ở 61, 72. `dxf::Lat::That` trả tọa độ thật; `Lat::NhuPython` giữ như cũ để so trùng.

## Đọc thẳng DGN, không cần MicroStation (chỉ nghiên cứu, không cài)

Trong 211 file của Cẩm Lý có 187 file V8 (OLE), 24 file V7.

| Cách | V7 | V8 | Giấy phép, giá | Nhận xét |
|---|---|---|---|---|
| GDAL driver [DGN](https://gdal.org/en/stable/drivers/vector/dgn.html) | Có | Không | MIT, có sẵn trong GDAL | Chỉ đủ 24 file, thêm phụ thuộc C++ lớn |
| GDAL driver [DGNv8](https://gdal.org/en/stable/drivers/vector/dgnv8.html) | Không | Có | Phải dựng kèm thư viện ODA (đóng) | Cell bị tách rời, chữ thành điểm |
| ODA Drawings SDK | Có | Có | Thành viên [Commercial](https://www.opendesign.com/pricing.md) khoảng 3.000 USD năm đầu, 2.250 USD / năm, tối đa 100 bản; Sustaining 7.500 / 4.500 USD (đọc từ kết quả tìm trên mạng, chưa hỏi ODA) | Chắc nhất, C++ nên phải viết lớp cầu; trả phí hằng năm |
| [cadkit-dgn](https://crates.io/crates/cadkit-dgn) 0.5.4 | Có | Có | MIT hoặc Apache-2.0 | Rust thuần, viết sạch. Mới từ 01/10/2026, 17 bản trong 7 tuần, 10 sao GitHub, 0.x, chưa được ứng dụng ngoài xác nhận |
| LibreDWG, crate `dwg*` | Không | Không | | Chỉ DWG |

Đề xuất: giữ MicroStation ở GĐ6. `cadkit-dgn` đáng thử riêng **sau khi người dùng đồng ý** cài: đã có sẵn raw của 209 tờ làm chuẩn, so level, số đoạn, tọa độ, chữ TCVN3 là biết. Nếu trùng thì Mac và máy chủ Linux cũng đọc được bản đồ. Chưa chạy nên chưa biết đúng tới đâu.

## Ước lượng công

Ước lượng, tính theo nhịp làm hiện tại; phần đầu thuộc GĐ6, phần sau thuộc GĐ2.

| Việc | Ngày |
|---|---:|
| Phiên MicroStation bản thật: canh cả lúc khởi động, thông báo tiếng Việt, ⏹ Dừng, log tiến độ, thử lại file lỗi | 2–3 |
| `xuat_ban_do` (tham số, file tổng, raw dùng lại, ghi file tạm), chạy ngầm, nối máy thợ | 2–3 |
| So 211 file hai bản, sửa chỗ lệch | 1–2 |
| **GĐ6** | **5–8** |
| `ghep`, `khung_to`, `phan_loai`, `xu_ly` (chọn level) và test | 4–6 |
| `hinh_hoc`, giải mã nhãn, đổi tọa độ, đọc DXF | 1 (đã có ở đây) |
| **GĐ2** | **5–7** |

Nên bỏ cách quét COM (`--cach com`) ở bản thật: chậm 14–86 lần, to51 còn thiếu đoạn. Không mang `com-lo` theo.

## Rủi ro còn lại

- Hộp thoại bản quyền / file hỏng lúc khởi động hoặc mở file: cơ chế canh giờ đã thử với lượt quét dài, **chưa** thử với hộp thoại thật.
- MicroStation bận (`RPC_E_CALL_REJECTED`) có vòng thử lại 5 giây, chưa gặp thật nên chưa thử.
- File tổng nhiều tờ (12 MB), file có tham chiếu ngoài: chưa thử bằng Rust.
- Một phiên mỗi máy như cũ: V8i đơn thể hiện.

## Chạy lại

```
export CARGO_TARGET_DIR=/c/Users/<…>/rust-target/rust-thu-dgn
cargo test  --manifest-path rust/thu-nghiem/dgn/Cargo.toml            # 13 test, không cần MicroStation
cargo build --release --manifest-path rust/thu-nghiem/dgn/Cargo.toml
python -X utf8 rust/thu-nghiem/dgn/so_voi_python.py <thu-dgn.exe> <thư mục tạm> [<raw.json>…]
thu-dgn ms <thư mục ra> <file.dgn>…      # mở MicroStation ngầm; từ chối nếu máy đang mở MicroStation
```

Các lệnh khác ở đầu `src/main.rs`. `unsafe` nằm ở `com.rs`, `tien_trinh.rs` và một lượt gọi Win32 (tên ngắn 8.3) trong `microstation.rs`.
