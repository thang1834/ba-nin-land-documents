//! Phần kiểm thuần của trang Quản trị địa bàn (ui/core/quan_tri_dia_ban.py — dùng chung máy chủ giao diện trên máy và máy chủ trung tâm):
//! tên gõ, bảng thôn, bảng tờ, ghi chú tờ, Địa chỉ 2 cấp kèm hộp Sửa xã. Cùng quy tắc, cùng câu báo. Phần đọc / ghi file ở lại Python.
//!
//! Tham số là dạng đã gỡ khỏi JSON: {thôn: [tờ]} là danh sách cặp giữ thứ tự như dict của Python.

use std::collections::HashSet;

use crate::chu::{chuan_hoa_ten, chuan_tdp, loi_don_vi, nfc, ten_don_vi};
use crate::loi::{Kq, Loi, khong_chac};
use crate::py;
use crate::quy_doi::Bang;
use crate::to::{chuan_to, chuoi_day_to, doc_day_to};

pub const KY_TU_TEN: &str = " .,-()";
pub const CAU_TEN_SAI: &str = "Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )";
/// config.CAP_TINH / CAP_XA
pub const CAP_TINH: [&str; 2] = ["Thành phố", "Tỉnh"];
pub const CAP_XA: [&str; 3] = ["Xã", "Phường", "Đặc khu"];

/// {khóa: giá trị} giữ thứ tự chèn như dict của Python.
pub type Cap<V> = Vec<(String, V)>;

fn dat<V>(ds: &mut Cap<V>, k: &str, v: V) {
    match ds.iter_mut().find(|(x, _)| x == k) {
        Some(x) => x.1 = v,
        None => ds.push((k.to_string(), v)),
    }
}

fn lay_hay_them<'a, V: Default>(ds: &'a mut Cap<V>, k: &str) -> &'a mut V {
    let i = match ds.iter().position(|(x, _)| x == k) {
        Some(i) => i,
        None => {
            ds.push((k.to_string(), V::default()));
            ds.len() - 1
        }
    };
    &mut ds[i].1
}

