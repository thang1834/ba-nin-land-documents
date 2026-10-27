# Hướng dẫn sử dụng — Bộ công cụ xử lý dữ liệu đất đai và OCR hồ sơ quét (Bá Nin Land Documents)

Tài liệu này dành cho **người vận hành** (cán bộ địa chính / tổ công tác). Phần kỹ thuật chi tiết xem `README.md`.

## 1. Công cụ làm gì

Hai luồng độc lập:

1. **Luồng Excel đất đai** — từ các bảng Excel của tổ dân phố → lọc, phân loại thửa → sổ theo dõi xác minh chủ/GCN → in đơn đăng ký (Word) cho thửa đủ điều kiện.
2. **Luồng hồ sơ quét** — từ PDF chụp GCN và CCCD → OCR → bảng rà soát để người kiểm đối chiếu ảnh → báo cáo thu thập theo mẫu Excel của Văn phòng đăng ký.

Trên giao diện web mỗi luồng là một trang **Chạy bước** riêng — *Chạy bước Excel* (`0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word`) và *Chạy bước OCR* (`0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`) — đều mở đầu bằng bước **Kiểm tra** của luồng đó; luồng Excel không cần khóa OCR. Số bước giữ theo tên script nên khớp với log và tài liệu này.

Máy chỉ **hỗ trợ đọc**; mọi giá trị đưa vào báo cáo đều phải qua người rà soát theo ảnh.

## 2. Chuẩn bị một lần

1. Cài Python 3.11+ và thư viện: mở PowerShell tại thư mục dự án, chạy `pip install -r requirements.txt`.
2. Cài **LibreOffice** (xem README mục 4) để tính lại công thức báo cáo và đọc .xls. Tesseract không cần nữa (đang tắt).
3. OCR bằng AI (mặc định): máy đang chạy **9router** (`http://localhost:20128`). Vào dashboard → *API Keys* → tạo khóa, rồi nhờ người quản trị đặt một lần trên máy: tạo file `.secrets\khoa_api.env` trong thư mục dự án có dòng `NINE_ROUTER_API_KEY=<khóa>` (hoặc `setx NINE_ROUTER_API_KEY "<khóa>"` rồi mở lại PowerShell). Giao diện web không có chỗ nhập khóa. Không có khóa thì Bước 4 không chạy được (trang Chạy bước OCR báo đỏ "Chưa có khóa OCR" ở Bước 0 và Bước 4; luồng Excel không cần khóa).
4. Kiểm tra mọi thứ sẵn sàng (không tham số: kiểm cả hai luồng; lệnh kiểm riêng từng luồng ở mục 4 và 5 — trên giao diện là Bước 0 của từng trang Chạy bước):

```bash
python -X utf8 scripts/0_kiem_tra.py
```

5. Bất kỳ lúc nào muốn biết "đang ở bước nào, còn thiếu gì, làm gì tiếp":

```bash
python -X utf8 scripts/tinh_trang.py
```

   In bảng tình trạng từng bước (số thửa, cột còn trống trong sổ theo dõi, dòng chưa rà soát, báo cáo đạt/chưa) kèm lệnh cho bước kế tiếp, và lưu `data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md` để gửi tổ.

> Mọi lệnh đều chạy từ thư mục dự án (thư mục chứa `README.md`, ví dụ `cd "C:\Users\<tên>\Desktop\Bá Nin Land Documents"`), luôn kèm `python -X utf8` để hiện tiếng Việt đúng.

## 2b. Giao diện web (thay cho gõ lệnh)

Bấm đúp `chay_giao_dien.bat` (hoặc `python -X utf8 -m streamlit run ui/app.py`) rồi mở **http://127.0.0.1:8501**. Chỉ máy này truy cập được; đóng cửa sổ đen là tắt giao diện (việc đang chạy cũng bị dừng).

