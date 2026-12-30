//! Dựng dòng người × thửa từ thẻ và GCN (scripts/ocr/validate.py: build_rows).

use crate::chu::{fold, names_close, norm_name, ten_cut};
use crate::chu_gcn::{cac_ten, khoa_co_dau, ngay_sinh, sinh_nam, so_giay_to};
use crate::don::{cac_chu, str_khoa, ten_file};
use crate::gia::{Tu, V, tu};
use crate::loi::{Kq, khong_chac};
use crate::ma::{chuan_so_vao_so, la_cccd, la_cmnd, so_to_thua};
use crate::mau::{Van, mau};
use crate::ngay::parse_date;
use crate::py::{self, cat_chu, dai, gop_trang, la_trang, re};
use crate::quy_doi::Bang;
use crate::quy_tac::{CAP_LOAI_DAT, CAP_NGUON_GOC, MA_LOAI_DAT_MAU, ap_dung_dia_chi_bddc, ap_dung_nguon_goc};

/// Địa chỉ 2 cấp của nơi thường trú (`dia_chi.two_levels`).
pub struct HaiCap {
    pub x: String,
    pub ok: bool,
    pub ly_do: String,
}

/// Phần của địa bàn mà việc dựng dòng hỏi tới.
pub struct DiaBan<'a> {
    /// `dia_chi.commune_code`
    pub ma_xa: &'a dyn Fn(&str) -> Kq<String>,
    /// `dia_chi.two_levels`
    pub hai_cap: &'a dyn Fn(&str) -> Kq<HaiCap>,
    /// `bang_quy_doi_to()`
    pub bang: Option<&'a Bang>,
    /// Thôn / tổ của phiên (`GTDD_DON_VI`)
    pub don_vi: Option<&'a str>,
}

/// `norm_name(d.get(k))`
fn ten(d: &V, k: &str) -> Kq<String> {
    Ok(norm_name(d.chu_khoa(k)?))
}

fn ds_khoa<'a>(d: &'a V, k: &str) -> Kq<&'a [V]> {
    d.o(k)?.ds()
}

// ---------------------------------------------------------------- chọn ứng viên
/// Độ tin cậy `((c.get('src') or {}).get('conf') or 0)`
fn do_tin(c: &V) -> Kq<f64> {
    Ok(match c.lay("src").and_then(|s| s.lay("conf")).map(V::that) {
        None => 0.0,
        Some(V::Thuc(x)) => *x,
        #[allow(clippy::cast_precision_loss)]
        Some(V::So(n)) => *n as f64,
        Some(_) => return khong_chac("độ tin cậy"),
    })
}

fn gia_tri(c: &V) -> &V {
    c.lay("value").unwrap_or(&V::Rong)
}

/// `_pick`: trong `uu_tien` (rỗng thì mọi ứng viên) lấy độ tin cậy cao nhất → (ứng viên, ghi chú)
fn chon<'a>(cands: &[&'a V], uu_tien: impl Fn(&V) -> Kq<bool>) -> Kq<(Option<&'a V>, String)> {
    let mut pool = Vec::new();
    for c in cands {
        if uu_tien(c)? {
            pool.push(*c);
        }
    }
    if pool.is_empty() {
        pool = cands.to_vec();
    }
    let mut best: Option<(&V, f64)> = None;
    for c in pool {
        let x = do_tin(c)?;
        if best.is_none_or(|b| x > b.1) {
            best = Some((c, x));
        }
    }
    let Some((best, _)) = best else {
        return Ok((None, String::new()));
    };
    let mut cac = Vec::new();
    for c in cands.iter().filter(|c| c.co_khoa("value")) {
        cac.push(gia_tri(c).str()?);
    }
    cac.sort_unstable();
    cac.dedup();
    let mut ghi = String::new();
    if cac.len() > 1 {
        ghi = format!("Nhiều giá trị đọc được: {}; chọn {}", py::repr_ds(&cac), gia_tri(best).str()?);
    }
    Ok((Some(best), ghi))
}

fn khong_uu_tien(_: &V) -> Kq<bool> {
    Ok(false)
}

/// `_ngay_cap`
fn chon_ngay_cap(cert: &V) -> Kq<(Option<&V>, String)> {
    let cac: Vec<&V> = ds_khoa(cert, "ngay_cap")?.iter().filter(|c| c.co_khoa("value")).collect();
    if cac.is_empty() {
        return Ok((None, "Không đọc được ngày cấp (dạng ngày…tháng…năm)".to_string()));
    }
    let moc: Vec<&V> = ds_khoa(cert, "bien_dong")?.iter().map(gia_tri).filter(|v| v.co()).collect();
    let mut ngoai = Vec::new();
    for c in &cac {
        let mut trung = false;
        for m in &moc {
            trung |= gia_tri(c).bang(m)?;
        }
        if !trung {
            ngoai.push(*c);
        }
    }
    chon(if ngoai.is_empty() { &cac } else { &ngoai }, |c| {
        let nc = c.chu_khoa("ngu_canh")?;
        Ok(nc.contains(", ngày") || nc.contains("Việt Yên"))
    })
}

/// `', '.join(c['value'] for c in ds)`
fn noi_gia_tri(ds: &[&V]) -> Kq<String> {
    let mut ra = Vec::new();
    for c in ds {
        match c.o("value")?.chu() {
            Some(s) => ra.push(s),
            None => return khong_chac("giá trị không phải chuỗi"),
        }
    }
    Ok(ra.join(", "))
}

/// `_pick_serial`
fn chon_so_phat_hanh<'a>(cert: &'a V, ma: &str) -> Kq<(Option<&'a V>, String)> {
    let (cu, cac): (Vec<&V>, Vec<&V>) = ds_khoa(cert, "so_phat_hanh")?.iter().partition(|c| c.co_khoa("cu"));
    if cac.is_empty() {
        if cu.is_empty() {
            return Ok((None, "Không đọc được số phát hành".to_string()));
        }
        let ghi = format!(
            "Không đọc được số phát hành của giấy này; chỉ thấy số GCN cũ trong ghi chú cấp đổi/tách thửa: {} — không dùng, xem ảnh để điền C",
            noi_gia_tri(&cu)?
        );
        return Ok((None, ghi));
    }
    if let Some(c) = cac.iter().find(|c| c.co_khoa("khop_ma_ho_so")) {
        return Ok((Some(c), String::new()));
    }
    let (best, mut ghi) = chon(&cac, khong_uu_tien)?;
    if !ghi.is_empty() {
        ghi += "; ";
    }
    let gt = best.map_or(Ok(String::new()), |b| gia_tri(b).str())?;
    Ok((best, format!("{ghi}Số phát hành đọc được \"{gt}\" KHÁC mã hồ sơ \"{ma}\"")))
}

re!(CO_CHU_HOA, r"[A-Z]");

/// `_pick_so_vao_so`
fn chon_so_vao_so(cert: &V) -> Kq<(Option<&V>, String)> {
    let (cu, moi): (Vec<&V>, Vec<&V>) = ds_khoa(cert, "so_vao_so")?.iter().partition(|c| c.co_khoa("cu"));
    let (mut cac, mut ngo) = (Vec::new(), Vec::new());
    for c in moi {
        if CO_CHU_HOA.is_match(&gia_tri(c).str_hoac()?) {
            cac.push(c);
        } else {
            ngo.push(c);
        }
    }
    if !cac.is_empty() {
        return chon(&cac, khong_uu_tien);
    }
    let ghi = if !ngo.is_empty() {
        format!(
            "Số vào sổ đọc được \"{}\" không có tiền tố chữ (có thể viết tay đọc sai) — không dùng, xem ảnh để điền E",
            noi_gia_tri(&ngo)?
        )
    } else if !cu.is_empty() {
        format!(
            "Số vào sổ chỉ đọc được của GCN cũ (ghi chú cấp đổi/tách thửa): {} — không dùng; số của giấy này thường viết tay ở trang 2, xem ảnh để điền E",
            noi_gia_tri(&cu)?
        )
    } else {
        "Không đọc được số vào sổ (thường viết tay/đóng dấu ở trang 2): xem ảnh để điền E".to_string()
    };
    Ok((None, ghi))
}

