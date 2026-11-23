//! Cả sổ: workbook.xml, quan hệ, loại nội dung, danh sách sheet. Sheet chỉ được đọc khi cần; phần không đụng tới chép nguyên từng byte.

use std::borrow::Cow;
use std::rc::Rc;

use quick_xml::events::Event;

use crate::doc_nhanh;
use crate::goi::{Goi, duong, rels_cua};
use crate::kieu::Kieu;
use crate::loi::{Kq, loi};
use crate::ngay::{MOC_1900, MOC_1904, iso_utc};
use crate::o::{GiaTri, MoiTruong, chuoi_chung};
use crate::sheet::{NS, Sheet};
use crate::toa_do::{Vung, toa_do};
use crate::xml::{self, Nut, The};

const NS_QUAN_HE: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const NS_RELS: &str = "http://schemas.openxmlformats.org/package/2006/relationships";
const NS_LOAI: &str = "http://schemas.openxmlformats.org/package/2006/content-types";
const LOAI_GOI: &str = "[Content_Types].xml";
const KIEU_SHEET: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml";
const KIEU_GHI_CHU: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml";
const KIEU_VML: &str = "application/vnd.openxmlformats-officedocument.vmlDrawing";

/// Các phần của sổ trắng.
const TRANG: [(&str, &str); 5] = [
    (
        LOAI_GOI,
        concat!(
            r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">"#,
            r#"<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>"#,
            r#"<Default Extension="xml" ContentType="application/xml"/>"#,
            r#"<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>"#,
            r#"<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>"#,
            r#"<Override PartName="/xl/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/></Types>"#
        ),
    ),
    (
        "_rels/.rels",
        concat!(
            r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" "#,
            r#"Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>"#
        ),
    ),
    (
        "xl/workbook.xml",
        concat!(
            r#"<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><workbookPr/><bookViews><workbookView visibility="visible" "#,
            r#"minimized="0" showHorizontalScroll="1" showVerticalScroll="1" showSheetTabs="1" tabRatio="600" firstSheet="0" activeTab="0" "#,
            r#"autoFilterDateGrouping="1"/></bookViews><sheets/><calcPr calcId="124519" fullCalcOnLoad="1"/></workbook>"#
        ),
    ),
    (
        "xl/_rels/workbook.xml.rels",
        concat!(
            r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">"#,
            r#"<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>"#,
            r#"<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>"#,
            r#"</Relationships>"#
        ),
    ),
    (
        "xl/styles.xml",
        concat!(
            r#"<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="1"><font><name val="Calibri"/>"#,
            r#"<family val="2"/><color theme="1"/><sz val="11"/><scheme val="minor"/></font></fonts><fills count="2"><fill><patternFill/></fill>"#,
            r#"<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border>"#,
            r#"</borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="1">"#,
            r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" "#,
            r#"builtinId="0"/></cellStyles><tableStyles count="0" defaultTableStyle="TableStyleMedium9" defaultPivotStyle="PivotStyleLight16"/>"#,
            r#"</styleSheet>"#
        ),
    ),
];

/// Bảng màu / phông Office (theme1.xml của openpyxl).
const THEME: &str = include_str!("../mau/theme1.xml");

pub struct MucSheet {
    pub ten: String,
    /// Đường dẫn trong gói.
    pub phan: String,
    /// visible / hidden / veryHidden
    pub trang_thai: String,
    /// worksheet (không phải chartsheet)
    pub la_sheet: bool,
    the: The,          // <sheet> của workbook.xml
    cu: Option<usize>, // thứ tự trong file gốc
    sheet: Option<Sheet>,
    doi: bool,
}

pub struct So<'a> {
    pub goi: Goi<'a>,
    wb_phan: String,
    wb: The,
    rels_ten: String,
    rels: The,
    loai: The,
    kieu_phan: String,
    kieu: Kieu,
    mt: Rc<MoiTruong>,
    ds: Vec<MucSheet>,
    doi: bool,        // danh sách sheet / workbook.xml đã đổi
    sheet_id: u32,    // sheetId lớn nhất đã dùng, kể cả sheet đã bỏ
    rid: Vec<String>, // Id quan hệ đã dùng, kể cả quan hệ đã bỏ
    moi: bool,        // sổ tạo mới
}

fn la(q: &The, loai: &str) -> bool {
    q.lay("Type").and_then(|t| t.rsplit('/').next()) == Some(loai)
}

/// Đích trong gói của quan hệ `loai`; `goc`: thư mục của phần mang quan hệ.
fn dich(rels: &The, goc: &str, loai: &str) -> Option<String> {
    let q = rels.cac().find(|q| la(q, loai) && q.lay("TargetMode") != Some("External"))?;
    q.lay("Target").map(|t| duong(goc, t))
}

fn id_moi(rels: &The) -> String {
    let co = |t: &str| rels.cac().any(|q| q.lay("Id") == Some(t));
    (1..).map(|n| format!("rId{n}")).find(|t| !co(t)).unwrap_or_default()
}

fn them_rel(rels: &mut The, loai: &str, dich: &str) -> String {
    let id = id_moi(rels);
    rels.them(The::voi(
        "Relationship",
        &[("Id", &id), ("Type", &format!("{NS_QUAN_HE}/{loai}")), ("Target", dich)],
    ));
    id
}

/// Trùng tên thì thêm số như openpyxl (avoid_duplicate_name).
fn ten_khong_trung(co: &[&str], ten: &str) -> String {
    let thuong = ten.to_lowercase();
    if !co.iter().any(|c| c.to_lowercase() == thuong) {
        return ten.to_string();
    }
    // tên đã có dạng <ten><số>, ở bất kỳ đâu trong tên
    let mut lon = 0u64;
    let noi = co.join(",").to_lowercase();
    let mut tu = 0;
    while let Some(i) = noi[tu..].find(&thuong) {
        let sau = tu + i + thuong.len();
        let so: String = noi[sau..].chars().take_while(char::is_ascii_digit).collect();
        lon = lon.max(so.parse().unwrap_or(0));
        tu = sau;
    }
    format!("{ten}{}", lon + 1)
}

impl So<'static> {
    /// Sổ mới có một sheet trắng tên `ten`.
    pub fn moi(ten: &str) -> Kq<Self> {
        let mut g = Goi::trong()?;
        for (t, x) in TRANG {
            g.thay(t, format!("{}{x}", xml::KHAI_BAO));
        }
        g.thay("xl/theme/theme1.xml", THEME);
        let mut s = So::tu_goi(g)?;
        s.moi = true;
        s.them_sheet(ten, None)?;
        Ok(s)
    }
}

impl<'a> So<'a> {
    /// `b`: `&[u8]`, hay `Vec<u8>` khi sổ phải giữ byte của nó.
    pub fn mo(b: impl Into<Cow<'a, [u8]>>) -> Kq<Self> {
        So::tu_goi(Goi::mo(b)?)
    }

