//! Chuẩn hóa chữ: NFC, không dấu, các khóa so tên (scripts/config.py, scripts/ocr/extract.py, ui/core).

use unicode_normalization::UnicodeNormalization;
use unicode_normalization::char::decompose_canonical;

use crate::loi::{Kq, khong_chac};
use crate::py::{self, cat, gop_trang, la_dau_roi, noi_tu, re};

/// `config.nfc`
pub fn nfc(s: &str) -> String {
    cat(&py::nfc(s)).to_string()
}

/// Bỏ dấu rời (Mn), đ → d.
fn bo_dau(cac: impl Iterator<Item = char>) -> String {
    cac.filter(|&c| !la_dau_roi(c)).map(|c| if c == 'đ' { 'd' } else { c }).collect()
}

/// `config.unaccented`
pub fn khong_dau(s: &str) -> String {
    if s.is_ascii() {
        return s.to_ascii_lowercase();
    }
    let nfd: String = s.nfd().collect();
    bo_dau(py::casefold(&nfd).chars())
}

/// `ui/core/ban_do.khong_dau` (casefold trước NFD, gộp khoảng trắng)
pub fn khong_dau_gon(s: &str) -> String {
    noi_tu(&bo_dau(py::casefold(s).nfd()))
}

/// Bản ASCII dự phòng của tên file tải về (`trung_tam/dau_tep.py`, docs/quy-uoc-ten-file.md):
/// bỏ dấu nhưng giữ hoa/thường, bỏ dấu nháy / gạch chéo ngược / ký tự điều khiển; rỗng → `tai_ve`.
pub fn ten_ascii_tai_ve(ten: &str) -> String {
    let ra = ten_ascii(ten);
    if ra.is_empty() { "tai_ve".to_string() } else { ra }
}

/// Bản ASCII dự phòng không tên dự phòng (rỗng khi tên toàn ký tự bị lọc) — caller tự chọn
/// tên dự phòng (`tep::dau_ten_file_du_phong`, tải đơn/thông báo #1033).
pub fn ten_ascii(ten: &str) -> String {
    let doi = ten.chars().map(|c| match c {
        'đ' => 'd',
        'Đ' => 'D',
        _ => c,
    });
    doi.nfd()
        .filter(|&c| !la_dau_roi(c) && c.is_ascii() && !matches!(c, '"' | '\\') && !c.is_control())
        .collect()
}

/// `config.normalize_tdp`
pub fn chuan_tdp(s: &str) -> String {
    py::casefold(&gop_trang(cat(&py::nfc(s))))
}

/// `config.normalize_name`
pub fn chuan_hoa_ten(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    let doi = s.chars().map(|c| match c {
        'đ' => 'd',
        'Đ' => 'D',
        _ => c,
    });
    for c in doi.nfkd().filter(char::is_ascii) {
        if c.is_ascii_alphanumeric() {
            ra.push(c.to_ascii_lowercase());
        } else if !ra.ends_with('_') {
            ra.push('_');
        }
    }
    py::cat_chu(&ra, "_").to_string()
}

/// `excel_io.chuan_hoa_ten_cot`
pub fn chuan_hoa_ten_cot(s: &str) -> String {
    cat(&gop_trang(&py::nfc(s))).to_string() // khoảng trắng cứng đã nằm trong \s
}

/// `config.ten_don_vi`
pub fn ten_don_vi(s: &str) -> String {
    noi_tu(&py::nfc(s))
}

re!(BAN_SAO, r"~*\(\d+\)~*$");
re!(NAM, r"[~_-]*\d{4}[~_-]+\d{4}.*$");
re!(SO_BAN_SAO, r"_\d+$");
re!(TIEN_TO, r"^(?i:tdp|tổ dân phố|khu phố|thôn|tổ|khu)~+");

/// `config.tdp_tu_ten_file`. Chuỗi có dấu đường dẫn thì không chắc: `Path(…).stem` tùy hệ điều hành.
pub fn tdp_tu_ten_file(ten: &str) -> Kq<String> {
    if ten.contains(['/', '\\', ':', '\0']) || ten == "." {
        return khong_chac("tên file có dấu đường dẫn");
    }
    let goc = match ten.rfind('.') {
        Some(i) if i > 0 && i + 1 < ten.len() => ten.get(..i).unwrap_or(ten),
        _ => ten,
    };
    let s = cat(&py::nfc(goc)).to_string();
    let s = BAN_SAO.replace(&s, "");
    let s = NAM.replace(&s, "");
    let s = SO_BAN_SAO.replace(&s, "");
    let dau = TIEN_TO.find(&s).map_or(0, |m| m.end());
    let s = gop_trang(py::cat_chu(s.get(dau..).unwrap_or(""), " _-"));
    let nhan = s.chars().any(py::la_chu_cai) || (dau > 0 && s.chars().any(py::la_d));
    Ok(if nhan { s } else { String::new() })
}

