//! Một sheet: bảng ô (ô không đụng tới chép nguyên đoạn XML) + cây của phần còn lại. Cách hiểu ô, vùng gộp, thêm / xóa dòng như openpyxl.

use std::collections::{BTreeMap, HashMap};
use std::fmt::Write;
use std::rc::Rc;

use quick_xml::events::{BytesStart, Event};

use crate::cong_thuc::dich;
use crate::kieu::{Doi, Kieu, Nen, Phan, Phong, VienGop};
use crate::loi::{Kq, loi};
use crate::ngay::la_dang_ngay;
use crate::o::{self, GiaTri, KieuCt, MoiTruong, so_g16};
use crate::toa_do::{CacVung, Vung, ten_o, toa_do};
use crate::xml::{self, KHAI_BAO, Nut, The};

/// Dòng cuối của trang tính Excel.
pub const DONG_TOI_DA: u32 = 1_048_576;

pub const NS: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";

/// Thứ tự con của <worksheet>.
const THU_TU: [&str; 38] = [
    "sheetPr",
    "dimension",
    "sheetViews",
    "sheetFormatPr",
    "cols",
    "sheetData",
    "sheetCalcPr",
    "sheetProtection",
    "protectedRanges",
    "scenarios",
    "autoFilter",
    "sortState",
    "dataConsolidate",
    "customSheetViews",
    "mergeCells",
    "phoneticPr",
    "conditionalFormatting",
    "dataValidations",
    "hyperlinks",
    "printOptions",
    "pageMargins",
    "pageSetup",
    "headerFooter",
    "rowBreaks",
    "colBreaks",
    "customProperties",
    "cellWatches",
    "ignoredErrors",
    "smartTags",
    "drawing",
    "legacyDrawing",
    "legacyDrawingHF",
    "picture",
    "oleObjects",
    "controls",
    "webPublishItems",
    "tableParts",
    "extLst",
];

/// Sheet trắng như openpyxl tạo.
const TRANG: &str = concat!(
    r#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">"#,
    r#"<sheetPr><outlinePr summaryBelow="1" summaryRight="1"/><pageSetUpPr/></sheetPr><dimension ref="A1:A1"/>"#,
    r#"<sheetViews><sheetView workbookViewId="0"><selection activeCell="A1" sqref="A1"/></sheetView></sheetViews>"#,
    r#"<sheetFormatPr baseColWidth="8" defaultRowHeight="15"/><sheetData/>"#,
    r#"<pageMargins left="0.75" right="0.75" top="1" bottom="1" header="0.5" footer="0.5"/></worksheet>"#
);

#[derive(Debug, Clone)]
enum Than {
    /// Nguyên đoạn XML gốc; `doi_cho`: tọa độ trong đoạn không còn đúng (hay không có).
    Goc { tu: u32, den: u32, kieu: usize, doi_cho: bool },
    /// Giá trị mới, kèm giá trị tính sẵn của công thức.
    Moi(GiaTri, Option<GiaTri>),
}

#[derive(Debug, Clone)]
struct O {
    /// None: ô mới tạo, kiểu trắng của openpyxl (không phải xf 0 của file) và không có thuộc tính s.
    kieu: Option<usize>,
    than: Than,
}

#[derive(Debug, Clone, Default)]
struct Hang {
    /// Thuộc tính <row> trừ r, spans.
    tt: Vec<(String, String)>,
    o: Vec<(u32, O)>, // theo cột tăng dần
}

impl Hang {
    fn lay(&self, c: u32) -> Option<&O> {
        self.o.binary_search_by_key(&c, |o| o.0).ok().map(|i| &self.o[i].1)
    }

    fn dat(&mut self, c: u32, o: O) {
        match self.o.binary_search_by_key(&c, |o| o.0) {
            Ok(i) => self.o[i].1 = o,
            Err(i) => self.o.insert(i, (c, o)),
        }
    }
}

/// Vùng kiểm dữ liệu (danh sách chọn…).
#[derive(Debug, Clone)]
pub struct KiemDuLieu {
    pub vung: CacVung,
    pub kieu: Option<String>,
    pub cong_thuc: Option<String>,
}

#[derive(Debug, Clone)]
pub struct Sheet {
    x: Rc<str>,
    goc: The,                 // <worksheet> không kèm con
    pub(crate) con: Vec<The>, // các phần của <worksheet>; <sheetData> rỗng
    hang: BTreeMap<u32, Hang>,
    gop: Vec<Vung>,
    mt: Rc<MoiTruong>,
    pub(crate) loc_moi: bool,
    /// Ghi chú có sẵn trong file (phần comments).
    pub(crate) ghi_chu_cu: Vec<(u32, u32)>,
    /// (hàng, cột, chữ, tác giả) thêm mới.
    ghi_chu: Vec<(u32, u32, String, String)>,
    /// `ws._current_row` của openpyxl: `append` ghi vào dòng sau dòng này.
    dong_them: u32,
}

fn u(x: usize) -> Kq<u32> {
    u32::try_from(x).map_or_else(|_| loi("sheet quá lớn"), Ok)
}

impl Sheet {
    /// Sheet trắng.
    pub(crate) fn trang(mt: Rc<MoiTruong>) -> Kq<Self> {
        Sheet::doc(TRANG, mt)
    }

