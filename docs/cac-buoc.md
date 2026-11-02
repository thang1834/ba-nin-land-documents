# Các bước xử lý — lệnh dòng lệnh và quy tắc đã chốt

Mỗi bước là một script trong `scripts/`, chạy từ thư mục dự án với `python -X utf8`; giao diện web ([giao-dien.md](giao-dien.md)) chỉ dựng đúng các lệnh này. `data/<địa bàn>` là `data/<tỉnh>/<phường>` ([kien-truc.md](kien-truc.md) mục 3). Chạy các bước trên kho Google Drive qua bộ chạy `chay_tren_kho.py` xem [kho-drive.md](kho-drive.md). Thông báo lỗi và cách xử lý xem [loi-thuong-gap.md](loi-thuong-gap.md).

Mục lục

1. [Bước 0 — kiểm tra trước khi chạy (theo luồng)](#1-bước-0--kiểm-tra-trước-khi-chạy-theo-luồng)
2. [Bước 1 — gộp, lọc, phân loại](#2-bước-1--gộp-lọc-phân-loại)
3. [Bước 2 — sổ theo dõi](#3-bước-2--sổ-theo-dõi)
4. [Bước 3 — đơn Word](#4-bước-3--đơn-word)
5. [Bước 4 — tiếp nhận và OCR](#5-bước-4--tiếp-nhận-và-ocr)
6. [Rà soát kết quả OCR (bắt buộc trước Bước 5)](#6-rà-soát-kết-quả-ocr-bắt-buộc-trước-bước-5)
7. [Bước 5 — báo cáo Excel](#7-bước-5--báo-cáo-excel)
8. [Tình trạng toàn trình](#8-tình-trạng-toàn-trình)
9. [Báo cáo ngày cho phường](#9-báo-cáo-ngày-cho-phường)
10. [Đọc bản đồ địa chính DGN](#10-đọc-bản-đồ-địa-chính-dgn)

---

## 1. Bước 0 — kiểm tra trước khi chạy (theo luồng)

```bash
python -X utf8 scripts/0_kiem_tra.py --luong excel --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên>
python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/" --sap-xep --dot <mã phiên>
python -X utf8 scripts/0_kiem_tra.py --don-vi "<thôn / tổ>" --sap-xep      # luồng OCR theo đơn vị (chỉ chạy tay)
```

- `--don-vi "<tên>"` (OCR theo đơn vị, 29/10/2026 — xem mục 5 "OCR theo đơn vị"): kéo theo `--luong ocr`; `--dot` mặc định `ocr_<tên dạng mã>` (`config.phien_ocr_cua`), `--incoming` mặc định `dau_vao/ho_so_quet/<tên>/` (`config.thu_muc_nguon_ocr`). Mục `[3]` thêm dòng `Đơn vị "<tên>" → phiên ocr_<…>: N hồ sơ trong nguồn; M hồ sơ chưa OCR (Bước 4 sẽ làm), K đã OCR (bỏ qua… — trừ C chưa OCR xong (còn trang lỗi): Bước 4 OCR lại)` và tên các phiên cũ đã OCR một phần hồ sơ; ZIP nằm trong thư mục đơn vị ⚠ (không được đọc). Mục `[4]` coi phiên `ocr_<…>` đã có kết quả là bình thường (không ✗ như mã phiên trùng) — trừ khi phiên đó đã là của đơn vị khác cùng mã (tên chỉ khác dấu / ký tự): `✗ Phiên "…" đang là phiên OCR của đơn vị "…" — … Bước 4 sẽ dừng` (chỉ trên máy; trên kho manifest không kéo về cho Bước 0 — Bước 4 tự chặn). File chỉ tên loại (`GCN.pdf`, `GT_1.pdf`) trong thư mục `<Mã>/` tính theo mã của thư mục. Trong bộ chạy kho không truyền `--incoming`: đọc và sắp cây ngay trên Drive (`kho/sap_xep.sap_xep_logic`), không kéo về.
- `--luong {excel,ocr}` chỉ kiểm phần luồng đó cần — đây là lệnh mà Bước 0 của trang Chạy bước Excel gọi (`--luong excel`; trang Chạy bước OCR không còn Bước 0 từ 02/11/2026 — `--luong ocr` chỉ chạy tay). Không truyền `--luong` thì kiểm cả hai như trước (lệnh cũ vẫn đúng):

```bash
python -X utf8 scripts/0_kiem_tra.py --moi "..." --cu "..." --da-xu-ly "..." --incoming data/<địa bàn>/dau_vao/ho_so_quet/ --dot <mã phiên>
```

- Tiêu đề log ghi luồng — `BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY — LUỒNG EXCEL ĐẤT ĐAI (Bước 1 → 2 → 3)` hoặc `… — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)` — giao diện đọc dòng này để ghi luồng vào Lịch sử chạy (`tien_trinh.lich_su_log`, khóa `'luong'`).
- Số mục `[1]…[4]` giữ nguyên; mục `[0]` Kho Drive chỉ in khi `KHO_BACKEND=drive` hoặc máy đã đăng nhập Google ([kho-drive.md](kho-drive.md) mục 4).

Phạm vi kiểm:

| Mục | `--luong excel` | `--luong ocr` | không `--luong` |
|---|---|---|---|
| `[0]` Kho Drive (chỉ khi `KHO_BACKEND=drive` hoặc đã đăng nhập Google) | như luồng ocr | đăng nhập đúng Gmail, địa bàn được chia sẻ, dung lượng mình + kho, file chờ chuyển sở hữu, chia sẻ công khai, đồng hồ, vùng tạm (`kho/kiem_tra.py`) | như trước |
| `[1]` Công cụ | Python + LibreOffice (⚠ nếu thiếu: không đọc được `.xls`); **không** kiểm Tesseract / khóa OCR — trước đây thiếu khóa OCR là ✗ chặn cả luồng Excel, đã sửa | Tesseract (đang tắt) / model OCR (`llm_ocr.kiem_ket_noi`: không có khóa hoặc 9router không trả lời → ⚠, vì OCR chỉ chạy ở máy có 9router và Bước 4 tự từ chối ở máy khác; trước 28/10/2026 là ✗) / LibreOffice | cả hai |
| `[2]` Excel đầu vào | `--moi` bắt buộc (thiếu → ✗ `--moi: bắt buộc cho luồng Excel`); `--cu`, `--da-xu-ly` (+ `--da-xu-ly-sheet`) tùy chọn — mở được, đủ cột, số dòng | bỏ (có `--moi/--cu/--da-xu-ly` → ⚠ không thuộc luồng, bỏ qua) | như trước |
| `[3a]` Sắp xếp, `[3]` Hồ sơ quét | bỏ (có `--incoming/--sap-xep` → ⚠ bỏ qua) | `--incoming` bắt buộc (thiếu → ✗ `--incoming: bắt buộc cho luồng hồ sơ quét`): tên file, file nằm nhầm thư mục hồ sơ, hồ sơ đủ GCN + GT, **PDF không mở được** (⚠ nêu tên + lý do, không tính mã hồ sơ / số trang; kiểm bằng `ingest.inspect_pdf` như tiếp nhận Bước 4 — pypdf đếm trang + pdfium dựng ảnh trang; trước 29/10/2026 PDF hỏng bị bỏ im lặng hoặc báo ✓ rồi Bước 4 dừng giữa phiên, rà soát T8-901), số trang, ước thời gian OCR; trong bộ chạy kho thêm ⚠ file/thư mục trùng tên trong cùng thư mục trên kho (`kho/kiem_tra.ban_trung` — app chỉ đọc bản tạo sớm nhất) | như trước |
| `[4]` Đầu ra | mã phiên ✗ khi `phan_loai/` hoặc `bieu_mau/` đã có dữ liệu; in dòng sổ theo dõi, dung lượng, phiên đã có | mã phiên ✗ khi đã có kết quả OCR (`ho_so/`, manifest, `ra_soat.xlsx`, `bao_cao/`… — đúng tập Bước 4 từ chối) kèm gợi ý "tích Ép chạy lại ở Bước 4 hoặc chọn mã khác"; không in dòng sổ theo dõi | mã phiên ✗ khi có bất kỳ kết quả nào |

- Mã thoát 1 nếu có lỗi chặn (✗), 0 khi chỉ có cảnh báo (⚠).
- `--sap-xep` (chỉ dòng lệnh; trên giao diện việc này do Bước 4 làm — ô *Tự xếp hồ sơ vào thư mục riêng*) **di chuyển** PDF rời trong `--incoming` vào `<Mã>/<Mã>-GCN.pdf`, `<Mã>-GT.pdf` (`ingest.sap_xep_ho_so`: giữ tên, không ghi đè, tên sai để nguyên); đây là việc duy nhất Bước 0 ghi vào đĩa.
- Chạy qua bộ chạy kho (`--incoming kho:…`): dời ngay trên kho Drive (`kho/sap_xep.py`), không chỉ bản kéo về; cây vừa có người tải lên ngoài app máy này (5 phút) thì chưa sắp, cây đổi giữa lúc dời thì dừng — xem [kho-drive.md](kho-drive.md) mục 7.2.
- `scripts/tinh_trang.py` gợi ý lệnh Bước 0 cũng kèm `--luong`.

---

## 2. Bước 1 — gộp, lọc, phân loại

```bash
python -X utf8 scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>"
```

Tham số:

- `--moi` bắt buộc (ưu tiên khi trùng khóa); `--cu`, `--da-xu-ly` tùy chọn (bỏ thì bỏ qua bước gộp / lọc đã xử lý, có cảnh báo); `--da-xu-ly-sheet` (mặc định `BIEU 01`); `--out-dir`, `--log-dir`.
- **Không có đường dẫn mặc định** — mỗi tổ truyền bộ file của mình.

Kết quả:

- `data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` (chạy trên kho: lên kho thành Google Sheet đã chuẩn hóa — [kho-drive.md](kho-drive.md) mục 6): các sheet `TỔNG HỢP`, `Đất ở - Có chủ`, `Đất ở - Chưa có chủ`, `NN - Có chủ`, `NN - Chưa có chủ`, `Đất UBND` (tách riêng), `Đất khác`, `Cần rà soát`, `Khác biệt trùng khóa`, `Đã xử lý - loại`.
- Log: `data/<địa bàn>/dot/<mã phiên>/phan_loai/phan_loai.json`.
- Số in ra là số thửa (không tính 2 dòng tiêu đề).
- **Tên người dùng nhìn thấy: `<phường/xã> phân loại đất`** (người dùng chốt 30/10/2026, mọi địa bàn): tên Google Sheet trên kho (ví dụ *Cẩm Lý phân loại đất*, *Việt Yên phân loại đất*) và tên file khi bấm **⬇ Tải về** (`… phân loại đất.xlsx`). Tên nội bộ giữ `PHAN_LOAI_DAT.xlsx` (`config.PHAN_LOAI_FILE`: file trên máy, đường dẫn logic trên kho) nên Bước 2, Sổ theo dõi, trang Bản đồ, báo cáo ngày và bộ chạy kho không đổi. Một hàm cho kho và giao diện, `config.ten_phan_loai(địa bàn, tdp_ds)`, ra cùng một chữ trên mọi máy: (1) phường/xã sau sáp nhập trong bảng tra địa chỉ 2 cấp (`DIA_CHI_2_CAP_XLSX`, đi theo mã nguồn) trùng tên thư mục địa bàn khi bỏ dấu, bỏ tiền tố *Phường* / *Xã* / *Thị trấn* (`viet_yen` → *Việt Yên*); (2) TDP của phiên (`phan_loai.json` `tdp`) trùng tên thư mục khi bỏ dấu — xã 2 cấp, TDP *Cẩm Lý* là cả xã `cam_ly`; (3) tên thư mục (`cam_ly`). Không lấy `data/cau_hinh.json["ten_dia_ban"]` (chỉ máy tạo địa bàn có — bài học RV-2). Cách đặt tên trên Drive: [kho-drive.md](kho-drive.md) mục 6.

Quy tắc đã chốt:

- Khóa chuẩn hóa `47` = `47.0` = `'047'`.
- Có chủ / UBND xét theo cột **Tên chủ** (tổ ghi) trước, trống hoặc không có cột thì theo **Thông tin chủ** (BĐĐC); cả hai cột giữ trong kết quả và sổ theo dõi.
- Sheet tổng không có cột "Đã thu hồi" thì ghép cờ từ sheet con cùng file theo khóa.
- Đối chiếu đã xử lý theo cột *Số hiệu tờ / Số thứ tự thửa trên bản đồ địa chính*.
- Mã ghép (`ODT+CLN`) phân loại theo mã đầu và đưa vào `Cần rà soát`.
- Excel đọc bằng openpyxl; `.xls/.ods` hoặc `.xlsx` có công thức chưa lưu giá trị được LibreOffice chuyển/tính lại vào thư mục tạm `%TEMP%\gtdd_xlsx_*` — xóa ngay sau khi nạp (bản chuyển đổi có tên chủ, CCCD; trước 29/10/2026 nằm lại mãi, rà soát T4-111). File gốc không đổi; log ghi `doc_bang`. Mỗi tiến trình một hồ sơ LibreOffice `data/_he_thong/libreoffice/p<pid>/` (Bước 1 chuyển .xls đúng lúc báo cáo ngày / Bước 5 chạy LibreOffice không giẫm nhau — T4-110); LibreOffice không ra file thì ✗ kèm mã thoát và cách xử lý. Đầu ra của soffice đọc theo bảng mã ANSI của Windows với `errors='replace'` (`excel_io.chay_soffice`, cả tính lại báo cáo Bước 5): đường dẫn có dấu không còn làm log có traceback `_readerthread` / `UnicodeDecodeError`; soffice lỗi → `LibreOffice không chuyển được <file> — chạy lại; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy trong Task Manager, hoặc mở file bằng Excel, Lưu dưới dạng .xlsx rồi chạy lại. Chi tiết: mã thoát …` thay `AttributeError` (29/10/2026, rà soát T4-208).
- `PHAN_LOAI_DAT.xlsx` ghi qua `PHAN_LOAI_DAT.<pid>.tmp` rồi đổi tên: chạy lại cùng phiên rồi Dừng giữa pha xuất thì kết quả cũ còn nguyên (trước 29/10/2026 file 0 byte — rà soát T1-304).
- **Chuẩn hóa Unicode NFC ở biên đọc (28/10/2026)**: mọi ô chuỗi đọc từ Excel (`read_two_row_header_sheet`, file đã xử lý), tên sheet `--da-xu-ly-sheet`, `--tdp` (gộp khoảng trắng) và mã phiên (`config.thu_muc_dot`) về dạng NFC — dấu gộp — và bỏ khoảng trắng hai đầu (`config.nfc` / `nfc_o`); ô số giữ kiểu. File Cẩm Lý 28/10/2026 có 11 ô gõ dấu tổ hợp (NFD: chữ rời + dấu): trước đó hai file gộp ghi `Khác biệt trùng khóa` giả (`'Phạm Văn Sắc' ≠ 'Phạm Văn Sắc'`) và Bước 2 báo xung đột giả. Giá trị ghi ra `PHAN_LOAI_DAT.xlsx` từ nay là NFC (nhìn giống hệt nguồn).

---

## 3. Bước 2 — sổ theo dõi

```bash
python -X utf8 scripts/2_gcn_tracker.py --input "data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx"
```

- `--tracker <file>`: ghi vào sổ theo dõi khác thay cho `theo_doi/THEO_DOI_GCN.xlsx` của địa bàn (mặc định; giao diện luôn dùng mặc định).
- Tạo/cập nhật `data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx` (sheet `THEO DÕI`, `Xung đột nguồn`, `HƯỚNG DẪN`; chạy trên kho: Google Sheet ghi theo dòng — [kho-drive.md](kho-drive.md) mục 6).
- Cột xanh A–M từ Bước 1 (gồm TDP, Tên chủ, Thông tin chủ); cột vàng N–AI nhập tay với dropdown; cột `Kiểm tra` là công thức cảnh báo.
- Chạy lại: giữ mọi dòng cũ, thêm thửa mới theo khóa, thửa biến mất/đổi nguồn ghi `Xung đột nguồn` — mỗi lần chạy là một phiên (một TDP) nên dòng thuộc TDP khác không bị coi là mất nguồn; dòng cũ chưa có TDP được điền từ nguồn.
- Đổi nguồn xét trên 5 cột `Loại đất`, `Mã loại đất`, `Diện tích`, `Tên chủ`, `Thông tin chủ`, so sau khi bỏ khoảng trắng đầu cuối, bỏ `.0` của số và **chuẩn hóa Unicode NFC**: tên gõ dấu tổ hợp (chữ rời + dấu, gặp 4 ô ở file Cẩm Lý 28/10/2026) không bị báo khác với tên gõ dấu gộp. Từ 28/10/2026 nguồn (`read_source`) và sổ (`read_existing`, sổ .xlsx trên kho) đọc vào đều đã NFC + bỏ khoảng trắng hai đầu (`nfc_khung`; Google Sheet đã NFC sẵn qua `kho/kieu.chuoi`), nên **giá trị ghi vào sổ là dạng NFC** — ô gõ dấu rời trong nguồn hay sổ được ghi lại bằng dấu gộp, nhìn giống hệt; `chuan_so` giữ làm lớp phòng thủ cho dữ liệu đưa thẳng vào `merge()`.
- Dòng sổ thuộc TDP khác đợt đang chạy xét bằng khóa `config.chuan_tdp` (NFC, gộp khoảng trắng, không phân biệt hoa/thường) — TDP gõ `BÍCH ĐỘNG` hay dấu rời vẫn là một TDP.
- Cột `Kiểm tra` là công thức Excel / Sheets so chuỗi thô: ô gõ dấu rời ngay trong Excel có thể không bị công thức bắt nhưng `check_rules` của giao diện (đã chuẩn hóa) vẫn cảnh báo — chấp nhận, không sửa công thức.
- Sao lưu ở `data/<địa bàn>/theo_doi/sao_luu/` (`THEO_DOI_GCN_<ngày>_<giờ>_<micro giây>.xlsx`, cả bản trên kho — hai lần trong một giây không đè nhau, rà soát RV-5).
- Dòng nguồn không có `Mã tờ-thửa` (Bước 1 giữ dòng thiếu số tờ / số thửa ở bốn sheet và sheet `Cần rà soát`, dòng Tổng gõ tay) bị bỏ, log in `⚠ Bỏ n dòng thiếu Mã tờ-thửa …` — không vào sổ. Lọc bằng `fillna('')` rồi so chuỗi rỗng: pandas 3 `astype(str)` giữ NaN (không còn ra chuỗi `'nan'`), trước 29/10/2026 dòng thiếu khóa lọt vào sổ thành dòng Mã tờ-thửa trống và log báo "0 khóa lặp" giả.
- Ghi sổ (chế độ máy): `write_tracker` dựng cả sổ rồi ghi file tạm riêng trong `theo_doi/` (`THEO_DOI_GCN.<ngẫu nhiên>.tmp`) và `os.replace` — bị Dừng (`taskkill /F`) / mất điện giữa lúc ghi thì sổ cũ còn nguyên (trước đây `wb.save` thẳng nên sổ còn 0 byte). `main` nhớ dấu sổ lúc đọc (`dau_so`: mtime ns, cỡ, id file); ngay trước khi đổi tên mà dấu khác (trang Sổ theo dõi vừa lưu, Excel ghi, Bước 2 khác) thì không ghi (`SoDaDoi`), in `⚠ Sổ theo dõi vừa được ghi ở nơi khác … — đọc lại sổ, ghép lại` rồi đọc lại, sao lưu, ghép lại; ba lần liền vẫn đổi thì dừng `✗ Sổ theo dõi liên tục bị ghi ở nơi khác …`, chưa ghi gì. Trang Sổ theo dõi kiểm cùng dấu ngay trước khi đổi tên ([giao-dien.md](giao-dien.md) mục 5) nên hai bên không đè ô của nhau dù Bước 2 chạy từ dòng lệnh hay app khác (rào runner của trang chỉ thấy Bước 2 trong cùng app).

---

## 4. Bước 3 — đơn Word

```bash
python -X utf8 scripts/3_generate_forms.py --dot <mã phiên>
```

- `--dot` luôn truyền (giao diện luôn truyền): thiếu thì mã phiên lấy theo giờ chạy (`YYYYmmdd_HHMMSS`) — mỗi lần một thư mục phiên mới, như Bước 1. `--tracker <file>`: đọc sổ theo dõi khác (mặc định `theo_doi/THEO_DOI_GCN.xlsx` của địa bàn); `--out-dir <thư mục>`: ghi đơn ra thư mục khác thay cho `dot/<mã phiên>/bieu_mau/` (đơn cũ vẫn dời sang `_cu_<giờ>/` của thư mục đó).
- Điều kiện: Xác minh chủ = Đã xác minh, Tình trạng cấp GCN = Chưa cấp, Đồng sử dụng = Không, đủ chủ/CCCD/địa chỉ/tờ/thửa/diện tích/địa chỉ thửa/mã loại đất; đất ở phải là `ONT`/`ODT`, mục đích in `Đất ở (<mã>)`.
- Nông nghiệp gom theo số CCCD: một thửa → mẫu đơn thửa, nhiều thửa → mẫu nhiều thửa.
- Tên file: `Don_<tên chủ>_To<tờ>_Thua<thửa>.docx` (đất ở, NN một thửa), `Don_<tên chủ>_<n>_thua.docx` (NN nhiều thửa). Hai chủ cùng tên khác CCCD ra cùng tên file (cùng số thửa) thì đơn sau thêm `_<4 số cuối CCCD>` (vẫn trùng thì `_2`, `_3`…), log in `⚠ <tên>: hai chủ cùng tên khác CCCD trùng tên đơn — đơn sau ghi là …` (`ten_rieng`); trước 29/10/2026 đơn sau đè đơn trước mà log vẫn đếm đủ.
- Địa danh dòng ký `{{DIA_DANH}}` = `config.DIA_DANH_KY` ("Việt Yên"); (bản mẫu gốc trước khi thêm placeholder không còn sao lưu riêng sau khi dọn dữ liệu 24/10/2026).
- Không tự điền thời điểm/nguồn gốc/thời hạn.
- Chạy trên kho: đọc thẳng Google Sheet sổ theo dõi.
- Lý do chưa tạo: `data/<địa bàn>/dot/<mã phiên>/bieu_mau/LY_DO_CHUA_TAO_<mã phiên>.xlsx` (chạy trên kho: thành Google Sheet).
- Đơn đã có trong `dat_o/`, `nong_nghiep_*/` mà lần chạy mới không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) được dời sang `bieu_mau/_cu_<giờ chạy>/<thư mục>/` — không xóa, thư mục đơn chỉ còn đơn đúng với sổ hiện tại (trước đây đơn cũ nằm lẫn); trên kho dời thẳng trên Drive, giữ ID file (bộ chạy không kéo đơn cũ về vùng tạm); `tinh_trang` không đếm thư mục bắt đầu bằng `_`.
- Đơn cùng tên đang có mà chữ (đoạn + ô bảng, bỏ ngày lập `ngày … tháng … năm …`) khác bản vừa sinh — thường là đơn đã sửa tay trong Word — được dời vào cùng `bieu_mau/_cu_<giờ chạy>/<thư mục>/` trước khi ghi đơn mới, log `↪ n đơn đang có khác bản vừa tạo (sửa tay trong Word?) dời sang …` (chốt 29/10/2026). Đơn không đổi (kể cả chỉ khác ngày lập vì chạy lại hôm khác) thì ghi lại tại chỗ, không dời. Chạy trên kho: bộ chạy không kéo đơn cũ về nên không so được — đơn trên Drive bị thay bằng bản mới (còn trong lịch sử phiên bản của Drive).

---

## 5. Bước 4 — tiếp nhận và OCR

```bash
python -X utf8 scripts/4_ocr_processor.py --don-vi "<tổ dân phố | phường/xã>" --engine llm --workers 4    # OCR theo đơn vị (giao diện)
python -X utf8 scripts/4_ocr_processor.py --don-vi "<tổ dân phố | phường/xã>" --ghi-de                    # Ép chạy lại cả đơn vị
python -X utf8 scripts/4_ocr_processor.py --source "data/<địa bàn>/dau_vao/ho_so_quet/" --dot <mã phiên> --engine llm --workers 4   # lệnh cũ
```

### OCR theo đơn vị (tổ dân phố / xóm, hoặc cả phường/xã)

Người dùng chốt 29/10/2026; giao diện luôn chạy kiểu này (người vận hành không gõ mã phiên hay tên bộ cho OCR nữa).

- **Đơn vị** = thôn / tổ đang chọn ở ô "Thôn / TDP" của thanh bên (địa bàn có `thon.json` — `config.doc_thon` — thì là thôn trong file, OCR không phụ thuộc Bước 1; "(cả xã)" khi đó chỉ để xuất báo cáo gom, Bước 4 khóa); chưa có `thon.json` mà ô là "(cả xã)" thì đơn vị là phường/xã: TDP trùng tên thư mục phường khi bỏ dấu nếu có (xã 2 cấp: TDP "Cẩm Lý" là cả xã `cam_ly`), không thì tên thư mục phường (`cam_ly`) — `config.don_vi_ocr(tdp, tdp_ds=…)`; cùng một tên trên mọi máy (30/10/2026, rà soát RV-2: trước đó lấy tên có dấu nhớ trong `data/cau_hinh.json` của từng máy, máy chỉ mở địa bàn từ kho ra `cam_ly` còn máy tạo địa bàn ra `Cẩm Lý` — hai thư mục nguồn cho một phiên). Tên kiểm bằng `config.loi_don_vi` (một tên thư mục Windows hợp lệ: không rỗng, không `/ \ : * ? " < > |`, không kết thúc bằng dấu chấm, không trùng CON / NUL / COM1…, có ít nhất một chữ / số).
- Mỗi đơn vị **một chỗ chứa hồ sơ** `dau_vao/ho_so_quet/<tên đơn vị>/<Mã>/` (`config.thu_muc_nguon_ocr`) và **một phiên OCR lâu dài** `dot/ocr_<tên bỏ dấu, chữ thường, khoảng trắng → _>` (`config.phien_ocr_cua`: "Bích Động" → `ocr_bich_dong`, "Phường Cẩm Lý" → `ocr_phuong_cam_ly`) — một hàm duy nhất cho giao diện, Bước 0, Bước 4 và bộ chạy kho. Hai tên chỉ khác dấu / ký tự (*Xuân Đông* / *Xuân Động*, *Tổ 1* / *Tổ-1*) ra cùng mã phiên nhưng hai thư mục nguồn: phiên thuộc đơn vị OCR trước (khóa `don_vi` trong `manifest.json`); `--don-vi` của đơn vị kia dừng NGAY ĐẦU, trước khi sắp nguồn hay *Ép chạy lại* dời gì — `✗ Phiên ocr_… đang là phiên OCR của đơn vị "…" — đơn vị "…" ra cùng mã phiên (tên chỉ khác dấu / ký tự) nhưng hồ sơ nằm ở thư mục khác: dừng, không OCR…` (`config.don_vi_khac_cua_phien`, so `chuan_tdp`; trên kho đọc manifest bộ chạy vừa kéo về); Bước 0 (trên máy) báo ✗ cùng ý; trang Chạy bước OCR cảnh báo vàng khi thấy tên trùng mã (rà soát RV-1, 30/10/2026).
- `--don-vi "<tên>"`: `--dot` và `--source` mặc định theo hai hàm trên (truyền thì dùng giá trị truyền). Mỗi lần chạy:
  - `[0]` sắp hồ sơ vào thư mục riêng (như `0_kiem_tra.py --sap-xep`; tắt bằng `--khong-sap-xep`), ghép ảnh chụp thành PDF (chế độ máy, `ingest.ghep_anh_cay` — mục *Ghép ảnh* dưới; log `✓ ghép N ảnh → <Mã> - GCN.pdf (K trang)` rồi `Đã ghép ảnh của H hồ sơ thành PDF …`) rồi liệt kê nguồn (`ingest.phan_tich_nguon`): tên sai in `⚠ bỏ qua <file>: <lý do>`, ZIP trong thư mục đơn vị không được đọc (`⚠ … ZIP trong thư mục đơn vị không được đọc — tải ZIP qua giao diện (tự giải nén…)`).
  - `[1]` đối chiếu theo Mã với hồ sơ **đã có JSON kết quả ở bất kỳ phiên nào của địa bàn** — phiên `ocr_<đơn vị>` hay phiên theo ngày làm trước đây (`config.ho_so_da_ocr`; máy: `dot/*/ho_so/<Mã>/<Mã>.json`, kho: vài lượt liệt kê theo lô, không tải gì; kết quả đã dời vào `_cu_<giờ>/` và hồ sơ lỗi không có JSON không tính) → `• N hồ sơ đã OCR ở phiên <phiên> — bỏ qua: …` — trừ hồ sơ **chưa OCR xong** ở chính phiên `ocr_<đơn vị>` (mục dưới) → `• N hồ sơ chưa OCR xong ở phiên <phiên> (còn trang chưa OCR được) — OCR lại cả hồ sơ: <Mã> (N trang, đã OCR lại K lần), …`. Hồ sơ đã OCR mà nguồn có PDF khác mọi bản đã OCR (thay file, thêm file) → `⚠ <Mã> đã OCR ở phiên <phiên> nhưng nguồn có PDF khác bản đã OCR (…) — bỏ qua, chưa OCR lại; muốn OCR lại cả đơn vị: "Ép chạy lại" (--ghi-de)` (so md5 của Drive trên kho; trên máy so cùng tên + cỡ + giờ sửa rồi sha256).
  - `[2]` tiếp nhận CHỈ hồ sơ chưa OCR / OCR lại vào `ho_so/` đang có của phiên (`ingest.ingest_bo_sung`), `[3]` OCR như thường (một hồ sơ lỗi không dừng lượt).
- **Ghép ảnh thành PDF** (02/11/2026, `ingest.ghep_anh_cay`; chế độ máy — trên kho ảnh bị từ chối `Ảnh chụp trên kho chưa được ghép thành PDF — ghép trên máy rồi tải PDF lên kho`): ảnh `.jpg .jpeg .png .tif .tiff` trong mỗi thư mục `<Mã>/` hợp lệ (`ma_tu_thu_muc`) — tên bắt đầu bằng `GCN` gộp thành `<Mã> - GCN.pdf`, bắt đầu bằng `GT` thành `<Mã> - GT.pdf`, không ghi loại gộp vào GCN; ảnh rời tên đủ `<Mã> - GCN 1.jpg` ở đâu cũng được gom theo mã + loại vào `<Mã>/`. Trang xếp theo tên, số so tự nhiên (`GCN 2` trước `GCN 10`); Pillow xoay theo EXIF, đổi RGB, `save_all`. PDF cùng tên đã có: cùng nội dung bỏ, khác thì hậu tố `(2)` (như `_dat_file`). Ảnh gốc dời vào `<Mã>/_anh_da_ghep/` (không xóa); `phan_tich_nguon` / `build_manifest` bỏ qua thư mục đó. Ảnh rời trong thư mục đơn vị không rõ mã → `sai` với lý do `Ảnh không rõ mã hồ sơ — đặt ảnh trong thư mục <Mã>/ hoặc đặt tên "<Mã> - GCN 1.jpg" / "<Mã> - GT 1.jpg"`. Tải lên qua giao diện (`ingest.luu_tai_len`) ghép ngay các thư mục vừa nhận; `config.tinh_trang_don_vi()['anh']` đếm ảnh sẽ ghép cho khung *Sẵn sàng?*.
  - `[4]` gộp `manifest.json` (mục cũ giữ, thêm mục mới, khóa `don_vi`, `lan_chay`) và `tong_ket.json` (theo file / hồ sơ tính lại từ manifest gộp, số trang và số dòng = cũ + lần này, trừ kết quả cũ của hồ sơ OCR lại; giờ OCR cộng dồn; `ho_so_chua_xong` {Mã: số trang chưa OCR được} và `ocr_lai` {Mã: {`lan`, `id_dau`, `id_cuoi`}} — mục dưới), ghi nguyên tử TRƯỚC khi đụng bảng.
  - `[5]` **nối** dòng của hồ sơ mới vào cuối MỌI bảng rà soát của phiên (`ra_soat.xlsx`, `ra_soat_moi_*`; trên kho Google Sheet qua `Bang.them_dong`) — dòng cũ, giá trị người kiểm đã sửa, trạng thái, ghi chú giữ nguyên; ID đã có thì bỏ (chạy lại không nhân dòng); xlsx sao lưu vào `log/sao_luu_ra_soat/` trước khi ghi (`review.noi_review` / `review.noi_ra_soat_sheets`); tab "File bỏ qua" và "Hồ sơ" dựng lại theo manifest gộp. Bảng đang mở trong Excel → `✗ <bảng>: chưa nối được (…) — đóng file trong Excel rồi bấm OCR mới lần nữa` (kết quả OCR đã lưu; lần sau chỉ nối dòng còn thiếu).
- Hồ sơ lỗi khi OCR (không có JSON) được OCR lại ở lần bấm sau; dòng chờ "Chưa OCR xong" của phiên theo đơn vị mang ID `<Mã>#0` (`review.id_cho_loi`) để không trùng dòng máy đọc `<Mã>#1…`, và tự đặt *Loại bỏ* (ghi chú "Đã OCR lại lúc …") khi hồ sơ đã có JSON — xét MỌI hồ sơ có JSON ở phiên mà bảng còn dòng `<Mã>#0` "Chưa kiểm", không chỉ mã trong `ho_so_loi` của `tong_ket.json` cũ: lần OCR lại thành công mà nối bảng hỏng (Excel đang mở, lỗi Sheet) thì `tong_ket` đã bỏ mã đó, lần sau vẫn đặt được (rà soát RV-8, 30/10/2026). Trên kho, hồ sơ sắp OCR lại mà phiên đã có thư mục `ho_so/<Mã>/` trên Drive (lần lỗi trước bộ chạy đã đẩy bản sao PDF / ảnh trang dở) → dời thư mục đó vào `dot/<mã>/_cu_<giờ>/ho_so/` trước khi OCR (`⚠ N hồ sơ chưa có kết quả nhưng đã có thư mục trên kho (lần trước lỗi khi OCR): … — dời vào …`; `doi_ho_so_do_dang_tren_kho`): bộ chạy không kéo thư mục đó về nên trước đây PDF vừa thay trên Drive / ảnh dựng lại gặp bản cũ cùng tên → sinh bản `xung_dot`, tên chuẩn giữ bản cũ (rà soát RV-9). Phiên theo ngày (lệnh cũ) vẫn `<Mã>#1`.
- **Hồ sơ chưa OCR xong** (rà soát RV-4, người dùng chốt 30/10/2026: *OCR mới tự OCR lại hồ sơ chưa OCR xong vào cùng phiên*): hồ sơ có JSON ở CHÍNH phiên `ocr_<đơn vị>` mà còn ≥ 1 trang `status != ok` (hết hạn mức 9router, hết giờ chờ, lỗi nhà cung cấp, thiếu engine — `trang_chua_xong`). Lúc OCR, `tong_ket.json` ghi `ho_so_chua_xong` {Mã: số trang lỗi} (`gop_tong_ket`: OCR lại xong hẳn thì bỏ, vẫn lỗi thì giữ; hồ sơ bù từ JSON tính từ JSON; `--chi-tao-ra-soat` tính lại từ JSON) — Bước 4, *Sẵn sàng?* (`config.tinh_trang_don_vi``["chua_xong"]`) và Bước 0 biết hồ sơ nào chưa xong mà không đọc JSON (trên kho: bộ chạy đã kéo `tong_ket`, giao diện đọc `tong_ket` một lần, nhớ 60 s). OCR mới (không cần cờ) OCR lại **cả hồ sơ** cùng lượt với hồ sơ mới, với mọi PDF hiện có trong thư mục nguồn (thay / bổ sung PDF thì dùng bản mới, không cảnh báo "PDF khác"; trên kho kéo PDF nguồn như hồ sơ mới): đọc JSON cũ (trên kho một lượt đọc mỗi hồ sơ), dời `ho_so/<Mã>/` cũ vào `dot/ocr_<đơn vị>/_cu_<giờ>/ho_so/<Mã>/` (máy: `os.replace`, không dời được — file đang mở — thì `⚠ … chưa OCR lại hồ sơ này`; kho: `doi_ho_so_do_dang_tren_kho`, không sinh `xung_dot`), bỏ mục manifest cũ của hồ sơ. Dòng máy đọc mới **đánh số tiếp** sau số lớn nhất đã dùng (`<Mã>#3`, `#4` sau `#1`, `#2`), JSON mới ghi `id_dau` (`process_ho_so(…, id_dau)`; `--phan-tich-lai` giữ số). Bảng rà soát (xlsx và Google Sheet): dòng máy đọc cũ (`<Mã>#n`, n < `id_dau` của JSON hiện hành) còn *Chưa kiểm*, không ghi chú và ô dữ liệu bằng giá trị máy đọc cũ (`review.da_ra_soat`) → *Loại bỏ* + ghi chú "Đã OCR lại lúc …"; dòng cũ người kiểm đã đổi trạng thái / sửa / ghi chú, **hoặc không còn giá trị máy đọc cũ để so** (giá trị máy đọc chỉ có trong JSON cũ đọc ở lượt dời nó vào `_cu_`: dòng của lần OCR lại trước nữa, lần trước bị Dừng / nối bảng hỏng — `da_ra_soat(…, may=None)` coi là đã rà soát, không đoán; rà soát R4-1, 30/10/2026: trước đó chỉ xét trạng thái + ghi chú nên dòng người kiểm đã gõ tay giá trị mà vẫn *Chưa kiểm* bị đặt Loại bỏ, Bước 5 không xuất) → giữ nguyên, log `⚠ <bảng>: N dòng cũ của hồ sơ OCR lại đã có người rà soát (…) hoặc không còn giá trị máy đọc cũ để so — giữ nguyên: …`; trên Google Sheet đặt Loại bỏ kèm kỳ vọng cả dòng đã đọc (trạng thái, ghi chú, mọi ô dữ liệu — `upsert_theo_khoa(…, ky_vong_ca_dong=True)`): người kiểm sửa ô nào trên trình duyệt giữa lúc bộ chạy đọc và ghi thì dòng đó giữ nguyên, báo cùng câu ⚠ (rà soát R4-4); xét hồ sơ trong `ocr_lai` có dòng mới vào bảng ở lượt đó — OCR lần này, hoặc bù từ JSON (như RV-8: lần OCR lại xong mà nối bảng hỏng thì lần sau vẫn bù dòng mới — `ma_co_dong_may(…, tu=)` không tính dòng cũ; dòng cũ khi đó không còn giá trị máy đọc để so nên giữ + ⚠); hồ sơ đã xong từ trước không đọc lại bảng. **Số ID dòng đầu** của MỌI hồ sơ được OCR ở phiên theo đơn vị (mới hay OCR lại) = số lớn nhất đã dùng cho mã đó + 1, lấy từ ID máy đọc `<Mã>#<n>` đang có trong mọi bảng rà soát của phiên (xlsx / Google Sheet — đọc một lượt trước khi dời / OCR; không đọc được xlsx → `✗ Không đọc được bảng rà soát … — đóng file trong Excel …; chưa OCR gì`), `ocr_lai.id_cuoi` và JSON cũ; không có gì thì 1 (rà soát R4-2, 30/10/2026): Dừng sau khi `ho_so/<Mã>/` cũ đã dời vào `_cu_` mà trước khi ghi JSON (lần sau hồ sơ thành "chưa OCR"), hay hồ sơ tạm ra khỏi manifest (mọi PDF bị thay bằng file hỏng — `ocr_lai` không còn bị lọc mất), cũng không đánh số lại từ `#1` — trước đó dòng mới trùng ID dòng cũ, hàm nối bỏ hết (`thêm 0 dòng`), `tong_ket` coi như xong mà bảng giữ dòng "Chưa OCR xong"; hồ sơ như vậy cũng ghi vào `ocr_lai` để dòng cũ của nó xét như trên. Cuối log `✅ HOÀN THÀNH OCR ĐƠN VỊ …: K hồ sơ mới, C hồ sơ OCR lại` và `OCR lại C hồ sơ chưa OCR xong: X xong hẳn, Y vẫn còn trang chưa OCR được (<Mã>: N trang, đã OCR lại K lần; …) — lần sau bấm OCR mới sẽ thử lại`. Trang luôn lỗi (nhà cung cấp từ chối) thì lần bấm nào cũng thử lại — chấp nhận tốn hạn mức, không tự ngừng; `ocr_lai.lan` đếm số lần. Mỗi lần thử lại nối thêm một loạt dòng "Chưa OCR xong" mới của hồ sơ đó (loạt cũ chưa ai đụng tự *Loại bỏ*, loạt người kiểm đã sửa giữ + ⚠): trước Bước 5 người kiểm giữ một loạt, đặt *Loại bỏ* cho loạt thừa; muốn thôi thử lại hẳn thì tách hồ sơ đó khỏi thư mục nguồn của đơn vị (`dau_vao/ho_so_quet/<đơn vị>/<Mã>/`; kho: quản trị dời trên Drive) — Bước 4 chỉ xét hồ sơ có trong nguồn, *Sẵn sàng?* cũng thôi đếm nó; kết quả đã có của nó vẫn ở phiên (rà soát R4-5, không đổi hành vi, không thêm nút). Câu ✗ HẾT HẠN MỨC / "N trang chưa OCR được" và ghi chú `_loi_note` của phiên theo đơn vị: chờ hạn mức mở lại rồi bấm **OCR mới** lần nữa — chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ tốt và bảng đã rà soát giữ nguyên (phiên theo ngày / lệnh cũ giữ lời "mã phiên mới"). Hồ sơ đã OCR ở phiên cũ theo ngày vẫn bỏ qua (người dùng chốt "phiên cũ theo ngày để nguyên"). Bước 5: dòng *Loại bỏ* không vào báo cáo, dòng mới vào; dòng cũ giữ lại mà không *Loại bỏ* thì xuất cùng dòng mới và Bước 5 báo `⚠ N dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất (…)`. Trước 30/10/2026 hồ sơ có trang lỗi tính là đã OCR — OCR mới bỏ qua, chỉ còn Ép chạy lại cả đơn vị hay lệnh cũ không `--don-vi` (`LENH_OCR_LAI_RIENG`, nay đã gỡ).
- Lần trước bị ngắt sau khi OCR (có JSON) mà chưa kịp ghi manifest / tong_ket / nối bảng → hồ sơ đó coi là đã OCR (không OCR lại) nhưng mục manifest và dòng bảng được bù từ JSON (`⚠ N hồ sơ có JSON mà manifest chưa có … — bù từ JSON`, `(bù N hồ sơ có JSON mà bảng chưa có dòng)`). Cả hồ sơ OCR lại: `tong_ket` cũ còn ghi hồ sơ trong `ho_so_chua_xong` mà JSON hiện có đã đủ trang (lần OCR lại xong rồi mới bị Dừng) → đọc JSON ở `[1]`, không OCR lại (không tốn hạn mức), log `• N hồ sơ đã OCR lại xong ở lần chạy trước (dừng trước khi ghi tổng kết) — không OCR lại: …`, bỏ khỏi `ho_so_chua_xong`, ghi `ocr_lai` theo `id_dau` của JSON, dòng của nó bù từ JSON nếu bảng chưa có, dòng cũ xét như trên (rà soát R4-3). Số dòng / trang trong `tong_ket` của hồ sơ bị ngắt giữa chừng có thể lệch (chỉ để hiển thị — không có số theo từng hồ sơ để trừ đúng phần của lần bị ngắt).
- `--ghi-de` (giao diện: *Ép chạy lại*): dời kết quả cũ của phiên `ocr_<đơn vị>` vào `_cu_<giờ>/` như mục dưới rồi OCR lại MỌI hồ sơ của đơn vị (kể cả hồ sơ đã OCR ở phiên cũ theo ngày — phiên cũ để nguyên, vẫn mở được ở Rà soát, Bước 5). Nguồn trống thì không dời gì.
- Không có hồ sơ mới và phiên chưa có gì → `✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị …; tải hồ sơ vào … rồi chạy lại)` (có hồ sơ đã OCR mà PDF khác thì cùng dòng thêm `; N hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)`); phiên đã có thì vẫn chạy `[4]`/`[5]` để bù phần thiếu, không OCR gì. Kiểm 9router chỉ khi có hồ sơ cần OCR.
- `--don-vi` chỉ chạy một máy: đi cùng `--che-do` / `--tham-gia` → `✗ --don-vi (OCR theo đơn vị) chỉ chạy một máy…`. Đi cùng `--chi-tao-ra-soat` / `--phan-tich-lai` thì chỉ dùng để suy mã phiên.
- Lệnh cũ `--dot X --source Y` (không `--don-vi`) giữ hành vi cũ: phiên đã có kết quả thì `✗ Đã có kết quả OCR cho phiên …` trừ khi `--ghi-de` — script cũ chạy lại không bị nối dòng ngoài ý muốn. Thiếu cả hai → `cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>`.
- Trên kho Drive (bộ chạy, không truyền `--source`): nguồn sắp và liệt kê ngay trên Drive, chỉ kéo PDF của hồ sơ chưa OCR về vùng tạm; kế hoạch bộ chạy và tải lên từ trình duyệt — [kho-drive.md](kho-drive.md) mục 6.6 và 8.3.

### Giới hạn cần biết

- OCR chỉ hỗ trợ; "Đủ C, D, I, J" nghĩa là đủ bốn trường, không xác nhận đúng pháp lý. Người kiểm đối chiếu ảnh trước khi xuất báo cáo.
- Thẻ CCCD chụp mờ/nghiêng, số in dọc trên bìa đỏ GCN cũ, chữ viết tay quá xấu: LLM đọc tốt hơn Tesseract nhiều nhưng vẫn phải kiểm.
- Chủ ghi trên GCN mà không có thẻ trong hồ sơ → dòng "Trên GCN, thiếu GT" (thiếu J), tô vàng trong báo cáo.

### Tham số và chế độ chạy

- Nhiều máy cùng một phiên (chỉ trên kho Drive, qua `chay_tren_kho.py`): một máy `--che-do tiep-nhan --source kho:dau_vao/ho_so_quet/<bộ>`, rồi mỗi máy có 9router `--tham-gia --engine llm --workers N`; máy xong cuối tự tổng hợp (hoặc `--che-do tong-hop`, `--cho-phep-thieu` khi còn hồ sơ chưa OCR) — [kho-drive.md](kho-drive.md) mục 7. `--tham-gia` tự đẩy từng hồ sơ nên tự kiểm dung lượng kho trước mỗi hồ sơ mới: kho ≥ 95 % thì dừng, không nhận thêm (`✗ Kho gần đầy … KHÔNG đẩy (kho từ 95%); máy này dừng…`, mã 1; hồ sơ đã xong vẫn trên kho — [kho-drive.md](kho-drive.md) mục 4.5).
- `--source`: ZIP hoặc thư mục; trong thư mục PDF rời xử lý trước rồi tới từng ZIP (ZIP có đường dẫn tuyệt đối, `..`, symlink, zip bomb bị từ chối). `--dot` phải mới, hoặc `--ghi-de` (giao diện: *Ép chạy lại*): kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) được chuyển vào `dot/<mã>/_cu_<thời gian>/` sau khi nguồn đã kiểm tra, không xóa (qua bộ chạy kho: dời ngay trên Drive, từ chối khi máy khác còn đang OCR hồ sơ của phiên; máy `--tham-gia` đang chờ giữa hai vòng không giữ khóa nên không chặn được — khi tỉnh nó kiểm lại manifest và tự dừng, không ghi vào kết quả cũ). `--chi-tao-ra-soat` chỉ dựng `tong_ket.json` (thiếu do OCR ngắt) khi mọi hồ sơ trong manifest đã có JSON; hồ sơ lỗi ghi trong `tong_ket.json` (`ho_so_loi`) vẫn có dòng "Chưa OCR xong" trong bảng dựng lại. `manifest.json`, `tong_ket.json` và `ho_so/<Mã>/<Mã>.json` (cả khi *Chỉ tạo lại bảng rà soát* ghi lại) ghi qua `<tên>.tmp` rồi đổi tên (`ghi_json`): ngắt giữa lúc ghi không để lại JSON cụt mà phiên vẫn bị coi là xong, không mất văn bản OCR của hồ sơ (rà soát T8-202 / RV-6, 29/10/2026).
- **Một hồ sơ lỗi không dừng cả phiên** (chế độ một máy, 29/10/2026, rà soát T3-206 / T8-201 — như `--tham-gia`): `process_ho_so` của một hồ sơ ném lỗi (PDF pdfium không mở, ảnh hỏng, lỗi lập trình…) → dòng `✗ [i/N] <Mã>: lỗi khi OCR — <lỗi>`, OCR tiếp hồ sơ khác; bảng rà soát có một dòng phân loại **Chưa OCR xong** (đỏ) cho hồ sơ đó, `tong_ket.json` ghi `ho_so_loi` {mã: lỗi}; dòng tổng kết `✅ HOÀN THÀNH OCR — N HỒ SƠ LỖI, CHƯA OCR` rồi `✗ N hồ sơ lỗi khi OCR (…)`, mã thoát 1. Các hồ sơ khác rà soát được ngay; hồ sơ lỗi sửa / xin lại PDF rồi chạy riêng với mã phiên mới (đặt *Loại bỏ* cho dòng Chưa OCR xong ở phiên này). Trước đó lỗi lọt khỏi `main()`: không có `ra_soat.xlsx` / `tong_ket.json`, chạy lại bị "Đã có kết quả OCR", chỉ còn Ép chạy lại OCR lại tất cả. Chạy song song mà một tiến trình con bị ngắt (thiếu RAM, sập bản địa) thì pool vỡ và mọi hồ sơ còn chờ / đang chạy cùng ném `BrokenProcessPool`: các hồ sơ đó ghi lỗi `POOL_VO` ("tiến trình con bị ngắt … thường không phải lỗi file"), dòng *Chưa OCR xong* và câu ✗ cuối khuyên giảm `--workers` (*Hồ sơ xử lý song song*) rồi chạy lại với mã phiên mới thay vì sửa / xin lại PDF (rà soát RV-2). Tiếp nhận (`ingest.inspect_pdf`) mở PDF bằng cả pypdf và pdfium nên PDF pdfium không mở được thành `loi` ngay (tab file bỏ qua), không tới bước OCR.
- **Log Bước 4 gọn** (người dùng báo 31/10/2026 — một lần chạy 366 hồ sơ in ~400 dòng cảnh báo tiếp nhận, mỗi trang lỗi một dòng ✗ cắt ngang chữ, không câu chung khi gần mọi trang lỗi HTTP 503). Chỉ đổi cách in, trừ ngừng sớm khi tài khoản 9router mất đăng nhập:
  - `[0]` sắp xếp và `[2]` / `[1]` tiếp nhận: `gom_canh_bao` gom theo loại (`LOAI_CANH_BAO`) — mỗi loại một dòng "<⚠|ℹ> <số> <mô tả>: <tối đa 5 ví dụ> (+N) — <cách xử lý>", cặp / nhóm file (cảnh báo gắn vào mỗi file của nhóm) đếm một lần, "trùng nội dung ở các mã hồ sơ khác nhau" là `ℹ` (thường một người nhiều GCN), câu lạ gom theo đúng câu. Bản đầy đủ: cảnh báo tiếp nhận ở manifest → sheet *File bỏ qua - cảnh báo* của bảng rà soát (log in dòng nhắc); cảnh báo sắp xếp / liệt kê nguồn → `dot/<phiên>/log/canh_bao_tiep_nhan_<giờ>.txt` (UTF-8 có BOM, đẩy lên kho cùng phiên; ghi khi phiên đã có thư mục hoặc sắp OCR — phiên chưa có thư mục mà không có hồ sơ mới thì in đủ danh sách vào log thay vì tạo thư mục phiên).
  - `[3]` OCR: `process_ho_so` in "· <Mã>: N trang cần đọc (…)" (tổng trang cho khung log) và MỘT dòng `✗ <Mã>: K/N trang chưa OCR — <nguyên nhân>` cho cả hồ sơ (`dong_loi_ho_so`; nguyên nhân `llm_ocr.nguyen_nhan` / `mo_ta_nguyen_nhan`: hết hạn mức, tài khoản trong 9router mất đăng nhập, 9router lỗi máy chủ HTTP <mã>, hết giờ chờ / lỗi mạng, khóa sai, lỗi khác: <câu gọn>), trả thêm `stats["nguyen_nhan"]` {nguyên nhân: số trang} (cha lấy ra trước khi cộng; phiên nhiều máy thì nằm trong `_tk.json`, tổng hợp chỉ cộng số). Trang LLM không đọc được có một dòng "· <file> trang n: … ✗ LLM không đọc được — <nguyên nhân>" (gom trong khối hồ sơ).
  - Lỗi dồn dập (`CanhBaoDonDap`, chỉ chế độ một máy / theo đơn vị): trong 30 trang gần nhất ≥ 80 % cùng họ lỗi → MỘT dòng ✗, nhắc lại sau mỗi 50 hồ sơ. Quá tải (máy chủ 5xx / hết giờ chờ): `✗ 9router đang lỗi / quá tải: x/30 trang gần nhất … — bấm ⏹ Dừng, giảm "Hồ sơ xử lý song song" (ví dụ 4), kiểm dashboard 9router …, rồi bấm OCR mới lần nữa …`, không tự dừng. Tài khoản 9router mất đăng nhập: `✗ Tài khoản trong 9router mất đăng nhập: … ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt) …` — hủy hồ sơ chưa bắt đầu, mỗi hồ sơ đó thành hồ sơ lỗi `DUNG_SOM` (dòng chờ *Chưa OCR xong*, chưa có JSON nên lần OCR mới sau làm, mã thoát 1), một dòng `✗ Ngừng nhận hồ sơ mới: N hồ sơ chưa OCR (…)`.
  - Cuối `[3]`: `✗ N trang chưa OCR được — <nguyên nhân số trang, …> (dòng ✗ từng hồ sơ ở trên); … <cách theo nguyên nhân>, rồi bấm OCR mới lần nữa …` (hết hạn mức giữ câu `✗ HẾT HẠN MỨC 9router: N trang …`, thêm "theo nguyên nhân" khi có nhiều loại); dòng ⏱ của khối ✅ ghi `CHƯA OCR N trang (<nguyên nhân số trang>)`.
- Tên file: chuẩn `<Mã>-GCN.pdf` / `<Mã>-GT.pdf`; nhận cả `-`, `_`, khoảng trắng trước loại và hậu tố sau loại (`AN 708549-GCN_1.pdf`, `BB 144820-GCN thửa 221_1.pdf`, `BO130820 GT.pdf`) kèm cảnh báo; sai loại (`-GTN`, `-CT`) bị bỏ qua. PDF có thể nằm trong thư mục con theo hồ sơ (`<Mã>/`, do Bước 0 `--sap-xep` tạo); mã hồ sơ luôn lấy theo tên file, file nằm trong thư mục hồ sơ khác mã thì ghi cảnh báo trong manifest. Từ 29/10/2026 file **chỉ tên loại** trong thư mục mang tên mã (`CV 318011/GCN.pdf`, `GT_1.pdf`, `GT 2.pdf`, `GCN1.pdf`; không nhận `GTN.pdf`) lấy mã theo tên thư mục — thư mục phải có chữ số để thư mục đơn vị / bộ như "Bích Động" không bị nhận là mã (`ingest.ma_tu_thu_muc`, `ingest.ten_day_du`); sắp xếp đổi tên file đó tại chỗ thành `CV 318011 - GCN.pdf` (cả trên Drive), tiếp nhận / tải lên đặt bản sao bằng tên đầy đủ (`ingest.ten_dich`). File ẩn (tên bắt đầu bằng dấu chấm, như `._x.pdf` của máy Mac) không tính.
- **OCR chỉ chạy ở máy có 9router** (28/10/2026): `chon_engine` gọi `llm_ocr.kiem_ket_noi` (GET `<base_url>/models` với khóa, 3 s, không gửi ảnh — CHỈ kiểm kết nối, khung *Sẵn sàng?* dùng cùng hàm) trước khi nhận hồ sơ nào; không có khóa hoặc không gọi được → `✗ … OCR chỉ chạy ở máy có 9router` (Tesseract tắt), không ghi trang "chưa OCR" vào phiên chung; `--skip-ocr` và `--che-do tiep-nhan` / `tong-hop` không kiểm (`--skip-ocr` in "--skip-ocr: không OCR, không gửi ảnh ra ngoài … chưa kiểm kết nối 9router" thay câu "ảnh giấy tờ được gửi ra ngoài máy" — rà soát T8-902). Bước 0 luồng OCR chỉ ⚠. Giao diện: khung Sẵn sàng? dòng *Model OCR*, nút Chạy của *OCR mới* / *Tham gia* khóa kèm lời giải thích (`commands.ket_noi_ocr`). Máy khác vẫn Tiếp nhận, Tổng hợp, Chỉ tạo lại bảng rà soát, rà soát; muốn OCR nhiều máy thì dùng chung 9router qua mạng nội bộ hoặc mỗi máy một 9router (chưa làm).
- **Yêu cầu thử trước khi chạy** (31/10/2026): kết nối được thì `chon_engine` gọi `llm_ocr.thu_model` — MỘT yêu cầu chữ rất nhỏ (`PROMPT_THU`, max_tokens 16, không ảnh / dữ liệu cá nhân, không thử lại), vì 9router liệt kê model cả khi tài khoản phía sau combo mất đăng nhập. Bị từ chối vì `tai_khoan_9router` / `khong_duoc_phep` / `het_han_muc` (`llm_ocr.LOI_DUNG_SOM`) → `✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: … <cách xử lý>, rồi bấm OCR mới lần nữa. Chưa tiếp nhận / OCR hồ sơ nào, phiên giữ nguyên` (mã thoát 1; theo đơn vị: sau `[0]` / `[1]`, trước khi dời kết quả cũ và `[2]`); lỗi khác (quá tải, mạng) chỉ `⚠ Yêu cầu thử tới model OCR chưa được trả lời (…) — vẫn chạy`; đạt thì câu "OCR bằng LLM: …" thêm "; yêu cầu thử: đạt".
- `--engine llm` (mặc định, giao diện không còn ô chọn engine): mỗi trang gửi tới `config.LLM_PROVIDERS` (chỉ một mục `combo-9router`, model `bat-lin`); 429/5xx ngủ 5 s rồi 15 s thử lại, hết giờ/lỗi mạng thử lại một lần với ảnh nhỏ, vẫn lỗi → trang ghi "chưa OCR". Lỗi HTTP đọc thông điệp trong thân (`llm_ocr.thong_diep_loi`: JSON `error.message`, lấy "message" trong cùng, gọn ~160 ký tự không cắt giữa chữ): thân cho thấy tài khoản phía sau combo mất đăng nhập (`[401]`, `invalidated oauth token`, `unauthorized`, `invalid_api_key`, `token expired` — 31/10/2026 9router trả HTTP 503 cho mọi trang vì thế) → loại `tai_khoan_9router` "tài khoản <a/b> trong 9router mất đăng nhập (…) — mở dashboard 9router đăng nhập lại tài khoản đó", KHÔNG ngủ thử lại; 5xx còn lại `loi_may_chu` kèm thông điệp gọn của 9router. `--engine tesseract` (chỉ khi bật lại `TESSERACT_ENABLED`): GCN đọc hai lượt (`vie` + `vie+eng` bù số), CCCD `vie+eng` + đọc lại dòng tên bằng `vie`.
- `--workers N`: mỗi hồ sơ một tiến trình (chạy tay mặc định 1; giao diện mặc định = số nhân CPU, 16 trên máy hiện tại — `--help` ghi cùng ý, trước 29/10/2026 còn khuyên "6–8" và hứa "Tesseract dự phòng" ở `--engine`, rà soát T8-108); trong một file, `config.LLM_PAGE_WORKERS` (mặc định 4) trang được gửi LLM cùng lúc, nên số yêu cầu đồng thời tới 9router = workers × LLM_PAGE_WORKERS — giảm nếu 9router báo 429. Ảnh trang render tối đa `extract.MAX_RENDER_SIDE` (3600 px) để PDF CamScanner khổ lớn không ngốn RAM.

### OCR bằng LLM: Tesseract tắt, tự xoay, hết giờ, đọc lại viết tay

- **Tesseract đang tắt** (`config.TESSERACT_ENABLED = False`, quyết định 22/10/2026): không dự phòng, không dò hướng bằng Tesseract; `--engine tesseract` bị từ chối. Trang LLM không đọc được ghi `status = loi`, mọi dòng của hồ sơ phân loại **"Chưa OCR xong"** kèm ghi chú trang/lý do, log in dòng đỏ `✗ … chưa OCR`, `tong_ket.json` có `trang_chua_ocr` → phiên theo đơn vị: bấm OCR mới lần nữa, hồ sơ chưa OCR xong được OCR lại vào cùng phiên (mục "OCR theo đơn vị" ở trên); lệnh cũ không `--don-vi`: chạy lại hồ sơ đó với mã phiên mới. Mã Tesseract giữ nguyên để bật lại sau.
- **Tự xoay trang trước khi gửi LLM** (`config.LLM_AUTO_ROTATE`, `ROTATE_DETECT = 'llm'`): gửi ảnh nhỏ 600 px hỏi model "chữ đang nằm hướng nào" (một gọi nhỏ ~6 s/trang, chạy song song), xoay theo góc trả lời; `'tesseract'` (chỉ khi bật Tesseract) hoặc `'off'`. Góc lưu ở `pages[].rotation`, màn Rà soát mở ảnh theo góc đó. Lý do: phiên 22/10/2026 cho thấy model bịa tên/ngày/số ở đúng các trang quét xoay ngang; sau khi xoay, phiên `dot_2026-10-22-2` hết bịa.
- **Hết giờ không treo**: `config.LLM_TIMEOUT = 75` s một yêu cầu; hết giờ/lỗi mạng thử lại đúng một lần ngay với ảnh nhỏ hơn (`LLM_RETRY_MAX_SIDE`), rồi chuyển nhà cung cấp/ghi "chưa OCR" (trước đây 3 × 180 s + ngủ = 9,5 phút cho một trang). Log in thời gian từng trang (`· <file> trang n: 9,8s …`), hồ sơ nào xong in trước (`as_completed`).
- **Đọc lại dòng viết tay** (`config.LLM_DOC_LAI_VIET_TAY`): trang GCN có dòng ngày ký / số vào sổ được gọi thêm một lượt với câu lệnh chỉ chép hai dòng đó từng ký tự (`llm_ocr.PROMPT_VIET_TAY`). Khác lượt đọc cả trang → lấy lượt đọc lại, hạ độ tin cậy để ô D/E **tô vàng** và ghi chú "hai lượt đọc khác nhau (… / …)" cho người kiểm (`extract._apply_focus`). Lưu ở `pages[].text_focus`, `--phan-tich-lai` dùng lại được.

### Chấm điểm OCR theo bộ chuẩn

- Lệnh: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat <ra_soat đã kiểm>.xlsx` (hoặc `--tao-chuan-tu-dot <mã phiên>` làm bộ chuẩn tạm) rồi `--dot <mã phiên>` → % ô đúng theo từng trường C/D/E/T/U/Z/AA/AE/AF/H/J/K/L, danh sách sai lệch, người thiếu/thừa; ghi `data/<địa bàn>/dot/<mã phiên>/danh_gia/<mã phiên>.md`.
- Chỉ dòng lệnh: giao diện bỏ chế độ **Chấm điểm theo bộ chuẩn** của Bước 4 ngày 29/10/2026 (người dùng chốt — Bước 4 trên giao diện chỉ còn *OCR mới* và *Chỉ tạo lại bảng rà soát*). Chế độ kho chạy qua bộ chạy `chay_tren_kho.py --buoc danh_gia --dot <mã> -- danh_gia_ocr.py --dot <mã>` với bộ chuẩn `chuan/bo_chuan.json` trên kho ([kho-drive.md](kho-drive.md) mục 6). Tạo bộ chuẩn chỉ ở chế độ máy.
- Bộ chuẩn ghi qua `bo_chuan.json.tmp` rồi đổi tên: lần tạo bị ngắt (đĩa đầy, Ctrl+C) không mất bộ cũ. Bộ chuẩn hỏng (sửa tay sai) → `✗ Bộ chuẩn … không đọc được (JSON hỏng ở dòng …) — tạo lại bằng --tao-chuan-tu-ra-soat …` thay vì traceback; ở lệnh tạo bộ chuẩn, bộ cũ hỏng → `✗ Bộ chuẩn cũ … — đổi tên hoặc xóa file đó … rồi chạy lại` (rà soát T8-208).
- **Quy ước**: mỗi lần đổi combo trong 9router, prompt hay quy tắc đọc → chạy lại bộ thử (6 hồ sơ, mã phiên mới) → chấm → chỉ dùng cho phiên lớn khi điểm không giảm; chỉ đổi quy tắc thì `--phan-tich-lai` rồi chấm, không OCR lại.
- Tiến trình 22/10 trên 6 hồ sơ thật (combo `bat-lin`): 70/80 ô → sau tự xoay trang 74/80 → sau quy tắc ngày chấm, biến động không ngày, tên gần giống, số phát hành chuẩn hóa 78/80 trên phiên dot_2026-10-22-3, 10 dòng đúng 10 người (chỉ còn 2 ngày viết tay chờ lượt đọc lại).

### Quy tắc đọc và trích trường đã chốt

- **Quy tắc đọc thêm 22/10**: ngày ký trên dòng chấm (`Ngày .. 28. . tháng . . 10. năm .. 20 03`); phần biến động không có dòng ngày vẫn tách từng câu chuyển quyền (tặng cho / để thừa kế cho / thành tài sản riêng của) → người nhận của câu cuối là chủ hiện tại, chủ cũ không lập dòng; tên GT ↔ GCN lệch một ký tự (Võ/Vũ) vẫn ghép, ghi chú xem ảnh (`validate._names_close`); năm sinh/số giấy tờ của một chủ chỉ lấy tới chủ kế tiếp; sơ đồ thửa (mục III) lệch số thửa/diện tích với mục II → ghi chú. `--phan-tich-lai`: phân tích lại từ text đã lưu sau khi sửa quy tắc, không OCR lại. `--chi-tao-ra-soat`: tạo lại bảng rà soát từ JSON.
- **Địa chỉ thửa 2 cấp và mã xã (chốt 23/10/2026, `ocr/dia_chi.py`)**: cột X lấy dòng "Địa chỉ thửa đất" trên GCN (không lấy "Địa chỉ thường trú" của chủ), bỏ nhãn và ghi chú trong ngoặc, rồi chuyển `<thôn/xứ đồng>, <TDP>, <xã/thị trấn>, <huyện>, tỉnh Bắc Giang` → `<thôn/xứ đồng giữ nguyên>, <TDP sau sáp nhập>, <Phường sau sáp nhập>, TP. Bắc Ninh` theo hai bảng tra trong `data/templates/reference/` (TDP trùng tên phân biệt theo xã cũ); cột B = mã ĐVHC của phường đó. Mẫu 2003 không có dòng địa chỉ: ghép dòng thôn in rời + "Tại: <thị trấn>" + huyện/tỉnh (`extract._dia_chi_2003`, cờ `suy_ra`, ghi chú để người kiểm xem lại ảnh). Không nhận ra TDP/xã hoặc tên ứng với nhiều phường (Quảng Minh) → giữ địa chỉ gốc, B trống, ghi lý do và đưa vào Xem lại thông tin.
- **V/W (tờ/thửa BĐĐC)**: V = T + 100 nếu T < 55, ngược lại V = T; W = U — tính ở Bước 4 và tính lại ở Bước 5 khi ô trống; khác bản đồ địa chính hiện hành thì người kiểm sửa tay (giá trị điền tay được giữ). Người dùng chốt 29/10/2026 giữ đúng cách này; HUONG_DAN, Hướng dẫn chi tiết mục 6 và [bao-tri.md](bao-tri.md) mục 5 nói cùng một cách (trước đó Hướng dẫn chi tiết xếp V/W vào cột công thức của mẫu, bao-tri bảo người rà soát tra bản đồ để điền — rà soát T10-105).
- **Text OCR về Unicode NFC ngay ở biên (28/10/2026)**: text model trả về (`extract.llm_page`, cả lượt đọc lại dòng viết tay), text layer PDF (`extract.text_layer`), từng từ Tesseract trước khi tính offset (`extract._fill_words`), text đã lưu trong JSON khi `--phan-tich-lai` (`text`, `text_alt`, `text_focus`). `fold()` phải giữ nguyên độ dài để truy ngược nên **không** chuẩn hóa ở đó: text dấu rời qua `fold()` còn nguyên dấu, nhãn `ho va ten`, `OWNER_RE`… không khớp. Khóa tra địa chỉ 2 cấp (`dia_chi._f`) NFC trước khi bỏ dấu. Bảng rà soát đọc từ xlsx (`review.read_review`: tiêu đề, ID, trạng thái, ô chữ) cũng NFC — người kiểm gõ `Đã kiểm` bằng dấu rời trong Excel vẫn được tính là đã kiểm.
- **Quy tắc trích GCN đã chốt theo dữ liệu thật**:
  - mẫu 2024 "Loại đất: <loại 1> <DT1>; <loại 2> <DT2>" → Z/AA và AE/AF;
  - "Thửa đất được tách ra từ thửa …" là thửa gốc, không sinh dòng;
  - số GCN / số vào sổ trong ghi chú "cấp đổi từ…", "GCN số …" là của giấy cũ, không điền C/E;
  - số vào sổ viết tay đè dòng chấm ("CN. 1929") đọc thành `CN 1929`, chuỗi toàn số không dùng;
  - biến động đính chính số giấy tờ gắn cho chủ cùng tên để khớp thẻ;
  - chủ cùng tên ở trang cấp và biến động mà số khác → dùng trang cấp, cảnh báo;
  - thẻ có số lệch 1 chữ số so với chủ GCN chỉ gợi ý.

### Kết quả và màu hàng trong `ra_soat.xlsx`

- Kết quả `data/<địa bàn>/dot/<mã phiên>/`: `ho_so/<Mã>/` (bản sao PDF của hồ sơ, ảnh trang `<stem>_p<n>.png`, `<Mã>.json` có text OCR từng trang và mọi trường kèm nguồn; file tên sai ở `ho_so/_bo_qua/`), `manifest.json`, **`ra_soat.xlsx`**, `tong_ket.json` (số trang theo engine, thời gian). Nguồn là thư mục thì PDF rời được xếp vào `<Mã>/` ngay trong nguồn trước (`ingest.sap_xep_cay`, tắt bằng `--khong-sap-xep`).
- **Màu hàng trong `ra_soat.xlsx`** (`review.muc_canh_bao`, ưu tiên đỏ > xanh > vàng, chốt 22/10/2026):
  - **đỏ** = hồ sơ thiếu GCN/GT, trang chưa OCR xong, người không có thẻ GT, thẻ không đọc được số, hoặc quét được mà không ra thông tin (trống cả C/T/U hoặc cả H/I/J);
  - **xanh lục** = GCN/GT không khớp (tên lệch, số giấy tờ cùng loại khác nhau — CMND 9 số ↔ CCCD 12 số không tính) hoặc có chuyển nhượng / thừa kế / tặng cho;
  - **vàng nhạt** = thiếu một trường quan trọng (C/D/H/I/J/T/U/AA), ô độ tin cậy thấp, hoặc ghi chú đọc mờ / viết tay.
  - Ô vàng đậm (trống/mờ) vẫn giữ trên nền màu hàng.
- Bảng ghi qua tên tạm `ra_soat.<ngẫu nhiên>.tmp` rồi `os.replace` (`review.write_review`, cả `to_mau_tu_cot_may` khi kéo về — như `update_review` của trang): Bước 4 bị Dừng / mất điện giữa lúc lưu thì bảng cũ còn nguyên hoặc chưa có, không để lại `ra_soat.xlsx` cụt (29/10/2026, rà soát T8-203). `review.read_review` gặp file hỏng (zip cụt, không phải xlsx) ném `SystemExit` "✗ Không đọc được bảng rà soát … — … lấy bản sao lưu trong log/sao_luu_ra_soat/ … hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" (--chi-tao-ra-soat)…" — Bước 5 in câu đó (trước đó traceback `BadZipFile`), trang Rà soát hiện `st.error`.

---

## 6. Rà soát kết quả OCR (bắt buộc trước Bước 5)

Xem [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 5, phần *Rà soát kết quả OCR* — mục không mang số bước, giữa Bước 4 và Bước 5 (thanh bước giao diện `4 · OCR → 5 · Báo cáo` — từ 02/11/2026 luồng OCR không còn Bước 0; người dùng chốt 29/10/2026 không có "Bước 6"). Tóm tắt:

- Nhìn màu hàng (đỏ: thiếu tài liệu, xanh: không khớp / chuyển quyền, vàng: thiếu hoặc mờ) rồi sửa trực tiếp cột dữ liệu trong `ra_soat.xlsx` theo ảnh trong `ho_so/<Mã>/` (hoặc trang Rà soát OCR — [giao-dien.md](giao-dien.md) mục 4).
- Đặt `Đã kiểm`/`Loại bỏ` từng dòng; thêm dòng mới (ID trống) cho người/thửa máy không ra — chép dòng có sẵn để thêm người thì xóa ô *ID dòng* của dòng chép (Bước 5 báo ⚠ ID dòng trùng).
- Ngày `dd/mm/yyyy`, CCCD dạng chữ; không sửa cột xanh.
- Mã đất cũ không tự đổi; GCN mất không coi là chưa cấp (theo dõi ở Bước 2).

---

## 7. Bước 5 — báo cáo Excel

```bash
python -X utf8 scripts/5_export_ocr_report.py --dot <mã phiên>
python -X utf8 scripts/5_export_ocr_report.py --dot ocr_an_duc ocr_cho_sa --tach-chua-dat     # gom nhiều thôn
python -X utf8 scripts/5_export_ocr_report.py --ca-xa --tach-chua-dat                         # gom mọi thôn đã OCR xong
```

Tham số:

- `--dot` / `--phien` nhận một hay nhiều mã phiên (02/11/2026). Một phiên: báo cáo của phiên như dưới. Nhiều phiên, hoặc `--ca-xa` (mọi phiên `ocr_<thôn>` của `thon.json` đã có `tong_ket.json`; thôn chưa xong in `⚠ Thôn chưa có phiên OCR xong, không có trong báo cáo: …`, không dừng) → **báo cáo gom**: mỗi phiên ghép `ra_soat.xlsx` của nó (`merge_review` riêng) rồi nối dòng, ghi chú DoiChieu mở đầu `Thôn: <tên>`, `--tach-chua-dat` áp dụng trên tập đã gom. Ghi ở `data/<địa bàn>/bao_cao_ocr/BaoCao_ThuThap_OCR_<xã>_<ngày>_<giờ>.xlsx` (`config.BAO_CAO_OCR_DIR`), file kiểm ở `bao_cao_ocr/log/<tên>_kiem.json` (thêm khóa `phien`, `thon_chua_xong`). Lỗi: `✗ --ca-xa: địa bàn chưa có danh sách thôn (thon.json) …`, `✗ --ca-xa: chưa thôn nào OCR xong …`, `✗ --ra-soat chỉ dùng với một phiên …`; trên kho Drive báo cáo gom chưa chạy (`✗ Báo cáo gom nhiều phiên chưa chạy được trên kho Drive …`) — xuất từng thôn.
- `--khong-cap-nhat-so`: tắt bước `[5]` cập nhật sổ theo dõi (mục dưới).
- `--ra-soat <file>` (mặc định `ra_soat.xlsx` của phiên; chạy trên kho: tên bảng Google Sheet của phiên — báo cáo lên kho giữ nguyên file xlsx và thêm bản Google Sheet `<tên>_xem` để xem), `--template`, `--out-dir`, `--tach-chua-dat`.
- Bảng đang dùng là `ra_soat.xlsx` (hay một `ra_soat_moi_<giờ>`) mà phiên có `ra_soat_moi_<giờ>` tạo sau (`4_ocr_processor.py --phan-tich-lai` / `--chi-tao-ra-soat` không ghi đè bảng cũ) → in `⚠ Phiên có bảng rà soát tạo sau bảng đang dùng (…)`: sau `--phan-tich-lai` bảng cũ giữ giá trị máy đọc cũ, ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" trong `DoiChieu` — chọn bảng mới (`bang_tao_sau`, so theo giờ trong tên, `ra_soat.xlsx` coi là bảng đầu — tạo lại sau khi đổi tên bảng hỏng thì câu cảnh báo dặn bỏ qua; chạy trên kho liệt kê bảng của phiên một lượt, lỗi kho thì bỏ qua cảnh báo). `--phan-tich-lai` cũng in nhắc chọn bảng mới (29/10/2026, rà soát T8-903).
- Dòng đạt chuẩn = Đã kiểm và đủ C/D/I/J (trạng thái khác *Đã kiểm* — kể cả gõ tay ngoài danh mục như "đã kiểm" — là chưa kiểm; khung Sẵn sàng? Bước 5 đếm cùng quy tắc từ 29/10/2026); mặc định còn dòng chưa đạt thì dừng, không tạo file; với `--tach-chua-dat` dòng đạt chuẩn vào Data gốc, dòng chưa đạt (chưa kiểm / thiếu C/D/I/J) sang sheet `Chưa đạt chuẩn` (cùng cột Data gốc + cột lý do), không có trong Data gốc và DoiChieu.
- Dòng người kiểm thêm tay ở trang Rà soát OCR (ID `<mã>#tay<n>`, *Quan hệ theo tài liệu* "Dòng người kiểm thêm tay") vào bảng với trạng thái mặc định *Đã kiểm* và vào báo cáo như mọi dòng (đạt chuẩn khi đủ C/D/I/J). Từ 29/10/2026 trang chỉ thêm khi có ít nhất *Họ và tên*, *Số định danh* hay *Ngày sinh*, và Enter trong ô không bấm Thêm dòng (rà soát T1-206 — trước đó một lần Enter lỡ tay thêm dòng không người vào báo cáo).
- `tong_ket.json` và `manifest.json` đọc ngay sau khi kiểm có tổng kết (trước cổng kiểm mẫu): cụt / bị dời → `✗ Không đọc được tong_ket.json của phiên … — đổi tên file đó rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát"…` / `✗ Không đọc được manifest.json … — chép lại từ bản sao … hoặc chạy lại Bước 4 "Ép chạy lại"` (trước 29/10/2026 traceback `JSONDecodeError` / `FileNotFoundError` sau khi đã ghép bảng — rà soát T8-204).
- Bảng lệch (rà soát T8-205/206/207, 29/10/2026; `merge_review(…, lech)`): **ID dòng trùng** (chép dòng trong Excel quên xóa ID) → ⚠ nêu ID, dòng gặp sau coi là dòng thêm tay (không ghi "Người kiểm sửa: cũ → mới" so với dòng máy đọc của dòng gốc); **ID máy `<Mã>#<n>` không có JSON hồ sơ** (ho_so/ bị xóa / dời, hoặc hồ sơ lỗi khi OCR) → ⚠ nêu ID, dòng không bị gắn nhãn thêm tay, DoiChieu không ghi cũ → mới (không có giá trị máy đọc để so); **trạng thái ngoài danh mục** (dán đè qua dropdown, ví dụ "Da kiem") → tính là chưa kiểm, câu dừng / ⚠ nêu giá trị và ID, lý do chưa đạt ghi "Trạng thái … không hợp lệ".

Cách điền và kiểm:

- Giá trị trong bảng rà soát là giá trị nhập; dòng `Loại bỏ` không vào báo cáo (liệt kê ở DoiChieu, STT trống); ô người kiểm sửa ghi `cũ → mới` cùng ghi chú vào DoiChieu — so với giá trị máy đọc sau khi chuẩn hóa NFC (`_same`): gõ lại y hệt bằng dấu tổ hợp không bị ghi là sửa. Chấm điểm theo bộ chuẩn (`danh_gia_ocr._s`) cũng so chuỗi sau NFC.
- Cổng kiểm mẫu: 6 sheet, header, vị trí cột B/C/D/I/J, công thức dòng 4.
- Báo cáo `data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` (mỗi lần xuất một file mới, ví dụ `BaoCao_ThuThap_OCR_24-10-2026_14h05.xlsx`; phiên OCR theo đơn vị — manifest có `don_vi` — thêm tên đơn vị dạng mã: `BaoCao_ThuThap_OCR_bich_dong_24-10-2026_14h05.xlsx`, gồm mọi hồ sơ của các lần tải thêm; chỉ trùng khi xuất hai lần trong cùng phút → báo "Đã có báo cáo …; không ghi đè") giữ CachNhap, danh mục, dropdown (mở rộng tới dòng cuối), viền, font Times New Roman 12.
- Cột B = mã ĐVHC cấp xã theo phường sau sáp nhập (text, giữ 0 đầu, ví dụ `07777`; trống khi chưa tra được); CCCD/mã text giữ 0 đầu; ngày đầy đủ là ngày Excel `dd/mm/yyyy`.
- Sheet **Xem lại thông tin** (tô vàng, lý do ghi ở DoiChieu) nhận dòng thiếu C/D/I/J, thiếu địa chỉ thửa hoặc chưa chuyển được 2 cấp, và bộ loại đất–diện tích (Z/AA, AE/AF, AJ/AK) chỉ có một bên (`validate.ly_do_xem_lai`); còn lại vào Đã quét hoàn chỉnh.
- Sau khi ghi, tính lại trên bản sao bằng LibreOffice, kiểm `#REF!/#VALUE!/#NAME?`, Y = AA+AF+AK, AX theo C, AZ = I, BG theo ngày cấp, Data gốc = hoàn chỉnh + xem lại, B là text toàn số → `data/<địa bàn>/dot/<mã phiên>/log/<tên báo cáo>_kiem.json` (mỗi báo cáo một file; báo cáo xuất trước 24/10/2026 dùng chung `kiem_bao_cao.json`). LibreOffice không ra file → `✗ LibreOffice không tạo file — chạy lại Bước 5; … Chi tiết: mã thoát …` (trước 29/10/2026 phần lý do trống; `0xC0000409` khi đường dẫn hồ sơ dài hơn `excel_io.HO_SO_DAI` = 140 ký tự thì câu nói thêm "đường dẫn quá dài" — rà soát T8-211). Thoát mã khác 0 mà chưa ra file thì chạy lại đúng một lần (`recalc_check`; Bước 0/1 và báo cáo ngày qua `excel_io.convert_with_libreoffice` → `chay_soffice(..., ra=<file>)`, log `LibreOffice dừng khi … — chạy lại một lần`): mỗi tiến trình một hồ sơ mới, ở thư mục sâu lần khởi động đầu của hồ sơ mới tự dừng `0xC0000409`, lần sau chạy (rà soát RV-3).

Cập nhật sổ theo dõi (`[5]`, 02/11/2026, mặc định bật): sau khi ghi báo cáo, mỗi dòng đạt chuẩn có Số tờ / Số thửa BĐĐC (V/W — máy tính từ T/U, tờ < 55 cộng 100, người kiểm sửa tay khi khác bản đồ; ô trống được suy từ T/U như Data gốc) cho khóa `<tờ>_<thửa>` (`khoa_to_thua`, bỏ 0 đầu, `12.0` → `12`) và gọi `2_gcn_tracker.danh_dau_da_thu` — cùng hàm trang Sổ theo dõi dùng khi lưu (`tracker_io.apply_changes`): ô *Đã thu GCN* trống / "Chưa" → "Đã thu GCN" (ô "Không áp dụng" giữ nguyên), *Mã hồ sơ* điền khi ô trống (ô đã có mã khác giữ nguyên, in `⚠ N thửa sổ đã có Mã hồ sơ khác — giữ mã trong sổ: <tờ_thửa> (sổ … ≠ OCR …)`); không đụng cột khác, sao lưu `theo_doi/sao_luu/` trước khi ghi, không có gì đổi thì không ghi. Log in số thửa đánh dấu / đã đánh dấu từ trước, mã tờ-thửa không có trong sổ, dòng thiếu V/W; tóm tắt vào `_kiem.json` khóa `cap_nhat_so`. Chưa có sổ, chế độ kho, sổ đang mở trong Excel, sổ liên tục bị ghi nơi khác → chỉ cảnh báo, báo cáo vẫn đã ghi.

Mẫu báo cáo: `data/templates/excel/BaoCao_ThuThap_OCR_mau_trang.xlsx` (bản trắng theo kho mã, xem `data/templates/excel/README.md`); thay mẫu xem [bao-tri.md](bao-tri.md).

---

## 8. Tình trạng toàn trình

Chạy bất kỳ lúc nào:

```bash
python -X utf8 scripts/tinh_trang.py
```

- Đọc kết quả đã có (không OCR, không gọi dịch vụ ngoài) và in bảng theo từng bước: trạng thái, số liệu, **còn thiếu theo trường** (sổ theo dõi trống cột nào, bảng rà soát còn bao nhiêu dòng Chưa kiểm / thiếu C/D/I/J), báo cáo đạt hay chưa, và **bước tiếp theo kèm lệnh**.
- Ghi `data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md`; `--khong-ghi` để chỉ in; `--root <thư mục>`: tổng hợp một bản sao dự án khác (mặc định dự án chứa `scripts/`).
- Chế độ kho (`KHO_BACKEND=drive`): đọc thẳng cây của địa bàn trên kho (không cần `data/` trên máy), ghi báo cáo lên kho `_he_thong/tinh_trang/`; `--dung-lai-chi-muc` dựng lại bảng `TRANG_THAI` — ô bộ chạy ghi trong lúc dựng (mới hơn ảnh chụp) được giữ, in "⚠ Giữ N ô …" ([kho-drive.md](kho-drive.md) mục 7).

---

## 9. Báo cáo ngày cho phường

Chạy sau Bước 1, cập nhật thường xuyên; trang Báo cáo ngày trên giao diện xem [giao-dien.md](giao-dien.md) mục 7.

```bash
python -X utf8 scripts/bao_cao_ngay.py                                       # điền dòng hôm nay cho địa bàn đang chọn (--dia-ban để chọn)
python -X utf8 scripts/bao_cao_ngay.py --mau "BÁO CÁO HẰNG NGÀY ….xlsx"      # lần đầu: chép mẫu vào data/<địa bàn>/bao_cao_ngay/
python -X utf8 scripts/bao_cao_ngay.py --cai-lich [--gio 2] [--vai kho]      # máy quản trị: Task Scheduler 2 giờ/lần (--go-lich gỡ); --lich là lượt lịch gọi
```

### Mẫu của phường

- Mẫu (28/10/2026, `BÁO CÁO HẰNG NGÀY PHƯỜNG VIỆT YÊN - 18 TỔ DÂN PHỐ.xlsx`): sheet `BÁO CÁO TỔNG` lấy số từ 18 sheet TDP bằng công thức; mỗi sheet TDP một dòng mỗi ngày (cột A ngày, B/C/D = số **phát sinh trong ngày**: đã thu thập / cần quy chủ / đã quy chủ, E không sử dụng nhập tay, F–J lũy kế bằng SUMIF, ô B4 tổng số hồ sơ nhập tay, D4/F4/D5 tổng).

### Cách ghi

- Script giữ nguyên công thức và định dạng, chỉ ghi B/C/D của **dòng hôm nay** = lũy kế hôm nay − tổng các dòng ngày trước (chạy lại trong ngày ghi đè; âm vẫn ghi để lũy kế đúng, có ⚠).
- Dòng ngày chưa có thì thêm sau dòng cuối (chép định dạng + công thức F–J bằng `openpyxl` `Translator`); ô D4/F4/D5/B5 trống được ghi công thức (mẫu gốc thiếu D4 ở sheet Bích Sơn); sheet BÁO CÁO TỔNG, cột E, ô B4 không đụng.
- Không có `--ngay` (chạy bù ngày cũ bằng số hiện tại sẽ sai — không có mốc thời gian cho "đã quy chủ").
- Ghi `bao_cao_ngay.json` cạnh file (lúc chạy, máy, email, từng TDP, bỏ qua, cảnh báo) cho trang. `doc_tom_tat` trả None chỉ khi chưa có file; file có mà cụt / hỏng → `ValueError` (kho: lỗi kho giữ nguyên `KhoLoi`) để trang báo "Không đọc được bao_cao_ngay.json …" thay "Chưa cập nhật lần nào" (29/10/2026, rà soát T2-207).
- Chế độ máy: file báo cáo và json ghi qua tên tạm theo tiến trình (`BAO_CAO_HANG_NGAY.<pid>.tmp`, `bao_cao_ngay.<pid>.tmp`) rồi `os.replace` — lượt lịch `--lich` và nút **▶ Cập nhật hôm nay** chạy cùng lúc thì cả hai xong mã 0 (trước 29/10/2026 tên tạm chung, bên sau `FileNotFoundError`, mã 1 dù file đã ghi; json ghi thẳng nên trang có lúc đọc file dở — rà soát T4-107). Lỗi ghi khác (`OSError`) → `✗ <địa bàn>: không ghi được file báo cáo (…) — chạy lại`, mã 1.

### Số liệu (người dùng chốt 28/10)

- **Đã thu thập** = số dòng sheet `TỔNG HỢP` của kết quả Bước 1 mới nhất của TDP (= `ket_qua.tong_hop`; khớp mẫu 2027 ở Bích Động).
- **Cần / đã quy chủ** = `ui/core/ban_do.danh_sach_quy_chu` (thửa `Đất ở / NN - Chưa có chủ`, `Đất khác` không tên; đã quy chủ = có *Chủ sử dụng xác minh* trong `CAP_NHAT_THUA`) — mẫu gõ tay 351 cần quy chủ, app đếm 353–355.
- Tên sheet ghép TDP qua `khoa_tdp` (`config.tdp_tu_ten_file` + `chuan_tdp`: bỏ tiền tố "TDP", dấu cách thừa, hoa/thường); sheet chưa có Bước 1 **giữ nguyên** (có sheet gõ sẵn số 22/10); phiên không có sheet → ⚠.

### Chế độ kho

- `KHO_BACKEND=drive` (mẫu `tinh_trang.py`: đọc thẳng qua API, không qua bộ chạy, không gọi `ap_dung_dia_ban`): Bước 1 là Google Sheet xuất xlsx (`doc_noi_dung`), bảng cập nhật qua `nap_cap_nhat_kho`, file `<db>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx` thay nội dung tại chỗ (`tai_len` từ file tạm — giữ ID, lịch sử phiên bản) + Google Sheet `BAO_CAO_HANG_NGAY_xem` (`chuyen_doi.day_bang`), cả lượt trong `khoa.GiuKhoa(<db>:bao_cao_ngay)` (máy khác đang giữ → ⚠ mã 1), xong `so_huu.de_nghi_cua_toi`; file trên kho đã thành Sheet → ✗ tải lại mẫu.
- Ghi lại file báo cáo kèm `neu_phien_ban` = phiên bản lúc đọc (`co_bao_cao` / `doc_bao_cao`): ai thay file trên kho giữa lúc đọc và ghi (tải file khác lên Drive, máy khác ghi — khóa chỉ chặn được người cùng chạy `bao_cao_ngay`) → `KhoXungDot` `… trên kho đã đổi … đọc lại rồi làm lại`, ✗ mã 1, không đè (rà soát T3-107, 29/10/2026). File chính lượt này vừa chép từ mẫu (`--mau`) thì không so — Drive tự tăng version vài giây sau khi tạo.

### Tính thử công thức và lịch

- Sau khi ghi, nếu máy có LibreOffice: tính thử trên bản sao (`excel_io.convert_with_libreoffice`), quét `#REF!`… ở dòng vừa ghi và BÁO CÁO TỔNG, in bảng tổng; không có → ⚠ (Excel tự tính khi mở, `fullCalcOnLoad`); file giao vẫn là bản openpyxl. `--khong-tinh-lai`: bỏ bước tính thử này (nhanh hơn; số trên bảng xem thử không được kiểm).
- `--lich`: mọi địa bàn (máy `config.liet_ke_dia_ban`, kho `liet_ke_dia_ban`), chưa có file thì ⚠ bỏ qua, log `data/_he_thong/bao_cao_ngay/<ngày>.log`; `--cai-lich` = `schtasks /SC HOURLY /MO <giờ>` chạy `--lich --vai <vai>` bằng `pythonw` dưới tài khoản Windows đang đăng nhập (lịch dùng biến `KHO_BACKEND` của tài khoản — `setx` — hoặc `cau_hinh.json["kho"]`).

### Test

- `tests/test_bao_cao_ngay.py` (ghép tên sheet; đếm thu thập = json; cần / đã quy chủ; điền ngày đầu → chạy lại không đổi → ngày sau tăng đúng, thêm dòng chép công thức, số âm, D4 thiếu, dòng ngày giữa bị xóa; CLI máy: thiếu file, `--mau`, json, file đang mở; kho giả: Sheet Bước 1, file giữ ID + `_xem`, khóa, file đã thành Sheet; `--cai-lich`/`--go-lich`/`--lich`).

---

## 10. Đọc bản đồ địa chính DGN

Trang Bản đồ trên giao diện (bộ bản đồ, thẻ thửa, cập nhật từ thực địa) xem [giao-dien.md](giao-dien.md) mục 6; đọc bản đồ trên kho qua bộ chạy xem [kho-drive.md](kho-drive.md) mục 8. Dòng lệnh:

```bash
python -X utf8 scripts/xuat_ban_do.py --dgn "data/<địa bàn>/dau_vao/ban_do/<bộ>/DC81.dgn" [--bo <bộ>] [--to 81] [--level "Level 10"]
```

`--out <thư mục>` ghi JSON tờ ra thư mục khác thay cho `ban_do/<bộ>/` của địa bàn (thử nghiệm; trang Bản đồ không đọc chỗ đó).

### Đọc qua MicroStation (COM)

- Bản đồ địa chính .dgn (MicroStation V8, gCadas/Famis) không có thư viện Python đọc được → **MicroStation V8i cài trên máy chạy ngầm qua COM** (`scripts/ban_do/doc_dgn.py`, pywin32; đường dẫn tuyệt đối dạng 8.3 vì V8i không nhận thư mục có dấu lẫn đường dẫn tương đối).
- Mặc định ra key-in `export dxf` để MicroStation tự ghi DXF rồi đọc bằng ezdxf (nhanh ~50 lần so với hỏi từng phần tử qua COM: DC81 3 giây, file tổng 12 MB vài giây; `--cach com` là cách cũ dự phòng; VBA không nạp được qua COM).
- Dữ liệu thô lưu `data/<địa bàn>/ban_do/<bộ>/raw/<tờ>.raw.json` để chạy lại bằng `--tu-raw` không cần MicroStation.
- PID MicroStation ghi `data/<địa bàn>/ban_do/<bộ>/microstation_<pid ustation>.pid` (mỗi phiên một file, nội dung `<pid ustation>\t<pid tiến trình mở phiên>`; trước 29/10/2026 mọi phiên ghi chung `microstation.pid` và hai phiên `--phien-ms` thoát cùng lúc để lại PID ma — rà soát T4-204) để nút ⏹ Dừng (→ Xác nhận dừng) trên giao diện tắt được (không phải tiến trình con của runner). Hủy / `--dung` (`doc_dgn.tat_microstation_da_ghi`, quét mọi `microstation*.pid` kể cả file cũ) chỉ `taskkill` PID **còn là `ustation.exe`** (`_pid_ustation`): PID cũ sót lại khi máy treo / mất điện mà Windows đã cấp cho chương trình khác thì bỏ qua (rà soát T4-203, 29/10/2026; trước đó giết mọi số trong file).
- Đóng cửa sổ giao diện / tắt máy chủ giữa lúc đọc: `runner.stop` (atexit) = `taskkill /T` không tới `ustation.exe` do DCOM sinh, MicroStation ngầm sống tiếp. Lượt đọc sau trong cùng bộ (`PhienMicroStation.__enter__` → `_tat_mo_coi`) tắt nó trước khi khởi động — tiến trình ghi PID đã chết, PID còn là `ustation.exe`; tiến trình ghi PID còn sống (lượt đọc khác đang chạy) thì để yên (rà soát T4-209). Chế độ kho mỗi lượt đọc một vùng tạm mới nên file PID của lượt bị giết nằm ở vùng tạm cũ: `pid_dir` nằm trong vùng tạm thì quét thêm `microstation_*.pid` trong mọi vùng tạm sót của bước Đọc bản đồ trên máy (`vung_tam.con_sot()`, bộ nào cũng được — rà soát RV-1); vùng tạm đó đã được **Đẩy tiếp lên kho** (xóa sau khi kiểm) thì không còn dấu, phải tắt `ustation.exe` tay. `ustation.exe` ra đời sau lúc ghi file PID (giờ tạo tiến trình > mtime + 5 s) là PID Windows cấp lại sau mất điện cho MicroStation người dùng tự mở: chỉ xóa file, không tắt (rà soát RV-2).
- DXF tạm `%TEMP%\gtdd_<tờ>_<pid>.dxf` và file model phụ MicroStation ghi kèm (`…_<tên model>.dxf`) xóa ngay khi đọc xong, lỗi hay hết giờ chờ (bản sao nội dung tờ, có nhãn chủ sử dụng); file sót của lần bị Hủy / `--dung` (`taskkill /F` giết trước khi dọn) cũ hơn 1 giờ được dọn ở lần xuất DXF sau (rà soát T9-201 / T9-902).
- **Chỉ một lượt đọc MicroStation trên máy tại một thời điểm, và không đọc khi người dùng đang mở MicroStation** (29/10/2026, rà soát T9-901/T9-903): V8i là COM đơn thể hiện nên `DispatchEx` khi đã có `ustation.exe` chạy trả về đúng tiến trình đó (`PhienMicroStation.moi` False) — phiên từ chối ngay (`doc_dgn.MicroStationDangMo`: `MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation đang mở (hoặc chờ lượt đọc kia xong) rồi đọc lại; không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc) thì bấm ⏹ Dừng ở trang Bản đồ (khi còn hiện lượt đọc đang chạy) hoặc tắt ustation.exe trong Task Manager` — người dùng chốt 29/10/2026 giữ chặn, câu chỉ cách tắt), không ẩn cửa sổ, không mở file, không `Quit`; `__exit__` chỉ `Quit` phiên `moi`. Trước đó lượt đọc bám vào MicroStation người dùng đang mở (ẩn cửa sổ, đóng file A, tắt không hỏi lưu) hoặc của lượt đọc ngầm (lượt kia báo `The RPC server is unavailable` cho mọi file còn lại). Nhánh tuần tự in `✗ MicroStation đang mở…` cho từng file, mã 1.
- **Lỗi treo 24/10/2026**: tên DXF tạm lấy theo tên .dgn, file có dấu ("dc117 (đông ).dgn") qua key-in bị đổi tên nên Python chờ mãi tới hết 30 phút/file → `doc_dgn.ten_dxf_tam` chỉ dùng ASCII.

### Chọn level ranh thửa

- Ranh thửa trong DGN là các đoạn rời chia trên nhiều level tùy tờ (ranh thửa Level 10 + mép đường Level 14 + thủy hệ Level 22/23…, hay "Cr_ChuKyThinh" của ViwaTech): script bỏ lưới km và khung tờ (hình chữ nhật lớn), rồi **chọn level tham lam**: level đơn tốt nhất, lần lượt thêm level nào làm điểm tăng (điểm = số thửa duy nhất − 0,3 × đa giác không nhãn − thửa trùng số; `--level "A+B+C"` để ép).
- Bỏ xong mà không còn đoạn nào làm ranh được — file trống, chỉ có lưới km / khung tờ — thì ghi tờ không có thửa kèm lỗi "Bản vẽ không có đoạn nào làm ranh thửa được…", trước 27/10/2026 vỡ với "max() iterable argument is empty".
- Kết quả 23/10: tờ 122 từ 54 % lên 97 % khớp sổ, tờ 123 từ 65 % lên 97 %.
- **Ký hiệu quanh nhãn không phải thửa** (31/10/2026): đa giác có số thửa mà diện tích tính nhỏ hơn 1/10 diện tích ghi trên nhãn của chính nó (`xuat_ban_do.TY_LE_KY_HIEU`) tính như đa giác không nhãn. Bản đồ NN Đan Hội (Cẩm Lý) vẽ hình thoi 1,25 m quanh mỗi số thửa ở Level 11 — level nhiều đoạn nhất, mỗi hình chứa đúng một số nên trước đó điểm cao hơn ranh thật Level 10 (tờ 70: 507 so với 469,6) và tờ 64, 66, 70, 71 lên trang toàn hình thoi 0,8 m² thay cho thửa; nay chọn Level 10. Log in thêm `N là ký hiệu quanh nhãn` cạnh điểm của level đó. Đa giác không có diện tích nhãn không xét; thửa nhỏ thật (mộ, ki-ốt) diện tích tính khớp nhãn nên vẫn tính. So lại cả 263 tờ đã đọc trên kho (Cẩm Lý 36, Việt Yên 227): chỉ 4 tờ trên đổi level. Tờ đọc trước ngày này phải **Đọc lại** mới đổi.
- **Nhãn vào đa giác nhỏ nhất chứa nó** (31/10/2026): mạng đường / mương nối thành một mặt bao trùm khối thửa bên trong không chạm mép (thuật toán dựng mặt không trừ lỗ) — trước đây nhãn vào đa giác đầu tiên chứa nó nên mặt đường nuốt số cả khối (tờ NN Đan Hội 67: một mặt 50 ha giữ 400 số, 253/706 thửa có số). Nay nhãn vào đa giác nhỏ nhất chứa nó (`ban_do/ghep._tim_da_giac`). Tờ đọc trước ngày này phải **Đọc lại** mới đổi.

### Hai giai đoạn và tiến trình ngầm

- Chạy hai giai đoạn: giai đoạn 1 đọc qua MicroStation, có `--phien-ms` phiên ngầm song song (mặc định `config.BAN_DO_PHIEN_MS` = 1 vì MicroStation V8i trên máy này là COM đơn thể hiện: DispatchEx thứ hai bám vào cửa sổ đang chạy, chỉ một ustation.exe — phiên không có tiến trình riêng (`PhienMicroStation.moi` False → `MicroStationDangMo`) tự rút lui không Quit, các phiên khởi động lần lượt; mỗi phiên một tiến trình con `_cong_nhan_ms` có MicroStation riêng, file chia vòng tròn, log gom theo file và in khi file xong dạng `[i/n] … — phiên k, N giây`; phiên không mở được MicroStation hoặc chết giữa chừng thì file của nó đọc tuần tự bằng một phiên trong tiến trình chính; raw còn mới hơn DGN vẫn dùng lại không cần MicroStation; đo 24/10/2026: mở file 0,7 s, xuất DXF 3,5 s, đọc DXF 0,8 s ≈ 5 s/file tuần tự), rồi giai đoạn 2 dựng thửa song song (`--song-song`, mặc định số nhân CPU − 1). Dòng cuối `XONG: n/m tờ ghi vào … , k lỗi`: m = số tờ giai đoạn 2 dựng, n = số tờ đó ghi không lỗi, k = lỗi cả hai giai đoạn (file không đọc được ở giai đoạn 1 không trừ vào n — trước 29/10/2026 có trừ nên báo "0/2 tờ" khi 2 tờ đã ghi, rà soát T9-904); có lỗi thì mã thoát 1.
- `scripts/xuat_ban_do_ngam.py` (hoặc `xuat_ban_do_ngam.bat`) khởi chạy việc này như tiến trình ngầm tách rời (DETACHED_PROCESS, log `data/_he_thong/ban_do/xuat_<thời điểm>.log`, pid ở `dang_chay.pid`; `--trang-thai`, `--dung`) để sửa code / khởi động lại giao diện không làm gián đoạn. Chế độ kho Drive: chỉ đọc các file .dgn cần đọc (chưa đọc / cần đọc lại / lỗi) của một bộ trên kho, qua bộ chạy kho ([kho-drive.md](kho-drive.md) mục 8.8).
  - Trong lúc chạy, trang Bản đồ khóa nút Đọc / Bỏ / tải .dgn và báo "Đang có lần đọc bản đồ ngầm (…, pid N)" (`xuat_ban_do_ngam.dang_doc_ngam`: PID trong `dang_chay.pid` còn là python **và** ra đời trước lúc ghi file — PID của lần chạy đã xong từ lâu mà Windows cấp lại cho python khác không khóa trang; rà soát T4-201, 29/10/2026).
  - `--trang-thai`, `--dung` và lần khởi chạy mới cùng kiểm như vậy (rà soát T4-202): `dang_chay.pid` của lần chạy đã xong không còn làm `--trang-thai` báo ĐANG CHẠY, khởi chạy mới bị từ chối, hay `--dung` `taskkill /T /F` nhầm cả cây máy chủ giao diện / bước đang chạy mang PID cũ.
  - `--dung` tắt python theo `dang_chay.pid` rồi quét `microstation*.pid` của **mọi địa bàn** dưới `data/` (không theo địa bàn đang chọn lúc gọi — người dùng có thể đã đổi địa bàn ở thanh bên, hay chạy kèm `--dia-ban`; rà soát T9-103), chỉ tắt PID còn là `ustation.exe`.
  - Tờ / raw ghi qua tên tạm theo tiến trình `<tờ>.json.<pid>.tmp` rồi đổi tên: lượt ngầm và Đọc lại trên trang cùng ghi một tờ thì mỗi bên đổi tên file của mình (trước 29/10/2026 tên chung `.tmp`, bên sau `FileNotFoundError`, cả lượt chết — rà soát T4-106); bộ chạy kho vẫn bỏ qua mọi `.tmp`.

### File tổng nhiều tờ

- **File tổng** nhiều tờ (`Tong bd-bs 2020.dgn`): `scripts/ban_do/khung_to.py` tìm khung tờ (hình chữ nhật cỡ phổ biến nhất trên level có nhiều khung nhất, ở đây 700 m trên Level 63, bỏ khung ngoài 720 m / ô sơ đồ phân mảnh 360 m / khung nhóm 1 400 m) và tiêu đề "TỜ SỐ N" ngay dưới mép dưới (chữ sát mép trên/trái/phải là tờ tiếp biên), ghép một-một theo khoảng cách.
- Mỗi tờ lấy đoạn trong khung nới 100 m, giữ thửa có tâm trong khung và gần tâm khung nhất (khung chồng nhau 200 m); ghi mỗi tờ một JSON như file riêng, bỏ qua tờ đã có từ file riêng (trừ `--ghi-de`).
- Số tờ trong file tổng trùng cách đánh số file DC (TỜ SỐ 81 = DC81) và có cả tờ 35, 36 của sổ theo dõi.

### Dựng đa giác và đối chiếu

- `scripts/ban_do/hinh_hoc.py` nối giao chữ T chưa có đỉnh (≤ 5 cm), tỉa cạnh cụt rồi dựng đa giác bằng thuật toán mặt đồ thị phẳng.
- Đối chiếu 23/10/2026 với sổ theo dõi (nay trang đối chiếu với Bước 1): tờ 116/117/121/153 khớp ≥ 99 %, tờ 115/122/123 khớp 43–65 % vì nhiều vùng ranh trên DGN chưa khép kín (thửa trong sổ mà không thấy trên bản đồ liệt kê ở trang Bản đồ).

### Nhãn, tọa độ và kết quả

- Nhãn gom theo đa giác chứa nó và phân loại theo nội dung (`ban_do/nhan.py`, `ban_do/ghep.py`): số thửa (bỏ số trùng số tờ; nhiều hệ đánh số thì ưu tiên level chủ đạo, số còn lại vào `so_khac`), diện tích, loại đất (mã trong `land-classification-codes.json`), tên chủ, địa chỉ; chữ TCVN3 chuyển Unicode (chuỗi mập mờ như "Phè" theo đa số cùng level).
- Tọa độ VN-2000 (kinh tuyến trục `config.VN2000_KINH_TUYEN_TRUC`, Bắc Giang 107°) → WGS84 bằng pyproj.
- Kết quả `data/<địa bàn>/ban_do/<bộ>/<tờ>.json` kèm thống kê và cảnh báo từng thửa (không số, trùng số, nhiều số trong một thửa, diện tích nhãn lệch diện tích tính > 1 m² và > 1 % — thường do ranh chưa nối hoặc nhãn cũ chưa cập nhật).
- Số tờ mặc định là số đầu trong tên file (`dc85-4.dgn` → 85, các số khác ghi `to_ung_vien`); sai thì đọc lại với `--to`.
