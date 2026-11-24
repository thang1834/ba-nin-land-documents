//! Gửi yêu cầu tới máy chủ trung tâm như `day_len.tao_gui` (httpx): thân JSON gọn như `httpx` (`ensure_ascii=False`, dấu ngăn `,` `:`),
//! đường dẫn mã hóa như `httpx.URL`, header `Authorization: Bearer <phiên>`, chờ 600 giây, không theo chuyển hướng. Phản hồi:
//! `tra_loi` — mã ≥ 400 → [`KhongDayDuoc`] mang khóa `loi` của thân (hay "máy chủ trả mã N"); thân không phải JSON → `{}`.

use std::time::Duration;

use cau_hinh::json::{self, J, Tu};
use loi::py;

/// Một mục không đẩy được: câu máy chủ trả hay câu lỗi mạng (`day_len.KhongDayDuoc`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct KhongDayDuoc(pub String);

/// Thân yêu cầu.
pub enum Than {
    Rong,
    /// `json=`: đã ghi gọn
    Json(String),
    /// `content=`
    Byte(Vec<u8>),
}

/// `gui(method, đường, json=None, content=None)`.
pub trait Gui {
    fn gui(&mut self, method: &str, duong: &str, than: Than) -> Result<J, KhongDayDuoc>;
}

/// `tra_loi(ma, r)`
pub fn tra_loi(ma: u16, than: &[u8]) -> Result<J, KhongDayDuoc> {
    let v = json::doc_byte(than).unwrap_or_else(|_| J::Tu(Tu::default()));
    if ma >= 400 {
        let loi = v.lay("loi").filter(|x| x.co()).map(J::str);
        return Err(KhongDayDuoc(loi.unwrap_or_else(|| format!("máy chủ trả mã {ma}"))));
    }
    Ok(v)
}

// ---------------------------------------------------------------- JSON gọn
/// Số thực không ghi được (`allow_nan=False`).
#[derive(Debug)]
pub struct SoLa;

/// `json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False)`
pub fn gon(v: &J) -> Result<String, SoLa> {
    let mut ra = String::new();
    ghi(v, &mut ra)?;
    Ok(ra)
}

fn ghi(v: &J, ra: &mut String) -> Result<(), SoLa> {
    match v {
        J::Rong => ra.push_str("null"),
        J::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
        J::Nguyen(n) => *ra += &n.to_string(),
        J::Lon(s) => *ra += s,
        J::Thuc(x) if !x.is_finite() => return Err(SoLa),
        J::Thuc(x) => *ra += &py::repr(*x),
        J::Chu(s) => chuoi(s, ra),
        J::Ds(d) => {
            ra.push('[');
            for (i, x) in d.iter().enumerate() {
                if i > 0 {
                    ra.push(',');
                }
                ghi(x, ra)?;
            }
            ra.push(']');
        }
        J::Tu(t) => {
            ra.push('{');
            for (i, (k, x)) in t.0.iter().enumerate() {
                if i > 0 {
                    ra.push(',');
                }
                chuoi(k, ra);
                ra.push(':');
                ghi(x, ra)?;
            }
            ra.push('}');
        }
    }
    Ok(())
}

/// Chuỗi JSON như `json.dumps(ensure_ascii=False)`.
fn chuoi(s: &str, ra: &mut String) {
    ra.push('"');
    for c in s.chars() {
        match c {
            '"' => ra.push_str("\\\""),
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            '\u{8}' => ra.push_str("\\b"),
            '\u{c}' => ra.push_str("\\f"),
            c if (c as u32) < 0x20 => *ra += &format!("\\u{:04x}", c as u32),
            c => ra.push(c),
        }
    }
    ra.push('"');
}

/// Có số thực NaN / vô cực ở đâu đó (httpx từ chối gửi).
pub fn co_so_la(v: &J) -> bool {
    match v {
        J::Thuc(x) => !x.is_finite(),
        J::Ds(d) => d.iter().any(co_so_la),
        J::Tu(t) => t.0.iter().any(|(_, x)| co_so_la(x)),
        _ => false,
    }
}

// ---------------------------------------------------------------- đường dẫn
/// Một đoạn tên đi vào đường dẫn (mã phiên, tên bảng) mà bản Rust mã hóa chắc như httpx: không có `%`, `#`, `?`, `\`, ký tự điều
/// khiển, không phải "." / "..".
pub fn doan_chac(s: &str) -> bool {
    !s.is_empty() && s != "." && s != ".." && !s.chars().any(|c| matches!(c, '%' | '#' | '?' | '\\' | '/') || c.is_control())
}

