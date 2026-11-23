//! styles.xml: thêm phông, nền, viền, dạng số và các xf (kiểu ô) dùng chúng. Phần có sẵn giữ nguyên từng byte, phần thêm nối vào cuối
//! mỗi danh sách, không sinh trùng. Kiểu ô là số thứ tự trong cellXfs; 0 = ô không có thuộc tính s.

use std::collections::HashMap;
use std::ops::Range;

use quick_xml::events::Event;

use crate::loi::{Kq, loi};
use crate::ngay::{la_dang_khoang, la_dang_ngay};
use crate::o::LoaiSo;
use crate::xml::{self, The};

/// Thứ tự con của <styleSheet>; chỉ những danh sách có thể thêm.
const PHAN: [&str; 6] = ["numFmts", "fonts", "fills", "borders", "cellXfs", "dxfs"];
const SAU_DXFS: [&str; 3] = ["tableStyles", "colors", "extLst"];
const XF_TRANG: &str = r#"<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>"#;

/// (mã, dạng số) có sẵn như openpyxl BUILTIN_FORMATS.
const DANG_SAN: [(u32, &str); 36] = [
    (0, "General"),
    (1, "0"),
    (2, "0.00"),
    (3, "#,##0"),
    (4, "#,##0.00"),
    (5, r##""$"#,##0_);("$"#,##0)"##),
    (6, r##""$"#,##0_);[Red]("$"#,##0)"##),
    (7, r##""$"#,##0.00_);("$"#,##0.00)"##),
    (8, r##""$"#,##0.00_);[Red]("$"#,##0.00)"##),
    (9, "0%"),
    (10, "0.00%"),
    (11, "0.00E+00"),
    (12, "# ?/?"),
    (13, "# ??/??"),
    (14, "mm-dd-yy"),
    (15, "d-mmm-yy"),
    (16, "d-mmm"),
    (17, "mmm-yy"),
    (18, "h:mm AM/PM"),
    (19, "h:mm:ss AM/PM"),
    (20, "h:mm"),
    (21, "h:mm:ss"),
    (22, "m/d/yy h:mm"),
    (37, "#,##0_);(#,##0)"),
    (38, "#,##0_);[Red](#,##0)"),
    (39, "#,##0.00_);(#,##0.00)"),
    (40, "#,##0.00_);[Red](#,##0.00)"),
    (41, r#"_(* #,##0_);_(* \(#,##0\);_(* "-"_);_(@_)"#),
    (42, r#"_("$"* #,##0_);_("$"* \(#,##0\);_("$"* "-"_);_(@_)"#),
    (43, r#"_(* #,##0.00_);_(* \(#,##0.00\);_(* "-"??_);_(@_)"#),
    (44, r#"_("$"* #,##0.00_)_("$"* \(#,##0.00\)_("$"* "-"??_)_(@_)"#),
    (45, "mm:ss"),
    (46, "[h]:mm:ss"),
    (47, "mmss.0"),
    (48, "##0.0E+0"),
    (49, "@"),
];

/// Màu ARGB như openpyxl: 6 chữ số thì thêm "00" ở đầu.
fn argb(m: &str) -> String {
    if m.len() == 6 { format!("00{m}") } else { m.to_string() }
}

/// Phông mới: phần không đặt thì để trống (như openpyxl Font).
#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Phong {
    pub ten: Option<&'static str>,
    /// Cỡ, viết như trong file ("12", "10.5").
    pub co: Option<&'static str>,
    pub dam: bool,
    pub mau: Option<&'static str>,
}

impl Phong {
    pub fn the(&self) -> The {
        let mut f = The::moi("font");
        let mut them = |ten: &str, k: &str, v: Option<&str>| {
            if let Some(v) = v {
                f.them(The::voi(ten, &[(k, v)]));
            }
        };
        them("name", "val", self.ten);
        them("b", "val", self.dam.then_some("1"));
        them("color", "rgb", self.mau.map(argb).as_deref());
        them("sz", "val", self.co);
        f
    }
}

/// Nền một màu.
#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Nen {
    pub mau: &'static str,
    /// bgColor (PatternFill(start_color, end_color)).
    pub mau_sau: Option<&'static str>,
}

impl Nen {
    pub fn the(&self) -> The {
        let mut p = The::voi("patternFill", &[("patternType", "solid")]);
        p.them(The::voi("fgColor", &[("rgb", &argb(self.mau))]));
        if let Some(m) = self.mau_sau {
            p.them(The::voi("bgColor", &[("rgb", &argb(m))]));
        }
        let mut f = The::moi("fill");
        f.them(p);
        f
    }
}

/// Bốn cạnh cùng một nét.
#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Vien {
    pub net: &'static str,
    pub mau: Option<&'static str>,
}

impl Vien {
    fn the(&self) -> The {
        let mut v = The::moi("border");
        for c in ["left", "right", "top", "bottom"] {
            let mut t = The::voi(c, &[("style", self.net)]);
            if let Some(m) = self.mau {
                t.them(The::voi("color", &[("rgb", &argb(m))]));
            }
            v.them(t);
        }
        v
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Canh {
    pub ngang: Option<&'static str>,
    pub doc: Option<&'static str>,
    pub xuong_dong: bool,
}

impl Canh {
    fn the(&self) -> The {
        let mut t = The::moi("alignment");
        for (k, v) in [
            ("horizontal", self.ngang),
            ("vertical", self.doc),
            ("wrapText", self.xuong_dong.then_some("1")),
        ] {
            if let Some(v) = v {
                t.dat(k, v);
            }
        }
        t
    }
}

/// Phần kiểu chép được từ ô khác.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Phan {
    Phong,
    Nen,
    Vien,
    Canh,
    DangSo,
}

/// Phần tử mới, hay số thứ tự phần tử có sẵn trong danh sách.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum Cua<T> {
    Moi(T),
    So(usize),
}

/// Các thuộc tính kiểu phải đổi (None: giữ).
#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Doi {
    pub nen: Option<Cua<Nen>>,
    pub phong: Option<Cua<Phong>>,
    pub vien: Option<Cua<Vien>>,
    pub canh: Option<Canh>,
    pub dang_so: Option<String>,
}

impl Doi {
    pub fn phong(mut self, p: Phong) -> Self {
        self.phong = Some(Cua::Moi(p));
        self
    }

    pub fn nen(mut self, mau: &'static str) -> Self {
        self.nen = Some(Cua::Moi(Nen { mau, mau_sau: None }));
        self
    }

    /// Viền bốn cạnh, không đặt màu.
    pub fn vien(mut self, net: &'static str) -> Self {
        self.vien = Some(Cua::Moi(Vien { net, mau: None }));
        self
    }

    pub fn canh(mut self, ngang: Option<&'static str>, doc: Option<&'static str>, xuong_dong: bool) -> Self {
        self.canh = Some(Canh { ngang, doc, xuong_dong });
        self
    }

    pub fn dang_so(mut self, ma: &str) -> Self {
        self.dang_so = Some(ma.to_string());
        self
    }
}

/// Một danh sách con của styleSheet.
#[derive(Debug, Default)]
struct DanhSach {
    /// Thẻ mở, hay cả thẻ tự đóng.
    the: Range<usize>,
    the_moi: String, // thẻ mở không có count, chưa đóng '>'
    tu_dong: bool,
    dong: usize, // vị trí thẻ đóng: chèn phần tử mới ở đây
    con: Vec<Range<usize>>,
    them: Vec<String>,
}

#[derive(Debug)]
pub struct Kieu {
    x: String,
    phan: HashMap<&'static str, DanhSach>,
    /// Vị trí chèn danh sách chưa có.
    cho: HashMap<&'static str, usize>,
    dang: HashMap<u32, String>, // numFmts
    nho: HashMap<(Option<usize>, Doi), usize>,
    nho_dang: HashMap<usize, usize>,
}

impl Kieu {
    pub fn doc(x: String) -> Kq<Self> {
        let mut k = Kieu {
            x: String::new(),
            phan: HashMap::new(),
            cho: HashMap::new(),
            dang: HashMap::new(),
            nho: HashMap::new(),
            nho_dang: HashMap::new(),
        };
        k.cat(&x)?;
        for t in ["fonts", "fills", "cellXfs"] {
            if !k.phan.contains_key(t) {
                return loi(format!("styles.xml thiếu <{t}>"));
            }
        }
        k.x = x;
        for i in 0..k.so("numFmts") {
            let t = k.phan_tu("numFmts", i)?;
            if let (Some(Ok(id)), Some(ma)) = (t.lay("numFmtId").map(str::parse), t.lay("formatCode")) {
                k.dang.insert(id, ma.to_string());
            }
        }
        k.kiem_danh_sach()?;
        Ok(k)
    }

    fn cat(&mut self, x: &str) -> Kq<()> {
        let mut d = xml::doc(x, 0);
        let mut sau = 0usize; // độ sâu: 1 = trong styleSheet
        let mut dang: Option<(&'static str, DanhSach)> = None;
        let mut dau_con = 0;
        let mut da_qua = 0; // số danh sách của PHAN đã đứng trước
        loop {
            let (dau, e, den) = d.tiep()?;
            match e {
                Event::Eof => return Ok(()),
                Event::Start(e) | Event::Empty(e) if sau == 0 && e.name().as_ref() != "styleSheet" => {
                    return loi("styles.xml: phần tử gốc lạ");
                }
                Event::Start(e) => {
                    if sau == 1 {
                        self.cho_chen(e.name().as_ref(), dau, &mut da_qua);
                        if let Some(t) = PHAN.into_iter().find(|t| *t == e.name().as_ref()) {
                            dang = Some((
                                t,
                                DanhSach {
                                    the: dau..den,
                                    the_moi: xml::the_moi(&e, &[("count", None)], false)?.trim_end_matches('>').to_string(),
                                    ..DanhSach::default()
                                },
                            ));
                        }
                    }
                    if sau == 2 {
                        dau_con = dau;
                    }
                    sau += 1;
                }
                Event::Empty(e) => {
                    if sau == 1 {
                        self.cho_chen(e.name().as_ref(), dau, &mut da_qua);
                        if let Some(t) = PHAN.into_iter().find(|t| *t == e.name().as_ref()) {
                            let moi = xml::the_moi(&e, &[("count", None)], false)?;
                            self.phan.insert(
                                t,
                                DanhSach {
                                    the: dau..den,
                                    the_moi: moi.trim_end_matches('>').to_string(),
                                    tu_dong: true,
                                    ..DanhSach::default()
                                },
                            );
                        }
                    }
                    if sau == 2
                        && let Some((_, p)) = &mut dang
                    {
                        p.con.push(dau..den);
                    }
                }
                Event::End(_) => {
                    let Some(s) = sau.checked_sub(1) else {
                        return loi("styles.xml: thẻ đóng thừa");
                    };
                    sau = s;
                    if sau == 2
                        && let Some((_, p)) = &mut dang
                    {
                        p.con.push(dau_con..den);
                    }
                    if sau == 1
                        && let Some((t, mut p)) = dang.take()
                    {
                        p.dong = dau;
                        self.phan.insert(t, p);
                    }
                    if sau == 0 {
                        for t in &PHAN[da_qua..] {
                            self.cho.insert(t, dau);
                        }
                        da_qua = PHAN.len();
                    }
                }
                _ => {}
            }
        }
    }

    /// openpyxl bỏ phần tử con lạ của <numFmts> / <fonts> / <fills> / <borders> / <cellXfs> (chỉ số sau đó lệch đi) và đọc fontId
    /// "1_0" là 10: chỉ nhận danh sách đúng tên, chỉ số phông / nền / viền trong bảng, dạng số tự đặt (≥ 164) phải có trong <numFmts>
    /// (không thì nơi gọi dùng bản Python).
    fn kiem_danh_sach(&self) -> Kq<()> {
        let mut so = HashMap::new();
        for (ds, ten) in [
            ("numFmts", "numFmt"),
            ("fonts", "font"),
            ("fills", "fill"),
            ("borders", "border"),
            ("cellXfs", "xf"),
        ] {
            let Some(p) = self.phan.get(ds) else { continue };
            for r in &p.con {
                let la = |e: &quick_xml::events::BytesStart<'_>| e.name().as_ref() == ten;
                if !matches!(xml::doc(&self.x[r.clone()], 0).tiep()?.1, Event::Start(e) | Event::Empty(e) if la(&e)) {
                    return loi(format!("styles.xml: <{ten}> lạ"));
                }
            }
            so.insert(ds, p.con.len());
        }
        for i in 0..self.so("cellXfs") {
            let xf = self.xf(i)?;
            for (k, ds) in [("fontId", "fonts"), ("fillId", "fills"), ("borderId", "borders")] {
                if let Some(v) = xf.lay(k)
                    && v.parse::<usize>().ok().is_none_or(|v| v >= so.get(ds).copied().unwrap_or(0))
                {
                    return loi(format!("styles.xml: {k} ngoài bảng"));
                }
            }
            if let Some(v) = xf.lay("numFmtId") {
                match v.parse::<u32>() {
                    Ok(id) if id < 164 || self.dang.contains_key(&id) => {}
                    _ => return loi("styles.xml: numFmtId ngoài bảng"),
                }
            }
        }
        Ok(())
    }

    /// Gặp phần tử `ten` ở vị trí `dau`: các danh sách phải đứng trước nó mà chưa thấy thì chèn ở đây.
    fn cho_chen(&mut self, ten: &str, dau: usize, da_qua: &mut usize) {
        let i = match PHAN.iter().position(|t| *t == ten) {
            Some(i) => i,
            None if SAU_DXFS.contains(&ten) => PHAN.len(),
            None => return,
        };
        while *da_qua < i {
            self.cho.insert(PHAN[*da_qua], dau);
            *da_qua += 1;
        }
        *da_qua = (*da_qua).max(i + 1).min(PHAN.len());
    }

    fn so(&self, ten: &str) -> usize {
        self.phan.get(ten).map_or(0, |p| p.con.len() + p.them.len())
    }

    /// Số kiểu ô có trong bảng.
    pub fn so_xf(&self) -> usize {
        self.so("cellXfs")
    }

    fn phan_tu(&self, ten: &str, i: usize) -> Kq<The> {
        let p = self.phan.get(ten);
        let x = p.and_then(|p| match p.con.get(i) {
            Some(r) => Some(&self.x[r.clone()]),
            None => p.them.get(i.checked_sub(p.con.len())?).map(String::as_str),
        });
        match x {
            Some(x) => xml::cay(x),
            None => loi(format!("styles.xml: {ten} thiếu phần tử")),
        }
    }

    fn them(&mut self, ten: &'static str, t: &The) -> usize {
        let p = self.phan.entry(ten).or_insert_with(|| DanhSach {
            the_moi: format!("<{ten}"),
            ..DanhSach::default()
        });
        let x = t.chuoi();
        let so = p.con.len();
        if let Some(i) = p.them.iter().position(|t| *t == x) {
            return so + i;
        }
        p.them.push(x);
        so + p.them.len() - 1
    }

    /// <xf> của kiểu `i`.
    pub fn xf(&self, i: usize) -> Kq<The> {
        self.phan_tu("cellXfs", i)
    }

    fn so_cua(&self, i: usize, k: &str) -> Kq<usize> {
        Ok(self.xf(i)?.lay(k).and_then(|v| v.parse().ok()).unwrap_or(0))
    }

    /// numFmtId và mã tự đặt (nếu có) của kiểu `i`.
    pub fn ma_dang(&self, i: usize) -> Kq<(u32, Option<&str>)> {
        let id = u32::try_from(self.so_cua(i, "numFmtId")?).unwrap_or(0);
        Ok((id, self.dang.get(&id).map(String::as_str)))
    }

    /// `cell.number_format`
    pub fn dang_so(&self, i: usize) -> Kq<String> {
        let (id, ma) = self.ma_dang(i)?;
        Ok(match ma {
            Some(m) => m.to_string(),
            None => DANG_SAN.iter().find(|d| d.0 == id).map_or("General", |d| d.1).to_string(),
        })
    }

    /// Kiểu `i` là số, ngày hay khoảng thời gian (openpyxl: date_formats, timedelta_formats).
    pub fn loai_so(&self, i: usize) -> Kq<LoaiSo> {
        let m = self.dang_so(i)?;
        Ok(if !la_dang_ngay(&m) {
            LoaiSo::So
        } else if la_dang_khoang(&m) {
            LoaiSo::Khoang
        } else {
            LoaiSo::Ngay
        })
    }

    /// Kiểu `i` là kiểu trắng theo openpyxl (`not cell.has_style`): mọi chỉ số 0, căn lề / bảo vệ (nếu có) bằng mặc định. Ô trống kiểu
    /// trắng openpyxl không ghi ra file.
    pub fn la_trang(&self, i: usize) -> Kq<bool> {
        let xf = self.xf(i)?;
        let so = |k: &str| xf.lay(k).is_none_or(|v| v.trim() == "0");
        let dung = |k: &str| xf.lay(k).is_some_and(|v| matches!(v, "1" | "true"));
        let (id, ma) = self.ma_dang(i)?;
        let dang_0 = match ma {
            Some(m) => m == "General",
            None => id == 0,
        };
        let so_hoa = |v: &str| match v.trim() {
            "true" => Some(1.0),
            "false" => Some(0.0),
            v => v.parse::<f64>().ok(),
        };
        let mac_dinh = |t: &str, cho: &[(&str, f64)]| {
            xf.con(t).is_none_or(|a| {
                a.tt.iter()
                    .all(|(k, v)| cho.iter().any(|(ck, cv)| ck == k && so_hoa(v) == Some(*cv)))
            })
        };
        Ok(["fontId", "fillId", "borderId", "xfId"].into_iter().all(so)
            && dang_0
            && !dung("pivotButton")
            && !dung("quotePrefix")
            && mac_dinh(
                "alignment",
                &[
                    ("textRotation", 0.0),
                    ("indent", 0.0),
                    ("relativeIndent", 0.0),
                    ("readingOrder", 0.0),
                ],
            )
            && mac_dinh("protection", &[("locked", 1.0), ("hidden", 0.0)]))
    }

    /// `cell.fill.fgColor.rgb` của nền có kiểu; None: không có / màu theo theme.
    pub fn mau_nen(&self, i: usize) -> Kq<Option<String>> {
        let f = self.phan_tu("fills", self.so_cua(i, "fillId")?)?;
        let p = f.con("patternFill");
        Ok(p.and_then(|p| p.con("fgColor")).and_then(|c| c.lay("rgb")).map(str::to_string))
    }

    fn vien_cua(&self, i: usize) -> Kq<usize> {
        self.so_cua(i, "borderId")
    }

    fn id_dang(&mut self, ma: &str) -> u32 {
        if let Some(d) = DANG_SAN.iter().find(|d| d.1 == ma) {
            return d.0;
        }
        if let Some(id) = self.dang.iter().filter(|(_, m)| *m == ma).map(|(id, _)| *id).min() {
            return id;
        }
        let id = self.dang.keys().max().copied().unwrap_or(163).max(163) + 1;
        self.dang.insert(id, ma.to_string());
        let s = id.to_string();
        self.them("numFmts", &The::voi("numFmt", &[("numFmtId", &s), ("formatCode", ma)]));
        id
    }

    /// Kiểu = kiểu `goc` (None: ô mới tạo, kiểu trắng — không phải xf 0) + các thay đổi, như `o.fill = …`, `o.font = …` của openpyxl.
    pub fn doi(&mut self, goc: Option<usize>, d: &Doi) -> Kq<usize> {
        if *d == Doi::default() {
            return Ok(goc.unwrap_or(0));
        }
        if let Some(i) = self.nho.get(&(goc, d.clone())) {
            return Ok(*i);
        }
        let mut xf = match goc {
            None => xml::cay(XF_TRANG)?,
            Some(i) => self.xf(i)?,
        };
        let mut dat = |k: &str, ap: &str, i: usize| {
            xf.dat(k, &i.to_string());
            xf.dat(ap, "1");
        };
        if let Some(n) = &d.nen {
            let i = match n {
                Cua::So(i) => *i,
                Cua::Moi(n) => self.them("fills", &n.the()),
            };
            dat("fillId", "applyFill", i);
        }
        if let Some(p) = &d.phong {
            let i = match p {
                Cua::So(i) => *i,
                Cua::Moi(p) => self.them("fonts", &p.the()),
            };
            dat("fontId", "applyFont", i);
        }
        if let Some(v) = &d.vien {
            let i = match v {
                Cua::So(i) => *i,
                Cua::Moi(v) => self.them("borders", &v.the()),
            };
            dat("borderId", "applyBorder", i);
        }
        if let Some(m) = &d.dang_so {
            let i = self.id_dang(m);
            dat("numFmtId", "applyNumberFormat", i as usize);
        }
        if let Some(c) = &d.canh {
            xf.bo_con("alignment");
            let t = c.the();
            if t.tt.is_empty() {
                xf.bo("applyAlignment");
            } else {
                xf.dat("applyAlignment", "1");
                xf.con.insert(0, xml::Nut::The(t));
            }
        }
        let i = self.them("cellXfs", &xf);
        self.nho.insert((goc, d.clone()), i);
        Ok(i)
    }

    /// Phần tử thứ `i` của danh sách `ten` ("fonts", "fills", "borders") — để đọc kiểu ô như openpyxl.
    pub fn phan(&self, ten: &str, i: usize) -> Kq<The> {
        self.phan_tu(ten, i)
    }

    /// Kiểu = `goc` (None: ô mới tạo) với các thành phần thay NGUYÊN bằng phần tử cho sẵn, như `cell.font = Font(…)`, `cell.fill = …`,
    /// `cell.border = …`, `cell.number_format = …`, `cell.alignment = …` của openpyxl. `canh`: `Some(None)` = Alignment() mặc định.
    pub fn thay(
        &mut self,
        goc: Option<usize>,
        phong: Option<&The>,
        nen: Option<&The>,
        vien: Option<&The>,
        dang_so: Option<&str>,
        canh: Option<Option<&The>>,
    ) -> Kq<usize> {
        let mut xf = match goc {
            None => xml::cay(XF_TRANG)?,
            Some(i) => self.xf(i)?,
        };
        for (ten, k, ap, t) in [
            ("fonts", "fontId", "applyFont", phong),
            ("fills", "fillId", "applyFill", nen),
            ("borders", "borderId", "applyBorder", vien),
        ] {
            if let Some(t) = t {
                let i = self.them(ten, t);
                xf.dat(k, &i.to_string());
                xf.dat(ap, "1");
            }
        }
        if let Some(m) = dang_so {
            let i = self.id_dang(m);
            xf.dat("numFmtId", &i.to_string());
            xf.dat("applyNumberFormat", "1");
        }
        if let Some(c) = canh {
            xf.bo_con("alignment");
            match c.filter(|t| !t.tt.is_empty()) {
                None => xf.bo("applyAlignment"),
                Some(t) => {
                    xf.dat("applyAlignment", "1");
                    xf.con.insert(0, xml::Nut::The(t.clone()));
                }
            }
        }
        Ok(self.them("cellXfs", &xf))
    }

    /// Như `doi`; không có gì phải đổi thì giữ `goc`.
    pub fn doi_neu(&mut self, goc: Option<usize>, d: &Doi) -> Kq<Option<usize>> {
        if *d == Doi::default() {
            return Ok(goc);
        }
        self.doi(goc, d).map(Some)
    }

    /// Kiểu `goc` với các phần chép từ kiểu `mau` (None: kiểu trắng), như `o.font = copy(mau.font)` của openpyxl.
    pub fn chep(&mut self, goc: Option<usize>, mau: Option<usize>, phan: &[Phan]) -> Kq<usize> {
        let lay = |i: Option<usize>| match i {
            Some(i) => self.xf(i),
            None => xml::cay(XF_TRANG),
        };
        let (mut xf, mau) = (lay(goc)?, lay(mau)?);
        for p in phan {
            let (k, ap) = match p {
                Phan::Phong => ("fontId", "applyFont"),
                Phan::Nen => ("fillId", "applyFill"),
                Phan::Vien => ("borderId", "applyBorder"),
                Phan::DangSo => ("numFmtId", "applyNumberFormat"),
                Phan::Canh => {
                    xf.bo_con("alignment");
                    xf.bo("applyAlignment");
                    if let Some(a) = mau.con("alignment") {
                        xf.dat("applyAlignment", "1");
                        xf.con.insert(0, xml::Nut::The(a.clone()));
                    }
                    continue;
                }
            };
            xf.dat(k, mau.lay(k).unwrap_or("0"));
            xf.dat(ap, "1");
        }
        Ok(self.them("cellXfs", &xf))
    }

    /// Kiểu trắng như ô openpyxl vừa tạo (không phải xf 0 của file).
    pub fn trang(&mut self) -> Kq<usize> {
        let xf = xml::cay(XF_TRANG)?;
        Ok(self.them("cellXfs", &xf))
    }

    /// Kiểu chỉ còn phông, viền, canh lề, nền, dạng số của `goc`: bỏ bảo vệ ô, kiểu đặt tên, dấu nháy đầu.
    pub fn chi_dinh_dang(&mut self, goc: usize) -> Kq<usize> {
        if let Some(i) = self.nho_dang.get(&goc) {
            return Ok(*i);
        }
        let mut xf = self.xf(goc)?;
        let cu = xf.clone();
        xf.con.retain(|n| matches!(n, xml::Nut::The(t) if t.ten == "alignment"));
        for k in ["quotePrefix", "pivotButton", "applyProtection"] {
            if xf.lay(k).is_some_and(|v| v != "0") {
                xf.bo(k);
            }
        }
        if xf.lay("xfId").is_some_and(|v| v != "0") {
            // kiểu đặt tên thôi quyết định phần nào được áp dụng
            for k in ["applyNumberFormat", "applyFont", "applyFill", "applyBorder", "applyAlignment"] {
                xf.dat(k, "1");
            }
            xf.dat("xfId", "0");
        }
        let doi = cu.con("protection").is_some() || xf.tt != cu.tt;
        let i = if doi { self.them("cellXfs", &xf) } else { goc };
        self.nho_dang.insert(goc, i);
        Ok(i)
    }

    /// Kiểu viền của các ô trong vùng gộp như openpyxl (MergedCellRange): `dau` / `cuoi` là kiểu ô góc trên trái / dưới phải (None: chưa
    /// có ô). Trả (kiểu mới của ô đầu, hàm viền theo cạnh).
    pub(crate) fn vien_gop(&mut self, dau: Option<usize>, cuoi: Option<usize>) -> Kq<VienGop> {
        let i_dau = match dau {
            Some(i) => self.vien_cua(i)?,
            None => 0,
        };
        let mut v = self.phan_tu("borders", i_dau)?;
        if let Some(c) = cuoi {
            let c = self.phan_tu("borders", self.vien_cua(c)?)?;
            for ten in ["right", "bottom"] {
                cong_canh(&mut v, ten, c.con(ten));
            }
        }
        let dau_moi = {
            let i = self.them_neu_khac("borders", i_dau, &v)?;
            if i == i_dau {
                dau
            } else {
                let d = Doi {
                    vien: Some(Cua::So(i)),
                    ..Doi::default()
                };
                Some(self.doi(dau, &d)?)
            }
        };
        let bao_ve = match dau {
            Some(i) => self.xf(i)?.con("protection").cloned(),
            None => None,
        };
        Ok(VienGop { dau: dau_moi, v, bao_ve })
    }

    fn them_neu_khac(&mut self, ten: &'static str, i: usize, t: &The) -> Kq<usize> {
        if self.phan_tu(ten, i)? == *t {
            return Ok(i);
        }
        Ok(self.them(ten, t))
    }

    /// Kiểu ô bị gộp nằm ở các cạnh `canh` của vùng.
    pub(crate) fn kieu_gop(&mut self, g: &VienGop, canh: [bool; 4]) -> Kq<Option<usize>> {
        let mut v = self.phan_tu("borders", 0)?;
        for (ten, co) in ["top", "left", "right", "bottom"].into_iter().zip(canh) {
            if co && g.v.con(ten).is_some_and(|s| s.lay("style").is_some()) {
                cong_canh(&mut v, ten, g.v.con(ten));
            }
        }
        let mut xf = xml::cay(XF_TRANG)?;
        let i = self.them_neu_khac("borders", 0, &v)?;
        if i == 0 && g.bao_ve.is_none() {
            return Ok(None);
        }
        if i > 0 {
            xf.dat("borderId", &i.to_string());
            xf.dat("applyBorder", "1");
        }
        if let Some(b) = &g.bao_ve {
            xf.dat("applyProtection", "1");
            xf.them(b.clone());
        }
        Ok(Some(self.them("cellXfs", &xf)))
    }

    /// Thêm kiểu cho định dạng có điều kiện → dxfId.
    pub fn dxf(&mut self, phong: Option<&Phong>, nen: Option<&Nen>) -> usize {
        let mut t = The::moi("dxf");
        if let Some(p) = phong {
            t.them(p.the());
        }
        if let Some(n) = nen {
            t.them(n.the());
        }
        self.them("dxfs", &t)
    }

    /// Đã thêm gì chưa.
    pub fn da_doi(&self) -> bool {
        self.phan.values().any(|p| !p.them.is_empty())
    }

    /// styles.xml mới.
    pub fn xong(&self) -> String {
        let mut ds = Vec::new();
        for ten in PHAN {
            let Some(p) = self.phan.get(ten).filter(|p| !p.them.is_empty()) else {
                continue;
            };
            let mo = format!("{} count=\"{}\">", p.the_moi, p.con.len() + p.them.len());
            if p.the.is_empty() {
                let cho = self.cho.get(ten).copied().unwrap_or(self.x.len());
                ds.push((cho..cho, format!("{mo}{}</{ten}>", p.them.concat())));
            } else if p.tu_dong {
                ds.push((p.the.clone(), format!("{mo}{}</{ten}>", p.them.concat())));
            } else {
                ds.push((p.the.clone(), mo));
                ds.push((p.dong..p.dong, p.them.concat()));
            }
        }
        xml::sua(&self.x, ds)
    }
}

pub(crate) struct VienGop {
    pub dau: Option<usize>,
    v: The,
    bao_ve: Option<The>,
}

/// `viền += Border(ten=canh)` của openpyxl: cạnh có sẵn giữ, phần nó chưa có (nét, màu) lấy của `canh`.
fn cong_canh(v: &mut The, ten: &str, canh: Option<&The>) {
    let Some(c) = canh else { return };
    let Some(cu) = v.con_mut(ten) else {
        // thứ tự bắt buộc: start end left right top bottom diagonal…
        const THU_TU: [&str; 7] = ["start", "end", "left", "right", "top", "bottom", "diagonal"];
        let hang = |t: &str| THU_TU.iter().position(|x| *x == t).unwrap_or(THU_TU.len());
        let i = v
            .con
            .iter()
            .position(|n| matches!(n, xml::Nut::The(t) if hang(&t.ten) > hang(ten)))
            .unwrap_or(v.con.len());
        v.con.insert(i, xml::Nut::The(c.clone()));
        return;
    };
    if cu.lay("style").is_none()
        && let Some(s) = c.lay("style")
    {
        cu.dat("style", s);
    }
    if cu.con("color").is_none()
        && let Some(m) = c.con("color")
    {
        cu.them(m.clone());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const X: &str = concat!(
        r#"<?xml version="1.0"?><styleSheet xmlns="u"><numFmts count="1"><numFmt numFmtId="170" formatCode="dd/mm"/></numFmts>"#,
        r#"<fonts count="1"><font><b/></font></fonts><fills count="2"><fill/><fill><patternFill/></fill></fills>"#,
        r#"<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" applyFill="0"/>"#,
        r#"<xf numFmtId="170" fontId="0" fillId="1" xfId="3"><alignment wrapText="1"/><protection locked="0"/></xf></cellXfs>"#,
        r#"<dxfs count="0"/></styleSheet>"#
    );

    fn vang() -> Doi {
        Doi::default().nen("FFF2CC")
    }

    #[test]
    fn thay_nguyen_thanh_phan() {
        let mut k = Kieu::doc(X.to_string()).unwrap();
        let mut f = The::moi("font");
        f.them(The::voi("name", &[("val", "Times New Roman")]));
        let i = k.thay(Some(1), Some(&f), None, None, Some("#,##0"), Some(None)).unwrap();
        let xf = k.xf(i).unwrap();
        assert_eq!(k.phan("fonts", xf.lay("fontId").unwrap().parse().unwrap()).unwrap(), f);
        assert_eq!(k.dang_so(i).unwrap(), "#,##0");
        assert!(xf.con("alignment").is_none() && xf.con("protection").is_some() && xf.lay("fillId") == Some("1"));
        assert_eq!(k.thay(Some(1), Some(&f), None, None, Some("#,##0"), Some(None)).unwrap(), i);
        let c = The::voi("alignment", &[("vertical", "center")]);
        let j = k.thay(None, None, None, None, None, Some(Some(&c))).unwrap();
        assert_eq!(k.xf(j).unwrap().con("alignment"), Some(&c));
    }

    #[test]
    fn them_kieu_giu_thuoc_tinh_khac() {
        let mut k = Kieu::doc(X.to_string()).unwrap();
        assert_eq!((k.loai_so(0).unwrap(), k.loai_so(1).unwrap()), (LoaiSo::So, LoaiSo::Ngay));
        let dam = Phong {
            dam: true,
            mau: Some("C00000"),
            ..Phong::default()
        };
        assert_eq!(k.doi(Some(1), &vang()).unwrap(), 2);
        assert_eq!(k.doi(Some(1), &vang().phong(dam)).unwrap(), 3);
        assert_eq!(k.doi(Some(0), &vang()).unwrap(), 4);
        assert_eq!(k.doi(None, &Doi::default().dang_so("@").vien("thin")).unwrap(), 5);
        assert_eq!(k.doi(Some(1), &vang()).unwrap(), 2);
        assert_eq!(k.doi(Some(0), &Doi::default().dang_so("0.0")).unwrap(), 6);
        assert_eq!(k.chi_dinh_dang(1).unwrap(), 7);
        assert_eq!(k.chi_dinh_dang(0).unwrap(), 0);
        assert_eq!((k.dang_so(5).unwrap().as_str(), k.dang_so(6).unwrap().as_str()), ("@", "0.0"));
        assert_eq!(k.mau_nen(2).unwrap().as_deref(), Some("00FFF2CC"));
        assert!(k.doi(Some(99), &vang()).is_err());
        assert_eq!(
            k.dxf(
                None,
                Some(&Nen {
                    mau: "FF0000",
                    mau_sau: None
                })
            ),
            0
        );
        let s = k.xong();
        for d in [
            r#"<numFmts count="2"><numFmt numFmtId="170" formatCode="dd/mm"/><numFmt numFmtId="171" formatCode="0.0"/></numFmts>"#,
            r#"<fonts count="2"><font><b/></font><font><b val="1"/><color rgb="00C00000"/></font></fonts>"#,
            r#"<fills count="3"><fill/>"#,
            r#"<borders count="1"><border><left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/></border></borders><cellXfs"#,
            r#"<xf numFmtId="170" fontId="0" fillId="2" xfId="3" applyFill="1"><alignment wrapText="1"/><protection locked="0"/></xf>"#,
            r#"<xf numFmtId="0" fontId="0" fillId="2" applyFill="1"/>"#,
            r#"<cellXfs count="8">"#,
            r#"<dxfs count="1"><dxf><fill><patternFill patternType="solid"><fgColor rgb="00FF0000"/></patternFill></fill></dxf></dxfs>"#,
        ] {
            assert!(s.contains(d), "{d}\n{s}");
        }
        // đọc lại được
        assert_eq!(Kieu::doc(s).unwrap().so_xf(), 8);
    }

    #[test]
    fn danh_sach_chua_co_chen_dung_cho() {
        let mut k = Kieu::doc(
            "<styleSheet><fonts/><fills/><cellStyleXfs/><cellXfs><xf/></cellXfs><cellStyles/><tableStyles/></styleSheet>".to_string(),
        )
        .unwrap();
        k.doi(None, &Doi::default().dang_so("0.0").vien("thin")).unwrap();
        k.dxf(None, None);
        let s = k.xong();
        let vi = |t: &str| s.find(t).unwrap();
        assert!(vi("<numFmts") < vi("<fonts") && vi("<fills") < vi("<borders") && vi("<borders") < vi("<cellXfs"));
        assert!(vi("<cellStyles/>") < vi("<dxfs") && vi("<dxfs") < vi("<tableStyles"));
    }

    #[test]
    fn thieu_phan_thi_loi() {
        assert!(Kieu::doc("<styleSheet><fonts/></styleSheet>".to_string()).is_err());
        assert!(Kieu::doc("<a:styleSheet/>".to_string()).is_err());
        // openpyxl bỏ phần tử lạ trong danh sách, đọc "1_0" là 10: chỉ số lệch nên lỗi
        assert!(Kieu::doc(X.replace("<cellXfs count=\"2\">", "<cellXfs count=\"2\"><row/>")).is_err());
        assert!(Kieu::doc(X.replace("<fills count=\"2\">", "<fills count=\"2\"><x/>")).is_err());
        assert!(Kieu::doc(X.replace(r#"fontId="0" fillId="1""#, r#"fontId="0" fillId="1_0""#)).is_err());
        assert!(Kieu::doc(X.replace(r#"fontId="0" fillId="1""#, r#"fontId="1" fillId="1""#)).is_err());
        assert!(Kieu::doc(X.replace("<numFmt ", "<numt ")).is_err());
        assert!(Kieu::doc(X.replace(r#"numFmtId="170" fontId"#, r#"numFmtId="171" fontId"#)).is_err());
    }
}
