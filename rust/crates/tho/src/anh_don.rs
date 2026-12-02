//! Việc `anh_don` của máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, GĐ F 02/12/2026): một mặt thẻ CCCD
//! trình duyệt đã cắt sẵn mà máy chủ vừa nhận vào đơn đang mở (POST nhap-don/anh — `tham_so` {don_id, loai, sha_goc, tep, doc_chu}).
//! Máy thợ tải thẻ (GET /tho/tep/{sha256}), xoay đúng chiều (`anh::xoay_the`, lùi về vị trí mã QR — [`crate::anh::xoay_the`]), làm rõ
//! (`anh::lam_ro_the` = `cccd.lam_ro_the`), mã hóa JPEG q92 như `cccd.quet_the`, tải lên kho (PUT /nhap/tep/{sha256}); `doc_chu` (máy chủ
//! chưa đọc được QR) thì đọc lại QR trên thẻ đã làm rõ của cả hai mặt, không có thì đọc chữ in bằng RapidOCR bản Rust: chữ in mặt
//! trước + vùng MRZ mặt sau (`cccd.doc_cccd` nhánh chữ in — [`tach_chu`], [`tach_mrz`]). Báo xong bằng POST /tho/viec/{id}/anh-xong
//! (thân có `don_id` — tuyến chỉ có bản Rust). Máy thợ không có rapidocr / onnxruntime: vẫn làm rõ, bỏ phần đọc chữ.
//!
//! Ảnh CCCD chỉ nằm trong thư mục tạm `gtdd_anh_tho_*` của lượt làm (xóa ngay khi đọc xong) và trong bộ nhớ (docs/bao-mat-luu-tru.md
//! mục 6); không gọi LLM. Máy thợ Rust nhận MẶC ĐỊNH (người dùng chốt 02/12/2026 — khác `anh_trang`) và báo loại việc nhận ở
//! PUT /tho/thong-tin: trang Nhập đơn dựa vào đó nói có / chưa có máy thợ đọc chữ in.

use std::fs;
use std::path::Path;
use std::sync::Arc;

use cau_hinh::json::{J, Tu};
use regex::Regex;
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::anh::{TIEN_TO_TAM, TRAN_TAI};
use crate::giu_viec::GiuViec;
use crate::kho_dem::TamThoi;
use crate::may_chu::{Kq, Loi, MayChu, Viec};
use crate::viec::MoiTruong;

/// Loại việc máy thợ Rust nhận mặc định ở file này.
pub const LAM_ANH_DON: &[&str] = &["anh_don"];
/// `cccd.quet_the`: JPEG thẻ chất lượng 92.
const CHAT_LUONG: u8 = 92;

fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

fn la_sha(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

/// Việc `anh_don` đang giữ → "xong". Mất việc trước khi tải → Loi::Mat.
pub fn lam_anh_don(mt: &MoiTruong, giu: &GiuViec) -> Kq<&'static str> {
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc trước khi tải ảnh".into()));
    }
    let mc = Arc::clone(giu.mc());
    lam(&mc, giu.viec(), mt.thu_muc_tam.as_deref(), &mt.goc_du_an)
}

/// Thẻ đã xoay đúng chiều + làm rõ (BGR).
fn lam_ro(b: &[u8]) -> Kq<::anh::M8> {
    let rgb = ::anh::pil::mo(b).map_err(|e| Loi::GoiLa(format!("không giải được ảnh thẻ ({e})")))?;
    let mut bgr = ::anh::pil::dao_kenh(rgb);
    // xoay theo chiều kim đồng hồ = (360 - xoay) / 90 lần quay 90° ngược chiều; không chắc chiều → giữ như trình duyệt gửi
    let xoay = crate::anh::xoay_the(&bgr).unwrap_or(0);
    for _ in 0..((360 - xoay % 360) % 360) / 90 {
        bgr = bgr.xoay_90_nguoc();
    }
    Ok(::anh::lam_ro_the(&bgr))
}