/// `config._cap_dau`: chữ cấp đứng đầu chuỗi; không có → ''.
pub fn cap_dau(chu: &str, cac_cap: &[&'static str]) -> &'static str {
    let t = py::noi_tu(&nfc(chu)).to_lowercase();
    cac_cap
        .iter()
        .find(|c| t.starts_with(&format!("{} ", c.to_lowercase())))
        .copied()
        .unwrap_or_default()
}

/// `str.isalnum()` của một ký tự.
fn la_chu_so(c: char) -> bool {
    c != '_' && py::la_tu(c)
}

/// `ten_go`: tên gõ → (NFC gọn dấu cách, hợp lệ?).
pub fn ten_go(s: &str) -> (String, bool) {
    let s = py::noi_tu(&nfc(s));
    let ok = s.chars().all(|c| la_chu_so(c) || KY_TU_TEN.contains(c));
    (s, ok)
}

/// `paths.sap_xep_to` / `_khoa_to`: (không phải số, số, chữ).
fn khoa_to(t: &str) -> Kq<(bool, i64, String)> {
    if py::isdigit(t) {
        match py::so_nguyen(t) {
            Some(n) => Ok((false, n, t.to_string())),
            None => khong_chac("số tờ quá dài"),
        }
    } else {
        Ok((true, 0, t.to_string()))
    }
}

/// `sorted(ds, key=_khoa_to)` (bang_to, to_thon_tu_bang). Khác `paths.sap_xep_to` (khóa hai phần) ở hai tờ cùng số khác chữ ('01', '1'):
/// ở đây xếp theo chữ, paths giữ thứ tự vào — chỗ cần đúng paths (ô Tờ chọn) dùng bản nhường của máy chủ.
pub fn sap_xep_to(ds: impl IntoIterator<Item = String>) -> Kq<Vec<String>> {
    let mut k = ds.into_iter().map(|t| khoa_to(&t)).collect::<Kq<Vec<_>>>()?;
    k.sort();
    Ok(k.into_iter().map(|x| x.2).collect())
}

/// {chuan_to(tờ): [thôn]} theo thứ tự gặp.
fn thon_theo_to(to_thon: &[(String, Vec<String>)]) -> Cap<Vec<String>> {
    let mut cua: Cap<Vec<String>> = Vec::new();
    for (thon, ds) in to_thon {
        for t in ds {
            lay_hay_them(&mut cua, &chuan_to(t)).push(thon.clone());
        }
    }
    cua
}

/// `ghi_chu_to`: tờ gán cho nhiều thôn, tờ đã đọc chưa gán thôn nào. `thon`: chữ thôn theo cấp (`thon::chu_thon`).
pub fn ghi_chu_to(to_thon: &[(String, Vec<String>)], to_da_doc: &[String], thon: &str) -> Kq<Vec<String>> {
    let cua = thon_theo_to(to_thon);
    let chung: Vec<&(String, Vec<String>)> = cua.iter().filter(|(_, ds)| ds.len() > 1).collect();
    let mut chua: Vec<String> = Vec::new();
    for t in to_da_doc.iter().map(|x| chuan_to(x)) {
        if !chua.contains(&t) {
            chua.push(t);
        }
    }
    chua.retain(|t| !t.is_empty() && !cua.iter().any(|(k, _)| k == t));
    let mut ra = Vec::new();
    if !chung.is_empty() {
        let mut khoa = chung.iter().map(|(t, ds)| Ok((khoa_to(t)?, ds))).collect::<Kq<Vec<_>>>()?;
        khoa.sort_by(|a, b| a.0.cmp(&b.0));
        let phan: Vec<String> = khoa.iter().map(|(k, ds)| format!("{} ({})", k.2, ds.join(", "))).collect();
        ra.push(format!(
            "{} tờ gán cho nhiều {thon} (thửa của tờ tính cho mọi {thon} có tờ đó): {}",
            chung.len(),
            phan.join("; ")
        ));
    }
    if !chua.is_empty() {
        ra.push(format!(
            "{} tờ đã đọc bản đồ chưa gán {thon} nào (thửa của tờ không về {thon} nào): {}",
            chua.len(),
            chuoi_day_to(&chua)?
        ));
    }
    Ok(ra)
}

/// `nguon_to`: tờ BĐĐC `to` là tờ nào trên GCN cũ theo bảng quy đổi (chỉ khoảng có số cộng khác 0).
pub fn nguon_to(bang: Option<&Bang>, to: &str) -> Kq<Vec<String>> {
    let Some(bang) = bang else { return Ok(Vec::new()) };
    if !py::isdigit(to) {
        return Ok(Vec::new());
    }
    let Some(so) = py::so_nguyen(to) else {
        return khong_chac("số tờ quá dài");
    };
    let cac = if bang.xa_cu.is_empty() { &bang.mac_dinh } else { &bang.xa_cu };
    let mut ra = Vec::new();
    for m in cac {
        let Some(cu) = so.checked_sub(m.cong) else {
            return khong_chac("số tờ quá dài");
        };
        if m.cong != 0 && m.to_tu <= cu && cu <= m.to_den {
            ra.push(if m.ten.is_empty() {
                cu.to_string()
            } else {
                format!("{} {cu}", m.ten)
            });
        }
    }
    Ok(ra)
}

/// Một dòng của bảng tờ.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DongTo {
    pub to: String,
    pub thon: Vec<String>,
    pub bo: Vec<String>,
    pub tu: Vec<String>,
}

/// `bang_to`: mỗi tờ (đã đọc hoặc đã gán thôn) một dòng, xếp theo số tờ.
pub fn bang_to(to_thon: &[(String, Vec<String>)], to_theo_bo: &[(String, Vec<String>)], bang: Option<&Bang>) -> Kq<Vec<DongTo>> {
    let cua = thon_theo_to(to_thon);
    let bo = thon_theo_to(to_theo_bo);
    let mut tat_ca: HashSet<String> = cua.iter().chain(bo.iter()).map(|(t, _)| t.clone()).collect();
    tat_ca.remove("");
    let lay = |ds: &Cap<Vec<String>>, t: &str| ds.iter().find(|(k, _)| k == t).map(|(_, v)| v.clone()).unwrap_or_default();
    sap_xep_to(tat_ca)?
        .into_iter()
        .map(|t| {
            Ok(DongTo {
                thon: lay(&cua, &t),
                bo: lay(&bo, &t),
                tu: nguon_to(bang, &t)?,
                to: t,
            })
        })
        .collect()
}

/// Lỗi người dùng (ValueError) thành câu; lỗi khác giữ nguyên để nhường.
fn cau_loi<T>(kq: Kq<T>) -> Kq<Result<T, String>> {
    match kq {
        Ok(v) => Ok(Ok(v)),
        Err(Loi::GiaTri(c)) => Ok(Err(c)),
        Err(e) => Err(e),
    }
}

/// `config.doc_day_to(list)`: danh sách đọc như chuỗi nối bằng ", ".
pub fn doc_day_ds(ds: &[String]) -> Kq<Vec<String>> {
    doc_day_to(&ds.join(", "))
}

/// `to_thon_tu_bang`: bảng tờ người sửa [(tờ hoặc dãy, [thôn])] → ({thôn: [tờ]}, [lỗi]). Có lỗi → rỗng.
pub fn to_thon_tu_bang(dong: &[(String, Vec<String>)], ds_thon: &[String], thon_chu: &str) -> Kq<(Cap<Vec<String>>, Vec<String>)> {
    let mut theo: Cap<String> = Vec::new();
    for t in ds_thon {
        dat(&mut theo, &chuan_tdp(t), t.clone());
    }
    let (mut loi, mut cua): (Vec<String>, Cap<HashSet<String>>) = (Vec::new(), Vec::new());
    for (to, thon) in dong {
        let ds_to = match cau_loi(doc_day_to(to))? {
            Ok(v) => v,
            Err(e) => {
                loi.push(format!("Tờ \"{to}\": {e}"));
                continue;
            }
        };
        for x in thon {
            let k = chuan_tdp(&ten_don_vi(x));
            let Some((_, ten)) = theo.iter().find(|(t, _)| *t == k) else {
                loi.push(format!("Tờ {to}: không có {thon_chu} \"{x}\" trong danh sách {thon_chu}"));
                continue;
            };
            lay_hay_them(&mut cua, ten).extend(ds_to.iter().cloned());
        }
    }
    if !loi.is_empty() {
        return Ok((Vec::new(), loi));
    }
    let mut ra = Vec::new();
    for t in ds_thon {
        if let Some((_, s)) = cua.iter().find(|(k, _)| k == t) {
            ra.push((t.clone(), sap_xep_to(s.iter().cloned())?));
        }
    }
    Ok((ra, loi))
}

/// Tên gợi ý cho hộp thêm thôn trên máy chủ trung tâm (routers/quan_tri_dia_ban._village_suggestions — như `goi_y_thon`): đơn vị đã có hồ sơ quét,
/// xếp theo tên (sorted), bỏ tên đã có trong ds_thon / trùng nhau (so chuan_tdp), tên trùng thư mục xã và tên không dùng được làm đơn vị.
/// Đơn vị bắt đầu bằng '_' vẫn nhận (bản Python không bỏ như thư mục `_…` trên máy).
pub fn goi_y<'a>(ma_dia_ban: &str, don_vi: impl IntoIterator<Item = &'a str>, ds_thon: &[String]) -> Vec<String> {
    let xa = ma_dia_ban.rsplit('/').next().unwrap_or_default();
    let mut da: HashSet<String> = ds_thon.iter().map(|t| chuan_tdp(t)).collect();
    let mut ten: Vec<&str> = don_vi.into_iter().collect();
    ten.sort_unstable();
    let mut ra = Vec::new();
    for t in ten {
        let t = ten_don_vi(t);
        if !t.is_empty() && loi_don_vi(&t).is_empty() && chuan_hoa_ten(&t) != xa && da.insert(chuan_tdp(&t)) {
            ra.push(t);
        }
    }
    ra
}

