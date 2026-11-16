//! Đăng nhập máy chủ trung tâm bằng Gmail (docs/app-windows.md mục 5b, docs/may-chu-trung-tam.md mục 5b).
//!
//! 1. App mở trình duyệt hệ thống tới trang đồng ý của Google (OAuth cho app cài đặt: PKCE S256 + `state` ngẫu nhiên,
//!    `redirect_uri` = http://127.0.0.1:<cổng ngẫu nhiên> do chính app nghe).
//! 2. Google chuyển trình duyệt về cổng đó kèm `code`; app chỉ nhận yêu cầu GET / mang đúng `state` (yêu cầu khác — favicon, chương
//!    trình khác trên máy dò cổng — bị bỏ qua, app chờ tiếp), tối đa 5 phút, hủy được.
//! 3. App đổi `code` + `code_verifier` lấy ID token ở Google, gửi ID token lên máy chủ trung tâm; máy chủ kiểm lại với Google rồi cấp
//!    PHIÊN. Phiên vào kho bí mật của hệ điều hành (phien.rs) — không sang cửa sổ vỏ, không ghi file. Riêng cửa sổ giao diện
//!    (trang của máy chủ giao diện trên máy) lấy được phiên qua lệnh `phien_trung_tam` để gọi thẳng máy chủ trung tâm (mục 5c).
//!
//! Mọi lỗi trả về giao diện là một câu tiếng Việt; câu của máy chủ trung tâm (`loi` trong thân JSON) hiện nguyên văn.

use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use base64::Engine;
use rand::RngCore;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use tauri::{AppHandle, State, Url};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_store::StoreExt;

use crate::giao_dien::chuan_dia_chi;
use crate::phien;

const HAN_CHO: Duration = Duration::from_secs(300);
const HAN_GOI: Duration = Duration::from_secs(15);
const HEADER_BAN: &str = "X-BaNin-Ban";
/// File cài đặt của cửa sổ vỏ (vo_app/src/tauri.ts) — địa chỉ máy chủ trung tâm nằm ở khóa `mayChu`.
const TEP_CAI_DAT: &str = "cai_dat.json";
const LOAI_THIET_BI: &str = if cfg!(windows) { "windows" } else if cfg!(target_os = "macos") { "mac" } else { "khac" };
const CHUA_CO_MAY_CHU: &str = "Chưa nhập địa chỉ máy chủ trung tâm — nhập ở thẻ Cài đặt rồi bấm Lưu.";
const MAT_KET_NOI: &str = "Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.";

pub struct Google {
    pub client_id: String,
    pub client_secret: String,
    pub trang_dong_y: String,
    pub trang_doi_ma: String,
}

impl Google {
    /// Client OAuth Desktop gắn vào app lúc dựng (build.rs).
    pub fn that() -> Result<Self, String> {
        let client_id = env!("BANIN_GOOGLE_CLIENT_ID");
        if client_id.is_empty() {
            return Err("Bản app này chưa cấu hình đăng nhập Google — báo quản trị dựng lại app.".into());
        }
        Ok(Google {
            client_id: client_id.into(),
            client_secret: env!("BANIN_GOOGLE_CLIENT_SECRET").into(),
            trang_dong_y: "https://accounts.google.com/o/oauth2/v2/auth".into(),
            trang_doi_ma: "https://oauth2.googleapis.com/token".into(),
        })
    }
}

/// Đang có một lượt đăng nhập chờ ở trình duyệt hay không, và cờ hủy của lượt đó.
#[derive(Default)]
pub struct TrangThai {
    dang: AtomicBool,
    huy: AtomicBool,
}

// ------------------------------------------------------------------------------------------------------------ phần thuần
/// `so_byte` byte ngẫu nhiên của hệ điều hành → base64url không đệm (32 byte → 43 ký tự, đúng khoảng 43–128 của RFC 7636).
pub fn chuoi_ngau_nhien(so_byte: usize) -> String {
    let mut b = vec![0u8; so_byte];
    rand::rngs::OsRng.fill_bytes(&mut b);
    URL_SAFE_NO_PAD.encode(b)
}

