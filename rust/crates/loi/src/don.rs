//! Đơn đăng ký đất đai chưa có GCN: nhận trang, đọc trường, dựng dòng (scripts/ocr/don_dkdd.py).

use crate::chu::{fold, names_close, norm_name};
use crate::dia_chi;
use crate::gia::{Tu, V, tu};
use crate::loi::{Kq, khong_chac};
use crate::ma::{c_tu_to_thua, chu_in, la_cccd, ma_loai_dat_don, sach, so_to_thua};
use crate::mau::{Khop, Mau, Van, mau};
use crate::py::{self, cat, la_d, re};
use crate::quy_tac::{CAP_NGUON_GOC, LOAI_HO_SO, MA_LOAI_DAT_MAU, nguon_goc};
use crate::so::parse_area;
use crate::the;
use crate::trang::{Doc, Trang};

mau!(
    DON,
    r"don\s*dang\s*ky\s*dat\s*dai|nguoi\s*su\s*dung\s*dat,?\s*nguoi\s*quan\s*ly\s*dat|danh\s*sach\s*cac\s*thua\s*dat|thua\s*dat\s*dang\s*ky|nguoi\s*ke\s*khai|giay\s*to\s*nhan\s*than"
);
mau!(SO_THE, r"so\s*/\s*no\.?\s*:?\s*\d{9,12}|\bidvnm");

const REL_KHOP: &str = "Đơn ĐKĐĐ + CCCD cùng người";
const REL_LECH: &str = "Đơn ĐKĐĐ và thẻ CCCD lệch tên / số";
const REL_THIEU_GT: &str = "Đơn ĐKĐĐ, thiếu CCCD";
const REL_THIEU_DON: &str = "Chỉ có CCCD, không có trang đơn ĐKĐĐ";

/// `loai_trang`: 'DON', 'GT' hoặc ''
pub fn loai_trang(text: &str) -> Kq<&'static str> {
    let f = fold(text);
    Ok(if DON.co(&f)? {
        "DON"
    } else if the::la_the(&f)? || SO_THE.co(&f)? {
        "GT"
    } else {
        ""
    })
}

/// `ma_tu_don`: mã của thửa đầu tiên có đủ tờ + thửa
pub fn ma_tu_don(ma_xa: &str, don: &V) -> Kq<String> {
    if let Some(ds) = don.lay("thua").filter(|t| t.co()) {
        for t in ds.ds()? {
            let m = c_tu_to_thua(ma_xa, &t.gia_tri("so_to")?.str_hoac()?, &t.gia_tri("so_thua")?.str_hoac()?);
            if !m.is_empty() {
                return Ok(m);
            }
        }
    }
    Ok(String::new())
}

// ---------------------------------------------------------------- tách trường
/// `_field`: `value` None → nguyên văn đã gộp khoảng trắng
fn truong(raw: &str, value: Option<V>, pr: Option<&Trang>) -> V {
    let raw = py::noi_tu(raw);
    let src = pr.map(|p| tu! { "file" => p.file.as_str(), "page" => p.page, "bbox" => V::Rong, "conf" => V::Rong });
    let status = if raw.is_empty() { "trong" } else { "doc_duoc" };
    tu! { "raw" => raw.as_str(), "value" => value.unwrap_or_else(|| V::from(raw.as_str())), "src" => src, "status" => status }
}

/// `_field(_trong(raw), _trong(raw), pr)`
fn truong_in(raw: &str, pr: Option<&Trang>) -> V {
    let t = chu_in(raw);
    truong(&t, Some(V::from(t.as_str())), pr)
}

/// Lần khớp đầu tiên theo thứ tự trang → (nguyên văn các nhóm 1…n, trang).
fn tim<'a, const N: usize>(docs: &[Doc<'a>], mau: &Mau) -> Kq<([String; N], Option<&'a Trang>)> {
    for d in docs {
        if let Some(m) = mau.tim(&d.f)? {
            let o = |g: usize| d.t.cat(m.dau(g + 1), m.het(g + 1)).to_string();
            return Ok((std::array::from_fn(o), Some(d.pr)));
        }
    }
    Ok((std::array::from_fn(|_| String::new()), None))
}