    pub fn tu_goi(mut g: Goi<'a>) -> Kq<Self> {
        let goc = doc_rels(&mut g, "_rels/.rels")?;
        let Some(wb_phan) = dich(&goc, "", "officeDocument") else {
            return loi("gói xlsx không có workbook");
        };
        let wb = xml::cay(&g.doc(&wb_phan)?)?;
        if wb.ten != "workbook" || wb.lay("xmlns") != Some(NS) {
            return loi("workbook.xml: phần tử gốc lạ");
        }
        let (thu_muc, rels_ten) = rels_cua(&wb_phan);
        let rels = doc_rels(&mut g, &rels_ten)?;
        let loai = xml::cay(&g.doc(LOAI_GOI)?)?;
        kiem_loai_phan(&loai, &wb_phan, &rels, &thu_muc)?;
        let Some(kieu_phan) = dich(&rels, &thu_muc, "styles") else {
            return loi("gói xlsx không có styles.xml");
        };
        let x = g.doc(&kieu_phan)?;
        goc_dung(&x, "styleSheet")?;
        let kieu = Kieu::doc(x)?;
        let chung = match dich(&rels, &thu_muc, "sharedStrings") {
            Some(p) if g.co(&p) => {
                let x = g.doc(&p)?;
                goc_dung(&x, "sst")?;
                chuoi_chung(&x)?
            }
            _ => Vec::new(),
        };
        let date1904 = wb
            .con("workbookPr")
            .and_then(|t| t.lay("date1904"))
            .is_some_and(|v| v == "1" || v == "true");
        let mt = MoiTruong {
            chung,
            ngay: (0..kieu.so_xf()).map(|i| kieu.loai_so(i)).collect::<Kq<_>>()?,
            moc: if date1904 { MOC_1904 } else { MOC_1900 },
        };
        let Some(sheets) = wb.con("sheets") else {
            return loi("workbook.xml không có <sheets>");
        };
        let mut ds = Vec::new();
        let tien_to = tien_to_quan_he(&wb);
        for (i, t) in sheets.cac().enumerate() {
            // openpyxl đọc mọi phần tử con của <sheets> là một sheet
            if t.ten != "sheet" {
                return loi("workbook.xml: phần tử lạ trong <sheets>");
            }
            let id = id_quan_he(t, &tien_to)?;
            let q = rels
                .cac()
                .find(|q| q.lay("Id") == Some(id) && q.lay("TargetMode") != Some("External"));
            let Some((q, dich)) = q.and_then(|q| Some((q, q.lay("Target")?))) else {
                return loi("workbook.xml: sheet không có phần trong gói");
            };
            let phan = duong(&thu_muc, dich);
            // openpyxl bỏ qua sheet có phần không nằm trong gói
            if !g.co(&phan) {
                return loi("workbook.xml: sheet trỏ tới phần không có trong gói");
            }
            ds.push(MucSheet {
                ten: t.lay("name").unwrap_or_default().to_string(),
                phan,
                trang_thai: t.lay("state").unwrap_or("visible").to_string(),
                // openpyxl đọc mọi quan hệ không phải chartsheet là worksheet
                la_sheet: !q.lay("Type").is_some_and(|t| t.contains("chartsheet")),
                the: t.clone(),
                cu: Some(i),
                sheet: None,
                doi: false,
            });
        }
        let so = |s: &MucSheet| s.the.lay("sheetId").and_then(|v| v.parse().ok()).unwrap_or(0);
        Ok(So {
            sheet_id: ds.iter().map(so).max().unwrap_or(0),
            rid: rels.cac().filter_map(|q| q.lay("Id")).map(str::to_string).collect(),
            goi: g,
            wb_phan,
            wb,
            rels_ten,
            rels,
            loai,
            kieu_phan,
            kieu,
            mt: Rc::new(mt),
            ds,
            doi: false,
            moi: false,
        })
    }

    // ------------------------------------------------------------ danh sách sheet
    pub fn cac_sheet(&self) -> &[MucSheet] {
        &self.ds
    }

    /// `wb.sheetnames.index(ten)`
    pub fn vi_tri(&self, ten: &str) -> Option<usize> {
        self.ds.iter().position(|s| s.ten == ten)
    }

    fn muc(&mut self, i: usize) -> Kq<&mut MucSheet> {
        self.ds.get_mut(i).map_or_else(|| loi("không có sheet"), Ok)
    }

    fn nap(&mut self, i: usize) -> Kq<()> {
        let mt = Rc::clone(&self.mt);
        let m = self.ds.get_mut(i).map_or_else(|| loi("không có sheet"), Ok)?;
        if m.sheet.is_some() {
            return Ok(());
        }
        if !m.la_sheet {
            return loi("không phải trang tính");
        }
        let phan = m.phan.clone();
        let mut s = Sheet::doc(&self.goi.doc(&phan)?, mt)?;
        let (thu_muc, ten) = rels_cua(&phan);
        if self.goi.co(&ten)
            && let Some(p) = dich(&xml::cay(&self.goi.doc(&ten)?)?, &thu_muc, "comments")
        {
            let c = xml::cay(&self.goi.doc(&p)?)?;
            let o = c.con("commentList").into_iter().flat_map(The::cac);
            s.ghi_chu_cu = o.filter_map(|t| toa_do(t.lay("ref")?)).collect();
        }
        self.muc(i)?.sheet = Some(s);
        Ok(())
    }

    /// Sheet để đọc.
    pub fn sheet(&mut self, i: usize) -> Kq<&Sheet> {
        self.nap(i)?;
        match self.muc(i)?.sheet.as_ref() {
            Some(s) => Ok(s),
            None => loi("không có sheet"),
        }
    }

    /// Các dòng như sổ mở read_only: `list(ws.iter_rows(min_row=tu, values_only=True))`. `nho`: data_only.
    pub fn dong_ro(&mut self, i: usize, tu: u32, nho: bool) -> Kq<Vec<Vec<GiaTri>>> {
        let phan = self.muc(i)?.phan.clone();
        doc_nhanh::cac_dong(&self.goi.doc(&phan)?, &self.mt, tu, nho)
    }

    /// Các dòng như pandas đọc sổ read_only (`ws.reset_dimensions()` rồi `ws.rows`). `nho`: data_only.
    pub fn dong_ro_het(&mut self, i: usize, nho: bool) -> Kq<Vec<Vec<GiaTri>>> {
        let phan = self.muc(i)?.phan.clone();
        doc_nhanh::cac_dong_het(&self.goi.doc(&phan)?, &self.mt, nho)
    }

    /// `excel_io.dong_nhanh`
    pub fn dong_nhanh(&mut self, i: usize) -> Kq<Option<Vec<Vec<GiaTri>>>> {
        let phan = self.muc(i)?.phan.clone();
        doc_nhanh::dong_nhanh(&self.goi.doc(&phan)?, &self.mt)
    }

    /// Sheet theo tên để đọc.
    pub fn sheet_ten(&mut self, ten: &str) -> Kq<&Sheet> {
        match self.vi_tri(ten) {
            Some(i) => self.sheet(i),
            None => loi("không có sheet phải đọc"),
        }
    }

    /// Sheet và bảng kiểu để sửa.
    pub fn sua(&mut self, i: usize) -> Kq<(&mut Sheet, &mut Kieu)> {
        self.nap(i)?;
        let kieu = &mut self.kieu;
        match self.ds.get_mut(i) {
            Some(MucSheet { sheet: Some(s), doi, .. }) => {
                *doi = true;
                Ok((s, kieu))
            }
            _ => loi("không có sheet"),
        }
    }