| Trang | Dùng để |
|---|---|
| **Thanh bên → Địa bàn** | Các trang gom theo luồng: **Luồng Excel đất đai** (Chạy bước Excel, Sổ theo dõi, Bản đồ), **Luồng hồ sơ quét (OCR)** (Chạy bước OCR, Rà soát OCR) và Hướng dẫn. Thanh bên mặc định thu gọn thành dải biểu tượng trang ở mép trái (tiêu đề mục ẩn, chỉ còn biểu tượng; rê chuột xem tên trang, bấm để chuyển trang); bấm **»** ở góc trên trái để mở ra, **«** để thu lại — trình duyệt nhớ lựa chọn thu/mở lần gần nhất (nếu trước đây để mở thì bấm **«** một lần). Chọn địa bàn đang làm (tỉnh/phường); mọi trang và mọi bước đọc/ghi trong `data/<địa bàn>/`. Nút **＋** cạnh ô mở hộp **Thêm địa bàn**: gõ tỉnh và phường/xã (có dấu; chỉ chữ, số, dấu cách và `. , - ( )`) → **Tạo địa bàn** tạo thư mục mới và chuyển ngay sang địa bàn đó (ô Tổ dân phố về *(cả xã)*); từ đó ô Địa bàn hiện tên có dấu đã gõ (ví dụ *Bắc Ninh › Cẩm Lý*). Địa bàn tạo từ trước hiện tên thư mục không dấu (`bac_ninh/cam_ly`): gõ tên có dấu của nó trong hộp này, nút thành **Chuyển sang** — bấm là từ đó hiện tên có dấu, không tạo thêm gì. Không đổi được khi đang có việc chạy. Dòng cuối thanh bên ghi **Mã nguồn: <mã commit> <ngày>** — bản mã đang chạy; sau khi cập nhật code (git) và khởi động lại, dòng này phải đổi. |
| **Chạy bước Excel** | Trang mặc định, cho luồng Excel đất đai. Trên cùng chọn **Mã phiên đang làm** một lần (chỉ liệt kê phiên của luồng này: đã có Bước 1 hoặc chưa có gì; hoặc đặt mã mới) — một mã dùng chung Bước 1–3, mỗi tổ dân phố một phiên. Thanh **bước** `0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word` có dấu ✓ đã có kết quả cho phiên này, ● dở dang, ○ chưa chạy (dòng "Đã có:" kể các bước của luồng và TDP của phiên). Bên trái: tham số của bước và nút **▶ Chạy** (kèm lệnh tương đương); bên phải: **Sẵn sàng?** (✅/❌ kiểm trực tiếp trên dữ liệu: Excel trong `dau_vao/excel/`, phiên Bước 1, sổ theo dõi, thửa đủ điều kiện tạo đơn) và mục **Bước này làm gì** (thu gọn sau lần xem đầu, có liên kết sang trang Hướng dẫn). **Bước 0** chỉ có ô *File TDP mới* (bắt buộc), *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* (+ sheet): kiểm LibreOffice, Excel đủ cột, mã phiên chưa có kết quả Bước 1/Bước 3 — không cần khóa OCR; chưa chọn file thì nút Chạy vẫn bấm được nhưng có cảnh báo vàng và log báo ✗. **Bước 1** có ô **Tổ dân phố của phiên** (gợi ý từ tên file `TDP <tên>_1.xlsx`, đổi file là gợi ý đổi theo; không suy được thì phải gõ tay — nút Chạy chỉ bật khi đã có; mỗi TDP một phiên) — tên này ghi vào cột `TDP` và là phạm vi lọc ở thanh bên. Xong: khung kết quả (đường dẫn, nút **Mở thư mục**, gợi ý bước tiếp: sau Bước 2 → nhập cột vàng ở trang Sổ theo dõi rồi chạy Bước 3; sau Bước 3 → luồng Excel xong, đơn Word trong `bieu_mau/`) hoặc khung lỗi trích các dòng ✗. **Log** nằm trong mục gập (lọc *Chỉ cảnh báo & lỗi*, tải .log); **Lịch sử chạy** liệt kê 20 lần gần nhất (Bước 0 ghi kèm luồng). Cả ứng dụng mỗi lúc chỉ chạy một việc: đang chạy bước của luồng OCR thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước OCR" và nút Chạy khóa. |
| **Chạy bước OCR** | Cùng bố cục, cho luồng hồ sơ quét: **Mã phiên đang làm** chỉ liệt kê phiên OCR (đã có Bước 4 hoặc chưa có gì) — một mã dùng chung Bước 4–5, mỗi bộ hồ sơ quét một phiên. Thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`. **Bước 0** chỉ có ô *Hồ sơ quét định OCR* (bắt buộc) và ô tích *Sắp xếp mỗi hồ sơ vào một thư mục riêng* (mặc định bật): kiểm khóa OCR / LibreOffice, tên file PDF, hồ sơ đủ GCN + GT, ước thời gian OCR, mã phiên chưa có kết quả OCR; **Sẵn sàng?** đếm PDF/ZIP trong `dau_vao/ho_so_quet/` và báo có khóa OCR chưa. **Bước 4**: chế độ *OCR mới* / *Chỉ tạo lại bảng rà soát* / *Chấm điểm theo bộ chuẩn* (mục 5), ô sắp xếp, số hồ sơ song song mặc định = số nhân CPU và ước thời gian OCR trước khi chạy, *Ép chạy lại* khi phiên đã có kết quả; đang chạy: thanh tiến độ "i/N hồ sơ — còn khoảng…" với nút **Dừng** có xác nhận, log gom theo hồ sơ; xong có liên kết sang Rà soát OCR (không hiện sau chế độ chỉ tạo lại bảng hay chấm điểm). **Bước 5** có hai chế độ xuất (mục 5); xong → bàn giao (trang Hướng dẫn mục 7). Đang chạy bước của luồng Excel thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước Excel". |
| **Rà soát OCR** | Hàng trên cùng: chọn phiên, bảng rà soát, **Hồ sơ** (chấm màu nặng nhất, số dòng, đã kiểm x/n) rồi **Dòng người–thửa trong hồ sơ**; nút **?** cạnh *Làm mới* liệt kê cách làm và phím tắt; vấn đề máy phát hiện hiện dạng chip vàng ngay dưới. Mỗi dòng người–thửa hiện cạnh một khung ảnh gồm mọi trang GCN rồi thẻ (nút **GCN** / **GT (thẻ)** trên thanh công cụ nhảy thẳng tới loại giấy đó): bấm vào ảnh rồi lăn chuột để phóng quanh con trỏ, kéo để di, ◀ ▶ hoặc phím ←/→ đổi trang, 0 vừa khung, 1 kích thước thật, R xoay, T xem văn bản máy đọc của trang, F hoặc ⛶ toàn màn hình (Esc thoát; nếu trình duyệt chặn thì bấm **Mở rộng** dưới khung). Form bên trái cuộn riêng, nút Trạng thái/Ghi chú/Lưu ở đầu form; sửa trực tiếp các ô, đặt Đã kiểm/Loại bỏ, **Lưu** (Ctrl+Enter) hoặc **Lưu và sang dòng kế** (Ctrl+Shift+Enter). Danh sách dòng có chấm màu: 🔴 thiếu tài liệu/không đọc được, 🟢 GCN–thẻ không khớp hoặc chuyển quyền, 🟡 thiếu trường/đọc mờ. Bộ lọc nằm trong nút **Bộ lọc** (ghi vào `ra_soat.xlsx`, giữ dropdown/ô vàng, có sao lưu ở `data/<địa bàn>/dot/<mã phiên>/log/sao_luu_ra_soat/`). Có thể thêm dòng tay. |
| **Sổ theo dõi** | Lọc thửa, sửa cột vàng ngay trên bảng (dropdown sẵn), bấm **Lưu vào sổ theo dõi** (sao lưu trước, công thức Kiểm tra và dropdown giữ nguyên). |
| **Bản đồ** | Xem thửa trên nền ảnh vệ tinh để quy chủ. Ô **Tổ dân phố** ở thanh bên là phạm vi làm việc: bản đồ gộp phiên Bước 1 chạy gần nhất của mỗi TDP (theo lúc chạy Bước 1, không theo lúc sửa thư mục phiên); chọn một TDP thì thửa của TDP khác tô xám nhạt "TDP khác" (xem được, không cập nhật), danh sách Cần quy chủ và bảng đối chiếu chỉ tính TDP đó, ô Tờ ghi thêm số thửa của TDP (tờ bản đồ thường có thửa của nhiều TDP nên không lọc theo tờ); "(cả xã)" hiện tất cả. Lần đầu: mở khối **File bản đồ (.dgn) của địa bàn**, chọn file `.dgn` (bản đồ địa chính MicroStation/gCadas) là tự chạy — máy mở MicroStation ngầm để đọc, mỗi tờ vài giây; file tổng nhiều tờ (có khung "TỜ SỐ N") tự tách thành từng tờ. File chép tay vào `data/<địa bàn>/dau_vao/ban_do/` được liệt kê với nút **Đọc**. Đang chạy có nút **Hủy** (dừng hẳn, tờ đã xong vẫn giữ). Muốn xuất nhiều tờ mà vẫn thoải mái tắt/mở lại giao diện: bấm đúp `xuat_ban_do_ngam.bat` ở thư mục gốc (chạy ngầm tách rời, log ở `data/_he_thong/ban_do/`; xem tiến độ `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`, dừng `--dung`). Góc trên phải bản đồ có ô **tìm số thửa** (gõ số thửa, hoặc `tờ_thửa` như `145_74` để tự mở tờ đó, rồi Enter để phóng tới) và nút **cài đặt** mở bảng nâng cao: **màu trạng thái** tô trong hay viền, bấm vào từng ô màu để ẩn/hiện trạng thái đó, bật tắt **số thửa** và **tên chủ** trên thửa. Nút lớp bản đồ ở góc trên trái, dưới nút zoom (như Google Maps) để chọn **nền** Google/Esri/OpenStreetMap (cần internet). Nút **?** góc dưới phải mở bảng hai cột: chức năng các nút (trái) và phím tắt (phải). Phím tắt gõ được bất cứ lúc nào trên trang Bản đồ, không cần bấm vào bản đồ trước, trừ khi đang gõ trong ô nhập hoặc ô chọn đang mở danh sách: Space về tờ, T về thửa, F toàn màn hình, / tìm thửa, B nền, N số thửa, H tên chủ, P ẩn/hiện bảng thửa. Màu: xanh dương đã xác minh, xanh lá có chủ, cam chưa có chủ, tím đất UBND, xám không có trong sổ. Nút **Tờ**/**Thửa** dưới nút zoom để về trọn tờ hoặc về thửa vừa bấm. **Bấm thửa** để xem chủ/loại đất/diện tích hai nguồn và nút mở Google Maps; **Tải KML** để mở tờ trong Google Earth. Lựa chọn tờ, nền, màu và vị trí được ghi nhớ cho lần sau. Bên dưới là bảng **đối chiếu** bốn loại: thửa trên bản đồ mà sổ không có, thửa trong sổ mà bản đồ không thấy, thửa lệch loại đất/diện tích (nghi quy chủ sai số thửa), thửa có trong Bước 1 của nhiều TDP — tải được Excel (đủ bốn sheet). Số tờ lấy từ tên file (`dc85-4.dgn` → 85); nếu tờ thật là số khác thì gõ vào ô **Số tờ** và **Đọc lại**. Thửa có "Cảnh báo" (nhiều số thửa, diện tích lệch) thường do ranh trên DGN chưa nối hoặc nhãn cũ. |
| **Báo cáo ngày** | Điền số liệu hôm nay của từng tổ dân phố vào file mẫu **BÁO CÁO HẰNG NGÀY** của phường (mỗi tổ một sheet, sheet BÁO CÁO TỔNG tự cộng): *đã thu thập* = số thửa Bước 1 của tổ, *cần quy chủ* / *đã quy chủ* như tab Cần quy chủ của trang Bản đồ. Lần đầu tải file mẫu lên; sau đó bấm **▶ Cập nhật hôm nay** (hoặc để lịch 2 giờ/lần ở máy quản trị chạy), xem bảng tính thử và lần cập nhật gần nhất, **⬇ Tải file báo cáo**. Chi tiết ở mục 4. |
| **Hướng dẫn** | Quy trình nghiệp vụ Scan OCR và rà soát cho người quét / người vận hành / người kiểm: đặt tên file, thư mục, Bước 0/4, cách rà soát từng dòng, quy tắc dữ liệu, xuất báo cáo, lỗi thường gặp. Có nút tải .md. |

Lưu ý khi file Excel đang mở trong Excel thì giao diện không ghi được — đóng Excel rồi bấm Lưu lại.

### Tổ dân phố (profile)

Mô hình **Tỉnh › Xã/Phường › Tổ dân phố**: địa bàn là xã/phường (thư mục `data/<tỉnh>/<xã>/`), còn TDP là đơn vị làm việc hằng ngày. Mỗi TDP chạy **một phiên Bước 1** từ file Excel của TDP đó (ô *Tổ dân phố của phiên* ở Bước 1; phiên cũ chưa gắn thì suy từ tên file). Ô **Tổ dân phố** ở thanh bên chọn TDP đang làm: Bản đồ, Cần quy chủ, đối chiếu chỉ tính thửa của TDP đó; thửa của TDP khác vẫn thấy nhưng tô xám. Sổ theo dõi có cột `TDP`. Chọn "(cả xã)" để nhìn toàn bộ.

## 2c. Kho dữ liệu chung (Google Drive) — chế độ kho

Khi quản trị bật **chế độ kho** trên máy, dữ liệu không nằm trong `data/` của máy nữa mà ở **kho chung trên Google Drive**, cùng cây thư mục địa bàn / phiên như mục 3. Mọi máy, mọi người làm trên một kho; máy chỉ giữ bản tạm trong lúc chạy một bước (kéo về → chạy → đẩy lên → kiểm → xóa bản tạm). Thanh bên có khối **☁ Kho Drive**, đầu trang Chạy bước ghi "☁ kho Drive".

**Đăng nhập (mỗi người, trên mỗi máy):**
1. Thanh bên → **Đăng nhập Google** → trình duyệt mở trang của Google → chọn **Gmail của chính bạn** (Gmail quản trị đã chia sẻ địa bàn). Mật khẩu chỉ gõ trên trang của Google.
2. Lần đầu Google báo "Google chưa xác minh ứng dụng này": bấm **Nâng cao → Đi tới …** — đây là ứng dụng riêng của nhóm. Cho phép truy cập Drive và Sheets.
3. Xong, thanh bên hiện Gmail của bạn. Chưa đăng nhập thì mọi trang (trừ Hướng dẫn) chỉ nhắc đăng nhập.
4. Đăng nhập hết hạn sau **7 ngày** (ứng dụng đang ở chế độ thử): thanh bên báo lỗi kho → bấm **Đăng nhập lại**. Bấm **Đăng xuất** khi giao máy cho người khác.

**Khối ☁ Kho Drive ở thanh bên:**
- Thanh dung lượng **Gmail của bạn** và **kho**. Kho dùng từ 80 % báo vàng, từ 95 % báo đỏ và chặn đẩy thêm → báo quản trị.
- "N file của bạn chờ kho nhận sở hữu": file bạn vừa tạo tạm tính vào dung lượng Gmail của bạn; máy quản trị nhận về kho 10 phút một lần. Báo "Việc nền kho không cập nhật" → báo quản trị.
- **Khóa máy này đang giữ**: khi chạy một bước, máy giữ khóa để máy khác không chạy trùng. Sau khi bấm **Dừng** hoặc máy treo, bấm **Giải phóng khóa của máy này** để người khác làm được ngay (không thì khóa tự hết sau 10 phút).
- "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" (mất mạng giữa chừng): có mạng lại thì bấm **⬆ Đẩy tiếp lên kho**. Không tự xóa thư mục `C:\GTDD_TAM`.
- **Mở địa bàn trên Drive**: xem thư mục địa bàn trên trình duyệt.

**Địa bàn:** ô Địa bàn chỉ liệt kê địa bàn đã chia sẻ cho Gmail của bạn. Cần địa bàn mới hoặc thêm người → nhờ quản trị (không tự tạo, không tự chia sẻ thư mục): bấm **＋** cạnh ô, gõ tỉnh và phường/xã — hộp ghi sẵn hai lệnh (`kho_chia_se.py --tao` và `--them-nguoi` kèm Gmail của bạn) để gửi quản trị; quản trị chạy xong thì địa bàn hiện trong ô sau tối đa 1 phút.

**Chạy bước:**
- Ô chọn file liệt kê file **trên kho** (dưới ô ghi `☁ kho:<đường dẫn>`). Nút **↻ Đọc lại kho** đọc lại danh sách (tự đọc lại sau 1 phút và sau mỗi lần chạy xong).
- Đưa file vào kho bằng khung **⬆ Tải … từ máy này lên kho**: Excel TDP ở Bước 0–1 trang Chạy bước Excel; PDF quét hoặc ZIP ở Bước 0 và Bước 4 trang Chạy bước OCR (gõ tên **Bộ hồ sơ**; PDF tên đúng `<Mã>-GCN.pdf` / `<Mã>-GT.pdf` vào thẳng `<bộ>/<Mã>/`, tên sai bị từ chối kèm lý do). File trùng tên đã có trên kho **không bị ghi đè**: đổi tên rồi tải lại. Luôn tải qua app (để được kiểm tên), không kéo thả thẳng trên web Drive.
- Khung **Sẵn sàng?** kiểm trên kho: đã đăng nhập, có quyền sửa địa bàn, số file trên kho, khóa OCR.
- **Đang chạy**: khung tiến độ có dải pha của bộ chạy kho `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (✓ xong, ● đang làm, ○ chưa); tiêu đề khung ghi việc đang làm: *kéo đầu vào từ kho về máy*, rồi tiến độ của chính bước (Bước 4: i/N hồ sơ), *đẩy kết quả lên kho*, *kiểm kết quả trên kho*, sau cùng *ghi trạng thái phiên, dọn vùng tạm*. Còn ở **Đẩy lên** hay **Kiểm** là kết quả chưa lên kho hết: đừng tắt máy, đừng ngắt mạng (lỡ rồi thì bấm **⬆ Đẩy tiếp lên kho** ở thanh bên).
- **Chạy xong**: khung kết quả có **Mở trên Drive** và **⬇ Tải về** — bấm là app đọc kết quả thẳng từ kho rồi trình duyệt lưu về máy, khỏi mở Drive: Bước 1 bảng phân loại, Bước 2 sổ theo dõi, Bước 4 bảng rà soát (Google Sheet tải thành `.xlsx` — bản chụp lúc tải, sửa thì vẫn sửa trên app hoặc Google Sheet); Bước 3 cả thư mục đơn Word `bieu_mau/` (kèm `LY_DO_CHUA_TAO_<phiên>.xlsx`), Bước 5 thư mục báo cáo `bao_cao/` — nén thành `<phiên>_bieu_mau.zip` / `<phiên>_bao_cao.zip`, không gồm đơn cũ `_cu_<giờ>/` và bản xem `_xem` của báo cáo. Thư mục nhiều đơn thì chờ một lúc (nút có biểu tượng quay). Các dòng kết quả dưới khung (thư mục đơn, số đơn / số dòng…) ghi đường dẫn trên kho — thư mục tạm trên máy đã xóa sau khi đẩy lên. Log của lần chạy nằm trên máy này: **⬇ Tải .log** trong khối Log.

