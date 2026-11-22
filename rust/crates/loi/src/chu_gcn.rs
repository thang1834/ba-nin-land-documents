//! Người trên GCN: chủ ở trang cấp, người trong phần Những thay đổi, đính chính tên (scripts/ocr/extract.py: _owners_from,
//! vung_bien_dong, _dinh_chinh_ten).

use crate::chu::{fold, norm_name};
use crate::gia::{V, tu};
use crate::loi::Kq;
use crate::mau::{Khop, Mau, Van, mau};
use crate::ngay::parse_date;
use crate::py::{self, cat, cat_chu, gop_trang, la_trang};
use crate::trang::Doc;

mau!(
    OWNER,
    r"(?<![A-Za-zĐđÀ-ỹ])([Hh][ộo]\s+[ôoÔO]ng|[Hh][ộo]\s+[bB][àa]|[ÔOôo]ng|[Bb][àa])\s*[:.]?[ \t]*\|?[ \t]*([A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+(?:[ \t]+(?!Sinh[ \t]*(?:n[ăa][mn]|ngày|[:.\d|])|Năm[ \t]+sinh|Thường[ \t]+trú|Mất(?![A-Za-zĐđÀ-ỹ])|Số(?![A-Za-zĐđÀ-ỹ])|CMND|CMTND|CCCD)(?:[A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+|[vV]ăn|[tT]hị)){1,5})"
);
mau!(
    SINH_NAM,
    r"(?:sinh\s*n[aă]m|n[aă]m\s*sinh|(?<![a-z])sn(?![a-z]))\s*[:.]*\s*\|?\s*(\d{4})"
);
mau!(
    NGAY_SINH,
    r"(?:sinh\s*ngay|ngay\s*sinh)\s*[:.]*\s*(\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{4})"
);
mau!(
    GIAY_TO,
    r"(?:cmnd|cmtnd|cccd|can\s*cuoc|chung\s*minh|dinh\s*danh)[^\d\n]{0,25}(\d{12}|\d{4}\s\d{4}\s\d{4}|\d{3}\s\d{3}\s\d{3}\s\d{3}|\d{9}|\d{3}\s\d{3}\s\d{3})"
);
mau!(
    THUONG_TRU,
    r"(?:dia\s*chi\s*)?(?:thuong\s*tru|noi\s*thuong\s*tru)(?:\s*tai)?\s*[:.]+[ \t]*\|?[ \t]*([^\n|;]+)"
);
mau!(THUA_DAT, r"thua\s*dat");
mau!(
    HO_GIA_DINH,
    r"(?<![a-z])ho\s*gia\s*dinh\s*[:.,]?[ \t]*\|?[ \t]*(?:gom\s*[:.]?\s*)?(?:ong|ba)\b"
);
mau!(HO_GIA_DINH_LOAI, r"(?:chung\s*cua|phan\s*chia|tai\s*san|cho)\s*\n?\z");
mau!(
    HO_ONG_BA,
    r"ho\s*ong\s*(?:\(\s*ba\s*\)|/\s*ba(?![a-z])|\s+ba\s*(?=:))\s*[:.]?\s*([^\n]+)"
);
mau!(
    SAU_TEN,
    r"\||\[|sinh\s*n[a][mn]\s*[:.]|sinh\s*ngay|nam\s*sinh(?!\s*n[a][mn])|(?<![a-z])sn\s*[:.\d]|(?<![a-z])so\s*(?:cm|cc|dinh|giay)|cmnd|cmtnd|cccd|thuong\s*tru|dia\s*chi"
);
mau!(NOI_TEN, r"\s*(?:\+|,|\bva\b)\s*");

/// Đoạn tìm thấy đầu tiên của nhóm 1.
fn nhom_1(m: &Mau, v: &Van) -> Kq<Option<String>> {
    Ok(m.tim(v)?.map(|x| x.chu(1).to_string()))
}

/// Năm sinh đọc sau tên.
pub(crate) fn sinh_nam(v: &Van) -> Kq<Option<String>> {
    nhom_1(&SINH_NAM, v)
}

/// Ngày sinh đọc sau tên (nguyên văn).
pub(crate) fn ngay_sinh(v: &Van) -> Kq<Option<String>> {
    nhom_1(&NGAY_SINH, v)
}

/// Số giấy tờ đầu tiên đọc sau tên, bỏ khoảng trắng.
pub(crate) fn so_giay_to(v: &Van) -> Kq<Option<String>> {
    Ok(nhom_1(&GIAY_TO, v)?.map(|s| bo_trang(&s)))
}

