//! Mẫu `re` của Python viết nguyên văn, vị trí tính theo ký tự như Python.
//!
//! [`Mau`] dịch mẫu Python sang cú pháp của crate regex / fancy-regex: `\s`, `\w`, `\b`, `$`, IGNORECASE đổi cho đúng nghĩa của Python
//! (xem [`crate::py`]). Mẫu có nhìn trước / sau chạy bằng fancy-regex (lùi từng bước như Python) và chỉ chạy từ chỗ bản đã bỏ các phần
//! nhìn trước / sau khớp được: bỏ điều kiện chỉ làm mẫu rộng ra, nên trước chỗ đó chắc chắn không có gì. Vượt giới hạn lùi →
//! [`Loi::KhongChac`](crate::Loi).

use std::borrow::Cow;

use crate::loi::{Kq, khong_chac};

/// Chuỗi kèm vị trí byte của từng ký tự (chuỗi ASCII không cần).
pub struct Van<'a> {
    s: Cow<'a, str>,
    dau: Vec<usize>,
}

impl<'a> Van<'a> {
    pub fn moi(s: impl Into<Cow<'a, str>>) -> Van<'a> {
        let s = s.into();
        let dau = if s.is_ascii() {
            Vec::new()
        } else {
            s.char_indices().map(|(i, _)| i).chain([s.len()]).collect()
        };
        Van { s, dau }
    }

    pub fn str(&self) -> &str {
        &self.s
    }

    /// `len(s)`
    pub fn dai(&self) -> usize {
        self.dau.len().checked_sub(1).unwrap_or(self.s.len())
    }

    /// Vị trí byte của ký tự thứ i (quá cuối → cuối, như cắt lát của Python).
    fn byte(&self, i: usize) -> usize {
        if self.dau.is_empty() {
            i.min(self.s.len())
        } else {
            self.dau.get(i).copied().unwrap_or(self.s.len())
        }
    }

    /// Ký tự ở vị trí byte b.
    fn ky(&self, b: usize) -> usize {
        if self.dau.is_empty() {
            b
        } else {
            self.dau.partition_point(|&x| x < b)
        }
    }

    /// `s[a:b]`
    pub fn cat(&self, a: usize, b: usize) -> &str {
        self.s.get(self.byte(a)..self.byte(b)).unwrap_or("")
    }

    /// `s[a:]`
    pub fn tu(&self, a: usize) -> &str {
        self.s.get(self.byte(a)..).unwrap_or("")
    }

    /// `s.find(x, a)`
    pub fn vi_tri(&self, x: &str, a: usize) -> Option<usize> {
        let b = self.byte(a);
        self.s.get(b..)?.find(x).map(|i| self.ky(b + i))
    }

    /// `s.rfind(x, 0, b)`
    pub fn vi_tri_cuoi(&self, x: &str, b: usize) -> Option<usize> {
        self.s.get(..self.byte(b))?.rfind(x).map(|i| self.ky(i))
    }
}

/// Một lần khớp: vị trí các nhóm theo ký tự; nhóm 0 là cả mẫu.
pub struct Khop<'v> {
    v: &'v Van<'v>,
    nhom: Nhom,
}

impl<'v> Khop<'v> {
    /// `m.span(g)`; nhóm không khớp → None
    pub fn khoang(&self, g: usize) -> Option<(usize, usize)> {
        self.nhom.get(g).copied().flatten()
    }

    /// `m.start(g)` của nhóm chắc chắn có trong lần khớp.
    pub fn dau(&self, g: usize) -> usize {
        self.khoang(g).map_or(0, |x| x.0)
    }

    /// `m.end(g)`
    pub fn het(&self, g: usize) -> usize {
        self.khoang(g).map_or(0, |x| x.1)
    }

    /// `m.group(g)` (nhóm không khớp → '')
    pub fn chu(&self, g: usize) -> &'v str {
        self.v.cat(self.dau(g), self.het(g))
    }
}

/// Khoảng của từng nhóm.
type Nhom = Vec<Option<(usize, usize)>>;

pub struct Mau {
    /// Cả mẫu; hoặc mẫu đã bỏ phần nhìn trước / sau khi có `day`.
    so: regex::Regex,
    day: Option<fancy_regex::Regex>,
}

/// `mau!(TEN, r"mẫu Python")`, `mau!(TEN, r"…", "is")`: cờ i = IGNORECASE, s = DOTALL, m = MULTILINE. Mẫu sai lộ ngay ở cargo test.
macro_rules! mau {
    ($ten:ident, $mau:expr) => {
        $crate::mau::mau!($ten, $mau, "");
    };
    ($ten:ident, $mau:expr, $co:expr) => {
        static $ten: std::sync::LazyLock<$crate::mau::Mau> = std::sync::LazyLock::new(|| $crate::mau::Mau::moi($mau, $co));
    };
}
pub(crate) use mau;

