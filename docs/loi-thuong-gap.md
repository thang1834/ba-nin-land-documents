# Lỗi thường gặp

Thông báo lỗi của script và giao diện, nguyên nhân và cách xử lý, gom theo phần. Người vận hành xem thêm [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 6 và trang Hỏi đáp; lỗi riêng của kho Google Drive (khóa, token, chia sẻ) nằm trong [kho-drive.md](kho-drive.md).

Mục lục

1. [Báo cáo ngày](#1-báo-cáo-ngày)
2. [Bước 0 đến 3 (luồng Excel)](#2-bước-0-đến-3-luồng-excel)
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

## 2. Bước 0 đến 3 (luồng Excel)

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `thiếu cột bắt buộc` (Bước 0/1) | Tên cột khác chuẩn. Bộ đọc tự tìm dòng tên cột trong 30 dòng đầu (có dòng tiêu đề phía trên cũng được) và bỏ qua xuống dòng, khoảng trắng thừa, cách gõ dấu; Bước 0 in `cột đọc được: […]` và `tên cột ở dòng N` để so với danh sách cột trong `data/<địa bàn>/dau_vao/excel/README.md` |
| `KHÔNG tìm thấy cột "Đã thu hồi"` | Không có ở sheet nào → chưa lọc thu hồi, xử lý tay |
| `Không suy được tên tổ dân phố` (Bước 1) | Thêm `--tdp "<tên>"`; trên giao diện phải chọn hoặc gõ TDP trước khi Chạy |
| `--moi: bắt buộc cho luồng Excel` (Bước 0) | Chạy `0_kiem_tra.py --luong excel` mà không có `--moi`; trên giao diện: chưa chọn *File TDP mới* ở Bước 0 trang Chạy bước Excel (nút Chạy vẫn bấm được, có cảnh báo vàng) — chọn file rồi chạy lại |
| Bước 1 ghi `Khác biệt trùng khóa` dạng `Thông tin chủ: 'Phạm Văn Sắc' ≠ 'Phạm Văn Sắc'` (hai giá trị trông giống hệt); Bước 2 báo `Xung đột nguồn` giả cùng kiểu; Bước 3 không tạo đơn dù sổ đã `Đã xác minh` / `Chưa cấp` | Ô gõ dấu tổ hợp (Unicode NFD: chữ rời + dấu — file Cẩm Lý 28/10/2026 có 11 ô) khác chuỗi dấu gộp (NFC) khi so thô. Từ 28/10/2026 mọi biên đọc chuẩn hóa NFC (`config.nfc`) nên không còn; chạy lại Bước 1 rồi Bước 2 với bản mới. Tác động phụ một lần: giá trị ghi ra file từ nay là NFC (nhìn giống hệt); đơn Word cũ tên dạng NFD trong `bieu_mau/` bị dời vào `bieu_mau/_cu_<giờ>/` ở lần chạy Bước 3 kế tiếp (tên mới dạng NFC) — không mất, không cần làm gì |
| Bước 0/1 đứng lâu ở `Đọc file nguồn` | Log in pha đang chạy: `đang đọc…` (openpyxl nạp file; sheet có rất nhiều ô chỉ kẻ khung nạp lâu hơn — vòng đọc sau đó chỉ xét ô có giá trị thật) hoặc `LibreOffice đang chuyển …` (file .xls/.ods hoặc công thức chưa lưu giá trị; chờ tối đa 300 s rồi báo ✗ "không trả lời"). LibreOffice treo thường do tiến trình `soffice` cũ còn chạy: kết thúc trong Task Manager rồi chạy lại (lệnh dùng hồ sơ riêng `data/_he_thong/libreoffice/` nên không bị cửa sổ LibreOffice đang mở nuốt). Nhanh nhất: mở file bằng Excel, Lưu dưới dạng .xlsx |
| Bước 2: `⚠ Bỏ n dòng thiếu Mã tờ-thửa …` | Không phải lỗi: dòng Bước 1 thiếu số tờ hoặc số thửa (sheet `Cần rà soát`, lý do "Thiếu số tờ hoặc số thửa") hay dòng Tổng gõ tay không có khóa nên không vào sổ. Sửa số tờ / thửa trong Excel của tổ, chạy lại Bước 1 rồi Bước 2. Trước 29/10/2026 (pandas 3) dòng này lọt vào sổ thành dòng Mã tờ-thửa trống và log báo "0 khóa lặp" giả; dòng trống đã vào sổ thì Bước 2 vẫn giữ (giữ mọi dòng cũ) — không nhập gì ở đó thì xóa tay trong Excel |
| Bước 2: `⚠ Sổ theo dõi vừa được ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc ghép — đọc lại sổ, ghép lại` | Không phải lỗi: sổ được lưu trên trang Sổ theo dõi / trong Excel trong lúc Bước 2 chạy; Bước 2 không đè mà đọc lại, ghép lại — ô vừa lưu giữ nguyên |
| Bước 2: `✗ Sổ theo dõi liên tục bị ghi ở nơi khác … — chưa ghi gì; lưu xong / đóng Excel rồi chạy lại Bước 2` | Ba lần liền sổ bị ghi giữa lúc Bước 2 đọc và lúc ghi. Sổ không đổi gì; lưu xong trên trang, đóng Excel rồi chạy lại |
| Bước 2 (trước 29/10/2026): bấm Dừng / mất điện đúng lúc Bước 2 ghi → `THEO_DOI_GCN.xlsx` 0 KB, trang Sổ theo dõi / Bước 2 / Bước 3 báo `File is not a zip file` hay `Excel file format cannot be determined` | Sổ bị ghi thẳng nên cắt về 0 byte: chép bản mới nhất trong `theo_doi/sao_luu/` về `theo_doi/THEO_DOI_GCN.xlsx`. Từ 29/10/2026 Bước 2 ghi file tạm rồi đổi tên nên sổ cũ còn nguyên; file `THEO_DOI_GCN.<ngẫu nhiên>.tmp` sót lại sau khi bị Dừng thì xóa được |
| Bước 3: `⚠ <tên đơn>: hai chủ cùng tên khác CCCD trùng tên đơn — đơn sau ghi là …_<4 số>.docx` | Không phải lỗi: hai chủ cùng họ tên, khác CCCD, cùng số thửa; đơn sau thêm 4 số cuối CCCD vào tên. Trước 29/10/2026 đơn sau đè đơn trước mà log vẫn đếm đủ — chạy lại Bước 3 |
| Bước 3: `↪ n đơn đang có khác bản vừa tạo (sửa tay trong Word?) dời sang …bieu_mau/_cu_<giờ>` | Đơn cùng tên trong `bieu_mau/` khác bản sinh từ sổ (đã sửa tay trong Word) được dời vào `_cu_<giờ>/` thay vì bị đè; lấy chỗ đã sửa từ đó. Muốn đổi nội dung đơn thì sửa ở sổ theo dõi rồi chạy lại Bước 3 |

---

## 3. Bước 4 — OCR

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Đã có kết quả OCR cho phiên …` | Cùng mã phiên đã OCR: tích "Ép chạy lại" (`--ghi-de`: chuyển `ho_so/`, `ra_soat*.xlsx`, `log/`… vào `_cu_<thời gian>/`, không xóa; giữ `phan_loai/`, `bieu_mau/`) hoặc dùng mã phiên mới. Trên kho: từ chối khi máy khác còn đang OCR hồ sơ của phiên; máy *Tham gia* đang chờ giữa hai vòng thì không chặn được — khi tỉnh nó tự dừng `Phiên … vừa được tiếp nhận lại trên kho …` |
| `--incoming: bắt buộc cho luồng hồ sơ quét` (Bước 0) | Chạy `--luong ocr` mà không có `--incoming`; trên giao diện: chưa chọn *Hồ sơ quét định OCR* ở Bước 0 trang Chạy bước OCR — chọn thư mục bộ hoặc ZIP rồi chạy lại |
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

---

## 7. Giao diện web

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Giao diện: `Chua cai streamlit` | `pip install -r requirements.txt` rồi chạy lại `chay_giao_dien.bat`. Máy cài từ gói đóng gói: thiếu `python\` — giải nén lại cả ZIP |
| Giao diện: `Streamlit qua cu, can ban 1.52 tro len` | Máy có sẵn Streamlit cũ (pip không tự nâng khi đã có bản thỏa ràng buộc cũ): `pip install -r requirements.txt --upgrade` rồi chạy lại `chay_giao_dien.bat`. Bản cũ hơn 1.52 làm trang Rà soát OCR vỡ `TypeError … shortcut` và nút Tải về báo dữ liệu không hợp lệ |
| Trang hiện khung đỏ "<tên lỗi>: This app has encountered an error. The original error message is redacted…" | Lỗi chưa được bắt trong mã (`showErrorDetails = "type"` ẩn traceback trên trình duyệt). Câu lỗi đầy đủ và traceback in ở cửa sổ đen của `chay_giao_dien.bat`: chụp cửa sổ đó gửi người bảo trì; thường F5 hoặc bấm ↻ Đọc lại là làm tiếp được |
| Dựng gói (`dong_goi/dong_goi.py`) báo lỗi | Bảng lỗi khi dựng ở [dong-goi.md](dong-goi.md) mục 6 |
| Giao diện: "Đang chạy: …" khi bấm Chạy (hay **⬆ Đẩy tiếp lên kho** ở thanh bên), hoặc "Đang chạy <bước> — xem/dừng ở trang Chạy bước OCR/Excel" | Chỉ một việc một lúc cho cả ứng dụng, kể cả việc của luồng kia; chờ xong hoặc sang trang Chạy bước của luồng đó bấm Dừng (xác nhận). Trước 29/10/2026 câu này ở nút Đẩy tiếp bị `st.rerun()` xóa ngay (bấm như "không ăn") khi tab khác vừa chạy việc |
| Giao diện: "file đã bị sửa ngoài" / "đang mở trong Excel" | Đóng Excel, bấm Làm mới rồi sửa/lưu lại trên web. Sổ theo dõi: "File đã bị sửa ngoài (Excel?) sau khi nạp: <thửa> "<cột>" — …" nghĩa là đúng ô bạn đang sửa vừa bị ghi ở nơi khác (Excel, máy khác); sổ chỉ đổi ở ô khác (Bước 2 chạy xong) thì vẫn lưu được. Rà soát OCR: "Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm Làm mới." cũng hiện khi tab khác vừa lưu bảng này (lưu lần lượt, không mất sửa của tab kia); giá trị đang gõ còn trên form tới khi bấm Làm mới |
| Rà soát OCR: "Không ghi được bảng: … — thay đổi vẫn còn trên form, bấm Lưu lại." | Lỗi ghi file `ra_soat.xlsx` khác ngoài "đang mở trong Excel" (ổ đầy, phần mềm diệt virus đang giữ file…): xử lý nguyên nhân rồi bấm Lưu lại |
| Sổ theo dõi: "Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại (thay đổi vẫn còn trên bảng)." | Bước 2 chạy từ dòng lệnh / app khác hay Excel vừa ghi sổ giữa lúc trang nạp và lúc ghi: bấm **Lưu vào sổ theo dõi** lần nữa (ô đã sửa còn trong đệm, áp lên sổ mới) |
| Sổ theo dõi: "Không ghi được sổ: … — thay đổi vẫn còn trên bảng, bấm Lưu lại."; Bản đồ: "Không ghi được bảng cập nhật: … — giá trị vẫn còn trong ô, sửa lại ô để lưu lại." | Lỗi ghi file khác "đang mở trong Excel" (ổ đầy, phần mềm diệt virus giữ file…): xử lý nguyên nhân rồi lưu lại. Trước 29/10/2026 hai tab cùng lưu còn ra traceback `FileNotFoundError … .tmp.xlsx` và mất sửa của một tab — đã sửa (ghi lần lượt, tên tạm riêng) |
| Bản đồ: *Bỏ bộ* báo `Bộ "sao_luu" trùng thư mục hệ thống ban_do/sao_luu/ …` | Bộ tạo trước 29/10/2026 với tên "Sao lưu" / "Raw" nhận chính thư mục sao lưu CAP_NHAT_THUA / raw làm thư mục tờ; bỏ bộ sẽ mất sao lưu nên trang từ chối. Sửa tay `ban_do/bo_ban_do.json` (bỏ mục bộ đó). Bộ tạo từ nay nhận mã khác (`sao_luu_2`) |
| Sổ theo dõi: "Không còn trong sổ (ai đó đã xóa dòng?): …" | Thửa có ô đã sửa chưa lưu bị xóa dòng hay đổi Mã tờ-thửa trong Excel / trên Sheet: các thửa khác vẫn được lưu, ô của thửa nêu tên bị bỏ. Kiểm lại thửa đó trong sổ rồi sửa lại nếu cần. Trước 29/10/2026 chế độ máy báo traceback `KeyError: Không có thửa …` và không lưu được gì tới khi bấm Làm mới |
| Sổ theo dõi: "Còn n thửa chưa lưu — đổi lọc, ô Tìm hay trang vẫn giữ…" | Không phải lỗi: có ô đã sửa chưa bấm **Lưu vào sổ theo dõi** (kể cả thửa đang bị lọc khuất). Lưu để ghi, **Làm mới** để bỏ |
| Chế độ kho (trước 29/10/2026): vừa đăng xuất / đổi Gmail mà trang Sổ theo dõi, Rà soát OCR, Bản đồ vẫn làm việc bằng Gmail trước, hoặc vừa **Đăng nhập lại** mà trang vẫn báo "Token Google hết hiệu lực" | Kết nối của các trang nhớ 30 phút không theo đăng nhập. Đã sửa: kết nối theo mốc đăng nhập (`kho_ui.moc_dang_nhap`). Còn gặp → cập nhật code (`git pull`) và F5 |
| Giao diện (trước 28/10/2026): ô Tìm của Sổ theo dõi không thấy tên dù có trong sổ; ô Tổ dân phố có hai mục trông giống nhau hoặc app chạy lại mãi sau khi chọn TDP; thẻ thửa trang Bản đồ vỡ `ValueError: '…' is not in list`; trang Rà soát OCR vỡ cùng lỗi khi trạng thái gõ tay | Chuỗi gõ dấu tổ hợp (NFD) trong file / log so thô với chuỗi dấu gộp. Đã sửa gốc 28/10/2026: biên đọc chuẩn hóa NFC, ô Tìm gấp dấu hai phía (gõ không dấu cũng được), TDP so bằng `config.chuan_tdp`, giá trị dropdown ngoài danh mục về trống + cảnh báo. Còn gặp → cập nhật code (`git pull`) và F5 |
| Giao diện không thấy code mới sau khi sửa `ui/` hay `scripts/` | Bấm F5: `ui/app.py` gọi `core/nap_lai.kiem_tra()` đầu mỗi lượt (so mtime bằng tiền tố đường dẫn, ~2 ms), file đổi thì gỡ module cũ, xóa cache bytecode trang của Streamlit (nên nhiều tab vẫn nhận `views/*.py` mới) và clear cache (toast "Đã nạp lại code"); script nạp qua `paths.load_script` cũng được theo dõi. Riêng `ui/core/runner.py`, `ui/core/nap_lai.py`, `scripts/kho/loi.py`, `.streamlit/config.toml` thì khởi động lại `chay_giao_dien.bat`. Chế độ kho trước 29/10/2026: sửa code rồi F5 làm trang Rà soát OCR vỡ `UnserializableReturnValueError: Cannot serialize the return value … in _phien_kho()` (kết nối kho cũ trong `st.cache_resource` trả `TepKho` của lớp cũ) tới 30 phút — đã sửa: kết nối kho của Sổ theo dõi / Rà soát OCR khóa theo lớp `Kho` đang nạp như trang Bản đồ |
| Trang Quản trị kho chỉ hiện "chỉ dùng được ở máy quản trị…" | Máy này không có token kho và Gmail đang đăng nhập không phải tài khoản kho (`kho_ui.la_quan_tri`); việc quản trị làm ở máy quản trị (`kho_dang_nhap.py --kho`). Trang chỉ có ở chế độ kho |
| Trang Quản trị kho, tab Việc nền: "Chưa có log lịch trên máy này" hoặc "Chưa cài lịch" | Lịch `GTDD kho nhan so huu` chưa cài trên máy này (bấm **Cài lịch**) hoặc máy quản trị thật là máy khác; log chỉ ghi ở máy chạy lịch (`data/_he_thong/kho_nhan_so_huu/`) |
| "Địa bàn vừa được đổi ở tab khác: … → …. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện" | Hai tab trình duyệt của cùng một giao diện dùng chung một địa bàn (biến của tiến trình). Tab kia đổi ô Địa bàn thì lượt sau của tab này nạp lại theo địa bàn mới và bỏ cú bấm vẽ cho địa bàn cũ (từ 29/10/2026; trước đó cú bấm chạy luôn trên địa bàn mới — ví dụ **Xóa hẳn bộ** xóa bộ cùng tên của địa bàn kia). Kiểm đúng địa bàn rồi bấm lại nếu cần |
| Trang Bản đồ: "Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc. Kiểm lại địa bàn và bộ rồi chọn lại file." | Khung tải .dgn chạy ngay khi chọn file (callback `on_change`, chạy trước thân `app.py`): tab kia vừa đổi ô Địa bàn thì `_bat_dau_doc` không ghi / tải .dgn lên, không đọc trên địa bàn mới (rà soát RV-1, 29/10/2026; trước đó file đè .dgn cùng tên của địa bàn kia và đọc luôn trên đó). Kiểm địa bàn, bộ rồi chọn lại file |
| Trang Bản đồ: "Đang có lần đọc bản đồ ngầm (xuat_ban_do_ngam, pid …) — nút Đọc / Bỏ / tải .dgn khóa tới khi xong" | `xuat_ban_do_ngam.bat` đang đọc (`dang_chay.pid` trỏ tới tiến trình còn sống, tạo trước lúc ghi file): chờ xong, xem tiến độ `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`, dừng bằng `--dung`. PID cũ trong `dang_chay.pid` đã cấp cho chương trình khác (tạo sau lúc ghi file) không khóa trang |
| Trang Bản đồ / `xuat_ban_do.py`: `✗ MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation (hoặc chờ lượt đọc kia xong) rồi đọc lại` | MicroStation V8i là COM đơn thể hiện: máy đang mở MicroStation thì lượt đọc nhận được đúng cửa sổ đó nên từ chối, không dùng chung (trước 29/10/2026 lượt đọc ẩn cửa sổ, đóng file đang mở rồi tắt luôn MicroStation của người dùng hoặc của lượt đọc ngầm). Lưu, đóng MicroStation rồi **Đọc lại**; không thấy cửa sổ MicroStation nào (bản ngầm sót lại sau khi máy treo) thì tắt `ustation.exe` trong Task Manager |
| Trang Bản đồ / log đọc ngầm: `✗ MicroStation không mở được …: (-2147023174, 'The RPC server is unavailable.' …)` cho các file còn lại | MicroStation của lượt đọc bị tắt giữa chừng — trước 29/10/2026 thường do một lượt đọc khác bám chung rồi tắt nó; nay lượt thứ hai bị từ chối (dòng trên). Còn gặp: MicroStation bị đóng tay / treo — đọc lại các file đó |
| Hộp Thêm địa bàn (chế độ kho, máy thành viên): "Không gửi được yêu cầu (…) — nhắn quản trị tên địa bàn … và Gmail …" | Gmail đang đăng nhập chưa được chia sẻ `_he_thong` trên kho (người mới chưa có địa bàn nào), mất mạng hoặc hết đăng nhập: nhắn quản trị tên địa bàn và Gmail như hộp ghi; quản trị thêm người rồi tạo địa bàn ở trang Quản trị kho. Mở lại hộp chỉ thấy "đang chờ quản trị": bình thường — yêu cầu còn chờ, quản trị làm xong thì địa bàn hiện sau tối đa 1 phút |
| Thanh bên (chế độ kho): "Bản ghi dung lượng kho (_he_thong/dung_luong.json) không đọc được (máy quản trị chạy bản mã khác máy này, hoặc file bị sửa tay) — báo quản trị ghi lại…" | Bản ghi việc nền máy quản trị ghi không đúng dạng của bản mã trên máy này (quản trị chạy mã mới hơn gói đóng gói — thêm trường), JSON cụt, giờ `luc` khác dạng: máy thành viên vẫn làm việc bình thường, chỉ thiếu thanh dung lượng kho. Quản trị: cập nhật bản mã các máy cho cùng bản, hoặc bỏ file vào thùng rác để lượt việc nền sau ghi lại. Trước 29/10/2026 mọi trang của mọi máy thành viên (cả Hỏi đáp) chỉ còn traceback `TypeError` / `JSONDecodeError` / `ValueError` |
| Thanh bên (chế độ kho): "Gmail này chưa được chia sẻ địa bàn <địa bàn> trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền."; thân trang dừng ở cùng lời nhắc | Địa bàn đang làm (`cau_hinh.json`) không có trong các địa bàn Gmail đang đăng nhập được chia sẻ: vừa đổi Gmail, quản trị vừa thu quyền. Chọn địa bàn khác ở ô Địa bàn, hoặc nhờ quản trị cấp quyền (trang Quản trị kho / `kho_chia_se.py --them-nguoi`) rồi tải lại trang. Trước 29/10/2026 thanh bên im lặng còn trang Sổ theo dõi báo nhầm "Chưa có sổ theo dõi trên kho. Chạy Bước 2" |
| Thanh bên (chế độ kho): "Không đọc được danh sách địa bàn trên kho: … — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại"." | Liệt kê địa bàn trên kho lỗi (mất mạng, Drive quá tải, hết hạn đăng nhập) trong khi số liệu thanh bên vẫn đọc được: kiểm mạng rồi F5; hết hạn thì **Đăng nhập lại**. Trước 29/10/2026 máy chưa có địa bàn thấy nhầm "Chưa có địa bàn nào được chia sẻ…", máy đã có địa bàn thì thanh bên im lặng |
| Thanh bên (chế độ kho): "Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu cho quản trị…" | Kho trả danh sách rỗng thật: Gmail này chưa được cấp địa bàn nào. Bấm **Thêm địa bàn** gửi yêu cầu (quản trị làm ở trang Quản trị kho), hoặc nhờ quản trị cấp quyền |
| Thanh bên: "Không giải phóng được khóa: … — kiểm mạng rồi bấm lại (khóa không bỏ được tự hết sau 10 phút)." | Mất mạng / hết hạn đăng nhập đúng lúc bấm **Giải phóng khóa của máy này** (có thể đã bỏ được một phần — danh sách khóa đọc lại): có mạng lại thì bấm lại. Trước 29/10/2026 thanh bên hiện traceback và thân trang trống |
| Thanh bên: "Đăng nhập không xong: Bạn đã bấm Hủy / không cho phép trên trang Google…", "…Chưa tích đủ quyền Drive và Sheets…", "…Lỗi <tên> (…) — kiểm mạng…", "…lỗi chương trình — … gửi phần Chi tiết…" | Câu là dòng `✗ …` cuối của `kho_dang_nhap.py`: bấm Hủy / Từ chối trên trang đồng ý của Google (oauthlib `AccessDeniedError`), bỏ tích quyền Drive / Sheets (`Scope has changed`), mất mạng lúc đổi mã… — làm theo câu rồi bấm **Đăng nhập Google** lại. Không có dòng ✗ (script chết lúc khởi động, thiếu thư viện) → "lỗi chương trình": mở *Chi tiết* (toàn bộ output) gửi quản trị; thường do cài thiếu `pip install -r requirements.txt`. Trước 29/10/2026 thanh bên in nguyên dòng cuối traceback tiếng Anh |
| Sổ theo dõi (chế độ kho): "Không đọc được sổ trên kho Drive: … — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở thanh bên." | Lỗi kho lúc kết nối, tìm sổ hay đọc Google Sheet (mất mạng, hạn mức, hết hạn đăng nhập). Trước 29/10/2026 lỗi lúc đọc Sheet ra traceback |
| Sổ theo dõi: `Sổ THEO_DOI_GCN.xlsx không có sheet "THEO DÕI" (đã đổi tên hoặc xóa trong Excel?) — …` | Sheet của sổ bị đổi tên / xóa trong Excel, hoặc file bị thay bằng workbook khác cùng tên: mở sổ, đặt lại tên sheet `THEO DÕI` (hoặc lấy bản trong `theo_doi/sao_luu/`) rồi tải lại trang. Trước 29/10/2026 trang vỡ `KeyError: Worksheet THEO DÕI does not exist` |
| Sổ theo dõi: "Không lưu được: Dòng có Mã tờ-thửa trống trong sổ … — điền Mã tờ-thửa …" / "Không lưu được: Không có thửa "…" trong sổ theo dõi — … Làm mới từ file …" (chưa ghi gì) | Sổ có dòng gõ tay dưới bảng (hay dòng Tổng lọt vào từ Bước 2 trước 29/10/2026) không có Mã tờ-thửa mà bạn vừa sửa ô của nó, hoặc thửa không còn trong sổ: điền Mã tờ-thửa bằng Excel / bấm **Làm mới từ file** rồi sửa lại. Cả lượt chưa ghi gì, ô đã sửa còn trên bảng. Trước 29/10/2026 traceback `KeyError` |
| Rà soát OCR, Thêm dòng tay: "Không thêm được dòng: ô Mã hồ sơ trống — …" / "Không thêm được dòng: bảng đang mở trong Excel…" / "Không lưu được lên kho: … (dòng vẫn còn trên form)" / "Đang có việc chạy trên phiên này (Bước 4/5), chờ xong." | Ô *Mã hồ sơ* bị xóa trống (nhập lại mã — mặc định là mã dòng đang xem); bảng đang mở trong Excel (đóng Excel); lỗi kho (kiểm mạng / đăng nhập lại); Bước 4/5 đang chạy trên phiên (chờ xong) — giống nút Lưu. Không ghi gì, các ô đã gõ còn trên form. Trước 29/10/2026 thiếu mã hay lỗi kho ra traceback, Thêm dòng ghi được cả khi Bước 5 đang chạy |
| Rà soát OCR (chế độ kho): "Không đọc được kho Drive: … — kiểm mạng rồi bấm Làm mới hoặc tải lại trang (F5)…" / "Không đọc được ảnh trang trên kho Drive: …" | Lỗi kho lúc kết nối, liệt kê phiên, đọc bảng hay tải ảnh trang / JSON hồ sơ (thường gặp khi mạng chập chờn lúc chuyển dòng): kiểm mạng rồi Làm mới / F5; hết hạn thì **Đăng nhập lại**. Trước 29/10/2026 lỗi lúc đọc bảng / ảnh ra traceback |
| Rà soát OCR / Bước 5: "Không đọc được bảng rà soát … (BadZipFile: …) — file hỏng hoặc ghi dở (Bước 4 bị Dừng giữa lúc lưu?): …" | `ra_soat.xlsx` cụt (Bước 4 bị Dừng / mất điện đúng lúc lưu, chép dở) hay không phải xlsx: lấy bản sao lưu trong `log/sao_luu_ra_soat/` của phiên (nếu có), hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" (`--chi-tao-ra-soat`). Từ 29/10/2026 Bước 4 lưu bảng qua file tạm rồi đổi tên nên không còn để lại bảng cụt; trước đó trang Rà soát vỡ `BadZipFile`, Bước 5 traceback |
| Rà soát OCR (chế độ kho), cảnh báo vàng đầu trang: "Lần lưu <ID> (<bảng>, phiên …): Dòng N của "Rà soát" đổi chỗ trong lúc ghi nên bị ghi nhầm — xem lịch sử phiên bản của Sheet" | Có người sắp xếp / chèn / xóa dòng trên web Google Sheet đúng lúc bạn lưu: giá trị của bạn đã tới đúng dòng theo ID; ô vừa ghi nhầm vào dòng khác không trả lại được (câu ghi "đã trả lại giá trị cũ" thì không cần làm gì). Mở Google Sheet → lịch sử phiên bản, khôi phục ô của dòng N. Cảnh báo còn tới lần Lưu / Thêm dòng / Làm mới sau. Trước 29/10/2026 trang chỉ toast "Đã lưu" |
| Rà soát OCR (chế độ máy): "Không lưu được: Không có dòng ID "…" trong ra_soat.xlsx — bấm Làm mới rồi sửa lại (thay đổi vẫn còn trên form)." | Dòng đang sửa vừa bị xóa / đổi ID trong Excel sau khi trang nạp: bấm **Làm mới**, kiểm lại dòng rồi sửa. Trước 29/10/2026 traceback `KeyError` |
| Sẵn sàng? Bước 5 (trước 29/10/2026): ✅ "… n dòng, n đạt chuẩn" rồi Bước 5 báo `✗ Còn 1 dòng chưa đạt chuẩn` | Ô *Trạng thái rà soát* gõ tay ngoài danh mục (`đã kiểm` chữ thường, dán đè): khung Sẵn sàng? chỉ đếm "Chưa kiểm" là chưa kiểm. Đã sửa: mọi trạng thái khác *Đã kiểm* là chưa đạt như Bước 5; đặt lại trạng thái bằng trang Rà soát (dòng đó hiện như *Chưa kiểm*) |

Bộ chạy kho và việc nền (chế độ kho):

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `Kho gần đầy (…%): … — KHÔNG đẩy (kho từ 95%); vùng tạm giữ lại …` (bộ chạy), Sẵn sàng? ❌ "Kho gần đầy" | Bản ghi dung lượng của máy quản trị (còn mới) cho thấy kho cộng phần sắp đẩy ≥ 95 %: quản trị dọn `_cu_*` / thùng rác hoặc nâng gói, rồi bấm **⬆ Đẩy tiếp lên kho** (bản ghi cập nhật 10 phút một lần) |
| `<job> đang chạy ở tiến trình khác trên máy này (PID …, pha …) — không đẩy tiếp; chờ nó xong` (`--tiep-tuc` / ⬆ Đẩy tiếp) | Lần chạy đó còn sống (thường chạy ở dòng lệnh, ngoài giao diện): chờ nó xong; nó tự đẩy và xóa vùng tạm |
| `Phiên … vừa được tiếp nhận lại trên kho (máy khác Ép chạy lại / --ghi-de, kết quả cũ đã dời vào _cu_…/) — máy này dừng …` (Bước 4 Tham gia) | Lúc máy này chờ giữa hai vòng, máy khác Ép chạy lại phiên: kết quả cũ đã ở `_cu_<giờ>/`, máy này không ghi vào đó; chạy lại **Tham gia** cho phiên mới |
| `Mất khóa … trong lúc chạy (gia hạn … lỗi: …) — KHÔNG đẩy …` | Lần gia hạn khóa lỗi (mạng đứt giữa phản hồi…): kết quả giữ ở vùng tạm; mạng ổn thì **⬆ Đẩy tiếp lên kho** (máy khác có thể đã làm cùng việc — xem bản `xung_dot` nếu có) |
| `Đang có người giữ "…": <Gmail mình> (<máy mình>, …)` khi Đẩy tiếp ngay sau khi bấm Dừng | Trước 29/10/2026 khóa của chính lần chạy vừa Dừng chặn Đẩy tiếp; bản mới tự bỏ khóa đó. Bản cũ: bấm **Giải phóng khóa của máy này** rồi Đẩy tiếp |
| `khóa trùng trong bảng — sửa trên Sheet trước` (Lưu bảng, Bước 2) | Google Sheet có hai dòng cùng khóa (người gõ trùng trên web; trước 29/10/2026 còn do values.append gửi lại sau lỗi mạng): xóa dòng thừa trên Sheet rồi lưu lại. Bảng TRANG_THAI không chặn — ghi vào dòng đầu, log bộ chạy `⚠ Bảng TRANG_THAI: … trùng …` |
| `⚠ Bảng TRANG_THAI: phiên …, Bước …: …` (log bộ chạy) | Bảng chỉ mục không ghi được hết (dòng trùng, máy khác vừa thêm cùng phiên, nhật ký): bước vẫn xong; xóa dòng thừa trên Sheet nếu báo trùng |
| `Mất kết nối lúc thêm dòng vào "…": n/m khóa đã có trên Sheet — kiểm trên Sheet rồi thêm lại phần thiếu` | Mạng đứt đúng lúc thêm dòng và chỉ một phần dòng có trên Sheet: mở Sheet kiểm, thêm lại phần thiếu |
| Bước 0 trong bộ chạy in `(chế độ local)` và `✅ Không có lỗi chặn` dù máy ở chế độ kho (trước 29/10/2026) | Chế độ đặt bằng `data/cau_hinh.json["kho"]` không tới được script bước; bản mới bộ chạy truyền `KHO_BACKEND`. Bản cũ: đặt biến `KHO_BACKEND=drive` |
| Việc nền: `✗ Đã có _he_thong/yeu_cau/da_xu_ly/<tên>.json trên kho — không di chuyển đè` lặp mỗi lượt (trước 29/10/2026) | Hai lượt việc nền chồng nhau (lịch + ▶ Chạy ngay) tạo lại file yêu cầu: bỏ file `_he_thong/yeu_cau/<tên>.json` còn sót (chủ là tài khoản kho) vào thùng rác. Bản mới lượt sau bỏ qua yêu cầu lượt trước đã làm |
| Việc nền: `✗ Yêu cầu …: … — loi: ghi kết quả / dời yêu cầu không được — lượt sau làm lại (…)` | Lỗi Drive ở một yêu cầu: lượt vẫn làm yêu cầu sau, siết khóa, dọn khóa, ghi `dung_luong.json` (mã thoát 1); lượt sau làm lại (đã ghi kết quả thì chỉ dời). Lặp mãi → xem log lượt, kiểm file yêu cầu trên Drive |
| Khung tải lên (Excel, hồ sơ quét, .dgn — chế độ kho): `đã có <tên> trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại` | Kho phân biệt hoa/thường nhưng vùng tạm Windows của bộ chạy thì không: hai file `HS1-GCN.pdf` / `hs1-GCN.pdf` kéo về sẽ đè nhau. Tải lại đúng tên đã có (.dgn: cùng tên thì thay file cũ) hoặc đặt tên khác. Thư mục bộ / hồ sơ chỉ khác hoa/thường thì app tự dùng thư mục đã có |
| `Trên kho có file chỉ khác hoa/thường, kéo về máy sẽ đè nhau: … và … — đổi tên hoặc bỏ bớt trên Drive rồi chạy lại` (bộ chạy, pha kéo) | Hai file đã lỡ cùng nằm trên kho (tải trước 29/10/2026 hoặc tải tay trên Drive web): đổi tên / bỏ một bản trên Drive rồi chạy lại bước |
| Trang Bản đồ (chế độ kho) quay lâu khi rời ô cập nhật thửa, rồi `… — chưa lưu` kèm `Drive không phản hồi sau 8 lần thử (… 429 …)` | Mã 429 = Google Sheets từ chối vì vượt hạn mức đọc/ghi (60 lượt/phút mỗi người, 300/phút cả nhóm dùng chung một app Google); bộ thử lại chờ tới khoảng một phút. Chờ một lát rồi sửa lại ô; nhiều người cùng nhập thì giãn ra. Chi phí mỗi lần lưu: [kho-drive.md](kho-drive.md) mục 5.5 |
| Thanh bên / Bước 0: "Việc nền kho không cập nhật từ …" | Việc nền máy quản trị không chạy (máy tắt, lịch gỡ, token hết hạn): xem tab Việc nền ở trang Quản trị kho và log lượt. Một yêu cầu lỗi không còn làm đứng mốc này (rà soát 29/10/2026) |

Lỗi tải về ở chế độ kho ("Failed to generate file for download") và lỗi đăng nhập hết hạn xem [kho-drive.md](kho-drive.md) mục 8.
