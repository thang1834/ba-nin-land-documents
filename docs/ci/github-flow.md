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
3. **Kiểm nhanh**: job chọn test chạy hosted (`ubuntu-latest`); có test
   phải chạy thì job trên máy chạy riêng chạy phần đã chọn, selector rỗng
   (PR docs/changelog) thì cổng xanh hosted, không chờ máy chạy riêng
   (#1347 lát 3). *Tự động hoá sau CI* (job `bao`) comment kết quả vào PR.
4. **Kiểm nhanh xanh + branch chứa `main` mới nhất** → *Tự động hoá sau CI*
   (job `gop`) gộp
   (merge commit, không xoá branch). Branch bị `main` bỏ lại thì
   *Tự cập nhật branch* cập nhật, CI chạy lại.
5. PR ghi `Closes #<số>` thì issue tự đóng khi gộp, kèm comment xác nhận.
6. **Kiểm tổng** (`kiem.yml`) và **deploy** vẫn chạy tay theo chốt của Walter —
   không tự động. Dọn branch đã gộp cũng hỏi trước.

## Quy ước kèm theo

- Commit nhỏ, thông điệp tiếng Việt nói rõ việc; PR một chủ đề, không trộn việc.
- Lỗi/flake của repo: tạo issue, cách giải quyết ghi comment vào issue đó;
  tái diễn thì comment vào issue cũ (job `flake` của *Tự động hoá sau CI* hỗ trợ mẫu đã biết).
- Nâng bản phụ thuộc: Dependabot mở PR hằng tháng (chờ bản đủ 7 ngày tuổi),
  người duyệt gộp — không tự gộp. Quét bảo mật hằng tuần: workflow *Quét bảo mật*
  (gitleaks, cargo/pip/npm audit, Semgrep; CodeQL cần GitHub Advanced Security
  cho repo private nên không dùng).
- Không đẩy thẳng `main` trừ file workflow/cấu hình CI khi cần hiệu lực ngay
  (workflow chỉ chạy khi nằm trên branch mặc định) — và ghi rõ trong commit.
