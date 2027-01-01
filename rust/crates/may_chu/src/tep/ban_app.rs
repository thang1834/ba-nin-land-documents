//! Bản app để app tự cập nhật (routers/ban_app.py — không đăng nhập) và gói mã của thư mục Bá Nin (routers/goi_ma.py — đăng nhập, không chặn
//! app cũ). ban.json / goi.json đọc như `json.loads` của Python chỉ ở dạng JSON chuẩn; dạng Python đọc khác (NaN, khóa trùng, chuỗi có
//! nửa cặp surrogate…) hay giá trị kiểu lạ → nhường.

use std::cmp::Ordering;
use std::path::{Path, PathBuf};

use hyper::StatusCode;
use hyper::header::{self, HeaderValue};

use super::kho::{TRAN_JSON_KHO, doc_co_tran};
use super::{TraTep, YeuCau, file_response, xong};
use crate::UngDung;
use crate::json_py::J;
use crate::loi_api::{KHONG_CO, Kq, Loi, api};
use crate::xac_thuc;

pub const NEN_WINDOWS: &str = "windows-x86_64";
pub const NEN_ANDROID: &str = "android-apk";
const TEN_BAN: &str = "ban.json";
const TEN_GOI_JSON: &str = "goi.json";
const CHUA_PHAT: &str = "Máy chủ chưa phát hành gói mã cho loại bản này — báo quản trị.";
const LA: Loi = Loi::Nhuong("ban.json / goi.json dạng lạ");

/// Nội dung tệp JSON: không mở được / không phải UTF-8 → None (Python bắt OSError, ValueError); JSON không chuẩn → nhường.
/// #1029: đọc có trần như JSON trong kho (kho::doc_co_tran, TRAN_JSON_KHO 16 MiB) — ban.json/goi.json thật chỉ vài trường,
/// cỡ KB, nên trần rộng hơn nhu cầu thật nhiều lần; tệp hỏng/phình bất thường vượt trần hay lỗi đọc giữa chừng thì
/// nhường Python thay vì nạp trọn vào RAM mỗi lượt gọi (tuyến ban-app không đăng nhập). Không đổi câu lỗi người dùng thấy.
fn doc_json(p: &Path) -> Kq<Option<J>> {
    doc_json_co_tran(p, TRAN_JSON_KHO)
}

fn doc_json_co_tran(p: &Path, tran: u64) -> Kq<Option<J>> {
    let Ok(mut f) = std::fs::File::open(p) else { return Ok(None) };
    let b = doc_co_tran(
        &mut f,
        tran,
        "không đọc được ban.json / goi.json",
        "ban.json / goi.json vượt trần đọc",
    )?;
    let Ok(chu) = String::from_utf8(b) else { return Ok(None) };
    if serde_json::from_str::<serde::de::IgnoredAny>(&chu).is_err() {
        return Err(LA);
    }
    let v = J::doc(&chu)?;
    if khoa_trung(&v) {
        return Err(LA);
    }
    Ok(Some(v))
}

fn khoa_trung(v: &J) -> bool {
    match v {
        J::Dict(ds) => ds
            .iter()
            .enumerate()
            .any(|(i, (k, x))| ds[..i].iter().any(|(k2, _)| k2 == k) || khoa_trung(x)),
        J::Ds(ds) => ds.iter().any(khoa_trung),
        _ => false,
    }
}

/// Tên tệp chỉ gồm chữ, số, `._+-` (không `.`, `..`): `thu_muc / tên` nằm ngay trong thư mục, tên vào URL / header nguyên dạng.
fn ten_thuong(t: &str) -> bool {
    !t.is_empty() && t != "." && t != ".." && t.bytes().all(|b| b.is_ascii_alphanumeric() || b"._+-".contains(&b))
}

fn la_tep(p: &Path) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_file())
}

/// `bool(v)` → chữ; giá trị đúng mà không phải chữ → nhường.
fn chu_neu_dung(v: &J) -> Kq<Option<String>> {
    match v {
        _ if !v.dung() => Ok(None),
        J::Chu(s) => Ok(Some(s.clone())),
        _ => Err(LA),
    }
}

