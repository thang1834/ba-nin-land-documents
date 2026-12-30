# Sổ tay sự cố máy chủ trung tâm

Một trang để mở **khi đang có sự cố**. Mỗi kịch bản: Dấu hiệu → Kiểm nhanh → Xử lý → Xác nhận đã ổn → Sau sự cố → mục gốc. Lệnh chép từ tài liệu chi tiết và mã ở `trung_tam/trien_khai/`, đúng với `main` ngày 28/11/2026. Chỗ ghi **chưa có quy trình — cần bổ sung** là chỗ tài liệu gốc chưa có lệnh: đừng tự chế lúc đang gấp.

- **Trên máy chủ** = sau khi ssh vào; lệnh ssh, địa chỉ máy, `<người>@<máy>` và `<khóa SSH>`: [quan-tri-may-chu.md mục 1](quan-tri-may-chu.md#1-máy-hiện-có-cách-vào). **Ở máy quản trị** = máy Windows của quản trị viên, trong thư mục dự án.
- Tin ntfy của tự kiểm mang tiêu đề `Bá Nin: máy chủ có chuyện` (còn nguyên thì 6 giờ nhắc một lần, thêm `(vẫn còn)`); hết thì `Bá Nin: đã ổn lại`. Xem mọi vấn đề lúc này: `sudo banin-van-hanh kiem-tra` — in `ổn` khi không có gì.
- Dòng **PHÁ HỦY** là lệnh không hoàn tác được: đọc điều kiện ghi cùng dòng trước khi chạy.

## Thấy gì → mở mục nào

| Thấy gì | Mục |
|---|---|
| Healthchecks báo quá hạn; web / app không mở; ntfy `dịch vụ banin-api không chạy`, `API trong máy không trả lời (…)`, `https://<tên miền> không trả lời (…)` | [1](#1-máy-chủ-chết--không-vào-được) |
| ntfy `PostgreSQL không nhận kết nối`, `API trả lời nhưng báo không ổn (CSDL?)`, `Bá Nin: thử khôi phục KHÔNG đạt`, `Bá Nin: thử khôi phục HỎNG`; mất dòng, lỡ xóa nhầm | [2](#2-csdl-hỏng--mất-dữ-liệu--lỡ-xóa-nhầm) |
| ntfy `Bá Nin: token Google Drive sắp hết hạn`, `máy chủ hết quyền vào Google Drive (…)`, `Bá Nin: sao lưu HỎNG`, `N tệp kho chưa lên Drive quá 1 giờ …`; hồ sơ cũ không mở được ảnh | [3](#3-token-drive-chết--hết-hạn-7-ngày) |
| ntfy `đĩa đã dùng N%` (từ 95 % kèm `— SẮP ĐẦY`); xuất báo cáo báo `Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN/GT …` | [4](#4-đĩa-đầy) |
| Mất máy / điện thoại, đăng nhập hỏng dồn dập, lượt tải lạ, nghi lộ khóa thợ / token Drive / khóa SSH | [5](#5-lộ-phiên--mất-thiết-bị--nghi-tài-khoản-bị-dùng-trái-phép) |
| Mất hoặc lộ `.secrets/cap_nhat_app.key`; `phat_hanh_app.py` báo `Dừng: không có khóa ký bản cập nhật …` | [6](#6-lộ--mất-khóa-ký-cập-nhật-app) |
| Xuất báo cáo / Bước 1 lỗi ngay `… dừng giữa chừng mà không báo lý do …`; in PDF đơn hỏng liên tục; `journalctl -k -b \| grep -i oom` có `Memory cgroup out of memory` | dịch vụ chạm trần bộ nhớ (từ 28/11/2026): [quan-tri-may-chu.md mục 4](quan-tri-may-chu.md#4-theo-dõi-và-báo) đoạn *Trần bộ nhớ của dịch vụ* |
| `dua_len.py` kết thúc bằng `cap_nhat: ĐÃ TỰ LÙI — …` (mã 41), `cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — …` (mã 42) hay `Dừng: lệnh ssh thoát mã 255`; web chết ngay sau khi đưa bản | [7](#7-đưa-bản-mới-lên-bị-hỏng) |
| Việc OCR / đọc mã / đọc bản đồ đứng yên; xếp việc bị từ chối `chua_co_may_tho`; việc lỗi `Máy làm việc này đã ngừng giữa chừng 3 lần …` | [8](#8-máy-thợ-mất-liên-lạc--việc-treo) |

## Thứ cần có sẵn trước khi có sự cố

Chỉ ghi **vị trí**; giá trị (khóa, token, địa chỉ Gmail, tên chủ đề) không chép vào tài liệu nào.

| Thứ | Ở đâu | Cần cho mục |
|---|---|---|
| Khóa SSH của máy chủ | `.secrets/oracle_vps` ở máy quản trị; lệnh vào máy ở [quan-tri-may-chu.md mục 1](quan-tri-may-chu.md#1-máy-hiện-có-cách-vào) | mọi mục |
| Đường vào khi ssh hỏng | *Console connection* trong trang quản lý của nhà cung cấp máy chủ; khóa API của nhà cung cấp ở `.secrets/oci/` (cùng mục 1 và [mục 5](quan-tri-may-chu.md#5-bảo-mật-của-máy)) | 1 |
| Gmail kho | Tài khoản Google giữ bản gốc kho tệp và bản sao lưu (thư mục **Bá Nin — hệ thống (không sửa)**, tên cũ **Bá Nin — sao lưu máy chủ**); đăng nhập được trên trình duyệt của máy quản trị | 1, 2, 3 |
| Client OAuth | `.secrets/google_client.json` (mặc định của `dang_nhap_drive.py`) | 3 |
| Khóa ký bản cập nhật app | `.secrets/cap_nhat_app.key` | 6 |
| App ntfy đã đăng ký chủ đề | Tên chủ đề = phần sau `https://ntfy.sh/` của dòng `NTFY_URL` trong `/etc/banin/van_hanh.env` trên máy chủ; thử bằng `sudo banin-van-hanh bao-thu` | nhận báo |
| Healthchecks | Đường ping ở dòng `HC_URL` cùng file; check *Period 5 phút, Grace 10 phút* ([mục 4](quan-tri-may-chu.md#4-theo-dõi-và-báo)) | 1 |
| Khóa mã hóa bản sao lưu | Bản sao của `/etc/banin/sao_luu_khoa` ở `.secrets/sao_luu_khoa` (+ một bản ngoài máy) và dấu vân tay đã ghi — **mất khóa là mất mọi bản sao lưu đã mã hóa** ([quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3, đoạn *Khóa mã hóa bản sao lưu*) | 1 |
| Khóa thợ | Windows Credential Manager của máy thợ, mục `khoa tho <địa chỉ>.BaNin` | 5, 8 |

- `/etc/banin/van_hanh.env`, `/etc/banin/sao_luu_drive.json` và tệp khóa `/etc/banin/sao_luu_khoa` **không nằm trong bản sao lưu**: máy dựng lại có chủ đề ntfy mới, phải được cấp lại token Drive và chép lại bản sao khóa. Bản dump (`banin-….dump.enc`) và gói cấu hình (`he_thong-….tar.gz.enc`) từ 29/11/2026 đều mã hóa bằng khóa đó.
- Bản sao của `.secrets/` (khóa SSH, khóa ký, khóa API nhà cung cấp) ở một nơi ngoài máy quản trị: **chưa có quy trình — cần bổ sung**. Hỏng ổ máy quản trị lúc này là mất cả khóa SSH lẫn khóa ký.

## 1. Máy chủ chết / không vào được

**Dấu hiệu.** Healthchecks báo quá hạn (cả máy chết hay mất mạng thì chỉ Healthchecks báo, ntfy im). ntfy: `dịch vụ banin-api không chạy` (hay `banin-tho`, `caddy`), `API trong máy không trả lời (…)`, `https://<tên miền> không trả lời (…)`, `đơn vị systemd hỏng: …`, `chứng thư HTTPS còn N ngày — Caddy không gia hạn được (journalctl -u caddy)`. Web và app không mở.

**Kiểm nhanh.**
1. Ở máy quản trị, mở `https://app.banin.id.vn/api/v1/suc-khoe` — phải trả `{"ok": true, …}`.
2. ssh vào máy chủ. Vào được: `sudo banin-van-hanh kiem-tra`, rồi `journalctl -u banin-api -n 100`.
3. `systemctl list-timers 'banin-*'` — các lịch còn chạy.

**Xử lý.**
- **A. Vào được ssh, dịch vụ chết.** Dịch vụ tự chạy lại (`Restart=on-failure`). Không lên: `sudo banin-van-hanh dang-chay` xem việc đang làm, rồi `sudo systemctl restart banin-api banin-tho`. PostgreSQL không nhận kết nối → mục 2. Đĩa đầy → mục 4. Vừa đưa bản lên → mục 7.
- **B. Máy treo nhưng còn ssh.** `sudo reboot` — API trả lời lại sau chưa tới một phút (đo 15/11/2026); việc đang làm chờ hết hạn thuê (mục 8).
- **C. Không ssh được.** Vào trang quản lý của nhà cung cấp: xem máy còn chạy, khởi động lại ở đó; vẫn không vào thì dùng *Console connection*. Từng bước bấm trên trang đó: **chưa có quy trình — cần bổ sung**.
- **D. Máy mất hẳn — dựng máy mới, khôi phục từ Drive.** Mất tối đa phần làm trong giờ gần nhất và tệp chưa kịp lên Drive (vài phút).
  1. Ở máy quản trị, dựng máy theo [may-chu-trung-tam.md mục 9](may-chu-trung-tam.md#9-máy-chủ-thật-dựng-và-cập-nhật) đoạn *Dựng một máy mới* (Ubuntu 24.04, mở cổng 80 / 443 ở tường lửa nhà cung cấp, trỏ tên miền về IP mới): `python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> --cai-dat <tên miền>[,<tên khác>…]` — từ `main` mới nhất, đủ mọi tên miền đang dùng.
  2. Trên máy mới: `sudo systemctl stop banin-sao-luu.timer`. Không dừng thì lượt sao lưu mỗi giờ của máy mới đưa bản CSDL **còn trống** lên Drive ngay khi có token, và bản đó thành "bản mới nhất".
  3. Ở máy quản trị: cấp token Drive cho máy mới (mục 3, bước 1), rồi **chép bản sao khóa** lên máy mới — ghi đè khóa mới mà bước 1 vừa sinh (cửa sổ **cmd**, thư mục dự án): `type .secrets\sao_luu_khoa | ssh -i .secrets\oracle_vps ubuntu@<IP> "sudo install -m 600 -o root -g root /dev/stdin /etc/banin/sao_luu_khoa"`; trên máy mới `sudo banin-van-hanh khoa van-tay` phải ra đúng dấu vân tay đã ghi, rồi ghi lại dòng `SAO_LUU_VAN_TAY=<dấu vân tay>` vào `/etc/banin/van_hanh.env` của máy mới. Thiếu bước này thì bước 7 dừng `… mã hóa bằng khóa dấu vân tay …, khóa của máy này là …`.
  4. `sudo banin-van-hanh khoi-phuc --liet-ke` — chọn file `banin-<ngày>_<giờ>.dump.enc` (bản trước 29/11/2026: `.dump`) cuối cùng của **máy cũ** (trước giờ nó chết, cỡ vài chục MB).
  5. `sudo systemctl stop banin-api banin-tho`
  6. **PHÁ HỦY:** `sudo -u postgres dropdb banin` — chỉ chạy trên **máy mới**, khi `banin` là CSDL trống vừa dựng ở bước 1.
  7. `sudo banin-van-hanh khoi-phuc --csdl banin --ban <file đã chọn>` — in `Đã khôi phục <file> vào CSDL banin: N dòng`.
  8. Tải gói `he_thong-<ngày>_<giờ>.tar.gz.enc` cùng giờ ở Drive (Gmail kho → thư mục hệ thống → `csdl`), chép lên máy mới (vd `scp` vào `/tmp/`) rồi giải mã: `sudo banin-van-hanh khoa giai-ma /tmp/he_thong-<ngày>_<giờ>.tar.gz.enc /root/he_thong.tar.gz` (gói trước 29/11/2026 là `.tar.gz` thô, mở thẳng); mở bằng `sudo tar -xzf /root/he_thong.tar.gz -C /root/he_thong` (tạo thư mục trước), chép các dòng máy mới thiếu vào `/etc/banin/trung_tam.env` (`TRUNG_TAM_KHO_DRIVE_TOKEN`, `TRUNG_TAM_BAN_APP`, `TRUNG_TAM_NGUON_GOC`, `TRUNG_TAM_BAN_TOI_THIEU`…) và thư mục `/var/lib/banin/ban_app`; rồi `sudo bash /opt/banin/app/trung_tam/trien_khai/cai_van_hanh.sh` (bật lại mọi lịch); xong xóa `/root/he_thong*` và tệp `.enc` đã chép lên.
  9. Kho tệp, khi Drive giữ bản gốc (đang bật): `sudo -u banin bash -c 'set -a; . /etc/banin/trung_tam.env; cd /opt/banin/app && /opt/banin/venv/bin/python -m trung_tam.kho_drive danh-dau-lai'` — tệp tải về dần khi có người mở. Không bật: `sudo banin-van-hanh khoi-phuc --kho-tep /var/lib/banin/kho_tep` rồi `sudo chown -R banin:banin /var/lib/banin/kho_tep`.
  10. `sudo systemctl start banin-api banin-tho`
  11. Máy mới có chủ đề ntfy **mới**: đăng ký lại trong app ntfy, chép `HC_URL` cũ vào `/etc/banin/van_hanh.env`, `sudo banin-van-hanh bao-thu`.

**Xác nhận đã ổn.** `/api/v1/suc-khoe` trả `{"ok": true, …}`; `sudo banin-van-hanh kiem-tra` in `ổn`; ntfy `Bá Nin: đã ổn lại`; `sudo banin-van-hanh sao-luu` chạy xong; mở được một hồ sơ cũ trên bản web.

**Sau sự cố.** Ghi một dòng vào bảng mốc ([bao-tri.md](bao-tri.md) mục 7): ngày, nguyên nhân, gián đoạn bao lâu, mất gì. Máy / IP đổi thì sửa [quan-tri-may-chu.md mục 1](quan-tri-may-chu.md#1-máy-hiện-có-cách-vào). Dựng máy mới thì ghi thời gian thật vào bảng diễn tập cuối trang.

**Gốc.** [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3 (*Khôi phục thật*), 4, 5; [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9.

## 2. CSDL hỏng / mất dữ liệu / lỡ xóa nhầm

**Dấu hiệu.** ntfy `PostgreSQL không nhận kết nối`, `API trả lời nhưng báo không ổn (CSDL?)`, `Bá Nin: thử khôi phục KHÔNG đạt` / `HỎNG` (hỏng vì khóa: mục 3 của [quan-tri-may-chu.md](quan-tri-may-chu.md), đoạn *Khóa mã hóa bản sao lưu*); người dùng báo mất dòng, bảng trống.

**Kiểm nhanh.** `sudo banin-van-hanh kiem-tra`; `sudo banin-van-hanh khoi-phuc --liet-ke` (bản mới nhất lúc mấy giờ); `journalctl -u banin-sao-luu -n 50`; nhật ký PostgreSQL ở `/var/log/postgresql`.

**Xử lý.** Lệnh `khoi-phuc` **không bao giờ đè**: CSDL đã có thì dừng với `CSDL <tên> đã có — khôi phục chỉ vào CSDL mới …`.
- **A. Lỡ xóa / sửa nhầm, CSDL vẫn chạy — không khôi phục cả CSDL.** Bảng rà soát: trang Rà soát OCR, nút **Lịch sử** — trả ô về giá trị cũ, khôi phục dòng đã xóa ([HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) đoạn *Lịch sử và khôi phục*). Sổ theo dõi, quy chủ, đơn ĐKĐĐ: các trang đó chỉ **xem** được lịch sử (bảng `lich_su` giữ trước / sau từng ô; cũng xem ở Quản trị → Nhật ký), không có nút khôi phục — nhập lại tay theo giá trị cũ.
- **B. Cần xem dữ liệu của một giờ trước.** `sudo banin-van-hanh khoi-phuc --csdl banin_xem --ban <file>` — vào CSDL **mới** `banin_xem` (tên tùy đặt, chưa có; đừng dùng `banin_khoi_phuc_thu`), CSDL đang chạy không bị đụng. Tra: `sudo -u postgres psql banin_xem -c "<câu SELECT>"`. Xong: `sudo -u postgres dropdb banin_xem` (đúng tên CSDL tạm).
- **C. CSDL hỏng thật.**
  1. `sudo banin-van-hanh dang-chay`; báo mọi người ngừng làm.
  2. CSDL còn đọc được: `sudo banin-van-hanh sao-luu` — giữ một bản của trạng thái hiện tại, kể cả `nhat_ky` / `lich_su` của phần làm sau bản sao lưu cuối.
  3. Thử trước: `sudo banin-van-hanh khoi-phuc --csdl banin_moi --ban <file muốn về>` — phải in `Đã khôi phục … vào CSDL banin_moi: N dòng`.
  4. `sudo systemctl stop banin-api banin-tho`
  5. **PHÁ HỦY:** `sudo -u postgres dropdb banin` — chỉ sau khi bước 3 đạt (và bước 2 xong nếu CSDL còn đọc được).
  6. `sudo banin-van-hanh khoi-phuc --csdl banin --ban <cùng file>`
  7. `sudo systemctl start banin-api banin-tho`; `sudo -u postgres dropdb banin_moi`.
  - Đổi tên CSDL để giữ lại bản hỏng thay vì xóa: **chưa có quy trình — cần bổ sung**.
- **Mất bao nhiêu.** Sao lưu mỗi giờ (phút 05): mất tối đa phần làm từ lần sao lưu trước, khoảng một giờ — lâu hơn nếu sao lưu đã hỏng từ trước (tự kiểm báo khi bản mới nhất quá 3 giờ).
- **Dựng lại phần làm sau bản sao lưu.** Có bản của bước C.2: khôi phục nó vào CSDL tạm (`--csdl banin_hong --ban <file của bước 2>`), đọc `sudo -u postgres psql banin_hong -c "SELECT luc, email, hanh_dong, doi_tuong, ma FROM nhat_ky WHERE luc > '<giờ bản đã khôi phục>' ORDER BY id"` và bảng `lich_su` (trước / sau từng ô), rồi nhập lại tay trên giao diện. Công cụ tự áp lại: **chưa có quy trình — cần bổ sung**. Không có bản đó thì phần sau bản sao lưu mất hẳn.

**Xác nhận đã ổn.** `/api/v1/suc-khoe` trả `ok` kèm `ban_csdl`; `sudo banin-van-hanh khoi-phuc --thu` đạt; `sudo banin-van-hanh sao-luu` chạy xong; mở bảng rà soát, sổ theo dõi thấy đúng dữ liệu.

**Sau sự cố.** Bảng mốc: khôi phục về bản giờ nào, mất khoảng nào, ai nhập lại gì. Xem `/var/lib/banin-van-hanh/thu_khoi_phuc.json` của lượt thử Chủ nhật gần nhất.

**Gốc.** [quan-tri-may-chu.md mục 3](quan-tri-may-chu.md#3-sao-lưu-và-khôi-phục); [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 4 (`nhat_ky`, `lich_su`), 5d (tuyến khôi phục).

## 3. Token Drive chết / hết hạn 7 ngày

App OAuth còn ở Testing nên Google hủy token sau 7 ngày (đã xảy ra 22/11/2026). Người dùng chốt 28/11/2026 **chưa** chuyển In production: kịch bản này lặp lại mỗi tuần — cấp lại ngay khi nhận tin nhắc đầu tiên.

**Dấu hiệu.**
- Nhắc trước, mỗi ngày một tin từ ngày thứ 5: `Bá Nin: token Google Drive sắp hết hạn` — `token Drive của máy chủ đã cấp N ngày; app OAuth còn ở Testing thì Google hủy sau 7 ngày — cấp lại ở máy quản trị: …`.
- Đã chết: `máy chủ hết quyền vào Google Drive (…) — sao lưu và đưa tệp kho lên Drive đang dừng; cấp lại ở máy quản trị: python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH>, chọn Gmail kho (docs/quan-tri-may-chu.md mục 3)`.
- Kéo theo: `Bá Nin: sao lưu HỎNG`; `bản sao lưu mới nhất đã N giờ (lần chạy gần nhất hỏng? journalctl -u banin-sao-luu)`; `N tệp kho chưa lên Drive quá 1 giờ (journalctl -u banin-kho-drive)`; hồ sơ cũ (tệp đã rời đĩa) không mở được ảnh / PDF; nút Mở trên Google Sheets báo `Máy chủ hết quyền vào Google Drive (token tài khoản kho hết hiệu lực) — báo quản trị viên.`
- Không phải token: `gọi thử Google Drive hỏng N lượt liền (…) — mạng của máy chủ hoặc Google` — thường tự hết.

**Kiểm nhanh.** `sudo banin-van-hanh kiem-tra`; `journalctl -u banin-kho-drive -n 20`; `journalctl -u banin-sao-luu -n 20`.

**Xử lý** (ở máy quản trị, cần trình duyệt).
1. `python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH>` — trình duyệt mở, chọn **Gmail kho**, đồng ý. Xong in `Đã ghi token vào /etc/banin/sao_luu_drive.json trên <máy>. …`.
2. Lệnh dừng với `Dừng: token tài khoản kho trên máy này đã hết hạn nên không so được Gmail sắp chọn …`: chạy `python -X utf8 scripts/kho_dang_nhap.py --kho` rồi chạy lại bước 1 (hoặc thêm `--tai-khoan-khac` — khi đó tự nhìn kỹ đã chọn đúng Gmail kho).
3. Trên máy chủ: `sudo banin-van-hanh sao-luu` (bù lượt hỏng), rồi `sudo banin-van-hanh kiem-tra`. Không phải khởi động lại gì.
- Tự chạy lại, không cần làm gì: `banin-sao-luu` (mỗi giờ), `banin-kho-drive` (2 phút — tệp nằm chờ trên đĩa tự lên), `banin-ban-giao` (2 phút), `banin-muc-luc` (15 phút).
- **Đừng** thu hồi token ở trang tài khoản Google (mất quyền của app kho trên mọi máy của Gmail đó). **Đừng** xóa tệp trong `/var/lib/banin/kho_tep` lúc token chết: tệp chưa lên Drive là bản duy nhất.

**Xác nhận đã ổn.** ntfy `Bá Nin: đã ổn lại`; `kiem-tra` in `ổn`; `journalctl -u banin-kho-drive -n 20` có dòng JSON của lượt mới; mở được một hồ sơ cũ.

**Sau sự cố.** Token đã chết thật (không chỉ nhắc) thì ghi bảng mốc: chết lúc nào, sao lưu ngừng bao lâu. Hết hẳn: việc VH-1 của [ke-hoach-cai-thien.md](ke-hoach-cai-thien.md) (chuyển In production, cấp lại một lần, đặt `NHAC_TOKEN_DRIVE=0`).

**Gốc.** [quan-tri-may-chu.md mục 3](quan-tri-may-chu.md#3-sao-lưu-và-khôi-phục) (đoạn *Cấp / đổi tài khoản Drive*), mục 4; [loi-thuong-gap.md](loi-thuong-gap.md) mục 7.

## 4. Đĩa đầy

**Dấu hiệu.** ntfy `đĩa đã dùng N%` (từ 85 %), `đĩa đã dùng N% — SẮP ĐẦY` (từ 95 %); việc xuất báo cáo lỗi `Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN/GT (cần khoảng N MB) …`.

**Kiểm nhanh.** `df -h /`; `sudo du -h -d 1 /var/lib/banin /opt/banin /var/log/postgresql`; `journalctl -u banin-kho-drive -n 20` (`can_giu` = tệp việc còn dở, `xoa_da_xong` = tệp vừa dọn); `sudo banin-van-hanh kiem-tra` — có câu về token Drive hay `tệp kho chưa lên Drive` thì làm **mục 3 trước** (tệp chưa lên Drive không dọn được).

**Xử lý.**

| Thứ chiếm chỗ | Dọn thế nào |
|---|---|
| `/var/lib/banin/kho_tep` — bộ đệm kho tệp, trần `TRUNG_TAM_KHO_TEP_TRAN_GB` (mặc định 20) | Dọn ngay với trần thấp hơn: `sudo -u banin bash -c 'set -a; . /etc/banin/trung_tam.env; cd /opt/banin/app && /opt/banin/venv/bin/python -m trung_tam.kho_drive dong-bo --tran-gb <số>'` — chỉ bỏ tệp đã có trên Drive, lâu không mở nhất trước. Hạ hẳn: sửa dòng `TRUNG_TAM_KHO_TEP_TRAN_GB=<số>` trong `/etc/banin/trung_tam.env` rồi `sudo systemctl restart banin-api banin-tho` (xem `dang-chay` trước) |
| `/opt/banin/cu` — bản mã trước | Tự bị thay ở lần đưa bản sau. Xóa tay là mất đường lùi nhanh của mục 7 |
| `/opt/banin/rust/<bản>` | Chỉ giữ `hien_tai` và `truoc`, bản cũ hơn tự xóa khi đổi bản |
| `/var/lib/banin/don_web` | Tự dọn sau 24 giờ |
| Nhật ký systemd; `/var/log/postgresql` | Trần 1 GB tự xoay; logrotate của gói xoay — không phải dọn |
| `/var/lib/banin/ban_app`, `/var/lib/banin/goi_ma` | Bản app đang phát — không xóa (`phat_hanh_app.py` tự bỏ bộ cài cũ) |

- **Không xóa tay:** tệp trong `/var/lib/banin/kho_tep` (tệp chưa lên Drive là bản duy nhất; thư mục `.drive` là dấu đã lên), dữ liệu PostgreSQL, `/var/lib/banin-van-hanh` (trạng thái tự kiểm, bản dump của lượt sao lưu đang chạy), `/etc/banin`.
- Dọn hết vẫn đầy — nới đĩa ở nhà cung cấp: **chưa có quy trình — cần bổ sung**.

**Xác nhận đã ổn.** `df -h /` dưới 85 %; ntfy `Bá Nin: đã ổn lại`; xuất lại báo cáo được.

**Sau sự cố.** Bảng mốc: cái gì đã chiếm, trần mới. Xem lại số `can_giu` vài ngày sau.

**Gốc.** [quan-tri-may-chu.md mục 3](quan-tri-may-chu.md#3-sao-lưu-và-khôi-phục) (đoạn *Kho tệp: Drive giữ bản gốc, đĩa là bộ đệm*), mục 4; [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9 (bảng thư mục trên máy chủ).

## 5. Lộ phiên / mất thiết bị / nghi tài khoản bị dùng trái phép

**Dấu hiệu.** Người dùng báo mất máy, mất điện thoại; thiết bị lạ trong danh sách; nhật ký có nhiều dòng `dang_nhap_hong` cùng IP; lượt tải (`tai_ve`, `tai_zip`) vào giờ lạ.

**Kiểm nhanh.**
- `sudo banin-quan-tri thiet-bi --email <gmail> --ca-da-thu-hoi` — số, Gmail, tên máy, loại, lần dùng cuối.
- `sudo -u postgres psql banin -c "SELECT luc, email, sau FROM nhat_ky WHERE hanh_dong = 'dang_nhap_hong' ORDER BY id DESC LIMIT 50"` — đổi `dang_nhap_hong` thành `tai_ve` / `tai_zip` để xem lượt tải.
- `journalctl -u banin-api | grep 'quá giới hạn'` — IP bị chặn vì đăng nhập dồn.
- Hoặc trên bản web: trang Quản trị → Nhật ký (lọc theo người, hành động).

**Xử lý.** Mọi lệnh có hiệu lực ở yêu cầu kế tiếp, không khởi động lại gì.
1. Mất một máy: `sudo banin-quan-tri thu-hoi-thiet-bi <số>` — mọi phiên của máy đó hết hiệu lực. Không bỏ thu hồi được: người đó đăng nhập lại là thiết bị mới.
2. Nghi cả tài khoản: `sudo banin-quan-tri khoa-nguoi --email <gmail>` (mở lại: `them-nguoi` với đúng email; không khóa được admin cuối cùng). Liên kết tải ZIP người đó đang giữ cũng hết dùng (quyền kiểm lại ở mỗi lần tải).
3. Lộ khóa thợ / mất máy thợ: thu hồi thiết bị loại `tho` như bước 1; cấp lại ở máy thợ: `python -X utf8 -m trung_tam.tho dang-ky --may-chu https://<máy chủ>` (mục 8). Khóa thợ chỉ gọi được các tuyến của máy thợ, không có quyền quản trị.
4. Nghi lộ token Drive của máy chủ: **chưa có quy trình — cần bổ sung**. Điều đã biết: thu hồi ở trang tài khoản Google làm mất quyền của app kho trên **mọi** máy của Gmail đó, sau đó phải cấp lại như mục 3.
5. Nghi lộ khóa SSH (hay mất máy quản trị — nơi giữ `.secrets/`): thay khóa trên máy chủ **chưa có quy trình — cần bổ sung**. Điều đã biết: máy chỉ nhận khóa, không vào thẳng root; đổi cấu hình ssh thì giữ một phiên đang mở và thử bằng phiên thứ hai; mất đường vào thì *Console connection*. Mất máy quản trị còn là lộ khóa ký → mục 6.

**Xác nhận đã ổn.** `sudo banin-quan-tri thiet-bi --ca-da-thu-hoi` thấy thiết bị đã thu hồi; nhật ký không có dòng mới của người / thiết bị đó.

**Sau sự cố.** Bảng mốc: thiết bị / tài khoản nào, từ lúc nào, đã tải gì (theo `nhat_ky`). Xuất nhật ký ra Excel ở trang Quản trị → Nhật ký nếu cần giữ làm bằng chứng (file có dữ liệu cá nhân).

**Gốc.** [quan-tri-may-chu.md mục 2](quan-tri-may-chu.md#2-người-dùng-quyền-thiết-bị), mục 5; [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5b, 5n (khóa thợ); [bao-mat-luu-tru.md mục 8](bao-mat-luu-tru.md#8-máy-chủ-trung-tâm-mở-ra-internet).

## 6. Lộ / mất khóa ký cập nhật app

**Dấu hiệu.** Không còn file `.secrets/cap_nhat_app.key` (`phat_hanh_app.py` báo `Dừng: không có khóa ký bản cập nhật (…) — docs/app-windows.md mục 5d`), hoặc file đã ra khỏi máy quản trị (mất máy, chép nhầm, lộ).

**Hệ quả.** App đã cài vẫn chạy bình thường (các trang là bản web trên máy chủ). **Mất** khóa: không phát hành được bản cập nhật nào nữa cho các máy đã cài. **Lộ** khóa: chữ ký không còn chứng minh bộ cài do quản trị phát — kẻ có khóa mà chiếm được máy chủ thì đẩy được bản lạ vào máy người dùng.

**Kiểm nhanh.** Ở máy quản trị: file khóa còn không. Trên máy chủ: `sudo cat /var/lib/banin/ban_app/windows-x86_64/ban.json` — bản đang phát có đúng bản mình phát lần cuối.

**Xử lý** (ở máy quản trị, đã cài Rust — [app-windows.md](app-windows.md) mục 2).
1. Tạo khóa mới bằng `npx tauri signer generate`, không đặt mật khẩu; lưu khóa riêng thành `.secrets/cap_nhat_app.key`. Tham số ghi ra file của lệnh này: **chưa có quy trình — cần bổ sung**.
2. Ghi khóa công khai mới vào `vo_app/src-tauri/tauri.conf.json` → `plugins.updater.pubkey`.
3. Tăng `version` ở `vo_app/src-tauri/Cargo.toml`, commit.
4. `python trung_tam/trien_khai/phat_hanh_app.py <người>@<máy> --khoa <khóa SSH> --ghi-chu "<một hai câu>"` (khóa ký ở chỗ khác: thêm `--khoa-ky <file>`).
5. **Từng máy đã cài phải cài tay một lần** bộ cài mới: link cố định `https://app.banin.id.vn/api/v1/ban-app/windows-x86_64/bo-cai`, hoặc nút *Tải app Windows* ở trang đầu. App cũ chỉ nhận chữ ký của khóa cũ nên không tự lên được.
6. Buộc máy chưa cài lại phải đổi: đặt `TRUNG_TAM_BAN_TOI_THIEU=<mã số bản mới>` trong `/etc/banin/trung_tam.env` rồi `sudo systemctl restart banin-api` — app cũ nhận `App đã cũ — cập nhật bản mới rồi mở lại`; trong lúc chờ, người dùng làm trên trình duyệt ở `https://banin.id.vn`.

**Không làm được nữa.** Phát bản cập nhật tự động cho máy còn app ký bằng khóa cũ; gỡ khóa công khai cũ khỏi app đã cài mà không cài lại. Khóa lộ nhưng còn giữ — phát một bản chuyển tiếp ký bằng khóa cũ: **chưa có quy trình — cần bổ sung** (tài liệu gốc chỉ ghi cài tay từng máy).

**Xác nhận đã ổn.** Trên một máy đã cài tay: trang Cài đặt, bấm **Kiểm tra bản mới** → *đang dùng bản mới nhất*; lần phát hành kế tiếp máy đó tự lên.

**Sau sự cố.** Bảng mốc: ngày đổi khóa, số bản đầu tiên ký bằng khóa mới, máy nào đã cài lại. Cất bản sao khóa mới (xem khối *Thứ cần có sẵn*).

**Gốc.** [app-windows.md mục 5d](app-windows.md#5d-tự-cập-nhật); [bao-mat-luu-tru.md mục 4](bao-mat-luu-tru.md#4-khóa-api); [quan-tri-may-chu.md mục 2](quan-tri-may-chu.md#2-người-dùng-quyền-thiết-bị) (chặn app bản cũ).

## 7. Đưa bản mới lên bị hỏng

Từ 28/11/2026 `cap_nhat.sh` kiểm khói bản mới và **tự lùi** về bản cũ khi nó không lên ([quan-tri-may-chu.md](quan-tri-may-chu.md) mục 6, đoạn *Khi đưa lên hỏng* — bảng từng dòng cuối và việc cần làm). Mục này dùng khi tự lùi không được (mã 42), khi bản cũ sau khi lùi vẫn lỗi vì cấu trúc CSDL đã nâng, hoặc khi mất kết nối giữa chừng.

**Dấu hiệu.** Dòng `cap_nhat: …` cuối cùng `dua_len.py` in ra: `ĐÃ TỰ LÙI — bản <cũ> đang chạy lại` (mã 41: máy chủ đã phục vụ lại bằng bản cũ — không còn là sự cố, chỉ cần sửa bản mới); `HỎNG, KHÔNG LÙI ĐƯỢC — …` (mã 42: **không phục vụ đủ**); `Dừng: lệnh ssh thoát mã 255` (mất kết nối — script trên máy chủ vẫn chạy tới cùng); ntfy `dịch vụ banin-api không chạy`. Không phải bản hỏng: ngay sau khi đưa bản, nhiều tab cùng tải lại có thể nhận `Máy chủ đang bận — đợi vài giây rồi thử lại.` (503 `qua_tai`, [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 11) — tự hết.

**Kiểm nhanh.** `sudo tail -n 30 /var/log/banin-cap-nhat.log` (nhật ký lượt đưa lên gần nhất — dòng `cap_nhat: bản <mới> KHÔNG LÊN — <lý do>` và dòng kết cục); `sudo bash /opt/banin/app/trung_tam/trien_khai/cap_nhat.sh kiem-khoi` (chỉ đọc: bốn phép kiểm khói trên bản đang chạy); `journalctl -u banin-api -u banin-tho -n 100`; `cat /opt/banin/app/BAN` (bản đang ở chỗ chạy), `cat /opt/banin/hong/BAN` (bản hỏng vừa bị lùi), `cat /opt/banin/cu/BAN` (bản trước, nếu còn); ở máy quản trị xem giữa hai bản có file mới trong `rust/crates/csdl/migrations/` không.

**Xử lý.**
- **Mất kết nối (255):** chờ dòng kết cục trong `/var/log/banin-cap-nhat.log` rồi xử lý theo dòng đó; chạy lại `dua_len.py` khi lượt trước chưa xong thì bị khóa một lượt chặn (mã 43, không đổi gì).
- **Mã 42:** làm theo bảng ở [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 6 (bốn dạng câu, mỗi dạng một cách). Sửa xong mà cần quay về một bản đã biết tốt thì theo B / C dưới đây.
- **A. Lỗi nhỏ, sửa được ngay:** sửa, commit, đưa bản mới lên như thường.
- **B. Bản hỏng không có migration:** đưa lại bản trước — `python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> --ban <commit ghi trong /opt/banin/cu/BAN>` (lệnh dừng vì còn việc đang làm thì thêm `--bat-chap-viec`).
- **C. Bản hỏng có migration — KHÔNG đưa bản cũ lên bằng `dua_len.py`** (bản cũ không biết migration mới: `banin-csdl len` của bản cũ từ chối vì CSDL đã có migration ngoài bộ của nó — sqlx báo `migration N was previously applied but is missing in the resolved migrations`; script tự lùi về bản đang chạy, mã 41, bản cũ không lên). Chỉ còn lùi nhanh không đổi CSDL khi bản cũ vẫn chạy được trên bảng mới (migration chỉ thêm bảng / cột — đây chính là việc `cap_nhat.sh` tự làm khi lùi, mã 41). Chỉ làm tay khi script báo mã 42 dạng `không đổi được thư mục …`: dời thư mục bản hỏng `/opt/banin/app` sang tên khác, đổi tên `/opt/banin/cu` thành `/opt/banin/app`, rồi `sudo systemctl restart banin-api banin-tho`. Không còn cách hạ cấu trúc (sqlx không có downgrade): muốn bỏ một migration thì viết migration MỚI đảo ngược dữ liệu của nó rồi đưa bản mới lên như thường.

**Xác nhận đã ổn.** `/api/v1/suc-khoe` trả `{"ok": true, …}` (trường `ban_csdl` = `sqlx-NNNN` đang chạy); `cat /opt/banin/app/BAN` đúng bản mong muốn; `sudo banin-van-hanh kiem-tra` in `ổn`; mở bản web, lưu thử một dòng.

**Sau sự cố.** Bảng mốc: bản nào hỏng, vì sao, lùi cách nào. Chạy lượt CI trên `main` trước lần đưa lên sau ([bao-tri.md](bao-tri.md) mục 3b).

**Gốc.** [may-chu-trung-tam.md mục 9](may-chu-trung-tam.md#9-máy-chủ-thật-dựng-và-cập-nhật) (đoạn *Lùi về bản cũ hơn một migration*), mục 6; [quan-tri-may-chu.md mục 6](quan-tri-may-chu.md#6-trước-khi-đưa-bản-lên--khởi-động-lại).

## 8. Máy thợ mất liên lạc / việc treo

Máy thợ = tiến trình nền trên máy Windows của quản trị viên, nhận việc OCR, đọc mã, đọc bản đồ. Việc Bước 1 / 2 / 5 và ghi sổ nền do `banin-tho` trên máy chủ làm.

**Dấu hiệu.** Việc nằm ở *chờ* hoặc *đang làm* mà tiến độ không nhích; xếp việc bị từ chối 409 `chua_co_may_tho` (không máy thợ phù hợp nào hỏi việc trong 10 phút); việc kết thúc ở lỗi `Máy làm việc này đã ngừng giữa chừng 3 lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại …`.

**Kiểm nhanh.**
- Trên máy chủ: `sudo banin-van-hanh dang-chay` — mỗi việc một dòng `việc #<số> <loại> đang làm N% — … (hạn thuê …)`.
- `sudo banin-quan-tri thiet-bi` — thiết bị loại `tho`, cột lần dùng cuối (ghi tối đa 5 phút một lần).
- Trên máy thợ: nhật ký `%LOCALAPPDATA%\BaNin\tho\nhat_ky.txt`; Task Scheduler, tác vụ **BaNin\May tho** có đang chạy.

**Xử lý.**
1. Máy thợ tắt, ngủ, mất mạng: bật lại và đăng nhập Windows — tác vụ tự chạy khi đăng nhập.
2. Tiến trình treo: Task Scheduler → **BaNin\May tho** → *End* rồi *Run*; hoặc `python -X utf8 -m trung_tam.tho cai-tu-chay --may-chu https://<máy chủ>` (đăng ký lại, chạy ngay).
3. Muốn thấy nhật ký trực tiếp: *End* tác vụ trước (một máy chỉ chạy một bản), rồi `python -X utf8 -m trung_tam.tho chay --may-chu https://<máy chủ>`.
4. Máy thợ bị máy chủ từ chối (khóa thợ đã thu hồi): `python -X utf8 -m trung_tam.tho dang-ky --may-chu https://<máy chủ>` rồi bước 2.
5. Việc của `banin-tho` trên máy chủ treo: `journalctl -u banin-tho -n 100`, rồi `sudo systemctl restart banin-tho`.
- **Việc tự được nhận lại khi nào.** Khi **hết hạn thuê** và có máy hỏi việc; quá hạn thuê hơn 30 phút thì `banin-tho` tự trả việc về hàng đợi (lượt quét mỗi phút, 28/11/2026) dù không máy nào hỏi. Máy thợ thuê 300 giây và gia hạn dần khi còn sống; Bước 5 trên máy chủ 1.800 giây, Bước 1 600 giây. Dừng / khởi động lại `banin-tho` giữa một việc thì việc về hàng ngay và chạy lại từ đầu khi dịch vụ lên. Quá hạn đủ 3 lần nhận thì việc bị đặt lỗi, phải xếp lại. Không muốn chờ: hủy việc trên giao diện rồi xếp lại.

**Xác nhận đã ổn.** `sudo banin-van-hanh dang-chay` thấy tiến độ tăng hoặc `0 việc đang làm`; nhật ký máy thợ có dòng nhận việc mới; việc trên giao diện sang *xong*.

**Sau sự cố.** Việc bị đặt lỗi sau 3 lần: ghi bảng mốc hồ sơ / phiên nào làm máy ngừng. Máy thợ hay ngủ: xem cài đặt nguồn của Windows.

**Gốc.** [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5e (hạn thuê), 5n (máy thợ); [quan-tri-may-chu.md mục 6](quan-tri-may-chu.md#6-trước-khi-đưa-bản-lên--khởi-động-lại).

## Diễn tập mỗi quý

Lượt thử khôi phục tự động đã có: `banin-thu-khoi-phuc` 03:30 Chủ nhật (bản mới nhất vào CSDL tạm, so từng bảng, tải thử tệp kho; không đạt thì ntfy `Bá Nin: thử khôi phục KHÔNG đạt`). Nó không chứng minh được việc **dựng một máy mới**. Mỗi quý một lần:

1. Tạo một máy thử, tên miền thử riêng (không trỏ tên miền thật), dựng như mục 1.D bước 1; bấm giờ từ lúc tạo máy tới lúc `/api/v1/suc-khoe` của máy thử trả `ok`. Ngay sau khi dựng: `sudo systemctl stop banin-sao-luu.timer banin-thu-khoi-phuc.timer banin-kho-drive.timer banin-ban-giao.timer banin-muc-luc.timer banin-han-luu.timer banin-bao-cao-ngay.timer banin-so-theo-doi-sheet.timer banin-phan-loai-sheet.timer` (kể cả `banin-thu-khoi-phuc`: lượt 03:30 Chủ nhật của nó đọc bản sao lưu + tệp mẫu từ Drive) và kiểm `/etc/banin/trung_tam.env` của máy thử **không có** `TRUNG_TAM_KHO_DRIVE_TOKEN` — máy thử không được ghi lên Drive/Sheet thật, không cấp token Drive cho nó (bước 3–4 của 1.D lấy bản sao lưu từ Drive nên diễn tập không làm theo hai bước đó).
2. Khôi phục trọn cả CSDL + kho tệp từ **bản sao thứ hai của máy quản trị** (không đụng Drive thật): chép bản dump muốn dùng + tệp `.sha256` của nó và cả `kho_tep` lên máy thử như [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3 đoạn *Khi Drive không dùng được*; chép bản sao khóa mã hóa lên máy thử và ghi `SAO_LUU_VAN_TAY` như bước 3 của 1.D (phần khóa), `sudo banin-van-hanh khoa van-tay` phải đúng dấu vân tay đã ghi. Rồi `sudo systemctl stop banin-api banin-tho`, **PHÁ HỦY** `sudo -u postgres dropdb banin` (chỉ CSDL trống của máy thử), `sudo banin-van-hanh khoi-phuc --nguon /var/lib/banin-khoi-phuc --csdl banin --kho-tep /var/lib/banin/kho_tep`, `sudo chown -R banin:banin /var/lib/banin/kho_tep`, xóa `/var/lib/banin-khoi-phuc`. Không chạy lại `cai_van_hanh.sh` (nó bật lại các timer vừa dừng), không thêm token Drive — kho tệp lúc đó chỉ nằm trên đĩa máy thử, đĩa phải đủ chỗ cho cả kho.
3. `sudo systemctl start banin-api banin-tho` (bước 10 của 1.D); trên máy thử: `/api/v1/suc-khoe` trả `ok`, `sudo banin-quan-tri thiet-bi` in danh sách thiết bị như máy thật, mở được một hồ sơ cũ có ảnh trong kho tệp. Xong thì xóa máy thử (nó giữ một bản dữ liệu thật).
4. Ghi kết quả vào bảng dưới (ngày mới nhất là ngày cổng VH-9 xét); bước nào sổ tay tả sai hay thiếu thì sửa sổ tay trong cùng lần. Trước và sau buổi diễn tập chạy cổng kiểm khô `scripts/kiem_cong_van_hanh.py --chi VH-9` ([quan-tri-may-chu.md](quan-tri-may-chu.md) mục 9) — script chỉ đọc, không bật timer hay hạn lưu trên máy thử.

| Ngày | Người làm | Bản CSDL dùng | Thời gian thật (tạo máy → `suc-khoe` ok) | Kết quả, chỗ vướng |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |
