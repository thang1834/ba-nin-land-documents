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
- Chưa đo được: thời gian SQL/HTTP đầu-cuối, bộ nhớ cửa Rust, byte Python ↔ Rust — cần lượt HTTP trên máy có
  CSDL thử `banin_thu` + bản release `banin-may-chu` như lệnh ở đầu file (VM đo 23/12/2026 không có PostgreSQL
  lẫn cargo nên phần HTTP tự bỏ qua với lý do rõ). Mục tiêu p95 ấm của #1340 chỉ chốt sau baseline đầu-cuối đó.
  Áp lực đuổi nhớ đệm 4 mục (giả thuyết 5) đã đếm bằng harness phiên giả 25/12/2026 — mục cuối file.

## Tối ưu chỉ mục từ + gộp `_moc` (#1221/#1235, 25/12/2026)

Hai thay đổi không đổi hợp đồng API/thân trả lời, Python và Rust gương nhau:

- **Chỉ mục từ** cho tên chủ + xứ đồng (`_chi_muc_tu` / `chi_muc_tu`): từ truy vấn không chứa khoảng trắng nên nó là
  chuỗi con của một tên bỏ dấu khi và chỉ khi là chuỗi con của một *từ riêng* trong tên đó — mỗi lượt gõ chỉ quét từ
  riêng rồi giao danh sách vị trí, thay vì quét tuyến tính 15.650 tên + 2.504 tên xứ đồng. Từ riêng quá nhiều so với
  số mục (> max(1.024, số mục/2), tên tự do gần như không lặp) thì không dựng chỉ mục từ, quét thẳng như trước.
  Khóa xếp tờ của xứ đồng tính sẵn lúc dựng chỉ mục. Kết quả khóa bằng test đối chiếu đường quét gốc
  (`BD.tim_theo_chu`/`BD.tim_xu_dong`, Rust `tim_theo_chu`/`tim_xu_dong`) gồm tên lặp từ, truy vấn lặp từ, khớp một
  phần từ, tên rỗng và đường fallback.
- **`_moc` Python gộp 3 câu SQL thành 1** (ba truy vấn con tổng hợp, như `moc` của cửa Rust; hình dạng mốc giữ
  nguyên): mọi lượt đọc bản đồ qua `du_lieu`/`dien_thoai` bớt hai vòng hỏi CSDL. Đếm SQL/lượt gõ tim-chu sau tối ưu
  (phiên giả, khóa `test_do_tim_chu_dem_sql_khoa`): **ấm admin 5 câu, ấm người thường 6 câu** (trước 7/8), lạnh dữ
  liệu ghép **4 câu** (trước 6), lạnh xứ đồng vẫn `doc_to` từng tờ chưa nhớ.

Đo lại cỡ L cùng VM/phiên đo, cùng lệnh ở đầu file (`BANIN_DO_CO=L BANIN_DO_LAN=10`), trước → sau trong cùng một
phiên (số tuyệt đối trôi theo tải VM, so tương đối trong phiên mới có nghĩa; tổng khớp/byte thân không đổi):

| Truy vấn | Trung vị ấm trước (ms) | Trung vị ấm sau (ms) |
|----------|------------------------:|----------------------:|
| `a` | 13,31 | 8,66 |
| `nguyen` | 7,78 | 1,53 |
| `nguyen van` | 7,70 | 1,50 |
| `nguyen van an` | 9,61 | 2,11 |
| `hoang thi yen` | 7,21 | 1,21 |
| `khong co ai nay` | 7,08 | 0,06 |
| `dong cua` | 7,53 | 0,51 |
| `đồng cửa` | 7,83 | 0,51 |
| (rỗng) | 0,05 | 0,05 |

Gõ phím 20 người × 5 trong tiến trình: 666 → 314 ms tường. Đánh đổi: dựng chỉ mục tên chủ 235,6 → 253,5 ms và xứ
đồng 13,8 → 18,1 ms (một lần theo mốc dữ liệu ghép / dấu vân tay tờ, lạnh sau sửa 246,7 → 266,9 ms); truy vấn `a`
vẫn đắt nhất vì khớp 10.281 thửa + đóng gói thân 38.944 byte. Lưu ý dữ liệu tổng hợp chỉ có 35 từ riêng trong tên
chủ — tên thật nhiều từ riêng hơn nên mức giảm thực tế nhỏ hơn bảng này, nhưng vẫn quét từ riêng (vài trăm–vài
nghìn) thay vì 15.650 tên; phần HTTP/SQL đầu-cuối vẫn chưa đo như mục trên.

## Đuổi nhớ đệm tim-chu (giả thuyết 5, 25/12/2026)

