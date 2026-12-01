# 06 — Quy tắc nghiệp vụ

| Mục | Nội dung |
|---|---|
| Mục đích | Liệt kê các quy tắc nghiệp vụ hệ đang thực thi: phát biểu, lý do, nơi thực thi trong mã, test kiểm. |
| Người đọc | Người dùng chốt quy tắc, người rà soát, người sửa mã, người viết test chấp nhận. |
| Phiên bản / ngày | 0.1 — 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |

Cách đọc: mỗi quy tắc có mã **BR-xx** (không đổi số khi thêm quy tắc mới — thêm ở cuối). *Nơi thực thi* ghi file và hàm Python; nhiều quy tắc có bản Rust song song đang tắt, không ghi ở đây. *Test kiểm* ghi file test (và tên ca khi đã đối chiếu). Ngày trong ngoặc là ngày người dùng chốt theo tài liệu kỹ thuật.

## Tóm tắt

| Mã | Quy tắc | Nhóm |
|---|---|---|
| BR-01 | Khóa chính hồ sơ GCN là mã GCN (số phát hành) | Hồ sơ |
| BR-02 | Hồ sơ đã có trong Biểu 1 (đã làm) không OCR, không xuất lại | Hồ sơ |
| BR-03 | Gộp nguồn Bước 1: file mới thắng; loại thửa đã thu hồi và đã xử lý | Excel |
| BR-04 | Phân loại thửa ở Bước 1 theo mã đất chính và chủ | Excel |
| BR-05 | Thửa về thôn theo tờ bản đồ; tờ chung tính cho mọi thôn | Excel, báo cáo |
| BR-06 | Đơn vị OCR là thôn; mỗi lần chỉ OCR hồ sơ mới | OCR |
| BR-07 | Chỉ quản trị viên bấm chạy OCR Bước 4; hồ sơ Chuyển vào OCR thì máy chủ tự xếp | OCR, quyền |
| BR-08 | Dòng đạt chuẩn = *Đã kiểm* và đủ C, D, I, J | Báo cáo |
| BR-09 | O / P / Q ghi theo thẻ GT của người khác khi GCN không chuyển quyền | OCR, rà soát |
| BR-10 | GCN đã chuyển quyền: người nhận vào H–N, O / P / Q / R để trống | OCR, rà soát |
| BR-11 | Địa chỉ thửa giữ như GCN; địa chỉ người sử dụng 2 cấp; tờ BĐĐC quy đổi từ tờ GCN | Rà soát |
| BR-12 | Người đã chết: ô I ghi "Chết" | Rà soát |
| BR-13 | Chia / gộp phiên rà soát: ô một bên sửa tự gộp, hai bên sửa khác phải chọn | Rà soát |
| BR-14 | Quyền xem / sửa theo địa bàn của đối tượng | Quyền |
| BR-15 | Cùng địa bàn sửa của nhau, không xóa của nhau | Quyền |
| BR-16 | Chữ bắt đầu bằng "=" ghi nguyên văn trong Excel / Sheet | Dữ liệu |
| BR-17 | Không xóa, không ghi đè; dọn bản cũ bằng lệnh tay | Dữ liệu |
| BR-18 | Mã hồ sơ đơn ĐKĐĐ = `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` | Đơn |
| BR-19 | Một mã một đơn; mã đã OCR không lưu thành đơn mới | Đơn |
| BR-20 | Lưu đơn tự điền *Thông tin chủ* còn trống | Đơn, quy chủ |
| BR-21 | Quy chủ ghi phủ theo cột; sửa trùng cùng ô thì không ghi | Bản đồ |
| BR-22 | Lần xuất sau chỉ hồ sơ chưa bàn giao | Báo cáo |
| BR-23 | Báo cáo ngày: hồ sơ tính cho thôn của phiên OCR | Báo cáo ngày |
| BR-24 | Nhật ký chỉ thêm; mọi lần ghi có nhật ký | Kiểm soát |
| BR-25 | Không tự đăng ký; khóa người / thu hồi thiết bị có hiệu lực ngay | Quyền |
| BR-26 | Sổ theo dõi: cột nguồn không sửa; chạy lại giữ phần đã nhập; Bước 5 chỉ điền ô trống | Sổ |

---

## Hồ sơ

### BR-01 — Khóa chính hồ sơ GCN là mã GCN