/// Mọi số giấy tờ của đoạn (chữ gốc).
pub(crate) fn cac_so_giay_to(content: &str) -> Kq<Vec<String>> {
    let v = Van::moi(fold(content));
    Ok(GIAY_TO.moi_cho(&v)?.iter().map(|m| bo_trang(m.chu(1))).collect())
}

/// `re.sub(r'\s', '', s)`
pub(crate) fn bo_trang(s: &str) -> String {
    s.chars().filter(|&c| !la_trang(c)).collect()
}

/// Các lần nhắc "Ông / Bà / Hộ … <tên>" (`OWNER_RE.finditer`): nhóm 1 danh xưng, nhóm 2 tên.
pub(crate) fn cac_ten<'v>(v: &'v Van<'v>) -> Kq<Vec<Khop<'v>>> {
    OWNER.moi_cho(v)
}

/// Các tên trong đoạn, gộp khoảng trắng.
pub(crate) fn ten_trong(content: &str) -> Kq<Vec<String>> {
    Ok(cac_ten(&Van::moi(content))?.iter().map(|m| gop_trang(m.chu(2))).collect())
}

// ---------------------------------------------------------------- phần Những thay đổi
mau!(AMEND_HEAD, r"nhung\s*thay\s*do[iu]\s*sau\s*khi\s*cap");
mau!(
    AMEND_FOOTER,
    r"nguoi\s*duoc\s*cap\s*giay\s*chung\s*nhan\s*khong\s*duoc\s*sua\s*chua[^\n]*"
);
mau!(AMEND_CHU_Y, r"nguoi\s*duoc\s*cap\s*giay\s*chung\s*nhan[^\n]{0,40}?can\s*chu\s*y");
mau!(QUOC_HIEU, r"cong\s*hoa\s*xa\s*hoi\s*chu\s*nghia");

/// Tiêu đề phần Những thay đổi.
pub(crate) fn dau_bien_dong(ft: &Van) -> Kq<Option<(usize, usize)>> {
    Ok(AMEND_HEAD.tim(ft)?.and_then(|m| m.khoang(0)))
}

/// Phần Những thay đổi trên chữ đã fold.
#[derive(Debug, Clone, Copy)]
pub struct Vung {
    pub dau: usize,
    pub het: usize,
}

/// `vung_bien_dong`
pub fn vung_bien_dong(ft: &Van) -> Kq<Option<Vung>> {
    let Some((dau, sau)) = dau_bien_dong(ft)? else {
        return Ok(None);
    };
    let mut het = ft.dai();
    if let Some(x) = AMEND_FOOTER.tim_tu(ft, sau)? {
        het = het.min(x.het(0));
    }
    for m in [&AMEND_CHU_Y, &QUOC_HIEU] {
        if let Some(x) = m.tim_tu(ft, sau)? {
            het = het.min(x.dau(0));
        }
    }
    Ok(Some(Vung { dau, het }))
}

/// `_trong_bd`
pub fn trong_bd(vung: Option<Vung>, pos: usize) -> bool {
    vung.is_some_and(|v| v.dau < pos && pos < v.het)
}

// ---------------------------------------------------------------- chủ trên trang
/// `_ho_gia_dinh_pos`: vị trí đầu tiên của nhãn "Hộ gia đình: Ông/Bà …" ở phần cấp
fn vi_tri_ho_gia_dinh(ft: &Van, vung: Option<Vung>) -> Kq<Option<usize>> {
    for m in HO_GIA_DINH.moi_cho(ft)? {
        let p = m.dau(0);
        if !trong_bd(vung, p) && !HO_GIA_DINH_LOAI.co(ft.cat(p.saturating_sub(25), p))? {
            return Ok(Some(p));
        }
    }
    Ok(None)
}

/// Địa chỉ thường trú tìm trong [tu, het) của chữ đã fold.
fn thuong_tru(d: &Doc, tu: usize, het: usize) -> Kq<Option<String>> {
    let m = THUONG_TRU.tim_trong(&d.f, tu, het.max(tu))?;
    Ok(m.map(|m| cat_chu(&gop_trang(d.t.cat(m.dau(1), m.het(1))), " .,").to_string()))
}

/// Phần thửa đất bắt đầu ở đâu sau `tu`.
fn dau_thua_dat(d: &Doc, tu: usize) -> Kq<usize> {
    Ok(THUA_DAT.tim_tu(&d.f, tu)?.map_or(d.f.dai(), |m| m.dau(0)))
}