/// `cap_doi`: các cặp (thôn cũ, thôn mới) của "thon_doi".
pub fn cap_doi(thon_doi: &[(String, Vec<String>)]) -> Vec<(String, String)> {
    thon_doi
        .iter()
        .flat_map(|(k, ds)| ds.iter().map(move |m| (k.clone(), m.clone())))
        .collect()
}

/// Một dòng của bảng thôn gửi lên (DongThon).
#[derive(Debug, Clone, Default)]
pub struct DongThon {
    pub ten: String,
    pub to_ban_do: Vec<String>,
    /// [(tên thôn cũ, [tờ])]; None = không gửi
    pub thon_cu: Option<Vec<(String, Vec<String>)>>,
    pub ten_cu: Option<Vec<String>>,
}

/// `thon_doi_moi`: "thon_doi" mới theo cột Tên thôn cũ trong địa chỉ. dc_co: xã đã khai Địa chỉ 2 cấp (dict khác rỗng).
pub fn thon_doi_moi(
    dong: &[DongThon],
    goc: &[String],
    dc_co: bool,
    thon_doi: &[(String, Vec<String>)],
) -> (Option<Cap<Vec<String>>>, Vec<String>) {
    if !dong.iter().any(|d| d.ten_cu.is_some()) {
        return (None, Vec::new());
    }
    let co: HashSet<String> = goc.iter().map(|t| chuan_tdp(t)).collect();
    let cu = cap_doi(thon_doi);
    let mut cap: Vec<(String, String)> = cu.iter().filter(|(_, m)| !co.contains(&chuan_tdp(m))).cloned().collect();
    for d in dong {
        let t = ten_don_vi(&d.ten);
        if !t.is_empty() {
            for k in d.ten_cu.iter().flatten() {
                let k = ten_don_vi(k);
                if !k.is_empty() {
                    cap.push((k, t.clone()));
                }
            }
        }
    }
    let khoa = |ds: &[(String, String)]| -> HashSet<(String, String)> { ds.iter().map(|(k, m)| (chuan_tdp(k), chuan_tdp(m))).collect() };
    if khoa(&cap) == khoa(&cu) {
        return (None, Vec::new());
    }
    if !dc_co {
        let cau = "Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.";
        return (None, vec![cau.to_string()]);
    }
    let mut doi: Cap<Vec<String>> = Vec::new();
    for (k, m) in cap {
        lay_hay_them(&mut doi, &k).push(m);
    }
    (Some(doi), Vec::new())
}

