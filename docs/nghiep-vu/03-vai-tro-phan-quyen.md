# 03 — Vai trò và phân quyền

| Mục | Nội dung |
|---|---|
| Mục đích | Mô tả ai dùng hệ (chân dung người dùng) và mỗi vai được làm gì, theo địa bàn. |
| Người đọc | Quản trị viên cấp quyền; người dùng chốt yêu cầu; người viết test chấp nhận. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

Nguồn: `trung_tam/xac_thuc.py` (`kiem_quyen`, `chi_admin`, `TUYEN_CUA_THO`), `trung_tam/may_tho.py` (`kiem_quyen_llm`), `trung_tam/tiep_nhan.py` và `trung_tam/routers/don_dkdd.py` (`xoa_duoc`), `trung_tam/quan_tri.py`; bảng khai nhóm quyền của mọi tuyến trong `tests/may_chu_trung_tam/test_ma_tran_phan_quyen.py` (PR #797, **chưa gộp** lúc viết); [may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5b; [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 2d.

## 1. Mô hình quyền

- **Hai vai tài khoản** (`nguoi_dung.vai`): `admin` (giao diện gọi *quản trị viên*) và `nhan_vien` (nhân viên — mặc định khi thêm người).
- **Quyền theo địa bàn** (`quyen_dia_ban.vai`): mỗi cặp *nhân viên × địa bàn* có một trong hai mức **xem** hoặc **sửa**, hoặc không có gì. *Sửa* gồm cả *xem*.
- **Quản trị viên** làm được mọi việc ở **mọi** địa bàn, không cần cấp quyền địa bàn.
- **Máy thợ** không phải người: là thiết bị loại `tho`, có **khóa máy thợ** riêng do quản trị viên cấp; khóa này chỉ gọi được nhóm tuyến của thợ (nhận việc, báo xong, tải tệp).
- Đăng nhập bằng Google; **không tự đăng ký** — Gmail phải được quản trị viên thêm trước. Mỗi yêu cầu kiểm lại phiên, thiết bị, người, quyền: thu hồi thiết bị hay khóa người có hiệu lực ngay ở yêu cầu kế tiếp.
- Quyền kiểm theo **địa bàn của đối tượng** (dòng rà soát, hồ sơ, đơn…), không chỉ theo địa bàn ghi trên đường dẫn.

Ngoài mức xem / sửa còn ba quy tắc riêng:

| Quy tắc | Phát biểu | Nơi thực thi |
|---|---|---|
| Chỉ quản trị viên bấm chạy OCR | Bấm **▶ Chạy** khung Bước 4 (*OCR mới*, *OCR đơn ĐKĐĐ*), bật *Đối chiếu bằng model OCR* hay chọn thư mục bất kỳ ở trang Đổi tên: chỉ quản trị viên, chạy trên máy thợ của chính họ. Người khác thấy *Chạy OCR: nhờ quản trị viên*. **Ngoại lệ:** nhân viên quyền sửa bấm **Chuyển vào OCR** ở Tiếp nhận / Nhập đơn thì máy chủ tự xếp việc OCR (gọi 9router) cho máy thợ — không qua kiểm quản trị viên, không nhắm máy thợ riêng ai ([06](06-quy-tac-nghiep-vu.md) BR-07). | `trung_tam/may_tho.py` `kiem_quyen_llm`; `trung_tam/routers/viec.py`; việc tự xếp: `trung_tam/tiep_nhan.py` `xep_viec_ocr` |
| Cùng địa bàn sửa của nhau, không xóa của nhau | Người có quyền sửa địa bàn xem / sửa hồ sơ tiếp nhận và đơn của người khác cùng địa bàn; **Hủy hồ sơ**, **Thu hồi**, **Dọn ảnh cũ…**, **Hủy đơn**, đóng đơn đang mở, gỡ kết quả OCR của đơn đã chuyển của người khác: chỉ người tạo và quản trị viên (24/11/2026). | `trung_tam/tiep_nhan.py` `xoa_duoc`; `trung_tam/routers/don_dkdd.py` `xoa_duoc`; `trung_tam/routers/don_mo.py` |
| Không khóa quản trị viên cuối cùng | Lệnh dòng lệnh không khóa được quản trị viên cuối cùng còn mở; trên trang **Quản trị**, quản trị viên không tự khóa / tự bỏ vai của mình. | `trung_tam/quan_tri.py` `khoa_nguoi` (dòng lệnh); `trung_tam/routers/quan_tri_nguoi.py` `sua` (web); [may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5b |

## 2. Chân dung người dùng (persona)

| Mã | Persona | Tài khoản | Việc chính | Trang hay dùng | Nhu cầu / nỗi lo |
|---|---|---|---|---|---|
| PS-1 | **Người vận hành** — cán bộ tổ công tác ngồi tiếp dân | Nhân viên, quyền **sửa** địa bàn | Nhập đơn ĐKĐĐ, chụp CCCD / chữ ký, tiếp nhận hồ sơ điện thoại, sửa mã, chuyển vào OCR | **Nhập đơn đăng ký**, **Tiếp nhận hồ sơ** | Nhập nhanh, in ngay, không gõ lại; không mất đơn đang gõ dở |
| PS-2 | **Người rà soát** | Nhân viên, quyền **sửa** | Đối chiếu dòng OCR với ảnh, sửa ô, đặt *Đã kiểm* / *Loại bỏ*; nhận phần chia; xuất Bước 5 | **Rà soát OCR** | Thấy ngay dòng cần nhìn (màu hàng); không đè việc người khác |
| PS-3 | **Người đi thực địa / quy chủ** | Nhân viên, quyền **sửa** | Xem tờ bản đồ, ghi chủ sử dụng xác minh, cập nhật sổ theo dõi | **Bản đồ**, **Sổ theo dõi** | Xem được cả khi mất mạng (app Bá Nin); tìm thửa theo tên |
| PS-4 | **Quản trị viên** | `admin` | Thêm người, cấp quyền; khai thôn, tờ, mã xã, quy đổi tờ; đọc bản đồ `.dgn`; chạy Bước 4; bật máy thợ; xem nhật ký; đẩy dữ liệu | **Quản trị**, **Chạy bước OCR**, **Chạy bước Excel** | Một người lo nhiều địa bàn; cần biết ai sửa gì |
| PS-5 | **Người theo dõi / lãnh đạo** | Nhân viên quyền **xem**, hoặc không có tài khoản (Google Sheet được chia sẻ) | Xem tiến độ, báo cáo ngày, sổ theo thôn; tải file | **Tiến độ**, Google Sheet | Số liệu lũy kế, đúng theo thôn |
| PS-6 | **Máy thợ** | Thiết bị `tho` + khóa máy thợ | Nhận việc OCR, đọc mã đổi tên, đọc bản đồ; báo xong / lỗi | — (chạy nền) | Phải bật thì việc mới chạy |
| PS-7 | **Người dân (chủ sử dụng)** | Không có | Ký đơn, đưa thẻ để chụp, nhận Thông báo kết quả | — | — |
| PS-8 | **Người bảo trì** | Quản trị viên + quyền vào máy chủ | Đưa bản mới lên, chạy lệnh, sao lưu | Dòng lệnh | — |

Điện thoại của người vận hành (app **Bá Nin Quét**, hay camera điện thoại quét mã ở trang Nhập đơn) **không** là vai riêng: nó đăng nhập bằng mã ghép một lần và dùng **tài khoản của người tạo mã**.

## 3. Ma trận vai trò × chức năng

Ký hiệu: **X** xem / tải · **S** sửa / chạy · **—** không được · **QT** chỉ quản trị viên · **S\*** được sửa, riêng việc xóa / hủy chỉ người tạo và quản trị viên · **T** khóa máy thợ (và quản trị viên).
Cột *Quản trị viên* luôn được mọi việc (trừ khi ghi khác). Người chưa đăng nhập không làm được việc nào trong bảng (xem đoạn dưới bảng).

| Nhóm | Chức năng (trên giao diện) | Nhân viên — xem | Nhân viên — sửa | Quản trị viên | Máy thợ |
|---|---|---|---|---|---|
| Chung | Đăng nhập Google, đăng xuất, Hỏi đáp | X | X | X | — |
| Chung | Danh sách địa bàn ở **Địa bàn làm việc** | chỉ địa bàn được cấp | chỉ địa bàn được cấp | mọi địa bàn | — |
| Tiến độ | Xem **Tiến độ**, tab *Báo cáo ngày*, **⬇ Tải file báo cáo**, **Mở trên Google Sheets** | X | X | X | — |
| Tiến độ | **▶ Cập nhật hôm nay**, **💾 Lưu số nhập tay**, **Lưu kỳ**, **Chia sẻ** báo cáo ngày | — | S | S | — |
| Excel | Xem kết quả Bước 1, mở danh sách phân loại | X | X | X | — |
| Excel | **Tải Excel TDP lên**, **▶ Chạy** ở khung *Bước 1 — Gộp, lọc, phân loại* (cả *Tách theo thôn*, *Tách theo thôn cũ*), khai danh sách đã làm (Biểu 1) | — | S | S | — |
| Sổ theo dõi | Xem sổ, nút biểu tượng *Mở sổ theo thôn trên Google Sheets* | X | X | X | — |
| Sổ theo dõi | Sửa ô, **Lưu vào sổ theo dõi**, **Chia sẻ** Google Sheet | — | S | S | — |
| Bản đồ | Xem tờ, thẻ thửa, *Cần quy chủ*, tìm theo tên | X | X | X | — |
| Bản đồ | Tab **Quy chủ** của thẻ thửa (tự lưu) | — | S | S | — |
| Bản đồ | **Quản trị** → *Bộ bản đồ*: thêm bộ, tải `.dgn`, đọc bản đồ | — | — | QT | T (làm việc đọc) |
| Tiếp nhận | Xem hồ sơ, ảnh trang, *Khoanh vùng mã* (máy đọc lại trong vùng) | X | X | X | — |
| Tiếp nhận | **Ghép điện thoại** (tạo mã QR) | X | X | X | — |
| Tiếp nhận | Sửa mã, thôn, trang (xoay, nắn, đổi nhóm, thay, thêm, xóa trang), **Chuyển vào OCR** (máy chủ tự xếp việc OCR) | — | S | S | — |
| Tiếp nhận | **Hủy hồ sơ**, **Thu hồi**, **Dọn ảnh cũ…** | — | S\* | S | — |
| Tiếp nhận | Chế độ tripod (bật, **Chụp GCN** / **Chụp GT**) | — | S | S | — |
| Nhập đơn | Bản xem trước, **In đơn**, **Xuất Word (.docx)**, **Xuất PDF**, in phiếu kê thửa trắng, **In cả ngày** | X | X | X | — |
| Nhập đơn | **Lưu lên máy chủ**, **Lưu vào hồ sơ**, **Ký bù**, **Bổ sung CCCD**, **Đọc phiếu**, **Chuyển vào OCR**, **Đối chiếu chủ** | — | S | S | — |
| Nhập đơn | **Hủy đơn**; gỡ kết quả OCR của đơn đã chuyển của người khác | — | S\* | S | — |
| OCR | Xem số hồ sơ, tình trạng OCR, bảng việc, **Nhật ký** việc | X | X | X | — |
| OCR | **Đưa thư mục hồ sơ lên**, **Chọn file ZIP**, *Chỉ tạo lại bảng rà soát*, hủy việc | — | S | S | — |
| OCR | **▶ Chạy** ở khung *Bước 4 — OCR hồ sơ quét*, chế độ *OCR mới* / *OCR đơn ĐKĐĐ* (gọi 9router) | — | — | QT | T (làm việc OCR) |
| Rà soát | Xem phiên, dòng, ảnh, lịch sử ô đã sửa, *Chia / Gộp* (xem) | X | X | X | — |
| Rà soát | Sửa dòng, thêm dòng chép, xóa dòng, khôi phục | — | S | S | — |
| Rà soát | **Chia thành các phần**, **Tải ZIP**, **Chọn bảng trả về**, **Ghi vào bảng chính** | — | S | S | — |
| Bước 5 | **Xuất báo cáo** (cả báo cáo gom *(cả xã)*) | — | S | S | — |
| Bước 5 | Tải báo cáo, Thông báo kết quả, gói **Hồ sơ** (ZIP) | X | X | X | — |
| Bước 5 | **Đánh dấu đã bàn giao**, **Bỏ đánh dấu**, **Sửa** | — | S | S | — |
| Đổi tên | Đọc mã, đổi tên trên thư mục máy thợ đã khai | — | S | S | T (làm việc) |
| Đổi tên | *Đối chiếu bằng model OCR*, thư mục bất kỳ trên máy | — | — | QT | — |
| Quản trị | Tỉnh, xã / phường (mã xã), thôn / TDP, tờ bản đồ, quy đổi tờ | — | — (xem mục 5) | QT | — |
| Quản trị | Người dùng, quyền địa bàn, thiết bị (thu hồi), máy thợ (cấp khóa) | — | — | QT | — |
| Quản trị | **Nhật ký** (xem, lọc, **Xuất Excel**) | — | — | QT | — |
| Đẩy dữ liệu | Lệnh `day_len` từ máy quản trị (`/api/v1/nhap/*`) | — | — | QT | T (một số tuyến) |

Không cần đăng nhập (có chủ đích): trang đầu `https://banin.id.vn`, kiểm máy chủ sống, tải bộ cài app, hai cửa đăng nhập, tải ZIP bằng vé (vé 256 bit cấp cho người có quyền, quyền kiểm lại mỗi lần dùng), bản dựng tĩnh của bản web ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 8).

## 4. Quyền theo địa bàn — cách kiểm

| Người gọi | Kết quả |
|---|---|
| Chưa đăng nhập / phiên đã thu hồi | 401 ở mọi tuyến cần đăng nhập |
| Khóa máy thợ gọi tuyến ngoài nhóm thợ | 403 |
| Nhân viên (kể cả quyền sửa mọi địa bàn) gọi tuyến quản trị / tuyến thợ | 403 |
| Có quyền ở địa bàn A, gọi đối tượng của địa bàn B | 403 (hoặc 404 / 409 tùy tuyến), dữ liệu B không đổi một dòng |
| Chỉ có quyền **xem** ở B, gọi tuyến sửa | 403, dữ liệu không đổi |
| Có quyền ở A, đưa địa bàn A lên đường dẫn kèm id đối tượng của B trong thân / query | Không lộ, không đổi dữ liệu B |
| Người khác gọi lệnh chụp tripod không phải của điện thoại mình | 409 (coi như lệnh đã hết) |

Các ca trên là đúng những gì test ma trận (PR #797) gọi thử. Luồng sự kiện, danh sách địa bàn, tiến độ tổng quan **tự lọc** theo địa bàn người gọi có quyền (`trung_tam/dong_bo.py` `doc_su_kien`, `trung_tam/routers/tien_do.py`, `trung_tam/routers/dia_ban.py`).

## 5. Khác biệt giữa giao diện và API cần lưu ý

- Thêm / sửa / bỏ thôn: trang **Quản trị** chỉ quản trị viên thấy, nhưng API `POST /api/v1/dia-ban/{id}/thon`, `PATCH /api/v1/thon/{id}`, `DELETE /api/v1/thon/{id}` cho người có quyền **sửa** địa bàn (nhóm S trong test ma trận).
- **Ghép điện thoại** chỉ cần quyền **xem**; các việc điện thoại làm sau đó (gửi ảnh, gửi chữ ký) vẫn kiểm quyền sửa của tài khoản. Ảnh của lệnh chụp tripod (`POST /api/v1/tripod/lenh/{id}/anh`) kiểm trước hết điện thoại gửi có đúng là thiết bị giữ lệnh (sai → 409, coi như lệnh đã hết), rồi mới kiểm quyền sửa ở địa bàn của hồ sơ / đơn đích ghi trong lệnh.
- Bản xem trước, Word, PDF của đơn và phiếu kê thửa trắng chỉ cần quyền xem (không ghi dữ liệu).

## Cần người dùng xác nhận

1. Có cần vai **người rà soát** riêng (chỉ sửa dòng rà soát, không nhập đơn / tiếp nhận) không — hiện chỉ có hai mức xem / sửa cho mọi chức năng của địa bàn.
2. Có cần vai **lãnh đạo** riêng không, hay quyền xem + Google Sheet được chia sẻ là đủ.
3. Người có quyền sửa địa bàn được thêm / sửa / bỏ thôn qua API (mục 5) — đúng ý hay phải chỉ quản trị viên như trên giao diện.
4. **Ghép điện thoại** với quyền xem — có muốn đòi quyền sửa không.
5. Quyền **xuất Bước 5** và **đánh dấu bàn giao** đang cho mọi người có quyền sửa — có cần giới hạn cho một số người không.
6. Ma trận mục 3 rút từ test ma trận của PR #797 (chưa gộp). Khi PR đó gộp hay đổi bảng khai, ma trận này cần đối chiếu lại.
7. Persona PS-1…PS-8 do người viết suy từ hướng dẫn sử dụng; số người thực tế mỗi vai, máy dùng (máy tính bảng?) chưa có số liệu.
