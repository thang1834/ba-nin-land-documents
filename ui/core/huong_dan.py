"""
Nội dung trang Hỏi đáp: hướng dẫn chi tiết (nghiệp vụ Scan OCR và rà soát) — Markdown thuần Python để test và dùng lại — và Hỏi đáp.
Viết theo logic đang chạy trong scripts/ và theo tài liệu nghiệp vụ "Hướng dẫn toàn bộ yêu cầu và thuật toán chương trình
Scan OCR" (bản 10/2026). Chỗ nào chương trình làm khác tài liệu (đã chốt với người dùng sau) thì ghi rõ.
Hỏi đáp: HOI_DAP (nhóm, câu hỏi, trả lời) nuôi trang Hỏi đáp của giao diện và hoi_dap_markdown() — mục 9 ở đây, mục 8 của
HUONG_DAN_SU_DUNG.md giống từng chữ (test so khớp): sửa HOI_DAP rồi chép Markdown sang HUONG_DAN.
MUC (Hướng dẫn chi tiết) khớp nội dung HUONG_DAN mục 1–7: tests/test_tai_lieu_khop_ma.py kiểm mục tương ứng, "Hướng dẫn chi tiết mục N",
đánh số bước theo giao diện (không có Bước 6), số liệu (thời gian OCR, số ô form) và câu V/W.
"""

import re
import unicodedata

MUC = [
    ('tong_quan', '1. Quy trình một phiên'),
    ('chuan_bi', '2. Chuẩn bị: quét và đặt tên file'),
    ('thu_muc', '3. Thư mục địa bàn và phiên'),
    ('kho', '3b. Kho dữ liệu chung (Google Drive)'),
    ('buoc_0_4', '4. Chạy Bước 4'),
    ('ra_soat', '5. Rà soát kết quả OCR'),
    ('quy_tac', '6. Quy tắc dữ liệu khi rà soát'),
    ('buoc_5', '7. Xuất báo cáo và bàn giao'),
    ('loi', '8. Lỗi thường gặp'),
    ('hoi_dap', '9. Hỏi đáp'),
]


