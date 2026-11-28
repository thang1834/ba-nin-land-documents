//! Đọc phản hồi như `requests` (`resp.text`, `resp.json()`) và lấy chữ ra — `_call_openai`, `_parse_sse`, `_call_gemini` (phần sau khi
//! gửi).

use crate::KhongChac;
use crate::loi::{Hong, LoiNhaCungCap};
use crate::py::{self, J};

/// Phản hồi HTTP: mã, Content-Type (nhiều dòng thì nối ", " như urllib3), thân thô.
#[derive(Debug, Clone, Default)]
pub struct PhanHoi {
    pub ma: u16,
    pub loai_noi_dung: Option<String>,
    pub than: Vec<u8>,
}

/// Bảng mã `requests` chọn: từ charset của Content-Type, "text" → ISO-8859-1, "application/json" → utf-8, không có → đoán.
enum Ma {
    Doan,
    Rong,
    Utf8,
    Latin1,
    Ascii,
}

/// Tên bảng mã như codecs.lookup của Python chuẩn hóa → bảng mã bản Rust biết; tên khác → KhongChac.
fn bang_ma(ten: &str) -> Result<Ma, KhongChac> {
    let mut n = String::new();
    let mut gach = false;
    for c in ten.trim().to_lowercase().chars() {
        if c.is_alphanumeric() || c == '.' {
            if gach && !n.is_empty() {
                n.push('_');
            }
            gach = false;
            n.push(c);
        } else {
            gach = true;
        }
    }
    Ok(match n.as_str() {
        "utf_8" | "utf8" | "u8" | "utf" | "utf8_ucs2" | "utf8_ucs4" | "cp65001" => Ma::Utf8,
        "latin_1" | "latin1" | "iso8859_1" | "iso_8859_1" | "8859" | "cp819" | "l1" | "latin" | "iso_ir_100" | "csisolatin1"
        | "iso_8859_1_1987" | "ibm819" => Ma::Latin1,
        "ascii" | "us_ascii" | "646" | "ansi_x3.4_1968" | "ansi_x3_4_1968" | "ansi_x3.4_1986" | "cp367" | "csascii" | "ibm367"
        | "iso646_us" | "iso_646.irv_1991" | "iso_ir_6" | "us" => Ma::Ascii,
        _ => return Err(KhongChac("bảng mã lạ trong Content-Type")),
    })
}

impl PhanHoi {
    /// `get_encoding_from_headers` của requests
    fn ma(&self) -> Result<Ma, KhongChac> {
        let Some(ct) = self.loai_noi_dung.as_deref().filter(|c| !c.is_empty()) else {
            return Ok(Ma::Doan);
        };
        let mut cac = ct.split(';');
        let loai = py::strip(cac.next().unwrap_or(""));
        // Some(None): "charset" không có "=" — requests gán True rồi gọi True.strip → AttributeError
        let mut charset: Option<Option<String>> = None;
        for p in cac {
            let p = py::strip(p);
            if p.is_empty() {
                continue;
            }
            match p.find('=') {
                None if p.to_lowercase() == "charset" => charset = Some(None),
                None => {}
                Some(i) if p[..i].trim_matches(['"', '\'', ' ']).to_lowercase() == "charset" => {
                    charset = Some(Some(
                        p[i + 1..].trim_matches(['"', '\'', ' ']).trim_matches(['\'', '"']).to_string(),
                    ));
                }
                Some(_) => {}
            }
        }
        match charset {
            Some(None) => return Err(KhongChac("charset không có giá trị")),
            Some(Some(c)) => return if c.is_empty() { Ok(Ma::Rong) } else { bang_ma(&c) },
            None => {}
        }
        if loai.contains("text") {
            return Ok(Ma::Latin1);
        }
        if loai.contains("application/json") {
            return Ok(Ma::Utf8);
        }
        Ok(Ma::Doan)
    }