**Nhiều máy cùng OCR một phiên (Bước 4):**
1. Một máy chọn chế độ **Tiếp nhận cho nhiều máy** (nguồn + mã phiên mới) → **▶ Chạy**: đưa PDF lên kho, dựng bảng rà soát chưa có dòng — không OCR.
2. **Mọi máy** (kể cả máy vừa tiếp nhận) chọn **Tham gia OCR phiên đang chạy**, chọn phiên → **▶ Chạy**. Mỗi máy tự nhận hồ sơ chưa ai làm; hồ sơ nào xong thì dòng của nó vào bảng rà soát ngay — người rà soát bắt đầu được luôn.
3. **Bảng điều phối** bên dưới tự làm mới 5 giây: từng hồ sơ ✓ xong / ● đang làm / ○ chưa, máy nào làm, lúc nào.
4. Máy xong cuối **tự tổng hợp** phiên. Cần làm tay (một máy treo không quay lại): chế độ **Tổng hợp phiên nhiều máy**; tích *Tổng hợp cả khi còn hồ sơ chưa OCR* nếu chấp nhận thiếu.
5. Máy treo hoặc tắt giữa chừng: sau 10 phút khóa hồ sơ hết hạn, máy khác tự nhận lại hồ sơ đó.

Chế độ **OCR mới (một máy)** vẫn chạy như trước.

