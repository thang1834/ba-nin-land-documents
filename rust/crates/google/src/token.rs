//! Access token OAuth người dùng từ file `authorized_user` của google-auth (token tài khoản kho, phạm vi `drive.file`) — như
//! `google.oauth2.credentials.Credentials.from_authorized_user_info` + `refresh`:
//!
//! - cần `refresh_token`, `client_id`, `client_secret`; `token` / `expiry` có thì dùng, `expiry` trống thì coi như đã hết hạn;
//! - token "còn hạn" khi còn hơn 3 phút 45 giây (`REFRESH_THRESHOLD`); không có hạn (Google không trả `expires_in`) thì dùng mãi;
//! - làm mới: POST `<oauth2>/token` thân form `grant_type=refresh_token`, `client_id`, `client_secret`, `refresh_token`, `scope` (nếu
//!   có phạm vi), `rapt` (nếu file có `rapt_token`); `token_uri` trong file bị bỏ qua (google-auth luôn dùng địa chỉ của Google);
//! - làm mới lỗi thử lại được (500 / 503 / 504 / 408 / 429, hay `error` / `error_description` là `internal_failure`, `server_error`,
//!   `temporarily_unavailable`) thì gửi tối đa 3 lần, chờ 1 rồi 2 giây ± 10 % (`ExponentialBackoff`); lỗi mạng lúc làm mới trả ngay
//!   `Loi::Mang` (google-auth: `TransportError` — `drive_rest` thử lại cả lượt).
//!
//! Token mới chỉ giữ trong bộ nhớ, không ghi lại file (như bản Python).

use std::future::Future;
use std::path::Path;

use chrono::{DateTime, NaiveDateTime, TimeDelta, Utc};
use serde_json::Value;
use tokio::sync::Mutex;

use crate::https::{Https, YeuCau};
use crate::loi::{Loi, LoiToken};
use crate::thu_lai::{Ngu, ngau_nhien, ngu_that};

/// Nơi lấy access token cho `Https::gui_token`.
pub trait NguonToken: Send + Sync {
    /// Token còn hạn thì trả luôn, không thì làm mới. `bi_tu_choi` = token vừa bị Google trả 401: làm mới nếu token đang giữ vẫn là
    /// nó, đã khác (lượt khác vừa làm mới) thì trả token đang giữ — nhiều lượt cùng nhận 401 chỉ làm mới một lần.
    fn token(&self, bi_tu_choi: Option<&str>) -> impl Future<Output = Result<String, Loi>> + Send;
}

/// `_helpers.REFRESH_THRESHOLD`.
const SOM_HON: TimeDelta = TimeDelta::seconds(3 * 60 + 45);
const SO_LAN_LAM_MOI: u32 = 3;
const MA_THU_LAI: [u16; 5] = [500, 503, 504, 408, 429];
const LOI_THU_LAI: [&str; 3] = ["internal_failure", "server_error", "temporarily_unavailable"];

struct TrangThai {
    token: Option<String>,
    refresh_token: String,
    het_han: Option<DateTime<Utc>>,
}

pub struct TokenTep {
    http: Https,
    client_id: String,
    client_secret: String,
    pham_vi: Vec<String>,
    rapt: Option<String>,
    trang_thai: Mutex<TrangThai>,
    ngu: Ngu,
}

fn chuoi(info: &Value, khoa: &str) -> Option<String> {
    info.get(khoa).and_then(Value::as_str).map(str::to_string)
}

/// `expiry` của google-auth: bỏ `Z`, bỏ phần lẻ giây, `%Y-%m-%dT%H:%M:%S` theo giờ UTC.
fn doc_han(s: &str) -> Result<DateTime<Utc>, Loi> {
    let bo_z = s.trim_end_matches('Z');
    let goc = bo_z.split('.').next().unwrap_or(bo_z);
    NaiveDateTime::parse_from_str(goc, "%Y-%m-%dT%H:%M:%S")
        .map(|t| t.and_utc())
        .map_err(|_| Loi::Json(format!("expiry của token sai dạng: {s}")))
}

impl TokenTep {
    /// Đọc file token (JSON `authorized_user`). `pham_vi` rỗng thì lấy `scopes` trong file (như `from_authorized_user_info`).
    pub fn doc(duong_dan: &Path, pham_vi: &[&str], http: Https) -> Result<Self, Loi> {
        let chu = std::fs::read_to_string(duong_dan)?;
        let info: Value = serde_json::from_str(&chu).map_err(|e| Loi::Json(format!("file token không phải JSON ({e})")))?;
        TokenTep::tu_json(&info, pham_vi, http)
    }

