//! File Word trên cây XML: đoạn, run, bảng, ảnh — cùng nghĩa với các hàm python-docx mà đơn / thông báo đang dùng.

use crate::anh;
use crate::goi::Goi;
use crate::xml::{Kq, Nut, The};

pub const PHAN: &str = "word/document.xml";
const RELS: &str = "word/_rels/document.xml.rels";
const R_ANH: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image";
const NS_A: &str = "http://schemas.openxmlformats.org/drawingml/2006/main";
const NS_PIC: &str = "http://schemas.openxmlformats.org/drawingml/2006/picture";

pub fn twip(emu: f64) -> i64 {
    (emu / 635.0).round_ties_even() as i64
}

/// Mm(x) của python-docx: EMU nguyên.
pub fn mm(x: f64) -> f64 {
    (x * 36000.0).trunc()
}

pub struct TaiLieu {
    pub goi: Goi,
    pub goc: The,
}

impl TaiLieu {
    pub fn doc(b: &[u8]) -> Kq<TaiLieu> {
        let goi = Goi::doc(b)?;
        let goc = goi.xml(PHAN)?;
        Ok(TaiLieu { goi, goc })
    }

    pub fn than(&self) -> Kq<&The> {
        self.goc
            .con_dau("w:body")
            .ok_or_else(|| "thiếu w:body".into())
    }

    pub fn than_mut(&mut self) -> Kq<&mut The> {
        self.goc
            .con_dau_mut("w:body")
            .ok_or_else(|| "thiếu w:body".into())
    }

    /// Thêm vào cuối thân, trước sectPr.
    pub fn them(&mut self, t: The) -> Kq<()> {
        let b = self.than_mut()?;
        let i = b
            .con
            .iter()
            .rposition(|n| matches!(n, Nut::The(t) if t.ten == "w:sectPr"))
            .unwrap_or(b.con.len());
        b.con.insert(i, Nut::The(t));
        Ok(())
    }

    pub fn ghi(mut self) -> Kq<Vec<u8>> {
        self.goi.dat_xml(PHAN, &self.goc);
        self.goi.ghi()
    }

    /// Mã kiểu theo tên ("Table Grid" → TableGrid).
    pub fn ma_kieu(&self, ten: &str) -> Kq<String> {
        let s = self.goi.xml("word/styles.xml")?;
        s.cac()
            .find(|t| {
                t.ten == "w:style"
                    && t.con_dau("w:name")
                        .and_then(|n| n.lay("w:val"))
                        .is_some_and(|v| v == ten)
            })
            .and_then(|t| t.lay("w:styleId"))
            .map(str::to_string)
            .ok_or_else(|| format!("mẫu không có kiểu {ten}").into())
    }

    /// Bề rộng vùng chữ (EMU) của section cuối.
    pub fn rong_chu(&self) -> Kq<i64> {
        let s = self.than()?.con_dau("w:sectPr").ok_or("thiếu sectPr")?;
        let so = |t: &str, k: &str| {
            s.con_dau(t)
                .and_then(|x| x.lay(k))
                .and_then(|x| x.parse::<i64>().ok())
                .unwrap_or(0)
                * 635
        };
        Ok(so("w:pgSz", "w:w") - so("w:pgMar", "w:left") - so("w:pgMar", "w:right"))
    }

