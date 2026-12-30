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

use crate::giao_dien::normalize_server_address;
use crate::phien;

const WAIT_TIMEOUT: Duration = Duration::from_secs(300);
const CALL_TIMEOUT: Duration = Duration::from_secs(15);
const VERSION_HEADER: &str = "X-BaNin-Ban";
/// File cài đặt của cửa sổ vỏ (vo_app/src/tauri.ts) — địa chỉ máy chủ trung tâm nằm ở khóa `mayChu`.
const SETTINGS_FILE: &str = "cai_dat.json";
const DEVICE_KIND: &str = if cfg!(windows) { "windows" } else if cfg!(target_os = "macos") { "mac" } else { "khac" };
const NO_SERVER_MESSAGE: &str = "Chưa nhập địa chỉ máy chủ trung tâm — nhập ở thẻ Cài đặt rồi bấm Lưu.";
const CONNECTION_ERROR_MESSAGE: &str = "Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.";

pub struct Google {
    pub client_id: String,
    pub client_secret: String,
    pub consent_url: String,
    pub token_url: String,
}

impl Google {
    /// Client OAuth Desktop gắn vào app lúc dựng (build.rs).
    pub fn from_build() -> Result<Self, String> {
        let client_id = env!("BANIN_GOOGLE_CLIENT_ID");
        if client_id.is_empty() {
            return Err("Bản app này chưa cấu hình đăng nhập Google — báo quản trị dựng lại app.".into());
        }
        Ok(Google {
            client_id: client_id.into(),
            client_secret: env!("BANIN_GOOGLE_CLIENT_SECRET").into(),
            consent_url: "https://accounts.google.com/o/oauth2/v2/auth".into(),
            token_url: "https://oauth2.googleapis.com/token".into(),
        })
    }
}

/// Đang có một lượt đăng nhập chờ ở trình duyệt hay không, và cờ hủy của lượt đó.
#[derive(Default)]
pub struct LoginState {
    in_progress: AtomicBool,
    cancelled: AtomicBool,
}

// ------------------------------------------------------------------------------------------------------------ phần thuần
/// `so_byte` byte ngẫu nhiên của hệ điều hành → base64url không đệm (32 byte → 43 ký tự, đúng khoảng 43–128 của RFC 7636).
pub fn random_string(byte_count: usize) -> String {
    let mut b = vec![0u8; byte_count];
    rand::rngs::OsRng.fill_bytes(&mut b);
    URL_SAFE_NO_PAD.encode(b)
}

/// code_challenge của PKCE S256: base64url(sha256(code_verifier)).
pub fn pkce_challenge(code_verifier: &str) -> String {
    URL_SAFE_NO_PAD.encode(Sha256::digest(code_verifier.as_bytes()))
}

pub fn build_consent_url(g: &Google, redirect: &str, state: &str, challenge: &str) -> String {
    Url::parse_with_params(
        &g.consent_url,
        &[
            ("client_id", g.client_id.as_str()),
            ("redirect_uri", redirect),
            ("response_type", "code"),
            ("scope", "openid email profile"),
            ("state", state),
            ("code_challenge", challenge),
            ("code_challenge_method", "S256"),
            ("prompt", "select_account"),
        ],
    )
    .expect("địa chỉ trang đồng ý hợp lệ")
    .into()
}

#[derive(Debug, PartialEq)]
pub enum CallbackRequest {
    Code(String),
    Denied,
    Ignore,
}

/// Dòng đầu của yêu cầu HTTP tới cổng chờ. Chỉ `GET /?…` mang đúng `state` mới được xét; còn lại bỏ qua (không làm hỏng lượt đang chờ).
pub fn parse_callback_request(request_line: &str, state: &str) -> CallbackRequest {
    let mut parts = request_line.split_whitespace();
    let (Some("GET"), Some(target)) = (parts.next(), parts.next()) else { return CallbackRequest::Ignore };
    let Ok(url) = Url::parse(&format!("http://127.0.0.1{dich}")) else { return CallbackRequest::Ignore };
    if url.path() != "/" {
        return CallbackRequest::Ignore;
    }
    let get_param = |host: &str| url.query_pairs().find(|(k, _)| k == host).map(|(_, v)| v.into_owned());
    if get_param("state").as_deref() != Some(state) {
        return CallbackRequest::Ignore;
    }
    if get_param("error").is_some() {
        return CallbackRequest::Denied;
    }
    match get_param("code") {
        Some(code) if !code.is_empty() => CallbackRequest::Code(code),
        _ => CallbackRequest::Ignore,
    }
}

