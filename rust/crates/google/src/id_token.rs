//! Kiểm ID token Google của đăng nhập (`POST /dang-nhap/google`) — như `google.oauth2.id_token.verify_oauth2_token` mà
//! `trung_tam/xac_thuc.kiem_google` gọi, theo đúng thứ tự kiểm của `google.auth.jwt.decode`:
//!
//! 1. đúng 3 đoạn `header.payload.chữ ký` (base64 URL, có / không đệm), header và payload là JSON object;
//! 2. thuật toán RS256 (Google chỉ ký RS256); `kid` có thì phải có khóa đó, không có `kid` thì thử mọi khóa;
//! 3. chữ ký RSASSA-PKCS1-v1_5 SHA-256 (graviola `VerifyingKey`);
//! 4. `iat`, `exp` phải có; trước `iat` → chưa tới, sau `exp` → hết hạn (độ lệch đồng hồ 0, đúng giây `exp` vẫn còn hạn);
//! 5. `aud` ∈ `client_ids`; 6. `iss` ∈ {`accounts.google.com`, `https://accounts.google.com`}.
//!
//! `email` / `email_verified` do người gọi kiểm như cũ. Khác bản Python: khóa lấy từ `oauth2/v3/certs` (JWK: `n`, `e` — khỏi đọc
//! chứng thư X.509 của `oauth2/v1/certs`; Google dùng cùng bộ khóa cho hai địa chỉ) và nhớ theo `Cache-Control: max-age` thay vì tải lại
//! mỗi lần (tối đa một ngày); `kid` lạ khi bộ khóa đang nhớ thì tải lại một lần (Google vừa xoay khóa) — tối đa một lần mỗi
//! [`TAI_LAI_KID_LA`] cho cả tiến trình: token mang `kid` bịa không buộc được mỗi lượt một lần tải. Lúc tải không giữ khóa của bộ
//! đang nhớ: lượt có `kid` đã biết kiểm ngay bằng bộ đang nhớ, không xếp hàng sau lượt đang chờ mạng; nhiều lượt cùng cần tải thì
//! chỉ một lượt tải (các lượt kia chờ rồi dùng bộ vừa tải).

use std::sync::{Arc, PoisonError};
use std::time::{Duration, Instant};

use base64::Engine;
use base64::engine::{DecodePaddingMode, GeneralPurpose, GeneralPurposeConfig};
use graviola::signing::rsa::VerifyingKey;
use serde_json::{Map, Value};
use tokio::sync::Mutex;

use crate::https::{Https, YeuCau};
use crate::loi::{Loi, LoiIdToken};
use crate::thu_lai::loi_http;

pub const NOI_CAP: [&str; 2] = ["accounts.google.com", "https://accounts.google.com"];

/// Nhớ bộ khóa tối đa một ngày dù `max-age` lớn hơn (Google gửi khoảng 5–7 giờ): số từ mạng không được làm tràn `Instant` (panic).
const NHO_TOI_DA: u64 = 24 * 60 * 60;
/// `kid` lạ (không có trong bộ đang nhớ) buộc tải lại bộ khóa tối đa một lần mỗi bấy lâu.
pub const TAI_LAI_KID_LA: Duration = Duration::from_secs(60);

const B64: GeneralPurpose = GeneralPurpose::new(
    &base64::alphabet::URL_SAFE,
    GeneralPurposeConfig::new().with_decode_padding_mode(DecodePaddingMode::Indifferent),
);

struct Khoa {
    kid: Option<String>,
    khoa: VerifyingKey,
}

struct BoKhoa {
    khoa: Vec<Khoa>,
    het_luc: Instant,
}

#[derive(Default)]
struct Nho {
    bo: Option<Arc<BoKhoa>>,
    /// Lần tải lại gần nhất do `kid` lạ.
    kid_la_luc: Option<Instant>,
}

pub struct KiemIdToken {
    http: Https,
    url: String,
    /// Chỉ giữ trong lúc đọc / thay — không bao giờ qua một lần chờ mạng.
    nho: std::sync::Mutex<Nho>,
    /// Một lượt tải bộ khóa một lúc.
    tai: Mutex<()>,
}