/// code_challenge của PKCE S256: base64url(sha256(code_verifier)).
pub fn thach_thuc(code_verifier: &str) -> String {
    URL_SAFE_NO_PAD.encode(Sha256::digest(code_verifier.as_bytes()))
}

pub fn url_dong_y(g: &Google, redirect: &str, state: &str, thach: &str) -> String {
    Url::parse_with_params(
        &g.trang_dong_y,
        &[
            ("client_id", g.client_id.as_str()),
            ("redirect_uri", redirect),
            ("response_type", "code"),
            ("scope", "openid email profile"),
            ("state", state),
            ("code_challenge", thach),
            ("code_challenge_method", "S256"),
            ("prompt", "select_account"),
        ],
    )
    .expect("địa chỉ trang đồng ý hợp lệ")
    .into()
}

#[derive(Debug, PartialEq)]
pub enum YeuCau {
    Ma(String),
    TuChoi,
    BoQua,
}

/// Dòng đầu của yêu cầu HTTP tới cổng chờ. Chỉ `GET /?…` mang đúng `state` mới được xét; còn lại bỏ qua (không làm hỏng lượt đang chờ).
pub fn doc_yeu_cau(dong_dau: &str, state: &str) -> YeuCau {
    let mut phan = dong_dau.split_whitespace();
    let (Some("GET"), Some(dich)) = (phan.next(), phan.next()) else { return YeuCau::BoQua };
    let Ok(url) = Url::parse(&format!("http://127.0.0.1{dich}")) else { return YeuCau::BoQua };
    if url.path() != "/" {
        return YeuCau::BoQua;
    }
    let lay = |ten: &str| url.query_pairs().find(|(k, _)| k == ten).map(|(_, v)| v.into_owned());
    if lay("state").as_deref() != Some(state) {
        return YeuCau::BoQua;
    }
    if lay("error").is_some() {
        return YeuCau::TuChoi;
    }
    match lay("code") {
        Some(ma) if !ma.is_empty() => YeuCau::Ma(ma),
        _ => YeuCau::BoQua,
    }
}

/// "0.1.0" → 100, "1.2.3" → 10203: mã số bản gửi máy chủ (X-BaNin-Ban) để máy chủ chặn bản cũ.
pub fn ma_ban_tu(ban: &str) -> u32 {
    let mut so = ban.split('.').map(|x| x.parse::<u32>().unwrap_or(0));
    so.next().unwrap_or(0) * 10_000 + so.next().unwrap_or(0) * 100 + so.next().unwrap_or(0)
}

pub(crate) fn ma_ban() -> String {
    ma_ban_tu(env!("CARGO_PKG_VERSION")).to_string()
}

fn ten_may() -> String {
    std::env::var("COMPUTERNAME").or_else(|_| std::env::var("HOSTNAME")).ok().filter(|t| !t.trim().is_empty()).unwrap_or_else(|| "Máy tính".into())
}

// ------------------------------------------------------------------------------------------------------------ chờ Google gọi về
fn tra_trang(luong: &mut TcpStream, ma: &str, tieu_de: &str, cau: &str) {
    let than = format!(
        "<!doctype html><html lang=\"vi\"><meta charset=\"utf-8\"><title>Bá Nin</title>\
         <body style=\"font-family:system-ui,sans-serif;max-width:32rem;margin:18vh auto;padding:0 1rem;color:#0d0d0d\">\
         <h1 style=\"font-size:1.25rem\">{tieu_de}</h1><p style=\"color:#5d5d5d\">{cau}</p></body></html>"
    );
    let _ = write!(
        luong,
        "HTTP/1.1 {ma}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n{than}",
        than.len()
    );
    let _ = luong.flush();
}