/// "0.1.0" → 100, "1.2.3" → 10203: mã số bản gửi máy chủ (X-BaNin-Ban) để máy chủ chặn bản cũ.
pub fn version_code_from(version: &str) -> u32 {
    let mut so = version.split('.').map(|x| x.parse::<u32>().unwrap_or(0));
    so.next().unwrap_or(0) * 10_000 + so.next().unwrap_or(0) * 100 + so.next().unwrap_or(0)
}

pub(crate) fn version_code() -> String {
    version_code_from(env!("CARGO_PKG_VERSION")).to_string()
}

fn device_name() -> String {
    std::env::var("COMPUTERNAME").or_else(|_| std::env::var("HOSTNAME")).ok().filter(|t| !t.trim().is_empty()).unwrap_or_else(|| "Máy tính".into())
}

// ------------------------------------------------------------------------------------------------------------ chờ Google gọi về
fn respond_page(stream: &mut TcpStream, code: &str, title: &str, message: &str) {
    let body = format!(
        "<!doctype html><html lang=\"vi\"><meta charset=\"utf-8\"><title>Bá Nin</title>\
         <body style=\"font-family:system-ui,sans-serif;max-width:32rem;margin:18vh auto;padding:0 1rem;color:#0d0d0d\">\
         <h1 style=\"font-size:1.25rem\">{title}</h1><p style=\"color:#5d5d5d\">{message}</p></body></html>"
    );
    let _ = write!(
        stream,
        "HTTP/1.1 {code}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let _ = stream.flush();
}

/// Chờ trình duyệt gọi về cổng đang nghe → `code`. Hủy / quá hạn / người dùng từ chối → câu lỗi.
pub fn wait_for_code(listener: &TcpListener, state: &str, cancelled: &AtomicBool, timeout: Duration) -> Result<String, String> {
    listener.set_nonblocking(true).map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?;
    let deadline = Instant::now() + timeout;
    loop {
        if cancelled.load(Ordering::SeqCst) {
            return Err("Đã hủy đăng nhập.".into());
        }
        if Instant::now() >= deadline {
            return Err("Hết thời gian chờ đăng nhập — bấm Đăng nhập để làm lại.".into());
        }
        let Ok((mut stream, _)) = listener.accept() else {
            std::thread::sleep(Duration::from_millis(120));
            continue;
        };
        let _ = stream.set_nonblocking(false);
        let _ = stream.set_read_timeout(Some(Duration::from_secs(3)));
        let mut request_line = String::new();
        if BufReader::new(&stream).read_line(&mut request_line).is_err() {
            continue;
        }
        match parse_callback_request(&request_line, state) {
            CallbackRequest::Code(code) => {
                respond_page(&mut stream, "200 OK", "Đã đăng nhập", "Quay lại app Bá Nin. Có thể đóng thẻ này.");
                return Ok(code);
            }
            CallbackRequest::Denied => {
                respond_page(&mut stream, "200 OK", "Chưa đăng nhập", "Bạn chưa cho phép ở trang Google. Quay lại app Bá Nin và bấm Đăng nhập để thử lại.");
                return Err("Bạn chưa cho phép đăng nhập ở trang Google — bấm Đăng nhập để thử lại.".into());
            }
            CallbackRequest::Ignore => respond_page(&mut stream, "404 Not Found", "Không có gì ở đây", ""),
        }
    }
}

pub(crate) fn http_client() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout(CALL_TIMEOUT).build()
}

