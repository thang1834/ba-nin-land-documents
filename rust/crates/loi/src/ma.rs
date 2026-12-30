//! Mã GCN, mã hồ sơ, mã đơn ĐKĐĐ, số giấy tờ, loại đất (scripts/ocr: ingest, validate, don_dkdd, extract; Bước 1; ui/core/ra_soat).

use crate::chu::{KY_TU_CAM, fold, nfc, ten_windows_cam};
use crate::py::{self, cat, re};

fn ky_tu_cam(c: char) -> bool {
    KY_TU_CAM.contains(c) || c < ' '
}

/// `ingest.dossier_folder_name`
pub fn ten_thu_muc_ho_so(ma: &str) -> String {
    let s: String = py::gop_trang(ma).chars().filter(|&c| !ky_tu_cam(c)).collect();
    cat(cat(&s).trim_end_matches('.')).to_string()
}

/// `config.dossier_code_key`
pub fn khoa_ma_ho_so(ma: &str) -> String {
    py::casefold(&ten_thu_muc_ho_so(&nfc(ma)))
}

/// `ingest.code_from_folder`
pub fn ma_tu_thu_muc(ten: &str) -> String {
    let t = py::noi_tu(&py::nfc(ten));
    let hong = t.is_empty()
        || py::dai(&t) > 40
        || !t.chars().any(py::la_d)
        || t != ten_thu_muc_ho_so(&t)
        || t.starts_with(['_', '.'])
        || t.ends_with('.')
        || ten_windows_cam(&t);
    if hong { String::new() } else { t }
}

/// `validate.is_cccd`
pub fn la_cccd(v: &str) -> bool {
    toan_so(v, 12)
}

/// `validate.is_id_card`
pub fn la_cmnd(v: &str) -> bool {
    toan_so(v, 9)
}

/// Đúng n chữ số `\d` sau khi strip.
fn toan_so(v: &str, n: usize) -> bool {
    let s = cat(v);
    s.chars().all(py::la_d) && py::dai(s) == n
}

/// `config.loi_ma_xa`
pub fn loi_ma_xa(ma: &str) -> String {
    let s = cat(ma);
    if s.is_empty() {
        return "Chưa có mã xã".to_string();
    }
    if py::isdigit(s) && py::dai(s) == 5 {
        return String::new();
    }
    format!("Mã xã \"{s}\" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)")
}

re!(SO_TO_THUA, r"^(\d{1,5})([a-zA-Z]?)$");

/// `validate.sheet_parcel_number`
pub fn so_to_thua(v: &str) -> &str {
    let s = cat(v);
    let co = SO_TO_THUA
        .captures(s)
        .and_then(|m| m.get(1))
        .and_then(|m| py::so_nguyen(m.as_str()));
    if co.is_some_and(|n| n != 0) { s } else { "" }
}

re!(QS, r"(?i)q~*s");
re!(VAO_SO, r"^~*([A-ZĐ]{1,3})?[~.\-]*(\d+)");

/// `validate.normalize_register_number`
pub fn chuan_so_vao_so(v: &str) -> String {
    let v = py::nfc(v);
    let mut s = cat(&v);
    if let Some(q) = QS.find(s) {
        s = s.get(..q.start()).unwrap_or(s);
    }
    let hoa = s.to_uppercase();
    let Some(m) = VAO_SO.captures(&hoa) else {
        return py::cat_chu(s, " ./-").to_string();
    };
    let so = m.get(2).map_or("", |x| x.as_str());
    match m.get(1) {
        Some(chu) => format!("{} {so}", chu.as_str()),
        None => so.to_string(),
    }
}

re!(SERIAL, r"^([A-ZĐ]{1,2})~*(\d+)$");

/// `extract._normalize_serial`
pub fn chuan_serial(raw: &str) -> String {
    let v = py::gop_trang(&cat(raw).to_uppercase());
    match SERIAL.captures(&v) {
        Some(m) => format!("{} {}", m.get(1).map_or("", |x| x.as_str()), m.get(2).map_or("", |x| x.as_str())),
        None => v,
    }
}

/// `extract._digits_close`: hai dãy chữ số cùng độ dài, khác nhiều nhất một chữ số
pub fn digits_close(a: &str, b: &str) -> bool {
    let so = |s: &str| s.chars().filter(|&c| py::la_d(c)).collect::<Vec<_>>();
    let (a, b) = (so(a), so(b));
    !a.is_empty() && a.len() == b.len() && a.iter().zip(&b).filter(|(x, y)| x != y).count() <= 1
}

pub const TIEN_TO: &str = "CHUACOGIAY";
pub const MA_TAM_TIEN_TO: &str = "DDK_CHUA_RO_";
re!(MA, r"^CHUACOGIAY_(\d{5})_(\d{1,5}[a-zA-Z]?)_(\d{1,5}[a-zA-Z]?)(?:~*\(\d+\))?$");

/// `don_dkdd.dossier_code`
pub fn ma_ho_so(ma_xa: &str, to: &str, thua: &str) -> String {
    format!("{TIEN_TO}_{}_{}_{}", cat(ma_xa), cat(to), cat(thua))
}

/// `don_dkdd.is_ddk_code`
pub fn la_ma_ddk(s: &str) -> bool {
    MA.is_match(cat(s))
}

/// `don_dkdd.split_code`
pub fn tach_ma(s: &str) -> Option<[String; 3]> {
    let m = MA.captures(cat(s))?;
    Some([1, 2, 3].map(|i| m.get(i).map_or(String::new(), |x| x.as_str().to_string())))
}

