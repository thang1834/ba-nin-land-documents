//! `banin kho-dang-nhap` (scripts/kho_dang_nhap.py + scripts/kho/xac_thuc.py): đăng nhập Google tài khoản kho trên máy quản trị, token
//! mã hóa DPAPI ở `.secrets/google_token_kho.dpapi`; `--trang-thai` / `--dang-xuat` / `--thu-hoi`. Cùng tham số, dòng in (stdout, kể cả
//! dòng `✗`), mã thoát, nội dung token (`Credentials.to_json()`), cùng yêu cầu gửi Google.
//!
//! Luồng như `InstalledAppFlow.run_local_server(host='127.0.0.1', port=0, access_type='offline', prompt='consent', login_hint=…)`: dùng
//! chung phần của `banin dang-nhap-drive` (#936 — state 30 ký tự, PKCE S256, nhận đúng một yêu cầu, đổi mã bằng Basic auth). Gmail của
//! token mới và `--trang-thai` gọi Drive qua `google::Drive` (bản Rust của `DriveRest` — cùng câu lỗi `StoreError`). DPAPI bằng PowerShell
//! `ProtectedData` (CurrentUser, không entropy; token đi qua đầu vào / ra chuẩn của tiến trình con, không qua biến môi trường hay tham
//! số). Mô tả `'GTDD kho'` của CryptProtectData không lưu (không ảnh hưởng giải mã).
//!
//! Nhường (mã 75, trước khi mở trình duyệt / gửi gì làm đổi trạng thái): không phải Windows, file client dạng lạ (`Flow.from_client_
//! secrets_file` ném lỗi), token trên máy giải được mà thiếu khóa (`from_authorized_user_info` ném lỗi), `--trang-thai` gọi Drive lỗi
//! ngoài `StoreError`, `--thu-hoi` mất mạng. Chỉ để thử: `BANIN_GOOGLE_GOC_THU`, `BANIN_KHONG_MO_TRINH_DUYET` như #936.

use std::io::Write;
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::Arc;
use std::time::Duration;

use base64::Engine;
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use cau_hinh::{CauHinh, Kq, tep};
use chrono::{TimeDelta, Utc};
use google::{CauHinh as CauHinhHttp, Drive, Goc, Https, LoiDrive, TokenTep, YeuCau};
use serde_json::Value;
use sha2::{Digest, Sha256};

use crate::nhuong::{MA_NHUONG, ghi_ly_do};
use crate::tham_so::{GiaTri, Kieu, Lenh, ThamSo};
use crate::trien_khai::Dung;
use crate::trien_khai::dang_nhap_drive as dd;

/// `scripts/kho/xac_thuc.SCOPES`
const PHAM_VI: [&str; 2] = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
];
/// `config.KHO_EMAIL_ENV` / `config.KHO_EMAIL_MAC_DINH`
const BIEN_EMAIL: &str = "GTDD_KHO_EMAIL";
const EMAIL_MAC_DINH: &str = "quythaibacninh@gmail.com";
const TEN_TOKEN: &str = "google_token_kho.dpapi";
const XONG_WEB: &str = "Đã đăng nhập. Có thể đóng trang này và quay lại GTDD.";
const OK: &str = "✓";
const WARN: &str = "⚠";
const ERR: &str = "✗";
/// `oauthlib.oauth2.rfc6749.errors`: mã lỗi → (lớp như `raise_from_error` chọn, mô tả mặc định) — oauthlib 4.0.1 (constraints.txt); test so với bản đang cài.
const LOI_OAUTH: [(&str, &str, &str); 21] = [
    ("access_denied", "AccessDeniedError", ""),
    ("consent_required", "ConsentRequired", ""),
    ("insecure_transport", "InsecureTransportError", "OAuth 2 MUST utilize https."),
    (
        "insufficient_scope",
        "InsufficientScopeError",
        "The request requires higher privileges than provided by the access token.",
    ),
    ("invalid_client", "InvalidClientError", ""),
    ("invalid_grant", "InvalidGrantError", ""),
    ("invalid_request", "InvalidClientIdError", "Invalid client_id parameter value."),
    ("invalid_scope", "InvalidScopeError", ""),
    (
        "invalid_token",
        "InvalidTokenError",
        "The access token provided is expired, revoked, malformed, or invalid for other reasons.",
    ),
    ("login_required", "LoginRequired", ""),
    (
        "mismatching_state",
        "MismatchingStateError",
        "CSRF Warning! State not equal in request and response.",
    ),
    ("missing_code", "MissingCodeError", ""),
    ("missing_token", "MissingTokenError", ""),
    ("missing_token_type", "MissingTokenTypeError", ""),
    ("server_error", "ServerError", ""),
    ("temporarily_unavailable", "TemporarilyUnavailableError", ""),
    ("token_expired", "TokenExpiredError", ""),
    ("unauthorized_client", "UnauthorizedClientError", ""),
    ("unsupported_grant_type", "UnsupportedGrantTypeError", ""),
    ("unsupported_response_type", "UnsupportedResponseTypeError", ""),
    ("unsupported_token_type", "UnsupportedTokenTypeError", ""),
];
const DANG_NHAP_LAI: &str = "đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py --kho";

