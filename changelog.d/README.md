# changelog.d — mảnh changelog theo PR

Từ 28/12/2026 (Walter chốt), mỗi PR **không sửa trực tiếp** mục `Unreleased`
của `CHANGELOG.md` và không sửa dòng số test trong `README.md` nữa — hai chỗ
đó là điểm chạm chung khiến mọi PR còn lại xung đột mỗi khi một PR gộp
(sáng 28/12/2026: #1680 gộp khiến 5 PR cùng xung đột `CHANGELOG.md`, phải gỡ
và chạy lại Kiểm nhanh dù mã không đổi).

Thay vào đó, mỗi PR thêm **một file mảnh** ở thư mục này:

- Tên file: `<số-issue>-<tên-ngắn-không-dấu>.md`, ví dụ `1046-i18n-dot88.md`.
  Nhiều PR cùng một issue thì tên ngắn khác nhau là đủ, không trùng file.
- Nội dung: đúng một mục gạch đầu dòng như trong `CHANGELOG.md`, bắt đầu
  bằng `- `, ghi issue + ngày, ví dụ:
  `- I18n đợt 88 (#1046, 28/12/2026): …`
- PR thêm/bỏ test: khai đúng mẫu `README +N test` / `README -N test` trong
  mảnh, không sửa dòng số test của `README.md`. Test khoá số test cộng tổng
  khai báo của các mảnh chưa gom vào số README để so `pytest --collect-only`,
  nên khai sai/thiếu là CI đỏ; lúc gom mảnh, script xoá mảnh và cập nhật
  README một lần nên không cộng đôi.

Lúc chốt đợt/deploy, chạy một lần:

```bash
python -X utf8 scripts/ci/gom_changelog.py --so-test <N>
```

Script gom mọi mảnh (trừ file này) vào đầu mục `Unreleased` của
`CHANGELOG.md`, xoá các mảnh đã gom và cập nhật dòng số test của `README.md`
thành `<N>` (số `pytest --collect-only` thật lúc đó). `--kiem-tra` chỉ in
danh sách mảnh sẽ gom, không sửa file.
