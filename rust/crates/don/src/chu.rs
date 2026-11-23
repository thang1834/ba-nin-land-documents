//! Quy tắc chữ của đơn và thông báo (phần thuần của ui/core/don_dang_ky.py, scripts/don_word.py).

use std::sync::LazyLock;

use docx::khong_chac;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::{Kq, py};
use regex::Regex;

use crate::so_dt::{self, mau};

pub const SO_TB: &str = "TB-ĐKĐĐ";
pub const DAT_O: [&str; 2] = ["ONT", "ODT"];

pub fn cham(n: usize) -> String {
    "…".repeat(n)
}

/// Dòng chấm cho ô trống: ô dài, ô ngắn, số CCCD, ô hẹp.
pub const CHO_DAI: usize = 24;
pub const CHO_NGAN: usize = 8;
pub const CHO_CCCD: usize = 20;
pub const CHO_HEP: usize = 6;
pub const CHO_CHUNG: usize = 3;

/// Dòng giấy tờ nộp kèm bỏ trống.
pub fn dong_cham() -> String {
    ".".repeat(136)
}

/// `_gon(v)`: NFC, gộp khoảng trắng; None / NaN → ''.
pub fn gon(v: Option<&V>) -> Kq<String> {
    match v.map(V::that) {
        None | Some(V::Rong) => Ok(String::new()),
        Some(V::Thuc(x)) if x.is_nan() => Ok(String::new()),
        Some(v) => Ok(gon_s(&v.str()?)),
    }
}

pub fn gon_s(s: &str) -> String {
    py::noi_tu(&py::nfc(s))
}

/// `s or '…' * n`
pub fn hoac(s: String, cho: usize) -> String {
    if s.is_empty() { cham(cho) } else { s }
}

/// `_gon(d.get(k))`
pub fn o(d: &Tu, k: &str) -> Kq<String> {
    gon(d.lay(k))
}

/// `d.get(k) or mac_dinh`, rồi `_gon`.
pub fn o_hoac(d: &Tu, k: &str, mac_dinh: &str) -> Kq<String> {
    match d.lay(k).filter(|v| v.co()) {
        Some(v) => gon(Some(v)),
        None => Ok(gon_s(mac_dinh)),
    }
}

/// `_gon_dong(v)`: ô nhiều dòng → các dòng có chữ.
pub fn gon_dong(v: Option<&V>) -> Kq<Vec<String>> {
    let s = match v {
        None => String::new(),
        Some(v) => v.str_hoac()?,
    };
    Ok(py::cac_dong(&s).map(gon_s).filter(|s| !s.is_empty()).collect())
}

/// `_ma(v)`: mã loại đất gõ tay → chữ hoa, bỏ khoảng trắng quanh dấu +; chữ khác giữ nguyên.
pub fn ma(v: Option<&V>) -> Kq<String> {
    let s = gon(v)?;
    let phan: Vec<&str> = s.split('+').map(py::cat).collect();
    let la_ma = |p: &&str| (2..=4).contains(&p.len()) && p.bytes().all(|b| b.is_ascii_alphabetic());
    Ok(if phan.iter().all(la_ma) {
        phan.join("+").to_ascii_uppercase()
    } else {
        s
    })
}

/// `_dien_tich(v)`: số → một chữ số thập phân; chữ khác giữ nguyên.
pub fn dien_tich(v: Option<&V>) -> Kq<String> {
    let s = gon(v)?;
    Ok(so_dt::doc(&s)?.map_or(s, so_dt::So::chu))
}

/// `_chung_rieng`: (diện tích sử dụng chung, sử dụng riêng).
pub fn chung_rieng(tong: Option<&V>, chung: Option<&V>) -> Kq<(String, String)> {
    let (st, sc) = (gon(tong)?, gon(chung)?);
    let (xt, xc) = (so_dt::doc(&st)?, so_dt::doc(&sc)?);
    if sc.is_empty() {
        return Ok((cham(CHO_CHUNG), hoac(xt.map_or(st, so_dt::So::chu), CHO_HEP)));
    }
    Ok(match (xt, xc) {
        (Some(t), Some(c)) if c <= t => (c.chu(), t.tru(c).chu()),
        _ => (hoac(dien_tich(chung)?, CHO_CHUNG), cham(CHO_HEP)),
    })
}

/// `_thoi_diem(v)` rồi `_gon`: ngày → dd/mm/yyyy.
pub fn thoi_diem(v: Option<&V>) -> Kq<String> {
    match v.and_then(V::ngay) {
        Some(n) => ngay_chu(n),
        None => gon(v),
    }
}

/// `d.strftime('%d/%m/%Y')` (năm dưới 1000 tùy hệ điều hành).
pub fn ngay_chu(n: Ngay) -> Kq<String> {
    if n.nam < 1000 {
        khong_chac("năm dưới 1000")
    } else {
        Ok(n.to_string())
    }
}