/// Số nguyên JSON viết chuẩn (Python in lại y nguyên).
fn so_nguyen(s: &str) -> bool {
    let t = s.strip_prefix('-').unwrap_or(s);
    s == "0" || !t.is_empty() && !t.starts_with('0') && t.bytes().all(|b| b.is_ascii_digit())
}

// ------------------------------------------------------------------------------------------------------------ bản app
/// Bản đang phát của một nền.
pub struct Ban {
    pub ban: String,
    tep: PathBuf,
    ten: String,
    tt: J,
}

/// ban_app.so_ban: '0.2.0' / 'v0.2.0' → các số (đã bỏ số 0 đầu) để so; không phải dãy số → rỗng. Dạng int() của Python đọc được mà
/// bản Rust không chắc (dấu, `_`, khoảng trắng, chữ số ngoài ASCII) → nhường.
fn so_ban(s: &str) -> Kq<Vec<String>> {
    if !s.is_ascii() || s.contains(|c: char| c.is_ascii_control() && !c.is_ascii_whitespace()) {
        return Err(LA);
    }
    let s = s.trim();
    let mut ra = Vec::new();
    for x in s.strip_prefix('v').unwrap_or(s).split('.') {
        if !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit()) {
            let so = x.trim_start_matches('0');
            ra.push(if so.is_empty() { "0" } else { so }.to_string());
        } else if x.contains(|c: char| c.is_ascii_whitespace() || "+-_".contains(c)) {
            return Err(LA);
        } else {
            return Ok(Vec::new());
        }
    }
    Ok(ra)
}

fn so_sanh_ban(a: &[String], b: &[String]) -> Ordering {
    for (x, y) in a.iter().zip(b) {
        match x.len().cmp(&y.len()).then_with(|| x.cmp(y)) {
            Ordering::Equal => {}
            o => return o,
        }
    }
    a.len().cmp(&b.len())
}

/// ban_app.doc_ban: (ban.json, bộ cài) của một nền; chưa cấu hình / chưa phát hành / hỏng / `co` lệch cỡ tệp → None.
pub fn doc_ban(app: &UngDung, nen: &str) -> Kq<Option<Ban>> {
    let Some(goc) = &app.cau_hinh.ban_app else { return Ok(None) };
    if !nen_dung(nen) {
        return Ok(None);
    }
    let thu_muc = goc.join(nen);
    let Some(tt) = doc_json(&thu_muc.join(TEN_BAN))? else {
        return Ok(None);
    };
    if !tt.la_dict() {
        return Ok(None);
    }
    let J::Chu(ten) = tt.lay("tep") else { return Ok(None) };
    if !ten_thuong(ten) {
        return Err(LA);
    }
    let ban = match tt.lay("ban") {
        _ if !tt.co("ban") => return Ok(None),
        J::Chu(s) => s.clone(),
        _ => return Err(LA),
    };
    let tep = thu_muc.join(ten);
    if so_ban(&ban)?.is_empty() || !la_tep(&tep) {
        return Ok(None);
    }
    match tt.lay("co") {
        J::Trong => {}
        J::So(s) if so_nguyen(s) => {
            let Ok(m) = std::fs::metadata(&tep) else { return Ok(None) };
            if s.parse::<u64>().ok() != Some(m.len()) {
                return Ok(None);
            }
        }
        J::So(_) | J::Dung(_) => return Err(LA),
        _ => return Ok(None),
    }
    Ok(Some(Ban {
        ban,
        ten: ten.clone(),
        tep,
        tt,
    }))
}

