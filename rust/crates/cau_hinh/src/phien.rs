//! Tên phiên, bảng rà soát của phiên, đơn vị OCR, thư mục báo cáo theo ngày (scripts/config.py).

use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use chrono::{DateTime, Local};
use loi::chu::{chuan_hoa_ten, chuan_tdp, loi_don_vi, nfc, ten_don_vi};
use loi::py;
use regex::Regex;

use crate::json::J;
use crate::loi::{Kq, Loi};
use crate::tep;

pub const TEN_BANG_CU: &str = "ra_soat.xlsx";
const DAU_BANG: &str = "Rà soát";
const DAU_BANG_DDK: &str = "Đơn ĐKĐĐ";
pub const PHIEN_OCR_TIEN_TO: &str = "ocr_";
pub const PHIEN_DDK_TIEN_TO: &str = "ddk_";

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static MAU_BANG_CHINH: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(&format!(r"^(?:{DAU_BANG}|{DAU_BANG_DDK}) [^/\\]+\.xlsx$")).expect("mẫu viết sẵn"));

/// `thu_muc_ngay`: goc/<yyyy-mm-dd> (ISO, #1041)
pub fn thu_muc_ngay(goc: &Path, luc: DateTime<Local>) -> PathBuf {
    goc.join(luc.format("%Y-%m-%d").to_string())
}

/// Tên khớp `\d{4}-\d{2}-\d{2}` (ISO mới) hoặc `\d{2}-\d{2}-\d{4}` (cũ, vẫn đọc được)
fn la_thu_muc_ngay(ten: &str) -> bool {
    let c: Vec<char> = ten.chars().collect();
    let khop = |gach: [usize; 2]| {
        c.len() == 10
            && c.iter()
                .enumerate()
                .all(|(i, &x)| if gach.contains(&i) { x == '-' } else { py::la_d(x) })
    };
    khop([4, 7]) || khop([2, 5])
}

/// Tên khớp glob `*.xlsx`
fn la_xlsx(p: &Path) -> bool {
    tep::co_duoi(&tep::ten(p), ".xlsx")
}

/// `file_bao_cao`: .xlsx thẳng trong goc và trong thư mục ngày của nó.
pub fn file_bao_cao(goc: &Path) -> Vec<PathBuf> {
    let con = tep::con(goc).unwrap_or_default();
    let mut ra: Vec<PathBuf> = con.iter().filter(|p| la_xlsx(p)).cloned().collect();
    for d in con.iter().filter(|d| d.is_dir() && la_thu_muc_ngay(&tep::ten(d))) {
        ra.extend(tep::con(d).unwrap_or_default().into_iter().filter(|p| la_xlsx(p)));
    }
    ra
}

/// `ten_bang_ra_soat`: "Rà soát An Đức.xlsx" / "Đơn ĐKĐĐ An Đức.xlsx"; không có đơn vị → ra_soat.xlsx
pub fn ten_bang_ra_soat(ma_dot: &str, don_vi: &str) -> String {
    let cam = |c: char| matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|' | '\0'..='\x1f');
    let sach: String = nfc(don_vi).chars().map(|c| if cam(c) { ' ' } else { c }).collect();
    let gon = py::noi_tu(&sach);
    let ten = py::cat_chu(&gon, " .");
    if ten.is_empty() {
        return TEN_BANG_CU.to_string();
    }
    let dau = if nfc(ma_dot).starts_with(PHIEN_DDK_TIEN_TO) {
        DAU_BANG_DDK
    } else {
        DAU_BANG
    };
    format!("{dau} {ten}.xlsx")
}

/// `ten_phien`: tên phiên cho người dùng; phiên không theo thôn → mã phiên
pub fn ten_phien(ma_dot: &str, don_vi: &str) -> String {
    let ten = ten_bang_ra_soat(ma_dot, don_vi);
    if ten == TEN_BANG_CU {
        return nfc(ma_dot);
    }
    ten.strip_suffix(".xlsx").unwrap_or(&ten).to_string()
}

pub fn la_bang_chinh(ten: &str) -> bool {
    let ten = nfc(ten);
    ten == TEN_BANG_CU || MAU_BANG_CHINH.is_match(&ten)
}

/// Bảng chính hoặc bảng phụ ra_soat_moi_<giờ>.xlsx
pub fn la_bang_ra_soat(ten: &str) -> bool {
    let n = nfc(ten);
    let n = if cfg!(windows) { n.to_lowercase() } else { n }; // fnmatch: normcase
    la_bang_chinh(ten) || (n.len() >= "ra_soat_moi_.xlsx".len() && n.starts_with("ra_soat_moi_") && n.ends_with(".xlsx"))
}

