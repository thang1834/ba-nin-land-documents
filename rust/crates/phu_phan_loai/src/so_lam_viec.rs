//! workbook.xml, các file quan hệ (.rels) và [Content_Types].xml: tìm phần, bỏ tab quy chủ cũ, thêm tab mới ở cuối.

use std::ops::Range;

use quick_xml::events::Event;

use crate::goi::{Goi, duong};
use crate::loi::{Kq, Loi, loi};
use crate::xml;

const NS_SHEET: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const NS_QUAN_HE: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const KIEU_SHEET: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml";
const LOAI_GOI: &str = "[Content_Types].xml";

pub struct QuanHe {
    id: String,
    loai: String,
    pub dich: String,
    doan: Range<usize>,
}

impl QuanHe {
    fn la(&self, loai: &str) -> bool {
        self.loai.rsplit('/').next() == Some(loai)
    }
}

/// Các <Relationship> của một file .rels; `goc`: thư mục của phần mang quan hệ.
fn quan_he(x: &str, goc: &str) -> Kq<Vec<QuanHe>> {
    let mut ds = Vec::new();
    let mut d = xml::doc(x, 0);
    loop {
        let (dau, e, den) = d.tiep()?;
        match e {
            Event::Eof => return Ok(ds),
            Event::Start(_) if !ds.is_empty() => return loi("file .rels lạ"),
            Event::Empty(e) if e.name().as_ref() == "Relationship" => {
                let lay = |t: &str| Ok::<_, Loi>(xml::thuoc_tinh(&e, t)?.unwrap_or_default());
                if lay("TargetMode")? == "External" {
                    continue;
                }
                ds.push(QuanHe {
                    id: lay("Id")?,
                    loai: lay("Type")?,
                    dich: duong(goc, &lay("Target")?),
                    doan: dau..den,
                });
            }
            _ => {}
        }
    }
}

pub struct Sheet {
    pub ten: String,
    pub phan: String,
    hien: bool,
    la_sheet: bool, // worksheet (không phải chartsheet)
    doan: Range<usize>,
}

struct Ten {
    doan: Range<usize>,
    the: Range<usize>,
    the_moi: Option<(usize, String)>, // (localSheetId, thẻ mở nguyên văn)
}

pub struct So {
    x: String,
    phan: String,
    rels_ten: String,
    rels_x: String,
    rels: Vec<QuanHe>,
    sheets: Vec<Sheet>,
    sheet_id: u32,
    dong_sheets: usize, // vị trí </sheets>
    sau_sheets: usize,  // chỗ chèn <calcPr> khi chưa có
    ten: Vec<Ten>,
    view: Option<(Range<usize>, usize)>, // <workbookView> đầu tiên, activeTab
    calc: Option<Range<usize>>,
}

fn rels_cua(phan: &str) -> (String, String) {
    let (goc, ten) = phan.rsplit_once('/').unwrap_or(("", phan));
    let dau = if goc.is_empty() { String::new() } else { format!("{goc}/") };
    (goc.to_string(), format!("{dau}_rels/{ten}.rels"))
}

impl So {
    pub fn doc(g: &mut Goi<'_>) -> Kq<Self> {
        let goc = quan_he(&g.doc("_rels/.rels")?, "")?;
        let Some(phan) = goc.iter().find(|q| q.la("officeDocument")).map(|q| q.dich.clone()) else {
            return loi("gói xlsx không có workbook");
        };
        let x = g.doc(&phan)?;
        let (thu_muc, rels_ten) = rels_cua(&phan);
        let rels_x = g.doc(&rels_ten)?;
        let rels = quan_he(&rels_x, &thu_muc)?;
        let mut s = So {
            x: String::new(),
            phan,
            rels_ten,
            rels_x,
            rels,
            sheets: Vec::new(),
            sheet_id: 0,
            dong_sheets: 0,
            sau_sheets: 0,
            ten: Vec::new(),
            view: None,
            calc: None,
        };
        s.cat(&x)?;
        s.x = x;
        Ok(s)
    }