/// Ảnh BGR → JPEG q92.
fn jpeg(bgr: &::anh::M8) -> Kq<Vec<u8>> {
    let rgb = ::anh::pil::dao_kenh(bgr.clone());
    let (w, h) = (
        u32::try_from(rgb.w).map_err(|_| Loi::GoiLa("cỡ thẻ".into()))?,
        u32::try_from(rgb.h).map_err(|_| Loi::GoiLa("cỡ thẻ".into()))?,
    );
    let mut ra = Vec::new();
    image::ImageEncoder::write_image(
        image::codecs::jpeg::JpegEncoder::new_with_quality(&mut ra, CHAT_LUONG),
        &rgb.d,
        w,
        h,
        image::ExtendedColorType::Rgb8,
    )
    .map_err(|e| Loi::GoiLa(format!("không mã hóa được JPEG thẻ ({e})")))?;
    Ok(ra)
}

/// Phần làm của việc (test gọi thẳng). Gói lạ → Loi::GoiLa; máy chủ lỗi → Loi::MayChu; việc không còn → Loi::Mat.
pub fn lam(mc: &MayChu, v: &Viec, thu_muc_tam: Option<&Path>, goc_du_an: &Path) -> Kq<&'static str> {
    let ts = v.tham_so();
    let don_id = match ts.lay("don_id") {
        Some(J::Nguyen(n)) if *n > 0 => *n,
        _ => return Err(Loi::GoiLa("việc ảnh đơn thiếu don_id".into())),
    };
    let loai = match ts.lay("loai").and_then(J::chu) {
        Some(l @ ("truoc" | "sau")) => l.to_string(),
        _ => return Err(Loi::GoiLa("việc ảnh đơn thiếu mặt thẻ".into())),
    };
    let tep: Vec<String> = ts
        .lay("tep")
        .and_then(J::ds)
        .map(|d| d.iter().filter_map(J::chu).filter(|s| la_sha(s)).map(str::to_string).collect())
        .unwrap_or_default();
    let sha_goc = match ts.lay("sha_goc").and_then(J::chu) {
        Some(s) if la_sha(s) && tep.first().map(String::as_str) == Some(s) => s.to_string(),
        _ => return Err(Loi::GoiLa("việc ảnh đơn thiếu tệp ảnh gốc".into())),
    };
    let doc_chu = ts.lay("doc_chu") == Some(&J::Dung(true));
    let mut anh = Vec::with_capacity(tep.len());
    {
        let tam = TamThoi::moi_tien_to(thu_muc_tam, TIEN_TO_TAM)?;
        for (i, s) in tep.iter().take(if doc_chu { 2 } else { 1 }).enumerate() {
            let f = tam.duong().join(format!("the_{i}"));
            match mc.tai_ve_toi_da(&format!("/api/v1/tho/tep/{s}"), &f, Some(TRAN_TAI)) {
                Err(Loi::Khac(c)) if c.starts_with("tệp dài quá") => return Err(Loi::GoiLa(format!("ảnh thẻ lớn quá trần ({c})"))),
                r => r?,
            }
            let b = fs::read(&f)?;
            if sha256_hex(&b) != *s {
                return Err(Loi::GoiLa("ảnh tải về không khớp sha256".into()));
            }
            anh.push(b);
        }
        // tam rơi khỏi tầm ở đây: ảnh CCCD không nằm lại đĩa máy thợ
    }
    let the = lam_ro(&anh[0])?;
    let (rong, cao) = (the.w, the.h);
    let b = jpeg(&the)?;
    let sha_moi = sha256_hex(&b);
    mc.goi(Method::PUT, &format!("/api/v1/nhap/tep/{sha_moi}"), None, Some(b), false)?;
    let mut t = Tu::default();
    t.dat("lan_nhan", v.lan_nhan.clone());
    t.dat("don_id", J::Nguyen(don_id));
    t.dat("loai", J::Chu(loai.clone()));
    t.dat("sha_goc", J::Chu(sha_goc));
    t.dat("sha_moi", J::Chu(sha_moi));
    t.dat("rong", J::Nguyen(i64::try_from(rong).unwrap_or(i64::MAX)));
    t.dat("cao", J::Nguyen(i64::try_from(cao).unwrap_or(i64::MAX)));
    if doc_chu {
        let khac = match anh.get(1) {
            Some(b) => lam_ro(b).ok(),
            None => None,
        };
        let (truoc, sau) = if loai == "truoc" {
            (Some(&the), khac.as_ref())
        } else {
            (khac.as_ref(), Some(&the))
        };
        if let Some(c) = doc_the(goc_du_an, truoc, sau) {
            t.dat("cccd", J::Tu(c));
        }
    }
    mc.goi_chi_rust(Method::POST, &format!("/api/v1/tho/viec/{}/anh-xong", v.id), &J::Tu(t))?;
    Ok("xong")
}