    pub(crate) fn doc(x: &str, mt: Rc<MoiTruong>) -> Kq<Self> {
        let mut s = Sheet {
            x: Rc::from(x),
            goc: The::default(),
            con: Vec::new(),
            hang: BTreeMap::new(),
            gop: Vec::new(),
            mt,
            loc_moi: false,
            ghi_chu_cu: Vec::new(),
            ghi_chu: Vec::new(),
            dong_them: 0,
        };
        let (a, b) = s.cat(x)?;
        s.goc = xml::cay(&[&x[..a], &x[b..]].concat())?;
        s.con = s.goc.cac().cloned().collect();
        s.goc.con.clear();
        if let Some(g) = s.khoi("mergeCells") {
            s.gop = g.cac().filter_map(|t| t.lay("ref")).map(Vung::doc).collect::<Kq<_>>()?;
        }
        // openpyxl: dòng cuối có ô lúc nạp (chưa tính vùng gộp), rồi ô đầu của vùng gộp chưa có thì tạo bằng ws.cell
        let o = s.hang.iter().rev().find(|(_, h)| !h.o.is_empty()).map_or(0, |(r, _)| *r);
        s.dong_them = s.gop.iter().map(|v| v.hang.0).fold(o, u32::max);
        Ok(s)
    }

    /// Quét các dòng → khoảng byte nội dung <sheetData>.
    fn cat(&mut self, x: &str) -> Kq<(usize, usize)> {
        let mut d = xml::doc(x, 0);
        loop {
            match d.tiep()?.1 {
                Event::Start(e) if e.name().as_ref() == "worksheet" => {
                    if xml::thuoc_tinh(&e, "xmlns")?.as_deref() != Some(NS) {
                        return loi("sheet: không gian tên lạ");
                    }
                    break;
                }
                Event::Text(_) | Event::Comment(_) | Event::PI(_) | Event::Decl(_) => {}
                _ => return loi("sheet: phần tử gốc lạ"),
            }
        }
        let mut trong = None; // vị trí sau <sheetData>
        let (mut h, mut c, mut dau_o, mut k) = (0u32, 0u32, 0usize, 0usize);
        let mut co_r = false;
        let mut chung: Vec<(u32, u32)> = Vec::new(); // ô công thức dùng chung, theo thứ tự trong file
        loop {
            let (dau, e, den) = d.tiep()?;
            match e {
                Event::Eof => return loi("sheet: XML cụt"),
                Event::Empty(e) if trong.is_none() && e.name().as_ref() == "sheetData" => return Ok((den, den)),
                Event::Start(e) if trong.is_none() && e.name().as_ref() == "sheetData" => trong = Some(den),
                Event::End(e) if e.name().as_ref() == "sheetData" => {
                    let Some(a) = trong else { return loi("sheet: XML hỏng") };
                    self.go_cong_thuc_chung(&chung)?;
                    return Ok((a, dau));
                }
                _ if trong.is_none() => {}
                Event::Start(e) => match e.name().as_ref() {
                    "row" => (h, c) = (self.mo_hang(&e, h)?, 0),
                    "c" => ((c, k, co_r), dau_o) = (doc_the_o(&e, h, c)?, dau),
                    "f" if xml::thuoc_tinh(&e, "t")?.as_deref() == Some("shared") => chung.push((h, c)),
                    _ => {}
                },
                Event::Empty(e) => match e.name().as_ref() {
                    "row" => (h, c) = (self.mo_hang(&e, h)?, 0),
                    "c" => {
                        (c, k, co_r) = doc_the_o(&e, h, c)?;
                        self.nap_o(h, c, k, co_r, dau, den)?;
                    }
                    "f" if xml::thuoc_tinh(&e, "t")?.as_deref() == Some("shared") => chung.push((h, c)),
                    _ => {}
                },
                Event::End(e) if e.name().as_ref() == "c" => self.nap_o(h, c, k, co_r, dau_o, den)?,
                _ => {}
            }
        }
    }

    fn mo_hang(&mut self, e: &BytesStart<'_>, truoc: u32) -> Kq<u32> {
        let mut h = truoc + 1;
        let mut tt = Vec::new();
        for a in e.attributes().with_checks(false) {
            let a = a?;
            match a.key.as_ref() {
                "r" => match a.value.parse() {
                    Ok(n) => h = n,
                    Err(_) => return loi("số dòng hỏng"),
                },
                "spans" => {}
                k => tt.push((k.to_string(), xml::thuoc_tinh(e, k)?.unwrap_or_default())),
            }
        }
        if !(1..=DONG_TOI_DA).contains(&h) {
            return loi("số dòng ngoài trang tính");
        }
        let o = self.hang.entry(h).or_default();
        if !tt.is_empty() {
            o.tt = tt;
        }
        Ok(h)
    }

    fn nap_o(&mut self, h: u32, c: u32, kieu: usize, co_r: bool, tu: usize, den: usize) -> Kq<()> {
        let than = Than::Goc {
            tu: u(tu)?,
            den: u(den)?,
            kieu,
            doi_cho: !co_r,
        };
        let kieu = Some(kieu);
        self.hang.entry(h).or_default().dat(c, O { kieu, than });
        Ok(())
    }

