//! Đọc trường của GCN từ chữ các trang (scripts/ocr/extract.py: parse_gcn_pages).

use std::sync::Arc;

use crate::bang_gcn::{COT, Dong2003, Dong2009, bang_2003, bang_2009, dau_2003};
use crate::chu::{fold, norm_name};
use crate::chu_gcn::{
    Vung, bo_trang, cac_so_giay_to, cau_chuyen_quyen, chu_ho_ong_ba, chu_tren_trang, dau_bien_dong, dinh_chinh_ten,
    ten_sau_chuyen_quyen_cuoi, ten_trong, trong_bd, vung_bien_dong,
};
use crate::gia::{Tu, V, tu};
use crate::hinh_hoc::cong_bu;
use crate::loi::{Kq, khong_chac};
use crate::ma::{chuan_serial, digits_close, khoa_ky_hieu_cu};
use crate::mau::{Khop, Van, mau};
use crate::ngay::{Ngay, parse_date};
use crate::py::{self, cat, cat_chu, dai, gop_trang, re, so_nguyen};
use crate::so::parse_area;
use crate::trang::{Doc, Trang};

mau!(
    SERIAL_LABEL,
    r"(?:so\s*)?phat\s*han[hk]\s*[:.\-\s]*([a-z]{1,2}\s?[a-z0-9]{2,3}\s?\d{3,6})"
);
mau!(SERIAL, r"(?<![A-ZĐ0-9])([A-ZĐ]{1,2}\s?\d{6,8})(?![0-9]|\.\d)");
mau!(
    SO_VAO_SO,
    r"vao\s*so.{0,80}?(?<![a-z0-9])([a-z]{1,2}\s?\d{3,6}(?:/[a-z]+)?|\d{4,6})",
    "s"
);
mau!(
    SO_VAO_SO_DOT,
    r"vao\s*so[^\n]{0,60}?(?<![a-z0-9])([a-z]{1,2})[\s.]{0,6}(\d(?:[\s.]?\d){2,5})(?!\d)"
);
mau!(
    SO_VAO_SO_2003,
    r"vao\s*so\s*cap\s*giay.{0,80}?so[\s.]{0,12}(\d{4,6})[\s.]{0,12}/?\s*qsd",
    "s"
);
mau!(
    NGAY_CAP,
    r"ng[a-z]y[\s.:,]*(\d{1,2})[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\d{1,2})[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)[\s.]?\d{2})(?!\d)"
);
mau!(
    NGAY_CAP_PART,
    r"ng[a-z]y[\s.:,]*(\d{1,2}|\[khong doc duoc\])[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\d{1,2}|\[khong doc duoc\])[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)\d{2}|\[khong doc duoc\])"
);
mau!(
    NGAY_CAP_NAM,
    r"ng[a-z]y[\s.:,]*(\S{0,5}?)[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\S{0,5}?)[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)\d{2})"
);
mau!(THUA, r"th[ui]r?a\s*(?:d[a-z]{1,2}t?)?\s*s[a-z0-9]{1,2}\s*[:.]*\s*(\d{1,5}[a-z]?)");
mau!(TO, r"t[oed]\s*b[a-z]{1,2}n\s*d[a-z]{1,2}\s*(?:s[a-z0-9]{1,2})?\s*[:.]*\s*(\d{1,4})");
mau!(DT, r"dien\s*tich\s*[:.;,]*\s*(\d[\d.,]*)");
mau!(OLD_CTX, r"cap\s*doi|tach\s*ra|tach\s*thua|gcn\s*so|gcnqsd|chung\s*nhan\s*so");
mau!(TACH_TU, r"tach\s*(?:ra|thua)?\s*t[a-z]{1,2}\b");
mau!(MDSD, r"muc\s*dich\s*s[a-z]{1,3}\s*dung(?:\s*dat)?\s*[:.]*[ \t]*\n?[ \t]*([^\n]+)");
mau!(LOAI_DAT, r"(?<![a-z])loai\s*dat\s*[:.]*\s*([^\n]+)");
mau!(LOAI_DAT_PART, r"(.+?)\s*(\d+[.,]\d+)");
mau!(CAY_LAU_N, r"cay\s*lau\s*n");
mau!(O_TAI_DO, r"\bo\s*tai\s*do");
mau!(TAI_NONG_TH, r"tai\s*nong\s*th");
mau!(THUY_SAN, r"thuy\s*san");
mau!(HANG_NAM_KHAC, r"hang\s*nam\s*khac");
mau!(CHUYEN_LUA, r"chuyen\s*trong\s*lua");
mau!(LUA_CON_LAI, r"lua\s*con\s*lai");
mau!(THOI_HAN, r"thoi\s*han\s*s[a-z]{1,3}\s*dung\s*[:.]*\s*([^\n]+)");
mau!(NGUON_GOC, r"nguon\s*goc\s*su\s*dung\s*[:.]*\s*([^\n]+)");
mau!(DIA_CHI, r"dia\s*chi(?!nh)\s*(?!thuong\s*tru)(?:thua\s*dat)?\s*[:.]+\s*([^\n]+)");
mau!(MANH_TRICH_DO, r"manh\s*trich\s*do");
mau!(TONG_DT_2003, r"duoc\s*quyen\s*su\s*dung\s*\(?[\s.]*(\d[\d.,]*)");
mau!(TONG_DT, r"tong\s*dien\s*tich\s*[:.]*\s*(\d[\d.,]*)");
mau!(
    MDSD_CODE_AREA,
    r"\((odt|ont|cln|luc|luk|bhk|hnk|nts|rsx|lnq|skc|chn|nkh)\)\s*[:.]*\s*(\d+(?:[.,]\d+)?)\s*m"
);
mau!(
    DINH_CHINH,
    r"(?:so\s*giay\s*to|cccd|can\s*cuoc|cmnd)\s*cua\s*(?:ong|ba)\s+([^,\n]{3,40}?)\s*(?:,|co\s*sai).{0,80}?dinh\s*chinh.{0,60}?(\d{12}|\d{9})",
    "s"
);
mau!(AMEND_DATE, r"(?<!\d)(\d{1,2}\s?/\s?\d{1,2}\s?/\s?\d{4})(?!\d)");
mau!(LAND_CODE, r"\b(ONT|ODT|CLN|LUC|LUK|BHK|NTS|HNK|RSX|CHN|LUA|NKH|DGT|SKC|LNQ)\b");
mau!(TAI, r"^[ \t]*tai\s*[:.]\s*([^\n]+?)[ \t]*$", "m");
mau!(
    THON_ROI,
    r"^[ \t]*((?:thon|tdp|to dan pho|xom|khu|lang)\s+[^\n|:,]{1,40}?)[ \t]*$",
    "m"
);
mau!(CAP_TREN, r"^[ \t]*((?:huyen|thi xa|tx|thanh pho|tp|tinh)\b[^\n]*?)[ \t]*$", "m");
mau!(SO_DO_HEAD, r"so\s*do\s*thua\s*dat");
mau!(SO_DO_DT, r"(?<![\d.,])\d{1,4}[.,]\d(?![\d])");
mau!(SO_DO_SO, r"(?<![\d.,])\d{1,4}(?![\d.,])");
re!(CO_CHU_THUONG, r"[a-z]");
re!(CO_CHU_HOA, r"[A-Z]");

