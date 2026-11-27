//! `html_don` của ui/core/don_dang_ky.py: trang HTML (xem trước / in) dựng từ file Word đã điền — cùng từng byte với bản Python.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::fmt::Write;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use docx::xml::{Nut, The};
use docx::{TaiLieu, do_dai, khong_chac};
use loi::{Kq, py};

// các file này chép từ _CSS, _JS, _JS_IN của bản Python (test so); git trên Windows có thể để CRLF
const CSS: &str = include_str!("html/don.css");
const JS: &str = include_str!("html/don.js");
const JS_IN: &str = include_str!("html/tu_in.js");
const DONG_TOI_THIEU: f64 = 1.2;

fn lf(s: &str) -> String {
    s.replace("\r\n", "\n")
}

/// `html.escape(s)`
fn thoat(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '&' => ra.push_str("&amp;"),
            '<' => ra.push_str("&lt;"),
            '>' => ra.push_str("&gt;"),
            '"' => ra.push_str("&quot;"),
            '\'' => ra.push_str("&#x27;"),
            c => ra.push(c),
        }
    }
    ra
}

/// `f'{x:.{p}g}'`, x hữu hạn
fn dang_g(x: f64, p: usize) -> String {
    let s = format!("{x:.*e}", p - 1);
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let gon = |t: &str| {
        let t = if t.contains('.') { t.trim_end_matches('0') } else { t };
        t.trim_end_matches('.').to_string()
    };
    let muc = i32::try_from(p).unwrap_or(6);
    if (-4..muc).contains(&mu) {
        return gon(&format!("{x:.*}", usize::try_from(muc - 1 - mu).unwrap_or(0)));
    }
    format!("{}e{}{:02}", gon(so), if mu < 0 { '-' } else { '+' }, mu.abs())
}

fn g(x: f64) -> String {
    dang_g(x, 6)
}

/// `_so(v)`: float hay None; vô cùng / NaN → KhongChac.
fn so(v: Option<&str>) -> Kq<Option<f64>> {
    match v.and_then(py::float) {
        Some(x) if !x.is_finite() => khong_chac("số đo không hữu hạn"),
        x => Ok(x),
    }
}

/// `_pt(v, mac_dinh)`: twip → pt
fn pt(v: Option<&str>, mac_dinh: f64) -> Kq<f64> {
    Ok(so(v)?.map_or(mac_dinh, |x| x / 20.0))
}

/// `_bat(rpr, the)`
fn bat(rpr: Option<&The>, the: &str) -> bool {
    let x = rpr.and_then(|r| r.con_dau(the));
    x.is_some_and(|x| !matches!(x.lay("w:val").unwrap_or("true"), "0" | "false" | "off" | "none"))
}

enum Manh {
    Chu(String, String),
    /// ảnh dựng sẵn
    Anh(String),
    SangTrang,
}

/// `_anh_run`
fn anh_run(tl: &TaiLieu, dr: &The) -> Kq<Option<String>> {
    let Some(id) = dr.tim("a:blip").and_then(|b| b.lay("r:embed")) else {
        return Ok(None);
    };
    let Some((loai, blob)) = tl.phan_theo_id(id)? else {
        return Ok(None);
    };
    let mut co = String::new();
    if let Some(e) = dr.tim("wp:extent") {
        let (cx, cy) = (so(e.lay("cx"))?.unwrap_or(0.0), so(e.lay("cy"))?.unwrap_or(0.0));
        if cx != 0.0 && cy != 0.0 {
            co = format!("width:{:.2}mm;height:{:.2}mm;", cx / 36000.0, cy / 36000.0);
        }
    }
    let src = format!("data:{loai};base64,{}", STANDARD.encode(&blob));
    Ok(Some(format!("<img src=\"{src}\" alt=\"\" style=\"{co}vertical-align:bottom\">")))
}

/// `_manh_run`
fn manh_run(tl: &TaiLieu, r: &The, ra: &mut Vec<Manh>) -> Kq<()> {
    let rpr = r.con_dau("w:rPr");
    let mut kieu = String::new();
    for (the, css) in [
        ("w:b", "font-weight:700;"),
        ("w:i", "font-style:italic;"),
        ("w:u", "text-decoration:underline;"),
    ] {
        if bat(rpr, the) {
            kieu.push_str(css);
        }
    }
    if let Some(sz) = so(rpr.and_then(|p| p.con_dau("w:sz")).and_then(|s| s.lay("w:val")))?.filter(|x| *x != 0.0) {
        let _ = write!(kieu, "font-size:{}pt;", g(sz / 2.0));
    }
    let chu = |s: String| Some(Manh::Chu(s, kieu.clone()));
    for c in r.cac() {
        ra.extend(match c.ten.as_str() {
            "w:t" => chu(c.chu()),
            "w:br" | "w:cr" if c.lay("w:type") == Some("page") => Some(Manh::SangTrang),
            "w:br" | "w:cr" => chu("\n".to_string()),
            "w:tab" => chu("\t".to_string()),
            "w:noBreakHyphen" => chu("-".to_string()),
            "w:drawing" => anh_run(tl, c)?.map(Manh::Anh),
            _ => None,
        });
    }
    Ok(())
}