/// `khoa_bang`: tên bảng trên máy chủ trung tâm
pub fn khoa_bang(ten: &str) -> String {
    if la_bang_chinh(ten) { TEN_BANG_CU.to_string() } else { nfc(ten) }
}

/// `don_vi_phien`: manifest.json "don_vi"; không có → ''
pub fn don_vi_phien(d: &Path) -> String {
    J::str_hoac(tep::json(&d.join("manifest.json")).as_ref().and_then(|j| j.lay("don_vi")))
}

/// `bang_ra_soat`: bảng chính của thư mục phiên (có thể chưa có file)
pub fn bang_ra_soat(d: &Path) -> PathBuf {
    let cu = d.join(TEN_BANG_CU);
    if cu.exists() {
        return cu;
    }
    d.join(ten_bang_ra_soat(&tep::ten(d), &don_vi_phien(d)))
}

/// `cac_bang_ra_soat`: bảng chính rồi bảng phụ theo tên
pub fn cac_bang_ra_soat(d: &Path) -> Vec<PathBuf> {
    let mut ra: Vec<PathBuf> = tep::con(d).unwrap_or_default();
    ra.retain(|p| p.is_file() && la_bang_ra_soat(&tep::ten(p)));
    ra.sort_by_cached_key(|p| (!la_bang_chinh(&tep::ten(p)), tep::ten(p)));
    ra
}

/// `_can_don_vi`
pub fn can_don_vi(ten: &str) -> Kq<String> {
    let loi = loi_don_vi(ten);
    if loi.is_empty() {
        Ok(ten_don_vi(ten))
    } else {
        Err(Loi::GiaTri(loi))
    }
}

/// `don_vi_ocr`: đơn vị OCR theo ô "Thôn / TDP"; '' → tổ trùng tên thư mục phường, không có thì tên thư mục phường
pub fn don_vi_ocr(tdp: &str, dia_ban: Option<&str>, tdp_ds: &[String]) -> Kq<String> {
    let t = ten_don_vi(tdp);
    if !t.is_empty() {
        return Ok(t);
    }
    let Some(db) = dia_ban.filter(|d| !d.is_empty()) else {
        return Err(Loi::GiaTri(
            "Chưa chọn địa bàn — không biết tên phường/xã làm đơn vị OCR".to_string(),
        ));
    };
    let db = db.replace('\\', "/");
    let ma = db.trim_end_matches('/').rsplit('/').next().unwrap_or_default();
    let to = tdp_ds.iter().find(|x| chuan_hoa_ten(x) == ma && loi_don_vi(x).is_empty());
    Ok(to.map_or_else(|| ma.to_string(), |x| ten_don_vi(x)))
}

/// `phien_ocr_cua`: 'Bích Động' → 'ocr_bich_dong'
pub fn phien_ocr_cua(don_vi: &str) -> Kq<String> {
    Ok(format!("{PHIEN_OCR_TIEN_TO}{}", chuan_hoa_ten(&can_don_vi(don_vi)?)))
}

/// `phien_ddk_cua`: 'An Đức' → 'ddk_an_duc'
pub fn phien_ddk_cua(don_vi: &str) -> Kq<String> {
    Ok(format!("{PHIEN_DDK_TIEN_TO}{}", chuan_hoa_ten(&can_don_vi(don_vi)?)))
}

/// `don_vi_khac_cua_phien`: phiên đã là của đơn vị khác → tên đơn vị đó, không thì ''
pub fn don_vi_khac_cua_phien(manifest: &Path, don_vi: &str) -> String {
    let j = tep::json(manifest);
    let cu = j.as_ref().and_then(|j| j.lay("don_vi")).and_then(J::chu).unwrap_or_default();
    if chuan_tdp(cu) != chuan_tdp(don_vi) {
        cu.to_string()
    } else {
        String::new()
    }
}

/// `thu_muc_nguon_ocr` / `thu_muc_nguon_ddk`: thư mục hồ sơ của đơn vị dưới `goc` (INPUT_HO_SO / INPUT_BIEU_MAU_DA_KY)
pub fn thu_muc_nguon(don_vi: &str, goc: &Path) -> Kq<PathBuf> {
    Ok(goc.join(can_don_vi(don_vi)?))
}
