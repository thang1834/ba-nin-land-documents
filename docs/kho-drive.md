# Kho dữ liệu chung trên Google Drive

Mọi địa bàn dùng chung một kho trên Google Drive (`<tinh>/<phuong>/` như `data/`), mọi bảng nằm trên Google Sheets; chế độ kho bật bằng `KHO_BACKEND=drive`, máy chưa đặt biến này vẫn làm việc trên `data/` như cũ (`KHO_BACKEND` mặc định `local`). Tài liệu này là phần kỹ thuật của chế độ kho: lệnh từng bước xem [cac-buoc.md](cac-buoc.md), giao diện xem [giao-dien.md](giao-dien.md), bảo mật và token xem [bao-mat-luu-tru.md](bao-mat-luu-tru.md), lỗi thường gặp xem [loi-thuong-gap.md](loi-thuong-gap.md); hướng dẫn cho người vận hành là [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 2c.

Mục lục

1. [Kế hoạch và tình trạng](#1-kế-hoạch-và-tình-trạng)
2. [Tài khoản kho, Google Cloud và đóng gói](#2-tài-khoản-kho-google-cloud-và-đóng-gói)
3. [Lệnh quản trị và lệnh của từng người](#3-lệnh-quản-trị-và-lệnh-của-từng-người)
4. [Nền kho (giai đoạn 1)](#4-nền-kho-giai-đoạn-1)
5. [Giai đoạn 2 — đồng bộ và chạy bước trên kho](#5-giai-đoạn-2--đồng-bộ-và-chạy-bước-trên-kho)
6. [Giai đoạn 3 — Google Sheets](#6-giai-đoạn-3--google-sheets)
7. [Giai đoạn 4 — nhiều máy cùng một phiên OCR](#7-giai-đoạn-4--nhiều-máy-cùng-một-phiên-ocr)
8. [Giai đoạn 5 — giao diện chế độ kho](#8-giai-đoạn-5--giao-diện-chế-độ-kho)
9. [Giai đoạn 6 — chuyển `data/` lên kho và kéo về](#9-giai-đoạn-6--chuyển-data-lên-kho-và-kéo-về)
10. [Chưa làm](#10-chưa-làm)

---

## 1. Kế hoạch và tình trạng

- **Kế hoạch duyệt 26/10/2026:**
  - mọi địa bàn chung một kho Drive (`<tinh>/<phuong>/` như `data/`);
  - **một Gmail kho sở hữu mọi file**;
  - mỗi người đăng nhập app bằng **Gmail của mình** (lịch sử Drive/Sheets ghi đúng người làm);
  - file người dùng tạo tự chuyển sở hữu về kho;
  - Google Sheets cho mọi bảng;
  - nhiều máy cùng một phiên;
  - máy xóa bản tạm sau khi đẩy và kiểm.
- **Đến nay:**
  - xong giai đoạn 1 (nền kho — mục 4) và 2 (Bước 0–3 chạy trên kho qua `chay_tren_kho.py` — mục 5);
  - giai đoạn 3 (Google Sheets — mục 6) xong: lớp bảng `kho/bang.py`, sổ theo dõi, bảng rà soát OCR, bảng máy sinh và bảng cập nhật thửa trên Google Sheet (Bước 1–5, trang Sổ theo dõi, Rà soát, Bản đồ);
  - giai đoạn 4 (nhiều máy cùng một phiên OCR — mục 7) xong phần mã — Bước 4 ba pha (`kho/dieu_phoi.py`), sắp xếp và `--ghi-de` ngay trên Drive, bảng `TRANG_THAI`, `tinh_trang` đọc từ kho;
  - giai đoạn 5 (giao diện chế độ kho — mục 8) xong phần thanh bên, chọn / tải lên từ kho, Tham gia OCR và bảng điều phối (29/10/2026 gỡ khỏi giao diện, chỉ còn dòng lệnh — giao diện OCR theo đơn vị, mục 8.4);
  - giai đoạn 6 (mục 9) xong công cụ chuyển `data/` hiện có lên kho và kéo về (`kho_chuyen_len.py`, `kho_keo_ve.py`) — còn thí điểm trên dữ liệu thật rồi chuyển hẳn (mục 10);
  - máy chưa đặt `KHO_BACKEND=drive` vẫn làm việc trên `data/` như cũ (`KHO_BACKEND` mặc định `local`); riêng máy cài từ gói kho Drive (`config.BAN_PHAT_HANH`, gói dựng `--che-do drive` — [dong-goi.md](dong-goi.md) mục 1) mặc định `drive`; gói chế độ máy (mặc định khi đóng gói từ 14/11/2026, `config.GOI_CHE_DO_MAY`) mặc định `local`; bản chỉ Rà soát OCR (`config.CHI_RA_SOAT`) luôn `local`, kể cả máy đặt `KHO_BACKEND=drive`.

## 2. Tài khoản kho, Google Cloud và đóng gói

- **Tài khoản kho và thư mục gốc:** tài khoản kho **quythaibacninh@gmail.com** (gói 5 TB) và thư mục gốc `GTDD` (ID `1_BnjsZgqEqFaxcL1nhOlCEXwyQ8cG4I9`) ghi sẵn trong `config.KHO_EMAIL_MAC_DINH` / `KHO_GOC_ID_MAC_DINH` — đi theo mã khi đóng gói, máy nào cũng có, không phải sửa `.secrets/khoa_api.env` từng máy (biến `GTDD_KHO_EMAIL` / `GTDD_KHO_GOC_ID` chỉ để đè khi chạy thử với kho khác).
- **Việc quản trị làm tay một lần trên tài khoản kho:**
  1. Google Cloud project → bật **Google Drive API** và **Google Sheets API**;
  2. màn hình đồng ý *External*, **Publish app → In production** (để *Testing* thì đăng nhập hết hạn sau 7 ngày — tình trạng thật xem mục 5.7);
  3. tạo OAuth client loại **Desktop app**;
  4. tải JSON về `.secrets/google_client.json` (một lần trên máy đóng gói; Google coi client của ứng dụng desktop không phải bí mật).
- **Đóng gói gửi máy khác:**
  - kèm `.secrets/google_client.json`;
  - KHÔNG kèm `.secrets/google_token_*.dpapi` (token gắn với máy và tài khoản Windows, chép sang máy khác không dùng được — mỗi người tự đăng nhập);
  - KHÔNG kèm `data/` (dữ liệu cá nhân). Xem thêm [bao-mat-luu-tru.md](bao-mat-luu-tru.md).
- **Thư mục đã tạo tay trên web:** thư mục tỉnh/xã đã tạo tay trên web với tên có dấu ("Bắc Ninh/Cẩm Lý") được `--tao bac_ninh/cam_ly` nhận nguyên chỗ, giữ tên hiển thị (so theo `config.chuan_hoa_ten`).

## 3. Lệnh quản trị và lệnh của từng người

Máy quản trị (tài khoản kho):

```bash
python -X utf8 scripts/kho_dang_nhap.py --kho                           # máy quản trị: đăng nhập tài khoản kho quythaibacninh@gmail.com
python -X utf8 scripts/kho_chia_se.py --tao "Bắc Ninh/Cẩm Lý" _he_thong templates chuan # tạo / nhận / đổi tên thư mục, gắn thuộc tính điểm vào
python -X utf8 scripts/kho_chia_se.py --them-nguoi ten@gmail.com bac_ninh/cam_ly         # trọn gói: sửa địa bàn + _he_thong, xem templates, chuan
python -X utf8 scripts/kho_chia_se.py --cap bac_ninh/cam_ly ten@gmail.com --vai reader   # cấp lẻ một thư mục; --thu <thư mục> <gmail>: bỏ quyền; --gui-thu: Google gửi thư báo cho người được chia sẻ (mặc định không gửi)
python -X utf8 scripts/kho_chia_se.py --liet-ke bac_ninh/cam_ly         # ai có quyền
python -X utf8 scripts/kho_nhan_so_huu.py --cai-lich                    # máy quản trị: việc nền mỗi 10 phút (nhận sở hữu, yêu cầu, dung lượng)
python -X utf8 scripts/kho_chuyen_len.py --dia-ban bac_ninh/viet_yen    # máy quản trị: chạy thử chuyển data/ lên kho; --xac-nhan mới tải lên
python -X utf8 scripts/kho_keo_ve.py --dia-ban bac_ninh/viet_yen        # kéo kho về data/ (lùi về chạy trên máy): chạy thử; --xac-nhan, --dich <thư mục>
```

Mỗi người, mỗi máy:

```bash
python -X utf8 scripts/kho_dang_nhap.py                                 # mỗi người, mỗi máy: đăng nhập Gmail CỦA MÌNH (mở trình duyệt)
python -X utf8 scripts/kho_dang_nhap.py --trang-thai                    # như mục [0] của Bước 0; --dang-xuat / --thu-hoi
```

Kiểm thử sống trên Google thật (cần cả token kho lẫn token thành viên trên cùng máy — mục 5.8 và 6.1):

```bash
python -X utf8 scripts/kho_thu_song.py                                  # kiểm thử sống (cần cả token kho lẫn token thành viên trên máy)
python -X utf8 scripts/kho_thu_sheets.py                                # độ trung thực Google Sheets F-01…F-12 + lớp bảng L-01…L-06 (--chi L-01 L-05, --so-dong-lon, --giu-lai)
```

Chi tiết từng lệnh: chia sẻ ở mục 4.2, việc nền ở mục 5.3, chuyển lên / kéo về ở mục 9. Từ 28/10/2026 các việc `--liet-ke` / `--them-nguoi` / `--thu`, chạy và cài / gỡ lịch việc nền, cài / gỡ lịch báo cáo ngày làm được trên trang **Quản trị** (nhóm Kho Drive) của giao diện ở máy quản trị (mục 8.9).

## 4. Nền kho (giai đoạn 1)

### 4.1 Đăng nhập (`kho/xac_thuc.py`)

- OAuth Desktop 127.0.0.1 + PKCE, phạm vi `drive` + `spreadsheets`.
- Client phải là loại **Desktop app** (JSON có khóa `installed`); file của client *Web application* (khóa `web`) bị từ chối kèm hướng dẫn — client web chỉ nhận đúng địa chỉ chuyển hướng đã đăng ký nên không đăng nhập qua 127.0.0.1 cổng ngẫu nhiên được (`xac_thuc.kiem_client`, Bước 0 cũng báo).
- Lần đầu Google hiện "chưa xác minh ứng dụng này" (app riêng của nhóm): *Nâng cao → Đi tới ứng dụng*.
- Token mã hóa DPAPI trong `.secrets/google_token_nguoi.dpapi` (người làm) / `google_token_kho.dpapi` (chỉ máy quản trị) — chỉ đúng máy và tài khoản Windows giải mã được, không qua biến môi trường/tham số/log (xem [bao-mat-luu-tru.md](bao-mat-luu-tru.md)).
- Đăng nhập tài khoản kho ở vai người (không `--kho`) bị từ chối; `--kho` mà chọn nhầm tài khoản thì không lưu token.

### 4.2 Chia sẻ theo địa bàn (`kho/chia_se.py`, `kho_chia_se.py`)

- Người trong nhóm chỉ được chia thư mục địa bàn và thư mục dùng chung, không thấy gốc lẫn thư mục tỉnh, nên các thư mục đó mang thuộc tính điểm vào `gv` (đường dẫn logic; địa bàn thêm `gl=dia_ban`) và được tìm thẳng bằng thuộc tính.
- Thư mục tạo tay trên web thiếu thuộc tính → chạy `--tao` lên nó (tên có dấu cấp tỉnh/xã được nhận theo `chuan_hoa_ten`).
- **Tên có dấu:** gõ `--tao "Bắc Ninh/Cẩm Lý"` thì đường dẫn trong app là bản không dấu `bac_ninh/cam_ly` (như `data/`), còn thư mục trên Drive mang đúng tên có dấu — chưa có thì tạo với tên đó, đã có tên khác (ví dụ `cam_ly`) thì đổi theo; gõ không dấu thì giữ tên đang có. Mọi lệnh của `kho_chia_se.py` nhận cả hai cách gõ (`kho.tach_ten_hien_thi`).
- `--them-nguoi` = sửa các địa bàn được giao và `_he_thong`, xem `templates` và `chuan` (`chia_se.them_nguoi`).
- Không chia cả gốc, không có chia sẻ công khai, thư mục đã chia tắt quyền chia sẻ lại (`writersCanShare=false`).

### 4.3 Lớp `Kho` (`kho/kho.py`)

- Đọc/ghi/liệt kê/di chuyển/sao chép/bỏ vào thùng rác theo đường dẫn logic như dưới `data/` (`Kho.tai_len(nguon, p, kieu=SHEET)` → Drive chuyển xlsx thành Google Sheet tên không đuôi `.xlsx`, tải về thì xuất lại xlsx).
- Mỗi file mang thuộc tính:
  - `gp` = 32 hex sha256 của **tên** logic (không phải cả đường dẫn, nên di chuyển cả thư mục — `_cu_<ts>/` — không phải sửa file con);
  - `gn` tên logic, `gd` mã phiên, `gm/gj/gt` máy/job/giờ ghi;
  - file tải thẳng trên web (không thuộc tính) nhận theo tên — hỏi Drive cả tên dạng NFC và NFD (tên đặt bằng dấu tổ hợp trên máy người tải vẫn nhận ra, không bị tải lại thành bản trùng), tên logic trả về luôn NFC (`Kho._ten_logic`); tên khóa thuê băm sau NFC (`khoa._gl`).
- Trùng tên (máy khác tạo đua, hay dời vào đúng lúc người khác tải lên web) → bản tạo sớm nhất thắng, bản thừa ghi `Kho.trung`, không tự xóa — thư mục trùng tên thì file trong bản tạo sau bị bỏ qua; Bước 0 mục [3] trong bộ chạy báo ⚠ các bản trùng trong cây hồ sơ quét (`kho/kiem_tra.ban_trung`, từ 29/10/2026); tạo thư mục bằng ID dựng sẵn, chờ chỉ mục rồi kiểm lại (chỉ mục chưa kịp có thư mục của mình thì vẫn tính nó — như khóa thuê; rà soát 29/10: trước đó hai máy có thể cùng bỏ hai thư mục vào thùng rác rồi ghi tiếp vào đó), thua thì bỏ thư mục rỗng của mình.
- ID thư mục đã nhớ (`Kho._thu_muc`) chỉ tin `NHO_THU_MUC` = 10 s: quá hạn thì kiểm lại cha / thùng rác bằng một `files.get` mỗi cấp (gốc và điểm vào không kiểm), sai thì quên thư mục đó cùng mọi thứ bên dưới rồi dò lại — máy khác dời cây (`--ghi-de` dời `ho_so/` vào `_cu_<giờ>/`, rồi tiếp nhận lại cùng đường dẫn) thì kết nối sống lâu (giao diện, trang Rà soát, `--tham-gia`) không đọc / ghi vào cây đã dời. `Kho.quen_thu_muc(p)` bắt kiểm lại ngay (không quên ID: dò lại bằng tìm kiếm có thể chưa thấy thư mục vừa tạo) — `dieu_phoi` gọi sau mỗi vòng nhận việc và đầu tổng hợp.
- Bộ nhớ ID (`kho.SoNho`: thư mục, lúc kiểm lại, ID file đã gặp) **dùng chung cho mọi Kho mở bằng `mo_kho` cùng gốc kho + Gmail trong một tiến trình** (từ 29/10/2026 — mục 5.9): bốn kết nối của giao diện, các luồng Bước 4 `--workers`; kiểm lại sau 10 s và `quen_thu_muc` vẫn như trên (một kết nối quên thì cả tiến trình quên). Kho dựng thẳng (test nhiều "máy" trong một tiến trình) có bộ riêng.
- `neu_phien_ban` chặn ghi đè khi Drive đã đổi (kiểm-rồi-làm, không nguyên tử — khóa thuê ở giai đoạn 2, mục 5.1).
- File nhị phân kiểm sha256 ngay khi Drive nhận.

### 4.4 Chuyển sở hữu (`kho/so_huu.py`)

- Trong My Drive của Gmail cá nhân, file người được chia sẻ **tạo** thuộc người đó và trừ dung lượng của họ.
- `de_nghi_chuyen` (app người tạo, sau mỗi lần đẩy — nối ở giai đoạn 2) đặt kho làm chủ đề nghị (`pendingOwner`), `kho_nhan_so_huu.py` (token kho) nhận; file chưa ai đề nghị được liệt kê (`--chi-xem`), kho không tự lấy được.
- Sau khi nhận, người làm vẫn sửa được nội dung nhưng chỉ kho bỏ được vào thùng rác.

### 4.5 Dung lượng (`kho/dung_luong.py`)

- Kho cảnh báo ≥ 80 %, chặn ≥ 95 %; Gmail từng người nên còn ≥ 2 GB (file chờ kho nhận).
- **Chặn thật** (quyết định người dùng 29/10/2026): bộ chạy đọc bản ghi dung lượng kho ngay trước khi đẩy (`chay_tren_kho._kiem_dung_luong`, tính cả phần sắp đẩy); ≥ 95 % → không đẩy, vùng tạm giữ lại, quản trị dọn `_cu_*` / thùng rác (hoặc nâng gói) rồi bấm *⬆ Đẩy tiếp lên kho*; chưa có bản ghi, bản ghi cũ hơn 1 giờ, bản ghi không đọc được (`dung_luong.BanGhiHong`) hoặc không có gì để đẩy thì không chặn. Giao diện: thanh bên báo đỏ *Kho gần đầy*; nút Chạy vẫn bấm được, bộ chạy báo khi tới bước đẩy (dòng ❌ của khung *Sẵn sàng?* — `commands.dong_dung_luong_kho` — bỏ cùng khung 03/11/2026).
- **Chặn cả nút tải lên và Bước 4 `--tham-gia`** (người dùng chốt 29/10/2026, rà soát T3-106b) — cùng điều kiện và cùng câu `… — KHÔNG đẩy (kho từ 95%)` (`dung_luong.chan_day`, tính cả phần sắp tải / đẩy):
  - nút tải file từ trình duyệt lên kho (`kho_ui.tai_len_excel` / `tai_len_ho_so` / `tai_len_dgn` — Excel TDP, hồ sơ quét, `.dgn` ở mục Bộ bản đồ của trang Quản trị): báo đỏ `Không tải lên kho được: Kho gần đầy … KHÔNG đẩy (kho từ 95%); chưa tải file nào lên — quản trị dọn xong thì tải lại`, không tải file nào, mục Bộ bản đồ không đọc;
  - Bước 4 `--tham-gia` tự đẩy từng hồ sơ (bộ chạy không đẩy gì cho chế độ này nên không chặn hộ): `dieu_phoi.vong_nhan_viec` kiểm trước khi nhận mỗi hồ sơ mới, kho ≥ 95 % thì dừng với `✗ Kho gần đầy … KHÔNG đẩy (kho từ 95%); máy này dừng, không nhận hồ sơ mới — hồ sơ đã xong vẫn ở trên kho…` (mã thoát 1); hồ sơ đang OCR dở ở luồng khác (`--workers` > 1) làm nốt và đẩy (vài MB), kho dọn xong thì chạy lại Bước 4 Tham gia;
  - chưa chặn: bảng Google Sheet ghi thẳng (sổ theo dõi, bảng rà soát, `TRANG_THAI` — vài KB mỗi lần).
- Người trong nhóm không đọc được dung lượng tài khoản kho nên `kho_nhan_so_huu.py` ghi `_he_thong/dung_luong.json`; bản ghi cũ hơn 1 giờ → Bước 0 báo việc nền có thể đã dừng.

### 4.6 Bước 0 mục `[0]` (`kho/kiem_tra.py`)

- Chỉ chạy khi `KHO_BACKEND=drive` hoặc máy đã đăng nhập (Bước 0 nói chung: [cac-buoc.md](cac-buoc.md) mục 1).
- Kiểm: client OAuth, Gmail kho đã cấu hình, đăng nhập đúng Gmail (✗ nếu là tài khoản kho), dung lượng của mình và của kho, được chia sẻ địa bàn nào / địa bàn đang chọn sửa được không, đồng hồ lệch giờ Drive ≤ 30 s, file của mình chờ kho nhận (⚠ quá 24 giờ), thư mục địa bàn chia sẻ công khai (✗), vùng tạm không dấu và ổ còn ≥ 10 GB.
- Ở chế độ `drive` chưa đăng nhập / lỗi kết nối là ✗ chặn; ở `local` chỉ ⚠.

## 5. Giai đoạn 2 — đồng bộ và chạy bước trên kho

### 5.1 Phần nền đồng bộ

Phần nền này chưa nối vào bước nào; bộ chạy `chay_tren_kho.py` (mục 5.2) làm tiếp.

- `kho/vung_tam.py` — vùng tạm:
  - mỗi lần chạy bước một thư mục tạm ASCII `<GTDD_KHO_TAM hoặc C:\GTDD_TAM>\<máy>\<yyyymmdd_hhmmss>_b<bước>_<hex>\` gồm `data\…` (cây giống `data/`) và `_kho\trang_thai.json` + `nhat_ky.jsonl` ghi từng pha (`moi → keo → keo_xong → chay → day → kiem → kiem_xong`);
  - chỉ người dùng Windows hiện tại đọc được (`icacls`); `icacls` lỗi (ổ USB / exFAT / FAT32 không có quyền NTFS, tài khoản không được đổi quyền) thì bước vẫn chạy, log bộ chạy in `[kho] ⚠ Không siết được quyền vùng tạm …` và nhật ký vùng tạm ghi `icacls_loi` (trước 29/10/2026 lặng im — rà soát T4-205);
  - **chỉ xóa khi pha `kiem_xong`**; `con_sot()` liệt kê vùng tạm dở dang để đẩy tiếp;
  - `trang_thai.json` ghi PID bộ chạy (`pid_bo_chay`, lúc tạo) và script (`pid_script`); `dang_song()` — một trong hai còn là tiến trình python (Windows: `OpenProcess`, PID cấp lại cho chương trình khác coi như chết) và ra đời trước lần ghi `trang_thai.json` cuối (`GetProcessTimes`: sau mất điện Windows cấp lại PID cũ cho một python khác — máy chủ giao diện, chính bộ chạy `--tiep-tuc` — thì không coi là job còn chạy; rà soát RV-3, 29/10/2026) — cho biết lần chạy còn sống ở tiến trình khác trên máy (chạy ở dòng lệnh, ngoài giao diện): `--tiep-tuc` và `giai_phong_cua_may` không đụng. `con_sot()` vẫn trả cả lần chạy sống (mục Bộ bản đồ của trang Quản trị cần để ⏹ Dừng riêng script, `giai_phong_cua_may` để giữ khóa của nó); thanh bên đếm "lần chạy chưa đẩy xong" thì bỏ lần chạy sống (`kho_ui.tom_tat`, rà soát T4-210).
- `kho/khoa.py` — khóa thuê:
  - file 0 byte trong `_he_thong/khoa/` (thuộc tính `gl` băm tên, `gx` hạn theo giờ Drive, máy, email);
  - tạo rồi chờ chỉ mục 2 s rồi liệt kê, bản tạo sớm nhất thắng (vẫn tính khóa của mình khi chỉ mục chưa kịp có); hạn 10 phút;
  - `GiuKhoa` gia hạn mỗi 60 s ở luồng nền và báo ai đang giữ khi bận; gia hạn hỏng vì bất cứ lỗi nào (cả lỗi không phải `KhoLoi`, ví dụ đứt mạng giữa lúc nhận phản hồi) → `mat = True` + `loi` (luồng nền không chết im), bộ chạy từ chối đẩy kèm lý do đó; `con_giu` làm rào chắn trước mỗi lô ghi; `don_khoa_cua_minh` / `giai_phong_cua_may` dọn khóa của chính máy — `giai_phong_cua_may` giữ lại khóa của lần chạy còn sống trên máy (`gj` = job có `dang_song()`), `cua_viec=` chỉ bỏ khóa của một job (Đẩy tiếp sau khi Dừng).
- `kho/su_kien.py` — nhật ký chung `_he_thong/su_kien/<ngày>/<máy>_<job>.jsonl` (mỗi job một file, một người ghi), `doc_su_kien(kho, từ, đến)`.
- `kho/dong_bo.py` — đồng bộ:
  - `keo` tải file/thư mục về vùng tạm (Sheet → xlsx), ghi bản gốc ID/phiên bản/sha256, chạy lại không tải trùng; tải theo ID + sha256 của chính lượt liệt kê (từ 29/10/2026, không đọc lại từng file) — file bị thay nội dung giữa lúc liệt kê và lúc tải (máy khác tải lại tờ `.dgn` ở mục Bộ bản đồ…) thì lệch sha256 → đọc lại theo đường dẫn một lần (một `files.get`, như trước 29/10/2026) rồi tải bản hiện tại, bản gốc ghi đúng phiên bản + sha256 của bản đã tải (không nhận nội dung mới với phiên bản cũ); vẫn lệch (hỏng trên đường) → `Tải về … lệch sha256 so với Drive — đã bỏ bản tải, thử lại` (rà soát RV-2);
  - `thay_doi`/`day` đẩy theo quy tắc ba bên: sửa mà kho chưa đổi → ghi đè có kiểm phiên bản (file nhị phân khác phiên bản nhưng cùng sha256 với lúc kéo — Drive tự tăng version vài giây sau khi tạo — vẫn là chưa đổi); kho đã đổi → bản `<tên>.xung_dot_<máy>_<giờ>`, không đè; mới mà kho đã có cùng nội dung → nhận luôn; mất trên máy → thùng rác nếu là chủ, không thì ghi `can_kho_bo`;
  - R (bản trên kho bây giờ) lấy từ **một lượt liệt kê** các thư mục trên đường tới mọi file cần đẩy (`Kho.anh_chup`, đang giữ khóa của bước) thay cho dò từng file: file mới không dò (trước 29/10/2026 dò hai lần, 4–6 truy vấn mỗi file); file đã có vẫn đọc lại theo ID ngay trước khi quyết (rào phiên bản ba bên) và `Kho.tai_len(cu=…)` nhận đúng bản đó; thư mục cha vắng trong lượt liệt kê được tạo-đua **trước** khi quyết file đầu tiên trong đó (`Kho.thong_tin(tao_cha=True)`): thua (máy khác vừa tạo, chỉ mục chưa kịp có) thì file vẫn dò trong thư mục thắng, trùng tên khác nội dung thành bản xung đột (rà soát RV-3 — trước đó file đầu tiên bị quyết "chưa có" rồi tạo thêm một file cùng tên); tên logic `.xlsx` vắng trong lượt liệt kê vẫn dò theo tên (Google Sheet tạo tay trên web không có thuộc tính `gn`) — mục 5.9;
  - bỏ qua `~$*`, `.part`, `.tmp`; chạy lại không đẩy trùng; bảng kéo về từ Sheet đẩy lại thành Sheet;
  - `kiem` → `kiem_xong`: file nhị phân mà Drive đã trả sha256 khớp ngay lúc tải lên **trong lượt đẩy vừa chạy** (kết quả đẩy có `da_kiem`; lệch thì `Kho.tai_len` ném lỗi, lượt đẩy dừng, vùng tạm giữ) không đọc lại; vẫn đọc lại Google Sheet, bản `_xem`, file Drive không trả sha256 và **mọi file đẩy ở lần chạy trước** — `day` bỏ cờ `da_kiem` cũ ngay đầu lượt, nên ⬆ Đẩy tiếp sau khi bị ngắt (có khi cách vài ngày) đọc lại phần đã đẩy, ai đã bỏ vào thùng rác thì báo lỗi, giữ vùng tạm (rà soát RV-1; trước 29/10/2026: một `files.get` mỗi file đã đẩy). File bị bỏ vào thùng rác / sửa trên web giữa lúc đẩy file đó và lúc kiểm **cùng lượt** (vài giây, tới vài phút với lượt đẩy dài như B4 tat-ca) không còn bị bắt ở đây — lần chạy sau quy tắc ba bên thấy kho đã đổi;
  - `de_nghi_so_huu` đề nghị kho nhận mọi thứ job đã tạo (thuộc tính `gj` = job).
- Test: `tests/test_kho_dong_bo.py`.

### 5.2 Bộ chạy `chay_tren_kho.py`

`scripts/chay_tren_kho.py`, `kho/ke_hoach.py` — bộ chạy làm trọn một lượt:

1. giữ khóa;
2. kéo đầu vào về vùng tạm;
3. chạy script bước **không đổi** với `GTDD_DATA_ROOT` trỏ vào vùng tạm (`config.DATA_ROOT`, mẫu Word/bảng tra vẫn lấy từ mã nguồn — `config.MAU_ROOT`; bộ chuẩn `data/chuan/` là dữ liệu nên theo `DATA_ROOT`);
4. đẩy kết quả;
5. kiểm sha256;
6. ghi nhật ký sự kiện;
7. đề nghị chuyển sở hữu (cả file job tạo lẫn file người làm còn giữ từ lần trước bị ngắt, `so_huu.de_nghi_cua_toi`). Quyền lấy kèm lượt liệt kê (`files_list` trường `permissions`, `so_huu.TRUONG_DS_QUYEN`) nên file đã được đề nghị bỏ qua không gọi Drive thêm, chỉ file chưa đề nghị mới đọc / đặt quyền — trước 29/10/2026 hỏi lại từng file mình còn giữ (2 lời gọi / file; 125 file chưa được kho nhận ≈ 7 phút mỗi lần chạy, trang Bản đồ đứng ở "Kiểm trên kho: khớp"), giờ một lượt liệt kê vài giây;
8. xóa vùng tạm;
9. trả khóa.

- Đối số `kho:<đường dẫn trong địa bàn>` được kéo về và thay bằng đường dẫn trong vùng tạm (Sheet về thành `.xlsx`).
- **Kế hoạch từng bước** (lệnh từng bước nói chung: [cac-buoc.md](cac-buoc.md)):
  - Bước 0 chỉ đọc;
  - Bước 1 khóa `<địa bàn>:phien_<mã>_excel`, đẩy `dot/<mã>/phan_loai/`; có `--roi-buoc-2` (trang Chạy bước Excel luôn thêm, 16/11/2026) thì khóa thêm `<địa bàn>:theo_doi` — Bước 2 chạy trong cùng lượt, ghi thẳng sổ Google Sheet như khi chạy riêng;
  - Bước 2 khóa `<địa bàn>:theo_doi`, không kéo / đẩy gì ngoài đầu vào (sổ là Google Sheet, script ghi thẳng — xem mục 6.3);
  - Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026 — bộ chạy không còn kế hoạch cho nó (`--buoc 3` báo *Bước 3 không chạy được trên kho Drive*); `bieu_mau/` của phiên cũ trên kho để nguyên;
  - đầu ra cũ chỉ ghi bản gốc không tải (`dong_bo.ghi_goc`) nên chạy lại thì **ghi đè đúng file cũ** thay vì sinh bản xung đột;
  - Bước 4–5 ở mục 6.4 (một máy) và mục 7 (nhiều máy cùng phiên).
- **Lỗi và dừng sớm:**
  - script lỗi giữa chừng vẫn đẩy phần đã ghi, mã thoát là mã của script;
  - khóa đang bị giữ / thiếu đầu vào → dừng sớm, xóa vùng tạm;
  - mất khóa / đẩy hoặc kiểm lỗi → **giữ vùng tạm** (pha `loi`) để chạy lại.
- **Chế độ `KHO_BACKEND=drive`:**
  - script bước chạy thẳng (không có `GTDD_DATA_ROOT`) bị chặn (`config.chan_chay_thang_tren_kho`);
  - giao diện bọc lệnh qua bộ chạy (`commands.build_argv`: đường dẫn trong thư mục địa bàn → `kho:…`; `tien_trinh.mo_goi_kho` nhận đúng bước bên trong) — ô chọn file trên giao diện liệt kê thẳng từ kho (giai đoạn 5, mục 8).
- **Đã chạy thật 26/10/2026** (thành viên bexuandethuong001, địa bàn thử "Thử Nghiệm/Kho Sống" = `thu_nghiem/kho_song`, Excel TDP giả):
  - lần đầu tạo `PHAN_LOAI_DAT.xlsx` + `phan_loai.json` trên kho, kiểm khớp, xóa vùng tạm;
  - chạy lại → "2 cập nhật" đúng file cũ;
  - máy quản trị nhận sở hữu xong, không còn file nào ngoài kho.
- Ví dụ:

  ```bash
  python -X utf8 scripts/chay_tren_kho.py --buoc 1 --dot <mã phiên> -- 1_process_land_data.py --moi "kho:dau_vao/excel/<file TDP>.xlsx" --dot <mã phiên> --tdp "<tổ>"
  ```

  Thêm `--dia-ban <tinh>/<phuong>` nếu khác địa bàn đang chọn, `--giu-vung-tam` để xem lại kết quả trên máy.
- Test: `tests/test_chay_tren_kho.py` (có chạy thật `1_process_land_data.py` trong vùng tạm với Drive giả).

### 5.3 Việc nền, yêu cầu, chạy tiếp

- `kho_nhan_so_huu.py` mỗi lượt:
  - nhận sở hữu file người làm đã đề nghị;
  - siết vùng khóa dòng tiêu đề của Google Sheet về chỉ tài khoản kho (giai đoạn 3, mục 6.3);
  - làm các **yêu cầu** (`kho/yeu_cau.py`: `_he_thong/yeu_cau/<giờ>_<máy>_<hex>.json`): loại `thung_rac` — bỏ đầu ra cũ thuộc người khác mà lần chạy mới không sinh lại (chỉ chủ sở hữu làm được); loại `dia_ban` (29/10/2026, thành viên xin địa bàn mới) việc nền **không tự làm**, chỉ in ⚠ "chờ quản trị" — quản trị làm ở trang Quản trị (nhóm Kho Drive) (mục 8.9), `yeu_cau.ket_thuc` ghi kết quả rồi chuyển sang `da_xu_ly/`:
    - máy quản trị chỉ làm khi đường dẫn khớp ID, nằm trong `dot/`, `theo_doi/`, `ban_do/` của một địa bàn và người gửi có quyền sửa địa bàn đó;
    - người gửi xác thực bằng chủ sở hữu và người sửa cuối của file yêu cầu trên Drive, không tin tên khai trong file (rà soát bảo mật 26/10), nên file yêu cầu mang `gk=yeu_cau` — đặt ngay trong lời gọi tạo file, không qua `gk=nhi_phan` — và không bao giờ được chuyển sở hữu về kho;
    - xong chuyển yêu cầu sang `da_xu_ly/` kèm kết quả;
    - hai lượt chồng nhau (lịch 10 phút + ▶ Chạy ngay / dòng lệnh): mỗi yêu cầu đọc lại ngay trước khi làm — lượt kia đã làm và dời thì bỏ qua; ghi kết quả có kiểm phiên bản (không tạo lại file ở `yeu_cau/`; lượt khác vừa ghi → `bo_qua`, để lượt sau); lỗi Drive ở một yêu cầu chỉ báo ✗ `loi: …` (mã thoát 1), lượt vẫn làm yêu cầu sau và các bước sau, kể cả ghi `dung_luong.json`; lượt trước đã ghi kết quả mà chưa dời được thì lượt sau chỉ dời (rà soát 29/10);
  - dọn khóa của kho hết hạn quá 1 ngày, báo khóa cũ của người khác, ghi `dung_luong.json`.
- Chỉ xét file app tạo (thuộc tính `gk`) — file người ngoài chia sẻ cho tài khoản kho không thuộc cây GTDD (gặp thật 26/10).
- **Chạy định kỳ:** `kho_nhan_so_huu.py --cai-lich [--phut 10]` đăng ký Task Scheduler "GTDD kho nhan so huu" (pythonw, tài khoản Windows đang đăng nhập, chỉ khi đăng nhập) chạy `--lich` — ghi `data/_he_thong/kho_nhan_so_huu/<ngày>.log`; `--go-lich` để gỡ; `--chi-xem` liệt kê file chưa thuộc kho và yêu cầu đang chờ. Đã đặt trên máy quản trị THANGDZ ngày 26/10/2026, 10 phút một lượt.
- Trang **Quản trị** (nhóm Kho Drive) (mục 8.9) chạy ngay một lượt, cài / gỡ lịch và đọc log `--lich` từ giao diện ở máy quản trị.
- **Bộ chạy:**
  - đầu mỗi lần dọn khóa hết hạn của chính máy;
  - mất mạng / mất khóa / kiểm lệch / kho ≥ 95 % thì giữ vùng tạm và in lệnh chạy tiếp — `chay_tren_kho.py --danh-sach` liệt kê vùng tạm dở dang, `--tiep-tuc [JOB]` đẩy tiếp (chưa chạy gì → xóa; đang chạy dở → giữ lại khóa, đẩy phần đã ghi với mã thoát 1, kiểm, đề nghị chuyển sở hữu, xóa);
  - `--tiep-tuc` bỏ qua lần chạy còn sống ở tiến trình khác trên máy (`VungTam.dang_song()` — ví dụ Bước 4 `--tham-gia` ở dòng lệnh): "⚠ <job> đang chạy ở tiến trình khác trên máy này (PID …) — không đẩy tiếp; chờ nó xong", không xóa vùng tạm, không ghi trạng thái của nó; khóa còn hạn của chính job đã chết (bấm Dừng: `GiuKhoa.__exit__` không kịp trả) được bỏ trước khi giữ lại khóa (`giai_phong_cua_may(cua_viec=job)`);
  - script bước nhận `KHO_BACKEND` = chế độ kho của máy (`chay_script`): máy đặt chế độ bằng `data/cau_hinh.json["kho"]` thì `cau_hinh.json` của vùng tạm không có khóa đó (trước 29/10 Bước 0 trong bộ chạy hạ lỗi kho xuống ⚠ và báo "Không có lỗi chặn").

### 5.4 Bước 2–3 trên kho, chạy thật 26/10/2026

Địa bàn thử `thu_nghiem/kho_song`, dữ liệu giả, thành viên bexuandethuong001:

- Bước 2 tạo `theo_doi/THEO_DOI_GCN.xlsx` trên kho; điền cột vàng một thửa (giả lập người làm, qua `tracker_io.apply_changes`) rồi đẩy lại;
- Bước 3 kéo sổ về, sinh 1 đơn Word đất ở + `LY_DO_CHUA_TAO_<phiên>.xlsx`, đẩy lên;
- chạy lại Bước 2 giữ đủ phần đã điền ("1 cập nhật, 1 tạo" — bản sao lưu `theo_doi/sao_luu/`).
- Lúc đó sổ theo dõi là file `.xlsx` trên kho; từ giai đoạn 3 là Google Sheet (lần chạy Bước 2 đầu tiên tự chuyển — mục 6.3).

### 5.5 Gọi Drive (`kho/drive_rest.py`)

- REST v3 trên `AuthorizedSession`; thử lại 429/5xx/403 giới hạn tốc độ ≤ 8 lần, chờ ≤ 64 s theo `Retry-After`; lỗi mạng cũng thử lại, trừ lời gọi không lũy đẳng (`_goi(thu_lai_mang=False)` — Sheets `values.append`: máy chủ có thể đã chèn dòng rồi khách mới hết giờ đọc) ném `KhoMatKetNoi` ngay để lớp bảng kiểm trên Sheet.
- File ≤ 5 MB tải một lần, lớn hơn tải nối tiếp khối 8 MiB, đứt mạng thì hỏi Drive đã nhận tới đâu, phiên hết hạn thì làm lại.
- Tải về qua `.part` xin tiếp bằng `Range`, lệch sha256 thì bỏ; tải nội dung xin bản không nén (`Accept-Encoding: identity`) để `Range` tính đúng byte của file. `.part` sót từ lần trước chỉ được nối tiếp khi file trên Drive vẫn là bản đó: lúc bắt đầu tải `tai_ve` hỏi `files.get` lấy `version` + `md5Checksum` ghi cạnh `.part` (`<tên>.part.json`, xóa khi tải xong); lần sau khác dấu hay thiếu dấu → bỏ `.part`, tải từ đầu — không ra file lai hai bản (rà soát 11/11/2026; mỗi lần tải về thêm một lời gọi `files.get`).
- **Nén gzip** (29/10/2026): phiên HTTP (`xac_thuc.phien_tu_creds`) gửi `Accept-Encoding: gzip` và User-Agent `GTDD-kho (gzip)` — Google chỉ nén khi có cả hai (https://developers.google.com/workspace/drive/api/guides/performance); `requests` tự giải nén. **Đo trên Drive thật 30/10/2026: không giảm thêm byte nào** — phản hồi đã nén cả trước Đợt A (`requests` mặc định gửi `Accept-Encoding: gzip, deflate`; danh sách 50 file ≈ 7,9 KB trên dây, 48 KB sau giải nén); header tường minh giữ lại cho chắc, vô hại.
- **`fields` gọn cho lời gọi nội bộ** (29/10/2026): dò thư mục trung gian / điểm vào / tạo-đua thư mục chỉ lấy `id,name,mimeType,createdTime,properties` (`kho.TRUONG_DO`), kiểm lại thư mục đã nhớ `id,parents,trashed` (`kho.TRUONG_KIEM`), liệt kê file khóa `id,name,createdTime,properties` (`khoa.TRUONG_KHOA`); chỗ dựng `TepKho` (phiên bản, sha256, `modifiedTime`, chủ, quyền sửa) vẫn đủ `TRUONG_FILE`.
- **Không có lệnh xóa vĩnh viễn** (DELETE chỉ cho bỏ quyền chia sẻ), chỉ `vao_thung_rac`.
- **Hạn mức Google Sheets** (rà soát T7-201, 29/10/2026): 60 lượt đọc và 60 lượt ghi mỗi phút **mỗi người**, 300 / phút cho **cả dự án** — cả nhóm dùng chung một OAuth client nên là một dự án. Vượt thì Google trả 429; bộ thử lại chờ tới khoảng một phút mỗi lời gọi, hết 8 lần mà lần cuối vẫn 429 thì `KhoMatKetNoi` "Google Sheets quá hạn mức (429 — vượt số lượt đọc/ghi mỗi phút: 60/người, 300 cả nhóm) sau 8 lần thử — chờ khoảng một phút rồi sửa lại ô (hoặc chạy lại)…"; lời gọi Drive báo "Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau 8 lần thử — chờ khoảng một phút rồi chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra (…)" — Drive tính theo đơn vị hạn mức mỗi phút (325 000/người/dự án; `files.list` 100, `files.get` 5…), trước 29/10/2026 câu Drive ghi nhầm hạn mức 60/người của Sheets; hết lần thử vì 5xx / mất mạng vẫn là "Drive không phản hồi sau 8 lần thử (…)". Chi phí đo trên Sheets giả (`tests/test_rs_ban_do.py::TestC5bTuLuuBanDo`): trang Bản đồ tự lưu một ô cập nhật thửa = 2 đọc + 2 ghi Sheets (`upsert_theo_khoa`: đọc bảng, ghi ô, đọc lại cột khóa, ghi `_NHAT_KY`) + 2 lượt hỏi Drive — trước 29/10/2026 thêm 1 đọc vì trang đọc lại cả bảng sau mỗi ô; một thửa đủ 5 ô = 10 đọc, nên một người nhập nhanh (6 thửa/phút) đã chạm 60 đọc/phút. **Giữ 2 đọc + 2 ghi mỗi ô** (người dùng chốt 29/10/2026 — an toàn hơn tiết kiệm): không gộp ghi ô + `_NHAT_KY` một `batchUpdate`, không bỏ `_kiem_lai` (đọc lại cột khóa: dòng bị dời vì người khác chèn / xóa / sắp xếp thì ghi lại đúng dòng); test khóa đúng chi phí này.

### 5.6 Drive giả (`kho/kho_gia.py`)

- Cùng tên hàm với `drive_rest`; mô phỏng: tên trùng, version tăng, chủ sở hữu = người tạo và chịu dung lượng, quyền thừa kế từ thư mục cha, chỉ chủ bỏ được vào thùng rác (bỏ thư mục: file con cùng chủ theo vào, file người khác bị tách ra — giả định), chuyển sở hữu hai bước, Sheet chỉ xuất được.
- Sheet mang ID dựng sẵn → 403 `generatedIdNotSupported`; `tre_chi_muc` giả lập file mới chưa tìm thấy ngay.
- Trả đúng các trường xin trong `fields` như Drive thật (từ 29/10/2026; không truyền `fields` thì đủ trường) — code đọc trường không xin thì test lộ ra.
- Test: `tests/test_kho_nen.py` (phiên HTTP giả), `tests/test_kho.py` (Drive giả, Bước 0 `[0]`); `conftest.py` cho mọi test chạy chế độ `local`, không thấy token thật.

### 5.7 Đã kiểm trên Drive thật; chế độ Testing của OAuth

- **Đã kiểm trên Drive thật** (26/10/2026, máy THANGDZ, kho quythaibacninh@gmail.com + thành viên bexuandethuong001@gmail.com, `kho_thu_song.py` lần 20261026_153554):
  - K01–K13 đạt (tải nối tiếp 12 MB ~1–2 MB/s, xlsx → Google Sheet → xlsx giữ tab, CCCD dạng chữ, ngày, số; thành viên không bỏ được file của kho vào thùng rác; truy vấn `not 'me' in owners` chạy được).
  - **F-14**: chuyển sở hữu thành viên → kho chạy với file, thư mục và Google Sheet (đề nghị bằng sửa quyền writer có sẵn của kho, kho nhận xong; sau đó thành viên vẫn sửa nội dung nhưng không bỏ vào thùng rác được).
  - **F-13**: thành viên di chuyển được file và thư mục của kho (`MayChuGia.editor_di_chuyen = True` khớp Drive thật).
  - Hai điều phát hiện khi chạy và đã sửa:
    - Google Sheet không nhận ID dựng sẵn (`Kho.tai_len`/`tao_sheet` không gửi ID cho Sheet; `drive_rest` không còn báo nhầm 403 này là thiếu quyền);
    - tìm kiếm của Drive chậm vài giây sau khi tạo (Sheet vừa chuyển đổi chưa tìm thấy) → `Kho` nhớ ID đã gặp/vừa ghi và đọc lại bằng `files.get`, chỉ tìm khi chưa biết hoặc file đã vào thùng rác/bị chuyển.
- **Chế độ Testing (người dùng chốt 26/10/2026):**
  - nút *Publish app* bị khóa dù trang Branding đã đủ ô bắt buộc (lỗi nhiều người gặp, Google chưa trả lời) nên tạm ở *Testing*: chỉ Gmail có trong **Test users** đăng nhập được (tối đa 100) và token hết hạn sau **7 ngày**;
  - thêm một người làm: (1) quản trị thêm Gmail của họ vào *Google Auth Platform → Audience → Test users*; (2) `kho_chia_se.py --them-nguoi <gmail> "<Tỉnh>/<Xã>"` (lệnh in lời nhắc bước 1); (3) người đó chạy `kho_dang_nhap.py` trên máy mình;
  - token hết hạn → lệnh nào cũng báo "Token Google hết hiệu lực… đăng nhập lại": chạy lại `kho_dang_nhap.py` (máy quản trị thêm `--kho`) — các lỗi khác xem [loi-thuong-gap.md](loi-thuong-gap.md);
  - muốn bỏ việc đăng nhập lại hằng tuần thì thử publish: thêm trang chủ + chính sách riêng tư (ví dụ GitHub Pages) vào Branding và Authorized domains — chưa chắc mở được nút.

### 5.8 Kiểm thử sống (`kho_thu_song.py`)

Bước R4 của kế hoạch kiểm lại:

- Chạy trên Google thật bằng **cả token kho lẫn token thành viên trên cùng máy**, chỉ dữ liệu giả, trong `_thu_nghiem/<lần chạy>/` (thư mục dùng chung cấp 1 như `_he_thong`, tự tạo và chia sẻ cho Gmail thành viên).
- Mục K01–K14: hai tài khoản khác nhau, thành viên tìm thấy thư mục qua điểm vào, lệch giờ, tải lên/về nhỏ và nối tiếp (mặc định 12 MB, `--co-lon-mb`), ghi lại giữ ID và chặn ghi đè, xlsx → Google Sheet → xlsx (CCCD dạng chữ, ngày, số), hai tài khoản tạo cùng thư mục, di chuyển/đổi tên, thùng rác chỉ chủ, sao chép, truy vấn `not 'me' in owners`, dung lượng.
- **F-14** chuyển sở hữu thành viên → kho với file, thư mục, Sheet (ghi quyền của kho trước/sau đề nghị) và **F-13** thành viên di chuyển file/thư mục của kho — hai mục này chỉ ghi nhận (•), kết quả nào thiết kế cũng có phương án.
- Xong bỏ dữ liệu thử vào thùng rác theo thuộc tính `gj` = lần chạy (`--giu-lai` để xem trên web).
- Kết quả `data/_he_thong/kho_thu_song/KET_QUA_<lần chạy>.md/.json` (email + ID file thử, không có token); mã thoát 1 nếu có mục ✗.
- Test trên Drive giả: `tests/test_kho.py`.

### 5.9 Bớt lời gọi Drive — tầng nền và bộ chạy (Đợt A hiệu năng, 29/10/2026)

Mỗi lời gọi Drive từ Việt Nam mất khoảng 0,4 s, Sheets 0,6 s; chờ chỉ mục 1,5 s mỗi thư mục mới. Đo trên Drive thật (30/10/2026): **tải lên một file nhỏ ≈ 2,1 s, tải về ≈ 1,15 s** — chậm hơn nhiều so với lời gọi siêu dữ liệu, nên bảng ước bên dưới (0,4 s mỗi lời gọi) thấp hơn thực tế; xem bảng đo thật cuối mục. Mục tiêu: bớt lời gọi và thời gian chờ mà **không đổi rào nhiều máy** — khóa thuê + chờ 2 s khi giành khóa ("tạo trước, liệt kê sau, ai sớm thắng"), so phiên bản ba bên khi đẩy, tạo-đua thư mục cho mọi thư mục máy khác có thể cùng tạo, dấu hoàn tất Bước 4, `kiem_manifest`, `mat_khoa`, kiểm lại ID thư mục sau 10 s (T3-202).

| Thay đổi | Cơ chế | Rào giữ nguyên |
|---|---|---|
| A1 bỏ dò trùng lặp | `dong_bo.day` liệt kê một lượt các thư mục trên đường tới mọi file cần đẩy (`Kho.anh_chup`, mỗi tầng ≤ 40 thư mục một truy vấn); file mới không dò; file đã có đọc lại theo ID ngay trước khi quyết, `Kho.tai_len(cu=…)` không đọc lần nữa. Một lượt ghi (`kho.LuotDo` — một lời gọi `tai_len` / `tao_sheet` / `sao_chep` / `di_chuyen`, hoặc cả lượt đẩy) nhớ thứ vừa dò không thấy: thư mục cha chưa có được tạo thẳng theo giao thức tạo-đua, khỏi dò lại. `dong_bo.keo` tải theo ID + sha256 của lượt liệt kê (lệch: đọc lại một lần, tải bản hiện tại). Bước 4 `--tham-gia` tải kết quả vào `_tam/<Mã>__<hex>/` không dò (`biet_chua_co`) | Thư mục vẫn tạo-đua; file trong thư mục mà lượt đẩy **thua** tạo-đua (thư mục của máy khác) vẫn dò — kể cả file đầu tiên: thư mục cha tạo-đua trước khi quyết file; R của file đã có lấy theo ID ngay trước khi quyết nên máy khác ghi sau lượt liệt kê vẫn thành bản xung đột; `.xlsx` vắng trong lượt liệt kê vẫn dò theo tên |
| A2 `kiem` tin sha256 lúc tải lên | Kết quả đẩy có `da_kiem` khi Drive trả sha256 khớp ngay lúc tải lên — `kiem` cùng lượt không đọc lại; chỉ đọc Google Sheet, bản `_xem`, file Drive không trả sha256, file đẩy ở lần chạy trước (`day` bỏ cờ cũ đầu lượt) | Drive nhận sai → `Kho.tai_len` ném lỗi ngay, lượt đẩy dừng, vùng tạm giữ (chưa `kiem_xong` thì không xóa); Đẩy tiếp đọc lại mọi file lần trước đã đẩy. Mất: file bị bỏ / sửa trên web giữa lúc đẩy file đó và lúc kiểm cùng lượt (vài giây tới vài phút) |
| A3 bỏ chờ chỉ mục khi không ai tạo đua được | Thư mục tên ngẫu nhiên (`Kho.tao_thu_muc(p, ten_duy_nhat=True)`: `_tam/<Mã>__<hex>`) tạo thẳng; thư mục con của thư mục lượt đẩy này vừa tạo **và thắng**, nằm trong phạm vi độc quyền của bước đang giữ khóa (`ke_hoach.KeHoach.doc_quyen`: `phan_loai/` Bước 1, `bieu_mau/` Bước 3, `bao_cao/` + `log/` Bước 5, `danh_gia/`, `ban_do/<bộ>/`) tạo thẳng | Gốc phạm vi (cha nằm ngoài) và mọi thư mục máy khác có thể cùng tạo vẫn chờ: `dot/<phiên>`, `ho_so/<Mã>` (Bước 4 không có phạm vi độc quyền — máy `--tham-gia` chỉ giữ khóa từng hồ sơ), `_tam/` lần đầu, thư mục bộ bản đồ, tải lên từ giao diện (không khóa), `_he_thong/…` |
| A4 gzip, `fields` gọn, câu 429 | Mục 5.5 | Chỗ cần phiên bản / sha256 / `modifiedTime` vẫn đủ `TRUONG_FILE` |
| A5 nhớ chung trong tiến trình | `mo_kho` hỏi Gmail của token (`about`) một lần mỗi tiến trình, nhớ theo mốc file token (`xac_thuc.moc_token` — đăng nhập lại thì hỏi lại); mọi Kho cùng gốc + Gmail dùng chung `SoNho` (`kho.so_nho_chung`) | Kiểm lại sau 10 s giữ nguyên (đổi chính sách là việc Đợt C) |

Số đo trên Drive / Sheets giả (lời gọi Drive; giây ước = 0,4 s × Drive + 0,6 s × Sheets + chờ cố định), trước → sau:

| Việc | Trước | Sau |
|---|---|---|
| `dong_bo.day` 50 file mới, 5 thư mục mới (Kho lạnh) | 280 + 9 s (≈ 121 s) | 70 + 9 s (≈ 37 s); dưới khóa bước có phạm vi độc quyền: 65 + 1,5 s |
| `dong_bo.day` 50 file sửa | 150 | 102 |
| `dong_bo.kiem` 50 file nhị phân | 50 | 0 |
| `dong_bo.kiem` sau ⬆ Đẩy tiếp (30 file lần trước + 20 lượt này) | 50 | 30 (file lần trước đọc lại — RV-1) |
| `dong_bo.keo` thư mục 50 file | 107 | 57 |
| Ghi file mới vào 2 thư mục chưa có | 12 + 3 s | 8 + 3 s |
| Bước 4 `--tham-gia`, một hồ sơ (sau hồ sơ đầu) | 43 + 2/2 Sheets + 5,5 s | 34 + 2/2 + 4 s |
| Bộ chạy B3 100 đơn | 1 077 + 8 s (≈ 444 s) | 278 + 3,5 s (≈ 120 s) |
| Bộ chạy B4 tat-ca 20 hồ sơ | 1 392 + 40,5 s (≈ 609 s) | 514 + 40,5 s (≈ 258 s) |
| Bộ chạy B4 `--tham-gia` 1 máy 20 hồ sơ | 1 892 + 115,5 s (≈ 926 s) | 1 552 + 85,5 s (≈ 760 s) |
| Bộ chạy B5 báo cáo 20 hồ sơ | 135 + 5 s (≈ 64 s) | 90 + 5 s (≈ 46 s) |
| Bộ chạy B0 luồng OCR (kéo 40 PDF) | 132 (≈ 53 s) | 69 (≈ 28 s) |
| Bộ chạy đọc bản đồ lần đầu (3 .dgn → 30 tờ) | 525 + 11 s (≈ 221 s) | 190 + 9,5 s (≈ 86 s) |
| Giao diện: kết nối thứ hai trở đi (trang khác, `lam_moi`) | 1 `about` + dò lạnh lại | 0 |

**Đo trên Drive thật** (30/10/2026, vùng `_thu_nghiem/`, cùng kịch bản cho bản trước và sau Đợt A, trung bình 2 lần, Kho lạnh; giây đồng hồ thật / số lời gọi):

| Việc | Trước | Sau |
|---|---|---|
| `dong_bo.day` 50 file mới vào 6 thư mục mới | 238,5 s / 340 | **138,3 s / 100,5** |
| `dong_bo.keo` 50 file đó | 95,2 s / 131 | **61,6 s / 57** |
| `dong_bo.kiem` ngay sau khi đẩy | 20,4 s / 50 | **0 s / 0** (Drive trả `sha256Checksum` cho cả tải lên một lần lẫn nối tiếp) |
| Tra đường dẫn 5 cấp, lạnh / ấm | 2,4 s / 5 · 0 / 0 | 2,4 s / 5 · 0 / 0 |
| Mở kho lần hai trong cùng tiến trình + tra 5 cấp | 3,5 s / 6 | **0 s / 0** |
| **Cộng đẩy + kéo + kiểm** | **354 s / 521** | **200 s / 157,5** (−43 % thời gian, −70 % lời gọi) |

Cùng lần đo: `kho_thu_song.py` đạt đủ K01–K13 như bản trước; Drive nhận mọi `fields` gọn (2 310 lời gọi, không 400); hai tiến trình đua tạo `dot/p1` vẫn ra đúng một thư mục; bỏ thư mục vào thùng rác thì cờ `trashed` của file con **trễ khoảng 4–7 s** mới hiện (`kiem` của ⬆ Đẩy tiếp ngay sau đó chưa bắt, chờ 15 s thì bắt — bản trước cũng mù trong khoảng này). Trên Drive thật lượt đẩy 50 file còn ~30 lời gọi kiểm lại ID thư mục (quá 10 s theo T3-202 khi đồng hồ chạy thật; Drive giả không thấy) — bỏ kiểm lại cho thư mục chính lượt đẩy vừa tạo / vừa liệt kê là việc của đợt sau; phần thời gian còn lại chủ yếu là tải lên / tải về tuần tự (≈ 75 %), muốn nhanh thêm phải chạy song song (Đợt B).

**Thời gian thấy thay đổi từ máy khác** (không đổi so với trước, trừ chỗ ghi): ID thư mục tin 10 s rồi kiểm lại (nay chung cả tiến trình); file luôn hỏi lại Drive (theo ID nếu đã biết); lượt đẩy dùng ảnh chụp đầu lượt để biết file nào **chưa có** (đang giữ khóa của bước — máy khác theo đúng giao thức không ghi vào phạm vi đó), file đã có vẫn đọc lại theo ID ngay trước khi ghi. Tìm kiếm của Drive chậm vài giây sau khi tạo vẫn là giới hạn chung (như dò).

Trần số lời gọi và các rào: `tests/test_hieu_nang_kho_nen.py` (Drive / Sheets giả; số trước sửa ghi trong từng test). Chưa làm (cần thử Drive thật / đợt sau): gộp truy vấn bằng `or` trong `_tim_con`, giờ máy chủ từ header `Date`, khóa dùng lô ID, chuyển sở hữu theo lô, song song kéo / đẩy.

## 6. Giai đoạn 3 — Google Sheets

### 6.1 Độ trung thực Google Sheets (`kho_thu_sheets.py`)

Chạy thật 26/10/2026 bằng token kho + token thành viên, dữ liệu giả trong `_thu_nghiem/<lần chạy>_sheets/`, xong bỏ vào thùng rác; kết quả `data/_he_thong/kho_thu_sheets/KET_QUA_<lần chạy>.md/.json`, lần đủ mục 20261026_180054_THANGDZ. Trả lời trước khi viết lớp bảng `kho/bang.py`:

- **Chuyển xlsx ↔ Sheet trung thực**
  - F-01: `PHAN_LOAI_DAT.xlsx` do Bước 1 sinh → Sheet → xlsx giữ đủ tên tab, tab ẩn `_DANH_MUC`, ô gộp, mọi giá trị, định dạng chữ `@`, 21 dropdown, độ rộng cột, màu tiêu đề (chỉ khác byte alpha `00`/`FF`, cùng màu); `read_source` của Bước 2 đọc ra như bản gốc. Dropdown `INDIRECT("'_DANH_MUC'!…")` thành quy tắc `ONE_OF_RANGE` mang nguyên công thức INDIRECT (API không cho biết giao diện Sheets có hiện danh sách không → lớp chuyển đổi sẽ đổi thành vùng trực tiếp).
  - F-02: Excel TDP chuẩn, có dòng tiêu đề + ô gộp + tên cột NFD/xuống dòng, bản `.xls`, bản `.ods` → Sheet → xlsx: `read_raw_file` của Bước 1 cho cùng kết quả (`Kho.tai_len` báo Drive đúng loại file gốc, `dinh_danh.MIME_NGUON_BANG`).
  - F-03: công thức openpyxl ghi chưa có giá trị được Sheet tính, bản xuất có sẵn giá trị (không cần LibreOffice tính lại).
  - F-12: ghi đè nội dung Sheet bằng xlsx mới giữ ID và quyền chia sẻ.
- **Kiểu dữ liệu, locale**
  - F-07: đặt `locale=vi_VN`, `timeZone=Asia/Ho_Chi_Minh` được (Google lưu tên cũ `Asia/Saigon`).
  - F-04: người gõ trên web (USER_ENTERED) "06/10/2003" → ngày đúng, "86,3" → 86,3, CCCD "012345678901" giữ số 0 đầu **chỉ ở cột định dạng chữ** (cột thường thành số 12345678901); ghi RAW giữ nguyên chuỗi (cả ngày cũng thành chữ) → lớp bảng ghi RAW với giá trị có kiểu: chuỗi cho CCCD/mã, **số serial** cho ngày, số cho số.
  - F-08: ở vi_VN công thức qua API (cả USER_ENTERED lẫn `formulaValue`) phải dùng **`;`** và dấu thập phân **`,`** (`=IF(…,…)` → `#ERROR!`), đọc lại `FORMULA` cũng ra dạng `;`.
- **Nhiều người cùng thêm dòng**
  - F-09 (3 luồng × 80 dòng, chạy 3 lần): `appendCells` mất 20–50 dòng mỗi lần, `values.append` OVERWRITE mất 20, chỉ **`values.append` INSERT_ROWS đủ 240/240** cả ba lần.
  - F-05: dòng INSERT_ROWS chèn vào **không mang định dạng cột** (ngày hiện 37900, số mất `0.0`) dù cột đã định dạng; dòng người gõ thì giữ → cách thêm dòng của lớp bảng: `values.append` INSERT_ROWS RAW rồi một `repeatCell` đặt lại định dạng cột từ dòng 2 tới hết (lũy đẳng, phủ cả dòng người khác vừa thêm) — đã kiểm hiển thị đúng.
- **Vùng khóa, cỡ bảng**
  - F-10: dòng tiêu đề khóa cứng (chỉ kho sửa) chặn thành viên ghi qua API, lỗi là **HTTP 400 `INVALID_ARGUMENT`** (lời báo theo ngôn ngữ tài khoản), không phải 403; cột `warningOnly` thành viên ghi qua API được.
  - F-11: sổ theo dõi giả 30 000 dòng × 36 cột (xlsx 2,3 MB): chuyển thành Sheet 8 s, xuất xlsx 2,2 MB trong 4 s (xa giới hạn xuất 10 MB), đọc cả bảng bằng `values.batchGet` 1–2 s (11 MB JSON).
- **`kho/sheets_rest.py`:** `SheetsRest` = `DriveRest` + `sheets_lay` (spreadsheets.get), `sheets_doc` (values.batchGet), `sheets_ghi_gia_tri` (values.update), `sheets_ghi_nhieu` (values.batchUpdate nhiều vùng), `sheets_noi_dong` (values.append, mặc định INSERT_ROWS), `sheets_cap_nhat` (batchUpdate) — chung phiên đăng nhập và cơ chế thử lại 429/5xx với Drive; vùng A1 mã hóa trong URL (tên tab có dấu, khoảng trắng). Test: `tests/test_kho_nen.py`. Số lời gọi mỗi thao tác của lớp bảng (docstring `kho/bang.py`; trước 29/10/2026 docstring `sheets_rest.py` ghi nhầm "≤ 1 đọc + 1 ghi", rà soát T7-202): `doc` 1 đọc; `upsert_theo_khoa` — Lưu một dòng Rà soát OCR / Sổ theo dõi, tự lưu một ô Bản đồ — 2 đọc + 2 ghi (gồm ghi `_NHAT_KY`), trang vẽ lại sau Lưu thường thêm 1 đọc; `them_dong` 1 đọc + 2 ghi (có khóa: +1 đọc cột khóa) — tính sức chứa nhiều người theo hạn mức ở mục 5.5.

### 6.2 Lớp bảng Google Sheets

Đã nối vào sổ theo dõi, bảng rà soát OCR, bảng máy sinh khi đẩy và bảng cập nhật thửa — mục 6.3, 6.4, 6.5.

- `kho/kieu.py` — `Cot(ten, kieu, chu, ds, an, mau_so, cong_thuc)`:
  - kiểu `chuoi` (định dạng TEXT, giữ số 0 đầu), `ngay` (số serial, hiện dd/mm/yyyy), `so`, `cong_thuc`;
  - chủ `may` (máy ghi, người sửa trên web chỉ bị cảnh báo) / `nguoi` (người nhập);
  - ghi RAW với giá trị có kiểu (`gia_tri_ghi`; chuỗi không đọc được ngày/số thì giữ nguyên chữ, không mất), đọc về Python (`gia_tri_doc`, ngày về `date` hoặc 'dd/mm/yyyy');
  - mẫu công thức kiểu Excel với `{Tên cột}` và `{r}`, đổi sang `;` và `,` thập phân của vi_VN (`cong_thuc_dong`).
- `kho/bang.py` — `Bang` (`mo_bang(kho)` dùng chung phiên đăng nhập Drive), `BangRef(file_id, tab, dong_tieu_de)`:
  - `doc` / `doc_df` (chuỗi như `read_excel(dtype=str)`);
  - `upsert_theo_khoa`: dòng có sẵn: máy chỉ ghi cột `may`; cột `nguoi` phải kèm `ky_vong` — ô đã bị sửa trên trình duyệt thì bỏ qua và báo xung đột; khóa trùng trong bảng → không ghi khóa đó (`trung_ghi_dong_dau=True` — bảng chỉ mục `TRANG_THAI`: ghi vào dòng đầu, cảnh báo dòng thừa); đọc lại cột khóa sau khi ghi, dòng bị dời thì ghi lại đúng dòng, trả lại giá trị cũ (theo bản đọc trước khi ghi) cho ô đã ghi nhầm vào dòng của khóa khác nếu ô còn đúng giá trị vừa ghi, và báo dòng bị ghi nhầm (`kq.canh_bao` — trang Rà soát OCR hiện bền ở đầu trang, trang Sổ theo dõi ở khung kết quả Lưu); mỗi ô sửa một dòng vào tab ẩn `_NHAT_KY` với email, máy, việc, cũ → mới; `them_moi=True` thêm khóa chưa có (máy khác vừa thêm cùng khóa → xung đột, không thêm trùng); `ky_vong_ca_dong=True` (mặc định tắt): mọi cột trong `ky_vong` của một dòng — kể cả cột không ghi — phải còn như lúc đọc, lệch một ô thì không ghi ô nào của dòng đó (xung đột): Bước 4 theo đơn vị đặt Loại bỏ dòng cũ của hồ sơ OCR lại chỉ khi mọi ô vẫn bằng giá trị máy đọc lúc nó đọc bảng (rà soát R4-4, 30/10/2026);
  - `them_dong`: values.append INSERT_ROWS rồi đặt lại định dạng, dropdown, công thức cho dòng vừa thêm; có `khoa` thì chạy lại không nhân dòng — đọc lại cột khóa ngay trước `values.append` (bỏ khóa máy khác vừa thêm), lỗi mạng sau khi gửi thì đọc lại cột khóa: đủ khóa → máy chủ đã chèn, không gửi lại; chưa có → gửi lại (rà soát 29/10: trước đó gửi lại mù làm nhân đôi dòng, mọi lần Lưu sau bị "khóa trùng"). Hai máy append cùng khóa đúng cùng lúc (giữa lần đọc cột khóa và lúc gửi) vẫn có thể ra hai dòng — Sheets không có ghi có điều kiện;
  - `thay_tab`: bảng phụ máy sinh như "Xung đột nguồn";
  - `dam_bao_cau_truc`: tiêu đề — giữ thứ tự cột đang có, cột mới thêm cuối; định dạng; dropdown; cột ẩn; cố định dòng tiêu đề; khóa cứng dòng tiêu đề chỉ tài khoản kho sửa; cột máy khóa chỉ cảnh báo; `_NHAT_KY`; locale vi_VN + Asia/Ho_Chi_Minh; phiên bản cấu trúc trong developer metadata `gtdd.cau_truc` — cùng phiên bản thì chỉ một lượt đọc; nên chạy bằng tài khoản kho.
- `kho/chuyen_doi.py` — bảng loại B: `day_bang(kho, file, p)` đẩy xlsx/xls/ods thành Google Sheet (có rồi thì ghi đè giữ ID, quyền) rồi `chuan_hoa`: dropdown `INDIRECT("'_DANH_MUC'!…")` thành vùng trực tiếp (gộp ô liền nhau thành một vùng), locale + múi giờ — một lượt đọc, tối đa một lượt ghi.
- `kho/bang_gia.py` — Sheets giả cho test, cùng tên hàm với `SheetsRest`, mô phỏng điều kiểm thử thấy trên Sheets thật: dòng INSERT_ROWS không mang định dạng, `appendCells` bị từ chối, vùng khóa trả 400, công thức sai dấu phân cách ra `#ERROR!`, USER_ENTERED như người gõ; `nap_xlsx` dựng bảng như Drive chuyển đổi (cả dropdown INDIRECT); `truoc_ghi` chen thay đổi của người khác vào giữa lần đọc và lần ghi; `dem` đếm lời gọi. Test: `tests/test_kho_bang.py`.
- **Chạy thật trên Sheets 26/10/2026** (`kho_thu_sheets.py --chi L-01 … L-06`, lần 20261026_183826_THANGDZ, thành viên bexuandethuong001):
  - dựng cấu trúc đúng, lần hai không làm gì;
  - thành viên thêm 3 dòng hiện đúng `012345678901`, `06/10/2003`, `86,3`, công thức Kiểm tra tính ra "Thiếu ghi chú";
  - ghi cột máy được, ô người khác vừa sửa trên web được báo xung đột chứ không bị đè, `_NHAT_KY` ghi đúng email;
  - thành viên sửa dòng tiêu đề bị chặn (400);
  - PHAN_LOAI do Bước 1 sinh đổi xong 21 vùng dropdown INDIRECT;
  - ba phiên cùng thêm 3 × 3 × 10 dòng đủ 90/90, mọi dòng đúng định dạng và công thức;
  - `thay_tab` lần sau thay hết lần trước.

### 6.3 Sổ theo dõi trên Google Sheets (chế độ kho)

- Sổ là Google Sheet `theo_doi/THEO_DOI_GCN` (đường dẫn logic `theo_doi/THEO_DOI_GCN.xlsx`). Bộ chạy đặt `GTDD_KHO_VIEC` (job) và `GTDD_KHO_VAI` (token) cho script bước; `kho.tren_kho()` / `kho.mo_kho_bang()` mở Kho + Bang cùng danh tính đó.
- **Bước 2** (`2_gcn_tracker.chay_tren_kho`): không kéo sổ —
  - `dam_bao_cau_truc` (cột theo `cot_sheets()`: cột xanh của máy, STT / tờ / thửa 2 và 3 cấp / diện tích là số, cột vàng chuỗi TEXT người nhập có dropdown như xlsx, `Kiểm tra` là công thức từ cùng mẫu `KIEM_TRA_MAU` với sổ xlsx; phiên bản cấu trúc `PHIEN_BAN_CAU_TRUC`) → đọc sổ (`doc_df`) → sao lưu bản sao Sheet vào `theo_doi/sao_luu/` → `merge` như cũ → **chỉ** điền ô `COT_DIEN` còn trống (Xã 2 cấp, Xã 3 cấp, tờ / thửa 3 cấp — ghi theo khóa; cột `TDP` cũ còn trên Sheet, không đọc), thêm thửa mới (STT nối tiếp), thay tab `Xung đột nguồn`; cấu trúc mới (lần đầu / nâng phiên bản) thì thay tab `HƯỚNG DẪN`;
  - **cấu trúc 2** (06/11/2026, [cac-buoc.md](cac-buoc.md) mục 3): `dam_bao_cau_truc` thêm các cột mới (xã / tờ-thửa 3 cấp, *Hồ sơ GCN/GT*, *Phiên GCN/GT*, *Đơn ĐKĐĐ*, *Phiên ĐKĐĐ*) vào **cuối** Sheet; cột của cấu trúc cũ (*Tên chủ*, *Số CCCD*, *Mã hồ sơ*…) còn nguyên trên Sheet, không xóa, không đọc nữa (ẩn / xóa tay nếu muốn; ô *Mã hồ sơ* trên Sheet không tự chuyển sang cột mới như sổ xlsx). Dòng tiêu đề đã khóa chỉ cho tài khoản kho sửa nên lần Bước 2 đầu tiên sau khi nâng phải chạy bằng **tài khoản kho** (`chay_tren_kho.py --vai kho …`); chưa nâng thì trang Sổ theo dõi báo *Sổ còn cấu trúc cũ* và khóa các cột chưa có;
  - không dựng lại sổ nên người đang sửa cột vàng trên trình duyệt không bị đè;
  - chưa có sổ → tạo Sheet mới; sổ còn là `.xlsx` (bộ chạy giai đoạn 2 đẩy nguyên file) → chuyển thành Google Sheet cùng đường dẫn một lần, bản xlsx dời vào `theo_doi/sao_luu/THEO_DOI_GCN_xlsx_<giờ>.xlsx`.
- **Bước 3** (gỡ 16/11/2026): từng đọc thẳng Sheet bằng `2_gcn_tracker.doc_so_kho`, không kéo sổ.
- **Bước 5** chưa tự đánh dấu sổ trên kho: điền *Đã thu GCN* / *Hồ sơ GCN/GT* / *Phiên GCN/GT* (hoặc *Đã thu CCCD* / *Đơn ĐKĐĐ* / *Phiên ĐKĐĐ*) tay ở trang Sổ theo dõi.
- **Trang Sổ theo dõi** (`KHO_BACKEND=drive`; trang nói chung: [giao-dien.md](giao-dien.md) mục 5):
  - đọc Sheet bằng Gmail đang đăng nhập (`tracker_io.ket_noi_kho` / `so_kho` / `load_kho`, nhớ theo phiên bản Drive), nút ↗ mở Google Sheet (chỉ biểu tượng, góc phải hàng lọc — 03/11/2026);
  - Lưu = `apply_changes_kho` ghi cột vàng theo khóa **kèm giá trị lúc nạp** — ô người khác vừa sửa trên trình duyệt không bị đè mà báo "đã được sửa ở trình duyệt";
  - phiên bản Drive đổi (người khác sửa Sheet, Bước 2 máy khác thêm dòng) thì bảng đọc lại nhưng ô đang sửa chưa lưu vẫn giữ (đệm theo Mã tờ-thửa, 29/10/2026 — trước đó phiên bản nằm trong key bảng nên mọi ô đang sửa mất không báo); giá trị lúc nạp gửi kèm là giá trị lúc **bắt đầu sửa** ô đó, nên ô người khác sửa sau đó vẫn được báo;
  - không sao lưu (Sheet có lịch sử phiên bản, tab `_NHAT_KY` ghi email, máy, việc `so_theo_doi`, cũ → mới);
  - lưu được cả khi Bước 2 đang chạy (Bước 2 chỉ thêm dòng và ghi cột của máy);
  - thông báo kết quả lưu giữ tới khi sửa tiếp. Chế độ `local` không đổi.
- **Chạy thật 26/10/2026** (thành viên bexuandethuong001, `thu_nghiem/kho_song`, dữ liệu giả):
  - Bước 2 chuyển sổ xlsx giai đoạn 2 thành Google Sheet (giữ 3 dòng và phần đã điền, CCCD giữ số 0 đầu, công thức Kiểm tra dạng `;` tính đúng), sao lưu cả bản xlsx lẫn bản Sheet;
  - Bước 3 đọc Sheet (kéo 0 file), sinh 1 đơn như giai đoạn 2;
  - trang Sổ theo dõi (giao diện thử cổng 8503) hiện 3 thửa, lưu hai ô lên Sheet — `_NHAT_KY` ghi đúng email, máy, việc;
  - chạy thật lộ ra: người chạy Bước 2 lần đầu (tạo cấu trúc) được Sheets tự thêm vào người sửa của vùng khóa dòng tiêu đề, nên chính người đó vẫn sửa được tiêu đề trên web → **việc nền máy quản trị siết lại** (mục ngay dưới).
- **Siết khóa dòng tiêu đề** (`kho_nhan_so_huu.py`, mỗi lượt sau khi nhận sở hữu và làm yêu cầu; `bang.siet_khoa_tieu_de`):
  - mọi vùng khóa `gtdd:tieu_de` của Google Sheet thuộc kho chỉ còn tài khoản kho sửa được (`updateProtectedRange`);
  - xét Sheet vừa nhận sở hữu ở lượt đó và Sheet của kho có sửa từ mốc lượt trước — mốc theo giờ Drive trong `_he_thong/viec_nen.json`, chỉ dời khi mọi Sheet siết được; chưa có mốc thì xét mọi Sheet của kho (một lượt đọc mỗi Sheet), nên không đọc lại cả kho mỗi 10 phút;
  - trước khi máy quản trị nhận sở hữu (≤ một lượt việc nền), người tạo vẫn sửa được tiêu đề;
  - sau khi siết, người làm không nâng được phiên bản cấu trúc bảng (`dam_bao_cau_truc` báo rõ "chạy lần này trên máy quản trị bằng tài khoản kho (`chay_tren_kho.py --vai kho …`)"); cùng phiên bản thì Bước 2 vẫn chạy bình thường;
  - lỗi kho trong Bước 2–3 in một dòng ✗ thay vì traceback;
  - **Chạy thật 26/10/2026:** lịch 19:30 siết sổ thử và bản sao lưu (2/2); thành viên ghi dòng tiêu đề bị chặn (400); Bước 2 chạy lại bằng thành viên vẫn xong; lượt sau nhận bản sao lưu mới và siết (1/2).
- Test: `tests/test_so_theo_doi_kho.py` (Bước 2 hai lần với người sửa xen giữa, chuyển sổ xlsx cũ, trang lưu kèm giá trị lúc nạp, trang chế độ kho, việc nền siết khóa tiêu đề: Sheet vừa nhận, mốc lượt trước, lượt không có gì mới không đọc Sheet nào).

### 6.4 Bảng rà soát OCR trên Google Sheets và Bước 4–5 trên kho (một máy một phiên)

- **Bảng** (`ocr/review.py`: `tao_ra_soat_sheets`, `doc_ra_soat_sheets`, `sua_ra_soat_sheets`):
  - Google Sheet `dot/<mã phiên>/ra_soat` cùng cột với `ra_soat.xlsx` (tab `Rà soát`, `File bỏ qua - cảnh báo`, `Hồ sơ`, `HƯỚNG DẪN`, `_NHAT_KY` ẩn);
  - ô vàng và màu hàng nằm ở hai cột ẩn của máy (`Ô vàng (máy)` = chữ cột báo cáo, `Mức cảnh báo (máy)` = do/xanh/vang — `review.o_vang` dùng chung với xlsx) và được tô bằng định dạng có điều kiện (ô vàng ưu tiên), vì dòng thêm không mang định dạng;
  - đọc ra **giống hệt** `read_review` của xlsx (cả `_yellow`);
  - cột dữ liệu, Trạng thái, Ghi chú là cột người nhập: lưu theo ID dòng kèm giá trị lúc nạp (ô người khác vừa sửa không bị đè, báo trùng), mỗi ô ghi `_NHAT_KY`;
  - dòng thêm tay `<mã>#tay<n>` lấy số kế khi hai người thêm cùng lúc.
- **Bước 4** (`ke_hoach`: khóa `<địa bàn>:phien_<mã>_ocr`; Bước 4 nói chung: [cac-buoc.md](cac-buoc.md) mục 5):
  - OCR theo đơn vị (`--don-vi`, giao diện luôn chạy kiểu này): mục 6.6;
  - OCR mới bằng lệnh cũ (`--dot` + `--source`) — kéo nguồn `kho:dau_vao/ho_so_quet/<bộ>`, manifest đã có trên kho thì kéo về để script tự từ chối "Đã có kết quả OCR", đẩy cả `dot/<mã>/` (bản sao PDF, JSON, manifest, tong_ket — không còn ảnh trang từ 07/11/2026); bảng rà soát dựng thẳng trên kho (`4_ocr_processor.ra_soat_tren_kho`, đã có thì `ra_soat_moi_<giờ>`);
  - `--phan-tich-lai` / `--chi-tao-ra-soat`: chỉ kéo manifest, tong_ket và **JSON hồ sơ** (`KeHoach.keo_mau` — `dong_bo.keo(mau='[!_]*.json')`, không kéo ảnh trang hàng GB, không kéo `_xong.json` / `_tk.json` của phiên nhiều máy), đẩy lại `ho_so/`, `tong_ket.json`, `log/`;
  - `--ghi-de` trên kho: mục 7.2;
  - bộ chạy lưu tham số script vào vùng tạm nên `--tiep-tuc` dựng lại đúng kế hoạch.
- **Bước 5**: kéo manifest, tong_ket, JSON hồ sơ; đọc bảng rà soát thẳng trên Sheet (`5_export_ocr_report.doc_ra_soat_kho`; `--ra-soat <tên bảng>` chọn `ra_soat_moi_…`); đẩy `bao_cao/` và `log/`.
- **Sổ bàn giao báo cáo Bước 5** (14/11/2026 tối; sổ nói chung: [cac-buoc.md](cac-buoc.md) mục 7): file **xlsx** (không chuyển Google Sheet) `<địa bàn>/ban_giao/so_ban_giao.xlsx`.
  - Bộ chạy Bước 5 kéo sổ về vùng tạm nếu có (`ke_hoach` `keo_neu_co`), không đẩy lại — script đọc `ban_giao.duong_dan()` của gốc vùng tạm như chế độ máy, nên `--ke-ca-da-ban-giao` / `--chi-sua-sau-ban-giao` chạy được trên kho.
  - Giao diện (bảng *Báo cáo đã xuất*, nút *Đánh dấu đã bàn giao* / *Bỏ đánh dấu*, thẻ Tiến độ rà soát) đọc / ghi sổ thẳng trên kho: `kho_ui.doc_so_ban_giao` (bản mới nhất, không nhớ), `kho_ui.sua_so_ban_giao(ham)` — đọc, `ban_giao.them_bao_cao` / `bo_khoi`, `ghi_bytes(neu_phien_ban=…)`; máy khác ghi xen giữa (`KhoXungDot`) thì đọc lại và làm lại tối đa 3 lần (như `sua_bo_ban_do`). Báo cáo liệt kê qua `kho_ui.bao_cao_phien_kho` (xlsx trong `bao_cao/`, bản `_xem` Google Sheet bỏ; `log/<tên>_kiem.json`); báo cáo cũ chưa có "ho_so" được tải về đọc DoiChieu khi đánh dấu.
  - Lịch sử: phiên bản file trên Drive (không có `ban_giao/sao_luu/` như chế độ máy). Test: `tests/api/test_api_luong_kho.py::test_ban_giao_tren_kho`, kéo sổ ở `tests/test_ra_soat_kho.py`.
- **Chấm điểm OCR** (`chay_tren_kho.py --buoc danh_gia --dot <mã> -- danh_gia_ocr.py --dot <mã>`, kế hoạch `ke_hoach.DANH_GIA`, script không đổi):
  - khóa `<địa bàn>:phien_<mã>_ocr` như Bước 4–5;
  - kéo bộ chuẩn `chuan/bo_chuan.json` (bắt buộc; dùng chung cả kho — `config.CHUAN_DIR` theo gốc dữ liệu nên script đọc đúng bản kéo về, không đọc `data/chuan/` của máy) và JSON hồ sơ (`keo_mau`, không ảnh trang, PDF, `_xong.json`);
  - đẩy `dot/<mã>/danh_gia/` (bản gốc ghi trước: chấm lại ghi đè đúng file cũ);
  - `--chuan kho:<file trong địa bàn>` chấm theo bộ chuẩn riêng (thử nghiệm trên địa bàn thử) — bộ chạy kéo file đó theo đối số `kho:`, không kéo bộ chuẩn chung;
  - không ghi bảng `TRANG_THAI`;
  - chỉ chạy bằng dòng lệnh: giao diện bỏ chế độ *Chấm điểm theo bộ chuẩn* ngày 29/10/2026 (người dùng chốt; trước đó Bước 4 chế độ đó kiểm bộ chuẩn trên kho bằng `kho_ui.co_bo_chuan` rồi bọc `--buoc danh_gia`);
  - **Tạo bộ chuẩn (`--tao-chuan-tu-…`) chưa chạy trên kho** — bộ chạy từ chối (`chuan/` dùng chung cả kho, người làm chỉ có quyền xem: `chia_se.GOI_NGUOI_LAM`); bộ chuẩn lên kho do máy quản trị (`kho_chuyen_len.py` đưa `data/chuan/` khi kho chưa có; thay bản đã có trên kho chưa có lệnh — `kho_chuyen_len` không ghi đè).
- **Trang Rà soát** (`KHO_BACKEND=drive`; trang nói chung: [giao-dien.md](giao-dien.md) mục 4):
  - phiên và bảng liệt kê từ kho (`ra_soat.phien_kho`, nhớ 60 s theo Gmail đang đăng nhập), dòng từ Sheet (nhớ theo phiên bản Drive);
  - form **không** nạp lại theo phiên bản Drive (29/10/2026): khóa widget theo phiên + bảng + ID dòng + bộ đếm `rs_nap` — bộ đếm chỉ đổi khi chính người kiểm Lưu, ＋ Thêm dòng chép hay bấm ↻ Đọc lại — nên người khác lưu dòng khác / cùng dòng không làm mất ô đang gõ; thay đổi và giá trị lúc nạp gửi kèm tính theo dòng lúc vẽ form;
  - bản sao PDF và JSON hồ sơ tải từ kho vào **bộ nhớ** (`ra_soat.trang_kho` — một lượt liệt kê thư mục hồ sơ, số trang đọc từ PDF; mỗi PDF tải một lần (`_pdf_kho`, 16 file) rồi `images.thumb_bytes(page=n)` dựng JPEG từng trang, nhớ theo phiên bản tối đa 120 ảnh; `ho_so_pages` nhận bytes), không ghi đĩa — 07/11/2026, trước đó tải ảnh PNG ~8 MB/trang;
  - 🗑 xóa dòng (02/11/2026, `Bang.xoa_dong(ref, khoa, gia_tri, cot)`): Sheets không xóa có điều kiện nên đọc cả tab, tìm đúng một dòng theo ID (không có → `KeyError`, nhiều dòng → `ValueError`), `deleteDimension` theo số dòng, đọc lại cột khóa. ID vẫn còn (dòng dời giữa lúc đọc và xóa — người khác xóa / sắp xếp trên web) → đã xóa nhầm dòng khác: thêm lại dòng đó ở cuối bảng theo bản đọc trước rồi `KhoLoi` "… đã xóa nhầm dòng … — đã thêm lại dòng đó ở cuối bảng; dòng … chưa bị xóa, bấm xóa lại". Nội dung dòng đã xóa ghi `_NHAT_KY` (cột *(xóa dòng)*, *Cũ* = JSON các ô). 2 đọc + 1 ghi + 1 ghi nhật ký. `SheetsGia` có `deleteDimension` theo dòng;
  - Lưu / ＋ Thêm dòng chép ghi lên Sheet; ô bị người khác sửa → không đè, cảnh báo ngay trên form kèm giá trị trên Sheet và giá trị vừa nhập (`xung_dot[…]['moi']`), form hiện giá trị trên Sheet, ở lại dòng đó tới khi lưu sạch — Lưu kèm đổi trạng thái mà có ô trùng (kể cả chỉ *Ghi chú người kiểm*) thì trạng thái chưa đổi (trang ghi ô trước, sạch mới ghi *Trạng thái rà soát*), dòng còn *Chưa kiểm* nên không rời bộ lọc;
  - không sao lưu (lịch sử phiên bản + `_NHAT_KY`).
- **Chạy thật 26/10/2026** (thành viên bexuandethuong001, `thu_nghiem/kho_song`, 3 PDF trắng của 2 hồ sơ, `--skip-ocr` để không gửi ảnh ra ngoài):
  - Bước 4 trên kho đẩy 10 file và dựng bảng 2 dòng trên Sheet (30 luật tô màu);
  - trang Rà soát (giao diện thử cổng 8503) hiện dòng, ô 🟨 từ cột ẩn, ảnh GCN/GT tải từ kho; lưu HS1#1 (C, H, I, Đã kiểm) lên Sheet — CCCD giữ 0 đầu, `_NHAT_KY` ghi email, máy, việc `ra_soat`;
  - Bước 5 trên kho đọc bảng (1 chưa kiểm, 2 thiếu C/D/I/J), `--tach-chua-dat` ra báo cáo đạt kiểm công thức LibreOffice, đẩy `bao_cao/` + `log/`;
  - việc nền 20:00 nhận 23 file và siết khóa tiêu đề bảng rà soát.
- Test:
  - `tests/test_ra_soat_kho.py` (bảng Sheet đọc ra giống bảng xlsx, sửa có kỳ vọng + dòng tay + Bước 5 ghép, Bước 4 `--chi-tao-ra-soat` dựng bảng trên kho rồi `ra_soat_moi_…`, Bước 5 chỉ kéo JSON không kéo ảnh, ảnh trang + JSON từ kho, trang Rà soát chế độ kho);
  - kế hoạch Bước 4–5 trong `tests/test_chay_tren_kho.py`;
  - chấm điểm: `tests/test_chay_tren_kho.py` (kế hoạch, chạy đúng `danh_gia_ocr.py` trong vùng tạm chỉ với JSON + bộ chuẩn kéo về, chấm lại ghi đè đúng file, thiếu bộ chuẩn / tạo bộ chuẩn bị từ chối), `tests/test_giao_dien_kho.py` (kiểm bộ chuẩn trên kho không trên máy, trang Chạy bước OCR chế độ kho).

### 6.5 Bảng máy sinh (loại B / C) và bảng cập nhật thửa

- **Đẩy bảng thành Google Sheet** (`KeHoach.day_sheet` — Bước 1 `*/phan_loai/PHAN_LOAI_DAT.xlsx`; trước 16/11/2026 cả Bước 3 `*/bieu_mau/LY_DO_CHUA_TAO_*.xlsx`):
  - `dong_bo.day` tải lên thành Google Sheet (Drive chuyển đổi), bộ chạy gọi `chuyen_doi.chuan_hoa` (dropdown INDIRECT → vùng trực tiếp, locale) bằng cùng phiên đăng nhập; chạy lại cùng phiên ghi đè đúng Sheet cũ (giữ ID);
  - file cùng tên đẩy dạng xlsx từ trước (giai đoạn 2) được dời vào `<thư mục>/_xlsx_cu/<tên>_<giờ>.xlsx` rồi tạo Sheet mới;
  - bị ngắt sau khi tải lên mà chưa ghi kết quả → đẩy tiếp cập nhật đúng Sheet job vừa tạo (thuộc tính `gj`), không sinh bản xung đột;
  - Bước 2 vẫn đọc PHAN_LOAI qua đối số `kho:` (bộ chạy xuất Sheet thành xlsx — `read_source` cho cùng kết quả, F-01);
  - **tên hiển thị khác tên logic (30/10/2026)**: Sheet kết quả Bước 1 tên `<phường/xã> phân loại đất` (*Cẩm Lý phân loại đất* — `chuyen_doi.ten_hien_thi` → `config.ten_phan_loai`, TDP của phiên đọc ở `phan_loai.json` cạnh file trong vùng tạm; quy tắc chọn tên phường/xã: [cac-buoc.md](cac-buoc.md) Bước 1), tên logic vẫn `PHAN_LOAI_DAT.xlsx`. App nhận file theo thuộc tính `gp` / `gn` (`dinh_danh.truy_van_theo_gp`, `Kho._ten_logic`), không theo tên Drive — đã kiểm trên kho thật: đổi tên Sheet của Cẩm Lý trên web, app vẫn thấy `PHAN_LOAI_DAT.xlsx` cùng ID. `Kho.tai_len(…, ten_hien_thi=)`: tạo mới thì đặt tên đó (`meta['name']`); Sheet đã có chỉ đổi tên khi tên trên Drive còn là tên mặc định (`PHAN_LOAI_DAT` / `PHAN_LOAI_DAT.xlsx`) — lần Bước 1 kế tiếp của phiên đổi một lần; tên người dùng tự đặt thì giữ (thay nội dung chỉ gửi `properties`, không gửi `name`). `dong_bo.day` (bộ chạy) và `chuyen_doi.day_bang` (`kho_chuyen_len.py`) cùng dùng quy tắc này; bảng khác giữ tên mặc định;
  - `phan_loai.json`, đơn Word, PDF, ảnh vẫn là file.
- **Báo cáo Bước 5** (`KeHoach.day_xem` — `*/bao_cao/BaoCao_ThuThap_OCR_*.xlsx`): giữ file xlsx nộp (công thức mẫu, đã kiểm tính lại LibreOffice) và thêm Google Sheet `<tên>_xem` để xem trên web; file `log/*_recalc_check.xlsx` chỉ là file. `dong_bo.kiem` kiểm cả bản `_xem`, đề nghị chuyển sở hữu gồm cả bản này.
- **Bảng cập nhật thửa** (trang Bản đồ: [giao-dien.md](giao-dien.md) mục 6): cột khóa và "Cập nhật lúc" của app, năm cột cập nhật là cột người nhập; lưu theo Mã tờ-thửa kèm giá trị lúc nạp (thửa chưa có → thêm dòng); thẻ thửa không nạp lại theo phiên bản Drive (29/10/2026): ô đã đổi gửi kèm giá trị lúc vẽ thẻ, ô không đổi lấy giá trị mới nhất trên Sheet — người khác lưu thửa khác hay ô khác không làm mất ô đang đổi; bảng do người làm tạo được việc nền máy quản trị siết khóa tiêu đề như mọi Sheet khác.
- **Chạy thật 26/10/2026** (thành viên bexuandethuong001, `thu_nghiem/kho_song`):
  - Bước 1 chạy lại phiên `thu_2610` → PHAN_LOAI_DAT thành Google Sheet (locale vi_VN, dropdown `='_DANH_MUC'!$A$2:$A$69`, `_DANH_MUC` vẫn ẩn), bản xlsx giai đoạn 2 vào `phan_loai/_xlsx_cu/`;
  - Bước 2 đọc PHAN_LOAI từ Sheet vẫn ra 3 thửa, giữ 3 dòng;
  - Bước 3 → LY_DO_CHUA_TAO thành Sheet (xlsx cũ vào `_xlsx_cu/`);
  - Bước 5 phiên `thu_ocr_2610` kéo đúng 4 file (manifest, tong_ket, 2 JSON), báo cáo giữ xlsx + `BaoCao_…_xem` Google Sheet đủ 7 tab;
  - bảng cập nhật thửa: lưu lần đầu tạo `ban_do/CAP_NHAT_THUA`, số điện thoại giữ 0 đầu, tài khoản kho sửa Ghi chú trên web rồi thành viên lưu theo giá trị cũ → số điện thoại ghi, Ghi chú báo trùng không đè, `_NHAT_KY` ghi email thành viên.
- Test: `tests/test_bang_kho_loai_b.py` (Bước 1 PHAN_LOAI thành Sheet đã chuẩn hóa và chạy lại giữ ID, bản xlsx cũ vào `_xlsx_cu/`, Bước 5 báo cáo xlsx + `_xem`, đẩy tiếp sau khi ngắt cập nhật đúng Sheet của job, bảng cập nhật thửa: tạo / sửa / trùng / cùng dạng bảng xlsx, trang Bản đồ chế độ kho).

### 6.6 OCR theo đơn vị trên kho (29/10/2026)

Quy tắc chung (đơn vị = tổ / xã, nguồn `dau_vao/ho_so_quet/<đơn vị>/<Mã>/`, phiên lâu dài `dot/ocr_<đơn vị>`, chỉ OCR hồ sơ chưa OCR, nối dòng bảng rà soát): [cac-buoc.md](cac-buoc.md) mục 5 "OCR theo đơn vị". Trên kho:

- **Lệnh**: `chay_tren_kho.py --buoc 4 -- 4_ocr_processor.py --don-vi "<tên>" --engine llm --workers N` — không cần `--dot`: bộ chạy suy mã phiên từ `--don-vi` của script bằng cùng `config.phien_ocr_cua` (tên đơn vị sai → `✗ --don-vi: …`, mã 2). Có `--dot` ở bộ chạy mà khác phiên script sẽ ghi (`--dot` / `--phien` / `--batch-id` / `--run-id` của script, hoặc phiên suy từ `--don-vi`) → `✗ --dot <mã> của bộ chạy khác phiên script ghi (…): bỏ --dot ở bộ chạy (tự suy) hoặc truyền cùng mã cho cả hai`, mã 2, chưa đụng kho — trước 30/10/2026 bộ chạy giữ khóa / đẩy phiên của `--dot` còn script OCR vào `dot/ocr_<…>` trong vùng tạm, không gì được đẩy, vùng tạm bị xóa (rà soát RV-10). `--chi-tao-ra-soat` / `--phan-tich-lai` kèm `--don-vi` dùng kế hoạch cũ của hai chế độ đó.
- **Kế hoạch** (`ke_hoach.lap`, có `--don-vi`): giữ khóa phiên OCR `<địa bàn>:phien_ocr_<…>_ocr` (hai máy bấm OCR cùng đơn vị thì máy sau dừng ngay với `Đang có người giữ "<địa bàn>:phien_ocr_<…>_ocr": …`, chưa kéo gì); `keo_neu_co` = `manifest.json` + `tong_ket.json` của phiên (script gộp rồi bộ chạy ghi đè đúng file cũ — quy tắc ba bên, kho đổi giữa chừng thì bản xung đột; `tong_ket` "ho_so_chua_xong" cho script biết hồ sơ nào chưa OCR xong mà không kéo JSON); **không** kéo `ho_so/` cũ, không kéo nguồn; đẩy cả `dot/<mã>/` — thực tế chỉ file mới / đã sửa: `ho_so/<Mã mới>/` (bản sao PDF, ảnh trang, JSON), manifest, tong_ket; file đã có trên kho mà không kéo thì không đụng.
- **Script**: liệt kê hồ sơ đã OCR của mọi phiên trên kho (`config.ho_so_da_ocr(kho=)`: một lượt `dot/`, rồi `Kho.liet_ke_nhieu` theo lô — các phiên, `ho_so/` của các phiên, thư mục `<Mã>` cần xét; md5 do Drive tính sẵn, không tải gì); sắp nguồn ngay trên Drive trong khóa `<địa bàn>:sap_xep_dau_vao/ho_so_quet/<đơn vị>` (`kho/sap_xep.sap_xep_logic` — PDF rời / file chỉ tên loại dời / đổi tên, giữ ID; cây vừa có người tải lên ngoài app máy này thì chờ như mục 7.2); liệt kê nguồn một lượt; **chỉ kéo PDF của hồ sơ chưa OCR** về vùng tạm — cùng PDF nguồn của hồ sơ **chưa OCR xong** (còn trang lỗi ở phiên này, OCR lại cả hồ sơ — rà soát RV-4, 30/10/2026; JSON cũ của chúng đọc một lượt mỗi hồ sơ để biết số ID đã dùng, giá trị máy đọc cũ và số dòng / trang trừ khỏi tong_ket) (hai file chỉ khác hoa/thường trong một hồ sơ → hồ sơ đó chưa OCR, cảnh báo); so file thay bằng md5 Drive của nguồn với bản sao trong `ho_so/<Mã>/` của phiên đã OCR; nối dòng thẳng vào MỌI Google Sheet `ra_soat*` của phiên (`review.noi_ra_soat_sheets`: `Bang.them_dong` bỏ ID đã có; dòng chờ `<Mã>#0` và dòng máy đọc cũ chưa ai đụng của hồ sơ OCR lại đặt *Loại bỏ* bằng `upsert_theo_khoa` kèm kỳ vọng — người vừa sửa ô đó thì không đè; dòng cũ đã rà soát giữ nguyên + ⚠; dòng mới đánh số tiếp); phiên chưa có bảng thì dựng `ra_soat` mới. JSON hồ sơ của phiên trên kho chỉ đọc khi cần bù dòng / mục manifest còn thiếu.
- **`--ghi-de`** (Ép chạy lại): như mục 7.2 — dời kết quả cũ của phiên ngay trên Drive vào `_cu_<giờ>/` (bảng `ra_soat` thành `ra_soat (cũ <giờ>)`), kéo PDF của MỌI hồ sơ trong nguồn, OCR lại, dựng bảng mới.
- **Hồ sơ lỗi lần trước / chưa OCR xong** (không `--ghi-de`): lần lỗi, bộ chạy đã đẩy `ho_so/<Mã>/` dở (bản sao PDF, có thể kèm ảnh trang); hồ sơ chưa OCR xong có cả JSON + ảnh trang — kế hoạch không kéo các thư mục đó về; script, trước khi tiếp nhận, liệt kê `ho_so/` của phiên một lượt và dời thư mục của các hồ sơ sắp OCR lại (chưa OCR và chưa OCR xong) vào `dot/<mã>/_cu_<giờ>/ho_so/` (`4_ocr_processor.doi_ho_so_do_dang_tren_kho`, giữ ID, không xóa). Không thì PDF vừa thay trên Drive / ảnh dựng lại gặp file cũ cùng tên khác sha khi đẩy: quy tắc ba bên sinh `<tên>.xung_dot_<máy>_<giờ>` và giữ bản cũ ở tên chuẩn, trang Rà soát hiện ảnh của bản quét cũ (rà soát RV-9, 30/10/2026). Trước khi dời / OCR, script đọc ID dòng của mọi Sheet `ra_soat*` của phiên một lượt (`review.ids_ra_soat_sheets`) để đánh số dòng mới sau số lớn nhất đã dùng cho mã đó (rà soát R4-2 — Dừng giữa chừng không sinh ID trùng); lỗi kho lúc đọc → `✗ Bảng rà soát trên kho: … — chưa OCR gì`.
- **Hai đơn vị cùng mã phiên** (tên chỉ khác dấu / ký tự): `manifest.json` bộ chạy kéo về ghi `don_vi` của đơn vị kia → script dừng trước khi sắp nguồn / dời gì (`config.don_vi_khac_cua_phien` — [cac-buoc.md](cac-buoc.md) mục 5).
- **Bước 0** (`chay_tren_kho.py --buoc 0 -- 0_kiem_tra.py --don-vi "<tên>" --sap-xep`, không `--incoming`): sắp và đọc cây đơn vị ngay trên Drive, báo số hồ sơ đã / chưa OCR / chưa OCR xong (`config.tinh_trang_don_vi(kho=)` — "chưa OCR xong" đọc `tong_ket.json` của phiên một lượt), không kéo gì về.
- **Theo thôn** (02/11/2026): danh sách thôn `thon.json` chỉ đọc trên máy (chế độ kho dùng bản của máy, không đồng bộ lên kho); trên kho chưa có ghép ảnh (ảnh tải lên bị từ chối `Ảnh chụp trên kho chưa được ghép thành PDF — ghép trên máy rồi tải PDF lên kho`), chưa có báo cáo gom nhiều thôn (Bước 5 *(cả xã)* chọn nhiều thôn → `Báo cáo gom nhiều thôn chưa chạy được trên kho Drive …`) và Bước 5 chưa tự đánh dấu sổ theo dõi (bỏ qua, ghi log; đánh dấu ở trang Sổ theo dõi) — máy đang chạy local nên để sau.
- **Giao diện** (`kho_ui.tinh_trang_don_vi`): hồ sơ trong thư mục đơn vị, phần chưa OCR và chưa OCR xong (đọc `tong_ket.json` trong cùng lượt — không tải JSON hồ sơ), nhớ 60 s; tải lên (mục 8.3) và việc Bước 0 / Bước 4 chạy xong bỏ nhớ (`_VIEC_DOI`, khóa `don_vi`).
- Test: `tests/test_ocr_theo_don_vi.py` (kế hoạch; tải lên PDF rời + thư mục + ZIP vào `<đơn vị>/<Mã>/`, bộ chạy OCR 3 hồ sơ, tải thêm → chỉ kéo PDF và OCR hồ sơ mới, Sheet giữ chỉnh sửa, manifest / tong_ket ghi đè đúng file cũ, PDF rời sắp trên Drive, hồ sơ đã OCR ở phiên cũ bỏ qua, file thay cảnh báo, `--ghi-de` OCR lại cả đơn vị; hồ sơ lỗi thay PDF trên Drive rồi OCR lại không sinh `xung_dot` (thư mục dở dời vào `_cu_`); bộ chạy từ chối `--dot` khác phiên của đơn vị; cùng các trường hợp trên máy); `tests/test_ocr_lai_chua_xong.py` (RV-4: hồ sơ chưa OCR xong OCR lại qua bộ chạy kho — kéo PDF nguồn vừa thay, dời `ho_so/<Mã>/` cũ vào `_cu_`, không `xung_dot`, Sheet: dòng cũ Loại bỏ, dòng mới đánh số tiếp, dòng đã rà soát giữ; trên máy: dòng cũ đã rà soát giữ + ⚠, vẫn lỗi thì thử lại và đếm số lần, lần OCR lại lỗi hẳn / nối bảng hỏng vẫn đánh số đúng và bù dòng, Bước 5; giao diện: câu dưới các ô Bước 4 và câu kết quả — kể cả hai đơn vị cùng mã phiên bị chặn, dòng chờ `#0` đặt Loại bỏ sau lần nối bảng hỏng, hồ sơ đã OCR được bổ sung file báo rõ).

## 7. Giai đoạn 4 — nhiều máy cùng một phiên OCR

### 7.1 Bước 4 ba pha (`kho/dieu_phoi.py`)

- Drive là sự thật — mỗi hồ sơ đúng **một** kết quả, quyết định bằng dấu hoàn tất `ho_so/<Mã>/_xong.json` (dấu tạo sớm nhất thắng: tạo, chờ chỉ mục 2 s, liệt kê — như khóa); khóa thuê từng hồ sơ `<địa bàn>:phien_<mã>_hs_<Mã>` chỉ để các máy đỡ làm trùng.
- **4A tiếp nhận** (`4_ocr_processor.py --che-do tiep-nhan`, một máy, bộ chạy giữ khóa phiên OCR): tiếp nhận nguồn như OCR mới nhưng **không OCR** — đẩy `ho_so/<Mã>/*.pdf` + `manifest.json`, dựng khung Google Sheet `ra_soat` chưa có dòng (tab Hồ sơ / File bỏ qua đủ). Lần tiếp nhận trước bị ngắt trước khi đẩy (chưa có manifest trên kho) thì dùng lại khung đã có, không sinh `ra_soat_moi_…`.
- **4B nhận việc** (`--che-do ocr`; `--tham-gia` = ocr + chờ tới khi mọi hồ sơ xong + máy xong cuối tự tổng hợp — lệnh cho mọi máy):
  - bộ chạy không khóa / kéo / đẩy gì; script đọc manifest trên kho, `--workers N` luồng (mỗi luồng một phiên đăng nhập, OCR mỗi hồ sơ một tiến trình như `tat-ca`);
  - hồ sơ chưa có dấu được thử theo thứ tự băm (máy, Mã) để các máy tỏa ra;
  - mỗi hồ sơ: giành khóa → kéo PDF của hồ sơ → OCR → `_tk.json` (thống kê trang, giờ bắt đầu / kết thúc, máy, Gmail, engine) → đẩy `<Mã>.json` + `_tk.json` (không còn ảnh trang từ 07/11/2026) vào `dot/<mã>/_tam/<Mã>__<hex>/` (kiểm sha256; tên ngẫu nhiên nên từ 29/10/2026 tạo thẳng, không chờ chỉ mục, file không dò — `_tam/` vẫn tạo-đua lần đầu) → ghi dấu;
  - thắng: dời file vào `ho_so/<Mã>/` (`Kho.don_vao`: hai lượt liệt kê + một lời gọi mỗi file), thêm dòng `<Mã>#n` vào bảng rà soát (`review.them_dong_ra_soat`, bỏ ID đã có) — **người rà soát bắt đầu được ngay khi từng hồ sơ xong** — rồi đánh dấu `hoan_tat` (kèm thuộc tính `ht=1` trên file dấu — bảng điều phối của giao diện biết qua truy vấn, không tải nội dung dấu); thua: dời `_tam` của mình sang `dot/<mã>/_xung_dot/`;
  - hồ sơ còn lại đều có máy khác giữ: `--tham-gia` chờ 30 s rồi xét lại (máy kia treo → khóa hết hạn sau 10 phút → nhận), `--che-do ocr` dừng;
  - đầu mỗi vòng kiểm lại `manifest.json` (và ID thư mục phiên — `Kho.quen_thu_muc`): máy khác vừa tiếp nhận lại phiên (Ép chạy lại / `--ghi-de` lúc máy này ngủ giữa hai vòng — lúc đó không giữ khóa nên `--ghi-de` không bị chặn) → dừng "Phiên … vừa được tiếp nhận lại trên kho … — máy này dừng, không ghi vào kết quả cũ", không ghi dấu / dòng vào kết quả đã dời (rà soát 29/10);
  - hồ sơ lỗi trên máy này chỉ bỏ qua trong lần chạy đó (mã thoát 1, máy khác / lần sau làm lại); thư mục hồ sơ trên máy xóa ngay khi xong.
- **4C tổng hợp** (`--che-do tong-hop`, bộ chạy giữ khóa phiên OCR; hoặc máy `--tham-gia` xong cuối, giữ khóa trong script — máy khác đang tổng hợp thì thôi, `tong_ket.json` đã đủ thì không làm lại): tất định, chỉ đọc kho (kiểm lại ID thư mục phiên trước — kết nối vừa nhận việc có thể còn nhớ `ho_so/` đã bị dời).
  - Dấu chưa `hoan_tat` mà khóa hồ sơ còn sống → chờ máy kia làm nốt (24 × 5 s); không còn khóa → làm nốt (dời file, kể cả từ `_xung_dot/` khi tổng hợp trước đó lỡ dời `_tam` của máy mất khóa);
  - thêm dòng còn thiếu một lượt (sắp theo Mã, n);
  - `_tam` mồ côi (không dấu nào trỏ tới, hồ sơ không còn khóa sống) → `_xung_dot/`;
  - `tong_ket.json` cộng thống kê các `_tk.json` (giờ OCR = sớm nhất → muộn nhất, `ocr_engine` gộp các máy, `ghi_chu` số hồ sơ từng máy, thêm `nhieu_may: {theo_may, thieu}`) — khác `tat-ca` chỉ ở giờ và các khóa đó;
  - còn hồ sơ chưa xong thì **từ chối** ("Còn N/M hồ sơ chưa OCR xong (…)"), `--cho-phep-thieu` vẫn tổng hợp và ghi rõ phần thiếu;
  - báo ID dòng trùng nếu có (hai máy cùng làm một hồ sơ đúng lúc khóa hết hạn và chỉ mục Drive chậm quá thời gian chờ — không loại trừ tuyệt đối).
- **Sự cố**: máy treo khi OCR → khóa hết hạn, máy khác nhận; treo sau khi tải lên mà chưa ghi dấu → `_tam` mồ côi, 4C dời; treo sau khi ghi dấu → 4C làm nốt; mất khóa vì máy ngủ vẫn thử ghi dấu — dấu quyết định, kết quả thừa vào `_xung_dot/`, không trộn, không mất; dấu thua mà kho đã nhận sở hữu (job khác cùng Gmail vừa đề nghị chuyển) không bỏ vào thùng rác được → để nguyên, hồ sơ vẫn tính thua (không đếm lỗi). `_xung_dot/` chỉ để tra lại, dọn tay khi phiên đã xong.
- **Liên quan:**
  - `GiuKhoa` báo bận bằng `KhoDangGiu` (lớp con của `KhoLoi`);
  - `ingest.tim_json_ho_so` bỏ file tên bắt đầu bằng `_`;
  - Bước 4 `--phan-tich-lai` / `--chi-tao-ra-soat` và Bước 5 kéo JSON theo mẫu `[!_]*.json`;
  - trang Rà soát chế độ kho xếp dòng theo (Mã, n) vì Sheet của phiên nhiều máy nằm theo thứ tự hồ sơ xong (`ra_soat.xep_dong`, dòng thêm tay sau dòng máy của cùng hồ sơ);
  - lỗi: "Phiên … chưa tiếp nhận trên kho" (chạy `--che-do tiep-nhan` trước), "--che-do …: phiên nhiều máy chỉ chạy trên kho Drive" (chạy qua `chay_tren_kho.py`), "Còn N/M hồ sơ chưa OCR xong" (thêm máy `--tham-gia` hoặc `--cho-phep-thieu`) — xem thêm [loi-thuong-gap.md](loi-thuong-gap.md);
  - trên giao diện: mục 8.4.
- **Chạy thật 26/10/2026** (thành viên bexuandethuong001, `thu_nghiem/kho_song`, 8 PDF trắng của 6 hồ sơ, `--skip-ocr` để không gửi ảnh ra ngoài; hai "máy" là hai tiến trình bộ chạy trên THANGDZ với `GTDD_MAY=MAY_A` (`--workers 2`) và `GTDD_MAY=MAY_B`, chạy cùng lúc):
  - lần đầu (`thu_nm_2610`) mọi hồ sơ dừng ở bước cuối — **Drive tự tăng `version` của file vừa tạo sau ~5 s** (modifiedTime giữ nguyên, kiểm riêng) nên ghi `hoan_tat` có kiểm phiên bản báo trùng giả; đã bỏ kiểm phiên bản ở đó (ghi lũy đẳng) và cho Drive giả tăng version như vậy; `--che-do tong-hop` làm nốt cả 6 hồ sơ dở của phiên đó, không thêm dòng trùng;
  - lần hai (`thu_nm2_2610`): tiếp nhận đẩy 9 file + khung bảng; MAY_A 4 hồ sơ, MAY_B 2 hồ sơ trong ~2 phút, mỗi hồ sơ đúng một dấu `hoan_tat`, đủ file, bảng 6 dòng không trùng (theo thứ tự hồ sơ xong); MAY_A xong cuối tự tổng hợp (`tong_ket` 6/6, `nhieu_may.theo_may` = MAY_A 4, MAY_B 2), MAY_B thấy khóa phiên đang giữ thì thôi; `_tam`, `_xung_dot` và vùng tạm hai máy đều trống;
  - Bước 5 kéo đúng 8 file (manifest, tong_ket, 6 `<Mã>.json` — không kéo `_xong.json` / `_tk.json`), báo cáo `--tach-chua-dat` đạt kiểm công thức + bản `_xem`;
  - đo trên kho thật: mỗi hồ sơ ~50 s cho 51–60 lời gọi Drive / Sheets (25–32 truy vấn tìm kiếm, 4 lần tải lên ~3 s mỗi lần) và 5,5–7 s chờ chỉ mục — nhỏ so với OCR LLM (~1 phút/hồ sơ) và chạy song song giữa các máy; giảm được về sau (bỏ dò theo tên với file app tự tạo, gộp generateIds).
- Test: `tests/test_dieu_phoi.py` (ba "máy" luồng × 20 hồ sơ trên Drive + Sheets giả — mỗi hồ sơ đúng một dấu, đủ file, bảng không trùng dòng, `tong_ket` và bảng giống Bước 4 một máy cùng đầu vào; máy mất khóa thua vào `_xung_dot/`; tổng hợp làm nốt dấu dở, dời `_tam` mồ côi, từ chối khi thiếu rồi đủ sau khi máy khác làm nốt, chờ máy đang hoàn tất; `Kho.don_vao`; script ba chế độ: tiếp nhận + dùng lại khung, `--tham-gia` tự tổng hợp, chạy lại không làm gì thêm), kế hoạch các chế độ trong `tests/test_chay_tren_kho.py`, `xep_dong` trong `tests/test_ra_soat_core.py`. Drive giả và Sheets giả nhận từng lời gọi một lượt (khóa chung) như máy chủ thật để test nhiều luồng.

### 7.2 Sắp xếp và `--ghi-de` trên Drive, bảng `TRANG_THAI`, `tinh_trang` đọc từ kho

- **Liệt kê cả cây theo tầng** (`Kho.liet_ke(de_quy=True)`): mỗi tầng một truy vấn `('a' in parents or 'b' in parents …)` cho tối đa 40 thư mục thay vì một truy vấn mỗi thư mục — cùng kết quả, cùng thứ tự; kéo `ho_so/` ở Bước 5, sắp xếp, `tinh_trang` đều đi qua đây.
- **Sắp xếp hồ sơ quét ngay trên kho** (`kho/sap_xep.py`; Bước 0 `--sap-xep`, Bước 4 mặc định sắp nguồn):
  - trước đây bộ chạy chỉ sắp bản kéo về vùng tạm nên cây trên kho vẫn lộn xộn;
  - nay kế hoạch tính một lần (`ingest.ke_hoach_sap_xep`, thuần, dùng chung cho máy và kho) rồi dời bằng Drive (giữ ID, không tải lại, so trùng bằng md5Checksum), giữ khóa `<địa bàn>:sap_xep_<thư mục>`; bản trên máy sắp theo cùng kế hoạch;
  - máy khác đang sắp cùng bộ → Bước 0 báo ✗, Bước 4 dừng;
  - khóa không chặn người tải thẳng lên qua web / Google Drive: 29/10/2026 tài khoản kho kéo thả cả cây `<Mã>/` (305 thư mục) vào `ho_so_quet/` đúng lúc Bước 0 đang dời PDF rời — file Bước 0 dời vào `<Mã>/` và file họ tải rơi vào cùng thư mục thành hai bản cùng tên (đọc lấy bản tạo sớm). Nay có file phải dời mà cây có file/thư mục tạo chưa quá 5 phút (`VUA_TAI_LEN`, theo giờ Drive) không mang `gm` của máy này (tải trên web không có `gm`, app máy khác mang `gm` máy đó) → ✗ nêu số mục, file mới nhất, ai tải, giờ chạy lại được; file app máy này vừa tải không tính;
  - đích hay nguồn đổi giữa lúc dời → dừng, báo `Dừng sắp xếp sau N/M file đã dời: …`: N file đầu đã nằm trong `<Mã>/` trên kho, bản trên máy chưa sắp (Bước 0 không đẩy gì lên, Bước 4 dừng);
  - bản trùng tên còn lại sau những lần như vậy: Bước 0 mục [3] báo ⚠ kèm đường dẫn (mục 3 ở trên).
- **Bước 4 `--ghi-de` trên kho** (`dieu_phoi.chuyen_ket_qua_cu`, script làm sau khi đã kiểm nguồn, lúc bộ chạy giữ khóa phiên OCR):
  - dời `ho_so/`, manifest, tong_ket, bảng `ra_soat*`, `bao_cao/`, `danh_gia/`, `log/`, `_tam/`, `_xung_dot/` vào `dot/<mã>/_cu_<giờ>/` bằng di chuyển Drive (giữ ID, quyền, lịch sử; không xóa, không tải); bảng rà soát Google Sheet đổi tên `<tên> (cũ <giờ>)`; không đụng `phan_loai/`, `bieu_mau/`;
  - còn máy đang OCR hồ sơ của phiên (khóa `_hs_` còn hạn — `khoa.xem_khoa_tien_to`, một lượt liệt kê `_he_thong/khoa`) → từ chối, nêu hồ sơ và máy; máy `--tham-gia` đang ngủ giữa hai vòng không giữ khóa nên không chặn được — khi tỉnh nó tự dừng (mục 7.1, 4B); lỗi giữa chừng → dời ngược phần đã dời;
  - dùng được với `--che-do tiep-nhan` (tiếp nhận lại phiên nhiều máy từ đầu);
  - giao diện: "Ép chạy lại" ở chế độ kho luôn truyền `--ghi-de` (kết quả cũ nằm trên kho, không ở `data/` trên máy).
- **Bảng `TRANG_THAI`** (`kho/trang_thai.py`, Google Sheet `<tinh>/<phuong>/TRANG_THAI`, tab `Trạng thái`):
  - mỗi phiên một dòng — Mã phiên, TDP, Bước 1–5 (chữ ngắn + giờ), Số hồ sơ, Hồ sơ xong, Bảng rà soát (link), Cập nhật lúc, Máy, Người; mọi cột là cột máy;
  - bộ chạy ghi sau mỗi bước có mã phiên, lúc còn giữ khóa (Bước 2 lấy mã phiên từ `--input kho:dot/<mã>/…`); cột Bước 4 theo dữ liệu trên kho (`dieu_phoi.tom_tat`: `đã tiếp nhận`, `OCR x/y`, `tổng hợp, thiếu N`, `xong`), lần chạy lỗi chỉ ghi thêm "lần chạy cuối lỗi (mã N)"; các bước khác `xong` / `lỗi (mã N)`;
  - hai máy tạo bảng cùng lúc → bản tạo sớm nhất thắng (như khóa), bản thua vào thùng rác;
  - thêm dòng phiên mới trong **khóa ngắn `<địa bàn>:trang_thai`** (người dùng chốt 29/10/2026, rà soát T3-204a): ghi dòng đã có không cần khóa; phiên chưa có dòng thì giành khóa (thuê 60 s, không nhịp tim; máy khác đang giữ → thử lại mỗi 3 s, tối đa 75 s — hơn hạn thuê nên khóa của máy treo hết hạn trong lúc chờ), đọc lại bảng trong khóa: máy khác vừa thêm dòng phiên đó thì ghi vào dòng của nó, chưa có mới `values.append` — hai máy cùng thêm một phiên ra đúng một dòng. Chờ quá 75 s → `<Gmail> (<máy>) đang thêm dòng vào bảng TRANG_THAI quá 75 giây — chưa thêm dòng phiên …; lần ghi sau … sẽ thêm` (bộ chạy chỉ in ⚠). Không tự xóa dòng: bảng đã có hai dòng cùng Mã phiên (bản trước khóa, người thêm tay) thì lần ghi sau ghi vào dòng đầu và cảnh báo (xóa dòng thừa trên Sheet), không bị từ chối mãi;
  - chỉ là chỉ mục để xem nhanh — sự thật vẫn là file trên kho; ghi lỗi / xung đột / cảnh báo chỉ in ⚠ "Bảng TRANG_THAI: phiên …, Bước …: <lý do>" (không in ✓), không làm hỏng bước.
- **`tinh_trang.py` đọc từ kho** (`KHO_BACKEND=drive`; tình trạng toàn trình nói chung: [cac-buoc.md](cac-buoc.md) mục 8):
  - nguồn đọc tách khỏi các bước (`NguonMay` như trước; `NguonKho` — mỗi thư mục liệt kê một lần, JSON vào bộ nhớ, bảng Google Sheet đọc giá trị qua API, bỏ bản `_xem` của báo cáo);
  - cùng dữ liệu thì báo cáo trên kho giống hệt trên máy (test so từng dòng), thêm tiến độ phiên nhiều máy chưa tổng hợp ("đang OCR nhiều máy: x/y hồ sơ xong");
  - ghi lên kho `_he_thong/tinh_trang/TINH_TRANG_<giờ>.md` rồi đề nghị chuyển sở hữu;
  - `--dung-lai-chi-muc` dựng lại bảng `TRANG_THAI` từ chính số liệu đó (cột Bước 2 — sổ chung của địa bàn — giữ nguyên); đọc bảng lúc bắt đầu dựng và ghi với kỳ vọng theo bản đó (`trang_thai.ghi(truoc=…)`): ô bộ chạy ghi trong lúc dựng (mới hơn ảnh chụp) được giữ, in "⚠ Giữ N ô bộ chạy vừa ghi trong lúc dựng";
  - đếm đơn Bước 3 không còn tính thư mục `_xlsx_cu/` là TDP (từ 16/11/2026 `tinh_trang` không còn dòng Bước 3).
- **Chạy thật 26/10/2026** (`thu_nghiem/kho_song`, PDF trắng, `--skip-ocr`):
  - liệt kê theo tầng trên Drive thật ra đúng như liệt kê từng thư mục (51 mục, 3 truy vấn trong 1,8 s thay 14 truy vấn trong 7,1 s);
  - Bước 0 `--luong ocr --incoming kho:dau_vao/ho_so_quet/thu_sap_xep --sap-xep` qua bộ chạy dời 3 PDF rời vào `HS7/`, `HS8/` ngay trên kho, ID giữ nguyên;
  - Bước 4 `--ghi-de` phiên `thu_nm3_2610` khi "máy B" giữ khóa hồ sơ HS9 → từ chối, không đụng gì; thả khóa → `_tam`, `ho_so`, manifest, `ra_soat` (thành `ra_soat (cũ 20261026_233639)`), tong_ket vào `_cu_20261026_233639/`, OCR lại, đẩy "9 tạo, 1 tạo lại", `TRANG_THAI` ghi `xong`, 2/2 hồ sơ;
  - `KHO_BACKEND=drive tinh_trang.py --dung-lai-chi-muc` đọc 5 phiên trên kho trong 66 s, ghi báo cáo lên `_he_thong/tinh_trang/`, dựng lại `TRANG_THAI` 5 dòng.
- Test: `tests/test_kho_phien.py` (liệt kê cả cây mỗi tầng một truy vấn; sắp xếp trên kho ra đúng như trên máy, giữ ID, trùng / khác nội dung, chạy lại không dời; Bước 0 `--sap-xep` trong bộ chạy dời trên kho và báo khi máy khác đang sắp; `--ghi-de` dời đủ mục, giữ ID, đổi tên bảng, không đụng `phan_loai`, từ chối khi máy khác đang OCR, dời ngược khi lỗi; Bước 4 qua script: từ chối khi thiếu `--ghi-de`, `--ghi-de` + sắp nguồn trên kho, `tiep-nhan --ghi-de`; `TRANG_THAI` qua bộ chạy, Bước 4 theo tiến độ, hai máy tạo cùng lúc; `tinh_trang` trên kho giống trên máy, tiến độ nhiều máy, `--dung-lai-chi-muc`, `main()` chế độ kho).

## 8. Giai đoạn 5 — giao diện chế độ kho

`ui/core/kho_ui.py` (máy chủ giao diện gọi qua `ui/api/kho.py` — `KhoFacade` — và các router); bật bằng `KHO_BACKEND=drive` trước khi mở `chay_giao_dien.bat`. Giao diện nói chung (trang Chạy bước, Rà soát, Sổ theo dõi, thanh bên): [giao-dien.md](giao-dien.md).

### 8.1 Thanh bên, khối ☁ Kho Drive (`KhoiKhoDrive.vue`, số liệu `kho_ui.tom_tat` qua `/api/kho/*`)

- Chưa đăng nhập → nút **Đăng nhập Google** chạy `kho_dang_nhap.py` ở tiến trình riêng (trang Google mở trong trình duyệt của máy, thanh bên chờ, có nút *Hủy đăng nhập*) và mọi trang trừ Hỏi đáp chỉ nhắc đăng nhập. Tiến trình đăng nhập giữ ở mức máy chủ giao diện (`kho_ui._dang_nhap`), không theo phiên trình duyệt: F5 hay mở tab mới lúc đang chờ vẫn thấy "Đang chờ…" và Hủy được, không mở thêm tiến trình / tab Google thứ hai (trước 29/10/2026 phiên mới lại hiện nút, bấm thì tiến trình cũ mồ côi chờ mãi — rà soát T5-105 / T5-204). Kết quả lần đăng nhập vừa xong thì theo phiên đọc được nó: câu `Đăng nhập không xong: …` chỉ hiện ở tab đó và F5 là hết (rà soát RV-7). Tiến trình đăng nhập chưa có hạn chờ: tab Google bị đóng thì bấm *Hủy đăng nhập* rồi đăng nhập lại.
- Đã đăng nhập:
  - Gmail + nút đăng xuất (biểu tượng);
  - thanh dung lượng Gmail của mình và của kho (bản ghi `_he_thong/dung_luong.json` của máy quản trị — cảnh báo ≥ 80 %, chặn ≥ 95 %, bản ghi cũ → "Việc nền kho không cập nhật từ …"; bản ghi lạ dạng — máy quản trị chạy bản mã khác, sửa tay, JSON cụt — → cảnh báo vàng "Không đọc được số liệu dung lượng kho — báo quản trị; …", thanh bên vẽ tiếp, 29/10/2026 — trước đó mọi trang của mọi máy thành viên vỡ. `dung_luong.doc_ban_ghi_kho` bỏ trường lạ (máy quản trị chạy mã mới hơn thêm trường: số liệu vẫn dùng được), bản ghi JSON cụt / thiếu trường / sai kiểu / `luc` khác dạng → `BanGhiHong` (một `KhoLoi`): thanh bên cảnh báo, Bước 0 ⚠ cùng câu, bộ chạy không chặn đẩy — rà soát RV-1, trước đó mọi bước chế độ kho vỡ lúc đẩy);
  - số file của mình chờ kho nhận sở hữu;
  - **Khóa máy này đang giữ** + nút *Giải phóng khóa của máy này* (`khoa.khoa_cua_may`, `giai_phong_cua_may` — sau khi bấm Dừng, khỏi chờ 10 phút; khóa của lần chạy còn sống ở dòng lệnh trên máy được giữ lại, toast nêu số khóa giữ; lỗi kho lúc bấm → "Không giải phóng được khóa: … — kiểm mạng rồi bấm lại…", không traceback);
  - lần chạy trên máy chưa đẩy xong + nút *⬆ Đẩy tiếp lên kho* (`chay_tren_kho.py --tiep-tuc`; lần chạy còn sống — đang chạy từ giao diện hay ở dòng lệnh, ví dụ Bước 4 `--tham-gia` — không đếm, bộ chạy cũng bỏ qua; rà soát T4-210; runner bận vì tab khác vừa chạy việc → máy chủ từ chối 423 "Đang chạy: …", không chạy gì);
  - *Mở địa bàn trên Drive*;
  - số liệu nhớ kiểu nền 30 s (mục 8.10): quá hạn thì lần đọc đó dùng bản cũ và một luồng nền đọc lại, lần sau đã mới — không hẹn giờ (đứng yên lâu thì lượt đầu vẫn là bản cũ), không chặn trang; lần đầu đọc ngay, bốn nhánh song song.
- Lỗi kho / đăng nhập hết hạn (app đang ở chế độ thử: 7 ngày) → câu lỗi + nút *Đăng nhập lại*.
- Giờ trên giao diện: mốc giờ của Drive (`modifiedTime`, `createdTime`), của khóa (`het_han`) và của bản ghi dung lượng (`luc`) là UTC (đuôi `Z`); mọi chỗ hiện cho người xem đổi sang giờ máy `dd/mm/yyyy HH:MM` bằng một hàm chung `ui/core/tien_trinh.gio_may` — khối *Khóa máy này đang giữ* ("hết hạn …"), "Việc nền kho không cập nhật từ …", dòng "sửa …" của tab Báo cáo ngày, trang Quản trị (nhóm Kho Drive) (cột *Tạo lúc*, *Hết hạn*, dung lượng ghi lần cuối) và giờ gửi yêu cầu địa bàn; bảng điều phối Bước 4 chỉ ghi `HH:MM` (29/10/2026, rà soát T6-105; trước đó vài chỗ cắt thẳng chuỗi UTC — lệch 7 giờ, có khi khác ngày — cạnh chỗ đã đổi giờ máy hay ghi "(UTC)").
- Đăng nhập không xong: thanh bên hiện dòng `✗ …` cuối của `kho_dang_nhap.py` — script bắt cả lỗi ngoài `KhoLoi` (bấm Hủy trên trang Google → `AccessDeniedError`, thiếu quyền → `Scope has changed`, mất mạng lúc đổi mã) thành một câu tiếng Việt; không có dòng ✗ (chết lúc khởi động) → "lỗi chương trình" + nút *Chi tiết* mở toàn bộ output (29/10/2026; trước đó in nguyên dòng cuối traceback).
- Kết nối theo đăng nhập: `kho_ui.ket_noi` và kết nối riêng của trang Sổ theo dõi, Rà soát OCR, Bản đồ nhớ theo `kho_ui.moc_dang_nhap()` (mtime file token `nguoi`) — đăng xuất, đổi Gmail, đăng nhập lại (kể cả bằng `kho_dang_nhap.py` ngoài app) thì lượt kế tiếp các trang dùng kết nối mới; trước 29/10/2026 các trang giữ kết nối của Gmail trước tới 30 phút (đọc / ghi và `_NHAT_KY` sai người, vừa đăng nhập lại vẫn báo token hết hiệu lực). Kết nối của ba trang còn khóa theo `id(kho.kho.Kho)` đang nạp: sửa code + F5 mở kết nối bằng lớp mới (trước đó trang Rà soát vỡ pickle `TepKho` như trang Bản đồ ở mục 8.8).
- Ô **Địa bàn** = địa bàn Gmail này được chia sẻ (`Kho.liet_ke_dia_ban`) — liệt kê lỗi → "Không đọc được danh sách địa bàn: …" (không nói nhầm "chưa được chia sẻ"); địa bàn đang làm không có trong danh sách (đổi Gmail, bị thu quyền) → "Gmail này chưa được chia sẻ địa bàn <xã> — …" dưới ô và thân trang dừng ở lời nhắc đó (29/10/2026); nút ＋ Thêm địa bàn: máy quản trị tạo luôn trên kho và chia sẻ, máy thành viên nhận lệnh nhờ quản trị (`kho_chia_se.py --tao "<Tỉnh>/<Phường>"` rồi `--them-nguoi <Gmail> <tinh>/<phuong>`).

### 8.2 Ô chọn đọc từ kho, câu đếm hồ sơ Bước 4, dải pha, Tải về

- **Ô chọn đọc từ kho** (`paths.list_raw_excel` / `tinh_trang_don_vi` / `list_dot` / `list_ra_soat`, `tien_trinh.trang_thai_dot` gọi sang `kho_ui` khi `KHO_BACKEND=drive`):
  - liệt kê Excel TDP, hồ sơ của đơn vị OCR (`kho_ui.tinh_trang_don_vi` → `config.tinh_trang_don_vi(kho=…)`: một lượt liệt kê cây `dau_vao/ho_so_quet/<đơn vị>/` + `config.ho_so_da_ocr` theo lô — mục 6.6; 29/10/2026 thay danh sách nguồn / bộ / ZIP và số PDF của ô chọn nguồn đã gỡ), phiên + trạng thái thanh bước + TDP (ba lượt liệt kê cho cả địa bàn — `Kho.liet_ke_nhieu`, một truy vấn cho tối đa 40 thư mục), bảng rà soát của phiên;
  - trả đường dẫn "ảo" trong cây `data/` nên `commands.build_argv` đổi thành `kho:…` như với file thật; ô chọn chỉ hiện tên ngắn (dòng `☁ kho:<đường dẫn>` dưới ô bỏ 03/11/2026);
  - nhớ 60 s; nút **↻ Đọc lại kho** ở góc trên trái trang Chạy bước (dòng "Địa bàn … ☁ kho Drive" bên cạnh bỏ 03/11/2026; `kho_ui.doc_lai`: mọi danh sách; số liệu thanh bên đọc lại ở nền); việc chạy xong bỏ nhớ đúng phần việc đó đổi, trước khi vẽ thanh bên (mục 8.10);
  - lỗi kho (mất mạng…) → danh sách rỗng + một dòng lỗi đầu trang, trang không vỡ; các trang tự đọc kho (Sổ theo dõi, Rà soát OCR) bọc mọi lời đọc của lượt — kết nối, liệt kê, đọc Sheet, ảnh trang — trong `except KhoLoi` → một câu "Không đọc được … — kiểm mạng rồi tải lại trang (F5)…" (29/10/2026; trước đó lỗi lúc đọc Sheet / ảnh ra traceback).
- Bước 4 *OCR mới*: câu dưới các ô "Đơn vị có N hồ sơ, M đã OCR — lần này OCR K hồ sơ chưa OCR" (có hồ sơ chưa OCR xong: "… M đã OCR (C chưa OCR xong) — lần này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại") = `commands.cau_don_vi` trên `kho_ui.tinh_trang_don_vi` (đọc trên kho, nhớ 60 s); máy không gọi được model OCR → nút Chạy khóa như chế độ máy (`commands.ket_noi_ocr`). Khung **Sẵn sàng?** xét trên kho (`kho_ui.readiness`: đăng nhập, quyền sửa địa bàn, Excel trên kho, hồ sơ của đơn vị, model OCR; `commands.dong_dung_luong_kho`: kho ≥ 95 %) bỏ 03/11/2026 theo yêu cầu người dùng: chưa đăng nhập / Gmail không được chia sẻ địa bàn thì máy chủ vẫn chặn trang (cổng ngữ cảnh — mục 8.1), chỉ có quyền xem hay kho ≥ 95 % thì bộ chạy báo khi chạy (thanh bên vẫn báo *Kho gần đầy*; bộ chạy không đẩy — mục 4.5). Dòng bộ chuẩn chấm OCR đã bỏ cùng chế độ chấm điểm (29/10/2026).
- Bước 1 chọn lại phiên đã có kết quả Bước 1 trên kho → cảnh báo "sẽ bị ghi đè" như chế độ máy (`data/` trên máy trống nên `kho_ui.co_ket_qua_buoc1` hỏi thẳng kho cho đúng phiên đó — không theo danh sách phiên — nhớ 60 s; trước 29/10/2026 chỉ 5 s, mỗi lượt vẽ ở Bước 1 thêm 2–4 lời gọi). Lúc bấm **▶ Chạy** Bước 1 mà trình duyệt chưa thấy cảnh báo ghi đè của phiên đó (yêu cầu chạy gửi kèm `da_thay_ghi_de` = mã phiên đã thấy cảnh báo — rà soát RV-2 của Đợt A), máy chủ bỏ nhớ và kiểm lại thẳng kho (`ui/api/chay_buoc.py`, `kho_ui.quen_buoc1`): máy khác vừa chạy Bước 1 cùng mã phiên → 409 `ghi_de_buoc1` "Mã phiên "…" đã có kết quả Bước 1 trên kho — sẽ bị ghi đè; nên dùng mã mới (máy khác vừa chạy Bước 1 phiên này) — chưa chạy; kiểm lại rồi bấm ▶ Chạy lần nữa nếu vẫn muốn ghi đè.", không chạy; bấm lần nữa (cảnh báo đã hiện) thì chạy như trước.
- **Đang chạy:** khung tiến độ thêm dải pha `✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm` (`tien_trinh.doc_tien_do(…, kho=True)` khi argv của việc là `chay_tren_kho.py`, `thanh_pha_kho`):
  - pha đọc từ dòng mốc cuối của bộ chạy — `[kho] Chạy …` → kéo, `✓ Kéo về N file` → chạy, `Script xong` → đẩy, `✓ Đẩy lên:` → kiểm, `✓ Kiểm trên kho: khớp` → dọn (TRANG_THAI, đề nghị chuyển sở hữu, xóa vùng tạm);
  - 400 dòng log cuối không còn dòng mốc nào (script in nhiều) thì coi là đang chạy script;
  - ngoài pha chạy, tiêu đề khung ghi việc của bộ chạy, thanh i/N và pha cuối của script không vẽ — `doc_tien_do` vẫn giữ i/N từ đoạn log nên nếu vẽ sẽ thấy "N / N hồ sơ" trong lúc còn đang đẩy / kiểm (trước 27/10/2026 lúc kéo / đẩy / kiểm trên kho vẫn hiện pha cuối của script, Bước 4 đứng ở N/N).
- **Việc xong** có nút **Mở trên Drive** và **⬇ Tải về** thay *Mở thư mục* (`kho_ui.tai_ve`):
  - nút gọi `GET /api/<trang>/tai-ve-ket-qua` (`ui/api/chay_buoc.tai_ve`): máy chủ chỉ đọc kho lúc bấm — hiện trang không tốn lượt gọi Drive;
  - kết quả là file (Bước 1, 2, 4) → `Kho.doc_bytes` (Google Sheet xuất xlsx); Bước 1 tải về tên `<phường/xã> phân loại đất.xlsx` như tên Sheet (`config.ten_phan_loai`, TDP của phiên lấy ở danh sách phiên đã nhớ `kho_ui.ds_phien` — 30/10/2026), tên khác giữ tên logic;
  - thư mục (Bước 5 `bao_cao/`; trước 16/11/2026 cả `bieu_mau/` của Bước 3) → `<phiên>_<thư mục>.zip` nén trong RAM, mỗi file một `doc_bytes` (tuần tự như bộ chạy kéo), bỏ thư mục con `_…` (đơn cũ `_cu_<giờ>/`, `_xlsx_cu/`) và bản xem `<tên>_xem.xlsx`; không ghi file tạm;
  - lỗi kho lúc tải → thông báo nổi đỏ với câu lỗi kho tiếng Việt (502 `loi_kho` / 401 `chua_dang_nhap_kho` — `ui/api/loi.py`); trước 11/2026 giao diện Streamlit chỉ hiện chữ cố định "Failed to generate file for download".
- Các dòng kết quả sau ✅ của script (`tien_trinh.tom_tat_log`, hiện dưới khung xong) in đường dẫn trong vùng tạm đã xóa → `kho_ui.bo_vung_tam` đổi `<gốc vùng tạm>\<máy>\<job>\data\<đường dẫn>` thành `` `<đường dẫn logic>` `` (dấu `\` → `/`, cắt ở khoảng trắng), giữ số đơn / số dòng.
- Log của lần chạy vẫn ở máy (`data/_he_thong/log_giao_dien/`, nút *⬇ Tải log (.txt)*).

### 8.3 Tải lên từ trình duyệt (`kho_ui.tai_len_excel` / `tai_len_ho_so`)

- Khung *⬆ Tải Excel TDP từ máy này lên kho* ở Bước 0–1 trang Excel, nút menu 📎 (*Tải lên kho hồ sơ đơn vị …*) ở Bước 4 (*OCR mới*) trang OCR (dòng Chọn File — nhiều PDF / ZIP — và Chọn Thư mục, `Uploader.vue` kiểu `menu`, chọn xong là tải, gửi `POST /api/luong-ocr/tai-len-ho-so` qua `ui/api/tai_len.py` — [giao-dien.md](giao-dien.md) mục 3.7; không còn ô tên bộ); khung Excel tự mở khi kho chưa có gì:
  - Excel → `dau_vao/excel/`;
  - hồ sơ quét (OCR theo đơn vị, 29/10/2026 — `kho_ui.tai_len_ho_so(don_vi, tep)`) → thẳng `dau_vao/ho_so_quet/<đơn vị>/<Mã>/<tên đầy đủ>` (khỏi sắp xếp lại; tải thêm bao nhiêu lần cũng vào đây), theo `ingest.tep_tai_len` / `ingest.dich_tai_len` dùng chung với chế độ máy (`ingest.luu_tai_len` ghi vào `config.thu_muc_nguon_ocr(đơn vị)`): PDF tên đúng cú pháp `<Mã> - GCN.pdf` / `<Mã> - GT.pdf` (khoảng trắng quanh "-" tùy ý, có hậu tố ghi chú); file trong thư mục — tên mang đường dẫn tương đối khi chọn cả thư mục bằng dòng Chọn Thư mục của nút 📎 (trình duyệt gửi `webkitRelativePath` trong trường `duong_dan`, ví dụ `Đợt 1/CV 300012/GCN.pdf`; thư mục trung gian bị bỏ, hồ sơ luôn nằm ngay dưới thư mục đơn vị; chọn từng file thì chỉ có tên file — file chỉ tên loại bị từ chối với lý do riêng "… không có thư mục <Mã>/ chứa nó — kéo thả thư mục KHÔNG giữ tên thư mục, hãy chọn cả thư mục bằng nút 📎 → Chọn Thư mục…", rà soát RV-5) — tên đủ cú pháp lấy mã theo tên file, tên chỉ loại (`GCN*.pdf` / `GT*.pdf`) lấy mã theo thư mục chứa nó; lẫn lộn PDF rời và thư mục; ZIP được kiểm (`ingest.check_zip`: đường dẫn tuyệt đối, `..`, symlink, quá lớn, zip bomb) rồi mở trong bộ nhớ, từng PDF bên trong theo cùng quy tắc (ZIP hỏng / bị từ chối / ZIP lồng ZIP báo lý do); tên sai, file ẩn (`._…`) bị từ chối kèm lý do; tên đơn vị sai → `ValueError` (`config.loi_don_vi`). Thư mục đơn vị và `<Mã>/` dùng chung nhiều lần, nhiều máy: tạo-đua (`Kho.tai_len` tạo thư mục cha);
  - loại khác → "chỉ nhận PDF hoặc ZIP";
  - tên đã có trên kho → không đè: cùng nội dung (md5 Drive) → "đã có file này trên kho (cùng nội dung) — bỏ qua", khác → "đã có file cùng tên KHÁC nội dung trên kho — không đè; đổi tên (hậu tố ghi chú, ví dụ "_2") rồi tải lại" (Excel: "đổi tên rồi tải lại");
  - **tên chỉ khác hoa/thường** với file đã có (`dinh_danh.khoa_so_sanh`, so với một lượt liệt kê thư mục đích — `kho_ui._theo_ten_da_co`) → từ chối "đã có <tên> trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại", kể cả hai file như vậy trong cùng một lần tải; thư mục bộ / hồ sơ chỉ khác hoa/thường (`bo1` / `BO1`, `HS1/` / `hs1/`) thì dùng thư mục đã có. Lý do: kho phân biệt hoa/thường (`gp` băm tên), vùng tạm Windows của bộ chạy thì không — trước 29/10/2026 `HS1-GCN.pdf` và `hs1-GCN.pdf` thành hai file, kéo về thì bản sau đè bản trước, Bước 4 chỉ còn một hồ sơ, không cảnh báo (rà soát T7-105). Excel và .dgn (`tai_len_dgn`: cùng tên đúng chữ vẫn thay file cũ) cùng quy tắc. Dữ liệu đã lỡ có hai bản: `dong_bo.keo` báo `KhoLoi` "Trên kho có file chỉ khác hoa/thường, kéo về máy sẽ đè nhau: … và …" trước khi tải.
- Kho đã dùng ≥ 95 % (bản ghi dung lượng còn mới, tính cả file sắp tải — mục 4.5) → không tải file nào: 507 `kho_gan_day` "Không tải lên kho được: Kho gần đầy … KHÔNG đẩy (kho từ 95%); chưa tải file nào lên — quản trị dọn xong thì tải lại" (cả lần tải bị từ chối — kho đầy, tên đơn vị sai — báo đỏ dưới nút tải (`ui/api/tai_len.loi_luu`); Excel: từng file bị từ chối vàng; hồ sơ quét: một khung xanh "Đã nhận N file của H hồ sơ …" + một khung vàng liệt kê file bỏ qua kèm lý do).
- Tải xong danh sách đọc lại ngay (hồ sơ quét: bỏ nhớ `('don_vi',)`); ô chọn Excel bắt buộc đang trống (kho chưa có file lúc mở trang) hoặc trỏ tới file không còn thì về file đầu.
- Giới hạn mỗi yêu cầu tải lên 1 GB và 400 file (`ui/api/tai_len.GIOI_HAN_BYTE` / `TOI_DA_FILE`, bằng `maxUploadSize` của giao diện Streamlit cũ); trình duyệt tự chia lô lớn hơn (`src/api/tai-len.ts`). File lớn nằm trên đĩa tạm của máy chủ (Starlette), chế độ máy đọc từng file khi ghi — không giữ cả lô trong RAM; chế độ kho đọc vào bộ nhớ từng lô để đẩy lên Drive. Ô tải .dgn của mục Bộ bản đồ (trang Quản trị, `POST /api/quan-tri-ban-do/tai-len`) dùng cùng cách. (Trước 11/2026 Streamlit giữ bytes tới khi đóng tab nên phải gọi `kho_ui.bo_file_tai_len` sau khi đẩy — rà soát T9-204 / RV-5, 29/10/2026.)

### 8.4 Bước 4 trên giao diện: OCR theo đơn vị (nhiều máy và bảng điều phối đã gỡ 29/10/2026)

- Từ 29/10/2026 (người dùng chốt) Bước 4 trên giao diện — cả chế độ máy lẫn kho — chỉ có *OCR mới* (theo đơn vị: `4_ocr_processor.py --don-vi <tên>`, bộ chạy `--buoc 4 --dot ocr_<…>`, kế hoạch mục 6.6) và *Chỉ tạo lại bảng rà soát*; chi tiết trang ở [giao-dien.md](giao-dien.md) mục 3.7.
- Đã gỡ khỏi giao diện: ô **Chế độ** *Tiếp nhận cho nhiều máy* / *Tham gia OCR phiên đang chạy* / *Tổng hợp phiên nhiều máy*, *Chấm điểm theo bộ chuẩn*, bảng điều phối (`kho_ui.dieu_phoi`, tự làm mới 5 s) và dòng bộ chuẩn ở Sẵn sàng? (`kho_ui.co_bo_chuan`). **Giữ** ở dòng lệnh, kèm test: `--che-do tiep-nhan|ocr|tong-hop`, `--tham-gia`, `--cho-phep-thieu` (mục 7), `kho/dieu_phoi.py` (kể cả `bang_dieu_phoi` — xong = dấu đã `hoan_tat` theo thuộc tính `ht`, dấu chưa hoàn tất và khóa hồ sơ còn sống = đang làm; `tests/test_giao_dien_kho.py::test_bang_dieu_phoi`, `tests/test_rs_kho.py::TestC5aGiaoDienDieuPhoi`), chấm điểm `chay_tren_kho.py --buoc danh_gia` (mục 6.4).

### 8.5 Chạy thật 27/10/2026

`thu_nghiem/kho_song`, Gmail thành viên bexuandethuong001, giao diện thứ hai ở cổng 8503 — cấu hình `giao-dien-kho` trong `.claude/launch.json`, `GTDD_MAY=MAY_UI`:

- thanh bên hiện Gmail, dung lượng mình và kho, nút Mở địa bàn; trang Excel liệt kê Excel TDP trên kho, lệnh `--moi "kho:dau_vao/excel/…"`; trang OCR liệt kê 3 bộ hồ sơ trên kho, đếm 14 PDF;
- *Tiếp nhận cho nhiều máy* phiên `thu_ui_2710` bấm từ giao diện: 6 hồ sơ (PDF trắng), đẩy 9 file, kiểm khớp, `TRANG_THAI`, đề nghị chuyển 20 file/thư mục — thanh bên hiện "20 file của bạn chờ kho nhận sở hữu";
- một "máy" khác (`MAY_CLI`, dòng lệnh `--tham-gia --skip-ocr --workers 2`) làm cả 6 hồ sơ trong 2,9 phút rồi tự tổng hợp; bảng điều phối trên giao diện tự chạy 0/6 → 2 đang làm → 6/6 kèm tên máy;
- đọc lại kho thì thanh bước thành ✓ và chế độ Tham gia không còn phiên nào; vùng tạm hai máy trống.

### 8.6 Test giao diện chế độ kho

- `tests/test_giao_dien_kho.py` (lớp `kho_ui`, Drive + Sheets giả, Gmail giả đã đăng nhập):
  - tải Excel / PDF / ZIP lên rồi chọn được và lệnh `kho:…` đúng, tên sai và trùng không đè;
  - hồ sơ của đơn vị trên kho: thư mục `<Mã>/` chỉ tên loại tính theo mã thư mục, ZIP đặt thẳng qua web được biết là sẽ bị bỏ qua, câu dưới các ô Bước 4 (`commands.cau_don_vi`) đếm đúng;
  - phiên + trạng thái + bảng rà soát trong ≤ 3 lượt liệt kê;
  - lỗi kho (chưa đăng nhập) không vỡ: danh sách rỗng + câu lỗi;
  - cảnh báo ghi đè Bước 1 khi phiên đã có kết quả trên kho, kể cả khi danh sách phiên đang nhớ còn cũ;
  - lệnh Bước 0 / Bước 4 theo đơn vị qua bộ chạy (`--don-vi`, `--dot ocr_<…>` cho bộ chạy, `--ghi-de` khi ép, *Chỉ tạo lại bảng rà soát* với phiên cũ theo ngày);
  - `kho/dieu_phoi.bang_dieu_phoi` xong / đang làm / chưa — dấu chưa hoàn tất là đang làm, dấu cũ không thuộc tính `ht` đọc nội dung một lần (hàm giữ cho dòng lệnh, giao diện đã gỡ bảng);
  - **⬇ Tải về** — một bảng thì tải đúng file, `bao_cao/` bỏ bản `_xem`, không gọi `Kho.tai_ve` (ghi đĩa); Bước 1 tải về tên `<phường/xã> phân loại đất.xlsx`;
  - bộ bản đồ trên kho sửa từ bản mới nhất, tải .dgn thay file cùng tên.
- Test API của giao diện ở chế độ kho (`tests/api/`, Drive giả qua fixture `kg` của `test_giao_dien_kho.py`): `test_api_kho.py` (khối Kho Drive: tóm tắt, đăng nhập một tiến trình theo mã lượt, Giải phóng khóa / đăng xuất bị khóa khi đang chạy việc, ⬆ Đẩy tiếp, thành viên gửi yêu cầu địa bàn, quản trị tạo địa bàn trên kho, bản phát hành không là quản trị), `test_api_luong_kho.py` (tải Excel / hồ sơ lên kho không đè, lọc đuôi, kho đầy từ chối cả lần tải, lệnh bọc bộ chạy, chốt ghi đè Bước 1, kết quả Mở trên Drive + ⬇ Tải về, lỗi kho hiện đúng câu, bộ hỏi việc định kỳ không gọi Drive), `test_api_quan_tri_kho.py`.
- `tests/test_tien_trinh.py` (pha của bộ chạy kho, dòng mốc trôi khỏi đoạn log).
- `tests/test_chay_tren_kho.py` (log thật của bộ chạy → đủ bốn pha đúng thứ tự rồi dọn; Bước 1 thật chạy trong vùng tạm → dòng kết quả đổi sang đường dẫn kho, dòng số liệu giữ nguyên).

### 8.7 Sau giai đoạn 6

- Trang Bản đồ đọc bộ, tờ và kết quả Bước 1 từ kho ([giao-dien.md](giao-dien.md) mục 6; `tests/test_bang_kho_loai_b.py` — trang chế độ kho khi `data/` trên máy trống, `config.bo_ban_do_tu`).
- Hướng dẫn chế độ kho cho người vận hành: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) mục 2c (đăng nhập, khối Kho Drive, tải lên, nhiều máy cùng OCR, bảng chung trên Google Sheet, quy tắc hằng ngày) cùng các dòng lỗi mục 6, bảo mật mục 7.
- Trang Hỏi đáp (Hướng dẫn chi tiết) mục **3b. Kho dữ liệu chung (Google Drive)** cùng nội dung (`tests/test_huong_dan.py` kiểm mỗi mục có đúng một tiêu đề).

### 8.8 Đọc bản đồ trên kho

- Lệnh: `chay_tren_kho.py --buoc ban_do -- xuat_ban_do.py --bo <bộ> [--dgn "kho:dau_vao/ban_do/<bộ>/<file>.dgn"] [--ghi-de --doc-lai]`, kế hoạch `ke_hoach.BAN_DO` (script đọc DGN nói chung: [cac-buoc.md](cac-buoc.md) mục 10):
  - khóa `<địa bàn>:ban_do_<bộ>`;
  - kéo các .dgn trong `--dgn` (không có thì mọi `*.dgn` ngay trong thư mục bộ) và, khi không `--ghi-de`, các tờ `<tờ>.json` đã có (không vào `raw/`: để file tổng không đè tờ đọc từ file riêng; không kéo raw nên MicroStation luôn đọc lại);
  - đẩy cả `ban_do/<bộ>/` (tờ + raw, ghi đè đúng file cũ nhờ bản gốc);
  - `dong_bo` bỏ qua `.pid`, `xuat_ban_do.py` ghi tờ / raw qua `.tmp` rồi đổi tên nên bị Hủy không đẩy file cụt;
  - tờ đẩy lên mang thuộc tính `bn` (.dgn nguồn), `bs` (sha256 .dgn lúc đọc), `bd` (lúc đọc), `bt` (số thửa), `bl` (lỗi) — `kho/to_ban_do.py`, cả khi `kho_chuyen_len` chuyển tờ có sẵn; `dong_bo.day(thuoc_tinh=…)`;
  - bộ chạy ghi PID script (`pid_script`) và PID của chính nó (`pid_bo_chay`) vào trạng thái vùng tạm.
- **Chạy ngầm** (29/10/2026 — người dùng chép thẳng .dgn lên Drive cho nhanh rồi bấm `xuat_ban_do_ngam.bat`, tưởng là lên kho; file `.bat` chỉ có ở máy chạy mã nguồn — từ 13/11/2026 không gói nào kèm, [dong-goi.md](dong-goi.md) mục 1): ở `KHO_BACKEND=drive`, `scripts/xuat_ban_do_ngam.py` (`lenh_kho`) liệt kê trên kho .dgn và tờ của bộ (`--bo`, mặc định bộ chính trong `ban_do/bo_ban_do.json`; địa bàn `--dia-ban`, mặc định `GTDD_DIA_BAN` rồi `data/cau_hinh.json`), lấy file cần đọc theo `kho/to_ban_do.danh_sach_dgn` + `CAN_DOC` (chưa đọc / cần đọc lại / lỗi — cùng luật `xep_dgn` với nút *Đọc N file cần đọc*), rồi chạy tách rời `chay_tren_kho.py --dia-ban <db> --buoc ban_do -- xuat_ban_do.py --bo <bộ> --dgn kho:… --ghi-de --doc-lai` (PID bộ chạy ghi `dang_chay.pid`, log `data/_he_thong/ban_do/`):
  - không có file cần đọc thì không chạy; từ chối `--dgn`, `--to`, `--out`, `--tu-raw`; lỗi kho (chưa đăng nhập, mất mạng) và thiếu bộ báo ngay trong cửa sổ, không chìm vào log ngầm;
  - `--dung` lấy PID bộ chạy qua `dang_doc_ngam` như chế độ máy (`dang_chay.pid` cũ mà PID đã cấp cho python khác thì coi như không có lần chạy nào — rà soát T4-202), tìm vùng tạm theo `pid_bo_chay` rồi làm như nút ⏹ Dừng: pha `chay` tắt riêng script + MicroStation (bộ chạy vẫn đẩy tờ đã đọc), pha đẩy / kiểm để làm nốt, chưa tới lúc đọc thì tắt cả bộ chạy;
  - mục Bộ bản đồ của trang Quản trị (nơi quản lý bộ, tải / đọc .dgn từ 13/11/2026 — [giao-dien.md](giao-dien.md) mục 2.7; trước là tab của trang Bản đồ) không theo dõi tiến độ lần chạy này (không qua `JobRunner`) — máy đang chạy nó thì mục báo *Đang có lần đọc bản đồ ngầm* và khóa nút Đọc / tải .dgn (`dang_doc_ngam` theo PID bộ chạy trong `dang_chay.pid`); tờ hiện khi bộ chạy đẩy lên lúc đọc xong cả lượt; máy khác, cùng bộ thì nút Đọc vướng khóa `<địa bàn>:ban_do_<bộ>`;
  - trước đó `.bat` chạy thẳng `xuat_ban_do.py`: không đụng kho, và ở chế độ kho bị `config.chan_chay_thang_tren_kho` chặn trong log ngầm trong khi cửa sổ vẫn báo *Đã khởi chạy ngầm*.
- Test: `tests/test_chay_tren_kho.py` (kế hoạch, thuộc tính tờ, một lượt kéo → đọc giả → đẩy, đọc lại tất cả ghi đè đúng tờ; `xuat_ban_do_ngam` chế độ kho: chỉ file cần đọc và bộ chạy kéo đúng các file đó, không có gì để đọc / tham số không dùng / chưa có bộ, khởi chạy bộ chạy tách rời, `pid_bo_chay`, `--dung` theo pha), `tests/test_ban_do.py` (bảng file .dgn từ thuộc tính), `tests/test_giao_dien_kho.py` (bộ trên kho sửa từ bản mới nhất, tải .dgn thay file cùng tên, giao diện chạy bộ chạy với đối số `kho:` và ⏹ Dừng theo pha), `tests/api/test_api_ban_do.py` (tuyến `/api/quan-tri-ban-do/…` chế độ kho).
- **Chạy thật 27/10/2026** (`thu_nghiem/kho_song`, thành viên bexuandethuong001, giao diện cổng 8503):
  - tạo bộ trên trang, tải .dgn mẫu của Bentley (bản vẽ tòa nhà, không có dữ liệu cá nhân; tọa độ không phải VN-2000 nên tờ báo lỗi khung — đúng), đọc → MicroStation đọc, tờ + raw lên kho, kiểm khớp, xóa vùng tạm, trả khóa;
  - đọc lại tất cả cập nhật đúng file cũ; 4 file một lượt;
  - lộ ra và đã sửa: Drive đổi `modifiedTime` của .dgn khi đề nghị chuyển sở hữu (nên so sha256); F5 sau khi sửa `scripts/kho/` làm trang Bản đồ chế độ kho lỗi pickle `TepKho` (kết nối kho nhớ cả tiến trình giữ lớp cũ — nay khóa theo lớp `Kho` đang nạp; 29/10/2026 áp cho cả trang Rà soát OCR và Sổ theo dõi).

### 8.9 Trang Quản trị (nhóm Kho Drive) (28/10/2026)

Trang **Quản trị** (nhóm Kho Drive) (router `ui/api/routers/quan_tri_kho.py`, giao diện `ui/web/src/components/quan_tri_kho/` — nhóm Kho Drive của trang `/quan_tri`, bố cục ở [giao-dien.md](giao-dien.md) mục 9.1) đưa các việc của máy quản trị lên giao diện; mỗi khối dựng trên hàm đã có, không viết lại nghiệp vụ. Nhóm luôn hiện ở thanh bên của trang Quản trị, bản phát hành không có trang; máy ở chế độ máy dùng được khi có token tài khoản kho (13/11/2026 — quản trị viên chạy chế độ máy vẫn quản trị kho cho các máy dùng Drive), không có token hoặc token tài khoản kho hết hiệu lực → 401 `can_dang_nhap_tai_khoan_kho`, trang hiện nút Đăng nhập tài khoản kho (`POST /api/quan-tri-kho/dang-nhap-kho`), máy không phải máy quản trị (`kho_ui.la_quan_tri`) → 403 `khong_du_quyen` kèm lời nhắc. Mọi lời gọi kho bằng `Kho` của tài khoản kho — `kho_ui.ket_noi_quan_tri()`: Gmail đang đăng nhập là tài khoản kho thì dùng luôn, không thì `kho.mo_kho('kho', 'giao_dien')` nhớ 60 s qua bộ nhớ của `kho_ui` (`lam_moi()` bỏ); `kho_ui.tao_dia_ban` (hộp Thêm địa bàn) dùng chung. Số liệu nhớ 30 s (`kho_ui.quan_tri_tom_tat`: địa bàn, file chờ chuyển, dung lượng, bản ghi dung lượng, mốc siết khóa, khóa; `quan_tri_quyen(db)`), nút ↻ bỏ mọi danh sách (`kho_ui.doc_lai`), mỗi thao tác ghi bỏ phần số liệu quản trị nó đổi (`lam_moi(('quan_tri_tom_tat',), ('quan_tri_quyen',), …)`, mục 8.10).

- **Địa bàn & thành viên:** mọi địa bàn trên kho = `Kho.liet_ke_dia_ban()` bằng tài khoản kho (thấy hết, kèm tên trên Drive và link); quyền của một địa bàn = `chia_se.liet_ke_quyen` (chữ vai `chia_se.TEN_VAI`, chuyển từ `kho_chia_se.py`). **Thêm người** = `kho_ui.them_nguoi` → `chia_se.them_nguoi` trọn gói như `--them-nguoi` (sửa địa bàn và `_he_thong`, xem `templates`, `chuan`; thư mục chung chưa có trên kho → `KhoKhongCo`), xong nhắc thêm Gmail vào Test users của app Google. **Bỏ quyền** = `kho_ui.thu_quyen` → `chia_se.thu_quyen` trên địa bàn đang chọn; ô tích *Bỏ cả quyền ở thư mục chung* lặp thêm `chia_se.GOI_NGUOI_LAM` (thư mục không có → False, không lỗi); hộp xác nhận nhắc chạy việc nền trước vì file người đó chưa đề nghị chuyển vẫn thuộc họ. Chủ sở hữu không bỏ được (không có trong ô chọn). Tạo địa bàn: hộp Thêm địa bàn, hoặc **yêu cầu địa bàn mới** của thành viên (29/10/2026) ở đầu tab — `kho_ui.yeu_cau_dia_ban_cho_quan_tri` (= `yeu_cau.dang_cho(kq, 'dia_ban')` + `nguoi_gui_that`, nhớ 30 s trong `quan_tri_tom_tat`); **Tạo và chia sẻ** = `kho_ui.lam_yeu_cau_dia_ban` (`tao_dia_ban` cho người gửi đã xác thực rồi `yeu_cau.ket_thuc(…, 'xong')`; lỗi lúc tạo thì yêu cầu vẫn chờ), **Từ chối** = `tu_choi_yeu_cau_dia_ban` (`ket_thuc(…, 'tu_choi: …')`); yêu cầu mà chủ file khác tên khai (giả danh / sửa xen) không có nút Tạo. Thành viên gửi từ hộp Thêm địa bàn: `kho_ui.gui_yeu_cau_dia_ban` → `yeu_cau.gui(k, 'dia_ban', [], dia_ban=…)` (nội dung có tên có dấu và mã, `gk=yeu_cau`, không chuyển sở hữu như mọi yêu cầu); cùng (mã, Gmail) đang chờ thì không gửi thêm.
- **Việc nền** (`kho_nhan_so_huu.py`, mục 5.3): trạng thái lịch Task Scheduler bằng `quan_tri_kho.doc_lich(ten)` = `schtasks /Query /TN <tên> /FO CSV /V /NH` — một dòng 28 cột theo **thứ tự cố định** (`COT_LICH`: 2 Next Run Time, 3 Status, 5 Last Run Time, 6 Last Result, 8 Task To Run, 11 Scheduled Task State, 18 Schedule Type, 24 Repeat: Every) vì tên cột theo ngôn ngữ Windows; cột lệnh chứa nháy kép lồng không thoát (`""C:\…\pythonw.exe" -X utf8 "…" --lich"`) nên tách bằng `","` thay module `csv`; lịch không có → `schtasks` trả mã 1 → None; mã Last Result dịch vài giá trị (`0`, `1`, `267009` đang chạy, `267011` chưa chạy), còn lại ghi "mã N" (máy THANGDZ 28/10 thấy `-2147020576` = Windows từ chối chạy). Lượt chạy gần nhất đọc log trên máy (`lan_chay_cuoi(data/_he_thong/kho_nhan_so_huu)`: file mới nhất theo tên `YYYY-MM-DD.log`, lượt bắt đầu bằng `--- <giờ>`, lỗi = dòng ✗ hay Traceback). Mốc `_he_thong/viec_nen.json` (`siet_khoa_den`) và bản ghi `dung_luong.json` (`luc`) cho biết việc nền chạy tới đâu; dung lượng tài khoản kho đo trực tiếp (`dung_luong.doc` + `danh_gia_kho`); file app tạo của mọi người chưa thuộc kho = `so_huu.cho_chuyen` gom theo Gmail (`gom_cho_chuyen`: đã / chưa đề nghị). **▶ Chạy ngay** / **Cài lịch** / **Gỡ lịch** chạy `kho_nhan_so_huu.py` [`--cai-lich` | `--go-lich`] qua `JobRunner` (nhãn `quan_tri_kho.NHAN`) nên log hiện ở đầu trang như các bước; script tự đọc token kho từ `.secrets/`, không truyền gì.
- **Khóa:** `khoa.liet_ke_khoa(kho)` (mới) liệt kê mọi file khóa `_he_thong/khoa/` → `[(Khoa, còn hạn)]`; `xem_khoa_tien_to` nay lọc từ đó (hành vi cũ giữ). **Dọn khóa hết hạn** = `kho_ui.don_khoa_het_han` → `khoa.don_khoa_cua_minh` bằng tài khoản kho và bằng Gmail đang đăng nhập (nếu khác) — như bước dọn của việc nền nhưng không chờ 1 ngày; khóa hết hạn của người khác chỉ máy họ bỏ được (Drive: chỉ chủ sở hữu bỏ vào thùng rác; file khóa `gk=khoa` không bao giờ được chuyển sở hữu về kho).
- **Chế độ kho:** `kho.che_do()` + `kho.nguon_che_do()` (mới; `_che_do_nguon` dùng chung: 'bien' KHO_BACKEND / 'cau_hinh' `data/cau_hinh.json["kho"]` / 'mac_dinh'), hướng dẫn `setx KHO_BACKEND drive|local`; app không tự đổi biến môi trường.
- Test `tests/test_quan_tri_kho.py` (dùng fixture `kg` và `_RunnerGia` của `test_giao_dien_kho.py`): hàm thuần (log lượt cuối, CSV schtasks thật, nguồn chế độ, gom file chờ); Drive giả (`liet_ke_khoa` kể cả hết hạn + `don_khoa_het_han` bỏ khóa của kho và của An, giữ khóa còn hạn của Bình; `them_nguoi` / `thu_quyen` cả thư mục chung; máy thành viên không mở được kết nối quản trị); test trang (chế độ máy / máy thành viên chỉ thấy lời nhắc; máy quản trị: bảng địa bàn + quyền, Thêm người kèm nhắc Test users và Gmail sai báo lỗi, Bỏ quyền cả thư mục chung, yêu cầu địa bàn mới của thành viên (liệt kê kèm người gửi xác thực, Tạo và chia sẻ, Từ chối, yêu cầu giả danh chỉ từ chối được), lịch chưa cài / đã cài từ CSV, log lượt cuối có lỗi, file chờ theo Gmail, Chạy ngay / Cài lịch / Gỡ lịch / lịch báo cáo ngày qua runner giả với nhãn riêng, Dọn khóa, chế độ kho). `QT.doc_lich` được monkeypatch trong test trang vì máy dev có lịch thật. Test API của trang: `tests/api/test_api_quan_tri_kho.py`.
- Chưa chạy sống (viết trong worktree không có token kho): việc kiểm sau khi gộp là mở trang ở máy quản trị, mục Việc nền đọc được lịch đang có; thử Thêm / Bỏ người trên `thu_nghiem/kho_song`.

### 8.10 Nhớ đệm và số lời gọi kho của giao diện (29/10/2026, Đợt A hiệu năng)

Mỗi lời gọi Drive ≈ 0,4 s, Sheets ≈ 0,6 s và đều nằm trong thời gian chờ của người dùng. Số đo dưới đây làm trên giao diện Streamlit (29/10/2026: mỗi lượt vẽ trang gọi lại mọi lời đọc, tuần tự); giao diện FastAPI + Vue (11/2026) dùng lại cùng bộ nhớ `kho_ui` — "lượt vẽ" nay là một lần trang gọi API (mở trang, ↻, bộ hỏi việc của khối Kho Drive), vỏ và trang Quản trị (nhóm Kho Drive) gọi `lam_moi_sau_viec` qua `KhoFacade.sau_viec`. Quy ước ([bao-tri.md](bao-tri.md) mục 4): **ghi gì bỏ nhớ phần đó; không gọi kho mỗi lần tải nếu không nhớ.**

- Bộ nhớ `kho_ui._nho` (cả tiến trình, mọi tab dùng chung) khóa bằng tuple (loại, đường dẫn logic có địa bàn …):
  - `lam_moi()` không đối số bỏ hết (đăng nhập / đăng xuất); `lam_moi(<tiền tố>…)` chỉ bỏ khóa bắt đầu bằng tiền tố — `tai_len_excel` bỏ `('con', dau_vao/excel)`, `tai_len_ho_so` bỏ hồ sơ của đơn vị OCR (`don_vi` — 29/10/2026; trước đó danh sách nguồn `con`, `con2`, `cay` của ô chọn nguồn đã gỡ), `tai_len_dgn` bỏ `('dgn', <bộ>)`, `tai_len_bao_cao_ngay` bỏ `bao_cao_ngay` + `link`, *Giải phóng khóa* bỏ `tom_tat` (lượt sau đọc ngay, khóa vừa bỏ không hiện lại), thao tác quản trị bỏ `quan_tri_*` / `yeu_cau_dia_ban*` / `dia_ban`. Trước đó mọi lần ghi xóa sạch rồi đọc lại hết, kể cả thanh bên — tải 1 Excel 29 lời gọi → 12 (phần ghi của `Kho.tai_len`), tải 2 PDF 59 → 34;
  - Tạo bộ / đổi tên, màu / bộ chính (`sua_bo_ban_do`) vẫn đọc bản mới nhất và ghi kèm kiểm phiên bản (hai người cùng sửa không đè nhau); ghi xong đặt thẳng bản vừa ghi vào nhớ (`_dat_ban_do`: file + phiên bản mới, giữ danh sách tờ; `link(ban_do/)` đang nhớ "chưa có" thì bỏ — địa bàn mới, Tạo bộ đầu tiên vừa tạo thư mục, nút mở `ban_do/` trên Drive (biểu tượng thư mục ở hàng bộ của khối File bản đồ) hiện ngay; rà soát RV-3 của Đợt A) và bộ vừa tạo nhớ danh sách .dgn rỗng (`da_tao_bo` — thư mục chỉ có khi tải .dgn đầu tiên). Tạo bộ 40 lời gọi (≈ 16 s) → 5 (≈ 2 s);
  - nút ↻ Đọc lại kho của các trang (`doc_lai`) bỏ mọi danh sách; số liệu thanh bên chỉ hết hạn;
  - việc chạy xong (`lam_moi_sau_viec`, theo `runner.finished_count()`, một lần cho cả tiến trình) bỏ phần việc đó đổi: Bước 0 hồ sơ của đơn vị OCR (`don_vi` — Bước 0 luồng OCR nay chỉ còn chạy tay); Bước 1 `phien` / `buoc1`; Bước 2 `con` / `so_kho`; Bước 3, 5 `phien`; Bước 4 `phien` + `don_vi` (điều phối và chấm điểm đã gỡ khỏi giao diện 29/10/2026 — việc lạ thì bỏ mọi danh sách như dưới); Đọc bản đồ `ban_do` / `dgn`; Báo cáo ngày `bao_cao_ngay`; việc khác (⬆ Đẩy tiếp, lệnh quản trị) mọi danh sách trừ địa bàn, kết nối và mục nhớ theo phiên bản file — mọi việc trừ Bước 0 bỏ cả `link` (kết quả có thể vừa dời vào `_cu_` rồi tạo mới), thanh bên hết hạn. Đầu mọi lời đọc kho của vỏ (`KhoFacade.sau_viec`; gọi lại không làm gì nếu đã làm): thanh bên và trang cùng thấy danh sách mới ngay lần đọc đó (ô Thôn / TDP thấy TDP của phiên vừa chạy), không đọc hai lần. Việc xong (Bước 1) 33 lời gọi → 6 chặn;
  - rào: lần đọc bắt đầu trước một lần bỏ nhớ đúng khóa đó (tab khác, luồng nền) không ghi kết quả vào nhớ khi xong (`kho_ui._bo_luc`) — ví dụ luồng nền đang đọc danh sách khóa lúc bấm *Giải phóng khóa* thì bản đọc dở bị bỏ.
- Thanh bên (`tom_tat`) nhớ kiểu nền `NHO_THANH_BEN_GIAY` = 30 s: quá hạn mà còn bản cũ thì lượt vẽ dùng bản cũ, một luồng nền (`kho_ui_nen`, một luồng mỗi khóa) đọc lại — dung lượng, số file chờ chuyển, khóa máy này đang giữ **chậm tối đa một chu kỳ** (30 s cộng tới lượt vẽ kế; lượt đầu sau khi đứng lâu hiện bản cũ, lượt sau đã mới). Lần đầu (chưa có bản) đọc ngay; bốn nhánh độc lập (about · bản ghi dung lượng kho · file chờ chuyển · khóa) đọc song song trên kết nối dùng chung (9 lời gọi tuần tự ≈ 3,6 s → đường găng ≈ 1,2 s; mở app 9,6 → ≈ 7,2 s). Lỗi ở luồng nền bỏ bản cũ: lượt sau đọc ngay và báo lỗi (*Đăng nhập lại*…) như khi chưa nhớ. Mọi lượt vẽ sau 30 s trên mọi trang trước đây chặn 9 lời gọi, nay 0. Câu "Kho gần đầy" của thanh bên vì vậy có thể trễ một chu kỳ — bộ chạy và nút tải lên vẫn đọc thẳng (`dung_luong.chan_day`).
- Nhớ các lời đọc trước đây lặp mỗi lượt vẽ:
  - `kho_ui.link` (nút *Mở … trên Drive*) 10 phút khi có file (ID không đổi khi ghi đè), 60 s khi chưa có (chính máy này tạo ra thì bỏ: việc chạy xong, tải báo cáo ngày, Tạo bộ đầu tiên);
  - `co_ket_qua_buoc1` 60 s, lúc bấm ▶ Chạy kiểm lại thẳng kho nếu trình duyệt chưa thấy cảnh báo ghi đè (mục 8.2);
  - phiên bản sổ theo dõi (`tracker_io.so_kho_nho`, khóa theo địa bàn + mốc đăng nhập) 15 s — mỗi ô sửa trên bảng trước 1–2 lời gọi, nay 0; Lưu / ↻ Đọc lại / Bước 2 xong bỏ nhớ; sửa của người khác hiện chậm ≤ 15 s, ô họ vừa sửa vẫn không bị đè (ghi kèm giá trị lúc nạp);
  - tab Báo cáo ngày (trang Tiến độ): chỉ chế độ máy từ 09/11/2026 (chế độ kho chỉ một lời nhắc, 0 lời gọi);
  - trang Bản đồ tự lưu thửa: `ban_do.luu_cap_nhat_kho(…, t=)` dùng bảng cập nhật trang đã có (ghi theo ID kèm giá trị kỳ vọng) — 3 → 0 lời gọi Drive (vẫn 2 đọc + 2 ghi Sheets như người dùng chốt);
  - trang Rà soát OCR, sau Lưu / ＋ Thêm dòng chép: chỉ đọc lại đúng bảng đó (`_rows_kho.clear(id, phiên bản, b)`), không liệt kê lại mọi phiên; trước khi ghi một files.get kiểm bảng còn ở `dot/<phiên>/` đúng ID (máy khác chạy lại Bước 4 dời bảng vào `_cu_` giữ ID → không ghi, báo, bỏ nhớ danh sách phiên — rào RV-1) — 7 lời gọi Drive → 1.
- Đổi Thôn / TDP / địa bàn (cả tạo địa bàn) không xóa nhớ đệm toàn cục (29/10/2026; trước đó mọi tab, mọi người cùng tiến trình mất đệm — tải lại PHAN_LOAI_DAT, tờ, cả sổ): khóa nhớ đệm của các trang có địa bàn (đường dẫn), ID + phiên bản file hay TDP chọn (nay là `dv.nho` của máy chủ, `ui/api/nho_dem.py`); trang Bản đồ đọc từng PHAN_LOAI_DAT theo file + phiên bản (`_gd1_kho` / `_gd1`) tách khỏi bước gộp theo TDP (`ban_do.gop_gd1_theo_tdp`) — đổi TDP 7 Drive + 1 Sheets → 0, quay lại Sổ theo dõi không đọc lại sổ. Nạp lại code (`nap_lai`) vẫn xóa.
- Thay đổi của **máy khác** hiện sau tối đa: danh sách 60 s; thanh bên 30 s + một lượt vẽ; sổ theo dõi 15 s; bảng cập nhật thửa 20 s; kết quả Bước 1 60 s (lúc bấm Chạy kiểm lại); link 10 phút (chỉ là nút mở). Nút ↻ đọc lại ngay.
- Đo bằng bộ đếm lời gọi trên Drive / Sheets giả (đồng hồ đóng băng, luồng nền tách riêng). Trần chính thức: `tests/test_hieu_nang_kho_ui.py` — mỗi thao tác chính một test kèm số trước khi sửa, và test rào (đọc nền dở không ghi đè, lỗi nền không bị giấu, Tạo bộ không đè bộ máy khác vừa thêm, bấm Chạy Bước 1 kiểm lại kho — kể cả khi nhớ hết hạn giữa lúc vẽ và lúc bấm, Rà soát không ghi vào bảng máy khác vừa dời, Tạo bộ đầu tiên hiện ngay nút mở ban_do/, đổi địa bàn vẫn đúng địa bàn). `tests/conftest.py` bỏ nhớ `kho_ui` trước / sau mỗi test (chờ luồng nền xong).
- Chưa làm (đợt sau): danh sách phiên / địa bàn vẫn chặn mỗi 60 s (5 lời gọi); trang Quản trị (nhóm Kho Drive) 89 lời gọi khi mở (`so_huu.cho_chuyen` một `permissions.list` mỗi file); ảnh rà soát đọc tuần tự (11–14 lời gọi mỗi hồ sơ mới); bảng điều phối 5–8 lời gọi mỗi nhịp 5 s.

## 9. Giai đoạn 6 — chuyển `data/` lên kho và kéo về

`scripts/kho_chuyen_len.py`, `scripts/kho_keo_ve.py`, phần chung `kho/chuyen.py`.

- Cả hai mặc định **chạy thử** (so trên máy với kho, in và ghi báo cáo sẽ làm gì), `--xac-nhan` mới làm.
- `--dia-ban` lặp lại cho nhiều địa bàn (gõ có dấu cũng được); `--khong-chung`.
- `--luong N` (mặc định 8 khi chuyển lên, 4 khi kéo về; mỗi luồng một phiên HTTP, nhận sẵn ID thư mục — `Kho.nho_thu_muc` — vì tìm kiếm của Drive chậm vài giây sau khi tạo).

### 9.1 Chuyển lên

- Máy quản trị, **tài khoản kho** — chạy bằng Gmail khác thì từ chối, file thuộc kho ngay.
- Chuyển mọi file dưới `data/<tinh>/<phuong>/` cùng `data/chuan/` và `data/templates/excel/` (bộ chuẩn, mẫu báo cáo có dữ liệu cá nhân, không theo git), đúng đường dẫn logic như trên máy; bỏ `~$*`, `*.tmp`, `*.part`, `*.pid`, `Thumbs.db`. Địa bàn phải có sẵn trên kho (`kho_chia_se.py --tao`).
- Bảng thành Google Sheet như khi các bước chạy trên kho:
  - `PHAN_LOAI_DAT` (và `LY_DO_CHUA_TAO_*` của Bước 3 cũ, gỡ 16/11/2026) qua `chuyen_doi.day_bang` (chuẩn hóa dropdown, locale; PHAN_LOAI_DAT tên trên Drive `<phường/xã> phân loại đất` — mục 6.5);
  - `THEO_DOI_GCN`, `CAP_NHAT_THUA` như vậy rồi `Bang.dam_bao_cau_truc` (cột người / máy, khóa tiêu đề — bằng tài khoản kho nên chỉ kho sửa được ngay, `_NHAT_KY`);
  - `ra_soat*.xlsx` của phiên dựng mới như Bước 4 trên kho bằng `review.chuyen_ra_soat_sheets` — giữ trạng thái, ghi chú, giá trị người kiểm đã sửa, tab File bỏ qua / Hồ sơ; ô vàng và màu hàng đọc từ định dạng ô sang hai cột ẩn của máy; dòng thêm tay để trống ID nhận `<Mã>#tay<n>`;
  - báo cáo Bước 5 giữ xlsx + thêm Sheet `<tên>_xem`.
- Bản lưu (`_cu_<giờ>/`, `_xlsx_cu/`, `sao_luu/` …) giữ nguyên file, không thành Sheet.
- Mỗi bảng đã chuyển có bản xlsx gốc ở `<thư mục>/_goc_xlsx/` — bằng chứng, và là dấu "đã chuyển" khi chạy lại.

### 9.2 Không ghi đè gì trên kho

- File đã có cùng sha256 → bỏ qua; khác nội dung, Sheet do các bước chạy trên kho tạo (thuộc tính `gj` khác `chuyen_len`), bảng trên máy đã sửa sau lần chuyển trước, hoặc trên kho còn là `.xlsx` → chỉ báo "không ghi đè" để người xem.
- Bị ngắt (mất mạng) → chạy lại làm tiếp: file chưa có thì tải, Sheet đã dựng mà chưa kịp lưu bản gốc thì dựng tiếp (dòng theo ID dòng, không nhân dòng; bảng rà soát chưa có định dạng tô ô vàng / màu hàng thì tô, đã có thì không thêm lần nữa). Chạy lại khi đã xong → không làm gì.
- Mỗi bảng vừa chuyển kiểm số dòng có dữ liệu từng tab trên máy so với trên Sheet.
- Báo cáo `data/_he_thong/chuyen_kho/BAO_CAO_<giờ>[_chay_thu].md/.json` (số file, dung lượng, bảng và kết quả kiểm số dòng, file không ghi đè, lỗi); **Khớp 100 %** khi không còn gì phải làm, không lỗi, không file "không ghi đè", mọi bảng khớp số dòng (mã thoát 0, không thì 1).
- Xong thì in lệnh dựng lại bảng `TRANG_THAI` (`tinh_trang.py --dung-lai-chi-muc` ở chế độ kho, Gmail đang đăng nhập phải được chia sẻ địa bàn đó).
- Không xóa bản trên máy (kế hoạch: giữ 14 ngày, quản trị xóa tay).

### 9.3 Kéo về

- Dùng khi lùi về `KHO_BACKEND=local`, hoặc bản sao ngoại tuyến; mặc định Gmail đang đăng nhập — địa bàn tìm theo thuộc tính như app, `--vai kho` ở máy quản trị; mặc định mọi địa bàn Gmail đó được chia sẻ.
- Cả cây về `data/` hoặc `--dich`; Google Sheet xuất xlsx, bảng rà soát tô lại ô vàng / màu hàng theo hai cột ẩn (`review.to_mau_tu_cot_may`) nên `read_review` và trang Rà soát trên máy thấy như bảng Bước 4 ghi; bỏ `_goc_xlsx/`, `_xlsx_cu/`, `_tam/`, `_xung_dot/`, Sheet `<tên>_xem`, bảng `TRANG_THAI`.
- Tải vào thư mục tạm cùng ổ rồi thay (không để file dở ở chỗ thật); ngay trước khi thay kiểm lại file đích — vừa được tạo / sửa trên máy trong lúc kéo thì giữ bản trên máy, báo "không ghi đè".
- Không ghi đè file trên máy đã sửa: so với dấu các lần kéo `<đích>/_he_thong/keo_ve/da_keo.json` (ID, phiên bản, sha256) — chưa sửa mà kho mới hơn thì tải lại, đã sửa hoặc có sẵn từ trước thì chỉ báo; chạy lại khi kho không đổi → không tải gì.
- Báo cáo `data/_he_thong/keo_ve/`.

### 9.4 Chạy thật 27/10/2026

Cây `data/` GIẢ ở thư mục tạm qua `GTDD_DATA_ROOT`, địa bàn thử mới "Thử Nghiệm/Chuyển Thử" = `thu_nghiem/chuyen_thu`, `--khong-chung`:

- chạy thử báo 10 file tải lên + 5 Google Sheet;
- `--xac-nhan` mất 2 phút 14 giây (phần lớn là chờ chỉ mục khi tạo thư mục), **Khớp 100 %**; chạy lại 5 giây, không làm gì;
- kéo về bằng tài khoản kho: file nhị phân giống hệt, bảng rà soát xuất từ Sheet thật giữ trạng thái, giá trị đã sửa, dòng thêm tay, ngày, ô vàng;
- bộ đọc của `tinh_trang` (`NguonKho`) đọc được địa bàn vừa chuyển (sổ 2 dòng, bảng rà soát "Đã kiểm 2, Chưa kiểm 1").
- Dữ liệu thật (Việt Yên ~1,7 GB, Cẩm Lý) do quản trị tự chạy.

### 9.5 Tốc độ

Sửa 27/10/2026 sau lần chuyển Việt Yên thật: 1.038 file / 96 thư mục / 1,66 GB mất 28 phút, riêng tạo thư mục ~6 phút vì tạo lần lượt, mỗi thư mục ~4 giây chờ chỉ mục.

- Thư mục còn thiếu tạo theo từng tầng, các thư mục cùng tầng song song (`chuyen.tao_thu_muc_theo_tang` — mỗi luồng một `Kho` nhận sẵn ID các thư mục đã có, xong tầng thì gộp lại).
- File mà lượt liệt kê kho vừa thấy chưa có thì tải thẳng, không tìm lại theo thuộc tính / tên trước mỗi file (`Kho.tai_len(…, biet_chua_co=True)` — có ai tạo đúng đường dẫn đó trong lúc chuyển thì kho có hai file trùng tên).
- ID dựng sẵn xin theo lô 20 (`Kho._id_moi`: một lời gọi `generateIds` cho 20 file / thư mục mới).
- Tạo thư mục xong đọc lại theo ID thay vì tìm.
- Mặc định 8 luồng thay 4.
- **Đo 27/10/2026** trên `thu_nghiem/chuyen_thu`, hai cây giả cùng cấu trúc (420 file nhỏ, 16,8 MB, 49 thư mục trên máy — lượt mới cần tạo 45 trên kho, 3 tầng):
  - cách cũ (mô phỏng: 4 luồng, thư mục lần lượt, tìm trước từng file, mỗi file một lời gọi xin ID) 7 phút 37 giây — tạo thư mục và 25 file đầu 3 phút 17 giây, 395 file còn lại 4 phút 16 giây;
  - cách mới **2 phút 8 giây** — 42 giây và 1 phút 21 giây;
  - cả hai Khớp 100 %.
- Dữ liệu nặng như Việt Yên thì phần truyền ảnh phụ thuộc đường mạng, không giảm theo cùng tỉ lệ.
- Test: `tests/test_kho_chuyen.py` (cùng tầng tạo song song, lần hai không tạo gì), `tests/test_kho.py` (`biet_chua_co` không tìm và xin ID theo lô; tải thường vẫn tìm, trùng thì báo `KhoXungDot`).

### 9.6 Test

- `tests/test_kho_chuyen.py` (Drive + Sheets giả — Drive giả xuất Sheet ra xlsx theo dữ liệu bảng khi gắn `mc.xuat_sheet = ms.xuat_xlsx`):
  - phân loại đường dẫn;
  - chạy thử không ghi gì → làm thật đủ loại file và bảng, khớp 100 % → chạy lại không làm gì;
  - không ghi đè file khác / Sheet do bước trên kho tạo;
  - mất mạng giữa chừng rồi chạy lại làm tiếp, dựng tiếp bảng rà soát không nhân dòng và tô màu đúng một lần, bảng trên máy sửa sau khi chuyển thì báo;
  - kéo về rồi chạy lại, kho đổi thì tải lại, máy đã sửa thì giữ, file trên máy đổi đúng lúc đang tải thì giữ.

## 10. Chưa làm

- Thí điểm hai máy trên dữ liệu thật và chuyển hẳn (`KHO_BACKEND=drive` mọi máy) — việc của quản trị theo kế hoạch §9.
- Công cụ không xóa bản trên máy.
