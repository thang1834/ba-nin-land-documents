# App Windows (`vo_app/`)

App cài đặt cho Windows, làm bằng Tauri 2 (Rust + WebView2 có sẵn của Windows). Đây là **giai đoạn 2** của hướng "app + máy chủ trung tâm" người dùng chốt ngày 14/11/2026 ([may-chu-trung-tam.md](may-chu-trung-tam.md)); bản Mac làm sau. Phạm vi người dùng chốt cho giai đoạn này: **vỏ app + đăng nhập** — các trang làm việc vẫn do máy chủ giao diện trên máy (cổng 8501) phục vụ như khi mở bằng trình duyệt; từng trang chuyển sang máy chủ trung tâm ở giai đoạn 3 trở đi.

Mục lục

1. [App gồm gì](#1-app-gồm-gì)
2. [Máy dựng cần gì](#2-máy-dựng-cần-gì)
3. [Chạy thử và dựng bộ cài](#3-chạy-thử-và-dựng-bộ-cài)
4. [Cấu trúc `vo_app/`](#4-cấu-trúc-vo_app)
5. [Lệnh của app và quyền gọi](#5-lệnh-của-app-và-quyền-gọi)
5b. [Đăng nhập](#5b-đăng-nhập)
5c. [Trang giao diện gọi máy chủ trung tâm](#5c-trang-giao-diện-gọi-máy-chủ-trung-tâm)
6. [Test](#6-test)
7. [Các bước và trạng thái](#7-các-bước-và-trạng-thái)

---

## 1. App gồm gì

Hai cửa sổ trong một app:

- **Cửa sổ vỏ** (nhãn `vo`, nội dung gói sẵn trong app — `vo_app/src`, Vue 3 + Nuxt UI cùng bản với `ui/web`): chạy được cả khi máy chủ giao diện trên máy chưa bật.
  - Thẻ **Tài khoản**: chưa nhập địa chỉ máy chủ thì nhắc nhập ở thẻ Cài đặt; có rồi thì nút **Đăng nhập bằng Gmail** (mở trình duyệt, trong lúc chờ có nút **Hủy**); đã đăng nhập thì nhãn *Đã đăng nhập*, họ tên, Gmail, vai (*Quản trị viên* / *Nhân viên*), các địa bàn được giao (*sửa* / *chỉ xem*) và nút **Đăng xuất** — mục 5b.
  - Thẻ **Giao diện trên máy**: nhãn trạng thái (*Đang kiểm…* / *Đang chạy* / *Chưa chạy* / *Đang khởi động…*, hỏi lại mỗi 3 giây), ô **Thư mục Bá Nin** + nút **Chọn thư mục**, nút **Khởi động** (chạy `chay_giao_dien.bat khay` trong thư mục đó — vào thẳng khay hệ thống, không cửa sổ đen, không tự mở trình duyệt; chờ máy chủ lên tối đa 90 giây), nút **Mở giao diện**.
  - Thẻ **Cài đặt**: ô **Địa chỉ máy chủ trung tâm** + nút **Lưu** (lưu xong app hỏi lại máy chủ mới "tôi là ai"). Chỉ nhận `https://…`; `http://` chỉ nhận với `127.0.0.1` / `localhost` (thử trên máy) — phiên đăng nhập không đi qua đường không mã hóa ra ngoài máy. Địa chỉ lưu lại chỉ còn phần gốc (bỏ đường dẫn, tham số).
- **Cửa sổ giao diện** (nhãn `giao-dien`): mở thẳng `http://127.0.0.1:8501/` — đúng Host / Origin mà `ui/api/ranh_gioi.py` nhận, nên **không sửa gì** ở `ui/web` hay `ui/api`. Bấm **Mở giao diện** lần nữa thì đưa cửa sổ đang có lên trước.

Vì sao chưa gói `ui/web/dist` vào app: giao diện gọi máy chủ bằng đường tương đối `/api/…` ở 179 chỗ (cả `<img>` và liên kết tải file); gói vào app thì các đường đó trỏ sai nơi. Việc đổi đường gọi làm theo từng trang khi trang đó chuyển sang máy chủ trung tâm.

Cài đặt (thư mục, địa chỉ máy chủ, mã thiết bị máy chủ đã cấp) lưu ở `cai_dat.json` trong thư mục dữ liệu của app (`%APPDATA%\vn.banin.desktop\`), không chứa bí mật. Phiên đăng nhập **không** nằm ở đây (mục 5b).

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
- **Client đăng nhập Google** gắn vào app lúc dựng: `build.rs` đọc client loại Desktop ở `.secrets/google_client.json` của dự án (dựng từ worktree thì lấy của thư mục dự án chính; chỉ file khác bằng biến `BANIN_GOOGLE_CLIENT_JSON`). Thiếu file thì app vẫn dựng được, cargo in cảnh báo, và nút Đăng nhập báo *Bản app này chưa cấu hình đăng nhập Google*. Máy chủ trung tâm phải nhận đúng client đó (`TRUNG_TAM_GOOGLE_CLIENT_IDS`, mặc định cũng lấy từ file này).
- Số bản ghi ở ba chỗ, đổi cùng lúc: `vo_app/package.json`, `vo_app/src-tauri/Cargo.toml`, `vo_app/src-tauri/tauri.conf.json`. Số bản thành mã số gửi máy chủ ở header `X-BaNin-Ban` (0.1.0 → 100, 1.2.3 → 10203) để máy chủ chặn app cũ (`TRUNG_TAM_BAN_TOI_THIEU`).
- `vo_app/` không vào gói ZIP của `dong_goi.py` và không dùng chung `node_modules` với `ui/web`.

## 4. Cấu trúc `vo_app/`

```text
vo_app/
  package.json, vite.config.ts, vitest.config.ts, tsconfig*.json, index.html
  src/
    main.ts        dựng app Vue + Nuxt UI (router một đường trong bộ nhớ — Nuxt UI bản Vue cần vue-router)
    App.vue        cửa sổ vỏ: thẻ Tài khoản, thẻ Giao diện trên máy, thẻ Cài đặt
    dung-vo.ts     trạng thái + thao tác của vỏ (taoVo) — tách khỏi App.vue để test không cần dựng Nuxt UI
    tauri.ts       MỌI lời gọi sang Rust / plugin Tauri (lệnh, cài đặt, hộp chọn thư mục) — test thay cả file này
  tests/dung-vo.test.ts
  src-tauri/
    Cargo.toml, Cargo.lock, build.rs (khai danh sách lệnh của app, gắn client đăng nhập Google), tauri.conf.json (cửa sổ vỏ, CSP, bộ cài NSIS)
    capabilities/vo.json    quyền của cửa sổ vỏ — mục 5
    src/main.rs, src/lib.rs (đăng ký plugin + lệnh), src/giao_dien.rs (kiểm 8501, khởi động, mở cửa sổ, kiểm địa chỉ máy chủ)
    src/dang_nhap.rs (đăng nhập Google + máy chủ trung tâm — mục 5b), src/phien.rs (phiên trong kho bí mật của hệ điều hành)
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
| `dang_nhap(may_chu, thiet_bi_id)` (`dang_nhap.rs`) | Cả lượt đăng nhập (mục 5b) → `{thiet_bi_id, nguoi}`; phiên vào kho bí mật, không trả về giao diện |
| `huy_dang_nhap` | Hủy lượt đang chờ ở trình duyệt |
| `toi(may_chu)` | `GET /api/v1/toi` bằng phiên đã lưu → người + quyền, hoặc `null` (chưa đăng nhập; phiên hết / thiết bị bị thu hồi thì xóa phiên) |
| `dang_xuat(may_chu)` | Báo máy chủ kết thúc phiên (không tới được thì thôi) rồi xóa phiên khỏi kho bí mật |
| `phien_trung_tam` | Chỉ cho cửa sổ giao diện (mục 5c): `{may_chu, phien, ban}` để trang gọi thẳng máy chủ trung tâm, hoặc `null` |

- Lỗi trả về vỏ là **một câu tiếng Việt** cho người dùng; chi tiết kỹ thuật chỉ in ra stderr của app. Câu `loi` của máy chủ trung tâm hiện nguyên văn. Lỗi không phải chuỗi thì vỏ hiện câu chung.
- **Quyền gọi:** `build.rs` khai tường minh danh sách lệnh, nên lệnh nào cũng phải được cấp trong `capabilities/vo.json` (`allow-<tên-lệnh>`) mới gọi được, và capability đó chỉ áp cho cửa sổ `vo`. Cửa sổ `giao-dien` (nội dung từ `http://127.0.0.1:8501`) có capability riêng `capabilities/giao-dien.json` cấp đúng một lệnh `phien_trung_tam` (mục 5c) — không gọi được lệnh nào khác, không đọc được cài đặt. Thêm lệnh mới: thêm vào `build.rs`, `lib.rs` và capability của cửa sổ được gọi.

## 5b. Đăng nhập

Đăng nhập bằng Gmail vào máy chủ trung tâm ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5b: máy chủ chỉ nhận Gmail đã được quản trị thêm). Toàn bộ do phần Rust làm (`src-tauri/src/dang_nhap.rs`):

1. App mở **trình duyệt của máy** tới trang đồng ý của Google — luồng OAuth cho app cài đặt: PKCE (S256) + `state` ngẫu nhiên, phạm vi `openid email profile`, `redirect_uri` là `http://127.0.0.1:<cổng ngẫu nhiên>` do chính app nghe. Người dùng gõ mật khẩu Google trong trình duyệt của họ, app không thấy.
2. Google chuyển trình duyệt về cổng đó kèm mã. App chỉ nhận yêu cầu `GET /` mang đúng `state`; yêu cầu khác (favicon, chương trình khác dò cổng, `state` sai) nhận 404 và app **chờ tiếp**. Chờ tối đa 5 phút; bấm **Hủy** thì dừng. Trang trình duyệt hiện *Đã đăng nhập — quay lại app Bá Nin*.
3. App đổi mã + `code_verifier` lấy **ID token** ở Google, gửi lên `POST /api/v1/dang-nhap/google` kèm tên máy (`COMPUTERNAME`), loại `windows`, mã thiết bị của lần trước (để dùng tiếp thiết bị đó) và header `X-BaNin-Ban`. Máy chủ kiểm lại ID token với Google rồi cấp **phiên**.
4. Phiên lưu vào **Windows Credential Manager** (`src-tauri/src/phien.rs`, crate `keyring`; mục tên `phien <địa chỉ máy chủ>`, dịch vụ `BaNin` — mỗi máy chủ một mục). Phiên không sang cửa sổ vỏ và không ghi ra file; vỏ chỉ nhận người, quyền, mã thiết bị. Riêng cửa sổ giao diện lấy được phiên qua lệnh `phien_trung_tam` (mục 5c).

Mở app lần sau: vỏ gọi `toi` — phiên còn hiệu lực thì hiện người ngay, không phải đăng nhập lại. Quản trị thu hồi thiết bị, khóa người, hay phiên quá hạn (mặc định 30 ngày) → máy chủ trả 401, app xóa phiên và về nút Đăng nhập. App cũ hơn bản tối thiểu → hiện câu của máy chủ (*App đã cũ — cập nhật bản mới rồi mở lại*).

Chỉ một lượt đăng nhập chạy cùng lúc (bấm lần hai khi lượt trước còn chờ thì được nhắc). Đổi địa chỉ máy chủ thì mã thiết bị cũ bị bỏ.

## 5c. Trang giao diện gọi máy chủ trung tâm

Từ 15/11/2026 trang trong **cửa sổ giao diện** gọi thẳng máy chủ trung tâm (trang đầu tiên: Rà soát OCR — [giao-dien.md](giao-dien.md) mục 4 "Nơi làm"). Trang cần địa chỉ máy chủ và phiên đăng nhập, nên app có thêm một lệnh và một capability riêng:

- Lệnh `phien_trung_tam` (`dang_nhap.rs`) trả `{may_chu, phien, ban}` hoặc `null` (chưa đặt máy chủ / chưa đăng nhập). Địa chỉ máy chủ đọc từ file cài đặt của app (`cai_dat.json`, khóa `mayChu`), **không nhận từ trang** — trang không đổi được nơi phiên được gửi tới.
- `capabilities/giao-dien.json`: chỉ cửa sổ `giao-dien`, chỉ khi đang ở `http://127.0.0.1:8501/*` (`remote.urls`, `local: false`), và chỉ đúng lệnh này. Cửa sổ vỏ **không** được cấp lệnh này; cửa sổ giao diện vẫn không gọi được lệnh nào khác, không đọc được cài đặt.
- Phía trang (`ui/web/src/api/trung-tam.ts`): gọi `window.__TAURI_INTERNALS__.invoke('phien_trung_tam')` (không thêm thư viện Tauri vào `ui/web`), giữ phiên **trong bộ nhớ của trang** (không ghi `localStorage`), gắn `Authorization: Bearer …`, `X-BaNin-Ban` và `Idempotency-Key` (lệnh ghi) rồi `fetch` thẳng tới máy chủ. Máy chủ trung tâm cho nguồn gốc `http://127.0.0.1:8501` đọc trả lời (CORS — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 2, `TRUNG_TAM_NGUON_GOC`).
- Hệ quả bảo mật: phiên đăng nhập nay **có** sang trang của máy chủ giao diện trên máy (trước 15/11 chỉ nằm trong phần Rust). Trang đó là mã của chính dự án phục vụ từ `127.0.0.1`; chương trình khác trên máy muốn lấy phiên thì đã đọc được Windows Credential Manager của cùng người dùng. Thu hồi thiết bị ở máy chủ vẫn cắt phiên ngay.
- Mở giao diện bằng trình duyệt thường (không qua app): không có lệnh → trang không hiện phần máy chủ trung tâm.

**Kiểm trong app thật (15/11/2026, bản debug, qua cổng gỡ lỗi của WebView2):** cửa sổ vỏ gọi `phien_trung_tam` → bị từ chối; cửa sổ giao diện ở `http://127.0.0.1:8501/` gọi → nhận đủ `may_chu`, `phien`, `ban`; cùng cửa sổ đó gọi `trang_thai_may`, `kiem_dia_chi_may_chu`, plugin `store` → đều bị từ chối. **Chưa thử** cả chuỗi trong app (đăng nhập → mở trang Rà soát → làm trên máy chủ trung tâm): phải chờ bản dựng giao diện mới về máy chính; phần trang đã thử trên trình duyệt với lệnh của app được giả lập.

## 6. Test

- Rust: `cd vo_app/src-tauri && cargo test` — chuẩn hóa / từ chối địa chỉ máy chủ, nhận diện thư mục Bá Nin; đăng nhập: PKCE đúng vector của RFC 7636, chỉ nhận `GET /` đúng `state`, cả lượt với Google giả (máy chủ HTTP giả trên máy đóng vai trang đổi mã, hàm giả đóng vai trình duyệt — kiểm `code_verifier` gửi đi khớp `code_challenge` đã đưa ra), hủy / quá hạn / người dùng từ chối, gửi ID token lên máy chủ giả, 401 → hết phiên, 426 và mất mạng → đúng câu.
- Vỏ: `cd vo_app && npm run check` (dựng + `vue-tsc` + Vitest) — nạp cài đặt, trạng thái, Khởi động (chưa chọn thư mục, chờ lên, quá 90 giây, lệnh từ chối), Mở giao diện, chọn thư mục, lưu địa chỉ máy chủ; tài khoản: mở app có / không có phiên, đăng nhập (gửi lại mã thiết bị, lưu mã mới), bị từ chối, mất kết nối, đăng xuất.
- CI (`kiem.yml`) **chưa** chạy hai bộ này (máy chạy CI chưa cài Rust); chạy tay trước khi mở PR sửa `vo_app/`.

## 7. Các bước và trạng thái

| Bước | Nội dung | Trạng thái |
|---|---|---|
| A — khung app | Cửa sổ vỏ (trạng thái, Khởi động, Mở giao diện, cài đặt), cửa sổ giao diện, bộ cài NSIS | 14/11/2026 — đã dựng, cài và chạy thử trên máy chính (mở giao diện đang chạy, lưu địa chỉ máy chủ, cửa sổ giao diện bị từ chối mọi lệnh); **chưa bấm thử nút Khởi động** khi giao diện đang tắt |
| B — đăng nhập | Đăng nhập Gmail (OAuth + PKCE qua trình duyệt hệ thống) vào máy chủ trung tâm, phiên lưu trong Windows Credential Manager, hiện người + quyền | 14/11/2026 — test với Google giả và máy chủ giả; người dùng đã đăng nhập bằng Gmail thật trên máy chính vào máy chủ trung tâm chạy trên máy (cổng 8600): app hiện đúng người, máy chủ ghi thiết bị + nhật ký, phiên nằm trong Credential Manager |
| D — trang gọi máy chủ trung tâm | Lệnh `phien_trung_tam` + capability riêng của cửa sổ giao diện; trang Rà soát OCR chọn Nơi làm = Máy chủ trung tâm (mục 5c) | 15/11/2026 — quyền gọi lệnh đã kiểm trong app thật (bản debug); cả chuỗi trong app chưa thử |
| C — tự cập nhật | Cập nhật app từ máy chủ trung tâm (cần có máy chủ thật) | Chưa làm |