/// Đổi `code` lấy ID token ở Google.
fn exchange_code(g: &Google, code: &str, code_verifier: &str, redirect: &str) -> Result<String, String> {
    let response = http_client().post(&g.token_url).send_form(&[
        ("grant_type", "authorization_code"),
        ("code", code),
        ("code_verifier", code_verifier),
        ("client_id", &g.client_id),
        ("client_secret", &g.client_secret),
        ("redirect_uri", redirect),
    ]);
    let body = match response {
        Ok(r) => r.into_string().unwrap_or_default(),
        Err(ureq::Error::Status(status, r)) => {
            eprintln!("[vo] Google từ chối đổi mã ({ma_http}): {}", r.into_string().unwrap_or_default());
            return Err("Google từ chối lượt đăng nhập này — bấm Đăng nhập để làm lại.".into());
        }
        Err(e) => {
            eprintln!("[vo] không gọi được Google: {e}");
            return Err("Không kết nối được Google — kiểm tra mạng rồi thử lại.".into());
        }
    };
    serde_json::from_str::<Value>(&body)
        .ok()
        .and_then(|v| v["id_token"].as_str().map(str::to_string))
        .ok_or_else(|| "Google không trả thông tin đăng nhập — thử lại.".to_string())
}

/// Cả lượt với Google → ID token. `open_browser` nhận địa chỉ trang đồng ý (test thay bằng hàm giả đóng vai trình duyệt).
pub fn login_with_google(g: &Google, open_browser: impl FnOnce(&str) -> Result<(), String>, cancelled: &AtomicBool, timeout: Duration) -> Result<String, String> {
    let listener = TcpListener::bind(("127.0.0.1", 0)).map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?;
    let port = listener.local_addr().map_err(|_| "Không mở được cổng chờ đăng nhập trên máy.".to_string())?.port();
    let redirect = format!("http://127.0.0.1:{so_cong}");
    let (code_verifier, state) = (random_string(32), random_string(24));
    open_browser(&build_consent_url(g, &redirect, &state, &pkce_challenge(&code_verifier)))?;
    let code = wait_for_code(&listener, &state, cancelled, timeout)?;
    exchange_code(g, &code, &code_verifier, &redirect)
}

// ------------------------------------------------------------------------------------------------------------ máy chủ trung tâm
/// Lỗi của ureq → (mã HTTP nếu máy chủ có trả lời, mã máy `ma`, câu cho người dùng — câu `loi` của máy chủ nếu có).
pub(crate) fn server_error(e: ureq::Error) -> (Option<u16>, String, String) {
    match e {
        ureq::Error::Status(status, r) => {
            let body: Value = serde_json::from_str(&r.into_string().unwrap_or_default()).unwrap_or(Value::Null);
            let message = body["loi"].as_str().map(str::to_string).unwrap_or_else(|| format!("Máy chủ trung tâm báo lỗi (mã {ma_http}) — thử lại sau."));
            (Some(status), body["ma"].as_str().unwrap_or_default().to_string(), message)
        }
        e => {
            eprintln!("[vo] không gọi được máy chủ trung tâm: {e}");
            (None, String::new(), CONNECTION_ERROR_MESSAGE.to_string())
        }
    }
}

fn read_json(r: ureq::Response) -> Result<Value, String> {
    serde_json::from_str(&r.into_string().unwrap_or_default()).map_err(|_| "Máy chủ trung tâm trả lời không đọc được — thử lại sau.".to_string())
}

/// Gửi ID token lên máy chủ trung tâm → thân trả lời (`phien`, `thiet_bi_id`, `nguoi`…).
pub fn submit_login(server: &str, id_token: &str, device_id: Option<i64>) -> Result<Value, String> {
    let mut body = json!({ "id_token": id_token, "thiet_bi": { "ten": device_name(), "loai": DEVICE_KIND } });
    if let Some(id) = device_id {
        body["thiet_bi_id"] = json!(id);
    }
    http_client()
        .post(&format!("{server}/api/v1/dang-nhap/google"))
        .set("Content-Type", "application/json")
        .set(VERSION_HEADER, &version_code())
        .send_string(&body.to_string())
        .map_err(|e| server_error(e).2)
        .and_then(read_json)
}

