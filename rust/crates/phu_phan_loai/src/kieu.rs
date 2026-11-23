//! styles.xml: thêm nền vàng, chữ đỏ đậm, chữ đậm và các xf (kiểu ô) dùng chúng — xf mới là bản sao xf của ô, chỉ đổi nền / phông, như
//! `o.fill = …`, `o.font = …` của openpyxl.

use std::collections::{HashMap, HashSet};
use std::ops::Range;

use quick_xml::events::Event;

use crate::loi::{Kq, loi};
use crate::xml;

const NEN_VANG: &str = r#"<fill><patternFill patternType="solid"><fgColor rgb="00FFF2CC"/></patternFill></fill>"#;
const CHU_DO_DAM: &str = r#"<font><b val="1"/><color rgb="00C00000"/></font>"#;
const CHU_DAM: &str = r#"<font><b val="1"/></font>"#;

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub enum Phong {
    Giu,
    DoDam,
    Dam,
}

/// Một danh sách con của styleSheet: <fonts>, <fills>, <cellXfs>.
struct Phan {
    the: Range<usize>,
    the_moi: String, // thẻ mở không có count, chưa đóng '>'
    dong: usize,     // vị trí thẻ đóng: chèn phần tử mới ở đây
    con: Vec<Range<usize>>,
    them: Vec<String>,
}

impl Phan {
    fn them(&mut self, x: &str) -> usize {
        let so = self.con.len();
        if let Some(i) = self.them.iter().position(|t| t == x) {
            return so + i;
        }
        self.them.push(x.to_string());
        so + self.them.len() - 1
    }
}

pub struct Kieu {
    x: String,
    fonts: Phan,
    fills: Phan,
    xfs: Phan,
    nho: HashMap<(Option<usize>, bool, Phong), usize>,
    co_the_ngay: HashSet<usize>, // xf có định dạng số có thể là ngày / giờ
}

impl Kieu {
    pub fn doc(x: String) -> Kq<Self> {
        let (mut phan, so_ngay) = cat_phan(&x)?;
        let mut lay = |t: &str| phan.remove(t).ok_or_else(|| crate::Loi(format!("styles.xml thiếu <{t}>")));
        let (fonts, fills, xfs) = (lay("fonts")?, lay("fills")?, lay("cellXfs")?);
        // openpyxl bỏ phần tử con lạ (chỉ số ô lệch đi) và đọc "1_0" là 10: chỉ nhận danh sách đúng tên, chỉ số trong bảng
        for (p, ten) in [(&fonts, "font"), (&fills, "fill"), (&xfs, "xf")] {
            for r in &p.con {
                if !matches!(xml::doc(&x[r.clone()], 0).tiep()?.1, Event::Start(e) | Event::Empty(e) if e.name().as_ref() == ten) {
                    return loi(format!("styles.xml: <{ten}> lạ"));
                }
            }
        }
        let mut co_the_ngay = HashSet::new();
        for (i, r) in xfs.con.iter().enumerate() {
            let mut d = xml::doc(&x[r.clone()], 0);
            if let (_, Event::Start(e) | Event::Empty(e), _) = d.tiep()? {
                for (k, so) in [("fontId", fonts.con.len()), ("fillId", fills.con.len())] {
                    if let Some(v) = xml::thuoc_tinh(&e, k)?
                        && v.parse::<usize>().ok().is_none_or(|v| v >= so)
                    {
                        return loi(format!("styles.xml: {k} ngoài bảng"));
                    }
                }
                let id: u32 = xml::thuoc_tinh(&e, "numFmtId")?.and_then(|v| v.parse().ok()).unwrap_or(0);
                if matches!(id, 14..=22 | 27..=36 | 45..=47 | 50..=58) || so_ngay.contains(&id) {
                    co_the_ngay.insert(i);
                }
            }
        }
        Ok(Kieu {
            x,
            fonts,
            fills,
            xfs,
            nho: HashMap::new(),
            co_the_ngay,
        })
    }

    /// Số xf của bảng cellXfs trong file.
    pub fn so_xf(&self) -> usize {
        self.xfs.con.len()
    }