/// `_owners_from`
pub fn chu_tren_trang(d: &Doc, vung: Option<Vung>) -> Kq<Vec<V>> {
    let ho_gd = vi_tri_ho_gia_dinh(&d.f, vung)?;
    let ten = cac_ten(&d.t)?;
    let mut ra = Vec::new();
    for (i, m) in ten.iter().enumerate() {
        let (dau, het) = (m.dau(0), m.het(0));
        let mut f = d.o(m.dau(2), m.het(2), Some(V::Chu(gop_trang(cat(m.chu(2))))))?;
        f.dat("tien_to", m.chu(1));
        let ke = ten.get(i + 1).map_or(d.f.dai(), |x| x.dau(0));
        let sau = Van::moi(d.f.cat(het, ke.min(het + 200)));
        let ns = ngay_sinh(&sau)?.and_then(|s| parse_date(&s));
        let sn = sinh_nam(&sau)?;
        f.dat("sinh_nam", sn.or_else(|| ns.map(|n| n.nam.to_string())).unwrap_or_default());
        f.dat("ngay_sinh", ns);
        f.dat("so_giay_to", so_giay_to(&sau)?.unwrap_or_default());
        f.dat("la_ho", m.chu(1).starts_with(['h', 'H']));
        let bd = trong_bd(vung, dau);
        f.dat("trong_bien_dong", bd);
        f.dat("ho_gia_dinh", !bd && ho_gd.is_some_and(|p| p <= dau));
        let mut dc = String::new();
        if !bd {
            let toi_bd = vung.filter(|v| v.dau > het).map_or(d.f.dai(), |v| v.dau);
            let toi = dau_thua_dat(d, het)?.min(toi_bd).min(het + 700);
            dc = thuong_tru(d, het, toi)?.unwrap_or_default();
        }
        f.dat("dia_chi", dc);
        ra.push(f);
    }
    Ok(ra)
}

/// Dòng "Hộ ông (bà): A + B" của mẫu 2003 → thêm vào `chu`; `dau` = chủ đầu tiên của trang này trong `chu`.
pub fn chu_ho_ong_ba(d: &Doc, vung: Option<Vung>, chu: &mut Vec<V>, dau: usize) -> Kq<()> {
    let cua_trang = dau..chu.len();
    for m in HO_ONG_BA.moi_cho(&d.f)? {
        let dong = Van::moi(m.chu(1));
        let sn = SINH_NAM.tim(&dong)?;
        let ns = NGAY_SINH.tim(&dong)?;
        let cac_het = [&SAU_TEN.tim(&dong)?, &sn, &ns, &GIAY_TO.tim(&dong)?].map(|x| x.as_ref().map(|x| x.dau(0)));
        let het = cac_het.into_iter().flatten().min().unwrap_or(dong.dai());
        let phan = Van::moi(dong.cat(0, het));
        let mut cac = Vec::new();
        let mut tu = 0;
        for x in NOI_TEN.moi_cho(&phan)? {
            cac.push(phan.cat(tu, x.dau(0)));
            tu = x.het(0);
        }
        cac.push(phan.tu(tu));
        cac.retain(|x| !cat(x).is_empty());
        let mot = cac.len() == 1;
        for part in cac {
            let Some(st) = d.f.vi_tri(part, m.dau(1)) else {
                continue;
            };
            let name = gop_trang(cat_chu(d.t.cat(st, st + py::dai(part)), " .:"));
            if py::cac_tu(&name).count() < 2 || !name.starts_with(char::is_uppercase) {
                continue;
            }
            let khoa = norm_name(&name);
            let mut trung = None;
            for i in cua_trang.clone() {
                let o = &chu[i];
                if norm_name(o.chu_khoa("value")?) == khoa
                    && !o.co_khoa("la_ho")
                    && fold(o.chu_khoa("tien_to")?) == "ba"
                    && !d.f.cat(m.dau(0), m.dau(1)).contains('(')
                {
                    trung = Some(i);
                    break;
                }
            }
            if let Some(i) = trung {
                chu[i].dat("tien_to", "Hộ ông (bà)");
                chu[i].dat("la_ho", true);
                continue;
            }
            let bd = trong_bd(vung, m.dau(0));
            let mut f = d.o(st, st + py::dai(part), Some(V::Chu(name)))?;
            let ngay = ns.as_ref().filter(|_| mot).and_then(|x| parse_date(x.chu(1)));
            let nam = match &sn {
                Some(x) if mot => x.chu(1).to_string(),
                _ => ngay.map_or(String::new(), |n| n.nam.to_string()),
            };
            f.dat("tien_to", "Hộ ông (bà)");
            f.dat("sinh_nam", nam);
            f.dat("ngay_sinh", ngay);
            f.dat("so_giay_to", "");
            f.dat("la_ho", true);
            f.dat("ho_gia_dinh", false);
            f.dat("trong_bien_dong", bd);
            let mut dc = String::new();
            if !bd {
                let toi = dau_thua_dat(d, m.het(0))?.min(m.het(0) + 700);
                dc = thuong_tru(d, m.het(0), toi)?.unwrap_or_default();
            }
            f.dat("dia_chi", dc);
            chu.push(f);
        }
    }
    Ok(())
}

