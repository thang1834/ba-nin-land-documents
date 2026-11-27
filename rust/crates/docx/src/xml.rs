//! Cây XML nhỏ trên quick-xml: giữ nguyên tiền tố, thứ tự thuộc tính, khoảng trắng — thứ không đụng tới ra y như lúc vào.

use loi::{Kq, Loi};
use quick_xml::XmlVersion;
use quick_xml::events::{BytesRef, BytesStart, Event};
use quick_xml::reader::Reader;

use crate::khong_chac;

/// Câu của lxml khi chữ có ký tự XML cấm (python-docx ghi chữ qua lxml).
pub const KY_TU_CAM: &str = "All strings must be XML compatible: Unicode or ASCII, no NULL bytes or control characters";

/// Ký tự XML cấm.
fn cam(c: char) -> bool {
    matches!(c, '\0'..='\x08' | '\x0b' | '\x0c' | '\x0e'..='\x1f' | '\u{fffe}' | '\u{ffff}')
}

/// Chữ lxml nhận được; có ký tự điều khiển (trừ tab, xuống dòng), U+FFFE, U+FFFF → ValueError cùng câu.
pub fn kiem_chu(s: &str) -> Kq<()> {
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

const CO_CAM: &str = "XML có ký tự cấm";

fn hong<E>(_: E) -> Loi {
    Loi::KhongChac("XML hỏng")
}

fn hong_kq<T>() -> Kq<T> {
    Err(hong(()))
}

/// Tên thẻ / thuộc tính đúng dạng: tối đa một tiền tố.
fn ten_dung(ten: &str) -> bool {
    let phan = |s: &str| {
        let dung = |(i, c): (usize, char)| c.is_alphabetic() || c == '_' || i > 0 && (c.is_numeric() || matches!(c, '-' | '.'));
        !s.is_empty() && s.char_indices().all(dung)
    };
    match ten.split_once(':') {
        Some((a, b)) => phan(a) && phan(b),
        None => phan(ten),
    }
}

/// Mọi tiền tố dùng trong cây đều đã khai (`khai`: khai ở các thẻ trên).
pub fn kiem_khai<'a>(t: &'a The, khai: &mut Vec<&'a str>) -> Kq<()> {
    let truoc = khai.len();
    khai.extend(t.tt.iter().filter_map(|(k, _)| k.strip_prefix("xmlns:")));
    let co = |ten: &str| {
        let tien_to = ten.split_once(':').map_or("xml", |x| x.0);
        matches!(tien_to, "xml" | "xmlns") || khai.contains(&tien_to)
    };
    if !co(&t.ten) || !t.tt.iter().all(|(k, _)| co(k)) {
        return hong_kq();
    }
    for c in t.cac() {
        kiem_khai(c, khai)?;
    }
    khai.truncate(truoc);
    Ok(())
}

/// Cú pháp của thẻ mở. quick-xml dễ tính hơn lxml: tên sai dạng, "<" trong thuộc tính tự kiểm.
fn kiem_the(e: &BytesStart) -> Kq<()> {
    let mut dung = ten_dung(e.name().as_ref());
    for a in e.attributes() {
        let a = a.map_err(hong)?;
        dung &= ten_dung(a.key.as_ref()) && !a.value.contains('<');
    }
    if dung { Ok(()) } else { hong_kq() }
}