// ---------------------------------------------------------------- chủ, người nhận
/// `_chu_goc`: chủ ở trang cấp, đã áp tên đính chính
fn chu_goc(cert: &V, issues: &mut Vec<String>) -> Kq<Vec<V>> {
    let mut ra: Vec<V> = Vec::new();
    let mut da_co: Vec<String> = Vec::new();
    for o in cert.lay("chu").map_or(Ok(&[][..]), V::ds)? {
        let k = norm_name(chu_bat_buoc(o, "value")?);
        if o.co_khoa("trong_bien_dong") || k.is_empty() || da_co.contains(&k) {
            continue;
        }
        da_co.push(k);
        ra.push(o.that().clone());
    }
    for dc in cert.lay("dinh_chinh_ten").map_or(Ok(&[][..]), V::ds)? {
        let (cu, moi) = (ten(dc, "cu")?, ten(dc, "moi")?);
        let moi_goc = dc.chu_khoa("moi")?;
        let cac = ra.iter().map(|o| chu_bat_buoc(o, "value")).collect::<Kq<Vec<&str>>>()?;
        if moi.is_empty() || cac.iter().any(|t| khoa_co_dau(t) == khoa_co_dau(moi_goc)) {
            continue;
        }
        let khoa: Vec<String> = cac.iter().map(|t| norm_name(t)).collect();
        let loc = |f: &dyn Fn(usize) -> bool| (0..khoa.len()).filter(|&i| f(i)).collect::<Vec<usize>>();
        let duoi = |a: &str, b: &str| a.strip_suffix(b).is_some_and(|x| x.ends_with(' '));
        let mut dich = loc(&|i| !cu.is_empty() && khoa[i] == cu);
        if dich.is_empty() {
            dich = loc(&|i| !cu.is_empty() && (duoi(&khoa[i], &cu) || duoi(&cu, &khoa[i])));
        }
        if dich.is_empty() {
            dich = loc(&|i| names_close(cac[i], moi_goc));
        }
        if dich.is_empty() {
            dich = loc(&|i| py::cac_tu(&khoa[i]).last() == py::cac_tu(&moi).last());
        }
        if let [i] = dich[..] {
            let cu_goc = cac[i].to_string();
            issues.push(format!(
                "Đính chính tên ở trang Những thay đổi: \"{cu_goc}\" → \"{moi_goc}\" (cột H lấy tên đã đính chính)"
            ));
            let o = &mut ra[i];
            o.dat("ten_goc", cu_goc);
            o.dat("value", moi_goc);
            if let Some(src) = dc.lay("src").filter(|s| s.co()) {
                o.dat("src", src.clone());
            }
        } else {
            let cu_goc = dc.chu_khoa("cu")?;
            let them = if cu_goc.is_empty() {
                String::new()
            } else {
                format!(" (tên cũ \"{cu_goc}\")")
            };
            issues.push(format!(
                "Biến động đính chính tên thành \"{moi_goc}\"{them}: không xác định được chủ nào trên GCN — xem ảnh, sửa H"
            ));
        }
    }
    Ok(ra)
}

/// `d[k]` là chuỗi.
fn chu_bat_buoc<'a>(d: &'a V, k: &str) -> Kq<&'a str> {
    d.o(k)?.chu().map_or_else(|| khong_chac("ô không phải chuỗi"), Ok)
}

mau!(
    TRANSFER,
    r"tang\s*cho|thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|nhan\s*chuyen|tai\s*san\s*rieng|phan\s*chia"
);
mau!(
    NHAN,
    r"(?<![a-z])nhan\s*(?:thoa\s*thuan\s*)?(?:chuyen\s*nhuong|tang\s*cho|thua\s*ke|chuyen\s*quyen|phan\s*chia)"
);
mau!(
    TRUOC_NGUOI_NHAN,
    r"thuoc\s*quyen\s*su\s*dung\s*cua|(?<![a-z])thanh(?![a-z])(?!\s*(?:pho|vien|lap)(?![a-z]))"
);
mau!(
    CHO,
    r"tang\s*cho|(?:thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|phan\s*chia)[^.;|]{0,60}?(?<![a-z])cho(?![a-z])|tai\s*san\s*rieng\s*cua"
);
mau!(MOT_PHAN, r"giam\s*dien\s*tich|(?:dien\s*tich|phan)\s*con\s*lai|mot\s*phan");
mau!(
    DIA_CHI_NHAN,
    r"(?:dia\s*chi(?:\s*thuong\s*tru)?|thuong\s*tru)(?:\s*tai)?\s*[:.]?\s*((?:thon|xom|tdp|to\s*dan\s*pho|khu|so\s*nha|ap|lang)\b[^;|\n]*?)(?=\s*(?:[;|]|\n?\z|\.(?:\s|\n?\z)|,?\s*(?:tai|theo)\s*(?:(?:ma\s*)?ho\s*so|hop\s*dong)|do\s*nhan(?![a-z])|va\s+(?:vo|chong|ong|ba)(?![a-z])))"
);

/// `_bo_o_chu_ky`: thay ô chữ ký chen giữa dòng bằng dấu cách, giữ độ dài
fn bo_o_chu_ky(nd: &str) -> String {
    let mut o: Vec<String> = nd.split('|').map(str::to_string).collect();
    for x in o.iter_mut().skip(1) {
        let hoa = |w: &str| {
            dai(w) > 1
                && w.chars().all(|c| py::la_chu_cai(c) && !c.is_numeric())
                && w.chars().any(char::is_uppercase)
                && !w.chars().any(|c| c.is_lowercase() || la_chu_dau_hoa(c))
        };
        let n = py::cac_tu(x).take_while(|w| hoa(w)).count();
        if !x.replace("[không đọc được]", "").chars().any(char::is_lowercase) {
            *x = " ".repeat(dai(x));
        } else if n >= 2 {
            // hết từ thứ n
            let (mut con, mut bo) = (x.as_str(), 0);
            for _ in 0..n {
                let trang = con.chars().take_while(|&c| la_trang(c)).count();
                let tu = con.chars().skip(trang).take_while(|&c| !la_trang(c)).count();
                bo += trang + tu;
                con = con.char_indices().nth(trang + tu).map_or("", |(i, _)| con.get(i..).unwrap_or(""));
            }
            *x = format!("{}{con}", " ".repeat(bo));
        }
    }
    o.join(" ")
}

/// Chữ kiểu tiêu đề (ǅ…): không tính là chữ hoa.
fn la_chu_dau_hoa(c: char) -> bool {
    use unicode_properties::{GeneralCategory, UnicodeGeneralCategory};
    c.general_category() == GeneralCategory::TitlecaseLetter
}

/// `_ly_do_chuyen` (chữ đã fold)
fn ly_do_chuyen(f: &Van) -> Kq<&'static str> {
    let Some(tu) = TRANSFER
        .moi_cho(f)?
        .last()
        .map(|m| m.chu(0).chars().filter(|&c| !la_trang(c)).collect::<String>())
    else {
        return Ok("");
    };
    Ok(match tu.as_str() {
        "chuyennhuong" | "nhanchuyen" => "Chuyển nhượng",
        "tangcho" => "Tặng cho",
        "thuake" => "Thừa kế",
        "phanchia" => "Phân chia quyền sử dụng đất chung của hộ gia đình",
        "taisanrieng" => "Chuyển thành tài sản riêng",
        "chuyenquyen" => "Chuyển quyền",
        _ => "",
    })
}