    /// Công thức dùng chung → công thức riêng từng ô (openpyxl cũng vậy), giữ giá trị tính sẵn.
    fn go_cong_thuc_chung(&mut self, ds: &[(u32, u32)]) -> Kq<()> {
        let mut goc: HashMap<String, (String, u32, u32)> = HashMap::new();
        for &(h, c) in ds {
            let Some(O {
                kieu,
                than: Than::Goc { tu, den, doi_cho, .. },
            }) = self.o(h, c).cloned()
            else {
                continue;
            };
            let n = o::doc(&self.x[tu as usize..den as usize], &self.mt.chung)?;
            let Some(f) = n.cong_thuc else { continue };
            let KieuCt::Chung { ma, .. } = f.kieu else { continue };
            let chu = format!("={}", f.chu);
            // ô thiếu thuộc tính r: openpyxl dời tới ô None (lệch 0); ô gốc thiếu r thì openpyxl lỗi
            let lech = |a: u32, b: u32| if doi_cho { 0 } else { i64::from(a) - i64::from(b) };
            let chu = match goc.get(&ma) {
                Some((g, h0, c0)) => match dich(g, lech(h, *h0), lech(c, *c0)) {
                    Some(s) => s,
                    None => return loi("công thức dùng chung không dời được"),
                },
                None => {
                    if doi_cho && chu != "=" {
                        return loi("công thức dùng chung: ô gốc thiếu tọa độ");
                    }
                    if chu != "=" {
                        goc.insert(ma, (chu.clone(), h, c));
                    }
                    chu
                }
            };
            let nho = self.mt.gia_tri(n.gia_tri, n.kieu)?;
            let than = Than::Moi(GiaTri::CongThuc(chu), Some(nho));
            self.hang.entry(h).or_default().dat(c, O { kieu, than });
        }
        Ok(())
    }

    fn o(&self, h: u32, c: u32) -> Option<&O> {
        self.hang.get(&h)?.lay(c)
    }

    fn o_mut(&mut self, h: u32, c: u32) -> &mut O {
        let hang = self.hang.entry(h).or_default();
        let i = match hang.o.binary_search_by_key(&c, |o| o.0) {
            Ok(i) => i,
            Err(i) => {
                // ô bị gộp đã có sẵn trong openpyxl (MergedCell): không tính là ô mới
                if h > self.dong_them && !self.gop.iter().any(|v| v.che(h, c)) {
                    self.dong_them = h;
                }
                let moi = O {
                    kieu: None,
                    than: Than::Moi(GiaTri::Rong, None),
                };
                hang.o.insert(i, (c, moi));
                i
            }
        };
        &mut hang.o[i].1
    }

    // ------------------------------------------------------------ đọc
    /// Ô bị gộp vào ô khác.
    pub fn che(&self, h: u32, c: u32) -> bool {
        self.gop.iter().any(|v| v.che(h, c))
    }

    fn gia_tri_o(&self, o: &O, nho: bool) -> Kq<GiaTri> {
        match &o.than {
            Than::Moi(v, n) => Ok(match (v, nho) {
                (GiaTri::CongThuc(_), true) => n.clone().unwrap_or_default(),
                _ => v.clone(),
            }),
            Than::Goc { tu, den, .. } => {
                let x = &self.x[*tu as usize..*den as usize];
                if nho {
                    self.mt.doc_nho(x)
                } else {
                    Ok(self.mt.doc(x)?.unwrap_or(GiaTri::DoiTuong))
                }
            }
        }
    }

    fn gia_tri_(&self, h: u32, c: u32, nho: bool) -> Kq<GiaTri> {
        match self.o(h, c) {
            Some(o) if !self.che(h, c) => self.gia_tri_o(o, nho),
            _ => Ok(GiaTri::Rong),
        }
    }

    /// `ws.cell(h, c).value`: ô công thức cho công thức.
    pub fn gia_tri(&self, h: u32, c: u32) -> Kq<GiaTri> {
        self.gia_tri_(h, c, false)
    }

    /// Giá trị tính sẵn (load_workbook(data_only=True)).
    pub fn gia_tri_nho(&self, h: u32, c: u32) -> Kq<GiaTri> {
        self.gia_tri_(h, c, true)
    }

    /// Mọi ô có trong file của một dòng (trừ ô bị gộp): (cột, giá trị). `nho`: giá trị tính sẵn.
    pub fn o_cua_dong(&self, h: u32, nho: bool) -> Kq<Vec<(u32, GiaTri)>> {
        let Some(hang) = self.hang.get(&h) else { return Ok(Vec::new()) };
        hang.o
            .iter()
            .filter(|(c, _)| !self.che(h, *c))
            .map(|(c, o)| Ok((*c, self.gia_tri_o(o, nho)?)))
            .collect()
    }

    /// Mọi ô có trong sheet (kể cả ô trống có kiểu, ô bị gộp có trong file): (dòng, cột) theo thứ tự.
    pub fn cac_o(&self) -> Vec<(u32, u32)> {
        self.hang.iter().flat_map(|(r, h)| h.o.iter().map(move |(c, _)| (*r, *c))).collect()
    }

    /// Các dòng có ô trong file.
    pub fn cac_dong(&self) -> impl Iterator<Item = u32> {
        self.hang.iter().filter(|(_, h)| !h.o.is_empty()).map(|(r, _)| *r)
    }

    /// Các giá trị từ cột A tới cột `cuoi` của một dòng.
    pub fn dong(&self, h: u32, cuoi: u32, nho: bool) -> Kq<Vec<GiaTri>> {
        let mut ra = vec![GiaTri::Rong; cuoi as usize];
        for (c, v) in self.o_cua_dong(h, nho)? {
            if let Some(o) = ra.get_mut(c as usize - 1) {
                *o = v;
            }
        }
        Ok(ra)
    }