- **Phát biểu:** Một hồ sơ GCN được nhận diện bằng **mã GCN** (số phát hành trên bìa). So khớp mã giữa nguồn, các phiên, danh sách đã làm theo một khóa chuẩn: chữ dạng NFC, gộp khoảng trắng, **không phân biệt hoa thường**. Tờ / thửa không phải khóa hồ sơ — trùng tờ / thửa dưới mã khác chỉ cảnh báo.
- **Lý do:** Một người có thể có nhiều GCN; số tờ trên GCN cũ thường là tờ của xã cũ, trùng số với tờ của thôn khác (chốt 07/11/2026 cho Biểu 1).
- **Nơi thực thi:** `scripts/config.py` `khoa_ma_ho_so`; `scripts/da_lam.py` `khoa_ma`, `khoa_to_thua`.
- **Test kiểm:** `tests/test_da_lam.py`.

### BR-02 — Hồ sơ đã làm (Biểu 1) không làm lại

- **Phát biểu:** Địa bàn đã khai danh sách hồ sơ đã làm thì hồ sơ có mã GCN trong danh sách: Bước 4 **không OCR** (kể cả *Ép chạy lại*; muốn OCR thì tích *Kể cả hồ sơ đã làm (Biểu 1)*); Bước 5 **không xuất**, không đánh dấu sổ, ghi lý do ở `DoiChieu`. Danh sách khai mà không đọc được thì chỉ cảnh báo, **không** bỏ qua hồ sơ nào.
- **Lý do:** Tránh nộp trùng hồ sơ đã nộp trước đây.
- **Nơi thực thi:** `scripts/da_lam.py`; `scripts/4_ocr_processor.py`; `scripts/5_export_ocr_report.py` `_loc_da_lam`.
- **Test kiểm:** `tests/test_da_lam.py`.

## Luồng Excel

### BR-03 — Gộp nguồn Bước 1

- **Phát biểu:** Thửa trùng giữa file TDP mới (`--moi`) và file cũ (`--cu`) lấy theo **file mới**. Thửa có cột thu hồi = 1 bị loại. Thửa đã có trong *tổng hợp đã xử lý* (so theo tờ / thửa bản đồ địa chính) bị loại.
- **Lý do:** File mới là số liệu mới nhất của tổ; thửa đã thu hồi hay đã làm không còn phải làm.
- **Nơi thực thi:** `scripts/1_process_land_data.py` `is_thu_hoi`, `read_processed_keys`, `main`.
- **Test kiểm:** `tests/test_stage1.py` (`test_pipeline_counts`, `test_only_moi_without_cu_and_processed`).

### BR-04 — Phân loại thửa ở Bước 1

- **Phát biểu:** Nhóm đất lấy theo **mã loại đất chính** (phần đầu của mã ghép, ví dụ `ODT+CLN` → `ODT`): *Đất ở*, *Đất nông nghiệp*, *Đất khác*. "Có chủ" xét theo cột **Tên chủ** (tổ ghi) trước, trống thì theo **Thông tin chủ** (BĐĐC). Thửa có chủ chứa từ khóa UBND tách sheet *Đất UBND*; không suy UBND từ mã đất. Thửa thiếu khóa tờ / thửa hoặc mã đất ghép vào *Cần rà soát*.
- **Lý do:** Tổ ghi tên chủ mới hơn bản đồ (chốt 22/10/2026).
- **Nơi thực thi:** `scripts/1_process_land_data.py` `primary_land_code`, `get_land_category`, `owner_value`, `is_ubnd`.
- **Test kiểm:** `tests/test_stage1.py` (`test_land_category_no_ubnd_from_code`, `test_ten_chu_column_priority`).

### BR-05 — Thửa về thôn theo tờ bản đồ

- **Phát biểu:** Thửa thuộc thôn khi **tờ 2 cấp** của thửa nằm trong cột *Tờ bản đồ* của thôn (khai ở **Quản trị**). Tờ khai cho nhiều thôn là **tờ chung**: thửa tính cho **mọi** thôn có tờ đó, cột *Tờ chung với* ghi thôn kia — nên **không cộng** các thôn ra tổng cả xã. Tờ chưa gán thôn nào → file / nhóm *Chưa gán thôn*. Thôn cũ tách về nhiều thôn mới: thửa nằm trong file của mọi thôn mới có khai thôn cũ đó.
- **Lý do:** Xã chỉ có một danh sách phân loại cho cả xã mà cần giao từng thôn; ranh thôn không trùng ranh tờ.
- **Nơi thực thi:** `scripts/1_process_land_data.py` `tach_theo_thon`; `scripts/bao_cao_ngay.py` (Tổng phải làm).
- **Test kiểm:** `tests/test_tach_theo_thon.py` (`test_tach_theo_thon_to_chung_chua_gan_va_thon_cu`, `test_thon_cu_tach_vao_moi_thon_moi_co_khai`); `tests/test_bao_cao_ngay.py`.