#[derive(Debug, PartialEq)]
pub enum CurrentUserResult {
    Found(Value),
    SessionExpired,
}

/// GET /api/v1/toi bằng phiên đã lưu. 401 (phiên hết hạn, đã đăng xuất, thiết bị bị thu hồi) → HetPhien; lỗi khác → câu lỗi.
pub fn fetch_current_user(server: &str, session: &str) -> Result<CurrentUserResult, String> {
    match http_client().get(&format!("{server}/api/v1/toi")).set("Authorization", &format!("Bearer {session}")).set(VERSION_HEADER, &version_code()).call() {
        Ok(r) => read_json(r).map(CurrentUserResult::Found),
        Err(e) => match server_error(e) {
            (Some(401), _, _) => Ok(CurrentUserResult::SessionExpired),
            (_, _, message) => Err(message),
        },
    }
}

// ------------------------------------------------------------------------------------------------------------ lệnh của app
pub(crate) fn valid_server(server: &str) -> Result<String, String> {
    let address = normalize_server_address(server)?;
    if address.is_empty() {
        return Err(NO_SERVER_MESSAGE.into());
    }
    Ok(address)
}

/// Đăng nhập Gmail → `{thiet_bi_id, nguoi}`. Phiên lưu vào kho bí mật, KHÔNG trả về giao diện.
#[tauri::command(async)]
pub fn dang_nhap(app: AppHandle, state: State<'_, LoginState>, may_chu: String, thiet_bi_id: Option<i64>) -> Result<Value, String> {
    let server = valid_server(&may_chu)?;
    let google = Google::from_build()?;
    if state.in_progress.swap(true, Ordering::SeqCst) {
        return Err("Đang chờ đăng nhập ở trình duyệt — làm xong ở đó, hoặc bấm Hủy rồi đăng nhập lại.".into());
    }
    state.cancelled.store(false, Ordering::SeqCst);
    let result = (|| {
        let open = |url: &str| {
            app.opener().open_url(url, None::<&str>).map_err(|e| {
                eprintln!("[vo] không mở được trình duyệt: {e}");
                "Không mở được trình duyệt để đăng nhập.".to_string()
            })
        };
        let id_token = login_with_google(&google, open, &state.cancelled, WAIT_TIMEOUT)?;
        let response = submit_login(&server, &id_token, thiet_bi_id)?;
        let new_session = response["phien"].as_str().ok_or("Máy chủ trung tâm trả lời thiếu phiên đăng nhập — thử lại sau.")?;
        phien::save(&server, new_session)?;
        Ok(json!({ "thiet_bi_id": response["thiet_bi_id"], "nguoi": response["nguoi"] }))
    })();
    state.in_progress.store(false, Ordering::SeqCst);
    result
}

#[tauri::command]
pub fn huy_dang_nhap(state: State<'_, LoginState>) {
    state.cancelled.store(true, Ordering::SeqCst);
}

/// Người đang đăng nhập (thân của /api/v1/toi) hoặc null khi chưa đăng nhập / phiên đã hết (phiên hết thì xóa khỏi kho bí mật).
#[tauri::command(async)]
pub fn toi(may_chu: String) -> Result<Value, String> {
    let Ok(server) = valid_server(&may_chu) else { return Ok(Value::Null) };
    let Some(saved_session) = phien::read(&server)? else { return Ok(Value::Null) };
    match fetch_current_user(&server, &saved_session)? {
        CurrentUserResult::Found(v) => Ok(v),
        CurrentUserResult::SessionExpired => {
            phien::delete(&server);
            Ok(Value::Null)
        }
    }
}

