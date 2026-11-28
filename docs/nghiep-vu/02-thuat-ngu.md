# 02 — Thuật ngữ

| Mục | Nội dung |
|---|---|
| Mục đích | Thống nhất nghĩa của các từ dùng trong hệ, tài liệu và giao diện. |
| Người đọc | Mọi người đọc bộ tài liệu nghiệp vụ; người mới vào dự án. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

Xếp theo bảng chữ cái tiếng Việt; số và ký hiệu đứng đầu. Cột *Nơi xuất hiện* ghi trang giao diện, file hay thư mục dữ liệu chính. Đường dẫn `data/<địa bàn>/…` là chỗ dữ liệu nằm trên máy chủ trung tâm / máy thợ, người dùng không đặt file tay.

## Số, ký hiệu

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **9router** | Bộ định tuyến model chạy trên máy thợ (`http://localhost:20128`), chuyển ảnh trang tới model OCR (GPT). Không có 9router thì không OCR bằng LLM được. | Trang **Chạy bước OCR** (*9router trên máy này: sẵn sàng*), Bước 4, công tắc *Đối chiếu bằng model OCR* |

## A — B

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Bá Nin** | App Windows mở bản web của máy chủ trung tâm trong cửa sổ riêng; giữ đăng nhập, lưu bản đồ để xem khi mất mạng. | Tải ở `https://banin.id.vn` |
| **Bá Nin Quét** | App điện thoại (tên cũ SmartDoc Scanner) chụp hồ sơ GCN / GT, CCCD, chữ ký; gửi lên máy chủ trung tâm sau khi ghép bằng mã QR. | Trang **Tiếp nhận hồ sơ**, **Nhập đơn đăng ký**; thư mục `ba-nin-quet/` |
| **Bàn giao** | Việc mang báo cáo Bước 5 và hồ sơ nộp VPĐK. Xuất báo cáo **chưa** là bàn giao; phải bấm **Đánh dấu đã bàn giao**. Lần xuất sau mặc định bỏ hồ sơ đã bàn giao. | **Rà soát OCR** → bảng *Báo cáo đã xuất*; sổ `ban_giao/so_ban_giao.xlsx`; cột *Đã bàn giao VPĐK* của báo cáo ngày |
| **Bản đồ địa chính (BĐĐC)** | Bản đồ hiện hành của xã / phường, file `.dgn` (MicroStation). Tờ / thửa BĐĐC là số tờ / thửa trên bản đồ này. | **Bản đồ**; **Quản trị** → *Bộ bản đồ*; cột V / W của báo cáo |
| **BIEU 01** | Sheet báo cáo thu thập theo mẫu Excel của VPĐK; mỗi dòng là một cặp người – thửa. Dữ liệu từ dòng 5, giữ công thức mẫu. | Bước 5: `BaoCao_ThuThap_OCR_<đơn vị>_<ngày>_<giờ>.xlsx` |
| **Biểu 1 (danh sách hồ sơ đã làm)** | File BIEU 01 của hồ sơ đã thu, đã nhập trước đây. Hồ sơ có **mã GCN** trong danh sách thì không OCR, không xuất lại. Khác với *BIEU 01* của báo cáo mới. | Ô *Tổng hợp thửa đã xử lý* của Bước 1; `scripts/da_lam.py`; ô *Đã làm (Biểu 1)* ở trang Chạy bước OCR |
| **Bộ bản đồ** | Một tập file `.dgn` của địa bàn (ví dụ một xã cũ). Một bộ là **bộ chính**, các bộ khác là **bộ phụ**. | **Quản trị** → *Bộ bản đồ*; **Bản đồ** |
| **Bước 0** | Kiểm tra trước khi chạy (công cụ, cột Excel, mã phiên). Chỉ còn dòng lệnh từ 28/11/2026. | `scripts/0_kiem_tra.py` |
| **Bước 1** | Gộp, lọc, phân loại thửa từ Excel của tổ. Chế độ *Phân loại*, *Tách theo thôn*, *Tách theo thôn cũ*. Chạy ngay trên máy chủ. | **Chạy bước Excel**; `scripts/1_process_land_data.py`; `PHAN_LOAI_DAT.xlsx` |
| **Bước 2** | Tạo / thêm thửa vào sổ theo dõi; tự chạy sau Bước 1 *Phân loại*. | `scripts/2_gcn_tracker.py`; `theo_doi/THEO_DOI_GCN.xlsx` |
| **Bước 3** | Tạo đơn Word hàng loạt — **đã gỡ** 16/11/2026, thay bằng trang **Nhập đơn đăng ký**. | Chỉ còn trong tài liệu cũ |
| **Bước 4** | OCR hồ sơ quét của một đơn vị (thôn); hai chế độ chính *OCR mới*, *Chỉ tạo lại bảng rà soát*, và *OCR đơn ĐKĐĐ (chưa có GCN)*. Chạy ở máy thợ. | **Chạy bước OCR**; `scripts/4_ocr_processor.py` |
| **Bước 5** | Xuất báo cáo BIEU 01 từ bảng rà soát; tự đánh dấu sổ theo dõi. | **Rà soát OCR** → nút **Báo cáo Bước 5**; `scripts/5_export_ocr_report.py` |

