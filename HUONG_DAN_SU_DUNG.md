# Hướng dẫn sử dụng — Bộ công cụ xử lý dữ liệu đất đai và OCR hồ sơ quét (Bá Nin Land Documents)

Tài liệu này dành cho **người vận hành** (cán bộ địa chính / tổ công tác). Phần kỹ thuật chi tiết xem `README.md` và thư mục `docs/`.

## 1. Công cụ làm gì

Hai luồng độc lập:

1. **Luồng Excel đất đai** — từ các bảng Excel của tổ dân phố → lọc, phân loại thửa → sổ theo dõi xác minh chủ/GCN → in đơn đăng ký (Word) cho thửa đủ điều kiện.
2. **Luồng hồ sơ quét** — từ PDF chụp GCN và CCCD → OCR → bảng rà soát để người kiểm đối chiếu ảnh → báo cáo thu thập theo mẫu Excel của Văn phòng đăng ký.

Trên giao diện web mỗi luồng là một trang **Chạy bước** riêng — *Chạy bước Excel* (`0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word`) và *Chạy bước OCR* (`0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`) — đều mở đầu bằng bước **Kiểm tra** của luồng đó; luồng Excel không cần khóa OCR. Số bước giữ theo tên script nên khớp với log và tài liệu này.

Máy chỉ **hỗ trợ đọc**; mọi giá trị đưa vào báo cáo đều phải qua người rà soát theo ảnh.

## 2. Chuẩn bị một lần

Máy được phát **bản đóng gói** (file `BaNin_<ngày>_<mã>.zip`, không kèm mã nguồn): chỉ cần cài LibreOffice rồi giải nén vào `C:\` — xem câu *Cài app lên máy mới thế nào?* ở mục 8; bỏ qua bước 1 dưới đây, các lệnh `python …` thay bằng `python\python.exe …` chạy trong `C:\BaNin`. Máy có mã nguồn thì làm đủ:

1. Cài Python 3.11+ và thư viện: mở PowerShell tại thư mục dự án, chạy `pip install -r requirements.txt`.
2. Cài **LibreOffice** (xem `docs/cai-dat.md`) để tính lại công thức báo cáo và đọc .xls. Tesseract không cần nữa (đang tắt).
3. OCR bằng AI (mặc định): máy đang chạy **9router** (`http://localhost:20128`). Vào dashboard → *API Keys* → tạo khóa, rồi nhờ người quản trị đặt một lần trên máy: tạo file `.secrets\khoa_api.env` trong thư mục dự án có dòng `NINE_ROUTER_API_KEY=<khóa>` (hoặc `setx NINE_ROUTER_API_KEY "<khóa>"` rồi mở lại PowerShell). Giao diện web không có chỗ nhập khóa. **OCR chỉ chạy ở máy có 9router** (quyết định 28/10/2026): máy không có khóa hoặc 9router không trả lời thì trang Chạy bước OCR báo "Máy này không gọi được model OCR" ở Bước 0 (cảnh báo) và Bước 4 (nút Chạy của chế độ *OCR mới* / *Tham gia* khóa kèm lời giải thích) — máy đó vẫn Tiếp nhận, Tổng hợp, Chỉ tạo lại bảng rà soát và rà soát được; luồng Excel không cần khóa.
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
| **Thanh bên → Địa bàn** | Các trang gom theo luồng: **Luồng Excel đất đai** (Chạy bước Excel, Sổ theo dõi, Bản đồ, Báo cáo ngày), **Luồng hồ sơ quét (OCR)** (Chạy bước OCR, Rà soát OCR), chế độ kho thêm mục **Quản trị** (Quản trị kho; bản đóng gói không có) và mục **Tài liệu** (Hỏi đáp). Thanh bên mặc định thu gọn thành dải biểu tượng trang ở mép trái (tiêu đề mục ẩn, chỉ còn biểu tượng; rê chuột xem tên trang, bấm để chuyển trang); bấm **»** ở góc trên trái để mở ra, **«** để thu lại — trình duyệt nhớ lựa chọn thu/mở lần gần nhất (nếu trước đây để mở thì bấm **«** một lần). Chọn địa bàn đang làm (tỉnh/phường); mọi trang và mọi bước đọc/ghi trong `data/<địa bàn>/`. Nút **＋** cạnh ô mở hộp **Thêm địa bàn**: gõ tỉnh và phường/xã (có dấu; chỉ chữ, số, dấu cách và `. , - ( )`) → **Tạo địa bàn** tạo thư mục mới và chuyển ngay sang địa bàn đó (ô Tổ dân phố về *(cả xã)*; chế độ kho: máy thành viên bấm **Gửi yêu cầu cho quản trị** thay vì tự tạo — mục 2c); từ đó ô Địa bàn — cả dòng **Địa bàn** đầu trang Chạy bước và tiêu đề tab trình duyệt — hiện tên có dấu đã gõ (ví dụ *Bắc Ninh › Cẩm Lý*). Địa bàn tạo từ trước hiện tên thư mục không dấu (`bac_ninh/cam_ly`): gõ tên có dấu của nó trong hộp này, nút thành **Chuyển sang** — bấm là từ đó hiện tên có dấu, không tạo thêm gì. Không đổi được khi đang có việc chạy. Địa bàn **chung cho mọi tab** của giao diện: đổi ở một tab thì tab kia, ở lần bấm kế tiếp, nạp lại theo địa bàn mới, báo *Địa bàn vừa được đổi ở tab khác* và **không** làm thao tác vừa bấm — kiểm đúng địa bàn rồi bấm lại. Dòng cuối thanh bên ghi **Mã nguồn: <mã commit> <ngày>** — bản mã đang chạy; sau khi cập nhật code (git) và khởi động lại, dòng này phải đổi. |
| **Chạy bước Excel** | Trang mặc định, cho luồng Excel đất đai. Trên cùng chọn **Mã phiên đang làm** một lần (chỉ liệt kê phiên của luồng này: đã có Bước 1 hoặc chưa có gì; hoặc đặt mã mới) — một mã dùng chung Bước 1–3, mỗi tổ dân phố một phiên; chạy xong một bước với **＋ Phiên mới…** thì ô tự chuyển sang phiên vừa chạy. Thanh **bước** `0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word` có dấu ✓ đã có kết quả cho phiên này, ● dở dang, ○ chưa chạy (dòng "Đã có:" kể các bước của luồng và TDP của phiên). Bên trái: tham số của bước và nút **▶ Chạy** (kèm lệnh tương đương); bên phải: **Sẵn sàng?** (✅/❌ kiểm trực tiếp trên dữ liệu: Excel trong `dau_vao/excel/`, phiên Bước 1, sổ theo dõi, thửa đủ điều kiện tạo đơn) và mục **Bước này làm gì** (thu gọn sau lần xem đầu, có liên kết sang trang Hỏi đáp). **Bước 0** chỉ có ô *File TDP mới* (bắt buộc; chưa có Excel thì ô ghi *(chưa có file)*), *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* (+ sheet) — rê chuột vào **?** cạnh tên ô để xem khi nào chọn, khi nào để trống: kiểm LibreOffice, Excel đủ cột, mã phiên chưa có kết quả Bước 1/Bước 3 — không cần khóa OCR; chưa chọn file thì nút Chạy vẫn bấm được nhưng có cảnh báo vàng và log báo ✗. **Bước 1** có ô **Tổ dân phố của phiên** (gợi ý từ tên file `TDP <tên>_1.xlsx`, đổi file là gợi ý đổi theo; không suy được thì phải gõ tay — nút Chạy chỉ bật khi đã có; mỗi TDP một phiên) — tên này ghi vào cột `TDP` và là phạm vi lọc ở thanh bên. **Bước 2** chọn ô *Kết quả Bước 1 làm đầu vào* (phiên Bước 1 nào đưa vào sổ theo dõi). Không chọn file cũ / bảng tổng hợp thì có cảnh báo vàng *Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp* / *Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý*. Xong: khung kết quả (đường dẫn, nút **Mở thư mục**, gợi ý bước tiếp: sau Bước 2 → nhập cột vàng ở trang Sổ theo dõi rồi chạy Bước 3; sau Bước 3 → luồng Excel xong, đơn Word trong `bieu_mau/`) hoặc khung lỗi trích các dòng ✗. **Log** nằm trong mục gập (lọc *Chỉ cảnh báo & lỗi*, tải .log); **Lịch sử chạy** liệt kê 20 lần gần nhất (Bước 0 ghi kèm luồng; **⬇ Tải** tải log của lần đó). Cả ứng dụng mỗi lúc chỉ chạy một việc: đang chạy bước của luồng OCR thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước OCR" và nút Chạy khóa. |
| **Chạy bước OCR** | Cùng bố cục, cho luồng hồ sơ quét: **Mã phiên đang làm** chỉ liệt kê phiên OCR (đã có Bước 4 hoặc chưa có gì) — một mã dùng chung Bước 4–5, mỗi bộ hồ sơ quét một phiên. Thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`. **Bước 0** chỉ có ô *Hồ sơ quét định OCR* (bắt buộc) và ô tích *Sắp xếp mỗi hồ sơ vào một thư mục riêng* (mặc định bật): kiểm máy này có gọi được model OCR không (chỉ cảnh báo) / LibreOffice, tên file PDF, hồ sơ đủ GCN + GT, ước thời gian OCR, mã phiên chưa có kết quả OCR; **Sẵn sàng?** đếm PDF/ZIP trong `dau_vao/ho_so_quet/` và báo máy này có gọi được model OCR không. **Bước 4**: chế độ *OCR mới* / *Chỉ tạo lại bảng rà soát* / *Chấm điểm theo bộ chuẩn* (mục 5), ô *Nguồn PDF/ZIP*, ô tích *Tự xếp hồ sơ vào thư mục riêng*, *Hồ sơ xử lý song song* mặc định = số nhân CPU (máy 1 nhân: không có thanh trượt, 1 hồ sơ một lúc) và ước thời gian OCR trước khi chạy, *Ép chạy lại* khi phiên đã có kết quả; máy không gọi được model OCR (OCR chỉ chạy ở máy có 9router) thì nút **▶ Chạy** của *OCR mới* khóa kèm lời giải thích; đang chạy: thanh tiến độ "i/N hồ sơ — còn khoảng…" với nút **⏹ Dừng** (bấm **Xác nhận dừng** mới dừng — cùng nút ở trang Báo cáo ngày, Quản trị kho), log gom theo hồ sơ; một hồ sơ lỗi (dòng `✗ … lỗi khi OCR`) không dừng cả phiên — hồ sơ đó có dòng *Chưa OCR xong*, các hồ sơ khác vẫn có bảng rà soát; xong có liên kết sang Rà soát OCR (không hiện sau chế độ chỉ tạo lại bảng hay chấm điểm). **Bước 5** có hai chế độ xuất (mục 5); xong → bàn giao (trang Hỏi đáp, Hướng dẫn chi tiết mục 7). Đang chạy bước của luồng Excel thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước Excel". |
| **Rà soát OCR** | Hàng trên cùng: chọn phiên, bảng rà soát, **Hồ sơ** (chấm màu nặng nhất, số dòng, đã kiểm x/n) rồi **Dòng người–thửa trong hồ sơ**; nút **?** cạnh **↻ Đọc lại** (đọc lại bảng sau khi sửa bằng Excel) liệt kê cách làm và phím tắt; vấn đề máy phát hiện hiện dạng chip vàng ngay dưới. Mỗi dòng người–thửa hiện cạnh một khung ảnh gồm mọi trang GCN rồi thẻ (nút **GCN** / **GT (thẻ)** trên thanh công cụ nhảy thẳng tới loại giấy đó): bấm vào ảnh rồi lăn chuột để phóng quanh con trỏ, kéo để di, ◀ ▶ hoặc phím ←/→ (PageUp/PageDown) đổi trang, + / − phóng, nhấp đúp phóng ×2, 0 vừa khung, 1 kích thước thật, R xoay, T xem văn bản máy đọc của trang, F hoặc ⛶ toàn màn hình (Esc thoát; nếu trình duyệt chặn thì bấm **Mở rộng** dưới khung). Form bên trái cuộn riêng, nút Trạng thái/Ghi chú/Lưu ở đầu form; sửa trực tiếp các ô, đặt Đã kiểm/Loại bỏ, **Lưu** (Ctrl+Enter) hoặc **Lưu và sang dòng kế** (Ctrl+Shift+Enter); ô đang gõ giữ nguyên tới khi bạn Lưu hoặc bấm **↻ Đọc lại** (người khác sửa bảng, Excel ghi file hay bấm Mở rộng không xóa). Danh sách dòng có chấm màu: 🔴 thiếu tài liệu/không đọc được, 🟢 GCN–thẻ không khớp hoặc chuyển quyền, 🟡 thiếu trường/đọc mờ. Bộ lọc nằm trong nút **Bộ lọc** (*Trạng thái* — mặc định chỉ *Chưa kiểm*, *Mã hồ sơ*, *Chỉ dòng thiếu C/D/I/J*); đổi lọc không ghi gì. **Lưu** ghi vào `ra_soat.xlsx` (giữ dropdown/ô vàng, có sao lưu ở `data/<địa bàn>/dot/<mã phiên>/log/sao_luu_ra_soat/`). Có thể thêm dòng tay (ô *Mã hồ sơ* bắt buộc, và ít nhất một trong *H · Họ và tên*, *I · Số định danh / CCCD*, *J · Ngày sinh*; bấm nút **Thêm dòng** — Enter trong ô không thêm; dòng tay vào bảng với trạng thái *Đã kiểm*; đang chạy Bước 4/5 trên phiên này thì chờ xong). |
| **Sổ theo dõi** | Lọc thửa, sửa các cột nhập tay ngay trên bảng (dropdown sẵn; cột từ Bước 1 và cột Kiểm tra bị khóa — trên trang không tô màu, xanh / vàng là màu trong file Excel), bấm **Lưu vào sổ theo dõi** (sao lưu trước, công thức Kiểm tra và dropdown giữ nguyên). Ô **Tìm** không cần gõ dấu: `pham van sac` cũng tìm ra `Phạm Văn Sắc`. Ô đã sửa giữ nguyên khi đổi lọc, gõ Tìm hay sang trang (dòng vàng *Còn n thửa chưa lưu* ngay trên bảng); Lưu ghi hết, kể cả thửa đang bị lọc khuất; **↻ Đọc lại** (đọc lại sổ từ file, chế độ kho từ kho) bỏ các ô chưa lưu; lưu xong hiện *Đã lưu N thửa* trên bảng. Hai tab cùng bấm Lưu thì ghi lần lượt, không mất ô của tab nào. |
| **Bản đồ** | Xem thửa trên nền ảnh vệ tinh để quy chủ. Ô **Tổ dân phố** ở thanh bên là phạm vi làm việc: bản đồ gộp phiên Bước 1 chạy gần nhất của mỗi TDP (theo lúc chạy Bước 1, không theo lúc sửa thư mục phiên); chọn một TDP thì thửa của TDP khác tô xám nhạt "TDP khác" (xem được, không cập nhật), danh sách Cần quy chủ và bảng đối chiếu chỉ tính TDP đó, ô Tờ ghi thêm số thửa của TDP (tờ bản đồ thường có thửa của nhiều TDP nên không lọc theo tờ); "(cả xã)" hiện tất cả. Lần đầu: mở khối **File bản đồ (.dgn) của địa bàn**, chọn file `.dgn` (bản đồ địa chính MicroStation/gCadas) là tự chạy — máy mở MicroStation ngầm để đọc, mỗi tờ vài giây; file tổng nhiều tờ (có khung "TỜ SỐ N") tự tách thành từng tờ. File chép tay vào `data/<địa bàn>/dau_vao/ban_do/<bộ>/` (mỗi bộ bản đồ — trước / sau quy hoạch… — một thư mục con, ví dụ `truoc_quy_hoach/`) hiện trong bảng file của khối, bấm **Đọc N file cần đọc**; tờ đọc xong ghi vào `data/<địa bàn>/ban_do/<bộ>/<tờ>.json`. **Bộ bản đồ** (khối File bản đồ): radio *Bộ đang thao tác*; nút **Thêm bộ** (chỉ gõ tên và màu viền → **Tạo bộ**); nút **Bộ chính: …** → *Chọn bộ chính* → **Đặt làm bộ chính** (bộ chính tô màu Bước 1, nhận cập nhật thực địa, dùng cho KML và đối chiếu; bộ khác chỉ vẽ viền nét đứt để so sánh); ô *Tên hiển thị của bộ* và *Màu viền* → **Lưu tên/màu**; bộ chính không bỏ được khi còn bộ khác. Có từ hai bộ thì bộ chính tự so với bộ kia (đầu trang ghi *Bộ chính: … · so với …*); từ ba bộ thì chọn bộ so sánh ở ô **So với bộ**. Tờ đang xem có ở cả hai bộ thì nút lớp ▣ trên bản đồ (phím L) bật / tắt từng bộ và *Chỉ thửa khác nhau*, *Gạt so sánh* (phím W) kéo thanh chia hai bộ; dưới bản đồ có bảng *So sánh …* (khác nhau / chỉ có ở mỗi bộ) tải được Excel. Dữ liệu cũ nằm phẳng (trước khi có bộ) thì trang hiện nút **Chuyển vào bộ "…"**. Tờ không còn file nguồn (file .dgn đã bị xóa / đổi tên) là *không rõ nguồn* → **Xóa N tờ không rõ nguồn** → **Xóa hẳn** (xóa JSON + dữ liệu thô của tờ, không hoàn tác; đọc lại chỉ được khi file .dgn chỉ bị đổi tên và còn trong thư mục bộ). Cột phải: khối **Cần quy chủ** (ô Tờ → ô Thửa, tích *Ẩn đã quy chủ*) và thẻ thửa có mục *Cập nhật từ thực địa* (chủ sử dụng xác minh, xác minh chủ, tình trạng cấp GCN, số điện thoại, ghi chú) — tự lưu khi rời ô, không có nút Lưu. Chọn dòng rồi **Bỏ N file đã chọn** (hay **Bỏ bộ …**): file .dgn dời sang `dau_vao/ban_do/_cu_<giờ>/` — không xóa, chép về thư mục bộ là dùng lại; tờ đọc từ chúng bỏ khỏi bản đồ (đọc lại được); cập nhật thực địa giữ nguyên. Đang chạy có nút **⏹ Dừng** (bấm **Xác nhận dừng** mới dừng — dừng hẳn, tờ đã xong vẫn giữ). Lúc đọc, khối ghi *Đang đọc bộ "…": N file — …*, bảng file ghi *Đang đọc…* cho các file đó, dải pha (*✓ Đọc (MicroStation) → ● Dựng thửa*) và một câu nói đang làm gì (*Đang mở MicroStation ngầm…*, *Đang đọc dc79.dgn (tờ 79) — file 1/56*, *Đang dựng thửa — xong 3/56 tờ*); thanh tiến độ chỉ chạy khi đếm được, bước khác là khung ⏳. Xong thì hiện câu kết quả (*Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo*), danh sách file / tờ lỗi kèm cách xử lý và, khi đọc nhiều tờ, bảng *Chi tiết N tờ*. Khung **Log** mặc định chỉ hiện dòng chính và dòng lỗi; bật *Log đầy đủ* để xem hết, **⬇ Tải file log** để gửi người khác khi gặp lỗi. Đang ở trang khác lúc đọc xong thì góc màn hình hiện thông báo và thanh bên có khối *Đọc bản đồ xong* với link **Xem kết quả ở trang Bản đồ**. Muốn đọc nhiều tờ mà vẫn thoải mái tắt/mở lại giao diện: bấm đúp `xuat_ban_do_ngam.bat` ở thư mục gốc (chạy ngầm tách rời, log ở `data/_he_thong/ban_do/`; xem tiến độ `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`, dừng `--dung` — chỉ dừng lần chạy ngầm đang chạy thật, dừng cả MicroStation ngầm, kể cả khi đã đổi địa bàn; chế độ kho thì chỉ đọc các file cần đọc của bộ trên kho — mục 2c); trong lúc chạy, trang Bản đồ báo *Đang có lần đọc bản đồ ngầm* và khóa nút Đọc / Bỏ / tải .dgn. Đọc .dgn thì **đóng MicroStation** trước (đang mở thì app báo `MicroStation đang mở trên máy này…`, không đụng tới cửa sổ của bạn). Góc trên phải bản đồ có ô **tìm số thửa** (gõ số thửa, hoặc `tờ_thửa` như `145_74` để tự mở tờ đó, rồi Enter để phóng tới) và nút **cài đặt** mở bảng nâng cao: **màu trạng thái** tô trong hay viền, bấm vào từng ô màu để ẩn/hiện trạng thái đó, bật tắt **số thửa** và **tên chủ** trên thửa. Nút lớp bản đồ ở góc trên trái, dưới nút zoom (như Google Maps) để chọn **nền** Google/Esri/OpenStreetMap (cần internet). Nút **?** góc dưới phải mở bảng hai cột: chức năng các nút (trái) và phím tắt (phải). Phím tắt gõ được bất cứ lúc nào trên trang Bản đồ, không cần bấm vào bản đồ trước, trừ khi đang gõ trong ô nhập hoặc ô chọn đang mở danh sách (Space khi đang chọn ô đánh dấu, nút hay tiêu đề khối thì bật / bấm chính ô đó như thường): Space về tờ, T về thửa, F toàn màn hình, P ẩn/hiện bảng thửa, / tìm thửa, L bảng lớp (bật/tắt từng bộ), W gạt so sánh hai bộ, B nền, M đổi cách tô màu, N số thửa, H tên chủ, U chỉ thửa chưa cập nhật, S bảng cài đặt, ? bảng hướng dẫn, Esc đóng hộp đang mở / bỏ tô đỏ thửa tìm. Màu: xanh dương đã xác minh, xanh lá có chủ, cam chưa có chủ, tím đất UBND, hồng cần rà soát, nâu khác, xám không có trong Bước 1 (thửa của TDP khác tô xám nhạt như trên). Nút **Tờ**/**Thửa** dưới nút zoom để về trọn tờ hoặc về thửa vừa bấm. **Bấm thửa** để xem chủ/loại đất/diện tích hai nguồn và nút mở Google Maps; **⬇ Tải KML** để mở tờ trong Google Earth. Lựa chọn tờ, nền, màu và vị trí được ghi nhớ cho lần sau. Bên dưới là bảng **đối chiếu** bốn loại: thửa trên bản đồ mà Bước 1 không có, thửa trong Bước 1 mà bản đồ không thấy, thửa lệch loại đất/diện tích (nghi quy chủ sai số thửa), thửa có trong Bước 1 của nhiều TDP — tải được Excel (đủ bốn sheet). Số tờ lấy từ số đầu tiên trong tên file (`dc85-4.dgn` → 85); nếu tờ thật là số khác thì gõ số đúng vào ô **Số tờ (tùy chọn)**, chọn đúng một dòng file đó ở bảng file rồi bấm **Đọc lại 1 file đã chọn** — nút ghi *… thành tờ N* khi số sẽ áp (hoặc tải lên lại đúng một file đó); chọn nhiều file, file tổng đã đọc ra nhiều tờ hay **Đọc lại tất cả** thì ô này không dùng; đọc xong ô tự xóa để số cũ không áp nhầm vào file khác. Ô **Tờ bản đồ** ghi tờ có ở *cả 2 bộ* hay *chỉ* bộ nào. Đổi địa bàn thì thửa đang mở được bỏ, chọn lại thửa ở địa bàn mới. Khung bản đồ vừa màn laptop 1366×768; muốn to hơn bấm F (toàn màn hình). Thửa có "Cảnh báo" (nhiều số thửa, diện tích lệch) thường do ranh trên DGN chưa nối hoặc nhãn cũ. |
| **Báo cáo ngày** | Điền số liệu hôm nay của từng tổ dân phố vào file mẫu **BÁO CÁO HẰNG NGÀY** của phường (mỗi tổ một sheet, sheet BÁO CÁO TỔNG tự cộng): *đã thu thập* = số thửa Bước 1 của tổ, *cần quy chủ* / *đã quy chủ* như tab Cần quy chủ của trang Bản đồ. Lần đầu tải file mẫu lên; sau đó bấm **▶ Cập nhật hôm nay** (hoặc để lịch 2 giờ/lần ở máy quản trị chạy), xem bảng tính thử (**↻ Tính lại** để tính ngay) và lần cập nhật gần nhất (giờ máy, dd/mm/yyyy), **⬇ Tải file báo cáo**; đang cập nhật có nút **⏹ Dừng** (bấm **Xác nhận dừng**). Chi tiết ở mục 4. |
| **Quản trị kho** (chỉ chế độ kho; máy cài từ gói đóng gói không có) | Mục **Quản trị** ở thanh bên, chỉ máy quản trị dùng được (máy khác mở ra chỉ thấy lời nhắc): **yêu cầu địa bàn mới** của thành viên (**Tạo và chia sẻ** / **Từ chối**), ai có quyền gì với từng địa bàn, **Thêm người** / **Bỏ quyền**; việc nền của kho (lần chạy gần nhất, **▶ Chạy ngay**, **Cài lịch** / **Gỡ lịch**, file của mọi người chờ về kho, dung lượng kho); khóa đang giữ trên toàn kho và **Dọn khóa hết hạn**; lịch **Báo cáo ngày**; chế độ kho của máy này. Mọi nút ghi đều hỏi **Xác nhận**. Chi tiết ở mục 2c. |
| **Hỏi đáp** | Câu hỏi thường gặp cho mọi người dùng (mỗi bước cần gì / ra gì, logic xử lý, chế độ kho, lỗi hay gặp — cùng nội dung mục 8 dưới đây), gộp theo nhóm Chung / Luồng Excel / Luồng hồ sơ quét / Bản đồ / Kho Drive, mỗi câu một mục bấm mở. Ô **Tìm câu hỏi** trên cùng lọc theo chữ trong câu hỏi và trả lời, không cần gõ dấu (ví dụ `ep chay lai`); đang tìm thì câu khớp mở sẵn. Bên dưới, mục gập **Hướng dẫn chi tiết**: quy trình nghiệp vụ Scan OCR và rà soát cho người quét / người vận hành / người kiểm (đặt tên file, thư mục, Bước 0/4, cách rà soát từng dòng, quy tắc dữ liệu, xuất báo cáo, lỗi thường gặp), ô **Mục** chọn một mục để xem riêng hoặc *Toàn bộ hướng dẫn*. |

Vài chữ tiếng Anh của Streamlit không dịch được (nghĩa ở bảng mục 6): ô tải file *Drag and drop files here* / nút *Upload*, ô nhập *Press Enter to apply*, góc trên phải *Running…* / *Stop*, nút trên bảng *Download as CSV*.

Lưu ý khi file Excel đang mở trong Excel thì giao diện không ghi được — đóng Excel rồi bấm Lưu lại.

### Tổ dân phố (profile)

Mô hình **Tỉnh › Xã/Phường › Tổ dân phố**: địa bàn là xã/phường (thư mục `data/<tỉnh>/<xã>/`), còn TDP là đơn vị làm việc hằng ngày. Mỗi TDP chạy **một phiên Bước 1** từ file Excel của TDP đó (ô *Tổ dân phố của phiên* ở Bước 1; phiên cũ chưa gắn thì suy từ tên file). Ô **Tổ dân phố** ở thanh bên chọn TDP đang làm: Bản đồ, Cần quy chủ, đối chiếu chỉ tính thửa của TDP đó; thửa của TDP khác vẫn thấy nhưng tô xám. Sổ theo dõi có cột `TDP`. Chọn "(cả xã)" để nhìn toàn bộ.

## 2c. Kho dữ liệu chung (Google Drive) — chế độ kho

Khi quản trị bật **chế độ kho** trên máy (máy cài từ gói đóng gói `BaNin_<ngày>_<mã>.zip` chạy sẵn chế độ này), dữ liệu không nằm trong `data/` của máy nữa mà ở **kho chung trên Google Drive**, cùng cây thư mục địa bàn / phiên như mục 3. Mọi máy, mọi người làm trên một kho; máy chỉ giữ bản tạm trong lúc chạy một bước (kéo về → chạy → đẩy lên → kiểm → xóa bản tạm). Thanh bên có khối **☁ Kho Drive**, đầu trang Chạy bước ghi "☁ kho Drive".

**Đăng nhập (mỗi người, trên mỗi máy):**
1. Thanh bên → **Đăng nhập Google** → trình duyệt mở trang của Google → chọn **Gmail của chính bạn** (Gmail quản trị đã chia sẻ địa bàn). Mật khẩu chỉ gõ trên trang của Google.
2. Lần đầu Google báo "Google chưa xác minh ứng dụng này": bấm **Nâng cao → Đi tới …** — đây là ứng dụng riêng của nhóm. Cho phép truy cập Drive và Sheets.
3. Xong, thanh bên hiện Gmail của bạn. Chưa đăng nhập thì mọi trang (trừ Hỏi đáp) chỉ nhắc đăng nhập.
4. Đăng nhập hết hạn sau **7 ngày** (ứng dụng đang ở chế độ thử): thanh bên báo lỗi kho → bấm **Đăng nhập lại**. Khi giao máy cho người khác, bấm nút **đăng xuất** (biểu tượng mũi tên ra, cạnh Gmail ở thanh bên).

**Khối ☁ Kho Drive ở thanh bên:**
- Thanh dung lượng **Gmail của bạn** và **kho**. Kho dùng từ 80 % báo vàng, từ 95 % báo đỏ và chặn đẩy thêm → báo quản trị (từ 95 % bộ chạy không đẩy kết quả lên kho, kết quả giữ ở máy để **⬆ Đẩy tiếp lên kho** sau khi quản trị dọn; nút tải file lên kho báo đỏ, không tải; máy **Tham gia** OCR dừng nhận hồ sơ mới).
- "N file của bạn chờ kho nhận sở hữu": file bạn vừa tạo tạm tính vào dung lượng Gmail của bạn; máy quản trị nhận về kho 10 phút một lần. Báo "Việc nền kho không cập nhật" → báo quản trị.
- **Khóa máy này đang giữ**: khi chạy một bước, máy giữ khóa để máy khác không chạy trùng. Sau khi bấm **Dừng** hoặc máy treo, bấm **Giải phóng khóa của máy này** để người khác làm được ngay (không thì khóa tự hết sau 10 phút). Khóa của lần chạy còn đang chạy trên máy này (mở ở cửa sổ dòng lệnh) được giữ lại. Mất mạng lúc bấm thì thanh bên báo *Không giải phóng được khóa* — có mạng lại thì bấm lại.
- "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" (mất mạng giữa chừng, kho gần đầy, hoặc vừa bấm **Dừng**): có mạng lại thì bấm **⬆ Đẩy tiếp lên kho** (khóa còn lại của lần chạy vừa Dừng không cần giải phóng trước). Lần chạy còn đang chạy (trên giao diện hay ở cửa sổ dòng lệnh) không được đếm, Đẩy tiếp cũng bỏ qua nó. Không tự xóa thư mục `C:\GTDD_TAM`.
- **Mở địa bàn trên Drive**: xem thư mục địa bàn trên trình duyệt.
- Số liệu của khối này (dung lượng, số file chờ, khóa) không bắt trang chờ: đã quá 30 giây kể từ lần đọc trước thì lần bạn bấm kế tiếp vẫn hiện số cũ và app đọc lại ngầm, lần bấm sau nữa mới thấy số mới (máy khác giữ khóa, file vừa về kho) — để tab đứng yên lâu thì lần bấm đầu tiên vẫn là số của lúc trước. Bấm **Giải phóng khóa của máy này** thì thấy ngay.

**Địa bàn:** ô Địa bàn chỉ liệt kê địa bàn đã chia sẻ cho Gmail của bạn. Địa bàn đang làm không còn được chia sẻ cho Gmail đang đăng nhập (vừa đổi Gmail, quản trị vừa thu quyền) thì thanh bên và trang báo *Gmail này chưa được chia sẻ địa bàn …* — chọn địa bàn khác hoặc nhờ quản trị cấp quyền. Cần địa bàn mới hoặc thêm người → bấm **＋** cạnh ô, gõ tỉnh và phường/xã:
- **Máy quản trị** (đã đăng nhập tài khoản kho bằng `kho_dang_nhap.py --kho`, hoặc Gmail đang đăng nhập chính là tài khoản kho): hộp có ô **Chia sẻ cho Gmail** (sẵn Gmail của bạn; thêm người thì cách nhau dấu phẩy) và nút **Tạo trên kho** — tạo thư mục trên kho rồi cấp cho từng Gmail quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`; app chuyển ngay sang địa bàn mới. Gmail mới phải có trong Test users của app Google trước khi đăng nhập.
- **Máy thành viên**: không tự tạo, không tự chia sẻ thư mục — bấm **Gửi yêu cầu cho quản trị**: app ghi yêu cầu (tên địa bàn, Gmail của bạn) lên kho, quản trị thấy ở trang Quản trị kho và bấm *Tạo và chia sẻ*; xong thì địa bàn hiện trong ô sau tối đa 1 phút. Yêu cầu còn chờ thì mở lại hộp chỉ báo "đang chờ quản trị", không gửi thêm. Gmail chưa được chia sẻ kho thì không gửi được: nhắn quản trị tên địa bàn và Gmail như hộp ghi.