/// Token đã tách, chưa kiểm.
struct Tach<'a> {
    kid: Option<String>,
    payload: Map<String, Value>,
    phan_ky: &'a [u8],
    chu_ky: Vec<u8>,
}

fn doan_json(doan: &str, ten: &str) -> Result<Map<String, Value>, LoiIdToken> {
    let byte = B64
        .decode(doan)
        .map_err(|_| LoiIdToken::SaiDang(format!("{ten} không phải base64")))?;
    match serde_json::from_slice::<Value>(&byte) {
        Ok(Value::Object(o)) => Ok(o),
        _ => Err(LoiIdToken::SaiDang(format!("{ten} không phải JSON object"))),
    }
}

fn tach(token: &str) -> Result<Tach<'_>, LoiIdToken> {
    let doan: Vec<&str> = token.split('.').collect();
    let [h, p, k] = doan.as_slice() else {
        return Err(LoiIdToken::SaiDang("không đủ 3 đoạn".into()));
    };
    let chu_ky = B64.decode(k).map_err(|_| LoiIdToken::SaiDang("chữ ký không phải base64".into()))?;
    let header = doan_json(h, "header")?;
    let payload = doan_json(p, "payload")?;
    match header.get("alg").and_then(Value::as_str) {
        Some("RS256") => {}
        alg => return Err(LoiIdToken::ThuatToan(alg.unwrap_or("").to_string())),
    }
    let kid = header
        .get("kid")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string);
    let phan_ky = &token.as_bytes()[..h.len() + 1 + p.len()];
    Ok(Tach {
        kid,
        payload,
        phan_ky,
        chu_ky,
    })
}

/// Số nguyên không dấu big-endian → INTEGER DER.
fn der_so(so: &[u8], ra: &mut Vec<u8>) {
    let bo_dau = so.iter().position(|b| *b != 0).unwrap_or(so.len().saturating_sub(1));
    let so = &so[bo_dau.min(so.len())..];
    let them_0 = so.first().is_none_or(|b| b & 0x80 != 0);
    ra.push(0x02);
    der_do_dai(so.len() + usize::from(them_0), ra);
    if them_0 {
        ra.push(0);
    }
    ra.extend_from_slice(so);
}

fn der_do_dai(n: usize, ra: &mut Vec<u8>) {
    if n < 0x80 {
        ra.push(n as u8);
        return;
    }
    let byte = n.to_be_bytes();
    let dau = byte.iter().position(|b| *b != 0).unwrap_or(byte.len() - 1);
    ra.push(0x80 | (byte.len() - dau) as u8);
    ra.extend_from_slice(&byte[dau..]);
}

/// JWK RSA (`n`, `e`) → khóa công khai PKCS#1 DER (`RSAPublicKey ::= SEQUENCE { modulus, publicExponent }`).
fn pkcs1_der(n: &[u8], e: &[u8]) -> Vec<u8> {
    let mut trong = Vec::with_capacity(n.len() + e.len() + 16);
    der_so(n, &mut trong);
    der_so(e, &mut trong);
    let mut ra = vec![0x30];
    der_do_dai(trong.len(), &mut ra);
    ra.extend_from_slice(&trong);
    ra
}

/// Bộ JWK → khóa RSA dùng để ký (bỏ khóa không phải RSA, `use` khác `sig`, `alg` khác RS256, hay không đọc được).
fn doc_jwk(bo: &Value) -> Vec<Khoa> {
    let Some(ds) = bo.get("keys").and_then(Value::as_array) else {
        return Vec::new();
    };
    ds.iter()
        .filter_map(|k| {
            let chu = |ten: &str| k.get(ten).and_then(Value::as_str);
            if chu("kty") != Some("RSA") || chu("use").is_some_and(|u| u != "sig") || chu("alg").is_some_and(|a| a != "RS256") {
                return None;
            }
            let n = B64.decode(chu("n")?).ok()?;
            let e = B64.decode(chu("e")?).ok()?;
            let khoa = VerifyingKey::from_pkcs1_der(&pkcs1_der(&n, &e)).ok()?;
            Some(Khoa {
                kid: chu("kid").map(str::to_string),
                khoa,
            })
        })
        .collect()
}

