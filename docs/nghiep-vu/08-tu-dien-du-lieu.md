# 08 — Từ điển dữ liệu

| | |
|---|---|
| Mục đích | Một chỗ tra nghĩa của từng thực thể nghiệp vụ, khóa, trường chính, nơi lưu, và trường nào là dữ liệu cá nhân. |
| Người đọc | Người dùng, người rà soát, người quản trị, người phát triển, đơn vị nhận bàn giao dữ liệu. |
| Ngày | 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |
| Nguồn | `trung_tam/mo_hinh.py` (bảng CSDL máy chủ trung tâm), `trung_tam/migrations/versions/` (30 migration), `scripts/ocr/review.py` và `scripts/ocr/excel_report.py` (cột bảng rà soát, BIEU 01), `scripts/1_process_land_data.py`, `docs/cac-buoc.md` (cột Excel, biểu mẫu), mẫu trắng `data/templates/excel/BaoCao_ThuThap_OCR_mau_trang.xlsx` |
| Đi cùng | [README của bộ tài liệu nghiệp vụ](README.md) · [07 — Yêu cầu phi chức năng](07-yeu-cau-phi-chuc-nang.md) · [10 — Rủi ro, giả định](10-rui-ro-gia-dinh.md) |

Quy ước đọc:

- **Ví dụ** đều là dữ liệu giả cùng hình dạng. Không chép ví dụ từ hồ sơ thật ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 1).
- **DLCN** = dữ liệu cá nhân: **Có** — trường tự nó nhận ra một người (họ tên, số định danh, ảnh giấy tờ, chữ ký…); **Gián tiếp** — ghép với trường khác thì nhận ra người (mã GCN, mã tờ-thửa kèm tên chủ, Gmail…); để trống — không phải.
- **Bắt buộc**: theo ràng buộc `NOT NULL` của CSDL hoặc theo quy tắc nghiệp vụ đã chốt. "Có*" nghĩa là CSDL có giá trị mặc định (chuỗi rỗng, 0, `{}`), không thiếu được nhưng có thể trống về nghĩa.
- Kiểu: `chữ`, `số`, `ngày`, `thời điểm` (timestamptz), `đúng/sai`, `JSON` (JSONB), `nhị phân`.
- Mọi bảng có khóa chính `id` số tự tăng trừ khi ghi khác. Bảng mang `phien_ban`, `tao_luc`, `sua_luc` (khóa lạc quan: sửa phải gửi phiên bản đã đọc, lệch → 409) được đánh dấu *có phiên bản*.

Mục lục