/// QR CCCD trên thẻ BGR → {so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon: 'qr'} (`cccd.tach_qr`).
fn qr(the: &::anh::M8) -> Option<Tu> {
    let chuoi = ::anh::doc_qr(the)?;
    let p: Vec<&str> = chuoi.split('|').map(str::trim).collect();
    if p.len() < 3 || p[0].len() != 12 || !p[0].bytes().all(|b| b.is_ascii_digit()) || p[2].is_empty() {
        return None;
    }
    let mut ns = p.get(3).copied().unwrap_or_default().to_string();
    if ns.len() == 8 && ns.bytes().all(|b| b.is_ascii_digit()) {
        ns = format!("{}/{}/{}", &ns[..2], &ns[2..4], &ns[4..]);
    }
    let mut t = Tu::default();
    t.dat("so", p[0]);
    t.dat("ho_ten", p[2].split_whitespace().collect::<Vec<_>>().join(" "));
    t.dat("ngay_sinh", ns);
    t.dat("gioi_tinh", p.get(4).copied().unwrap_or_default());
    t.dat("dia_chi", p.get(5).copied().unwrap_or_default());
    t.dat("nguon", "qr");
    Some(t)
}

/// Các dòng chữ RapidOCR của một thẻ BGR; thiếu rapidocr / OCR hỏng → None.
fn dong_ocr(goc_du_an: &Path, the: &::anh::M8) -> Option<Vec<String>> {
    let rgb = ::anh::pil::dao_kenh(the.clone());
    let a = ocr::Anh::moi(rgb.w, rgb.h, rgb.d).ok()?;
    let may = crate::anh::may_doc_chung(goc_du_an).ok()?;
    let mut may = may.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    may.khung_dong(&a).ok().map(|d| d.into_iter().map(|x| x.0).collect())
}

/// `cccd.doc_cccd` trên hai thẻ đã làm rõ: QR trước (mặt trước rồi mặt sau), không có thì chữ in — MRZ mặt sau (số, ngày sinh, tên không
/// dấu chọn đúng dòng họ tên) + chữ in mặt trước, `nguon` 'ocr'.
pub fn doc_the(goc_du_an: &Path, truoc: Option<&::anh::M8>, sau: Option<&::anh::M8>) -> Option<Tu> {
    if let Some(t) = [truoc, sau].into_iter().flatten().find_map(qr) {
        return Some(t);
    }
    let mrz = sau.and_then(|s| dong_ocr(goc_du_an, s)).and_then(|d| tach_mrz(&d));
    let ten_mrz = mrz.as_ref().map(|m| m.ten.clone()).unwrap_or_default();
    let chu = truoc.and_then(|t| dong_ocr(goc_du_an, t)).and_then(|d| tach_chu(&d, &ten_mrz));
    let khong_rong = |s: &String| !s.is_empty();
    let so = chu
        .as_ref()
        .map(|c| c.so.clone())
        .filter(khong_rong)
        .or_else(|| mrz.as_ref().map(|m| m.so.clone()))
        .unwrap_or_default();
    let ten = chu.as_ref().map(|c| c.ho_ten.clone()).unwrap_or_default();
    let ngay = chu
        .as_ref()
        .map(|c| c.ngay_sinh.clone())
        .filter(khong_rong)
        .or_else(|| mrz.as_ref().map(|m| m.ngay_sinh.clone()))
        .unwrap_or_default();
    if so.is_empty() && ten.is_empty() && ngay.is_empty() {
        return None;
    }
    let mut t = Tu::default();
    t.dat("so", so);
    t.dat("ho_ten", ten);
    t.dat("ngay_sinh", ngay);
    t.dat("nguon", "ocr");
    Some(t)
}

// ---------------------------------------------------------------- tách chữ in (cccd.py: tach_chu, tach_mrz và hàm phụ)

/// Mẫu cố định trong mã (test kiểm cả năm mẫu); mẫu hỏng thì không khớp gì.
fn re(m: &str) -> Regex {
    Regex::new(m).unwrap_or_else(|_| Regex::new(r"[^\s\S]").unwrap_or_else(|_| unreachable!()))
}