/// ban_app.NEN: `[a-z0-9]+(-[a-z0-9_]+)+`
fn nen_dung(nen: &str) -> bool {
    let mut khuc = nen.split('-');
    let dau = khuc.next().unwrap_or_default();
    let mut con = khuc.peekable();
    !dau.is_empty()
        && dau.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
        && con.peek().is_some()
        && con.all(|k| !k.is_empty() && k.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_'))
}

/// GET /api/v1/ban-app/{nen}?ban=
pub async fn ban_moi(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let nen = yc.phan(0)?;
    let hoi = yc.tham_so("ban")?.unwrap_or_default();
    // Kênh thử (`&kenh=thu`, VH-7): chọn bản lớn hơn giữa hai thư mục — nhường Python; máy kênh ổn định không gửi `kenh` nên không đổi.
    if yc.tham_so("kenh")?.is_some() {
        return Err(Loi::Nhuong("kênh thử (kenh=)"));
    }
    let Some(b) = doc_ban(yc.app, nen)? else {
        return Ok(TraTep::byte(StatusCode::NO_CONTENT, Vec::new()));
    };
    if so_sanh_ban(&so_ban(&b.ban)?, &so_ban(&hoi)?) != Ordering::Greater {
        return Ok(TraTep::byte(StatusCode::NO_CONTENT, Vec::new()));
    }
    let notes = match b.tt.lay("ghi_chu") {
        v if !v.dung() => String::new(),
        J::Chu(s) => s.clone(),
        _ => return Err(LA),
    };
    let url = format!("{}/api/v1/ban-app/{nen}/tep/{}", yc.goc_url_for()?, b.ten);
    let mut tra = vec![
        ("version".to_string(), J::Chu(b.ban.clone())),
        ("notes".into(), J::Chu(notes)),
        ("url".into(), J::Chu(url)),
    ];
    if nen == NEN_ANDROID {
        let co = std::fs::metadata(&b.tep).map_err(|_| LA)?.len();
        tra.push(("size".into(), J::So(co.to_string())));
        if let Some(sha) = chu_neu_dung(b.tt.lay("sha256"))? {
            tra.push(("sha256".into(), J::Chu(sha)));
        }
    } else if let Some(ky) = chu_neu_dung(b.tt.lay("chu_ky"))? {
        tra.push(("signature".into(), J::Chu(ky)));
    } else {
        return Ok(TraTep::byte(StatusCode::NO_CONTENT, Vec::new()));
    }
    if let Some(luc) = chu_neu_dung(b.tt.lay("luc"))? {
        tra.push(("pub_date".into(), J::Chu(luc)));
    }
    Ok(TraTep::json(StatusCode::OK, json(&J::Dict(tra))?))
}

fn json(v: &J) -> Kq<Vec<u8>> {
    serde_json::to_vec(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// GET /api/v1/ban-app/{nen}/tep/{ten} — chỉ đúng tệp ban.json đang ghi.
pub async fn tep(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let ten = yc.phan(1)?;
    let Some(b) = doc_ban(yc.app, yc.phan(0)?)?.filter(|b| b.ten == ten) else {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, "Không có bản app này trên máy chủ.", None));
    };
    let kieu = if duoi(&b.ten).eq_ignore_ascii_case(".apk") {
        "application/vnd.android.package-archive"
    } else {
        "application/octet-stream"
    };
    let f = std::fs::File::open(&b.tep).map_err(|_| LA)?;
    file_response(f, kieu, Some(("attachment", ten)))
}

/// PurePath.suffix
fn duoi(ten: &str) -> &str {
    match ten.rfind('.') {
        Some(i) if i > 0 && i + 1 < ten.len() => &ten[i..],
        _ => "",
    }
}

/// GET /api/v1/ban-app/{nen}/bo-cai → 307 tới bộ cài đang phát.
pub async fn bo_cai(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let nen = yc.phan(0)?;
    let Some(b) = doc_ban(yc.app, nen)? else {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, "Máy chủ chưa phát hành bản app nào.", None));
    };
    TraTep::chuyen(&format!("{}/api/v1/ban-app/{nen}/tep/{}", yc.goc_url_for()?, b.ten))
}

// ------------------------------------------------------------------------------------------------------------ gói mã
/// goi_ma.LOAI: `BaNin(_RaSoat|_DoiTen|_KhongOCR)?(_Drive)?`
fn loai_dung(loai: &str) -> bool {
    let Some(con) = loai.strip_prefix("BaNin") else { return false };
    let con = ["_RaSoat", "_DoiTen", "_KhongOCR"]
        .iter()
        .find_map(|p| con.strip_prefix(p))
        .unwrap_or(con);
    con.is_empty() || con == "_Drive"
}