// ---------------------------------------------------------------- chuyển quyền, đính chính
mau!(
    CHUYEN_QUYEN,
    r"tang\s*cho|(?:de\s*)?thua\s*ke(?:\s*quyen\s*su\s*dung\s*dat)?\s*cho|chuyen\s*nhuong\s*cho|nhan\s*chuyen\s*nhuong|thanh\s*tai\s*san\s*rieng\s*cua|phan\s*chia[^|\n]{0,60}?(?<![a-z])cho(?![a-z])"
);

/// `TRANSFER_KW_RE.finditer` trên chữ đã fold → [(đầu, hết)]
pub(crate) fn cau_chuyen_quyen(f: &Van) -> Kq<Vec<(usize, usize)>> {
    Ok(CHUYEN_QUYEN.moi_cho(f)?.iter().filter_map(|m| m.khoang(0)).collect())
}

/// `_ten_sau_chuyen_quyen_cuoi`
pub(crate) fn ten_sau_chuyen_quyen_cuoi(content: &str) -> Kq<Vec<String>> {
    match cau_chuyen_quyen(&Van::moi(fold(content)))?.last() {
        None => Ok(Vec::new()),
        Some(&(dau, _)) => ten_trong(Van::moi(content).tu(dau)),
    }
}

mau!(TEN_KW, r"ten\s*ho|ho\s*(?:va\s*)?ten|ten\s*dem|ten\s*goi|noi\s*dung\s*ten");
mau!(
    TEN_SEP,
    r"(?:dinh\s*chinh(?:\s*lai)?\s*(?:la|thanh)|(?<![a-z])thanh(?![a-z]))\s*[:.]?\s*"
);
mau!(
    TEN_SAU,
    r"(?:(?:[Hh][ộo]\s+)?(?:[ÔOôo]ng|[Bb][àa])\s*[:.]?\s*)?([A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+(?:[ \t]+(?:[A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+|[vV]ăn|[tT]hị)){1,5})"
);

/// Khóa so tên kể cả dấu: NFC, không phân biệt hoa thường, gộp khoảng trắng.
pub(crate) fn khoa_co_dau(s: &str) -> String {
    py::noi_tu(&py::casefold(&py::nfc(s)))
}

/// `_dinh_chinh_ten` → [{'cu', 'moi', 'src'}]
pub fn dinh_chinh_ten(d: &Doc, base: usize, cuoi: usize) -> Kq<Vec<V>> {
    let mut ra: Vec<V> = Vec::new();
    for kw in TEN_KW.moi_cho_trong(&d.f, base, cuoi)? {
        let het = cuoi.min(kw.het(0) + 260);
        let truoc = d.f.cat(base.max(kw.dau(0).saturating_sub(120)), het);
        if !gop_trang(truoc).contains("dinh chinh") {
            continue;
        }
        for sep in TEN_SEP.moi_cho_trong(&d.f, kw.het(0), het)? {
            let Some(sau) = TEN_SAU.dau_tu(&d.t, sep.het(0))? else {
                continue;
            };
            let moi = cat(&gop_trang(sau.chu(1))).to_string();
            let cu = ten_trong(d.t.cat(kw.dau(0), sep.dau(0)))?.pop().unwrap_or_default();
            let cu = cat(&cu);
            if khoa_co_dau(cu) == khoa_co_dau(&moi) {
                continue;
            }
            let khoa = norm_name(&moi);
            let mut da_co = false;
            for x in &ra {
                da_co |= norm_name(x.chu_khoa("moi")?) == khoa;
            }
            if !da_co {
                let src = d.pr.nguon(sau.dau(1), sau.het(1))?;
                ra.push(tu! { "cu" => cu, "moi" => moi, "src" => src });
            }
            break;
        }
    }
    Ok(ra)
}
