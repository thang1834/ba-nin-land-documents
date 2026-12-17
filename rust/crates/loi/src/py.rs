//! Những chỗ chuỗi và số của Python khác Rust. Kết quả theo Python 3.12 / 3.13 (Unicode 15.x); `tests/test_loi_rust.py` so từng mã ký tự.
//!
//! - Khoảng trắng (`str.strip`, `str.split`, `\s`): khoảng trắng Unicode **và** U+001C…U+001F (Rust không tính bốn ký tự này).
//! - `\d` là Nd mọi chữ viết ("٣" cũng khớp, `int("٣")` = 3); `str.isdigit()` thêm số mũ, số khoanh ("²", "①") mà `int()` không nhận.
//! - `\w` là chữ (L) + số (N) + "_", không gồm dấu rời (Mn): chữ dạng NFD bị cắt ở dấu. `\w` của crate regex gồm cả dấu nên không dùng.
//! - `$` của Python khớp cả trước "\n" cuối chuỗi; ở đây mọi chuỗi đã strip trước khi so nên như nhau.
//! - `re.IGNORECASE` gấp chữ từng ký tự như `(?i)`, trừ "İ" / "ı" ↔ "i": mẫu dùng `(?i)` ở đây không có chữ "i".
//! - `casefold()` là gấp đầy đủ (ß → ss), khác `to_lowercase`.
//! - `repr(float)`: dạng ngắn nhất, mũ khi ngoài [1e-4, 1e16); `round()` làm tròn nửa về số chẵn.
//! - So chuỗi: Python so theo mã ký tự, Rust so theo byte UTF-8 — cùng thứ tự.
//! - dict giữ thứ tự chèn (ở đây là `Vec` cặp); set duyệt theo băm (`crate::tap`).

use std::borrow::Cow;

use unicode_normalization::UnicodeNormalization;
use unicode_properties::{GeneralCategory, GeneralCategoryGroup, UnicodeGeneralCategory};

/// Mẫu regex cố định, dịch một lần; "~" là một ký tự `\s` của Python. Mẫu sai lộ ngay ở cargo test (mọi mẫu đều có ca chạy tới).
macro_rules! re {
    ($ten:ident, $mau:expr) => {
        static $ten: std::sync::LazyLock<regex::Regex> = std::sync::LazyLock::new(|| $crate::py::dich_mau($mau));
    };
}
pub(crate) use re;

#[allow(clippy::expect_used)] // chỉ nhận mẫu viết sẵn trong mã
pub(crate) fn dich_mau(mau: &str) -> regex::Regex {
    // "~" trong mẫu (cả trong ngoặc vuông) là `\s` của Python
    regex::Regex::new(&mau.replace('~', r"[\s-]")).expect("mẫu regex viết sẵn")
}

pub fn la_trang(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `s.strip()`
pub fn cat(s: &str) -> &str {
    s.trim_matches(la_trang)
}

/// `s.strip(chu)`
pub fn cat_chu<'a>(s: &'a str, chu: &str) -> &'a str {
    s.trim_matches(|c| chu.contains(c))
}

/// `s.split()`
pub fn cac_tu(s: &str) -> impl Iterator<Item = &str> {
    s.split(la_trang).filter(|t| !t.is_empty())
}

/// `s.splitlines()`
pub fn cac_dong(s: &str) -> impl Iterator<Item = &str> {
    let ngat = |c: char| matches!(c, '\n'..='\r' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}');
    let mut con = s;
    std::iter::from_fn(move || {
        if con.is_empty() {
            return None;
        }
        let Some((i, c)) = con.char_indices().find(|x| ngat(x.1)) else {
            return Some(std::mem::take(&mut con));
        };
        let (dong, sau) = (con.get(..i)?, con.get(i..)?);
        con = sau.strip_prefix("\r\n").or_else(|| sau.strip_prefix(c))?;
        Some(dong)
    })
}

/// `' '.join(s.split())`
pub fn noi_tu(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    for t in cac_tu(s) {
        if !ra.is_empty() {
            ra.push(' ');
        }
        ra.push_str(t);
    }
    ra
}

/// `re.sub(r'\s+', ' ', s)`
pub fn gop_trang(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    let mut dang = false;
    for c in s.chars() {
        let t = la_trang(c);
        if !t {
            ra.push(c);
        } else if !dang {
            ra.push(' ');
        }
        dang = t;
    }
    ra
}