const MDSD_TO_CODE: [(&str, &str); 8] = [
    ("dat o tai nong thon", "ONT"),
    ("dat o tai do thi", "ODT"),
    ("dat trong cay lau nam", "CLN"),
    ("dat chuyen trong lua", "LUC"),
    ("dat trong lua con lai", "LUK"),
    ("dat nuoi trong thuy san", "NTS"),
    ("dat bang trong cay hang nam khac", "BHK"),
    ("dat trong cay hang nam khac", "HNK"),
];

/// Ký hiệu cũ (khóa) → (nghĩa, mã hiện hành).
fn ky_hieu_cu(khoa: &str) -> Option<(&'static str, &'static str)> {
    Some(match khoa {
        "t" => ("đất ở (thổ cư)", "ONT"),
        "vuon" => ("đất vườn (cây lâu năm)", "CLN"),
        "lnk" => ("cây lâu năm khác", "CLN"),
        "lua" => ("đất lúa", "LUC"),
        "ao" => ("ao (nuôi trồng thủy sản)", "NTS"),
        "mau" => ("đất màu (cây hàng năm)", "HNK"),
        "rts" => ("rừng trồng sản xuất", "RSX"),
        "drm" => ("đất trồng lúa còn lại (ĐRM)", "LUK"),
        _ => return None,
    })
}

fn ma_theo_ten(thap: &str) -> &'static str {
    MDSD_TO_CODE.iter().find(|(k, _)| thap.contains(k)).map_or("", |x| x.1)
}

/// `_land_code`
/// `bool(NGAY_CAP_F.search(ft))` trên chữ đã fold (banin buoc-4: lượt đọc lại viết tay bằng dải cắt cho đủ dòng ngày — `extract.full_crop_band`)
pub fn co_ngay_cap(ft: &str) -> Kq<bool> {
    NGAY_CAP.co(ft)
}

/// `bool(SO_VAO_SO_F.search(ft))` trên chữ đã fold (như [`co_ngay_cap`])
pub fn co_so_vao_so(ft: &str) -> Kq<bool> {
    SO_VAO_SO.co(ft)
}

fn land_code(ten: &str) -> Kq<&'static str> {
    let thap = fold(ten);
    let ma = ma_theo_ten(&thap);
    if !ma.is_empty() {
        return Ok(ma);
    }
    for (m, ma) in [
        (&CAY_LAU_N, "CLN"),
        (&O_TAI_DO, "ODT"),
        (&TAI_NONG_TH, "ONT"),
        (&THUY_SAN, "NTS"),
        (&HANG_NAM_KHAC, "HNK"),
        (&CHUYEN_LUA, "LUC"),
        (&LUA_CON_LAI, "LUK"),
    ] {
        if m.co(&thap)? {
            return Ok(ma);
        }
    }
    Ok("")
}

/// `_is_old_ctx`
fn so_gcn_cu(ft: &Van, pos: usize) -> Kq<bool> {
    OLD_CTX.co(ft.cat(pos.saturating_sub(80), pos))
}

/// `date(năm, tháng, ngày)` của mẫu ngày cấp
fn ngay_cap(m: &Khop) -> Kq<Option<Ngay>> {
    let nam: String = m.chu(3).chars().filter(|&c| !py::la_trang(c) && c != '.').collect();
    match (so_nguyen(&nam), so_nguyen(m.chu(2)), so_nguyen(m.chu(1))) {
        (Some(y), Some(t), Some(n)) => Ok(Ngay::moi(y, t, n)),
        _ => khong_chac("số của ngày cấp"),
    }
}

/// n ký tự cuối.
fn duoi(s: &str, n: usize) -> &str {
    let bo = dai(s).saturating_sub(n);
    s.char_indices().nth(bo).map_or("", |(i, _)| s.get(i..).unwrap_or(""))
}

/// n ký tự đầu.
fn dau_chu(s: &str, n: usize) -> &str {
    s.char_indices().nth(n).map_or(s, |(i, _)| s.get(..i).unwrap_or(s))
}

/// `t[max(0, p - 60):p].replace('\n', ' ').strip()[-60:]`
fn ngu_canh(t: &Van, p: usize) -> String {
    let s = t.cat(p.saturating_sub(60), p).replace('\n', " ");
    duoi(cat(&s), 60).to_string()
}

#[derive(Default)]
struct Gcn {
    so_phat_hanh: Vec<V>,
    so_vao_so: Vec<V>,
    ngay_cap: Vec<V>,
    chu: Vec<V>,
    thua: Vec<V>,
    dia_chi_thua: Vec<V>,
    muc_dich: Vec<V>,
    thoi_han: Vec<V>,
    nguon_goc: Vec<V>,
    bien_dong: Vec<V>,
    trang: Vec<V>,
    issues: Vec<String>,
    dinh_chinh: Vec<V>,
    dinh_chinh_ten: Vec<V>,
}

/// `parse_gcn_pages`
pub fn parse_gcn_pages(pages: &[Trang], ma_ho_so: &str) -> Kq<V> {
    let mut g = Gcn::default();
    for pr in pages {
        g.trang.push(tu! {
            "page" => pr.page, "status" => pr.status.as_str(), "engine" => pr.engine.as_str(), "mean_conf" => pr.mean_conf.clone(),
            "error" => pr.error.as_str(), "image" => pr.image.as_str(),
        });
        if pr.status != "ok" {
            g.issues
                .push(cat(&format!("Trang {}: {} {}", pr.page, pr.status, pr.error)).to_string());
            continue;
        }
        g.doc_trang(pr, ma_ho_so)?;
    }
    g.ket()
}

