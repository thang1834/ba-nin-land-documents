//! VN-2000 (múi 3°) → WGS84 bằng proj4rs, cùng tham số như scripts/ban_do/toa_do.py.

use proj4rs::proj::Proj;
use proj4rs::transform::transform;

use crate::tho::Diem;

const TOWGS84: &str =
    "-191.90441429,-39.30318279,-111.45032835,-0.00928836,0.01975479,-0.00427372,0.252906278";

pub fn vn2000_sang_wgs84(
    ds: &[Diem],
    kinh_tuyen_truc: f64,
) -> Result<Vec<Diem>, proj4rs::errors::Error> {
    let tu = Proj::from_proj_string(&format!(
        "+proj=tmerc +lat_0=0 +lon_0={kinh_tuyen_truc} +k=0.9999 +x_0=500000 +y_0=0 +ellps=WGS84 +towgs84={TOWGS84} +units=m +no_defs"
    ))?;
    let den = Proj::from_proj_string("+proj=longlat +datum=WGS84 +no_defs")?;
    ds.iter()
        .map(|&[x, y]| {
            let mut p = (x, y, 0.0);
            transform(&tu, &den, &mut p)?;
            Ok([p.0.to_degrees(), p.1.to_degrees()])
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn diem_bac_giang_trung_pyproj() -> Result<(), proj4rs::errors::Error> {
        // pyproj: (432000, 2344000) kinh tuyến 107° — giá trị ghi từ scripts/ban_do/toa_do.py
        let p = vn2000_sang_wgs84(&[[432_000.0, 2_344_000.0]], 107.0)?[0];
        assert!(
            (p[0] - LON).abs() < 1e-9 && (p[1] - LAT).abs() < 1e-9,
            "{p:?}"
        );
        Ok(())
    }

    const LON: f64 = 106.346_957_702_584_65;
    const LAT: f64 = 21.188_831_976_611_688;
}
