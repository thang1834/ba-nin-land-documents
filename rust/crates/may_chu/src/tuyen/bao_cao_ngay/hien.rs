//! Khuôn trả lời của tab Báo cáo ngày (ui/core/tien_do_hien.py: `bao_cao_ngay`, `tom_tat_bao_cao_ngay`) — dựng [`V`] giữ thứ tự khóa như
//! dict của bản Python, in bằng `ban_do::json::in_ra` (như JSONResponse).

use bao_cao_ngay::{DongDoc, MA_NGOAI, NoiDung};
use loi::gia::{Tu, V};

use super::super::ban_do::json::J;
use crate::loi_api::{Kq, Loi};

/// tien_do_hien.COT_SO_BAO_CAO
const COT: [&str; 7] = ["tong", "thu_gcn", "hoan_gcn", "thu_don", "hoan_don", "giao_gcn", "giao_don"];

fn nhuong<T>(vi: &'static str) -> Kq<T> {
    Err(Loi::Nhuong(vi))
}

fn d(cap: Vec<(&str, V)>) -> V {
    let mut t = Tu::default();
    for (k, v) in cap {
        loi::ui_core::o::dat(&mut t, k, v);
    }
    V::Tu(t)
}

fn cong(a: i64, b: i64) -> Kq<i64> {
    a.checked_add(b).ok_or(Loi::Nhuong("số quá lớn"))
}

fn tru(a: i64, b: i64) -> Kq<i64> {
    a.checked_sub(b).ok_or(Loi::Nhuong("số quá lớn"))
}

fn so(n: Option<i64>) -> V {
    n.map_or(V::Rong, V::So)
}

/// Số của dòng theo cột COT_SO_BAO_CAO (giao_*: None khi trống).
fn o(dong: &DongDoc, i: usize) -> Option<i64> {
    match i {
        0..5 => dong.may.get(i).copied(),
        _ => dong.tay.get(i - 5).copied().flatten(),
    }
}

/// `cong(dong)`: {k: sum(d[k] or 0)}.
fn cong_dong<'a>(ds: impl Iterator<Item = &'a DongDoc> + Clone) -> Kq<[i64; 7]> {
    let mut ra = [0i64; 7];
    for dong in ds {
        for (i, x) in ra.iter_mut().enumerate() {
            *x = cong(*x, o(dong, i).unwrap_or(0))?;
        }
    }
    Ok(ra)
}

/// `str.capitalize()` (tên sheet phụ: chữ hoa đầu, còn lại thường).
fn viet_hoa_dau(s: &str) -> Kq<String> {
    let mut c = s.chars();
    let Some(dau) = c.next() else { return Ok(String::new()) };
    // chữ đặc biệt mà title-case / lower của Python khác Rust (ǅ, İ, ẞ, Σ cuối từ…): nhường
    if !s
        .chars()
        .all(|x| x.is_ascii() || ('\u{00C0}'..='\u{024F}').contains(&x) || ('\u{1E00}'..='\u{1EFF}').contains(&x))
    {
        return nhuong("tên sheet có chữ lạ");
    }
    Ok(dau.to_uppercase().chain(c.flat_map(char::to_lowercase)).collect())
}

/// Một dòng tong_hop: ((pk26, pk27), tổng phân khai, triển khai trong danh sách, phần ngoài danh sách).
type Hang = ([Option<i64>; 2], i64, [i64; 6], [i64; 6]);