impl Gcn {
    fn doc_trang(&mut self, pr: &Trang, ma: &str) -> Kq<()> {
        let d = &Doc::moi(pr)?;
        let dau_bd = dau_bien_dong(&d.f)?;
        let vung = vung_bien_dong(&d.f)?;
        self.doc_so_phat_hanh(d, ma)?;
        self.doc_so_vao_so(d)?;
        for m in DINH_CHINH.moi_cho(&d.f)? {
            self.them_dinh_chinh(d, &m)?;
        }
        self.doc_ngay_cap(d, vung)?;
        let dau = self.chu.len();
        self.chu.extend(chu_tren_trang(d, vung)?);
        let so_chu = self.chu.len();
        chu_ho_ong_ba(d, vung, &mut self.chu, dau)?;
        let alt = match &pr.alt {
            Some(a) if !a.text.is_empty() => Some(Doc::moi(a)?),
            _ => None,
        };
        if let Some(a) = &alt {
            let co_bd = self
                .chu
                .get(dau..so_chu)
                .is_some_and(|ds| ds.iter().any(|o| o.co_khoa("trong_bien_dong")));
            self.chu_tu_ban_phu(a, co_bd, pr.page)?;
        }
        let to = d.moi_o(&TO, None, &[])?;
        let khong_to = to.is_empty();
        let bo = self.doc_thua(d, alt.as_ref(), to)?;
        if let Some(a) = &alt {
            self.bu_tu_ban_phu(a, ma)?;
        }
        let mut dc = d.moi_o(&DIA_CHI, None, &[])?;
        if dc.is_empty() {
            dc.extend(dia_chi_2003(d)?);
        }
        self.dia_chi_thua.extend(dc);
        self.doc_muc_dich(d, &bo)?;
        self.thoi_han.extend(d.moi_o(&THOI_HAN, None, &bo)?);
        self.nguon_goc.extend(d.moi_o(&NGUON_GOC, None, &bo)?);
        if let (Some((_, base)), Some(v)) = (dau_bd, vung) {
            self.doc_bien_dong(d, base, v.het)?;
        }
        if MANH_TRICH_DO.co(d.f.str())? && khong_to {
            self.issues.push(format!(
                "Trang {}: GCN ghi \"Mảnh trích đo\" thay cho tờ bản đồ — không phải số tờ, để trống T (U vẫn là số thửa)",
                pr.page
            ));
        }
        self.doc_lai_viet_tay(d)?;
        self.doi_chieu_so_do(d)
    }

    // ------------------------------------------------------------ số phát hành, số vào sổ
    fn doc_so_phat_hanh(&mut self, d: &Doc, ma: &str) -> Kq<()> {
        for (co_nhan, m) in SERIAL_LABEL
            .moi_cho(&d.f)?
            .iter()
            .map(|m| (true, m))
            .chain(SERIAL.moi_cho(&d.t)?.iter().map(|m| (false, m)))
        {
            let (a, b) = (m.dau(1), m.het(1));
            if !co_nhan && self.trung_cho(d, a, b)? {
                continue;
            }
            let val = chuan_serial(d.t.cat(a, b));
            let mut f = d.o(a, b, Some(V::from(val.as_str())))?;
            f.dat("co_nhan", co_nhan);
            f.dat("khop_ma_ho_so", khop_ma(ma, &val));
            f.dat("gan_giong_ma", digits_close(ma, &val));
            f.dat("cu", so_gcn_cu(&d.f, a)?);
            self.so_phat_hanh.push(f);
        }
        Ok(())
    }

    /// Đã có số phát hành ở cùng chỗ trên ảnh (trang có tọa độ từ).
    fn trung_cho(&self, d: &Doc, a: usize, b: usize) -> Kq<bool> {
        let x0 = |src: &V| match src.lay("bbox").map(V::ds) {
            Some(Ok([V::So(x), ..])) => *x,
            _ => 0,
        };
        let moi = x0(&d.pr.nguon(a, b)?);
        Ok(self
            .so_phat_hanh
            .iter()
            .filter_map(|x| x.lay("src"))
            .any(|s| s.co_khoa("bbox") && (x0(s) - moi).abs() < 5))
    }

    fn doc_so_vao_so(&mut self, d: &Doc) -> Kq<()> {
        let mut da_thay = Vec::new();
        for m in SO_VAO_SO_2003.moi_cho(&d.f)? {
            let so = m.chu(1);
            let mut f = d.o(m.dau(1), m.het(1), Some(V::Chu(format!("{so} QSDĐ"))))?;
            f.dat("cu", false);
            f.dat("mau_2003", true);
            self.so_vao_so.push(f);
            self.issues.push(format!(
                "Số vào sổ mẫu 2003 viết tay đọc được \"{so}\" (ghi E = \"{so} QSDĐ\"): đối chiếu ảnh"
            ));
        }
        for m in SO_VAO_SO_DOT.moi_cho(&d.f)? {
            if matches!(m.chu(1), "so" | "s") {
                continue;
            }
            let mut f = d.o(m.dau(1), m.het(2), Some(V::Chu(so_cham(&d.t, &m))))?;
            f.dat("cu", so_gcn_cu(&d.f, m.dau(0))?);
            self.so_vao_so.push(f);
            da_thay.push(m.dau(0));
        }
        for m in SO_VAO_SO.moi_cho(&d.f)? {
            if da_thay.iter().any(|&s| m.dau(0).abs_diff(s) < 5) {
                continue;
            }
            let val = gop_trang(&d.t.cat(m.dau(1), m.het(1)).to_uppercase());
            let mut f = d.o(m.dau(1), m.het(1), Some(V::Chu(val)))?;
            f.dat("cu", so_gcn_cu(&d.f, m.dau(0))?);
            self.so_vao_so.push(f);
        }
        Ok(())
    }

    fn them_dinh_chinh(&mut self, d: &Doc, m: &Khop) -> Kq<()> {
        let src = d.pr.nguon(m.dau(2), m.het(2))?;
        self.dinh_chinh.push(tu! {
            "ten" => gop_trang(cat(d.t.cat(m.dau(1), m.het(1)))), "so" => m.chu(2), "src" => src,
        });
        Ok(())
    }

