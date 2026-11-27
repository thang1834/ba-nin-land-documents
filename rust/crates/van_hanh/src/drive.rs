//! Google Drive như bản Python dùng (`google.oauth2.credentials.Credentials` + `AuthorizedSession`, `scripts/kho/drive_rest.DriveRest`):
//! lớp bọc đồng bộ trên crate `google` (HTTPS rustls + graviola — từ 25/11/2026, trước đó gọi `curl`): thử lại 8 lần khi 429 / 5xx / 403
//! quá hạn mức / mất mạng, tải lên một lần ≤ 5 MB hay nối tiếp từng khối 8 MB, tải về qua `.part` + kiểm sha256, không có lệnh xóa vĩnh
//! viễn. Mỗi `DriveRest` một runtime tokio một luồng (sao lưu chạy nhiều luồng, mỗi luồng một `DriveRest` như bản Python).

use std::fs;
use std::io::Read;
use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

use google::drive::{Drive, LoiDrive};
use google::{CauHinh, Goc, Https, Loi as LoiGoogle, NguonToken, TokenTep};
use serde_json::Value;
use sha2::{Digest, Sha256};

use crate::json::{self, Gt};
use crate::loi::Loi;
use crate::moi;

pub const PHAM_VI: &str = "https://www.googleapis.com/auth/drive.file";

// ---------- token ----------

/// Đọc file token hỏng: `Os` = không đọc được file (OSError), `Hong` = ValueError (JSON hỏng / thiếu trường).
pub enum LoiThe {
    Os(std::io::Error),
    Hong(String),
    /// JSON không phải đối tượng: google-auth gặp AttributeError
    KhongPhaiDoi,
}

/// Kiểm file token như `Credentials.from_authorized_user_info` (để báo đúng lớp lỗi của bản Python trước khi gọi gì).
pub fn doc_the(tep: &Path) -> Result<(), LoiThe> {
    let b = fs::read(tep).map_err(LoiThe::Os)?;
    let s = String::from_utf8(b).map_err(|_| LoiThe::Hong("'utf-8' codec can't decode bytes".into()))?;
    let v = json::loads(&s).ok_or_else(|| LoiThe::Hong("Expecting value".into()))?;
    if !v.la_doi() {
        return Err(LoiThe::KhongPhaiDoi);
    }
    let thieu: Vec<&str> = ["client_id", "client_secret", "refresh_token"]
        .into_iter()
        .filter(|k| v.lay(k).is_none())
        .collect();
    if !thieu.is_empty() {
        return Err(LoiThe::Hong(format!(
            "Authorized user info was not in the expected format, missing fields {}.",
            thieu.join(", ")
        )));
    }
    Ok(())
}

fn goc(google: &str) -> Goc {
    if google == moi::GOOGLE {
        Goc::google()
    } else {
        Goc::mot_cho(google)
    }
}

fn https(google: &str, doc: Duration) -> Result<Https, Loi> {
    Https::moi(CauHinh {
        goc: goc(google),
        doc,
        ..CauHinh::default()
    })
    .map_err(|e| Loi::nem("RuntimeError", e.to_string()))
}

fn runtime() -> Result<tokio::runtime::Runtime, Loi> {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|e| Loi::os(&e, None))
}

// ---------- DriveRest ----------

/// Lỗi kho (`kho.loi`) hay lỗi khác trong lúc gọi Drive.
#[derive(Debug)]
pub struct LoiKho {
    pub kieu: String,
    pub cau: String,
}

impl LoiKho {
    fn new(kieu: &str, cau: impl Into<String>) -> LoiKho {
        LoiKho {
            kieu: kieu.into(),
            cau: cau.into(),
        }
    }
}

impl From<LoiKho> for Loi {
    fn from(e: LoiKho) -> Loi {
        Loi::nem(&e.kieu, e.cau)
    }
}

impl From<Loi> for LoiKho {
    fn from(e: Loi) -> LoiKho {
        LoiKho::new(e.kieu(), e.cau())
    }
}

