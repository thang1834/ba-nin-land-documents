//! Thẻ căn cước / CMND: đọc một trang, ghép mặt trước và mặt sau (scripts/ocr/extract.py: parse_gt_page, merge_cards).

use crate::chu::{clean_upper_name, norm_name};
use crate::gia::{Tu, V, tu};
use crate::loi::{Kq, khong_chac};
use crate::mau::{Khop, Van, mau};
use crate::ngay::{Ngay, parse_date};
use crate::py::{self, cat, cat_chu, gia_tri_so, la_d};
use crate::trang::{Doc, Trang, o_trong_ghi_chu};

mau!(
    CARD_HEAD,
    r"(can\s*cuoc|citizen\s*identity|chung\s*minh\s*nhan\s*dan|identity\s*card)"
);
mau!(
    BACK,
    r"(idvnm|dac\s*diem\s*nhan\s*dang|personal\s*identification|date,?\s*month,?\s*year|cuc\s*truong)"
);

/// Trang có tiêu đề thẻ hoặc dấu hiệu mặt sau.
pub(crate) fn la_the(ft: &str) -> Kq<bool> {
    Ok(CARD_HEAD.co(ft)? || BACK.co(ft)?)
}

// ---------------------------------------------------------------- địa chỉ trên thẻ
mau!(HAN_DUNG, r"\d{1,2}\s?/\s?\d{1,2}\s?/\s?\d{4}");
mau!(RESIDENCE, r"/?\s*place\s*of\s*residence\s*[:.]*\s*", "i");
mau!(PHAY, r"\s*,\s*");
mau!(PHAY_LAP, r"(?:,\s*)+");
mau!(XUONG_DONG, r"\s*\n\s*");

fn co_dau(c: char) -> bool {
    ('À'..='ỹ').contains(&c) || c == 'Đ' || c == 'đ'
}

/// `extract._clean_addr`
fn don_dia_chi(s: &str) -> Kq<String> {
    let s = RESIDENCE.thay(&HAN_DUNG.thay(s, " ")?, " ")?;
    let mut toks: &[&str] = &py::cac_tu(&s)
        .filter(|t| t.chars().any(|c| c.is_ascii_alphanumeric() || co_dau(c)))
        .collect::<Vec<_>>();
    while let [dau, con @ ..] = toks {
        if dau.chars().filter(char::is_ascii_alphanumeric).count() > 2 || dau.chars().any(co_dau) {
            break;
        }
        toks = con;
    }
    let s = PHAY.thay(&toks.join(" "), ", ")?;
    let s = PHAY_LAP.thay(&s, ", ")?;
    Ok(cat_chu(&s, " ,.:;-").to_string())
}

/// Dòng địa chỉ nhiều dòng trên thẻ → một dòng đã dọn.
fn dia_chi(seg: &Van, m: &Khop) -> Kq<String> {
    let s = XUONG_DONG.thay(cat(seg.cat(m.dau(1), m.het(1))), ", ")?;
    don_dia_chi(cat_chu(&s, " ,"))
}

// ---------------------------------------------------------------- MRZ mặt sau
mau!(MRZ_SO, r"IDVNM([^<\n]{15,40})");
mau!(MRZ_NGAY, r"(?<!\d)(\d{6})\d?\s?([MF])\s?(\d{6})");
mau!(MRZ_TEN, r"\n([A-Z]{2,}<<[A-Z<]{2,})");
mau!(MRZ_NGOAC, r"<+");