/// Mẫu Python → cú pháp crate regex. `bo_nhin`: bỏ phần nhìn trước / sau. → (mẫu, có phần nhìn trước / sau)
fn dich(mau: &str, co: &str, bo_nhin: bool) -> (String, bool) {
    const TRANG: &str = r"\s\x1c-\x1f";
    const TU: &str = r"\p{L}\p{N}_";
    let mut ra = String::new();
    if !co.is_empty() {
        ra = format!("(?{co})");
    }
    // (?i) gấp cả lớp chữ: dấu rời U+0345 (gấp với ι) thành chữ. Lớp chữ / số không phân biệt hoa thường nên tắt i ở đó.
    let tu = if co.contains('i') {
        format!("(?-i:[{TU}])")
    } else {
        format!("[{TU}]")
    };
    let mut nhin = false;
    let mut trong_lop = false;
    let mut sau = 0; // độ sâu ngoặc đang bỏ
    let mut k = mau.chars().peekable();
    let nhin_dau = |con: &str| ["(?=", "(?!", "(?<=", "(?<!"].iter().any(|d| con.starts_with(d));
    let mut vi_tri = 0;
    while let Some(c) = k.next() {
        let con = mau.get(vi_tri..).unwrap_or("");
        vi_tri += c.len_utf8();
        let mut ghi = String::new();
        if c == '\\' {
            let x = k.next().unwrap_or('\\');
            vi_tri += x.len_utf8();
            match (x, trong_lop) {
                ('s', true) => ghi += TRANG,
                ('s', false) => ghi = format!("[{TRANG}]"),
                ('S', false) => ghi = format!("[^{TRANG}]"),
                ('w', true) => ghi += TU,
                ('w', false) => ghi += &tu,
                ('b', false) => {
                    nhin = true;
                    if !bo_nhin {
                        ghi = format!("(?:(?<={tu})(?!{tu})|(?<!{tu})(?={tu}))");
                    }
                }
                _ => ghi.extend(['\\', x]),
            }
        } else if trong_lop {
            if c == '[' {
                ghi.push('\\');
            }
            ghi.push(c);
            trong_lop = c != ']';
        } else if c == '[' {
            trong_lop = true;
            ghi.push(c);
            if k.next_if_eq(&'^').is_some() {
                vi_tri += 1;
                ghi.push('^');
            }
        } else if c == '(' && sau > 0 {
            sau += 1;
        } else if c == '(' && nhin_dau(con) {
            nhin = true;
            if bo_nhin {
                sau = 1;
            }
            ghi.push(c);
        } else if c == ')' && sau > 0 {
            sau -= 1;
            continue;
        } else if c == '$' && !co.contains('m') {
            nhin = true;
            if !bo_nhin {
                ghi += r"(?=\n?\z)";
            }
        } else if c == 'i' && co.contains('i') {
            ghi += "[iIİı]";
        } else {
            ghi.push(c);
        }
        if sau == 0 {
            ra += &ghi;
        }
    }
    (ra, nhin)
}

impl Mau {
    #[allow(clippy::expect_used)] // chỉ nhận mẫu viết sẵn trong mã
    pub fn moi(mau: &str, co: &str) -> Mau {
        let (du, nhin) = dich(mau, co, false);
        let gon = if nhin { dich(mau, co, true).0 } else { du.clone() };
        let day = nhin.then(|| {
            let mut b = fancy_regex::RegexBuilder::new(&du);
            b.optimize(false).seek(false); // bước lọc là của `so`; bản tối ưu của fancy-regex còn mới
            b.build().expect("mẫu regex viết sẵn")
        });
        Mau {
            so: regex::Regex::new(&gon).expect("mẫu regex viết sẵn"),
            day,
        }
    }

    /// Nhóm (vị trí byte) của lần khớp đầu tiên từ byte `tu` trong `s`.
    fn khop_byte(&self, s: &str, tu: usize) -> Kq<Option<Nhom>> {
        let Some(day) = &self.day else {
            return Ok(self
                .so
                .captures_at(s, tu)
                .map(|m| m.iter().map(|g| g.map(|x| (x.start(), x.end()))).collect()));
        };
        let Some(dau) = self.so.find_at(s, tu) else {
            return Ok(None);
        };
        match day.captures_from_pos(s, dau.start()) {
            Ok(m) => Ok(m.map(|m| m.iter().map(|g| g.map(|x| (x.start(), x.end()))).collect())),
            Err(_) => khong_chac("mẫu lùi quá nhiều bước"),
        }
    }

