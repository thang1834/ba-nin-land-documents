//! Gói OPC của file Word như python-docx đọc: chỉ các phần tới được từ quan hệ gốc; phần không sửa chép nguyên (không nén lại).

use std::collections::HashMap;
use std::io::{Cursor, Read, Write};
use std::sync::Arc;

use loi::{Kq, Loi};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

use crate::khong_chac;
use crate::xml::{self, Nut, The};

pub const R_ANH: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image";
pub const R_TAI_LIEU: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument";
pub const R_KIEU: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles";
const LOAI_NOI_DUNG: &str = "[Content_Types].xml";
const NS_LOAI: &str = "http://schemas.openxmlformats.org/package/2006/content-types";
const NS_QUAN_HE: &str = "http://schemas.openxmlformats.org/package/2006/relationships";
/// Giới hạn cho file độc (mẫu thật vài chục KB, dưới 30 phần): một phần giải nén ra, số phần, số bước đi theo quan hệ.
const PHAN_TOI_DA: u64 = 64 << 20;
const SO_PHAN: usize = 2000;
const SAU_QUAN_HE: usize = 100;
/// Phần (ngoài phần tài liệu chính) mà python-docx đọc thành cây XML lúc mở: hỏng thì nó báo lỗi ngay.
const DOC_CAY: [&str; 7] = [
    "application/vnd.openxmlformats-package.core-properties+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml",
];

/// Một quan hệ; `dich` là tên phần trong zip, hay nguyên văn khi trỏ ra ngoài.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct QuanHe {
    pub id: String,
    pub loai: String,
    pub dich: String,
    pub ngoai: bool,
}

#[derive(Clone)]
enum NoiDung {
    Cu(usize),
    Moi(Arc<[u8]>),
}

#[derive(Clone)]
pub struct Goi {
    zip: ZipArchive<Cursor<Arc<[u8]>>>,
    /// tên phần (kể cả .rels) theo thứ tự trong zip
    phan: Vec<(String, NoiDung)>,
    quan_he: HashMap<String, Vec<QuanHe>>,
    /// phần là đích của quan hệ ảnh, theo thứ tự gặp
    anh: Vec<String>,
    loai: The,
    loai_doi: bool,
}

fn zip_hong<E>(_: E) -> Loi {
    Loi::KhongChac("gói zip hỏng")
}

/// Thư mục của một phần ("word/document.xml" → "word").
fn thu_muc(phan: &str) -> &str {
    phan.rsplit_once('/').map_or("", |x| x.0)
}

fn duoi(phan: &str) -> &str {
    let ten = phan.rsplit('/').next().unwrap_or(phan);
    // như posixpath.splitext: dấu chấm ở đầu tên không tính
    ten.trim_start_matches('.').rsplit_once('.').map_or("", |x| x.1)
}

/// File quan hệ của một phần ("" là gốc gói).
fn ten_rels(phan: &str) -> String {
    let (tm, ten) = phan.rsplit_once('/').unwrap_or(("", phan));
    if tm.is_empty() {
        format!("_rels/{ten}.rels")
    } else {
        format!("{tm}/_rels/{ten}.rels")
    }
}

/// Đích quan hệ (tương đối với thư mục `goc`, hay tuyệt đối "/word/…") → tên phần trong zip.
fn dich_rel(goc: &str, dich: &str) -> String {
    let day = if dich.starts_with('/') {
        dich.to_string()
    } else {
        format!("{goc}/{dich}")
    };
    let mut ds: Vec<&str> = Vec::new();
    for x in day.split('/') {
        match x {
            ".." => {
                ds.pop();
            }
            "." | "" => {}
            x => ds.push(x),
        }
    }
    ds.join("/")
}

/// `posixpath.relpath(phan, thư mục)`.
fn tuong_doi(phan: &str, goc: &str) -> String {
    let a: Vec<&str> = goc.split('/').filter(|x| !x.is_empty()).collect();
    let b: Vec<&str> = phan.split('/').collect();
    let chung = a.iter().zip(&b).take_while(|(x, y)| x == y).count();
    let mut ds = vec![".."; a.len() - chung];
    ds.extend(b.iter().skip(chung));
    ds.join("/")
}

