//! Dời công thức theo dòng (openpyxl Translator: cùng cột, khác dòng): chỉ tham chiếu không có $ ở số dòng được cộng; chuỗi "…", tên sheet
//! '…', tên hàm, tên định nghĩa, #REF! giữ nguyên.

/// Số cột (A = 1) của chữ cột, None khi không phải chữ cột Excel.
pub fn so_cot(s: &str) -> Option<u32> {
    if s.is_empty() || s.len() > 3 || !s.bytes().all(|b| b.is_ascii_alphabetic()) {
        return None;
    }
    let n = s.bytes().fold(0, |n, b| {
        n * 26 + u32::from(b.to_ascii_uppercase() - b'A') + 1
    });
    (n <= 16384).then_some(n)
}

pub fn chu_cot(mut n: u32) -> String {
    let mut s = Vec::new();
    while n > 0 {
        n -= 1;
        s.push(char::from(b'A' + (n % 26) as u8));
        n /= 26;
    }
    s.iter().rev().collect()
}

/// "BC12" → ("BC", 12).
pub fn tach_o(s: &str) -> Option<(&str, u32)> {
    let k = s.find(|c: char| c.is_ascii_digit())?;
    so_cot(&s[..k])?;
    Some((&s[..k], s[k..].parse().ok()?))
}

const LOI: [&str; 7] = [
    "#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A",
];

fn tu_khoa(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'$' || b >= 0x80
}

/// Một từ (không dấu nháy) → từ đã dời nếu là tham chiếu ô / dải dòng.
fn dich_tu(tu: &str, lech: i64, dai_dong: bool) -> Option<String> {
    let (cot_d, r) = match tu.strip_prefix('$') {
        Some(r) => ("$", r),
        None => ("", tu),
    };
    // không có số: dải cột A:B, tên
    let cot = &r[..r.find(|c: char| c.is_ascii_digit() || c == '$')?];
    let so = &r[cot.len()..];
    let (cot_d, cot, dong_d, so) = if cot.is_empty() {
        if !dai_dong {
            return None;
        }
        ("", "", cot_d, so) // dải dòng 5:5 / $5:$5
    } else {
        so_cot(cot)?;
        match so.strip_prefix('$') {
            Some(s) => (cot_d, cot, "$", s),
            None => (cot_d, cot, "", so),
        }
    };
    if so.is_empty()
        || so.len() > 7
        || so.starts_with('0')
        || !so.bytes().all(|b| b.is_ascii_digit())
    {
        return None;
    }
    // openpyxl viết hoa cột tương đối, giữ chữ của cột có $
    let cot = if cot_d.is_empty() {
        cot.to_ascii_uppercase()
    } else {
        cot.to_string()
    };
    if dong_d == "$" {
        return Some(format!("{cot_d}{cot}${so}"));
    }
    let n: i64 = so.parse().ok()?;
    if n + lech < 1 {
        return Some("#REF!".to_string());
    }
    Some(format!("{cot_d}{cot}{}", n + lech))
}

pub fn dich(f: &str, lech: i64) -> String {
    let b = f.as_bytes();
    let mut ra = String::with_capacity(f.len() + 16);
    let mut i = 0;
    while i < b.len() {
        match b[i] {
            q @ (b'"' | b'\'') => {
                let dau = i;
                i += 1;
                while i < b.len() && b[i] != q {
                    i += 1;
                }
                i = (i + 1).min(b.len());
                ra.push_str(&f[dau..i]);
            }
            // [Sổ khác] hay bảng có cấu trúc
            b'[' => {
                let dau = i;
                while i < b.len() && b[i] != b']' {
                    i += 1;
                }
                i = (i + 1).min(b.len());
                ra.push_str(&f[dau..i]);
            }
            b'#' => {
                let dau = i;
                i += LOI
                    .iter()
                    .find(|l| f[i..].starts_with(**l))
                    .map_or(1, |l| l.len());
                ra.push_str(&f[dau..i]);
            }
            c if tu_khoa(c) => {
                let dau = i;
                while i < b.len() && tu_khoa(b[i]) {
                    i += 1;
                }
                let tu = &f[dau..i];
                let sau = b.get(i).copied();
                let dai = sau == Some(b':') || (dau > 0 && b[dau - 1] == b':');
                if matches!(sau, Some(b'(' | b'!')) {
                    ra.push_str(tu);
                } else {
                    match dich_tu(tu, lech, dai) {
                        Some(t) => ra.push_str(&t),
                        None => ra.push_str(tu),
                    }
                }
            }
            _ => {
                let dau = i;
                i += 1;
                ra.push_str(&f[dau..i]);
            }
        }
    }
    ra
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dich_dung_nhu_openpyxl() {
        for (v, r) in [
            ("AA5+AF5+AK5", "AA12+AF12+AK12"),
            ("IF($A$5>0,A$5&$B5,\"A5\")", "IF($A$5>0,A$5&$B12,\"A5\")"),
            (
                "SUM('Tờ A5'!A5:B$6,LOG10(C5))",
                "SUM('Tờ A5'!A12:B$6,LOG10(C12))",
            ),
            (
                "SUM(5:5)+SUM(A:A)+#REF!+TT23",
                "SUM(12:12)+SUM(A:A)+#REF!+TT30",
            ),
            ("Sheet1!A5+ten_A5+X5.y", "Sheet1!A12+ten_A5+X5.y"),
        ] {
            assert_eq!(dich(v, 7), r);
        }
    }

    #[test]
    fn cot() {
        assert_eq!((so_cot("BJ"), chu_cot(62)), (Some(62), "BJ".to_string()));
        assert_eq!(so_cot("XFE"), None);
    }
}