    /// Run chứa một ảnh; rộng hay cao (EMU) cho trước, chiều kia theo tỷ lệ (python-docx add_picture). Ảnh trùng nội dung dùng chung phần.
    pub fn run_anh(&mut self, b: &[u8], rong: Option<f64>, cao: Option<f64>) -> Kq<The> {
        let (duoi, loai, w, h) = anh::kich_thuoc(b)?;
        let (cx, cy) = match (rong, cao) {
            (Some(r), _) => (r as i64, (h * (r / w)).round_ties_even() as i64),
            (None, Some(c)) => ((w * (c / h)).round_ties_even() as i64, c as i64),
            (None, None) => (w as i64, h as i64),
        };
        let cu = self
            .goi
            .phan
            .iter()
            .find(|(t, v)| t.starts_with("word/media/") && v == b)
            .map(|(t, _)| t.clone());
        let phan = match cu {
            Some(t) => t,
            None => {
                let mut n = 1;
                while self
                    .goi
                    .phan
                    .iter()
                    .any(|(t, _)| t.starts_with(&format!("word/media/image{n}.")))
                {
                    n += 1;
                }
                let t = format!("word/media/image{n}.{duoi}");
                self.goi.dat(&t, b.to_vec());
                self.goi.khai_duoi(duoi, loai)?;
                t
            }
        };
        let dich = phan.trim_start_matches("word/").to_string();
        let rid = self
            .goi
            .xml(RELS)?
            .cac()
            .find(|t| t.lay("Target") == Some(dich.as_str()))
            .and_then(|t| t.lay("Id"))
            .map(str::to_string);
        let rid = match rid {
            Some(r) => r,
            None => self.goi.them_rel(RELS, R_ANH, &dich)?,
        };
        let mut id = 0u64;
        self.goc.duyet(&mut |t| {
            if let Some(n) = t.lay("id").and_then(|x| x.parse().ok()) {
                id = id.max(n);
            }
        });
        Ok(run_voi(the_anh(
            id + 1,
            &rid,
            &format!("image.{duoi}"),
            cx,
            cy,
        )))
    }
}