**Máy quản trị — trang Quản trị kho** (mục **Quản trị** ở thanh bên, chỉ có ở chế độ kho; máy khác mở ra chỉ thấy lời nhắc):
- *Địa bàn & thành viên*: đầu tab là **yêu cầu địa bàn mới** của thành viên — mỗi yêu cầu có **Tạo và chia sẻ** (tạo thư mục trên kho rồi cấp trọn gói cho người gửi; địa bàn đã có thì chỉ chia sẻ) và **Từ chối**, đều hỏi **Xác nhận**; yêu cầu mà chủ file trên Drive khác tên khai chỉ từ chối được. Rồi bảng mọi địa bàn trên kho (nút mở Drive); chọn địa bàn → ai có quyền gì (chủ sở hữu / sửa / xem, chờ nhận sở hữu). **Thêm người**: gõ Gmail → **Xác nhận** — cấp quyền sửa địa bàn đó và `_he_thong`, xem `templates`, `chuan`; rồi thêm Gmail vào **Test users** của app Google (Google Auth Platform → Audience) trước khi người đó đăng nhập. **Bỏ quyền**: chọn Gmail → hộp xác nhận nhắc bấm **▶ Chạy ngay** ở tab Việc nền trước (file người đó tạo về kho; file chưa đề nghị chuyển vẫn thuộc Gmail của họ), tích *Bỏ cả quyền ở thư mục chung* khi người đó nghỉ hẳn → **Xác nhận**. Tạo địa bàn mới vẫn ở hộp **Thêm địa bàn**.
- *Việc nền*: lịch Task Scheduler `GTDD kho nhan so huu` đã cài chưa, chạy tiếp lúc nào, lần cuối kết quả gì; lượt chạy gần nhất theo log trên máy (xanh không lỗi, đỏ có lỗi — mở *Log lượt đó*); dung lượng tài khoản kho; bảng *file app tạo chưa thuộc kho* theo Gmail (đã đề nghị → lượt tới nhận; chưa đề nghị → app của người đó tự đề nghị ở lần chạy bước sau). **▶ Chạy ngay** chạy một lượt tức thì (log ở đầu trang, **⏹ Dừng** → **Xác nhận dừng**), **Cài lịch** (10 phút/lần) / **Gỡ lịch**. Lịch chỉ chạy khi tài khoản Windows đó đang đăng nhập máy; thanh bên các máy báo "Việc nền kho không cập nhật" là lúc mở tab này.
- *Khóa*: mọi khóa trên kho (tên, máy, Gmail, hết hạn, còn hạn / hết hạn). **Dọn khóa hết hạn** bỏ khóa hết hạn của tài khoản kho (và của Gmail đang đăng nhập); khóa hết hạn của người khác chỉ máy họ dọn được — người đó bấm **Giải phóng khóa của máy này** ở thanh bên.
- *Lịch báo cáo ngày*: **Cài lịch** / **Gỡ lịch** `GTDD bao cao ngay` (2 giờ/lần, mọi địa bàn đã có file báo cáo, bằng tài khoản kho) thay cho lệnh `bao_cao_ngay.py --cai-lich --vai kho`.
- *Chế độ kho*: máy đang ở chế độ nào, đặt bằng biến môi trường `KHO_BACKEND` hay `data/cau_hinh.json`; lệnh `setx KHO_BACKEND drive` / `local` (mở lại `chay_giao_dien.bat`) — app không tự đổi.
- Mọi nút ghi mở hộp **Xác nhận** trước khi làm; **↻ Đọc lại** đọc lại số liệu kho (bình thường nhớ 30 giây).

