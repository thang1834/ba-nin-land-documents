# Thử nghiệm: HTTPS tới Google từ Rust, không dựng mã C

Làm 25/11/2026 trên máy quản trị (Windows 11, Ryzen 9 5900HS, Rust 1.100). Câu hỏi: phần còn chỉ Python vì cần Google (đăng nhập Google `POST /dang-nhap/google`, `google-sheet` / `chia-se` của sổ theo dõi và phân loại, đồng bộ Sheet 5 phút, kho tệp lên Drive, mục lục Drive, sao lưu của `van_hanh`) gọi HTTPS từ Rust bằng cách nào, mà vẫn giữ luật **không crate dựng mã C** và **dựng nhị phân musl ARM64 tĩnh cho Oracle ngay trên Windows**. Mã để trả lời được / không được, **không phải bản dùng thật**; crate đứng riêng, không thuộc workspace `rust/`. Không dùng khóa / token nào trong `.secrets/`, không gửi dữ liệu người dùng, không nối máy Oracle.

## Kết luận: **ĐẠT** — chọn rustls + graviola (người dùng chốt 25/11/2026)

`rustls` 0.23 (tắt `aws_lc_rs` / `ring`) + nhà cung cấp mật mã **`rustls-graviola` 0.4** + gốc tin cậy `webpki-roots` + `reqwest` 0.13 (`rustls-no-provider`, cấu hình TLS tự dựng). Không crate nào dựng mã C; `cargo build --target aarch64-unknown-linux-musl` chạy thẳng trên Windows không có trình biên dịch C nào, ra ELF ARM64 tĩnh 4,5 MB. Bắt tay thật tới `oauth2`, `www`, `sheets.googleapis.com`: TLS 1.3, ALPN h2, trao khóa lai hậu lượng tử `X25519MLKEM768`; GET discovery Drive / khóa ký ID token, POST làm mới token (client giả) qua HTTP/2; chứng thư hết hạn / sai tên / tự ký / gốc lạ, TLS 1.0 / 1.1 đều bị từ chối (sai tên / tự ký thử thêm qua `reqwest`). 15/15 điều mong đợi đạt trên Windows (kiểm chéo, graviola); bản musl rustcrypto (x86_64) đạt 13/13 trong Linux (WSL, trước khi thêm 2 điều `reqwest`).

**Đã chốt 25/11/2026** (người dùng: "được hãy làm vậy" — nhận cả đề xuất, mục 4): nhà cung cấp mật mã **graviola**, gốc tin cậy nhúng **`webpki-roots`**. Còn lại: sửa kế hoạch theo thử nghiệm này, một lượt chạy ARM64 trên Oracle khi bắt đầu crate `google`.

## 1. Bốn phương án