**Chấm điểm OCR** (Bước 4, chế độ *Chấm điểm theo bộ chuẩn*): bộ chuẩn là `chuan/bo_chuan.json` dùng chung trên kho — quản trị đưa lên, người làm chỉ xem; *Sẵn sàng?* báo kho đã có chưa. App kéo bộ chuẩn và dữ liệu máy đọc của phiên (không kéo ảnh trang) về bản tạm, chấm, đẩy `danh_gia/<mã phiên>.md` lên kho (**Mở trên Drive**). Tạo bộ chuẩn không làm được ở chế độ kho — nhờ quản trị.

**Báo cáo ngày trên kho:** file `BAO_CAO_HANG_NGAY.xlsx` nằm trong `<địa bàn>/bao_cao_ngay/` trên kho (tải mẫu lên ở trang Báo cáo ngày), kèm Google Sheet `BAO_CAO_HANG_NGAY_xem` để xem trên web (**Bản xem (Sheet)**); mỗi lần cập nhật thay nội dung file tại chỗ (giữ lịch sử phiên bản). Máy quản trị đặt lịch `python -X utf8 scripts/bao_cao_ngay.py --cai-lich --vai kho` (2 giờ/lần, mọi địa bàn đã có file). Hai máy không cập nhật cùng lúc: *Đang có người giữ "…:bao_cao_ngay"* → chờ rồi bấm lại.

**Rà soát OCR, Sổ theo dõi, Bản đồ:**
- Bảng rà soát, sổ theo dõi và bảng cập nhật thửa là **Google Sheet dùng chung**: sửa trên app hoặc mở thẳng Google Sheet trên trình duyệt đều được, nhiều người cùng lúc. Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → bấm Làm mới, xem lại rồi lưu. Ai sửa gì, lúc nào: tab `_NHAT_KY` và lịch sử phiên bản của Google Sheet.
- Trên Google Sheet: không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc); cột của máy có cảnh báo khi sửa.
- Trang **Bản đồ**: bộ bản đồ, tờ và kết quả Bước 1 đọc từ kho; ô cập nhật thửa ghi vào bảng chung. Khối **File bản đồ (.dgn) trên kho**: thêm bộ, đổi tên / màu, chọn bộ chính như chế độ máy (lưu chung trên kho, mọi máy thấy). Chọn file .dgn là tải lên kho và **đọc ngay trên máy này** — máy phải có MicroStation V8i: app kéo file về vùng tạm, MicroStation đọc, tờ đẩy lên kho rồi xóa vùng tạm (dòng dưới thanh tiến độ cho biết đang kéo / đẩy / kiểm). Cùng tên file thì thay file cũ trên kho và đọc lại. Mỗi bộ một lúc chỉ một máy đọc: máy khác đang đọc thì app báo *Đang có người giữ "…:ban_do_<bộ>"* — chờ xong. **Hủy** dừng đọc; các tờ đã đọc xong vẫn được đẩy lên kho. Bảng file cho biết file nào chưa đọc, cần đọc lại (bản trên kho khác bản đã đọc) hay lỗi; tờ đưa lên kho trước khi có thông tin nguồn hiện là *không rõ nguồn* — đọc lại file .dgn của tờ là hết. Xóa bộ hay file .dgn trên kho: nhờ quản trị (trên Drive).

**Quy tắc hằng ngày:**
- Đầu ngày nhìn thanh bên: đúng Gmail của mình, không có cảnh báo dung lượng hay việc nền.
- **Không đổi tên, di chuyển, xóa file / thư mục trên web Drive** — app nhận file theo thuộc tính riêng của nó; muốn làm lại kết quả OCR dùng *Ép chạy lại* ở Bước 4.
- Không chia sẻ thư mục kho cho ai; thêm hay bớt người là việc của quản trị.
- Mất máy: vào tài khoản Google của bạn → **Bảo mật → Ứng dụng bên thứ ba có quyền truy cập** → gỡ quyền của ứng dụng, rồi báo quản trị.

## 3. Thư mục — đặt gì ở đâu

Mọi dữ liệu nằm theo **địa bàn** (chọn ở thanh bên giao diện; tên thư mục không dấu, ví dụ `data/bac_ninh/viet_yen/`) và theo **phiên**
(một mã phiên dùng chung các bước của một luồng: Bước 1–3 cho luồng Excel — mỗi tổ dân phố một phiên, Bước 4–5 cho luồng hồ sơ quét — mỗi bộ hồ sơ quét một phiên; trước 24/10/2026 gọi là *đợt* — thư mục vẫn tên `dot/`, phiên cũ dùng tiếp bình thường). Trong bảng, `data/<địa bàn>` là thư mục địa bàn đang chọn.

