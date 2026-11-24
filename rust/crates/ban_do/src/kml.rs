//! Một tờ (JSON đã xuất) → KML để mở bằng Google Earth (scripts/ban_do/kml.py `tao_kml`).

use cau_hinh::json::J;

/// `xml.sax.saxutils.escape`
fn thoat(s: &str) -> String {
    s.replace('&', "&amp;").replace('>', "&gt;").replace('<', "&lt;")
}

/// `tao_kml(to_json, mo_ta_thua)`; mo_ta_thua None: loại đất | diện tích m2 | chủ
pub fn tao_kml(to_json: &J, mo_ta_thua: Option<&dyn Fn(&J) -> String>) -> String {
    let ten = format!("Tờ {}", to_json.lay("to").unwrap_or(&J::Rong).str());
    let mut phan = vec![
        r#"<?xml version="1.0" encoding="UTF-8"?>"#.to_string(),
        r#"<kml xmlns="http://www.opengis.net/kml/2.2"><Document>"#.to_string(),
        format!("<name>{}</name>", thoat(&ten)),
        concat!(
            r#"<Style id="thua"><LineStyle><color>ff00ffff</color><width>2</width></LineStyle>"#,
            "<PolyStyle><color>3300ffff</color></PolyStyle></Style>"
        )
        .to_string(),
    ];
    for t in to_json.lay("thua").and_then(J::ds).unwrap_or_default() {
        let Some(wgs) = t.lay("wgs84").filter(|w| w.co()).and_then(J::ds) else {
            continue;
        };
        let mo_ta = match mo_ta_thua {
            Some(f) => f(t),
            None => {
                let dt = t
                    .lay("dien_tich")
                    .filter(|v| v.co())
                    .map_or_else(String::new, |v| format!("{} m2", v.str()));
                let cac = [J::str_hoac(t.lay("ma_loai_dat")), dt, J::str_hoac(t.lay("chu"))];
                cac.into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" | ")
            }
        };
        let diem = |p: &J| match p.ds() {
            Some([lo, la, ..]) => format!("{},{},0", lo.str(), la.str()),
            _ => String::new(),
        };
        let toa_do: Vec<String> = wgs.iter().chain(wgs.first()).map(diem).collect();
        let so = t.lay("so_thua").filter(|v| v.co()).map_or_else(|| "?".to_string(), J::str);
        phan.push(format!(
            "<Placemark><name>{}</name><description>{}</description><styleUrl>#thua</styleUrl><Polygon><outerBoundaryIs><LinearRing><coordinates>{}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>",
            thoat(&so),
            thoat(&mo_ta),
            toa_do.join(" ")
        ));
    }
    phan.push("</Document></kml>".to_string());
    phan.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kml_mot_thua() -> Result<(), cau_hinh::json::Hong> {
        let to = cau_hinh::json::doc(
            r#"{"to": 81, "thua": [{"so_thua": 5, "ma_loai_dat": "ONT", "dien_tich": 100.0, "chu": "A & B", "wgs84": [[106.1, 21.2], [106.2, 21.2], [106.2, 21.3]]}, {"so_thua": null, "wgs84": []}]}"#,
        )?;
        let k = tao_kml(&to, None);
        assert!(k.contains("<name>Tờ 81</name>"));
        assert!(k.contains("<name>5</name><description>ONT | 100.0 m2 | A &amp; B</description>"));
        assert!(k.contains("<coordinates>106.1,21.2,0 106.2,21.2,0 106.2,21.3,0 106.1,21.2,0</coordinates>"));
        assert_eq!(k.matches("<Placemark>").count(), 1);
        Ok(())
    }
}