| | (a1) rustls + **graviola** | (a2) rustls + rustls-rustcrypto | (b) Caddy làm proxy ra ngoài | (c) `curl` của máy (như `van_hanh`) |
|---|---|---|---|---|
| Crate dựng mã C | **Không** (`graviola`: Rust + asm nội tuyến `asm!` trong mã Rust, không tệp `.c` / `.S`, `build = false`) | **Không** | Không (Rust chỉ HTTP thường) | Không (curl ngoài tiến trình) |
| Dựng musl ARM64 trên Windows | **Được**, 1 phút 31 | **Được**, 2 phút 25 | Được | Được (`van_hanh` đang vậy) |
| Đã chạy thật | Windows 15/15 | Windows 13/13, Linux musl (WSL x86_64) 13/13 (bản trước 2 điều `reqwest`) | Chưa (không có Caddy ở máy này) | `van_hanh` đã qua bộ test giả; trên Oracle chưa bật |
| TLS 1.3 / ALPN h2 / trao khóa | Có / có / X25519MLKEM768 (lai hậu lượng tử), X25519, P-256, P-384 | Có / có / X25519, P-256, P-384 | Caddy (Go `crypto/tls`): có / có / X25519MLKEM768 | OpenSSL 3 của Ubuntu: có / có |
| Kiểm chứng thư | rustls-webpki (tên máy, chuỗi, hạn; không CRL / OCSP) | như trái | Go `crypto/x509` + kho của máy | OpenSSL + kho của máy |
| Độ chín | **"Very new, exercise due caution"**; tác giả rustls (ctz), số học lớn lấy từ s2n-bignum đã chứng minh hình thức | README ghi **"DO NOT USE THIS IN PRODUCTION"**, bản tiền phát hành `0.1.0-pre.0` | Caddy chín; bản apt Ubuntu 24.04 là gói *universe* (2.6.x, ít được vá) | curl / OpenSSL chín nhất, được Ubuntu vá |
| CPU cần | aarch64: `neon aes sha2 pmull` (Ampere A1 của Oracle có); x86_64: `aes ssse3 avx avx2 adx bmi2 pclmulqdq` | không | — | — |
| Cỡ nhị phân thử (ARM64 musl / Windows) | 4,5 MB / 5,4 MB | 3,6 MB / 4,3 MB | +0 (Caddy đã có) | +0 |
| Mã hóa AES-256-GCM / ChaCha20 (Windows, `--do-toc`) | 1.491 / 887 MiB/giây | 2.417 / 913 MiB/giây | — | — |
| Mỗi lượt gọi | Giữ kết nối, HTTP/2: lượt sau ~50 ms | như trái | Rust → Caddy giữ kết nối | Mỗi lượt một tiến trình + bắt tay mới: 200–380 ms (đo curl 8.23 trên máy này, `oauth2/v3/certs`) |
| Công sức | Crate `google` (mục 3); Windows và Oracle **cùng một đường** | như trái | Sửa Caddyfile ở hai bộ sinh (Python + Rust) + đổi `Location` + Windows vẫn cần đường khác | Đã có `http.rs`; chép sang chỗ khác là chép cả file tạm 600 / ánh xạ mã thoát |

Cả hai nhà cung cấp mã hóa nhanh hơn mạng hàng trăm lần (bản sao lưu vài trăm MB lên Drive bị giới hạn bởi đường truyền, không bởi mật mã). Số đo trên ARM64 chưa có — nhị phân chỉ dựng, chưa chạy (không có máy ARM, WSL không có qemu).

### 1a. rustls + nhà cung cấp thuần Rust (đã thử)

