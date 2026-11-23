//! Chữ và định dạng của run / đoạn: đọc, thay, dựng mới.

use loi::{Kq, py};

use crate::xml::{self, Nut, The};

/// Thứ tự phần tử con của w:rPr.
const RPR: [&str; 39] = [
    "w:rStyle",
    "w:rFonts",
    "w:b",
    "w:bCs",
    "w:i",
    "w:iCs",
    "w:caps",
    "w:smallCaps",
    "w:strike",
    "w:dstrike",
    "w:outline",
    "w:shadow",
    "w:emboss",
    "w:imprint",
    "w:noProof",
    "w:snapToGrid",
    "w:vanish",
    "w:webHidden",
    "w:color",
    "w:spacing",
    "w:w",
    "w:kern",
    "w:position",
    "w:sz",
    "w:szCs",
    "w:highlight",
    "w:u",
    "w:effect",
    "w:bdr",
    "w:shd",
    "w:fitText",
    "w:vertAlign",
    "w:rtl",
    "w:cs",
    "w:em",
    "w:lang",
    "w:eastAsianLayout",
    "w:specVanish",
    "w:oMath",
];

/// `run.text`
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

/// `paragraph.text`: run và run trong liên kết.
pub fn chu_doan(p: &The) -> String {
    let mut s = String::new();
    for t in p.cac() {
        match t.ten.as_str() {
            "w:r" => s.push_str(&chu_run(t)),
            "w:hyperlink" => t.cac_ten("w:r").for_each(|x| s.push_str(&chu_run(x))),
            _ => {}
        }
    }
    s
}

/// `cell.text`
pub fn chu_o(tc: &The) -> String {
    tc.cac_ten("w:p").map(chu_doan).collect::<Vec<_>>().join("\n")
}

/// `paragraph.runs`
pub fn cac_run(p: &The) -> impl Iterator<Item = &The> {
    p.cac_ten("w:r")
}

pub fn cac_run_mut(p: &mut The) -> impl Iterator<Item = &mut The> {
    p.cac_mut().filter(|t| t.ten == "w:r")
}

/// `run.text = s`: bỏ mọi thẻ con trừ rPr, "\n" → w:br, "\t" → w:tab.
pub fn dat_chu_run(r: &mut The, s: &str) -> Kq<()> {
    xml::kiem_chu(s)?;
    r.bo_tru("w:rPr");
    for (i, phan) in s.split_inclusive(['\t', '\n', '\r']).enumerate() {
        let _ = i;
        let (chu, dau) = match phan.char_indices().next_back() {
            Some((j, c @ ('\t' | '\n' | '\r'))) => (&phan[..j], Some(c)),
            _ => (phan, None),
        };
        if !chu.is_empty() {
            let mut t = The::moi("w:t");
            if py::cat(chu).len() < chu.len() {
                t.dat("xml:space", "preserve");
            }
            t.con.push(Nut::Chu(chu.to_string()));
            r.them(t);
        }
        match dau {
            Some('\t') => r.them(The::moi("w:tab")),
            Some(_) => r.them(The::moi("w:br")),
            None => {}
        }
    }
    Ok(())
}

/// Thay chữ cả đoạn: chữ mới vào run đầu (giữ định dạng), các run sau để trống; đoạn không có run thì thêm một run.
pub fn thay_doan(p: &mut The, s: &str) -> Kq<()> {
    let mut co = false;
    for r in cac_run_mut(p) {
        dat_chu_run(r, if co { "" } else { s })?;
        co = true;
    }
    if !co {
        p.them(run(s, Kieu::default())?);
    }
    Ok(())
}

/// `run.bold` / `run.italic` (thẻ "w:b", "w:i") = True (`Some(true)`) hay None (bỏ thẻ).
pub fn dat_co(r: &mut The, the: &str, bat: bool) {
    let i = match r.vi_tri("w:rPr") {
        Some(i) => i,
        None => {
            r.con.insert(0, Nut::The(The::moi("w:rPr")));
            0
        }
    };
    let Some(pr) = r.o(i) else { return };
    if !bat {
        pr.bo_con(the);
    } else if let Some(t) = pr.con_dau_mut(the) {
        t.bo("w:val");
    } else {
        let sau = RPR.iter().position(|t| *t == the).and_then(|k| RPR.get(k + 1..)).unwrap_or(&[]);
        pr.chen_truoc(The::moi(the), sau);
    }
}

/// Kiểu của một run mới.
#[derive(Default, Clone, Copy)]
pub struct Kieu<'a> {
    pub dam: bool,
    pub nghieng: bool,
    /// cỡ chữ (điểm)
    pub co: Option<f64>,
    /// màu chữ RRGGBB
    pub mau: Option<&'a str>,
}

/// Run mới (`paragraph.add_run` + bold / italic / font.size / font.color).
pub fn run(s: &str, k: Kieu) -> Kq<The> {
    let mut r = The::moi("w:r");
    let mut pr = The::moi("w:rPr");
    if k.dam {
        pr.them(The::moi("w:b"));
    }
    if k.nghieng {
        pr.them(The::moi("w:i"));
    }
    if let Some(m) = k.mau {
        pr.them(The::voi("w:color", &[("w:val", m)]));
    }
    if let Some(c) = k.co {
        pr.them(The::voi("w:sz", &[("w:val", &nua_diem(c))]));
    }
    if !pr.con.is_empty() {
        r.them(pr);
    }
    dat_chu_run(&mut r, s)?;
    Ok(r)
}

/// Cỡ chữ theo nửa điểm (w:sz).
#[allow(clippy::cast_possible_truncation)]
pub fn nua_diem(co: f64) -> String {
    ((co * 2.0) as i64).to_string()
}

