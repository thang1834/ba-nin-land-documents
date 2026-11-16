# Bảo mật và lưu trữ

Dữ liệu cá nhân (CCCD, GCN, ảnh trang) nằm trong `data/`, không vào kho mã; khóa API và token Google chỉ ở `.secrets/`. Những gì đã được người dùng duyệt (OCR bằng LLM, kho Google Drive) ghi kèm ngày. Chi tiết kho Drive (token DPAPI, chia sẻ theo địa bàn, yêu cầu) ở [kho-drive.md](kho-drive.md); cài khóa API ở [cai-dat.md](cai-dat.md) mục 3.

Mục lục

1. [Dữ liệu cá nhân và kho mã](#1-dữ-liệu-cá-nhân-và-kho-mã)
2. [OCR bằng LLM](#2-ocr-bằng-llm)
3. [Kho Google Drive](#3-kho-google-drive)
4. [Khóa API](#4-khóa-api)
5. [Không xóa, không ghi đè](#5-không-xóa-không-ghi-đè)
6. [Tiếp nhận từ điện thoại và trang Nhập đơn](#6-tiếp-nhận-từ-điện-thoại-và-trang-nhập-đơn)
7. [Văn bản cho phép của đơn vị](#7-văn-bản-cho-phép-của-đơn-vị)
8. [Máy chủ trung tâm mở ra Internet](#8-máy-chủ-trung-tâm-mở-ra-internet)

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
- Máy chủ trung tâm (`trung_tam/`, 14/11/2026): chuỗi kết nối PostgreSQL (có mật khẩu role) chỉ ở biến môi trường hoặc `.secrets/trung_tam.env` (không vào git; trên máy dev do `trung_tam/tao_csdl_dev.ps1` sinh mật khẩu ngẫu nhiên — mật khẩu tài khoản `postgres` chỉ gõ vào psql, không lưu). Phiên đăng nhập của app chỉ lưu sha256 trong CSDL ([may-chu-trung-tam.md](may-chu-trung-tam.md)). Từ 15/11/2026 CSDL này còn giữ **dòng rà soát** (họ tên, số định danh, ngày sinh, địa chỉ, thửa đất — bảng `ra_soat_dong`) và nhật ký trước / sau từng ô đã sửa: dữ liệu cá nhân như `data/`, chỉ vào CSDL khi quản trị chạy lệnh `nhap-ra-soat`; CSDL dev trên máy không để dữ liệu thật (thử bằng dữ liệu giả, lượt so bảng thật chạy trong giao dịch rồi hủy). **Kho tệp** của máy chủ (`TRUNG_TAM_KHO_TEP`, 15/11/2026) giữ bản sao PDF quét GCN / giấy tờ của hồ sơ, bảng `ho_so` giữ văn bản OCR từng trang — cũng là dữ liệu cá nhân như `data/`: thư mục kho tệp đặt ngoài cây mã nguồn, không vào git, chỉ lên khi quản trị chạy `nhap-ho-so`; ảnh trang chỉ trả cho người đã đăng nhập có quyền xem địa bàn. Danh sách đã làm (bảng `da_lam_dong`: mã GCN, tên chủ, địa chỉ thửa) và sổ bàn giao (bảng `ban_giao`) cũng nằm trong CSDL này từ 15/11/2026, chỉ lên khi quản trị chạy `nhap-da-lam` / `nhap-ban-giao` hoặc người có quyền sửa địa bàn đánh dấu bàn giao. Báo cáo Bước 5 xuất trên máy chủ (15/11/2026) là file xlsx trong kho tệp — cùng mức dữ liệu cá nhân như báo cáo trong `dot/<phiên>/bao_cao/`, chỉ tải được khi đã đăng nhập và có quyền xem địa bàn; vùng tạm của mỗi lượt xuất nằm trong thư mục tạm của hệ điều hành và bị xóa khi xong. Sổ theo dõi (bảng `theo_doi_thua`: tên chủ, địa chỉ thửa, tình trạng GCN) cũng nằm trong CSDL này từ 15/11/2026, chỉ lên khi quản trị chạy `nhap-so-theo-doi`. Đẩy dữ liệu qua mạng (`trung_tam.day_len`, 15/11/2026): chỉ quản trị viên đã đăng nhập, bằng phiên của app trong Windows Credential Manager (hoặc biến `TRUNG_TAM_PHIEN` — không ghi vào file / lịch sử lệnh); nội dung đi trong kết nối tới máy chủ nên máy chủ thật phải dùng `https://`. **Máy chủ thật** (máy Oracle, 15/11/2026 — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 9): chỉ mở cổng 22 (SSH bằng khóa, không mật khẩu), 80 và 443; API và PostgreSQL chỉ nghe trong máy, ra ngoài qua Caddy với chứng thư Let's Encrypt; CSDL vào bằng socket của máy nên không có mật khẩu CSDL; kho tệp chỉ người dùng dịch vụ đọc được; khóa SSH của máy chủ ở `.secrets/oracle_vps`, khóa API Oracle ở `.secrets/oci/` (không vào git). Từ lúc này dữ liệu thật của các phiên đã đẩy (dòng rà soát, PDF GCN / giấy tờ, sổ theo dõi) nằm trên máy thuê ở nước ngoài (Singapore). Từ 15/11/2026 có bản sao lưu CSDL + kho tệp trên Drive của tài khoản kho (token phạm vi `drive.file`, chỉ thấy file máy chủ tạo — [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3); từ 16/11/2026, khi bật `TRUNG_TAM_KHO_DRIVE_TOKEN`, chính bản trên Drive là bản gốc của kho tệp (PDF GCN / giấy tờ), đĩa máy chủ chỉ giữ bộ đệm — token đó nhóm người dùng dịch vụ đọc được (640) để máy chủ tải tệp về. **Trang giao diện gọi thẳng máy chủ trung tâm** (15/11/2026 — [app-windows.md](app-windows.md) mục 5c): app Bá Nin trao địa chỉ máy chủ + phiên đăng nhập cho đúng cửa sổ giao diện ở `http://127.0.0.1:8501` (một lệnh, capability riêng); trang giữ phiên trong bộ nhớ, không ghi `localStorage`; máy chủ trung tâm chỉ trả header CORS cho các nguồn gốc của app (`TRUNG_TAM_NGUON_GOC`). Dòng rà soát và ảnh trang của máy chủ trung tâm khi đó hiện trong trình duyệt của app như dữ liệu của máy này.
- App Windows (`vo_app/`, 14/11/2026): phiên đăng nhập máy chủ trung tâm nằm trong **Windows Credential Manager** (dịch vụ `BaNin`, mỗi địa chỉ máy chủ một mục) — không ghi file, không sang phần giao diện của app; đăng xuất, máy chủ trả 401 (thu hồi thiết bị, khóa người, hết hạn) thì app xóa mục đó. Mật khẩu Google gõ trong trình duyệt của máy, app không thấy; app chỉ nhận ID token rồi gửi máy chủ. Client OAuth loại Desktop (kể cả `client_secret`) gắn vào app lúc dựng từ `.secrets/google_client.json` — Google coi secret của client Desktop không phải bí mật, luồng dựa vào PKCE + cổng 127.0.0.1; file đó vẫn không vào git ([app-windows.md](app-windows.md) mục 5b).
- App tự cập nhật (15/11/2026): bộ cài bản mới lấy từ máy chủ trung tâm qua https, **không cần đăng nhập** (bộ cài không chứa dữ liệu của ai). App chỉ cài bộ cài đúng chữ ký của khóa riêng `.secrets/cap_nhat_app.key` (không mật khẩu, không vào git; khóa công khai nằm trong app) — chiếm được máy chủ cũng không đẩy được bản lạ. Mất khóa riêng thì các máy đã cài không nhận được bản cập nhật nào nữa: sao lưu nó cùng các bí mật khác; lộ khóa thì tạo khóa mới, dựng lại và cài tay từng máy ([app-windows.md](app-windows.md) mục 5d).
- Cập nhật thư mục Bá Nin từ app (15/11/2026): gói mã (mã đã biên dịch + `ui/web/dist` + client OAuth của kho Drive) tải từ máy chủ trung tâm **phải đăng nhập** (`/api/v1/goi-ma`), ký bằng cùng khóa `.secrets/cap_nhat_app.key`; app kiểm sha256 + chữ ký (chữ ký phải mang đúng tên tệp) rồi mới đụng vào thư mục, thay `scripts/` `ui/` `python/` và giữ nguyên `data/`, `.secrets/` của máy; thư mục mã nguồn (có `.git`) không bao giờ bị đè. Máy chủ bị chiếm chỉ có thể phát lại một gói cũ do quản trị đã ký ([app-windows.md](app-windows.md) mục 5e).

---

## 5. Không xóa, không ghi đè

- Script không xóa, không ghi đè kết quả (Bước 4 `--ghi-de` chỉ chuyển kết quả cũ vào `_cu_<thời gian>/`); việc lưu/xóa hồ sơ theo quy định đơn vị.
- Ngoại lệ — bản sao lưu app tự chép trước mỗi lần ghi được dọn theo số lượng: `theo_doi/sao_luu/` (sổ theo dõi) và `dot/<phiên>/log/sao_luu_ra_soat/` (bảng rà soát) giữ 30 bản mới nhất cộng mỗi ngày một bản cho 14 ngày gần nhất có bản sao lưu (`config.don_sao_luu`, 11–12/11/2026); bản cũ hơn bị xóa khi có lần ghi kế. Bản sao lưu mỗi ngày của file phân loại (`dot/<phiên>/phan_loai/sao_luu/`) và của nhật ký quy chủ (`ban_do/sao_luu/nhat_ky_quy_chu_<ngày>.xlsx`, 12/11/2026) không bị dọn.
- **Hạn lưu bản cũ: 90 ngày, dọn bằng lệnh chạy tay** (người dùng chốt 12/11/2026). Các thư mục chương trình dời bản cũ sang — `_cu_<giờ>/` (kết quả cũ của Bước 4 — và đơn Word cũ của Bước 3 đã gỡ 16/11/2026, hồ sơ gỡ khỏi phiên, bản cũ của đơn đã lưu, file / bộ bản đồ đã bỏ), `_xoa/` (ảnh đã thay / bỏ của hồ sơ chụp từ điện thoại), `tiep_nhan/_thu_hoi/<giờ>_<id>/` (hồ sơ đã chuyển bị thu hồi) — giữ ảnh GCN / CCCD / đơn và chỉ lớn dần. Chương trình vẫn **không tự xóa**: `python -X utf8 scripts/don_cu.py` liệt kê các bản cũ của địa bàn không được ghi thêm gì trong 90 ngày (tuổi tính từ lần ghi cuối của thư mục và mọi thứ bên trong — tức lúc bản cũ bị dời sang, không phải lúc file gốc được tạo) kèm số ngày và dung lượng; `--cu-hon <số ngày>` đổi hạn; chỉ khi thêm `--xac-nhan` mới xóa, và xóa hẳn (không vào Thùng rác). Nên chạy lệnh liệt kê mỗi tháng một lần, xem danh sách rồi mới chạy lại với `--xac-nhan`. Hạn 90 ngày là mặc định của dự án; đơn vị có quy định lưu trữ khác thì theo quy định đó.

---

## 6. Tiếp nhận từ điện thoại và trang Nhập đơn

- **Tiếp nhận hồ sơ từ điện thoại qua máy chủ trung tâm** (15/11/2026, [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5b, 5m): điện thoại Bá Nin Quét gửi ảnh GCN / CCCD và đơn đã ký lên máy chủ trung tâm bằng phiên của chính người dùng — ghép bằng mã QR **một lần**, hạn 10 phút, CSDL chỉ giữ sha256 của mã và của chuỗi phiên; mỗi yêu cầu kiểm lại phiên, thiết bị, người, quyền địa bàn, nên thu hồi thiết bị hay khóa người có hiệu lực ngay. Ảnh lưu đã chuẩn hóa và **bỏ EXIF** (`may_chu/anh.py` — vị trí GPS của điện thoại không vào hồ sơ), ảnh khai quá 60 triệu điểm ảnh bị từ chối trước khi giải mã; mã bìa đọc bằng RapidOCR trên máy chủ, không gửi ra dịch vụ ngoài. Ảnh chỉ ra ngoài theo đường OCR đã duyệt (mục 2) khi máy thợ chạy Bước 4. Tệp đơn chỉ gắn được vào đơn của đúng địa bàn đã tải lên (`tep_tai_len`).
- **Máy chủ tiếp nhận LAN cổng 8510 đã bỏ 16/11/2026.** Từ 09/11/2026 nó là phần duy nhất của hệ nghe ra khỏi `127.0.0.1` (mọi card mạng, HTTPS chứng chỉ tự ký, PIN phiên dùng chung, cookie thiết bị, luật tường lửa `LocalSubnet` của `mo_cong_tiep_nhan.ps1`). Máy chủ giao diện (`scripts/may_chu_giao_dien.py`, cổng 8501) vẫn chỉ nghe `127.0.0.1` và từ chối Host / Origin lạ (`ui/api/ranh_gioi.py`). Máy đã chạy 8510 có thể còn `data/_he_thong/tiep_nhan/tls/` (CA nội bộ + khóa riêng), `thiet_bi.json` và vùng chờ `data/<địa bàn>/tiep_nhan/<ngày>/` (ảnh GCN / CCCD) — vẫn là dữ liệu trong `data/`: không commit, không chép ra ngoài, không xóa tùy tiện (mục 5).
- **CCCD + chữ ký cho trang Nhập đơn đăng ký** (10/11/2026): ảnh hai mặt thẻ và chữ ký (chọn từ file, hoặc — từ 16/11/2026 — điện thoại Bá Nin Quét gửi lên đơn đang mở trên máy chủ trung tâm, chỉ chủ đơn xem được, rồi trang kéo về) nằm ở `data/_he_thong/tiep_nhan/_don/<id>/` (theo máy) — cắt thẻ, đọc mã QR / chữ in (OpenCV, RapidOCR) **chạy trên máy, không gửi đi đâu**; phiên cũ hơn 24 giờ tự xóa khi mở đơn mới. Chỉ khi bấm **Lưu vào hồ sơ** ảnh mới vào `ho_so_quet` (PDF đơn + PDF CCCD), rồi theo đường OCR đã duyệt khi chạy Bước 4. Tạo PDF dùng Edge / Chrome không giao diện với thư mục hồ sơ trình duyệt tạm (xóa ngay sau khi in). Chữ ký trên điện thoại là **ảnh chữ ký**, không phải chữ ký số có chứng thư — giá trị pháp lý như chữ ký tay trên giấy là việc của đơn vị tiếp nhận (người dùng chọn kiểu ký này 10/11/2026). **Bản nháp đơn đang nhập** (14/11/2026): các ô của đơn mới đang gõ dở — họ tên, số CCCD, điện thoại, địa chỉ, thửa — nằm trong `localStorage` (`gtdd_nd_nhap`) của trình duyệt trên máy đang nhập tới khi bấm **Đơn mới** / lưu xong / mở đơn đã lưu (nháp cũ hơn 24 giờ không mở lại); không có ảnh. Máy dùng chung nhiều người thì bấm **Đơn mới** trước khi rời máy.
- **Trang Nhập đơn trên bản web** (16/11/2026, [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5q): ảnh gốc điện thoại / chọn file / ký trên màn hình nằm trong kho tệp máy chủ như ảnh điện thoại gửi trong app (chỉ chủ đơn xem được); ảnh đã xử lý (thẻ đã cắt, chữ ký) ở `/var/lib/banin/don_web/_don/<id>/` — chỉ người dùng `banin` đọc được, không sao lưu, phiên cũ hơn 24 giờ bị xóa khi mở phiên mới.
- **Sổ đơn đã lưu** (11/11/2026): khi bấm Lưu vào hồ sơ, ảnh chữ ký và hai mặt thẻ đã cắt của phiên đơn được chép vào `data/<địa bàn>/nhap_don/<ngày>/<id>/` cùng nội dung ô nhập (`don.json`) để sửa đơn sau này dựng lại được PDF — **không còn tự xóa sau 24 giờ** như phiên đơn. Cùng loại dữ liệu cá nhân với `<Mã> - GT.pdf` / `<Mã> - GCN.pdf` đã nằm trong hồ sơ của địa bàn, cùng nằm trong `data/` (không commit, không chép ra ngoài, không lên kho Drive — trang chỉ chạy chế độ máy). Sửa / xóa đơn và Thu hồi hồ sơ không xóa byte nào: bản cũ nằm trong `_cu_<giờ>/` (của bản ghi, của phiên) và `tiep_nhan/_thu_hoi/` — dọn bằng `scripts/don_cu.py` khi quá hạn lưu (mục 5).
- Điện thoại người dùng: ảnh nằm trong app Bá Nin Quét trên điện thoại theo cách của app; quy định xóa ảnh trên điện thoại theo đơn vị.

---

## 7. Văn bản cho phép của đơn vị

Hai việc đưa dữ liệu cá nhân ra ngoài máy (mục 2 và 3) đều ghi "cần đơn vị cho phép". Bảng này là chỗ ghi lại văn bản đó; rà soát kiến trúc 12/11/2026 thấy chưa có dòng nào được điền. **Người quản trị điền** khi có văn bản — phần mềm không kiểm bảng này, và chưa điền không có nghĩa là chưa được phép, chỉ là chưa có gì để đối chiếu khi cần.

| Việc | Dữ liệu ra ngoài máy | Số / ký hiệu văn bản | Ngày | Người ký | Phạm vi, thời hạn |
|---|---|---|---|---|---|
| OCR bằng LLM qua 9router (mục 2, dùng từ 22/10/2026) | Ảnh từng trang GCN / CCCD / đơn gửi tới nhà cung cấp model | *chưa ghi* | *chưa ghi* | *chưa ghi* | *chưa ghi* |
| Kho Google Drive + Sheets (mục 3, kế hoạch duyệt 26/10/2026) | Hồ sơ quét, sổ theo dõi, bảng rà soát trên Drive của Gmail kho | *chưa ghi* | *chưa ghi* | *chưa ghi* | *chưa ghi* |

Khi đổi nhà cung cấp model, đổi tài khoản kho hay mở rộng sang địa bàn khác, xem lại phạm vi của văn bản đã ghi và sửa dòng tương ứng.

---

## 8. Máy chủ trung tâm mở ra Internet

Máy chủ trung tâm nghe Internet qua Caddy ở ba tên miền cùng trỏ về một máy: `app.banin.id.vn` (app Windows / Bá Nin Quét gọi API), `banin.id.vn` (từ GĐ9: **bản web** chạy trong trình duyệt — [ban-web.md](ban-web.md)) và tên `sslip.io` của IP. Lớp chặn chung ở `trung_tam/bao_mat.py` (16/11/2026 — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5o): đăng nhập tối đa 10 lần / phút mỗi IP (`429`), thân yêu cầu ≤ 1 MB khi chưa đăng nhập và ≤ 300 MB khi đã đăng nhập (`413`), CSP chặt cho trang HTML, `nosniff`, `Referrer-Policy`; Caddy thêm HSTS và chặn thân > 320 MiB. Bảo mật của chính máy (tường lửa, ssh, cập nhật): [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 5.

**Rà các tuyến hiện có (16/11/2026):**

| Điểm rà | Kết quả |
|---|---|
| Tuyến không cần đăng nhập | 8 tuyến: `GET /` (trang đầu, không JavaScript), `GET /api/v1/suc-khoe` (chỉ `ok` + mã bản cấu trúc CSDL — dùng cho tự kiểm), ba tuyến `GET /api/v1/ban-app/{nền}…` (bộ cài, không chứa dữ liệu ai; tên nền theo mẫu, chỉ trả đúng tệp `ban.json` ghi), `POST /api/v1/dang-nhap/google` và `POST /api/v1/dang-nhap/ma-ghep` (giới hạn tần suất), `GET /api/v1/tai-zip-chia/{vé}` (vé 256 bit, dùng một lần, hạn 2 phút, kiểm lại quyền lúc dùng). Mọi tuyến khác qua `DANG_NHAP` / `ADMIN`; khóa máy thợ chỉ gọi được tuyến của thợ |
| Đoán chuỗi bí mật | Chuỗi phiên 256 bit, mã ghép 192 bit, vé tải ZIP 256 bit, CSDL chỉ giữ sha256 của phiên và mã ghép — dò bằng sức không khả thi; giới hạn tần suất ở hai tuyến đăng nhập chặn thêm việc gửi dồn |
| Lỗi có lộ chi tiết nội bộ | Không: `trung_tam/loi.py` trả câu tiếng Việt + mã (404 / 405 / 422 chỉ tên trường API / 500 kèm mã lỗi 6 ký tự, traceback chỉ ra nhật ký dịch vụ). Trang tài liệu API (`/docs`, `/redoc`, `/openapi.json`) tắt. Đường dẫn lạ (`..`, mã hóa `%2F`) → `404 khong_co` |
| CORS | Chỉ các nguồn gốc của app (`NGUON_GOC_APP`: trang giao diện 8501 và vỏ Tauri), không bật `allow_credentials`. Bản web gọi API trên chính tên miền của nó (`https://banin.id.vn/api/v1/…`, cùng nguồn gốc) nên **không** thêm vào `TRUNG_TAM_NGUON_GOC`; chỉ cần thêm nếu bản web gọi sang tên miền khác (`app.banin.id.vn`). CORS không phải lớp chặn chính: mọi tuyến dữ liệu cần `Authorization: Bearer`, trang lạ không có chuỗi phiên |
| IP thật | Chỉ tin `X-Forwarded-For` khi kết nối đến từ Caddy trên máy (`127.0.0.1`), lấy phần tử cuối (phần Caddy thêm); máy khách tự ghi header này không lách được giới hạn |

**Còn để ý** (ghi cho các GĐ sau, chưa sửa ở GĐ9-4):

- Loại thiết bị (`thiet_bi.loai`) do máy khách tự khai khi đăng nhập: hạn phiên riêng cho web (12 giờ, GĐ9-1) chỉ có tác dụng nếu trang web khai đúng `web` — muốn ép thì máy chủ phải tự nhận ra trang web (ví dụ client ID Google của ID token).
- Khung in đơn (`PrintFrame.vue`, `srcdoc` chạy script trong HTML đơn) kế thừa CSP của trang — **đã xử lý ở GĐ9-3** (16/11/2026): `CSP_WEB` thêm băm `'sha256-…'` của đúng hai biến thể script của `html_don` (`bao_mat.SCRIPT_XEM_TRUOC`, test so băm với script thật), không mở `'unsafe-inline'`.
- Giới hạn đăng nhập tính theo IP: nhiều người sau cùng một mạng (một IP công cộng) đăng nhập dồn trong một phút có thể chạm giới hạn; máy chủ báo số giây phải đợi.