    // ------------------------------------------------------------ ngày cấp
    fn doc_ngay_cap(&mut self, d: &Doc, vung: Option<Vung>) -> Kq<()> {
        let page = d.pr.page;
        for m in NGAY_CAP.moi_cho(&d.f)? {
            let mut f = d.o(m.dau(0), m.het(0), ngay_cap(&m)?.map(V::Ngay))?;
            f.dat("ngu_canh", ngu_canh(&d.t, m.dau(0)));
            f.dat("trong_bien_dong", trong_bd(vung, m.dau(0)));
            self.ngay_cap.push(f);
        }
        if !self.ngay_cap.is_empty() {
            return Ok(());
        }
        let phan = NGAY_CAP_PART.moi_cho(&d.f)?;
        if let Some(m) = phan.iter().find(|m| m.chu(0).contains('[') && !trong_bd(vung, m.dau(0))) {
            let cac: Vec<(&str, &str)> = ["ngày", "tháng", "năm"].into_iter().zip([m.chu(1), m.chu(2), m.chu(3)]).collect();
            let doc: Vec<String> = cac.iter().filter(|x| !x.1.contains('[')).map(|(n, g)| format!("{n} {g}")).collect();
            let thieu: Vec<&str> = cac.iter().filter(|x| x.1.contains('[')).map(|x| x.0).collect();
            self.issues.push(format!(
                "Ngày cấp trang {page}: đọc được {}; {} viết tay không đọc được — xem ảnh để điền D",
                doc.join(", "),
                thieu.join(", ")
            ));
            return Ok(());
        }
        for m in NGAY_CAP_NAM.moi_cho(&d.f)? {
            if trong_bd(vung, m.dau(0)) {
                continue;
            }
            let raw = d.t.cat(m.dau(0), m.het(0)).replace('\n', " ");
            self.issues.push(format!(
                "Ngày cấp: chỉ đọc được năm {} ở trang {page} (\"{}\"), ngày/tháng có thể viết tay — xem ảnh để điền D",
                m.chu(3),
                dau_chu(cat(&raw), 40)
            ));
            break;
        }
        Ok(())
    }

    // ------------------------------------------------------------ bản đọc phụ (vie+eng)
    fn chu_tu_ban_phu(&mut self, a: &Doc, co_bd: bool, page: i64) -> Kq<()> {
        let vung = vung_bien_dong(&a.f)?;
        if vung.is_some() && !co_bd {
            let mut them = chu_tren_trang(a, vung)?;
            them.retain(|o| o.co_khoa("trong_bien_dong"));
            for o in &mut them {
                o.dat("nguon_doc", "vie+eng");
            }
            if !them.is_empty() {
                self.issues.push(format!(
                    "Trang {page}: người trong phần biến động lấy từ lượt đọc phụ (vie+eng), tên có thể thiếu dấu"
                ));
            }
            self.chu.extend(them);
        }
        for m in DINH_CHINH.moi_cho(&a.f)? {
            if !self.dinh_chinh.iter().any(|x| x.lay("so").and_then(V::chu) == Some(m.chu(2))) {
                self.them_dinh_chinh(a, &m)?;
            }
        }
        Ok(())
    }

    fn bu_tu_ban_phu(&mut self, a: &Doc, ma: &str) -> Kq<()> {
        let mut co = Vec::new();
        for f in &self.so_phat_hanh {
            co.push(f.chu_khoa("value")?.replace(' ', ""));
        }
        for m in SERIAL_LABEL.moi_cho(&a.f)? {
            let val = gop_trang(&a.t.cat(m.dau(1), m.het(1)).to_uppercase());
            let gon = val.replace(' ', "");
            if co.contains(&gon) {
                continue;
            }
            let mut f = a.o(m.dau(1), m.het(1), Some(V::from(val.as_str())))?;
            f.dat("co_nhan", true);
            f.dat("khop_ma_ho_so", khop_ma(ma, &val));
            f.dat("gan_giong_ma", digits_close(ma, &val));
            f.dat("nguon_doc", "vie+eng");
            self.so_phat_hanh.push(f);
            co.push(gon);
        }
        if self.ngay_cap.is_empty() {
            for m in NGAY_CAP.moi_cho(&a.f)? {
                let Some(n) = ngay_cap(&m)? else { continue };
                let mut f = a.o(m.dau(0), m.het(0), Some(V::Ngay(n)))?;
                f.dat("ngu_canh", ngu_canh(&a.t, m.dau(0)));
                f.dat("trong_bien_dong", false);
                f.dat("nguon_doc", "vie+eng");
                self.ngay_cap.push(f);
            }
        }
        Ok(())
    }

    // ------------------------------------------------------------ thửa
    /// Các bộ thửa của trang → khoảng tiêu đề bảng (nhãn trong đó không phải giá trị).
    fn doc_thua(&mut self, d: &Doc, alt: Option<&Doc>, to: Vec<V>) -> Kq<Vec<(usize, usize)>> {
        let thua = d.moi_o(&THUA, None, &[])?;
        let dt = d.moi_o(&DT, Some(parse_area), &[])?;
        let mut bo_qua = Vec::new();
        for (i, m) in THUA.moi_cho(&d.f)?.iter().enumerate() {
            if TACH_TU.co(d.f.cat(m.dau(0).saturating_sub(45), m.dau(0)))? {
                bo_qua.push(i);
                self.issues.push(format!(
                    "GCN ghi thửa gốc \"tách (ra) từ thửa số {}\" ở trang {}: không tính là thửa cấp",
                    m.chu(1),
                    d.pr.page
                ));
            }
        }
        let (bang09, dau09) = bang_2009(d)?;
        let dau03 = dau_2003(d)?;
        if bang09.is_empty() {
            let phu = match alt {
                Some(a) => [
                    a.moi_o(&THUA, None, &[])?,
                    a.moi_o(&TO, None, &[])?,
                    a.moi_o(&DT, Some(parse_area), &[])?,
                ],
                None => Default::default(),
            };
            let n = [thua.len(), to.len(), dt.len(), phu[0].len(), phu[1].len(), phu[2].len()]
                .into_iter()
                .max()
                .unwrap_or(0);
            let chon = |chinh: &[V], phu: &[V], i: usize| {
                let co = |x: &&V| x.lay("value").is_some_and(|v| !v.trong());
                if let Some(x) = chinh.get(i).filter(co) {
                    return x.clone();
                }
                match phu.get(i).filter(co) {
                    Some(x) => {
                        let mut f = x.clone();
                        f.dat("nguon_doc", "vie+eng");
                        f
                    }
                    None => d.pr.o_trong(),
                }
            };
            for i in (0..n).filter(|i| !bo_qua.contains(i)) {
                self.thua.push(tu! {
                    "so_thua" => chon(&thua, &phu[0], i),
                    "so_to" => chon(&to, &phu[1], i),
                    "dien_tich" => chon(&dt, &phu[2], i),
                    "page" => d.pr.page,
                });
            }
        } else {
            self.thua_2009(d, &bang09)?;
        }
        if let Some(dau) = dau03 {
            let bang = bang_2003(d, dau)?;
            if !bang.is_empty() {
                self.thua_2003(d, bang)?;
            }
        }
        Ok(dau09.into_iter().chain(dau03).collect())
    }

