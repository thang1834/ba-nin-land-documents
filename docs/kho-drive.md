# Chế độ kho Google Drive — đã gỡ 22/11/2026

Chế độ kho (`KHO_BACKEND=drive`: mọi máy làm chung trên thư mục `GTDD` của Google Drive, mọi bảng là Google Sheet) chạy từ 26/10/2026, được máy chủ trung tâm thay ([may-chu-trung-tam.md](may-chu-trung-tam.md), [ban-web.md](ban-web.md)). Người dùng chốt ngày 22/11/2026 ([ke-hoach-rust.md](ke-hoach-rust.md) mục 8) gỡ hẳn khỏi phần mềm để khỏi viết lại bằng Rust. **Dữ liệu trên Drive giữ nguyên**, phần mềm không đụng tới nữa.

## 1. Dữ liệu ở đâu, lấy lại thế nào

- Thư mục `GTDD` trên Drive của tài khoản kho (`config.KHO_EMAIL_MAC_DINH`), cùng cây với `data/`: `GTDD/<tỉnh>/<xã>/…`, `templates`, `chuan`, `_he_thong`. Khác với hai thư mục của máy chủ trung tâm ("Bá Nin — hệ thống (không sửa)", "Bá Nin — Dữ liệu") — hai thư mục đó vẫn dùng.
- Lấy lại một địa bàn: mở Drive bằng tài khoản kho, tải thư mục `GTDD/<tỉnh>/<xã>/` về `data/<tỉnh>/<xã>/` của máy chạy. Bảng là Google Sheet thì tải dạng `.xlsx` và đặt lại tên như cũ (Drive lưu tên người dùng nhìn thấy): `theo_doi/THEO_DOI_GCN.xlsx`, `dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx` (trên Drive tên `<phường/xã> phân loại đất`), bảng rà soát trong `dot/<phiên>/ra_soat/`.
- Kéo về bằng lệnh cũ (đổi Sheet thành xlsx, kiểm sha256): chạy `scripts/kho_keo_ve.py` ở bản mã trước khi gỡ — commit `2eea9126` (`git worktree add <thư mục> 2eea9126`), tài liệu kỹ thuật đầy đủ của chế độ kho cũng ở commit đó.

## 2. Tài khoản kho và Google Cloud (vẫn dùng)

Máy chủ trung tâm ghi lên Drive của tài khoản kho (bản gốc kho tệp, bản sao lưu, Google Sheet báo cáo) bằng token riêng của nó ([quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3). Phần còn lại trong `scripts/kho/`:

| Module | Dùng ở |
|---|---|
| `drive_rest.py` | `trung_tam/kho_drive.py` (`muc_luc_drive`, `bao_cao_drive` dùng qua nó), `trung_tam/trien_khai/van_hanh.py`, `scripts/kho_dang_nhap.py`; `ui/core/ban_do.py` (`file_sha256`) |
| `loi.py` | `drive_rest`, `xac_thuc`, `trung_tam/routers/tien_do_bao_cao_ngay.py` |
| `xac_thuc.py` | `scripts/kho_dang_nhap.py`, `trung_tam/trien_khai/dang_nhap_drive.py` (so Gmail vừa chọn với token kho của máy) |
| `to_ban_do.py` | luật trạng thái file .dgn: `ui/core/ban_do.py`, `trung_tam/quan_tri_ban_do.py` |
| `__init__.py` | `ten_may()` — `scripts/bao_cao_ngay.py` |

- `drive_rest.py` đọc thân JSON / lỗi của Drive theo khúc, tối đa 16 MiB byte thực (#1029, không xét `Content-Length` khai; vượt trần báo `ResponseBodyTooLarge`, không thử lại); nội dung file tải về ghi thẳng ra đĩa theo khúc, không qua trần này.
- Đăng nhập tài khoản kho trên máy quản trị: `python -X utf8 scripts/kho_dang_nhap.py --kho` (thêm `--trang-thai`, `--dang-xuat`, `--thu-hoi`; bản Rust `banin kho-dang-nhap`, bật bằng `BANIN_LENH_RUST=kho-dang-nhap` — [rust/README.md](../rust/README.md) mục *Công cụ một lần*). Token mã hóa DPAPI ở `.secrets/google_token_kho.dpapi`, chỉ dùng được trên đúng máy và tài khoản Windows đó.
- Google Cloud project của tài khoản kho: bật Google Drive API và Google Sheets API; màn hình đồng ý *External*, *In production* (để *Testing* thì đăng nhập hết hạn sau 7 ngày); OAuth client loại *Desktop app*, JSON đặt ở `.secrets/google_client.json` (không kèm gói cài).

## 3. Máy còn đặt chế độ kho

Biến môi trường `KHO_BACKEND=drive`, hoặc `"kho": "drive"` trong `data/cau_hinh.json` (biến đè `cau_hinh.json`): script bước dừng (giao diện cục bộ 8501 — đã gỡ 24/11/2026 — cũng không mở, mã thoát 2), cùng câu `✗ Chế độ kho Drive (GTDD) đã gỡ khỏi phần mềm ngày 22/11/2026 mà máy này còn đặt … — chưa chạy gì. …` (`config.removed_drive_store_error`) — không làm nhầm trên `data/` trống. Về chế độ máy: bỏ biến (`setx KHO_BACKEND ""` rồi mở cửa sổ lệnh mới, hoặc xóa ở Cài đặt Windows) hay xóa dòng `"kho"` trong `data/cau_hinh.json`, chép dữ liệu địa bàn về như mục 1. Phần mềm không tự sửa cấu hình. Script bước chạy với `GTDD_DATA_ROOT` (máy thợ, máy chủ trung tâm) không kiểm: gốc dữ liệu do bên gọi chỉ rõ. Bản chỉ Rà soát OCR / chỉ Đổi tên xưa nay luôn làm trên máy nên bỏ qua hai chỗ đặt này.

Máy cài gói kho Drive cũ (`PHIEN_BAN.txt` không có dòng `Chế độ: máy`, không đặt biến nào) **không nhận ra được** khi cài gói mới đè lên: mở ra là chế độ máy với `data/` đang có. Máy đó hỏi quản trị trước khi cài; đừng phát bản cập nhật cho loại `BaNin_Drive`. Từ 24/11/2026 không dựng gói mới nữa (đóng gói đã gỡ cùng giao diện cục bộ 8501).
