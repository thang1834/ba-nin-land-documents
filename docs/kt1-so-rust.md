# KT-1 — chuẩn bị lượt so Rust có kiểm soát (#1073)

Trạng thái khi viết (17/12/2026): bộ đếm bền `kt1_so_ngay` (migration sqlx `0010`) đã có trong mã trên `main` nhưng **chưa deploy** lên máy chủ thật, chưa chạy migration ở đó, chưa có lượt so thật nào cho tuyến đọc, và Walter chưa chốt traffic so có kiểm soát. Tài liệu này chỉ là kế hoạch khô (dry-run) để khi đủ hai cổng đó thì chạy ngay, không tự bật tuyến Rust nào.

Điều kiện một tuyến đọc được chuyển sang `rust` (từng tuyến, Walter chốt): chuỗi ngày sạch sau ngày lệch/5xx gần nhất có **≥ 20 lượt so khớp, trải ≥ 3 ngày, 0 lệch, 0 lỗi 5xx** (5xx tính cả phía Python lẫn phía Rust). Tuyến ứng viên hiện tại: `GET /api/v1/suc-khoe` (chỉ tính nguồn `kiem_soat` — hàng `that` là health-check của Caddy) và `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`. Tuyến "A1" chưa xác định đường dẫn đích danh nên chưa đưa vào danh sách cho phép của `scripts/kt1_so.py`.

## Trước khi chạy (cổng bắt buộc)

1. Bản chứa migration `0010` đã deploy theo cổng thường (Kiểm tổng + Walter chốt deploy) và migration đã chạy trên máy chủ thật; cửa vẫn `so *` + 3 tuyến ghi đã bật 12/12/2026, không thêm dòng `rust` nào trong lúc so.
2. Walter chốt traffic so có kiểm soát (#1073). Chưa chốt thì chỉ chạy dry-run in kế hoạch, không `--chay`.
3. Phiên đăng nhập có quyền xem địa bàn đích cho tuyến `cau-hinh`: cookie đặt vào biến môi trường `BANIN_KT1_COOKIE` của phiên chạy, không ghi vào tệp, không in ra báo cáo.

## Lịch lượt so đề xuất

Trần cứng của kịch bản: tối đa 10 yêu cầu mỗi lần chạy (tổng cả hai tuyến), cách nhau ≥ 2 giây, dừng ngay khi gặp mã khác 200 hoặc mất mạng. Với `--so-lan 5` và một địa bàn, mỗi lần chạy cho mỗi tuyến 5 lượt; chạy **1 lần/ngày trong 4 ngày liên tiếp** (giờ Việt Nam) là đủ 20 lượt/tuyến trải 4 ngày. Ngày nào có lệch/5xx thì chuỗi sạch tính lại từ sau ngày đó — kéo dài lịch tương ứng, không dồn lượt để bù trong một ngày.

Dry-run (không gọi mạng, chạy được ngay):

```bash
python3 scripts/kt1_so.py --tao-luot --goc https://banin.id.vn --dia-ban 9 --so-lan 5
```

Chạy thật (chỉ sau khi Walter chốt; thay `9` bằng ID địa bàn đích):

```bash
BANIN_KT1_CHOT=1 BANIN_KT1_COOKIE='<cookie phiên>' \
  python3 scripts/kt1_so.py --tao-luot --chay --goc https://banin.id.vn --dia-ban 9 --so-lan 5
```

Mỗi yêu cầu mang header `X-Banin-KT1: so-co-kiem-soat` để cửa ghi nguồn `kiem_soat` vào `kt1_so_ngay`. Mã khác 200 (kể cả 503) hoặc mất mạng: kịch bản dừng ngay và trả mã thoát khác 0 — ghi lại mã đó vào báo cáo ngày, không chạy lại dồn dập; chờ phiên đưa lên xem nhật ký cửa trước.

## Đọc kết quả mỗi ngày (chỉ đọc)

Xuất bộ đếm từ máy chủ rồi kết luận gate cùng nhật ký cửa:

```bash
sudo -u postgres psql banin -c "COPY (SELECT tuyen, ngay, nguon, so_khop, so_lech, so_5xx FROM kt1_so_ngay ORDER BY tuyen, ngay, nguon) TO STDOUT WITH CSV HEADER" > kt1.csv
sudo journalctl -u banin-cua --no-pager -o short-iso > cua.log
python3 scripts/kt1_so.py --nhat-ky cua.log --kt1-csv kt1.csv
```

Báo cáo phải nêu: mỗi tuyến ứng viên đang ở bao nhiêu lượt/ngày sạch (tuyến chưa có hàng đếm hiện rõ `0/20`), mẫu lệch nếu có, và kết luận `ĐẠT gate đếm` hay `CHƯA ĐỦ`. `ĐẠT gate đếm` chưa phải lệnh bật: vẫn cần Walter chốt trước khi thêm dòng `rust <tuyến>` vào `/etc/banin/cua_tuyen.txt`, và lùi bằng cách bỏ dòng đó hoặc `banin-van-hanh rust tat cua`.

## Việc còn chờ Walter

- Chốt deploy bản chứa migration `0010` (sau Kiểm tổng) — chưa deploy thì bộ đếm không có số thật.
- Chốt traffic so có kiểm soát và địa bàn đích cho tuyến `cau-hinh`.
- Xác định tuyến "A1" là đường dẫn nào nếu muốn đưa vào đợt so này.
- Sau khi một tuyến đạt gate: chốt bật `rust` từng tuyến.
