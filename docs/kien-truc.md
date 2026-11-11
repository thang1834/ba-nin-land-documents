# Kiến trúc hệ thống

Bộ công cụ dòng lệnh (Python) cho hai luồng công việc của phường Việt Yên, chạy được cho từng tổ dân phố với bộ file riêng; giao diện web cục bộ (máy chủ FastAPI `scripts/may_chu_giao_dien.py` + trang Vue, chỉ 127.0.0.1:8501) chỉ gọi lại đúng các script này. Tài liệu này mô tả luồng xử lý, mô hình địa bàn / phiên / tổ dân phố, cây thư mục dữ liệu và mã nguồn, cấu hình chung và trạng thái từng thành phần. Lệnh và quy tắc từng bước xem [cac-buoc.md](cac-buoc.md); giao diện xem [giao-dien.md](giao-dien.md); kho dữ liệu chung Google Drive xem [kho-drive.md](kho-drive.md); cài đặt xem [cai-dat.md](cai-dat.md).

Mục lục

1. [Hai luồng công việc](#1-hai-luồng-công-việc)
2. [Luồng xử lý](#2-luồng-xử-lý)
3. [Địa bàn, phiên và tổ dân phố](#3-địa-bàn-phiên-và-tổ-dân-phố)
4. [Cây dữ liệu `data/`](#4-cây-dữ-liệu-data)
5. [Cây mã nguồn](#5-cây-mã-nguồn)
6. [Cấu hình `scripts/config.py`](#6-cấu-hình-scriptsconfigpy)
7. [Các thành phần và trạng thái](#7-các-thành-phần-và-trạng-thái)

---

## 1. Hai luồng công việc

1. **Dữ liệu đất đai**: Excel của tổ → gộp/lọc/phân loại thửa → sổ theo dõi xác minh chủ và GCN → đơn đăng ký Word.
2. **Hồ sơ quét**: PDF GCN + CCCD → OCR (GPT qua 9router; Tesseract đang tắt) → bảng rà soát cho người kiểm → báo cáo thu thập theo mẫu Excel, tính lại công thức và kiểm.

Hướng dẫn cho người vận hành là [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md); mục 8 **Hỏi đáp** của file đó cũng là trang **Hỏi đáp** của giao diện (xem [giao-dien.md](giao-dien.md), mục 8). Bộ `docs/` là tài liệu kỹ thuật.

Giới hạn của OCR (chỉ hỗ trợ, không xác nhận pháp lý) ghi ở [cac-buoc.md](cac-buoc.md), mục 5.

---

## 2. Luồng xử lý

```text
Excel gốc (data/<địa bàn>/dau_vao/excel/)                                   PDF/ZIP/ảnh (data/<địa bàn>/dau_vao/ho_so_quet/<thôn>/)
  → Bước 0 --luong excel: công cụ, Excel đủ cột, mã phiên  → (giao diện: đếm hồ sơ của thôn, khóa nếu không có model OCR)
         (không cần khóa OCR)                                    Bước 4 xếp PDF rời vào <Mã>/, ghép ảnh thành PDF
  → Bước 1 chuẩn hóa khóa tờ_thửa, gộp --moi (ưu tiên)     → giải nén an toàn → kiểm tên file, ghép mã hồ sơ
         với --cu, báo khác biệt; lọc thu hồi; tách UBND         → render trang → xoay thẳng → OCR (GPT qua 9router)
         (Tên chủ → Thông tin chủ); lọc đã xử lý                → trích GT/GCN có nguồn → tách người–thửa
         (--da-xu-ly); phân loại Đất ở / NN × có/chưa chủ        → ra_soat.xlsx (hàng đỏ / xanh / vàng)
  → Bước 2 sổ theo dõi từng thửa (nhập tay)                → NGƯỜI RÀ SOÁT đối chiếu ảnh, sửa, đặt Đã kiểm/Loại bỏ
  → Bước 3 đơn Word cho thửa đã xác minh + chưa cấp GCN    → Bước 5 sao chép mẫu, điền BIEU 01 (giữ công thức mẫu)
                                                                 Xem lại / DoiChieu → tính lại (LibreOffice) → kiểm
                                                                 → tự đánh dấu sổ theo dõi (Đã thu GCN / CCCD + mã + phiên)
```

- Luồng Excel mở đầu bằng **Bước 0** kiểm tra (`scripts/0_kiem_tra.py --luong excel`); luồng OCR không còn Bước 0 trên giao diện từ 02/11/2026 (Bước 4 tự kiểm đầu vào khi chạy), `--luong ocr` vẫn chạy tay; không truyền `--luong` thì kiểm cả hai.
- **Tiếp nhận hồ sơ từ điện thoại** (09/11/2026, [cac-buoc.md](cac-buoc.md) mục 5c, [giao-dien.md](giao-dien.md) mục 3b): máy chủ `scripts/may_chu_tiep_nhan.py` (FastAPI, cổng `config.MAY_CHU_CONG` = 8510, chạy kèm `chay_giao_dien.bat`) nghe trên mạng LAN; điện thoại mở trang tĩnh `data/templates/may_chu/`, ghép nối bằng PIN phiên dùng chung sau khi trang Tiếp nhận bấm **Mở nhận hồ sơ** (`may_chu/thiet_bi.py`; nút tự mở tường lửa và khởi động máy chủ), chọn thôn, tải từng ảnh GCN / GT (chuẩn hóa `may_chu/anh.py`: xoay EXIF, cạnh ≤ 2500 px, JPEG, bỏ EXIF) vào **vùng chờ** `data/<địa bàn>/tiep_nhan/<ngày>/<id>/` (`may_chu/kho_tam.py`: `ho_so.json` + `GCN 1.jpg`…); trang GCN đầu qua RapidOCR đọc mã GCN (`may_chu/goi_y_ma.py`, không gửi ảnh ra ngoài), người chụp không xác nhận — *Hoàn tất* đưa hồ sơ sang *chờ chuyển*. Trang **Tiếp nhận hồ sơ** của giao diện sửa mã (hàng *cần kiểm* lên đầu) rồi **Chuyển vào thư mục quét và OCR** (`may_chu/chuyen.py`): dựng `<Mã> - GCN.pdf` / `- GT.pdf` (không kèm `_anh_da_ghep/`, ảnh gốc ở lại vùng chờ) trong `tiep_nhan/_chuyen/<id>/` rồi **một lần `rename`** sang `dau_vao/ho_so_quet/<thôn>/<Mã>/` — Bước 4 đang chạy không thấy hồ sơ dở — rồi chạy Bước 4 từng thôn qua JobRunner. Vùng chờ nằm ngoài `ho_so_quet` vì `ingest.phan_tich_nguon` đọc cả thư mục bắt đầu bằng `_`. Cùng máy chủ (10/11/2026): điện thoại chụp CCCD hai mặt + ký cho **đơn đang mở** của trang Nhập đơn đăng ký (`/api/don…`, `may_chu/don.py` — `data/_he_thong/tiep_nhan/_don/<id>/`, theo máy; `may_chu/cccd.py` cắt + nắn thẻ, đọc mã QR rồi RapidOCR, chuẩn hóa chữ ký — offline); trang Nhập đơn (bản Streamlit 11/11/2026; giao diện mới chưa nối) tự điền họ tên / số, in kèm chữ ký + trang CCCD, Tải PDF, **Lưu vào hồ sơ** thành hồ sơ đơn ĐKĐĐ chưa có GCN trong `bieu_mau_da_ky/<thôn>/CHUACOGIAY_…/` (thư mục Bước 4 `--loai ddk` đọc).
- **Đổi tên PDF hồ sơ quét theo mã GCN** (thí điểm 10/11/2026, [cac-buoc.md](cac-buoc.md) mục 5d, [giao-dien.md](giao-dien.md) mục 3d): trang rời **Đổi tên theo mã GCN** làm trên một thư mục bất kỳ của máy (không theo địa bàn) — mỗi PDF nằm ngay trong thư mục là một hồ sơ quét gộp; `scripts/doi_ten_gcn.py` dựng trang 1 (rồi trang 2) → `may_chu/goi_y_ma.doc_ma` (RapidOCR, offline) → tùy chọn (tắt sẵn, để so sánh) model OCR đọc lại riêng ảnh cắt dòng mã → người xem ảnh mã, sửa / tick → `os.rename` thành `<Mã>.pdf` (hoặc `<Mã>-GCN.pdf` khi bật *Nối -GCN vào tên*; không ghi đè), mỗi lần bấm đổi một file nhật ký `nhat_ky_doi_ten_<ngày>_<giờ>.xlsx` trong chính thư mục; đọc song song bằng tiến trình con theo gợi ý từ CPU / RAM; bộ nhớ đọc mã ở `data/_he_thong/doi_ten/`. Chưa nối vào Bước 0 / Bước 4.
- Mọi bước chạy được bằng dòng lệnh ([cac-buoc.md](cac-buoc.md)) **hoặc** giao diện web cục bộ (`chay_giao_dien.bat`, [giao-dien.md](giao-dien.md)).
- **Đơn đăng ký đất đai chưa có GCN** (05/11/2026): đơn đã ký (in từ Bước 3) + CCCD quét về đặt mỗi hồ sơ một thư mục con trong `dau_vao/bieu_mau_da_ky/<thôn>/` → Bước 4 `--loai ddk` (chế độ *OCR đơn ĐKĐĐ* trên trang Chạy bước OCR) nhận trang đơn / CCCD theo nội dung, đọc tờ / thửa, đặt mã `CHUACOGIAY_<mã xã>_<tờ>_<thửa>`, tách `<Mã> - GCN.pdf` / `<Mã> - GT.pdf`, phiên riêng `dot/ddk_<thôn>/` → cùng trang Rà soát OCR (ô C khóa, tự tính từ T/U) → Bước 5 BIEU 01 *Loại 5*, file xuất `<C>-GCN.pdf` / `<C>-GT.pdf`, sổ theo dõi *Đã thu CCCD* — `scripts/ocr/don_dkdd.py`, [cac-buoc.md](cac-buoc.md) mục 5b.
- Trên giao diện mỗi luồng là một trang **Chạy bước** riêng với thanh bước của luồng (Chạy bước Excel: 0 → 1 → 2 → 3; Chạy bước OCR: 4 → 5); giao diện chỉ gọi lại đúng các script này.
- Ngoài hai luồng còn có: trang **Bản đồ** (đọc bản đồ địa chính .dgn, tô màu theo Bước 1, cập nhật từ thực địa — [giao-dien.md](giao-dien.md) mục 6, [cac-buoc.md](cac-buoc.md) mục 10), **Báo cáo ngày** cho phường ([cac-buoc.md](cac-buoc.md) mục 9), trang **Tiến độ** (tiến độ mọi địa bàn, biểu đồ tuần / tháng — [giao-dien.md](giao-dien.md) mục 7b), **Tình trạng toàn trình** ([cac-buoc.md](cac-buoc.md) mục 8) và **kho dữ liệu chung** Google Drive + Sheets ([kho-drive.md](kho-drive.md)).

---

## 3. Địa bàn, phiên và tổ dân phố

Cây dữ liệu (từ 24/10/2026) tổ chức theo **địa bàn** rồi **phiên**:

- `data/<địa bàn>` trong tài liệu là `data/<tỉnh>/<phường>` (tên không dấu, ví dụ `data/bac_ninh/viet_yen`); giao diện hiện tên có dấu (`config.ten_co_dau` — mục 6).
- Địa bàn đang làm ghi ở `data/cau_hinh.json`, chọn ở thanh bên giao diện hoặc `--dia-ban` / biến `GTDD_DIA_BAN` khi chạy script. Giao diện giữ địa bàn trong `config` của cả tiến trình: mọi tab của một giao diện dùng chung, tab khác đổi thì tab này nạp lại theo ([giao-dien.md](giao-dien.md) mục 2.3).
- `cau_hinh.json` ghi nguyên tử (`config._ghi_cau_hinh`: file tạm `cau_hinh.json.<pid>_<luồng>.tmp` rồi `os.replace`, thử lại khi Windows báo đích đang mở): tiến trình / tab khác đọc đúng lúc đang ghi thấy bản cũ hoặc bản mới, không thấy file rỗng (trước 29/10/2026 `write_text` cắt file về 0 byte — người đọc trúng khe nhận địa bàn `None`, `kho.che_do()` `local`; rà soát T3-307 / T4-102). Các hàm `luu_tdp` / `luu_dia_ban` / `luu_ten_dia_ban` đọc-sửa-ghi dưới một khóa luồng (`config._KHOA_CAU_HINH`): hai tab cùng lưu (một tab đổi TDP, tab kia đổi / tạo địa bàn) thì bên ghi sau không đè mất khóa bên kia vừa ghi (rà soát T3-308 / T4-101). Tiến trình khác (CLI) vẫn có thể mất một lựa chọn nếu ghi đúng cùng lúc — chỉ là lựa chọn giao diện, chọn lại được.
- Một **mã phiên** (`--dot` hoặc `--phien`) dùng chung các bước của một luồng: Bước 1–3 cho luồng Excel (mỗi tổ dân phố một phiên), Bước 4–5 cho luồng hồ sơ quét; trang Chạy bước của mỗi luồng chỉ liệt kê phiên của luồng đó.
- **OCR theo đơn vị** (người dùng chốt 29/10/2026, theo thôn 02/11/2026): đơn vị = thôn / tổ đang chọn ở ô *Thôn / TDP* của thanh bên — địa bàn có `thon.json` thì là thôn trong file (OCR không phụ thuộc Bước 1; "(cả xã)" chỉ để xuất báo cáo gom, Bước 4 khóa); chưa có thì như trước ("(cả xã)" → phường/xã: TDP trùng tên thư mục phường nếu có, không thì tên thư mục phường — `config.don_vi_ocr`, cùng một tên trên mọi máy); mỗi đơn vị một chỗ chứa hồ sơ `dau_vao/ho_so_quet/<tên đơn vị>/<Mã>/` (`config.thu_muc_nguon_ocr`) và một phiên OCR lâu dài `dot/ocr_<tên dạng mã>` (`config.phien_ocr_cua`); tải thêm bao nhiêu lần cũng vào đó, Bước 4 chỉ OCR hồ sơ chưa có kết quả ở phiên này hay phiên cũ nào của địa bàn (`config.ho_so_da_ocr`), OCR lại hồ sơ chưa OCR xong (còn trang lỗi ở phiên này — `tong_ket.json` "ho_so_chua_xong", 30/10/2026) và nối dòng vào bảng rà soát đang có — [cac-buoc.md](cac-buoc.md) mục 5. Phiên theo ngày làm trước đây (mỗi bộ hồ sơ một phiên) để nguyên, vẫn mở được ở Rà soát, Bước 5.
- Trước 24/10/2026 phiên gọi là "đợt"; thư mục `dot/` và tham số `--dot` giữ tên cũ nên phiên cũ dùng tiếp.
- **Vùng chờ tiếp nhận** `data/<địa bàn>/tiep_nhan/<YYYY-MM-DD>/<id>/` (`TIEP_NHAN_DIR`, ngang `dot/`, không nằm trong `dau_vao/`): hồ sơ chụp từ điện thoại tới khi được chuyển vào `ho_so_quet/<thôn>/`; thư mục ngày chính là **sổ thu hồ sơ theo ngày** (trang Tiếp nhận đếm `ho_so.json`: theo thôn, theo điện thoại, mã cần kiểm, mã đã sửa). Máy chủ tiếp nhận là tiến trình riêng: đọc lại địa bàn đang chọn mỗi yêu cầu (`config.chon_dia_ban` → `config.duong_dan`), không `dat_dia_ban` toàn cục; `--dia-ban` cố định khi cần. Thiết bị đã ghép nối theo máy, không theo địa bàn: `data/_he_thong/tiep_nhan/thiet_bi.json`.
- **Sổ đơn đã lưu** `data/<địa bàn>/nhap_don/<YYYY-MM-DD>/<id>/` (`NHAP_DON_DIR`, 11/11/2026): mỗi lần trang Nhập đơn đăng ký Lưu vào hồ sơ một thư mục (`don.json` + ảnh chữ ký / thẻ + `_cu_<giờ>/` hồ sơ cũ của lần sửa / xóa); thư mục ngày là **sổ đơn đã lưu theo ngày** — cột *Theo ngày* của trang, sửa / xóa / chụp lại CCCD của đơn đã lưu ([giao-dien.md](giao-dien.md) mục 3c). Chỉ chế độ máy.
- **Gỡ một hồ sơ khỏi phiên** (`ui/core/go_phien.py`, 11/11/2026 — Thu hồi hồ sơ đã chuyển ở trang Tiếp nhận, sửa / xóa đơn đã lưu ở trang Nhập đơn): không xóa gì, làm như hồ sơ OCR lại vào cùng phiên của Bước 4 — dòng của mã trong bảng rà soát đặt *Loại bỏ*, `ho_so/<Mã>/` dời vào `dot/<phiên>/_cu_<giờ>/ho_so/` (hồ sơ không còn tính là đã OCR), manifest bỏ mục, tong_ket trừ số dòng / trang, hẹn ghi sổ nền.
- **Thôn / TDP** là *profile* theo mô hình Tỉnh › Xã › Thôn / TDP (thanh bên ba ô: *Tỉnh / thành phố*, *Phường / xã*, *Thôn / TDP*): danh sách thôn trong `data/<tỉnh>/<xã>/thon.json` (sửa bằng nút ✎ Danh sách của ô — bảng thêm / sửa / bỏ từng thôn), chưa có file thì mỗi TDP một phiên Bước 1 (`--tdp`); lựa chọn lưu `data/cau_hinh.json["tdp"][địa bàn]`; thôn không có phiên Bước 1 riêng thì các trang Excel lọc thửa theo cả xã (`paths.tdp_loc`); chi tiết ô ở thanh bên và cách trang Bản đồ gộp phiên theo TDP xem [giao-dien.md](giao-dien.md), mục 2.

Bản sao dự án còn cấu trúc cũ (`data/input|processed|output`): `python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban <tỉnh>/<phường>` in bảng việc (chạy thử), thêm `--xac-nhan` để chuyển input + JSON bản đồ sang cây mới và xóa dữ liệu dẫn xuất.

---

## 4. Cây dữ liệu `data/`

```text
data/
  cau_hinh.json                 {"dia_ban": "bac_ninh/viet_yen", "tdp": {địa bàn: TDP}, "ten_dia_ban": {địa bàn: [tỉnh, phường có dấu]}}
  templates/                    mẫu Word, mẫu Excel báo cáo, bảng tra (dùng chung); may_chu/ trang điện thoại chụp hồ sơ (index.html, app.js, style.css — máy chủ tiếp nhận phục vụ)
  chuan/bo_chuan.json           bộ chuẩn chấm OCR
  <tỉnh>/<phường>/
    dau_vao/                    thứ duy nhất người dùng tự đặt vào
      excel/                    Excel TDP
      ho_so_quet/<đơn vị>/<Mã>/ PDF quét / ảnh chụp của một thôn / tổ (OCR theo đơn vị; tải lên đặt thẳng vào, Bước 4 tự xếp mỗi hồ sơ một
                                thư mục và ghép ảnh thành PDF — ảnh gốc vào <Mã>/_anh_da_ghep/; phiên theo ngày làm trước đây còn dùng
                                ho_so_quet/<bộ>/<Mã>/)
      ban_do/<bộ>/              file .dgn của phường theo bộ bản đồ (trước / sau quy hoạch…)
      bieu_mau_da_ky/<thôn>/<hồ sơ>/  đơn ĐKĐĐ đã ký + CCCD quét (PDF / ảnh, tên tùy ý) — Bước 4 --loai ddk đổi thư mục thành CHUACOGIAY_<mã xã>_<tờ>_<thửa>/
                                với <Mã> - GCN.pdf (trang đơn), <Mã> - GT.pdf (trang CCCD), _goc/ (file gốc), _anh_da_ghep/; không rõ tờ/thửa → DDK_CHUA_RO_<tên>/
    ban_do/<bộ>/<tờ>.json       thửa đọc từ file .dgn theo BỘ bản đồ (truoc_quy_hoach, sau_quy_hoach…; + raw/ cache, microstation_<pid>.pid của phiên MicroStation đang đọc)
    ban_do/bo_ban_do.json       danh sách bộ + bộ chính ({"chinh", "bo": {mã: {ten, mau}}})
    ban_do/nhat_ky_quy_chu.xlsx nhật ký quy chủ trên trang Bản đồ (chế độ máy, 05/11/2026): sửa gì, ở đâu — ô sửa ghi thẳng cột
                                Tên chủ / Ghi chú của PHAN_LOAI_DAT.xlsx (scripts/quy_chu.py)
    ban_do/CAP_NHAT_THUA.xlsx   cập nhật thửa nhập từ trang Bản đồ tới 05/11/2026 (nay chỉ chế độ kho), theo Mã tờ-thửa của BỘ CHÍNH (+ sao_luu/)
    thon.json                   danh sách thôn / TDP ({"thon": [...], "to_ban_do": {thôn: [tờ]}}; config.THON_PATH, doc_thon / doc_to_thon / luu_thon) — đơn vị OCR ở thanh bên; tờ BĐĐC của thôn cho trang Tiến độ (09/11/2026)
    dia_ban.json                mã ĐVHC cấp xã ({"ma_xa": "07519"}; config.DIA_BAN_PATH, doc_ma_xa / luu_ma_xa) — cột B báo cáo, mã CHUACOGIAY; bánh răng ⚙ ở dòng Mã xã thanh bên → ✎ Mã xã;
                                "da_lam" {"file": "Bieu 1.xlsx", "sheet": "BIEU 01"} — danh sách hồ sơ đã làm (scripts/da_lam.py; file trong dau_vao/excel/; dòng Đã làm + bánh răng ⚙ → ✎ Danh sách đã làm, 07/11/2026)
    theo_doi/THEO_DOI_GCN.xlsx  sổ theo dõi (Bước 2: xã / tờ-thửa 2 và 3 cấp; Bước 5 tự đánh dấu Đã thu + Hồ sơ GCN/GT / Đơn ĐKĐĐ + phiên) + sao_luu/
    bao_cao_ocr/                báo cáo OCR gom nhiều thôn (Bước 5 --ca-xa / nhiều --dot; config.BAO_CAO_OCR_DIR) + log/<tên>_kiem.json
    tien_do/moc_<ngày>.json   mốc chụp hàng ngày của trang Tiến độ (dòng đã kiểm, hồ sơ đã OCR, Đã thu GCN, thửa đã quy chủ… — các số không có mốc giờ; core/tien_do.chup_moc)
    tiep_nhan/<YYYY-MM-DD>/<id>/  hồ sơ chụp từ điện thoại chờ chuyển (scripts/may_chu/kho_tam.py, 09/11/2026): ho_so.json (thôn, thiết bị, mã, can_kiem, trang, sự kiện),
                                GCN 1.jpg GT 1.jpg… đã chuẩn hóa, _thu_nho/, _xoa/ (ảnh thay / bỏ, không xóa); thư mục ngày = sổ thu hồ sơ theo ngày; _chuyen/<id>/ gói bàn giao đang dựng
                                _thu_hoi/<giờ>_<id>/<Mã>/ thư mục hồ sơ đã chuyển bị Thu hồi khỏi ho_so_quet; _mo_lai.json hồ sơ máy tính mở lại để chụp (11/11/2026)
    nhap_don/<YYYY-MM-DD>/<id>/   sổ đơn đã lưu của trang Nhập đơn đăng ký (ui/core/so_don.py, 11/11/2026): don.json (mã, thôn, mẫu, họ tên, thửa, du_lieu, form, cccd, sự kiện),
                                chu_ky.png truoc.jpg sau.jpg (ảnh của phiên đơn lúc lưu), _cu_<giờ>/<Mã>/ (hồ sơ cũ của lần sửa / xóa — không xóa)
    bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx  báo cáo ngày tự tạo theo mẫu trong code (mỗi thôn / TDP của thon.json một sheet; scripts/bao_cao_ngay.py điền dòng hôm nay) + bao_cao_ngay.json (tóm tắt lần chạy)
    dot/<mã phiên>/             MỌI kết quả của một phiên (phiên OCR theo đơn vị: dot/ocr_<đơn vị>/, hồ sơ thêm dần qua nhiều lần)
      phan_loai/                Bước 1 (PHAN_LOAI_DAT.xlsx, phan_loai.json)
      bieu_mau/                 Bước 3
      ho_so/<Mã>/               Bước 4: bản sao PDF + <Mã>.json — không lưu ảnh trang từ 07/11/2026 (file tên sai → ho_so/_bo_qua/)
      manifest.json  tong_ket.json  ra_soat.xlsx
      bao_cao/  danh_gia/  log/ (<tên báo cáo>_kiem.json, sao_luu_ra_soat/)
  _he_thong/                    log_giao_dien/ (kể cả tiep_nhan.log của máy chủ tiếp nhận), tiep_nhan/thiet_bi.json (điện thoại đã ghép nối: tên, sha256 token, lần dùng cuối), tiep_nhan/_don/ (phiên đơn của trang Nhập đơn đăng ký: hien_tai.json + <id>/phien.json, truoc.jpg, sau.jpg, chu_ky.png — xóa sau 24 giờ khi mở đơn mới), khay_khong_khoi_dong_cung_windows.txt (người dùng đã tắt Khởi động cùng Windows ở menu khay), tinh_trang/, bao_cao_ngay/ (log lịch báo cáo ngày), ban_do/ (pid xuất ngầm), libreoffice/p<pid>/ (hồ sơ LibreOffice headless riêng của từng tiến trình, xóa khi tiến trình thoát), chuyen_kho/ và keo_ve/ (báo cáo chuyển lên / kéo về kho), kho_nhan_so_huu/ (log việc nền máy quản trị), kho_thu_song/ và kho_thu_sheets/ (kết quả kiểm thử sống — [kho-drive.md](kho-drive.md)) — không theo địa bàn, doi_ten/ (bộ nhớ đọc mã của trang Đổi tên theo mã GCN: <băm đường dẫn>.json, gan_nhat.txt)
```

`README.md` có ở `data/`, `data/chuan/`, `data/templates/excel/` (theo kho mã) và ở gốc mỗi địa bàn (`config.tao_dia_ban` ghi khi tạo); `dau_vao/excel/`, `dau_vao/ho_so_quet/` **không** có README — quy tắc cột Excel và cách đặt tên file quét ở HUONG_DAN_SU_DUNG.md mục 8 (câu *Excel của tổ cần những gì?*, *Quét và đặt tên file thế nào?*; người dùng chốt 29/10/2026 không sinh README trong `dau_vao/`). `.gitignore` loại toàn bộ `data/` (chứa dữ liệu cá nhân) khỏi kho mã, trừ `data/templates/` (không gồm `excel/*.xlsx`) và các README — xem [bao-mat-luu-tru.md](bao-mat-luu-tru.md).

---

## 5. Cây mã nguồn

```text
README.md, CLAUDE.md (quy ước sửa code), docs/ (tài liệu kỹ thuật + HUONG_DAN_SU_DUNG.md cho người vận hành, chuyển vào 08/11/2026), requirements.txt, .gitignore, .gitattributes (chuẩn hóa xuống dòng)
chay_giao_dien.bat          # khởi động giao diện web (127.0.0.1:8501): menu 1 cửa sổ đen / 2 ẩn vào khay hệ thống (phần PowerShell nhúng cuối file, nhật ký data/_he_thong/log_giao_dien/khay.log) / 3 thoát; tham số khay = vào thẳng khay không menu, không mở trình duyệt (shortcut Khởi động cùng Windows trong Startup của người dùng gọi qua conhost --headless; file đánh dấu đã tắt data/_he_thong/khay_khong_khoi_dong_cung_windows.txt); chạy scripts/may_chu_giao_dien.py --cong 8501 (cần ui/web/dist đã dựng); .claude/launch.json: cấu hình preview; cả hai chế độ chạy kèm máy chủ tiếp nhận hồ sơ (scripts/may_chu_tiep_nhan.py, cổng 8510 = config.MAY_CHU_CONG, nhật ký tiep_nhan.log; khay: mục Mở nhật ký tiếp nhận, Thoát tắt cả hai)
xuat_ban_do_ngam.bat        # đọc bản đồ DGN như tiến trình ngầm tách rời (gọi scripts/xuat_ban_do_ngam.py)
mo_cong_tiep_nhan.ps1       # mở cổng 8510 trên tường lửa Windows cho máy chủ tiếp nhận (chạy một lần, tự hỏi quyền quản trị; chỉ LocalSubnet, hồ sơ mạng Riêng tư / Miền; vào gói Windows)
dong_goi/dong_goi.py        # dựng gói ZIP phát máy khác: Nuitka biên dịch scripts/ ui/ thành .pyd, kèm Python → dist/ (docs/dong-goi.md); hai .bat dùng python\ của gói nếu có
ui/
  core/paths.py             # scripts/ vào sys.path, nạp script theo tên, tên hiện của địa bàn (ten_hien_dia_ban → config.ten_co_dau), liệt kê file/phiên của địa bàn đang chọn (list_dot), đơn vị OCR + hồ sơ của nó (don_vi_ocr, tinh_trang_don_vi); chon_thu_muc (hộp chọn thư mục của Windows qua tiến trình con tkinter — trang Đổi tên theo mã GCN)
  core/quan_tri_kho.py      # trang Quản trị kho, phần thuần: lượt cuối trong log việc nền, trạng thái lịch Task Scheduler (schtasks /FO CSV), gom file chờ chuyển sở hữu, nhãn việc JobRunner
  core/huong_dan.py         # trang Hỏi đáp: HOI_DAP (nhóm, câu hỏi, trả lời) + tim_hoi_dap không dấu + hoi_dap_markdown; hướng dẫn chi tiết (nghiệp vụ Scan OCR và rà soát) Markdown thuần Python
  core/thong_bao.py         # câu lỗi cho người vận hành không lộ code: cau_loi(e) / cau_chuoi / dong_log — bỏ lệnh dòng lệnh, tên lớp lỗi Python, chữ Anh thư viện
  core/tien_trinh.py        # hai trang Chạy bước: trạng thái phiên cho thanh bước (biểu tượng màu — `TRANG_THAI_BUOC`, `nhan_thanh_buoc`), đọc tiến độ i/N + ETA từ log Bước 4 và pha của bộ chạy kho (Kéo về → Chạy → Đẩy lên → Kiểm, từ dòng mốc [kho]), tóm tắt log, câu kết quả Bước 4 theo đơn vị, ước thời gian OCR, giờ máy (gio_may)
  core/tien_do.py           # trang Tiến độ, phần thuần: số liệu mọi địa bàn / từng thôn (cac_phien, theo_thon, tinh, tong_quan), việc tiếp theo, sự kiện có mốc giờ gom theo tuần / tháng (su_kien, gom), mốc chụp hàng ngày (chup_moc, doc_moc, chuoi_moc), dấu vết mtime làm khóa nhớ đệm (dau_vet)
  core/don_phien.py         # Lưu vào hồ sơ → ghi thẳng JSON + dòng Biểu 01 Đã kiểm vào phiên ddk_<thôn> từ dữ liệu gõ, không OCR (11/11/2026)
  core/so_don.py            # sổ đơn đã lưu của trang Nhập đơn (11/11/2026): SoDon — nhap_don/<ngày>/<id>/don.json + ảnh, tao / cap_nhat / doc, liet_ke_ngay (nhớ theo mtime), dem_theo_ngay, tim, thu_muc_cu
  core/go_phien.py          # gỡ một hồ sơ khỏi phiên (11/11/2026): go_ho_so (dòng rà soát → Loại bỏ, ho_so/<Mã>/ → _cu_<giờ>/, manifest / tong_ket), phien_co, so_dong_lon_nhat, thu_hoi_da_chuyen (hồ sơ đã chuyển của trang Tiếp nhận → tiep_nhan/_thu_hoi/)
  core/don_dang_ky.py       # trang Nhập đơn đăng ký, phần thuần (10/11/2026): điền ba mẫu Word của Bước 3 từ ô nhập (tao_don — ô {{…}} bằng hàm của Bước 3, giấy tờ nộp kèm theo ô nhập, ô trống → dòng chấm; Kính gửi / địa danh dòng ký theo địa bàn, ngày là hôm nay — trang không có ô cho ba thứ này), dựng HTML in khổ A4 từ chính file Word đã điền (html_don — cả ảnh chữ ký / mặt thẻ, tờ dư ít thì thu vừa trang), chữ ký + trang CCCD từ điện thoại, PDF bằng Edge / Chrome không giao diện (pdf_tu_html, tach_pdf), lưu hồ sơ đơn ĐKĐĐ vào bieu_mau_da_ky (ma_ho_so, luu_ho_so), mã loại đất theo mẫu, Kính gửi / địa danh theo địa bàn (hàm của Bước 3)
  core/tiep_nhan.py         # trang Tiếp nhận hồ sơ, phần thuần (09/11/2026): gọi API cục bộ của máy chủ tiếp nhận (goi_may_chu 127.0.0.1:MAY_CHU_CONG, suc_khoe, phien / mo_phien / dong_phien, tao_pin, thiet_bi, thu_hoi; url_dien_thoai + qr_png: liên kết kèm PIN và mã QR của nó; KEO_COT_JS: script kéo khe đổi độ rộng cột của trang), nút Mở nhận hồ sơ (bat_dau_nhan: luat_tuong_lua_co / mo_tuong_lua chạy mo_cong_tiep_nhan.ps1 -TuDong, khoi_dong_may_chu Popen tách rời), đọc vùng chờ tiep_nhan/<ngày>/ (ho_so_ngay, bang, tom_tat, anh_bia, dau_vet), phần thuần của bố cục ba cột 10/11/2026 (nhan_ngay, dem_theo_ngay + tim_ho_so nhớ đệm theo dau_vet từng ngày, trang_theo_loai, buoc_trang, co_ma_that, dau_hieu, cau_trang_thai, tong_ket), sửa mã / chuyển qua API khi máy chủ sống, gọi thẳng may_chu.kho_tam / chuyen khi tắt (một người ghi), thon_can_ocr
  core/commands.py          # dựng tham số dòng lệnh từng Bước (không chạy, không hiện cho người dùng); mô hình luồng LUONG ('excel': bước 0,1,2,3 / 'ocr': bước 4,5), LUONG_CUA_BUOC,
                            #   nhan_buoc, buoc_ke, viec_thuoc (nhận diện việc đang chạy từ argv của runner), loc_dot_theo_luong, ket_noi_ocr (máy gọi được model OCR không — khóa ▶ Chạy Bước 4), cau_don_vi (câu dưới các ô Bước 4), build_argv(0, p) với p['luong'] → --luong, p['don_vi'] → --don-vi
  core/logview.py           # phân loại dòng log (classify: tô màu), nhận mã hồ sơ của dòng Bước 4 để gom theo hồ sơ, lọc chỉ cảnh báo, nội dung nút tải log (.txt) — api/viec.py dùng; khối log là LogView.vue
  core/runner.py            # JobRunner: tiến trình con + log trực tiếp + dừng cả cây (taskkill /T; MicroStation ngầm do DCOM sinh không thuộc cây — ⏹ Dừng trang Bản đồ tắt theo PID đã ghi, đóng giao diện giữa lúc đọc thì lượt đọc sau tắt)
  core/so_nen.py            # ghi sổ theo dõi nền ngay trong lúc rà soát (09/11/2026): GhiSoNen gom nhịp 60 s sau lần lưu Đã kiểm / Loại bỏ cuối → tiến trình con `5_export_ocr_report.py --chi-cap-nhat-so` (không qua runner), hoãn khi Bước 4/5 chạy trên phiên, chạy lại nếu lưu giữa lúc chạy; câu trạng thái (cau_trang_thai) từ dot/<phiên>/log/cap_nhat_so.json; một bản suốt tiến trình (nap_lai.BO_QUA); địa bàn / gốc data / log chốt lúc hẹn, khóa (địa bàn, phiên), tiến trình con tối đa 600 s (10/11/2026)
  core/images.py            # ảnh trang: dựng từ bản sao PDF trong ho_so/<Mã>/ (pypdfium2, JPEG cạnh ≤ max_side, nhận bytes), số trang, đọc ho_so/<mã>.json (góc xoay, text, text_focus; trang đã đọc mỗi ô — ho_so_nguon_o; hộp thật của ô — ho_so_khung_o, thieu_khung) một lần; tinh_toa_do_nen: tính tọa độ ô ở luồng nền (ocr/toa_do)
  core/image_viewer.py      # danh sách trang ảnh của một dòng (danh_sach_trang: GCN rồi GT), nhãn loại trang, tách tên file, cạnh JPEG SIDE — api/anh_ho_so.py dùng; khung xem ảnh là ImageViewer.vue
  core/ra_soat.py           # trang Rà soát, phần thuần: chỉ số dòng theo _id, dòng kế, thay đổi, nhãn 🔴🟢🟡, đọc ngày / diện tích từ ô, bố cục hàng form, lựa chọn loại đất / địa chỉ, vị trí ô trên ảnh, phiên / trang ảnh trên kho
  core/tracker_io.py        # đọc/so khác/ghi sổ theo dõi (chỉ cột vàng; ghi lần lượt trong khóa, tên tạm riêng, sổ bị ghi nơi khác giữa chừng → SoDaDoi), tính lại cột Kiểm tra, đệm ô sửa chưa lưu (gop_sua, doi_ngoai)
  core/ban_do.py            # trang Bản đồ: nạp tờ theo bộ bản đồ, ghép hai bộ, tô màu theo Bước 1, phủ nhật ký quy chủ (phu_nhat_ky, chế độ máy) / bảng CAP_NHAT_THUA (chế độ kho; ghi lần lượt trong khóa, tên tạm riêng), danh sách .dgn (bỏ file / bộ → dau_vao/ban_do/_cu_<giờ>/)
  core/nap_lai.py           # nạp lại code đổi (ui/, scripts/) khi F5 (api/vo_nap_lai.py gọi kiem_tra), không phải khởi động lại giao diện; BO_QUA = module giữ một bản suốt tiến trình
  api/                      # máy chủ giao diện FastAPI (11/2026 thay Streamlit; quy ước docs/chuyen-giao-dien/quy-uoc.md):
                            #   ung_dung.py (tao_ung_dung — root phải là config.DATA_ROOT, router tự phát hiện, phục vụ ui/web/dist), ranh_gioi.py (ASGI thuần: Host, X-GTDD / Origin,
                            #   giới hạn thân, no-store), loi.py ({loi, ma}; BatLoi bắt cả SystemExit), khoi_dong.py (kiểm trước khi chạy: biến môi trường, một tiến trình,
                            #   khóa một bản, đã dựng web), trang.py (danh sách trang, bản một trang), ngu_canh.py (ba cổng, header ngữ cảnh → 409, khóa đọc-ghi), khoa.py,
                            #   dinh_danh.py (kiểm định danh), viec.py (JobService bọc JobRunner, log có số thứ tự, dòng log gắn mã hồ sơ, bước / đơn vị của việc),
                            #   kho.py (KhoFacade), cau_hinh.py (ConfigStore), dich_vu.py, nho_dem.py (DichVu.nho an toàn luồng: lay / dat / bo / lay_hoac_tao),
                            #   viec_noi_bo.py (LocalTaskService: việc nền trong tiến trình có Dừng), cau_tiep_nhan.py (TiepNhanBridge: gọi hộ máy chủ tiếp nhận, ghi thẳng chỉ khi nó tắt hẳn)
                            #   tai_len.py (UploadService: multipart tep + duong_dan, ≤ 1 GB / 400 file mỗi yêu cầu, lọc đuôi, kho ≥ 95 % → 507), chay_buoc.py (phần chung
                            #   hai trang Chạy bước: dựng tham số cho commands.build_argv, kiểm lệnh, chạy, kết quả việc gần nhất, mở thư mục / tải về), anh_ho_so.py
                            #   (ImageService: trang của dòng, JPEG 1600 px xoay theo JSON, nhớ đệm kho, tính tọa độ ô nền trên bản sao), vo_nap_lai.py (vỏ ASGI
                            #   giữ một bản: tải trang (F5) mà .py đổi → dựng lại app, dịch vụ app mới dùng chung trạng thái app cũ qua dich_vu.giu; lỗi thì giữ app cũ)
  api/routers/              #   mỗi trang một module tên theo url cũ: he_thong.py  ngu_canh.py  viec.py  kho.py  vo.py (hộp thoại thanh bên: Thêm địa bàn, Mã xã, Đã làm,
                            #   Danh sách thôn; nhắc Đọc bản đồ xong)  luong_excel.py (Chạy bước Excel, url '/')  luong_ocr.py (Chạy bước OCR, 📎 tải hồ sơ)
                            #   so_theo_doi.py (Sổ theo dõi: lọc / trang ở máy chủ, lưu so gốc trong khóa)  ra_soat_ocr.py (Rà soát: phiên, bảng, Lưu / ＋ / xóa theo ảnh
                            #   chụp bảng ở máy chủ)  ra_soat_ocr_anh.py (trang ảnh + JPEG)  ban_do.py (Bản đồ: tổng quan, một tờ, thẻ thửa, quy chủ, Cần quy chủ)
                            #   ban_do_quan_ly.py (bộ, tải / đọc .dgn, móc dừng Đọc bản đồ)  tien_do.py (Tiến độ)  huong_dan.py (Hỏi đáp)  nhap_don.py (Nhập đơn)  tiep_nhan.py (Tiếp nhận)  doi_ten_gcn.py (Đổi tên)  bao_cao_ngay.py (trang mẫu)
                            #   quan_tri_kho.py (không vào gói phát hành)
  web/                      #   SPA Vue 3 + Vite + Nuxt UI (package.json; src/pages/<mã trang>.vue — mỗi trang một file, url như cũ; src/components/chung/ thành phần
                            #   dùng chung, src/components/<mã trang>/ phần riêng của trang; src/api/ ApiClient, hỏi trạng thái việc, thông báo; dist/ bản dựng máy chủ phục vụ — npm run build);
                            #   bản đồ: Leaflet 1.9.4 — src/components/chung/MapView.vue + ban-do/ban-do-leaflet.ts, TheThua.vue; src/components/ban_do/
scripts/
  may_chu_giao_dien.py      # máy chủ giao diện: một tiến trình uvicorn, 127.0.0.1, --cong (mặc định 8501; thử trên bản sao: 8502), --data-root (bản sao tạm), --dev
  may_chu_tiep_nhan.py      # máy chủ tiếp nhận hồ sơ từ điện thoại (09/11/2026): argparse --cong --dia-chi --ip --dia-ban --khong-goi-y-ma --in-qr, từ chối chế độ kho / bản chỉ Rà soát, uvicorn chạy may_chu.ung_dung
  may_chu/                  # gói máy chủ tiếp nhận: ung_dung.py (FastAPI: trang tĩnh /, /tinh/*, API điện thoại /api/* theo cookie gtdd_tb, API quản trị /quan-tri/* chỉ 127.0.0.1, middleware ranh_gioi X-GTDD + Origin + Content-Length, lỗi {"loi"}),
                            #   don.py (phiên đơn của trang Nhập đơn: KhoDon tạo / đơn đang mở / lưu ảnh mặt trước, mặt sau, chữ ký → rev, cccd đọc được / dọn
                            #   phiên > 24 giờ), cccd.py (quet_the / cat_the kiểu bản quét — học CamScanner + SmartDoc 11/11/2026: khung theo màu (Canny, vùng khác màu nền, GrabCut) + tứ giác từ đoạn thẳng LSD chấm theo độ phủ, tỉ lệ thật khử phối cảnh, xác nhận mép thẻ → nền, bám mép theo đoạn thẳng ~0,1 mm, bù cạnh hụt theo tỉ lệ / MRZ — _bu_ti_le; nắn 85,6 × 54 mm @300 dpi, xoay đúng chiều theo MRZ / QR, làm rõ color2, bo góc; danh_gia hướng dẫn chụp lại;
                            #   doc_qr / tach_qr mã QR CCCD — zxing-cpp tùy chọn + OpenCV, phóng vùng mã; tach_chu RapidOCR; chuan_chu_ky),
                            #   thiet_bi.py (phiên nhận: mo_phien / dong_phien / phien — PIN dùng chung ghi thiet_bi.json["phien"], Đóng thu hồi mọi máy; PIN một lần 10 phút; cookie 12 giờ băm sha256, 12 lần sai / 10 phút chặn, 30 lần sai mọi IP → ngừng nhận ghép tới khi Mở lại — data/_he_thong/tiep_nhan/thiet_bi.json), kho_tam.py (vùng chờ tiep_nhan/<ngày>/<id>/: tạo / thêm trang idempotent theo op / chụp lại / xóa trang / ghi gợi ý mã / sửa mã / hoàn tất → CHUARO_<ngày>_<n> khi không đọc được / hủy, ghi tạm + os.replace, rev; tom_tat),
                            #   anh.py (EXIF xoay, RGB, cạnh ≤ MAY_CHU_CANH_ANH, JPEG q90 bỏ EXIF; HEIC → AnhKhongHopLe 415, hỏng → AnhHong 422; thu_nho 320 px), goi_y_ma.py (RapidOCR qua ocr/toa_do.khung_dong → mã [A-Z]{2} 6|8 số, sửa O→0 I→1 B→8, bỏ 12 số CCCD, trọng số mép dưới bìa, can_kiem khi điểm thấp / hai mã),
                            #   chuyen.py (kiem_trung: thư mục cùng mã trong thôn, config.ho_so_da_ocr, hồ sơ khác trong vùng chờ; chuyen_vao_ho_so_quet: ingest.ghep_pdf → _chuyen/<id>/<Mã>/ → rename nguyên tử), mang.py (ip_lan UDP connect, url_dien_thoai, qr_png / qr_chu bằng segno)
  config.py                 # Cây thư mục theo địa bàn (duong_dan(root, dia_ban), thu_muc_dot, chon/dat/liet_ke_dia_ban), tên có dấu của địa bàn (ten_co_dau), hằng số nghiệp vụ, công cụ ngoài, cấu hình OCR/LLM
  excel_io.py               # Đọc Excel: openpyxl; .xls/.ods hoặc công thức chưa lưu giá trị → LibreOffice chuyển vào thư mục tạm xóa ngay sau khi nạp (hồ sơ riêng mỗi tiến trình data/_he_thong/libreoffice/p<pid>/, in tiến trình từng pha, hết giờ 300 s / không ra file báo ✗ kèm mã thoát); pham_vi_du_lieu / chuan_hoa_ten_cot (chuyển từ 1_process_land_data 07/11/2026, da_lam dùng chung)
  da_lam.py                 # Danh sách hồ sơ đã làm (Biểu 1 — BIEU 01 của hồ sơ đã thu, đã nhập trước đây; 07/11/2026): đọc BIEU 01 mẫu mới / cũ (dòng tiêu đề tự tìm, bỏ dòng số thứ tự cột), khóa mã GCN (khoa_ma) + tờ/thửa BĐĐC (khoa_to_thua), khai dia_ban.json "da_lam" (doc / luu_khai_bao / hay_none), đệm data/_he_thong/da_lam/; Bước 0/1 --da-xu-ly, Bước 4 không OCR, Bước 5 không xuất, trang Rà soát báo
  doi_ten_gcn.py            # Đổi tên PDF hồ sơ quét theo mã GCN — thí điểm (10/11/2026), không có dòng lệnh, trang Đổi tên theo mã GCN (ui/api/routers/doi_ten_gcn.py) gọi: ds_pdf, doc_ma_pdf (pdfium 2.800 px → goi_y_ma.doc_ma, ảnh cắt dòng mã), doi_chieu_llm (chỉ gửi ảnh cắt), doc_thu_muc (bộ nhớ data/_he_thong/doi_ten/<băm>.json), tien_to_le, ke_hoach (chắc / cần kiểm / sửa tay / trùng / đã đúng tên), doi_ten (os.rename không ghi đè + mỗi lần một file nhat_ky_doi_ten_<ngày>_<giờ>.xlsx), nhat_ky_doc (nhật ký đọc mã), cau_hinh_may / goi_y_song_song + doc_thu_muc(song_song=k) đọc bằng k tiến trình con
  0_kiem_tra.py             # Bước 0: kiểm tra công cụ, khóa API, Excel đầu vào, hồ sơ quét, mã phiên, dung lượng; --luong excel|ocr chỉ kiểm phần của một luồng (không truyền: cả hai); --sap-xep gom mỗi hồ sơ vào thư mục <Mã>/
  chuyen_cau_truc_du_lieu.py # Chuyển cây data/input|processed|output cũ sang cấu trúc địa bàn và dọn dữ liệu dẫn xuất (--xac-nhan mới làm)
  tinh_trang.py             # Tổng hợp tình trạng toàn trình: bước nào xong, thiếu trường gì, bước tiếp cần gì → data/_he_thong/tinh_trang/TINH_TRANG_*.md
  quy_chu.py                # Quy chủ trên trang Bản đồ, chế độ máy (05/11/2026): nhật ký ban_do/nhat_ky_quy_chu.xlsx ghi ngay, luồng nền ghi cột Tên chủ / Ghi chú của PHAN_LOAI_DAT.xlsx (ap_dung — gọi lại bao nhiêu lần cũng vậy)
  bao_cao_ngay.py           # Báo cáo ngày: tạo file BÁO CÁO HẰNG NGÀY theo mẫu trong code (mỗi thôn một sheet) và điền số liệu hôm nay của từng thôn theo tờ bản đồ (trang Báo cáo ngày; --cai-lich 2 giờ/lần; chỉ chế độ máy)
  1_process_land_data.py    # Bước 1 (ghi xong PHAN_LOAI_DAT.xlsx thì áp lại nhật ký quy chủ trên bản đồ — quy_chu.ap_dung)
  2_gcn_tracker.py          # Bước 2
  3_generate_forms.py       # Bước 3; Kính gửi / địa danh dòng ký theo địa bàn (kinh_gui_mac_dinh, dia_danh_mac_dinh — trang Nhập đơn đăng ký dùng chung)
  4_ocr_processor.py        # Bước 4 (process_ho_so chạy song song; --phan-tich-lai; --chi-tao-ra-soat; --che-do / --tham-gia: nhiều máy cùng phiên trên kho; manifest.json / tong_ket.json ghi qua .tmp; --don-vi bỏ hồ sơ trong danh sách đã làm — da_lam, --ke-ca-da-lam)
  don_anh_trang.py          # Xóa ảnh trang PNG của phiên OCR cũ (--dot / --tat-ca, --thu): chỉ ảnh có PDF cùng tên mở được, đủ trang (Bước 4 không lưu ảnh từ 07/11/2026)
  danh_gia_ocr.py           # Chấm điểm một phiên OCR theo bộ chuẩn (data/chuan/bo_chuan.json) — đo tiến bộ khi đổi model/quy tắc; chỉ dòng lệnh (giao diện bỏ chế độ Chấm điểm 29/10/2026); kho: chay_tren_kho --buoc danh_gia
  5_export_ocr_report.py    # Bước 5 (dòng có C / mã hồ sơ trong danh sách đã làm không xuất — da_lam, DoiChieu)
  ocr/ingest.py             # ZIP an toàn, tên file, manifest, gom hồ sơ
  ocr/extract.py            # Render, dò hướng, OCR (LLM; mã Tesseract giữ nhưng tắt), regex trích GT/GCN có nguồn
  ocr/llm_ocr.py            # Chép nguyên văn trang bằng LLM (endpoint OpenAI-compatible của 9router, combo bat-lin)
  ocr/don_dkdd.py           # Đơn ĐKĐĐ chưa có GCN (05/11/2026): mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, nhận trang đơn / CCCD theo nội dung, tách trường từ 3 mẫu Word, dòng BIEU 01 (Loại 5), đối chiếu sổ theo dõi, tách PDF
  ocr/validate.py           # Ghép GT ↔ GCN (tên, số giấy tờ, đính chính), dựng dòng người–thửa theo quy định nhập cachnhap (05/11/2026), phân loại; V/W từ T/U; nguồn gốc sổ đỏ/hồng; tiêu chí dòng tô vàng
  ocr/dia_chi.py            # Địa chỉ: X giữ như GCN (goc), mã ĐVHC cấp xã (ma_xa — config.doc_ma_xa: dia_ban.json → DIA_CHI_2_CAP → bảng Việt Yên), địa chỉ người SD hiện tại → 2 cấp mới (hai_cap: config.DIA_CHI_2_CAP, bảng tra ở data/templates/reference)
  ocr/toa_do.py             # Tọa độ ô trên ảnh (08/11/2026): khung dòng RapidOCR (PP-OCR, onnxruntime, TÙY CHỌN) → khớp giá trị ô theo loại cột → JSON pages[].khung + _fields_src[cột].bbox 0–1; Bước 4 luồng nền ở tiến trình chính, --toa-do, trang Rà soát tính lười; đường LLM hỏi hộp theo giá trị (hop_llm, --toa-do-llm); GPU khi có onnxruntime-directml (card bất kỳ, gói phát hành) / onnxruntime-gpu (NVIDIA), trần luồng CPU (loai_gpu, co_gpu, luong_toi_da, tien_trinh_toi_da — 10–11/11/2026)
  ocr/review.py             # Bảng rà soát ra_soat.xlsx: ghi (tô màu hàng đỏ/xanh/vàng, muc_canh_bao), đọc lại (full=True cho web), update_review (ghi lần lượt trong khóa, tên tạm riêng, kiểm mtime lúc nạp)
  ocr/excel_report.py       # Điền sheet BIEU 01 của mẫu (giữ 14 cột công thức, BC/BD chỉ khi I là CCCD), thêm DoiChieu, tính lại bằng LibreOffice, kiểm
  xuat_ban_do.py            # Đọc bản đồ địa chính DGN (MicroStation V8i qua COM) → JSON từng tờ cho trang Bản đồ
  xuat_ban_do_ngam.py       # Chạy xuat_ban_do.py như tiến trình ngầm tách rời (--trang-thai, --dung); chế độ kho: qua chay_tren_kho, chỉ file cần đọc
  ban_do/                   # doc_dgn (COM), khung_to (tách file tổng theo khung tờ), hinh_hoc (dựng đa giác), nhan (TCVN3 → Unicode),
                            #   ghep (nhãn → thuộc tính thửa), toa_do (VN-2000 ↔ WGS84), kml
  kho/                      # kho dữ liệu chung Google Drive + Sheets (xem kho-drive.md): xac_thuc, chia_se, kho, so_huu, dung_luong, kiem_tra, vung_tam, khoa, su_kien, dong_bo, ke_hoach, yeu_cau,
                            #   drive_rest, kho_gia, sheets_rest, kieu, bang, chuyen_doi, bang_gia, dieu_phoi, sap_xep, trang_thai, to_ban_do, chuyen, dinh_danh, loi
  chay_tren_kho.py  kho_dang_nhap.py  kho_chia_se.py  kho_nhan_so_huu.py  kho_chuyen_len.py  kho_keo_ve.py  kho_thu_song.py  kho_thu_sheets.py   # bộ chạy và lệnh quản trị kho
data/                      # Toàn bộ dữ liệu, cây theo địa bàn ở trên (data/README.md)
  templates/               #   cố định theo kho mã: word/*.docx, excel/BaoCao_ThuThap_OCR_mau_trang.xlsx (bản trắng của template BIEU 01 người dùng gửi 05/11/2026),
                           #   reference/ (land-classification-codes.json, "TDP trước sáp nhập 2026.xlsx", "Địa chỉ 2 cấp TX. Việt Yên.xlsx")
  chuan/                   #   bo_chuan.json — bộ chuẩn chấm OCR (có dữ liệu cá nhân)
  <tỉnh>/<phường>/         #   địa bàn: dau_vao/ (người đặt vào), ban_do/, theo_doi/, dot/<mã phiên>/ (mọi kết quả của phiên)
  _he_thong/               #   log giao diện, tình trạng toàn trình, log lịch báo cáo ngày, pid xuất bản đồ ngầm, hồ sơ LibreOffice headless (mỗi tiến trình một thư mục p<pid>), báo cáo chuyển / kéo kho, log việc nền, kết quả kiểm thử sống kho
tools/tessdata/            # vie / eng / osd traineddata (tải riêng)
tests/                     # pytest, chỉ dữ liệu giả (gồm test_bao_cao_ngay — báo cáo ngày theo mẫu trong code, test_kiem_tra — Bước 0 theo luồng, test_ui_core, test_review_update, test_tracker_io, test_quan_tri_kho — trang Quản trị kho, test_hieu_nang_kho_ui — trần số lời gọi kho của giao diện, test_tai_lieu_khop_ma — tài liệu ↔ mã ↔ giao diện (nhãn Vue qua quet_nhan_vue.py), api/test_api_<trang> — API giao diện mới (fixture co_dinh_api.py), test_rs_<chủ đề> — test tái lập các lỗi rà soát: kho, cac_buoc, giao_dien, so_theo_doi, ra_soat_ocr, ban_do, microstation, he_thong)
```

Lớp `ui/core/kho_ui.py` (giao diện chế độ kho) và gói `scripts/kho/` mô tả chi tiết ở [kho-drive.md](kho-drive.md).

---

## 6. Cấu hình `scripts/config.py`

- Cây thư mục qua `duong_dan(root, dia_ban)` và `thu_muc_dot(ma_dot)` — mọi script/UI chỉ dùng hằng số từ đây, không tự ghép đường dẫn.
- Mã phiên là MỘT tên thư mục dưới `dot/` (`config.loi_ma_phien`, 29/10/2026, rà soát T8-105): rỗng, `.` / `..`, có `/ \ : * ? " < > |`, ký tự điều khiển hay dấu chấm cuối → `thu_muc_dot` ném `ValueError` — kết quả không ghi ra ngoài `dot/<mã>/` (`..` từng trỏ vào thư mục địa bàn, `29/10` lồng thư mục làm phiên biến mất khỏi danh sách, `C:\…` bỏ hẳn `dot/`). `ap_dung_dia_ban` của mọi script bước kiểm `--dot` trước → `✗ --dot: Mã phiên … không dùng được …`; ô *Mã phiên mới* trên trang Chạy bước báo `st.error` ngay ở ô. Chữ có dấu, khoảng trắng, dấu chấm giữa vẫn dùng được.
- OCR theo đơn vị (29/10/2026) — một chỗ duy nhất ghép tên đơn vị vào đường dẫn / mã phiên, dùng chung giao diện, Bước 0 (dòng lệnh), Bước 4, bộ chạy kho: `ten_don_vi` (NFC, gộp khoảng trắng), `loi_don_vi` (tên thư mục Windows hợp lệ, cùng luật ký tự với `loi_ma_phien`, không trùng CON / NUL / COM1…), `don_vi_ocr(tdp, tdp_ds=)` (ô Thôn / TDP; rỗng = TDP trùng tên thư mục phường, không có thì tên thư mục phường — không đọc tên có dấu riêng của máy), `phien_ocr_cua(don_vi)` (`ocr_<chuan_hoa_ten>`), `thu_muc_nguon_ocr(don_vi)` (`dau_vao/ho_so_quet/<tên>/`), `don_vi_khac_cua_phien(td, don_vi)` (phiên đã thuộc đơn vị khác cùng mã — manifest `don_vi`; Bước 4 dừng), `khoa_ma_ho_so(ma)` (khóa so Mã: tên thư mục hồ sơ, NFC, không phân biệt hoa/thường), `ho_so_da_ocr(chi_ma, kho=)` (hồ sơ có JSON ở mọi phiên — máy duyệt `dot/*/ho_so/<Mã>/`, kho liệt kê theo lô), `tinh_trang_don_vi(don_vi, kho=)` (hồ sơ trong nguồn, tên sai, ZIP, đã OCR ở phiên nào, chưa OCR, chưa OCR xong — `chua_xong` theo `tong_ket.json` của phiên, hồ sơ đã OCR có PDF mới — `thay`, ảnh chụp sẽ ghép — `anh`).
- Danh sách thôn (02/11/2026): `THON_PATH` = `data/<tỉnh>/<xã>/thon.json`; `doc_thon()` → tên NFC, gộp khoảng trắng, bỏ trùng theo `chuan_tdp` (không có file → `[]`); `luu_thon(ds, to_ban_do=)` kiểm từng tên bằng `loi_don_vi`, ghi tạm + `os.replace`, tạo sẵn `dau_vao/ho_so_quet/<thôn>/`; khóa `"to_ban_do"` {thôn: [tờ]} (09/11/2026) — `doc_to_thon()` đọc (chỉ thôn có trong danh sách, tờ qua `chuan_to`), `doc_day_to("232, 234-236")` (cũng nhận danh sách phần tử — ô chọn nhiều của hộp sửa thôn, 09/11/2026) / `chuoi_day_to([...])` đổi giữa chuỗi người gõ và danh sách; `paths.list_to_dia_ban()` gộp tờ đã đọc của mọi bộ làm danh sách chọn. `BAO_CAO_OCR_DIR` = `data/<tỉnh>/<xã>/bao_cao_ocr/` (báo cáo gom).
- RapidOCR (10/11/2026, `ocr/toa_do.py`): `RAPIDOCR_GPU` = True (cài gói `onnxruntime-directml` — card bất kỳ — hay `onnxruntime-gpu` — NVIDIA — thì chạy GPU: `loai_gpu`, `co_gpu`), `RAPIDOCR_LUONG_CPU` = 0 (tổng luồng CPU mọi RapidOCR một lượt; 0 = nửa số luồng CPU — `luong_toi_da`), `RAPIDOCR_GPU_TIEN_TRINH` = 2 (số tiến trình cùng đọc trên GPU, ~1 GB bộ nhớ GPU mỗi tiến trình — `tien_trinh_toi_da`). Phiên thật lùi về CPU (thiếu DLL CUDA) → `toa_do._kiem_gpu_that` cảnh báo một lần, `co_gpu()` False (11/11/2026). [cac-buoc.md](cac-buoc.md) mục 5.
- Tiện ích dùng chung (11/11/2026): `KHOA_PDFIUM` — RLock mọi lần mở / dựng trang PDF bằng pypdfium2 trong một tiến trình (thư viện không an toàn đa luồng: `extract.render_pdf`, `toa_do.anh_trang_pdf`, `ui/core/images`, `doi_ten_gcn.doc_ma_pdf`, `ingest` kiểm PDF); `don_sao_luu(thu_muc, giu=30)` — giữ 30 bản sao lưu mới nhất trong `log/sao_luu_ra_soat/` và `theo_doi/sao_luu/` (trước đó mỗi lần Lưu chép nguyên file vài MB, không ai dọn); `ghi_json` (tên tạm theo pid + luồng) nay dùng cho cả `manifest.json` / JSON hồ sơ của Bước 4, `phan_loai.json` Bước 1, `cap_nhat_so.json` Bước 5, JSON tọa độ ô.
- Máy chủ tiếp nhận hồ sơ (09/11/2026): `MAY_CHU_CONG` = 8510 (`chay_giao_dien.bat`, `.claude/launch.json`, `mo_cong_tiep_nhan.ps1` dùng cùng số — `test_dong_goi.py` kiểm), `MAY_CHU_ANH_TOI_DA` 30 MB một ảnh, `MAY_CHU_CANH_ANH` 2500 px, `MAY_CHU_PIN_PHUT` 10, `MAY_CHU_PIN_SO` 4 (chữ số của PIN ghép nối), `MAY_CHU_COOKIE_GIO` 12; khóa `duong_dan`: `TIEP_NHAN_DIR` = `data/<địa bàn>/tiep_nhan/`, `HE_THONG_TIEP_NHAN` = `data/_he_thong/tiep_nhan/`. Biến môi trường `GTDD_MAY_CHU_IP` ghi đè IP tự dò (`may_chu/mang.ip_lan`).
- Quy đổi tờ BĐĐC (02/11/2026): `QUY_DOI_TO` = {địa bàn: bảng} — `mac_dinh` (Việt Yên: tờ 1–54 cộng 100, từ 55 giữ) hoặc `xa_cu` (Cẩm Lý: mỗi xã cũ `ten`, `to_tu`–`to_den`, `cong`, `to_doi_thua` = tờ mới đã đánh lại số thửa — chỉ tham khảo, W luôn = U từ 05/11/2026; tờ ngoài khoảng của xã cũ giữ nguyên; mục *Cẩm Lý* phủ 1–250 vì GCN cấp sau sáp nhập ghi "xã Cẩm Lý" với tờ mới); `xa_moi` (tên xã mới — Cẩm Lý, trùng tên một xã cũ) và `thon_xa_cu` (thôn → xã cũ mặc định khi quy đổi tờ cho phiên của thôn: An Đức → Đan Hội, 06/11/2026 — `validate.chon_xa_cu`); `validate.to_thua_bddc` dùng bảng của `DIA_BAN`, địa bàn chưa có bảng → V trống. Thêm địa bàn mới: thêm một mục ở đây theo bảng quy đổi tờ của xã.
- Mã xã theo địa bàn (05/11/2026): `DIA_BAN_PATH` = `data/<tỉnh>/<xã>/dia_ban.json` `{"ma_xa": "07519"}` (chuỗi 5 chữ số, giữ số 0 đầu — `loi_ma_xa`); `doc_ma_xa()` → file → dự phòng `DIA_CHI_2_CAP[địa bàn]['ma_xa']` → `''`; `luu_ma_xa(ma)` ghi tạm + `os.replace`, giữ khóa khác của file; `tao_dia_ban(…, ma_xa=)` ghi luôn khi tạo. Người dùng khai ở thanh bên (dòng *Mã xã* + nút ✎ Sửa, ô *Mã xã* của hộp Thêm địa bàn — [giao-dien.md](giao-dien.md) mục 2). Dùng cho cột B báo cáo (`ocr/dia_chi.ma_xa`) và mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` của đơn đăng ký chưa có GCN.
- Danh sách hồ sơ đã làm theo địa bàn (07/11/2026, `scripts/da_lam.py`): `dia_ban.json` khóa `da_lam` `{"file": "Bieu 1.xlsx", "sheet": "BIEU 01"}` (`file` = tên file trong `dau_vao/excel/` hoặc đường dẫn tuyệt đối; `doc_khai_bao` / `luu_khai_bao(file, sheet)` ghi tạm + `os.replace`, giữ `ma_xa`; file `None` bỏ khai báo). `doc()` → `DaLam` (`ma` {khóa mã: [dòng]}, `to_thua` {khóa tờ_thửa: [dòng]}, dòng = {`dong`, `ma`, `to_thua`, `chu`, `dia_chi`}; `co_ma`, `dong_cua_ma`, `theo_to_thua`, `tom_tat`); chưa khai → `None`; khai mà file mất / không có sheet / thiếu cột → `DaLamLoi` (`KhongCoSheet`, `ThieuCot`) — `hay_none()` trả `(None, câu ⚠)` cho Bước 4/5 và giao diện chạy tiếp. `doc_file(path, sheet)` qua `excel_io.load_values` (Biểu 1 Cẩm Lý có 8.164 ô công thức chưa lưu giá trị → LibreOffice ~10 s), đệm trong tiến trình và file `data/_he_thong/da_lam/<băm đường dẫn tuyệt đối>.json` theo (đường dẫn, mtime, cỡ, sheet) — chỉ file nằm trong `data/` (file tạm của test, file ngoài không ghi đệm). Mã không có chữ số ("UBND xã", trống) không phải mã — chỉ khóa tờ/thửa. Dùng ở: Bước 0/1 (`read_processed_keys`, `check_excel`), Bước 4 `ocr_theo_don_vi` `[1]`, Bước 5 `_loc_da_lam`, `ui/core/ra_soat.da_lam_cua_phien`, thanh bên (`app._hop_da_lam`), Tùy chọn Bước 4 (`chay_buoc`).
- OCR đơn ĐKĐĐ chưa có GCN (05/11/2026): `phien_ddk_cua(don_vi)` (`ddk_<chuan_hoa_ten>`), `thu_muc_nguon_ddk(don_vi)` (`dau_vao/bieu_mau_da_ky/<tên>/`), `tinh_trang_ddk(don_vi)` (thư mục hồ sơ, đã / chưa OCR, file rời — giao diện), `doc_ma_xa` cho mã hồ sơ; `4_ocr_processor.py --loai ddk` → `ocr_don_dkdd`; `2_gcn_tracker.DA_THU_CCCD` cột đánh dấu sổ của hồ sơ đơn.
- Địa chỉ 2 cấp theo địa bàn (05/11/2026): `DIA_CHI_2_CAP` = {địa bàn: {`ma_xa` (chỉ còn dự phòng khi địa bàn chưa có `dia_ban.json`, Cẩm Lý `07519`), `xa_moi`, `tinh_moi`, `xa_cu` (tên xã cũ), `thon_doi` (thôn cũ → thôn mới, Triệu / Bưởi → An Đức)}} — `ocr/dia_chi.hai_cap` đổi địa chỉ người sử dụng hiện tại (cột Q) sang `Thôn <mới>, Xã Cẩm Lý, Tỉnh Bắc Ninh`, `dia_chi.ma_xa` điền cột B; địa bàn không có ở đây dùng bảng 2 cấp Việt Yên.
- Tên người dùng nhìn thấy của kết quả Bước 1 (30/10/2026): `ten_phan_loai(địa bàn, tdp_ds)` → `<phường/xã> phân loại đất` (tên Google Sheet trên kho, tên file tải về) — một hàm cho kho (`kho/chuyen_doi.ten_hien_thi`) và giao diện (`kho_ui.tai_ve`), cùng một chữ trên mọi máy (bảng tra `DIA_CHI_2_CAP_XLSX` → TDP của phiên trùng tên thư mục → tên thư mục); tên nội bộ vẫn `PHAN_LOAI_FILE` ([cac-buoc.md](cac-buoc.md) Bước 1).
- Tên có dấu của địa bàn để giao diện hiện (03/11/2026): `ten_co_dau(dia_ban, ten=None, root=None)` → (tỉnh, phường) — tên gõ lúc tạo (`ten_dia_ban`, `cau_hinh.json["ten_dia_ban"]`) thắng; không có thì bảng tên chuẩn `TEN_TINH_CHUAN` (34 tỉnh, thành phố từ 01/7/2025 kèm tên các tỉnh cũ đã sáp nhập) / `TEN_XA_CHUAN` (xã / phường đã gặp: Bắc Ninh — Cẩm Lý, Việt Yên, Tự Lạn, Nếnh, Vân Hà), khóa `chuan_hoa_ten`; phần không có trong bảng giữ mã thư mục. Địa bàn tạo không dấu hay `data/` chép từ máy khác (`bac_ninh/cam_ly`) vì vậy hiện *Bắc Ninh* / *Cẩm Lý*; dùng ở hai ô Tỉnh / Phường của thanh bên và tiêu đề tab (`paths.ten_hien_dia_ban`) — [giao-dien.md](giao-dien.md) mục 2.3. Tên thư mục, mã phiên và đơn vị OCR của *(cả xã)* (`don_vi_ocr`) không dùng tên này — cố ý theo tên thư mục để mọi máy ra cùng một tên.
- Script nhận `--dia-ban`; giao diện truyền `GTDD_DIA_BAN` cho tiến trình con.
- Hằng số nghiệp vụ và công cụ ngoài: `DIA_DANH_KY` (địa danh dòng ký của đơn khi chưa chọn địa bàn — từ 10/11/2026 có địa bàn thì theo tên có dấu, [cac-buoc.md](cac-buoc.md) mục 4), đường dẫn công cụ ngoài, `OCR_ENGINE`, `LLM_PROVIDERS`/model.
- `VN2000_KINH_TUYEN_TRUC` và `BAN_DO_KHUNG_WGS84` dùng chung mọi địa bàn — theo tỉnh, Bắc Giang cũ 107°, nên địa bàn thuộc tỉnh có kinh tuyến trục khác thì tờ bị báo "nằm ngoài khung" cho tới khi đổi hai hằng số này; còn file .dgn, tờ đã đọc, bộ bản đồ, phiên, sổ theo dõi đều nằm riêng trong `data/<địa bàn>/`.
- File nguồn Bước 1 không cấu hình ở đây mà truyền qua tham số.
- Bản sao dự án còn cấu trúc cũ: chạy `python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban <tỉnh>/<phường>` (rồi `--xac-nhan`) một lần.
- Hàm chuẩn hóa chuỗi dùng chung (28/10/2026): `nfc(s)` (Unicode NFC + bỏ khoảng trắng hai đầu) và `nfc_o(v)` (ô bảng, giữ kiểu số) gọi ở mọi biên đọc dữ liệu; `chuan_tdp(ten)` khóa so tên gõ tay (NFC, gộp khoảng trắng, không phân biệt hoa/thường); `khong_dau(s)` khóa tìm không dấu; `chuan_hoa_ten(s)` tên thư mục không dấu. Lý do và danh sách biên ở [bao-tri.md](bao-tri.md) mục 2 và 7.
- Khóa API và token: `config.load_local_secrets()` nạp `.secrets/khoa_api.env` khi khởi động (xem [cai-dat.md](cai-dat.md)); tài khoản kho `KHO_EMAIL_MAC_DINH` / `KHO_GOC_ID_MAC_DINH` và `KHO_BACKEND` xem [kho-drive.md](kho-drive.md).

---

## 7. Các thành phần và trạng thái

Kiểm thử 23/10/2026 (bảng cập nhật tới 28/10/2026):

| Bước | Script | Trạng thái | Đã kiểm trên |
|---|---|---|---|
| Bước 0 Kiểm tra trước khi chạy, theo luồng `--luong excel` / `--luong ocr` (+ sắp xếp hồ sơ vào thư mục) | `scripts/0_kiem_tra.py` | Hoạt động | Bộ Excel + 1 562 PDF thật; `--sap-xep` trên 12 PDF |
| Bước 1 Gộp – lọc – phân loại | `scripts/1_process_land_data.py` | Hoạt động | 3 Excel thật TDP Bích Động (3 164 → 2 027 thửa) + fixture giả |
| Bước 2 Sổ theo dõi chủ / GCN | `scripts/2_gcn_tracker.py` | Hoạt động | 2 026 thửa; chạy lại giữ dữ liệu nhập tay |
| Bước 3 Đơn Word | `scripts/3_generate_forms.py` | Hoạt động | Dữ liệu giả (sổ thật chưa có dòng xác minh) |
| Bước 4 Tiếp nhận + OCR + đối chiếu | `scripts/4_ocr_processor.py` | Hoạt động | 5 hồ sơ thật: Tesseract 0/23 dòng đủ C/D/I/J → LLM 10/14 (đọc được ngày cấp, số vào sổ viết tay); nhánh đơn ĐKĐĐ chưa có GCN `--loai ddk` (05/11/2026) mới kiểm trên dữ liệu giả |
| Bước 5 Báo cáo Excel theo mẫu | `scripts/5_export_ocr_report.py` | Hoạt động | Báo cáo đạt kiểm công thức (LibreOffice); chế độ tách dòng chưa đạt chuẩn |
| Tình trạng toàn trình | `scripts/tinh_trang.py` | Hoạt động | Đọc kết quả thật, ghi `data/_he_thong/tinh_trang/TINH_TRANG_*.md` |
| Giao diện web cục bộ | `ui/api/` (FastAPI) + `ui/web/` (Vue) + `scripts/may_chu_giao_dien.py` + `chay_giao_dien.bat` | Hoạt động | 11 trang gom theo luồng (Tổng quan: Tiến độ — Luồng Excel: Chạy bước Excel, Sổ theo dõi, Bản đồ, Báo cáo ngày — Luồng OCR: Nhập đơn đăng ký, Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy bước OCR, Rà soát OCR — Hỏi đáp; chế độ kho thêm Quản trị kho cho máy quản trị), ô Địa bàn ở thanh bên (luôn thu gọn thành dải biểu tượng khi tải trang); bộ test pytest (số test ở [README](../README.md)) |
| Nhập đơn đăng ký (in từ trình duyệt) | `ui/api/routers/nhap_don.py` + `ui/web/src/pages/nhap_don.vue`, `ui/core/don_dang_ky.py` (ba mẫu Word + hàm điền của Bước 3) | Mới (10/11/2026) | Test điền ba mẫu, HTML in, chữ ký + trang CCCD, PDF, lưu hồ sơ (`tests/test_nhap_don.py`), test API của trang; cắt thẻ, mã QR, chữ in, chữ ký, phiên đơn, API `/api/don` (`tests/test_cccd_don.py`) — dữ liệu giả; trình duyệt trên máy (gõ bằng Tab, chọn thôn, In đơn gọi hộp in, Đơn mới) và in thử ra PDF khổ A4 bằng Chrome; chưa in trên máy in thật |
| Tiếp nhận hồ sơ từ điện thoại | `scripts/may_chu_tiep_nhan.py`, `scripts/may_chu/`, `data/templates/may_chu/`, `ui/api/routers/tiep_nhan.py` + `ui/web/src/pages/tiep_nhan.vue`, `mo_cong_tiep_nhan.ps1` | Mới (09/11/2026) | Test API (TestClient), vùng chờ, bàn giao rồi Bước 4 OCR được, test API của trang — dữ liệu giả; trang điện thoại mở trong trình duyệt trên máy; chưa thử điện thoại thật |
| Đổi tên PDF hồ sơ quét theo mã GCN | `scripts/doi_ten_gcn.py`, `ui/api/routers/doi_ten_gcn.py` + `ui/web/src/pages/doi_ten_gcn.vue` | Thí điểm (10/11/2026) | Đo trên 62 PDF quét thật: RapidOCR một mình đúng 61/62, có đối chiếu model OCR + người tick đổi đúng 62/62; test lõi + test API dữ liệu giả; mới dạng mỗi PDF một hồ sơ, chưa nối vào Bước 0 / Bước 4 |
| Kho dữ liệu chung Google Drive + Sheets | `scripts/kho/`, `scripts/kho_dang_nhap.py`, `kho_chia_se.py`, `kho_nhan_so_huu.py`, `chay_tren_kho.py`, `kho_chuyen_len.py`, `kho_keo_ve.py`, `kho_thu_song.py`, `kho_thu_sheets.py` | Đang xây (giai đoạn 1–6/6 xong phần mã; còn thí điểm trên dữ liệu thật và chuyển hẳn) | Xem danh sách bên dưới |

Phần kho dữ liệu chung đã kiểm (chi tiết từng giai đoạn ở [kho-drive.md](kho-drive.md)):

- Đăng nhập Google từng người, lớp `Kho` theo đường dẫn logic (ID thư mục đã nhớ quá 10 s được kiểm lại cha / thùng rác trước khi dùng — máy khác dời cây thì kết nối sống lâu không đọc / ghi cây cũ), chuyển sở hữu về kho, chia sẻ theo địa bàn, dung lượng (kho ≥ 95 % thì bộ chạy không đẩy, nút tải lên của giao diện không tải, Bước 4 `--tham-gia` dừng nhận hồ sơ — `dung_luong.chan_day`), mục `[0]` Bước 0.
- Bước 0–5 chạy được trên kho qua bộ chạy (script bước nhận `GTDD_DATA_ROOT` = vùng tạm, `GTDD_DIA_BAN`, `GTDD_KHO_VIEC` / `GTDD_KHO_VAI` và `KHO_BACKEND` = chế độ kho của máy; Bước 4 chia hồ sơ cho nhiều máy cùng một phiên: tiếp nhận → tham gia → tổng hợp; sắp xếp hồ sơ quét và `--ghi-de` làm ngay trên Drive; bảng `TRANG_THAI` mỗi phiên một dòng; `tinh_trang` đọc từ kho; đã chạy thật với dữ liệu giả).
- Lớp bảng Google Sheets kiểm trên Sheets thật.
- Sổ theo dõi và bảng rà soát OCR là Google Sheet (Bước 2, 4 ghi; Bước 3, 5, trang Sổ theo dõi, trang Rà soát đọc/ghi thẳng trên kho, ảnh trang đọc từ kho vào bộ nhớ).
- Bảng máy sinh (PHAN_LOAI_DAT, LY_DO_CHUA_TAO) lên kho thành Google Sheet đã chuẩn hóa, báo cáo Bước 5 giữ xlsx + bản Sheet `_xem`; bảng cập nhật thửa của trang Bản đồ là Google Sheet dùng chung.
- Giao diện chế độ kho: thanh bên đăng nhập + dung lượng, ô chọn đọc từ kho, tải file từ trình duyệt lên kho (hồ sơ quét vào thẳng `dau_vao/ho_so_quet/<đơn vị>/<Mã>/`), Bước 4 OCR theo đơn vị (chế độ nhiều máy + bảng điều phối gỡ khỏi giao diện 29/10/2026, còn dòng lệnh), tiến độ theo pha của bộ chạy (Kéo về → Chạy → Đẩy lên → Kiểm) và nút ⬇ Tải về kết quả thẳng từ kho.
- Chuyển `data/` hiện có lên kho và kéo về (bảng thành Google Sheet giữ phần người đã nhập, chạy lại không làm gì; đã chạy thật với dữ liệu giả).
- Trang Bản đồ đọc bộ, tờ, kết quả Bước 1 từ kho, tải .dgn lên kho và đọc qua bộ chạy (MicroStation trên máy đọc, tờ đẩy lên kho; đã chạy thật với .dgn mẫu của Bentley).
- Hướng dẫn chế độ kho cho người vận hành (HUONG_DAN mục 2c, trang Hỏi đáp → Hướng dẫn chi tiết mục 3b).