    fn thua_2009(&mut self, d: &Doc, bang: &[Dong2009]) -> Kq<()> {
        let mut tong_dong = Vec::new();
        for row in bang {
            let cot = |k: &str| COT.iter().position(|x| *x == k).and_then(|i| row.get(i).copied().flatten());
            let o = |k: &str| match cot(k) {
                Some((a, b)) => d.o(a, b, None),
                None => Ok(d.pr.o_trong()),
            };
            let dt = match cot("dt") {
                Some((a, b)) => {
                    let gt = parse_area(d.t.cat(a, b));
                    tong_dong.push(gt.unwrap_or(0.0));
                    d.o(a, b, gt.map(V::Thuc))?
                }
                None => return khong_chac("bảng không có cột diện tích"),
            };
            let mut md = o("md")?;
            let ma = land_code(md.chu_khoa("raw")?)?;
            md.dat("ma", ma);
            self.thua.push(tu! {
                "so_thua" => o("thua")?, "so_to" => o("to")?, "dien_tich" => dt, "page" => d.pr.page, "bang_2009" => true,
                "muc_dich" => md, "thoi_han" => o("th")?, "nguon_goc" => o("ng")?,
            });
        }
        if let Some(m) = TONG_DT.tim(&d.f)?
            && let Some(tong) = parse_area(d.t.cat(m.dau(1), m.het(1)))
        {
            let bang = tong_tron(&tong_dong);
            if (tong - bang).abs() > 0.11 {
                self.issues.push(format!(
                    "Bảng thửa trang {}: \"Tổng diện tích {} m²\" KHÁC tổng các dòng {} m² — OCR có thể đọc sai số hoặc sót dòng, xem ảnh",
                    d.pr.page,
                    m.chu(1),
                    py::dang_g(bang)
                ));
            }
        }
        Ok(())
    }

    fn thua_2003(&mut self, d: &Doc, bang: Vec<Dong2003>) -> Kq<()> {
        let mut co: Vec<(String, String, usize)> = Vec::new(); // (tờ, thửa, vị trí trong self.thua)
        let mut o_to_ds: Vec<String> = Vec::new();
        let mut truoc: Option<Dong2003> = None;
        for mut x in bang {
            if !x.ghi.is_empty() {
                self.issues.push(format!(
                    "Mẫu 2003: tờ {} / thửa {} lấy theo chữ \"{}\" trong bảng (viết tay / lẫn tên thôn) — đối chiếu ảnh",
                    x.so_to, x.so_thua, x.ghi
                ));
            } else if x.so_to.is_empty()
                && x.so_thua.is_empty()
                && let Some(t) = truoc.as_ref().filter(|t| !t.so_to.is_empty())
            {
                x.so_to.clone_from(&t.so_to);
                x.so_thua.clone_from(&t.so_thua);
                (x.o_to, x.o_thua) = (t.o_to, t.o_thua);
            }
            let area = parse_area(&x.dt);
            let vt = match co.iter().find(|c| c.0 == x.so_to && c.1 == x.so_thua) {
                Some(c) => {
                    if let Some(a) = area
                        && let Some(cur) = self.thua.get_mut(c.2).and_then(|t| t.sua("dien_tich"))
                    {
                        let cu = match cur.o("value")? {
                            V::Thuc(v) => *v,
                            _ => 0.0,
                        };
                        let raw = format!("{}+{}", cur.chu_khoa("raw")?, x.dt);
                        cur.dat("value", py::lam_tron(cu + a, 2));
                        cur.dat("raw", raw);
                    }
                    c.2
                }
                None => {
                    let dt = area.map_or_else(|| V::from(""), V::Thuc);
                    self.thua.push(tu! {
                        "so_thua" => d.o(x.o_thua.0, x.o_thua.1, Some(V::from(x.so_thua.as_str())))?,
                        "so_to" => d.o(x.o_to.0, x.o_to.1, Some(V::from(x.so_to.as_str())))?,
                        "dien_tich" => d.o(x.o_dt.0, x.o_dt.1, Some(dt))?,
                        "page" => d.pr.page,
                        "mau_2003" => true,
                        "muc_dich_ds" => Vec::<V>::new(),
                    });
                    co.push((x.so_to.clone(), x.so_thua.clone(), self.thua.len() - 1));
                    self.thua.len() - 1
                }
            };
            let mut f = d.o(x.o_md.0, x.o_md.1, Some(V::from(x.md.as_str())))?;
            let moi = ky_hieu_cu(&khoa_ky_hieu_cu(&x.md)).map(|k| k.1);
            f.dat("raw", x.md.as_str());
            f.dat(
                "ma",
                match moi {
                    Some(m) => m,
                    None => land_code(&x.md)?,
                },
            );
            f.dat("dien_tich", area);
            f.dat("ky_hieu_cu", true);
            f.dat("quy_doi", moi.is_some());
            let f = V::Chung(Arc::new(f));
            self.muc_dich.push(f.clone());
            if let Some(V::Ds(ds)) = self.thua.get_mut(vt).and_then(|t| t.sua("muc_dich_ds")) {
                ds.push(f); // loại đất theo thửa: cùng đối tượng với mục trong muc_dich
            }
            if area.is_none() {
                self.issues.push(format!(
                    "Mẫu 2003: diện tích \"{}\" của loại \"{}\" không đọc được số — xem ảnh để điền AA/AF",
                    x.dt, x.md
                ));
            }
            if x.so_to.is_empty()
                && x.so_thua.is_empty()
                && let Some(o) = &x.chu_o_to
            {
                o_to_ds.push(cat_chu(o, " -–—").to_string());
            }
            truoc = Some(x);
        }
        if !o_to_ds.is_empty() {
            let mut ghi: Vec<String> = Vec::new();
            for x in o_to_ds.iter().filter(|x| !x.is_empty()) {
                let x = format!("\"{x}\"");
                if !ghi.contains(&x) {
                    ghi.push(x);
                }
            }
            let ghi = if ghi.is_empty() {
                String::new()
            } else {
                format!(" (cột tờ ghi {})", ghi.join(", "))
            };
            self.issues
                .push(format!("Mẫu 2003: bảng không ghi số tờ/thửa{ghi} — điền T/U theo hồ sơ, bản đồ"));
        }
        let mut kh: Vec<String> = Vec::new();
        for m in self.muc_dich.iter().filter(|m| m.co_khoa("ky_hieu_cu")) {
            let raw = m.chu_khoa("raw")?;
            if !kh.iter().any(|x| x == raw) {
                kh.push(raw.to_string());
            }
        }
        let giai: Vec<String> = kh
            .iter()
            .filter_map(|k| ky_hieu_cu(&khoa_ky_hieu_cu(k)).map(|(nghia, ma)| format!("\"{k}\" = {nghia} → {ma}")))
            .collect();
        let giai = if giai.is_empty() {
            String::new()
        } else {
            format!(" — {}", giai.join("; "))
        };
        self.issues.push(format!(
            "GCN mẫu 2003: mục đích ghi ký hiệu cũ ({}){giai}; Z/AE đã quy đổi sang mã hiện hành, người kiểm xem lại",
            kh.join(", ")
        ));
        if let Some(m) = TONG_DT_2003.tim(&d.f)?
            && let Some(tong) = parse_area(m.chu(1))
        {
            let mut dt = Vec::new();
            for c in &co {
                let v = self.thua.get(c.2).map_or(Ok(&V::Rong), |t| t.gia_tri("dien_tich"))?;
                dt.push(if let V::Thuc(x) = v { *x } else { 0.0 });
            }
            let bang = tong_tron(&dt);
            if (tong - bang).abs() > 0.11 {
                self.issues.push(format!(
                    "Mẫu 2003: tổng \"được quyền sử dụng {} m²\" KHÁC tổng bảng {} m² — OCR có thể đọc sai số, xem ảnh trước khi dùng AA/AF",
                    m.chu(1),
                    py::dang_g(bang)
                ));
            }
        }
        Ok(())
    }

