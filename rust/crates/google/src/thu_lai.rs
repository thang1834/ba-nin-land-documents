//! Thử lại như `scripts/kho/drive_rest.DriveRest._goi`: tối đa 8 lần khi 429 / 5xx / 403 có lý do quá hạn mức (`rateLimitExceeded`,
//! `userRateLimitExceeded`, `backendError`, `internalError`) hay lỗi mạng; chờ `Retry-After` (số giây) hoặc 2ⁿ + ngẫu nhiên, không quá
//! 64 giây. Như bản Python, lần thử cuối hỏng vẫn chờ một lượt rồi mới báo hết lần. Lỗi token (làm mới hỏng) không thử lại.

use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::time::Duration;

use crate::https::PhanHoi;
use crate::loi::Loi;

/// Hàm ngủ (test thay để khỏi chờ thật và ghi lại thời gian chờ).
pub type Ngu = Arc<dyn Fn(Duration) -> Pin<Box<dyn Future<Output = ()> + Send>> + Send + Sync>;

pub fn ngu_that() -> Ngu {
    Arc::new(|d| Box::pin(tokio::time::sleep(d)))
}

const LY_DO_THU_LAI: [&str; 4] = ["rateLimitExceeded", "userRateLimitExceeded", "backendError", "internalError"];

/// Số thực ngẫu nhiên trong [0, 1) (như `random.random()`); không lấy được số của hệ điều hành thì 0.
pub(crate) fn ngau_nhien() -> f64 {
    match getrandom::u64() {
        Ok(x) => (x >> 11) as f64 / (1u64 << 53) as f64,
        Err(_) => 0.0,
    }
}

/// Lý do Google ghi trong thân lỗi: `error.errors[0].reason`, không có thì `error.status` (= `drive_rest._reason`).
pub fn ly_do(than: &[u8]) -> Option<String> {
    let v: serde_json::Value = serde_json::from_slice(than).ok()?;
    let err = v.get("error")?;
    let tu_errors = err
        .get("errors")
        .and_then(|e| e.get(0))
        .and_then(|e| e.get("reason"))
        .and_then(|r| r.as_str())
        .filter(|s| !s.is_empty());
    let s = tu_errors.or_else(|| err.get("status").and_then(|s| s.as_str()).filter(|s| !s.is_empty()))?;
    Some(s.to_string())
}

/// = `drive_rest._should_retry`.
pub fn nen_thu_lai(p: &PhanHoi) -> bool {
    p.ma == 429 || p.ma >= 500 || (p.ma == 403 && ly_do(&p.than).is_some_and(|l| LY_DO_THU_LAI.contains(&l.as_str())))
}

/// Phản hồi lỗi → `Loi::Http` (lý do + 200 ký tự đầu của thân).
pub fn loi_http(p: &PhanHoi) -> Loi {
    Loi::Http {
        ma: p.ma,
        ly_do: ly_do(&p.than),
        chi_tiet: p.chu().chars().take(200).collect(),
    }
}

#[derive(Clone)]
pub struct ThuLai {
    pub so_lan: u32,
    pub tran: Duration,
    pub ngu: Ngu,
}

impl Default for ThuLai {
    fn default() -> Self {
        ThuLai {
            so_lan: 8,
            tran: Duration::from_secs(64),
            ngu: ngu_that(),
        }
    }
}

