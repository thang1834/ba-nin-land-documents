//! `banin dang-nhap-drive` = `trung_tam/trien_khai/dang_nhap_drive.py`: cấp cho máy chủ trung tâm token Drive (phạm vi `drive.file`) của
//! tài khoản kho — đăng nhập Google trên trình duyệt máy quản trị, token đi thẳng qua `ssh` vào `/etc/banin/sao_luu_drive.json`.
//!
//! Cùng tham số, dòng in, câu dừng, mã thoát, lệnh ssh (từng đối số) và nội dung gửi qua ssh (`Credentials.to_json()` của google-auth)
//! với bản Python. Luồng như `InstalledAppFlow.run_local_server(port=0, access_type='offline', prompt='consent')` của
//! google-auth-oauthlib: một cổng ngẫu nhiên trên 127.0.0.1, `redirect_uri` `http://localhost:<cổng>/`, `state` 30 ký tự, PKCE S256
//! (code_verifier 128 ký tự), mở trình duyệt rồi in "Please visit this URL…", nhận đúng MỘT yêu cầu, đổi mã lấy token ở `token_uri` của
//! file client (client id / secret qua Basic auth như requests-oauthlib). So Gmail với token kho của máy này (`.secrets/
//! google_token_kho.dpapi`, giải DPAPI bằng PowerShell — không mã `unsafe`) như `gmail_kho`: không đọc / giải được → không so.
//!
//! Nhường bản Python (mã 75, trước khi mở trình duyệt / gửi gì): tham số khác dạng đủ, file client không đọc được / dạng lạ (bản Python
//! báo bằng traceback), không có `ssh` trên PATH. Chỉ để thử: `BANIN_GOOGLE_GOC_THU=http://127.0.0.1:<cổng>` trỏ Drive / làm mới token
//! kho về máy chủ giả, `BANIN_KHONG_MO_TRINH_DUYET=1` không mở trình duyệt (test tự gọi địa chỉ quay về).

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

use base64::Engine;
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use chrono::{TimeDelta, Utc};
use google::{CauHinh, Goc, Https, NguonToken, TokenTep, YeuCau};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};

use super::tham_so::{self, Kieu};
use super::{Dung, Kq, nhuong};

const PHAM_VI: &str = "https://www.googleapis.com/auth/drive.file";
/// Phạm vi của token kho (`scripts/kho/xac_thuc.PHAM_VI`)
const PHAM_VI_KHO: [&str; 2] = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
];
const DICH: &str = "/etc/banin/sao_luu_drive.json";
pub(crate) const BIEN_KHONG_MO: &str = "BANIN_KHONG_MO_TRINH_DUYET";
/// `_DEFAULT_WEB_SUCCESS_MESSAGE` của google-auth-oauthlib
const XONG_WEB: &str = "The authentication flow has completed. You may close this window.";
pub(crate) const KY_TU_STATE: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
/// `oauthlib.common.generate_token` cho code_verifier: chữ, số và `-._~`
pub(crate) const KY_TU_VERIFIER: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~";

fn lenh_ghi() -> String {
    format!(
        "umask 077; cat > {DICH}.tmp && if getent group banin >/dev/null; then chown root:banin {DICH}.tmp && chmod 640 {DICH}.tmp; fi \
         && mv {DICH}.tmp {DICH}"
    )
}

fn vo(cau: impl Into<String>) -> Dung {
    Dung::Vo(cau.into())
}

fn thoat(cau: impl Into<String>) -> Dung {
    Dung::Thoat(cau.into())
}

/// Thư mục `.secrets` của file client mặc định (`cau_hinh.tep_env().parent`): `<gốc>/.secrets`, worktree chưa có
/// `trung_tam.env` thì của checkout chính (`<gốc>/../../..`).
fn thu_muc_env(goc: &Path) -> PathBuf {
    let tep = goc.join(".secrets").join("trung_tam.env");
    let cha = goc.parent();
    if !tep.is_file()
        && cha.is_some_and(|c| c.file_name().is_some_and(|t| t == "worktrees"))
        && cha
            .and_then(Path::parent)
            .is_some_and(|c| c.file_name().is_some_and(|t| t == ".claude"))
        && let Some(chinh) = goc.ancestors().nth(3)
    {
        return chinh.join(".secrets");
    }
    goc.join(".secrets")
}

/// Gốc gọi Google: thật, hay máy chủ giả của test (`Goc::tu_bien` — cùng hàm với `kho_drive`); giá trị lạ → nhường.
fn goc_google() -> Kq<Goc> {
    Goc::tu_bien().or_else(nhuong)
}

