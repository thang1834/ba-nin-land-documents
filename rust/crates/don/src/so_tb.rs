//! Sổ số thông báo và dữ liệu của từng thông báo (scripts/thong_bao_kq.py): đọc sổ, cấp số, lấy ô từ đơn đã lưu hay dòng báo cáo.

use std::sync::LazyLock;

use docx::khong_chac;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::{Kq, Loi, ma, py};
use regex::Regex;

use crate::chu::{DAT_O, ngay_chu};
use crate::json;
use crate::so_dt::mau;

pub const HAN_NONG_NGHIEP: &str = "15/10/2063";
const TIEN_TO_BAO_CAO: &str = "BaoCao_ThuThap_OCR_";
const TIEN_TO: &str = "ThongBao_KetQua_";
/// Ba mẫu đơn (don_dang_ky.MAU).
const MAU: [&str; 3] = ["dat_o", "nn1", "nnN"];
/// Ô I của người đã chết (validate.I_CHET).
const I_CHET: &str = "Chết";

/// Tra mã loại đất của (tờ, thửa) trong danh sách Bước 1; '' khi không có. Chỉ gọi khi cả hai có chữ.
pub type Tra<'a> = &'a dyn Fn(&str, &str) -> Kq<String>;

/// `type(v).__name__`
fn ten_kieu(v: &V) -> &'static str {
    match v.that() {
        V::Rong => "NoneType",
        V::Dung(_) => "bool",
        V::So(_) => "int",
        V::Thuc(_) => "float",
        V::Chu(_) => "str",
        V::Ds(_) => "list",
        V::Bo(_) => "tuple",
        V::Tu(_) | V::Chung(_) => "dict",
        V::Ngay(_) => "datetime.date",
    }
}

/// `doc_so(p)`: nội dung file sổ (None = chưa có file) → các mục. Sai cấu trúc → ValueError cùng câu; JSON hỏng → KhongChac (câu của
/// json Python không làm trùng).
pub fn doc_so(ten_file: &str, van_ban: Option<&str>) -> Kq<Vec<Tu>> {
    let Some(s) = van_ban else { return Ok(Vec::new()) };
    let loi = |kieu: &str, cau: &str| {
        Err(Loi::GiaTri(format!(
            "Không đọc được sổ số thông báo {ten_file} ({kieu}: {cau}) — sửa hoặc đổi tên file đó \
             (đổi tên thì số đếm lại từ 1, xem số đã cấp trong file cũ để nhập ô Số bắt đầu)"
        )))
    };
    let Some(goc) = json::doc(s)? else {
        return khong_chac("sổ số không phải JSON");
    };
    let V::Tu(t) = &goc else {
        return loi("AttributeError", &format!("'{}' object has no attribute 'get'", ten_kieu(&goc)));
    };
    let Some(V::Ds(cap)) = t.lay("cap") else {
        return loi("ValueError", "thiếu danh sách \"cap\"");
    };
    let mut ra = Vec::new();
    for c in cap {
        let V::Tu(c) = c else { continue };
        let nguyen = |k: &str| match c.lay(k) {
            Some(V::So(_)) => Ok(true),
            Some(V::Dung(_)) => khong_chac("số thông báo kiểu bool"),
            _ => Ok(false),
        };
        if nguyen("so")? && nguyen("nam")? {
            ra.push(c.clone());
        }
    }
    Ok(ra)
}

fn so(c: &Tu, k: &str) -> Kq<i64> {
    match c.lay(k) {
        Some(V::So(n)) => Ok(*n),
        _ => khong_chac("mục sổ thiếu số / năm"),
    }
}

fn ma_muc(c: &Tu) -> Kq<String> {
    match c.lay("ma").filter(|v| v.co()) {
        None => Ok(ma::khoa_ma_ho_so("")),
        Some(v) => v.chu().map(ma::khoa_ma_ho_so).ok_or(Loi::KhongChac("mã hồ sơ không phải chuỗi")),
    }
}

/// Kết quả cấp số.
#[derive(Debug, Default)]
pub struct Cap {
    /// (mã, mục sổ, mới cấp) theo thứ tự hồ sơ
    pub muc: Vec<(String, Tu, bool)>,
    pub bo_qua: Vec<i64>,
}

impl Cap {
    pub fn cua(&self, ma: &str) -> Option<&(String, Tu, bool)> {
        self.muc.iter().rev().find(|x| x.0 == ma)
    }
}