- `rustls = { default-features = false, features = ["std", "tls12"] }` — không bật `aws_lc_rs` (mặc định) / `ring`; `ClientConfig::builder_with_provider(...)` nhận nhà cung cấp cắm ngoài. `with_safe_default_protocol_versions()` = TLS 1.2 + 1.3, bộ mã AEAD (không CBC / RC4), không nén, không tái thương lượng.
- `reqwest` `rustls-no-provider` + `use_preconfigured_tls(cfg)`: dùng đúng cấu hình trên (ALPN h2 / http/1.1 do mình đặt — `response.version()` ra HTTP/2.0). Tính năng này kéo theo `rustls-platform-verifier` → `rustls-native-certs` → `openssl-probe` (thuần Rust, chỉ dò đường dẫn kho chứng thư; không dùng vì đã có cấu hình riêng). Muốn gọn hơn thì dùng `hyper-rustls` trực tiếp (bớt 3 crate), không đáng.
- `cargo tree --target aarch64-unknown-linux-musl -e normal,build`: 92 crate với graviola (148 với rustcrypto), không có `cc`, `cmake`, `bindgen`, `ring`, `aws-lc-*`, `openssl-sys`, `*-sys` nào (Windows thêm `windows-sys` — thư viện nhập dựng sẵn, không dịch C). Bằng chứng mạnh hơn: dựng chéo xong trên máy **không có** `cl` / `gcc` / `clang` trong `PATH`; crate nào có `cc` thì dừng ngay ở bước build script. `Cargo.lock` vẫn có mục `ring` / `cc`: phụ thuộc tùy chọn của `rustls-webpki` mà cargo ghi vào lock dù không bật (`cargo tree -i ring --target all -e all` rỗng, không được dựng) — soát bằng `cargo tree`, không bằng `grep` lock.
- **graviola hơn rustcrypto** ở chỗ quyết định: rustls-rustcrypto tự ghi không dùng cho thật, chưa ra bản chính thức, không có trao khóa hậu lượng tử; graviola do chính tác giả rustls viết cho rustls, có `X25519MLKEM768` (Google bật sẵn — bắt tay ra nhóm này), có RSA ký / kiểm (dùng luôn để kiểm chữ ký ID token, khỏi kéo crate `rsa` có cảnh báo RUSTSEC-2023-0071). Đổi nhà cung cấp chỉ là một dòng (`rustls_graviola::default_provider()` ↔ `rustls_rustcrypto::provider()`), nên crate `google` giữ được đường lùi.
- **Rủi ro graviola:** mới (0.4.x), ít người dùng; có `unsafe` + asm (nằm trong crate ngoài, luật `unsafe_code = "forbid"` của workspace vẫn giữ cho mã mình); CPU thiếu tính năng thì graviola `assert!` (**panic**) ở lần mã hóa đầu — Oracle A1 (Neoverse N1) theo đặc tả có đủ (chưa kiểm trên máy: `/proc/cpuinfo` phải có `asimd aes pmull sha2`); crate `google` phải hỏi `graviola::util::is_cpu_supported()` lúc khởi động và trả lỗi thường (nguyên mẫu đã làm vậy). Giảm rủi ro: ghim bản, theo dõi RustSec, và tự kiểm khi khởi động (bắt tay thử tới `oauth2.googleapis.com` trong `rust kiem` của `van_hanh`).
- **Gốc tin cậy:** `webpki-roots` nhúng bộ gốc Mozilla lúc dựng → cùng một kết quả mọi máy, không phụ thuộc `ca-certificates` của Ubuntu; đổi lại phải nâng crate khi Mozilla đổi gốc (Google dùng GTS Root R1–R4, hạn tới 2036). Muốn theo kho của máy thì `rustls-native-certs` (thuần Rust, đọc `/etc/ssl/certs`). Không kiểm thu hồi (CRL / OCSP) — như mặc định của `requests`.

### 1b. Caddy làm proxy ra ngoài (không đề xuất)

Cấu hình mẫu: [Caddyfile.proxy-ra-ngoai](Caddyfile.proxy-ra-ngoai) — mỗi tên máy Google một cổng `127.0.0.1:98xx`, `header_up Host`, `flush_interval -1` cho thân lớn. Rủi ro / chi phí:

- **`Location` của phiên tải nối tiếp** (Drive trả `https://www.googleapis.com/upload/...&upload_id=`) phải đổi về cổng cục bộ (`header_down Location …`); quên một chỗ là lượt PUT khối sau đi thẳng HTTPS — đúng thứ Rust không làm được. Tương tự mọi URL tuyệt đối khác Google trả (`webContentLink`, `nextPageToken` thì không sao).
- **Hai bộ sinh Caddyfile** (`van_hanh.py` và `banin-van-hanh rust bat|tat`) đang viết lại Caddyfile; thêm khối proxy là thêm chỗ phải giữ trùng từng byte giữa Python và Rust, và một lần `caddy reload` hỏng làm mất cả web lẫn Google.
- **Lỗi bị che:** lỗi TLS / DNS tới Google thành `502` của Caddy, lẫn với `502` thật của Google → luật thử lại (`drive_rest`: 5xx thử lại 8 lần) không phân biệt được; câu báo mất tên lỗi (`SSLError`…).
- **Hai đường:** máy thợ / máy làm việc Windows không có Caddy → vẫn cần TLS trong tiến trình (schannel), tức hai đường mã cho một việc.
- Bảo mật: cổng chỉ nghe `127.0.0.1`, không tự thêm token (token vẫn do Rust gửi), nên tiến trình khác trong máy không được thêm quyền gì; token đi chữ thường trên loopback (chỉ root đọc được, mà root đọc được file token). Không phải lý do bỏ, nhưng không có lợi gì so với (a).

