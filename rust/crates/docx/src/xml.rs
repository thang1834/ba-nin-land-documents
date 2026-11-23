//! Cây XML nhỏ trên quick-xml: giữ nguyên tiền tố, thứ tự thuộc tính, khoảng trắng — thứ không đụng tới ra y như lúc vào.

use loi::{Kq, Loi};
use quick_xml::XmlVersion;
use quick_xml::events::{BytesStart, Event};
use quick_xml::reader::Reader;

use crate::khong_chac;

/// Câu của lxml khi chữ có ký tự XML cấm (python-docx ghi chữ qua lxml).
pub const KY_TU_CAM: &str = "All strings must be XML compatible: Unicode or ASCII, no NULL bytes or control characters";

/// Chữ lxml nhận được; có ký tự điều khiển (trừ tab, xuống dòng), U+FFFE, U+FFFF → ValueError cùng câu.
pub fn kiem_chu(s: &str) -> Kq<()> {
    let cam = |c: char| matches!(c, '\0'..='\x08' | '\x0b' | '\x0c' | '\x0e'..='\x1f' | '\u{fffe}' | '\u{ffff}');
    if s.contains(cam) {
        return Err(Loi::GiaTri(KY_TU_CAM.to_string()));
    }
    Ok(())
}

#[derive(Debug, Clone)]
pub enum Nut {
    The(The),
    Chu(String),
    /// Chú thích, chỉ thị xử lý: giữ nguyên văn.
    Tho(String),
}

#[derive(Debug, Clone, Default)]
pub struct The {
    pub ten: String,
    pub tt: Vec<(String, String)>,
    pub con: Vec<Nut>,
}