/// Kết quả `kiem_thon`.
#[derive(Debug, Default)]
pub struct KiemThon {
    pub ten: Vec<String>,
    pub to_moi: Cap<Vec<String>>,
    pub loi: Vec<String>,
    pub trung: Vec<String>,
    pub canh_bao: Vec<String>,
    /// {thôn: {thôn cũ: [tờ]}}; None khi không dòng nào gửi 'thon_cu'
    pub cu_moi: Option<Cap<Cap<Vec<String>>>>,
}

/// `kiem_thon`. ten_them: tên của `than.them` đã qua chon_them (tên máy chủ giữ); so_ho_so(thôn): số hồ sơ của thôn đang có.
pub fn kiem_thon(
    dong: &[DongThon],
    ten_them: &[String],
    ds_thon: &[String],
    so_ho_so: impl Fn(&str) -> i64,
    thon_chu: &str,
) -> Kq<KiemThon> {
    let mut k = KiemThon::default();
    let mut loi_to = Vec::new();
    let mut cu_moi: Cap<Cap<Vec<String>>> = Vec::new();
    let co_cu = dong.iter().any(|d| d.thon_cu.is_some());
    for d in dong {
        if py::cat(&d.ten).is_empty() {
            continue;
        }
        let t = ten_don_vi(&d.ten);
        k.ten.push(t.clone());
        match cau_loi(doc_day_ds(&d.to_ban_do))? {
            Ok(ds) => dat(&mut k.to_moi, &t, ds),
            Err(e) => loi_to.push(format!("\"{t}\" — Tờ bản đồ: {e}")),
        }
        for (ten_cu, to) in d.thon_cu.iter().flatten() {
            let tc = ten_don_vi(ten_cu);
            if tc.is_empty() {
                if !to.is_empty() {
                    loi_to.push(format!("\"{t}\" — Thôn cũ: có tờ mà chưa có tên thôn cũ"));
                }
                continue;
            }
            match cau_loi(doc_day_ds(to))? {
                Ok(ds) => dat(lay_hay_them(&mut cu_moi, &t), &tc, ds),
                Err(e) => loi_to.push(format!("\"{t}\" — Thôn cũ \"{tc}\": {e}")),
            }
        }
    }
    k.ten.extend(ten_them.iter().cloned());
    for t in &k.ten {
        let e = loi_don_vi(t);
        if !e.is_empty() {
            k.loi.push(format!("\"{t}\": {e}"));
        }
    }
    k.loi.extend(loi_to);
    let con: HashSet<String> = k.ten.iter().map(|t| chuan_tdp(t)).collect();
    let mut da = HashSet::new();
    for t in &k.ten {
        if !da.insert(chuan_tdp(t)) && !k.trung.contains(t) {
            k.trung.push(t.clone());
        }
    }
    if !k.trung.is_empty() {
        k.canh_bao.push(format!("Trùng tên (chỉ giữ một): {}", k.trung.join(", ")));
    }
    for t in ds_thon {
        let n = so_ho_so(t);
        if !con.contains(&chuan_tdp(t)) && n != 0 {
            k.canh_bao.push(format!(
                "Bỏ / đổi tên \"{t}\": {n} hồ sơ trong `dau_vao/ho_so_quet/{t}/` và phiên OCR của {thon_chu} vẫn giữ nguyên, chỉ không còn trong ô Thôn / TDP."
            ));
        }
    }
    k.cu_moi = co_cu.then_some(cu_moi);
    Ok(k)
}