    /// Dòng cuối có ô; 0: sheet trống.
    fn dong_cuoi_(&self) -> u32 {
        let o = self.hang.iter().rev().find(|(_, h)| !h.o.is_empty()).map_or(0, |(r, _)| *r);
        self.gop.iter().map(|v| v.hang.1).fold(o, u32::max)
    }

    /// `ws.max_row`
    pub fn dong_cuoi(&self) -> u32 {
        self.dong_cuoi_().max(1)
    }

    /// `ws.max_column`
    pub fn cot_cuoi(&self) -> u32 {
        let o = self.hang.values().filter_map(|h| h.o.last()).map(|o| o.0);
        o.chain(self.gop.iter().map(|v| v.cot.1)).max().unwrap_or(1)
    }

    /// excel_io.pham_vi_du_lieu: (dòng cuối, cột cuối) có giá trị thật. `nho`: sổ mở data_only.
    pub fn pham_vi_du_lieu(&self, nho: bool) -> Kq<(u32, u32)> {
        let (mut r_max, mut c_max) = (0, 0);
        for (r, h) in &self.hang {
            for (c, o) in &h.o {
                if !self.che(*r, *c) && !self.gia_tri_o(o, nho)?.trong() {
                    r_max = r_max.max(*r);
                    c_max = c_max.max(*c);
                }
            }
        }
        Ok((r_max, c_max))
    }

    /// Số thứ tự kiểu của ô; None: chưa có ô / ô trắng.
    pub fn kieu(&self, h: u32, c: u32) -> Option<usize> {
        self.o(h, c).and_then(|o| o.kieu)
    }

    /// Kiểu ô như openpyxl thấy: ô bị gộp chỉ còn viền của vùng gộp.
    pub fn kieu_thay(&self, k: &mut Kieu, h: u32, c: u32) -> Kq<Option<usize>> {
        match self.gop.iter().find(|v| v.che(h, c)) {
            None => Ok(self.kieu(h, c)),
            Some(v) => {
                let g = self.vien_gop(k, v)?;
                kieu_trong_vung(k, &g, v, h, c)
            }
        }
    }

    pub fn vung_gop(&self) -> &[Vung] {
        &self.gop
    }

    // ------------------------------------------------------------ sửa ô
    /// `ws.cell(h, c).value = v`: giữ kiểu ô; ngày giờ vào ô chưa có định dạng ngày thì đặt định dạng như openpyxl.
    pub fn dat(&mut self, k: &mut Kieu, h: u32, c: u32, v: GiaTri) -> Kq<()> {
        if h == 0 || c == 0 || self.che(h, c) {
            return loi("ô không ghi được (bị gộp)");
        }
        let co = self.kieu(h, c);
        let o = self.o_mut(h, c);
        if let GiaTri::Luc(l) = v
            && !la_dang_ngay(&match co {
                Some(i) => k.dang_so(i)?,
                None => String::new(),
            })
        {
            o.kieu = k.doi_neu(co, &Doi::default().dang_so(l.dang_so()))?;
        }
        o.than = Than::Moi(v, None);
        Ok(())
    }

    /// `ws.cell(h, c)._style = …`
    pub fn dat_kieu(&mut self, h: u32, c: u32, kieu: Option<usize>) {
        self.o_mut(h, c).kieu = kieu;
    }

    /// `ws.cell(h, c).font = …` (các thuộc tính trong `d`).
    pub fn doi_kieu(&mut self, k: &mut Kieu, h: u32, c: u32, d: &Doi) -> Kq<()> {
        let moi = k.doi_neu(self.kieu(h, c), d)?;
        self.dat_kieu(h, c, moi);
        Ok(())
    }

    /// `o.font, o.border… = copy(mau.font)…`: chép các phần kiểu của kiểu `mau` (None: kiểu trắng).
    pub fn chep_kieu(&mut self, k: &mut Kieu, h: u32, c: u32, mau: Option<usize>, phan: &[Phan]) -> Kq<()> {
        let moi = k.chep(self.kieu(h, c), mau, phan)?;
        self.dat_kieu(h, c, Some(moi));
        Ok(())
    }

    /// `ws.append([...])` → số dòng vừa thêm.
    pub fn them_dong(&mut self, k: &mut Kieu, gia_tri: impl IntoIterator<Item = GiaTri>) -> Kq<u32> {
        let h = self.dong_them.saturating_add(1);
        for (c, v) in (1..).zip(gia_tri) {
            self.dat(k, h, c, v)?;
        }
        self.dong_them = h;
        Ok(h)
    }

    /// Chỗ openpyxl dời theo ô mà ở đây không dời: vùng gộp, ghi chú, liên kết từ dòng `tu`.
    fn kiem_doi_dong(&self, tu: u32) -> Kq<()> {
        let lien_ket = self.khoi("hyperlinks").into_iter().flat_map(The::cac);
        for v in lien_ket.filter_map(|t| t.lay("ref")) {
            if Vung::doc(v)?.hang.1 >= tu {
                return loi("dời dòng có liên kết");
            }
        }
        let ghi_chu = self.ghi_chu_cu.iter().copied().chain(self.ghi_chu.iter().map(|g| (g.0, g.1)));
        if ghi_chu.into_iter().any(|g| g.0 >= tu) || self.gop.iter().any(|v| v.hang.1 >= tu) {
            return loi("dời dòng có ghi chú / vùng gộp");
        }
        Ok(())
    }