## C

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Cần quy chủ** | Thửa trong danh sách phân loại mà cột *Thông tin chủ* còn trống (kể cả "Vắng chủ", "#N/A"). | Thẻ *Cần quy chủ · còn/tổng* trang **Bản đồ**; **Tiến độ**; ô *Lọc theo chủ* của Bước 1 |
| **Cần rà soát (sheet)** | Sheet của file phân loại Bước 1: thửa thiếu khóa tờ / thửa hoặc mã đất ghép (ví dụ `ODT+CLN`) cần xem tay. | `PHAN_LOAI_DAT.xlsx` |
| **CCCD / GT** | Căn cước công dân / giấy tờ tùy thân của chủ sử dụng. Trong tên file, ảnh và nhóm trang, **GT** là phần giấy tờ (thẻ). | `<Mã> - GT.pdf`; nhóm trang *GT* ở **Tiếp nhận hồ sơ**; cột I (số định danh) của báo cáo |
| **Chia / Gộp** | Chia một phiên rà soát cho nhiều người (mỗi người một file ZIP), rồi gộp bảng trả về vào bảng chính, chọn giá trị ở ô xung đột. | **Rà soát OCR** → nút **Chia / Gộp** |
| **Chưa đạt chuẩn** | Dòng rà soát chưa *Đã kiểm* hoặc thiếu một trong C / D / I / J. Chế độ *Tách* đưa các dòng này sang sheet riêng. | Sheet `Chưa đạt chuẩn` của báo cáo Bước 5 |
| **`CHUACOGIAY_<mã xã>_<tờ>_<thửa>`** | Mã hồ sơ của đơn ĐKĐĐ cho thửa chưa có GCN; ghi vào cột C của BIEU 01, phân loại *Loại 5*. | Phiên `ddk_<thôn>`; hộp *Lưu vào hồ sơ* trang **Nhập đơn đăng ký** |
| **Chủ sử dụng xác minh** | Tên chủ người làm ghi khi xác minh tại thực địa (tab *Quy chủ* của thẻ thửa, cột của sổ theo dõi). | **Bản đồ**, **Sổ theo dõi** |

## D — Đ

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **DGN** | Định dạng file bản đồ của MicroStation V8 (gCadas / Famis). Đọc qua MicroStation chạy ngầm trên máy thợ. | **Quản trị** → *Bộ bản đồ*; `scripts/xuat_ban_do.py` |
| **DoiChieu** | Sheet cuối báo cáo Bước 5: mọi ô người kiểm đã sửa (cũ → mới), ghi chú, hồ sơ bỏ qua và lý do. | Báo cáo Bước 5 |
| **Đã kiểm / Loại bỏ / Chưa kiểm** | Ba *Trạng thái rà soát* của một dòng. Chỉ dòng *Đã kiểm* (và đủ C / D / I / J) vào báo cáo; *Loại bỏ* là dòng trùng / rác, không xóa hẳn. | **Rà soát OCR**; cột C của file `Rà soát <thôn>.xlsx` |
| **Đất UBND** | Thửa có chủ ghi chứa từ khóa UBND; tách sheet riêng ở Bước 1. Báo cáo ngày gộp với *Đất khác*. | `PHAN_LOAI_DAT.xlsx`; báo cáo ngày |
| **Địa bàn** | Một xã / phường trong hệ (`data/<tỉnh>/<xã>/`). Quyền người dùng cấp theo địa bàn. | Khung **Địa bàn làm việc** đầu trang; **Quản trị** |
| **Địa chỉ 2 cấp** | Địa chỉ sau sáp nhập: `Thôn …, Xã …, Tỉnh …` (bỏ cấp huyện). Cột Q (địa chỉ người sử dụng) ghi 2 cấp; cột X (địa chỉ thửa) giữ nguyên như GCN. | Báo cáo Bước 5; ô *Tên cũ trong địa chỉ* ở **Quản trị** |
| **ĐKĐĐ** | Đăng ký đất đai. *Đơn ĐKĐĐ* là đơn người sử dụng ký để đăng ký thửa; thửa chưa có GCN thì hồ sơ là đơn + CCCD. | **Nhập đơn đăng ký**; phiên `ddk_<thôn>`; Bước 4 chế độ *OCR đơn ĐKĐĐ* |
| **Đơn vị OCR** | Thôn / TDP đang chọn ở ô *Thôn / TDP*. Mỗi đơn vị một thư mục hồ sơ và một phiên lâu dài. *(cả xã)* chỉ để xuất báo cáo gom. | **Chạy bước OCR**; `dau_vao/ho_so_quet/<thôn>/` |

