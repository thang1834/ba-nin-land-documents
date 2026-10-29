# Bảo trì và quy ước sửa code

Quy ước khi sửa mã nguồn, giao diện, mẫu và quy tắc trích trường; chỗ ghi quyết định nghiệp vụ; mốc các quyết định đã chốt. Quy ước bắt buộc cho mọi lần sửa (tài liệu đi cùng code, test, graphify) nằm ở [CLAUDE.md](../CLAUDE.md).

Mục lục

1. [Tài liệu đi cùng code](#1-tài-liệu-đi-cùng-code)
2. [Cấu hình](#2-cấu-hình)
3. [Sau khi sửa code: test và graphify](#3-sau-khi-sửa-code-test-và-graphify)
4. [Giao diện web](#4-giao-diện-web)
5. [Quy tắc trích trường và mẫu GCN](#5-quy-tắc-trích-trường-và-mẫu-gcn)
6. [Thay mẫu Excel, mẫu Word](#6-thay-mẫu-excel-mẫu-word)
7. [Quyết định nghiệp vụ và mốc thời gian](#7-quyết-định-nghiệp-vụ-và-mốc-thời-gian)
8. [Giữ mã đóng gói được](#8-giữ-mã-đóng-gói-được)

---

## 1. Tài liệu đi cùng code

Mỗi khi sửa code làm thay đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi, cập nhật tài liệu trong cùng lần sửa (chi tiết ở [CLAUDE.md](../CLAUDE.md)):

- `README.md` — phần cốt lõi: kiến trúc vài dòng, cài đặt / chạy nhanh, bảng trạng thái, số test, mục lục `docs/`.
- `docs/` — tài liệu kỹ thuật: [kien-truc.md](kien-truc.md) (luồng, cây thư mục, cấu hình, bảng thành phần), [cac-buoc.md](cac-buoc.md) (tham số và quy tắc từng bước, báo cáo ngày, bản đồ DGN), [giao-dien.md](giao-dien.md) (từng trang, thanh bên), [kho-drive.md](kho-drive.md) (kho Google Drive + Sheets), [loi-thuong-gap.md](loi-thuong-gap.md) (bảng lỗi), [bao-mat-luu-tru.md](bao-mat-luu-tru.md), [dong-goi.md](dong-goi.md) (đóng gói phát máy khác), file này.
- `HUONG_DAN_SU_DUNG.md` — hướng dẫn cho người vận hành; `ui/core/huong_dan.py` — trang Hỏi đáp trong giao diện, mục 8 Hỏi đáp của HUONG_DAN phải giống từng chữ (test `test_huong_dan_moi_muc_co_dung_mot_tieu_de`).
- `--help` của script và docstring đầu file khi thêm/bỏ tham số.

---

## 2. Cấu hình

- `scripts/config.py`: cây thư mục qua `duong_dan(root, dia_ban)` và `thu_muc_dot(ma_dot)`, `--dia-ban` / `GTDD_DIA_BAN`, `DIA_DANH_KY`, công cụ ngoài, `OCR_ENGINE`, `LLM_PROVIDERS`/model, `VN2000_KINH_TUYEN_TRUC` và `BAN_DO_KHUNG_WGS84` — mô tả đầy đủ ở [kien-truc.md](kien-truc.md) mục 6.
- File nguồn Bước 1 không cấu hình ở đây mà truyền qua tham số.
- **Ghi file mà tiến trình / tab khác có thể đang đọc** (`data/cau_hinh.json`, tờ bản đồ, báo cáo ngày, trạng thái vùng tạm): ghi ra file tạm **tên riêng mỗi tiến trình** (`<tên>.<pid>….tmp`) rồi `os.replace` — không `write_text` thẳng (cắt file về 0 byte trước khi ghi), không dùng tên tạm chung (hai bên cùng ghi thì bên đổi tên sau `FileNotFoundError`). Mẫu: `config._ghi_cau_hinh`, `xuat_ban_do._ghi_json`, `bao_cao_ngay.NguonMay.ghi_bao_cao` (rà soát 29/10/2026).
- Bản sao dự án còn cấu trúc cũ: chạy `python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban <tỉnh>/<phường>` (rồi `--xac-nhan`) một lần.
- **Chuỗi tiếng Việt từ ngoài vào** (ô Excel, text OCR, tên file trên kho, ô nhập trên giao diện) chuẩn hóa NFC ngay tại biên đọc bằng `config.nfc` (chuỗi) / `config.nfc_o` (ô bảng, giữ kiểu số) — không so chuỗi thô ở sâu bên trong; tên gõ tay (TDP, bộ bản đồ, tên sheet) so bằng `config.chuan_tdp`; tìm kiếm không dấu bằng `config.khong_dau`. Ngoại lệ: `ocr.extract.fold` phải giữ nguyên độ dài để truy ngược offset nên NFC làm ở `llm_page`, `_fill_words`, `text_layer` trước khi text vào parser.

---

## 3. Sau khi sửa code: test và graphify

- Sau khi sửa code: `python -X utf8 -m pytest tests -q` (số test hiện tại ghi ở [README](../README.md); chỉ dữ liệu giả, không cần MicroStation; log Bước 1 ghi vào thư mục tạm) rồi `graphify update .` nếu dùng đồ thị tri thức (đồ thị ở `graphify-out/`, không sửa tay, nằm trong `.gitignore`).
- Thêm/sửa test đi kèm thay đổi; test đọc tài liệu: `tests/test_ui_pages.py` so trang Hỏi đáp với `HUONG_DAN_SU_DUNG.md`.

---

## 4. Giao diện web

- Logic để trong `ui/core/*.py` (thuần Python, có test) hoặc trong `scripts/`; thân trang cần streamlit để ở `ui/trang/` (`chay_buoc.py` dùng chung hai trang Chạy bước); trang `ui/views/*.py` chỉ gọi.
- Thêm bước mới = thêm mục trong `ui/core/commands.py` (`STAGES`, `build_argv`), đưa số bước vào `LUONG[...]['buoc']` của luồng và `LUONG_CUA_BUOC`, rồi thêm ô nhập trong `ui/trang/chay_buoc.py`.
- Sau khi sửa chỉ cần F5 (`ui/core/nap_lai.py`); riêng `runner.py`, `nap_lai.py`, `scripts/kho/loi.py` (lớp lỗi kho giữ một bản suốt tiến trình để `except KhoLoi` của phiên đang chạy lượt vẫn bắt được lỗi do gói vừa nạp lại ném), `config.toml` thì khởi động lại server. Khói thử trang bằng `tests/test_ui_pages.py` (`streamlit.testing.v1.AppTest`).
- Ô Streamlit có `key` giữ lựa chọn cũ qua các lượt và bỏ qua `index`/`default`: khi giá trị "đang làm" đổi bằng code (tạo/đổi địa bàn, lưu rà soát…) phải gán `st.session_state[key]` TRƯỚC khi vẽ ô trong lượt (mẫu: `_chon_dia_ban`/`_chon_tdp` trong `ui/app.py`, cờ `rs_nhay` ở trang Rà soát OCR) hoặc đổi key theo ngữ cảnh (`tdp1_<file>` ở Bước 1); nếu không, nhánh "ô ≠ đang làm" sẽ đổi ngược về giá trị cũ (lỗi nút Tạo địa bàn 25/10/2026).
- Mô tả từng trang ở [giao-dien.md](giao-dien.md); chế độ kho trên giao diện (`ui/core/kho_ui.py`) ở [kho-drive.md](kho-drive.md) mục 8.

---

## 5. Quy tắc trích trường và mẫu GCN

- Sửa quy tắc trích trường: thêm test với đúng dòng OCR gặp phải (`tests/test_ocr_modules.py`), rồi `--phan-tich-lai` trên phiên đã OCR để kiểm; đo tiến bộ bằng chấm điểm theo bộ chuẩn ([cac-buoc.md](cac-buoc.md) mục 5).
- Mẫu GCN đã nhận: mẫu 2009–2024 ("Thửa đất số… Tờ bản đồ…", nhiều mã kèm diện tích "(ODT): 100 m²", ghi chú "tách (ra) từ thửa…" là thửa gốc, biến động chuyển quyền → chủ cũ không lập dòng) và mẫu 2003 UBND huyện ("Hộ ông (bà) : A+B", bảng tờ/thửa/diện tích theo loại, ký hiệu cũ T/Vườn giữ nguyên văn và để trống Z/AE, số vào sổ "00907 QSDĐ").
- Cột V/W (tờ/thửa BĐĐC) không có trên GCN: người rà soát tra bản đồ địa chính hiện hành để điền.

---

## 6. Thay mẫu Excel, mẫu Word

- Thay mẫu Excel: cập nhật hằng số sheet/cột trong `scripts/ocr/excel_report.py`, chạy test `test_write_report_structure` (mẫu hiện tại và cách thay xem `data/templates/excel/README.md`).
- Thay mẫu Word: giữ placeholder `{{...}}`, sao lưu bản cũ cạnh mẫu (ví dụ `data/templates/word/_cu/`).

---

## 7. Quyết định nghiệp vụ và mốc thời gian

Quyết định nghiệp vụ đã chốt với người dùng được ghi ngay tại chỗ dùng trong code (ghi ngày) và trong tài liệu kỹ thuật: [cac-buoc.md](cac-buoc.md) (quy tắc từng bước), [giao-dien.md](giao-dien.md) (hành vi trang), [kho-drive.md](kho-drive.md) (kho Drive). Các mốc chính, theo ngày ghi trong tài liệu:

| Ngày | Quyết định / sự kiện | Chi tiết ở |
|---|---|---|
| 22/10/2026 | Tắt Tesseract, OCR bằng LLM qua 9router (người dùng xác nhận); tự xoay trang; màu hàng `ra_soat.xlsx`; quy tắc đọc thêm; chấm điểm 70/80 → 78/80 trên 6 hồ sơ thật | [cac-buoc.md](cac-buoc.md) mục 5, [bao-mat-luu-tru.md](bao-mat-luu-tru.md) |
| 23/10/2026 | Bỏ ô nhập khóa trên giao diện; địa chỉ thửa 2 cấp và mã xã (`ocr/dia_chi.py`); chọn level ranh thửa (tờ 122/123 lên 97 %); nền bản đồ Google chỉ dùng nội bộ; bảng trạng thái kiểm thử | [cai-dat.md](cai-dat.md), [cac-buoc.md](cac-buoc.md) mục 5 và 10, [giao-dien.md](giao-dien.md) mục 6, [kien-truc.md](kien-truc.md) mục 7 |
| 24/10/2026 | "Phiên" thay "đợt"; cây dữ liệu theo địa bàn và phiên; bộ bản đồ trước / sau quy hoạch; nguồn dữ liệu bản đồ là Bước 1 (Bước 2, 3 tùy chọn); tự lưu cập nhật thửa, không nút Lưu; chỉ nhúng tờ đang chọn; gọi việc là "đọc" không "xuất"; mã bộ tự sinh từ tên; lỗi treo DXF tên có dấu; dọn dữ liệu | [kien-truc.md](kien-truc.md) mục 3, [giao-dien.md](giao-dien.md) mục 6, [cac-buoc.md](cac-buoc.md) mục 10 |
| 25/10/2026 | Tạo kho mã git; lỗi nút Tạo địa bàn (bẫy `key` Streamlit, mục 4 ở trên) | [bao-mat-luu-tru.md](bao-mat-luu-tru.md) |
| 26/10/2026 | Kế hoạch kho Google Drive được duyệt; OAuth để ở chế độ Testing; chạy thật giai đoạn 2–4 với dữ liệu giả; rà soát bảo mật yêu cầu; lịch việc nền máy quản trị | [kho-drive.md](kho-drive.md) |
| 27/10/2026 | Giao diện chế độ kho, đọc bản đồ trên kho và chuyển `data/` lên kho chạy thật; tăng tốc chuyển lên sau lần chuyển Việt Yên thật; sửa hiển thị pha bộ chạy | [kho-drive.md](kho-drive.md) mục 8 và 9 |
| 28/10/2026 | OCR chỉ chạy ở máy có 9router (Bước 0 luồng OCR chỉ ⚠); báo cáo ngày theo mẫu của phường; mẫu Bước 5 là bản trắng theo kho mã; phát máy khác bằng gói ZIP biên dịch Nuitka, không kèm mã nguồn, giao diện vẫn là tab trình duyệt | [cac-buoc.md](cac-buoc.md) mục 1, 5, 7, 9; [dong-goi.md](dong-goi.md) |
| 28/10/2026 | File Cẩm Lý có 11 ô gõ dấu tổ hợp (Unicode NFD) làm Bước 2 báo xung đột giả → chuẩn hóa NFC ở **mọi biên đọc** (ô Excel, text OCR, tên file trên kho, ô nhập trên giao diện: `config.nfc` / `nfc_o`), tên gõ tay so bằng `config.chuan_tdp`, ô Tìm sổ gấp dấu (`config.khong_dau`), giá trị dropdown ngoài danh mục không vỡ trang; giá trị ghi ra file từ nay là NFC; `ocr.extract.fold` không chuẩn hóa (giữ offset) | [cac-buoc.md](cac-buoc.md) mục 2, 3, 5, 7; [giao-dien.md](giao-dien.md) mục 2.4, 3.5, 4, 5, 6; [loi-thuong-gap.md](loi-thuong-gap.md) mục 2, 7; [kho-drive.md](kho-drive.md) mục 3 |
| 29/10/2026 | Rà soát khóa / điều phối / việc nền trên kho: kho ≥ 95 % **chặn thật** (người dùng chốt — bộ chạy không đẩy, giữ vùng tạm, Đẩy tiếp sau khi dọn; *Sẵn sàng?* ❌); máy `--tham-gia` tỉnh dậy kiểm lại manifest (dừng nếu phiên vừa bị tiếp nhận lại); ID thư mục đã nhớ kiểm lại sau 10 s; Đẩy tiếp / Giải phóng khóa không đụng lần chạy còn sống ở tiến trình khác; việc nền: hai lượt chồng nhau không kẹt, một yêu cầu lỗi không chặn cả lượt; values.append không gửi lại mù sau lỗi mạng; ô ghi nhầm vì dòng bị dời được trả lại giá trị cũ | [kho-drive.md](kho-drive.md) mục 4.3, 4.5, 5.1, 5.3, 5.5, 6.2, 7.1, 7.2; [loi-thuong-gap.md](loi-thuong-gap.md) mục 7 |
| 29/10/2026 | Người dùng chốt bốn điểm rà soát kho: (1) **giữ 2 đọc + 2 ghi Sheets mỗi ô** khi trang Bản đồ tự lưu cập nhật thửa — không gộp ghi ô + `_NHAT_KY` một `batchUpdate`, không bỏ `_kiem_lai` (đọc lại cột khóa để ghi lại đúng dòng khi dòng bị dời), an toàn hơn tiết kiệm hạn mức; câu lỗi 429 nói rõ "quá hạn mức … chờ khoảng một phút rồi sửa lại ô"; (2) thêm dòng phiên mới vào `TRANG_THAI` trong **khóa ngắn `<địa bàn>:trang_thai`** (đọc lại bảng trong khóa), không tự xóa dòng thừa; (3) kho ≥ 95 % **chặn cả nút tải file lên** giao diện **và Bước 4 `--tham-gia`** (dừng trước hồ sơ mới), cùng câu với bộ chạy; (4) **giữ chặn đọc bản đồ khi MicroStation đang mở**, câu báo chỉ cách tắt (đóng cửa sổ; bản ngầm còn sót thì Hủy / `ustation.exe` trong Task Manager). Thanh bên không đếm lần chạy còn sống là "chưa đẩy xong" | [kho-drive.md](kho-drive.md) mục 4.5, 5.5, 7.2, 8.1, 8.3; [cac-buoc.md](cac-buoc.md) mục 5, 10; [loi-thuong-gap.md](loi-thuong-gap.md) mục 7 |
| 29/10/2026 | Thành viên xin địa bàn mới bằng nút **Gửi yêu cầu cho quản trị** trong hộp Thêm địa bàn (yêu cầu loại `dia_ban` trên kho, `kho/yeu_cau.py`) thay vì nhắn lệnh tay; quản trị tạo kèm chia sẻ một bấm ở trang Quản trị kho; việc nền không tự tạo địa bàn | [kho-drive.md](kho-drive.md) mục 5.3, 8.9; [giao-dien.md](giao-dien.md) 2.3, 9.1 |
| 29/10/2026 | Bước 0 *Sắp xếp* trên kho đụng lượt tài khoản kho kéo thả cả cây `<Mã>/` lên web Drive → dừng ở `Đã có … — không di chuyển đè`, để lại 5 file trùng tên trong 3 thư mục. Sắp xếp trên kho nay chưa chạy khi cây vừa có mục tạo ngoài app máy này (5 phút), dừng và báo số file đã dời khi cây đổi giữa chừng; Bước 0 mục [3] báo ⚠ file/thư mục trùng tên trên kho (`Kho.trung` trước đó không bước nào báo) | [kho-drive.md](kho-drive.md) mục 3, 7.2; [loi-thuong-gap.md](loi-thuong-gap.md) mục 3 |
| 29/10/2026 | Người dùng chép thẳng .dgn lên Drive cho nhanh: `xuat_ban_do_ngam.bat` ở chế độ kho nay chạy ngầm bộ chạy kho, chỉ đọc các file cần đọc (chưa đọc / cần đọc lại / lỗi) của một bộ — cùng luật với nút *Đọc N file cần đọc* (`kho/to_ban_do.CAN_DOC`); trước đó .bat chỉ chạy trên máy và ở chế độ kho bị chặn ngầm | [kho-drive.md](kho-drive.md) mục 8.8; [cac-buoc.md](cac-buoc.md) mục 10; [loi-thuong-gap.md](loi-thuong-gap.md) mục 6 |

---

## 8. Giữ mã đóng gói được

Gói phát máy khác ([dong-goi.md](dong-goi.md)) biên dịch `scripts/` và `ui/` bằng Nuitka và chỉ giữ file vỏ `.py`. Mã chạy được trên máy dev mà vi phạm các quy ước dưới đây thì sẽ hỏng trong gói. `tests/test_dong_goi.py` kiểm các quy ước này trên mã thật.

- **Script chạy bằng dòng lệnh** phải có `main()`, và khối `if __name__ == '__main__':` chỉ gọi `main()` hoặc `sys.exit(main())`. Vỏ trong gói gọi đúng hàm đó.
- **Nạp script bằng tên module**, không nạp theo đường dẫn file:
  - giao diện dùng `core.paths.load_script('x.py')`;
  - script và test dùng `importlib.import_module('<tên>')`;
  - không dùng `spec_from_file_location`, vì nó sẽ nạp file vỏ thay cho bản biên dịch.
- **Trang `ui/app.py`, `ui/views/*.py`**, vì bản dựng bọc cả thân trang vào hàm `ve()`:
  - không dùng `global` / `nonlocal`, `__file__`, `from __future__`, `import *`;
  - không có dòng chỉ chứa một biểu thức mà không phải lời gọi hàm. Streamlit "magic" tự hiện dòng đó ở trang nguồn nhưng bản biên dịch thì không; viết `st.write(...)`.
- **Không dựa vào docstring lúc chạy** (`__doc__`, `description=__doc__`), vì bản biên dịch xóa docstring.
- **Thư mục mã mới** dưới `scripts/` hay `ui/` phải là gói (có `__init__.py`) để được biên dịch cả gói. Cần file dữ liệu cạnh mã thì đặt trong `data/templates/`.
- **Phần quản trị không vào gói** (`dong_goi.QUAN_TRI`: trang Quản trị kho, `core/quan_tri_kho.py`, `kho_chia_se.py`, `kho_nhan_so_huu.py`, `kho_chuyen_len.py`, `kho_keo_ve.py`):
  - mã người dùng chỉ được import các module này **trong hàm** mà chỉ phần quản trị gọi, không import ở cấp module (`test_ma_phat_hanh_khong_import_quan_tri_o_cap_module`);
  - thêm file quản trị mới thì ghi vào `QUAN_TRI`; chỗ nào trong app chỉ dành cho quản trị thì kiểm `config.BAN_PHAT_HANH`;
  - test dùng phần không phát gắn `@pytest.mark.ngoai_goi` (bỏ qua khi chạy trên bản đóng gói).