**Chạy bước:**
- Ô chọn file liệt kê file **trên kho** (dưới ô ghi `☁ kho:<đường dẫn>`). Nút **↻ Đọc lại kho** đọc lại danh sách (tự đọc lại sau 1 phút và sau mỗi lần chạy xong).
- Đưa file vào kho bằng khung **⬆ Tải … từ máy này lên kho**: Excel TDP ở Bước 0–1 trang Chạy bước Excel; PDF quét hoặc ZIP ở Bước 0 và Bước 4 trang Chạy bước OCR (gõ tên **Bộ hồ sơ**; PDF tên đúng `<Mã>-GCN.pdf` / `<Mã>-GT.pdf` vào thẳng `<bộ>/<Mã>/`, tên sai bị từ chối kèm lý do). File trùng tên đã có trên kho **không bị ghi đè**: đổi tên rồi tải lại; tên chỉ khác hoa/thường với file đã có cũng bị từ chối (*chỉ khác hoa/thường*), bộ / mã hồ sơ gõ khác hoa/thường thì vào đúng thư mục đã có. Tải xong app bỏ file khỏi bộ nhớ, ZIP lớn tải nhiều lần trong ngày không làm máy chậm dần. Luôn tải qua app (để được kiểm tên), không kéo thả thẳng trên web Drive.
- Khung **Sẵn sàng?** kiểm trên kho: đã đăng nhập, có quyền sửa địa bàn, số file trên kho, máy này có gọi được model OCR không.
- **Đang chạy**: khung tiến độ có dải pha của bộ chạy kho `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (✓ xong, ● đang làm, ○ chưa); tiêu đề khung ghi việc đang làm: *kéo đầu vào từ kho về máy*, rồi tiến độ của chính bước (Bước 4: i/N hồ sơ), *đẩy kết quả lên kho*, *kiểm kết quả trên kho*, sau cùng *ghi trạng thái phiên, dọn vùng tạm*. Còn ở **Đẩy lên** hay **Kiểm** là kết quả chưa lên kho hết: đừng tắt máy, đừng ngắt mạng (lỡ rồi thì bấm **⬆ Đẩy tiếp lên kho** ở thanh bên).
- **Chạy xong**: khung kết quả có **Mở trên Drive** và **⬇ Tải về** — bấm là app đọc kết quả thẳng từ kho rồi trình duyệt lưu về máy, khỏi mở Drive: Bước 1 bảng phân loại, Bước 2 sổ theo dõi, Bước 4 bảng rà soát (Google Sheet tải thành `.xlsx` — bản chụp lúc tải, sửa thì vẫn sửa trên app hoặc Google Sheet); Bước 3 cả thư mục đơn Word `bieu_mau/` (kèm `LY_DO_CHUA_TAO_<phiên>.xlsx`), Bước 5 thư mục báo cáo `bao_cao/` — nén thành `<phiên>_bieu_mau.zip` / `<phiên>_bao_cao.zip`, không gồm đơn cũ `_cu_<giờ>/` và bản xem `_xem` của báo cáo. Thư mục nhiều đơn thì chờ một lúc (nút có biểu tượng quay). Các dòng kết quả dưới khung (thư mục đơn, số đơn / số dòng…) ghi đường dẫn trên kho — thư mục tạm trên máy đã xóa sau khi đẩy lên. Log của lần chạy nằm trên máy này: **⬇ Tải .log** trong khối Log.

**Nhiều máy cùng OCR một phiên (Bước 4):**
1. Một máy chọn chế độ **Tiếp nhận cho nhiều máy** (nguồn + mã phiên mới) → **▶ Chạy**: đưa PDF lên kho, dựng bảng rà soát chưa có dòng — không OCR.
2. **Mọi máy có 9router** (kể cả máy vừa tiếp nhận) chọn **Tham gia OCR phiên đang chạy**, chọn phiên → **▶ Chạy**. Mỗi máy tự nhận hồ sơ chưa ai làm; hồ sơ nào xong thì dòng của nó vào bảng rà soát ngay — người rà soát bắt đầu được luôn. Trong lúc máy chờ hồ sơ máy khác đang làm mà có người **Ép chạy lại** phiên (tiếp nhận lại), máy đó tự dừng với lỗi "Phiên … vừa được tiếp nhận lại trên kho" — chạy lại **Tham gia** để làm phiên mới. Máy không gọi được model OCR (không có 9router) thì nút Chạy khóa kèm lời giải thích: máy đó chỉ tiếp nhận, tổng hợp và rà soát.
3. **Bảng điều phối** bên dưới tự làm mới 5 giây: từng hồ sơ ✓ xong / ● đang làm / ○ chưa, máy nào làm, lúc nào.
4. Máy xong cuối **tự tổng hợp** phiên. Cần làm tay (một máy treo không quay lại): chế độ **Tổng hợp phiên nhiều máy**; tích *Tổng hợp cả khi còn hồ sơ chưa OCR* nếu chấp nhận thiếu.
5. Máy treo hoặc tắt giữa chừng: sau 10 phút khóa hồ sơ hết hạn, máy khác tự nhận lại hồ sơ đó.

Chế độ **OCR mới (một máy)** vẫn chạy như trước.

**Chấm điểm OCR** (Bước 4, chế độ *Chấm điểm theo bộ chuẩn*): bộ chuẩn là `chuan/bo_chuan.json` dùng chung trên kho — quản trị đưa lên, người làm chỉ xem; *Sẵn sàng?* báo kho đã có chưa. App kéo bộ chuẩn và dữ liệu máy đọc của phiên (không kéo ảnh trang) về bản tạm, chấm, đẩy `danh_gia/<mã phiên>.md` lên kho (**Mở trên Drive**). Tạo bộ chuẩn không làm được ở chế độ kho — nhờ quản trị.

**Báo cáo ngày trên kho:** file `BAO_CAO_HANG_NGAY.xlsx` nằm trong `<địa bàn>/bao_cao_ngay/` trên kho (tải mẫu lên ở trang Báo cáo ngày), kèm Google Sheet `BAO_CAO_HANG_NGAY_xem` để xem trên web (**Mở bản xem (Sheet)**); mỗi lần cập nhật thay nội dung file tại chỗ (giữ lịch sử phiên bản). Máy quản trị đặt lịch `python -X utf8 scripts/bao_cao_ngay.py --cai-lich --vai kho` (2 giờ/lần, mọi địa bàn đã có file). Hai máy không cập nhật cùng lúc: *Đang có người giữ "…:bao_cao_ngay"* → chờ rồi bấm lại.

**Rà soát OCR, Sổ theo dõi, Bản đồ:**
- Bảng rà soát, sổ theo dõi và bảng cập nhật thửa là **Google Sheet dùng chung**: sửa trên app hoặc mở thẳng Google Sheet trên trình duyệt đều được, nhiều người cùng lúc. Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → bấm **↻ Đọc lại**, xem lại rồi lưu. Người khác sửa bảng không xóa ô bạn đang gõ trên trang Rà soát hay Sổ theo dõi; Rà soát: Lưu kèm Đã kiểm mà có ô bị trùng thì trạng thái chưa đổi, dòng ở lại để bạn xem. Ai sửa gì, lúc nào: tab `_NHAT_KY` và lịch sử phiên bản của Google Sheet.
- Trên Google Sheet: không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc); cột của máy có cảnh báo khi sửa. Có người sắp xếp / chèn dòng trên web đúng lúc bạn lưu thì trang Rà soát báo vàng *… bị ghi nhầm — xem lịch sử phiên bản của Sheet*: giá trị của bạn đã vào đúng dòng; mở lịch sử phiên bản của Google Sheet, khôi phục ô của dòng bị ghi nhầm.
- Trang **Bản đồ**: bộ bản đồ, tờ và kết quả Bước 1 đọc từ kho; ô cập nhật thửa ghi vào bảng chung. Khối **File bản đồ (.dgn) trên kho**: thêm bộ, đổi tên / màu, chọn bộ chính như chế độ máy (mục 2b, dòng **Bản đồ**; lưu chung trên kho, mọi máy thấy). Chọn file .dgn là tải lên kho — thanh *Đang tải lên kho i/N: <file>* hiện ngay dưới ô chọn file, nhiều file thì mất một lúc — rồi **đọc ngay trên máy này** — máy phải có MicroStation V8i: app kéo file về vùng tạm, MicroStation đọc, tờ đẩy lên kho rồi xóa vùng tạm (dải pha có thêm *Kéo về* và *Lưu lên kho*; ở *Lưu lên kho* câu ⏳ nói bước đang làm: lưu tờ, kiểm, *Đang đề nghị chuyển sở hữu…* — bước này mất vài phút khi vừa đọc nhiều tờ (mỗi tờ hai file mới); nút **⏹ Dừng** còn hiện tới lúc xong, chờ tới khi hiện kết quả, câu kết quả ghi *đã lưu lên kho*). Cùng tên file thì thay file cũ trên kho và đọc lại. Mỗi bộ một lúc chỉ một máy đọc: máy khác đang đọc thì app báo *Đang có người giữ "…:ban_do_<bộ>"* — chờ xong. **⏹ Dừng** (bấm **Xác nhận dừng**) dừng đọc; các tờ đã đọc xong vẫn được đẩy lên kho. Bảng file cho biết file nào chưa đọc, cần đọc lại (bản trên kho khác bản đã đọc) hay lỗi; tờ đưa lên kho trước khi có thông tin nguồn hiện là *không rõ nguồn* — đọc lại file .dgn của tờ là hết. Xóa bộ hay file .dgn trên kho: nhờ quản trị (trên Drive). File .dgn chép thẳng lên Drive (ngoài app, vào đúng `dau_vao/ban_do/<bộ>/` của địa bàn) hiện trong bảng là *Chưa đọc* (chưa thấy thì bấm **↻ Đọc lại kho**) nhưng **không tự đọc**: bấm **Đọc N file cần đọc**, hoặc bấm đúp `xuat_ban_do_ngam.bat` ở thư mục gốc để đọc ngầm — chỉ các file cần đọc (chưa đọc / cần đọc lại / lỗi) của bộ chính thuộc địa bàn đang chọn ở thanh bên (cửa sổ ghi rõ địa bàn, bộ, số file), bộ khác thì `xuat_ban_do_ngam.bat --bo <bộ>`; tắt giao diện vẫn chạy, đọc xong cả lượt tờ mới lên kho. Trang Bản đồ không hiện tiến độ của lần chạy ngầm (máy đang chạy nó thì trang báo *Đang có lần đọc bản đồ ngầm* và khóa nút Đọc / tải .dgn tới khi xong): xem bằng `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`; `--dung` dừng như nút **⏹ Dừng** (tờ đã đọc xong vẫn lên kho). Ô cập nhật thửa tự lưu mỗi lần rời ô; nhiều người cùng nhập nhanh có thể chạm hạn mức Google (60 lượt đọc/phút mỗi người) — trang quay lâu rồi báo *chưa lưu* kèm `429`: chờ một lát rồi sửa lại ô.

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
| `data/<địa bàn>/dau_vao/ban_do/<bộ>/` | File `.dgn` từng tờ bản đồ địa chính, mỗi bộ bản đồ (trước / sau quy hoạch…) một thư mục con (hoặc tải lên từ trang Bản đồ) | Trang Bản đồ đọc thành `data/<địa bàn>/ban_do/<bộ>/<tờ>.json` |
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

Chạy lại Bước 2 bất cứ lúc nào: phần đã nhập được giữ, thửa mới được thêm, thay đổi nguồn ghi vào sheet `Xung đột nguồn`; bản cũ tự sao lưu ở `data/<địa bàn>/theo_doi/sao_luu/`. Lưu sổ trên trang Sổ theo dõi (hay trong Excel) trong lúc Bước 2 chạy thì Bước 2 đọc lại sổ rồi ghép lại, không đè ô vừa lưu; Bước 2 bị Dừng giữa chừng thì sổ cũ còn nguyên. Dòng Bước 1 thiếu số tờ / số thửa (Mã tờ-thửa trống) không vào sổ — log ghi `⚠ Bỏ n dòng thiếu Mã tờ-thửa`, xem sheet `Cần rà soát` của Bước 1.

Thay cho Excel, có thể nhập ngay trên trang **Sổ theo dõi** của giao diện web (mục 2b): lọc thửa, chọn giá trị dropdown trong bảng, bấm "Lưu vào sổ theo dõi" (ô đã sửa giữ khi đổi lọc hay sang trang, Lưu ghi hết). Không mở cùng lúc file này trong Excel.

### Bước 3 — In đơn đăng ký (Bước 3)

```bash
python -X utf8 scripts/3_generate_forms.py --dot <mã phiên>
```

Chỉ tạo đơn cho dòng: Xác minh chủ = *Đã xác minh*, Tình trạng cấp GCN = *Chưa cấp*, Đồng sử dụng = *Không*, đủ chủ/CCCD/địa chỉ/tờ/thửa/diện tích; đất ở phải có mã `ONT` hoặc `ODT`. Đơn ra ở `data/<địa bàn>/dot/<mã phiên>/bieu_mau/…`; thửa chưa tạo và lý do ở `LY_DO_CHUA_TAO_<mã phiên>.xlsx`. Chạy lại Bước 3 thì đơn của thửa không còn đủ điều kiện (bỏ xác minh, đổi tên chủ…) được dời sang `bieu_mau/_cu_<giờ chạy>/`, không xóa: thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại, đừng in đơn trong `_cu_…`. Đơn cùng tên mà bạn đã sửa tay trong Word (chữ khác bản vừa sinh; chỉ khác ngày lập thì không tính) cũng được dời vào đó trước khi ghi đơn mới — trừ khi chạy trên kho: đơn trên Drive được thay bằng bản mới, bản đã sửa còn trong lịch sử phiên bản của Drive. Hai chủ cùng tên khác CCCD ra trùng tên file thì đơn sau thêm 4 số cuối CCCD (`Don_<tên>_<n>_thua_<xxxx>.docx`). Đơn ký xong lưu vào `data/<địa bàn>/dau_vao/bieu_mau_da_ky/`.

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
Đặt PDF/ZIP vào `data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/` (tên file theo câu *Quét và đặt tên file thế nào?* ở mục 8 — trang Hỏi đáp). Kiểm tra trước, đồng thời gom mỗi hồ sơ vào một thư mục riêng (`--sap-xep`; trên giao diện là ô *Hồ sơ quét định OCR* và ô tích *Sắp xếp mỗi hồ sơ vào một thư mục riêng* ở Bước 0 của trang Chạy bước OCR):

```bash
python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/" --sap-xep --dot <mã phiên>
```

Bước 0 của luồng này kiểm máy này có gọi được model OCR không (không → `⚠`: OCR chỉ chạy ở máy có 9router, máy này vẫn tiếp nhận / tổng hợp / rà soát), LibreOffice, tên file PDF, hồ sơ đủ GCN + GT, tổng số trang và ước thời gian OCR, mã phiên chưa có kết quả OCR (đã có → `✗` kèm gợi ý tích *Ép chạy lại* ở Bước 4 hoặc chọn mã khác). Thiếu `--incoming` → `✗ --incoming: bắt buộc cho luồng hồ sơ quét`. Log mục `[3a]` in từng file đã chuyển (`CV 318011-GCN.pdf → CV 318011/`); file tên sai để nguyên chỗ cũ kèm cảnh báo.

### Bước 4 — OCR hồ sơ (Bước 4)

Chạy OCR (mã phiên phải mới, hoặc tích *Ép chạy lại* để dọn kết quả cũ của phiên sang `dot/<mã phiên>/_cu_<thời gian>/`; `--workers` = số hồ sơ xử lý song song, giao diện mặc định bằng số nhân CPU; mỗi file lại gửi 4 trang cùng lúc; dịch vụ báo 429 thì giảm):

```bash
python -X utf8 scripts/4_ocr_processor.py --source "data/<địa bàn>/dau_vao/ho_so_quet/" --dot <mã phiên> --engine llm --workers 4
```

Dòng đầu phải in "OCR bằng LLM: combo-9router (bat-lin …)"; nếu dừng ngay với `✗ --engine llm nhưng không có khóa` thì khóa chưa được PowerShell nhận (mở lại cửa sổ hoặc đặt `$env:NINE_ROUTER_API_KEY="…"` ngay trong cửa sổ); `✗ … máy này không gọi được model OCR (không kết nối được http://localhost:20128/v1)` là 9router chưa chạy — **OCR chỉ chạy ở máy có 9router**, script dừng trước khi nhận hồ sơ nào (không ghi trang "chưa OCR" vào phiên), chạy ở máy có 9router. Cả phiên ~3 800 trang mất khoảng 2–3 giờ; `tong_ket.json` cho biết số trang đọc được và số trang "chưa OCR". Muốn thử trước, sao chép vài hồ sơ ra một thư mục riêng và trỏ `--source` vào đó.

**Chấm điểm theo bộ chuẩn** (chế độ thứ ba của Bước 4): so kết quả OCR của một phiên với **bộ chuẩn** — giá trị đúng, đã kiểm, của các hồ sơ mẫu — để biết trường nào tốt lên hay xấu đi sau khi đổi model hay quy tắc đọc. Chọn *Phiên cần chấm* → **▶ Chạy**; kết quả ở `dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, các dòng sai lệch), bảng điểm cũng ở cuối log. Chưa có bộ chuẩn `data/chuan/bo_chuan.json` thì app báo lỗi và nút Chạy khóa: lập bộ chuẩn từ bảng rà soát đã kiểm bằng dòng lệnh (dưới). Chế độ kho: mục 2c. Lệnh tương đương:

```bash
python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"
python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>
python -X utf8 scripts/chay_tren_kho.py --buoc danh_gia --dot <mã phiên> -- danh_gia_ocr.py --dot <mã phiên>
```

Dòng thứ ba là chấm ở chế độ kho (bộ chuẩn `chuan/bo_chuan.json` trên kho); tạo bộ chuẩn (dòng đầu) chỉ chạy ở chế độ máy.

### Rà soát kết quả OCR (bắt buộc, giữa Bước 4 và Bước 5)
Rà soát không mang số bước (trên thanh bước và trong log chỉ có Bước 4 OCR rồi Bước 5 Báo cáo). Mở `data/<địa bàn>/dot/<mã phiên>/ra_soat.xlsx`, sheet `Rà soát`, cùng ảnh trang trong `ho_so/<Mã>/` (`<file>_p<trang>.png`) — hoặc dùng trang Rà soát OCR. Mỗi dòng là một cặp người–thửa:

- **Màu cả hàng** cho biết nhìn vào đâu trước: **đỏ** = thiếu hoặc không quét được GCN/GT (hồ sơ thiếu file, trang chưa OCR xong, người không có thẻ, không đọc ra thông tin nào); **xanh lục** = GCN và thẻ không khớp nhau (tên, số giấy tờ) hoặc có chuyển nhượng / thừa kế / tặng cho — xác minh chủ hiện tại; **vàng nhạt** = quét được nhưng thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc. Không màu = máy không thấy vấn đề, vẫn phải đối chiếu.
- Bảng có hai hệ chữ cột: cột máy ghi ở đầu bảng là cột A–J **của file** (A *ID dòng*, B *Mã hồ sơ*, C *Trạng thái rà soát*, D *Ghi chú người kiểm*, E *Phân loại C,D,I,J (OCR)*, F *Quan hệ theo tài liệu*, G *Vấn đề tự phát hiện*, H *File GCN*, I *File GT*, J *Trang GCN / GT*); cột dữ liệu từ cột K của file, tiêu đề ghi chữ cột **của báo cáo** trước dấu `·` (`C · Số phát hành GCN` …). Trong tài liệu này "C, D, I, J" là chữ cột báo cáo.
- Cột *Vấn đề tự phát hiện* (cột G của file) nói cụ thể cần nhìn gì. Ô **vàng đậm** = trống hoặc đọc mờ.
- Đối chiếu và sửa thẳng vào các cột dữ liệu (tiêu đề `C · Số phát hành GCN`, `D · Ngày cấp GCN`, `E · Số vào sổ GCN`, `H · Họ và tên`, `I · Số định danh / CCCD`, `J · Ngày sinh`, `T`/`U` tờ–thửa, `Z`/`AA` loại đất–diện tích…). Ngày nhập `dd/mm/yyyy`; CCCD nhập dạng chữ, đủ 12 số.
- Cột X "Địa chỉ thửa đất" máy đã chuyển sang **2 cấp** (`<thôn/xứ đồng>, <TDP sau sáp nhập>, <Phường>, TP. Bắc Ninh`) theo hai bảng tra trong `data/templates/reference/`; mã xã (cột B của báo cáo) lấy theo phường đó. Nếu máy không nhận ra tổ dân phố/xã (ghi chú ở cột *Vấn đề tự phát hiện*), hãy điền tay đúng dạng 2 cấp. GCN mẫu 2003 không có dòng địa chỉ thửa: máy ghép dòng thôn in rời với "Tại: <thị trấn/xã>" (ghi chú "suy ra từ dòng thôn", hàng vàng) — đối chiếu ảnh rồi mới đặt Đã kiểm. Cột V/W (tờ/thửa bản đồ địa chính) máy tính từ T/U (tờ < 55 thì cộng 100; Bước 5 tính lại khi ô trống); khác bản đồ địa chính hiện hành thì người kiểm sửa tay — giá trị sửa được giữ.
- Bộ loại đất – diện tích (Z/AA, AE/AF) phải cùng có hoặc cùng trống; chỉ có một bên thì báo cáo xếp vào "Xem lại thông tin".
- Đặt cột *Trạng thái rà soát* (cột C của file) = **Đã kiểm** (hoặc **Loại bỏ** với dòng trùng người/thẻ rác), ghi "Ghi chú người kiểm". Người/thửa máy không ra thì thêm dòng mới (ID trống, điền Mã hồ sơ, Đã kiểm) — chép một dòng có sẵn để thêm người thì **xóa ô ID dòng** của dòng chép (giữ ID thì Bước 5 báo ⚠ ID dòng trùng).
- Không sửa các cột máy ghi ở đầu bảng (*ID dòng*, *Mã hồ sơ*, *Phân loại*, *Quan hệ*, *Vấn đề tự phát hiện*, *File GCN* / *File GT*, *Trang* — cột A, B, E–J của file, khác chữ cột báo cáo trong tiêu đề). Lưu và **đóng Excel** trước khi chạy Bước 5.

Mẹo: lọc cột *Phân loại C,D,I,J (OCR)* (cột E của file) = *Đủ C, D, I, J* để kiểm nhanh các dòng đủ, rồi tập trung vào các dòng "Thiếu…".

Cách tiện hơn: trang **Rà soát OCR** của giao diện web (mục 2b) hiện từng dòng cạnh khung ảnh (lăn chuột phóng, kéo, ◀ ▶ đổi trang, toàn màn hình) — sửa ô và bấm Lưu; trạng thái và ghi chú ghi thẳng vào cùng file `ra_soat.xlsx`, nên Bước 5 chạy như thường. Đừng mở file trong Excel khi đang sửa trên web.

### Bước 5 — Xuất báo cáo
Trên giao diện: trang **Chạy bước OCR**, *5 · Báo cáo*. Dòng lệnh:

```bash
python -X utf8 scripts/5_export_ocr_report.py --dot <mã phiên>
```

Dòng đạt chuẩn = đã đặt Đã kiểm **và** đủ C/D/I/J. Mặc định (giao diện: chế độ "Chỉ xuất khi mọi dòng đạt chuẩn") script dừng nếu còn dòng chưa đạt; thêm `--tach-chua-dat` (giao diện: chế độ "Tách: dòng chưa đạt sang sheet riêng") thì dòng đạt chuẩn vào báo cáo, dòng chưa đạt sang sheet `Chưa đạt chuẩn` kèm lý do — rà soát xong chạy lại Bước 5 để đưa vào. Kết quả `data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` (mỗi lần xuất một file mới, không đè file cũ) giữ nguyên mẫu, dòng thiếu C/D/I/J tô vàng, sheet `DoiChieu` ghi mọi ô người kiểm đã sửa (cũ → mới) và ghi chú. Dòng cuối màn hình phải là **"BÁO CÁO ĐẠT KIỂM CÔNG THỨC"**; nếu "CHƯA ĐẠT" thì đọc lý do, không bàn giao.

Sau khi bàn giao: cập nhật kết quả xác minh vào sổ theo dõi (bước 2) bằng tay, ghi nguồn.

## 6. Khi gặp lỗi

| Màn hình báo | Làm gì |
|---|---|
| `Chưa có file báo cáo ngày` (trang Báo cáo ngày) | Tải file mẫu BÁO CÁO HẰNG NGÀY của phường lên ở ngay trang đó (ô tải file), rồi bấm Cập nhật |
| `Đang có người giữ "…:bao_cao_ngay"` (Báo cáo ngày, chế độ kho) | Máy khác hoặc lịch 2 giờ đang cập nhật: chờ một lúc rồi bấm lại (khóa tự hết sau 10 phút) |
| `không có dòng ngày … dù có dòng ngày sau đó` (Báo cáo ngày) | Sheet của tổ bị xóa dòng ngày: thêm lại dòng đúng ngày ở cột A (giữa các ngày) rồi bấm lại |
| `không ghi được file báo cáo — đang mở trong Excel?` (Báo cáo ngày) | Đóng file `BAO_CAO_HANG_NGAY.xlsx` rồi bấm lại |
| `… đã bị chuyển thành Google Sheet` (Báo cáo ngày, chế độ kho) | Có người mở file trên Drive bằng Google Sheets và lưu đè: tải lại file mẫu `.xlsx` ở trang Báo cáo ngày (xem trên web thì bấm *Mở bản xem (Sheet)*) |
| `Không tính thử công thức: máy không có LibreOffice` (Báo cáo ngày) | Chỉ cảnh báo: file đã ghi, Excel tự tính khi mở |
| `thiếu cột bắt buộc` (Bước 0 hoặc Bước 1) | Tên cột trong file khác chuẩn. Dòng tiêu đề phía trên, tên cột xuống dòng hay thừa khoảng trắng thì máy vẫn tự nhận; còn lại so phần `cột đọc được: […]` trong log Bước 0 với danh sách cột ở câu *Excel của tổ cần những gì?* (mục 8 — trang Hỏi đáp), sửa tên cột trong Excel rồi chạy lại |
| `Đã có kết quả OCR cho phiên …` (Bước 4; Bước 0 của trang Chạy bước OCR cũng báo ✗ với mã phiên này) | Phiên này đã OCR: tích **Ép chạy lại** để chuyển kết quả OCR cũ (kể cả bảng rà soát đã kiểm và sao lưu) vào `dot/<mã phiên>/_cu_<thời gian>/` rồi chạy lại — không xóa gì, xóa tay khi chắc không cần (kết quả Bước 1, Bước 3 giữ nguyên); hoặc đặt mã phiên khác |
| `Không suy được tên tổ dân phố` (Bước 1) | Chọn hoặc gõ tên tổ dân phố ở ô *Tổ dân phố của phiên* (dòng lệnh: thêm `--tdp "<tên>"`) |
| Bước 0 báo `--moi: bắt buộc cho luồng Excel` | Chưa chọn *File TDP mới* ở Bước 0 trang Chạy bước Excel (dòng lệnh: thiếu `--moi`); chọn file rồi chạy lại |
| Bước 0 báo `--incoming: bắt buộc cho luồng hồ sơ quét` | Chưa chọn *Hồ sơ quét định OCR* ở Bước 0 trang Chạy bước OCR (dòng lệnh: thiếu `--incoming`); chọn thư mục bộ hoặc ZIP rồi chạy lại |
| `Còn N dòng chưa đạt chuẩn` (Bước 5) | Rà soát nốt trong `ra_soat.xlsx` (đặt Đã kiểm, điền đủ C/D/I/J), hoặc xuất ở chế độ *Tách* để dòng đó sang sheet `Chưa đạt chuẩn` |
| `Permission denied` | File đang mở trong Excel; đóng rồi chạy lại |
| Bước 0 / Bước 1 đứng mãi ở `Đọc file nguồn` | Nhìn dòng cuối log: `đang đọc…` là đang nạp file Excel (file có rất nhiều ô chỉ kẻ khung nạp lâu hơn); `LibreOffice đang chuyển …` là file `.xls`/`.ods` hoặc công thức chưa có giá trị, máy chờ tối đa 5 phút rồi báo ✗ "LibreOffice không trả lời". Khi đó mở Task Manager kết thúc `soffice.exe` còn treo rồi chạy lại; cách nhanh nhất là mở file bằng Excel, **Lưu dưới dạng .xlsx** rồi chạy lại |
| `LibreOffice không chuyển được … Chi tiết: mã thoát …` (Bước 0 / Bước 1) hoặc `LibreOffice không tạo file — chạy lại Bước 5 …` (Bước 5, báo cáo bị đánh dấu chưa đạt) | Chạy lại bước đó; còn lỗi thì mở Task Manager, kết thúc `soffice.exe` / `soffice.bin` rồi chạy lại (Bước 0 / Bước 1: file `.xls` / `.ods` LibreOffice không mở được thì mở bằng Excel, **Lưu dưới dạng .xlsx**, chọn file `.xlsx` đó rồi chạy lại). Câu lỗi có `đường dẫn quá dài`: thư mục dữ liệu nằm sâu quá — báo người bảo trì chuyển về thư mục ngắn như `C:\BaNin` |
| "Máy này không gọi được model OCR (…)" — Bước 0 `⚠`, Bước 4 nút Chạy khóa, hoặc script dừng `✗ … OCR chỉ chạy ở máy có 9router` | OCR chỉ chạy ở máy có 9router. Nếu đây là máy đó: mở 9router (dashboard `http://localhost:20128` phải vào được), kiểm khóa trong `.secrets\khoa_api.env` (mục 2.3) rồi mở lại giao diện / PowerShell. Máy khác: không OCR ở đây — chạy *OCR mới* / *Tham gia* ở máy có 9router; máy này vẫn tiếp nhận, tổng hợp, rà soát. Luồng Excel không cần — Bước 0 của trang Chạy bước Excel không kiểm |
| Tên file bị "bỏ qua" | Đổi tên đúng `<Số GCN>-GCN.pdf` / `-GT.pdf`, chạy Bước 0 ở trang Chạy bước OCR (ô Sắp xếp) rồi chạy phiên bổ sung |
| Bước 0 (trang Chạy bước OCR) báo "file nằm trong thư mục hồ sơ khác mã" | Một PDF bị bỏ nhầm vào thư mục của hồ sơ khác; kéo về đúng thư mục `<Số GCN>/` (Bước 4 vẫn ghép theo tên file nên không sai dữ liệu) |
| Muốn biết OCR tốt lên hay xấu đi sau khi đổi model/quy tắc | Lập bộ chuẩn từ bảng rà soát đã kiểm: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"`, rồi chấm phiên mới ở trang Chạy bước OCR, Bước 4 chế độ *Chấm điểm theo bộ chuẩn* (mục 5; dòng lệnh: `python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>`) → xem `data/<địa bàn>/dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, dòng sai lệch). |
| Chấm điểm báo `Chưa có bộ chuẩn data/chuan/bo_chuan.json` | Lập bộ chuẩn từ bảng rà soát đã kiểm: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "data/<địa bàn>/dot/<phiên>/ra_soat.xlsx"` rồi chấm lại |
| Chấm điểm báo `✗ Bộ chuẩn … không đọc được …` | Bộ chuẩn bị hỏng (sửa tay sai): lập lại bằng `--tao-chuan-tu-ra-soat` như dòng trên rồi chấm lại |
| Chế độ kho: chấm điểm báo `Chưa thấy bộ chuẩn chuan/bo_chuan.json trên kho` | Kho chưa có bộ chuẩn hoặc Gmail của bạn chưa được chia sẻ thư mục `chuan/`: nhờ quản trị |
| Ảnh trong màn Rà soát bị xoay ngang | Bước 4 đã tự dò (hỏi model bằng ảnh nhỏ) và xoay khi OCR; ô "Xoay" mặc định theo góc đó, đổi tay nếu chưa đúng. |
| Bước 0 (trang Chạy bước OCR) báo `⚠ N PDF không mở được — Bước 4 ghi lỗi, không OCR; xin lại bản quét: …` | File quét hỏng (chép dở từ máy quét / USB, đầu file hỏng): xin lại hoặc quét lại đúng file nêu tên rồi chạy lại Bước 0. Chạy Bước 4 luôn thì file đó vào *File bỏ qua*, hồ sơ chỉ OCR phần còn lại |
| Log Bước 4 có `✗ [i/N] <Mã>: lỗi khi OCR — …`, cuối log `✗ N hồ sơ lỗi khi OCR (…)` (giao diện: "dừng vì lỗi … mã thoát 1") | Một hồ sơ không OCR được (PDF / ảnh hỏng…); các hồ sơ khác vẫn OCR xong và có bảng rà soát — hồ sơ lỗi có một dòng đỏ *Chưa OCR xong*. Rà soát như thường; sửa / xin lại PDF của hồ sơ lỗi, chạy Bước 4 riêng hồ sơ đó với mã phiên mới, ở phiên này đặt *Loại bỏ* cho dòng Chưa OCR xong. Lặp lại với PDF trông bình thường → gửi dòng ✗ cho người bảo trì. Nhiều hồ sơ cùng ghi `BrokenProcessPool: tiến trình con bị ngắt …` (chạy song song): máy thiếu RAM hoặc một tiến trình con sập làm mọi hồ sơ còn chờ cùng rơi — thường không phải lỗi file: giảm *Hồ sơ xử lý song song* rồi chạy lại các hồ sơ đó với mã phiên mới; hồ sơ nào vẫn lỗi khi chạy lại mới là PDF hỏng |
| `Mã phiên "…" không dùng được: …` (đỏ dưới ô *Mã phiên mới*; dòng lệnh `✗ --dot: …`) | Mã có `/ \ : * ? " < > \|`, là `.` / `..`, để trống hoặc kết thúc bằng dấu chấm: gõ lại chỉ chữ, số, gạch dưới, gạch ngang (ngày `29-10`, không `29/10`) |
| Bước 5: `⚠ Bảng rà soát có ID dòng trùng (…)` | Có dòng được chép trong Excel mà giữ nguyên ô *ID dòng*: chép để thêm người thì xóa ô ID của dòng chép; dán trùng do sơ ý thì xóa dòng thừa; rồi chạy lại Bước 5 |
| Bước 5: `✗ Không đọc được tong_ket.json …` / `✗ Không đọc được manifest.json …` | File nội bộ của phiên bị hỏng hoặc bị xóa / dời: tong_ket hỏng → đổi tên file đó rồi chạy Bước 4 chế độ *Chỉ tạo lại bảng rà soát*; manifest mất → chép lại từ bản sao (`_cu_…` của phiên) hoặc *Ép chạy lại* Bước 4 |
| Trang Bản đồ: `Tờ N (…): không đọc được N.json …` / `Không đọc được bảng cập nhật …: CAP_NHAT_THUA.xlsx không có sheet "CAP NHAT" …` | JSON tờ hỏng: chọn file .dgn của tờ ở khối *File bản đồ (.dgn) của địa bàn* rồi **Đọc lại**. Bảng cập nhật bị đổi tên sheet trong Excel: đổi tên sheet về đúng `CAP NHAT`, lưu, đóng Excel rồi tải lại trang |
| Trang Báo cáo ngày: `Không đọc được bao_cao_ngay.json (…) — … bấm ▶ Cập nhật hôm nay để ghi lại` | File tóm tắt lần trước ghi dở (mất điện, Dừng giữa chừng) hoặc kho lỗi lúc đọc; file báo cáo không sao: bấm **▶ Cập nhật hôm nay** để ghi lại |
| Dòng rà soát ghi "Chưa OCR xong" / log có `✗ … chưa OCR` | Một trang LLM không đọc được (hết giờ chờ 75 s dù đã thử lại với ảnh nhỏ, hoặc lỗi nhà cung cấp); Tesseract đang tắt nên không có dự phòng. Chạy lại riêng hồ sơ đó (chép 2 file PDF vào thư mục riêng, Bước 4 với mã phiên mới) rồi rà soát. |
| Ô D hoặc E tô vàng kèm ghi chú "hai lượt đọc khác nhau" | Ngày ký / số vào sổ viết tay: lượt đọc cả trang và lượt đọc lại dòng viết tay cho hai giá trị khác nhau; bảng đang ghi giá trị của lượt đọc lại — mở ảnh, chọn đúng. |
| Muốn dùng Tesseract trở lại | Đặt `TESSERACT_ENABLED = True` trong `scripts/config.py` (và `ROTATE_DETECT = 'tesseract'` nếu muốn dò hướng bằng Tesseract). |
| Log Bước 4 có dòng đỏ `✗ HẾT HẠN MỨC 9router` | Combo `bat-lin` hết hạn mức; các trang nêu tên ghi "Chưa OCR xong" (hàng đỏ trong bảng rà soát). Mở dashboard 9router → Quota Tracker, đợi mở lại hoặc thêm model vào combo, rồi OCR lại các hồ sơ đó với mã phiên mới. |
| Sửa quy tắc đọc mà không muốn OCR lại (lập trình viên) | `python -X utf8 scripts/4_ocr_processor.py --dot <mã phiên> --phan-tich-lai` (chỉ chạy bằng dòng lệnh, không có trên giao diện). Lệnh ghi lại dữ liệu máy đọc và tạo bảng mới `ra_soat_moi_<giờ>.xlsx`, bảng cũ giữ nguyên: Bước 5 phải chọn bảng mới (ô *Bảng rà soát*; dòng lệnh `--ra-soat`) — xuất trên bảng cũ thì Bước 5 báo ⚠ *Phiên có bảng rà soát tạo sau bảng đang dùng* và ô máy đọc mới bị ghi "Người kiểm sửa" trong `DoiChieu` |
| Giao diện báo `Chua cai streamlit` | `pip install -r requirements.txt` rồi mở lại `chay_giao_dien.bat`. Máy cài từ bản đóng gói: thiếu thư mục `python\` — giải nén lại cả file ZIP |
| Giao diện báo `Streamlit qua cu, can ban 1.52 tro len` | `pip install -r requirements.txt --upgrade` rồi mở lại `chay_giao_dien.bat` |
| Trang hiện khung đỏ có chữ "This app has encountered an error…" | Chương trình gặp lỗi chưa lường trước. Chụp cửa sổ đen của `chay_giao_dien.bat` (có câu lỗi đầy đủ) gửi người bảo trì; bấm F5 hoặc ↻ Đọc lại rồi làm tiếp |
| Giao diện báo "Đang chạy: …" hoặc "Đang chạy … — xem/dừng ở trang Chạy bước OCR/Excel" | Cả ứng dụng chỉ chạy một việc một lúc, kể cả việc của luồng kia; chờ xong, hoặc sang trang Chạy bước của luồng đó bấm Dừng rồi xác nhận |
| Giao diện báo "file đã bị sửa ngoài" / "Bảng đã bị sửa ngoài" / "đang mở trong Excel" | Đóng Excel, bấm **↻ Đọc lại**, sửa lại rồi Lưu. Sổ theo dõi chỉ báo khi đúng ô bạn đang sửa bị ghi ở chỗ khác (câu báo nêu thửa và cột); Rà soát OCR báo cả khi tab khác vừa lưu bảng |
| Sổ theo dõi: "Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại" | Bước 2 chạy từ dòng lệnh / app khác hay Excel vừa ghi sổ đúng lúc bạn lưu: bấm **Lưu vào sổ theo dõi** lần nữa — ô đã sửa vẫn còn trên bảng |
| Sổ theo dõi: "Không còn trong sổ (ai đó đã xóa dòng?): …" | Thửa bạn đang sửa vừa bị xóa dòng hay đổi Mã tờ-thửa trong Excel / trên Google Sheet: các thửa khác đã được lưu, ô của thửa nêu tên bị bỏ. Xem lại thửa đó trong sổ rồi sửa lại nếu cần |
| Log Bước 2: `✗ Sổ theo dõi liên tục bị ghi ở nơi khác … — chưa ghi gì` | Sổ được lưu liên tục (trang Sổ theo dõi, Excel) trong lúc Bước 2 chạy: lưu xong, đóng Excel rồi chạy lại Bước 2 |
| Sổ theo dõi: "Không ghi được sổ: …"; Bản đồ: "Không ghi được bảng cập nhật: …" | Lỗi ghi file khác "đang mở trong Excel" (ổ đầy, phần mềm diệt virus đang giữ file…): xử lý nguyên nhân rồi bấm Lưu lại / sửa lại ô |
| Đóng cửa sổ đen của giao diện khi đang chạy OCR | Việc bị dừng; chạy lại với mã phiên mới |
| Trang Bản đồ: tờ báo `Bản vẽ không có đoạn nào làm ranh thửa được…` (bảng file .dgn ghi *Lỗi*) | File .dgn trống, chỉ có lưới km / khung tờ, hoặc chọn nhầm file không phải bản đồ địa chính. Mở file trong MicroStation kiểm tra, tải đúng file (cùng tên thì thay file cũ) rồi đọc lại |
| Trang Bản đồ (ô đỏ): `MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation đang mở …` | Lưu và đóng MicroStation đang mở (hoặc chờ lượt đọc ngầm xong — `xuat_ban_do_ngam.py --trang-thai`) rồi **Đọc lại**. MicroStation ngầm sót lại vì giao diện bị đóng giữa lúc đọc thì lần đọc sau tự tắt (chế độ máy: đọc lại cùng bộ; chế độ kho: đọc bộ nào cũng được); vẫn báo mà không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc): bấm **⏹ Dừng** ở trang Bản đồ (rồi **Xác nhận dừng**) nếu trang còn hiện lượt đọc đang chạy, không thì tắt `ustation.exe` trong Task Manager |
| "Địa bàn vừa được đổi ở tab khác … thao tác vừa bấm KHÔNG được thực hiện" | Tab khác của giao diện vừa đổi ô Địa bàn: trang đã theo địa bàn mới; kiểm lại rồi bấm lại nếu vẫn cần |
| Bản đồ: `Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc…` | Tab khác vừa đổi ô Địa bàn đúng lúc chọn file .dgn: file không được lưu vào địa bàn mới; kiểm lại địa bàn và bộ rồi chọn lại file |
| Tải lên kho: `đã có … trên kho (chỉ khác hoa/thường)…` | Đã có file cùng tên chỉ khác chữ hoa / thường: tải lại đúng tên cũ (thay bản cũ được với .dgn) hoặc đặt tên khác |
| Báo cáo ngày (kho): `… trên kho đã đổi … đọc lại rồi làm lại` | File báo cáo trên kho vừa bị thay giữa lúc cập nhật: kiểm file trên Drive rồi bấm **▶ Cập nhật hôm nay** lại |
| Chế độ kho: "Máy này chưa đăng nhập Gmail của bạn", mọi trang chỉ nhắc đăng nhập | Bấm **Đăng nhập Google** ở thanh bên (mục 2c) |
| Chế độ kho: thanh bên báo lỗi kho, nút **Đăng nhập lại** | Đăng nhập hết hạn (7 ngày một lần): bấm Đăng nhập lại |
| "Gmail này chưa được chia sẻ địa bàn …" / "Chỉ có quyền xem địa bàn …" | Vừa đổi Gmail hoặc quản trị vừa thu quyền: chọn địa bàn khác ở ô Địa bàn, hoặc nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa |
| "Không đọc được danh sách địa bàn trên kho: …" | Mất mạng, Drive chậm hoặc đăng nhập hết hạn: kiểm mạng rồi tải lại trang (F5); hết hạn thì bấm **Đăng nhập lại** |
| "Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho" | Gmail của bạn chưa được cấp địa bàn nào: bấm **Thêm địa bàn** gửi yêu cầu cho quản trị, hoặc nhờ quản trị cấp quyền |
| Thanh bên / Bước 0: "Bản ghi dung lượng kho … không đọc được" | File số liệu dung lượng của máy quản trị lệch bản mã hoặc bị sửa tay: báo quản trị; các việc khác vẫn làm bình thường (bước vẫn chạy và đẩy kết quả lên kho, chỉ thiếu thanh dung lượng kho) |
| "Không giải phóng được khóa: …" | Mất mạng / hết hạn đăng nhập đúng lúc bấm: có mạng lại thì bấm lại (khóa không bỏ được tự hết sau 10 phút) |
| "Đăng nhập không xong: …" | Làm theo câu báo: bấm Hủy trên trang Google → **Đăng nhập Google** lại và chọn Cho phép; thiếu quyền → tích đủ ô Drive, Sheets; mất mạng → kiểm mạng. "lỗi chương trình" → gửi phần *Chi tiết* cho quản trị |
| "Không đọc được sổ trên kho Drive: …" / "Không đọc được kho Drive: …" / "Không đọc được ảnh trang trên kho Drive: …" | Mất mạng hoặc đăng nhập hết hạn lúc đọc: kiểm mạng rồi bấm **↻ Đọc lại** / tải lại trang (F5); hết hạn thì bấm **Đăng nhập lại** ở thanh bên |
| Sổ theo dõi: `Sổ … không có sheet "THEO DÕI"` | Sheet bị đổi tên / xóa trong Excel: mở sổ, đặt lại tên sheet `THEO DÕI` (hoặc lấy bản trong `theo_doi/sao_luu/`) rồi tải lại trang |
| Sổ theo dõi: "Không lưu được: Dòng có Mã tờ-thửa trống …" | Sổ có dòng gõ tay dưới bảng không có Mã tờ-thửa: điền Mã tờ-thửa cho dòng đó bằng Excel, hoặc bấm **↻ Đọc lại** bỏ sửa ở dòng đó rồi sửa lại các thửa khác |
| Rà soát OCR: "Không thêm được dòng: ô Mã hồ sơ trống …" | Nhập mã hồ sơ của người / thửa (mặc định là mã dòng đang xem) rồi bấm **Thêm dòng** |
| Rà soát OCR: "Không ghi được: bảng đang mở trong Excel" / "Không thêm được dòng: bảng đang mở trong Excel" | Đóng `ra_soat.xlsx` trong Excel rồi bấm Lưu / **Thêm dòng** lại |
| Rà soát OCR / Bước 5: "Không đọc được bảng rà soát … file hỏng hoặc ghi dở" | Bảng `ra_soat.xlsx` cụt (Bước 4 bị Dừng giữa lúc lưu, chép dở): lấy bản sao lưu trong `log/sao_luu_ra_soat/` của phiên, hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ *Chỉ tạo lại bảng rà soát* |
| Rà soát OCR (kho), cảnh báo vàng "… bị ghi nhầm — xem lịch sử phiên bản của Sheet" | Có người sắp xếp / chèn dòng trên web đúng lúc bạn lưu: giá trị của bạn đã vào đúng dòng; mở lịch sử phiên bản của Google Sheet, khôi phục ô của dòng bị ghi nhầm |
| Rà soát OCR (kho): "Không lưu được lên kho: bảng … không còn ở phiên … (máy khác vừa chạy lại Bước 4…) — chưa ghi gì" | Máy khác vừa *Ép chạy lại* Bước 4 phiên này, bảng bạn đang sửa đã dời vào `_cu_<giờ>/`: không ghi gì. Bấm **↻ Đọc lại** (Bước 4 đang chạy thì chờ xong) rồi rà soát trên bảng mới |
| `Đang có người giữ "…": <máy> — chờ họ xong hoặc khóa hết hạn` | Máy khác đang chạy cùng việc: chờ xong. Máy đó đã dừng / treo thì bấm **Giải phóng khóa của máy này** trên máy đó, hoặc chờ 10 phút |
| Tải lên báo "đã có file cùng tên trên kho" | Kho không ghi đè: đổi tên file rồi tải lại |
| Chế độ kho, Bước 0 *Sắp xếp* / Bước 4: "… vừa được tải lên (mới nhất …) — có người đang tải lên?" hoặc "Dừng sắp xếp sau N/M file đã dời" | Có người đang tải file thẳng lên thư mục hồ sơ quét trên web Drive, hoặc máy khác vừa tải qua app: chờ tải xong, đến giờ ghi trong thông báo thì chạy lại. Tải hồ sơ lên bằng app, không kéo thả trên web Drive |
| `Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh` (Rà soát OCR, Thêm dòng tay) | Điền ít nhất một trong ba ô *H · Họ và tên*, *I · Số định danh / CCCD*, *J · Ngày sinh* rồi bấm **Thêm dòng** (dòng tay vào bảng với trạng thái *Đã kiểm* và đi thẳng vào báo cáo Bước 5) |
| Chữ tiếng Anh trên trang: *Drag and drop files here*, nút *Upload*, *… per file*, *Press Enter to apply*, *Running…* / *Stop*, *Download as CSV* | Chữ cố định của Streamlit, không dịch được: kéo thả file vào khung hoặc bấm *Upload* để chọn file (*… per file* = dung lượng tối đa mỗi file); *Press Enter to apply* = bấm Enter để nhận giá trị ô; *Running…* / *Stop* ở góc trên phải là trang đang vẽ lại, không phải nút dừng bước (dừng bước dùng **⏹ Dừng**); *Download as CSV* tải bảng đang xem |
| Chế độ kho, Bước 0 báo ⚠ "… file/thư mục trùng tên trong cùng thư mục trên kho" | Trên kho có hai file (hoặc hai thư mục) cùng tên ở cùng chỗ; app chỉ đọc bản tải lên sớm nhất, bản kia bị bỏ qua. Gửi danh sách trong thông báo cho quản trị để giữ bản đúng, bỏ bản kia, rồi chạy lại Bước 0 |
| Chế độ kho: dưới nút **⬇ Tải về** hiện chữ đỏ "Failed to generate file for download" | App không đọc được kết quả từ kho (mất mạng, đăng nhập hết hạn — xem thanh bên): bấm **↻ Đọc lại kho** rồi bấm Tải về lại, hoặc bấm **Mở trên Drive** để tải trên trình duyệt |
| "Kho đã dùng …%" / "Kho gần đầy" (Sẵn sàng? ❌, bộ chạy báo `… KHÔNG đẩy (kho từ 95%)`; tải lên báo `Không tải lên kho được: Kho gần đầy …`; Tham gia OCR dừng `… máy này dừng, không nhận hồ sơ mới …`) | Báo quản trị (nâng gói lưu trữ hoặc dọn `_cu_*`, thùng rác). Từ 95 % kết quả giữ ở máy: dọn xong bấm **⬆ Đẩy tiếp lên kho**; file chưa tải thì tải lại; Tham gia thì chạy lại (hồ sơ đã xong vẫn ở trên kho) |
| Log chạy trên kho: `[kho] ⚠ Không siết được quyền vùng tạm …` | Ổ chứa vùng tạm không hỗ trợ phân quyền (USB, ổ định dạng exFAT/FAT32): bước vẫn chạy bình thường. Máy có nhiều tài khoản Windows dùng chung thì báo quản trị đặt vùng tạm về ổ NTFS (mặc định `C:\GTDD_TAM`) |
| "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" | Mất mạng giữa chừng: có mạng lại thì bấm **⬆ Đẩy tiếp lên kho** |
| Đẩy tiếp báo `<lần chạy> đang chạy ở tiến trình khác trên máy này (PID …) — không đẩy tiếp` | Lần chạy đó (mở ở cửa sổ dòng lệnh) chưa xong: chờ nó xong, nó tự đẩy kết quả |
| Tham gia OCR dừng: `Phiên … vừa được tiếp nhận lại trên kho … máy này dừng` | Có người **Ép chạy lại** phiên lúc máy này đang chờ: chạy lại **Tham gia** để làm phiên mới |
| Lưu bảng báo "khóa trùng trong bảng — sửa trên Sheet trước" | Google Sheet có hai dòng cùng khóa (cùng ID dòng / Mã tờ-thửa): mở Sheet, xóa dòng thừa rồi lưu lại |
| Log bộ chạy: `⚠ Bảng TRANG_THAI: phiên …: Khóa "…" trùng trong bảng …` | Bảng có hai dòng cùng phiên (thêm tay trên web, hoặc hai máy cùng thêm trước 29/10/2026 — nay máy thêm dòng mới trong khóa ngắn nên không còn): xóa dòng thừa trên Google Sheet TRANG_THAI của địa bàn (bảng chỉ để xem nhanh, bước vẫn xong) |
| Trang Bản đồ (chế độ kho): rời ô cập nhật thửa quay lâu rồi báo `Google Sheets quá hạn mức (429 …) … chờ khoảng một phút rồi sửa lại ô` | Cả nhóm vượt số lượt đọc/ghi Google Sheets mỗi phút (60/người, 300 cả nhóm): ô đó chưa lưu — chờ khoảng một phút rồi sửa lại ô; nhiều người cùng nhập thì giãn ra |
| Lưu bảng báo "đã được sửa ở trình duyệt" | Người khác vừa sửa ô đó trên Google Sheet: ô đó không lưu. Trang Rà soát ghi cả giá trị trên Sheet lẫn giá trị bạn vừa nhập, form đã hiện giá trị trên Sheet, trạng thái (nếu vừa đổi) chưa đổi — chọn giá trị đúng rồi lưu lại |
| "Chưa có phiên nào đã tiếp nhận mà chưa tổng hợp" (chế độ Tham gia) | Một máy chạy **Tiếp nhận cho nhiều máy** trước |
| "Còn N/M hồ sơ chưa OCR xong" (Tổng hợp) | Thêm máy **Tham gia**, hoặc tích *Tổng hợp cả khi còn hồ sơ chưa OCR* |

## 7. Bảo mật

- Mọi thứ trong `data/<địa bàn>/` và `data/chuan/` chứa dữ liệu cá nhân: không sao chép ra ngoài đơn vị, không đưa lên mạng/kho mã nguồn (`.gitignore` đã chặn).
- Với OCR bằng AI, ảnh từng trang được gửi qua 9router tới nhà cung cấp GPT (đã được xác nhận ngày 22/10/2026). Muốn giữ hoàn toàn trong máy phải bật lại Tesseract trong `scripts/config.py` (chất lượng kém hơn nhiều).
- Khóa API chỉ đặt trong biến môi trường hoặc file `.secrets\khoa_api.env` (không đưa lên kho mã); không dán vào chat, tài liệu hay ảnh chụp màn hình. Lộ khóa thì tạo khóa mới trong 9router.
- Script không xóa và không ghi đè dữ liệu; **Ép chạy lại** ở Bước 4 chỉ dọn kết quả cũ sang `_cu_<thời gian>/` (bạn xóa tay khi chắc không cần); việc lưu/xóa hồ sơ theo quy định đơn vị.
- Chế độ kho: dữ liệu cá nhân nằm trên Google Drive của tài khoản kho (đã được phê duyệt ngày 26/10/2026), chỉ người được quản trị chia sẻ địa bàn mới thấy; mỗi người đăng nhập bằng Gmail của mình nên lịch sử Drive / Google Sheet ghi đúng người sửa. Không tự chia sẻ thư mục, không tải dữ liệu từ kho ra nơi khác; máy chỉ giữ bản tạm khi chạy một bước và xóa sau khi đã kiểm trên kho.

## 8. Hỏi đáp

Câu hỏi thường gặp của người dùng app, chia theo nhóm. Đường dẫn tính từ thư mục địa bàn `data/<tỉnh>/<phường>/` (chế độ kho: cùng cây đó trên Google Drive). Lỗi khác: tra đúng câu trên màn hình trong bảng lỗi thường gặp.

### Chung

**Mỗi bước cần gì, ra gì, chạy được khi nào?**

| Bước | Cần gì (đặt ở đâu) | Ra gì (ở đâu) | Chạy được khi |
|---|---|---|---|
| **0 · Kiểm tra** (luồng Excel) | *File TDP mới* (bắt buộc), *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* trong `dau_vao/excel/`; mã phiên định dùng | Chỉ log ✓/⚠/✗, không tạo file | Luôn bấm được; có ✗ thì sửa trước khi chạy Bước 1 |
| **0 · Kiểm tra** (luồng OCR) | Thư mục bộ hoặc ZIP trong `dau_vao/ho_so_quet/` (bắt buộc); mã phiên định dùng | Log ✓/⚠/✗; tích *Sắp xếp* thì PDF rời được dời vào thư mục `<Mã>/` | Luôn bấm được; có ✗ thì sửa trước khi chạy Bước 4 |
| **1 · Phân loại** | Cùng bộ Excel đã kiểm; mã phiên mới; tên tổ dân phố | `dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` (+ `phan_loai.json`) | Đã chọn *File TDP mới* và *Tổ dân phố của phiên* |
| **2 · Sổ theo dõi** | Một phiên đã chạy Bước 1 | `theo_doi/THEO_DOI_GCN.xlsx` — một sổ cho cả địa bàn, bản cũ sao lưu ở `theo_doi/sao_luu/` | Có phiên Bước 1; sổ không đang mở trong Excel |
| **3 · Đơn Word** | Sổ theo dõi đã nhập cột vàng | `dot/<mã phiên>/bieu_mau/`: `dat_o/`, `nong_nghiep_1chu1thua/`, `nong_nghiep_1chunhieuthua/` + `LY_DO_CHUA_TAO_<mã phiên>.xlsx` | Có sổ theo dõi (khung *Sẵn sàng?* đếm số thửa đủ điều kiện) |
| **4 · OCR** | `<Mã>-GCN.pdf`, `<Mã>-GT.pdf` (hoặc ZIP) trong `dau_vao/ho_so_quet/<bộ>/`; mã phiên mới | `dot/<mã phiên>/`: `ho_so/<Mã>/` (bản sao PDF, ảnh từng trang, dữ liệu máy đọc), `ra_soat.xlsx`, `manifest.json`, `tong_ket.json` | Máy có 9router và khóa OCR; mã phiên chưa OCR, hoặc tích *Ép chạy lại* |
| **5 · Báo cáo** | Phiên Bước 4 đã rà soát; mẫu báo cáo trong `data/templates/excel/`; LibreOffice | `dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` + `dot/<mã phiên>/log/<tên báo cáo>_kiem.json` | Mọi dòng đạt chuẩn, hoặc chọn chế độ *Tách* |
| **Bản đồ** | File `.dgn` bản đồ địa chính: chọn ở trang Bản đồ, hoặc chép vào `dau_vao/ban_do/<bộ>/` | `ban_do/<bộ>/<tờ>.json`; cập nhật thửa nhập trên trang ghi vào `ban_do/CAP_NHAT_THUA.xlsx` | Máy có MicroStation V8i (chỉ để đọc .dgn; xem tờ đã đọc thì không cần) |

**Hai luồng là gì, bắt đầu ở trang nào?** *Luồng Excel đất đai* (trang **Chạy bước Excel**: 0 → 1 → 2 → 3, kèm trang Sổ theo dõi và Bản đồ) đi từ Excel của tổ tới đơn đăng ký Word. *Luồng hồ sơ quét* (trang **Chạy bước OCR**: 0 → 4 → 5, kèm trang Rà soát OCR) đi từ PDF quét GCN và CCCD tới báo cáo Excel. Hai luồng độc lập; số bước giữ theo tên script nên khớp với log.

**Địa bàn, tổ dân phố, phiên khác nhau thế nào?** *Địa bàn* là tỉnh / phường (thư mục `data/<tỉnh>/<phường>/`, chọn ở thanh bên). *Tổ dân phố* (TDP) là đơn vị làm hằng ngày trong địa bàn (ô *Tổ dân phố* ở thanh bên). *Phiên* là một mã dùng chung các bước của một luồng: luồng Excel mỗi TDP một phiên (Bước 1–3), luồng OCR mỗi bộ hồ sơ quét một phiên (Bước 4–5); mọi kết quả của phiên nằm trong `dot/<mã phiên>/`. Trước 24/10/2026 phiên gọi là *đợt*, nên thư mục vẫn tên `dot/`.

**Đặt mã phiên thế nào?** Ô *Mã phiên đang làm* trên cùng trang Chạy bước: chọn phiên đã có, hoặc chọn **＋ Phiên mới…** rồi gõ mã ở ô *Mã phiên mới* (chữ, số, gạch dưới / gạch ngang; mặc định `phien_<ngày>` ở cả hai trang Chạy bước); phiên đã có của luồng này thì chọn trong ô, đừng gõ lại. Bước 1 (trang Excel) và Bước 4 (trang OCR) chạy cùng ngày với mã mặc định thì dùng chung thư mục `dot/phien_<ngày>/` — được: hai luồng không đè kết quả của nhau, phiên đó hiện ở cả hai trang; muốn tách thì gõ mã khác (ví dụ `phien_<ngày>_ocr`). Mã là tên một thư mục: không dùng `/ \ : * ? " < > |`, không phải `.` / `..` (ngày gõ `29-10`, không gõ `29/10`) — gõ sai thì app báo đỏ ngay dưới ô và chưa cho chạy. Chạy xong một bước với **＋ Phiên mới…** thì ô tự chuyển sang phiên vừa chạy (không cảnh báo ghi đè chính kết quả vừa tạo). Mỗi trang Chạy bước chỉ liệt kê phiên của luồng mình.

**Bước 0 có sửa gì không? ✓ ⚠ ✗ nghĩa là gì?** Bước 0 chỉ đọc; việc duy nhất nó ghi là dời PDF rời vào thư mục `<Mã>/` khi tích *Sắp xếp* (giữ tên và nội dung file). ✓ đạt; ⚠ cảnh báo, vẫn chạy tiếp được; ✗ lỗi phải sửa trước khi chạy bước sau.

**Chương trình có xóa hay ghi đè dữ liệu không?** Không xóa. File trong `dau_vao/` không bị sửa (trừ *Sắp xếp*); *Ép chạy lại* ở Bước 4 dời kết quả cũ sang `dot/<mã phiên>/_cu_<thời gian>/`; Bước 3 dời đơn cũ sang `bieu_mau/_cu_<giờ>/`; sổ theo dõi và bảng rà soát được sao lưu trước mỗi lần ghi; Bước 5 mỗi lần xuất một file mới. Riêng Bước 1 chạy lại với mã phiên đã có kết quả thì ghi đè kết quả phân loại của phiên đó (giao diện cảnh báo trước; chế độ kho, máy khác vừa chạy Bước 1 cùng mã phiên thì lúc bấm **▶ Chạy** app kiểm lại kho, báo *sẽ bị ghi đè … chưa chạy* — bấm lần nữa nếu vẫn muốn; bấm Dừng giữa chừng thì kết quả cũ còn nguyên) — nên dùng mã mới. Thư mục `_cu_…` bạn xóa tay khi chắc không cần.

**Một lúc chạy được mấy việc?** Một việc cho cả ứng dụng, kể cả việc của luồng kia: trang báo "Đang chạy … — xem/dừng ở trang Chạy bước …" và khóa nút Chạy. Đóng cửa sổ đen là tắt giao diện, việc đang chạy cũng dừng.

**Làm sao biết đang ở bước nào, còn thiếu gì?** Thanh bước của trang Chạy bước (✓ đã có kết quả, ● dở dang, ○ chưa chạy) và khung *Sẵn sàng?* (kiểm trực tiếp trên dữ liệu). Xem toàn cảnh: `python -X utf8 scripts/tinh_trang.py` in tình trạng từng bước kèm lệnh cho bước kế tiếp và lưu `data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md` để gửi tổ.

**Log và lịch sử chạy ở đâu?** Trang Chạy bước: mục **Log** (lọc *Chỉ cảnh báo & lỗi*, tải .log) và **Lịch sử chạy** (20 lần gần nhất); file log nằm ở `data/_he_thong/log_giao_dien/`.

**Báo `Permission denied`, "đang mở trong Excel" hay "file đã bị sửa ngoài"?** File đang mở trong Excel hoặc vừa được sửa ở chỗ khác: đóng Excel, bấm **↻ Đọc lại**, rồi lưu / chạy lại. Đừng mở sổ theo dõi hay bảng rà soát trong Excel khi đang sửa trên web. Sổ theo dõi chỉ báo khi đúng ô bạn đang sửa bị ghi ở chỗ khác (câu báo nêu thửa và cột); Rà soát OCR báo cả khi tab khác vừa lưu bảng — giá trị đang gõ còn trên form tới khi bấm **↻ Đọc lại**.

**Dữ liệu có rời khỏi máy không?** OCR: ảnh từng trang GCN / CCCD được gửi qua 9router tới nhà cung cấp GPT (đã xác nhận 22/10/2026). Chế độ kho: dữ liệu nằm trên Google Drive của tài khoản kho, chỉ người được chia sẻ địa bàn mới thấy. Không sao chép dữ liệu ra ngoài đơn vị.

**Cài app lên máy mới thế nào? Có cần cài Python không?** Không cần Python hay mã nguồn: quản trị gửi file `BaNin_<ngày>_<mã>.zip`. Cài **LibreOffice** một lần, giải nén ZIP vào ổ `C:\` (được thư mục `C:\BaNin`, đường dẫn không dấu), bấm đúp `C:\BaNin\chay_giao_dien.bat`, mở **http://127.0.0.1:8501** rồi đăng nhập Gmail. Bản cài này chạy sẵn chế độ kho Drive và không có trang Quản trị kho: trước khi đăng nhập, gửi Gmail của bạn cho quản trị để được cho phép đăng nhập và chia sẻ địa bàn. Có bản mới: tắt giao diện, giải nén bản mới đè lên `C:\BaNin` — giữ nguyên thư mục `.secrets` (đăng nhập) và `data`. Bản đang dùng ghi trong `C:\BaNin\PHIEN_BAN.txt`; lệnh dòng lệnh trên máy này dùng `python\python.exe` thay cho `python`.

### Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)

**Excel của tổ cần những gì?** Đặt vào `dau_vao/excel/`, giữ nguyên tên; mỗi tổ tối đa ba file: *TDP mới* (bắt buộc, ưu tiên khi trùng thửa), *TDP cũ để gộp* và *Tổng hợp thửa đã xử lý* (nếu tổ có). File TDP: sheet đầu tiên có đủ các cột `Xã 2 cấp`, `Xã 3 cấp`, `Số tờ bản đồ`, `Số thứ tự thửa đất`, `Thông tin chủ`, `Địa chỉ thửa đất chi tiết`, `Diện tích`, `Mã loại đất`; có cột `Tên chủ`, `Đã thu hồi` thì được dùng. File đã xử lý: sheet `BIEU 01` (đổi được ở ô sheet đi kèm), có cột `Số hiệu tờ trên bản đồ địa chính` và `Số thứ tự thửa trên bản đồ địa chính`. Nhận `.xlsx`, `.xlsm`; `.xls`, `.ods` được LibreOffice chuyển trước. Tên cột xuống dòng, thừa khoảng trắng hay có dòng tiêu đề phía trên thì máy vẫn nhận. Đặt tên file kiểu `TDP <tên>_1.xlsx` thì Bước 1 tự gợi ý tên TDP.

**Bước 1 gộp, lọc, phân loại thế nào?** Theo thứ tự:

1. *Khóa thửa* = số tờ + số thửa (cột `Số tờ bản đồ`, `Số thứ tự thửa đất`), chuẩn hóa để `47` = `47.0` = `047`.
2. *Gộp*: thửa có ở cả file mới và file cũ → giữ dòng của file mới; trùng trong cùng một file → giữ dòng đầu; mỗi cặp trùng ghi ở sheet `Khác biệt trùng khóa` kèm chỗ khác (chủ, diện tích, mã đất, thu hồi). Dòng thiếu số tờ hoặc số thửa vẫn giữ và kèm vào `Cần rà soát`.
3. *Lọc thu hồi*: `Đã thu hồi` = 1 → loại. Sheet đầu không có cột này thì lấy cờ từ sheet con cùng file; không sheet nào có thì log ⚠ và file đó chưa được lọc thu hồi. Giá trị lạ (khác 1, không trống) không loại mà đưa vào `Cần rà soát`.
4. *Tách đất UBND*: tên chủ có chữ "UBND" → sheet `Đất UBND`. Tên chủ lấy cột `Tên chủ` (tổ ghi) trước, trống thì `Thông tin chủ` (bản đồ địa chính).
5. *Lọc thửa đã xử lý*: thửa có trong file tổng hợp đã xử lý (so theo số tờ / số thửa bản đồ địa chính) → loại, liệt kê ở `Đã xử lý - loại`.
6. *Phân loại* theo mã đất đầu tiên: `ONT`, `ODT`, `OTC` → Đất ở; mã nông nghiệp (`LUA`, `CLN`, `HNK`, `NTS`…) → Nông nghiệp; còn lại → `Đất khác`. *Có chủ* = ô tên chủ không trống. Mã ghép (`ODT+CLN`) xếp theo mã đầu và kèm vào `Cần rà soát`; mã trống hoặc ngoài danh mục cũng vậy.

Kết quả `PHAN_LOAI_DAT.xlsx`: `TỔNG HỢP` (mọi thửa còn phải làm), `Đất ở - Có chủ`, `Đất ở - Chưa có chủ`, `NN - Có chủ`, `NN - Chưa có chủ`, `Đất UBND`, `Đất khác`, `Cần rà soát` (kèm lý do; các dòng này vẫn nằm trong sheet phân loại), `Khác biệt trùng khóa`, `Đã xử lý - loại`. Không có file cũ thì bỏ bước gộp; không có file đã xử lý thì không lọc thửa đã xử lý (log cảnh báo).

**Tên tổ dân phố ở Bước 1 để làm gì?** Ghi vào cột `TDP` của kết quả và sổ theo dõi, và là phạm vi của ô *Tổ dân phố* ở thanh bên (Bản đồ, Cần quy chủ, đối chiếu chỉ tính TDP đó). App gợi ý từ tên file `TDP <tên>_1.xlsx` (bỏ hậu tố bản sao như `_1`, `(1)`, năm); không suy được thì phải chọn hoặc gõ — nút Chạy chỉ bật khi đã có.

**Sổ theo dõi (Bước 2) có làm mất phần đã nhập không?** Không. Sổ có một dòng cho mỗi thửa (theo mã tờ-thửa) và dùng chung mọi phiên, mọi TDP của địa bàn. Cột **xanh** (A–M, có cột TDP) là dữ liệu máy lấy từ Bước 1 — không sửa; cột **vàng** (N–AI) là phần người nhập kết quả điều tra (có dropdown). Chạy lại Bước 2: giữ nguyên mọi dòng và mọi ô vàng đã nhập, chỉ thêm thửa mới và điền TDP còn trống; nguồn thay đổi (chủ, diện tích khác, thửa của TDP đó không còn trong nguồn) không ghi đè mà ghi vào sheet `Xung đột nguồn`; bản cũ tự sao lưu ở `theo_doi/sao_luu/`. Lưu trên trang Sổ theo dõi (hay trong Excel) đúng lúc Bước 2 đang chạy cũng không mất: Bước 2 thấy sổ vừa đổi thì đọc lại rồi ghép lại. Cột `Kiểm tra` tự cảnh báo khi nhập thiếu nhất quán.

**Nhập sổ theo dõi ở đâu?** Trang **Sổ theo dõi**: lọc thửa (ô **Tìm** không cần gõ dấu: `pham van sac` cũng tìm ra `Phạm Văn Sắc`), sửa các cột nhập tay ngay trong bảng (vàng trong file Excel; trên trang không tô màu), bấm **Lưu vào sổ theo dõi** (sao lưu trước, giữ công thức và dropdown). Ô đã sửa giữ nguyên khi đổi lọc, gõ Tìm hay sang trang — dòng vàng *Còn n thửa chưa lưu* ngay trên bảng; Lưu ghi hết, kể cả thửa đang bị lọc khuất; **↻ Đọc lại** bỏ các ô chưa lưu. Hoặc mở `THEO_DOI_GCN.xlsx` bằng Excel, sheet `THEO DÕI` — nhưng không mở cùng lúc với trang web. Chế độ kho: sổ là Google Sheet, nhiều người sửa cùng lúc được.

**Khi nào một thửa được in đơn (Bước 3)?** Khi đủ cả ba:

- *Xác minh chủ* = Đã xác minh, *Tình trạng cấp GCN* = Chưa cấp, *Đồng sử dụng* = Không;
- có *Chủ sử dụng xác minh*, *Số CCCD*, *Địa chỉ thường trú*, số tờ, số thửa, diện tích, địa chỉ thửa và mã loại đất;
- là đất ở hoặc đất nông nghiệp; đất ở phải mã `ONT` hoặc `ODT` (mã ghép thì tách trước).

Đất ở: mỗi thửa một đơn (`dat_o/`). Đất nông nghiệp gom theo số CCCD: chủ có một thửa → `nong_nghiep_1chu1thua/`, nhiều thửa → một đơn trong `nong_nghiep_1chunhieuthua/`; cùng CCCD mà khác tên thì không in, ghi lý do. Thửa chưa đủ điều kiện được liệt kê kèm lý do trong `LY_DO_CHUA_TAO_<mã phiên>.xlsx` — bổ sung ở sổ theo dõi rồi chạy lại. Máy không tự điền thời điểm sử dụng, nguồn gốc, thời hạn: chỉ lấy từ sổ.

**Bước 3 in đơn cho TDP nào?** Cho mọi thửa đủ điều kiện trong sổ theo dõi của cả địa bàn (sổ dùng chung mọi TDP); đơn ghi vào `dot/<mã phiên>/bieu_mau/` của phiên đang chọn.

**Chạy lại Bước 3 thì đơn cũ đi đâu?** Đơn đã có mà lần này không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) được dời sang `bieu_mau/_cu_<giờ chạy>/`, không xóa — thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại; đừng in đơn trong `_cu_…`. Đơn cùng tên mà bạn đã sửa tay trong Word (chữ khác bản vừa sinh; chỉ khác ngày lập thì không tính) cũng được dời vào đó trước khi ghi đơn mới (chạy trên kho thì không: đơn trên Drive được thay bằng bản mới, bản đã sửa còn trong lịch sử phiên bản của Drive) — muốn sửa nội dung đơn thì sửa ở sổ theo dõi. Đơn đã ký lưu vào `dau_vao/bieu_mau_da_ky/`.

**Bước 0 hoặc Bước 1 báo `thiếu cột bắt buộc`?** So phần `cột đọc được: […]` trong log Bước 0 với danh sách cột ở câu "Excel của tổ cần những gì?", sửa tên cột trong Excel rồi chạy lại.

**Log báo `KHÔNG tìm thấy cột "Đã thu hồi"`?** Không sheet nào của file có cột này: Bước 1 chưa lọc thu hồi cho file đó — xử lý tay các thửa đã thu hồi.

**Bước 1 báo `Không suy được tên tổ dân phố`?** Chọn hoặc gõ tên ở ô *Tổ dân phố của phiên* (dòng lệnh: thêm `--tdp "<tên>"`).

**Bước 0 / Bước 1 đứng mãi ở `Đọc file nguồn`?** Dòng cuối log `đang đọc…` là đang nạp file lớn — chờ thêm; `LibreOffice đang chuyển …` là file `.xls` / `.ods` hoặc công thức chưa có giá trị, máy chờ tối đa 5 phút rồi báo ✗. Treo thì kết thúc `soffice.exe` trong Task Manager rồi chạy lại; nhanh nhất là mở file bằng Excel, **Lưu dưới dạng .xlsx**.

**Bước 3 báo chưa có sổ theo dõi?** Chạy Bước 2 trước (cần một phiên Bước 1).

### Luồng hồ sơ quét (Bước 0, 4, 5, Rà soát OCR)

**Quét và đặt tên file thế nào?** Mỗi hồ sơ tối đa hai PDF: `<Mã>-GCN.pdf` (mọi trang GCN, kể cả trang biến động) và `<Mã>-GT.pdf` (CCCD / CMND hai mặt của mọi người có tên trên GCN). *Mã* là số phát hành GCN đúng như trên giấy, giữ số 0 đầu và khoảng trắng. Trước loại giấy dùng `-`, `_` hoặc khoảng trắng; ghi chú sau loại giấy vẫn nhận nhưng có cảnh báo; loại khác `GCN` / `GT` (`-GTN`, `-CT`…) bị bỏ qua và liệt kê ở sheet *File bỏ qua*. Hồ sơ thiếu một loại giấy vẫn xử lý phần có (dòng đỏ để bổ sung).

**Đặt file quét ở đâu?** Chép cả bộ vào một thư mục bộ `dau_vao/ho_so_quet/<bộ>/`. PDF rời hay đã xếp theo `<Mã>/` đều được — Bước 0 (tích *Sắp xếp*) và Bước 4 tự xếp; ZIP cũng được (ZIP chứa đường dẫn bất thường bị từ chối). Chế độ kho: tải lên qua app.

**Bước 0 của luồng này kiểm gì?** Khóa OCR (máy có OCR được không), LibreOffice, tên file PDF, file nằm nhầm thư mục của hồ sơ khác, PDF không mở được (nêu tên từng file — Bước 4 sẽ không OCR file đó, xin lại bản quét), hồ sơ đủ GCN + GT, tổng số trang và ước thời gian OCR, mã phiên đã có kết quả OCR chưa.

**Máy nào chạy được OCR?** Chỉ máy có **9router** (`http://localhost:20128/v1`) và khóa `NINE_ROUTER_API_KEY` (quản trị đặt một lần trong `.secrets\khoa_api.env`) — hiện là máy của người phụ trách OCR. Máy khác không OCR: nút chạy OCR ở đó bị khóa kèm lời giải thích; máy đó vẫn kiểm tra, rà soát và chạy Bước 1–3, 5. Tesseract (OCR ngay trong máy) đang tắt nên không có cách OCR khác.

**Bước 4 làm gì với mỗi hồ sơ?**

1. Tiếp nhận: kiểm tên file, lấy mã hồ sơ theo tên file, chép PDF vào `dot/<mã phiên>/ho_so/<Mã>/` (PDF nguồn không bị sửa); file tên sai sang `ho_so/_bo_qua/`.
2. Dựng ảnh từng trang, dò hướng (hỏi model bằng ảnh nhỏ) và xoay thẳng.
3. Đọc chữ bằng AI qua 9router (mỗi file gửi 4 trang cùng lúc); dòng ngày ký và số vào sổ viết tay trên GCN được đọc thêm một lượt riêng — hai lượt khác nhau thì ô tô vàng kèm ghi chú.
4. Trích thông tin: trên GCN số phát hành, ngày cấp, số vào sổ, chủ, tờ / thửa, diện tích, loại đất, địa chỉ thửa, biến động; trên thẻ họ tên, số định danh, ngày sinh, giới tính, thường trú (mỗi thẻ tách riêng, hai mặt của một người ghép lại).
5. Ghép người với thửa (câu dưới), đổi địa chỉ thửa sang 2 cấp và tra mã xã theo phường sau sáp nhập, tính tờ / thửa bản đồ địa chính (V/W) từ tờ / thửa trên GCN.
6. Lập bảng rà soát `ra_soat.xlsx`, tô màu từng dòng.

Trang AI không đọc được (hết 75 giây dù đã thử lại với ảnh nhỏ, hoặc hết hạn mức) thì hồ sơ đó ghi **"Chưa OCR xong"** và log có dòng đỏ `✗`.

**Máy ghép người với thửa thế nào?** Thẻ (GT) là nguồn định danh, GCN cho biết ai là chủ thửa nào. Mỗi người trên thẻ được khớp với chủ trên GCN theo tên; tên trên GCN đọc méo thì khớp theo số giấy tờ (CMND 9 số khớp 9 số cuối CCCD); tên lệch một ký tự (Võ / Vũ) vẫn ghép nhưng có ghi chú để xem ảnh. Mỗi người × mỗi thửa trên GCN là một dòng (GCN hai người, hai thửa → 4 dòng). Chủ trên GCN không có thẻ → dòng *Trên GCN, thiếu GT*; thẻ không thấy tên trên GCN → dòng *Chỉ có GT, chưa thấy tên trên GCN*; thẻ không đọc được số → dòng riêng. GCN có chuyển quyền (tặng cho, thừa kế, chuyển nhượng) mà thẻ là của người nhận thì chủ cũ không lập dòng, chỉ ghi chú. Thửa gốc "tách ra từ thửa …" không sinh dòng.

**Màu dòng trong bảng rà soát nghĩa là gì?** Đỏ ưu tiên hơn xanh, xanh hơn vàng. 🔴 **Đỏ**: thiếu GCN hoặc GT, trang chưa OCR xong, người không có thẻ, thẻ không đọc được số, hoặc không đọc ra thông tin nào. 🟢 **Xanh**: GCN và thẻ không khớp (tên, số giấy tờ cùng loại) hoặc GCN có chuyển nhượng / thừa kế / tặng cho — xác minh chủ hiện tại. 🟡 **Vàng**: thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc. Không màu: máy không thấy vấn đề, vẫn phải đối chiếu. Cột G *Vấn đề tự phát hiện* (chip vàng trên trang Rà soát OCR) nói cụ thể cần nhìn gì.

**Thế nào là rà soát xong một dòng, thế nào là đạt chuẩn?** Đối chiếu với ảnh, sửa thẳng ô sai, đặt *Trạng thái rà soát* = **Đã kiểm** (hoặc **Loại bỏ** với dòng trùng, thẻ rác). Dòng **đạt chuẩn** = Đã kiểm **và** đủ bốn cột C (số phát hành), D (ngày cấp), I (số định danh), J (ngày sinh). Ngày nhập `dd/mm/yyyy`; giá trị `0`, "không rõ" hay phỏng đoán không tính là có.

**Bước 5 xuất báo cáo thế nào, chế độ Tách là gì?** Bước 5 lấy bảng rà soát (giá trị người kiểm sửa là giá trị cuối), điền vào mẫu báo cáo thu thập (giữ nguyên mẫu), ghi mọi ô đã sửa khác máy đọc (`cũ → mới`) cùng ghi chú vào sheet `DoiChieu`, rồi tính lại công thức bằng LibreOffice và kiểm. Dòng *Loại bỏ* không vào báo cáo (chỉ liệt kê ở `DoiChieu`). Hai chế độ: *Chỉ xuất khi mọi dòng đạt chuẩn* (mặc định) — còn dòng chưa đạt thì dừng, không tạo file và báo số dòng; *Tách: dòng chưa đạt sang sheet riêng* — dòng đạt chuẩn vào báo cáo, dòng chưa đạt sang sheet `Chưa đạt chuẩn` kèm lý do; rà soát nốt rồi xuất lại để đưa vào.

**Báo cáo nằm ở đâu, xuất lại có đè không?** `dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx`; mỗi lần xuất một file mới, không đè file cũ. Dòng cuối log phải là **BÁO CÁO ĐẠT KIỂM CÔNG THỨC** (kết quả kiểm ở `dot/<mã phiên>/log/<tên báo cáo>_kiem.json`); báo CHƯA ĐẠT thì đọc lý do, không bàn giao.

**Bàn giao gồm những gì?** File báo cáo và thư mục `dot/<mã phiên>/ho_so/` (mỗi hồ sơ một thư mục có PDF gốc); nén cả thư mục phiên nếu cần gửi. Sau đó cập nhật kết quả xác minh vào sổ theo dõi bằng tay, ghi nguồn.

**Phiên đã OCR rồi, muốn chạy lại?** Tích **Ép chạy lại** ở Bước 4: kết quả OCR cũ (kể cả bảng rà soát đã kiểm) dời sang `dot/<mã phiên>/_cu_<thời gian>/` rồi OCR lại từ đầu — không xóa gì; kết quả Bước 1, 3 giữ nguyên. Hoặc đặt mã phiên mới. Chỉ vài hồ sơ "Chưa OCR xong" thì chép PDF của các hồ sơ đó ra một thư mục bộ riêng và chạy Bước 4 với mã phiên mới, không OCR lại cả phiên.

**Chế độ "Chỉ tạo lại bảng rà soát" dùng khi nào?** Khi cần dựng lại bảng rà soát từ kết quả OCR đã có — không OCR lại, không tốn hạn mức. Phiên đã có `ra_soat.xlsx` thì bảng mới ghi thành `ra_soat_moi_<giờ>.xlsx`, bảng đang rà soát không bị đè.

**OCR mất bao lâu?** Giao diện ước thời gian trước khi chạy; cả phiên khoảng 3 800 trang mất 2–3 giờ. Số hồ sơ song song mặc định bằng số nhân CPU, mỗi hồ sơ gửi 4 trang cùng lúc; log báo 429 (dịch vụ quá tải) thì giảm. Bộ lớn nên thử trước 3–5 hồ sơ với mã phiên thử riêng.

**Làm sao biết OCR tốt lên hay xấu đi?** Chấm điểm theo bộ chuẩn: trang **Chạy bước OCR**, Bước 4 chế độ *Chấm điểm theo bộ chuẩn* → chọn *Phiên cần chấm* → **▶ Chạy** (dòng lệnh: `python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>`) → `dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, dòng sai lệch). Chỉ việc lập bộ chuẩn (một lần, từ bảng rà soát đã kiểm) là bằng dòng lệnh, ở chế độ máy: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "<ra_soat đã kiểm>.xlsx"`; chế độ kho thì nhờ quản trị đưa bộ chuẩn lên.

**Báo "Chưa có khóa OCR" hoặc máy không gọi được model OCR?** Ở máy OCR: kiểm 9router đang chạy và khóa đã đặt trong `.secrets\khoa_api.env`, rồi mở lại giao diện. Ở máy khác: bình thường — máy đó không OCR, chỉ rà soát và chạy Bước 1–3, 5.

**Báo `Đã có kết quả OCR cho phiên …`?** Phiên này đã OCR: tích *Ép chạy lại* hoặc đặt mã phiên mới (xem câu "Phiên đã OCR rồi, muốn chạy lại?").

**Log có `✗ HẾT HẠN MỨC 9router`?** Combo hết hạn mức; các trang nêu tên ghi "Chưa OCR xong". Xem Quota Tracker trên dashboard 9router, đợi mở lại hoặc thêm model vào combo, rồi OCR lại các hồ sơ đó với mã phiên mới.

**Bước 4 báo `✗ … lỗi khi OCR` / `N hồ sơ lỗi khi OCR`?** Một hồ sơ (PDF hoặc ảnh hỏng…) không OCR được; các hồ sơ khác vẫn OCR xong, bảng rà soát và tổng kết vẫn ghi, hồ sơ lỗi có một dòng đỏ *Chưa OCR xong*. Rà soát các hồ sơ khác như thường; sửa / xin lại PDF của hồ sơ lỗi rồi chạy Bước 4 riêng hồ sơ đó với mã phiên mới, ở phiên này đặt *Loại bỏ* cho dòng Chưa OCR xong. Nhiều hồ sơ cùng báo `BrokenProcessPool: tiến trình con bị ngắt …` thì thường không phải lỗi file (máy thiếu RAM khi chạy song song): giảm *Hồ sơ xử lý song song* rồi chạy lại các hồ sơ đó với mã phiên mới.

**File không được OCR, nằm trong *File bỏ qua*?** Tên sai quy cách (`-GTN`, thiếu mã, không phải PDF): đổi tên đúng `<Mã>-GCN.pdf` / `<Mã>-GT.pdf` rồi chạy phiên bổ sung với mã phiên mới.

**Bước 5 báo `Còn N dòng chưa đạt chuẩn`?** Rà soát nốt (đặt Đã kiểm, điền đủ C, D, I, J), hoặc xuất ở chế độ *Tách*. Câu có thêm `Trạng thái rà soát không hợp lệ: "…" ở <ID dòng>` thì ô trạng thái của dòng đó bị dán đè / gõ ngoài danh mục: chọn lại *Đã kiểm* / *Loại bỏ* trong ô.

**Bước 5 báo `Không thấy mẫu …` hoặc `Mẫu không đạt …`?** Mẫu báo cáo `BaoCao_ThuThap_OCR_mau_trang.xlsx` (bản trắng, không có dữ liệu người dân) đi kèm phần mềm trong `data/templates/excel/`: thiếu file, hoặc mẫu bị sửa sheet, tiêu đề hay công thức thì chép lại file này từ bộ cài.

**Báo `Không tìm thấy LibreOffice`?** Cài LibreOffice: thiếu nó báo cáo vẫn tạo nhưng bị đánh dấu chưa đạt kiểm công thức, và Bước 1 không đọc được `.xls`.

### Bản đồ

**Trang Bản đồ đọc file .dgn thế nào?** Máy phải cài MicroStation V8i (chỉ để đọc .dgn; xem tờ đã đọc thì không cần). Chọn file `.dgn` (bản đồ địa chính MicroStation / gCadas) ở khối **File bản đồ (.dgn) của địa bàn** là tự đọc; file chép tay vào `dau_vao/ban_do/<bộ>/` hiện trong bảng file của khối, bấm **Đọc N file cần đọc**. Máy mở MicroStation ngầm, lấy các đoạn ranh và nhãn chữ → dựng đa giác thửa từ mạng ranh (level ranh = level có nhiều đoạn nhất) → ghép nhãn trong từng thửa thành số thửa, loại đất, diện tích, chủ, địa chỉ (chữ TCVN3 đổi sang Unicode) → đổi tọa độ VN-2000 sang WGS84 → ghi `ban_do/<bộ>/<tờ>.json`. Mỗi tờ vài giây; file tổng nhiều tờ (có khung "TỜ SỐ N") tự tách từng tờ. Lúc đọc, khối ghi đang đọc những file nào, dải pha và một câu nói đang làm gì (thanh tiến độ chỉ khi đếm được); xong thì hiện câu kết quả (số tờ, thửa, cảnh báo), file / tờ lỗi kèm cách xử lý, khung **Log** gọn có *Log đầy đủ* và **⬇ Tải file log**; đang ở trang khác thì thanh bên nhắc *Đọc bản đồ xong*. Số tờ lấy từ số đầu tiên trong tên file (`DC81.dgn` → 81); sai thì gõ số đúng vào ô **Số tờ (tùy chọn)**, chọn đúng một dòng file đó ở bảng file rồi bấm **Đọc lại 1 file đã chọn** — nút ghi *… thành tờ N* khi số sẽ áp (ô này chỉ dùng khi đọc đúng một file, không áp cho file tổng đã đọc ra nhiều tờ; đọc xong ô tự xóa). Màu thửa theo kết quả Bước 1 (có chủ, chưa có chủ, UBND…) và phần cập nhật thửa nhập ngay trên trang (đã xác minh); trang Bản đồ không cần Bước 2, 3. **Đóng MicroStation trước khi đọc**: MicroStation V8i chỉ chạy một bản trên máy — đang mở (cửa sổ của bạn, hoặc một lượt đọc khác như `xuat_ban_do_ngam.bat`) thì app không dùng chung mà báo `MicroStation đang mở trên máy này…`; lưu, đóng MicroStation (hoặc chờ lượt kia xong) rồi bấm **Đọc lại**. Không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc): bấm **⏹ Dừng** ở trang Bản đồ (rồi **Xác nhận dừng**) nếu trang còn hiện lượt đọc đang chạy, không thì tắt `ustation.exe` trong Task Manager.