## G — K

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **GCN** | Giấy chứng nhận quyền sử dụng đất (sổ đỏ / sổ hồng). **Mã hồ sơ** của hồ sơ GCN là **số phát hành** in trên bìa (ví dụ dạng `AA 123456`). | Cột C (số phát hành), D (ngày cấp), E (số vào sổ) của BIEU 01; `<Mã> - GCN.pdf` |
| **Ghép điện thoại** | Tạo mã QR **một lần, hạn 10 phút** để điện thoại vào bằng tài khoản của người tạo mã. | Nút biểu tượng điện thoại ở **Tiếp nhận hồ sơ**, **Nhập đơn đăng ký** |
| **Hàng đỏ / xanh / vàng** | Màu cả dòng ở bảng rà soát: **đỏ** thiếu / không quét được GCN, GT; **xanh lục** GCN và thẻ lệch nhau hoặc có chuyển quyền; **vàng nhạt** thiếu trường quan trọng, đọc mờ. | **Rà soát OCR** |
| **Hồ sơ OCR (sheet)** | Sheet của sổ theo dõi chứa thửa có hồ sơ GCN / GT mà sổ chưa có. | `THEO_DOI_GCN.xlsx` |

## L — M

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Loại 5** | Phân loại ở cột AY của BIEU 01 cho hồ sơ đơn ĐKĐĐ chưa có GCN. | Báo cáo Bước 5 của phiên `ddk_<thôn>` |
| **Mã tờ-thửa** | Khóa một thửa ghép từ số tờ và số thửa **2 cấp** (bản đồ hiện hành), chuẩn hóa (`047` = `47`). | Sổ theo dõi, Bản đồ, Bước 1 |
| **Mã xã** | Mã đơn vị hành chính 5 chữ số (Cẩm Lý `07519`). Cột B của BIEU 01, phần giữa của mã `CHUACOGIAY_…`. | **Quản trị** → *Xã / phường* → **Sửa** → ô *Mã đơn vị hành chính* |
| **Máy chủ trung tâm** | Máy chủ `https://banin.id.vn` (máy ảo Oracle) giữ dữ liệu, phục vụ bản web ở `/lam-viec/`, chạy Bước 1, 2, 5, báo cáo ngày. | `trung_tam/` |
| **Máy thợ** | Máy Windows của quản trị viên đăng ký nhận việc nặng từ hàng đợi: OCR, đọc mã khi đổi tên, đọc `.dgn`. | Chấm xanh / xám cạnh mục *Chạy bước OCR* ở thanh bên; **Quản trị** |
| **Mẫu số 15a** | *Danh sách những người sử dụng chung thửa đất…*, in kèm đơn khi tích **Có chung quyền**. | **Nhập đơn đăng ký** |

## N — O

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Nhật ký** | Bảng ghi mọi lần ghi dữ liệu: lúc nào, Gmail nào, máy nào, địa bàn, nguồn, cũ → mới. **Chỉ thêm**, không sửa / xóa được. | **Quản trị** → **Nhật ký** (chỉ quản trị viên); bảng `nhat_ky` |
| **Nguồn (của lần ghi)** | Nhãn trong nhật ký: *Sửa tay*, *Máy đọc*, *Gộp bảng*, *Nhập đơn*, *Thu hồi*, *Đẩy dữ liệu*, *Khôi phục*, *Tự động*, *Sửa thẳng máy chủ*. | **Quản trị** → **Nhật ký** |
| **O / P / Q (cột)** | Cột người sử dụng hiện tại của BIEU 01: O họ tên, P số định danh, Q nơi thường trú (2 cấp). Chỉ điền khi GCN **không** chuyển quyền mà thẻ GT là của người khác. | Bảng rà soát, báo cáo Bước 5 ([06-quy-tac-nghiep-vu.md](06-quy-tac-nghiep-vu.md) BR-09) |
| **OCR** | Máy đọc chữ trên ảnh. Trong hệ có hai loại: **OCR bằng LLM** qua 9router (Bước 4) và **RapidOCR** chạy cục bộ. | Bước 4, Tiếp nhận, Đổi tên |

