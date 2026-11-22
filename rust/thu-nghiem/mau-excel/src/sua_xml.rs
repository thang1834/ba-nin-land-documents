//! Cách 1 — sửa thẳng XML: chỉ viết lại <sheetData> của BIEU 01 (từ dòng 5), thêm kiểu vào styles.xml, thêm hai sheet; phần còn lại của mẫu
//! (vùng gộp, định dạng có điều kiện, ghi chú, ảnh, vùng in, tiêu đề lặp…) giữ nguyên.

use crate::cong_thuc::{chu_cot, dich, so_cot, tach_o};
use crate::du_lieu::*;
use crate::goi::{Goi, dich_rel};
use crate::xml::{self, Kq, Nut, The, thoat};
use std::collections::HashMap;
use std::fmt::Write;

const R: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const NS: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const LOAI_SHEET: &str =
    "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml";

/// styles.xml: thêm kiểu, trả số thứ tự.
struct Kieu {
    goc: The,
    nho: HashMap<(usize, Option<&'static str>, bool), usize>,
}

impl Kieu {
    fn khoi(&mut self, ten: &str) -> Kq<&mut The> {
        self.goc
            .con_dau_mut(ten)
            .ok_or_else(|| format!("styles.xml thiếu <{ten}>").into())
    }

    fn them(&mut self, ten: &str, t: The) -> Kq<usize> {
        let k = self.khoi(ten)?;
        k.them(t);
        let n = k.cac().count();
        k.dat("count", &n.to_string());
        Ok(n - 1)
    }

    fn dinh_dang(&mut self, ma: &str) -> Kq<String> {
        match ma {
            "@" => return Ok("49".into()),
            "General" => return Ok("0".into()),
            _ => {}
        }
        if self.goc.con_dau("numFmts").is_none() {
            let t = The::voi("numFmts", &[("count", "0")]);
            self.goc.con.insert(0, Nut::The(t));
        }
        let k = self.khoi("numFmts")?;
        if let Some(t) = k.cac().find(|t| t.lay("formatCode") == Some(ma)) {
            return Ok(t.lay("numFmtId").unwrap_or("0").to_string());
        }
        let id = k
            .cac()
            .filter_map(|t| t.lay("numFmtId")?.parse::<u32>().ok())
            .max()
            .unwrap_or(163)
            .max(163)
            + 1;
        let id = id.to_string();
        self.them(
            "numFmts",
            The::voi("numFmt", &[("numFmtId", id.as_str()), ("formatCode", ma)]),
        )?;
        Ok(id)
    }

    fn nen_vang(&mut self) -> Kq<usize> {
        let mut f = The::moi("fill");
        let mut p = The::voi("patternFill", &[("patternType", "solid")]);
        p.them(The::voi("fgColor", &[("rgb", "FFFFFF00")]));
        f.them(p);
        self.them("fills", f)
    }

    fn xf(&self, i: usize) -> The {
        self.goc
            .con_dau("cellXfs")
            .and_then(|k| k.cac().nth(i))
            .cloned()
            .unwrap_or_else(|| {
                The::voi(
                    "xf",
                    &[
                        ("numFmtId", "0"),
                        ("fontId", "0"),
                        ("fillId", "0"),
                        ("borderId", "0"),
                    ],
                )
            })
    }

    /// Kiểu của dòng mẫu + định dạng số + nền vàng → số thứ tự xf (nhớ lại, không sinh trùng).
    fn tu_mau(
        &mut self,
        mau: usize,
        dd: Option<&'static str>,
        vang: bool,
        id_vang: usize,
    ) -> Kq<usize> {
        if dd.is_none() && !vang {
            return Ok(mau);
        }
        if let Some(i) = self.nho.get(&(mau, dd, vang)) {
            return Ok(*i);
        }
        let mut x = self.xf(mau);
        if let Some(ma) = dd {
            let id = self.dinh_dang(ma)?;
            x.dat("numFmtId", &id);
            x.dat("applyNumberFormat", "1");
        }
        if vang {
            x.dat("fillId", &id_vang.to_string());
            x.dat("applyFill", "1");
        }
        let i = self.them("cellXfs", x)?;
        self.nho.insert((mau, dd, vang), i);
        Ok(i)
    }