    // ------------------------------------------------------------ mục đích
    fn doc_muc_dich(&mut self, d: &Doc, bo: &[(usize, usize)]) -> Kq<()> {
        for mut f in d.moi_o(&MDSD, None, bo)? {
            let raw = f.chu_khoa("raw")?.to_string();
            let thap = fold(&raw);
            let dau = cat_chu(&thap, " |");
            if dau.starts_with("va ") || dau.starts_with("thoi han") || thap.contains("phan ghi them") {
                continue;
            }
            let mut ma = ma_theo_ten(&thap).to_string();
            if ma.is_empty() {
                let hoa = Van::moi(raw.to_uppercase());
                ma = LAND_CODE.tim(&hoa)?.map_or(String::new(), |m| m.chu(1).to_string());
            }
            f.dat("ma", ma);
            self.muc_dich.push(f);
        }
        for m in MDSD_CODE_AREA.moi_cho(&d.f)? {
            let dau_dong = d.t.vi_tri_cuoi("\n", m.dau(0)).map_or(0, |i| i + 1);
            let ma = m.chu(1).to_uppercase();
            let dt = V::from(parse_area(m.chu(2)));
            let mut trung = false;
            for x in &self.muc_dich {
                trung |= x.lay("ma").and_then(V::chu) == Some(&ma) && x.lay("dien_tich").unwrap_or(&V::Rong).bang(&dt)?;
            }
            if trung {
                continue;
            }
            let mut f = d.o(dau_dong, m.het(2), Some(V::from(ma.as_str())))?;
            f.dat("raw", cat(d.t.cat(dau_dong, m.het(2))));
            f.dat("ma", ma);
            f.dat("dien_tich", dt);
            self.muc_dich.push(f);
        }
        for m in LOAI_DAT.moi_cho(&d.f)? {
            for part in d.t.cat(m.dau(1), m.het(1)).split(';') {
                let v = Van::moi(part);
                let pm = LOAI_DAT_PART.tim(&v)?;
                let (ten, dt) = match &pm {
                    Some(x) => (cat_chu(x.chu(1), " ,.:"), parse_area(x.chu(2))),
                    None => (cat_chu(part, " ,.:"), None),
                };
                let ma = land_code(ten)?;
                if ma.is_empty() && pm.is_none() {
                    continue;
                }
                let mut f = d.o(m.dau(1), m.het(1), Some(V::from(ten)))?;
                f.dat("raw", cat(part));
                f.dat("ma", ma);
                f.dat("dien_tich", dt);
                self.muc_dich.push(f);
            }
        }
        Ok(())
    }

    // ------------------------------------------------------------ biến động
    fn doc_bien_dong(&mut self, d: &Doc, base: usize, het: usize) -> Kq<()> {
        let body = Van::moi(d.t.cat(base, het));
        let moc = AMEND_DATE.moi_cho(&body)?;
        if let Some(dau) = moc.first() {
            let truoc_ngay = !cau_chuyen_quyen(&Van::moi(fold(body.cat(0, dau.dau(0)))))?.is_empty();
            for (i, m) in moc.iter().enumerate() {
                let content = if truoc_ngay {
                    let tu = i.checked_sub(1).and_then(|k| moc.get(k)).map_or(0, |x| x.het(0));
                    body.cat(tu, m.dau(0))
                } else {
                    body.cat(m.het(0), moc.get(i + 1).map_or(body.dai(), |x| x.dau(0)))
                };
                let ngay = parse_date(&m.chu(1).replace(' ', "")).map(V::Ngay);
                self.them_bien_dong(d, (base + m.dau(1), base + m.het(1)), content, ngay, false)?;
            }
        } else {
            let marks = cau_chuyen_quyen(&Van::moi(fold(body.str())))?;
            for (i, &(dau, cuoi)) in marks.iter().enumerate() {
                let toi = marks.get(i + 1).map_or(body.dai().min(dau + 600), |x| x.0);
                self.them_bien_dong(d, (base + dau, base + cuoi), body.cat(dau, toi), None, true)?;
            }
        }
        self.dinh_chinh_ten.extend(dinh_chinh_ten(d, base, het)?);
        Ok(())
    }

    fn them_bien_dong(&mut self, d: &Doc, (a, b): (usize, usize), content: &str, ngay: Option<V>, khong_ngay: bool) -> Kq<()> {
        let content = cat(content).replace('\n', " ");
        if dai(&content) < 15 {
            return Ok(());
        }
        let mut ev = d.o(a, b, ngay)?;
        if khong_ngay {
            ev.dat("value", V::Rong);
        }
        ev.dat("noi_dung", dau_chu(&content, 600));
        ev.dat("ten", ten_trong(&content)?);
        ev.dat("so_giay_to", cac_so_giay_to(&content)?);
        ev.dat("ten_cuoi", ten_sau_chuyen_quyen_cuoi(&content)?);
        self.bien_dong.push(ev);
        Ok(())
    }