## P — Q

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Phân khai (danh sách, Tổng phân khai)** | Danh sách thửa giao cho tổ / thôn phải làm — trong hệ là danh sách phân loại Bước 1 chia theo tờ của thôn. *Tổng phân khai 2026–2027* tự tính từ đó. Thửa trên hồ sơ không khớp danh sách thì vào dòng *Chưa khớp danh sách phân khai*. | Tab *Báo cáo ngày*; sheet *LƯU Ý* |
| **Phân loại (danh sách phân loại)** | Kết quả Bước 1: thửa còn phải làm, chia *Đất ở / NN – Có chủ / Chưa có chủ*, *Đất khác*, *Đất UBND*, *Cần rà soát*. | `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx`; dấu ✓ / ✗ cột *PL* trang **Nhập đơn** |
| **Phiên** | Một mã chạy chung các bước (thư mục `dot/<mã phiên>/`, cờ `--dot`; trước 24/10/2026 gọi là *đợt*). Bước 1: máy chủ **tự chọn** phiên (từ 22/11/2026 không có ô mã phiên) — phiên Bước 1 mới nhất của địa bàn, mỗi TDP một phiên; địa bàn chưa chạy Bước 1 thì tạo `buoc_1`. OCR: phiên lâu dài `ocr_<thôn>` (GCN) và `ddk_<thôn>` (đơn ĐKĐĐ). | **Chạy bước Excel**, **Chạy bước OCR**, **Rà soát OCR** |
| **Phiếu kê thửa** | Phiếu A4 in trắng để người dân tự ghi tờ / thửa; chụp lại cho máy đọc và điền vào đơn nhiều thửa. | **Nhập đơn đăng ký** → nút **Phiếu kê thửa** |
| **PL01 (Phụ lục 01)** | Mẫu đơn đăng ký và Thông báo kết quả đăng ký đất đai hệ đang in (từ 16/11/2026). | **Nhập đơn đăng ký** |
| **Quy chủ** | Ghi tên chủ sử dụng cho thửa chưa có chủ (từ thực địa, từ đơn). Ghi phủ lên Bước 1 theo từng cột, không sửa file nguồn. | Thẻ thửa → tab **Quy chủ** trang **Bản đồ**; tự điền khi lưu đơn |
| **Quy đổi tờ** | Bảng đổi số tờ của xã cũ (in trên GCN cũ) sang tờ bản đồ hiện hành (V từ T). Ví dụ Cẩm Lý: Cẩm Lý cũ giữ số, Vũ Xá cũ cộng 129, Đan Hội cũ cộng 176; Việt Yên: tờ < 55 cộng 100. | **Quản trị**; `config.quy_doi_to`; cột V của báo cáo |
| **Quyền xem / sửa** | Quyền của tài khoản nhân viên trên **một địa bàn**. Quản trị viên có mọi quyền ở mọi địa bàn. | **Quản trị** → người dùng ([03-vai-tro-phan-quyen.md](03-vai-tro-phan-quyen.md)) |

## R — S

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **RapidOCR** | Bộ đọc chữ chạy ngay trên máy, không gửi ảnh ra ngoài. Đọc mã bìa GCN, cắt / đọc thẻ CCCD, đọc phiếu kê thửa trước khi nhờ model. | Tiếp nhận (*Mã đọc từ bìa:*), Đổi tên theo mã GCN, Nhập đơn |
| **Rà soát** | Việc người kiểm đối chiếu từng dòng OCR với ảnh, sửa ô, đặt trạng thái. Bắt buộc giữa Bước 4 và Bước 5, không mang số bước. | **Rà soát OCR**; `dot/<phiên>/Rà soát <thôn>.xlsx` |
| **Sổ bàn giao** | Danh sách hồ sơ đã bàn giao của địa bàn. | `ban_giao/so_ban_giao.xlsx`; bảng `ban_giao` |
| **Sổ theo dõi** | Sổ mỗi thửa một dòng: cột xanh từ Bước 1 (không sửa), cột vàng nhập kết quả điều tra (xác minh chủ, tình trạng GCN, đã thu CCCD / GCN, mã hồ sơ, phiên). | **Sổ theo dõi**; `theo_doi/THEO_DOI_GCN.xlsx` |