### 1c. `curl` của máy (giữ cho `van_hanh` tới khi có crate `google`)

`rust/crates/van_hanh/src/http.rs` đang làm: header bí mật và thân trong file 600 (`curl -K`), hết giờ bằng `--connect-timeout` + `--speed-limit`, ánh xạ mã thoát curl → tên lớp lỗi `requests`. Chín nhất (OpenSSL được Ubuntu vá), không tăng cỡ nhị phân. Hợp với lệnh chạy hiếm (sao lưu đêm, kiểm tra 5 phút), không hợp với cửa máy chủ: mỗi lượt một tiến trình + một lần bắt tay (200–380 ms so với ~50 ms khi giữ kết nối), kho tệp 6 luồng × nhiều tệp, đăng nhập phải nhanh; lỗi chỉ là mã thoát + câu chữ; máy Windows phải có `curl.exe` (có sẵn từ Windows 10 1803) nhưng hành vi khác (schannel).

### 1d. Đường khác đã xét

| Đường | Vì sao không |
|---|---|
| rustls + `ring` / `aws-lc-rs`, dựng trên máy `ubuntu-24.04-arm` của CI (câu cũ trong `rust/README.md` mục TLS) | Dựng mã C — trái luật; mất "dựng ARM64 từ Windows", máy chạy CI là máy Windows riêng. Chỉ đáng khi graviola hỏng mà rustcrypto cũng không dùng được |
| `native-tls` trên Linux | = `openssl-sys` liên kết OpenSSL của glibc: không musl tĩnh, dựng mã C |
| `rustls-symcrypt`, `rustls-mbedcrypto-provider`, `rustls-openssl`, `boring` | Đều bọc thư viện C |
| `ring` dựng bằng `zig cc` | Thêm bộ dịch C vào chuỗi dựng — chính thứ luật muốn tránh |

## 2. Chạy lại

```bash
cd rust/thu-nghiem/https
export CARGO_TARGET_DIR=/c/Users/ducth/dev/rust-target/thu-https CARGO_BUILD_JOBS=2
cargo run --release                                                   # graviola (mặc định của crate thử)
cargo run --release --no-default-features --features rustcrypto       # đường lùi rustcrypto
cargo run --release -- --do-toc                                       # tốc độ mã hóa, không mạng
cargo build --release --no-default-features --features graviola --target aarch64-unknown-linux-musl   # ELF ARM64 tĩnh
CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld cargo build --release --no-default-features --features rustcrypto --target x86_64-unknown-linux-musl   # chạy được trong WSL
cargo tree --target aarch64-unknown-linux-musl -e normal,build --prefix none | sort -u | grep -Ei '^(cc |ring|aws-lc|openssl-sys|cmake|bindgen)'   # phải rỗng
```

`--khong-badssl` bỏ phần `badssl.com` (máy đó hay chập chờn: hết giờ được thử lại 3 lần, chỉ tính "từ chối" khi lỗi là chứng thư / cảnh báo TLS). Mã thoát 0 khi mọi điều mong đợi đúng.

Kết quả lượt cuối (graviola, Windows):