    // ------------------------------------------------------------ lượt đọc lại dòng viết tay, sơ đồ
    /// `_apply_focus`
    fn doc_lai_viet_tay(&mut self, d: &Doc) -> Kq<()> {
        let pr = d.pr;
        if cat(&pr.text_focus).is_empty() {
            return Ok(());
        }
        let (tf, ff) = (Van::moi(pr.text_focus.as_str()), Van::moi(fold(&pr.text_focus)));
        if tf.dai() != ff.dai() {
            return khong_chac("chữ đổi độ dài khi bỏ dấu");
        }
        let page = pr.page;
        let cua_trang = |c: &V| matches!(c.lay("src").and_then(|s| s.lay("page")), Some(V::So(n)) if *n == page);
        let m = NGAY_CAP.tim(&ff)?;
        let d2 = match &m {
            Some(m) => ngay_cap(m)?,
            None => None,
        };
        if let (Some(d2), Some(m)) = (d2, &m) {
            match self.ngay_cap.iter_mut().find(|c| cua_trang(c) && !c.co_khoa("trong_bien_dong")) {
                Some(c) if c.o("value")?.ngay() == Some(d2) => c.dat("doc_lai_khop", true),
                Some(c) => {
                    let cu = c.o("value")?.clone();
                    let (cu_chu, d2_chu) = (cu.str()?, d2.iso());
                    self.issues.push(format!(
                        "Ngày cấp trang {page}: hai lượt đọc khác nhau (cả trang {cu_chu}, đọc lại dòng viết tay {d2_chu}) — lấy {d2_chu}, đối chiếu ảnh"
                    ));
                    thay_bang_doc_lai(c, cu, V::Ngay(d2));
                }
                None => {
                    let mut f = d.o(0, 0, Some(V::Ngay(d2)))?;
                    f.dat("raw", cat(tf.cat(m.dau(0), m.het(0))));
                    f.dat("status", "mo");
                    f.dat("ngu_canh", "đọc lại dòng viết tay");
                    f.dat("trong_bien_dong", false);
                    ha_tin_cay(&mut f);
                    self.ngay_cap.push(f);
                    self.issues.push(format!(
                        "Ngày cấp trang {page} chỉ đọc được ở lượt đọc lại dòng viết tay ({}): đối chiếu ảnh",
                        d2.iso()
                    ));
                }
            }
        }
        let mut v2 = None;
        if let Some(m) = SO_VAO_SO_2003.tim(&ff)? {
            v2 = Some((format!("{} QSDĐ", m.chu(1)), m));
        } else if let Some(m) = SO_VAO_SO_DOT.tim(&ff)?.filter(|m| !matches!(m.chu(1), "so" | "s")) {
            v2 = Some((so_cham(&tf, &m), m));
        } else if let Some(m) = SO_VAO_SO.tim(&ff)?.filter(|m| CO_CHU_THUONG.is_match(m.chu(1))) {
            v2 = Some((gop_trang(&tf.cat(m.dau(1), m.het(1)).to_uppercase()), m));
        }
        let Some((v2, m)) = v2 else {
            return Ok(());
        };
        let khop = |c: &V| Ok::<_, crate::Loi>(cua_trang(c) && !c.co_khoa("cu") && CO_CHU_HOA.is_match(c.chu_khoa("value")?));
        let mut vt = None;
        for (i, c) in self.so_vao_so.iter().enumerate() {
            if khop(c)? {
                vt = Some(i);
                break;
            }
        }
        let Some(c) = vt.and_then(|i| self.so_vao_so.get_mut(i)) else {
            let mut f = d.o(0, 0, Some(V::from(v2.as_str())))?;
            f.dat("raw", cat(tf.cat(m.dau(0), m.het(0))));
            f.dat("status", "mo");
            f.dat("cu", false);
            ha_tin_cay(&mut f);
            self.so_vao_so.push(f);
            self.issues.push(format!(
                "Số vào sổ trang {page} chỉ đọc được ở lượt đọc lại dòng viết tay (\"{v2}\"): đối chiếu ảnh"
            ));
            return Ok(());
        };
        let cu = c.chu_khoa("value")?.to_string();
        if cu.replace(' ', "") == v2.replace(' ', "") {
            c.dat("doc_lai_khop", true);
        } else {
            self.issues.push(format!(
                "Số vào sổ trang {page}: hai lượt đọc khác nhau (cả trang \"{cu}\", đọc lại dòng viết tay \"{v2}\") — lấy \"{v2}\", đối chiếu ảnh"
            ));
            thay_bang_doc_lai(c, V::Chu(cu), V::Chu(v2));
        }
        Ok(())
    }

    /// `_check_so_do`
    fn doi_chieu_so_do(&mut self, d: &Doc) -> Kq<()> {
        let Some(m) = SO_DO_HEAD.tim(&d.f)? else {
            return Ok(());
        };
        let duoi = Van::moi(d.f.tu(m.het(0)));
        let het = dau_bien_dong(&duoi)?.map_or(1500, |x| x.0);
        let duoi = Van::moi(duoi.cat(0, het));
        let mut thuc = Vec::new();
        for x in SO_DO_DT.moi_cho(&duoi)? {
            let Some(v) = py::float(&x.chu(0).replace(',', ".")) else {
                return khong_chac("số trên sơ đồ");
            };
            thuc.push(py::lam_tron(v, 1));
        }
        thuc.sort_by(f64::total_cmp);
        thuc.dedup();
        let nguyen: Vec<String> = SO_DO_SO.moi_cho(&duoi)?.iter().map(|x| x.chu(0).to_string()).collect();
        for tp in &self.thua {
            if !matches!(tp.lay("page"), Some(V::So(n)) if *n == d.pr.page) || tp.co_khoa("mau_2003") {
                continue;
            }
            let dt = tp.gia_tri("dien_tich")?;
            if let V::Thuc(x) = dt
                && !thuc.is_empty()
                && !thuc.contains(&py::lam_tron(*x, 1))
            {
                let cac: Vec<String> = thuc.iter().map(|&v| py::dang_g(v)).collect();
                self.issues.push(format!(
                    "Sơ đồ trang {} ghi diện tích {} không có {} như mục II: xem ảnh",
                    d.pr.page,
                    cac.join(", "),
                    py::dang_g(*x)
                ));
            }
            let Some(so) = tp.gia_tri("so_thua")?.chu() else {
                return khong_chac("số thửa không phải chuỗi");
            };
            if so.is_empty() || nguyen.is_empty() || nguyen.iter().any(|n| n == so) {
                continue;
            }
            let lech_1 = |n: &&String| dai(n) == dai(so) && n.chars().zip(so.chars()).filter(|(a, b)| a != b).count() == 1;
            let mut gan: Vec<&str> = nguyen.iter().filter(lech_1).map(String::as_str).collect();
            gan.sort_unstable();
            gan.dedup();
            if !gan.is_empty() {
                self.issues.push(format!(
                    "Sơ đồ trang {} ghi thửa {}, mục II ghi {so} (lệch 1 chữ số): xem ảnh",
                    d.pr.page,
                    gan.join(", ")
                ));
            }
        }
        Ok(())
    }