/// `extract._mrz`; `nam_nay` = hai số cuối năm hiện tại
fn mrz(seg: &Van, nam_nay: i64) -> Kq<Tu> {
    let mut ra = Tu::default();
    if let Some(m) = MRZ_SO.tim(seg)? {
        let so: Vec<char> = m
            .chu(1)
            .chars()
            .map(|c| if "OoUDQ".contains(c) { '0' } else { c })
            .filter(|&c| la_d(c))
            .collect();
        let doan = |a: usize, b: usize| so.get(so.len() - a..so.len() - b).unwrap_or(&[]).iter().collect::<String>();
        if so.len() >= 12 {
            let dinh_danh = doan(12, 0);
            ra.dat("so", dinh_danh.as_str());
            if so.len() >= 22 {
                let (giay, kiem) = (doan(22, 13), doan(13, 12));
                let tong: u32 = giay
                    .chars()
                    .zip([7, 3, 1].into_iter().cycle())
                    .map(|(c, w)| gia_tri_so(c).unwrap_or(0) * w)
                    .sum();
                ra.dat("so_kiem_hop_le", (tong % 10).to_string() == kiem && dinh_danh.ends_with(&giay));
            }
        }
    }
    if let Some(m) = MRZ_NGAY.tim(seg)? {
        let so: Vec<i64> = m.chu(1).chars().filter_map(gia_tri_so).map(i64::from).collect();
        if let [a, b, c, d, e, f] = so[..] {
            let (yy, mm, dd) = (a * 10 + b, c * 10 + d, e * 10 + f);
            let nam = if yy > nam_nay { 1900 + yy } else { 2000 + yy };
            if let Some(n) = Ngay::moi(nam, mm, dd) {
                ra.dat("ngay_sinh", n);
            }
        }
        ra.dat("gioi_tinh", if m.chu(2) == "M" { "Nam" } else { "Nữ" });
    }
    if let Some(m) = MRZ_TEN.tim(seg)? {
        ra.dat("ten_khong_dau", cat(&MRZ_NGOAC.thay(m.chu(1), " ")?));
    }
    Ok(ra)
}

// ---------------------------------------------------------------- một trang thẻ
mau!(MAT_TRUOC, r"(ho\s*va\s*ten|full\s*name|ngay\s*sinh|date\s*of\s*bi)");
mau!(
    CU_TRU_SAU,
    r"noi\s*cu\s*tru\s*[:.]*\s*(?:/?\s*place\s*of\s*residence\s*[:.]*\s*)?(.+?)(?=\s*(?:noi\s*dang\s*ky|place\s*of\s*birth|ngay,?\s*thang|date\s*of\s*issue|\n?\z))",
    "s"
);
mau!(SO_NHAN, r"(?:no|so|s6)\s*[:/.]*\s*(\d{9,12})");
mau!(SO_12, r"(?<!\d)(\d{12})(?!\d)");
mau!(TEN_NHAN, r"(?:full\s*name|ho\s*va\s*ten|ho\s*ten)[^\n]*\n\s*([^\n]+)");
mau!(NHAN_SINH, r"(ngay\s*sinh|date\s*of\s*bi)");
mau!(DONG_SAU, r"\n\s*([^\n]+)");
mau!(
    NGAY_SINH,
    r"(?:bi[rt]th|sinh)[^\d]{0,40}?(\d{1,2}\s?[/.\-]\s?\d{1,2}\s?[/.\-]\s?\d{4})"
);
mau!(GIOI_TINH, r"(?:sex|gioi\s*tinh|gi[oó]i\s*t[ií]nh)x?\s*[:.]*\s*(nam|nu)\b");
mau!(
    GIOI_TINH_DUOI,
    r"(?:sex|gioi\s*tinh)\s*[:.]*\s*\n[^\n]*?\d{1,2}/\d{1,2}/\d{4}\s+(nam|nu)\b"
);
mau!(
    THUONG_TRU,
    r"(?:noi\s*thuong\s*tr[uưi]|thuong\s*tr[uưi]|noi\s*cu\s*tru|place\s*of\s*(?:permanent\s*)?residence)\s*[:.]*\s*(?:/?\s*place\s*of\s*(?:permanent\s*)?residence\s*[:.]*\s*)?(.+?)(?=\s*(?:co\s*gia\s*tri|date\s*of|duoc\s*quet|noi\s*dang\s*ky|place\s*of\s*birth|ngay,?\s*thang|\n?\z))",
    "s"
);
mau!(
    HAN,
    r"(?:co\s*gia\s*tri\s*den|expiry)[^\d\n]{0,20}(\d{1,2}\s?[/.\-]\s?\d{1,2}\s?[/.\-]\s?\d{4})"
);

/// `extract._segments`: các đoạn thẻ trên trang
fn doan_the(d: &Doc) -> Kq<Vec<(usize, usize)>> {
    let mut dau: Vec<usize> = Vec::new();
    for m in CARD_HEAD.moi_cho(&d.f)? {
        if dau.last().is_none_or(|&x| m.dau(0) - x > 250) {
            dau.push(m.dau(0));
        }
    }
    if dau.is_empty() {
        return Ok(vec![(0, d.t.dai())]);
    }
    let het = |i: usize| dau.get(i + 1).copied().unwrap_or(d.t.dai());
    Ok(dau.iter().enumerate().map(|(i, &s)| (if i == 0 { 0 } else { s }, het(i))).collect())
}