re!(TOAN_SO_O, r"^\d{1,5}[a-zA-Z]?$");
mau!(TRONG_NGOAC, r"\[[^\]]*\]");
mau!(CUM_SO, r"\d{1,5}[a-zA-Z]?(?![\w])");

/// `_so_viet_tay` → (giá trị, ghi chú)
fn so_viet_tay(raw: &str, la_to: bool) -> Kq<(String, String)> {
    let v = Van::moi(TRONG_NGOAC.thay(raw, " ")?);
    let cum = CUM_SO.moi_cho(&v)?;
    let cum: Vec<&str> = cum.iter().map(|m| m.chu(0)).collect();
    let (Some(dau), Some(cuoi)) = (cum.first(), cum.last()) else {
        return Ok(Default::default());
    };
    if cum.len() == 1 {
        let v = so_to_thua(dau).to_string();
        let n = v.chars().filter(|&c| la_d(c)).count();
        let ghi = if la_to && n >= 4 {
            format!("Số tờ {v} có {n} chữ số: có thể là tờ cũ và tờ BĐĐC viết liền — đối chiếu ảnh, sửa T")
        } else {
            String::new()
        };
        return Ok((v, ghi));
    }
    let goc = py::noi_tu(py::cat_chu(&sach(v.str()), " .·…_-"));
    if la_to {
        let ghi = format!("Tờ bản đồ ghi nhiều số (\"{goc}\"): lấy {cuoi} (tờ BĐĐC), số trước là tờ cũ — đối chiếu ảnh");
        return Ok((so_to_thua(cuoi).to_string(), ghi));
    }
    Ok((
        String::new(),
        format!("Thửa đất số ghi nhiều số (\"{goc}\"): chưa rõ thửa nào — xem ảnh, điền U"),
    ))
}

mau!(
    BANG_ONG,
    r"^\s*\|?\s*(\d{1,3})\s*\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*?)\s*\|?\s*\z"
);
mau!(
    BANG_PHANG,
    r"^\s*(\d{1,3})\s+(\d{1,5}[a-zA-Z]?)\s+(\d{1,5}[a-zA-Z]?)\s+(.+?)\s+(\d[\d.,]*)\s+([A-Z]{2,4})(?![A-Za-z])\s*(.*)\z"
);

/// Một hàng của bảng danh sách thửa.
struct Hang<'a> {
    thua: String,
    to: String,
    dc: String,
    dt: String,
    md: String,
    th: String,
    ng: String,
    pr: &'a Trang,
}

/// `_hang_bang`
fn hang_bang<'a>(docs: &[Doc<'a>]) -> Kq<Vec<Hang<'a>>> {
    let mut ra = Vec::new();
    for d in docs {
        for dong in py::cac_dong(d.t.str()) {
            let v = Van::moi(dong);
            let o = |m: &Khop, g: usize| cat(m.chu(g)).to_string();
            let hang = if let Some(m) = BANG_ONG.tim(&v)? {
                let [thua, to, dc, dt, md, th, ng] = [2, 3, 4, 5, 6, 7, 8].map(|g| o(&m, g));
                let pr = d.pr;
                Hang {
                    thua,
                    to,
                    dc,
                    dt,
                    md,
                    th,
                    ng,
                    pr,
                }
            } else if let Some(m) = BANG_PHANG.tim(&v)? {
                let [thua, to, dc, dt, md, con] = [2, 3, 4, 5, 6, 7].map(|g| o(&m, g));
                let (th, ng) = con.split_once('|').unwrap_or((&con, ""));
                let (th, ng) = (cat(th).to_string(), cat(ng).to_string());
                let pr = d.pr;
                Hang {
                    thua,
                    to,
                    dc,
                    dt,
                    md,
                    th,
                    ng,
                    pr,
                }
            } else {
                continue;
            };
            if TOAN_SO_O.is_match(&hang.thua) {
                ra.push(hang);
            }
        }
    }
    Ok(ra)
}