pub(crate) const KY_TU_CAM: &str = "/\\:*?\"<>|";
const KY_TU_CAM_NOI: &str = "/ \\ : * ? \" < > |";

/// "." / "..", chấm cuối, ký tự Windows không nhận hay ký tự điều khiển.
fn ten_hong(t: &str) -> bool {
    t == "." || t == ".." || t.ends_with('.') || t.chars().any(|c| KY_TU_CAM.contains(c) || c < ' ')
}

/// Phần trước dấu chấm đầu (chữ hoa) là tên thiết bị Windows.
pub(crate) fn ten_windows_cam(t: &str) -> bool {
    let dau = t.split('.').next().unwrap_or("").to_uppercase();
    let cong = |d: &str| matches!(dau.strip_prefix(d).map(str::as_bytes), Some([b'1'..=b'9']));
    matches!(dau.as_str(), "CON" | "PRN" | "AUX" | "NUL") || cong("COM") || cong("LPT")
}

/// `config.loi_ma_phien`
pub fn loi_ma_phien(ma: &str) -> String {
    let ma = nfc(ma);
    if ma.is_empty() {
        return "Mã phiên trống — gõ mã, ví dụ phien_2026-10-29".to_string();
    }
    if !ten_hong(&ma) {
        return String::new();
    }
    format!(
        "Mã phiên \"{ma}\" không dùng được: mã là tên một thư mục trong dot/ của địa bàn — không được là \".\" / \"..\", không có ký tự \
         {KY_TU_CAM_NOI}, không kết thúc bằng dấu chấm. Dùng chữ, số, gạch dưới, gạch ngang (ngày gõ 29-10 thay cho 29/10), ví dụ \
         phien_2026-10-29"
    )
}

/// `config.loi_don_vi`
pub fn loi_don_vi(ten: &str) -> String {
    let t = ten_don_vi(ten);
    if t.is_empty() {
        return "Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang".to_string();
    }
    if ten_hong(&t) || ten_windows_cam(&t) {
        return format!(
            "Tên đơn vị \"{t}\" không dùng được: tên là một thư mục trong dau_vao/ho_so_quet/ — không được là \".\" / \"..\", không có ký tự \
             {KY_TU_CAM_NOI}, không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows (CON, NUL, COM1…)"
        );
    }
    if t.starts_with('-') {
        return format!("Tên đơn vị \"{t}\" không được bắt đầu bằng dấu \"-\" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu \"-\" ở đầu");
    }
    if chuan_hoa_ten(&t).is_empty() {
        return format!("Tên đơn vị \"{t}\" không có chữ / số nào để đặt mã phiên ocr_<…>");
    }
    String::new()
}

fn doi_d(c: char) -> char {
    match c {
        'Đ' => 'D',
        'đ' => 'd',
        _ => c,
    }
}

/// `extract.strip_accents`
pub fn strip_accents(s: &str) -> String {
    if s.is_ascii() {
        return s.to_string();
    }
    s.nfd().filter(|&c| !la_dau_roi(c)).map(doi_d).collect()
}

/// `extract.fold`: bỏ dấu + chữ thường từng ký tự, giữ số ký tự (trừ "İ", như Python).
pub fn fold(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    for c in s.chars() {
        if c.is_ascii() {
            ra.push(c.to_ascii_lowercase());
            continue;
        }
        let (mut goc, mut so) = (c, 0);
        decompose_canonical(c, |x| {
            if !la_dau_roi(x) {
                goc = doi_d(x);
                so += 1;
            }
        });
        ra.extend(if so == 1 { goc } else { c }.to_lowercase());
    }
    ra
}

/// `extract.norm_name`
pub fn norm_name(s: &str) -> String {
    cat(&gop_trang(&strip_accents(s))).to_uppercase()
}

/// `extract.clean_upper_name`
pub fn clean_upper_name(s: &str) -> String {
    let giu = |c: char| c.is_ascii_alphabetic() || c == 'Đ' || c == 'đ' || ('À'..='ỹ').contains(&c) || py::la_trang(c);
    let sach: String = s.chars().map(|c| if giu(c) { c } else { ' ' }).collect();
    let mut ra = String::new();
    for t in py::cac_tu(&sach) {
        let hoa = t.to_uppercase();
        if py::dai(t) >= 2 && hoa == t && hoa.chars().any(|c| "AEIOUY".contains(c) || ('À'..='Ỹ').contains(&c)) {
            if !ra.is_empty() {
                ra.push(' ');
            }
            ra.push_str(t);
        }
    }
    ra
}

