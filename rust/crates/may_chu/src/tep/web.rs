//! Bản web và trang đầu (trung_tam/routers/web.py, routers/trang_dau.py): không đăng nhập, không chạm CSDL.

use std::path::{Path, PathBuf};

use hyper::StatusCode;
use hyper::header::{self, HeaderName, HeaderValue};

use super::{TraTep, YeuCau, ban_app, file_response, kieu};
use crate::loi_api::{KHONG_CO, Kq, Loi, api};

/// bao_mat.CSP_WEB — HTML chưa tự đặt CSP (bản web) mang CSP này (LopBaoMat). Python đổi thì test_cua_rust_tep.py báo.
pub const CSP_WEB: &str = "default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client \
'sha256-ZbZBWX3amBkKSF6O2bl9Eiqzmt5BWNkAVeck3C8dXqM=' 'sha256-iDhjr2i8+q3aiCh/tYeY3PmR4x5AZATXrR9OJhrvsdY=' \
'sha256-rU03pKndxXdqrNF9E8R9jEmTIJwOWlj7OIw5QGlzrV8='; \
style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style; \
img-src 'self' data: blob: https://mt1.google.com https://server.arcgisonline.com https://tile.openstreetmap.org; \
connect-src 'self' https://accounts.google.com/gsi/; frame-src 'self' blob: https://accounts.google.com/gsi/; object-src 'none'; \
base-uri 'self'; form-action 'self'; frame-ancestors 'none'";
/// bao_mat.PERMISSIONS_WEB
pub const PERMISSIONS_WEB: &str = "camera=(self), microphone=(), geolocation=()";
/// trang_dau.CSP
const CSP_TRANG_DAU: &str =
    "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
const GOC_WEB: &str = "/lam-viec/";
const BASE_DUNG: &str = "<base href=\"/\">";
const META_BAN: &str = "banin-ban-web";
const CHUA_CO: &str = "Bản web chưa có trên máy chủ này.";
const TEP_TRANG_DAU: &str = "trung_tam/trang_dau.html";
/// trang_dau.TEXTS['vi']['dong_web']
const DONG_WEB: &str = "<li><b>Vào làm việc</b>: làm ngay trên trình duyệt, không cài gì. Đăng nhập bằng Gmail đã được quản trị viên cấp \
quyền; máy nhớ đăng nhập, bỏ không dùng quá 7 ngày hoặc bấm Đăng xuất mới phải đăng nhập lại.</li>";

/// Chữ trang đầu vi/en (trang_dau.TEXTS, #1046 đợt 149): tiếng Việt là bản gốc nguyên văn.
struct ChuTrangDau {
    lang: &'static str,
    phu: &'static str,
    vao_lam_viec: &'static str,
    dang_nhap_gmail: &'static str,
    ban_web: &'static str,
    sap_co: &'static str,
    tai_windows: &'static str,
    tai_android: &'static str,
    chua_phat_hanh: &'static str,
    ban: &'static str,
    dong_web: &'static str,
    dong_windows: &'static str,
    dong_android: &'static str,
}

const CHU_VI: ChuTrangDau = ChuTrangDau {
    lang: "vi",
    phu: "Hồ sơ đất đai",
    vao_lam_viec: "Vào làm việc",
    dang_nhap_gmail: "Đăng nhập bằng Gmail",
    ban_web: "Bản web",
    sap_co: "Sắp có",
    tai_windows: "Tải app Windows",
    tai_android: "Tải Bá Nin Quét (Android)",
    chua_phat_hanh: "Chưa phát hành",
    ban: "Bản {ban}",
    dong_web: DONG_WEB,
    dong_windows: "<li><b>App Windows</b>: các trang làm việc trong một cửa sổ riêng trên máy tính — giữ đăng nhập giữa các lần mở, tự báo khi có bản mới.</li>",
    dong_android: "<li><b>Bá Nin Quét</b>: chụp hồ sơ, CCCD và chữ ký bằng điện thoại Android. Mở tệp .apk trên điện thoại để cài; máy hỏi thì cho phép cài từ trình duyệt.</li>",
};

const CHU_EN: ChuTrangDau = ChuTrangDau {
    lang: "en",
    phu: "Land records",
    vao_lam_viec: "Open workspace",
    dang_nhap_gmail: "Sign in with Gmail",
    ban_web: "Web app",
    sap_co: "Coming soon",
    tai_windows: "Download Windows app",
    tai_android: "Download Bá Nin Scan (Android)",
    chua_phat_hanh: "Not released yet",
    ban: "Version {ban}",
    dong_web: "<li><b>Open workspace</b>: work right in the browser, nothing to install. Sign in with a Gmail account \
granted access by an administrator; this device stays signed in until 7 days without use or you sign out.</li>",
    dong_windows: "<li><b>Windows app</b>: the workspace pages in their own window on your computer — stays signed in between launches and tells you when a new version is out.</li>",
    dong_android: "<li><b>Bá Nin Scan</b>: photograph records, ID cards and signatures with an Android phone. Open the .apk file on the phone to install; allow installation from the browser if asked.</li>",
};