    fn cat(&mut self, x: &str) -> Kq<()> {
        let mut d = xml::doc(x, 0);
        let mut sau = 0;
        loop {
            let (dau, e, den) = d.tiep()?;
            let mo = matches!(e, Event::Start(_));
            match e {
                Event::Eof => break,
                Event::Start(e) | Event::Empty(e) => {
                    let ten = e.name().as_ref().to_string();
                    match (sau, ten.as_str()) {
                        (0, "workbook") if xml::thuoc_tinh(&e, "xmlns")?.as_deref() == Some(NS_SHEET) => {}
                        (0, _) => return loi("workbook.xml: phần tử gốc lạ"),
                        (2, "sheet") => {
                            let id = xml::thuoc_tinh_cuoi(&e, "id")?.unwrap_or_default();
                            let Some(q) = self.rels.iter().find(|q| q.id == id) else {
                                return loi("workbook.xml: sheet không có phần trong gói");
                            };
                            let so = xml::thuoc_tinh(&e, "sheetId")?.and_then(|v| v.parse().ok()).unwrap_or(0);
                            self.sheet_id = self.sheet_id.max(so);
                            self.sheets.push(Sheet {
                                ten: xml::thuoc_tinh(&e, "name")?.unwrap_or_default(),
                                phan: q.dich.clone(),
                                hien: xml::thuoc_tinh(&e, "state")?.is_none_or(|t| t == "visible"),
                                la_sheet: q.la("worksheet"),
                                doan: dau..den,
                            });
                            if mo {
                                return loi("workbook.xml: <sheet> có phần con");
                            }
                        }
                        (2, "definedName") => {
                            let cuc_bo = xml::thuoc_tinh(&e, "localSheetId")?.and_then(|v| v.parse().ok());
                            let the_moi = cuc_bo.map(|i| (i, x[dau..den].to_string()));
                            self.ten.push(Ten {
                                doan: dau..den,
                                the: dau..den,
                                the_moi,
                            });
                        }
                        (2, "workbookView") if self.view.is_none() => {
                            let i = xml::thuoc_tinh(&e, "activeTab")?.and_then(|v| v.parse().ok()).unwrap_or(0);
                            self.view = Some((dau..den, i));
                        }
                        (1, "calcPr") => self.calc = Some(dau..den),
                        _ => {}
                    }
                    if mo {
                        sau += 1;
                    } else if sau == 1 && truoc_calc(&ten) {
                        self.sau_sheets = den;
                    }
                }
                Event::End(e) => {
                    sau -= 1;
                    let ten = e.name().as_ref().to_string();
                    match (sau, ten.as_str()) {
                        (1, "sheets") => self.dong_sheets = dau,
                        (2, "definedName") => {
                            if let Some(t) = self.ten.last_mut() {
                                t.doan.end = den;
                            }
                        }
                        _ => {}
                    }
                    if sau == 1 && truoc_calc(&ten) {
                        self.sau_sheets = den;
                    }
                }
                _ => {}
            }
        }
        if self.dong_sheets == 0 {
            loi("workbook.xml không có <sheets>")
        } else {
            Ok(())
        }
    }

    /// Phần của quan hệ `loai` (styles, sharedStrings…) của workbook.
    pub fn phan(&self, loai: &str) -> Option<String> {
        self.rels.iter().find(|q| q.la(loai)).map(|q| q.dich.clone())
    }

    /// Các worksheet trừ tab `bo`.
    pub fn worksheets(&self, bo: &str) -> impl Iterator<Item = &Sheet> {
        self.sheets.iter().filter(move |s| s.la_sheet && s.ten != bo)
    }