/// Kết quả MRZ mặt sau.
#[derive(Debug, Default, PartialEq)]
pub struct Mrz {
    pub so: String,
    /// tên không dấu, liền (chỉ để so với dòng họ tên mặt trước)
    pub ten: String,
    pub ngay_sinh: String,
}

/// Kết quả chữ in mặt trước.
#[derive(Debug, Default, PartialEq)]
pub struct Chu {
    pub so: String,
    pub ho_ten: String,
    pub ngay_sinh: String,
}

/// `_la_ten`: chỉ chữ cái + khoảng trắng, ≥ 2 từ, ≥ 4 chữ cái, ≥ 80 % chữ hoa.
fn la_ten(s: &str) -> bool {
    let s = s.split_whitespace().collect::<Vec<_>>().join(" ");
    let chu: Vec<char> = s.chars().filter(|c| c.is_alphabetic()).collect();
    s.split(' ').count() >= 2
        && s.chars().all(|c| c.is_alphabetic() || c == ' ')
        && chu.len() >= 4
        && chu.iter().filter(|c| c.is_uppercase()).count() as f64 >= 0.8 * chu.len() as f64
}

/// `_so_trong`: số CCCD 12 chữ số bắt đầu bằng 0 (dãy chữ số đứng riêng, sau khi bỏ dấu cách / chấm / phẩy / gạch xen giữa các chữ số);
/// dòng MRZ (có '<') bỏ qua.
fn so_trong(d: &str) -> String {
    if d.contains('<') {
        return String::new();
    }
    let c: Vec<char> = d.chars().collect();
    // _GIUA_SO: bỏ cụm [\s.,-]+ nằm giữa hai chữ số
    let mut gon = String::with_capacity(d.len());
    let mut i = 0;
    while i < c.len() {
        let x = c[i];
        if (x.is_whitespace() || matches!(x, '.' | ',' | '-')) && i > 0 && c[i - 1].is_ascii_digit() {
            let mut j = i;
            while j < c.len() && (c[j].is_whitespace() || matches!(c[j], '.' | ',' | '-')) {
                j += 1;
            }
            if j < c.len() && c[j].is_ascii_digit() {
                i = j;
                continue;
            }
        }
        gon.push(x);
        i += 1;
    }
    // SO_RE (?<!\d)(0\d{11})(?!\d): dãy chữ số dài đúng 12, mở đầu bằng 0
    let mut dau = None;
    let mut ky: Vec<char> = gon.chars().collect();
    ky.push(' ');
    for (k, x) in ky.iter().enumerate() {
        match (x.is_ascii_digit(), dau) {
            (true, None) => dau = Some(k),
            (false, Some(a)) => {
                if k - a == 12 && ky[a] == '0' {
                    return ky[a..k].iter().collect();
                }
                dau = None;
            }
            _ => {}
        }
    }
    String::new()
}

fn la_hoa(s: &str) -> bool {
    s.chars().any(char::is_alphabetic) && !s.chars().any(char::is_lowercase)
}

/// `_sua_ho`: "NGUYEN / NGUYÊN …" ở vị trí họ → "NGUYỄN".
fn sua_ho(ten: &str) -> String {
    let mut tu: Vec<String> = ten.split_whitespace().map(str::to_string).collect();
    if let Some(h) = tu.first_mut()
        && loi::chu::fold(h).to_uppercase() == "NGUYEN"
        && h != "NGUYỄN"
        && la_hoa(h)
    {
        *h = "NGUYỄN".to_string();
    }
    tu.join(" ")
}

/// `_gon_ten`: bỏ dấu, chữ hoa, chỉ giữ A–Z.
fn gon_ten(s: &str) -> String {
    loi::chu::fold(s).to_uppercase().chars().filter(char::is_ascii_uppercase).collect()
}

/// `_ngay_mrz`: YYMMDD → dd/mm/yyyy (năm lớn hơn năm nay thuộc thế kỷ trước); ngày vô lý → ''.
fn ngay_mrz(s: &str) -> String {
    use chrono::Datelike;
    let so = |a: usize| s.get(a..a + 2).and_then(|x| x.parse::<i32>().ok());
    let (Some(yy), Some(mm), Some(dd)) = (so(0), so(2), so(4)) else {
        return String::new();
    };
    let nam = if 2000 + yy <= chrono::Local::now().year() {
        2000 + yy
    } else {
        1900 + yy
    };
    match chrono::NaiveDate::from_ymd_opt(nam, u32::try_from(mm).unwrap_or(0), u32::try_from(dd).unwrap_or(0)) {
        Some(_) => format!("{dd:02}/{mm:02}/{nam}"),
        None => String::new(),
    }
}

