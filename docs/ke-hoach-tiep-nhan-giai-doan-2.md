# Tiếp nhận hồ sơ từ điện thoại — kế hoạch cải tiến giai đoạn 2 (09/11/2026; đợt A đã làm tối 09/11, còn lại chưa làm)

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](may-chu-trung-tam.md)). Giao diện cục bộ 8501 cũng gỡ 24/11/2026 — mọi trang làm trên máy chủ trung tâm. Các đoạn dưới về 8510 là ghi chép lúc đó.

Đối chiếu máy chủ tiếp nhận hiện có (`scripts/may_chu/`, trang điện thoại `data/templates/may_chu/`, trang *Tiếp nhận hồ sơ*) với
SmartDoc Scanner (app macOS, Swift; iPhone làm camera, tự đặt tên theo số sê-ri GCN; `Downloads\smartdoc-scanner-main`, chỉ đọc mã, không chạy).
Mỗi mục ghi: smartdoc làm gì → ta đang có gì → việc đề xuất, nơi sửa, ước lượng (ngày công). Thứ tự ưu tiên theo giá trị / rủi ro cho người
vận hành thực tế (chụp hàng trăm hồ sơ một buổi, một người kiểm mã trên máy).

Những gì **đã có** tương đương smartdoc, không cần làm lại: PIN ghép nối phiên, tải ảnh không trùng theo `op`, `rev` chống ghi đè, vùng chờ
ghi `.part` → `os.replace`, mã đọc tự động + `can_kiem`, chuyển bằng một lần `rename`, kiểm trùng mã trước khi chuyển (thư mục, phiên đã OCR,
vùng chờ), trạng thái tiếng Việt, không xóa gì (hủy chỉ đổi trạng thái).

## Ưu tiên 1 — đọc mã chắc hơn, ít phải sửa tay (`may_chu/goi_y_ma.py`) — **ĐÃ LÀM** (đợt A, tối 09/11/2026; chi tiết [cac-buoc.md](cac-buoc.md) mục 5c)

Số đo của smartdoc trên 192 GCN thật: 52 % tự đặt **0 sai**, 32 % gợi ý (57/62 đúng), 16 % nhập tay — nhờ chính sách quyết định chặt, không nhờ
OCR tốt hơn. Ta hiện: một lượt RapidOCR toàn trang, điểm = conf × trọng số vùng dưới, `can_kiem` khi điểm < 0,7 hoặc có mã thứ hai ≥ 80 %.

1. **Bỏ phiếu đa biến thể** (1 ngày): chạy RapidOCR trên 4–6 biến thể của ảnh bìa — toàn trang, góc dưới phải (x 0,5–1, y 0,6–1), kênh đỏ
   (chữ tối trên bìa đỏ), xoay ±90°, vùng chân trái cho bìa dọc (mẫu mới). Mỗi biến thể góp tối đa **1 phiếu** cho một mã. `can_kiem = False`
   chỉ khi: đúng 1 ứng viên, ≥ 2 phiếu, conf ≥ 0,99, không biến thể nào lỗi. Chạy luôn đủ các biến thể, không dừng sớm (ứng viên thứ hai
   chính là tín hiệu chặn). Thời gian OCR tăng ~4 lần (≈ 8 s / hồ sơ trên daemon thread — chấp nhận được vì người chụp không chờ).
2. **Chặn trang nội dung** (0,5 ngày): bỏ dấu toàn bộ chữ đọc được, đếm từ khóa *thua dat, to ban do, dien tich, muc dich su dung, thoi han
   su dung, nguon goc su dung, so vao so, hinh thuc su dung*; ≥ 2 từ khóa → trang GCN đầu là trang nội dung (người chụp chụp mặt trong trước)
   → mã `None`, `can_kiem`, ghi chú "Trang GCN đầu là trang nội dung — chụp lại bìa trước". Smartdoc: trước khi chặn 21/192 tự đặt sai, sau 0.
3. **Sửa O→0 chỉ là gợi ý** (0,25 ngày): mã nhận được nhờ `_SUA_SO` (chữ→số) không bao giờ được coi là chắc (smartdoc giới hạn conf 0,9 cho ca này).
4. **Hai hồ sơ cùng mã trong ngày → cả hai cần kiểm** (0,25 ngày, `kho_tam.ghi_goi_y`): hiện chỉ cảnh báo lúc *Sửa mã* / chuyển; smartdoc hạ
   ngay xuống "gợi ý" khi OCR ra mã đã có trong lô. Giúp người kiểm thấy ngay hồ sơ chụp trùng trên bảng.
