//! Bảng thửa trên GCN: mẫu 2003 (tờ, thửa, diện tích, mục đích) và mẫu 2009 nhiều thửa (scripts/ocr/extract.py: _bang_2003, _bang_2009).

use crate::chu::fold;
use crate::loi::Kq;
use crate::mau::{Mau, Van, mau};
use crate::py::{cat, cat_chu, dai, la_d, la_trang, re};
use crate::trang::Doc;

pub type Khoang = (usize, usize);

mau!(HEAD_2003, r"so\s*to\s*ban\s*do\s*\|?\s*so\s*thua\s*\|?\s*dien\s*tich[^\n]*");
// các mẫu dưới chạy trên một dòng (không có "\n") nên `$` của Python = hết chuỗi
mau!(
    DONG_2003,
    r"^\s*\|?\s*(\d{1,4})\s*\|?\s+(\d{1,5})\s*\|?\s+(\d+(?:[.,]\d+)?)\s*\|?\s*([^|\n]*?)\s*(?:\|.*)?\z"
);
mau!(THOI_HAN, r"\s*\|?\s*(?:lau\s*dai|den\s+|\d{1,2}/\d{4})");
mau!(
    GHI_THEM,
    r"\bto\s*(?:ban\s*do\s*)?(?:so\s*)?[.:]?\s*(\d{1,3})\s*[-–—/,;.]?\s*(?:thua|th)\s*(?:dat\s*)?(?:so\s*)?[.:]?\s*(\d{1,5})\b"
);
mau!(GHI_THEM_SAU, r"(?:\s*\+\s*\d{1,5})+");
mau!(SO_O, r"^\d{1,5}\z");
mau!(SO_SAU_GACH, r"^[-–—]?\s*(\d{1,5})\z");
mau!(SO_SAU_TEN, r"^[a-z][a-z .]*?\s(\d{1,4})\z");
re!(SO_4, r"^~*\d{1,4}~*$");
re!(SO_5, r"^~*\d{1,5}~*$");
re!(SO_THUC, r"^~*\d+(?:[.,]\d+)?~*$");

/// Một dòng bảng mẫu 2003; các khoảng là vị trí trên chữ gốc.
#[derive(Clone)]
pub struct Dong2003 {
    pub so_to: String,
    pub so_thua: String,
    pub dt: String,
    pub md: String,
    pub o_to: Khoang,
    pub o_thua: Khoang,
    pub o_dt: Khoang,
    pub o_md: Khoang,
    /// Nguyên văn ô tờ (dòng đọc theo ô).
    pub chu_o_to: Option<String>,
    /// Chữ đã dùng để lấy tờ / thửa khi hai cột không ghi số.
    pub ghi: String,
}

pub fn dau_2003(d: &Doc) -> Kq<Option<Khoang>> {
    Ok(HEAD_2003.tim(&d.f)?.and_then(|m| m.khoang(0)))
}

fn trai(s: &str) -> usize {
    s.chars().take_while(|&c| la_trang(c)).count()
}

fn bo_phai(s: &str) -> &str {
    s.trim_end_matches(la_trang)
}

/// Khoảng của dòng `l` (bắt đầu ở p) sau khi bỏ khoảng trắng hai đầu.
fn khoang_gon(p: usize, l: &str) -> Khoang {
    (p + trai(l), p + dai(bo_phai(l)))
}

/// `_bang_2003`
pub fn bang_2003(d: &Doc, (dau, het): Khoang) -> Kq<Vec<Dong2003>> {
    let (t, ft) = (&d.t, &d.f);
    let mut sau: Vec<(usize, &str)> = Vec::new();
    let mut p = 0;
    for l in ft.str().split('\n') {
        if p >= het {
            sau.push((p, l));
        }
        p += dai(l) + 1;
    }
    if ft.cat(dau, het).contains('\n') {
        return Ok(bang_doc(t, &sau));
    }
    let mut ra = Vec::new();
    for &(p, l) in sau.iter().take(8) {
        let v = Van::moi(l);
        if let Some(m) = DONG_2003.tim(&v)? {
            let o = |g: usize| (p + m.dau(g), p + m.het(g));
            let md = m.chu(4);
            let md_het = match THOI_HAN.tim(&Van::moi(md))? {
                Some(x) => x.dau(0),
                None => dai(md),
            };
            let o_md = (o(4).0, o(4).0 + md_het);
            ra.push(Dong2003 {
                so_to: m.chu(1).to_string(),
                so_thua: m.chu(2).to_string(),
                dt: m.chu(3).to_string(),
                md: cat_chu(t.cat(o_md.0, o_md.1), " |").to_string(),
                o_to: o(1),
                o_thua: o(2),
                o_dt: o(3),
                o_md,
                chu_o_to: None,
                ghi: String::new(),
            });
        } else if let Some(dong) = dong_theo_o(t, p, l)? {
            ra.push(dong);
        } else if !cat_chu(l, " |").is_empty() && l.matches('|').count() < 3 {
            break;
        }
    }
    Ok(ra)
}

