//! Trang Sổ theo dõi (ui/core/tracker_io.py): lọc, sắp, cột Kiểm tra, so và kiểm thay đổi. Đọc ghi file xlsx ở lại Python.

use std::cmp::Ordering;

use crate::chu::khong_dau;
use crate::gia::{Tu, V};
use crate::loi::Kq;
use crate::py;
use crate::to::{KhoaSap, khoa_sap};
use crate::ui_core::o::{self, Dict, chu, get, nfc_none, o_chu, tu};

pub const KEY: &str = "Mã tờ-thửa";
pub const HO_SO_GCN: &str = "Hồ sơ GCN/GT";
pub const PHIEN_GCN: &str = "Phiên GCN/GT";
pub const DON_DKDD: &str = "Đơn ĐKĐĐ";
pub const PHIEN_DKDD: &str = "Phiên ĐKĐĐ";
pub const DA_THU: &str = "Đã thu GCN";
pub const DA_THU_CCCD: &str = "Đã thu CCCD";
const COT_TIM: [&str; 5] = [KEY, "Thông tin chủ", "Chủ sử dụng xác minh", HO_SO_GCN, DON_DKDD];
const TAT_CA: &str = "(tất cả)";
/// 2_gcn_tracker.MANUAL_COLUMNS
pub const COT_VANG: [&str; 14] = [
    "Chủ sử dụng xác minh",
    "Xác minh chủ",
    "Tình trạng cấp GCN",
    "Tình trạng giấy",
    DA_THU_CCCD,
    DA_THU,
    "Lý do chưa thu",
    "Tên file CCCD",
    "Tên file GCN",
    HO_SO_GCN,
    PHIEN_GCN,
    DON_DKDD,
    PHIEN_DKDD,
    "Ghi chú",
];
/// Cột lấy từ Bước 1 (kể cả STT), trước các cột vàng.
const COT_NGUON: [&str; 14] = [
    "STT",
    KEY,
    "Xã 2 cấp",
    "Xã 3 cấp",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Loại đất",
    "Mã loại đất",
    "Diện tích",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Sheet nguồn",
];

fn dropdown(c: &str) -> Option<&'static [&'static str]> {
    Some(match c {
        "Xác minh chủ" => &["Chưa xác minh", "Đã xác minh"],
        "Tình trạng cấp GCN" => &["Chưa xác minh", "Đã cấp", "Chưa cấp"],
        "Tình trạng giấy" => &["Chưa rõ", "Còn giữ", "Báo mất", "Hư hỏng"],
        DA_THU_CCCD => &["Chưa", "Đã thu CCCD"],
        DA_THU => &["Chưa", "Đã thu GCN", "Không áp dụng"],
        _ => return None,
    })
}

/// `tracker_io._s(row.get(c))`
fn s(row: &Tu, c: &str) -> Kq<String> {
    nfc_none(get(row, c))
}

/// `tracker_io.khoa_tim`
pub fn khoa_tim(rec: &Tu) -> Kq<String> {
    let phan = COT_TIM.iter().map(|c| chu(rec, c)).collect::<Kq<Vec<_>>>()?;
    Ok(khong_dau(&phan.join(" ")))
}

/// `tracker_io.da_nop_gcn`
pub fn da_nop_gcn(rec: &Tu) -> Kq<bool> {
    Ok(!s(rec, HO_SO_GCN)?.is_empty() || s(rec, DA_THU)? == DA_THU)
}

/// `tracker_io.da_nop_don`
pub fn da_nop_don(rec: &Tu) -> Kq<bool> {
    Ok(!s(rec, DON_DKDD)?.is_empty() || s(rec, DA_THU_CCCD)? == DA_THU_CCCD)
}

/// `tracker_io.khop_loc_nop`
pub fn khop_loc_nop(rec: &Tu, loc_gcn: &str, loc_don: &str, hoac: bool) -> Kq<bool> {
    let khop = |loc: &str, da: bool| loc == TAT_CA || (loc == "Đã nộp") == da;
    let (a, b) = (khop(loc_gcn, da_nop_gcn(rec)?), khop(loc_don, da_nop_don(rec)?));
    Ok(if hoac && loc_gcn != TAT_CA && loc_don != TAT_CA {
        a || b
    } else {
        a && b
    })
}

