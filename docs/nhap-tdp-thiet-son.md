# Nhập / ánh xạ sheet TDP Thiết Sơn — checklist an toàn (#1079)

Trạng thái: **chuẩn bị, chưa import thật, chưa ánh xạ Drive** (20/12/2026). Phạm vi đã khảo sát
15/12/2026: 227 thửa tờ 2 cấp 328–331 (328: 112, 329: 10, 330: 81, 331: 24; TDP cũ Chùa, tờ 3 cấp
103–106 của Minh Đức cũ), toàn bộ Đất NN mã LUC, tổng diện tích nguồn 316.077,9 m². Đây chỉ là một
phần của TDP Thiết Sơn — import riêng 227 thửa hay toàn TDP khi có file đầy đủ là quyết định của
người dùng, chưa chốt trong tài liệu này.

## Kiểm tra khô trước mọi bước ghi

`scripts/kiem_tra_sheet_tdp.py` (lõi `trung_tam/kiem_tra_sheet_tdp.py`) chỉ đọc file .xlsx tại máy —
không ghi CSDL, không ghi sheet, không gọi Drive. Báo cáo chỉ chứa mã tờ-thửa, tên cột và số đếm
(không tên chủ), dán vào issue/PR được. Mã thoát `0` = đạt, `1` = có lỗi chặn, `2` = tham số sai
(`--ky-vong-to` trùng tờ, `--tong-ky-vong` âm) hoặc không đọc được file — chưa kiểm gì. Báo cáo mở đầu bằng
tóm tắt (tổng thửa nguồn / Chi tiết, số mục lỗi chặn theo nhóm, số cảnh báo, kết luận đạt / chưa đạt),
sau đó liệt kê từng mục lỗi chặn kèm giải thích tiếng Việt và gợi ý sửa, rồi tới cảnh báo không chặn;
mỗi mục lỗi liệt kê tối đa 100 mã và báo rõ còn lại bao nhiêu mã chưa liệt kê. Bản JSON ghi bằng
`--bao-cao` có thêm trường `tom_tat` và mỗi mục lỗi/cảnh báo có thêm `giai_thich`, `goi_y`,
`con_lai` — chỉ thêm field, không đổi field cũ.

```powershell
python -X utf8 scripts/kiem_tra_sheet_tdp.py TDP_Thiet_Son.xlsx --tdp "Thiết Sơn" --tong-ky-vong 227 --ky-vong-to 328=112,329=10,330=81,331=24 --bao-cao kiem-tra-thiet-son.json
```

