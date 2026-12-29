//! Lọc dòng theo danh sách đã làm (Biểu 1) và sổ bàn giao: `_loc_da_lam`, `_bao_da_lam`, `_loc_ban_giao`, `_ngay_vn`, dấu nội dung.

use std::path::Path;

use cau_hinh::ban_giao;
use cau_hinh::da_lam::{DaLam, Dong, cau_dong};
use cau_hinh::json::{J, Tu as JTu};
use cau_hinh::tep::TuDien;
use loi::gia::{Tu, V};
use loi::ma::khoa_ma_ho_so;
use loi::py;

use crate::ghep::{Ghep, REPORT_KEYS, ma_ho_so};
use crate::gia_tri::{fmt, lay, ngay_vn, str_hoac, str_py, ten_tep, tu, tu_iso};
use crate::nhat_ky::NhatKy;
use crate::sai::{Kq, khong_chac};

/// Dòng tờ/thửa trùng danh sách đã làm: (ID dòng, tờ_thửa, mã Biểu 1, dòng Biểu 1)
pub type ToThuaTrung = (V, String, String, u32);

/// `r.get('_id') or "thêm tay"`
fn id_hay_tay(r: &Tu) -> Kq<String> {
    match lay(r, "_id") {
        Some(v) if v.co() => str_py(v),
        _ => Ok("thêm tay".to_string()),
    }
}

/// `'' if v is None else str(v)`
fn chu_hay_rong(v: Option<&V>) -> Kq<String> {
    v.map_or(Ok(String::new()), str_py)
}

/// `_loc_da_lam`: dòng có C hoặc mã hồ sơ trong danh sách → bỏ (g.da_lam, da_lam_bo); tờ/thửa V/W trùng → ghi chú, vẫn xuất.
/// → dòng giữ lại.
pub fn loc_da_lam(g: &mut Ghep, dl: &DaLam, da_lam_bo: &mut TuDien<Vec<Dong>>, da_lam_tt: &mut Vec<ToThuaTrung>) -> Kq<Vec<Tu>> {
    let mut giu = Vec::new();
    g.da_lam = Vec::new();
    for mut r in std::mem::take(&mut g.rows) {
        let mut ds = dl.dong_cua_ma(&str_hoac(lay(&r, "C"))?);
        if ds.is_empty() {
            let Some(ma) = r.lay("_ma_ho_so") else {
                return khong_chac("dòng thiếu _ma_ho_so");
            };
            ds = dl.dong_cua_ma(&str_hoac(Some(ma))?);
        }
        if !ds.is_empty() {
            let ma = ma_ho_so(&r)?;
            if da_lam_bo.lay(&ma).is_none() {
                da_lam_bo.dat(&ma, ds.to_vec());
            }
            if str_hoac(lay(&r, "_ly_do_chua_dat"))?.contains("Chưa kiểm") {
                g.unreviewed -= 1;
            }
            let ly_do = format!(
                "Đã có trong {} (đã làm, {}) — không xuất, không đánh dấu sổ (ID {}, {})",
                dl.ten(),
                cau_dong(ds, 3),
                id_hay_tay(&r)?,
                fmt(lay(&r, "H"))?
            );
            g.da_lam.push(tu(vec![
                ("ma_ho_so", V::from(ma)),
                ("ten_file", r.lay("_file_gcn").cloned().unwrap_or_else(|| V::from(""))),
                ("loai", V::from("GCN")),
                ("ly_do", V::from(ly_do)),
            ]));
            continue;
        }
        let (to, thua) = (chu_hay_rong(lay(&r, "V"))?, chu_hay_rong(lay(&r, "W"))?);
        if let Some(d) = dl.theo_to_thua(&to, &thua).first() {
            let cau = format!(
                "Thửa {} đã có trong {} (đã làm) {}",
                d.to_thua,
                dl.ten(),
                if d.ma.is_empty() {
                    format!("là thửa UBND đã rà (dòng {})", d.dong)
                } else {
                    format!("dưới mã {} (dòng {}) — kiểm lại: GCN cấp đổi hay quy đổi tờ sai", d.ma, d.dong)
                }
            );
            let mut ds = match r.lay("_issues").map(V::that) {
                None => Vec::new(),
                Some(V::Ds(d) | V::Bo(d)) => d.clone(),
                Some(_) => return khong_chac("_issues không phải danh sách"),
            };
            ds.push(V::from(cau));
            r.dat("_issues", V::Ds(ds));
            da_lam_tt.push((lay(&r, "_id").cloned().unwrap_or_default(), d.to_thua.clone(), d.ma.clone(), d.dong));
        }
        giu.push(r);
    }
    Ok(giu)
}

/// `_bao_da_lam`
pub fn bao_da_lam(dl: Option<&DaLam>, da_lam_bo: &TuDien<Vec<Dong>>, da_lam_tt: &[ToThuaTrung], nk: &mut NhatKy) -> Kq<()> {
    let Some(dl) = dl else { return Ok(()) };
    if !da_lam_bo.rong() {
        nk.in_ra(format!(
            "   ⚠ {} hồ sơ đã có trong {} (đã làm) — không xuất, không đánh dấu sổ (liệt kê ở DoiChieu):",
            da_lam_bo.dai(),
            dl.ten()
        ));
        let mut cac: Vec<&(String, Vec<Dong>)> = da_lam_bo.cac().iter().collect();
        cac.sort_by(|a, b| a.0.cmp(&b.0));
        for (m, ds) in cac {
            nk.in_ra(format!("     ↳ {m} ({})", cau_dong(ds, 3)));
        }
    }
    if !da_lam_tt.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} dòng có tờ/thửa V/W trùng {} dưới mã khác hoặc thửa UBND đã rà — ghi ở DoiChieu, vẫn xuất:",
            da_lam_tt.len(),
            dl.ten()
        ));
        for (i, k, m, dong) in da_lam_tt {
            nk.in_ra(format!(
                "     ↳ {}: thửa {k} — {} (dòng {dong})",
                str_py(i)?,
                if m.is_empty() { "UBND xã" } else { m }
            ));
        }
    }
    Ok(())
}

