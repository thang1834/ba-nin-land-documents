"""
Nội dung trang Hướng dẫn (nghiệp vụ Scan OCR và rà soát) — Markdown thuần Python để test và dùng lại.
Viết theo logic đang chạy trong scripts/ và theo tài liệu nghiệp vụ "Hướng dẫn toàn bộ yêu cầu và thuật toán chương trình
Scan OCR" (bản 10/2026). Chỗ nào chương trình làm khác tài liệu (đã chốt với người dùng sau) thì ghi rõ.
"""

MUC = [
    ('tong_quan', '1. Quy trình một phiên'),
    ('chuan_bi', '2. Chuẩn bị: quét và đặt tên file'),
    ('thu_muc', '3. Thư mục địa bàn và phiên'),
    ('kho', '3b. Kho dữ liệu chung (Google Drive)'),
    ('buoc_0_4', '4. Chạy Bước 0 và Bước 4'),
    ('ra_soat', '5. Rà soát kết quả OCR'),
    ('quy_tac', '6. Quy tắc dữ liệu khi rà soát'),
    ('buoc_5', '7. Xuất báo cáo và bàn giao'),
    ('loi', '8. Lỗi thường gặp'),
]


def noi_dung(dia_ban='bac_ninh/viet_yen'):
    """Toàn bộ hướng dẫn dạng Markdown; `dia_ban` chỉ để điền ví dụ đường dẫn."""
    db = f'data/{dia_ban}'
    return f'''
## 1. Quy trình một phiên

Một **phiên** là một bộ hồ sơ quét được đưa vào cùng lúc (ví dụ `OCR (23-10) (N-P)`), đi qua các bước:

| # | Việc | Ai làm | Công cụ |
|---|---|---|---|
| 1 | Quét GCN và giấy tờ tùy thân, đặt tên file đúng quy cách, chép vào thư mục đầu vào của địa bàn | Người quét | Máy quét, Explorer |
| 2 | **Bước 0** kiểm tra (luồng hồ sơ quét): khóa OCR, tên file, hồ sơ đủ GCN + GT, số trang, mã phiên chưa có kết quả OCR | Người vận hành | Trang **Chạy bước OCR** |
| 3 | **Bước 4** OCR: tự xếp mỗi hồ sơ một thư mục, đọc từng trang bằng AI, trích thông tin, ghép người–thửa, lập bảng rà soát | Máy (15–60 phút/phiên) | Trang **Chạy bước OCR** |
| 4 | **Rà soát**: đối chiếu từng dòng với ảnh, sửa ô sai, đặt *Đã kiểm* / *Loại bỏ* | Người kiểm | Trang **Rà soát OCR** |
| 5 | **Bước 5** xuất báo cáo Excel theo mẫu, tự kiểm công thức | Người vận hành | Trang **Chạy bước OCR** |
| 6 | Bàn giao: file báo cáo + thư mục hồ sơ của phiên | Người vận hành | Explorer |

Nguyên tắc xuyên suốt: **máy đọc → người kiểm → mới xuất**. Giá trị OCR chưa qua người kiểm không bao giờ vào báo cáo chính thức.

## 2. Chuẩn bị: quét và đặt tên file

- Mỗi hồ sơ gồm tối đa hai file PDF: **`<Mã hồ sơ>-GCN.pdf`** (giấy chứng nhận, mọi trang kể cả trang biến động) và **`<Mã hồ sơ>-GT.pdf`** (CCCD/CMND của mọi người có tên trên GCN, mặt trước và mặt sau).
- Mã hồ sơ là **số phát hành GCN** đúng như trên giấy, giữ cả số 0 đầu và khoảng trắng: `AA 00132493-GCN.pdf`, `N 760153-GT.pdf`.
- Dấu phân cách trước loại giấy có thể là `-`, `_` hoặc khoảng trắng; sau loại giấy được thêm ghi chú (`N 760153-GCN thửa 221_1.pdf`) nhưng sẽ có cảnh báo. Loại khác `GCN`/`GT` (ví dụ `-GTN`, `-CT`, `-DDK`) **bị bỏ qua**, không OCR, và được liệt kê trong sheet *File bỏ qua* để sửa tên rồi chạy lại.
- Hồ sơ thiếu một loại giấy vẫn được xử lý phần có; dòng sẽ bị tô đỏ để người kiểm bổ sung.
- Quét rõ, thẳng trang; trang quét xoay ngang vẫn đọc được (máy tự dò hướng) nhưng chậm hơn và dễ sai hơn.
- Không đổi tên file để "ghép" hai mã gần giống nhau; mã nào đọc được trên giấy thì dùng mã đó.

## 3. Thư mục địa bàn và phiên

Mỗi địa bàn (tỉnh / phường) là một thư mục, chọn ở **thanh bên** (mặc định thu gọn thành dải biểu tượng trang ở mép trái; bấm **»** góc trên trái để mở). Dưới địa bàn là **tổ dân phố** (ô *Tổ dân phố* ở thanh bên): mỗi TDP một phiên Bước 1 (ô *Tổ dân phố của phiên* khi chạy Bước 1, gợi ý từ tên file `TDP <tên>_1.xlsx`); chọn TDP thì Bản đồ, Cần quy chủ, đối chiếu chỉ tính thửa của TDP đó, thửa TDP khác tô xám "TDP khác"; "(cả xã)" gộp tất cả. Ví dụ địa bàn đang chọn `{dia_ban}`:

```
{db}/
  dau_vao/
    excel/           Excel TDP (luồng Excel đất đai — trang Chạy bước Excel)
    ho_so_quet/      PDF quét: <bộ>/<Mã hồ sơ>/<Mã>-GCN.pdf, <Mã>-GT.pdf   ← chép file quét vào đây
    ban_do/<bộ>/     file bản đồ .dgn theo bộ (trước / sau quy hoạch)
  ban_do/<bộ>/       JSON tờ bản đồ đã đọc từ file .dgn, theo bộ (truoc_quy_hoach, sau_quy_hoach…); bo_ban_do.json: bộ chính
                     + CAP_NHAT_THUA.xlsx: cập nhật thửa nhập từ trang Bản đồ theo bộ chính (Bước 1 là nguồn; Bước 2, 3 không bắt buộc)
  theo_doi/          THEO_DOI_GCN.xlsx (dùng chung mọi phiên)
  dot/<mã phiên>/    MỌI kết quả của phiên:
    ho_so/<Mã>/        bản sao PDF + ảnh từng trang + <Mã>.json của hồ sơ đó
    ra_soat.xlsx       bảng rà soát (người kiểm sửa ở trang Rà soát OCR)
    manifest.json      danh mục file đã nhận, tình trạng từng file
    tong_ket.json      thống kê phiên (số hồ sơ, số trang, thời gian)
    bao_cao/           báo cáo Excel (Bước 5), mỗi lần xuất một file BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx
    log/               kiểm công thức (<tên báo cáo>_kiem.json), sao lưu bảng rà soát
```

- Chép file quét vào **một thư mục bộ** trong `dau_vao/ho_so_quet/` (ví dụ `OCR (23-10) (N-P)/`). PDF rời hay đã xếp theo `<Mã>/` đều được: Bước 0 và Bước 4 tự xếp.
- `dau_vao/` là thứ duy nhất bạn tự đặt vào; mọi thư mục khác do chương trình tạo và tạo lại được.
- Mở `dot/<mã phiên>/ho_so/<Mã>/` là thấy trọn một hồ sơ: PDF gốc, ảnh từng trang, dữ liệu máy đọc.
- Trước 24/10/2026 *phiên* được gọi là *đợt*; thư mục vẫn tên `dot/`, các phiên cũ dùng tiếp bình thường.

## 3b. Kho dữ liệu chung (Google Drive)

Khi quản trị bật **chế độ kho** trên máy, cây thư mục ở mục 3 nằm trên **Google Drive** thay cho `data/` của máy: mọi máy, mọi người làm trên một kho; máy chỉ giữ bản tạm trong lúc chạy một bước (kéo về → chạy → đẩy lên → kiểm → xóa bản tạm). Thanh bên có khối **☁ Kho Drive**, đầu trang Chạy bước ghi "☁ kho Drive". Các bảng (bảng rà soát, sổ theo dõi, kết quả phân loại, bảng cập nhật thửa) là **Google Sheet**.

**Đăng nhập (mỗi người, trên mỗi máy):** thanh bên → **Đăng nhập Google** → chọn **Gmail của chính bạn** (đã được quản trị chia sẻ địa bàn); mật khẩu chỉ gõ trên trang của Google. Lần đầu Google báo "chưa xác minh ứng dụng này": **Nâng cao → Đi tới …** (ứng dụng riêng của nhóm), cho phép Drive và Sheets. Chưa đăng nhập thì mọi trang (trừ Hướng dẫn) chỉ nhắc đăng nhập. Đăng nhập hết hạn sau **7 ngày** → bấm **Đăng nhập lại**. **Đăng xuất** khi giao máy cho người khác.

**Khối ☁ Kho Drive:**
- Thanh dung lượng Gmail của bạn và của kho; kho từ 80 % báo vàng, từ 95 % báo đỏ và chặn đẩy thêm → báo quản trị.
- "N file của bạn chờ kho nhận sở hữu": máy quản trị nhận về kho 10 phút một lần; báo "Việc nền kho không cập nhật" → báo quản trị.
- **Khóa máy này đang giữ**: sau khi bấm **Dừng** hoặc máy treo, bấm **Giải phóng khóa của máy này** để người khác làm được ngay (không thì khóa tự hết sau 10 phút).
- "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" (mất mạng giữa chừng): có mạng lại thì bấm **⬆ Đẩy tiếp lên kho**.
- **Mở địa bàn trên Drive**. Ô Địa bàn chỉ có địa bàn đã chia sẻ cho Gmail của bạn; địa bàn mới / thêm người là việc của quản trị.

**Đưa file quét vào kho:** trang **Chạy bước OCR**, Bước 0 hoặc Bước 4 → khung **⬆ Tải hồ sơ quét từ máy này lên kho**: gõ tên **Bộ hồ sơ**, chọn PDF (`<Mã>-GCN.pdf`, `<Mã>-GT.pdf` — vào thẳng `<bộ>/<Mã>/`; tên sai bị từ chối kèm lý do) hoặc ZIP. File trùng tên đã có trên kho **không bị ghi đè**: đổi tên rồi tải lại. Ô chọn nguồn liệt kê bộ trên kho (dưới ô ghi `☁ kho:…`); **↻ Đọc lại kho** đọc lại danh sách. Luôn tải qua app, không kéo thả thẳng trên web Drive.

**Chạy bước trên kho:**
- **Đang chạy**: khung tiến độ có dải pha của bộ chạy kho `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (✓ xong, ● đang làm, ○ chưa); tiêu đề khung ghi việc đang làm: *kéo đầu vào từ kho về máy*, rồi tiến độ của chính bước (Bước 4: i/N hồ sơ), *đẩy kết quả lên kho*, *kiểm kết quả trên kho*, sau cùng *ghi trạng thái phiên, dọn vùng tạm*. Còn ở **Đẩy lên** hay **Kiểm** là kết quả chưa lên kho hết: đừng tắt máy, đừng ngắt mạng (lỡ rồi thì bấm **⬆ Đẩy tiếp lên kho** ở thanh bên).
- **Chạy xong**: khung kết quả có **Mở trên Drive** và **⬇ Tải về** — bấm là app đọc kết quả thẳng từ kho rồi trình duyệt lưu về máy, khỏi mở Drive: Bước 1 bảng phân loại, Bước 2 sổ theo dõi, Bước 4 bảng rà soát (Google Sheet tải thành `.xlsx` — bản chụp lúc tải, sửa thì vẫn sửa trên app hoặc Google Sheet); Bước 3 cả thư mục đơn Word `bieu_mau/` (kèm `LY_DO_CHUA_TAO_<phiên>.xlsx`), Bước 5 thư mục báo cáo `bao_cao/` — nén thành `<phiên>_bieu_mau.zip` / `<phiên>_bao_cao.zip`, không gồm đơn cũ `_cu_<giờ>/` và bản xem `_xem` của báo cáo. Thư mục nhiều đơn thì chờ một lúc (nút có biểu tượng quay). Các dòng kết quả dưới khung (thư mục đơn, số đơn / số dòng…) ghi đường dẫn trên kho — thư mục tạm trên máy đã xóa sau khi đẩy lên. Log của lần chạy nằm trên máy này: **⬇ Tải .log** trong khối Log.

**Nhiều máy cùng OCR một phiên (Bước 4):**
1. Một máy chọn **Tiếp nhận cho nhiều máy** (nguồn + mã phiên mới) → **▶ Chạy**: đưa PDF lên kho, dựng bảng rà soát chưa có dòng — không OCR.
2. **Mọi máy** (kể cả máy vừa tiếp nhận) chọn **Tham gia OCR phiên đang chạy**, chọn phiên → **▶ Chạy**: mỗi máy tự nhận hồ sơ chưa ai làm; hồ sơ nào xong thì dòng của nó vào bảng rà soát ngay, người kiểm bắt đầu được luôn.
3. **Bảng điều phối** tự làm mới 5 giây: từng hồ sơ ✓ xong / ● đang làm / ○ chưa, máy nào làm, lúc nào.
4. Máy xong cuối **tự tổng hợp** phiên; cần làm tay thì chọn **Tổng hợp phiên nhiều máy** (tích *Tổng hợp cả khi còn hồ sơ chưa OCR* nếu chấp nhận thiếu). Máy treo: sau 10 phút máy khác tự nhận lại hồ sơ của nó.

**Chấm điểm OCR** (Bước 4, chế độ *Chấm điểm theo bộ chuẩn*): bộ chuẩn là `chuan/bo_chuan.json` dùng chung trên kho — quản trị đưa lên, người làm chỉ xem; *Sẵn sàng?* báo kho đã có chưa. App kéo bộ chuẩn và dữ liệu máy đọc của phiên (không kéo ảnh trang) về bản tạm, chấm, đẩy `danh_gia/<mã phiên>.md` lên kho (**Mở trên Drive**). Tạo bộ chuẩn không làm được ở chế độ kho — nhờ quản trị.

**Rà soát trên kho:** trang Rà soát OCR đọc bảng và ảnh trang từ kho; có thể sửa trên app hoặc mở thẳng Google Sheet trên trình duyệt, nhiều người cùng lúc. Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → Làm mới, xem lại rồi lưu. Ai sửa gì: tab `_NHAT_KY` và lịch sử phiên bản của Google Sheet. Trên Google Sheet không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc). Trang **Bản đồ** đọc bộ, tờ và kết quả Bước 1 từ kho; thêm bộ, tên / màu, bộ chính lưu chung trên kho. Chọn file .dgn là tải lên kho và **đọc ngay trên máy này** (máy phải có MicroStation V8i): kéo về vùng tạm, đọc, đẩy tờ lên kho, xóa vùng tạm; cùng tên thì thay file cũ và đọc lại. Mỗi bộ một lúc một máy đọc (máy khác: *Đang có người giữ "…:ban_do_<bộ>"* — chờ). **Hủy** dừng đọc, tờ đã đọc xong vẫn lên kho. Bảng file cho biết chưa đọc / cần đọc lại / lỗi; tờ *không rõ nguồn* thì đọc lại file .dgn của tờ. Xóa bộ hay file trên kho: nhờ quản trị.

**Báo cáo ngày trên kho:** file `BAO_CAO_HANG_NGAY.xlsx` nằm trong `<địa bàn>/bao_cao_ngay/` trên kho (tải mẫu lên ở trang Báo cáo ngày), kèm Google Sheet `BAO_CAO_HANG_NGAY_xem` để xem trên web (**Bản xem (Sheet)**); mỗi lần cập nhật thay nội dung file tại chỗ (giữ lịch sử phiên bản). Máy quản trị đặt lịch `python -X utf8 scripts/bao_cao_ngay.py --cai-lich --vai kho` (2 giờ/lần, mọi địa bàn đã có file). Hai máy không cập nhật cùng lúc: *Đang có người giữ "…:bao_cao_ngay"* → chờ rồi bấm lại.

**Quy tắc:** đầu ngày nhìn thanh bên (đúng Gmail của mình, không có cảnh báo); **không đổi tên, di chuyển, xóa file / thư mục trên web Drive** (làm lại kết quả OCR thì dùng *Ép chạy lại*); không tự chia sẻ thư mục kho; mất máy → tài khoản Google của bạn → **Bảo mật → Ứng dụng bên thứ ba có quyền truy cập** → gỡ quyền của ứng dụng, rồi báo quản trị.

## 4. Chạy Bước 0 và Bước 4

Trên trang **Chạy bước OCR** (thanh bên, mục *Luồng hồ sơ quét (OCR)*): chọn **Mã phiên đang làm** ở trên cùng (chỉ liệt kê phiên của luồng này; đặt mã mới cho bộ hồ sơ này, ví dụ `phien_2026-10-24_NP`) — mã này dùng chung Bước 4 và Bước 5 của phiên, mỗi bộ hồ sơ quét một phiên; thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo` đánh dấu ✓ bước đã có kết quả. Bước 0 ở đây chỉ kiểm công cụ / khóa OCR, hồ sơ quét và kết quả OCR của phiên — luồng Excel có trang **Chạy bước Excel** riêng với bước Kiểm tra của nó. Cả ứng dụng mỗi lúc chỉ chạy một việc: đang chạy bước ở trang Chạy bước Excel thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước Excel" và nút Chạy khóa.

**Bước 0 — Kiểm tra** (bấm *0 · Kiểm tra*):
1. Ô *Hồ sơ quét định OCR* (bắt buộc): chọn thư mục bộ vừa chép. Khung **Sẵn sàng?** bên phải đếm PDF/ZIP trong `dau_vao/ho_so_quet/` và báo có khóa OCR chưa.
2. Giữ tích *Sắp xếp mỗi hồ sơ vào một thư mục riêng*. Bấm **▶ Chạy** (chưa chọn hồ sơ thì vẫn bấm được nhưng có cảnh báo vàng và log báo `✗`).
3. Đọc log: dòng `✗` là lỗi phải sửa (chưa có khóa OCR, tên file sai, mã phiên đã có kết quả OCR — tích *Ép chạy lại* ở Bước 4 hoặc chọn mã khác); dòng `⚠` là cảnh báo (thiếu GCN hoặc GT, file để nhầm thư mục). Log cũng ước thời gian OCR.

**Bước 4 — OCR** (bấm *4 · OCR*, chế độ *OCR mới*):
1. *Nguồn PDF/ZIP*: cùng thư mục bộ đó. Dưới ô có ước thời gian OCR theo số PDF và số hồ sơ song song.
2. *Hồ sơ xử lý song song*: mặc định bằng số nhân CPU (16 trên máy hiện tại); giảm nếu log báo 429 (dịch vụ quá tải).
3. Bấm **▶ Chạy**. Thanh tiến độ hiện "i/N hồ sơ — còn khoảng…"; log gom theo từng hồ sơ (bấm ▸ xem từng trang); cuối log có `⏱ Tổng thời gian OCR`. Xong thì khung kết quả có nút **Mở thư mục** và liên kết sang trang Rà soát OCR (chỉ ở chế độ *OCR mới*).
4. Phiên nhiều hồ sơ nên thử trước 3–5 hồ sơ trong một thư mục bộ riêng (đặt mã phiên thử riêng).

Máy làm gì với mỗi hồ sơ: dò hướng và xoay thẳng trang → đọc chữ bằng AI (một lượt cả trang, một lượt riêng cho dòng ngày ký và số vào sổ viết tay) → tách từng thẻ trong GT, ghép hai mặt của cùng một người → trích số phát hành, ngày cấp, số vào sổ, chủ, tờ/thửa, diện tích, loại đất, biến động → đối chiếu người trên GT với chủ trên GCN (số giấy tờ, tên, ngày sinh; **không** ghép chỉ vì tên gần giống) → chuẩn hóa địa chỉ thửa sang 2 cấp và tra mã xã → lập dòng người–thửa.

Trang nào AI không đọc được (hết hạn mức, hết giờ) thì hồ sơ đó ghi **"Chưa OCR xong"** trong bảng rà soát và dòng đỏ `✗` trong log: chạy lại riêng hồ sơ đó với mã phiên mới (không OCR lại cả phiên).

**Chấm điểm theo bộ chuẩn** (chế độ thứ ba của Bước 4): so kết quả OCR của một phiên với **bộ chuẩn** — giá trị đúng, đã kiểm, của các hồ sơ mẫu — để biết trường nào tốt lên hay xấu đi sau khi đổi model hay quy tắc đọc. Chọn *Phiên cần chấm* → **▶ Chạy**; kết quả ở `dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, các dòng sai lệch), bảng điểm cũng ở cuối log. Chưa có bộ chuẩn `data/chuan/bo_chuan.json` thì app báo lỗi và nút Chạy khóa: lập bộ chuẩn từ bảng rà soát đã kiểm bằng dòng lệnh `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "{db}/dot/<phiên>/ra_soat.xlsx"` (chỉ ở chế độ máy). Chế độ kho: mục 3b.

## 5. Rà soát kết quả OCR

Trang **Rà soát OCR**: chọn phiên → danh sách dòng (mặc định chỉ *Chưa kiểm*) → mỗi dòng là một cặp **người – GCN/thửa**.

**Khung ảnh** (bên phải): nút **GCN** / **GT (thẻ)** nhảy tới loại giấy; ◀ ▶ hoặc phím ←/→ đổi trang; lăn chuột phóng quanh con trỏ; kéo để di; `0` vừa khung, `1` kích thước thật; `R` xoay; `T` xem văn bản máy đọc của trang; `F` hoặc ⛶ toàn màn hình (Esc thoát); nút **Mở rộng** mở hộp thoại lớn. Bấm vào ảnh trước khi dùng phím.

**Chọn dòng**: hàng trên cùng gồm Phiên · Bảng · **Hồ sơ** (chấm màu nặng nhất, số dòng, đã kiểm x/n) · **Dòng người–thửa trong hồ sơ**; dưới là thống kê + mã dòng và các **chip vàng** vấn đề máy phát hiện. Nút **?** (cạnh *Làm mới*) liệt kê cách làm và phím tắt.

**Form** (bên trái, cuộn riêng): trạng thái, ghi chú và nút Lưu ở trên cùng; 27 ô dữ liệu bên dưới; ô có 🟨 là ô máy đọc không chắc (trống hoặc mờ). Phím tắt ngoài ảnh: `Ctrl+Enter` lưu, `Ctrl+Shift+Enter` lưu và sang dòng kế.

**Màu chấm đầu mỗi dòng** (cũng là màu hàng trong `ra_soat.xlsx`):
- 🔴 **đỏ**: hồ sơ thiếu GCN hoặc GT, trang chưa OCR xong, người không có thẻ, hoặc không đọc ra thông tin nào → bổ sung giấy / quét lại / chạy lại, hoặc *Loại bỏ* nếu là thẻ rác.
- 🟢 **xanh**: GCN và thẻ không khớp (tên, số giấy tờ cùng loại) hoặc GCN có chuyển nhượng / thừa kế / tặng cho → đọc kỹ phần biến động, chủ hiện tại là người nhận ở câu cuối.
- 🟡 **vàng**: thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc → xem ảnh, điền tay.
- ⚪ không có cảnh báo: vẫn phải đối chiếu bốn trường bắt buộc trước khi đặt *Đã kiểm*.

**Cách làm từng dòng:** đọc các chip vàng phía trên (lý do máy tự phát hiện) → mở đúng trang ảnh → so bốn ô **C** số phát hành, **D** ngày cấp, **I** số định danh, **J** ngày sinh, rồi các ô còn lại → sửa trực tiếp ô sai → đặt **Đã kiểm** (hoặc **Loại bỏ** khi dòng không có căn cứ: thẻ lặp, trang trắng) → *Lưu và sang dòng kế*. Người / thửa máy không ra dòng nào: dùng *Thêm dòng tay*.

Không sửa `ra_soat.xlsx` bằng Excel trong lúc đang sửa trên web; sửa bằng Excel xong bấm *Làm mới*. Mỗi lần lưu đều có bản sao lưu trong `dot/<mã phiên>/log/sao_luu_ra_soat/`.

## 6. Quy tắc dữ liệu khi rà soát

- **Bốn trường bắt buộc C, D, I, J** quyết định dòng vào sheet *Đã quét hoàn chỉnh* hay *Xem lại thông tin* của báo cáo. Giá trị `0`, "không rõ" hoặc phỏng đoán không được coi là có.
- Ngày nhập đầy đủ `dd/mm/yyyy`; chỉ có năm thì để trống ô và ghi vào *Ghi chú người kiểm*. Không suy đoán ngày tháng sinh.
- Số định danh, số phát hành, số vào sổ là **chữ** (giữ số 0 đầu). Số thửa có chữ (`52E`) giữ nguyên.
- **C** là số phát hành đọc trên giấy; không lấy mã trong tên file thay thế khi chưa đọc được giấy. Số GCN trong ghi chú "cấp đổi từ…" là của giấy cũ, không điền.
- Một người một dòng; GCN nhiều người thì nhiều dòng, lặp thông tin thửa. Nhiều thửa thì mỗi thửa giữ tờ/thửa/diện tích riêng, không gộp vào một ô.
- Biến động: đọc cả trước và sau, theo thứ tự thời gian; không âm thầm thay chủ cũ mà mất căn cứ (ghi chú).
- Loại đất mã cũ ("T", "Vườn") không tự đổi sang mã hiện hành: để trống Z/AE và ghi nguyên văn vào ghi chú.
- Đọc được CCCD không có nghĩa là đã xác thực; cột trạng thái xác thực (BB, BE) chỉ điền khi có căn cứ.
- Địa chỉ thửa: máy chuyển sang dạng `<thôn/xứ đồng>, <TDP sau sáp nhập>, <Phường>, TP. Bắc Ninh` theo bảng tra; không tra được thì giữ nguyên địa chỉ gốc và đưa vào *Xem lại* — người kiểm không đoán TDP/phường mới.
- Mã xã (cột B): chương trình tra **theo phường sau sáp nhập** của từng thửa (quyết định 23/10/2026), khác tài liệu nghiệp vụ cũ ghi một mã cố định. Không tra được thì để trống và báo trong *Xem lại*.
- Cột tính (V/W tờ thửa bản đồ, Y tổng diện tích, AC/AD hình thức – thời hạn, AX tên file, AZ/BA giấy tờ) do công thức trong mẫu sinh ra; không nhập tay.

## 7. Xuất báo cáo và bàn giao

1. Trang **Chạy bước OCR**, *5 · Báo cáo*: chọn phiên và bảng rà soát. Chế độ mặc định chỉ xuất khi **mọi dòng** đã *Đã kiểm* và đủ C/D/I/J; còn dòng chưa đạt thì dừng và nói rõ bao nhiêu dòng. Chế độ *tách* xuất dòng đạt chuẩn, dòng chưa đạt sang sheet *Chưa đạt chuẩn*.
2. Báo cáo ghi vào `dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` (mỗi lần xuất một file mới, không đè file cũ): giữ nguyên mẫu (6 sheet, danh mục, dropdown, công thức, Times New Roman 12); *Data gốc* = *Đã quét hoàn chỉnh* + *Xem lại thông tin*; mọi ô người kiểm sửa khác máy đọc ghi `cũ → mới` cùng ghi chú vào *DoiChieu*; dòng *Loại bỏ* không vào báo cáo nhưng được liệt kê ở *DoiChieu*.
3. Máy tính lại công thức bằng LibreOffice và kiểm (không `#REF!`, Y = AA+AF+AK, AZ = I, mã xã dạng chữ…). Dòng cuối log phải là **BÁO CÁO ĐẠT KIỂM CÔNG THỨC**; kết quả kiểm lưu ở `dot/<mã phiên>/log/<tên báo cáo>_kiem.json`.
4. Bàn giao: file báo cáo + thư mục `dot/<mã phiên>/ho_so/` (mỗi hồ sơ một thư mục chứa PDF gốc). Nén cả thư mục phiên nếu cần gửi đi; file sai quy cách nằm trong `ho_so/_bo_qua/` và được liệt kê ở sheet *File bỏ qua*.

## 8. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Trang Báo cáo ngày báo `Chưa có file báo cáo ngày` / `Đang có người giữ "…:bao_cao_ngay"` | Tải file mẫu BÁO CÁO HẰNG NGÀY của phường lên ở ngay trang đó; máy khác hoặc lịch 2 giờ đang cập nhật thì chờ một lúc rồi bấm lại (khóa tự hết sau 10 phút) |
| Bước 0 hoặc Bước 4 ở trang Chạy bước OCR báo `Chưa có khóa OCR` | Chưa đặt `NINE_ROUTER_API_KEY` (file `.secrets/khoa_api.env`) hoặc 9router chưa chạy; luồng Excel không cần khóa |
| Bước 0 báo `--incoming: bắt buộc cho luồng hồ sơ quét` | Chưa chọn *Hồ sơ quét định OCR*: chọn thư mục bộ hoặc file ZIP rồi chạy lại |
| Log có `✗ HẾT HẠN MỨC 9router` | Hết hạn mức dịch vụ: đợi mở lại rồi OCR lại các hồ sơ "Chưa OCR xong" với mã phiên mới |
| `Đã có kết quả OCR cho phiên …` (Bước 4; Bước 0 cũng báo ✗ với mã phiên này) | Phiên này đã OCR: tích *Ép chạy lại* để chuyển kết quả OCR cũ vào `_cu_<thời gian>/` (không xóa; giữ Bước 1, Bước 3) rồi chạy lại, hoặc đặt mã phiên mới |
| File không được OCR, nằm trong *File bỏ qua* | Tên sai quy cách (`-GTN`, thiếu mã, không phải PDF): đổi tên trong `dau_vao/`, chạy lại với mã phiên mới |
| Dòng 🔴 "Trên GCN, thiếu GT" | Chưa quét thẻ của người đó: bổ sung `<Mã>-GT.pdf`, chạy lại hồ sơ |
| Bước 5 dừng `Còn N dòng chưa đạt chuẩn` | Rà soát nốt, hoặc dùng chế độ tách |
| Chấm điểm báo `Chưa có bộ chuẩn data/chuan/bo_chuan.json` | Lập bộ chuẩn từ bảng rà soát đã kiểm: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "{db}/dot/<phiên>/ra_soat.xlsx"` rồi chấm lại |
| Chế độ kho: chấm điểm báo `Chưa thấy bộ chuẩn chuan/bo_chuan.json trên kho` | Kho chưa có bộ chuẩn hoặc Gmail của bạn chưa được chia sẻ thư mục `chuan/`: nhờ quản trị |
| `Không ghi được: bảng đang mở trong Excel` | Đóng `ra_soat.xlsx` trong Excel rồi Lưu lại |
| `Không tìm thấy LibreOffice` | Cài LibreOffice để kiểm công thức; báo cáo vẫn tạo nhưng bị đánh dấu chưa đạt nghiệm thu |
| Bản đồ: tờ báo `Bản vẽ không có đoạn nào làm ranh thửa được…` | File .dgn trống, chỉ có lưới km / khung tờ, hoặc chọn nhầm file không phải bản đồ địa chính: kiểm tra trong MicroStation, tải đúng file rồi đọc lại |
| Chế độ kho: mọi trang chỉ nhắc đăng nhập / thanh bên có nút *Đăng nhập lại* | Chưa đăng nhập hoặc đăng nhập hết hạn (7 ngày): bấm **Đăng nhập Google** / **Đăng nhập lại** ở thanh bên |
| "Gmail này chưa được chia sẻ địa bàn …" / "Chỉ có quyền xem …" | Nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa |
| `Đang có người giữ "…"` | Máy khác đang chạy cùng việc: chờ xong; máy đó đã dừng / treo thì bấm **Giải phóng khóa của máy này** trên máy đó, hoặc chờ 10 phút |
| Tải lên báo "đã có file cùng tên trên kho" | Kho không ghi đè: đổi tên file rồi tải lại |
| Chế độ kho: dưới nút **⬇ Tải về** hiện chữ đỏ "Failed to generate file for download" | App không đọc được kết quả từ kho (mất mạng, đăng nhập hết hạn — xem thanh bên): bấm **↻ Đọc lại kho** rồi bấm Tải về lại, hoặc bấm **Mở trên Drive** để tải trên trình duyệt |
| Lưu dòng báo "đã được sửa ở trình duyệt" | Người khác vừa sửa ô đó trên Google Sheet: Làm mới, xem lại rồi lưu |
| "Chưa có phiên nào đã tiếp nhận mà chưa tổng hợp" | Một máy chạy **Tiếp nhận cho nhiều máy** trước |
| "Còn N/M hồ sơ chưa OCR xong" (Tổng hợp) | Thêm máy **Tham gia**, hoặc tích *Tổng hợp cả khi còn hồ sơ chưa OCR* |
'''