## T

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **TDP** | Tổ dân phố — đơn vị dưới **phường**. Giao diện ghi *TDP* khi địa bàn là phường, *thôn* khi là xã. | Ô *Thôn / TDP*; **Quản trị** |
| **Thôn / thôn cũ** | Thôn là đơn vị dưới **xã** sau sáp nhập (Cẩm Lý: 9 thôn). Thôn cũ là thôn trước sáp nhập, gộp vào thôn mới (cột *Thôn cũ gộp vào*). | `thon.json`; **Quản trị** → *Thôn / TDP*; Bước 1 *Tách theo thôn cũ* |
| **Thông báo kết quả** | Thông báo kết quả đăng ký đất đai của UBND xã gửi người đăng ký (mẫu PL01), số `<số>/TB-ĐKĐĐ`. | **Nhập đơn đăng ký** (nút **Thông báo kết quả**); ô *Kèm Thông báo kết quả…* của Bước 5 |
| **Thông tin chủ / Tên chủ** | *Thông tin chủ*: tên chủ theo bản đồ địa chính (BĐĐC); *Tên chủ*: tên tổ ghi. Bước 1 xét có chủ theo *Tên chủ* trước. | Excel nguồn, `PHAN_LOAI_DAT.xlsx` |
| **Thu hồi** | Rút hồ sơ đã chuyển vào OCR về *Chờ chuyển* để sửa; dòng rà soát cũ thành *Loại bỏ*. Khác với *thửa Đã thu hồi* ở Excel nguồn (thửa bị Nhà nước thu hồi, Bước 1 loại). | **Tiếp nhận hồ sơ** → **Thu hồi** |
| **Tiếp nhận** | Nhận hồ sơ điện thoại gửi lên máy chủ: kiểm mã, sửa trang, rồi **Chuyển vào OCR**. | **Tiếp nhận hồ sơ** |
| **Tờ / thửa 2 cấp – 3 cấp** | *2 cấp*: số tờ / thửa trên bản đồ hiện hành (sau sáp nhập), dùng làm Mã tờ-thửa. *3 cấp*: số tờ / thửa theo xã cũ. | Sổ theo dõi (cột `(3 cấp)`), Bản đồ (cách xem *Tờ 2 cấp*) |
| **Tờ chung** | Tờ bản đồ khai cho nhiều thôn: thửa ở tờ đó tính cho **mọi** thôn có tờ, nên không cộng các thôn ra tổng cả xã. | Bước 1 *Tách theo thôn*, báo cáo ngày (cột *Tờ chung với*) |
| **Tripod (chế độ)** | Điện thoại gắn trên giá, người ngồi máy tính bấm chụp (F8 / F9). | **Tiếp nhận hồ sơ**, **Nhập đơn đăng ký** |

## V — X

| Thuật ngữ | Nghĩa | Nơi xuất hiện |
|---|---|---|
| **Vé tải** | Chuỗi ngẫu nhiên 256 bit để trình duyệt tải thẳng gói ZIP lớn; quyền kiểm lại mỗi lần dùng. | Tải ZIP Chia phiên, gói hồ sơ báo cáo |
| **VPĐK** | Văn phòng đăng ký đất đai — nơi nhận bàn giao BIEU 01 và hồ sơ. | Cột *Đã bàn giao VPĐK* của báo cáo ngày |
| **Xã / phường cũ – mới** | Đơn vị trước và sau sáp nhập. Cẩm Lý mới = Cẩm Lý cũ + Vũ Xá cũ + Đan Hội cũ; GCN cũ in tờ theo xã cũ. | Cột *Xã 2 cấp* / *Xã 3 cấp* của sổ theo dõi; quy đổi tờ |
| **Xung đột nguồn (sheet)** | Sheet ghi thay đổi của Excel nguồn so với sổ theo dõi khi chạy lại Bước 1 / Bước 2. | `THEO_DOI_GCN.xlsx` |

## Cần người dùng xác nhận

1. *Phân khai* trong nghiệp vụ có đúng là "danh sách thửa giao cho thôn phải làm trong giai đoạn" không — hệ dùng danh sách phân loại Bước 1 thay cho nó.
2. *Biểu 1* (danh sách hồ sơ đã làm) và *BIEU 01* (sheet báo cáo) hiện chỉ khác nhau ở cách viết; có muốn đổi tên gọi một trong hai cho khỏi nhầm không.
3. Nghĩa đầy đủ của *VPĐK* ở địa phương (chi nhánh hay cấp tỉnh).
4. *Chủ sử dụng xác minh* và *Thông tin chủ* sau quy chủ: thuật ngữ nghiệp vụ chuẩn người dùng muốn dùng là gì (hệ chốt 14/11/2026 *Thông tin chủ* ghi **người đang sử dụng**).
5. Ví dụ quy đổi tờ lấy từ tài liệu kỹ thuật ([HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 5, *Rà soát*); bảng quy đổi thật do quản trị viên khai ở trang **Quản trị** có thể đã khác.
