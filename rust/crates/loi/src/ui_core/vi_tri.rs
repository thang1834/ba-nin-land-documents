//! Vị trí ô dữ liệu trên ảnh trang, ước lượng theo văn bản OCR (ui/core/ra_soat.py: khop_gia_tri, vi_tri_o).

use unicode_normalization::UnicodeNormalization;
use unicode_normalization::char::canonical_combining_class;

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;
use crate::py::{self, cac_tu, cat, dai, gop_trang, la_d, la_trang, la_tu};
use crate::ui_core::o::{self, chi_chu, dat, get, la_ngay, tu};
use crate::ui_core::ra_soat::{COT_LOAI_DAT, DATE_COLS, NUM_COLS, TEXT_COLS, cot_form};

fn neo_o(c: &str) -> &'static [&'static str] {
    match c {
        "C" => &["so phat hanh", "seri"],
        "D" => &["ngay", "thang"],
        "E" => &["so vao so"],
        "H" => &["ong ", "ba ", "ho va ten", "nguoi su dung dat"],
        "I" => &["cccd", "cmnd", "dinh danh", "so / no", "can cuoc"],
        "J" => &["ngay sinh", "sinh nam", "nam sinh"],
        "K" => &["gioi tinh"],
        "L" => &["thuong tru", "dia chi"],
        "M" | "N" => &["nguoi su dung dat"],
        "O" | "R" => &["bien dong", "chuyen nhuong", "thua ke", "tang cho"],
        "P" => &["bien dong", "cccd", "cmnd"],
        "Q" => &["bien dong", "dia chi"],
        "T" | "V" => &["to ban do"],
        "U" | "W" => &["thua dat so", "thua so"],
        "X" => &["dia chi thua", "dia chi"],
        "Z" | "AE" | "AJ" => &["loai dat", "muc dich"],
        "AA" | "AF" | "AK" => &["dien tich"],
        "AB" | "AG" | "AL" => &["nguon goc"],
        "AZ" => &["cmnd", "cccd"],
        _ => &[],
    }
}

fn ten_loai_dat(ma: &str) -> Option<&'static str> {
    Some(match ma {
        "ONT" => "o tai nong thon",
        "ODT" => "o tai do thi",
        "CLN" => "cay lau nam",
        "LUC" | "LUK" => "trong lua",
        "BHK" => "hang nam",
        "NTS" => "thuy san",
        "RSX" => "rung san xuat",
        "DGT" => "giao thong",
        _ => return None,
    })
}

/// `ra_soat._gon`: bỏ dấu, chữ thường, gọn khoảng trắng
pub fn gon(s: &str) -> String {
    let bo: String = s
        .nfd()
        .map(|c| match c {
            'đ' => 'd',
            'Đ' => 'D',
            _ => c,
        })
        .filter(|&c| canonical_combining_class(c) == 0)
        .collect();
    cat(&gop_trang(&bo.to_lowercase())).to_string()
}

/// (ngày, tháng, năm) của ô ngày; chỉ năm → không ngày tháng (`ra_soat._ngay_o`)
pub struct NgayO {
    pub ngay_thang: Option<(i64, i64)>,
    pub nam: i64,
}

pub fn ngay_o(v: &V) -> Kq<Option<NgayO>> {
    let du = |d: i64, m: i64, nam: i64| NgayO {
        ngay_thang: Some((d, m)),
        nam,
    };
    if let Some(Ngay { nam, thang, ngay }) = la_ngay(v)? {
        return Ok(Some(du(i64::from(ngay), i64::from(thang), i64::from(nam))));
    }
    let s = v.str_hoac()?;
    let s = cat(&s);
    let ba = |dau: char, so: [(usize, usize); 3]| {
        let p: Vec<&str> = s.split(dau).collect();
        let dung = p.len() == 3
            && p.iter()
                .zip(so)
                .all(|(x, (it, nhieu))| x.chars().all(la_d) && (it..=nhieu).contains(&dai(x)));
        let so = |i: usize| p.get(i).and_then(|x| py::so_nguyen(x));
        dung.then(|| Some([so(0)?, so(1)?, so(2)?])).flatten()
    };
    if let Some([y, m, d]) = ba('-', [(4, 4), (1, 2), (1, 2)]) {
        return Ok(Some(du(d, m, y)));
    }
    if let Some([d, m, y]) = ba('/', [(1, 2), (1, 2), (4, 4)]) {
        return Ok(Some(du(d, m, y)));
    }
    let nam = crate::ngay::nam_sinh(s); // `(18|19|20)\d\d`
    Ok(py::so_nguyen(nam).map(|nam| NgayO { ngay_thang: None, nam }))
}

