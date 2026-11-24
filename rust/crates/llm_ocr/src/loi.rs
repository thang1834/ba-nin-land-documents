//! Phân loại lỗi HTTP và nguyên nhân trang chưa OCR — `_classify_http`, `thong_diep_loi`, `_gon`, `nguyen_nhan`, `mo_ta_nguyen_nhan`,
//! `is_quota_error`, `is_timeout_error` của `llm_ocr.py`.

use std::fmt;
use std::sync::LazyLock;

use regex::Regex;

use crate::KhongChac;
use crate::py::{self, J};
use crate::tra_loi::PhanHoi;

/// `ProviderError`: loại lỗi của một nhà cung cấp ('khong_duoc_phep', 'tai_khoan_9router', 'het_han_muc', 'loi_may_chu', 'loi_khac',
/// 'phan_hoi_la', 'phan_hoi_rong').
#[derive(Debug, Clone, PartialEq)]
pub struct LoiNhaCungCap {
    pub ten: String,
    pub loai: &'static str,
    pub chi_tiet: String,
}

impl LoiNhaCungCap {
    pub(crate) fn moi(ten: &str, loai: &'static str, chi_tiet: impl Into<String>) -> Hong {
        Hong::Ncc(LoiNhaCungCap {
            ten: ten.to_string(),
            loai,
            chi_tiet: chi_tiet.into(),
        })
    }
}

impl fmt::Display for LoiNhaCungCap {
    /// `str(ProviderError)`: f'{provider}: {kind} {detail}'.strip()
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(py::strip(&format!("{}: {} {}", self.ten, self.loai, self.chi_tiet)))
    }
}

/// Một lời gọi hỏng: lỗi nhà cung cấp (như Python) hoặc dạng bản Rust không chắc làm trùng.
#[derive(Debug)]
pub(crate) enum Hong {
    Ncc(LoiNhaCungCap),
    KhongChac(KhongChac),
}

impl From<KhongChac> for Hong {
    fn from(k: KhongChac) -> Hong {
        Hong::KhongChac(k)
    }
}

type Re = LazyLock<Result<Regex, regex::Error>>;

/// `\s` / `\S` của `re` Python (str.isspace) trong lớp ký tự Rust
const S: &str = r"\s\x1c-\x1f";