/// `_kieu_doan`
fn kieu_doan(p: &The, trong_luoi: bool) -> Kq<String> {
    let ppr = p.con_dau("w:pPr");
    let the = |t: &str| ppr.and_then(|p| p.con_dau(t));
    let canh = match the("w:jc").and_then(|j| j.lay("w:val")) {
        Some("center") => "center",
        Some("right" | "end") => "right",
        Some("both" | "distribute") => "justify",
        _ => "left",
    };
    let (mut truoc, mut sau, mut dong) = if trong_luoi { (0.0, 0.0, 1.0) } else { (0.0, 10.0, 1.15) };
    if let Some(sp) = the("w:spacing") {
        truoc = pt(sp.lay("w:before"), truoc)?;
        sau = pt(sp.lay("w:after"), sau)?;
        if let Some(l) = so(sp.lay("w:line"))?.filter(|x| *x != 0.0)
            && sp.lay("w:lineRule").unwrap_or("auto") == "auto"
        {
            dong = l / 240.0;
        }
    }
    let (mut trai, mut thut) = (0.0, 0.0);
    if let Some(ind) = the("w:ind") {
        let trai_ = ind.lay("w:left").filter(|v| !v.is_empty()).or_else(|| ind.lay("w:start"));
        trai = pt(trai_, 0.0)?;
        thut = pt(ind.lay("w:firstLine"), 0.0)? - pt(ind.lay("w:hanging"), 0.0)?;
    }
    Ok(format!(
        "text-align:{canh};margin:{}pt 0 {}pt {}pt;line-height:{};text-indent:{}pt",
        g(truoc),
        g(sau),
        g(trai),
        dang_g(dong.max(DONG_TOI_THIEU), 3),
        g(thut)
    ))
}

/// `_doan`: các phần của đoạn tách tại ngắt trang → (HTML, có chữ).
fn doan(tl: &TaiLieu, p: &The, trong_luoi: bool) -> Kq<Vec<(String, bool)>> {
    let kieu = kieu_doan(p, trong_luoi)?;
    let mut run = Vec::new();
    p.duyet(&mut |t| {
        if t.ten == "w:r" {
            run.push(t);
        }
    });
    let mut manh = Vec::new();
    for r in run {
        manh_run(tl, r, &mut manh)?;
    }
    let mut phan = vec![(String::new(), String::new())];
    for m in manh {
        let Some((noi, chu)) = phan.last_mut() else { break };
        match m {
            Manh::SangTrang => phan.push(Default::default()),
            Manh::Anh(h) => {
                chu.push('a');
                noi.push_str(&h);
            }
            Manh::Chu(t, _) if t.is_empty() => {}
            Manh::Chu(t, k) => {
                chu.push_str(&t);
                let t = thoat(&t);
                if k.is_empty() {
                    noi.push_str(&t);
                } else {
                    let _ = write!(noi, "<span style=\"{k}\">{t}</span>");
                }
            }
        }
    }
    let mot = |(noi, chu): (String, String)| {
        let noi = if noi.is_empty() { "&nbsp;" } else { &noi };
        (format!("<p style=\"{kieu}\">{noi}</p>"), !py::cat(&chu).is_empty())
    };
    Ok(phan.into_iter().map(mot).collect())
}

/// `_co_vien`
fn co_vien(tpr: Option<&The>) -> bool {
    let vien = tpr.and_then(|t| t.con_dau("w:tblBorders"));
    vien.is_some_and(|v| v.cac().any(|c| !matches!(c.lay("w:val"), None | Some("nil" | "none"))))
}