/// Phạm vi xuất theo sổ bàn giao
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PhamVi {
    /// mặc định: bỏ hồ sơ đã bàn giao
    ChuaBanGiao,
    /// --ke-ca-da-ban-giao
    TatCa,
    /// --chi-sua-sau-ban-giao
    SuaSauBanGiao,
}

impl PhamVi {
    /// `PHAM_VI`
    pub fn ma(self) -> &'static str {
        match self {
            PhamVi::ChuaBanGiao => "chua-ban-giao",
            PhamVi::TatCa => "tat-ca",
            PhamVi::SuaSauBanGiao => "sua-sau-ban-giao",
        }
    }
}

/// `_ngay_vn`: 'YYYY-MM-DD…' → dd/mm/yyyy; không phải ngày → `str(s or '?')`
pub fn ngay_vn_cua(s: Option<&J>) -> String {
    let chu = s.map_or_else(|| "None".to_string(), J::str);
    let dau: String = chu.chars().take(10).collect();
    match tu_iso(&dau) {
        Some(n) => ngay_vn(n),
        None => match s {
            Some(v) if v.co() => v.str(),
            _ => "?".to_string(),
        },
    }
}

/// `str(d.get(k) or '')` của dòng sổ bàn giao
fn chu_so(d: &JTu, k: &str) -> String {
    J::str_hoac(d.lay(k))
}

/// `_loc_ban_giao`. so: {khóa mã: lần bàn giao mới nhất} (`ban_giao.latest_by_record`); dau: {mã: dấu nội dung hiện tại}. → dòng giữ lại.
pub fn loc_ban_giao(
    g: &mut Ghep,
    so: &TuDien<JTu>,
    dau: &TuDien<String>,
    pham_vi: PhamVi,
    bo: &mut TuDien<JTu>,
    sua: &mut TuDien<JTu>,
) -> Kq<Vec<Tu>> {
    let mut giu = Vec::new();
    g.ban_giao = Vec::new();
    for r in std::mem::take(&mut g.rows) {
        let ma = ma_ho_so(&r)?;
        let d = so.lay(&khoa_ma_ho_so(&ma));
        let doi = match d {
            Some(d) if d.lay("dau").is_some_and(J::co) => match d.lay("dau") {
                Some(J::Chu(s)) => dau.lay(&ma) != Some(s),
                _ => true,
            },
            _ => false,
        };
        if doi
            && let Some(d) = d
            && sua.lay(&ma).is_none()
        {
            sua.dat(&ma, d.clone());
        }
        if pham_vi == PhamVi::TatCa || (pham_vi == PhamVi::ChuaBanGiao && d.is_none()) || (pham_vi == PhamVi::SuaSauBanGiao && doi) {
            giu.push(r);
            continue;
        }
        if str_hoac(lay(&r, "_ly_do_chua_dat"))?.contains("Chưa kiểm") {
            g.unreviewed -= 1;
        }
        if pham_vi == PhamVi::ChuaBanGiao
            && let Some(d) = d
        {
            if bo.lay(&ma).is_none() {
                bo.dat(&ma, d.clone());
            }
            let ly_do = format!(
                "Đã bàn giao ngày {} (báo cáo {}){} — không xuất lại (ID {}, {})",
                ngay_vn_cua(d.lay("ngay")),
                ten_tep(Path::new(&chu_so(d, "bao_cao"))),
                if doi { " — bảng rà soát đã sửa sau đó" } else { "" },
                id_hay_tay(&r)?,
                fmt(lay(&r, "H"))?
            );
            g.ban_giao.push(tu(vec![
                ("ma_ho_so", V::from(ma)),
                ("ten_file", r.lay("_file_gcn").cloned().unwrap_or_else(|| V::from(""))),
                ("loai", V::from("GCN")),
                ("ly_do", V::from(ly_do)),
            ]));
        }
    }
    Ok(giu)
}

/// `ban_giao._chu`
fn chu_ban_giao(v: Option<&V>) -> Kq<String> {
    match v {
        None => Ok(String::new()),
        Some(v) if v.trong() => Ok(String::new()),
        Some(v) => match v.ngay() {
            Some(n) => Ok(n.iso()),
            None => Ok(py::cat(&py::nfc(&str_py(v)?)).to_string()),
        },
    }
}

/// `ban_giao.content_fingerprints`: dòng bảng rà soát → {mã hồ sơ: dấu nội dung}
pub fn dau_ho_so(reviewed: &[Tu]) -> Kq<TuDien<String>> {
    let mut dong = Vec::new();
    for r in reviewed {
        let ma = match lay(r, "_ma_ho_so") {
            None => continue,
            Some(V::Chu(s)) => s.clone(),
            Some(v) if !v.co() => continue,
            Some(_) => return khong_chac("mã hồ sơ không phải chuỗi"),
        };
        let mut o = vec![chu_ban_giao(lay(r, "_id"))?, chu_ban_giao(lay(r, "_trang_thai"))?];
        for c in REPORT_KEYS {
            o.push(chu_ban_giao(lay(r, c))?);
        }
        dong.push((ma, o));
    }
    let mut ra = TuDien::default();
    for (ma, dau) in ban_giao::dau_ho_so(&dong) {
        ra.dat(&ma, dau);
    }
    Ok(ra)
}