/// `tracker_io.ma_mo_ho_so` → (mã, phiên)
pub fn ma_mo_ho_so(r: &Tu) -> Kq<Option<(String, String)>> {
    for (cot_ma, cot_phien) in [(HO_SO_GCN, PHIEN_GCN), (DON_DKDD, PHIEN_DKDD)] {
        let ma = chu(r, cot_ma)?;
        let ma = py::cat(&ma);
        if !ma.is_empty() {
            return Ok(Some((ma.to_string(), py::cat(&chu(r, cot_phien)?).to_string())));
        }
    }
    Ok(None)
}

fn so_khoa(a: &KhoaSap, b: &KhoaSap) -> Ordering {
    match (a, b) {
        (KhoaSap::So(x), KhoaSap::So(y)) => x.partial_cmp(y).unwrap_or(Ordering::Equal),
        (KhoaSap::So(_), KhoaSap::Chu(_)) => Ordering::Less,
        (KhoaSap::Chu(_), KhoaSap::So(_)) => Ordering::Greater,
        (KhoaSap::Chu(x), KhoaSap::Chu(y)) => x.cmp(y),
    }
}

/// `tracker_io.sap_xep` → vị trí các dòng sau khi sắp; ô trống luôn cuối
pub fn sap_xep(view: &[V], cot: &str, giam: bool) -> Kq<Vec<usize>> {
    let (mut co, mut trong) = (Vec::new(), Vec::new());
    for (i, r) in view.iter().enumerate() {
        match khoa_sap(&o::chu_none(get(tu(r)?, cot))?)? {
            Some(k) => co.push((k, i)),
            None => trong.push(i),
        }
    }
    co.sort_by(|a, b| {
        let t = so_khoa(&a.0, &b.0);
        if giam { t.reverse() } else { t }
    });
    Ok(co.into_iter().map(|x| x.1).chain(trong).collect())
}

/// `tracker_io.cot_thieu`
pub fn cot_thieu(tieu_de: &[V]) -> Kq<Vec<&'static str>> {
    let co = tieu_de.iter().map(nfc_none).collect::<Kq<Vec<_>>>()?;
    let cot = COT_NGUON.into_iter().chain(COT_VANG);
    Ok(cot.filter(|c| !co.iter().any(|h| h == c)).collect())
}

/// `tracker_io.check_rules`: cột Kiểm tra
pub fn check_rules(row: &Tu) -> Kq<&'static str> {
    Ok(
        if s(row, "Tình trạng cấp GCN")? == "Chưa cấp" && s(row, DA_THU)? != "Không áp dụng" {
            "Chưa cấp GCN → Đã thu GCN phải là Không áp dụng"
        } else if s(row, "Tình trạng giấy")? == "Báo mất" && s(row, "Lý do chưa thu")?.is_empty() {
            "Báo mất: ghi lý do chưa thu, không đánh Không áp dụng"
        } else if s(row, "Xác minh chủ")? == "Đã xác minh" && s(row, "Chủ sử dụng xác minh")?.is_empty() {
            "Đã xác minh nhưng trống chủ sử dụng"
        } else {
            ""
        },
    )
}

/// `tracker_io.diff` → {Mã tờ-thửa: {cột vàng: giá trị mới}}
pub fn diff(original: &[V], edited: &[V]) -> Kq<V> {
    let mut theo_khoa = Dict::default();
    for r in original {
        let r = tu(r)?;
        theo_khoa.dat(o_chu(r, KEY)?, r);
    }
    let mut doi = Dict::default();
    for e in edited {
        let e = tu(e)?;
        let khoa = o_chu(e, KEY)?;
        let Some(cu) = theo_khoa.lay(khoa) else { continue };
        let mut d = Tu::default();
        for c in COT_VANG {
            let moi = s(e, c)?;
            if moi != s(cu, c)? {
                d.dat(c, moi);
            }
        }
        if !d.0.is_empty() {
            doi.dat(khoa, V::Tu(d));
        }
    }
    Ok(doi.v())
}

/// `tracker_io.validate` → câu lỗi (rỗng = hợp lệ)
pub fn validate(changes: &Tu) -> Kq<Vec<String>> {
    let mut loi = Vec::new();
    for (khoa, d) in &changes.0 {
        for (c, v) in &tu(d)?.0 {
            if !COT_VANG.contains(&c.as_ref()) {
                loi.push(format!("{khoa}: cột \"{c}\" không được sửa trên web"));
            } else if let Some(ds) = dropdown(c) {
                let v = nfc_none(v)?;
                if !v.is_empty() && !ds.contains(&v.as_str()) {
                    loi.push(format!("{khoa}: \"{c}\" phải là một trong {}", py::repr_ds(ds)));
                }
            }
        }
    }
    Ok(loi)
}