    /// openpyxl dời dòng thì tạo đủ ô từ dòng `tu` tới dòng cuối: vùng có ô của sheet (<dimension>) tính cả các ô trống đó.
    fn lap_goc(&mut self, tu: u32) {
        let (h, c) = (self.dong_cuoi(), self.cot_cuoi());
        if tu <= h {
            for (h, c) in [(tu, 1), (tu, c), (h, 1), (h, c)] {
                self.o_mut(h, c);
            }
        }
    }

    /// `ws.delete_rows(tu, n)`: ô dời lên, chiều cao dòng / công thức / vùng kiểm giữ chỗ cũ.
    pub fn xoa_dong(&mut self, tu: u32, n: u32) -> Kq<()> {
        self.kiem_doi_dong(tu)?;
        self.lap_goc(tu.saturating_add(n));
        for (r, h) in self.hang.split_off(&tu) {
            if !h.tt.is_empty() {
                self.hang.entry(r).or_default().tt = h.tt;
            }
            if r >= tu.saturating_add(n) {
                let dich = self.hang.entry(r - n).or_default();
                dich.o = h.o;
                dich.danh_dau_doi();
            }
        }
        self.dong_them = self.dong_cuoi_();
        Ok(())
    }

    /// `ws.insert_rows(tu, n)`
    pub fn chen_dong(&mut self, tu: u32, n: u32) -> Kq<()> {
        self.kiem_doi_dong(tu)?;
        self.lap_goc(tu);
        for (r, h) in self.hang.split_off(&tu) {
            if !h.tt.is_empty() {
                self.hang.entry(r).or_default().tt = h.tt;
            }
            let dich = self.hang.entry(r.saturating_add(n)).or_default();
            dich.o = h.o;
            dich.danh_dau_doi();
        }
        self.dong_them = self.dong_cuoi();
        Ok(())
    }

    // ------------------------------------------------------------ vùng gộp
    fn vien_gop(&self, k: &mut Kieu, v: &Vung) -> Kq<VienGop> {
        k.vien_gop(self.kieu(v.hang.0, v.cot.0), self.kieu(v.hang.1, v.cot.1))
    }

    /// `ws.merge_cells`: ô bị gộp mất giá trị và kiểu, chỉ còn viền theo ô đầu.
    pub fn gop(&mut self, k: &mut Kieu, v: Vung) -> Kq<()> {
        let g = self.vien_gop(k, &v)?;
        self.o_mut(v.hang.0, v.cot.0).kieu = g.dau;
        for h in v.hang.0..=v.hang.1 {
            for c in v.cot.0..=v.cot.1 {
                if v.che(h, c) {
                    let kieu = kieu_trong_vung(k, &g, &v, h, c)?;
                    let than = Than::Moi(GiaTri::Rong, None);
                    self.hang.entry(h).or_default().dat(c, O { kieu, than });
                }
            }
        }
        self.gop.push(v);
        let n = self.gop.len().to_string();
        let m = self.khoi_mut("mergeCells");
        m.dat("count", &n);
        m.them(The::voi("mergeCell", &[("ref", &v.to_string())]));
        Ok(())
    }

    // ------------------------------------------------------------ dòng, cột
    /// `ws.row_dimensions[h].height = cao`
    pub fn cao_dong(&mut self, h: u32, cao: f64) {
        let tt = &mut self.hang.entry(h).or_default().tt;
        tt.retain(|(k, _)| k != "ht" && k != "customHeight");
        tt.push(("ht".to_string(), so_g16(cao)));
        tt.push(("customHeight".to_string(), "1".to_string()));
    }

    /// Đổi thuộc tính cột `n`: dải <col> bắt đầu đúng ở cột đó thì cả dải (như openpyxl), dải phủ qua thì tách.
    fn doi_cot(&mut self, n: u32, doi: impl FnOnce(&mut The)) {
        let cols = self.khoi_mut("cols");
        let so = |t: &The, k: &str| t.lay(k).and_then(|x| x.parse::<u32>().ok()).unwrap_or(0);
        let cot = |goc: &The, a: u32, b: u32| {
            let mut t = goc.clone();
            t.dat("min", &a.to_string());
            t.dat("max", &b.to_string());
            t
        };
        let mut moi: Vec<The> = Vec::new();
        let mut nay = None;
        for t in cols.cac() {
            let (a, b) = (so(t, "min"), so(t, "max"));
            if a == n {
                nay = Some(moi.len());
                moi.push(t.clone());
            } else if a < n && b >= n && !cols.cac().any(|t| so(t, "min") == n) {
                nay = Some(moi.len() + 1);
                moi.push(cot(t, a, n - 1));
                moi.push(cot(t, n, n));
                if b > n {
                    moi.push(cot(t, n + 1, b));
                }
            } else {
                moi.push(t.clone());
            }
        }
        let i = nay.unwrap_or_else(|| {
            let i = moi.iter().position(|t| so(t, "min") > n).unwrap_or(moi.len());
            moi.insert(i, cot(&The::moi("col"), n, n));
            i
        });
        if let Some(t) = moi.get_mut(i) {
            doi(t);
        }
        cols.con = moi.into_iter().map(Nut::The).collect();
    }