/// `tien_do_hien.bao_cao_ngay(nd)`.
pub fn bao_cao(nd: &NoiDung) -> Kq<V> {
    let trien_khai = &COT[1..];
    let (mut tong_hop, mut thon) = (Vec::new(), Vec::new());
    let mut hang: Vec<Hang> = Vec::new();
    for (i, t) in nd.thon.iter().enumerate() {
        let [pk26, pk27] = t.phan_khai;
        let c = cong_dong(t.dong.iter())?;
        let trong = cong_dong(t.dong.iter().filter(|x| x.ma != MA_NGOAI))?;
        let mut dong = Vec::with_capacity(t.dong.len());
        for x in &t.dong {
            let con = if x.ma == MA_NGOAI {
                V::Rong
            } else {
                V::So(tru(tru(o(x, 0).unwrap_or(0), o(x, 5).unwrap_or(0))?, o(x, 6).unwrap_or(0))?)
            };
            let ngay = match x.ngay {
                None => String::new(),
                Some(n) if n.nam < 1000 => return nhuong("năm dưới 1000"),
                Some(n) => n.to_string(),
            };
            let mut cap: Vec<(&str, V)> = vec![("ma", V::Chu(x.ma.into())), ("nhan", V::Chu(x.nhan.into()))];
            for (j, k) in COT.iter().enumerate() {
                cap.push((k, if j < 5 { V::So(o(x, j).unwrap_or(0)) } else { so(o(x, j)) }));
            }
            cap.push(("ngay", V::Chu(ngay)));
            cap.push(("giao_tu", V::Ds(x.giao_tu.iter().map(|b| V::Dung(*b)).collect())));
            cap.push(("con", con));
            dong.push(d(cap));
        }
        let con = tru(tru(trong[0], trong[5])?, trong[6])?;
        let mut tong: Vec<(&str, V)> = COT.iter().zip(c).map(|(k, n)| (*k, V::So(n))).collect();
        tong.push(("con", V::So(con)));
        thon.push(d(vec![
            ("thon", V::Chu(t.thon.clone())),
            ("phan_khai_2026", so(pk26)),
            ("phan_khai_2027", so(pk27)),
            ("dong", V::Ds(dong)),
            ("tong", d(tong)),
        ]));
        let mut tk = [0i64; 6];
        let mut ngoai = [0i64; 6];
        for j in 0..6 {
            tk[j] = trong[j + 1];
            ngoai[j] = tru(c[j + 1], trong[j + 1])?;
        }
        let mut cap: Vec<(&str, V)> = vec![
            ("stt", V::So(i64::try_from(i + 1).unwrap_or(i64::MAX))),
            ("thon", V::Chu(t.thon.clone())),
            ("phan_khai_2026", so(pk26)),
            ("phan_khai_2027", so(pk27)),
            ("tong_phan_khai", V::So(trong[0])),
        ];
        for (k, n) in trien_khai.iter().zip(tk) {
            cap.push((k, V::So(n)));
        }
        cap.push(("ngoai", d(trien_khai.iter().zip(ngoai).map(|(k, n)| (*k, V::So(n))).collect())));
        cap.push(("con", V::So(con)));
        tong_hop.push(d(cap));
        hang.push((t.phan_khai, trong[0], tk, ngoai));
    }
    let co: Vec<_> = hang.iter().filter(|h| h.0[0].is_some() || h.0[1].is_some()).collect();
    let pk = |j: usize| -> Kq<V> {
        if co.is_empty() {
            return Ok(V::Rong);
        }
        let mut s = 0i64;
        for h in &co {
            s = cong(s, h.0[j].unwrap_or(0))?;
        }
        Ok(V::So(s))
    };
    let mut tpk = 0i64;
    let (mut tk, mut ngoai) = ([0i64; 6], [0i64; 6]);
    for h in &hang {
        tpk = cong(tpk, h.1)?;
        for j in 0..6 {
            tk[j] = cong(tk[j], h.2[j])?;
            ngoai[j] = cong(ngoai[j], h.3[j])?;
        }
    }
    if let Some(n) = nd.tong_phan_khai {
        tpk = n; // dòng TỔNG CỘNG của file ghi số thửa không trùng
    }
    let con = tru(tru(tpk, tk[4])?, tk[5])?;
    let mut cap: Vec<(&str, V)> = vec![
        ("phan_khai_2026", pk(0)?),
        ("phan_khai_2027", pk(1)?),
        ("tong_phan_khai", V::So(tpk)),
    ];
    for (k, n) in trien_khai.iter().zip(tk) {
        cap.push((k, V::So(n)));
    }
    cap.push(("ngoai", d(trien_khai.iter().zip(ngoai).map(|(k, n)| (*k, V::So(n))).collect())));
    cap.push(("con", V::So(con)));
    let tong_cong = d(cap);
    let mut bang_phu = Vec::new();
    for b in &nd.bang_phu {
        let cot = b
            .cot
            .iter()
            .enumerate()
            .map(|(j, x)| d(vec![("khoa", V::Chu(format!("c{j}"))), ("nhan", V::Chu(x.clone()))]))
            .collect();
        let dong = b
            .dong
            .iter()
            .map(|r| {
                let mut t = Tu::default();
                for (j, x) in r.iter().enumerate() {
                    loi::ui_core::o::dat(&mut t, &format!("c{j}"), x.as_str());
                }
                V::Tu(t)
            })
            .collect();
        bang_phu.push(d(vec![
            ("ten", V::Chu(viet_hoa_dau(&b.ten)?)),
            ("chu_thich", V::Chu(b.chu_thich.clone())),
            ("cot", V::Ds(cot)),
            ("dong", V::Ds(dong)),
        ]));
    }
    let chua = !nd.thon.iter().any(|t| t.dong.iter().any(|x| x.may[0] != 0));
    Ok(d(vec![
        ("ky", V::Chu(nd.ky.clone())),
        ("tong_hop", V::Ds(tong_hop)),
        ("tong_cong", tong_cong),
        ("thon", V::Ds(thon)),
        ("ghi_chu", V::Chu(nd.ghi_chu.clone())),
        ("bang_phu", V::Ds(bang_phu)),
        ("chua_cap_nhat", V::Dung(chua)),
    ]))
}