**Tờ bản đồ tải lên theo phường hay theo tổ dân phố?** Theo **địa bàn** (xã / phường), không theo tổ dân phố: file .dgn nằm trong `dau_vao/ban_do/<bộ>/` của địa bàn, bên trong chỉ chia theo **bộ bản đồ** (Trước quy hoạch / Sau quy hoạch…), không có mức tổ — khối **File bản đồ (.dgn) của địa bàn** không có ô chọn tổ. Một tờ bản đồ địa chính thường chứa thửa của nhiều tổ nên tổ được áp ở mức **thửa**, không ở mức tờ: tổ của thửa lấy từ phiên Bước 1 (ô *Tổ dân phố của phiên*); chọn *Tổ dân phố* ở thanh bên thì trang Bản đồ tô màu thửa của tổ đó, thửa tổ khác tô xám "TDP khác", nhãn tờ ghi số thửa của tổ; "(cả xã)" xem toàn bộ. Làm theo tổ vẫn được: chỉ tải những tờ phủ tổ đang làm, tờ của tổ khác tải thêm sau vào cùng bộ (cùng tên thì thay file cũ); tờ hiện thửa của tổ nào là do kết quả Bước 1, không do thư mục tải lên. Xóm, thôn hay cả xã đều chỉ là tên tổ đặt cho phiên Bước 1.