static HAN: LazyLock<Regex> = LazyLock::new(|| mau(r"^(?i:đến ngày ?)?(\d{1,2}) ?[/.-] ?(\d{1,2}) ?[/.-] ?(\d{4})$"));
static NAM: LazyLock<Regex> = LazyLock::new(|| mau(r"^\d{1,2}[/.-]\d{1,2}[/.-](\d{4})$"));
static UBND: LazyLock<Regex> = LazyLock::new(|| mau(r"^(?i:(?:ủy|uỷ) ban nhân dân) (.+)$"));

fn nhom<'a>(m: &regex::Captures<'a>, i: usize) -> &'a str {
    m.get(i).map_or("", |x| x.as_str())
}

/// `_thoi_han(v)`: một ngày → "đến ngày dd/mm/yyyy"; chữ khác giữ nguyên.
pub fn thoi_han(v: Option<&V>) -> Kq<String> {
    let s = gon(v)?;
    Ok(match HAN.captures(&s) {
        Some(m) => {
            let so = |i| py::so_nguyen(nhom(&m, i)).unwrap_or_default();
            format!("đến ngày {:02}/{:02}/{}", so(1), so(2), nhom(&m, 3))
        }
        None => s,
    })
}

/// `_nam_sinh(v)`: ngày sinh đủ → năm; chữ khác giữ nguyên.
pub fn nam_sinh(v: Option<&V>) -> Kq<String> {
    let s = gon(v)?;
    Ok(NAM.captures(&s).map_or(s.clone(), |m| nhom(&m, 1).to_string()))
}

/// `_ten_in(d)`: họ tên in hoa + năm sinh.
pub fn ten_in(d: &Tu) -> Kq<String> {
    let ns = nam_sinh(d.lay("nam_sinh"))?;
    let ten = hoac(o(d, "ho_ten")?, CHO_DAI).to_uppercase();
    Ok(if ns.is_empty() { ten } else { format!("{ten}, năm sinh: {ns}") })
}

/// `cac_thua(d)`: các dòng thửa đã nhập (có chữ ngoài các ô điền sẵn).
pub fn cac_thua(d: &Tu) -> Kq<Vec<&Tu>> {
    let Some(v) = d.lay("cac_thua").filter(|v| v.co()) else {
        return Ok(Vec::new());
    };
    let mut ra = Vec::new();
    for t in v.ds()? {
        let V::Tu(t) = t.that() else {
            return khong_chac("dòng thửa không phải dict");
        };
        let mut co = false;
        for (k, v) in &t.0 {
            if !matches!(k.as_ref(), "dia_chi" | "thoi_han" | "nguon_goc") && !gon(Some(v))?.is_empty() {
                co = true;
                break;
            }
        }
        if co {
            ra.push(t);
        }
    }
    Ok(ra)
}

/// `list(d.get('giay_to') or [])`
pub fn giay_to(d: &Tu) -> Kq<&[V]> {
    d.lay("giay_to").filter(|v| v.co()).map_or(Ok(&[]), V::ds)
}

/// `giay_to_da_nop(d)`
pub fn giay_to_da_nop(d: &Tu) -> Kq<Vec<String>> {
    let mut ra = Vec::new();
    for v in giay_to(d)? {
        let s = gon(Some(v))?;
        if !s.is_empty() {
            ra.push(s);
        }
    }
    Ok(ra)
}

/// `co_quan_xa(kinh_gui)`: hai dòng tên cơ quan.
pub fn co_quan_xa(kinh_gui: &str) -> (String, String) {
    let s = gon_s(kinh_gui);
    match UBND.captures(&s) {
        Some(m) => ("ỦY BAN NHÂN DÂN".to_string(), nhom(&m, 1).to_uppercase()),
        None => (s.to_uppercase(), String::new()),
    }
}

/// `kinh_gui_tu(xa_moi)`: 'Xã Cẩm Lý' → 'Ủy ban nhân dân xã Cẩm Lý'.
pub fn kinh_gui_tu(xa_moi: &str) -> String {
    match xa_moi.split_once(' ') {
        Some((cap, ten)) if !ten.is_empty() => format!("Ủy ban nhân dân {} {ten}", cap.to_lowercase()),
        _ => String::new(),
    }
}

/// `xac_nhan_mac_dinh(d, ngay_dk)`
pub fn xac_nhan_mac_dinh(d: &Tu, ngay_dk: &str) -> Kq<Vec<String>> {
    let mut gt = vec!["Đơn đăng ký đất đai".to_string()];
    gt.extend(giay_to_da_nop(d)?);
    Ok(vec![
        format!("- Thời điểm đăng ký đất đai: ngày {ngay_dk}."),
        format!("- Thành phần hồ sơ đã kê khai, nộp để đăng ký: {}.", gt.join("; ")),
        "- Tình trạng tranh chấp: không có tranh chấp.".to_string(),
    ])
}

