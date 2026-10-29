# Lỗi thường gặp

Thông báo lỗi của script và giao diện, nguyên nhân và cách xử lý, gom theo phần. Người vận hành xem thêm [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 6 và trang Hỏi đáp; lỗi riêng của kho Google Drive (khóa, token, chia sẻ) nằm trong [kho-drive.md](kho-drive.md).

Mục lục

1. [Báo cáo ngày](#1-báo-cáo-ngày)
2. [Bước 0 và Bước 1 (luồng Excel)](#2-bước-0-và-bước-1-luồng-excel)
3. [Bước 4 — OCR](#3-bước-4--ocr)
4. [Chấm điểm OCR theo bộ chuẩn](#4-chấm-điểm-ocr-theo-bộ-chuẩn)
5. [Bước 5 — báo cáo Excel](#5-bước-5--báo-cáo-excel)
6. [Công cụ và môi trường](#6-công-cụ-và-môi-trường)
7. [Giao diện web](#7-giao-diện-web)

---

## 1. Báo cáo ngày

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Chưa có file báo cáo ngày` (Báo cáo ngày) | Địa bàn chưa có `bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx`: tải file mẫu của phường lên ở trang Báo cáo ngày (chế độ kho cũng tải ở trang) hoặc chạy `bao_cao_ngay.py --mau <file>` |
| `Đang có người giữ "…:bao_cao_ngay"` (Báo cáo ngày, kho) | Máy khác hoặc lịch 2 giờ đang cập nhật cùng địa bàn: chờ một lúc rồi bấm lại (khóa tự hết hạn sau 10 phút) |
| `không có dòng ngày … dù có dòng ngày sau đó` (Báo cáo ngày) | Sheet TDP của mẫu bị xóa dòng ngày: thêm lại dòng đúng ngày ở cột A rồi chạy lại (script chỉ thêm dòng sau dòng ngày cuối, không chèn giữa) |
| `không ghi được file báo cáo — đang mở trong Excel?` | Đóng `BAO_CAO_HANG_NGAY.xlsx` rồi bấm lại |
| `không ghi được file báo cáo (…) — chạy lại` (Báo cáo ngày, máy) | Lỗi ghi file khác Excel đang mở (đĩa, quyền thư mục): xem lỗi trong ngoặc rồi chạy lại. Lượt lịch 2 giờ/lần và nút **▶ Cập nhật hôm nay** chạy cùng lúc không còn báo lỗi (mỗi bên ghi file tạm riêng `BAO_CAO_HANG_NGAY.<pid>.tmp`; trước 29/10/2026 tên tạm chung, bên đổi tên sau `FileNotFoundError … BAO_CAO_HANG_NGAY.tmp -> …xlsx`, mã thoát 1 dù file đã ghi) |
| `✗ <địa bàn>: … BAO_CAO_HANG_NGAY.xlsx trên kho đã đổi (phiên bản …, lúc đọc là …) — người/máy khác vừa ghi; đọc lại rồi làm lại` (Báo cáo ngày, kho) | File báo cáo trên kho bị thay giữa lúc script đọc và lúc ghi lại (ai đó tải file khác lên Drive, máy khác ghi): script không đè bản đó (từ 29/10/2026; trước đó bản tính từ file cũ đè mất, chỉ còn trong lịch sử phiên bản Drive). Kiểm file trên Drive rồi bấm **▶ Cập nhật hôm nay** lại |
| `… đã bị chuyển thành Google Sheet` (Báo cáo ngày, kho) | Ai đó mở file trên Drive bằng Google Sheets và lưu đè: tải lại file mẫu `.xlsx` ở trang Báo cáo ngày (bản xem đúng là Sheet `…_xem`) |
| `Không tính thử công thức: máy không có LibreOffice` (Báo cáo ngày) | Chỉ cảnh báo: file vẫn ghi, Excel tự tính công thức khi mở; cài LibreOffice nếu muốn bắt lỗi công thức ngay sau khi ghi |

---

## 2. Bước 0 và Bước 1 (luồng Excel)

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `thiếu cột bắt buộc` (Bước 0/1) | Tên cột khác chuẩn. Bộ đọc tự tìm dòng tên cột trong 30 dòng đầu (có dòng tiêu đề phía trên cũng được) và bỏ qua xuống dòng, khoảng trắng thừa, cách gõ dấu; Bước 0 in `cột đọc được: […]` và `tên cột ở dòng N` để so với danh sách cột trong `data/<địa bàn>/dau_vao/excel/README.md` |
| `KHÔNG tìm thấy cột "Đã thu hồi"` | Không có ở sheet nào → chưa lọc thu hồi, xử lý tay |
| `Không suy được tên tổ dân phố` (Bước 1) | Thêm `--tdp "<tên>"`; trên giao diện phải chọn hoặc gõ TDP trước khi Chạy |
| `--moi: bắt buộc cho luồng Excel` (Bước 0) | Chạy `0_kiem_tra.py --luong excel` mà không có `--moi`; trên giao diện: chưa chọn *File TDP mới* ở Bước 0 trang Chạy bước Excel (nút Chạy vẫn bấm được, có cảnh báo vàng) — chọn file rồi chạy lại |
| Bước 1 ghi `Khác biệt trùng khóa` dạng `Thông tin chủ: 'Phạm Văn Sắc' ≠ 'Phạm Văn Sắc'` (hai giá trị trông giống hệt); Bước 2 báo `Xung đột nguồn` giả cùng kiểu; Bước 3 không tạo đơn dù sổ đã `Đã xác minh` / `Chưa cấp` | Ô gõ dấu tổ hợp (Unicode NFD: chữ rời + dấu — file Cẩm Lý 28/10/2026 có 11 ô) khác chuỗi dấu gộp (NFC) khi so thô. Từ 28/10/2026 mọi biên đọc chuẩn hóa NFC (`config.nfc`) nên không còn; chạy lại Bước 1 rồi Bước 2 với bản mới. Tác động phụ một lần: giá trị ghi ra file từ nay là NFC (nhìn giống hệt); đơn Word cũ tên dạng NFD trong `bieu_mau/` bị dời vào `bieu_mau/_cu_<giờ>/` ở lần chạy Bước 3 kế tiếp (tên mới dạng NFC) — không mất, không cần làm gì |
| Bước 0/1 đứng lâu ở `Đọc file nguồn` | Log in pha đang chạy: `đang đọc…` (openpyxl nạp file; sheet có rất nhiều ô chỉ kẻ khung nạp lâu hơn — vòng đọc sau đó chỉ xét ô có giá trị thật) hoặc `LibreOffice đang chuyển …` (file .xls/.ods hoặc công thức chưa lưu giá trị; chờ tối đa 300 s rồi báo ✗ "không trả lời"). LibreOffice treo thường do tiến trình `soffice` cũ còn chạy: kết thúc trong Task Manager rồi chạy lại (lệnh dùng hồ sơ riêng `data/_he_thong/libreoffice/` nên không bị cửa sổ LibreOffice đang mở nuốt). Nhanh nhất: mở file bằng Excel, Lưu dưới dạng .xlsx |

---

## 3. Bước 4 — OCR

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Đã có kết quả OCR cho phiên …` | Cùng mã phiên đã OCR: tích "Ép chạy lại" (`--ghi-de`: chuyển `ho_so/`, `ra_soat*.xlsx`, `log/`… vào `_cu_<thời gian>/`, không xóa; giữ `phan_loai/`, `bieu_mau/`) hoặc dùng mã phiên mới. Trên kho: từ chối khi máy khác còn đang OCR hồ sơ của phiên; máy *Tham gia* đang chờ giữa hai vòng thì không chặn được — khi tỉnh nó tự dừng `Phiên … vừa được tiếp nhận lại trên kho …` |
| `--incoming: bắt buộc cho luồng hồ sơ quét` (Bước 0) | Chạy `--luong ocr` mà không có `--incoming`; trên giao diện: chưa chọn *Hồ sơ quét định OCR* ở Bước 0 trang Chạy bước OCR — chọn thư mục bộ hoặc ZIP rồi chạy lại |
| `Sắp xếp trên kho Drive: N file/thư mục trong … vừa được tải lên (mới nhất … qua web/Google Drive) — có người đang tải lên?` (Bước 0 *Sắp xếp*, Bước 4; chế độ kho) | Cây hồ sơ quét có mục tạo chưa quá 5 phút mà không do app máy này tạo — có người đang kéo thả lên web Drive, hoặc app máy khác vừa tải. Sắp lúc đó thì file dời vào `<Mã>/` và file họ đang tải rơi vào cùng thư mục thành hai bản cùng tên (29/10/2026). Chờ tải xong, đến giờ ghi trong thông báo thì chạy lại; tải hồ sơ lên bằng app |
| `Dừng sắp xếp sau N/M file đã dời: Đã có … trên kho — không di chuyển đè` (chế độ kho) | Có người tải đúng file đó lên trong lúc đang dời: N file đầu đã nằm trong `<Mã>/` trên kho, còn lại chưa dời, không ghi đè gì. Chờ tải xong rồi chạy lại Bước 0; thư mục `<Mã>/` có hai file cùng tên (Bước 0 mục [3] báo ⚠, dòng dưới) thì báo quản trị giữ bản đúng |
| `N file/thư mục trùng tên trong cùng thư mục trên kho — app chỉ đọc bản tạo sớm nhất …` (Bước 0 mục [3], chế độ kho) | Drive cho trùng tên: máy khác tạo đua, hoặc file được dời vào đúng lúc người khác tải lên web. App lấy bản tạo sớm nhất; bản kia — và mọi file trong thư mục trùng tên tạo sau — bị bỏ qua. Quản trị (chủ file) mở các đường dẫn trong thông báo trên web Drive, giữ bản đúng, bỏ bản kia vào thùng rác (thư mục trùng: dời file sang bản giữ lại trước), rồi chạy lại Bước 0. Chỉ cảnh báo, không chặn |
| `Không kiểm được file trùng tên trên kho: …` (Bước 0 mục [3]) | Mất mạng / hết đăng nhập giữa chừng: Bước 0 vẫn chạy tiếp; xem thanh bên rồi chạy lại Bước 0 |
| `--engine llm nhưng không có khóa` / `… máy này không gọi được model OCR (không kết nối được http://localhost:20128/v1)` — dừng trước khi nhận hồ sơ; giao diện khóa nút Chạy | OCR chỉ chạy ở máy có 9router: ở máy đó mở 9router, đặt `NINE_ROUTER_API_KEY` (`setx` hoặc `.secrets/khoa_api.env`) và mở lại terminal / giao diện; máy khác chạy OCR ở máy có 9router (Tesseract đang tắt nên không có cách khác) |
| `het_han_muc` / `✗ HẾT HẠN MỨC 9router` trong log | Combo hết hạn mức; trang ghi "Chưa OCR xong" — xem Quota Tracker của 9router, OCR lại hồ sơ đó với mã phiên mới |
| `PDF có mật khẩu` / `PDF lỗi` | Ghi trạng thái lỗi trong manifest; xin lại file |

Lỗi của phiên nhiều máy trên kho ("Phiên … chưa tiếp nhận trên kho", "--che-do …: phiên nhiều máy chỉ chạy trên kho Drive", "Còn N/M hồ sơ chưa OCR xong") xem [kho-drive.md](kho-drive.md) mục 7.

---

## 4. Chấm điểm OCR theo bộ chuẩn

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Chưa có bộ chuẩn data/chuan/bo_chuan.json` (Bước 4 chế độ Chấm điểm) | Lập bộ chuẩn từ bảng rà soát đã kiểm: `danh_gia_ocr.py --tao-chuan-tu-ra-soat <ra_soat>.xlsx` rồi chấm lại |
| Chế độ kho: `Chưa thấy bộ chuẩn chuan/bo_chuan.json trên kho` (giao diện) / `Không có trên kho: chuan/bo_chuan.json` (bộ chạy `--buoc danh_gia`) | Kho chưa có bộ chuẩn hoặc Gmail chưa được chia sẻ `chuan/` (quyền xem): máy quản trị đưa `data/chuan/` lên (`kho_chuyen_len.py`) / cấp quyền (`kho_chia_se.py`) |
| `Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy được trên kho` | Tạo bộ chuẩn không đi qua bộ chạy kho (`chuan/` dùng chung, người làm chỉ có quyền xem): tạo ở chế độ máy trên máy quản trị ([cac-buoc.md](cac-buoc.md) mục 5, Chấm điểm OCR) |

---

## 5. Bước 5 — báo cáo Excel

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Còn N dòng chưa đạt chuẩn` (Bước 5) | Còn dòng Chưa kiểm hoặc thiếu C/D/I/J; rà soát nốt hoặc chạy `--tach-chua-dat` |
| `Mẫu không đạt cổng kiểm` | Mẫu Excel bị đổi sheet/header/công thức dòng 4; dùng mẫu gốc |

---

## 6. Công cụ và môi trường

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Error opening data file ... tessdata` | Đường dẫn có dấu; nếu ổ đĩa tắt tên 8.3, chuyển dự án sang đường dẫn không dấu |
| `Permission denied` khi ghi Excel | File đang mở; đóng rồi chạy lại |
| `Không tìm thấy LibreOffice` | Bước 5 đánh dấu chưa đạt nghiệm thu; Bước 1 không đọc được .xls — cài LibreOffice |
| `UnicodeEncodeError` | Chạy với `python -X utf8` |
| `xuat_ban_do_ngam.bat` (chế độ kho) báo `✗ Chế độ kho Drive: không dùng --dgn…` | Ở chế độ kho .bat đọc mọi file cần đọc của một bộ (`--bo <bộ>`); đọc riêng vài file: chọn ở trang Bản đồ rồi bấm *Đọc lại N file đã chọn* |
| `xuat_ban_do_ngam.bat` báo `✗ Địa bàn … chưa có bộ bản đồ nào trên kho` | Thêm bộ ở trang Bản đồ, hoặc chạy `xuat_ban_do_ngam.bat --bo <bộ>` (tên thư mục trong `dau_vao/ban_do/` trên kho) |
| `xuat_ban_do_ngam.bat` báo `Không có file nào cần đọc — không chạy gì` hoặc `chưa có file .dgn nào trong dau_vao/ban_do/<bộ>/` | Bộ đã đọc hết (tờ trên kho khớp sha256 .dgn), hoặc file chép lên Drive nằm sai chỗ (địa bàn khác, ngoài `dau_vao/ban_do/<bộ>/`); bộ khác: `--bo <bộ>`; đọc lại hết: trang Bản đồ → *Đọc lại tất cả* |
| `xuat_ban_do_ngam.bat` (trước 29/10/2026, chế độ kho) báo *Đã khởi chạy ngầm* mà không đọc gì, log ghi `✗ Đang ở chế độ kho Drive (KHO_BACKEND=drive): chạy bước qua bộ chạy` | Bản cũ chạy thẳng `xuat_ban_do.py` trên máy, không đụng kho: cập nhật mã nguồn (bản mới đọc qua bộ chạy kho) hoặc bấm *Đọc N file cần đọc* ở trang Bản đồ |

---

## 7. Giao diện web

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Giao diện: `Chua cai streamlit` | `pip install -r requirements.txt` rồi chạy lại `chay_giao_dien.bat`. Máy cài từ gói đóng gói: thiếu `python\` — giải nén lại cả ZIP |
| Giao diện: `Streamlit qua cu, can ban 1.52 tro len` | Máy có sẵn Streamlit cũ (pip không tự nâng khi đã có bản thỏa ràng buộc cũ): `pip install -r requirements.txt --upgrade` rồi chạy lại `chay_giao_dien.bat`. Bản cũ hơn 1.52 làm trang Rà soát OCR vỡ `TypeError … shortcut` và nút Tải về báo dữ liệu không hợp lệ |
| Trang hiện khung đỏ "<tên lỗi>: This app has encountered an error. The original error message is redacted…" | Lỗi chưa được bắt trong mã (`showErrorDetails = "type"` ẩn traceback trên trình duyệt). Câu lỗi đầy đủ và traceback in ở cửa sổ đen của `chay_giao_dien.bat`: chụp cửa sổ đó gửi người bảo trì; thường F5 hoặc bấm ↻ Đọc lại là làm tiếp được |
| Dựng gói (`dong_goi/dong_goi.py`) báo lỗi | Bảng lỗi khi dựng ở [dong-goi.md](dong-goi.md) mục 6 |
| Giao diện: "Đang chạy: …" khi bấm Chạy, hoặc "Đang chạy <bước> — xem/dừng ở trang Chạy bước OCR/Excel" | Chỉ một việc một lúc cho cả ứng dụng, kể cả việc của luồng kia; chờ xong hoặc sang trang Chạy bước của luồng đó bấm Dừng (xác nhận) |
| Giao diện: "file đã bị sửa ngoài" / "đang mở trong Excel" | Đóng Excel, bấm Làm mới rồi sửa/lưu lại trên web |
| Giao diện (trước 28/10/2026): ô Tìm của Sổ theo dõi không thấy tên dù có trong sổ; ô Tổ dân phố có hai mục trông giống nhau hoặc app chạy lại mãi sau khi chọn TDP; thẻ thửa trang Bản đồ vỡ `ValueError: '…' is not in list`; trang Rà soát OCR vỡ cùng lỗi khi trạng thái gõ tay | Chuỗi gõ dấu tổ hợp (NFD) trong file / log so thô với chuỗi dấu gộp. Đã sửa gốc 28/10/2026: biên đọc chuẩn hóa NFC, ô Tìm gấp dấu hai phía (gõ không dấu cũng được), TDP so bằng `config.chuan_tdp`, giá trị dropdown ngoài danh mục về trống + cảnh báo. Còn gặp → cập nhật code (`git pull`) và F5 |
| Giao diện không thấy code mới sau khi sửa `ui/` hay `scripts/` | Bấm F5: `ui/app.py` gọi `core/nap_lai.kiem_tra()` đầu mỗi lượt (so mtime bằng tiền tố đường dẫn, ~2 ms), file đổi thì gỡ module cũ, xóa cache bytecode trang của Streamlit (nên nhiều tab vẫn nhận `views/*.py` mới) và clear cache (toast "Đã nạp lại code"); script nạp qua `paths.load_script` cũng được theo dõi. Riêng `ui/core/runner.py`, `ui/core/nap_lai.py`, `scripts/kho/loi.py`, `.streamlit/config.toml` thì khởi động lại `chay_giao_dien.bat` |
| Trang Quản trị kho chỉ hiện "chỉ dùng được ở máy quản trị…" | Máy này không có token kho và Gmail đang đăng nhập không phải tài khoản kho (`kho_ui.la_quan_tri`); việc quản trị làm ở máy quản trị (`kho_dang_nhap.py --kho`). Trang chỉ có ở chế độ kho |
| Trang Quản trị kho, tab Việc nền: "Chưa có log lịch trên máy này" hoặc "Chưa cài lịch" | Lịch `GTDD kho nhan so huu` chưa cài trên máy này (bấm **Cài lịch**) hoặc máy quản trị thật là máy khác; log chỉ ghi ở máy chạy lịch (`data/_he_thong/kho_nhan_so_huu/`) |
| "Địa bàn vừa được đổi ở tab khác: … → …. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện" | Hai tab trình duyệt của cùng một giao diện dùng chung một địa bàn (biến của tiến trình). Tab kia đổi ô Địa bàn thì lượt sau của tab này nạp lại theo địa bàn mới và bỏ cú bấm vẽ cho địa bàn cũ (từ 29/10/2026; trước đó cú bấm chạy luôn trên địa bàn mới — ví dụ **Xóa hẳn bộ** xóa bộ cùng tên của địa bàn kia). Kiểm đúng địa bàn rồi bấm lại nếu cần |
| Trang Bản đồ: "Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc. Kiểm lại địa bàn và bộ rồi chọn lại file." | Khung tải .dgn chạy ngay khi chọn file (callback `on_change`, chạy trước thân `app.py`): tab kia vừa đổi ô Địa bàn thì `_bat_dau_doc` không ghi / tải .dgn lên, không đọc trên địa bàn mới (rà soát RV-1, 29/10/2026; trước đó file đè .dgn cùng tên của địa bàn kia và đọc luôn trên đó). Kiểm địa bàn, bộ rồi chọn lại file |
| Trang Bản đồ: "Đang có lần đọc bản đồ ngầm (xuat_ban_do_ngam, pid …) — nút Đọc / Xóa / tải .dgn khóa tới khi xong" | `xuat_ban_do_ngam.bat` đang đọc (`dang_chay.pid` trỏ tới tiến trình còn sống, tạo trước lúc ghi file): chờ xong, xem tiến độ `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`, dừng bằng `--dung`. PID cũ trong `dang_chay.pid` đã cấp cho chương trình khác (tạo sau lúc ghi file) không khóa trang |
| Trang Bản đồ (ô đỏ sau lượt đọc) / `xuat_ban_do.py`: `✗ MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation đang mở (hoặc chờ lượt đọc kia xong) rồi đọc lại; không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc) thì bấm Hủy ở trang Bản đồ (khi còn hiện lượt đọc đang chạy) hoặc tắt ustation.exe trong Task Manager` | MicroStation V8i là COM đơn thể hiện: máy đang mở MicroStation thì lượt đọc nhận được đúng cửa sổ đó nên từ chối, không dùng chung (trước 29/10/2026 lượt đọc ẩn cửa sổ, đóng file đang mở rồi tắt luôn MicroStation của người dùng hoặc của lượt đọc ngầm; người dùng chốt 29/10/2026 giữ chặn, câu chỉ cách tắt). Lưu, đóng MicroStation rồi **Đọc lại**; không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo / tắt giao diện giữa lúc đọc) thì bấm **Hủy** ở trang Bản đồ nếu trang còn hiện lượt đọc đang chạy, không thì tắt `ustation.exe` trong Task Manager; lần đọc ngầm (`xuat_ban_do_ngam.bat`) thì `xuat_ban_do_ngam.py --dung` |
| Trang Bản đồ / log đọc ngầm: `✗ MicroStation không mở được …: (-2147023174, 'The RPC server is unavailable.' …)` cho các file còn lại | MicroStation của lượt đọc bị tắt giữa chừng — trước 29/10/2026 thường do một lượt đọc khác bám chung rồi tắt nó; nay lượt thứ hai bị từ chối (dòng trên). Còn gặp: MicroStation bị đóng tay / treo — đọc lại các file đó |
| Hộp Thêm địa bàn (chế độ kho, máy thành viên): "Không gửi được yêu cầu (…) — nhắn quản trị tên địa bàn … và Gmail …" | Gmail đang đăng nhập chưa được chia sẻ `_he_thong` trên kho (người mới chưa có địa bàn nào), mất mạng hoặc hết đăng nhập: nhắn quản trị tên địa bàn và Gmail như hộp ghi; quản trị thêm người rồi tạo địa bàn ở trang Quản trị kho. Mở lại hộp chỉ thấy "đang chờ quản trị": bình thường — yêu cầu còn chờ, quản trị làm xong thì địa bàn hiện sau tối đa 1 phút |

Bộ chạy kho và việc nền (chế độ kho):

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Kho gần đầy (…%): … — KHÔNG đẩy (kho từ 95%); vùng tạm giữ lại …` (bộ chạy), Sẵn sàng? ❌ "Kho gần đầy" | Bản ghi dung lượng của máy quản trị (còn mới) cho thấy kho cộng phần sắp đẩy ≥ 95 %: quản trị dọn `_cu_*` / thùng rác hoặc nâng gói, rồi bấm **⬆ Đẩy tiếp lên kho** (bản ghi cập nhật 10 phút một lần) |
| `Không tải lên kho được: Kho gần đầy (…%): … — KHÔNG đẩy (kho từ 95%); chưa tải file nào lên — quản trị dọn xong thì tải lại` (nút ⬆ Tải lên kho, tải .dgn ở trang Bản đồ, mẫu báo cáo ngày) | Cùng điều kiện với bộ chạy (tính cả file sắp tải): không file nào lên kho. Báo quản trị dọn `_cu_*` / thùng rác hoặc nâng gói, rồi tải lại |
| `✗ Kho gần đầy (…%): … — KHÔNG đẩy (kho từ 95%); máy này dừng, không nhận hồ sơ mới — hồ sơ đã xong vẫn ở trên kho, quản trị dọn xong thì chạy lại Bước 4 Tham gia để làm tiếp` (Bước 4 Tham gia) | Máy Tham gia tự đẩy từng hồ sơ nên tự kiểm dung lượng trước mỗi hồ sơ mới: hồ sơ đã xong giữ trên kho, hồ sơ đang OCR dở ở luồng khác (`--workers` > 1) làm nốt; quản trị dọn xong thì bấm lại **Tham gia** |
| `<job> đang chạy ở tiến trình khác trên máy này (PID …, pha …) — không đẩy tiếp; chờ nó xong` (`--tiep-tuc` / ⬆ Đẩy tiếp) | Lần chạy đó còn sống (thường chạy ở dòng lệnh, ngoài giao diện): chờ nó xong; nó tự đẩy và xóa vùng tạm |
| `Phiên … vừa được tiếp nhận lại trên kho (máy khác Ép chạy lại / --ghi-de, kết quả cũ đã dời vào _cu_…/) — máy này dừng …` (Bước 4 Tham gia) | Lúc máy này chờ giữa hai vòng, máy khác Ép chạy lại phiên: kết quả cũ đã ở `_cu_<giờ>/`, máy này không ghi vào đó; chạy lại **Tham gia** cho phiên mới |
| `Mất khóa … trong lúc chạy (gia hạn … lỗi: …) — KHÔNG đẩy …` | Lần gia hạn khóa lỗi (mạng đứt giữa phản hồi…): kết quả giữ ở vùng tạm; mạng ổn thì **⬆ Đẩy tiếp lên kho** (máy khác có thể đã làm cùng việc — xem bản `xung_dot` nếu có) |
| `Đang có người giữ "…": <Gmail mình> (<máy mình>, …)` khi Đẩy tiếp ngay sau khi bấm Dừng | Trước 29/10/2026 khóa của chính lần chạy vừa Dừng chặn Đẩy tiếp; bản mới tự bỏ khóa đó. Bản cũ: bấm **Giải phóng khóa của máy này** rồi Đẩy tiếp |
| `khóa trùng trong bảng — sửa trên Sheet trước` (Lưu bảng, Bước 2) | Google Sheet có hai dòng cùng khóa (người gõ trùng trên web; trước 29/10/2026 còn do values.append gửi lại sau lỗi mạng): xóa dòng thừa trên Sheet rồi lưu lại. Bảng TRANG_THAI không chặn — ghi vào dòng đầu, log bộ chạy `⚠ Bảng TRANG_THAI: … trùng …` |
| `⚠ Bảng TRANG_THAI: phiên …, Bước …: …` (log bộ chạy) | Bảng chỉ mục không ghi được hết (dòng trùng, máy khác vừa thêm cùng phiên, nhật ký): bước vẫn xong; xóa dòng thừa trên Sheet nếu báo trùng |
| `⚠ Chưa cập nhật được bảng TRANG_THAI: <Gmail> (<máy>) đang thêm dòng vào bảng TRANG_THAI quá 75 giây — chưa thêm dòng phiên …; lần ghi sau (bước kế tiếp hoặc tinh_trang.py --dung-lai-chi-muc) sẽ thêm` (log bộ chạy) | Thêm dòng phiên mới cần khóa ngắn `<địa bàn>:trang_thai` (từ 29/10/2026 — hai máy cùng thêm một phiên không ra hai dòng); máy kia giữ quá lâu (mạng chậm, Sheets 429) hoặc treo (khóa tự hết hạn sau 60 s). Bước vẫn xong; dòng được thêm ở lần ghi sau |
| `Mất kết nối lúc thêm dòng vào "…": n/m khóa đã có trên Sheet — kiểm trên Sheet rồi thêm lại phần thiếu` | Mạng đứt đúng lúc thêm dòng và chỉ một phần dòng có trên Sheet: mở Sheet kiểm, thêm lại phần thiếu |
| Bước 0 trong bộ chạy in `(chế độ local)` và `✅ Không có lỗi chặn` dù máy ở chế độ kho (trước 29/10/2026) | Chế độ đặt bằng `data/cau_hinh.json["kho"]` không tới được script bước; bản mới bộ chạy truyền `KHO_BACKEND`. Bản cũ: đặt biến `KHO_BACKEND=drive` |
| Việc nền: `✗ Đã có _he_thong/yeu_cau/da_xu_ly/<tên>.json trên kho — không di chuyển đè` lặp mỗi lượt (trước 29/10/2026) | Hai lượt việc nền chồng nhau (lịch + ▶ Chạy ngay) tạo lại file yêu cầu: bỏ file `_he_thong/yeu_cau/<tên>.json` còn sót (chủ là tài khoản kho) vào thùng rác. Bản mới lượt sau bỏ qua yêu cầu lượt trước đã làm |
| Việc nền: `✗ Yêu cầu …: … — loi: ghi kết quả / dời yêu cầu không được — lượt sau làm lại (…)` | Lỗi Drive ở một yêu cầu: lượt vẫn làm yêu cầu sau, siết khóa, dọn khóa, ghi `dung_luong.json` (mã thoát 1); lượt sau làm lại (đã ghi kết quả thì chỉ dời). Lặp mãi → xem log lượt, kiểm file yêu cầu trên Drive |
| Khung tải lên (Excel, hồ sơ quét, .dgn — chế độ kho): `đã có <tên> trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại` | Kho phân biệt hoa/thường nhưng vùng tạm Windows của bộ chạy thì không: hai file `HS1-GCN.pdf` / `hs1-GCN.pdf` kéo về sẽ đè nhau. Tải lại đúng tên đã có (.dgn: cùng tên thì thay file cũ) hoặc đặt tên khác. Thư mục bộ / hồ sơ chỉ khác hoa/thường thì app tự dùng thư mục đã có |
| `Trên kho có file chỉ khác hoa/thường, kéo về máy sẽ đè nhau: … và … — đổi tên hoặc bỏ bớt trên Drive rồi chạy lại` (bộ chạy, pha kéo) | Hai file đã lỡ cùng nằm trên kho (tải trước 29/10/2026 hoặc tải tay trên Drive web): đổi tên / bỏ một bản trên Drive rồi chạy lại bước |
| Trang Bản đồ (chế độ kho) quay lâu khi rời ô cập nhật thửa, rồi `… — chưa lưu` kèm `Google Sheets quá hạn mức (429 — vượt số lượt đọc/ghi mỗi phút: 60/người, 300 cả nhóm) sau 8 lần thử — chờ khoảng một phút rồi sửa lại ô (hoặc chạy lại); nhiều người cùng nhập thì giãn ra (…)` (`Google Drive quá hạn mức …` khi là lời gọi Drive; trước 29/10/2026 là `Drive không phản hồi sau 8 lần thử (… 429 …)`) | Mã 429 = Google từ chối vì vượt hạn mức đọc/ghi (60 lượt/phút mỗi người, 300/phút cả nhóm dùng chung một app Google); bộ thử lại chờ tới khoảng một phút. Chờ khoảng một phút rồi sửa lại ô; nhiều người cùng nhập thì giãn ra. Chi phí mỗi lần lưu (giữ 2 đọc + 2 ghi mỗi ô, người dùng chốt 29/10/2026): [kho-drive.md](kho-drive.md) mục 5.5 |
| Thanh bên / Bước 0: "Việc nền kho không cập nhật từ …" | Việc nền máy quản trị không chạy (máy tắt, lịch gỡ, token hết hạn): xem tab Việc nền ở trang Quản trị kho và log lượt. Một yêu cầu lỗi không còn làm đứng mốc này (rà soát 29/10/2026) |

Lỗi tải về ở chế độ kho ("Failed to generate file for download") và lỗi đăng nhập hết hạn xem [kho-drive.md](kho-drive.md) mục 8.