/// trang_dau.ngon_ngu: ?lang=vi|en thắng; không có thì Accept-Language — en chỉ khi English đứng trước tiếng Việt.
fn chu_trang_dau(yc: &YeuCau<'_>) -> &'static ChuTrangDau {
    let lang = form_urlencoded::parse(yc.dau.uri.query().unwrap_or_default().as_bytes())
        .find(|(k, _)| k == "lang")
        .map(|(_, v)| v.into_owned());
    match lang.as_deref() {
        Some("vi") => return &CHU_VI,
        Some("en") => return &CHU_EN,
        _ => {}
    }
    let accept = yc
        .dau
        .headers
        .get(header::ACCEPT_LANGUAGE)
        .map(|v| String::from_utf8_lossy(v.as_bytes()).to_lowercase())
        .unwrap_or_default();
    let (vi, en) = (accept.find("vi"), accept.find("en"));
    if en.is_some_and(|en| vi.is_none_or(|vi| en < vi)) {
        &CHU_EN
    } else {
        &CHU_VI
    }
}

const BO_DEM_LAU: &str = "public, max-age=31536000, immutable";

// ------------------------------------------------------------------------------------------------------------ tên miền
/// Ký tự quote(…, safe=":/%#?=@[]!$&'()*+,;") của RedirectResponse để nguyên (trừ `%`, `#`, `?`: đường dẫn / truy vấn mang chúng thì
/// Starlette giải mã / tách lại — nhường).
fn de_nguyen(s: &str) -> bool {
    s.bytes().all(|b| b.is_ascii_alphanumeric() || b"_.-~:/=@[]!$&'()*+,;".contains(&b))
}

/// web.chuyen_goc_web: mở bằng tên khác TRUNG_TAM_WEB_GOC → 307 sang đó, cùng đường dẫn + truy vấn.
fn chuyen_goc_web(yc: &YeuCau<'_>) -> Kq<Option<TraTep>> {
    let goc = &yc.app.cau_hinh.web_goc;
    if goc.is_empty() || yc.goc_url()? == *goc {
        return Ok(None);
    }
    let duong = yc.dau.uri.path();
    let hoi = yc.dau.uri.query().unwrap_or_default();
    if !de_nguyen(goc) || !de_nguyen(duong) || !de_nguyen(hoi) {
        return Err(Loi::Nhuong("đường dẫn chuyển tên có ký tự lạ"));
    }
    let dich = if hoi.is_empty() {
        format!("{goc}{duong}")
    } else {
        format!("{goc}{duong}?{hoi}")
    };
    TraTep::chuyen(&dich).map(Some)
}

// ------------------------------------------------------------------------------------------------------------ bản dựng
/// web.thu_muc_dung: thư mục bản dựng (đã resolve) có index.html → None khi chưa có.
fn thu_muc_dung(yc: &YeuCau<'_>) -> Option<PathBuf> {
    std::fs::canonicalize(&yc.app.cau_hinh.web_dist)
        .ok()
        .filter(|g| la_tep(&g.join("index.html")))
}

fn la_tep(p: &Path) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_file())
}

/// Path.read_text(encoding='utf-8'): dòng mới kiểu `\r\n` / `\r` thành `\n`. Không đọc được / không phải UTF-8 → nhường (Python lỗi 500).
fn doc_chu(p: &Path) -> Kq<String> {
    let chu = std::fs::read_to_string(p).map_err(|_| Loi::Nhuong("không đọc được tệp chữ"))?;
    Ok(chu.replace("\r\n", "\n").replace('\r', "\n"))
}

/// web._trang: index.html chèn `<base href="/lam-viec/">` (+ mã bản dựng) thay `<base href="/">`.
fn trang(yc: &YeuCau<'_>, goc: &Path) -> Kq<TraTep> {
    let html = doc_chu(&goc.join("index.html"))?;
    if !html.contains(BASE_DUNG) {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, CHUA_CO, None));
    }
    let mut dau = format!("<base href=\"{GOC_WEB}\">");
    let ma = yc.app.ban_web.ma();
    if !ma.is_empty() {
        dau.push_str(&format!("<meta name=\"{META_BAN}\" content=\"{ma}\">"));
    }
    Ok(TraTep::html(html.replacen(BASE_DUNG, &dau, 1))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::REFERRER_POLICY, HeaderValue::from_static("same-origin"))
        .dau(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static(CSP_WEB))
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("no-cache"))
        .dau(HeaderName::from_static("x-robots-tag"), HeaderValue::from_static("noindex"))
        .dau(
            HeaderName::from_static("permissions-policy"),
            HeaderValue::from_static(PERMISSIONS_WEB),
        ))
}