mau!(HO_TEN, r"ho\s*va\s*ten[^:\n]*:\s*([^\n]+)", "i");
mau!(NAM_SINH, r"\s*,?\s*nam\s*sinh\b", "i");
mau!(
    CCCD,
    r"(?:giay\s*to\s*nhan\s*than[^\n]*?)?\b(?:cccd|can\s*cuoc|cmnd)\s*[:\s]*(\d{9,12})",
    "i"
);
mau!(DIA_CHI_CHU, r"(?:c\)\s*)?dia\s*chi\s*\(4\)\s*:\s*([^\n]+)", "i");
mau!(DIEN_THOAI, r"dien\s*thoai[^:\n]*:\s*([^\n]*?)\s*(?:hop\s*thu|\n?\z)", "i");
mau!(TONG_SO_THUA, r"tong\s*so\s*thua\s*dat\s*:\s*(\d+)", "i");
mau!(
    NGAY_KY,
    r"ngay\s*([^\n]{0,6}?)\s*thang\s*([^\n]{0,6}?)\s*nam\s*(\d{4}|[.…_]{2,})",
    "i"
);
mau!(
    THUA_TO,
    r"thua\s*dat\s*so\s*:\s*([^\n]*?)\s*;?\s*to\s*ban\s*do(?:\s*so)?\s*:\s*([^\n]+)",
    "i"
);
mau!(DIA_CHI_THUA, r"(?:b\)\s*)?dia\s*chi\s*\(5\)\s*:\s*([^\n]+)", "i");
mau!(DIEN_TICH, r"dien\s*tich\s*\(6\)\s*:\s*([\d.,]+)\s*m", "i");
mau!(
    MUC_DICH,
    r"muc\s*dich\s*\(7\)\s*:\s*([^\n]+?)\s*,?\s*tu\s*thoi\s*diem\s*:?\s*([^\n]*)",
    "i"
);
mau!(THOI_HAN, r"thoi\s*han[^\n(]*\(8\)\s*:\s*([^\n]*)", "i");
mau!(NGUON_GOC, r"nguon\s*goc[^\n(]*\(9\)\s*:\s*([^\n]*)", "i");