/// Đường dẫn như httpx gửi: byte ngoài `A-Za-z0-9-._~!$&'()*+,;=:@/` thành `%XX`.
pub fn ma_hoa(duong: &str) -> String {
    let mut ra = String::with_capacity(duong.len());
    for b in duong.bytes() {
        if b.is_ascii_alphanumeric() || b"-._~!$&'()*+,;=:@/".contains(&b) {
            ra.push(char::from(b));
        } else {
            ra += &format!("%{b:02X}");
        }
    }
    ra
}

// ---------------------------------------------------------------- HTTP thật
/// Máy khách HTTP (reqwest chặn): như `httpx.Client(base_url, headers={'Authorization': …}, timeout=600)`.
pub struct May {
    goc: String,
    phien: String,
    kh: reqwest::blocking::Client,
}

impl May {
    /// `may_chu` đã bỏ "/" cuối; None khi không dựng được máy khách (bản Python làm).
    pub fn moi(may_chu: &str, phien: &str) -> Option<May> {
        let kh = reqwest::blocking::Client::builder()
            .timeout(Duration::from_secs(600))
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .ok()?;
        Some(May {
            goc: may_chu.to_string(),
            phien: phien.to_string(),
            kh,
        })
    }
}

/// `type(e).__name__` của lỗi httpx gần nhất.
fn ten_loi(e: &reqwest::Error) -> &'static str {
    if e.is_timeout() {
        if e.is_connect() { "ConnectTimeout" } else { "ReadTimeout" }
    } else if e.is_connect() {
        "ConnectError"
    } else if e.is_builder() {
        "UnsupportedProtocol"
    } else if e.is_body() || e.is_decode() {
        "ReadError"
    } else {
        "RemoteProtocolError"
    }
}

impl Gui for May {
    fn gui(&mut self, method: &str, duong: &str, than: Than) -> Result<J, KhongDayDuoc> {
        let mang = |e: &reqwest::Error| KhongDayDuoc(format!("không tới được máy chủ ({})", ten_loi(e)));
        let url = format!("{}{}", self.goc, ma_hoa(duong));
        let m = reqwest::Method::from_bytes(method.as_bytes()).map_err(|_| KhongDayDuoc(format!("phương thức lạ {method}")))?;
        let mut yc = self.kh.request(m, url).header("Authorization", format!("Bearer {}", self.phien));
        yc = match than {
            Than::Rong => yc,
            Than::Json(s) => yc.header("Content-Type", "application/json").body(s.into_bytes()),
            Than::Byte(b) => yc.body(b),
        };
        let r = yc.send().map_err(|e| mang(&e))?;
        let ma = r.status().as_u16();
        let b = r.bytes().map_err(|e| mang(&e))?;
        tra_loi(ma, &b)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn json_gon_nhu_httpx() {
        let mut t = Tu::default();
        t.dat("a", "rà \"x\"\n\u{1}");
        t.dat("b", J::Ds(vec![J::Thuc(1.0), J::Thuc(0.1), J::Nguyen(-3), J::Rong, J::Dung(true)]));
        assert_eq!(
            gon(&J::Tu(t)).ok().as_deref(),
            Some(r#"{"a":"rà \"x\"\n\u0001","b":[1.0,0.1,-3,null,true]}"#)
        );
        assert!(gon(&J::Thuc(f64::NAN)).is_err());
    }

    #[test]
    fn duong_nhu_httpx() {
        assert_eq!(
            ma_hoa("/api/v1/nhap/phien-ocr/3/bang/rà soát an đức.xlsx"),
            "/api/v1/nhap/phien-ocr/3/bang/r%C3%A0%20so%C3%A1t%20an%20%C4%91%E1%BB%A9c.xlsx"
        );
        assert!(!doan_chac("a%b") && !doan_chac("..") && doan_chac("ocr_thon_a"));
    }

    #[test]
    fn tra_loi_nhu_python() {
        assert_eq!(
            tra_loi(200, b"{\"id\":3}").ok().and_then(|v| v.lay("id").cloned()),
            Some(J::Nguyen(3))
        );
        assert_eq!(tra_loi(409, b"{\"loi\":\"kh\xc3\xb4ng\"}"), Err(KhongDayDuoc("không".into())));
        assert_eq!(tra_loi(502, b"<html>"), Err(KhongDayDuoc("máy chủ trả mã 502".into())));
        assert_eq!(tra_loi(200, b""), Ok(J::Tu(Tu::default())));
    }
}