/// Một tệp trong bản dựng: FileResponse + nosniff, Referrer-Policy, Cache-Control.
fn tep_dung(tep: &Path, bo_dem: &'static str) -> Kq<TraTep> {
    let ten = tep.file_name().and_then(|t| t.to_str()).ok_or(Loi::Nhuong("tên tệp lạ"))?;
    let kieu = kieu::cua(ten)?;
    let f = std::fs::File::open(tep).map_err(|_| Loi::Nhuong("không mở được tệp bản dựng"))?;
    Ok(file_response(f, &kieu, None)?
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::REFERRER_POLICY, HeaderValue::from_static("same-origin"))
        .dau(header::CACHE_CONTROL, HeaderValue::from_static(bo_dem)))
}

/// Đường dẫn trong bản dựng chỉ gồm khúc thường (chữ, số, `._-~@+,!`, không `.` / `..`, không kết bằng dấu chấm) — dạng khác (Windows
/// cắt dấu chấm cuối, `..` ra ngoài thư mục, tên đặc biệt) để Python resolve.
fn duong_thuong(duong: &str) -> bool {
    duong
        .split('/')
        .all(|k| !k.is_empty() && !k.ends_with('.') && k.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-~@+,!".contains(&b)))
}

/// GET /lam-viec → 307 /lam-viec/
pub async fn vao(yc: &YeuCau<'_>) -> Kq<TraTep> {
    match chuyen_goc_web(yc)? {
        Some(tl) => Ok(tl),
        None => TraTep::chuyen(GOC_WEB),
    }
}

/// GET /lam-viec/{đường dẫn}
pub async fn tep(yc: &YeuCau<'_>) -> Kq<TraTep> {
    if let Some(tl) = chuyen_goc_web(yc)? {
        return Ok(tl);
    }
    let Some(goc) = thu_muc_dung(yc) else {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, CHUA_CO, None));
    };
    let duong = yc.phan(0)?;
    if duong.is_empty() || duong == "index.html" {
        return trang(yc, &goc);
    }
    if !duong_thuong(duong) {
        return Err(Loi::Nhuong("đường dẫn bản web lạ"));
    }
    if let Ok(tep) = std::fs::canonicalize(goc.join(duong))
        && tep.starts_with(&goc)
        && la_tep(&tep)
    {
        yc.khong_range()?;
        let bo_dem = if tep.parent() == Some(goc.join("assets").as_path()) {
            BO_DEM_LAU
        } else {
            "no-cache"
        };
        return tep_dung(&tep, bo_dem);
    }
    if duong.starts_with("assets/")
        && let Some(cu) = tep_ban_truoc(yc, duong)
    {
        yc.khong_range()?;
        return tep_dung(&cu, BO_DEM_LAU);
    }
    let cuoi = duong.rsplit('/').next().unwrap_or(duong);
    if duong.starts_with("assets/") || cuoi.contains('.') {
        return Err(api(StatusCode::NOT_FOUND, KHONG_CO, "Không có tệp này trong bản web.", None));
    }
    trang(yc, &goc) // đường của router trang (ra_soat_ocr, quan_tri/tt_nguoi…)
}

/// web._tep_ban_truoc: assets/<tệp> trong bản dựng của bản trước, ngay trong thư mục assets của nó.
fn tep_ban_truoc(yc: &YeuCau<'_>, duong: &str) -> Option<PathBuf> {
    let goc = std::fs::canonicalize(yc.app.cau_hinh.web_dist_cu.join("assets")).ok()?;
    let tep = std::fs::canonicalize(goc.parent()?.join(duong)).ok()?;
    (tep.parent() == Some(goc.as_path()) && la_tep(&tep)).then_some(tep)
}