    /// `resp.text`
    pub fn van_ban(&self) -> Result<String, KhongChac> {
        if self.than.is_empty() {
            return Ok(String::new());
        }
        Ok(match self.ma()? {
            // requests đoán bằng charset_normalizer: cả chữ UTF-8 hợp lệ (CP949, mac_latin2…) lẫn ASCII có '~' / '\' (shift_jis) có thể
            // ra chữ khác — không đoán theo được
            Ma::Doan => return Err(KhongChac("không có bảng mã: requests đoán bằng charset_normalizer")),
            Ma::Rong | Ma::Utf8 => String::from_utf8_lossy(&self.than).into_owned(),
            Ma::Latin1 => self.than.iter().map(|b| char::from(*b)).collect(),
            Ma::Ascii => self
                .than
                .iter()
                .map(|b| if b.is_ascii() { char::from(*b) } else { '\u{fffd}' })
                .collect(),
        })
    }

    /// `resp.json()` → Some(giá trị), None khi requests ném lỗi JSON (ValueError).
    pub fn json(&self) -> Result<Option<J>, KhongChac> {
        if matches!(self.ma()?, Ma::Doan | Ma::Rong) && self.than.len() > 3 {
            let mau = &self.than[..4];
            if mau.contains(&0) || mau.starts_with(&[0xef, 0xbb, 0xbf]) || mau.starts_with(&[0xff, 0xfe]) || mau.starts_with(&[0xfe, 0xff])
            {
                return Err(KhongChac("thân JSON UTF-16 / UTF-32 / BOM"));
            }
            if let Ok(s) = std::str::from_utf8(&self.than) {
                return py::json_loads(s);
            }
        }
        py::json_loads(&self.van_ban()?)
    }

    fn la_sse(&self) -> bool {
        self.loai_noi_dung.as_deref().unwrap_or("").contains("text/event-stream")
    }
}

/// `_parse_sse`: ghép các delta content của stream SSE.
pub fn doc_sse(text: &str) -> Result<String, KhongChac> {
    let mut ra = String::new();
    let la = || KhongChac("SSE dạng lạ");
    for dong in py::cac_dong(text) {
        let Some(p) = py::strip(dong).strip_prefix("data:") else { continue };
        let p = py::strip(p);
        if p.is_empty() || p == "[DONE]" {
            continue;
        }
        let Some(d) = py::json_loads(p)? else { continue };
        if !matches!(d, J::Obj(_)) {
            return Err(la());
        }
        let choices = match d.get("choices") {
            None => continue,
            Some(J::Arr(a)) => a,
            Some(J::Str(s)) if s.is_empty() => continue,
            Some(J::Obj(o)) if o.is_empty() => continue,
            Some(_) => return Err(la()),
        };
        for ch in choices {
            if !matches!(ch, J::Obj(_)) {
                return Err(la());
            }
            // (ch.get(k) or {}).get('content'): giá trị đúng mà không phải dict → AttributeError
            let noi_dung = |k: &str| -> Result<Option<&J>, KhongChac> {
                match ch.get(k) {
                    Some(v @ J::Obj(_)) => Ok(v.get("content")),
                    Some(v) if v.that() => Err(la()),
                    _ => Ok(None),
                }
            };
            let mut manh = noi_dung("delta")?.filter(|v| v.that());
            if manh.is_none() {
                manh = noi_dung("message")?.filter(|v| v.that());
            }
            match manh {
                None => {}
                Some(J::Str(s)) => ra.push_str(s),
                Some(_) => return Err(la()),
            }
        }
    }
    Ok(ra)
}

/// Số đếm lấy từ thân một câu trả lời đạt — phần `ghi_goi` của bản Python đọc từ `data`: khối usage (`doc_usage`; None = "không rõ")
/// và tên mô hình câu trả lời ghi (None = dùng tên trong cấu hình).
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(crate) struct SoThan {
    /// (token vào, ra, tổng, phần vào đã nhớ đệm)
    pub(crate) token: Option<[i64; 4]>,
    pub(crate) model: Option<String>,
}

/// `_so(d, *khoa)`: số nguyên không âm đầu tiên theo các tên khóa; thiếu / kiểu lạ → 0.
fn so(d: &J, khoa: &[&str]) -> i64 {
    khoa.iter()
        .find_map(|k| match d.get(k) {
            Some(J::Int(i)) if *i >= 0 => Some(i64::try_from(*i).unwrap_or(i64::MAX)),
            _ => None,
        })
        .unwrap_or(0)
}