/// `_MRZ_SUA_SO`: chữ OCR hay nhầm thành số.
fn sua_so(s: &str) -> String {
    s.chars()
        .map(|c| match c {
            'O' | 'Q' | 'D' => '0',
            'I' | 'L' => '1',
            'B' => '8',
            'S' => '5',
            'Z' => '2',
            x => x,
        })
        .collect()
}

/// `tach_mrz`: các dòng chữ mặt sau → số CCCD (dòng 1), ngày sinh (dòng 2), tên không dấu (dòng 3); không thấy gì → None.
pub fn tach_mrz(dong: &[String]) -> Option<Mrz> {
    let so_re = re(r"IDVNM\d{10}(\d{12})");
    let ngay_re = re(r"^(\d{6})\d[MF<X]\d{7}VNM");
    let ten_re = re(r"^[A-Z<]{10,}$");
    let mut m = Mrz::default();
    for d in dong {
        let t: String = d
            .split_whitespace()
            .collect::<String>()
            .to_uppercase()
            .replace('«', "<<")
            .replace('‹', "<");
        if m.so.is_empty() && t.contains("IDVNM") {
            // t[:5] + t[5:].translate(_MRZ_SUA_SO)
            let (dau, sau) = t.split_at(t.char_indices().nth(5).map_or(t.len(), |x| x.0));
            if let Some(c) = so_re.captures(&format!("{dau}{}", sua_so(sau)))
                && let Some(s) = c.get(1)
                && s.as_str().starts_with('0')
            {
                m.so = s.as_str().to_string();
            }
        } else if m.ten.is_empty() && t.contains("<<") && !t.chars().any(|c| c.is_ascii_digit()) && ten_re.is_match(&t) {
            m.ten = t.replace('<', "");
        } else if m.ngay_sinh.is_empty() && !t.contains("IDVNM") {
            let cat = t.char_indices().nth(15).map_or(t.len(), |x| x.0);
            if let Some(c) = ngay_re.captures(&format!("{}{}", sua_so(&t[..cat]), &t[cat..]))
                && let Some(s) = c.get(1)
            {
                m.ngay_sinh = ngay_mrz(s.as_str());
            }
        }
    }
    (!m.so.is_empty() || !m.ten.is_empty() || !m.ngay_sinh.is_empty()).then_some(m)
}

/// `_ngay_sinh_chu`: ngày sinh dd/mm/yyyy cùng dòng / dòng sau nhãn "Ngày sinh / Date of birth" → '' khi không thấy.
fn ngay_sinh_chu(dong: &[String], ngay_re: &Regex) -> String {
    let nhan = re(r"ngay\s*sinh|date\s*of\s*birth");
    for (i, d) in dong.iter().enumerate() {
        if nhan.is_match(&loi::chu::fold(d)) {
            for u in dong.iter().skip(i).take(2) {
                if let Some(m) = ngay_re.find(u) {
                    let p: Vec<i32> = m.as_str().split('/').filter_map(|x| x.trim().parse().ok()).collect();
                    return match p.as_slice() {
                        [ng, th, nam] if (1..=31).contains(ng) && (1..=12).contains(th) && (1900..=2100).contains(nam) => {
                            format!("{ng:02}/{th:02}/{nam}")
                        }
                        _ => String::new(),
                    };
                }
            }
        }
    }
    String::new()
}

/// Phần sau dấu ':' đầu tiên (không có thì cả dòng).
fn sau_hai_cham(d: &str) -> &str {
    d.split_once(':').map_or(d, |x| x.1)
}