/// Số 0 của 68 bộ chữ số thập phân (Nd) — mỗi bộ mười mã liền nhau.
const SO_KHONG: [u32; 68] = [
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66, 0xde6, 0xe50, 0xed0, 0xf20, 0x1040, 0x1090,
    0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90, 0x1b50, 0x1bb0, 0x1c40, 0x1c50, 0xa620, 0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0,
    0xff10, 0x104a0, 0x10d30, 0x11066, 0x110f0, 0x11136, 0x111d0, 0x112f0, 0x11450, 0x114d0, 0x11650, 0x116c0, 0x11730, 0x118e0, 0x11950,
    0x11c50, 0x11d50, 0x11da0, 0x11f50, 0x16a60, 0x16ac0, 0x16b50, 0x1d7ce, 0x1d7d8, 0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e4f0,
    0x1e950, 0x1fbf0,
];
/// `str.isdigit()` nhưng không phải Nd: số mũ, chỉ số, số khoanh…
const SO_KHAC: [(u32, u32); 20] = [
    (0xb2, 0xb3),
    (0xb9, 0xb9),
    (0x1369, 0x1371),
    (0x19da, 0x19da),
    (0x2070, 0x2070),
    (0x2074, 0x2079),
    (0x2080, 0x2089),
    (0x2460, 0x2468),
    (0x2474, 0x247c),
    (0x2488, 0x2490),
    (0x24ea, 0x24ea),
    (0x24f5, 0x24fd),
    (0x24ff, 0x24ff),
    (0x2776, 0x277e),
    (0x2780, 0x2788),
    (0x278a, 0x2792),
    (0x10a40, 0x10a43),
    (0x10e60, 0x10e68),
    (0x11052, 0x1105a),
    (0x1f100, 0x1f10a),
];

/// Giá trị của một chữ số thập phân (`\d`), mọi bộ chữ số.
pub fn gia_tri_so(c: char) -> Option<u32> {
    if c.is_ascii() {
        return c.to_digit(10);
    }
    let c = u32::from(c);
    let i = SO_KHONG.partition_point(|&z| z <= c).checked_sub(1)?;
    let d = c - SO_KHONG.get(i)?;
    (d < 10).then_some(d)
}

/// `\d`
pub fn la_d(c: char) -> bool {
    gia_tri_so(c).is_some()
}

/// `s.isdigit()`
pub fn isdigit(s: &str) -> bool {
    !s.is_empty()
        && s.chars().all(|c| {
            la_d(c) || {
                let c = u32::from(c);
                SO_KHAC.iter().any(|&(a, b)| a <= c && c <= b)
            }
        })
}

/// `int(s)` với s toàn chữ số (`isdigit`): số quá 18 chữ số hay số mũ / số khoanh → None.
pub fn so_nguyen(s: &str) -> Option<i64> {
    let mut v: i64 = 0;
    let mut n = 0;
    for c in s.chars() {
        n += 1;
        if n > 18 {
            return None;
        }
        v = v * 10 + i64::from(gia_tri_so(c)?);
    }
    (n > 0).then_some(v)
}

/// `\w`
pub fn la_tu(c: char) -> bool {
    if c.is_ascii() {
        return c.is_ascii_alphanumeric() || c == '_';
    }
    matches!(
        c.general_category_group(),
        GeneralCategoryGroup::Letter | GeneralCategoryGroup::Number
    )
}

/// `[^\W\d_]`
pub fn la_chu_cai(c: char) -> bool {
    la_tu(c) && c != '_' && !la_d(c)
}

/// `unicodedata.category(c) == 'Mn'`
pub fn la_dau_roi(c: char) -> bool {
    c >= '\u{300}' && c.general_category() == GeneralCategory::NonspacingMark
}

/// `unicodedata.normalize('NFC', s)`
pub fn nfc(s: &str) -> Cow<'_, str> {
    if s.is_ascii() || unicode_normalization::is_nfc(s) {
        Cow::Borrowed(s)
    } else {
        Cow::Owned(s.nfc().collect())
    }
}

/// `s.casefold()`
pub fn casefold(s: &str) -> String {
    if s.is_ascii() {
        return s.to_ascii_lowercase();
    }
    caseless::default_case_fold_str(s)
}

/// `s.startswith(dau)` rồi `\b`.
pub fn dau_la_tu(s: &str, dau: &str) -> bool {
    s.strip_prefix(dau).is_some_and(|sau| !sau.starts_with(la_tu))
}

/// `len(s)` (số ký tự).
pub fn dai(s: &str) -> usize {
    s.chars().count()
}

