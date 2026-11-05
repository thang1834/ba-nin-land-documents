# SmartDoc Scanner

App Mac quét hồ sơ đất đai với iPhone làm camera. Tự đặt tên theo số seri trên trang 1 GCN, kiểm tra lô và xuất đúng chuẩn file đang dùng. Mọi xử lý tài liệu chạy trên máy.

- Kế hoạch: [plan.md](plan.md)
- Bắt đầu nhanh: [docs/quick-start.vi.md](docs/quick-start.vi.md)
- Xử lý sự cố: [docs/troubleshooting.vi.md](docs/troubleshooting.vi.md)
- Kết quả kiểm thử: [docs/test-results.md](docs/test-results.md)
- Quyết định: [docs/decisions.md](docs/decisions.md)

Không đưa hồ sơ thật vào repo, log hay báo cáo.

## Phát triển

```bash
swift test --package-path Packages/SmartDocCore
```

```bash
./scripts/build-release.sh 1.0.1 "Ghi chú phiên bản"
```

```bash
./scripts/verify-release.sh
```

```bash
./scripts/eval-serial.sh ~/Documents/jobs/cds_bn
```

Build mới vào `release/` là nguồn của nút Cập nhật app trên máy này.