**Bảng đối chiếu ở trang Bản đồ nói gì?** Bốn loại: thửa trên bản đồ mà Bước 1 không có; thửa trong Bước 1 mà bản đồ không thấy; thửa lệch loại đất hoặc diện tích giữa hai nguồn (nghi quy chủ sai số thửa); thửa có trong Bước 1 của nhiều TDP. Tải được Excel đủ bốn sheet.

**Trang Bản đồ báo `Bản vẽ không có đoạn nào làm ranh thửa được…`?** File .dgn trống, chỉ có lưới km / khung tờ, hoặc nhầm file không phải bản đồ địa chính: mở trong MicroStation kiểm tra, tải đúng file (cùng tên thì thay file cũ), đóng MicroStation rồi đọc lại.

**Trang Bản đồ báo `không đọc được <tờ>.json` hoặc `không có sheet "CAP NHAT"`?** JSON của tờ bị chép dở / sửa tay: chọn file .dgn của tờ ở khối *File bản đồ (.dgn) của địa bàn* cuối trang rồi **Đọc lại** — tờ khác vẫn xem được, cập nhật thực địa không mất. Bảng cập nhật `ban_do/CAP_NHAT_THUA.xlsx` bị đổi tên / xóa sheet khi mở trong Excel: mở file, đổi tên sheet về đúng `CAP NHAT`, lưu, đóng Excel rồi tải lại trang (trang Báo cáo ngày cũng báo cùng lỗi ở khối Số liệu hiện tại).

