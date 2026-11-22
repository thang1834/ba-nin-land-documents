//! Gói OPC (xlsx / docx): danh sách phần theo đúng thứ tự trong zip; phần không đụng tới giữ nguyên từng byte.

use super::xml::{self, Kq, The};
use std::io::{Cursor, Read, Write};

#[derive(Clone)]
pub struct Goi {
    pub phan: Vec<(String, Vec<u8>)>,
}

impl Goi {
    pub fn doc(b: &[u8]) -> Kq<Goi> {
        let mut z = zip::ZipArchive::new(Cursor::new(b))?;
        let mut phan = Vec::new();
        for i in 0..z.len() {
            let mut f = z.by_index(i)?;
            if f.is_dir() {
                continue;
            }
            let mut v = Vec::new();
            f.read_to_end(&mut v)?;
            phan.push((f.name()?.to_string(), v));
        }
        Ok(Goi { phan })
    }

    pub fn ghi(&self) -> Kq<Vec<u8>> {
        let mut z = zip::ZipWriter::new(Cursor::new(Vec::new()));
        let o = zip::write::SimpleFileOptions::default()
            .compression_method(zip::CompressionMethod::Deflated);
        for (ten, v) in &self.phan {
            z.start_file(ten.as_str(), o)?;
            z.write_all(v)?;
        }
        Ok(z.finish()?.into_inner())
    }

    pub fn co(&self, ten: &str) -> bool {
        self.phan.iter().any(|(t, _)| t == ten)
    }

    pub fn lay(&self, ten: &str) -> Kq<&[u8]> {
        self.phan
            .iter()
            .find(|(t, _)| t == ten)
            .map(|(_, v)| v.as_slice())
            .ok_or_else(|| format!("gói thiếu phần {ten}").into())
    }

    pub fn dat(&mut self, ten: &str, v: Vec<u8>) {
        match self.phan.iter_mut().find(|(t, _)| t == ten) {
            Some(p) => p.1 = v,
            None => self.phan.push((ten.to_string(), v)),
        }
    }

    pub fn bo(&mut self, ten: &str) {
        self.phan.retain(|(t, _)| t != ten);
    }

    pub fn xml(&self, ten: &str) -> Kq<The> {
        xml::doc(std::str::from_utf8(self.lay(ten)?)?)
    }

    pub fn dat_xml(&mut self, ten: &str, t: &The) {
        self.dat(ten, xml::xuat(t).into_bytes());
    }

    /// Khai loại nội dung cho một phần (Override), bỏ qua khi đã có.
    pub fn khai_phan(&mut self, phan: &str, loai: &str) -> Kq<()> {
        let mut ct = self.xml("[Content_Types].xml")?;
        let ten = format!("/{phan}");
        if !ct.cac().any(|t| t.lay("PartName") == Some(ten.as_str())) {
            ct.them(The::voi(
                "Override",
                &[("PartName", ten.as_str()), ("ContentType", loai)],
            ));
            self.dat_xml("[Content_Types].xml", &ct);
        }
        Ok(())
    }

    /// Khai loại nội dung cho một phần mở rộng tệp (Default), bỏ qua khi đã có.
    pub fn khai_duoi(&mut self, duoi: &str, loai: &str) -> Kq<()> {
        let mut ct = self.xml("[Content_Types].xml")?;
        if !ct.cac().any(|t| {
            t.ten == "Default"
                && t.lay("Extension")
                    .is_some_and(|x| x.eq_ignore_ascii_case(duoi))
        }) {
            let t = The::voi("Default", &[("Extension", duoi), ("ContentType", loai)]);
            ct.con.insert(0, xml::Nut::The(t));
            self.dat_xml("[Content_Types].xml", &ct);
        }
        Ok(())
    }

    /// Thêm quan hệ vào file .rels (tạo mới khi chưa có) → rId.
    pub fn them_rel(&mut self, rels: &str, loai: &str, dich: &str) -> Kq<String> {
        let mut r = if self.co(rels) {
            self.xml(rels)?
        } else {
            The::voi(
                "Relationships",
                &[(
                    "xmlns",
                    "http://schemas.openxmlformats.org/package/2006/relationships",
                )],
            )
        };
        let mut n = 1;
        while r
            .cac()
            .any(|t| t.lay("Id") == Some(format!("rId{n}").as_str()))
        {
            n += 1;
        }
        let id = format!("rId{n}");
        r.them(The::voi(
            "Relationship",
            &[("Id", id.as_str()), ("Type", loai), ("Target", dich)],
        ));
        self.dat_xml(rels, &r);
        Ok(id)
    }
}

/// Đích của quan hệ (tương đối với thư mục `goc`, hay tuyệt đối "/xl/…") → tên phần trong zip.
pub fn dich_rel(goc: &str, dich: &str) -> String {
    if let Some(d) = dich.strip_prefix('/') {
        return d.to_string();
    }
    let mut p: Vec<&str> = goc.split('/').filter(|x| !x.is_empty()).collect();
    for x in dich.split('/') {
        match x {
            ".." => {
                p.pop();
            }
            "." | "" => {}
            x => p.push(x),
        }
    }
    p.join("/")
}