Ba nhớ trên đường tim-chu — dữ liệu ghép `_NHO_DL`, chỉ mục tên chủ `_NHO_TIM`, chỉ mục xứ đồng `_NHO_XD` (Rust:
`dl`/`tim`/`xd` trong `du_lieu.rs`) — đều giữ `NHO_DL_TOI_DA = 4` mục LRU, khóa theo địa bàn (+ TDP / mốc dữ liệu
ghép / dấu vân tay danh sách tờ), **không TTL**: dữ liệu/bản vẽ đổi thì mốc/dấu đổi nên khóa cũ không bao giờ được
đọc lại, chỉ chiếm chỗ tới khi bị đuổi. Harness `dem_duoi_nho` trong file đo chạy mã thật `BDT.tim_chu` qua phiên
giả (mỗi địa bàn giả 1 bộ 3 tờ) và đếm xác định mỗi lượt: SQL (ấm 3 = `_moc` 1 + `cac_bo` 2; lạnh dữ liệu ghép
6), `doc_to` (lạnh xứ đồng 3 tờ), lạnh chỉ mục tên chủ. Khóa bằng `test_tim_chu_duoi_nho_dem_khoa` +
`test_du_lieu_nho_lru_khong_duoi_dia_ban_nong`; không khóa thời gian (VM dùng chung nhiễu — phiên đo 25/12 dựng
chỉ mục cỡ L 470 ms so với 253 ms phiên 25/12 trước đó cùng VM).

| Kịch bản | Lượt | SQL | doc_to | Lạnh DL/TIM/XD | Ấm hẳn |
|----------|-----:|----:|-------:|---------------:|-------:|
| Vòng tròn 4 địa bàn × 3 vòng | 12 | 48 | 12 | 4/4/4 | 8 |
| Vòng tròn 5 địa bàn × 3 vòng | 15 | 90 | 45 | 15/15/15 | 0 |
| Vòng tròn 8 địa bàn × 3 vòng | 24 | 144 | 72 | 24/24/24 | 0 |
| Địa bàn nóng 1 xen kẽ 2–5 | 15 | 72 | 27 | 9/9/9 | 6 |
| 4 địa bàn ấm, địa bàn 1 sửa 4 lần, gọi lại địa bàn 2 | 9 | 51 | 12 | 8/9/4 | 0 |

Đọc số:

- **Đúng 4 địa bàn đang gõ là trần ấm**: từ vòng hai mọi lượt ấm hẳn. **5 địa bàn vòng tròn trở lên thì không
  lượt nào ấm** (LRU vòng lớn hơn sức chứa không trúng lần nào): mỗi lượt gõ trả lạnh cả ba nhớ — thêm 3 SQL đọc
  bảng, đọc lại mọi tờ của bộ cho xứ đồng (313 tờ ở quy mô Việt Yên, nhớ tờ chỉ giữ 60), dựng lại chỉ mục tên chủ
  (cỡ L ~253 ms dựng / ~267 ms lạnh sau sửa ở phiên đo mục trên). Đây là giá của sức chứa 4 khi nhiều xã gõ cùng
  lúc; tăng sức chứa là quyết định riêng (mỗi mục dữ liệu ghép một xã ~vài chục MB) — harness này là căn cứ đếm,
  chưa đổi sức chứa trong lát này.
- **Bug thật harness bắt được, đã sửa cùng lát**: `_NHO_DL` là nhớ duy nhất trong `ban_do.py` không
  `move_to_end` khi trúng (mọi nhớ khác + `lay_dl` của Rust đều làm mới LRU), nên địa bàn nóng nhất — cất đầu
  tiên — bị đuổi trước địa bàn nguội. Kịch bản địa bàn nóng trước sửa: lạnh dữ liệu ghép 11 lượt (chỉ mục/xứ đồng
  9), SQL 78, ấm hẳn 4; sau sửa 9/72/6, mọi lượt lặp của địa bàn nóng ấm hẳn. Kèm làm mới thứ tự khi cất
  `_NHO_TO`/`_NHO_TIM`/`_NHO_XD` (hai lượt cùng trượt một khóa: bản vừa dựng là mới nhất, như `cat` của Rust).
  Không đổi hợp đồng API/JSON, không đổi sức chứa/TTL (không có TTL).
- **Bản mốc cũ chiếm chỗ**: một địa bàn sửa quy chủ 4 lần liên tiếp để lại 4 bản chỉ mục theo mốc của riêng nó
  trong `_NHO_TIM`, đuổi sạch chỉ mục của 3 địa bàn còn lại — lượt gọi lại địa bàn 2 dựng lại chỉ mục dù dữ liệu
  ghép + xứ đồng còn ấm (SQL 3, không đọc tờ). Cùng họ ở Rust (`cat_tim` không tỉa bản mốc cũ cùng địa bàn).
  Tỉa bản cũ cùng địa bàn khi cất bản mới là lát riêng (sửa cả Python + Rust), chưa làm ở đây.
- Còn lại của #1340: baseline HTTP đầu-cuối Python ↔ Rust + thời gian SQL thật + bộ nhớ cửa Rust trên máy có
  CSDL thử `banin_thu` + bản release `banin-may-chu` (lệnh ở đầu file), rồi mới chốt mục tiêu p95 ấm. Không đo
  trên VPS production.
