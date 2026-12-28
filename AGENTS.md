# Bá Nin — hướng dẫn cho agent

Quy ước làm việc đầy đủ ở [CLAUDE.md](CLAUDE.md) (tài liệu đi cùng code,
giao diện đang chạy, kiểm tra, nhánh/commit/PR). File này chỉ bổ sung
mục deslop-please dưới đây.

## deslop-please — linter kiến trúc (#1672)

- Khi refactor module, chạy
  [deslop-please](https://github.com/deterministic-machines/deslop-please)
  để kiểm cấu trúc: module sâu, giao diện hẹp. CI chạy hằng tuần và
  chạy tay ở `.github/workflows/deslop.yml` (3 gốc `rust/`, Python gốc,
  `ui/web`), không chặn PR/Kiểm tổng.
- Lỗi deslop-please báo phải sửa từ nguyên lý, không dịch chuyển cơ học
  để giấu lỗi:
  - `module-cycle` / `tangle`: lớp trừu tượng đúng là gì, module nào
    thuộc lớp nào?
  - `field-leak` / `shallow-module`: vì sao trường/hàm này tồn tại, mẫu
    dùng ra sao, giấu sau giao diện hẹp được không? Sửa tổng thể, không
    vá từng chỗ rò một.
  - `long-file`: tách theo trách nhiệm thật, không cắt file máy móc.
- `wide-directory` và `time-in-test` được ignore có chủ đích (thư mục
  tuyến/test lớn theo thiết kế; test tích hợp chờ máy chủ thật và đo
  hiệu năng đúng kỹ thuật) — đừng "sửa" hai nhóm này theo linter.
- Nợ hiện tại nằm ở baseline `ci/deslop/{rust,python,ui-web}.allow`.
  Sửa được nợ thì cập nhật baseline cùng PR
  (`--update-allow` đúng gốc, kèm `--ignore wide-directory,time-in-test`);
  không thêm dòng baseline mới để né lỗi mới ngoài khi có lý do ghi rõ
  trong PR.