## OCR và rà soát

### BR-06 — Đơn vị OCR là thôn; chỉ OCR hồ sơ mới

- **Phát biểu:** Mỗi thôn / TDP có một thư mục hồ sơ và một phiên lâu dài `ocr_<thôn>` (GCN) / `ddk_<thôn>` (đơn ĐKĐĐ). Mỗi lần OCR chỉ làm hồ sơ **chưa có kết quả ở bất kỳ phiên nào của địa bàn** (so theo mã, BR-01); hồ sơ *chưa OCR xong* (còn trang lỗi) thì lần sau OCR lại cả hồ sơ, dòng cũ chưa ai rà soát đặt *Loại bỏ*. *(cả xã)* chỉ để xuất báo cáo gom.
- **Lý do:** Tải thêm hồ sơ nhiều lần mà không OCR lại (tốn tiền, đè việc rà soát).
- **Nơi thực thi:** `scripts/config.py` `don_vi_ocr`, `ho_so_da_ocr`; `scripts/4_ocr_processor.py`.
- **Test kiểm:** `tests/test_ocr_theo_don_vi.py`.

### BR-07 — Chỉ quản trị viên bấm chạy OCR Bước 4; hồ sơ Chuyển vào OCR thì máy chủ tự xếp

- **Phát biểu:** Ở trang **Chạy bước OCR**, chỉ quản trị viên bấm **▶ Chạy** của khung *Bước 4 — OCR hồ sơ quét* ở chế độ *OCR mới* / *OCR đơn ĐKĐĐ*; việc chạy trên máy thợ của chính họ. Ở trang Đổi tên, chỉ quản trị viên bật *Đối chiếu bằng model OCR* hay chọn thư mục bất kỳ trên máy. Người khác thấy *Chạy OCR: nhờ quản trị viên*, vẫn đưa hồ sơ lên, rà soát, *Chỉ tạo lại bảng rà soát* được. **Ngoại lệ:** nhân viên có quyền sửa bấm **Chuyển vào OCR** ở **Tiếp nhận hồ sơ** hay **Nhập đơn đăng ký** thì máy chủ **tự xếp** một việc OCR mỗi thôn (gộp vào việc còn chờ của thôn đó nếu có) — không qua bước kiểm quản trị viên, và việc không nhắm máy thợ của ai: máy thợ nào nhận việc OCR cũng lấy được.
- **Lý do:** Ảnh hồ sơ đi ra nhà cung cấp model và tốn hạn mức tài khoản (chốt 18/11/2026).
- **Nơi thực thi:** `trung_tam/may_tho.py` `kiem_quyen_llm` (gọi ở `xep_ocr` — nút **▶ Chạy** Bước 4 — và ở `trung_tam/routers/viec.py` `tao_viec`); việc tự xếp: `trung_tam/tiep_nhan.py` `xep_viec_ocr` (gọi từ `chuyen` của Tiếp nhận và từ `trung_tam/routers/don_dkdd.py` khi chuyển đơn).
- **Test kiểm:** `tests/may_chu_trung_tam/test_may_tho.py`, `tests/may_chu_trung_tam/test_may_tho_doi_ten.py`.

### BR-08 — Dòng đạt chuẩn

- **Phát biểu:** Dòng vào BIEU 01 khi **đã đặt *Đã kiểm* và đủ C, D, I, J** (số phát hành, ngày cấp GCN, số định danh, ngày sinh). Chế độ mặc định *Chỉ xuất khi mọi dòng đạt chuẩn*: còn dòng chưa đạt thì Bước 5 **dừng**. Chế độ *Tách*: dòng chưa đạt sang sheet `Chưa đạt chuẩn` kèm lý do. Dòng cuối phải là *BÁO CÁO ĐẠT KIỂM CÔNG THỨC*; *CHƯA ĐẠT* thì không bàn giao.
- **Lý do:** Máy chỉ hỗ trợ đọc; báo cáo chỉ gồm dòng người đã đối chiếu.
- **Nơi thực thi:** `scripts/5_export_ocr_report.py` `merge_review`, `tach_dat_chuan`.
- **Test kiểm:** `tests/test_ocr_modules.py` (`test_write_report_tach_chua_dat`); `tests/test_review_roundtrip.py`.

