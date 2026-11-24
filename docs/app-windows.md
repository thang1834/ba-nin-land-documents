# App Windows (`vo_app/`)

App cài đặt cho Windows, làm bằng Tauri 2 (Rust + WebView2 có sẵn của Windows). Đây là **giai đoạn 2** của hướng "app + máy chủ trung tâm" người dùng chốt ngày 14/11/2026 ([may-chu-trung-tam.md](may-chu-trung-tam.md)); bản Mac làm sau. Phạm vi người dùng chốt cho giai đoạn này: **vỏ app + đăng nhập** — các trang làm việc vẫn do máy chủ giao diện trên máy (cổng 8501) phục vụ như khi mở bằng trình duyệt; từng trang chuyển sang máy chủ trung tâm ở giai đoạn 3 trở đi. **Từ app 0.7.0 (16/11/2026) app là cửa sổ của bản web** — không còn máy chủ giao diện trên máy (mục 1).

Mục lục

1. [App gồm gì](#1-app-gồm-gì)
2. [Máy dựng cần gì](#2-máy-dựng-cần-gì)
3. [Chạy thử và dựng bộ cài](#3-chạy-thử-và-dựng-bộ-cài)
4. [Cấu trúc `vo_app/`](#4-cấu-trúc-vo_app)
5. [Lệnh của app và quyền gọi](#5-lệnh-của-app-và-quyền-gọi)
5b. [Đăng nhập](#5b-đăng-nhập)
5c. [Bản web trong cửa sổ app](#5c-bản-web-trong-cửa-sổ-app)
5d. [Tự cập nhật](#5d-tự-cập-nhật)
5e. [Cập nhật thư mục Bá Nin](#5e-cập-nhật-thư-mục-bá-nin)
5f. [Quản trị máy chủ trung tâm trong giao diện](#5f-quản-trị-máy-chủ-trung-tâm-trong-giao-diện)
5g. [Bản đồ không cần mạng (app 0.8.0)](#5g-bản-đồ-không-cần-mạng-app-080)
6. [Test](#6-test)
7. [Các bước và trạng thái](#7-các-bước-và-trạng-thái)

---

## 1. App gồm gì

Từ bản **0.7.0** (16/11/2026) app là **cửa sổ của bản web** ([ban-web.md](ban-web.md)): người dùng thấy biểu tượng 8501 ở khay, hỏi "sao đã đóng gói app window mà chạy local là sao", rồi chọn **"Chỉ mở bản web"**. App không còn bật máy chủ giao diện trên máy (8501), không còn **Thư mục Bá Nin** hay gói BaNin, không còn chế độ "Trên máy này" — mọi trang làm trên máy chủ trung tâm như khi mở `https://banin.id.vn/lam-viec/` bằng trình duyệt. Trước đó: 0.5.0 hai cửa sổ (vỏ đăng nhập + giao diện 8501), 0.6.x một cửa sổ chuyển giữa trang của app và giao diện 8501 (người dùng 16/11/2026: "Tôi muốn vào luôn màn chính để đăng nhập, ok thì chuyển trang để nâng cao ux").

App chỉ có **một cửa sổ** (nhãn `vo`, mở to ngay từ đầu), hai loại trang:

- **Trang của app** (nội dung gói sẵn trong app — `vo_app/src`, Vue 3 + Nuxt UI cùng bản với `ui/web`; `src-tauri/src/vao.rs`, `src/dung-vo.ts`; địa chỉ `http://tauri.localhost/`). Một màn mỗi lúc:
  - **Đăng nhập**: nút **Đăng nhập bằng Gmail** (mở trình duyệt của máy, trong lúc chờ có nút **Hủy**) — mục 5b. Đăng nhập ở đây chứ không trên bản web vì Google chặn đăng nhập OAuth trong webview nhúng. Gmail chưa được quản trị thêm (hay đã bị khóa): hiện nguyên câu của máy chủ (*Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.*, 403 `chua_duoc_cap`). Máy đang trỏ máy chủ khác địa chỉ gắn sẵn thì có dòng **Máy chủ: …** kèm nút **Về máy chủ mặc định** (chống kẹt khi địa chỉ đã đổi bị sai).
  - **Lỗi** (không mở được bản web, địa chỉ máy chủ sai…: câu lỗi + **Thử lại** / **Đăng xuất**), **cập nhật** (tiến độ, lỗi + **Thử lại** / **Vào bản web** — mục 5d).
  - Dòng nhỏ **App bản <số>** cuối trang.
- **Bản web** của máy chủ trung tâm (`<máy chủ>/lam-viec/` — `https://app.banin.id.vn/lam-viec/`, máy chủ chuyển 307 sang `https://banin.id.vn/lam-viec/`; quyền lệnh theo `capabilities/giao-dien.json`, chỉ khi cửa sổ đang ở trang đó — mục 5c). Bản web nhận ra đang chạy trong app (có lệnh Tauri — `ui/web/src/api/web.ts` `trongAppWeb`) và khi đó: dùng **phiên của app** (lệnh `phien_trung_tam`) thay nút Google, không ghi `localStorage`; hết phiên giữa chừng thì màn đăng nhập của bản web chỉ có nút **Đăng nhập bằng Gmail** xin trang của app đăng nhập; Đăng xuất (thanh bên hay trang Cài đặt) xin trang của app; có thêm trang **Cài đặt** với khối **App Bá Nin** (`ui/web/src/components/cai_dat/KhoiApp.vue`: tài khoản + **Đăng xuất**, **App bản …** + **Kiểm tra bản mới**, dải **Có bản mới** + **Cập nhật**; không có khối Thư mục Bá Nin, không có khối Nơi làm).
- **Luồng.** Mở app: còn phiên (hỏi máy chủ "tôi là ai") thì chỉ thấy dấu chờ rồi **chính cửa sổ đó chuyển trang** sang bản web (`vao_giao_dien` → `navigate` tới `<máy chủ>/lam-viec/`); hết phiên thì màn Đăng nhập, đăng nhập xong chuyển trang như trên — không mở cửa sổ nào khác.
  - Đóng cửa sổ là **thoát app**; mở lại app = vào lại (còn phiên thì vào thẳng). Mở app lần nữa khi app đang chạy (plugin `single-instance`) thì không chạy bản thứ hai mà đưa cửa sổ đang có lên trước.
  - Việc bản web không tự làm được — đăng nhập lại, đăng xuất, cập nhật app, đổi địa chỉ máy chủ — trang xin bằng lệnh `ve_vo`: cửa sổ **chuyển về trang của app** kèm `?viec=…&du_lieu=…` (địa chỉ trang của app ghi lúc chính trang đó gọi `vao_giao_dien` — `vao.rs` `GocVo`, chỉ nhận `tauri://localhost`, `http(s)://tauri.localhost` hay Vite dev `127.0.0.1:1420`. App 0.6.0 ghi lúc app khởi động, khi WebView2 chưa nạp trang nên được `about:blank`: mọi việc `ve_vo` ra màn trắng, Đăng xuất không xóa phiên — sửa ở 0.6.1), trang đó làm việc rồi lại chuyển sang bản web (đăng xuất thì dừng ở màn Đăng nhập). Việc lạ không được làm (Rust `VIEC_VO`, TS `docYeuCau`).
- **Lên 0.7.0 từ 0.6.x** (bấm Cập nhật ở trang Cài đặt của giao diện 8501): app mở lại, còn phiên thì vào thẳng bản web — giữ đăng nhập (cùng máy chủ, phiên trong Windows Credential Manager) và mã thiết bị. Thư mục Bá Nin cũ trên máy **để yên** (không xóa gì; khóa `thuMuc` trong `cai_dat.json` cũng để nguyên). Giao diện 8501 cũ vẫn có thể tự chạy ở khay khi bật Windows (shortcut *Khởi động cùng Windows* của `chay_giao_dien.bat`) — app 0.7.0 không đụng tới; muốn tắt hẳn: chuột phải biểu tượng Bá Nin ở khay → bỏ tích *Khởi động cùng Windows* → *Thoát*.
- **Máy chủ trung tâm gắn sẵn trong app** (`MAY_CHU_MAC_DINH` ở `src/dung-vo.ts` = `https://app.banin.id.vn` — tên miền riêng từ 16/11/2026; trước đó `https://129-221-140-229.sslip.io`, cùng máy chủ, vẫn chạy. Máy đang lưu địa chỉ cũ đó (`MAY_CHU_CU`) tự chuyển sang địa chỉ mới lúc mở app, **không phải đăng nhập lại**: phần Rust thấy chưa có phiên của địa chỉ mới thì chép phiên đã lưu dưới địa chỉ cũ sang (`src-tauri/src/phien.rs` `BI_DANH`; xóa phiên thì xóa cả hai); mã thiết bị giữ nguyên. Máy tự đặt địa chỉ khác thì giữ. người dùng chốt 15/11/2026: "Địa chỉ máy chủ trung tâm luôn là https://129-221-140-229.sslip.io rồi, hoặc không thì tôi sẽ config ở giao diện admin. Khi chạy app chỉ cần đăng nhập, nếu là user được allow thì cho phép đăng nhập."): máy chưa có cài đặt dùng địa chỉ này (và ghi vào `cai_dat.json` để các lệnh của phần Rust cũng thấy). Chỉ nhận `https://…`; `http://` chỉ nhận với `127.0.0.1` / `localhost` (thử trên máy) — phiên đăng nhập không đi qua đường không mã hóa ra ngoài máy. Địa chỉ lưu lại chỉ còn phần gốc (bỏ đường dẫn, tham số). App 0.7.0 không còn ô đổi địa chỉ (mục Địa chỉ máy chủ của trang Quản trị chỉ có ở giao diện 8501 — bản web không có); đổi địa chỉ cho mọi máy thì phát bản app mới có hằng số mới.

Cài đặt (địa chỉ máy chủ, mã thiết bị máy chủ đã cấp) lưu ở `cai_dat.json` trong thư mục dữ liệu của app (`%APPDATA%\vn.banin.desktop\`), không chứa bí mật. Phiên đăng nhập **không** nằm ở đây (mục 5b).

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
npm run tauri dev      # chạy thử: trang của app nạp từ Vite (127.0.0.1:1420), sửa src/ là thấy ngay
npm run tauri build    # bộ cài để thử: src-tauri/target/release/bundle/nsis/BaNin_<bản>_x64-setup.exe (bản phát cho người dùng dựng bằng phat_hanh_app.py — mục 5d)
```

- Bộ cài NSIS cài cho **người dùng hiện tại** (không hỏi quyền quản trị). Bộ cài chưa ký số: Windows SmartScreen cảnh báo lần đầu (*More info → Run anyway*).
- Đồ dựng Rust nằm ở `vo_app/src-tauri/target/` (vài GB, không vào git). Lần dựng đầu mất vài phút, các lần sau nhanh.
- **Client đăng nhập Google** gắn vào app lúc dựng: `build.rs` đọc client loại Desktop ở `.secrets/google_client.json` của dự án (dựng từ worktree thì lấy của thư mục dự án chính; chỉ file khác bằng biến `BANIN_GOOGLE_CLIENT_JSON`). Thiếu file thì app vẫn dựng được, cargo in cảnh báo, và nút Đăng nhập báo *Bản app này chưa cấu hình đăng nhập Google*. Máy chủ trung tâm phải nhận đúng client đó (`TRUNG_TAM_GOOGLE_CLIENT_IDS`, mặc định cũng lấy từ file này).
- Số bản ghi ở **một chỗ**: `version` trong `vo_app/src-tauri/Cargo.toml` (`tauri.conf.json` không ghi bản riêng nên bộ cài lấy đúng số này; `version` của `package.json` không dùng tới). Số bản thành mã số gửi máy chủ ở header `X-BaNin-Ban` (0.1.0 → 100, 1.2.3 → 10203) để máy chủ chặn app cũ (`TRUNG_TAM_BAN_TOI_THIEU`).
- `vo_app/` không vào gói ZIP của `dong_goi.py` và không dùng chung `node_modules` với `ui/web`.

## 4. Cấu trúc `vo_app/`

```text
vo_app/
  package.json, vite.config.ts, vitest.config.ts, tsconfig*.json, index.html
  src/
    main.ts        dựng app Vue + Nuxt UI (router một đường trong bộ nhớ — Nuxt UI bản Vue cần vue-router)
    App.vue        trang của app: màn Đăng nhập / lỗi / cập nhật (mục 1); đọc ?viec=…
    dung-vo.ts     trạng thái + thao tác của trang app (taoVo) — tách khỏi App.vue để test không cần dựng Nuxt UI
    tauri.ts       MỌI lời gọi sang Rust / plugin Tauri (lệnh, cài đặt) — test thay cả file này
  tests/dung-vo.test.ts, tests/tauri-yeu-cau.test.ts
  src-tauri/
    Cargo.toml, Cargo.lock, build.rs (khai danh sách lệnh của app, gắn client đăng nhập Google), tauri.conf.json (cửa sổ, CSP, bộ cài NSIS, khóa công khai kiểm bản cập nhật)
    tauri.phat-hanh.conf.json   chỉ dùng khi phát hành: bật tạo file chữ ký cạnh bộ cài — mục 5d
    capabilities/vo.json    quyền của trang app — mục 5
    capabilities/giao-dien.json   quyền của cửa sổ vo khi đang ở bản web của máy chủ trung tâm — mục 5c
    src/main.rs, src/lib.rs (đăng ký plugin + lệnh), src/giao_dien.rs (kiểm địa chỉ máy chủ, địa chỉ bản web `<máy chủ>/lam-viec/`)
    src/dang_nhap.rs (đăng nhập Google + máy chủ trung tâm — mục 5b), src/phien.rs (phiên trong kho bí mật của hệ điều hành)
    src/cap_nhat.rs (hỏi bản mới ở máy chủ trung tâm, tải, kiểm chữ ký, cài — mục 5d)
    src/vao.rs (một cửa sổ: chuyển trang sang bản web / về trang của app; lệnh cho bản web thong_tin_app / kiem_ban_moi / ve_vo — mục 1, 5c)
    src/may.rs (lệnh cho bản web ten_may / chon_thu_muc — 18/11/2026, mục 5c)
    src/ngoai_tuyen.rs (lệnh cho bản web bao_ban_do_ngoai_tuyen — bản đồ không cần mạng, app 0.8.0, mục 5g)
    icons/                  biểu tượng app (chữ T trắng trên nền đen, cùng hình ui/web/public/favicon.svg — 19/11/2026, từ app 0.8.1), bieu_tuong_goc.png là ảnh gốc
```

App 0.7.0 bỏ `src/goi_ma.rs` (cập nhật Thư mục Bá Nin — mục 5e), các lệnh khởi động / tắt / kiểm máy chủ giao diện 8501 và plugin hộp chọn thư mục (`tauri-plugin-dialog`). App 0.7.1 (phát 19/11/2026) dùng lại `tauri-plugin-dialog` — chỉ phía Rust, cho lệnh `chon_thu_muc` (mục 5c).

Biểu tượng của vỏ đóng gói sẵn (danh sách `BIEU_TUONG` trong `vite.config.ts`); CSP của app chỉ cho nội dung của chính app và kênh gọi lệnh, không kết nối ra ngoài.

## 5. Lệnh của app và quyền gọi

| Lệnh (Rust) | Làm gì |
|---|---|
| `kiem_dia_chi_may_chu(dia_chi)` (`giao_dien.rs`) | Chuẩn hóa địa chỉ máy chủ trung tâm (`chuan_dia_chi`) hoặc trả câu lỗi |
| `vao_giao_dien(trang?)` (`vao.rs`) | Ghi địa chỉ trang của app (GocVo) rồi chuyển cửa sổ sang bản web `<máy chủ đang cài đặt>/lam-viec/`; `trang` = `ban_do` (chỉ trang này) → thẳng `/lam-viec/ban_do` — mất mạng lúc mở app, mục 5g |
| `ve_vo(viec, du_lieu)` | Cho bản web: chuyển cửa sổ về trang của app kèm `?viec=…` (`dang_nhap` / `dang_xuat` / `cap_nhat` / `doi_may_chu`) |
| `thong_tin_app` | Cho bản web: `{ban, may_chu}` |
| `kiem_ban_moi` | Cho bản web: `{app: {ban_moi, ghi_chu}}` — mục 5d |
| `ten_may` (`may.rs`) | Cho bản web: tên máy này (`COMPUTERNAME`, không có thì `HOSTNAME`; `''` khi không đọc được) — mục 5c |
| `chon_thu_muc` (`may.rs`) | Cho bản web: hộp chọn thư mục của Windows (gắn vào cửa sổ app) → đường dẫn đầy đủ, `null` khi bấm Hủy — mục 5c |
| `bao_ban_do_ngoai_tuyen(luc)` (`ngoai_tuyen.rs`) | Cho bản web: đã tải sẵn bản đồ xong lúc `luc` (ISO) → ghi `banDoNgoaiTuyen` vào `cai_dat.json` — mục 5g |
| `dang_nhap(may_chu, thiet_bi_id)` (`dang_nhap.rs`) | Cả lượt đăng nhập (mục 5b) → `{thiet_bi_id, nguoi}`; phiên vào kho bí mật, không trả về trang của app |
| `huy_dang_nhap` | Hủy lượt đang chờ ở trình duyệt |
| `toi(may_chu)` | `GET /api/v1/toi` bằng phiên đã lưu → người + quyền, hoặc `null` (chưa đăng nhập; phiên hết / thiết bị bị thu hồi thì xóa phiên) |
| `dang_xuat(may_chu)` | Báo máy chủ kết thúc phiên (không tới được thì thôi) rồi xóa phiên khỏi kho bí mật |
| `phien_trung_tam` | Chỉ cho bản web (mục 5c): `{may_chu, phien, ban}` để bản web dùng phiên của app, hoặc `null` |
| `kiem_cap_nhat(may_chu)` (`cap_nhat.rs`) | Hỏi máy chủ trung tâm có bản app mới hơn không → `{ban_moi, ghi_chu}` (`ban_moi` = `null` khi không có) — mục 5d |
| `cai_cap_nhat(may_chu)` | Tải bộ cài của bản mới, kiểm chữ ký, chạy bộ cài; app thoát rồi tự mở lại nên lệnh chỉ trả về khi lỗi |

- Lỗi trả về trang là **một câu tiếng Việt** cho người dùng; chi tiết kỹ thuật chỉ in ra stderr của app. Câu `loi` của máy chủ trung tâm hiện nguyên văn. Lỗi không phải chuỗi thì trang hiện câu chung.
- **Quyền gọi:** `build.rs` khai tường minh danh sách lệnh, nên lệnh nào cũng phải được cấp trong một capability (`allow-<tên-lệnh>`) mới gọi được. `capabilities/vo.json` áp cho **trang của app** (nội dung gói trong app): mọi lệnh trên trừ bảy lệnh của bản web, cùng `core:default` và `store:default` (đọc / ghi `cai_dat.json`) — không có hộp chọn thư mục, không mở địa chỉ nào. `capabilities/giao-dien.json` áp cho **bản web** (nguồn gốc từ xa, mục 5c): đúng bảy lệnh `phien_trung_tam`, `thong_tin_app`, `kiem_ban_moi`, `ve_vo`, `ten_may`, `chon_thu_muc`, `bao_ban_do_ngoai_tuyen` (không lệnh JS nào của plugin dialog). Thêm lệnh mới: thêm vào `build.rs`, `lib.rs` và capability của trang được gọi.

## 5b. Đăng nhập

Đăng nhập bằng Gmail vào máy chủ trung tâm ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5b: máy chủ chỉ nhận Gmail đã được quản trị thêm). Toàn bộ do phần Rust làm (`src-tauri/src/dang_nhap.rs`):

1. App mở **trình duyệt của máy** tới trang đồng ý của Google — luồng OAuth cho app cài đặt: PKCE (S256) + `state` ngẫu nhiên, phạm vi `openid email profile`, `redirect_uri` là `http://127.0.0.1:<cổng ngẫu nhiên>` do chính app nghe. Người dùng gõ mật khẩu Google trong trình duyệt của họ, app không thấy.
2. Google chuyển trình duyệt về cổng đó kèm mã. App chỉ nhận yêu cầu `GET /` mang đúng `state`; yêu cầu khác (favicon, chương trình khác dò cổng, `state` sai) nhận 404 và app **chờ tiếp**. Chờ tối đa 5 phút; bấm **Hủy** thì dừng. Trang trình duyệt hiện *Đã đăng nhập — quay lại app Bá Nin*.
3. App đổi mã + `code_verifier` lấy **ID token** ở Google, gửi lên `POST /api/v1/dang-nhap/google` kèm tên máy (`COMPUTERNAME`), loại `windows`, mã thiết bị của lần trước (để dùng tiếp thiết bị đó) và header `X-BaNin-Ban`. Máy chủ kiểm lại ID token với Google rồi cấp **phiên**.
4. Phiên lưu vào **Windows Credential Manager** (`src-tauri/src/phien.rs`, crate `keyring`; mục tên `phien <địa chỉ máy chủ>`, dịch vụ `BaNin` — mỗi máy chủ một mục). Phiên không sang cửa sổ vỏ và không ghi ra file; vỏ chỉ nhận người, quyền, mã thiết bị. Riêng cửa sổ giao diện lấy được phiên qua lệnh `phien_trung_tam` (mục 5c).

Mở app lần sau: vỏ gọi `toi` — phiên còn hiệu lực thì hiện người ngay, không phải đăng nhập lại. Quản trị thu hồi thiết bị, khóa người, hay phiên quá hạn (mặc định 30 ngày) → máy chủ trả 401, app xóa phiên và về nút Đăng nhập. App cũ hơn bản tối thiểu → hiện câu của máy chủ (*App đã cũ — cập nhật bản mới rồi mở lại*).

Chỉ một lượt đăng nhập chạy cùng lúc (bấm lần hai khi lượt trước còn chờ thì được nhắc). Đổi địa chỉ máy chủ thì mã thiết bị cũ bị bỏ.

## 5c. Bản web trong cửa sổ app

Từ app 0.7.0 cửa sổ app là cửa sổ của **bản web** ([ban-web.md](ban-web.md), [giao-dien.md](giao-dien.md) mục 2.10). Bản web cần phiên của app và vài việc chỉ app làm được, nên có bảy lệnh (bốn lệnh của 0.7.0 + hai lệnh từ 18/11/2026 + `bao_ban_do_ngoai_tuyen` từ 0.8.0) và một capability cho **nguồn gốc từ xa**:

- `capabilities/giao-dien.json`: cửa sổ `vo`, `local: false`, `remote.urls` = `https://banin.id.vn/lam-viec/*`, `https://app.banin.id.vn/lam-viec/*`, `https://129-221-140-229.sslip.io/lam-viec/*` (tên của bản web, và hai tên của app — cùng máy chủ; khi chưa đặt `TRUNG_TAM_WEB_GOC` bản web nằm ở đó). **Chỉ bảy lệnh:**
  - `phien_trung_tam` (`dang_nhap.rs`) → `{may_chu, phien, ban}` hoặc `null`. Địa chỉ máy chủ đọc từ `cai_dat.json` của app, **không nhận từ trang**. Bản web gửi phiên này tới **chính nguồn gốc của trang** (`location.origin` — cùng máy chủ, không cần CORS) kèm `Authorization: Bearer …` và `X-BaNin-Ban`;
  - `thong_tin_app` → `{ban, may_chu}`;
  - `kiem_ban_moi` → `{app: {ban_moi, ghi_chu}}`;
  - `ve_vo(viec, du_lieu)` → chuyển cửa sổ về trang của app làm `dang_nhap` / `dang_xuat` / `cap_nhat` / `doi_may_chu` (việc khác bị từ chối);
  - `ten_may` (`may.rs`, 18/11/2026) → tên máy này. OCR gọi 9router chỉ quản trị viên xếp và chạy ở **máy thợ của chính họ** ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5n): trang Chạy bước OCR / Đổi tên theo mã GCN gửi tên này kèm việc để máy chủ nhắm máy thợ cùng tên máy (máy thợ báo tên DNS + `COMPUTERNAME` khi hỏi việc);
  - `chon_thu_muc` (`may.rs`, 18/11/2026) → hộp chọn thư mục của Windows, trả đường dẫn đầy đủ (`null` khi Hủy) — nút *Chọn thư mục* cạnh ô *Thư mục chứa PDF* của trang Đổi tên theo mã GCN trên bản web (chỉ quản trị viên). Lệnh của app gọi API Rust của `tauri-plugin-dialog`; trang **không** được cấp lệnh JS nào của plugin.
  - `bao_ban_do_ngoai_tuyen(luc)` (`ngoai_tuyen.rs`, app 0.8.0) → bản web báo đã tải sẵn bản đồ xong (mục 5g). Mốc chỉ nhận chuỗi ISO ≤ 40 ký tự; app trước 0.8.0 từ chối, trang bỏ qua (`ui/web/src/api/app-ba-nin.ts` `baoBanDoNgoaiTuyen`).
  - App 0.7.0 đang cài **chưa có** hai lệnh sau: trang gọi qua `ui/web/src/api/app-ba-nin.ts` `tenMay()` / `chonThuMuc()` — bị từ chối hay ngoài app thì trả `''` (không ném lỗi): việc nhắm máy thợ nào của quản trị viên cũng được, ô thư mục chỉ gõ tay. Hai lệnh có từ app 0.7.1 (phát 19/11/2026) — máy đang ở 0.7.0 bấm Cập nhật ở trang Cài đặt.
- **Không cấp** cho bản web: đọc / ghi cài đặt (`store`), mở trình duyệt hay địa chỉ nào, đăng nhập / đăng xuất / cài bản mới trực tiếp, hay lệnh hệ thống nào khác. Bỏ `http://127.0.0.1:8501/*` (giao diện trên máy của app 0.6.x).
- **Kênh gọi lệnh dưới CSP của bản web.** CSP `/lam-viec/` (`trung_tam/bao_mat.py` `CSP_WEB`) chỉ cho `connect-src 'self'`, nên lần gọi lệnh đầu Tauri thử `http://ipc.localhost` bị chặn (console có một dòng CSP) rồi tự chuyển sang kênh `postMessage` — lệnh vẫn chạy. Không nới CSP của máy chủ.
- **Hệ quả bảo mật:** phiên của app (thiết bị loại `windows`, hạn 30 ngày) **có** sang bản web — trang của chính máy chủ trung tâm, nạp qua https, CSP chặt (chỉ script của chính trang + thư viện Google). Trang chỉ giữ phiên trong bộ nhớ (không `sessionStorage` / `localStorage`). Trang lạ (tên miền khác, kể cả trang bản web mở tới) không gọi được lệnh nào. Thu hồi thiết bị ở máy chủ vẫn cắt phiên ngay.
- Phía trang: `ui/web/src/api/trung-tam.ts` (`hoiApp`), `web.ts` (`trongAppWeb`), `components/chung/AppShell.vue` (khởi động bản web trong app), `DangNhapWeb.vue` (nút xin app đăng nhập — không nạp Google Identity Services), `TaiKhoanWeb.vue` (Đăng xuất = `ve_vo('dang_xuat')`), `api/noi-lam.ts` (trang Cài đặt), `components/cai_dat/KhoiApp.vue`.

**Kiểm trong app thật (16/11/2026, bản debug dựng như bản phát hành — trang của app ở `tauri.localhost` — identifier riêng, máy chủ giả trên máy phục vụ bản web dựng từ nhánh dưới `/lam-viec/` với đúng `CSP_WEB`, qua cổng gỡ lỗi của WebView2):** còn phiên → mở thẳng bản web; bản web gọi `phien_trung_tam` được (qua `postMessage`), mọi lời gọi máy chủ mang phiên của app + `X-BaNin-Ban: 700`, không ghi `localStorage`; gọi `dang_xuat` từ bản web → Tauri từ chối; thanh bên có Cài đặt + Quản trị; trang Cài đặt có khối Tài khoản + App Bá Nin (bản 0.7.0), không có Thư mục / Nơi làm; bấm **Đăng xuất** → cửa sổ về `tauri.localhost`, màn Đăng nhập, máy chủ nhận `POST /api/v1/dang-xuat`, phiên mất khỏi Windows Credential Manager; tắt mở lại app → màn Đăng nhập; phiên hết giữa chừng (F5 với phiên sai) → màn đăng nhập của bản web chỉ có nút **Đăng nhập bằng Gmail** (không nút Google) → bấm → về màn Đăng nhập của app. **Chưa thử:** với máy chủ Oracle thật và Gmail thật (`banin.id.vn`), lượt cập nhật 0.6.x → 0.7.0 trên máy người dùng.

## 5d. Tự cập nhật

Từ bản 0.2.0 (15/11/2026) app tự lấy bản mới từ **máy chủ trung tâm của app** (gắn sẵn, quản trị viên đổi được ở thẻ Cài đặt — mục 1) — quản trị không phải vào từng máy (người dùng hỏi 15/11/2026: "có thể để user ấn cập nhật phiên bản mới mà không cần kết nối với máy của họ chứ?").

**Phía người dùng.** Từ app 0.5.0 phần này ở trang **Cài đặt** của giao diện, khối **App Bá Nin** (trước đó ở cửa sổ vỏ); từ 0.7.0 là trang **Cài đặt** của bản web (chỉ có khi bản web chạy trong app). Mở trang thì khối hỏi máy chủ (lệnh `kiem_ban_moi`); có bản mới hơn thì hiện dải **Có bản mới: app <số>** (app 0.6.x: và / hoặc *trang và bước xử lý* — mục 5e) kèm ghi chú và nút **Cập nhật**. Bấm: cửa sổ chuyển về trang của app, trang đó hiện tiến độ (0.5.0: cửa sổ giao diện đóng, cửa sổ Bá Nin hiện tiến độ); app tải bộ cài, kiểm chữ ký, đóng lại; bộ cài chạy với một cửa sổ tiến độ nhỏ, không hỏi gì; xong thì app tự mở lại ở bản mới và (còn phiên) vào thẳng bản web (0.6.x: giao diện 8501). Nút **Kiểm tra bản mới** cạnh dòng **App bản <số>** hỏi lại (không có bản mới thì hiện *đang dùng bản mới nhất*). Mất mạng lúc mở trang thì im lặng; tự bấm mới hiện câu lỗi (*Không hỏi được máy chủ về bản mới…*); cài lỗi hiện ở trang của app (*Không tải hoặc không cài được bản mới…*) kèm **Thử lại** / **Vào bản web**.

**Cách chạy.**

- `src-tauri/src/cap_nhat.rs` dùng `tauri-plugin-updater`. Lệnh `kiem_cap_nhat(may_chu)` hỏi `GET <máy chủ>/api/v1/ban-app/windows-x86_64?ban=<bản đang chạy>` (hạn 20 giây); `cai_cap_nhat(may_chu)` hỏi lại rồi tải + cài (hạn 10 phút cho cả lượt tải). Địa chỉ hỏi dựng từ địa chỉ máy chủ lúc gọi, không ghi cứng trong app. Máy chủ `http://127.0.0.1` (thử trên máy) thì không hỏi — bản cập nhật chỉ đi qua https.
- Máy chủ trung tâm (`trung_tam/routers/ban_app.py` — [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5k) trả 204 khi không có bản nào mới hơn, có thì trả số bản, ghi chú, địa chỉ bộ cài và chữ ký. Hai tuyến này **không cần đăng nhập** và không bị chặn bản cũ: app đã hết phiên hay cũ hơn `TRUNG_TAM_BAN_TOI_THIEU` vẫn cập nhật được.
- **Chữ ký.** Bộ cài được ký lúc phát hành bằng khóa riêng `.secrets/cap_nhat_app.key` (tạo 15/11/2026 bằng `npx tauri signer generate`, không đặt mật khẩu, không vào git); khóa công khai nằm trong app (`tauri.conf.json` → `plugins.updater.pubkey`). App chỉ cài bộ cài đúng chữ ký — máy chủ bị chiếm cũng không đẩy được bản lạ vào máy người dùng. Chữ ký mang cả số bản và app bắt buộc số đó khớp số máy chủ báo (`requireSignedVersion`): không ghép được số bản mới với bộ cài cũ để ép app lùi về bản trước. **Mất khóa riêng là không phát hành được bản cập nhật nào nữa** cho các máy đã cài (phải tạo khóa mới, dựng lại, cài tay từng máy một lần) → sao lưu file này cùng các bí mật khác.
- Cài trên Windows: bộ cài NSIS chạy ở chế độ `passive` (`plugins.updater.windows.installMode`), cài cho người dùng hiện tại nên không hỏi quyền quản trị.

**Phát hành một bản** (máy quản trị đã cài Rust — mục 2):

1. Tăng `version` ở `vo_app/src-tauri/Cargo.toml` (app chỉ cập nhật khi bản trên máy chủ **lớn hơn** bản đang cài), commit.
2. Chạy script phát hành:

   ```text
   python trung_tam/trien_khai/phat_hanh_app.py <người>@<máy> --khoa <khóa SSH> [--ghi-chu "<một hai câu>"] [--khoa-ky <file>] [--khong-dung]
   ```

   Script dựng bộ cài (`npm run tauri build` kèm `src-tauri/tauri.phat-hanh.conf.json` — bật tạo file chữ ký), ký, chép bộ cài + `ban.json` vào `/var/lib/banin/ban_app/windows-x86_64/` của máy chủ (bỏ bộ cài cũ), rồi hỏi lại máy chủ xem đã phát đúng bản. `--ghi-chu` hiện cho người dùng cạnh nút Cập nhật; `--khong-dung` dùng lại bộ cài đã dựng của đúng bản đó (khi chỉ bước chép lỗi); `--khoa-ky` khi khóa ký nằm chỗ khác. Bản Rust cùng tham số: `banin phat-hanh-app …` (24/11/2026, mặc định tắt; bật cho chính script bằng `BANIN_LENH_RUST=phat-hanh-app` + `BANIN_LENH_RUST_TEP=<banin.exe>` — [rust/README.md](../rust/README.md) mục *Đưa bản lên, phát hành app*).
3. Máy đang mở app thấy bản mới khi mở lại app hoặc bấm **Kiểm tra bản mới**.

Bộ cài cho máy **chưa cài** app nằm ở `vo_app/src-tauri/target/release/bundle/nsis/BaNin_<bản>_x64-setup.exe` sau bước 2 (chính file các máy khác tự tải). Gửi cho người dùng thì dùng **link cố định** `https://app.banin.id.vn/api/v1/ban-app/windows-x86_64/bo-cai` (link cũ qua sslip.io vẫn chạy) (`GET /api/v1/ban-app/<nền>/bo-cai`, không cần đăng nhập): luôn chuyển tới bộ cài đang phát, không phải đổi link mỗi lần phát bản. Hoặc gửi địa chỉ trang đầu của máy chủ (`https://app.banin.id.vn`): trang có nút *Tải app Windows* trỏ tới đúng link này ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5k). Máy đang cài bản 0.1.0 (chưa có phần này) phải cài tay bản 0.2.0 trở lên **một lần**.

**Phạm vi.** Mục này là phần **app** (cửa sổ Bá Nin, đăng nhập, lệnh của app). Từ 0.7.0 các trang làm việc là bản web trên máy chủ (đưa lên bằng `dua_len.py`), không cần cập nhật trên máy. App 0.6.x: các trang và bước xử lý nằm ở **Thư mục Bá Nin** trên từng máy; cùng một lần bấm Cập nhật thay luôn phần đó, làm **trước** khi cài app — mục 5e.

**Đã thử (15/11/2026, máy chủ Oracle thật):** bản 0.1.0 (bản dựng thử có phần tự cập nhật) chạy trên máy chính, nhập địa chỉ máy chủ Oracle → hiện dải *Có bản mới 0.2.0* kèm ghi chú; bấm Cập nhật → app đóng, bộ cài tự chạy, app tự mở lại ở *Bản 0.2.0*; bấm Kiểm tra bản mới → *đang dùng bản mới nhất*. App chạy từ phiên Claude nên bộ cài ghi vào vùng riêng của app Claude trên máy đó; **chưa thử** trên máy của người dùng khác, chưa thử mất mạng giữa lúc tải trong app thật

**Vòng 0.3.0 → 0.4.0 (16/11/2026, app người dùng tự cài trên máy chính, không chạy từ phiên Claude):** máy chủ Oracle phát 0.4.0; app 0.3.0 hỏi `?ban=0.3.0` → nhận bản 0.4.0, tải bộ cài, và **4 giây sau** app đã mở lại hỏi `?ban=0.4.0` → `204` (nhật ký máy chủ). Người dùng báo cập nhật xong; các lần mở sau app chỉ hỏi `?ban=0.4.0`.

## 5e. Cập nhật thư mục Bá Nin

> **Chỉ app 0.3.0 – 0.6.x.** App 0.7.0 không còn Thư mục Bá Nin (mục 1) và không còn `goi_ma.rs`. Máy chủ vẫn phát gói (`phat_hanh_goi.py`) cho máy còn app 0.6.x hay cài tay gói `BaNin_…`; mục dưới giữ để tra.

Các trang làm việc và các bước xử lý không nằm trong app mà ở **Thư mục Bá Nin** trên máy (`scripts/`, `ui/` gồm cả `ui/web/dist`, `python/`… của gói `BaNin_…` — [dong-goi.md](dong-goi.md)). Từ bản app 0.3.0 (15/11/2026) cùng nút **Cập nhật** thay luôn phần đó: người dùng chọn 15/11/2026 "Cả vỏ lẫn thư mục" khi được hỏi bấm Cập nhật thì cập nhật những gì.

**Phía người dùng.**

- Dải đầu cửa sổ ghi **Có bản mới: app <số>**, **Có bản mới: trang và bước xử lý (<commit> <ngày>)**, hoặc cả hai.
- Giao diện trên máy đang chạy thì dải ghi thêm *Cập nhật sẽ tắt giao diện trên máy (cả việc đang chạy) rồi bật lại.*
- Bấm **Cập nhật**, dải hiện từng bước:
  - *Đang tải bản mới <x> MB / <y> MB…*;
  - *Đang tắt giao diện trên máy…*;
  - *Đang chép bản mới vào thư mục Bá Nin…*;
  - *Đang bật lại giao diện…*.
- Có cả bản app mới thì app cài tiếp (tự đóng rồi mở lại, mục 5d). Không có thì xong ngay, dải biến mất.
- Thẻ Cài đặt có dòng **Thư mục Bá Nin: <commit> <ngày> — <trạng thái>**. Trạng thái là một trong:
  - *mới nhất*;
  - *có bản mới*;
  - *chưa có bản phát hành*;
  - *đăng nhập để kiểm bản mới*;
  - *thư mục mã nguồn* (cập nhật bằng `git pull`).

**Cách chạy** (`src-tauri/src/goi_ma.rs`, máy chủ: [may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5l).

- **Gói mã.** Quản trị tách gói của `dong_goi.py` làm hai tệp ZIP:
  - phần mã: mọi thứ trừ `python/`, khoảng 12 MB nén (gói BaNin cb4118f, 15/11/2026);
  - `python/`: khoảng 245 MB nén, kèm file dấu `python/DAU_GOI.txt` = dấu của bộ Python + thư viện.

  - gói có nhị phân Rust (`bin/`, từ 24/11/2026 — [dong-goi.md](dong-goi.md) mục 7e): tệp thứ ba `rust_<dấu>.zip` = `bin/*.exe` + `bin/SHA256.txt`, dấu = sha256 của bản kê; ký và có sha256 như hai tệp kia. Phần mã không còn chứa `bin/`. App 0.6.x không đọc phần này (không tải, không chép đè `.exe` đang chạy); hàm thay `bin/` an toàn cho nơi nhận sau này là `tho::thay_bin` (rust/crates/tho — đổi tên bản cũ sang `_cap_nhat/cu` rồi đặt bản mới). **Chưa nối vào app / máy thợ — việc sau**: app 0.7.0 đã bỏ `goi_ma.rs`, khóa máy thợ chỉ gọi được tuyến của thợ (`xac_thuc.tuyen_cua_tho`) nên không lấy được `/api/v1/goi-ma`; mở tuyến cho khóa thợ là đổi quyền máy chủ, cần người dùng chốt riêng.

  App chỉ tải `python/` khi dấu trên máy khác dấu bản mới. Gói `dong_goi.py` dựng từ 16/11/2026 ghi sẵn file dấu (`goi_ma.dau_python_thu_muc`), nên máy cài tay từ ZIP cũng khỏi tải lại `python/` khi thư viện không đổi. Máy cài từ gói dựng trước đó chưa có file dấu: **lần cập nhật đầu tiên tải cả `python/`**.
- **Loại gói.** Đọc từ các dòng dấu trong `PHIEN_BAN.txt` của thư mục (cùng quy tắc với máy chủ): `BaNin`, `BaNin_RaSoat`, `BaNin_DoiTen`, `BaNin_KhongOCR`. Gói chế độ kho Drive cũ (không còn dựng từ 22/11/2026) thêm `_Drive` — đừng phát gói mới cho loại `_Drive` ([kho-drive.md](kho-drive.md) mục 3). Mỗi loại một bản đang phát.
- **Bản trên máy khác bản phát hành** khi sha256 của `PHIEN_BAN.txt` khác. Máy chủ phát bản cũ hơn thì app cũng đổi về bản đó; đó là cách quản trị lùi bản.
- **Thư mục mã nguồn không bao giờ bị đè.** Đó là thư mục có `.git`, hoặc không có `PHIEN_BAN.txt`, như máy quản trị. Thư mục đó cập nhật bằng `git pull`.
- **Phải đăng nhập.** Gói chứa mã đã biên dịch. App gửi phiên (`Authorization: Bearer`). Tuyến không chặn app cũ (426), nên app cũ vẫn cập nhật được.
- `http://127.0.0.1` / `localhost` cũng được (thử trên máy). Mọi máy chủ khác chỉ qua https (`chuan_dia_chi`).
- **Kiểm trước khi đụng vào thư mục:**
  - sha256 của từng tệp (máy chủ báo);
  - chữ ký minisign, bằng **cùng khóa công khai với bộ cài app** (`plugins.updater.pubkey`);
  - chú thích tin cậy của chữ ký phải ghi đúng tên tệp. Máy chủ không đổi được tệp này lấy một tệp khác cũng do quản trị ký.

  Sai chữ ký: *Gói mã tải về không đúng chữ ký của quản trị — không cài. Báo quản trị.* Sai sha256: *Gói mã tải về bị hỏng (sai mã kiểm) — thử lại.* Tệp tải về nằm ở `<thư mục>/_cap_nhat/tai`, lỗi thì xóa.
- **Tắt giao diện của đúng thư mục này.**
  - Tắt mọi `python.exe` chạy từ `<thư mục>\python\`: máy chủ giao diện, việc đang chạy.
  - Tắt cả cây từ tổ tiên cao nhất còn là `chay_giao_dien.bat` / phần khay của nó. Biểu tượng khay khi đó không báo *Giao diện đã tắt*, cửa sổ đen không đứng ở *Press any key*.
  - Danh sách tiến trình lấy bằng PowerShell `Get-CimInstance Win32_Process`, đầu ra ép UTF-8.
  - Không đọc được danh sách thì **dừng** (*Không kiểm được giao diện trên máy có đang chạy không…*), không coi là "không có gì để tắt".
  - Chờ tối đa 30 giây. Còn sót thì báo *Không tắt được giao diện trên máy — tắt ở biểu tượng Bá Nin trong khay (Thoát) rồi bấm Cập nhật lại.*
  - Giao diện chạy từ thư mục khác (máy quản trị chạy mã nguồn) không bị đụng tới.
- **Chép.**
  - `scripts/`, `ui/` (và `python/` khi tải) dời sang `_cap_nhat/cu` rồi thay **cả thư mục**: tệp thừa của bản cũ, như chunk cũ của `ui/web/dist`, không còn sót.
  - Phần còn lại (`chay_giao_dien.bat`, `data/templates/`, `HUONG_DAN_SU_DUNG.md`…) chép đè từng tệp, như giải nén tay.
  - `data/` và `.secrets/` của máy giữ nguyên; tệp trong gói như `.secrets/google_client.json` vẫn được ghi đè như khi giải nén tay.
  - `PHIEN_BAN.txt` ghi **sau cùng**. Hỏng giữa chừng thì các thư mục cũ được trả về và máy vẫn mang dấu bản cũ (lần sau được mời cập nhật lại).
  - Đường dẫn lạ trong ZIP (`..`, tuyệt đối, ổ đĩa) làm dừng cả lượt.
- **Bật lại.** Trước khi tắt mà `127.0.0.1:8501` đang trả lời thì sau khi chép app chạy lại `chay_giao_dien.bat khay` trong thư mục. `khoi_dong_giao_dien` gọi `.\chay_giao_dien.bat` (có `.\`), vì máy đặt `NoDefaultCurrentDirectoryInExePath` thì `cmd` không tìm lệnh ở thư mục hiện tại. Cổng 8501 đang do thư mục khác giữ thì không bật thêm.

Máy đang ở app 0.2.0 (chỉ có phần mục 5d) bấm Cập nhật thì lên 0.3.0 trước; app mở lại mới thấy và cập nhật được thư mục (bấm Cập nhật lần nữa).

**Phát hành gói mã** (máy quản trị, sau khi dựng gói bằng `dong_goi.py`):

```text
python trung_tam/trien_khai/phat_hanh_goi.py <người>@<máy> dist/BaNin_<ngày>_<commit>.zip --khoa <khóa SSH> [--ghi-chu "<một hai câu>"] [--khoa-ky <file>]
```

- Script tách hai tệp ZIP (gói có `bin/`: ba — mỗi nhị phân phải khớp `bin/SHA256.txt`, không thì `Dừng: bin/<tên> sai mã kiểm …` và không phát) và ký từng tệp bằng `.secrets/cap_nhat_app.key` (qua `npx tauri signer sign` của `vo_app`, cần `cd vo_app && npm ci` một lần).
- Rồi chép các tệp + `goi.json` vào `/var/lib/banin/goi_ma/<loại>/` (`goi.json` sau cùng, bỏ tệp cũ) và hỏi lại máy chủ đã có tuyến + cấu hình chưa.
- Gói Mac không tự cập nhật (script từ chối ZIP không có `python/python.exe`).
- Bản Rust (24/11/2026, mặc định tắt): `banin phat-hanh-goi` cùng tham số, dòng in, câu dừng, mã thoát và lệnh ssh / scp / tauri signer; bật bằng `BANIN_LENH_RUST=phat-hanh-goi` + `BANIN_LENH_RUST_TEP=<banin.exe>` rồi chạy script như trên. Tệp ZIP nén bằng zlib-rs nên sha256 / cỡ khác bản Python (nội dung từng mục, tên tệp, dấu như nhau). Tham số khác dạng đủ hay gói ZIP lạ thì bản Python làm ([rust/README.md](../rust/README.md) mục *Phát hành gói mã*).

**Đã thử (15/11/2026, máy dev, app bản debug điều khiển qua cổng gỡ lỗi WebView2).** Dựng hai rồi ba gói giả cùng dạng `dong_goi.py` (Python thật của máy, mã giả, 14 MB). Máy chủ trung tâm cổng 8620 + PostgreSQL riêng, người dùng giả. Gói ký bằng **khóa thật**.

- Bản 1 cài tay, giao diện giả chạy từ thư mục đó qua `chay_giao_dien.bat`, mở app:
  - dải *Có bản mới: trang và bước xử lý (bbb2222 …)*;
  - bấm Cập nhật: tải 35 MB → tắt → chép;
  - `scripts/` thay cả (tệp cũ mất), `ui/web/dist` mới, `data/` + `.secrets/` còn nguyên, python và cmd của thư mục đã tắt, `_cap_nhat` dọn sạch;
  - dòng thư mục *— mới nhất*.
- Bản 3 cùng thư viện: chỉ tải 1 KB phần mã.
- Chữ ký sai: từ chối, thư mục không đổi.
- Lượt thử đầu lộ ra lỗi đã sửa: PowerShell in danh sách tiến trình theo bảng mã của console, đường dẫn có dấu làm JSON hỏng, app tưởng không có gì để tắt và thay mã khi python còn chạy.

**Thử thật trên máy chủ Oracle (15–16/11/2026).**
- Phát gói thật `BaNin_20261115_cb4118fb.zip` của `dong_goi.py` (chế độ máy, 257 MB): sau khi tách và nén, phần mã 12,5 MB, `python/` 244 MB.
- Máy chính cài gói cũ `dbfa8808` vào `C:\BaNin_thu` như giải nén tay. Người dùng cài app 0.3.0, đăng nhập Gmail quản trị viên, chọn thư mục đó.
- Dải *Có bản mới: trang và bước xử lý (cb4118fb …)* hiện. Bấm Cập nhật: tải `python/` rồi phần mã, cả lượt khoảng **70 giây cho 256 MB** qua Internet (nhật ký máy chủ).
- Thư mục lên `cb4118fb`, có file dấu thư viện; `data\` và `.secrets\` giữ nguyên.
- Lượt phát đầu lộ hai lỗi, đã sửa: hai tệp không được nén (`python/` 656 MB); script phát báo nhầm "chưa phát" vì đọc cấu hình máy chủ không qua `sudo`.
- **Bật lại giao diện (16/11/2026):**
  - Người dùng tắt giao diện thật ở 8501, rồi bấm **Khởi động** trong app với thư mục `C:\BaNin_thu`: giao diện của gói chạy ở khay.
  - `PHIEN_BAN.txt` của thư mục được thêm một dòng đánh dấu để app coi là bản cũ. Không phát gì mới.
  - Bấm Cập nhật: chỉ tải phần mã 12,5 MB (thư viện không đổi nên không tải `python/`). Khoảng 8 giây sau tải, app đã tắt cây `chay_giao_dien.bat khay` (khay + máy chủ giao diện + máy chủ tiếp nhận), chép xong và bật lại.
  - Kết quả: nhãn về **Đang chạy**, 8501 trả lời `gtdd-giao-dien`, dòng đánh dấu mất (`PHIEN_BAN.txt` đúng bản phát hành), dòng Thư mục Bá Nin *cb4118fb 2026-11-15 — mới nhất*.

**Chưa thử:**
- vòng app 0.2.0 → 0.3.0 (người dùng cài thẳng 0.3.0; vòng 0.1.0 → 0.2.0 và 0.3.0 → 0.4.0 đã thử ở mục 5d);
- máy của người dùng khác.

## 5f. Quản trị máy chủ trung tâm trong giao diện

Người dùng chốt 16/11/2026 (sáng): quản trị người dùng của máy chủ trung tâm làm trong app, thay lệnh `banin-quan-tri` trên máy chủ ([quan-tri-may-chu.md](quan-tri-may-chu.md) mục 2) — app 0.4.0 làm thành thẻ Quản trị của cửa sổ vỏ. Chiều cùng ngày: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị" → từ app 0.5.0 phần này là nhóm **Máy chủ trung tâm** ở thanh bên trang **Quản trị** của giao diện (`/quan_tri/tt_nguoi_dung` …).

**Ai thấy, ở đâu** (người dùng chọn 16/11/2026 "Có, kèm (b)", rồi cùng ngày: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần admin"):
- **Bản chạy mã nguồn** (máy quản trị): nhóm **Máy chủ trung tâm** ở thanh bên trang Quản trị (`/quan_tri/tt_nguoi_dung` …), chỉ hiện khi trang chạy trong app Bá Nin (có lệnh của app).
- **Gói gửi người dùng**: gói có **cả trang Quản trị** (địa bàn, Bộ bản đồ và nhóm Máy chủ trung tâm; trừ mục Đóng gói). Máy chủ giao diện của gói không liệt kê trang ở thanh bên; vỏ thêm phía trình duyệt (`ui/web/src/api/quan-tri-goi.ts`) **chỉ khi Gmail đang đăng nhập app là quản trị viên** của máy chủ trung tâm (`GET /api/v1/toi`, vai `admin`). Tuyến quản trị của máy chủ giao diện trong gói tự kiểm phiên đó (`ui/api/quyen_quan_tri.py` — [dong-goi.md](dong-goi.md) mục 1).
- Máy chủ vẫn tự kiểm vai quản trị ở từng tuyến — nhân viên gọi thẳng cũng nhận 403.

| Mục | Làm được |
|---|---|
| **Người dùng** | Bảng (STT, người dùng, vai, địa bàn, trạng thái, cột thao tác). **Thêm người** (Gmail, họ tên — trống thì lấy tên Google, vai) mở hộp; **Sửa** mở hộp: cấp quyền xã (**Sửa** / **Chỉ xem**), bỏ quyền từng xã, đổi vai, **Khóa** (bấm hai lần: lần đầu nút thành *Bấm lần nữa để khóa*) / **Mở khóa**. Không tự khóa / tự bỏ quyền quản trị của chính mình |
| **Thiết bị** | Mọi máy đã đăng nhập (còn hiệu lực trước, dùng gần nhất trước): tên máy, số, loại, bản app, Gmail, lần dùng cuối, lúc thu hồi; **Thu hồi** (bấm hai lần) — mọi phiên của máy đó hết hiệu lực ngay |
| **Nhật ký** | 50 dòng mới nhất (giờ Việt Nam, Gmail + số máy, địa bàn, nguồn, việc đã làm); lọc theo mã, người, địa bàn, loại, việc, nguồn, ngày; bấm dòng xem từng ô cũ → mới; **Xem cũ hơn**; **Xuất Excel** ([giao-dien.md](giao-dien.md) mục 2.6) |
| **Địa chỉ máy chủ** | Chỉ giao diện 8501 trong app 0.6.x (bản web không có mục này — `MUC_QUAN_TRI_WEB`). Ô **Địa chỉ máy chủ trung tâm** + **Lưu** (xóa trống = về máy chủ gắn sẵn). Lưu: trang xin vỏ `ve_vo('doi_may_chu', …)` — vỏ kiểm địa chỉ, lưu, có phiên ở máy chủ mới thì mở lại giao diện, không thì màn Đăng nhập; địa chỉ sai → màn lỗi của vỏ |

- Người khác vừa sửa cùng người dùng (409) → hiện câu của máy chủ và nạp lại bản mới; Gmail đã có → câu của máy chủ.
- Trang gọi **thẳng** máy chủ trung tâm bằng phiên app trao (`ui/web/src/api/trung-tam.ts`, CORS cho `http://127.0.0.1:8501` mọi phương thức) — lệnh Rust `quan_tri` của app 0.4.0 đã bỏ.
- Mã: `ui/web/src/components/quan_tri_trung_tam/` (`quan-tri-trung-tam.ts` trạng thái + thao tác, `MucNguoiDung.vue`, `MucThietBi.vue`, `MucNhatKy.vue`, `MucMayChu.vue`); test `ui/web/tests/quan-tri-trung-tam.test.ts`, `ui/web/tests/app-ba-nin.test.ts` (trang Quản trị của gói chỉ thêm cho quản trị viên, phiên gửi kèm lời gọi quản trị), `tests/test_quyen_quan_tri.py`.

## 5g. Bản đồ không cần mạng (app 0.8.0)

19/11/2026, người dùng: "các tờ bản đồ được tải sẵn về … Mặc định luôn nhé để có thể tra offline", rồi "Làm cả app Windows". Cửa sổ app là bản web của máy chủ (mục 5c), nên phần lưu nằm ở bản web và **chỉ chạy trong cửa sổ app** (`laWeb() && trongApp()` — trình duyệt thường không lưu gì):

- **Tải sẵn** (`ui/web/src/api/tai-san-ban-do.ts`, gọi từ `AppShell.vue` khi khung trang sẵn sàng và mỗi lần đổi địa bàn): đọc `ban-do/dien-thoai` (danh sách tờ của cách xem mặc định — tờ 2 cấp nếu có, không thì bộ chính — kèm `phien_ban`, tuyến của app điện thoại), `tong-quan`, `can-quy-chu`, rồi lớp tất cả tờ (`nhieu-to`, lô 20) và từng tờ (`to`, 3 luồng). Chỉ tờ có `phien_ban` khác lần trước (nhớ trong `localStorage` `banin_ngoai_tuyen_to_<địa bàn>_<cách xem>`) hoặc chưa có bản lưu; lần đầu cả xã (Cẩm Lý 198 tờ) mất vài phút. Lời gọi tải sẵn không bao giờ trả bản lưu (`trungTam.getMoi`) — mất mạng giữa chừng thì tờ chưa tải không ghi phiên bản.
- **Lưu và đọc lại** (`ui/web/src/api/ngoai-tuyen.ts`, móc ở `trung-tam.ts` `goiCoLuu`): GET của `/api/v1/toi`, `/api/v1/dia-ban`, `/dia-ban/{id}/thon` và `ban-do/{tong-quan,to,nhieu-to,can-quy-chu,thua}` đọc được thì lưu vào Cache Storage `banin-ngoai-tuyen-api` của cửa sổ app; mất mạng (`LoiApi` 0) thì trả bản lưu và đặt `ngoaiTuyen.luc` → vỏ hiện dòng **Không có mạng** *Đang xem bản đồ lưu trên máy lúc …*. Khóa = đường + tham số khác rỗng; không có đúng khóa thì bỏ `bo_phu` / `tdp` (tải sẵn chỉ lưu bản không so sánh, cả xã). `nhieu-to` lưu từng tờ và ghép lại theo lô bất kỳ.
- **Khung trang** (`ui/web/public/sw.js`, đăng ký ở `/lam-viec/sw.js`): mở trang trong `/lam-viec/` mà mất mạng → `index.html` đã lưu; `assets/*` lấy bản lưu (tên có băm). Trang lưu `index.html` + mọi `assets/*` đã tải + chunk trang Bản đồ vào `banin-ngoai-tuyen-vo` sau mỗi lần tải sẵn (`luuVo`); mã bản dựng đổi thì bỏ bản cũ. Không đụng `/api/*` hay ảnh nền (khác nguồn gốc — chỉ có chỗ đã xem, nằm trong bộ đệm HTTP của WebView2).
- **Mở app lúc mất mạng** (`vo_app/src/dung-vo.ts` `nap`): lệnh `toi` báo đúng câu mất kết nối (chỉ khi còn phiên trên máy) và `cai_dat.json` có `banDoNgoaiTuyen` (bản web đã gọi `bao_ban_do_ngoai_tuyen` sau một lần tải sẵn xong) → `vao_giao_dien('ban_do')`: cửa sổ mở `/lam-viec/ban_do`, service worker trả khung trang, trang đọc bản lưu. Chưa tải sẵn lần nào thì giữ màn Đăng nhập kèm câu lỗi như cũ — WebView2 không có trang lưu sẽ hiện trang lỗi, không quay về trang của app được.
- **Đăng xuất**: bản web xóa Cache Storage + phiên bản tờ (`xoaNgoaiTuyen`) trước khi xin `ve_vo('dang_xuat')`; trang của app xóa `banDoNgoaiTuyen`.
- **Không có khi mất mạng**: quy chủ (ghi), tìm theo tên chủ (`tim-chu`), tab Quy chủ của thẻ thửa chưa mở lần nào, các trang khác. App 0.7.x vẫn có phần lưu khi đang mở (bản web lên máy chủ là có), chỉ thiếu bước mở app lúc mất mạng.
- **Tự quyết** (chưa hỏi người dùng): chỉ địa bàn đang chọn; chỉ cách xem mặc định (cách xem / bộ khác, TDP chỉ có khi đã xem lúc có mạng); không tự đọc lại khi có mạng trở lại (dòng báo nói bấm F5).

## 6. Test

- Rust: `cd vo_app/src-tauri && cargo test` — chuẩn hóa / từ chối địa chỉ máy chủ, địa chỉ bản web `<máy chủ>/lam-viec/`, chỉ nhận trang của app làm đích `ve_vo` (không bản web, 8501, `about:blank`), đăng xuất xóa hẳn phiên; đăng nhập: PKCE đúng vector của RFC 7636, chỉ nhận `GET /` đúng `state`, cả lượt với Google giả (máy chủ HTTP giả trên máy đóng vai trang đổi mã, hàm giả đóng vai trình duyệt — kiểm `code_verifier` gửi đi khớp `code_challenge` đã đưa ra), hủy / quá hạn / người dùng từ chối, gửi ID token lên máy chủ giả, 401 → hết phiên, 426 và mất mạng → đúng câu; địa chỉ hỏi bản mới (đúng tuyến, chỉ https); tên máy lấy `COMPUTERNAME` trước, bỏ chuỗi trống (`may.rs`).
- Trang của app: `cd vo_app && npm run check` (dựng + `vue-tsc` + Vitest `tests/dung-vo.test.ts`, `tests/tauri-yeu-cau.test.ts`) — mở app có / không có phiên (vào thẳng bản web / màn Đăng nhập), máy chủ không tới được, máy chủ gắn sẵn, không mở được bản web; lên 0.7.0 từ 0.6.x (địa chỉ cũ tự chuyển, giữ mã thiết bị, không ghi đè khóa `thuMuc`); đăng nhập (gửi lại mã thiết bị, lưu mã mới, vào thẳng), bị từ chối, Về máy chủ mặc định; việc bản web xin: đăng xuất (rồi mở lại → màn Đăng nhập), đăng nhập lại, đổi máy chủ (sai / đúng / xóa trống), `chon_thu_muc` không còn nhận; cập nhật app: có bản mới, lỗi, không có gì mới. Bản web: `ui/web/tests/ban-web.test.ts` (bản web trong app: nhận biết, phiên của app tới chính máy chủ của trang, trang Cài đặt), `ui/web/tests/app-ba-nin.test.ts` (lệnh của app, khối App Bá Nin).
- Máy chủ: `tests/may_chu_trung_tam/test_ban_app.py` — tuyến phát bản app và phần không cần mạng của script phát hành ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5k).
- Thư mục Bá Nin (mục 5e, app 0.6.x — test Rust / Vitest đã bỏ cùng `goi_ma.rs` ở 0.7.0): Rust `goi_ma.rs` — loại gói cùng quy tắc máy chủ, chọn tiến trình phải tắt (tổ tiên `chay_giao_dien.bat`, không đụng thư mục khác, vòng cha – con), đọc danh sách tiến trình hỏng thì không coi là trống, đường dẫn lạ trong ZIP, giải nén thay thư mục giữ `data/` + `.secrets/` và trả lại khi hỏng, thư mục git không bị đè. Vitest: dải có bản mới khi chỉ gói mã mới, một lần bấm thay thư mục trước rồi mới cài app, tiến độ, lỗi chữ ký không cài app, hỏi lại khi chọn thư mục khác / vừa đăng nhập. Máy chủ: `tests/may_chu_trung_tam/test_goi_ma.py` ([may-chu-trung-tam.md](may-chu-trung-tam.md) mục 5l).
- Quản trị máy chủ trung tâm (mục 5f): `ui/web/tests/quan-tri-trung-tam.test.ts` — thêm người (Gmail chữ thường, sai dạng không gọi máy chủ, trùng hiện câu máy chủ), khóa gửi đúng phiên bản và 409 nạp lại, cấp / bỏ quyền, chặn tự khóa / tự hạ vai, thiết bị + thu hồi (bấm hai lần), nhật ký lật trang + lọc, chưa đăng nhập không gọi mạng, chữ hiển thị.
- Bản đồ không cần mạng (mục 5g): Rust `chi_nhan_moc_iso`, `mo_thang_chi_trang_ban_do`; Vitest vỏ: mất mạng có / chưa có bản lưu, nút Thử lại không nhầm trang, đăng xuất xóa mốc; `ui/web/tests/ngoai-tuyen.test.ts` — đường được lưu, khóa, bỏ bộ so sánh / TDP, ghép nhiều tờ, đăng xuất xóa, `trung-tam.ts` trả bản lưu khi mất mạng (không với `getMoi`), tải sẵn chỉ tờ đổi / tiếp phần dở.
- CI (`kiem.yml`) **chưa** chạy hai bộ này (máy chạy CI chưa cài Rust); chạy tay trước khi mở PR sửa `vo_app/`.

## 7. Các bước và trạng thái

| Bước | Nội dung | Trạng thái |
|---|---|---|
| A — khung app | Cửa sổ vỏ (trạng thái, Khởi động, Mở giao diện, cài đặt), cửa sổ giao diện, bộ cài NSIS | 14/11/2026 — đã dựng, cài và chạy thử trên máy chính (mở giao diện đang chạy, lưu địa chỉ máy chủ, cửa sổ giao diện bị từ chối mọi lệnh); **chưa bấm thử nút Khởi động** khi giao diện đang tắt |
| B — đăng nhập | Đăng nhập Gmail (OAuth + PKCE qua trình duyệt hệ thống) vào máy chủ trung tâm, phiên lưu trong Windows Credential Manager, hiện người + quyền | 14/11/2026 — test với Google giả và máy chủ giả; người dùng đã đăng nhập bằng Gmail thật trên máy chính vào máy chủ trung tâm chạy trên máy (cổng 8600): app hiện đúng người, máy chủ ghi thiết bị + nhật ký, phiên nằm trong Credential Manager |
| D — trang gọi máy chủ trung tâm | Lệnh `phien_trung_tam` + capability riêng của cửa sổ giao diện; trang Rà soát OCR chọn Nơi làm = Máy chủ trung tâm (mục 5c) | 15/11/2026 — quyền gọi lệnh đã kiểm trong app thật (bản debug); cả chuỗi trong app chưa thử |
| C — tự cập nhật | App hỏi máy chủ trung tâm có bản mới, tải bộ cài đã ký, tự cài và mở lại; script phát hành `phat_hanh_app.py` (mục 5d) | 15/11/2026 — bản 0.2.0; bản 0.1.0 (bản dựng thử có phần tự cập nhật) chạy trên máy chính, nhập địa chỉ máy chủ Oracle → hiện dải *Có bản mới 0.2.0* kèm ghi chú; bấm Cập nhật → app đóng, bộ cài tự chạy, app tự mở lại ở *Bản 0.2.0*; bấm Kiểm tra bản mới → *đang dùng bản mới nhất*. 16/11 thêm: vòng 0.3.0 → 0.4.0 trên app người dùng tự cài (tải, cài, mở lại trong khoảng 4 giây). **Chưa thử** trên máy của người dùng khác, chưa thử mất mạng giữa lúc tải trong app thật |
| E — cập nhật thư mục Bá Nin | Cùng nút Cập nhật thay phần trang + bước xử lý trong Thư mục Bá Nin: tải gói mã đã ký (phải đăng nhập), tắt giao diện của đúng thư mục, thay `scripts/` `ui/` `python/`, giữ `data/` `.secrets/`, bật lại; script phát hành `phat_hanh_goi.py` (mục 5e) | 15–16/11/2026 — thử trên máy dev rồi trên máy chủ Oracle với gói thật của `dong_goi.py` (cb4118f, 256 MB tải trong khoảng 70 giây): thư mục lên bản mới, `data\` `.secrets\` giữ nguyên. 16/11 thêm: bật lại giao diện thật sau khi cập nhật (giao diện của gói đang chạy ở khay → tắt, chép, chạy lại). **Chưa thử** máy của người dùng khác |
| F — quản trị máy chủ trung tâm | Quản trị viên quản người dùng / quyền địa bàn / thiết bị và xem nhật ký của máy chủ trung tâm — app 0.4.0 ở thẻ Quản trị của vỏ, từ 0.5.0 ở trang Quản trị của giao diện (mục 5f) | 16/11/2026 — test Rust + Vitest; thử trên trình duyệt với lệnh app giả (thêm, mở rộng, khóa hai lần, thiết bị, nhật ký); chưa dựng app thật, chưa thử với máy chủ Oracle, chưa phát hành |
| G — vào thẳng giao diện | Vỏ chỉ còn màn đăng nhập: còn phiên / đăng nhập xong thì tự bật giao diện rồi vào thẳng, vỏ ẩn; đóng cửa sổ giao diện là thoát; không vào nhầm giao diện của thư mục khác; tài khoản / bản app / thư mục sang trang Cài đặt, quản trị máy chủ trung tâm sang trang Quản trị (mục 1, 5f; bản 0.5.0) | 16/11/2026 — Rust + Vitest; bản dev chạy thật trên máy chính: còn phiên, thư mục chưa chọn → màn Chọn thư mục; đặt thư mục dự án → vào thẳng giao diện (vỏ ẩn); đóng cửa sổ giao diện → app thoát. **Chưa thử** trong app thật: các nút của trang Cài đặt / Quản trị (`ve_vo`), màn thư mục khác đang chạy, cập nhật lên 0.5.0; chưa phát hành |
| H — một cửa sổ | App chỉ một cửa sổ, mở to: trang của app (đăng nhập, chọn thư mục, đang bật, lỗi, cập nhật) rồi chuyển trang sang giao diện; `ve_vo` chuyển về trang của app kèm `?viec=…`; đóng cửa sổ là thoát (mục 1; bản 0.6.0) | 16/11/2026 — Rust (`url_ve`) + Vitest (`docYeuCau`, mở trang kèm việc); phát 0.6.0 cùng ngày → người dùng báo Đăng xuất ra màn trắng, mở lại vẫn đăng nhập (`GocVo` = `about:blank`). **0.6.1**: `GocVo` ghi ở `vao_giao_dien` (Rust `chi_nhan_trang_cua_app_lam_goc`, `dang_xuat_bao_may_chu_va_xoa_han_phien` — phiên xóa hẳn khỏi kho mật khẩu); bản dev chạy thật qua CDP: trang app → 8501 → `ve_vo('dang_xuat')` → về trang app, màn Đăng nhập |
| I — cửa sổ của bản web | Người dùng chọn "Chỉ mở bản web": app mở thẳng `<máy chủ>/lam-viec/`, không còn 8501 / Thư mục Bá Nin / gói BaNin; bản web dùng phiên của app, đăng nhập / đăng xuất / cập nhật xin trang của app; capability cho nguồn gốc từ xa chỉ bốn lệnh (mục 1, 5c; bản 0.7.0) | 16/11/2026 — Rust + Vitest (`vo_app`, `ui/web`); bản debug chạy thật với máy chủ giả + `CSP_WEB` (mục 5c): vào thẳng bản web, trang Cài đặt, Đăng xuất xóa hẳn phiên, mở lại hỏi đăng nhập, phiên hết giữa chừng. **Chưa thử** với Oracle + Gmail thật, chưa thử cập nhật 0.6.x → 0.7.0; chưa phát hành |
| J — tên máy + hộp chọn thư mục cho bản web | Lệnh `ten_may`, `chon_thu_muc` (`may.rs`) cấp cho bản web — OCR gọi 9router chỉ quản trị viên, trên máy thợ của họ; Đổi tên theo mã GCN trên thư mục bất kỳ của máy này (mục 5c) | 18/11/2026 — `cargo check` + `cargo test` (`ten_may_lay_computername_truoc_bo_trong`); Vitest phía trang (`app-ba-nin.test.ts`: có lệnh / thiếu lệnh / ngoài app). phát trong app **0.7.1** (19/11/2026); **chưa thử** hộp chọn thư mục trong app thật |
| K — bản đồ không cần mạng | Bản web trong cửa sổ app tự tải sẵn bản đồ của địa bàn (chỉ tờ đổi), lưu khung trang bằng service worker; mất mạng thì trang Bản đồ đọc bản lưu, mở app lúc mất mạng vào thẳng trang Bản đồ; lệnh `bao_ban_do_ngoai_tuyen`, `vao_giao_dien(trang)` (mục 5g; bản 0.8.0) | 19/11/2026 — `cargo test` + Vitest (`vo_app`, `ui/web`). **Chưa thử** trong app thật (cần bản web mới trên máy chủ + app 0.8.0), chưa đo dung lượng / thời gian lần tải đầu; phát trong app **0.8.0** (19/11/2026) |