    pub fn kieu(&self) -> &Kieu {
        &self.kieu
    }

    pub fn kieu_mut(&mut self) -> &mut Kieu {
        &mut self.kieu
    }

    /// Chuỗi chung, kiểu ngày, mốc ngày của sổ lúc mở.
    pub fn moi_truong(&self) -> Rc<MoiTruong> {
        Rc::clone(&self.mt)
    }

    fn chen(&mut self, ten: &str, vi_tri: Option<usize>, sheet: Sheet) -> usize {
        let co: Vec<&str> = self.ds.iter().map(|s| s.ten.as_str()).collect();
        let ten = ten_khong_trung(&co, ten);
        let phan = self.goi.ten_moi("xl/worksheets/sheet", ".xml");
        self.goi.thay(&phan, ""); // giữ tên phần
        let id = (1..).map(|n| format!("rId{n}")).find(|t| !self.rid.contains(t)).unwrap_or_default();
        self.rid.push(id.clone());
        self.rels.them(The::voi(
            "Relationship",
            &[
                ("Id", &id),
                ("Type", &format!("{NS_QUAN_HE}/worksheet")),
                ("Target", &format!("/{phan}")),
            ],
        ));
        self.khai_phan(&phan, KIEU_SHEET);
        self.sheet_id += 1;
        let the = The::voi(
            "sheet",
            &[
                ("xmlns:r", NS_QUAN_HE),
                ("name", &ten),
                ("sheetId", &self.sheet_id.to_string()),
                ("state", "visible"),
                ("r:id", &id),
            ],
        );
        let i = vi_tri.unwrap_or(self.ds.len()).min(self.ds.len());
        let m = MucSheet {
            ten,
            phan,
            trang_thai: "visible".to_string(),
            la_sheet: true,
            the,
            cu: None,
            sheet: Some(sheet),
            doi: true,
        };
        self.ds.insert(i, m);
        self.doi = true;
        i
    }

    /// `wb.create_sheet(ten, vi_tri)` → thứ tự sheet mới. Tên trùng thì thêm số như openpyxl.
    pub fn them_sheet(&mut self, ten: &str, vi_tri: Option<usize>) -> Kq<usize> {
        let s = Sheet::trang(Rc::clone(&self.mt))?;
        Ok(self.chen(ten, vi_tri, s))
    }

    /// Thêm sheet ở cuối với XML dựng sẵn (không đọc lại).
    pub fn them_sheet_xml(&mut self, ten: &str, x: String) -> Kq<()> {
        let i = self.them_sheet(ten, None)?;
        let m = self.muc(i)?;
        (m.sheet, m.doi) = (None, false);
        let phan = m.phan.clone();
        self.goi.thay(&phan, x);
        Ok(())
    }

    /// `wb.copy_worksheet` rồi đặt tên → thứ tự sheet mới (cuối sổ).
    pub fn sao_sheet(&mut self, i: usize, ten: &str) -> Kq<usize> {
        self.nap(i)?;
        let Some((goc, Some(s))) = self.ds.get(i).map(|m| (m.phan.clone(), m.sheet.as_ref())) else {
            return loi("không có sheet");
        };
        let mut moi = s.sao();
        let (thu_muc, rels_ten) = rels_cua(&goc);
        let rels = if self.goi.co(&rels_ten) {
            xml::cay(&self.goi.doc(&rels_ten)?)?
        } else {
            The::moi("Relationships")
        };
        let mut r_moi = The::voi("Relationships", &[("xmlns", NS_RELS)]);
        // liên kết: phần <hyperlinks> chép nguyên, quan hệ ngoài chép theo
        for t in moi.con.iter_mut().filter(|t| t.ten == "hyperlinks").flat_map(The::cac_mut) {
            let Some(id) = t.lay_cuoi("id").map(str::to_string) else { continue };
            let dich = rels.cac().find(|q| q.lay("Id") == Some(&id)).and_then(|q| q.lay("Target"));
            let Some(dich) = dich else {
                return loi("liên kết không có quan hệ");
            };
            let id = them_rel(&mut r_moi, "hyperlink", dich);
            if let Some(Nut::The(q)) = r_moi.con.last_mut() {
                q.dat("TargetMode", "External");
            }
            if let Some((_, v)) = t.tt.iter_mut().find(|(k, _)| k.ends_with(":id") && !k.starts_with("xmlns")) {
                *v = id;
            }
        }
        // ghi chú ô và hình của chúng
        if !moi.ghi_chu_cu.is_empty() {
            let (Some(chu), Some(hinh)) = (dich(&rels, &thu_muc, "comments"), dich(&rels, &thu_muc, "vmlDrawing")) else {
                return loi("ghi chú ô thiếu phần hình");
            };
            let p_chu = self.goi.ten_moi("xl/comments/comment", ".xml");
            let b = self.goi.doc_byte(&chu)?;
            self.goi.thay(&p_chu, b);
            self.khai_phan(&p_chu, KIEU_GHI_CHU);
            let p_hinh = self.goi.ten_moi("xl/drawings/commentsDrawing", ".vml");
            let b = self.goi.doc_byte(&hinh)?;
            self.goi.thay(&p_hinh, b);
            self.khai_duoi("vml", KIEU_VML);
            them_rel(&mut r_moi, "comments", &format!("/{p_chu}"));
            let id = them_rel(&mut r_moi, "vmlDrawing", &format!("/{p_hinh}"));
            let t = moi.khoi_mut("legacyDrawing");
            t.dat("xmlns:r", NS_QUAN_HE);
            t.dat("r:id", &id);
        }
        let j = self.chen(ten, None, moi);
        if !r_moi.con.is_empty() {
            let phan = self.muc(j)?.phan.clone();
            self.goi.thay(&rels_cua(&phan).1, r_moi.file());
        }
        Ok(j)
    }

    /// `wb.remove(ws)`: bỏ sheet cùng tên vùng riêng của nó. Phần phụ (ghi chú, ảnh) không ai trỏ tới thì nằm lại trong gói: có phần phụ → lỗi.
    pub fn xoa_sheet(&mut self, i: usize) -> Kq<()> {
        if i >= self.ds.len() {
            return loi("không có sheet");
        }
        if self.goi.co(&rels_cua(&self.ds[i].phan).1) {
            return loi("sheet phải bỏ có phần phụ");
        }
        let m = self.ds.remove(i);
        self.bo_phan(&m.phan);
        self.doi = true;
        Ok(())
    }

    /// Bỏ một phần của gói cùng quan hệ của workbook và loại nội dung của nó.
    fn bo_phan(&mut self, phan: &str) {
        self.goi.bo(phan);
        let (thu_muc, _) = rels_cua(&self.wb_phan);
        self.rels
            .con
            .retain(|n| !matches!(n, Nut::The(q) if q.lay("Target").map(|t| duong(&thu_muc, t)).as_deref() == Some(phan)));
        self.loai
            .con
            .retain(|n| !matches!(n, Nut::The(t) if t.lay("PartName").and_then(|p| p.strip_prefix('/')) == Some(phan)));
    }