```text
✓ oauth2.googleapis.com: TLSv1_3, TLS13_AES_256_GCM_SHA384, X25519MLKEM768, ALPN h2, 3 chứng thư, 184 ms
✓ www.googleapis.com: TLSv1_3, TLS13_AES_256_GCM_SHA384, X25519MLKEM768, ALPN h2, 3 chứng thư, 174 ms
✓ sheets.googleapis.com: TLSv1_3, TLS13_AES_256_GCM_SHA384, X25519MLKEM768, ALPN h2, 3 chứng thư, 228 ms
✓ GET discovery Drive v3: 200 OK, HTTP/2.0, 269768 byte, 612 ms
✓ GET khóa ký ID token (oauth2/v3/certs): 200 OK, HTTP/2.0, 1033 byte, 48 ms
✓ POST oauth2/token (client giả): 401 Unauthorized, HTTP/2.0, error=invalid_client, 200 ms
✓ expired / wrong.host / self-signed / untrusted-root.badssl.com: invalid peer certificate (…)
✓ tls-v1-0 / tls-v1-1.badssl.com: received fatal alert: HandshakeFailure
✓ reqwest https://wrong.host / self-signed.badssl.com/: … ← invalid peer certificate (…)
✓ badssl.com (đối chứng): qua, TLSv1_2
```

## 3. Đề xuất crate dùng chung `rust/crates/google`

Một crate thư viện, mọi chỗ gọi Google đi qua nó: cửa máy chủ (`may_chu`, async trên tokio), `van_hanh` (đồng bộ — gọi qua `Runtime::block_on`), `llm_ocr` (bỏ "base_url https:// thì nhường Python": dùng chung `Https`), máy thợ (`tho`, đang schannel — để nguyên tới khi cần). Bắt chước đúng hành vi đang chạy: `google.oauth2.credentials` + `AuthorizedSession`, `scripts/kho/drive_rest.py`, `google.oauth2.id_token.verify_oauth2_token` — bản Python là chuẩn, so hai bản bằng máy chủ Google giả như `test_van_hanh_rust.py` đang làm.

**Dự án không dùng tài khoản dịch vụ** (không có `service_account` nào trong `trung_tam/`, `scripts/`): mọi lời gọi Drive là refresh token của tài khoản kho (`authorized_user` JSON, phạm vi `drive.file`). Sheet báo cáo / sổ theo dõi / phân loại **không gọi Sheets API**: tải `.xlsx` lên Drive với `mimeType = application/vnd.google-apps.spreadsheet` (`trung_tam/bao_cao_drive.py`) — nên Sheets v4 để sau, chỉ làm khi có việc cần đọc / ghi vùng.