/// Trường theo vị trí trong đoạn bắt đầu ở `s`; không khớp → trường trống.
fn truong(d: &Doc, s: usize, khoang: Option<(usize, usize)>, gt: Option<V>) -> Kq<V> {
    match khoang {
        None => Ok(d.pr.o_trong()),
        Some((a, b)) => d.o(s + a, s + b, gt),
    }
}

fn mat_sau(d: &Doc, (s, e): (usize, usize), seg: &Van, fs: &Van, nam_nay: i64) -> Kq<V> {
    let m = mrz(seg, nam_nay)?;
    let so = m.lay("so").and_then(V::chu).unwrap_or("").to_string();
    let mut card = tu! {
        "mat" => "sau", "page" => d.pr.page, "file" => d.pr.file.as_str(), "span" => V::Ds(khoang_v(s, e)),
        "mrz" => V::Tu(m),
    };
    let src = tu! { "file" => d.pr.file.as_str(), "page" => d.pr.page, "bbox" => V::Rong, "conf" => V::Rong };
    card.dat(
        "so_dinh_danh",
        tu! { "raw" => so.as_str(), "value" => so.as_str(), "src" => src, "status" => if so.is_empty() { "trong" } else { "mo" } },
    );
    card.dat("loai_giay", if so.is_empty() { "" } else { "Căn cước công dân" });
    for k in ["ho_ten", "ngay_sinh", "gioi_tinh", "thuong_tru", "han_su_dung"] {
        card.dat(k, d.pr.o_trong());
    }
    if let Some(x) = CU_TRU_SAU.tim(fs)? {
        let dc = dia_chi(seg, &x)?;
        card.dat("thuong_tru", truong(d, s, x.khoang(1), Some(V::Chu(dc)))?);
    }
    Ok(card)
}

fn khoang_v(s: usize, e: usize) -> Vec<V> {
    [s, e].map(|x| V::So(i64::try_from(x).unwrap_or(i64::MAX))).to_vec()
}

/// Khoảng của dòng họ tên khi không có nhãn: dòng chữ hoa đầu tiên sau số định danh, trước ngày sinh.
fn ten_khong_nhan(seg: &Van, fs: &Van, so: &str) -> Kq<Option<(usize, usize)>> {
    let Some(dau) = fs.vi_tri(so, 0) else {
        return khong_chac("không tìm lại được số định danh");
    };
    let sau = Van::moi(fs.tu(dau));
    let cua_so = NHAN_SINH.tim(&sau)?.map_or(200, |m| m.dau(0));
    let cua_so = Van::moi(sau.cat(0, cua_so));
    for m in DONG_SAU.moi_cho(&cua_so)? {
        let (a, b) = (dau + m.dau(1), dau + m.het(1));
        if clean_upper_name(seg.cat(a, b)).contains(' ') {
            return Ok(Some((a, b)));
        }
    }
    Ok(None)
}

fn ngay_hay_nguyen_van(m: Option<&Khop>) -> Option<V> {
    m.and_then(|m| parse_date(m.chu(1))).map(V::Ngay)
}