/// Chờ trình duyệt gọi về cổng đang nghe → `code`. Hủy / quá hạn / người dùng từ chối → câu lỗi.
pub fn cho_ma(cong: &TcpListener, state: &str, huy: &AtomicBool, han: Duration) -> Result<String, String> {
    cong.set_nonblocking(true).map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?;
    let het = Instant::now() + han;
    loop {
        if huy.load(Ordering::SeqCst) {
            return Err("Đã hủy đăng nhập.".into());
        }
        if Instant::now() >= het {
            return Err("Hết thời gian chờ đăng nhập — bấm Đăng nhập để làm lại.".into());
        }
        let Ok((mut luong, _)) = cong.accept() else {
            std::thread::sleep(Duration::from_millis(120));
            continue;
        };
        let _ = luong.set_nonblocking(false);
        let _ = luong.set_read_timeout(Some(Duration::from_secs(3)));
        let mut dong_dau = String::new();
        if BufReader::new(&luong).read_line(&mut dong_dau).is_err() {
            continue;
        }
        match doc_yeu_cau(&dong_dau, state) {
            YeuCau::Ma(ma) => {
                tra_trang(&mut luong, "200 OK", "Đã đăng nhập", "Quay lại app Bá Nin. Có thể đóng thẻ này.");
                return Ok(ma);
            }
            YeuCau::TuChoi => {
                tra_trang(&mut luong, "200 OK", "Chưa đăng nhập", "Bạn chưa cho phép ở trang Google. Quay lại app Bá Nin và bấm Đăng nhập để thử lại.");
                return Err("Bạn chưa cho phép đăng nhập ở trang Google — bấm Đăng nhập để thử lại.".into());
            }
            YeuCau::BoQua => tra_trang(&mut luong, "404 Not Found", "Không có gì ở đây", ""),
        }
    }
}

pub(crate) fn khach() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout(HAN_GOI).build()
}

/// Đổi `code` lấy ID token ở Google.
fn doi_ma(g: &Google, ma: &str, code_verifier: &str, redirect: &str) -> Result<String, String> {
    let tra = khach().post(&g.trang_doi_ma).send_form(&[
        ("grant_type", "authorization_code"),
        ("code", ma),
        ("code_verifier", code_verifier),
        ("client_id", &g.client_id),
        ("client_secret", &g.client_secret),
        ("redirect_uri", redirect),
    ]);
    let than = match tra {
        Ok(r) => r.into_string().unwrap_or_default(),
        Err(ureq::Error::Status(ma_http, r)) => {
            eprintln!("[vo] Google từ chối đổi mã ({ma_http}): {}", r.into_string().unwrap_or_default());
            return Err("Google từ chối lượt đăng nhập này — bấm Đăng nhập để làm lại.".into());
        }
        Err(e) => {
            eprintln!("[vo] không gọi được Google: {e}");
            return Err("Không kết nối được Google — kiểm tra mạng rồi thử lại.".into());
        }
    };
    serde_json::from_str::<Value>(&than)
        .ok()
        .and_then(|v| v["id_token"].as_str().map(str::to_string))
        .ok_or_else(|| "Google không trả thông tin đăng nhập — thử lại.".to_string())
}

/// Cả lượt với Google → ID token. `mo_trinh_duyet` nhận địa chỉ trang đồng ý (test thay bằng hàm giả đóng vai trình duyệt).
pub fn dang_nhap_google(g: &Google, mo_trinh_duyet: impl FnOnce(&str) -> Result<(), String>, huy: &AtomicBool, han: Duration) -> Result<String, String> {
    let cong = TcpListener::bind(("127.0.0.1", 0)).map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?;
    let so_cong = cong.local_addr().map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?.port();
    let redirect = format!("http://127.0.0.1:{so_cong}");
    let (code_verifier, state) = (chuoi_ngau_nhien(32), chuoi_ngau_nhien(24));
    mo_trinh_duyet(&url_dong_y(g, &redirect, &state, &thach_thuc(&code_verifier)))?;
    let ma = cho_ma(&cong, &state, huy, han)?;
    doi_ma(g, &ma, &code_verifier, &redirect)
}