| Thư mục | Bạn đặt vào | Máy tạo ra |
|---|---|---|
| `data/<địa bàn>/dau_vao/excel/` | Excel gốc của tổ (giữ nguyên tên) | — |
| `data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/` | PDF quét hoặc ZIP, tên `<Số GCN>-GCN.pdf`, `<Số GCN>-GT.pdf`, mỗi bộ hồ sơ một thư mục con | Bước 0 và Bước 4 gom mỗi hồ sơ vào thư mục `<Số GCN>/` |
| `data/<địa bàn>/dau_vao/ban_do/` | File `.dgn` từng tờ bản đồ địa chính (hoặc tải lên từ trang Bản đồ) | Trang Bản đồ xuất ra `data/<địa bàn>/ban_do/<tờ>.json` |
| `data/<địa bàn>/dau_vao/bieu_mau_da_ky/` | Đơn đã ký (tự lưu, đặt tên theo tờ-thửa) | — |
| `data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx` | **nhập tay cột vàng** | Sổ theo dõi (Bước 2), sao lưu ở `sao_luu/` |
| `data/<địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx` | **File mẫu BÁO CÁO HẰNG NGÀY của phường** (tải lên lần đầu ở trang Báo cáo ngày); nhập tay *Tổng số hồ sơ* (ô B4) và cột *Không sử dụng* | Trang Báo cáo ngày / lịch 2 giờ điền dòng hôm nay cho từng tổ; `bao_cao_ngay.json` tóm tắt lần cập nhật |
| `data/<địa bàn>/dot/<mã phiên>/phan_loai/` | — | Kết quả phân loại (Bước 1) |
| `data/<địa bàn>/dot/<mã phiên>/bieu_mau/` | — | Đơn Word + lý do chưa tạo (Bước 3) |
| `data/<địa bàn>/dot/<mã phiên>/ho_so/<Mã>/` | — | Bản sao PDF, ảnh từng trang, dữ liệu máy đọc của hồ sơ (Bước 4) |
| `data/<địa bàn>/dot/<mã phiên>/ra_soat.xlsx` | **sửa ở trang Rà soát OCR** (hoặc Excel) | Bảng rà soát (Bước 4) |
| `data/<địa bàn>/dot/<mã phiên>/bao_cao/` | — | Báo cáo Excel (Bước 5), mỗi lần xuất một file `BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx`; kết quả kiểm công thức ở `log/<tên báo cáo>_kiem.json` |
| `data/templates/`, `data/chuan/` | — (mẫu Word/Excel, bảng tra, bộ chuẩn chấm; dùng chung, không sửa) | — |
| `data/_he_thong/` | — | Log giao diện, báo cáo tình trạng |

Chỉ `dau_vao/` là của bạn; mọi thứ khác máy tạo lại được. Thêm địa bàn mới bằng nút **＋** cạnh ô Địa bàn ở thanh bên (tự tạo đủ thư mục `dau_vao/`).

Ở **chế độ kho** (mục 2c) cây thư mục y hệt nhưng nằm trên Google Drive (thay `data/` bằng kho); đưa file vào `dau_vao/` bằng khung tải lên trên trang Chạy bước, địa bàn mới do quản trị tạo. Các bảng (sổ theo dõi, bảng rà soát, kết quả phân loại, bảng cập nhật thửa) là Google Sheet.

## 4. Luồng Excel đất đai

Trên giao diện: trang **Chạy bước Excel** (mục 2b), thanh bước `0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word`; dưới đây là lệnh tương đương.

### Bước 0 — Kiểm tra (luồng Excel)
Đặt Excel vào `data/<địa bàn>/dau_vao/excel/`. Trên giao diện bấm *0 · Kiểm tra*, chọn *File TDP mới* (bắt buộc; *File TDP cũ để gộp* và *Tổng hợp thửa đã xử lý* nếu tổ có) rồi **▶ Chạy**. Dòng lệnh:

```bash
python -X utf8 scripts/0_kiem_tra.py --luong excel --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên>
```

Kiểm LibreOffice (chỉ cần để đọc `.xls`), Excel mở được và đủ cột bắt buộc, mã phiên chưa có kết quả Bước 1 hoặc Bước 3, sổ theo dõi của địa bàn đã có chưa. **Không cần khóa OCR** — luồng này không OCR. Dòng `✗` phải sửa trước khi chạy Bước 1 (thiếu file TDP mới → `--moi: bắt buộc cho luồng Excel`; mã phiên đã có kết quả → chọn mã khác); `⚠` là cảnh báo (thiếu LibreOffice chỉ ảnh hưởng file `.xls`).

### Bước 1 — Phân loại thửa (Bước 1)
Cùng bộ file và mã phiên đã kiểm ở Bước 0, chạy (thay tên file và mã phiên của bạn; `--cu`, `--da-xu-ly` bỏ được nếu tổ không có):

```bash
python -X utf8 scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>"
```

Kết quả `PHAN_LOAI_DAT.xlsx`: sheet `TỔNG HỢP` là toàn bộ thửa còn phải làm; `Đất ở / NN – Có chủ / Chưa có chủ` chia theo nhóm; `Đất UBND` tách riêng; `Cần rà soát` là thửa thiếu khóa hoặc mã đất ghép (ví dụ `ODT+CLN`) cần xem tay. Số in ra là số thửa, không tính 2 dòng tiêu đề.

Quy tắc: thửa trùng giữa hai file lấy theo file `--moi`; thửa "Đã thu hồi" và thửa đã có trong tổng hợp đã xử lý (so theo *tờ/thửa bản đồ địa chính*) bị loại; "có chủ" và "UBND" xét theo cột **Tên chủ** (tổ ghi) trước, trống thì theo **Thông tin chủ** (BĐĐC).

### Bước 2 — Sổ theo dõi (Bước 2)

```bash
python -X utf8 scripts/2_gcn_tracker.py --input "data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx"
```

Mở `THEO_DOI_GCN.xlsx`, sheet `THEO DÕI`: cột **xanh** (A–M, có cột TDP) là dữ liệu từ Bước 1, không sửa; cột **vàng** (N–AI) nhập kết quả điều tra: chủ sử dụng xác minh, số CCCD, ngày sinh, địa chỉ thường trú, đồng sử dụng, tình trạng cấp GCN, tình trạng giấy, đã thu CCCD/GCN… (có dropdown). Cột `Kiểm tra` tự cảnh báo khi nhập thiếu nhất quán. Sheet `HƯỚNG DẪN` giải thích từng cột.

Chạy lại Bước 2 bất cứ lúc nào: phần đã nhập được giữ, thửa mới được thêm, thay đổi nguồn ghi vào sheet `Xung đột nguồn`; bản cũ tự sao lưu ở `data/<địa bàn>/theo_doi/sao_luu/`.

Thay cho Excel, có thể nhập ngay trên trang **Sổ theo dõi** của giao diện web (mục 2b): lọc thửa, chọn giá trị dropdown trong bảng, bấm "Lưu vào sổ theo dõi". Không mở cùng lúc file này trong Excel.

### Bước 3 — In đơn đăng ký (Bước 3)

```bash
python -X utf8 scripts/3_generate_forms.py --dot <mã phiên>
```

Chỉ tạo đơn cho dòng: Xác minh chủ = *Đã xác minh*, Tình trạng cấp GCN = *Chưa cấp*, Đồng sử dụng = *Không*, đủ chủ/CCCD/địa chỉ/tờ/thửa/diện tích; đất ở phải có mã `ONT` hoặc `ODT`. Đơn ra ở `data/<địa bàn>/dot/<mã phiên>/bieu_mau/…`; thửa chưa tạo và lý do ở `LY_DO_CHUA_TAO_<mã phiên>.xlsx`. Chạy lại Bước 3 thì đơn của thửa không còn đủ điều kiện (bỏ xác minh, đổi tên chủ…) được dời sang `bieu_mau/_cu_<giờ chạy>/`, không xóa: thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại, đừng in đơn trong `_cu_…`. Đơn ký xong lưu vào `data/<địa bàn>/dau_vao/bieu_mau_da_ky/`.

### Báo cáo ngày cho phường (sau Bước 1, cập nhật thường xuyên)

