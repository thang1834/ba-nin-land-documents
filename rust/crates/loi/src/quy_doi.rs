//! Quy đổi tờ trên GCN → tờ bản đồ địa chính theo xã cũ (scripts/ocr/validate.py: to_thua_bddc, chon_xa_cu).

use std::collections::HashMap;

use crate::chu::khoa_dia_danh;
use crate::loi::{Kq, khong_chac};
use crate::py::{self, cat};

/// Một khoảng tờ của bảng quy đổi: tờ trong [to_tu, to_den] cộng thêm `cong`. `ten` trống ở kiểu "mac_dinh".
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Muc {
    pub ten: String,
    pub to_tu: i64,
    pub to_den: i64,
    pub cong: i64,
}

impl Muc {
    pub fn gom(&self, to: i64) -> bool {
        self.to_tu <= to && to <= self.to_den
    }

    /// Tờ ngoài khoảng giữ nguyên (GCN mẫu mới đã in số tờ mới).
    fn doi(&self, to: i64) -> i64 {
        if self.gom(to) { to + self.cong } else { to }
    }
}

/// Bảng quy đổi tờ của địa bàn ("quy_doi_to" trong dia_ban.json).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Bang {
    pub mac_dinh: Vec<Muc>,
    pub xa_cu: Vec<Muc>,
    pub xa_moi: String,
    /// thôn → xã cũ mặc định, thứ tự trong file
    pub thon_xa_cu: Vec<(String, String)>,
}

/// Trong các mục cùng tên xã cũ, lấy mục có khoảng chứa tờ `so`; không mục nào chứa → mục đầu tiên của tên đó.
fn muc_cua_ten<'a>(bang: &'a Bang, ten: &str, so: i64) -> Option<&'a Muc> {
    let ds: Vec<&Muc> = bang.xa_cu.iter().filter(|m| khoa_dia_danh(&m.ten) == khoa_dia_danh(ten)).collect();
    ds.iter().find(|m| m.gom(so)).copied().or(ds.into_iter().next())
}

/// `validate._old_commune`: xã cũ có tên trong địa chỉ, ưu tiên tên đứng sau "xã"; không thấy hay thấy hai tên khác nhau → None.
/// Một xã cũ có nhiều khoảng (ví dụ Minh Đức) thì trả mục đầu tiên của tên đó — tờ đang xét thuộc khoảng nào do `to_thua_bddc`
/// chọn sau (`muc_cua_ten`).
fn xa_cu<'a>(dia_chi: &str, bang: &'a Bang) -> Option<&'a Muc> {
    let a = format!(" {} ", khoa_dia_danh(dia_chi));
    for dau in [" xa ", " "] {
        let thay: Vec<&Muc> = bang
            .xa_cu
            .iter()
            .filter(|x| a.contains(&format!("{dau}{} ", khoa_dia_danh(&x.ten))))
            .collect();
        if thay.is_empty() {
            continue;
        }
        let mut ten: Vec<String> = thay.iter().map(|x| khoa_dia_danh(&x.ten)).collect();
        ten.sort();
        ten.dedup();
        return if ten.len() == 1 { Some(thay[0]) } else { None };
    }
    None
}

/// `validate._outside_commune`: phần "xã / thị trấn / phường <tên>" không phải xã nào của bảng (gần giống vẫn tính là của bảng)
pub fn xa_ngoai(dia_chi: &str, bang: &Bang) -> Kq<String> {
    let mut biet: Vec<String> = bang.xa_cu.iter().map(|m| khoa_dia_danh(&m.ten)).collect();
    biet.push(khoa_dia_danh(&bang.xa_moi));
    for phan in dia_chi.split([',', ';', '-', '–']) {
        let k = khoa_dia_danh(phan);
        let ten = ["xa ", "thi tran ", "phuong "].iter().find_map(|d| k.strip_prefix(d));
        let Some(ten) = ten.filter(|t| !t.is_empty()) else {
            continue;
        };
        let mut gan = false;
        for b in biet.iter().filter(|b| !b.is_empty()) {
            gan |= ty_le_giong(ten, b)? >= 0.8;
        }
        if !gan {
            return Ok(cat(phan).to_string());
        }
    }
    Ok(String::new())
}

/// `validate.choose_old_commune` → (xã cũ, lý do khi thửa ở xã ngoài địa bàn); `don_vi` = thôn của phiên đang xử lý
pub fn chon_xa_cu<'a>(dia_chi: &str, bang: &'a Bang, don_vi: Option<&str>) -> Kq<(Option<&'a Muc>, String)> {
    if bang.xa_cu.is_empty() {
        return Ok((None, String::new()));
    }
    let xa = xa_cu(dia_chi, bang);
    let ten = don_vi.filter(|d| !d.is_empty()).and_then(|d| {
        let d = khoa_dia_danh(d);
        bang.thon_xa_cu
            .iter()
            .find(|(t, _)| khoa_dia_danh(t) == d)
            .map(|(_, x)| khoa_dia_danh(x))
    });
    let mac_dinh = ten.and_then(|t| bang.xa_cu.iter().find(|m| khoa_dia_danh(&m.ten) == t));
    let Some(mac_dinh) = mac_dinh else {
        return Ok((xa, String::new()));
    };
    let ngoai = xa_ngoai(dia_chi, bang)?;
    if !ngoai.is_empty() {
        return Ok((None, format!("Địa chỉ thửa trên GCN ở {ngoai}, ngoài các xã cũ của địa bàn")));
    }
    match xa {
        Some(x) if khoa_dia_danh(&x.ten) != khoa_dia_danh(&bang.xa_moi) => Ok((xa, String::new())),
        _ => Ok((Some(mac_dinh), String::new())),
    }
}

