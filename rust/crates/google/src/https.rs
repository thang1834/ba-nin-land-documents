//! Trình gọi HTTPS dùng chung: `reqwest` trên rustls + graviola + gốc Mozilla nhúng (`webpki-roots`), ALPN h2 / http/1.1, giữ kết
//! nối, trần số lượt gọi đồng thời. Hết giờ như `requests(timeout=(kết nối, đọc))`: `doc` là thời gian chờ tối đa giữa hai lần nhận
//! byte, không phải hạn cả lượt.

use std::sync::Arc;
use std::time::Duration;

use reqwest::header::{HeaderMap, HeaderName, HeaderValue};
use tokio::sync::Semaphore;

use crate::loi::{KieuMang, Loi};
use crate::token::NguonToken;

pub use reqwest::Method;

/// Trần thân trả về đọc trọn vào RAM qua [`Https::gui`] (#1029): mọi lượt qua đây là JSON token / siêu dữ liệu Drive /
/// danh sách tệp / sheet TDP tải về (vài MB) — tệp lớn thật đi [`Https::gui_tep`] ghi thẳng ra đĩa. 16 MiB rộng hơn nhu
/// cầu thật nhiều lần mà máy chủ / đường truyền hỏng phình thân không nạp trọn vào RAM; vượt trần → lỗi mạng đã nhận
/// header, nơi gọi nhường bản Python / báo lỗi như đứt giữa thân, không đổi câu lỗi người dùng thấy ở tuyến thường.
pub const TRAN_THAN: usize = 16 * 1024 * 1024;

/// URL gốc của từng máy Google (không có `/` cuối). Test trỏ cả bốn về máy chủ giả `http://127.0.0.1:<cổng>`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Goc {
    /// `https://oauth2.googleapis.com` — làm mới token (`/token`).
    pub oauth2: String,
    /// `https://www.googleapis.com` — Drive v3 (`/drive/v3`), khóa ký ID token (`/oauth2/v3/certs`).
    pub www: String,
    /// `https://www.googleapis.com` — tải lên Drive (`/upload/drive/v3`).
    pub upload: String,
    /// `https://sheets.googleapis.com`.
    pub sheets: String,
}

impl Goc {
    pub fn google() -> Self {
        Goc {
            oauth2: "https://oauth2.googleapis.com".into(),
            www: "https://www.googleapis.com".into(),
            upload: "https://www.googleapis.com".into(),
            sheets: "https://sheets.googleapis.com".into(),
        }
    }

    /// Mọi máy về một gốc (máy chủ Google giả của test).
    pub fn mot_cho(goc: &str) -> Self {
        let g = goc.trim_end_matches('/').to_string();
        Goc {
            oauth2: g.clone(),
            www: g.clone(),
            upload: g.clone(),
            sheets: g,
        }
    }
}

/// Biến chỉ để thử: trỏ mọi lời gọi Google về máy chủ giả — nhận đúng `http://127.0.0.1:<cổng>` / `http://localhost:<cổng>` (token
/// không bao giờ đi ra ngoài máy).
pub const BIEN_GOOGLE_THU: &str = "BANIN_GOOGLE_GOC_THU";

impl Goc {
    /// Gốc các lời gọi Google: thật, hay máy chủ giả của test ([`BIEN_GOOGLE_THU`]); giá trị lạ → lỗi (người gọi nhường bản Python).
    /// Dùng chung cho `kho_drive` và `banin dang-nhap-drive`.
    pub fn tu_bien() -> Result<Self, &'static str> {
        match std::env::var(BIEN_GOOGLE_THU) {
            Err(_) => Ok(Goc::google()),
            Ok(g) => {
                if la_may_gia(&g) {
                    Ok(Goc::mot_cho(&g))
                } else {
                    Err("BANIN_GOOGLE_GOC_THU không phải http://127.0.0.1:<cổng>")
                }
            }
        }
    }
}