    /// `ws.column_dimensions[…].width = rong`
    pub fn rong_cot(&mut self, n: u32, rong: f64) {
        self.doi_cot(n, |t| {
            t.dat("width", &so_g16(rong));
            t.dat("customWidth", "1");
        });
    }

    /// `ws.column_dimensions[…].width`
    pub fn rong(&self, n: u32) -> f64 {
        let cols = self.khoi("cols").into_iter().flat_map(The::cac);
        let so = |t: &The, k: &str| t.lay(k).and_then(|x| x.parse::<u32>().ok());
        cols.filter(|t| so(t, "min") == Some(n))
            .find_map(|t| t.lay("width")?.parse().ok())
            .unwrap_or(13.0)
    }

    /// `ws.column_dimensions[…].hidden = True`
    pub fn an_cot(&mut self, n: u32) {
        self.doi_cot(n, |t| {
            if t.lay("width").is_none() {
                t.dat("width", "13");
                t.dat("customWidth", "1");
            }
            t.dat("hidden", "1");
        });
    }

    // ------------------------------------------------------------ phần ngoài ô
    /// Phần `ten` của <worksheet>.
    pub fn khoi(&self, ten: &str) -> Option<&The> {
        self.con.iter().find(|t| t.ten == ten)
    }

    /// Phần `ten` của <worksheet>, chưa có thì tạo đúng chỗ.
    pub fn khoi_mut(&mut self, ten: &str) -> &mut The {
        let i = self.con.iter().position(|t| t.ten == ten);
        let i = i.unwrap_or_else(|| self.chen_khoi(The::moi(ten)));
        &mut self.con[i]
    }

    /// Chèn một phần vào đúng thứ tự → vị trí.
    fn chen_khoi(&mut self, t: The) -> usize {
        let hang = |t: &str| THU_TU.iter().position(|x| *x == t).unwrap_or(THU_TU.len());
        let nay = hang(&t.ten);
        let i = self.con.iter().position(|x| hang(&x.ten) > nay).unwrap_or(self.con.len());
        self.con.insert(i, t);
        i
    }

    pub fn bo_khoi(&mut self, ten: &str) {
        self.con.retain(|t| t.ten != ten);
    }

    /// `ws.freeze_panes = o`.
    pub fn khoa_khung(&mut self, o: &str) -> Kq<()> {
        let Some((h, c)) = toa_do(o) else {
            return loi("ô khóa khung hỏng");
        };
        let sv = self.khoi_mut("sheetViews");
        if sv.con("sheetView").is_none() {
            // SheetView() mặc định của openpyxl: một vùng chọn A1
            let mut v = The::voi("sheetView", &[("workbookViewId", "0")]);
            v.them(The::voi("selection", &[("activeCell", "A1"), ("sqref", "A1")]));
            sv.them(v);
        }
        let Some(v) = sv.con_mut("sheetView") else {
            return loi("sheet thiếu khung nhìn");
        };
        v.con.retain(|n| !matches!(n, Nut::The(t) if t.ten == "pane"));
        if o == "A1" {
            return Ok(());
        }
        // như setter freeze_panes: vùng chọn đầu tiên giữ ô / vùng chọn, đổi khung; các vùng chọn khác giữ nguyên
        // SheetView đọc từ file không có vùng chọn: openpyxl cho một vùng chọn A1 mặc định
        let dau = match v.con.iter().position(|n| matches!(n, Nut::The(t) if t.ten == "selection")) {
            Some(i) => i,
            None => {
                let i = v
                    .con
                    .iter()
                    .position(|n| matches!(n, Nut::The(t) if t.ten != "pane"))
                    .unwrap_or(v.con.len());
                v.con
                    .insert(i, Nut::The(The::voi("selection", &[("activeCell", "A1"), ("sqref", "A1")])));
                i
            }
        };
        let o_khung = match (h > 1, c > 1) {
            (true, true) => "bottomRight",
            (true, false) => "bottomLeft",
            _ => "topRight",
        };
        if let Some(Nut::The(t)) = v.con.get_mut(dau) {
            t.dat("pane", o_khung);
        }
        let mut p = The::moi("pane");
        if c > 1 {
            p.dat("xSplit", &(c - 1).to_string());
        }
        if h > 1 {
            p.dat("ySplit", &(h - 1).to_string());
        }
        for (k, g) in [("topLeftCell", o), ("activePane", o_khung), ("state", "frozen")] {
            p.dat(k, g);
        }
        let mut ds = vec![p];
        if h > 1 && c > 1 {
            ds.push(The::voi("selection", &[("pane", "topRight")]));
            ds.push(The::voi("selection", &[("pane", "bottomLeft")]));
        }
        v.con.splice(dau..dau, ds.into_iter().map(Nut::The));
        Ok(())
    }

    /// `ws.auto_filter.ref = vung`
    pub fn loc(&mut self, vung: &str) {
        self.khoi_mut("autoFilter").dat("ref", vung);
        self.loc_moi = true;
    }

    /// Các vùng kiểm dữ liệu.
    pub fn kiem_du_lieu(&self) -> Kq<Vec<KiemDuLieu>> {
        let ds = self.khoi("dataValidations").into_iter().flat_map(The::cac);
        ds.map(|t| {
            Ok(KiemDuLieu {
                vung: CacVung::doc(t.lay("sqref").unwrap_or(""))?,
                kieu: t.lay("type").filter(|k| *k != "none").map(str::to_string),
                cong_thuc: t.con("formula1").map(The::chu),
            })
        })
        .collect()
    }