/// Cho BẢN WEB trong cửa sổ app (app 0.7.0 — capabilities/giao-dien.json: chỉ trang /lam-viec/ của máy chủ trung tâm gọi được; trang
/// gói trong app không được cấp lệnh này): `{may_chu, phien, ban}` để bản web dùng phiên của app thay nút Google; null khi chưa đặt máy
/// chủ / chưa đăng nhập. Địa chỉ máy chủ đọc từ file cài đặt của app, không nhận từ trang — trang không đổi được nơi phiên được gửi tới.
#[tauri::command(async)]
pub fn phien_trung_tam(app: AppHandle) -> Result<Value, String> {
    let saved = app.store(SETTINGS_FILE).ok().and_then(|store| store.get("mayChu")).and_then(|v| v.as_str().map(str::to_string));
    let Ok(server) = valid_server(&saved.unwrap_or_default()) else { return Ok(Value::Null) };
    Ok(match phien::read(&server)? {
        Some(saved_session) => json!({ "may_chu": server, "phien": saved_session, "ban": version_code() }),
        None => Value::Null,
    })
}

/// Báo máy chủ kết thúc phiên (không tới được máy chủ thì thôi) rồi xóa phiên khỏi kho bí mật.
#[tauri::command(async)]
pub fn dang_xuat(may_chu: String) -> Result<(), String> {
    let server = valid_server(&may_chu)?;
    if let Some(saved_session) = phien::read(&server)? {
        let _ = http_client().post(&format!("{server}/api/v1/dang-xuat")).set("Authorization", &format!("Bearer {saved_session}")).set(VERSION_HEADER, &version_code()).call();
    }
    phien::delete(&server);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Read;
    use std::sync::mpsc;
    use std::thread;

    /// Máy chủ HTTP giả: trả lần lượt các (mã, thân JSON) cho từng kết nối; trả về (địa chỉ gốc, kênh nhận nguyên văn từng yêu cầu).
    fn fake_server(response: Vec<(u16, &'static str)>) -> (String, mpsc::Receiver<String>) {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let origin = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
        let (sender, receiver) = mpsc::channel();
        thread::spawn(move || {
            for (code, body) in response {
                let (mut stream, _) = listener.accept().unwrap();
                let mut buffer_bytes = Vec::new();
                let mut buffer = [0u8; 4096];
                loop {
                    let n = stream.read(&mut buffer).unwrap();
                    buffer_bytes.extend_from_slice(&buffer[..n]);
                    let text = String::from_utf8_lossy(&buffer_bytes).to_string();
                    if let Some(header_end) = text.find("\r\n\r\n") {
                        let content_length = text.lines().find_map(|d| d.to_ascii_lowercase().strip_prefix("content-length:").map(|x| x.trim().parse::<usize>().unwrap())).unwrap_or(0);
                        if buffer_bytes.len() >= header_end + 4 + content_length || n == 0 {
                            break;
                        }
                    }
                }
                sender.send(String::from_utf8_lossy(&buffer_bytes).to_string()).unwrap();
                write!(stream, "HTTP/1.1 {code} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
            }
        });
        (origin, receiver)
    }

    fn http_get(address: &str) -> String {
        let url = Url::parse(address).unwrap();
        let mut stream = TcpStream::connect(("127.0.0.1", url.port().unwrap())).unwrap();
        let path = match url.query() {
            Some(q) => format!("{}?{q}", url.path()),
            None => url.path().to_string(),
        };
        write!(stream, "GET {duong} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n").unwrap();
        let mut response = String::new();
        let _ = stream.read_to_string(&mut response);
        response
    }

    #[test]
    fn pkce_matches_rfc_7636_vector() {
        assert_eq!(pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"), "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
        let (a, b) = (random_string(32), random_string(32));
        assert_eq!(a.len(), 43);
        assert_ne!(a, b);
        assert!(a.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
    }

    #[test]
    fn only_accepts_root_get_with_matching_state() {
        assert_eq!(parse_callback_request("GET /?code=abc&state=S1 HTTP/1.1\r\n", "S1"), CallbackRequest::Code("abc".into()));
        assert_eq!(parse_callback_request("GET /?state=S1&code=a%2Fb HTTP/1.1", "S1"), CallbackRequest::Code("a/b".into()));
        assert_eq!(parse_callback_request("GET /?error=access_denied&state=S1 HTTP/1.1", "S1"), CallbackRequest::Denied);
        for updater in ["GET /?code=abc&state=KHAC HTTP/1.1", "GET /?code=abc HTTP/1.1", "GET /favicon.ico HTTP/1.1", "POST /?code=abc&state=S1 HTTP/1.1",
                   "GET /x?code=abc&state=S1 HTTP/1.1", "GET /?code=&state=S1 HTTP/1.1", "GET /?error=x&state=KHAC HTTP/1.1", "", "rác"] {
            assert_eq!(parse_callback_request(updater, "S1"), CallbackRequest::Ignore, "{bo}");
        }
    }

    /// Đăng xuất phải xóa hẳn phiên trong kho mật khẩu (16/11/2026, người dùng app 0.6.0: "tắt đi mở lại thì vẫn đăng nhập") — mở lại
    /// app đọc phiên (`phien::read`) thấy không còn thì hiện màn đăng nhập. Máy chủ không tới được vẫn xóa.
    #[test]
    fn sign_out_notifies_server_and_deletes_session() {
        let (origin, requests) = fake_server(vec![(200, r#"{"ok":true}"#)]);
        let origin = valid_server(&origin).unwrap();
        phien::save(&origin, "PHIEN-THU").unwrap();
        assert_eq!(phien::read(&origin).unwrap().as_deref(), Some("PHIEN-THU"));
        dang_xuat(origin.clone()).unwrap();
        let request_text = requests.recv().unwrap();
        assert!(request_text.starts_with("POST /api/v1/dang-xuat ") && request_text.contains("Bearer PHIEN-THU"), "{yc}");
        assert_eq!(phien::read(&origin).unwrap(), None);
        phien::save(&origin, "PHIEN-2").unwrap();                       // máy chủ giả đã tắt: không tới được
        dang_xuat(origin.clone()).unwrap();
        assert_eq!(phien::read(&origin).unwrap(), None);
    }

    #[test]
    fn version_code_from_version_string() {
        assert_eq!(version_code_from("0.1.0"), 100);
        assert_eq!(version_code_from("1.2.3"), 10203);
        assert_eq!(version_code_from("2"), 20000);
    }

    #[test]
    fn full_google_flow_uses_pkce_and_ignores_stray_requests() {
        let (origin, requests) = fake_server(vec![(200, r#"{"id_token":"TOKEN-GIA"}"#)]);
        let g = Google { client_id: "id-thu".into(), client_secret: "bm-thu".into(), consent_url: "https://dong-y.example/auth".into(), token_url: format!("{origin}/token") };
        let (gui_thach, nhan_thach) = mpsc::channel();
        let browser = |url: &str| {
            let u = Url::parse(url).unwrap();
            let get_param = |k: &str| u.query_pairs().find(|(a, _)| a == k).unwrap().1.into_owned();
            assert_eq!((get_param("client_id"), get_param("response_type"), get_param("code_challenge_method")), ("id-thu".into(), "code".into(), "S256".into()));
            assert!(get_param("scope").contains("openid") && get_param("scope").contains("email"));
            gui_thach.send(get_param("code_challenge")).unwrap();
            let (ve, state) = (get_param("redirect_uri"), get_param("state"));
            assert!(ve.starts_with("http://127.0.0.1:"));
            thread::spawn(move || {
                assert!(http_get(&format!("{ve}/favicon.ico")).starts_with("HTTP/1.1 404"));
                assert!(http_get(&format!("{ve}/?code=MA-TRON&state=sai")).starts_with("HTTP/1.1 404"));
                let response = http_get(&format!("{ve}/?code=MA-THAT&state={state}"));
                assert!(response.starts_with("HTTP/1.1 200") && response.contains("Đã đăng nhập"));
            });
            Ok(())
        };
        let id_token = login_with_google(&g, browser, &AtomicBool::new(false), Duration::from_secs(10)).unwrap();
        assert_eq!(id_token, "TOKEN-GIA");
        let doi = requests.recv().unwrap();
        assert!(doi.starts_with("POST /token ") && doi.contains("code=MA-THAT") && doi.contains("client_secret=bm-thu") && doi.contains("grant_type=authorization_code"));
        let verifier = doi.split("code_verifier=").nth(1).unwrap().split('&').next().unwrap();
        assert_eq!(pkce_challenge(verifier), nhan_thach.recv().unwrap());
    }

    #[test]
    fn cancel_denial_and_timeout() {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        assert_eq!(wait_for_code(&listener, "S", &AtomicBool::new(true), Duration::from_secs(5)).unwrap_err(), "Đã hủy đăng nhập.");
        assert!(wait_for_code(&listener, "S", &AtomicBool::new(false), Duration::from_millis(250)).unwrap_err().contains("Hết thời gian"));
        let ve = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
        thread::spawn(move || http_get(&format!("{ve}/?error=access_denied&state=S")));
        assert!(wait_for_code(&listener, "S", &AtomicBool::new(false), Duration::from_secs(5)).unwrap_err().contains("chưa cho phép"));
    }

    #[test]
    fn google_rejection_returns_message_without_details() {
        let (origin, _yc) = fake_server(vec![(400, r#"{"error":"invalid_grant","error_description":"Bad Request"}"#)]);
        let g = Google { client_id: "i".into(), client_secret: "s".into(), consent_url: "https://x.example/a".into(), token_url: format!("{origin}/token") };
        let error = exchange_code(&g, "ma", "v", "http://127.0.0.1:1").unwrap_err();
        assert!(error.contains("Google từ chối") && !error.contains("invalid_grant"));
    }

    #[test]
    fn submits_id_token_and_shows_server_error_verbatim() {
        let (origin, requests) = fake_server(vec![
            (200, r#"{"phien":"P-1","thiet_bi_id":7,"nguoi":{"email":"a@example.com"}}"#),
            (403, r#"{"loi":"Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.","ma":"chua_duoc_cap"}"#),
        ]);
        let response = submit_login(&origin, "ID-TOKEN", Some(5)).unwrap();
        assert_eq!((response["phien"].as_str(), response["thiet_bi_id"].as_i64()), (Some("P-1"), Some(7)));
        let request_text = requests.recv().unwrap();
        assert!(request_text.starts_with("POST /api/v1/dang-nhap/google "));
        assert!(request_text.to_ascii_lowercase().contains(&format!("x-banin-ban: {}", version_code())));
        let body: Value = serde_json::from_str(request_text.split("\r\n\r\n").nth(1).unwrap()).unwrap();
        assert_eq!((body["id_token"].as_str(), body["thiet_bi_id"].as_i64(), body["thiet_bi"]["loai"].as_str()), (Some("ID-TOKEN"), Some(5), Some(DEVICE_KIND)));
        assert!(!body["thiet_bi"]["ten"].as_str().unwrap().is_empty());
        assert_eq!(submit_login(&origin, "ID-TOKEN", None).unwrap_err(), "Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.");
    }

    #[test]
    fn current_user_401_expired_426_server_message_offline_generic() {
        let (origin, requests) = fake_server(vec![
            (200, r#"{"nguoi":{"email":"a@example.com","vai":"admin"},"quyen":[]}"#),
            (401, r#"{"loi":"Phiên đăng nhập đã hết hạn","ma":"chua_dang_nhap"}"#),
            (426, r#"{"loi":"App đã cũ — cập nhật bản mới rồi mở lại.","ma":"can_cap_nhat","ban_toi_thieu":200}"#),
        ]);
        assert_eq!(fetch_current_user(&origin, "P-1").unwrap(), CurrentUserResult::Found(json!({"nguoi": {"email": "a@example.com", "vai": "admin"}, "quyen": []})));
        assert!(requests.recv().unwrap().contains("Bearer P-1"));
        assert_eq!(fetch_current_user(&origin, "P-1").unwrap(), CurrentUserResult::SessionExpired);
        assert_eq!(fetch_current_user(&origin, "P-1").unwrap_err(), "App đã cũ — cập nhật bản mới rồi mở lại.");
        assert_eq!(fetch_current_user("http://127.0.0.1:9", "P-1").unwrap_err(), CONNECTION_ERROR_MESSAGE);
    }
}