/// `_nguoi_nhan` → (người nhận ở lần chuyển quyền cuối, chỉ chuyển một phần thửa)
fn nguoi_nhan(cert: &V) -> Kq<(Vec<V>, bool)> {
    for ev in cert.lay("bien_dong").map_or(Ok(&[][..]), V::ds)?.iter().rev() {
        let nd = Van::moi(bo_o_chu_ky(ev.chu_khoa("noi_dung")?));
        let f = Van::moi(fold(nd.str()));
        if nd.dai() != f.dai() {
            return khong_chac("chữ đổi độ dài khi bỏ dấu");
        }
        if !ev.co_khoa("ten") || TRANSFER.tim(&f)?.is_none() {
            continue;
        }
        if MOT_PHAN.co(f.str())? {
            return Ok((Vec::new(), true));
        }
        return Ok((nguoi_nhan_o(cert, ev, &nd, &f)?, false));
    }
    Ok((Vec::new(), false))
}

/// Người nhận ở một mốc biến động; `nd` đã bỏ ô chữ ký, `f` là bản fold.
fn nguoi_nhan_o(cert: &V, ev: &V, nd: &Van, f: &Van) -> Kq<Vec<V>> {
    let cac = cac_ten(nd)?;
    let (nh, cho) = (NHAN.moi_cho(f)?, CHO.moi_cho(f)?);
    let ms: Vec<_> = match nh.last() {
        Some(n) if !cho.iter().any(|m| m.dau(0) >= n.het(0)) => {
            let truoc = TRUOC_NGUOI_NHAN.moi_cho_trong(f, 0, n.dau(0))?;
            let dau = truoc.iter().map(|m| m.het(0)).max().unwrap_or(0);
            let ms: Vec<_> = cac.iter().filter(|m| dau <= m.dau(0) && m.dau(0) < n.dau(0)).collect();
            if ms.is_empty() {
                return Ok(Vec::new());
            }
            ms
        }
        _ => match cho.last() {
            Some(c) => cac.iter().filter(|m| m.dau(0) >= c.dau(0)).collect(),
            None => Vec::new(),
        },
    };
    let mut names: Vec<String> = Vec::new();
    let cac_goc = if ms.is_empty() {
        cac_chu(ev, if ev.co_khoa("ten_cuoi") { "ten_cuoi" } else { "ten" })?
    } else {
        ms.iter().map(|m| gop_trang(m.chu(2))).collect()
    };
    for n in cac_goc {
        if !names.contains(&n) {
            names.push(n);
        }
    }
    let nhac: Vec<_> = if ms.is_empty() { cac.iter().collect() } else { ms };
    let so_ev = cac_chu(ev, "so_giay_to")?;
    let mut dcs = Vec::new();
    for m in DIA_CHI_NHAN.moi_cho(f)? {
        let dc = gop_trang(nd.cat(m.dau(1), m.het(1)));
        dcs.push((m.dau(1), cat_chu(&dc, " ,.").to_string()));
    }
    let ly_do = ly_do_chuyen(f)?;
    let chu_ds = if names.is_empty() { &[][..] } else { ds_khoa(cert, "chu")? };
    let mut ra = Vec::new();
    for (i, n) in names.iter().enumerate() {
        let khoa = norm_name(n);
        // bản ghi cùng tên đủ thông tin nhất; bằng nhau thì lấy bản sau
        let mut ghi: Option<(&V, u8)> = None;
        for o in chu_ds.iter().filter(|o| o.co_khoa("trong_bien_dong")) {
            let diem = u8::from(o.co_khoa("so_giay_to")) + u8::from(o.co_khoa("sinh_nam"));
            if norm_name(chu_bat_buoc(o, "value")?) == khoa && ghi.is_none_or(|g| diem >= g.1) {
                ghi = Some((o, diem));
            }
        }
        let m = nhac.iter().rev().find(|m| norm_name(&gop_trang(m.chu(2))) == khoa);
        let (p, tien_to) = m.map_or((0, ""), |m| (m.dau(0), m.chu(1)));
        let mut nguoi = match ghi {
            Some((o, _)) => o.that().clone(),
            None => tu! { "value" => n.as_str(), "src" => ev.lay("src").cloned() },
        };
        if !tien_to.is_empty() || ghi.is_none() {
            nguoi.dat("tien_to", tien_to);
            nguoi.dat("la_ho", tien_to.starts_with(['h', 'H']));
        }
        if let Some(m) = m {
            let ke = cac.iter().map(|x| x.dau(0)).filter(|&x| x > m.dau(0)).min();
            let sau = Van::moi(f.cat(m.het(0), ke.map_or(m.het(0) + 200, |k| k.min(m.het(0) + 200))));
            if let Some(x) = sinh_nam(&sau)?
                && !nguoi.co_khoa("sinh_nam")
            {
                nguoi.dat("sinh_nam", x);
            }
            if let Some(x) = ngay_sinh(&sau)?.and_then(|s| parse_date(&s))
                && !nguoi.co_khoa("ngay_sinh")
            {
                nguoi.dat("ngay_sinh", x);
            }
            if let Some(x) = so_giay_to(&sau)?
                && !nguoi.co_khoa("so_giay_to")
                && !nguoi.co_khoa("so_giay_to_dinh_chinh")
            {
                nguoi.dat("so_giay_to", x);
            }
        }
        if !nguoi.co_khoa("so_giay_to_dinh_chinh")
            && !nguoi.co_khoa("so_giay_to")
            && names.len() == so_ev.len()
            && let Some(x) = so_ev.get(i)
        {
            nguoi.dat("so_giay_to", x.as_str());
        }
        let dc = dcs.iter().find(|d| d.0 > p).or(dcs.last()).map_or("", |d| d.1.as_str());
        nguoi.dat("dia_chi", dc);
        nguoi.dat("ly_do", ly_do);
        ra.push(nguoi);
    }
    Ok(ra)
}

/// `_chu_hien_tai` → (người của dòng, chủ cũ không lập dòng)
fn chu_hien_tai(nhan: Vec<V>, goc: Vec<V>) -> Kq<(Vec<V>, Vec<V>)> {
    let mut da_nhan = vec![false; goc.len()];
    let mut ra = Vec::new();
    for mut x in nhan {
        let khoa = norm_name(chu_bat_buoc(&x, "value")?);
        let mut vt = None;
        for (i, o) in goc.iter().enumerate() {
            if khoa == norm_name(chu_bat_buoc(o, "value")?) || khoa == ten(o, "ten_goc")? {
                vt = Some(i);
                break;
            }
        }
        if let Some(i) = vt
            && let (V::Tu(x), V::Tu(o)) = (&mut x, &goc[i])
        {
            da_nhan[i] = true;
            for (k, v) in &o.0 {
                if v.trong() || matches!(k.as_ref(), "tien_to" | "la_ho" | "ho_gia_dinh") {
                    continue;
                }
                match x.0.iter_mut().find(|y| y.0 == *k) {
                    Some(y) => y.1 = v.clone(),
                    None => x.0.push((k.clone(), v.clone())),
                }
            }
        }
        ra.push(x);
    }
    let cu = goc.into_iter().zip(da_nhan).filter(|x| !x.1).map(|x| x.0).collect();
    Ok((ra, cu))
}

// ---------------------------------------------------------------- thẻ GT
fn so_the(p: &V) -> Kq<String> {
    p.lay("so_dinh_danh").map_or(Ok(String::new()), V::str_hoac)
}

fn ten_the(p: &V) -> Kq<&str> {
    p.o("ho_ten")?.chu_khoa("value")
}

/// `str(o.get(k) or '')` của hai số giấy tờ
fn cac_so(o: &V) -> Kq<[String; 2]> {
    let so = |k: &str| o.lay(k).map_or(Ok(String::new()), V::str_hoac);
    Ok([so("so_giay_to")?, so("so_giay_to_dinh_chinh")?])
}

type Ghep<'a> = Vec<Option<(&'a V, &'static str)>>;

/// Thẻ có khớp không.
type Xet<'a> = &'a dyn Fn(&V) -> Kq<bool>;