/// `don_dkdd.temp_code`
pub fn ma_tam(ten: &str) -> String {
    let t: String = py::noi_tu(&py::nfc(ten)).chars().filter(|&c| !KY_TU_CAM.contains(c)).collect();
    let t = cat(&t);
    format!("{MA_TAM_TIEN_TO}{}", if t.is_empty() { "khong_ten" } else { t })
}

/// `don_dkdd.c_from_sheet_parcel`
pub fn c_tu_to_thua(ma_xa: &str, t: &str, u: &str) -> String {
    let (t, u) = (so_to_thua(t), so_to_thua(u));
    if ma_xa.is_empty() || t.is_empty() || u.is_empty() {
        return String::new();
    }
    ma_ho_so(ma_xa, t, u)
}

/// `don_dkdd.c_row`
pub fn c_dong(ma_xa: &str, v: &str, w: &str, t: &str, u: &str) -> String {
    if so_to_thua(v).is_empty() || so_to_thua(w).is_empty() {
        c_tu_to_thua(ma_xa, t, u)
    } else {
        c_tu_to_thua(ma_xa, v, w)
    }
}

// ---- loại đất
const DAT_O: [&str; 3] = ["OTC", "ONT", "ODT"];
const NONG_NGHIEP: [&str; 17] = [
    "NNP", "CHN", "LUA", "LUC", "LUK", "HNK", "CLN", "LNP", "RDD", "RPH", "RSX", "RSN", "NTS", "CNT", "LMU", "NKH", "BHK",
];

/// Bước 1 `primary_land_code`: 'ODT(100)+CLN(227.3)' → 'ODT'
pub fn primary_land_code(v: &str) -> String {
    let hoa = cat(v).to_uppercase();
    let dau = hoa.split(['+', ',', ';', '/', ' ']).next().unwrap_or("");
    let bo: Vec<&str> = dau.split('\n').map(|d| d.split('(').next().unwrap_or("")).collect(); // "." của re không khớp "\n"
    cat(&bo.join("\n")).to_string()
}

/// Bước 1 `get_land_category`
pub fn get_land_category(v: &str) -> &'static str {
    let ma = primary_land_code(v);
    if DAT_O.contains(&ma.as_str()) {
        "Đất ở"
    } else if NONG_NGHIEP.contains(&ma.as_str()) {
        "Đất nông nghiệp"
    } else {
        "Đất khác"
    }
}

/// `extract.old_symbol_key`: 'RT.S' → 'rts'
pub fn khoa_ky_hieu_cu(raw: &str) -> String {
    fold(raw).chars().filter(char::is_ascii_lowercase).collect()
}

/// `ra_soat.chuan_loai_dat`
pub fn chuan_loai_dat(v: &str) -> String {
    let s = cat(v);
    if (2..=4).contains(&s.len()) && s.chars().all(|c| c.is_ascii_alphabetic()) {
        s.to_ascii_uppercase()
    } else {
        s.to_string()
    }
}

re!(NGOAC, r"\(([A-Z]{2,4})\)");
re!(O_DO_THI, r"(?:^|[^a-z])o~*(?:tai~*)?do~*thi");
re!(DAT_O_RE, r"dat~*o(?:[^a-z]|$)");
re!(LAU_NAM, r"cay~*lau~*nam");
re!(THUY_SAN, r"thuy~*san");

/// Cụm 2–4 chữ in hoa đứng riêng (hai bên không phải chữ cái ASCII).
fn ma_dung_rieng(s: &str) -> Option<&str> {
    s.split(|c: char| !c.is_ascii_alphabetic())
        .find(|t| (2..=4).contains(&t.len()) && t.chars().all(|c| c.is_ascii_uppercase()))
}

fn dong_ke(c: char) -> bool {
    py::la_trang(c) || ".·…_-".contains(c)
}

/// `don_dkdd._clean`: bỏ chấm dòng kẻ ở cuối
pub(crate) fn sach(s: &str) -> String {
    let s = py::noi_tu(s);
    py::cat_chu(s.trim_end_matches(dong_ke), " ,;:").to_string()
}

/// `don_dkdd._empty`: giá trị in là dòng kẻ chấm / trống → ''
pub(crate) fn chu_in(s: &str) -> String {
    let s = sach(s);
    if s.chars().all(dong_ke) { String::new() } else { s }
}

/// `don_dkdd.land_type_code`: 'Đất ở (ONT)' → 'ONT', 'Lúa nước' → 'LUC'…
pub fn ma_loai_dat_don(raw: &str) -> String {
    let s = &chu_in(raw)[..];
    if s.is_empty() {
        return String::new();
    }
    if let Some(m) = NGOAC.captures(s).and_then(|m| m.get(1)) {
        return m.as_str().to_string();
    }
    if let Some(ma) = ma_dung_rieng(s) {
        return ma.to_string();
    }
    let thap = fold(s);
    for (rx, ma) in [(&O_DO_THI, "ODT"), (&DAT_O_RE, "ONT"), (&LAU_NAM, "CLN"), (&THUY_SAN, "NTS")] {
        if rx.is_match(&thap) {
            return ma.to_string();
        }
    }
    if thap.contains("lua") {
        return "LUC".to_string();
    }
    if s == "[không đọc được]" {
        String::new()
    } else {
        s.to_string()
    }
}
