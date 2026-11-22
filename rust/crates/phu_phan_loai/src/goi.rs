//! Gói zip của file xlsx: đọc từng phần, ghi lại với vài phần thay / thêm / bỏ, phần còn lại chép nguyên (không nén lại).

use std::collections::{HashMap, HashSet};
use std::io::{Cursor, Read, Write};

use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

use crate::loi::{Kq, loi};

pub struct Goi<'a> {
    zip: ZipArchive<Cursor<&'a [u8]>>,
    thay: HashMap<String, String>,
    bo: HashSet<String>,
}

impl<'a> Goi<'a> {
    pub fn mo(b: &'a [u8]) -> Kq<Self> {
        Ok(Goi {
            zip: ZipArchive::new(Cursor::new(b))?,
            thay: HashMap::new(),
            bo: HashSet::new(),
        })
    }

    pub fn co(&self, ten: &str) -> bool {
        self.zip.index_for_name(ten).is_some()
    }

    pub fn doc(&mut self, ten: &str) -> Kq<String> {
        let mut f = self.zip.by_name(ten)?;
        let mut b = Vec::with_capacity(usize::try_from(f.size()).unwrap_or(0).min(1 << 28));
        f.read_to_end(&mut b)?;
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

    pub fn thay(&mut self, ten: &str, x: String) {
        self.thay.insert(ten.to_string(), x);
    }

    pub fn bo(&mut self, ten: &str) {
        self.bo.insert(ten.to_string());
    }

    /// Tên phần chưa có: xl/worksheets/sheet<n>.xml.
    pub fn ten_sheet_moi(&self) -> String {
        (1..)
            .map(|n| format!("xl/worksheets/sheet{n}.xml"))
            .find(|t| !self.co(t))
            .unwrap_or_default()
    }

    /// Byte xlsx mới.
    pub fn xong(mut self, ban_dau: usize) -> Kq<Vec<u8>> {
        let mut w = ZipWriter::new(Cursor::new(Vec::with_capacity(ban_dau + ban_dau / 8)));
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
                    w.write_all(x.as_bytes())?;
                }
            }
        }
        for (ten, x) in self.thay {
            w.start_file(ten, tuy)?;
            w.write_all(x.as_bytes())?;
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn duong_quan_he() {
        assert_eq!(duong("xl", "worksheets/sheet1.xml"), "xl/worksheets/sheet1.xml");
        assert_eq!(duong("xl", "/xl/styles.xml"), "xl/styles.xml");
        assert_eq!(duong("xl", "../a/./b.xml"), "a/b.xml");
        assert_eq!(duong("", "xl/workbook.xml"), "xl/workbook.xml");
    }
}