/// `_ghep_gt` → (thẻ và cách khớp của từng chủ, thẻ không khớp chủ nào)
fn ghep_gt<'a>(owners: &[V], persons: &[&'a V]) -> Kq<(Ghep<'a>, Vec<&'a V>)> {
    let mut con = persons.to_vec();
    let mut ra = Vec::new();
    for o in owners {
        let ten_chu: Vec<String> = [norm_name(chu_bat_buoc(o, "value")?), ten(o, "ten_goc")?]
            .into_iter()
            .filter(|t| !t.is_empty())
            .collect();
        let so: Vec<String> = cac_so(o)?.into_iter().filter(|n| !n.is_empty()).collect();
        let theo_ten = |p: &V| Ok::<_, crate::Loi>(ten_chu.contains(&norm_name(ten_the(p)?)));
        let theo_so = |p: &V| {
            let n = so_the(p)?;
            let duoi = n.char_indices().nth(3).and_then(|(i, _)| n.get(i..));
            Ok(!n.is_empty() && (so.contains(&n) || (dai(&n) == 12 && duoi.is_some_and(|d| so.iter().any(|s| s == d)))))
        };
        let gan = |p: &V| {
            let t = ten_the(p)?;
            Ok(ten_chu.iter().any(|c| names_close(c, t)))
        };
        let cach: [(&'static str, Xet); 3] = [("tên", &theo_ten), ("số giấy tờ", &theo_so), ("tên gần giống", &gan)];
        let mut thay = None;
        'cach: for (nhan, f) in cach {
            for (i, p) in con.iter().enumerate() {
                if f(p)? {
                    thay = Some((i, nhan));
                    break 'cach;
                }
            }
        }
        ra.push(thay.map(|(i, nhan)| (con.remove(i), nhan)));
    }
    Ok((ra, con))
}

/// `_the_gt`: mô tả ngắn một thẻ
fn the_gt(p: &V) -> Kq<String> {
    let mut ra = Vec::new();
    let ns = p.o("ngay_sinh")?;
    let ngay = match ns.o("value")?.ngay() {
        Some(n) if n.nam < 1000 => return khong_chac("năm dưới 1000"),
        Some(n) => V::Chu(n.to_string()),
        None => ns.lay("raw").cloned().unwrap_or_default(),
    };
    for x in [p.gia_tri("ho_ten")?, p.lay("so_dinh_danh").unwrap_or(&V::Rong), &ngay] {
        if x.co() {
            ra.push(x.str()?);
        }
    }
    Ok(if ra.is_empty() {
        "(không đọc được)".to_string()
    } else {
        ra.join(", ")
    })
}

/// Gợi ý thẻ có thể cùng người với chủ trên GCN.
fn goi_y(p: &V, owners: &[V]) -> Kq<String> {
    let n = so_the(p)?;
    let t = ten_the(p)?;
    let (mut gan, mut cut) = (Vec::new(), Vec::new());
    for o in owners {
        for s in cac_so(o)? {
            let lech = || s.chars().zip(n.chars()).filter(|(a, b)| a != b).count();
            if !s.is_empty() && !n.is_empty() && dai(&s) == dai(&n) && lech() == 1 {
                gan.push(format!("{} ({s})", o.o("value")?.str()?));
            }
        }
        let v = chu_bat_buoc(o, "value")?;
        if ten_cut(v, t) {
            cut.push(v);
        }
    }
    let mut ra = String::new();
    if !gan.is_empty() {
        ra += &format!(" — số gần giống chủ GCN {}: lệch 1 chữ số, xem ảnh", gan.join(", "));
    }
    if !cut.is_empty() {
        ra += &format!(
            " — tên thẻ trùng phần đầu tên chủ GCN máy đọc là \"{}\" (tên GCN có thể đọc cụt / thừa chữ): có thể cùng người, xem ảnh và sửa H",
            cut.join(", ")
        );
    }
    if norm_name(t).is_empty() {
        ra += " — thẻ không đọc được họ tên: không rõ có phải chủ trên GCN, xem ảnh";
    }
    Ok(ra)
}

const REL_GT_NGUOI_KHAC: &str = "Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)";

/// `_nguoi_sd_hien_tai` → (O, P, Q, lý do Q)
fn nguoi_sd(p: Option<&V>, db: &DiaBan) -> Kq<[String; 4]> {
    let Some(p) = p else {
        return Ok(Default::default());
    };
    let mot = |w: &str| {
        let mut k = w.chars();
        let dau: String = k.next().map_or(String::new(), |c| c.to_uppercase().collect());
        format!("{dau}{}", k.as_str().to_lowercase())
    };
    let t = p.gia_tri("ho_ten")?.str_hoac()?;
    let o = py::cac_tu(&t).map(mot).collect::<Vec<_>>().join(" ");
    let tt = p.o("thuong_tru")?.chu_khoa("value")?;
    let q = if tt.is_empty() {
        HaiCap {
            x: String::new(),
            ok: false,
            ly_do: "thẻ GT không ghi / không đọc được nơi thường trú".to_string(),
        }
    } else {
        (db.hai_cap)(tt)?
    };
    Ok([o, so_the(p)?, q.x, if q.ok { String::new() } else { q.ly_do }])
}

// ---------------------------------------------------------------- cột của dòng
re!(ONG, r"ong");
re!(BA, r"ba");

/// `_gioi_tinh_gcn`
fn gioi_tinh_gcn(tien_to: &str) -> &'static str {
    let f = fold(tien_to);
    let co = |rx: &regex::Regex| {
        rx.find_iter(&f).any(|m| {
            !f.get(..m.start()).is_some_and(|s| s.ends_with(py::la_tu)) && !f.get(m.end()..).is_some_and(|s| s.starts_with(py::la_tu))
        })
    };
    match (co(&ONG), co(&BA)) {
        (true, false) => "Nam",
        (false, true) => "Nữ",
        _ => "",
    }
}

/// `_phap_nhan`
fn phap_nhan(owners: &[V]) -> &'static str {
    if owners.iter().any(|o| o.co_khoa("la_ho") || o.co_khoa("ho_gia_dinh")) {
        return "Hộ gia đình";
    }
    match owners.len() {
        0 => "",
        1 => "Cá nhân",
        _ => "Vợ chồng",
    }
}

/// `_vai_tro`
fn vai_tro(pn: &str, owners: &[V], i: usize, k: &str) -> &'static str {
    let vo_chong = match k {
        "Nam" => "Chồng",
        "Nữ" => "Vợ",
        _ => "",
    };
    match pn {
        "Cá nhân" => "Cá nhân",
        "Vợ chồng" => vo_chong,
        "Hộ gia đình" => {
            let chu = owners.iter().position(|o| o.co_khoa("la_ho")).unwrap_or(0);
            if i == chu {
                "Chủ hộ"
            } else if i == usize::from(chu == 0) {
                vo_chong
            } else {
                "Thành viên"
            }
        }
        _ => "",
    }
}

/// `_cmnd_gcn`
fn cmnd_gcn(o: &V, amend: &[&V]) -> Kq<String> {
    let cac = [norm_name(chu_bat_buoc(o, "value")?), ten(o, "ten_goc")?];
    let mut ds = vec![o];
    for x in amend {
        if cac.contains(&norm_name(chu_bat_buoc(x, "value")?)) {
            ds.push(x);
        }
    }
    for x in ds {
        for n in cac_so(x)? {
            if la_cmnd(&n) {
                return Ok(n);
            }
        }
    }
    Ok(String::new())
}

/// `_loai_dat_thua`
struct LoaiDat {
    ds: Vec<V>,
    du: Vec<V>,
    /// (Z, AA), (AE, AF), (AJ, AK)
    o: [(V, V); 3],
    nguon_goc: V,
    thoi_han: V,
}