5. **Phiên bản bìa** (0,5 ngày, `kho_tam`): ghi `gcn_rev` lúc gửi OCR; kết quả chỉ được ghi khi trang GCN 1 chưa bị thay / xóa / chuyển trong lúc OCR
   chạy (hiện có thể ghi mã của ảnh cũ sau khi người chụp đã *Chụp lại*). Mã do người sửa tay (`ma_nguon = tay_*`) không bao giờ bị OCR đè — kiểm lại.

Đo trước / sau trên bộ ảnh bìa thật đã có trong `tiep_nhan/` (không đưa vào test — PII): tỷ lệ chắc đúng, chắc sai (phải = 0), cần kiểm.

## Ưu tiên 2 — kiểm hồ sơ trước khi chuyển (trang Tiếp nhận, `may_chu/chuyen.py`) — **ĐÃ LÀM** (13/11/2026; chi tiết [giao-dien.md](giao-dien.md) mục 3b)

*Khác kế hoạch ở mục 6: cảnh báo mềm KHÔNG giữ hồ sơ lại (lời nhắc chất lượng ảnh đã chốt "không chặn chuyển" — `anh.cham_anh`), ô tích
vẫn là "Chuyển cả hồ sơ chưa kiểm mã"; lỗi chặn từng hồ sơ chứ không khóa cả nút; trùng thư mục / phiên vẫn kiểm lúc chuyển (`kiem_trung`
đọc đĩa, không chạy mỗi 5 giây); mã sai dạng là cảnh báo (mẫu GCN cũ). Mục 7: phóng ảnh trong khung (12/11/2026) thay cho mở ảnh lớn.
Mục 8: thêm "dời trước / sau" trong nhóm; điện thoại chưa hiện ảnh đã xoay.*

Smartdoc có `BatchValidator` + `BatchExporter.check`: lỗi **chặn** (thiếu GCN, trùng sê-ri, sai dạng mã, chưa có tên) và cảnh báo **mềm** hỏi
"Vẫn xuất" (chưa có GT, GCN ≠ 2 trang, GT lẻ trang). Ta mới chặn `can_kiem` và trùng.

6. **Bảng kiểm trước khi chuyển** (1 ngày): hàm thuần `tiep_nhan.kiem_lo(ds)` → mỗi hồ sơ [(mức, câu)]: *lỗi* — chưa có trang GCN, mã sai dạng
   (`MA_GCN_RE`), trùng mã trong ngày / thư mục / phiên; *cảnh báo* — không có GT, GCN ≠ 2 trang, GT lẻ, ảnh GCN 1 dưới 2 MP (smartdoc: 2,0 MP
   GCN, 0,5 MP GT), ảnh tối / mờ (độ lệch chuẩn Laplacian thấp — cv2 đã có qua RapidOCR). Trang: cột *Kiểm* trong bảng + dòng "x đạt / y cảnh
   báo / z lỗi"; nút *Chuyển* khóa khi còn lỗi, cảnh báo mềm chỉ hỏi một lần (ô tích *Vẫn chuyển hồ sơ có cảnh báo*, thay ô *Chuyển cả hồ
   sơ chưa kiểm mã* hiện nay). Trang điện thoại hiện ⚠ cùng quy tắc ngay dưới nút *Hoàn tất* (không chặn).
7. **Xem trước PDF như bản xuất** (0,5 ngày): trong khung ảnh bìa thêm tab GCN / GT lướt mọi trang (ảnh nhỏ 320 px có sẵn), bấm ảnh mở ảnh lớn
   (`st.dialog`). Người kiểm thấy đúng thứ tự trang sẽ vào PDF.
   *Một phần đã có từ 10/11/2026 (bố cục ba cột): tab GCN (n) / GT (m) và ‹ › lật liền mọi trang theo đúng thứ tự vào PDF, số trang lạ tô
   cam trên danh sách; còn lại: bấm ảnh mở ảnh lớn.*
8. **Sửa trang từ máy** (1 ngày, API `/quan-tri/ho-so/{id}/trang/...`): xoay 90°, chuyển trang GCN ↔ GT, đổi chỗ cả nhóm GCN/GT, xóa trang —
   cho hồ sơ *chờ chuyển* (điện thoại đã Hoàn tất, người kiểm sửa thay vì gọi người chụp). Xoay ghi vào `ho_so.json` (`xoay: 0/90/180/270`),
   áp lúc ghép PDF, không ghi lại ảnh (như smartdoc).