/// `cap_so`: hồ sơ đã có trong sổ giữ số + ngày cũ; mới thì số kế tiếp của năm, bỏ qua số đã cấp.
pub fn cap_so(so_ds: &[Tu], cac_ma: &[String], ngay: Ngay, so_dau: Option<i64>) -> Kq<Cap> {
    let mut dung = Vec::new();
    for c in so_ds {
        if so(c, "nam")? == i64::from(ngay.nam) {
            dung.push(so(c, "so")?);
        }
    }
    let mut tiep = match so_dau {
        Some(n) if n != 0 => n,
        _ => dung.iter().max().copied().unwrap_or(0) + 1,
    };
    let khoa = so_ds.iter().map(ma_muc).collect::<Kq<Vec<_>>>()?;
    let mut ra = Cap::default();
    for m in cac_ma {
        let k = ma::khoa_ma_ho_so(m);
        // mục sau cùng của một mã thắng
        if let Some(c) = khoa.iter().rposition(|x| *x == k).and_then(|i| so_ds.get(i)) {
            ra.muc.push((m.clone(), c.clone(), false));
            continue;
        }
        while dung.contains(&tiep) {
            ra.bo_qua.push(tiep);
            tiep += 1;
        }
        let mut c = Tu::default();
        c.dat("nam", i64::from(ngay.nam));
        c.dat("so", tiep);
        c.dat("ma", m.as_str());
        c.dat("ngay", ngay.iso());
        ra.muc.push((m.clone(), c, true));
        dung.push(tiep);
        tiep += 1;
    }
    Ok(ra)
}

/// `don_da_luu`: nội dung các don.json (thứ tự đường dẫn) → bản ghi còn hiệu lực, mới nhất của từng khóa mã hồ sơ.
pub fn don_da_luu<'a>(cac_file: impl Iterator<Item = &'a str>) -> Kq<Vec<(String, Tu)>> {
    let luc = |r: &Tu| {
        let v = r
            .lay("cap_nhat_luc")
            .filter(|v| v.co())
            .or_else(|| r.lay("tao_luc").filter(|v| v.co()));
        v.map_or(Ok(String::new()), V::str)
    };
    let mut ra: Vec<(String, Tu)> = Vec::new();
    for s in cac_file {
        let Some(V::Tu(r)) = json::doc(s)? else { continue };
        let da_luu = r.lay("trang_thai").and_then(V::chu) == Some("da_luu");
        let Some(m) = r.lay("ma").filter(|v| v.co()) else { continue };
        if !da_luu {
            continue;
        }
        let k = ma::khoa_ma_ho_so(m.chu().ok_or(Loi::KhongChac("mã hồ sơ không phải chuỗi"))?);
        match ra.iter_mut().find(|x| x.0 == k) {
            None => ra.push((k, r)),
            Some(cu) if luc(&r)? >= luc(&cu.1)? => cu.1 = r,
            Some(_) => {}
        }
    }
    Ok(ra)
}

/// `date.fromisoformat(s)`; None = ValueError. Dạng tuần ISO → KhongChac.
pub fn ngay_iso(s: &str) -> Kq<Option<Ngay>> {
    let so = |a: usize, b: usize| {
        let t = s.get(a..b)?;
        (t.bytes().all(|c| c.is_ascii_digit())).then(|| t.parse::<i64>().ok()).flatten()
    };
    if s.contains('W') && matches!(s.len(), 7 | 8 | 10) {
        return khong_chac("ngày dạng tuần ISO");
    }
    let nhom = match s.len() {
        10 if s.get(4..5) == Some("-") && s.get(7..8) == Some("-") => (so(0, 4), so(5, 7), so(8, 10)),
        8 => (so(0, 4), so(4, 6), so(6, 8)),
        _ => return Ok(None),
    };
    Ok(match nhom {
        (Some(y), Some(m), Some(d)) => Ngay::moi(y, m, d),
        _ => None,
    })
}

/// `du_lieu_don(r, mau_hop_le)`: bản ghi sổ đơn → (mẫu, ô đơn, chữ ngày đăng ký); None khi mẫu lạ / thiếu dữ liệu.
pub fn du_lieu_don(r: &Tu) -> Kq<Option<(String, Tu, String)>> {
    let mau = match r.lay("mau") {
        Some(V::Ds(_) | V::Tu(_)) => return khong_chac("mẫu đơn không phải chuỗi"),
        v => v.and_then(V::chu).filter(|m| MAU.contains(m)),
    };
    let (Some(mau), Some(V::Tu(d))) = (mau, r.lay("du_lieu")) else {
        return Ok(None);
    };
    let mut d = d.clone();
    if let Some(i) = d.0.iter().position(|(k, _)| k == "thoi_diem_ngay") {
        let nd = d.0.remove(i).1;
        // ô Sử dụng từ thời điểm kiểu ngày
        if nd.co()
            && let Some(n) = ngay_iso(&nd.str()?)?
        {
            d.dat("thoi_diem", n);
        }
    }
    let tao: String = match r.lay("tao_luc") {
        Some(v) => v.str_hoac()?.chars().take(10).collect(),
        None => String::new(),
    };
    let ngay_dk = match ngay_iso(&tao)? {
        Some(n) => ngay_chu(n)?,
        None => String::new(),
    };
    Ok(Some((mau.to_string(), d, ngay_dk)))
}