fn the_anh(id: u64, rid: &str, ten: &str, cx: i64, cy: i64) -> The {
    let (id, cx, cy) = (id.to_string(), cx.to_string(), cy.to_string());
    let cac = |t: &str, con: Vec<The>| {
        let mut x = The::moi(t);
        x.con = con.into_iter().map(Nut::The).collect();
        x
    };
    let pic = {
        let mut p = cac(
            "pic:pic",
            vec![
                cac(
                    "pic:nvPicPr",
                    vec![
                        The::voi("pic:cNvPr", &[("id", "0"), ("name", ten)]),
                        The::moi("pic:cNvPicPr"),
                    ],
                ),
                cac(
                    "pic:blipFill",
                    vec![
                        The::voi("a:blip", &[("r:embed", rid)]),
                        cac("a:stretch", vec![The::moi("a:fillRect")]),
                    ],
                ),
                cac(
                    "pic:spPr",
                    vec![
                        cac(
                            "a:xfrm",
                            vec![
                                The::voi("a:off", &[("x", "0"), ("y", "0")]),
                                The::voi("a:ext", &[("cx", cx.as_str()), ("cy", cy.as_str())]),
                            ],
                        ),
                        The::voi("a:prstGeom", &[("prst", "rect")]),
                    ],
                ),
            ],
        );
        p.dat("xmlns:pic", NS_PIC);
        p
    };
    let mut gd = The::voi("a:graphicData", &[("uri", NS_PIC)]);
    gd.them(pic);
    let mut inl = cac(
        "wp:inline",
        vec![
            The::voi("wp:extent", &[("cx", cx.as_str()), ("cy", cy.as_str())]),
            The::voi(
                "wp:docPr",
                &[("id", id.as_str()), ("name", &format!("Picture {id}"))],
            ),
            cac(
                "wp:cNvGraphicFramePr",
                vec![The::voi("a:graphicFrameLocks", &[("noChangeAspect", "1")])],
            ),
            cac("a:graphic", vec![gd]),
        ],
    );
    inl.dat("xmlns:a", NS_A);
    inl.dat(
        "xmlns:wp",
        "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    );
    cac("w:drawing", vec![inl])
}

fn run_voi(t: The) -> The {
    let mut r = The::moi("w:r");
    r.them(t);
    r
}

// ---------------------------------------------------------------- chữ

pub fn chu_run(r: &The) -> String {
    let mut s = String::new();
    for t in r.cac() {
        match t.ten.as_str() {
            "w:t" => s.push_str(&t.chu()),
            "w:br" if matches!(t.lay("w:type"), None | Some("textWrapping")) => s.push('\n'),
            "w:cr" => s.push('\n'),
            "w:tab" | "w:ptab" => s.push('\t'),
            "w:noBreakHyphen" => s.push('-'),
            _ => {}
        }
    }
    s
}

pub fn chu_doan(p: &The) -> String {
    let mut s = String::new();
    for t in p.cac() {
        match t.ten.as_str() {
            "w:r" => s.push_str(&chu_run(t)),
            "w:hyperlink" => t
                .cac()
                .filter(|x| x.ten == "w:r")
                .for_each(|x| s.push_str(&chu_run(x))),
            _ => {}
        }
    }
    s
}

pub fn chu_o(tc: &The) -> String {
    tc.cac()
        .filter(|t| t.ten == "w:p")
        .map(chu_doan)
        .collect::<Vec<_>>()
        .join("\n")
}

/// run.text = s: bỏ mọi con trừ rPr, "\n" → w:br, "\t" → w:tab.
pub fn dat_chu_run(r: &mut The, s: &str) {
    r.con
        .retain(|n| matches!(n, Nut::The(t) if t.ten == "w:rPr"));
    let mut dem = String::new();
    let xa = |r: &mut The, dem: &mut String| {
        if dem.is_empty() {
            return;
        }
        let mut t = The::moi("w:t");
        if dem.trim().len() < dem.len() {
            t.dat("xml:space", "preserve");
        }
        t.con.push(Nut::Chu(std::mem::take(dem)));
        r.them(t);
    };
    for c in s.chars() {
        match c {
            '\t' => {
                xa(r, &mut dem);
                r.them(The::moi("w:tab"));
            }
            '\n' | '\r' => {
                xa(r, &mut dem);
                r.them(The::moi("w:br"));
            }
            c => dem.push(c),
        }
    }
    xa(r, &mut dem);
}

pub fn cac_run_mut(p: &mut The) -> Vec<&mut The> {
    p.cac_mut().filter(|t| t.ten == "w:r").collect()
}

/// Thay chữ cả đoạn, giữ định dạng run đầu (don_word.thay_doan).
pub fn thay_doan(p: &mut The, s: &str) {
    let mut rs = cac_run_mut(p);
    if rs.is_empty() {
        p.them(run(s, Kieu::default()));
        return;
    }
    for (i, r) in rs.iter_mut().enumerate() {
        dat_chu_run(r, if i == 0 { s } else { "" });
    }
}

/// Kiểu của một run mới.
#[derive(Default, Clone, Copy)]
pub struct Kieu {
    pub dam: bool,
    pub nghieng: bool,
    /// cỡ chữ (điểm)
    pub co: Option<f64>,
}

pub fn run(s: &str, k: Kieu) -> The {
    let mut r = The::moi("w:r");
    let mut pr = The::moi("w:rPr");
    if k.dam {
        pr.them(The::moi("w:b"));
    }
    if k.nghieng {
        pr.them(The::moi("w:i"));
    }
    if let Some(c) = k.co {
        let hp = ((c * 2.0) as i64).to_string();
        pr.them(The::voi("w:sz", &[("w:val", hp.as_str())]));
    }
    if !pr.con.is_empty() {
        r.them(pr);
    }
    dat_chu_run(&mut r, s);
    r
}

pub const THU_TU_RPR: [&str; 8] = [
    "w:rStyle",
    "w:rFonts",
    "w:b",
    "w:bCs",
    "w:i",
    "w:iCs",
    "w:caps",
    "w:smallCaps",
];

/// Đặt / bỏ một cờ (w:b, w:i) của run, đúng thứ tự phần tử trong rPr.
pub fn dat_co(r: &mut The, the: &str, bat: bool) {
    if r.con_dau("w:rPr").is_none() {
        if !bat {
            return;
        }
        r.con.insert(0, Nut::The(The::moi("w:rPr")));
    }
    let Some(pr) = r.con_dau_mut("w:rPr") else {
        return;
    };
    pr.bo_con(the);
    if !bat {
        return;
    }
    let truoc = THU_TU_RPR.iter().position(|t| *t == the).unwrap_or(0);
    let i = pr
        .con
        .iter()
        .position(|n| {
            matches!(n, Nut::The(t) if THU_TU_RPR.iter().position(|x| *x == t.ten).is_none_or(|k| k > truoc))
        })
        .unwrap_or(pr.con.len());
    pr.con.insert(i, Nut::The(The::moi(the)));
}

/// Thuộc tính đoạn mới — ghi đúng thứ tự của lược đồ (keepNext, spacing, ind, jc).
#[derive(Default, Clone)]
pub struct DoanPr {
    pub canh: Option<&'static str>,
    /// twip
    pub truoc: Option<i64>,
    pub sau: Option<i64>,
    /// (w:line, w:lineRule)
    pub dong: Option<(i64, &'static str)>,
    pub trai: Option<i64>,
    pub dong_dau: Option<i64>,
    pub giu_voi_sau: Option<bool>,
}

pub fn doan(pr: &DoanPr, runs: Vec<The>) -> The {
    let mut p = The::moi("w:p");
    let mut x = The::moi("w:pPr");
    match pr.giu_voi_sau {
        Some(true) => x.them(The::moi("w:keepNext")),
        Some(false) => x.them(The::voi("w:keepNext", &[("w:val", "0")])),
        None => {}
    }
    let mut sp = The::moi("w:spacing");
    if let Some(v) = pr.truoc {
        sp.dat("w:before", &v.to_string());
    }
    if let Some(v) = pr.sau {
        sp.dat("w:after", &v.to_string());
    }
    if let Some((l, q)) = pr.dong {
        sp.dat("w:line", &l.to_string());
        sp.dat("w:lineRule", q);
    }
    if !sp.tt.is_empty() {
        x.them(sp);
    }
    let mut ind = The::moi("w:ind");
    if let Some(v) = pr.trai {
        ind.dat("w:left", &v.to_string());
    }
    if let Some(v) = pr.dong_dau {
        ind.dat("w:firstLine", &v.to_string());
    }
    if !ind.tt.is_empty() {
        x.them(ind);
    }
    if let Some(c) = pr.canh {
        x.them(The::voi("w:jc", &[("w:val", c)]));
    }
    if !x.con.is_empty() {
        p.them(x);
    }
    p.con.extend(runs.into_iter().map(Nut::The));
    p
}

/// Khung bảng: tblPr + lưới cột (twip).
pub fn bang(kieu: Option<&str>, co_dinh: bool, cot: &[i64]) -> The {
    let mut t = The::moi("w:tbl");
    let mut pr = The::moi("w:tblPr");
    if let Some(k) = kieu {
        pr.them(The::voi("w:tblStyle", &[("w:val", k)]));
    }
    pr.them(The::voi("w:tblW", &[("w:type", "auto"), ("w:w", "0")]));
    if co_dinh {
        pr.them(The::voi("w:tblLayout", &[("w:type", "fixed")]));
    }
    pr.them(The::voi(
        "w:tblLook",
        &[
            ("w:firstColumn", "1"),
            ("w:firstRow", "1"),
            ("w:lastColumn", "0"),
            ("w:lastRow", "0"),
            ("w:noHBand", "0"),
            ("w:noVBand", "1"),
            ("w:val", "04A0"),
        ],
    ));
    t.them(pr);
    let mut g = The::moi("w:tblGrid");
    for c in cot {
        g.them(The::voi("w:gridCol", &[("w:w", &c.to_string())]));
    }
    t.them(g);
    t
}

pub fn o(rong: i64, them_pr: Vec<The>, doan: Vec<The>) -> The {
    let mut c = The::moi("w:tc");
    let mut pr = The::moi("w:tcPr");
    pr.them(The::voi(
        "w:tcW",
        &[("w:type", "dxa"), ("w:w", &rong.to_string())],
    ));
    pr.con.extend(them_pr.into_iter().map(Nut::The));
    c.them(pr);
    c.con.extend(doan.into_iter().map(Nut::The));
    c
}

pub fn hang(tr_pr: Option<&str>, o: Vec<The>) -> The {
    let mut r = The::moi("w:tr");
    if let Some(t) = tr_pr {
        let mut p = The::moi("w:trPr");
        p.them(The::moi(t));
        r.them(p);
    }
    r.con.extend(o.into_iter().map(Nut::The));
    r
}