Trang **Báo cáo ngày** (hoặc `python -X utf8 scripts/bao_cao_ngay.py`) điền số liệu **hôm nay** của từng tổ dân phố vào file mẫu **BÁO CÁO HẰNG NGÀY** của phường, giữ nguyên công thức và định dạng của mẫu:
- Lần đầu: tải file mẫu (`.xlsx`, mỗi tổ dân phố một sheet + sheet BÁO CÁO TỔNG) lên ở trang Báo cáo ngày (hoặc `--mau <file>`). File làm việc nằm ở `data/<địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx`; tải về bằng **⬇ Tải file báo cáo**.
- Mỗi lần **▶ Cập nhật hôm nay** ghi một dòng ngày hôm nay ở sheet của từng tổ: **đã thu thập** = số thửa trong kết quả Bước 1 mới nhất của tổ; **cần quy chủ** = thửa chưa có chủ (như tab Cần quy chủ của trang Bản đồ); **đã quy chủ** = thửa đã ghi *Chủ sử dụng xác minh* ở bảng cập nhật thửa (trang Bản đồ). Số ghi vào là phần tăng so với các ngày trước (cột lũy kế F–J của mẫu tự cộng); bấm nhiều lần trong ngày chỉ ghi đè dòng hôm nay; ngày chưa có trong mẫu được thêm vào cuối. **Tổng số hồ sơ** (ô B4) và cột **Không sử dụng** vẫn nhập tay; tổ chưa chạy Bước 1 giữ nguyên sheet.
- Tên sheet trong mẫu phải là tên tổ dân phố (có hay không có chữ "TDP" đều được) đúng như tên tổ đã gắn cho phiên Bước 1.
- Lịch tự chạy: máy quản trị gõ `python -X utf8 scripts/bao_cao_ngay.py --cai-lich` (2 giờ/lần; `--gio N` đổi; `--go-lich` gỡ) — chạy dưới tài khoản Windows đang đăng nhập, máy tắt / ngủ thì không chạy. Chế độ kho thêm `--vai kho`.
- Máy có LibreOffice thì công thức được tính thử trên bản sao để bắt lỗi; không có thì Excel tự tính khi mở file (chỉ cảnh báo). Lần cập nhật gần nhất (dòng, số tăng, lũy kế, cảnh báo) hiện ngay trên trang.

## 5. Luồng hồ sơ quét

Trên giao diện: trang **Chạy bước OCR** (mục 2b), thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`; dưới đây là lệnh tương đương.

### Bước 0 — Kiểm tra (luồng hồ sơ quét)
Đặt PDF/ZIP vào `data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/` (tên file theo README của thư mục đó). Kiểm tra trước, đồng thời gom mỗi hồ sơ vào một thư mục riêng (`--sap-xep`; trên giao diện là ô *Hồ sơ quét định OCR* và ô tích *Sắp xếp mỗi hồ sơ vào một thư mục riêng* ở Bước 0 của trang Chạy bước OCR):

```bash
python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/" --sap-xep --dot <mã phiên>
```

Bước 0 của luồng này kiểm khóa OCR (thiếu → `✗`, Bước 4 không chạy được), LibreOffice, tên file PDF, hồ sơ đủ GCN + GT, tổng số trang và ước thời gian OCR, mã phiên chưa có kết quả OCR (đã có → `✗` kèm gợi ý tích *Ép chạy lại* ở Bước 4 hoặc chọn mã khác). Thiếu `--incoming` → `✗ --incoming: bắt buộc cho luồng hồ sơ quét`. Log mục `[3a]` in từng file đã chuyển (`CV 318011-GCN.pdf → CV 318011/`); file tên sai để nguyên chỗ cũ kèm cảnh báo.

### Bước 4 — OCR hồ sơ (Bước 4)

Chạy OCR (mã phiên phải mới, hoặc tích *Ép chạy lại* để dọn kết quả cũ của phiên sang `dot/<mã phiên>/_cu_<thời gian>/`; `--workers` = số hồ sơ xử lý song song, giao diện mặc định bằng số nhân CPU; mỗi file lại gửi 4 trang cùng lúc; dịch vụ báo 429 thì giảm):

```bash
python -X utf8 scripts/4_ocr_processor.py --source "data/<địa bàn>/dau_vao/ho_so_quet/" --dot <mã phiên> --engine llm --workers 4
```

Dòng đầu phải in "OCR bằng LLM: combo-9router (bat-lin …)"; nếu in "không có khóa" thì khóa chưa được PowerShell nhận (mở lại cửa sổ hoặc đặt `$env:NINE_ROUTER_API_KEY="…"` ngay trong cửa sổ). Cả phiên ~3 800 trang mất khoảng 2–3 giờ; `tong_ket.json` cho biết số trang đọc được và số trang "chưa OCR". Muốn thử trước, sao chép vài hồ sơ ra một thư mục riêng và trỏ `--source` vào đó.

**Chấm điểm theo bộ chuẩn** (chế độ thứ ba của Bước 4): so kết quả OCR của một phiên với **bộ chuẩn** — giá trị đúng, đã kiểm, của các hồ sơ mẫu — để biết trường nào tốt lên hay xấu đi sau khi đổi model hay quy tắc đọc. Chọn *Phiên cần chấm* → **▶ Chạy**; kết quả ở `dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, các dòng sai lệch), bảng điểm cũng ở cuối log. Chưa có bộ chuẩn `data/chuan/bo_chuan.json` thì app báo lỗi và nút Chạy khóa: lập bộ chuẩn từ bảng rà soát đã kiểm bằng dòng lệnh (dưới). Chế độ kho: mục 2c. Lệnh tương đương:

```bash
python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"
python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>
python -X utf8 scripts/chay_tren_kho.py --buoc danh_gia --dot <mã phiên> -- danh_gia_ocr.py --dot <mã phiên>
```

Dòng thứ ba là chấm ở chế độ kho (bộ chuẩn `chuan/bo_chuan.json` trên kho); tạo bộ chuẩn (dòng đầu) chỉ chạy ở chế độ máy.

### Bước 5 — Rà soát (bắt buộc)
Mở `data/<địa bàn>/dot/<mã phiên>/ra_soat.xlsx`, sheet `Rà soát`, cùng ảnh trang trong `ho_so/<Mã>/` (`<file>_p<trang>.png`) — hoặc dùng trang Rà soát OCR. Mỗi dòng là một cặp người–thửa:

- **Màu cả hàng** cho biết nhìn vào đâu trước: **đỏ** = thiếu hoặc không quét được GCN/GT (hồ sơ thiếu file, trang chưa OCR xong, người không có thẻ, không đọc ra thông tin nào); **xanh lục** = GCN và thẻ không khớp nhau (tên, số giấy tờ) hoặc có chuyển nhượng / thừa kế / tặng cho — xác minh chủ hiện tại; **vàng nhạt** = quét được nhưng thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc. Không màu = máy không thấy vấn đề, vẫn phải đối chiếu.
- Cột G "Vấn đề tự phát hiện" nói cụ thể cần nhìn gì. Ô **vàng đậm** = trống hoặc đọc mờ.
- Đối chiếu và sửa thẳng vào các cột dữ liệu (C số phát hành, D ngày cấp, E số vào sổ, H họ tên, I CCCD, J ngày sinh, T/U tờ–thửa, Z/AA loại đất–diện tích…). Ngày nhập `dd/mm/yyyy`; CCCD nhập dạng chữ, đủ 12 số.
- Cột X "Địa chỉ thửa đất" máy đã chuyển sang **2 cấp** (`<thôn/xứ đồng>, <TDP sau sáp nhập>, <Phường>, TP. Bắc Ninh`) theo hai bảng tra trong `data/templates/reference/`; mã xã (cột B của báo cáo) lấy theo phường đó. Nếu máy không nhận ra tổ dân phố/xã (ghi chú ở cột G), hãy điền tay đúng dạng 2 cấp. GCN mẫu 2003 không có dòng địa chỉ thửa: máy ghép dòng thôn in rời với "Tại: <thị trấn/xã>" (ghi chú "suy ra từ dòng thôn", hàng vàng) — đối chiếu ảnh rồi mới đặt Đã kiểm. Cột V/W (tờ/thửa bản đồ địa chính) máy tính từ T/U (tờ < 55 thì cộng 100); sửa tay nếu khác.
- Bộ loại đất – diện tích (Z/AA, AE/AF) phải cùng có hoặc cùng trống; chỉ có một bên thì báo cáo xếp vào "Xem lại thông tin".
- Đặt cột C "Trạng thái rà soát" = **Đã kiểm** (hoặc **Loại bỏ** với dòng trùng người/thẻ rác), ghi "Ghi chú người kiểm". Người/thửa máy không ra thì thêm dòng mới (ID trống, điền Mã hồ sơ, Đã kiểm).
- Không sửa cột xanh (A, B, E–J). Lưu và **đóng Excel** trước khi chạy bước 6.