/// `tien_trinh.format_local_time(moment, fmt)` cho mốc giờ không múi: 'YYYY-MM-DD' hay 'YYYY-MM-DDTHH:MM:SS' (thêm phần giây lẻ); trống → ''. Dạng
/// khác (có múi — đổi theo giờ máy chủ, dạng ISO lạ fromisoformat còn nhận) → nhường.
fn gio_may(v: Option<&J>, co_gio: bool) -> Kq<String> {
    let s = match v {
        None | Some(J::Rong) => return Ok(String::new()),
        Some(J::Chu(s)) => s.as_ref(),
        Some(_) => return nhuong("mốc giờ không phải chữ"),
    };
    if s.is_empty() {
        return Ok(String::new());
    }
    let b = s.as_bytes();
    let so = |a: usize, z: usize| -> Option<u32> {
        let t = s.get(a..z)?;
        t.bytes().all(|c| c.is_ascii_digit()).then(|| t.parse().ok()).flatten()
    };
    let ngay = (b.len() >= 10 && b.get(4) == Some(&b'-') && b.get(7) == Some(&b'-'))
        .then(|| Some((so(0, 4)?, so(5, 7)?, so(8, 10)?)))
        .flatten();
    let Some((nam, thang, ngay)) = ngay else {
        return nhuong("mốc giờ dạng lạ");
    };
    let (gio, phut) = if b.len() == 10 {
        (0, 0)
    } else {
        let giay_le = s
            .get(19..)
            .is_some_and(|x| x.is_empty() || (x.len() == 7 && x.starts_with('.') && x[1..].bytes().all(|c| c.is_ascii_digit())));
        let dung = b.len() >= 19 && b.get(10) == Some(&b'T') && b.get(13) == Some(&b':') && b.get(16) == Some(&b':') && giay_le;
        match (dung, so(11, 13), so(14, 16), so(17, 19)) {
            (true, Some(h), Some(m), Some(g)) if h < 24 && m < 60 && g < 60 => (h, m),
            _ => return nhuong("mốc giờ dạng lạ"),
        }
    };
    if loi::ngay::Ngay::moi(nam.into(), thang.into(), ngay.into()).is_none_or(|n| n.nam < 1000) {
        return nhuong("ngày không hợp lệ");
    }
    Ok(if co_gio {
        format!("{ngay:02}/{thang:02}/{nam:04} {gio:02}:{phut:02}")
    } else {
        format!("{ngay:02}/{thang:02}/{nam:04}")
    })
}