**Chép file .dgn thẳng lên Drive (chế độ kho) thì có tự đọc không?** Không: app chỉ tự đọc file chọn ở ô tải lên. File chép vào đúng `dau_vao/ban_do/<bộ>/` của địa bàn trên Drive hiện trong bảng file là *Chưa đọc* (bấm **↻ Đọc lại kho** nếu chưa thấy) — bấm **Đọc N file cần đọc**, hoặc bấm đúp `xuat_ban_do_ngam.bat` để đọc ngầm các file cần đọc của bộ chính (bộ khác: `xuat_ban_do_ngam.bat --bo <bộ>`; đọc xong cả lượt tờ mới lên kho). Chép vào thư mục khác (địa bàn khác, ngoài `dau_vao/ban_do/<bộ>/`) thì app không thấy. File khác `.dgn` (`.mdb`, `.bak`…) app bỏ qua.

### Kho dữ liệu chung (Google Drive)

**Chế độ kho khác chế độ máy thế nào?** Chế độ máy: dữ liệu nằm trong `data/<tỉnh>/<phường>/` của chính máy. Chế độ kho (quản trị bật trên máy): cùng cây thư mục nhưng nằm trên Google Drive dùng chung, nhiều máy, nhiều người làm trên một kho; các bảng (sổ theo dõi, bảng rà soát, kết quả phân loại, bảng cập nhật thửa) là Google Sheet. Thanh bên có khối **☁ Kho Drive**, đầu trang Chạy bước ghi "☁ kho Drive".

