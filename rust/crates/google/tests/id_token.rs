//! `KiemIdToken` với ID token giả ký bằng khóa thử, bộ khóa JWK phát từ máy chủ giả (`/oauth2/v3/certs`).

#![allow(clippy::unwrap_used, clippy::panic)] // hàm phụ của test nằm ngoài #[test]

mod chung;

use std::sync::{Arc, Mutex, OnceLock};

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD as B64;
use chung::{MayGia, TraLoi, chay};
use google::{KiemIdToken, Loi, LoiIdToken};
use graviola::signing::rsa::{KeySize, SigningKey};
use serde_json::{Value, json};

const CLIENT: &str = "123-web.apps.googleusercontent.com";

fn khoa_thu() -> &'static [SigningKey; 2] {
    static K: OnceLock<[SigningKey; 2]> = OnceLock::new();
    K.get_or_init(|| {
        [
            SigningKey::generate(KeySize::Rsa2048).unwrap(),
            SigningKey::generate(KeySize::Rsa2048).unwrap(),
        ]
    })
}

/// Đọc `RSAPublicKey ::= SEQUENCE { n INTEGER, e INTEGER }` (DER) → (n, e) không dấu.
fn n_e(k: &SigningKey) -> (Vec<u8>, Vec<u8>) {
    let mut buf = [0u8; 1100];
    let der = k.public_key().to_pkcs1_der(&mut buf).unwrap().to_vec();
    fn doc(d: &[u8]) -> (u8, &[u8], &[u8]) {
        let tag = d[0];
        let (dai, dau) = if d[1] < 0x80 {
            (d[1] as usize, 2)
        } else {
            let so = (d[1] & 0x7f) as usize;
            (d[2..2 + so].iter().fold(0usize, |a, b| a << 8 | *b as usize), 2 + so)
        };
        (tag, &d[dau..dau + dai], &d[dau + dai..])
    }
    let (t, trong, _) = doc(&der);
    assert_eq!(t, 0x30);
    let (_, n, con) = doc(trong);
    let (_, e, _) = doc(con);
    let bo0 = |x: &[u8]| x.iter().skip_while(|b| **b == 0).copied().collect::<Vec<u8>>();
    (bo0(n), bo0(e))
}

fn jwk(k: &SigningKey, kid: &str) -> Value {
    let (n, e) = n_e(k);
    json!({"kty": "RSA", "alg": "RS256", "use": "sig", "kid": kid, "n": B64.encode(n), "e": B64.encode(e)})
}

fn ky(k: &SigningKey, header: &Value, payload: &Value) -> String {
    let phan = format!("{}.{}", B64.encode(header.to_string()), B64.encode(payload.to_string()));
    let mut buf = [0u8; 512];
    let chu_ky = k.sign_pkcs1_sha256(&mut buf, phan.as_bytes()).unwrap();
    format!("{phan}.{}", B64.encode(chu_ky))
}

fn bay_gio() -> i64 {
    chrono::Utc::now().timestamp()
}

fn claims() -> Value {
    json!({
        "iss": "https://accounts.google.com",
        "aud": CLIENT,
        "sub": "1001",
        "email": "a@example.com",
        "email_verified": true,
        "iat": bay_gio() - 10,
        "exp": bay_gio() + 3600,
    })
}

fn token(payload: &Value) -> String {
    ky(&khoa_thu()[0], &json!({"alg": "RS256", "kid": "k1", "typ": "JWT"}), payload)
}

/// Máy giả phát bộ khóa `bo` (đổi được giữa chừng), `Cache-Control` theo `cc`.
async fn may_khoa(bo: Arc<Mutex<Value>>, cc: &'static str) -> MayGia {
    chay(move |y, _| {
        assert_eq!(y.duong_dan, "/oauth2/v3/certs");
        TraLoi::json(200, bo.lock().unwrap().clone()).header("Cache-Control", cc)
    })
    .await
}

async fn kiem_mot(t: &str) -> Result<serde_json::Map<String, Value>, Loi> {
    let bo = Arc::new(Mutex::new(json!({"keys": [jwk(&khoa_thu()[1], "k0"), jwk(&khoa_thu()[0], "k1")]})));
    let may = may_khoa(bo, "public, max-age=19800").await;
    KiemIdToken::moi(may.https()).kiem(t, &["khac".into(), CLIENT.into()]).await
}