/// `_kieu_o`
fn kieu_o(tc: &The) -> Kq<String> {
    let Some(pr) = tc.con_dau("w:tcPr") else {
        return Ok(String::new());
    };
    let mut bo = BTreeSet::new();
    for n in pr.con_dau("w:tcBorders").map_or(&[][..], |v| &v.con) {
        let c = match n {
            Nut::The(c) => c,
            Nut::Chu(_) => continue,
            Nut::Tho(_) => return khong_chac("chú thích trong viền ô"), // bản Python ném AttributeError
        };
        if matches!(c.lay("w:val"), Some("nil" | "none")) {
            bo.extend(match c.ten.rsplit(':').next() {
                Some("top") => Some("top"),
                Some("left" | "start") => Some("left"),
                Some("bottom") => Some("bottom"),
                Some("right" | "end") => Some("right"),
                _ => None,
            });
        }
    }
    let mut kieu: String = bo.iter().map(|c| format!("border-{c}:none;")).collect();
    kieu.push_str(match pr.con_dau("w:vAlign").and_then(|v| v.lay("w:val")) {
        Some("center") => "vertical-align:middle;",
        Some("bottom") => "vertical-align:bottom;",
        _ => "",
    });
    Ok(if kieu.is_empty() { kieu } else { format!(" style=\"{kieu}\"") })
}

/// `_bang`
fn bang(tl: &TaiLieu, tbl: &The) -> Kq<String> {
    let tpr = tbl.con_dau("w:tblPr");
    let ten_kieu = tpr.and_then(|t| t.con_dau("w:tblStyle")).and_then(|k| k.lay("w:val"));
    let luoi = ten_kieu == Some("TableGrid") || co_vien(tpr);
    let mut cot = Vec::new();
    for c in tbl.cac_ten("w:tblGrid").flat_map(|t| t.cac_ten("w:gridCol")) {
        cot.push(so(c.lay("w:w"))?.unwrap_or(0.0));
    }
    let tong: f64 = cot.iter().sum();
    let bo = tpr.and_then(|t| t.con_dau("w:tblLayout")).and_then(|b| b.lay("w:type"));
    let mut ra = String::from(if luoi {
        "<table class=\"bang luoi\">"
    } else {
        "<table class=\"bang\">"
    });
    if bo == Some("fixed") && tong > 0.0 {
        ra.push_str("<colgroup>");
        for w in &cot {
            let _ = write!(ra, "<col style=\"width:{:.2}%\">", 100.0 * w / tong);
        }
        ra.push_str("</colgroup>");
    }
    let (hang, bo) = gop_doc(tbl)?;
    for tr in tbl.cac_ten("w:tr") {
        ra.push_str("<tr>");
        for tc in tr.cac_ten("w:tc") {
            let id: *const The = tc;
            if bo.contains(&id) {
                continue;
            }
            let span = gop_ngang(tc)?;
            ra.push_str("<td");
            if span > 1.0 {
                let _ = write!(ra, " colspan=\"{span}\"");
            }
            if let Some(n) = hang.get(&id).filter(|n| **n > 1) {
                let _ = write!(ra, " rowspan=\"{n}\"");
            }
            ra.push_str(&kieu_o(tc)?);
            ra.push('>');
            for c in tc.cac() {
                match c.ten.as_str() {
                    "w:p" => doan(tl, c, luoi)?.iter().for_each(|x| ra.push_str(&x.0)),
                    "w:tbl" => ra.push_str(&bang(tl, c)?),
                    _ => {}
                }
            }
            ra.push_str("</td>");
        }
        ra.push_str("</tr>");
    }
    ra.push_str("</table>");
    Ok(ra)
}

/// Số cột lưới một ô chiếm (w:gridSpan; trống / 0 → 1).
fn gop_ngang(tc: &The) -> Kq<f64> {
    let gs = tc.cac_ten("w:tcPr").find_map(|p| p.con_dau("w:gridSpan"));
    Ok(match gs {
        Some(x) => so(x.lay("w:val"))?.filter(|x| *x != 0.0).unwrap_or(1.0).trunc(),
        None => 1.0,
    })
}

/// `_vmerge`: w:vMerge của ô — None, "restart" hay "continue" (không có w:val).
fn vmerge(tc: &The) -> Option<&str> {
    tc.cac_ten("w:tcPr")
        .find_map(|p| p.con_dau("w:vMerge"))
        .map(|v| v.lay("w:val").unwrap_or("continue"))
}

/// `_gop_doc`: ({ô restart: số dòng gộp}, {ô continue — không vẽ}).
#[allow(clippy::float_cmp)]
fn gop_doc(tbl: &The) -> Kq<(HashMap<*const The, usize>, HashSet<*const The>)> {
    let mut hang = HashMap::new();
    let mut bo = HashSet::new();
    if tbl.tim("w:vMerge").is_none() {
        return Ok((hang, bo));
    }
    let mut luoi: Vec<Vec<(&The, f64)>> = Vec::new();
    for tr in tbl.cac_ten("w:tr") {
        let (mut c, mut dong) = (0.0, Vec::new());
        for tc in tr.cac_ten("w:tc") {
            dong.push((tc, c));
            c += gop_ngang(tc)?;
        }
        luoi.push(dong);
    }
    for (i, dong) in luoi.iter().enumerate() {
        for &(tc, c) in dong {
            if vmerge(tc) != Some("restart") {
                continue;
            }
            let mut n = 1;
            for sau in &luoi[i + 1..] {
                match sau.iter().find(|(_, c2)| *c2 == c) {
                    Some(&(x, _)) if vmerge(x) == Some("continue") => {
                        bo.insert(std::ptr::from_ref(x));
                        n += 1;
                    }
                    _ => break,
                }
            }
            hang.insert(std::ptr::from_ref(tc), n);
        }
    }
    Ok((hang, bo))
}