/// `validate.sheet_parcel_bddc` → (V, W, lý do V trống); `bang` None = địa bàn chưa có bảng
pub fn to_thua_bddc(t: &str, u: &str, dia_chi: &str, bang: Option<&Bang>, don_vi: Option<&str>) -> Kq<(String, String, String)> {
    let (t, u) = (cat(t), cat(u).to_string());
    if !py::isdigit(t) {
        return Ok((String::new(), u, String::new()));
    }
    let Some(bang) = bang else {
        return Ok((
            String::new(),
            u,
            "Địa bàn chưa có bảng quy đổi tờ: điền tay V theo bản đồ địa chính".to_string(),
        ));
    };
    let Some(so) = py::so_nguyen(t) else {
        return khong_chac("số tờ quá dài");
    };
    if !bang.xa_cu.is_empty() {
        let (xa, ngoai) = chon_xa_cu(dia_chi, bang, don_vi)?;
        if !ngoai.is_empty() {
            return Ok((
                String::new(),
                u,
                format!("{ngoai}: không quy đổi tờ {t} — điền tay V nếu thửa thuộc địa bàn"),
            ));
        }
        if let Some(xa) = xa {
            let xa = muc_cua_ten(bang, &xa.ten, so).unwrap_or(xa);
            return Ok((xa.doi(so).to_string(), u, String::new()));
        }
        let mut ten: Vec<String> = bang.xa_cu.iter().map(|m| khoa_dia_danh(&m.ten)).collect();
        ten.sort();
        ten.dedup();
        let mut cac: Vec<i64> = ten.iter().filter_map(|t| muc_cua_ten(bang, t, so)).map(|m| m.doi(so)).collect();
        cac.sort_unstable();
        cac.dedup();
        if let [mot] = cac[..] {
            return Ok((mot.to_string(), u, String::new()));
        }
        let cac: Vec<String> = cac.iter().map(i64::to_string).collect();
        let ly_do = format!(
            "Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ {t} (có thể là {}): điền tay V theo bản đồ địa chính",
            cac.join(", ")
        );
        return Ok((String::new(), u, ly_do));
    }
    for m in &bang.mac_dinh {
        if m.gom(so) {
            return Ok(((so + m.cong).to_string(), u, String::new()));
        }
        if m.to_tu + m.cong <= so && so <= m.to_den + m.cong {
            return Ok((so.to_string(), u, String::new()));
        }
    }
    Ok((
        String::new(),
        u,
        format!("Tờ {t} trên GCN ngoài bảng quy đổi tờ: điền tay V theo bản đồ địa chính"),
    ))
}

/// `difflib.SequenceMatcher(None, a, b).ratio()`
fn ty_le_giong(a: &str, b: &str) -> Kq<f64> {
    let (a, b): (Vec<char>, Vec<char>) = (a.chars().collect(), b.chars().collect());
    if b.len() >= 200 {
        return khong_chac("địa chỉ quá dài"); // autojunk của difflib
    }
    let tong = a.len() + b.len();
    if tong == 0 {
        return Ok(1.0);
    }
    let mut vi_tri: HashMap<char, Vec<usize>> = HashMap::new();
    for (j, &c) in b.iter().enumerate() {
        vi_tri.entry(c).or_default().push(j);
    }
    let mut khop = 0;
    let mut cho = vec![(0, a.len(), 0, b.len())];
    while let Some((alo, ahi, blo, bhi)) = cho.pop() {
        // find_longest_match: đoạn chung dài nhất, sớm nhất trong a rồi trong b
        let (mut bi, mut bj, mut bk) = (alo, blo, 0);
        let mut truoc: HashMap<usize, usize> = HashMap::new();
        for (i, c) in a.iter().enumerate().take(ahi).skip(alo) {
            let mut nay = HashMap::new();
            for &j in vi_tri.get(c).into_iter().flatten().filter(|&&j| blo <= j && j < bhi) {
                let k = j.checked_sub(1).and_then(|x| truoc.get(&x)).copied().unwrap_or(0) + 1;
                nay.insert(j, k);
                if k > bk {
                    (bi, bj, bk) = (i + 1 - k, j + 1 - k, k);
                }
            }
            truoc = nay;
        }
        if bk > 0 {
            khop += bk;
            cho.push((alo, bi, blo, bj));
            cho.push((bi + bk, ahi, bj + bk, bhi));
        }
    }
    #[allow(clippy::cast_precision_loss)]
    Ok(2.0 * khop as f64 / tong as f64)
}