/// Bảng chép mỗi ô một dòng.
fn bang_doc(t: &Van, sau: &[(usize, &str)]) -> Vec<Dong2003> {
    let mut ra = Vec::new();
    let mut i = 0;
    while sau.get(i).is_some_and(|x| i < 4 && !SO_4.is_match(x.1)) {
        i += 1;
    }
    while let Some(&[a, b, c, d]) = sau.get(i..i + 4) {
        let md_chu = !cat(d.1).is_empty() && !cat(d.1).starts_with(la_d);
        if !(SO_4.is_match(a.1) && SO_5.is_match(b.1) && SO_THUC.is_match(c.1) && md_chu) {
            break;
        }
        let o = |x: (usize, &str)| khoang_gon(x.0, x.1);
        let o_md = o(d);
        ra.push(Dong2003 {
            so_to: cat(a.1).to_string(),
            so_thua: cat(b.1).to_string(),
            dt: cat(c.1).to_string(),
            md: cat_chu(t.cat(o_md.0, o_md.1), " |").to_string(),
            o_to: o(a),
            o_thua: o(b),
            o_dt: o(c),
            o_md,
            chu_o_to: None,
            ghi: String::new(),
        });
        i += 4;
        if sau.get(i).is_some_and(|x| dau_la_thoi_han(x.1)) {
            i += 1;
        }
    }
    ra
}

/// `BANG_2003_THOI_HAN_RE.match(s)`
fn dau_la_thoi_han(s: &str) -> bool {
    re!(THOI_HAN_DAU, r"^~*\|?~*(?:lau~*dai|den~+|\d{1,2}/\d{4})");
    THOI_HAN_DAU.is_match(s)
}

/// `_o_bang`: khoảng các ô của dòng "a | b | c"
fn cac_o(p: usize, l: &str, bo_o_dau: bool) -> Vec<Khoang> {
    let mut ra = Vec::new();
    let mut s = 0;
    for o in l.split('|') {
        let dau = trai(o);
        ra.push((p + s + dau, p + s + dau.max(dai(bo_phai(o)))));
        s += dai(o) + 1;
    }
    if bo_o_dau && l.trim_start_matches(la_trang).starts_with('|') {
        ra.remove(0);
    }
    ra
}

/// `so(span, mau)`: số đọc theo mẫu trong ô; không khớp → rỗng
fn so_trong_o(t: &Van, (a, b): Khoang, mau: &Mau) -> Kq<(String, Khoang)> {
    let o = t.cat(a, b);
    let f = fold(o);
    let v = Van::moi(cat(&f));
    let Some(m) = mau.tim(&v)? else {
        return Ok((String::new(), (a, a)));
    };
    let g = usize::from(m.khoang(1).is_some());
    let goc = a + trai(o);
    let (s, e) = (goc + m.dau(g), goc + m.het(g));
    Ok((t.cat(s, e).to_string(), (s, e)))
}

