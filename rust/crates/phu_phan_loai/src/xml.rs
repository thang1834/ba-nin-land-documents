//! Đọc XML theo vị trí byte: biết phần tử nằm ở đâu trong chuỗi gốc để chép nguyên phần không sửa.

use std::borrow::Cow;
use std::ops::Range;

use quick_xml::Reader;
use quick_xml::events::{BytesRef, BytesStart, Event};

use crate::loi::{Kq, loi};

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

/// Giá trị thuộc tính theo tên không tiền tố (r:id, mc:…), bỏ khai báo xmlns.
pub fn thuoc_tinh_cuoi(e: &BytesStart<'_>, ten: &str) -> Kq<Option<String>> {
    for a in e.attributes().with_checks(false) {
        let a = a?;
        if a.key.local_name().as_ref() == ten && a.key.prefix().is_some_and(|p| p.as_ref() != "xmlns") {
            return Ok(Some(giai(&a.value)?.into_owned()));
        }
    }
    Ok(None)
}

/// Một phần tử nhỏ (ô, chuỗi chung) đọc thành cây; `chu` = chữ nằm thẳng trong phần tử.
#[derive(Default)]
pub struct Nut {
    pub ten: String,
    thuoc_tinh: Vec<(String, String)>,
    pub chu: String,
    pub con: Vec<Nut>,
}

impl Nut {
    fn tu(e: &BytesStart<'_>) -> Kq<Self> {
        let mut n = Nut {
            ten: e.name().as_ref().to_string(),
            ..Nut::default()
        };
        for a in e.attributes().with_checks(false) {
            let a = a?;
            n.thuoc_tinh.push((a.key.as_ref().to_string(), giai(&a.value)?.into_owned()));
        }
        Ok(n)
    }

    pub fn thuoc_tinh(&self, ten: &str) -> Option<&str> {
        self.thuoc_tinh.iter().find(|(k, _)| k == ten).map(|(_, v)| v.as_str())
    }

    pub fn con(&self, ten: &str) -> Option<&Nut> {
        self.con.iter().find(|c| c.ten == ten)
    }
}

/// Phần tử đầu tiên của `x`.
pub fn cay(x: &str) -> Kq<Nut> {
    let mut d = doc(x, 0);
    let mut chong: Vec<Nut> = Vec::new();
    loop {
        let xong = match d.tiep()?.1 {
            Event::Start(e) => {
                chong.push(Nut::tu(&e)?);
                continue;
            }
            Event::Empty(e) => Nut::tu(&e)?,
            Event::End(_) => match chong.pop() {
                Some(n) => n,
                None => return loi("XML: thẻ đóng thừa"),
            },
            Event::Eof => return loi("XML: phần tử cụt"),
            e => {
                if let Some(n) = chong.last_mut() {
                    match e {
                        Event::Text(t) => n.chu.push_str(&t.xml10_content()),
                        Event::CData(t) => n.chu.push_str(&t.xml10_content()),
                        Event::GeneralRef(r) => n.chu.push(tham_chieu(&r)?),
                        _ => {}
                    }
                }
                continue;
            }
        };
        match chong.last_mut() {
            Some(cha) => cha.con.push(xong),
            None => return Ok(xong),
        }
    }
}

/// Thay thế tham chiếu ký tự / thực thể của giá trị thuộc tính.
fn giai(v: &str) -> Kq<Cow<'_, str>> {
    match quick_xml::escape::unescape(v) {
        Ok(s) => Ok(s),
        Err(e) => loi(format!("thuộc tính XML: {e}")),
    }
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

/// Chữ → nội dung phần tử XML (`\r` thành tham chiếu: để thô thì bộ đọc đổi thành `\n`).
pub fn thoat(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 8);
    for c in s.chars() {
        match c {
            '&' => o.push_str("&amp;"),
            '<' => o.push_str("&lt;"),
            '>' => o.push_str("&gt;"),
            '\r' => o.push_str("&#13;"),
            c => o.push(c),
        }
    }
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