    /// `ws.title = ten`
    pub fn doi_ten(&mut self, i: usize, ten: &str) -> Kq<()> {
        if self.muc(i)?.ten == ten {
            return Ok(());
        }
        let co: Vec<&str> = self.ds.iter().map(|s| s.ten.as_str()).collect();
        let moi = ten_khong_trung(&co, ten);
        self.muc(i)?.ten = moi;
        self.doi = true;
        Ok(())
    }

    /// `ws.sheet_state = …`
    pub fn dat_trang_thai(&mut self, i: usize, trang_thai: &str) -> Kq<()> {
        self.muc(i)?.trang_thai = trang_thai.to_string();
        self.doi = true;
        Ok(())
    }

    /// `wb.active = i`
    pub fn dat_dang_mo(&mut self, i: usize) {
        if let Some(v) = self.wb.con_mut("bookViews").and_then(|b| b.con_mut("workbookView")) {
            v.dat("activeTab", &i.to_string());
            self.doi = true;
        }
    }

    /// Mở file là tính lại mọi công thức (`wb.calculation.fullCalcOnLoad = True`).
    pub fn dat_tinh_lai(&mut self) {
        self.doi = true;
        if self.wb.con("calcPr").is_none() {
            // thứ tự bắt buộc của CT_Workbook
            const TRUOC: [&str; 11] = [
                "fileVersion",
                "fileSharing",
                "workbookPr",
                "workbookProtection",
                "bookViews",
                "sheets",
                "functionGroups",
                "externalReferences",
                "definedNames",
                "AlternateContent",
                "absPath",
            ];
            let i = self
                .wb
                .con
                .iter()
                .rposition(|n| matches!(n, Nut::The(t) if TRUOC.contains(&t.ten.rsplit(':').next().unwrap_or(""))))
                .map_or(self.wb.con.len(), |i| i + 1);
            self.wb.con.insert(i, Nut::The(The::moi("calcPr")));
        }
        if let Some(c) = self.wb.con_mut("calcPr") {
            c.dat("fullCalcOnLoad", "1");
        }
    }

    /// Như openpyxl lưu file đã mở: <calcPr> không ghi fullCalcOnLoad thì bật tính lại khi mở (CalcProperties mặc định); không có
    /// <calcPr> thì openpyxl cũng không ghi (wb.calculation = None). Sổ tạo mới thì có (CalcProperties()).
    pub fn tinh_lai_mac_dinh(&mut self) {
        let co = self.wb.con("calcPr");
        if (self.moi && co.is_none()) || co.is_some_and(|c| c.lay("fullCalcOnLoad").is_none()) {
            self.dat_tinh_lai();
        }
    }

    /// Tên định nghĩa của cả sổ (`wb.defined_names`: bỏ tên riêng từng sheet).
    pub fn ten_dinh_nghia(&self) -> Vec<String> {
        let ds = self.wb.con("definedNames").into_iter().flat_map(The::cac);
        ds.filter(|t| t.lay("localSheetId").is_none())
            .filter_map(|t| t.lay("name").map(str::to_string))
            .collect()
    }

    /// Số file ngoài sổ trỏ tới (externalReferences).
    pub fn so_lien_ket_ngoai(&self) -> usize {
        self.wb.con("externalReferences").map_or(0, |t| t.cac().count())
    }

    /// docProps/core.xml: ngày sửa (giây từ 01/01/1970 UTC).
    pub fn dat_ngay_sua(&mut self, giay: i64) -> Kq<()> {
        const PHAN: &str = "docProps/core.xml";
        if !self.goi.co(PHAN) {
            return Ok(());
        }
        let mut t = xml::cay(&self.goi.doc(PHAN)?)?;
        let Some(m) = t.cac_mut().find(|t| t.ten.rsplit(':').next() == Some("modified")) else {
            return Ok(());
        };
        m.con = vec![Nut::Chu(iso_utc(giay))];
        self.goi.thay(PHAN, t.file());
        Ok(())
    }

    fn khai_phan(&mut self, phan: &str, loai: &str) {
        let ten = format!("/{phan}");
        if !self.loai.cac().any(|t| t.lay("PartName") == Some(&ten)) {
            self.loai.them(The::voi(
                "Override",
                &[("xmlns", NS_LOAI), ("PartName", &ten), ("ContentType", loai)],
            ));
        }
    }

    fn khai_duoi(&mut self, duoi: &str, loai: &str) {
        let co = |t: &The| t.ten == "Default" && t.lay("Extension").is_some_and(|x| x.eq_ignore_ascii_case(duoi));
        if !self.loai.cac().any(co) {
            let t = The::voi("Default", &[("Extension", duoi), ("ContentType", loai)]);
            self.loai.con.insert(0, Nut::The(t));
        }
    }

    // ------------------------------------------------------------ ghi
    /// Byte xlsx.
    pub fn xong(mut self) -> Kq<Vec<u8>> {
        for i in 0..self.ds.len() {
            if self.ds[i].doi {
                self.ghi_sheet(i)?;
            }
        }
        if self.ds.iter().any(|s| s.doi) || self.doi {
            // công thức có thể đã đổi: để Excel tự dựng lại thứ tự tính
            let (thu_muc, _) = rels_cua(&self.wb_phan);
            if let Some(p) = dich(&self.rels, &thu_muc, "calcChain") {
                self.bo_phan(&p);
                self.doi = true;
            }
        }
        // openpyxl luôn ghi lại workbook.xml: tab đang mở là sheet ẩn thì chuyển sang sheet hiện
        let mut wb = self.wb.clone();
        self.chon_tab(&mut wb);
        if self.doi || wb != self.wb {
            self.ghi_workbook()?;
        }
        if self.kieu.da_doi() {
            self.goi.thay(&self.kieu_phan, self.kieu.xong());
        }
        self.goi.xong()
    }

    fn ghi_sheet(&mut self, i: usize) -> Kq<()> {
        let Some(MucSheet { sheet: Some(s), phan, .. }) = self.ds.get_mut(i) else {
            return Ok(());
        };
        let phan = phan.clone();
        let ghi_chu = std::mem::take(&mut s.ghi_chu);
        if !ghi_chu.is_empty() {
            let (thu_muc, rels_ten) = rels_cua(&phan);
            let mut rels = if self.goi.co(&rels_ten) {
                xml::cay(&self.goi.doc(&rels_ten)?)?
            } else {
                The::voi("Relationships", &[("xmlns", NS_RELS)])
            };
            if dich(&rels, &thu_muc, "comments").is_some() {
                return loi("thêm ghi chú vào sheet đã có ghi chú");
            }
            let p_chu = self.goi.ten_moi("xl/comments/comment", ".xml");
            self.goi.thay(&p_chu, ghi_chu_xml(&ghi_chu));
            self.khai_phan(&p_chu, KIEU_GHI_CHU);
            let p_hinh = self.goi.ten_moi("xl/drawings/commentsDrawing", ".vml");
            self.goi.thay(&p_hinh, ghi_chu_vml(&ghi_chu));
            self.khai_duoi("vml", KIEU_VML);
            them_rel(&mut rels, "comments", &format!("/{p_chu}"));
            let id = them_rel(&mut rels, "vmlDrawing", &format!("/{p_hinh}"));
            self.goi.thay(&rels_ten, rels.file());
            if let Some(MucSheet { sheet: Some(s), .. }) = self.ds.get_mut(i) {
                let t = s.khoi_mut("legacyDrawing");
                t.dat("xmlns:r", NS_QUAN_HE);
                t.dat("r:id", &id);
            }
            self.doi = true;
        }
        let m = &self.ds[i];
        let Some(s) = &m.sheet else { return Ok(()) };
        // tính một lần cho mọi kiểu: đọc lại XML của xf ở từng ô trống thì chậm gấp đôi cả báo cáo
        let trang: Vec<bool> = (0..self.kieu.so_xf()).map(|i| self.kieu.la_trang(i).unwrap_or(false)).collect();
        let x = s.xong(&|i| trang.get(i).copied().unwrap_or(false))?;
        if s.loc_moi {
            let vung = s.khoi("autoFilter").and_then(|t| t.lay("ref")).map(str::to_string);
            let ten = m.ten.clone();
            self.ten_loc(i, &ten, vung.as_deref())?;
        }
        self.goi.thay(&phan, x);
        Ok(())
    }