fn mat_truoc(d: &Doc, (s, e): (usize, usize), seg: &Van, fs: &Van) -> Kq<V> {
    let mut card = tu! { "mat" => "truoc", "page" => d.pr.page, "file" => d.pr.file.as_str(), "span" => V::Ds(khoang_v(s, e)) };
    let m = match SO_NHAN.tim(fs)? {
        Some(m) => Some(m),
        None => SO_12.tim(fs)?,
    };
    let so = truong(d, s, m.as_ref().and_then(|m| m.khoang(1)), None)?;
    let loai = match m.as_ref().map(|m| py::dai(m.chu(1))) {
        Some(12) => "Căn cước công dân",
        Some(9) => "Chứng minh nhân dân",
        _ => "",
    };
    let so_raw = so.chu_khoa("raw")?.to_string();
    card.dat("so_dinh_danh", so);
    card.dat("loai_giay", loai);
    let mut ten = TEN_NHAN.tim(fs)?.and_then(|m| m.khoang(1));
    if ten.is_none() && !so_raw.is_empty() {
        ten = ten_khong_nhan(seg, fs, &so_raw)?;
    }
    let gt = ten.map_or(String::new(), |(a, b)| clean_upper_name(seg.cat(a, b)));
    let o_ten = truong(d, s, ten, Some(V::Chu(gt.clone())))?;
    if !gt.is_empty() && !d.pr.image.is_empty() && o_ten.lay("src").is_some_and(|x| x.co_khoa("bbox")) {
        return khong_chac("trang có tọa độ từ: bản Python đọc lại dòng tên bằng Tesseract");
    }
    card.dat("ho_ten", o_ten);
    let m = NGAY_SINH.tim(fs)?;
    card.dat(
        "ngay_sinh",
        truong(d, s, m.as_ref().and_then(|m| m.khoang(1)), ngay_hay_nguyen_van(m.as_ref()))?,
    );
    let m = match GIOI_TINH.tim(fs)? {
        Some(m) => Some(m),
        None => GIOI_TINH_DUOI.tim(fs)?,
    };
    let gt = m.as_ref().map(|m| V::from(if m.chu(1) == "nam" { "Nam" } else { "Nữ" }));
    card.dat("gioi_tinh", truong(d, s, m.and_then(|m| m.khoang(1)), gt)?);
    let m = THUONG_TRU.tim(fs)?;
    let dc = match &m {
        Some(m) => Some(V::Chu(dia_chi(seg, m)?)),
        None => None,
    };
    card.dat("thuong_tru", truong(d, s, m.and_then(|m| m.khoang(1)), dc)?);
    let m = HAN.tim(fs)?;
    let gt = ngay_hay_nguyen_van(m.as_ref());
    card.dat("han_su_dung", truong(d, s, m.and_then(|m| m.khoang(1)), gt)?);
    card.dat("mrz", V::Tu(Tu::default()));
    Ok(card)
}

/// `extract.parse_id_doc_page`: các mặt thẻ đọc được trên trang; `nam_nay` = hai số cuối năm hiện tại
pub fn parse_gt_page(pr: &Trang, nam_nay: i64) -> Kq<Vec<V>> {
    let mut cards = Vec::new();
    if pr.status != "ok" {
        return Ok(cards);
    }
    let d = Doc::moi(pr)?;
    for (s, e) in doan_the(&d)? {
        let (seg, fs) = (Van::moi(d.t.cat(s, e)), Van::moi(d.f.cat(s, e)));
        cards.push(if BACK.co(fs.str())? && !MAT_TRUOC.co(fs.str())? {
            mat_sau(&d, (s, e), &seg, &fs, nam_nay)?
        } else {
            mat_truoc(&d, (s, e), &seg, &fs)?
        });
    }
    Ok(cards)
}

// ---------------------------------------------------------------- ghép thẻ
/// `extract._same_person_number`
fn cung_so(a: &str, b: &str) -> bool {
    !a.is_empty() && !b.is_empty() && (a == b || (py::dai(a) != py::dai(b) && (a.ends_with(b) || b.ends_with(a))))
}

struct Nguoi<'a> {
    sid: String,
    truoc: Vec<&'a V>,
    sau: Vec<(&'a V, bool)>,
}

impl Nguoi<'_> {
    /// Có mặt trước cùng file với `b`, chưa có mặt sau.
    fn cho_mat_sau(&self, b: &V) -> Kq<bool> {
        match self.truoc.first() {
            Some(t) => Ok(self.sau.is_empty() && t.o("file")?.bang(b.o("file")?)?),
            None => Ok(false),
        }
    }
}