```rust
// lib.rs — chỉ khung
pub struct Https { /* reqwest::Client: rustls + graviola + webpki-roots, HTTP/2, giữ kết nối */ }
pub struct CauHinh {
    pub ket_noi: Duration, pub doc: Duration,          // = requests(timeout=(kết nối, đọc))
    pub goc: Goc,                                      // URL gốc — test trỏ máy chủ giả http://127.0.0.1 (như BANIN_VAN_HANH_THU)
    pub so_luong: usize,                               // trần lượt gọi đồng thời (Semaphore; kho tệp đang 6)
}
pub struct Goc { pub oauth2: String, pub www: String, pub upload: String, pub sheets: String }
impl Https { pub fn moi(c: CauHinh) -> Result<Self, Loi>; pub async fn gui(&self, y: YeuCau) -> Result<PhanHoi, Loi>; }

/// Lỗi giữ tên lớp lỗi requests (câu báo của Python mang tên đó): ConnectionError / ConnectTimeout / ReadTimeout / SSLError.
pub enum Loi {
    Mang { kieu: KieuMang, chi_tiet: String, da_nhan_header: bool },
    Http { ma: u16, ly_do: Option<String> /* error.errors[0].reason */, than: String },
    Token(LoiToken), IdToken(LoiIdToken), Io(std::io::Error), Json(String),
}

// --- token.rs: OAuth người dùng (refresh token)
pub struct TokenNguoiDung { pub client_id: String, pub client_secret: String, pub refresh_token: String,
                            pub token: Option<String>, pub expiry: Option<String> }   // = file authorized_user của google-auth
pub trait NguonToken: Send + Sync {
    /// token còn hạn thì dùng, không thì làm mới (POST oauth2/token); `bi_tu_choi` = token vừa bị 401 (làm mới nếu vẫn là nó).
    /// Làm mới lỗi thử lại được (500/503/504/408/429, internal_failure…) thì thử 3 lần — như google-auth.
    fn token(&self, bi_tu_choi: Option<&str>) -> impl Future<Output = Result<String, Loi>> + Send;
}
pub struct TokenTep { /* đọc file mỗi lần dựng phiên (như kho_drive.tao_drive), giữ bản làm mới trong bộ nhớ */ }
// TaiKhoanDichVu: không làm (dự án không dùng). Cần thì ký JWT RS256 bằng graviola.

// --- id_token.rs: đăng nhập Google (POST /dang-nhap/google)
pub struct KiemIdToken { /* khóa JWK của oauth2/v3/certs, nhớ theo Cache-Control max-age; khóa lạ thì nạp lại một lần */ }
impl KiemIdToken {
    /// Chữ ký RS256 (graviola), iss ∈ {accounts.google.com, https://accounts.google.com}, aud ∈ client_ids, exp / iat
    /// (clock_skew 0 như verify_oauth2_token). email + email_verified kiểm ở trung_tam/xac_thuc.kiem_google như cũ.
    pub async fn kiem(&self, id_token: &str, client_ids: &[String]) -> Result<serde_json::Value, Loi>;
}

// --- drive.rs: đúng các hàm của scripts/kho/drive_rest.DriveRest
pub struct Drive<T: NguonToken> { http: Https, token: T, thu_lai: ThuLai }
impl<T: NguonToken> Drive<T> {
    pub async fn about(&self, fields: &str) -> Result<Value, Loi>;
    pub async fn files_get(&self, id: &str, fields: &str) -> Result<Value, Loi>;
    pub async fn files_list(&self, q: &str, fields: &str, order_by: Option<&str>) -> Result<Vec<Value>, Loi>;  // tự lật trang
    pub async fn tao(&self, metadata: &Value, fields: &str) -> Result<Value, Loi>;           // 409 với id dựng sẵn → lấy file đã có
    pub async fn sua(&self, id: &str, metadata: Option<&Value>, them_cha: &[&str], bo_cha: &[&str], fields: &str) -> Result<Value, Loi>;
    pub async fn vao_thung_rac(&self, id: &str) -> Result<(), Loi>;                          // không có xóa vĩnh viễn
    pub async fn quyen_liet_ke(&self, id: &str) -> Result<Vec<Value>, Loi>;                  // chia-se (GET)
    pub async fn quyen_tao(&self, id: &str, than: &Value, gui_thu: bool) -> Result<Value, Loi>;   // chia-se (POST)
    pub async fn quyen_bo(&self, id: &str, quyen_id: &str) -> Result<(), Loi>;               // chia-se (DELETE)
    /// ≤ 5 MB multipart một lần; lớn hơn: phiên nối tiếp, khối 8 MB, đứt thì hỏi vị trí (PUT bytes */tổng), phiên hết hạn (404/410)
    /// thì mở phiên mới; `phien` + `luu_phien` để tải tiếp sau khi tiến trình chết. xlsx + mimeType Sheet = đổi sang Google Sheet.
    pub async fn tai_len(&self, nguon: Nguon<'_>, metadata: &Value, file_id: Option<&str>, mime: Option<&str>, fields: &str,
                         phien: Option<String>, luu_phien: &(dyn Fn(&str) + Sync), tien_do: Option<&(dyn Fn(u64, u64) + Sync)>)
                         -> Result<Value, Loi>;
    /// Về `<đích>.part` + `.part.json` (version, md5) để nối tiếp bằng Range; xong kiểm sha256 (nếu có) rồi đổi tên.
    /// `xuat_mime`: Sheet → xlsx (files.export).
    pub async fn tai_ve(&self, id: &str, dich: &Path, sha256: Option<&str>, xuat_mime: Option<&str>) -> Result<(), Loi>;
}

// --- thu_lai.rs: như drive_rest._goi
pub struct ThuLai { pub so_lan: u32 /* 8 */, pub tran: Duration /* 64 s */, pub ngu: fn(Duration) -> BoxFuture<'static, ()> }
// thử lại khi 429 / 5xx / 403 rateLimitExceeded|userRateLimitExceeded / lỗi mạng; chờ Retry-After hoặc 2ⁿ + ngẫu nhiên ≤ tran.
// Giới hạn tốc độ: Semaphore `so_luong` trong Https (hạn mức mặc định của Drive cỡ hàng nghìn lượt / phút — dự án dùng xa dưới mức đó, không cần
// thùng token; 429 đã có thử lại).

// --- sheets.rs (sau, khi cần): values.get / values.update / values.batchUpdate, spreadsheets.batchUpdate
```

