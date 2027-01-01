//! Thửa thuộc thôn nào theo tờ bản đồ (scripts/config.py: thon_theo_to, thon_cu_theo_thon_moi, thon_cua_thua; ui/core/tien_do).
//!
//! dict của Python là `Vec` cặp giữ thứ tự chèn.

use crate::loi::{Kq, khong_chac};
use crate::py;
use crate::quy_doi::Muc;
use crate::to::chuan_to;

/// {khóa: [giá trị]}
pub type Nhom = Vec<(String, Vec<String>)>;
/// {thôn mới: {thôn cũ: [tờ]}}
pub type ThonCu = Vec<(String, Nhom)>;

/// `config.chu_thon`: chữ gọi thôn giữa câu theo cấp của địa bàn — "Phường" → "TDP", "Đặc khu" → "thôn / TDP", "Xã" / chưa biết → "thôn".
pub fn chu_thon(cap_xa: &str) -> &'static str {
    match cap_xa {
        "Phường" => "TDP",
        "Đặc khu" => "thôn / TDP",
        _ => "thôn",
    }
}

/// `config.chu_thon_dau`: như `chu_thon`, đầu câu.
pub fn chu_thon_dau(cap_xa: &str) -> &'static str {
    match cap_xa {
        "Phường" => "TDP",
        "Đặc khu" => "Thôn / TDP",
        _ => "Thôn",
    }
}

/// `config.whole_commune_owner`: "Phường" → "cả phường", "Đặc khu" → "cả đặc khu" (#1677), còn lại "cả xã".
pub fn chu_ca_xa(cap_xa: &str) -> &'static str {
    match cap_xa {
        "Phường" => "cả phường",
        "Đặc khu" => "cả đặc khu",
        _ => "cả xã",
    }
}

pub(crate) fn lay<'a, V>(ds: &'a [(String, V)], khoa: &str) -> Option<&'a V> {
    ds.iter().find(|(k, _)| k == khoa).map(|(_, v)| v)
}

/// `dict.setdefault(khoa, [])`
fn o<'a>(ds: &'a mut Nhom, khoa: &str) -> &'a mut Vec<String> {
    let i = ds.iter().position(|(k, _)| k == khoa).unwrap_or_else(|| {
        ds.push((khoa.to_string(), Vec::new()));
        ds.len() - 1
    });
    &mut ds[i].1
}

fn them(ds: &mut Vec<String>, x: &str) {
    if !ds.iter().any(|y| y == x) {
        ds.push(x.to_string());
    }
}

/// `config.thon_theo_to`
pub fn thon_theo_to(to_thon: &Nhom) -> Nhom {
    let mut ra = Nhom::new();
    for (th, ds) in to_thon {
        for t in ds {
            o(&mut ra, &chuan_to(t)).push(th.clone());
        }
    }
    ra
}

/// `config.thon_cu_theo_thon_moi`
pub fn thon_cu_theo_thon_moi(cac_thon: &[String], thon_cu: &ThonCu) -> Nhom {
    let mut ra = Nhom::new();
    for th in cac_thon {
        for (c, _) in lay(thon_cu, th).into_iter().flatten() {
            o(&mut ra, c).push(th.clone());
        }
    }
    ra
}

/// `config.thon_cua_thua`
pub fn thon_cua_thua(cac: &[String], to3: &str, thon_cu: &ThonCu, noi_khai: &Nhom, theo_cu: bool) -> Kq<Nhom> {
    let mut khop = Nhom::new();
    for th in cac {
        let cu = lay(thon_cu, th).into_iter().flatten();
        let cu = cu
            .filter(|(_, ds)| !to3.is_empty() && ds.iter().any(|t| t == to3))
            .map(|(c, _)| c.clone())
            .collect();
        *o(&mut khop, th) = cu;
    }
    let mut nhom = if theo_cu { Nhom::new() } else { khop.clone() };
    for (th, cu) in &khop {
        for c in cu {
            let Some(noi) = lay(noi_khai, c) else {
                return khong_chac("thôn cũ không có trong bảng nơi khai");
            };
            let mut cac_moi = vec![th.clone()];
            for m in noi {
                them(&mut cac_moi, m);
            }
            for moi in &cac_moi {
                let (khoa, kem) = if theo_cu { (c, moi) } else { (moi, c) };
                them(o(&mut nhom, khoa), kem);
            }
        }
    }
    Ok(nhom)
}

/// `tien_do.xa_cu_cua_thon_cu` → vị trí trong danh sách xã cũ của bảng quy đổi
pub fn xa_cu_cua_thon_cu(ds: &[String], to_2_cap: &[String], xa_cu: &[Muc]) -> Kq<Option<usize>> {
    let to_2: Vec<String> = to_2_cap.iter().map(|t| chuan_to(t)).collect();
    let mut so = Vec::new();
    for t in ds.iter().filter(|t| py::isdigit(t)) {
        match py::so_nguyen(t) {
            Some(n) => so.push(n),
            None => return khong_chac("số tờ quá dài"),
        }
    }
    let mut tot: (usize, Option<usize>) = (0, None);
    for (i, x) in xa_cu.iter().enumerate() {
        let diem = so.iter().filter(|&&t| x.gom(t) && to_2.contains(&(t + x.cong).to_string())).count();
        if diem > tot.0 {
            tot = (diem, Some(i));
        }
    }
    Ok(tot.1)
}

#[cfg(test)]
mod tests_chu {
    use super::*;

    #[test]
    fn chu_theo_cap_nhu_config() {
        let ds = ["Xã", "Phường", "Đặc khu", ""];
        assert_eq!(ds.map(chu_thon), ["thôn", "TDP", "thôn / TDP", "thôn"]);
        assert_eq!(ds.map(chu_thon_dau), ["Thôn", "TDP", "Thôn / TDP", "Thôn"]);
        assert_eq!(ds.map(chu_ca_xa), ["cả xã", "cả phường", "cả đặc khu", "cả xã"]);
    }
}