/// `repr(x)` của float.
pub fn repr(f: f64) -> String {
    if !f.is_finite() {
        let ten = if f.is_nan() {
            "nan"
        } else if f > 0.0 {
            "inf"
        } else {
            "-inf"
        };
        return ten.to_string();
    }
    let s = format!("{f:e}");
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    if (-4..16).contains(&mu) {
        let t = format!("{f}");
        return if t.contains('.') { t } else { format!("{t}.0") };
    }
    format!("{so}e{}{:02}", if mu < 0 { '-' } else { '+' }, mu.abs())
}

/// `round(x, n)` của float
pub fn lam_tron(x: f64, n: usize) -> f64 {
    format!("{x:.n$}").parse().unwrap_or(x)
}

/// `f'{x:g}'`
pub fn dang_g(x: f64) -> String {
    dang_g_n(x, 6)
}

/// `f'{x:.<n>g}'`
pub fn dang_g_n(x: f64, n: i32) -> String {
    let le = |x: i32| usize::try_from(x).unwrap_or(0);
    if x == 0.0 || !x.is_finite() {
        let t = repr(x);
        return t.strip_suffix(".0").unwrap_or(&t).to_string();
    }
    let s = format!("{x:.*e}", le(n - 1));
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let gon = |t: &str| {
        let t = if t.contains('.') { t.trim_end_matches('0') } else { t };
        t.trim_end_matches('.').to_string()
    };
    if (-4..n).contains(&mu) {
        return gon(&format!("{x:.*}", le(n - 1 - mu)));
    }
    format!("{}e{}{:02}", gon(so), if mu < 0 { '-' } else { '+' }, mu.abs())
}

/// `repr(s)` của chuỗi
fn repr_chu(s: &str) -> String {
    let nhay = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut ra = String::from(nhay);
    for c in s.chars() {
        let m = u32::from(c);
        match c {
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            _ if c == nhay => ra.extend(['\\', c]),
            _ if c == ' ' || in_duoc(c) => ra.push(c),
            _ if m <= 0xff => ra += &format!("\\x{m:02x}"),
            _ if m <= 0xffff => ra += &format!("\\u{m:04x}"),
            _ => ra += &format!("\\U{m:08x}"),
        }
    }
    ra.push(nhay);
    ra
}

/// `c.isprintable()`
fn in_duoc(c: char) -> bool {
    !matches!(
        c.general_category_group(),
        GeneralCategoryGroup::Other | GeneralCategoryGroup::Separator
    )
}

/// `repr(ds)` của danh sách chuỗi
pub fn repr_ds<S: AsRef<str>>(ds: &[S]) -> String {
    format!("[{}]", ds.iter().map(|s| repr_chu(s.as_ref())).collect::<Vec<_>>().join(", "))
}

/// Khoảng trắng hai đầu mà `float()` / `int()` bỏ: khác `str.strip()` ở chỗ KHÔNG bỏ \x1c–\x1f (Python chỉ đổi khoảng trắng ngoài
/// ASCII thành dấu cách rồi bỏ khoảng trắng ASCII ' \t\n\v\f\r': `float('\x1c4')` là ValueError dù `'\x1c4'.strip()` ra '4').
pub fn cat_so(s: &str) -> &str {
    s.trim_matches(char::is_whitespace)
}

/// `float(s)`; None = ValueError. Nhận như Python: khoảng trắng hai đầu (`cat_so`), "1_000", "inf", "nan", chữ số mọi bộ.
pub fn float(s: &str) -> Option<f64> {
    let mut t = String::with_capacity(s.len());
    for c in cat_so(s).chars() {
        match gia_tri_so(c) {
            Some(d) => t.push(char::from_digit(d, 10)?),
            None if c.is_ascii() => t.push(c),
            None => return None,
        }
    }
    let than = t.strip_prefix(['+', '-']).unwrap_or(&t);
    if matches!(than.to_ascii_lowercase().as_str(), "inf" | "infinity" | "nan") {
        return t.parse().ok();
    }
    if !than.starts_with(|c: char| c.is_ascii_digit() || c == '.') {
        return None; // Rust nhận thêm dạng khác, Python thì không
    }
    if t.contains('_') {
        let b = t.as_bytes();
        let so = |i: Option<usize>| i.and_then(|i| b.get(i)).is_some_and(u8::is_ascii_digit);
        if (0..b.len()).any(|i| b.get(i) == Some(&b'_') && !(so(i.checked_sub(1)) && so(Some(i + 1)))) {
            return None;
        }
        t.retain(|c| c != '_');
    }
    t.parse().ok()
}
