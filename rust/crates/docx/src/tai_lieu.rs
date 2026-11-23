//! File Word mở ra sửa: cây của phần tài liệu chính + gói.

use loi::{Kq, Loi, py};

use crate::goi::{Goi, R_ANH, R_KIEU, R_TAI_LIEU};
use crate::xml::{Nut, The};
use crate::{anh, chu, khong_chac};

const LOAI_WORD: &str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml";
const W: &str = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
const A: &str = "http://schemas.openxmlformats.org/drawingml/2006/main";
const PIC: &str = "http://schemas.openxmlformats.org/drawingml/2006/picture";
const WP: &str = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing";
const R: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
/// Tên thẻ ở đây so theo tiền tố: mọi nơi phải khai đúng tiền tố quen thuộc cho các không gian tên này.
const TIEN_TO: [(&str, &str); 5] = [("w", W), ("a", A), ("pic", PIC), ("wp", WP), ("r", R)];

#[derive(Clone)]
pub struct TaiLieu {
    pub goi: Goi,
    /// w:document
    pub goc: The,
    phan: String,
}

impl TaiLieu {
    pub fn doc(b: &[u8]) -> Kq<TaiLieu> {
        let goi = Goi::doc(b)?;
        let phan = goi.phan_theo_loai("", R_TAI_LIEU)?;
        if goi.loai_cua(&phan)? != LOAI_WORD {
            return khong_chac("không phải file Word");
        }
        let goc = goi.xml(&phan)?;
        kiem_tien_to(&goc)?;
        if goc.ten != "w:document" || goc.lay("xmlns:w") != Some(W) {
            return khong_chac("gốc tài liệu lạ");
        }
        let mut la = false;
        // khoảng trắng đứng cạnh chú thích / chỉ thị trong w:t: python-docx (lxml remove_blank_text) bỏ lúc đọc
        let trang = |n: &Nut| matches!(n, Nut::Chu(s) if s.trim_matches([' ', '\t', '\n', '\r']).is_empty());
        goc.duyet(&mut |t| la |= t.ten == "w:t" && t.con.len() > 1 && t.con.iter().any(trang));
        if la {
            return khong_chac("khoảng trắng cạnh chú thích trong w:t");
        }
        Ok(TaiLieu { goi, goc, phan })
    }

    pub fn than(&self) -> Kq<&The> {
        self.goc.con_dau("w:body").ok_or(Loi::KhongChac("thiếu w:body"))
    }

    pub fn than_mut(&mut self) -> Kq<&mut The> {
        self.goc.con_dau_mut("w:body").ok_or(Loi::KhongChac("thiếu w:body"))
    }

    /// Thêm đoạn / bảng vào cuối thân (trước sectPr).
    pub fn them(&mut self, t: The) -> Kq<()> {
        self.than_mut()?.chen_truoc(t, &["w:sectPr"]);
        Ok(())
    }

    pub fn ghi(&self) -> Kq<Vec<u8>> {
        let mut goi = self.goi.clone();
        goi.dat_xml(&self.phan, &self.goc);
        goi.ghi()
    }

    /// Các phần được trỏ tới từ phần tài liệu chính: (loại nội dung, nội dung) theo rId; không có → None.
    pub fn phan_theo_id(&self, id: &str) -> Kq<Option<(String, std::sync::Arc<[u8]>)>> {
        let Some(q) = self.goi.quan_he(&self.phan).iter().find(|q| q.id == id && !q.ngoai) else {
            return Ok(None);
        };
        if !self.goi.la_anh(&q.dich) {
            return khong_chac("ảnh trỏ tới phần không phải ảnh");
        }
        Ok(Some((self.goi.loai_cua(&q.dich)?.to_string(), self.goi.lay(&q.dich)?)))
    }

    pub fn ten_phan_kieu(&self) -> Kq<String> {
        self.goi.phan_theo_loai(&self.phan, R_KIEU)
    }