/// `Cache-Control: max-age=N` → N giây; `no-store` / `no-cache` / không có → 0 (không nhớ).
fn max_age(cc: Option<&str>) -> u64 {
    let Some(cc) = cc else { return 0 };
    let mut tuoi = 0;
    for phan in cc.split(',').map(str::trim) {
        let thap = phan.to_ascii_lowercase();
        if thap == "no-store" || thap == "no-cache" {
            return 0;
        }
        if let Some(n) = thap.strip_prefix("max-age=") {
            tuoi = n.trim_matches('"').parse().unwrap_or(0);
        }
    }
    tuoi
}

fn so(payload: &Map<String, Value>, ten: &str) -> Result<f64, LoiIdToken> {
    match payload.get(ten) {
        None => Err(LoiIdToken::SaiDang(format!("Token does not contain required claim {ten}"))),
        Some(v) => v.as_f64().ok_or_else(|| LoiIdToken::SaiDang(format!("{ten} không phải số"))),
    }
}

impl KiemIdToken {
    /// Khóa lấy ở `<www>/oauth2/v3/certs`.
    pub fn moi(http: Https) -> Self {
        let url = format!("{}/oauth2/v3/certs", http.goc().www);
        KiemIdToken {
            http,
            url,
            nho: std::sync::Mutex::new(Nho::default()),
            tai: Mutex::new(()),
        }
    }

    async fn tai_khoa(&self) -> Result<BoKhoa, Loi> {
        let p = self.http.gui(YeuCau::get(&self.url)).await?;
        if p.ma != 200 {
            return Err(loi_http(&p));
        }
        let tuoi = max_age(p.header_chu("cache-control"));
        Ok(BoKhoa {
            khoa: doc_jwk(&p.json()?),
            het_luc: Instant::now() + Duration::from_secs(tuoi.min(NHO_TOI_DA)),
        })
    }

    fn nho(&self) -> std::sync::MutexGuard<'_, Nho> {
        self.nho.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// Bộ đang nhớ còn hạn.
    fn con_han(&self) -> Option<Arc<BoKhoa>> {
        self.nho().bo.as_ref().filter(|b| b.het_luc > Instant::now()).cloned()
    }

    /// Bộ mới hơn `cu` (None: bộ nào còn hạn cũng được): lượt khác vừa tải trong lúc chờ thì dùng luôn, không thì tải.
    async fn bo_moi(&self, cu: Option<&Arc<BoKhoa>>) -> Result<Arc<BoKhoa>, Loi> {
        let _tai = self.tai.lock().await;
        if let Some(bo) = self.con_han()
            && cu.is_none_or(|c| !Arc::ptr_eq(c, &bo))
        {
            return Ok(bo);
        }
        let bo = Arc::new(self.tai_khoa().await?);
        self.nho().bo = Some(Arc::clone(&bo));
        Ok(bo)
    }

    /// Kiểm chữ ký bằng bộ khóa đang nhớ (hết hạn thì tải lại); `kid` lạ mà bộ khóa không mới tải thì tải lại một lần (tối đa một lần
    /// mỗi [`TAI_LAI_KID_LA`]).
    async fn kiem_chu_ky(&self, t: &Tach<'_>) -> Result<(), Loi> {
        let (bo, moi_tai) = match self.con_han() {
            Some(bo) => (bo, false),
            None => (self.bo_moi(None).await?, true),
        };
        let kiem = |bo: &BoKhoa| match &t.kid {
            Some(kid) => bo
                .khoa
                .iter()
                .find(|k| k.kid.as_deref() == Some(kid.as_str()))
                .map(|k| k.khoa.verify_pkcs1_sha256(&t.chu_ky, t.phan_ky).is_ok()),
            None => Some(bo.khoa.iter().any(|k| k.khoa.verify_pkcs1_sha256(&t.chu_ky, t.phan_ky).is_ok())),
        };
        let khong_co = || Loi::from(LoiIdToken::KhongCoKhoa(t.kid.clone().unwrap_or_default()));
        let ket_qua = match kiem(&bo) {
            None if moi_tai => return Err(khong_co()),
            None => {
                let duoc_tai = {
                    let mut n = self.nho();
                    let duoc = n.kid_la_luc.is_none_or(|l| l.elapsed() >= TAI_LAI_KID_LA);
                    if duoc {
                        n.kid_la_luc = Some(Instant::now());
                    }
                    duoc
                };
                if !duoc_tai {
                    return Err(khong_co());
                }
                let moi = self.bo_moi(Some(&bo)).await?;
                kiem(&moi)
            }
            co => co,
        };
        match ket_qua {
            Some(true) => Ok(()),
            Some(false) => Err(LoiIdToken::SaiChuKy.into()),
            None => Err(khong_co()),
        }
    }