    /// `re.search(s, tu, den)`
    pub fn tim_trong<'v>(&self, v: &'v Van<'v>, tu: usize, den: usize) -> Kq<Option<Khop<'v>>> {
        let (a, b) = (v.byte(tu), v.byte(den));
        if a > b {
            return Ok(None);
        }
        let s = v.str().get(..b).unwrap_or("");
        Ok(self.khop_byte(s, a)?.map(|nhom| Khop {
            v,
            nhom: nhom.into_iter().map(|g| g.map(|(x, y)| (v.ky(x), v.ky(y)))).collect(),
        }))
    }

    /// `re.search(s)`
    pub fn tim<'v>(&self, v: &'v Van<'v>) -> Kq<Option<Khop<'v>>> {
        self.tim_trong(v, 0, v.dai())
    }

    /// `re.search(s, tu)`
    pub fn tim_tu<'v>(&self, v: &'v Van<'v>, tu: usize) -> Kq<Option<Khop<'v>>> {
        self.tim_trong(v, tu, v.dai())
    }

    /// `re.match(s, tu)`
    pub fn dau_tu<'v>(&self, v: &'v Van<'v>, tu: usize) -> Kq<Option<Khop<'v>>> {
        Ok(self.tim_tu(v, tu)?.filter(|m| m.dau(0) == tu))
    }

    /// `list(re.finditer(s, tu, den))`
    pub fn moi_cho_trong<'v>(&self, v: &'v Van<'v>, tu: usize, den: usize) -> Kq<Vec<Khop<'v>>> {
        let mut ra = Vec::new();
        let mut i = tu;
        while let Some(m) = self.tim_trong(v, i, den)? {
            i = m.het(0).max(m.dau(0) + 1); // mẫu ở đây không khớp chuỗi rỗng
            ra.push(m);
        }
        Ok(ra)
    }

    /// `list(re.finditer(s))`
    pub fn moi_cho<'v>(&self, v: &'v Van<'v>) -> Kq<Vec<Khop<'v>>> {
        self.moi_cho_trong(v, 0, v.dai())
    }

    /// `bool(re.search(s))` với chuỗi ngoài văn bản trang.
    pub fn co(&self, s: &str) -> Kq<bool> {
        if self.day.is_none() {
            return Ok(self.so.is_match(s));
        }
        Ok(self.khop_byte(s, 0)?.is_some())
    }

    /// `re.sub(mẫu, thay, s)`; `thay` là chuỗi thường
    pub fn thay(&self, s: &str, thay: &str) -> Kq<String> {
        let mut ra = String::with_capacity(s.len());
        let mut i = 0;
        while let Some((a, b)) = self.khop_byte(s, i)?.and_then(|g| g.first().copied().flatten()) {
            if b == a {
                return khong_chac("mẫu khớp chuỗi rỗng");
            }
            ra += s.get(i..a).unwrap_or("");
            ra += thay;
            i = b;
        }
        ra.push_str(s.get(i..).unwrap_or(""));
        Ok(ra)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dich_mau_python() {
        assert_eq!(
            dich(r"(?<!\d)a\s*[^\s[](?=x|[)])$", "", false).0,
            r"(?<!\d)a[\s\x1c-\x1f]*[^\s\x1c-\x1f\[](?=x|[)])(?=\n?\z)"
        );
        assert_eq!(dich(r"(?<!\d)a(?=x|[)](b))\b.(?!c)$", "s", true), ("(?s)a.".to_string(), true));
        assert_eq!(dich("^a$", "m", false), ("(?m)^a$".to_string(), false));
        assert_eq!(dich(r"d\i[i]i", "i", false).0, r"(?i)d\i[i][iIİı]");
    }

    #[test]
    fn dau_roi_khong_thanh_chu_khi_khong_phan_biet_hoa_thuong() {
        let m = Mau::moi(r"\bcan\s*cuoc\w", "i");
        assert!(m.co("\u{345}CAN cuoc1").unwrap());
        assert!(!m.co("ιcan cuoc1").unwrap() && !m.co("can cuoc\u{345}").unwrap());
    }

    #[test]
    fn vi_tri_theo_ky_tu() {
        let v = Van::moi("Đất số 12, đất số 345");
        let m = Mau::moi(r"(?<!\d)(\d{2,3})(?!\d)", "").moi_cho(&v).unwrap();
        let ra: Vec<_> = m.iter().map(|m| (m.dau(1), m.het(1), m.chu(1))).collect();
        assert_eq!(ra, [(7, 9, "12"), (18, 21, "345")]);
        assert_eq!(
            (v.cat(0, 3), v.dai(), v.vi_tri("đất", 1), v.vi_tri_cuoi("số", 10)),
            ("Đất", 21, Some(11), Some(4))
        );
    }
}
