# VBDLIS — Exporter: repo xuất file nạp cho extension (Giai đoạn 2)

Ngày: 2026-12-07 · Trạng thái: **đã vào repo** (Giai đoạn 2, PR #994).
Rà lại 29/12/2026: Walter chốt 28/12/2026 **VBDLIS để sau, hỏi sau** —
exporter giữ nguyên hiện trạng (nhận JSON danh sách TB, chưa nối CSDL,
chưa có API tải file), các câu hỏi ở mục 5 không hỏi tiếp cho tới khi
Walter mở lại. Kế hoạch tổng ở [ke-hoach-tich-hop-vbdlis.md](ke-hoach-tich-hop-vbdlis.md).
Code: `trung_tam/vbdlis_xuat_du_lieu.py` · CLI: `scripts/vbdlis_xuat_du_lieu.py` ·
test: `tests/may_chu_trung_tam/test_vbdlis_xuat_du_lieu.py` (17 test — 29/12/2026, thuần Python, không cần CSDL).

## 1. Định dạng: CSV là chính

- Một file CSV cho mỗi phần: `du-lieu-<đợt>-Phan-k.csv` (`<đợt>` đã làm sạch khi ghép tên file: bỏ dấu, khoảng trắng/ký tự cấm thành `-`, xem [quy-uoc-ten-file.md](quy-uoc-ten-file.md)) (utf-8-sig để Excel Windows mở đúng tiếng
  Việt, xuống dòng CRLF, mọi ô là chuỗi — số 0 đầu CCCD và diện tích `56.5` giữ nguyên).
- Kèm `danh-sach-<đợt>.csv` (12 cột, đúng skill §6) và `khong-xuat-<đợt>.csv` (TB bị loại + lý do).
- XLSX giữ lại qua `tools/vbdlis-dien-nhanh/skill/du-lieu-tool-cam-ly/scripts/json2xlsx.py` đã có
  trong repo — cùng mô hình hàng và cùng 19 cột, nên CSV và XLSX nạp vào extension cho kết quả giống nhau.
- Thư mục `TB <số>/` (TBXN + DDK đã ký) chỉ làm được khi có file ký số — exporter không tự tìm file
  ký số (xem mục 5).

## 2. 19 cột — nguồn dữ liệu từng cột, thiếu thì xử lý ra sao

Mô hình hàng giống `json2xlsx.rows_of`: mỗi TB = 1 dòng `Người nộp` + các dòng `Chủ 1…` + các dòng
`Thửa 1…`. Cột nào ghi ở dòng nào xem bảng dưới (N = Người nộp, C = Chủ, T = Thửa).

| # | Cột | Dòng | Nguồn dữ liệu | Thiếu thì sao |
|---|---|---|---|---|
| 1 | TB | N/C/T | Số TB (TBXN) | **Loại TB** — không có số thì không đối chiếu được |
| 2 | Dòng | N/C/T | `Người nộp` / `Chủ i` / `Thửa i` (sinh từ dữ liệu) | — |
| 3 | Họ tên | N, C | Chủ / người nộp (TBXN; CCCD kẹp trong đơn để đối chiếu) | **Loại TB** nếu người nộp thiếu |
| 4 | Ngày sinh | C | MRZ mặt sau CCCD (skill §4) | Xuất kèm cờ `Cần xem: chưa có ngày sinh` |
| 5 | Năm sinh | C | CCCD (2 số cuối năm) hoặc TBXN | Trống được; có mà không khớp CCCD thì **loại TB** |
| 6 | Giới tính | C | MRZ / mã CCCD (chữ số thứ 4) | Trống được; có mà không khớp CCCD thì **loại TB** |
| 7 | Loại giấy tờ | C | `Căn cước công dân` (mặc định) | Trống được |
| 8 | Số giấy tờ | N, C | CCCD (TBXN; thẻ đúng thì nhập theo thẻ, ghi Ghi chú) | **Loại TB** nếu không phải 9/12 chữ số |
| 9 | Số tờ | T | Thửa trong TBXN | **Loại TB** |
| 10 | Số thửa | T | Thửa trong TBXN | **Loại TB** |
| 11 | Diện tích | T | Thửa trong TBXN, dấu chấm thập phân | **Loại TB** nếu trống / không phải số > 0 / dùng dấu phẩy |
| 12 | MĐSD | T | Thửa trong TBXN; theo cấu hình: `doi_odt` đổi ONT/ONT+CLN → ODT, `giu_ont` giữ nguyên | **Loại TB** nếu trống (cùng luật diện tích — thửa không xác định được loại đất) |
| 13 | Nguồn gốc | T | **Để trống** — extension tự điền theo xã (skill §5); chỉ ghi khi TBXN ghi khác chuẩn | Khác chuẩn thì ghi giá trị khác + cờ `Cần xem` |
| 14 | Thời hạn | T | **Để trống** — như trên | Như trên |
| 15 | Địa chỉ | N, C, T | Đúng như TBXN, dạng `Thôn …, xã …` — không tự đoán tên thôn | Trống được (không loại) |
| 16 | Số biên nhận | N | Sinh từ cấu hình: mẫu `KH2959.{ma_dvhc}.{to}.{thua}` + chế độ | **Loại TB** nếu cấu hình chưa có mẫu |
| 17 | Địa chỉ tài sản | N | Địa chỉ thửa / địa bàn (TBXN) | Trống được |
| 18 | Giấy tờ | N | `Đơn đăng ký; Thông báo xác nhận kết quả đăng ký` | Trống được |
| 19 | Ghi chú | N | Ghi chú gốc + cờ `Cần xem: …` do exporter thêm | — |

Quy tắc chống trùng (skill §2): trùng số TB trong đợt, hoặc trùng CCCD + bộ thửa với đợt trước
(đưa qua `--da-xuat`) → **loại TB**, ghi lý do.

## 3. Số biên nhận theo cấu hình

- `thua_dau` (Cẩm Lý): `KH2959.07519.<tờ>.<thửa>` của thửa đầu — khớp `panel.js` (dòng 2220–2225).
- `noi_moi_thua` (Việt Yên): nối mọi thửa bằng `-`, vd `KH2959.07777.12.45-12.46` — **CHƯA XÁC MINH**:
  trong repo không có code hay ví dụ nào cho dạng nối (chỉ có ghi chú "nối mọi thửa" và ví dụ tên file
  TBXN nối bằng `-` ở skill §6). Kiểm lại trên VBDLIS thật trước lần chạy Việt Yên đầu tiên; khi đó sửa
  một chỗ duy nhất là `tao_so_bien_nhan()` + test `test_so_bien_nhan_viet_yen_noi_moi_thua`.
  TB `noi_moi_thua` có > 1 thửa luôn mang cờ `Cần xem` trong Ghi chú cho tới khi xác minh xong.

## 4. Chia phần

`--phan N`: chia liên tiếp, giữ thứ tự TB, cân theo **số thửa** (không tách riêng đất ở — tool tự xử
lý thửa ONT). `N` lớn hơn số TB xuất được thì lỗi — chọn `N` nhỏ hơn.

## 5. Cần xem / còn thiếu để triển khai (chưa có đáp án — để sau)

Các câu hỏi dưới đây treo nguyên trạng theo chốt của Walter 28/12/2026
(VBDLIS để sau, hỏi sau); chỉ trả lời khi Walter mở lại chủ đề.

1. **Dữ liệu Cẩm Lý đã ở PostgreSQL chưa, hay chỉ có PDF TBXN/DDK trên máy thợ?** (treo từ Giai đoạn 0)
   — Quyết định exporter lấy dữ liệu từ DB hay vẫn qua skill đọc PDF. Hiện exporter nhận đầu vào là
   JSON danh sách TB (hình dạng skill), **chưa nối CSDL**: chưa có hàm truy vấn `ho_so` / `chu_don` /
   `thua`, và bảng ánh xạ từng cột ← bảng/field nào trong DB **chưa viết được** vì chưa đối chiếu
   `trung_tam/ho_so.py`, `chu_don.py` trên main. Khi có đáp án: thêm một lớp chuyển đổi riêng
   (DB → JSON hình dạng skill) rồi nối vào CLI, không sửa logic xuất.
2. **File TBXN/DDK đã ký đang ở đâu?** — Quyết định exporter có đính kèm được thư mục `TB <số>/`
   không. Hiện cột `File TBXN` / `File đơn` trong `danh-sach-*.csv` để trống khi chạy từ DB.
3. **Xã tiếp theo sau Cẩm Lý là xã nào?** — Chỉ có mẫu Cẩm Lý + Việt Yên được gieo (Giai đoạn 1);
   Nghĩa Phương chưa có mã ĐVHC hay giá trị nào trong repo (`MAU_NGHIA_PHUONG` là mẫu chờ kiểm).
4. **Dạng nối số biên nhận Việt Yên** (mục 3) — kiểm lại trên VBDLIS thật.
5. **API tải file** `GET /api/v1/vbdlis/du-lieu` (chỉ quản trị viên) — chưa làm trong đợt chuẩn bị này;
   CLI trên máy quản trị là đủ để chạy thử parity trước, API nối sau khi CLI được nghiệm thu.

## 6. Kiểm parity (kế hoạch Giai đoạn 2)

Cùng một đợt Cẩm Lý, file exporter xuất ra phải khớp file skill đã xuất (số TB, số thửa, số biên nhận,
CCCD, diện tích). Chưa chạy được vì chưa có đợt Cẩm Lý thật trong tay (dữ liệu thật không có ở đây —
xem mục 5.1). File mẫu trong `data/templates/vbdlis/` chỉ để kiểm hình dạng, không phải parity thật:
`data/templates/vbdlis/du-lieu-mau.json` (3 TB giả: 2 xuất được, 1 thiếu diện tích → loại) →
`data/templates/vbdlis/mau-du-lieu-vbdlis.csv`, chạy bằng CLI ở mục 7.

## 7. Chạy thử (local)

```bash
python -X utf8 scripts/vbdlis_xuat_du_lieu.py --tu-json data/templates/vbdlis/du-lieu-mau.json \
    --cau-hinh data/templates/vbdlis/cau-hinh-mau-cam-ly.json --dot "Mau 01-12" --phan 2 --ra /tmp/vbdlis-mau-out
```

Kết quả mẫu: 2 TB, 3 thửa, 1 TB không xuất (thiếu diện tích); Phần 1: 1 TB / 2 thửa, Phần 2: 1 TB / 1 thửa.
Thêm `--da-xuat da-xuat.json` để chống trùng số TB / CCCD + bộ thửa với các đợt trước cùng địa bàn.
Test: `python -X utf8 -m pytest tests/may_chu_trung_tam/test_vbdlis_xuat_du_lieu.py -q` → 17 passed (29/12/2026, thuần Python, không cần CSDL).
