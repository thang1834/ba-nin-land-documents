# Bá Nin Land Documents — quy ước làm việc

## Tài liệu đi cùng code
Mỗi khi sửa code làm thay đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi, **cập nhật tài liệu trong cùng lần sửa**:
- `README.md` — phần cốt lõi: kiến trúc vài dòng, cài đặt / chạy nhanh, bảng trạng thái, số test, mục lục `docs/`.
- `docs/` — tài liệu kỹ thuật chi tiết, sửa đúng file tương ứng: `kien-truc.md` (luồng xử lý, cây thư mục, cấu hình `config.py`, bảng thành phần), `cac-buoc.md` (tham số và quy tắc từng bước, báo cáo ngày, chấm điểm OCR, đọc bản đồ DGN), `giao-dien.md` (từng trang, thanh bên, chế độ kho trên giao diện), `kho-drive.md` (kho Google Drive + Sheets), `loi-thuong-gap.md` (bảng lỗi và thông báo), `bao-mat-luu-tru.md`, `bao-tri.md` (quy ước sửa code, mốc quyết định), `may-chu-trung-tam.md` (máy chủ trung tâm), `quan-tri-may-chu.md` (vận hành máy chủ thật: người dùng, sao lưu, theo dõi).
- `dong_goi/huong_dan/*.md` — hướng dẫn gửi kèm từng bản đóng gói (`BaNin`, `BaNin_RaSoat`, `BaNin_DoiTen`, `BaNin_KhongOCR`): sửa khi đổi nhãn nút / ô, cách cài hay lỗi mà file đó nhắc.
- `docs/HUONG_DAN_SU_DUNG.md` — hướng dẫn cho người vận hành (mô tả trang, nút, phím tắt, lỗi và cách xử lý).
- `ui/core/huong_dan.py` — nội dung trang Hướng dẫn trong giao diện (phải khớp với docs/HUONG_DAN_SU_DUNG.md).
- `--help` của script và docstring đầu file khi thêm/bỏ tham số.
Bỏ nút, phím tắt hay tham số thì xóa luôn chỗ nhắc đến nó trong tài liệu; đừng để tài liệu tả thứ không còn.

## Giao diện đang chạy
- Giao diện = máy chủ FastAPI `scripts/may_chu_giao_dien.py` (cổng 8501, `chay_giao_dien.bat`) + SPA Vue dựng sẵn ở `ui/web/dist`. Sửa `ui/api/**`, `ui/core/*.py`, `scripts/**` → người dùng chỉ cần F5 (vỏ `ui/api/vo_nap_lai.py` gọi `core/nap_lai` ở mỗi lần tải trang: gỡ module đổi, dựng lại app; việc đang chạy không mất). Phải khởi động lại `chay_giao_dien.bat` khi sửa: `ui/core/runner.py`, `ui/core/nap_lai.py`, `ui/core/so_nen.py`, `scripts/quy_chu.py`, `scripts/kho/loi.py`, `scripts/ocr/toa_do.py` (RapidOCR một bản), `ui/api/vo_nap_lai.py` (giữ một bản suốt tiến trình, `nap_lai.BO_QUA`), `ui/api/khoi_dong.py`, `scripts/may_chu_giao_dien.py`, `requirements.txt`, chính `chay_giao_dien.bat`, hay thuộc tính khởi tạo của dịch vụ được giữ qua nạp lại (`ui/api/dich_vu.py`: JobService, LocalTaskService, KhoFacade, ConfigStore, Khoa*) — nói rõ trong câu trả lời. Sửa `ui/web/src/**` (Vue) thì dựng lại `cd ui/web ; npm run build` rồi F5 để thử trên máy; **không commit `ui/web/dist` trong PR** — sau khi gộp vào `main`, workflow `.github/workflows/dung-dist.yml` tự dựng và commit `dist` (khoảng 2–3 phút), rồi mới kéo về.

## Kiểm tra
- Chạy `python -X utf8 -m pytest tests/ -q` sau khi sửa; thêm/sửa test đi kèm thay đổi (máy chủ: test API ở `tests/api/test_api_<trang>.py`).
- Sửa `ui/web/`: `cd ui/web && npm ci && npm run check` (dựng + `vue-tsc` + Vitest).
- Nhánh, commit, PR, gộp: theo `.claude/rules/GIT_WORKFLOW_RULES.md` (nhánh `claude/<mo-ta>` từ `origin/main`, commit tiếng Việt `<Khu vực>: …`, gộp bằng merge commit).
- Mỗi PR được CI kiểm lại (`.github/workflows/kiem.yml`, máy chạy riêng: `npm run check` + cả bộ pytest — `docs/bao-tri.md` mục 3b); CI không chặn gộp, xem dấu ✓ / ✗ ở PR trước khi gộp.
- Thêm / nâng thư viện Python: sửa `requirements.txt` (sàn) và `constraints.txt` (bản ghim) cùng lần.
- Sau khi sửa code chạy `graphify update .` (xem CLAUDE.md thư mục cha).

## ba-nin-quet/ — app riêng
- `ba-nin-quet/` là app **Bá Nin Quét** (Mac / iPhone SwiftUI, Windows .NET; tên cũ SmartDoc Scanner, thư mục cũ `smartdoc-scanner/`), nhập 13/11/2026 bằng `git subtree` (giữ lịch sử repo `stephhoang30/smartdoc-scanner`). Mã gói app điện thoại (Android `applicationId`, bundle ID iPhone) là `com.thangdz1834.banin` từ 20/11/2026 (trước `com.stephhoang.smartdoc.phone`; đổi nữa là app mới, mất dữ liệu đã cài, phải đăng ký lại OAuth client Android). Mã định danh nội bộ khác vẫn giữ chữ SmartDoc (bundle ID app Mac, namespace / gói Kotlin `com.stephhoang.smartdoc`, thư mục dữ liệu, dịch vụ ghép nối `_smartdoc-sync`, gói `SmartDocCore` / `SmartDoc.Core`, biến `SMARTDOC_*`): đổi là mất dữ liệu đã cài hay hết ghép được Mac ↔ iPhone. Tách riêng khỏi phần Python / web: không import qua lại, không dùng chung test, gói đóng gói hay đồ thị graphify.
- Sửa chỉ trong `ba-nin-quet/` thì quy tắc tài liệu ở trên không áp dụng; cập nhật `ba-nin-quet/README.md` và `ba-nin-quet/docs/` thay vào đó. Kiểm bằng `swift test --package-path ba-nin-quet/Packages/SmartDocCore` (bản Windows: `dotnet test ba-nin-quet/App/Windows/SmartDoc.Core.Tests`), không cần pytest / `npm run check` / `graphify update .`.
- Script của app (`ba-nin-quet/scripts/*.sh`) tự tính đường dẫn từ thư mục `ba-nin-quet/`; `build/`, `release/` nằm trong đó và bị `.gitignore` của app bỏ qua.