**Đăng nhập thế nào, bao lâu phải đăng nhập lại?** Mỗi người đăng nhập **Gmail của chính mình** trên từng máy: thanh bên → **Đăng nhập Google**, mật khẩu chỉ gõ trên trang của Google; lần đầu Google báo "chưa xác minh ứng dụng này" thì bấm **Nâng cao → Đi tới …**. Đang chờ đăng nhập mà lỡ F5 hay mở tab mới thì thanh bên vẫn báo đang chờ (có nút **Hủy đăng nhập**) — làm tiếp trên trang Google đang mở, đừng bấm đăng nhập lần nữa. Đăng nhập hết hạn sau 7 ngày → bấm **Đăng nhập lại**. Giao máy cho người khác: bấm nút đăng xuất cạnh Gmail ở thanh bên. Vì mỗi người một Gmail, lịch sử Drive và Google Sheet ghi đúng người sửa.

**Nhiều máy làm chung thì mỗi máy làm được gì?** Mọi máy đã đăng nhập: Bước 0–3, 5, rà soát OCR, sổ theo dõi, Bản đồ (đọc .dgn thì máy cần MicroStation). Bước 4 OCR: chỉ máy có 9router. Máy quản trị: thêm tạo địa bàn, chia sẻ cho Gmail và việc nền của kho (trang **Quản trị kho**).