/// `extract.merge_cards` → (người, vị trí các thẻ không có số trong `cards`, vị trí các mặt sau ghép mềm trong `cards`)
pub fn merge_cards(cards: &[V]) -> Kq<(Vec<V>, Vec<usize>, Vec<usize>)> {
    let mut ds: Vec<Nguoi> = Vec::new();
    let (mut le, mut mem) = (Vec::new(), Vec::new());
    let tim = |ds: &[Nguoi], sid: &str| ds.iter().position(|p| cung_so(&p.sid, sid));
    let mat = |c: &V, m: &str| c.lay("mat").and_then(V::chu) == Some(m);
    for (i, c) in cards.iter().enumerate().filter(|(_, c)| mat(c, "truoc")) {
        let sid = c.o("so_dinh_danh")?.chu_khoa("value")?;
        if sid.is_empty() {
            le.push(i);
            continue;
        }
        let p = tim(&ds, sid).unwrap_or_else(|| {
            ds.push(Nguoi {
                sid: sid.to_string(),
                truoc: Vec::new(),
                sau: Vec::new(),
            });
            ds.len() - 1
        });
        ds[p].truoc.push(c);
    }
    for (i, b) in cards.iter().enumerate().filter(|(_, c)| mat(c, "sau")) {
        let sid = b.lay("mrz").map_or(Ok(""), |m| m.chu_khoa("so"))?;
        let mut dich = if sid.is_empty() { None } else { tim(&ds, sid) };
        let mut ghep_mem = false;
        if dich.is_none() {
            let trang = match b.o("page")?.that() {
                V::So(n) => *n,
                _ => return khong_chac("số trang"),
            };
            let (mut ke, mut cung_file) = (Vec::new(), Vec::new());
            for (k, p) in ds.iter().enumerate() {
                if p.cho_mat_sau(b)? {
                    cung_file.push(k);
                    if p.truoc
                        .last()
                        .is_some_and(|t| matches!(t.lay("page"), Some(V::So(n)) if *n == trang - 1))
                    {
                        ke.push(k);
                    }
                }
            }
            let ung = if ke.is_empty() && sid.is_empty() { cung_file } else { ke };
            if let [mot] = ung[..] {
                dich = Some(mot);
                ghep_mem = true;
                mem.push(i);
            }
        }
        let p = dich.unwrap_or_else(|| {
            ds.push(Nguoi {
                sid: sid.to_string(),
                truoc: Vec::new(),
                sau: Vec::new(),
            });
            ds.len() - 1
        });
        ds[p].sau.push((b, ghep_mem || b.co_khoa("ghep_mem")));
    }
    let ra = ds.iter().map(nguoi).collect::<Kq<Vec<V>>>()?;
    Ok((ra, le, mem))
}

/// Mặt trước rõ nhất: họ tên đọc được, rồi độ tin cậy (bằng nhau thì lấy thẻ đầu).
fn mat_truoc_ro<'a>(ds: &[&'a V]) -> Kq<Option<&'a V>> {
    let mut chon: Option<(&V, (bool, f64))> = None;
    for c in ds {
        let ten = c.o("ho_ten")?;
        let conf = match ten.lay("src").and_then(|s| s.lay("conf")) {
            None => 0.0,
            Some(V::Thuc(x)) => *x,
            #[allow(clippy::cast_precision_loss)]
            Some(V::So(x)) => *x as f64,
            Some(_) => return khong_chac("độ tin cậy"),
        };
        let khoa = (ten.chu_khoa("status")? == "doc_duoc", conf);
        if chon.is_none_or(|(_, cu)| khoa > cu) {
            chon = Some((c, khoa));
        }
    }
    Ok(chon.map(|x| x.0))
}