const fn co(ten: &'static [&'static str], giup: &'static str, bat_buoc: bool, nhom: &'static str) -> ThamSo {
    ThamSo {
        ten,
        kieu: Kieu::Co,
        gia_tri: "",
        giup,
        bat_buoc,
        nhom,
    }
}

pub fn lenh() -> Lenh {
    Lenh {
        ten: "kho-dang-nhap",
        mo_ta: "Đăng nhập Google tài khoản kho (máy quản trị)",
        tham_so: vec![
            co(&["--kho"], "làm với token TÀI KHOẢN KHO (máy quản trị) — bắt buộc", true, ""),
            co(&["--trang-thai"], "đang đăng nhập Gmail nào, dung lượng", false, "che_do"),
            co(&["--dang-xuat"], "bỏ token trên máy này (không báo Google)", false, "che_do"),
            co(&["--thu-hoi"], "báo Google thu hồi token rồi bỏ token trên máy", false, "che_do"),
        ],
    }
}

/// Kết thúc một lượt: câu in ra stdout + mã (như `print(...)`; `return 1`), hay nhường bản Python.
enum Xong {
    In(String, u8),
    Nhuong(String),
}

type Kqk<T> = Result<T, Xong>;

fn loi(cau: impl Into<String>) -> Xong {
    Xong::In(format!("{ERR} {}", cau.into()), 1)
}

fn nhuong<T>(ly_do: impl Into<String>) -> Kqk<T> {
    Err(Xong::Nhuong(ly_do.into()))
}

/// `_external_error_message(e)`: lỗi ngoài `StoreError` (thư viện Google / mạng) → một dòng `✗`.
fn loi_ngoai(ten: &str, cau: &str) -> Xong {
    if ten == "AccessDeniedError" || cau.contains("access_denied") {
        return loi("Bạn đã bấm Hủy / không cho phép trên trang Google — chạy lại lệnh và chọn Cho phép");
    }
    if cau.contains("Scope has changed") {
        return loi("Chưa tích đủ quyền Drive và Sheets trên trang Google — chạy lại lệnh và tích đủ các ô quyền");
    }
    loi(format!("Lỗi {ten} ({cau}) — kiểm mạng rồi chạy lại lệnh"))
}

/// Lỗi của phần dùng chung với `dang-nhap-drive`: `Vo("mô.đun.TênLỗi: câu")` → dòng `✗` như `_external_error_message`.
fn tu_dung(d: Dung) -> Xong {
    match d {
        Dung::Nhuong(l) => Xong::Nhuong(l),
        Dung::Thoat(c) => loi(c),
        Dung::Vo(s) => {
            let (dau, cau) = s.split_once(": ").unwrap_or((s.as_str(), ""));
            loi_ngoai(dau.rsplit('.').next().unwrap_or(dau), cau)
        }
    }
}

/// `StoreError` của Drive → `✗ {e}`.
fn tu_drive(e: &LoiDrive) -> Xong {
    loi(e.to_string())
}

fn kho_email() -> String {
    let e = std::env::var(BIEN_EMAIL).ok().filter(|v| !v.is_empty());
    ::loi::py::cat(e.as_deref().unwrap_or(EMAIL_MAC_DINH)).to_string()
}

