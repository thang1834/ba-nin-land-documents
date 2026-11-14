# Máy chủ trung tâm (`trung_tam/`)

Máy chủ API + PostgreSQL dùng chung cho các app Windows / Mac (Tauri bọc giao diện Vue) và Android / iPhone (Bá Nin Quét). Hướng này người dùng chốt ngày 14/11/2026: **không làm bản web**, nhiều người ở nhiều nơi cùng làm, đồng bộ phải chặt chẽ. Máy chủ chạy trên Oracle A1 free (Ubuntu ARM, 2 OCPU / 12 GB); Drive chỉ giữ file. Đây là **giai đoạn 1** (phần lõi) — tài liệu này lớn dần theo từng giai đoạn.

Mục lục

1. [Vì sao tách khỏi `ui/api`](#1-vì-sao-tách-khỏi-uiapi)
2. [Chạy trên máy dev](#2-chạy-trên-máy-dev)
3. [Cấu trúc gói](#3-cấu-trúc-gói)
4. [Bảng nền và quy ước CSDL](#4-bảng-nền-và-quy-ước-csdl)
5. [Lỗi trả về](#5-lỗi-trả-về)
6. [Đổi cấu trúc bảng (Alembic)](#6-đổi-cấu-trúc-bảng-alembic)
7. [Test](#7-test)
8. [Các giai đoạn](#8-các-giai-đoạn)

---

## 1. Vì sao tách khỏi `ui/api`

Giao diện cục bộ (`ui/api`, cổng 8501) được dựng cho **một người trên một máy**: địa bàn chọn cho cả tiến trình (`config.dat_dia_ban` ghi đè biến module), chỉ nhận yêu cầu từ `127.0.0.1`, không đăng nhập, dữ liệu là file trong `data/`. Máy chủ trung tâm thì ngược lại: mỗi yêu cầu tự mang người dùng và địa bàn, dữ liệu có cấu trúc nằm trong PostgreSQL. Vì vậy là gói riêng `trung_tam/`, không sửa `ui/api` hay `config` toàn cục; các trang chuyển sang lần lượt ở giai đoạn 3 trở đi (viết lại phần đọc / ghi trên CSDL, giữ đường API mà Vue đang gọi). Lõi nghiệp vụ ở `scripts/` vẫn import được như thư viện.

`trung_tam/` không vào gói Windows (`dong_goi.py` chỉ chép `scripts/`, `ui/`…); thư viện riêng của nó nằm ở `trung_tam/requirements.txt` (bản ghim chung `constraints.txt`) để gói Windows không cài thêm thứ không dùng.

## 2. Chạy trên máy dev

1. Cài thư viện: `pip install -r requirements.txt -r trung_tam/requirements.txt -c constraints.txt`.
2. Tạo CSDL dev **một lần** (PostgreSQL đã cài trên máy, dịch vụ đang chạy): `powershell -ExecutionPolicy Bypass -File trung_tam\tao_csdl_dev.ps1` — psql hỏi mật khẩu tài khoản `postgres` ngay trong cửa sổ (không lưu); script tạo role `banin_dev` với mật khẩu ngẫu nhiên, hai CSDL `banin_dev` (chạy thử) và `banin_thu` (pytest), ghi chuỗi kết nối vào `.secrets/trung_tam.env`. Chạy lại thì đổi mật khẩu role và ghi lại file. Chạy từ worktree (`.claude/worktrees/<tên>`) thì file ghi vào `.secrets/` của thư mục dự án chính, và `trung_tam/cau_hinh.py` cũng đọc ở đó.
3. Dựng bảng: `alembic -c trung_tam/alembic.ini upgrade head`.
4. Chạy: `python -X utf8 -m trung_tam` (mặc định `127.0.0.1:8600`; `--dia-chi`, `--cong`). Thử: `GET http://127.0.0.1:8600/api/v1/suc-khoe` → `{"ok": true, "ban_csdl": "<bản migration>"}`.

**Cấu hình** (`trung_tam/cau_hinh.py`) — biến môi trường trước, rồi file `.secrets/trung_tam.env` (dòng `KHÓA=giá trị`):

| Biến | Dùng cho |
|---|---|
| `TRUNG_TAM_DB_URL` | CSDL chạy, dạng `postgresql+psycopg://người:mật khẩu@máy:cổng/tên` |
| `TRUNG_TAM_DB_THU` | CSDL riêng cho pytest — **bị xóa sạch** đầu mỗi lượt test, không trỏ vào CSDL thật |

Trên máy chủ thật đặt biến môi trường của dịch vụ (systemd) thay cho file.

## 3. Cấu trúc gói

```text
trung_tam/
  __main__.py        python -m trung_tam — chạy uvicorn (một tiến trình)
  ung_dung.py        tao_ung_dung(): app FastAPI, gắn bộ bắt lỗi và các tuyến trong CAC_ROUTER (ghi tường minh, không quét thư mục)
  cau_hinh.py        CauHinh.tu_moi_truong(), lay(khóa) — env rồi .secrets/trung_tam.env
  csdl.py            engine, nhà máy phiên, PHIEN (dependency: mỗi yêu cầu một giao dịch), cau_hinh_alembic()
  mo_hinh.py         bảng (SQLAlchemy 2, Mapped) — mục 4
  loi.py             LoiApi + bộ bắt lỗi — mục 5
  routers/           mỗi file một nhóm tuyến; GĐ1: suc_khoe.py
  alembic.ini, migrations/   đổi cấu trúc bảng — mục 6
  requirements.txt   sqlalchemy, alembic, psycopg[binary]
  tao_csdl_dev.ps1   tạo CSDL dev — mục 2
```

**Phiên CSDL của yêu cầu:** tuyến khai `phien: Session = PHIEN`. Mọi thay đổi của một yêu cầu — bản ghi, nhật ký, sự kiện — nằm trong một giao dịch; tuyến trả về bình thường thì commit, ném lỗi thì rollback. `PHIEN` dùng `scope='function'` của FastAPI: commit chạy xong **trước khi** gửi phản hồi, nên commit hỏng (vi phạm ràng buộc, mất kết nối) thì app nhận lỗi chứ không nhận 200 cho thứ chưa ghi.

## 4. Bảng nền và quy ước CSDL

Chín bảng của giai đoạn 1 (`trung_tam/mo_hinh.py`). Bảng nghiệp vụ (rà soát, bản đồ, đơn, tiếp nhận…) thêm ở giai đoạn dùng tới.

| Bảng | Chứa | Thay cho (hiện nay) |
|---|---|---|
| `nguoi_dung` | email (chữ thường, duy nhất), họ tên, vai `admin` / `nhan_vien`, khóa | Gmail được chia sẻ thư mục kho |
| `dia_ban` | mã như đường dẫn `data/` (`bac_ninh/cam_ly`), tên tỉnh / xã, mã ĐVHC | thư mục địa bàn, `dia_ban.json` |
| `thon` | tên, thứ tự, tờ bản đồ, thôn cũ (JSONB); duy nhất theo (địa bàn, tên) | `thon.json` |
| `quyen_dia_ban` | người × địa bàn × vai `sua` / `xem` (admin không cần dòng) | quyền chia sẻ thư mục Drive |
| `thiet_bi` | máy tính / điện thoại đã đăng nhập, loại, bản app, lúc thu hồi | `thiet_bi.json` của máy chủ tiếp nhận |
| `phien_dang_nhap` | sha256 của chuỗi phiên (app giữ chuỗi gốc), hạn, lúc đăng xuất | PIN + cookie LAN |
| `nhat_ky` | ai, thiết bị, địa bàn, hành động, đối tượng, trước / sau (JSONB) | log rải rác |
| `khoa_lap` | khóa chống gửi trùng (`Idempotency-Key`) + phản hồi đã trả, giữ 48 giờ | `op` của trang điện thoại |
| `su_kien` | sự kiện thay đổi cho app, `id` tăng dần làm con trỏ | — |

Quy ước:
- Khóa chính `id` BIGINT tự tăng; thời điểm luôn `timestamptz`, lấy `now()` của CSDL.
- Bảng người dùng sửa được mang `phien_ban` (mixin `CoPhienBan`, cùng `tao_luc`, `sua_luc`): mỗi lần sửa tăng 1; lệnh sửa gửi phiên bản đã đọc, lệch thì 409 `du_lieu_doi` kèm bản hiện tại — hai người không đè mất sửa của nhau (cơ chế viết ở giai đoạn 1, PR 3).
- Tên ràng buộc theo `NAMING` của `mo_hinh.py` để migration sinh ra ổn định và downgrade xóa đúng tên.
- Không xóa cứng dữ liệu nghiệp vụ: khóa / thu hồi bằng cột thời điểm; nhật ký giữ trước / sau.

## 5. Lỗi trả về

Cùng dạng với giao diện cục bộ (`ui/api/loi.py`) để app hiện lỗi một cách: `{"loi": <câu tiếng Việt cho người dùng>, "ma": <mã máy>, ...chi tiết}` — không traceback, không tên lớp lỗi, không câu của thư viện.

| Mã | HTTP | Khi nào |
|---|---|---|
| `du_lieu_sai` | 422 | Thiếu / sai kiểu trường (kèm `truong`) |
| `khong_co` | 404 | Địa chỉ không có |
| `sai_phuong_thuc` | 405 | Địa chỉ không nhận kiểu yêu cầu đó |
| `du_lieu_doi` | 409 | Bản ghi đã bị người khác sửa (kèm `hien_tai`) |
| `csdl_loi` | 503 | Không tới được CSDL / CSDL chưa tạo bảng |
| `loi_chuong_trinh` | 500 | Lỗi không lường trước — câu kết "— mã lỗi ABC123", thân có `ma_loi`; traceback cùng mã ra nhật ký máy chủ |

Tuyến báo lỗi chủ động bằng `LoiApi(status, ma, 'câu…', **chi_tiet)`.

## 6. Đổi cấu trúc bảng (Alembic)

- Sửa `trung_tam/mo_hinh.py`, rồi `alembic -c trung_tam/alembic.ini revision --autogenerate -m "<mô tả>"` → file mới trong `trung_tam/migrations/versions/` — **đọc lại** trước khi commit (autogenerate không thấy đổi tên cột, có thể đoán sai).
- Đưa CSDL lên: `alembic -c trung_tam/alembic.ini upgrade head` (máy chủ thật: chạy trước khi khởi động bản mới). Lùi một bản: `downgrade -1`.
- Chuỗi kết nối không ghi trong `alembic.ini`: `migrations/env.py` lấy `-x db=<url>`, kết nối truyền sẵn (test), hoặc `TRUNG_TAM_DB_URL`.
- Test `test_migration_khop_mo_hinh_va_xuong_len_sach` đỏ khi mô hình và migration lệch nhau.

## 7. Test

`python -X utf8 -m pytest tests/may_chu_trung_tam -q` (`tests/may_chu_trung_tam/conftest.py`):
- Cần `TRUNG_TAM_DB_THU`; không có thì mọi test dùng CSDL **bỏ qua** kèm lý do (máy chạy CI hiện chưa có CSDL thử), test không cần CSDL vẫn chạy.
- Đầu mỗi lượt pytest: xóa sạch schema `public` của CSDL thử rồi `alembic upgrade head`.
- Mỗi test chạy trong một giao dịch ngoài và rollback khi xong; phiên của yêu cầu commit vào savepoint (`join_transaction_mode='create_savepoint'`), nên test sau không thấy gì của test trước.
- Fixture: `phien` (phiên ORM trong giao dịch của test), `app_thu`, `may_khach` (TestClient).

## 8. Các giai đoạn

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| GĐ1 — PR 1 nền | Gói, cấu hình, CSDL, Alembic + 9 bảng nền, dạng lỗi, `/api/v1/suc-khoe`, script CSDL dev, test | Đang làm (14/11/2026) |
| GĐ1 — PR 2 danh tính | Đăng nhập Google (app gửi ID token, máy chủ cấp phiên), thiết bị, quyền địa bàn, chặn app bản cũ (426), lệnh tạo admin đầu tiên | Chưa làm |
| GĐ1 — PR 3 đồng bộ | Khóa lạc quan `phien_ban`, `Idempotency-Key`, nhật ký, sự kiện SSE; địa bàn / thôn làm mẫu; nhập `thon.json` / `dia_ban.json` có sẵn | Chưa làm |
| GĐ2 trở đi | Vỏ Tauri, Rà soát OCR + Bước 5, Bản đồ, máy admin "thợ", Tiếp nhận + Bá Nin Quét, Nhập đơn, vận hành | Chưa làm |