fn loi(r: Result<serde_json::Map<String, Value>, Loi>) -> LoiIdToken {
    match r {
        Err(Loi::IdToken(e)) => e,
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn token_dung_tra_claims() {
    let tt = kiem_mot(&token(&claims())).await.unwrap();
    assert_eq!(tt["email"], "a@example.com");
    assert_eq!(tt["sub"], "1001");
    let mut c = claims();
    c["iss"] = json!("accounts.google.com");
    assert!(kiem_mot(&token(&c)).await.is_ok());
    // đúng giây exp vẫn còn hạn (latest < now mới hết)
    let mut c = claims();
    c["exp"] = json!(bay_gio() + 1);
    assert!(kiem_mot(&token(&c)).await.is_ok());
}

#[tokio::test]
async fn sai_chu_ky() {
    // ký bằng khóa khác mà vẫn ghi kid k1
    let t = ky(&khoa_thu()[1], &json!({"alg": "RS256", "kid": "k1"}), &claims());
    assert_eq!(loi(kiem_mot(&t).await), LoiIdToken::SaiChuKy);
    // sửa payload sau khi ký
    let t = token(&claims());
    let doan: Vec<&str> = t.split('.').collect();
    let mut c = claims();
    c["email"] = json!("ke-gian@example.com");
    let gia = format!("{}.{}.{}", doan[0], B64.encode(c.to_string()), doan[2]);
    assert_eq!(loi(kiem_mot(&gia).await), LoiIdToken::SaiChuKy);
}

#[tokio::test]
async fn khong_kid_thi_thu_moi_khoa() {
    let t = ky(&khoa_thu()[0], &json!({"alg": "RS256"}), &claims());
    assert!(kiem_mot(&t).await.is_ok());
}

#[tokio::test]
async fn sai_aud() {
    let mut c = claims();
    c["aud"] = json!("client-la.apps.googleusercontent.com");
    assert_eq!(
        loi(kiem_mot(&token(&c)).await),
        LoiIdToken::SaiAud("client-la.apps.googleusercontent.com".into())
    );
    let mut c = claims();
    c["aud"] = json!([CLIENT]);
    assert!(matches!(loi(kiem_mot(&token(&c)).await), LoiIdToken::SaiAud(_)));
    let bo = Arc::new(Mutex::new(json!({"keys": [jwk(&khoa_thu()[0], "k1")]})));
    let may = may_khoa(bo, "max-age=60").await;
    assert!(matches!(
        loi(KiemIdToken::moi(may.https()).kiem(&token(&claims()), &[]).await),
        LoiIdToken::SaiAud(_)
    ));
}

#[tokio::test]
async fn het_han_va_chua_toi() {
    let mut c = claims();
    c["exp"] = json!(bay_gio() - 5);
    assert_eq!(loi(kiem_mot(&token(&c)).await), LoiIdToken::HetHan);
    let mut c = claims();
    c["iat"] = json!(bay_gio() + 60);
    assert_eq!(loi(kiem_mot(&token(&c)).await), LoiIdToken::ChuaToi);
    let mut c = claims();
    c.as_object_mut().unwrap().remove("exp");
    assert!(matches!(loi(kiem_mot(&token(&c)).await), LoiIdToken::SaiDang(s) if s.contains("exp")));
}

#[tokio::test]
async fn iss_la() {
    let mut c = claims();
    c["iss"] = json!("https://accounts.example.com");
    assert_eq!(
        loi(kiem_mot(&token(&c)).await),
        LoiIdToken::SaiIss("https://accounts.example.com".into())
    );
    let mut c = claims();
    c.as_object_mut().unwrap().remove("iss");
    assert_eq!(loi(kiem_mot(&token(&c)).await), LoiIdToken::SaiIss(String::new()));
}

#[tokio::test]
async fn thuat_toan_va_dang_sai() {
    let t = ky(&khoa_thu()[0], &json!({"alg": "none", "kid": "k1"}), &claims());
    assert!(matches!(loi(kiem_mot(&t).await), LoiIdToken::ThuatToan(a) if a == "none"));
    assert!(matches!(loi(kiem_mot("abc").await), LoiIdToken::SaiDang(_)));
    assert!(matches!(loi(kiem_mot("a.b.c").await), LoiIdToken::SaiDang(_)));
}

#[tokio::test]
async fn nho_bo_khoa_theo_cache_control() {
    let bo = Arc::new(Mutex::new(json!({"keys": [jwk(&khoa_thu()[0], "k1")]})));
    let may = may_khoa(bo.clone(), "public, max-age=19800, must-revalidate, no-transform").await;
    let k = KiemIdToken::moi(may.https());
    for _ in 0..3 {
        k.kiem(&token(&claims()), &[CLIENT.into()]).await.unwrap();
    }
    assert_eq!(may.da_nhan().len(), 1);

    let may = may_khoa(bo, "no-cache").await;
    let k = KiemIdToken::moi(may.https());
    for _ in 0..2 {
        k.kiem(&token(&claims()), &[CLIENT.into()]).await.unwrap();
    }
    assert_eq!(may.da_nhan().len(), 2);
}

#[tokio::test]
async fn kid_la_thi_tai_lai_mot_lan() {
    // bộ đang nhớ chỉ có k0; Google xoay khóa sang k1
    let bo = Arc::new(Mutex::new(json!({"keys": [jwk(&khoa_thu()[1], "k0")]})));
    let may = may_khoa(bo.clone(), "max-age=19800").await;
    let k = KiemIdToken::moi(may.https());
    let t0 = ky(&khoa_thu()[1], &json!({"alg": "RS256", "kid": "k0"}), &claims());
    k.kiem(&t0, &[CLIENT.into()]).await.unwrap();
    *bo.lock().unwrap() = json!({"keys": [jwk(&khoa_thu()[1], "k0"), jwk(&khoa_thu()[0], "k1")]});
    k.kiem(&token(&claims()), &[CLIENT.into()]).await.unwrap();
    assert_eq!(may.da_nhan().len(), 2);
    // kid không có ở đâu: tải lại đúng một lần rồi báo
    let t9 = ky(&khoa_thu()[0], &json!({"alg": "RS256", "kid": "k9"}), &claims());
    assert_eq!(loi(k.kiem(&t9, &[CLIENT.into()]).await), LoiIdToken::KhongCoKhoa("k9".into()));
    assert_eq!(may.da_nhan().len(), 3);
}

#[tokio::test]
async fn khong_tai_duoc_khoa() {
    let may = chay(|_, _| TraLoi::moi(503, "bận")).await;
    let k = KiemIdToken::moi(may.https());
    assert!(matches!(
        k.kiem(&token(&claims()), &[CLIENT.into()]).await,
        Err(Loi::Http { ma: 503, .. })
    ));
}