/// `ProtectedData` qua PowerShell: `giai` = Unprotect (đọc file `tep`, ra stdout), không thì Protect (đầu vào chuẩn → file `tep`).
fn dpapi(giai: bool, tep_dpapi: &Path, vao: &[u8]) -> Option<Vec<u8>> {
    let lenh = if giai {
        "Add-Type -AssemblyName System.Security; $b = [IO.File]::ReadAllBytes($env:BANIN_TEP_DPAPI); \
         $r = [Security.Cryptography.ProtectedData]::Unprotect($b, $null, 'CurrentUser'); \
         $o = [Console]::OpenStandardOutput(); $o.Write($r, 0, $r.Length); $o.Flush()"
    } else {
        "Add-Type -AssemblyName System.Security; $m = New-Object IO.MemoryStream; [Console]::OpenStandardInput().CopyTo($m); \
         $r = [Security.Cryptography.ProtectedData]::Protect($m.ToArray(), $null, 'CurrentUser'); \
         [IO.File]::WriteAllBytes($env:BANIN_TEP_DPAPI, $r)"
    };
    let mut con = dd::lenh_powershell(lenh)
        .env("BANIN_TEP_DPAPI", tep_dpapi)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    if let Some(mut v) = con.stdin.take() {
        let _ = v.write_all(vao);
    }
    let ra = con.wait_with_output().ok().filter(|o| o.status.success())?;
    Some(ra.stdout)
}

struct May {
    goc: PathBuf,
    http: Https,
    g: Goc,
    rt: tokio::runtime::Runtime,
}

impl May {
    fn tep_token(&self) -> PathBuf {
        self.goc.join(".secrets").join(TEN_TOKEN)
    }

    /// `doc_token()`: None khi chưa có file; giải không được / không phải JSON → StoreNotSignedIn; thiếu khóa → nhường.
    fn doc_token(&self) -> Kqk<Option<Value>> {
        let f = self.tep_token();
        if !f.is_file() {
            return Ok(None);
        }
        let Some(v) = dpapi(true, &f, &[]).and_then(|b| serde_json::from_slice::<Value>(&b).ok()) else {
            return Err(loi(format!(
                "Token tài khoản kho trên máy này không giải mã được (chép từ máy/tài khoản Windows khác?) — {DANG_NHAP_LAI}"
            )));
        };
        let du = ["refresh_token", "client_id", "client_secret"]
            .iter()
            .all(|k| v.get(k).and_then(Value::as_str).is_some());
        if !du {
            return nhuong("token kho thiếu khóa (from_authorized_user_info ném lỗi)");
        }
        Ok(Some(v))
    }

    fn drive(&self, info: &Value) -> Kqk<Drive<TokenTep>> {
        let t = TokenTep::tu_json(info, &PHAM_VI, self.http.clone()).or_else(|_| nhuong("token kho dạng lạ"))?;
        Ok(Drive::moi(self.http.clone(), Arc::new(t)))
    }
}

/// `trang_thai()`
fn trang_thai(m: &May) -> Kqk<Xong> {
    let Some(info) = m.doc_token()? else {
        return Ok(Xong::In(format!("{WARN} Máy này chưa đăng nhập tài khoản kho"), 1));
    };
    let drive = m.drive(&info)?;
    let d = match m.rt.block_on(drive.about("user(emailAddress),storageQuota")) {
        Ok(d) => d,
        Err(LoiDrive::Khac(ten, _)) => return nhuong(format!("Drive about lỗi ngoài StoreError ({ten})")),
        Err(e) => return Err(tu_drive(&e)),
    };
    let Some(email) = d.pointer("/user/emailAddress").and_then(Value::as_str) else {
        return nhuong("Drive about không có user.emailAddress");
    };
    let q = d.get("storageQuota");
    let gb = |k: &str| -> Kqk<String> {
        let v = q.and_then(|q| q.get(k));
        match v {
            None | Some(Value::Null) => Ok("không giới hạn".to_string()),
            Some(Value::String(s)) if s.is_empty() => Ok("không giới hạn".to_string()),
            Some(Value::String(s)) => match s.trim().parse::<i64>() {
                #[allow(clippy::cast_precision_loss)] // int(q[k]) / 1024 ** 3
                Ok(n) => Ok(format!("{:.1} GB", n as f64 / 1_073_741_824.0)),
                Err(_) => nhuong("storageQuota không phải số"),
            },
            Some(_) => nhuong("storageQuota dạng lạ"),
        }
    };
    let (da_dung, toi_da) = (gb("usage")?, gb("limit")?);
    Ok(Xong::In(format!("{OK} Tài khoản kho: {email} — đã dùng {da_dung} / {toi_da}"), 0))
}