/// `parse_don_pages`
pub fn parse_don_pages(pages: &[Trang]) -> Kq<V> {
    let pages: Vec<&Trang> = pages.iter().filter(|p| p.status == "ok" && !cat(&p.text).is_empty()).collect();
    let docs = pages.iter().map(|p| Doc::moi(p)).collect::<Kq<Vec<_>>>()?;
    let docs = &docs[..];
    let mut issues: Vec<String> = Vec::new();
    let mut thua_ds: Vec<V> = Vec::new();
    let mut don = tu! { "trang" => i64::try_from(pages.len()).unwrap_or(i64::MAX), "issues" => V::Rong, "thua" => V::Rong };

    let ([raw], pr) = tim(docs, &HO_TEN)?;
    let v = Van::moi(fold(&raw));
    if v.dai() != py::dai(&raw) {
        return khong_chac("chữ đổi độ dài khi bỏ dấu");
    }
    let goc = Van::moi(raw.as_str());
    let ten = chu_in(NAM_SINH.tim(&v)?.map_or(goc.str(), |m| goc.cat(0, m.dau(0))));
    don.dat("ho_ten", truong(&ten, Some(V::Chu(ten.to_uppercase())), pr));
    let ([raw], pr) = tim(docs, &CCCD)?;
    don.dat("so_cccd", truong(&raw, Some(V::from(cat(&raw))), pr));
    let ([raw], pr) = tim(docs, &DIA_CHI_CHU)?;
    don.dat("dia_chi_chu", truong_in(&raw, pr));
    let ([raw], pr) = tim(docs, &DIEN_THOAI)?;
    don.dat("dien_thoai", truong_in(&raw, pr));
    let ([raw], pr) = tim(docs, &TONG_SO_THUA)?;
    let mut so_thua = None;
    if py::isdigit(cat(&raw)) {
        so_thua = py::so_nguyen(cat(&raw));
        if so_thua.is_none() {
            return khong_chac("tổng số thửa quá dài");
        }
    }
    don.dat("so_luong_thua", truong(&raw, so_thua.map(V::So), pr));
    let (raws, pr) = tim::<3>(docs, &NGAY_KY)?;
    let ky = raws.map(|x| chu_in(&x));
    let raw = match pr {
        Some(_) => ky.clone().map(|x| if x.is_empty() { "…".to_string() } else { x }).join("/"),
        None => String::new(),
    };
    let gt = if ky.iter().any(String::is_empty) {
        String::new()
    } else {
        ky.join("/")
    };
    don.dat("ngay_ky", truong(&raw, Some(V::Chu(gt)), pr));

    let (raws, pr1) = tim::<2>(docs, &THUA_TO)?;
    let ([raw_dc], pr_dc) = tim(docs, &DIA_CHI_THUA)?;
    let ([raw_dt], pr_dt) = tim(docs, &DIEN_TICH)?;
    let ([raw_md, thoi_diem], pr_md) = tim(docs, &MUC_DICH)?;
    let ([raw_th], pr_th) = tim(docs, &THOI_HAN)?;
    let ([raw_ng], pr_ng) = tim(docs, &NGUON_GOC)?;
    don.dat("thoi_diem", truong_in(&thoi_diem, pr_md));
    let hang = hang_bang(docs)?;
    let dien_tich = |raw: &str, pr| truong(raw, parse_area(raw).map(V::Thuc), pr);
    if !hang.is_empty() {
        for h in &hang {
            let p = Some(h.pr);
            thua_ds.push(tu! {
                "so_thua" => truong(&h.thua, Some(V::from(so_to_thua(&h.thua))), p),
                "so_to" => truong(&h.to, Some(V::from(so_to_thua(&h.to))), p),
                "dia_chi" => truong(&h.dc, Some(V::Chu(chu_in(&h.dc))), p),
                "dien_tich" => dien_tich(&h.dt, p),
                "loai_dat" => truong(&h.md, Some(V::Chu(ma_loai_dat_don(&h.md))), p),
                "thoi_han" => truong(&h.th, Some(V::Chu(chu_in(&h.th))), p),
                "nguon_goc" => truong(&h.ng, Some(V::Chu(chu_in(&h.ng))), p),
            });
        }
        // không đọc được tổng số thửa: bản Python cũng so (với '') nên vẫn ghi chú, chỗ số để trống
        if so_thua != i64::try_from(hang.len()).ok() {
            issues.push(format!(
                "Đơn ghi tổng số thửa {} nhưng bảng danh sách đọc được {} hàng: đối chiếu ảnh",
                so_thua.map_or(String::new(), |n| n.to_string()),
                hang.len()
            ));
        }
    } else if pr1.is_some() || !raw_dt.is_empty() || !raw_dc.is_empty() {
        let (thua, ghi_thua) = so_viet_tay(&raws[0], false)?;
        let (to, ghi_to) = so_viet_tay(&raws[1], true)?;
        issues.extend([ghi_thua, ghi_to].into_iter().filter(|x| !x.is_empty()));
        thua_ds.push(tu! {
            "so_thua" => truong(&raws[0], Some(V::Chu(thua)), pr1),
            "so_to" => truong(&raws[1], Some(V::Chu(to)), pr1),
            "dia_chi" => truong_in(&raw_dc, pr_dc),
            "dien_tich" => dien_tich(&raw_dt, pr_dt),
            "loai_dat" => truong(&raw_md, Some(V::Chu(ma_loai_dat_don(&raw_md))), pr_md),
            "thoi_han" => truong_in(&raw_th, pr_th),
            "nguon_goc" => truong_in(&raw_ng, pr_ng),
        });
    }
    if pages.is_empty() {
        issues.push("Không có trang đơn ĐKĐĐ đọc được".to_string());
    } else if thua_ds.is_empty() {
        issues.push("Không đọc được thửa / tờ nào trên đơn (mục 2 hoặc bảng danh sách thửa): xem ảnh, điền T/U".to_string());
    }
    don.dat("issues", issues);
    don.dat("thua", thua_ds);
    Ok(don)
}

// ---------------------------------------------------------------- dòng BIEU 01
fn so_the(p: &V) -> Kq<String> {
    p.lay("so_dinh_danh").map_or(Ok(String::new()), V::str_hoac)
}

fn ten_the(p: &V) -> Kq<&str> {
    p.o("ho_ten")?.chu_khoa("value")
}

/// Hai số là một: bằng nhau, hoặc số ngắn là hậu tố của số kia.
fn hau_to(a: &str, b: &str) -> bool {
    a.ends_with(b) || b.ends_with(a)
}