// ------------------------------------------------------------------------------------------------------------ máy chủ trung tâm
/// Lỗi của ureq → (mã HTTP nếu máy chủ có trả lời, mã máy `ma`, câu cho người dùng — câu `loi` của máy chủ nếu có).
pub(crate) fn loi_may_chu(e: ureq::Error) -> (Option<u16>, String, String) {
    match e {
        ureq::Error::Status(ma_http, r) => {
            let than: Value = serde_json::from_str(&r.into_string().unwrap_or_default()).unwrap_or(Value::Null);
            let cau = than["loi"].as_str().map(str::to_string).unwrap_or_else(|| format!("Máy chủ trung tâm báo lỗi (mã {ma_http}) — thử lại sau."));
            (Some(ma_http), than["ma"].as_str().unwrap_or_default().to_string(), cau)
        }
        e => {
            eprintln!("[vo] không gọi được máy chủ trung tâm: {e}");
            (None, String::new(), MAT_KET_NOI.to_string())
        }
    }
}

fn doc_json(r: ureq::Response) -> Result<Value, String> {
    serde_json::from_str(&r.into_string().unwrap_or_default()).map_err(|_| "Máy chủ trung tâm trả lời không đọc được — thử lại sau.".to_string())
}

/// Gửi ID token lên máy chủ trung tâm → thân trả lời (`phien`, `thiet_bi_id`, `nguoi`…).
pub fn gui_dang_nhap(may_chu: &str, id_token: &str, thiet_bi_id: Option<i64>) -> Result<Value, String> {
    let mut than = json!({ "id_token": id_token, "thiet_bi": { "ten": ten_may(), "loai": LOAI_THIET_BI } });
    if let Some(id) = thiet_bi_id {
        than["thiet_bi_id"] = json!(id);
    }
    khach()
        .post(&format!("{may_chu}/api/v1/dang-nhap/google"))
        .set("Content-Type", "application/json")
        .set(HEADER_BAN, &ma_ban())
        .send_string(&than.to_string())
        .map_err(|e| loi_may_chu(e).2)
        .and_then(doc_json)
}

#[derive(Debug, PartialEq)]
pub enum Toi {
    Co(Value),
    HetPhien,
}

/// GET /api/v1/toi bằng phiên đã lưu. 401 (phiên hết hạn, đã đăng xuất, thiết bị bị thu hồi) → HetPhien; lỗi khác → câu lỗi.
pub fn lay_toi(may_chu: &str, phien: &str) -> Result<Toi, String> {
    match khach().get(&format!("{may_chu}/api/v1/toi")).set("Authorization", &format!("Bearer {phien}")).set(HEADER_BAN, &ma_ban()).call() {
        Ok(r) => doc_json(r).map(Toi::Co),
        Err(e) => match loi_may_chu(e) {
            (Some(401), _, _) => Ok(Toi::HetPhien),
            (_, _, cau) => Err(cau),
        },
    }
}

// ------------------------------------------------------------------------------------------------------------ lệnh của app
pub(crate) fn may_chu_hop_le(may_chu: &str) -> Result<String, String> {
    let dia_chi = chuan_dia_chi(may_chu)?;
    if dia_chi.is_empty() {
        return Err(CHUA_CO_MAY_CHU.into());
    }
    Ok(dia_chi)
}