    /// Ô kiểu `s` mang số có thể được openpyxl đọc thành ngày / giờ.
    pub fn co_the_ngay(&self, s: usize) -> bool {
        self.co_the_ngay.contains(&s)
    }

    /// Chỉ số xf = kiểu `goc` (None: ô mới tạo, kiểu trắng — không phải xf 0) + nền vàng / phông mới.
    pub fn lay(&mut self, goc: Option<usize>, vang: bool, phong: Phong) -> Kq<usize> {
        if let Some(&i) = self.nho.get(&(goc, vang, phong)) {
            return Ok(i);
        }
        let nen = vang.then(|| self.fills.them(NEN_VANG).to_string());
        let chu = match phong {
            Phong::Giu => None,
            Phong::DoDam => Some(self.fonts.them(CHU_DO_DAM).to_string()),
            Phong::Dam => Some(self.fonts.them(CHU_DAM).to_string()),
        };
        let mut thay: Vec<(&str, Option<&str>)> = Vec::new();
        if let Some(n) = &nen {
            thay.extend([("fillId", Some(n.as_str())), ("applyFill", Some("1"))]);
        }
        if let Some(c) = &chu {
            thay.extend([("fontId", Some(c.as_str())), ("applyFont", Some("1"))]);
        }
        let trang = r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>"#;
        let cu = match goc {
            None => trang,
            Some(i) => match self.xfs.con.get(i) {
                Some(r) => &self.x[r.clone()],
                None => return loi("kiểu ô ngoài bảng cellXfs"),
            },
        };
        let mut d = xml::doc(cu, 0);
        let moi = match d.tiep()? {
            (_, Event::Start(e), den) => xml::the_moi(&e, &thay, false)? + &cu[den..],
            (_, Event::Empty(e), _) => xml::the_moi(&e, &thay, true)?,
            _ => return loi("cellXfs hỏng"),
        };
        let i = self.xfs.them(&moi);
        self.nho.insert((goc, vang, phong), i);
        Ok(i)
    }

    /// styles.xml mới.
    pub fn xong(self) -> String {
        let mut ds = Vec::new();
        for p in [&self.fonts, &self.fills, &self.xfs] {
            if p.them.is_empty() {
                continue;
            }
            ds.push((p.the.clone(), format!("{} count=\"{}\">", p.the_moi, p.con.len() + p.them.len())));
            ds.push((p.dong..p.dong, p.them.concat()));
        }
        xml::sua(&self.x, ds)
    }
}

