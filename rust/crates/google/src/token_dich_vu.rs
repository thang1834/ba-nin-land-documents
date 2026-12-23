//! Access token của service account Google (khóa JSON `client_email` + `private_key` PEM) — như
//! `trung_tam/dong_bo_tdp.DriveServiceAccount._lay_token`: JWT RS256 tự ký (graviola, không thêm dependency),
//! đổi lấy access token ở `<oauth2>/token`, giữ trong bộ nhớ tới 60 giây trước hạn.
//!
//! Khác bản Python: file khóa đọc và phân tích ngay lúc dựng (Python đọc lười ở lượt lấy token đầu tiên);
//! JWT viết JSON gọn thay vì `json.dumps` mặc định (Google nhận cả hai, chữ ký tính trên đúng chuỗi đã gửi).

use std::path::Path;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base64::Engine;
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use graviola::signing::rsa::SigningKey;
use serde_json::Value;
use tokio::sync::Mutex;

use crate::https::{Https, YeuCau};
use crate::loi::{Loi, LoiToken};
use crate::token::NguonToken;

/// `aud` của JWT như bản Python (địa chỉ đổi token của Google, kể cả khi máy chủ giả của test đứng thay).
const AUD: &str = "https://oauth2.googleapis.com/token";
/// Làm mới sớm 60 giây trước hạn (`time.time() < self._het - 60` của bản Python).
const SOM_HON: Duration = Duration::from_secs(60);

struct TrangThai {
    token: Option<String>,
    het: Option<Instant>,
}

pub struct TokenDichVu {
    http: Https,
    client_email: String,
    khoa: SigningKey,
    pham_vi: String,
    trang_thai: Mutex<TrangThai>,
}

/// PEM `-----BEGIN PRIVATE KEY-----` (PKCS#8, dạng khóa service account của Google) hay
/// `-----BEGIN RSA PRIVATE KEY-----` (PKCS#1) → khóa ký RSA.
fn khoa_tu_pem(pem: &str) -> Result<SigningKey, Loi> {
    let mut pkcs1 = false;
    let mut b64 = String::new();
    for dong in pem.lines() {
        let dong = dong.trim();
        if dong.starts_with("-----BEGIN") {
            pkcs1 = dong.contains("RSA PRIVATE KEY");
        } else if !dong.starts_with("-----") && !dong.contains(':') {
            b64.push_str(dong);
        }
    }
    let der = STANDARD
        .decode(&b64)
        .map_err(|_| Loi::Json("private_key của service account không phải PEM base64".into()))?;
    let khoa = if pkcs1 {
        SigningKey::from_pkcs1_der(&der)
    } else {
        SigningKey::from_pkcs8_der(&der)
    };
    khoa.map_err(|_| Loi::Json("private_key của service account không đọc được (không phải khóa RSA PKCS#8/PKCS#1)".into()))
}

impl TokenDichVu {
    /// Đọc file khóa JSON của service account. File không đọc được → [`Loi::Io`] (nơi gọi báo "chưa có khóa"
    /// như bản Python bắt `OSError`); JSON / khóa sai dạng → [`Loi::Json`].
    pub fn doc(duong_dan: &Path, pham_vi: &str, http: Https) -> Result<Self, Loi> {
        let chu = std::fs::read_to_string(duong_dan)?;
        let info: Value = serde_json::from_str(&chu).map_err(|e| Loi::Json(format!("file khóa service account không phải JSON ({e})")))?;
        TokenDichVu::tu_json(&info, pham_vi, http)
    }

    pub fn tu_json(info: &Value, pham_vi: &str, http: Https) -> Result<Self, Loi> {
        let client_email = info
            .get("client_email")
            .and_then(Value::as_str)
            .ok_or_else(|| Loi::Json("file khóa service account thiếu client_email".into()))?;
        let private_key = info
            .get("private_key")
            .and_then(Value::as_str)
            .ok_or_else(|| Loi::Json("file khóa service account thiếu private_key".into()))?;
        Ok(TokenDichVu {
            http,
            client_email: client_email.to_string(),
            khoa: khoa_tu_pem(private_key)?,
            pham_vi: pham_vi.to_string(),
            trang_thai: Mutex::new(TrangThai { token: None, het: None }),
        })
    }