/// Run chứa một phần tử.
pub fn run_voi(t: The) -> The {
    The::gom("w:r", vec![t])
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
    let mut so = |ten: &str, ds: &[(&str, Option<String>)]| {
        let mut t = The::moi(ten);
        for (k, v) in ds {
            if let Some(v) = v {
                t.dat(k, v);
            }
        }
        if !t.tt.is_empty() {
            x.them(t);
        }
    };
    let chu = |v: Option<i64>| v.map(|v| v.to_string());
    so(
        "w:spacing",
        &[
            ("w:before", chu(pr.truoc)),
            ("w:after", chu(pr.sau)),
            ("w:line", chu(pr.dong.map(|d| d.0))),
            ("w:lineRule", pr.dong.map(|d| d.1.to_string())),
        ],
    );
    so("w:ind", &[("w:left", chu(pr.trai)), ("w:firstLine", chu(pr.dong_dau))]);
    so("w:jc", &[("w:val", pr.canh.map(str::to_string))]);
    if !x.con.is_empty() {
        p.them(x);
    }
    p.con.extend(runs.into_iter().map(Nut::The));
    p
}

#[cfg(test)]
mod tests {
    use super::*;
    use loi::Loi;

    fn the(s: &str) -> The {
        xml::doc(s.as_bytes()).unwrap()
    }

    fn ra(t: &The) -> String {
        let mut s = String::new();
        t.ghi(&mut s);
        s
    }

    #[test]
    fn chu_cua_run_va_doan() {
        let p = the(
            "<w:p><w:pPr/><w:r><w:t>a</w:t><w:br/><w:br w:type=\"page\"/><w:tab/><w:noBreakHyphen/><w:cr/></w:r>\
             <w:hyperlink><w:r><w:t>b</w:t></w:r></w:hyperlink><w:ins><w:r><w:t>c</w:t></w:r></w:ins></w:p>",
        );
        assert_eq!(chu_doan(&p), "a\n\t-\nb");
        assert_eq!(chu_o(&The::gom("w:tc", vec![p.clone(), the("<w:p/>")])), "a\n\t-\nb\n");
    }

    #[test]
    fn thay_chu_run_giu_dinh_dang() {
        let mut r = the("<w:r><w:rPr><w:b/></w:rPr><w:t>cũ</w:t><w:drawing/></w:r>");
        dat_chu_run(&mut r, " x\ty\nz").unwrap();
        assert_eq!(
            ra(&r),
            "<w:r><w:rPr><w:b/></w:rPr><w:t xml:space=\"preserve\"> x</w:t><w:tab/><w:t>y</w:t><w:br/><w:t>z</w:t></w:r>"
        );
        dat_chu_run(&mut r, "").unwrap();
        assert_eq!(ra(&r), "<w:r><w:rPr><w:b/></w:rPr></w:r>");
        assert!(matches!(dat_chu_run(&mut r, "a\u{2}"), Err(Loi::GiaTri(_))));
    }

    #[test]
    fn thay_ca_doan() {
        let mut p = the("<w:p><w:r><w:rPr><w:i/></w:rPr><w:t>a</w:t></w:r><w:r><w:t>b</w:t></w:r></w:p>");
        thay_doan(&mut p, "mới").unwrap();
        assert_eq!(ra(&p), "<w:p><w:r><w:rPr><w:i/></w:rPr><w:t>mới</w:t></w:r><w:r/></w:p>");
        let mut p = the("<w:p/>");
        thay_doan(&mut p, "x").unwrap();
        assert_eq!(chu_doan(&p), "x");
    }

    #[test]
    fn co_dam_nghieng_dung_cho() {
        let mut r = the("<w:r><w:rPr><w:rFonts/><w:color/><w:sz/></w:rPr></w:r>");
        dat_co(&mut r, "w:i", true);
        dat_co(&mut r, "w:b", true);
        assert_eq!(ra(&r), "<w:r><w:rPr><w:rFonts/><w:b/><w:i/><w:color/><w:sz/></w:rPr></w:r>");
        dat_co(&mut r, "w:i", false);
        let mut t = the("<w:r><w:rPr><w:b w:val=\"0\"/></w:rPr></w:r>");
        dat_co(&mut t, "w:b", true);
        assert_eq!(ra(&t), "<w:r><w:rPr><w:b/></w:rPr></w:r>");
        let mut trong = the("<w:r><w:t>a</w:t></w:r>");
        dat_co(&mut trong, "w:b", false);
        assert_eq!(ra(&trong), "<w:r><w:rPr/><w:t>a</w:t></w:r>");
    }

    #[test]
    fn doan_moi() {
        assert_eq!(ra(&doan(&DoanPr::default(), vec![])), "<w:p/>");
        let pr = DoanPr {
            canh: Some("center"),
            truoc: Some(240),
            dong: Some((20, "exact")),
            trai: Some(5),
            giu_voi_sau: Some(false),
            ..DoanPr::default()
        };
        assert_eq!(
            ra(&doan(
                &pr,
                vec![
                    run(
                        "a",
                        Kieu {
                            dam: true,
                            co: Some(13.0),
                            mau: Some("FF0000"),
                            ..Kieu::default()
                        }
                    )
                    .unwrap()
                ]
            )),
            "<w:p><w:pPr><w:keepNext w:val=\"0\"/><w:spacing w:before=\"240\" w:line=\"20\" w:lineRule=\"exact\"/><w:ind w:left=\"5\"/>\
             <w:jc w:val=\"center\"/></w:pPr><w:r><w:rPr><w:b/><w:color w:val=\"FF0000\"/><w:sz w:val=\"26\"/></w:rPr><w:t>a</w:t></w:r></w:p>"
        );
    }
}
