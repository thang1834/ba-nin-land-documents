# CI nhanh VH-6 (chốt 14/12/2026)

Mỗi PR tự chạy **Kiểm nhanh** chỉ test phần thay đổi; **Kiểm tổng**
(`kiem.yml`, 35–55 phút) chạy tay một lần trên main trước deploy/gộp đợt,
không chạy lại cho từng PR.

## Ánh xạ phần thay đổi -> test

`scripts/ci/chon_test_nhanh.py` nhận khoảng commit git
(`origin/main...HEAD`) hoặc danh sách file đổi, in JSON:

| File đổi | Chạy |
|---|---|
| `docs/**`, `*.md` | không test (README: test đếm số) |
| `ui/web/**` | Vitest + vue-tsc (`npm run check`) |
| `trung_tam/routers/<tên>.py` | pytest `tests/may_chu_trung_tam/test_*<từ khóa>*.py` |
| `rust/crates/<crate>/**` | `cargo test -p <crate>` + parity `test_cua_rust*` |
| migration/SQL | test nền + trạng thái đơn |
| requirements/package | job kiểm phụ thuộc |
| `kiem.yml`/`rust.yml` chỉ đổi dòng ghim `uses: <action>@<SHA>` của cùng action (Dependabot nâng action, 02/01/2027) | test cấu hình `.github` + lượt nhanh; không bắt Kiểm tổng cho chính workflow Kiểm tổng — Kiểm tổng chạy tay trên main trước deploy vẫn chạy bản action mới. Đổi dòng khác/action khác vẫn `can_kiem_tong` |
| không ánh xạ được / nền Rust / hạ tầng test | gắn cờ `can_kiem_tong`, báo trong PR |

## Workflow kiểm nhanh

GitHub integration không ghi được `.github/workflows/` qua API nên nội dung
workflow để ở `docs/ci/kiem-nhanh.yml` trong PR này, Walter duyệt rồi tạo
file `.github/workflows/kiem-nhanh.yml` qua web UI (hoặc git máy quản trị)
bằng đúng nội dung đó. Workflow: trigger `pull_request` (chỉ nhánh trong
kho), concurrency hủy lượt cũ cùng PR, runner self-hosted Windows, một job
duy nhất gọi script chọn test rồi chạy đúng phần đã chọn; `can_kiem_tong`
thì job đỏ kèm lý do để người gộp biết phải chạy Kiểm tổng.
