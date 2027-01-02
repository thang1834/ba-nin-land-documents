# KT-1 — chuẩn bị lượt so Rust có kiểm soát (#1073)

Trạng thái cập nhật 01/01/2027: bộ đếm bền `kt1_so_ngay` (migration sqlx `0010`) và cách so nội dung cho bốn tuyến đọc còn giữ `so` — `GET /api/v1/quan-tri/so-do`, `GET /api/v1/quan-tri/truy-van-cham`, `GET /api/v1/suc-khoe` và `GET /api/v1/su-kien` (SSE) — đã có trong mã và đã deploy production ở bản `2271d178` (13:39 01/01/2027). Bốn tuyến này vẫn giữ `so` trên máy chủ thật: **chưa tuyến nào trong bốn tuyến được bật `rust`, và lát tài liệu này không đổi `cua_tuyen.txt` trên VPS**. Các lát siết kiểm hình dạng CSV đọc gate ở `scripts/kt1_so.py` (31/12/2026–01/01/2027, #1073) chạy ở máy vận hành khi đọc kết quả nên không cần deploy máy chủ. Tài liệu này vẫn là kế hoạch khô (dry-run): traffic so có kiểm soát chưa chạy, chờ Walter chốt ở mục cuối để tích bằng chứng khớp.

Điều kiện một tuyến đọc được chuyển sang `rust` (từng tuyến, Walter chốt): chuỗi ngày sạch sau ngày lệch/5xx gần nhất có **≥ 20 lượt so khớp, trải ≥ 3 ngày, 0 lệch, 0 lỗi 5xx** (5xx tính cả phía Python lẫn phía Rust). Tuyến ứng viên trong kế hoạch lượt kiểm soát: bốn tuyến trên (riêng `suc-khoe` chỉ tính nguồn `kiem_soat` — hàng `that` là health-check của Caddy) và `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`. Tuyến "A1" chưa xác định đường dẫn đích danh nên chưa đưa vào danh sách cho phép của `scripts/kt1_so.py`.

## Bốn tuyến còn giữ `so` so nội dung thế nào

Ở chế độ `so` người dùng luôn nhận trả lời của Python; bản Rust chạy kèm chỉ đọc, lệch ở lần song song thì chạy lại sau khi Python xong, cả hai lần lệch mới ghi nhật ký + đếm lệch (`rust/crates/may_chu/src/so.rs`). Chuẩn hoá dưới đây chỉ áp khi cả hai bản cùng 200 — lỗi 401/403/422/5xx vẫn so nguyên văn, và nhật ký chỉ ghi đường dẫn chỗ lệch, không ghi giá trị.

| Tuyến | Cách so nội dung | Vì sao không so nguyên văn |
|---|---|---|
| `GET /api/v1/quan-tri/so-do` | Hình dạng đủ 6 khóa/kiểu/số không âm của mọi khối + `yeu_cau.nguong_cham_ms` phải bằng nhau | Số đo theo tiến trình (giờ khởi động, số đếm theo tuyến, bể kết nối/cổng) của hai bản không bao giờ bằng nhau; `viec` là số sống từ CSDL chung, luồng nền đổi giữa hai lượt gọi |
| `GET /api/v1/quan-tri/truy-van-cham` | `bat`/`ly_do` nguyên văn, tập câu đã rút gọn (không kể thứ tự), hình dạng từng dòng, số dòng ≤ `gioi_han`, từng bản tự sắp xếp giảm dần theo cột `xep` | Số `pg_stat_statements` trôi giữa hai lượt gọi (chính lượt gọi trước đã ghi thêm vào bảng thống kê); tập câu khác nhau vẫn là lệch |
| `GET /api/v1/suc-khoe` | Nguyên văn (mã + thân JSON) | Thân ổn định; lúc Python khởi động lại, Python 502/Rust 200 đếm là lệch + 5xx ở nguồn của lượt đó — hàng `that` (health-check Caddy) không tính vào gate, chỉ hàng `kiem_soat` tính |
| `GET /api/v1/su-kien` (SSE) | Chỉ `mot_lan=1\|true`: chạy kèm bản Rust (chỉ đọc, không ghi lần dùng cuối của phiên), so từng byte luồng đóng ngay. Luồng mở: Python trả lời, không chạy kèm, không đếm | Luồng mở không có điểm kết thúc để so và giữ thêm một kết nối; bằng chứng lấy từ lượt `mot_lan` có kiểm soát, nội dung sự kiện thật đã so từng byte ở test cửa Rust |

Kiểm chứng trong repo: test đơn vị `so.rs`/`su_kien.rs` (chuẩn hoá + mặt còn lại: sai dạng/ngưỡng khác/tập câu khác vẫn lệch), `tests/may_chu_trung_tam/test_kt1_so_bon_tuyen.py` (cửa `so *`: Python trả lời, `kt1_so_ngay` tăng khớp `kiem_soat` cho cả bốn tuyến, không lệch/5xx; luồng SSE mở không đếm; lượt `su-kien` ở đó dùng thân rỗng `tu=999999999`), `tests/may_chu_trung_tam/test_kt1_so_su_kien_noi_dung.py` (chế độ `so` với sự kiện tổng hợp có nội dung: chung/địa bàn có quyền/không quyền, `du_lieu` JSONB viết lạ, 450 sự kiện qua trang 200, con trỏ `tu`/`Last-Event-ID`, lỗi mở luồng 401/403 — đếm khớp `kiem_soat`, 0 lệch/5xx), cùng các test parity sẵn có `test_cua_rust_so_do.py`, `test_cua_rust_nhom_d.py` (truy-van-cham), `test_cua_rust_suc_khoe.py`, `test_cua_rust_su_kien.py`.

## Trước khi chạy (cổng bắt buộc)

1. Bản chứa cách so nội dung bốn tuyến đã deploy production (`2271d178`, 13:39 01/01/2027) — cổng này đã thỏa; cửa vẫn giữ bốn tuyến ở `so`, không thêm dòng `rust` nào trong lúc so.
2. Walter chốt traffic so có kiểm soát (#1073). Chưa chốt thì chỉ chạy dry-run in kế hoạch, không `--chay`.
3. Phiên đăng nhập quản trị viên (so-do/truy-van-cham chỉ quản trị viên; cau-hinh cần quyền xem địa bàn đích): cookie đặt vào biến môi trường `BANIN_KT1_COOKIE` của phiên chạy, không ghi vào tệp, không in ra báo cáo.

## Lịch lượt so đề xuất

Trần cứng của kịch bản: tối đa 10 yêu cầu mỗi lần chạy (tổng mọi tuyến), cách nhau ≥ 2 giây, dừng ngay khi gặp mã khác 200 hoặc mất mạng. Kế hoạch mặc định gồm 5 tuyến (bốn tuyến KT-1 + cau-hinh khi có `--dia-ban`) × `--so-lan 2` = 10 yêu cầu; chạy **1 lần/ngày trong 10 ngày liên tiếp** (giờ Việt Nam) là đủ 20 lượt/tuyến trải 10 ngày — hoặc bỏ `--dia-ban` (4 tuyến × 2 = 8 yêu cầu) nếu chỉ so bốn tuyến còn giữ `so`. Ngày nào có lệch/5xx thì chuỗi sạch tính lại từ sau ngày đó — kéo dài lịch tương ứng, không dồn lượt để bù trong một ngày. Lượt `su-kien` trong kế hoạch dùng `tu=999999999&mot_lan=1` (thân rỗng ổn định, đóng ngay); lượt `truy-van-cham` dùng `gioi_han=3`.

Dry-run (không gọi mạng, chạy được ngay):

```bash
python3 scripts/kt1_so.py --tao-luot --goc https://banin.id.vn --dia-ban 9
```

Chạy thật (chỉ sau khi Walter chốt; thay `9` bằng ID địa bàn đích):

```bash
BANIN_KT1_CHOT=1 BANIN_KT1_COOKIE='<cookie phiên quản trị viên>' \
  python3 scripts/kt1_so.py --tao-luot --chay --goc https://banin.id.vn --dia-ban 9
```

Mỗi yêu cầu mang header `X-Banin-KT1: so-co-kiem-soat` để cửa ghi nguồn `kiem_soat` vào `kt1_so_ngay`. Mã khác 200 (kể cả 503) hoặc mất mạng: kịch bản dừng ngay và trả mã thoát khác 0 — ghi lại mã đó vào báo cáo ngày, không chạy lại dồn dập; chờ phiên đưa lên xem nhật ký cửa trước.

## Đọc kết quả mỗi ngày (chỉ đọc)

Xuất bộ đếm từ máy chủ rồi kết luận gate cùng nhật ký cửa:

```bash
sudo -u postgres psql banin -c "COPY (SELECT tuyen, ngay, nguon, so_khop, so_lech, so_5xx FROM kt1_so_ngay ORDER BY tuyen, ngay, nguon) TO STDOUT WITH CSV HEADER" > kt1.csv
sudo journalctl -u banin-cua --no-pager -o short-iso > cua.log
python3 scripts/kt1_so.py --nhat-ky cua.log --kt1-csv kt1.csv
# Checking đọc máy: cùng kết luận gate dạng JSON (đủ 5 tuyến ứng viên, tuyến chưa có hàng đếm hiện 0)
python3 scripts/kt1_so.py --kt1-csv kt1.csv --json
```

Ô đếm trống/thiếu cột trong CSV bị từ chối (mã thoát 2, 31/12/2026 #1073): ô trống không phải 0 — hàng xuất cụt cột `so_lech`/`so_5xx` mà tính 0 thì gate trông sạch giả. Hàng trùng khóa chính `(tuyen, ngay, nguon)` của `kt1_so_ngay` cũng bị từ chối cùng mã 2: một lần xuất đúng không thể có hai hàng cùng khóa, nên trùng là xuất/gộp hai lượt chồng nhau — cộng dồn sẽ thổi phồng `so_khop` (12 lượt xuất trùng thành 24, gate ĐẠT giả); hai nguồn `that` + `kiem_soat` cùng ngày vẫn gộp bình thường. Cột `ngay` chỉ nhận dạng chuẩn `YYYY-MM-DD` đúng dạng Postgres xuất (01/01/2027 #1073): dạng rút gọn/tuần ISO (`20261217`, `2026-W51-4`) của cùng một ngày bị từ chối cùng mã 2, vì ba dạng viết của một ngày thành ba khóa khác nhau — né kiểm trùng khóa và đếm một ngày thành ba ngày sạch, gate ĐẠT giả. Ngày ở tương lai so với hôm nay giờ Việt Nam cũng bị từ chối cùng mã 2 (01/01/2027 #1073): ba hàng `2099-01-01`/`02`/`03` với 7+7+6 lượt khớp sẽ thành ba ngày sạch và gate ĐẠT giả mà chưa có lượt so thật nào; ngày đúng hôm nay vẫn nhận, kể cả hàng nguồn `that` của `suc-khoe` bị bỏ khỏi gate mà ở tương lai cũng từ chối cả CSV. Tiêu đề trùng cột cũng bị từ chối cùng mã 2 (01/01/2027 #1073): bộ đọc CSV giữ giá trị cột sau cùng, nên tiêu đề `...,so_lech,so_5xx,so_lech` với hàng `...,7,5,0,0` giấu 5 lượt lệch thành 0 (cột `so_khop` trùng cũng thổi số lượt khớp) — ba ngày như vậy là gate ĐẠT giả; khác nhau chỉ ở khoảng trắng quanh tên cột vẫn tính là trùng, cột không tên do phẩy thừa ở tiêu đề và hàng thừa cột so với tiêu đề (phần thừa bị bỏ lặng lẽ) cũng từ chối cả CSV, kể cả hàng nguồn `that` của `suc-khoe`. Kiểm hình dạng này áp cả CSV `--so-do-csv` đối chiếu, và CSV đối chiếu còn từ chối cùng mã 2 hàng trùng tuyến (hàng sau không ghi đè lặng lẽ số yêu cầu của hàng trước, dù số sau nhỏ hơn hay lớn hơn), hàng có số đếm mà trống `tuyen`, và tiêu đề thiếu cột bắt buộc `tuyen`/`so_yeu_cau` thay vì trả dict rỗng trông như chưa có yêu cầu nào (01/01/2027 #1073); hàng trống thật cuối tệp vẫn bỏ qua. Cột `loi_5xx` của CSV đối chiếu tuy tùy chọn nhưng đã có trong tiêu đề thì ô của nó cũng bị kiểm cùng mã 2 (02/01/2027 #1073): báo cáo chỉ in số yêu cầu nên ô `loi_5xx` hỏng (`bay`, `-1`, trống/cụt cột) hay lớn hơn `so_yeu_cau` (lỗi 5xx là tập con của yêu cầu cửa đếm) mà bị nuốt lặng lẽ thì CSV đã hỏng vẫn đối chiếu như lành; `loi_5xx` bằng đúng `so_yeu_cau` và CSV không có cột `loi_5xx` vẫn nhận như cũ. Cột lạ có tên ngoài khuôn xuất cũng bị từ chối cùng mã 2 (02/01/2027 #1073): giá trị dưới cột lạ bị bỏ lặng lẽ như cột không tên — CSV gate thêm cột `so_lech_that` chứa 5 lượt lệch/ngày mà `so_lech` bằng 0 trước đây vẫn ĐẠT gate từ phần còn lại, CSV đối chiếu thêm `loi_4xx` cũng biến mất không dấu vết; khuôn gate đúng sáu cột ở lệnh COPY trên, khuôn đối chiếu `tuyen,so_yeu_cau[,loi_5xx]`, thứ tự cột vẫn tự do và `loi_5xx` vẫn tùy chọn. Tên tuyến không phải dạng chuẩn của cửa cũng bị từ chối cùng mã 2 ở cả hai CSV (02/01/2027 #1073): `<PHƯƠNG THỨC> <mẫu đường dẫn>` đúng một dấu cách, mẫu chữ thường bắt đầu bằng `/`, không truy vấn/`//`/`/` ở cuối — trước đây hàng `that` của `get /api/v1/suc-khoe` né nhánh bỏ health-check nên tính vào gate (7+7+6 lượt/3 ngày là ĐẠT giả), hàng lệch dưới `GET  /api/v1/quan-tri/so-do` tách khỏi chuỗi sạch của tên chuẩn, và CSV đối chiếu né kiểm trùng tuyến bằng cách viết khác; kịch bản không tự chuẩn hóa tên để đoán ý người xuất. Riêng CSV đối chiếu vẫn nhận tên thật của cửa cho phương thức lạ/yêu cầu không khớp tuyến (`KHAC <mẫu>`, `<PHƯƠNG THỨC> ?`, `?`), còn CSV gate thì không. Kiểm tên tuyến theo ngữ pháp khúc (02/01/2027 #1073): khúc tĩnh chỉ chữ thường/số nối gạch nối đơn, tham số chiếm trọn một khúc (`{id}`, `{id_}`, `{sha256}`, `{duong:path}`) — biến thể gần-chuẩn `so-do.`/`so-do-`/`so_do`/`}{`/`{ID}` trước đây lọt qua kiểm tập ký tự và tách hàng lệch khỏi chuỗi sạch của tên chuẩn, nay bị từ chối cùng mã 2 ở cả hai CSV; khúc wildcard cuối `{*}` của tuyến tệp web (`GET /lam-viec/{*}`) là tên thật cửa ghi vào `so_do_tuyen` nên CSV đối chiếu nhận lại thay vì từ chối cả tệp xuất đúng. Ô đếm vượt trần `bigint` của Postgres (9223372036854775807 — mọi cột đếm của `kt1_so_ngay` migration `0010` và `so_do_tuyen` migration `0007`) cũng bị từ chối cùng mã 2 ở cả hai CSV (02/01/2027 #1073): bản xuất thật không thể chứa số như vậy, một ô `so_khop` vượt trần đủ thổi gate ĐẠT từ CSV gộp sai nguồn và chuỗi chữ số rất dài trước đây làm `int()` ném lỗi trần của Python; đúng trần `bigint` vẫn nhận. Lỗi cấu trúc CSV của bộ đọc (trường dài quá giới hạn 128 KiB ở tiêu đề hay hàng đếm) cũng thành từ chối mã 2 thay vì traceback `csv.Error`. Tệp đầu vào không đọc được cũng mã 2 kèm đường dẫn, `--dia-ban` phải ≥ 1.

Thêm `--so-do-csv <file>` (CSV xuất từ bảng `so_do_tuyen`: tuyen,so_yeu_cau,loi_5xx) để đối chiếu số yêu cầu từ lần cửa khởi động gần nhất — đó không phải số lượt so khớp, chỉ để kiểm chéo.

Báo cáo phải nêu: mỗi tuyến ứng viên đang ở bao nhiêu lượt/ngày sạch (tuyến chưa có hàng đếm hiện rõ `0/20`), mẫu lệch nếu có, và kết luận `ĐẠT gate đếm` hay `CHƯA ĐỦ`. `ĐẠT gate đếm` chưa phải lệnh bật: vẫn cần Walter chốt trước khi thêm dòng `rust <tuyến>` vào `/etc/banin/cua_tuyen.txt`, và lùi bằng cách bỏ dòng đó hoặc `banin-van-hanh rust tat cua`.

## Việc còn chờ Walter

- Chốt traffic so có kiểm soát (#1073) — bản chứa cách so nội dung bốn tuyến đã deploy production `2271d178` (13:39 01/01/2027) nên không còn chờ deploy; chưa chốt traffic thì bộ đếm trên máy chủ thật chưa tích số của cách so mới. Kèm theo: phiên quản trị viên dùng cho lượt so và địa bàn đích cho tuyến `cau-hinh`.
- Xác định tuyến "A1" là đường dẫn nào nếu muốn đưa vào đợt so này.
- Sau khi một tuyến đạt gate: chốt bật `rust` từng tuyến (riêng `suc-khoe` và `su-kien` là quyết định riêng: suc-khoe là đường tự kiểm của `cap_nhat.sh`/Caddy, su-kien là luồng SSE đang mở của mọi app).