impl From<LoiDrive> for LoiKho {
    fn from(e: LoiDrive) -> LoiKho {
        match e {
            // OSError như bản curl trước (`[Errno n] <strerror>: '<tệp>'`, đủ lớp con: IsADirectoryError…)
            LoiDrive::Tep(e, tep) => Loi::os(&e, Some(&tep)).into(),
            // câu của serde_json khác json của Python: giữ câu cố định như bản trước
            LoiDrive::Khac("JSONDecodeError", _) => LoiKho::new("JSONDecodeError", "Expecting value: line 1 column 1 (char 0)"),
            e => LoiKho {
                kieu: e.ten().into(),
                cau: e.to_string(),
            },
        }
    }
}

type KqKho<T> = Result<T, LoiKho>;

pub fn sha256_tep(p: &Path) -> std::io::Result<String> {
    let mut f = fs::File::open(p)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(hex(&h.finalize()))
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// `Gt` → JSON của serde (qua chữ JSON).
fn sang(v: &Gt) -> KqKho<Value> {
    serde_json::from_str(&json::dumps(v, false, None)).map_err(|e| LoiKho::new("ValueError", e.to_string()))
}

fn ve(v: &Value) -> KqKho<Gt> {
    json::loads(&v.to_string()).ok_or_else(|| LoiKho::new("JSONDecodeError", "Expecting value: line 1 column 1 (char 0)"))
}

pub struct DriveRest {
    rt: tokio::runtime::Runtime,
    dr: Drive<TokenTep>,
}

impl DriveRest {
    /// Mọi file khớp q (tự lật trang)
    pub fn files_list(&mut self, q: &str, fields: &str, order_by: Option<&str>) -> KqKho<Vec<Gt>> {
        let ds = self.rt.block_on(self.dr.files_list(q, fields, order_by))?;
        ds.iter().map(ve).collect()
    }

    /// Tạo file không nội dung (thư mục). `id` dựng sẵn mà Drive đã có → trả file đó.
    pub fn tao(&mut self, meta: &Gt, fields: &str) -> KqKho<Gt> {
        let meta = sang(meta)?;
        let v = self.rt.block_on(self.dr.tao(&meta, fields))?;
        ve(&v)
    }

    pub fn vao_thung_rac(&mut self, id: &str) -> KqKho<Gt> {
        let v = self.rt.block_on(self.dr.vao_thung_rac(id))?;
        ve(&v)
    }

    /// Tải lên file cục bộ, tạo mới theo `meta`. Trả tài nguyên file sau khi Drive nhận đủ.
    pub fn tai_len(&mut self, nguon: &Path, meta: &Gt, mime: Option<&str>, fields: &str) -> KqKho<Gt> {
        let mime = mime.map(String::from).unwrap_or_else(|| doan_mime(nguon));
        let meta = sang(meta)?;
        let v = self.rt.block_on(self.dr.tai_len(nguon, &meta, &mime, fields))?;
        ve(&v)
    }

    /// Tải về `dich` (qua `.part`, đứt thì xin tiếp), kiểm sha256 → sha256.
    pub fn tai_ve(&mut self, id: &str, dich: &Path, sha256_mong_doi: Option<&str>) -> KqKho<String> {
        Ok(self.rt.block_on(self.dr.tai_ve(id, dich, sha256_mong_doi))?)
    }
}

/// `mimetypes.guess_type(tên)[0] or 'application/octet-stream'` cho các tên bản Python tải lên (`.dump`, `.tar.gz`).
fn doan_mime(p: &Path) -> String {
    let ten = p.file_name().map(|t| t.to_string_lossy().to_lowercase()).unwrap_or_default();
    if ten.ends_with(".tar.gz") || ten.ends_with(".tgz") || ten.ends_with(".tar") {
        "application/x-tar".into()
    } else if ten.ends_with(".json") {
        "application/json".into()
    } else if ten.ends_with(".pdf") {
        "application/pdf".into()
    } else {
        "application/octet-stream".into()
    }
}

/// `thu_drive`: gọi thử about bằng token sao lưu → ('on' | 'token' | 'tam', chi tiết).
pub fn thu_drive(tep_token: &Path, google: &str) -> (&'static str, String) {
    match doc_the(tep_token) {
        Ok(()) => {}
        Err(LoiThe::Hong(_)) => return ("token", "file token hỏng".into()),
        Err(LoiThe::KhongPhaiDoi) => return ("tam", "AttributeError".into()),
        Err(LoiThe::Os(e)) => return ("tam", Loi::os(&e, None).kieu().to_string()),
    }
    let (Ok(rt), Ok(h)) = (runtime(), https(google, Duration::from_secs(10))) else {
        return ("tam", "RuntimeError".into());
    };
    let tok = match TokenTep::doc(tep_token, &[PHAM_VI], h.clone()) {
        Ok(t) => t,
        Err(_) => return ("token", "file token hỏng".into()),
    };
    // `AuthorizedSession.get`: làm mới khi hết hạn và sau mỗi 401 (tối đa 2 lần) — lỗi mạng lúc làm mới là TransportError của
    // google-auth, lỗi mạng lúc hỏi about mang tên lớp lỗi requests
    let lam_moi = |cu: Option<&str>| match rt.block_on(tok.token(cu)) {
        Ok(t) => Ok(t),
        Err(LoiGoogle::Token(t)) => Err((
            if t.thu_lai_duoc { "tam" } else { "token" },
            crate::py::dau(&t.thong_bao, 100).to_string(),
        )),
        Err(_) => Err(("tam", "TransportError".to_string())),
    };
    let mut token = match lam_moi(None) {
        Ok(t) => t,
        Err(kq) => return kq,
    };
    let mut lan_lam_moi = 0;
    let r = loop {
        let y = google::YeuCau::get(format!("{}/drive/v3/about", h.goc().www))
            .query([("fields", "user(emailAddress)")])
            .header("Authorization", format!("Bearer {token}"));
        let r = match rt.block_on(h.gui(y)) {
            Ok(r) => r,
            Err(LoiGoogle::Mang { kieu, .. }) => return ("tam", kieu.ten().into()),
            Err(_) => return ("tam", "RuntimeError".into()),
        };
        if r.ma != 401 || lan_lam_moi >= 2 {
            break r;
        }
        lan_lam_moi += 1;
        token = match lam_moi(Some(&token)) {
            Ok(t) => t,
            Err(kq) => return kq,
        };
    };
    if r.ma == 200 {
        return ("on", String::new());
    }
    let tu_choi = r.ma == 401 || (r.ma == 403 && !r.chu().contains("ateLimitExceeded"));
    (if tu_choi { "token" } else { "tam" }, format!("HTTP {}", r.ma))
}

/// `drive()`: DriveRest trên token sao lưu. Chưa có token → SystemExit như bản Python.
pub fn mo(tep_token: &Path, google: &str) -> Result<DriveRest, Loi> {
    if !tep_token.is_file() {
        return Err(Loi::Thoat(format!(
            "Chưa có token Drive ({}) — ở máy quản trị chạy: python trung_tam/trien_khai/dang_nhap_drive.py …",
            moi::hien(tep_token)
        )));
    }
    match doc_the(tep_token) {
        Ok(()) => {}
        Err(LoiThe::Os(e)) => return Err(Loi::os(&e, Some(&tep_token.to_string_lossy()))),
        Err(LoiThe::Hong(c)) if c.starts_with("Authorized") => return Err(Loi::nem("ValueError", c)),
        Err(LoiThe::Hong(c)) => return Err(Loi::nem("JSONDecodeError", c)),
        Err(LoiThe::KhongPhaiDoi) => {
            return Err(Loi::nem("AttributeError", "'list' object has no attribute 'keys'"));
        }
    }
    let h = https(google, Duration::from_secs(120))?;
    let tok = TokenTep::doc(tep_token, &[PHAM_VI], h.clone()).map_err(|e| Loi::nem("ValueError", e.to_string()))?;
    Ok(DriveRest {
        rt: runtime()?,
        dr: Drive::moi(h, Arc::new(tok)),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nho_nhat() {
        assert_eq!(doan_mime(Path::new("he_thong-2026-11-15_0200.tar.gz")), "application/x-tar");
        assert_eq!(doan_mime(Path::new("banin-2026-11-15_0200.dump")), "application/octet-stream");
        assert!(matches!(goc(moi::GOOGLE), g if g == Goc::google()));
        assert_eq!(goc("http://127.0.0.1:9").www, "http://127.0.0.1:9");
    }

    /// Máy giả một luồng: `tra(đường dẫn, thứ tự)` → `Some((mã, thân))`, `None` = đóng kết nối không trả lời (lỗi mạng).
    fn may_gia(
        tra: impl Fn(&str, usize) -> Option<(u16, String)> + Send + 'static,
    ) -> (String, std::sync::Arc<std::sync::Mutex<Vec<String>>>) {
        use std::io::Write;
        let nghe = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let goc = format!("http://{}", nghe.local_addr().unwrap());
        let ghi = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        let g = ghi.clone();
        std::thread::spawn(move || {
            for (i, s) in nghe.incoming().enumerate() {
                let Ok(mut s) = s else { return };
                let mut buf = Vec::new();
                let mut tam = [0u8; 4096];
                while !buf.windows(4).any(|w| w == b"\r\n\r\n") {
                    match s.read(&mut tam) {
                        Ok(0) | Err(_) => break,
                        Ok(n) => buf.extend_from_slice(&tam[..n]),
                    }
                }
                let chu = String::from_utf8_lossy(&buf).into_owned();
                let duong = chu.split(' ').nth(1).unwrap_or("").split('?').next().unwrap_or("").to_string();
                let auth = chu
                    .lines()
                    .find_map(|d| d.strip_prefix("authorization: ").or_else(|| d.strip_prefix("Authorization: ")))
                    .unwrap_or("")
                    .to_string();
                g.lock().unwrap().push(format!("{duong} {auth}").trim().to_string());
                if let Some((ma, than)) = tra(&duong, i) {
                    let _ = write!(
                        s,
                        "HTTP/1.1 {ma} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{than}",
                        than.len()
                    );
                }
                let _ = s.shutdown(std::net::Shutdown::Both);
            }
        });
        (goc, ghi)
    }

    fn tep_token(ten: &str, noi_dung: &str) -> std::path::PathBuf {
        let p = std::env::temp_dir().join(format!("van-hanh-thu-drive-{ten}-{}.json", std::process::id()));
        fs::write(&p, noi_dung).unwrap();
        p
    }

    const THE_CON_HAN: &str =
        r#"{"client_id": "c", "client_secret": "s", "refresh_token": "r", "token": "cu", "expiry": "2999-01-01T00:00:00Z"}"#;
    const THE_HET_HAN: &str = r#"{"client_id": "c", "client_secret": "s", "refresh_token": "r", "token": "cu"}"#;

    #[test]
    fn thu_drive_cac_nhanh() {
        let ok = r#"{"user": {"emailAddress": "x"}}"#.to_string();
        let moi = r#"{"access_token": "moi", "expires_in": 3600}"#.to_string();

        // token còn hạn → không làm mới, about 200
        let (g, ghi) = may_gia(move |_, _| Some((200, ok.clone())));
        let t = tep_token("on", THE_CON_HAN);
        assert_eq!(thu_drive(&t, &g), ("on", String::new()));
        assert_eq!(*ghi.lock().unwrap(), ["/drive/v3/about Bearer cu"]);

        // không có expiry = hết hạn (google-auth) → làm mới trước; about 401 mãi → làm mới 2 lần rồi báo token
        let m = moi.clone();
        let (g, ghi) = may_gia(move |d, _| Some(if d == "/token" { (200, m.clone()) } else { (401, "{}".into()) }));
        let t = tep_token("401", THE_HET_HAN);
        assert_eq!(thu_drive(&t, &g), ("token", "HTTP 401".to_string()));
        let ds = ghi.lock().unwrap().clone();
        assert_eq!(ds.iter().filter(|x| x.starts_with("/token")).count(), 3);
        assert_eq!(ds.iter().filter(|x| x.starts_with("/drive/v3/about")).count(), 3);

        // about 401 rồi làm mới mất mạng → TransportError (google-auth), không phải tên lỗi requests
        let (g, _) = may_gia(|d, _| if d == "/token" { None } else { Some((401, "{}".into())) });
        let t = tep_token("transport", THE_CON_HAN);
        assert_eq!(thu_drive(&t, &g), ("tam", "TransportError".to_string()));

        // about mất mạng → tên lỗi requests
        let (g, _) = may_gia(|_, _| None);
        assert_eq!(thu_drive(&t, &g), ("tam", "ConnectionError".to_string()));

        // làm mới bị từ chối → token, câu google-auth
        let (g, _) = may_gia(|_, _| {
            Some((
                400,
                r#"{"error": "invalid_grant", "error_description": "Token has been expired or revoked."}"#.into(),
            ))
        });
        let t = tep_token("tu-choi", THE_HET_HAN);
        assert_eq!(
            thu_drive(&t, &g),
            ("token", "invalid_grant: Token has been expired or revoked.".to_string())
        );

        // 403 quá hạn mức → tạm; 403 khác → token; 500 → tạm
        for (ma, than, loai) in [
            (403, r#"{"error": {"errors": [{"reason": "userRateLimitExceeded"}]}}"#, "tam"),
            (403, r#"{"error": {"errors": [{"reason": "insufficientPermissions"}]}}"#, "token"),
            (500, "{}", "tam"),
        ] {
            let (g, _) = may_gia(move |_, _| Some((ma, than.to_string())));
            let t = tep_token("403", THE_CON_HAN);
            assert_eq!(thu_drive(&t, &g), (loai, format!("HTTP {ma}")));
        }

        // file token hỏng / không phải đối tượng / không có
        let t = tep_token("hong", "{");
        assert_eq!(thu_drive(&t, "http://127.0.0.1:9"), ("token", "file token hỏng".to_string()));
        let t = tep_token("mang", "[1]");
        assert_eq!(thu_drive(&t, "http://127.0.0.1:9"), ("tam", "AttributeError".to_string()));
        let khong = std::env::temp_dir().join(format!("van-hanh-thu-drive-khong-{}.json", std::process::id()));
        assert_eq!(thu_drive(&khong, "http://127.0.0.1:9"), ("tam", "FileNotFoundError".to_string()));
        for ten in ["on", "401", "transport", "tu-choi", "403", "hong", "mang"] {
            let _ = fs::remove_file(std::env::temp_dir().join(format!("van-hanh-thu-drive-{ten}-{}.json", std::process::id())));
        }
    }

    #[test]
    fn loi_drive_sang_loi_kho_nhu_ban_truoc() {
        let e = std::io::Error::from_raw_os_error(21);
        let k = LoiKho::from(LoiDrive::Tep(e, "/a/b".into()));
        assert_eq!(k.kieu, "IsADirectoryError");
        assert!(k.cau.starts_with("[Errno 21] ") && k.cau.ends_with(": '/a/b'"), "{}", k.cau);
        let k = LoiKho::from(LoiDrive::Khac("JSONDecodeError", "expected value at line 1 column 1".into()));
        assert_eq!(
            (k.kieu.as_str(), k.cau.as_str()),
            ("JSONDecodeError", "Expecting value: line 1 column 1 (char 0)")
        );
        let k = LoiKho::from(LoiDrive::MatKetNoi("x".into()));
        assert_eq!((k.kieu.as_str(), k.cau.as_str()), ("KhoMatKetNoi", "x"));
    }
}