/// Các danh sách con của <styleSheet> và mã định dạng số tự đặt có thể là ngày / giờ.
fn cat_phan(x: &str) -> Kq<(HashMap<&'static str, Phan>, HashSet<u32>)> {
    let mut d = xml::doc(x, 0);
    let mut phan = HashMap::new();
    let mut so_ngay = HashSet::new();
    let mut sau = 0; // độ sâu: 1 = trong styleSheet
    let mut dang: Option<(&'static str, Phan)> = None;
    let mut dau_con = 0;
    loop {
        let (dau, e, den) = d.tiep()?;
        match e {
            Event::Eof => return Ok((phan, so_ngay)),
            Event::Start(e) => {
                if sau == 0
                    && (e.name().as_ref() != "styleSheet"
                        || xml::thuoc_tinh(&e, "xmlns")?.as_deref() != Some("http://schemas.openxmlformats.org/spreadsheetml/2006/main"))
                {
                    return loi("styles.xml: phần tử gốc lạ");
                }
                if sau == 1 {
                    dang = ["fonts", "fills", "cellXfs"]
                        .into_iter()
                        .find(|t| *t == e.name().as_ref())
                        .map(|t| {
                            let moi = xml::the_moi(&e, &[("count", None)], false)?;
                            let the_moi = moi.trim_end_matches('>').to_string();
                            Ok::<_, crate::Loi>((
                                t,
                                Phan {
                                    the: dau..den,
                                    the_moi,
                                    dong: 0,
                                    con: Vec::new(),
                                    them: Vec::new(),
                                },
                            ))
                        })
                        .transpose()?;
                }
                if sau == 2 {
                    dau_con = dau;
                }
                them_so_ngay(&e, &mut so_ngay)?;
                sau += 1;
            }
            Event::Empty(e) => {
                if sau == 2
                    && let Some((_, p)) = &mut dang
                {
                    p.con.push(dau..den);
                }
                them_so_ngay(&e, &mut so_ngay)?;
            }
            Event::End(_) => {
                sau -= 1;
                if sau == 2
                    && let Some((_, p)) = &mut dang
                {
                    p.con.push(dau_con..den);
                }
                if sau == 1
                    && let Some((t, mut p)) = dang.take()
                {
                    p.dong = dau;
                    phan.insert(t, p);
                }
            }
            _ => {}
        }
    }
}

/// <numFmt>: mã có chữ d / m / h / y / s thì coi là có thể ngày (rộng hơn is_date_format của openpyxl — chỗ nghi ngờ xử riêng).
fn them_so_ngay(e: &quick_xml::events::BytesStart<'_>, so_ngay: &mut HashSet<u32>) -> Kq<()> {
    if e.name().as_ref() == "numFmt"
        && let (Some(id), Some(ma)) = (xml::thuoc_tinh(e, "numFmtId")?, xml::thuoc_tinh(e, "formatCode")?)
        && ma.contains(['d', 'm', 'h', 'y', 's', 'D', 'M', 'H', 'Y', 'S'])
        && let Ok(id) = id.parse()
    {
        so_ngay.insert(id);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const X: &str = concat!(
        r#"<?xml version="1.0"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="170" formatCode="dd/mm"/></numFmts>"#,
        r#"<fonts count="1"><font><b/></font></fonts><fills count="2"><fill/><fill><patternFill/></fill></fills>"#,
        r#"<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" applyFill="0"/>"#,
        r#"<xf numFmtId="170" fontId="0" fillId="1" xfId="0"><alignment wrapText="1"/></xf></cellXfs>"#,
        r#"<dxfs count="1"><dxf><font><i/></font></dxf></dxfs></styleSheet>"#
    );

    #[test]
    fn them_kieu_giu_thuoc_tinh_khac() {
        let mut k = Kieu::doc(X.to_string()).unwrap();
        assert!(k.co_the_ngay(1) && !k.co_the_ngay(0));
        assert_eq!(k.lay(Some(1), true, Phong::Giu).unwrap(), 2);
        assert_eq!(k.lay(Some(1), true, Phong::DoDam).unwrap(), 3);
        assert_eq!(k.lay(Some(0), true, Phong::Giu).unwrap(), 4);
        assert_eq!(k.lay(None, false, Phong::Dam).unwrap(), 5);
        assert_eq!(k.lay(Some(1), true, Phong::Giu).unwrap(), 2);
        assert!(k.lay(Some(9), true, Phong::Giu).is_err());
        let s = k.xong();
        assert!(s.contains(
            r#"<fonts count="3"><font><b/></font><font><b val="1"/><color rgb="00C00000"/></font><font><b val="1"/></font></fonts>"#
        ));
        assert!(s.contains(r#"<fills count="3"><fill/>"#));
        assert!(s.contains(r#"<xf numFmtId="170" fontId="0" fillId="2" xfId="0" applyFill="1"><alignment wrapText="1"/></xf>"#));
        assert!(s.contains(r#"<xf numFmtId="0" fontId="0" fillId="2" applyFill="1"/>"#));
        assert!(s.contains(r#"<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>"#));
        assert!(s.contains(r#"<cellXfs count="6">"#) && s.contains(r#"<dxfs count="1">"#));
    }

    #[test]
    fn thieu_phan_thi_loi() {
        assert!(Kieu::doc("<styleSheet><fonts/></styleSheet>".to_string()).is_err());
        assert!(Kieu::doc("<a:styleSheet/>".to_string()).is_err());
        assert!(Kieu::doc(X.replace("spreadsheetml/2006/main", "khac")).is_err());
    }
}