/// `_dong_bang_2003_o`: dòng bảng mẫu 2003 không có số tờ / thửa ở hai cột đầu
fn dong_theo_o(t: &Van, p: usize, l: &str) -> Kq<Option<Dong2003>> {
    if l.matches('|').count() < 3 {
        return Ok(None);
    }
    let cells = cac_o(p, l, false);
    let &[a, b, c, d, ..] = &cells[..] else {
        return Ok(None);
    };
    let md = cat(t.cat(d.0, d.1)).to_string();
    let dt = cat(t.cat(c.0, c.1)).to_string();
    if md.is_empty() || dt.is_empty() || md.starts_with(la_d) || dau_la_thoi_han(&fold(&md)) {
        return Ok(None);
    }
    let (mut so_to, mut o_to) = so_trong_o(t, a, &SO_O)?;
    let (mut so_thua, mut o_thua) = so_trong_o(t, b, &SO_SAU_GACH)?;
    let mut ghi = String::new();
    if so_to.is_empty() && !so_thua.is_empty() {
        (so_to, o_to) = so_trong_o(t, a, &SO_SAU_TEN)?;
        if !so_to.is_empty() {
            ghi = cat(t.cat(a.0, a.1)).to_string();
        }
    }
    if so_to.is_empty() && so_thua.is_empty() {
        let v = Van::moi(fold(l));
        if let Some(m) = GHI_THEM.tim_tu(&v, c.0 - p)? {
            so_to = m.chu(1).to_string();
            o_to = (p + m.dau(1), p + m.het(1));
            so_thua = m.chu(2).to_string();
            o_thua = (p + m.dau(2), p + m.het(2));
            let them = GHI_THEM_SAU.dau_tu(&v, m.het(0))?.map_or(m.het(0), |x| x.het(0));
            ghi = cat(t.cat(p + m.dau(0), p + them)).to_string();
        }
    }
    Ok(Some(Dong2003 {
        so_to,
        so_thua,
        dt,
        md,
        o_to,
        o_thua,
        o_dt: c,
        o_md: d,
        chu_o_to: Some(cat(t.cat(a.0, a.1)).to_string()),
        ghi,
    }))
}

// ---------------------------------------------------------------- mẫu 2009
mau!(
    HEAD_2009,
    r"^[ \t|]*to\s*ban\s*do(?:\s*so)?\s*\|\s*(?:so\s*)?thua(?:\s*dat)?(?:\s*so)?\s*\|[^\n]*dien\s*tich[^\n]*$",
    "m"
);
re!(COT_TO, r"to~*ban~*do");
re!(COT_THUA, r"thua");
re!(COT_DT, r"dien~*tich");
re!(COT_MD, r"muc~*dich");
re!(COT_TH, r"thoi~*han");
re!(COT_NG, r"nguon~*goc");
re!(DONG_KE, r"^[~|:\-]+$");
re!(TO_O, r"^\d{1,5}$");
re!(THUA_O, r"^\d{1,5}[a-z]?$");
re!(DT_O, r"^\d[\d.,]*$");
mau!(TO_SAU_CHU, r"^[^\d|]*?\s(\d{1,5})\z");

/// Cột của bảng mẫu 2009 (thứ tự xét tên cột như bản Python).
pub const COT: [&str; 6] = ["to", "thua", "dt", "md", "th", "ng"];

/// Một dòng bảng mẫu 2009: khoảng của từng cột theo [`COT`].
pub type Dong2009 = [Option<Khoang>; 6];

/// `_bang_2009` → (các dòng, khoảng dòng tiêu đề)
pub fn bang_2009(d: &Doc) -> Kq<(Vec<Dong2009>, Option<Khoang>)> {
    let t = &d.t;
    let Some((dau, het)) = HEAD_2009.tim(&d.f)?.and_then(|m| m.khoang(0)) else {
        return Ok((Vec::new(), None));
    };
    let head = d.f.cat(dau, het);
    let kieu_md = head.trim_start_matches(la_trang).starts_with('|');
    let mut cot: [Option<usize>; 6] = [None; 6];
    let mau_cot = [&COT_TO, &COT_THUA, &COT_DT, &COT_MD, &COT_TH, &COT_NG];
    for (i, o) in cat_chu(cat(head), "|").split('|').enumerate() {
        if let Some(k) = (0..6).find(|&k| cot[k].is_none() && mau_cot[k].is_match(o)) {
            cot[k] = Some(i);
        }
    }
    let mut ra = Vec::new();
    let mut p = het + 1;
    for l in t.tu(p).split('\n') {
        let dau_dong = p;
        p += dai(l) + 1;
        if cat_chu(l, " |").is_empty() || DONG_KE.is_match(l) {
            continue;
        }
        let cells = cac_o(dau_dong, l, kieu_md);
        let mut o: Dong2009 = cot.map(|c| c.and_then(|i| cells.get(i).copied()));
        if let Some((s, e)) = o[0] {
            let v = Van::moi(t.cat(s, e));
            if let Some(m) = TO_SAU_CHU.tim(&v)? {
                o[0] = Some((s + m.dau(1), e));
            }
        }
        let chu = |k: usize| o[k].map_or("", |(s, e)| t.cat(s, e));
        if !(TO_O.is_match(chu(0)) && THUA_O.is_match(&fold(chu(1))) && DT_O.is_match(chu(2))) {
            break;
        }
        ra.push(o);
    }
    Ok((ra, Some((dau, het))))
}