/// Chỗ `k` trong `g` mà phần trước thỏa `truoc`, phần sau thỏa `sau`.
fn co_cho(g: &str, k: &str, truoc: impl Fn(&str) -> bool, sau: impl Fn(&str) -> bool) -> bool {
    let mut tu = 0;
    while let Some(i) = g.get(tu..).and_then(|x| x.find(k)) {
        let i = tu + i;
        let (t, s) = (g.get(..i).unwrap_or(""), g.get(i + k.len()..).unwrap_or(""));
        if truoc(t) && sau(s) {
            return true;
        }
        tu = i + dai_ky(g, i);
    }
    false
}

/// Số byte của ký tự ở i.
fn dai_ky(g: &str, i: usize) -> usize {
    g.get(i..).and_then(|x| x.chars().next()).map_or(1, char::len_utf8)
}

fn khong_so_truoc(t: &str) -> bool {
    !t.ends_with(la_d)
}

fn khong_so_sau(s: &str) -> bool {
    !s.starts_with(la_d)
}

/// `(?<!\d)0?n(?!\d)`
fn co_ngay_thang(g: &str, n: i64) -> bool {
    let k = n.to_string();
    let truoc = |t: &str| khong_so_truoc(t) || t.strip_suffix('0').is_some_and(khong_so_truoc);
    co_cho(g, &k, truoc, khong_so_sau)
}

/// `(?<!\w)k(?!\w)`
fn co_tu(g: &str, k: &str) -> bool {
    co_cho(g, k, |t| !t.ends_with(la_tu), |s| !s.starts_with(la_tu))
}

fn co_so(g: &str, x: f64) -> Kq<bool> {
    let truoc = |t: &str| !t.ends_with(|c| la_d(c) || c == '.' || c == ',');
    if x.fract() == 0.0 {
        // `(?<![\d.,])n(?:[.,]0+)?(?!\d|[.,]\d)`
        let n = if x == 0.0 { "0".to_string() } else { format!("{x:.0}") };
        let het = |s: &str| !s.starts_with(la_d) && !s.strip_prefix(['.', ',']).is_some_and(|t| t.starts_with(la_d));
        let sau = |s: &str| {
            het(s)
                || s.strip_prefix(['.', ',']).is_some_and(|t| {
                    let con = t.trim_start_matches('0');
                    con.len() < t.len() && het(con)
                })
        };
        return Ok(co_cho(g, &n, truoc, sau));
    }
    let r = py::repr(x);
    let Some((a, b)) = r.split_once('.') else {
        return khong_chac("repr của số không có dấu chấm");
    };
    // `(?<![\d.,])a[.,]b0*(?!\d)`
    Ok(co_cho(g, a, truoc, |s| {
        let con = s.strip_prefix(['.', ',']).and_then(|t| t.strip_prefix(b));
        con.is_some_and(|t| khong_so_sau(t.trim_start_matches('0')))
    }))
}

fn bo_khac_tu(s: &str) -> String {
    s.chars().filter(|&c| la_tu(c)).collect()
}

/// `ra_soat.khop_gia_tri`: dòng văn bản đã gọn `g` có chứa giá trị `v` của cột `c`
#[allow(clippy::cast_precision_loss, clippy::cast_sign_loss, clippy::cast_possible_truncation)] // vài chục từ
pub fn khop_gia_tri(c: &str, v: &V, g: &str) -> Kq<bool> {
    if DATE_COLS.contains(&c) {
        let Some(n) = ngay_o(v)? else { return Ok(false) };
        if !co_cho(g, &n.nam.to_string(), khong_so_truoc, khong_so_sau) {
            return Ok(false);
        }
        return Ok(n.ngay_thang.is_none_or(|(d, m)| co_ngay_thang(g, d) && co_ngay_thang(g, m)));
    }
    if NUM_COLS.contains(&c) {
        return match py::float(&v.str()?.replace(',', ".")) {
            Some(x) if !x.is_finite() => khong_chac("số không hữu hạn"),
            Some(x) => co_so(g, x),
            None => Ok(false),
        };
    }
    let chu = v.str_hoac()?;
    let gv = gon(&chu);
    if gv.is_empty() {
        return Ok(false);
    }
    if COT_LOAI_DAT.contains(&c) {
        let co_ten = ten_loai_dat(&cat(&chu).to_uppercase()).is_some_and(|t| g.contains(t));
        let az = |c: char| c.is_ascii_lowercase();
        return Ok(co_ten || co_cho(g, &gv, |t| !t.ends_with(az), |s| !s.starts_with(az)));
    }
    if TEXT_COLS.contains(&c) {
        let so = bo_khac_tu(&gv);
        return Ok(match dai(&so) {
            0 => false,
            1..=3 => co_tu(g, &so),
            _ => bo_khac_tu(g).contains(&so),
        });
    }
    if if dai(&gv) >= 3 { g.contains(&gv) } else { co_tu(g, &gv) } {
        return Ok(true);
    }
    let tu: Vec<&str> = cac_tu(&gv).filter(|t| dai(t) >= 2).collect();
    let can = 2.max((0.6 * tu.len() as f64).ceil() as usize);
    Ok(tu.len() >= 2 && tu.iter().filter(|t| g.contains(**t)).count() >= can)
}