/// goi_ma.TEP: `[A-Za-z0-9][A-Za-z0-9._-]*\.zip`
fn tep_zip(t: &str) -> bool {
    t.len() > 4
        && t.ends_with(".zip")
        && t.starts_with(|c: char| c.is_ascii_alphanumeric())
        && t.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
}

/// goi.json đang phát: nội dung, các phần (ma, python, rust khi có), [(tên tệp, đường dẫn)].
struct Goi {
    tt: J,
    phan: Vec<&'static str>,
    tep: Vec<(String, PathBuf)>,
}

/// goi_ma.doc_goi: chưa cấu hình / chưa phát / hỏng / thiếu tệp → None.
fn doc_goi(app: &UngDung, loai: &str) -> Kq<Option<Goi>> {
    let Some(goc) = &app.cau_hinh.goi_ma else { return Ok(None) };
    if !loai_dung(loai) {
        return Ok(None);
    }
    let thu_muc = goc.join(loai);
    let Some(tt) = doc_json(&thu_muc.join(TEN_GOI_JSON))? else {
        return Ok(None);
    };
    if !tt.la_dict() {
        return Ok(None);
    }
    let phan: Vec<&'static str> = ["ma", "python"].into_iter().chain(tt.co("rust").then_some("rust")).collect();
    let mut tep: Vec<(String, PathBuf)> = Vec::new();
    for p in &phan {
        let x = tt.lay(p);
        let J::Chu(ten) = x.lay("tep") else { return Ok(None) };
        if !x.la_dict() || !tep_zip(ten) || !x.co("chu_ky") || !x.lay("chu_ky").dung() || !la_tep(&thu_muc.join(ten)) {
            return Ok(None);
        }
        tep.retain(|(t, _)| t != ten);
        tep.push((ten.clone(), thu_muc.join(ten)));
    }
    if tt.lay("loai").chu() != Some(loai) || !tt.co("phien_ban_sha") || !tt.lay("phien_ban_sha").dung() {
        return Ok(None);
    }
    Ok(Some(Goi { tt, phan, tep }))
}

/// Giá trị chép nguyên sang trả lời: chữ, đúng / sai, null, số nguyên viết chuẩn; kiểu khác (FastAPI viết lại số thực, dict…) → nhường.
fn don_gian(v: &J) -> Kq<J> {
    match v {
        J::Chu(_) | J::Dung(_) | J::Trong => Ok(v.clone()),
        J::So(s) if so_nguyen(s) => Ok(v.clone()),
        _ => Err(LA),
    }
}

/// GET /api/v1/goi-ma/{loai}
pub async fn goi_ma(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let (kn, _ai) = xac_thuc::vao_moi_ban(yc.app, yc.dau, false).await?;
    let loai = yc.phan(0)?;
    let Some(Goi { tt, phan, .. }) = doc_goi(yc.app, loai)? else {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, CHUA_PHAT, None));
    };
    let goc = yc.goc_url_for()?;
    let mut tra = Vec::new();
    for k in ["loai", "ma_nguon", "phien_ban_sha", "ghi_chu", "luc"] {
        tra.push((k.to_string(), if tt.co(k) { don_gian(tt.lay(k))? } else { J::Chu(String::new()) }));
    }
    for p in phan {
        let x = tt.lay(p);
        let mut muc = Vec::new();
        for k in ["tep", "sha256", "co", "chu_ky"] {
            if x.co(k) {
                muc.push((k.to_string(), don_gian(x.lay(k))?));
            }
        }
        let ten = x.lay("tep").chu().ok_or(LA)?;
        muc.push(("url".into(), J::Chu(format!("{goc}/api/v1/goi-ma/{loai}/tep/{ten}"))));
        if p != "ma" {
            muc.push((
                "dau".into(),
                if x.co("dau") {
                    don_gian(x.lay("dau"))?
                } else {
                    J::Chu(String::new())
                },
            ));
        }
        tra.push((p.to_string(), J::Dict(muc)));
    }
    let than = json(&J::Dict(tra))?;
    xong(kn).await?;
    Ok(TraTep::json(StatusCode::OK, than))
}