fn loai_dat_thua(parcel: Option<&V>, mds: &[&V], nguon_goc: &V, thoi_han: &V) -> Kq<LoaiDat> {
    let mut ds: Vec<V> = mds.iter().map(|m| (*m).clone()).collect();
    let (mut ng, mut th) = (nguon_goc.clone(), thoi_han.clone());
    if let Some(p) = parcel {
        let gt = |k: &str, md: &V| p.lay(k).and_then(|x| x.lay("value")).filter(|v| v.co()).unwrap_or(md).clone();
        if p.co_khoa("muc_dich_ds") {
            ds = ds_khoa(p, "muc_dich_ds")?.to_vec();
        } else if let Some(md) = p.lay("muc_dich").filter(|m| m.co()) {
            let mut md = md.that().clone();
            md.dat("dien_tich", V::Rong);
            ds = vec![md];
            ng = gt("nguon_goc", nguon_goc);
            th = gt("thoi_han", thoi_han);
        }
    }
    let du = if ds.len() > 3 { ds.split_off(3) } else { Vec::new() };
    let mut o: [(V, V); 3] = std::array::from_fn(|_| (V::from(""), V::from("")));
    for (i, cot) in o.iter_mut().enumerate() {
        let md = ds.get(i).filter(|m| m.co());
        if let Some(md) = md {
            cot.0 = md.lay("ma").filter(|m| m.co()).cloned().unwrap_or_else(|| V::from(""));
        }
        if let Some(dt) = md.and_then(|m| m.lay("dien_tich")) {
            cot.1 = dt.clone();
        } else if i == 0
            && let Some(p) = parcel
            && !p.gia_tri("dien_tich")?.trong()
        {
            cot.1 = p.gia_tri("dien_tich")?.clone();
        }
    }
    Ok(LoaiDat {
        ds,
        du,
        o,
        nguon_goc: ng,
        thoi_han: th,
    })
}

/// `_ghi_loai_dat`
fn ghi_loai_dat(fs: &mut Tu, ghi: &mut Vec<String>, ld: &LoaiDat) -> Kq<()> {
    for ((cot, _), md) in CAP_LOAI_DAT.into_iter().zip(&ld.ds) {
        if md.co_khoa("quy_doi") {
            let mut src = match md.lay("src").map(V::that) {
                Some(V::Tu(t)) => t.clone(),
                _ => Tu::default(),
            };
            src.dat("conf", 0);
            fs.dat(cot, V::Tu(src));
            ghi.push(format!(
                "Cột {cot} = {} quy đổi từ ký hiệu cũ \"{}\" trên GCN — xem lại mã loại đất",
                md.o("ma")?.str()?,
                md.o("raw")?.str()?
            ));
        } else if !md.co_khoa("ma") {
            ghi.push(format!(
                "Mục đích sử dụng ghi \"{}\": chưa có mã tương ứng, điền {cot} theo quy định hiện hành",
                md.o("raw")?.str()?
            ));
        }
        if let Some(ma) = md.lay("ma").filter(|m| m.co())
            && !ma.chu().is_some_and(|m| MA_LOAI_DAT_MAU.contains(&m))
        {
            ghi.push(format!(
                "Cột {cot} = {} không có trong danh sách chọn của mẫu ({}): xem lại",
                ma.str()?,
                MA_LOAI_DAT_MAU.join(", ")
            ));
        }
    }
    if !ld.du.is_empty() {
        let mut cac = Vec::new();
        for m in &ld.du {
            let dt = m.lay("dien_tich").map_or(Ok(String::new()), V::str_hoac)?;
            cac.push(py::cat(&format!("{} {dt}", m.o("raw")?.str()?)).to_string());
        }
        ghi.push(format!(
            "Thửa ghi {} loại đất; báo cáo chỉ có 3 cột loại đất, phần còn lại: {}",
            ld.du.len() + 3,
            cac.join("; ")
        ));
    }
    Ok(())
}

// ---------------------------------------------------------------- dựng dòng
/// Phần GCN chung của mọi dòng.
#[derive(Default)]
struct PhanGcn<'a> {
    serial: Option<&'a V>,
    ngay_cap: Option<&'a V>,
    sv: Option<&'a V>,
    so_vao_so: String,
    parcels: &'a [V],
    amend: Vec<&'a V>,
    dia_chi: V,
    mds: Vec<&'a V>,
    thoi_han: V,
    nguon_goc: V,
}

fn value_hoac(c: Option<&V>) -> Kq<V> {
    c.map_or_else(|| Ok(V::from("")), |c| c.o("value").cloned())
}

fn doc_gcn<'a>(cert: &'a V, ma: &str, issues: &mut Vec<String>) -> Kq<PhanGcn<'a>> {
    let (serial, n1) = chon_so_phat_hanh(cert, ma)?;
    let (ngay_cap, n2) = chon_ngay_cap(cert)?;
    let (sv, n3) = chon_so_vao_so(cert)?;
    let so_vao_so = sv.map_or(Ok(String::new()), |s| Ok(chuan_so_vao_so(&s.o("value")?.str_hoac()?)))?;
    issues.extend([n1, n2, n3].into_iter().filter(|n| !n.is_empty()));
    let cac = |k: &str| Ok::<Vec<&'a V>, crate::Loi>(ds_khoa(cert, k)?.iter().collect());
    let (dc, _) = chon(&cac("dia_chi_thua")?, |c| Ok(!c.co_khoa("suy_ra")))?;
    if let Some(dc) = dc.filter(|d| d.co_khoa("suy_ra")) {
        issues.push(format!(
            "Địa chỉ thửa suy ra từ dòng thôn in rời trên GCN mẫu 2003 (\"{}\"): xem lại ảnh",
            dc.o("value")?.str()?
        ));
    }
    let muc_dich = cac("muc_dich")?;
    let mut mds: Vec<&V> = muc_dich.iter().copied().filter(|m| m.lay("dien_tich").is_some()).collect();
    let mut n4 = String::new();
    if mds.is_empty() {
        let (md, n) = chon(&muc_dich, |c| Ok(c.co_khoa("ma")))?;
        mds.extend(md.filter(|m| m.co()));
        n4 = n;
    }
    let (th, _) = chon(&cac("thoi_han")?, khong_uu_tien)?;
    let (ng, _) = chon(&cac("nguon_goc")?, khong_uu_tien)?;
    if !n4.is_empty() {
        issues.push(format!("Mục đích sử dụng: {n4}"));
    }
    let bien_dong = ds_khoa(cert, "bien_dong")?;
    if !bien_dong.is_empty() {
        let mut ds = Vec::new();
        for b in bien_dong {
            let dau = b.lay("value").filter(|v| v.co()).or(b.lay("raw")).unwrap_or(&V::Rong).str()?;
            let nd = match b.lay("noi_dung") {
                Some(x) => x.chu().map_or_else(|| khong_chac("nội dung biến động"), Ok)?,
                None => "",
            };
            let nd = nd.char_indices().nth(120).map_or(nd, |(i, _)| nd.get(..i).unwrap_or(nd));
            ds.push(format!("{dau}: {nd}"));
        }
        issues.push(format!("Có {} dòng biến động/đính chính: {}", ds.len(), ds.join(" | ")));
    }
    let parcels = ds_khoa(cert, "thua")?;
    if parcels.len() > 1 {
        issues.push(format!(
            "GCN có {} bộ thửa/tờ/diện tích đọc được (nhiều thửa hoặc thửa lịch sử): kiểm tra",
            parcels.len()
        ));
    }
    Ok(PhanGcn {
        serial,
        ngay_cap,
        sv,
        so_vao_so,
        parcels,
        amend: ds_khoa(cert, "chu")?.iter().filter(|o| o.co_khoa("trong_bien_dong")).collect(),
        dia_chi: value_hoac(dc)?,
        mds,
        thoi_han: value_hoac(th)?,
        nguon_goc: value_hoac(ng)?,
    })
}