fn mo(e: &BytesStart) -> Kq<The> {
    kiem_the(e)?;
    let mut t = The::moi(e.name().as_ref());
    for a in e.attributes().with_checks(false) {
        let a = a.map_err(hong)?;
        let v = a.normalized_value(XmlVersion::Implicit1_0).map_err(hong)?;
        if v.contains(cam) {
            return khong_chac(CO_CAM);
        }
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

/// Ký tự của &#…; hay một trong năm thực thể có sẵn.
fn thuc_the(e: &BytesRef) -> Kq<char> {
    let ten: &str = e;
    match (e.resolve_char_ref().map_err(hong)?, ten) {
        (Some(c), _) if cam(c) => khong_chac(CO_CAM),
        (Some(c), _) => Ok(c),
        (None, "amp") => Ok('&'),
        (None, "lt") => Ok('<'),
        (None, "gt") => Ok('>'),
        (None, "quot") => Ok('"'),
        (None, "apos") => Ok('\''),
        _ => khong_chac("thực thể XML lạ"),
    }
}

fn mo_doc(b: &[u8]) -> Kq<Reader<&[u8]>> {
    let s = std::str::from_utf8(b).map_err(|_| Loi::KhongChac("XML không phải UTF-8"))?;
    if s.contains(cam) {
        return khong_chac(CO_CAM);
    }
    Ok(Reader::from_str(s.trim_start_matches('\u{feff}')))
}

/// XML đúng cú pháp (thẻ đóng mở khớp, thuộc tính đọc được) mà không dựng cây — nhanh hơn [`doc`] nhiều lần.
pub fn kiem(b: &[u8]) -> Kq<()> {
    let mut r = mo_doc(b)?;
    let (mut tang, mut co) = (0usize, false);
    loop {
        match r.read_event().map_err(hong)? {
            Event::Start(e) => {
                kiem_the(&e)?;
                (tang, co) = (tang + 1, true);
            }
            Event::Empty(e) => {
                kiem_the(&e)?;
                co = true;
            }
            Event::End(_) => tang = tang.saturating_sub(1),
            Event::GeneralRef(e) => {
                thuc_the(&e)?;
            }
            Event::DocType(_) => return khong_chac("XML có DOCTYPE"),
            Event::Eof => break,
            _ => {}
        }
    }
    if tang > 0 || !co { hong_kq() } else { Ok(()) }
}

/// Số tầng thẻ nhiều nhất (lxml cũng từ chối quá 256): cây duyệt và hủy bằng đệ quy, sâu nữa thì tràn ngăn xếp, chết cả tiến trình.
const SAU: usize = 250;

/// Đọc một phần XML → thẻ gốc (bỏ dòng khai báo, ghi lại bằng [`xuat`]). Không phải UTF-8, có DOCTYPE, quá sâu, XML hỏng → KhongChac.
pub fn doc(b: &[u8]) -> Kq<The> {
    let mut r = mo_doc(b)?;
    let mut chong: Vec<The> = vec![The::default()];
    loop {
        match r.read_event().map_err(hong)? {
            Event::Start(_) if chong.len() > SAU => return khong_chac("XML quá nhiều tầng"),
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
                let s = e.xml10_content();
                if !c.ten.is_empty() {
                    them_chu(c, &s);
                } else if !s.trim().is_empty() {
                    return hong_kq();
                }
            }
            Event::CData(e) => them_chu(dinh(&mut chong)?, &e.xml10_content()),
            Event::GeneralRef(e) => {
                let c = thuc_the(&e)?;
                them_chu(dinh(&mut chong)?, c.encode_utf8(&mut [0; 4]));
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

/// Như python-docx (lxml `tostring(…, xml_declaration=True, standalone=True)`): nháy đơn — phần viết lại trùng từng byte bản Python.
const KHAI_BAO: &str = "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n";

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
            "<a>\u{1}</a>",
            "<a>&#1;</a>",
            "<a b=\"&#xb;\"/>",
            "<a b=\"<\"/>",
            "<a:b:c xmlns:a=\"u\"/>",
            "<1a/>",
            "<a b&=\"\"/>",
            "<a/>x",
            "<?xml version=\"1.0\" encoding=\"latin1\"?><a/>",
        ] {
            assert!(matches!(doc(s.as_bytes()), Err(Loi::KhongChac(_))), "{s}");
        }
        let khai = |s: &str| kiem_khai(&doc(s.as_bytes()).unwrap(), &mut vec![]).is_ok();
        assert!(khai(
            "<b:a xmlns:b=\"u\"><c xml:space=\"preserve\"><b:d-1._ b:e=\"\"/></c><b:f/></b:a>"
        ));
        for s in ["<a:b/>", "<a b:c=\"\"/>", "<r><a xmlns:b=\"u\"/><b:c/></r>"] {
            assert!(!khai(s), "{s}");
        }
        assert!(doc(b"<a>\xff</a>").is_err());
    }

    #[test]
    fn kiem_cu_phap() {
        assert!(kiem(b"<?xml version=\"1.0\"?><a><b c=\"1\"/>x<!--y--></a>").is_ok());
        for s in [
            "",
            "x",
            "<a",
            "<a>",
            "<a></b>",
            "<a b/>",
            "<a b=\"1\" b=\"2\"/>",
            "<!DOCTYPE a><a/>",
            "<a>\u{1}</a>",
            "<a>&x;</a>",
            "<a b=\"<\"/>",
        ] {
            assert!(kiem(s.as_bytes()).is_err(), "{s}");
        }
    }

    #[test]
    fn qua_nhieu_tang_thi_khong_chac() {
        let sau = |n: usize| doc(format!("{}{}", "<a>".repeat(n), "</a>".repeat(n)).as_bytes());
        assert!(sau(SAU).is_ok());
        assert_eq!(sau(SAU + 1).err(), Some(Loi::KhongChac("XML quá nhiều tầng")));
        assert!(doc("<a>".repeat(1_000_000).as_bytes()).is_err());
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