def noi_dung(dia_ban='bac_ninh/viet_yen', hoi_dap=True, quan_tri=True):
    """Toàn bộ hướng dẫn dạng Markdown; `dia_ban` chỉ để điền ví dụ đường dẫn; hoi_dap=False bỏ mục 9 (trang Hỏi đáp đã vẽ riêng);
    quan_tri=False (bản đóng gói phát người dùng) bỏ đoạn trang Quản trị kho ở mục 3b và các câu Hỏi đáp chỉ cho quản trị."""
    db = f'data/{dia_ban}'
    md = f'''
## 1. Quy trình một phiên

Hồ sơ quét làm theo **đơn vị**: thôn / tổ dân phố đang chọn ở ô *Thôn / TDP* của thanh bên (dưới ô *Tỉnh / thành phố* và *Phường / xã*). Danh sách thôn của phường/xã nằm trong `thon.json` của địa bàn, sửa bằng nút **✎ Sửa danh sách** của ô; địa bàn chưa có danh sách thôn thì ô lấy TDP từ các phiên Bước 1 như trước. Mỗi đơn vị có một thư mục hồ sơ `dau_vao/ho_so_quet/<đơn vị>/` và một **phiên** lâu dài `ocr_<đơn vị>` (ví dụ *An Đức* → `ocr_an_duc`): tải thêm hồ sơ bao nhiêu lần cũng vào đơn vị đó, mỗi lần OCR chỉ làm hồ sơ chưa OCR. *(cả xã)* chỉ dùng để xuất báo cáo gom nhiều thôn (Bước 5); OCR phải chọn một thôn. Các bước:

| # | Việc | Ai làm | Công cụ |
|---|---|---|---|
| 1 | Quét GCN và giấy tờ tùy thân (PDF, hoặc ảnh chụp), đặt tên file đúng quy cách, tải lên ở trang Chạy bước OCR (hoặc chép vào thư mục của thôn) | Người quét | Máy quét, trang **Chạy bước OCR** |
| 2 | **Bước 4** OCR hồ sơ chưa OCR: tự xếp mỗi hồ sơ một thư mục, ghép ảnh chụp thành PDF, đọc từng trang bằng AI, trích thông tin, ghép người–thửa, nối dòng vào bảng rà soát của phiên | Máy (cả phiên ~3 800 trang khoảng 2–3 giờ; giao diện ước trước khi chạy) | Trang **Chạy bước OCR** |
| 3 | **Rà soát**: đối chiếu từng dòng với ảnh, sửa ô sai, đặt *Đã kiểm* / *Loại bỏ* | Người kiểm | Trang **Rà soát OCR** |
| 4 | **Bước 5** xuất báo cáo Excel theo mẫu cho một thôn hoặc gom nhiều thôn (*(cả xã)*), tự kiểm công thức, tự đánh dấu "Đã thu GCN" vào sổ theo dõi | Người vận hành | Trang **Chạy bước OCR** |
| 5 | Bàn giao: file báo cáo + thư mục hồ sơ của phiên | Người vận hành | Explorer |

Nguyên tắc xuyên suốt: **máy đọc → người kiểm → mới xuất**. Giá trị OCR chưa qua người kiểm không bao giờ vào báo cáo chính thức.

## 2. Chuẩn bị: quét và đặt tên file

- Mỗi hồ sơ gồm tối đa hai file PDF: **`<Mã hồ sơ>-GCN.pdf`** (giấy chứng nhận, mọi trang kể cả trang biến động) và **`<Mã hồ sơ>-GT.pdf`** (CCCD/CMND của mọi người có tên trên GCN, mặt trước và mặt sau).
- Mã hồ sơ là **số phát hành GCN** đúng như trên giấy, giữ cả số 0 đầu và khoảng trắng: `AA 00132493-GCN.pdf`, `N 760153-GT.pdf`.
- Dấu phân cách trước loại giấy có thể là `-`, `_` hoặc khoảng trắng; sau loại giấy được thêm ghi chú (`N 760153-GCN thửa 221_1.pdf`) nhưng sẽ có cảnh báo. Loại khác `GCN`/`GT` (ví dụ `-GTN`, `-CT`, `-DDK`) **bị bỏ qua**, không OCR, và được liệt kê trong sheet *File bỏ qua* để sửa tên rồi chạy lại.
- Hồ sơ thiếu một loại giấy vẫn được xử lý phần có; dòng sẽ bị tô đỏ để người kiểm bổ sung.
- Quét rõ, thẳng trang; trang quét xoay ngang vẫn đọc được (máy tự dò hướng) nhưng chậm hơn và dễ sai hơn.
- Không đổi tên file để "ghép" hai mã gần giống nhau; mã nào đọc được trên giấy thì dùng mã đó.

## 3. Thư mục địa bàn và phiên

Mỗi địa bàn (tỉnh / phường) là một thư mục, chọn ở **thanh bên** (luôn thu gọn mỗi lần mở / tải lại trang thành dải biểu tượng ở mép trái; bấm **»** ở đầu dải để mở). Địa bàn **chung cho mọi tab** của giao diện: đổi ở một tab thì tab kia, ở lần bấm kế tiếp, nạp lại theo địa bàn mới, báo *Địa bàn vừa được đổi ở tab khác* và **không** làm thao tác vừa bấm — kiểm đúng địa bàn rồi bấm lại. Địa bàn chọn bằng hai ô *Tỉnh / thành phố* và *Phường / xã*; dưới ô *Phường / xã* là dòng **Mã xã: …** (mã đơn vị hành chính cấp xã, 5 chữ số, Cẩm Lý `07519`) với nút **✎ Sửa** mở hộp *Mã xã* → **Lưu** vào `dia_ban.json` của địa bàn — máy dùng cho cột B của báo cáo Bước 5 và mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` của đơn đăng ký chưa có GCN. Dưới địa bàn là **thôn / tổ dân phố** (ô *Thôn / TDP* ở thanh bên): có `thon.json` thì ô liệt kê các thôn trong file (nút **✎ Sửa danh sách** ở góc phải nhãn ô mở bảng *Danh sách thôn / TDP*: bấm đúp dòng trống cuối bảng để thêm, bấm đúp ô để đổi tên, tích ô đầu dòng rồi bấm thùng rác để bỏ; cột *Hồ sơ* đếm hồ sơ đã có của thôn; nút gợi ý dưới bảng lấy từ thư mục thôn đã có hồ sơ và TDP của Bước 1; tên có ký tự cấm như `/ \\ : *` bị báo đỏ; bỏ / đổi tên thôn đã có hồ sơ được báo trước — thư mục và phiên cũ giữ nguyên → **Lưu**); chưa có thì ô liệt kê TDP của các phiên Bước 1 (ô *Tổ dân phố của phiên* khi chạy Bước 1, gợi ý từ tên file `TDP <tên>_1.xlsx`). Chọn TDP có phiên Bước 1 riêng thì Bản đồ, Cần quy chủ chỉ tính thửa của TDP đó, thửa TDP khác tô xám "TDP khác"; thôn chưa có phiên Bước 1 riêng (Bước 1 chạy một lần cho cả xã) thì các trang đó hiện cả xã; "(cả xã)" gộp tất cả. Ví dụ địa bàn đang chọn `{dia_ban}`:

```
{db}/
  thon.json          danh sách thôn / TDP của phường/xã (sửa bằng nút ✎ Sửa danh sách ở thanh bên)
  dia_ban.json       mã xã — mã đơn vị hành chính cấp xã, 5 chữ số (sửa bằng nút ✎ Sửa ở dòng Mã xã của thanh bên)
  dau_vao/
    excel/           Excel TDP (luồng Excel đất đai — trang Chạy bước Excel)
    bieu_mau_da_ky/<thôn>/<hồ sơ>/  đơn đăng ký đã ký + CCCD của thửa chưa có GCN, mỗi hồ sơ một thư mục con (chế độ OCR đơn ĐKĐĐ)
    ho_so_quet/      PDF quét: <thôn>/<Mã hồ sơ>/<Mã> - GCN.pdf, <Mã> - GT.pdf   ← tải lên / chép file quét vào đây
                     (ảnh chụp đã ghép thành PDF: ảnh gốc vào <Mã>/_anh_da_ghep/)
    ban_do/<bộ>/     file bản đồ .dgn theo bộ (trước / sau quy hoạch)
  ban_do/<bộ>/       JSON tờ bản đồ đã đọc từ file .dgn, theo bộ (truoc_quy_hoach, sau_quy_hoach…); bo_ban_do.json: bộ chính
                     + nhat_ky_quy_chu.xlsx: nhật ký quy chủ trên trang Bản đồ (tên chủ / ghi chú ghi thẳng file phân loại Bước 1;
                       kho Drive: bảng CAP_NHAT_THUA)
  theo_doi/          THEO_DOI_GCN.xlsx (dùng chung mọi phiên)
  dot/<mã phiên>/    MỌI kết quả của phiên (luồng hồ sơ quét: dot/ocr_<đơn vị>/, gom mọi lần tải thêm của đơn vị):
    ho_so/<Mã>/        bản sao PDF + ảnh từng trang + <Mã>.json của hồ sơ đó
    ra_soat.xlsx       bảng rà soát (người kiểm sửa ở trang Rà soát OCR; hồ sơ mới nối thêm dòng)
    manifest.json      danh mục file đã nhận, tình trạng từng file
    tong_ket.json      thống kê phiên (số hồ sơ, số trang, thời gian)
    bao_cao/           báo cáo Excel (Bước 5), mỗi lần xuất một file BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx
    log/               kiểm công thức (<tên báo cáo>_kiem.json), sao lưu bảng rà soát
  bao_cao_ocr/       báo cáo gom nhiều thôn (Bước 5 ở (cả xã)): BaoCao_ThuThap_OCR_<xã>_<ngày>_<giờ>.xlsx, log/<tên>_kiem.json
```

- Hồ sơ của mỗi đơn vị nằm trong `dau_vao/ho_so_quet/<đơn vị>/` (tên có dấu như ô *Thôn / TDP*): tải lên ở trang Chạy bước OCR, hoặc chép vào đó. PDF rời hay đã xếp theo `<Mã>/` đều được: Bước 4 tự xếp, và ghép ảnh chụp trong `<Mã>/` thành PDF. Hồ sơ còn nằm ở thư mục cả xã cũ (`dau_vao/ho_so_quet/<xã>/`) thì tự chuyển vào thư mục thôn; trang Chạy bước OCR ở *(cả xã)* cảnh báo khi còn hồ sơ chưa chia. Phiên theo ngày làm trước đây (`dot/phien_<ngày>/`) vẫn mở được ở Rà soát OCR và Bước 5; hồ sơ đã OCR ở đó không bị OCR lại.
- `dau_vao/` là thứ duy nhất bạn tự đặt vào; mọi thư mục khác do chương trình tạo và tạo lại được.
- Mở `dot/<mã phiên>/ho_so/<Mã>/` là thấy trọn một hồ sơ: PDF gốc, ảnh từng trang, dữ liệu máy đọc.
- Trước 24/10/2026 *phiên* được gọi là *đợt*; thư mục vẫn tên `dot/`, các phiên cũ dùng tiếp bình thường.

## 3b. Kho dữ liệu chung (Google Drive)

Khi quản trị bật **chế độ kho** trên máy, cây thư mục ở mục 3 nằm trên **Google Drive** thay cho `data/` của máy: mọi máy, mọi người làm trên một kho; máy chỉ giữ bản tạm trong lúc chạy một bước (kéo về → chạy → đẩy lên → kiểm → xóa bản tạm). Thanh bên có khối **☁ Kho Drive**, trang Chạy bước có nút **↻ Đọc lại kho** ở góc trên trái. Các bảng (bảng rà soát, sổ theo dõi, kết quả phân loại, bảng cập nhật thửa) là **Google Sheet**.

**Đăng nhập (mỗi người, trên mỗi máy):** thanh bên → **Đăng nhập Google** → chọn **Gmail của chính bạn** (đã được quản trị chia sẻ địa bàn); mật khẩu chỉ gõ trên trang của Google. Lần đầu Google báo "chưa xác minh ứng dụng này": **Nâng cao → Đi tới …** (ứng dụng riêng của nhóm), cho phép Drive và Sheets. Chưa đăng nhập thì mọi trang (trừ Hỏi đáp) chỉ nhắc đăng nhập. Đăng nhập hết hạn sau **7 ngày** → bấm **Đăng nhập lại**. Giao máy cho người khác: bấm nút **đăng xuất** (biểu tượng mũi tên ra, cạnh Gmail ở thanh bên).

**Khối ☁ Kho Drive:**
- Thanh dung lượng Gmail của bạn và của kho; kho từ 80 % báo vàng, từ 95 % báo đỏ và chặn đẩy thêm → báo quản trị (từ 95 % bộ chạy không đẩy kết quả lên kho, kết quả giữ ở máy để **⬆ Đẩy tiếp lên kho** sau khi quản trị dọn; nút tải file lên kho báo đỏ, không tải).
- "N file của bạn chờ kho nhận sở hữu": máy quản trị nhận về kho 10 phút một lần; báo "Việc nền kho không cập nhật" → báo quản trị.
- **Khóa máy này đang giữ**: sau khi bấm **Dừng** hoặc máy treo, bấm **Giải phóng khóa của máy này** để người khác làm được ngay (không thì khóa tự hết sau 10 phút). Khóa của lần chạy còn đang chạy trên máy này (mở ở cửa sổ dòng lệnh) được giữ lại. Mất mạng lúc bấm thì thanh bên báo *Không giải phóng được khóa* — có mạng lại thì bấm lại.
- "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" (mất mạng giữa chừng, kho gần đầy, hoặc vừa bấm **Dừng**): có mạng lại thì bấm **⬆ Đẩy tiếp lên kho** (khóa còn lại của lần chạy vừa Dừng không cần giải phóng trước). Lần chạy còn đang chạy (trên giao diện hay ở cửa sổ dòng lệnh) không được đếm, Đẩy tiếp cũng bỏ qua nó.
- **Mở địa bàn trên Drive**. Ô Địa bàn chỉ có địa bàn đã chia sẻ cho Gmail của bạn — địa bàn đang làm không còn được chia sẻ (vừa đổi Gmail, quản trị vừa thu quyền) thì thanh bên và trang báo *Gmail này chưa được chia sẻ địa bàn …*: chọn địa bàn khác hoặc nhờ quản trị cấp quyền; địa bàn mới / thêm người: bấm **Thêm** (＋) ở ô *Phường / xã* — máy quản trị tạo trên kho và chia sẻ luôn (**Tạo trên kho**), máy thành viên bấm **Gửi yêu cầu cho quản trị** (quản trị làm ở trang Quản trị kho; xong thì địa bàn hiện sau tối đa 1 phút).
- Số liệu của khối này (dung lượng, số file chờ, khóa) không bắt trang chờ: đã quá 30 giây kể từ lần đọc trước thì lần bạn bấm kế tiếp vẫn hiện số cũ và app đọc lại ngầm, lần bấm sau nữa mới thấy số mới (máy khác giữ khóa, file vừa về kho) — để tab đứng yên lâu thì lần bấm đầu tiên vẫn là số của lúc trước. Bấm **Giải phóng khóa của máy này** thì thấy ngay.

**Máy quản trị — trang Quản trị kho** (mục **Quản trị** ở thanh bên, chỉ có ở chế độ kho; máy khác mở ra chỉ thấy lời nhắc): *Địa bàn & thành viên* — yêu cầu địa bàn mới của thành viên ở đầu tab (**Tạo và chia sẻ** / **Từ chối**), ai có quyền gì với từng địa bàn, **Thêm người** (quyền sửa địa bàn đó và `_he_thong`, xem `templates`, `chuan`; rồi thêm Gmail vào **Test users** của app Google trước khi người đó đăng nhập), **Bỏ quyền** (bấm **▶ Chạy ngay** ở tab Việc nền trước để file người đó tạo về kho; tích *Bỏ cả quyền ở thư mục chung* khi người đó nghỉ hẳn); *Việc nền* — lịch `GTDD kho nhan so huu` đã cài chưa và chạy tiếp lúc nào, lần chạy gần nhất có lỗi không (log trên máy), dung lượng kho, file của mọi người chờ về kho theo Gmail, **▶ Chạy ngay** / **Cài lịch** (10 phút/lần) / **Gỡ lịch**; *Khóa* — mọi khóa trên kho (máy, Gmail, hết hạn), **Dọn khóa hết hạn** chỉ bỏ khóa của tài khoản kho và Gmail đang đăng nhập (khóa của người khác: họ bấm **Giải phóng khóa của máy này**); *Lịch báo cáo ngày* — **Cài lịch** / **Gỡ lịch** `GTDD bao cao ngay` 2 giờ/lần bằng tài khoản kho; *Chế độ kho* — máy đặt chế độ ở đâu, lệnh `setx KHO_BACKEND drive` / `local` (app không tự đổi). Mọi nút ghi mở hộp **Xác nhận** trước khi làm, lệnh chạy hiện log ở đầu trang (**⏹ Dừng** → **Xác nhận dừng**); **↻ Đọc lại** đọc lại số liệu (bình thường nhớ 30 giây). Tạo địa bàn mới vẫn ở hộp **Thêm địa bàn**.

**Đưa file quét vào kho:** chọn thôn ở ô *Thôn / TDP* của thanh bên, rồi trang **Chạy bước OCR**, Bước 4 → nút **📎** cạnh ô *Chế độ* (rê chuột hiện *Tải lên kho hồ sơ đơn vị …*) → menu: **Chọn File** — PDF hoặc ZIP (nhiều file một lần; kho chưa nhận ảnh chụp — ghép ảnh thành PDF trên máy chạy local rồi tải PDF lên) hoặc **Chọn Thư mục** (thư mục `<Mã>/` hay thư mục lớn chứa nhiều thư mục `<Mã>/`); chọn xong là tải lên luôn. Mọi file vào thẳng `dau_vao/ho_so_quet/<đơn vị>/<Mã>/` trên kho (ZIP được mở trong máy, từng PDF bên trong vào đúng chỗ); tên sai bị từ chối kèm lý do — câu kết quả liệt kê hồ sơ đã nhận và file bỏ qua. File trùng tên đã có trên kho **không bị ghi đè** (cùng nội dung thì báo đã có; khác nội dung thì đổi tên có hậu tố, ví dụ `_2`, rồi tải lại); tên chỉ khác hoa/thường với file đã có cũng bị từ chối (*chỉ khác hoa/thường*), mã hồ sơ gõ khác hoa/thường thì vào đúng thư mục đã có. Tải xong app bỏ file khỏi bộ nhớ, ZIP lớn tải nhiều lần trong ngày không làm máy chậm dần. **↻ Đọc lại kho** đọc lại số hồ sơ. Luôn tải qua app, không kéo thả thẳng trên web Drive.

**Chạy bước trên kho:**
- **Đang chạy**: khung tiến độ có dải pha của bộ chạy kho `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (✓ xong, ● đang làm, ○ chưa); tiêu đề khung ghi việc đang làm: *kéo đầu vào từ kho về máy*, rồi tiến độ của chính bước (Bước 4: i/N hồ sơ), *đẩy kết quả lên kho*, *kiểm kết quả trên kho*, sau cùng *ghi trạng thái phiên, dọn vùng tạm*. Còn ở **Đẩy lên** hay **Kiểm** là kết quả chưa lên kho hết: đừng tắt máy, đừng ngắt mạng (lỡ rồi thì bấm **⬆ Đẩy tiếp lên kho** ở thanh bên).
- **Chạy xong**: khung kết quả có **Mở trên Drive** và **⬇ Tải về** — bấm là app đọc kết quả thẳng từ kho rồi trình duyệt lưu về máy, khỏi mở Drive: Bước 1 bảng phân loại (tên `<phường/xã> phân loại đất.xlsx`, ví dụ `Cẩm Lý phân loại đất.xlsx`), Bước 2 sổ theo dõi, Bước 4 bảng rà soát (Google Sheet tải thành `.xlsx` — bản chụp lúc tải, sửa thì vẫn sửa trên app hoặc Google Sheet); Bước 3 cả thư mục đơn Word `bieu_mau/` (kèm `LY_DO_CHUA_TAO_<phiên>.xlsx`), Bước 5 thư mục báo cáo `bao_cao/` — nén thành `<phiên>_bieu_mau.zip` / `<phiên>_bao_cao.zip`, không gồm đơn cũ `_cu_<giờ>/` và bản xem `_xem` của báo cáo. Thư mục nhiều đơn thì chờ một lúc (nút có biểu tượng quay). Các dòng kết quả dưới khung (thư mục đơn, số đơn / số dòng…) ghi đường dẫn trên kho — thư mục tạm trên máy đã xóa sau khi đẩy lên. Log của lần chạy nằm trên máy này: **⬇ Tải .log** trong khối Log.

**OCR trên kho (Bước 4):** như chế độ máy (mục 4) — một máy có 9router chạy *OCR mới* cho đơn vị: app sắp và đếm hồ sơ của đơn vị ngay trên Drive, chỉ kéo PDF của hồ sơ chưa OCR về máy, OCR rồi đẩy kết quả lên phiên `ocr_<đơn vị>` và nối dòng vào Google Sheet rà soát của phiên (dòng cũ, chỉnh sửa, trạng thái đã rà soát giữ nguyên). Máy không gọi được model OCR thì nút Chạy khóa kèm lời giải thích; máy đó vẫn tải hồ sơ lên, *Chỉ tạo lại bảng rà soát* và rà soát được.

**Rà soát trên kho:** trang Rà soát OCR đọc bảng và ảnh trang từ kho; có thể sửa trên app hoặc mở thẳng Google Sheet trên trình duyệt, nhiều người cùng lúc. Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → **↻ Đọc lại**, xem lại rồi lưu. Người khác sửa bảng không xóa ô bạn đang gõ trên trang Rà soát hay Sổ theo dõi; Rà soát: Lưu kèm Đã kiểm mà có ô bị trùng thì trạng thái chưa đổi, dòng ở lại để bạn xem. Ai sửa gì: tab `_NHAT_KY` và lịch sử phiên bản của Google Sheet. Trên Google Sheet không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc). Có người sắp xếp / chèn dòng trên web đúng lúc bạn lưu thì trang Rà soát báo vàng *… bị ghi nhầm — xem lịch sử phiên bản của Sheet*: giá trị của bạn đã vào đúng dòng; mở lịch sử phiên bản của Google Sheet, khôi phục ô của dòng bị ghi nhầm. Trang **Bản đồ** đọc bộ, tờ và kết quả Bước 1 từ kho; thêm bộ, tên / màu, bộ chính lưu chung trên kho. Chọn file .dgn là tải lên kho (thanh *Đang tải lên kho i/N* dưới ô chọn file) và **đọc ngay trên máy này** (máy phải có MicroStation V8i): kéo về vùng tạm, đọc, đẩy tờ lên kho, xóa vùng tạm — dải pha *Kéo về → Đọc → Dựng thửa → Lưu lên kho* kèm một câu nói đang làm gì; ở *Lưu lên kho* có bước *đề nghị chuyển sở hữu* mất vài phút khi vừa đọc nhiều tờ (nút ⏹ Dừng còn tới lúc xong), chờ tới khi hiện câu kết quả (*Đọc xong tờ 79: 241 thửa … · đã lưu lên kho*, lỗi kèm cách xử lý; khung Log mặc định gọn, có *Log đầy đủ* và **⬇ Tải file log**; đang ở trang khác thì thanh bên nhắc *Đọc bản đồ xong*); cùng tên thì thay file cũ và đọc lại. Mỗi bộ một lúc một máy đọc (máy khác: *Đang có người giữ "…:ban_do_<bộ>"* — chờ). **⏹ Dừng** (→ **Xác nhận dừng**) dừng đọc, tờ đã đọc xong vẫn lên kho. Bảng file cho biết chưa đọc / cần đọc lại / lỗi; tờ *không rõ nguồn* thì đọc lại file .dgn của tờ. Xóa bộ hay file trên kho: nhờ quản trị. File .dgn chép thẳng lên Drive (vào đúng `dau_vao/ban_do/<bộ>/`) hiện *Chưa đọc* nhưng **không tự đọc**: bấm **Đọc N file cần đọc**, hoặc bấm đúp `xuat_ban_do_ngam.bat` để đọc ngầm các file cần đọc của bộ chính thuộc địa bàn đang chọn ở thanh bên (bộ khác: `--bo <bộ>`; đọc xong cả lượt tờ mới lên kho; tiến độ `python -X utf8 scripts/xuat_ban_do_ngam.py --trang-thai`, `--dung` như **⏹ Dừng**). Ô cập nhật thửa tự lưu mỗi lần rời ô; nhiều người cùng nhập nhanh có thể chạm hạn mức Google (60 lượt đọc/phút mỗi người) — trang quay lâu rồi báo *chưa lưu* kèm `429`: chờ một lát rồi sửa lại ô.

**Báo cáo ngày trên kho:** file `BAO_CAO_HANG_NGAY.xlsx` nằm trong `<địa bàn>/bao_cao_ngay/` trên kho (tải mẫu lên ở trang Báo cáo ngày), kèm Google Sheet `BAO_CAO_HANG_NGAY_xem` để xem trên web (**Mở bản xem (Sheet)**); mỗi lần cập nhật thay nội dung file tại chỗ (giữ lịch sử phiên bản). Máy quản trị đặt lịch `python -X utf8 scripts/bao_cao_ngay.py --cai-lich --vai kho` (2 giờ/lần, mọi địa bàn đã có file). Hai máy không cập nhật cùng lúc: *Đang có người giữ "…:bao_cao_ngay"* → chờ rồi bấm lại.

**Quy tắc:** đầu ngày nhìn thanh bên (đúng Gmail của mình, không có cảnh báo); **không đổi tên, di chuyển, xóa file / thư mục trên web Drive** (làm lại kết quả OCR thì dùng *Ép chạy lại*); không tự chia sẻ thư mục kho; mất máy → tài khoản Google của bạn → **Bảo mật → Ứng dụng bên thứ ba có quyền truy cập** → gỡ quyền của ứng dụng, rồi báo quản trị.

## 4. Chạy Bước 4

Trên trang **Chạy bước OCR** (thanh bên, mục *Luồng hồ sơ quét (OCR)*) không có ô mã phiên: chọn thôn ở ô *Thôn / TDP* của thanh bên — hồ sơ của thôn ở `dau_vao/ho_so_quet/<tên>/`, phiên `ocr_<tên dạng mã>`; phiên này dùng chung Bước 4, 5 của thôn và gom mọi lần tải thêm. Thanh bước `4 · OCR → 5 · Báo cáo` có biểu tượng xanh ✓ ở bước đã có kết quả. Luồng này không còn bước Kiểm tra riêng: Bước 4 tự kiểm hồ sơ khi chạy (luồng Excel có trang **Chạy bước Excel** riêng với bước Kiểm tra của nó). Đang chọn *(cả xã)* mà địa bàn có danh sách thôn thì Bước 4 khóa (chọn một thôn để OCR), không có khung tải lên; còn hồ sơ ở thư mục cả xã cũ thì trang cảnh báo *N hồ sơ chưa chia vào thôn* — chuyển chúng vào `dau_vao/ho_so_quet/<Thôn>/` rồi OCR theo thôn. Cả ứng dụng mỗi lúc chỉ chạy một việc: đang chạy bước ở trang Chạy bước Excel thì trang này báo "Đang chạy … — xem/dừng ở trang Chạy bước Excel" và nút Chạy khóa.

**Tải hồ sơ lên** (Bước 4, bấm nút **📎** cạnh ô *Chế độ* → menu): **Chọn File** chọn nhiều file `<Mã> - GCN.pdf` / `<Mã> - GT.pdf`, ảnh chụp (`.jpg .jpeg .png .tif .tiff`, tên như `<Mã> - GCN 1.jpg`) hoặc ZIP; **Chọn Thư mục** chọn một thư mục `<Mã>/` (bên trong `GCN.pdf` / `GT.pdf`, ảnh `GCN 1.jpg`… hay tên đầy đủ) hoặc thư mục lớn chứa nhiều thư mục `<Mã>/`; chọn xong là tải lên luôn. Mọi file vào `dau_vao/ho_so_quet/<đơn vị>/<Mã>/`; câu kết quả liệt kê hồ sơ đã nhận và file bỏ qua kèm lý do (tên sai, file đã có khác nội dung — không đè). Ảnh vừa tải được ghép ngay thành PDF (*Đã ghép ảnh thành N PDF: …*). Tải thêm lúc nào cũng được, kể cả sau khi đã OCR.

**Ghép ảnh thành PDF:** trong mỗi thư mục `<Mã>/`, ảnh tên bắt đầu bằng `GCN` gộp thành `<Mã> - GCN.pdf`, ảnh bắt đầu bằng `GT` gộp thành `<Mã> - GT.pdf`, ảnh không ghi loại gộp vào GCN; trang xếp theo tên, số so tự nhiên (`GCN 2` trước `GCN 10`), ảnh tự xoay theo hướng chụp. Ảnh gốc dời vào `<Mã>/_anh_da_ghep/` (không xóa, không OCR lại). PDF cùng tên đã có: cùng nội dung thì bỏ, khác thì đặt hậu tố `(2)`. Ảnh rời ngay trong thư mục thôn mà tên không có mã thì không ghép, được liệt kê *Ảnh không rõ mã hồ sơ*. Bước 4 cũng ghép ảnh chép tay vào thư mục trước khi OCR (log ghi từng PDF đã ghép).

**Bước 4 — OCR** (bấm *4 · OCR*; chế độ *OCR mới* — chỉ OCR hồ sơ chưa OCR và OCR lại hồ sơ chưa OCR xong, hoặc *Chỉ tạo lại bảng rà soát* — không OCR, dựng bảng mới từ kết quả đã có của một phiên):
1. Ba ô số *Hồ sơ* · *Đã OCR* · *Chờ OCR* cho biết tình trạng đơn vị; ngay trên nút **▶ Chạy** có câu "Đơn vị có N hồ sơ, M đã OCR — lần này OCR K hồ sơ chưa OCR" kèm ước thời gian theo số PDF và số hồ sơ song song (đơn vị chưa có hồ sơ thì chưa có câu này). Hồ sơ đã có kết quả ở phiên của đơn vị hay ở phiên theo ngày nào trước đây (đối chiếu theo mã) được bỏ qua — trừ hồ sơ **chưa OCR xong** (đã OCR ở phiên của đơn vị mà còn trang chưa OCR được): chúng được OCR lại cả hồ sơ, câu ghi "M đã OCR (C chưa OCR xong) — lần này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại", ước thời gian tính cả chúng. File sai tên sẽ bị bỏ qua, ảnh được ghép thành PDF: Bước 4 báo trong log khi chạy.
2. Nút **Tùy chọn** (cùng hàng ô *Chế độ*): giữ tích *Tự xếp hồ sơ vào thư mục riêng*: trước khi OCR, PDF rời được xếp vào `<Mã>/` (bỏ tích = để PDF nguyên chỗ, dòng lệnh `--khong-sap-xep`); ảnh chụp trong `<Mã>/` luôn được ghép thành PDF. *Hồ sơ xử lý song song*: mặc định bằng số nhân CPU (16 trên máy hiện tại); giảm nếu log báo 429 (dịch vụ quá tải). Máy 1 nhân không có ô này, chạy 1 hồ sơ một lúc.
3. Bấm **▶ Chạy** (máy không gọi được model OCR thì nút khóa kèm lời giải thích — OCR chỉ chạy ở máy có 9router). Trước khi tiếp nhận, Bước 4 gửi một yêu cầu thử chỉ chữ: tài khoản trong 9router mất đăng nhập, khóa sai hay hết hạn mức thì dừng ngay với `✗ Model OCR chưa dùng được — …` kèm cách xử lý. Thanh tiến độ hiện "i/N hồ sơ — còn khoảng…"; log gom theo từng hồ sơ (bấm ▸ xem từng trang; khối đang chạy ghi *đang đọc… x/y trang, z trang lỗi*, hồ sơ còn trang lỗi có một dòng `✗ <Mã>: K/N trang chưa OCR — <nguyên nhân>`; cảnh báo tiếp nhận gom theo loại, mỗi loại một dòng có số lượng và vài ví dụ — đủ danh sách ở sheet *File bỏ qua - cảnh báo* của bảng rà soát), log ghi rõ hồ sơ nào "đã OCR ở phiên …" nên bỏ qua. Xong thì khung kết quả ghi "Đã OCR thêm K hồ sơ, bỏ qua M đã có" (có hồ sơ OCR lại thì thêm bao nhiêu xong hẳn, bao nhiêu vẫn còn trang chưa OCR được — hồ sơ nào, đã OCR lại mấy lần, lần sau bấm sẽ thử lại), có nút **Mở thư mục** và liên kết sang trang Rà soát OCR rồi Bước 5. Dòng của hồ sơ mới **nối** vào bảng rà soát của phiên — dòng cũ, chỉnh sửa và trạng thái đã rà soát giữ nguyên.
4. *Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị* (trong **Tùy chọn**, hiện khi đơn vị đã có hồ sơ được OCR; đang tích thì nút đổi thành *Tùy chọn · ép chạy lại*): kết quả cũ của phiên dời vào `dot/ocr_<đơn vị>/_cu_<thời gian>/` (không xóa) rồi OCR lại cả N hồ sơ, tốn hạn mức; phiên cũ theo ngày để nguyên. Ô tự bỏ tích sau khi bấm **▶ Chạy** — lần sau muốn ép lại thì tích lại.
5. Bộ lớn nên tải thử 3–5 hồ sơ, OCR, xem kết quả rồi mới tải nốt — lần sau chỉ hồ sơ mới được OCR.

Máy làm gì với mỗi hồ sơ: dò hướng và xoay thẳng trang → đọc chữ bằng AI (một lượt cả trang, một lượt riêng cho dòng ngày ký và số vào sổ viết tay) → tách từng thẻ trong GT, ghép hai mặt của cùng một người → trích số phát hành, ngày cấp, số vào sổ, chủ, tờ/thửa, diện tích, loại đất, biến động → đối chiếu người trên GT với chủ trên GCN (theo tên; tên trên GCN đọc méo thì theo số giấy tờ; tên lệch một chữ cái như Võ / Vũ vẫn ghép nhưng có ghi chú *gần giống thẻ — xem ảnh*; số giấy tờ lệch một chữ số chỉ được gợi ý, không ghép) → tra mã xã, tính tờ / thửa bản đồ địa chính, nguồn gốc theo sổ đỏ / sổ hồng → lập dòng người–thửa theo quy định nhập (Hướng dẫn chi tiết mục 6).

Trang nào AI không đọc được (hết hạn mức, hết giờ) thì hồ sơ đó ghi **"Chưa OCR xong"** trong bảng rà soát và dòng đỏ `✗` trong log; chờ hạn mức mở lại rồi bấm *OCR mới* lần nữa — chỉ hồ sơ chưa OCR xong được OCR lại (cả hồ sơ, vào cùng phiên; kết quả cũ dời vào `_cu_<giờ>/`, không xóa), hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên: dòng cũ còn *Chưa kiểm* tự đặt *Loại bỏ*, dòng mới nối ở dưới, dòng cũ đã có người rà soát (hoặc app không còn giá trị máy đọc cũ để so) giữ nguyên kèm cảnh báo `⚠` trong log (đặt *Loại bỏ* cho dòng không dùng). Trang lỗi mãi thì lần bấm nào cũng thử lại hồ sơ đó (câu kết quả ghi đã OCR lại mấy lần), mỗi lần có thể nối thêm một loạt dòng mới của hồ sơ — khi đó đối chiếu tay theo ảnh trên một loạt, đặt *Loại bỏ* cho loạt thừa trước Bước 5; muốn thôi thử lại thì tách hồ sơ đó khỏi thư mục của đơn vị. Một hồ sơ lỗi hẳn khi OCR (PDF / ảnh hỏng — log `✗ [i/N] <Mã>: lỗi khi OCR`) cũng không dừng cả lần chạy: các hồ sơ khác vẫn có dòng trong bảng rà soát, hồ sơ lỗi có một dòng *Chưa OCR xong*, Bước 4 kết thúc với khung đỏ "dừng vì lỗi"; hồ sơ lỗi chưa có kết quả nên lần bấm *OCR mới* sau được OCR lại (thay PDF hỏng trước), dòng *Chưa OCR xong* cũ tự đặt *Loại bỏ*.

OCR nhiều máy cùng một phiên và chấm điểm theo bộ chuẩn không còn trên giao diện (người dùng chốt 29/10/2026) — chỉ người bảo trì chạy bằng dòng lệnh.

**Đơn đăng ký chưa có GCN** (chế độ *OCR đơn ĐKĐĐ (chưa có GCN)* ở ô *Chế độ*): thửa chưa có GCN thì hồ sơ là **đơn đăng ký đất đai đã ký** (in từ Bước 3) + **CCCD**; báo cáo nhập C = `CHUACOGIAY_<mã xã>_<tờ>_<thửa>`, *Loại 5*. Khai **mã xã** một lần ở thanh bên (dòng *Mã xã* → **✎ Sửa**, 5 chữ số — chưa khai thì nút Chạy khóa). Đặt mỗi hồ sơ vào **một thư mục con** trong `dau_vao/bieu_mau_da_ky/<thôn>/` (tên tùy ý, PDF hoặc ảnh, tên file tùy ý) rồi **▶ Chạy**: máy tự nhận trang đơn / trang CCCD, đọc tờ và thửa trên đơn, đổi tên thư mục và file thành `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` (`… - GCN.pdf` là đơn, `… - GT.pdf` là CCCD, file gốc trong `_goc/`), kết quả vào phiên riêng `ddk_<thôn>`; mỗi thửa trên đơn một dòng (họ tên / CCCD / ngày sinh / thường trú theo thẻ; tờ, thửa, địa chỉ, loại đất, diện tích theo đơn; lệch tên / số → hàng xanh). Không đọc được tờ/thửa → mã tạm `DDK_CHUA_RO_<tên thư mục>` (hàng đỏ): ở trang Rà soát điền **T**/**U** rồi Lưu, ô **C** tự tính. Trùng tờ-thửa → mã thêm ` (2)`, kiểm rồi *Loại bỏ* bản thừa. Lần sau chỉ làm thư mục mới; chưa chạy trên kho Drive.

## 5. Rà soát kết quả OCR

Trang **Rà soát OCR**: chọn phiên → danh sách dòng (mặc định chỉ *Chưa kiểm*) → mỗi dòng là một cặp **người – GCN/thửa**.

**Khung ảnh** (bên phải, cùng form tự cao vừa cửa sổ trình duyệt; kéo khe giữa form và ảnh sang trái / phải để đổi độ rộng, nhấp đúp khe để về như cũ): nút **GCN** / **GT (thẻ)** nhảy tới loại giấy; ◀ ▶ hoặc phím ←/→ (`PageUp`/`PageDown`) đổi trang; lăn chuột, `+`/`−` hoặc nhấp đúp (×2) phóng quanh con trỏ; kéo để di; `0` vừa khung, `1` kích thước thật; `R` xoay; `T` xem văn bản máy đọc của trang; `M` hoặc nút ⤢ *Mở rộng* cho khung phủ kín cửa sổ trình duyệt (bấm lại hoặc Esc để thu); `F` hoặc ⛶ toàn màn hình thật (Esc thoát). Bấm vào ảnh trước khi dùng phím.

**Chọn dòng**: hàng trên cùng gồm Phiên · Bảng · **Hồ sơ** (👉 = hồ sơ đang xem, chọn hồ sơ khác thì dấu dời theo; chấm màu nặng nhất, số dòng, đã kiểm x/n) · **Dòng người–thửa trong hồ sơ**; hàng dưới: thanh trạng thái — tiến độ cả bảng (thanh xanh đã kiểm, xám loại bỏ, *Đã xong x/n · %*), số đã kiểm / loại bỏ / chưa kiểm — bên phải năm nút chỉ có biểu tượng (rê chuột hiện tên) — phễu **Bộ lọc**, thùng rác **🗑** xóa dòng, **↻ Đọc lại**, ⇄ đổi bên form ↔ khung ảnh (trình duyệt nhớ), **?** cách làm và phím tắt; dưới nữa là các **chip vàng** vấn đề máy phát hiện, gọn một hàng (bấm *▸ N vấn đề* đầu hàng để xem hết, bấm lại để thu).

**Form** (bên trái, cuộn riêng): 30 ô dữ liệu ở trên, tên theo chữ cột báo cáo (`C · Số phát hành GCN` … `AZ · Số CMND trên GCN`; *Thời hạn trên GCN* chỉ là ghi chú, không có ô), ô ngắn ba ô một hàng, ô dài (họ tên, địa chỉ) cạnh một ô ngắn, số tờ / số thửa (T, U, V, W) hai ô một hàng; phần đất ở cuối: *X · Địa chỉ thửa đất* cạnh *AY · Phân loại thửa đất*, rồi loại đất – diện tích – nguồn gốc của mỗi loại đất (1, 2, 3) một hàng ba ô (ô *Loại đất* chọn mã — mã dùng nhiều nhất trong bảng đang mở đứng đầu, rồi ODT, ONT, LUK, LUC, RSX…, rồi mọi mã trong bảng mã loại đất — hoặc gõ mã khác rồi Enter; ô loại đất và diện tích hẹp vừa mã / số, ô nguồn gốc rộng nhất; ô *Diện tích* gõ phần thập phân bằng dấu chấm (`12.5`) — gõ dấu phẩy thì trang báo *Chưa lưu — ô diện tích sai* và không ghi gì); *K · Giới tính* bấm chọn Nam / Nữ; phím Tab đi ngang từng ô theo hàng; ô có 🟨 là ô máy đọc không chắc (trống hoặc mờ). Cuối form: hàng trạng thái — ba ô Chưa kiểm / Đã kiểm / Loại bỏ, ô đang chọn tô màu (xám / xanh / đỏ) — rồi ô ghi chú cạnh ba nút chỉ có biểu tượng (rê chuột hiện tên) — đĩa mềm **Lưu**, mũi tên → **Lưu và sang dòng kế**, dấu cộng **➕ Thêm dòng chép**; sang dòng khác thì form tự cuộn về ô đầu. Phím tắt (ngoài ảnh; Mac dùng ⌘ thay Ctrl): `Ctrl+Enter` lưu, `Ctrl+Shift+Enter` lưu và sang dòng kế.

**Màu chấm đầu mỗi dòng** (cũng là màu hàng trong `ra_soat.xlsx`):
- 🔴 **đỏ**: hồ sơ thiếu GCN hoặc GT, trang chưa OCR xong, người không có thẻ, hoặc không đọc ra thông tin nào → bổ sung giấy / quét lại / chạy lại, hoặc *Loại bỏ* nếu là thẻ rác.
- 🟢 **xanh**: GCN và thẻ không khớp (tên, số giấy tờ cùng loại) hoặc GCN có chuyển nhượng / thừa kế / tặng cho → đọc kỹ phần biến động, chủ hiện tại là người nhận ở câu cuối.
- 🟡 **vàng**: thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc → xem ảnh, điền tay.
- ⚪ không có cảnh báo: vẫn phải đối chiếu bốn trường bắt buộc trước khi đặt *Đã kiểm*.

**Cách làm từng dòng:** đọc các chip vàng phía trên (lý do máy tự phát hiện) → mở đúng trang ảnh → so bốn ô **C** số phát hành, **D** ngày cấp, **I** số định danh, **J** ngày sinh, rồi các ô còn lại → sửa trực tiếp ô sai → đặt **Đã kiểm** (hoặc **Loại bỏ** khi dòng không có căn cứ: thẻ lặp, trang trắng) → *Lưu và sang dòng kế*. Nút **➕ Thêm dòng chép** (dấu cộng cạnh hai nút Lưu, cuối form) thêm một dòng mới chép đủ mọi ô đang hiện trên form của dòng đang xem — kể cả ô vừa gõ chưa Lưu (ô đó cũng được lưu vào dòng đang xem) — cùng hồ sơ và cùng ảnh, *Chưa kiểm*, ghi chú *Chép từ dòng …*, rồi chuyển sang dòng đó để sửa — dùng cho người thứ hai cùng thửa hay thửa thứ hai cùng người; dòng thừa thì xóa bằng **🗑**. Ô *D · Ngày cấp GCN* và *J · Ngày sinh* là ô lịch: bấm biểu tượng lịch để chọn (đổi tháng / năm ở đầu lịch, năm 1800–2100) hoặc gõ ngày / tháng / năm thẳng vào ô; Ô đang là năm sinh trơn (`1965`, GCN chỉ ghi năm) hay chữ không đọc được thành ngày (OCR sai) thì ô lịch trống (rê chuột vào **?** xem giá trị cũ) — Lưu giữ nguyên giá trị đó, chọn ngày để thay. Người / thửa máy không ra dòng nào: bấm **＋** (Thêm dòng chép) trên một dòng cùng hồ sơ rồi sửa các ô. Thêm dòng bằng Excel mà chép một dòng có sẵn thì xóa ô *ID dòng* của dòng chép (giữ ID thì Bước 5 báo ⚠ ID dòng trùng).

Không sửa `ra_soat.xlsx` bằng Excel trong lúc đang sửa trên web; sửa bằng Excel xong bấm **↻ Đọc lại**. Ô đang gõ giữ nguyên tới khi bạn Lưu hoặc bấm **↻ Đọc lại**; bảng bị sửa ngoài (Excel, tab khác vừa lưu) thì Lưu báo *Bảng đã bị sửa ngoài* — bấm **↻ Đọc lại** rồi sửa lại. Mỗi lần lưu đều có bản sao lưu trong `dot/<mã phiên>/log/sao_luu_ra_soat/`.

**Xóa dòng thừa:** Nút thùng rác **🗑** (hàng nút biểu tượng) xóa hẳn dòng thừa (trùng) khỏi bảng: bấm → **Xóa dòng này**, trang tự đọc lại và sang dòng kế (không cần ↻ Đọc lại); bảng được sao lưu trước (trên kho: nội dung dòng ghi vào tab `_NHAT_KY`). Dòng đã xóa không vào báo cáo Bước 5 — muốn giữ dấu vết thì đặt *Loại bỏ*. Không xóa được dòng máy đọc cuối cùng của hồ sơ (lần OCR lại sau sẽ thêm lại cả hồ sơ) và dòng chờ `<Mã>#0` của hồ sơ lỗi — nút khóa, ghi lý do.

## 6. Quy tắc dữ liệu khi rà soát

- **Bốn trường bắt buộc C, D, I, J** quyết định dòng đạt chuẩn (vào sheet *BIEU 01* của báo cáo); dòng đạt chuẩn còn thiếu (J chỉ có năm, thiếu địa chỉ thửa, loại đất thiếu diện tích) tô vàng. Giá trị `0`, "không rõ" hoặc phỏng đoán không được coi là có.
- Ngày nhập đầy đủ `dd/mm/yyyy`; ô *J* theo GCN: GCN chỉ ghi năm sinh thì ghi năm (`1965`). Không suy đoán ngày tháng sinh.
- Số định danh, số phát hành, số vào sổ là **chữ** (giữ số 0 đầu). Số thửa có chữ (`52E`) giữ nguyên.
- **C** là số phát hành đọc trên giấy; không lấy mã trong tên file thay thế khi chưa đọc được giấy. Số GCN trong ghi chú "cấp đổi từ…" là của giấy cũ, không điền.
- Một người một dòng; GCN nhiều người thì nhiều dòng, lặp thông tin thửa. Nhiều thửa thì mỗi thửa giữ tờ/thửa/diện tích riêng, không gộp vào một ô.
- Biến động: đọc cả trước và sau, theo thứ tự thời gian; không âm thầm thay chủ cũ mà mất căn cứ (ghi chú).
- Loại đất ghi theo mã ONT, ODT, CLN, NTS, BHK, LUC, LUK, RSX; mã cũ trên GCN tự quy đổi ("T" → ONT, "Vườn" → CLN…), ô tô vàng kèm ghi chú — đối chiếu ảnh. Trên trang Rà soát OCR ô Z/AE/AJ là ô chọn mã (mã hay gặp đứng đầu) và gõ được mã khác.
- Nguồn gốc (AB/AG/AL) ghi đúng chữ danh sách chọn theo sổ đỏ / sổ hồng (máy dựa vào ngày cấp: trước 10/12/2009 là sổ đỏ) và loại đất ở / loại khác; màu bìa thực tế khác thì sửa.
- AZ = số CMND ghi trên GCN (kể cả trang Những thay đổi); BB ghi `1` khi AZ có số, BE ghi `2` khi I là CCCD 12 số (quy định nhập 05/11/2026).
- Địa chỉ thửa (X) giữ nguyên như GCN. Địa chỉ người sử dụng hiện tại (Q) ghi theo 2 cấp mới (`Thôn …, Xã …, Tỉnh …`); máy không đổi được thì giữ nguyên và ghi chú — người kiểm sửa tay, không đoán.
- Mã xã (cột B): theo mã đã khai ở thanh bên (dòng *Mã xã* dưới ô *Phường / xã*, nút **✎ Sửa**; Cẩm Lý `07519`); địa bàn chưa khai thì tra **theo phường sau sáp nhập** của từng thửa (Việt Yên, quyết định 23/10/2026). Không tra được thì để trống.
- Cột công thức của mẫu (Y tổng diện tích, AC/AD, AH/AI, AM/AN hình thức – thời hạn, AX tên file, BA, BC, BD giấy tờ, BG loại GCN, BI, BJ) không gõ đè; BC/BD chỉ có khi I là CCCD 12 số.
- **V/W** (tờ / thửa bản đồ địa chính): máy tính từ T/U (W = U; V quy đổi tờ theo bảng của địa bàn — Việt Yên: tờ < 55 cộng 100; Cẩm Lý: Đan Hội cũ cộng 176, Vũ Xá cũ cộng 129, Cẩm Lý cũ giữ, xã cũ lấy từ địa chỉ thửa trên GCN, tờ ngoài khoảng giữ nguyên; T trống thì V trống), Bước 5 tính lại khi ô trống; khác bản đồ địa chính hiện hành thì người kiểm sửa tay ở ô *V · Số tờ BĐĐC* / *W · Số thửa BĐĐC* — giá trị sửa được giữ.

## 7. Xuất báo cáo và bàn giao

1. Trang **Chạy bước OCR**, *5 · Báo cáo*: đang chọn một thôn thì chọn phiên (mặc định phiên `ocr_<đơn vị>` của thôn — gồm mọi hồ sơ của mọi lần tải thêm; phiên theo ngày làm trước đây vẫn chọn được) và bảng rà soát. Đang chọn *(cả xã)* thì ô *Thôn đưa vào báo cáo gom* liệt kê các thôn đã OCR xong (mặc định chọn hết; mỗi thôn dùng bảng `ra_soat.xlsx` của phiên đó), thôn chưa OCR xong ghi ở dòng *Thôn chưa OCR xong (không có trong báo cáo)*. Chế độ mặc định *Chỉ xuất khi mọi dòng đạt chuẩn*: chỉ xuất khi **mọi dòng** đã *Đã kiểm* và đủ C/D/I/J; còn dòng chưa đạt thì dừng và nói rõ bao nhiêu dòng. Chế độ *Tách: dòng chưa đạt sang sheet riêng* xuất dòng đạt chuẩn, dòng chưa đạt sang sheet *Chưa đạt chuẩn*. Ô *Xuất kèm hồ sơ GCN/GT* (cạnh *Chế độ xuất*; dòng lệnh `--xuat-ho-so`) chép kèm file GCN và GT của các hồ sơ có trong báo cáo vào thư mục `<tên báo cáo>_ho_so` cạnh file báo cáo: *Mỗi hồ sơ một thư mục* — mỗi hồ sơ một thư mục con đặt theo mã hồ sơ (ví dụ `AA 123456`), bên trong là file GCN và GT của hồ sơ đó; *Chung một thư mục* — mọi file chung một thư mục, tên file mở đầu bằng mã hồ sơ, trùng tên thì thêm ` (2)` — không đè. Mặc định *Không xuất*. Chỉ chép, file gốc trong `ho_so/` giữ nguyên; hồ sơ chỉ có dòng *Loại bỏ* hoặc chưa đạt chuẩn không được chép. Bấm 📂 Mở thư mục ở khung kết quả để mở. Chế độ kho chưa dùng được (ô khóa).
2. Báo cáo ghi vào `dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx` (phiên theo ngày trước đây: không có `<đơn vị>`; mỗi lần xuất một file mới, không đè file cũ): theo mẫu mới: sheet *BIEU 01* (dữ liệu từ dòng 5; giữ CachNhap, danh mục, danh sách chọn, công thức của mẫu — BC/BD chỉ khi I là CCCD 12 số; dòng cần bổ sung tô vàng), thêm sheet *DoiChieu* ở cuối; mọi ô người kiểm sửa khác máy đọc ghi `cũ → mới` cùng ghi chú vào *DoiChieu*; dòng *Loại bỏ* không vào báo cáo nhưng được liệt kê ở *DoiChieu*. Báo cáo gom nhiều thôn ghi vào `bao_cao_ocr/BaoCao_ThuThap_OCR_<xã>_<ngày>_<giờ>.xlsx` của địa bàn (kiểm công thức ở `bao_cao_ocr/log/`), ghi chú *DoiChieu* mở đầu bằng *Thôn: <tên>*; báo cáo gom chỉ chạy ở chế độ máy.
3. Máy tính lại công thức bằng LibreOffice và kiểm (không `#REF!`, Y = AA+AF+AK, BC = I khi I là CCCD 12 số, còn đủ công thức của mẫu, mã xã dạng chữ…). Dòng cuối log phải là **BÁO CÁO ĐẠT KIỂM CÔNG THỨC**; kết quả kiểm lưu ở `dot/<mã phiên>/log/<tên báo cáo>_kiem.json`.
4. Xuất xong, Bước 5 tự đánh dấu sổ theo dõi (`theo_doi/THEO_DOI_GCN.xlsx`, sao lưu trước khi ghi): mỗi dòng đạt chuẩn của báo cáo, theo mã tờ-thửa từ ô V/W (tờ / thửa BĐĐC — máy tính từ T/U, tờ quy đổi theo bảng của địa bàn — Việt Yên: tờ < 55 cộng 100; Cẩm Lý: Đan Hội cũ cộng 176, Vũ Xá cũ cộng 129, Cẩm Lý cũ giữ, xã cũ lấy từ địa chỉ thửa trên GCN; W = U; người kiểm sửa tay khi khác bản đồ), đặt *Đã thu GCN* = "Đã thu GCN" (ô đang trống hoặc "Chưa"; "Không áp dụng" giữ nguyên) và điền *Mã hồ sơ* khi ô trống — không đụng cột khác. Log mục [5] ghi số thửa đã đánh dấu, mã tờ-thửa không có trong sổ, dòng thiếu V/W, thửa sổ đã có Mã hồ sơ khác (giữ mã trong sổ). Sổ đang mở trong Excel thì báo *Không ghi được sổ* — báo cáo vẫn xong, đóng Excel rồi chạy lại Bước 5. Chế độ kho chưa tự đánh dấu (làm ở trang Sổ theo dõi); dòng lệnh tắt bằng `--khong-cap-nhat-so`.
5. Bàn giao: file báo cáo + thư mục hồ sơ `<tên báo cáo>_ho_so` (ô *Xuất kèm hồ sơ GCN/GT*), hoặc thư mục `dot/<mã phiên>/ho_so/` (mỗi hồ sơ một thư mục chứa PDF gốc kèm ảnh trang, JSON). Nén cả thư mục phiên nếu cần gửi đi; file sai quy cách nằm trong `ho_so/_bo_qua/` và được liệt kê ở sheet *File bỏ qua*.

## 8. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Trang Báo cáo ngày báo `Chưa có file báo cáo ngày` / `Đang có người giữ "…:bao_cao_ngay"` | Tải file mẫu BÁO CÁO HẰNG NGÀY của phường lên ở ngay trang đó; máy khác hoặc lịch 2 giờ đang cập nhật thì chờ một lúc rồi bấm lại (khóa tự hết sau 10 phút) |
| Bước 4 ở trang Chạy bước OCR báo `Máy này không gọi được model OCR (…)` (nút Chạy khóa) | OCR chỉ chạy ở máy có 9router. Máy đó: mở 9router, kiểm `NINE_ROUTER_API_KEY` trong `.secrets/khoa_api.env`, mở lại giao diện. Máy khác: chạy OCR ở máy có 9router; máy này vẫn tải hồ sơ lên, *Chỉ tạo lại bảng rà soát* và rà soát. Luồng Excel không cần |
| Bước 4 không có câu "Đơn vị có N hồ sơ …" dưới các ô; chạy thì log báo `Nguồn có 0 hồ sơ` rồi `✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị …; tải hồ sơ vào … rồi chạy lại)` | Thôn ở ô *Thôn / TDP* chưa có hồ sơ: tải hồ sơ lên ở nút **📎** cạnh ô *Chế độ* (hoặc chọn đúng thôn) rồi chạy |
| Chạy bước OCR ở *(cả xã)*: Bước 4 khóa, báo `N hồ sơ chưa chia vào thôn (trong dau_vao/ho_so_quet/<xã>/) …` | Địa bàn đã có danh sách thôn nên OCR theo từng thôn: chuyển các thư mục `<Mã>/` trong thư mục cả xã vào `dau_vao/ho_so_quet/<Thôn>/` (Explorer), chọn thôn ở ô *Thôn / TDP* rồi OCR. *(cả xã)* chỉ để xuất báo cáo gom ở Bước 5 |
| Đầu trang Chạy bước OCR báo đỏ `Tên đơn vị "…" không dùng được …` | Tên thôn / tổ có ký tự không đặt được tên thư mục (`/ \\ : * ? " < > \\|`, dấu chấm cuối, tên thiết bị Windows như `CON`): chọn thôn khác ở ô *Thôn / TDP*, sửa tên trong danh sách thôn (nút **✎ Sửa danh sách**), hoặc đặt lại tên tổ ở Bước 1 |
| Bước 4 dừng `✗ Phiên ocr_… đang là phiên OCR của đơn vị "…"` (đầu trang Chạy bước OCR cảnh báo vàng "Đơn vị … cũng ra mã phiên …") | Hai tổ tên chỉ khác dấu / ký tự (ví dụ *Xuân Đông* và *Xuân Động*) ra cùng mã phiên nhưng hồ sơ ở hai thư mục — app không cho dùng chung một phiên (khỏi dồn hồ sơ hai tổ vào một bảng, khỏi dời mất kết quả tổ kia khi Ép chạy lại). Tổ OCR trước giữ phiên; đặt lại tên một tổ cho khác chữ ở Bước 1 (ô *Tổ dân phố của phiên*), hoặc nhờ người bảo trì chạy dòng lệnh với mã phiên khác |
| Tải hồ sơ: `file chỉ tên loại mà không có thư mục <Mã>/ chứa nó …` | Đã kéo thả thư mục vào khung — Streamlit chỉ gửi tên file, mất tên thư mục `<Mã>/` nên không biết mã. Chọn thư mục bằng dòng **Chọn Thư mục** của nút 📎 (hộp chọn thư mục của Windows), hoặc đổi tên file thành `<Mã> - GCN.pdf` / `<Mã> - GT.pdf` rồi tải lại |
| Tải hồ sơ: `… tên file không đúng cú pháp <Mã> - GCN.pdf / <Mã> - GT.pdf …` | Đổi tên đúng `<Mã> - GCN.pdf` / `<Mã> - GT.pdf` (hoặc để `GCN.pdf` / `GT.pdf` trong thư mục mang tên mã, có chữ số) rồi tải lại; file khác đã nhận vẫn giữ |
| Tải hồ sơ: `đã có … KHÁC nội dung — không đè …` | Đã có file cùng tên khác nội dung trong hồ sơ đó: đúng là bản bổ sung thì đổi tên có hậu tố (ví dụ `<Mã> - GT_2.pdf`) rồi tải lại; cùng nội dung thì app chỉ báo đã có |
| Log có `✗ HẾT HẠN MỨC 9router` | Hết hạn mức dịch vụ: đợi mở lại rồi bấm *OCR mới* lần nữa — chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên (không cần *Ép chạy lại*) |
| Bước 4 dừng ngay `✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: …` | Trước khi tiếp nhận, Bước 4 gửi một yêu cầu thử nhỏ qua combo; câu ghi nguyên nhân: *tài khoản … trong 9router mất đăng nhập* → mở dashboard 9router đăng nhập lại tài khoản đó; *khóa API sai* → kiểm `NINE_ROUTER_API_KEY`; *hết hạn mức* → Quota Tracker. Xong bấm *OCR mới* lần nữa — chưa hồ sơ nào bị tiếp nhận / OCR. Trước khi chạy, trang chỉ kiểm kết nối tới 9router nên nút **▶ Chạy** vẫn mở |
| Log Bước 4 có `✗ 9router đang lỗi / quá tải: x/30 trang gần nhất …` | Gần mọi trang lỗi máy chủ (HTTP 5xx) / hết giờ chờ: Bước 4 vẫn chạy tiếp nhưng các trang đó ghi *Chưa OCR xong*. Bấm **⏹ Dừng**, giảm *Hồ sơ xử lý song song* (ví dụ 4), xem dashboard 9router, rồi bấm *OCR mới* lần nữa — hồ sơ chưa OCR / chưa OCR xong được OCR lại |
| Log Bước 4 có `✗ Tài khoản trong 9router mất đăng nhập …`, rồi `✗ Ngừng nhận hồ sơ mới: N hồ sơ chưa OCR` | Tài khoản phía sau combo (tên ở dòng ✗ của hồ sơ, ví dụ `tài khoản codex/… trong 9router mất đăng nhập`) cần đăng nhập lại — 9router vẫn trả HTTP 503, không phải quá tải. Bước 4 tự ngừng nhận hồ sơ mới; mở dashboard 9router đăng nhập lại tài khoản đó rồi bấm *OCR mới* lần nữa: hồ sơ chưa làm và chưa OCR xong được OCR lại |
| Log Bước 4: PDF không mở được nằm trong *File bỏ qua* | File quét hỏng: xin lại / quét lại đúng file nêu tên, thay vào thư mục `<Mã>/` của thôn rồi bấm *OCR mới* lần nữa |
| Log Bước 4 có `✗ [i/N] <Mã>: lỗi khi OCR — …`, cuối log `✗ N hồ sơ lỗi khi OCR (…)` | Một hồ sơ không OCR được; hồ sơ khác vẫn có dòng trong bảng rà soát, hồ sơ lỗi có dòng đỏ *Chưa OCR xong*: thay PDF hỏng trong thư mục hồ sơ của đơn vị (chế độ kho: nhờ quản trị thay trên Drive) rồi bấm *OCR mới* lần nữa — hồ sơ lỗi chưa có kết quả nên được OCR lại, dòng *Chưa OCR xong* cũ tự đặt *Loại bỏ*. Nhiều hồ sơ cùng ghi `BrokenProcessPool: tiến trình con bị ngắt …` (chạy song song): máy thiếu RAM hoặc một tiến trình con sập làm mọi hồ sơ còn chờ cùng rơi — thường không phải lỗi file: giảm *Hồ sơ xử lý song song* rồi bấm *OCR mới* lần nữa; hồ sơ nào vẫn lỗi mới là PDF hỏng |
| Log Bước 4 có `⚠ <Mã> đã OCR ở phiên … nhưng nguồn có PDF khác bản đã OCR …` | Hồ sơ đã OCR mà thư mục của đơn vị có PDF mới / khác cùng mã: không OCR lại hồ sơ đó. Muốn OCR lại: *Ép chạy lại* (cả đơn vị), hoặc nhờ người bảo trì chạy riêng hồ sơ đó |
| Bước 4 xong với `✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR` | Mọi hồ sơ của đơn vị đã OCR (ở phiên của đơn vị hay phiên theo ngày trước đây): tải thêm hồ sơ rồi bấm lại, hoặc *Ép chạy lại* nếu muốn OCR lại tất cả |
| Chế độ *OCR đơn ĐKĐĐ* báo đỏ `Địa bàn chưa khai mã xã …` (nút Chạy khóa) | Bấm **✎ Sửa** ở dòng *Mã xã* dưới ô *Phường / xã* của thanh bên, gõ 5 chữ số (Cẩm Lý `07519`), **Lưu** rồi chạy lại |
| Log Bước 4 (đơn ĐKĐĐ): `⚠ N hồ sơ chưa đọc được tờ / thửa trên đơn (mã tạm, C trống): DDK_CHUA_RO_…` | Ở trang Rà soát OCR (phiên `ddk_<thôn>`) mở hồ sơ mã tạm, xem ảnh đơn, điền **T**/**U** rồi Lưu — C tự thành `CHUACOGIAY_…` |
| Log Bước 4 (đơn ĐKĐĐ): `⚠ N file nằm rời ngay trong thư mục đơn vị … bỏ qua` | Mỗi hồ sơ (đơn + CCCD) phải nằm trong một thư mục con của `dau_vao/bieu_mau_da_ky/<thôn>/`: tạo thư mục cho từng hồ sơ rồi chuyển file vào, chạy lại |
| `Mã phiên "…" không dùng được: …` (đỏ dưới ô *Mã phiên mới*) | Mã có `/ \\ : * ? " < > \\|`, là `.` / `..` hoặc để trống: gõ lại chỉ chữ, số, gạch dưới, gạch ngang (ngày `29-10`, không `29/10`) |
| Bước 5: `⚠ Bảng rà soát có N ID dòng trùng …` (bấm ▸ để xem ID, số dòng, họ tên) | Dòng chép trong Excel giữ nguyên ô *ID dòng*: chép để thêm người thì xóa ô ID của dòng chép, dán trùng thì xóa dòng thừa |
| Bước 5: `✗ Không đọc được tong_ket.json …` / `✗ Không đọc được manifest.json …` | File nội bộ của phiên bị hỏng hoặc bị xóa / dời: tong_ket hỏng → đổi tên file đó rồi chạy Bước 4 chế độ *Chỉ tạo lại bảng rà soát*; manifest mất → chép lại từ bản sao (`_cu_…` của phiên) hoặc *Ép chạy lại* Bước 4 |
| Bản đồ: `Tờ N (…): không đọc được N.json …` / `… không có sheet "CAP NHAT" …` | JSON tờ hỏng: chọn file .dgn của tờ rồi **Đọc lại**. Bảng cập nhật bị đổi tên sheet trong Excel: đổi lại đúng `CAP NHAT`, lưu, đóng Excel, tải lại trang |
| Báo cáo ngày: `Không đọc được bao_cao_ngay.json (…)` | Tóm tắt lần trước ghi dở hoặc kho lỗi; file báo cáo không sao: bấm **▶ Cập nhật hôm nay** để ghi lại |
| File không được OCR, nằm trong *File bỏ qua* | Tên sai quy cách (`-GTN`, thiếu mã, không phải PDF hay ảnh): đổi tên đúng, tải lại rồi bấm *OCR mới* — chỉ hồ sơ chưa OCR được làm |
| Tải lên / log Bước 4: `Ảnh không rõ mã hồ sơ — …` | Ảnh nằm rời ngay trong thư mục thôn mà tên không có mã: đổi tên thành `<Mã> - GCN 1.jpg` / `<Mã> - GT 1.jpg`, hoặc đặt ảnh vào thư mục `<Mã>/`, rồi tải lại / chạy lại |
| Chế độ kho: `Ảnh chụp trên kho chưa được ghép thành PDF — ghép trên máy rồi tải PDF lên kho` | Kho chưa ghép ảnh: ghép ảnh thành PDF ở máy chạy chế độ máy (hoặc phần mềm quét), rồi tải `<Mã> - GCN.pdf` / `<Mã> - GT.pdf` lên |
| Bước 5 (*(cả xã)*, dòng lệnh `--ca-xa`): `✗ --ca-xa: địa bàn chưa có danh sách thôn …` / `✗ --ca-xa: chưa thôn nào OCR xong …` | Chưa có `thon.json`: thêm thôn bằng nút **✎ Sửa danh sách** ở ô *Thôn / TDP*. Chưa thôn nào OCR xong: OCR ít nhất một thôn (Bước 4) rồi xuất. Thôn chưa OCR xong chỉ được liệt kê `⚠ Thôn chưa có phiên OCR xong, không có trong báo cáo: …`, báo cáo vẫn xuất |
| Bước 5 trên kho: `Báo cáo gom nhiều thôn chưa chạy được trên kho Drive …` | Báo cáo gom chỉ chạy ở chế độ máy: chọn một thôn để xuất báo cáo của thôn đó, hoặc gom ở máy chạy chế độ máy |
| Log Bước 5 mục [5]: `⚠ N mã tờ-thửa (V/W) không có trong sổ …` / `⚠ N dòng không có Số tờ / Số thửa BĐĐC (V/W) …` / `⚠ N thửa sổ đã có Mã hồ sơ khác …` (bấm ▸ ở dòng ⚠ để xem đủ danh sách mã tờ-thửa / dòng) | Sổ theo dõi chưa có thửa đó (chạy Bước 2 với phiên Bước 1 có thửa), ô V/W trống hay sai (sửa ở trang Rà soát OCR rồi xuất lại), hoặc thửa đã gắn hồ sơ khác (kiểm tay — sổ giữ mã cũ). Thửa khác vẫn được đánh dấu |
| Log Bước 5: `⚠ Không ghi được sổ … (đang mở trong Excel?)` | Đóng `THEO_DOI_GCN.xlsx` trong Excel rồi chạy lại Bước 5 (báo cáo đã xuất; thửa đã đánh dấu thì lần sau chỉ báo đã có) |
| Dòng 🔴 "Trên GCN, thiếu GT" | Chưa quét thẻ của người đó: tải bổ sung `<Mã> - GT.pdf`. Hồ sơ đã OCR nên lần OCR sau chỉ cảnh báo *PDF khác bản đã OCR*: thêm dòng của người đó (nút **＋** Thêm dòng chép trên dòng cùng hồ sơ) rồi sửa theo ảnh thẻ, hoặc *Ép chạy lại* / nhờ người bảo trì chạy riêng hồ sơ đó |
| Bước 5 dừng `Còn N dòng chưa đạt chuẩn` | Rà soát nốt, hoặc dùng chế độ *Tách* |
| `Chưa lưu — ô diện tích sai: AA: "12,5" — dùng dấu chấm . …` (Rà soát OCR) | Ô *AA · Diện tích 1* / *AF · Diện tích 2* / *AK · Diện tích 3* gõ phần thập phân bằng dấu chấm: sửa `12,5` thành `12.5`. Chưa ghi gì, các ô đã gõ còn trên form |
| `Không ghi được: bảng đang mở trong Excel` | Đóng `ra_soat.xlsx` trong Excel rồi Lưu lại |
| `LibreOffice không chuyển được … Chi tiết: mã thoát …` (Bước 0 / Bước 1) hoặc `LibreOffice không tạo file — chạy lại Bước 5 …` (Bước 5, báo cáo bị đánh dấu chưa đạt) | Chạy lại bước đó; còn lỗi thì mở Task Manager, kết thúc `soffice.exe` / `soffice.bin` rồi chạy lại (Bước 0 / Bước 1: file `.xls` / `.ods` LibreOffice không mở được thì mở bằng Excel, **Lưu dưới dạng .xlsx**, chọn file `.xlsx` đó rồi chạy lại). Câu lỗi có `đường dẫn quá dài`: thư mục dữ liệu nằm sâu quá — báo người bảo trì chuyển về thư mục ngắn như `C:\\BaNin` |
| `Không tìm thấy LibreOffice` | Cài LibreOffice để kiểm công thức; báo cáo vẫn tạo nhưng bị đánh dấu chưa đạt nghiệm thu |
| Bản đồ: tờ báo `Bản vẽ không có đoạn nào làm ranh thửa được…` | File .dgn trống, chỉ có lưới km / khung tờ, hoặc chọn nhầm file không phải bản đồ địa chính: kiểm tra trong MicroStation, tải đúng file rồi đọc lại |
| Bản đồ: tờ chỉ hiện hình thoi nhỏ xíu ở chỗ số thửa, không thấy ranh thửa | Tờ đọc trước 31/10/2026 nhận nhầm hình ký hiệu quanh số thửa làm ranh: chọn dòng file .dgn của tờ rồi **Đọc lại** |
| Trang Bản đồ (ô đỏ): `MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation đang mở …` | Lưu và đóng MicroStation đang mở (hoặc chờ lượt đọc ngầm xong — `xuat_ban_do_ngam.py --trang-thai`) rồi **Đọc lại**. MicroStation ngầm sót lại vì giao diện bị đóng giữa lúc đọc thì lần đọc sau tự tắt (chế độ máy: đọc lại cùng bộ; chế độ kho: đọc bộ nào cũng được); vẫn báo mà không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc): bấm **⏹ Dừng** ở trang Bản đồ (rồi **Xác nhận dừng**) nếu trang còn hiện lượt đọc đang chạy, không thì tắt `ustation.exe` trong Task Manager |
| "Địa bàn vừa được đổi ở tab khác … thao tác vừa bấm KHÔNG được thực hiện" | Tab khác của giao diện vừa đổi ô Địa bàn: trang đã theo địa bàn mới; kiểm lại rồi bấm lại nếu vẫn cần |
| Bản đồ: `Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc…` | Tab khác vừa đổi ô Địa bàn đúng lúc chọn file .dgn: file không được lưu vào địa bàn mới; kiểm lại địa bàn và bộ rồi chọn lại file |
| Tải lên kho: `đã có … trên kho (chỉ khác hoa/thường)…` | Đã có file cùng tên chỉ khác chữ hoa / thường: tải lại đúng tên cũ (thay bản cũ được với .dgn) hoặc đặt tên khác |
| Báo cáo ngày (kho): `… trên kho đã đổi … đọc lại rồi làm lại` | File báo cáo trên kho vừa bị thay giữa lúc cập nhật: kiểm file trên Drive rồi bấm **▶ Cập nhật hôm nay** lại |
| Chế độ kho: mọi trang chỉ nhắc đăng nhập / thanh bên có nút *Đăng nhập lại* | Chưa đăng nhập hoặc đăng nhập hết hạn (7 ngày): bấm **Đăng nhập Google** / **Đăng nhập lại** ở thanh bên |
| "Gmail này chưa được chia sẻ địa bàn …" / "Chỉ có quyền xem …" | Vừa đổi Gmail hoặc quản trị vừa thu quyền: chọn địa bàn khác ở ô Địa bàn, hoặc nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa |
| "Không đọc được danh sách địa bàn trên kho: …" | Mất mạng, Drive chậm hoặc đăng nhập hết hạn: kiểm mạng rồi tải lại trang (F5); hết hạn thì bấm **Đăng nhập lại** |
| "Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho" | Gmail của bạn chưa được cấp địa bàn nào: bấm **Thêm địa bàn** gửi yêu cầu cho quản trị, hoặc nhờ quản trị cấp quyền |
| Thanh bên / Bước 0: "Bản ghi dung lượng kho … không đọc được" | File số liệu dung lượng của máy quản trị lệch bản mã hoặc bị sửa tay: báo quản trị; các việc khác vẫn làm bình thường (bước vẫn chạy và đẩy kết quả lên kho, chỉ thiếu thanh dung lượng kho) |
| "Không giải phóng được khóa: …" | Mất mạng / hết hạn đăng nhập đúng lúc bấm: có mạng lại thì bấm lại (khóa không bỏ được tự hết sau 10 phút) |
| "Đăng nhập không xong: …" | Làm theo câu báo: bấm Hủy trên trang Google → **Đăng nhập Google** lại và chọn Cho phép; thiếu quyền → tích đủ ô Drive, Sheets; mất mạng → kiểm mạng. "lỗi chương trình" → gửi phần *Chi tiết* cho quản trị |
| "Không đọc được sổ trên kho Drive: …" / "Không đọc được kho Drive: …" / "Không đọc được ảnh trang trên kho Drive: …" | Mất mạng hoặc đăng nhập hết hạn lúc đọc: kiểm mạng rồi bấm **↻ Đọc lại** / tải lại trang (F5); hết hạn thì bấm **Đăng nhập lại** ở thanh bên |
| Sổ theo dõi: `Sổ … không có sheet "THEO DÕI"` | Sheet bị đổi tên / xóa trong Excel: mở sổ, đặt lại tên sheet `THEO DÕI` (hoặc lấy bản trong `theo_doi/sao_luu/`) rồi tải lại trang |
| Sổ theo dõi: "Không lưu được: Dòng có Mã tờ-thửa trống …" | Sổ có dòng gõ tay dưới bảng không có Mã tờ-thửa: điền Mã tờ-thửa cho dòng đó bằng Excel, hoặc bấm **↻ Đọc lại** bỏ sửa ở dòng đó rồi sửa lại các thửa khác |
| Rà soát OCR / Bước 5: "Không đọc được bảng rà soát … file hỏng hoặc ghi dở" | Bảng `ra_soat.xlsx` cụt (Bước 4 bị Dừng giữa lúc lưu, chép dở): lấy bản sao lưu trong `log/sao_luu_ra_soat/` của phiên, hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ *Chỉ tạo lại bảng rà soát* |
| Rà soát OCR (kho), cảnh báo vàng "… bị ghi nhầm — xem lịch sử phiên bản của Sheet" | Có người sắp xếp / chèn dòng trên web đúng lúc bạn lưu: giá trị của bạn đã vào đúng dòng; mở lịch sử phiên bản của Google Sheet, khôi phục ô của dòng bị ghi nhầm |
| Rà soát OCR (kho): "Không lưu được lên kho: bảng … không còn ở phiên … (máy khác vừa chạy lại Bước 4…) — chưa ghi gì" | Máy khác vừa *Ép chạy lại* Bước 4 phiên này, bảng bạn đang sửa đã dời vào `_cu_<giờ>/`: không ghi gì. Bấm **↻ Đọc lại** (Bước 4 đang chạy thì chờ xong) rồi rà soát trên bảng mới |
| `Đang có người giữ "…"` | Máy khác đang chạy cùng việc: chờ xong; máy đó đã dừng / treo thì bấm **Giải phóng khóa của máy này** trên máy đó, hoặc chờ 10 phút |
| Tải lên báo "đã có file cùng tên trên kho" | Kho không ghi đè: đổi tên file rồi tải lại |
| Chế độ kho, Bước 4 (*Tự xếp hồ sơ vào thư mục riêng*): "… vừa được tải lên (mới nhất …) — có người đang tải lên?" hoặc "Dừng sắp xếp sau N/M file đã dời" | Có người đang tải file thẳng lên thư mục hồ sơ quét trên web Drive, hoặc máy khác vừa tải qua app: chờ tải xong, đến giờ ghi trong thông báo thì chạy lại. Tải hồ sơ lên bằng app, không kéo thả trên web Drive |
| Chữ tiếng Anh trên trang: *Drag and drop files here*, nút *Upload* / *Upload directories*, *… per file*, *Running…* / *Stop*, *Download as CSV* | Chữ cố định của Streamlit, không dịch được: kéo thả file vào khung hoặc bấm *Upload* để chọn file, *Upload directories* để chọn cả thư mục (*… per file* = dung lượng tối đa mỗi file); *Running…* / *Stop* ở góc trên phải là trang đang vẽ lại, không phải nút dừng bước (dừng bước dùng **⏹ Dừng**); *Download as CSV* tải bảng đang xem |
| Chế độ kho, Bước 0 (luồng Excel) / Bước 4 báo ⚠ "… file/thư mục trùng tên trong cùng thư mục trên kho" | Trên kho có hai file (hoặc hai thư mục) cùng tên ở cùng chỗ; app chỉ đọc bản tải lên sớm nhất, bản kia bị bỏ qua. Gửi danh sách trong thông báo cho quản trị để giữ bản đúng, bỏ bản kia, rồi chạy lại bước đó |
| Chế độ kho: dưới nút **⬇ Tải về** hiện chữ đỏ "Failed to generate file for download" | App không đọc được kết quả từ kho (mất mạng, đăng nhập hết hạn — xem thanh bên): bấm **↻ Đọc lại kho** rồi bấm Tải về lại, hoặc bấm **Mở trên Drive** để tải trên trình duyệt |
| Lưu dòng báo "đã được sửa ở trình duyệt" | Người khác vừa sửa ô đó trên Google Sheet: ô đó không lưu; cảnh báo ghi cả giá trị trên Sheet lẫn giá trị bạn vừa nhập, form đã hiện giá trị trên Sheet, trạng thái (nếu vừa đổi) chưa đổi — chọn giá trị đúng rồi lưu lại |
| "Kho đã dùng …%" / "Kho gần đầy" (thanh bên báo vàng / đỏ, bộ chạy báo `… KHÔNG đẩy (kho từ 95%)`; tải lên báo `Không tải lên kho được: Kho gần đầy …`) | Báo quản trị (nâng gói lưu trữ hoặc dọn `_cu_*`, thùng rác). Từ 95 % kết quả giữ ở máy: dọn xong bấm **⬆ Đẩy tiếp lên kho**; file chưa tải thì tải lại |
| Đẩy tiếp báo `<lần chạy> đang chạy ở tiến trình khác trên máy này (PID …) — không đẩy tiếp` | Lần chạy đó (mở ở cửa sổ dòng lệnh) chưa xong: chờ nó xong, nó tự đẩy kết quả |
| Lưu bảng báo "khóa trùng trong bảng — sửa trên Sheet trước" | Google Sheet có hai dòng cùng khóa (cùng ID dòng / Mã tờ-thửa): mở Sheet, xóa dòng thừa rồi lưu lại |
| Log bộ chạy: `⚠ Bảng TRANG_THAI: phiên …: Khóa "…" trùng trong bảng …` | Bảng có hai dòng cùng phiên (thêm tay trên web, hoặc hai máy cùng thêm trước 29/10/2026 — nay máy thêm dòng mới trong khóa ngắn nên không còn): xóa dòng thừa trên Google Sheet TRANG_THAI của địa bàn (bảng chỉ để xem nhanh, bước vẫn xong) |
| Trang Bản đồ (chế độ kho): rời ô cập nhật thửa quay lâu rồi báo `Google Sheets quá hạn mức (429 …) … chờ khoảng một phút rồi sửa lại ô` | Cả nhóm vượt số lượt đọc/ghi Google Sheets mỗi phút (60/người, 300 cả nhóm): ô đó chưa lưu — chờ khoảng một phút rồi sửa lại ô; nhiều người cùng nhập thì giãn ra |

'''
    if not quan_tri:
        md = re.sub(r'\n\*\*Máy quản trị — trang Quản trị kho\*\*[^\n]*\n', '\n', md)
    if hoi_dap:
        md += f'\n## {dict(MUC)["hoi_dap"]}\n\n' + hoi_dap_markdown(quan_tri) + '\n'
    return md