    /// Các <dataValidation> để sửa tại chỗ.
    pub fn kiem_du_lieu_mut(&mut self) -> Vec<&mut The> {
        let co = self.con.iter_mut().filter(|t| t.ten == "dataValidations");
        co.flat_map(The::cac_mut).collect()
    }

    /// Thêm vùng kiểm dữ liệu như DataValidation của openpyxl: `tt` là các thuộc tính đặt khác mặc định (allowBlank, showErrorMessage,
    /// errorTitle…).
    pub fn them_kiem(&mut self, vung: &CacVung, kieu: &str, cong_thuc: &str, tt: &[(&str, &str)]) {
        let mut t = The::voi("dataValidation", &[("sqref", &vung.to_string())]);
        for k in ["showDropDown", "showInputMessage", "showErrorMessage", "allowBlank"] {
            t.dat(k, "0");
        }
        for (k, v) in tt {
            t.dat(k, v);
        }
        t.dat("type", kieu);
        t.them(The::chu_trong("formula1", cong_thuc));
        let k = self.khoi_mut("dataValidations");
        k.them(t);
        let n = k.cac().count().to_string();
        k.dat("count", &n);
    }

    /// Định dạng có điều kiện "ô `toan_tu` `cong_thuc`" (CellIsRule).
    pub fn them_dieu_kien(
        &mut self,
        k: &mut Kieu,
        vung: &str,
        toan_tu: &str,
        cong_thuc: &str,
        kieu: (Option<&Phong>, Option<&Nen>),
    ) -> Kq<()> {
        let dxf = k.dxf(kieu.0, kieu.1).to_string();
        // openpyxl: max_priority là SỐ quy tắc đã thêm (kể cả lúc nạp), không phải ưu tiên lớn nhất
        let co = self.con.iter().filter(|t| t.ten == "conditionalFormatting");
        let p = co.flat_map(The::cac).filter(|t| t.ten == "cfRule").count() + 1;
        let p = p.to_string();
        let mut r = The::voi(
            "cfRule",
            &[("type", "cellIs"), ("priority", &p), ("operator", toan_tu), ("dxfId", &dxf)],
        );
        r.them(The::chu_trong("formula", cong_thuc));
        let sqref = CacVung::doc(vung)?.to_string();
        let cung = |t: &The| t.ten == "conditionalFormatting" && t.lay("sqref") == Some(&sqref);
        if let Some(t) = self.con.iter_mut().find(|t| cung(t)) {
            t.them(r);
            return Ok(());
        }
        let mut t = The::voi("conditionalFormatting", &[("sqref", &sqref)]);
        t.them(r);
        self.chen_khoi(t);
        Ok(())
    }

    /// `cell.comment = Comment(chu, tac_gia)`
    pub fn them_ghi_chu(&mut self, h: u32, c: u32, chu: &str, tac_gia: &str) -> Kq<()> {
        if h == 0 || c == 0 {
            return loi("ô ghi chú hỏng");
        }
        if self.khoi("legacyDrawing").is_some() {
            return loi("thêm ghi chú vào sheet đã có ghi chú");
        }
        self.ghi_chu.retain(|g| (g.0, g.1) != (h, c));
        self.ghi_chu.push((h, c, chu.to_string(), tac_gia.to_string()));
        Ok(())
    }

    /// Lấy phần comments (XML) + hình ghi chú (VML) của các ghi chú thêm mới, dựng sẵn để sổ
    /// ghi vào gói; `None` khi không có ghi chú mới. Lấy một lần: sheet không còn ghi chú chờ ghi.
    pub(crate) fn lay_phan_ghi_chu(&mut self) -> Option<(String, String)> {
        if self.ghi_chu.is_empty() {
            return None;
        }
        let ds = std::mem::take(&mut self.ghi_chu);
        Some((ghi_chu_xml(&ds), ghi_chu_vml(&ds)))
    }

    /// Thuộc tính <pageSetup> (orientation, fitToWidth…).
    pub fn trang_in(&mut self, tt: &[(&str, &str)]) {
        let t = self.khoi_mut("pageSetup");
        for (k, v) in tt {
            t.dat(k, v);
        }
    }

    /// `ws.sheet_properties.pageSetUpPr.fitToPage = True`
    pub fn vua_trang(&mut self) {
        let t = self.khoi_mut("sheetPr");
        if t.con("pageSetUpPr").is_none() {
            t.them(The::moi("pageSetUpPr"));
        }
        if let Some(p) = t.con_mut("pageSetUpPr") {
            p.dat("fitToPage", "1");
        }
    }

    /// `wb.copy_worksheet`: giữ ô, cột, vùng gộp, lề, khổ in, liên kết; bỏ định dạng có điều kiện, danh sách chọn, khung nhìn, ảnh. Liên
    /// kết và ghi chú nằm ở phần khác của gói: So chép tiếp.
    pub(crate) fn sao(&self) -> Sheet {
        const GIU: [&str; 11] = [
            "sheetPr",
            "dimension",
            "sheetViews",
            "sheetFormatPr",
            "cols",
            "sheetData",
            "mergeCells",
            "hyperlinks",
            "printOptions",
            "pageMargins",
            "pageSetup",
        ];
        let mut s = self.clone();
        s.loc_moi = false;
        s.dong_them = self.dong_cuoi_(); // copy_worksheet tạo lại mọi ô, kể cả ô bị gộp
        s.con.retain(|t| GIU.contains(&t.ten.as_str()));
        let mut v = The::voi("sheetView", &[("workbookViewId", "0")]);
        v.them(The::voi("selection", &[("activeCell", "A1"), ("sqref", "A1")]));
        s.khoi_mut("sheetViews").con = vec![Nut::The(v)];
        for p in s.con.iter_mut().filter(|t| t.ten == "pageSetup") {
            p.tt.retain(|(k, _)| !k.ends_with(":id"));
        }
        s
    }