/// `--dang-xuat`
fn dang_xuat(m: &May) -> Kqk<Xong> {
    let f = m.tep_token();
    if !f.is_file() {
        return Ok(Xong::In(format!("{WARN} Máy này chưa đăng nhập"), 0));
    }
    std::fs::remove_file(&f).or_else(|_| nhuong("không xóa được file token"))?;
    Ok(Xong::In(format!("{OK} Đã bỏ token trên máy này"), 0))
}

/// `thu_hoi()`
fn thu_hoi(m: &May) -> Kqk<Xong> {
    let Some(info) = m.doc_token()? else {
        return Ok(Xong::In(format!("{WARN} Máy này chưa đăng nhập"), 0));
    };
    let rt = info.get("refresh_token").and_then(Value::as_str).unwrap_or_default();
    let than = form_urlencoded::Serializer::new(String::new()).append_pair("token", rt).finish();
    let y = YeuCau::post(format!("{}/revoke", m.g.oauth2)).than("application/x-www-form-urlencoded", than.into_bytes());
    let Ok(p) = m.rt.block_on(m.http.gui(y)) else {
        return nhuong("thu hồi: mất mạng (chưa đổi gì)");
    };
    if p.ma != 200 && p.ma != 400 {
        return Err(loi(format!(
            "Google không nhận lệnh thu hồi (HTTP {}); token trên máy vẫn giữ",
            p.ma
        )));
    }
    std::fs::remove_file(m.tep_token()).map_err(|e| loi_ngoai(&ten_os(&e), &e.to_string()))?;
    Ok(Xong::In(format!("{OK} Google đã thu hồi token, đã bỏ token trên máy"), 0))
}

fn ten_os(e: &std::io::Error) -> String {
    cau_hinh::Loi::Tep(PathBuf::new(), std::io::Error::from(e.kind())).ten().to_string()
}

/// `kiem_client` + `Flow.from_client_secrets_file`: câu của bản Python, hay nhường (file client làm Flow ném lỗi).
fn doc_client(cf: &Path) -> Kqk<dd::Client> {
    if !cf.is_file() {
        return Err(loi(format!(
            "Thiếu {}: quản trị viên tạo OAuth client loại \"Desktop\" trong Google Cloud project của tài khoản kho, tải file JSON về và \
             đặt đúng tên này (xem docs/kho-drive.md)",
            tep::chu(cf)
        )));
    }
    let ten = tep::ten(cf);
    let Some(d) = std::fs::read(cf).ok().and_then(|b| serde_json::from_slice::<Value>(&b).ok()) else {
        return Err(loi(format!("{ten} không đọc được hoặc không phải file JSON tải từ Google Cloud")));
    };
    match (d.get("installed"), d.get("web")) {
        (Some(m), None) => {
            let lay = |k: &str| m.get(k).and_then(Value::as_str).map(str::to_string);
            match (lay("client_id"), lay("client_secret"), lay("auth_uri"), lay("token_uri")) {
                (Some(id), Some(secret), Some(auth_uri), Some(token_uri))
                    if dd::url_client_duoc(&auth_uri) && dd::url_client_duoc(&token_uri) =>
                {
                    Ok(dd::Client {
                        id,
                        secret,
                        auth_uri,
                        token_uri,
                    })
                }
                _ => nhuong("file OAuth client dạng lạ"),
            }
        }
        (Some(_), Some(_)) => nhuong("file OAuth client có cả installed lẫn web"),
        (None, Some(_)) => Err(loi(format!(
            "{ten} là OAuth client loại \"Web application\" — cần loại \"Desktop app\": Google Auth Platform → Clients → Create client → \
             Application type \"Desktop app\", tải JSON của client mới đặt vào .secrets/google_client.json"
        ))),
        (None, None) => Err(loi(format!("{ten} không phải file OAuth client của Google"))),
    }
}