### BR-09 — O / P / Q theo thẻ GT của người khác

- **Phát biểu:** GCN **không** có chuyển quyền, mà **không thẻ GT nào khớp chủ** trên GCN (theo tên, số giấy tờ, tên gần giống): H–N vẫn theo GCN; **O** họ tên trên thẻ, **P** số định danh trên thẻ, **Q** nơi thường trú trên thẻ đổi sang 2 cấp (không đổi được thì giữ nguyên văn, ô tô vàng); R trống. Nhiều chủ / nhiều thẻ ghép theo thứ tự. Có thẻ khớp một chủ, hay chuyển một phần thửa → O / P / Q trống. Tên GCN đọc cụt → không coi thẻ là người khác.
- **Lý do:** Người đang sử dụng đất không phải chủ trên GCN (chốt 14/11/2026).
- **Nơi thực thi:** `scripts/ocr/validate.py` `_ghep_gt`, `_ten_cut`; `scripts/ocr/dia_chi.py` `hai_cap`.
- **Test kiểm:** `tests/test_cachnhap.py` (`test_gt_nguoi_khac_khong_chuyen_quyen_o_p_q_theo_the`, `test_gt_nguoi_khac_khi_co_the_khop_hoac_chuyen_quyen_o_p_q_trong`, `test_gt_nguoi_khac_q_khong_doi_duoc_2_cap_giu_nhu_the`, `test_ten_gcn_doc_cut_khong_coi_the_la_nguoi_khac`).

### BR-10 — GCN đã chuyển quyền

- **Phát biểu:** Trang *Những thay đổi* có chuyển nhượng / tặng cho / thừa kế / phân chia… thì **người nhận ở câu cuối** là chủ sử dụng hiện tại: ghi vào H–N; O / P / Q / R **để trống**; chủ cũ không lập dòng. Dòng tô xanh để người rà soát đối chiếu.
- **Lý do:** Người dùng chốt 10/11/2026 (trước đó người nhận ghi ở O / P / Q / R).
- **Nơi thực thi:** `scripts/ocr/validate.py`.
- **Test kiểm:** `tests/test_cachnhap.py` (`test_chuyen_quyen_nguoi_nhan_vao_h_den_l_o_den_r_trong`).

### BR-11 — Địa chỉ và tờ bản đồ địa chính

- **Phát biểu:** Cột X (địa chỉ thửa) giữ **nguyên như GCN**. Cột Q (địa chỉ người sử dụng) ghi **2 cấp** (`Thôn …, Xã …, Tỉnh …`). Cột W = U (thửa); cột V (tờ BĐĐC) quy đổi từ T theo bảng của địa bàn, xã cũ lấy từ địa chỉ thửa trên GCN; T trống thì V trống. Giá trị người kiểm sửa tay được giữ; Bước 5 chỉ tính lại ô trống.
- **Lý do:** Quy định nhập 05/11/2026; sổ theo dõi và bản đồ dùng tờ hiện hành.
- **Nơi thực thi:** `scripts/config.py` `quy_doi_to`; `scripts/ocr/dia_chi.py` `hai_cap`.
- **Test kiểm:** `tests/test_cachnhap.py` (`test_v_quy_doi_to_cam_ly_w_bang_u`); `tests/test_ocr_modules.py` (`test_to_thua_bddc_theo_dia_ban`).

### BR-12 — Người đã chết

- **Phát biểu:** Người đã chết thì ô I ghi **Chết** (trang Rà soát OCR: chọn **Chết** ở ô đó; máy không bao giờ tự ghi). Báo cáo ghi "Chết", dòng không tính thiếu I; BC / BD / BE trống như mọi dòng có I không phải CCCD 12 số (BC, BD là công thức của mẫu; BE = 2 chỉ khi I là CCCD 12 số).
- **Lý do:** Người chết không có CCCD nhưng dòng vẫn phải vào báo cáo.
- **Nơi thực thi:** hằng `scripts/ocr/validate.py` `I_CHET`; ô chọn ở `ui/core/ra_soat.py` (`LUA_CHON_CO_DINH`).
- **Test kiểm:** `tests/test_ocr_modules.py` (`test_write_report_i_chet`).

### BR-13 — Chia / gộp phiên rà soát