    /// Tên vùng ẩn _FilterDatabase của sheet thứ `i` (theo thứ tự hiện tại; localSheetId ghi ở ghi_workbook).
    fn ten_loc(&mut self, i: usize, ten: &str, vung: Option<&str>) -> Kq<()> {
        const TEN: &str = "_xlnm._FilterDatabase";
        let Some(v) = vung.map(Vung::doc).transpose()? else { return Ok(()) };
        // cũ: thứ tự trong file gốc; sheet mới: dùng số âm riêng
        let khoa = self.ds[i].cu.map_or_else(|| format!("moi{}", self.ds[i].phan), |c| c.to_string());
        let chu = format!(
            "'{}'!{}",
            ten.replace('\'', "''"),
            v.to_string()
                .split(':')
                .map(|o| toa_do(o).map_or_else(String::new, |(h, c)| format!("${}${h}", crate::toa_do::chu_cot(c))))
                .collect::<Vec<_>>()
                .join(":")
        );
        if self.wb.con("definedNames").is_none() {
            let i = self
                .wb
                .con
                .iter()
                .rposition(|n| matches!(n, Nut::The(t) if matches!(t.ten.as_str(), "sheets" | "functionGroups" | "externalReferences")))
                .map_or(self.wb.con.len(), |i| i + 1);
            self.wb.con.insert(i, Nut::The(The::moi("definedNames")));
        }
        if let Some(d) = self.wb.con_mut("definedNames") {
            d.con
                .retain(|n| !matches!(n, Nut::The(t) if t.lay("name") == Some(TEN) && t.lay("localSheetId") == Some(&khoa)));
            let mut t = The::voi("definedName", &[("name", TEN), ("localSheetId", &khoa), ("hidden", "1")]);
            t.con.push(Nut::Chu(chu));
            d.them(t);
        }
        self.doi = true;
        Ok(())
    }

    fn ghi_workbook(&mut self) -> Kq<()> {
        // thứ tự cũ (hay sheet mới) → thứ tự mới của tên vùng riêng từng sheet
        let moi = |k: &str| -> Option<usize> {
            self.ds.iter().position(|s| match s.cu {
                Some(c) => k == c.to_string(),
                None => k.strip_prefix("moi") == Some(&s.phan),
            })
        };
        let mut wb = self.wb.clone();
        if let Some(d) = wb.con_mut("definedNames") {
            let mut con = Vec::new();
            for n in std::mem::take(&mut d.con) {
                let Nut::The(mut t) = n else {
                    con.push(n);
                    continue;
                };
                match t.lay("localSheetId").map(&moi) {
                    Some(Some(i)) => t.dat("localSheetId", &i.to_string()),
                    Some(None) => continue, // sheet đã bỏ
                    None => {}
                }
                con.push(Nut::The(t));
            }
            d.con = con;
        }
        wb.con
            .retain(|n| !matches!(n, Nut::The(t) if t.ten == "definedNames" && t.con.is_empty()));
        let ds = self.ds.iter().map(|s| {
            let mut t = s.the.clone();
            t.dat("name", &s.ten);
            if s.trang_thai != "visible" || t.lay("state").is_some() {
                t.dat("state", &s.trang_thai);
            }
            Nut::The(t)
        });
        match wb.con_mut("sheets") {
            Some(t) => t.con = ds.collect(),
            None => return loi("workbook.xml không có <sheets>"),
        }
        self.chon_tab(&mut wb);
        self.goi.thay(&self.wb_phan, wb.file());
        self.goi.thay(&self.rels_ten, self.rels.file());
        self.goi.thay(LOAI_GOI, self.loai.file());
        Ok(())
    }

    /// Tab đang mở như get_active_sheet của openpyxl: giữ số thứ tự; tab đó ẩn thì sang tab hiện.
    fn chon_tab(&self, wb: &mut The) {
        let hien: Vec<usize> = (0..self.ds.len()).filter(|&i| self.ds[i].trang_thai == "visible").collect();
        let Some(v) = wb.con_mut("bookViews").and_then(|b| b.con_mut("workbookView")) else {
            return;
        };
        let i: usize = v.lay("activeTab").and_then(|v| v.parse().ok()).unwrap_or(0);
        if hien.contains(&i) {
            return;
        }
        match hien.get(i) {
            Some(j) => v.dat("activeTab", &j.to_string()),
            None => v.bo("activeTab"),
        }
    }

    /// Sổ tạo bằng `moi`.
    pub fn la_so_moi(&self) -> bool {
        self.moi
    }
}

/// File .rels; <Relationship> có thẻ đóng riêng thì lỗi (bản phủ cũ bỏ qua quan hệ đó; không đọc khác openpyxl, nhưng giữ đường lùi).
fn doc_rels(g: &mut Goi<'_>, ten: &str) -> Kq<The> {
    let x = g.doc(ten)?;
    if x.contains("</Relationship>") {
        return loi("file .rels lạ");
    }
    xml::cay(&x)
}

/// Phần tử gốc đúng tên, đúng không gian tên: openpyxl tìm phần tử theo không gian tên, sai thì thấy phần rỗng.
fn goc_dung(x: &str, ten: &str) -> Kq<()> {
    let mut d = xml::doc(x, 0);
    loop {
        match d.tiep()?.1 {
            Event::Start(e) | Event::Empty(e) => {
                if e.name().as_ref() == ten && xml::thuoc_tinh(&e, "xmlns")?.as_deref() == Some(NS) {
                    return Ok(());
                }
                return loi(format!("<{ten}>: phần tử gốc / không gian tên lạ"));
            }
            Event::Eof => return loi(format!("<{ten}>: phần cụt")),
            _ => {}
        }
    }
}

/// Các tiền tố `xmlns:<t>` trỏ tới NS_QUAN_HE khai trên phần tử.
fn tien_to_quan_he(t: &The) -> Vec<&str> {
    t.tt.iter()
        .filter(|(k, v)| v == NS_QUAN_HE && k.starts_with("xmlns:"))
        .map(|(k, _)| &k[6..])
        .collect()
}