/// `dang_nhap()`
fn dang_nhap(m: &May) -> Kqk<Xong> {
    let kho = kho_email();
    if kho.is_empty() {
        return Err(loi(
            "Chưa có Gmail tài khoản kho (config.KHO_EMAIL_MAC_DINH hoặc biến GTDD_KHO_EMAIL)",
        ));
    }
    let c = doc_client(&m.goc.join(".secrets").join("google_client.json"))?;
    let nghe = TcpListener::bind("127.0.0.1:0").map_err(|e| loi_ngoai("OSError", &e.to_string()))?;
    let cong = nghe.local_addr().map_err(|e| loi_ngoai("OSError", &e.to_string()))?.port();
    let redirect = format!("http://127.0.0.1:{cong}/");
    let state = dd::ngau_nhien(30, dd::KY_TU_STATE).map_err(tu_dung)?;
    let verifier = dd::ngau_nhien(128, dd::KY_TU_VERIFIER).map_err(tu_dung)?;
    let challenge = URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()));
    let q = form_urlencoded::Serializer::new(String::new())
        .append_pair("response_type", "code")
        .append_pair("client_id", &c.id)
        .append_pair("redirect_uri", &redirect)
        .append_pair("scope", &PHAM_VI.join(" "))
        .append_pair("state", &state)
        .append_pair("access_type", "offline")
        .append_pair("prompt", "consent")
        .append_pair("login_hint", &kho)
        .append_pair("code_challenge", &challenge)
        .append_pair("code_challenge_method", "S256")
        .finish();
    let noi = if c.auth_uri.contains('?') { '&' } else { '?' };
    let url = format!("{}{noi}{q}", c.auth_uri);
    dd::mo_trinh_duyet(&url);
    println!("Mở trang này để đăng nhập Google: {url}");
    let _ = std::io::stdout().flush();
    let tra_ve = dd::nhan_mot_yeu_cau_voi(&nghe, XONG_WEB).map_err(tu_dung)?;
    drop(nghe);
    let lay = |k: &str| tra_ve.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone());
    if lay("state").as_deref() != Some(state.as_str()) {
        return Err(loi_ngoai(
            "MismatchingStateError",
            "(mismatching_state) CSRF Warning! State not equal in request and response.",
        ));
    }
    if let Some(e) = lay("error") {
        // oauthlib.raise_from_error: lớp lỗi theo mã, câu "(mã) mô tả" — error_description, trống thì mô tả mặc định của lớp
        let sach = |s: String| s.chars().filter(|c| !c.is_control()).collect::<String>();
        let e = sach(e);
        let (ten, mac_dinh) = LOI_OAUTH
            .iter()
            .find(|(m, _, _)| *m == e)
            .map_or(("CustomOAuth2Error", ""), |(_, t, d)| (*t, *d));
        let mo_ta = lay("error_description")
            .filter(|d| !d.is_empty())
            .map_or_else(|| mac_dinh.to_string(), sach);
        return Err(loi_ngoai(ten, &format!("({e}) {mo_ta}")));
    }
    let Some(ma) = lay("code") else {
        return Err(loi_ngoai("MissingCodeError", "(missing_code) Missing code parameter in response."));
    };
    let than = form_urlencoded::Serializer::new(String::new())
        .append_pair("grant_type", "authorization_code")
        .append_pair("code", &ma)
        .append_pair("redirect_uri", &redirect)
        .append_pair("code_verifier", &verifier)
        .finish();
    let y = YeuCau::post(c.token_uri.clone())
        .header("Accept", "application/json")
        .header(
            "Authorization",
            format!("Basic {}", STANDARD.encode(format!("{}:{}", c.id, c.secret))),
        )
        .than("application/x-www-form-urlencoded", than.into_bytes());
    let bat_dau = Utc::now();
    let p =
        m.rt.block_on(m.http.gui(y))
            .map_err(|e| loi_ngoai("ConnectionError", &e.to_string()))?;
    let tra = p.json().ok().filter(Value::is_object).unwrap_or(Value::Null);
    if p.ma != 200 || tra.get("error").is_some() || tra.get("access_token").and_then(Value::as_str).is_none() {
        let e = tra.get("error").and_then(Value::as_str).unwrap_or("invalid_request");
        return Err(loi_ngoai("CustomOAuth2Error", &format!("({e})")));
    }
    // oauthlib: phạm vi Google trả khác phạm vi xin (bỏ tích một quyền) → Warning "Scope has changed …"
    if let Some(s) = tra.get("scope").and_then(Value::as_str) {
        let mut moi: Vec<&str> = s.split_whitespace().collect();
        let mut xin: Vec<&str> = PHAM_VI.to_vec();
        moi.sort_unstable();
        moi.dedup();
        xin.sort_unstable();
        if moi != xin {
            return Err(loi_ngoai("Warning", "Scope has changed"));
        }
    }
    if tra.get("refresh_token").and_then(Value::as_str).is_none_or(str::is_empty) {
        return Err(loi(
            "Google không trả refresh token — thu hồi quyền app trong tài khoản Google (Bảo mật → Ứng dụng bên thứ ba) rồi đăng nhập lại",
        ));
    }
    let het_han = tra
        .get("expires_in")
        .and_then(Value::as_i64)
        .map(|s| bat_dau + TimeDelta::seconds(s));
    let noi_dung = dd::to_json_pham_vi(&c, &tra, het_han, &PHAM_VI);
    let info: Value = serde_json::from_str(&noi_dung).map_err(|e| loi_ngoai("ValueError", &e.to_string()))?;
    let drive = m.drive(&info)?;
    let d = m.rt.block_on(drive.about("user(emailAddress)")).map_err(|e| match e {
        LoiDrive::Khac(ten, cau) => loi_ngoai(ten, &cau),
        e => tu_drive(&e),
    })?;
    let Some(email) = d.pointer("/user/emailAddress").and_then(Value::as_str) else {
        return Err(loi_ngoai("KeyError", "'user'"));
    };
    if email.to_lowercase() != kho.to_lowercase() {
        return Err(loi(format!(
            "Vừa đăng nhập {email}, không phải tài khoản kho {kho} — KHÔNG lưu token. Chạy lại và chọn đúng tài khoản."
        )));
    }
    // luu_token: ghi file tạm (.dpapi.tmp) rồi thay thế
    let f = m.tep_token();
    if let Some(cha) = f.parent() {
        std::fs::create_dir_all(cha).map_err(|e| loi_ngoai(&ten_os(&e), &e.to_string()))?;
    }
    let tam = f.with_file_name(format!("{TEN_TOKEN}.tmp"));
    if dpapi(false, &tam, noi_dung.as_bytes()).is_none() || !tam.is_file() {
        let _ = std::fs::remove_file(&tam);
        return Err(loi_ngoai("OSError", "không mã hóa được token (DPAPI)"));
    }
    std::fs::rename(&tam, &f).map_err(|e| loi_ngoai(&ten_os(&e), &e.to_string()))?;
    Ok(Xong::In(
        format!("{OK} Đã đăng nhập {email} (tài khoản kho); token mã hóa ở {TEN_TOKEN}"),
        0,
    ))
}

