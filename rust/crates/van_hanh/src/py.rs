//! Những chỗ phải in / cắt / tách giống hệt Python: repr của chuỗi và số thực, `str.strip`, `str.splitlines`, cắt theo ký tự.

/// `repr(str)` của CPython: nháy đơn, trừ khi chuỗi có `'` mà không có `"`.
pub fn repr_str(s: &str) -> String {
    repr_voi(s, in_duoc)
}

/// `ascii(str)` của CPython (`f'{x!a}'`): như `repr` nhưng MỌI ký tự ngoài ASCII thành `\x..` / `\u....` / `\U........` — không tùy bảng
/// Unicode nên trùng Python với chuỗi bất kỳ ([`repr_str`] chỉ gần đúng `str.isprintable`: U+00A0, U+200B, vùng dùng riêng… in lệch).
pub fn ascii_str(s: &str) -> String {
    repr_voi(s, |c| c.is_ascii())
}

fn repr_voi(s: &str, in_duoc: fn(char) -> bool) -> String {
    let nhay = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut ra = String::with_capacity(s.len() + 2);
    ra.push(nhay);
    for c in s.chars() {
        match c {
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            c if c == nhay => {
                ra.push('\\');
                ra.push(c);
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => ra.push_str(&format!("\\x{:02x}", c as u32)),
            c if !in_duoc(c) => {
                let n = c as u32;
                if n <= 0xff {
                    ra.push_str(&format!("\\x{n:02x}"));
                } else if n <= 0xffff {
                    ra.push_str(&format!("\\u{n:04x}"));
                } else {
                    ra.push_str(&format!("\\U{n:08x}"));
                }
            }
            c => ra.push(c),
        }
    }
    ra.push(nhay);
    ra
}

/// Gần với `str.isprintable` cho ký tự ngoài ASCII (đủ cho đường dẫn / tên lệnh).
fn in_duoc(c: char) -> bool {
    let n = c as u32;
    !(0x80..0xa0).contains(&n) && n != 0xad && !(0x2028..=0x2029).contains(&n) && !(0xd800..0xe000).contains(&n)
}

/// `repr(list[str])`.
pub fn repr_ds(ds: &[String]) -> String {
    format!("[{}]", ds.iter().map(|s| repr_str(s)).collect::<Vec<_>>().join(", "))
}

/// `repr(float)`: ngắn nhất mà đọc lại đúng; dạng mũ khi số mũ < -4 hay ≥ 16.
pub fn repr_f64(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    if x == 0.0 {
        return if x.is_sign_negative() { "-0.0".into() } else { "0.0".into() };
    }
    let e = format!("{x:e}");
    let (dau, phan) = match e.strip_prefix('-') {
        Some(p) => ("-", p),
        None => ("", e.as_str()),
    };
    let (dinh, mu) = phan.split_once('e').unwrap_or((phan, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let so: String = dinh.chars().filter(|c| *c != '.').collect();
    if (-4..16).contains(&mu) {
        let n = so.len() as i32;
        let than = if mu < 0 {
            format!("0.{}{}", "0".repeat((-mu - 1) as usize), so)
        } else if mu + 1 >= n {
            format!("{}{}.0", so, "0".repeat((mu + 1 - n) as usize))
        } else {
            let (a, b) = so.split_at((mu + 1) as usize);
            format!("{a}.{b}")
        };
        format!("{dau}{than}")
    } else {
        let (a, b) = so.split_at(1);
        let dinh = if b.is_empty() { a.to_string() } else { format!("{a}.{b}") };
        format!("{dau}{dinh}e{}{:02}", if mu < 0 { '-' } else { '+' }, mu.abs())
    }
}

/// `str.isspace` của Python (Unicode White_Space + các ký tự phân cách 0x1c–0x1f).
pub fn la_khoang_trang(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `str.strip()`.
pub fn strip(s: &str) -> &str {
    s.trim_matches(la_khoang_trang)
}

/// `str.split()` không đối số.
pub fn split(s: &str) -> Vec<&str> {
    s.split(la_khoang_trang).filter(|x| !x.is_empty()).collect()
}

/// `str.splitlines()` (không giữ ký tự xuống dòng).
pub fn splitlines(s: &str) -> Vec<&str> {
    let mut ra = Vec::new();
    let mut dau = 0;
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        let ngat = matches!(
            c,
            '\n' | '\r' | '\u{0b}' | '\u{0c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
        );
        if ngat {
            ra.push(&s[dau..i]);
            let mut sau = i + c.len_utf8();
            if c == '\r'
                && let Some((j, '\n')) = it.peek().copied()
            {
                it.next();
                sau = j + 1;
            }
            dau = sau;
        }
    }
    if dau < s.len() {
        ra.push(&s[dau..]);
    }
    ra
}

/// `s[-n:]` theo ký tự.
pub fn cuoi(s: &str, n: usize) -> &str {
    let dem = s.chars().count();
    if dem <= n {
        return s;
    }
    match s.char_indices().nth(dem - n) {
        Some((i, _)) => &s[i..],
        None => s,
    }
}

/// `s[:n]` theo ký tự.
pub fn dau(s: &str, n: usize) -> &str {
    match s.char_indices().nth(n) {
        Some((i, _)) => &s[..i],
        None => s,
    }
}

/// Chuỗi trong `f'{x:<n}'`: thêm khoảng trắng cho đủ n ký tự.
pub fn trai(s: &str, n: usize) -> String {
    let dem = s.chars().count();
    if dem >= n {
        s.to_string()
    } else {
        format!("{s}{}", " ".repeat(n - dem))
    }
}

/// `round(x, 1)` rồi in như Python (`f'{round(x, 1)}'`).
pub fn tron_1(x: f64) -> String {
    let s = format!("{x:.1}");
    s.parse::<f64>().map(repr_f64).unwrap_or(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repr_nhu_python() {
        assert_eq!(repr_f64(1763812345.0), "1763812345.0");
        assert_eq!(repr_f64(1763812345.123456), "1763812345.123456");
        assert_eq!(repr_f64(0.1 + 0.2), "0.30000000000000004");
        assert_eq!(repr_f64(1e16), "1e+16");
        assert_eq!(repr_f64(1.5e-5), "1.5e-05");
        assert_eq!(repr_f64(0.0001), "0.0001");
        assert_eq!(repr_f64(-2.5), "-2.5");
        assert_eq!(repr_f64(12.0), "12.0");
        assert_eq!(tron_1(87.25), "87.2");
        assert_eq!(tron_1(90.0), "90.0");
        assert_eq!(repr_str("a'b"), "\"a'b\"");
        assert_eq!(repr_str("đĩa"), "'đĩa'");
        assert_eq!(repr_ds(&["runuser".into(), "-u".into()]), "['runuser', '-u']");
        // ascii() của Python 3.13 (kiểm chéo #777): ascii("đĩa\xa0​😀'\x7f\t\\")
        assert_eq!(
            ascii_str("đĩa\u{a0}\u{200b}\u{e000}😀'\u{7f}\t\\"),
            "\"\\u0111\\u0129a\\xa0\\u200b\\ue000\\U0001f600'\\x7f\\t\\\\\""
        );
        assert_eq!(ascii_str("a'\"b"), "'a\\'\"b'");
        assert_eq!(ascii_str("ho_so"), "'ho_so'");
    }

    #[test]
    fn tach_dong_nhu_python() {
        assert_eq!(splitlines("a\r\nb\rc\n\nd"), vec!["a", "b", "c", "", "d"]);
        assert_eq!(splitlines("a\u{2028}b\n"), vec!["a", "b"]);
        assert_eq!(splitlines(""), Vec::<&str>::new());
        assert_eq!(strip("\u{1c} x \n"), "x");
        assert_eq!(cuoi("đĩa đầy", 3), "đầy");
        assert_eq!(dau("đĩa đầy", 3), "đĩa");
        assert_eq!(trai("ab", 4), "ab  ");
    }
}
