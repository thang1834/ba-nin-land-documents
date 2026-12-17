# Đo bảng lớn (PC-10)

Trang đo gắn đúng các thành phần bảng của giao diện (`EditableGrid`, `LuoiHoSo`, `BangDuLieu`, `USelectMenu`) với dữ liệu giả cỡ thật, rồi đo trong Chromium: thời gian dựng tới khi bảng hiện, nhịp khung và tác vụ dài (hơn 50 ms) khi cuộn 1.500 px mỗi giây, thời gian thay dữ liệu, lọc, sắp, mở danh sách. Không cần máy chủ trung tâm, không đọc dữ liệu thật. Kết quả đã ghi: `docs/chuyen-giao-dien/nang-nuxt-ui-4-13.md` mục 7 (đã xoá 17/12/2026).

Chạy (trong `ui/web`; đặt `DO_BANG_RA` ra thư mục tạm ngoài kho, không commit bản dựng):

```powershell
$env:DO_BANG_RA = "$env:TEMP\do-bang"
npx vite build -c scripts/do-bang/vite.config.ts
python -m http.server 8661 --bind 127.0.0.1 --directory $env:TEMP\do-bang
```

Mở `http://127.0.0.1:8661/scripts/do-bang/index.html?kieu=<kiểu>&n=<số dòng>`: trang tự chạy một lượt, xong thì `document.title` là `xong` và kết quả ở `window.__kq` (JSON). Kiểu: `so` (lưới Sổ theo dõi), `luoi` (lưới chế độ Bảng của Rà soát OCR — chỉ các dòng của một hồ sơ), `bao` / `bao0` (BangDuLieu có / không chia trang), `dt` (BangDuLieu có cột chọn), `chon` / `chonv` (USelectMenu nghìn mục, không / có `virtualize`). Mỗi số đo chạy từ ba lượt tải lại trang trở lên, lấy trung vị. Muốn so với bản Nuxt UI khác thì cài tạm bản đó mà không ghi vào `package.json` (lệnh `npm install` của npm kèm tùy chọn không lưu, gói `@nuxt/ui@<bản>`), dựng sang thư mục khác, xong cài lại đúng bản ghim.

Số đo phụ thuộc máy (CPU, trình duyệt không GPU, các phiên khác đang chạy): chỉ so sánh trong cùng một đợt đo trên cùng máy.