/// Địa chỉ 2 cấp đang có của xã (dạng đã gỡ): các khóa có mặt.
#[derive(Debug, Clone, Default)]
pub struct DiaChi {
    pub xa_moi: Option<String>,
    pub tinh_moi: Option<String>,
    pub xa_cu: Option<Vec<String>>,
}

/// Địa chỉ 2 cấp ghi kèm hộp Sửa xã (`dia_chi_xa`) — phần thon_doi người gọi giữ nguyên.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DiaChiXa {
    pub xa_moi: String,
    pub tinh_moi: String,
    pub xa_cu: Vec<String>,
}

/// `dia_chi_xa`: → Ok(None) khi xã chưa khai và hộp không chọn cấp; lỗi người dùng (ô cap_xa) là Loi::GiaTri.
pub fn dia_chi_xa(
    c: &DiaChi,
    ten: &str,
    tinh: &str,
    cap: &str,
    xa_cu: Option<Vec<String>>,
    cap_tinh_rieng: &str,
    cap_tinh_khac: &str,
) -> Kq<Option<DiaChiXa>> {
    let cap = py::cat(cap);
    if !cap.is_empty() && !CAP_XA.contains(&cap) {
        return Err(Loi::GiaTri(format!("Cấp xã phải là một trong: {}", CAP_XA.join(", "))));
    }
    let cap = if cap.is_empty() {
        cap_dau(c.xa_moi.as_deref().unwrap_or_default(), &CAP_XA)
    } else {
        cap
    };
    let xa_cu = xa_cu.unwrap_or_else(|| c.xa_cu.clone().unwrap_or_default());
    if cap.is_empty() {
        if !xa_cu.is_empty() {
            return Err(Loi::GiaTri(
                "Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.".to_string(),
            ));
        }
        return Ok(None);
    }
    let cap_tinh = [
        cap_tinh_rieng,
        cap_dau(c.tinh_moi.as_deref().unwrap_or_default(), &CAP_TINH),
        cap_tinh_khac,
    ]
    .into_iter()
    .find(|x| !x.is_empty())
    .unwrap_or_default();
    if cap_tinh.is_empty() {
        return Err(Loi::GiaTri(
            "Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.".to_string(),
        ));
    }
    let xa = if cap_dau(ten, &CAP_XA) == cap {
        ten.to_string()
    } else {
        format!("{cap} {ten}")
    };
    Ok(Some(DiaChiXa {
        xa_moi: xa,
        tinh_moi: format!("{cap_tinh} {tinh}"),
        xa_cu,
    }))
}