/// `_chu(v)`
pub fn chu(v: Option<&V>) -> Kq<String> {
    match v.map(V::that) {
        None | Some(V::Rong) => Ok(String::new()),
        Some(V::Thuc(x)) if x.is_finite() && x.fract() == 0.0 => Ok(if *x == 0.0 { "0".to_string() } else { format!("{x:.0}") }),
        Some(V::Ngay(n)) => ngay_chu(*n),
        Some(v) => v.str(),
    }
}

/// `_chu(v).strip()`
fn chu_gon(v: Option<&V>) -> Kq<String> {
    Ok(py::cat(&chu(v)?).to_string())
}

/// `thoi_han_mac_dinh(loai_dat)`
pub fn thoi_han_mac_dinh(loai_dat: &str) -> &'static str {
    let mut co = false;
    for m in loai_dat.split('+') {
        let m = py::cat(m).to_uppercase();
        if DAT_O.contains(&m.as_str()) {
            return "Lâu dài";
        }
        co |= !m.is_empty();
    }
    if co { HAN_NONG_NGHIEP } else { "" }
}

fn tra_chu(tra: Tra, to: Option<&V>, thua: Option<&V>) -> Kq<String> {
    let (to, thua) = (chu_gon(to)?, chu_gon(thua)?);
    if to.is_empty() || thua.is_empty() {
        return Ok(String::new());
    }
    tra(&to, &thua)
}

/// `bu_o_trong(t, tra_loai, to_thua_bd)`: điền loại đất / thời hạn trống của một thửa; true khi lấy loại đất từ Bước 1.
pub fn bu_o_trong(t: &mut Tu, tra: Option<Tra>, bd: (Option<&V>, Option<&V>)) -> Kq<bool> {
    let co_thua = !chu_gon(t.lay("thua"))?.is_empty();
    let mut bu = false;
    if let Some(tra) = tra
        && co_thua
        && chu_gon(t.lay("loai_dat"))?.is_empty()
    {
        let mut l = tra_chu(tra, bd.0, bd.1)?;
        if l.is_empty() {
            l = tra_chu(tra, t.lay("to"), t.lay("thua"))?;
        }
        bu = !l.is_empty();
        t.dat("loai_dat", l);
    }
    if co_thua && chu_gon(t.lay("thoi_han"))?.is_empty() {
        let l = match t.lay("loai_dat") {
            Some(v) => v.str_hoac()?,
            None => String::new(),
        };
        t.dat("thoi_han", thoi_han_mac_dinh(&l));
    }
    Ok(bu)
}

/// `du_lieu_dong(dong, tra_loai)`: các dòng báo cáo của một hồ sơ → (mẫu, ô đơn, số thửa lấy loại đất từ Bước 1).
pub fn du_lieu_dong(dong: &[&Tu], tra: Option<Tra>) -> Kq<(&'static str, Tu, i64)> {
    static NAM: LazyLock<Regex> = LazyLock::new(|| mau(r"^\d{4}$"));
    let r0 = dong.first().ok_or(Loi::KhongChac("hồ sơ không có dòng"))?;
    let nam = match r0.lay("J") {
        Some(V::Ngay(n)) => n.nam.to_string(),
        j => Some(chu(j)?).filter(|s| NAM.is_match(s)).unwrap_or_default(),
    };
    let i = chu(r0.lay("I"))?;
    let co_gt = dong.iter().any(|r| r.lay("_file_gt").is_some_and(V::co));
    let mut d = Tu::default();
    d.dat("ho_ten", chu(r0.lay("H"))?);
    d.dat("nam_sinh", nam);
    d.dat("cccd", if i == I_CHET { String::new() } else { i });
    d.dat("dia_chi", chu(r0.lay("L"))?);
    d.dat("giay_to", if co_gt { vec![V::from("CCCD")] } else { Vec::new() });
    let (mut thua, mut bu) = (Vec::new(), 0);
    for r in dong {
        let mut t = Tu::default();
        t.dat("thua", chu(r.lay("U"))?);
        t.dat("to", chu(r.lay("T"))?);
        t.dat("dia_chi", chu(r.lay("X"))?);
        t.dat("dien_tich", chu(r.lay("AA"))?.replace('.', ","));
        t.dat("loai_dat", chu_gon(r.lay("Z"))?);
        t.dat("thoi_han", chu_gon(r.lay("_thoi_han"))?);
        t.dat("nguon_goc", chu(r.lay("AB"))?);
        bu += i64::from(bu_o_trong(&mut t, tra, (r.lay("V"), r.lay("W")))?);
        thua.push(t);
    }
    if dong.len() > 1 {
        d.dat("cac_thua", thua.into_iter().map(V::Tu).collect::<Vec<_>>());
        return Ok(("nnN", d, bu));
    }
    let t = thua.pop().unwrap_or_default();
    let o = |k: &str| t.lay(k).cloned().unwrap_or_default();
    let loai = chu(t.lay("loai_dat"))?;
    for (k, v) in [
        ("thua", o("thua")),
        ("to", o("to")),
        ("dia_chi_thua", o("dia_chi")),
        ("dien_tich", o("dien_tich")),
        ("loai_dat", o("loai_dat")),
        ("thoi_diem", V::Chu(chu(r0.lay("_thoi_diem"))?)),
        ("thoi_han", o("thoi_han")),
        ("nguon_goc", o("nguon_goc")),
    ] {
        d.dat(k, v);
    }
    let dat_o = loai.split('+').any(|m| DAT_O.contains(&py::cat(m).to_uppercase().as_str()));
    Ok((if dat_o { "dat_o" } else { "nn1" }, d, bu))
}