    /// Bỏ tab tên `ten` nếu có, thêm tab `ten` mới (XML `noi_dung`) ở cuối, ghi mọi phần đổi vào gói.
    pub fn thay_tab(mut self, g: &mut Goi<'_>, ten: &str, noi_dung: String) -> Kq<()> {
        let mut sx: Vec<(Range<usize>, String)> = Vec::new(); // workbook.xml
        let mut sr: Vec<(Range<usize>, String)> = Vec::new(); // workbook.xml.rels
        let mut bo_phan: Vec<String> = Vec::new();
        let cu: Vec<usize> = (0..self.sheets.len()).filter(|&i| self.sheets[i].ten == ten).collect();
        if cu.len() > 1 {
            return loi("hai tab quy chủ cũ");
        }
        if let Some(&i) = cu.first() {
            let s = self.sheets.remove(i);
            if g.co(&rels_cua(&s.phan).1) {
                return loi("tab quy chủ cũ có phần phụ");
            }
            sx.push((s.doan, String::new()));
            for t in &self.ten {
                match &t.the_moi {
                    Some((j, _)) if *j == i => sx.push((t.doan.clone(), String::new())),
                    Some((j, the)) if *j > i => {
                        let mut d = xml::doc(the, 0);
                        if let Event::Start(e) | Event::Empty(e) = d.tiep()?.1 {
                            let moi = xml::the_moi(&e, &[("localSheetId", Some(&(j - 1).to_string()))], the.ends_with("/>"))?;
                            sx.push((t.the.clone(), moi));
                        }
                    }
                    _ => {}
                }
            }
            bo_phan.push(s.phan);
        }
        // openpyxl thêm số vào tên khi trùng không phân biệt hoa thường
        if self.sheets.iter().any(|s| s.ten.to_lowercase() == ten.to_lowercase()) {
            return loi("đã có tab trùng tên tab quy chủ khác hoa thường");
        }
        if let Some(q) = self.rels.iter().find(|q| q.la("calcChain")) {
            // ô công thức có thể đã thành chữ: để Excel tự dựng lại thứ tự tính
            bo_phan.push(q.dich.clone());
        }
        for q in self.rels.iter().filter(|q| bo_phan.contains(&q.dich)) {
            sr.push((q.doan.clone(), String::new()));
        }

        let phan = g.ten_sheet_moi();
        // chưa dùng, kể cả ở quan hệ ngoài gói (không nằm trong self.rels)
        let id = (1..)
            .map(|n| format!("rId{n}"))
            .find(|t| !self.rels_x.contains(&format!("\"{t}\"")) && !self.rels_x.contains(&format!("'{t}'")))
            .unwrap_or_default();
        sx.push((
            self.dong_sheets..self.dong_sheets,
            format!(
                r#"<sheet xmlns:r="{NS_QUAN_HE}" name="{}" sheetId="{}" state="visible" r:id="{id}"/>"#,
                xml::thoat(ten),
                self.sheet_id + 1
            ),
        ));
        self.chon_tab(&mut sx)?;
        // như openpyxl: mở file là tính lại mọi công thức
        let calc = match &self.calc {
            None => (self.sau_sheets..self.sau_sheets, r#"<calcPr fullCalcOnLoad="1"/>"#.to_string()),
            Some(r) => {
                let the = &self.x[r.clone()];
                let mut d = xml::doc(the, 0);
                match d.tiep()?.1 {
                    Event::Start(e) | Event::Empty(e) => {
                        (r.clone(), xml::the_moi(&e, &[("fullCalcOnLoad", Some("1"))], the.ends_with("/>"))?)
                    }
                    _ => return loi("workbook.xml: calcPr hỏng"),
                }
            }
        };
        sx.push(calc);
        let them = format!(r#"<Relationship xmlns="{NS_RELS}" Id="{id}" Type="{NS_QUAN_HE}/worksheet" Target="/{phan}"/>"#);
        sr.push((cuoi(&self.rels_x, "Relationships")?, them));
        let loai = g.doc(LOAI_GOI)?;
        let mut sl = bo_loai(&loai, &bo_phan)?;
        sl.push((
            cuoi(&loai, "Types")?,
            format!(r#"<Override xmlns="{NS_LOAI}" PartName="/{phan}" ContentType="{KIEU_SHEET}"/>"#),
        ));

        g.thay(LOAI_GOI, xml::sua(&loai, sl));
        g.thay(&self.rels_ten, xml::sua(&self.rels_x, sr));
        g.thay(&self.phan, xml::sua(&self.x, sx));
        for p in &bo_phan {
            g.bo(p);
        }
        g.thay(&phan, noi_dung);
        Ok(())
    }

    /// Tab đang mở như get_active_sheet của openpyxl: giữ số thứ tự; tab đó ẩn thì sang tab hiện (tab quy chủ mới ở cuối luôn hiện).
    fn chon_tab(&self, sx: &mut Vec<(Range<usize>, String)>) -> Kq<()> {
        let Some((r, i)) = &self.view else { return Ok(()) };
        let mut hien: Vec<bool> = self.sheets.iter().map(|s| s.hien).collect();
        hien.push(true);
        if hien.get(*i) == Some(&true) {
            return Ok(());
        }
        let moi = (0..hien.len()).filter(|&j| hien[j]).nth(*i).map(|j| j.to_string());
        let the = &self.x[r.clone()];
        if let Event::Start(e) | Event::Empty(e) = xml::doc(the, 0).tiep()?.1 {
            sx.push((r.clone(), xml::the_moi(&e, &[("activeTab", moi.as_deref())], the.ends_with("/>"))?));
        }
        Ok(())
    }
}

const NS_RELS: &str = "http://schemas.openxmlformats.org/package/2006/relationships";
const NS_LOAI: &str = "http://schemas.openxmlformats.org/package/2006/content-types";

/// Các phần tử đứng trước <calcPr> trong workbook.xml (thứ tự bắt buộc của CT_Workbook).
fn truoc_calc(ten: &str) -> bool {
    matches!(ten, "sheets" | "functionGroups" | "externalReferences" | "definedNames")
}

/// Vị trí thẻ đóng `</ten>` (chèn vào cuối phần tử gốc).
fn cuoi(x: &str, ten: &str) -> Kq<Range<usize>> {
    match x.rfind(&format!("</{ten}>")) {
        Some(i) => Ok(i..i),
        None => loi(format!("XML không có </{ten}>")),
    }
}

/// Các <Override> của phần bị bỏ.
fn bo_loai(x: &str, bo: &[String]) -> Kq<Vec<(Range<usize>, String)>> {
    let mut ds = Vec::new();
    let mut d = xml::doc(x, 0);
    loop {
        let (dau, e, den) = d.tiep()?;
        match e {
            Event::Eof => return Ok(ds),
            Event::Empty(e) if e.name().as_ref() == "Override" => {
                let p = xml::thuoc_tinh(&e, "PartName")?.unwrap_or_default();
                if bo.iter().any(|b| p.strip_prefix('/') == Some(b)) {
                    ds.push((dau..den, String::new()));
                }
            }
            _ => {}
        }
    }
}