/// Cùng tên ở trang cấp và phần biến động mà số giấy tờ khác nhau → ghi chú.
fn so_khac_bien_dong(owners: &[V], amend: &[&V], issues: &mut Vec<String>) -> Kq<()> {
    let mut goc: Vec<(String, &V)> = Vec::new();
    for o in owners {
        let t = o.lay("ten_goc").filter(|t| t.co()).map_or_else(|| o.o("value"), Ok)?;
        goc.push((norm_name(t.chu().unwrap_or("")), o));
    }
    for o in amend {
        let k = norm_name(chu_bat_buoc(o, "value")?);
        let Some((_, base)) = goc.iter().rev().find(|g| g.0 == k) else {
            continue;
        };
        let (so, so_goc) = (o.chu_khoa("so_giay_to")?, base.chu_khoa("so_giay_to")?);
        let dinh_chinh = base.lay("so_giay_to_dinh_chinh").and_then(V::chu);
        if !so.is_empty() && !so_goc.is_empty() && so != so_goc && Some(so) != dinh_chinh {
            issues.push(format!(
                "\"{}\": số giấy tờ ở phần biến động ({so}) khác trang cấp ({so_goc}); dùng trang cấp, xem ảnh",
                chu_bat_buoc(o, "value")?
            ));
        }
    }
    Ok(())
}

/// `build_rows` → (các dòng, ghi chú của hồ sơ); `cert` None = không có GCN
pub fn build_rows(ma: &str, persons: &[V], orphans: &[V], cert: Option<&V>, files: &V, db: &DiaBan) -> Kq<(Vec<V>, Vec<String>)> {
    let mut issues = match cert {
        Some(c) => cac_chu(c, "issues")?,
        None => Vec::new(),
    };
    issues.retain(|i| !i.starts_with("Không đọc được số phát hành") && !i.starts_with("Không đọc được ngày cấp"));
    let (gcn_file, gt_file) = (ten_file(files, "GCN")?, ten_file(files, "GT")?);
    let g = match cert {
        Some(c) => doc_gcn(c, ma, &mut issues)?,
        None => {
            issues.push("Không có file GCN hợp lệ trong hồ sơ".to_string());
            PhanGcn {
                dia_chi: V::from(""),
                thoi_han: V::from(""),
                nguon_goc: V::from(""),
                ..PhanGcn::default()
            }
        }
    };
    if persons.is_empty() {
        issues.push("Không có GT hợp lệ hoặc không đọc được thẻ nào".to_string());
    }
    let trong = V::Tu(Tu::default());
    let cert = cert.unwrap_or(&trong);
    let mut owners = chu_goc(cert, &mut issues)?;
    so_khac_bien_dong(&owners, &g.amend, &mut issues)?;
    let (nhan, mot_phan) = nguoi_nhan(cert)?;
    let co_nhan = !nhan.is_empty();
    let mut chu_cu = Vec::new();
    if mot_phan {
        issues.push(
            "Trang Những thay đổi ghi chuyển quyền MỘT PHẦN thửa (giảm diện tích / phần còn lại): H–N giữ chủ ở trang cấp — xác minh chủ sử dụng và diện tích còn lại"
                .to_string(),
        );
    }
    if let Some(dau) = nhan.first() {
        let ly_do = dau.chu_khoa("ly_do")?.to_string();
        (owners, chu_cu) = chu_hien_tai(nhan, owners)?;
        let cu = chu_cu.iter().map(|o| chu_bat_buoc(o, "value")).collect::<Kq<Vec<_>>>()?;
        let them = if cu.is_empty() {
            String::new()
        } else {
            format!("; chủ cũ không lập dòng: {}", cu.join(", "))
        };
        issues.push(format!(
            "GCN có chuyển quyền ({ly_do}): H–N ghi người nhận ở lần thay đổi cuối{them}"
        ));
    }
    let owners = &owners[..];
    let (gt_cua, con) = ghep_gt(owners, &persons.iter().collect::<Vec<_>>())?;
    let (the_cu, mut con) = ghep_gt(&chu_cu, &con)?;
    let the_cu = the_cu.into_iter().flatten().map(|x| the_gt(x.0)).collect::<Kq<Vec<_>>>()?;
    if !the_cu.is_empty() {
        issues.push(format!(
            "Thẻ GT của chủ cũ (đã chuyển quyền, không lập dòng): {}",
            the_cu.join("; ")
        ));
    }
    let mut nghi = false;
    let mut co_ten = Vec::new();
    for p in &con {
        for o in owners {
            nghi |= ten_cut(chu_bat_buoc(o, "value")?, ten_the(p)?);
        }
        if !norm_name(ten_the(p)?).is_empty() {
            co_ten.push(*p);
        }
    }
    let mo_ta = |ds: &[&V]| {
        let mot = |p: &&V| Ok::<_, crate::Loi>(format!("{}{}", the_gt(p)?, goi_y(p, owners)?));
        Ok::<_, crate::Loi>(ds.iter().map(mot).collect::<Kq<Vec<String>>>()?.join("; "))
    };
    let mut sd_hien_tai: Vec<&V> = Vec::new();
    if !owners.is_empty() && !co_ten.is_empty() && gt_cua.iter().all(Option::is_none) && !co_nhan && !mot_phan && !nghi {
        co_ten.truncate(owners.len());
        sd_hien_tai = co_ten;
        issues.push(format!(
            "GT là giấy tờ của người khác, GCN không có chuyển quyền: O/P/Q ghi người trên thẻ GT (người sử dụng hiện tại): {}",
            mo_ta(&sd_hien_tai)?
        ));
        con.retain(|p| !sd_hien_tai.iter().any(|x| std::ptr::eq(*p, *x)));
    }
    if !con.is_empty() && !owners.is_empty() {
        issues.push(format!("Thẻ GT không khớp người nào trên GCN (không lập dòng): {}", mo_ta(&con)?));
    }
    for o in orphans {
        let them = if o.co_khoa("file") {
            format!(": {} trang {}", str_khoa(o, "file", "")?, str_khoa(o, "page", "")?)
        } else {
            String::new()
        };
        issues.push(format!("Thẻ GT không đọc được số định danh (không lập dòng){them}"));
    }
    if !g.amend.is_empty() && !co_nhan && !mot_phan {
        issues.push("Phần Những thay đổi có tên người nhưng không nhận ra chuyển quyền: xác minh chủ sử dụng hiện tại (H)".to_string());
    }
    let so_trang = format!(
        "{} / {}",
        cert.lay("trang").map_or(Ok(0), |t| t.ds().map(<[V]>::len))?,
        if persons.is_empty() {
            "0".to_string()
        } else {
            str_khoa(files, "_gt_pages", "0")?
        }
    );
    let d = DungDong {
        ma,
        g: &g,
        owners,
        pn: phap_nhan(owners),
        dc_chung: owners
            .iter()
            .find_map(|o| o.lay("dia_chi").filter(|d| d.co()))
            .cloned()
            .unwrap_or_else(|| V::from("")),
        gcn_file,
        gt_file,
        so_trang,
        issues: &issues,
        db,
    };
    let nguoi: Vec<Nguoi> = if !owners.is_empty() {
        owners
            .iter()
            .zip(&gt_cua)
            .enumerate()
            .map(|(i, (o, gt))| Nguoi {
                i,
                o: Some(o),
                gt: gt.map(|x| x.0),
                cach: gt.map_or("", |x| x.1),
                sd: sd_hien_tai.get(i).copied(),
            })
            .collect()
    } else {
        let mot = |gt| Nguoi {
            i: 0,
            o: None,
            gt,
            cach: "chỉ GT",
            sd: None,
        };
        if persons.is_empty() {
            vec![mot(None)]
        } else {
            persons.iter().map(|p| mot(Some(p))).collect()
        }
    };
    let mut rows = Vec::new();
    for n in &nguoi {
        d.cua_nguoi(n, &mut rows)?;
    }
    ap_dung_skill_viet_yen(&mut rows, owners, &gt_cua, cert, co_nhan, db.don_vi, &mut issues)?;
    Ok((rows, issues))
}

struct Nguoi<'a> {
    i: usize,
    o: Option<&'a V>,
    gt: Option<&'a V>,
    cach: &'static str,
    sd: Option<&'a V>,
}