/// `token_uri` / `auth_uri` của file client: `https://…`; `http://127.0.0.1:<cổng>` / `http://localhost:<cổng>` chỉ khi đang thử
/// (đã đặt `BANIN_GOOGLE_GOC_THU`). Bản Python (oauthlib) dừng bằng InsecureTransportError với http — dạng khác: nhường.
pub(crate) fn url_client_duoc(u: &str) -> bool {
    if !u.bytes().all(|b| b.is_ascii_graphic()) {
        return false;
    }
    if let Some(sau) = u.strip_prefix("https://") {
        return !sau.is_empty() && !sau.starts_with('/');
    }
    let may = u.strip_prefix("http://").and_then(|s| s.split('/').next());
    std::env::var_os(google::BIEN_GOOGLE_THU).is_some() && may.is_some_and(|m| google::la_may_gia(&format!("http://{m}")))
}

pub(crate) fn ngau_nhien(n: usize, bang: &[u8]) -> Kq<String> {
    let mut b = vec![0u8; n];
    getrandom::fill(&mut b).map_err(|e| vo(format!("OSError: không lấy được số ngẫu nhiên ({e})")))?;
    Ok(b.iter()
        .map(|x| char::from(*bang.get(usize::from(*x) % bang.len()).unwrap_or(&b'a')))
        .collect())
}

/// `client_config` của `Flow.from_client_secrets_file`: mục "web" hay "installed" có đủ `client_id`, `client_secret`, `auth_uri`,
/// `token_uri` — khác thì bản Python báo bằng traceback (ValueError / KeyError): nhường.
pub(crate) struct Client {
    pub(crate) id: String,
    pub(crate) secret: String,
    pub(crate) auth_uri: String,
    pub(crate) token_uri: String,
}

fn doc_client(f: &Path) -> Kq<Client> {
    let Ok(b) = std::fs::read(f) else {
        return nhuong("không đọc được file OAuth client");
    };
    let Ok(v) = serde_json::from_slice::<Value>(&b) else {
        return nhuong("file OAuth client không phải JSON");
    };
    let muc = v.get("web").or_else(|| v.get("installed"));
    let lay = |k: &str| muc.and_then(|m| m.get(k)).and_then(Value::as_str).map(str::to_string);
    match (lay("client_id"), lay("client_secret"), lay("auth_uri"), lay("token_uri")) {
        (Some(id), Some(secret), Some(auth_uri), Some(token_uri)) if url_client_duoc(&auth_uri) && url_client_duoc(&token_uri) => {
            Ok(Client {
                id,
                secret,
                auth_uri,
                token_uri,
            })
        }
        _ => nhuong("file OAuth client dạng lạ (thiếu khóa, hay token_uri / auth_uri không phải https://)"),
    }
}

fn co_tren_path(ten: &str) -> bool {
    let duoi: &[&str] = if cfg!(windows) { &[".exe", ".bat", ".cmd", ""] } else { &[""] };
    std::env::var_os("PATH")
        .is_some_and(|p| std::env::split_paths(&p).any(|d| d.is_absolute() && duoi.iter().any(|x| d.join(format!("{ten}{x}")).is_file())))
}

/// `_email(token)`: Gmail của token (Drive `about`), chữ thường. Mã lỗi HTTP / lỗi mạng: bản Python dừng bằng traceback.
async fn email(http: &Https, goc: &Goc, token: &str) -> Kq<String> {
    let y = YeuCau::get(format!("{}/drive/v3/about", goc.www))
        .query([("fields", "user(emailAddress)")])
        .header("Authorization", format!("Bearer {token}"));
    let p = http
        .gui(y)
        .await
        .map_err(|e| vo(format!("requests.exceptions.ConnectionError: {e}")))?;
    if !(200..300).contains(&p.ma) {
        return Err(vo(format!(
            "requests.exceptions.HTTPError: {} Error for url: {}/drive/v3/about",
            p.ma, goc.www
        )));
    }
    p.json()
        .ok()
        .and_then(|v| v.pointer("/user/emailAddress").and_then(Value::as_str).map(str::to_lowercase))
        .ok_or_else(|| vo("KeyError: 'user'"))
}

/// `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` (dự phòng `C:\Windows`) — không tìm theo PATH / thư mục đang
/// đứng.
pub(crate) fn powershell() -> PathBuf {
    let goc = std::env::var_os("SystemRoot")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
    goc.join("System32").join("WindowsPowerShell").join("v1.0").join("powershell.exe")
}