impl Goi {
    pub fn doc(b: &[u8]) -> Kq<Goi> {
        let mut zip = ZipArchive::new(Cursor::new(Arc::from(b))).map_err(zip_hong)?;
        if zip.len() > SO_PHAN {
            return khong_chac("gói quá nhiều phần");
        }
        let mut phan: Vec<(String, NoiDung)> = Vec::new();
        for i in 0..zip.len() {
            let ten = zip.by_index_raw(i).map_err(zip_hong)?.name().map_err(zip_hong)?.into_owned();
            if phan.iter().any(|(t, _)| *t == ten) {
                return khong_chac("gói có hai phần trùng tên");
            }
            phan.push((ten, NoiDung::Cu(i)));
        }
        let mut g = Goi {
            zip,
            phan,
            quan_he: HashMap::new(),
            anh: Vec::new(),
            loai: The::default(),
            loai_doi: false,
        };
        g.loai = g.xml(LOAI_NOI_DUNG)?;
        if g.loai.ten != "Types" || g.loai.lay("xmlns") != Some(NS_LOAI) {
            return khong_chac("[Content_Types].xml lạ");
        }
        // đi theo quan hệ như python-docx: phần không tới được thì bỏ
        let mut toi = vec![LOAI_NOI_DUNG.to_string()];
        g.di("", &mut toi, 0)?;
        g.phan.retain(|(t, _)| toi.contains(t));
        // như python-docx: phần nào cũng đọc (CRC), phần XML nó dùng thì phải đọc được
        for (ten, _) in &g.phan {
            if ten != LOAI_NOI_DUNG && !ten.ends_with(".rels") && DOC_CAY.contains(&g.loai_cua(ten)?) {
                xml::kiem(&g.lay(ten)?)?;
            } else {
                g.lay(ten)?;
            }
        }
        Ok(g)
    }

    fn di(&mut self, nguon: &str, toi: &mut Vec<String>, sau: usize) -> Kq<()> {
        if sau > SAU_QUAN_HE {
            return khong_chac("quan hệ quá nhiều bước");
        }
        let rels = ten_rels(nguon);
        let ds = if self.co(&rels) {
            self.doc_quan_he(&rels, nguon)?
        } else {
            Vec::new()
        };
        if !ds.is_empty() {
            toi.push(rels);
        }
        self.quan_he.insert(nguon.to_string(), ds.clone());
        for q in ds.into_iter().filter(|q| !q.ngoai) {
            if q.loai == R_ANH && !self.anh.contains(&q.dich) {
                self.anh.push(q.dich.clone());
            }
            if toi.contains(&q.dich) {
                continue;
            }
            if !self.co(&q.dich) {
                return khong_chac("quan hệ trỏ tới phần không có");
            }
            self.loai_cua(&q.dich)?;
            toi.push(q.dich.clone());
            self.di(&q.dich, toi, sau + 1)?;
        }
        Ok(())
    }

    fn doc_quan_he(&self, rels: &str, nguon: &str) -> Kq<Vec<QuanHe>> {
        let t = self.xml(rels)?;
        if t.ten != "Relationships" || t.lay("xmlns") != Some(NS_QUAN_HE) || t.con.len() > SO_PHAN {
            return khong_chac("file quan hệ lạ");
        }
        let mut ds: Vec<QuanHe> = Vec::new();
        for r in t.cac() {
            let (Some(id), Some(loai), Some(dich)) = (r.lay("Id"), r.lay("Type"), r.lay("Target")) else {
                return khong_chac("quan hệ thiếu thuộc tính");
            };
            if r.ten != "Relationship" || ds.iter().any(|q| q.id == id) {
                return khong_chac("file quan hệ lạ");
            }
            let ngoai = r.lay("TargetMode") == Some("External");
            ds.push(QuanHe {
                id: id.to_string(),
                loai: loai.to_string(),
                dich: if ngoai { dich.to_string() } else { dich_rel(thu_muc(nguon), dich) },
                ngoai,
            });
        }
        Ok(ds)
    }

    fn co(&self, ten: &str) -> bool {
        self.phan.iter().any(|(t, _)| t == ten)
    }