/// `_muc_dich(mau, ma)`
pub fn muc_dich(mau: &str, v: Option<&V>) -> Kq<String> {
    let m = ma(v)?;
    Ok(if m.is_empty() || mau != "dat_o" {
        m
    } else {
        format!("Đất ở ({m})")
    })
}

/// NĐ 30/2020: ngày < 10 thêm số 0.
pub fn so_ngay(n: Ngay) -> String {
    format!("{:02}", n.ngay)
}

/// NĐ 30/2020: tháng 1, 2 thêm số 0.
pub fn so_thang(n: Ngay) -> String {
    if n.thang < 3 {
        format!("{:02}", n.thang)
    } else {
        n.thang.to_string()
    }
}

/// "<địa danh>, ngày … tháng … năm …"
pub fn dong_ngay(dia_danh: &str, n: Ngay) -> String {
    format!("{dia_danh}, ngày {} tháng {} năm {}", so_ngay(n), so_thang(n), n.nam)
}

/// `d.get('ngay') or hom_nay`; giá trị khác date → KhongChac.
pub fn ngay_hoac(v: Option<&V>, hom_nay: Ngay) -> Kq<Ngay> {
    match v.filter(|v| v.co()) {
        None => Ok(hom_nay),
        Some(v) => v.ngay().ok_or(loi::Loi::KhongChac("ngày không phải date")),
    }
}

/// `safe_filename(s)`
pub fn safe_filename(s: &str) -> String {
    let cam = |c: char| matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|');
    let mut ra = String::new();
    let mut dang = false;
    for c in s.chars() {
        if !cam(c) {
            ra.push(c);
        } else if !dang {
            ra.push('_');
        }
        dang = cam(c);
    }
    py::cat(&ra).replace(' ', "_")
}

/// `ten_file(mau, d)`: tên file Word của đơn.
pub fn ten_file(mau: &str, d: &Tu) -> Kq<String> {
    let sf = |k: &str| Ok::<_, loi::Loi>(safe_filename(&o(d, k)?));
    let ten = sf("ho_ten")?;
    let ten = if ten.is_empty() { "dang_ky" } else { &ten };
    if mau == "nnN" {
        return Ok(format!("Don_{ten}_{}_thua.docx", cac_thua(d)?.len()));
    }
    let (to, thua) = (sf("to")?, sf("thua")?);
    Ok(if to.is_empty() || thua.is_empty() {
        format!("Don_{ten}.docx")
    } else {
        format!("Don_{ten}_To{to}_Thua{thua}.docx")
    })
}

/// `ten_file_tb(mau, d)`
pub fn ten_file_tb(mau: &str, d: &Tu) -> Kq<String> {
    let t = ten_file(mau, d)?;
    Ok(format!("ThongBao_{}", t.strip_prefix("Don_").unwrap_or(&t)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v(s: &str) -> V {
        V::from(s)
    }

    #[test]
    fn han_va_nam() {
        let t = |s: &str| thoi_han(Some(&v(s))).unwrap();
        assert_eq!(t("5/1/2043"), "đến ngày 05/01/2043");
        assert_eq!(t("Đến ngày 15.10.2043"), "đến ngày 15/10/2043");
        assert_eq!(t("ĐẾN  NGÀY15 - 10 - 2043"), "đến ngày 15/10/2043");
        assert_eq!(t("Lâu dài"), "Lâu dài");
        assert_eq!(nam_sinh(Some(&v("05/07/1971"))).unwrap(), "1971");
        assert_eq!(nam_sinh(Some(&V::So(1971))).unwrap(), "1971");
    }

    #[test]
    fn ma_dien_tich() {
        assert_eq!(ma(Some(&v("odt + cln"))).unwrap(), "ODT+CLN");
        assert_eq!(ma(Some(&v("Đất ở + vườn"))).unwrap(), "Đất ở + vườn");
        assert_eq!(ma(None).unwrap(), "");
        assert_eq!(dien_tich(Some(&v("khoảng 300"))).unwrap(), "khoảng 300");
        let cr = |a: &str, b: &str| chung_rieng(Some(&v(a)), Some(&v(b))).unwrap();
        assert_eq!(cr("1436,35", "36,3"), ("36,3".into(), "1400,1".into()));
        assert_eq!(cr("10", ""), ("………".into(), "10,0".into()));
        assert_eq!(cr("10", "11"), ("11,0".into(), "………………".into()));
    }

    #[test]
    fn ten_co_quan_ten_file() {
        assert_eq!(
            co_quan_xa("Uỷ ban nhân dân  phường A"),
            ("ỦY BAN NHÂN DÂN".into(), "PHƯỜNG A".into())
        );
        assert_eq!(co_quan_xa("UBND xã A"), ("UBND XÃ A".into(), String::new()));
        assert_eq!(kinh_gui_tu("Xã Cẩm Lý"), "Ủy ban nhân dân xã Cẩm Lý");
        assert_eq!(kinh_gui_tu("Xã"), "");
        assert_eq!(safe_filename(" a/\\b:c d "), "a_b_c_d");
    }
}
