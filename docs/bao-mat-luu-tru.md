# Bảo mật và lưu trữ

Dữ liệu cá nhân (CCCD, GCN, ảnh trang) nằm trong `data/`, không vào kho mã; khóa API và token Google chỉ ở `.secrets/`. Những gì đã được người dùng duyệt (OCR bằng LLM, kho Google Drive) ghi kèm ngày. Chi tiết kho Drive (token DPAPI, chia sẻ theo địa bàn, yêu cầu) ở [kho-drive.md](kho-drive.md); cài khóa API ở [cai-dat.md](cai-dat.md) mục 3.

Mục lục

1. [Dữ liệu cá nhân và kho mã](#1-dữ-liệu-cá-nhân-và-kho-mã)
2. [OCR bằng LLM](#2-ocr-bằng-llm)
3. [Kho Google Drive](#3-kho-google-drive)
4. [Khóa API](#4-khóa-api)
5. [Không xóa, không ghi đè](#5-không-xóa-không-ghi-đè)
6. [Máy chủ tiếp nhận trên mạng LAN](#6-máy-chủ-tiếp-nhận-trên-mạng-lan)
7. [Văn bản cho phép của đơn vị](#7-văn-bản-cho-phép-của-đơn-vị)

---

## 1. Dữ liệu cá nhân và kho mã

- `data/<tỉnh>/<phường>/`, `data/chuan/` chứa dữ liệu cá nhân: không commit (đã có `.gitignore`), không sao chép ra ngoài đơn vị. Log chỉ ghi tên file, mã hồ sơ, số lượng.
- File tạm ngoài `data/` (rà soát T4-111 / T9-201 / T9-902, 29/10/2026): bản chuyển đổi Excel TDP của LibreOffice (`%TEMP%\gtdd_xlsx_*`) xóa ngay sau khi nạp (file đang bị phần mềm diệt virus / lập chỉ mục giữ thì để lại, không làm hỏng lần đọc — rà soát RV-8); DXF tạm của đọc bản đồ (`%TEMP%\gtdd_<tờ>_<pid>*.dxf`, gồm file model phụ — có nhãn chủ sử dụng) xóa ngay khi đọc xong hay lỗi, file sót của lần bị Hủy / `--dung` dọn ở lần đọc sau (cũ hơn 1 giờ). Trước ngày đó cả hai nằm lại `%TEMP%` mãi — máy đã chạy bản cũ thì xóa tay `%TEMP%\gtdd_xlsx_*` và `%TEMP%\gtdd_*.dxf`. Ảnh trang của Bước 4 (`%TEMP%\gtdd_anh_*` — ảnh GCN / CCCD dựng từ PDF để OCR) và đơn đăng ký lúc tạo PDF (`%TEMP%\gtdd_don_*`: `don.html`, `don.pdf`, hồ sơ trình duyệt tạm) xóa ngay khi xong hồ sơ / tạo xong PDF; bấm **Dừng** giữa Bước 4 (tiến trình con bị dừng cứng trước khi kịp dọn) hoặc file đang bị chương trình khác giữ thì thư mục nằm lại. Từ 12/11/2026 `config.don_thu_muc_tam_sot` xóa các thư mục mang đúng hai tiền tố đó cũ hơn 1 giờ (`config.TAM_SOT_GIAY`) mỗi lần khởi động máy chủ giao diện (`chay_giao_dien.bat`) và mỗi lần bắt đầu Bước 4 — không đụng file hay thư mục nào khác trong `%TEMP%`; máy đã chạy bản cũ thì lần khởi động đầu sau khi cập nhật tự dọn phần sót. Hồ sơ LibreOffice `data/_he_thong/libreoffice/p<pid>/` không chứa dữ liệu, xóa khi tiến trình thoát.
- Vùng tạm kho (`GTDD_KHO_TAM`, mặc định `C:\GTDD_TAM`) siết quyền bằng `icacls` để chỉ tài khoản Windows đang chạy đọc được; ổ không có quyền NTFS (USB / exFAT) thì không siết được — bộ chạy in `⚠ Không siết được quyền vùng tạm …` (T4-205). Máy dùng chung nhiều tài khoản: để vùng tạm trên ổ NTFS.
- Kho mã git (tạo 25/10/2026) gồm code, test, tài liệu, mẫu Word và bảng tra. `.gitignore` loại: `data/` trừ `templates/` và README, mẫu Excel `data/templates/excel/*.xlsx` (báo cáo thật 20-10), `data/cau_hinh.json`, `.secrets/`, `tools/tessdata/*.traineddata`, `graphify-out/`, `.claude/settings.local.json`, cache Python, file khóa Office `~$*`.
- Lưu ý: 12/11/2026 các dòng OCR thật từng chép trong test, chú thích mã và tài liệu (họ tên, số CCCD/CMND, số phát hành GCN, số vào sổ) đã thay bằng dữ liệu giả cùng hình dạng (23 file: `tests/test_ocr_modules.py`, `tests/test_cachnhap.py`, `tests/test_review_roundtrip.py`, chú thích trong `scripts/ocr/`, ví dụ trong `docs/cac-buoc.md`…); lịch sử git trước ngày đó vẫn còn bản cũ nên kho mã vẫn chỉ để nội bộ / riêng tư. Cùng ngày thay nốt 33 số phát hành GCN đứng một mình (không kèm họ tên hay số giấy tờ) trong ví dụ và test của trang Đổi tên theo mã GCN, Tiếp nhận hồ sơ và máy chủ tiếp nhận (25 file: `tests/test_doi_ten_gcn.py`, `tests/test_may_chu_*.py`, câu ví dụ trong `scripts/doi_ten_gcn.py`, `scripts/may_chu/kho_tam.py`, `ui/web/src/pages/doi_ten_gcn.vue`, `data/templates/may_chu/index.html`, HUONG_DAN_SU_DUNG.md…): giữ chữ cái và ba số cuối, đổi các số đầu. Ví dụ mới viết thêm thì đặt số ra, đừng chép từ hồ sơ thật.

---

## 2. OCR bằng LLM

- **OCR bằng LLM (từ 22/10/2026, người dùng xác nhận):** ảnh từng trang GCN/CCCD đi qua 9router cục bộ tới nhà cung cấp GPT. Việc này cần được đơn vị cho phép theo quy định bảo vệ dữ liệu cá nhân (văn bản ghi ở mục 7); muốn giữ cục bộ hoàn toàn phải bật lại Tesseract (`config.TESSERACT_ENABLED = True`, `OCR_ENGINE = 'tesseract'`), chất lượng thấp hơn nhiều.

---

## 3. Kho Google Drive

- **Kho Google Drive (kế hoạch người dùng duyệt 26/10/2026):** dữ liệu cá nhân (CCCD, GCN, ảnh trang) sẽ lưu trên Drive của một Gmail kho riêng, chia sẻ theo từng thư mục địa bàn cho Gmail từng người; người không được chia sẻ không thấy. Token Google mã hóa DPAPI trong `.secrets/`, không qua biến môi trường/tham số/log; token kho chỉ ở máy quản trị. Cũng cần đơn vị cho phép như việc OCR bằng LLM.

---

## 4. Khóa API

- Khóa API chỉ đọc từ biến môi trường, không ghi vào code/log/chat; lộ khóa thì tạo khóa mới.

---

## 5. Không xóa, không ghi đè

- Script không xóa, không ghi đè kết quả (Bước 4 `--ghi-de` chỉ chuyển kết quả cũ vào `_cu_<thời gian>/`); việc lưu/xóa hồ sơ theo quy định đơn vị.
- Ngoại lệ — bản sao lưu app tự chép trước mỗi lần ghi được dọn theo số lượng: `theo_doi/sao_luu/` (sổ theo dõi) và `dot/<phiên>/log/sao_luu_ra_soat/` (bảng rà soát) giữ 30 bản mới nhất cộng mỗi ngày một bản cho 14 ngày gần nhất có bản sao lưu (`config.don_sao_luu`, 11–12/11/2026); bản cũ hơn bị xóa khi có lần ghi kế. Bản sao lưu mỗi ngày của file phân loại (`dot/<phiên>/phan_loai/sao_luu/`) và của nhật ký quy chủ (`ban_do/sao_luu/nhat_ky_quy_chu_<ngày>.xlsx`, 12/11/2026) không bị dọn.
- **Hạn lưu bản cũ: 90 ngày, dọn bằng lệnh chạy tay** (người dùng chốt 12/11/2026). Các thư mục chương trình dời bản cũ sang — `_cu_<giờ>/` (kết quả cũ của Bước 3 / Bước 4, hồ sơ gỡ khỏi phiên, bản cũ của đơn đã lưu, file / bộ bản đồ đã bỏ), `_xoa/` (ảnh đã thay / bỏ của hồ sơ chụp từ điện thoại), `tiep_nhan/_thu_hoi/<giờ>_<id>/` (hồ sơ đã chuyển bị thu hồi) — giữ ảnh GCN / CCCD / đơn và chỉ lớn dần. Chương trình vẫn **không tự xóa**: `python -X utf8 scripts/don_cu.py` liệt kê các bản cũ của địa bàn không được ghi thêm gì trong 90 ngày (tuổi tính từ lần ghi cuối của thư mục và mọi thứ bên trong — tức lúc bản cũ bị dời sang, không phải lúc file gốc được tạo) kèm số ngày và dung lượng; `--cu-hon <số ngày>` đổi hạn; chỉ khi thêm `--xac-nhan` mới xóa, và xóa hẳn (không vào Thùng rác). Nên chạy lệnh liệt kê mỗi tháng một lần, xem danh sách rồi mới chạy lại với `--xac-nhan`. Hạn 90 ngày là mặc định của dự án; đơn vị có quy định lưu trữ khác thì theo quy định đó.

---

## 6. Máy chủ tiếp nhận trên mạng LAN

- **Máy chủ tiếp nhận hồ sơ từ điện thoại** (09/11/2026, người dùng chốt; [cac-buoc.md](cac-buoc.md) mục 5c): `scripts/may_chu_tiep_nhan.py` nghe trên **mọi card mạng** cổng 8510 (`config.MAY_CHU_CONG`) — phần duy nhất của hệ ra khỏi `127.0.0.1`; Máy chủ giao diện (`scripts/may_chu_giao_dien.py`, cổng 8501) vẫn chỉ nghe `127.0.0.1` và từ chối Host / Origin lạ (`ui/api/ranh_gioi.py`). Giao thức: từ 12/11/2026 là **HTTPS chứng chỉ tự ký** trên chính cổng đó (trước đó HTTP không mã hóa; người dùng chốt đổi khi làm chế độ tripod — trình duyệt chỉ cho mở camera trong trang qua HTTPS — và chốt một cổng, không mở thêm cổng): ảnh GCN / CCCD đi qua Wi-Fi cơ quan có mã hóa đường truyền, nhưng chứng chỉ do chính máy này ký nên điện thoại không tự xác nhận được máy chủ — người dùng bấm chấp nhận cảnh báo một lần, hoặc cài chứng chỉ CA của máy (`/ca.crt`). App Bá Nin Quét (Android) thì xác nhận được: mã QR / liên kết ghép nối kèm vân tay SHA-256 của CA (`fp=`, 14/11/2026), app so CA tải về với vân tay ấy trước khi gửi PIN, lệch thì từ chối; gõ địa chỉ tay thì app hiện vân tay để người dùng so với đoạn sau `fp=` của liên kết dưới mã QR. Vân tay là thông tin công khai (băm của chứng chỉ công khai), không phải bí mật. CA và khóa riêng nằm ở `data/_he_thong/tiep_nhan/tls/` (không vào git, không chép sang máy khác; khóa riêng ghi quyền chỉ chủ sở hữu đọc. CA mang ràng buộc tên: chỉ ký được cho `localhost` và các dải IP nội bộ, nên lỡ lộ `ca_khoa.pem` thì điện thoại đã cài CA cũng không bị giả mạo trang web nào ngoài mạng nội bộ); máy thiếu `cryptography` hoặc chạy `--khong-https` thì vẫn là HTTP dạng rõ. Vẫn chỉ dùng trong mạng nội bộ tin cậy, không mở cổng ra Internet; ở chế độ tripod trang điện thoại chỉ mở camera khi người dùng bật màn *Chế độ tripod* và chỉ chụp khi máy tính (127.0.0.1) ra lệnh qua API quản trị; luật tường lửa của `mo_cong_tiep_nhan.ps1` (nút Mở nhận hồ sơ tự chạy với `-TuDong`, Windows hỏi quyền quản trị một lần) chỉ cho `LocalSubnet`, hồ sơ mạng Riêng tư / Miền.
- **Ghép nối**: điện thoại chỉ ghép được khi trang Tiếp nhận hồ sơ đang **Mở nhận hồ sơ** — một PIN phiên 4 chữ số (`config.MAY_CHU_PIN_SO`, 6 → 4 theo người dùng 10/11/2026 — 10 000 khả năng, đủ nhờ chặn 12 lần sai / 10 phút theo IP) dùng chung (ghi `thiet_bi.json`, đổi mỗi lần mở; **Đóng nhận hồ sơ** thu hồi mọi máy), hoặc PIN một lần 10 phút chỉ trong bộ nhớ; cả hai sinh qua API quản trị chỉ nhận từ `127.0.0.1`. PIN phiên là bí mật ở mức phòng làm việc (ai cùng Wi-Fi và biết PIN thì ghép được tới khi Đóng) — đóng phiên khi xong buổi; điện thoại nhận cookie `gtdd_tb` 12 giờ, sổ `data/_he_thong/tiep_nhan/thiet_bi.json` chỉ giữ **sha256 của token**, tên thiết bị, IP, lần dùng cuối; **Thu hồi** trên trang vô hiệu cookie ngay. Sai PIN 12 lần / 10 phút theo IP → chặn tạm; sai tổng cộng 30 lần (mọi IP cộng lại, kể từ lần mở phiên) → máy chủ **ngừng nhận ghép máy mới** (phiên đóng, PIN phiên và PIN một lần hết tác dụng, kể cả PIN đúng) tới khi người trên máy bấm **Mở nhận hồ sơ** lại (PIN mới) — máy đã ghép không bị thu hồi. 11/11/2026: chặn theo IP không đủ khi người trong mạng đổi được nhiều IP; bản đầu (PR #160) chỉ đổi PIN rồi nhận đoán tiếp nên gần như không giảm số lần đoán cần — khóa hẳn thì mỗi lần mở lại kẻ dò chỉ có tối đa 30 lần đoán (≈ 0,3 %). Yêu cầu ghi phải mang header `X-GTDD: 1` và `Origin` cùng host (chống trang web khác trong điện thoại gọi API bằng cookie sẵn có); phản hồi `no-store`.
- **Ranh giới của cổng 8510** (rà soát 12/11/2026): mọi yêu cầu, kể cả GET và file tĩnh, phải có header `Host` là `localhost` / `127.0.0.1` / IP LAN hiện hành của máy (`--ip`, `GTDD_MAY_CHU_IP`, hoặc tự dò — dò lại khi máy đổi mạng; máy nhiều card mạng: chính địa chỉ IP mà kết nối đi tới) kèm đúng cổng, không thì 403 (`may_chu/ung_dung.py` `CauHinh.host_dung`, cùng cách với `ui/api/ranh_gioi.py` của cổng 8501). Trước đó máy chủ chỉ so `Origin` với chính `Host` của yêu cầu và phần `/quan-tri` chỉ xét địa chỉ máy gọi: khi máy chủ rơi về HTTP (`--khong-https`, thiếu `cryptography`, không sinh được chứng chỉ), một trang web lạ mở trên chính máy này trỏ tên miền của nó về `127.0.0.1:8510` (DNS rebinding) gọi được phần quản trị (đọc PIN, mở phiên). Hệ quả: mở trang chụp bằng tên máy (`http://TEN-MAY:8510`) không còn được — dùng địa chỉ IP trong mã QR. Ảnh tải lên khai quá 60 triệu điểm ảnh (`config.MAY_CHU_DIEM_ANH_TOI_DA`) bị từ chối **trước khi giải mã** (413): file vài chục byte khai kích thước khổng lồ không còn bắt máy chủ cấp vài GB RAM; giải mã / nén ảnh và ghi trang chạy trong nhóm luồng nên một ảnh nặng không chặn lượt chờ lệnh của điện thoại tripod. Lỗi trả về điện thoại là câu do dự án viết; chữ của Python / hệ điều hành (kể cả đường dẫn có tên tài khoản Windows trong lỗi đọc `ho_so.json`) chỉ in ra nhật ký `tiep_nhan.log` trên máy chủ.
- **Dữ liệu cá nhân** trong vùng chờ `data/<địa bàn>/tiep_nhan/<ngày>/<id>/` (ảnh GCN / CCCD, thôn, tên thiết bị) nằm trong `data/` như mọi dữ liệu khác (không commit, không chép ra ngoài); ảnh lưu lại đã **bỏ EXIF** (vị trí GPS của điện thoại); ảnh bị thay / bỏ vào `_xoa/`, không xóa (mục 5). Ảnh chỉ ra ngoài máy theo đường OCR đã duyệt (mục 2) khi chạy Bước 4; RapidOCR đọc mã GCN chạy trên máy, không gửi đi đâu. Nhật ký `tiep_nhan.log` không ghi nội dung ảnh.
- **CCCD + chữ ký cho trang Nhập đơn đăng ký** (10/11/2026): ảnh hai mặt thẻ và chữ ký điện thoại gửi lên nằm ở `data/_he_thong/tiep_nhan/_don/<id>/` (theo máy) — cắt thẻ, đọc mã QR / chữ in (OpenCV, RapidOCR) **chạy trên máy, không gửi đi đâu**; phiên cũ hơn 24 giờ tự xóa khi mở đơn mới. Điện thoại đã ghép nối nào cũng xem được họ tên, số và ảnh thẻ của **đơn đang mở** qua `/api/don` (cùng mức tin cậy thiết bị như ảnh hồ sơ chụp — Thu hồi điện thoại lạ ở trang Tiếp nhận hồ sơ). Chỉ khi bấm **Lưu vào hồ sơ** ảnh mới vào `ho_so_quet` (PDF đơn + PDF CCCD), rồi theo đường OCR đã duyệt khi chạy Bước 4. Tạo PDF dùng Edge / Chrome không giao diện với thư mục hồ sơ trình duyệt tạm (xóa ngay sau khi in). Chữ ký trên điện thoại là **ảnh chữ ký**, không phải chữ ký số có chứng thư — giá trị pháp lý như chữ ký tay trên giấy là việc của đơn vị tiếp nhận (người dùng chọn kiểu ký này 10/11/2026).
- **Sổ đơn đã lưu** (11/11/2026): khi bấm Lưu vào hồ sơ, ảnh chữ ký và hai mặt thẻ đã cắt của phiên đơn được chép vào `data/<địa bàn>/nhap_don/<ngày>/<id>/` cùng nội dung ô nhập (`don.json`) để sửa đơn sau này dựng lại được PDF — **không còn tự xóa sau 24 giờ** như phiên đơn. Cùng loại dữ liệu cá nhân với `<Mã> - GT.pdf` / `<Mã> - GCN.pdf` đã nằm trong hồ sơ của địa bàn, cùng nằm trong `data/` (không commit, không chép ra ngoài, không lên kho Drive — trang chỉ chạy chế độ máy). Sửa / xóa đơn và Thu hồi hồ sơ không xóa byte nào: bản cũ nằm trong `_cu_<giờ>/` (của bản ghi, của phiên) và `tiep_nhan/_thu_hoi/` — dọn bằng `scripts/don_cu.py` khi quá hạn lưu (mục 5).
- Điện thoại người dùng: trang web không lưu ảnh (chỉ `localStorage` tên thiết bị, thôn vừa chọn); ảnh chụp bằng nút Chụp của trang đi thẳng lên máy chủ, ảnh chụp bằng app Camera rồi chọn qua Album nằm lại trong thư viện ảnh của điện thoại — quy định xóa theo đơn vị.

---

## 7. Văn bản cho phép của đơn vị

Hai việc đưa dữ liệu cá nhân ra ngoài máy (mục 2 và 3) đều ghi "cần đơn vị cho phép". Bảng này là chỗ ghi lại văn bản đó; rà soát kiến trúc 12/11/2026 thấy chưa có dòng nào được điền. **Người quản trị điền** khi có văn bản — phần mềm không kiểm bảng này, và chưa điền không có nghĩa là chưa được phép, chỉ là chưa có gì để đối chiếu khi cần.

| Việc | Dữ liệu ra ngoài máy | Số / ký hiệu văn bản | Ngày | Người ký | Phạm vi, thời hạn |
|---|---|---|---|---|---|
| OCR bằng LLM qua 9router (mục 2, dùng từ 22/10/2026) | Ảnh từng trang GCN / CCCD / đơn gửi tới nhà cung cấp model | *chưa ghi* | *chưa ghi* | *chưa ghi* | *chưa ghi* |
| Kho Google Drive + Sheets (mục 3, kế hoạch duyệt 26/10/2026) | Hồ sơ quét, sổ theo dõi, bảng rà soát trên Drive của Gmail kho | *chưa ghi* | *chưa ghi* | *chưa ghi* | *chưa ghi* |

Khi đổi nhà cung cấp model, đổi tài khoản kho hay mở rộng sang địa bàn khác, xem lại phạm vi của văn bản đã ghi và sửa dòng tương ứng.