/// Đăng nhập Gmail → `{thiet_bi_id, nguoi}`. Phiên lưu vào kho bí mật, KHÔNG trả về giao diện.
#[tauri::command(async)]
pub fn dang_nhap(app: AppHandle, tt: State<'_, TrangThai>, may_chu: String, thiet_bi_id: Option<i64>) -> Result<Value, String> {
    let may_chu = may_chu_hop_le(&may_chu)?;
    let google = Google::that()?;
    if tt.dang.swap(true, Ordering::SeqCst) {
        return Err("Đang chờ đăng nhập ở trình duyệt — làm xong ở đó, hoặc bấm Hủy rồi đăng nhập lại.".into());
    }
    tt.huy.store(false, Ordering::SeqCst);
    let ket_qua = (|| {
        let mo = |url: &str| {
            app.opener().open_url(url, None::<&str>).map_err(|e| {
                eprintln!("[vo] không mở được trình duyệt: {e}");
                "Không mở được trình duyệt để đăng nhập.".to_string()
            })
        };
        let id_token = dang_nhap_google(&google, mo, &tt.huy, HAN_CHO)?;
        let tra = gui_dang_nhap(&may_chu, &id_token, thiet_bi_id)?;
        let phien_moi = tra["phien"].as_str().ok_or("Máy chủ trung tâm trả lời thiếu phiên đăng nhập — thử lại sau.")?;
        phien::luu(&may_chu, phien_moi)?;
        Ok(json!({ "thiet_bi_id": tra["thiet_bi_id"], "nguoi": tra["nguoi"] }))
    })();
    tt.dang.store(false, Ordering::SeqCst);
    ket_qua
}

#[tauri::command]
pub fn huy_dang_nhap(tt: State<'_, TrangThai>) {
    tt.huy.store(true, Ordering::SeqCst);
}

/// Người đang đăng nhập (thân của /api/v1/toi) hoặc null khi chưa đăng nhập / phiên đã hết (phiên hết thì xóa khỏi kho bí mật).
#[tauri::command(async)]
pub fn toi(may_chu: String) -> Result<Value, String> {
    let Ok(may_chu) = may_chu_hop_le(&may_chu) else { return Ok(Value::Null) };
    let Some(phien_luu) = phien::doc(&may_chu)? else { return Ok(Value::Null) };
    match lay_toi(&may_chu, &phien_luu)? {
        Toi::Co(v) => Ok(v),
        Toi::HetPhien => {
            phien::xoa(&may_chu);
            Ok(Value::Null)
        }
    }
}

/// Cho BẢN WEB trong cửa sổ app (app 0.7.0 — capabilities/giao-dien.json: chỉ trang /lam-viec/ của máy chủ trung tâm gọi được; trang
/// gói trong app không được cấp lệnh này): `{may_chu, phien, ban}` để bản web dùng phiên của app thay nút Google; null khi chưa đặt máy
/// chủ / chưa đăng nhập. Địa chỉ máy chủ đọc từ file cài đặt của app, không nhận từ trang — trang không đổi được nơi phiên được gửi tới.
#[tauri::command(async)]
pub fn phien_trung_tam(app: AppHandle) -> Result<Value, String> {
    let da_luu = app.store(TEP_CAI_DAT).ok().and_then(|kho| kho.get("mayChu")).and_then(|v| v.as_str().map(str::to_string));
    let Ok(may_chu) = may_chu_hop_le(&da_luu.unwrap_or_default()) else { return Ok(Value::Null) };
    Ok(match phien::doc(&may_chu)? {
        Some(phien_luu) => json!({ "may_chu": may_chu, "phien": phien_luu, "ban": ma_ban() }),
        None => Value::Null,
    })
}

/// Báo máy chủ kết thúc phiên (không tới được máy chủ thì thôi) rồi xóa phiên khỏi kho bí mật.
#[tauri::command(async)]
pub fn dang_xuat(may_chu: String) -> Result<(), String> {
    let may_chu = may_chu_hop_le(&may_chu)?;
    if let Some(phien_luu) = phien::doc(&may_chu)? {
        let _ = khach().post(&format!("{may_chu}/api/v1/dang-xuat")).set("Authorization", &format!("Bearer {phien_luu}")).set(HEADER_BAN, &ma_ban()).call();
    }
    phien::xoa(&may_chu);
    Ok(())
}