/// `_le_mm`: một lề trang (mm)
#[allow(clippy::cast_precision_loss)]
fn le(s: &The, canh: &str) -> Kq<String> {
    let emu = do_dai(s, "w:pgMar", canh)?;
    Ok(g(emu.map_or(20.0, |x| py::lam_tron(x as f64 / 36000.0, 1))))
}

/// `html_don(doc, tieu_de, tu_in, phong)`
pub fn html_don(tl: &TaiLieu, tieu_de: &str, tu_in: bool, phong: Option<&str>) -> Kq<String> {
    let mut trang: Vec<Vec<String>> = vec![vec![]];
    for el in tl.than()?.cac() {
        match el.ten.as_str() {
            "w:p" => {
                if el.cac_ten("w:pPr").any(|p| p.con_dau("w:sectPr").is_some()) {
                    // nhiều phần (section — trang Mẫu số 15a khổ ngang của đơn chung quyền): chưa làm
                    return khong_chac("tài liệu nhiều phần");
                }
                let ngat = el.cac_ten("w:pPr").any(|p| p.con_dau("w:pageBreakBefore").is_some());
                if ngat && trang.last().is_some_and(|t| !t.is_empty()) {
                    trang.push(vec![]);
                }
                let phan = doan(tl, el, false)?;
                let mot = phan.len() == 1;
                for (i, (h, co_chu)) in phan.into_iter().enumerate() {
                    if i > 0 {
                        trang.push(vec![]);
                    }
                    if i > 0 || co_chu || mot {
                        trang.last_mut().into_iter().for_each(|t| t.push(h.clone()));
                    }
                }
            }
            "w:tbl" => {
                let h = bang(tl, el)?;
                trang.last_mut().into_iter().for_each(|t| t.push(h.clone()));
            }
            _ => {}
        }
    }
    let s = tl.section_dau()?;
    let mut css = lf(CSS);
    if let Some(p) = phong.filter(|p| !p.is_empty()) {
        css = css.replace(
            "font-family: Cambria, 'Times New Roman', serif",
            &format!("font-family: '{p}', serif"),
        );
    }
    for (cho, canh) in [("TREN", "w:top"), ("DUOI", "w:bottom"), ("PHAI", "w:right"), ("TRAI", "w:left")] {
        css = css.replace(cho, &le(s, canh)?);
    }
    let mut to = String::new();
    for x in trang.iter().filter(|x| !x.is_empty()) {
        let _ = write!(to, "<div class=\"to\"><div class=\"noi\">{}</div></div>", x.concat());
    }
    let js = lf(JS)
        .replace("__IN__", &if tu_in { lf(JS_IN) } else { String::new() })
        .replace("__TU_IN__", if tu_in { "true" } else { "false" });
    Ok(format!(
        "<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>{}</title>\
         <style>{css}</style></head><body><div id=\"khung\"><div id=\"giay\">{to}</div></div>\
         <div id=\"lat\" hidden><button type=\"button\" id=\"lat-truoc\" aria-label=\"Trang trước\" title=\"Trang trước (←)\">‹</button>\
         <span id=\"lat-so\"></span><button type=\"button\" id=\"lat-sau\" aria-label=\"Trang sau\" title=\"Trang sau (→)\">›</button></div>\
         <script>{js}</script></body></html>",
        thoat(tieu_de)
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dang_so() {
        for (x, p, ra) in [
            (1.2, 3, "1.2"),
            (1.15, 3, "1.15"),
            (1.0, 3, "1"),
            (0.0, 6, "0"),
            (-0.0, 6, "-0"),
            (28.35, 6, "28.35"),
            (1234.5678, 3, "1.23e+03"),
            (0.00001, 6, "1e-05"),
            (170.1, 6, "170.1"),
        ] {
            assert_eq!(dang_g(x, p), ra);
        }
        assert_eq!(thoat("<a b='c'>&\""), "&lt;a b=&#x27;c&#x27;&gt;&amp;&quot;");
    }
}