/// `http://127.0.0.1:<cổng>` / `http://localhost:<cổng>` (có thể thêm `/` cuối) — máy chủ giả của test, không ra ngoài máy.
pub fn la_may_gia(g: &str) -> bool {
    let sau = g
        .strip_prefix("http://127.0.0.1:")
        .or_else(|| g.strip_prefix("http://localhost:"))
        .map(|s| s.trim_end_matches('/'));
    matches!(sau, Some(c) if !c.is_empty() && c.bytes().all(|b| b.is_ascii_digit()))
}

/// Chỉ gửi qua HTTPS; ngoại lệ duy nhất là máy chủ giả của test trên chính máy này
/// (`http://127.0.0.1:<cổng>/…` / `http://localhost:<cổng>/…`, cùng guard [`la_may_gia`]).
/// Chặn ở điểm gửi để token/dữ liệu không bao giờ đi dạng cleartext ra ngoài máy,
/// kể cả khi nơi gọi ghép URL sai (CodeQL cleartext transmission).
fn kiem_url(url: &str) -> Result<(), Loi> {
    if url.starts_with("https://") {
        return Ok(());
    }
    let goc = url.split(['/', '?', '#']).take(3).collect::<Vec<_>>().join("/");
    if la_may_gia(&goc) {
        return Ok(());
    }
    Err(Loi::CauHinh(format!("từ chối gửi cleartext tới URL không phải https: {url}")))
}

impl Default for Goc {
    fn default() -> Self {
        Goc::google()
    }
}

#[derive(Debug, Clone)]
pub struct CauHinh {
    /// Hết giờ kết nối (gồm bắt tay TLS) — `drive_rest.TIMEOUT[0]` = 10 giây.
    pub ket_noi: Duration,
    /// Hết giờ chờ byte — `drive_rest.TIMEOUT[1]` = 120 giây.
    pub doc: Duration,
    pub goc: Goc,
    /// Trần lượt gọi đồng thời (kho tệp đang 6 luồng — `trung_tam/kho_drive.SO_LUONG`).
    pub so_luong: usize,
}

impl Default for CauHinh {
    fn default() -> Self {
        CauHinh {
            ket_noi: Duration::from_secs(10),
            doc: Duration::from_secs(120),
            goc: Goc::google(),
            so_luong: 6,
        }
    }
}

/// Một yêu cầu HTTP. `Clone` để gửi lại (sau 401, khi thử lại).
#[derive(Debug, Clone)]
pub struct YeuCau {
    pub phuong_thuc: Method,
    pub url: String,
    pub header: Vec<(String, String)>,
    pub than: Vec<u8>,
}

impl YeuCau {
    pub fn moi(phuong_thuc: Method, url: impl Into<String>) -> Self {
        YeuCau {
            phuong_thuc,
            url: url.into(),
            header: Vec::new(),
            than: Vec::new(),
        }
    }

    pub fn get(url: impl Into<String>) -> Self {
        YeuCau::moi(Method::GET, url)
    }

    pub fn post(url: impl Into<String>) -> Self {
        YeuCau::moi(Method::POST, url)
    }

    pub fn header(mut self, ten: impl Into<String>, gia_tri: impl Into<String>) -> Self {
        self.header.push((ten.into(), gia_tri.into()));
        self
    }

    /// Thêm tham số truy vấn (mã hóa như `requests(params=...)`: dấu cách thành `+`).
    pub fn query<'a>(mut self, cap: impl IntoIterator<Item = (&'a str, &'a str)>) -> Self {
        let mut ma = form_urlencoded::Serializer::new(String::new());
        for (k, v) in cap {
            ma.append_pair(k, v);
        }
        let ma = ma.finish();
        if !ma.is_empty() {
            self.url.push(if self.url.contains('?') { '&' } else { '?' });
            self.url.push_str(&ma);
        }
        self
    }

    pub fn than(mut self, kieu: &str, than: Vec<u8>) -> Self {
        self.header.retain(|(k, _)| !k.eq_ignore_ascii_case("content-type"));
        self.header.push(("Content-Type".into(), kieu.into()));
        self.than = than;
        self
    }

    pub fn json(self, gia_tri: &serde_json::Value) -> Self {
        let than = gia_tri.to_string().into_bytes();
        self.than("application/json", than)
    }

    /// Thân `application/x-www-form-urlencoded` (như `urllib.parse.urlencode`).
    pub fn form<'a>(self, cap: impl IntoIterator<Item = (&'a str, &'a str)>) -> Self {
        let mut ma = form_urlencoded::Serializer::new(String::new());
        for (k, v) in cap {
            ma.append_pair(k, v);
        }
        let than = ma.finish().into_bytes();
        self.than("application/x-www-form-urlencoded", than)
    }
}

