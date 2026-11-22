# Thử nghiệm (b): điền mẫu Word đơn ĐKĐĐ và Thông báo kết quả bằng Rust

Kế hoạch: [docs/ke-hoach-rust.md](../../../docs/ke-hoach-rust.md) GĐ0. Đo ngày 22/11/2026, Windows 11 16 luồng, lúc nhiều phiên khác đang chạy (thời gian chỉ để so với nhau). Không phải bản dùng thật.

## Kết luận: ĐẠT — sửa thẳng XML

| Cách | Kết quả |
|---|---|
| **Sửa thẳng XML** (`src/tai_lieu.rs`, `don.rs`, `thong_bao.rs`) | **ĐẠT.** 33 / 33 đơn, 97 / 97 thông báo và hai file gộp (30 và 300 thông báo) **trùng bản Python ở mọi phần của gói**: XML chuẩn hóa (C14N) của từng phần giống hệt, cùng quan hệ, loại nội dung, ảnh. |
| **docx-rs 0.4.22** (`src/qua_docx_rs.rs`) | **KHÔNG ĐẠT.** Chỉ để tạo file mới; mở mẫu rồi lưu đã làm khác 20–22 phần: mất `theme`, `customXml`, `styles.xml` còn 101 KB / 411 KB, viết lại `document.xml`, `numbering`, `settings`, `fontTable`; trang in lệch 5,9 % điểm ảnh; **panic** (`unreachable code`, `run.rs:401`) khi mẫu có trường số trang ở chân trang. |

Khuyến nghị GĐ3: sửa thẳng XML cho cả đơn lẫn thông báo, không dùng docx-rs. Cần quy ước "không panic" cho mọi thư viện đọc file người dùng.

## Đã thử gì

- **Đơn** (`don_dang_ky.tao_don`, `don_word`): ba mẫu theo git × (đủ ô có chữ ký + CCCD, không ký, để trống); mẫu nhiều thửa với 0 / 3 / 25 thửa. Cùng ba mẫu sau khi **Word thật mở và lưu lại** (rsid, proofErr, run tách khác). Thêm **mẫu khó**: ô `{{HO_TEN}}` chia ba run khác định dạng, dấu trang, đầu trang có ảnh, chân trang có số trang, bảng lồng, ảnh sẵn trong mẫu trùng ảnh CCCD chèn vào (dùng chung một phần).
- Phần khó chạy đúng: gom run khi ô bị tách, dòng "Kính gửi" đậm, dòng giấy tờ, dòng ngày nghiêng cả dòng, bảng thửa thêm dòng + ô gộp 8 cột + bỏ viền, bớt dòng trống khi có chữ ký, ảnh PNG / JPEG theo dpi ghi trong file, ngắt trang CCCD đúng cỡ thẻ.
- **Thông báo** (`don_dang_ky.tao_thong_bao`): đất ở, nông nghiệp một thửa, nhiều thửa **từ 0 tới 45 thửa** (qua đủ bốn mức co chữ), số / ngày / nội dung xác nhận / nơi nhận mặc định và tự gõ. Ước chiều cao (`_cao_uoc_mm`) viết lại, chọn đúng mức ở cả 97 ca.
- **Gộp** (`thong_bao_kq.gop`): section `oddPage`, đoạn khép section.
- Đơn và thông báo hiện **không có** ô đánh dấu, đầu / chân trang trong mẫu thật.

| Mở bằng | Kết quả (6 file: ba đơn, đơn từ mẫu khó, thông báo 20 thửa, gộp 30) |
|---|---|
| Word thật (`OpenAndRepair=False`) | mở được; số trang, đoạn, bảng, ảnh, section bằng bản Python (gộp 30: 59 trang, 30 section) |
| LibreOffice → PDF | cùng số trang, **không lệch điểm ảnh nào** |

Cây XML (`vong`): đọc rồi ghi lại 7 mẫu, XML chuẩn hóa không đổi.

### Khác biệt còn lại

| Khác biệt | Ghi chú |
|---|---|
| Khoảng trắng thụt dòng giữa thẻ, thứ tự thuộc tính, thứ tự phần trong zip | Vô hại, so C14N bỏ qua |
| Ký tự điều khiển trong chữ nhập | Python ném lỗi (lxml từ chối), Rust bỏ ký tự đó. GĐ3 phải chọn một; nên giữ bỏ ký tự |
| Địa danh / nơi nhận mặc định theo địa bàn | Lõi `config` (GĐ2), ca thử truyền thẳng |
| Diện tích viết dạng lạ (`1e3`, số trên 28 chữ số) | `rust_decimal` khác `Decimal` của Python; không có ca thật |
| `isdigit` / `isalpha` so `is_numeric` / `is_alphabetic` ở vài ký tự hiếm ("½") | Chỉ ảnh hưởng ước chiều cao |

Phần ngoài phạm vi: dựng HTML xem trước (`html_don`), in PDF bằng trình duyệt, ghép in hai mặt, sổ số thông báo.

## Tốc độ

| Việc | Python | Rust | Nhanh hơn |
|---|---:|---:|---:|
| Một đơn (kèm ảnh) | 140–230 ms | 15–18 ms | ~10 lần |
| Một thông báo (trung bình 0–45 thửa) | 490–670 ms | 59 ms | ~9 lần |
| Gộp 30 thông báo | 4,8–5,3 s | 0,08 s | ~60 lần |
| Gộp 300 thông báo (17 MB XML) | 168–271 s | 0,7–2,1 s | ~130 lần |

Bẫy gặp phải: biên dịch lại biểu thức chính quy ở mỗi lời gọi làm gộp 300 chậm 18 s; biên dịch một lần (`LazyLock`) còn 2 s, file ra giống từng byte. Phần còn lại của một file đơn lẻ chủ yếu là đọc và nén lại `styles.xml` 350 KB.

## Công cho GĐ3

| Việc | Công |
|---|---|
| Tách `chung/` + `tai_lieu.rs` thành thư viện "sửa docx" có test | 1–2 ngày |
| Đơn + thông báo trọn vẹn (nối lõi GĐ2: địa bàn, loại đất, sổ đơn, sổ số thông báo) | 3–4 ngày |
| `html_don` (xem trước / in) + gọi trình duyệt in PDF + ghép hai mặt (lopdf) | 4–5 ngày |
| Cổng so C14N trên đơn đã lưu thật (máy quản trị) | 1–2 ngày |

Tổng phần Word khoảng **2 tuần**. `html_don` (khoảng 350 dòng, đọc kiểu từ Word ra CSS) là phần chưa thử, nên đưa vào cổng GĐ3.

Chưa thử: dữ liệu thật, Word trên Mac, mẫu người dùng thêm hộp chữ / ô đánh dấu / theo dõi thay đổi, ảnh EXIF không có JFIF, LibreOffice ARM64.

## Chạy lại

```bash
export CARGO_TARGET_DIR=<thư mục không dấu>
cd rust/thu-nghiem/mau-word && cargo build --release
python -X utf8 so/chay.py <exe> <thư mục làm việc>                       # mọi ca + docx-rs
python -X utf8 ../mau-excel/so/mo_that.py word <chuẩn.docx> <thử.docx>   # Word thật (phiên ẩn riêng)
python -X utf8 ../mau-excel/so/mo_that.py pdf <chuẩn> <thử> <thư mục>
```

`mac_dinh.docx`: mẫu trắng mặc định của python-docx 1.2 (giấy phép MIT), nguồn của `Document()` mà thông báo đang dựng từ đó.
