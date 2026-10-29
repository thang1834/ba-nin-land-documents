# Bảo mật và lưu trữ

Dữ liệu cá nhân (CCCD, GCN, ảnh trang) nằm trong `data/`, không vào kho mã; khóa API và token Google chỉ ở `.secrets/`. Những gì đã được người dùng duyệt (OCR bằng LLM, kho Google Drive) ghi kèm ngày. Chi tiết kho Drive (token DPAPI, chia sẻ theo địa bàn, yêu cầu) ở [kho-drive.md](kho-drive.md); cài khóa API ở [cai-dat.md](cai-dat.md) mục 3.

Mục lục

1. [Dữ liệu cá nhân và kho mã](#1-dữ-liệu-cá-nhân-và-kho-mã)
2. [OCR bằng LLM](#2-ocr-bằng-llm)
3. [Kho Google Drive](#3-kho-google-drive)
4. [Khóa API](#4-khóa-api)
5. [Không xóa, không ghi đè](#5-không-xóa-không-ghi-đè)

---

## 1. Dữ liệu cá nhân và kho mã

- `data/<tỉnh>/<phường>/`, `data/chuan/` chứa dữ liệu cá nhân: không commit (đã có `.gitignore`), không sao chép ra ngoài đơn vị. Log chỉ ghi tên file, mã hồ sơ, số lượng.
- File tạm ngoài `data/` (rà soát T4-111 / T9-201 / T9-902, 29/10/2026): bản chuyển đổi Excel TDP của LibreOffice (`%TEMP%\gtdd_xlsx_*`) xóa ngay sau khi nạp (file đang bị phần mềm diệt virus / lập chỉ mục giữ thì để lại, không làm hỏng lần đọc — rà soát RV-8); DXF tạm của đọc bản đồ (`%TEMP%\gtdd_<tờ>_<pid>*.dxf`, gồm file model phụ — có nhãn chủ sử dụng) xóa ngay khi đọc xong hay lỗi, file sót của lần bị Hủy / `--dung` dọn ở lần đọc sau (cũ hơn 1 giờ). Trước ngày đó cả hai nằm lại `%TEMP%` mãi — máy đã chạy bản cũ thì xóa tay `%TEMP%\gtdd_xlsx_*` và `%TEMP%\gtdd_*.dxf`. Hồ sơ LibreOffice `data/_he_thong/libreoffice/p<pid>/` không chứa dữ liệu, xóa khi tiến trình thoát.
- Vùng tạm kho (`GTDD_KHO_TAM`, mặc định `C:\GTDD_TAM`) siết quyền bằng `icacls` để chỉ tài khoản Windows đang chạy đọc được; ổ không có quyền NTFS (USB / exFAT) thì không siết được — bộ chạy in `⚠ Không siết được quyền vùng tạm …` (T4-205). Máy dùng chung nhiều tài khoản: để vùng tạm trên ổ NTFS.
- Kho mã git (tạo 25/10/2026) gồm code, test, tài liệu, mẫu Word và bảng tra. `.gitignore` loại: `data/` trừ `templates/` và README, mẫu Excel `data/templates/excel/*.xlsx` (báo cáo thật 20-10), `data/cau_hinh.json`, `.secrets/`, `tools/tessdata/*.traineddata`, `graphify-out/`, `.claude/settings.local.json`, cache Python, file khóa Office `~$*`.
- Lưu ý: `tests/test_ocr_modules.py`, `tests/test_review_roundtrip.py` và vài chú thích trong `scripts/ocr/extract.py` còn chép nguyên dòng OCR thật (họ tên, số CCCD/CMND, số phát hành GCN) — người dùng chọn giữ nguyên; kho chỉ để nội bộ, muốn đưa lên kho dùng chung thì thay bằng dữ liệu giả trước.

---

## 2. OCR bằng LLM

- **OCR bằng LLM (từ 22/10/2026, người dùng xác nhận):** ảnh từng trang GCN/CCCD đi qua 9router cục bộ tới nhà cung cấp GPT. Việc này cần được đơn vị cho phép theo quy định bảo vệ dữ liệu cá nhân; muốn giữ cục bộ hoàn toàn phải bật lại Tesseract (`config.TESSERACT_ENABLED = True`, `OCR_ENGINE = 'tesseract'`), chất lượng thấp hơn nhiều.

---

## 3. Kho Google Drive

- **Kho Google Drive (kế hoạch người dùng duyệt 26/10/2026):** dữ liệu cá nhân (CCCD, GCN, ảnh trang) sẽ lưu trên Drive của một Gmail kho riêng, chia sẻ theo từng thư mục địa bàn cho Gmail từng người; người không được chia sẻ không thấy. Token Google mã hóa DPAPI trong `.secrets/`, không qua biến môi trường/tham số/log; token kho chỉ ở máy quản trị. Cũng cần đơn vị cho phép như việc OCR bằng LLM.

---

## 4. Khóa API

- Khóa API chỉ đọc từ biến môi trường, không ghi vào code/log/chat; lộ khóa thì tạo khóa mới.

---

## 5. Không xóa, không ghi đè

- Script không xóa, không ghi đè kết quả (Bước 4 `--ghi-de` chỉ chuyển kết quả cũ vào `_cu_<thời gian>/`); việc lưu/xóa hồ sơ theo quy định đơn vị.