#[derive(Debug, Clone)]
pub struct PhanHoi {
    pub ma: u16,
    pub header: HeaderMap,
    pub than: Vec<u8>,
}

impl PhanHoi {
    pub fn header_chu(&self, ten: &str) -> Option<&str> {
        self.header.get(ten).and_then(|v| v.to_str().ok())
    }

    /// Thân dạng chữ (byte sai UTF-8 thay bằng U+FFFD).
    pub fn chu(&self) -> String {
        String::from_utf8_lossy(&self.than).into_owned()
    }

    pub fn json(&self) -> Result<serde_json::Value, Loi> {
        serde_json::from_slice(&self.than).map_err(|e| Loi::Json(format!("thân trả về không phải JSON ({e})")))
    }
}

/// Cấu hình TLS: TLS 1.2 + 1.3 (mặc định an toàn của rustls), nhà cung cấp mật mã graviola, gốc Mozilla nhúng, ALPN h2 rồi http/1.1.
pub fn cau_hinh_tls() -> Result<rustls::ClientConfig, Loi> {
    if !graviola::util::is_cpu_supported() {
        return Err(Loi::CauHinh(
            "CPU máy này thiếu tính năng graviola cần (aarch64: aes pmull sha2 neon) — không gọi HTTPS được".into(),
        ));
    }
    let goc = rustls::RootCertStore {
        roots: webpki_roots::TLS_SERVER_ROOTS.to_vec(),
    };
    let mut cfg = rustls::ClientConfig::builder_with_provider(Arc::new(rustls_graviola::default_provider()))
        .with_safe_default_protocol_versions()
        .map_err(|e| Loi::CauHinh(format!("cấu hình TLS hỏng: {e}")))?
        .with_root_certificates(goc)
        .with_no_client_auth();
    cfg.alpn_protocols = vec![b"h2".to_vec(), b"http/1.1".to_vec()];
    Ok(cfg)
}

/// Trình gọi HTTPS; `Clone` rẻ (dùng chung một bể kết nối và một trần lượt gọi).
#[derive(Clone)]
pub struct Https {
    kh: reqwest::Client,
    goc: Arc<Goc>,
    cho_luot: Arc<Semaphore>,
}

impl Https {
    pub fn moi(c: CauHinh) -> Result<Self, Loi> {
        let kh = reqwest::Client::builder()
            .tls_backend_preconfigured(cau_hinh_tls()?)
            .connect_timeout(c.ket_noi)
            .read_timeout(c.doc)
            .build()
            .map_err(|e| Loi::CauHinh(format!("không dựng được trình gọi HTTPS: {}", chuoi_loi(&e))))?;
        Ok(Https {
            kh,
            goc: Arc::new(c.goc),
            cho_luot: Arc::new(Semaphore::new(c.so_luong.max(1))),
        })
    }

    pub fn goc(&self) -> &Goc {
        &self.goc
    }