**Kế hoạch** (mỗi bước một PR, bản Python là chuẩn, tuyến mới mặc định về Python bằng công tắc như các tuyến ghi khác):

1. Crate `google`: `Https`, `Loi`, `ThuLai`, `TokenTep`, `KiemIdToken` + máy chủ Google giả cho test (`Goc` trỏ `http://127.0.0.1`). Thêm vào `[workspace.dependencies]`: `rustls` (tắt mặc định), `rustls-graviola`, `webpki-roots`; `reqwest` ở crate `google` bật `rustls-no-provider` + `http2` (llm_ocr vẫn không TLS tới khi chuyển). **Đã làm** 25/11/2026: [`rust/crates/google`](../../crates/google) (mục *Gọi Google* của [rust/README.md](../../README.md)).
2. Đăng nhập Google trong cửa Rust (`POST /dang-nhap/google`): so hai bản trên ID token giả ký bằng khóa thử (máy chủ JWK giả).
3. `Drive` phần siêu dữ liệu + quyền → `chia-se` (sổ theo dõi, phân loại) và `muc-luc`.
4. Tải lên / tải về → `google-sheet`, đồng bộ Sheet 5 phút, kho tệp `kho_drive dong-bo`.
5. `van_hanh`: thay `http.rs` (curl) bằng crate `google` cho Drive / OAuth; ntfy / Healthchecks / kiểm `https://<tên miền>` dùng chung `Https`. Bộ so `test_van_hanh_rust.py` so cả yêu cầu HTTP — chấp nhận khác header `User-Agent` / thứ tự header (ghi vào "Khác đã biết"). Hạn chứng thư lấy từ chứng thư rustls nhận được, bỏ `openssl s_client`.
6. `llm_ocr` dùng `Https` cho `base_url` https://; Sheets v4 khi có việc cần.

Ước lượng: bước 1–2 khoảng 2–3 ngày, 3–4 khoảng 3–4 ngày, 5–6 khoảng 2 ngày (phần lớn là bộ so hai bản).

## 4. Đã chốt và việc còn lại

1. **Nhà cung cấp mật mã — đã chốt graviola.** Đường lùi nếu graviola hỏng: rustcrypto (một dòng) rồi tới `curl`. Ghim bản, theo dõi RustSec; `rust kiem` của `van_hanh` bắt tay thử tới `oauth2.googleapis.com`.
2. **Gốc tin cậy — đã chốt nhúng `webpki-roots`** (mọi máy như nhau; nâng crate khi Mozilla đổi gốc).
3. **Kế hoạch:** câu TLS cuối `rust/README.md` đã sửa theo quyết định này; dòng "requests, google-auth → reqwest, yup-oauth2" của `docs/ke-hoach-rust.md` mục 4 (yup-oauth2 mặc định bật `ring` — dựng mã C) để phiên chính sửa thành "reqwest + rustls + graviola, crate `google` tự viết".
4. Lượt chạy thật trên Oracle (chỉ bắt tay tới Google, không token): khi bắt đầu bước 1, chép nhị phân ARM64 lên chạy `thu-nghiem-https --nha graviola` một lần để có số đo ARM64 (graviola dò tính năng CPU lúc chạy).