    /// `ws.dimensions`: vùng có ô "A1:BJ40".
    pub fn kich_thuoc(&self) -> String {
        let hang = self.hang.iter().filter(|(_, h)| !h.o.is_empty());
        let dau_h = hang.clone().map(|(r, _)| *r).chain(self.gop.iter().map(|v| v.hang.0)).min();
        let dau_c = hang.flat_map(|(_, h)| h.o.first()).map(|o| o.0);
        let dau_c = dau_c.chain(self.gop.iter().map(|v| v.cot.0)).min();
        format!(
            "{}:{}",
            ten_o(dau_h.unwrap_or(1), dau_c.unwrap_or(1)),
            ten_o(self.dong_cuoi(), self.cot_cuoi())
        )
    }

    /// XML của sheet. `trang(i)`: kiểu `i` là kiểu trắng của openpyxl (ô trống kiểu đó không ghi).
    pub(crate) fn xong(&self, trang: &dyn Fn(usize) -> bool) -> Kq<String> {
        let mut g = self.goc.clone();
        g.con = self.con.iter().cloned().map(Nut::The).collect();
        if let Some(d) = g.con_mut("dimension") {
            d.dat("ref", &self.kich_thuoc());
        }
        let mut x = String::with_capacity(self.x.len() + self.x.len() / 8 + 256);
        for (r, h) in &self.hang {
            if h.o.is_empty() && h.tt.is_empty() {
                continue;
            }
            let _ = write!(x, "<row r=\"{r}\"");
            for (k, v) in &h.tt {
                let _ = write!(x, " {k}=\"");
                xml::thoat_vao(v, true, &mut x);
                x.push('"');
            }
            x.push('>');
            for (c, o) in &h.o {
                match &o.than {
                    Than::Goc { tu, den, kieu, doi_cho } => {
                        let goc = &self.x[*tu as usize..*den as usize];
                        if *doi_cho || Some(*kieu) != o.kieu {
                            o::doi_the(&mut x, goc, &ten_o(*r, *c), o.kieu.unwrap_or(0))?;
                        } else {
                            x.push_str(goc);
                        }
                    }
                    // như openpyxl: ô không giá trị, không kiểu thì không ghi
                    Than::Moi(GiaTri::Rong, _) if o.kieu.is_none_or(trang) => {}
                    Than::Moi(v, nho) => o::ghi(&mut x, &ten_o(*r, *c), o.kieu.unwrap_or(0), v, nho.as_ref(), self.mt.moc),
                }
            }
            x.push_str("</row>");
        }
        if let Some(d) = g.con_mut("sheetData") {
            d.con = vec![Nut::Tho(x)];
        }
        let mut ra = String::from(KHAI_BAO);
        g.ghi(&mut ra);
        Ok(ra)
    }

    /// Thuộc tính <row> có sẵn của dòng `h` (chiều cao…) giữ; bỏ mọi ô từ dòng `tu` (delete_rows tới cuối sheet).
    pub fn bo_dong_tu(&mut self, tu: u32) -> Kq<()> {
        let n = self.dong_cuoi().saturating_sub(tu).saturating_add(1);
        if self.dong_cuoi() >= tu { self.xoa_dong(tu, n) } else { Ok(()) }
    }
}

fn ghi_chu_xml(ds: &[(u32, u32, String, String)]) -> String {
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
        let o = ten_o(*h, *c);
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
fn ghi_chu_vml(ds: &[(u32, u32, String, String)]) -> String {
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

impl Hang {
    fn danh_dau_doi(&mut self) {
        for (_, o) in &mut self.o {
            if let Than::Goc { doi_cho, .. } = &mut o.than {
                *doi_cho = true;
            }
        }
    }
}

/// Kiểu ô bị gộp (h, c) của vùng `v`.
fn kieu_trong_vung(k: &mut Kieu, g: &VienGop, v: &Vung, h: u32, c: u32) -> Kq<Option<usize>> {
    k.kieu_gop(g, [h == v.hang.0, c == v.cot.0, c == v.cot.1, h == v.hang.1])
}

/// <c>: (cột, kiểu, có thuộc tính r).
fn doc_the_o(e: &BytesStart<'_>, h: u32, truoc: u32) -> Kq<(u32, usize, bool)> {
    let (mut c, mut kieu, mut co_r) = (truoc + 1, 0, false);
    for a in e.attributes().with_checks(false) {
        let a = a?;
        match a.key.as_ref() {
            "r" => match toa_do(&a.value) {
                Some((r, cot)) if r == h => (c, co_r) = (cot, true),
                _ => return loi("tọa độ ô không khớp dòng"),
            },
            "s" => match a.value.parse() {
                Ok(k) => kieu = k,
                Err(_) => return loi("kiểu ô hỏng"),
            },
            _ => {}
        }
    }
    if c > 16_384 {
        return loi("cột ngoài trang tính");
    }
    Ok((c, kieu, co_r))
}