    /// JWT RS256 ký bằng khóa service account: `{iss, scope, aud, iat, exp = iat + 3600}` như bản Python.
    fn jwt(&self, bay_gio: u64) -> Result<String, Loi> {
        let b64 = |b: &[u8]| URL_SAFE_NO_PAD.encode(b);
        let dau = b64(br#"{"alg":"RS256","typ":"JWT"}"#);
        let than = b64(serde_json::json!({
            "iss": self.client_email,
            "scope": self.pham_vi,
            "aud": AUD,
            "iat": bay_gio,
            "exp": bay_gio + 3600,
        })
        .to_string()
        .as_bytes());
        let ky_du_lieu = format!("{dau}.{than}");
        let mut dem = vec![0u8; self.khoa.modulus_len_bytes()];
        let chu_ky = self
            .khoa
            .sign_pkcs1_sha256(&mut dem, ky_du_lieu.as_bytes())
            .map_err(|_| Loi::Json("không ký được JWT bằng khóa service account".into()))?;
        Ok(format!("{ky_du_lieu}.{}", b64(chu_ky)))
    }

    async fn lam_moi(&self, tt: &mut TrangThai) -> Result<(), Loi> {
        let bay_gio = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or_default();
        let jwt = self.jwt(bay_gio)?;
        let y = YeuCau::post(format!("{}/token", self.http.goc().oauth2)).form([
            ("grant_type", "urn:ietf:params:oauth:grant-type:jwt-bearer"),
            ("assertion", jwt.as_str()),
        ]);
        let p = self.http.gui(y).await?;
        if p.ma != 200 {
            // bản Python: DongBoLoi(502, 'Google từ chối khóa service account Drive…') — nơi gọi dịch từ Loi::Token
            return Err(Loi::Token(LoiToken {
                thong_bao: format!("Google trả HTTP {} khi đổi JWT service account lấy access token", p.ma),
                thu_lai_duoc: false,
            }));
        }
        let d = p.json()?;
        let token = d
            .get("access_token")
            .and_then(Value::as_str)
            .ok_or_else(|| Loi::Json("Google không trả access_token cho service account".into()))?;
        let song = d.get("expires_in").and_then(Value::as_u64).unwrap_or(3600);
        tt.token = Some(token.to_string());
        tt.het = Some(Instant::now() + Duration::from_secs(song));
        Ok(())
    }
}

impl NguonToken for TokenDichVu {
    async fn token(&self, bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        let mut tt = self.trang_thai.lock().await;
        let con_han = tt.token.is_some() && tt.het.is_some_and(|h| Instant::now() + SOM_HON < h);
        let bi_tu_choi_dung_token_nay = bi_tu_choi.is_some() && tt.token.as_deref() == bi_tu_choi;
        if !con_han || bi_tu_choi_dung_token_nay {
            self.lam_moi(&mut tt).await?;
        }
        tt.token
            .clone()
            .ok_or_else(|| Loi::Json("không lấy được access token service account".into()))
    }
}

#[cfg(test)]
mod test {
    use super::*;
    use graviola::signing::rsa::{KeySize, VerifyingKey};

    /// Khóa RSA giả dựng lúc chạy test (không khóa thật): (PEM PKCS#8, khóa công khai để kiểm chữ ký).
    fn khoa_gia() -> (String, VerifyingKey) {
        let khoa = SigningKey::generate(KeySize::Rsa2048).unwrap();
        let cong_khai = khoa.public_key();
        let mut dem = vec![0u8; 8192];
        let der = khoa.to_pkcs8_der(&mut dem).unwrap().to_vec();
        let b64 = STANDARD.encode(&der);
        let mut pem = String::from("-----BEGIN PRIVATE KEY-----\n");
        for khuc in b64.as_bytes().chunks(64) {
            pem.push_str(std::str::from_utf8(khuc).unwrap());
            pem.push('\n');
        }
        pem.push_str("-----END PRIVATE KEY-----\n");
        (pem, cong_khai)
    }

    fn dich_vu(pem: &str) -> TokenDichVu {
        let info = serde_json::json!({"client_email": "sa@du-an.iam.gserviceaccount.com", "private_key": pem});
        let http = Https::moi(crate::https::CauHinh::default()).unwrap();
        TokenDichVu::tu_json(&info, "https://www.googleapis.com/auth/drive", http).unwrap()
    }

    #[test]
    fn jwt_rs256_dung_claim_va_chu_ky() {
        let (pem, cong_khai) = khoa_gia();
        let dv = dich_vu(&pem);
        let jwt = dv.jwt(1_700_000_000).unwrap();
        let phan: Vec<&str> = jwt.split('.').collect();
        assert_eq!(phan.len(), 3);
        let giai = |s: &str| serde_json::from_slice::<Value>(&URL_SAFE_NO_PAD.decode(s).unwrap()).unwrap();
        assert_eq!(giai(phan[0]), serde_json::json!({"alg": "RS256", "typ": "JWT"}));
        assert_eq!(
            giai(phan[1]),
            serde_json::json!({
                "iss": "sa@du-an.iam.gserviceaccount.com",
                "scope": "https://www.googleapis.com/auth/drive",
                "aud": "https://oauth2.googleapis.com/token",
                "iat": 1_700_000_000,
                "exp": 1_700_003_600,
            })
        );
        let chu_ky = URL_SAFE_NO_PAD.decode(phan[2]).unwrap();
        cong_khai
            .verify_pkcs1_sha256(&chu_ky, format!("{}.{}", phan[0], phan[1]).as_bytes())
            .unwrap();
    }

    #[test]
    fn khoa_sai_dang_thi_loi_json_khong_panic() {
        for pem in [
            "",
            "khong-phai-pem",
            "-----BEGIN PRIVATE KEY-----\naGVsbG8=\n-----END PRIVATE KEY-----",
        ] {
            let info = serde_json::json!({"client_email": "sa@x", "private_key": pem});
            let http = Https::moi(crate::https::CauHinh::default()).unwrap();
            assert!(matches!(TokenDichVu::tu_json(&info, "scope", http), Err(Loi::Json(_))), "{pem:?}");
        }
        let http = Https::moi(crate::https::CauHinh::default()).unwrap();
        assert!(matches!(
            TokenDichVu::doc(Path::new("/khong/co/tep-khoa.json"), "scope", http),
            Err(Loi::Io(_))
        ));
    }
}