/// `tach_chu`: các dòng chữ mặt trước → số / họ tên / ngày sinh (thiếu thì rỗng); không thấy số lẫn họ tên → None.
pub fn tach_chu(dong: &[String], ten_mrz: &str) -> Option<Chu> {
    let ngay_re = re(r"\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4}");
    let nhan_ten = re(r"ho\s*(va|,?\s*chu\s*dem\s*va)?\s*ten|full\s*name");
    let quoc_hieu = re(r"CĂN CƯỚC|CÔNG DÂN|VIỆT NAM|CỘNG HÒA|IDENTITY");
    let (mut so, mut i_so) = (String::new(), None);
    for (i, d) in dong.iter().enumerate() {
        so = so_trong(d);
        if !so.is_empty() {
            i_so = Some(i);
            break;
        }
    }
    let gop = |s: &str| s.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut ten = String::new();
    if !ten_mrz.is_empty()
        && let Some(u) = dong.iter().map(|d| sau_hai_cham(d)).find(|u| la_ten(u) && gon_ten(u) == ten_mrz)
    {
        ten = gop(u);
    }
    if ten.is_empty()
        && let Some(i) = dong.iter().position(|d| nhan_ten.is_match(&loi::chu::fold(d)))
    {
        let d = &dong[i];
        let sau = d.split_once(':').map_or("", |x| x.1);
        if let Some(u) = std::iter::once(sau)
            .chain(dong.iter().skip(i + 1).take(2).map(String::as_str))
            .find(|u| la_ten(u))
        {
            ten = gop(u);
        }
    }
    if ten.is_empty()
        && let Some(i) = i_so
    {
        for d in &dong[i + 1..] {
            if ngay_re.is_match(d) {
                break;
            }
            if la_ten(d) && !quoc_hieu.is_match(&d.to_uppercase()) {
                ten = gop(d);
                break;
            }
        }
    }
    let ho_ten = if ten.is_empty() { String::new() } else { sua_ho(&ten) };
    (!so.is_empty() || !ho_ten.is_empty()).then(|| Chu {
        so,
        ho_ten,
        ngay_sinh: ngay_sinh_chu(dong, &ngay_re),
    })
}

#[cfg(test)]
mod test {
    use super::*;

    fn ds(d: &[&str]) -> Vec<String> {
        d.iter().map(|x| (*x).to_string()).collect()
    }

    #[test]
    fn so_trong_nhu_python() {
        assert_eq!(so_trong("Số / No.: 001.090 000-001"), "001090000001");
        assert_eq!(so_trong("0010900000012"), "");
        assert_eq!(so_trong("IDVNM<<001090000001"), "");
        assert_eq!(so_trong("so 123456789012"), "");
    }

    #[test]
    fn tach_chu_theo_nhan_va_mrz() {
        let dong = ds(&[
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
            "CĂN CƯỚC CÔNG DÂN",
            "Số / No.: 001090000001",
            "Họ và tên / Full name:",
            "NGUYEN VĂN THỬ",
            "Ngày sinh / Date of birth: 01/01/1990",
        ]);
        let c = tach_chu(&dong, "").unwrap();
        assert_eq!(
            c,
            Chu {
                so: "001090000001".into(),
                ho_ten: "NGUYỄN VĂN THỬ".into(),
                ngay_sinh: "01/01/1990".into()
            }
        );
        // tên MRZ chọn đúng dòng dù không có nhãn
        let c = tach_chu(&ds(&["TRẦN THỊ BÉ", "LÊ VĂN AN"]), "LEVANAN").unwrap();
        assert_eq!(c.ho_ten, "LÊ VĂN AN");
        assert!(tach_chu(&ds(&["không có gì"]), "").is_none());
    }

    #[test]
    fn tach_mrz_ba_dong() {
        let m = tach_mrz(&ds(&[
            "IDVNM0900000010001090000001<<1",
            "9001011M3001018VNM<<<<<<<<<<<8",
            "NGUYEN<<VAN<THU<<<<<<<<<<<<<<",
        ]))
        .unwrap();
        assert_eq!(
            m,
            Mrz {
                so: "001090000001".into(),
                ten: "NGUYENVANTHU".into(),
                ngay_sinh: "01/01/1990".into()
            }
        );
        // chữ OCR nhầm O / I trong phần số được sửa
        let m = tach_mrz(&[format!("IDVNM{}<<1", "0900000010001090000001".replace('0', "O"))]).unwrap();
        assert_eq!(m.so, "001090000001");
        assert!(tach_mrz(&ds(&["abc"])).is_none());
    }

    #[test]
    fn ngay_mrz_the_ky() {
        assert_eq!(ngay_mrz("900101"), "01/01/1990");
        assert_eq!(ngay_mrz("050230"), "");
        assert_eq!(ngay_mrz("050101"), "01/01/2005");
    }
}