Kiểm: đủ sheet Tổng hợp / Chi tiết / Đất ở / Đất NN / Danh mục (Đất khác tùy chọn); cột dò theo tiêu
đề dòng 2 (cặp Số tờ/Số thửa đầu là 2 cấp, cặp sau 3 cấp); tiêu đề cột trùng quá số lần cho phép
(cột thường xuất hiện lần 2, hoặc cặp Số tờ/Số thửa xuất hiện lần 3) là lỗi chặn `cot_trung` — cột
trùng thừa bị bỏ lặng lẽ khi dò cột nên validator có thể đạt trên cột khác cột import đọc, phải xóa/đổi
tên cột thừa trước khi import/ánh xạ; mã tờ-thửa duy nhất trong từng sheet và
giữa các sheet nguồn; dòng chỉ có một nửa mã tờ-thửa (tờ có, thửa trống/không phải số nguyên hoặc
ngược lại, hoặc tờ/thửa không phải số nguyên dương) là lỗi chặn `dong_ma_hong` kèm số dòng — import sẽ bỏ
lặng lẽ thửa đó (dòng ngăn mục cả hai trống vẫn bỏ qua); cặp tờ-thửa 3 cấp hỏng một nửa/không nguyên dương
là lỗi chặn `ma_3_cap_hong` (cả hai trống = chưa có số 3 cấp, bỏ qua); Chi tiết đủ đúng tập thửa của sheet
nguồn, cột tĩnh khớp nguồn từng thửa, cột lookup (Tờ thửa / Trạng thái / Ghi chú / In lại) là công thức lookup
thật chứ không gõ trực tiếp, không trống hẳn (`lookup_trong` — xoá trắng ô lookup làm Trạng thái/In lại mất
lặng lẽ), không chứa tham chiếu hỏng `#REF!` ngoài chuỗi ký tự (`lookup_ref_hong`, vd `='Đất NN'!#REF!`
hay ô đúng kèm `&#REF!` — ô/dòng/cột đích đã bị xoá, giá trị lookup thành lỗi `#REF!` dù công thức vẫn
nhắc tên sheet nguồn; chữ `#REF!` nằm trong chuỗi ký tự của công thức thì không tính), không chứa hằng
lỗi khác ngoài chuỗi ký tự (`lookup_loi_cong_thuc`: `#VALUE!`/`#DIV/0!`/`#NAME?`/`#N/A`…, kể cả đi kèm
ô nguồn đúng như `='Đất NN'!P6&#VALUE!` hay nằm trong nhánh IF — giá trị lookup thành lỗi đó chứ không
theo sheet nguồn; chữ lỗi nằm trong chuỗi ký tự thì không tính), không dùng tham chiếu động
`OFFSET`/`INDIRECT` (`lookup_tham_chieu_dong`, vd `=OFFSET('Đất NN'!C4,1,0)` neo đúng ô của thửa nhưng
giá trị là thửa dòng dưới, ô đúng kèm `&INDIRECT("P6")`, hay `=INDIRECT("'Đất NN'!Q6")` đích hiện đúng
— đích không kiểm chứng được theo khuôn tham chiếu trực tiếp, `INDIRECT` chuỗi còn không theo chèn
dòng/đổi tên sheet; INDEX/MATCH theo mã ở đúng sheet chứa thửa và chữ `OFFSET(`/`INDIRECT(` trong
chuỗi ký tự vẫn như cũ) và không phải công
thức chỉ gồm hằng số (`lookup_hang_so`, vd `="đã thu đơn"`, `=""`,
`="328"&"_"&"1"`, kể cả bọc hàm không chứa tham chiếu ô/sheet nào ngoài chuỗi ký tự như
`=IF(TRUE,"đã thu đơn","")` — gõ trực tiếp trá hình, nguồn đổi là Chi tiết lệch lặng lẽ; định danh
trần như named range có thể trỏ nguồn thì không chặn, chỉ cảnh báo không trỏ nguồn ở dưới),
và mọi tham chiếu một ô tới sheet nguồn trong công thức Trạng thái / Ghi chú / In lại
(kể cả bọc hàm/nối chuỗi như `=IF(TRUE,'Đất NN'!C5,"")`, `='Đất NN'!C5&""`) phải trỏ đúng sheet chứa
thửa + đúng cột + đúng dòng của thửa (`lookup_sai_dong_cot` — dải ô/cột/dòng của INDEX/MATCH/VLOOKUP ở đúng sheet chứa thửa
không bị kết luận dòng/cột theo kiểm này, nhưng dải trỏ sheet nguồn khác (vd thửa ở Đất NN mà
`=INDEX('Đất ở'!C:C,ROW())`, kể cả dải guard MATCH hay đi kèm ô đúng, và Tờ thửa INDEX dải sai
sheet) cũng chặn vì giá trị theo sheet không chứa thửa; tham chiếu sheet nguồn của tệp ngoài giả danh
(vd `='[TDP_khac.xlsx]Đất NN'!C4`, kể cả dải INDEX hay đi kèm ô đúng, và Tờ thửa cặp đúng kèm tham
chiếu tệp ngoài) cũng chặn `lookup_sai_dong_cot` vì giá trị theo tệp khác — cảnh báo không trỏ nguồn
xét đúng tên sheet được tham chiếu nên sheet giống tên nguồn (`'Đất NN cũ'!C4`) hay sheet phụ tệp
ngoài cũng bị cảnh báo như sheet phụ trong tệp, tham chiếu phụ cùng sheet + cùng dòng của thửa đi kèm ô đúng như guard
mã `=IF('Đất NN'!A4=A4,'Đất NN'!C4,"")` được phép), và tham chiếu một ô ngay trong Chi tiết ở các
cột đó sai dòng của thửa (vd ô đúng kèm `&C5`, `='Chi tiết'!C5`) hay tự tham chiếu chính ô lookup
cũng chặn `lookup_sai_dong_cot` (guard cùng dòng ở cột khác của Chi tiết, trỏ sheet phụ như Quy chủ
vẫn như cũ); cột Tờ thửa cũng theo `lookup_sai_dong_cot`:
phải ghép cặp Số tờ/Số thửa 2 cấp cùng dòng ở Chi tiết (`=F4&"_"&G4`) hoặc trỏ ô Tờ thửa / cặp
tờ-thửa đúng dòng ở sheet nguồn — ghép cặp dòng thửa khác, cặp 3 cấp, trùng một cột hay một nửa
hằng số (`=F4&"_1"`, `="328_"&G4`) đều chặn vì mã không còn theo tờ/thửa của chính dòng đó (dải
ô/named range cấp nửa còn lại thì không kết luận); Trạng thái /
In lại ở nguồn nằm trong danh mục; Danh mục đủ 6 trạng thái (gồm `đất đấu thầu`) + `đã in` / `chưa in`;
diện tích là số dương hữu hạn (chữ `inf`/`nan` hay số tràn thành vô cực là lỗi chặn
`dien_tich_hong`, không làm tổng diện tích/JSON báo cáo hỏng hay nổ traceback ở Tổng hợp);
tổng và từng tờ khớp kỳ vọng; tờ có ở nguồn nhưng ngoài danh sách
`--ky-vong-to` cũng chặn (vd lẫn thửa tờ 326–327 phần đã thuộc Ngân Xuân khi kiểm Thiết Sơn 328–331,
tổng có thể vẫn khớp do bù trừ). Cảnh báo không chặn: chủ trống (giữ trống, không
suy chủ), autoFilter kéo quá dòng dữ liệu cuối, Tổng hợp lệch, TDP chưa ánh xạ Drive, công thức lookup
Trạng thái / Ghi chú / In lại ở Chi tiết không nhắc sheet nguồn nào (dấu hiệu trỏ nhầm sheet — trỏ sheet
phụ khác như Quy chủ thì bỏ qua; cột Tờ thửa ghép ngay trong Chi tiết không bị cảnh báo).

