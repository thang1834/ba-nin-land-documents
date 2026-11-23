//! Dời công thức như openpyxl `Translator(f, origin).translate_formula(dest)`: tách từ như `openpyxl.formula.tokenizer.Tokenizer`, chỉ toán
//! hạng kiểu RANGE được dời (`translate_range`), mọi chỗ lạ của openpyxl làm giống — khoảng trắng liền nhau chỉ còn ký tự đầu, xuống dòng
//! không tách từ, tên có tên sheet (`Sheet1!Ten`) mất phần tên sheet, `A1:INDEX(` là tên hàm, `@A1` / `tax` không phải ô, sheet 3D
//! `T1:T3!A1` chỉ dời phần sau dấu `!`.

use loi::py;

const MA_LOI: [&str; 8] = ["#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A", "#GETTING_DATA"];
const KET_TU: &str = ",;}) +-*/^&=><%";
/// Ký tự bộ tách từ xử riêng; ký tự khác nối vào toán hạng đang dựng.
const DAC_BIET: &[u8] = b"\"'[# 
+-*/^&=><%{}(),;";

/// Token.make_operand: chỉ toán hạng RANGE được dời.
fn la_vung(v: &str) -> bool {
    if v.starts_with('"') || v.starts_with('#') || v == "TRUE" || v == "FALSE" {
        return false;
    }
    // float() chỉ nhận chữ cái e / E, inf, nan, infinity: lọc trước cho nhanh (mỗi dòng báo cáo dời 14 công thức)
    let co_the_so = !v.bytes().any(|b| b.is_ascii_alphabetic() && !matches!(b, b'e' | b'E'))
        || ["inf", "nan", "infinity"].iter().any(|t| v.eq_ignore_ascii_case(t));
    !(co_the_so && py::float(v).is_some())
}

/// Độ dài (byte) chuỗi "…" / '…' bắt đầu ở `c[0]` (cặp dấu đôi là dấu trong chuỗi); None: chuỗi không đóng.
fn chuoi(c: &[u8]) -> Option<usize> {
    let d = c.first()?;
    let mut i = 1;
    loop {
        let k = i + c.get(i..)?.iter().position(|x| x == d)?;
        if c.get(k + 1) == Some(d) {
            i = k + 2;
        } else {
            return Some(k + 1);
        }
    }
}

/// Phần chữ cột `\$?[A-Za-z]{1,3}` + phần số dòng `\$?[1-9][0-9]{0,6}` của `s` (cả chuỗi).
fn tach(s: &str) -> Option<(&str, &str)> {
    let i = usize::from(s.starts_with('$'));
    let n = s[i..].bytes().take_while(u8::is_ascii_alphabetic).count();
    ((1..=3).contains(&n)).then_some(())?;
    let (cot, dong) = s.split_at(i + n);
    la_dong(dong).then_some((cot, dong))
}

fn la_dong(s: &str) -> bool {
    let s = s.strip_prefix('$').unwrap_or(s);
    (1..=7).contains(&s.len()) && !s.starts_with('0') && s.bytes().all(|b| b.is_ascii_digit())
}

fn la_cot(s: &str) -> bool {
    let s = s.strip_prefix('$').unwrap_or(s);
    (1..=3).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_alphabetic())
}

/// translate_row; None: TranslatorError.
fn dong(s: &str, lech: i64) -> Option<String> {
    if s.starts_with('$') {
        return Some(s.to_string());
    }
    let n = s.parse::<i64>().ok()?.checked_add(lech)?;
    (n > 0).then(|| n.to_string())
}

/// translate_col (column_index_from_string / get_column_letter: tới ZZZ = 18278).
fn cot(s: &str, lech: i64) -> Option<String> {
    if s.starts_with('$') {
        return Some(s.to_string());
    }
    let n = s.bytes().fold(0i64, |n, b| n * 26 + i64::from(b.to_ascii_uppercase() - b'A') + 1);
    let n = u32::try_from(n.checked_add(lech)?).ok().filter(|n| (1..=18_278).contains(n))?;
    Some(crate::toa_do::chu_cot(n))
}