- **Phát biểu:** Chia: máy chia đều hồ sơ theo thứ tự bảng, mỗi phần một khúc liền, cân theo số dòng; mặc định chỉ giao hồ sơ còn dòng *Chưa kiểm*. Gộp: ô chỉ một bên sửa → *Tự gộp*; hai bên sửa khác nhau → *Xung đột*, người dùng **phải chọn** giá trị; dòng thêm / dòng xóa chọn từng dòng. Gộp lại một bảng đã gộp không nhân đôi dòng. Bản trên máy chủ trung tâm: lúc ghi kiểm **từng ô** — ô vừa bị người khác sửa sau lúc so thì giữ của người đó và báo lại, dòng đề xuất xóa mà vừa bị sửa thì không xóa; **không sao lưu file**, thay vào đó mỗi dòng đổi có **nhật ký trước / sau** như một lần lưu thường. Bản trên máy (`ui/core/chia_gop_ra_soat.py`): bảng chính sao lưu file trước khi ghi, mỗi lần gộp có nhật ký gộp.
- **Lý do:** Nhiều người rà soát song song một phiên mà không mất việc của nhau (13/11/2026).
- **Nơi thực thi:** `ui/core/chia_gop_ra_soat.py`; `trung_tam/chia_gop.py`, `trung_tam/routers/ra_soat_chia_gop.py`.
- **Test kiểm:** `tests/test_chia_gop_ra_soat.py` (`test_mot_ben_sua_tu_gop_ca_hai_nguoi`, `test_chon_ben_khi_xung_dot`, `test_danh_dau_da_gop_va_nhat_ky`…); `tests/may_chu_trung_tam/test_chia_gop.py`.

## Quyền và kiểm soát

### BR-14 — Quyền xem / sửa theo địa bàn

