# SmartDoc Scanner

App Mac quét hồ sơ đất đai với iPhone làm camera. Tự đặt tên theo số seri trên trang 1 GCN, kiểm tra lô và xuất đúng chuẩn file đang dùng. Mọi xử lý tài liệu chạy trên máy.

Bản Windows x64 dựa trên macOS 1.0.26 có bộ cài và bản portable. Xem [hướng dẫn cài Windows và chuyển lô từ Mac](docs/windows.vi.txt).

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

### Dựng bản Windows trên Mac

Dùng .NET SDK 10.0.113 hoặc bản .NET 10 mới hơn có runtime từ 10.0.13, Python 3.11+, CMake, Ninja, MinGW-w64, NSIS và 7-Zip.

```bash
dotnet test App/Windows/SmartDoc.Core.Tests
dotnet test review-tests/windows
bash scripts/windows/build-ocr.sh
python3 scripts/windows/build.py
```

Gói Windows và mã SHA-256 nằm trong `release/windows/1.0.26-preview.2/`. Quá trình đóng gói giải nén lại cả bộ cài và ZIP để so từng tệp.