1. [Danh sách thực thể](#1-danh-sách-thực-thể)
2. [Sơ đồ quan hệ](#2-sơ-đồ-quan-hệ)
3. [Chi tiết thực thể](#3-chi-tiết-thực-thể)
4. [Cột các biểu mẫu Excel chính](#4-cột-các-biểu-mẫu-excel-chính)
5. [Tóm tắt dữ liệu cá nhân theo nơi lưu](#5-tóm-tắt-dữ-liệu-cá-nhân-theo-nơi-lưu)
6. [Cần người dùng xác nhận](#6-cần-người-dùng-xác-nhận)

---

## 1. Danh sách thực thể

| # | Thực thể | Định nghĩa | Khóa nghiệp vụ | Nơi lưu chính |
|---|---|---|---|---|
| 1 | Tỉnh | Tỉnh / thành phố chứa các địa bàn. | `ma` (vd `bac_ninh`) | bảng `tinh` |
| 2 | Địa bàn | Một xã / phường đang làm hồ sơ. | `ma` = `<tỉnh>/<xã>` (vd `bac_ninh/cam_ly`) | bảng `dia_ban`; trên máy: thư mục `data/<tỉnh>/<xã>/`, file `dia_ban.json` |
| 3 | Thôn / TDP | Thôn hoặc tổ dân phố của địa bàn, kèm tờ bản đồ thuộc nó và thôn cũ đã gộp vào. | (`dia_ban_id`, `ten`) | bảng `thon`; trên máy: `thon.json` |
| 4 | Người dùng | Một Gmail được quản trị thêm vào hệ. | `email` | bảng `nguoi_dung` |
| 5 | Quyền địa bàn | Người A được `sua` hay `xem` ở địa bàn B. | (`nguoi_dung_id`, `dia_ban_id`) | bảng `quyen_dia_ban` |
| 6 | Thiết bị, phiên | Một máy / trình duyệt / máy thợ đã đăng nhập và các phiên của nó. | `thiet_bi.id`; phiên nhận bằng sha256 | bảng `thiet_bi`, `phien_dang_nhap`, `ma_ghep` |
| 7 | Phiên | Một lượt làm việc có tên: phiên Bước 1 (`phien_<ngày>`), phiên OCR hồ sơ GCN theo thôn (`ocr_<thôn>`), phiên OCR đơn ĐKĐĐ (`ddk_<thôn>`). | (`dia_ban_id`, `ma`) | bảng `phien_ocr` (phiên OCR); phiên Bước 1 là cột chữ `phien` trong `phan_loai_thua` và đường `dot/<phiên>/` trong `tep_dia_ban` |
| 8 | Thửa (danh sách phân loại) | Một thửa của kết quả Bước 1, đã xếp vào nhóm Đất ở / Nông nghiệp / UBND / Khác, có chủ hay chưa. | (`dia_ban_id`, `tdp`, `ma_to_thua`) | bảng `phan_loai_thua`; file `PHAN_LOAI_DAT.xlsx`; Google Sheet *Danh sách phân loại — <xã>* |
| 9 | Thửa (sổ theo dõi) | Một thửa của sổ theo dõi tiến độ thu GCN / CCCD / đơn. | (`dia_ban_id`, `tab`, `ma_to_thua`) | bảng `theo_doi_thua`; file `THEO_DOI_GCN.xlsx`; Google Sheet *Sổ theo dõi theo thôn — <xã>* |
| 10 | Quy chủ thửa | Tên chủ / ghi chú người làm xác minh trên bản đồ, đè lên kết quả Bước 1. | (`dia_ban_id`, `ma_to_thua`) | bảng `quy_chu_thua` (từ máy quản trị), `quy_chu_sua` (sửa trên máy chủ); trên máy: `ban_do/nhat_ky_quy_chu.xlsx` |
| 11 | Chủ sử dụng | Người / hộ có tên trên GCN, trên thẻ căn cước hoặc trên đơn. **Không có bảng riêng** — là các cột của dòng rà soát, sổ theo dõi, đơn. | không có khóa riêng; nối bằng số định danh (cột I) hoặc họ tên | trong `ra_soat_dong.gia_tri`, `theo_doi_thua.gia_tri`, `don_dkdd` |
| 12 | Hồ sơ quét | Bộ file quét của một GCN (`<Mã> - GCN.pdf` + `<Mã> - GT.pdf`) hoặc một đơn ĐKĐĐ đã ký, chờ OCR. | (`dia_ban_id`, `loai`, `don_vi`, `duong`) | bảng `ho_so_quet`; nội dung trong kho tệp (`tep`) |
| 13 | Hồ sơ tiếp nhận | Một hồ sơ chụp từ điện thoại / app, trước khi chuyển thành hồ sơ quét. | `id`; so trùng theo `khoa_ma` | bảng `tn_ho_so` |
| 14 | Trang | Một trang ảnh của hồ sơ tiếp nhận (GCN hoặc GT); hoặc một trang PDF đã OCR (nằm trong kết quả hồ sơ OCR). | (`ho_so_id`, `loai`, `stt`) | bảng `tn_trang`; trang OCR trong `ho_so.ket_qua.pages[]` |
| 15 | Hồ sơ OCR | Kết quả Bước 4 của một hồ sơ trong một phiên: chữ từng trang, góc xoay, dòng máy đọc. | (`phien_ocr_id`, `ma`) | bảng `ho_so` + `ho_so_tep`; trên máy: `dot/<phiên>/ho_so/<Mã>/<Mã>.json` |
| 16 | GCN | Giấy chứng nhận quyền sử dụng đất. **Không có bảng riêng** — nhận theo mã hồ sơ (số phát hành) và các cột C, D, E của dòng rà soát. | mã đã chuẩn hóa (`config.dossier_code_key`) | `ra_soat_dong`, `da_lam_dong.khoa_ma`, `ban_giao.khoa_ma` |
| 17 | CCCD / giấy tờ tùy thân (GT) | Thẻ căn cước / CMND của chủ sử dụng. **Không có bảng riêng** — các cột I, J, K, L của dòng rà soát; ảnh trong kho tệp. | số định danh | `ra_soat_dong.gia_tri`, `don_mo.ket_qua.cccd`, file `<Mã> - GT.pdf` |
| 18 | Đơn ĐKĐĐ | Đơn đăng ký đất đai đã lưu ở trang Nhập đơn (thửa chưa có GCN), kèm PDF đơn đã ký và PDF căn cước. | (`dia_ban_id`, `ma_khach`); mã đơn `ma` | bảng `don_dkdd`; đơn đang nhập: `don_mo` |
| 19 | Dòng rà soát | Một dòng người–thửa của bảng rà soát sau OCR; người kiểm sửa và đặt trạng thái. | (`phien_ocr_id`, `bang`, `ma_dong`) | bảng `ra_soat_dong` (`bang` = `ra_soat.xlsx` cho bảng chính); trên máy: file `Rà soát <thôn>.xlsx` |
| 20 | Danh sách đã làm (Biểu 1) | Các hồ sơ đã xử lý ở lượt trước, dùng để không làm lại. | (`dia_ban_id`, `khoa_ma`) hoặc `to_thua` | bảng `da_lam_nguon`, `da_lam_dong` |
| 21 | Báo cáo Bước 5 | Một file BIEU 01 đã xuất (một phiên hoặc gom cả xã). | (`dia_ban_id`, `duong_dan`) | bảng `bao_cao`; file xlsx trong kho tệp |
| 22 | Bàn giao | Một hồ sơ đã bàn giao trong một báo cáo. | (`dia_ban_id`, `bao_cao`, `khoa_ma`) | bảng `ban_giao`; trên máy: `ban_giao/so_ban_giao.xlsx` |
| 23 | Báo cáo ngày, mốc tiến độ | Số liệu tiến độ theo thôn, chụp mỗi ngày. | (`dia_ban_id`, `ngay`) | bảng `tien_do_moc`; file `bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx`; Google Sheet *Báo cáo công việc — <xã>* |
| 24 | Bản đồ | Bộ bản đồ địa chính (.dgn) của một xã cũ và các tờ đã đọc. | bộ: (`dia_ban_id`, `ma`); tờ: (`bo_id`, `so_to`) | bảng `bo_ban_do`, `to_ban_do` |
| 25 | Việc máy thợ | Một việc chạy lâu trong hàng đợi (OCR, Bước 1/2/5, đọc DGN, ghi sổ nền…). | `id`; chống trùng bằng (`dia_ban_id`, `khoa_trung`) khi đang mở | bảng `viec` |
| 26 | Tệp | Một tệp gốc trong kho tệp, nhận bằng sha256 nội dung. | `sha256` | bảng `tep`, `tep_dia_ban`, `tep_tai_len`; nội dung trên đĩa máy chủ + Drive kho |
| 27 | Nhật ký | Dấu vết kiểm tra: ai, máy nào, lúc nào, trước / sau. | `id`; nối một lần ghi bằng `luot` | bảng `nhat_ky`, `lich_su` |

Bảng phụ không mô tả chi tiết (trạng thái tạm, không mang nghiệp vụ riêng): `khoa_lap` (chống gửi trùng, giữ 48 giờ), `su_kien` (sự kiện cho app), `gop_nap_bang` (màn hình Gộp bảng rà soát), `doi_chieu_giu` (dòng Đối chiếu chủ đã Giữ nguyên), và các bảng UNLOGGED `gop_ket_qua_so`, `dang_lam`, `tripod`, `ve_tai`, `sheet_nho`, `phan_loai_da_mo`, `gioi_han_dang_nhap` ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 11).

Bảng phụ **có dữ liệu cá nhân** dù chỉ tạm: `gop_nap_bang.dong` (dòng của bảng rà soát trả về — họ tên, số định danh…), `gop_ket_qua_so.kq` (kết quả so của lần nạp gộp, cùng các dòng đó), `khoa_lap.than_phan_hoi` (nguyên phản hồi lần đầu, giữ 48 giờ), `su_kien.du_lieu` (dữ liệu kèm sự kiện thay đổi), `dang_lam.ten` (tên người đang mở hồ sơ).

---

## 2. Sơ đồ quan hệ

Đường liền: khóa ngoại trong CSDL. Đường chấm: nối theo giá trị (mã tờ-thửa, mã hồ sơ), không có khóa ngoại.

```mermaid
erDiagram
    TINH ||..o{ DIA_BAN : "chứa (phần trước / của mã)"
    DIA_BAN ||--o{ THON : "có"
    DIA_BAN ||--o{ QUYEN_DIA_BAN : "cấp cho"
    NGUOI_DUNG ||--o{ QUYEN_DIA_BAN : "được"
    NGUOI_DUNG ||--o{ THIET_BI : "đăng nhập trên"
    THIET_BI ||--o{ PHIEN_DANG_NHAP : "giữ"
    NGUOI_DUNG ||--o{ MA_GHEP : "tạo mã ghép"
    DIA_BAN |o--o{ MA_GHEP : "mã cho địa bàn"
    DIA_BAN ||--o{ PHIEN_OCR : "có"
    PHIEN_OCR ||--o{ HO_SO : "gồm"
    HO_SO ||--o{ HO_SO_TEP : "có file"
    TEP ||--o{ HO_SO_TEP : "là nội dung của"
    PHIEN_OCR ||--o{ RA_SOAT_DONG : "có dòng"
    HO_SO ||..o{ RA_SOAT_DONG : "theo ma_ho_so"
    DIA_BAN ||--o{ HO_SO_QUET : "chờ OCR"
    TEP ||--o{ HO_SO_QUET : "nội dung"
    DIA_BAN ||--o{ TN_HO_SO : "tiếp nhận"
    TN_HO_SO ||--o{ TN_TRANG : "có trang"
    TEP ||--o{ TN_TRANG : "ảnh"
    TN_HO_SO ||..o{ HO_SO_QUET : "chuyển thành"
    DIA_BAN ||--o{ DON_DKDD : "có đơn"
    TEP |o--o{ DON_DKDD : "PDF đơn, PDF CCCD, chữ ký"
    DON_DKDD ||..o{ HO_SO_QUET : "chuyển thành (loại ddk)"
    NGUOI_DUNG ||--o{ DON_MO : "đang nhập"
    DIA_BAN ||--o{ DON_MO : "đơn đang mở"
    DIA_BAN ||--o{ PHAN_LOAI_THUA : "Bước 1"
    DIA_BAN ||--o{ THEO_DOI_THUA : "sổ theo dõi"
    DIA_BAN ||--o{ QUY_CHU_THUA : "quy chủ (máy quản trị)"
    DIA_BAN ||--o{ QUY_CHU_SUA : "quy chủ (máy chủ)"
    PHAN_LOAI_THUA ||..o| THEO_DOI_THUA : "theo ma_to_thua"
    PHAN_LOAI_THUA ||..o| QUY_CHU_SUA : "theo ma_to_thua"
    DIA_BAN ||--o{ BO_BAN_DO : "có bộ"
    BO_BAN_DO ||--o{ TO_BAN_DO : "có tờ"
    TO_BAN_DO ||..o{ PHAN_LOAI_THUA : "theo số tờ"
    DIA_BAN ||--o| DA_LAM_NGUON : "danh sách đã làm"
    DIA_BAN ||--o{ DA_LAM_DONG : "dòng đã làm"
    DIA_BAN ||--o{ BAO_CAO : "báo cáo Bước 5"
    PHIEN_OCR |o--o{ BAO_CAO : "một phiên (trống nếu gom)"
    TEP ||--o{ BAO_CAO : "file xlsx"
    VIEC |o--o{ BAO_CAO : "việc đã xuất"
    BAO_CAO ||..o{ BAN_GIAO : "theo tên báo cáo"
    DIA_BAN ||--o{ TIEN_DO_MOC : "mốc ngày"
    DIA_BAN ||--o{ VIEC : "hàng đợi"
    PHIEN_OCR |o--o{ VIEC : "việc của phiên"
    THIET_BI |o--o{ VIEC : "máy thợ nhận"
    DIA_BAN ||--o{ TEP_DIA_BAN : "cây tệp"
    TEP ||--o{ TEP_DIA_BAN : "nội dung"
    NGUOI_DUNG ||..o{ NHAT_KY : "ghi bởi"
    RA_SOAT_DONG ||..o{ LICH_SU : "lịch sử ô"
```

---

## 3. Chi tiết thực thể

Chỉ liệt kê trường chính. Đủ cột và chú thích: `trung_tam/mo_hinh.py`.

### 3.1 Địa bàn, thôn / TDP

**`dia_ban`** — *có phiên bản*

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `ma` | chữ ≤ 120 | Có, duy nhất | `bac_ninh/cam_ly` | quản trị tạo | |
| `ten_tinh`, `ten_xa` | chữ | Có | `Bắc Ninh`, `Cẩm Lý` | quản trị | |
| `ma_xa` | chữ ≤ 10 | Không | `00000` | `dia_ban.json` | |
| `cau_hinh` | JSON | Có* | `{"quy_doi_to": …, "da_lam": …}` | `dia_ban.json` (quy đổi tờ, địa chỉ 2 cấp, danh sách đã làm) | |
| `cat_luc` | thời điểm | Không | — | nút Cất ở trang Quản trị (cất mềm, dữ liệu giữ) | |

**`tinh`** — khóa chính `ma`; `ten` (vd `Bắc Ninh`), `cap` (`Tỉnh` / `Thành phố`).

**`thon`** — *có phiên bản*

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `dia_ban_id` | số | Có | `1` | | |
| `ten` | chữ | Có (duy nhất trong địa bàn) | `Thôn An Đức` | `thon.json` / trang Quản trị | |
| `thu_tu` | số | Có* | `3` | | |
| `to_ban_do` | JSON danh sách | Có* | `["12", "13"]` | tờ 2 cấp (bản đồ hiện hành) của thôn | |
| `thon_cu` | JSON | Có* | `{"Thôn Cũ A": ["5", "6"]}` | thôn cũ gộp vào và tờ 3 cấp của nó; **giữ thứ tự khai** | |

### 3.2 Người dùng, quyền, thiết bị

**`nguoi_dung`** — *có phiên bản*

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `email` | chữ ≤ 320, chữ thường | Có, duy nhất | `ten@gmail.com` | quản trị thêm (`banin-quan-tri them-nguoi`) | Có |
| `ho_ten` | chữ | Có* | `Nguyễn Văn A` | quản trị | Có |
| `vai` | `admin` / `nhan_vien` | Có | `nhan_vien` | | |
| `khoa` | đúng/sai | Có | `false` | khóa thì mọi phiên bị từ chối | |

**`quyen_dia_ban`** — `nguoi_dung_id`, `dia_ban_id`, `vai` ∈ {`sua`, `xem`}. Admin không cần dòng ở đây.

**`thiet_bi`**

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `nguoi_dung_id` | số | Có | `7` | | |
| `ten` | chữ | Có | `LAPTOP-PHONG-1` | máy khách tự khai | Gián tiếp |
| `loai` | `windows` / `mac` / `android` / `ios` / `khac` / `tho` / `web` | Có | `web` | máy khách tự khai | |
| `ban_app` | số | Không | `10203` (bản 1.2.3) | header `X-BaNin-Ban` | |
| `dung_cuoi_luc`, `thu_hoi_luc` | thời điểm | Có / Không | — | thu hồi → mọi phiên hết hiệu lực | |
| `thong_tin` | JSON | Không | — | máy thợ tự báo loại việc nhận, thư mục đổi tên | |

**`phien_dang_nhap`** — chỉ lưu `bam` (sha256 của chuỗi phiên), `het_han_luc`, `ket_thuc_luc`. **`ma_ghep`** — mã QR ghép điện thoại: `bam`, `het_han_luc` (10 phút), `dung_luc` (một lần).

### 3.3 Thửa: phân loại, sổ theo dõi, quy chủ

**Mã tờ-thửa** (`ma_to_thua`) = `<số tờ>_<số thửa>` theo bản đồ địa chính hiện hành (2 cấp), khóa chuẩn hóa `47` = `47.0` = `047`. Ví dụ giả: `12_345`. Là khóa nối giữa phân loại, sổ theo dõi, quy chủ, bản đồ. **DLCN: Gián tiếp** khi đi cùng tên chủ.

**`phan_loai_thua`**

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `tdp` | chữ | Có* (`''` = phiên chưa gắn TDP) | `TDP Số 1` | tham số `--tdp` Bước 1 | |
| `phien` | chữ | Có* | `phien_2026-10-28` | mã phiên Bước 1 | |
| `ma_to_thua` | chữ ≤ 80 | Có | `12_345` | Excel TDP | Gián tiếp |
| `gia_tri` | JSON | Có* | `{"Thông tin chủ": "Nguyễn Văn A", "Diện tích": "250.5", "Mã loại đất": "ONT", …}` | dòng của `PHAN_LOAI_DAT.xlsx` (cột ở mục 4.1) | **Có** (tên chủ, địa chỉ thửa) |

**`theo_doi_thua`** — *có phiên bản*

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `tab` | chữ | Có | `THEO DÕI` hoặc `HỒ SƠ OCR` | sheet của sổ | |
| `ma_to_thua` | chữ | Có | `12_345` | Bước 1 / Bước 5 | Gián tiếp |
| `thu_tu` | số | Có | `0` (STT = `thu_tu + 1`) | | |
| `gia_tri` | JSON | Có* | `{"Chủ sử dụng xác minh": "Nguyễn Văn A", "Đã thu CCCD": "Đã thu", "Hồ sơ GCN/GT": "AA 123456", …}` | cột của `THEO_DOI_GCN.xlsx` trừ STT, Kiểm tra (mục 4.2) | **Có** |
| `khoa_tim`, `da_nop_gcn`, `da_nop_don` | chữ / đúng/sai | Có* | — | tính lại mỗi lần ghi để lọc trong CSDL | Gián tiếp |

**`quy_chu_thua`**, **`quy_chu_sua`** (*có phiên bản*) — (`dia_ban_id`, `ma_to_thua`) + `gia_tri` {cột: giá trị mới nhất}: `Tên chủ`, `Ghi chú`, `Thông tin chủ`, kèm `luc` từng cột; `quy_chu_sua.nguoi_dung_id` = người sửa lần cuối. **DLCN: Có** (tên chủ). Trang Bản đồ lấy cột nào sửa mới hơn giữa hai bảng.

### 3.4 Hồ sơ quét, tiếp nhận, trang

**`ho_so_quet`**

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `loai` | `gcn` / `ddk` | Có | `gcn` | | |
| `don_vi` | chữ | Có | `Thôn An Đức` | thôn / TDP OCR theo đơn vị | |
| `duong` | chữ ≤ 600 | Có | `AA 123456/AA 123456 - GCN.pdf` | đường trong thư mục đơn vị, như trên máy | Gián tiếp (mã GCN) |
| `tep_id` | số → `tep` | Có | | kho tệp | **Có** (nội dung là ảnh GCN / CCCD) |
| `nguoi_tao_id` | số | Không | | | |

**`tn_ho_so`** — *có phiên bản* (`phien_ban` là `rev` của giao thức điện thoại)

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `ngay` | ngày (giờ Việt Nam) | Có | `2026-11-20` | ngày nhận | |
| `thon` | chữ | Có | `Thôn An Đức` | người chụp chọn | |
| `ma`, `khoa_ma` | chữ ≤ 60 | Không | `AA 123456`, `aa123456` | điện thoại đọc / người gõ / RapidOCR (`ma_nguon`) | Gián tiếp |
| `trang_thai` | `dang_chup` / `cho_chuyen` / `trung` / `loi_chuyen` / `da_chuyen` / `huy` | Có | `cho_chuyen` | | |
| `can_kiem`, `ly_do_kiem` | đúng/sai, chữ | Có* | `true`, `khong_doc_duoc` | | |
| `ma_goi_y`, `ma_ung_vien` | chữ, JSON | Không / Có* | `AA 123456` | máy chủ đọc bìa (RapidOCR) | Gián tiếp |
| `gt_chep_tu` | số → `tn_ho_so` | Không | | Dùng GT của hồ sơ khác cùng ngày | |
| `chuyen` | JSON | Không | `{"luc": …, "tep": [{"ten", "sha256"}]}` | lần chuyển sang hồ sơ quét | |

**`tn_trang`** — `ho_so_id`, `loai` ∈ {`GCN`, `GT`}, `stt`, `tep_id` (JPEG đã chuẩn hóa, **đã bỏ EXIF**), `rong`, `cao`, `xoay` (0/90/180/270), `goc` (4 góc 0–1), `canh_bao`, `op` (khóa chống trùng). **DLCN: Có** (ảnh giấy tờ).

### 3.5 Phiên OCR, hồ sơ OCR, dòng rà soát

**`phien_ocr`** — (`dia_ban_id`, `ma`) duy nhất; `ma` vd `ocr_an_duc`, `ddk_an_duc`; `manifest`, `tong_ket` (JSON của Bước 4, gồm khối `llm` số token từ 28/11/2026). Cột `vao_phien` **không còn dùng** từ 18/11/2026.

**`ho_so`** — *có phiên bản*; (`phien_ocr_id`, `ma`); `ket_qua` = nguyên `<Mã>.json` Bước 4 (chữ OCR từng trang, góc xoay, trường đọc ra kèm nguồn). **DLCN: Có** (chữ OCR chứa họ tên, số định danh…). **`ho_so_tep`** — `ten` (vd `AA 123456 - GT.pdf`) → `tep_id`, `so_trang`.

**`ra_soat_dong`** — *có phiên bản*, khóa lạc quan theo dòng

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `bang` | chữ | Có | `ra_soat.xlsx` (bảng chính), `ra_soat_moi_20261120_093000.xlsx` (bảng phụ) | khóa bảng trên máy chủ (`config.table_key`): bảng chính luôn `ra_soat.xlsx`, bảng phụ giữ tên `ra_soat_moi_<giờ>.xlsx`; `Rà soát <thôn>.xlsx` chỉ là tên file trên máy | |
| `ma_dong` | chữ ≤ 300 | Có | `AA 123456#1`, `AA 123456#tay1`, `AA 123456#0` (chờ OCR lại) | máy đọc / thêm tay | Gián tiếp |
| `ma_ho_so` | chữ | Có | `AA 123456` | | Gián tiếp |
| `trang_thai` | `Chưa kiểm` / `Đã kiểm` / `Loại bỏ` | Có | `Chưa kiểm` | người kiểm | |
| `ghi_chu` | chữ | Có* | `Đối chiếu lại năm sinh` | người kiểm | Có thể có |
| `gia_tri` | JSON {chữ cột: giá trị} | Có* | `{"C": "AA 123456", "D": {"ngay": "2015-06-01"}, "H": "Nguyễn Văn A", "I": "001090000123", "AA": 250.5}` | OCR rồi người kiểm sửa; cột như mục 4.3 | **Có** |
| `may` | JSON | Có* | `{"_phan_loai": "Đủ C, D, I, J", "_yellow": ["J"]}` | phần máy đọc ghi, người kiểm không sửa | Gián tiếp |

Mọi lần thêm / sửa / xóa dòng được trigger CSDL chép vào `lich_su` (trước / sau từng ô).

### 3.6 Đơn ĐKĐĐ

**`don_dkdd`** — *có phiên bản*

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `ma_khach` | chữ ≤ 80 | Có (duy nhất trong địa bàn) | `9f1c…` | id đơn ở app — gửi lại không tạo đơn thứ hai | |
| `ma`, `khoa_ma` | chữ ≤ 60 | Có | `CHUACOGIAY_<mã xã>_12_345` | mã đơn thửa chưa có GCN | Gián tiếp |
| `thon` | chữ | Có | `Thôn An Đức` | | |
| `ho_ten` | chữ | Có* | `Nguyễn Văn A` | người nhập | **Có** |
| `mau` | chữ ≤ 10 | Có* | — | mẫu đơn: đất ở / NN 1 chủ 1 thửa / NN 1 chủ nhiều thửa / 15a chung quyền (`data/templates/word/`) | |
| `form` | JSON | Có* | `{"o_nhap": {"cccd": "001090000123", "dien_thoai": "0900000000", "email": "ten@example.com", "to": "12", "thua": "345", …}}` | ô của trang Nhập đơn (`o_nhap`); đơn app điện thoại gửi: bản ghi của app (`form.fullName`, `idNumber`, `phone`, `email`…) | **Có** (số định danh, số điện thoại, email) |
| `so_thua` | số | Có* | `1` | | |
| `ngay_luu` | ngày | Có | `2026-11-20` | giữ nguyên khi ký bù | |
| `trang_thai` | `da_luu` / `da_chuyen` / `huy` | Có | `da_luu` | | |
| `nguon` | `may_tinh` / `dien_thoai` | Có | `may_tinh` | | |
| `tep_don_id`, `tep_cccd_id`, `tep_chu_ky_id`, `tep_truoc_id`, `tep_sau_id` | số → `tep` | Không | | PDF đơn đã ký, PDF hai mặt thẻ, ảnh chữ ký, ảnh mặt trước / sau | **Có** |
| `chu_ky_cho_tep_id` | số → `tep` | Không | | ảnh chữ ký điện thoại gửi cho đơn đã lưu chưa ký (Ký bù), chờ app máy tính dựng lại đơn | **Có** |
| `dien_chu` | JSON | Không | `{"ten": "Nguyễn Văn A", "thua": {"12_345": ""}}` | ô Thông tin chủ đơn đã tự điền vào danh sách phân loại | **Có** |

**`don_mo`** — đơn đang mở trên trang Nhập đơn: `anh` (ảnh gốc mới nhất theo loại), `ket_qua` (thẻ đã cắt, `cccd` {so, ho_ten, ngay_sinh, gioi_tinh, dia_chi}), `mo_luc`, `dong_luc`. **DLCN: Có.** Ảnh đã xử lý của bản web ở `/var/lib/banin/don_web/_don/<id>/`, xóa sau 24 giờ.

### 3.7 Danh sách đã làm, báo cáo, bàn giao, tiến độ

**`da_lam_nguon`** — một dòng mỗi địa bàn: `ten` (tên file), `sheet` (tên sheet đã nhập), `tep_id`, `so_dong`. **`da_lam_dong`** — `dong` (số dòng trong sheet), `ma`, `khoa_ma` (mã GCN chuẩn hóa), `to_thua` (`12_345`), `chu`, `dia_chi`. **DLCN: Có** (`chu`, `dia_chi`).

**`bao_cao`**

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `phien_ocr_id` | số | Không (trống = báo cáo gom) | | | |
| `cac_phien` | JSON danh sách | Có* | `["ocr_an_duc", "ocr_cho_sa"]` | báo cáo gom | |
| `ten`, `duong_dan` | chữ | Có | `dot/ocr_an_duc/bao_cao/<tên file>` | | |
| `tep_id` | số → `tep` | Có | | file BIEU 01 xlsx | **Có** (nội dung) |
| `tham_so`, `kiem` | JSON | Có* | `{"so_dong": 120, "ho_so": {…}}` | `<tên>_kiem.json` của Bước 5 | Gián tiếp |
| `viec_id`, `nguoi_tao_id` | số | Không | | | |

**`ban_giao`** — (`dia_ban_id`, `bao_cao`, `khoa_ma`) duy nhất; `ma_ho_so`, `phien`, `thon`, `ngay`, `ghi_chu`, `dau` (dấu nội dung lúc xuất — khác dấu hiện tại là "sửa sau bàn giao"), `nguoi_dung_id`. **DLCN: Gián tiếp.**

**`tien_do_moc`** — (`dia_ban_id`, `ngay`) duy nhất; `du_lieu` = số tổng và theo thôn trong ngày. Không chứa tên người.

### 3.8 Bản đồ

**`bo_ban_do`** — `ma`, `ten`, `mau` (màu vẽ), `xa_cu`, `chinh` (bộ gắn Bước 1), `bo_luc` (cất mềm), `sua_web_luc`. **`to_ban_do`** — (`bo_id`, `so_to`) duy nhất; `noi_dung` (nhị phân: JSON tờ nén gzip — ranh thửa, nhãn), `sha256`, `so_thua`, `goc` (file .dgn nguồn). **DLCN: Có** — nhãn trên bản đồ mang tên chủ ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 1).

### 3.9 Việc máy thợ

**`viec`**

| Trường | Kiểu | Bắt buộc | Ví dụ giả | Nguồn | DLCN |
|---|---|---|---|---|---|
| `loai` | chữ ≤ 40 | Có | `buoc_2`, `cap_nhat_so` | nơi xếp việc | |
| `khoa_trung` | chữ | Không | `so_nen:12:ra_soat.xlsx` | hai việc cùng khóa không cùng mở | |
| `tham_so` | JSON | Có* | | | Có thể có |
| `trang_thai` | `cho` / `dang_lam` / `xong` / `loi` / `huy` | Có | `cho` | | |
| `han_thue`, `so_lan_nhan` | thời điểm, số | Không / Có* | | máy nhận phải gia hạn; số lần nhận chặn máy cũ ghi đè | |
| `khong_truoc` | thời điểm | Không | | việc hẹn giờ | |
| `tien_do`, `thong_bao` | số 0–100, chữ | Có* | `40`, `OCR 12/30 hồ sơ` | máy làm việc gửi | |
| `ket_qua`, `loi` | JSON, chữ | Không | | | Có thể có |
| `nhat_ky_truc_tiep` | JSON | Không | ≤ 1.000 dòng cuối | xóa khi xong / nhận lại | Có thể có |

### 3.10 Tệp

**`tep`** — `sha256` (duy nhất), `co` (byte). Hai hồ sơ cùng một file chỉ giữ một bản. Nội dung trên đĩa máy chủ theo sơ đồ `<2>/<2>/<sha256>` và trên Drive kho `kho_tep/<sha256>` (bản gốc khi bật Drive). **`tep_dia_ban`** — cây tệp của địa bàn cho máy thợ: `duong` (vd `dot/phien_2026-10-28/phan_loai/PHAN_LOAI_DAT.xlsx`), `phien_ban`. **`tep_tai_len`** — tệp người của địa bàn đã tải lên; lưu đơn chỉ nhận sha256 có ở bảng này cho đúng địa bàn.

### 3.11 Nhật ký

**`nhat_ky`** — chỉ thêm (trigger chặn sửa / xóa), không khóa ngoại: `luc`, `nguoi_dung_id`, `email`, `thiet_bi_id`, `dia_ban_id`, `hanh_dong` (vd `them`, `sua`, `xoa`, `dang_nhap`, `dang_nhap_hong`, `tai_zip`), `doi_tuong`, `doi_tuong_id`, `truoc`, `sau`, `nguon`, `luot`, `ma`. **DLCN: Có** (`truoc` / `sau` chứa giá trị ô; `email`; IP khi đăng nhập hỏng).

**`lich_su`** — chỉ thêm, do trigger ghi cho `ra_soat_dong`, `theo_doi_thua`, `quy_chu_sua`, `don_dkdd`: `bang`, `viec` (`them` / `sua` / `xoa`), `ban_ghi_id`, `phien_ocr_id`, `nhom`, `ma`, `ma_ho_so`, `truoc`, `sau` (chỉ ô đổi), người, thiết bị, `nguon`, `luot`. **DLCN: Có.**

---

## 4. Cột các biểu mẫu Excel chính

### 4.1 Danh sách phân loại — `PHAN_LOAI_DAT.xlsx` (Bước 1)

Nơi: `dot/<phiên Bước 1>/phan_loai/` trong cây tệp địa bàn; bảng `phan_loai_thua`; Google Sheet *Danh sách phân loại — <xã>*. Sheet: `TỔNG HỢP`, `Đất ở - Có chủ`, `Đất ở - Chưa có chủ`, `NN - Có chủ`, `NN - Chưa có chủ`, `Đất UBND`, `Đất khác`, `Cần rà soát`, `Khác biệt trùng khóa`, `Đã xử lý - loại` ([cac-buoc.md](../cac-buoc.md) mục 2).

| Cột | Nghĩa | Nguồn | DLCN |
|---|---|---|---|
| Mã tờ-thửa | Khóa thửa `<tờ>_<thửa>` | tính từ tờ / thửa | Gián tiếp |
| Xã 2 cấp, Xã 3 cấp | Xã theo địa chỉ mới / cũ | Excel TDP (bắt buộc) | |
| Số tờ bản đồ, Số thứ tự thửa đất | Tờ / thửa bản đồ hiện hành (2 cấp) | Excel TDP (bắt buộc) | |
| Số tờ bản đồ (3 cấp), Số thứ tự thửa đất (3 cấp) | Tờ / thửa của xã cũ | Excel TDP (tùy chọn) | |
| Tên chủ | Tên tổ ghi khi điều tra; quy chủ trên bản đồ ghi vào cột này | Excel TDP / trang Bản đồ | **Có** |
| Thông tin chủ | Tên chủ theo bản đồ địa chính; trang Nhập đơn tự điền | Excel TDP (bắt buộc) | **Có** |
| Địa chỉ thửa đất chi tiết | Địa chỉ thửa | Excel TDP (bắt buộc) | Gián tiếp |
| Diện tích | m² | Excel TDP (bắt buộc) | |
| Mã loại đất, Tên loại đất | vd `ONT`, `CLN`; mã ghép `ODT+CLN` vào *Cần rà soát*. Tên loại đất do Bước 1 tra từ mã, chèn ngay sau Mã loại đất | Excel TDP / Bước 1 | |
| Loại đất, Có chủ | Nhóm đất (Đất ở / Đất nông nghiệp / Đất UBND / Đất khác / Chưa phân loại) và `Đã có` / `Chưa có`. Bốn sheet *Đất ở / NN – Có / Chưa có chủ* bỏ cả hai cột; *Đất khác* chỉ có Có chủ | Bước 1 | |
| Ghi chú | Ghi chú quy chủ | trang Bản đồ | Có thể có |
| Lý do | Lý do đưa thửa vào rà soát — chỉ sheet *Cần rà soát* | Bước 1 | |
| TDP, Nguồn | Cột phụ của Bước 1 (Nguồn = tên file TDP) | Bước 1 | |
| Thôn cũ, Tờ chung với / Thôn mới | Chỉ ở file tách theo thôn / thôn cũ | Bước 1 chế độ tách | |

Cột *Đã thu hồi* của Excel TDP chỉ dùng lúc phân loại, bị bỏ khi xuất (`export_land_sheet`, `scripts/1_process_land_data.py`). Khi đọc file vào `phan_loai_thua.gia_tri` (`ui/core/ban_do.nap_gd1`), máy thêm *Sheet nguồn* (tên sheet của dòng) và ghi *Lý do* thành *Lý do rà soát*.

### 4.2 Sổ theo dõi — `THEO_DOI_GCN.xlsx` (Bước 2, cấu trúc phiên bản 2, chốt 06/11/2026)

Nơi: bảng `theo_doi_thua`; trên máy `theo_doi/THEO_DOI_GCN.xlsx`; Google Sheet *Sổ theo dõi theo thôn — <xã>*. Sheet `THEO DÕI`, `HỒ SƠ OCR`, `Xung đột nguồn`, `HƯỚNG DẪN` ([cac-buoc.md](../cac-buoc.md) mục 3).

| Cột | Nghĩa | Nguồn | DLCN |
|---|---|---|---|
| A–N (xanh): STT, Mã tờ-thửa, Xã 2 cấp, Xã 3 cấp, Số tờ bản đồ, Số thứ tự thửa đất, Số tờ bản đồ (3 cấp), Số thứ tự thửa đất (3 cấp), Loại đất, Mã loại đất, Diện tích, Thông tin chủ, Địa chỉ thửa đất chi tiết, Sheet nguồn | Thông tin thửa từ Bước 1 | Bước 1 | Thông tin chủ: **Có** |
| O–AB (vàng, nhập tay): Chủ sử dụng xác minh, Xác minh chủ, Tình trạng cấp GCN, Tình trạng giấy, Đã thu CCCD, Đã thu GCN, Lý do chưa thu, Tên file CCCD, Tên file GCN, Hồ sơ GCN/GT, Phiên GCN/GT, Đơn ĐKĐĐ, Phiên ĐKĐĐ, Ghi chú | Tiến độ thu hồ sơ của thửa; bốn cột hồ sơ do Bước 5 điền | người làm / Bước 5 | Chủ sử dụng xác minh: **Có**; tên file, mã hồ sơ: Gián tiếp |
| AC: Kiểm tra | Công thức cảnh báo | công thức của sổ | |

### 4.3 Bảng rà soát — `Rà soát <thôn>.xlsx` / `Đơn ĐKĐĐ <thôn>.xlsx` (Bước 4)

Nơi: bảng `ra_soat_dong`; trên máy `dot/<phiên>/`. Sheet `Rà soát` ([cac-buoc.md](../cac-buoc.md) mục 5, `scripts/ocr/review.py`).

| Nhóm | Cột | DLCN |
|---|---|---|
| Cột quản lý | ID dòng, Mã hồ sơ, Trạng thái rà soát (`Chưa kiểm` / `Đã kiểm` / `Loại bỏ`), Ghi chú người kiểm, Phân loại C,D,I,J (OCR), Quan hệ theo tài liệu, Vấn đề tự phát hiện, File GCN, File GT, Trang GCN / GT | Gián tiếp |
| GCN | C Số phát hành GCN, D Ngày cấp GCN, E Số vào sổ GCN | Gián tiếp |
| Chủ sử dụng | H Họ và tên, I Số định danh / CCCD, J Ngày sinh, K Giới tính, L Địa chỉ thường trú, M Pháp nhân trên GCN, N Vai trò pháp nhân | **Có** |
| Người sử dụng hiện tại | O Tên, P CCCD, Q Địa chỉ (2 cấp), R Lý do thay đổi | **Có** |
| Thửa | T Số tờ ghi trên GCN, U Số thửa ghi trên GCN, V Số tờ BĐĐC, W Số thửa BĐĐC, X Địa chỉ thửa đất, Z / AE / AJ Loại đất 1–3, AA / AF / AK Diện tích 1–3, AB / AG / AL Nguồn gốc 1–3, AY Phân loại thửa đất | Gián tiếp |
| Khác | AZ Số CMND trên GCN; *Thời hạn trên GCN* (ghi chú, không vào báo cáo) | **Có** (AZ) |

Màu hàng: đỏ = thiếu GCN / GT hay chưa OCR xong; xanh lục = GCN / GT không khớp hay có chuyển quyền; vàng nhạt = thiếu trường quan trọng hay đọc mờ.

### 4.4 Báo cáo Bước 5 — BIEU 01 (mẫu `BaoCao_ThuThap_OCR_mau_trang.xlsx`)

Sheet: `BIEU 01`, `TrangThaiXacThucSoGiayTo`, `CachNhap`, `LOAIMUCDICHSUDUNG`, `LOAINGUONGOCCHUYENQUYEN`, `LOAINGUONGOCSUDUNGDAT`. Dòng 1–3 tiêu đề, dòng 4 số thứ tự cột, dữ liệu từ dòng 5. Báo cáo kèm sheet `Chưa đạt chuẩn` (tùy chọn) và `DoiChieu`.

| Nhóm (dòng 1 của mẫu) | Cột | DLCN |
|---|---|---|
| — | A Số TT, B Mã ĐVHC cấp xã | |
| Thông tin về GCN | C Số phát hành GCN, D Ngày cấp GCN, E Số vào sổ GCN | Gián tiếp |
| Thông tin về tổ chức sử dụng đất | F Tên tổ chức, G Số định danh tổ chức | |
| Thông tin về chủ sử dụng / người đại diện | H Họ và tên, I Số định danh cá nhân / CCCD, J Ngày, tháng, năm sinh, K Giới tính, L Địa chỉ thường trú, M Pháp nhân trên GCN, N Vai trò pháp nhân trên GCN | **Có** |
| Người sử dụng đất hiện tại (không phải chủ pháp lý) | O Tên, P Số định danh (CCCD), Q Địa chỉ thường trú (2 cấp), R Lý do thay đổi | **Có** |
| Thông tin thửa đất | S Mã định danh thửa đất, T Số tờ ghi trên GCN, U Số thứ tự thửa ghi trên GCN, V Số hiệu tờ trên BĐĐC, W Số thứ tự thửa trên BĐĐC, X Địa chỉ thửa đất, Y Diện tích thửa đất; ba nhóm mục đích sử dụng: Z / AE / AJ Loại đất, AA / AF / AK Diện tích, AB / AG / AL Nguồn gốc, AC / AH / AM Hình thức, AD / AI / AN Thời hạn | Gián tiếp |
| Thông tin nhà ở | AO Loại tài sản gắn liền với đất, AP Khu nhà chung cư / hỗn hợp, AQ Nhà chung cư, AR Số căn hộ, AS Diện tích xây dựng, AT Diện tích sàn, AU Hình thức sở hữu, AV Thời hạn sở hữu, AW Cấp hạng | |
| Thông tin HSQ | AX Tên file quét GCN / CCCD | Gián tiếp |
| Phân loại thửa đất | AY Phân loại thửa đất | |
| Thông tin bổ sung (dòng 2: Chủ sử dụng) | AZ Số giấy tờ 1, BA Loại giấy tờ 1, BB Trạng thái xác thực số giấy tờ 1, BC Số giấy tờ 2, BD Loại giấy tờ 2, BE Trạng thái xác thực số giấy tờ 2 | **Có** |
| Thông tin bổ sung (dòng 2: Hồ sơ quét / Giấy chứng nhận) | BF Có file hồ sơ quét, BG Loại giấy chứng nhận | |
| Thông tin hệ thống | BH Guid (không được thay đổi) | |
| Kiểm tra thông tin để làm sạch | BI Tình trạng chủ, BJ Tình trạng thửa | |

Cột công thức của mẫu, chương trình không gõ đè: Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ (`scripts/ocr/excel_report.py`).

### 4.5 Báo cáo ngày — `BAO_CAO_CONG_VIEC.xlsx`

Nơi: `bao_cao_ngay/` của địa bàn; Google Sheet *Báo cáo công việc — <xã>*; mốc ngày ở `tien_do_moc` ([cac-buoc.md](../cac-buoc.md) mục 9). **Không chứa tên người** (chỉ số đếm theo thôn và loại đất).

| Sheet | Cột / dòng chính |
|---|---|
| `TỔNG HỢP` | Dòng 2 Kỳ theo dõi (nhập tay); từ dòng 6 mỗi thôn một dòng: A STT, B Tên thôn, C / D Phân khai 2026 / 2027 (nhập tay), E Tổng phân khai 2026-2027 (tự tính), F / G Đã cấp GCN — Thu thập (GCN, CCCD) / Hoàn thiện (Biểu 01), H / I trống (ẩn), J / K Đơn đăng ký — Thu thập / Hoàn thiện, L / M Đã bàn giao VPĐK — Đã cấp GCN / Đơn đăng ký, N Còn phải làm; khối O–T *Chưa khớp danh sách phân khai* (cùng sáu số) |
| Mỗi thôn một sheet | Dòng 7–12 sáu loại đất (Đất ở có chủ / không chủ, Đất NN có chủ / không chủ, Đất khác có chủ / không chủ), dòng 13 *Chưa khớp danh sách phân khai*, dòng 14 TỔNG CỘNG; C Tổng phải làm, D–G bốn số triển khai (máy ghi), H / I Đã bàn giao VPĐK (tự đếm từ sổ bàn giao, nhập tay thắng), J Còn lại phải làm `=C−H−I`, K Ngày thực hiện |
| `TỜ BẢN ĐỒ THÔN CŨ`, `QUY ĐỔI TỜ BẢN ĐỒ`, `LƯU Ý` | Dựng lại mỗi lượt: tờ của thôn / thôn cũ, bảng quy đổi tờ 3 cấp → 2 cấp, thửa ở tờ chưa gán thôn |

---

## 5. Tóm tắt dữ liệu cá nhân theo nơi lưu

| Nơi | Dữ liệu cá nhân | Ai đọc được | Bảo vệ / hạn |
|---|---|---|---|
| CSDL máy chủ (`ra_soat_dong`, `ho_so`, `theo_doi_thua`, `phan_loai_thua`, `quy_chu_*`, `to_ban_do`, `don_dkdd`, `don_mo`, `da_lam_dong`, `nguoi_dung`, `nhat_ky`, `lich_su`; bảng phụ `gop_nap_bang`, `gop_ket_qua_so`, `khoa_lap`, `su_kien`, `dang_lam` — mục 1) | Họ tên, số định danh, ngày sinh, địa chỉ, số điện thoại / email trong đơn, chữ OCR, Gmail và IP người dùng | Người có quyền địa bàn qua API; quản trị xem nhật ký | Chỉ nghe trong máy; nhật ký chỉ thêm, giữ không hạn |
| Kho tệp (đĩa máy chủ + Drive kho `kho_tep/`) | PDF GCN, PDF / ảnh CCCD, đơn đã ký, ảnh chữ ký, báo cáo xlsx | Người có quyền xem địa bàn; Gmail kho trên Drive | Drive là bản gốc; đĩa là bộ đệm 24 giờ / trần 20 GB |
| Bản sao lưu CSDL trên Drive (`csdl/banin-<ngày>_<giờ>.dump`) | Toàn bộ CSDL | Gmail kho | **Chưa mã hóa** (PC-2); 48 bản giờ + 30 bản ngày |
| Google Sheet cố định (`Bá Nin — Dữ liệu/<xã>/0. Bảng theo dõi`) | Tên chủ, địa chỉ thửa (sổ theo dõi, danh sách phân loại) | Người được chia sẻ Sheet | Chia sẻ do quản trị đặt |
| Drive kho, thư mục *Bàn giao tự động — <xã>* (gốc My Drive) | Bản chép báo cáo Bước 5, Thông báo, gói hồ sơ GCN / GT của mỗi báo cáo | Gmail kho; người được gửi link (máy chủ không tự đặt quyền chia sẻ) | Bản chép thật; máy chủ không tự xóa — thư mục không cần nữa thì bỏ vào thùng rác Drive bằng tay ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 3, *Bàn giao tự động lên Drive*) |
| Nhà cung cấp mô hình OCR qua 9router | Ảnh từng trang GCN / CCCD / đơn | Nhà cung cấp | Người dùng duyệt 22/10/2026; văn bản của đơn vị chưa ghi |
| Trình duyệt / app của người dùng | Nháp đơn, ô chưa lưu, ảnh chưa gửi, bộ đệm bản đồ | Đúng Gmail đã ghi | Xóa khi đăng xuất / 24 giờ (bản đồ: 30 ngày) |
| Máy quản trị / máy thợ (`data/`) | Hồ sơ gốc, bảng rà soát, sổ, `_cu_…` | Người dùng máy | Không vào git; bản cũ dọn tay sau 90 ngày |
| Máy thợ khi chạy việc (vùng tạm `banin_tho_*`; bộ đệm tệp `%LOCALAPPDATA%\BaNin\tho\tep`) | PDF / ảnh hồ sơ, bảng rà soát của việc đang chạy; tệp đã kéo từ kho | Người dùng máy | Vùng tạm xóa khi xong việc; tệp đệm không dùng quá 14 ngày bị xóa khi máy thợ khởi động (`trung_tam/tho.py`) |

Chi tiết: [bao-mat-luu-tru.md](../bao-mat-luu-tru.md).

---

## 6. Cần người dùng xác nhận

1. **Mức nhạy của mã GCN và mã tờ-thửa.** Tài liệu xếp là *Gián tiếp*. Đơn vị có coi số phát hành GCN là dữ liệu cá nhân trực tiếp không?
2. **Danh sách mẫu đơn (`don_dkdd.mau`).** Bốn mẫu Word ở `data/templates/word/` có phải là đủ và còn dùng hết không; giá trị mã của từng mẫu chưa ghi ở đây.
3. **Thực thể "Chủ sử dụng" không có bảng riêng.** Có cần một danh mục người (nối GCN, CCCD, đơn của cùng một người) cho nghiệp vụ sau này không, hay giữ nối theo số định danh như hiện tại.
4. **Cột F, G (tổ chức) và nhóm nhà ở AO–AW của BIEU 01.** Chương trình hiện không điền. Có cần điền cho xã sau không.
5. **Cột `phien_ocr.vao_phien`** không còn dùng từ 18/11/2026 nhưng vẫn giữ. Có cần một migration xóa không (quy tắc hiện tại: migration chỉ thêm).
6. **Hạn giữ `nhat_ky` và `lich_su`.** Hiện không hạn; hai bảng chứa giá trị trước / sau của dữ liệu cá nhân.
