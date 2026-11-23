//! Gói zip của file xlsx: đọc từng phần, ghi lại với vài phần thay / thêm / bỏ, phần còn lại chép nguyên (không nén lại).

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::io::{Cursor, Read, Write};

use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

use crate::loi::{Kq, loi};

/// Cỡ tối đa một phần sau khi giải nén (danh sách phân loại Cẩm Lý ~50.000 dòng: sheet vài chục MB). Lớn hơn thì nhường bản Python.
pub const PHAN_TOI_DA: u64 = 256 << 20;

/// Gói zip rỗng (chỉ có phần cuối thư mục zip).
const RONG: &[u8] = b"PK\x05\x06\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0";

pub struct Goi<'a> {
    zip: ZipArchive<Cursor<Cow<'a, [u8]>>>,
    dai: usize,
    thay: HashMap<String, Vec<u8>>,
    moi: Vec<String>, // phần thêm, theo thứ tự thêm
    bo: HashSet<String>,
}

impl<'a> Goi<'a> {
    pub fn mo(b: impl Into<Cow<'a, [u8]>>) -> Kq<Self> {
        let b = b.into();
        Ok(Goi {
            dai: b.len(),
            zip: ZipArchive::new(Cursor::new(b))?,
            thay: HashMap::new(),
            moi: Vec::new(),
            bo: HashSet::new(),
        })
    }

    pub fn trong() -> Kq<Goi<'static>> {
        Goi::mo(RONG)
    }

    pub fn co(&self, ten: &str) -> bool {
        self.thay.contains_key(ten) || (self.zip.index_for_name(ten).is_some() && !self.bo.contains(ten))
    }

    pub fn doc_byte(&mut self, ten: &str) -> Kq<Vec<u8>> {
        if let Some(b) = self.thay.get(ten) {
            return Ok(b.clone());
        }
        if self.bo.contains(ten) {
            return loi(format!("gói xlsx thiếu {ten}"));
        }
        let f = self.zip.by_name(ten)?;
        let mut b = Vec::with_capacity(usize::try_from(f.size().min(PHAN_TOI_DA + 1)).unwrap_or(0));
        // zip bom: phần giải nén lớn bất thường thì nhường, không để hết bộ nhớ (cả tiến trình Python chết theo)
        f.take(PHAN_TOI_DA + 1).read_to_end(&mut b)?;
        if b.len() as u64 > PHAN_TOI_DA {
            return loi(format!("{ten}: phần giải nén quá lớn"));
        }
        Ok(b)
    }

    pub fn doc(&mut self, ten: &str) -> Kq<String> {
        let mut b = self.doc_byte(ten)?;
        if b.starts_with(&[0xEF, 0xBB, 0xBF]) {
            b.drain(..3);
        }
        let s = String::from_utf8(b)?;
        // khai báo mã khác UTF-8 mà byte vẫn là UTF-8 hợp lệ (vd. chỉ ASCII + tham chiếu ký tự) vẫn có thể đọc sai: để bản Python làm
        let dau = s.trim_start().split("?>").next().unwrap_or("").to_ascii_lowercase();
        if dau.starts_with("<?xml") && dau.contains("encoding") && !dau.contains("utf-8") {
            return loi(format!("{ten}: XML không phải UTF-8"));
        }
        Ok(s)
    }

    pub fn thay(&mut self, ten: &str, x: impl Into<Vec<u8>>) {
        if self.zip.index_for_name(ten).is_none() && !self.moi.iter().any(|t| t == ten) {
            self.moi.push(ten.to_string());
        }
        self.bo.remove(ten);
        self.thay.insert(ten.to_string(), x.into());
    }

    pub fn bo(&mut self, ten: &str) {
        self.thay.remove(ten);
        self.moi.retain(|t| t != ten);
        self.bo.insert(ten.to_string());
    }

    /// Tên phần chưa có: `<dau><n><duoi>`.
    pub fn ten_moi(&self, dau: &str, duoi: &str) -> String {
        (1..)
            .map(|n| format!("{dau}{n}{duoi}"))
            .find(|t| !self.co(t) && self.zip.index_for_name(t).is_none())
            .unwrap_or_default()
    }

    /// Byte xlsx mới.
    pub fn xong(mut self) -> Kq<Vec<u8>> {
        let mut w = ZipWriter::new(Cursor::new(Vec::with_capacity(self.dai + self.dai / 8)));
        let tuy = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);
        for i in 0..self.zip.len() {
            let f = self.zip.by_index_raw(i)?;
            let ten = f.name()?.into_owned();
            if self.bo.contains(&ten) {
                continue;
            }
            match self.thay.remove(&ten) {
                None => w.raw_copy_file(f)?,
                Some(x) => {
                    drop(f);
                    w.start_file(ten, tuy)?;
                    w.write_all(&x)?;
                }
            }
        }
        for ten in self.moi {
            if let Some(x) = self.thay.remove(&ten) {
                w.start_file(ten, tuy)?;
                w.write_all(&x)?;
            }
        }
        Ok(w.finish()?.into_inner())
    }
}

/// Đường dẫn phần trong gói từ Target của quan hệ (tuyệt đối "/xl/…" hay tương đối so với thư mục `goc`).
pub fn duong(goc: &str, target: &str) -> String {
    let day = match target.strip_prefix('/') {
        Some(t) => t.to_string(),
        None => format!("{goc}/{target}"),
    };
    let mut ds: Vec<&str> = Vec::new();
    for p in day.split('/') {
        match p {
            "" | "." => {}
            ".." => {
                ds.pop();
            }
            p => ds.push(p),
        }
    }
    ds.join("/")
}

/// (thư mục của phần, tên file quan hệ của phần).
pub fn rels_cua(phan: &str) -> (String, String) {
    let (goc, ten) = phan.rsplit_once('/').unwrap_or(("", phan));
    let dau = if goc.is_empty() { String::new() } else { format!("{goc}/") };
    (goc.to_string(), format!("{dau}_rels/{ten}.rels"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn duong_quan_he() {
        assert_eq!(duong("xl", "worksheets/sheet1.xml"), "xl/worksheets/sheet1.xml");
        assert_eq!(duong("xl", "/xl/styles.xml"), "xl/styles.xml");
        assert_eq!(duong("xl", "../a/./b.xml"), "a/b.xml");
        assert_eq!(duong("", "xl/workbook.xml"), "xl/workbook.xml");
        assert_eq!(
            rels_cua("xl/workbook.xml"),
            ("xl".to_string(), "xl/_rels/workbook.xml.rels".to_string())
        );
    }

    #[test]
    fn thay_them_bo() {
        let mut g = Goi::trong().unwrap();
        g.thay("b.xml", "1");
        g.thay("a.xml", "2");
        let b = g.xong().unwrap();
        let mut g = Goi::mo(&b).unwrap();
        assert_eq!(g.doc("b.xml").unwrap(), "1");
        g.bo("b.xml");
        g.thay("a.xml", "3");
        assert!(!g.co("b.xml") && g.doc("b.xml").is_err());
        assert_eq!(g.ten_moi("a", ".xml"), "a1.xml");
        let b = g.xong().unwrap();
        let mut g = Goi::mo(&b).unwrap();
        assert!(!g.co("b.xml"));
        assert_eq!(g.doc("a.xml").unwrap(), "3");
    }
}