/// `_chon_nguoi` → (vị trí thẻ, cách khớp)
fn chon_nguoi(don: &V, persons: &[V]) -> Kq<(Option<usize>, &'static str)> {
    let so = don.o("so_cccd")?.chu_khoa("value")?;
    let ten = don.o("ho_ten")?.chu_khoa("value")?;
    for (i, p) in persons.iter().enumerate() {
        let s = so_the(p)?;
        if !so.is_empty() && !s.is_empty() && (s == so || (py::dai(&s) != py::dai(so) && hau_to(&s, so))) {
            return Ok((Some(i), "số"));
        }
    }
    if !ten.is_empty() {
        for (i, p) in persons.iter().enumerate() {
            if norm_name(ten_the(p)?) == norm_name(ten) {
                return Ok((Some(i), "tên"));
            }
        }
        for (i, p) in persons.iter().enumerate() {
            if names_close(ten_the(p)?, ten) {
                return Ok((Some(i), "tên gần giống"));
            }
        }
    }
    Ok(if persons.len() == 1 {
        (Some(0), "thẻ duy nhất")
    } else {
        (None, "")
    })
}

/// `', '.join(files.get(k, []))`
pub(crate) fn ten_file(files: &V, k: &str) -> Kq<String> {
    let Some(ds) = files.lay(k) else {
        return Ok(String::new());
    };
    let mut ra = Vec::new();
    for x in ds.ds()? {
        match x.chu() {
            Some(s) => ra.push(s),
            None => return khong_chac("tên file"),
        }
    }
    Ok(ra.join(", "))
}

/// `str(d.get(k, md))`
pub(crate) fn str_khoa(d: &V, k: &str, md: &str) -> Kq<String> {
    match d.that() {
        V::Tu(t) => t.lay(k).map_or_else(|| Ok(md.to_string()), V::str),
        _ => khong_chac("không phải dict"),
    }
}

/// Danh sách chuỗi của `d.get(k) or []`
pub(crate) fn cac_chu(d: &V, k: &str) -> Kq<Vec<String>> {
    let Some(ds) = d.lay(k).filter(|x| x.co()) else {
        return Ok(Vec::new());
    };
    let mot = |x: &V| x.chu().map_or_else(|| khong_chac("ghi chú"), |s| Ok(s.to_string()));
    ds.ds()?.iter().map(mot).collect()
}