Mẹo: lọc cột E "Phân loại" = *Đủ C, D, I, J* để kiểm nhanh các dòng đủ, rồi tập trung vào các dòng "Thiếu…".

Cách tiện hơn: trang **Rà soát OCR** của giao diện web (mục 2b) hiện từng dòng cạnh khung ảnh (lăn chuột phóng, kéo, ◀ ▶ đổi trang, toàn màn hình) — sửa ô và bấm Lưu; trạng thái và ghi chú ghi thẳng vào cùng file `ra_soat.xlsx`, nên bước 6 chạy như thường. Đừng mở file trong Excel khi đang sửa trên web.

### Bước 6 — Xuất báo cáo (Bước 5)
Trên giao diện: trang **Chạy bước OCR**, *5 · Báo cáo*. Dòng lệnh:

```bash
python -X utf8 scripts/5_export_ocr_report.py --dot <mã phiên>
```

Dòng đạt chuẩn = đã đặt Đã kiểm **và** đủ C/D/I/J. Mặc định (giao diện: chế độ "Chỉ xuất khi mọi dòng đạt chuẩn") script dừng nếu còn dòng chưa đạt; thêm `--tach-chua-dat` (giao diện: chế độ "Xuất dòng đạt chuẩn") thì dòng đạt chuẩn vào báo cáo, dòng chưa đạt sang sheet `Chưa đạt chuẩn` kèm lý do — rà soát xong chạy lại Bước 5 để đưa vào. Kết quả `data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` (mỗi lần xuất một file mới, không đè file cũ) giữ nguyên mẫu, dòng thiếu C/D/I/J tô vàng, sheet `DoiChieu` ghi mọi ô người kiểm đã sửa (cũ → mới) và ghi chú. Dòng cuối màn hình phải là **"BÁO CÁO ĐẠT KIỂM CÔNG THỨC"**; nếu "CHƯA ĐẠT" thì đọc lý do, không bàn giao.

Sau khi bàn giao: cập nhật kết quả xác minh vào sổ theo dõi (bước 2) bằng tay, ghi nguồn.

## 6. Khi gặp lỗi

