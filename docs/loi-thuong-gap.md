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
| `Đã có kết quả OCR cho phiên …` | Cùng mã phiên đã OCR: tích "Ép chạy lại" (`--ghi-de`: chuyển `ho_so/`, `ra_soat*.xlsx`, `log/`… vào `_cu_<thời gian>/`, không xóa; giữ `phan_loai/`, `bieu_mau/`) hoặc dùng mã phiên mới |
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
| Hộp Thêm địa bàn (chế độ kho, máy thành viên): "Không gửi được yêu cầu (…) — nhắn quản trị tên địa bàn … và Gmail …" | Gmail đang đăng nhập chưa được chia sẻ `_he_thong` trên kho (người mới chưa có địa bàn nào), mất mạng hoặc hết đăng nhập: nhắn quản trị tên địa bàn và Gmail như hộp ghi; quản trị thêm người rồi tạo địa bàn ở trang Quản trị kho. Mở lại hộp chỉ thấy "đang chờ quản trị": bình thường — yêu cầu còn chờ, quản trị làm xong thì địa bàn hiện sau tối đa 1 phút |

Lỗi tải về ở chế độ kho ("Failed to generate file for download") và lỗi đăng nhập hết hạn xem [kho-drive.md](kho-drive.md) mục 8.