static RE_LOI_XAC_THUC: Re = LazyLock::new(|| {
    Regex::new(
        r"(?i)\[40[13]\]|invalidated oauth token|unauthori[sz]ed|invalid_api_key|token (?:has )?expired|expired token|no active credentials",
    )
});
static RE_MODEL_9ROUTER: Re = LazyLock::new(|| Regex::new(&format!(r"^[{S}]*\[([^\]{S}]+/[^\]{S}]+)\]")));
static RE_THONG_DIEP: Re = LazyLock::new(|| Regex::new(&format!(r#""message"[{S}]*:[{S}]*"((?:[^"\\]|\\.)*)""#)));
static RE_MA_HTTP: Re = LazyLock::new(|| Regex::new(r"loi_may_chu HTTP (\d{3})"));
static RE_TAI_KHOAN: Re = LazyLock::new(|| Regex::new(&format!(r"tài khoản ([^{S}]+/[^{S}]+) trong 9router")));
static RE_DAU_LOI: Re = LazyLock::new(|| Regex::new(r"^LLM không đọc được(, dùng Tesseract)?: "));

fn re(r: &'static Re) -> Result<&'static Regex, KhongChac> {
    r.as_ref().map_err(|_| KhongChac("biểu thức chính quy hỏng"))
}

/// `_gon`: gộp khoảng trắng, cắt ở ranh giới từ (không cắt giữa chữ).
pub fn gon(s: &str, n: usize) -> String {
    let s = py::gop_trang(s);
    if s.chars().count() <= n {
        return s;
    }
    let d = py::dau(&s, n);
    let d = d.rsplit_once(' ').map_or(d, |(a, _)| a);
    format!("{}…", d.trim_end_matches([' ', ',', ';', ':', '.']))
}

/// `thong_diep_loi`: thông điệp lỗi trong thân phản hồi → (thông điệp gọn, tài khoản/model "[a/b]" nếu có).
pub fn thong_diep_loi(body: &str) -> Result<(String, String), KhongChac> {
    let mut msg = body.to_string();
    if let Some(d) = py::json_loads(body)? {
        let e = match &d {
            J::Obj(_) => d.get("error").unwrap_or(&d),
            _ => &d,
        };
        msg = match e {
            J::Obj(_) => {
                let mut chon = None;
                for k in ["message", "detail"] {
                    match e.get(k) {
                        Some(J::Str(s)) if !s.is_empty() => {
                            chon = Some(s.clone());
                            break;
                        }
                        // thông điệp không phải chuỗi: Python ném TypeError ở re.match (không bắt) — để bản Python làm
                        Some(v) if v.that() => return Err(KhongChac("thông điệp lỗi không phải chuỗi")),
                        _ => {}
                    }
                }
                chon.unwrap_or_else(|| {
                    let mut s = String::new();
                    e.dumps(&mut s);
                    s
                })
            }
            _ => e.str_py()?,
        };
    }
    let tk = re(&RE_MODEL_9ROUTER)?
        .captures(&msg)
        .and_then(|c| c.get(1))
        .map(|m| m.as_str().to_string())
        .unwrap_or_default();
    if let Some(trong) = re(&RE_THONG_DIEP)?
        .captures_iter(&msg)
        .last()
        .and_then(|c| c.get(1))
        .map(|m| m.as_str().to_string())
    {
        msg = py::giai_chuoi_json(&trong)?.unwrap_or(trong);
    }
    Ok((gon(&msg, 160), tk))
}

/// `_classify_http(name, resp)`: thân chỉ giải mã khi cần (bản Python giải mã cả khi 200 / 401 / 403 nhưng không dùng, và không bao
/// giờ lỗi; bản Rust có bảng mã không theo được).
pub(crate) fn phan_loai(ten: &str, ph: &PhanHoi) -> Result<(), Hong> {
    if matches!(ph.ma, 200 | 401 | 403) {
        return phan_loai_http(ten, ph.ma, "");
    }
    phan_loai_http(ten, ph.ma, &ph.van_ban()?)
}

/// `_classify_http(name, resp)` trên mã và `resp.text`: Ok khi 200.
pub(crate) fn phan_loai_http(ten: &str, ma: u16, van_ban: &str) -> Result<(), Hong> {
    if ma == 401 || ma == 403 {
        return Err(LoiNhaCungCap::moi(
            ten,
            "khong_duoc_phep",
            format!("HTTP {ma}: khóa API sai hoặc không có quyền"),
        ));
    }
    if ma == 200 {
        return Ok(());
    }
    let body = py::dau(van_ban, 2000);
    let (msg, tk) = thong_diep_loi(body)?;
    // IGNORECASE của Python coi İ (U+0130) và ı (U+0131) là i; lớp chữ hoa / thường của Rust thì không
    let so_xac_thuc = body.replace(['\u{130}', '\u{131}'], "i");
    if re(&RE_LOI_XAC_THUC)?.is_match(&so_xac_thuc) {
        let tk = if tk.is_empty() { "phía sau combo" } else { tk.as_str() };
        return Err(LoiNhaCungCap::moi(
            ten,
            "tai_khoan_9router",
            format!(
                "HTTP {ma}: tài khoản {tk} trong 9router mất đăng nhập ({}) — mở dashboard 9router đăng nhập lại tài khoản đó",
                gon(&msg, 90)
            ),
        ));
    }
    let low = body.to_lowercase();
    if ma == 429
        || body.contains("RESOURCE_EXHAUSTED")
        || body.contains("insufficient_quota")
        || low.contains("rate limit")
        || low.contains("reached the limit")
        || low.contains("quota")
    {
        return Err(LoiNhaCungCap::moi(ten, "het_han_muc", format!("HTTP {ma}: {}", py::dau(body, 120))));
    }
    if ma >= 500 {
        let them = if msg.is_empty() { String::new() } else { format!(": {msg}") };
        return Err(LoiNhaCungCap::moi(ten, "loi_may_chu", format!("HTTP {ma}{them}")));
    }
    Err(LoiNhaCungCap::moi(ten, "loi_khac", format!("HTTP {ma}: {}", py::dau(body, 300))))
}

/// Nguyên nhân trang chưa OCR — log Bước 4 gom theo đó.
pub const NGUYEN_NHAN: [(&str, &str); 6] = [
    ("het_han_muc", "9router hết hạn mức"),
    ("tai_khoan_9router", "tài khoản trong 9router mất đăng nhập"),
    ("khoa_sai", "khóa API sai / không có quyền"),
    ("may_chu", "9router lỗi máy chủ (HTTP 5xx)"),
    ("het_gio", "hết giờ chờ / lỗi mạng"),
    ("khac", "lỗi khác"),
];
/// Họ lỗi "9router lỗi / quá tải"
pub const QUA_TAI: [&str; 2] = ["may_chu", "het_gio"];
/// Yêu cầu thử (thu_model) gặp các loại này: Bước 4 không chạy
pub const LOI_DUNG_SOM: [&str; 3] = ["tai_khoan_9router", "khong_duoc_phep", "het_han_muc"];

fn nhan(khoa: &str) -> Option<&'static str> {
    NGUYEN_NHAN.iter().find(|(k, _)| *k == khoa).map(|(_, v)| *v)
}

/// `is_quota_error`
pub fn is_quota_error(err: &str) -> bool {
    err.contains("het_han_muc")
}

/// `is_timeout_error`
pub fn is_timeout_error(err: &str) -> bool {
    err.contains("mạng")
}

/// `nguyen_nhan`: chuỗi lỗi của một trang chưa OCR → khóa NGUYEN_NHAN.
pub fn nguyen_nhan(err: &str) -> &'static str {
    if is_quota_error(err) {
        return "het_han_muc";
    }
    for (khoa, dau) in [
        ("tai_khoan_9router", "tai_khoan_9router"),
        ("khoa_sai", "khong_duoc_phep"),
        ("may_chu", "loi_may_chu"),
    ] {
        if err.contains(dau) {
            return khoa;
        }
    }
    if is_timeout_error(err) { "het_gio" } else { "khac" }
}

/// `mo_ta_nguyen_nhan`: nhãn gọn của một nguyên nhân cho log, chi tiết lấy từ các chuỗi lỗi của trang loại đó.
pub fn mo_ta_nguyen_nhan(khoa: &str, loi: &[String]) -> Result<String, KhongChac> {
    let mac_dinh = || nhan(khoa).unwrap_or(khoa).to_string();
    match khoa {
        "may_chu" => {
            let r = re(&RE_MA_HTTP)?;
            let mut ma: Vec<&str> = loi
                .iter()
                .flat_map(|e| r.captures_iter(e).filter_map(|c| c.get(1)).map(|m| m.as_str()))
                .collect();
            ma.sort_unstable();
            ma.dedup();
            Ok(if ma.is_empty() {
                mac_dinh()
            } else {
                format!("9router lỗi máy chủ HTTP {}", ma.join("/"))
            })
        }
        "tai_khoan_9router" => {
            let r = re(&RE_TAI_KHOAN)?;
            let tk = loi.iter().find_map(|e| r.captures(e).and_then(|c| c.get(1)).map(|m| m.as_str()));
            Ok(tk.map_or_else(mac_dinh, |tk| format!("tài khoản {tk} trong 9router mất đăng nhập")))
        }
        "khac" if !loi.is_empty() => {
            let bo = re(&RE_DAU_LOI)?.replace(&loi[0], "");
            let dau = bo.split(" | ").next().unwrap_or("");
            Ok(if py::strip(dau).is_empty() {
                mac_dinh()
            } else {
                format!("lỗi khác: {}", gon(dau, 70))
            })
        }
        _ => Ok(mac_dinh()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn loi(ma: u16, body: &str) -> LoiNhaCungCap {
        match phan_loai_http("combo", ma, body) {
            Err(Hong::Ncc(e)) => e,
            x => panic!("{x:?}"),
        }
    }

    #[test]
    fn phan_loai() {
        assert!(phan_loai_http("combo", 200, "").is_ok());
        assert_eq!(
            loi(401, "").to_string(),
            "combo: khong_duoc_phep HTTP 401: khóa API sai hoặc không có quyền"
        );
        let b = r#"{"error": {"message": "[codex/gpt-5.6-sol] [401]: {\"error\": {\"message\": \"Encountered invalidated oauth token for user, x\"}}"}}"#;
        let e = loi(503, b);
        assert_eq!(e.loai, "tai_khoan_9router");
        assert!(e.chi_tiet.contains("tài khoản codex/gpt-5.6-sol trong 9router"), "{}", e.chi_tiet);
        assert!(
            e.chi_tiet.contains("(Encountered invalidated oauth token for user, x)"),
            "{}",
            e.chi_tiet
        );
        assert_eq!(loi(429, "x").loai, "het_han_muc");
        assert_eq!(loi(400, "Quota exceeded").loai, "het_han_muc");
        assert_eq!(loi(502, r#"{"error": "bận"}"#).to_string(), "combo: loi_may_chu HTTP 502: bận");
        assert_eq!(loi(500, "").to_string(), "combo: loi_may_chu HTTP 500");
        assert_eq!(loi(418, "ấm").to_string(), "combo: loi_khac HTTP 418: ấm");
        assert!(matches!(
            phan_loai_http("c", 500, r#"{"error": {"message": 5}}"#),
            Err(Hong::KhongChac(_))
        ));
    }

    #[test]
    fn gon_cat_o_tu() {
        assert_eq!(gon("  a  b ", 160), "a b");
        assert_eq!(gon("một hai, ba bốn", 9), "một hai…");
        assert_eq!(gon("abcdef", 3), "abc…");
    }

    #[test]
    fn nguyen_nhan_va_mo_ta() {
        assert_eq!(nguyen_nhan("x: het_han_muc HTTP 429"), "het_han_muc");
        assert_eq!(nguyen_nhan("x: mạng ReadTimeout"), "het_gio");
        assert_eq!(nguyen_nhan(""), "khac");
        let l = vec![
            "a: loi_may_chu HTTP 503 | a: loi_may_chu HTTP 502".to_string(),
            "loi_may_chu HTTP 503".to_string(),
        ];
        assert_eq!(
            mo_ta_nguyen_nhan("may_chu", &l).ok().as_deref(),
            Some("9router lỗi máy chủ HTTP 502/503")
        );
        assert_eq!(
            mo_ta_nguyen_nhan("khac", &["LLM không đọc được: x: loi_khac HTTP 418 | y".into()])
                .ok()
                .as_deref(),
            Some("lỗi khác: x: loi_khac HTTP 418")
        );
        assert_eq!(mo_ta_nguyen_nhan("la", &[]).ok().as_deref(), Some("la"));
    }
}