/// `ten_file(bao_cao)`: BaoCao_ThuThap_OCR_<x>.xlsx → ThongBao_KetQua_<x>.docx.
pub fn ten_file(bao_cao: &str) -> String {
    let ten = bao_cao.rsplit(['/', '\\']).next().unwrap_or(bao_cao);
    let goc = match ten.rfind('.') {
        Some(i) if i > 0 && i + 1 < ten.len() => ten.get(..i).unwrap_or(ten),
        _ => ten,
    };
    format!("{TIEN_TO}{}.docx", goc.strip_prefix(TIEN_TO_BAO_CAO).unwrap_or(goc))
}

/// `_khoang([1, 2, 3, 7])` → '1–3, 7'
pub fn khoang(so: &[i64]) -> String {
    let mut so = so.to_vec();
    so.sort_unstable();
    let mut ra: Vec<(i64, i64)> = Vec::new();
    for s in so {
        match ra.last_mut() {
            Some(x) if s == x.1 + 1 => x.1 = s,
            _ => ra.push((s, s)),
        }
    }
    let mot = |(a, b): &(i64, i64)| if a == b { a.to_string() } else { format!("{a}–{b}") };
    ra.iter().map(mot).collect::<Vec<_>>().join(", ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ten_file_khoang_han() {
        assert_eq!(ten_file("a/BaoCao_ThuThap_OCR_x.y.xlsx"), "ThongBao_KetQua_x.y.docx");
        assert_eq!(khoang(&[3, 1, 2, 7]), "1–3, 7");
        assert_eq!(thoi_han_mac_dinh("LUC + odt"), "Lâu dài");
        assert_eq!(thoi_han_mac_dinh("LUC"), HAN_NONG_NGHIEP);
        assert_eq!(thoi_han_mac_dinh(" + "), "");
    }

    #[test]
    fn so_hong() {
        let cau = |s: &str| match doc_so("so.json", Some(s)) {
            Err(Loi::GiaTri(c)) => c,
            x => panic!("{x:?}"),
        };
        assert!(cau("[]").contains("(AttributeError: 'list' object has no attribute 'get')"));
        assert!(cau("{\"cap\": 1}").contains("(ValueError: thiếu danh sách \"cap\")"));
        assert!(matches!(doc_so("so.json", Some("{")), Err(Loi::KhongChac(_))));
        assert!(doc_so("so.json", None).unwrap().is_empty());
        assert_eq!(
            doc_so("a", Some("{\"cap\": [1, {\"so\": 1}, {\"so\": 2, \"nam\": 2026}]}"))
                .unwrap()
                .len(),
            1
        );
    }

    #[test]
    fn ngay_theo_iso() {
        assert_eq!(ngay_iso("2026-02-05").unwrap(), Ngay::moi(2026, 2, 5));
        assert_eq!(ngay_iso("20260205").unwrap(), Ngay::moi(2026, 2, 5));
        for s in ["", "2026-2-5", "2026-13-01", "05/02/2026"] {
            assert_eq!(ngay_iso(s).unwrap(), None, "{s}");
        }
        assert!(ngay_iso("2026-W05").is_err());
    }
}
