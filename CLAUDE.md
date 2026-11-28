# Bá Nin Land Documents — quy ước làm việc

## Tài liệu đi cùng code
Mỗi khi sửa code làm thay đổi hành vi, giao diện, tham số, cấu trúc file hay thông báo lỗi, **cập nhật tài liệu trong cùng lần sửa**:
- `README.md` — phần cốt lõi: kiến trúc vài dòng, cài đặt / chạy nhanh, bảng trạng thái, số test, mục lục `docs/`.
- `docs/` — tài liệu kỹ thuật chi tiết, sửa đúng file tương ứng: `kien-truc.md` (luồng xử lý, cây thư mục, cấu hình `config.py`, bảng thành phần), `cac-buoc.md` (tham số và quy tắc từng bước, báo cáo ngày, chấm điểm OCR, đọc bản đồ DGN), `giao-dien.md` (từng trang, thanh bên, chế độ kho trên giao diện), `kho-drive.md` (kho Google Drive + Sheets), `loi-thuong-gap.md` (bảng lỗi và thông báo), `bao-mat-luu-tru.md`, `bao-tri.md` (quy ước sửa code, mốc quyết định), `may-chu-trung-tam.md` (máy chủ trung tâm), `quan-tri-may-chu.md` (vận hành máy chủ thật: người dùng, sao lưu, theo dõi).
- `docs/HUONG_DAN_SU_DUNG.md` — hướng dẫn cho người vận hành (mô tả trang, nút, phím tắt, lỗi và cách xử lý).
- `ui/core/huong_dan.py` — nội dung trang Hướng dẫn trong giao diện (phải khớp với docs/HUONG_DAN_SU_DUNG.md).
- `--help` của script và docstring đầu file khi thêm/bỏ tham số.
Bỏ nút, phím tắt hay tham số thì xóa luôn chỗ nhắc đến nó trong tài liệu; đừng để tài liệu tả thứ không còn.

## Giao diện đang chạy
- Giao diện = SPA Vue dựng sẵn ở `ui/web/dist`, do máy chủ trung tâm (`trung_tam/`, https://banin.id.vn) phục vụ ở `/lam-viec/` (`trung_tam/routers/web.py`); mở bằng trình duyệt hoặc app Bá Nin (`vo_app/`, chỉ mở bản web). Giao diện cục bộ 8501 (`scripts/may_chu_giao_dien.py`, `ui/api/**`, `chay_giao_dien.bat`, chế độ "Trên máy này") và `dong_goi/` đã gỡ 24/11/2026 — người dùng chốt. Sửa `trung_tam/**`, `ui/core/*.py`, `scripts/**` hay `ui/web/dist` chỉ có hiệu lực với người dùng sau khi đưa lên máy chủ trung tâm (máy thợ chạy bản mã của nó — `trung_tam/tho.py`); nói rõ trong câu trả lời khi cần đưa lên / cập nhật máy thợ. Sửa `ui/web/src/**` (Vue) thì thử bằng `cd ui/web ; npm run dev` (proxy `/api` sang máy chủ trung tâm thử `python -m trung_tam`, cổng 8600 — biến `GTDD_API`); **không commit `ui/web/dist` trong PR** — sau khi gộp vào `main`, workflow `.github/workflows/dung-dist.yml` tự dựng và commit `dist` (khoảng 2–3 phút), rồi mới kéo về.

## Kiểm tra
- Chạy `python -X utf8 -m pytest tests/ -q` sau khi sửa; thêm/sửa test đi kèm thay đổi (máy chủ trung tâm: test API ở `tests/may_chu_trung_tam/test_<trang>.py`).
- Sửa `ui/web/`: `cd ui/web && npm ci && npm run check` (dựng + `vue-tsc` + Vitest).
- Nhánh, commit, PR, gộp: theo `.claude/rules/GIT_WORKFLOW_RULES.md` (nhánh `claude/<mo-ta>` từ `origin/main`, commit tiếng Việt `<Khu vực>: …`, gộp bằng merge commit).
- CI (`.github/workflows/kiem.yml`: `npm run check` + cả bộ pytest + `ruff check` (lỗi thật, `ruff.toml`) + *Kiểm phụ thuộc* — cargo-deny / pip-audit / npm audit, `docs/bao-tri.md` mục 3c; `rust.yml`: fmt / clippy / test / dựng — máy chạy riêng, `docs/bao-tri.md` mục 3b) từ 25/11/2026 **chạy theo đợt** (người dùng chốt, tạm thời tới khi hạn mức GitHub Actions sang kỳ mới thì trả lại như cũ): không tự chạy mỗi PR, chạy tay một lượt trên `main` sau mỗi đợt gộp và trước khi đưa lên máy chủ (`gh workflow run kiem.yml --ref main`, `gh workflow run rust.yml --ref main`); trước khi gộp vẫn chạy các test liên quan trên máy.
- Thêm / nâng thư viện Python: sửa `requirements.txt` (sàn) và `constraints.txt` (bản ghim) cùng lần.
- Sau khi sửa code chạy `graphify update .` (xem CLAUDE.md thư mục cha).

## ba-nin-quet/ — app riêng
- `ba-nin-quet/` là app **Bá Nin Quét** (Mac / iPhone SwiftUI, Windows .NET; tên cũ SmartDoc Scanner, thư mục cũ `smartdoc-scanner/`), nhập 13/11/2026 bằng `git subtree` (giữ lịch sử repo `stephhoang30/smartdoc-scanner`). Mã gói app điện thoại (Android `applicationId`, bundle ID iPhone) là `com.thangdz1834.banin` từ 20/11/2026 (trước `com.stephhoang.smartdoc.phone`; đổi nữa là app mới, mất dữ liệu đã cài, phải đăng ký lại OAuth client Android). Mã định danh nội bộ khác vẫn giữ chữ SmartDoc (bundle ID app Mac, namespace / gói Kotlin `com.stephhoang.smartdoc`, thư mục dữ liệu, dịch vụ ghép nối `_smartdoc-sync`, gói `SmartDocCore` / `SmartDoc.Core`, biến `SMARTDOC_*`): đổi là mất dữ liệu đã cài hay hết ghép được Mac ↔ iPhone. Tách riêng khỏi phần Python / web: không import qua lại, không dùng chung test, gói đóng gói hay đồ thị graphify.
- Sửa chỉ trong `ba-nin-quet/` thì quy tắc tài liệu ở trên không áp dụng; cập nhật `ba-nin-quet/README.md` và `ba-nin-quet/docs/` thay vào đó. Kiểm bằng `swift test --package-path ba-nin-quet/Packages/SmartDocCore` (bản Windows: `dotnet test ba-nin-quet/App/Windows/SmartDoc.Core.Tests`), không cần pytest / `npm run check` / `graphify update .`.
- Script của app (`ba-nin-quet/scripts/*.sh`) tự tính đường dẫn từ thư mục `ba-nin-quet/`; `build/`, `release/` nằm trong đó và bị `.gitignore` của app bỏ qua.