    /// Gửi một lượt, đọc hết thân vào RAM nhưng có trần [`TRAN_THAN`] (#1029). Mã lỗi HTTP không phải `Err` (người gọi tự xét, như `requests`).
    /// Tệp lớn đi [`Https::gui_tep`] (ghi thẳng ra đĩa), không qua đây.
    pub async fn gui(&self, y: YeuCau) -> Result<PhanHoi, Loi> {
        kiem_url(&y.url)?;
        let _luot = self
            .cho_luot
            .acquire()
            .await
            .map_err(|_| Loi::CauHinh("trình gọi HTTPS đã đóng".into()))?;
        let mut header = HeaderMap::new();
        for (k, v) in &y.header {
            let ten = HeaderName::from_bytes(k.as_bytes()).map_err(|_| Loi::CauHinh(format!("tên header sai: {k}")))?;
            let gia_tri = HeaderValue::from_str(v).map_err(|_| Loi::CauHinh(format!("giá trị header {k} sai")))?;
            header.append(ten, gia_tri);
        }
        let mut rb = self.kh.request(y.phuong_thuc, &y.url).headers(header);
        if !y.than.is_empty() {
            rb = rb.body(y.than);
        }
        let mut r = rb.send().await.map_err(|e| loi_mang(&e, false))?;
        let ma = r.status().as_u16();
        let header = r.headers().clone();
        // #1029: đếm byte thực theo khúc, không xét Content-Length (khai nhỏ / chunked không khai vẫn bị chặn);
        // vượt trần dừng đọc ngay, không nạp trọn thân phình vào RAM. Đã nhận header nên lỗi mang da_nhan_header
        // như đứt giữa thân — nơi gọi không thử lại lượt đã tới máy chủ.
        let mut than = Vec::new();
        while let Some(khuc) = r.chunk().await.map_err(|e| loi_mang(&e, true))? {
            if than.len() + khuc.len() > TRAN_THAN {
                return Err(Loi::Mang {
                    kieu: KieuMang::ConnectionError,
                    chi_tiet: format!("thân trả về vượt trần {} MiB (#1029)", TRAN_THAN / 1024 / 1024),
                    da_nhan_header: true,
                });
            }
            than.extend_from_slice(&khuc);
        }
        Ok(PhanHoi { ma, header, than })
    }

    /// Như [`Https::gui`] nhưng thân trả về ghi thẳng vào tệp `dich` (tạo mới / ghi đè) theo từng khúc — tải tệp lớn không giữ cả tệp
    /// trong bộ nhớ. `PhanHoi::than` trống. Đứt giữa lúc nhận thân (đã có header) → `Ok((phản hồi, true))`, phần đã nhận nằm trong tệp.
    pub async fn gui_tep(&self, y: YeuCau, dich: &std::path::Path) -> Result<(PhanHoi, bool), Loi> {
        use tokio::io::AsyncWriteExt;
        kiem_url(&y.url)?;
        let _luot = self
            .cho_luot
            .acquire()
            .await
            .map_err(|_| Loi::CauHinh("trình gọi HTTPS đã đóng".into()))?;
        let mut header = HeaderMap::new();
        for (k, v) in &y.header {
            let ten = HeaderName::from_bytes(k.as_bytes()).map_err(|_| Loi::CauHinh(format!("tên header sai: {k}")))?;
            let gia_tri = HeaderValue::from_str(v).map_err(|_| Loi::CauHinh(format!("giá trị header {k} sai")))?;
            header.append(ten, gia_tri);
        }
        let mut rb = self.kh.request(y.phuong_thuc, &y.url).headers(header);
        if !y.than.is_empty() {
            rb = rb.body(y.than);
        }
        let mut r = rb.send().await.map_err(|e| loi_mang(&e, false))?;
        let ma = r.status().as_u16();
        let header = r.headers().clone();
        let mut f = tokio::fs::File::create(dich).await?;
        let mut dut = false;
        loop {
            match r.chunk().await {
                Ok(Some(k)) => f.write_all(&k).await?,
                Ok(None) => break,
                Err(_) => {
                    dut = true;
                    break;
                }
            }
        }
        f.flush().await?;
        Ok((
            PhanHoi {
                ma,
                header,
                than: Vec::new(),
            },
            dut,
        ))
    }

    /// [`Https::gui_tep`] kèm token, làm mới khi 401 như [`Https::gui_token`].
    pub async fn gui_token_tep<T: NguonToken>(&self, nguon: &T, y: YeuCau, dich: &std::path::Path) -> Result<(PhanHoi, bool), Loi> {
        const SO_LAN_LAM_MOI: u32 = 2;
        let mut token = nguon.token(None).await?;
        let mut lan = 0;
        loop {
            let (p, dut) = self
                .gui_tep(y.clone().header("Authorization", format!("Bearer {token}")), dich)
                .await?;
            if p.ma != 401 || lan >= SO_LAN_LAM_MOI {
                return Ok((p, dut));
            }
            lan += 1;
            token = nguon.token(Some(&token)).await?;
        }
    }