/// translate_range
fn vung(s: &str, hang: i64, c: i64) -> Option<String> {
    let (ten, s) = match s.rsplit_once('!') {
        Some((t, s)) => (format!("{t}!"), s),
        None => (String::new(), s),
    };
    if let Some((a, b)) = s.split_once(':') {
        if la_dong(a) && la_dong(b) {
            return Some(format!("{ten}{}:{}", dong(a, hang)?, dong(b, hang)?));
        }
        if la_cot(a) && la_cot(b) {
            return Some(format!("{ten}{}:{}", cot(a, c)?, cot(b, c)?));
        }
        let ds = s.split(':').map(|p| vung(p, hang, c)).collect::<Option<Vec<_>>>()?;
        return Some(format!("{ten}{}", ds.join(":")));
    }
    match tach(s) {
        Some((a, b)) => Some(format!("{ten}{}{}", cot(a, c)?, dong(b, hang)?)),
        None => Some(s.to_string()), // tên: openpyxl bỏ cả phần tên sheet
    }
}

/// Công thức `f` ("=…"; không có "=" thì giữ nguyên như openpyxl) dời `hang` hàng, `cot` cột. None: openpyxl báo lỗi (công thức hỏng, tham
/// chiếu ra ngoài trang tính) — nơi gọi dùng bản Python.
pub fn dich(f: &str, hang: i64, c: i64) -> Option<String> {
    let Some(than) = f.strip_prefix('=') else {
        return Some(f.to_string());
    };
    if than.is_empty() {
        return Some(String::new());
    }
    // ký tự đặc biệt của bộ tách từ đều là ASCII: cắt chuỗi theo byte ở các vị trí đó vẫn đúng ranh giới ký tự
    let b = than.as_bytes();
    let mut ra = String::with_capacity(f.len() + 8);
    ra.push('=');
    let mut tu = String::new();
    let mut chong: Vec<u8> = Vec::new();
    // toán hạng: dời khi là vùng
    let luu = |tu: &mut String, ra: &mut String| -> Option<()> {
        if !tu.is_empty() {
            if la_vung(tu) {
                ra.push_str(&vung(tu, hang, c)?);
            } else {
                ra.push_str(tu);
            }
            tu.clear();
        }
        Some(())
    };
    let mut i = 0;
    while let Some(&ch) = b.get(i) {
        // số dạng 1E+5
        if matches!(ch, b'+' | b'-') && la_mu(&tu) {
            tu.push(char::from(ch));
            i += 1;
            continue;
        }
        if KET_TU.as_bytes().contains(&ch) {
            luu(&mut tu, &mut ra)?;
        }
        match ch {
            b'"' | b'\'' => {
                if !tu.is_empty() && !tu.ends_with(':') {
                    return None;
                }
                let n = chuoi(&b[i..])?;
                if ch == b'"' {
                    ra.push_str(&than[i..i + n]); // toán hạng chữ, ghi trước phần toán hạng đang dở
                } else {
                    tu.push_str(&than[i..i + n]);
                }
                i += n;
            }
            b'[' => {
                let mut mo = 0;
                let het = b[i..].iter().position(|x| {
                    mo += i32::from(*x == b'[') - i32::from(*x == b']');
                    mo == 0
                })?;
                tu.push_str(&than[i..=i + het]);
                i += het + 1;
            }
            b'#' => {
                if !tu.is_empty() && !tu.ends_with('!') {
                    return None;
                }
                let ma = MA_LOI.into_iter().find(|m| than[i..].starts_with(m))?;
                tu.push_str(ma);
                luu(&mut tu, &mut ra)?;
                i += ma.len();
            }
            b' ' | b'\n' => {
                ra.push(char::from(ch)); // openpyxl giữ một ký tự cho cả dãy khoảng trắng
                i += b[i..].iter().take_while(|x| matches!(x, b' ' | b'\n')).count();
            }
            b'>' | b'<' if matches!((ch, b.get(i + 1)), (_, Some(b'=')) | (b'<', Some(b'>'))) => {
                ra.push_str(&than[i..i + 2]);
                i += 2;
            }
            b'+' | b'-' | b'*' | b'/' | b'^' | b'&' | b'=' | b'>' | b'<' | b'%' | b';' | b',' => {
                ra.push(char::from(ch));
                i += 1;
            }
            b'{' | b'(' => {
                if ch == b'{' && !tu.is_empty() {
                    return None;
                }
                ra.push_str(&tu); // tên hàm
                tu.clear();
                ra.push(char::from(ch));
                chong.push(if ch == b'{' { b'}' } else { b')' });
                i += 1;
            }
            b')' | b'}' => {
                if chong.pop()? != ch {
                    return None;
                }
                ra.push(char::from(ch));
                i += 1;
            }
            _ => {
                let het = b[i + 1..].iter().position(|x| DAC_BIET.contains(x)).map_or(b.len(), |j| i + 1 + j);
                tu.push_str(&than[i..het]);
                i = het;
            }
        }
    }
    luu(&mut tu, &mut ra)?;
    Some(ra)
}