/// `powershell.exe -NoProfile -NonInteractive -Command <lenh>` (Windows PowerShell 5.1 — [`powershell`]) BỎ `PSModulePath` của tiến trình
/// cha: gọi từ PowerShell 7 thì đường mô-đun của nó làm 5.1 không nạp được `Add-Type` / `New-Object` (như `phat_hanh_tho.py`, #955).
pub(crate) fn lenh_powershell(lenh: &str) -> Command {
    let mut c = Command::new(powershell());
    c.args(["-NoProfile", "-NonInteractive", "-Command", lenh])
        .env_remove("PSModulePath");
    c
}

/// Nội dung token kho đã giải DPAPI (`xac_thuc.giai_ma`): PowerShell `ProtectedData.Unprotect` (CurrentUser, không entropy). Không
/// phải Windows / không có file / không giải được → None (bản Python: `except Exception` → không so).
fn token_kho(goc: &Path) -> Option<Value> {
    let f = goc.join(".secrets").join("google_token_kho.dpapi");
    if !cfg!(windows) || !f.is_file() {
        return None;
    }
    let lenh = "Add-Type -AssemblyName System.Security; $b = [IO.File]::ReadAllBytes($env:BANIN_TEP_DPAPI); \
                $r = [Security.Cryptography.ProtectedData]::Unprotect($b, $null, 'CurrentUser'); \
                $o = [Console]::OpenStandardOutput(); $o.Write($r, 0, $r.Length); $o.Flush()";
    let ra = lenh_powershell(lenh)
        .env("BANIN_TEP_DPAPI", &f)
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()
        .filter(|o| o.status.success())?;
    let v: Value = serde_json::from_slice(&ra.stdout).ok()?;
    // from_authorized_user_info: thiếu refresh_token / client_id / client_secret → ValueError (trong try của bản Python → không so)
    ["refresh_token", "client_id", "client_secret"]
        .iter()
        .all(|k| v.get(k).and_then(Value::as_str).is_some())
        .then_some(v)
}

/// `gmail_kho()`: Gmail của token kho trên máy này (làm mới trước — token hết hạn / bị thu hồi thì dừng, nói cách làm); None: không so.
async fn gmail_kho(goc: &Path, http: &Https, g: &Goc) -> Kq<Option<String>> {
    let Some(info) = token_kho(goc) else { return Ok(None) };
    let Ok(t) = TokenTep::tu_json(&info, &PHAM_VI_KHO, http.clone()) else {
        return Ok(None);
    };
    // kho.refresh(Request()): luôn làm mới (token đang giữ coi như bị từ chối)
    let cu = info.get("token").and_then(Value::as_str).unwrap_or_default().to_string();
    let token = match t.token(Some(&cu)).await {
        Ok(x) => x,
        Err(google::Loi::Token(_)) => {
            return Err(thoat(
                "Dừng: token tài khoản kho trên máy này đã hết hạn nên không so được Gmail sắp chọn — đăng nhập lại trước: \
                 python -X utf8 scripts/kho_dang_nhap.py --kho (hoặc thêm --tai-khoan-khac để không so)",
            ));
        }
        Err(e) => return Err(vo(format!("google.auth.exceptions.TransportError: {e}"))),
    };
    Ok(Some(email(http, g, &token).await?))
}

/// URL trang đăng nhập (`Flow.authorization_url(access_type='offline', prompt='consent')`).
fn url_dang_nhap(c: &Client, redirect: &str, state: &str, challenge: &str) -> String {
    let q = form_urlencoded::Serializer::new(String::new())
        .append_pair("response_type", "code")
        .append_pair("client_id", &c.id)
        .append_pair("redirect_uri", redirect)
        .append_pair("scope", PHAM_VI)
        .append_pair("state", state)
        .append_pair("code_challenge", challenge)
        .append_pair("code_challenge_method", "S256")
        .append_pair("access_type", "offline")
        .append_pair("prompt", "consent")
        .finish();
    let noi = if c.auth_uri.contains('?') { '&' } else { '?' };
    format!("{}{noi}{q}", c.auth_uri)
}