    fn phong(&mut self, co: &str, dam: bool) -> Kq<usize> {
        let mut f = The::moi("font");
        if dam {
            f.them(The::voi("b", &[("val", "1")]));
        }
        f.them(The::voi("sz", &[("val", co)]));
        f.them(The::voi("name", &[("val", "Times New Roman")]));
        self.them("fonts", f)
    }

    fn xf_moi(
        &mut self,
        dd: &str,
        phong: usize,
        vien: usize,
        canh: Option<&[(&str, &str)]>,
    ) -> Kq<usize> {
        let id = self.dinh_dang(dd)?;
        let mut x = The::voi(
            "xf",
            &[
                ("numFmtId", id.as_str()),
                ("fontId", &phong.to_string()),
                ("fillId", "0"),
                ("borderId", &vien.to_string()),
                ("xfId", "0"),
                ("applyNumberFormat", "1"),
                ("applyFont", "1"),
                ("applyBorder", "1"),
            ],
        );
        if let Some(c) = canh {
            x.dat("applyAlignment", "1");
            x.them(The::voi("alignment", c));
        }
        self.them("cellXfs", x)
    }
}

fn o_xml(ra: &mut String, cot: &str, dong: u32, s: usize, gt: &GiaTri) -> Kq<()> {
    write!(ra, "<c r=\"{cot}{dong}\"")?;
    if s > 0 {
        write!(ra, " s=\"{s}\"")?;
    }
    match gt {
        GiaTri::Trong => ra.push_str("/>"),
        // 16 chữ số có nghĩa như openpyxl ("%.16g"): 0.1 + 0.2 → 0.3
        GiaTri::So(x) => {
            let x: f64 = format!("{x:.15e}").parse()?;
            write!(ra, "><v>{x}</v></c>")?;
        }
        GiaTri::Chu(c) => {
            ra.push_str(" t=\"inlineStr\"><is><t");
            if c.trim() != c {
                ra.push_str(" xml:space=\"preserve\"");
            }
            ra.push('>');
            thoat(c, false, ra);
            ra.push_str("</t></is></c>");
        }
    }
    Ok(())
}

/// Dòng mẫu (dòng 5 của BIEU 01).
struct Mau {
    cot_cuoi: u32,
    /// chữ cột, kiểu, công thức
    cot: Vec<(String, usize, Option<String>)>,
    /// thuộc tính <row> của từng dòng ≥ 5 (kể cả dòng trống đã đặt chiều cao sẵn)
    dong: HashMap<u32, Vec<(String, String)>>,
    dong_cuoi: u32,
}

fn doc_mau(sheet: &The) -> Kq<Mau> {
    let sd = sheet
        .con_dau("sheetData")
        .ok_or("BIEU 01 thiếu <sheetData>")?;
    let mut cot_cuoi = 0;
    let mut dong = HashMap::new();
    let mut o5: HashMap<u32, (usize, Option<String>)> = HashMap::new();
    let mut dong_cuoi = 0;
    for r in sd.cac().filter(|t| t.ten == "row") {
        let so: u32 = r.lay("r").ok_or("<row> thiếu số dòng")?.parse()?;
        for c in r.cac() {
            let Some((cot, _)) = tach_o(c.lay("r").unwrap_or("")) else {
                continue;
            };
            let n = so_cot(cot).unwrap_or(0);
            cot_cuoi = cot_cuoi.max(n);
            if so == DONG_DAU {
                let s = c.lay("s").and_then(|s| s.parse().ok()).unwrap_or(0);
                o5.insert(
                    n,
                    (s, c.con_dau("f").map(The::chu).filter(|f| !f.is_empty())),
                );
            }
        }
        if so >= DONG_DAU {
            dong.insert(so, r.tt.clone());
            dong_cuoi = dong_cuoi.max(so);
        }
    }
    let cot = (1..=cot_cuoi)
        .map(|n| {
            let (s, f) = o5.get(&n).cloned().unwrap_or((0, None));
            (chu_cot(n), s, f)
        })
        .collect();
    Ok(Mau {
        cot_cuoi,
        cot,
        dong,
        dong_cuoi,
    })
}

fn mo_dong(ra: &mut String, so: u32, mau: &Mau, co_du_lieu: bool) -> Kq<()> {
    write!(ra, "<row r=\"{so}\"")?;
    let rong: Vec<(String, String)> = vec![];
    for (k, v) in mau.dong.get(&so).unwrap_or(&rong) {
        if k == "r" || k == "spans" || (co_du_lieu && (k == "ht" || k == "customHeight")) {
            continue;
        }
        write!(ra, " {k}=\"")?;
        thoat(v, true, ra);
        ra.push('"');
    }
    if co_du_lieu {
        write!(ra, " ht=\"{CAO_DONG}\" customHeight=\"1\"")?;
    }
    ra.push('>');
    Ok(())
}

/// Các dòng dữ liệu + các dòng trống sẵn có của mẫu phía dưới.
fn cac_dong(
    k: &mut Kieu,
    mau: &Mau,
    ds: &[Dong],
    id_vang: usize,
    ly_do: Option<(&str, usize)>,
) -> Kq<String> {
    let mut ra = String::with_capacity(ds.len() * 9000);
    for (i, d) in ds.iter().enumerate() {
        let so = DONG_DAU + i as u32;
        let vang = can_xem_lai(d);
        mo_dong(&mut ra, so, mau, true)?;
        let cccd = la_cccd(d.get("I"));
        for (cot, s, f) in &mau.cot {
            if let Some(f) = f {
                let s = k.tu_mau(*s, None, vang, id_vang)?;
                if COT_CCCD.contains(&cot.as_str()) && !cccd {
                    o_xml(&mut ra, cot, so, s, &GiaTri::Trong)?;
                } else {
                    write!(ra, "<c r=\"{cot}{so}\" s=\"{s}\"><f>")?;
                    thoat(&dich(f, i64::from(so - DONG_DAU)), false, &mut ra);
                    ra.push_str("</f><v/></c>");
                }
                continue;
            }
            let o = if cot == "A" {
                O {
                    gt: GiaTri::So((i + 1) as f64),
                    dd: None,
                }
            } else {
                o_cua_dong(cot, d)
            };
            let s = k.tu_mau(*s, o.dd, vang, id_vang)?;
            o_xml(&mut ra, cot, so, s, &o.gt)?;
        }
        if let Some((cot, s)) = ly_do {
            let t = ly_do_chua_dat(d);
            o_xml(
                &mut ra,
                cot,
                so,
                s,
                &if t.is_empty() {
                    GiaTri::Trong
                } else {
                    GiaTri::Chu(t)
                },
            )?;
        }
        ra.push_str("</row>");
    }
    for so in DONG_DAU + ds.len() as u32..=mau.dong_cuoi {
        if mau.dong.contains_key(&so) {
            mo_dong(&mut ra, so, mau, false)?;
            ra.push_str("</row>");
        }
    }
    Ok(ra)
}

/// Thẻ sheet → chuỗi, thay <sheetData> bằng (các dòng đầu giữ nguyên + `dong`).
fn xuat_sheet(sheet: &The, dong: &str) -> Kq<String> {
    let mut s = sheet.clone();
    let sd = s.con_dau_mut("sheetData").ok_or("thiếu <sheetData>")?;
    sd.con.retain(|n| {
        matches!(n, Nut::The(t) if t.lay("r").and_then(|r| r.parse::<u32>().ok()).is_some_and(|r| r < DONG_DAU))
    });
    sd.con.push(Nut::Tho(dong.to_string()));
    Ok(xml::xuat(&s))
}

/// excel_report._extend_validations.
fn mo_rong_danh_sach(sheet: &mut The, dong_cuoi: u32) {
    let Some(k) = sheet.con_dau_mut("dataValidations") else {
        return;
    };
    for dv in k.cac_mut() {
        let sq: Vec<String> = dv
            .lay("sqref")
            .unwrap_or("")
            .split(' ')
            .map(|r| {
                if let Some((a, b)) = r.split_once(':')
                    && let (Some(_), Some((cot, so))) = (tach_o(a), tach_o(b))
                {
                    return format!("{a}:{cot}{}", so.max(dong_cuoi));
                }
                r.to_string()
            })
            .collect();
        dv.dat("sqref", &sq.join(" "));
        if let Some(f) = dv.con_dau_mut("formula1") {
            let t = f.chu();
            if t.contains("$A$56:$A$57") {
                f.con = vec![Nut::Chu(t.replace("$A$56:$A$57", "$A$56:$A$60"))];
            }
        }
    }
}

fn dat_vung(sheet: &mut The, vung: &str) {
    if let Some(d) = sheet.con_dau_mut("dimension") {
        d.dat("ref", vung);
    }
}

/// Bề rộng một cột: tách dải <col> đang phủ cột đó.
fn rong_cot(sheet: &mut The, n: u32, rong: u32) {
    let Some(cols) = sheet.con_dau_mut("cols") else {
        return;
    };
    let mut moi: Vec<Nut> = vec![];
    let mut da = false;
    let cot = |tu: u32, den: u32, goc: Option<&The>| {
        let mut t = goc.cloned().unwrap_or_else(|| The::moi("col"));
        t.dat("min", &tu.to_string());
        t.dat("max", &den.to_string());
        t
    };
    let mut dich = cot(n, n, None);
    for t in cols.cac() {
        let lay = |k: &str| t.lay(k).and_then(|x| x.parse::<u32>().ok()).unwrap_or(0);
        let (a, b) = (lay("min"), lay("max"));
        if b < n {
            moi.push(Nut::The(t.clone()));
            continue;
        }
        if a < n {
            moi.push(Nut::The(cot(a, n - 1, Some(t))));
        }
        if !da {
            if a <= n {
                dich = cot(n, n, Some(t)); // giữ kiểu của dải đang phủ
            }
            dich.dat("width", &rong.to_string());
            dich.dat("customWidth", "1");
            moi.push(Nut::The(dich.clone()));
            da = true;
        }
        if b > n {
            moi.push(Nut::The(cot(a.max(n + 1), b, Some(t))));
        }
    }
    if !da {
        dich.dat("width", &rong.to_string());
        dich.dat("customWidth", "1");
        moi.push(Nut::The(dich));
    }
    cols.con = moi;
}

/// wb.copy_worksheet: giữ ô, cột, vùng gộp, lề, khổ in; bỏ định dạng có điều kiện, danh sách chọn, khung nhìn, liên kết, ảnh.
fn ban_sao(sheet: &The) -> The {
    let mut s = sheet.clone();
    s.con.retain(|n| {
        matches!(n, Nut::The(t) if matches!(t.ten.as_str(),
            "sheetPr" | "dimension" | "sheetViews" | "sheetFormatPr" | "cols" | "sheetData" | "mergeCells" | "printOptions" | "pageMargins" | "pageSetup"))
    });
    if let Some(v) = s.con_dau_mut("sheetViews") {
        let mut sv = The::voi("sheetView", &[("workbookViewId", "0")]);
        sv.them(The::voi(
            "selection",
            &[("activeCell", "A1"), ("sqref", "A1")],
        ));
        v.con = vec![Nut::The(sv)];
    }
    if let Some(p) = s.con_dau_mut("pageSetup") {
        p.bo("r:id");
    }
    s
}

/// Đặt một ô chữ ở dòng đầu (đã có sẵn dòng).
fn dat_o_dau(sheet: &mut The, dong: u32, cot: &str, s: usize, chu: &str) -> Kq<()> {
    let sd = sheet.con_dau_mut("sheetData").ok_or("thiếu <sheetData>")?;
    let r = sd
        .cac_mut()
        .find(|t| t.lay("r") == Some(dong.to_string().as_str()))
        .ok_or("thiếu dòng tiêu đề")?;
    r.bo("spans");
    let mut o = String::new();
    o_xml(&mut o, cot, dong, s, &GiaTri::Chu(chu.to_string()))?;
    r.con.push(Nut::Tho(o));
    Ok(())
}

fn o_tieu_de(sheet: &The, o: &str) -> usize {
    let mut s = 0;
    sheet.duyet(&mut |t| {
        if t.ten == "c" && t.lay("r") == Some(o) {
            s = t.lay("s").and_then(|x| x.parse().ok()).unwrap_or(0);
        }
    });
    s
}

fn doi_chieu(k: &mut Kieu, ca: &Ca) -> Kq<String> {
    let thuong = k.phong("12", false)?;
    let dam = k.phong("12", true)?;
    let to = k.phong("14", true)?;
    let mut v = The::moi("border");
    for c in ["left", "right", "top", "bottom"] {
        v.them(The::voi(c, &[("style", "thin")]));
    }
    v.them(The::moi("diagonal"));
    let vien = k.them("borders", v)?;
    let tren: &[(&str, &str)] = &[("vertical", "top"), ("wrapText", "1")];
    let giua: &[(&str, &str)] = &[
        ("horizontal", "center"),
        ("vertical", "center"),
        ("wrapText", "1"),
    ];
    let x_to = k.xf_moi("General", to, 0, None)?;
    let x_thuong = k.xf_moi("General", thuong, 0, None)?;
    let x_dau = k.xf_moi("General", dam, vien, Some(giua))?;
    let x_o = k.xf_moi("General", thuong, vien, Some(tren))?;
    let x_chu = k.xf_moi("@", thuong, vien, Some(tren))?;
    let x_so = k.xf_moi("0.0", thuong, vien, Some(tren))?;

    let mut d = String::new();
    for (i, t) in dau_doi_chieu(ca).into_iter().enumerate() {
        let so = i as u32 + 1;
        write!(d, "<row r=\"{so}\">")?;
        o_xml(
            &mut d,
            "A",
            so,
            if i == 0 { x_to } else { x_thuong },
            &GiaTri::Chu(t),
        )?;
        d.push_str("</row>");
    }
    write!(d, "<row r=\"{}\">", DONG_DAU_DC - 1)?;
    for (i, t) in TIEU_DE_DC.iter().enumerate() {
        o_xml(
            &mut d,
            &chu_cot(i as u32 + 1),
            DONG_DAU_DC - 1,
            x_dau,
            &GiaTri::Chu((*t).to_string()),
        )?;
    }
    d.push_str("</row>");
    let mut so = DONG_DAU_DC;
    let cac = ca
        .dong
        .iter()
        .enumerate()
        .map(|(i, r)| dong_doi_chieu(i + 1, r));
    for o in cac.chain(bo_qua(ca).iter().map(dong_bo_qua)) {
        write!(d, "<row r=\"{so}\">")?;
        for (i, o) in o.iter().enumerate() {
            let s = match o.dd {
                Some("@") => x_chu,
                Some(_) => x_so,
                None => x_o,
            };
            o_xml(&mut d, &chu_cot(i as u32 + 1), so, s, &o.gt)?;
        }
        d.push_str("</row>");
        so += 1;
    }
    let mut s = String::from(xml::KHAI_BAO);
    write!(
        s,
        "<worksheet xmlns=\"{NS}\"><dimension ref=\"A1:N{}\"/><sheetViews><sheetView workbookViewId=\"0\"><pane ySplit=\"{}\" \
         topLeftCell=\"A{DONG_DAU_DC}\" activePane=\"bottomLeft\" state=\"frozen\"/><selection pane=\"bottomLeft\" activeCell=\"A1\" \
         sqref=\"A1\"/></sheetView></sheetViews><sheetFormatPr baseColWidth=\"8\" defaultRowHeight=\"15\"/><cols>",
        so - 1,
        DONG_DAU_DC - 1
    )?;
    for (i, r) in RONG_DC.iter().enumerate() {
        write!(
            s,
            "<col min=\"{0}\" max=\"{0}\" width=\"{r}\" customWidth=\"1\"/>",
            i + 1
        )?;
    }
    write!(
        s,
        "</cols><sheetData>{d}</sheetData><pageMargins left=\"0.75\" right=\"0.75\" top=\"1\" bottom=\"1\" header=\"0.5\" footer=\"0.5\"/></worksheet>"
    )?;
    Ok(s)
}

/// Thêm sheet vào cuối sổ: tên phần, quan hệ, loại nội dung, <sheet>.
fn them_sheet(g: &mut Goi, wb: &str, ten: &str, noi_dung: String) -> Kq<String> {
    let mut n = 1;
    while g.co(&format!("xl/worksheets/sheet{n}.xml")) {
        n += 1;
    }
    let phan = format!("xl/worksheets/sheet{n}.xml");
    g.dat(&phan, noi_dung.into_bytes());
    g.khai_phan(&phan, LOAI_SHEET)?;
    let rid = g.them_rel(
        "xl/_rels/workbook.xml.rels",
        &format!("{R}/worksheet"),
        &format!("worksheets/sheet{n}.xml"),
    )?;
    let mut w = g.xml(wb)?;
    let ss = w
        .con_dau_mut("sheets")
        .ok_or("workbook.xml thiếu <sheets>")?;
    let id = ss
        .cac()
        .filter_map(|t| t.lay("sheetId")?.parse::<u32>().ok())
        .max()
        .unwrap_or(0)
        + 1;
    let mut t = The::voi(
        "sheet",
        &[
            ("name", ten),
            ("sheetId", &id.to_string()),
            ("r:id", rid.as_str()),
        ],
    );
    t.dat("xmlns:r", R);
    ss.them(t);
    g.dat_xml(wb, &w);
    Ok(phan)
}

/// Ghi chú ô của sheet nguồn → phần riêng cho bản sao (openpyxl copy_worksheet chép ghi chú). Trả rId của hình ghi chú (legacyDrawing).
fn chep_ghi_chu(g: &mut Goi, nguon: &str, moi: &str) -> Kq<Option<String>> {
    let rels = |p: &str| p.replace("worksheets/", "worksheets/_rels/") + ".rels";
    if !g.co(&rels(nguon)) {
        return Ok(None);
    }
    let mut vml = None;
    for r in g.xml(&rels(nguon))?.cac() {
        let (Some(loai), Some(dich)) = (r.lay("Type"), r.lay("Target")) else {
            continue;
        };
        let (la_chu, la_hinh) = (loai.ends_with("/comments"), loai.ends_with("/vmlDrawing"));
        if !la_chu && !la_hinh {
            continue;
        }
        let tu = dich_rel("xl/worksheets", dich);
        let b = g.lay(&tu)?.to_vec();
        let ten = if la_chu {
            "xl/comments/commentChuaDat.xml"
        } else {
            "xl/drawings/vmlChuaDat.vml"
        };
        g.dat(ten, b);
        if la_chu {
            g.khai_phan(
                ten,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml",
            )?;
        } else {
            g.khai_duoi(
                "vml",
                "application/vnd.openxmlformats-officedocument.vmlDrawing",
            )?;
        }
        let id = g.them_rel(&rels(moi), loai, &format!("/{ten}"))?;
        if la_hinh {
            vml = Some(id);
        }
    }
    Ok(vml)
}

pub fn dien(mau: &[u8], ca: &Ca) -> Kq<Vec<u8>> {
    let mut g = Goi::doc(mau)?;
    let wb = "xl/workbook.xml";
    let w = g.xml(wb)?;
    let rid = w
        .con_dau("sheets")
        .and_then(|s| s.cac().find(|t| t.lay("name") == Some(SHEET_DU_LIEU)))
        .and_then(|t| t.lay("r:id"))
        .ok_or("mẫu thiếu sheet BIEU 01")?
        .to_string();
    let rels = g.xml("xl/_rels/workbook.xml.rels")?;
    let phan = rels
        .cac()
        .find(|t| t.lay("Id") == Some(rid.as_str()))
        .and_then(|t| t.lay("Target"))
        .map(|d| dich_rel("xl", d))
        .ok_or("mẫu thiếu quan hệ tới BIEU 01")?;
    let mut sheet = g.xml(&phan)?;
    let mau = doc_mau(&sheet)?;
    let mut k = Kieu {
        goc: g.xml("xl/styles.xml")?,
        nho: HashMap::new(),
    };
    let id_vang = k.nen_vang()?;

    // sheet Chưa đạt chuẩn lấy từ mẫu TRƯỚC khi sửa danh sách chọn
    let cd = if ca.chua_dat.is_empty() {
        None
    } else {
        let mut s = ban_sao(&sheet);
        let n = mau.cot_cuoi + 1;
        let cot = chu_cot(n);
        // tiêu đề: phông + viền của ô cuối dòng 2, canh giữa, xuống dòng
        let mut x = k.xf(o_tieu_de(&s, &format!("{}2", chu_cot(mau.cot_cuoi))));
        x.con.clear();
        x.dat("numFmtId", "0");
        x.dat("fillId", "0");
        x.dat("applyAlignment", "1");
        x.them(The::voi(
            "alignment",
            &[
                ("horizontal", "center"),
                ("vertical", "center"),
                ("wrapText", "1"),
            ],
        ));
        let x_dau = k.them("cellXfs", x)?;
        let thuong = k.phong("12", false)?;
        let x_ly_do = k.xf_moi(
            "General",
            thuong,
            0,
            Some(&[("vertical", "top"), ("wrapText", "1")]),
        )?;
        dat_o_dau(&mut s, 2, &cot, x_dau, TIEU_DE_CHUA_DAT)?;
        dat_o_dau(&mut s, 4, &cot, 0, "-")?;
        rong_cot(&mut s, n, 70);
        dat_vung(
            &mut s,
            &format!("A1:{cot}{}", DONG_DAU as usize + ca.chua_dat.len() - 1),
        );
        let d = cac_dong(&mut k, &mau, &ca.chua_dat, id_vang, Some((&cot, x_ly_do)))?;
        Some((s, d))
    };

    let d = cac_dong(&mut k, &mau, &ca.dong, id_vang, None)?;
    let cuoi = DONG_DAU + ca.dong.len().max(1) as u32 - 1;
    if !ca.dong.is_empty() {
        mo_rong_danh_sach(&mut sheet, cuoi);
    }
    dat_vung(&mut sheet, &format!("A1:{}{cuoi}", chu_cot(mau.cot_cuoi)));
    g.dat(&phan, xuat_sheet(&sheet, &d)?.into_bytes());
    if let Some((mut s, d)) = cd {
        let moi = them_sheet(&mut g, wb, SHEET_CHUA_DAT, String::new())?;
        if let Some(id) = chep_ghi_chu(&mut g, &phan, &moi)? {
            let mut t = The::voi("legacyDrawing", &[("r:id", id.as_str())]);
            t.dat("xmlns:r", R);
            s.them(t);
        }
        g.dat(&moi, xuat_sheet(&s, &d)?.into_bytes());
    }
    let dc = doi_chieu(&mut k, ca)?;
    them_sheet(&mut g, wb, SHEET_DOI_CHIEU, dc)?;
    g.dat_xml("xl/styles.xml", &k.goc);

    // công thức đổi: bỏ chuỗi tính cũ, bắt Excel tính lại khi mở
    if g.co("xl/calcChain.xml") {
        g.bo("xl/calcChain.xml");
        for (p, k) in [
            ("[Content_Types].xml", "PartName"),
            ("xl/_rels/workbook.xml.rels", "Target"),
        ] {
            let mut t = g.xml(p)?;
            t.con.retain(
                |n| !matches!(n, Nut::The(t) if t.lay(k).is_some_and(|v| v.ends_with("calcChain.xml"))),
            );
            g.dat_xml(p, &t);
        }
    }
    let mut w = g.xml(wb)?;
    match w.con_dau_mut("calcPr") {
        Some(c) => c.dat("fullCalcOnLoad", "1"),
        None => {
            let c = The::voi("calcPr", &[("calcId", "191029"), ("fullCalcOnLoad", "1")]);
            let sau = w
                .con
                .iter()
                .rposition(
                    |n| matches!(n, Nut::The(t) if matches!(t.ten.as_str(), "sheets" | "definedNames" | "externalReferences")),
                )
                .map_or(w.con.len(), |i| i + 1);
            w.con.insert(sau, Nut::The(c));
        }
    }
    g.dat_xml(wb, &w);
    g.ghi()
}
