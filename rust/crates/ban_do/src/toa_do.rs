//! VN-2000 (múi 3°, kinh tuyến trục theo tỉnh) → WGS84 (scripts/ban_do/toa_do.py): tmerc + towgs84 7 tham số (Quyết định
//! 05/2007/QĐ-BTNMT), bằng `proj4rs` thay pyproj.

use proj4rs::proj::Proj;
use proj4rs::transform::transform;

use crate::loi::{Kq, khong_chac};

pub type Diem = [f64; 2];

pub const TOWGS84: &str = "-191.90441429,-39.30318279,-111.45032835,-0.00928836,0.01975479,-0.00427372,0.252906278";

/// `chuoi_proj`
pub fn chuoi_proj(kinh_tuyen_truc: f64) -> String {
    format!(
        "+proj=tmerc +lat_0=0 +lon_0={} +k=0.9999 +x_0=500000 +y_0=0 +ellps=WGS84 +towgs84={TOWGS84} +units=m +no_defs",
        loi::py::repr(kinh_tuyen_truc)
    )
}

/// Bộ chuyển của một kinh tuyến trục.
pub struct BoChuyen {
    tu: Proj,
    den: Proj,
}

impl BoChuyen {
    pub fn moi(kinh_tuyen_truc: f64) -> Kq<BoChuyen> {
        let tu = Proj::from_proj_string(&chuoi_proj(kinh_tuyen_truc)).or_else(|_| khong_chac("chuỗi PROJ không dựng được"))?;
        let den = Proj::from_proj_string("+proj=longlat +datum=WGS84 +no_defs").or_else(|_| khong_chac("chuỗi PROJ không dựng được"))?;
        Ok(BoChuyen { tu, den })
    }

    /// (Đông, Bắc) VN-2000 → (kinh độ, vĩ độ)
    pub fn wgs84(&self, [x, y]: Diem) -> Kq<Diem> {
        let mut p = (x, y, 0.0);
        if transform(&self.tu, &self.den, &mut p).is_err() || !p.0.is_finite() || !p.1.is_finite() {
            return khong_chac("tọa độ không đổi được sang WGS84");
        }
        Ok([p.0.to_degrees(), p.1.to_degrees()])
    }
}

/// `kiem_tra_khung`: khung = (lon_min, lat_min, lon_max, lat_max)
pub fn kiem_tra_khung(lon: f64, lat: f64, khung: [f64; 4]) -> bool {
    khung[0] <= lon && lon <= khung[2] && khung[1] <= lat && lat <= khung[3]
}