/// `webbrowser.open(url)`: lỗi thì thôi (bản Python cũng không báo).
pub(crate) fn mo_trinh_duyet(url: &str) {
    if std::env::var_os(BIEN_KHONG_MO).is_some() {
        return;
    }
    let mut c = if cfg!(windows) {
        let mut c = Command::new("rundll32");
        c.args(["url.dll,FileProtocolHandler", url]);
        c
    } else if cfg!(target_os = "macos") {
        let mut c = Command::new("open");
        c.arg(url);
        c
    } else {
        let mut c = Command::new("xdg-open");
        c.arg(url);
        c
    };
    let _ = c.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn();
}

/// `local_server.handle_request()` một lần: dòng đầu yêu cầu → các tham số truy vấn; trả trang báo xong.
fn nhan_mot_yeu_cau(nghe: &TcpListener) -> Kq<Vec<(String, String)>> {
    nhan_mot_yeu_cau_voi(nghe, XONG_WEB)
}

/// Như [`nhan_mot_yeu_cau`] với câu báo xong riêng (`success_message` của `run_local_server`).
pub(crate) fn nhan_mot_yeu_cau_voi(nghe: &TcpListener, xong_web: &str) -> Kq<Vec<(String, String)>> {
    let (mut s, _) = nghe.accept().map_err(|e| vo(format!("OSError: {e}")))?;
    let _ = s.set_read_timeout(Some(Duration::from_secs(60)));
    let mut b = Vec::new();
    let mut tam = [0u8; 4096];
    while !b.windows(4).any(|w| w == b"\r\n\r\n") && b.len() < 65536 {
        match s.read(&mut tam) {
            Ok(0) | Err(_) => break,
            Ok(n) => b.extend_from_slice(tam.get(..n).unwrap_or_default()),
        }
    }
    let dong = String::from_utf8_lossy(&b).lines().next().unwrap_or_default().to_string();
    let duong = dong.split(' ').nth(1).unwrap_or_default();
    let q = duong.split_once('?').map_or("", |x| x.1);
    let than = xong_web.as_bytes();
    let _ = write!(
        s,
        "HTTP/1.0 200 OK\r\nContent-type: text/plain; charset=utf-8\r\nContent-Length: {}\r\n\r\n",
        than.len()
    );
    let _ = s.write_all(than);
    Ok(form_urlencoded::parse(q.as_bytes()).into_owned().collect())
}

/// Token mới ở dạng `Credentials.to_json()` (rồi `json.dumps(json.loads(…))` của bản Python: cùng thứ tự khóa, `", "` / `": "`, bỏ
/// khóa None).
fn to_json(c: &Client, tra: &Value, het_han: Option<chrono::DateTime<Utc>>) -> String {
    to_json_pham_vi(c, tra, het_han, &[PHAM_VI])
}

/// Như [`to_json`] với danh sách phạm vi (`Credentials.scopes`) của luồng.
pub(crate) fn to_json_pham_vi(c: &Client, tra: &Value, het_han: Option<chrono::DateTime<Utc>>, pham_vi: &[&str]) -> String {
    let chu = |k: &str| tra.get(k).and_then(Value::as_str).map(|s| Value::String(s.to_string()));
    let het = het_han.map(|h| {
        let s = h.format("%Y-%m-%dT%H:%M:%S").to_string();
        let vi = h.timestamp_subsec_micros();
        Value::String(if vi == 0 { format!("{s}Z") } else { format!("{s}.{vi:06}Z") })
    });
    let cac: Vec<(&str, Option<Value>)> = vec![
        ("token", chu("access_token")),
        ("refresh_token", chu("refresh_token")),
        ("token_uri", Some(Value::String(c.token_uri.clone()))),
        ("client_id", Some(Value::String(c.id.clone()))),
        ("client_secret", Some(Value::String(c.secret.clone()))),
        ("scopes", Some(json!(pham_vi))),
        ("universe_domain", Some(Value::String("googleapis.com".into()))),
        ("account", Some(Value::String(String::new()))),
        ("expiry", het),
    ];
    let phan: Vec<String> = cac
        .into_iter()
        .filter_map(|(k, v)| v.map(|v| format!("{}: {}", py_dumps(&Value::String(k.to_string())), py_dumps(&v))))
        .collect();
    format!("{{{}}}", phan.join(", "))
}

/// `json.dumps(v, ensure_ascii=False)` cho chuỗi / danh sách chuỗi.
fn py_dumps(v: &Value) -> String {
    match v {
        Value::Array(a) => format!("[{}]", a.iter().map(py_dumps).collect::<Vec<_>>().join(", ")),
        x => x.to_string(),
    }
}