/// r:id của <sheet>: tiền tố phải là của NS_QUAN_HE (khai ở <workbook> hay ngay trên thẻ), như openpyxl đọc theo không gian tên.
fn id_quan_he<'t>(t: &'t The, goc: &[&str]) -> Kq<&'t str> {
    let cua_the = tien_to_quan_he(t);
    let id = t.tt.iter().find_map(|(k, v)| {
        let (p, ten) = k.split_once(':')?;
        (ten == "id" && p != "xmlns" && (goc.contains(&p) || cua_the.contains(&p))).then_some(v.as_str())
    });
    id.map_or_else(|| loi("workbook.xml: sheet không có r:id"), Ok)
}

const LOAI_SO: [&str; 4] = [
    "application/vnd.ms-excel.template.macroEnabled.main+xml",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml",
    "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
];
const LOAI_CHUOI_CHUNG: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml";

/// openpyxl tìm workbook và sharedStrings theo [Content_Types].xml, styles ở đúng xl/styles.xml; ở đây theo quan hệ: hai cách phải chỉ
/// cùng một phần, và workbook phải là .xlsx thường (openpyxl ghi .xlsm / .xltx thành .xlsx, bỏ macro).
fn kiem_loai_phan(loai: &The, wb_phan: &str, rels: &The, thu_muc: &str) -> Kq<()> {
    let tim = |kieu: &str| {
        loai.cac()
            .filter(|t| t.ten == "Override")
            .find(|t| t.lay("ContentType") == Some(kieu))
            .and_then(|t| t.lay("PartName"))
            .map(|p| p.strip_prefix('/').unwrap_or(p).to_string())
    };
    let so = LOAI_SO.iter().find_map(|l| tim(l).map(|p| (p, *l)));
    if so.as_ref().map(|(p, l)| (p.as_str(), *l)) != Some((wb_phan, LOAI_SO[3])) {
        return loi("[Content_Types].xml: workbook không như quan hệ");
    }
    if tim(LOAI_CHUOI_CHUNG) != dich(rels, thu_muc, "sharedStrings") {
        return loi("[Content_Types].xml: sharedStrings không như quan hệ");
    }
    if dich(rels, thu_muc, "styles").as_deref() != Some("xl/styles.xml") {
        return loi("styles không ở xl/styles.xml");
    }
    Ok(())
}

type GhiChu = (u32, u32, String, String);

fn ghi_chu_xml(ds: &[GhiChu]) -> String {
    let mut tac_gia: Vec<&str> = Vec::new();
    for g in ds {
        if !tac_gia.contains(&g.3.as_str()) {
            tac_gia.push(&g.3);
        }
    }
    let mut a = The::moi("authors");
    for t in &tac_gia {
        a.them(The::chu_trong("author", t));
    }
    let mut l = The::moi("commentList");
    for (h, c, chu, ai) in ds {
        let i = tac_gia.iter().position(|t| t == ai).unwrap_or(0).to_string();
        let o = crate::toa_do::ten_o(*h, *c);
        let mut t = The::voi("comment", &[("ref", &o), ("authorId", &i), ("shapeId", "0")]);
        let mut x = The::chu_trong("t", chu);
        x.dat("xml:space", "preserve");
        let mut text = The::moi("text");
        text.them(x);
        t.them(text);
        l.them(t);
    }
    let mut g = The::voi("comments", &[("xmlns", NS)]);
    g.them(a);
    g.them(l);
    g.file()
}

