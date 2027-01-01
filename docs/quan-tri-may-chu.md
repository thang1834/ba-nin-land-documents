# Quản trị máy chủ trung tâm thật

Việc thường ngày của người quản trị trên máy chủ trung tâm đang chạy thật (từ 15/11/2026): thêm người, cấp quyền địa bàn, thu hồi thiết bị, chặn app cũ, sao lưu và khôi phục, nhận báo khi máy có chuyện. Cách dựng máy và đưa bản mã lên: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9. Mã của phần này: `trung_tam/quan_tri.py` (lệnh quản trị), `trung_tam/trien_khai/van_hanh.py` + `cai_van_hanh.sh` (sao lưu, tự kiểm), `trung_tam/trien_khai/dang_nhap_drive.py` (cấp quyền Drive cho sao lưu).

**Đang có sự cố** (máy chủ chết, CSDL hỏng, token Drive chết, đĩa đầy, lộ phiên, lộ khóa ký, đưa bản lên hỏng, máy thợ treo): mở [so-tay-su-co.md](so-tay-su-co.md) — một trang, từng bước.

Mục lục

1. [Máy hiện có, cách vào](#1-máy-hiện-có-cách-vào)
2. [Người dùng, quyền, thiết bị](#2-người-dùng-quyền-thiết-bị)
3. [Sao lưu và khôi phục](#3-sao-lưu-và-khôi-phục)
4. [Theo dõi và báo](#4-theo-dõi-và-báo)
5. [Bảo mật của máy](#5-bảo-mật-của-máy)
6. [Trước khi đưa bản lên / khởi động lại](#6-trước-khi-đưa-bản-lên--khởi-động-lại)
7. [Phần Rust: bật / tắt / lùi](#7-phần-rust-bật--tắt--lùi)
8. [Việc nền ra khỏi API: đọc mã bìa, timer cho lịch nền](#8-việc-nền-ra-khỏi-api-đọc-mã-bìa-timer-cho-lịch-nền)

---

## 1. Máy hiện có, cách vào

| | |
|---|---|
| Máy | Oracle A1 `may-chu-thu`, Singapore, Ubuntu 24.04 ARM, 2 OCPU / 12 GB, đĩa 45 GB |
| Địa chỉ app dùng | `https://app.banin.id.vn` (tên miền riêng từ 16/11/2026, kiểm sống: `/api/v1/suc-khoe`); `https://129-221-140-229.sslip.io` vẫn chạy (Caddy nhận cả hai tên — dòng đầu Caddyfile `129-221-140-229.sslip.io, app.banin.id.vn {`). App Windows 0.6.1 trở lên tự chuyển máy đang dùng địa chỉ sslip.io sang tên mới, không phải đăng nhập lại. Bản web ở `https://banin.id.vn` (GĐ9). Cài lại máy chủ (`dua_len.py`, mục 9 [may-chu-trung-tam.md](may-chu-trung-tam.md)) phải đưa đủ MỌI tên đang phục vụ — `cai_dat.sh` ghi đè cả Caddyfile, tên bị sót là mất HTTPS ở tên đó: `--cai-dat app.banin.id.vn,banin.id.vn,129-221-140-229.sslip.io`. **Trước khi chạy** đọc dòng đầu Caddyfile thật trên máy chủ (`head -1 /etc/caddy/Caddyfile`) và đưa đúng các tên ở đó (thêm tên mới nếu có). Từ 28/11/2026 HSTS có `includeSubDomains`: trình duyệt đã vào `banin.id.vn` sẽ chỉ vào MỌI tên con của nó bằng HTTPS trong một năm — tên con nào của `banin.id.vn` (hiện có hay thêm sau) cũng phải có HTTPS hợp lệ, không thì trình duyệt không mở được |
| Vào máy | `ssh -i .secrets/oracle_vps ubuntu@129.221.140.229` từ máy quản trị (chỉ khóa; người dùng `ubuntu` có sudo) |
| Khóa API Oracle | `.secrets/oci/` của máy quản trị — giữ lại (người dùng chọn 15/11/2026) để đổi cỡ máy, mở cổng; script ở `.thu/oracle/` |
| Khóa ký bộ máy thợ | `.secrets/khoa_ky_tho.pem` của máy quản trị (VH-8, 29/11/2026 — `phat_hanh_tho.py --sinh-khoa-ky` sinh một lần; không vào git, chỉ tài khoản đó đọc được, sao một bản cất ngoại tuyến). Mất là máy thợ không nhận bộ nào nữa; xoay / lộ / mất khóa: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n *Chữ ký bộ* |

Mọi lệnh dưới chạy **trên máy chủ** (sau khi ssh vào) trừ khi ghi khác.

## 2. Người dùng, quyền, thiết bị

Không ai tự đăng ký được: Gmail phải được thêm trước. Đăng nhập trong app bằng Google; máy chủ kiểm ID token với client ID trong `TRUNG_TAM_GOOGLE_CLIENT_IDS` của `/etc/banin/trung_tam.env` (đang là client của `.secrets/google_client.json`, cùng client app Bá Nin dựng vào). Chi tiết cơ chế: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5b.

Lệnh `sudo banin-quan-tri …` (= `python -m trung_tam.quan_tri` với người dùng và cấu hình của dịch vụ). Mỗi thay đổi có một dòng nhật ký (người làm để trống — lệnh máy chủ) và có hiệu lực **ở yêu cầu kế tiếp** của app, không cần khởi động lại gì. Bản Rust của năm lệnh dưới (cùng câu in, mã thoát, cùng dòng CSDL; `nhap-*` vẫn bản Python) bật bằng `sudo banin-van-hanh rust bat quan-tri` (mục 7) — mặc định bản Python; vỏ `/usr/local/bin/banin-quan-tri` (`trung_tam/trien_khai/banin-quan-tri`, `cai_van_hanh.sh` chép lại mỗi lần đưa bản) đọc công tắc mỗi lần chạy; bản Rust hiện tại chưa có lệnh con `quan-tri` (bản cũ, `rust lui` về trước đó) thì vẫn bản Python.

| Việc | Lệnh |
|---|---|
| Thêm người (nhân viên) | `sudo banin-quan-tri them-nguoi --email ten@gmail.com [--ho-ten "Nguyễn Văn A"]` |
| Thêm quản trị viên | `sudo banin-quan-tri them-nguoi --email ten@gmail.com --vai admin` — admin làm được mọi địa bàn, đẩy dữ liệu, xem nhật ký |
| Cho nhân viên làm một xã | `sudo banin-quan-tri quyen --email ten@gmail.com --dia-ban bac_ninh/cam_ly --vai sua` (`xem`: chỉ xem) |
| Bỏ quyền một xã | `sudo banin-quan-tri quyen --email ten@gmail.com --dia-ban bac_ninh/cam_ly --vai bo` |
| Người nghỉ việc | `sudo banin-quan-tri khoa-nguoi --email ten@gmail.com` — mọi máy của người đó bị từ chối ngay. Mở lại: `them-nguoi` với đúng email. Không khóa được admin cuối cùng |
| Xem thiết bị | `sudo banin-quan-tri thiet-bi [--email ten@gmail.com] [--ca-da-thu-hoi]` — cột: số, Gmail, tên máy, loại, mã số bản app, lần dùng cuối |
| Mất máy / máy cũ | `sudo banin-quan-tri thu-hoi-thiet-bi <số>` — mọi phiên của máy đó hết hiệu lực ngay; luồng sự kiện đang mở nhận `het_phien` rồi đóng. Người đó đăng nhập lại trên máy mới là thiết bị mới |

**Khóa máy thợ** (thiết bị loại `tho`, từ 29/11/2026 — BM-6): hạn **90 ngày tính từ lần dùng cuối**, máy thợ đang chạy tự gia hạn (máy chủ đẩy hạn ra lại tối đa mỗi giờ một lần), không phải làm gì. Máy thợ tắt quá 90 ngày thì khóa hết hiệu lực — máy thợ báo phiên hết hạn / thiết bị bị thu hồi; cấp khóa mới trên máy đó (`python -X utf8 -m trung_tam.tho dang-ky --may-chu https://<máy chủ>` hoặc `banin-cai` với mã cài máy thợ — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n) rồi thu hồi thiết bị cũ ở dòng trên cho gọn danh sách. Khóa cấp trước 29/11/2026 (hạn 10 năm) được rút về 90 ngày khi nâng CSDL lên bản có migration `784e302166f0`, nên máy thợ đang tắt lúc nâng còn 90 ngày để bật lại. Xem hạn còn lại: `sudo -u postgres psql banin -c "SELECT t.id, t.ten, t.dung_cuoi_luc, p.het_han_luc FROM thiet_bi t JOIN phien_dang_nhap p ON p.thiet_bi_id = t.id WHERE t.loai = 'tho' AND t.thu_hoi_luc IS NULL AND p.ket_thuc_luc IS NULL ORDER BY p.het_han_luc"`. Khóa thợ chỉ tải được tệp kho của việc máy đó đang giữ.

Quản trị viên làm được các việc này ngay trong app Bá Nin, thẻ **Quản trị** (từ bản app 0.4.0 — [app-windows.md](app-windows.md) mục 5f), kể cả xem nhật ký; lệnh trên máy chủ vẫn dùng được khi chưa ai đăng nhập được app (tạo admin đầu tiên, mất hết máy quản trị).

**Ai thử đăng nhập mà không được** (23/11/2026): nhật ký có dòng `dang_nhap_hong` (Gmail khi Google đã xác minh, lý do, IP, loại máy) — xem ở nhật ký của app hoặc `sudo -u postgres psql banin -c "SELECT luc, email, sau FROM nhat_ky WHERE hanh_dong = 'dang_nhap_hong' ORDER BY id DESC LIMIT 50"`.

**Người làm "Máy quản trị"** (18/11/2026): đơn ĐKĐĐ lưu ở trang Nhập đơn trên máy quản trị rồi đẩy lên bằng `day_len` (sổ đơn trên máy không ghi Gmail) không thuộc tài khoản nào — mọi người cùng địa bàn thấy (từ 24/11/2026; trước đó chỉ quản trị viên), chỉ quản trị viên hủy được, ô *Người làm* của trang Nhập đơn trên bản web ghi *Máy quản trị*. Không cần thêm người nào cho các đơn đó ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5i).

**Chặn app bản cũ:** app gửi mã số bản ở header `X-BaNin-Ban` (0.2.0 → 200, 1.2.3 → 10203 — [app-windows.md](app-windows.md)). Muốn buộc mọi máy lên bản mới: thêm / sửa dòng `TRUNG_TAM_BAN_TOI_THIEU=<mã số>` trong `/etc/banin/trung_tam.env` rồi `sudo systemctl restart banin-api` (xem mục 6 trước). App cũ hơn nhận 426 "App đã cũ — cập nhật bản mới rồi mở lại" (dải cập nhật vẫn hiện, app tự lên bản mới được). Chỉ chặn yêu cầu có gửi mã bản: lệnh `day_len`, máy thợ, Bá Nin Quét trên điện thoại không gửi nên không bị chặn. Đang để `200` (từ 16/11/2026, sau khi app 0.2.0 trở lên có tự cập nhật). Lần đặt thử 15/11/2026 với bản máy chủ cũ hơn đã chặn cả các yêu cầu không gửi mã bản; đã sửa ở máy chủ, nên yêu cầu không có header không còn bị chặn.

## 3. Sao lưu và khôi phục

**Nơi giữ:** Drive của **tài khoản kho** (người dùng chọn 15/11/2026; tài khoản có 5,5 TB), **thư mục hệ thống** ở gốc My Drive — tên **Bá Nin — sao lưu máy chủ**, sau lệnh `doi-ten-he-thong` (dưới) là **Bá Nin — hệ thống (không sửa)** — với hai thư mục con `csdl` và `kho_tep`. Máy chủ nhận ra thư mục hệ thống bằng thuộc tính `banin_sao_luu`, không theo tên: tên cũ, tên mới hay người dùng tự đổi đều dùng đúng thư mục đó, không tạo cái thứ hai; có **hai** thư mục hệ thống, hay `csdl` / `kho_tep` bị đổi tên, thì sao lưu và timer kho tệp dừng và báo, không chọn bừa ([loi-thuong-gap.md](loi-thuong-gap.md)). Máy chủ vào Drive bằng token phạm vi `drive.file`: chỉ thấy và sửa được file chính nó tạo, không đọc được phần còn lại của kho. Token ở `/etc/banin/sao_luu_drive.json` (root, 600) — không nằm trong bản sao lưu. Bản dump CSDL và gói cấu hình **mã hóa trước khi rời máy chủ** (từ 29/11/2026 — đoạn *Khóa mã hóa bản sao lưu* dưới). **Bản sao thứ hai** (bản dump + kho tệp, không dựa vào Drive): ổ của máy quản trị, kéo về mỗi đêm — đoạn *Bản sao thứ hai trên máy quản trị* dưới.

| Thứ | Cách | Giữ |
|---|---|---|
| CSDL `banin` | `pg_dump -Fc` **mỗi giờ** (người dùng chốt 18/11/2026) → mã hóa → `csdl/banin-<ngày>_<giờ>.dump.enc` (bản trước 29/11/2026: `.dump` thô, vẫn khôi phục được), so sha256 với bản Drive nhận | **mọi bản, không xóa** (người dùng chốt 29/11/2026, BM-13: "trên drive thì giữ alll" — trước đó chỉ giữ 48 bản gần nhất + bản cuối mỗi ngày trong 30 ngày, bản khác vào thùng rác Drive; dòng `SAO_LUU_GIU` còn trong `/etc/banin/van_hanh.env` cũ không còn tác dụng). Mỗi bản ~25 MB (18/11/2026) — khoảng 220 GB một năm trên 5,5 TB của tài khoản kho |
| Cấu hình | `csdl/he_thong-<ngày>_<giờ>.tar.gz.enc` (gói `.tar.gz` mã hóa cùng khóa — có chuỗi kết nối CSDL): `/etc/banin/trung_tam.env`, `rust.env`, `cua_tuyen.txt`, Caddyfile, file `BAN` của bản mã đang chạy, `/var/lib/banin/ban_app` (bộ cài app máy chủ phát). **Không** có `van_hanh.env`, token Drive, tệp khóa | như trên |
| Kho tệp (PDF hồ sơ, báo cáo) | **tăng dần**: tệp trên đĩa tên là sha256 nội dung, không bao giờ đổi — chỉ tải những tệp Drive chưa có (`kho_tep/<sha256>`); tệp trên Drive lệch nội dung thì tải lại. Khi Drive giữ bản gốc (dưới) thì thư mục này **chính là** bản gốc, timer `banin-kho-drive` đã đưa tệp lên trong vòng vài phút — lượt sao lưu thường không còn gì để tải | mọi tệp, không xóa |

**Lịch** (systemd timer, giờ Việt Nam): `banin-sao-luu` mỗi giờ, phút 05 (lệch ngẫu nhiên tới 5 phút; lỡ giờ vì máy tắt thì chạy khi máy lên); `banin-thu-khoi-phuc` 03:30 Chủ nhật. Lỗi thì báo ngay qua ntfy (mục 4); bản mới nhất quá 3 giờ thì lần tự kiểm kế tiếp cũng báo.

**Lệnh** (`sudo banin-van-hanh …` = `trung_tam/trien_khai/van_hanh.py` chạy bằng root):

| Lệnh | Làm gì |
|---|---|
| `sao-luu` | Chạy một lượt sao lưu ngay (in tóm tắt; trạng thái ở `/var/lib/banin-van-hanh/sao_luu.json`) |
| `khoi-phuc --liet-ke` | Các bản CSDL / cấu hình trên Drive và số tệp kho |
| `khoi-phuc --thu [--mau 20]` | **Chứng minh bản sao lưu dùng được:** tải bản CSDL mới nhất vào CSDL tạm `banin_khoi_phuc_thu`, so bản migration và số dòng từng bảng với CSDL đang chạy, tải thử `--mau` tệp kho ngẫu nhiên và kiểm sha256, rồi xóa CSDL tạm. Kết quả ở `/var/lib/banin-van-hanh/thu_khoi_phuc.json`; không đạt thì báo `Bá Nin: thử khôi phục KHÔNG đạt`; hỏng giữa chừng (sai / thiếu khóa, Drive, `pg_restore`…) thì tệp đó ghi `"dat": false` kèm câu lỗi (không để kết quả đạt tuần trước nằm lại) và báo `Bá Nin: thử khôi phục HỎNG`; `kiem-tra` báo khi lần gần nhất không đạt hay quá 8 ngày chưa thử lại (mục 4). Bảng tên lạ (không phải chữ ASCII, số, `_`) → dừng `Bảng tên lạ … — không ghép vào câu SQL`, không đếm. Khôi phục vào CSDL mới (cả `--thu` lẫn `--csdl`): sau `createdb`, lệnh tự tạo trước extension `pg_stat_statements` bằng tài khoản `postgres` (nếu máy có gói extension) rồi mới `pg_restore --role banin` — dump của CSDL thật mang `CREATE EXTENSION pg_stat_statements` mà role `banin` không tạo được, thiếu bước này thử khôi phục hỏng ngay đầu (20/12/2026). Extension tạo trước thuộc owner `postgres` nên lệnh còn đọc danh sách `pg_restore -l`, bỏ mục `COMMENT ON EXTENSION` rồi khôi phục bằng `-L` danh sách đã lọc — không bỏ thì `pg_restore --role banin` dừng ở `must be owner of extension pg_stat_statements` (thử khôi phục 21/12/2026); comment chỉ là mô tả, bỏ không mất dữ liệu/quyền |
| `khoi-phuc --csdl <tên> [--ban <file>]` | Tải một bản (mặc định mới nhất) vào **CSDL mới** `<tên>` — CSDL đã có thì dừng, không bao giờ đè. `<tên>` chỉ gồm chữ ASCII, số, `_`, không bắt đầu bằng số (`banin_moi`, không phải `banin-moi`): tên khác thì dừng `CSDL tên lạ …` trước khi tải gì. Không đưa `--ban` mà bản mới nhất nhỏ chưa tới **một nửa** bản lớn nhất (28/11/2026) → dừng `Bản CSDL mới nhất … chưa bằng một nửa bản lớn nhất …`, không tải gì: máy mới dựng lại đã chạy `sao-luu` theo lịch thì bản mới nhất trên Drive là của CSDL **trống** — chọn rõ bằng `--ban` (xem `--liet-ke`) |
| `khoi-phuc --kho-tep <thư mục>` | Tải mọi tệp kho còn thiếu vào thư mục (cùng sơ đồ `<2>/<2>/<sha256>`), kiểm sha256 từng tệp |
| `khoi-phuc --nguon <thư mục> [--liet-ke \| --csdl <tên> [--ban <file>] \| --kho-tep <thư mục>]` | Như ba dòng trên nhưng lấy từ **bản sao thứ hai của máy quản trị** (dưới) đã chép lên máy này — `<thư mục>/csdl/banin-*.dump.enc` (cả bản `.dump` thô cũ), `<thư mục>/kho_tep/` — không cần token Drive (bản mã hóa vẫn cần khóa của máy). Bản dump có tệp `.sha256` cạnh nó thì kiểm trước (lệch → dừng); tệp kho kiểm sha256 từng tệp khi chép, tệp lệch bỏ qua rồi báo. Không đi cùng `--thu` |
| `khoa tao \| van-tay` | Khóa mã hóa bản sao lưu (đoạn dưới): `tao` sinh khi chưa có (có rồi thì không ghi đè — `cai_van_hanh.sh` gọi), `van-tay` kiểm tệp khóa; cả hai in **dấu vân tay** (4 nhóm 4 chữ hex), không bao giờ in khóa, và cảnh báo khi khác `SAO_LUU_VAN_TAY`. Tệp khóa mất mà `van_hanh.env` đã ghi `SAO_LUU_VAN_TAY` (máy từng có khóa) → `tao` **không** sinh khóa mới, dừng `CẢNH BÁO: mất tệp khóa …` (mã thoát 1; `cai_van_hanh.sh` in cảnh báo rồi cài tiếp, sao lưu dừng tới khi chép lại bản sao khóa) |
| `khoa giai-ma <tệp .enc> <tệp ra>` | Giải mã một bản (gói cấu hình `he_thong-….tar.gz.enc` tải ở Drive, bản dump…) bằng khóa của máy ra tệp **mới** quyền 600 — tệp ra đã có thì dừng, không ghi đè; sai khóa / tệp bị sửa thì dừng, không để lại tệp ra |
| `ban-sao liet-ke \| csdl \| tai \| xac-nhan` | Kênh của lệnh kéo bản sao thứ hai trên máy quản trị (`keo_ban_sao.py`, qua ssh) — không chạy tay. Bản Rust của `banin-van-hanh` không có lệnh này (cả lệnh `khoa`): nhường bản Python |

**Đo trên máy Oracle (15/11/2026):** lượt đầu tải 5.004 tệp kho (7,5 GB) + bản CSDL 23 MB lên Drive kho — tải song song 6 tệp khoảng 6 MB/giây (từng tệp một chỉ ~1,1 MB/giây), 18,6 phút; lượt sau không có tệp mới: 18 giây. Thử khôi phục: 35 giây, 32 bảng / 86.223 dòng khớp từng bảng với CSDL đang chạy, cùng bản migration, 50 tệp kho mẫu đúng sha256.

**Khôi phục thật khi mất máy / mất CSDL** (máy mới dựng theo [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9, đã chạy `dang_nhap_drive.py` cho máy đó):

1. **Chép bản sao khóa** vào `/etc/banin/sao_luu_khoa` (đoạn *Khóa mã hóa bản sao lưu* dưới) — `cai_van_hanh.sh` của máy mới đã sinh một khóa **mới** thì ghi đè bằng bản sao (bản máy mới sao lưu bằng khóa mới chỉ là CSDL trống, bỏ được); `sudo banin-van-hanh khoa van-tay` phải ra đúng dấu vân tay đã ghi. Sai khóa thì `khoi-phuc` dừng `… mã hóa bằng khóa dấu vân tay …, khóa của máy này là …`, không khôi phục gì. Rồi `sudo systemctl stop banin-api banin-tho`
2. `sudo -u postgres dropdb banin` (CSDL trống vừa dựng, hay CSDL hỏng — chắc chắn rồi mới xóa)
3. `sudo banin-van-hanh khoi-phuc --liet-ke`, rồi `sudo banin-van-hanh khoi-phuc --csdl banin --kho-tep /var/lib/banin/kho_tep` — lệnh dừng vì bản mới nhất quá nhỏ (bản của CSDL trống máy mới vừa sao lưu) thì thêm `--ban <bản cuối của máy cũ>`
4. `sudo chown -R banin:banin /var/lib/banin/kho_tep`, rồi lấy lại cấu hình cần thiết từ gói `he_thong-….tar.gz.enc` (tải ở Drive, chép lên máy) nếu máy mới thiếu (`TRUNG_TAM_BAN_APP`, `TRUNG_TAM_NGUON_GOC`…): `sudo banin-van-hanh khoa giai-ma he_thong-<ngày>_<giờ>.tar.gz.enc /root/he_thong.tar.gz`, rồi `sudo tar -tzf /root/he_thong.tar.gz` xem / `sudo tar -xzf … -C /root/he_thong` lấy tệp (bản trước 29/11/2026 là `.tar.gz` thô, mở thẳng); xong xóa bản giải mã
5. `sudo systemctl start banin-api banin-tho`, kiểm `/api/v1/suc-khoe`

Khi Drive giữ bản gốc kho tệp: bước 3 bỏ `--kho-tep …`, thay bằng `sudo -u banin bash -c 'set -a; . /etc/banin/trung_tam.env; cd /opt/banin/app && /opt/banin/venv/bin/python -m trung_tam.kho_drive danh-dau-lai'` — tệp được tải về dần khi có người mở, không phải chờ tải cả kho.

**Khi Drive không dùng được** (token chết, tài khoản kho bị khóa): khôi phục từ bản sao thứ hai của máy quản trị (dưới). Ở máy quản trị, trong cửa sổ **cmd** (Command Prompt — PowerShell 5 đổi luồng nhị phân giữa hai lệnh thành chữ, hỏng gói; `tar` có sẵn trong Windows 10 trở lên), chép bản dump muốn dùng cùng tệp `.sha256` của nó và cả `kho_tep` lên máy chủ:

```text
cd /d %LOCALAPPDATA%\BaNin\ban-sao-may-chu
tar -cf - csdl/banin-<ngày>_<giờ>.dump.enc csdl/banin-<ngày>_<giờ>.dump.enc.sha256 kho_tep | ssh -i "<thư mục dự án>\.secrets\oracle_vps" ubuntu@<IP> "sudo mkdir -p /var/lib/banin-khoi-phuc && sudo tar -xf - -C /var/lib/banin-khoi-phuc"
```

Rồi trên máy chủ làm như trên, bước 3 thay bằng `sudo banin-van-hanh khoi-phuc --nguon /var/lib/banin-khoi-phuc --csdl banin --kho-tep /var/lib/banin/kho_tep`. Xong thì `sudo rm -rf /var/lib/banin-khoi-phuc`. Kho tệp lúc đó chỉ nằm trên đĩa: **không** đặt `TRUNG_TAM_KHO_DRIVE_TOKEN` cho tới khi có token mới (đĩa 45 GB phải đủ cho cả kho — 11 GB ngày 18/11/2026).

**Khóa mã hóa bản sao lưu** (PC-2, người dùng chốt 29/11/2026 — khóa ở máy chủ): bản dump có họ tên, số CCCD của mọi hồ sơ, gói cấu hình có chuỗi kết nối CSDL, nên Drive kho và bản sao thứ hai ở máy quản trị chỉ giữ **bản mã hóa**. Mã hóa ChaCha20-Poly1305 theo từng khúc 64 KiB (khóa riêng mỗi tệp sinh từ khóa chung bằng HKDF-SHA256 + muối ngẫu nhiên): tệp bị sửa, cắt cụt, thêm, đảo khúc nào cũng lộ — giải mã dừng `… bản mã hóa hỏng hoặc bị sửa (khúc N)`, không khôi phục nửa vời. Kho tệp (PDF theo sha256) **không** mã hóa (chốt 18/11/2026 — Drive kho giữ bản gốc, máy chủ mở thẳng).

- Tệp khóa `/etc/banin/sao_luu_khoa` (root, 600; `SAO_LUU_KHOA` trong `van_hanh.env` đổi đường dẫn): một dòng `banin-sao-luu-1:<64 chữ hex>`. `cai_van_hanh.sh` gọi `banin-van-hanh khoa tao`: sinh khi chưa có, có rồi thì không ghi đè; máy từng có khóa (`SAO_LUU_VAN_TAY` đã ghi) mà tệp mất thì không sinh khóa mới — cảnh báo to, sao lưu dừng tới khi chép lại bản sao khóa (khóa cũ mất hẳn: xóa dòng `SAO_LUU_VAN_TAY` rồi `khoa tao`). Thiếu khóa, quyền rộng hơn 600, không thuộc root hay dạng lạ thì `sao-luu` (và `ban-sao csdl` của lệnh kéo) **dừng trước pg_dump** — không bao giờ tải bản thô lên — rồi báo ntfy; khôi phục bản mã hóa cũng dừng, bản `.dump` thô cũ vẫn khôi phục không cần khóa.
- **Bản sao khóa ở máy quản trị** — làm một lần ngay sau khi khóa được sinh, ở cửa sổ **cmd** trong thư mục dự án: `ssh -i .secrets\oracle_vps ubuntu@<IP> "sudo cat /etc/banin/sao_luu_khoa" > .secrets\sao_luu_khoa` (`.secrets/` bị `.gitignore` chặn, cùng chỗ khóa SSH), nên thêm một bản ngoài máy (USB, trình quản lý mật khẩu). Không gửi khóa qua chat, email, Drive. Cất xong thì ghi dấu vân tay (`sudo banin-van-hanh khoa van-tay`) vào `/etc/banin/van_hanh.env` thành dòng `SAO_LUU_VAN_TAY=xxxx-xxxx-xxxx-xxxx` — chưa ghi thì `kiem-tra` nhắc (*chưa ghi SAO_LUU_VAN_TAY=…*); khóa trên máy khác dòng đó (bị thay, cài lại sinh khóa mới) thì `kiem-tra` báo *khóa mã hóa bản sao lưu đã đổi …*. Lệnh kéo bản sao thứ hai (`keo_ban_sao.py`) cũng so dấu vân tay trong đầu bản `.enc` vừa kéo với `.secrets\sao_luu_khoa` khi có tệp đó — lệch thì lượt kéo báo `HỎNG` (bản dump vẫn giữ). Chép khóa lên máy dựng lại: `type .secrets\sao_luu_khoa | ssh -i .secrets\oracle_vps ubuntu@<IP> "sudo install -m 600 -o root -g root /dev/stdin /etc/banin/sao_luu_khoa"`.
- **Mất khóa (cả máy chủ lẫn mọi bản sao khóa) là mất mọi bản sao lưu đã mã hóa** — không có cách nào mở lại. Chưa có lệnh xoay khóa: muốn đổi khóa thì giữ khóa cũ (bản sao lưu cũ chỉ mở bằng nó; dấu vân tay ghi trong đầu từng tệp cho biết bản nào cần khóa nào).

Mất tối đa phần làm trong giờ gần nhất (từ lần sao lưu trước). Bản CSDL dump kèm cả hai bảng ghi lượt (`alembic_version`, `_sqlx_migrations`): đưa bản mã cũ hơn bản dump lên thì `cap_nhat.sh` không hạ cấu trúc — luôn đưa bản `main` mới nhất.

### Hạn lưu: tự dọn theo tuổi (mặc định tắt)

Hạn đã chốt 29/11/2026 (BM-13 — bảng ở [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 5, *Hạn lưu đã chốt*): ảnh trang Tiếp nhận của hồ sơ đã chuyển / đã hủy 30 ngày, `tn_lich_su` 90 ngày, `nhat_ky` 24 tháng; bản cũ trong `data/` của máy quản trị 90 ngày. **Không phần nào xóa dữ liệu hay bản sao lưu trên Drive** (ngoại lệ, người dùng chốt giữ 29/11/2026: đồng bộ mục lục *Bá Nin — Dữ liệu* — `muc_luc_drive.py` / `kho_drive muc_luc.rs` — bỏ lối tắt và thư mục thừa của mục lục vào thùng rác Drive; bỏ một thư mục là bỏ luôn tệp người dùng tự thả vào trong đó, Drive xóa hẳn sau 30 ngày). Mọi phần đều tắt tới khi người dùng bật; nên chạy thử, đọc danh sách vài lượt rồi mới bật.

**Trên máy chủ** — timer `banin-han-luu` (`cai_van_hanh.sh` sinh và bật; mỗi đêm 02:40 giờ Việt Nam, lỡ giờ vì máy tắt thì chạy khi máy lên) chạy `python -m trung_tam.han_luu` bằng người dùng `banin`, làm theo `TRUNG_TAM_HAN_LUU` trong `/etc/banin/trung_tam.env` (đọc lại mỗi lượt, không phải khởi động lại gì):

| Giá trị | Mỗi đêm |
|---|---|
| không đặt / `tat` | không làm gì — nhật ký một dòng `"che_do": "tat"` |
| `thu` | chỉ liệt kê vào nhật ký, không xóa gì |
| `bat` | xóa phần quá hạn (ảnh: chỉ hồ sơ quá 30 ngày cả từ ngày nhận lẫn từ lúc chuyển / hủy, và mọi ảnh đã có dấu lên Drive — máy chủ không có Drive thì không xóa ảnh, kết quả ghi `bo_qua`); lượt có xóa để lại một dòng *Dọn theo hạn lưu* ở Quản trị → Nhật ký (chỉ số đếm) và mỗi địa bàn một dòng *Dọn ảnh* |
| giá trị khác | như `tat`; `banin-api` lúc khởi động và `python -m trung_tam.cau_hinh` báo ĐÁNG NGỜ |

1. **Chạy thử ngay** (không xóa gì, dù biến đặt gì): `sudo -u banin bash -c 'set -a; . /etc/banin/trung_tam.env; cd /opt/banin/app && /opt/banin/venv/bin/python -m trung_tam.han_luu --thu'`. Một dòng JSON: `anh_tiep_nhan` (`truoc_ngay`, số hồ sơ, số trang, danh sách `<địa bàn>: <mã hồ sơ>`), `tn_lich_su`, `nhat_ky` (số dòng sẽ xóa). Không có họ tên, số giấy.
2. **Để timer liệt kê mỗi đêm:** thêm dòng `TRUNG_TAM_HAN_LUU=thu`, sáng hôm sau xem `journalctl -u banin-han-luu -S yesterday`.
3. **Bật:** đổi thành `TRUNG_TAM_HAN_LUU=bat`. Chạy ngay một lượt: `sudo systemctl start banin-han-luu`. **Tắt:** xóa dòng hay đặt `tat`.

Ảnh xóa ở đây chỉ là bản trên đĩa máy chủ — khi Drive giữ bản gốc kho tệp (dưới) thì bản trên Drive còn nguyên. Nhật ký chỉ xóa được qua hàm CSDL `nhat_ky_xoa_qua_han` và chỉ dòng cũ hơn 24 tháng: trigger chỉ-thêm vẫn chặn mọi lệnh sửa / xóa khác, kể cả từ psql. Việc này chỉ có bản Python (cửa Rust không có).

**Trên trang Quản trị → *Hạn lưu*** (quản trị viên, địa bàn đang làm; tuyến `POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so` và `…/xoa-anh-ban-giao`, mặc định chỉ đếm): *Xóa theo hồ sơ* — gõ mã + lý do → **Xem trước** (số tệp / dòng) → **Xóa…** → hộp hỏi bước 1 → **Tiếp tục** → gõ lại mã → **Xóa**; *Xóa ảnh hồ sơ đã bàn giao quá 12 tháng* — **Xem trước** (mã + số tệp; câu ghi số hồ sơ bỏ qua vì chưa lên Drive / đang OCR) → **Xóa ảnh…** → hai bước; máy chủ không có Drive giữ bản gốc (`TRUNG_TAM_KHO_DRIVE_TOKEN`) thì không xóa ảnh nào. Cả hai chỉ xóa bản trên máy chủ; câu báo nhắc bản trên Drive và trong `data/` máy quản trị không bị xóa — xóa tay nếu cần ([bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 5). Nhật ký ghi *Xóa theo yêu cầu* / *Xóa ảnh đã bàn giao 12 tháng*.

**Trên máy quản trị** — bản cũ `_cu_<giờ>/`, `_xoa/`, `tiep_nhan/_thu_hoi/*` của mọi địa bàn trong `data/`: `python -X utf8 scripts/don_cu.py --dang-ky-lich` đăng ký tác vụ Task Scheduler *BaNin - don ban cu* chạy `--tu-dong` ngày 1 mỗi tháng lúc 02:00 (`--go-lich` gỡ). Việc làm theo khóa `"don_cu_tu_dong"` trong `data/cau_hinh.json`: không có / `"tat"` — không làm gì; `"thu"` — chỉ liệt kê; `"bat"` — xóa hẳn (không vào Thùng rác); giá trị khác — báo, coi như tắt. Thêm `"ntfy_url": "<NTFY_URL của máy chủ>"` (lấy ở `/etc/banin/van_hanh.env`) để nhận danh sách mục sẽ xóa / đã xóa qua ntfy — chỉ đường dẫn tương đối (`<địa bàn>: dot/<phiên>/_cu_<giờ>`…). Mỗi lượt ghi vào `data/_he_thong/don_cu/<năm-tháng>.log`; tác vụ đặt chạy bù khi máy tắt đúng giờ. `"bat"` xóa hẳn — bản cũ có thể là bản duy nhất (chưa đẩy lên máy chủ), nên để `"thu"` vài tháng và đọc danh sách trước. Chạy thử ngay bằng tay: `python -X utf8 scripts/don_cu.py` (địa bàn đang chọn, chỉ liệt kê) như trước.

### Bản sao thứ hai trên máy quản trị (kéo về mỗi đêm)

Người dùng chốt 28/11/2026 (KT-7 của [ke-hoach-cai-thien.md](ke-hoach-cai-thien.md)): ngoài Drive, kho tệp và bản dump CSDL có **bản sao thứ hai trên ổ của máy quản trị** (máy chính Windows), kéo về mỗi đêm — không dùng chung tài khoản Google với Drive. Lý do: tệp kho chỉ có một bản trên Drive (vừa bản gốc vừa bản sao lưu), token Drive của máy chủ còn hết hạn 7 ngày (22/11/2026 máy chủ mất quyền Drive: tệp đã rời đĩa không mở được, sao lưu ngừng).

**Lệnh** (chạy ở **máy quản trị**, trong thư mục dự án; mã: `trung_tam/trien_khai/keo_ban_sao.py`, phía máy chủ `sudo banin-van-hanh ban-sao …`):

```text
python -X utf8 trung_tam/trien_khai/keo_ban_sao.py ubuntu@129.221.140.229 --khoa .secrets/oracle_vps [--thu-muc <thư mục>] [--giu 14]
```

- Đi qua ssh như `dua_len.py` (cùng khóa, cổng 22 — không mở cổng mới). Một lượt: (1) máy chủ `pg_dump` vào tệp tạm, **mã hóa** (đoạn *Khóa mã hóa bản sao lưu* trên — máy quản trị không giải mã, không cần khóa), gửi kèm cỡ + sha256 → `<thư mục>/csdl/banin-<ngày>_<giờ>.dump.enc` và tệp `.sha256` cạnh nó (bản `.dump` thô kéo trước 29/11/2026 vẫn tính vào `--giu`); nhận lệch thì bỏ; giữ `--giu` bản mới nhất (mặc định 14 — hai tuần nếu chạy mỗi đêm), bản cũ hơn xóa. (2) Kho tệp **tăng dần**: máy chủ kể mọi sha256 nó biết, lệnh chỉ xin tệp chưa có trong `<thư mục>/kho_tep/<2>/<2>/<sha256>`; từng tệp nhận vào tên tạm, kiểm sha256 rồi mới đổi tên — tệp lệch bỏ, đứt giữa chừng thì tệp đã nhận vẫn giữ (tệp tạm đang dở xóa). (3) Báo máy chủ các tệp đã có ở đây (dấu `.ban_sao/` trong kho tệp của máy chủ) — mỗi lượt kéo xong đều báo, kể cả không có gì mới: máy chủ ghi giờ vào `.ban_sao/lan_nhan`, và `banin-van-hanh kiem-tra` báo (ntfy) khi có `.ban_sao/` mà máy quản trị quá 3 ngày chưa kéo xong — bộ đệm máy chủ đang giữ mọi tệp máy đó chưa nhận, sẽ đầy dần tới trần.
- `--thu-muc`: mặc định `%LOCALAPPDATA%\BaNin\ban-sao-may-chu` (ngoài thư mục dự án; chỉ người dùng Windows này và quản trị viên máy đọc được). Ổ C còn ít chỗ thì trỏ sang ổ khác. Lệnh dừng khi thư mục nằm trong thư mục dự án (`data/`, kho git), hay khi ổ không đủ chỗ cho phần sắp tải + 1 GB để trống (cỡ tệp chỉ còn trên Drive máy chủ không biết trước, nên trong lúc nhận lệnh kiểm lại trước mỗi tệp và dừng sớm khi ổ không còn đủ tệp đó + 1 GB — tệp đã nhận giữ nguyên). `--giu` nhỏ hơn 1 thì lệnh báo lỗi tham số. Bản sao chứa dữ liệu cá nhân: [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 1.
- **Lấy tệp ở đâu** (chọn cách ít dựa vào token Drive nhất): tệp còn trên đĩa máy chủ đi thẳng từ đĩa — không gọi Drive. Từ lượt kéo đầu tiên (có thư mục `.ban_sao/` trên máy chủ), lệnh dọn bộ đệm `kho_drive dong-bo` **không dọn** tệp đã xong mà máy quản trị chưa nhận — máy quản trị tắt vài ngày cũng không sót; trần bộ đệm (`TRUNG_TAM_KHO_TEP_TRAN_GB`) vẫn là chốt chặn cuối để đĩa máy chủ không đầy. Tệp đã rời đĩa từ trước (lượt đầu: phần lớn kho cũ; hay tệp bị dọn vì chạm trần) thì máy chủ tải từ Drive bằng token sao lưu rồi gửi; Drive hỏng thì bỏ các tệp đó lượt này (lệnh báo *chưa lấy được … chỉ còn trên Drive N*), đêm sau xin lại.
- Lượt đầu tải gần cả kho (11 GB ngày 18/11/2026) — có thể vài giờ; bị dừng thì lượt sau làm tiếp phần còn lại.
- **Nhật ký**: mỗi lượt một dòng vào `<thư mục>/nhat_ky.txt` (và in ra): `đủ` / `THIẾU` / `HỎNG`, bản dump, số tệp mới, số tệp ở đây / máy chủ biết, lệch sha256, chưa lấy được. **Mã thoát**: 0 đủ; 2 thiếu một phần (tệp lệch sha256 hay chưa lấy được — đêm sau thử lại); 1 hỏng (ssh, bản dump lệch, thiếu chỗ, thư mục sai).

**Bật lịch mỗi đêm** — người dùng tự làm một lần trên máy quản trị (đăng nhập Windows bằng người dùng giữ khóa SSH), sau khi bản có lệnh `ban-sao` đã lên máy chủ (mục 6). Chạy tay một lượt trước để chắc ssh và chỗ trống ổn, rồi đăng ký:

```text
python -X utf8 trung_tam/trien_khai/keo_ban_sao.py ubuntu@129.221.140.229 --khoa .secrets/oracle_vps
python -X utf8 trung_tam/trien_khai/keo_ban_sao.py ubuntu@129.221.140.229 --khoa .secrets/oracle_vps --dang-ky-lich 01:30
```

`--dang-ky-lich [GIỜ:PHÚT]` (mặc định 01:30) gọi PowerShell `Register-ScheduledTask` tạo việc **BaNin - keo ban sao may chu** trong Task Scheduler: chạy đúng lệnh kéo với cùng máy, khóa, thư mục, `--giu` (đường dẫn tuyệt đối) mỗi ngày giờ đó bằng `pythonw` (không bật cửa sổ đen); máy tắt hay ngủ lúc đó thì chạy khi bật lại (*Run task as soon as possible after a scheduled start is missed*); không chạy chồng hai lượt; dừng lượt quá 8 giờ; chạy cả khi dùng pin. Việc chạy bằng người dùng Windows hiện tại, chỉ khi người đó đang đăng nhập. Đổi giờ / thư mục: chạy lại với tham số mới (ghi đè). Xem kết quả: Task Scheduler › Task Scheduler Library › việc đó › *Last Run Result* (0 / 2 / 1 như trên) và `nhat_ky.txt`. **Gỡ**: `python -X utf8 trung_tam/trien_khai/keo_ban_sao.py --go-lich` (bản sao đã kéo giữ nguyên; muốn máy chủ dọn bộ đệm như cũ thì xóa thư mục `/var/lib/banin/kho_tep/.ban_sao` trên máy chủ — không xóa thì tệp đã xong mà máy quản trị chưa nhận nằm lại tới trần).

**Khôi phục từ bản sao này**: mục *Khôi phục thật* ở trên, đoạn *Khi Drive không dùng được* (`khoi-phuc --nguon`).

### Kho tệp: Drive giữ bản gốc, đĩa là bộ đệm

Người dùng chốt 16/11/2026: "dùng Drive làm nơi giữ tệp gốc" ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5d). Tệp kho chỉ có **một bản trên Drive**: cùng thư mục `kho_tep` của bản sao lưu, vừa là bản gốc vừa là bản sao. Đĩa máy chủ chỉ giữ tệp của **việc còn dở** và tệp mở trong 24 giờ qua (người dùng chốt 18/11/2026): bản quét chưa OCR, PDF của hồ sơ còn dòng *Chưa kiểm* (hay chưa có dòng nào trong bảng rà soát), ảnh hồ sơ tiếp nhận chưa chuyển, tệp của đơn đã lưu chưa chuyển, ảnh của đơn đang mở. Tệp khác (hồ sơ đã kiểm hết, bản quét đã OCR, báo cáo…) rời đĩa sau 24 giờ không ai mở — mở lại thì máy chủ tải về từ Drive (lần mở đầu chậm vài giây). Trần `TRUNG_TAM_KHO_TEP_TRAN_GB` (mặc định 20 GB) vẫn giữ làm chốt chặn: tệp việc còn dở vượt trần thì tệp lâu không mở nhất cũng rời đĩa. Đo trên Oracle 18/11/2026: việc còn dở 2.875 tệp / 6,2 GB trong 11 GB của kho.

Cùng token cho máy chủ giữ **bản Google Sheet cố định** của Báo cáo ngày (18/11/2026 — nút Mở trên Google Sheets / Chia sẻ của tab; thư mục `Bá Nin — Dữ liệu/<xã>/0. Bảng theo dõi` (trước 22/11/2026: `Bá Nin — báo cáo công việc`), mỗi địa bàn một Sheet `Báo cáo công việc — <xã>`; cùng thư mục có Sheet `Sổ theo dõi theo thôn — <xã>` và `Danh sách phân loại — <xã>` (xã nhiều TDP thêm `— <TDP>`; phủ quy chủ, máy chủ tự cập nhật 5 phút một lần — 21/11/2026); đừng xóa hay đổi `properties` của các Sheet đó — xóa thì lượt sau tạo Sheet mới, link cũ hết dùng — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5t).

**Bật** (một lần, sau khi bản có `trung_tam/kho_drive.py` đã lên máy và token sao lưu đã có — xem mục 6 trước):

1. Thêm vào `/etc/banin/trung_tam.env`: `TRUNG_TAM_KHO_DRIVE_TOKEN=/etc/banin/sao_luu_drive.json` (và `TRUNG_TAM_KHO_TEP_TRAN_GB=<số>` nếu muốn trần khác 20).
2. `sudo bash /opt/banin/app/trung_tam/trien_khai/cai_van_hanh.sh` — cho nhóm `banin` đọc token (640), bật timer `banin-kho-drive`.
3. `sudo systemctl restart banin-api banin-tho` (dịch vụ đọc biến mới).
4. Xem lượt đầu: `journalctl -u banin-kho-drive -n 20` — tệp có sẵn đã lên Drive qua sao lưu đêm nên chỉ ghi dấu, không tải lại.

**Tắt riêng timer kho Drive mà vẫn giữ token** (vd chờ xử lý marker chết — #1078): `sudo touch /etc/banin/kho-drive-tat && sudo systemctl disable --now banin-kho-drive.timer`. `cai_van_hanh.sh` mỗi lần đưa bản tôn trọng dấu này — cũng như trạng thái `disabled`/`masked`/`masked-runtime` sẵn có của timer (đọc thẳng `systemctl is-enabled`, không xét tệp unit: timer masked là symlink trỏ `/dev/null`; unit masked cũng không bị ghi đè) — nên deploy không tự bật lại; `banin-muc-luc` / `banin-ban-giao` vẫn chạy theo token. **Bật lại** khi đã xử lý xong: `sudo rm -f /etc/banin/kho-drive-tat && sudo systemctl enable --now banin-kho-drive.timer` (chỉ `enable` mà còn tệp dấu thì lần đưa bản sau lại tắt; timer đang masked thì `sudo systemctl unmask banin-kho-drive.timer` rồi chạy lại `cai_van_hanh.sh` để unit được ghi và bật).

**Dọn dấu chết rồi bật lại timer** (#1078 — dấu `.drive/` trỏ tới tệp Drive không còn; đối chiếu 14/12/2026: 15.764 dấu chỉ-còn-dấu mất thật + 3.735 dấu chết còn tệp trên đĩa, tổng khoảng 19.499 dấu chết so với 542 tệp còn trên Drive; số chạy thật lấy theo lượt liệt kê, không lấy số cũ). Lệnh `don-dau-chet` (bảng dưới) mặc định **chỉ liệt kê**: không xóa, không ghi đĩa, không tạo thư mục trên Drive. Chỉ xóa khi có cả `--xoa` và `--xac-nhan "XOA <số dấu chết> DAU CHET"` khớp số vừa liệt kê, và luôn sao lưu toàn bộ `.drive/` thành `.tar.gz` + kiểm bản sao trước khi xóa. Lệnh không đụng tệp dữ liệu trên đĩa, không xóa gì trên Drive, dấu không hợp lệ chỉ báo không xóa. Thứ tự bắt buộc:

1. **Giữ timer tắt, chờ người dùng duyệt số liệu.** Kiểm `systemctl is-enabled banin-kho-drive.timer` là `disabled` (và có tệp `/etc/banin/kho-drive-tat`), `systemctl is-active banin-kho-drive.service` là `inactive` — không chạy dọn khi một lượt `dong-bo` đang chạy. Chưa có duyệt của người dùng cho lượt xóa thật thì dừng ở bước 2.
2. **Liệt kê (chạy thử)** bằng người dùng dịch vụ, giữ lại đầu ra để đối chiếu: `sudo -u banin bash -c 'cd /opt/banin/app && set -a && . /etc/banin/trung_tam.env && /opt/banin/venv/bin/python -m trung_tam.kho_drive don-dau-chet --liet-ke'`. Đọc các số: `tong_dau`, `tep_tren_drive`, `dau_song`, `dau_chet` (tách `dau_chet_con_tep_tren_dia` / `dau_chet_chi_con_dau` / `dau_chet_lech_id`), `dau_khong_hop_le`, và `cau_xac_nhan`. Lệnh tự dừng nếu thư mục `kho_tep` trên Drive liệt kê được 0 tệp mà đĩa còn dấu (nghi sai tài khoản / thư mục / phạm vi token) — gặp vậy thì dừng hẳn, kiểm token và thư mục hệ thống, không tìm cách lách. Số lệch hẳn so với đối chiếu gần nhất cũng dừng để hỏi lại.
3. **Xóa thật** đúng câu xác nhận của bước 2 (số trong câu phải là số của lượt liệt kê ngay trước; lệch số là lệnh dừng, không xóa): thêm `--xoa --xac-nhan "XOA <số> DAU CHET"` vào lệnh trên. Không chỉ định `--sao-luu` thì bản sao `.drive-sao-luu-<ngày giờ>.tar.gz` nằm ở gốc kho; kiểm `da_xoa` bằng `dau_chet`, rồi chép bản sao ra khỏi máy chủ (máy quản trị) trước khi làm tiếp. Muốn quay lui: tắt timer, giải nén bản sao đè lại `.drive/` — dấu trở về nguyên trạng trước khi xóa.
4. **Kiểm lại**: chạy lại lệnh liệt kê, phải ra `dau_chet: 0`. Dấu không hợp lệ (nếu có) xử lý tay riêng, không nằm trong lượt này.
5. **Cho `dong-bo` chạy tay một lượt** khi timer vẫn tắt (`sudo systemctl start banin-kho-drive.service`, xem `journalctl -u banin-kho-drive -n 20`): tệp còn trên đĩa mà dấu vừa bị xóa được tải lại lên Drive (`tai_len`) hay ghi lại dấu (`co_san_tren_drive`), tệp chỉ-còn-dấu đã mất thật thì không còn dấu dối nữa. Lượt này cũng dọn khỏi đĩa tệp đã xong quá 24 giờ không mở (`xoa_da_xong`) — nay Drive giữ bản gốc thật nên đúng thiết kế, nhưng vẫn đọc số và `loi` trước khi đi tiếp; còn `chua_len` / `loi` thì chạy tay lại tới khi sạch. Mở thử một tệp vừa tải lại trên web để chắc đường tải về chạy.
6. **Mới bật lại timer**: `sudo rm -f /etc/banin/kho-drive-tat && sudo systemctl enable --now banin-kho-drive.timer`, kiểm `systemctl is-enabled banin-kho-drive.timer` là `enabled` và xem nhật ký vài lượt đầu (`journalctl -u banin-kho-drive -f`). Deploy sau đó tôn trọng trạng thái đang bật như thường (#1084).

Việc xóa vĩnh viễn 4 thư mục Drive đã duyệt, truy 76 tệp Việt Yên chưa rõ mô tả và kiểm OAuth consent là các mục riêng của #1078 — không gộp vào lượt dọn dấu này, không xóa thêm gì ngoài dấu chết đã liệt kê.

Tắt: **trước tiên** tải về mọi tệp đã bị dọn — `sudo banin-van-hanh khoi-phuc --kho-tep /var/lib/banin/kho_tep` rồi `sudo chown -R banin:banin /var/lib/banin/kho_tep` (đĩa phải đủ chỗ cho cả kho) — rồi bỏ dòng ở bước 1, chạy lại bước 2 và 3. Không có token thì máy chủ không tải được tệp đã bị dọn.

**Lệnh** (chạy bằng người dùng dịch vụ, trong `/opt/banin/app`, với biến của `trung_tam.env`; timer chạy sẵn lệnh đầu):

| Lệnh | Làm gì |
|---|---|
| `python -m trung_tam.kho_drive dong-bo [--tran-gb N]` | Tệp trên đĩa chưa có dấu: Drive đã có đúng nội dung thì chỉ ghi dấu, chưa có thì tải lên (6 tệp một lúc). Rồi xóa khỏi đĩa tệp đã có dấu không thuộc việc còn dở mà 24 giờ không ai mở (đọc CSDL; CSDL không trả lời thì bỏ bước này lượt đó), rồi dọn bộ đệm quá trần. In một dòng JSON (`can_giu` = số tệp việc còn dở đang trên đĩa, `xoa_da_xong` = số tệp đã xong vừa dọn); tệp lỗi để lượt sau |
| `python -m trung_tam.kho_drive muc-luc [--thu]` | Đưa thư mục **Bá Nin — Dữ liệu** về đúng CSDL (lối tắt tên thật, Sheet cố định về `0. Bảng theo dõi`). In một dòng JSON: `thu_muc_moi`, `loi_tat_moi` (thêm), `thu_muc_doi`, `loi_tat_doi`, `sheet_doi` (dời / đổi tên tại chỗ), `bo_vao_thung_rac`, `lenh_ghi` (số lệnh ghi Drive), `chua_len_drive` (tệp chưa lên Drive — để lượt sau). `--thu`: chỉ tính và in các số đó, không ghi gì lên Drive |
| `python -m trung_tam.kho_drive ban-giao` | Bàn giao tự động (timer `banin-ban-giao`, 2 phút / lần): chép mọi báo cáo Bước 5 còn chờ lên Drive vào thư mục **Bàn giao tự động — <xã>** (đoạn dưới). In một dòng JSON: `xong`, `cho` (id báo cáo), `loi` (câu lỗi từng báo cáo — lượt sau thử lại) |
| `python -m trung_tam.kho_drive doi-ten-he-thong [--thu]` | Đổi tên **tại chỗ** (giữ ID, không đụng gì bên trong) thư mục hệ thống thành **Bá Nin — hệ thống (không sửa)**. Chỉ chạy tay, một lần; không lịch nào gọi. Dừng khi có hai thư mục hệ thống, khi thư mục không chứa `kho_tep`, hay khi `/opt/banin/van_hanh/van_hanh.py` còn là bản cũ (chỉ tìm theo tên cũ — đổi tên lúc đó thì lượt sao lưu kế tiếp tạo thư mục thứ hai). `--thu`: chỉ in thư mục tìm thấy |
| `python -m trung_tam.kho_drive danh-dau-lai` | Ghi dấu cho mọi tệp kho đang có trên Drive — dùng khi dựng lại máy chủ thay cho tải cả kho về |
| `python -m trung_tam.kho_drive don-dau-chet [--liet-ke] [--sao-luu ĐƯỜNG_DẪN] [--xoa --xac-nhan "XOA <số> DAU CHET"]` | Liệt kê dấu `.drive/` chết (sha không còn trong `kho_tep` trên Drive, hay id trong dấu lệch) — **mặc định chỉ liệt kê**, in một dòng JSON (`dau_chet`, `dau_chet_con_tep_tren_dia`, `dau_chet_chi_con_dau`, `cau_xac_nhan`); `--liet-ke` in đủ danh sách sha (mặc định 20 sha đầu). Chỉ xóa khi có cả `--xoa` và `--xac-nhan` đúng số, sau khi sao lưu toàn bộ `.drive/` (`.tar.gz` ở `--sao-luu` hay gốc kho) và kiểm bản sao; chạy thử kèm `--sao-luu` thì chỉ sao lưu. Không đụng tệp dữ liệu, không ghi Drive, không tạo thư mục; Drive liệt kê 0 tệp mà đĩa còn dấu thì dừng. Chỉ chạy tay khi timer đang tắt — quy trình ở đoạn *Dọn dấu chết rồi bật lại timer* trên |

Bản Rust của `dong-bo` / `muc-luc` (25/11/2026, mặc định tắt): `banin-may-chu kho-drive dong-bo|muc-luc` — cùng dòng JSON, mã thoát, dấu `.drive/` và lệnh ghi Drive. Bật: `sudo banin-van-hanh rust bat lenh <các lệnh đang bật>,kho-drive` (`rust bat lenh` ghi đè cả danh sách — giữ các lệnh cũ); hai timer đọc `/etc/banin/rust.env` mỗi lượt, không phải khởi động lại gì. Bản Rust gặp dạng chưa chắc (CSDL không tới được, token đọc hỏng, tham số lạ…) thì nhường, bản Python chạy lượt đó. Tắt: bỏ `kho-drive` khỏi danh sách. [rust/README.md](../rust/README.md) mục *Kho tệp lên Drive*.

**Xem tệp bằng tên thật trên Drive** (người dùng chốt 18/11/2026; xếp lại theo luồng công việc 22/11/2026): tệp trong `kho_tep` mang tên sha256 nên không đọc được. Đăng nhập Gmail kho, mở thư mục **Bá Nin — Dữ liệu** ở gốc My Drive (trước đó tên **Bá Nin — xem theo hồ sơ**, đổi tên tại chỗ — link cũ vẫn đúng):

```text
Bá Nin — Dữ liệu/<xã>/
  0. Bảng theo dõi/            Google Sheet cố định: Báo cáo công việc, Sổ theo dõi theo thôn, Danh sách phân loại
  1. Đầu vào/                  Excel tổ dân phố/ · Bản đồ địa chính (.dgn)/<bộ>/ · Scan GCN-GT/<thôn>/ · Scan đơn ĐKĐĐ/<thôn>/
  2. Phân loại (Bước 1)/       PHAN_LOAI_DAT.xlsx, theo_thon/, theo_thon_cu/ của phiên Bước 1 mới nhất (xã từ hai TDP: thêm một tầng tên TDP)
  3. Hồ sơ đã xử lý/           GCN-GT/<thôn>/<mã>/ · Đơn ĐKĐĐ/<thôn>/<mã>/ (phiên đơn gộp với đơn đã lưu, cùng tệp chỉ hiện một lần)
  4. Báo cáo/                  Bước 5/<thôn>/ · Cả xã / Cả phường / Cả đặc khu/ (theo cấp địa bàn) · Báo cáo ngày/
  9. Lưu trữ/                  _luu_tru_may/… và tệp địa bàn khác (phiên Bước 1 cũ, tờ bản đồ đã đọc, bản cũ _cu_…)
```

Trong đó là **lối tắt** mang tên thật (trừ Google Sheet): bấm là mở tệp gốc, không tốn dung lượng, sửa hay xóa lối tắt không đụng tệp gốc. Thôn của một phiên lấy ở `don_vi` trong manifest / tổng kết của phiên. Báo cáo không phiên nằm ở thư mục *Cả xã* / *Cả phường* / *Cả đặc khu* theo cấp địa bàn (#1677, cả bản Python lẫn Rust); khai / đổi cấp địa bàn thì lượt `muc-luc` sau đổi tên thư mục đó tại chỗ — giữ ID thư mục và các lối tắt bên trong, không tạo lại, tệp kho không bị chạm (thư mục chứa đa số lối tắt không còn cần thì tạo thư mục mới, dời lối tắt còn cần sang rồi thư mục cũ mới vào thùng rác). Hai tệp khác nội dung cùng một tên thì giữ cả hai (tệp sau thêm ` (2)`). Timer `banin-muc-luc` (15 phút / lần) theo CSDL: thêm mục mới, dời / đổi tên mục đang có, bỏ vào thùng rác mục không còn. **Đổi tên thư mục trên Drive được** — máy chủ nhận ra bằng thuộc tính và tiếp tục dùng đúng thư mục đó; đổi tên lối tắt hay kéo mục sang chỗ khác thì lượt sau trả về (riêng Google Sheet kéo sang thư mục riêng thì để yên). Đừng để tệp của mình vào các thư mục này: thư mục không còn cần vào thùng rác mang theo mọi thứ bên trong (máy chủ không thấy được tệp người khác thêm; khôi phục được trong 30 ngày). Chưa có: ảnh từng trang của hồ sơ tiếp nhận và tệp tải lên lẻ (xem trong app).

**Bàn giao tự động lên Drive** (24/11/2026; mã: `trung_tam/ban_giao_drive.py`, chi tiết [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5g): mỗi báo cáo Bước 5 xuất trên máy chủ được chép — báo cáo, Thông báo, gói hồ sơ GCN / GT — vào **Bàn giao tự động — <xã>** ở gốc My Drive tài khoản kho, mỗi báo cáo một thư mục con. Đây là **bản chép thật** (tốn dung lượng Drive kho, gói hồ sơ cả xã khoảng vài GB mỗi lần xuất), không phải lối tắt, nên người nhận mở được bằng link. Máy chủ không đặt quyền chia sẻ: muốn dùng link bàn giao đã gửi, đăng nhập Gmail kho trên Drive, kéo **Bàn giao tự động — <xã>** vào thư mục bàn giao đã chia sẻ (vd *Cẩm Lý_Bàn giao*) **một lần** — được dời, đổi tên; đừng tạo thư mục cùng tên thay nó (máy chủ nhận theo thuộc tính, không theo tên). Thư mục của một báo cáo đã chép xong mà không cần nữa thì bỏ vào thùng rác trên Drive, máy chủ không tạo lại. Timer chỉ bật khi có `TRUNG_TAM_KHO_DRIVE_TOKEN` (cùng `banin-kho-drive`); xem nhật ký: `journalctl -u banin-ban-giao`.

Chuyển từ cây cũ sang là một lượt `muc-luc` bình thường, dùng lại mục cũ (dời cả nhánh thay vì dựng lại từng lối tắt) — thử trên Drive giả cỡ dữ liệu thật (22.049 lối tắt, 31.800 mục): 47 lệnh ghi, 1 giây tính; đứt giữa chừng thì lượt sau làm tiếp. Muốn xem trước trên máy thật: `muc-luc --thu`. Chưa đo trên Drive thật.

**Đổi tên thư mục hệ thống** (một lần, sau khi bản có lệnh này đã lên máy chủ — `cap_nhat.sh` đã chép `van_hanh.py` mới sang `/opt/banin/van_hanh/`): chạy `doi-ten-he-thong --thu` xem đúng một thư mục, rồi `doi-ten-he-thong`, rồi `sudo banin-van-hanh khoi-phuc --liet-ke` phải ra đủ bản CSDL và số tệp kho như trước. Sau khi đổi tên **không đưa lại bản mã cũ hơn 22/11/2026** lên máy chủ (bản cũ tìm theo tên cũ, sẽ tạo thư mục thứ hai) — cần lùi thì đổi tên thư mục về **Bá Nin — sao lưu máy chủ** trên Drive trước.

**Báo:** tự kiểm (mục 4) báo khi có tệp nằm trên đĩa quá 1 giờ mà chưa lên Drive. Mất máy trong khoảng đó (tối đa vài phút sau khi tệp được ghi) là mất tệp chưa kịp lên.

**Thử trên máy Oracle (16/11/2026, bản nhánh chép vào thư mục tạm, kho thật chỉ đọc):** 5.007 tệp / 8 GB trên đĩa — cả 5.007 đã có trên Drive đúng sha256 (liệt kê thư mục Drive 6,9 giây) nên lượt đầu chỉ ghi dấu; tải về 5 tệp thật (5,8 MB) như khi đã bị dọn: 7,5 giây, đúng sha256; vòng đủ trên thư mục Drive thử riêng (đã vào thùng rác): 8 tệp × 1 MB lên trong 5,1 giây, dọn 6 tệp quá trần, mở lại 6 tệp tải về đúng sha256 trong 8,9 giây (≈ 1,5 giây mỗi tệp — lần mở đầu một trang của tệp đã bị dọn chậm chừng đó).

**Cấp / đổi tài khoản Drive cho sao lưu** — chạy ở **máy quản trị** (cần trình duyệt):

```text
python trung_tam/trien_khai/dang_nhap_drive.py ubuntu@129.221.140.229 --khoa .secrets/oracle_vps [--client <file OAuth client>] [--tai-khoan-khac]
```

Bản Rust cùng việc: `banin dang-nhap-drive …` (cùng tham số; bật qua script bằng `BANIN_LENH_RUST=dang-nhap-drive` — [rust/README.md](../rust/README.md) mục *Đưa bản lên, phát hành app*). Trình duyệt mở trang Google: chọn **Gmail kho**, đồng ý. Máy quản trị đã đăng nhập kho (`scripts/kho_dang_nhap.py --kho`) thì lệnh so Gmail vừa chọn với Gmail kho — khác thì dừng, không gửi gì (`--tai-khoan-khac` để cố ý dùng Gmail khác, không so). Token kho trên máy quản trị đã hết hạn thì lệnh dừng trước khi mở trình duyệt: chạy `python -X utf8 scripts/kho_dang_nhap.py --kho` trước, hoặc thêm `--tai-khoan-khac`. Token đi thẳng qua ssh vào máy chủ, không ghi ra đĩa máy quản trị; file trên máy chủ là `root:banin` 640 như `cai_van_hanh.sh` đặt (dịch vụ `banin` đọc được), không phải chạy thêm lệnh nào. **Đừng thu hồi** token này ở trang tài khoản Google: cùng client OAuth với kho, thu hồi là mất luôn quyền của app kho trên mọi máy của Gmail đó.

**Token chỉ sống 7 ngày khi app OAuth còn ở Testing** (Google Auth Platform → *Audience*; 22/11/2026 máy chủ mất quyền Drive vì vậy). Tự kiểm (mục 4) nhắc mỗi ngày một lần từ ngày thứ 5 sau khi cấp. Muốn hết hẳn: chuyển app sang **In production**, cấp lại token một lần, rồi đặt `NHAC_TOKEN_DRIVE=0` trong `/etc/banin/van_hanh.env` để thôi nhắc (token vẫn được gọi thử).

## 4. Theo dõi và báo

`banin-kiem-tra` chạy mỗi 5 phút (`sudo banin-van-hanh kiem-tra` — `van_hanh.py` — để chạy tay), kiểm:

- ba dịch vụ `banin-api`, `banin-tho`, `caddy` đang chạy; PostgreSQL nhận kết nối; đơn vị systemd nào hỏng (kể cả lượt sao lưu hỏng);
- (chạy song song việc ảnh — GĐ B, 01/12/2026: đặt `TRUNG_TAM_ANH_SO=gt,bia` (dò thẻ GT + đọc bìa; máy thợ cần rapidocr + onnxruntime trong Python của máy — không có thì chỉ `gt`; `1` = chỉ `gt`) cùng `TRUNG_TAM_NEN_HANG_VIEC=1` trong `/etc/banin/trung_tam.env`, khởi động lại `banin-api` và máy làm việc, chạy máy thợ với `--loai anh_trang`; mỗi ngày xem `sudo -u banin python -m trung_tam.anh_so --chi-tiet`; xong tuần chạy song song dọn việc so bằng `python -m trung_tam.anh_so --don 0` — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 4, mục 10)
- việc ảnh / OCR cho máy thợ (01/12/2026, `viec.LOAI_ANH_MAY_THO` — trừ `doc_bia`, việc nền của máy chủ) chờ quá 4 giờ (`ANH_CHO_GIO`) mà không máy nào đang làm việc ảnh: máy thợ tắt lâu thì ảnh trang chưa được xử lý — báo kèm số việc;
- việc tồn trong hàng (28/11/2026): có việc chờ quá 60 phút chưa máy nào nhận mà không máy nào đang làm việc (máy thợ Windows tắt, `banin-tho` dừng — hàng dài mà máy thợ vẫn đang làm thì không báo), việc nhắm một máy chờ quá 60 phút mà máy đó không làm gì (báo kèm tên máy — thường là máy đó đang tắt) hoặc việc đang làm đã quá hạn thuê (máy đang làm mất liên lạc — quá 30 phút sau hạn thuê thì `banin-tho` tự trả việc về hàng) → báo kèm số việc; xem từng việc bằng `sudo banin-van-hanh dang-chay`;
- API trong máy (`127.0.0.1:8600`) và qua Internet (`https://<tên miền>/api/v1/suc-khoe` — thử cả Caddy và chứng thư), chứng thư HTTPS còn ít nhất 14 ngày (Caddy tự gia hạn khi còn 30 ngày). Tên miền kiểm là dòng `TEN_MIEN=` của `/etc/banin/van_hanh.env` — chỉ một tên (tên chính); đổi tên chính thì `sudo bash /opt/banin/app/trung_tam/trien_khai/cai_van_hanh.sh <tên mới>` (ghi đè đúng dòng đó, các dòng khác giữ) hoặc sửa tay dòng đó;
- cửa Rust (chỉ khi đã bật — mục 7): `banin-cua` phải đang chạy; không chạy thì báo (Caddy tự gửi thẳng sang Python trong lúc đó);
- đĩa: ≥ 85 % báo, ≥ 95 % báo "SẮP ĐẦY";
- bản sao lưu mới nhất không cũ quá 3 giờ; lần thử khôi phục gần nhất (`thu_khoi_phuc.json`) đạt và không cũ quá 8 ngày (chưa thử lần nào thì không báo);
- khóa mã hóa bản sao lưu (mục 3, đoạn *Khóa mã hóa bản sao lưu*): có, quyền 600, dạng đúng, dấu vân tay bằng `SAO_LUU_VAN_TAY` của `/etc/banin/van_hanh.env` (chưa ghi dòng đó thì nhắc ghi);
- khi Drive giữ bản gốc kho tệp (mục 3): không có tệp nào nằm trên đĩa quá 1 giờ mà chưa lên Drive;
- bản sao máy quản trị (chỉ khi có `/var/lib/banin/kho_tep/.ban_sao/` — mục 3): máy quản trị kéo xong lần gần nhất (`.ban_sao/lan_nhan`) không cũ quá 3 ngày;
- token Drive (khi đã có `/etc/banin/sao_luu_drive.json`): gọi thử Drive một lượt, tối đa 15 phút một lần (kết quả giữ ở `/var/lib/banin-van-hanh/token_drive.json`). Google từ chối token → báo ngay kèm cách cấp lại; lỗi mạng hay Google bận → chỉ báo khi hỏng hai lượt liền; token mới thì thử ngay. Token cấp từ 5 ngày (theo giờ sửa file) → một tin nhắc mỗi ngày, không tính là vấn đề nên không gọi Healthchecks; tắt bằng `NHAC_TOKEN_DRIVE=0` (mục 3).

**Báo về đâu** (người dùng chọn 15/11/2026: ntfy + Healthchecks):

- **ntfy** (báo đẩy về điện thoại, không cần tài khoản): cài app ntfy (Android / iPhone), *Subscribe to topic*, gõ đúng tên chủ đề trong dòng `NTFY_URL` của `/etc/banin/van_hanh.env` (phần sau `https://ntfy.sh/`; xem bằng `sudo cat /etc/banin/van_hanh.env`). Ai biết tên chủ đề thì đọc được tin, nên tin chỉ nói máy chủ có chuyện gì, không có dữ liệu hồ sơ. Vấn đề mới → báo ngay; còn nguyên → nhắc lại mỗi 6 giờ; hết → báo "đã ổn lại" một lần. Thử: `sudo banin-van-hanh bao-thu`.
- **Healthchecks.io** (biết khi **cả máy** chết / mất mạng — máy chết thì không tự báo được): mỗi lần tự kiểm máy chủ gọi đường ping trong `HC_URL`; quá hạn không nghe thấy thì Healthchecks báo (qua email / ntfy tùy cài ở Healthchecks). Có vấn đề thì máy chủ gọi `<HC_URL>/fail` kèm câu báo. Cài: tạo tài khoản miễn phí, tạo một check *Period 5 phút, Grace 10 phút*, chép đường ping (`https://hc-ping.com/<mã>`) vào dòng `HC_URL=` của `/etc/banin/van_hanh.env` (không cần khởi động lại gì). Muốn Healthchecks báo về cùng app ntfy: *Integrations → ntfy*, cùng chủ đề.

**Tự chạy lại và nhật ký:**

- `banin-api`, `banin-tho`: `Restart=on-failure`, `StartLimitIntervalSec=0` (không bao giờ thôi thử); PostgreSQL và Caddy: thêm `Restart=on-failure` bằng tệp `banin.conf` trong `/etc/systemd/system/<dịch vụ>.d/`.
- Nhật ký systemd (cả hai dịch vụ, Caddy, các lượt sao lưu / tự kiểm) trần 1 GB (`/etc/systemd/journald.conf.d/banin.conf`), tự xoay vòng; PostgreSQL ghi `/var/log/postgresql` do logrotate của gói xoay. Xem: `journalctl -u banin-api -n 100`, `journalctl -u banin-sao-luu`, `systemctl list-timers 'banin-*'`.

**Đọc nhật ký theo mã yêu cầu** (28/11/2026 — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 11a). Mỗi trả lời của máy chủ có header `X-Request-Id` (16 chữ số hex); dòng nhật ký lỗi 500, yêu cầu chậm, truy vấn chậm của yêu cầu đó kết thúc bằng `· mã <mã>`:

- Lấy mã: người vận hành bấm **Chép lỗi** trên thông báo lỗi rồi dán gửi quản trị viên (29/11/2026) — nội dung chép gồm câu lỗi, dòng `Mã yêu cầu: <mã>` (khi lỗi do máy chủ trả), giờ báo lỗi và trang đang mở (đường dẫn — có thể có id nội bộ, không có dữ liệu cá nhân); hoặc trong trình duyệt mở công cụ nhà phát triển (`F12`) → *Network* → bấm yêu cầu hỏng → *Response Headers* → `x-request-id`. Người vận hành chỉ có ảnh chụp câu "… mã lỗi ABC123" thì tìm theo mã lỗi 6 ký tự đó — cùng dòng có mã yêu cầu.
- Tìm (`-S today`: từ đầu ngày): `journalctl -u banin-api -S today | grep '<mã>'` (cửa Rust đã bật thì thêm `journalctl -u banin-cua -S today | grep '<mã>'` — cửa đặt mã rồi chuyển sang Python, hai dịch vụ cùng một mã); từ mã lỗi: `journalctl -u banin-api -S today | grep -A40 'lỗi ABC123'` (traceback ngay sau dòng đó).
- Yêu cầu / truy vấn chậm hơn `TRUNG_TAM_CHAM_MS` (mặc định 500 ms, đặt ở `/etc/banin/trung_tam.env`, `0` = tắt; đổi thì khởi động lại `banin-api`): `journalctl -u banin-api -S '-1h' | grep -E 'yêu cầu chậm|truy vấn chậm'`. Dòng chỉ có mẫu tuyến, mã trả lời, thời gian, câu SQL đã che chuỗi và số dài (từ 5 chữ số) — không có tham số, thân hay dữ liệu hồ sơ. Truy vấn chậm có `mã -` là của luồng nền (Google Sheet 5 phút, Báo cáo ngày 23:00).

**Số đo và truy vấn chậm** (29/11/2026 — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 11a). Hai tuyến chỉ quản trị viên, chưa có trang trên bản web:

- Đọc: mở bản web trong trình duyệt bằng tài khoản quản trị, `F12` → *Console*, gõ `await (await fetch('/api/v1/quan-tri/so-do', {headers: {Authorization: 'Bearer ' + localStorage.getItem('banin_web_phien')}})).json()` (đăng nhập bằng mã ghép thì phiên nằm ở `sessionStorage` thay `localStorage`). Đổi `so-do` thành `truy-van-cham` (câu SQL tốn nhiều thời gian nhất, tổng) hay `truy-van-cham?xep=tb&gioi_han=20` (chậm nhất mỗi lần).
- `so-do` cho biết, từ lần khởi động cửa gần nhất: số yêu cầu, số lỗi 5xx, số yêu cầu chậm và độ trễ trung bình / lớn nhất của từng tuyến (mẫu tuyến, không id; độ trễ tính tới lúc máy chủ bắt đầu trả lời, không tới khi gửi hết thân); bể kết nối CSDL (`dang_muon` gần mức tối đa = bể sắp cạn); cổng phiên CSDL (`tu_choi` tăng = lấy kết nối quá hạn — cửa không có cổng chờ nên `dang_cho` luôn 0); hàng việc (`cho`, `cho_lau_nhat_phut`, `qua_han_thue`). Số đo do cửa đếm cho mọi yêu cầu qua cửa (cả tuyến cửa tự trả lời lẫn tuyến nhường Python), ghi xuống PostgreSQL (`so_do_tuyen` / `so_do_meta`) mỗi 60 giây.
- **`kiem-tra` đọc số đo, bảng 10 tuyến chậm nhất mỗi tuần** (PC-1, mặc định tắt — không đặt thì `kiem-tra` như trước): cửa ghi số đo xuống PostgreSQL mỗi 60 giây (bảng `so_do_tuyen` / `so_do_meta` — cần chạy migration mới `25a9fd3e1aa9` trên CSDL thật); mỗi lượt `kiem-tra` (5 phút): lỗi 5xx từ lần kiểm trước ≥ `SO_DO_5XX` (mặc định 5) hay số yêu cầu bị trả 503 vì hết chỗ phiên CSDL ≥ `SO_DO_TU_CHOI` (mặc định 1) → báo ntfy như mọi vấn đề (đặt trong `/etc/banin/van_hanh.env`; `0` = không báo mục đó); lần đầu chỉ ghi mốc. Đầu mỗi tuần (lượt đầu sau 0 giờ thứ Hai, giờ Việt Nam): tin ntfy *Bá Nin: 10 tuyến chậm nhất tuần từ …* — mỗi dòng: tuyến, số lần, trung bình / lớn nhất ms, số chậm, số 5xx. Xem lúc nào cũng được: `sudo banin-van-hanh tuyen-cham` (tuần trước + tuần này tới lượt kiểm gần nhất). Số đếm trong bảng của tiến trình cửa đang chạy, khởi động lại cửa thì `kiem-tra` tự lấy cả ảnh mới làm phần mới (nhận ra tiến trình bằng pid + giờ khởi động). Đường lui cũ: `TRUNG_TAM_SO_DO_TEP=/var/lib/banin/so_do.json` trong `/etc/banin/trung_tam.env` (bản Python ghi tệp) chỉ còn dùng khi CSDL chưa có bảng số đo.
- **Bật `pg_stat_statements`** (một lần; sửa cấu hình PostgreSQL thật và **khởi động lại PostgreSQL** — API báo lỗi CSDL vài giây, chọn lúc vắng; người dùng quyết):
  1. Xem giá trị đang có: `sudo -u postgres psql -tAc 'show shared_preload_libraries'` — rỗng thì đặt như bước 2; có sẵn thư viện khác thì nối thêm, cách nhau dấu phẩy.
  2. `sudo -u postgres psql -c "ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements'"` (ghi vào `postgresql.auto.conf`, không sửa `postgresql.conf`).
  3. `sudo systemctl restart postgresql`, rồi `sudo systemctl status banin-api` (bể kết nối tự bỏ kết nối cũ — `pool_pre_ping`).
  4. `sudo -u postgres psql -d banin -c 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements'` (extension cần quyền postgres; chạy lại `cai_dat.sh` sau khi đã nạp cũng tự làm bước này).
  5. Kiểm: tuyến `truy-van-cham` trả `"bat": true`, hoặc `sudo -u postgres psql -d banin -c 'select count(*) from pg_stat_statements'`.
- Đọc thẳng trên máy chủ (dạng chuẩn hóa, hằng số đã thành `$1`): `sudo -u postgres psql -d banin -c "select round(total_exec_time) as ms, calls, round(mean_exec_time) as tb, left(query, 120) from pg_stat_statements where dbid = (select oid from pg_database where datname = 'banin') order by 1 desc limit 10"`. Đếm lại từ đầu (sau khi sửa một câu chậm): `sudo -u postgres psql -d banin -c 'select pg_stat_statements_reset()'`.
- Tắt: `sudo -u postgres psql -d banin -c 'DROP EXTENSION pg_stat_statements'`, `sudo -u postgres psql -c 'ALTER SYSTEM RESET shared_preload_libraries'`, khởi động lại PostgreSQL.

**Trần bộ nhớ của dịch vụ** (28/11/2026, chưa thử trên máy thật; bảng con số và lý do: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9). `banin-api` 30 % / 40 % RAM, `banin-tho` 40 % / 50 %, `banin-cua` 10 % / 15 %, các lượt theo lịch 25 %. Chạm trần cứng thì nhân giết tiến trình lớn nhất **trong** dịch vụ đó (thường là Chromium in PDF, script Bước 5, LibreOffice); dịch vụ vẫn chạy, lượt đó báo lỗi ([loi-thuong-gap.md](loi-thuong-gap.md) mục 5).

- Đang dùng bao nhiêu: `systemctl status banin-api banin-tho` (dòng `Memory:` kèm mức `high` / `max`), `systemd-cgtop` (xếp theo bộ nhớ: phím `m`), `systemctl show banin-tho -p MemoryCurrent -p MemoryHigh -p MemoryMax`.
- Có bị giết vì chạm trần không: `journalctl -k -b | grep -i oom` (dòng `Memory cgroup out of memory: Killed process … (soffice.bin)`, dòng `oom-kill:` trước nó có `oom_memcg=/system.slice/<dịch vụ>`) và `journalctl -u banin-tho | grep -i oom` (systemd ghi tiến trình con bị giết, dịch vụ chạy tiếp).
- Nới tạm mà không sửa file trong kho (`cap_nhat.sh` chép đè `.service` mỗi lần đổi bản, tệp ghi đè thì giữ): `sudo mkdir -p /etc/systemd/system/banin-tho.service.d`, `printf '[Service]\nMemoryHigh=60%%\nMemoryMax=70%%\n' | sudo tee /etc/systemd/system/banin-tho.service.d/tran-tam.conf`, `sudo systemctl daemon-reload` — trần mới áp cho dịch vụ đang chạy; xem lại bằng lệnh `systemctl show` trên. Xong việc thì `sudo rm` tệp đó rồi `daemon-reload` lại. Phải nới thường xuyên thì sửa con số trong `trung_tam/trien_khai/<dịch vụ>.service` bằng PR, ghi số đo.

## 5. Bảo mật của máy

| Lớp | Hiện trạng (15/11/2026) |
|---|---|
| Tường lửa | Hai lớp chỉ mở 22 / 80 / 443: *Security List* của Oracle (ngoài máy, mở bằng `.thu/oracle/mo_cong.py`) và iptables trong máy (luật `cai_dat.sh` chèn, lưu bằng `netfilter-persistent`). PostgreSQL chỉ nghe `127.0.0.1`, API chỉ nghe `127.0.0.1:8600`. Máy không có địa chỉ IPv6 công khai |
| ssh | Chỉ đăng nhập bằng khóa, mật khẩu tắt, **không vào thẳng root** (`/etc/ssh/sshd_config.d/60-banin.conf`, `cai_van_hanh.sh` kiểm `sshd -t` trước khi nạp). Không cài fail2ban: không có mật khẩu nào để dò, và fail2ban có thể chặn nhầm chính máy quản trị |
| Cập nhật bảo mật | `unattended-upgrades` của Ubuntu chạy hằng ngày; cần khởi động lại (nhân Linux mới) thì máy tự khởi động lại lúc **03:30 giờ Việt Nam** khi không ai đang ssh (`/etc/apt/apt.conf.d/52banin-tu-khoi-dong-lai`) — app mất kết nối khoảng một phút rồi tự nối lại |
| HTTP ra Internet | Caddy: chỉ HTTPS, HSTS một năm, thân yêu cầu ≤ 320 MiB. API (`trung_tam/bao_mat.py`, [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5o): đăng nhập tối đa 10 lần / phút mỗi IP (`429`), thân ≤ 64 MB khi đã đăng nhập (riêng hai tuyến tệp thô/ZIP hồ sơ quét ≤ 300 MB) và ≤ 1 MB khi chưa (`413`), header bảo mật / CSP. Xem IP bị chặn: `journalctl -u banin-api \| grep 'quá giới hạn'`. Nhiều người sau cùng một mạng (một IP công cộng) cùng đăng nhập dồn trong một phút có thể chạm giới hạn — đợi theo số giây máy chủ báo |
| Bí mật trên máy | `/etc/banin/van_hanh.env`: root, 600; `/etc/banin/sao_luu_drive.json`: root:banin, 640 (dịch vụ `banin` đọc, người khác không). CSDL không có mật khẩu (vào qua socket, role trùng người dùng hệ thống) |
| Bản web `https://banin.id.vn/lam-viec/` (từ GĐ9-1, 16/11/2026) | Mở ra Internet; `app.banin.id.vn` (tên app gọi API) cùng máy chủ. Trang có CSP chặt, phiên trình duyệt hạn 7 ngày tính từ lần dùng cuối — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5p. **Bật đăng nhập web** (một lần): thêm `https://banin.id.vn` vào *Authorized JavaScript origins* của client Web trong Google Cloud Console, thêm dòng `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID=<client Web>` (và `TRUNG_TAM_WEB_GOC=https://banin.id.vn` khi tên đó đã chạy) vào `/etc/banin/trung_tam.env`, rồi `sudo systemctl restart banin-api` ([ban-web.md](ban-web.md) mục 4). Thu hồi trình duyệt như mọi thiết bị (loại `web`) |

Đổi cấu hình ssh / tường lửa theo cách có thể khóa mất đường vào máy (đổi cổng ssh, đóng 22, bật fail2ban…) thì giữ một phiên ssh đang mở trong lúc thử bằng phiên thứ hai. Mất hẳn đường vào: *Console connection* trong trang Oracle.

## 6. Trước khi đưa bản lên / khởi động lại

```text
sudo banin-van-hanh dang-chay
```

In các việc đang làm trong hàng đợi (xuất báo cáo Bước 5, Bước 2 thêm thửa vào sổ, ghi sổ theo dõi nền sau khi lưu ở Rà soát, đọc mã bìa Tiếp nhận…) và số kết nối đang mở vào API. Còn việc đang làm thì nên chờ xong: dừng / khởi động lại `banin-tho` giữa chừng (từ 28/11/2026, KT-4) thì việc đang làm bị dừng, trả về hàng đợi ngay và được nhận lại vài giây sau khi dịch vụ chạy lại — nhưng làm lại **từ đầu** (báo cáo Bước 5 kèm hồ sơ có thể mất cả giờ). Việc chỉ treo tới hết hạn thuê (Bước 5: 30 phút) khi tiến trình chết đột ngột (bị giết, mất điện); việc quá hạn thuê hơn 30 phút thì `banin-tho` tự trả về hàng ở lượt quét mỗi phút. Kết nối mở phần lớn là app đang nghe sự kiện — chúng tự nối lại sau vài giây. `dua_len.py` tự hỏi lệnh này trước khi đổi bản và dừng khi còn việc (`--bat-chap-viec` để vẫn đưa lên). Chỉ cài lại phần vận hành (sao lưu, tự kiểm…) mà không đổi bản mã đang chạy: `dua_len.py … --chi-van-hanh` ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9).

**Soát cấu hình** (28/11/2026, `trung_tam/cau_hinh.py`) — chạy trên máy chủ **trước mỗi lần đưa bản lên** và mỗi khi sửa `/etc/banin/trung_tam.env` (sửa xong, trước khi khởi động lại dịch vụ); máy chủ phải đang chạy bản đã có lệnh này:

```text
sudo -u banin bash -c 'set -a; . /etc/banin/trung_tam.env; cd /opt/banin/app && /opt/banin/venv/bin/python -X utf8 -m trung_tam.cau_hinh'; echo "mã thoát $?"
```

In từng biến đang hiệu lực (bí mật che: chuỗi kết nối chỉ hiện máy và tên CSDL, token Drive chỉ hiện đường dẫn + đọc được hay không) rồi hai nhóm:

- `SAI (máy chủ sẽ không khởi động)`, mã thoát `1` — số gõ kèm chữ, thiếu / hỏng chuỗi kết nối. **Không đưa bản lên, không khởi động lại** khi còn dòng nào: `banin-api` sẽ dừng ngay với đúng thông báo đó (`journalctl -u banin-api -n 20`).
- `ĐÁNG NGỜ (máy chủ vẫn chạy nhưng có chức năng hỏng hoặc chạy khác ý)`, mã thoát `2` — hạn phiên ngoài khoảng, địa chỉ gốc sai dạng, token Drive / thư mục không dùng được, tên biến gõ nhầm… **Sửa mọi dòng ĐÁNG NGỜ** rồi chạy lại lệnh; máy chủ không dừng vì chúng nhưng mỗi dòng ghi rõ chức năng đang hỏng. Lúc `banin-api` khởi động, các dòng nặng của nhóm này cũng vào nhật ký thành một khối mức ERROR (`journalctl -u banin-api -p err -n 20`).
- Dòng cuối `Cấu hình hợp lệ.`, mã thoát `0` — đưa bản lên / khởi động lại được.

Bảng biến và danh sách từng nhóm: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 2.

Trước khi đưa một bản có migration: `upgrade()` chỉ thêm (bảng, cột cho phép trống / có mặc định, chỉ mục) — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 6. Bản mới không lên thì `cap_nhat.sh` tự lùi mã về bản đang chạy nhưng không hạ cấu trúc, nên bản đang chạy phải dùng được cấu trúc mới.

### Khi đưa lên hỏng

Từ 28/11/2026 `cap_nhat.sh` kiểm khói bản mới (API + CSDL, cấu trúc đúng head, trang `/lam-viec/`, `banin-tho`) và **tự lùi** khi không đạt. Đọc dòng `cap_nhat: …` cuối cùng mà `dua_len.py` in ra (ngay trên dòng `Dừng: lệnh ssh thoát mã …`). **Mất kết nối giữa chừng** (`Dừng: lệnh ssh thoát mã 255`): script trên máy chủ vẫn chạy tới cùng — chờ vài phút rồi vào máy chủ `sudo tail -n 30 /var/log/banin-cap-nhat.log`, dòng `cap_nhat: …` cuối là kết cục; đừng chạy lại `dua_len.py` khi lượt trước chưa in dòng kết cục (chạy lại thì `cap_nhat.sh` bị khóa một lượt chặn — mã 43, không đổi gì — nhưng `dua_len.py` đã kịp xóa và giải nén lại `/opt/banin/moi`, có thể làm lượt trước hỏng nếu nó còn ở đoạn chuẩn bị).

| Dòng cuối (mã thoát) | Việc cần làm |
|---|---|
| `cap_nhat: bản <mới> đang chạy — …` (0) | Không. |
| `cap_nhat: không thấy thư mục migration sqlx …` / `tên migration lạ: … (cần dạng NNNN_<mô tả>.sql)` / `migration không liền nhau: …` / `không có file migration nào …` / `bản mới phải có số migration sqlx dạng sqlx-NNNN (đang có: …) — chưa đổi gì, bản đang chạy giữ nguyên` (1) | Máy chủ chưa bị đụng. Sửa file migration của bản mới (đặt tên `NNNN_<mô tả>.sql`, số liền nhau từ 0001; KHÔNG sửa file migration đã chạy trên máy chủ — sqlx kiểm checksum), đưa lại. |
| `cap_nhat: hỏng ở dòng <N> trước khi dừng dịch vụ — dịch vụ chưa dừng, mã đang chạy chưa đổi (thư viện trong venv chung có thể đã cài dở)`, hay câu `cap_nhat: không đếm được migration sqlx của bản mới (lỗi in ở trên) — thư viện của bản mới đã cài vào venv chung; dịch vụ chưa dừng, mã đang chạy chưa đổi` (1) | Dịch vụ vẫn chạy bản cũ (tiến trình đang chạy đã nạp thư viện từ trước), nhưng venv chung có thể đã mang thư viện của bản mới: xem lỗi in ngay trên, sửa, **đưa lại sớm** — đừng khởi động lại dịch vụ trong lúc chờ. |
| `cap_nhat: ĐÃ TỰ LÙI — bản <cũ> đang chạy lại — …` (41) | Máy chủ đã phục vụ lại bằng bản cũ, bản cũ đã qua kiểm khói. Lý do ở dòng `cap_nhat: bản <mới> KHÔNG LÊN — …`; xem `journalctl -u banin-api -u banin-tho -n 100` và mã bản hỏng ở `/opt/banin/hong`. Có dòng `CẢNH BÁO — cấu trúc CSDL đã nâng lên bản <sqlx-NNNN> (trước: <sqlx-NNNN>) và không hạ lại; bản cũ chạy trên cấu trúc mới`: migration đã chạy, bản cũ đang dùng cấu trúc mới — thử nhanh các trang chính; bản cũ lỗi vì cấu trúc thì sửa gấp bản mới rồi đưa lại (không còn cách hạ cấu trúc — xem [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9, đoạn *Lùi về bản cũ hơn một migration*). Trong lúc đó `cap_nhat.sh kiem-khoi` trên bản cũ báo KHÔNG ĐẠT ở phép so cấu trúc — đúng như vậy, không phải lỗi mới. Có dòng `CẢNH BÁO — chưa lùi được bộ Rust …`: chạy `sudo banin-van-hanh rust lui`. |
| `cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — …` (42) | **Máy chủ đang không phục vụ đủ.** Bốn dạng: `không chuyển được bản đang chạy sang /opt/banin/cu (…); bản mới CHƯA lên, đã chạy lại dịch vụ với bản đang ở /opt/banin/app` (bản cũ còn nguyên và đã được chạy lại — chạy `cap_nhat.sh kiem-khoi`; đạt thì máy chủ đang phục vụ, chỉ cần tìm vì sao không đổi tên được thư mục: đĩa đầy, quyền); `chưa có bản cũ …` (lần đưa lên đầu — bản mới hỏng nằm ở `/opt/banin/app`); `không đổi được thư mục …` (dịch vụ đang dừng — `ls -l /opt/banin`, đưa tay thư mục `cu` về tên `app` rồi `sudo systemctl restart banin-api banin-tho`); `đã đổi về bản <cũ> nhưng nó cũng không qua kiểm khói (<lý do>)` (bản cũ ở `app`: API không trả lời, hay API trả lời mà `banin-tho` không chạy / chết lặp). `journalctl -u banin-api -u banin-tho -n 100` để biết vì sao. Thường gặp: CSDL không chạy (`systemctl status postgresql`), `/etc/banin/trung_tam.env` sai, thư viện (dòng `CẢNH BÁO — chưa cài lại được thư viện của bản cũ`). Sửa xong `sudo systemctl restart banin-api banin-tho`, rồi `sudo bash /opt/banin/app/trung_tam/trien_khai/cap_nhat.sh kiem-khoi`. Không sửa được tại chỗ: đưa một bản đã biết chạy tốt lên bằng `dua_len.py` (kèm `--bat-chap-viec` nếu hàng đợi còn việc treo). |
| `cap_nhat: đang có một lượt cập nhật khác chạy — lượt này không làm gì; …` (43) | Lượt trước còn chạy (thường là sau một lần mất kết nối). Không đổi gì. `sudo tail -f /var/log/banin-cap-nhat.log` tới khi thấy dòng kết cục của lượt đó, rồi mới quyết có đưa lại không. Không còn `cap_nhat.sh` nào chạy (`pgrep -af cap_nhat.sh` không ra gì) mà vẫn báo vậy: `sudo lslocks | grep banin-cap-nhat` chỉ ra tiến trình còn giữ khóa. |
| `cap_nhat: CẢNH BÁO — bản <mới> đang chạy nhưng cai_van_hanh.sh hỏng …` (1) | Bản mới đang phục vụ; phần vận hành (sao lưu, tự kiểm) còn theo bản trước. Xem lỗi in ngay trên, rồi `dua_len.py … --chi-van-hanh`. |

Chỉ kiểm khói bản đang chạy, không đổi gì: `sudo bash /opt/banin/app/trung_tam/trien_khai/cap_nhat.sh kiem-khoi` (`kiểm khói ĐẠT …` / `kiểm khói KHÔNG ĐẠT …: <lý do>`).

Tự lùi không trả lại: cấu trúc CSDL, công tắc Rust (vốn không đổi khi đưa bản), phần vận hành (chưa đổi). Nó trả lại mã, đơn vị systemd, thư viện Python (khi bản mới đổi file thư viện) và bộ Rust (khi lượt đó vừa cài bộ mới). Một lượt bị ngắt hẳn (mất điện, script bị giết) rồi chạy lại: bản dở không thay được bản tốt ở `/opt/banin/cu` (tệp dấu `DA_KIEM_KHOI`). Chi tiết từng bước: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9.

### Trước lượt đưa lên đầu tiên có script tự lùi — kiểm tay trên máy chủ (chỉ đọc)

Bản đang chạy trên máy chủ còn `cap_nhat.sh` cũ, và bốn phép kiểm khói chưa từng chạy trên máy thật. Trước khi đưa bản có script mới lên, vào máy chủ kiểm (không lệnh nào dưới đây đổi gì):

1. Chép `trung_tam/trien_khai/cap_nhat.sh` mới lên `/tmp` rồi `sudo bash /tmp/cap_nhat.sh kiem-khoi` — phải in `kiểm khói ĐẠT` trên bản đang chạy tốt. Không đạt mà máy chủ vẫn phục vụ bình thường thì phép kiểm sai với máy này: báo lại để sửa script trước (đưa lên lúc đó sẽ bị lùi nhầm — vẫn an toàn vì bản cũ chạy lại, nhưng gián đoạn chừng một phút và bản mới không lên).
2. `systemctl show -p NRestarts banin-api banin-tho` in ra hai dòng `NRestarts=<số>` (systemd của máy có thuộc tính này); số đang tăng dần theo thời gian nghĩa là có dịch vụ đang chết lặp — xử lý trước.
3. `sudo grep TRUNG_TAM_WEB_GOC /etc/banin/trung_tam.env` — không có dòng nào, hoặc đúng một địa chỉ gốc dạng `https://<tên miền>` (không đường dẫn phía sau). Dạng khác thì phép kiểm trang `/lam-viec/` không gọi đúng tên.
4. Thời gian khởi động thật so với hạn 40 giây: `journalctl -u banin-api | grep -E "Started|Uvicorn running" | tail -n 10` — khoảng cách giữa hai dòng của mỗi lượt khởi động gần đây phải nhỏ hơn hạn nhiều lần; sát hạn thì nới `HAN_GIAY` trong script trước.
5. `cat /opt/banin/app/BAN /opt/banin/cu/BAN` — cả hai thư mục có tệp `BAN` (câu báo khi lùi lấy mã bản ở đó); thiếu `cu` thì lượt này hỏng sẽ không có gì để lùi về.
6. Tránh đưa lên vào phút 05–15 mỗi giờ (sao lưu ra Drive đang chạy, máy 2 nhân bận) và lúc `sudo banin-van-hanh dang-chay` còn việc.
## 7. Phần Rust: bật / tắt / lùi

Các phần Rust ([kế hoạch](ke-hoach-rust.md), mã ở `rust/`) nằm sẵn trên máy chủ ở trạng thái **tắt** — riêng phủ danh sách phân loại bật từ 22/11/2026 (có nhị phân thì dùng, như trước nay). Bật / tắt / lùi từng phần bằng một lệnh `banin-van-hanh rust …`, không phải đưa bản mới. Mã: `trung_tam/trien_khai/van_hanh.py` (phần `rust`), `cap_nhat.sh`, `banin-cua.service`.

**Đưa bộ Rust lên** (máy quản trị, cùng lúc đưa bản mã):

```text
python trung_tam/trien_khai/dua_len.py ubuntu@<IP> --khoa .secrets/oracle_vps --rust-ci            # bộ của CI, đúng cây rust/ của bản đưa lên
python trung_tam/trien_khai/dua_len.py ubuntu@<IP> --khoa .secrets/oracle_vps --rust-ci --chi-in   # chỉ in các bước, không gọi máy chủ / GitHub
python trung_tam/trien_khai/dua_len.py ubuntu@<IP> --khoa .secrets/oracle_vps --rust-ci --rust-ci-repo <tài khoản phụ>/<repo>   # bộ dựng ở kho phụ
```

**Bản web đi kèm mọi lượt đưa lên** (#1676, 28/12/2026): `ui/web/dist` không còn trong kho — `dua_len.py` tự tải artifact `banin-dist-<mã cây ui/web/>` của workflow *Dựng dist* đúng bản đưa lên bằng `gh` (kiểm nguồn gốc lần chạy + sha256), gửi kèm gói riêng; chưa có artifact thì dừng trước khi gửi gì, chạy lại workflow trên `main` rồi thử lại hoặc dựng tay rồi thêm `--dist ui/web/dist`. Cần `gh` đã đăng nhập đọc được kho (như `--rust-ci`). Lùi về bản cũ trước #1676: `dist` đã commit trong bản đó, gói kèm như cũ.

Bản Rust của script này (24/11/2026, mặc định tắt): `banin dua-len <cùng tham số>` — cùng câu in, mã thoát, cùng lệnh ssh / scp / gh gửi đi; bật cho chính `dua_len.py` bằng `BANIN_LENH_RUST=dua-len` + `BANIN_LENH_RUST_TEP=<banin.exe>` (dạng bản Rust chưa chắc thì nó nhường, bản Python chạy — [rust/README.md](../rust/README.md) mục *Đưa bản lên, phát hành app*). `phat_hanh_app.py` / `phat_hanh_android.py` cũng vậy (`banin phat-hanh-app`, `banin phat-hanh-android`). Phát bản app cho máy thử trước (`phat_hanh_app.py --kenh thu`) rồi đưa lên mọi máy (`--len-on-dinh`): [app-windows.md](app-windows.md) mục 5d, *Kênh thử*.

- CI (`.github/workflows/arm64.yml` — từ 28/11/2026 tách khỏi `rust.yml` — trên máy `ubuntu-24.04-arm`) dựng bộ khi chạy tay workflow trên `main` (`gh workflow run arm64.yml --ref main`, thêm `-R <tài khoản phụ>/<repo>` khi kho chính hết hạn mức Actions — kho phụ: [bao-tri.md](bao-tri.md) mục 3b): ba nhị phân musl tĩnh `banin`, `banin-may-chu`, `banin-phu-phan-loai`, module `libbanin_loi.so` (glibc, Python 3.12), bộ ca `ca/` để chạy lại trên máy chủ, `NGUON` (commit, mã cây `rust/`, lần chạy), `SHA256SUMS`; chạy thử ngay trên máy ARM64 đó rồi để ở mục Artifacts 90 ngày với tên `banin-rust-oracle-<12 ký tự đầu mã cây rust/>`.
- `--rust-ci` tính mã cây `rust/` của `--ban` (`git rev-parse <bản>:rust`), tải artifact cùng tên của lần chạy mới nhất trên `main` bằng `gh` (phải `gh auth login` một lần) — chỉ nhận lần chạy `push` / chạy tay của `arm64.yml` trên `main` trong chính kho có artifact (không nhận artifact của PR, kể cả PR từ fork có nhánh tên `main`), `commit` trong `NGUON` phải trùng commit của lần chạy — rồi kiểm sha256 từng file và mã cây trong `NGUON`; sai chỗ nào thì **dừng, chưa đưa gì**. Bộ chỉ có sau khi chạy tay `arm64.yml` trên `main` (máy ARM của GitHub, tính phí). Kho có bộ: mặc định kho của thư mục dự án; `--rust-ci-repo OWNER/REPO` lấy ở kho khác (kho phụ — đẩy `main` sang trước, phải cùng commit). `gh` dùng tài khoản đang chọn: tài khoản đó phải đọc được kho kia (cộng tác viên, hay `gh auth switch -u <tài khoản phụ>`, hay `GH_TOKEN=<token>` cho riêng lệnh đó; không lưu token trong kho). Bộ cũ do `rust.yml` dựng (trước 28/11/2026) không tải tự động nữa — tải tay rồi `--rust-ci <thư mục>`. Chưa có bộ (chưa bấm chạy, hết hạn, máy chưa có `gh`) thì báo và vẫn đưa phần Python, máy chủ giữ bộ Rust đang có. Bộ đã tải tay: `--rust-ci <thư mục>`. Cách cũ `--rust <banin-phu-phan-loai>` vẫn dùng được (phần Rust khác mượn của bản đang có).
- Trên máy chủ, `cap_nhat.sh` gọi `rust cai /opt/banin/moi/rust --ma /opt/banin/moi` (thêm `--sha256 <sha256>` khi gửi bằng `--rust`) **trước khi dừng dịch vụ** — qua lệnh `banin-van-hanh` khi bản Rust của chính lệnh đó đã bật (mục dưới), không thì `van_hanh.py` của bản mới: kiểm lại sha256, dựng bản ở `/opt/banin/rust/.moi`, chạy thử (như `rust kiem` dưới) bằng người dùng `banin`, rồi mới đổi liên kết `hien_tai` (bản vừa thôi dùng → `truoc`, bản cũ hơn bị xóa). Hỏng ở bước nào thì giữ bản đang dùng, vẫn đưa phần Python lên và in `cap_nhat: CẢNH BÁO — bộ Rust gửi kèm KHÔNG cài` ở cuối. Cùng bản đang dùng thì bỏ qua (không chạy thử lại). Mỗi lần đổi bản, `rust chuan-bi` ghi lại `rust.env` (đường dẫn mới, **công tắc giữ nguyên**) và `banin-cua` chỉ được khởi động lại khi đang chạy.

| Trên máy chủ | Là gì |
|---|---|
| `/opt/banin/rust/<bản>/` | Một bộ: nhị phân, `libbanin_loi.so`, `ca/`, `NGUON`, `SHA256SUMS`. Tên = 12 ký tự đầu commit nguồn; `phu-<sha256>` = một nhị phân gửi bằng `--rust` (hay nhị phân cũ trước 23/11/2026, `rust chuan-bi` tự chuyển sang) |
| `/opt/banin/rust/hien_tai`, `truoc` | Liên kết tới bản đang dùng / bản trước. Mọi đường dẫn trong cấu hình đi qua `hien_tai` |
| `/opt/banin/rust/banin-phu-phan-loai` | Liên kết tới `hien_tai/banin-phu-phan-loai` — đường mặc định cũ trong `trung_tam/phan_loai_sheet.py` |
| `/etc/banin/rust.env` | Biến của `banin-api`, `banin-tho` (và hai timer Drive); systemd đọc **sau** `trung_tam.env` nên dòng ở đây thắng. Lần đầu lấy công tắc đã đặt trong `trung_tam.env` (nếu có) để không âm thầm đổi gì; từ đó chỉnh ở đây |
| `/etc/banin/cua_tuyen.txt` | Công tắc từng tuyến của cửa (`BANIN_CUA_TUYEN`, [rust/README.md](../rust/README.md) mục *Cửa máy chủ*); `rust bat cua` tạo với dòng `so *` khi chưa có, không đè |
| `banin-cua.service` | Cửa `banin-may-chu` ở `127.0.0.1:8602`, chuyển tiếp sang Python `8600`. Cài theo mỗi lần đổi bản nhưng **không bật** |

| Phần | Tệp | Công tắc | Bật (mặc định) | Khởi động lại |
|---|---|---|---|---|
| `phu` — phủ danh sách phân loại | `banin-phu-phan-loai` | `TRUNG_TAM_PHU_RUST` (`0` = tắt) | đường dẫn `hien_tai/…` (đang bật) | `banin-api` |
| `lenh` — lệnh `banin` (Bước 0 của máy làm việc, Bước 1 / 2 / 5 của máy chủ); `kho-drive` — timer `banin-kho-drive` / `banin-muc-luc` chạy `banin-may-chu kho-drive` | `banin` (`kho-drive`: `banin-may-chu`) | `BANIN_LENH_RUST` | `buoc-0`, hay danh sách `buoc-0,buoc-1,buoc-2,buoc-5,bao-cao-ngay,tinh-trang,kho-drive,drive-sheet,lich-bao-cao-ngay` (`drive-sheet`: luồng nền Sheet của `banin-api`; `lich-bao-cao-ngay`: phần cập nhật của lịch Báo cáo ngày 23:00 trong `banin-api` — cả hai `systemctl restart banin-api` sau khi đổi; đã bật timer của mục 8 thì timer đọc lại mỗi lượt, không phải khởi động lại) | `banin-tho` (timer kho Drive đọc lại mỗi lượt) |
| `loi` — lõi nghiệp vụ | `libbanin_loi.so` | `BANIN_LOI_RUST` | `so` (Python trả lời, Rust chạy kèm ghi chỗ lệch) hay `1` | `banin-api`, `banin-tho` |
| `don` — đơn / Thông báo Word | `libbanin_loi.so` | `BANIN_DON_RUST` | `so` hay `1` | `banin-api`, `banin-tho` |
| `cua` — cửa trước API | `banin-may-chu` | Caddyfile + `banin-cua` | — | `banin-cua`, nạp lại Caddy |
| `quan-tri` — lệnh `banin-quan-tri` (mục 2) | `banin-may-chu` (lệnh con `quan-tri`) | `BANIN_QUAN_TRI_RUST` | `1` (dạng bản Rust không làm — `nhap-*`, trợ giúp, tham số lạ — thì bản Python) | — (vỏ đọc công tắc mỗi lần chạy) |
| `viec` — vòng nhận việc của máy làm việc (`banin-tho`) | `banin-may-chu` (lệnh con `lam-viec`) | `BANIN_VIEC_RUST` | `1` (bản Rust nhận việc; thân từng việc — Bước 1 / 2 / 5, ghi sổ nền — vẫn do bản Python làm) | `banin-tho` |
| `lich` — cả lượt 23:00 Báo cáo ngày của timer `banin-bao-cao-ngay` (mục 8) | `banin-may-chu` (lệnh con `lich-nen`) | `BANIN_LICH_RUST` | `1` (cập nhật từng địa bàn, Google Sheet, khóa lượt bằng Rust; địa bàn / phần nó nhường thì bản Python) | — (vỏ đọc công tắc mỗi lượt; chỉ có tác dụng khi timer đã bật) |

```text
sudo banin-van-hanh rust trang-thai                   # bản đang dùng / bản trước, công tắc từng phần, Caddy đang trỏ đâu
sudo banin-van-hanh rust bat loi                      # = so; "bat loi 1" để bản Rust trả lời
sudo banin-van-hanh rust bat lenh buoc-0,tinh-trang
sudo banin-van-hanh rust tat loi
sudo banin-van-hanh rust bat cua                      # tat cua: trả Caddy về Python ngay
sudo banin-van-hanh rust kiem                         # chạy thử bản đang dùng (--thu-muc <bản khác>, --ma <thư mục mã>), mã thoát 1 khi hỏng
sudo banin-van-hanh rust lui                          # về bản trước
```

- **Bật** một phần thì chạy thử đúng phần đó trước (hỏng thì không bật), ghi `rust.env`, khởi động lại đúng dịch vụ ở bảng trên. **Tắt** chỉ ghi và khởi động lại. Lệnh nào phải khởi động lại `banin-tho` mà còn việc đang làm (mục 6) thì dừng trước khi đổi gì — chờ xong hoặc thêm `--bat-chap-viec`. Khởi động lại `banin-api` làm app đang nghe sự kiện nối lại sau vài giây.
- **Cửa:** `rust bat cua` chạy `banin-cua`, chờ `/api/v1/suc-khoe` qua cổng 8602 trả lời (20 giây; không thì tắt lại, Caddy chưa đổi; Caddy không nhận cấu hình mới cũng tắt lại cửa), rồi thay dòng `reverse_proxy 127.0.0.1:8600` trong Caddyfile bằng khối `reverse_proxy 127.0.0.1:8602 127.0.0.1:8600` + `lb_policy first` + kiểm sức khỏe 5 giây một lần (`caddy validate` trước; nạp lại hỏng thì trả Caddyfile cũ — bản trước giữ ở `Caddyfile.truoc-rust`). Cửa chết hay không qua kiểm sức khỏe thì Caddy tự gửi thẳng sang Python, `kiem-tra` báo ntfy. Kiểm sức khỏe của cả hai đích đều là `/api/v1/suc-khoe` của Python (qua cửa hay thẳng): Python báo hỏng (CSDL không tới được) hay quá 3 giây chưa trả lời thì Caddy coi cả hai đích hỏng và trả 503 cho mọi yêu cầu tới lượt kiểm đạt sau (5 giây một lần) — xem `banin-api`; `rust tat cua` đưa Caddy về gửi thẳng như trước. Mặc định `so *`: Python trả lời mọi tuyến, Rust chạy kèm và ghi `LỆCH …` vào `journalctl -u banin-cua`; mở dần từng tuyến cho Rust bằng dòng `rust …` trong `cua_tuyen.txt` (đọc lại trong một giây). `rust tat cua` trả Caddyfile về Python **trước** rồi mới dừng `banin-cua`. Chạy lại `dua_len.py --cai-dat` ghi lại Caddyfile; `cai_dat.sh` tự trỏ lại vào cửa khi `banin-cua` đang bật.
- **Lùi bản:** `rust lui` đổi `hien_tai` ↔ `truoc`, khởi động lại dịch vụ đang nạp module (`loi` / `don` bật), `banin-tho` khi `viec` bật và `banin-cua` (đang chạy); phủ phân loại và lệnh `banin` gọi nhị phân mỗi lần nên không cần. Tắt hẳn một phần thì dùng `rust tat`, không cần lùi.
- **Tự kiểm** (`rust kiem`; `rust cai` và `rust bat` chạy cùng các bước, bằng người dùng `banin`): sha256 từng file; `banin --help`, `banin buoc-0 --help`; `thu_rust.py` (phủ phân loại trùng bản Python trên file giả); nạp `libbanin_loi.so` bằng Python của máy (`/opt/banin/venv`, phải ≥ 3.12) rồi `ca/ca.py so` chạy lại mọi ca chuẩn; bật `banin-may-chu` ở một cổng trống trước API đang chạy, `/api/v1/suc-khoe` phải 200 và `/api/v1/web/ban` do Rust trả lời (API không chạy thì bỏ qua bước này).
- **Xem lệch / lùi về Python:** `journalctl -u banin-api -u banin-tho | grep -E "lõi Rust lệch|dùng bản Python|không nạp được lõi Rust"`, `journalctl -u banin-cua | grep LỆCH`.

### Thứ tự bật đề xuất

Bật **từng phần một**, ngoài giờ, mỗi phần chạy vài ngày không lệch mới sang phần sau; phần nào lạ thì tắt riêng phần đó (`rust tat <phần>`), các phần khác giữ.

| # | Phần | Bật | Kiểm | Quay lui |
|---|---|---|---|---|
| 1 | `cua` chế độ so | `rust bat cua` (`cua_tuyen.txt` = `so *`: Python trả lời mọi tuyến) | `journalctl -u banin-cua \| grep LỆCH` không có dòng mới; `rust trang-thai` thấy Caddy trỏ 8602 | `rust tat cua` (Caddy về 8600 trước) |
| 2 | `cua` mở tuyến | thêm dòng `rust <tuyến>` vào `cua_tuyen.txt` từng tuyến đã sạch lệch ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 10) | như trên, thêm thử trang dùng tuyến đó | xóa dòng `rust <tuyến>` (hiệu lực trong một giây) |
| 3 | `lenh` | `rust bat lenh buoc-0`, rồi `rust bat lenh buoc-0,buoc-1,buoc-2,buoc-5` | việc Bước 0 / 1 / 2 / 5 xong như trước, file ra cùng dòng; `journalctl -u banin-tho \| grep "chạy bản Python"` (bật mà thiếu nhị phân); đếm lần nhường: thêm tay `BANIN_LENH_NHUONG=/var/lib/banin/lenh_nhuong.txt` vào `rust.env` (tệp người dùng `banin` ghi được — không đặt ở `/tmp`: dịch vụ có `PrivateTmp`) rồi `systemctl restart banin-tho` | `rust tat lenh` hay `rust bat lenh <danh sách bớt>` |
| 4 | `loi`, `don` chế độ so | `rust bat loi`, `rust bat don` (= `so`) | `journalctl -u banin-api -u banin-tho \| grep "lõi Rust lệch"` | `rust tat loi` / `rust tat don` |
| 5 | `loi`, `don` Rust trả lời | `rust bat loi 1`, `rust bat don 1` | như trên, thêm thử Rà soát / in đơn | về `so` (`rust bat loi`) hay `rust tat loi` |
| 6 | `quan-tri` | `rust bat quan-tri` (lúc nào cũng được — không khởi động lại gì) | `sudo banin-quan-tri thiet-bi` in như trước; thêm / khóa thử một Gmail rồi xem dòng nhật ký trong app | `rust tat quan-tri` |
| 7 | `viec` | `rust bat viec` (khởi động lại `banin-tho`: lúc không còn việc đang làm) | `journalctl -u banin-tho` có dòng `lam-viec: nhận việc …`; việc Bước 1 / 2 / 5 và ghi sổ nền xong như trước | `rust tat viec` |
| 8 | `lich` | sau khi `banin-bao-cao-ngay.timer` đã bật và chạy ổn một đêm bằng bản Python (mục 8): `rust bat lich` | sáng hôm sau `journalctl -u banin-bao-cao-ngay -S yesterday` có `Báo cáo ngày tự động: xong x/y địa bàn` và không có `banin-lich-nen: … chạy bản Python`; trang Báo cáo ngày ghi "máy chủ trung tâm (tự động lúc 23:00)"; Google Sheet mang bản mới | `rust tat lich` (timer chạy lại bản Python từ lượt kế) |

- `viec`: `banin-tho.service` chạy vỏ `trung_tam/trien_khai/banin-lam-viec` — không bật thì `python -m trung_tam.lam_viec` như trước; bật thì `banin-may-chu lam-viec` nhận việc (cùng câu SQL, cùng sự kiện `viec` như bản Python) rồi giao từng việc cho `python -m trung_tam.lam_viec --viec <id> --lan <n>` và chờ xong (một việc một lúc). Bản Rust thoát 75 (thiếu `TRUNG_TAM_KHO_TEP`, tham số lạ) hay bản Rust hiện tại chưa có lệnh con `lam-viec` (bản cũ — vỏ hỏi `lam-viec --help` trước, phải trả 75) thì vỏ chạy bản Python. Dịch vụ dừng giữa chừng: việc hết hạn thuê rồi được nhận lại, như trước.
- `lich`: ba dịch vụ của mục 8 chạy vỏ `trung_tam/trien_khai/banin-lich-nen <việc>` — không bật thì `python -m trung_tam.lich_nen <việc>` như trước; bật thì `bao-cao-ngay` chạy `banin-may-chu lich-nen bao-cao-ngay` (hai việc Sheet bản Rust nhường ngay → bản Python, công tắc của chúng vẫn là `drive-sheet` của `lenh`). Bản Rust thoát 75 (kho tệp / `TRUNG_TAM_DB_URL` thiếu hay lạ, CSDL không tới được — trước khi ghi gì) hay bản Rust hiện tại chưa có lệnh con `lich-nen` (vỏ hỏi `lich-nen --help` trước, phải trả 75) thì vỏ chạy bản Python. Địa bàn bản Rust nhường (tệp không còn trên đĩa, dạng chưa chắc làm trùng) thì nó gọi `python -m trung_tam.lich_nen bao-cao-ngay --dia-ban <id>` ngay tại chỗ, đúng thứ tự; mỗi lần gọi tối đa 10 phút (quá thì dừng, ghi lỗi địa bàn đó, làm tiếp). Phần đưa lên Google Sheet theo công tắc của các lượt Sheet nền: bằng Rust chỉ khi `lenh` có `drive-sheet`, không thì (hay khi phần đó nhường) bản Python `--sheet <id>`. Nhật ký mang tên việc (`SyslogIdentifier=banin-<việc>`).
- `lenh` đi qua `scripts/lenh_rust.py` ở mọi chỗ máy chủ gọi script Bước 0 / 1 / 2 / 5: việc `lam_viec` (Bước 1, Bước 2, báo cáo Bước 5), máy làm việc (Bước 0), và Bước 5 `--chi-cap-nhat-so` của sổ theo dõi nền khi đi đường cũ (`TRUNG_TAM_SO_NEN_CU=1`). Đường mặc định của sổ nền (thẳng trên CSDL, từ 22/11/2026) gọi hàm của Bước 5 ngay trong tiến trình Python nên **không** đổi theo `buoc-5`. Lệnh Rust gặp dạng chưa chắc làm trùng thì nhường (mã 75) — bản Python chạy cùng tham số, việc không hỏng.
- Bộ Rust bị lỗi chung (sau một lần đưa bản): `rust lui` về bộ trước, mọi công tắc giữ nguyên.

### OCR cho cửa: khoanh vùng đọc mã bằng `banin-ocr` (chuẩn bị, chưa cài trên máy chủ thật)

Tuyến khoanh vùng đọc mã của trang Tiếp nhận (`POST …/trang/{id}/doc-vung`) có bản Rust chạy `banin-ocr` trên máy chủ (GĐ G của [ke-hoach-rust.md](ke-hoach-rust.md); cách làm: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục *Khoanh vùng đọc mã qua cửa*). `banin-ocr` phải dựng **đích gnu** (nạp onnxruntime động — bộ musl tĩnh của máy chủ không nạp được), trên máy Linux ARM64 có cargo: trong `rust/` dựng bản phát hành nhị phân `banin-ocr` của gói `ocr` (lệnh đầy đủ ở đầu `trung_tam/trien_khai/cai_ocr.sh`) → `target/release/banin-ocr` (chưa nằm trong bộ Oracle của `arm64.yml`).

Cài (01/12/2026: script đã viết, **chưa chạy trên máy chủ thật**): chép tệp lên máy chủ rồi `sudo bash /opt/banin/app/trung_tam/trien_khai/cai_ocr.sh <tệp banin-ocr>` — script kiểm tệp là ARM64 liên kết động, tải wheel `onnxruntime` (aarch64) và `rapidocr` đúng bản ghim của `constraints.txt` bằng pip download (không cài vào Python của máy), lấy `libonnxruntime.so*` + thư mục mô hình vào `/opt/banin/ocr/`, chạy thử nạp mô hình (hỏng thì dừng, không đổi cấu hình), rồi ghi `BANIN_CUA_OCR`, `BANIN_CUA_OCR_ORT`, `BANIN_CUA_OCR_MO_HINH` vào `/etc/banin/trung_tam.env` và khởi động lại `banin-cua`. Bật tuyến: dòng `rust` của tuyến trong `cua_tuyen.txt` như mọi tuyến ghi (mục 7). Chưa đặt ba biến thì cửa nhường tuyến này cho Python; đặt mà `banin-ocr` không chạy được thì người dùng nhận 409 "chưa cài RapidOCR" và gõ mã tay — gỡ ba dòng trong `/etc/banin/trung_tam.env` rồi `systemctl restart banin-cua` để về Python. Mỗi lần đọc là một tiến trình con (nạp mô hình mỗi lần; đỉnh ~195 MB mỗi lượt đo trên Windows x86, tối đa 2 lượt cùng lúc — tính vào giới hạn bộ nhớ của dịch vụ `banin-cua`). **Đo thời gian nạp lạnh trên Oracle trước khi bật**: một lượt phải xong dưới 12 giây (hạn của cửa, nằm trong hạn 15 giây của tuyến ghi) — quá hạn thì mỗi lần đọc bị giết rồi Python đọc lại. `cai_ocr.sh` kiểm sha256 của wheel `onnxruntime` / `rapidocr` theo bảng băm ghi trong script (nâng bản ghim ở `constraints.txt` thì sửa bảng, không thì script dừng).

### Bản Rust của chính lệnh `banin-van-hanh`

Lệnh `banin-van-hanh` (sao lưu, khôi phục, tự kiểm, `dang-chay`, `bao-thu`, phần `rust` ở trên) có bản Rust cùng lệnh, tham số, câu in, mã thoát, file trạng thái (`rust/crates/van_hanh`, [rust/README.md](../rust/README.md) mục *Vận hành máy chủ*). **Mặc định máy chủ chạy bản Python**; bản Rust gọi Drive bằng HTTPS của chính nó (crate `google`: rustls + graviola, gốc tin cậy nhúng — từ 25/11/2026), ntfy / Healthchecks qua `curl` và hạn chứng thư qua `openssl` của máy (Ubuntu có sẵn).

```text
# máy quản trị: dựng nhị phân musl ARM64 (lệnh ở rust/README.md mục Vận hành máy chủ) rồi chép lên
scp -i .secrets/oracle_vps <thư mục dựng>/aarch64-unknown-linux-musl/release/banin-van-hanh ubuntu@<IP>:/tmp/
# máy chủ: bật (thử chạy nhị phân trước — không chạy được thì giữ nguyên), rồi xem
sudo bash /opt/banin/app/trung_tam/trien_khai/cai_van_hanh.sh --rust /tmp/banin-van-hanh
sudo banin-van-hanh kiem-tra && sudo banin-van-hanh rust trang-thai
# quay lại bản Python
sudo bash /opt/banin/app/trung_tam/trien_khai/cai_van_hanh.sh --python
```

- `--rust` chép nhị phân vào `/opt/banin/van_hanh/banin-van-hanh-rust`; vỏ `/usr/local/bin/banin-van-hanh` chạy nó trước, nó thoát mã 75 (dòng lệnh nó không nhận chắc: `-h`, viết tắt tùy chọn, thiếu tham số…) thì chạy bản Python cùng tham số. Ba timer (sao lưu mỗi giờ, thử khôi phục Chủ nhật, tự kiểm 5 phút) gọi qua vỏ nên đổi theo ngay, không phải khởi động lại gì. `cap_nhat.sh` (mỗi lần đưa bản) gọi `cai_van_hanh.sh` không tham số: giữ lựa chọn đang có. Khi bản Rust đã bật, `rust cai` và `rust chuan-bi` trong `cap_nhat.sh` cũng chạy qua vỏ (bản Rust; nhường thì bản Python **đã cài**); chưa bật hay chưa có lệnh (lần cài đầu) thì `cap_nhat.sh` gọi thẳng `van_hanh.py` của bản mới như trước — vỏ khi đó vẫn trỏ `van_hanh.py` của bản cũ tới cuối lượt. `cap_nhat.sh` không thay nhị phân `banin-van-hanh-rust`: đổi mã `rust/crates/van_hanh` thì dựng và chép lại bằng `--rust` như trên — chưa chép thì `rust cai`, `rust chuan-bi` trong `cap_nhat.sh` và ba timer vẫn chạy theo nhị phân đang cài, kể cả khi bản mới đã sửa `van_hanh.py`. Dòng cuối của `cai_van_hanh.sh` in bản đang dùng.
- Mã hóa bản sao lưu (mục 3, đoạn *Khóa mã hóa bản sao lưu*): bản Rust dựng từ 29/11/2026 mã hóa / giải mã cùng dạng tệp, cùng khóa với bản Python (lệnh `khoa` chỉ bản Python có — bản Rust nhường). Nhị phân `banin-van-hanh-rust` dựng **trước** đó vẫn tải bản dump **thô** lên Drive và đưa thẳng bản `.enc` vào `pg_restore` khi thử khôi phục: đưa bản có mã hóa lên mà bản Rust đang bật thì dựng nhị phân mới và chép bằng `--rust` **trước** (hay cùng lượt, trước khi timer sao lưu kế chạy) — hoặc `--python` trước rồi mới đưa bản lên. Bản Rust mới cũng báo `kiem-tra` về khóa / lần thử khôi phục như bản Python.
- Hai bản dùng chung file trạng thái trong `/var/lib/banin-van-hanh/` (nhịp báo, token Drive, lần sao lưu cuối): đổi qua lại không mất nhịp nhắc, không báo lại chuyện đã báo.
- Lỗi lạ sau khi bật: `journalctl -u banin-sao-luu -u banin-kiem-tra -u banin-thu-khoi-phuc -n 50`; quay lại bằng `--python` như trên.

## 8. Việc nền ra khỏi API: đọc mã bìa, timer cho lịch nền

Từ KT-5 (28/11/2026, [ke-hoach-cai-thien.md](ke-hoach-cai-thien.md)) — để tiến trình API khởi động lại không làm mất việc, và để sau này chạy được hơn một tiến trình API ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5e, 11).

**Đọc mã bìa Tiếp nhận** không còn chạy trong `banin-api`: mỗi lần bìa đổi, yêu cầu xếp một việc `doc_bia` vào hàng việc, máy làm việc (`banin-tho`, làn ngắn) đọc bằng RapidOCR rồi xóa việc khỏi bảng. Không phải bật gì — có hiệu lực ngay khi bản mới lên. Hệ quả cho người quản trị:

- `banin-tho` dừng thì mã bìa **chưa được đọc** (hồ sơ vẫn nhận ảnh bình thường, mã hiện khi `banin-tho` chạy lại — việc nằm chờ trong hàng). `banin-api` khởi động lại giữa lúc đọc thì không sao: việc nằm ở CSDL.
- Mã hiện chậm hơn trước vài giây (làn ngắn hỏi hàng việc 5 giây một lần khi rảnh). Đọc thử trên máy chủ: chụp một bìa, rồi `journalctl -u banin-tho -S '-5min' | grep doc_bia` — dòng `nhận việc … loại doc_bia` rồi `việc …: xong`.
- `BANIN_VIEC_RUST=1` (mục 7): vòng nhận việc bản Rust nhận cả `doc_bia`, mỗi việc mở một tiến trình Python (nạp RapidOCR mỗi lần, lâu hơn bản Python vài giây).

**Dò thẻ GT, báo máy tính tripod, đưa Báo cáo ngày lên Google Sheet** (KT-5 phần 2, 29/11/2026) — mặc định vẫn chạy nền trong `banin-api` (`BackgroundTasks`: tiến trình chết đúng lúc đó là mất lượt — trang GT không được dò thẻ, máy tính tripod chờ tới hết giờ, Sheet chờ lần sửa sau). Công tắc `TRUNG_TAM_NEN_HANG_VIEC=1` trong `/etc/banin/trung_tam.env`:

| Việc | Tắt (mặc định) | Bật |
|---|---|---|
| Dò thẻ trang GT vừa nhận (gửi trang, tripod) | nền trong `banin-api` | việc `do_gt` (mỗi trang một việc), `banin-tho` làn ngắn |
| Báo máy tính tripod đã có ảnh | giao dịch riêng sau khi trả lời | ngay trong giao dịch nhận ảnh (cùng commit với trang mới) |
| Đưa file Báo cáo ngày lên Google Sheet sau nút / file đẩy lên (máy chủ nối Drive) | nền trong `banin-api` | việc `sheet_bcn` (mỗi địa bàn một việc mở; file đổi trong lúc đưa thì tự xếp thêm lượt), `banin-tho` làn ngắn |
| Xóa khỏi đĩa ảnh trang mà **Dọn ảnh cũ** vừa bỏ | nền trong `banin-api` (chết giữa chừng thì còn tệp thừa) | việc `xoa_anh` (một việc mỗi lần dọn; tệp đã có lại dòng `tep` — ảnh cùng nội dung gửi lại sau lúc dọn — thì giữ; xét và xóa dưới khóa `tep:<sha256>` mà lượt gửi trang cũng giữ, nên lượt gửi trùng đúng lúc xóa chờ nhau chứ không mất ảnh), `banin-tho` làn ngắn |

```text
# bật — sau khi bản có KT-5 phần 2 đã lên (banin-tho cũ / bộ Rust cũ với BANIN_VIEC_RUST=1 không biết hai loại việc mới: việc nằm chờ)
echo 'TRUNG_TAM_NEN_HANG_VIEC=1' | sudo tee -a /etc/banin/trung_tam.env
sudo systemctl restart banin-api                       # banin-tho không phải khởi động lại
# kiểm: chụp một trang GT, rồi
journalctl -u banin-tho -S '-5min' | grep -E 'do_gt|sheet_bcn|xoa_anh'     # "nhận việc … loại do_gt" rồi "việc …: xong"
# lùi: xóa dòng đó trong trung_tam.env rồi
sudo systemctl restart banin-api                       # việc đã xếp vẫn được banin-tho làm cho xong
```

`banin-tho` dừng thì trang GT chưa được dò thẻ và Sheet chưa cập nhật tới khi nó chạy lại (việc nằm chờ trong hàng); việc xong thì xóa khỏi bảng như `doc_bia`, không hiện ở thanh bên.

**Ba lịch nền** — Báo cáo ngày 23:00, đưa Sổ theo dõi theo thôn và Danh sách phân loại lên Google Sheet mỗi 5 phút — chạy được bằng timer systemd thay cho luồng trong `banin-api` (`python -m trung_tam.lich_nen <việc>`, một lượt rồi thoát; `--help` liệt kê):

| Việc | Lệnh của dịch vụ | Timer |
|---|---|---|
| Báo cáo ngày mọi địa bàn | `python -m trung_tam.lich_nen bao-cao-ngay` (`BANIN_LICH_RUST=1`: `banin-may-chu lich-nen bao-cao-ngay`) | `banin-bao-cao-ngay.timer` — 23:00 giờ Việt Nam, máy tắt đúng giờ thì hôm đó không chạy bù (như luồng cũ) |
| Sổ theo dõi theo thôn lên Google Sheet | `python -m trung_tam.lich_nen so-theo-doi-sheet` | `banin-so-theo-doi-sheet.timer` — 5 phút sau lần chạy trước xong |
| Danh sách phân loại lên Google Sheet | `python -m trung_tam.lich_nen phan-loai-sheet` | `banin-phan-loai-sheet.timer` — 5 phút sau lần chạy trước xong |

`cai_van_hanh.sh` (mỗi lần đưa bản) **chỉ sinh** ba cặp `.service` + `.timer` (cùng khuôn với `banin-kho-drive`: người dùng `banin`, `trung_tam.env` + `rust.env`, trần 25 % RAM, tối đa 1 giờ một lượt; ExecStart là vỏ `trung_tam/trien_khai/banin-lich-nen <việc>` — mục 7, phần `lich`), **không bật / tắt** — chưa bật thì `banin-api` chạy luồng cũ như trước. Công tắc là chính việc bật timer: luồng trong `banin-api` trước mỗi lượt xem timer cùng việc đã bật chưa (liên kết `/etc/systemd/system/timers.target.wants/<timer>`), đã bật thì bỏ lượt đó — không chạy hai lần, không phải khởi động lại `banin-api`.

Chuyển (sau khi bản có KT-5 đã lên và qua kiểm khói; chuyển từng cái được):

```text
# 1. Thấy ba timer mới, chưa bật
systemctl list-unit-files 'banin-*-sheet.timer' 'banin-bao-cao-ngay.timer'
# 2. Chạy tay một lượt hai việc Sheet (an toàn: chỉ đưa bản mới khi dữ liệu đổi), xem nhật ký
sudo systemctl start banin-so-theo-doi-sheet.service banin-phan-loai-sheet.service
journalctl -u banin-so-theo-doi-sheet -u banin-phan-loai-sheet -n 50
# 3. Bật — luồng tương ứng trong banin-api thôi từ lượt kế của nó
sudo systemctl enable banin-so-theo-doi-sheet.timer banin-phan-loai-sheet.timer banin-bao-cao-ngay.timer
sudo systemctl start banin-so-theo-doi-sheet.timer banin-phan-loai-sheet.timer banin-bao-cao-ngay.timer
systemctl list-timers 'banin-*'
# 4. Sáng hôm sau: lượt 23:00 đã chạy bằng timer
journalctl -u banin-bao-cao-ngay -S yesterday
```

Không chạy tay `banin-bao-cao-ngay.service` giữa ngày trừ khi muốn: nó làm đúng việc của nút ▶ Cập nhật hôm nay cho mọi địa bàn (ghi số, nhật ký, đưa lên Google Sheet).

**Một lượt Báo cáo ngày, ở đâu chạy cũng vậy** giữ khóa lượt chung (`khoa_chung` `lich_bao_cao_ngay`, advisory lock thử-không-chờ trên kết nối riêng, nhả khi lượt xong hay tiến trình chết): luồng trong `banin-api`, timer bản Python và timer bản Rust không chạy chồng nhau — tiến trình tới sau ghi `Báo cáo ngày tự động: lượt đang chạy ở tiến trình khác — bỏ lượt này` rồi thôi (mã 0).

**Cả lượt 23:00 bằng Rust** (bước 8 của bảng mục 7), sau khi `banin-bao-cao-ngay.timer` đã bật và một đêm bản Python chạy ổn:

```text
sudo banin-van-hanh rust bat lich                     # chạy thử banin-may-chu rồi ghi BANIN_LICH_RUST=1 vào rust.env; không khởi động lại gì
sudo banin-van-hanh rust trang-thai                   # dòng lich: BANIN_LICH_RUST=1
sudo systemctl start banin-bao-cao-ngay.service       # (tuỳ) chạy thử một lượt ngay — như bấm ▶ Cập nhật hôm nay cho mọi địa bàn
journalctl -u banin-bao-cao-ngay -n 50                # "xong x/y địa bàn"; "để bản Python làm" = địa bàn bản Rust nhường
```

Lùi: `sudo banin-van-hanh rust tat lich` — timer chạy bản Python từ lượt kế (không khởi động lại gì); lùi tiếp về luồng trong API như dưới. Bộ Rust lỗi chung: `rust lui` (vỏ thấy bản cũ chưa có `lich-nen` thì tự chạy bản Python).

Quay lại luồng trong API: `sudo systemctl disable` rồi `sudo systemctl stop` ba timer đó (`banin-so-theo-doi-sheet.timer banin-phan-loai-sheet.timer banin-bao-cao-ngay.timer`) — luồng trong `banin-api` chạy lại từ lượt kế (Sheet: ≤ 5 phút; Báo cáo ngày: 23:00 tới). Một lượt timer hỏng cả lượt (CSDL không nối được…) thì thoát lỗi, `banin-kiem-tra` báo đơn vị hỏng (mục 4), lượt sau tự chạy lại; lỗi của một địa bàn chỉ ghi nhật ký như trước. Xem: `journalctl -u banin-<việc> -n 100`.

## 9. Cổng vận hành còn lại (#1072, #1074, #1075, #1076, #1077, #1078, #1081) — kiểm khô trước khi bật

`scripts/kiem_cong_van_hanh.py` gom các mục mã đã xong nhưng còn chờ máy chủ thật / số đo thật / người quản trị thành một báo cáo cổng: PC-1 (`pg_stat_statements`), PC-2 (khóa mã hóa sao lưu), BM-3 (cách ly CI), BM-13 (hạn lưu), VH-9 (diễn tập khôi phục), KT-5 (timer lịch nền) + KT-5-LICH (lịch 23:00 Rust), PC-8, CN-8, BM-10, PaddleOCR-VL-1.8 (hoãn theo chốt), cổng deploy/D2 #1072, GĐ5 máy thợ #1074, việc máy thật #1075, kho Drive dấu chết/timer #1078 và điều kiện kích hoạt backlog #1081. Script **chỉ đọc, chạy khô**: không chạm máy chủ thật, không bật hạn lưu hay timer, không sinh / đặt khóa, không in bí mật. Trạng thái máy chủ thật không suy đoán từ kho mã — thiếu khai báo thì mục đó báo `cho_nguoi` kèm việc tay còn lại, không báo đạt.

```text
python -X utf8 scripts/kiem_cong_van_hanh.py
python -X utf8 scripts/kiem_cong_van_hanh.py --tep-env /etc/banin/trung_tam.env --tep-env /etc/banin/van_hanh.env --trang-thai trang-thai-may-chu.json
python -X utf8 scripts/kiem_cong_van_hanh.py --chi PC-1,BM-13,KT-5 --json --ngat
python -X utf8 scripts/kiem_cong_van_hanh.py --chi 1072,1072-D2,1078 --ngat
```

- `--goc` — gốc kho mã (mặc định thư mục cha của `scripts/`).
- `--tep-env` — tệp env để xét công tắc không bí mật (`TRUNG_TAM_HAN_LUU`, `TRUNG_TAM_NEN_HANG_VIEC`, `BANIN_LICH_RUST`) và sự có mặt / dạng của `SAO_LUU_VAN_TAY`; lặp lại được, khóa khác bị bỏ hẳn, vân tay không in ra.
- `--trang-thai` — tệp JSON người vận hành khai trạng thái thật (chỉ boolean, ngày, tên timer; không bí mật): `pg_stat_statements`, `pg_stat_kiem_tra` (đã kiểm kiem-tra đọc top truy vấn + `so_do_tuyen`), `khoa_sao_luu_may_quan_tri`, `sao_luu_ma_hoa_thu` (`sao-luu` + `khoi-phuc --thu` đạt với bản mã hóa), `han_luu_thu_da_kiem`, `han_luu_may_quan_tri` (`tat`/`thu`/`bat`), `timer_bat`, `bao_cao_ngay_timer_mot_dem` (timer Báo cáo ngày đã chạy ổn một đêm bản Python), `dien_tap_khoi_phuc`, `van_ban_cho_phep_llm`, `so_do_ty_le_sua`, `nguong_cn8_chot`, `model_nho_9router`, `dai_cat_lap_lai`, `commit_deploy`, `kiem_tong_xanh_commit`, `walter_chot_deploy`, `d2_chu_thu_duyet`, `d2_diff_duyet`, `gd5` (`c2_anh_trang_that`, `c3_nhan_that`, `c4_anh_chuan`, `d_ghep_pdf_50`, `e_dung_bu`, `f_qr_dien_thoai`, `g_arm_that`; khai cũ `gd5_hoan_tat` chỉ nhận khi không khai `gd5`, khai cả hai mà chi tiết còn thiếu là `loi`), `may_that` (`cn6`, `microstation`, `cai_tu_chay`, `vh8_khoa_ky`, `tho_cap_nhat`), `kho_timer` (`disabled`/`masked`/`masked-runtime`/`enabled`), `kho_dau_chet` (số của lượt liệt kê gần nhất, `null` nếu chưa liệt kê), `kho_xoa_da_duyet`, `backlog_kich_hoat` (vd `["PC-9"]`).
- `--chi` — chỉ kiểm các mã nêu ra, cách nhau dấu phẩy; mã không có thì thoát 2 và liệt kê mã đúng (không lặng lẽ ra báo cáo rỗng).
- `--json` — in JSON thay vì bảng chữ.
- `--ngat` — thoát mã 1 nếu còn mục chưa đạt / lỗi / chờ người; dùng làm cổng trước deploy, không tự sửa gì.

Gate giữ nguyên theo chốt, script chỉ nhắc: PC-1 bật lúc deploy (khởi động lại PostgreSQL vài giây) rồi kiểm kiem-tra đọc top truy vấn + `so_do_tuyen` mới đạt; PC-2 sinh khóa trên Oracle, cất bản sao ở máy quản trị, ghi `SAO_LUU_VAN_TAY`, kiểm sao lưu + khôi phục thử với bản đã mã hóa — vân tay đúng dạng một mình chưa đạt; BM-13 chuyển `thu` kiểm lượt chạy thử rồi mới `bat` trên máy chủ + máy quản trị, Drive giữ tất cả (`bat` chưa khai kiểm lượt thử là `loi`); KT-5 bật ba timer + `TRUNG_TAM_NEN_HANG_VIEC=1` trên máy chủ thật; KT-5-LICH lịch 23:00 Rust mặc định tắt, bật riêng khi timer Báo cáo ngày đã chạy ổn một đêm bản Python (`BANIN_LICH_RUST=1` trước đó là `loi`); VH-9 lấy ngày diễn tập mới nhất trong bảng sổ tay, ngày tương lai/sai dạng là `loi`; PC-8 (a) không bật, (b) chờ model nhỏ cùng nhà cung cấp trong 9router, (c) chờ lượt lặp lại trên hồ sơ thật — xét cả hằng Python lẫn Rust `buoc_4/trang.rs`, `LLM_SMALL_MODEL` nháy đơn hay nháy kép; CN-8 chạy số đo thật + chốt ngưỡng rồi mới bật `DOI_CHIEU_TRUONG` (`buoc_4/khung.rs`) và `TO_O_CAN_XEM` (`ra_soat_ocr/can-xem.ts`) — bật một trong hai trước khi khai đủ `so_do_ty_le_sua` + `nguong_cn8_chot` là `loi`; BM-10 điền văn bản cho phép ở [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 7 rồi bớt loại ảnh văn bản không gồm ở cả hai bản `LLM_SEND_ALLOWED` (Python + Rust `llm_ocr`; lệch hai bản là `loi`, thiếu một bản là `chua_dat`); #1072 Kiểm tổng phải xanh trên đúng commit deploy (lệch commit là `loi`) + Walter chốt, D2 duyệt chủ thử trước rồi mới duyệt diff; #1074 khai chi tiết `gd5.*` từng phần C2/C3/C4/D/E/F/G, thiếu phần nào báo rõ phần đó, đủ 7/7 mới đạt, không bật tuyến gửi trang/`nhap-don/anh` khi chưa đủ số đo GĐ5; #1078 timer kho Drive khai `enabled` khi `kho_dau_chet` chưa bằng 0 là `loi` (bật sớm), `disabled` là đúng chốt chờ Walter duyệt lượt xóa dấu chết; #1081 chưa kích hoạt thì `hoan`, khai kích hoạt mới chuyển `cho_nguoi` để xếp lịch riêng; gỡ Python không chờ 30 ngày — đủ gate parity (≥20 lượt so khớp, ≥3 ngày, 0 lệch, 0 lỗi 5xx) và cover kỹ scenario là rút fallback ngay (chốt 28/12/2026).