    /// ID token → claims. `client_ids` rỗng thì mọi token sai `aud` (người gọi báo "chưa cấu hình" trước đó).
    pub async fn kiem(&self, id_token: &str, client_ids: &[String]) -> Result<Map<String, Value>, Loi> {
        let t = tach(id_token.trim())?;
        self.kiem_chu_ky(&t).await?;
        let p = &t.payload;
        let bay_gio = chrono::Utc::now().timestamp() as f64;
        let iat = so(p, "iat")?;
        let exp = so(p, "exp")?;
        if bay_gio < iat {
            return Err(LoiIdToken::ChuaToi.into());
        }
        if exp < bay_gio {
            return Err(LoiIdToken::HetHan.into());
        }
        let aud = p.get("aud");
        if !aud.and_then(Value::as_str).is_some_and(|a| client_ids.iter().any(|c| c == a)) {
            let a = aud
                .map(|v| v.as_str().map(str::to_string).unwrap_or_else(|| v.to_string()))
                .unwrap_or_default();
            return Err(LoiIdToken::SaiAud(a).into());
        }
        match p.get("iss").and_then(Value::as_str) {
            Some(iss) if NOI_CAP.contains(&iss) => Ok(t.payload),
            iss => Err(LoiIdToken::SaiIss(iss.unwrap_or("").to_string()).into()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn der_so_them_0_khi_bit_cao() {
        let mut r = Vec::new();
        der_so(&[0x80, 0x01], &mut r);
        assert_eq!(r, [0x02, 0x03, 0x00, 0x80, 0x01]);
        let mut r = Vec::new();
        der_so(&[0x00, 0x00, 0x01, 0x00, 0x01], &mut r);
        assert_eq!(r, [0x02, 0x03, 0x01, 0x00, 0x01]);
        let mut r = Vec::new();
        der_so(&[0, 0], &mut r);
        assert_eq!(r, [0x02, 0x01, 0x00]);
    }

    #[test]
    fn der_do_dai_dang_dai() {
        let mut r = Vec::new();
        der_do_dai(0x7f, &mut r);
        der_do_dai(0x80, &mut r);
        der_do_dai(0x1234, &mut r);
        assert_eq!(r, [0x7f, 0x81, 0x80, 0x82, 0x12, 0x34]);
    }

    #[test]
    fn max_age_doc_cache_control() {
        assert_eq!(max_age(Some("public, max-age=19800, must-revalidate, no-transform")), 19800);
        assert_eq!(max_age(Some("no-cache, max-age=10")), 0);
        assert_eq!(max_age(Some("private")), 0);
        assert_eq!(max_age(None), 0);
    }

    #[test]
    fn tach_bat_sai_dang() {
        assert!(matches!(tach("a.b"), Err(LoiIdToken::SaiDang(_))));
        assert!(matches!(tach("a.b.c.d"), Err(LoiIdToken::SaiDang(_))));
        let h = B64.encode(br#"{"alg":"HS256"}"#);
        let p = B64.encode(br#"{}"#);
        assert!(matches!(tach(&format!("{h}.{p}.")), Err(LoiIdToken::ThuatToan(a)) if a == "HS256"));
        let h = B64.encode(br#"[1]"#);
        assert!(matches!(tach(&format!("{h}.{p}.")), Err(LoiIdToken::SaiDang(_))));
        let h = B64.encode(br#"{"alg":"RS256","kid":"k1"}"#);
        let chuoi = format!("{h}.{p}.AAAA");
        let t = tach(&chuoi).unwrap();
        assert_eq!(t.kid.as_deref(), Some("k1"));
        assert_eq!(t.phan_ky, format!("{h}.{p}").as_bytes());
        assert_eq!(t.chu_ky, [0, 0, 0]);
    }
}