    /// `table.style = ten`: mã kiểu bảng theo tên; None khi đó là kiểu bảng mặc định. Không có kiểu tên đó → KhongChac.
    pub fn ma_kieu_bang(&self, ten: &str) -> Kq<Option<String>> {
        let s = self.goi.xml(&self.ten_phan_kieu()?)?;
        kiem_tien_to(&s)?;
        let ten_kieu = |t: &&The| t.cac_ten("w:name").any(|n| n.lay("w:val") == Some(ten));
        let k = s
            .cac_ten("w:style")
            .find(ten_kieu)
            .filter(|t| t.lay("w:type") == Some("table"))
            .ok_or(Loi::KhongChac("mẫu không có kiểu bảng cần dùng"))?;
        let mac_dinh = s
            .cac_ten("w:style")
            .rev()
            .find(|t| t.lay("w:type") == Some("table") && bat(t.lay("w:default")));
        if mac_dinh.is_some_and(|m| std::ptr::eq(m, k)) {
            return Ok(None);
        }
        k.lay("w:styleId")
            .map(|x| Some(x.to_string()))
            .ok_or(Loi::KhongChac("kiểu bảng không có mã"))
    }

    /// Các section theo thứ tự trong file.
    fn cac_section(&self) -> Kq<Vec<&The>> {
        let mut ds = Vec::new();
        for t in self.than()?.cac() {
            match t.ten.as_str() {
                "w:p" => ds.extend(t.con_dau("w:pPr").and_then(|p| p.con_dau("w:sectPr"))),
                "w:sectPr" => ds.push(t),
                _ => {}
            }
        }
        Ok(ds)
    }

    /// `sections[0]`
    pub fn section_dau(&self) -> Kq<&The> {
        self.cac_section()?
            .first()
            .copied()
            .ok_or(Loi::KhongChac("tài liệu không có section"))
    }

    /// Bề rộng vùng chữ (EMU) của section cuối.
    pub fn rong_chu(&self) -> Kq<i64> {
        let ds = self.cac_section()?;
        let s = ds.last().ok_or(Loi::KhongChac("tài liệu không có section"))?;
        // 0: python-docx coi như thiếu (`or Inches(1)`)
        let so = |the: &str, k: &str| {
            let x = do_dai(s, the, k)?.filter(|x| *x != 0);
            x.ok_or(Loi::KhongChac("section thiếu khổ giấy / lề"))
        };
        let rong = so("w:pgSz", "w:w")? - so("w:pgMar", "w:left")? - so("w:pgMar", "w:right")?;
        if rong <= 0 {
            return khong_chac("vùng chữ rộng 0");
        }
        Ok(rong)
    }

    /// Run chứa một ảnh (`add_picture`): rộng hay cao (EMU) cho trước. Ảnh trùng nội dung dùng chung phần.
    pub fn run_anh(&mut self, b: &[u8], rong: Option<i64>, cao: Option<i64>) -> Kq<The> {
        let a = anh::doc(b)?;
        let dich = self.goi.them_anh(b, a.duoi, a.loai)?;
        let rid = self.goi.them_quan_he(&self.phan, R_ANH, &dich);
        let (cx, cy) = a.co_gian(rong, cao);
        let (mut id, mut la) = (0u64, false);
        self.goc.duyet(&mut |t| {
            if let Some(v) = t.lay("id").filter(|v| py::isdigit(v)) {
                match py::so_nguyen(v).and_then(|n| u64::try_from(n).ok()) {
                    Some(n) => id = id.max(n),
                    None => la = true,
                }
            }
        });
        if la || id >= u64::from(u32::MAX) {
            return khong_chac("số id trong tài liệu quá lớn");
        }
        let hinh = the_anh(id + 1, &rid, &format!("image.{}", a.duoi), cx, cy);
        Ok(chu::run_voi(hinh))
    }
}

/// ST_OnOff
fn bat(v: Option<&str>) -> bool {
    matches!(v, Some("1" | "true" | "on"))
}