    pub fn tu_json(info: &Value, pham_vi: &[&str], http: Https) -> Result<Self, Loi> {
        let Some(o) = info.as_object() else {
            return Err(Loi::Json("file token không phải JSON object".into()));
        };
        let mut thieu: Vec<&str> = ["client_id", "client_secret", "refresh_token"]
            .into_iter()
            .filter(|k| !o.contains_key(*k))
            .collect();
        thieu.sort_unstable();
        if !thieu.is_empty() {
            return Err(Loi::Json(format!(
                "Authorized user info was not in the expected format, missing fields {}.",
                thieu.join(", ")
            )));
        }
        let (Some(client_id), Some(client_secret), Some(refresh_token)) =
            (chuoi(info, "client_id"), chuoi(info, "client_secret"), chuoi(info, "refresh_token"))
        else {
            return Err(Loi::Token(LoiToken {
                thong_bao: "The credentials do not contain the necessary fields need to refresh the access token. You must \
                            specify refresh_token, token_uri, client_id, and client_secret."
                    .into(),
                thu_lai_duoc: false,
            }));
        };
        let het_han = match info.get("expiry").and_then(Value::as_str).filter(|s| !s.is_empty()) {
            Some(s) => doc_han(s)?,
            None => Utc::now() - SOM_HON,
        };
        let pham_vi: Vec<String> = if pham_vi.is_empty() {
            match info.get("scopes") {
                Some(Value::String(s)) => s.split(' ').map(str::to_string).collect(),
                Some(Value::Array(a)) => a.iter().filter_map(Value::as_str).map(str::to_string).collect(),
                _ => Vec::new(),
            }
        } else {
            pham_vi.iter().map(|s| s.to_string()).collect()
        };
        Ok(TokenTep {
            http,
            client_id,
            client_secret,
            pham_vi,
            rapt: chuoi(info, "rapt_token"),
            trang_thai: Mutex::new(TrangThai {
                token: chuoi(info, "token"),
                refresh_token,
                het_han: Some(het_han),
            }),
            ngu: ngu_that(),
        })
    }

    /// Thay hàm ngủ giữa các lượt làm mới (test).
    pub fn voi_ngu(mut self, ngu: Ngu) -> Self {
        self.ngu = ngu;
        self
    }

    fn con_han(tt: &TrangThai) -> bool {
        tt.token.is_some() && tt.het_han.is_none_or(|h| Utc::now() < h - SOM_HON)
    }

    async fn lam_moi(&self, tt: &mut TrangThai) -> Result<(), Loi> {
        let url = format!("{}/token", self.http.goc().oauth2);
        let pham_vi = self.pham_vi.join(" ");
        let mut cap: Vec<(&str, &str)> = vec![
            ("grant_type", "refresh_token"),
            ("client_id", &self.client_id),
            ("client_secret", &self.client_secret),
            ("refresh_token", &tt.refresh_token),
        ];
        if !self.pham_vi.is_empty() {
            cap.push(("scope", &pham_vi));
        }
        if let Some(r) = &self.rapt {
            cap.push(("rapt", r));
        }
        let y = YeuCau::post(url).form(cap);

        let mut cho = 1.0f64;
        let mut ket_qua: (u16, Result<Value, String>) = (0, Err(String::new()));
        for lan in 0..SO_LAN_LAM_MOI {
            if lan > 0 {
                let lech = cho * 0.1;
                (self.ngu)(std::time::Duration::from_secs_f64(cho - lech + 2.0 * lech * ngau_nhien())).await;
                cho *= 2.0;
            }
            let p = self.http.gui(y.clone()).await?;
            let du_lieu = serde_json::from_slice::<Value>(&p.than).map_err(|_| p.chu());
            if p.ma == 200 {
                return self.nhan_token(tt, du_lieu);
            }
            let thu_lai = co_the_thu_lai(p.ma, &du_lieu);
            ket_qua = (p.ma, du_lieu);
            if !thu_lai {
                break;
            }
        }
        let (ma, du_lieu) = ket_qua;
        Err(Loi::Token(LoiToken {
            thong_bao: cau_loi(&du_lieu),
            thu_lai_duoc: co_the_thu_lai(ma, &du_lieu),
        }))
    }