/// `^[1-9](\.[0-9]+)?[Ee]$`
fn la_mu(t: &str) -> bool {
    let b = t.as_bytes();
    let (Some(d), Some(e)) = (b.first(), b.last()) else { return false };
    let giua = &b[1..b.len().saturating_sub(1).max(1)];
    b.len() >= 2
        && (b'1'..=b'9').contains(d)
        && matches!(e, b'E' | b'e')
        && (giua.is_empty() || (giua.len() >= 2 && giua[0] == b'.' && giua[1..].iter().all(u8::is_ascii_digit)))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// (công thức ở B2, đích, kết quả của openpyxl Translator; "LỖI": openpyxl báo lỗi). Thu bằng openpyxl 3.1.
    const CA: &[(&str, &str, &str)] = &[
        ("=AA5+AF5+AK5", "C9", "=AB12+AG12+AL12"),
        ("=IF($A$5>0,A$5&$B5,\"A5\")", "B9", "=IF($A$5>0,A$5&$B12,\"A5\")"),
        ("=SUM('Tờ A5'!A5:B$6,LOG10(C5))", "B9", "=SUM('Tờ A5'!A12:B$6,LOG10(C12))"),
        ("=SUM(5:5)+SUM(A:A)+#REF!+TT23", "C3", "=SUM(6:6)+SUM(B:B)+#REF!+TU24"),
        ("=Sheet1!A5+ten_A5+X5.y", "B9", "=Sheet1!A12+ten_A5+X5.y"),
        ("=$A1+B$2+SUM(C:$D)+SUM(1:2)", "D3", "=$A2+D$2+SUM(E:$D)+SUM(2:3)"),
        ("=A1", "B1", "LỖI"),
        ("=A1#", "C3", "LỖI"),
        ("=XFE1", "C3", "=XFF2"),
        ("=ZZZ1", "C3", "LỖI"),
        ("=ZZZ1", "B3", "=ZZZ2"),
        ("=A1:INDEX(B1:B9,3)", "C3", "=A1:INDEX(C2:C10,3)"),
        ("=SUM(A1:tax)", "C3", "=SUM(B2:tax)"),
        ("=T1:T3!A1", "C3", "=T1:T3!B2"),
        ("=@A1", "C3", "=@A1"),
        ("=A1:5", "C3", "=B2:5"),
        ("=5:A1", "C3", "=5:B2"),
        ("=A1\nB2", "C3", "=\nA1B2"),
        ("=[0]!Ten", "C3", "=Ten"),
        ("=A1:A", "C3", "=B2:A"),
        ("=A:A1", "C3", "=A:B2"),
        ("=Sheet1!A1:Sheet1!B2", "C3", "=Sheet1!A1:Sheet1!C3"),
        ("=A1  +   B1", "C3", "=B2 + C2"),
        ("=1E+5+A1", "C3", "=1E+5+B2"),
        ("=1.5e-3*A1", "C3", "=1.5e-3*B2"),
        ("=\"x\"\"A1\"&A1", "C3", "=\"x\"\"A1\"&B2"),
        ("=A1:\"x\"", "C3", "=\"x\"B2:"),
        ("=a\"x\"", "C3", "LỖI"),
        ("=\"x", "C3", "LỖI"),
        ("=SUM(A1", "C3", "=SUM(B2"),
        ("=A1)", "C3", "LỖI"),
        ("=SUM(A1}", "C3", "LỖI"),
        ("=x{1}", "C3", "LỖI"),
        ("={1,2;3,A1}", "C3", "={1,2;3,B2}"),
        ("=Table1[[#This Row],[A1]]", "C3", "=Table1[[#This Row],[A1]]"),
        ("=[1]S!A1", "C3", "=[1]S!B2"),
        ("=Sheet1!#REF!", "C3", "="),
        ("=A1#REF!", "C3", "LỖI"),
        ("=#XYZ", "C3", "LỖI"),
        ("=TRUE+FALSE+true", "C3", "=TRUE+FALSE+true"),
        ("=nan+inf1+INF", "C3", "=nan+ING2+INF"),
        ("=a1>=b2<>c3<=d4", "C3", "=B2>=C3<>D4<=E5"),
        ("=$a$1+$a1", "C3", "=$a$1+$a2"),
        ("=A1048576+A9999999", "C3", "=B1048577+B10000000"),
        ("=A01", "C3", "=A01"),
        ("=", "C3", ""),
        ("A1", "C3", "A1"),
        ("", "C3", ""),
        ("='It''s A1'!C3", "C3", "='It''s A1'!D4"),
        ("='a'b'!A1", "C3", "LỖI"),
        ("=OFFSET(A1,1,1):B2", "C3", "=OFFSET(B2,1,1):C3"),
        ("=A1:B2:C3", "C3", "=B2:C3:D4"),
        ("=A1%", "C3", "=B2%"),
        ("=-A1", "C3", "=-B2"),
        ("=R1C1", "C3", "=R1C1"),
        ("=Ạ1+A1", "C3", "=Ạ1+B2"),
        ("=A1 :B2", "C3", "=B2 :C3"),
        ("=SUM(A1,B2;C3)", "A1", "LỖI"),
        ("=1:1048576", "B9", "=8:1048583"),
        ("=XFD1+1", "C2", "=XFE1+1"),
        ("=$XFD$1+XFC1", "C2", "=$XFD$1+XFD1"),
        ("=A1+'S'!$1:2", "D9", "=C8+'S'!$1:9"),
        ("=10E-5", "C3", "=10E-5"),
        ("=1e+A1", "C3", "=1e+A1"),
        ("=1.e+5", "C3", "=1.e+5"),
        ("=12E+5", "C3", "=12E+5"),
        ("=SUM( A1 , B1 )", "C3", "=SUM( B2 , C2 )"),
        ("=A1&\"\"", "C3", "=B2&\"\""),
        ("='x'!A1:'x'!B1", "C3", "='x'!A1:'x'!C2"),
        ("=A1 B1", "C3", "=B2 C2"),
        ("=IF(A1=\"=\",A1)", "C3", "=IF(B2=\"=\",B2)"),
        ("={\"a\",A1;B1}", "C3", "={\"a\",B2;C2}"),
        ("=_xlfn.XLOOKUP(A1,B:B,C:C)", "C3", "=_xlfn.XLOOKUP(B2,C:C,D:D)"),
        ("=Sheet1!Ten", "C3", "=Ten"),
        ("=A1 \n B1", "C3", "=B2 C2"),
        ("=x:y!A1", "C3", "=x:y!B2"),
        ("=1:1:A1", "C3", "=1:1:B2"),
        ("=A:B:C", "C3", "=A:B:C"),
        ("=1_0+A1", "C3", "=1_0+B2"),
        ("=A1:$B$2", "C3", "=B2:$B$2"),
        ("=Ten:C2", "C3", "=Ten:D3"),
    ];

    fn o(s: &str) -> (i64, i64) {
        crate::toa_do::toa_do(s).map_or((0, 0), |(h, c)| (i64::from(h), i64::from(c)))
    }

    #[test]
    fn dich_dung_nhu_openpyxl() {
        for (f, dich_toi, py) in CA {
            let (h, c) = o(dich_toi);
            let rs = dich(f, h - 2, c - 2);
            assert_eq!(rs.as_deref().unwrap_or("LỖI"), *py, "{f:?} → {dich_toi}");
        }
    }
}