**Khóa là gì, gặp "Đang có người giữ …" thì làm sao?** Khi chạy một bước, máy giữ khóa của việc đó (phiên Excel, sổ theo dõi, phiên OCR, bộ bản đồ…) để máy khác không chạy trùng; đang chạy thì khóa được gia hạn liên tục, máy treo thì khóa tự hết sau 10 phút. Gặp `Đang có người giữ "…": <máy> — chờ họ xong hoặc khóa hết hạn` thì chờ. Đã bấm **Dừng** hoặc máy treo: bấm **Giải phóng khóa của máy này** trên chính máy đó để người khác làm được ngay (khóa của lần chạy còn đang chạy ở cửa sổ dòng lệnh trên máy được giữ lại; muốn đẩy tiếp kết quả lần vừa Dừng thì cứ bấm **⬆ Đẩy tiếp lên kho**, không phải giải phóng trước).

**Vùng tạm là gì, có phải dọn không?** Mỗi lần chạy một bước, máy kéo đúng phần đầu vào cần dùng về một thư mục tạm trong `C:\GTDD_TAM` (chỉ tài khoản Windows của bạn đọc được), chạy bước, đẩy kết quả lên kho, kiểm đủ từng file rồi mới xóa bản tạm. Mất mạng giữa chừng thì bản tạm được giữ và thanh bên báo "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" → có mạng lại bấm **⬆ Đẩy tiếp lên kho**. Đừng tự xóa `C:\GTDD_TAM`.

**"N file của bạn chờ kho nhận sở hữu" là gì?** File bạn tạo trên kho lúc đầu thuộc Gmail của bạn và tính vào dung lượng Gmail của bạn; app đề nghị chuyển sở hữu về tài khoản kho, máy quản trị nhận 10 phút một lần nên số này tự giảm. Báo "Việc nền kho không cập nhật" hoặc file chờ quá một ngày → báo quản trị. Gmail của bạn nên còn trống ít nhất 2 GB.

**Tôi là thành viên, muốn có địa bàn mới thì làm gì?** Bấm **＋** cạnh ô Địa bàn, gõ tỉnh và phường/xã rồi bấm **Gửi yêu cầu cho quản trị**: app ghi yêu cầu (tên địa bàn và Gmail của bạn) lên kho, quản trị thấy ở trang Quản trị kho và bấm *Tạo và chia sẻ*; xong thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút (F5 để thấy ngay). Yêu cầu còn chờ thì mở lại hộp chỉ báo "đang chờ quản trị". Gmail chưa được chia sẻ kho thì không gửi được: nhắn quản trị tên địa bàn và Gmail như hộp ghi.

**Máy quản trị là máy nào, tạo địa bàn mới thế nào?** Máy quản trị là máy đã đăng nhập tài khoản kho (`python -X utf8 scripts/kho_dang_nhap.py --kho`), hoặc Gmail đang đăng nhập chính là tài khoản kho. Ở máy đó, hộp **Thêm địa bàn** (nút **＋** cạnh ô Địa bàn) có ô **Chia sẻ cho Gmail** và nút **Tạo trên kho**: tạo thư mục trên kho, cấp cho từng Gmail quyền sửa địa bàn và `_he_thong`, quyền xem `templates`, `chuan`, rồi chuyển ngay sang địa bàn mới (Gmail mới phải có trong Test users của app Google trước khi đăng nhập). Máy thành viên không tự tạo: bấm **Gửi yêu cầu cho quản trị** trong hộp; yêu cầu hiện ở đầu tab *Địa bàn & thành viên* của trang Quản trị kho, quản trị bấm **Tạo và chia sẻ** (hoặc **Từ chối**); xong thì địa bàn hiện trong ô của thành viên sau tối đa 1 phút.

**Trang Quản trị kho là gì, ai thấy?** Trang **Quản trị kho** (mục **Quản trị** ở thanh bên) chỉ có ở chế độ kho và chỉ máy quản trị dùng được — máy đã đăng nhập tài khoản kho bằng `kho_dang_nhap.py --kho`, hoặc Gmail đang đăng nhập chính là tài khoản kho; máy khác mở ra chỉ thấy lời nhắc. Năm tab: *Địa bàn & thành viên* (yêu cầu địa bàn mới của thành viên — Tạo và chia sẻ / Từ chối; ai có quyền gì, thêm / bỏ người), *Việc nền* (lần chạy gần nhất, Chạy ngay, cài / gỡ lịch, file của mọi người chờ về kho, dung lượng kho), *Khóa* (khóa đang giữ trên toàn kho, dọn khóa hết hạn), *Lịch báo cáo ngày*, *Chế độ kho* của máy này. Mọi nút ghi đều hỏi **Xác nhận**; lệnh chạy hiện log ngay đầu trang.

**Thêm hay bớt một người làm thế nào?** Ở máy quản trị, trang Quản trị kho → tab *Địa bàn & thành viên*: chọn địa bàn, gõ Gmail → **Thêm người** → **Xác nhận**: người đó được sửa địa bàn và `_he_thong`, xem `templates`, `chuan` (trọn gói như `kho_chia_se.py --them-nguoi`); rồi thêm Gmail đó vào **Test users** của app Google (Google Auth Platform → Audience) trước khi họ đăng nhập. Bớt người: chọn Gmail → **Bỏ quyền** → bấm **▶ Chạy ngay** ở tab Việc nền trước để file họ tạo đã về kho, tích *Bỏ cả quyền ở thư mục chung* nếu người đó nghỉ hẳn, rồi **Xác nhận**. Tạo địa bàn mới vẫn ở hộp **Thêm địa bàn** (nút **＋** cạnh ô Địa bàn).

**Việc nền của máy quản trị là gì, kiểm tra nó có chạy không ở đâu?** Là `kho_nhan_so_huu.py` chạy 10 phút/lần qua Task Scheduler ở máy quản trị: nhận sở hữu file mọi người đã đề nghị, làm yêu cầu bỏ đầu ra cũ, siết khóa tiêu đề Google Sheet, dọn khóa hết hạn của kho, ghi dung lượng kho cho mọi máy đọc. Tab *Việc nền* của trang Quản trị kho cho biết lịch đã cài chưa và chạy tiếp lúc nào, lần chạy gần nhất có lỗi không (log `data/_he_thong/kho_nhan_so_huu/<ngày>.log`), bao nhiêu file của ai còn chờ về kho; **▶ Chạy ngay** làm một lượt tức thì, **Cài lịch** / **Gỡ lịch** thay cho `--cai-lich` / `--go-lich`. Lịch chỉ chạy khi tài khoản Windows đó đang đăng nhập máy; thanh bên các máy báo "Việc nền kho không cập nhật" là lúc cần xem tab này.

**Đưa file lên kho thế nào?** Dùng khung **⬆ Tải … từ máy này lên kho** trên trang Chạy bước: Excel TDP ở Bước 0–1 trang Chạy bước Excel; PDF hoặc ZIP ở Bước 0 và Bước 4 trang Chạy bước OCR (gõ tên **Bộ hồ sơ**). PDF tên sai bị từ chối kèm lý do; file trùng tên đã có trên kho **không bị ghi đè** — đổi tên rồi tải lại; tên chỉ khác hoa/thường với file đã có (`HS1-GCN.pdf` / `hs1-GCN.pdf`) cũng bị từ chối, vì kéo về máy Windows hai file đè lên nhau. Luôn tải qua app, không kéo thả thẳng trên web Drive.

**Trên web Drive và Google Sheet được làm gì?** Sửa ô trong Google Sheet được, cùng lúc với app; không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc). Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → bấm **↻ Đọc lại**, xem lại rồi lưu (trang Rà soát ghi cả giá trị trên Sheet lẫn giá trị bạn vừa nhập). **Không đổi tên, di chuyển, xóa file / thư mục trên web Drive**; muốn làm lại OCR dùng *Ép chạy lại*, cần xóa thì nhờ quản trị.

**Nhiều máy cùng OCR một phiên thế nào?** Khi có từ hai máy OCR được: một máy chạy **Tiếp nhận cho nhiều máy** (đưa PDF lên kho, dựng bảng rà soát chưa có dòng), rồi mỗi máy OCR chọn **Tham gia OCR phiên đang chạy**; hồ sơ nào xong thì dòng của nó vào bảng rà soát ngay, máy xong cuối tự tổng hợp. Chi tiết ở mục Kho dữ liệu chung.

**Gặp "Gmail này chưa được chia sẻ địa bàn …" hoặc "Chỉ có quyền xem …"?** Gmail đang đăng nhập không được chia sẻ địa bàn đang làm (vừa đổi Gmail, quản trị vừa thu quyền) thì thanh bên báo và các trang dừng ở lời nhắc: chọn địa bàn khác ở ô Địa bàn, hoặc nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa (cả khi chỉ có quyền xem).

**Gặp "Kho đã dùng …%" hoặc "Kho gần đầy"?** Kho dùng từ 80 % báo vàng, từ 95 % chặn đẩy thêm: báo quản trị; kho dùng từ 95 % thì bộ chạy **không đẩy** kết quả lên kho (khung Sẵn sàng? báo ❌, kết quả giữ ở máy): quản trị dọn xong thì bấm **⬆ Đẩy tiếp lên kho**. Cũng từ 95 %: nút tải file lên kho (Excel, hồ sơ quét, .dgn, mẫu báo cáo ngày) báo đỏ và không tải file nào — dọn xong thì tải lại; máy **Tham gia** OCR dừng trước khi nhận hồ sơ mới (hồ sơ đã xong vẫn ở trên kho) — dọn xong thì bấm Tham gia lại.