    fn nhan_token(&self, tt: &mut TrangThai, du_lieu: Result<Value, String>) -> Result<(), Loi> {
        let khong_co = || {
            Loi::Token(LoiToken {
                thong_bao: "No access token in response.".into(),
                thu_lai_duoc: false,
            })
        };
        let d = du_lieu.map_err(|_| khong_co())?;
        let token = d.get("access_token").and_then(Value::as_str).ok_or_else(khong_co)?;
        let het_han = match d.get("expires_in") {
            None | Some(Value::Null) => None,
            Some(v) => {
                let sai = || Loi::Json(format!("expires_in sai dạng: {v}"));
                let giay = match v {
                    Value::String(s) => s.trim().parse::<i64>().map_err(|_| sai())? as f64,
                    _ => v.as_f64().ok_or_else(sai)?,
                };
                // số từ mạng: quá lớn thì báo lỗi (google-auth: OverflowError), không để tràn TimeDelta / DateTime (panic)
                let them = (giay.abs() < 1e12)
                    .then(|| TimeDelta::try_milliseconds((giay * 1000.0) as i64))
                    .flatten()
                    .and_then(|d| Utc::now().checked_add_signed(d))
                    .ok_or_else(sai)?;
                Some(them)
            }
        };
        tt.token = Some(token.to_string());
        tt.het_han = het_han;
        if let Some(r) = d.get("refresh_token").and_then(Value::as_str) {
            tt.refresh_token = r.to_string();
        }
        Ok(())
    }
}

/// = `_client._can_retry`.
fn co_the_thu_lai(ma: u16, du_lieu: &Result<Value, String>) -> bool {
    if MA_THU_LAI.contains(&ma) {
        return true;
    }
    let Ok(d) = du_lieu else { return false };
    let loi = d.get("error").and_then(Value::as_str).unwrap_or("");
    let mo_ta = d.get("error_description").and_then(Value::as_str).unwrap_or("");
    [loi, mo_ta].iter().any(|s| LOI_THU_LAI.contains(s))
}

/// = `_client._handle_error_response`: `"<error>: <error_description>"` (thiếu mô tả thì `None`), thân chữ nếu không phải JSON.
fn cau_loi(du_lieu: &Result<Value, String>) -> String {
    match du_lieu {
        Err(chu) => chu.clone(),
        Ok(d) => match d.get("error") {
            Some(e) => {
                let e = e.as_str().map(str::to_string).unwrap_or_else(|| e.to_string());
                let mo_ta = match d.get("error_description") {
                    None | Some(Value::Null) => "None".to_string(),
                    Some(Value::String(s)) => s.clone(),
                    Some(v) => v.to_string(),
                };
                format!("{e}: {mo_ta}")
            }
            None => d.to_string(),
        },
    }
}

impl NguonToken for TokenTep {
    async fn token(&self, bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        let mut tt = self.trang_thai.lock().await;
        let bi_401 = bi_tu_choi.is_some_and(|cu| tt.token.as_deref().is_none_or(|t| t == cu));
        if bi_401 || !TokenTep::con_han(&tt) {
            self.lam_moi(&mut tt).await?;
        }
        tt.token.clone().ok_or_else(|| {
            Loi::Token(LoiToken {
                thong_bao: "không có access token".into(),
                thu_lai_duoc: false,
            })
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn doc_han_nhu_google_auth() {
        let t = doc_han("2026-11-25T10:20:30.123456Z").unwrap();
        assert_eq!(t.to_rfc3339(), "2026-11-25T10:20:30+00:00");
        assert_eq!(doc_han("2026-11-25T10:20:30").unwrap(), t);
        assert!(doc_han("25/11/2026").is_err());
    }

    #[test]
    fn cau_loi_nhu_google_auth() {
        assert_eq!(
            cau_loi(&Ok(
                json!({"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
            )),
            "invalid_grant: Token has been expired or revoked."
        );
        assert_eq!(cau_loi(&Ok(json!({"error": "invalid_client"}))), "invalid_client: None");
        assert_eq!(cau_loi(&Err("<html>".into())), "<html>");
    }

    #[test]
    fn co_the_thu_lai_nhu_can_retry() {
        assert!(co_the_thu_lai(503, &Err(String::new())));
        assert!(co_the_thu_lai(408, &Ok(json!({}))));
        assert!(co_the_thu_lai(400, &Ok(json!({"error": "temporarily_unavailable"}))));
        assert!(co_the_thu_lai(
            400,
            &Ok(json!({"error": "x", "error_description": "internal_failure"}))
        ));
        assert!(!co_the_thu_lai(400, &Ok(json!({"error": "invalid_grant"}))));
        assert!(!co_the_thu_lai(502, &Ok(json!({}))));
        assert!(!co_the_thu_lai(401, &Err("x".into())));
    }
}