/// `list(x or [])` của danh sách chữ; dạng khác → nhường.
fn ds_chu(v: Option<&J>) -> Kq<Vec<V>> {
    match v {
        None | Some(J::Rong) => Ok(Vec::new()),
        Some(J::Ds(d)) => d
            .iter()
            .map(|x| match x {
                J::Chu(s) => Ok(V::Chu(s.to_string())),
                _ => nhuong("danh sách không phải chữ"),
            })
            .collect(),
        Some(_) => nhuong("không phải danh sách"),
    }
}

/// `tt.get(k, '')` của chữ.
fn chu_hoac(v: Option<&J>) -> Kq<V> {
    match v {
        None => Ok(V::Chu(String::new())),
        Some(J::Chu(s)) => Ok(V::Chu(s.to_string())),
        Some(_) => nhuong("không phải chữ"),
    }
}

/// `tien_do_hien.tom_tat_bao_cao_ngay(tt)`.
pub fn tom_tat(tt: &J) -> Kq<V> {
    let tinh_lai = match tt.lay("tinh_lai") {
        None | Some(J::Rong) => None,
        Some(J::Tu(t)) if t.is_empty() => None,
        Some(x @ J::Tu(_)) => Some(x),
        Some(_) => return nhuong("tinh_lai dạng lạ"),
    };
    let (engine, loi) = match tinh_lai {
        None => (false, Vec::new()),
        Some(t) => {
            let engine = match t.lay("engine") {
                None | Some(J::Rong) => false,
                Some(J::Chu(s)) => !s.is_empty(),
                Some(_) => return nhuong("engine dạng lạ"),
            };
            (engine, ds_chu(t.lay("loi"))?)
        }
    };
    let loi: Vec<V> = loi.into_iter().take(5).collect();
    let (ct, kt) = if engine { (loi, Vec::new()) } else { (Vec::new(), loi) };
    Ok(d(vec![
        ("luc", V::Chu(gio_may(tt.lay("luc"), true)?)),
        ("ngay", V::Chu(gio_may(tt.lay("ngay"), false)?)),
        ("may", chu_hoac(tt.lay("may"))?),
        ("email", chu_hoac(tt.lay("email"))?),
        ("bo_qua", V::Ds(ds_chu(tt.lay("bo_qua"))?)),
        ("canh_bao", V::Ds(ds_chu(tt.lay("canh_bao"))?)),
        ("cong_thuc_loi", V::Ds(ct)),
        ("khong_tinh_thu", V::Ds(kt)),
    ]))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn gio_may_nhu_python() {
        let c = |s: &str| J::Chu(s.into());
        assert_eq!(gio_may(Some(&c("2026-11-25T09:05:07")), true).unwrap(), "25/11/2026 09:05");
        assert_eq!(gio_may(Some(&c("2026-11-25T09:05:07.123456")), true).unwrap(), "25/11/2026 09:05");
        assert_eq!(gio_may(Some(&c("2026-11-25")), false).unwrap(), "25/11/2026");
        assert_eq!(gio_may(Some(&c("2026-11-25")), true).unwrap(), "25/11/2026 00:00");
        assert_eq!(gio_may(None, true).unwrap(), "");
        assert_eq!(gio_may(Some(&c("")), true).unwrap(), "");
        for s in [
            "2026-11-25T09:05:07+07:00",
            "2026-11-25T09:05:07Z",
            "2026-02-30",
            "x",
            "2026-11-25 09:05:07",
        ] {
            assert!(gio_may(Some(&c(s)), true).is_err(), "{s}");
        }
    }

    #[test]
    fn viet_hoa_dau_nhu_capitalize() {
        assert_eq!(viet_hoa_dau("TỜ BẢN ĐỒ THÔN CŨ").unwrap(), "Tờ bản đồ thôn cũ");
        assert_eq!(viet_hoa_dau("QUY ĐỔI TỜ BẢN ĐỒ").unwrap(), "Quy đổi tờ bản đồ");
        assert_eq!(viet_hoa_dau("").unwrap(), "");
    }
}
