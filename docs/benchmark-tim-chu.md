# Benchmark baseline tìm-chu (tim-chu) — #1340

Đo baseline `GET /api/v1/dia-ban/{id}/ban-do/tim-chu?q=` sau #1219 (chỉ mục tên bỏ dấu) và #1231 (nhớ thân đóng gói),
chỉ dữ liệu tổng hợp seed `20261123`, không dữ liệu thật. File đo: `tests/may_chu_trung_tam/do_tim_chu.py`.

```sh
BANIN_DO_LAN=10 python -X utf8 -m pytest tests/may_chu_trung_tam/do_tim_chu.py -q -s
```

## Điều kiện đo baseline trong bộ nhớ (23/12/2026)

- Máy: VM Linux dùng chung của phiên làm việc (4 vCPU thấy được, RAM 8 GB, đang có việc song song khác), Python 3.12.3.
  **Không phải VPS, không phải máy quản trị** — số dưới đây là chi phí quét chỉ mục + xứ đồng + đóng gói JSON trong
  tiến trình Python, chưa gồm SQL (`_moc`/`cac_bo`), HTTP, cửa Rust. Baseline đầu-cuối Python ↔ Rust (phần HTTP của
  file đo, dùng lại fixture `hai`/`_gieo` của `do_ban_do.py`) cần máy có CSDL thử `banin_thu` + bản release
  `banin-may-chu`; môi trường đo lần này không có cả hai nên phần HTTP tự bỏ qua — #1340 giữ mở cho lượt đo đó.
- Mỗi truy vấn: 1 lượt lạnh (chỉ mục đã dựng) rồi `BANIN_DO_LAN=10` lượt ấm; bảng ghi lạnh / trung vị ấm / p95 ấm (ms).
  Kết quả chỉ mục đối chiếu khớp `BD.tim_theo_chu` / `BD.tim_xu_dong` quét trực tiếp ở mọi truy vấn × cỡ.
- Cỡ: S 6 tờ × 50 = 300 thửa; M 60 tờ × 500 = 30.000 thửa; L 313 tờ × 50 = 15.650 thửa (quy mô Việt Yên).
  Quy chủ ~2.005 dòng (cỡ S 64), 5 thửa ngoài danh sách phân loại, 8 tên xứ đồng/tờ.

## Kết quả

Cỡ L (15.650 thửa): dựng chỉ mục tên chủ 130,9 ms; dựng chỉ mục xứ đồng 14,5 ms; dấu vân tay danh sách tờ 0,35 ms;
lạnh sau sửa một tên quy chủ (dựng lại chỉ mục + lượt tìm đầu) 141,2 ms; gõ phím 20 người × 5 lần trong tiến trình
687 ms tường (GIL, không HTTP).

| Truy vấn | Lạnh | Trung vị ấm | p95 ấm | Tổng khớp | Byte thân |
|----------|-----:|------------:|-------:|----------:|----------:|
| `a` | 11,15 | 11,01 | 12,90 | 10.281 | 38.944 |
| `nguyen` | 7,84 | 7,52 | 8,76 | 1.582 | 36.779 |
| `nguyen van` | 7,72 | 7,52 | 7,92 | 253 | 36.970 |
| `nguyen van an` | 7,52 | 7,95 | 8,61 | 253 | 36.970 |
| `hoang thi yen` | 7,70 | 7,30 | 7,65 | 27 | 5.013 |
| `khong co ai nay` | 7,04 | 7,02 | 7,40 | 0 | 36 |
| `dong cua` | 7,51 | 7,40 | 7,97 | 0 (xứ đồng khớp) | 3.075 |
| `đồng cửa` | 7,35 | 9,41 | 12,66 | 0 (xứ đồng khớp) | 3.075 |
| (rỗng) | 0,14 | 0,05 | 0,09 | 0 | 36 |

Cỡ M (30.000 thửa): dựng chỉ mục 350,3 ms; lạnh sau sửa 281,2 ms; gõ phím 20×5 1.265 ms; trung vị ấm các truy vấn
không rỗng 11,6–16,2 ms. Cỡ S (300 thửa): mọi truy vấn trung vị ấm ≤ 0,75 ms.

## Đọc số

- Quét tuyến tính toàn bộ chỉ mục là chi phí ấm chính trong tiến trình: truy vấn không khớp hẳn (`khong co ai nay`)
  vẫn ~7,0 ms ở cỡ L — gần bằng truy vấn khớp nhiều, vì luôn quét hết 15.650 dòng rồi mới cắt 200. Đây là giả thuyết 3
  của #1340, đã kiểm chứng bằng số trong bộ nhớ.
- Dấu vân tay danh sách tờ không đáng kể (0,35 ms, giả thuyết 2 phần băm). Dựng lại chỉ mục sau sửa ~131–141 ms ở cỡ L
  (giả thuyết 4) — chỉ lượt đầu sau mỗi lần sửa quy chủ chịu, các lượt ấm sau không.
- Số SQL mỗi lượt gõ (giả thuyết 1) đã đếm bằng phiên giả chạy qua mã thật (`dem_sql_tim_chu` trong file đo, khóa
  bằng test `test_do_tim_chu_dem_sql_khoa`, 23/12/2026): **ấm admin 7 câu, ấm người thường 8 câu** (xác thực phiên
  1 + GET địa bàn 1 + quyền địa bàn 0/1 + `_moc` 3 + `cac_bo` 2); lạnh dữ liệu ghép (nhớ bị đuổi/mốc đổi) 6 câu
  (`_moc` 3 + đọc `phan_loai_thua`/`quy_chu_thua`/`quy_chu_sua` 3); lạnh xứ đồng đọc `doc_to` từng tờ của bộ, mỗi
  tờ chưa nhớ 1 SQL (nhớ tờ giữ 60 tờ). Đây là **số câu lệnh**, chưa phải thời gian SQL.
- Chưa đo được: thời gian SQL/HTTP đầu-cuối, áp lực đuổi nhớ đệm 4 mục (giả thuyết 5), bộ nhớ cửa Rust, byte
  Python ↔ Rust — cần lượt HTTP trên máy có CSDL thử `banin_thu` + bản release `banin-may-chu` như lệnh ở đầu file
  (VM đo 23/12/2026 không có PostgreSQL lẫn cargo nên phần HTTP tự bỏ qua với lý do rõ). Mục tiêu p95 ấm của
  #1340 chỉ chốt sau baseline đầu-cuối đó.
