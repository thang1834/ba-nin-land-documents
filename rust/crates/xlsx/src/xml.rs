//! XML hai cách: theo vị trí byte (biết phần tử nằm ở đâu trong chuỗi gốc để chép nguyên phần không sửa) và cây nhỏ (phần tử ngắn, giữ
//! nguyên tiền tố, thứ tự thuộc tính, khoảng trắng).

use std::borrow::Cow;
use std::ops::Range;

use quick_xml::Reader;
use quick_xml::events::{BytesRef, BytesStart, Event};

use crate::loi::{Kq, loi};

pub const KHAI_BAO: &str = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n";

pub struct Doc<'a> {
    r: Reader<&'a [u8]>,
    nen: usize,
}

/// Bộ đọc trên đoạn `x`; vị trí trả về tính từ `nen`.
pub fn doc(x: &str, nen: usize) -> Doc<'_> {
    let mut r = Reader::from_str(x);
    // đoạn con của một file: thẻ đóng của phần tử cha không có thẻ mở trong đoạn
    r.config_mut().allow_unmatched_ends = true;
    Doc { r, nen }
}

impl<'a> Doc<'a> {
    pub fn vi_tri(&self) -> usize {
        self.nen + usize::try_from(self.r.buffer_position()).unwrap_or(usize::MAX - self.nen)
    }

    /// (vị trí đầu, sự kiện, vị trí cuối)
    pub fn tiep(&mut self) -> Kq<(usize, Event<'a>, usize)> {
        let dau = self.vi_tri();
        let e = self.r.read_event()?;
        Ok((dau, e, self.vi_tri()))
    }
}