## Ưu tiên 3 — luồng chụp trên điện thoại (`data/templates/may_chu/app.js`)

*13/11/2026 — đối chiếu lần hai với SmartDoc Scanner 1.0.102, đã làm cho trang điện thoại: mục 9 (nút **Hoàn tất + hồ sơ kế tiếp**; chưa
đổi dòng tiêu đề theo bước), mục 11 theo cách khác (nhãn cam *thiếu GT* / *GCN mới 1 trang* / *GT lẻ mặt* ở danh sách hồ sơ đã Hoàn tất),
phần ảnh ít điểm ảnh / mờ / tối của mục 6 (nhãn dưới ảnh nhỏ, `anh.cham_anh` — chưa đưa lên trang Tiếp nhận), và thêm **chụp bổ sung từ
điện thoại** (màn *Chụp bổ sung*, `POST /api/ho-so/<id>/mo-lai`) — chi tiết [cac-buoc.md](cac-buoc.md) mục 5c.*

9. **ĐÃ LÀM** (13/11/2026 — nút *Hoàn tất + hồ sơ kế tiếp* + dòng bước đầu màn hồ sơ). **Chụp nối tiếp** (0,5 ngày): sau *Hoàn tất* hỏi "Hồ sơ tiếp theo?" → tạo luôn hồ sơ mới cùng thôn (smartdoc: "Hồ sơ tiếp theo" trong
   camera trên bàn). Dòng tiêu đề màn hồ sơ theo bước: "Bước 1/2 · Chụp GCN (bìa trước)" → "Bước 2/2 · Chụp GT của AA 00305474".
10. **ĐÃ LÀM** (13/11/2026 — `KhoTam.chep_gt`, chỉ nguồn cùng ngày, cùng địa bàn, chưa hủy). **Dùng GT của hồ sơ khác** (1 ngày, API `POST /api/ho-so/{id}/gt-tu/{id_khac}`): một chủ nhiều GCN cùng một CCCD — chép trang GT (file riêng,
    ghi `gt_chep_tu`), từ chối khi hồ sơ đã có GT, báo rõ "kiểm đúng người". Trang Tiếp nhận ghi chú nguồn GT.
11. **Đếm và cảnh báo tại chỗ** (0,25 ngày): nhóm *Chụp GCN* ghi "2 trang" bình thường, "1 trang ⚠" / "3 trang ⚠"; *Hoàn tất* vẫn cho qua.
12. **ĐÃ LÀM** (13/11/2026; iPhone không rung — Safari không có `navigator.vibrate`). **Phản hồi** (0,25 ngày): rung (`navigator.vibrate`) + âm ngắn khi ảnh gửi xong; `beforeunload` hỏi khi còn ảnh chưa gửi; thông báo lỗi
    gửi ảnh nêu việc cần làm (đã có câu từ máy chủ).
13. **ĐÃ LÀM 13/11/2026 — tắt mặc định** (`config.MAY_CHU_CAT_GIAY`, `may_chu/cat_giay.py`; chi tiết + số đo [cac-buoc.md](cac-buoc.md) mục 5c: vùng chờ mới
    có 1 ảnh GCN điện thoại — bỏ đúng; 400 trang GCN quét: 4 cắt được, cả 4 đúng, còn lại giữ nguyên ảnh; thêm phép kiểm *ngoài khung còn chữ
    hoặc trang khác* sau khi đo thấy GCN mở đôi bị cắt mỗi bìa đỏ). Còn: đo trên vài chục hồ sơ chụp thật rồi mới bật; nút *Cắt lại* / *Về ảnh
    gốc* (giai đoạn 3). Kế hoạch ban đầu: **Cắt theo giấy trên máy chủ** (2 ngày, `may_chu/anh.py`, cv2): tìm tứ giác lớn nhất, kiểm mép thật (so màu hai phía cạnh, ≥ 60 % điểm chênh),
    bỏ khi chạm mép khung / không lồi / < 4 % diện tích / ≥ 2 vật tương đương → giữ toàn ảnh kèm lý do; nắn phối cảnh, nới 1,5 %. Ảnh gốc giữ
    (`GCN 1.goc.jpg`) để *Cắt lại* / *Về ảnh gốc* trên trang Tiếp nhận (4 góc kéo — cần component; giai đoạn 3). Làm sau khi đo thử trên ảnh
    thật: smartdoc thấy bộ nhận tài liệu chỉ tự tin 0,09–0,31 với thẻ nhỏ (CCCD) → GT có thể để nguyên, chỉ cắt GCN.