- **Phát biểu:** Nhân viên chỉ thấy và làm ở địa bàn được cấp, mức **xem** hoặc **sửa**; quản trị viên được mọi địa bàn. Quyền kiểm theo **địa bàn của đối tượng** (dòng, hồ sơ, đơn), kể cả khi id nằm trong thân yêu cầu. Danh sách địa bàn, sự kiện, tiến độ tổng quan tự lọc theo quyền.
- **Lý do:** Dữ liệu cá nhân của địa bàn này không lộ sang người của địa bàn khác.
- **Nơi thực thi:** `trung_tam/xac_thuc.py` `kiem_quyen`, `chi_admin`; `trung_tam/dong_bo.py` `doc_su_kien`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_ma_tran_phan_quyen.py` (PR #797, **chưa gộp**); các ca 403 rải trong `tests/may_chu_trung_tam/` (ví dụ `test_ban_do.py`, `test_bao_cao.py`, `test_chia_gop.py`).

### BR-15 — Cùng địa bàn sửa của nhau, không xóa của nhau

- **Phát biểu:** Người có quyền sửa địa bàn mở, sửa, ký bù, bổ sung CCCD, in, chuyển được hồ sơ / đơn người khác lưu. **Hủy hồ sơ**, **Thu hồi**, **Dọn ảnh cũ…**, **Hủy đơn**, đóng đơn đang mở, và việc gỡ kết quả OCR của đơn đã chuyển: chỉ **người tạo** và **quản trị viên**. Không xóa hẳn: dòng báo cáo đặt *Loại bỏ*.
- **Lý do:** Chốt 24/11/2026.
- **Nơi thực thi:** `trung_tam/tiep_nhan.py` `xoa_duoc`, `kiem_xoa`; `trung_tam/routers/don_dkdd.py` `xoa_duoc`; `trung_tam/routers/don_mo.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_tiep_nhan.py` (`test_cung_dia_ban_xem_sua_ho_so_cua_nhau_khong_xoa`, `test_don_cung_dia_ban_xem_sua_cua_nhau_khong_xoa`, `test_don_huy_va_quyen`).

### BR-24 — Nhật ký chỉ thêm

- **Phát biểu:** Mọi tuyến ghi (POST / PUT / PATCH / DELETE) ghi một dòng nhật ký (ai, thiết bị, địa bàn, nguồn, trước / sau), hoặc nằm trong danh sách miễn kèm lý do. Đăng nhập hỏng và lượt tải file tổng hợp có dữ liệu cá nhân cũng ghi. Bảng nhật ký **chỉ thêm**: CSDL từ chối sửa / xóa. Chỉ quản trị viên xem và xuất.
- **Lý do:** Biết ai sửa gì; dấu vết khi lộ dữ liệu (23/11/2026).
- **Nơi thực thi:** `trung_tam/nhat_ky.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_nhat_ky_du.py`, `tests/may_chu_trung_tam/test_nhat_ky_trang.py`.

### BR-25 — Không tự đăng ký; khóa có hiệu lực ngay

- **Phát biểu:** Gmail phải có sẵn trong danh sách người dùng và chưa khóa. Mỗi yêu cầu kiểm lại phiên, thiết bị, người: thu hồi thiết bị hay khóa người bị từ chối **ngay ở yêu cầu kế tiếp**. Lệnh dòng lệnh không khóa được quản trị viên cuối cùng còn mở; trên trang **Quản trị**, quản trị viên không tự khóa / tự bỏ vai quản trị của chính mình. Một mạng đăng nhập quá 10 lần / phút bị chặn tạm.
- **Lý do:** Chỉ người được giao việc mới vào được dữ liệu.
- **Nơi thực thi:** `trung_tam/xac_thuc.py`; `trung_tam/quan_tri.py` `khoa_nguoi` (dòng lệnh: chặn khóa quản trị viên cuối cùng); `trung_tam/routers/quan_tri_nguoi.py` `sua` (web: chặn tự khóa / tự bỏ vai); `trung_tam/bao_mat.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/may_chu_trung_tam/test_bao_mat.py` (`test_dang_nhap_qua_10_lan_mot_phut_thi_429`), `tests/may_chu_trung_tam/test_ban_tho_kc.py`.

## Dữ liệu

### BR-16 — Chữ bắt đầu bằng "=" ghi nguyên văn

- **Phát biểu:** Ô nhận chữ tự do (họ tên, địa chỉ, ghi chú, mã hồ sơ…) luôn ghi là **ô kiểu chữ**: chữ bắt đầu bằng `=` không thành công thức, đọc lại đúng từng ký tự, không thêm dấu nháy. Công thức cố ý của mẫu (cột công thức BIEU 01, cột *Kiểm tra* của sổ, dòng tổng báo cáo ngày) đi đường riêng.
- **Lý do:** Chặn "tiêm công thức" khi người nhận mở file; tránh ô công thức không có giá trị bị đọc lại thành ô trống (28/11/2026).
- **Nơi thực thi:** `scripts/excel_io.py` `chu_thuan`, `dat_chu`, `dong_chu`, `sheet_chu`; `trung_tam/so_theo_doi_sheet.py`.
- **Test kiểm:** `tests/test_excel_chu_thuan.py` (`test_ham_ghi_chu_nguyen_van`, `test_bang_ra_soat_giu_nguyen_van`, `test_bao_cao_5_o_chu_nguyen_van`…).
- **Giới hạn:** File ghi trước 28/11/2026 không được sửa lại.

### BR-17 — Không xóa, không ghi đè

- **Phát biểu:** Chương trình không xóa, không ghi đè kết quả: bản cũ dời vào `_cu_<giờ>/`, `_xoa/`, `tiep_nhan/_thu_hoi/`. Bản sao lưu tự chép trước khi ghi sổ / bảng rà soát giữ 30 bản mới nhất + mỗi ngày một bản cho 14 ngày. Bản cũ quá **90 ngày** chỉ xóa khi người chạy lệnh dọn có xác nhận.
- **Lý do:** Hồ sơ đất đai không được mất; hạn 90 ngày là mặc định dự án (chốt 12/11/2026).
- **Nơi thực thi:** `scripts/don_cu.py` (bản Rust `banin don-cu`, mặc định tắt); `scripts/config.py` `don_sao_luu`; `ui/core/go_phien.py`.
- **Test kiểm:** `tests/test_don_cu.py`; hai bản Python / Rust: `tests/test_cong_cu_don_rust.py`.

### BR-26 — Sổ theo dõi

- **Phát biểu:** Cột xanh (A–N, từ Bước 1) không sửa; cột vàng nhập kết quả điều tra. Chạy lại Bước 1 / 2: phần đã nhập giữ, thửa mới thêm, thay đổi nguồn ghi vào `Xung đột nguồn`, bản cũ sao lưu. Bước 5 đánh dấu theo mã tờ-thửa V / W: *Đã thu GCN* chỉ khi ô trống hoặc "Chưa" ("Không áp dụng" giữ nguyên); mã hồ sơ / phiên chỉ điền ô trống. Thửa có hồ sơ mà sổ chưa có → sheet *HỒ SƠ OCR*.
- **Lý do:** Không đè việc người nhập tay.
- **Nơi thực thi:** `scripts/2_gcn_tracker.py`; `ui/core/tracker_io.py`; `scripts/5_export_ocr_report.py` `cap_nhat_so`.
- **Test kiểm:** `tests/test_tracker_io.py` (`test_doi_nguon_xa_3_cap_ghi_xung_dot_khong_ghi_de`…); `tests/test_rs_so_theo_doi.py`.

## Đơn đăng ký đất đai

### BR-18 — Mã hồ sơ đơn ĐKĐĐ

- **Phát biểu:** Hồ sơ thửa chưa có GCN mang mã `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` (đơn nhiều thửa: thửa dòng đầu), ghi cột C của BIEU 01, phân loại *Loại 5*. Cần khai **mã xã** 5 chữ số trước (chưa khai thì chế độ *OCR đơn ĐKĐĐ* khóa). Đơn quét không đọc được tờ / thửa mang mã tạm `DDK_CHUA_RO_<tên thư mục>`. Hai hồ sơ trùng tờ-thửa → mã thêm ` (2)`. Ô C của dòng đơn khóa, tự tính từ V / W (trống thì T / U).
- **Lý do:** Thửa chưa có GCN không có số phát hành để làm khóa.
- **Nơi thực thi:** `scripts/ocr/don_dkdd.py`; `trung_tam/routers/don_dkdd.py`; `trung_tam/don_phien.py`.
- **Test kiểm:** `tests/test_don_dkdd.py`, `tests/test_ocr_ddk.py`.

### BR-19 — Một mã một đơn

- **Phát biểu:** Mã đã có đơn lưu (ở bất kỳ ngày, thôn nào) thì từ chối lưu đơn mới — sửa đơn cũ (**Lưu thay đổi**) hoặc hủy rồi lưu lại. Mã đã OCR ở một phiên của địa bàn thì không lưu thành đơn mới. Không đổi được loại đơn khi sửa.
- **Lý do:** Tránh trùng dòng báo cáo trong phiên `ddk_<thôn>`.
- **Nơi thực thi:** `trung_tam/routers/don_dkdd.py` (409 `trung_ma`); `trung_tam/don_phien.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_tiep_nhan.py` (`test_don_tep_luu_luu_lai_trung_ky_bu_in_chuyen`); `tests/test_nhap_don.py`.

### BR-20 — Lưu đơn tự điền Thông tin chủ

- **Phát biểu:** Lưu đơn xong, thửa của đơn nằm ở sheet *Đất khác*, *Đất UBND*, *NN - Chưa có chủ*, *Đất ở - Chưa có chủ* mà *Thông tin chủ* còn trống (kể cả "Vắng chủ") nhận họ tên trên đơn. Ô đã có tên, thửa ở sheet *Có chủ*, thửa không có trong danh sách: không đụng (có nút **Đối chiếu chủ** để so). Sửa đơn → tên đổi theo; hủy đơn → trả về như trước.
- **Lý do:** *Thông tin chủ* ghi người đang sử dụng — người khai đơn (chốt 14/11/2026).
- **Nơi thực thi:** `trung_tam/chu_don.py` `dien_chu`; `ui/core/don_chu.py`; `ui/core/doi_chieu_chu.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_chu_don.py` (`test_luu_don_tu_dien_o_trong_doi_ten_khi_sua_tra_khi_huy`).

## Bản đồ, báo cáo

### BR-21 — Quy chủ ghi phủ theo cột

- **Phát biểu:** Quy chủ không sửa file Bước 1: ghi một dòng mỗi thửa ở bảng quy chủ, ghép phủ lên Bước 1 **theo từng cột**, lúc sửa mới hơn thắng. Ô tự lưu khi rời ô / Enter. Ô đổi mà người khác vừa sửa cùng ô → không ghi (409), thẻ nạp giá trị mới. Thửa ngoài danh sách phân loại vẫn quy chủ được nhưng chỉ để nhận diện trên bản đồ — không vào *Cần quy chủ*, Tiến độ, Báo cáo ngày.
- **Lý do:** Chạy lại Bước 1 không mất tên đã quy chủ; nhiều người cùng đi thực địa.
- **Nơi thực thi:** `trung_tam/ban_do.py` `ghep_quy_chu`; `scripts/quy_chu.py`.
- **Test kiểm:** `tests/may_chu_trung_tam/test_ban_do.py`; `tests/test_quy_chu.py`.

### BR-22 — Bàn giao và lần xuất sau

- **Phát biểu:** Xuất báo cáo chưa là bàn giao; phải **Đánh dấu đã bàn giao** — bấm sau khi xuất, hoặc tích *Đánh dấu đã bàn giao khi xuất xong* trước khi xuất (29/11/2026; mặc định tắt, chỉ đánh dấu báo cáo đạt kiểm công thức). Lần xuất sau, *Phạm vi* mặc định *Chỉ hồ sơ chưa bàn giao* (báo cáo mang hậu tố `_dot2`, `_dot3`…). Hồ sơ đã bàn giao mà bảng rà soát sửa sau đó → *Chỉ hồ sơ sửa sau bàn giao* (`_bo_sung`). *Tất cả* xuất lại cả hồ sơ đã bàn giao.
- **Lý do:** Không nộp trùng; vẫn nộp được bản sửa (14/11/2026).
- **Nơi thực thi:** `scripts/5_export_ocr_report.py` `_loc_ban_giao`; `scripts/ban_giao.py`.
- **Test kiểm:** `tests/test_ban_giao.py` (`test_buoc5_khong_xuat_lai_ho_so_da_ban_giao`, `test_build_argv_pham_vi`).

### BR-23 — Báo cáo ngày tính hồ sơ cho thôn của phiên OCR

- **Phát biểu:** *Tổng phải làm* = thửa của danh sách phân loại thuộc thôn theo tờ (BR-05). *Thu thập* / *Hoàn thiện* tính thửa trên hồ sơ cho **thôn của phiên OCR đã thu hồ sơ**, không theo số tờ ghi trên giấy. Thửa trên hồ sơ không khớp danh sách → dòng *Chưa khớp danh sách phân khai*, không trừ vào *Còn phải làm*. Một GCN nhiều người vẫn tính một thửa. *Đã bàn giao VPĐK* tự đếm từ sổ bàn giao; số nhập tay **thắng** số tự đếm. Dòng TỔNG CỘNG của sheet `TỔNG HỢP` cộng cột, **trừ hai ô**: E (Tổng phân khai) ghi số thửa không trùng của danh sách đã về ít nhất một thôn, N (Còn phải làm) = E − L − M của chính dòng đó.
- **Lý do:** Số tờ trên GCN cũ nhiều chỗ là tờ xã cũ, trùng số tờ của thôn khác (18/11/2026).
- **Nơi thực thi:** `scripts/bao_cao_ngay.py`; `trung_tam/lich_bao_cao_ngay.py` (lượt 23:00).
- **Test kiểm:** `tests/test_bao_cao_ngay.py`.

## Cần người dùng xác nhận

1. **BR-01:** mã GCN so khớp không phân biệt hoa thường và gộp khoảng trắng — có trường hợp hai GCN khác nhau chỉ khác hoa thường không (theo mẫu số phát hành thì không có, nhưng chưa ai chốt).
2. **BR-05 / BR-23:** thửa ở tờ chung được tính cho mọi thôn có tờ đó — tổng các thôn lớn hơn tổng xã. Lãnh đạo có chấp nhận cách đọc này trong báo cáo ngày không.
3. **BR-08:** bốn trường bắt buộc C, D, I, J có đủ chưa với yêu cầu của VPĐK (ví dụ có cần thêm T / U).
4. **BR-12:** cách ghi "Chết" ở ô I có được VPĐK chấp nhận không.
5. **BR-17:** hạn lưu 90 ngày là mặc định của dự án; đơn vị có quy định lưu trữ riêng chưa.
6. **BR-19:** đơn nhiều thửa lấy mã theo **thửa dòng đầu** — hai đơn khác người mà trùng thửa dòng đầu sẽ bị từ chối; có cần quy tắc khác không.
7. **BR-14:** test ma trận ở PR #797 chưa gộp — khi gộp, các *Test kiểm* của BR-14 mới có một ca tập trung.
8. **BR-07:** nhân viên bấm **Chuyển vào OCR** (Tiếp nhận / Nhập đơn) thì máy chủ tự xếp việc OCR — tức là việc gọi 9router — không cần quản trị viên. Như vậy có đúng ý "chỉ quản trị viên chạy OCR" chốt 18/11/2026 không, hay phải chặn (ví dụ chỉ xếp việc, chờ quản trị viên bấm chạy).
9. **BR-07:** việc OCR tự xếp đó không nhắm máy thợ của riêng ai — máy thợ nào đang nhận việc OCR cũng lấy được (khác nút **▶ Chạy** của quản trị viên: chỉ máy thợ của chính họ). Có chấp nhận không.
10. **BR-13:** gộp Chia / Gộp trên máy chủ trung tâm không sao lưu file, chỉ có nhật ký trước / sau từng dòng — đã đủ yêu cầu sao lưu chưa.