/// Giá trị (đã giải mã) của thuộc tính `ten`.
pub fn thuoc_tinh(e: &BytesStart<'_>, ten: &str) -> Kq<Option<String>> {
    for a in e.attributes().with_checks(false) {
        let a = a?;
        if a.key.as_ref() == ten {
            return Ok(Some(giai(&a.value)?.into_owned()));
        }
    }
    Ok(None)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Nut {
    The(The),
    Chu(String),
    /// Chú thích, chỉ thị xử lý, đoạn XML đã dựng sẵn: giữ nguyên văn.
    Tho(String),
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct The {
    pub ten: String,
    pub tt: Vec<(String, String)>,
    pub con: Vec<Nut>,
}

impl The {
    pub fn moi(ten: &str) -> Self {
        The {
            ten: ten.to_string(),
            ..The::default()
        }
    }

    /// Thẻ kèm thuộc tính.
    pub fn voi(ten: &str, tt: &[(&str, &str)]) -> Self {
        let mut t = The::moi(ten);
        for (k, v) in tt {
            t.tt.push(((*k).to_string(), (*v).to_string()));
        }
        t
    }

    pub fn chu_trong(ten: &str, chu: &str) -> Self {
        let mut t = The::moi(ten);
        t.con.push(Nut::Chu(chu.to_string()));
        t
    }

    fn tu(e: &BytesStart<'_>) -> Kq<Self> {
        let mut t = The::moi(e.name().as_ref());
        for a in e.attributes().with_checks(false) {
            let a = a?;
            t.tt.push((a.key.as_ref().to_string(), giai(&a.value)?.into_owned()));
        }
        Ok(t)
    }

    pub fn lay(&self, k: &str) -> Option<&str> {
        self.tt.iter().find(|(a, _)| a == k).map(|(_, v)| v.as_str())
    }

    /// Thuộc tính theo tên không tiền tố (r:id…), bỏ khai báo xmlns.
    pub fn lay_cuoi(&self, k: &str) -> Option<&str> {
        self.tt
            .iter()
            .find(|(a, _)| a.split_once(':').is_some_and(|(p, t)| p != "xmlns" && t == k))
            .map(|(_, v)| v.as_str())
    }

    pub fn dat(&mut self, k: &str, v: &str) {
        match self.tt.iter_mut().find(|(a, _)| a == k) {
            Some(o) => o.1 = v.to_string(),
            None => self.tt.push((k.to_string(), v.to_string())),
        }
    }

    pub fn bo(&mut self, k: &str) {
        self.tt.retain(|(a, _)| a != k);
    }

    pub fn them(&mut self, t: The) {
        self.con.push(Nut::The(t));
    }

    pub fn cac(&self) -> impl DoubleEndedIterator<Item = &The> {
        self.con.iter().filter_map(|n| match n {
            Nut::The(t) => Some(t),
            _ => None,
        })
    }

    pub fn cac_mut(&mut self) -> impl Iterator<Item = &mut The> {
        self.con.iter_mut().filter_map(|n| match n {
            Nut::The(t) => Some(t),
            _ => None,
        })
    }

    pub fn con(&self, ten: &str) -> Option<&The> {
        self.cac().find(|t| t.ten == ten)
    }

    pub fn con_mut(&mut self, ten: &str) -> Option<&mut The> {
        self.cac_mut().find(|t| t.ten == ten)
    }

    /// Chữ nằm thẳng trong thẻ (không vào thẻ con).
    pub fn chu(&self) -> String {
        self.con
            .iter()
            .filter_map(|n| match n {
                Nut::Chu(s) => Some(s.as_str()),
                _ => None,
            })
            .collect()
    }

    pub fn bo_con(&mut self, ten: &str) {
        self.con.retain(|n| !matches!(n, Nut::The(t) if t.ten == ten));
    }

    pub fn ghi(&self, ra: &mut String) {
        ra.push('<');
        ra.push_str(&self.ten);
        for (k, v) in &self.tt {
            ra.push(' ');
            ra.push_str(k);
            ra.push_str("=\"");
            thoat_vao(v, true, ra);
            ra.push('"');
        }
        if self.con.is_empty() {
            ra.push_str("/>");
            return;
        }
        ra.push('>');
        for n in &self.con {
            match n {
                Nut::The(t) => t.ghi(ra),
                Nut::Chu(s) => thoat_vao(s, false, ra),
                Nut::Tho(s) => ra.push_str(s),
            }
        }
        ra.push_str("</");
        ra.push_str(&self.ten);
        ra.push('>');
    }

    pub fn chuoi(&self) -> String {
        let mut s = String::new();
        self.ghi(&mut s);
        s
    }

    /// Cả file: khai báo XML rồi tới thẻ gốc.
    pub fn file(&self) -> String {
        let mut s = String::from(KHAI_BAO);
        self.ghi(&mut s);
        s
    }
}

/// Độ sâu tối đa của cây: cây dựng, chép, ghi, bỏ bằng đệ quy — XML lồng quá sâu (file độc) làm tràn ngăn xếp, cả tiến trình chết.
pub const SAU_TOI_DA: usize = 256;

/// Phần tử đầu tiên của `x`.
pub fn cay(x: &str) -> Kq<The> {
    let mut d = doc(x, 0);
    let mut chong: Vec<The> = Vec::new();
    loop {
        let xong = match d.tiep()?.1 {
            Event::Start(e) => {
                if chong.len() >= SAU_TOI_DA {
                    return loi("XML lồng quá sâu");
                }
                chong.push(The::tu(&e)?);
                continue;
            }
            Event::Empty(e) => The::tu(&e)?,
            Event::End(_) => match chong.pop() {
                Some(n) => n,
                None => return loi("XML: thẻ đóng thừa"),
            },
            Event::Eof => return loi("XML: phần tử cụt"),
            e => {
                if let Some(n) = chong.last_mut() {
                    match e {
                        Event::Text(t) => them_chu(n, &t.xml10_content()),
                        Event::CData(t) => them_chu(n, &t.xml10_content()),
                        Event::GeneralRef(r) => them_chu(n, tham_chieu(&r)?.encode_utf8(&mut [0; 4])),
                        Event::Comment(t) => {
                            let t: &str = &t;
                            n.con.push(Nut::Tho(format!("<!--{t}-->")));
                        }
                        Event::PI(t) => {
                            let t: &str = &t;
                            n.con.push(Nut::Tho(format!("<?{t}?>")));
                        }
                        _ => {}
                    }
                }
                continue;
            }
        };
        match chong.last_mut() {
            Some(cha) => cha.them(xong),
            None => return Ok(xong),
        }
    }
}

fn them_chu(cha: &mut The, s: &str) {
    if let Some(Nut::Chu(c)) = cha.con.last_mut() {
        c.push_str(s);
    } else {
        cha.con.push(Nut::Chu(s.to_string()));
    }
}

/// Giá trị thuộc tính: khoảng trắng thô thành dấu cách, thay tham chiếu ký tự / thực thể.
fn giai(v: &str) -> Kq<Cow<'_, str>> {
    let khong = |e| loi(format!("thuộc tính XML: {e}"));
    if v.contains(['\n', '\r', '\t']) {
        let v = v.replace("\r\n", " ").replace(['\n', '\r', '\t'], " ");
        return quick_xml::escape::unescape(&v).map_or_else(khong, |s| Ok(Cow::Owned(s.into_owned())));
    }
    quick_xml::escape::unescape(v).map_or_else(khong, Ok)
}

/// Ký tự của một tham chiếu `&…;` trong chữ.
pub fn tham_chieu(r: &BytesRef<'_>) -> Kq<char> {
    if r.is_char_ref() {
        return match r.resolve_char_ref()? {
            Some(c) => Ok(c),
            None => loi("tham chiếu ký tự XML hỏng"),
        };
    }
    match r.xml10_content().as_ref() {
        "lt" => Ok('<'),
        "gt" => Ok('>'),
        "amp" => Ok('&'),
        "quot" => Ok('"'),
        "apos" => Ok('\''),
        _ => loi("thực thể XML lạ"),
    }
}

/// Dựng lại thẻ mở `e` với các thuộc tính `thay` (None = bỏ; chưa có thì thêm cuối).
pub fn the_moi(e: &BytesStart<'_>, thay: &[(&str, Option<&str>)], dong: bool) -> Kq<String> {
    let mut s = format!("<{}", e.name().as_ref());
    let mut con: Vec<&(&str, Option<&str>)> = thay.iter().collect();
    for a in e.attributes().with_checks(false) {
        let a = a?;
        let k = a.key.as_ref();
        let v: &str = match con.iter().position(|t| t.0 == k) {
            Some(i) => match con.remove(i).1 {
                Some(v) => v,
                None => continue,
            },
            None => &a.value,
        };
        let nhay = if v.contains('"') { '\'' } else { '"' };
        s.push_str(&format!(" {k}={nhay}{v}{nhay}"));
    }
    for (k, v) in con {
        if let Some(v) = v {
            s.push_str(&format!(" {k}=\"{v}\""));
        }
    }
    s.push_str(if dong { "/>" } else { ">" });
    Ok(s)
}

/// Chữ → nội dung phần tử / giá trị thuộc tính (`\r` thành tham chiếu: để thô thì bộ đọc đổi thành `\n`). Ký tự XML cấm thì bỏ.
pub fn thoat_vao(s: &str, thuoc_tinh: bool, ra: &mut String) {
    for c in s.chars() {
        match c {
            '&' => ra.push_str("&amp;"),
            '<' => ra.push_str("&lt;"),
            '>' => ra.push_str("&gt;"),
            '\r' => ra.push_str("&#13;"),
            '"' if thuoc_tinh => ra.push_str("&quot;"),
            '\n' if thuoc_tinh => ra.push_str("&#10;"),
            '\t' if thuoc_tinh => ra.push_str("&#9;"),
            '\t' | '\n' => ra.push(c),
            '\u{0}'..='\u{1f}' | '\u{fffe}' | '\u{ffff}' => {}
            c => ra.push(c),
        }
    }
}

pub fn thoat(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 8);
    thoat_vao(s, false, &mut o);
    o
}