Kết quả chạy trên file chuẩn hoá tại máy 15/12/2026 (sha256 bắt đầu `0f51754828fa`, kiểm lại
20/12/2026): **chưa đạt, 3 mục lỗi** — Chi tiết có 226 thửa, thiếu `329_3` so với Đất NN (227);
7 thửa lệch Thông tin chủ Chi tiết ↔ Đất NN (`328_9`, `328_11`, `328_32`, `328_46`, `328_49`,
`328_69`, `328_88`); Danh mục thiếu `đất đấu thầu`. Cảnh báo: autoFilter Chi tiết `$A$2:$Q$1074`
kéo quá dòng dữ liệu cuối 230; 122/227 thửa chủ trống ở nguồn; Thiết Sơn chưa có trong
`DEFAULT_TDP_FILES`. Sửa file xong chạy lại tới khi đạt mới đi tiếp; sửa bằng openpyxl thì khôi phục
autoFilter/filter views nguyên văn rồi kiểm lại (openpyxl hay làm hỏng vùng lọc).

## Ánh xạ sheet Drive

`trung_tam/sheet_tdp.py` (`DEFAULT_TDP_FILES`) hiện chỉ có 5 TDP đã có file sheet trạng thái chính
thức trên Drive: Mỏ Thổ, Ngân Xuân, Minh Đức, Dục Quang, Như Thiết. Thiết Sơn **chưa ánh xạ có chủ
đích**: nơi gọi báo "chưa có file", không đoán sang file TDP khác, và đồng bộ D2 bỏ qua thửa Thiết Sơn
kèm liệt kê lý do. Chỉ thêm ánh xạ (PR riêng) khi đủ cả ba: file Drive chính thức của Thiết Sơn đã
đạt kiểm tra khô ở trên, biết đúng `drive_id` + tên file, service account đồng bộ TDP có quyền Editor
trên file đó như 5 file hiện có. Không tự tạo file Drive hay bịa `drive_id` trong PR chuẩn bị.

## Checklist import thật (chỉ khi người dùng duyệt riêng)

1. Chốt phạm vi (227 thửa tờ 328–331 hay toàn TDP) + file nguồn chính thức + sha256 của file.
2. Kiểm tra khô đạt (mã thoát 0) trên đúng file đó; lưu báo cáo JSON kèm sha256.
3. Đối chiếu CSDL trước ghi: đếm mã tờ 328–331 hiện có trong `phan_loai_thua` / `theo_doi_thua` của
   địa bàn Việt Yên. Nếu mã đã có (đã import ở đợt trước) thì **không import lại** — chỉ còn việc ánh
   xạ sheet Drive ở mục trên. Kiểm trùng mã với các TDP đã import.
4. Sao lưu hai bảng của địa bàn trước ghi (kèm checksum), import một giao dịch, phiên Bước 1 riêng
   cho Thiết Sơn (không dùng chung phiên TDP khác — bản đồ đọc `phan_loai_thua` theo phiên/TDP).
5. Hậu kiểm sau ghi: đếm theo tờ 112/10/81/24, tổng TDP, mẫu vài thửa khớp file nguồn, sức khỏe máy
   chủ, tab Tiến độ đơn hiện TDP Thiết Sơn; ghi nhật ký nguồn + sha256. Lệch bất kỳ số nào thì dừng,
   khôi phục từ sao lưu, không sửa tay CSDL.
6. Riêng, không chặn import: tìm `.dgn` Minh Đức cũ 101–106 (và 97) để có polygon cho 227 thửa —
   chưa có polygon thì danh sách/tìm kiếm dùng được, bản đồ không vẽ được các thửa này (#1079).