    pub fn lay(&self, ten: &str) -> Kq<Arc<[u8]>> {
        match self.phan.iter().find(|(t, _)| t == ten) {
            Some((_, NoiDung::Moi(b))) => Ok(Arc::clone(b)),
            Some((_, NoiDung::Cu(i))) => {
                let mut z = self.zip.clone();
                let f = z.by_index(*i).map_err(zip_hong)?;
                let mut v = Vec::new();
                f.take(PHAN_TOI_DA + 1).read_to_end(&mut v).map_err(zip_hong)?;
                if v.len() as u64 > PHAN_TOI_DA {
                    return khong_chac("phần của gói quá lớn");
                }
                Ok(v.into())
            }
            None => khong_chac("gói thiếu phần"),
        }
    }

    pub fn dat(&mut self, ten: &str, v: Vec<u8>) {
        let nd = NoiDung::Moi(v.into());
        match self.phan.iter_mut().find(|(t, _)| t == ten) {
            Some(p) => p.1 = nd,
            None => self.phan.push((ten.to_string(), nd)),
        }
    }

    pub fn xml(&self, ten: &str) -> Kq<The> {
        let t = xml::doc(&self.lay(ten)?)?;
        xml::kiem_khai(&t, &mut Vec::new())?;
        Ok(t)
    }

    pub fn dat_xml(&mut self, ten: &str, t: &The) {
        self.dat(ten, xml::xuat(t));
    }

    /// Các quan hệ của một phần ("" là gốc gói).
    pub fn quan_he(&self, nguon: &str) -> &[QuanHe] {
        self.quan_he.get(nguon).map_or(&[], Vec::as_slice)
    }

    /// Đích của quan hệ duy nhất thuộc loại `loai`.
    pub fn phan_theo_loai(&self, nguon: &str, loai: &str) -> Kq<String> {
        let mut ds = self.quan_he(nguon).iter().filter(|q| q.loai == loai);
        match (ds.next(), ds.next()) {
            (Some(q), None) if !q.ngoai => Ok(q.dich.clone()),
            _ => khong_chac("gói không có đúng một phần loại cần tìm"),
        }
    }

    /// Phần `phan` là đích của một quan hệ ảnh.
    pub fn la_anh(&self, phan: &str) -> bool {
        self.anh.iter().any(|a| a == phan)
    }

    /// Loại nội dung của một phần.
    pub fn loai_cua(&self, phan: &str) -> Kq<&str> {
        let ten = format!("/{phan}");
        let cung = |t: &&The, k: &str, v: &str| t.lay(k).is_some_and(|x| x.eq_ignore_ascii_case(v));
        let rieng = self.loai.cac_ten("Override").rev().find(|t| cung(t, "PartName", &ten));
        let chung = || self.loai.cac_ten("Default").rev().find(|t| cung(t, "Extension", duoi(phan)));
        rieng
            .or_else(chung)
            .and_then(|t| t.lay("ContentType"))
            .ok_or(Loi::KhongChac("phần không khai loại nội dung"))
    }

    fn khai_loai(&mut self, phan: &str, loai: &str) {
        match self.loai_cua(phan) {
            Ok(l) if l == loai => return,
            Ok(_) => {
                let t = The::voi("Override", &[("PartName", &format!("/{phan}")), ("ContentType", loai)]);
                self.loai.them(t);
            }
            Err(_) => {
                let t = The::voi("Default", &[("Extension", duoi(phan)), ("ContentType", loai)]);
                self.loai.con.insert(0, Nut::The(t));
            }
        }
        self.loai_doi = true;
    }

    /// Quan hệ nội bộ `loai` từ `nguon` tới `dich` (có rồi thì dùng lại) → rId.
    pub fn them_quan_he(&mut self, nguon: &str, loai: &str, dich: &str) -> String {
        let ds = self.quan_he.entry(nguon.to_string()).or_default();
        if let Some(q) = ds.iter().find(|q| !q.ngoai && q.loai == loai && q.dich == dich) {
            return q.id.clone();
        }
        let id = (1..)
            .map(|n| format!("rId{n}"))
            .find(|id| ds.iter().all(|q| q.id != *id))
            .unwrap_or_default();
        ds.push(QuanHe {
            id: id.clone(),
            loai: loai.to_string(),
            dich: dich.to_string(),
            ngoai: false,
        });
        let mut t = The::voi("Relationships", &[("xmlns", NS_QUAN_HE)]);
        for q in ds.iter() {
            let dich = if q.ngoai {
                q.dich.clone()
            } else {
                tuong_doi(&q.dich, thu_muc(nguon))
            };
            let mut r = The::voi("Relationship", &[("Id", &q.id), ("Type", &q.loai), ("Target", &dich)]);
            if q.ngoai {
                r.dat("TargetMode", "External");
            }
            t.them(r);
        }
        self.dat_xml(&ten_rels(nguon), &t);
        id
    }