fn nguoi(p: &Nguoi) -> Kq<V> {
    let best = mat_truoc_ro(&p.truoc)?;
    let trong = V::Tu(Tu::default());
    let mrz = p.sau.iter().find_map(|(b, _)| b.lay("mrz").filter(|m| m.co())).unwrap_or(&trong);
    let sid_truoc = best.map_or(Ok(""), |b| b.o("so_dinh_danh")?.chu_khoa("value"))?;
    let sid_mrz = mrz.chu_khoa("so")?;
    let sid = if mrz.co_khoa("so_kiem_hop_le") || (py::dai(sid_truoc) != 12 && (py::dai(sid_mrz) == 12 || sid_truoc.is_empty())) {
        sid_mrz
    } else {
        sid_truoc
    };
    let chon = |k: &str, ghi_chu: &str| best.map_or_else(|| Ok(o_trong_ghi_chu(ghi_chu)), |b| b.o(k).cloned());
    let loai = match best.map_or(Ok(""), |b| b.chu_khoa("loai_giay"))? {
        "" if py::dai(sid) == 12 => "Căn cước công dân",
        "" if py::dai(sid) == 9 => "Chứng minh nhân dân",
        x => x,
    };
    let ho_ten = chon("ho_ten", "Chỉ có mặt sau")?;
    let mut ngay_sinh = chon("ngay_sinh", "Chỉ có mặt sau")?;
    let mut gioi_tinh = chon("gioi_tinh", "")?;
    let thuong_tru = match best {
        Some(b) if b.gia_tri("thuong_tru")?.co() => b.o("thuong_tru")?.clone(),
        _ => match p.sau.iter().find_map(|(b, _)| b.lay("thuong_tru").filter(|t| t.co_khoa("value"))) {
            Some(t) => t.clone(),
            None => chon("thuong_tru", "")?,
        },
    };
    let han = chon("han_su_dung", "")?;
    let mut nguon = Vec::new();
    for c in p.truoc.iter().copied().chain(p.sau.iter().map(|x| x.0)) {
        nguon.push(tu! { "file" => c.o("file")?.clone(), "page" => c.o("page")?.clone(), "mat" => c.o("mat")?.clone() });
    }
    let mut issues: Vec<String> = Vec::new();
    let tu_mrz = |gt: &V| tu! { "raw" => "MRZ", "value" => gt.clone(), "src" => V::Rong, "status" => "mo" };
    if best.is_some()
        && ngay_sinh.o("value")?.ngay().is_none()
        && let Some(n) = mrz.lay("ngay_sinh")
    {
        ngay_sinh = tu_mrz(n);
        issues.push("Ngày sinh lấy từ MRZ mặt sau (mặt trước không đọc được): đối chiếu ảnh".to_string());
    }
    if best.is_none() && mrz.co() {
        if let Some(n) = mrz.lay("ngay_sinh") {
            ngay_sinh = tu_mrz(n);
        }
        if let Some(g) = mrz.lay("gioi_tinh") {
            gioi_tinh = tu_mrz(g);
        }
        issues.push(format!(
            "Chỉ đọc được mặt sau: họ tên MRZ không dấu \"{}\", không tự đoán dấu; để trống H",
            mrz.chu_khoa("ten_khong_dau")?
        ));
    }
    if p.sau.iter().any(|x| x.1) {
        issues.push("Mặt sau ghép theo vị trí trang/cùng file (số không khớp hoặc không đọc được): kiểm tra ảnh".to_string());
    }
    if !sid_truoc.is_empty() && !sid_mrz.is_empty() && sid_truoc != sid_mrz {
        let kiem = if mrz.co_khoa("so_kiem_hop_le") {
            " (MRZ qua số kiểm)"
        } else {
            ""
        };
        issues.push(format!(
            "Số mặt trước \"{sid_truoc}\" khác MRZ \"{sid_mrz}\"{kiem}: chọn {sid}, đối chiếu ảnh"
        ));
    }
    let n = py::dai(sid);
    if n > 0 && n != 9 && n != 12 {
        issues.push(format!("Số định danh đọc được {n} số (thiếu/dư số), đối chiếu ảnh"));
    }
    if p.truoc.len() > 1 {
        let mut ten = Vec::new();
        for c in &p.truoc {
            let t = c.o("ho_ten")?.chu_khoa("value")?;
            if !t.is_empty() {
                ten.push(t);
            }
        }
        ten.sort_unstable();
        ten.dedup();
        let khac = if ten.len() > 1 {
            format!(", tên khác nhau {}", py::repr_ds(&ten))
        } else {
            String::new()
        };
        issues.push(format!("Thẻ lặp {} lần{khac}", p.truoc.len()));
    }
    let (ten_mrz, ten) = (mrz.chu_khoa("ten_khong_dau")?, ho_ten.chu_khoa("value")?);
    if !ten_mrz.is_empty() && !ten.is_empty() && norm_name(ten_mrz) != norm_name(ten) {
        issues.push(format!("Tên mặt trước \"{ten}\" khác MRZ \"{ten_mrz}\""));
    }
    let dem = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
    Ok(tu! {
        "so_dinh_danh" => sid,
        "so_dinh_danh_mat_truoc" => sid_truoc,
        "so_dinh_danh_mrz" => sid_mrz,
        "loai_giay" => loai,
        "ho_ten" => ho_ten,
        "ngay_sinh" => ngay_sinh,
        "gioi_tinh" => gioi_tinh,
        "thuong_tru" => thuong_tru,
        "han_su_dung" => han,
        "mrz" => mrz.clone(),
        "so_the_doc_duoc" => dem(p.truoc.len()),
        "so_mat_sau" => dem(p.sau.len()),
        "nguon" => nguon,
        "issues" => issues,
    })
}