    // ------------------------------------------------------------ sau mọi trang
    fn ket(mut self) -> Kq<V> {
        for dc in &self.dinh_chinh {
            let (ten, so) = (dc.chu_khoa("ten")?, dc.chu_khoa("so")?);
            let khoa = norm_name(ten);
            for o in &mut self.chu {
                if norm_name(o.chu_khoa("value")?) == khoa {
                    o.dat("so_giay_to_dinh_chinh", so);
                }
            }
            self.issues.push(format!(
                "Biến động đính chính số giấy tờ của \"{ten}\" thành {so}: nhập theo số mới nếu thẻ khớp"
            ));
        }
        let gt = |t: &V, k: &str| t.gia_tri(k).cloned();
        // bộ thửa chỉ có tờ, khi đã có bộ đủ
        let (mut du, mut chi_to) = (false, Vec::new());
        for (i, t) in self.thua.iter().enumerate() {
            let (thua, dt) = (gt(t, "so_thua")?, gt(t, "dien_tich")?);
            du |= thua.co() && !dt.trong();
            if !thua.co() && dt.trong() {
                chi_to.push(i);
            }
        }
        if du && !chi_to.is_empty() {
            let mut trang = Vec::new();
            for &i in &chi_to {
                if let Some(t) = self.thua.get(i) {
                    trang.push(t.o("page")?.str()?);
                }
            }
            let mut i = 0;
            self.thua.retain(|_| {
                i += 1;
                !chi_to.contains(&(i - 1))
            });
            self.issues.push(format!(
                "Bỏ {} bộ thửa chỉ đọc được tờ bản đồ (trang {}), đã có bộ đủ số thửa/diện tích",
                chi_to.len(),
                trang.join(", ")
            ));
        }
        // cùng số thửa đọc ở nhiều chỗ: gộp, bù trường trống
        let mut gop: Vec<V> = Vec::new();
        for tp in std::mem::take(&mut self.thua) {
            let (thua, to) = (gt(&tp, "so_thua")?, gt(&tp, "so_to")?);
            let mut vt = None;
            for (i, x) in gop.iter().enumerate() {
                let (xt, xo) = (gt(x, "so_thua")?, gt(x, "so_to")?);
                if xt.co() && xt.bang(&thua)? && (!xo.co() || !to.co() || xo.bang(&to)?) {
                    vt = Some(i);
                    break;
                }
            }
            let Some(cu) = vt.and_then(|i| gop.get_mut(i)) else {
                gop.push(tp);
                continue;
            };
            for k in ["so_to", "dien_tich"] {
                if gt(cu, k)?.trong() && !gt(&tp, k)?.trong() {
                    cu.dat(k, tp.o(k)?.clone());
                }
            }
            for k in ["muc_dich_ds", "muc_dich", "thoi_han", "nguon_goc", "mau_2003", "bang_2009"] {
                if let V::Tu(t) = &tp
                    && let Some(v) = t.lay(k)
                    && !cu.co_khoa(k)
                {
                    cu.dat(k, v.clone());
                }
            }
        }
        if self.so_phat_hanh.is_empty() {
            self.issues
                .push("Không đọc được số phát hành GCN (GCN bìa đỏ cũ in số dọc trên bìa: xem ảnh để điền C)".to_string());
        }
        if self.ngay_cap.is_empty() {
            self.issues.push("Không đọc được ngày cấp".to_string());
        }
        if gop.is_empty() {
            self.issues.push("Không đọc được thửa đất số / tờ bản đồ / diện tích".to_string());
        }
        Ok(tu! {
            "so_phat_hanh" => self.so_phat_hanh,
            "so_vao_so" => self.so_vao_so,
            "ngay_cap" => self.ngay_cap,
            "chu" => self.chu,
            "thua" => gop,
            "dia_chi_thua" => self.dia_chi_thua,
            "muc_dich" => self.muc_dich,
            "thoi_han" => self.thoi_han,
            "nguon_goc" => self.nguon_goc,
            "bien_dong" => self.bien_dong,
            "trang" => self.trang,
            "issues" => self.issues,
            "dinh_chinh" => self.dinh_chinh,
            "dinh_chinh_ten" => self.dinh_chinh_ten,
        })
    }
}

/// `ma_ho_so.replace(' ', '').upper() == val.replace(' ', '')`
fn khop_ma(ma: &str, val: &str) -> bool {
    ma.replace(' ', "").to_uppercase() == val.replace(' ', "")
}

/// Số vào sổ viết trên dòng chấm: "CN. 1001" → "CN 1001"
fn so_cham(t: &Van, m: &Khop) -> String {
    format!(
        "{} {}",
        t.cat(m.dau(1), m.het(1)).to_uppercase(),
        bo_trang(m.chu(2)).replace('.', "")
    )
}

/// `round(sum(ds), 2)`
fn tong_tron(ds: &[f64]) -> f64 {
    py::lam_tron(cong_bu(ds.iter().copied()), 2)
}

/// `src = dict(src or {}, conf=50)`
fn ha_tin_cay(c: &mut V) {
    let mut src = match c.lay("src").map(V::that) {
        Some(V::Tu(t)) => t.clone(),
        _ => Tu::default(),
    };
    src.dat("conf", 50);
    c.dat("src", V::Tu(src));
}

fn thay_bang_doc_lai(c: &mut V, cu: V, moi: V) {
    c.dat("doc_lai", tu! { "ca_trang" => cu, "doc_lai" => moi.clone() });
    c.dat("value", moi);
    c.dat("status", "mo");
    ha_tin_cay(c);
}

/// `_dia_chi_2003`: thôn in rời một dòng + "Tại: <xã>" + các dòng huyện / tỉnh kế tiếp
fn dia_chi_2003(d: &Doc) -> Kq<Option<V>> {
    let (Some(tai), Some(thon)) = (TAI.tim(&d.f)?, THON_ROI.tim(&d.f)?) else {
        return Ok(None);
    };
    let o = |m: &Khop| cat(d.t.cat(m.dau(1), m.het(1))).to_string();
    let mut phan = vec![o(&thon), o(&tai)];
    let mut pos = tai.het(0);
    while d.f.cat(pos, pos + 1) == "\n" {
        let Some(m) = CAP_TREN.dau_tu(&d.f, pos + 1)? else {
            break;
        };
        phan.push(o(&m));
        pos = m.het(0);
    }
    let mut f = d.o(thon.dau(1), thon.het(1), Some(V::Chu(phan.join(", "))))?;
    f.dat("suy_ra", true);
    Ok(Some(f))
}