impl ThuLai {
    /// Thời gian chờ sau lần thử `lan` (đếm từ 0) — `drive_rest._cho`.
    pub fn thoi_gian_cho(&self, lan: u32, retry_after: Option<&str>) -> Duration {
        let tran = self.tran.as_secs_f64();
        let giay = match retry_after {
            Some(s) if !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) => s.parse::<f64>().unwrap_or(tran),
            _ => (2f64.powi(lan.min(62) as i32) + ngau_nhien()).min(tran),
        };
        Duration::from_secs_f64(giay.min(tran))
    }

    /// Gọi `goi` tới khi được mã trong `ok`, gặp lỗi không thử lại, hay hết lần.
    pub async fn chay<F, Fut>(&self, ok: &[u16], mut goi: F) -> Result<PhanHoi, Loi>
    where
        F: FnMut() -> Fut,
        Fut: Future<Output = Result<PhanHoi, Loi>>,
    {
        let mut cuoi: Option<Loi> = None;
        let mut han_muc = false;
        for lan in 0..self.so_lan {
            match goi().await {
                Ok(p) if ok.contains(&p.ma) => return Ok(p),
                Ok(p) if !nen_thu_lai(&p) => return Err(loi_http(&p)),
                Ok(p) => {
                    han_muc = p.ma == 429;
                    let cho = self.thoi_gian_cho(lan, p.header_chu("retry-after"));
                    cuoi = Some(loi_http(&p));
                    (self.ngu)(cho).await;
                }
                Err(e @ Loi::Mang { .. }) => {
                    han_muc = false;
                    cuoi = Some(e);
                    (self.ngu)(self.thoi_gian_cho(lan, None)).await;
                }
                Err(e) => return Err(e),
            }
        }
        let cuoi = cuoi.unwrap_or_else(|| Loi::CauHinh("số lần thử bằng 0".into()));
        Err(Loi::HetLanThu {
            so_lan: self.so_lan,
            han_muc,
            cuoi: Box::new(cuoi),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use reqwest::header::HeaderMap;

    fn ph(ma: u16, than: &str) -> PhanHoi {
        PhanHoi {
            ma,
            header: HeaderMap::new(),
            than: than.as_bytes().to_vec(),
        }
    }

    #[test]
    fn ly_do_doc_errors_roi_status() {
        assert_eq!(
            ly_do(br#"{"error":{"errors":[{"reason":"rateLimitExceeded"}],"status":"X"}}"#).as_deref(),
            Some("rateLimitExceeded")
        );
        assert_eq!(
            ly_do(br#"{"error":{"errors":[{}],"status":"PERMISSION_DENIED"}}"#).as_deref(),
            Some("PERMISSION_DENIED")
        );
        assert_eq!(ly_do(br#"{"error":{"code":403}}"#), None);
        assert_eq!(ly_do(b"<html>"), None);
        assert_eq!(ly_do(br#"{"error":"invalid_grant"}"#), None);
    }

    #[test]
    fn nen_thu_lai_nhu_drive_rest() {
        assert!(nen_thu_lai(&ph(429, "")));
        assert!(nen_thu_lai(&ph(500, "")));
        assert!(nen_thu_lai(&ph(503, "x")));
        assert!(nen_thu_lai(&ph(
            403,
            r#"{"error":{"errors":[{"reason":"userRateLimitExceeded"}]}}"#
        )));
        assert!(nen_thu_lai(&ph(403, r#"{"error":{"errors":[{"reason":"backendError"}]}}"#)));
        assert!(!nen_thu_lai(&ph(
            403,
            r#"{"error":{"errors":[{"reason":"insufficientFilePermissions"}]}}"#
        )));
        assert!(!nen_thu_lai(&ph(404, "")));
        assert!(!nen_thu_lai(&ph(401, "")));
    }

    #[test]
    fn thoi_gian_cho_retry_after_hoac_mu_hai() {
        let t = ThuLai::default();
        assert_eq!(t.thoi_gian_cho(0, Some("3")), Duration::from_secs(3));
        assert_eq!(t.thoi_gian_cho(0, Some("100")), Duration::from_secs(64));
        for lan in 0..6 {
            let d = t.thoi_gian_cho(lan, None).as_secs_f64();
            let co_so = 2f64.powi(lan as i32);
            assert!(d >= co_so && d < co_so + 1.0, "lần {lan}: {d}");
        }
        // Retry-After dạng ngày giờ / số thực thì không theo (str.isdigit() sai)
        let d = t.thoi_gian_cho(1, Some("1.5")).as_secs_f64();
        assert!((2.0..3.0).contains(&d));
        assert_eq!(t.thoi_gian_cho(6, None), Duration::from_secs(64));
        assert_eq!(t.thoi_gian_cho(40, None), Duration::from_secs(64));
    }

    #[test]
    fn loi_http_cat_200_ky_tu() {
        let dai = "á".repeat(300);
        match loi_http(&ph(404, &dai)) {
            Loi::Http {
                ma: 404,
                ly_do: None,
                chi_tiet,
            } => assert_eq!(chi_tiet.chars().count(), 200),
            khac => panic!("{khac:?}"),
        }
    }
}