/// `build_rows_don` → (các dòng, ghi chú của hồ sơ)
pub fn build_rows_don(
    ma: &str,
    don: &V,
    persons: &[V],
    orphans: &[V],
    files: &V,
    ma_xa: &str,
    so_trang: &str,
) -> Kq<(Vec<V>, Vec<String>)> {
    let mut issues = cac_chu(don, "issues")?;
    let (gcn_file, gt_file) = (ten_file(files, "GCN")?, ten_file(files, "GT")?);
    let (vt, cach) = chon_nguoi(don, persons)?;
    let p = vt.and_then(|i| persons.get(i));
    let (ten_don, so_don) = (don.o("ho_ten")?.chu_khoa("value")?, don.o("so_cccd")?.chu_khoa("value")?);
    if persons.is_empty() {
        issues.push("Không có thẻ CCCD đọc được trong hồ sơ: H/I/J/K/L theo đơn, xem ảnh".to_string());
    }
    for o in orphans {
        let them = match o {
            V::Tu(_) => format!(": {} trang {}", str_khoa(o, "file", "")?, str_khoa(o, "page", "")?),
            _ => String::new(),
        };
        issues.push(format!("Thẻ CCCD không đọc được số định danh{them}"));
    }
    let co_trang = don.co_khoa("trang");
    let mut rel = match p {
        Some(_) => REL_KHOP,
        None if co_trang => REL_THIEU_GT,
        None => REL_THIEU_DON,
    };
    let so_gt = p.map_or(Ok(String::new()), so_the)?;
    let ten_gt = p.map_or(Ok(""), ten_the)?;
    if p.is_some() {
        if !ten_don.is_empty() && !ten_gt.is_empty() && norm_name(ten_don) != norm_name(ten_gt) {
            let gan = if cach == "tên gần giống" {
                " (gần giống — OCR có thể sai một chữ)"
            } else {
                ""
            };
            issues.push(format!(
                "Tên trên đơn \"{ten_don}\" khác thẻ CCCD \"{ten_gt}\"{gan}: H theo thẻ, xem ảnh"
            ));
            rel = REL_LECH;
        }
        if !so_don.is_empty() && !so_gt.is_empty() && so_don != so_gt && !hau_to(&so_gt, so_don) {
            issues.push(format!("Số CCCD trên đơn {so_don} khác thẻ {so_gt}: I theo thẻ, xem ảnh"));
            rel = REL_LECH;
        }
        if cach == "thẻ duy nhất" && (!ten_don.is_empty() || !so_don.is_empty()) {
            issues.push("Thẻ CCCD không khớp tên / số trên đơn, hồ sơ chỉ có một thẻ nên vẫn ghép: xem ảnh".to_string());
            rel = REL_LECH;
        }
        let mut khac = Vec::new();
        for (_, x) in persons.iter().enumerate().filter(|(i, _)| Some(*i) != vt) {
            let so = so_the(x)?;
            khac.push(format!(
                "{} ({})",
                x.gia_tri("ho_ten")?.str()?,
                if so.is_empty() { "?" } else { &so }
            ));
        }
        if !khac.is_empty() {
            issues.push(format!(
                "Hồ sơ có thêm thẻ CCCD không phải người kê khai (không lập dòng): {}",
                khac.join("; ")
            ));
        }
    }
    if !co_trang {
        issues.push("Không có trang đơn ĐKĐĐ: C/T/U/X/Z/AA trống".to_string());
    }
    let h = if ten_gt.is_empty() {
        don.gia_tri("ho_ten")?.clone()
    } else {
        V::from(ten_gt)
    };
    let i_ = if so_gt.is_empty() {
        don.gia_tri("so_cccd")?.clone()
    } else {
        V::from(so_gt.as_str())
    };
    let j = match p {
        Some(p) => p.gia_tri("ngay_sinh")?.ngay().map_or_else(|| V::from(""), V::Ngay),
        None => V::from(""),
    };
    let k = match p {
        Some(p) => p.gia_tri("gioi_tinh")?.clone(),
        None => V::from(""),
    };
    let tt_the = p.map_or(Ok(None), |p| p.gia_tri("thuong_tru").map(|x| Some(x).filter(|x| x.co())))?;
    let l = match tt_the {
        Some(x) => x.clone(),
        None => don.gia_tri("dia_chi_chu")?.clone(),
    };
    let chung = ghi_chu_chung(p, ten_gt, ten_don, &i_.str_hoac()?, &j, &k, &l, tt_the.is_some())?;
    let mut rows = Vec::new();
    let thua_ds = match don.lay("thua").filter(|t| t.co()) {
        Some(t) => t.ds()?.iter().map(Some).collect(),
        None => vec![None],
    };
    let so_trang = if so_trang.is_empty() {
        format!("{} / {}", str_khoa(don, "trang", "0")?, str_khoa(files, "_gt_pages", "0")?)
    } else {
        so_trang.to_string()
    };
    for thua in thua_ds {
        let o = |k: &str| match thua {
            Some(t) => t.gia_tri(k).cloned(),
            None => Ok(V::from("")),
        };
        let (t, u) = (o("so_to")?, o("so_thua")?);
        let aa = Some(o("dien_tich")?).filter(|v| !v.rong()).unwrap_or_else(|| V::from(""));
        let mut fs = Tu::default();
        let mut ghi = chung.clone();
        let mut r = tu! {
            "B" => ma_xa, "C" => c_tu_to_thua(ma_xa, &t.str_hoac()?, &u.str_hoac()?), "D" => "", "E" => "",
            "H" => h.clone(), "I" => i_.clone(), "J" => j.clone(), "K" => k.clone(), "L" => l.clone(), "M" => "Cá nhân", "N" => "Cá nhân",
            "O" => "", "P" => "", "Q" => "", "R" => "",
            "T" => t, "U" => u.clone(), "V" => "", "W" => "",
            "X" => dia_chi::goc(&o("dia_chi")?.str_hoac()?), "Z" => o("loai_dat")?, "AA" => aa, "AB" => o("nguon_goc")?,
            "AE" => "", "AF" => "", "AG" => "", "AJ" => "", "AK" => "", "AL" => "", "AY" => "Loại 5", "AZ" => "",
            "_loai_ho_so" => LOAI_HO_SO, "_ma_ho_so" => ma, "_file_gcn" => gcn_file.as_str(), "_file_gt" => gt_file.as_str(), "_rel" => rel,
            "_so_trang" => so_trang.as_str(), "_thoi_han" => o("thoi_han")?, "_thoi_diem" => don.gia_tri("thoi_diem")?.clone(),
            "_issues" => V::Rong, "_fields_src" => V::Rong,
        };
        for (z, ng) in CAP_NGUON_GOC {
            let gt = r.o(z)?.clone();
            if gt.co() && cat(&r.o(ng)?.str_hoac()?).is_empty() {
                r.dat(ng, nguon_goc(&gt, &V::Rong, true)?);
            }
        }
        let src = |f: &V| f.lay("src").cloned().unwrap_or_default();
        if let Some(p) = p {
            fs.dat("H", src(p.o("ho_ten")?));
        }
        if let Some(tp) = thua {
            for (kc, khoa) in [
                ("T", "so_to"),
                ("U", "so_thua"),
                ("AA", "dien_tich"),
                ("Z", "loai_dat"),
                ("X", "dia_chi"),
            ] {
                let f = tp.o(khoa)?;
                fs.dat(kc, src(f));
                if matches!(kc, "T" | "U") && f.co_khoa("raw") && !f.co_khoa("value") {
                    ghi.push(format!(
                        "Cột {kc}: đơn ghi \"{}\" (không phải số tờ/thửa): để trống",
                        f.o("raw")?.str()?
                    ));
                }
            }
            if u.co() && !tp.o("so_to")?.co_khoa("raw") {
                ghi.push(format!(
                    "Đơn bỏ trống tờ bản đồ của thửa {}: tra bản đồ theo số thửa và địa chỉ thửa, điền T (C tự tính khi Lưu)",
                    u.str()?
                ));
            }
            if !r.co_khoa("AA") {
                ghi.push("Không đọc được diện tích trên đơn: điền AA".to_string());
            }
            let z = r.o("Z")?;
            if !z.co() {
                ghi.push("Không đọc được mục đích sử dụng trên đơn: điền Z".to_string());
            } else if !z.chu().is_some_and(|z| MA_LOAI_DAT_MAU.contains(&z)) {
                ghi.push(format!(
                    "Cột Z = {} không có trong danh sách chọn của mẫu ({}): xem lại",
                    z.str()?,
                    MA_LOAI_DAT_MAU.join(", ")
                ));
            }
            if !r.co_khoa("X") {
                ghi.push("Không đọc được địa chỉ thửa trên đơn: điền X".to_string());
            }
        }
        if !r.co_khoa("C") {
            ghi.push("Chưa có mã CHUACOGIAY (thiếu mã xã hoặc tờ/thửa): điền T/U, C tự tính khi Lưu".to_string());
        }
        if rel != REL_KHOP {
            ghi.push(rel.to_string());
        }
        ghi.extend(issues.iter().cloned());
        r.dat("_issues", ghi);
        r.dat("_fields_src", V::Tu(fs));
        rows.push(r);
    }
    Ok((rows, issues))
}