/// Độ dài (EMU) ở thuộc tính `k` của thẻ con `the`; None khi thiếu, đơn vị lạ ("2cm") → KhongChac.
pub fn do_dai(cha: &The, the: &str, k: &str) -> Kq<Option<i64>> {
    match cha.con_dau(the).and_then(|t| t.lay(k)) {
        None => Ok(None),
        Some(v) => v
            .parse::<i32>()
            .map(|n| Some(i64::from(n) * 635))
            .map_err(|_| Loi::KhongChac("độ dài lạ")),
    }
}

fn kiem_tien_to(goc: &The) -> Kq<()> {
    let mut la = false;
    goc.duyet(&mut |t| {
        for (k, v) in &t.tt {
            let tt = match k.strip_prefix("xmlns") {
                Some("") => "",
                Some(x) if x.starts_with(':') => &x[1..],
                _ => continue,
            };
            la |= TIEN_TO.iter().any(|(p, u)| (*p == tt) != (u == v));
        }
    });
    if la {
        return khong_chac("tiền tố XML lạ");
    }
    Ok(())
}

fn the_anh(id: u64, rid: &str, ten: &str, cx: i64, cy: i64) -> The {
    let (id, cx, cy) = (id.to_string(), cx.to_string(), cy.to_string());
    let mut pic = The::gom(
        "pic:pic",
        vec![
            The::gom(
                "pic:nvPicPr",
                vec![The::voi("pic:cNvPr", &[("id", "0"), ("name", ten)]), The::moi("pic:cNvPicPr")],
            ),
            The::gom(
                "pic:blipFill",
                vec![
                    The::voi("a:blip", &[("r:embed", rid)]),
                    The::gom("a:stretch", vec![The::moi("a:fillRect")]),
                ],
            ),
            The::gom(
                "pic:spPr",
                vec![
                    The::gom(
                        "a:xfrm",
                        vec![
                            The::voi("a:off", &[("x", "0"), ("y", "0")]),
                            The::voi("a:ext", &[("cx", &cx), ("cy", &cy)]),
                        ],
                    ),
                    The::voi("a:prstGeom", &[("prst", "rect")]),
                ],
            ),
        ],
    );
    pic.dat("xmlns:pic", PIC);
    let mut gd = The::voi("a:graphicData", &[("uri", PIC)]);
    gd.them(pic);
    let mut inl = The::voi("wp:inline", &[("xmlns:wp", WP), ("xmlns:a", A), ("xmlns:r", R)]);
    for t in [
        The::voi("wp:extent", &[("cx", &cx), ("cy", &cy)]),
        The::voi("wp:docPr", &[("id", &id), ("name", &format!("Picture {id}"))]),
        The::gom(
            "wp:cNvGraphicFramePr",
            vec![The::voi("a:graphicFrameLocks", &[("noChangeAspect", "1")])],
        ),
        The::gom("a:graphic", vec![gd]),
    ] {
        inl.them(t);
    }
    The::gom("w:drawing", vec![inl])
}

/// Vị trí (trong `con`) của các đoạn trực tiếp trong thân (`doc.paragraphs`).
pub fn vi_tri_con(cha: &The, ten: &str) -> Vec<usize> {
    let cung = |n: &Nut| matches!(n, Nut::The(t) if t.ten == ten);
    (0..cha.con.len()).filter(|i| cha.con.get(*i).is_some_and(cung)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::xml;

    #[test]
    fn tien_to_la() {
        let t = |s: &str| kiem_tien_to(&xml::doc(s.as_bytes()).unwrap());
        assert!(t(&format!("<w:document xmlns:w=\"{W}\" xmlns:r=\"{R}\" xmlns:x=\"khac\"/>")).is_ok());
        assert!(t(&format!("<n:document xmlns:n=\"{W}\"/>")).is_err());
        assert!(t(&format!("<document xmlns=\"{W}\"/>")).is_err());
        assert!(t("<w:document xmlns:w=\"khac\"/>").is_err());
        assert!(t("<o xmlns=\"khac\"/>").is_ok());
    }
}