/// `doc_usage(data)`: khối đếm token của một câu trả lời — OpenAI `usage.prompt_tokens / completion_tokens / total_tokens` +
/// `prompt_tokens_details.cached_tokens`, kiểu Anthropic `input_tokens / output_tokens / cache_read_input_tokens`, Gemini
/// `usageMetadata.promptTokenCount / candidatesTokenCount / totalTokenCount / cachedContentTokenCount`. Không có / toàn số 0 / kiểu lạ
/// → None.
pub(crate) fn doc_usage(data: &J) -> Option<[i64; 4]> {
    let u = match data.get("usage") {
        Some(x) if x.that() => x,
        _ => data.get("usageMetadata")?,
    };
    if !matches!(u, J::Obj(_)) {
        return None;
    }
    let vao = so(u, &["prompt_tokens", "input_tokens", "promptTokenCount"]);
    let ra = so(u, &["completion_tokens", "output_tokens", "candidatesTokenCount"]);
    let tong = match so(u, &["total_tokens", "totalTokenCount"]) {
        0 => vao.saturating_add(ra),
        t => t,
    };
    if tong == 0 {
        return None;
    }
    let ct = ["prompt_tokens_details", "input_tokens_details"]
        .iter()
        .filter_map(|k| u.get(k))
        .find(|x| matches!(x, J::Obj(_)));
    let nho_dem = match ct.map_or(0, |c| so(c, &["cached_tokens"])) {
        0 => so(u, &["cache_read_input_tokens", "cachedContentTokenCount", "cached_tokens"]),
        n => n,
    };
    Some([vao, ra, tong, nho_dem])
}

/// Phần `ghi_goi` đọc từ `data` (dict câu trả lời).
fn so_than(data: &J) -> SoThan {
    let model = match data.get("model") {
        Some(x) if x.that() => Some(x),
        _ => data.get("modelVersion"),
    };
    SoThan {
        token: doc_usage(data),
        model: match model {
            Some(J::Str(s)) if !s.is_empty() => Some(s.chars().take(80).collect()),
            _ => None,
        },
    }
}

/// `_than_dem(raw)`: thân JSON thường hoặc stream SSE (khối usage thường ở mẩu cuối) → dict chỉ gồm khối usage và tên mô hình nếu có;
/// không đọc được → dict rỗng (có câu trả lời, không rõ số token). Không bao giờ báo lỗi: số đếm chỉ để đo.
pub(crate) fn than_dem(raw: &str) -> J {
    let mut out: Vec<(String, J)> = Vec::new();
    let dong: Vec<&str> = py::cac_dong(raw)
        .into_iter()
        .filter_map(|x| py::strip(x).strip_prefix("data:"))
        .collect();
    for doan in if dong.is_empty() { vec![raw] } else { dong } {
        let Ok(Some(d @ J::Obj(_))) = py::json_loads(doan) else { continue };
        for k in ["usage", "usageMetadata", "model", "modelVersion"] {
            if let Some(v) = d.get(k).filter(|v| v.that()) {
                out.retain(|(x, _)| x != k);
                out.push((k.to_string(), v.clone()));
            }
        }
    }
    J::Obj(out)
}

/// Phần đọc của `_call_openai` (sau `_classify_http`) → (chữ, số đếm của thân).
pub(crate) fn doc_openai(ten: &str, ph: &PhanHoi) -> Result<(String, SoThan), Hong> {
    let raw = ph.van_ban()?;
    if py::lstrip(&raw).starts_with("data:") || ph.la_sse() {
        return Ok((py::strip(&doc_sse(&raw)?).to_string(), so_than(&than_dem(&raw))));
    }
    let la = || LoiNhaCungCap::moi(ten, "phan_hoi_la", py::dau(&raw, 200));
    let Some(d) = ph.json()? else { return Err(la()) };
    let Some(c) = d
        .get("choices")
        .and_then(J::dau_tien)
        .and_then(|c| c.get("message"))
        .and_then(|m| m.get("content"))
    else {
        return Err(la());
    };
    match c {
        J::Str(s) => Ok((py::strip(s).to_string(), so_than(&d))),
        c if !c.that() => Ok((String::new(), so_than(&d))),
        _ => Err(KhongChac("content không phải chuỗi").into()),
    }
}

