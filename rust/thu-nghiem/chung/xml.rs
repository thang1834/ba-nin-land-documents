//! Cây XML nhỏ trên quick-xml: giữ nguyên tiền tố, thứ tự thuộc tính, khoảng trắng — thứ không đụng tới ra y như lúc vào.

use quick_xml::XmlVersion;
use quick_xml::events::{BytesStart, Event};
use quick_xml::reader::Reader;

pub type Kq<T> = Result<T, Box<dyn std::error::Error + Send + Sync>>;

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
            t.tt.push((k.to_string(), v.to_string()));
        }
        t
    }

    pub fn chu_trong(ten: &str, chu: &str) -> Self {
        let mut t = The::moi(ten);
        t.con.push(Nut::Chu(chu.to_string()));
        t
    }

    pub fn lay(&self, k: &str) -> Option<&str> {
        self.tt
            .iter()
            .find(|(a, _)| a == k)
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

    pub fn cac(&self) -> impl Iterator<Item = &The> {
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

    pub fn con_dau(&self, ten: &str) -> Option<&The> {
        self.cac().find(|t| t.ten == ten)
    }

    pub fn con_dau_mut(&mut self, ten: &str) -> Option<&mut The> {
        self.cac_mut().find(|t| t.ten == ten)
    }

    /// Chữ của riêng thẻ này (không vào thẻ con).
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
        self.con
            .retain(|n| !matches!(n, Nut::The(t) if t.ten == ten));
    }

    /// Duyệt mọi thẻ của cây (cả gốc).
    pub fn duyet<'a>(&'a self, f: &mut dyn FnMut(&'a The)) {
        f(self);
        for t in self.cac() {
            t.duyet(f);
        }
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

pub fn thoat(s: &str, thuoc_tinh: bool, ra: &mut String) {
    for c in s.chars() {
        match c {
            '&' => ra.push_str("&amp;"),
            '<' => ra.push_str("&lt;"),
            '>' => ra.push_str("&gt;"),
            '"' if thuoc_tinh => ra.push_str("&quot;"),
            '\n' if thuoc_tinh => ra.push_str("&#10;"),
            '\t' if thuoc_tinh => ra.push_str("&#9;"),
            '\r' => ra.push_str("&#13;"),
            // ký tự XML cấm (chữ OCR hay lẫn): bỏ, đừng để hỏng cả file
            '\u{0}'..='\u{8}'
            | '\u{b}'
            | '\u{c}'
            | '\u{e}'..='\u{1f}'
            | '\u{fffe}'
            | '\u{ffff}' => {}
            c => ra.push(c),
        }
    }
}

fn mo(e: &BytesStart) -> Kq<The> {
    let mut t = The::moi(e.name().as_ref());
    for a in e.attributes() {
        let a = a?;
        t.tt.push((
            a.key.as_ref().to_string(),
            a.normalized_value(XmlVersion::Implicit1_0)?.into_owned(),
        ));
    }
    Ok(t)
}

fn them_chu(cha: &mut The, s: &str) {
    if let Some(Nut::Chu(c)) = cha.con.last_mut() {
        c.push_str(s);
    } else {
        cha.con.push(Nut::Chu(s.to_string()));
    }
}

/// Đọc một file XML → thẻ gốc (bỏ dòng khai báo, ghi lại bằng `xuat`).
pub fn doc(s: &str) -> Kq<The> {
    let mut r = Reader::from_str(s.trim_start_matches('\u{feff}'));
    let mut chong: Vec<The> = vec![The::default()];
    loop {
        let ev = r.read_event()?;
        match ev {
            Event::Start(e) => chong.push(mo(&e)?),
            Event::Empty(e) => {
                let t = mo(&e)?;
                dinh(&mut chong)?.them(t);
            }
            Event::End(_) => {
                let t = chong.pop().ok_or("XML thừa thẻ đóng")?;
                dinh(&mut chong)?.them(t);
            }
            Event::Text(e) => {
                let s = e.xml10_content();
                let c = dinh(&mut chong)?;
                if !c.ten.is_empty() {
                    them_chu(c, &s);
                }
            }
            Event::CData(e) => them_chu(dinh(&mut chong)?, &e.xml10_content()),
            Event::GeneralRef(e) => {
                let chu = match e.resolve_char_ref()? {
                    Some(c) => c.to_string(),
                    None => {
                        let ten: &str = &e;
                        match ten {
                            "amp" => "&",
                            "lt" => "<",
                            "gt" => ">",
                            "quot" => "\"",
                            "apos" => "'",
                            k => return Err(format!("thực thể XML lạ: {k}").into()),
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
            Event::Decl(_) | Event::DocType(_) => {}
            Event::Eof => break,
        }
    }
    let goc = chong.pop().ok_or("XML rỗng")?;
    goc.con
        .into_iter()
        .find_map(|n| match n {
            Nut::The(t) => Some(t),
            _ => None,
        })
        .ok_or_else(|| "XML không có thẻ gốc".into())
}

fn dinh(chong: &mut [The]) -> Kq<&mut The> {
    chong.last_mut().ok_or_else(|| "XML hỏng".into())
}

pub const KHAI_BAO: &str = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n";

pub fn xuat(t: &The) -> String {
    let mut s = String::from(KHAI_BAO);
    t.ghi(&mut s);
    s
}