impl The {
    pub fn moi(ten: &str) -> Self {
        The {
            ten: ten.to_string(),
            ..Default::default()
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

    /// Thẻ kèm thẻ con.
    pub fn gom(ten: &str, con: Vec<The>) -> Self {
        let mut t = The::moi(ten);
        t.con = con.into_iter().map(Nut::The).collect();
        t
    }

    pub fn lay(&self, k: &str) -> Option<&str> {
        self.tt.iter().find(|(a, _)| a == k).map(|(_, v)| v.as_str())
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

    /// Các thẻ con cùng tên.
    pub fn cac_ten<'a>(&'a self, ten: &'a str) -> impl DoubleEndedIterator<Item = &'a The> {
        self.cac().filter(move |t| t.ten == ten)
    }

    /// Thẻ con đầu tiên theo tên.
    pub fn con_dau(&self, ten: &str) -> Option<&The> {
        self.cac().find(|t| t.ten == ten)
    }

    pub fn con_dau_mut(&mut self, ten: &str) -> Option<&mut The> {
        self.cac_mut().find(|t| t.ten == ten)
    }

    /// Vị trí (trong `con`) của thẻ con đầu tiên theo tên.
    pub fn vi_tri(&self, ten: &str) -> Option<usize> {
        self.con.iter().position(|n| matches!(n, Nut::The(t) if t.ten == ten))
    }

    /// Thẻ con ở vị trí `i` của `con`.
    pub fn o(&mut self, i: usize) -> Option<&mut The> {
        match self.con.get_mut(i) {
            Some(Nut::The(t)) => Some(t),
            _ => None,
        }
    }

    /// `.text` của lxml: chữ trước thẻ con (hay chú thích) đầu tiên.
    pub fn chu(&self) -> String {
        self.con
            .iter()
            .map_while(|n| match n {
                Nut::Chu(s) => Some(s.as_str()),
                _ => None,
            })
            .collect()
    }

    pub fn bo_con(&mut self, ten: &str) {
        self.con.retain(|n| !matches!(n, Nut::The(t) if t.ten == ten));
    }

    /// Bỏ mọi thẻ con trừ thẻ tên `giu` (`clear_content` của python-docx).
    pub fn bo_tru(&mut self, giu: &str) {
        self.con.retain(|n| match n {
            Nut::The(t) => t.ten == giu,
            _ => true,
        });
    }

    /// `insert_element_before` của python-docx: chèn trước thẻ con thuộc `sau` — xét theo thứ tự của `sau`, không theo thứ tự trong cây.
    pub fn chen_truoc(&mut self, t: The, sau: &[&str]) {
        let i = sau.iter().find_map(|s| self.vi_tri(s)).unwrap_or(self.con.len());
        self.con.insert(i, Nut::The(t));
    }

    /// Duyệt mọi thẻ của cây (cả gốc) theo thứ tự trong file.
    pub fn duyet<'a>(&'a self, f: &mut dyn FnMut(&'a The)) {
        f(self);
        for t in self.cac() {
            t.duyet(f);
        }
    }

    /// Thẻ con cháu đầu tiên theo tên (`find('.//…')`).
    pub fn tim(&self, ten: &str) -> Option<&The> {
        self.cac().find_map(|t| if t.ten == ten { Some(t) } else { t.tim(ten) })
    }

    pub fn ghi(&self, ra: &mut String) {
        ra.push('<');
        ra.push_str(&self.ten);
        for (k, v) in &self.tt {
            ra.push(' ');
            ra.push_str(k);
            ra.push_str("=\"");
            thoat(v, true, ra);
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
                Nut::Chu(s) => thoat(s, false, ra),
                Nut::Tho(s) => ra.push_str(s),
            }
        }
        ra.push_str("</");
        ra.push_str(&self.ten);
        ra.push('>');
    }
}

fn thoat(s: &str, thuoc_tinh: bool, ra: &mut String) {
    for c in s.chars() {
        match c {
            '&' => ra.push_str("&amp;"),
            '<' => ra.push_str("&lt;"),
            '>' => ra.push_str("&gt;"),
            '"' if thuoc_tinh => ra.push_str("&quot;"),
            '\n' if thuoc_tinh => ra.push_str("&#10;"),
            '\t' if thuoc_tinh => ra.push_str("&#9;"),
            '\r' => ra.push_str("&#13;"),
            c => ra.push(c),
        }
    }
}

fn hong<E>(_: E) -> Loi {
    Loi::KhongChac("XML hỏng")
}

fn mo(e: &BytesStart) -> Kq<The> {
    let mut t = The::moi(e.name().as_ref());
    for a in e.attributes() {
        let a = a.map_err(hong)?;
        let v = a.normalized_value(XmlVersion::Implicit1_0).map_err(hong)?;
        t.tt.push((a.key.as_ref().to_string(), v.into_owned()));
    }
    Ok(t)
}

fn dinh(chong: &mut [The]) -> Kq<&mut The> {
    chong.last_mut().ok_or(Loi::KhongChac("XML hỏng"))
}

fn them_chu(cha: &mut The, s: &str) {
    if let Some(Nut::Chu(c)) = cha.con.last_mut() {
        c.push_str(s);
    } else if !s.is_empty() {
        cha.con.push(Nut::Chu(s.to_string()));
    }
}

/// Đọc một phần XML → thẻ gốc (bỏ dòng khai báo, ghi lại bằng [`xuat`]). Không phải UTF-8, có DOCTYPE, XML hỏng → KhongChac.
pub fn doc(b: &[u8]) -> Kq<The> {
    let s = std::str::from_utf8(b).map_err(|_| Loi::KhongChac("XML không phải UTF-8"))?;
    let mut r = Reader::from_str(s.trim_start_matches('\u{feff}'));
    let mut chong: Vec<The> = vec![The::default()];
    loop {
        match r.read_event().map_err(hong)? {
            Event::Start(e) => chong.push(mo(&e)?),
            Event::Empty(e) => {
                let t = mo(&e)?;
                dinh(&mut chong)?.them(t);
            }
            Event::End(_) => {
                let t = chong.pop().ok_or(Loi::KhongChac("XML thừa thẻ đóng"))?;
                dinh(&mut chong)?.them(t);
            }
            Event::Text(e) => {
                let c = dinh(&mut chong)?;
                if !c.ten.is_empty() {
                    them_chu(c, &e.xml10_content());
                }
            }
            Event::CData(e) => them_chu(dinh(&mut chong)?, &e.xml10_content()),
            Event::GeneralRef(e) => {
                let chu = match e.resolve_char_ref().map_err(hong)? {
                    Some(c) => c.to_string(),
                    None => {
                        let ten: &str = &e;
                        match ten {
                            "amp" => "&",
                            "lt" => "<",
                            "gt" => ">",
                            "quot" => "\"",
                            "apos" => "'",
                            _ => return khong_chac("thực thể XML lạ"),
                        }
                        .to_string()
                    }
                };
                them_chu(dinh(&mut chong)?, &chu);
            }
            Event::Comment(e) => {
                let s: &str = &e;
                let s = format!("<!--{s}-->");
                dinh(&mut chong)?.con.push(Nut::Tho(s));
            }
            Event::PI(e) => {
                let s: &str = &e;
                let s = format!("<?{s}?>");
                dinh(&mut chong)?.con.push(Nut::Tho(s));
            }
            Event::Decl(d) => {
                let khai: &str = &d;
                if khai.contains("encoding") && !khai.to_ascii_lowercase().contains("utf-8") {
                    return khong_chac("XML không phải UTF-8");
                }
            }
            Event::DocType(_) => return khong_chac("XML có DOCTYPE"),
            Event::Eof => break,
        }
    }
    if chong.len() != 1 {
        return khong_chac("XML hỏng");
    }
    let mut goc = chong.pop().unwrap_or_default().con.into_iter().filter_map(|n| match n {
        Nut::The(t) => Some(t),
        _ => None,
    });
    match (goc.next(), goc.next()) {
        (Some(t), None) => Ok(t),
        _ => khong_chac("XML không có đúng một thẻ gốc"),
    }
}

const KHAI_BAO: &str = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n";

pub fn xuat(t: &The) -> Vec<u8> {
    let mut s = String::from(KHAI_BAO);
    t.ghi(&mut s);
    s.into_bytes()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doc_ghi_giu_nguyen() {
        let s = "<a x=\"1\" y=\"&lt;&#10;\"><!--c--><b> chữ &amp; &gt; </b><?pi x?><c/></a>";
        let t = doc(s.as_bytes()).unwrap();
        assert_eq!(String::from_utf8(xuat(&t)).unwrap(), format!("{KHAI_BAO}{s}"));
    }

    #[test]
    fn chu_truoc_the_con() {
        let t = doc("<t>mot<![CDATA[ hai]]><!--x--> ba</t>".as_bytes()).unwrap();
        assert_eq!(t.chu(), "mot hai");
    }

    #[test]
    fn xml_la_thi_khong_chac() {
        for s in [
            "<a>",
            "<a></b>",
            "<!DOCTYPE a><a/>",
            "<a/><b/>",
            "",
            "<a>&la;</a>",
            "<?xml version=\"1.0\" encoding=\"latin1\"?><a/>",
        ] {
            assert!(matches!(doc(s.as_bytes()), Err(Loi::KhongChac(_))), "{s}");
        }
        assert!(doc(b"<a>\xff</a>").is_err());
    }

    #[test]
    fn ky_tu_cam_nhu_lxml() {
        assert_eq!(kiem_chu("a\u{1}b"), Err(Loi::GiaTri(KY_TU_CAM.to_string())));
        assert!(kiem_chu("\u{ffff}").is_err());
        assert!(kiem_chu("a\t\n\r\u{7f}\u{85}").is_ok());
    }

    #[test]
    fn chen_theo_thu_tu_cua_danh_sach() {
        let mut t = doc(b"<r><d/><b/></r>").unwrap();
        t.chen_truoc(The::moi("a"), &["b", "c", "d"]);
        let ten: Vec<_> = t.cac().map(|x| x.ten.as_str()).collect();
        assert_eq!(ten, ["d", "a", "b"]);
    }
}