/// Phần đọc của `_call_gemini` (sau `_classify_http`) → (chữ, số đếm của thân).
pub(crate) fn doc_gemini(ten: &str, ph: &PhanHoi) -> Result<(String, SoThan), Hong> {
    let Some(d) = ph.json()? else {
        return Err(LoiNhaCungCap::moi(ten, "phan_hoi_la", py::dau(&ph.van_ban()?, 200)));
    };
    let Some(parts) = d
        .get("candidates")
        .and_then(J::dau_tien)
        .and_then(|c| c.get("content"))
        .and_then(|c| c.get("parts"))
    else {
        return Err(LoiNhaCungCap::moi(ten, "phan_hoi_la", py::dau(&d.str_py()?, 200)));
    };
    let la = || Hong::KhongChac(KhongChac("parts dạng lạ"));
    let mut cac = Vec::new();
    match parts {
        J::Arr(a) => {
            for p in a {
                match (p, p.get("text")) {
                    (J::Obj(_), None) => cac.push(""),
                    (J::Obj(_), Some(J::Str(s))) => cac.push(s.as_str()),
                    _ => return Err(la()),
                }
            }
        }
        J::Str(s) if s.is_empty() => {}
        J::Obj(o) if o.is_empty() => {}
        _ => return Err(la()),
    }
    Ok((py::strip(&cac.join("\n")).to_string(), so_than(&d)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ph(ct: Option<&str>, than: &str) -> PhanHoi {
        PhanHoi {
            ma: 200,
            loai_noi_dung: ct.map(str::to_string),
            than: than.as_bytes().to_vec(),
        }
    }

    #[test]
    fn bang_ma_nhu_requests() {
        assert_eq!(ph(Some("text/event-stream"), "ắ").van_ban().ok().as_deref(), Some("áº¯"));
        assert_eq!(ph(Some("text/plain; charset=\"UTF-8\""), "ắ").van_ban().ok().as_deref(), Some("ắ"));
        assert_eq!(ph(Some("application/json"), "ắ").van_ban().ok().as_deref(), Some("ắ"));
        // không Content-Type: requests đoán (charset_normalizer) — bản Rust không theo được, trừ thân rỗng
        assert!(ph(None, "ắ").van_ban().is_err() && ph(Some("application/problem+json"), "~").van_ban().is_err());
        assert_eq!(ph(None, "").van_ban().ok().as_deref(), Some(""));
        assert!(ph(Some("text/plain; charset=cp1258"), "x").van_ban().is_err());
        assert!(ph(Some("text/plain; charset"), "x").van_ban().is_err());
    }

    #[test]
    fn openai_va_sse() {
        let j = ph(
            Some("application/json"),
            r#"{"choices": [{"message": {"content": "  Số: 12 \n"}}]}"#,
        );
        assert_eq!(doc_openai("c", &j).ok().map(|x| x.0).as_deref(), Some("Số: 12"));
        let s = ph(
            Some("text/event-stream; charset=utf-8"),
            "data: {\"choices\": [{\"delta\": {\"content\": \"Xin \"}}]}\n\ndata: {\"choices\": [{\"delta\": {\"content\": \"chào\"}}]}\ndata: [DONE]\n",
        );
        assert_eq!(doc_openai("c", &s).ok().map(|x| x.0).as_deref(), Some("Xin chào"));
        assert!(matches!(
            doc_openai("c", &ph(Some("application/json"), "{}")),
            Err(Hong::Ncc(LoiNhaCungCap { loai: "phan_hoi_la", .. }))
        ));
        assert_eq!(
            doc_openai(
                "c",
                &ph(Some("application/json"), r#"{"choices": [{"message": {"content": null}}]}"#)
            )
            .ok()
            .map(|x| x.0)
            .as_deref(),
            Some("")
        );
        assert!(matches!(
            doc_openai(
                "c",
                &ph(Some("application/json"), r#"{"choices": [{"message": {"content": [1]}}]}"#)
            ),
            Err(Hong::KhongChac(_))
        ));
        assert!(doc_sse("data: [1]").is_err());
        // kiểm chéo: delta đúng thì bỏ qua message (cả message lạ); delta rỗng / 0 mới lấy message
        assert_eq!(
            doc_sse(
                r#"data: {"choices": [{"delta": {"content": "D"}, "message": {"content": "M"}}, {"delta": {"content": "E"}, "message": 5}, {"delta": {"content": 0}, "message": {"content": "N"}}]}"#
            )
            .ok()
            .as_deref(),
            Some("DEN")
        );
        assert_eq!(doc_sse("data: {x\ndata: {}").ok().as_deref(), Some(""));
    }

    #[test]
    fn gemini() {
        let j = ph(
            None,
            r#"{"candidates": [{"content": {"parts": [{"text": "a"}, {}, {"text": "b "}]}}]}"#,
        );
        assert_eq!(doc_gemini("g", &j).ok().map(|x| x.0).as_deref(), Some("a\n\nb"));
        match doc_gemini("g", &ph(None, r#"{"candidates": []}"#)) {
            Err(Hong::Ncc(e)) => assert_eq!(e.to_string(), "g: phan_hoi_la {'candidates': []}"),
            x => panic!("{x:?}"),
        }
        assert!(matches!(
            doc_gemini("g", &ph(None, r#"{"candidates": [{"content": {"parts": "ab"}}]}"#)),
            Err(Hong::KhongChac(_))
        ));
    }

    #[test]
    fn usage_nhu_doc_usage_python() {
        let u = |s: &str| doc_usage(&py::json_loads(s).ok().flatten().unwrap_or(J::Null));
        assert_eq!(
            u(
                r#"{"usage": {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200, "prompt_tokens_details": {"cached_tokens": 300}}}"#
            ),
            Some([1000, 200, 1200, 300])
        );
        // kiểu Anthropic, không có total
        assert_eq!(
            u(r#"{"usage": {"input_tokens": 7, "output_tokens": 3, "cache_read_input_tokens": 5}}"#),
            Some([7, 3, 10, 5])
        );
        assert_eq!(
            u(
                r#"{"usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 1, "totalTokenCount": 12, "cachedContentTokenCount": 4}}"#
            ),
            Some([9, 1, 12, 4])
        );
        // trường thiếu / kiểu lạ → 0
        assert_eq!(
            u(r#"{"usage": {"prompt_tokens": 5, "completion_tokens": "x", "prompt_tokens_details": null}}"#),
            Some([5, 0, 5, 0])
        );
        // không có số nào dùng được: "không rõ"
        for la in [
            "null",
            "[]",
            "\"x\"",
            "{}",
            r#"{"usage": null}"#,
            r#"{"usage": "x"}"#,
            r#"{"usage": {}}"#,
            r#"{"usage": {"prompt_tokens": 0, "total_tokens": 0}}"#,
            r#"{"usage": {"prompt_tokens": -4, "completion_tokens": true, "total_tokens": 1.5}}"#,
        ] {
            assert_eq!(u(la), None, "{la}");
        }
    }

    #[test]
    fn than_dem_sse_va_than_la() {
        let sse = "data: {\"choices\": [], \"model\": \"m-that\"}\n\ndata: {\"usage\": {\"prompt_tokens\": 11, \"completion_tokens\": 2, \"total_tokens\": 13}}\n\ndata: [DONE]\n";
        let d = than_dem(sse);
        assert_eq!(doc_usage(&d), Some([11, 2, 13, 0]));
        assert_eq!(d.get("model"), Some(&J::Str("m-that".into())));
        for la in ["không phải JSON", "[1]", "", "data: {x"] {
            assert_eq!(than_dem(la), J::Obj(Vec::new()), "{la}");
        }
        // thân lồng rất sâu (bản Python: RecursionError khi đọc để đếm): chỉ là "không rõ", không hỏng lời gọi
        let sau = "[".repeat(5000);
        assert_eq!(than_dem(&sau), J::Obj(Vec::new()));
        assert_eq!(
            than_dem(&format!("data: {sau}\ndata: {{\"model\": \"m\"}}")).get("model"),
            Some(&J::Str("m".into()))
        );
    }
}