    /// Phần ảnh mang nội dung `b` — có sẵn trong gói thì dùng lại, không thì thêm word/media/image<n>.<đuôi> như python-docx.
    pub fn them_anh(&mut self, b: &[u8], duoi: &str, loai: &str) -> Kq<String> {
        for a in &self.anh {
            if *self.lay(a)? == *b {
                return Ok(a.clone());
            }
        }
        let so: Vec<Option<usize>> = self.anh.iter().map(|a| so_thu_tu(a)).collect();
        let n = (1..=so.len()).find(|n| !so.contains(&Some(*n))).unwrap_or(so.len() + 1);
        let ten = format!("word/media/image{n}.{duoi}");
        if self.co(&ten) {
            return khong_chac("tên ảnh mới trùng phần có sẵn");
        }
        self.dat(&ten, b.to_vec());
        self.anh.push(ten.clone());
        self.khai_loai(&ten, loai);
        Ok(ten)
    }

    pub fn ghi(&self) -> Kq<Vec<u8>> {
        let mut zip = self.zip.clone();
        let mut w = ZipWriter::new(Cursor::new(Vec::new()));
        let loai = self.loai_doi.then(|| xml::xuat(&self.loai));
        for (ten, nd) in &self.phan {
            let moi: &[u8] = match (nd, &loai) {
                (_, Some(b)) if ten == LOAI_NOI_DUNG => b,
                (NoiDung::Moi(b), _) => b,
                (NoiDung::Cu(i), _) => {
                    w.raw_copy_file(zip.by_index_raw(*i).map_err(zip_hong)?).map_err(zip_hong)?;
                    continue;
                }
            };
            // ảnh đã nén sẵn: nén nữa chỉ tốn giờ
            let nen = if self.la_anh(ten) {
                CompressionMethod::Stored
            } else {
                CompressionMethod::Deflated
            };
            let tuy = SimpleFileOptions::default().compression_method(nen);
            w.start_file(ten.as_str(), tuy).map_err(zip_hong)?;
            w.write_all(moi).map_err(zip_hong)?;
        }
        Ok(w.finish().map_err(zip_hong)?.into_inner())
    }
}

/// `PackURI.idx`: số sau phần chữ đầu tên file ("image12.png" → 12).
fn so_thu_tu(phan: &str) -> Option<usize> {
    let ten = phan.rsplit('/').next()?;
    let sau = ten.trim_start_matches(|c: char| c.is_ascii_alphabetic());
    if sau.len() == ten.len() || sau.starts_with('0') {
        return None;
    }
    sau.split(|c: char| !c.is_ascii_digit()).next()?.parse().ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn duong_dan() {
        assert_eq!(dich_rel("word", "media/a.png"), "word/media/a.png");
        assert_eq!(dich_rel("word", "../customXml/item1.xml"), "customXml/item1.xml");
        assert_eq!(dich_rel("word", "/docProps/app.xml"), "docProps/app.xml");
        assert_eq!(dich_rel("", "word/document.xml"), "word/document.xml");
        assert_eq!(tuong_doi("customXml/item1.xml", "word"), "../customXml/item1.xml");
        assert_eq!(tuong_doi("word/media/a.png", "word"), "media/a.png");
        assert_eq!(tuong_doi("word/document.xml", ""), "word/document.xml");
        assert_eq!(ten_rels(""), "_rels/.rels");
        assert_eq!(ten_rels("word/document.xml"), "word/_rels/document.xml.rels");
        assert_eq!((duoi("word/a.b/c.xml"), duoi("a/.rels"), duoi("a")), ("xml", "", ""));
    }

    #[test]
    fn so_anh() {
        assert_eq!(so_thu_tu("word/media/image12.png"), Some(12));
        assert_eq!(so_thu_tu("word/media/image.png"), None);
        assert_eq!(so_thu_tu("word/media/image01.png"), None);
        assert_eq!(so_thu_tu("word/media/12.png"), None);
    }
}