/// `validate._k`: khóa so địa danh
pub fn khoa_dia_danh(s: &str) -> String {
    let mut ra = String::new();
    for c in fold(&py::nfc(s)).chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            ra.push(c);
        } else if !ra.ends_with(' ') {
            ra.push(' ');
        }
    }
    cat(&ra).to_string()
}

/// `validate._names_close`: hai tên chuẩn hóa khác đúng một ký tự, hoặc hơn kém một ký tự
pub fn names_close(a: &str, b: &str) -> bool {
    let (a, b): (Vec<char>, Vec<char>) = (norm_name(a).chars().collect(), norm_name(b).chars().collect());
    if a.is_empty() || b.is_empty() || a == b || a.len() < 6 {
        return false;
    }
    if a.len() == b.len() {
        return a.iter().zip(&b).filter(|(x, y)| x != y).count() == 1;
    }
    let (ngan, dai) = if a.len() < b.len() { (&a, &b) } else { (&b, &a) };
    if dai.len() - ngan.len() != 1 {
        return false;
    }
    let chung = ngan.iter().zip(dai).take_while(|(x, y)| x == y).count();
    ngan.get(chung..) == dai.get(chung + 1..)
}

/// `validate._truncated_name`
pub fn ten_cut(a: &str, b: &str) -> bool {
    let (a, b) = (norm_name(a), norm_name(b));
    let (x, y): (Vec<&str>, Vec<&str>) = (py::cac_tu(&a).collect(), py::cac_tu(&b).collect());
    x.len() >= 2 && y.len() >= 2 && x != y && (x.starts_with(&y) || y.starts_with(&x))
}

re!(ONG_BA, r"^(?:ông|bà)(?:~+|[.:]~*)");
/// Dấu thanh (NFD) của doi_chieu_chu._DAU.
const DAU_THANH: &str = "\u{300}\u{301}\u{303}\u{309}\u{323}";

/// `doi_chieu_chu.normalize_name`: khóa so tên chủ
pub fn chu_chuan(s: &str) -> String {
    let s = py::casefold(&noi_tu(&py::nfc(s)));
    let s = cat(&ONG_BA.replace(&s, "")).to_string();
    if s.is_ascii() {
        return s;
    }
    // đặt dấu kiểu mới: òa → oà, òe → oè, ùy → uỳ
    let mut d: Vec<char> = s.nfd().collect();
    let mut i = 0;
    while let Some(&[a, b, c]) = d.get(i..i + 3) {
        let cap = ("oO".contains(a) && "aAeE".contains(c)) || ("uU".contains(a) && "yY".contains(c));
        if cap && DAU_THANH.contains(b) {
            d.swap(i + 1, i + 2);
            i += 3;
        } else {
            i += 1;
        }
    }
    d.into_iter().nfc().collect()
}

/// `doi_chieu_chu.plain_name`
pub fn chu_khong_dau(s: &str) -> String {
    noi_tu(&bo_dau(chu_chuan(s).nfd()))
}

/// `(?<!\w)k(?!\w)` có trong `s` (k không rỗng).
fn chua_ca_tu(s: &str, k: &str) -> bool {
    s.char_indices().any(|(i, _)| {
        s.get(i..).is_some_and(|t| t.starts_with(k))
            && !s.get(..i).is_some_and(|t| t.ends_with(py::la_tu))
            && !s.get(i + k.len()..).is_some_and(|t| t.starts_with(py::la_tu))
    })
}

/// `doi_chieu_chu.mismatch_kind`
pub fn kieu_lech(ten_don: &str, ten_hien: &str) -> Option<&'static str> {
    let (a, b) = (chu_chuan(ten_don), chu_chuan(ten_hien));
    if a.is_empty() || a == b {
        return None;
    }
    let (ka, kb) = (chu_khong_dau(ten_don), chu_khong_dau(ten_hien));
    if ka == kb {
        return Some("khac_cach_viet");
    }
    if !ka.is_empty() && !kb.is_empty() && (chua_ca_tu(&kb, &ka) || chua_ca_tu(&ka, &kb)) {
        return Some("chua_nhau");
    }
    Some("khac_nguoi")
}