// ------------------------------------------------------------------------------------------------------------ trang đầu
/// GET / — trang_dau.trang_dau
pub async fn trang_dau(yc: &YeuCau<'_>) -> Kq<TraTep> {
    if yc.dau.uri.query().unwrap_or_default().is_empty()
        && let Some(tl) = chuyen_goc_web(yc)?
    {
        return Ok(tl); // tên của app → tên của bản web; liên kết /?ghep= giữ nguyên
    }
    let chu = chu_trang_dau(yc);
    let co_web = thu_muc_dung(yc).is_some() && !yc.app.cau_hinh.google_web_client_id.is_empty();
    let nut_web = if co_web {
        format!(
            "<a class=\"nut chinh\" href=\"{GOC_WEB}\"><b>{}</b><span class=\"ban\">{}</span></a>",
            chu.vao_lam_viec, chu.dang_nhap_gmail
        )
    } else {
        format!(
            "<span class=\"nut tat\"><b>{}</b><span class=\"ban\">{}</span></span>",
            chu.ban_web, chu.sap_co
        )
    };
    let cap = [
        ("lang", chu.lang.to_string()),
        ("dang_vi", if chu.lang == "vi" { "dang".to_string() } else { String::new() }),
        ("dang_en", if chu.lang == "en" { "dang".to_string() } else { String::new() }),
        ("phu", chu.phu.to_string()),
        ("nut_web", nut_web),
        ("dong_web", if co_web { chu.dong_web.to_string() } else { String::new() }),
        ("dong_windows", chu.dong_windows.to_string()),
        ("dong_android", chu.dong_android.to_string()),
        (
            "nut_windows",
            nut(
                yc,
                ban_app::NEN_WINDOWS,
                chu.tai_windows,
                ".exe",
                if co_web { "" } else { "chinh" },
                chu,
            )?,
        ),
        ("nut_android", nut(yc, ban_app::NEN_ANDROID, chu.tai_android, ".apk", "", chu)?),
    ];
    let html = thay_mau(&doc_chu(Path::new(TEP_TRANG_DAU))?, &cap)?;
    Ok(TraTep::html(html)
        .dau(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static(CSP_TRANG_DAU))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::REFERRER_POLICY, HeaderValue::from_static("no-referrer"))
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("no-cache")))
}

/// trang_dau._nut: nút tải bản đang phát của một nền; chưa phát hành → nút mờ.
fn nut(yc: &YeuCau<'_>, nen: &str, ten: &str, kieu: &str, lop: &str, chu: &ChuTrangDau) -> Kq<String> {
    Ok(match ban_app::doc_ban(yc.app, nen)? {
        None => format!(
            "<span class=\"nut tat\"><b>{ten}</b><span class=\"ban\">{}</span></span>",
            chu.chua_phat_hanh
        ),
        Some(b) => format!(
            "<a class=\"nut {lop}\" href=\"/api/v1/ban-app/{nen}/bo-cai\"><b>{ten}</b><span class=\"ban\">{} · {kieu}</span></a>",
            chu.ban.replace("{ban}", &escape(&b.ban))
        ),
    })
}

/// html.escape(s, quote=True)
fn escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#x27;")
}

/// string.Template.substitute với đúng các tên trong `cap`; `$$` → `$`. Chỗ giữ lạ / tên thiếu (Python lỗi) → nhường.
fn thay_mau(mau: &str, cap: &[(&str, String)]) -> Kq<String> {
    const LA: Loi = Loi::Nhuong("mẫu trang đầu có chỗ giữ lạ");
    let mut ra = String::with_capacity(mau.len() + 1024);
    let mut con = mau;
    while let Some(i) = con.find('$') {
        ra.push_str(&con[..i]);
        let sau = &con[i + 1..];
        let (ten, het) = if let Some(s) = sau.strip_prefix('$') {
            ra.push('$');
            con = s;
            continue;
        } else if let Some(s) = sau.strip_prefix('{') {
            let j = s.find('}').ok_or(LA)?;
            (&s[..j], &s[j + 1..])
        } else {
            let j = sau.find(|c: char| !(c.is_ascii_alphanumeric() || c == '_')).unwrap_or(sau.len());
            (&sau[..j], &sau[j..])
        };
        if ten.is_empty() || ten.starts_with(|c: char| c.is_ascii_digit()) || !ten.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
            return Err(LA);
        }
        ra.push_str(&cap.iter().find(|(k, _)| *k == ten).ok_or(LA)?.1);
        con = het;
    }
    ra.push_str(con);
    Ok(ra)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn mau_nhu_template() {
        let cap = [("a", "X".to_string()), ("b_1", "Y".to_string())];
        assert_eq!(thay_mau("$a-${b_1}$$a $b_1.", &cap).unwrap(), "X-Y$a Y.");
        for m in ["$c", "$", "$ a", "${a", "$1", "${}"] {
            assert!(thay_mau(m, &cap).is_err(), "{m}");
        }
    }

    #[test]
    fn duong_va_escape() {
        assert!(duong_thuong("assets/a-1.js") && duong_thuong("ra_soat_ocr") && duong_thuong("quan_tri/tt_nguoi"));
        for d in ["a//b", "../x", "a/./b", "a.", "a b", "a\\b", "a:b", "ấ", "a/"] {
            assert!(!duong_thuong(d), "{d}");
        }
        assert_eq!(escape("<a href='x'>&\"</a>"), "&lt;a href=&#x27;x&#x27;&gt;&amp;&quot;&lt;/a&gt;");
        assert!(
            de_nguyen("https://a.b:1/lam-viec/x") && de_nguyen("ghep=1&a=b") && !de_nguyen("a b") && !de_nguyen("%41") && !de_nguyen("?")
        );
    }
}
