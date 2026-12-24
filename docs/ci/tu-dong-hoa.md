# Tự động hoá CI/PR

Walter chốt 16/12/2026. Không tự chạy Kiểm tổng, không tự dọn branch đã gộp
— hai việc đó vẫn do người quyết.

| Workflow | Việc | Điều kiện |
|---|---|---|
| `tu-gop-pr.yml` | Tự gộp PR | Kiểm nhanh xanh đúng head, branch `claude/*`, không draft, branch chứa main mới nhất |
| `cap-nhat-branch.yml` | Tự cập nhật branch PR `claude/*` khi main tiến | Không xung đột; xung đột thì để người xử lý |
| `bao-ci-pr.yml` | Comment kết quả Kiểm nhanh vào PR | Xanh/đỏ đều báo, đỏ kèm test FAILED từ log |
| `tao-issue-flake.yml` | Tạo/comment issue flake | CI đỏ khớp mẫu flake đã biết; ngoài mẫu không tạo |
| `gan-nhan-pr.yml` (Tự động hoá PR) | Gán nhãn PR + đồng bộ Project #8 + comment xác nhận issue PR đóng | Một run cho mỗi sự kiện PR, từng job tự lọc: nhãn khi mở/đẩy/mở lại, Project khi mở/mở lại/gộp (cần secret dưới), xác nhận khi PR ghi `Closes #n` đã gộp và issue đã đóng |
| `arm64.yml` (sửa trigger) | Tự dựng artifact Rust ARM64 | Push main chạm `rust/**`; runner ARM64 tính phí kho riêng tư |

## Secret TU_DONG_HOA_PAT (Walter tự thêm, một lần)

`GITHUB_TOKEN` mặc định không ghi được Project v2 của user, và commit cập
nhật branch bằng token đó không kích hoạt Kiểm nhanh. Một fine-grained PAT
giải quyết cả hai:

1. GitHub → Settings → Developer settings → Fine-grained tokens → Generate.
2. Repository access: chỉ `ba-nin-land-documents`.
3. Repository permissions: Contents read/write, Pull requests read/write,
   Issues read/write.
4. Account permissions: Projects read/write.
5. Repo → Settings → Secrets and variables → Actions → New secret,
   tên `TU_DONG_HOA_PAT`, dán token.

Chưa có secret: đồng bộ Project bỏ qua êm; cập nhật branch vẫn chạy nhưng
Kiểm nhanh không tự chạy lại (workflow comment nhắc trong PR).

Secret có nhưng PAT thiếu quyền Account Projects read/write (mục 4 trên):
Job đồng bộ Project trong `gan-nhan-pr.yml` bắt lỗi quyền GraphQL (403 / "Resource not
accessible" / `FORBIDDEN`), báo warning vàng rõ "PAT thiếu quyền Projects,
bỏ qua đồng bộ, bookkeeping tay" rồi dừng êm — job xanh, không còn đỏ giả
ở mọi PR mở/gộp (23/12/2026). Lỗi khác (mạng, rate limit, Project/field
đổi) vẫn làm run đỏ thật. Trong lúc chưa cấp quyền, bookkeeping Project #8
làm tay qua browser; cấp đủ quyền Projects cho PAT thì đồng bộ tự chạy
lại, không cần sửa code.

## Tắt khẩn cấp

Actions → chọn workflow → ⋯ → Disable workflow. Tắt từng cái độc lập,
không ảnh hưởng Kiểm nhanh/Kiểm tổng.