14. **ĐÃ LÀM 13/11/2026 — tắt mặc định** (`config.MAY_CHU_LAM_RO_PDF`, `may_chu/lam_ro.py` dùng lại `cccd.lam_ro_the`; ~1,9 giây một ảnh
    2500 px, cùng ảnh ra cùng byte). Còn: so bảng rà soát Bước 4 trên hồ sơ chụp thật rồi mới bật. Kế hoạch ban đầu: **Làm rõ màu khi ghép
    PDF** (1 ngày, tùy chọn tắt mặc định): bù sáng theo ô, đường cong tông giữ nền giấy, không đẩy mực màu thành đen,
    unsharp nhẹ; chỉ áp lúc dựng PDF (`chuyen.py`), ảnh gốc không đổi; cùng ảnh ra cùng byte (số nguyên). Lợi cho OCR LLM Bước 4 khi ảnh
    chụp thiếu sáng — đo trước trên 10 hồ sơ (so bảng rà soát).

## Ưu tiên 4 — bền vững, dọn dẹp

15. **Nhắc dọn vùng chờ** (0,5 ngày) — **đã làm 13/11/2026** (ảnh vào `_thung_rac/<ngày>/<id>/`, `ho_so.json` ở lại; Thu hồi trả ảnh): ngày có mọi hồ sơ đã chuyển quá 7 ngày → trang Tiếp nhận liệt kê, nút *Dọn ảnh đã chuyển* đưa vào
    `tiep_nhan/_thung_rac/<ngày>/` (không xóa — quy ước dự án); hồ sơ *hủy* cũng vậy.
16. **PDF ổn định** (0,25 ngày) — **đã kiểm 13/11/2026**: không có `/ID`, cùng ảnh + cùng tên → cùng byte (test): `ghep_pdf` đã không ghi ngày; kiểm thêm `/ID` của Pillow để cùng ảnh → cùng SHA-256 (smartdoc cần để chống
    trùng khi tải Drive — kho Drive ta đã bỏ, nên chỉ ghi nhận).
17. **Chốt đích lúc bấm** (có sẵn — ghi ở [giao-dien.md](giao-dien.md) mục 3b): hồ sơ thuộc thôn đã chọn lúc *＋ Hồ sơ mới*; đổi thôn giữa chừng không ảnh hưởng — ghi vào docs.

## Không lấy từ smartdoc

- Continuity Camera / camera trên bàn / Scan Documents trả PDF: đặc thù Apple; luồng của ta là trang web + `capture="environment"`.
- Google Drive upload, cache byte theo revision: kho Drive đã bỏ 01/11/2026.
- Tên lô theo buổi `6.11.26am`: ta gom theo ngày + thôn, Bước 4 chạy theo thôn.
- Tên file `AB 123456-GCN.pdf` (không khoảng trắng quanh dấu gạch): Bước 4 đang nhận `<Mã> - GCN.pdf`; không đổi.

## Thứ tự đề xuất

| Đợt | Mục | Ước lượng | Kiểm bằng |
|---|---|---|---|
| A | 1, 2, 3, 4, 5 | 2,5 ngày — **đã làm** | bộ ảnh bìa thật: chắc-sai = 0, tỷ lệ cần kiểm giảm; `test_may_chu_goi_y_ma.py` với ảnh dựng |
| B | 6, 7, 11 | 1,75 ngày — **đã làm** (13/11/2026; 11 theo cách khác) | API trang Tiếp nhận; chuyển bị chặn / hỏi đúng lúc |
| C | 9, 10, 12 | 1,75 ngày — **đã làm** 13/11/2026 (chưa thử trên điện thoại thật) | thử trên Android + iPhone thật, `test_may_chu_api.py` cho gt-tu |
| D | 8, 15 | 1,5 ngày — **đã làm** (13/11/2026) | API + test máy chủ tiếp nhận |
| E | 13, 14 | 3 ngày — **đã làm, tắt mặc định** (13/11/2026) | đo trên ảnh thật trước khi bật mặc định |