struct DungDong<'a> {
    ma: &'a str,
    g: &'a PhanGcn<'a>,
    owners: &'a [V],
    pn: &'static str,
    dc_chung: V,
    gcn_file: String,
    gt_file: String,
    so_trang: String,
    issues: &'a [String],
    db: &'a DiaBan<'a>,
}

impl DungDong<'_> {
    fn cua_nguoi(&self, n: &Nguoi, rows: &mut Vec<V>) -> Kq<()> {
        let (g, rong) = (self.g, || V::from(""));
        let [cot_o, cot_p, cot_q, ly_do_q] = nguoi_sd(n.sd, self.db)?;
        let rel = match (n.sd, n.o) {
            (Some(_), _) => REL_GT_NGUOI_KHAC.to_string(),
            (None, Some(o)) => match n.cach {
                "tên" => "Chủ trên GCN".to_string(),
                "số giấy tờ" => "Chủ trên GCN (khớp theo số giấy tờ, tên GCN đọc khác)".to_string(),
                "tên gần giống" => format!(
                    "Chủ trên GCN (tên GCN đọc là \"{}\", gần giống thẻ — xem ảnh)",
                    chu_bat_buoc(o, "value")?
                ),
                _ => "Trên GCN, thiếu GT".to_string(),
            },
            (None, None) if n.gt.is_some() => "Không đọc được tên chủ trên GCN, chỉ có GT".to_string(),
            (None, None) => "Không đọc được người nào".to_string(),
        };
        // thẻ và chủ cùng có mới dùng thẻ cho I / J / K / L
        let cung = n.gt.filter(|_| n.o.is_some());
        let lay = |k: &str| n.o.and_then(|o| o.lay(k)).filter(|v| v.co());
        let so_gcn = lay("so_giay_to_dinh_chinh").or(lay("so_giay_to")).cloned().unwrap_or_else(rong);
        let so_gcn_chu = so_gcn.chu().map_or_else(|| khong_chac("số giấy tờ"), Ok)?;
        let so_gt = cung.map_or(Ok(String::new()), so_the)?;
        let ns_gt = cung.map_or(Ok(None), |p| p.gia_tri("ngay_sinh").map(V::ngay))?;
        let tien_to = lay("tien_to").map_or(Ok(""), |t| t.chu().map_or_else(|| khong_chac("danh xưng"), Ok))?;
        let k_gcn = gioi_tinh_gcn(tien_to);
        let k = if !k_gcn.is_empty() {
            V::from(k_gcn)
        } else {
            let k = cung.map_or(Ok(None), |p| p.gia_tri("gioi_tinh").map(Some))?;
            k.filter(|k| k.co()).cloned().unwrap_or_else(rong)
        };
        let mut l = match n.o {
            Some(_) => lay("dia_chi").cloned().unwrap_or_else(|| self.dc_chung.clone()),
            None => rong(),
        };
        let mut l_gt = false;
        if let Some(p) = cung
            && !l.co()
            && p.gia_tri("thuong_tru")?.co()
        {
            l = p.gia_tri("thuong_tru")?.clone();
            l_gt = true;
        }
        let cot_i = if la_cccd(&so_gt) { V::from(so_gt.as_str()) } else { so_gcn.clone() };
        let cot_j = match ns_gt {
            Some(x) => V::Ngay(x),
            None => lay("ngay_sinh").or(lay("sinh_nam")).cloned().unwrap_or_else(rong),
        };
        let vt = match n.o {
            Some(_) => vai_tro(self.pn, self.owners, n.i, k.chu().unwrap_or("")),
            None => "",
        };
        let az = n.o.map_or(Ok(String::new()), |o| cmnd_gcn(o, &g.amend))?;
        let ngay_cap = match g.ngay_cap {
            Some(c) => c.o("value")?.ngay().map_or_else(rong, V::Ngay),
            None => rong(),
        };
        let targets: Vec<Option<&V>> = if g.parcels.is_empty() {
            vec![None]
        } else {
            g.parcels.iter().map(Some).collect()
        };
        for parcel in targets {
            let ld = loai_dat_thua(parcel, &g.mds, &g.nguon_goc, &g.thoi_han)?;
            let so = |k: &str| match parcel {
                Some(p) => Ok(so_to_thua(&p.gia_tri(k)?.str_hoac()?).to_string()),
                None => Ok(String::new()),
            };
            let (t, u) = (so("so_to")?, so("so_thua")?);
            let mut fs = Tu::default();
            let mut ghi: Vec<String> = Vec::new();
            let [(z, aa), (ae, af), (aj, ak)] = ld.o.clone();
            let mut r = tu! {
                "B" => V::Rong, "C" => value_hoac(g.serial)?, "D" => ngay_cap.clone(), "E" => g.so_vao_so.as_str(),
                "H" => value_hoac(n.o)?, "I" => cot_i.clone(), "J" => cot_j.clone(), "K" => k.clone(), "L" => l.clone(), "M" => self.pn, "N" => vt,
                "O" => cot_o.as_str(), "P" => cot_p.as_str(), "Q" => cot_q.as_str(), "R" => "",
                "T" => t.as_str(), "U" => u.as_str(), "X" => g.dia_chi.clone(),
                "Z" => z, "AA" => aa, "AB" => "", "AE" => ae, "AF" => af, "AG" => "", "AJ" => aj, "AK" => ak, "AL" => "",
                "AY" => "Loại 4", "AZ" => az.as_str(),
                "_ma_ho_so" => self.ma, "_file_gcn" => self.gcn_file.as_str(), "_file_gt" => self.gt_file.as_str(), "_rel" => rel.as_str(),
                "_so_trang" => self.so_trang.as_str(), "_thoi_han" => ld.thoi_han.clone(),
                "_muc_dich_raw" => match ld.ds.first() { Some(m) => m.o("raw")?.clone(), None => rong() },
                "_nguon_goc_gcn" => ld.nguon_goc.clone(),
                "_sinh_nam_gcn" => match n.o.map(V::that) { Some(V::Tu(o)) => o.lay("sinh_nam").cloned().unwrap_or_else(rong), _ => rong() },
                "_issues" => V::Rong, "_fields_src" => V::Rong,
            };
            if let V::Tu(d) = &mut r {
                for (cot, _, moi) in ap_dung_nguon_goc(d, false)? {
                    d.dat(cot, moi);
                }
            }
            if !ly_do_q.is_empty() {
                fs.dat("Q", tu! { "conf" => 0 });
                ghi.push(format!(
                    "Cột Q giữ địa chỉ thường trú như thẻ GT, chưa đổi được sang 2 cấp: {ly_do_q}"
                ));
            }
            let src = |f: &V| f.lay("src").cloned().unwrap_or_default();
            if let Some(o) = n.o {
                fs.dat("H", src(o));
                if o.lay("status").and_then(V::chu) == Some("mo") {
                    ghi.push("Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh".to_string());
                }
                if n.gt.is_some() && cot_i.chu() == Some(&so_gt) && !so_gcn_chu.is_empty() && so_gcn_chu != so_gt {
                    ghi.push(format!("I theo CCCD trên thẻ GT ({so_gt}); GCN ghi {so_gcn_chu}"));
                } else if n.gt.is_some() && !so_gt.is_empty() && !la_cccd(&so_gt) {
                    ghi.push(format!("Thẻ GT ghi số {so_gt} (không phải CCCD 12 số): I lấy số trên GCN"));
                }
                if !cot_i.co() {
                    ghi.push("Không có CCCD trên thẻ GT cùng tên và GCN không ghi / không đọc được số giấy tờ: để trống I".to_string());
                }
                if !cot_j.co() {
                    ghi.push("Không có ngày sinh trên thẻ GT cùng tên và GCN không ghi / không đọc được năm sinh: để trống J".to_string());
                } else if cot_j.ngay().is_none() {
                    ghi.push(format!("GCN chỉ ghi năm sinh: J ghi năm {}", cot_j.str()?));
                }
                if !k.co() {
                    ghi.push(format!("Danh xưng trên GCN \"{tien_to}\" không rõ giới tính: điền K"));
                } else if k_gcn.is_empty() {
                    ghi.push(format!("Cột K theo thẻ GT vì danh xưng trên GCN \"{tien_to}\" không rõ giới tính"));
                }
                if l_gt {
                    ghi.push("GCN không ghi / không đọc được địa chỉ thường trú: L lấy theo thẻ GT, xem lại".to_string());
                } else if !l.co() {
                    ghi.push("GCN không ghi / không đọc được địa chỉ thường trú: để trống L".to_string());
                }
                if !self.pn.is_empty() && vt.is_empty() {
                    ghi.push(format!("Không xác định được vai trò ({}, giới tính trống): điền N", self.pn));
                }
            } else if let Some(p) = n.gt {
                ghi.push(format!(
                    "Không đọc được tên chủ trên GCN: H/I/J… để trống; thẻ GT ghi {}",
                    the_gt(p)?
                ));
            }
            if let Some(p) = cung {
                ghi.extend(cac_chu(p, "issues")?);
            }
            if rel != "Chủ trên GCN" {
                ghi.push(rel.clone());
            }
            if let Some(s) = g.serial {
                fs.dat("C", src(s));
                if s.lay("status").and_then(V::chu) == Some("mo") {
                    ghi.push("Số phát hành đọc mờ".to_string());
                }
            }
            if let Some(s) = g.ngay_cap {
                fs.dat("D", src(s));
            }
            if let Some(s) = g.sv {
                fs.dat("E", src(s));
            }
            if let Some(p) = parcel {
                for (cot, khoa, v) in [("T", "so_to", t.as_str()), ("U", "so_thua", &u), ("AA", "dien_tich", "")] {
                    let f = p.o(khoa)?;
                    fs.dat(cot, src(f));
                    let gt = gia_tri(f);
                    if f.co_khoa("raw") && gt.trong() {
                        ghi.push(format!(
                            "Cột {cot}: đọc \"{}\" nhưng không chuẩn hóa được, để trống",
                            f.o("raw")?.str()?
                        ));
                    } else if cot != "AA" && !gt.trong() && v.is_empty() {
                        ghi.push(format!("Cột {cot}: GCN ghi \"{}\" (không phải số tờ/thửa): để trống", gt.str()?));
                    }
                }
            }
            if CAP_NGUON_GOC.iter().any(|x| r.co_khoa(x.0)) && !r.co_khoa("D") {
                ghi.push("Chưa có ngày cấp (D) để xác định sổ đỏ / sổ hồng: AB/AG/AL để trống, điền theo màu GCN".to_string());
            }
            ghi_loai_dat(&mut fs, &mut ghi, &ld)?;
            ghi.extend(self.issues.iter().cloned());
            if let V::Tu(d) = &mut r {
                ap_dung_dia_chi_bddc(d, self.db.ma_xa, self.db.bang, self.db.don_vi)?;
            }
            let ly_do = r.chu_khoa("_ly_do_vw")?.to_string();
            if !ly_do.is_empty() {
                ghi.push(ly_do);
            }
            r.dat("_issues", ghi);
            r.dat("_fields_src", V::Tu(fs));
            rows.push(r);
        }
        Ok(())
    }
}