/// Áp các chỗ sửa (khoảng byte → chuỗi thay) lên `x`; các khoảng không chồng nhau.
pub fn sua(x: &str, mut ds: Vec<(Range<usize>, String)>) -> String {
    ds.sort_by_key(|(r, _)| r.start);
    let mut o = String::with_capacity(x.len() + ds.iter().map(|(_, s)| s.len()).sum::<usize>());
    let mut den = 0;
    for (r, s) in ds {
        o.push_str(&x[den..r.start]);
        o.push_str(&s);
        den = r.end;
    }
    o.push_str(&x[den..]);
    o
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cay_giu_nguyen() {
        let x = "<a:b x=\"1&amp;&#10;\" y='\"'><c/> chữ &lt;&#13;<!--k--><d>1</d></a:b>";
        let t = cay(x).unwrap();
        assert_eq!(t.lay("x"), Some("1&\n"));
        assert_eq!(t.con("d").map(The::chu).as_deref(), Some("1"));
        assert_eq!(
            t.chuoi(),
            "<a:b x=\"1&amp;&#10;\" y=\"&quot;\"><c/> chữ &lt;&#13;<!--k--><d>1</d></a:b>"
        );
        assert_eq!(cay("<a b='x\ny'/>").unwrap().lay("b"), Some("x y"));
        assert!(cay("<a>").is_err());
        let sau = |n: usize| format!("{}{}", "<a>".repeat(n), "</a>".repeat(n));
        assert!(cay(&sau(SAU_TOI_DA)).is_ok());
        assert!(cay(&sau(SAU_TOI_DA + 1)).is_err());
    }
}