/// GET /api/v1/goi-ma/{loai}/tep/{ten}
pub async fn tep_goi_ma(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let (kn, _ai) = xac_thuc::vao_moi_ban(yc.app, yc.dau, false).await?;
    let ten = yc.phan(1)?;
    let Some(duong) = doc_goi(yc.app, yc.phan(0)?)?.and_then(|g| g.tep.into_iter().find(|(t, _)| t == ten).map(|x| x.1)) else {
        return Err(api(
            StatusCode::NOT_FOUND,
            KHONG_CO,
            "Không có tệp này trong gói mã đang phát.",
            None,
        ));
    };
    let f = std::fs::File::open(&duong).map_err(|_| LA)?;
    // #1034: gói mã tải có đăng nhập không đệm, như routers/goi_ma.py tep_goi_ma
    let tl = file_response(f, "application/zip", Some(("attachment", ten)))?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    xong(kn).await?;
    Ok(tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn so_ban_nhu_python() {
        let s = |x: &str| so_ban(x).map(|v| v.join("."));
        assert_eq!(s("0.2.0").unwrap(), "0.2.0");
        assert_eq!(s(" v01.10 ").unwrap(), "1.10");
        for x in ["", "x", "1.a", "1..2", "V1"] {
            assert_eq!(s(x).unwrap(), "", "{x}");
        }
        for x in ["1. 2", "+1", "1_0", "-1", "١", "1\x1f"] {
            assert!(s(x).is_err(), "{x}");
        }
        let v = |x: &str| so_ban(x).unwrap();
        assert_eq!(so_sanh_ban(&v("0.10.0"), &v("0.9.9")), Ordering::Greater);
        assert_eq!(so_sanh_ban(&v("1.0"), &v("1.0.0")), Ordering::Less);
        assert_eq!(so_sanh_ban(&v("1.0"), &v("")), Ordering::Greater);
        assert_eq!(so_sanh_ban(&v("2"), &v("002")), Ordering::Equal);
    }

    #[test]
    fn doc_json_co_tran_1029() {
        // #1029: JSON thường đọc nguyên kết quả, đúng trần vẫn đọc, vượt trần nhường Python, tệp thiếu vẫn None.
        let goc = std::env::temp_dir().join(format!("banin_ban_app_tran_{}", std::process::id()));
        std::fs::create_dir_all(&goc).unwrap();
        let p = goc.join("ban.json");
        std::fs::write(&p, r#"{"ban":"0.2.0"}"#).unwrap(); // 15 byte
        let v = doc_json(&p).unwrap().unwrap();
        assert_eq!(v.lay("ban").chu(), Some("0.2.0"));
        assert!(doc_json_co_tran(&p, 15).unwrap().is_some());
        assert!(matches!(
            doc_json_co_tran(&p, 14),
            Err(Loi::Nhuong("ban.json / goi.json vượt trần đọc"))
        ));
        assert!(doc_json(&goc.join("khong-co.json")).unwrap().is_none());
        // Không phải UTF-8 vẫn None như cũ (Python bắt ValueError).
        std::fs::write(&p, b"\xff\xfe{}").unwrap();
        assert!(doc_json(&p).unwrap().is_none());
        let _ = std::fs::remove_dir_all(&goc);
    }

    #[test]
    fn mau_ten() {
        assert!(nen_dung("android-apk") && nen_dung("windows-x86_64") && nen_dung("a-b-c"));
        for n in ["android", "-a", "a-", "A-b", "a--b", "a-b_-", "a_b-c", ""] {
            assert!(!nen_dung(n), "{n}");
        }
        assert!(loai_dung("BaNin") && loai_dung("BaNin_RaSoat_Drive") && loai_dung("BaNin_Drive"));
        assert!(!loai_dung("BaNin_Drive_RaSoat") && !loai_dung("BaNinX") && !loai_dung("banin"));
        assert!(tep_zip("a.zip") && tep_zip("ma_1.2-x.zip") && !tep_zip(".zip") && !tep_zip("_a.zip") && !tep_zip("a.ZIP"));
        assert_eq!((duoi("a.APK"), duoi(".apk"), duoi("a."), duoi("a")), (".APK", "", "", ""));
        assert!(so_nguyen("0") && so_nguyen("-12") && !so_nguyen("-0") && !so_nguyen("01") && !so_nguyen("1.0") && !so_nguyen(""));
    }
}