/// `repr(list)` của lệnh ssh cho câu CalledProcessError.
fn repr_lenh(lenh: &[String]) -> String {
    format!(
        "[{}]",
        lenh.iter().map(|a| cau_hinh::json::repr_chu(a)).collect::<Vec<_>>().join(", ")
    )
}

pub fn chay(argv: &[String], nx: &mut super::Ngoai) -> Kq<()> {
    let khai = [("--khoa", Kieu::Mot), ("--client", Kieu::Mot), ("--tai-khoan-khac", Kieu::Co)];
    let Some(ts) = tham_so::doc(argv, &khai, &["--khoa"], &[]) else {
        return nhuong("tham số khác dạng đủ");
    };
    let goc = cau_hinh::tim_goc().map_err(|_| Dung::Nhuong("không thấy gốc dự án".into()))?;
    let client_tep = ts
        .mot("--client")
        .map_or_else(|| thu_muc_env(&goc).join("google_client.json"), PathBuf::from);
    let khoa = ts.mot("--khoa").unwrap_or_default().to_string();
    // kiểm hết trước khi mở trình duyệt: bản Python dừng bằng traceback ở những chỗ này
    let c = doc_client(&client_tep)?;
    if !co_tren_path("ssh") {
        return nhuong("không có chương trình ssh");
    }
    let g = goc_google()?;
    let http = Https::moi(CauHinh {
        ket_noi: Duration::from_secs(30),
        doc: Duration::from_secs(30),
        goc: g.clone(),
        so_luong: 2,
    })
    .map_err(|_| Dung::Nhuong("không dựng được trình gọi HTTPS".into()))?;
    let rt = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|_| Dung::Nhuong("không dựng được runtime".into()))?;
    let kho = if ts.co("--tai-khoan-khac") {
        None
    } else {
        rt.block_on(gmail_kho(&goc, &http, &g))?
    };
    println!("Trình duyệt sẽ mở trang Google — chọn Gmail KHO, đồng ý cho app tạo / sửa file của chính nó trên Drive.");
    let nghe = TcpListener::bind("127.0.0.1:0").map_err(|e| vo(format!("OSError: {e}")))?;
    let cong = nghe.local_addr().map_err(|e| vo(format!("OSError: {e}")))?.port();
    let redirect = format!("http://localhost:{cong}/");
    let state = ngau_nhien(30, KY_TU_STATE)?;
    let verifier = ngau_nhien(128, KY_TU_VERIFIER)?;
    let challenge = URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()));
    let url = url_dang_nhap(&c, &redirect, &state, &challenge);
    mo_trinh_duyet(&url);
    println!("Please visit this URL to authorize this application: {url}");
    let _ = std::io::stdout().flush();
    let q = nhan_mot_yeu_cau(&nghe)?;
    drop(nghe);
    let lay = |k: &str| q.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone());
    // như oauthlib: state trước (yêu cầu không phải của lượt này thì không tin gì trong nó), rồi error
    if lay("state").as_deref() != Some(state.as_str()) {
        return Err(vo(
            "oauthlib.oauth2.rfc6749.errors.MismatchingStateError: (mismatching_state) CSRF Warning! State not equal in request and response.",
        ));
    }
    if let Some(e) = lay("error") {
        let e: String = e.chars().filter(|c| !c.is_control()).collect();
        return Err(vo(format!("oauthlib.oauth2.rfc6749.errors.AccessDeniedError: ({e})")));
    }
    let Some(ma) = lay("code") else {
        return Err(vo(
            "oauthlib.oauth2.rfc6749.errors.MissingCodeError: (missing_code) Missing code parameter in response.",
        ));
    };
    let than = form_urlencoded::Serializer::new(String::new())
        .append_pair("grant_type", "authorization_code")
        .append_pair("code", &ma)
        .append_pair("redirect_uri", &redirect)
        .append_pair("code_verifier", &verifier)
        .finish();
    let co_so = STANDARD.encode(format!("{}:{}", c.id, c.secret));
    let y = YeuCau::post(c.token_uri.clone())
        .header("Accept", "application/json")
        .header("Authorization", format!("Basic {co_so}"))
        .than("application/x-www-form-urlencoded", than.into_bytes());
    let bat_dau = Utc::now();
    let p = rt
        .block_on(http.gui(y))
        .map_err(|e| vo(format!("requests.exceptions.ConnectionError: {e}")))?;
    let tra = p.json().ok().filter(|v| v.is_object()).unwrap_or(Value::Null);
    if p.ma != 200 || tra.get("error").is_some() || tra.get("access_token").and_then(Value::as_str).is_none() {
        let e = tra.get("error").and_then(Value::as_str).unwrap_or("invalid_request");
        return Err(vo(format!("oauthlib.oauth2.rfc6749.errors.CustomOAuth2Error: ({e})")));
    }
    if tra.get("refresh_token").and_then(Value::as_str).is_none_or(str::is_empty) {
        return Err(thoat("Google không trả refresh token — chạy lại"));
    }
    let het_han = tra
        .get("expires_in")
        .and_then(Value::as_i64)
        .map(|s| bat_dau + TimeDelta::seconds(s));
    if let Some(k) = kho {
        let tok = tra.get("access_token").and_then(Value::as_str).unwrap_or_default();
        if k != rt.block_on(email(&http, &g, tok))? {
            // KHÔNG thu hồi token vừa cấp: cùng client OAuth với kho, thu hồi là token khác của Gmail ấy chết theo
            return Err(thoat(
                "Dừng: Gmail vừa chọn không phải Gmail kho của máy này — chạy lại và chọn đúng Gmail kho (không gửi gì lên máy chủ)",
            ));
        }
    }
    let noi_dung = to_json(&c, &tra, het_han);
    let lenh: Vec<String> = vec![
        "ssh".into(),
        "-i".into(),
        khoa,
        "-o".into(),
        "BatchMode=yes".into(),
        ts.vi_tri.clone(),
        format!("sudo sh -c '{}'", lenh_ghi()),
    ];
    let ma = nx.goi_vao(&lenh, noi_dung.as_bytes())?;
    if ma != 0 {
        return Err(vo(format!(
            "subprocess.CalledProcessError: Command '{}' returned non-zero exit status {ma}.",
            repr_lenh(&lenh)
        )));
    }
    println!("Đã ghi token vào {DICH} trên {}. Thử: ssh … sudo banin-van-hanh sao-luu", ts.vi_tri);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn to_json_nhu_google_auth() {
        let c = Client {
            id: "c".into(),
            secret: "s".into(),
            auth_uri: "https://a".into(),
            token_uri: "https://oauth2.googleapis.com/token".into(),
        };
        let h = chrono::DateTime::parse_from_rfc3339("2026-11-29T10:00:00.123456Z")
            .map(|x| x.with_timezone(&Utc))
            .ok();
        let s = to_json(&c, &json!({"access_token": "t", "refresh_token": "r"}), h);
        // Credentials('t', refresh_token='r', …, expiry=datetime(2026, 11, 29, 10, 0, 0, 123456)).to_json()
        assert_eq!(
            s,
            r#"{"token": "t", "refresh_token": "r", "token_uri": "https://oauth2.googleapis.com/token", "client_id": "c", "client_secret": "s", "scopes": ["https://www.googleapis.com/auth/drive.file"], "universe_domain": "googleapis.com", "account": "", "expiry": "2026-11-29T10:00:00.123456Z"}"#
        );
        let h0 = chrono::DateTime::parse_from_rfc3339("2026-11-29T10:00:00Z")
            .map(|x| x.with_timezone(&Utc))
            .ok();
        assert!(to_json(&c, &json!({"access_token": "t", "refresh_token": "r"}), h0).ends_with(r#""expiry": "2026-11-29T10:00:00Z"}"#));
    }

    #[test]
    fn url_client_chi_https() {
        // (chạy khi chưa đặt BANIN_GOOGLE_GOC_THU — biến chỉ test pytest đặt)
        if std::env::var_os(google::BIEN_GOOGLE_THU).is_some() {
            return;
        }
        assert!(url_client_duoc("https://oauth2.googleapis.com/token"));
        assert!(url_client_duoc("https://accounts.google.com/o/oauth2/auth"));
        for la in [
            "http://oauth2.googleapis.com/token",
            "httpfoo",
            "https://",
            "https:///x",
            "http://127.0.0.1:9/token",
            "ftp://x",
            "https://a b",
        ] {
            assert!(!url_client_duoc(la), "{la}");
        }
    }

    #[test]
    fn lenh_ghi_nhu_python() {
        assert_eq!(
            lenh_ghi(),
            "umask 077; cat > /etc/banin/sao_luu_drive.json.tmp && if getent group banin >/dev/null; then chown root:banin \
             /etc/banin/sao_luu_drive.json.tmp && chmod 640 /etc/banin/sao_luu_drive.json.tmp; fi && mv /etc/banin/sao_luu_drive.json.tmp \
             /etc/banin/sao_luu_drive.json"
        );
    }
}
