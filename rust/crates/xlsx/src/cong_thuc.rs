//! Dời công thức như openpyxl Translator: chỉ tham chiếu không có $ được cộng; chuỗi "…", tên sheet '…', tên hàm, tên định nghĩa, #REF!
//! giữ nguyên.

use crate::toa_do::{chu_cot, so_cot};

const LOI: [&str; 7] = ["#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"];
const NGOAI: &str = "#REF!";

fn tu_khoa(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'$' || b >= 0x80
}

fn cong(n: u32, lech: i64, toi_da: u32) -> Option<u32> {
    u32::try_from(i64::from(n) + lech).ok().filter(|n| (1..=toi_da).contains(n))
}

/// Một từ (không dấu nháy) → từ đã dời nếu là tham chiếu ô / dải dòng / dải cột.
fn dich_tu(tu: &str, hang: i64, cot: i64, dai: bool) -> Option<String> {
    let (cot_d, r) = match tu.strip_prefix('$') {
        Some(r) => ("$", r),
        None => ("", tu),
    };
    let dich_cot = |c: &str| -> Option<String> {
        let n = so_cot(c)?;
        // openpyxl viết hoa cột tương đối, giữ chữ của cột có $
        Some(match cot_d {
            "" => cong(n, cot, 18_278).map_or_else(|| NGOAI.to_string(), chu_cot),
            _ => format!("${c}"),
        })
    };
    let Some(i) = r.find(|c: char| c.is_ascii_digit() || c == '$') else {
        return if dai { dich_cot(r) } else { None }; // dải cột A:B
    };
    let (c, so) = r.split_at(i);
    let (c, dong_d, so) = if c.is_empty() {
        if !dai {
            return None;
        }
        (String::new(), cot_d, so) // dải dòng 5:5 / $5:$5
    } else {
        let c = dich_cot(c)?;
        match so.strip_prefix('$') {
            Some(s) => (c, "$", s),
            None => (c, "", so),
        }
    };
    if so.is_empty() || so.len() > 7 || so.starts_with('0') || !so.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    if c == NGOAI {
        return Some(c);
    }
    if dong_d == "$" {
        return Some(format!("{c}${so}"));
    }
    Some(cong(so.parse().ok()?, hang, u32::MAX).map_or_else(|| NGOAI.to_string(), |n| format!("{c}{n}")))
}

/// Công thức (có hay không dấu "=" đầu) dời `hang` hàng, `cot` cột.
pub fn dich(f: &str, hang: i64, cot: i64) -> String {
    let b = f.as_bytes();
    let mut ra = String::with_capacity(f.len() + 16);
    let mut i = 0;
    while i < b.len() {
        let dau = i;
        match b[i] {
            q @ (b'"' | b'\'') => {
                i += 1;
                while i < b.len() && b[i] != q {
                    i += 1;
                }
                i = (i + 1).min(b.len());
                ra.push_str(&f[dau..i]);
            }
            // [Sổ khác] hay bảng có cấu trúc
            b'[' => {
                while i < b.len() && b[i] != b']' {
                    i += 1;
                }
                i = (i + 1).min(b.len());
                ra.push_str(&f[dau..i]);
            }
            b'#' => {
                i += LOI.iter().find(|l| f[i..].starts_with(**l)).map_or(1, |l| l.len());
                ra.push_str(&f[dau..i]);
            }
            c if tu_khoa(c) => {
                while i < b.len() && tu_khoa(b[i]) {
                    i += 1;
                }
                let tu = &f[dau..i];
                let sau = b.get(i).copied();
                let dai = sau == Some(b':') || (dau > 0 && b[dau - 1] == b':');
                let moi = if matches!(sau, Some(b'(' | b'!')) {
                    None
                } else {
                    dich_tu(tu, hang, cot, dai)
                };
                ra.push_str(moi.as_deref().unwrap_or(tu));
            }
            _ => {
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
            ("=AA5+AF5+AK5", "=AA12+AF12+AK12"),
            ("IF($A$5>0,A$5&$B5,\"A5\")", "IF($A$5>0,A$5&$B12,\"A5\")"),
            ("SUM('Tờ A5'!A5:B$6,LOG10(C5))", "SUM('Tờ A5'!A12:B$6,LOG10(C12))"),
            ("SUM(5:5)+SUM(A:A)+#REF!+TT23", "SUM(12:12)+SUM(A:A)+#REF!+TT30"),
            ("Sheet1!A5+ten_A5+X5.y", "Sheet1!A12+ten_A5+X5.y"),
        ] {
            assert_eq!(dich(v, 7, 0), r);
        }
        assert_eq!(dich("=$A1+B$2+SUM(C:$D)+SUM(1:2)", 1, 2), "=$A2+D$2+SUM(E:$D)+SUM(2:3)");
        assert_eq!(dich("=A1", -1, 0), "=#REF!");
    }
}