    /// Gửi kèm `Authorization: Bearer` (= `AuthorizedSession.request`): token còn hạn thì dùng, không thì làm mới trước; 401 thì làm
    /// mới rồi gửi lại, tối đa 2 lần (`DEFAULT_MAX_REFRESH_ATTEMPTS`). Lần cuối vẫn 401 thì trả phản hồi 401.
    pub async fn gui_token<T: NguonToken>(&self, nguon: &T, y: YeuCau) -> Result<PhanHoi, Loi> {
        const SO_LAN_LAM_MOI: u32 = 2;
        let mut token = nguon.token(None).await?;
        let mut lan = 0;
        loop {
            let p = self.gui(y.clone().header("Authorization", format!("Bearer {token}"))).await?;
            if p.ma != 401 || lan >= SO_LAN_LAM_MOI {
                return Ok(p);
            }
            lan += 1;
            token = nguon.token(Some(&token)).await?;
        }
    }
}

/// Câu lỗi kèm mọi nguyên nhân (reqwest gói lỗi hyper / rustls / io nhiều lớp).
fn chuoi_loi(e: &(dyn std::error::Error + 'static)) -> String {
    let mut cau = e.to_string();
    let mut nguon = e.source();
    while let Some(n) = nguon {
        let s = n.to_string();
        if !cau.contains(&s) {
            cau.push_str(": ");
            cau.push_str(&s);
        }
        nguon = n.source();
    }
    cau
}

/// Có lỗi rustls trong chuỗi nguyên nhân (bắt tay / chứng thư) — `io::Error` giấu lỗi bên trong khỏi `source()` (có khi lồng hai lớp
/// `io::Error`) nên xét riêng.
fn la_loi_tls(e: &(dyn std::error::Error + 'static)) -> bool {
    if e.downcast_ref::<rustls::Error>().is_some() {
        return true;
    }
    if let Some(io) = e.downcast_ref::<std::io::Error>()
        && let Some(trong) = io.get_ref()
        && la_loi_tls(trong)
    {
        return true;
    }
    e.source().is_some_and(la_loi_tls)
}

fn loi_mang(e: &reqwest::Error, da_nhan_header: bool) -> Loi {
    let kieu = if la_loi_tls(e) {
        KieuMang::SSLError
    } else if e.is_timeout() && e.is_connect() {
        KieuMang::ConnectTimeout
    } else if e.is_timeout() {
        KieuMang::ReadTimeout
    } else {
        KieuMang::ConnectionError
    };
    Loi::Mang {
        kieu,
        chi_tiet: chuoi_loi(e),
        da_nhan_header,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn query_ma_hoa_nhu_requests() {
        let y = YeuCau::get("http://x/a").query([("q", "name = 'a b'"), ("fields", "id,name")]);
        assert_eq!(y.url, "http://x/a?q=name+%3D+%27a+b%27&fields=id%2Cname");
        let y = YeuCau::get("http://x/a?x=1").query([("y", "2")]);
        assert_eq!(y.url, "http://x/a?x=1&y=2");
        let y = YeuCau::get("http://x/a").query([]);
        assert_eq!(y.url, "http://x/a");
    }

    #[test]
    fn form_thay_content_type() {
        let y = YeuCau::post("http://x")
            .header("content-type", "text/plain")
            .form([("a", "1 2"), ("b", "&")]);
        assert_eq!(y.than, b"a=1+2&b=%26");
        assert_eq!(
            y.header,
            vec![("Content-Type".to_string(), "application/x-www-form-urlencoded".to_string())]
        );
    }

    #[test]
    fn goc_mot_cho_bo_gach_cuoi() {
        let g = Goc::mot_cho("http://127.0.0.1:9/");
        assert_eq!(g.oauth2, "http://127.0.0.1:9");
        assert_eq!(g.sheets, "http://127.0.0.1:9");
    }

    #[test]
    fn dung_duoc_cau_hinh_tls() {
        let cfg = cau_hinh_tls().unwrap();
        assert_eq!(cfg.alpn_protocols, vec![b"h2".to_vec(), b"http/1.1".to_vec()]);
        assert!(Https::moi(CauHinh::default()).is_ok());
    }
}