/// Hình ghi chú (VML) như openpyxl: khung 144 × 79 px, ẩn.
fn ghi_chu_vml(ds: &[GhiChu]) -> String {
    let mut s = String::from(concat!(
        r#"<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel">"#,
        r#"<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="1"/></o:shapelayout>"#,
        r#"<v:shapetype id="_x0000_t202" coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe"><v:stroke joinstyle="miter"/>"#,
        r#"<v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>"#
    ));
    for (i, (h, c, ..)) in ds.iter().enumerate() {
        s.push_str(&format!(
            concat!(
                r##"<v:shape type="#_x0000_t202" style="position:absolute; margin-left:59.25pt;margin-top:1.5pt;width:144px;height:79px;"##,
                r##"z-index:1;visibility:hidden" fillcolor="#ffffe1" o:insetmode="auto" id="_x0000_s{:04}"><v:fill color2="#ffffe1"/>"##,
                r##"<v:shadow color="black" obscured="t"/><v:path o:connecttype="none"/><v:textbox style="mso-direction-alt:auto">"##,
                r##"<div style="text-align:left"/></v:textbox><x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/>"##,
                r##"<x:AutoFill>False</x:AutoFill><x:Row>{}</x:Row><x:Column>{}</x:Column></x:ClientData></v:shape>"##
            ),
            1026 + i,
            h - 1,
            c - 1
        ));
    }
    s.push_str("</xml>");
    s
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::kieu::{Doi, Phan, Phong};

    fn chu(s: &str) -> GiaTri {
        GiaTri::tu_chu(s).unwrap()
    }

    #[test]
    fn ten_trung() {
        assert_eq!(ten_khong_trung(&["A", "B"], "C"), "C");
        assert_eq!(ten_khong_trung(&["Sheet", "sheet2"], "SHEET"), "SHEET3");
    }

    #[test]
    fn tao_roi_mo_lai() {
        let mut s = So::moi("Một").unwrap();
        {
            let (ws, k) = s.sua(0).unwrap();
            ws.them_dong(k, [chu("a"), GiaTri::Nguyen(2), chu("=B1*2")]).unwrap();
            let d = Doi::default().phong(Phong {
                dam: true,
                ..Phong::default()
            });
            ws.doi_kieu(k, 1, 1, &d).unwrap();
            ws.loc("A1:C1");
            ws.khoa_khung("B2").unwrap();
            ws.rong_cot(2, 12.5);
            ws.an_cot(3);
            ws.cao_dong(5, 20.25);
            ws.them_ghi_chu(1, 2, "ghi\nchú", "ai").unwrap();
            ws.gop(k, Vung::doc("D1:E2").unwrap()).unwrap();
        }
        let j = s.them_sheet("Hai", Some(0)).unwrap();
        s.dat_trang_thai(j, "hidden").unwrap();
        let b = s.xong().unwrap();

        let mut s = So::mo(&b).unwrap();
        assert_eq!(s.cac_sheet().iter().map(|m| m.ten.as_str()).collect::<Vec<_>>(), ["Hai", "Một"]);
        assert_eq!(s.cac_sheet()[0].trang_thai, "hidden");
        assert!(s.wb.chuoi().contains("activeTab=\"1\"") && s.wb.chuoi().contains("localSheetId=\"1\""));
        let ws = s.sheet_ten("Một").unwrap();
        assert_eq!(ws.gia_tri(1, 1).unwrap(), chu("a"));
        assert_eq!(ws.gia_tri(1, 3).unwrap(), chu("=B1*2"));
        assert_eq!(ws.gia_tri_nho(1, 3).unwrap(), GiaTri::Rong);
        assert_eq!((ws.dong_cuoi(), ws.cot_cuoi()), (2, 5));
        assert_eq!(ws.pham_vi_du_lieu(false).unwrap(), (1, 3));
        assert!((ws.rong(2) - 12.5).abs() < 1e-9 && (ws.rong(9) - 13.0).abs() < 1e-9);
        assert_eq!(ws.ghi_chu_cu, [(1, 2)]);
        // sao sheet có ghi chú, sửa, dời dòng
        let (ws, _) = s.sua(1).unwrap();
        assert!(ws.xoa_dong(1, 1).is_err());
        let c = s.sao_sheet(1, "Một").unwrap();
        assert_eq!(s.cac_sheet()[c].ten, "Một1");
        s.xoa_sheet(0).unwrap();
        let b = s.xong().unwrap();
        let mut s = So::mo(&b).unwrap();
        assert_eq!(s.cac_sheet().len(), 2);
        assert_eq!(s.sheet(1).unwrap().gia_tri(1, 2).unwrap(), GiaTri::Nguyen(2));
        assert_eq!(s.sheet(1).unwrap().ghi_chu_cu, [(1, 2)]);
    }

    #[test]
    fn doi_dong() {
        let mut s = So::moi("S").unwrap();
        let (ws, k) = s.sua(0).unwrap();
        for i in 1..=4 {
            ws.them_dong(k, [GiaTri::Nguyen(i), chu("x")]).unwrap();
        }
        ws.cao_dong(2, 30.0);
        ws.xoa_dong(2, 1).unwrap();
        assert_eq!(ws.gia_tri(2, 1).unwrap(), GiaTri::Nguyen(3));
        assert_eq!(ws.dong_cuoi(), 3);
        ws.chen_dong(1, 1).unwrap();
        assert_eq!(ws.gia_tri(1, 1).unwrap(), GiaTri::Rong);
        assert_eq!(ws.gia_tri(4, 1).unwrap(), GiaTri::Nguyen(4));
        ws.doi_kieu(k, 4, 1, &Doi::default().nen("FF0000").dang_so("0.0").canh(Some("left"), None, true))
            .unwrap();
        let mau = ws.kieu(4, 1);
        ws.chep_kieu(k, 4, 2, mau, &[Phan::Nen, Phan::Canh]).unwrap();
        let i = ws.kieu(4, 2).unwrap();
        assert_eq!(
            (k.mau_nen(i).unwrap().as_deref(), k.dang_so(i).unwrap().as_str()),
            (Some("00FF0000"), "General")
        );
        assert!(k.xf(i).unwrap().con("alignment").is_some());
        assert_eq!(ws.kich_thuoc(), "A2:B4");
        let b = s.xong().unwrap();
        // ô nguyên văn cũng dời được
        let mut s = So::mo(&b).unwrap();
        let (ws, k) = s.sua(0).unwrap();
        ws.chen_dong(3, 2).unwrap();
        ws.dat(k, 6, 2, chu("y")).unwrap();
        let b = s.xong().unwrap();
        let mut s = So::mo(&b).unwrap();
        assert_eq!(s.dong_ro(0, 5, true).unwrap()[0], [GiaTri::Nguyen(3), chu("x")]);
        assert_eq!(s.dong_nhanh(0).unwrap(), None); // sheet không có dòng 1
        let ws = s.sheet(0).unwrap();
        assert_eq!(ws.gia_tri(5, 1).unwrap(), GiaTri::Nguyen(3));
        assert_eq!(ws.gia_tri(6, 2).unwrap(), chu("y"));
    }

    /// Sổ một sheet với XML sheet / styles / workbook thay bằng tay.
    fn so_tu(sheet: &str, kieu: Option<&str>, sua_wb: impl Fn(String) -> String) -> Vec<u8> {
        let b = So::moi("S").unwrap().xong().unwrap();
        let mut g = Goi::mo(&b).unwrap();
        let wb = sua_wb(g.doc("xl/workbook.xml").unwrap());
        g.thay("xl/workbook.xml", wb);
        g.thay("xl/worksheets/sheet1.xml", format!("<worksheet xmlns=\"{NS}\">{sheet}</worksheet>"));
        if let Some(k) = kieu {
            g.thay("xl/styles.xml", k);
        }
        g.xong().unwrap()
    }

    const KIEU_XF0_CANH: &str = concat!(
        r#"<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="1"><font/></fonts>"#,
        r#"<fills count="2"><fill/><fill/></fills><borders count="1"><border/></borders><cellXfs count="3">"#,
        r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="center"/></xf>"#,
        r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment textRotation="0"/><protection locked="1"/></xf>"#,
        r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" quotePrefix="1"/></cellXfs></styleSheet>"#
    );

    #[test]
    fn them_dong_nhu_openpyxl() {
        // vùng gộp nằm dưới ô cuối: openpyxl append sau ô đầu vùng gộp, không sau vùng gộp; sửa kiểu ô bị gộp không đẩy dòng
        let b = so_tu(
            r#"<sheetData><row r="2"><c r="A2"><v>1</v></c></row></sheetData><mergeCells count="1"><mergeCell ref="B4:C6"/></mergeCells>"#,
            None,
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let (ws, k) = s.sua(0).unwrap();
        ws.doi_kieu(k, 6, 3, &Doi::default().dang_so("@")).unwrap();
        assert_eq!(ws.them_dong(k, [chu("a")]).unwrap(), 5);
        assert_eq!(ws.them_dong(k, []).unwrap(), 6);
        assert_eq!(ws.them_dong(k, [chu("b")]).unwrap(), 7);
        ws.dat(k, 20, 2, chu("x")).unwrap();
        assert_eq!(ws.them_dong(k, [chu("c")]).unwrap(), 21);
    }

    #[test]
    fn khoa_khung_giu_vung_chon() {
        let b = so_tu(
            r#"<sheetViews><sheetView workbookViewId="0"><selection activeCell="C3" sqref="C3:D4"/></sheetView></sheetViews><sheetData/>"#,
            None,
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let (ws, _) = s.sua(0).unwrap();
        ws.khoa_khung("B2").unwrap();
        let v = ws.khoi("sheetViews").unwrap().chuoi();
        assert!(
            v.contains(r#"<selection activeCell="C3" sqref="C3:D4" pane="bottomRight"/>"#),
            "{v}"
        );
        assert!(v.find("<pane").unwrap() < v.find(r#"pane="topRight""#).unwrap());
        ws.khoa_khung("A1").unwrap();
        assert!(!ws.khoi("sheetViews").unwrap().chuoi().contains("<pane"));
        // khung nhìn không có vùng chọn: openpyxl coi như vùng chọn A1
        let b = so_tu(
            r#"<sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetData/>"#,
            None,
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let (ws, _) = s.sua(0).unwrap();
        ws.khoa_khung("A3").unwrap();
        let v = ws.khoi("sheetViews").unwrap().chuoi();
        assert!(v.contains(r#"<selection activeCell="A1" sqref="A1" pane="bottomLeft"/>"#), "{v}");
    }

    #[test]
    fn o_trong_ghi_khi_kieu_khong_trang() {
        // ô trống kiểu xf 0 có căn lề: openpyxl ghi (has_style); xf 1 trắng (căn lề / bảo vệ mặc định): không ghi; xf 2 quotePrefix: ghi
        let b = so_tu(
            r#"<sheetData><row r="1"><c r="A1"><v>1</v></c><c r="B1" s="1"><v>2</v></c><c r="C1" s="2"><v>3</v></c></row></sheetData>"#,
            Some(KIEU_XF0_CANH),
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let (ws, k) = s.sua(0).unwrap();
        for c in 1..=3 {
            ws.dat(k, 1, c, GiaTri::Rong).unwrap();
        }
        let b = s.xong().unwrap();
        let x = Goi::mo(&b).unwrap().doc("xl/worksheets/sheet1.xml").unwrap();
        assert!(
            x.contains(r#"<c r="A1"/>"#) && !x.contains(r#"r="B1""#) && x.contains(r#"<c r="C1" s="2"/>"#),
            "{x}"
        );
    }

    #[test]
    fn so_workbook_nhu_openpyxl() {
        // không có <calcPr>: openpyxl cũng không ghi; tab đang mở là sheet ẩn: chuyển sang sheet hiện dù không sửa gì
        let bo_calc = |w: String| w.replace(r#"<calcPr calcId="124519" fullCalcOnLoad="1"/>"#, "");
        let b = so_tu("<sheetData/>", None, bo_calc);
        let mut s = So::mo(&b).unwrap();
        s.them_sheet("Ẩn", None).unwrap();
        s.dat_trang_thai(1, "veryHidden").unwrap();
        s.dat_dang_mo(1);
        s.tinh_lai_mac_dinh();
        let b = s.xong().unwrap();
        let s = So::mo(&b).unwrap();
        assert!(!s.wb.chuoi().contains("calcPr"), "{}", s.wb.chuoi());
        let x = So::mo(s.xong().unwrap()).unwrap().wb.chuoi();
        assert!(!x.contains("activeTab"), "{x}");
        let b = so_tu("<sheetData/>", None, |w| w.replace(r#" fullCalcOnLoad="1""#, ""));
        let mut s = So::mo(&b).unwrap();
        s.tinh_lai_mac_dinh();
        assert!(s.wb.chuoi().contains(r#"fullCalcOnLoad="1""#));
    }

    #[test]
    fn dieu_kien_uu_tien_theo_so_quy_tac() {
        let b = so_tu(
            concat!(
                r#"<sheetData/><conditionalFormatting sqref="A1"><cfRule type="top10" priority="7" rank="1"/>"#,
                r#"<cfRule type="top10" priority="9" rank="2"/></conditionalFormatting>"#
            ),
            None,
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let (ws, k) = s.sua(0).unwrap();
        ws.them_dieu_kien(k, "B1:B3", "equal", "1", (None, None)).unwrap();
        let x: String = ws.con.iter().map(The::chuoi).collect();
        assert!(x.contains(r#"priority="3""#), "{x}");
    }

    #[test]
    fn cong_thuc_chung_thieu_toa_do() {
        let b = so_tu(
            concat!(
                r#"<sheetData><row r="1"><c r="A1"><f t="shared" ref="A1:A3" si="0">B1*2</f><v>2</v></c></row>"#,
                r#"<row r="2"><c><f t="shared" si="0"/><v>4</v></c><c r="B2"><f t="shared" si="0"/></c></row></sheetData>"#
            ),
            None,
            |w| w,
        );
        let mut s = So::mo(&b).unwrap();
        let ws = s.sheet(0).unwrap();
        // ô thiếu r: openpyxl dời tới ô None — giữ nguyên công thức gốc
        assert_eq!(ws.gia_tri(2, 1).unwrap(), GiaTri::CongThuc("=B1*2".to_string()));
        assert_eq!(ws.gia_tri(2, 2).unwrap(), GiaTri::CongThuc("=C2*2".to_string()));
        let b = so_tu(
            r#"<sheetData><row r="1"><c><f t="shared" ref="A1:A3" si="0">B1*2</f></c></row></sheetData>"#,
            None,
            |w| w,
        );
        assert!(So::mo(&b).unwrap().sheet(0).is_err());
        let b = so_tu(
            r#"<sheetData><row r="1"><c r="A1"><f t="shared" ref="A1:A3" si="0">A1#</f></c></row><row r="2"><c r="A2"><f t="shared" si="0"/></c></row></sheetData>"#,
            None,
            |w| w,
        );
        assert!(So::mo(&b).unwrap().sheet(0).is_err()); // openpyxl: TokenizerError
    }

    #[test]
    fn file_hong_thi_loi_khong_chet() {
        for x in [
            r#"<sheetData><row r="1048577"><c><v>1</v></c></row></sheetData>"#,
            r#"<sheetData><row r="0"><c><v>1</v></c></row></sheetData>"#,
            r#"<sheetData><row r="2"><c r="XFD2"><v>1</v></c><c><v>2</v></c></row></sheetData>"#,
        ] {
            assert!(So::mo(so_tu(x, None, |w| w)).unwrap().sheet(0).is_err(), "{x}");
        }
        // <dimension> khai cả trang tính: đọc dòng read_only không dựng bảng 17 tỉ ô
        let b = so_tu(
            r#"<dimension ref="A1:XFD1048576"/><sheetData><row r="1048576"><c r="A1048576"><v>1</v></c></row></sheetData>"#,
            None,
            |w| w,
        );
        assert!(So::mo(&b).unwrap().dong_ro(0, 1, true).is_err());
        // gói openpyxl đọc khác: styles / sharedStrings sai không gian tên, .xlsm, r:id sai không gian tên, phần tử lạ trong <sheets>
        let b = So::moi("S").unwrap().xong().unwrap();
        let sua = |ten: &str, f: &dyn Fn(String) -> String| {
            let mut g = Goi::mo(&b).unwrap();
            let x = f(g.doc(ten).unwrap());
            g.thay(ten, x);
            g.xong().unwrap()
        };
        assert!(So::mo(&b).is_ok());
        let ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
        assert!(So::mo(sua("xl/styles.xml", &|x| x.replacen(ns, "khac", 1))).is_err());
        assert!(So::mo(sua(LOAI_GOI, &|x| x.replace("sheet.main+xml", "sheet.macroEnabled.main+xml"))).is_err());
        assert!(So::mo(sua("xl/workbook.xml", &|x| x.replace("xmlns:r=", "xmlns:r=\"khac\" xmlns:q="))).is_err());
        assert!(So::mo(sua("xl/workbook.xml", &|x| x.replace("</sheets>", "<la/></sheets>"))).is_err());
        // XML lồng sâu (file độc): lỗi, không tràn ngăn xếp
        let sau = format!("<extLst>{}{}</extLst>", "<a>".repeat(100_000), "</a>".repeat(100_000));
        assert!(So::mo(so_tu("<sheetData/>", None, |w| w.replace("</workbook>", &format!("{sau}</workbook>")))).is_err());
        assert!(So::mo(so_tu(&format!("<sheetData/>{sau}"), None, |w| w)).unwrap().sheet(0).is_err());
    }

    #[test]
    fn khong_sua_thi_giu_nguyen() {
        let b = So::moi("S").unwrap().xong().unwrap();
        let mut s = So::mo(&b).unwrap();
        s.sheet(0).unwrap();
        assert_eq!(s.xong().unwrap().len(), b.len());
    }
}
