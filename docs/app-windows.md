# App Windows (`vo_app/`)

App cài đặt cho Windows, làm bằng Tauri 2 (Rust + WebView2 có sẵn của Windows). Đây là **giai đoạn 2** của hướng "app + máy chủ trung tâm" người dùng chốt ngày 14/11/2026 ([may-chu-trung-tam.md](may-chu-trung-tam.md)); bản Mac làm sau. Phạm vi người dùng chốt cho giai đoạn này: **vỏ app + đăng nhập** — các trang làm việc vẫn do máy chủ giao diện trên máy (cổng 8501) phục vụ như khi mở bằng trình duyệt; từng trang chuyển sang máy chủ trung tâm ở giai đoạn 3 trở đi.

Mục lục

1. [App gồm gì](#1-app-gồm-gì)
2. [Máy dựng cần gì](#2-máy-dựng-cần-gì)
3. [Chạy thử và dựng bộ cài](#3-chạy-thử-và-dựng-bộ-cài)
4. [Cấu trúc `vo_app/`](#4-cấu-trúc-vo_app)
5. [Lệnh của app và quyền gọi](#5-lệnh-của-app-và-quyền-gọi)
6. [Test](#6-test)
7. [Các bước và trạng thái](#7-các-bước-và-trạng-thái)

---

## 1. App gồm gì

Hai cửa sổ trong một app:

- **Cửa sổ vỏ** (nhãn `vo`, nội dung gói sẵn trong app — `vo_app/src`, Vue 3 + Nuxt UI cùng bản với `ui/web`): chạy được cả khi máy chủ giao diện trên máy chưa bật.
  - Thẻ **Giao diện trên máy**: nhãn trạng thái (*Đang kiểm…* / *Đang chạy* / *Chưa chạy* / *Đang khởi động…*, hỏi lại mỗi 3 giây), ô **Thư mục Bá Nin** + nút **Chọn thư mục**, nút **Khởi động** (chạy `chay_giao_dien.bat khay` trong thư mục đó — vào thẳng khay hệ thống, không cửa sổ đen, không tự mở trình duyệt; chờ máy chủ lên tối đa 90 giây), nút **Mở giao diện**.
  - Thẻ **Cài đặt**: ô **Địa chỉ máy chủ trung tâm** + nút **Lưu** (dùng từ khi có đăng nhập). Chỉ nhận `https://…`; `http://` chỉ nhận với `127.0.0.1` / `localhost` (thử trên máy) — phiên đăng nhập không đi qua đường không mã hóa ra ngoài máy. Địa chỉ lưu lại chỉ còn phần gốc (bỏ đường dẫn, tham số).
- **Cửa sổ giao diện** (nhãn `giao-dien`): mở thẳng `http://127.0.0.1:8501/` — đúng Host / Origin mà `ui/api/ranh_gioi.py` nhận, nên **không sửa gì** ở `ui/web` hay `ui/api`. Bấm **Mở giao diện** lần nữa thì đưa cửa sổ đang có lên trước.

Vì sao chưa gói `ui/web/dist` vào app: giao diện gọi máy chủ bằng đường tương đối `/api/…` ở 179 chỗ (cả `<img>` và liên kết tải file); gói vào app thì các đường đó trỏ sai nơi. Việc đổi đường gọi làm theo từng trang khi trang đó chuyển sang máy chủ trung tâm.

Cài đặt (thư mục, địa chỉ máy chủ) lưu ở `cai_dat.json` trong thư mục dữ liệu của app (`%APPDATA%\vn.banin.desktop\`), không chứa bí mật.

**Thư mục Bá Nin** là thư mục có `chay_giao_dien.bat` và `scripts\may_chu_giao_dien.py`: bản mã nguồn, hoặc gói `BaNin_…` đã giải nén ([dong-goi.md](dong-goi.md)). Chọn thư mục khác thì nút Khởi động báo *Thư mục đã chọn không phải thư mục Bá Nin*. Giao diện khởi động từ app chạy ở khay hệ thống như chế độ khay của `chay_giao_dien.bat` (tắt bằng mục Thoát của biểu tượng khay); đóng app không tắt nó.

## 2. Máy dựng cần gì

- **Rust** (toolchain `stable-x86_64-pc-windows-msvc`): cài bằng `rustup-init.exe` tải từ rustup.rs (so SHA-256 với file `.sha256` cùng chỗ). Máy chính cài ngày 14/11/2026: cargo 1.100.
- **Visual Studio có bộ C++** (đã có sẵn cho `dong_goi.py`) và **Node 24 / npm 11** (như `ui/web`).
- **WebView2**: có sẵn trên Windows 11; bộ cài của app tự tải WebView2 nếu máy nhận chưa có.
- Lần dựng bộ cài đầu tiên Tauri tự tải NSIS (công cụ tạo bộ cài) về bộ nhớ đệm của nó.

Máy chỉ **dùng** app không cần thứ nào ở trên.

## 3. Chạy thử và dựng bộ cài

```bash
cd vo_app
npm ci
npm run tauri dev      # chạy thử: cửa sổ vỏ nạp từ Vite (127.0.0.1:1420), sửa src/ là thấy ngay
npm run tauri build    # bộ cài: src-tauri/target/release/bundle/nsis/BaNin_<bản>_x64-setup.exe
```

- Bộ cài NSIS cài cho **người dùng hiện tại** (không hỏi quyền quản trị). Bộ cài chưa ký số: Windows SmartScreen cảnh báo lần đầu (*More info → Run anyway*).
- Đồ dựng Rust nằm ở `vo_app/src-tauri/target/` (vài GB, không vào git). Lần dựng đầu mất vài phút, các lần sau nhanh.
- Số bản ghi ở ba chỗ, đổi cùng lúc: `vo_app/package.json`, `vo_app/src-tauri/Cargo.toml`, `vo_app/src-tauri/tauri.conf.json`.
- `vo_app/` không vào gói ZIP của `dong_goi.py` và không dùng chung `node_modules` với `ui/web`.

## 4. Cấu trúc `vo_app/`

```text
vo_app/
  package.json, vite.config.ts, vitest.config.ts, tsconfig*.json, index.html
  src/
    main.ts        dựng app Vue + Nuxt UI (router một đường trong bộ nhớ — Nuxt UI bản Vue cần vue-router)
    App.vue        cửa sổ vỏ: thẻ Giao diện trên máy, thẻ Cài đặt
    dung-vo.ts     trạng thái + thao tác của vỏ (taoVo) — tách khỏi App.vue để test không cần dựng Nuxt UI
    tauri.ts       MỌI lời gọi sang Rust / plugin Tauri (lệnh, cài đặt, hộp chọn thư mục) — test thay cả file này
  tests/dung-vo.test.ts
  src-tauri/
    Cargo.toml, Cargo.lock, build.rs (khai danh sách lệnh của app), tauri.conf.json (cửa sổ vỏ, CSP, bộ cài NSIS)
    capabilities/vo.json    quyền của cửa sổ vỏ — mục 5
    src/main.rs, src/lib.rs (đăng ký plugin + lệnh), src/giao_dien.rs (kiểm 8501, khởi động, mở cửa sổ, kiểm địa chỉ máy chủ)
    icons/                  biểu tượng app (chữ BN trên nền đen), bieu_tuong_goc.png là ảnh gốc
```

Biểu tượng của vỏ đóng gói sẵn (danh sách `BIEU_TUONG` trong `vite.config.ts`); CSP của app chỉ cho nội dung của chính app và kênh gọi lệnh, không kết nối ra ngoài.

## 5. Lệnh của app và quyền gọi

| Lệnh (Rust, `src-tauri/src/giao_dien.rs`) | Làm gì |
|---|---|
| `trang_thai_may` | `GET http://127.0.0.1:8501/api/he-thong/suc-khoe` (hạn 2 giây), thân có chữ `gtdd-giao-dien` → đang chạy |
| `khoi_dong_giao_dien(thu_muc)` | Kiểm thư mục (`tim_bat`), đang chạy rồi thì thôi, không thì chạy `cmd /c chay_giao_dien.bat khay` không cửa sổ |
| `mo_giao_dien` | Chưa chạy → báo; có rồi → mở / đưa lên trước cửa sổ `giao-dien` |
| `kiem_dia_chi_may_chu(dia_chi)` | Chuẩn hóa địa chỉ máy chủ trung tâm (`chuan_dia_chi`) hoặc trả câu lỗi |

- Lỗi trả về vỏ là **một câu tiếng Việt** cho người dùng; chi tiết kỹ thuật chỉ in ra stderr của app. Lỗi không phải chuỗi thì vỏ hiện câu chung.
- **Quyền gọi:** `build.rs` khai tường minh danh sách lệnh, nên lệnh nào cũng phải được cấp trong `capabilities/vo.json` (`allow-<tên-lệnh>`) mới gọi được, và capability đó chỉ áp cho cửa sổ `vo`. Cửa sổ `giao-dien` (nội dung từ `http://127.0.0.1:8501`) không nằm trong capability nào — không gọi được lệnh, không đọc được cài đặt. Thêm lệnh mới: thêm vào `build.rs`, `lib.rs` và `capabilities/vo.json`.

## 6. Test

- Rust: `cd vo_app/src-tauri && cargo test` — chuẩn hóa / từ chối địa chỉ máy chủ, nhận diện thư mục Bá Nin.
- Vỏ: `cd vo_app && npm run check` (dựng + `vue-tsc` + Vitest) — nạp cài đặt, trạng thái, Khởi động (chưa chọn thư mục, chờ lên, quá 90 giây, lệnh từ chối), Mở giao diện, chọn thư mục, lưu địa chỉ máy chủ.
- CI (`kiem.yml`) **chưa** chạy hai bộ này (máy chạy CI chưa cài Rust); chạy tay trước khi mở PR sửa `vo_app/`.

## 7. Các bước và trạng thái

| Bước | Nội dung | Trạng thái |
|---|---|---|
| A — khung app | Cửa sổ vỏ (trạng thái, Khởi động, Mở giao diện, cài đặt), cửa sổ giao diện, bộ cài NSIS | 14/11/2026 — đã dựng, cài và chạy thử trên máy chính (mở giao diện đang chạy, lưu địa chỉ máy chủ, cửa sổ giao diện bị từ chối mọi lệnh); **chưa bấm thử nút Khởi động** khi giao diện đang tắt |
| B — đăng nhập | Đăng nhập Gmail (OAuth + PKCE qua trình duyệt hệ thống) vào máy chủ trung tâm, phiên lưu trong Windows Credential Manager, hiện người + quyền | Chưa làm |
| C — tự cập nhật | Cập nhật app từ máy chủ trung tâm (cần có máy chủ thật) | Chưa làm |
