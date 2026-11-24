//! Bản đồ địa chính: phần tính của scripts/ban_do/ (đọc DXF do MicroStation xuất, ghép nhãn, khung tờ, VN-2000 → WGS84, KML) và
//! `xuat_ban_do.xu_ly` (dữ liệu thô → JSON tờ). Hình học và giải mã nhãn dùng chung `loi::hinh_hoc`, `loi::nhan`. Phiên MicroStation
//! (COM) vẫn ở bản Python (`doc_dgn.py`) tới GĐ6. Mục *Bản đồ* của rust/README.md.

pub mod dxf;
pub mod ghep;
pub mod khung_to;
pub mod kml;
pub mod loi;
pub mod tho;
pub mod toa_do;
pub mod toan;
pub mod xu_ly;

pub use loi::{Kq, Loi};

use std::collections::HashSet;

use cau_hinh::json::J;

/// `nhan.ma_loai_dat_tu_json`: mọi mã 3 chữ hoa ở nhánh 'A' (LOẠI ĐẤT) của land-classification-codes.json
pub fn ma_loai_dat_tu_json(data: &J) -> HashSet<String> {
    fn di(n: &J, ra: &mut HashSet<String>) {
        match n {
            J::Tu(t) => {
                if let Some(J::Chu(c)) = t.lay("code")
                    && c.chars().count() == 3
                    && c.chars().any(char::is_uppercase)
                    && !c.chars().any(char::is_lowercase)
                {
                    ra.insert(c.clone());
                }
                for (_, v) in &t.0 {
                    di(v, ra);
                }
            }
            J::Ds(d) => d.iter().for_each(|v| di(v, ra)),
            _ => {}
        }
    }
    let goc = match data {
        J::Tu(t) => t.lay("landClassificationCodes").unwrap_or(data),
        _ => data,
    };
    let mut ra = HashSet::new();
    match goc {
        J::Tu(t) => di(t.lay("A").unwrap_or(goc), &mut ra),
        _ => di(goc, &mut ra),
    }
    ra
}