#[cfg(test)]
mod test {
    use super::*;
    use crate::quy_doi::Muc;

    fn v(ds: &[&str]) -> Vec<String> {
        ds.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn ten_go_nhu_python() {
        assert_eq!(ten_go("  Bắc   Ninh (1) "), ("Bắc Ninh (1)".to_string(), true));
        assert!(!ten_go("a_b").1);
        assert!(!ten_go("x/y").1);
        assert_eq!(ten_go(""), (String::new(), true));
    }

    #[test]
    fn ghi_chu_to_chung_va_chua_gan() {
        let to = vec![("A".to_string(), v(&["01", "2", "10"])), ("B".to_string(), v(&["1", "10"]))];
        assert_eq!(
            ghi_chu_to(&to, &v(&["2", "3", "4", "x", ""]), "thôn").unwrap(),
            v(&[
                "2 tờ gán cho nhiều thôn (thửa của tờ tính cho mọi thôn có tờ đó): 1 (A, B); 10 (A, B)",
                "3 tờ đã đọc bản đồ chưa gán thôn nào (thửa của tờ không về thôn nào): 3-4, x"
            ])
        );
        assert!(ghi_chu_to(&[], &[], "thôn").unwrap().is_empty());
    }

    #[test]
    fn nguon_va_bang_to() {
        let m = |ten: &str, tu, den, cong| Muc {
            ten: ten.into(),
            to_tu: tu,
            to_den: den,
            cong,
        };
        let bang = Bang {
            mac_dinh: vec![m("", 1, 10, 100)],
            xa_cu: vec![m("Vũ Xá", 1, 5, 50), m("Đan Hội", 1, 5, 0)],
            ..Bang::default()
        };
        assert_eq!(nguon_to(Some(&bang), "52").unwrap(), v(&["Vũ Xá 2"]));
        assert_eq!(nguon_to(Some(&bang), "2").unwrap(), Vec::<String>::new());
        let chung = Bang {
            mac_dinh: vec![m("", 1, 10, 100)],
            ..Bang::default()
        };
        assert_eq!(nguon_to(Some(&chung), "105").unwrap(), v(&["5"]));
        let dong = bang_to(
            &[("A".to_string(), v(&["3", "105"]))],
            &[("Bộ 1".to_string(), v(&["105", "x"]))],
            Some(&chung),
        )
        .unwrap();
        assert_eq!(dong.iter().map(|d| d.to.as_str()).collect::<Vec<_>>(), ["3", "105", "x"]);
        assert_eq!(dong[1].tu, v(&["5"]));
        assert_eq!(dong[1].bo, v(&["Bộ 1"]));
    }

    #[test]
    fn goi_y_xep_theo_ten_bo_da_co_va_ten_xa() {
        let dv = ["Gamma", "_x", "Cẩm Lý", "alpha  ", "Alpha", "Con", " "];
        assert_eq!(goi_y("bac_ninh/cam_ly", dv, &v(&["Beta"])), ["Alpha", "Gamma", "_x"]);
        assert_eq!(goi_y("bac_ninh/cam_ly", dv, &v(&["ALPHA"])), ["Gamma", "_x"]);
    }

    #[test]
    fn to_thon_tu_bang_gop_va_loi() {
        let ds = v(&["Alpha", "Beta"]);
        let (moi, loi) = to_thon_tu_bang(&[("10-12".into(), v(&["alpha"])), ("2".into(), v(&["Alpha", "Beta"]))], &ds, "thôn").unwrap();
        assert!(loi.is_empty());
        assert_eq!(
            moi,
            vec![("Alpha".to_string(), v(&["2", "10", "11", "12"])), ("Beta".to_string(), v(&["2"]))]
        );
        let (moi, loi) = to_thon_tu_bang(&[("5-1".into(), v(&["Alpha"])), ("3".into(), v(&["Gamma"]))], &ds, "TDP").unwrap();
        assert!(moi.is_empty());
        assert_eq!(
            loi,
            v(&[
                "Tờ \"5-1\": dãy \"5-1\" không hợp lệ",
                "Tờ 3: không có TDP \"Gamma\" trong danh sách TDP"
            ])
        );
    }

    #[test]
    fn thon_doi_va_kiem_thon() {
        let dong = vec![
            DongThon {
                ten: "Alpha".into(),
                to_ban_do: v(&["1", "x-y"]),
                thon_cu: Some(vec![("".into(), v(&["1"])), ("Cũ".into(), v(&["2"]))]),
                ten_cu: Some(v(&["Triệu"])),
            },
            DongThon {
                ten: " alpha ".into(),
                ..DongThon::default()
            },
        ];
        let (doi, loi) = thon_doi_moi(&dong, &v(&["Alpha"]), true, &[("Bưởi".into(), v(&["An Đức"]))]);
        assert!(loi.is_empty());
        assert_eq!(
            doi,
            Some(vec![("Bưởi".to_string(), v(&["An Đức"])), ("Triệu".to_string(), v(&["Alpha"]))])
        );
        let (doi, loi) = thon_doi_moi(&dong, &[], false, &[]);
        assert!(doi.is_none() && loi.len() == 1);
        let k = kiem_thon(
            &dong,
            &v(&["Gợi Ý"]),
            &v(&["Alpha", "Beta"]),
            |t| if t == "Beta" { 3 } else { 0 },
            "thôn",
        )
        .unwrap();
        assert_eq!(k.ten, v(&["Alpha", "alpha", "Gợi Ý"]));
        assert_eq!(k.trung, v(&["alpha"]));
        assert_eq!(
            k.loi,
            v(&[
                "\"Alpha\" — Tờ bản đồ: \"x-y\" không phải số tờ (ghi 232, 234-236)",
                "\"Alpha\" — Thôn cũ: có tờ mà chưa có tên thôn cũ"
            ])
        );
        assert_eq!(k.canh_bao.len(), 2);
        assert_eq!(k.cu_moi, Some(vec![("Alpha".to_string(), vec![("Cũ".to_string(), v(&["2"]))])]));
    }

    #[test]
    fn dia_chi_xa_nhu_python() {
        let c = DiaChi::default();
        assert_eq!(dia_chi_xa(&c, "A", "B", "", None, "", "").unwrap(), None);
        assert!(dia_chi_xa(&c, "A", "B", "", Some(v(&["X"])), "", "").is_err());
        assert!(dia_chi_xa(&c, "A", "B", "Huyện", None, "", "").is_err());
        assert!(dia_chi_xa(&c, "A", "B", "Xã", None, "", "").is_err());
        let r = dia_chi_xa(&c, "Phường P", "Bắc Ninh", "Phường", None, "Tỉnh", "").unwrap().unwrap();
        assert_eq!((r.xa_moi.as_str(), r.tinh_moi.as_str()), ("Phường P", "Tỉnh Bắc Ninh"));
        let c = DiaChi {
            xa_moi: Some("Xã Cẩm Lý".into()),
            tinh_moi: Some("Thành phố Bắc Ninh".into()),
            xa_cu: Some(v(&["Vũ Xá"])),
        };
        let r = dia_chi_xa(&c, "Cẩm Lý", "Bắc Ninh", "", None, "", "").unwrap().unwrap();
        assert_eq!(
            (r.xa_moi.as_str(), r.tinh_moi.as_str(), r.xa_cu.clone()),
            ("Xã Cẩm Lý", "Thành phố Bắc Ninh", v(&["Vũ Xá"]))
        );
    }
}