/// `ra_soat._y_uoc_luong`: tâm dải ước lượng của dòng i trong các dòng đã gọn
#[allow(clippy::cast_precision_loss)]
pub fn y_uoc_luong(ds: &[(&str, String)], i: usize) -> f64 {
    let mut y = (i as f64 + 0.5) / ds.len() as f64;
    if ds.iter().take(2).any(|x| x.1.contains("cong hoa xa hoi")) {
        let muc1 = ds
            .iter()
            .position(|x| x.1.strip_prefix("1.").is_some_and(|t| t.starts_with(la_trang)));
        if let Some(j) = muc1.filter(|&j| i >= j) {
            y = y.max(0.3 + 0.025 * (i - j) as f64);
        }
    }
    py::lam_tron(y.min(0.97), 3)
}

/// Một trang của khung ảnh: khóa 'file#trang', 'gcn' / 'gt', văn bản OCR.
pub struct TrangAnh<'a> {
    pub k: &'a str,
    pub kind: &'a str,
    pub text: &'a str,
}

impl TrangAnh<'_> {
    pub fn tu_v(v: &V) -> Kq<TrangAnh<'_>> {
        match v.ds()? {
            [k, kind, text] => Ok(TrangAnh {
                k: chi_chu(k)?,
                kind: chi_chu(kind)?,
                text: if text.rong() { "" } else { chi_chu(text)? },
            }),
            _ => khong_chac("trang không đủ ba phần"),
        }
    }
}

/// `ra_soat.vi_tri_o`
pub fn vi_tri_o(row: &Tu, trang: &[TrangAnh], nguon: &Tu, khung: &Tu) -> Kq<Tu> {
    let mut dong_trang = Vec::with_capacity(trang.len());
    for t in trang {
        let ds: Vec<(&str, String)> = t.text.split('\n').filter(|d| !cat(d).is_empty()).map(|d| (d, gon(d))).collect();
        dong_trang.push((t, ds));
    }
    let la_trang_co = |v: &V| v.chu().is_some_and(|k| trang.iter().any(|t| t.k == k));
    let mut ra = Tu::default();
    for c in cot_form() {
        let (v, neo, nguon_c) = (get(row, c), neo_o(c), get(nguon, c));
        let mut tot: Option<(u8, &str, f64, &str)> = None;
        if !v.trong() {
            let mut thu_tu: Vec<_> = dong_trang.iter().collect();
            thu_tu.sort_by_key(|(t, _)| (nguon_c.chu() != Some(t.k), (t.kind == "gt") != (c == "K")));
            for (t, ds) in thu_tu {
                for (i, (d, g)) in ds.iter().enumerate() {
                    let diem = if khop_gia_tri(c, v, g)? { 2 } else { 0 } + u8::from(neo.iter().any(|n| g.contains(n)));
                    if diem > tot.map_or(0, |x| x.0) {
                        tot = Some((diem, t.k, y_uoc_luong(ds, i), d));
                    }
                }
                if tot.is_some_and(|x| x.0 == 3) {
                    break;
                }
            }
        }
        let mut o_c = Tu::default();
        if let Some((_, k, y, dong)) = tot {
            dat(&mut o_c, "k", k);
            dat(&mut o_c, "y", y);
            dat(&mut o_c, "dong", dong);
        } else if la_trang_co(nguon_c) {
            dat(&mut o_c, "k", nguon_c.clone());
        }
        let h = get(khung, c);
        if h.co() && !v.trong() {
            let h = tu(h)?;
            let k = get(h, "k");
            if la_trang_co(k) {
                let b = bbox(o::o(h, "bbox")?)?;
                if !o_c.0.is_empty() && get(&o_c, "k").chu() != k.chu() {
                    o_c.0.retain(|x| x.0 != "dong");
                }
                let y = match b[..] {
                    [_, b1, _, b3, ..] => py::lam_tron((b1 + b3) / 2.0, 3),
                    _ => return khong_chac("hộp thiếu số"),
                };
                dat(&mut o_c, "k", k.clone());
                dat(&mut o_c, "bbox", b.into_iter().map(V::Thuc).collect::<Vec<V>>());
                dat(&mut o_c, "y", y);
            }
        }
        if !o_c.0.is_empty() {
            dat(&mut ra, c, V::Tu(o_c));
        }
    }
    Ok(ra)
}

/// `[round(float(x), 4) for x in bbox]`
fn bbox(v: &V) -> Kq<Vec<f64>> {
    let mot = |x: &V| match (o::so(x), x.chu().and_then(py::float)) {
        (Some(x), _) | (None, Some(x)) if x.is_finite() => Ok(py::lam_tron(x, 4)),
        _ => khong_chac("hộp không phải số"),
    };
    v.ds()?.iter().map(mot).collect()
}