#[cfg(test)]
mod kiem {
    use super::*;
    use std::io::Read;
    use std::sync::mpsc;
    use std::thread;

    /// Máy chủ HTTP giả: trả lần lượt các (mã, thân JSON) cho từng kết nối; trả về (địa chỉ gốc, kênh nhận nguyên văn từng yêu cầu).
    fn may_chu_gia(tra: Vec<(u16, &'static str)>) -> (String, mpsc::Receiver<String>) {
        let cong = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let goc = format!("http://127.0.0.1:{}", cong.local_addr().unwrap().port());
        let (gui, nhan) = mpsc::channel();
        thread::spawn(move || {
            for (ma, than) in tra {
                let (mut luong, _) = cong.accept().unwrap();
                let mut du = Vec::new();
                let mut dem = [0u8; 4096];
                loop {
                    let n = luong.read(&mut dem).unwrap();
                    du.extend_from_slice(&dem[..n]);
                    let chu = String::from_utf8_lossy(&du).to_string();
                    if let Some(vt) = chu.find("\r\n\r\n") {
                        let dai = chu.lines().find_map(|d| d.to_ascii_lowercase().strip_prefix("content-length:").map(|x| x.trim().parse::<usize>().unwrap())).unwrap_or(0);
                        if du.len() >= vt + 4 + dai || n == 0 {
                            break;
                        }
                    }
                }
                gui.send(String::from_utf8_lossy(&du).to_string()).unwrap();
                write!(luong, "HTTP/1.1 {ma} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{than}", than.len()).unwrap();
            }
        });
        (goc, nhan)
    }

    fn goi_get(dia_chi: &str) -> String {
        let url = Url::parse(dia_chi).unwrap();
        let mut luong = TcpStream::connect(("127.0.0.1", url.port().unwrap())).unwrap();
        let duong = match url.query() {
            Some(q) => format!("{}?{q}", url.path()),
            None => url.path().to_string(),
        };
        write!(luong, "GET {duong} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n").unwrap();
        let mut tra = String::new();
        let _ = luong.read_to_string(&mut tra);
        tra
    }

    #[test]
    fn pkce_dung_vector_rfc_7636() {
        assert_eq!(thach_thuc("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"), "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
        let (a, b) = (chuoi_ngau_nhien(32), chuoi_ngau_nhien(32));
        assert_eq!(a.len(), 43);
        assert_ne!(a, b);
        assert!(a.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
    }

    #[test]
    fn chi_nhan_get_goc_mang_dung_state() {
        assert_eq!(doc_yeu_cau("GET /?code=abc&state=S1 HTTP/1.1\r\n", "S1"), YeuCau::Ma("abc".into()));
        assert_eq!(doc_yeu_cau("GET /?state=S1&code=a%2Fb HTTP/1.1", "S1"), YeuCau::Ma("a/b".into()));
        assert_eq!(doc_yeu_cau("GET /?error=access_denied&state=S1 HTTP/1.1", "S1"), YeuCau::TuChoi);
        for bo in ["GET /?code=abc&state=KHAC HTTP/1.1", "GET /?code=abc HTTP/1.1", "GET /favicon.ico HTTP/1.1", "POST /?code=abc&state=S1 HTTP/1.1",
                   "GET /x?code=abc&state=S1 HTTP/1.1", "GET /?code=&state=S1 HTTP/1.1", "GET /?error=x&state=KHAC HTTP/1.1", "", "rác"] {
            assert_eq!(doc_yeu_cau(bo, "S1"), YeuCau::BoQua, "{bo}");
        }
    }

    /// Đăng xuất phải xóa hẳn phiên trong kho mật khẩu (16/11/2026, người dùng app 0.6.0: "tắt đi mở lại thì vẫn đăng nhập") — mở lại
    /// app đọc phiên (`phien::doc`) thấy không còn thì hiện màn đăng nhập. Máy chủ không tới được vẫn xóa.
    #[test]
    fn dang_xuat_bao_may_chu_va_xoa_han_phien() {
        let (goc, yeu_cau) = may_chu_gia(vec![(200, r#"{"ok":true}"#)]);
        let goc = may_chu_hop_le(&goc).unwrap();
        phien::luu(&goc, "PHIEN-THU").unwrap();
        assert_eq!(phien::doc(&goc).unwrap().as_deref(), Some("PHIEN-THU"));
        dang_xuat(goc.clone()).unwrap();
        let yc = yeu_cau.recv().unwrap();
        assert!(yc.starts_with("POST /api/v1/dang-xuat ") && yc.contains("Bearer PHIEN-THU"), "{yc}");
        assert_eq!(phien::doc(&goc).unwrap(), None);
        phien::luu(&goc, "PHIEN-2").unwrap();                       // máy chủ giả đã tắt: không tới được
        dang_xuat(goc.clone()).unwrap();
        assert_eq!(phien::doc(&goc).unwrap(), None);
    }

    #[test]
    fn ma_ban_tu_so_ban() {
        assert_eq!(ma_ban_tu("0.1.0"), 100);
        assert_eq!(ma_ban_tu("1.2.3"), 10203);
        assert_eq!(ma_ban_tu("2"), 20000);
    }

    #[test]
    fn ca_luot_voi_google_gia_dung_pkce_va_bo_qua_yeu_cau_la() {
        let (goc, yeu_cau) = may_chu_gia(vec![(200, r#"{"id_token":"TOKEN-GIA"}"#)]);
        let g = Google { client_id: "id-thu".into(), client_secret: "bm-thu".into(), trang_dong_y: "https://dong-y.example/auth".into(), trang_doi_ma: format!("{goc}/token") };
        let (gui_thach, nhan_thach) = mpsc::channel();
        let trinh_duyet = |url: &str| {
            let u = Url::parse(url).unwrap();
            let lay = |k: &str| u.query_pairs().find(|(a, _)| a == k).unwrap().1.into_owned();
            assert_eq!((lay("client_id"), lay("response_type"), lay("code_challenge_method")), ("id-thu".into(), "code".into(), "S256".into()));
            assert!(lay("scope").contains("openid") && lay("scope").contains("email"));
            gui_thach.send(lay("code_challenge")).unwrap();
            let (ve, state) = (lay("redirect_uri"), lay("state"));
            assert!(ve.starts_with("http://127.0.0.1:"));
            thread::spawn(move || {
                assert!(goi_get(&format!("{ve}/favicon.ico")).starts_with("HTTP/1.1 404"));
                assert!(goi_get(&format!("{ve}/?code=MA-TRON&state=sai")).starts_with("HTTP/1.1 404"));
                let tra = goi_get(&format!("{ve}/?code=MA-THAT&state={state}"));
                assert!(tra.starts_with("HTTP/1.1 200") && tra.contains("Đã đăng nhập"));
            });
            Ok(())
        };
        let id_token = dang_nhap_google(&g, trinh_duyet, &AtomicBool::new(false), Duration::from_secs(10)).unwrap();
        assert_eq!(id_token, "TOKEN-GIA");
        let doi = yeu_cau.recv().unwrap();
        assert!(doi.starts_with("POST /token ") && doi.contains("code=MA-THAT") && doi.contains("client_secret=bm-thu") && doi.contains("grant_type=authorization_code"));
        let verifier = doi.split("code_verifier=").nth(1).unwrap().split('&').next().unwrap();
        assert_eq!(thach_thuc(verifier), nhan_thach.recv().unwrap());
    }

    #[test]
    fn huy_tu_choi_va_qua_han() {
        let cong = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        assert_eq!(cho_ma(&cong, "S", &AtomicBool::new(true), Duration::from_secs(5)).unwrap_err(), "Đã hủy đăng nhập.");
        assert!(cho_ma(&cong, "S", &AtomicBool::new(false), Duration::from_millis(250)).unwrap_err().contains("Hết thời gian"));
        let ve = format!("http://127.0.0.1:{}", cong.local_addr().unwrap().port());
        thread::spawn(move || goi_get(&format!("{ve}/?error=access_denied&state=S")));
        assert!(cho_ma(&cong, "S", &AtomicBool::new(false), Duration::from_secs(5)).unwrap_err().contains("chưa cho phép"));
    }

    #[test]
    fn google_tu_choi_doi_ma_thi_bao_cau_khong_lo_chi_tiet() {
        let (goc, _yc) = may_chu_gia(vec![(400, r#"{"error":"invalid_grant","error_description":"Bad Request"}"#)]);
        let g = Google { client_id: "i".into(), client_secret: "s".into(), trang_dong_y: "https://x.example/a".into(), trang_doi_ma: format!("{goc}/token") };
        let loi = doi_ma(&g, "ma", "v", "http://127.0.0.1:1").unwrap_err();
        assert!(loi.contains("Google từ chối") && !loi.contains("invalid_grant"));
    }

    #[test]
    fn gui_id_token_len_may_chu_va_hien_nguyen_cau_loi_cua_may_chu() {
        let (goc, yeu_cau) = may_chu_gia(vec![
            (200, r#"{"phien":"P-1","thiet_bi_id":7,"nguoi":{"email":"a@example.com"}}"#),
            (403, r#"{"loi":"Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.","ma":"chua_duoc_cap"}"#),
        ]);
        let tra = gui_dang_nhap(&goc, "ID-TOKEN", Some(5)).unwrap();
        assert_eq!((tra["phien"].as_str(), tra["thiet_bi_id"].as_i64()), (Some("P-1"), Some(7)));
        let yc = yeu_cau.recv().unwrap();
        assert!(yc.starts_with("POST /api/v1/dang-nhap/google "));
        assert!(yc.to_ascii_lowercase().contains(&format!("x-banin-ban: {}", ma_ban())));
        let than: Value = serde_json::from_str(yc.split("\r\n\r\n").nth(1).unwrap()).unwrap();
        assert_eq!((than["id_token"].as_str(), than["thiet_bi_id"].as_i64(), than["thiet_bi"]["loai"].as_str()), (Some("ID-TOKEN"), Some(5), Some(LOAI_THIET_BI)));
        assert!(!than["thiet_bi"]["ten"].as_str().unwrap().is_empty());
        assert_eq!(gui_dang_nhap(&goc, "ID-TOKEN", None).unwrap_err(), "Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.");
    }

    #[test]
    fn toi_401_la_het_phien_426_la_cau_cua_may_chu_mat_mang_la_cau_chung() {
        let (goc, yeu_cau) = may_chu_gia(vec![
            (200, r#"{"nguoi":{"email":"a@example.com","vai":"admin"},"quyen":[]}"#),
            (401, r#"{"loi":"Phiên đăng nhập đã hết hạn","ma":"chua_dang_nhap"}"#),
            (426, r#"{"loi":"App đã cũ — cập nhật bản mới rồi mở lại.","ma":"can_cap_nhat","ban_toi_thieu":200}"#),
        ]);
        assert_eq!(lay_toi(&goc, "P-1").unwrap(), Toi::Co(json!({"nguoi": {"email": "a@example.com", "vai": "admin"}, "quyen": []})));
        assert!(yeu_cau.recv().unwrap().contains("Bearer P-1"));
        assert_eq!(lay_toi(&goc, "P-1").unwrap(), Toi::HetPhien);
        assert_eq!(lay_toi(&goc, "P-1").unwrap_err(), "App đã cũ — cập nhật bản mới rồi mở lại.");
        assert_eq!(lay_toi("http://127.0.0.1:9", "P-1").unwrap_err(), MAT_KET_NOI);
    }
}