/// Ghi chú chung của mọi dòng.
#[allow(clippy::too_many_arguments)]
fn ghi_chu_chung(p: Option<&V>, ten_gt: &str, ten_don: &str, i_: &str, j: &V, k: &V, l: &V, l_the: bool) -> Kq<Vec<String>> {
    let mut ra: Vec<String> = Vec::new();
    if p.is_some() && ten_gt.is_empty() && !ten_don.is_empty() {
        ra.push("Thẻ CCCD không đọc được tên: H theo đơn".to_string());
    }
    if i_.is_empty() {
        ra.push("Không đọc được số CCCD trên thẻ lẫn trên đơn: điền I".to_string());
    } else if !la_cccd(i_) {
        ra.push(format!("Số định danh \"{i_}\" không phải CCCD 12 số: xem ảnh"));
    }
    if let Some(p) = p {
        if !j.co() {
            ra.push("Thẻ CCCD không đọc được ngày sinh: điền J".to_string());
        }
        if !k.co() {
            ra.push("Thẻ CCCD không đọc được giới tính: điền K".to_string());
        }
        if !l_the {
            let cau = if l.co() {
                "Thẻ CCCD không đọc được nơi thường trú: L theo địa chỉ trên đơn"
            } else {
                "Không đọc được địa chỉ thường trú: điền L"
            };
            ra.push(cau.to_string());
        }
        ra.extend(cac_chu(p, "issues")?);
    }
    Ok(ra)
}
