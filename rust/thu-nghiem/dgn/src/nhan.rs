//! Đổi bảng mã nhãn: bản Rust của scripts/ban_do/nhan.py (bang_ma, go_ma_kep, sua_ky_tu_thay, tcvn3_sang_unicode, giai_ma_texts).

use encoding_rs::{Encoding, WINDOWS_1252, WINDOWS_1258};

use crate::tho::Chu;

/// Cặp (ký tự cp1252 của byte TCVN3, chữ Unicode).
const TCVN3: &[(char, char)] = &[
    ('¡', 'Ă'),
    ('¢', 'Â'),
    ('£', 'Ê'),
    ('¤', 'Ô'),
    ('¥', 'Ơ'),
    ('¦', 'Ư'),
    ('§', 'Đ'),
    ('¨', 'ă'),
    ('©', 'â'),
    ('ª', 'ê'),
    ('«', 'ô'),
    ('¬', 'ơ'),
    ('\u{ad}', 'ư'),
    ('®', 'đ'),
    ('µ', 'à'),
    ('¶', 'ả'),
    ('·', 'ã'),
    ('¸', 'á'),
    ('¹', 'ạ'),
    ('»', 'ằ'),
    ('¼', 'ẳ'),
    ('½', 'ẵ'),
    ('¾', 'ắ'),
    ('Æ', 'ặ'),
    ('Ç', 'ầ'),
    ('È', 'ẩ'),
    ('É', 'ẫ'),
    ('Ê', 'ấ'),
    ('Ë', 'ậ'),
    ('Ì', 'è'),
    ('Î', 'ẻ'),
    ('Ï', 'ẽ'),
    ('Ð', 'é'),
    ('Ñ', 'ẹ'),
    ('Ò', 'ề'),
    ('Ó', 'ể'),
    ('Ô', 'ễ'),
    ('Õ', 'ế'),
    ('Ö', 'ệ'),
    ('×', 'ì'),
    ('Ø', 'ỉ'),
    ('Ü', 'ĩ'),
    ('Ý', 'í'),
    ('Þ', 'ị'),
    ('ß', 'ò'),
    ('á', 'ỏ'),
    ('â', 'õ'),
    ('ã', 'ó'),
    ('ä', 'ọ'),
    ('å', 'ồ'),
    ('æ', 'ổ'),
    ('ç', 'ỗ'),
    ('è', 'ố'),
    ('é', 'ộ'),
    ('ê', 'ờ'),
    ('ë', 'ở'),
    ('ì', 'ỡ'),
    ('í', 'ớ'),
    ('î', 'ợ'),
    ('ï', 'ù'),
    ('ñ', 'ủ'),
    ('ò', 'ũ'),
    ('ó', 'ú'),
    ('ô', 'ụ'),
    ('õ', 'ừ'),
    ('ö', 'ử'),
    ('÷', 'ữ'),
    ('ø', 'ứ'),
    ('ù', 'ự'),
    ('ú', 'ỳ'),
    ('û', 'ỷ'),
    ('ü', 'ỹ'),
    ('ý', 'ý'),
    ('þ', 'ỵ'),
];
/// Vừa là chữ Việt Unicode hợp lệ vừa là mã TCVN3: không đủ để kết luận.
const MAP_MO: &str = "àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Ma {
    Unicode,
    Tcvn3,
}

fn tra(c: char) -> Option<char> {
    TCVN3.iter().find(|(a, _)| *a == c).map(|(_, b)| *b)
}

pub fn bang_ma(s: &str) -> Option<Ma> {
    if s.chars().any(|c| c > '\u{ff}') {
        return Some(Ma::Unicode);
    }
    s.chars()
        .any(|c| tra(c).is_some() && !MAP_MO.contains(c))
        .then_some(Ma::Tcvn3)
}

/// Chuỗi → byte theo bảng mã; chữ ngoài bảng mà ≤ U+00FF là chính byte đó; còn lại → None.
fn ma_hoa(s: &str, bang: &'static Encoding) -> Option<Vec<u8>> {
    let mut b = Vec::with_capacity(s.len());
    let mut dem = [0u8; 4];
    for c in s.chars() {
        let (x, _, loi) = bang.encode(c.encode_utf8(&mut dem));
        if !loi && x.len() == 1 {
            b.push(x[0]);
        } else {
            b.push(u8::try_from(u32::from(c)).ok()?);
        }
    }
    Some(b)
}

