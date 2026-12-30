# Kế hoạch chuyển sang Rust — phần còn lại

> Rà 30/12/2026 (#1674, Walter chốt bỏ docs trùng): phần đã xong của kế hoạch
> gốc (GĐ0–GĐ4, phần lớn GĐ5/GĐ6, bảng thư viện, kết quả 22/11/2026) đã xoá
> khỏi file này — lịch sử ở git + issue/PR/comment (Project #8). File này chỉ
> giữ việc chưa xong. Trạng thái tuyến hiện tại xem [kt1-so-rust.md](kt1-so-rust.md)
> và README; không chép số đo theo ngày vào đây nữa.

## Còn lại

- **1 tuyến Python chưa có bản Rust:** `buoc-0` (giữ Python, quét Windows bằng
  C# theo chốt của Walter — không chuyển). 3 tuyến Chỉ in CCCD (#1767) đã có
  bản Rust parity 30/12/2026, chỉ bật đích danh `CHI_DICH_DANH`; còn đo parity
  dữ liệu thật rồi Walter chốt bật từng tuyến.
- **KT-1 mở nốt:** 4 tuyến đọc còn giữ `so` (`quan-tri/so-do`,
  `quan-tri/truy-van-cham`, `suc-khoe`, `su-kien`) mở `rust` khi parity xanh
  (gate ≥20 lượt so khớp / ≥3 ngày / 0 lệch / 0 lỗi 5xx); tuyến ghi và việc nền
  Rust (8/8 trong mã) bật từng nhóm đủ gate. Bỏ điều kiện chờ 30 ngày (Walter
  chốt 28/12/2026): đủ gate + cover kỹ scenario (đúng byte/trạng thái/lỗi,
  phân quyền, dữ liệu rỗng/lớn/biên, ngày giờ, tệp) là rút Python fallback ngay,
  không viết tiếp Python/pytest cho phần đó, test mới viết Rust-only.
- **Nhập đơn còn ở Python:** `GET don/in` và phần nhóm `nhap-don` sinh
  PDF/xử lý ảnh không trùng byte; tuyến ảnh `POST …/nhap-don/anh` bản Rust đã
  có nhưng **chưa bật** — chỉ thêm dòng công tắc sau khi đo trên điện thoại
  thật tỉ lệ đọc được mã QR (thẻ 1012 px + vùng mã QR gốc) không kém Python.
- **Ảnh / PDF / OCR đẩy sang máy thợ (GĐ5 A–G):** GĐ A/B/E phần tuyến và GĐ G
  phần mã đã xong; còn GĐ C–F, cài `cai_ocr.sh` + so trên bìa thật/đo ARM cho
  GĐ G, dựng sẵn/dựng bù `anh_ra_soat` trên máy thợ cho trang không phải một
  ảnh. Thiết kế giữ nguyên ở mục dưới.
- **Máy thợ thật:** chạy `banin-tho cai-tu-chay` thay Task Scheduler, thử tự
  cập nhật nhị phân trên máy thợ thật (mã đã có).
- **GĐ6 gỡ Python:** gỡ khỏi máy chủ thật theo từng nhóm tuyến đủ gate; tạo
  nhánh `python-cuoi` ngay trước PR gỡ Python đầu tiên (xác nhận lại với
  Walter khi làm PR đầu tiên); bỏ venv/pip làm cuối khi mọi tuyến/việc nền đã
  Rust. Dừng ở bất kỳ cổng nào hệ thống vẫn chạy đủ vì phần chưa chuyển còn
  nguyên Python.

#### Đẩy xử lý ảnh / PDF / OCR sang máy thợ (người dùng chốt 01/12/2026)

Thay cách "so có ngưỡng rồi chuyển từng tuyến ảnh sang Rust trên máy chủ" ở bảng trên. Người dùng chọn hướng **máy chủ chỉ nhận / lưu byte**: việc nặng hay việc dựng tệp (chuẩn hóa, dò góc, làm rõ thẻ, ghép PDF, OCR) chuyển sang máy thợ (`banin-tho`, dùng lại `crates/anh`, `crates/ocr`), để gỡ hẳn được Python khỏi máy chủ. Hồ sơ dùng được ngay bằng byte gốc; kết quả của máy thợ tới sau chỉ làm ảnh tốt hơn. Không tuyến nào cần có máy thợ bật mới trả lời được.

Năm điểm đã chốt (theo khuyến nghị):
1. **Cảnh báo mờ / tối** tính bằng Rust ngay trên máy chủ (giải mã + phương sai Laplacian, so theo ngưỡng với bản Python), vẫn trả trong câu trả lời gửi trang.
2. **Khoanh vùng đọc mã** (`doc-vung`) chạy `banin-ocr` Rust trên máy chủ (nhị phân đích gnu + onnxruntime aarch64) — ngoại lệ duy nhất còn OCR trên máy chủ; thiếu onnxruntime thì trả 409, người dùng gõ tay.
3. **Không có máy thợ nào bật** thì chỉ cảnh báo: số "việc ảnh chờ" trên thanh việc tồn + ntfy khi chờ quá 4 giờ; hồ sơ dùng ảnh gốc chưa nắn.
4. **Ảnh CCCD / GCN đi qua máy thợ** cho việc ảnh nền, với điều kiện: việc ảnh không gọi LLM (trừ đọc phiếu kê thửa — loại `phieu_ke_thua` của BM-10); ảnh chỉ nằm trong bộ nhớ / thư mục tạm của việc và xóa ngay khi xong; máy thợ bật BitLocker (KT-7); sửa [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 6 trong cùng PR.
5. **In PDF của Nhập đơn**: Rust gọi cùng Chromium với cùng cờ trên máy chủ (`pdf_tu_html` bản Python chỉ là lớp gọi tiến trình), người dùng không thấy khác; ghép PDF bằng `lopdf`, so theo cấu trúc.

Từng tuyến:

| Tuyến | Sau khi chuyển |
|---|---|
| `POST /tiep-nhan/{id}/trang`, lệnh tripod của hồ sơ | Rust trên máy chủ: soi byte (chặn HEIC, quá 60 triệu điểm ảnh — bộ đọc header của `tripod_anh.rs`), bóc EXIF không mã hóa lại (hướng EXIF thành `xoay`), mờ / tối. Việc nền `anh_trang` cho máy thợ: thu cạnh / JPEG q90 khi cần, góc GCN, thẻ GT (gộp `do_gt`), ảnh hiện + ảnh nhỏ; góc tới sau qua SSE |
| `GET …/trang/{id}/anh` | Ảnh hiện máy thợ dựng sẵn; chưa có thì ảnh gốc kèm `goc` / `xoay`, trình duyệt tự nắn (`nan_anh.ts`) và xoay |
| `doc_bia`, `do_gt` (đang chạy trên máy làm việc của máy chủ) | Chuyển sang máy thợ; mã gợi ý từ bìa tới trễ hơn, chỉ có khi máy thợ bật |
| `POST /dia-ban/{id}/tiep-nhan/chuyen` | Chỉ đổi dữ liệu, ghi danh sách trang vào `tham_so` của việc OCR; máy thợ ghép PDF ở đầu việc `ocr` rồi báo `ocr-xong` (Thu hồi, hồ sơ quét, bàn giao Drive phải chấp nhận PDF chưa có) |
| `GET /ra-soat-dong/{id}/trang-anh` / `…/anh` | `trang-anh` Rust trùng byte (tính cỡ từ cỡ trang PDF); `anh` lấy luồng JPEG nhúng của trang, trang không phải một ảnh thì máy thợ dựng sẵn + việc dựng bù |
| Nhập đơn: `nhap-don/pdf`, `phieu-ke-thua/pdf`, `dung-don`, `GET don/in`, `luu-ho-so` | Rust gọi Chromium, `lopdf` ghép (`luu-ho-so` xong 02/12/2026 — `nhap_don_ho_so.rs`, kiểm / đếm trang PDF bằng `lopdf`) |
| `nhap-don/anh` | Cắt thẻ trên trình duyệt (`cat_trang.ts`), QR bằng `anh::qr` Rust trên máy chủ; làm rõ thẻ + OCR chữ in là việc nền `anh_don` của máy thợ |
| `phieu-ke-thua/word` / `…/doc` | Word bằng `crates/docx`; đọc phiếu là việc `doc_phieu` của máy thợ (không có máy thợ chạy → 409 `chua_co_may_tho`) |

Cơ chế: loại việc mới `anh_trang`, `doc_bia`, `anh_ra_soat`, `doc_phieu`, `anh_don` (bỏ khỏi danh sách loại của máy làm việc máy chủ); dùng lại `POST /viec/nhan|gia-han|loi`, `viec_tep` + `GET /tho/tep/{sha256}`, `PUT /dia-ban/{id}/tep/{sha256}`; tuyến báo xong mới chỉ viết bằng Rust `POST /tho/viec/{id}/anh-xong` (một giao dịch, Idempotency-Key, SSE `sua`, điều kiện ghi theo `sha_goc` / `goc` / `xoay` để không đè chỉnh tay). Mọi máy thợ còn hiệu lực nhận việc.

| GĐ | Việc | Công | Xong khi |
|---|---|---|---|
| A | Khung: loại việc, `viec_tep` lúc giao, `anh-xong`, chỗ gắn việc trong `banin-tho`, đếm việc ảnh chờ + ntfy | 3–4 ngày | test hai bản trên máy chủ thử (`test_tho_rust.py`) |
| B | `do_gt` + `doc_bia` sang máy thợ | 3 ngày | 1 tuần chạy song song: góc lệch ≤ 0,5 % cạnh, mã bìa trùng |
| C | Gửi trang + tripod hồ sơ: tuyến Rust + `anh_trang` + ảnh hiện dự phòng trên trình duyệt | 5–7 ngày | bộ ảnh chuẩn có nhãn (nhãn mờ / tối trùng), không còn EXIF GPS trong kho, so nhãn trên lượt thật đạt (dưới bảng) — C1a so nhãn (#971); **C1b mã xong 02/12/2026**: tuyến gửi trang bản Rust (`tuyen_ghi/tiep_nhan_trang.rs`, bóc siêu dữ liệu `anh_goc.rs`, xếp `anh_trang` / `do_gt` / `doc_bia`; test `test_cua_rust_gui_trang.py` — chuỗi GCN so theo cấu trúc, EXIF GPS bị bóc, EXIF xoay → `xoay`); còn C2 (máy thợ làm `anh_trang` thật), C3, C4 |
| D | Chuyển không ghép PDF; máy thợ ghép trong việc `ocr` | 4–5 ngày | so PDF theo cấu trúc trên ≥ 50 hồ sơ thật; Bước 4 ra cùng bảng rà soát |
| E | Rà soát: `trang-anh`, `anh`, dựng bù | 3 ngày | `trang-anh` trùng byte — 01/12/2026 xong hai tuyến (`tuyen/ra_soat_anh.rs`, `tep/ra_soat_anh.rs`, `pdf_trang.rs`; test `test_cua_rust_ra_soat_anh.py`), còn dựng bù `anh_ra_soat` chờ GĐ A |
| F | Nhập đơn: Chromium từ Rust, `lopdf`, QR Rust, `doc_phieu` / `anh_don`, Word phiếu | 7–10 ngày | so cấu trúc PDF / Word; `nhap-don/anh` trên điện thoại thật — 02/12/2026 xong `doc_phieu`: bản Rust của `…/phieu-ke-thua/doc` xếp việc (202, 409 `chua_co_may_tho`; chỉ bật bằng dòng đích danh — `tuyen_ghi::CHI_DICH_DANH`), ảnh ở `<kho>/.viec_tam/`, máy thợ đọc bằng `tho/src/phieu.rs` (RapidOCR Rust + model OCR của máy thợ, PDF bằng pdfium tiến trình con), báo `doc-phieu-xong`; test `test_doc_phieu_rust.py` (ảnh + PDF qua `banin-tho` thật). Bật khi đã cài máy thợ Rust trên máy quản trị |
| G | `doc-vung` bằng `banin-ocr` gnu trên máy chủ | 2–3 ngày | so văn bản trên bộ chuẩn, đo thời gian trên ARM — **mã xong 01/12/2026** (`tuyen_ghi/tiep_nhan_doc_vung.rs`, chế độ đọc vùng của `banin-ocr`, `cai_ocr.sh`; test so trên bìa giả; còn: so trên bìa thật — `rust/so_gd5.py` phần `ma_vung` —, dựng ARM64 + cài trên máy chủ, đo thời gian trên ARM) |

**Điều kiện bật dòng `rust` cho tuyến gửi trang bản Rust (GĐ C, chốt 01/12/2026 — hướng A).** Tuyến ghi chạy so của cửa là bản Python, không chạy kèm bản Rust, mà tuyến Rust mới cố ý khác bản Python (giữ byte gốc, không thu 2.500 px) nên không so trả lời được. Thay vào đó đo nhãn: bật `TRUNG_TAM_ANH_SO` có `nhan` — mỗi trang mới, sau khi đã trả lời, bản Rust tính số đo mờ / tối trên byte gốc cạnh bản Python (`tiep_nhan.so_nhan_nen`, mặc định tắt; lỗi không bao giờ làm hỏng lượt gửi; chỉ ghi số đo, nhãn hai bên, cỡ ảnh, id trang) — `python -m trung_tam.anh_so` đếm. Bật khi đủ cả hai: (1) lượt thật ≥ 20 trang trên ≥ 3 ngày, **không lệch nhãn nào ngoài nhóm sát ngưỡng** (lật nhãn quanh ngưỡng — `net` trong ±25 % của 40, `sang` trong ±10 mức của 110 — kê riêng, người dùng xem rồi chốt); (2) C4 — bộ ảnh chuẩn giả có nhãn — trùng nhãn.

Tiến độ GĐ F — `nhap-don/anh` (02/12/2026): trang Nhập đơn (Chọn file…) và mục *CCCD, ký* của trang Điện thoại cắt thẻ trên trình duyệt (`gui_anh.ts` chế độ GT); cửa Rust `POST …/nhap-don/anh` (`tuyen_ghi/nhap_don_anh.rs`) nhận thẻ đã cắt (JPEG 1012 × 638) kèm tối đa hai vùng mã QR cắt từ ảnh gốc (`cat_trang.ts` `vungQr` — cả bản Python đọc QR trên đó trước thẻ 1012 px, như thứ tự `doc_cccd`), đọc QR bằng `anh::doc_qr`, lời nhắc mờ / lóa / tối (`anh::the::danh_gia_the`), xếp việc `anh_don`; chữ ký chuẩn hóa bằng Rust (điểm ảnh trùng Pillow); máy thợ `banin-tho` nhận mặc định (`crates/tho/src/anh_don.rs`) xoay + làm rõ, đọc chữ in (port `tach_chu` / `tach_mrz`), báo `anh-xong` có `don_id` (`tho_anh_don.rs`: điều kiện ghi theo ảnh gốc / `ket_qua` / cờ `cho`, không đè kết quả QR). Ảnh chưa cắt, PDF, ảnh thô app Bá Nin Quét gửi (`POST /don-mo/{id}/anh`) vẫn cắt bằng OpenCV của Python. Trang hiện câu nhắc khác nhau khi có / chưa có máy thợ đang chạy nhận `anh_don` (`may_tho` của trạng thái phiên). **CHƯA BẬT** trên máy chủ thật (người dùng chốt 02/12/2026): chỉ thêm dòng công tắc `rust POST /api/v1/dia-ban/{id}/nhap-don/anh` sau khi đã đo trên điện thoại thật tỉ lệ đọc được mã QR (thẻ 1012 px + vùng mã QR gốc) không kém bản Python (cũng là điều kiện xong của GĐ F). Cờ cho trang web (người dùng chốt 02/12/2026 "giữ ảnh gốc tới khi bật Rust"): cửa gắn header `X-BaNin-Anh-Don: rust` vào MỌI trả lời khi dòng công tắc làm tuyến này chạy bản Rust (`tuyen_ghi::nap_anh_rust`; bản Python không gắn); trang Nhập đơn / Điện thoại đọc header từ mọi lượt gọi API (`api/anh-don.ts`) — có thì cắt thẻ + gửi vùng mã QR, không thì gửi ảnh chụp gốc như trước PR và bản Python xử lý y như trước (nhánh thẻ cắt sẵn của KhoDon chỉ chạy với ảnh đúng 1012 × 638).

Tổng khoảng 5–7 tuần; B, E, F làm song song được; C cần A; D cần C. Bản Python của mỗi tuyến chỉ tắt (dòng `rust <tuyến>` trong `cua_tuyen.txt`) khi đủ điều kiện KT-1 và thêm 2 tuần liền không việc ảnh nào chờ quá 24 giờ.


### Sau GĐ6 — Dọn cấu trúc (chưa tính giờ)

Chốt 23/11/2026: không làm lại theo Clean Architecture đủ bốn lớp (dự án một người, nghiệp vụ hẹp; DTO / mapper khắp nơi thêm mã mà ít lợi), chỉ giữ ý cốt lõi — lõi nghiệp vụ không đọc ghi, đọc ghi sau trait. Làm sau khi gỡ Python, lúc không còn phải trùng từng byte với bản Python:

1. **Gom chỗ viết lặp** mà các lượt kiểm chéo đã ghi ([bao-tri.md](bao-tri.md) mục 7, 23/11/2026) về `crates/loi`: `date.fromisoformat` (4 bản: `buoc_5`, `loi::ui_core::gio`, `don`, `xlsx::ngay`), đọc tiêu đề hai dòng (`banin/bang_tdp`, `buoc_1::doc`), `chu_cot`, `J` (`cau_hinh::json`), lọc ký tự điều khiển (`xlsx::o::sach`, `loi::ma::sach`), `co_ten_chu`, `cau_khai_dia_ban`, kiểu ô / ngày (`buoc_1::gia`, `buoc_2::o`, `xlsx::o::GiaTri`), lớp chuyển `buoc_5` ↔ `buoc_2` (`DanhDauVao` / `KqSo` ↔ `ThamSo` / `KqDanhDau`).
2. **Tách câu SQL của cửa máy chủ ra một crate kho** (repository) dùng chung: hiện mỗi tuyến trong `may_chu/src/tuyen*` tự viết câu đọc ghi bảng, đổi bảng là sửa nhiều chỗ.
3. **Giữ "lõi không đọc ghi" bằng kiểm tự động**: test / CI chặn crate lõi (`loi`, phần tính `buoc_*`, `bao_cao_ngay`) phụ thuộc `sqlx`, `tokio`, `std::fs` hay mạng.

### GĐ7 — Tùy chọn: lõi chung cho app quét (chưa tính giờ)

Dò góc và quy tắc mã / địa chỉ đang viết lặp bằng Python, Kotlin, Swift. Dùng chung qua UniFFI. Trái quy ước "không import qua lại" của `ba-nin-quet/` nên cần người dùng chốt riêng.

**Tổng GĐ0–GĐ6: khoảng 24,5–32,5 tuần** nếu làm lần lượt (22/11/2026, sau bốn thử nghiệm; trước đó 21–29); GĐ3 và GĐ4 có thể chạy chồng một phần.