fn chay_kq(c: &CauHinh, ts: &GiaTri) -> Kqk<Xong> {
    if !cfg!(windows) {
        return nhuong("DPAPI chỉ có trên Windows");
    }
    let g = Goc::tu_bien().or_else(nhuong)?;
    let http = Https::moi(CauHinhHttp {
        ket_noi: Duration::from_secs(30),
        doc: Duration::from_secs(60),
        goc: g.clone(),
        so_luong: 2,
    })
    .or_else(|_| nhuong("không dựng được trình gọi HTTPS"))?;
    let rt = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .or_else(|_| nhuong("không dựng được runtime"))?;
    let m = May {
        goc: c.goc_du_an.clone(),
        http,
        g,
        rt,
    };
    if ts.co("--trang-thai") {
        trang_thai(&m)
    } else if ts.co("--dang-xuat") {
        dang_xuat(&m)
    } else if ts.co("--thu-hoi") {
        thu_hoi(&m)
    } else {
        dang_nhap(&m)
    }
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    match chay_kq(c, ts) {
        Ok(Xong::In(cau, ma)) | Err(Xong::In(cau, ma)) => {
            println!("{cau}");
            Ok(ma)
        }
        Ok(Xong::Nhuong(l)) | Err(Xong::Nhuong(l)) => {
            ghi_ly_do("kho-dang-nhap", &l);
            Ok(MA_NHUONG)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cau_loi_ngoai_nhu_python() {
        let Xong::In(c, 1) = loi_ngoai("AccessDeniedError", "(access_denied)") else {
            panic!()
        };
        assert!(c.contains("bấm Hủy"));
        let Xong::In(c, 1) = loi_ngoai("Warning", "Scope has changed from x") else {
            panic!()
        };
        assert!(c.contains("tích đủ quyền"));
        let Xong::In(c, 1) = loi_ngoai("ConnectionError", "mất mạng") else {
            panic!()
        };
        assert_eq!(c, "✗ Lỗi ConnectionError (mất mạng) — kiểm mạng rồi chạy lại lệnh");
        let Xong::In(c, 1) = tu_dung(Dung::Vo("oauthlib.oauth2.rfc6749.errors.MismatchingStateError: (x) y".into())) else {
            panic!()
        };
        assert_eq!(c, "✗ Lỗi MismatchingStateError ((x) y) — kiểm mạng rồi chạy lại lệnh");
    }
}