pub fn go_ma_kep(s: &str) -> String {
    if s.is_ascii() {
        return s.to_string();
    }
    let thay = s.replace("Â\u{e001}", "Ãˆ").replace("Ã\u{e001}", "Ã±");
    let Some(b) = ma_hoa(&thay, WINDOWS_1252) else {
        return s.to_string();
    };
    let Ok(u) = std::str::from_utf8(&b) else {
        return s.to_string();
    };
    let u = u.trim_start_matches('\u{feff}');
    match ma_hoa(u, WINDOWS_1258) {
        Some(t3) => WINDOWS_1252.decode_without_bom_handling(&t3).0.into_owned(),
        None => u.to_string(),
    }
}

pub fn sua_ky_tu_thay(s: &str) -> String {
    if s.is_ascii() && !s.contains('~') {
        return s.to_string();
    }
    if s.chars().any(|c| c > '\u{ff}' && c != '∅') {
        return s.replace('Ð', "Đ").replace('ð', "đ");
    }
    let mut truoc = ' ';
    s.chars()
        .map(|c| {
            let sau_chu = truoc.is_ascii_alphabetic() || ('\u{a1}'..='\u{fe}').contains(&truoc);
            truoc = c;
            match c {
                '∅' if sau_chu => 'Ø',
                '~' if sau_chu => 'Þ',
                _ => c,
            }
        })
        .collect()
}

pub fn tcvn3_sang_unicode(s: &str, mac_dinh: Option<Ma>) -> String {
    if bang_ma(s).or(mac_dinh) == Some(Ma::Tcvn3) {
        s.chars().map(|c| tra(c).unwrap_or(c)).collect()
    } else {
        s.to_string()
    }
}

/// Đếm hai bảng mã; hòa thì lấy bảng gặp trước (Counter.most_common).
#[derive(Default)]
struct Dem {
    ds: Vec<(Ma, usize)>,
}

impl Dem {
    fn them(&mut self, m: Ma) {
        match self.ds.iter_mut().find(|(x, _)| *x == m) {
            Some((_, n)) => *n += 1,
            None => self.ds.push((m, 1)),
        }
    }

    fn nhieu_nhat(&self) -> Option<Ma> {
        let mut tot: Option<(Ma, usize)> = None;
        for &(m, n) in &self.ds {
            if tot.is_none_or(|(_, t)| n > t) {
                tot = Some((m, n));
            }
        }
        tot.map(|(m, _)| m)
    }
}

pub fn giai_ma_texts(texts: &[Chu]) -> Vec<Chu> {
    use std::collections::HashMap;
    let mut ra: Vec<Chu> = texts
        .iter()
        .map(|t| Chu {
            lines: t
                .lines
                .iter()
                .map(|l| sua_ky_tu_thay(&go_ma_kep(l)))
                .collect(),
            ..t.clone()
        })
        .collect();
    let mut nhom: HashMap<(String, bool), Dem> = HashMap::new();
    let mut tong = Dem::default();
    for t in &ra {
        for m in t.lines.iter().filter_map(|l| bang_ma(l)) {
            nhom.entry((t.level.clone(), t.lines.len() > 1))
                .or_default()
                .them(m);
            tong.them(m);
        }
    }
    let ca_to = tong.nhieu_nhat();
    for t in &mut ra {
        let md = nhom
            .get(&(t.level.clone(), t.lines.len() > 1))
            .and_then(Dem::nhieu_nhat)
            .or(ca_to);
        t.lines = t.lines.iter().map(|l| tcvn3_sang_unicode(l, md)).collect();
    }
    ra
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doi_bang_ma() {
        assert_eq!(
            tcvn3_sang_unicode("NguyÔn V¨n Dòng", None),
            "Nguyễn Văn Dũng"
        );
        assert_eq!(tcvn3_sang_unicode("xã", None), "xã");
        assert_eq!(tcvn3_sang_unicode("xã", Some(Ma::Tcvn3)), "xó");
        assert_eq!(bang_ma("Nguyễn"), Some(Ma::Unicode));
        assert_eq!(go_ma_kep("ï»¿ThÂ«n VÌ£ TrÃ¯"), "Th«n Vò Trï");
        assert_eq!(
            tcvn3_sang_unicode(&go_ma_kep("ï»¿ThÂ«n VÌ£ TrÃ¯"), None),
            "Thôn Vũ Trù"
        );
        assert_eq!(sua_ky_tu_thay("t∅nh Đ~"), "t∅nh Đ~".replace('Ð', "Đ"));
        assert_eq!(sua_ky_tu_thay("T∅ lÖ, §¬n v~ ∅ 5~"), "TØ lÖ, §¬n vÞ ∅ 5~");
    }
}