| Màn hình báo | Làm gì |
|---|---|
| `Chưa có file báo cáo ngày` (trang Báo cáo ngày) | Tải file mẫu BÁO CÁO HẰNG NGÀY của phường lên ở ngay trang đó (ô tải file), rồi bấm Cập nhật |
| `Đang có người giữ "…:bao_cao_ngay"` (Báo cáo ngày, chế độ kho) | Máy khác hoặc lịch 2 giờ đang cập nhật: chờ một lúc rồi bấm lại (khóa tự hết sau 10 phút) |
| `không có dòng ngày … dù có dòng ngày sau đó` (Báo cáo ngày) | Sheet của tổ bị xóa dòng ngày: thêm lại dòng đúng ngày ở cột A (giữa các ngày) rồi bấm lại |
| `không ghi được file báo cáo — đang mở trong Excel?` (Báo cáo ngày) | Đóng file `BAO_CAO_HANG_NGAY.xlsx` rồi bấm lại |
| `… đã bị chuyển thành Google Sheet` (Báo cáo ngày, chế độ kho) | Có người mở file trên Drive bằng Google Sheets và lưu đè: tải lại file mẫu `.xlsx` ở trang Báo cáo ngày (xem trên web thì mở *Bản xem (Sheet)*) |
| `Không tính thử công thức: máy không có LibreOffice` (Báo cáo ngày) | Chỉ cảnh báo: file đã ghi, Excel tự tính khi mở |
| `thiếu cột bắt buộc` (Bước 0 hoặc Bước 1) | Tên cột trong file khác chuẩn. Dòng tiêu đề phía trên, tên cột xuống dòng hay thừa khoảng trắng thì máy vẫn tự nhận; còn lại so phần `cột đọc được: […]` trong log Bước 0 với danh sách cột trong `data/<địa bàn>/dau_vao/excel/README.md`, sửa tên cột trong Excel rồi chạy lại |
| `Đã có kết quả OCR cho phiên …` (Bước 4; Bước 0 của trang Chạy bước OCR cũng báo ✗ với mã phiên này) | Phiên này đã OCR: tích **Ép chạy lại** để chuyển kết quả OCR cũ (kể cả bảng rà soát đã kiểm và sao lưu) vào `dot/<mã phiên>/_cu_<thời gian>/` rồi chạy lại — không xóa gì, xóa tay khi chắc không cần (kết quả Bước 1, Bước 3 giữ nguyên); hoặc đặt mã phiên khác |
| `Không suy được tên tổ dân phố` (Bước 1) | Chọn hoặc gõ tên tổ dân phố ở ô *Tổ dân phố của phiên* (dòng lệnh: thêm `--tdp "<tên>"`) |
| Bước 0 báo `--moi: bắt buộc cho luồng Excel` | Chưa chọn *File TDP mới* ở Bước 0 trang Chạy bước Excel (dòng lệnh: thiếu `--moi`); chọn file rồi chạy lại |
| Bước 0 báo `--incoming: bắt buộc cho luồng hồ sơ quét` | Chưa chọn *Hồ sơ quét định OCR* ở Bước 0 trang Chạy bước OCR (dòng lệnh: thiếu `--incoming`); chọn thư mục bộ hoặc ZIP rồi chạy lại |
| `Còn N dòng chưa đạt chuẩn` (Bước 5) | Rà soát nốt trong `ra_soat.xlsx` (đặt Đã kiểm, điền đủ C/D/I/J), hoặc xuất ở chế độ tách để dòng đó sang sheet `Chưa đạt chuẩn` |
| `Permission denied` | File đang mở trong Excel; đóng rồi chạy lại |
| Bước 0 / Bước 1 đứng mãi ở `Đọc file nguồn` | Nhìn dòng cuối log: `đang đọc…` là đang nạp file Excel (file có rất nhiều ô chỉ kẻ khung nạp lâu hơn); `LibreOffice đang chuyển …` là file `.xls`/`.ods` hoặc công thức chưa có giá trị, máy chờ tối đa 5 phút rồi báo ✗ "LibreOffice không trả lời". Khi đó mở Task Manager kết thúc `soffice.exe` còn treo rồi chạy lại; cách nhanh nhất là mở file bằng Excel, **Lưu dưới dạng .xlsx** rồi chạy lại |
| `không có khóa` / "Chưa có khóa OCR" (Bước 0 hoặc Bước 4 ở trang Chạy bước OCR) | Xem mục 2.3: đặt khóa vào `.secrets\khoa_api.env` rồi mở lại giao diện / PowerShell. Luồng Excel không cần khóa — Bước 0 của trang Chạy bước Excel không kiểm khóa |
| Tên file bị "bỏ qua" | Đổi tên đúng `<Số GCN>-GCN.pdf` / `-GT.pdf`, chạy Bước 0 ở trang Chạy bước OCR (ô Sắp xếp) rồi chạy phiên bổ sung |
| Bước 0 (trang Chạy bước OCR) báo "file nằm trong thư mục hồ sơ khác mã" | Một PDF bị bỏ nhầm vào thư mục của hồ sơ khác; kéo về đúng thư mục `<Số GCN>/` (Bước 4 vẫn ghép theo tên file nên không sai dữ liệu) |
| Muốn biết OCR tốt lên hay xấu đi sau khi đổi model/quy tắc | Lập bộ chuẩn từ bảng rà soát đã kiểm: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"`, rồi chấm phiên mới ở trang Chạy bước OCR, Bước 4 chế độ *Chấm điểm theo bộ chuẩn* (mục 5; dòng lệnh: `python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>`) → xem `data/<địa bàn>/dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, dòng sai lệch). |
| Chấm điểm báo `Chưa có bộ chuẩn data/chuan/bo_chuan.json` | Lập bộ chuẩn từ bảng rà soát đã kiểm: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"` rồi chấm lại |
| Chế độ kho: chấm điểm báo `Chưa thấy bộ chuẩn chuan/bo_chuan.json trên kho` | Kho chưa có bộ chuẩn hoặc Gmail của bạn chưa được chia sẻ thư mục `chuan/`: nhờ quản trị |
| Ảnh trong màn Rà soát bị xoay ngang | Bước 4 đã tự dò (hỏi model bằng ảnh nhỏ) và xoay khi OCR; ô "Xoay" mặc định theo góc đó, đổi tay nếu chưa đúng. |
| Dòng rà soát ghi "Chưa OCR xong" / log có `✗ … chưa OCR` | Một trang LLM không đọc được (hết giờ chờ 75 s dù đã thử lại với ảnh nhỏ, hoặc lỗi nhà cung cấp); Tesseract đang tắt nên không có dự phòng. Chạy lại riêng hồ sơ đó (chép 2 file PDF vào thư mục riêng, Bước 4 với mã phiên mới) rồi rà soát. |
| Ô D hoặc E tô vàng kèm ghi chú "hai lượt đọc khác nhau" | Ngày ký / số vào sổ viết tay: lượt đọc cả trang và lượt đọc lại dòng viết tay cho hai giá trị khác nhau; bảng đang ghi giá trị của lượt đọc lại — mở ảnh, chọn đúng. |
| Muốn dùng Tesseract trở lại | Đặt `TESSERACT_ENABLED = True` trong `scripts/config.py` (và `ROTATE_DETECT = 'tesseract'` nếu muốn dò hướng bằng Tesseract). |
| Log Bước 4 có dòng đỏ `✗ HẾT HẠN MỨC 9router` | Combo `bat-lin` hết hạn mức; các trang nêu tên ghi "Chưa OCR xong" (hàng đỏ trong bảng rà soát). Mở dashboard 9router → Quota Tracker, đợi mở lại hoặc thêm model vào combo, rồi OCR lại các hồ sơ đó với mã phiên mới. |
| Sửa quy tắc đọc mà không muốn OCR lại (lập trình viên) | `python -X utf8 scripts/4_ocr_processor.py --dot <mã phiên> --phan-tich-lai` (chỉ chạy bằng dòng lệnh, không có trên giao diện) |
| Giao diện báo `Chua cai streamlit` | `pip install -r requirements.txt` rồi mở lại `chay_giao_dien.bat` |
| Giao diện báo "Đang chạy: …" hoặc "Đang chạy … — xem/dừng ở trang Chạy bước OCR/Excel" | Cả ứng dụng chỉ chạy một việc một lúc, kể cả việc của luồng kia; chờ xong, hoặc sang trang Chạy bước của luồng đó bấm Dừng rồi xác nhận |
| Giao diện báo "file đã bị sửa ngoài" / "đang mở trong Excel" | Đóng Excel, bấm "Làm mới từ file", sửa lại rồi Lưu |
| Đóng cửa sổ đen của giao diện khi đang chạy OCR | Việc bị dừng; chạy lại với mã phiên mới |
| Trang Bản đồ: tờ báo `Bản vẽ không có đoạn nào làm ranh thửa được…` (bảng file .dgn ghi *Lỗi*) | File .dgn trống, chỉ có lưới km / khung tờ, hoặc chọn nhầm file không phải bản đồ địa chính. Mở file trong MicroStation kiểm tra, tải đúng file (cùng tên thì thay file cũ) rồi đọc lại |
| Chế độ kho: "Máy này chưa đăng nhập Gmail của bạn", mọi trang chỉ nhắc đăng nhập | Bấm **Đăng nhập Google** ở thanh bên (mục 2c) |
| Chế độ kho: thanh bên báo lỗi kho, nút **Đăng nhập lại** | Đăng nhập hết hạn (7 ngày một lần): bấm Đăng nhập lại |
| "Gmail này chưa được chia sẻ địa bàn …" / "Chỉ có quyền xem địa bàn …" | Nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa |
| `Đang có người giữ "…": <máy> — chờ họ xong hoặc khóa hết hạn` | Máy khác đang chạy cùng việc: chờ xong. Máy đó đã dừng / treo thì bấm **Giải phóng khóa của máy này** trên máy đó, hoặc chờ 10 phút |
| Tải lên báo "đã có file cùng tên trên kho" | Kho không ghi đè: đổi tên file rồi tải lại |
| Chế độ kho: dưới nút **⬇ Tải về** hiện chữ đỏ "Failed to generate file for download" | App không đọc được kết quả từ kho (mất mạng, đăng nhập hết hạn — xem thanh bên): bấm **↻ Đọc lại kho** rồi bấm Tải về lại, hoặc bấm **Mở trên Drive** để tải trên trình duyệt |
| "Kho đã dùng …%" / "Kho gần đầy" | Báo quản trị (nâng gói lưu trữ hoặc dọn) |
| "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" | Mất mạng giữa chừng: có mạng lại thì bấm **⬆ Đẩy tiếp lên kho** |
| Lưu bảng báo "đã được sửa ở trình duyệt" | Người khác vừa sửa ô đó trên Google Sheet: bấm Làm mới, xem lại rồi lưu |
| "Chưa có phiên nào đã tiếp nhận mà chưa tổng hợp" (chế độ Tham gia) | Một máy chạy **Tiếp nhận cho nhiều máy** trước |
| "Còn N/M hồ sơ chưa OCR xong" (Tổng hợp) | Thêm máy **Tham gia**, hoặc tích *Tổng hợp cả khi còn hồ sơ chưa OCR* |

## 7. Bảo mật

- Mọi thứ trong `data/<địa bàn>/` và `data/chuan/` chứa dữ liệu cá nhân: không sao chép ra ngoài đơn vị, không đưa lên mạng/kho mã nguồn (`.gitignore` đã chặn).
- Với OCR bằng AI, ảnh từng trang được gửi qua 9router tới nhà cung cấp GPT (đã được xác nhận ngày 22/10/2026). Muốn giữ hoàn toàn trong máy phải bật lại Tesseract trong `scripts/config.py` (chất lượng kém hơn nhiều).
- Khóa API chỉ đặt trong biến môi trường hoặc file `.secrets\khoa_api.env` (không đưa lên kho mã); không dán vào chat, tài liệu hay ảnh chụp màn hình. Lộ khóa thì tạo khóa mới trong 9router.
- Script không xóa và không ghi đè dữ liệu; **Ép chạy lại** ở Bước 4 chỉ dọn kết quả cũ sang `_cu_<thời gian>/` (bạn xóa tay khi chắc không cần); việc lưu/xóa hồ sơ theo quy định đơn vị.
- Chế độ kho: dữ liệu cá nhân nằm trên Google Drive của tài khoản kho (đã được phê duyệt ngày 26/10/2026), chỉ người được quản trị chia sẻ địa bàn mới thấy; mỗi người đăng nhập bằng Gmail của mình nên lịch sử Drive / Google Sheet ghi đúng người sửa. Không tự chia sẻ thư mục, không tải dữ liệu từ kho ra nơi khác; máy chỉ giữ bản tạm khi chạy một bước và xóa sau khi đã kiểm trên kho.