/// Nhãn lỗi chuẩn (skill OCR Việt Yên, 16/12/2026) — `validate.ERROR_LABEL` / `gan_nhan_loi`.
const NHAN_LOI: [&str; 6] = [
    "THIEU_GIAY_TO_DONG_CHU",
    "THUA_KE_CAN_XAC_MINH",
    "CHUYEN_NHUONG_MOT_PHAN",
    "MA_KHONG_KHOP",
    "CHENH_THUA",
    "THIEU_GT",
];

/// `validate._apply_viet_yen_skill`: T theo TDP (Dục Quang ODT, còn lại ONT); chủ đã mất chưa đăng ký thừa kế →
/// I = Chết, R = Thừa kế khi có O, nhãn THUA_KE_CAN_XAC_MINH; đồng chủ thiếu GT → loại cả hồ sơ.
fn ap_dung_skill_viet_yen(
    rows: &mut [V],
    owners: &[V],
    gt_cua: &[Option<(&V, &'static str)>],
    cert: &V,
    co_nhan: bool,
    don_vi: Option<&str>,
    issues: &mut Vec<String>,
) -> Kq<()> {
    let don_vi = fold(don_vi.unwrap_or_default());
    let mut bien_dong = String::new();
    if let Some(ds) = cert.lay("bien_dong") {
        for b in ds.ds()? {
            bien_dong.push_str(&fold(b.chu_khoa("noi_dung")?));
            bien_dong.push(' ');
        }
    }
    let chu_mat = (bien_dong.contains("da chet") || bien_dong.contains("da mat") || bien_dong.contains("qua doi"))
        && (!co_nhan || bien_dong.contains("chua dang ky") || bien_dong.contains("chua lam"));
    let thieu = owners.len() >= 2 && !chu_mat && gt_cua.iter().any(Option::is_none);
    for r in rows.iter_mut() {
        let mut ghi: Vec<String> = match r.lay("_issues") {
            Some(v) => v.ds()?.iter().map(|x| x.str()).collect::<Kq<Vec<_>>>()?,
            None => Vec::new(),
        };
        let mut nhan: Vec<&str> = Vec::new();
        if r.chu_khoa("_muc_dich_raw")?.trim().eq_ignore_ascii_case("T")
            && r.chu_khoa("Z")? == "ONT"
            && (don_vi.contains("duc quang") || fold(r.chu_khoa("X")?).contains("duc quang"))
        {
            r.dat("Z", "ODT");
            ghi.push("Cột Z = ODT: ký hiệu cũ \"T\" (đất ở) ở TDP Dục Quang ra ODT theo phân loại địa bàn (TDP khác ONT)".to_string());
        }
        if chu_mat && !r.chu_khoa("H")?.is_empty() {
            r.dat("I", "Chết");
            if !r.chu_khoa("O")?.is_empty() {
                r.dat("R", "Thừa kế");
            }
            nhan.push("THUA_KE_CAN_XAC_MINH");
            ghi.push(
                "CẦN SOÁT: chủ trên GCN đã mất, chưa thấy đăng ký thừa kế — I ghi Chết, O/P/Q người nhận, R Thừa kế; xác minh quyền thừa kế trước khi đạt chuẩn"
                    .to_string(),
            );
        }
        if thieu {
            r.dat("_loai_ca_ho_so", true);
            ghi.push(
                "Đồng chủ thiếu giấy tờ của một người: loại cả hồ sơ sang Chưa đạt chuẩn (không giữ dòng người đủ giấy tờ)".to_string(),
            );
        }
        let noi = ghi.join("\n");
        for (n, mau) in [
            ("CHUYEN_NHUONG_MOT_PHAN", "chuyển quyền MỘT PHẦN"),
            ("MA_KHONG_KHOP", "KHÁC mã hồ sơ"),
            ("CHENH_THUA", "bộ thửa/tờ/diện tích"),
            ("THIEU_GT", "Không có GT hợp lệ"),
        ] {
            if noi.contains(mau) {
                nhan.push(n);
            }
        }
        if thieu {
            nhan.push("THIEU_GIAY_TO_DONG_CHU");
        }
        let nhan: Vec<String> = NHAN_LOI.iter().filter(|n| nhan.contains(n)).map(|n| n.to_string()).collect();
        if !nhan.is_empty() {
            r.dat("_nhan_loi", nhan);
        }
        r.dat("_issues", ghi);
    }
    if thieu {
        issues.push("THIEU_GIAY_TO_DONG_CHU: đồng chủ thiếu GT — cả hồ sơ chưa đạt chuẩn".to_string());
    }
    if chu_mat {
        issues.push("THUA_KE_CAN_XAC_MINH: chủ đã mất, cần xác minh thừa kế".to_string());
    }
    Ok(())
}