# ---------------------------------------------------------------- Hỏi đáp (trang Hỏi đáp của giao diện; mục 8 của HUONG_DAN_SU_DUNG.md)
HOI_DAP_MO_DAU = ('Câu hỏi thường gặp của người dùng app, chia theo nhóm. Đường dẫn tính từ thư mục địa bàn `data/<tỉnh>/<phường>/` '
                  '(chế độ kho: cùng cây đó trên Google Drive). Lỗi khác: tra đúng câu trên màn hình trong bảng lỗi thường gặp.')

# (nhóm, câu hỏi, trả lời) — trả lời là Markdown. Trang Hỏi đáp vẽ mỗi câu một expander theo nhóm; hoi_dap_markdown() dựng mục Hỏi đáp
# của noi_dung() (mục 9) và của HUONG_DAN_SU_DUNG.md (mục 8) từ cùng danh sách này — sửa ở đây rồi chép Markdown sang HUONG_DAN
# (tests/test_ui_pages.py so khớp từng chữ). Không có dữ liệu cá nhân.
HOI_DAP = [
    ('Chung',
     'Mỗi bước cần gì, ra gì, chạy được khi nào?',
     '''| Bước | Cần gì (đặt ở đâu) | Ra gì (ở đâu) | Chạy được khi |
|---|---|---|---|
| **0 · Kiểm tra** (luồng Excel) | *File TDP mới* (bắt buộc), *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* trong `dau_vao/excel/`; mã phiên định dùng | Chỉ log ✓/⚠/✗, không tạo file | Luôn bấm được; có ✗ thì sửa trước khi chạy Bước 1 |
| **1 · Phân loại** | Cùng bộ Excel đã kiểm; mã phiên mới; tên tổ dân phố | `dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` (+ `phan_loai.json`) | Đã chọn *File TDP mới* và *Tổ dân phố của phiên* |
| **2 · Sổ theo dõi** | Một phiên đã chạy Bước 1 | `theo_doi/THEO_DOI_GCN.xlsx` — một sổ cho cả địa bàn, bản cũ sao lưu ở `theo_doi/sao_luu/` | Có phiên Bước 1; sổ không đang mở trong Excel |
| **3 · Đơn Word** | Sổ theo dõi đã nhập cột vàng | `dot/<mã phiên>/bieu_mau/`: `dat_o/`, `nong_nghiep_1chu1thua/`, `nong_nghiep_1chunhieuthua/` + `LY_DO_CHUA_TAO_<mã phiên>.xlsx` | Có sổ theo dõi; thửa chưa đủ điều kiện không in mà ghi lý do vào `LY_DO_CHUA_TAO` |
| **4 · OCR** | `<Mã> - GCN.pdf`, `<Mã> - GT.pdf` (hoặc thư mục `<Mã>/`, ZIP, ảnh chụp — tự ghép thành PDF) trong `dau_vao/ho_so_quet/<thôn>/` — thôn chọn ở ô *Thôn / TDP*, tải lên ở nút **📎** cạnh ô *Chế độ* | `dot/ocr_<đơn vị>/`: `ho_so/<Mã>/` (bản sao PDF, ảnh từng trang, dữ liệu máy đọc), `ra_soat.xlsx` (hồ sơ mới nối thêm dòng), `manifest.json`, `tong_ket.json` | Đã chọn một thôn (không phải *(cả xã)*), thôn có hồ sơ, máy có 9router và khóa OCR; chỉ OCR hồ sơ chưa OCR (*Ép chạy lại*: OCR lại tất cả) |
| **5 · Báo cáo** | Phiên Bước 4 đã rà soát (mặc định phiên của thôn; *(cả xã)*: các thôn đã OCR xong); mẫu báo cáo trong `data/templates/excel/`; LibreOffice | `dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx` + `dot/<mã phiên>/log/<tên báo cáo>_kiem.json` (gom nhiều thôn: `bao_cao_ocr/BaoCao_ThuThap_OCR_<xã>_<ngày>_<giờ>.xlsx`); sổ theo dõi được đánh dấu *Đã thu GCN* + *Mã hồ sơ* | Mọi dòng đạt chuẩn, hoặc chọn chế độ *Tách* |
| **Bản đồ** | File `.dgn` bản đồ địa chính: chọn ở trang Bản đồ, hoặc chép vào `dau_vao/ban_do/<bộ>/` | `ban_do/<bộ>/<tờ>.json`; quy chủ trên trang ghi thẳng cột Tên chủ / Ghi chú của file phân loại Bước 1 + nhật ký `ban_do/nhat_ky_quy_chu.xlsx` (kho Drive: bảng `CAP_NHAT_THUA`) | Máy có MicroStation V8i (chỉ để đọc .dgn; xem tờ đã đọc thì không cần) |'''),
    ('Chung',
     'Hai luồng là gì, bắt đầu ở trang nào?',
     '''*Luồng Excel đất đai* (trang **Chạy bước Excel**: 0 → 1 → 2 → 3, kèm trang Sổ theo dõi và Bản đồ) đi từ Excel của tổ tới đơn đăng ký Word. *Luồng hồ sơ quét* (trang **Chạy bước OCR**: 4 → 5, kèm trang Rà soát OCR) đi từ PDF quét GCN và CCCD tới báo cáo Excel. Hai luồng độc lập; số bước giữ theo tên script nên khớp với log.'''),
    ('Chung',
     'Địa bàn, thôn / tổ dân phố, phiên khác nhau thế nào?',
     '''*Địa bàn* là tỉnh / phường (thư mục `data/<tỉnh>/<phường>/`, chọn ở hai ô *Tỉnh / thành phố* và *Phường / xã* của thanh bên). *Thôn / tổ dân phố* (TDP) là đơn vị làm hằng ngày trong địa bàn (ô *Thôn / TDP* ở thanh bên; danh sách thôn sửa bằng nút **✎ Sửa danh sách**, lưu ở `thon.json` của địa bàn). *Phiên* là một mã dùng chung các bước của một luồng: luồng Excel mỗi TDP một phiên (Bước 1–3, tự đặt mã; Bước 1 chạy một lần cho cả xã cũng được); luồng OCR mỗi **thôn** một phiên lâu dài `ocr_<đơn vị>` (Bước 4, 5, app tự đặt theo tên thôn), *(cả xã)* chỉ để xuất báo cáo gom các thôn; mọi kết quả của phiên nằm trong `dot/<mã phiên>/`. Trước 24/10/2026 phiên gọi là *đợt*, nên thư mục vẫn tên `dot/`.'''),
    ('Chung',
     'Đặt mã phiên thế nào?',
     '''Luồng Excel: ô *Mã phiên đang làm* trên cùng trang Chạy bước Excel — chọn phiên đã có, hoặc chọn **＋ Phiên mới…** rồi gõ mã ở ô *Mã phiên mới* (chữ, số, gạch dưới / gạch ngang; mặc định `phien_<ngày>`); phiên đã có thì chọn trong ô, đừng gõ lại; ô chỉ liệt kê phiên của luồng Excel. Mã là tên một thư mục: không dùng `/ \\ : * ? " < > |`, không phải `.` / `..` (ngày gõ `29-10`, không gõ `29/10`) — gõ sai thì app báo đỏ ngay dưới ô và chưa cho chạy. Chạy xong một bước với **＋ Phiên mới…** thì ô tự chuyển sang phiên vừa chạy (không cảnh báo ghi đè chính kết quả vừa tạo). Luồng hồ sơ quét không có ô mã phiên: phiên là `ocr_<đơn vị>`, app tự đặt theo ô *Thôn / TDP* ở thanh bên (ví dụ *An Đức* → `ocr_an_duc`) — hai luồng không đè kết quả của nhau.'''),
    ('Chung',
     'Bước 0 có sửa gì không? ✓ ⚠ ✗ nghĩa là gì?',
     '''Bước 0 (chỉ có ở luồng Excel) chỉ đọc, không ghi file nào. ✓ đạt; ⚠ cảnh báo, vẫn chạy tiếp được; ✗ lỗi phải sửa trước khi chạy bước sau.'''),
    ('Chung',
     'Chương trình có xóa hay ghi đè dữ liệu không?',
     '''Không xóa. File trong `dau_vao/` không bị sửa (trừ *Tự xếp hồ sơ* và ghép ảnh của Bước 4: PDF rời dời vào `<Mã>/`, ảnh đã ghép dời vào `<Mã>/_anh_da_ghep/`); *Ép chạy lại* ở Bước 4 dời kết quả cũ sang `dot/<mã phiên>/_cu_<thời gian>/`; Bước 3 dời đơn cũ sang `bieu_mau/_cu_<giờ>/`; sổ theo dõi và bảng rà soát được sao lưu trước mỗi lần ghi; Bước 5 mỗi lần xuất một file mới và chỉ đánh dấu ô *Đã thu GCN* / *Mã hồ sơ* còn trống trong sổ. Riêng Bước 1 chạy lại với mã phiên đã có kết quả thì ghi đè kết quả phân loại của phiên đó (giao diện cảnh báo trước; chế độ kho, máy khác vừa chạy Bước 1 cùng mã phiên thì lúc bấm **▶ Chạy** app kiểm lại kho, báo *sẽ bị ghi đè … chưa chạy* — bấm lần nữa nếu vẫn muốn; bấm Dừng giữa chừng thì kết quả cũ còn nguyên) — nên dùng mã mới. Thư mục `_cu_…` bạn xóa tay khi chắc không cần.'''),
    ('Chung',
     'Một lúc chạy được mấy việc?',
     '''Một việc cho cả ứng dụng, kể cả việc của luồng kia: trang báo "Đang chạy … — xem/dừng ở trang Chạy bước …" và khóa nút Chạy. Đóng cửa sổ đen là tắt giao diện, việc đang chạy cũng dừng.'''),
    ('Chung',
     'Làm sao biết đang ở bước nào, còn thiếu gì?',
     '''Thanh bước của trang Chạy bước: mỗi bước có biểu tượng trạng thái — xanh có dấu ✓ = đã có kết quả, cam = dở dang, vòng xám = chưa chạy (Bước 0 chỉ kiểm tra); tiêu đề khung của bước đang mở có nhãn trạng thái cùng màu ở góc phải. Chạy xong một bước, khung kết quả có nút **Sang Bước N** để mở luôn bước kế. Thiếu thứ bắt buộc thì ngay trên nút **▶ Chạy** có khung đỏ nói thiếu gì và nút khóa; điều nên biết trước khi chạy là khung vàng; Bước 4 ghi dưới các ô số hồ sơ sẽ OCR. Còn lại bước tự kiểm khi chạy và báo ở khung kết quả, khối **Log**. Xem toàn cảnh: `python -X utf8 scripts/tinh_trang.py` in tình trạng từng bước kèm lệnh cho bước kế tiếp và lưu `data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md` để gửi tổ.'''),
    ('Chung',
     'Log của các lần chạy ở đâu?',
     '''Trang Chạy bước: mục **Log** — log của việc đang chạy hoặc vừa xong (lọc *Chỉ cảnh báo & lỗi*, nút **⬇ Tải log (.txt)**; danh sách dài dưới một dòng ⚠ thu gọn, bấm ▸ để mở); file tải về đuôi `.txt` mở thẳng bằng Notepad, đọc lúc bấm nên bước đang chạy vẫn tải được log tới lúc đó. Log của mọi lần chạy từ giao diện, cả các lần trước, là file `<ngày>_<giờ>_<script>.log` trong `data/_he_thong/log_giao_dien/` — mở bằng Notepad.'''),
    ('Chung',
     'Báo `Permission denied`, "đang mở trong Excel" hay "file đã bị sửa ngoài"?',
     '''File đang mở trong Excel hoặc vừa được sửa ở chỗ khác: đóng Excel, bấm **↻ Đọc lại**, rồi lưu / chạy lại. Đừng mở sổ theo dõi hay bảng rà soát trong Excel khi đang sửa trên web. Sổ theo dõi chỉ báo khi đúng ô bạn đang sửa bị ghi ở chỗ khác (câu báo nêu thửa và cột); Rà soát OCR báo cả khi tab khác vừa lưu bảng — giá trị đang gõ còn trên form tới khi bấm **↻ Đọc lại**.'''),
    ('Chung',
     'Dữ liệu có rời khỏi máy không?',
     '''OCR: ảnh từng trang GCN / CCCD được gửi qua 9router tới nhà cung cấp GPT (đã xác nhận 22/10/2026). Chế độ kho: dữ liệu nằm trên Google Drive của tài khoản kho, chỉ người được chia sẻ địa bàn mới thấy. Không sao chép dữ liệu ra ngoài đơn vị.'''),
    ('Chung',
     'Cài app lên máy mới thế nào? Có cần cài Python không?',
     '''Không cần Python hay mã nguồn: quản trị gửi file `BaNin_<ngày>_<mã>.zip`. Cài **LibreOffice** một lần, giải nén ZIP vào ổ `C:\\` (được thư mục `C:\\BaNin`, đường dẫn không dấu), bấm đúp `C:\\BaNin\\chay_giao_dien.bat`, mở **http://127.0.0.1:8501** rồi đăng nhập Gmail. Bản cài này chạy sẵn chế độ kho Drive và không có trang Quản trị kho: trước khi đăng nhập, gửi Gmail của bạn cho quản trị để được cho phép đăng nhập và chia sẻ địa bàn. Có bản mới: tắt giao diện, giải nén bản mới đè lên `C:\\BaNin` — giữ nguyên thư mục `.secrets` (đăng nhập) và `data`. Bản đang dùng ghi trong `C:\\BaNin\\PHIEN_BAN.txt`; lệnh dòng lệnh trên máy này dùng `python\\python.exe` thay cho `python`. Máy chỉ rà soát OCR: quản trị gửi file `BaNin_RaSoat_<ngày>_<mã>.zip` — giải nén vào `C:\\` (được `C:\\BaNin_RaSoat`), chép thư mục phiên Bước 4 (`data\\<tỉnh>\\<phường>\\dot\\<mã phiên>\\` của máy chạy OCR) vào cùng chỗ trong `C:\\BaNin_RaSoat\\data\\`, bấm đúp `C:\\BaNin_RaSoat\\chay_giao_dien.bat`. Bản này chỉ có trang Rà soát OCR, đọc và ghi dữ liệu trên máy, không cần LibreOffice hay đăng nhập Gmail; rà soát xong gửi lại các file `ra_soat*.xlsx` của phiên cho máy chạy Bước 5. Máy Mac: quản trị gửi `BaNin_RaSoat_mac_<ngày>_<mã>.zip` — cài Python 3.13 từ python.org, giải nén, bấm đúp `chay_giao_dien.command` (lần đầu cần mạng vài phút để cài thư viện; macOS chặn thì chuột phải → Mở), chép phiên vào `BaNin_RaSoat/data/<tỉnh>/<phường>/dot/`.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Excel của tổ cần những gì?',
     '''Đặt vào `dau_vao/excel/`, giữ nguyên tên; mỗi tổ tối đa ba file: *TDP mới* (bắt buộc, ưu tiên khi trùng thửa), *TDP cũ để gộp* và *Tổng hợp thửa đã xử lý* (nếu tổ có). File TDP: sheet đầu tiên có đủ các cột `Xã 2 cấp`, `Xã 3 cấp`, `Số tờ bản đồ`, `Số thứ tự thửa đất`, `Thông tin chủ`, `Địa chỉ thửa đất chi tiết`, `Diện tích`, `Mã loại đất`; có cột `Tên chủ`, `Đã thu hồi` thì được dùng. File đã xử lý: sheet `BIEU 01` (đổi được ở ô sheet đi kèm), có cột `Số hiệu tờ trên bản đồ địa chính` và `Số thứ tự thửa trên bản đồ địa chính`. Nhận `.xlsx`, `.xlsm`; `.xls`, `.ods` được LibreOffice chuyển trước. Tên cột xuống dòng, thừa khoảng trắng hay có dòng tiêu đề phía trên thì máy vẫn nhận. Đặt tên file kiểu `TDP <tên>_1.xlsx` thì Bước 1 tự gợi ý tên TDP.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 1 gộp, lọc, phân loại thế nào?',
     '''Theo thứ tự:

1. *Khóa thửa* = số tờ + số thửa (cột `Số tờ bản đồ`, `Số thứ tự thửa đất`), chuẩn hóa để `47` = `47.0` = `047`.
2. *Gộp*: thửa có ở cả file mới và file cũ → giữ dòng của file mới; trùng trong cùng một file → giữ dòng đầu; mỗi cặp trùng ghi ở sheet `Khác biệt trùng khóa` kèm chỗ khác (chủ, diện tích, mã đất, thu hồi). Dòng thiếu số tờ hoặc số thửa vẫn giữ và kèm vào `Cần rà soát`.
3. *Lọc thu hồi*: `Đã thu hồi` = 1 → loại. Sheet đầu không có cột này thì lấy cờ từ sheet con cùng file; không sheet nào có thì log ⚠ và file đó chưa được lọc thu hồi. Giá trị lạ (khác 1, không trống) không loại mà đưa vào `Cần rà soát`.
4. *Tách đất UBND*: tên chủ có chữ "UBND" → sheet `Đất UBND`. Tên chủ lấy cột `Tên chủ` (tổ ghi) trước, trống thì `Thông tin chủ` (bản đồ địa chính).
5. *Lọc thửa đã xử lý*: thửa có trong file tổng hợp đã xử lý (so theo số tờ / số thửa bản đồ địa chính) → loại, liệt kê ở `Đã xử lý - loại`.
6. *Phân loại* theo mã đất đầu tiên: `ONT`, `ODT`, `OTC` → Đất ở; mã nông nghiệp (`LUA`, `CLN`, `HNK`, `NTS`…) → Nông nghiệp; còn lại → `Đất khác`. *Có chủ* = ô tên chủ không trống. Mã ghép (`ODT+CLN`) xếp theo mã đầu và kèm vào `Cần rà soát`; mã trống hoặc ngoài danh mục cũng vậy.

Kết quả `PHAN_LOAI_DAT.xlsx` (chế độ kho: Google Sheet `<phường/xã> phân loại đất`): `TỔNG HỢP` (mọi thửa còn phải làm), `Đất ở - Có chủ`, `Đất ở - Chưa có chủ`, `NN - Có chủ`, `NN - Chưa có chủ`, `Đất UBND`, `Đất khác`, `Cần rà soát` (kèm lý do; các dòng này vẫn nằm trong sheet phân loại), `Khác biệt trùng khóa`, `Đã xử lý - loại`. Không có file cũ thì bỏ bước gộp; không có file đã xử lý thì không lọc thửa đã xử lý (log cảnh báo).'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Tên tổ dân phố ở Bước 1 để làm gì?',
     '''Ghi vào cột `TDP` của kết quả và sổ theo dõi, và là phạm vi của ô *Thôn / TDP* ở thanh bên (Bản đồ, Cần quy chủ chỉ tính TDP đó). App gợi ý từ tên file `TDP <tên>_1.xlsx` (bỏ hậu tố bản sao như `_1`, `(1)`, năm); không suy được thì phải chọn hoặc gõ — nút Chạy chỉ bật khi đã có.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Sổ theo dõi (Bước 2) có làm mất phần đã nhập không?',
     '''Không. Sổ có một dòng cho mỗi thửa (theo mã tờ-thửa) và dùng chung mọi phiên, mọi TDP của địa bàn. Cột **xanh** (A–M, có cột TDP) là dữ liệu máy lấy từ Bước 1 — không sửa; cột **vàng** (N–AI) là phần người nhập kết quả điều tra (có dropdown). Chạy lại Bước 2: giữ nguyên mọi dòng và mọi ô vàng đã nhập, chỉ thêm thửa mới và điền TDP còn trống; nguồn thay đổi (chủ, diện tích khác, thửa của TDP đó không còn trong nguồn) không ghi đè mà ghi vào sheet `Xung đột nguồn`; bản cũ tự sao lưu ở `theo_doi/sao_luu/`. Lưu trên trang Sổ theo dõi (hay trong Excel) đúng lúc Bước 2 đang chạy cũng không mất: Bước 2 thấy sổ vừa đổi thì đọc lại rồi ghép lại. Cột `Kiểm tra` tự cảnh báo khi nhập thiếu nhất quán.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Nhập sổ theo dõi ở đâu?',
     '''Trang **Sổ theo dõi**: lọc thửa (ô **Tìm** không cần gõ dấu: `pham van sac` cũng tìm ra `Phạm Văn Sắc`), sửa các cột nhập tay ngay trong bảng (vàng trong file Excel; trên trang không tô màu), bấm **Lưu vào sổ theo dõi** (sao lưu trước, giữ công thức và dropdown). Bảng 500 dòng mỗi trang; đổi trang ở thanh dưới bảng (⏮ ‹ ô chọn trang › ⏭, bên phải ghi *Dòng a–b / N* — N là số dòng khớp lọc), đổi lọc hay gõ Tìm thì về trang 1. Ô đã sửa giữ nguyên khi đổi lọc, gõ Tìm hay sang trang — dòng vàng *Còn n thửa chưa lưu* ngay trên bảng; Lưu ghi hết, kể cả thửa đang bị lọc khuất; nút ↻ (Đọc lại) ở góc phải hàng lọc bỏ các ô chưa lưu. Hoặc mở `THEO_DOI_GCN.xlsx` bằng Excel, sheet `THEO DÕI` — nhưng không mở cùng lúc với trang web. Chế độ kho: sổ là Google Sheet, nhiều người sửa cùng lúc được.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Khi nào một thửa được in đơn (Bước 3)?',
     '''Khi đủ cả ba:

- *Xác minh chủ* = Đã xác minh, *Tình trạng cấp GCN* = Chưa cấp, *Đồng sử dụng* = Không;
- có *Chủ sử dụng xác minh*, *Số CCCD*, *Địa chỉ thường trú*, số tờ, số thửa, diện tích, địa chỉ thửa và mã loại đất;
- là đất ở hoặc đất nông nghiệp; đất ở phải mã `ONT` hoặc `ODT` (mã ghép thì tách trước).

Đất ở: mỗi thửa một đơn (`dat_o/`). Đất nông nghiệp gom theo số CCCD: chủ có một thửa → `nong_nghiep_1chu1thua/`, nhiều thửa → một đơn trong `nong_nghiep_1chunhieuthua/`; cùng CCCD mà khác tên thì không in, ghi lý do. Thửa chưa đủ điều kiện được liệt kê kèm lý do trong `LY_DO_CHUA_TAO_<mã phiên>.xlsx` — bổ sung ở sổ theo dõi rồi chạy lại. Máy không tự điền thời điểm sử dụng, nguồn gốc, thời hạn: chỉ lấy từ sổ.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 3 in đơn cho TDP nào?',
     '''Cho mọi thửa đủ điều kiện trong sổ theo dõi của cả địa bàn (sổ dùng chung mọi TDP); đơn ghi vào `dot/<mã phiên>/bieu_mau/` của phiên đang chọn.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Chạy lại Bước 3 thì đơn cũ đi đâu?',
     '''Đơn đã có mà lần này không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) được dời sang `bieu_mau/_cu_<giờ chạy>/`, không xóa — thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại; đừng in đơn trong `_cu_…`. Đơn cùng tên mà bạn đã sửa tay trong Word (chữ khác bản vừa sinh; chỉ khác ngày lập thì không tính) cũng được dời vào đó trước khi ghi đơn mới (chạy trên kho thì không: đơn trên Drive được thay bằng bản mới, bản đã sửa còn trong lịch sử phiên bản của Drive) — muốn sửa nội dung đơn thì sửa ở sổ theo dõi. Đơn đã ký lưu vào `dau_vao/bieu_mau_da_ky/`.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 0 hoặc Bước 1 báo `thiếu cột bắt buộc`?',
     '''So phần `cột đọc được: […]` trong log Bước 0 với danh sách cột ở câu "Excel của tổ cần những gì?", sửa tên cột trong Excel rồi chạy lại.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Log báo `KHÔNG tìm thấy cột "Đã thu hồi"`?',
     '''Không sheet nào của file có cột này: Bước 1 chưa lọc thu hồi cho file đó — xử lý tay các thửa đã thu hồi.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 1 báo `Không suy được tên tổ dân phố`?',
     '''Chọn hoặc gõ tên ở ô *Tổ dân phố của phiên* (dòng lệnh: thêm `--tdp "<tên>"`).'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 0 / Bước 1 đứng mãi ở `Đọc file nguồn`?',
     '''Dòng cuối log `đang đọc…` là đang nạp file lớn — chờ thêm; `LibreOffice đang chuyển …` là file `.xls` / `.ods` hoặc công thức chưa có giá trị, máy chờ tối đa 5 phút rồi báo ✗. Treo thì kết thúc `soffice.exe` trong Task Manager rồi chạy lại; nhanh nhất là mở file bằng Excel, **Lưu dưới dạng .xlsx**.'''),
    ('Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)',
     'Bước 3 báo chưa có sổ theo dõi?',
     '''Chạy Bước 2 trước (cần một phiên Bước 1).'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Quét và đặt tên file thế nào?',
     '''Mỗi hồ sơ tối đa hai PDF: `<Mã> - GCN.pdf` (mọi trang GCN, kể cả trang biến động) và `<Mã> - GT.pdf` (CCCD / CMND hai mặt của mọi người có tên trên GCN). *Mã* là số phát hành GCN đúng như trên giấy, giữ số 0 đầu và khoảng trắng. Trước loại giấy dùng `-` (có hay không có khoảng trắng quanh), `_` hoặc khoảng trắng; ghi chú sau loại giấy (`<Mã> - GT 2.pdf`) vẫn nhận nhưng có cảnh báo; loại khác `GCN` / `GT` (`-GTN`, `-CT`…) không được nhận. Cũng được: thư mục mang tên mã `<Mã>/` (tên có chữ số) chứa `GCN.pdf` / `GT.pdf` (hoặc `GCN 1.pdf`, `GT_2.pdf`…) — mã lấy theo tên thư mục, app đổi tên thành `<Mã> - GCN.pdf`. Chụp ảnh thay quét cũng được (`.jpg .jpeg .png .tif .tiff`): ảnh `GCN 1.jpg`, `GCN 2.jpg`… trong thư mục `<Mã>/` (hoặc `<Mã> - GCN 1.jpg`) được ghép thành `<Mã> - GCN.pdf`, ảnh `GT …` thành `<Mã> - GT.pdf`, ảnh không ghi loại vào GCN; trang theo thứ tự tên (số so tự nhiên). Hồ sơ thiếu một loại giấy vẫn xử lý phần có (dòng đỏ để bổ sung). Cách tải lên: câu "Tải hồ sơ quét lên thế nào?".'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Tải hồ sơ quét lên thế nào?',
     '''Chọn thôn ở ô *Thôn / TDP* của thanh bên — đó là **đơn vị OCR** (*(cả xã)* không tải lên được: chọn một thôn). Trang **Chạy bước OCR**, Bước 4 → nút **📎** cạnh ô *Chế độ* (rê chuột hiện *Tải lên hồ sơ đơn vị …*) → menu: **Chọn File** chọn nhiều file một lần (chế độ kho chỉ PDF / ZIP), **Chọn Thư mục** chọn một thư mục `<Mã>/` hay thư mục lớn chứa nhiều thư mục `<Mã>/` (file chỉ tên `GCN.pdf` / `GT.pdf` lấy mã theo thư mục chứa nó). Chọn xong trong hộp của Windows là tải lên luôn. Đang chạy Bước 4 của chính đơn vị thì nút khóa tới khi xong. Mọi file vào thẳng `dau_vao/ho_so_quet/<đơn vị>/<Mã>/` (ZIP được app mở, từng PDF bên trong vào đúng chỗ; ZIP chứa đường dẫn bất thường bị từ chối); tên sai bị từ chối kèm lý do — câu kết quả liệt kê hồ sơ đã nhận và file bỏ qua; ảnh được ghép ngay thành PDF (*Đã ghép ảnh thành N PDF*). File đã có không bị đè: cùng nội dung thì báo đã có, khác nội dung thì đổi tên có hậu tố (`_2`) rồi tải lại. Chế độ máy cũng có thể chép thẳng vào thư mục đó (PDF rời hay đã xếp `<Mã>/` đều được — Bước 4 tự xếp và ghép ảnh). Chế độ kho: luôn tải qua app, không kéo thả trên web Drive; kho chưa ghép ảnh — tải PDF.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Tải thêm hồ sơ rồi OCR tiếp thế nào?',
     '''Cứ tải thêm vào cùng đơn vị (cùng thôn ở ô *Thôn / TDP*), bao nhiêu lần cũng được, rồi bấm **▶ Chạy** ở Bước 4 chế độ *OCR mới*: chỉ hồ sơ **chưa OCR** được làm, cùng các hồ sơ **chưa OCR xong** (đã OCR ở phiên `ocr_<đơn vị>` mà còn trang chưa OCR được — hết hạn mức, hết giờ chờ: OCR lại cả hồ sơ) — hồ sơ đã có kết quả ở phiên `ocr_<đơn vị>` hay ở phiên theo ngày nào trước đây của địa bàn (đối chiếu theo mã) được bỏ qua, log ghi "đã OCR ở phiên …". Câu dưới các ô Bước 4 báo trước "Đơn vị có N hồ sơ, M đã OCR — lần này OCR K hồ sơ chưa OCR" (có hồ sơ chưa OCR xong: "Đơn vị có N hồ sơ, M đã OCR (C chưa OCR xong) — lần này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại"). Dòng của hồ sơ mới **nối** vào bảng rà soát của phiên: dòng cũ, chỉnh sửa và trạng thái đã rà soát giữ nguyên; hồ sơ OCR lại thì dòng cũ còn *Chưa kiểm* tự đặt *Loại bỏ*, dòng mới nối ở dưới. Xong thì khung kết quả ghi "Đã OCR thêm K hồ sơ, bỏ qua M đã có" (có hồ sơ OCR lại thì thêm bao nhiêu xong hẳn, bao nhiêu vẫn còn trang chưa OCR được — lần sau bấm sẽ thử lại) — rà soát các dòng mới rồi chạy Bước 5 (báo cáo gồm mọi hồ sơ của phiên). Hồ sơ đã OCR mà có PDF khác cùng mã (thay / bổ sung file, ví dụ tải GT sau khi đã OCR GCN) thì vẫn bỏ qua — câu tải lên, log (dòng `⚠`) và khung kết quả đều báo; riêng hồ sơ chưa OCR xong được OCR lại với PDF mới. Muốn OCR lại tất cả: tích **Ép chạy lại** (câu "Phiên đã OCR rồi, muốn chạy lại?") — ô này tự bỏ tích sau mỗi lần bấm ▶ Chạy, nên lần tải thêm sau chỉ OCR hồ sơ mới.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Luồng này còn bước Kiểm tra không? Trước khi OCR kiểm gì?',
     '''Không — từ 02/11/2026 trang Chạy bước OCR chỉ còn Bước 4 và 5 (người bảo trì vẫn chạy được `0_kiem_tra.py --luong ocr` bằng dòng lệnh). Trước khi chạy, Bước 4 ghi dưới các ô số hồ sơ của đơn vị: chưa OCR / đã OCR / chưa OCR xong, kèm ước thời gian (đơn vị chưa có hồ sơ thì chưa có câu này); máy này không gọi được model OCR thì nút **▶ Chạy** khóa kèm lời giải thích. Lúc chạy, Bước 4 kiểm tên file, file để nhầm thư mục, hồ sơ thiếu GCN / GT, PDF không mở được (vào *File bỏ qua*), ghép ảnh thành PDF — gom ở log và sheet *File bỏ qua - cảnh báo* của bảng rà soát.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Máy nào chạy được OCR?',
     '''Chỉ máy có **9router** (`http://127.0.0.1:20128/v1`) và khóa `NINE_ROUTER_API_KEY` (quản trị đặt một lần trong `.secrets\\khoa_api.env`) — hiện là máy của người phụ trách OCR. Máy khác không OCR: nút chạy OCR ở đó bị khóa kèm lời giải thích; máy đó vẫn tải hồ sơ lên, rà soát và chạy Bước 0–3, 5. Tesseract (OCR ngay trong máy) đang tắt nên không có cách OCR khác.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bước 4 làm gì với mỗi hồ sơ?',
     '''1. Sắp nguồn (tích *Tự xếp hồ sơ vào thư mục riêng*): PDF rời dời vào thư mục `<Mã>/`; ghép ảnh chụp trong `<Mã>/` thành PDF (ảnh gốc vào `<Mã>/_anh_da_ghep/`). Tiếp nhận hồ sơ chưa OCR của đơn vị: kiểm tên file, lấy mã hồ sơ theo tên file (hoặc tên thư mục `<Mã>/`), chép PDF vào `dot/ocr_<đơn vị>/ho_so/<Mã>/` (PDF nguồn không bị sửa); file tên sai được liệt kê, không OCR.
2. Dựng ảnh từng trang, dò hướng (hỏi model bằng ảnh nhỏ) và xoay thẳng.
3. Đọc chữ bằng AI qua 9router (mỗi file gửi 4 trang cùng lúc); dòng ngày ký và số vào sổ viết tay trên GCN được đọc thêm một lượt riêng — hai lượt khác nhau thì ô tô vàng kèm ghi chú.
4. Trích thông tin: trên GCN số phát hành, ngày cấp, số vào sổ, chủ, tờ / thửa, diện tích, loại đất, địa chỉ thửa, biến động; trên thẻ họ tên, số định danh, ngày sinh, giới tính, thường trú (mỗi thẻ tách riêng, hai mặt của một người ghép lại).
5. Ghép người với thửa (câu dưới), giữ địa chỉ thửa như GCN và tra mã xã (cột B), tính tờ / thửa bản đồ địa chính (V/W) từ tờ / thửa trên GCN, nguồn gốc theo sổ đỏ / sổ hồng.
6. Nối dòng vào bảng rà soát `ra_soat.xlsx` của phiên (lần đầu thì lập bảng), tô màu từng dòng; cập nhật `manifest.json`, `tong_ket.json` để Bước 5 xuất đủ.

Trang AI không đọc được (hết 75 giây dù đã thử lại với ảnh nhỏ, hoặc hết hạn mức) thì hồ sơ đó ghi **"Chưa OCR xong"** và log có dòng đỏ `✗`; lần bấm *OCR mới* sau tự OCR lại hồ sơ đó.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Máy ghép người với thửa thế nào?',
     '''Theo quy định nhập 05/11/2026: mỗi người có tên trên GCN là một dòng (tên đã đính chính nếu trang *Những thay đổi* có đính chính họ tên); GCN nhiều thửa thì mỗi người × mỗi thửa một dòng (GCN hai người, hai thửa → 4 dòng); lần thay đổi cuối có nhiều người nhận thì mỗi người nhận một dòng. Thẻ (GT) được khớp với người trên GCN theo tên; tên trên GCN đọc méo thì khớp theo số giấy tờ; tên lệch một ký tự (Võ / Vũ) vẫn ghép nhưng có ghi chú để xem ảnh. Người trên GCN không có thẻ → dòng *Trên GCN, thiếu GT*; thẻ không khớp ai trên GCN không lập dòng, chỉ ghi chú ở cột Vấn đề (thẻ của người nhận vẫn dùng cho O/P/Q). Thửa gốc "tách ra từ thửa …" không sinh dòng. Trên mỗi dòng: **H** tên trên GCN; **I/J** theo thẻ GT cùng tên với H (CCCD 12 số, ngày sinh), không có thẻ thì số giấy tờ / năm sinh trên GCN, không có thì để trống; **K** theo "Ông" (Nam) / "Bà" (Nữ) trên GCN; **L** địa chỉ thường trú ghi trên GCN; **M** *Hộ gia đình* khi dòng tên chủ ghi "Hộ ông / Hộ bà / Hộ ông (bà) / Hộ gia đình", không thì *Cá nhân* (1 người) hoặc *Vợ chồng* (từ 2 người) — xét theo GCN gốc dù đã chuyển quyền; **N** hộ: *Chủ hộ*, người kế *Vợ* / *Chồng*, từ người thứ 3 *Thành viên*; cá nhân: *Cá nhân*; vợ chồng: *Chồng* / *Vợ*; **O/P/Q/R** chỉ khi có chuyển nhượng / tặng cho / thừa kế…: người nhận ở lần thay đổi cuối (trùng H thì trống), CCCD, địa chỉ thường trú theo 2 cấp mới (Thôn, Xã, Tỉnh), lý do; **T/U** tờ / thửa trên GCN ("—", "0", "00", tên thôn, "Mảnh trích đo" → trống), **V**, **W** quy đổi (W = U); **X** địa chỉ thửa như GCN; **Z/AA, AE/AF, AJ/AK** tối đa 3 loại đất theo từng thửa (ký hiệu cũ tự quy đổi: T → ONT, Vườn → CLN, RT.S → RSX, Lúa → LUC, Màu → HNK, Ao → NTS, ô tô vàng kèm ghi chú); **AB/AG/AL** nguồn gốc theo sổ đỏ (cấp trước 10/12/2009) / sổ hồng và đất ở (có thu tiền) hay loại khác (không thu tiền), đúng chữ danh sách chọn — màu bìa thực tế khác thì sửa; **AZ** số CMND ghi trên GCN.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Màu dòng trong bảng rà soát nghĩa là gì?',
     '''Đỏ ưu tiên hơn xanh, xanh hơn vàng. 🔴 **Đỏ**: thiếu GCN hoặc GT, trang chưa OCR xong, người không có thẻ, thẻ không đọc được số, hoặc không đọc ra thông tin nào. 🟢 **Xanh**: GCN và thẻ không khớp (tên, số giấy tờ cùng loại) hoặc GCN có chuyển nhượng / thừa kế / tặng cho — xác minh chủ hiện tại. 🟡 **Vàng**: thiếu một trường quan trọng, đọc mờ hoặc chữ viết tay không chắc. Không màu: máy không thấy vấn đề, vẫn phải đối chiếu. Cột G *Vấn đề tự phát hiện* (chip vàng trên trang Rà soát OCR) nói cụ thể cần nhìn gì.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Thế nào là rà soát xong một dòng, thế nào là đạt chuẩn?',
     '''Đối chiếu với ảnh, sửa thẳng ô sai, đặt *Trạng thái rà soát* = **Đã kiểm** (hoặc **Loại bỏ** với dòng trùng, thẻ rác). Dòng **đạt chuẩn** = Đã kiểm **và** đủ bốn cột C (số phát hành), D (ngày cấp), I (số định danh), J (ngày sinh). Ngày nhập `dd/mm/yyyy`; giá trị `0`, "không rõ" hay phỏng đoán không tính là có.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bước 5 xuất báo cáo thế nào, chế độ Tách là gì?',
     '''Bước 5 lấy bảng rà soát (giá trị người kiểm sửa là giá trị cuối), điền vào sheet *BIEU 01* của mẫu báo cáo thu thập (giữ nguyên mẫu và công thức của mẫu), ghi mọi ô đã sửa khác máy đọc (`cũ → mới`) cùng ghi chú vào sheet `DoiChieu`, rồi tính lại công thức bằng LibreOffice và kiểm. Dòng *Loại bỏ* không vào báo cáo (chỉ liệt kê ở `DoiChieu`). Hai chế độ: *Chỉ xuất khi mọi dòng đạt chuẩn* (mặc định) — còn dòng chưa đạt thì dừng, không tạo file và báo số dòng; *Tách: dòng chưa đạt sang sheet riêng* — dòng đạt chuẩn vào báo cáo, dòng chưa đạt sang sheet `Chưa đạt chuẩn` kèm lý do; rà soát nốt rồi xuất lại để đưa vào. Chọn một thôn: báo cáo của thôn đó. Chọn *(cả xã)*: ô *Thôn đưa vào báo cáo gom* (mặc định mọi thôn đã OCR xong, mỗi thôn lấy bảng `ra_soat.xlsx` của phiên thôn đó) — một báo cáo gom, ghi chú *DoiChieu* ghi thôn của từng dòng; thôn chưa OCR xong được liệt kê, không làm dừng việc xuất. Báo cáo gom chỉ chạy ở chế độ máy.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Báo cáo nằm ở đâu, xuất lại có đè không?',
     '''`dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx` (phiên theo ngày trước đây: không có `<đơn vị>`; báo cáo gom nhiều thôn: `bao_cao_ocr/BaoCao_ThuThap_OCR_<xã>_<ngày>_<giờ>.xlsx` của địa bàn); mỗi lần xuất một file mới, không đè file cũ. Dòng cuối log phải là **BÁO CÁO ĐẠT KIỂM CÔNG THỨC** (kết quả kiểm ở `dot/<mã phiên>/log/<tên báo cáo>_kiem.json`); báo CHƯA ĐẠT thì đọc lý do, không bàn giao.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bàn giao gồm những gì?',
     '''File báo cáo và thư mục hồ sơ: chọn *Mỗi hồ sơ một thư mục* hoặc *Chung một thư mục* ở ô *Xuất kèm hồ sơ GCN/GT* của Bước 5 thì file GCN, GT của các hồ sơ trong báo cáo được chép vào `<tên báo cáo>_ho_so` cạnh báo cáo; hoặc dùng thẳng thư mục `dot/<mã phiên>/ho_so/` (mỗi hồ sơ một thư mục có PDF gốc kèm ảnh trang); nén thư mục nếu cần gửi. Sổ theo dõi đã được Bước 5 tự đánh dấu: thửa có trong báo cáo (theo V/W — tờ / thửa BĐĐC máy tính từ T/U, tờ quy đổi theo bảng của địa bàn — Việt Yên: tờ < 55 cộng 100; Cẩm Lý: Đan Hội cũ cộng 176, Vũ Xá cũ cộng 129, Cẩm Lý cũ giữ, xã cũ lấy từ địa chỉ thửa trên GCN; W = U, người kiểm sửa tay khi khác bản đồ) có *Đã thu GCN* = "Đã thu GCN" và *Mã hồ sơ*; xem log mục [5] để xử lý thửa không có trong sổ, dòng thiếu V/W, thửa đã có mã khác. Chế độ kho chưa tự đánh dấu: làm ở trang Sổ theo dõi.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Phiên đã OCR rồi, muốn chạy lại?',
     '''Bước 4 tự bỏ qua hồ sơ đã OCR; muốn OCR lại **tất cả** hồ sơ của đơn vị thì tích **Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị** ở Bước 4 (chế độ *OCR mới*): kết quả OCR cũ của phiên `ocr_<đơn vị>` (kể cả bảng rà soát đã kiểm) dời sang `dot/ocr_<đơn vị>/_cu_<thời gian>/` rồi OCR lại từ đầu — không xóa gì, tốn hạn mức; ô chỉ có hiệu lực cho lần bấm ▶ Chạy đó (tự bỏ tích); phiên theo ngày trước đây để nguyên; kết quả Bước 1, 3 giữ nguyên. Chỉ vài hồ sơ "Chưa OCR xong" thì không cần OCR lại cả đơn vị: bấm *OCR mới* lần nữa — chỉ các hồ sơ đó được OCR lại (cả hồ sơ, vào cùng phiên), dòng cũ còn *Chưa kiểm* tự đặt *Loại bỏ*.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Chế độ "Chỉ tạo lại bảng rà soát" dùng khi nào?',
     '''Khi cần dựng lại bảng rà soát từ kết quả OCR đã có — không OCR lại, không tốn hạn mức. Chọn *Phiên cần dựng lại bảng rà soát* (mặc định phiên của đơn vị; phiên theo ngày trước đây cũng chọn được). Phiên đã có `ra_soat.xlsx` thì bảng mới ghi thành `ra_soat_moi_<giờ>.xlsx`, bảng đang rà soát không bị đè.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'OCR mất bao lâu?',
     '''Giao diện ước thời gian trước khi chạy (theo số PDF của hồ sơ chưa OCR); cả phiên khoảng 3 800 trang mất 2–3 giờ. Số hồ sơ song song mặc định bằng số nhân CPU, mỗi hồ sơ gửi 4 trang cùng lúc; log báo 429 (dịch vụ quá tải) thì giảm. Bộ lớn nên tải thử 3–5 hồ sơ, OCR, xem kết quả rồi mới tải nốt — lần sau chỉ hồ sơ mới được OCR.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Làm sao biết OCR tốt lên hay xấu đi?',
     '''Chấm điểm theo bộ chuẩn không còn trên giao diện (người dùng chốt 29/10/2026) — người bảo trì chạy bằng dòng lệnh: `python -X utf8 scripts/danh_gia_ocr.py --dot <mã phiên>` → `dot/<mã phiên>/danh_gia/<mã phiên>.md` (% ô đúng từng trường, dòng sai lệch); bộ chuẩn lập một lần từ bảng rà soát đã kiểm bằng `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat "<ra_soat đã kiểm>.xlsx"`.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Báo "Chưa có khóa OCR" hoặc máy không gọi được model OCR?',
     '''Ở máy OCR: kiểm 9router đang chạy và khóa đã đặt trong `.secrets\\khoa_api.env`, rồi mở lại giao diện. Ở máy khác: bình thường — máy đó không OCR, chỉ tải hồ sơ lên, rà soát và chạy Bước 1–3, 5.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Log có `✗ HẾT HẠN MỨC 9router`?',
     '''Combo hết hạn mức; các trang nêu tên ghi "Chưa OCR xong". Xem Quota Tracker trên dashboard 9router, đợi mở lại hoặc thêm model vào combo, rồi bấm *OCR mới* lần nữa: chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên — không cần *Ép chạy lại*. Trang lỗi mãi (dịch vụ luôn từ chối) thì lần bấm nào cũng thử lại hồ sơ đó, mỗi lần có thể nối thêm một loạt dòng *Chưa OCR xong* mới của nó (loạt cũ chưa ai sửa tự *Loại bỏ*, loạt đã sửa tay giữ nguyên kèm `⚠`): trước Bước 5 giữ một loạt (đối chiếu tay theo ảnh rồi *Đã kiểm*), đặt *Loại bỏ* cho loạt thừa. Muốn thôi thử lại hẳn thì tách hồ sơ đó khỏi thư mục của đơn vị (`dau_vao/ho_so_quet/<đơn vị>/<Mã>/`; chế độ kho: nhờ quản trị dời trên Drive) — kết quả đã có của nó vẫn ở phiên.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Log Bước 4 báo `9router đang lỗi / quá tải` hoặc `Tài khoản trong 9router mất đăng nhập`?',
     '''Hai câu chung, in khi ≥ 80 % trong 30 trang gần nhất lỗi cùng loại (nhắc lại sau mỗi 50 hồ sơ nếu vẫn thế). **Quá tải** (`✗ 9router đang lỗi / quá tải …` — 9router lỗi máy chủ HTTP 5xx hoặc hết giờ chờ): Bước 4 vẫn chạy tiếp nhưng các trang đó ghi *Chưa OCR xong*; nên bấm **⏹ Dừng**, giảm *Hồ sơ xử lý song song* (ví dụ 4), xem dashboard 9router (http://localhost:20128/dashboard), rồi bấm *OCR mới* lần nữa — hồ sơ chưa OCR / chưa OCR xong được OCR lại. **Tài khoản mất đăng nhập** (`✗ Tài khoản trong 9router mất đăng nhập …`; dòng ✗ của hồ sơ ghi tên tài khoản, ví dụ `tài khoản codex/… trong 9router mất đăng nhập` — 9router vẫn trả HTTP 503): thử lại không bao giờ được nên Bước 4 tự ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt, `✗ Ngừng nhận hồ sơ mới: N hồ sơ chưa OCR`); mở dashboard 9router đăng nhập lại tài khoản đó rồi bấm *OCR mới* lần nữa. Trước khi tiếp nhận, Bước 4 còn gửi một yêu cầu thử chỉ chữ (không gửi ảnh): tài khoản mất đăng nhập, khóa sai hay hết hạn mức thì dừng ngay với `✗ Model OCR chưa dùng được — …`, chưa hồ sơ nào bị tiếp nhận / OCR. Trước khi chạy, trang chỉ kiểm kết nối (danh sách model) nên nút **▶ Chạy** vẫn mở.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bước 4 báo `✗ … lỗi khi OCR` / `N hồ sơ lỗi khi OCR`?',
     '''Một hồ sơ (PDF hoặc ảnh hỏng…) không OCR được; các hồ sơ khác vẫn OCR xong, bảng rà soát và tổng kết vẫn ghi, hồ sơ lỗi có một dòng đỏ *Chưa OCR xong*. Rà soát các hồ sơ khác như thường; thay PDF hỏng trong thư mục hồ sơ của đơn vị (chế độ kho: nhờ quản trị thay trên Drive) rồi bấm *OCR mới* lần nữa — hồ sơ lỗi chưa có kết quả nên được OCR lại, dòng *Chưa OCR xong* cũ tự đặt *Loại bỏ*. Nhiều hồ sơ cùng báo `BrokenProcessPool: tiến trình con bị ngắt …` thì thường không phải lỗi file (máy thiếu RAM khi chạy song song): giảm *Hồ sơ xử lý song song* rồi bấm *OCR mới* lần nữa.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'File không được OCR, nằm trong *File bỏ qua*?',
     '''Tên sai quy cách (`-GTN`, thiếu mã, không phải PDF hay ảnh): đổi tên đúng `<Mã> - GCN.pdf` / `<Mã> - GT.pdf`, tải lại rồi bấm *OCR mới* — chỉ hồ sơ chưa OCR được làm.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bước 5 báo `Còn N dòng chưa đạt chuẩn`?',
     '''Rà soát nốt (đặt Đã kiểm, điền đủ C, D, I, J), hoặc xuất ở chế độ *Tách*. Câu có thêm `Trạng thái rà soát không hợp lệ: "…" ở <ID dòng>` thì ô trạng thái của dòng đó bị dán đè / gõ ngoài danh mục: chọn lại *Đã kiểm* / *Loại bỏ* trong ô.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Bước 5 báo `Không thấy mẫu …` hoặc `Mẫu không đạt …`?',
     '''Mẫu báo cáo `BaoCao_ThuThap_OCR_mau_trang.xlsx` (bản trắng, không có dữ liệu người dân) đi kèm phần mềm trong `data/templates/excel/`: thiếu file, hoặc mẫu bị sửa sheet, tiêu đề hay công thức thì chép lại file này từ bộ cài.'''),
    ('Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)',
     'Báo `Không tìm thấy LibreOffice`?',
     '''Cài LibreOffice: thiếu nó báo cáo vẫn tạo nhưng bị đánh dấu chưa đạt kiểm công thức, và Bước 1 không đọc được `.xls`.'''),
    ('Bản đồ',
     'Trang Bản đồ đọc file .dgn thế nào?',
     '''Máy phải cài MicroStation V8i (chỉ để đọc .dgn; xem tờ đã đọc thì không cần). Chọn file `.dgn` (bản đồ địa chính MicroStation / gCadas) ở tab **Quản lý bản đồ** là tự đọc; file chép tay vào `dau_vao/ban_do/<bộ>/` hiện trong bảng file của khối, bấm **Đọc N file cần đọc**. Máy mở MicroStation ngầm, lấy các đoạn ranh và nhãn chữ → dựng đa giác thửa từ mạng ranh (dùng mọi level có nét, giữ cả thửa không nhãn — thửa chưa quy chủ; chỉ bỏ đường đồng mức, ký hiệu, khung / lưới / bảng và level cắt ngang thửa như ranh xứ đồng) → ghép nhãn trong từng thửa thành số thửa, loại đất, diện tích, chủ, địa chỉ (chữ TCVN3 đổi sang Unicode) → đổi tọa độ VN-2000 sang WGS84 → ghi `ban_do/<bộ>/<tờ>.json`. Mỗi tờ vài giây; file tổng nhiều tờ (có khung "TỜ SỐ N") tự tách từng tờ, kể cả khi tên file không có số. Cần máy Windows có MicroStation V8i — máy khác chỉ xem được tờ đã đọc. Lúc đọc, khối ghi đang đọc những file nào, dải pha và một câu nói đang làm gì (thanh tiến độ chỉ khi đếm được); xong thì hiện câu kết quả (số tờ, thửa, cảnh báo), file / tờ lỗi kèm cách xử lý, khung **Log** gọn có *Log đầy đủ* và **⬇ Tải file log**; đang ở trang khác thì thanh bên nhắc *Đọc bản đồ xong*. Số tờ lấy từ số đầu tiên trong tên file (`DC81.dgn` → 81); sai thì gõ số đúng vào ô **Số tờ (tùy chọn)**, chọn đúng một dòng file đó ở bảng file rồi bấm **Đọc lại 1 file đã chọn** — nút ghi *… thành tờ N* khi số sẽ áp (ô này chỉ dùng khi đọc đúng một file, không áp cho file tổng đã đọc ra nhiều tờ; đọc xong ô tự xóa). Màu thửa theo kết quả Bước 1 (có chủ, chưa có chủ, UBND…) và phần cập nhật thửa nhập ngay trên trang (đã xác minh); trang Bản đồ không cần Bước 2, 3. **Đóng MicroStation trước khi đọc**: MicroStation V8i chỉ chạy một bản trên máy — đang mở (cửa sổ của bạn, hoặc một lượt đọc khác như `xuat_ban_do_ngam.bat`) thì app không dùng chung mà báo `MicroStation đang mở trên máy này…`; lưu, đóng MicroStation (hoặc chờ lượt kia xong) rồi bấm **Đọc lại**. Không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc): bấm **⏹ Dừng** ở trang Bản đồ (rồi **Xác nhận dừng**) nếu trang còn hiện lượt đọc đang chạy, không thì tắt `ustation.exe` trong Task Manager.'''),
    ('Bản đồ',
     'Tờ bản đồ tải lên theo phường hay theo tổ dân phố?',
     '''Theo **địa bàn** (xã / phường), không theo tổ dân phố: file .dgn nằm trong `dau_vao/ban_do/<bộ>/` của địa bàn, bên trong chỉ chia theo **bộ bản đồ** (Trước quy hoạch / Sau quy hoạch…), không có mức tổ — tab **Quản lý bản đồ** không có ô chọn tổ. Một tờ bản đồ địa chính thường chứa thửa của nhiều tổ nên tổ được áp ở mức **thửa**, không ở mức tờ: tổ của thửa lấy từ phiên Bước 1 (ô *Tổ dân phố của phiên*); chọn tổ ở ô *Thôn / TDP* của thanh bên thì trang Bản đồ tô màu thửa của tổ đó (thôn không có phiên Bước 1 riêng: hiện cả xã), thửa tổ khác tô xám "TDP khác", nhãn tờ ghi số thửa của tổ; "(cả xã)" xem toàn bộ. Làm theo tổ vẫn được: chỉ tải những tờ phủ tổ đang làm, tờ của tổ khác tải thêm sau vào cùng bộ (cùng tên thì thay file cũ); tờ hiện thửa của tổ nào là do kết quả Bước 1, không do thư mục tải lên. Xóm, thôn hay cả xã đều chỉ là tên tổ đặt cho phiên Bước 1.'''),
    ('Bản đồ',
     'Trang Bản đồ báo `Bản vẽ không có đoạn nào làm ranh thửa được…`?',
     '''File .dgn trống, chỉ có lưới km / khung tờ, hoặc nhầm file không phải bản đồ địa chính: mở trong MicroStation kiểm tra, tải đúng file (cùng tên thì thay file cũ), đóng MicroStation rồi đọc lại.'''),
    ('Bản đồ',
     'Trang Bản đồ báo `không đọc được <tờ>.json` hoặc `không có sheet "NHAT KY"`?',
     '''JSON của tờ bị chép dở / sửa tay: chọn file .dgn của tờ ở tab **Quản lý bản đồ** rồi **Đọc lại** — tờ khác vẫn xem được, tên đã quy chủ không mất. Nhật ký quy chủ `ban_do/nhat_ky_quy_chu.xlsx` bị đổi tên / xóa sheet khi mở trong Excel: mở file, đổi tên sheet về đúng `NHAT KY`, lưu, đóng Excel rồi tải lại trang (trang Báo cáo ngày cũng báo cùng lỗi ở khối Số liệu hiện tại). Trên kho Drive là bảng `CAP_NHAT_THUA`, sheet `CAP NHAT`.'''),
    ('Bản đồ',
     'Chép file .dgn thẳng lên Drive (chế độ kho) thì có tự đọc không?',
     '''Không: app chỉ tự đọc file chọn ở ô tải lên. File chép vào đúng `dau_vao/ban_do/<bộ>/` của địa bàn trên Drive hiện trong bảng file là *Chưa đọc* (bấm **↻ Đọc lại kho** nếu chưa thấy) — bấm **Đọc N file cần đọc**, hoặc bấm đúp `xuat_ban_do_ngam.bat` để đọc ngầm các file cần đọc của bộ chính (bộ khác: `xuat_ban_do_ngam.bat --bo <bộ>`; đọc xong cả lượt tờ mới lên kho). Chép vào thư mục khác (địa bàn khác, ngoài `dau_vao/ban_do/<bộ>/`) thì app không thấy. File khác `.dgn` (`.mdb`, `.bak`…) app bỏ qua.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Chế độ kho khác chế độ máy thế nào?',
     '''Chế độ máy: dữ liệu nằm trong `data/<tỉnh>/<phường>/` của chính máy. Chế độ kho (quản trị bật trên máy): cùng cây thư mục nhưng nằm trên Google Drive dùng chung, nhiều máy, nhiều người làm trên một kho; các bảng (sổ theo dõi, bảng rà soát, kết quả phân loại, bảng cập nhật thửa) là Google Sheet. Thanh bên có khối **☁ Kho Drive**, trang Chạy bước có nút **↻ Đọc lại kho** ở góc trên trái.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Đăng nhập thế nào, bao lâu phải đăng nhập lại?',
     '''Mỗi người đăng nhập **Gmail của chính mình** trên từng máy: thanh bên → **Đăng nhập Google**, mật khẩu chỉ gõ trên trang của Google; lần đầu Google báo "chưa xác minh ứng dụng này" thì bấm **Nâng cao → Đi tới …**. Đang chờ đăng nhập mà lỡ F5 hay mở tab mới thì thanh bên vẫn báo đang chờ (có nút **Hủy đăng nhập**) — làm tiếp trên trang Google đang mở, đừng bấm đăng nhập lần nữa. Đăng nhập hết hạn sau 7 ngày → bấm **Đăng nhập lại**. Giao máy cho người khác: bấm nút đăng xuất cạnh Gmail ở thanh bên. Vì mỗi người một Gmail, lịch sử Drive và Google Sheet ghi đúng người sửa.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Nhiều máy làm chung thì mỗi máy làm được gì?',
     '''Mọi máy đã đăng nhập: Bước 0–3, 5 (báo cáo một thôn), rà soát OCR, sổ theo dõi, Bản đồ (đọc .dgn thì máy cần MicroStation). Bước 4 OCR: chỉ máy có 9router. Máy quản trị: thêm tạo địa bàn, chia sẻ cho Gmail và việc nền của kho (trang **Quản trị kho**).'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Khóa là gì, gặp "Đang có người giữ …" thì làm sao?',
     '''Khi chạy một bước, máy giữ khóa của việc đó (phiên Excel, sổ theo dõi, phiên OCR, bộ bản đồ…) để máy khác không chạy trùng; đang chạy thì khóa được gia hạn liên tục, máy treo thì khóa tự hết sau 10 phút. Gặp `Đang có người giữ "…": <máy> — chờ họ xong hoặc khóa hết hạn` thì chờ. Đã bấm **Dừng** hoặc máy treo: bấm **Giải phóng khóa của máy này** trên chính máy đó để người khác làm được ngay (khóa của lần chạy còn đang chạy ở cửa sổ dòng lệnh trên máy được giữ lại; muốn đẩy tiếp kết quả lần vừa Dừng thì cứ bấm **⬆ Đẩy tiếp lên kho**, không phải giải phóng trước).'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Vùng tạm là gì, có phải dọn không?',
     '''Mỗi lần chạy một bước, máy kéo đúng phần đầu vào cần dùng về một thư mục tạm trong `C:\\GTDD_TAM` (chỉ tài khoản Windows của bạn đọc được), chạy bước, đẩy kết quả lên kho, kiểm đủ từng file rồi mới xóa bản tạm. Mất mạng giữa chừng thì bản tạm được giữ và thanh bên báo "N lần chạy trên máy này chưa đẩy xong kết quả lên kho" → có mạng lại bấm **⬆ Đẩy tiếp lên kho**. Đừng tự xóa `C:\\GTDD_TAM`.'''),
    ('Kho dữ liệu chung (Google Drive)',
     '"N file của bạn chờ kho nhận sở hữu" là gì?',
     '''File bạn tạo trên kho lúc đầu thuộc Gmail của bạn và tính vào dung lượng Gmail của bạn; app đề nghị chuyển sở hữu về tài khoản kho, máy quản trị nhận 10 phút một lần nên số này tự giảm. Báo "Việc nền kho không cập nhật" hoặc file chờ quá một ngày → báo quản trị. Gmail của bạn nên còn trống ít nhất 2 GB.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Tôi là thành viên, muốn có địa bàn mới thì làm gì?',
     '''Bấm **Thêm** (＋) ở ô *Phường / xã*, gõ tỉnh và phường/xã rồi bấm **Gửi yêu cầu cho quản trị**: app ghi yêu cầu (tên địa bàn và Gmail của bạn) lên kho, quản trị thấy ở trang Quản trị kho và bấm *Tạo và chia sẻ*; xong thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút (F5 để thấy ngay). Yêu cầu còn chờ thì mở lại hộp chỉ báo "đang chờ quản trị". Gmail chưa được chia sẻ kho thì không gửi được: nhắn quản trị tên địa bàn và Gmail như hộp ghi.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Máy quản trị là máy nào, tạo địa bàn mới thế nào?',
     '''Máy quản trị là máy đã đăng nhập tài khoản kho (`python -X utf8 scripts/kho_dang_nhap.py --kho`), hoặc Gmail đang đăng nhập chính là tài khoản kho. Ở máy đó, hộp **Thêm địa bàn** (nút **Thêm** (＋) ở ô *Phường / xã*) có ô **Chia sẻ cho Gmail** và nút **Tạo trên kho**: tạo thư mục trên kho, cấp cho từng Gmail quyền sửa địa bàn và `_he_thong`, quyền xem `templates`, `chuan`, rồi chuyển ngay sang địa bàn mới (Gmail mới phải có trong Test users của app Google trước khi đăng nhập). Máy thành viên không tự tạo: bấm **Gửi yêu cầu cho quản trị** trong hộp; yêu cầu hiện ở đầu tab *Địa bàn & thành viên* của trang Quản trị kho, quản trị bấm **Tạo và chia sẻ** (hoặc **Từ chối**); xong thì địa bàn hiện trong ô của thành viên sau tối đa 1 phút.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Trang Quản trị kho là gì, ai thấy?',
     '''Trang **Quản trị kho** (mục **Quản trị** ở thanh bên) chỉ có ở chế độ kho và chỉ máy quản trị dùng được — máy đã đăng nhập tài khoản kho bằng `kho_dang_nhap.py --kho`, hoặc Gmail đang đăng nhập chính là tài khoản kho; máy khác mở ra chỉ thấy lời nhắc. Năm tab: *Địa bàn & thành viên* (yêu cầu địa bàn mới của thành viên — Tạo và chia sẻ / Từ chối; ai có quyền gì, thêm / bỏ người), *Việc nền* (lần chạy gần nhất, Chạy ngay, cài / gỡ lịch, file của mọi người chờ về kho, dung lượng kho), *Khóa* (khóa đang giữ trên toàn kho, dọn khóa hết hạn), *Lịch báo cáo ngày*, *Chế độ kho* của máy này. Mọi nút ghi đều hỏi **Xác nhận**; lệnh chạy hiện log ngay đầu trang.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Thêm hay bớt một người làm thế nào?',
     '''Ở máy quản trị, trang Quản trị kho → tab *Địa bàn & thành viên*: chọn địa bàn, gõ Gmail → **Thêm người** → **Xác nhận**: người đó được sửa địa bàn và `_he_thong`, xem `templates`, `chuan` (trọn gói như `kho_chia_se.py --them-nguoi`); rồi thêm Gmail đó vào **Test users** của app Google (Google Auth Platform → Audience) trước khi họ đăng nhập. Bớt người: chọn Gmail → **Bỏ quyền** → bấm **▶ Chạy ngay** ở tab Việc nền trước để file họ tạo đã về kho, tích *Bỏ cả quyền ở thư mục chung* nếu người đó nghỉ hẳn, rồi **Xác nhận**. Tạo địa bàn mới vẫn ở hộp **Thêm địa bàn** (nút **Thêm** (＋) ở ô *Phường / xã*).'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Việc nền của máy quản trị là gì, kiểm tra nó có chạy không ở đâu?',
     '''Là `kho_nhan_so_huu.py` chạy 10 phút/lần qua Task Scheduler ở máy quản trị: nhận sở hữu file mọi người đã đề nghị, làm yêu cầu bỏ đầu ra cũ, siết khóa tiêu đề Google Sheet, dọn khóa hết hạn của kho, ghi dung lượng kho cho mọi máy đọc. Tab *Việc nền* của trang Quản trị kho cho biết lịch đã cài chưa và chạy tiếp lúc nào, lần chạy gần nhất có lỗi không (log `data/_he_thong/kho_nhan_so_huu/<ngày>.log`), bao nhiêu file của ai còn chờ về kho; **▶ Chạy ngay** làm một lượt tức thì, **Cài lịch** / **Gỡ lịch** thay cho `--cai-lich` / `--go-lich`. Lịch chỉ chạy khi tài khoản Windows đó đang đăng nhập máy; thanh bên các máy báo "Việc nền kho không cập nhật" là lúc cần xem tab này.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Đưa file lên kho thế nào?',
     '''Dùng khung tải lên trên trang Chạy bước: Excel TDP ở Bước 0–1 trang Chạy bước Excel (**⬆ Tải Excel TDP từ máy này lên kho**); hồ sơ quét ở Bước 4 trang Chạy bước OCR (nút **📎** cạnh ô *Chế độ* — *Tải lên kho hồ sơ đơn vị …*: nhiều PDF / ZIP hoặc cả thư mục, vào thẳng `dau_vao/ho_so_quet/<đơn vị>/<Mã>/` của thôn đang chọn ở ô *Thôn / TDP* — câu "Tải hồ sơ quét lên thế nào?"). Tên sai bị từ chối kèm lý do; file trùng tên đã có trên kho **không bị ghi đè** — đổi tên rồi tải lại; tên chỉ khác hoa/thường với file đã có (`HS1-GCN.pdf` / `hs1-GCN.pdf`) cũng bị từ chối, vì kéo về máy Windows hai file đè lên nhau. Luôn tải qua app, không kéo thả thẳng trên web Drive.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Trên web Drive và Google Sheet được làm gì?',
     '''Sửa ô trong Google Sheet được, cùng lúc với app; không sửa dòng tiêu đề, không đổi tên cột, không sắp xếp lại cả bảng (dùng bộ lọc). Ô người khác vừa sửa không bị đè: app báo "đã được sửa ở trình duyệt" → bấm **↻ Đọc lại**, xem lại rồi lưu (trang Rà soát ghi cả giá trị trên Sheet lẫn giá trị bạn vừa nhập). **Không đổi tên, di chuyển, xóa file / thư mục trên web Drive**; muốn làm lại OCR dùng *Ép chạy lại*, cần xóa thì nhờ quản trị.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Bảng phân loại của Bước 1 trên kho tên là gì?',
     '''Google Sheet tên `<phường/xã> phân loại đất` — ví dụ *Cẩm Lý phân loại đất*, *Việt Yên phân loại đất*; nút **⬇ Tải về** sau Bước 1 lưu thành `<phường/xã> phân loại đất.xlsx`. Tên phường/xã lấy theo bảng tra địa chỉ 2 cấp đi kèm app; xã chưa có trong bảng thì theo tổ dân phố của phiên mang đúng tên xã (xã 2 cấp như Cẩm Lý), không có thì là tên thư mục địa bàn (`cam_ly`) — mọi máy ra cùng một tên. Bảng tạo trước 30/10/2026 còn tên `PHAN_LOAI_DAT` thì lần chạy Bước 1 kế tiếp của phiên đó tự đổi tên; bảng đã được đặt tên khác trên Drive thì app giữ nguyên tên đó (app nhận bảng theo thuộc tính riêng, không theo tên). Trong app, trong lệnh và trên máy (chế độ máy) file vẫn tên `PHAN_LOAI_DAT.xlsx`.'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Gặp "Gmail này chưa được chia sẻ địa bàn …" hoặc "Chỉ có quyền xem …"?',
     '''Gmail đang đăng nhập không được chia sẻ địa bàn đang làm (vừa đổi Gmail, quản trị vừa thu quyền) thì thanh bên báo và các trang dừng ở lời nhắc: chọn địa bàn khác ở ô Địa bàn, hoặc nhờ quản trị chia sẻ địa bàn cho Gmail của bạn với quyền sửa (cả khi chỉ có quyền xem).'''),
    ('Kho dữ liệu chung (Google Drive)',
     'Gặp "Kho đã dùng …%" hoặc "Kho gần đầy"?',
     '''Kho dùng từ 80 % báo vàng, từ 95 % chặn đẩy thêm: báo quản trị; kho dùng từ 95 % thì bộ chạy **không đẩy** kết quả lên kho (thanh bên báo đỏ *Kho gần đầy*, kết quả giữ ở máy): quản trị dọn xong thì bấm **⬆ Đẩy tiếp lên kho**. Cũng từ 95 %: nút tải file lên kho (Excel, hồ sơ quét, .dgn, mẫu báo cáo ngày) báo đỏ và không tải file nào — dọn xong thì tải lại.'''),
]

NHOM_HOI_DAP = list(dict.fromkeys(n for n, _, _ in HOI_DAP))
# Câu chỉ dành cho quản trị: bản đóng gói phát người dùng (config.BAN_PHAT_HANH) không có trang Quản trị kho nên ẩn các câu này
CAU_QUAN_TRI = {'Máy quản trị là máy nào, tạo địa bàn mới thế nào?', 'Trang Quản trị kho là gì, ai thấy?',
                'Thêm hay bớt một người làm thế nào?', 'Việc nền của máy quản trị là gì, kiểm tra nó có chạy không ở đâu?'}


def _khong_dau(s):
    """Chữ thường, bỏ dấu (đ → d) để tìm không cần gõ dấu."""
    s = unicodedata.normalize('NFD', s.casefold())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd')


def tim_hoi_dap(chuoi='', quan_tri=True):
    """Các mục (nhóm, câu hỏi, trả lời) có đủ mọi từ của `chuoi` trong câu hỏi hoặc trả lời — không phân biệt hoa thường, có dấu hay
    không; chuỗi trống → mọi mục. quan_tri=False bỏ các câu CAU_QUAN_TRI."""
    tu = _khong_dau(chuoi or '').split()
    return [m for m in HOI_DAP if (quan_tri or m[1] not in CAU_QUAN_TRI) and all(t in _khong_dau(m[1] + ' ' + m[2]) for t in tu)]


def hoi_dap_theo_nhom(muc=None):
    """[(nhóm, [mục…])] theo thứ tự NHOM_HOI_DAP, bỏ nhóm không còn mục (sau khi lọc)."""
    muc = HOI_DAP if muc is None else muc
    return [(n, [m for m in muc if m[0] == n]) for n in NHOM_HOI_DAP if any(m[0] == n for m in muc)]


def hoi_dap_markdown(quan_tri=True):
    """Thân mục Hỏi đáp (không có dòng tiêu đề ##): mở đầu, rồi mỗi nhóm một '### nhóm', mỗi câu '**câu hỏi** trả lời'
    (trả lời bắt đầu bằng bảng hay danh sách thì xuống dòng sau câu hỏi). quan_tri=False bỏ các câu CAU_QUAN_TRI."""
    phan = [HOI_DAP_MO_DAU]
    for nhom, ds in hoi_dap_theo_nhom(tim_hoi_dap('', quan_tri)):
        phan.append(f'### {nhom}')
        for _, cau_hoi, tra_loi in ds:
            cach = '\n\n' if re.match(r'(\||- |\d+\. )', tra_loi) else ' '
            phan.append(f'**{cau_hoi}**{cach}{tra_loi}')
    return '\n\n'.join(phan)
