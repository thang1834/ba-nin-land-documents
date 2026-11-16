# Máy chủ trung tâm (`trung_tam/`)

Máy chủ API + PostgreSQL dùng chung cho các app Windows / Mac (Tauri bọc giao diện Vue) và Android / iPhone (Bá Nin Quét). Hướng này người dùng chốt ngày 14/11/2026: **không làm bản web** — đổi ngày 16/11/2026: có thêm **bản web** chạy thẳng trên máy chủ này (trang đầu `/` + tải app xong trước, bản web đầy đủ làm theo giai đoạn — mục 5k, [bao-tri.md](bao-tri.md) mục 7); nhiều người ở nhiều nơi cùng làm, đồng bộ phải chặt chẽ. Máy chủ chạy trên Oracle A1 free (Ubuntu ARM, 2 OCPU / 12 GB); Drive chỉ giữ file. Đã có **giai đoạn 1** (phần lõi) và phần đầu **giai đoạn 3** (bảng rà soát OCR, mục 5d) — tài liệu này lớn dần theo từng giai đoạn.

Mục lục

1. [Vì sao tách khỏi `ui/api`](#1-vì-sao-tách-khỏi-uiapi)
2. [Chạy trên máy dev](#2-chạy-trên-máy-dev)
3. [Cấu trúc gói](#3-cấu-trúc-gói)
4. [Bảng nền và quy ước CSDL](#4-bảng-nền-và-quy-ước-csdl)
5. [Lỗi trả về](#5-lỗi-trả-về)
5b. [Đăng nhập, thiết bị, quyền](#5b-đăng-nhập-thiết-bị-quyền)
5c. [Đồng bộ: gửi trùng, sửa trùng, sự kiện — mẫu tuyến ghi](#5c-đồng-bộ-gửi-trùng-sửa-trùng-sự-kiện--mẫu-tuyến-ghi)
5d. [Rà soát OCR (GĐ3)](#5d-rà-soát-ocr-gđ3)
5e. [Hàng đợi việc có hạn thuê](#5e-hàng-đợi-việc-có-hạn-thuê)
5f. [Hai sổ của địa bàn: danh sách đã làm và sổ bàn giao](#5f-hai-sổ-của-địa-bàn-danh-sách-đã-làm-và-sổ-bàn-giao)
5g. [Bước 5 (xuất báo cáo) trên máy chủ](#5g-bước-5-xuất-báo-cáo-trên-máy-chủ)
5h. [Sổ theo dõi](#5h-sổ-theo-dõi)
5i. [Đẩy dữ liệu từ máy quản trị lên máy chủ](#5i-đẩy-dữ-liệu-từ-máy-quản-trị-lên-máy-chủ)
5j. [Bản đồ (GĐ4)](#5j-bản-đồ-gđ4)
5k. [Bản app để tự cập nhật](#5k-bản-app-để-tự-cập-nhật)
5l. [Gói mã của thư mục Bá Nin](#5l-gói-mã-của-thư-mục-bá-nin)
5m. [Tiếp nhận hồ sơ quét và đơn ĐKĐĐ (GĐ6, GĐ7)](#5m-tiếp-nhận-hồ-sơ-quét-và-đơn-đkđđ-gđ6-gđ7)
5n. [Máy thợ: máy quản trị nhận việc nặng từ hàng đợi (GĐ5)](#5n-máy-thợ-máy-quản-trị-nhận-việc-nặng-từ-hàng-đợi-gđ5)
5o. [Lớp bảo mật chung khi mở ra Internet (GĐ9-4)](#5o-lớp-bảo-mật-chung-khi-mở-ra-internet-gđ9-4)
5p. [Bản web `/lam-viec/` (GĐ9)](#5p-bản-web-lam-viec-gđ9)
5q. [Nhập đơn trên bản web (GĐ9-3)](#5q-nhập-đơn-trên-bản-web-gđ9-3)
5r. [Trang Hỏi đáp của bản web](#5r-trang-hỏi-đáp-của-bản-web)
5s. [Trang Quản trị trên bản web: các mục địa bàn](#5s-trang-quản-trị-trên-bản-web-các-mục-địa-bàn)
5t. [Trang Tiến độ của bản web](#5t-trang-tiến-độ-của-bản-web)
6. [Đổi cấu trúc bảng (Alembic)](#6-đổi-cấu-trúc-bảng-alembic)
7. [Test](#7-test)
8. [Các giai đoạn](#8-các-giai-đoạn)
9. [Máy chủ thật: dựng và cập nhật](#9-máy-chủ-thật-dựng-và-cập-nhật)

---

## 1. Vì sao tách khỏi `ui/api`

Giao diện cục bộ (`ui/api`, cổng 8501) được dựng cho **một người trên một máy**: địa bàn chọn cho cả tiến trình (`config.dat_dia_ban` ghi đè biến module), chỉ nhận yêu cầu từ `127.0.0.1`, không đăng nhập, dữ liệu là file trong `data/`. Máy chủ trung tâm thì ngược lại: mỗi yêu cầu tự mang người dùng và địa bàn, dữ liệu có cấu trúc nằm trong PostgreSQL. Vì vậy là gói riêng `trung_tam/`, không sửa `ui/api` hay `config` toàn cục; các trang chuyển sang lần lượt ở giai đoạn 3 trở đi (viết lại phần đọc / ghi trên CSDL, giữ đường API mà Vue đang gọi). Lõi nghiệp vụ ở `scripts/` vẫn import được như thư viện.

`trung_tam/` không vào gói Windows (`dong_goi.py` chỉ chép `scripts/`, `ui/`…); thư viện riêng của nó nằm ở `trung_tam/requirements.txt` (bản ghim chung `constraints.txt`) để gói Windows không cài thêm thứ không dùng.

## 2. Chạy trên máy dev

1. Cài thư viện: `pip install -r requirements.txt -r trung_tam/requirements.txt -c constraints.txt`.
2. Tạo CSDL dev **một lần** (PostgreSQL đã cài trên máy, dịch vụ đang chạy): `powershell -ExecutionPolicy Bypass -File trung_tam\tao_csdl_dev.ps1` — psql hỏi mật khẩu tài khoản `postgres` ngay trong cửa sổ (không lưu); script tạo role `banin_dev` với mật khẩu ngẫu nhiên, hai CSDL `banin_dev` (chạy thử) và `banin_thu` (pytest), ghi chuỗi kết nối vào `.secrets/trung_tam.env`. Chạy lại thì đổi mật khẩu role và ghi lại file. Chạy từ worktree (`.claude/worktrees/<tên>`) thì file ghi vào `.secrets/` của thư mục dự án chính, và `trung_tam/cau_hinh.py` cũng đọc ở đó.
3. Dựng bảng: `alembic -c trung_tam/alembic.ini upgrade head`.
4. Tạo admin đầu tiên (`trung_tam/quan_tri.py`): `python -X utf8 -m trung_tam.quan_tri them-nguoi --email <gmail> --vai admin [--ho-ten "…"]` (chạy lại với người đã có thì đổi vai / họ tên, mở khóa).
5. Chạy (`trung_tam/__main__.py`): `python -X utf8 -m trung_tam` (mặc định `127.0.0.1:8600`; `--dia-chi`, `--cong`). Thử: `GET http://127.0.0.1:8600/api/v1/suc-khoe` → `{"ok": true, "ban_csdl": "<bản migration>"}`.
6. Muốn xuất báo cáo Bước 5 / chạy Bước 2 trên máy chủ: đặt `TRUNG_TAM_KHO_TEP`, rồi chạy thêm máy làm việc ở một cửa sổ khác (`trung_tam/lam_viec.py`): `python -X utf8 -m trung_tam.lam_viec` (mục 5g).
7. Muốn OCR (Bước 4) qua hàng đợi: chạy máy thợ ở một cửa sổ khác — `python -X utf8 -m trung_tam.tho chay --may-chu http://127.0.0.1:8600` với khóa thợ (mục 5n).

**Cấu hình** (`trung_tam/cau_hinh.py`) — biến môi trường trước, rồi file `.secrets/trung_tam.env` (dòng `KHÓA=giá trị`):

| Biến | Dùng cho |
|---|---|
| `TRUNG_TAM_DB_URL` | CSDL chạy, dạng `postgresql+psycopg://người:mật khẩu@máy:cổng/tên` |
| `TRUNG_TAM_DB_THU` | CSDL riêng cho pytest — **bị xóa sạch** đầu mỗi lượt test, không trỏ vào CSDL thật |
| `TRUNG_TAM_GOOGLE_CLIENT_IDS` | Client ID OAuth của các app được nhận ID token (phân cách dấu phẩy). Không đặt thì lấy client của `.secrets/google_client.json` |
| `TRUNG_TAM_BAN_TOI_THIEU` | Mã số bản app thấp nhất còn dùng được (header `X-BaNin-Ban`); `0` = không chặn (mặc định). Chỉ chặn yêu cầu **có** header mà mã thấp hơn / sai — không gửi header (lệnh `day_len`, máy thợ, Bá Nin Quét) thì không chặn |
| `TRUNG_TAM_HAN_PHIEN_NGAY` | Số ngày một phiên đăng nhập còn hiệu lực (mặc định 30) |
| `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID` | Client OAuth loại *Web application* cho **bản web** (`/lam-viec/` — mục 5p): trang lấy qua `/api/v1/web/cau-hinh` để vẽ nút Đăng nhập bằng Google; máy chủ tự nhận ID token của client này (thêm vào `TRUNG_TAM_GOOGLE_CLIENT_IDS`). Không đặt thì bản web báo chưa bật đăng nhập và nút *Mở bản web* ở trang đầu mờ |
| `TRUNG_TAM_HAN_PHIEN_WEB_GIO` | Số giờ một phiên đăng nhập của bản web (thiết bị loại `web`) còn hiệu lực (mặc định 12) |
| `TRUNG_TAM_WEB_GOC` | Địa chỉ gốc của bản web (`https://banin.id.vn`). Đặt thì mở `/` (không truy vấn) hay `/lam-viec/…` bằng tên khác của cùng máy chủ (`app.banin.id.vn` — tên app gọi API) → `307` sang đây, giữ đường dẫn. Không đặt thì không chuyển. Chỉ đặt khi tên đó đã chạy (DNS + Caddy) |
| `TRUNG_TAM_WEB_DIST` | Thư mục bản dựng giao diện phục vụ ở `/lam-viec/` (mặc định `ui/web/dist` của bản mã đang chạy — `dua_len.py` gói kèm) |
| `TRUNG_TAM_WEB_DIST_CU` | Bản dựng của **bản trước** (mặc định `<thư mục mã>/../cu/ui/web/dist` — `cap_nhat.sh` giữ bản trước ở `/opt/banin/cu` tới lần cập nhật sau): `assets/*` không có trong bản đang chạy thì lấy ở đây (mục 5p) |
| `TRUNG_TAM_KHO_TEP` | Thư mục kho tệp trên đĩa máy chủ (PDF quét của hồ sơ — mục 5d). Không đặt thì máy chủ vẫn chạy; ảnh trang trả 503 và lệnh `nhap-ho-so` dừng |
| `TRUNG_TAM_KHO_DRIVE_TOKEN` | Token Drive của tài khoản kho (file JSON, cùng token sao lưu `/etc/banin/sao_luu_drive.json`). Đặt thì **Drive giữ bản gốc** của kho tệp, thư mục `TRUNG_TAM_KHO_TEP` chỉ là bộ đệm (mục 5d). Không đặt thì kho tệp chỉ ở trên đĩa (máy dev) |
| `TRUNG_TAM_KHO_TEP_TRAN_GB` | Trần bộ đệm kho tệp trên đĩa khi có Drive, GB (mặc định 20) |
| `TRUNG_TAM_NGUON_GOC` | Các nguồn gốc (Origin) của trang được gọi máy chủ bằng `fetch` từ trong app, phân cách dấu phẩy — máy chủ trả header CORS cho đúng các nguồn gốc này (`ung_dung.py`, không cookie nên không bật `allow_credentials`). Mặc định `cau_hinh.NGUON_GOC_APP`: `http://127.0.0.1:8501` (cửa sổ giao diện của app Bá Nin), `http://tauri.localhost`, `tauri://localhost` (nội dung gói trong app) |
| `TRUNG_TAM_BAN_APP` | Thư mục giữ bản app Bá Nin đã phát hành (bộ cài + `ban.json` theo từng nền) để app tự cập nhật — mục 5k. Không đặt thì máy chủ luôn trả lời "không có bản mới" |
| `TRUNG_TAM_GOI_MA` | Thư mục giữ gói mã của thư mục Bá Nin đã phát hành (`<loại>/goi.json` + hai tệp ZIP) để app cập nhật cả phần trang + bước xử lý — mục 5l. Không đặt thì tuyến gói mã trả "chưa phát hành" |

Trên máy chủ thật các biến này nằm ở `/etc/banin/trung_tam.env`, hai dịch vụ systemd đọc file đó (mục 9).

## 3. Cấu trúc gói

```text
trung_tam/
  __main__.py        python -m trung_tam — chạy uvicorn (một tiến trình)
  ung_dung.py        tao_ung_dung(): app FastAPI, gắn bộ bắt lỗi, lớp bảo mật và các tuyến trong CAC_ROUTER (ghi tường minh, không quét thư mục)
  bao_mat.py         lớp bảo mật chung (middleware): IP thật sau Caddy, giới hạn tần suất đăng nhập (429), chặn thân quá lớn (413), header bảo mật / CSP — mục 5o
  cau_hinh.py        CauHinh.tu_moi_truong(), lay(khóa) — env rồi .secrets/trung_tam.env
  csdl.py            engine, nhà máy phiên, PHIEN (dependency: mỗi yêu cầu một giao dịch), cau_hinh_alembic()
  mo_hinh.py         bảng (SQLAlchemy 2, Mapped) — mục 4
  loi.py             LoiApi + bộ bắt lỗi — mục 5
  xac_thuc.py        kiểm ID token Google, cấp / kiểm phiên, nguoi_hien_tai (DANG_NHAP), chi_admin (ADMIN), kiem_quyen, chặn app cũ
  dong_bo.py         cap_nhat / xoa (khóa lạc quan), lap_lai / tra_loi (Idempotency-Key), phat / doc_su_kien (sự kiện) — mục 5c
  nhat_ky.py         ghi(): một dòng nhật ký trong cùng giao dịch với thay đổi
  ra_soat.py         bảng rà soát OCR trong CSDL: bản ghi ↔ dòng bảng của lõi, đọc bảng, ID dòng thêm tay, nhập bảng xlsx — mục 5d
  ho_so.py           hồ sơ của phiên OCR: nhập thư mục ho_so/ (JSON → CSDL, PDF → kho tệp), trang ảnh của một dòng, JPEG — mục 5d
  kho_tep.py         KhoTep: file gốc trên đĩa máy chủ theo sha256 (nhap, mo) — mục 5d
  viec.py            hàng đợi việc có hạn thuê: tao, nhan (SKIP LOCKED), gia_han, xong, bao_loi, huy — mục 5e
  buoc_2.py          Bước 2 trên máy chủ: vùng tạm (danh sách phân loại từ cây tệp + sổ từ CSDL), chạy scripts/2_gcn_tracker.py không đổi, thửa mới + ô vừa điền về CSDL — mục 5h
  bo_chay.py         Bước 5 trên máy chủ: dựng vùng tạm từ CSDL, chạy scripts/5_export_ocr_report.py không đổi, cất báo cáo — mục 5g
  day_len.py         python -m trung_tam.day_len — chạy ở MÁY QUẢN TRỊ: đọc data/ rồi đẩy lên máy chủ qua các tuyến /api/v1/nhap/… — mục 5i
  lam_viec.py        python -m trung_tam.lam_viec — máy làm việc của máy chủ: nhận việc bao_cao (mục 5g), buoc_2, cap_nhat_so (mục 5h) trong hàng đợi và làm lần lượt
  chia_gop.py        chia bảng rà soát (bảng lúc chia + chia.json vào cây tệp, ZIP dựng lúc tải) và đọc bảng trả về để gộp — mục 5d
  so_nen.py          ghi sổ theo dõi nền khi lưu ở Rà soát: hen (việc hẹn giờ cap_nhat_so), lam (Bước 5 --chi-cap-nhat-so trên vùng tạm), cau — mục 5h
  may_tho.py         phần máy chủ của máy thợ: khóa thợ, xếp việc OCR, dựng gói vùng tạm Bước 4, áp kết quả (bảng rà soát ba chiều theo ô) — mục 5n
  tho.py             python -m trung_tam.tho — chạy ở MÁY QUẢN TRỊ: tiến trình thợ nhận việc qua API, chạy Bước 4 không đổi, đẩy kết quả; tự chạy bằng Task Scheduler — mục 5n
  ho_so_quet.py      hồ sơ quét chờ OCR của từng đơn vị (thay dau_vao/ho_so_quet/<đơn vị>/): đọc, ghi, áp thay đổi Bước 4 đã làm với thư mục nguồn — mục 5n
  ban_do.py          bản đồ trong CSDL: bộ, tờ gọn nén gzip, Bước 1 + quy chủ để ghép, các lượt đọc của trang Bản đồ, phần ghi khi đẩy lên — mục 5j
  tep_dia_ban.py     cây tệp của địa bàn (thay file dưới data/<tỉnh>/<xã>/ cho bước chạy ở máy thợ): đọc, ghi, ghi kết quả có kiểm xung đột — mục 5n
  theo_doi.py        sổ theo dõi trong CSDL: nhap_so, doc (lọc / tìm / phân trang), kiem_thay_doi, dung_file + ap_tu_file cho Bước 5 và Bước 2 — mục 5h
  tiep_nhan.py       hồ sơ quét từ điện thoại: nhận trang, mã, Hoàn tất, kiểm lô (may_chu/kiem_lo.py), chuyển = ghép PDF + việc OCR — mục 5m
  so_sach.py         hai sổ của địa bàn: danh sách đã làm (nhap_da_lam, doc_da_lam), sổ bàn giao (danh_dau, bo_danh_dau, nhap_so) — mục 5f
  quan_tri.py        lệnh máy chủ: python -m trung_tam.quan_tri them-nguoi … / nhap-dia-ban … / nhap-ra-soat … / nhap-ho-so … / nhap-da-lam … / nhap-ban-giao … / nhap-so-theo-doi …
  trang_dau.html     HTML trang đầu `/` (không JavaScript) — mục 5k
  routers/           mỗi file một nhóm tuyến: trang_dau.py (`/`, mục 5k), web.py (bản web `/lam-viec/`, mục 5p), hoi_dap.py (trang Hỏi đáp của bản web, mục 5r), quan_tri_dia_ban.py (các mục địa bàn của trang Quản trị trên bản web, mục 5s), tien_do.py (số liệu trang Tiến độ của bản web, mục 5t), suc_khoe.py, dang_nhap.py, quan_tri_nguoi.py, dia_ban.py (mẫu tham chiếu), ra_soat.py + ra_soat_anh.py, ra_soat_chia_gop.py (mục 5d), viec.py (mục 5e), so_sach.py (mục 5f), bao_cao.py (mục 5g), so_theo_doi.py (mục 5h), ban_do.py (mục 5j), nhap.py (mục 5i), tiep_nhan.py + don_dkdd.py + don_mo.py + nhap_don.py (mục 5q) + tripod.py (mục 5m), tho.py (mục 5n), su_kien.py (SSE + nhật ký)
  alembic.ini, migrations/   đổi cấu trúc bảng — mục 6
  requirements.txt   sqlalchemy, alembic, psycopg[binary]
  tao_csdl_dev.ps1   tạo CSDL dev — mục 2
  trien_khai/        dựng và cập nhật máy chủ thật: dua_len.py (chạy ở máy quản trị), cai_dat.sh, cap_nhat.sh, cai_trinh_duyet.sh (Chromium + phông in PDF đơn), banin-api.service, banin-tho.service — mục 9;
                     phat_hanh_app.py (máy quản trị: dựng, ký, đưa một bản app lên để các máy tự cập nhật — mục 5k);
                     phat_hanh_android.py (máy quản trị: dựng, đưa APK Bá Nin Quét lên cho nút tải ở trang đầu — mục 5k);
                     vận hành: van_hanh.py + cai_van_hanh.sh (sao lưu ra Drive, thử khôi phục, tự kiểm, báo), dang_nhap_drive.py — quan-tri-may-chu.md
```

**Phiên CSDL của yêu cầu:** tuyến khai `phien: Session = PHIEN`. Mọi thay đổi của một yêu cầu — bản ghi, nhật ký, sự kiện — nằm trong một giao dịch; tuyến trả về bình thường thì commit, ném lỗi thì rollback. `PHIEN` dùng `scope='function'` của FastAPI: commit chạy xong **trước khi** gửi phản hồi, nên commit hỏng (vi phạm ràng buộc, mất kết nối) thì app nhận lỗi chứ không nhận 200 cho thứ chưa ghi.

## 4. Bảng nền và quy ước CSDL

Chín bảng nền của giai đoạn 1, năm bảng rà soát / hồ sơ của giai đoạn 3, bảng hàng đợi việc, ba bảng của hai sổ, bảng báo cáo, bảng sổ theo dõi, bốn bảng bản đồ của giai đoạn 4, ba bảng tiếp nhận / đơn của GĐ6–7, bảng mã ghép và bảng hồ sơ quét chờ OCR của GĐ5 (`trung_tam/mo_hinh.py`). Bảng nghiệp vụ khác thêm ở giai đoạn dùng tới.

| Bảng | Chứa | Thay cho (hiện nay) |
|---|---|---|
| `nguoi_dung` | email (chữ thường, duy nhất), họ tên, vai `admin` / `nhan_vien`, khóa | Gmail được chia sẻ thư mục kho |
| `dia_ban` | mã như đường dẫn `data/` (`bac_ninh/cam_ly`), tên tỉnh / xã, mã ĐVHC, `cau_hinh` (nguyên `dia_ban.json`: quy đổi tờ, địa chỉ 2 cấp… — Bước 5 trên máy chủ cần) | thư mục địa bàn, `dia_ban.json` |
| `thon` | tên, thứ tự, tờ bản đồ, thôn cũ (JSONB); duy nhất theo (địa bàn, tên) | `thon.json` |
| `tinh` | mã (phần trước dấu `/` của mã địa bàn), tên có dấu, chữ cấp (Tỉnh / Thành phố) — tỉnh thêm trước khi có xã, cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp (16/11/2026, mục 5s) | `data/<tỉnh>/tinh.json` |
| `quyen_dia_ban` | người × địa bàn × vai `sua` / `xem` (admin không cần dòng) | quyền chia sẻ thư mục Drive |
| `thiet_bi` | máy tính / điện thoại đã đăng nhập, loại (`tho` = máy thợ giữ khóa thợ — mục 5n), bản app, lúc thu hồi, `thong_tin` (máy thợ tự báo: loại việc, thư mục đổi tên) | `thiet_bi.json` của máy chủ tiếp nhận 8510 (đã bỏ 16/11/2026) |
| `phien_dang_nhap` | sha256 của chuỗi phiên (app giữ chuỗi gốc), hạn, lúc đăng xuất | PIN + cookie LAN của máy chủ 8510 (đã bỏ) |
| `nhat_ky` | ai, thiết bị, địa bàn, hành động, đối tượng, trước / sau (JSONB) | log rải rác |
| `khoa_lap` | khóa chống gửi trùng (`Idempotency-Key`) + phản hồi đã trả, giữ 48 giờ | `op` của trang điện thoại |
| `su_kien` | sự kiện thay đổi cho app, `id` tăng dần làm con trỏ | — |
| `phien_ocr` | phiên Bước 4 của một địa bàn (`ma` = tên thư mục `dot/<mã phiên>/`), `manifest` + `tong_ket` (hai file JSON của phiên); duy nhất theo (địa bàn, mã) | thư mục `dot/<mã phiên>/` |
| `ra_soat_dong` | một dòng người–thửa: tên bảng, ID dòng, mã hồ sơ, trạng thái, ghi chú người kiểm, `gia_tri` (ô C…AZ, JSONB), `may` (phần máy ghi + ô tô vàng), `phien_ban`; duy nhất theo (phiên, bảng, ID dòng) — mục 5d | `ra_soat.xlsx` / Google Sheet rà soát |
| `ho_so` | hồ sơ của phiên OCR: mã, `ket_qua` (nguyên `<Mã>.json` của Bước 4, JSONB), `phien_ban`; duy nhất theo (phiên, mã) | `dot/<phiên>/ho_so/<Mã>/<Mã>.json` |
| `ho_so_tep` | file của hồ sơ: tên (như ô File GCN / File GT), tệp trong kho, số trang; duy nhất theo (hồ sơ, tên) | PDF trong `ho_so/<Mã>/` |
| `tep` | tệp gốc trong kho tệp: sha256 (duy nhất), số byte | file trên đĩa / Drive |
| `gop_nap_bang` | một bảng rà soát trả về đã nạp để gộp: token của lần nạp, người nạp, phiên, bảng, thứ tự, tên file, `thong_tin` (phần, lần chia, mã hồ sơ được giao), `dong` (các dòng đã đọc, JSONB) — mục 5d | bộ nhớ của máy chủ giao diện trên máy |
| `viec` | việc chạy lâu trong hàng đợi: loại, tham số, trạng thái, thiết bị đang giữ, hạn thuê, số lần nhận, tiến độ, kết quả / câu lỗi; `khoa_trung` duy nhất trong số việc đang mở của địa bàn — mục 5e | bộ chạy việc cục bộ của giao diện trên máy, khóa phiên trên kho |
| `da_lam_nguon`, `da_lam_dong` | danh sách hồ sơ đã làm của địa bàn: file đã nhập (tên, sheet, bản gốc trong kho tệp) và từng dòng (mã GCN, khóa mã, tờ_thửa, chủ, địa chỉ) — mục 5f | file Biểu 1 khai ở `dia_ban.json` "da_lam" |
| `ban_giao` | sổ bàn giao: mỗi dòng một hồ sơ đã bàn giao trong một báo cáo (ngày, ghi chú, dấu nội dung, người + máy ghi); duy nhất theo (địa bàn, báo cáo, khóa mã) — mục 5f | `ban_giao/so_ban_giao.xlsx` |
| `bao_cao` | báo cáo Bước 5 đã xuất trên máy chủ: tên, tên trong sổ bàn giao (`dot/<phiên>/bao_cao/<file>`; báo cáo gom nhiều phiên: `bao_cao_ocr/<file>`, `phien_ocr_id` trống, `cac_phien` = mã các phiên đã gom), tệp xlsx trong kho tệp, tham số, `kiem` (file kiểm của Bước 5), người xếp việc — mục 5g | `dot/<phiên>/bao_cao/`, `log/<tên>_kiem.json`; `bao_cao_ocr/` |
| `ho_so_quet` | một file quét chờ OCR: địa bàn, loại (`gcn` / `ddk`), đơn vị, đường dẫn trong thư mục đơn vị, tệp trong kho; duy nhất theo (địa bàn, loại, đơn vị, đường dẫn) — mục 5n | `dau_vao/ho_so_quet/<đơn vị>/`, `dau_vao/bieu_mau_da_ky/<thôn>/` |
| `tep_dia_ban` | cây tệp của địa bàn: đường dẫn trong thư mục địa bàn (`dau_vao/excel/…`, `dot/<phiên>/phan_loai/…`), tệp trong kho, `phien_ban`, người / việc ghi cuối; duy nhất theo (địa bàn, đường dẫn) — mục 5n | file dưới `data/<tỉnh>/<xã>/` |
| `tn_ho_so`, `tn_trang` | hồ sơ chụp từ điện thoại / app: ngày nhận (giờ Việt Nam), thôn, mã + khóa mã, cần kiểm, trạng thái (`dang_chup` → `cho_chuyen` → `da_chuyen` / `trung` / `loi_chuyen`, `huy`), thiết bị, lần chuyển, mã máy chủ đọc từ bìa (`ma_goi_y`, `ma_ung_vien`, `bia_rev`); trang: loại GCN / GT, stt, JPEG trong kho tệp, xoay, góc nắn (`goc`), lời nhắc chất lượng, `op` chống trùng — mục 5m | `tiep_nhan/<ngày>/<id>/ho_so.json` của máy chủ tiếp nhận 8510 (đã bỏ) |
| `don_dkdd` | đơn ĐKĐĐ đã lưu: mã, thôn, họ tên, mẫu, form (JSONB), ngày lưu, ký bù, trạng thái (`da_luu` / `da_chuyen` / `huy`), nguồn (máy tính / điện thoại), PDF đơn + PDF CCCD + ảnh chữ ký / hai mặt thẻ trong kho tệp; duy nhất theo (địa bàn, `ma_khach`) — mục 5m | sổ đơn `so_don` + `dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/` |
| `tep_tai_len` | tệp người của địa bàn đã tải lên (địa bàn, tệp, người, lúc); duy nhất theo (địa bàn, tệp) — lưu đơn chỉ nhận tệp đã tải lên ở đúng địa bàn — mục 5m | — |
| `ma_ghep` | mã ghép điện thoại một lần (sha256, người tạo, hạn 10 phút, lúc dùng, thiết bị vừa ghép) — mục 5b | PIN phiên của máy chủ 8510 (đã bỏ) |
| `tien_do_moc` | mốc chụp hàng ngày của trang Tiến độ: địa bàn, ngày (giờ Việt Nam), `du_lieu` (`{luc, tong, thon}` — số rà soát, sổ theo dõi, hồ sơ đã OCR, thửa đã quy chủ lúc chụp, JSONB); duy nhất theo (địa bàn, ngày), cùng ngày ghi đè — mục 5t | `tien_do/moc_<ngày>.json` |
| `theo_doi_thua` | một dòng thửa của sổ theo dõi: tab (sheet), Mã tờ-thửa, thứ tự, `gia_tri` (mọi cột trừ STT / Kiểm tra, JSONB), khóa tìm + hai cờ đã nộp tính sẵn, `phien_ban`; duy nhất theo (địa bàn, tab, Mã tờ-thửa) — mục 5h | `theo_doi/THEO_DOI_GCN.xlsx` |
| `bo_ban_do` | một bộ bản đồ (mỗi xã cũ một bộ): mã, tên, màu, xã cũ, thứ tự, bộ chính; duy nhất theo (địa bàn, mã) — mục 5j | `ban_do/bo_ban_do.json` |
| `to_ban_do` | một tờ đã đọc từ .dgn của một bộ: JSON gọn nén gzip, sha256, số thửa; duy nhất theo (bộ, số tờ) — mục 5j | `ban_do/<bộ>/<tờ>.json` |
| `phan_loai_thua` | một thửa của kết quả Bước 1 (phiên mới nhất của từng TDP) để ghép với tờ: TDP, phiên, Mã tờ-thửa, `gia_tri` (dòng như `nap_gd1` đọc) — mục 5j | `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` |
| `quy_chu_thua` | giá trị mới nhất trong nhật ký quy chủ của một thửa (tên chủ / ghi chú sửa trên bản đồ, Thông tin chủ do Nhập đơn tự điền) — mục 5j | `ban_do/nhat_ky_quy_chu.xlsx` |
| `quy_chu_sua` | quy chủ sửa ngay trên máy chủ trung tâm (thẻ thửa trang Bản đồ): một dòng mỗi thửa, `phien_ban`, lúc sửa từng cột — `day_len` không đụng; lịch sử ở `nhat_ky` — mục 5j | — (chỉ có trên máy chủ) |

Quy ước:
- Khóa chính `id` BIGINT tự tăng; thời điểm luôn `timestamptz`, lấy `now()` của CSDL.
- Bảng người dùng sửa được mang `phien_ban` (mixin `CoPhienBan`, cùng `tao_luc`, `sua_luc`): mỗi lần sửa tăng 1; lệnh sửa gửi phiên bản đã đọc, lệch thì 409 `du_lieu_doi` kèm bản hiện tại — hai người không đè mất sửa của nhau. Tuyến sửa gọi `dong_bo.cap_nhat(phien, MôHình, id, phien_ban_doc, thay_doi, ra_json)` (UPDATE … WHERE phien_ban = … trong một câu lệnh).
- Tên ràng buộc theo `NAMING` của `mo_hinh.py` để migration sinh ra ổn định và downgrade xóa đúng tên.
- Người, thiết bị, phiên không xóa cứng: khóa / thu hồi bằng cột thời điểm. Thôn và dòng rà soát xóa hẳn, bản cũ còn nguyên trong nhật ký (`truoc`).

## 5. Lỗi trả về

Cùng dạng với giao diện cục bộ (`ui/api/loi.py`) để app hiện lỗi một cách: `{"loi": <câu tiếng Việt cho người dùng>, "ma": <mã máy>, ...chi tiết}` — không traceback, không tên lớp lỗi, không câu của thư viện.

| Mã | HTTP | Khi nào |
|---|---|---|
| `du_lieu_sai` | 422 | Thiếu / sai kiểu trường (kèm `truong`) |
| `khong_co` | 404 | Địa chỉ không có |
| `sai_phuong_thuc` | 405 | Địa chỉ không nhận kiểu yêu cầu đó |
| `du_lieu_doi` | 409 | Bản ghi đã bị người khác sửa (kèm `hien_tai`) |
| `csdl_loi` | 503 | Không tới được CSDL / CSDL chưa tạo bảng |
| `da_co` | 409 | Trùng thứ đã có (email người dùng…) |
| `chua_dang_nhap` | 401 | Không gửi phiên, phiên sai / hết hạn / đã đăng xuất, thiết bị bị thu hồi |
| `token_sai` | 401 | ID token Google không hợp lệ, hết hạn, sai app, email chưa xác minh |
| `chua_duoc_cap` | 403 | Gmail chưa được admin thêm, hoặc tài khoản bị khóa |
| `khong_du_quyen` | 403 | Không phải admin / không có quyền ở địa bàn đó |
| `can_cap_nhat` | 426 | App cũ hơn bản tối thiểu (kèm `ban_toi_thieu`) |
| `chua_cau_hinh` | 503 | Máy chủ chưa có client ID Google nào |
| `chua_co_ho_so_quet` | 422 | Xếp việc OCR cho đơn vị chưa có hồ sơ quét nào trên máy chủ (mục 5n) |
| `qua_lon` | 413 | Thân yêu cầu quá trần chung (`trung_tam/bao_mat.py`, mục 5o) hoặc trần của tuyến (ảnh, tệp — có tuyến dùng mã `tep_qua_lon`) |
| `qua_nhieu_lan` | 429 | Gọi tuyến đăng nhập quá 10 lần / phút từ một IP (mục 5o), kèm header `Retry-After` (giây) |
| `loi_chuong_trinh` | 500 | Lỗi không lường trước — câu kết "— mã lỗi ABC123", thân có `ma_loi`; traceback cùng mã ra nhật ký máy chủ |

Tuyến báo lỗi chủ động bằng `LoiApi(status, ma, 'câu…', **chi_tiet)`.

## 5b. Đăng nhập, thiết bị, quyền

**Đăng nhập** (`trung_tam/xac_thuc.py`): app tự làm OAuth Google + PKCE rồi gửi **ID token** lên máy chủ; máy chủ kiểm chữ ký, hạn, nơi cấp, audience (client ID trong `TRUNG_TAM_GOOGLE_CLIENT_IDS`) và email đã xác minh. Email phải có sẵn trong `nguoi_dung` và chưa khóa — **không tự đăng ký**, admin thêm người. Máy chủ cấp một chuỗi phiên ngẫu nhiên 32 byte; CSDL chỉ giữ sha256 của nó (lộ CSDL không lộ phiên dùng được). App gửi lại qua `Authorization: Bearer <phiên>` — không cookie nên không cần chống CSRF.

**Mỗi yêu cầu** kiểm lại từ CSDL: phiên chưa đăng xuất, chưa hết hạn, thiết bị chưa bị thu hồi, người chưa bị khóa — thu hồi thiết bị hay khóa người có hiệu lực **ngay** ở yêu cầu kế tiếp. Header `X-BaNin-Ban` (mã số bản app) thấp hơn `TRUNG_TAM_BAN_TOI_THIEU` → 426; không gửi header thì không chặn (chỉ vỏ app Bá Nin gửi — lệnh `day_len`, máy thợ, điện thoại không gửi; trước 15/11/2026 thiếu header cũng bị chặn, đặt bản tối thiểu trên máy Oracle là cắt hết các đường đó). Lần dùng cuối của thiết bị ghi tối đa 5 phút một lần.

**Quyền:** vai `admin` làm mọi việc ở mọi địa bàn; `nhan_vien` theo bảng `quyen_dia_ban` (`xem` / `sua`) — tuyến nghiệp vụ gọi `kiem_quyen(phien, ai, dia_ban_id, 'xem'|'sua')`. Admin không tự khóa / tự bỏ vai admin của chính mình.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `POST /api/v1/dang-nhap/google` | mọi người | `{id_token, thiet_bi: {ten, loai}, thiet_bi_id?}` → `{phien, het_han_luc, thiet_bi_id, nguoi}`; `thiet_bi_id` của lần trước (đúng người, chưa thu hồi) thì dùng lại thiết bị đó |
| `POST /api/v1/dang-xuat` | đã đăng nhập | Kết thúc phiên đang dùng |
| `GET /api/v1/toi` | đã đăng nhập | Người, thiết bị đang dùng, quyền theo địa bàn, các thiết bị còn hiệu lực |
| `GET/POST /api/v1/quan-tri/nguoi-dung` | admin | Danh sách (kèm quyền) / thêm người (`409 da_co` khi trùng email) |
| `PATCH /api/v1/quan-tri/nguoi-dung/{id}` | admin | `{phien_ban, ho_ten?, vai?, khoa?}` — lệch `phien_ban` → `409 du_lieu_doi` kèm `hien_tai` |
| `PUT/DELETE /api/v1/quan-tri/nguoi-dung/{id}/quyen/{mã địa bàn}` | admin | Cấp / đổi (`{vai}`) / bỏ quyền một địa bàn |
| `GET /api/v1/quan-tri/thiet-bi?nguoi_dung_id=` | admin | Thiết bị, cả đã thu hồi |
| `POST /api/v1/quan-tri/thiet-bi/{id}/thu-hoi` | admin | Thu hồi — mọi phiên của thiết bị hết hiệu lực ngay (cả khóa máy thợ) |
| `GET/POST /api/v1/quan-tri/may-tho` | admin | Máy thợ còn hiệu lực + việc đang giữ / cấp khóa thợ `{ten}` → `{khoa, thiet_bi}` (mục 5n) |
| `POST /api/v1/ma-ghep` | đã đăng nhập | `{dia_ban_id?, goc?}` → `{ma, het_han_luc, giay}`: mã ghép **một lần**, hạn 10 phút — app đã đăng nhập hiện thành mã QR để điện thoại vào bằng tài khoản của chính người đó. Gửi `goc` (địa chỉ máy chủ app đang dùng) thì kèm `lien_ket` = `<goc>/?ghep=<mã>` và `qr` (ảnh PNG data URI, `may_chu/mang.qr_png`) |
| `POST /api/v1/dang-nhap/ma-ghep` | mọi người | `{ma, thiet_bi, thiet_bi_id?}` → như đăng nhập Google, thêm `dia_ban_id` của mã. Mã sai / đã dùng / hết hạn → `401 token_sai`. CSDL chỉ giữ sha256 của mã |

**Loại thiết bị** (`thiet_bi.loai`): `windows`, `mac`, `android`, `ios`, `khac`, `tho` (máy thợ — mục 5n), `web` (trình duyệt của bản web — mục 5p; phiên hạn `TRUNG_TAM_HAN_PHIEN_WEB_GIO` giờ thay vì ngày).

Mọi lần đăng nhập / đăng xuất / ghi của admin có một dòng `nhat_ky` (ai, thiết bị, trước / sau) trong cùng giao dịch. Lệnh `them-nguoi` chạy trên máy chủ ghi nhật ký với người làm để trống.

## 5c. Đồng bộ: gửi trùng, sửa trùng, sự kiện — mẫu tuyến ghi

Mọi tuyến ghi làm đúng thứ tự của `trung_tam/routers/dia_ban.py` (mẫu tham chiếu cho các trang chuyển sang từ GĐ3), tất cả trong **một giao dịch** của yêu cầu — lỗi ở bước nào thì không bước nào được ghi:

1. kiểm quyền (`kiem_quyen` / `ADMIN`);
2. `dong_bo.lap_lai(phien, ai, lap)` — có `Idempotency-Key` mà đã làm rồi thì trả lại phản hồi cũ, dừng;
3. đọc bản cũ → `dong_bo.cap_nhat` / `dong_bo.xoa` (khóa lạc quan theo `phien_ban`) hoặc thêm (trùng ràng buộc duy nhất → `409 da_co`);
4. `nhat_ky.ghi(…, truoc=…, sau=…)`;
5. `dong_bo.phat(…)` — sự kiện cho app;
6. `return dong_bo.tra_loi(phien, lap, mã HTTP, thân)` — lưu phản hồi cho khóa lặp.

**Chống gửi trùng** (header `Idempotency-Key`, bảng `khoa_lap`): app sinh một khóa (UUID) cho mỗi thao tác ghi và gửi lại **đúng khóa đó** khi thử lại (mất mạng giữa chừng, không biết máy chủ đã nhận chưa).
- Lần đầu: giữ chỗ khóa (`INSERT … ON CONFLICT DO NOTHING`), làm việc, lưu phản hồi vào cùng dòng trong cùng giao dịch.
- Gửi lại: trả **đúng** phản hồi lần đầu kèm header `Idempotent-Replayed: true`, không làm lại.
- Gửi cùng lúc: lần sau chờ ở ràng buộc duy nhất tới khi lần đầu commit rồi nhận phản hồi đã lưu (đo trên máy: 8 yêu cầu song song cùng khóa → 1 thôn, 7 lần trả phản hồi cũ).
- Lần đầu lỗi: giao dịch rollback cả chỗ giữ khóa → gửi lại được làm lại (lỗi không bị "nhớ").
- Cùng khóa mà khác nội dung → `422 khoa_lap_khac`. Khóa giữ 48 giờ; dài quá 100 ký tự → 422.

**Sửa trùng** (khóa lạc quan): `cap_nhat` / `xoa` chỉ ghi khi `phien_ban` còn đúng bản app đã đọc; lệch → `409 du_lieu_doi` kèm `hien_tai` để app cho người dùng so và chọn.

**Sự kiện** (bảng `su_kien`, `GET /api/v1/su-kien`): mỗi thay đổi thêm một sự kiện trong cùng giao dịch. Trước khi thêm, giao dịch giữ một khóa tư vấn (`pg_advisory_xact_lock`) tới lúc commit, nên các giao dịch phát sự kiện commit lần lượt và `id` sự kiện tăng **đúng thứ tự commit** — app đọc theo con trỏ không bao giờ bỏ sót sự kiện của một giao dịch commit muộn mang id nhỏ hơn.
- Luồng `text/event-stream`: mỗi sự kiện có `id`, `event` (`them` / `sua` / `xoa`), `data` `{doi_tuong, doi_tuong_id, dia_ban_id, du_lieu}`.
- `?tu=<id>` hoặc header `Last-Event-ID` = id cuối app đã nhận; không gửi thì chỉ nhận sự kiện mới. `?mot_lan=1`: gửi phần còn thiếu rồi đóng (app bắt kịp sau khi mất mạng).
- Máy chủ đọc mỗi giây; 15 giây không có gì thì gửi `: ping`. Mỗi vòng kiểm lại phiên và quyền: thiết bị bị thu hồi / phiên hết hạn / người bị khóa → `event: het_phien` rồi đóng; bỏ quyền địa bàn là thôi nhận sự kiện địa bàn đó ngay. Admin nhận mọi sự kiện.
- Bộ sinh **bất đồng bộ**: chỉ mượn luồng lúc đọc CSDL, lúc chờ thì nhả — đo trên máy: 60 kết nối SSE mở cùng lúc, các API khác vẫn trả lời trong 0,01–0,03 giây.

**Tuyến địa bàn / thôn và nhật ký:**

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban` | đã đăng nhập | Địa bàn được xem (admin: tất cả), kèm số thôn |
| `POST /api/v1/dia-ban` | admin | `{ma, ten_tinh, ten_xa, ma_xa?}` (`ma` như thư mục `data/`, vd `bac_ninh/cam_ly`) |
| `PATCH /api/v1/dia-ban/{id}` | admin | `{phien_ban, ten_tinh?, ten_xa?, ma_xa?}` |
| `GET /api/v1/dia-ban/{id}/thon` | quyền xem | Thôn theo thứ tự |
| `POST /api/v1/dia-ban/{id}/thon` | quyền sửa | `{ten, thu_tu?, to_ban_do?, thon_cu?}` — tờ chuẩn hóa như `config.chuan_to` |
| `PATCH /api/v1/thon/{id}` | quyền sửa | `{phien_ban, …}` |
| `DELETE /api/v1/thon/{id}?phien_ban=` | quyền sửa | Bản cũ còn nguyên trong nhật ký (`truoc`) |
| `GET /api/v1/su-kien` | đã đăng nhập | Luồng sự kiện (trên) |
| `GET /api/v1/nhat-ky` | admin | Lọc `nguoi_dung_id`, `dia_ban_id`, `doi_tuong`, `tu_luc`, `den_luc`; mới trước; trang kế bằng `truoc_id` |

**Nhập địa bàn đang có trên máy** (`trung_tam/quan_tri.py`): `python -X utf8 -m trung_tam.quan_tri nhap-dia-ban bac_ninh/cam_ly [--goc <thư mục dự án có data/>]` đọc `thon.json` + `dia_ban.json` bằng chính hàm của `scripts/config.py` (`doc_thon`, `doc_to_thon`, `doc_thon_cu`, `doc_ma_xa`, `ten_co_dau`), thêm / cập nhật địa bàn và từng thôn theo tên. Chạy lại không tạo trùng, file không đổi thì không ghi gì; thôn chỉ còn trong CSDL giữ nguyên và được liệt kê. Mỗi thay đổi có nhật ký + sự kiện.

## 5d. Rà soát OCR (GĐ3)

Bảng rà soát của mỗi phiên Bước 4 nằm trong CSDL thay cho `ra_soat.xlsx` / Google Sheet (`trung_tam/ra_soat.py`, `trung_tam/routers/ra_soat.py`). Khác biệt chính so với giao diện trên máy: **khóa theo từng dòng** thay cho khóa cả file — nhiều người rà soát cùng một bảng cùng lúc, sửa hai dòng khác nhau không chạm nhau; cùng một dòng thì người sau nhận `409 du_lieu_doi` kèm bản mới (`hien_tai`), không ai mất sửa.

**Một bộ quy tắc cho cả hai máy chủ.** Mức cảnh báo của dòng, đổi giá trị form (ô lịch D, ngày sinh gõ tự do, diện tích dấu chấm, giới tính, loại đất, C của dòng đơn), so thay đổi, lý do không xóa, dòng chép đều gọi lõi `ui/core/ra_soat.py` + `scripts/ocr/review.py` (`trung_tam/ra_soat.py` `loi()` nạp chúng) — không viết lại ở máy chủ trung tâm. `ra_soat.gia_tri_form` / `dong_json` / `FormSai` nằm ở lõi từ 15/11/2026 (trước ở `ui/api/routers/ra_soat_ocr.py`); mã xã của dòng đơn và gợi ý địa chỉ theo thôn truyền vào thay vì đọc địa bàn toàn tiến trình.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/phien-ocr` | quyền xem | Phiên OCR của địa bàn (mới nhất trước), mỗi phiên kèm các bảng và số dòng tổng / đã kiểm / loại bỏ / chưa kiểm |
| `GET /api/v1/phien-ocr/{id}/ra-soat?bang=` | quyền xem | Dòng của bảng — **đúng dạng dòng của giao diện trên máy** (`dong_json`: ô ở dạng hiển thị, `muc`, `la_dong_don`, `ly_do_khong_xoa`, `_yellow`…) thêm `id`, `phien_ban`; `thong_ke`, `goi_y`, `ten_cot`, `bo_cuc`, `cac_bang`, `su_kien_id` (con trỏ để nối `GET /api/v1/su-kien?tu=…` không sót thay đổi). Không gửi `bang` thì lấy `ra_soat.xlsx` |
| `GET /api/v1/phien-ocr/{id}/so-nen?bang=` | quyền xem | `{cau}` — câu ghi sổ theo dõi nền của bảng lúc này (mục 5h); `null` khi phiên không ghi sổ nền hoặc chưa có lần ghi nào |
| `PATCH /api/v1/ra-soat-dong/{id}` | quyền sửa | `{phien_ban, form, trang_thai, ghi_chu}` — `form` là chữ thô của ô. Không đổi gì → `khong_doi: true`, không tăng phiên bản. Trả `dong` mới, `so_nen` + `da_hen_so_nen` (ghi sổ nền — mục 5h) |
| `POST /api/v1/ra-soat-dong/{id}/chep` | quyền sửa | Như `PATCH`, rồi thêm dòng mới chép mọi ô đang có trên form (`<mã hồ sơ>#tay<n>`, *Chưa kiểm*, ghi chú "Chép từ dòng …") → 201 `{dong, dong_moi}` |
| `DELETE /api/v1/ra-soat-dong/{id}?phien_ban=` | quyền sửa | Xóa hẳn dòng thừa; bản cũ còn nguyên trong nhật ký. Dòng máy đọc cuối cùng của hồ sơ, dòng chờ `#0` → `422 khong_duoc_xoa` kèm lý do |

**Đơn đang mở trên app máy tính** (thay phần điện thoại của phiên đơn trên máy chủ 8510 cũ — `may_chu/don.py` nay chỉ là phiên đơn trên máy của trang Nhập đơn; `trung_tam/routers/don_mo.py`, bảng `don_mo`): trang Nhập đơn (Nơi làm = Máy chủ trung tâm) mở một đơn trên máy chủ; điện thoại ghép bằng mã (phiên của **cùng người dùng**) gửi ảnh mặt trước / mặt sau CCCD và chữ ký vào đơn đang mở của người đó; máy chủ chỉ giữ **ảnh gốc** — app máy tính tải về xử lý bằng mã của trang trên máy (cắt thẻ, đọc QR, chuẩn hóa chữ ký) rồi ghi kết quả để điện thoại hiện. Chỉ chủ đơn xem / sửa được (người khác cùng địa bàn: 404).

| Tuyến | Làm gì |
|---|---|
| `POST /api/v1/dia-ban/{id}/don-mo` | `{id?}` — app máy tính mở đơn mới hoặc đặt lại đơn `id` (của mình, chưa đóng) là đơn đang mở |
| `GET /api/v1/dia-ban/{id}/don-mo` | Điện thoại: đơn đang mở của chính người dùng (khuôn `GET /api/don` của máy chủ 8510 cũ: `{id, rev, anh: {loại: {cat, canh_bao}}, cccd}`), không có → `{id: null}` |
| `GET /api/v1/don-mo/{id}`, `GET …/anh/{loai}`, `DELETE …/anh/{loai}` | Trạng thái đầy đủ (+ `anh_goc` sha256 / lúc gửi), ảnh gốc, xóa ảnh (xóa mặt trước thì bỏ cả họ tên / số đã đọc) |
| `POST /api/v1/don-mo/{id}/anh` | multipart `anh` (JPEG / PNG ≤ 25 MB), `loai` = `truoc` / `sau` / `chu_ky` — đơn đã đóng → 409 `da_dong` |
| `PUT /api/v1/don-mo/{id}/ket-qua` | `{anh: {loại: {sha256, cat, canh_bao}}, cccd?}` — kết quả app máy tính xử lý; mục của ảnh đã bị thay (sha256 lệch) bị bỏ |
| `POST /api/v1/don-mo/{id}/dong` | Đóng (Đơn mới / Lưu xong) |

- Mọi tuyến ghi theo mẫu mục 5c: quyền → `Idempotency-Key` → khóa lạc quan → nhật ký (trước / sau **từng ô đổi**) → sự kiện `ra_soat_dong` (`them` / `sua` kèm cả `dong`, `xoa` kèm `id`) cho người đang mở bảng.
- Thêm dòng chép và xóa giữ khóa mọi dòng của hồ sơ (`SELECT … FOR UPDATE`) rồi **đọc lại**: hai người thêm cùng lúc không trùng `#tay<n>`, hai người xóa cùng lúc không xóa mất dòng máy đọc cuối cùng.
- Giá trị ô trong cột `gia_tri` (JSONB): chỉ ô có giá trị; ngày là `{"ngay": "yyyy-mm-dd"}`, diện tích là số, còn lại chữ. Thứ tự dòng: theo mã hồ sơ, dòng máy đọc `#n` trước, dòng thêm tay `#tay<n>` sau (như bảng trên kho).

**Đưa bảng đang có trên máy vào CSDL** (`trung_tam/quan_tri.py`): `python -X utf8 -m trung_tam.quan_tri nhap-ra-soat bac_ninh/cam_ly <mã phiên> [--bang ra_soat.xlsx] [--ghi-de] [--goc <thư mục dự án có data/>]` đọc `dot/<mã phiên>/ra_soat*.xlsx` bằng `review.read_review` (mọi bảng của phiên, hoặc chỉ `--bang`). Địa bàn phải có trong CSDL trước (`nhap-dia-ban`). Bảng đã có dòng trong CSDL thì dừng — không đè việc đã kiểm trên máy chủ; `--ghi-de` xóa hết dòng cũ của bảng rồi nhập lại. Dòng không có ID (thêm bằng Excel) được đặt `#tay<n>`; ID trùng, thiếu mã hồ sơ, trạng thái lạ → dừng kèm câu báo. Mỗi bảng một dòng nhật ký + một sự kiện `ra_soat_bang`.

**Hồ sơ, kho tệp và ảnh trang** (`trung_tam/ho_so.py`, `trung_tam/kho_tep.py`, `trung_tam/routers/ra_soat_anh.py`):
- **Kho tệp** giữ file gốc trên đĩa máy chủ, nhận diện bằng sha256 nội dung: `<TRUNG_TAM_KHO_TEP>/<2 ký tự>/<2 ký tự>/<sha256>`. Cùng nội dung chỉ một bản; tên file thật nằm ở bảng `ho_so_tep`, không bao giờ thành đường dẫn trên đĩa. Chép qua tên tạm rồi đổi tên.
- **Drive giữ bản gốc** (người dùng chốt 16/11/2026; `trung_tam/kho_drive.py`) khi đặt `TRUNG_TAM_KHO_DRIVE_TOKEN`: thư mục trên đĩa là **bộ đệm**, phần gọi kho tệp không đổi. Ghi tệp vẫn chỉ ghi đĩa (yêu cầu không chờ Drive); timer `banin-kho-drive` (2 phút / lần, `python -m trung_tam.kho_drive dong-bo`) đưa tệp mới lên thư mục `Bá Nin — sao lưu máy chủ/kho_tep` trên Drive tài khoản kho — **chung thư mục với bản sao lưu**, tên = sha256, Drive báo đúng sha256 mới tính là đã lên — rồi ghi dấu `<kho>/.drive/<2>/<2>/<sha256>` (nội dung = id file Drive). Bộ đệm quá trần (`TRUNG_TAM_KHO_TEP_TRAN_GB`, mặc định 20 GB) thì xóa khỏi đĩa tệp **đã có dấu**, lâu không dùng nhất trước (giờ sửa của tệp — mỗi lần đọc đặt lại), tới khi còn 90 % trần; tệp dùng trong 24 giờ qua và tệp chưa lên Drive không bao giờ bị xóa. Đọc tệp đã bị dọn: máy chủ tải từ Drive về đúng chỗ cũ (kiểm sha256) rồi trả như thường — Drive không trả lời thì xử lý như tệp chưa có (`404 chua_co_tep` / câu báo của tuyến đó). `danh-dau-lai` ghi dấu cho mọi tệp đang có trên Drive (dựng lại máy chủ — [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3). Cách bật, đo trên Oracle: [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3.
- **Hồ sơ** (`ho_so`): nguyên nội dung `<Mã>.json` Bước 4 ghi (văn bản + góc xoay từng trang, dòng máy đọc, trang / hộp đã đọc ra từng ô), bỏ ký tự điều khiển như Bước 4 làm với bảng (JSONB không nhận `\u0000`).
- **Đưa hồ sơ của một phiên lên** (`trung_tam/quan_tri.py`): `python -X utf8 -m trung_tam.quan_tri nhap-ho-so bac_ninh/cam_ly <mã phiên> [--goc <thư mục dự án có data/>]` đọc `dot/<mã phiên>/ho_so/<Mã>/` (JSON + mọi PDF). Chạy lại được: hồ sơ không đổi thì bỏ qua, PDF đã có trong kho không chép lại, JSON / PDF đổi thì cập nhật và tăng `phien_ban`, file không còn trong thư mục thì gỡ khỏi hồ sơ. JSON hỏng / thiếu mã được liệt kê, các hồ sơ khác vẫn nhập. `manifest.json` + `tong_ket.json` của phiên cũng được lưu (cột `phien_ocr.manifest`, `tong_ket`) — Bước 5 trên máy chủ cần. Một dòng nhật ký + một sự kiện `ho_so_phien` mỗi lượt có thay đổi.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/ra-soat-dong/{id}/trang-anh` | quyền xem | Trang của dòng — mọi trang GCN rồi GT, nhãn `<loại> i/n` (dòng đơn: *Đơn ĐKĐĐ* / *CCCD*), cỡ ảnh, văn bản OCR, URL ảnh, `loi` của riêng trang đó — và `vi_tri` từng ô trên ảnh (hộp thật khi JSON hồ sơ có, không thì dải ước lượng). Cùng dạng với `/api/ra-soat/trang-anh` của giao diện trên máy, không có `dang_tinh_toa_do` |
| `GET /api/v1/ra-soat-dong/{id}/anh?trang=<n>` | quyền xem | JPEG cạnh dài 1600 px của trang thứ n (từ 0), xoay sẵn theo góc của JSON hồ sơ; `Cache-Control: private, max-age=86400` |

- Chỉ nhận (ID dòng, thứ tự trang): tên file tra theo dòng trong CSDL (ô File GCN / File GT; dòng thêm tay thiếu thì lấy của dòng đầu cùng hồ sơ), không nhận tên file / đường dẫn / góc từ app.
- Ảnh cần header `Authorization` như mọi tuyến: app tải bằng `fetch` rồi đưa vào thẻ ảnh, không gắn thẳng URL vào `<img src>`. URL mang `v` (đầu sha256 + góc) để app nhớ ảnh.
- Tệp chưa có trong kho hoặc PDF hỏng: chỉ trang đó báo `loi` (`/anh` trả `404 chua_co_tep` / `422 loi_anh`), trang khác vẫn hiện. Chưa đặt `TRUNG_TAM_KHO_TEP` → `503 chua_co_kho_tep`.
- Tọa độ ô **không** tính ở máy chủ (cần RapidOCR): máy chạy OCR tính rồi đẩy JSON hồ sơ lên lại.
- Đo trên máy dev (15/11/2026), hai phiên thật của Cẩm Lý (512 dòng, 2.325 trang; giao dịch hủy và kho tệp tạm xóa sau khi so): danh sách trang, vị trí ô và JPEG **khớp hoàn toàn** với giao diện trên máy. Nhập 230 hồ sơ / 427 PDF / 872 MB mất 9,6 giây; dựng danh sách trang ≈ 2 mili giây mỗi dòng; dựng JPEG lần đầu ≈ 45–60 mili giây mỗi trang (sau đó nhớ 160 ảnh trong tiến trình).

**Đo bảng rà soát trên máy dev (15/11/2026, PostgreSQL 18 cùng máy):**
- Chín phiên thật của Cẩm Lý, 6.779 dòng: dòng máy chủ trả **khớp từng ô** với `dong_json` giao diện trên máy tính từ cùng file (0 dòng lệch; giao dịch hủy sau khi so, không để dữ liệu thật trong CSDL dev). Bảng lớn nhất 1.521 dòng: đọc từ CSDL + dựng JSON 0,39 giây.
- Một lần lưu ≈ 9 mili giây. 8 lần lưu song song cùng một dòng: 1 được, 7 nhận 409. 8 lần thêm dòng chép song song cùng hồ sơ: đủ `#tay1`…`#tay8`. 6 lần gửi cùng `Idempotency-Key`: một dòng mới. Xóa song song hai dòng máy đọc của một hồ sơ: một xóa, một `422`.

**Chưa có:** tab *File bỏ qua* / *Hồ sơ* của bảng (hai sheet phụ của file xlsx — trang Rà soát trên máy cũng không hiện). Các mục từng ghi ở đây đã có: đẩy hồ sơ lên qua API từ máy chạy OCR (`day_len`, mục 5i; máy thợ, mục 5n), trang Rà soát gọi các tuyến này ([giao-dien.md](giao-dien.md) mục 4), Bước 5 trên máy chủ (5g), ghi sổ theo dõi nền (5h), gợi ý địa chỉ theo thôn, chia / gộp bảng và chặn khi phiên đang OCR lại (hai đoạn dưới).

**Chặn khi phiên đang được *Ép chạy lại*** (16/11/2026, `may_tho.chan_khi_ep_chay_lai`). Khóa theo dòng và gộp theo ô đã đủ cho hầu hết việc chạy song song với rà soát, nên chỉ chặn **một** trường hợp:

| Việc đang chạy trên phiên | Rà soát trong lúc đó | Vì sao |
|---|---|---|
| OCR thường ở máy thợ (thêm hồ sơ mới, *OCR lại hồ sơ chọn*) | không chặn | lúc báo xong máy chủ áp theo từng ô (`may_tho.ap_bang`): ô người rà soát vừa sửa thì giữ của họ, dòng mới nối cuối bảng |
| Bước 5 xuất báo cáo, ghi sổ theo dõi nền | không chặn | chỉ đọc một bản chụp của bảng lúc bắt đầu; phần sửa sau đó vào lượt sau, hồ sơ đã bàn giao mà sửa thì hiện *Sửa sau bàn giao* (5g) |
| OCR ***Ép chạy lại*** (`ghi_de`) — đang chờ hoặc đang chạy | **chặn** lưu / thêm / xóa dòng, chia, ghi kết quả gộp → `423 dang_ep_chay_lai` kèm `viec` | lúc báo xong mọi bảng của phiên bị đổi tên thành `…_cu_<giờ>.xlsx` và bảng mới dựng lại từ đầu (`cat_bang_cu`): phần vừa rà soát sẽ nằm lại ở bảng cũ, bảng chia ra sẽ gộp nhầm vào dòng vừa OCR lại |

Đọc bảng vẫn được; `GET …/ra-soat` trả kèm `canh_bao_phien` ("Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại) — …" / "Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại) — …") để trang hiện dải báo. Bảng đã cất (`…_cu_…`) không bị thay nữa nên không chặn. Việc đó xong hoặc bị hủy (`POST /api/v1/viec/{id}/huy`) thì hết chặn.

**Chia / Gộp bảng rà soát** (16/11/2026 — người dùng chốt: "có giữ Chia / Gộp bảng rà soát trên máy chủ"; `trung_tam/chia_gop.py`, `trung_tam/routers/ra_soat_chia_gop.py`). Khóa theo dòng đã cho nhiều người cùng sửa một bảng, nên Chia / Gộp ở đây dành cho phần hồ sơ phải giao cho người **không làm trên máy chủ**: họ nhận file ZIP, làm bằng bản chỉ Rà soát, trả lại bảng `.xlsx`. Quy tắc không viết lại — lõi `ui/core/chia_gop_ra_soat.py` của bản trên máy ([giao-dien.md](giao-dien.md) mục 4): kiểm bảng giao, lọc bảng + tab ẩn `_CHIA`, so ba chiều theo `ID dòng` × cột, lựa chọn mặc định, dạng JSON của màn hình Gộp (`ket_qua_json`, `lan_chia_json` chuyển từ router giao diện vào lõi để hai máy chủ trả cùng một dạng).

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/phien-ocr/{id}/chia-gop?bang=` | quyền xem | Hồ sơ của bảng (mã, số dòng, số dòng chưa kiểm) + các lần chia đã có |
| `POST /api/v1/phien-ocr/{id}/chia-gop/chia` | quyền sửa | `{bang, giao: [{ten, ma: [mã hồ sơ]}]}` → 201 `{lan_chia, cau, canh_bao}`. Giao sai (hồ sơ giao hai phần, mã lạ, phần trống) → `422` kèm câu |
| `POST /api/v1/phien-ocr/{id}/chia-gop/{mã lần chia}/ve-tai` | quyền sửa | `{phan}` → `{duong, ten, het_han_giay}` — **vé tải** dùng một lần, hết hạn sau 2 phút |
| `GET /api/v1/tai-zip-chia/{vé}` | không cần đăng nhập, vé là quyền | File ZIP của phần đó, phát dạng luồng. Vé đã dùng / hết hạn / người cấp vừa mất quyền sửa → `404` |
| `GET /api/v1/phien-ocr/{id}/chia-gop/{mã lần chia}/zip?phan=` | quyền sửa | Cùng file ZIP, gọi có header đăng nhập (script, test) |
| `PUT /api/v1/phien-ocr/{id}/chia-gop/nap?bang=&ten=&token=` | quyền sửa | Thân là **một** bảng `.xlsx` trả về (≤ 30 MB); `token` trống = mở lần nạp, có = thêm bảng vào lần nạp đó (tối đa 30 bảng) → `{token, ban, bo_qua, ung_vien}` |
| `POST /api/v1/phien-ocr/{id}/chia-gop/so-sanh` | quyền sửa | `{token, goc: {thứ tự bảng: khóa bản gốc}}` → ô tự gộp / xung đột, dòng thêm, dòng đề xuất xóa |
| `POST /api/v1/phien-ocr/{id}/chia-gop/ghi` | quyền sửa | `{token, chon: {khóa mục: lựa chọn}}` → ghi vào bảng chung; còn xung đột chưa chọn → `422` kèm `thieu` |

- **Chia:** bảng lúc chia dựng từ CSDL bằng `bo_chay.ghi_bang` (đúng file Bước 5 đọc) → `goc.xlsx`, cùng `chia.json` (như bản trên máy) nằm trong **cây tệp của địa bàn** ở `dot/<phiên>/chia/<mã lần chia>/` — không thêm bảng CSDL, không migration. Mã lần chia theo giờ Việt Nam.
- **ZIP không lưu**: mỗi lần tải, máy chủ lọc `goc.xlsx` còn dòng của phần đó (tab ẩn `_CHIA`), kèm `manifest.json`, `tong_ket.json`, JSON + mọi file của từng hồ sơ lấy từ kho tệp, đúng đường dẫn `data/<tỉnh>/<xã>/dot/<phiên>/…` để giải nén thẳng vào thư mục cài bản chỉ Rà soát. Lưu ZIP thì kho tệp (và Drive giữ bản gốc) chứa mọi PDF hai lần. Hồ sơ chưa có trên máy chủ → cảnh báo lúc chia, ZIP vẫn có bảng; tệp không còn trong kho → bỏ tệp đó, ghi vào nhật ký lượt tải. Kho tệp có Drive: tệp đã rời bộ đệm được tải về lúc dựng ZIP. **Phát dạng luồng** (16/11/2026, `chia_gop.ke_hoach_zip` → `luong_zip`): mọi thứ cần CSDL đọc trước, rồi `zipfile` ghi thẳng ra luồng trả lời từng khúc 1 MB (ZIP_STORED, ZIP64) — không file tạm trên đĩa máy chủ, không giữ cả file trong bộ nhớ. Thẻ liên kết của trình duyệt không gửi được header `Authorization`, còn tải bằng `fetch` thì cả file nằm trong bộ nhớ trang, nên trang xin một **vé tải** rồi cho trình duyệt mở `…/tai-zip-chia/{vé}`: file đi thẳng xuống thư mục tải xuống. Vé 256 bit, dùng một lần, 2 phút, giữ trong bộ nhớ tiến trình API; quyền sửa kiểm lại lúc dùng vé. Mỗi lượt tải một dòng nhật ký `tai_zip` (ai, phần nào, số tệp, tệp thiếu).
- **Nạp:** máy chủ đọc bảng bằng `review.read_review` + tab `_CHIA`; bảng của phiên khác, file không phải bảng rà soát → vào `bo_qua` kèm lý do. Các bảng đã nạp nằm trong **CSDL** (bảng `gop_nap_bang`: mỗi bảng trả về một dòng — token, người nạp, phiên, các dòng đã đọc ở dạng JSON), nên lần nạp **sống qua lần khởi động lại máy chủ**; xóa khi ghi xong, lần nạp bỏ dở quá 2 ngày được dọn ở lần nạp sau. Chỉ **kết quả so** giữ trong bộ nhớ tiến trình API (20 token gần nhất): khởi động lại giữa lúc so và lúc ghi → lệnh ghi trả `409 chua_so_sanh`, màn hình Gộp tự so lại bằng đúng token cũ, giữ các lựa chọn của mục còn nguyên, người dùng bấm ghi lần nữa (không nạp lại file). Token của người khác / đã ghi xong → `409` "Lần nạp bảng này không còn…". App chỉ gửi token + lựa chọn, không gửi giá trị ô.
- **So:** bảng chính là các dòng `ra_soat_dong` lúc đó, đưa về đúng dạng đọc từ file (`bo_chay.dong_nhu_buoc_5` — mục 5g) rồi `cg.so_sanh` với bản gốc lúc chia và từng bảng trả về. Bảng không có tab `_CHIA`: bản gốc chọn được là *bảng chính hiện tại* (so thẳng hai bảng) hoặc *bảng lúc chia* của một lần chia; máy chủ không có bản sao lưu file như trên máy.
- **Ghi — kiểm từng ô, không đòi "bảng không đổi từ lúc so"** (bản trên máy đòi vậy vì chỉ một người ghi file; ở đây người khác vẫn lưu trong lúc gộp): khóa mọi dòng của bảng (`FOR UPDATE`), với mỗi ô sắp ghi so giá trị **đang có** với giá trị lúc so — còn nguyên thì ghi, người khác vừa sửa thì **giữ của họ** và trả ở `canh_bao` ("Không sửa <ID> · <cột>: vừa được người khác sửa trên máy chủ — giữ giá trị của họ ("…")"), đếm ở `giu_cua_nguoi_khac`; họ vừa ghi đúng giá trị định ghi thì thôi. Dòng đề xuất xóa mà vừa bị sửa sau lúc so thì không xóa; dòng máy đọc cuối cùng của hồ sơ không xóa (`ra_soat.ly_do_khong_xoa`). Dòng thêm nhận ID `<mã>#tay<n>` kế tiếp. Mỗi dòng sửa / thêm / xóa có nhật ký trước / sau và sự kiện `ra_soat_dong` như một lần lưu thường — người đang mở bảng thấy ngay; thêm một dòng nhật ký `gop` của `ra_soat_bang` (bảng nào, các file, số ô / dòng, cảnh báo). Có ô trạng thái *Đã kiểm* / *Loại bỏ* → hẹn ghi sổ theo dõi nền (mục 5h). `chia.json` của các phần vừa gộp ghi giờ gộp.
- Test `tests/may_chu_trung_tam/test_chia_gop.py`: chia → tải ZIP → sửa bảng bằng chính `review.update_review` → nạp → so → ghi; người khác sửa cùng ô trước lúc so (xung đột) và sau lúc so (giữ của họ); bảng không có tab `_CHIA`. Thử trên trình duyệt với máy chủ trung tâm chạy trên máy dev (16/11/2026, CSDL riêng, dữ liệu giả): chia 2 phần từ hộp Chia phiên → ZIP phần 1 tải qua API có đủ bảng đã lọc, `manifest.json`, `tong_ket.json`, JSON + PDF của hồ sơ; bảng sửa bằng `review.update_review` nạp qua nút *Chọn bảng trả về* → 3 ô khác nhau (1 xung đột: gốc 1980 · bảng chính 1979 · Phần 1 1981), 1 dòng thêm; người thứ hai sửa một ô ngay trước lúc ghi → "Đã gộp vào ra_soat.xlsx: sửa 2 ô của 2 dòng, thêm 1 dòng." kèm cảnh báo giữ giá trị của người đó, phần 1 ghi giờ gộp, sổ theo dõi được hẹn ghi nền. Trên máy chủ Oracle (16/11/2026, bản `80d20044`, gọi qua Internet, địa bàn giả dựng riêng rồi xóa), kho tệp có Drive: chia 0,18 giây; ZIP mỗi phần dựng và tải trong 0,21 giây (hồ sơ giả vài chục KB) đủ bảng, manifest, tổng kết, JSON + PDF; nạp 0,14 giây, so 0,12 giây, ghi 0,13 giây — 2 ô tự gộp, 1 xung đột, 1 dòng thêm; ô người thứ hai sửa giữa lúc so và lúc ghi được giữ kèm cảnh báo; token đã dùng ghi lại → `409`.
- Thử qua HTTP thật với máy chủ chạy trên máy dev (16/11/2026, dữ liệu giả): phần có một PDF giả 325 MB — xin vé, tải bằng liên kết của vé **không kèm header đăng nhập**: byte đầu sau 0,45 giây, 325 MB trong 1,8 giây (trả lời `chunked`, không `Content-Length`), ZIP hợp lệ, dùng lại vé → `404`. Nạp + so, **dừng rồi chạy lại tiến trình máy chủ**, ghi → `409 chua_so_sanh`; so lại bằng token cũ (không nạp lại file) rồi ghi được.
- Chưa có: giữ kết quả so và vé tải qua lần khởi động lại (so lại / bấm Tải ZIP lại là xong); chưa thử tải ZIP nhiều GB thật và nút Tải ZIP trong app Bá Nin thật (WebView2).

## 5e. Hàng đợi việc có hạn thuê

Cho việc chạy lâu mà máy chủ không làm trong một yêu cầu: OCR và đọc DGN ở máy quản trị ("thợ"), xuất báo cáo (`trung_tam/viec.py`, `trung_tam/routers/viec.py`, bảng `viec`). Bảo đảm: **một việc chỉ một máy làm tại một thời điểm; máy chết giữa chừng thì việc tự về hàng đợi; máy cũ tỉnh lại không ghi đè được kết quả.** Loại việc đang có: `bao_cao` (Bước 5, máy làm việc của máy chủ — mục 5g), `buoc_2` (Bước 2 thêm thửa vào sổ theo dõi, cũng máy làm việc của máy chủ, tự xếp khi Bước 1 phân loại xong — mục 5h), `ocr` (Bước 4, máy thợ — mục 5n).

```text
cho ──nhận──▶ dang_lam ──xong──▶ xong
  ▲               │ ├──lỗi──▶ loi          (hoặc về cho nếu máy xin thử lại và còn lượt)
  └─hết hạn thuê──┘ └──hủy──▶ huy          (hủy được cả lúc đang chờ)
```

| Tuyến | Ai | Làm gì |
|---|---|---|
| `POST /api/v1/dia-ban/{id}/viec` | quyền sửa | `{loai, tham_so?, phien_ocr_id?, khoa_trung?}` → 201. `loai`: chữ thường / số / gạch dưới. Đã có việc cùng `khoa_trung` đang chờ / đang làm ở địa bàn → `409 da_co` kèm việc đó |
| `GET /api/v1/dia-ban/{id}/viec` | quyền xem | Việc của địa bàn, mới nhất trước; `?trang_thai=`, `?gioi_han=` (tối đa 200) |
| `GET /api/v1/viec/{id}` | quyền xem | Một việc: trạng thái, `tien_do` 0–100, `thong_bao`, `ket_qua`, `loi`, `han_thue`, `qua_han`, `lan_nhan` |
| `POST /api/v1/viec/{id}/huy` | quyền sửa | Hủy việc đang chờ / đang làm; việc đã kết thúc → `409 viec_da_ket_thuc` |
| `POST /api/v1/viec/nhan` | quản trị viên | Máy làm việc xin việc: `{loai: [...], dia_ban_id?, giay_thue?}` (30–3600 giây, mặc định 300) → `{viec: {...}}` hoặc `{viec: null}` |
| `POST /api/v1/viec/{id}/gia-han` | quản trị viên, đúng thiết bị đang giữ | `{lan_nhan, giay_thue?, tien_do?, thong_bao?}` — báo còn sống + tiến độ |
| `POST /api/v1/viec/{id}/xong` | như trên | `{lan_nhan, ket_qua?}` |
| `POST /api/v1/viec/{id}/loi` | như trên | `{lan_nhan, loi, thu_lai?, ket_qua?}` — `loi` là câu cho người dùng; `thu_lai` và còn lượt thì việc về hàng đợi; `ket_qua` (ví dụ nhật ký của script) chỉ ghi khi việc kết thúc ở lỗi |

- **Nhận** lấy việc cũ nhất đang chờ, hoặc đang làm mà quá hạn thuê, bằng `SELECT … FOR UPDATE SKIP LOCKED`: hai máy hỏi cùng lúc nhận hai việc khác nhau, không máy nào chờ máy nào.
- **Số lần nhận là số rào.** Mỗi lần nhận `lan_nhan` tăng 1; gia hạn / xong / lỗi phải gửi đúng `lan_nhan` của lần mình nhận **và** đúng thiết bị. Sai (việc đã sang máy khác, đã hủy, đã xong) → `409 mat_viec` kèm `hien_tai`: máy đó dừng làm, không gửi kết quả.
- Máy đang giữ mà quá hạn nhưng chưa máy nào nhận lại thì vẫn gia hạn được.
- Việc quá hạn đã nhận đủ 3 lần (`viec.SO_LAN_TOI_DA`) không giao nữa: đặt `loi` kèm câu "máy làm việc này đã ngừng giữa chừng 3 lần…".
- Lệnh ghi nhận `Idempotency-Key` (mục 5c): máy làm việc mất mạng lúc nhận / báo xong, gửi lại đúng khóa thì nhận lại chính phản hồi cũ — không đốt thêm lượt, không thành `mat_viec`.
- Mọi chuyển trạng thái phát sự kiện `viec` (gia hạn chỉ phát khi tiến độ / câu tiến độ đổi); tạo / hủy / xong / lỗi có nhật ký.
- Việc quá hạn về hàng đợi **khi có máy hỏi việc** (không có tiến trình nền quét): `qua_han: true` trong lúc chờ.
- **Việc hẹn giờ** (16/11/2026, cột `khong_truoc`): việc đang chờ mà chưa tới giờ đó thì chưa giao cho máy nào; người xếp dời giờ được. Dùng cho ghi sổ theo dõi nền (mục 5h) — các tuyến xếp việc khác không đặt, việc giao ngay như trước. `GET /api/v1/viec/{id}` trả kèm `khong_truoc`.
- Đo trên CSDL thử (test `test_nhieu_may_nhan_cung_luc_moi_viec_mot_may`, kết nối thật): 8 máy hỏi cùng lúc khi có 5 việc → 5 máy nhận 5 việc khác nhau, 3 máy nhận "không có việc".

## 5f. Hai sổ của địa bàn: danh sách đã làm và sổ bàn giao

Người dùng chốt 15/11/2026: đưa hai sổ vào CSDL **trước** khi làm Bước 5 trên máy chủ, để mọi người xem và đánh dấu bàn giao được từ app (`trung_tam/so_sach.py`, `trung_tam/routers/so_sach.py`). Quy tắc không viết lại: khóa so mã (`config.khoa_ma_ho_so`), lớp `DaLam` và cách đọc file của `scripts/da_lam.py`, tóm tắt sổ bàn giao của `scripts/ban_giao.py` (`cac_bao_cao`, `theo_ma`) đều gọi mã dùng chung với giao diện trên máy.

**Danh sách đã làm (Biểu 1)** — bảng `da_lam_nguon` (file đã nhập) + `da_lam_dong` (từng dòng: mã GCN, khóa mã, `<tờ>_<thửa>`, chủ, địa chỉ, số dòng trong sheet). Danh sách chỉ đọc, nguồn là file:
- Nhập: `python -X utf8 -m trung_tam.quan_tri nhap-da-lam bac_ninh/cam_ly [--goc <thư mục dự án có data/>]` đọc file khai ở `dia_ban.json` "da_lam" bằng `da_lam.doc`. Mỗi lần chạy **thay cả danh sách**. Có `TRUNG_TAM_KHO_TEP` thì giữ cả bản gốc của file trong kho tệp (Bước 5 trên máy chủ sẽ đọc lại đúng file).
- `GET /api/v1/dia-ban/{id}/da-lam` (quyền xem): đã nhập chưa, tên file, sheet, số mã GCN / số thửa / số dòng, lúc nhập.
- `so_sach.doc_da_lam` dựng lại đúng lớp `DaLam` từ CSDL, nên `GET /api/v1/phien-ocr/{id}/ra-soat` trả thêm `da_lam` — khung "hồ sơ của bảng đã có trong danh sách đã làm" như trang Rà soát trên máy (`ra_soat.da_lam_cua_phien` nhận thêm tham số `nguon`).

**Sổ bàn giao** — bảng `ban_giao`: mỗi dòng một hồ sơ đã bàn giao trong một báo cáo (mã, khóa mã, phiên, thôn, báo cáo, ngày bàn giao, ghi chú, số dòng, dấu nội dung, người + máy ghi, lúc ghi). Lần bàn giao hiện hành của một hồ sơ là dòng ghi sau cùng.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/ban-giao` | quyền xem | Các báo cáo đã bàn giao (mới nhất trước: tên, ngày, ghi chú, số hồ sơ, lúc ghi) + số hồ sơ đã bàn giao của địa bàn |
| `GET /api/v1/dia-ban/{id}/ban-giao/ho-so` | quyền xem | Dòng sổ — tất cả, hoặc `?bao_cao=<tên>` của một báo cáo — ở đúng dạng dòng của `ban_giao.py` |
| `POST /api/v1/dia-ban/{id}/ban-giao` | quyền sửa | Đánh dấu một báo cáo đã bàn giao: `{bao_cao, ngay?, ghi_chu?, ho_so: {mã: {phien?, thon?, dong?, dau?}}}`. Báo cáo đã đánh dấu thì **thay** (đổi ngày / ghi chú / danh sách). Không gửi `ngay` thì lấy hôm nay |
| `DELETE /api/v1/dia-ban/{id}/ban-giao?bao_cao=` | quyền sửa | Bỏ đánh dấu: xóa các dòng của báo cáo đó; dòng cũ còn nguyên trong nhật ký. Báo cáo chưa từng đánh dấu → `so_ho_so: 0` |

- `ho_so` của lệnh đánh dấu là mục "ho_so" trong `<tên báo cáo>_kiem.json` Bước 5 ghi — app gửi kèm cho tới khi báo cáo cũng nằm trên máy chủ.
- Ghi sổ của một địa bàn đi lần lượt (khóa tư vấn theo địa bàn): hai người đánh dấu cùng một báo cáo cùng lúc không trộn dòng của nhau. Hai mã chỉ khác cách viết (cùng khóa) tính là một hồ sơ.
- "Ghi lúc" (`luc`) là giờ Việt Nam không kèm múi giờ như trong file xlsx, không theo múi giờ của máy chủ hay CSDL.
- Nhập sổ đang có: `python -X utf8 -m trung_tam.quan_tri nhap-ban-giao bac_ninh/cam_ly [--ghi-de] [--goc …]` đọc `ban_giao/so_ban_giao.xlsx` bằng `ban_giao.doc`, giữ "Ghi lúc" và tên máy từng dòng. Sổ trong CSDL đã có dòng thì dừng; `--ghi-de` thay cả sổ.
- Mọi lần ghi có nhật ký (`danh_dau`, `bo_danh_dau`, `nhap`) và sự kiện `ban_giao`; lệnh ghi nhận `Idempotency-Key`.

**Giai đoạn chuyển tiếp:** giao diện trên máy và Bước 5 trên Windows vẫn đọc / ghi hai file Excel. Sổ trong CSDL là bản nhập vào cho tới khi app gọi các tuyến này; trong lúc đó muốn đồng bộ lại thì chạy `nhap-da-lam` / `nhap-ban-giao --ghi-de`.

**Đo trên máy dev (15/11/2026):** Biểu 1 thật của Cẩm Lý — 8.151 dòng, 1.692 mã GCN, 6.930 thửa — vào CSDL khớp hoàn toàn với bản đọc từ file; dựng lại `DaLam` từ CSDL 0,03 giây (đọc file: 10–20 giây vì phải tính lại công thức bằng LibreOffice); khung "hồ sơ đã làm" của Rà soát khớp trên cả 9 phiên thật. Cẩm Lý chưa có sổ bàn giao thật — phần sổ bàn giao mới thử bằng dữ liệu giả. Giao dịch hủy sau khi so, không để dữ liệu thật ở CSDL dev.

## 5g. Bước 5 (xuất báo cáo) trên máy chủ

Ai có quyền sửa địa bàn cũng xuất được báo cáo của một phiên — hoặc **một báo cáo gom nhiều phiên của xã** ("(cả xã)", 17/11/2026, đoạn *Báo cáo gom* dưới) — không cần máy quản trị bật (`trung_tam/bo_chay.py`, `trung_tam/lam_viec.py`, `trung_tam/routers/bao_cao.py`).

**Cách làm — "bộ chạy" như chế độ kho Drive** (`scripts/chay_tren_kho.py`): máy chủ dựng một **vùng tạm** có đúng cây `data/` mà `scripts/5_export_ocr_report.py` đọc — lấy từ CSDL thay vì Drive — rồi chạy script đó **không đổi** (`GTDD_DATA_ROOT` trỏ vào vùng tạm), cất báo cáo vào kho tệp, xóa vùng tạm. Mọi quy tắc của Bước 5 (ghép bảng rà soát, đạt chuẩn C/D/I/J, quy đổi tờ, danh sách đã làm, sổ bàn giao, DoiChieu, kiểm công thức bằng LibreOffice) vẫn là một bộ mã.

| Trong vùng tạm `<gốc>/data/<tỉnh>/<xã>/` | Lấy từ |
|---|---|
| `dia_ban.json` | `dia_ban.cau_hinh` — nguyên `dia_ban.json` lệnh `nhap-dia-ban` đã lưu (quy đổi tờ, địa chỉ 2 cấp…); "da_lam" trỏ về file dựng lại dưới đây |
| `thon.json` | bảng `thon` (tên theo thứ tự, tờ bản đồ, thôn cũ) |
| `dau_vao/excel/<Biểu 1>` | bảng `da_lam_dong`: mỗi dòng đặt đúng số dòng của file gốc, không công thức (khỏi chờ LibreOffice tính lại file gốc 10–20 giây) |
| `ban_giao/so_ban_giao.xlsx` | bảng `ban_giao` (`ban_giao.noi_dung`) |
| `dot/<phiên>/manifest.json`, `tong_ket.json` | `phien_ocr.manifest`, `phien_ocr.tong_ket` — lệnh `nhap-ho-so` lưu |
| `dot/<phiên>/ho_so/<Mã>/<Mã>.json` | bảng `ho_so` |
| `dot/<phiên>/<bảng rà soát>.xlsx` | bảng `ra_soat_dong` (`review.write_review` rồi `update_review` trạng thái + ghi chú người kiểm) |
| `theo_doi/THEO_DOI_GCN.xlsx` | bảng `theo_doi_thua` (`theo_doi.dung_file`) — Bước 5 đánh dấu lên file này, xong thì những ô nó đổi được đưa lại vào CSDL (mục 5h) |
| `thong_bao/so_thong_bao.json` | số Thông báo kết quả đăng ký đã cấp: `thong_bao.cap` trong `kiem` của mọi báo cáo đã cất của địa bàn (`bo_chay.so_thong_bao`; chưa cấp số nào thì không có file) — 16/11/2026 |

- **Thứ tự dòng** của bảng dựng lại là thứ tự bảng xlsx gốc (dòng nhập theo thứ tự file, dòng thêm sau ở cuối), nên STT của BIEU 01 ra như bản Windows — khác thứ tự hiển thị của `GET …/ra-soat` (theo mã hồ sơ).
- **Cột bảng gốc không có** (bảng tạo trước 05/11/2026 thiếu AJ / AK / AL / AZ): CSDL nhớ theo từng dòng ở `may._khong_cot`. Cột vắng nghĩa là "giữ giá trị máy đọc", khác ô trống (người kiểm đã xóa) — bảng dựng lại điền đúng giá trị máy đọc của JSON hồ sơ vào ô đó. Người kiểm điền ô của cột vắng thì dòng ấy có cột từ đó.
- Địa bàn đã có sổ theo dõi trong CSDL thì Bước 5 cập nhật sổ như trên máy (mục 5h); chưa có thì chạy với `--khong-cap-nhat-so`. Chưa có `--xuat-ho-so` (*Xuất kèm hồ sơ GCN/GT*: phải kéo PDF từ kho tệp vào vùng tạm và trả một ZIP lớn).
- **Báo cáo gom nhiều phiên — "(cả xã)"** (17/11/2026, như Bước 5 trên máy khi ô Địa bàn ở *(cả xã)* + ô *Kèm đơn ĐKĐĐ*): việc `bao_cao` không gắn một phiên (`phien_ocr_id` trống) mà mang `tham_so.cac_phien` — mã các phiên theo đúng thứ tự giao diện trên máy dựng (`ui/api/chay_buoc.py`): `ocr_<thôn>` của từng thôn chọn, rồi (có `kem_ddk`) `ddk_<thôn>` của các thôn đó. Phiên của thôn tính như `--ca-xa` của Bước 5 (`bo_chay.phien_cua_thon`): thôn lấy ở bảng `thon`, mã phiên bằng `config.phien_ocr_cua` / `phien_ddk_cua`, chỉ nhận phiên Bước 4 đã xong (có `manifest` + `tong_ket`). Vùng tạm có đủ `dot/<phiên>/` của **từng** phiên (tổng kết, JSON hồ sơ, bảng `ra_soat.xlsx` — báo cáo gom không chọn bảng khác), script nhận `--dot <phiên 1> <phiên 2> …` đúng như `ui/core/commands.py` dựng (test so hai danh sách tham số), nên mọi thứ của báo cáo gom vẫn là mã của Bước 5: thôn của từng dòng ở DoiChieu, quy đổi tờ theo thôn, tên `BaoCao_ThuThap_OCR_<xã>[_dotN]_<ngày>_<giờ>.xlsx`, ghi ở `bao_cao_ocr/` của địa bàn trong vùng tạm, file kiểm có `phien` (các phiên đã gom). Cất: `bao_cao.phien_ocr_id` trống, `bao_cao.cac_phien` = mã các phiên, tên trong sổ bàn giao `bao_cao_ocr/<tên file>` (như trên máy) — **migration `b6f1d3a8c920`**: `phien_ocr_id` cho phép trống, thêm cột `cac_phien`. Chế độ xuất, Phạm vi, Thông báo kết quả, sổ bàn giao, đánh dấu sổ theo dõi rồi đưa lại CSDL chạy như báo cáo một phiên (sổ theo dõi ghi phiên của đúng từng dòng). Chỉ ra **một** phiên (một thôn, không kèm đơn) thì việc là việc của riêng phiên đó — báo cáo của thôn, như trên máy. Phiên thiếu bảng `ra_soat.xlsx` → từ chối ngay khi xếp việc (`422`, câu nêu mã phiên); phiên bị xóa sau khi xếp → việc `loi` kèm câu. Phiên đang có việc OCR *Ép chạy lại* **không bị chặn** (Bước 5 đọc một bản chụp, như báo cáo một phiên — mục 5c) nhưng `GET …/bao-cao-gom` trả câu cảnh báo ở phiên đó để hộp báo cáo nói rõ. Một địa bàn một việc gom mở (`khoa_trung` `bao_cao:gom`); việc của từng phiên vẫn xếp riêng được.
- **Thông báo kết quả đăng ký đất đai** (16/11/2026, `thong_bao: true` — phiên đơn ĐKĐĐ): Bước 5 chạy `--thong-bao [--tb-so-dau N] [--tb-ngay yyyy-mm-dd]` ([cac-buoc.md](cac-buoc.md) mục 7); file Word `ThongBao_KetQua_<…>.docx` vào kho tệp, `kiem.thong_bao` giữ `tep_id`, `ten` (theo tên báo cáo đã cất, kể cả hậu tố ` (2)`) và `cap` (số mới cấp). Sổ số trong vùng tạm dựng lại từ `cap` của mọi báo cáo đã cất của địa bàn nên lần xuất sau không cấp trùng — không thêm bảng, không migration. Hai việc xuất có thông báo của **hai phiên khác nhau cùng địa bàn** chạy cùng lúc có thể cấp trùng số (khóa việc theo phiên); máy làm việc hiện làm lần lượt nên chưa xảy ra. Máy chủ không có sổ đơn của trang Nhập đơn: thông tin thông báo theo bảng rà soát.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `POST /api/v1/phien-ocr/{id}/bao-cao` | quyền sửa | Xếp việc xuất: `{bang?, tach_chua_dat?, pham_vi?, thong_bao?, tb_so_dau?, tb_ngay?}` → 201 việc loại `bao_cao` (theo dõi ở `GET /api/v1/viec/{id}`; xong thì `ket_qua.bao_cao_id`, lỗi thì `loi` là câu của Bước 5). Phiên đang có việc xuất → `409 da_co`. `pham_vi`: `chua-ban-giao` (mặc định) / `tat-ca` / `sua-sau-ban-giao`. `thong_bao: true` → kèm Thông báo kết quả đăng ký (tham số việc thêm `thong_bao`, `tb_so_dau`, `tb_ngay`; `tb_so_dau` < 1 → 422) |
| `GET /api/v1/phien-ocr/{id}/bao-cao` | quyền xem | Báo cáo đã xuất (mới nhất trước): tên, số dòng đạt chuẩn / chưa đạt, số hồ sơ, đạt kiểm công thức, trạng thái bàn giao, `thong_bao` (`{ten, so_ho_so, so}` hoặc `null`) |
| `GET /api/v1/phien-ocr/{id}/ban-giao?bang=` | quyền xem | Hồ sơ của bảng rà soát đối chiếu với sổ bàn giao của địa bàn: `tong` (`ho_so`, `ho_so_chua_kiem_het`, `da_ban_giao`, `cho_ban_giao`, `sua_sau_ban_giao`, `ma_sua` ≤ 50 mã) và `ho_so` — từng hồ sơ theo thứ tự bảng: `ma`, `so_dong`, `da_kiem`, `chua_kiem`, `loai_bo`, `tinh_trang` (`da_ban_giao` / `sua_sau_ban_giao` / `cho_ban_giao` / `chua_kiem` / `loai_bo`), `bao_cao` (tên file), `ngay`, `ghi_chu` của lần bàn giao. Không gửi `bang` → `ra_soat.xlsx` (không có thì bảng đầu); bảng lạ → `404` |
| `GET /api/v1/bao-cao/{id}/tai` | quyền xem | Tải file xlsx |
| `GET /api/v1/bao-cao/{id}/thong-bao` | quyền xem | Tải file Word Thông báo kết quả đăng ký xuất kèm; báo cáo không kèm → `404 khong_co`, tệp mất khỏi kho → `404 chua_co_tep` |
| `POST /api/v1/bao-cao/{id}/ban-giao` | quyền sửa | Đánh dấu báo cáo đã bàn giao `{ngay?, ghi_chu?}` — danh sách hồ sơ lấy từ file kiểm của chính báo cáo (mục 5f) |
| `DELETE /api/v1/bao-cao/{id}/ban-giao` | quyền sửa | Bỏ đánh dấu |
| `GET /api/v1/dia-ban/{id}/bao-cao-gom` | quyền xem | "(cả xã)" (17/11/2026): `thon` — từng thôn của địa bàn theo thứ tự, `ocr` và `ddk` là phiên `ocr_<thôn>` / `ddk_<thôn>` đã xong hoặc `null`; mỗi phiên `id`, `ma`, số dòng của bảng `ra_soat.xlsx` (`tong`, `da_kiem`, `chua_kiem`, `loai_bo`), số hồ sơ theo sổ bàn giao (`ho_so`, `ho_so_chua_kiem_het`, `da_ban_giao`, `cho_ban_giao`, `sua_sau_ban_giao`, `ma_sua`), `loi` (phiên chưa có bảng `ra_soat.xlsx` — khi đó không có số), `canh_bao` (phiên đang *Ép chạy lại*); `bao_cao` — báo cáo gom đã xuất của địa bàn (mới nhất trước, cùng khuôn với báo cáo một phiên, thêm `cac_phien`) |
| `POST /api/v1/dia-ban/{id}/bao-cao-gom` | quyền sửa | Xếp việc xuất một báo cáo gom: `{thon?, kem_ddk?, tach_chua_dat?, pham_vi?, thong_bao?, tb_so_dau?, tb_ngay?}` → 201 việc `bao_cao` có `tham_so.cac_phien`. `thon` bỏ trống = mọi thôn đã OCR xong; danh sách rỗng, thôn chưa OCR xong / không có trong bảng thôn, phiên thiếu bảng `ra_soat.xlsx` → `422`. Chỉ ra một phiên → việc của riêng phiên đó (như `POST /phien-ocr/{id}/bao-cao`). Đang có việc gom → `409 da_co` |

**Hồ sơ của bảng ↔ sổ bàn giao** (16/11/2026): cùng quy tắc với thẻ Tiến độ rà soát của Bước 5 trên máy (`scripts/ban_giao.py`) — *đã bàn giao* = mã hồ sơ (so bằng khóa mã) có trong sổ; *sửa sau bàn giao* = dấu nội dung của hồ sơ trong bảng khác dấu sổ ghi lúc bàn giao; *chờ bàn giao* = có dòng Đã kiểm mà chưa có trong sổ. Dấu trong sổ do Bước 5 tính từ **file xlsx của vùng tạm**, nên dấu tính lúc đọc phải ra đúng như vậy: `bo_chay.dong_nhu_buoc_5` dựng dòng từ CSDL mà không ghi file — cột bảng gốc không có điền giá trị máy đọc, và mỗi ô đi qua đúng đường ghi rồi đọc lại của bảng (`review._cell_value` → `sach` → `_norm_read`, như `review.da_ra_soat`; ví dụ diện tích 100 → 100.0). Test so thẳng với dấu tính từ file vùng tạm, cả bảng cũ thiếu cột — không khớp thì mọi hồ sơ đã bàn giao sẽ bị báo nhầm "sửa sau bàn giao". Thử với **Bước 5 thật** trên máy chủ chạy ở máy dev (16/11/2026, dữ liệu giả): xuất báo cáo chế độ Tách rồi đánh dấu bàn giao → hai hồ sơ của báo cáo (một hồ sơ hai dòng có ngày, năm sinh chỉ có năm, diện tích lẻ) ra đúng *Đã bàn giao*; người khác sửa một ô của hồ sơ đã bàn giao → hộp hiện cảnh báo và nhãn *Sửa sau bàn giao*. Trên máy chủ Oracle (16/11/2026, bản `80d20044`, gọi qua Internet, địa bàn giả dựng riêng rồi xóa): Bước 5 thật xuất báo cáo trong 27 giây, đánh dấu bàn giao → hai hồ sơ ra *Đã bàn giao* (dấu Bước 5 tính trên Linux khớp dấu máy chủ tính), người thứ hai sửa một ô → *Sửa sau bàn giao* kèm mã.

**Máy làm việc của máy chủ** (`trung_tam/lam_viec.py`): `python -X utf8 -m trung_tam.lam_viec [--mot-lan] [--nghi 5]` — tiến trình riêng cạnh máy chủ API (cùng `TRUNG_TAM_DB_URL`, `TRUNG_TAM_KHO_TEP`), nhận việc `bao_cao`, `buoc_2` và `cap_nhat_so` (mục 5h) trong hàng đợi (mục 5e) và làm lần lượt. Không chạy tiến trình này thì việc nằm ở trạng thái chờ. `--mot-lan`: làm hết việc đang chờ rồi thoát; `--nghi`: số giây nghỉ khi hàng đợi trống. Cần LibreOffice trên máy chủ (Bước 5 tính lại công thức để kiểm). Bước 5 lỗi (còn dòng chưa đạt chuẩn mà không tách, không còn hồ sơ chưa bàn giao…) → việc `loi` kèm đúng câu Bước 5 viết cho người dùng, không có báo cáo.

**Đo trên máy dev (15/11/2026), 5 phiên thật của Cẩm Lý đã rà soát** (`ocr_an_duc`, `ddk_an_duc`, `ocr_cho_sa`, `ddk_trung_tam`, `ddk_don_11_11`; kèm Biểu 1 thật 8.151 dòng): báo cáo xuất từ vùng tạm dựng từ CSDL so với báo cáo do chính Bước 5 xuất từ bản sao file gốc — **BIEU 01 (2.733 dòng), Chưa đạt chuẩn, DoiChieu khớp từng ô kể cả thứ tự dòng; file kiểm khớp** (số dòng, hồ sơ + dấu nội dung, hồ sơ đã làm). Dựng vùng tạm 1,4–4 giây, Bước 5 chạy 16–37 giây mỗi phiên. Dữ liệu vào CSDL dev trong một giao dịch rồi hủy; vùng tạm xóa.

**Việc xuất bị lỗi** (15/11/2026): việc kết thúc ở `loi` với câu cho người dùng trong `loi`; khi Bước 5 đã chạy thì phần cuối nhật ký của nó (đã bỏ đường dẫn vùng tạm) nằm ở `ket_qua.nhat_ky` của việc (`GET /api/v1/viec/{id}`) — Bước 5 dừng vì lỗi chương trình thì câu cho người dùng chỉ nói chung chung, lý do thật nằm ở đây. Câu Bước 5 viết cho người chạy lệnh được đổi sang thứ bấm được trên app (`bo_chay.CAU_THEO_APP`: "chạy với --tach-chua-dat" → "chọn chế độ Tách"). Trang Rà soát OCR gọi các tuyến của mục này từ hộp **Báo cáo Bước 5** ([giao-dien.md](giao-dien.md) mục 4).

## 5h. Sổ theo dõi

Sổ theo dõi của địa bàn nằm trong CSDL thay cho `THEO_DOI_GCN.xlsx` (`trung_tam/theo_doi.py`, `trung_tam/routers/so_theo_doi.py`, bảng `theo_doi_thua`): mỗi thửa một dòng, hai "tab" như hai sheet của sổ (THEO DÕI — thửa của bảng phân loại; HỒ SƠ OCR — thửa Bước 5 thêm từ hồ sơ GCN/GT). Nhiều người cùng xem và sửa cột vàng, khóa theo từng dòng. Quy tắc không viết lại: cột / danh sách chọn / mặc định của `scripts/2_gcn_tracker.py`; đọc file, kiểm thay đổi, cột Kiểm tra, khóa tìm, "đã nộp" của `ui/core/tracker_io.py`.

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/so-theo-doi` | quyền xem | `?tab=&tim=&gcn=&don=&canh_bao=&sap=&giam=&bo_qua=&gioi_han=` (tối đa 500 dòng mỗi lần): dòng của một tab theo thứ tự sổ, hoặc sắp theo cột `sap` (tăng / `giam`); `canh_bao=true`: chỉ dòng có cảnh báo ở cột Kiểm tra; cột `sap` lạ → `422` — đúng dạng dòng trang Sổ theo dõi trên máy (`tracker_io.load`: đủ cột, STT, Kiểm tra tính lại) thêm `id`, `phien_ban` — kèm `tong` (số dòng khớp), `cac_tab`, `cot`, `cot_vang`, `lua_chon`, `loc`, `su_kien_id` (con trỏ để nối `GET /api/v1/su-kien?tu=…`: trang nhận dòng người khác sửa — sự kiện `theo_doi_thua` kèm `tab` + `dong` — và lượt đổi cả loạt `theo_doi`) |
| `PATCH /api/v1/so-theo-doi/{id}` | quyền sửa | `{phien_ban, thay_doi: {cột vàng: giá trị}}`. Cột không phải cột vàng / giá trị ngoài danh sách chọn → 422; người khác vừa sửa dòng đó → 409 kèm bản mới; gửi lại giá trị đang có → `khong_doi` |

- **Lọc trong CSDL** (sổ một xã ~30.000 dòng): mỗi dòng giữ sẵn `khoa_tim` (Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ đã bỏ dấu — gõ có dấu hay không đều khớp), `da_nop_gcn`, `da_nop_don`; tính lại mỗi lần ghi.
- Nhập sổ đang có: `python -X utf8 -m trung_tam.quan_tri nhap-so-theo-doi bac_ninh/cam_ly [--ghi-de] [--goc …]` đọc cả hai sheet bằng `tracker_io.load`. Sổ còn cấu trúc cũ (thiếu cột) thì dừng — chạy Bước 2 trên máy một lần để chuyển. Dòng trống hoặc trùng Mã tờ-thửa → dừng kèm số dòng. Sổ trong CSDL đã có dòng thì dừng; `--ghi-de` thay cả sổ.
- **Bước 5 trên máy chủ cập nhật sổ này** (mục 5g): `theo_doi.dung_file` dựng lại file sổ trong vùng tạm bằng chính `write_tracker` của Bước 2; Bước 5 đánh dấu "Đã thu GCN / CCCD", mã + phiên hồ sơ, tên file, ghi chú, thêm thửa vào HỒ SƠ OCR lên file đó; `theo_doi.ap_tu_file` so file sau khi chạy với bản lúc dựng rồi đưa **đúng những ô Bước 5 đã đổi** vào CSDL. Ô mà người khác vừa sửa trong lúc Bước 5 chạy thì giữ giá trị của họ (đếm ở `giu_cua_nguoi_khac`); thửa định thêm mà đã có trong CSDL thì không thêm lần hai. Tóm tắt nằm ở `ket_qua.so_theo_doi` của việc, kèm nhật ký `cap_nhat` và sự kiện `theo_doi`.
- **Sắp theo cột và "Chỉ dòng có cảnh báo"** (16/11/2026, `theo_doi._doc_sap`): quy tắc sắp và cột Kiểm tra là mã Python dùng chung với trang trên máy (`tracker_io.sap_xep` — chuyển từ router giao diện vào lõi — và `tracker_io.check_rules`), không viết lại bằng SQL. Máy chủ lấy `id` + **đúng các ô cần** (cột sắp; sáu ô `tracker_io.COT_KIEM_TRA` khi cần cột Kiểm tra) của mọi dòng khớp bộ lọc, sắp / lọc trong bộ nhớ, rồi mới đọc đủ cột cho 500 dòng của trang. Không sắp, không lọc cảnh báo thì vẫn phân trang thẳng trong CSDL như trước. Đo trên máy dev (16/11/2026, sổ giả 30.000 dòng một tab, lần gọi thứ hai, trang 500 dòng): không sắp 0,16 giây; sắp theo Thông tin chủ 1,6 giây, theo Diện tích 1,2 giây, trang thứ 40 khi đang sắp 1,5 giây (mỗi lần gọi sắp lại từ đầu); chỉ dòng có cảnh báo 0,6 giây; sắp theo cột Kiểm tra 0,8 giây; tìm (còn 2.727 dòng) rồi sắp 0,25 giây — phần lớn thời gian là dựng khóa sắp bỏ dấu cho từng ô. Trên trình duyệt (sổ giả 34 dòng): bấm tiêu đề *Thông tin chủ* tăng → giảm ra đúng thứ tự, ô trống cuối; ô tích cảnh báo còn đúng 3 dòng của ba quy tắc. **Trên máy chủ Oracle (16/11/2026, bản `80d20044`, gọi qua Internet, địa bàn giả dựng riêng rồi xóa)** — sổ thật Cẩm Lý 28.631 dòng, chỉ đọc: không sắp 0,19 giây; sắp theo Thông tin chủ 0,64 giây, Diện tích 0,56 giây, Mã tờ-thửa 0,86 giây, cột Kiểm tra 0,55 giây; trang thứ 40 khi đang sắp 0,58 giây; chỉ dòng có cảnh báo 0,28 giây (sổ thật chưa có dòng cảnh báo nào; sổ giả 29.000 dòng ra đúng 58 dòng). Mỗi trang 500 dòng nặng khoảng 460 KB trên dây.
- **Ghi sổ nền khi lưu ở Rà soát** (16/11/2026, `trung_tam/so_nen.py`; bản trên máy: `ui/core/so_nen.py`) — sổ được đánh dấu ngay trong lúc rà soát, không chờ xuất báo cáo Bước 5:
  - `PATCH /api/v1/ra-soat-dong/{id}` và `POST …/chep` với trạng thái *Đã kiểm* / *Loại bỏ* gọi `so_nen.hen` khi địa bàn đã có sổ trong CSDL và phiên đã có tổng kết Bước 4: một **việc hẹn giờ** `cap_nhat_so` cho mỗi (phiên, bảng) — `khoa_trung` `so_nen:<id phiên>:<bảng>`. Chưa có việc mở → tạo, 60 giây nữa mới giao; việc đang chờ → dời tới 60 giây sau lần lưu này, nhưng không quá 5 phút kể từ lúc tạo (nhiều người lưu liên tục thì sổ vẫn được ghi); việc đang chạy → đánh dấu `tham_so.lai`, chạy xong máy làm việc hẹn thêm một lượt (lượt đang chạy đã đọc bảng trước lần lưu đó).
  - Máy làm việc của máy chủ (`lam_viec`, mục 5g) làm việc đó: dựng đúng vùng tạm của Bước 5 rồi chạy `5_export_ocr_report.py --dot <phiên> --chi-cap-nhat-so` **không đổi** — chỉ hồ sơ đã rà soát hết dòng, cùng quy tắc bước [5] của Bước 5 ([cac-buoc.md](cac-buoc.md) mục 6) — và đưa đúng những ô script đổi trên file sổ vào CSDL (`theo_doi.ap_tu_file`: ô người khác vừa sửa thì giữ của họ), kèm nhật ký `cap_nhat` và sự kiện `theo_doi` (trang Sổ theo dõi đang mở tự đọc lại). Tóm tắt script ghi nằm ở `ket_qua.tom_tat` của việc, `thoi_gian` là giờ Việt Nam lúc ghi.
  - Câu cho trang Rà soát (`so_nen.cau`, cùng chữ với bản trên máy — `core/so_nen.cau_trang_thai`): trả ở `so_nen` của `GET /api/v1/phien-ocr/{id}/ra-soat`, của lệnh lưu / thêm dòng chép (kèm `da_hen_so_nen`), và ở `GET /api/v1/phien-ocr/{id}/so-nen?bang=` → `{cau}` (trang hỏi lại khi nhận sự kiện `viec` loại `cap_nhat_so`). Việc lỗi → "Sổ theo dõi: lần ghi nền không chạy được — báo quản trị viên" (lý do ở `loi` / `ket_qua.nhat_ky` của việc).
  - Không hẹn khi: lưu với *Chưa kiểm*, địa bàn chưa có sổ, phiên chưa có tổng kết Bước 4 (Bước 5 không chạy được trên phiên đó).
  - Test `tests/may_chu_trung_tam/test_so_nen.py`, một test chạy **script Bước 5 thật** trên dữ liệu giả (hồ sơ kiểm hết dòng được đánh dấu, hồ sơ còn dòng chưa kiểm thì chưa). Thử trên trình duyệt với máy chủ trung tâm + máy làm việc chạy trên máy dev (CSDL riêng, dữ liệu giả, script Bước 5 thật): lưu một dòng *Đã kiểm* → câu "ghi sau 60 giây…" hiện ngay; 60 giây sau máy làm việc nhận việc, ghi xong trong 4 giây (sổ 34 dòng), câu trên trang tự đổi thành "Sổ theo dõi 06:56: 1 thửa đánh dấu · 2 hồ sơ chờ kiểm hết dòng" mà không đọc lại bảng; người thứ hai lưu thì câu về lại "ghi sau 60 giây…". **Trên máy chủ Oracle (16/11/2026, bản `80d20044`, gọi qua Internet, địa bàn giả dựng riêng rồi xóa), sổ giả 29.000 dòng, script Bước 5 thật trên Linux:** lưu một dòng *Đã kiểm*, 20 giây sau người thứ hai lưu dòng khác → vẫn một việc, được giao 84 giây sau lần lưu đầu (60 giây sau lần lưu cuối), chạy 27–33 giây mỗi lượt (dựng lại file sổ 29.000 dòng + Bước 5 + so lại); hai thửa của hai hồ sơ đã kiểm hết dòng được đánh dấu *Đã thu GCN* kèm mã hồ sơ, thửa của hồ sơ còn dòng chưa kiểm không đổi; câu trên trang thành "Sổ theo dõi 09:01: 2 thửa đánh dấu · 1 hồ sơ chờ kiểm hết dòng" (giờ Việt Nam). Lượt sau (sổ đã đủ) không ghi dòng nào. Lưu ý lúc thử: sổ giả ghi diện tích dạng "40.0" nên lượt đầu file sổ chuẩn hóa thành "40" ở 2.900 dòng — sổ thật nhập từ file (`nhap-so-theo-doi`, Bước 2) đã ở dạng chuẩn nên không gặp. Chưa thử trong app thật.

**Bước 2 trên máy chủ** (16/11/2026, `trung_tam/buoc_2.py`) — thêm thửa của một phiên Bước 1 vào sổ trong CSDL, không cần máy quản trị và **không nhập đè sổ** (trước đó phải chạy Bước 2 trên máy quản trị rồi `nhap-so-theo-doi --ghi-de`, mất mọi ô người khác đã sửa trên máy chủ). Cùng cách "bộ chạy" với Bước 5 (mục 5g): máy làm việc của máy chủ dựng vùng tạm — `dia_ban.json` + `thon.json`, `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` lấy từ **cây tệp của địa bàn** (việc Bước 1 của máy thợ ghi vào, hoặc `day_len --tep dot/<phiên>/phan_loai` — mục 5n), `theo_doi/THEO_DOI_GCN.xlsx` dựng từ CSDL (`theo_doi.dung_file`; địa bàn chưa có sổ thì không có file, Bước 2 tạo sổ mới) — rồi chạy `scripts/2_gcn_tracker.py --input …` **không đổi**. Đọc bốn sheet nguồn, bỏ dòng thiếu / lặp khóa, ghép với sổ, "Xung đột nguồn" vẫn là mã của Bước 2 ([cac-buoc.md](cac-buoc.md) mục 3).

**Không có nút, không có tuyến xếp việc** (người dùng chốt 16/11/2026: "bước 1 có kết quả thì cứ chạy luôn bước 2 nên cũng chẳng cần nút đâu nhỉ"): máy thợ báo xong việc Bước 1 **Phân loại** (`POST /api/v1/tho/viec/{id}/tep-xong`, mục 5n) thì `may_tho.ap_ket_qua_tep` xếp luôn việc `buoc_2` cho phiên đó (`may_tho.xep_buoc_2_sau_buoc_1` → `buoc_2.xep`) **trong cùng giao dịch** với ghi kết quả + báo xong — Bước 1 xong mà chưa có Bước 2 thì không xảy ra.

- **Khi nào xếp:** việc `buoc_1` chế độ `phan_loai`, script thoát 0 (`ket_qua.ma_thoat` khác 0 mà vẫn ra file thì không xếp), và cây tệp có `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` sau khi ghi (kể cả khi Bước 1 ra đúng bản cũ — không đẩy file nào). Tách theo thôn / thôn cũ không xếp (không đổi danh sách phân loại).
- **Người xếp** (`nguoi_tao_id`) = người đã xếp việc Bước 1; nhật ký `them` `viec` ghi dưới máy thợ, kèm `sau_viec` = id việc Bước 1. Kết quả của việc Bước 1 có thêm `buoc_2: {viec_id, moi}` (`null` khi phiên không có danh sách phân loại).
- **Không khóa trùng** (`khoa_trung` rỗng — trước đây `so_theo_doi`, một địa bàn một việc mở): phiên đã có việc Bước 2 đang **chờ** thì dùng việc đó (`moi: false` — nó chưa đọc gì, lúc chạy đọc bản mới nhất); việc của phiên đang **chạy** (có thể đã đọc bản cũ) hay của phiên khác thì xếp thêm một việc — với khóa trùng cũ, lượt Bước 1 xong đúng lúc đó sẽ mất Bước 2 mà không còn nút để chạy lại. Máy làm việc của máy chủ làm lần lượt, cũ trước.
- Bảng việc của khung Bước 1 ở trang Chạy bước Excel (Nơi làm = Máy chủ trung tâm) hiện cả việc `buoc_2` (*Bước 2 — Sổ theo dõi (tự chạy sau Bước 1)*, trạng thái kèm số thửa thêm / ô điền / dòng xung đột nguồn, nút Nhật ký); trang Sổ theo dõi tự đọc lại khi sổ đổi (sự kiện `theo_doi`).

- **Chỉ hai thứ về CSDL** (`theo_doi.ap_tu_file(…, chi_cot=COT_DIEN)`, như Bước 2 trên kho Drive — `ghi_tracker_sheets`): **thửa mới** nối cuối sheet THEO DÕI (cột vàng nhận giá trị mặc định của Bước 2) và **ô xã / tờ-thửa 3 cấp còn trống** của dòng cũ (`COT_DIEN`, cả dòng ở sheet HỒ SƠ OCR). Cột vàng và mọi ô khác của dòng cũ không đụng tới — người đang sửa sổ trong lúc Bước 2 chạy không mất gì; ô `COT_DIEN` mà lúc ghi đã khác bản lúc dựng thì giữ (đếm `giu_cua_nguoi_khac`). Thửa đã có trong sổ (kể cả ở sheet HỒ SƠ OCR) không thêm lần hai; chạy lại cùng phiên không ghi gì.
- **Kết quả của việc** (`ket_qua`): `so_theo_doi` = `{sua, them, giu_cua_nguoi_khac, so_moi}`; `xung_dot` = `{tong, khong_con_trong_nguon, cot, dong}` — sheet "Xung đột nguồn" Bước 2 vừa ghi, không lưu thành bảng: tổng số dòng, số thửa "không còn trong nguồn" (địa bàn chạy Bước 1 nhiều phiên thì thửa của phiên khác rơi vào đây), và 200 dòng đầu theo thứ tự `cot`; `nhat_ky` = phần cuối nhật ký của Bước 2 (bỏ đường dẫn vùng tạm). Có thay đổi thì ghi nhật ký `cap_nhat` + sự kiện `theo_doi` (`sua`, kèm `buoc_2: <phiên>`).
- Bước 2 dừng với câu ✗ (nguồn thiếu cột, không có sheet dữ liệu…) → việc `loi` kèm đúng câu đó, nhật ký ở `ket_qua.nhat_ky`; tệp nguồn có trong CSDL mà không có trong kho tệp → việc `loi` kèm câu. Sổ không đổi.
- Máy làm việc của máy chủ làm **lần lượt từng việc**, nên Bước 2 và Bước 5 của cùng một sổ không chạy chồng nhau (chạy nhiều bản `lam_viec` thì hai việc khác loại có thể chồng — khi đó vẫn an toàn theo ô, chỉ có thể thừa một thửa ở sheet HỒ SƠ OCR mà Bước 2 vừa thêm vào THEO DÕI).
- **Đo trên máy dev (16/11/2026), bản sao sổ thật của Cẩm Lý trong thư mục tạm** (29.144 dòng; danh sách phân loại `phien_2026-10-28` — 21.370 thửa bốn sheet + 7.261 thửa Đất UBND / Đất khác; không qua CSDL, so như `ap_tu_file`): dựng file sổ 10,6 giây, Bước 2 chạy 57 giây, so lại 2,5 giây; **không ô nào của dòng cũ lệch** (kể cả khi so mọi cột), 0 thửa mới, 315 dòng xung đột nguồn (đều "Thông tin chủ" trong 200 dòng đầu). Bỏ 9.000 dòng cuối của sổ rồi chạy lại: nhận đúng 1.739 thửa mới ở THEO DÕI, dòng cũ vẫn không ô nào lệch, Bước 2 chạy 45 giây. Cả vòng qua CSDL (xếp việc → máy làm việc → sổ) mới chạy với dữ liệu giả trong test (`tests/may_chu_trung_tam/test_buoc_2.py`, script Bước 2 thật); **chưa chạy trên máy chủ Oracle**. Tự xếp sau Bước 1 kiểm bằng `tests/may_chu_trung_tam/test_may_tho_buoc_1.py` (người xếp, chờ thì dùng lại, tách theo thôn / script lỗi không xếp); chưa thử trên trình duyệt từ khi bỏ nút (16/11/2026).

**Bước 3 (đơn Word hàng loạt từ sổ) không chạy trên máy chủ** — đã bỏ 16/11/2026 cùng `scripts/3_generate_forms.py` (người dùng: "Loại bỏ bước 3 đi nhé vì nó không khả thi, chúng ta không biết được ai có sổ ai không… Chưa kể những người trùng tên mà tạo nhầm thì thiệt hại rất lớn"); bỏ theo việc `buoc_3`, tuyến `POST …/buoc-3`, tuyến tải ZIP thư mục `GET …/tep/zip` (chỉ Bước 3 dùng) và khung Bước 3 ở trang Chạy bước Excel. Việc `buoc_3` cũ còn trong bảng `viec` thì máy làm việc không nhận nữa.

**Đo trên máy dev (15/11/2026), sổ thật của Cẩm Lý** (28.631 dòng THEO DÕI + 513 dòng HỒ SƠ OCR; giao dịch hủy sau khi thử):
- Nhập 4,9 giây. File dựng lại đọc ra **khớp sổ gốc từng dòng** ở cả hai sheet (dựng 10,8 giây).
- Đọc qua CSDL: trang đầu 100 dòng 36 mili giây; tìm "nguyen van" (3.432 dòng khớp) 31 mili giây; lọc đã nộp GCN 25 mili giây; trang thứ 200 59 mili giây. (Trang Sổ theo dõi trên máy đọc cả file mất khoảng 2 giây.)
- Bước 5 phiên `ocr_an_duc` có cập nhật sổ, chạy theo hai đường (vùng tạm từ CSDL / bản sao file gốc): **sổ sau khi chạy giống hệt nhau** ở cả hai sheet, tóm tắt cập nhật sổ của Bước 5 khớp; đưa về CSDL 2,1 giây (247 dòng), sổ trong CSDL sau đó đúng bằng file. Có sổ thì một lượt xuất báo cáo mất khoảng 60 giây (không sổ: khoảng 30 giây).

## 5i. Đẩy dữ liệu từ máy quản trị lên máy chủ

Các lệnh `trung_tam.quan_tri nhap-…` (mục 5c–5h) đọc file ngay trên máy chủ — chỉ dùng được khi máy chủ và thư mục `data/` cùng một máy (máy dev). Máy chủ thật không có `data/`: máy quản trị **đẩy lên qua mạng** (`trung_tam/day_len.py` ở máy quản trị, `trung_tam/routers/nhap.py` ở máy chủ).

```text
python -X utf8 -m trung_tam.day_len <tỉnh>/<xã> --may-chu <địa chỉ> [--phien <mã> …] [--moi-phien] [--ghi-de] [--bo-qua-tep] [--bo-qua-ban-do]
                                   [--ho-so-quet <đơn vị> …] [--moi-ho-so-quet] [--don-ddk <thôn> …] [--go-file-khac] [--tep <đường dẫn> …]
                                   [--keo-khai-bao | --ghi-de-khai-bao] [--goc <thư mục dự án có data/>]
```

- Đẩy theo thứ tự: địa bàn + thôn → danh sách đã làm (Biểu 1) → sổ bàn giao → sổ theo dõi → bản đồ (mục 5j; `--bo-qua-ban-do` để bỏ — bỏ luôn bước kéo quy chủ sửa trên máy chủ về máy này) → từng phiên: tổng kết Bước 4 (`manifest.json`, `tong_ket.json`), hồ sơ (JSON máy đọc + PDF), các bảng rà soát `ra_soat*.xlsx`.
- `--phien A B`: chỉ các phiên này; `--moi-phien`: mọi phiên có bảng rà soát; không có cả hai thì chỉ đẩy địa bàn + các sổ.
- `--tep A B`: đẩy file / thư mục của địa bàn (đường dẫn trong thư mục địa bàn, ví dụ `"dau_vao/excel/TDP Cẩm Lý.xlsx"`) vào cây tệp `tep_dia_ban` — đầu vào của Bước 1 chạy ở máy thợ (mục 5n); cùng đường dẫn khác nội dung thì thay.
- `--ho-so-quet A B` / `--moi-ho-so-quet`: đẩy thư mục hồ sơ quét **chờ OCR** của các đơn vị (`dau_vao/ho_so_quet/<đơn vị>/`) vào bảng `ho_so_quet` — máy thợ chạy Bước 4 từ đó (mục 5n); `--don-ddk A B`: đơn ĐKĐĐ đã ký (`dau_vao/bieu_mau_da_ky/<thôn>/`). Chỉ tải tệp máy chủ chưa có; cùng đường dẫn khác nội dung thì thay; `--go-file-khac`: file có trên máy chủ mà máy này không có thì gỡ.
- **PDF chỉ tải phần máy chủ chưa có**: máy quản trị băm sha256 từng file, hỏi máy chủ thiếu tệp nào rồi mới tải; máy chủ băm lại nội dung nhận được, lệch thì từ chối. `--bo-qua-tep`: không tải PDF (ảnh trang của hồ sơ đó chưa xem được trên máy chủ).
- **Chạy lại được, không đè việc đã làm trên máy chủ**: địa bàn / hồ sơ không đổi thì bỏ qua; sổ bàn giao, sổ theo dõi, bảng rà soát đã có dòng trên máy chủ thì máy chủ từ chối (`422 khong_nhap_duoc`) trừ khi thêm `--ghi-de`. Danh sách đã làm luôn được thay (danh sách chỉ đọc, nguồn là file).
- **Khai báo địa bàn sửa trên máy chủ không bị đè âm thầm** (17/11/2026). Khai báo sửa được ở hai nơi: file `dia_ban.json` / `thon.json` của máy quản trị và máy chủ (trang Quản trị của bản web — mục 5s; tuyến `/dia-ban`, `/thon` của app). Bước đầu của mỗi lượt đẩy gửi khai báo của máy quản trị; máy chủ xét nhật ký: lần đổi **gần nhất** của địa bàn (`them` / `sua` / `xoa` trên `dia_ban`, `thon`) là do một người làm trên máy chủ (dòng nhật ký có người làm — lượt đẩy ghi dòng không người làm) **và** bản gửi lên khác ở phần sửa được trên máy chủ (tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, danh sách thôn + thứ tự, tờ của thôn, thôn cũ — `quan_tri.nguoi_sua_khai_bao`, `khac_khai_bao`) → máy chủ **không ghi gì** của bước này, trả `giu_may_chu` `{khac, nguoi, luc}`. Lệnh in `✗ khai báo địa bàn <mã>: khai báo trên máy chủ vừa được <Gmail> sửa ở đó và khác bản của máy này (<chỗ khác>) — máy chủ GIỮ bản đang có…`, tính là một mục không đẩy được (mã thoát 1) rồi **đẩy tiếp các mục sau** (sổ, bản đồ, phiên, tệp). Chọn một trong hai rồi chạy lại:
  - `--keo-khai-bao` — máy chủ thắng: trước khi đẩy, đọc `GET /api/v1/nhap/dia-ban?ma=` rồi ghi về máy này bằng chính các hàm của `config` (`day_len.keo_khai_bao`): tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ vào `dia_ban.json` (các khóa khác của file — khai báo danh sách đã làm… — giữ nguyên; khóa giống máy chủ thì không ghi lại), danh sách thôn + tờ + thôn cũ thay cả `thon.json` (tạo sẵn thư mục hồ sơ quét của thôn mới như trang Quản trị trên máy). Hai file đang có được chép sang `data/_he_thong/sao_luu_khai_bao/<tỉnh>_<xã>_<ngày giờ>/` trước khi ghi. Lượt đẩy ngay sau đó thấy hai bên giống nhau nên ghi bình thường;
  - `--ghi-de-khai-bao` — máy quản trị thắng: máy chủ thay bằng bản gửi lên, thôn chỉ có trên máy chủ bị **xóa** (lượt đẩy thường không xóa thôn). Hai cờ không dùng cùng nhau.
  - Bản gửi lên giống phần sửa được trên máy chủ (hoặc lần đổi gần nhất là một lượt đẩy) thì ghi như trước — kể cả khóa khác của `dia_ban.json`. *Tự quyết, chưa hỏi lại người dùng:* máy chủ giữ bản của nó thay vì máy quản trị thắng như trước; chọn bên thắng theo cả khai báo, không ghép từng ô; cờ riêng chứ không dùng chung `--ghi-de` của sổ / bảng.
- Một mục lỗi không dừng các mục sau; cuối cùng in tóm tắt, mã thoát 1 nếu có mục không đẩy được.
- **Đăng nhập**: lệnh dùng phiên của app Bá Nin trên máy đó — đăng nhập bằng Gmail **quản trị** trong app với đúng địa chỉ máy chủ (phiên nằm ở Windows Credential Manager, mục `phien <địa chỉ máy chủ>.BaNin`); hoặc đặt biến môi trường `TRUNG_TAM_PHIEN`. Mọi tuyến `/api/v1/nhap/…` chỉ nhận quản trị viên.

| Tuyến (quản trị viên) | Nhận |
|---|---|
| `PUT /api/v1/nhap/dia-ban` | `{ma, ten_tinh, ten_xa, ma_xa?, cau_hinh, thon: [...], ghi_de_khai_bao?}` → địa bàn + thôn; khai báo vừa được sửa trên máy chủ và khác bản gửi lên → không ghi, trả thêm `giu_may_chu` `{khac, nguoi, luc}` (vẫn có `id`); `ghi_de_khai_bao` → thay, xóa thôn chỉ có trên máy chủ |
| `GET /api/v1/nhap/dia-ban?ma=<tỉnh/xã>` | → khai báo đang có trên máy chủ, cùng dạng thân `PUT` (`day_len --keo-khai-bao`); không có → `404` |
| `PUT /api/v1/nhap/dia-ban/{id}/da-lam` | `{ten, sheet, dong: [{dong, ma, to_thua, chu, dia_chi}]}` |
| `PUT /api/v1/nhap/dia-ban/{id}/ban-giao` | `{dong: [...], ghi_de?}` — dòng dạng `ban_giao.doc` |
| `PUT /api/v1/nhap/dia-ban/{id}/so-theo-doi` | `{theo_tab: {tab: [...]}, ghi_de?}` — dòng dạng `tracker_io.load` |
| `PUT /api/v1/nhap/dia-ban/{id}/phien-ocr/{mã phiên}` | `{manifest?, tong_ket?}` → `{id}` (tạo phiên nếu chưa có) |
| `PUT /api/v1/nhap/phien-ocr/{id}/bang/{tên bảng}` | `{dong: [...], ghi_de?}` — dòng dạng `review.read_review`, ngày là `{"ngay": …}`; cột bảng không có thì không gửi khóa |
| `POST /api/v1/nhap/tep/thieu` | `{sha256: [...]}` → `{thieu: [...]}` |
| `PUT /api/v1/nhap/tep/{sha256}` | thân = nội dung tệp (tối đa 300 MB) |
| `PUT /api/v1/nhap/phien-ocr/{id}/ho-so` | `{ho_so: [{ma, ket_qua, tep: [{ten, sha256, so_trang}]}]}` (tối đa 200 hồ sơ mỗi lần); tệp chưa có trong kho → `409 thieu_tep`, không ghi gì |
| `PUT /api/v1/nhap/dia-ban/{id}/tep` | `{tep: [{duong, sha256}]}` → cây tệp của địa bàn; tệp chưa có trong kho → `409 thieu_tep` |
| `PUT /api/v1/nhap/dia-ban/{id}/ho-so-quet` | `{loai, don_vi, tep: [{duong, sha256}], bo_khac?}` → hồ sơ quét chờ OCR của một đơn vị; tệp chưa có trong kho → `409 thieu_tep` |
| `PUT /api/v1/nhap/dia-ban/{id}/ban-do/bo` | `{chinh, bo: [{ma, ten, mau, xa_cu?, to: [...]}]}` → thay danh sách bộ; bộ / tờ không còn ở máy quản trị bị xóa (mục 5j) |
| `POST /api/v1/nhap/dia-ban/{id}/ban-do/to-khac` | `{theo_bo: {mã bộ: {tờ: sha256}}}` → `{khac: {mã bộ: [tờ]}}` — tờ máy chủ chưa có / khác |
| `PUT /api/v1/nhap/dia-ban/{id}/ban-do/to` | `{to: [{bo, so_to, sha256, noi_dung}]}` (tối đa 40 tờ; `noi_dung` = base64 của JSON gọn nén gzip; máy chủ giải nén, băm lại, lệch → `422 sai_sha256`) |
| `PUT /api/v1/nhap/dia-ban/{id}/ban-do/phan-loai` | `{tdp: [{tdp, phien, dong: {mã: dòng}}], quy_chu: {mã: giá trị}}` → thay kết quả Bước 1 + quy chủ |

Máy chủ ghi CSDL bằng đúng các hàm mà lệnh `nhap-…` dùng (phần "đọc file" và phần "ghi CSDL" đã tách: `quan_tri.ap_dia_ban`, `ho_so.ap_ho_so`, `ra_soat.nhap_bang`, `so_sach.nhap_da_lam` / `nhap_so`, `theo_doi.nhap_so`). Mỗi lần gọi có thêm một dòng nhật ký `day_len` ghi người + thiết bị đã đẩy.

**Đo trên máy dev (15/11/2026)** — máy chủ chạy thật (uvicorn) trên CSDL thử + kho tệp tạm, đẩy dữ liệu thật của Cẩm Lý qua HTTP rồi xóa sạch: địa bàn, Biểu 1 (8.151 dòng), sổ theo dõi (29.144 dòng), hai phiên `ddk_cho_sa` + `ocr_lien_phong` (249 hồ sơ, 465 PDF, 900 MB) — **36 giây**; bảng rà soát đọc lại qua API khớp file từng dòng (512 dòng, 0 lệch), ảnh trang lấy mẫu mở được hết. Đẩy lại: 6 giây, không tải tệp nào, máy chủ từ chối đè sổ theo dõi và hai bảng. Qua Internet tới máy chủ thật thì thời gian chủ yếu là tải PDF (đo ở bước dựng máy chủ).

## 5j. Bản đồ (GĐ4)

Trang Bản đồ xem được trên máy chủ trung tâm: nhiều người ở nhiều nơi cùng xem tờ, lớp tất cả tờ, Cần quy chủ và tìm thửa theo tên chủ trên bản đồ quản trị viên đã đẩy lên (`trung_tam/ban_do.py`, `trung_tam/routers/ban_do.py`; trang Vue: [giao-dien.md](giao-dien.md) mục 6 "Nơi làm"). **Đọc DGN vẫn ở máy quản trị** (cần MicroStation); máy chủ chỉ giữ tờ đã đọc.

**Một bộ quy tắc cho cả hai máy chủ.** Trạng thái / màu thửa, ghép Bước 1 + quy chủ, ghép hai bộ để so sánh, GeoJSON (đủ và gọn), cách xem tờ 2 cấp (bảng xã cũ của `dia_ban.json` "quy_doi_to" — cột `dia_ban.cau_hinh`), nhãn tờ, Cần quy chủ, tìm theo tên chủ đều gọi `ui/core/ban_do.py` như máy chủ giao diện trên máy (`geojson_gon`, `nhan_to`, `nhan_to_hai_cap`, `ten_bo`, `to_2_cap` chuyển từ `ui/api/routers/ban_do.py` sang lõi ngày 15/11/2026 để hai bên dùng chung). Dữ liệu ghép là của **chế độ máy**: Bước 1 phủ quy chủ (`phu_nhat_ky`), thửa đã sửa trên bản đồ lấy từ quy chủ (`cap_nhat_tu_nhat_ky`). Phạm vi mặc định **cả xã**; tham số `tdp` lọc như "Thôn / TDP đang làm" của máy (dưới).

| Tuyến (quyền xem địa bàn) | Như tuyến trên máy | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/ban-do/tong-quan` | `GET /api/ban-do/tong-quan` | Bộ + số tờ, danh sách tờ kèm nhãn, cách xem 2 cấp, tờ của từng thôn (bảng `thon`), có Bước 1; `che_do: 'trung_tam'`, `su_kien_id` (con trỏ sự kiện) |
| `GET …/ban-do/to?so_to=&bo_phu=&cach=` | `GET /api/ban-do/to` | Một tờ: lớp bộ chính ghép Bước 1 + quy chủ, lớp bộ so sánh, khung, tâm, lỗi đọc tờ, cảnh báo tờ đánh lại số thửa |
| `GET …/ban-do/nhieu-to?so_to=a,b,…&cach=` | `GET /api/ban-do/nhieu-to` | Lớp tất cả tờ: thuộc tính gọn, tối đa 40 tờ mỗi lần |
| `GET …/ban-do/can-quy-chu?cach=` | `GET /api/ban-do/can-quy-chu` | Thửa Bước 1 cần quy chủ, còn / tổng |
| `GET …/ban-do/tim-chu?q=` | `GET /api/ban-do/tim-chu` | Thửa Bước 1 cả xã có tên chủ chứa mọi từ đã gõ (không dấu cũng được), tối đa 200 dòng + tổng |
| `GET …/ban-do/thua?so_to=&ma=&cach=&tdp=` | `GET /api/ban-do/thua` | Tab Quy chủ của thẻ thửa: giá trị lúc mở thẻ, lý do không sửa được, sửa lần cuối lúc / bởi ai (`che_do: 'trung_tam'`, `sua_boi`) |
| `PUT …/ban-do/quy-chu` (quyền **sửa**) | `PUT /api/ban-do/quy-chu` | `{so_to, ma, gia_tri, goc, cach?, tdp?}` — tự lưu ô Tên chủ / Ghi chú đổi so với lúc mở thẻ (dưới) |
| `GET …/ban-do/dien-thoai?cach=&bo=` | — (chỉ máy chủ trung tâm) | App Bá Nin Quét: các cách xem có (`hai_cap`, `bo` [{ma, ten, so_to, xa_cu}], `chinh`), cách đang xem `xem` {cach, bo, ten} và danh sách tờ {to, nhan, phien_ban} (dưới) |
| `GET …/ban-do/dien-thoai/to?so_to=a,b,…&cach=&bo=` | — | App Bá Nin Quét: tối đa 40 tờ `{to: [{to, nhan, bo, to_cu, loi, phien_ban, thua}]}` — thửa giữ tọa độ VN-2000 + WGS84, màu trạng thái (dưới) |

`tong-quan` có thêm `tdp_ds` (TDP lọc được) và `sua_duoc` (người này có quyền sửa địa bàn — thẻ có tab Quy chủ). `to`, `nhieu-to`, `can-quy-chu`, `thua`, `quy-chu` nhận `tdp`.

- Trả **đúng dạng** của tuyến trên máy (test `tests/may_chu_trung_tam/test_ban_do.py` đẩy một địa bàn giả lên rồi so từng tuyến với giao diện trên máy đọc cùng thư mục: khớp hoàn toàn, cả theo bộ lẫn tờ 2 cấp, có / không bộ so sánh, tờ đọc lỗi). Tờ / bộ / cách xem ngoài danh sách → `422 du_lieu_sai`; chưa có bộ nào → `409 chua_co_bo`.
- **App Bá Nin Quét** (16/11/2026, `dien-thoai`, `dien-thoai/to`): điện thoại tải tờ về máy để xem không cần mạng, nên cần tọa độ **VN-2000** (vẽ, bảng tọa độ đỉnh, chép tọa độ) mà GeoJSON của trang không có (chỉ WGS84). Cách xem: bỏ trống `cach` = mặc định — **tờ 2 cấp** khi địa bàn có bảng xã cũ (mọi bộ thuộc xã cũ, nguồn đầu là lớp chính như trang Bản đồ, nhãn như `tong-quan` `hai_cap`), không thì bộ chính; `cach=` (rỗng) + `bo=<mã>` = một bộ, kể cả bộ không thuộc xã cũ nào. Tờ 2 cấp và bộ chính ghép Bước 1 + quy chủ như trang (`chu` = chủ xác minh → Bước 1 + quy chủ → bản vẽ, như `chu` của GeoJSON; `chu_ban_do` = chủ trên bản vẽ; `dia_chi` như GeoJSON); bộ khác chỉ bản vẽ. Thửa có thêm `wgs84` [lon, lat] (16/11/2026 — app vẽ chồng lên ảnh nền vệ tinh / đường phố như trang), `trang_thai` và `mau` như GeoJSON. `phien_ban` mỗi tờ = băm (dạng tờ `DT_DANG`, sha256 tờ, mốc dữ liệu ghép khi ghép Bước 1, số tờ hiện) — app chỉ tải lại tờ đổi; thêm / đổi trường thì tăng `DT_DANG` để app tải lại mọi tờ. Quyền xem địa bàn; cách xem / bộ / tờ lạ → `422 du_lieu_sai`. Test: `test_dien_thoai_to_2_cap_moi_bo_va_phien_ban`, `test_dien_thoai_sai_422`.
- **Ghi chỉ quản trị viên**, qua lệnh `day_len` (mục 5i): danh sách bộ (bộ / tờ đã bỏ ở máy quản trị thì xóa trên máy chủ) → hỏi tờ nào khác sha256 → tải các tờ đó → Bước 1 + quy chủ (thay cả bảng). Mỗi lần có thay đổi: một dòng nhật ký `day_len` / `ban_do` và sự kiện `ban_do` — trang đang mở tự đọc lại.
- **Tờ gọn** (`ban_do.to_gon`): chỉ số tờ, lỗi đọc và các khóa thửa trang dùng (số thửa, số khác, loại đất, diện tích ghi / tính, chủ, địa chỉ, ghi chú, cảnh báo, tọa độ VN-2000 + WGS84, tâm); bỏ thống kê, nguồn, tờ ứng viên… Nén gzip (`mtime=0`: cùng tờ cùng bytes); `sha256` của JSON gọn trước khi nén.
- **Bước 1 + quy chủ:** máy quản trị đọc phiên Bước 1 mới nhất của từng TDP (`paths.list_tdp(dot_dir=…)`, kể cả phiên chưa gắn TDP) bằng `nap_gd1`, và giá trị mới nhất của nhật ký quy chủ (`quy_chu.moi_nhat`) — đúng những gì trang trên máy ghép. Thửa có ở hai TDP: bản của TDP gặp trước (`thu_tu_tdp`).
- **Nhớ đệm trong tiến trình** (một tiến trình uvicorn): JSON tờ đã giải nén theo (id, sha256), tối đa 60 tờ; dữ liệu ghép theo (địa bàn, TDP) + mốc (số dòng, id lớn nhất) của `phan_loai_thua` + `quy_chu_thua` + (số dòng, id lớn nhất, tổng `phien_ban`) của `quy_chu_sua`; bản đã đóng gói từng tờ của lớp tất cả tờ theo mốc dữ liệu ghép — F5 không giải nén / ghép / đóng gói lại.
- **Quy chủ trên máy chủ** (16/11/2026): `PUT …/ban-do/quy-chu` theo mẫu tuyến ghi mục 5c — kiểm quyền **sửa** → `Idempotency-Key` → **khóa tư vấn theo thửa** (`pg_advisory_xact_lock(hashtext('quy_chu:<địa bàn>:<mã>'))`, giữ tới hết giao dịch: hai người lưu cùng thửa thì người sau đọc giá trị của người trước rồi mới so) → luật như máy: chỉ ô đổi so với `goc` (so bằng `T.chuan_so`), ô đổi mà giá trị hiện có khác `goc` → `409 du_lieu_doi` kèm `xung_dot` + `the` mới, không ghi; thửa *TDP khác* (khi gửi `tdp`) / không có trong Bước 1 → `422 khong_sua_duoc`; ô lạ / dài quá 2000 ký tự → 422 → ghi bảng **`quy_chu_sua`** (một dòng mỗi thửa, `phien_ban`; `gia_tri` = giá trị từng cột + `luc` = lúc sửa từng cột theo giờ Việt Nam như cột Thời điểm của nhật ký + TDP / Phiên / Sheet) → `nhat_ky` (`doi_tuong` `quy_chu`, trước / sau từng cột) → sự kiện `quy_chu` `{ma, cot}` → phản hồi như máy (`da_luu`, `cau`, `the`, `thua` = thuộc tính GeoJSON mới để trang vá tại chỗ).
- **Hai nguồn quy chủ, ghép theo từng cột** (`ban_do.ghep_quy_chu`): `quy_chu_thua` (nhật ký của máy quản trị, `day_len` thay cả bảng) và `quy_chu_sua` (sửa trên máy chủ, `day_len` **không đụng**). Mỗi cột Tên chủ / Ghi chú lấy bên có lúc sửa **mới hơn** (bằng nhau: máy chủ); `day_len` từ nay đẩy kèm `luc` từng cột của nhật ký (`ban_do.moi_nhat_theo_cot`), bản đẩy cũ chưa có thì dùng Thời điểm của thửa. Đẩy lại không làm mất phần sửa trên máy chủ; máy quản trị sửa cùng cột sau đó thì bản của máy thắng. Giờ hai bên so theo đồng hồ từng máy (máy chủ: giờ Việt Nam cố định +7).
- **Thôn / TDP** (16/11/2026): `tdp` = một TDP có phiên Bước 1 riêng trên máy chủ (`phan_loai_thua.tdp` khác '' — như `paths.tdp_loc` của máy: TDP không có phiên riêng thì không lọc), so không phân biệt hoa / thường (`config.chuan_tdp`); TDP khác danh sách → `422 du_lieu_sai`. Dữ liệu ghép dựng với TDP đó như máy (`gop_gd1_theo_tdp` lấy bản của TDP đang chọn cho thửa có ở hai TDP; `ghep` tô *TDP khác*; Cần quy chủ chỉ trong TDP); nhớ đệm theo (địa bàn, TDP), giữ tối đa 4 bản.
- Mốc nhớ đệm dữ liệu ghép thêm (số dòng, id lớn nhất, tổng `phien_ban`) của `quy_chu_sua` — mỗi lần quy chủ trên máy chủ là đọc lại. Lượt ghi đọc dữ liệu ghép không cất vào nhớ (phần vừa ghi chưa commit).
- Test `tests/may_chu_trung_tam/test_ban_do.py`: thẻ thửa khớp `GET /api/ban-do/thua` của máy (theo bộ, tờ 2 cấp, thửa không có trong Bước 1); lưu → tờ, Cần quy chủ, tìm tên thấy ngay, nhật ký + sự kiện; 409 khi người khác vừa sửa cùng ô (ô khác vẫn lưu được); gửi lại cùng `Idempotency-Key` ghi một lần; quyền xem → 403; đẩy lại giữ phần sửa trên máy chủ, máy quản trị sửa sau thì cột đó lấy của máy; lọc TDP khớp máy với từng TDP (tờ, lớp tất cả tờ, Cần quy chủ, thẻ). Thử trên trình duyệt (16/11/2026, máy chủ trung tâm + máy chủ giao diện trên máy dev, CSDL riêng, dữ liệu giả, phiên app giả): quy chủ một thửa từ thẻ → "Đã lưu thửa 1_2", Cần quy chủ 4 → 3, dòng cuối thẻ nêu giờ + tên người sửa; người thứ hai lưu thửa khác qua API → Cần quy chủ trên trang tự còn 2; chọn Thôn B → Cần quy chủ 2/2, thửa Thôn A tô xám. **Chưa thử trên Oracle / trong app thật.**
- **Kéo quy chủ về máy quản trị** (16/11/2026, *Tự quyết*: tự kéo mỗi lần chạy `day_len` — không thêm lệnh / nút; quản trị viên vẫn chạy `day_len` để đẩy Bước 1 mới, nên một lệnh làm cả hai chiều): phần bản đồ của `day_len` trước tiên gọi `GET /api/v1/nhap/dia-ban/{id}/ban-do/quy-chu-sua` (quản trị viên; `ban_do.ds_quy_chu_sua`), rồi `day_len.keo_quy_chu`:
  - mỗi cột đã sửa trên máy chủ thành **một dòng nhật ký quy chủ** của máy (`ban_do/nhat_ky_quy_chu.xlsx`, như quy chủ trên trang Bản đồ của máy — `ban_do.dong_nhat_ky_tu_may_chu`): Thời điểm = lúc sửa trên máy chủ, Máy = "Máy chủ trung tâm · <người sửa>", TDP / Phiên / Sheet của thửa, Cũ = giá trị mới nhất của cột đó trong nhật ký máy. Dòng đã có (cùng mã, cột, giá trị, thời điểm) không thêm lại — kéo bao nhiêu lần cũng vậy. "Mới nhất" vẫn theo cột Thời điểm (`quy_chu.moi_nhat`): máy sửa cùng cột muộn hơn thì bản của máy vẫn thắng, như ghép trên máy chủ;
  - áp vào **file phân loại Bước 1** của phiên mới nhất từng TDP có dòng mới (`quy_chu.ap_dung`, chạy ngay, không qua hàng ghi nền) — Bước 2 trên máy đọc file này nên thấy tên đã quy trên máy chủ; chạy lại Bước 1 thì áp lại từ nhật ký như mọi lần quy chủ;
  - in `✓ quy chủ trên máy chủ: kéo về N ô của M thửa vào nhật ký quy chủ, ghi K ô vào F file phân loại` (K đếm cả sheet của thửa lẫn TỔNG HỢP, và mọi giá trị nhật ký chưa có trong file). Nhật ký đang mở trong Excel → không kéo, báo để chạy lại; file phân loại đang mở / vừa bị ghi / TDP không có phiên Bước 1 trên máy → nhật ký đã có dòng, báo lỗi (mã thoát 1), chạy lại `day_len` hoặc Bước 1 để ghi vào file;
  - kéo xong mới đọc nhật ký để đẩy Bước 1 + quy chủ, nên lần đẩy đó mang luôn các dòng vừa kéo (lúc sửa từng cột trùng với máy chủ — ghép ra cùng giá trị).
- Test kéo về (`tests/may_chu_trung_tam/test_ban_do.py`): sửa trên máy chủ → `day_len` → nhật ký máy có dòng đúng, file phân loại có tên mới, trang trên máy thấy; chạy lại không thêm dòng; file phân loại đang mở → báo lỗi, nhật ký vẫn có, lần sau áp được; tuyến đọc chỉ quản trị viên.
- **Chưa có:** chế độ kho Drive ở máy quản trị (`day_len` đọc thư mục `data/` trên máy — nhật ký / file phân loại trên kho chưa nhận phần kéo về). Đọc DGN qua hàng đợi việc (máy thợ) đã có — mục 5n.

**Đo trên máy dev (15/11/2026), bộ bản đồ thật Cẩm Lý** — 4 bộ, 208 tờ, Bước 1 phiên `phien_2026-10-28` (28.631 thửa), 250 thửa quy chủ; máy chủ trung tâm (cổng 8630) và máy chủ giao diện (8632) cùng chạy trên máy, đọc cùng một bản sao dữ liệu; CSDL đo xóa sau khi thử:
- **Khớp hoàn toàn** với giao diện trên máy: tổng quan; lớp tất cả tờ cả hai cách xem (198 tờ 2 cấp, 127 tờ theo bộ); `GET …/to` 40 tờ đầu mỗi cách xem; Cần quy chủ; tìm tên ba chuỗi.
- **Đẩy lên:** lần đầu 37 giây (tải 208 tờ, 42,5 MB JSON → 7,9 MB nén). Đẩy lại: 44 giây, không tải tờ nào — phần lớn ở máy quản trị: đọc file phân loại xlsx + nhật ký quy chủ 16 giây, băm 208 tờ 7 giây; ghi Bước 1 (13 MB JSON) trên máy chủ 3 giây.
- **Nạp tất cả tờ** (lô 20 tờ, 2 lô song song như trang; Tờ 2 cấp 198 tờ, 32,8 MB): ngay sau khi khởi động / đẩy Bước 1 mới 8,8 giây (trên máy 13 giây — cả hai chủ yếu dựng dữ liệu ghép lần đầu); khi đã nhớ 0,40 giây (trên máy 0,21 giây). Theo bộ 127 tờ, 22 MB: 2,6 / 0,35 giây (trên máy 2,9 / 0,20 giây).
- **Trên trình duyệt** (cùng máy, trang Bản đồ bật Hiện tất cả tờ): đủ 198 tờ trong 1,3 giây khi máy chủ trung tâm đã nhớ (trên máy 1,4 giây); 8,2 giây lúc nhớ đệm nguội. Một tờ đã nhớ 21 mili giây; tìm tên 120–190 mili giây (tính trên 28.631 thửa mỗi lần, như trên máy). Đẩy lại trong lúc trang mở: trang tự đọc lại.
**Trên máy chủ Oracle thật (15/11/2026, qua Internet từ Việt Nam):** bộ bản đồ Cẩm Lý đẩy bằng `day_ban_do` (phiên tạm cấp qua SSH, đã thu hồi) — 19 giây, tải 208 tờ (7,9 MB nén) + 28.631 thửa Bước 1. Tổng quan 1,1 giây; 198 tờ 2 cấp lần đầu 3,4 giây, đã nhớ 0,6 giây — 32,8 MB JSON chỉ còn 4,6 MB trên dây nhờ Caddy nén gzip; một tờ 66 mili giây; tìm tên 180–370 mili giây; Cần quy chủ 2.413 / 2.414 như trên máy.

## 5k. Bản app để tự cập nhật

App Bá Nin (vỏ Windows) hỏi máy chủ này có bản mới hơn không rồi tự tải và cài ([app-windows.md](app-windows.md) mục 5d). `trung_tam/routers/ban_app.py`, hai tuyến **không cần đăng nhập** và **không kiểm `X-BaNin-Ban`** — app đã hết phiên hay đang bị chặn vì cũ (426) vẫn phải lấy được bản mới:

| Tuyến | Trả về |
|---|---|
| `GET /api/v1/ban-app/{nền}?ban=<bản đang chạy>` | `204` khi không có bản nào mới hơn (kể cả máy chủ chưa đặt `TRUNG_TAM_BAN_APP`, nền chưa phát hành, `ban.json` hỏng hay bộ cài không còn); có thì `{version, notes, pub_date, url, signature}` — đúng dạng trình cập nhật của Tauri đọc. `nền` = `windows-x86_64` |
| `GET /api/v1/ban-app/{nền}/bo-cai` | `307` chuyển tới bộ cài đang phát — link cố định gửi cho máy chưa cài app (`https://app.banin.id.vn/api/v1/ban-app/windows-x86_64/bo-cai`; link sslip.io cũ vẫn chạy); chưa phát bản nào → `404 khong_co` |
| `GET /api/v1/ban-app/{nền}/tep/{tên}` | Bộ cài. Chỉ đúng tệp `ban.json` đang ghi; tên khác → `404 khong_co`. Tệp `.apk` trả kiểu `application/vnd.android.package-archive` (điện thoại mở là cài) |
| `GET /` (cả `HEAD`) | **Trang đầu** khi mở tên miền bằng trình duyệt (`trung_tam/routers/trang_dau.py` + `trung_tam/trang_dau.html`): tên Bá Nin, nút *Tải app Windows* và *Tải Bá Nin Quét (Android)* trỏ tới `/bo-cai` của hai nền kèm số bản đang phát (nền chưa phát hành → nút mờ *Chưa phát hành*), nút chính *Vào làm việc* (đứng đầu) tới `/lam-viec/` (mục 5p) — mờ *Bản web · Sắp có* khi máy chủ chưa có bản dựng giao diện hoặc chưa đặt `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID`. Dưới ba nút là mục ngắn nói mỗi nút dùng khi nào (16/11/2026, GĐ9-4: *Vào làm việc* — làm trên trình duyệt, Gmail được cấp quyền, phiên 12 giờ, chỉ hiện khi có nút đó; *App Windows*; *Bá Nin Quét* + cách cài `.apk`). Đã đặt `TRUNG_TAM_WEB_GOC` mà mở bằng tên khác (không truy vấn) → `307` sang tên của bản web. Không JavaScript, CSP `default-src 'none'` (chỉ cho CSS viết trong trang), `nosniff`, `no-referrer`, `noindex`; ngoài số bản không ghi gì của máy chủ |

- Thư mục `TRUNG_TAM_BAN_APP/<nền>/` (máy chủ thật: `/var/lib/banin/ban_app/<nền>/`) giữ **một** bộ cài và `ban.json` `{ban, tep, chu_ky, ghi_chu, luc}` — do script chạy ở máy quản trị chép lên (bộ cài trước, `ban.json` sau cùng, rồi mới bỏ bộ cài cũ; hàm chung `chep_len` của `phat_hanh_app.py`). Không có bảng CSDL nào. Hai nền:
  - `windows-x86_64` — app Bá Nin, `trung_tam/trien_khai/phat_hanh_app.py`.
  - `android-apk` — APK Bá Nin Quét, `trung_tam/trien_khai/phat_hanh_android.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "…"] [--khong-dung | --apk <file>]`: dựng `gradlew assembleRelease` (khóa ký, client Google, máy chủ, địa bàn lấy ở `local.properties` của app — [ba-nin-quet/App/Android/README.md](../ba-nin-quet/App/Android/README.md); chạy từ thư mục dự án chính, worktree không có file đó), không ra `app-release.apk` đã ký thì dừng; chép lên tên `BaNinQuet_<versionName>.apk`, rồi hỏi lại `/bo-cai` đã trỏ đúng tệp chưa. `ban.json` của nền này **không có `chu_ky`** (APK đã ký bằng khóa phát hành Android, máy Android tự kiểm khi cài đè), nên tuyến hỏi bản mới (dạng Tauri) luôn trả `204` — APK chỉ tải qua `/bo-cai` / `/tep`. Cài đè trên điện thoại cần `versionCode` lớn hơn bản đang cài và cùng khóa ký.
- So bản theo từng số (`0.10.0` > `0.9.9`); `ban` không đọc được coi như bản thấp nhất.
- `url` dựng từ địa chỉ của chính yêu cầu (sau Caddy vẫn ra `https://<tên miền>/…` nhờ header chuyển tiếp mà uvicorn tin từ `127.0.0.1`).
- **Vì sao mở không cần đăng nhập:** bộ cài không chứa dữ liệu của người dùng nào; thứ đáng giữ là **quyền phát hành**, và quyền đó nằm ở khóa ký của quản trị chứ không ở máy chủ — app chỉ cài bộ cài đúng chữ ký (khóa công khai nằm trong app), nên ai chiếm được máy chủ cũng không đưa được bản lạ vào máy người dùng.
- Trang đầu và APK cũng không cần đăng nhập, cùng lý do: APK chỉ đóng cấu hình địa bàn (tên xã / thôn / tờ, không hồ sơ ai) và client OAuth (công khai theo thiết kế); dùng được gì vẫn phải đăng nhập Gmail được quản trị cho phép.
- Test: `tests/may_chu_trung_tam/test_ban_app.py`.

## 5l. Gói mã của thư mục Bá Nin

App cập nhật cả phần trang + bước xử lý trong thư mục Bá Nin trên máy ([app-windows.md](app-windows.md) mục 5e). Phần tách gói, loại gói, dấu Python nằm ở `trung_tam/goi_ma.py`; các tuyến ở `trung_tam/routers/goi_ma.py`.

| Tuyến | Trả về |
|---|---|
| `GET /api/v1/goi-ma/{loại}` | `goi.json` của loại đó: `{loai, ma_nguon, phien_ban_sha, ghi_chu, luc, ma: {tep, sha256, co, chu_ky, url}, python: {…, dau}}`. Chưa đặt `TRUNG_TAM_GOI_MA`, chưa phát, `goi.json` hỏng hay thiếu tệp → `404 khong_co` |
| `GET /api/v1/goi-ma/{loại}/tep/{tên}` | Một trong hai tệp ZIP `goi.json` đang ghi; tên khác → `404 khong_co` |

- **Phải đăng nhập** (`xac_thuc.DANG_NHAP_MOI_BAN`): gói chứa mã đã biên dịch (thứ gói phát hành giữ không lộ — [dong-goi.md](dong-goi.md) mục 5) và client OAuth của kho Drive.
  - Khác bộ cài app (mục 5k): bộ cài không chứa gì đáng giữ.
  - Tuyến này **không** chặn app cũ (426), để app cũ vẫn tự cập nhật được.
- **Loại** = `BaNin`, `BaNin_RaSoat`, `BaNin_DoiTen`, `BaNin_KhongOCR`, gói chế độ kho Drive thêm `_Drive`. Loại đọc từ các dòng dấu của `PHIEN_BAN.txt` (cùng chữ với `dong_goi.py` / `config.py`, test kiểm).
- **Thư mục** `TRUNG_TAM_GOI_MA/<loại>/` (máy chủ thật: `/var/lib/banin/goi_ma/<loại>/`) giữ hai tệp ZIP + `goi.json`. Không có bảng CSDL nào.
- **Dấu `python`** = sha256 của tên + cỡ các tệp ngay trong `python/` và tên các thư mục `*.dist-info`. Cùng bản Python và cùng bản từng thư viện thì cùng dấu, dù dựng lại lúc khác.
- Chữ ký do quản trị ký bằng khóa của bản cập nhật app. App kiểm, máy chủ chỉ chuyển nguyên văn.
- **Phát hành:** `trung_tam/trien_khai/phat_hanh_goi.py` ([app-windows.md](app-windows.md) mục 5e).
  - Script hỏi lại máy chủ: tuyến trả `401` = có tuyến; `404` = bản mã trên máy chủ chưa có tuyến này.
  - Thư mục và dòng `TRUNG_TAM_GOI_MA=/var/lib/banin/goi_ma` do `cai_dat.sh` thêm. Máy đã cài trước đó: chạy `dua_len.py … --cai-dat <tên miền>` một lần.
- Test: `tests/may_chu_trung_tam/test_goi_ma.py`.

## 5m. Tiếp nhận hồ sơ quét và đơn ĐKĐĐ (GĐ6, GĐ7)

Điện thoại Bá Nin Quét và app ở bất cứ đâu gửi hồ sơ quét (GCN / GT) và đơn ĐKĐĐ đã ký thẳng vào máy chủ — không cần máy quản trị bật, không cần cùng Wi-Fi như máy chủ tiếp nhận 8510 trước đây (bỏ hẳn 16/11/2026 — từ đó mọi việc điện thoại đi qua máy chủ trung tâm; mô-đun dùng chung còn ở `scripts/may_chu/`). `trung_tam/tiep_nhan.py`, `trung_tam/routers/tiep_nhan.py`, `trung_tam/routers/don_dkdd.py`.

**Quy tắc dùng chung `scripts/may_chu/`** (lấy từ máy chủ 8510 cũ, không viết lại): chuẩn hóa ảnh + lời nhắc chất lượng (`may_chu/anh.py` `chuan_hoa_anh`, `cham_anh`), mã dùng được làm thư mục (`ingest.ma_tu_thu_muc`), phần còn thiếu (`kho_tam.thieu`), kiểm lô ba mức lỗi / cần kiểm mã / cảnh báo (`may_chu/kiem_lo.py`), ghép PDF (`ingest.ghep_pdf`), khóa so mã (`config.khoa_ma_ho_so`), In cả ngày (`core/don_dang_ky.ghep_in_hai_mat`). JSON một hồ sơ cùng tên trường với `GET /api/ho-so/{id}` của máy chủ 8510 cũ (`rev` = `phien_ban`) để hàng gửi của Bá Nin Quét dùng lại nguyên.

**Hồ sơ quét** — quyền xem đọc, quyền sửa ghi:

| Tuyến | Làm gì |
|---|---|
| `GET /api/v1/dia-ban/{id}/tiep-nhan?ngay=yyyy-mm-dd\|hom-nay&cua_toi=` | Hồ sơ của ngày (lỗi / cần kiểm trước, rồi chờ chuyển, đang chụp, đã chuyển) kèm `kiem` từng hồ sơ chờ chuyển, đếm kiểm lô, số chuyển được (có / không tích "chuyển cả hồ sơ chưa kiểm mã"), các ngày có hồ sơ, thôn, `su_kien_id` |
| `GET /api/v1/dia-ban/{id}/tiep-nhan/tim?tu=` | Tìm theo mã trên mọi ngày (bỏ khoảng trắng, không phân biệt hoa thường) |
| `POST /api/v1/dia-ban/{id}/tiep-nhan` | `{thon}` → 201 hồ sơ Đang chụp (thôn phải có trong bảng `thon`); nhận `Idempotency-Key` |
| `GET /api/v1/tiep-nhan/{id}` | Một hồ sơ |
| `POST /api/v1/tiep-nhan/{id}/trang` | multipart `anh` (JPEG / PNG ≤ 25 MB), `loai` GCN / GT, `op?`, `thay?`, `may_tinh?` → `{trang, rev, da_co}`. Cùng `op` gửi lại → trang lần trước, `da_co: true`; `thay` = id trang cũ (chụp lại): trang mới vào đúng chỗ. Điện thoại: chỉ khi Đang chụp (`409 khong_dang_chup`); `may_tinh=true` (trang Tiếp nhận thay / thêm trang bằng file): nhận cả hồ sơ đã Hoàn tất chưa chuyển, trả kèm `ho_so`. Ảnh hỏng / HEIC → `422 anh_sai` |
| `DELETE /api/v1/tiep-nhan/{id}/trang/{trang}` | Xóa trang, đánh số lại; hồ sơ đã Hoàn tất giữ ít nhất một trang GCN |
| `POST /api/v1/tiep-nhan/{id}/trang/{trang}/xoay` | `{do: 90\|-90\|180, rev?}` — chỉ ghi `xoay`, ảnh gốc không đổi |
| `POST /api/v1/tiep-nhan/{id}/trang/{trang}/sua` | `{viec: doi_loai\|len\|xuong, rev?}` — chuyển GCN ↔ GT (vào cuối nhóm kia), dời trước / sau trong nhóm; hồ sơ chưa chuyển; đã Hoàn tất thì phải còn trang GCN (`422 can_gcn`); đầu / cuối nhóm → `409 het_cho` |
| `POST /api/v1/tiep-nhan/{id}/doi-nhom` | `{rev?}` — mọi trang GCN thành GT và ngược lại, giữ thứ tự |
| `POST /api/v1/tiep-nhan/{id}/trang/{trang}/nan` | **Chỉnh 4 góc** `{goc: [[x, y] × 4] \| null, rev?}` — góc 0–1 chấm trên ảnh đang hiện (đã xoay), máy chủ đổi về khung ảnh gốc (`may_chu/nan.doi_khung`) rồi ghi `tn_trang.goc`; ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF; `null` = Lấy lại ảnh gốc; tứ giác sai thứ tự / quá nhỏ → `422` trường `goc`. Trang trả `goc` (khung gốc) và `goc_hien` (khung đang hiện) |
| `POST /api/v1/tiep-nhan/{id}/trang/{trang}/doc-vung` | **Khoanh vùng mã** `{vung: [x0, y0, x1, y1]}` → `{ma, ung_vien}`: RapidOCR trên máy chủ đọc trong vùng khoanh (`goi_y_ma.doc_ma_vung`) — chỉ đọc, mã điền vào ô để người kiểm Xác nhận; máy chủ chưa có RapidOCR → `409 khong_rapidocr` (quyền xem) |
| `GET /api/v1/tiep-nhan/{id}/trang/{trang}/anh?canh=&nan=` | JPEG đã nắn + xoay (`canh` 160–2000: thu nhỏ; `nan=false`: khung Chỉnh 4 góc, chỉ xoay) |
| `PUT /api/v1/tiep-nhan/{id}/ma` | `{ma, rev?, boi: dien_thoai\|tay}` — hết cần kiểm; hồ sơ trùng / lỗi chuyển về Chờ chuyển |
| `PUT /api/v1/tiep-nhan/{id}/thon` | `{thon, rev?}` |
| `POST /api/v1/tiep-nhan/{id}/hoan-tat` | `{rev?}` — cần một trang GCN; chưa có mã thì cần kiểm |
| `POST /api/v1/tiep-nhan/{id}/mo-lai` | `{rev?}` — về Đang chụp (cờ `mo_lai`) để chụp bổ sung |
| `GET /api/v1/dia-ban/{id}/tiep-nhan/bo-sung` | **Chụp bổ sung** trên điện thoại: hồ sơ hôm nay đã Hoàn tất chưa chuyển của **mọi** máy (thiếu trước, mới trước) — điện thoại chọn rồi `mo-lai` (như `/api/ho-so/bo-sung` của máy chủ 8510 cũ) |
| `GET /api/v1/tiep-nhan/{id}/nguon-gt`, `POST /api/v1/tiep-nhan/{id}/gt-tu/{nguon_id}` | **Dùng GT của hồ sơ khác** (một chủ nhiều GCN cùng CCCD): hồ sơ cùng địa bàn, cùng ngày, chưa hủy, có GT; chép trang GT thành trang của hồ sơ đang chụp — **cùng tệp** trong kho (không chép byte), ghi `gt_chep_tu`; gửi lại cùng nguồn không chép lần hai; hồ sơ đã có GT / nguồn khác ngày, khác địa bàn, đã hủy, không GT → 409 |
| `DELETE /api/v1/tiep-nhan/{id}` | Hủy (đã chuyển → `409 da_chuyen`) |
| `POST /api/v1/dia-ban/{id}/tiep-nhan/chuyen` | `{ngay, ca_chua_kiem?, ids?}` → `{ket_qua: [{id, ma, thon, ket_qua, ghi_chu}], viec: [...]}` |
| `POST /api/v1/tiep-nhan/{id}/thu-hoi` | `{rev?}` — **Thu hồi** hồ sơ Đã chuyển về Chờ chuyển (sửa / chụp lại rồi chuyển lại). Việc OCR còn chờ → bỏ hồ sơ khỏi việc (hết hồ sơ thì hủy việc); thôn đang chạy OCR → `409 dang_ocr`; đã OCR → gỡ PDF khỏi hồ sơ quét của thôn và gỡ kết quả khỏi phiên `ocr_<thôn>` như `core/go_phien` của trang Tiếp nhận trên máy cũ: dòng rà soát của mã đặt *Loại bỏ* (ghi lý do khi chưa có ghi chú; ID dòng giữ nên lần OCR sau đánh số tiếp), bản ghi `ho_so` của mã bỏ khỏi phiên, manifest / tổng kết bỏ phần của hồ sơ (`gop_manifest` / `gop_tong_ket` của Bước 4). Chi tiết ghi ở `chuyen.thu_hoi`. Ảnh đã dọn → `409 da_don_anh` |
| `POST /api/v1/dia-ban/{id}/tiep-nhan/don-anh` | **Dọn ảnh cũ** `{truoc_ngay?}` (mặc định cách hôm nay 30 ngày) → `{truoc_ngay, ho_so, trang, tep_xoa}`: bỏ ảnh từng trang của hồ sơ đã chuyển / đã hủy nhận trước ngày đó — PDF đã ghép lúc chuyển và kết quả OCR giữ nguyên; tệp còn chỗ khác dùng (GT chép sang hồ sơ khác…) thì giữ; tệp xóa khỏi kho sau khi ghi xong; hồ sơ giữ lại với `chuyen.don_anh` (quyền sửa) |

**Máy chủ đọc mã bìa** (như `goi_y_nen` của máy chủ 8510 cũ): trang GCN 1 đổi hình (trang mới, chụp lại, xóa / dời trang, đổi nhóm, nắn 4 góc) → `bia_rev + 1`; hồ sơ chưa chuyển mà mã chưa do người / điện thoại đặt thì sau khi ghi xong (`BackgroundTasks`, phiên CSDL riêng) RapidOCR đọc bìa (`goi_y_ma.doc_ma`): luôn ghi `ma_goi_y` / `ma_ung_vien` / `ly_do_kiem`; đọc chắc → đặt mã (`ma_nguon: rapidocr`), không chắc → cần kiểm. Bìa đổi trong lúc đọc (`bia_rev` lệch) → bỏ kết quả; đọc ra như cũ → không tăng `rev`; máy chủ chưa cài RapidOCR → không ghi gì. Mã máy đọc mà bìa đổi hình → cần kiểm lại, lý do `bia_doi`.

**Chế độ tripod** (`trung_tam/routers/tripod.py`, lớp `Tripod` của `scripts/may_chu/tripod.py`): điện thoại Bá Nin Quét trên giá, người ngồi máy tính bấm Chụp — mỗi (địa bàn, tài khoản) một điện thoại tripod, app máy tính và điện thoại cùng tài khoản; trạng thái trong bộ nhớ tiến trình máy chủ. Điện thoại: `POST /api/v1/dia-ban/{id}/tripod/bat` `{rong, cao, kieu}` → `{ok, thay}`, `POST …/tripod/tat`, `GET …/tripod/lenh` (long-poll ≤ 25 s → `{lenh: {id, kieu: ho_so\|don, nhan} \| null}`; máy khác vừa bật → `409 bi_thay`), `POST /api/v1/tripod/lenh/{lenh}/anh` (multipart `anh`, `kieu`) — ảnh vào **đích ghi trong lệnh** (hồ sơ + GCN / GT + trang cần thay, hoặc đơn đang mở + mặt thẻ), lệnh hết hạn → `409 het_han`; `POST /api/v1/tripod/lenh/{lenh}/loi` `{loi}`. Máy tính: `GET /api/v1/dia-ban/{id}/tripod` → `{san_sang, thiet_bi, anh, dang_chup}`; `POST …/tripod/chup` `{kieu: ho_so, ho_so_id, loai, thay?}` \| `{kieu: don, don_mo_id, loai: truoc\|sau}` → chờ ảnh ≤ 30 s: `{anh_goc, thiet_bi, trang + ho_so \| don}`; chưa có điện thoại tripod → `409 tripod_chua_san_sang`, đang chụp ảnh trước → `409 dang_chup`, hồ sơ không Đang chụp → `409 khong_dang_chup`, điện thoại không trả lời → `504`, điện thoại báo lỗi → `502`. Lượt chờ trả kết nối CSDL về pool trước khi chờ.

**Chuyển** (thay "Chuyển vào thư mục quét và OCR" của trang Tiếp nhận trên máy cũ — bỏ 16/11/2026): giữ khóa hàng mọi hồ sơ của ngày, chỉ hồ sơ Chờ chuyển mà kiểm lô cho qua (`kiem_lo.chuyen_duoc`); mã đã có ở địa bàn — hồ sơ của một phiên OCR, hoặc hồ sơ tiếp nhận đã chuyển — → `trung`; chưa có mã → `loi_chuyen`. Hồ sơ qua được: ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" (ảnh đã xoay) vào kho tệp, `da_chuyen`, rồi **một việc `ocr` mỗi thôn** trong hàng đợi (mục 5e) với `tham_so = {nguon: "tiep_nhan", loai_ho_so: "gcn", thon, ho_so: [{id, ma, tep: [{ten, sha256}]}]}` — máy thợ (GĐ5) tải hai PDF về `dau_vao/ho_so_quet/<thôn>/<Mã>/` rồi chạy Bước 4 như hồ sơ quét thường. Việc mang `khoa_trung` = `ocr:<mã phiên>` (`ocr_<thôn>` / `ddk_<thôn>` — cùng khóa lệnh *OCR mới* của máy thợ), nên một phiên chỉ có một việc OCR mở: thôn đã có việc của tiếp nhận / nhập đơn **còn chờ** thì hồ sơ vừa chuyển được gộp vào việc đó; thôn **đang chạy** OCR (hay có việc OCR khác đang chờ) thì cả lượt chuyển bị từ chối trước khi đổi gì — `409 dang_ocr` kèm `thon`, như *Đang chạy … — chờ xong rồi chuyển* của trang Tiếp nhận trên máy cũ. Máy thợ ghi tệp vào hồ sơ quét của thôn và tải tệp qua tuyến của GĐ5.

**Đơn ĐKĐĐ đã ký** — app dựng PDF (giao diện trên máy bằng Edge, điện thoại từ mẫu Word), tải tệp lên kho theo sha256 rồi gửi bản ghi trỏ tới tệp; máy chủ không dựng lại đơn:

| Tuyến | Làm gì |
|---|---|
| `POST /api/v1/dia-ban/{id}/tep/thieu` | `{sha256: [...]}` → `{thieu}`: tệp **chưa tải lên ở địa bàn này** — kho đã có tệp (từ địa bàn khác) vẫn báo thiếu, câu trả lời không lộ kho có tệp gì (quyền sửa) |
| `PUT /api/v1/dia-ban/{id}/tep/{sha256}` | Thân = nội dung tệp ≤ 60 MB; máy chủ băm lại, lệch → `422 sai_sha256`; ghi tệp đã tải lên ở địa bàn này (bảng `tep_tai_len`) (quyền sửa) |
| `POST /api/v1/dia-ban/{id}/don` | `{ma_khach, ma, thon, ho_ten, mau, form, so_thua, nguon, tep: {don, cccd, chu_ky, truoc, sau}}` → 201. `ma_khach` (id đơn ở app) đã có → cập nhật đơn đó (200), giữ ngày lưu; đơn đó đã chuyển vào OCR / đã hủy → `409 da_chuyen`. Kèm `phien_ban` (tùy chọn — bản đã đọc; trang Nhập đơn của bản web gửi khi **sửa đơn đã lưu**, 17/11/2026) mà đơn đã đổi từ đó → `409 du_lieu_doi` kèm bản hiện tại, không đè; app / điện thoại không gửi `phien_ban` thì như trước. Mã trùng đơn khác chưa hủy → `409 trung_ma` kèm đơn kia; tệp chưa tải → `409 thieu_tep` kèm danh sách |
| `GET /api/v1/dia-ban/{id}/don?ngay=` | Cột Theo ngày: các ngày + số đơn, đơn của ngày (mới trước), tổng (đơn, thửa, thiếu CCCD, thiếu chữ ký, chưa chuyển) |
| `GET /api/v1/dia-ban/{id}/don/tim?tu=` | Theo mã / họ tên trên mọi ngày |
| `GET /api/v1/dia-ban/{id}/don/in?ngay=` | In cả ngày: một PDF in hai mặt (đơn rồi CCCD từng đơn); header `X-BaNin-Thieu` |
| `GET /api/v1/don/{id}`, `GET /api/v1/don/{id}/tep/{don\|cccd\|chu_ky\|truoc\|sau}` | Một đơn kèm form; tệp của đơn |
| `POST /api/v1/don/{id}/ky-bu` | `{phien_ban, chu_ky, don}` — chữ ký + PDF đơn dựng lại, **giữ ngày lưu**, ghi `ky_bu_luc` |
| `DELETE /api/v1/don/{id}?phien_ban=` | Hủy (đã chuyển → 409) |
| `POST /api/v1/dia-ban/{id}/don/chuyen` | `{ngay?, ids?}` — đơn đã lưu có PDF → `da_chuyen` + một việc `ocr` mỗi thôn với `loai_ho_so: "ddk"` (máy thợ tải về `dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/`, Bước 4 `--loai ddk`) |
| `GET /api/v1/dia-ban/{id}/don/chua-ky`, `POST /api/v1/don/{id}/chu-ky-cho` | **Ký bù trên điện thoại**: đơn làm trên máy tính chưa ký, chưa có chữ ký chờ (khuôn `/api/ky-bu` của máy chủ 8510 cũ); điện thoại gửi ảnh chữ ký → **chữ ký chờ** (`chu_ky_cho_*`) — máy chủ không dựng lại đơn (mẫu Word + Edge chỉ có trên máy tính): trang Nhập đơn của app máy tính dựng lại đơn kèm chữ ký, giữ ngày lưu, rồi gọi `/ky-bu` (xóa chữ ký chờ). Đơn điện thoại làm → 409 `don_dien_thoai` (ký trong đơn trên điện thoại rồi gửi lại lô), đã ký → 409 `da_ky`. `GET /api/v1/don/{id}/tep/chu_ky_cho` trả ảnh chờ |
| `GET /api/v1/dia-ban/{id}/cau-hinh-app` | Cấu hình địa bàn cho app điện thoại làm đơn (tỉnh, xã, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ) — đúng khuôn `GET /api/dia-ban` của máy chủ 8510 cũ (dựng `dia_ban.json` + `thon.json` từ CSDL vào thư mục tạm rồi đọc bằng `config.cau_hinh_app`), tên tỉnh / xã lấy từ CSDL; Bá Nin Quét ghép máy chủ trung tâm lấy bản này thay bản đóng trong APK (quyền xem) |

- Mọi tuyến ghi theo mẫu mục 5c (quyền → `Idempotency-Key` → khóa → nhật ký → sự kiện `tn_ho_so` / `don_dkdd`); lưu đơn của một địa bàn đi lần lượt (khóa tư vấn) để so trùng mã đúng.
- **Tệp theo địa bàn** (15/11/2026, bảng `tep_tai_len`): lưu đơn / ký bù chỉ nhận sha256 **đã tải lên ở đúng địa bàn đó** — người có quyền ở địa bàn B biết sha256 của một tệp địa bàn A (ảnh CCCD…) cũng không gắn được vào đơn của B rồi tải về (`409 thieu_tep`, kể cả người có quyền ở cả hai nơi); tải đủ nội dung lên ở B rồi thì dùng được. Tệp của các đơn đã có được ghi sẵn vào địa bàn của đơn khi nâng CSDL. Các tuyến khác không nhận sha256 / id tệp từ người dùng thường: hồ sơ quét máy chủ tự băm ảnh nhận được, Chuyển dùng tệp của chính bản ghi; tuyến `/api/v1/nhap/…` chỉ quản trị viên.
- **Gửi tiếp được khi mất mạng giữa chừng:** trang ảnh chống trùng bằng `op`, lệnh JSON bằng `Idempotency-Key`, tệp đơn theo sha256 (hỏi `tep/thieu` rồi chỉ tải phần thiếu), đơn theo `ma_khach`.

## 5n. Máy thợ: máy quản trị nhận việc nặng từ hàng đợi (GĐ5)

Việc cần máy quản trị Windows (GPU cho RapidOCR, khóa 9router, MicroStation) không chạy trên máy chủ: **máy thợ** — một tiến trình chạy nền trên máy quản trị — hỏi hàng đợi (mục 5e) qua API, nhận việc, chạy **nguyên script cũ** trên một vùng tạm rồi trả kết quả lên. Người dùng ở nơi khác bấm trong app là việc được xếp; không ai phải ngồi ở máy quản trị (`trung_tam/tho.py` ở máy quản trị; `trung_tam/may_tho.py`, `trung_tam/routers/tho.py`, `trung_tam/ho_so_quet.py` ở máy chủ). Loại việc đang có: `ocr` (Bước 4, cả `--loai ddk`), `buoc_1` (Bước 1 phân loại / tách theo thôn, thôn cũ), `doc_ban_do` (đọc .dgn bằng MicroStation ở máy thợ), `doi_ten_doc` / `doi_ten_doi` (Đổi tên theo mã GCN trên thư mục nằm ở máy thợ).

**Khóa thợ.** Máy thợ không nối thẳng CSDL và không dùng phiên app (hết hạn sau 30 ngày): quản trị viên cấp cho máy một **khóa thợ** — chuỗi phiên 10 năm gắn với một thiết bị loại `tho`, CSDL chỉ giữ sha256. Thu hồi như mọi thiết bị (`POST /api/v1/quan-tri/thiet-bi/{id}/thu-hoi`): máy thợ bị từ chối ngay ở lần gọi kế. Thiết bị `tho` chỉ gọi được đúng các tuyến máy thợ cần, so theo (phương thức, mẫu tuyến) đã khớp (`xac_thuc.TUYEN_CUA_THO`): `GET /toi`; nhận / gia hạn / xong / lỗi việc; gói, tệp, `ocr-xong`, `tep-xong`, `thong-tin` của `/tho`; hỏi + tải tệp, tạo phiên OCR, đẩy hồ sơ của `/nhap` — lộ khóa không thành lộ quyền quản trị (thêm người, cấp quyền, hủy việc, nhập đè bảng / sổ, gỡ hồ sơ quét). Còn lại: các tuyến `/nhap` được phép chưa buộc đúng địa bàn / phiên của việc máy đó đang giữ.

**Bật máy thợ trên máy quản trị (một lần):**

1. Mở app Bá Nin, nhập địa chỉ máy chủ, đăng nhập bằng Gmail **quản trị**.
2. `python -X utf8 -m trung_tam.tho dang-ky --may-chu https://<máy chủ>` — cấp khóa cho máy này (tên "Máy thợ <tên máy>", đổi bằng `--ten`), lưu vào Windows Credential Manager mục `khoa tho <địa chỉ>.BaNin`.
3. `python -X utf8 -m trung_tam.tho cai-tu-chay --may-chu https://<máy chủ>` — đăng ký tác vụ Task Scheduler **BaNin\May tho** (người dùng chốt 15/11/2026: Task Scheduler, độc lập với `chay_giao_dien.bat`): khi đăng nhập Windows chạy `pythonw -m trung_tam.tho giu-chay` (không cửa sổ), không giới hạn thời gian (mặc định 72 giờ của Task Scheduler bị bỏ), vẫn chạy khi máy dùng pin; chạy ngay sau khi đăng ký. Vỏ `giu-chay` chạy `chay`, chạy lại khi nó thoát (mã 3 — mã nguồn đổi sau `git pull` — thì ngay; mã khác sau 60 giây); tiến trình con gắn vào Job Object nên dừng vỏ (Task Scheduler *End*, gỡ tác vụ) là dừng cả máy thợ và Bước 4 bên dưới. Nhật ký: `%LOCALAPPDATA%\BaNin\tho\nhat_ky.txt` (quá 10 MB đổi sang `nhat_ky.1.txt`).
4. Gỡ: `python -X utf8 -m trung_tam.tho go-tu-chay --may-chu https://<máy chủ>`. Chạy tay (thấy nhật ký): `python -X utf8 -m trung_tam.tho chay --may-chu …` (`--workers` số hồ sơ OCR song song, mặc định 4; `--mot-lan` làm hết việc đang chờ rồi thoát; `--nghi` giây nghỉ khi hàng đợi trống, mặc định 10). Một máy chỉ chạy một bản cho một máy chủ (khóa file). Khóa đặt được bằng biến `TRUNG_TAM_KHOA_THO`.

**Hồ sơ quét chờ OCR** (bảng `ho_so_quet`, thay `dau_vao/ho_so_quet/<đơn vị>/` và `dau_vao/bieu_mau_da_ky/<thôn>/`): mỗi dòng một file — đường dẫn trong thư mục đơn vị như trên máy (`<Mã>/<Mã> - GCN.pdf`) + tệp trong kho tệp. Đưa lên bằng `day_len --ho-so-quet` (mục 5i), hoặc ngay trên app bằng nút **Đưa thư mục hồ sơ lên** của trang Chạy bước OCR (người có quyền sửa địa bàn — dưới đây). Việc `ocr` do phần Tiếp nhận / Nhập đơn (GĐ6–7) xếp mang tệp ngay trong tham số (`{nguon, loai_ho_so, thon, ho_so: [{id, ma, tep: [{ten, sha256}]}]}`): lúc máy thợ lấy gói, máy chủ ghi các tệp đó vào hồ sơ quét của thôn ở `<Mã>/<tên>` (như máy quản trị chép vào `dau_vao/ho_so_quet/<thôn>/<Mã>/`) và đưa tham số về dạng của lệnh xếp việc dưới đây (`may_tho.chuan_hoa_viec_ocr`). `GET /api/v1/dia-ban/{id}/ho-so-quet` liệt kê đơn vị (số tệp, số hồ sơ), thêm `?don_vi=&loai=` thì liệt kê tệp.

**Đưa hồ sơ quét / `.dgn` lên từ app** (16/11/2026) — cùng cách "chỉ tải phần máy chủ chưa có" của `day_len` (mục 5i), nhưng cho người có quyền sửa địa bàn chứ không chỉ quản trị viên: trình duyệt băm sha256 từng file, hỏi `POST /api/v1/dia-ban/{id}/tep/thieu` (lô 500), tải phần thiếu bằng `PUT /api/v1/dia-ban/{id}/tep/{sha256}` (3 file một lúc, ≤ 60 MB mỗi file — hai tuyến của đơn ĐKĐĐ, mục 5m: tệp chỉ tính là "đã có" khi đã tải lên **ở địa bàn này**), rồi gửi danh sách đường dẫn:

| Tuyến | Ai | Làm gì |
|---|---|---|
| `PUT /api/v1/dia-ban/{id}/ho-so-quet` | quyền sửa | `{loai?: gcn\|ddk, don_vi, tep: [{duong, sha256}]}` → hồ sơ quét chờ OCR của đơn vị; thêm / thay theo đường dẫn, không gỡ file khác (`{don_vi, them, thay, giu, bo}`); tệp chưa tải lên địa bàn này → `409 thieu_tep`; đường dẫn có `..` / tên đơn vị lạ → 422 |
| `PUT /api/v1/dia-ban/{id}/ban-do/dgn` | quản trị viên | `{bo, tep: [{ten, sha256}]}` → cây tệp `dau_vao/ban_do/<bộ>/<ten>`; trùng tên thì thay; bộ chưa có trên máy chủ → 422; tên không phải `.dgn` / có `/ \ : * ? " < > \|` → 422; tệp chưa tải lên → `409 thieu_tep` |

Trang chọn **thư mục của một đơn vị** (chứa các thư mục hồ sơ `<Mã>/`, như `dau_vao/ho_so_quet/<đơn vị>/` trên máy) hoặc từng file: đường dẫn tính từ thư mục đã chọn, bỏ file / thư mục ẩn như `day_len`, chỉ lấy PDF và ảnh trang (`.jpg .jpeg .png .tif .tiff`); ô Đơn vị mặc định là tên thư mục. Đẩy lại cùng thư mục thì không tải lại file nào.

**Việc OCR — một lượt:**

1. Người có quyền sửa địa bàn xếp việc: `POST /api/v1/dia-ban/{id}/ocr` `{don_vi, loai?: gcn|ddk, ghi_de?, ocr_lai?: [mã], ke_ca_da_lam?, so_may?}` — đúng các tùy chọn của Bước 4 trên máy (*Ép chạy lại*, *OCR lại hồ sơ chọn*, *Kể cả hồ sơ đã làm*); `so_may` (1–8) chia cho nhiều máy thợ (dưới đây). Mã phiên như trên máy (`ocr_<đơn vị>`, `ddk_<thôn>`); `khoa_trung` `ocr:<mã phiên>` (lô: `ocr:<mã phiên>#<lô>`) và phiên còn việc OCR mở — cả phiên hay một lô — thì không xếp thêm (`409 da_co`). Đơn vị chưa có hồ sơ quét → `422 chua_co_ho_so_quet`.
2. Máy thợ nhận việc (thuê 5 phút) và gia hạn mỗi phút kèm tiến độ — dòng `[i/N]` của Bước 4 thành `tien_do` 10–88 %, câu "OCR hồ sơ i/N"; máy chủ phát sự kiện `viec` nên app thấy tiến độ ngay.
3. Tải **gói vùng tạm** `GET /api/v1/tho/viec/{id}/goi?lan_nhan=` (ZIP): cây `data/` của địa bàn dựng từ CSDL bằng chính các hàm của Bước 5 trên máy chủ (`bo_chay.dung_dia_ban`, `ghi_ho_so_json`, `ghi_bang` — mục 5g): `dia_ban.json`, `thon.json`, Biểu 1, phiên đang OCR (`manifest.json`, `tong_ket.json`, JSON mọi hồ sơ, mọi bảng `ra_soat*.xlsx`), JSON hồ sơ đã OCR ở phiên khác của những mã có trong nguồn; kèm `_tho.json` (mã phiên, tệp cần kéo, thư mục nguồn lúc dựng). PDF kéo riêng theo sha256 (`GET /api/v1/tho/tep/{sha256}`) vào bộ đệm của máy thợ (`%LOCALAPPDATA%\BaNin\tho\tep`, tệp không dùng 14 ngày thì xóa) — lần OCR sau của cùng đơn vị không tải lại: tệp nguồn + bản PDF đã OCR của hồ sơ nguồn (Bước 4 so PDF nguồn với bản đã OCR).
4. Chạy `scripts/4_ocr_processor.py --don-vi … --workers N [--loai ddk] [--ghi-de] [--ocr-lai …] [--ke-ca-da-lam]` **không đổi** (`GTDD_DATA_ROOT` = vùng tạm, kho `local`) — mọi quy tắc của Bước 4 (bỏ hồ sơ đã làm / đã OCR, OCR lại hồ sơ chưa xong, nối dòng, đặt *Loại bỏ* dòng cũ chưa ai đụng, RapidOCR một bản ở tiến trình chính) giữ nguyên. Bước 4 dùng khóa 9router và GPU của máy thợ.
5. Đẩy kết quả: tổng kết phiên, hồ sơ có JSON mới / đổi (`day_len.day_ho_so` — PDF chỉ tải phần máy chủ chưa có; PDF hồ sơ thường trùng tệp nguồn nên không tải lại), tệp mới của thư mục nguồn (ảnh ghép thành PDF…); rồi **một lệnh** `POST /api/v1/tho/viec/{id}/ocr-xong` (`Idempotency-Key`) để máy chủ — trong cùng giao dịch, sau khi kiểm máy còn giữ việc — áp:
   - **bảng rà soát ba chiều theo ô** (`may_tho.ap_bang`, như `theo_doi.ap_tu_file` của Bước 5): máy thợ gửi dòng mới và cặp (dòng lúc dựng, dòng sau Bước 4) của dòng đổi; ô Bước 4 đổi chỉ ghi khi ô đó trên máy chủ vẫn còn giá trị lúc dựng — người rà soát sửa đúng ô ấy trong lúc OCR chạy thì giữ của họ (đếm `giu_cua_nguoi_khac`). Dòng mới nối cuối bảng (thứ tự id = thứ tự file, STT Bước 5 như trên máy); ID đã có thì thôi. Dòng người rà soát đã sửa **trên máy chủ** trước lúc dựng gói nằm sẵn trong bảng dựng lại nên Bước 4 nhận ra là đã rà soát (giữ + ⚠) như trên máy.
   - **Ép chạy lại** (`ghi_de`, Bước 4 dời kết quả cũ vào `_cu_<giờ>/`): các bảng đang có của phiên đổi tên thành `<bảng>_cu_<giờ>.xlsx` (vẫn mở được ở Rà soát), bảng mới vào nguyên.
   - **thư mục nguồn**: Bước 4 sắp hồ sơ vào thư mục `<Mã>/`, ghép ảnh thành PDF, đặt mã cho thư mục đơn → `ho_so_quet.ap_doi`: dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc dựng (người khác vừa thay file đó thì giữ), dòng thêm đã có thì thôi.
   - nhật ký `tho_ocr`, sự kiện `ra_soat_bang` (trang Rà soát đang mở đọc lại bảng) + `ho_so_quet`, rồi báo xong: `ket_qua` có `bang` / `ho_so` / `nguon` (số dòng thêm / sửa / giữ của người khác…), `nhat_ky` (phần cuối nhật ký Bước 4, bỏ đường dẫn vùng tạm), `ma_thoat`, `canh_bao` (câu ✗ cuối khi Bước 4 thoát mã khác 0 mà vẫn có kết quả — hồ sơ lỗi, trang chưa OCR), `may`, `giay`.
6. Bước 4 dừng mà không ra gì (không gọi được 9router, tên đơn vị trùng mã phiên…) → việc `loi` kèm đúng câu ✗ của Bước 4 + nhật ký trong `ket_qua`. Không có hồ sơ mới và phiên chưa có gì → xong, `khong_co_ho_so_moi`, không tạo phiên.

**Nhiều máy thợ cùng OCR một phiên** (16/11/2026, `so_may` > 1 — `may_tho.xep_ocr`, `chia_lo`, `gop_ba_chieu`): hồ sơ của đơn vị gom theo hồ sơ (thư mục cấp một `<Mã>/`, không thì mã trong tên file; file rời không đọc được mã gom vào lô 1), hồ sơ **chưa OCR** (chưa có kết quả ở phiên nào của địa bàn) chia đều thành tối đa `so_may` lô — không quá số hồ sơ chưa OCR, không còn hồ sơ mới thì là một việc như thường —, hồ sơ đã OCR rải tiếp (Bước 4 chỉ so PDF rồi bỏ qua). Mỗi lô một việc `ocr` (`tham_so.lo`, `so_lo`, `nhom` = khóa các hồ sơ của lô; trả việc lô 1 kèm `cac_viec`), phiên được tạo trước nếu chưa có. Máy thợ nhận như việc thường — **máy thợ không đổi gì**:
- Gói vùng tạm của lô chỉ có nguồn của các hồ sơ trong lô, nên Bước 4 chỉ OCR phần đó; bảng rà soát (ID dòng `<Mã>#n`), hồ sơ, thư mục nguồn của các lô không chạm nhau.
- Chỗ các lô cùng ghi là `manifest` / `tong_ket` của phiên (Bước 4 giữ mục cũ, cộng dồn số). Lúc dựng gói máy chủ cất bản đang có vào kho tệp (`tham_so.goc_lo` = {lần nhận, sha256}); lô báo xong thì máy chủ khóa dòng phiên rồi **gộp ba chiều** (bản lúc dựng → bản của lô, áp lên bản đang có): mục manifest lô thêm / bỏ, số của tong_ket cộng phần lô đổi, khóa của `ho_so_loi` / `ho_so_chua_xong` / `ocr_lai` theo từng hồ sơ, `lan_chay` nối thêm, giờ OCR bắt đầu sớm nhất / kết thúc muộn nhất.
- Không chia khi Ép chạy lại / OCR lại hồ sơ chọn (`422`). Đang có lô mở: không xếp OCR thêm cho phiên, trang Tiếp nhận / Nhập đơn không chuyển hồ sơ vào phiên (`409 dang_ocr` — `tiep_nhan._viec_mo` tính cả lô).
- Số máy thợ đang chạy không tự tính: chia nhiều lô hơn số máy thì lô dư chờ máy rảnh.

**Việc Bước 1 — chạy script trên cây tệp của địa bàn** (bảng `tep_dia_ban`, `trung_tam/tep_dia_ban.py`): bước mà đầu vào / kết quả là file (khác Bước 4 có bảng rà soát, hồ sơ riêng trong CSDL) chạy theo **kế hoạch** máy chủ lập — script, đối số, file kéo về, phạm vi đẩy lên — như kế hoạch của bộ chạy kho Drive (`scripts/kho/ke_hoach.py`), chỉ khác nơi giữ file (`may_tho.ke_hoach`).

| Tuyến | Ai | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/tep?tien_to=` | quyền xem | File của cây tệp (đường dẫn, sha256, cỡ, phiên bản, lúc sửa) |
| `GET /api/v1/dia-ban/{id}/tep/tai?duong=` | quyền xem | Tải một file (tên file gốc) |
| `PUT /api/v1/dia-ban/{id}/tep-excel?ten=` | quyền sửa | Thân = một file Excel TDP (`.xlsx` / `.xlsm` / `.xls`, ≤ 60 MB) → `dau_vao/excel/<ten>` của cây tệp, trùng tên thì thay (trang Chạy bước Excel tải lên); tên có `/ \ : * ? " < > \|` → 422 |
| `POST /api/v1/dia-ban/{id}/buoc-1` | quyền sửa | `{kieu?: phan_loai|tach_thon|tach_thon_cu, dot, moi?, cu?, da_xu_ly?, da_xu_ly_sheet?, tdp?, loc_chu?}` → 201 việc `buoc_1`; `khoa_trung` `excel:<phiên>` (một phiên một việc Bước 1 mở). Phân loại: `moi` (bắt buộc), `cu`, `da_xu_ly` là đường dẫn trong cây tệp, chưa có → `422 chua_co_tep`. Tách: phiên phải có `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` trên máy chủ; `loc_chu` như `--loc-chu` |
| `POST /api/v1/tho/viec/{id}/tep-xong` | máy đang giữ việc | `{lan_nhan, tep: [{duong, sha256, truoc?}], ket_qua?}` — ghi kết quả vào cây tệp và báo xong, một giao dịch (`Idempotency-Key`); việc Bước 1 phân loại thì xếp luôn việc `buoc_2` trong giao dịch đó (mục 5h) |

- Kế hoạch Bước 1 (`1_process_land_data.py --dot <phiên>`): kéo các file vào (`--moi` / `--cu` / `--da-xu-ly`), mọi file đã có dưới `dot/<phiên>/phan_loai/` và nhật ký quy chủ `ban_do/nhat_ky_quy_chu.xlsx` (Bước 1 áp lại tên đã quy chủ sau khi dựng file); đẩy `dot/<phiên>/phan_loai/`. Tách theo thôn / thôn cũ đọc `thon.json` (tờ của thôn, thôn cũ) của gói — từ bảng `thon`.
- Máy thợ kéo gói (`dia_ban.json`, `thon.json`, Biểu 1, `_tho.json`) + file theo kế hoạch, chạy script không đổi (`{dia_ban}` trong đối số thay bằng thư mục địa bàn của vùng tạm), rồi đẩy file mới / đổi trong phạm vi (bỏ `.tmp`, `~$…`). Máy chủ chỉ nhận file trong phạm vi kế hoạch (ngoài → 422); file trên máy chủ đã khác bản lúc kéo (người khác vừa thay) → kết quả ghi sang `<tên> (xung đột <giờ>).<đuôi>`, không đè. `ket_qua` của việc: `them` / `thay` / `giu`, `tep`, `xung_dot`, `nhat_ky`, `ma_thoat`, `canh_bao`. Script dừng mà không ra file nào → việc `loi` kèm câu ✗ của script.
- Đo (15/11/2026, máy chủ cục bộ, địa bàn giả với `thon.json` + `PHAN_LOAI_DAT.xlsx` thật của Cẩm Lý — 21.517 thửa): `day_len --tep` 3,9 giây (4,5 MB); **tách theo thôn trên máy thợ 41 giây** tới báo xong (kéo + chạy + đẩy 10 file thôn). Phân loại từ file TDP thật chưa thử (file TDP gốc không còn trên máy) — chỉ qua test với script giả.

**Đọc bản đồ DGN trên máy thợ** (việc `doc_ban_do`, cùng khuôn "kế hoạch + cây tệp" với Bước 1): file `.dgn` nằm ở cây tệp của địa bàn (`dau_vao/ban_do/<bộ>/`, đẩy bằng `day_len --tep dau_vao/ban_do/<bộ>` hoặc nút **Đưa file .dgn lên** của trang Quản trị → Bộ bản đồ — `PUT …/ban-do/dgn` ở trên); tờ đọc ra vào **bảng bản đồ của GĐ4** (`to_ban_do`, mục 5j) bằng chính hàm nhập của GĐ4 (`ban_do.dong_goi_to` + `ap_to`) — trang Bản đồ trên máy chủ thấy ngay. Không làm trùng phần lưu bản đồ.

- `POST /api/v1/dia-ban/{id}/ban-do/doc` (quản trị viên — từ 16/11/2026 đọc DGN chỉ ở trang Quản trị) `{bo, dgn?: [đường dẫn trong địa bàn], ghi_de?}` → 201 việc `doc_ban_do` (`khoa_trung` `ban_do:<bộ>`). Bộ phải có trong danh sách bộ trên máy chủ (đẩy bằng `day_len`, mục 5i — máy thợ không đổi danh sách bộ), bộ chưa có `.dgn` nào → `422 chua_co_tep`. `dgn` rỗng = mọi `.dgn` của bộ.
- Kế hoạch: `xuat_ban_do.py --bo <bộ> --dgn …` (`--ghi-de` khi chọn); kéo các `.dgn` + tờ JSON đã đọc lần trước của bộ (không `--ghi-de`: file tổng không đè tờ đọc từ file riêng); đẩy `ban_do/<bộ>/` trừ `raw/` và `*.pid`. Máy chủ ghi các tờ `<tờ>.json` vào `to_ban_do`, `ket_qua.to` = `{them, sua, khong_doi, loi}`.
- MicroStation chạy ngầm qua COM trên máy thợ như trang Quản trị → Bộ bản đồ (chỉ một lượt đọc một lúc, từ chối khi người dùng đang mở MicroStation — [cac-buoc.md](cac-buoc.md) mục 10).
- Đo (15/11/2026, máy thợ + máy chủ cục bộ, MicroStation V8i thật, bộ `cam_ly` của Cẩm Lý trên địa bàn giả): tờ 21 (54 KB) 28 giây kể cả khởi động MicroStation, 0 thửa như bản máy quản trị đã đọc; **tờ 30 (4,3 MB) 25 giây, 727 thửa — đúng bằng bản máy quản trị đã đọc**; MicroStation tắt sau khi đọc.

**Đổi tên theo mã GCN trên máy thợ** (người dùng chốt 15/11/2026: thư mục PDF quét — có khi hàng trăm GB — nằm ở máy thợ, không tải lên máy chủ). Lõi đọc / đổi là `scripts/doi_ten_gcn.py` như trang Đổi tên theo mã GCN trên máy ([cac-buoc.md](cac-buoc.md) mục 5d); bộ nhớ đọc mã nằm ở `data/_he_thong/doi_ten/` của chính máy thợ, nên kế hoạch tính lại lúc đổi khớp đúng lần đọc.

- Máy thợ khai thư mục gốc: `python -X utf8 -m trung_tam.tho chay|cai-tu-chay --may-chu … --thu-muc-doi-ten "D:\Ho so quet" …` — lúc chạy và mỗi 5 phút rảnh, máy thợ báo lên (`PUT /api/v1/tho/thong-tin`, cột `thiet_bi.thong_tin`) tên thư mục gốc + thư mục con một cấp (bỏ thư mục ẩn, `_trung`, `_goc`) kèm số PDF — không gửi đường dẫn đầy đủ.
- App: `GET /api/v1/may-tho/doi-ten` (đã đăng nhập) liệt kê máy thợ có thư mục; `POST /api/v1/dia-ban/{id}/doi-ten/doc` (quyền sửa) `{may_tho, goc, thu_muc?, llm?, gcn?, song_song?, doc_lai?}` xếp việc **đọc mã** (`song_song` 1–8, mặc định 2 — máy thợ tự kẹp theo máy nó; `doc_lai`: *Đọc lại từ đầu* — máy thợ bỏ kết quả máy đọc đã nhớ của thư mục trước khi đọc, mã đã duyệt được giữ; 17/11/2026); `POST …/doi-ten/doi` `{may_tho, goc, thu_muc?, gcn?, sua: {khóa dòng: {ma?, doi?}}}` xếp việc **đổi tên** với sửa của người dùng (như bảng kế hoạch của trang trên máy). Việc mang `tham_so.may_tho` = id thiết bị: **chỉ máy đó nhận** (`viec.nhan` lọc; máy làm việc của máy chủ không nhận). Một thư mục một việc mở (`khoa_trung` theo máy + thư mục): đang đọc thì chưa đổi được (409).
- Máy thợ chạy `python -m trung_tam.tho_doi_ten doc|doi --thu-muc <thư mục> --ra <JSON> [--llm] [--song-song N] [--gcn] [--doc-lai] [--sua <JSON>]` (tiến trình con — mất việc thì dừng cả cây): đọc thì dòng "[i/N]" thành tiến độ, xong gửi `ket_qua.ke_hoach` (mỗi dòng như `doi_ten_gcn.ke_hoach`: tên, khóa dòng, mã đề xuất, tình trạng, tick…) với ảnh cắt dòng mã đưa lên kho tệp (`anh` = sha256; app xem bằng `GET /api/v1/viec/{id}/anh/{sha256}`, quyền xem — chỉ ảnh có trong kế hoạch của việc đó); đổi thì tính lại kế hoạch với `sua` rồi `doi_ten`, `ket_qua.ket_qua` = [tên cũ, tên mới, lỗi] từng file + tên file nhật ký Excel ghi trong thư mục. Thư mục không còn khai / ngoài thư mục gốc / không có → việc lỗi kèm câu.
- **Kết quả việc từ 17/11/2026** (cho trang trên bản web bằng trang trên máy): cả hai việc trả `ke_hoach` (dòng mang đủ khóa `NEN` của lõi — [cac-buoc.md](cac-buoc.md) mục 5d), `trung_da_co` (tên đang có trong `_trung`), `nhat_ky_doc` (kết quả đọc từng file), `nhat_ky_doi_ten` `{dong, so_dong, so_lan}` (500 dòng nhật ký đổi tên mới nhất của thư mục); việc đọc thêm `so_luong` `{goi_y, toi_da}` (số luồng đọc song song của máy thợ — thanh kéo trên trang), `llm_hong`; việc đổi tên thêm `thanh_cong`, `loi` (câu kết quả + câu từng file không đổi được, `doi_ten_gcn.cau_ket_qua_doi` — cùng câu với trang trên máy) và `ke_hoach` là kế hoạch **sau khi đổi** (ảnh cũng thành sha256 trong kho tệp) — bảng trên trang tự nạp lại, không phải đọc mã lần nữa.
- **Bảng tính lại ở máy chủ**: `POST /api/v1/viec/{id}/doi-ten/ke-hoach` (quyền xem địa bàn của việc) `{gcn?, sua?: {khóa dòng: {ma?, doi?}}}` → `{bang, tom_tat, chu_thich, se_doi, so_tach, xem_truoc}` (cùng khuôn với `/api/doi-ten/ke-hoach` của trang trên máy). `may_tho.ke_hoach_doi_ten` gọi `doi_ten_gcn.tinh_lai` trên `ket_qua.ke_hoach` + `trung_da_co` của việc đọc mã / đổi tên đã xong — trùng tên mới, mã gõ sai dạng, file trùng mã chuyển vào `_trung` theo đúng lõi, trình duyệt không tự tính tên mới; không ghi gì, không xếp việc. Việc chưa xong / không có kế hoạch → 409 `chua_co_ke_hoach`; kế hoạch của máy thợ bản trước 17/11/2026 (dòng thiếu khóa `NEN`) → 409 `may_tho_cu` (cập nhật máy thợ rồi Đọc mã lại). Lúc đổi, máy thợ vẫn tự tính lại kế hoạch từ thư mục thật + `sua` — bảng trên trang chỉ để người dùng thấy trước đúng điều sẽ xảy ra.
- Đo (15/11/2026, máy thợ + máy chủ cục bộ, 3 PDF GCN quét thật đặt tên 001–003.pdf): đọc mã 17 giây (kể cả nạp RapidOCR GPU), **3/3 mã đúng**, cả 3 "Chắc" và có ảnh; đổi tên 2 giây, 3/3 file thành `<Mã>.pdf`, có `nhat_ky_doc_ma_…xlsx` + `nhat_ky_doi_ten_…xlsx` trong thư mục.

**Mất việc**: gia hạn nhận `409 mat_viec` (việc bị hủy trên app, hoặc máy thợ treo quá 5 phút và máy khác đã nhận) → máy thợ dừng Bước 4 cùng mọi tiến trình con (`taskkill /T`), bỏ vùng tạm, không gửi gì thêm. Lỗi không lường trước / không đẩy được kết quả → báo lỗi có `thu_lai` (việc về hàng đợi, tối đa 3 lần — mục 5e).

**Đo (15/11/2026)** — máy chủ trung tâm chạy trên máy dev (cổng thử, CSDL riêng), máy thợ trên cùng máy (Ryzen 9 5900HS + RTX 3070 Laptop, 9router thật), địa bàn giả với 3 hồ sơ GCN quét thật (6 PDF, 4,6 MB) chép vào vùng thử:
- `day_len --ho-so-quet`: 5,4 giây (6 tệp).
- Việc OCR đầu: **66 giây** từ lúc máy thợ khởi động tới báo xong — kéo gói + 6 tệp 0,3 giây, Bước 4 (`--workers 2`, 14 trang LLM, tọa độ ô RapidOCR GPU) 60 giây, đẩy kết quả 0,15 giây; máy chủ có 3 hồ sơ, bảng 4 dòng, ảnh trang mở được.
- Xếp lại không có hồ sơ mới: 2 giây; Bước 4 "bỏ qua 3 hồ sơ đã OCR" (so PDF nguồn với bản đã OCR đúng), không dòng / ô nào đổi — bảng dựng lại từ CSDL đọc ra khớp bảng gốc.
- Người rà soát đặt *Đã kiểm* + ghi chú một dòng trên máy chủ, rồi *OCR lại hồ sơ chọn* hồ sơ đó: 72 giây; dòng đã kiểm giữ nguyên (Bước 4 báo ⚠ như trên máy), dòng cũ chưa ai đụng thành *Loại bỏ* "Đã OCR lại lúc …", 2 dòng mới nối cuối, JSON hồ sơ cập nhật.
- Tác vụ Task Scheduler chưa đăng ký thử trên máy (chỉ thử vỏ `giu-chay` chạy tay: nhật ký, chạy lại, dừng vỏ thì máy thợ con dừng theo).

**Lô thật qua máy chủ Oracle (16/11/2026)**: máy thợ của máy quản trị chạy nền bằng Task Scheduler (`cai-tu-chay`, 4 luồng) nối `https://129-221-140-229.sslip.io`; địa bàn giả tạm với 2 tờ `.dgn` của Cẩm Lý (`day_len --tep`, 4,3 MB, 13 giây), xếp đọc tờ 30 → máy thợ nhận trong vài giây, **26 giây từ lúc xếp tới xong** (máy thợ 21 giây), 727 thửa vào bảng bản đồ trên Oracle; xong thì xóa địa bàn giả. Máy thợ không còn ghi một dòng nhật ký `httpx` mỗi lần hỏi hàng đợi (10 giây) — trước đó nhật ký phình khoảng 1 MB/ngày.

**Trên app** (giao diện Vue, **Nơi làm** = Máy chủ trung tâm — chọn ở trang Cài đặt, áp cho mọi trang; địa bàn theo ô Địa bàn làm việc góc phải trên, [giao-dien.md](giao-dien.md) mục 2.9; mã ở `ui/web/src/components/may_tho/`): mỗi khung có bảng **Việc ở máy thợ** của địa bàn (trạng thái, % tiến độ + câu máy thợ báo, "máy thợ mất liên lạc" khi quá hạn thuê, thời gian + tên máy khi xong, Hủy việc đang mở, Nhật ký), tự hỏi lại mỗi 3 giây khi có việc đang mở.
- **Chạy bước OCR**: Bước 4 — bảng đơn vị có hồ sơ quét chờ OCR (GCN / đơn ĐKĐĐ, số hồ sơ, số tệp), nút **Đưa thư mục hồ sơ lên** (hộp chọn thư mục / file, Loại, Đơn vị, tiến độ đọc → tải → ghi), ô **Chia cho N máy thợ** (1–8, tắt khi Ép chạy lại), nút Xếp OCR từng đơn vị (lô hiện ở bảng việc dạng *OCR Bước 4 — Thôn A · lô 2/3*), hai ô Ép chạy lại / Kể cả hồ sơ đã làm như trên máy; kết quả xem ở trang Rà soát OCR (Bước 5 ở đó).
- **Chạy bước Excel**: Bước 1 (Phân loại / Tách theo thôn / Tách theo thôn cũ) — tải file Excel TDP lên máy chủ (`tep-excel`), chọn TDP mới / cũ / Biểu 1 trong các file đã có, mã phiên mới hoặc phiên đã có kết quả; bảng file kết quả của phiên, Tải về. Phân loại xong thì máy chủ tự chạy Bước 2 (mục 5h); bảng **Việc Bước 1 (máy thợ) và Bước 2 (máy chủ)** hiện cả hai.
- **Đổi tên theo mã GCN**: chọn máy thợ → thư mục → thư mục con, công tắc *Nối -GCN vào tên* / *Đối chiếu bằng model OCR*, thanh *Số luồng đọc song song*, **Đọc mã** (thư mục đã đọc: thêm **Đọc lại từ đầu**); bảng kế hoạch của việc gần nhất (ảnh cắt dòng mã, sửa mã, tick Đổi — máy chủ tính lại theo ô sửa, báo *Trùng tên mới* / *Mã gõ sai dạng* trước khi đổi), nút "Đổi tên K file" → hộp **Xác nhận** rồi mới xếp việc; đổi xong hiện câu kết quả + lỗi từng file, bảng tự nạp lại; khối gập *Kết quả đọc từng file*, *Nhật ký đổi tên*; rời trang khi còn dòng đã sửa thì hỏi lại ([giao-dien.md](giao-dien.md) mục 3d).
- **Quản trị → Bộ bản đồ** (`components/quan_tri_ban_do/BoBanDoTrungTam.vue`, chỉ quản trị viên — chỗ đọc DGN duy nhất từ 16/11/2026, người dùng: "nút đọc dgn ở máy thợ là sao ?, trong phần quản trị chúng ta đã xử lý phần này rồi mà"; trang Bản đồ chỉ xem / quy chủ): bảng bộ trên máy chủ (số `.dgn` trên cây tệp, tờ đã đọc), bấm dòng để chọn bộ; khối file `.dgn` của bộ: **Đưa file .dgn lên**, bảng file có ô chọn, **Đọc ở máy thợ** (cả bộ hoặc các file đã chọn), ô *Đọc lại cả tờ đã đọc*, bảng **Việc đọc bản đồ**. Thêm / sửa / bỏ bộ vẫn làm ở chế độ Trên máy này rồi đẩy danh sách bộ lên.

**Chưa có:** file lớn hơn 60 MB đưa lên từ app (vẫn qua `day_len`, ≤ 300 MB).

## 5o. Lớp bảo mật chung khi mở ra Internet (GĐ9-4)

`trung_tam/bao_mat.py` — một middleware ASGI bọc mọi yêu cầu (16/11/2026, chuẩn bị bản web — [ban-web.md](ban-web.md) mục 3). Gắn ở `ung_dung.py` **trong** CORS, nên trả lời 429 / 413 của nó vẫn có header CORS và trang trong app đọc được câu báo.

| Phần | Quy tắc |
|---|---|
| IP thật | Kết nối đến từ `127.0.0.1` / `::1` (Caddy trên máy) thì lấy phần tử **cuối** của `X-Forwarded-For`; nơi khác thì bỏ header đó. uvicorn mặc định cũng làm vậy (`proxy_headers`, `FORWARDED_ALLOW_IPS=127.0.0.1`) |
| Giới hạn tần suất | `POST /api/v1/dang-nhap/google` và `POST /api/v1/dang-nhap/ma-ghep`: mỗi IP tối đa **10 lần / 60 giây** mỗi tuyến (cửa sổ trượt, tính cả lần đúng lẫn sai), quá → `429 qua_nhieu_lan` + `Retry-After`. Đếm trong bộ nhớ: uvicorn chạy một tiến trình; khởi động lại là đếm lại. Mỗi lần bị chặn ghi một dòng `quá giới hạn tần suất · <tuyến> · IP <ip>` vào nhật ký dịch vụ |
| Cỡ thân | Có header `Authorization`: trần **300 MB** (= tuyến lớn nhất, `PUT /api/v1/nhap/tep`); không có: trần **1 MB** — tuyến không đăng nhập chỉ nhận JSON đăng nhập, mà FastAPI đọc hết thân trước khi kiểm phiên. `Content-Length` quá trần → `413 qua_lon` trước khi đọc; thân không có `Content-Length` (chunked) thì đếm khi đọc, quá trần cũng `413`. Trần riêng của từng tuyến tải lên giữ nguyên. Caddy chặn thêm ở 320 MiB (mục 9) |
| Header | Mọi trả lời: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`. Trả lời HTML chưa tự đặt CSP gắn `bao_mat.CSP_WEB` + `Permissions-Policy: camera=(), microphone=(), geolocation=()` — không xét đường dẫn hay tên miền: HTML duy nhất không tự đặt CSP là bản web (SPA, ở `https://banin.id.vn`, đường dẫn do GĐ9-1 chốt). Tuyến tự đặt header (trang đầu `/`, CSP chặn hết script) giữ của nó; tuyến HTML mới không phải bản web thì tự đặt CSP riêng. HSTS ở Caddy |

**`CSP_WEB`** = CSP của [ban-web.md](ban-web.md) mục 2, thêm: `img-src` ảnh nền trang Bản đồ (`https://mt1.google.com`, `https://server.arcgisonline.com`, `https://tile.openstreetmap.org` — `ui/web/src/components/chung/ban-do/ban-do-leaflet.ts`) và `blob:` (ảnh trang, PDF tải bằng fetch rồi mở bằng URL blob); `frame-src 'self' blob:` (khung in ẩn của PDF). Thêm nguồn ngoài mới vào SPA (ảnh nền, phông chữ, script) thì thêm vào `CSP_WEB` cùng lần, không thì trình duyệt chặn khi chạy bản web.

Test: `tests/may_chu_trung_tam/test_bao_mat.py` — không cần CSDL thử.

**Thử trên máy chủ Oracle (16/11/2026, bản `44fdd412`, gọi qua Internet tới `https://banin.id.vn`, không đăng nhập — chỉ đọc và vài lần đăng nhập sai có chủ ý):**

| Điểm thử | Kết quả |
|---|---|
| Header của `/lam-viec/` và đường của router (`/lam-viec/ra_soat_ocr`) | CSP đúng `CSP_WEB` (hai băm script của khung in đơn có mặt), `Permissions-Policy`, `nosniff`, `Referrer-Policy: same-origin`, `X-Robots-Tag: noindex`, `no-cache`, HSTS `max-age=31536000` của Caddy; `<base href="/lam-viec/">` |
| Trang đầu `/` | CSP riêng `default-src 'none'`, `no-referrer`, HSTS |
| Màn đăng nhập trên trình duyệt thật | Nút Google vẽ ra, bảng điều khiển không có lỗi CSP |
| `assets/*` | Tệp có băm: `Cache-Control: public, max-age=31536000, immutable`; tên không có → `404 khong_co` |
| Đường lạ | `/lam-viec/assets/..%2f…`, `/lam-viec/..%5c…`, `/lam-viec/.env`, `/.env`, `/.git/config`, `/docs`, `/redoc`, `/openapi.json`, tuyến API không có → `404 khong_co` (câu tiếng Việt, không lộ đường dẫn). `/lam-viec/..%2f..%2fetc/passwd`, `/lam-viec/%2e%2e/…`, `/lam-viec//etc/passwd` (không đuôi tệp) → trả trang của bản web như mọi đường của router, không trả tệp nào ngoài bản dựng |
| Tuyến dữ liệu khi chưa đăng nhập / phiên bịa | `401 chua_dang_nhap`; sai phương thức → `405 sai_phuong_thuc` |
| Tên miền | `http://` → `308` sang `https://` (Caddy); `app.banin.id.vn/` và `app.banin.id.vn/lam-viec/…` → `307` sang `banin.id.vn` giữ đường dẫn; `app.banin.id.vn/?ghep=…` và `/api/v1/…` không chuyển |
| CORS | Yêu cầu dò trước (`OPTIONS`) từ nguồn gốc lạ → `400`, trả lời không có `Access-Control-Allow-Origin` |
| Giới hạn tần suất | 12 lần `POST /api/v1/dang-nhap/google` liền nhau với token bịa: 10 lần đầu `401 token_sai`, từ lần 11 `429 qua_nhieu_lan` + `Retry-After: 58`; tự ghi `X-Forwarded-For` lạ vẫn `429`; tuyến `ma-ghep` đếm riêng, tuyến khác không bị chặn |
| Cỡ thân | Chưa đăng nhập, khai `Content-Length` 2 MB → `413 qua_lon` *tối đa 1 MB* trong 0,2 giây, trước khi gửi thân; có `Authorization`, khai 310 MB và 400 MB → `413` *tối đa 300 MB* |

Chưa thử: các trang sau khi đăng nhập dưới CSP thật bằng công cụ tự động (người dùng đã đăng nhập Google và in PDF ở trang Nhập đơn trên Oracle ngày 16/11/2026 — không gặp chặn).

## 5p. Bản web `/lam-viec/` (GĐ9)

Mở `https://banin.id.vn` (trang đầu, nút *Vào làm việc*) hay thẳng `https://banin.id.vn/lam-viec/` bằng trình duyệt, đăng nhập Google, làm thẳng trên máy chủ này — không cài app. `app.banin.id.vn` (tên app gọi API, cùng máy chủ) chuyển trang sang `banin.id.vn` khi đặt `TRUNG_TAM_WEB_GOC`. Kế hoạch và các giai đoạn: [ban-web.md](ban-web.md). `trung_tam/routers/web.py`:

| Tuyến | Trả về |
|---|---|
| `GET /lam-viec` | `307` → `/lam-viec/` (hay sang `TRUNG_TAM_WEB_GOC` khi đang ở tên khác — mọi đường `/lam-viec/…` cũng vậy) |
| `GET /lam-viec/{đường dẫn}` (cả `HEAD`) | Tệp trong bản dựng giao diện (`TRUNG_TAM_WEB_DIST`, mặc định `ui/web/dist`). Đường không có tệp (đường của router trang: `/lam-viec/ra_soat_ocr`…) → `index.html` với `<base href="/lam-viec/">` thay cho `<base href="/">`. `assets/*` không có tệp → tìm trong bản dựng của bản trước (`TRUNG_TAM_WEB_DIST_CU`), không có nữa → `404 khong_co` (tên có đuôi khác không có tệp cũng vậy); chưa có bản dựng (hoặc bản dựng cũ không có `<base href="/">`) → `404` *Bản web chưa có trên máy chủ này.* |
| `GET /api/v1/web/cau-hinh` | `{google_client_id}` — client Web cho nút đăng nhập (`''` = chưa bật). Không cần đăng nhập |

- **Một bản dựng cho hai nơi:** `ui/web` dựng với Vite `base: './'` và `index.html` có `<base href="/">`; máy chủ giao diện trên máy phục vụ nguyên, máy chủ này thay `<base>` lúc trả trang. Router của trang lấy gốc từ `document.baseURI` — [giao-dien.md](giao-dien.md) mục 2.10.
- **Header của trang:** CSP = `bao_mat.CSP_WEB` (mục 5o — script chỉ của trang + Google Identity Services, ảnh nền trang Bản đồ, `frame-ancestors 'none'`), `Permissions-Policy` tắt camera / micro / định vị, `nosniff`, `Referrer-Policy: same-origin`, `X-Robots-Tag: noindex`, `no-cache`. `assets/*` (tên có băm): cache một năm `immutable`.
- **Đường dẫn ra ngoài thư mục bản dựng** (`..`, mã hóa phần trăm, đường tuyệt đối) không bao giờ trả tệp: so sau khi resolve.
- **Đưa bản mới lên khi tab còn mở** (16/11/2026 — người dùng gặp ở Nhập đơn sau khi đưa `5bccdda8` lên: nhật ký có `GET /lam-viec/assets/nhap_don-….css|js` → `404`, trang thiếu CSS, vỡ bố cục): tên `assets/*` đổi theo băm, tab đang mở giữ `index` của bản trước trong bộ nhớ nên xin chunk tên cũ khi sang trang chưa tải. Hai lớp: (1) máy chủ còn phục vụ `assets/*` của bản trước (`TRUNG_TAM_WEB_DIST_CU`, chỉ thư mục `assets/` của nó; trang luôn là bản đang chạy) — tab cũ chạy tiếp bản trước tới khi tải lại; (2) trang gặp lỗi tải chunk thì tự tải lại một lần tới đúng trang đang mở (`ui/web/src/api/tai-lai-chunk.ts`, [giao-dien.md](giao-dien.md) mục 2.10) — khi đưa hai bản liền nhau. Thử trên trình duyệt (đổi bản dựng dưới chân một tab đang mở): trước sửa, bấm Nhập đơn thì chunk `404`, không vào được trang; sau sửa, không có bản trước thì tab tự tải lại vào `/lam-viec/nhap_don` bản mới, có bản trước thì vào ngay bằng chunk cũ.
- **Đăng nhập:** trang lấy ID token bằng Google Identity Services, gửi `POST /api/v1/dang-nhap/google` với `thiet_bi.loai = 'web'` (mục 5b) — phiên hạn 12 giờ. Trang giữ chuỗi phiên trong `sessionStorage` của thẻ và gửi bằng `Authorization` như app (không cookie → không CSRF). Quyền kiểm như mọi tuyến.
- **Đưa lên:** `dua_len.py` gói thêm `ui/web/dist` (bản dựng CI đã commit vào `main` sau mỗi lần gộp). Bật đăng nhập: người dùng thêm `https://banin.id.vn` vào *Authorized JavaScript origins* của client Web trong Google Cloud Console rồi đặt `TRUNG_TAM_GOOGLE_WEB_CLIENT_ID` (và `TRUNG_TAM_WEB_GOC` khi `banin.id.vn` đã chạy) trong `/etc/banin/trung_tam.env` ([ban-web.md](ban-web.md) mục 4).
- Giới hạn tần suất đăng nhập, trần thân yêu cầu và header chung: `trung_tam/bao_mat.py` (mục 5o). CSP của trang = `bao_mat.CSP_WEB`.
- Test: `tests/may_chu_trung_tam/test_web.py`.
## 5q. Nhập đơn trên bản web (GĐ9-3)

Bản web ([ban-web.md](ban-web.md)) không có máy chủ giao diện 8501, nên phần dựng giấy của trang Nhập đơn đăng ký chạy trên máy chủ trung tâm (`trung_tam/routers/nhap_don.py`, 16/11/2026). Cùng khuôn với `/api/nhap-don/*` của 8501 để trang dùng một cách gọi; **không viết lại quy tắc**: ô form qua `ui/core/nhap_don_form.py` (`chuan_bi`, `thong_bao`, `canh_bao_anh` — 8501 cũng gọi đúng các hàm này), điền mẫu / Thông báo / HTML / PDF qua `ui/core/don_dang_ky.py`.

| Tuyến | Quyền | Làm gì |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/nhap-don/mac-dinh?thon=` | xem | Danh sách chọn của form: mẫu, loại đất (+ mã chọn sẵn theo cấp xã mới), thời hạn, nguồn gốc, địa chỉ 2 cấp từng thôn, `dia_chi_mac_dinh` của `thon`, gợi ý quy đổi tờ; `dien_thoai: false` |
| `POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc` | xem | `{html, ten_file}` — bản xem trước = bản in; `giay: "tb"` → Thông báo kết quả đăng ký (ô `tb`) |
| `POST /api/v1/dia-ban/{id}/nhap-don/word` | xem | Tệp `.docx` (tên như trên máy) |
| `POST /api/v1/dia-ban/{id}/nhap-don/pdf` | xem | Tệp PDF A4 giống hệt bản in |
| `POST /api/v1/dia-ban/{id}/nhap-don/thua` | xem | Dấu phân loại Bước 1 cạnh ô Thửa: tờ / thửa có trong danh sách phân loại không, Tên chủ, diện tích, mã loại đất để tự điền — như `/api/nhap-don/thua` của 8501, dữ liệu là Bước 1 + quy chủ trên máy chủ (`ban_do.du_lieu` cả xã, cùng nguồn trang Bản đồ), tra bằng `nhap_don_form.ket_qua_thua` |
| `POST /api/v1/dia-ban/{id}/nhap-don/phien` | sửa | `{id?}` → phiên đơn của trang = **đơn đang mở** của chính người dùng (`don_mo`, mục 5m): `id` còn mở thì lại là đơn mới nhất, không thì đơn mới. Trả khuôn `/api/nhap-don/dien-thoai/phien` của 8501 (`id`, `rev`, `anh`, `cccd`, `dang_mo`, `du`, `co_cccd`, `chua_doc`) |
| `GET /api/v1/dia-ban/{id}/nhap-don/phien?id=` | sửa | Trạng thái phiên — trang hỏi mỗi 2 giây; đơn đã đóng / của người khác → `404` |
| `POST /api/v1/dia-ban/{id}/nhap-don/anh` | sửa | multipart `don_id`, `loai` (`truoc` / `sau` / `chu_ky`), `tep` (JPEG / PNG ≤ 25 MB, khác → `415`): ảnh chọn từ file hay **Ký trên màn hình** → ảnh gốc của đơn đang mở (như điện thoại gửi, `don_mo.nhan_anh`) rồi xử lý ngay |
| `POST /api/v1/dia-ban/{id}/nhap-don/dung-don` | sửa | Dựng đơn để lưu: `{ma, thon, thon_ds, mau, ho_ten, so_thua, canh_bao, ngay, tep: {don, cccd, chu_ky, truoc, sau}}` (base64; `ngay` = ngày in trên đơn vừa dựng, trang giữ kèm đơn ở `form.ngay_don`) — rồi trang tải tệp lên theo sha256 và gọi `POST /dia-ban/{id}/don` như app (mục 5m). `chi_kiem` → chỉ mã + thôn; `chu_ky` (base64) + `ngay` → ký bù (đơn dựng lại giữ ngày in trên đơn, gửi `POST /don/{id}/ky-bu`) |
| `POST /api/v1/dia-ban/{id}/nhap-don/mo-da-luu` | sửa | **Sửa đơn đã lưu** (17/11/2026): `{id}` (đơn `don_dkdd` của địa bàn) → khuôn `POST /api/nhap-don/da-luu/mo` của 8501: `{id, ma, thon, mau, form, luu_luc, phien, co_chu_ky, ngay_don}` + `ma_khach`, `phien_ban` (trang gửi lại ở `POST /dia-ban/{id}/don` → cập nhật đúng đơn đó). `form` = ô nhập trang giữ lúc lưu (`form.o_nhap`); `phien` = một **đơn đang mở mới** của người dùng, chép sẵn chữ ký + hai mặt thẻ đã lưu. Không đổi gì ở đơn. Đơn đã chuyển vào OCR → `409 da_chuyen`, đã hủy → `409 da_huy`, đơn điện thoại gửi (không có `o_nhap`) → `422 khong_co_form`, đơn địa bàn khác / không có → `404` |

- **Theo địa bàn trong CSDL, không theo địa bàn "đang chọn" của máy:** Kính gửi từ xã mới của `dia_chi_2_cap` (`don_word.kinh_gui_tu`; xã chưa khai → chữ sẵn trong mẫu), địa danh dòng ký = `ten_xa`, mã xã `dia_ban.ma_xa`, thôn + địa chỉ thôn từ bảng `thon` — đọc qua `don_dkdd.cau_hinh_cua` (cùng chỗ với `GET /cau-hinh-app`). Mẫu Word: `data/templates/word/` của gói mã máy chủ (`dua_len.py` gói kèm `data/templates`), cùng mẫu với app.
- **Thiếu để lưu** (`dung-don`): mã xã, tờ / thửa, mã sai dạng, địa bàn chưa có thôn → `422` một câu liệt kê; thôn không có → `422`. Thôn để trống thì lấy theo địa chỉ thửa như trên máy.
- **Ảnh CCCD + chữ ký** (16/11/2026): điện thoại Bá Nin Quét ghép bằng mã (cùng tài khoản) gửi ảnh gốc vào đơn đang mở như trong app; tripod chụp vào đó. Trong app máy tính tải ảnh gốc về xử lý; trên web **máy chủ xử lý bằng đúng mã đó** — `may_chu/don.KhoDon` (cắt thẻ, nắn phẳng, đọc QR / chữ in, chuẩn hóa chữ ký) trong `<kho tệp>/../don_web/_don/<id đơn, 16 hex>/` (Oracle: `/var/lib/banin/don_web`): ảnh gốc mới (sha256 khác `ket_qua`, hay thư mục đã dọn) được xử lý khi trang hỏi phiên / nạp ảnh / dựng giấy, rồi ghi `ket_qua` (điện thoại hiện "cắt được thẻ", họ tên đọc được); ảnh hỏng ghi lời nhắc, không xử lý lại. Ảnh đã xử lý không vào kho tệp, không sao lưu, phiên cũ hơn 24 giờ bị dọn khi mở phiên mới. Thân xem trước / Word / PDF / dựng đơn mang `don_id` → chèn chữ ký + trang CCCD (`nhap_don_form.gan_anh`); dựng đơn tách `<Mã> - GT.pdf`. Đơn đang mở của người khác → bản dựng như chưa có ảnh. Một khóa mỗi đơn: hai lượt hỏi cùng lúc không xử lý một ảnh hai lần. Đo trên máy dev Windows: lần đầu xử lý mặt thẻ ~25 giây (nạp mô hình đọc chữ), các lần sau vài giây.
- **Sửa đơn đã lưu** (17/11/2026, `mo-da-luu`): chỉ đơn còn `da_luu` có ô nhập của trang (đơn làm ở trang Nhập đơn của app / bản web; đơn điện thoại gửi sửa trên điện thoại rồi gửi lại lô). Ảnh của đơn (`tep_chu_ky`, `tep_truoc`, `tep_sau`) là ảnh **đã xử lý**: đơn đang mở mới trỏ tới chính các tệp đó, `ket_qua.anh[loại]` đánh dấu `san` → `_xu_ly` chép thẳng vào thư mục xử lý bằng `KhoDon.nap_san` (không cắt thẻ / chuẩn hóa chữ ký lần nữa; thư mục bị dọn sau 24 giờ thì lần hỏi sau chép lại); ảnh chụp lại / chọn lại trong lúc sửa xử lý như ảnh mới. Họ tên / số CCCD của phiên lấy từ ô đã lưu (`nguon: da_luu`) nên trang không điền đè ô đã sửa tay. Lưu lại bằng `POST /dia-ban/{id}/don` với `ma_khach` + `phien_ban` trả về: cập nhật đúng đơn, giữ ngày lưu; **hai người cùng sửa** — mỗi người một đơn đang mở riêng, người lưu sau nhận `409 du_lieu_doi` (ký bù, chữ ký chờ từ điện thoại cũng làm đổi `phien_ban`). Ngày in trên đơn sau khi sửa là ngày sửa (như trên máy), giữ ở `form.ngay_don`; `ngay_luu` (cột Theo ngày, In cả ngày) không đổi. Máy chủ không chặn đổi loại đơn khi cập nhật (trang khóa hai tab loại khác). Test: `tests/may_chu_trung_tam/test_nhap_don_web.py` (ba test `mo_da_luu` / `luu_thay_doi`).
- **Không ghi gì** (trừ phiên đơn ở trên) vào CSDL / kho tệp; form trong thân POST (không lên URL, không ghi nhật ký nội dung); mọi trả lời `Cache-Control: private, no-store`.
- **Lỗi:** ô sai → `422 du_lieu_sai` kèm `truong` (cùng câu với trên máy); mẫu hỏng → `422 mau_loi`; trình duyệt lỗi / quá giờ → `422 loi_pdf`; máy chủ chưa cài trình duyệt → `503 thieu_trinh_duyet`; đang có `PDF_CUNG_LUC` (2) bản in chạy quá 60 giây → `503 ban`; chữ ký hỏng → `422 anh_hong`, quá cỡ → `413`.
- **PDF bằng Chromium không giao diện** (`don_dang_ky.pdf_tu_html`, như Edge trên máy), **không** LibreOffice: đo 16/11/2026, LibreOffice dựng đơn đất ở và nông nghiệp một thửa thành 2 trang (Edge / Chromium 1 trang). Trên Linux `pdf_tu_html` tắt sandbox của Chromium và không dùng `/dev/shm` (`LINUX_THEM`; Ubuntu 24.04 chặn không gian tên người dùng mà sandbox cần; trang in là HTML tự dựng, chữ đã thoát, không tải gì từ mạng). Máy chủ cần lệnh `chromium` và phông thay phông Windows cùng cỡ chữ: Caladea (= Cambria, đơn), Liberation Serif (= Times New Roman, thông báo) — `trien_khai/cai_dat.sh` cài (mục 9). Đo trong Ubuntu 24.04 (Chromium bản Playwright + hai phông đó): đơn đất ở, nông nghiệp một thửa (cả ô trống), Thông báo 1 trang; nhiều thửa 2 trang — đúng như Edge trên Windows.
- Trang Nhập đơn trên web gọi các tuyến này ([giao-dien.md](giao-dien.md) mục 3c); bản xem trước trong khung `srcdoc` chịu `CSP_WEB` (mục 5o) — `bao_mat.SCRIPT_XEM_TRUOC` cho đúng hai biến thể script của `html_don`; ảnh trong bản xem trước là `data:` (đã có trong `img-src`).

## 5r. Trang Hỏi đáp của bản web

Bản web / app Bá Nin 0.7.0 không có máy chủ giao diện 8501, nên trang **Hỏi đáp** (Hướng dẫn chi tiết + câu hỏi thường gặp) lấy nội dung từ máy chủ này (16/11/2026 — người dùng: "Chắc chắn rồi phải có"). `trung_tam/routers/hoi_dap.py`, cùng khuôn trả lời với `/api/hoi-dap/*` của 8501 để trang vẽ một cách ([giao-dien.md](giao-dien.md) mục 8):

| Tuyến | Quyền | Trả về |
|---|---|---|
| `GET /api/v1/hoi-dap/cau-hoi?tim=` | đã đăng nhập | `{tim, mo_dau, so_cau, nhom: [{ten, cau: [{cau_hoi, tra_loi}]}]}` — Markdown thô; `tim` (≤ 200 ký tự) lọc không dấu, mọi từ phải có trong câu hỏi hoặc trả lời |
| `GET /api/v1/hoi-dap/huong-dan` | đã đăng nhập | `{muc: [{khoa, tieu_de, markdown}]}` — mục `ban_web` đứng đầu |

- Nội dung và cách tìm là mã chung `ui/core/huong_dan.py` (`muc_ban_web`, `tim_hoi_dap_web`); không đọc CSDL, không có dữ liệu của ai. Vẫn cần đăng nhập: danh sách tuyến không cần đăng nhập ([bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 8) không đổi.
- Khác bản 8501: thêm mục **Bản web và app Bá Nin** (`BAN_WEB`, giống từng chữ mục 2d của HUONG_DAN_SU_DUNG.md); bỏ mục *Thư mục địa bàn và phiên*, *Kho dữ liệu chung* (`MUC_KHONG_CO_TREN_WEB`), nhóm câu hỏi *Kho dữ liệu chung (Google Drive)* (`NHOM_KHONG_CO_TREN_WEB`), các câu và đoạn chỉ cho máy quản trị (`quan_tri=False`); câu mở đầu `HOI_DAP_MO_DAU_WEB`. Ví dụ đường dẫn trong các mục còn lại dùng địa bàn mẫu, không theo địa bàn đang chọn.
- Sửa nội dung Hỏi đáp = sửa `ui/core/huong_dan.py` rồi đưa bản lên máy chủ (`dua_len.py`); không phải dựng lại giao diện.
- Test: `tests/may_chu_trung_tam/test_hoi_dap.py`.

## 5s. Trang Quản trị trên bản web: các mục địa bàn

Bản web / app Bá Nin 0.7.0 không có máy chủ giao diện 8501, nên năm mục địa bàn của trang Quản trị (Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ) làm trên máy chủ này (16/11/2026 tối — người dùng: "Phần quản trị chưa đầy đủ nhỉ" → "Tất cả"). `trung_tam/routers/quan_tri_dia_ban.py`, **cùng khuôn** thân gửi / trả lời với `/api/quan-tri-dia-ban/*` của 8501 (`ui/api/routers/quan_tri_dia_ban.py`) để dùng lại nguyên các màn hình ([giao-dien.md](giao-dien.md) mục 2.6, 2.10). Mọi tuyến chỉ quản trị viên (`ADMIN`).

| Tuyến (`/api/v1/quan-tri-dia-ban` + …) | Việc |
|---|---|
| `GET /tong-quan` | Mọi địa bàn kèm cấp tỉnh / xã, số thôn, số tờ đã gán thôn, số hồ sơ quét (thư mục `<Mã>/` trong `ho_so_quet`, loại GCN), số phiên (`phien_ocr`), mã xã, tên danh sách đã làm, đã có quy đổi tờ / Địa chỉ 2 cấp, các xã cũ; và danh sách tỉnh (tỉnh của các địa bàn + tỉnh có bản ghi riêng) |
| `POST /tinh` `{ten, cap}` | Thêm tỉnh chưa có xã vào bảng `tinh` — mã = `config.chuan_hoa_ten(tên)`; tên sai, cấp lạ, trùng → 422 |
| `PUT /tinh` `{tinh, ten, cap}` | Tên có dấu + chữ cấp cho bản ghi riêng và **mọi xã của tỉnh** (`QT.doi_tinh`: `ten_tinh` của từng xã, `tinh_moi` của Địa chỉ 2 cấp ở xã đã khai) → `{doi_ten, doi_cap}` |
| `POST /kiem-ten`, `POST /tao` `{tinh_ma, phuong, ma_xa}` | Hộp Thêm xã / phường: kiểm từng lần gõ (lỗi, mã `tinh/xa`, đã có), tạo địa bàn — đã có thì không ghi gì, trả mã để trang chuyển sang. Tạo xong phải cấp quyền cho từng người ở mục Người dùng |
| `PUT /xa` `{dia_ban, ten, ma_xa, cap_xa, xa_cu}` | Hộp Sửa của dòng xã: tên, mã xã (trống = giữ), cấp xã + các xã cũ của Địa chỉ 2 cấp (`QT.dia_chi_xa`); kiểm hết rồi mới ghi |
| `GET /thon-moi-xa`, `POST /thon/kiem`, `PUT /thon` `{dong, them, dia_ban}` | Bảng thôn của mọi xã; kiểm bảng đang sửa (`QT.kiem_thon`); lưu **cả bảng** của một xã — thôn bỏ khỏi bảng bị xóa khỏi CSDL (hồ sơ quét và phiên OCR của thôn giữ nguyên), `ten_cu` ghi `thon_doi` của Địa chỉ 2 cấp |
| `GET` / `PUT /to?dia_ban=` | Bảng tờ nhìn từ phía tờ (`QT.bang_to`: thôn có tờ, bộ đã đọc tờ, tờ trên GCN cũ theo quy đổi); lưu = ghi lại tờ của mọi thôn |
| `GET` / `PUT /quy-doi-to?dia_ban=`, `POST /quy-doi-to/thu?dia_ban=` | Bảng quy đổi tờ (`config.chuan_quy_doi_to`; `bang: null` = bỏ khai báo), tính thử bằng `validate.to_thua_bddc` của Bước 4 |

- **Cách ghi — vùng tạm**, như Bước 5 trên máy chủ (mục 5g) và `cau-hinh-app`: dựng `dia_ban.json` + `thon.json` của địa bàn từ CSDL vào thư mục tạm, sửa bằng **chính các hàm của bản trên máy** (`config.luu_ten` / `luu_ma_xa` / `luu_dia_chi_2_cap` / `luu_thon` / `luu_quy_doi_to`, `core.quan_tri_dia_ban`) rồi đưa hai file về CSDL bằng `quan_tri.ap_dia_ban(…, ai=, xoa_thua=True)` — nhật ký (ghi người làm) + sự kiện cho từng địa bàn / thôn đổi, thôn không còn trong bảng thì xóa. Cùng quy tắc, cùng câu báo với bản trên máy, không viết lại phép kiểm. Phần kiểm thuần (`ten_go`, `kiem_thon`, `thon_doi_moi`, `dia_chi_xa`) chuyển từ router của 8501 vào `ui/core/quan_tri_dia_ban.py` để hai máy chủ dùng chung.
- Khi dựng vùng tạm, `"ten"` và `"ma_xa"` của `dia_ban.json` lấy theo **cột** của bảng `dia_ban` (cột là gốc) — sau mỗi lần ghi, cột và `cau_hinh` khớp nhau (trước đây `PATCH /dia-ban/{id}` đổi tên thì `cau_hinh.ten` không đổi theo).
- Mỗi lệnh ghi khóa dòng địa bàn (`FOR UPDATE`). Bảng thôn / bảng tờ lưu **cả bảng**: hai quản trị viên lưu cùng lúc thì lần sau đè lần trước — không dùng `phien_ban` từng dòng như `/dia-ban`, `/thon` của app (hai nhóm tuyến đó vẫn dùng được song song).
- Khai báo có bảng sẵn trong chương trình (`config.DIA_CHI_2_CAP`, `config.QUY_DOI_TO` theo mã địa bàn) vẫn có hiệu lực khi CSDL chưa khai, như trên máy.
- **Không có:** cất / xóa địa bàn; tạo trên kho Drive, gửi yêu cầu; gợi ý tên thôn theo TDP của phiên Bước 1 (chỉ theo đơn vị đã có hồ sơ quét).
- **Máy quản trị không tự nhận phần sửa trên web:** thư mục `data/` của máy quản trị giữ bản cũ. Từ 17/11/2026 lượt `day_len` sau đó **không ghi đè** phần vừa sửa trên web nữa: máy chủ giữ bản của nó và lệnh báo chỗ khác; `day_len --keo-khai-bao` lấy bản của máy chủ về `dia_ban.json` / `thon.json` của máy quản trị, `--ghi-de-khai-bao` thay bằng bản của máy quản trị (mục 5i). Trước ngày đó lượt đẩy ghi `cau_hinh` cũ đè lên và thêm lại thôn đã xóa trên web.
- **Máy chủ chưa có địa bàn nào** (17/11/2026): quản trị viên vẫn vào được bản web để thêm xã đầu tiên — [giao-dien.md](giao-dien.md) mục 2.10 (trước đó mọi tài khoản dừng ở câu "chưa được cấp địa bàn nào").
- Test: `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py`; giao diện `ui/web/tests/ban-web.test.ts`.
- **Chạy thử trên máy chủ Oracle (16/11/2026, bản `03991a85`) — trong một giao dịch rồi hủy**, gọi thẳng các hàm tuyến bằng tiến trình riêng trên máy chủ (không qua HTTP, không tạo tài khoản hay phiên; người làm là bản ghi tạm chỉ có trong giao dịch): thêm tỉnh giả, kiểm tên + tạo xã giả, sửa xã (cấp, xã cũ), lưu bảng thôn 3 thôn, bỏ một thôn + đổi tên một thôn, lưu bảng tờ (dãy `20-21` cho hai thôn), lưu quy đổi tờ theo xã cũ, tính thử (tờ 5 của xã cũ cộng 50 → 55), sửa tên + cấp tỉnh (ghi vào `ten_tinh`, `tinh_moi` của xã) — 15 dòng nhật ký đều ghi người làm; mỗi bước ≤ 0,3 giây. **Trên dữ liệu thật của Cẩm Lý**, lưu lại đúng bảng thôn, bảng tờ (245 tờ) và bảng quy đổi đang có: 0 / 9 thôn đổi, không thêm / xóa thôn nào; `cau_hinh` chỉ thêm hai khóa `ten` và `ma_xa` lấy theo cột (lần đồng bộ một lần nói ở trên). Hủy giao dịch xong: số địa bàn, thôn, người dùng và dòng nhật ký cuối y như trước. Chưa thử: các màn hình trong trình duyệt sau khi đăng nhập trên Oracle (cùng bản dựng đã thử với máy chủ trung tâm chạy trên máy).

## 5t. Trang Tiến độ của bản web

Bản web / app Bá Nin 0.7.0 không có máy chủ giao diện 8501, nên trang **Tiến độ** lấy số liệu từ máy chủ này (17/11/2026 — rà soát tính năng giữa các bản). `trung_tam/routers/tien_do.py`, **cùng khuôn** trả lời với `/api/tien-do/*` của 8501 để dùng lại nguyên màn hình ([giao-dien.md](giao-dien.md) mục 7b). Có sáu ô số, các thanh, bốn tab *Quy chủ và phân loại*, *Hồ sơ OCR theo thôn*, *Theo thời gian* (lượt hai 17/11/2026 — kèm mốc chụp hàng ngày và báo cáo gom cả xã), *Mọi địa bàn*; tab *Báo cáo ngày* chưa có — bản web ẩn tab đó.

| Tuyến | Quyền | Trả về |
|---|---|---|
| `GET /api/v1/dia-ban/{id}/tien-do` | quyền xem địa bàn | Như `GET /api/tien-do/dia-ban`: `{dia_ban, ten, co_du_lieu, o_so, thanh, phan_loai, theo_to, thon, phien, bao_cao_gom, canh_bao_ban_giao}`; địa bàn chưa có gì → `co_du_lieu: false` + `cau` |
| `GET /api/v1/dia-ban/{id}/tien-do/theo-thoi-gian?ky=tuan\|thang` | quyền xem địa bàn | Như `GET /api/tien-do/theo-thoi-gian`: `{ky, su_kien, so_moc, cau_mot_moc, duong, chu_thich_ky, cot_ky, bang_ky, loi_moc}`; `ky` lạ → `422 du_lieu_sai`. Không ghi gì |
| `GET /api/v1/tien-do/tong-quan` | đã đăng nhập | Như `GET /api/tien-do/tong-quan`: `{dong, loi}` — chỉ địa bàn tài khoản được cấp (quản trị viên: tất cả), `loi` luôn rỗng |
| `POST /api/v1/tien-do/moc` | đã đăng nhập | Như `POST /api/tien-do/moc`: chụp mốc hôm nay cho mọi địa bàn người gọi được xem và đã có dữ liệu → `{da_chup: [mã địa bàn]}` |

- **Không viết lại quy tắc đếm.** Tuyến đọc CSDL, đưa về đúng dạng "đã đọc" của `ui/core/tien_do.py` rồi tính bằng chính các hàm của bản trên máy — phần đếm của lõi tách khỏi phần đọc file cho việc này: `dem_dong_so` (sổ theo dõi), `dong_phan_loai` / `dem_phan_loai_dong` / `gop_phan_loai` (Bước 1), `phien_trong` / `dien_ocr` (phiên Bước 4), `theo_thon_tu` (theo thôn, việc tiếp theo, sổ bàn giao), `theo_to_dia_ban` (theo thôn và tờ, tờ của thôn cũ), `tong_hop`. Khuôn để hiện (chuỗi ô số, thanh, bảng, biểu đồ) do `ui/core/tien_do_hien.py` dựng — tách từ `ui/api/routers/tien_do.py`, hai máy chủ dùng chung.
- **Nguồn thay cho file của bản trên máy:**

| Trên máy | Trên máy chủ |
|---|---|
| `thon.json`, bảng quy đổi tờ | bảng `thon` (thứ tự, `to_ban_do`, `thon_cu`); `dia_ban.cau_hinh` (`ban_do.quy_doi`) |
| `dau_vao/ho_so_quet/<thôn>/<Mã>/` | `ho_so_quet` loại `gcn`: thư mục `<Mã>/` của từng đơn vị (bỏ đơn vị / thư mục tên bắt đầu bằng `_`, file rời không tính) |
| `dot/<phiên>/tong_ket.json`, `manifest.json`, `ho_so/` | `phien_ocr` (`tong_ket`, `manifest`; chưa có `tong_ket` = đang chạy), số hồ sơ theo bảng `ho_so` |
| `dot/<phiên>/ra_soat.xlsx` | `ra_soat_dong` — chỉ bảng tên `ra_soat.xlsx` như máy (bảng `ra_soat_moi_…` không tính); giờ sửa = `sua_luc` mới nhất |
| `dot/<phiên>/bao_cao/*.xlsx` + `_kiem.json` | `bao_cao` (giờ xuất = `tao_luc`; số dòng, đạt / chưa đạt từ `kiem`) |
| `bao_cao_ocr/*.xlsx` (báo cáo gom cả xã) | `bao_cao`, dòng không gắn phiên (`phien_ocr_id` trống — báo cáo gom của Bước 5 trên máy chủ, mục 5g) |
| `tien_do/moc_<ngày>.json` | `tien_do_moc` — mỗi địa bàn mỗi ngày một dòng |
| `ban_giao/so_ban_giao.xlsx` | `ban_giao` — chưa có dòng nào = chưa có sổ (không cột / thanh Bàn giao) |
| `theo_doi/THEO_DOI_GCN.xlsx` | `theo_doi_thua` (hai tab THEO DÕI / HỒ SƠ OCR) |
| `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` + nhật ký quy chủ | `phan_loai_thua` (mỗi TDP một phiên Bước 1) phủ quy chủ `quy_chu_thua` + `quy_chu_sua` (`ban_do.ghep_quy_chu` — cùng nguồn với trang Bản đồ, mục 5j) |

- **Số Bước 1 có thể cũ.** Bảng `phan_loai_thua` chỉ đổi khi quản trị viên đẩy lên (`day_len` → `PUT /api/v1/nhap/dia-ban/{id}/ban-do/phan-loai`, mục 5i). Bước 1 chạy ở **máy thợ** (mục 5n) ghi `PHAN_LOAI_DAT.xlsx` vào cây tệp của địa bàn và xếp Bước 2 (sổ theo dõi có dòng mới) nhưng **không ghi bảng này** → ô *Thửa Bước 1*, thanh *Quy chủ*, tab *Quy chủ và phân loại* (và trang Bản đồ) vẫn là của lần đẩy gần nhất; thửa mới chỉ có trong sổ thì nằm ở phần "ngoài phân loại". Trang ghi rõ câu này dưới khối *Phân loại Bước 1* của bản web. Muốn hết lệch: cho việc Bước 1 của máy thợ ghi `phan_loai_thua` khi xong (chưa làm).
- **Khác bản trên máy:** phiên Bước 1 không có giờ chạy (cột *Xong lúc* trống — bảng không giữ `phan_loai.json`); số thửa / có chủ / cần quy chủ của phiên đếm từ chính các dòng của bảng; tờ 3 cấp của thửa lấy theo dòng cùng Mã tờ-thửa của sổ theo dõi (bảng `phan_loai_thua` không giữ cột *Xã 3 cấp*, *Số tờ bản đồ (3 cấp)*; sổ dựng từ chính file Bước 1) cộng tờ của thôn cũ như máy; thôn cũ của một thôn xếp theo thứ tự khóa của cột JSONB, không theo thứ tự gõ; hai ô số *Hồ sơ quét*, *Đã OCR* có gợi ý nói theo máy chủ (các câu khác nguyên văn bản trên máy); giờ hiện theo giờ Việt Nam.
- **Báo cáo gom cả xã** (lượt hai 17/11/2026): báo cáo Bước 5 gom nhiều phiên xuất trên máy chủ (mục 5g — `bao_cao.phien_ocr_id` trống) tính đúng chỗ thư mục `bao_cao_ocr/` của bản trên máy: cộng vào ô *Báo cáo Bước 5*, liệt kê dưới bảng *Các phiên của địa bàn* (`bao_cao_gom`), là sự kiện thôn "(cả xã)" của tab *Theo thời gian*, vào *Cập nhật gần nhất*; không tính là báo cáo của thôn nào (cột *Báo cáo gần nhất*, *Thôn có báo cáo* — như máy).
- **Tab Theo thời gian** (lượt hai 17/11/2026): phần sự kiện không cần nguồn mới — lần chạy Bước 4 ở `phien_ocr.tong_ket` / `manifest` (`lan_chay`), giờ xuất báo cáo ở `bao_cao.tao_luc`; gom theo kỳ tới **hôm nay theo giờ Việt Nam**. Khuôn do `tien_do_hien.theo_thoi_gian` + `them_moc` dựng (tách từ router của 8501, hai máy chủ dùng chung). **Mốc chụp hàng ngày** — số không có mốc giờ (trạng thái rà soát, cột của sổ theo dõi, thửa đã quy chủ) — nằm ở bảng **`tien_do_moc`** (migration `c7a2e4f9d1b3`, sau `b6f1d3a8c920`): `du_lieu` là đúng nội dung file `moc_<ngày>.json` của máy (`tien_do.noi_dung_moc` — tách từ `chup_moc`), nên `chuoi_moc` đọc lại như đọc file. Không dựng lại từ `nhat_ky`: nhật ký không có trạng thái của những dòng nhập bằng `day_len` hay do máy thợ ghi, và mốc cần cả số của sổ theo dõi. **Ai chụp:** như bản trên máy — trang gọi `POST /api/v1/tien-do/moc` một lần mỗi ngày mỗi phiên trình duyệt (cờ ở `components/tien_do/moc.ts`); máy chủ chụp mọi địa bàn **người gọi được xem** và đã có dữ liệu (máy: mọi địa bàn trong `data/`), cùng ngày ghi đè (`INSERT … ON CONFLICT DO UPDATE` — hai người mở cùng lúc không lỗi); quyền xem là đủ (số chụp là số người đó đang thấy), không ghi nhật ký, không phát sự kiện. Không ai mở trang trong ngày thì ngày đó không có mốc (như máy). Mốc đã chụp ở máy quản trị (`data/<địa bàn>/tien_do/`) **không** được `day_len` đẩy lên — đường theo ngày của bản web bắt đầu từ mốc đầu tiên chụp trên máy chủ.
- **Không nhớ đệm:** mỗi lượt đọc tính lại từ CSDL (vài câu hỏi gộp theo địa bàn; sổ và Bước 1 chỉ lấy các cột cần đếm), nút ↻ của bản web không cần `lam_moi`. Mở trang gọi ba tuyến (địa bàn, mọi địa bàn, chụp mốc) nên địa bàn đang chọn được tính ba lần ở lượt mở đầu tiên trong ngày, hai lần ở các lượt sau.
- Giao diện đổi nguồn ở một chỗ: `ui/web/src/components/tien_do/nguon.ts` (`tienDo.diaBan` / `tongQuan` / `theoThoiGian` / `chupMoc`, `tabCuaBan`).
- Test: `tests/may_chu_trung_tam/test_tien_do.py` — cùng một địa bàn giả dựng bằng file (như `tests/test_tien_do.py`) và trong CSDL, so từng phần trả lời của hai máy chủ (cả tab Theo thời gian, nội dung mốc chụp và báo cáo gom); quyền theo địa bàn; `ui/web/tests/tien-do-nguon.test.ts`.

## 6. Đổi cấu trúc bảng (Alembic)

- Sửa `trung_tam/mo_hinh.py`, rồi `alembic -c trung_tam/alembic.ini revision --autogenerate -m "<mô tả>"` → file mới trong `trung_tam/migrations/versions/` — **đọc lại** trước khi commit (autogenerate không thấy đổi tên cột, có thể đoán sai).
- Đưa CSDL lên: `alembic -c trung_tam/alembic.ini upgrade head` (máy chủ thật: chạy trước khi khởi động bản mới). Lùi một bản: `downgrade -1`.
- Chuỗi kết nối không ghi trong `alembic.ini`: `migrations/env.py` lấy `-x db=<url>`, kết nối truyền sẵn (test), hoặc `TRUNG_TAM_DB_URL`.
- Test `test_migration_khop_mo_hinh_va_xuong_len_sach` đỏ khi mô hình và migration lệch nhau.

## 7. Test

`python -X utf8 -m pytest tests/may_chu_trung_tam -q` (`tests/may_chu_trung_tam/conftest.py`):
- Cần `TRUNG_TAM_DB_THU`; không có thì mọi test dùng CSDL **bỏ qua** kèm lý do (máy chạy CI hiện chưa có CSDL thử), test không cần CSDL vẫn chạy.
- Đầu mỗi lượt pytest: xóa sạch schema `public` của CSDL thử rồi `alembic upgrade head`.
- **Mỗi CSDL thử chỉ một lượt pytest dùng một lúc** (15/11/2026, `conftest.cho_luot`): fixture `engine_thu` giữ một khóa của PostgreSQL (advisory lock, theo kết nối và riêng từng CSDL) trước khi xóa bảng. Lượt khác đang chạy trên cùng CSDL thì lượt sau in *CSDL thử của máy chủ trung tâm đang được một lượt pytest khác dùng — chờ lượt đó chạy xong…* rồi chờ (hỏi lại mỗi 2 giây); quá 10 phút thì các test dùng CSDL dừng kèm câu nói rõ lý do. Lượt bị tắt ngang không để lại khóa (kết nối đóng là nhả). `engine_thu` có phạm vi là gói test này nên chạy cả bộ `pytest tests/` thì khóa nhả ngay khi xong các test máy chủ trung tâm. Khóa **không** giữ dữ liệu gieo tay trong CSDL thử — lượt test nào cũng xóa bảng; thử tay thì dùng CSDL khác.
- Mỗi test chạy trong một giao dịch ngoài và rollback khi xong; phiên của yêu cầu commit vào savepoint (`join_transaction_mode='create_savepoint'`), nên test sau không thấy gì của test trước.
- Riêng `test_them_chep_va_xoa_song_song_tren_cung_ho_so` (`test_ra_soat.py`) cho app dùng thẳng engine — mỗi yêu cầu một kết nối, commit thật — để có hai giao dịch chạy cùng lúc (điều các test dùng chung một kết nối không thử được); dữ liệu nó tạo được xóa ở cuối test.
- Fixture: `phien` (phiên ORM trong giao dịch của test), `app_thu`, `may_khach` (TestClient). Test danh tính thay `xac_thuc.kiem_google` bằng bản giả (`gia:<email>`), không gọi Google; fixture `vao(email, vai, quyen={id địa bàn: 'xem'|'sua'})` tạo người và trả header đăng nhập.

## 8. Các giai đoạn

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| GĐ1 — PR 1 nền | Gói, cấu hình, CSDL, Alembic + 9 bảng nền, dạng lỗi, `/api/v1/suc-khoe`, script CSDL dev, test | PR #320 (14/11/2026) |
| GĐ1 — PR 2 danh tính | Đăng nhập Google (app gửi ID token, máy chủ cấp phiên), thiết bị, quyền địa bàn, chặn app bản cũ (426), quản trị người dùng, nhật ký, khóa lạc quan `cap_nhat`, lệnh tạo admin đầu tiên | PR #323 (14/11/2026) — chưa thử đăng nhập Google thật từ app (app chưa có); kiểm token rác qua Google thật bị từ chối đúng |
| GĐ1 — PR 3 đồng bộ | `Idempotency-Key`, sự kiện SSE (bất đồng bộ, theo quyền, đúng thứ tự commit); địa bàn / thôn làm mẫu tuyến ghi; xem nhật ký; lệnh `nhap-dia-ban` | PR sau #323 (14/11/2026) — thử sống trên CSDL dev: gửi song song cùng khóa, SSE trực tiếp, 60 kết nối SSE |
| GĐ2 — app Windows | Vỏ Tauri `vo_app/`: khung app + mở giao diện trên máy, rồi đăng nhập, tự cập nhật — [app-windows.md](app-windows.md) | Khung app + đăng nhập xong 14/11/2026 (PR #326, #328); tự cập nhật 15/11/2026 (bản 0.2.0, tuyến `/api/v1/ban-app` — mục 5k): bản 0.1.0 (bản dựng thử có phần tự cập nhật) chạy trên máy chính, nhập địa chỉ máy chủ Oracle → hiện dải *Có bản mới 0.2.0* kèm ghi chú; bấm Cập nhật → app đóng, bộ cài tự chạy, app tự mở lại ở *Bản 0.2.0*; bấm Kiểm tra bản mới → *đang dùng bản mới nhất*. App chạy từ phiên Claude nên bộ cài ghi vào vùng riêng của app Claude trên máy đó; **chưa thử** trên máy của người dùng khác, chưa thử mất mạng giữa lúc tải trong app thật |
| GĐ2 — cập nhật thư mục Bá Nin | Tuyến `/api/v1/goi-ma` (phải đăng nhập) + `phat_hanh_goi.py`: app thay cả phần trang + bước xử lý trong Thư mục Bá Nin bằng cùng nút Cập nhật — mục 5l, [app-windows.md](app-windows.md) mục 5e | 15–16/11/2026 — đã lên máy Oracle; phát gói BaNin cb4118f (12,5 + 244 MB), máy chính cập nhật thật một thư mục cài từ gói cũ trong khoảng 70 giây |
| GĐ3 — PR 1 bảng rà soát | Bảng `phien_ocr`, `ra_soat_dong`; đọc bảng, lưu / thêm dòng chép / xóa dòng với khóa theo dòng; lệnh `nhap-ra-soat`; quy tắc form dùng chung với giao diện trên máy — mục 5d | 15/11/2026 — thử trên CSDL dev: 9 phiên thật khớp từng ô, yêu cầu song song |
| GĐ3 — PR 2 hồ sơ + ảnh trang | Bảng `ho_so`, `ho_so_tep`, `tep`; kho tệp theo sha256; lệnh `nhap-ho-so`; trang ảnh + JPEG của một dòng rà soát — mục 5d | 15/11/2026 — thử trên CSDL dev: 2 phiên thật (2.325 trang) khớp giao diện trên máy |
| Hàng đợi việc | Bảng `viec`; xếp / nhận có hạn thuê / gia hạn / xong / lỗi / hủy; số lần nhận làm số rào — mục 5e | 15/11/2026 — cơ chế chung, chưa có loại việc nào được thực hiện |
| Hai sổ của địa bàn | Danh sách đã làm (Biểu 1) và sổ bàn giao trong CSDL; đánh dấu / bỏ đánh dấu bàn giao từ app; lệnh `nhap-da-lam`, `nhap-ban-giao`; bảng rà soát báo hồ sơ đã làm — mục 5f | 15/11/2026 — Biểu 1 thật khớp bản đọc từ file; sổ bàn giao mới thử dữ liệu giả |
| Bước 5 trên máy chủ | Bộ chạy dựng vùng tạm từ CSDL rồi chạy nguyên Bước 5; máy làm việc `lam_viec`; bảng `bao_cao`; xếp việc xuất, tải, đánh dấu bàn giao từ báo cáo — mục 5g | 15/11/2026 — 5 phiên thật: báo cáo khớp từng ô với bản xuất từ file gốc |
| Sổ theo dõi | Bảng `theo_doi_thua`; đọc có lọc / tìm / phân trang, sửa cột vàng khóa theo dòng; lệnh `nhap-so-theo-doi`; Bước 5 trên máy chủ cập nhật sổ — mục 5h | 15/11/2026 — sổ thật 29.144 dòng khớp file; Bước 5 có cập nhật sổ khớp bản Windows |
| Đẩy dữ liệu lên qua mạng | Lệnh `trung_tam.day_len` ở máy quản trị + các tuyến `/api/v1/nhap/…`: địa bàn, hai sổ, sổ theo dõi, phiên (tổng kết, hồ sơ + PDF theo sha256, bảng rà soát) — mục 5i | 15/11/2026 — đẩy dữ liệu thật qua HTTP tới máy chủ chạy trên máy dev: khớp, 36 giây |
| Máy chủ thật | Bộ dựng `trung_tam/trien_khai/` (cài lần đầu, cập nhật bản, hai dịch vụ systemd, HTTPS qua Caddy); máy Oracle A1 đầu tiên — mục 9 | 15/11/2026 — dựng xong, đẩy 3 phiên thật qua Internet khớp từng dòng, Bước 5 trên máy chủ khớp bản Windows; chưa có sao lưu, chưa đăng nhập Google thật từ app |
| Trang Rà soát OCR gọi máy chủ trung tâm | CORS cho trang trong app; lệnh `phien_trung_tam` của app; lớp gọi `ui/web/src/api/trung-tam.ts`; trang Rà soát OCR chọn **Nơi làm** = Máy chủ trung tâm: đọc bảng, ảnh trang, lưu / thêm dòng chép / xóa với khóa theo dòng — [giao-dien.md](giao-dien.md) mục 4, [app-windows.md](app-windows.md) mục 5c | 15/11/2026 — thử trên trình duyệt với máy chủ trung tâm chạy trên máy dev + dữ liệu giả (kể cả hai người sửa một dòng); quyền gọi lệnh kiểm trong app thật; cả chuỗi trong app chưa thử |
| Trang Rà soát tự cập nhật | Trang nghe luồng sự kiện (`/api/v1/su-kien`, đọc bằng fetch, tự nối lại từ sự kiện cuối): dòng người khác sửa thay tại chỗ, thêm / xóa thì đọc lại bảng, dòng đang mở giữ ô đang gõ — [giao-dien.md](giao-dien.md) mục 4 | 15/11/2026 — thử trên trình duyệt với hai tài khoản: máy chủ trung tâm cục bộ, rồi máy Oracle thật qua Internet (địa bàn giả) — lần thử sau lộ ra và đã sửa hai lỗi máy chủ (Caddy nén luồng sự kiện, dừng dịch vụ mất 90 giây — mục 9); chưa thử trong app thật |
| Báo cáo Bước 5 + bàn giao từ trang Rà soát | Hộp **Báo cáo Bước 5** của trang Rà soát OCR: xếp việc xuất, theo dõi, tải về, đánh dấu / bỏ đánh dấu bàn giao; việc lỗi giữ nhật ký Bước 5 — [giao-dien.md](giao-dien.md) mục 4, mục 5g | 15/11/2026 — thử trên trình duyệt với máy chủ Oracle thật (địa bàn giả): xuất hai lượt, tải về, bàn giao; chưa thử trong app thật |
| Trang Sổ theo dõi gọi máy chủ trung tâm | Trang Sổ theo dõi chọn Nơi làm = Máy chủ trung tâm: đọc có lọc / tìm / phân trang, sửa cột vàng lưu theo dòng (tự gộp ô người khác không đụng tới, báo trùng ô cùng sửa); máy chủ trả kèm nhãn sheet + cột ẩn sẵn — [giao-dien.md](giao-dien.md) mục 5 | 15/11/2026 — thử trên trình duyệt với máy chủ Oracle thật (địa bàn giả, hai tài khoản); chưa thử trong app thật, chưa thử sổ 29.000 dòng qua trang |
| GĐ4 — Bản đồ | Bảng `bo_ban_do`, `to_ban_do`, `phan_loai_thua`, `quy_chu_thua`; tuyến đọc của trang Bản đồ (tổng quan, một tờ, lớp tất cả tờ, Cần quy chủ, tìm theo tên — cùng dạng tuyến trên máy); `day_len` đẩy bộ, tờ (chỉ tờ đổi), Bước 1 + nhật ký quy chủ; trang Bản đồ chọn Nơi làm = Máy chủ trung tâm — mục 5j. 16/11/2026: quy chủ từ thẻ thửa trên máy chủ (bảng `quy_chu_sua`, khóa theo thửa, sự kiện `quy_chu`), ô Thôn / TDP | 15/11/2026 — test khớp từng tuyến với giao diện trên máy (dữ liệu giả); bộ bản đồ thật Cẩm Lý trên máy dev: khớp hoàn toàn, 198 tờ nạp 1,3 giây trên trình duyệt; đã đẩy lên Oracle: 198 tờ 0,6 giây khi đã nhớ, 4,6 MB trên dây. 16/11/2026 quy chủ + lọc TDP: test khớp máy, thử trên trình duyệt (dữ liệu giả); đã lên Oracle 16/11/2026 (nằm trong bản `03991a85`), chưa thử ở đó |
| Bỏ máy chủ tiếp nhận 8510 | Xóa máy chủ LAN (`scripts/may_chu_tiep_nhan.py`, `may_chu/ung_dung.py`, `thiet_bi.py`, `tls.py`, trang web điện thoại, `mo_cong_tiep_nhan.ps1`, cầu `ui/api/cau_tiep_nhan.py`); trang Tiếp nhận hồ sơ chỉ còn phần máy chủ trung tâm, trang Nhập đơn bỏ mã QR / tripod chế độ máy | 16/11/2026 |
| GĐ6 + GĐ7 — phần còn lại của 8510 | Sửa trang (GCN ↔ GT, dời, đổi nhóm), Chỉnh 4 góc, khoanh vùng mã, máy chủ đọc mã bìa (RapidOCR), thay / thêm trang bằng file khi đã Hoàn tất, thu hồi hồ sơ đã chuyển (kể cả đã OCR), dọn ảnh cũ, chế độ tripod — migration `6b2d0e7c51aa`, mục 5m | 16/11/2026 — test máy chủ trên CSDL thử |
| GĐ6 + GĐ7 — PR 1 máy chủ | Bảng `tn_ho_so`, `tn_trang`, `don_dkdd`, `ma_ghep`; tuyến tiếp nhận (tạo, gửi trang có `op`, mã, thôn, Hoàn tất, Mở lại, hủy, kiểm lô, chuyển = ghép PDF + việc `ocr` mỗi thôn), đơn ĐKĐĐ (tệp theo sha256, lưu theo `ma_khach`, ký bù, In cả ngày, chuyển), mã ghép điện thoại một lần — mục 5m, 5b | 15/11/2026 — test máy chủ trên CSDL thử |
| GĐ5 — máy thợ, việc OCR | Khóa thợ (thiết bị `tho`, chỉ tuyến của máy thợ), bảng `ho_so_quet` + `day_len --ho-so-quet`, xếp việc OCR, gói vùng tạm, tiến trình `trung_tam.tho` chạy Bước 4 không đổi, áp bảng rà soát ba chiều theo ô, chạy nền bằng Task Scheduler — mục 5n | 15/11/2026 — 3 hồ sơ thật qua máy chủ cục bộ: OCR, chạy lại, OCR lại khi đã có người rà soát; 16/11 máy thợ chạy nền bằng Task Scheduler nối máy chủ Oracle, đọc DGN tờ 30 qua Oracle 26 giây; trang Chạy bước OCR / Excel, Đổi tên, Bản đồ có Nơi làm = Máy chủ trung tâm |
| GĐ5 — việc Bước 1 | Cây tệp của địa bàn (`tep_dia_ban`, `day_len --tep`, liệt kê / tải), kế hoạch chạy script, việc `buoc_1` (phân loại, tách theo thôn / thôn cũ, lọc chủ) — mục 5n | 15/11/2026 — tách theo thôn trên dữ liệu thật của Cẩm Lý qua máy chủ cục bộ: 41 giây, 10 file |
| GĐ5 — Đổi tên theo mã GCN | Máy thợ khai thư mục (`--thu-muc-doi-ten`), tự báo thư mục con; việc nhắm đúng một máy thợ; đọc mã → kế hoạch + ảnh lên máy chủ; đổi tên theo sửa của người dùng — mục 5n | 15/11/2026 — 3 PDF GCN thật: đọc 17 giây đúng 3/3, đổi 2 giây; 16/11 có khung Đổi tên chọn máy thợ trên app (PR #369) |
| GĐ5 — đưa hồ sơ quét / `.dgn` lên từ app | Tuyến `PUT …/ho-so-quet` (quyền sửa), `PUT …/ban-do/dgn` (quản trị viên) — tệp tải theo sha256 ở địa bàn đó, chỉ phần thiếu; nút Đưa thư mục hồ sơ lên (Chạy bước OCR), Đưa file .dgn lên (Quản trị → Bộ bản đồ; 16/11/2026 dời khỏi trang Bản đồ) — mục 5n | 16/11/2026 — test API + Vitest; thử trình duyệt với máy chủ cục bộ, dữ liệu giả; chưa thử trên Oracle, chưa thử thư mục lớn |
| GĐ5 — nhiều máy thợ cùng OCR một phiên | `so_may` của `POST …/ocr`: chia hồ sơ chưa OCR thành lô, mỗi lô một việc `ocr:<phiên>#<lô>` có gói chỉ chứa nguồn của lô; manifest / tong_ket gộp ba chiều khi lô báo xong (bản gốc trong kho tệp), máy thợ không đổi; ô Chia cho N máy thợ ở trang Chạy bước OCR — mục 5n | 16/11/2026 — test: hai lô chạy chồng nhau báo xong lần lượt, phiên có phần của cả hai; chưa thử với hai máy thợ thật, chưa thử trên Oracle |
| GĐ5 — đọc bản đồ DGN | Việc `doc_ban_do`: `.dgn` từ cây tệp, MicroStation ở máy thợ, tờ vào `to_ban_do` của GĐ4 bằng hàm nhập của GĐ4 — mục 5n | 15/11/2026 — tờ 30 Cẩm Lý trên máy thợ: 25 giây, 727 thửa đúng bằng bản máy quản trị; 16/11 có nút Đọc DGN ở máy thợ trên trang Bản đồ (PR #369) |
| Vận hành máy chủ thật (GĐ8) | Sao lưu CSDL + cấu hình + kho tệp ra Drive kho (tăng dần, giữ 30 bản), thử khôi phục hằng tuần, tự kiểm 5 phút / lần + báo ntfy / Healthchecks, dịch vụ tự chạy lại, nhật ký có trần, ssh cấm root, lệnh quản trị quyền / thiết bị; đẩy đủ 9 phiên Cẩm Lý — [quan-tri-may-chu.md](quan-tri-may-chu.md) | 15/11/2026 — chạy thật trên Oracle: sao lưu 7,5 GB 18,6 phút, lượt sau 18 giây; thử khôi phục 86.223 dòng khớp; báo ntfy nhận được; Healthchecks chạy từ 16/11 |
| GĐ3 — Bước 2 trên máy chủ | Việc `buoc_2` của máy làm việc máy chủ: vùng tạm (danh sách phân loại từ cây tệp, sổ từ CSDL), chạy nguyên Bước 2, thửa mới + ô xã / tờ-thửa 3 cấp còn trống về CSDL, "Xung đột nguồn" ở kết quả việc; tự xếp khi Bước 1 phân loại xong (bỏ tuyến `…/buoc-2` 16/11/2026) — mục 5h | 16/11/2026 — test với script Bước 2 thật trên dữ liệu giả; bản sao sổ thật 29.144 dòng trong thư mục tạm: không ô nào lệch, Bước 2 45–57 giây; chưa chạy trên Oracle |
| GĐ3 — trang Sổ theo dõi: tự cập nhật | (Nút **Thêm thửa từ Bước 1** đã bỏ 16/11/2026 — Bước 2 tự chạy sau Bước 1.) Trang nghe luồng sự kiện: dòng người khác sửa thay tại chỗ, sổ đổi cả loạt thì đọc lại — [giao-dien.md](giao-dien.md) mục 5 | 16/11/2026 — thử trên trình duyệt với máy chủ trung tâm cục bộ (CSDL riêng, dữ liệu giả, hai tài khoản); chưa thử trong app thật, chưa thử với Oracle |
| GĐ3 — Sổ theo dõi: sắp theo cột | `?sap=&giam=&canh_bao=` của tuyến đọc sổ; trang bấm tiêu đề cột và ô *Chỉ dòng có cảnh báo* như trên máy — mục 5h | 16/11/2026 — đo trên Oracle với sổ thật 28.631 dòng: 0,5–0,9 giây mỗi lần sắp |
| GĐ3 — ghi sổ nền khi lưu ở Rà soát | Việc hẹn giờ `cap_nhat_so` (cột `viec.khong_truoc`), máy làm việc chạy Bước 5 `--chi-cap-nhat-so` trên vùng tạm, câu trạng thái trên trang Rà soát; gợi ý ô Địa chỉ theo thôn — mục 5h | 16/11/2026 — test với script Bước 5 thật trên dữ liệu giả; đã chạy trên Oracle với sổ giả 29.000 dòng (27–33 giây mỗi lượt); chưa thử trong app thật |
| GĐ3 — hồ sơ của bảng ↔ sổ bàn giao | `GET /api/v1/phien-ocr/{id}/ban-giao`; hộp Báo cáo Bước 5 có số Đã bàn giao / Chờ bàn giao, cảnh báo sửa sau bàn giao, bảng Hồ sơ của bảng — mục 5g | 16/11/2026 — dữ liệu giả; đã chạy trên Oracle với Bước 5 thật; sổ bàn giao thật chưa có |
| Thông báo kết quả đăng ký trong Bước 5 trên máy chủ | `thong_bao` của việc `bao_cao`, sổ số dựng lại từ `kiem` của báo cáo đã cất, `GET /api/v1/bao-cao/{id}/thong-bao`; hộp Báo cáo Bước 5 có ô *Kèm Thông báo kết quả đăng ký đất đai* (phiên `ddk_`) và nút *Thông báo* — mục 5g | 16/11/2026 — test máy chủ (Bước 5 giả) + test script thật trên dữ liệu giả; đã lên Oracle (bản `44fdd412`), chưa chạy thử ở đó, chưa thử trong app thật |
| Bước 5 trên máy chủ gom nhiều phiên — "(cả xã)" | Việc `bao_cao` mang `tham_so.cac_phien`, vùng tạm đủ từng phiên, Bước 5 nhận `--dot` nhiều mã; `GET` / `POST /api/v1/dia-ban/{id}/bao-cao-gom`; `bao_cao.phien_ocr_id` trống + cột `cac_phien` (migration `b6f1d3a8c920`); hộp Báo cáo Bước 5 có ô *Báo cáo của* (Phiên này / (cả xã)), *Kèm đơn ĐKĐĐ*, ba ô số Đã kiểm / Chưa kiểm / Loại bỏ — mục 5g | 17/11/2026 — test máy chủ (Bước 5 giả + Bước 5 thật chạy trong tiến trình test trên dữ liệu giả: hai phiên OCR + một phiên đơn, số dòng BIEU 01 đúng) + Vitest (dựng hộp bằng Nuxt UI, máy chủ giả); chạy tay một lượt qua tiến trình con có LibreOffice trên máy dev (dữ liệu giả, 12 giây, đạt kiểm công thức, kèm Thông báo kết quả). Chưa bấm trên trình duyệt, chưa lên Oracle, chưa chạy với phiên thật. Chưa làm: *Xuất kèm hồ sơ GCN/GT* |
| GĐ3 — Chia / Gộp bảng rà soát | Người dùng chốt giữ (16/11/2026). Chia từ CSDL (bảng lúc chia + `chia.json` trong cây tệp, ZIP dựng lúc tải), gộp so ba chiều bằng lõi của bản trên máy, ghi vào `ra_soat_dong` có kiểm từng ô; trang Rà soát dùng lại hộp Chia phiên và màn hình Gộp — mục 5d | 16/11/2026 — test máy chủ + Vitest + trình duyệt với máy chủ chạy trên máy dev, dữ liệu giả; đã chạy đủ vòng trên Oracle qua API (16/11/2026); chưa thử ZIP lớn, chưa thử trong app thật |
| GĐ3 — Chia / Gộp: ZIP dạng luồng, lần nạp trong CSDL, chặn khi Ép chạy lại | Vé tải dùng một lần + `luong_zip`; bảng `gop_nap_bang` (migration `7d3a9c5e1f42`); `423 dang_ep_chay_lai` cho lưu / chia / ghi gộp khi phiên có việc OCR Ép chạy lại — mục 5d | 16/11/2026 — test máy chủ + Vitest; đã lên Oracle (bản `44fdd412`), chưa chạy thử ở đó, chưa thử ZIP nhiều GB thật |
| GĐ9 — bản web: trang Tiến độ, tab Theo thời gian + báo cáo gom | `GET /api/v1/dia-ban/{id}/tien-do/theo-thoi-gian`, `POST /api/v1/tien-do/moc` cùng khuôn với 8501; mốc chụp hàng ngày ở bảng `tien_do_moc` (migration `c7a2e4f9d1b3`); báo cáo gom cả xã (`bao_cao` không gắn phiên) tính vào ô số, danh sách và sự kiện "(cả xã)"; bản web bỏ ẩn tab Theo thời gian, còn ẩn Báo cáo ngày — mục 5t | 17/11/2026 lượt hai — pytest (hai máy chủ trả cùng khuôn tab và cùng nội dung mốc trên cùng địa bàn giả; quyền) + Vitest; chưa mở trang trên trình duyệt, chưa lên Oracle (cần `alembic upgrade head`), chưa chạy trên dữ liệu thật |
| GĐ9 — bản web: trang Tiến độ, phần số liệu | `GET /api/v1/dia-ban/{id}/tien-do`, `GET /api/v1/tien-do/tong-quan` cùng khuôn với 8501, tính bằng các hàm của `ui/core/tien_do.py` trên dữ liệu đọc từ CSDL; trang Tiến độ đứng đầu thanh bên của bản web, lúc đó ẩn tab Theo thời gian / Báo cáo ngày — mục 5t | 17/11/2026 — pytest (cùng địa bàn giả dựng bằng file và trong CSDL, hai máy chủ trả cùng số) + Vitest; chưa mở trang trên trình duyệt, chưa lên Oracle, chưa chạy trên dữ liệu thật. Số Bước 1 theo lần đẩy gần nhất (Bước 1 ở máy thợ chưa ghi `phan_loai_thua`) |
| GĐ9 — bản web: trang Quản trị, các mục địa bàn | `/api/v1/quan-tri-dia-ban/*` cùng khuôn với 8501 (tổng quan, tỉnh, xã, thôn, tờ, quy đổi tờ), ghi qua vùng tạm; bảng `tinh` (migration `9a4c2e7b1d53`) — mục 5s | 16/11/2026 — pytest (địa bàn giả) + Vitest; thử trên trình duyệt với máy chủ trung tâm chạy trên máy (CSDL riêng): năm mục hiện đúng, thêm tỉnh và sửa tên xã qua giao diện. Đã lên Oracle 16/11/2026 (bản `03991a85`, migration `9a4c2e7b1d53` đã chạy): tuyến có mặt; các hàm đọc chạy đúng trên dữ liệu thật của Cẩm Lý (9 thôn, 245 tờ, tổng quan 0,6 giây); chạy thử đủ vòng ghi ngay trên máy chủ trong một giao dịch rồi hủy (mục 5s) — đều đúng, không lưu gì; chưa mở trang sau đăng nhập trên Oracle |
| GĐ9-4 — bản web: trang Hỏi đáp | `GET /api/v1/hoi-dap/cau-hoi`, `…/huong-dan` từ mã chung `ui/core/huong_dan.py`; trang Hỏi đáp có trên thanh bên của bản web; thẻ trình duyệt ghi *Bá Nin* từ màn đăng nhập; câu báo việc chưa có trên bản web đổi chữ — mục 5r | 16/11/2026 — pytest + Vitest; thử trên trình duyệt với máy chủ trung tâm chạy trên máy (CSDL thử riêng, phiên gieo sẵn). Đã lên Oracle 16/11/2026 (bản `03991a85`): tuyến có mặt, trả `401` khi chưa đăng nhập; gọi thẳng hàm tuyến trên máy chủ: 75 câu / 5 nhóm, tìm "ep chay lai" 15 câu, 8 mục hướng dẫn; chưa mở trang sau đăng nhập trên Oracle |
| GĐ9-2 — bản web: trang qua máy thợ, Tiếp nhận, Quản trị | Không thêm tuyến máy chủ: Chạy bước Excel / OCR, Đổi tên theo mã GCN, Tiếp nhận hồ sơ, trang Quản trị (Người dùng, Thiết bị, Nhật ký, Bộ bản đồ — quản trị viên) chạy trên web bằng các tuyến đã có — [giao-dien.md](giao-dien.md) mục 2.10 | 16/11/2026 — Vitest; thử với máy chủ trung tâm chạy trên máy (dữ liệu giả, không máy thợ): mở được mọi trang, chỉ gọi `/api/v1`. Chưa thử có máy thợ thật |
| GĐ9-1 — bản web: khung + đăng nhập | Tuyến `/lam-viec/` + `/api/v1/web/cau-hinh`, thiết bị loại `web` (migration `5c1e9b7a3d20`, phiên 12 giờ), `dua_len.py` gói `ui/web/dist`; trang đầu nút chính *Vào làm việc*, chuyển tên của app sang `banin.id.vn` (`TRUNG_TAM_WEB_GOC`); SPA chế độ web (đăng nhập Google, ba trang Rà soát OCR / Sổ theo dõi / Bản đồ) — mục 5p, [ban-web.md](ban-web.md) | 16/11/2026 — pytest + Vitest; thử bằng máy chủ trung tâm chạy trên máy (CSDL thử riêng, phiên gieo sẵn): vào ba trang, đổi địa bàn, Đăng xuất. Đã lên Oracle 16/11/2026 (`banin.id.vn` có DNS + Caddy, đã đặt hai biến của bản web); người dùng đã đăng nhập Google thật ở `https://banin.id.vn`; lớp bảo mật thử trên Oracle — mục 5o |
| GĐ9 — bản web: trang đầu + tải app | `GET /` (trang đầu, nút tải app Windows + APK Bá Nin Quét, chỗ cho nút Mở bản web), nền `android-apk` của `/api/v1/ban-app` + `phat_hanh_android.py` — mục 5k | 16/11/2026 — test API; đã lên Oracle, đang phát app Windows 0.7.0 và APK Bá Nin Quét 0.1.0. Bản web đầy đủ (SPA trên máy chủ, đăng nhập Google trên trình duyệt): các giai đoạn và trạng thái ở [ban-web.md](ban-web.md) |

## 9. Máy chủ thật: dựng và cập nhật

Máy chủ thật là một máy Ubuntu 24.04 (máy đầu tiên: Oracle A1 miễn phí, ARM, 2 OCPU / 12 GB, Singapore — dựng 15/11/2026). Mọi thứ cần để dựng nằm ở `trung_tam/trien_khai/`; máy chủ **không** cần quyền đọc kho GitHub — mã được đóng gói ở máy quản trị rồi chép sang.

```text
Internet ──HTTPS 443──▶ Caddy (tự xin / gia hạn chứng thư, nén trừ luồng sự kiện, HSTS, thân ≤ 320 MiB) ──▶ 127.0.0.1:8600  banin-api   (python -m trung_tam)
                                                                               banin-tho   (python -m trung_tam.lam_viec — Bước 5, Bước 2, ghi sổ nền)
                                                                               PostgreSQL  (chỉ nghe trong máy, vào qua socket)
```

| Trên máy chủ | Là gì |
|---|---|
| `/opt/banin/app` | Bản mã đang chạy (thuộc root, dịch vụ chỉ đọc); file `BAN` ghi mã commit. `/opt/banin/cu` = bản trước, `/opt/banin/venv` = thư viện Python |
| `/etc/banin/trung_tam.env` | Cấu hình của hai dịch vụ (các biến ở mục 2); `cai_dat.sh` chỉ ghi lần đầu, sửa tay không bị đè (khóa thêm về sau như `TRUNG_TAM_BAN_APP` thì chạy lại `--cai-dat` được nối dòng còn thiếu) — sửa xong `sudo systemctl restart banin-api banin-tho` |
| `/var/lib/banin/kho_tep` | Kho tệp (PDF hồ sơ, báo cáo đã xuất) — chỉ người dùng `banin` đọc được |
| `/var/lib/banin/goi_ma` | Gói mã của thư mục Bá Nin đang phát hành, mỗi loại gói một thư mục (`TRUNG_TAM_GOI_MA`, mục 5l) — `phat_hanh_goi.py` chép vào |
| `/var/lib/banin/don_web` | Ảnh CCCD / chữ ký đã xử lý của đơn đang mở trên trang Nhập đơn bản web (mục 5q) — dọn sau 24 giờ, không sao lưu |
| `/var/lib/banin/ban_app` | Bản app Bá Nin đang phát hành cho các máy tự cập nhật và APK Bá Nin Quét cho nút tải ở trang đầu (`TRUNG_TAM_BAN_APP`, mục 5k) — `phat_hanh_app.py`, `phat_hanh_android.py` chép vào |
| CSDL `banin` | Role `banin` trùng tên người dùng hệ thống, vào qua socket của máy (peer) — không có mật khẩu CSDL nào |
| `banin-api`, `banin-tho` | Hai dịch vụ systemd, chạy bằng người dùng `banin`, tự chạy lại khi lỗi và khi máy khởi động; giờ Việt Nam (`TZ`) để tên báo cáo và ngày ghi sổ đúng giờ. Nhật ký: `journalctl -u banin-api` |
| `sudo banin-quan-tri …` | Lệnh `trung_tam.quan_tri` với người dùng + cấu hình của dịch vụ (ví dụ `sudo banin-quan-tri them-nguoi --email … --vai admin`) |

**Lệnh, chạy ở máy quản trị** (`trung_tam/trien_khai/dua_len.py`):

```text
python trung_tam/trien_khai/dua_len.py <người>@<máy> --khoa <khóa SSH> [--ban <commit>] [--cai-dat <tên miền>[,<tên khác>…]] [--chi-van-hanh] [--bat-chap-viec]
```

- Đóng gói bằng `git archive` đúng phần máy chủ cần của một commit (`trung_tam/`, `scripts/`, `ui/` trừ `ui/web`, `data/templates`, hai file thư viện — thay đổi **chưa commit không đi theo**), chép sang bằng `scp`, giải nén vào `/opt/banin/moi` rồi gọi `cap_nhat.sh`.
- Trước khi đổi bản, hỏi máy chủ `banin-van-hanh dang-chay`: còn việc đang làm trong hàng đợi thì dừng, không đưa lên (`--bat-chap-viec`: vẫn đưa) — [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 6.
- `cap_nhat.sh` (mỗi lần đổi bản): cài thư viện theo `constraints.txt` → dừng hai dịch vụ → đổi thư mục → `alembic upgrade head` → chạy lại → cài lại phần vận hành (`cai_van_hanh.sh`) → chờ `/api/v1/suc-khoe` trả lời, in bản đang chạy. Dịch vụ ngừng vài giây. Việc đang làm dở của máy làm việc được nhận lại khi hết hạn thuê (mục 5e).
- `--cai-dat <tên miền>` (lần đầu, hoặc khi đổi tên miền) chạy thêm `cai_dat.sh` trước đó. Nhiều tên miền thì phân cách dấu phẩy, không dấu cách — tên đầu là tên chính (dòng đầu Caddyfile `tên1, tên2 {`; `cai_van_hanh.sh` lấy tên này làm `TEN_MIEN` tự kiểm chứng chỉ khi chưa có `van_hanh.env`). Cài lại phải đưa đủ các tên đang dùng, tên bỏ sót mất HTTPS. `cai_dat.sh` cài PostgreSQL, LibreOffice bản không giao diện (Bước 5 tính lại công thức; mã tìm ở `/usr/bin/soffice` — `config.LIBREOFFICE_CANDIDATES`), Caddy; tạo người dùng `banin`, CSDL, file cấu hình, lệnh `banin-quan-tri`; mở cổng 80 / 443 ở tường lửa trong máy; ghi cấu hình Caddy. Chạy lại được, không đè CSDL hay file cấu hình đã có.
- **Trình duyệt in PDF đơn** (16/11/2026, `cai_trinh_duyet.sh`, `cap_nhat.sh` gọi mỗi lần đổi bản — trước khi dừng dịch vụ): trang Nhập đơn trên bản web in PDF bằng Chromium không giao diện trên máy chủ (`don_dang_ky.pdf_tu_html`; LibreOffice dựng đơn một thửa thành 2 trang nên không dùng). Ubuntu 24.04 chỉ có Chromium dạng snap (không thấy `/tmp` của dịch vụ) → Chrome for Testing bản Playwright (có bản arm64) cài vào `/opt/banin/trinh_duyet` (công cụ cài: venv `/opt/banin/playwright`), `/usr/local/bin/chromium` trỏ vào đó; phông `fonts-crosextra-caladea` (thay Cambria của đơn), `fonts-liberation` (Liberation Serif thay Times New Roman của Thông báo), cùng cỡ chữ nên đơn vẫn vừa trang. Đã đúng bản Playwright ghi trong script (`/opt/banin/trinh_duyet/.phien_ban`) thì bỏ qua ngay; lần đầu tải khoảng 200 MB + vài gói hệ thống, 1–3 phút. Cài hỏng (mạng, kho gói) thì `cap_nhat.sh` chỉ cảnh báo và vẫn đổi bản — tuyến PDF trả `503 thieu_trinh_duyet` tới lần cập nhật sau. Đo trong Ubuntu 24.04 sạch: cài xong, lần hai 0,02 giây, in đơn đất ở / nông nghiệp một thửa 1 trang, nhiều thửa 2 trang, Thông báo 1 trang; trên arm64 giả lập (qemu) cài được nhưng qemu không chạy được tiến trình con của Chromium — chưa in thử trên máy Oracle thật.
- `--chi-van-hanh`: chỉ chạy `cai_van_hanh.sh` của commit đó (sao lưu ra Drive, thử khôi phục hằng tuần, tự kiểm 5 phút / lần + báo ntfy / Healthchecks, kho tệp lên Drive khi đã bật `TRUNG_TAM_KHO_DRIVE_TOKEN`, nhật ký có trần, dịch vụ nền tự chạy lại, khóa ssh root, tự khởi động lại sau cập nhật bảo mật), **không** đổi bản mã đang chạy. Cách dùng: [quan-tri-may-chu.md](quan-tri-may-chu.md).
- File `.sh` / `.service` luôn xuống dòng LF (`.gitattributes`) — đóng gói trên Windows vẫn chạy được trên Linux.
- **Caddy không nén luồng sự kiện** (`/api/v1/su-kien`, `@nen not path …` trong Caddyfile do `cai_dat.sh` ghi): bộ nén giữ các khối nhỏ (một sự kiện, dòng `: ping`) trong bộ đệm nên app nối được (200) mà không nhận được gì. Đo 15/11/2026 với Caddy 2.6.2, cùng một yêu cầu: không nén — sự kiện về sau 0,4 giây, ping mỗi 15 giây; gzip / zstd — không có gì trong 20 giây. Đổi Caddyfile bằng tay thì giữ dòng này; các tuyến khác vẫn nén (bảng rà soát 9 dòng: 2 KB trên dây).
- **Caddy chặn thân lớn và bật HSTS** (16/11/2026, `cai_dat.sh`): `request_body { max_size 320MiB }` — trên trần 300 MB của máy chủ (mục 5o) một chút để thân vừa quá trần vẫn tới máy chủ và nhận câu báo tiếng Việt; `Strict-Transport-Security: max-age=31536000` — trình duyệt đã vào bằng HTTPS thì một năm không thử HTTP. Máy đã cài trước ngày này nhận hai dòng khi chạy lại `--cai-dat` với đủ các tên miền.
- **Dừng nhanh khi còn app đang nghe sự kiện:** kết nối sự kiện mở mãi nên `python -m trung_tam` đặt `timeout_graceful_shutdown` 5 giây (`__main__.HAN_DUNG_GIAY`) và `banin-api.service` đặt `TimeoutStopSec=20`. Trước khi có hai dòng này, cập nhật bản lúc còn một trang đang mở làm máy chủ ngừng nhận yêu cầu 90 giây (đo 15/11/2026); sau: 5 giây. App tự nối lại luồng sự kiện từ sự kiện cuối đã nhận.

**Dựng một máy mới — thứ tự:**

1. Tạo máy Ubuntu 24.04, đăng nhập được bằng khóa SSH với người dùng sudo không cần mật khẩu (máy Oracle: `ubuntu`).
2. Mở cổng TCP 80 và 443 ở tường lửa **của nhà cung cấp** (Oracle: *Security List* của subnet — lớp này nằm ngoài máy, `cai_dat.sh` không với tới).
3. Có một tên miền trỏ về IP của máy. Chưa có tên miền riêng thì dùng `<IP thay chấm bằng gạch>.sslip.io` (dịch vụ DNS công cộng trả lại đúng IP nằm trong tên). Có cả hai thì đưa cả hai, tên riêng trước (máy Oracle: `app.banin.id.vn,129-221-140-229.sslip.io`).
4. `python trung_tam/trien_khai/dua_len.py ubuntu@<IP> --khoa .secrets/<khóa> --cai-dat <tên miền>` — xong thì `https://<tên miền>/api/v1/suc-khoe` trả `{"ok": true, …}`.
5. Trên máy chủ: `sudo banin-quan-tri them-nguoi --email <gmail> --vai admin`.
6. Ở máy quản trị: đăng nhập app Bá Nin với địa chỉ máy chủ `https://<tên miền>` rồi đẩy dữ liệu bằng `trung_tam.day_len` (mục 5i).

**Đo trên máy Oracle (15/11/2026)** — máy quản trị ở Việt Nam, máy chủ ở Singapore:

- Cài lần đầu vài phút (tải khoảng 230 MB gói hệ thống + thư viện Python); cập nhật bản mới khoảng 10 giây khi thư viện không đổi; khởi động lại cả máy: API trả lời lại sau chưa tới một phút, các dịch vụ và luật tường lửa tự lên.
- Bộ test `tests/may_chu_trung_tam` chạy ngay trên máy chủ (Linux ARM, PostgreSQL 16) với một CSDL thử riêng: qua hết (CSDL thử xóa sau khi chạy).
- Một yêu cầu nhỏ qua HTTPS: khoảng 60 ms.
- Đẩy dữ liệu thật của Cẩm Lý (mục 5i): địa bàn, Biểu 1 (8.151 dòng), sổ theo dõi (29.144 dòng), hai phiên `ddk_cho_sa` + `ocr_lien_phong` (249 hồ sơ, 465 PDF, 900 MB) — **210 giây** (cùng lượt này tới máy chủ chạy ngay trên máy dev là 36 giây; phần hơn là tải PDF, khoảng 5 MB / giây). Đẩy lại: 19 giây, không tải tệp nào. Bảng rà soát đọc lại qua API khớp file từng dòng; bảng 457 dòng về trong 0,4 giây, một ảnh trang khoảng 0,1 giây.
- Bước 5 do `banin-tho` làm (LibreOffice 24.2 trên Linux): ba phiên, mỗi phiên 30–55 giây kể từ lúc xếp việc; báo cáo tải về khớp **từng ô** (BIEU 01, Chưa đạt chuẩn, DoiChieu) với báo cáo Bước 5 xuất trên Windows từ file gốc — phiên `ddk_trung_tam` 398 dòng BIEU 01, đạt kiểm công thức.
- Sự kiện trực tiếp (mục 5c): lượt thử đầu (xếp một việc, sự kiện về sau 0,5 giây) qua được chỉ vì khối đó đủ lớn; thử bằng trang Rà soát thì lộ ra Caddy giữ các sự kiện nhỏ — đã sửa (xem trên).
- **Trang Rà soát OCR nối thẳng máy chủ này qua Internet (15/11/2026, địa bàn giả đẩy lên bằng `day_len`, đã xóa sau khi thử):** bảng thật 714 dòng về trong 0,43 giây; ảnh trang 0,11–0,2 giây mỗi ảnh; Lưu 0,12 giây; tài khoản thứ hai lưu thì trang hiện sau khoảng một giây; sửa trùng dòng đang mở giữ được ô đang gõ; khởi động lại `banin-api` lúc trang đang mở: trang nối lại sau khoảng 2 giây từ đúng sự kiện cuối và nhận đủ phần bị lỡ.

**Vận hành (15/11/2026):** sao lưu ra Drive của tài khoản kho, tự kiểm và báo, lệnh quản trị người / quyền / thiết bị — [quan-tri-may-chu.md](quan-tri-may-chu.md). Đã đẩy đủ 9 phiên của Cẩm Lý (khớp từng phiên: 2.547 hồ sơ, 5.093 tệp, 6.788 dòng rà soát).

Đăng nhập Google thật từ app Windows tới máy chủ này chạy từ 16/11/2026; app cũ hơn 0.2.0 bị chặn (`TRUNG_TAM_BAN_TOI_THIEU=200`).

**Tên miền riêng** `app.banin.id.vn` chạy từ 16/11/2026 (bản ghi A → IP Oracle; Caddy nhận cả tên này lẫn `129-221-140-229.sslip.io`); app Windows mặc định tên mới từ 0.6.1.

**Chưa làm:** không giới hạn số yêu cầu theo địa chỉ: không có mật khẩu hay mã ngắn để dò — đăng nhập qua Google, phiên 256 bit, mã ghép 192 bit hết hạn sau 10 phút. Dịch vụ `banin-tho` bị dừng giữa chừng (cập nhật bản, khởi động lại máy) thì việc đang làm chờ hết hạn thuê 30 phút mới được nhận lại.
