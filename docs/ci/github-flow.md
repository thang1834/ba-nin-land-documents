# GitHub Flow / Feature Branch — cách làm việc với branch và PR ở kho này

Tham khảo: [GitHub Flow](https://docs.github.com/en/get-started/using-github/github-flow)
và mô hình Feature Branch (mỗi tính năng/sửa lỗi một branch ngắn hạn, gộp về `main`
qua Pull Request). Kho này áp dụng như sau:

## Vòng đời một thay đổi

1. **Branch ngắn hạn từ `main` mới nhất**, đặt tên `claude/<mô-tả-ngắn>`
   (việc của Lapis) — một branch một việc, sống vài giờ tới vài ngày, không nuôi
   branch dài hạn song song với `main`.
2. **Đẩy branch** → workflow *Tự mở PR* mở Pull Request vào `main`
   (tiêu đề lấy từ commit đầu), *Gán nhãn PR* gắn nhãn theo thư mục
   (`rust`, `python`, `ui`, `documentation`, `ci`, `map`, `vbdlis`;
   chạy `pull_request` chỉ PR cùng repo vì repo public bị GitHub chặn
   `pull_request_target` mặc định — `startup_failure`).
3. **Kiểm nhanh**: cả ba job chạy GitHub-hosted — chọn test
   (`ubuntu-latest`), chạy phần đã chọn (`windows-latest`), cổng
   *Kiểm nhanh phần thay đổi* (`ubuntu-latest`, check bắt buộc của
   Protect main); selector rỗng (PR chỉ docs) thì cổng xanh hosted,
   không chờ máy chạy riêng `may-chinh` (máy đó chỉ còn job Excel COM
   thật của Kiểm tổng). *Tự động hoá sau CI* (job `bao`) comment kết
   quả vào PR.
4. **Kiểm nhanh xanh + branch chứa `main` mới nhất** → *Tự động hoá sau CI*
   (job `gop`) gộp
   (merge commit, không xoá branch). Branch bị `main` bỏ lại thì
   *Tự cập nhật branch* cập nhật, CI chạy lại.
5. PR ghi `Closes #<số>` thì issue tự đóng khi gộp, kèm comment xác nhận.
6. **Kiểm tổng** (`kiem.yml`) và **deploy** vẫn chạy tay theo chốt của Walter —
   không tự động. Dọn branch đã gộp cũng hỏi trước.

## Trạng thái Project

Walter chốt 16:22 29/12/2026: luồng việc To do → Working → In review →
Merge ánh xạ vào trạng thái Project #8 hiện có như sau:

| Luồng Walter | Trạng thái Project #8 | Ý nghĩa |
|---|---|---|
| **To do** | `Backlog` → `Ready` | Chưa làm (`Backlog`); đã đủ điều kiện giao việc (`Ready`) |
| **Working** | `In progress` | Đang làm trong clone/branch, chưa mở PR hoặc PR còn đang sửa |
| **In review** | `Waiting CI` | PR đã mở, đang chờ Kiểm nhanh / giải conflict / sửa đỏ |
| **Merge** | (hành động gộp) → `Done` hoặc `Waiting deploy` | PR xanh + clean + chứa main mới nhất thì gộp; gộp xong PR sang `Done`; issue còn chờ deploy/nghiệm thu thì `Waiting deploy`, xong mới `Done` |

Ngoài luồng chính: `Needs decision` — chờ Walter chốt, không tự chuyển
sang Working khi chưa có quyết định.

Quy tắc đồng bộ:

- Mở issue: `Backlog` (hoặc `Ready` nếu giao ngay, `Needs decision` nếu chờ chốt).
- Bắt đầu làm/giao clone: `In progress`.
- Mở PR: PR `Waiting CI`, issue cha giữ `In progress` tới khi gộp.
- PR đỏ/conflict: vẫn `Waiting CI` kèm comment cụ thể; sửa xong chờ CI lại.
- PR xanh clean: gộp tuần tự, comment gộp đầy đủ, PR → `Done`.
- Issue chỉ đóng/`Done` khi đủ tiêu chí; còn chờ deploy thì `Waiting deploy`.

## Quy ước kèm theo

- Commit nhỏ, thông điệp tiếng Việt nói rõ việc; PR một chủ đề, không trộn việc.
- Lỗi/flake của repo: tạo issue, cách giải quyết ghi comment vào issue đó;
  tái diễn thì comment vào issue cũ (job `flake` của *Tự động hoá sau CI* hỗ trợ mẫu đã biết).
- Nâng bản phụ thuộc: Dependabot mở PR hằng tháng (chờ bản đủ 7 ngày tuổi),
  người duyệt gộp — không tự gộp. Quét bảo mật hằng tuần: workflow *Quét bảo mật*
  (gitleaks, cargo/pip/npm audit, Semgrep) và *CodeQL tuần* (`codeql.yml`,
  5 ngôn ngữ, lịch tuần + bấm tay, chạy thêm trước deploy — không chạy mỗi PR;
  kho public từ 20/12/2026 nên CodeQL dùng được, #1347).
- Không đẩy thẳng `main` trừ file workflow/cấu hình CI khi cần hiệu lực ngay
  (workflow chỉ chạy khi nằm trên branch mặc định) — và ghi rõ trong commit.
