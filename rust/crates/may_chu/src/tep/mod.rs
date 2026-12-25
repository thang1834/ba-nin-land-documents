//! Tuyến phát tệp (nhóm C1a): bản web `/lam-viec/…`, trang đầu `/`, bộ cài app, gói mã, tệp trong kho tệp. Khác bảng [`crate::tuyen::BANG`]
//! (thân JSON): trả lời là tệp hay trang HTML với header của từng lớp Starlette (`FileResponse`, `Response`, `HTMLResponse`,
//! `RedirectResponse`). Tệp phát dạng luồng ([`luong::LuongTep`]), không đọc cả tệp vào bộ nhớ; người tải ngắt thì tệp đóng ngay.
//!
//! Công tắc: tên `GET <mẫu>` như tuyến đọc, đứng sau tuyến đọc và tuyến ghi; chế độ `so` là Python (luồng tệp không so được).
//! Đường dẫn có `%` không khớp bảng (Starlette khớp đường đã giải mã). `FileResponse` nhận Range (206 / 416, nhiều khoảng): yêu cầu có
//! Range ở các tuyến đó thì nhường Python.

mod ban_app;
mod ban_tho;
mod bao_cao;
pub(crate) mod chia;
pub(crate) mod ghep_pdf;
pub(crate) mod goi;
pub(crate) mod goi_zip;
pub(crate) mod ho_so;
pub(crate) mod kho;
mod kieu;
mod luong;
mod ra_soat_anh;
mod tho;
pub(crate) mod tiep_nhan;
mod web;

use std::pin::Pin;
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use axum::body::Body;
use hyper::header::{self, HeaderName, HeaderValue};
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use md5::{Digest, Md5};

use crate::cong_tac::CheDo;
use crate::csdl::KetNoi;
use crate::loi_api::{Kq, Loi, loai_csdl};
use crate::xac_thuc::{self, Ai};
use crate::{HAN_TUYEN, TuIp, UngDung, chuyen_tiep, ghi, tuyen, tuyen_ghi};

pub use luong::LuongTep;

pub type KetQua<'a> = Pin<Box<dyn Future<Output = Kq<TraTep>> + Send + 'a>>;

pub struct TuyenTep {
    /// Mẫu đường dẫn: `{id}` số nguyên không âm, `{chu}` một khúc bất kỳ, `{*}` phần còn lại (cả `/`, có thể rỗng).
    pub duong: &'static str,
    /// Tên trong file công tắc.
    pub ten: &'static str,
    /// Thiết bị máy thợ được gọi (xac_thuc.TUYEN_CUA_THO).
    cho_tho: bool,
    /// GET có ghi (nhật ký mỗi lượt tải): công tắc coi là tuyến ghi — mặc định Python, `so` → Python.
    ghi: bool,
    lam: for<'a> fn(&'a YeuCau<'a>) -> KetQua<'a>,
}

macro_rules! tuyen_tep {
    ($duong:literal, $lam:expr) => {
        tuyen_tep!($duong, $lam, false)
    };
    ($duong:literal, $lam:expr, $cho_tho:literal) => {
        tuyen_tep!(@ $duong, $lam, $cho_tho, false)
    };
    // GET có ghi CSDL
    ($duong:literal, $lam:expr, ghi) => {
        tuyen_tep!(@ $duong, $lam, false, true)
    };
    // GET có ghi CSDL, chỉ thiết bị máy thợ được gọi (goi)
    ($duong:literal, $lam:expr, $cho_tho:literal, ghi) => {
        tuyen_tep!(@ $duong, $lam, $cho_tho, true)
    };
    (@ $duong:literal, $lam:expr, $cho_tho:literal, $ghi:literal) => {
        TuyenTep {
            duong: $duong,
            ten: concat!("GET ", $duong),
            cho_tho: $cho_tho,
            ghi: $ghi,
            lam: |yc| Box::pin($lam(yc)),
        }
    };
}

/// Chỉ GET. Tuyến `ghi` ghi nhật ký mỗi lượt tải, hay lượt xem giấy tờ gộp theo giờ (kho::ghi_xem — BM-7), một giao dịch, commit trước
/// khi phát. `/dia-ban/{id}/tep/tai` với `phu_quy_chu` (xlsx phủ quy chủ) nhường Python; xem rust/README.md.
pub const BANG: &[TuyenTep] = &[
    tuyen_tep!("/", web::trang_dau),
    tuyen_tep!("/lam-viec", web::vao),
    tuyen_tep!("/lam-viec/{*}", web::tep),
    tuyen_tep!("/api/v1/ban-app/{chu}", ban_app::ban_moi),
    tuyen_tep!("/api/v1/ban-app/{chu}/tep/{chu}", ban_app::tep),
    tuyen_tep!("/api/v1/ban-app/{chu}/bo-cai", ban_app::bo_cai),
    tuyen_tep!("/api/v1/goi-ma/{chu}", ban_app::goi_ma),
    tuyen_tep!("/api/v1/goi-ma/{chu}/tep/{chu}", ban_app::tep_goi_ma),
    tuyen_tep!("/api/v1/don/{id}/tep/{chu}", kho::tep_don, ghi),
    tuyen_tep!("/api/v1/don-mo/{id}/anh/{chu}", kho::anh_don_mo, ghi),
    tuyen_tep!("/api/v1/so-theo-doi/{id}/ho-so/tep/{id}", kho::tep_ho_so, ghi),
    tuyen_tep!("/api/v1/tho/tep/{chu}", kho::tep_tho, true),
    tuyen_tep!("/api/v1/tho/ban-rust", ban_tho::ban_rust, true),
    tuyen_tep!("/api/v1/tho/ban-rust/{chu}/tep/{chu}", ban_tho::tep, true),
    tuyen_tep!("/api/v1/tho/viec/{id}/goi", goi::goi, true, ghi),
    tuyen_tep!("/api/v1/bao-cao/{id}/tai", bao_cao::tai, ghi),
    tuyen_tep!("/api/v1/bao-cao/{id}/thong-bao", bao_cao::thong_bao, ghi),
    tuyen_tep!("/api/v1/bao-cao/{id}/ho-so", ho_so::tai_ho_so, ghi),
    tuyen_tep!("/api/v1/tai-zip-ho-so/{chu}", ho_so::tai_bang_ve, ghi),
    tuyen_tep!("/api/v1/tai-zip-chia/{chu}", chia::tai_bang_ve, ghi),
    tuyen_tep!("/api/v1/phien-ocr/{id}/chia-gop/{chu}/zip", chia::tai_zip, ghi),
    tuyen_tep!("/api/v1/tiep-nhan/{id}/trang/{id}/anh", tiep_nhan::anh_trang, ghi),
    tuyen_tep!("/api/v1/ra-soat-dong/{id}/anh", ra_soat_anh::anh, ghi),
    tuyen_tep!("/api/v1/viec/{id}/anh/{chu}", tho::anh_ke_hoach),
    tuyen_tep!("/api/v1/dia-ban/{id}/tep/tai", tho::tai_tep_dia_ban, ghi),
];

/// Tuyến tệp có ghi CSDL (công tắc coi là tuyến ghi).
pub fn la_ghi(ten: &str) -> bool {
    BANG.iter().any(|t| t.ghi && t.ten == ten)
}

/// Chỗ của tuyến tệp thứ `i` trong công tắc (sau tuyến đọc và tuyến ghi — lib.rs xếp tên theo thứ tự đó).
fn cho_cong_tac(i: usize) -> usize {
    tuyen::BANG.len() + tuyen_ghi::BANG.len() + i
}

/// Tuyến khớp đường dẫn (nguyên văn) kèm các khúc ở chỗ `{…}`.
pub fn tim(duong: &str) -> Option<(usize, Vec<String>)> {
    if duong.contains('%') {
        return None;
    }
    BANG.iter().enumerate().find_map(|(i, t)| Some((i, khop(t.duong, duong)?)))
}

fn khop(mau: &str, duong: &str) -> Option<Vec<String>> {
    let mut phan = Vec::new();
    let (mut a, mut b) = (mau.split('/'), duong.split('/'));
    loop {
        match (a.next(), b.next()) {
            (None, None) => return Some(phan),
            (Some("{*}"), Some(x)) => {
                phan.push(std::iter::once(x).chain(b).collect::<Vec<_>>().join("/"));
                return a.next().is_none().then_some(phan);
            }
            (Some("{id}"), Some(x)) if !x.is_empty() && x.len() <= 18 && x.bytes().all(|c| c.is_ascii_digit()) => phan.push(x.into()),
            (Some("{chu}"), Some(x)) if !x.is_empty() => phan.push(x.into()),
            (Some(m), Some(x)) if m == x => {}
            _ => return None,
        }
    }
}

pub struct YeuCau<'a> {
    pub app: &'a UngDung,
    pub dau: &'a Parts,
    phan: Vec<String>,
    cho_tho: bool,
}

impl YeuCau<'_> {
    fn phan(&self, i: usize) -> Kq<&str> {
        self.phan.get(i).map(String::as_str).ok_or(Loi::Nhuong("thiếu khúc đường dẫn"))
    }

    fn so(&self, i: usize) -> Kq<i64> {
        self.phan(i)?.parse().map_err(|_| Loi::Nhuong("khúc đường dẫn không phải số"))
    }

    async fn vao(&self) -> Kq<(KetNoi, Ai)> {
        xac_thuc::vao(self.app, self.dau, self.cho_tho, false).await
    }

    /// FileResponse tự làm Range (206 / 416 / nhiều khoảng): để Python.
    fn khong_range(&self) -> Kq<()> {
        if self.dau.headers.contains_key(header::RANGE) {
            Err(Loi::Nhuong("có Range"))
        } else {
            Ok(())
        }
    }

    /// Tham số truy vấn `ten` (một lần); lặp → nhường.
    fn tham_so(&self, ten: &str) -> Kq<Option<String>> {
        let mut co = form_urlencoded::parse(self.dau.uri.query().unwrap_or_default().as_bytes()).filter(|(k, _)| k == ten);
        let gt = co.next().map(|(_, v)| v.into_owned());
        if co.next().is_some() {
            return Err(Loi::Nhuong("tham số lặp"));
        }
        Ok(gt)
    }

    /// `scheme://host` của request.url bản Python thấy: scheme theo X-Forwarded-Proto (uvicorn tin cửa ở 127.0.0.1), host theo Host.
    /// Host lạ, thiếu → nhường.
    fn goc_url(&self) -> Kq<String> {
        let tu_xa = self
            .dau
            .extensions
            .get::<TuIp>()
            .is_some_and(|TuIp(ip)| !ip.to_canonical().is_loopback());
        let scheme = match self.dau.headers.get_all("x-forwarded-proto").iter().next_back() {
            _ if tu_xa => "http", // cửa thay X-Forwarded-Proto người gọi tự khai (chuyen_tiep.rs)
            None => "http",
            Some(v) => match v.to_str().map_err(|_| Loi::Nhuong("X-Forwarded-Proto lạ"))?.trim() {
                s @ ("http" | "https" | "ws" | "wss") => s,
                _ => "http",
            },
        };
        let host = self
            .dau
            .headers
            .get(header::HOST)
            .and_then(|h| h.to_str().ok())
            .filter(|h| host_thuong(h))
            .ok_or(Loi::Nhuong("Host lạ"))?;
        Ok(format!("{scheme}://{host}"))
    }

    /// Gốc của `request.url_for(…)` (tuyến http): scheme `https` khi request.url an toàn (https / wss), không thì `http`.
    fn goc_url_for(&self) -> Kq<String> {
        let goc = self.goc_url()?;
        Ok(match goc.split_once("://") {
            Some(("https" | "wss", host)) => format!("https://{host}"),
            Some((_, host)) => format!("http://{host}"),
            None => goc,
        })
    }
}

/// Host chỉ gồm chữ, số, `.`, `-` và cổng hợp lệ (parse_host_header của Starlette giữ nguyên dạng này).
fn host_thuong(h: &str) -> bool {
    let (ten, cong) = h.split_once(':').map_or((h, None), |(a, b)| (a, Some(b)));
    !ten.is_empty()
        && ten.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
        && cong.is_none_or(|c| {
            let so = c.trim_start_matches('0');
            !c.is_empty()
                && c.bytes().all(|b| b.is_ascii_digit())
                && so.len() <= 5
                && (so.is_empty() || so.parse::<u32>().is_ok_and(|n| n <= 65535))
        })
}

/// Trả lời của một tuyến tệp, trước các header chung của các lớp bản Python.
pub struct TraTep {
    status: StatusCode,
    dau: Vec<(HeaderName, HeaderValue)>,
    than: Than,
    /// GET có ghi (bao_cao::commit): giao dịch commit ở [`chay`] sau hạn tuyến, trước khi phát.
    gd: Option<sqlx::Transaction<'static, sqlx::Postgres>>,
}

enum Than {
    Byte(Vec<u8>),
    Tep(LuongTep),
    /// Gói ZIP phát dạng luồng (goi_zip.rs).
    Goi(goi_zip::ThanGoi),
}

impl TraTep {
    fn byte(status: StatusCode, than: Vec<u8>) -> Self {
        Self {
            status,
            dau: Vec::new(),
            than: Than::Byte(than),
            gd: None,
        }
    }

    fn tep(luong: LuongTep) -> Self {
        Self {
            status: StatusCode::OK,
            dau: Vec::new(),
            than: Than::Tep(luong),
            gd: None,
        }
    }

    /// JSONResponse
    fn json(status: StatusCode, than: Vec<u8>) -> Self {
        Self::byte(status, than).dau(header::CONTENT_TYPE, HeaderValue::from_static("application/json"))
    }

    /// HTMLResponse
    fn html(than: String) -> Self {
        Self::byte(StatusCode::OK, than.into_bytes()).dau(header::CONTENT_TYPE, HeaderValue::from_static("text/html; charset=utf-8"))
    }

    /// RedirectResponse(url, 307): Location đã kiểm chỉ có ký tự quote() để nguyên.
    fn chuyen(url: &str) -> Kq<Self> {
        Ok(Self::byte(StatusCode::TEMPORARY_REDIRECT, Vec::new()).dau(header::LOCATION, gt(url)?))
    }

    fn dau(mut self, ten: HeaderName, gia_tri: impl Into<HeaderValue>) -> Self {
        self.dau.push((ten, gia_tri.into()));
        self
    }
}

/// Giá trị header (latin-1 ở bản Python); ký tự ngoài ASCII in được → nhường.
fn gt(s: &str) -> Kq<HeaderValue> {
    HeaderValue::from_str(s).map_err(|_| Loi::Nhuong("giá trị header lạ"))
}

/// Header của FileResponse (không Range): content-type (text/* thêm charset), accept-ranges, content-disposition khi có tên, content-length,
/// last-modified, etag (md5 của `str(st_mtime) + "-" + str(st_size)`).
fn file_response(tep: std::fs::File, kieu: &str, ten: Option<(&str, &str)>) -> Kq<TraTep> {
    let m = tep.metadata().map_err(|_| Loi::Nhuong("không đọc được tệp"))?;
    let co = m.len();
    let sua = m.modified().map_err(|_| Loi::Nhuong("không đọc được giờ sửa tệp"))?;
    let (mtime, giay) = mtime_py(sua)?;
    let etag = format!("\"{}\"", hex(&Md5::digest(format!("{mtime}-{co}"))));
    let mut tl = TraTep::tep(LuongTep::moi(tep, co))
        .dau(header::CONTENT_TYPE, gt(&kieu_co_charset(kieu))?)
        .dau(header::ACCEPT_RANGES, HeaderValue::from_static("bytes"));
    if let Some((cach, ten)) = ten {
        // Tên có dấu (báo cáo / thông báo / PDF hồ sơ / bộ cài / gói mã): đủ filename ASCII dự phòng
        // + filename* UTF-8 như bản Python dau_ten_file, không chép Starlette chỉ filename* (#1041).
        tl = tl.dau(header::CONTENT_DISPOSITION, gt(&dau_ten_file(ten, cach))?);
    }
    Ok(tl
        .dau(header::CONTENT_LENGTH, HeaderValue::from(co))
        .dau(
            header::LAST_MODIFIED,
            gt(&httpdate::fmt_http_date(UNIX_EPOCH + Duration::from_secs(giay)))?,
        )
        .dau(header::ETAG, gt(&etag)?))
}

/// Content-Disposition chuẩn RFC 5987 của `trung_tam/dau_tep.py` (docs/quy-uoc-ten-file.md, #1041):
/// `filename` ASCII bỏ dấu đúng cho trình duyệt cũ + `filename*` UTF-8 giữ nguyên tên hiển thị có dấu.
/// `cach` là `attachment` (tải file cây tệp, gói ZIP, báo cáo / thông báo, bộ cài, gói mã) hay
/// `inline` (xem tệp của một đơn, PDF hồ sơ sổ theo dõi). `file_response` cũng dựng header qua đây.
pub(crate) fn dau_ten_file(ten: &str, cach: &str) -> String {
    format!(
        "{cach}; filename=\"{}\"; filename*=UTF-8''{}",
        loi::chu::ten_ascii_tai_ve(ten),
        quote(ten, b"/")
    )
}

/// Như `dau_ten_file` nhưng tên toàn ký tự bị lọc thì `filename` là `du_phong` thay vì `tai_ve`
/// (tải đơn/thông báo `Don_dang_ky.*`/`Thong_bao.*` — `dau_ten_file(..., fallback)` bản Python, #1033).
pub(crate) fn dau_ten_file_du_phong(ten: &str, cach: &str, du_phong: &str) -> String {
    let ascii = loi::chu::ten_ascii(ten);
    format!(
        "{cach}; filename=\"{}\"; filename*=UTF-8''{}",
        if ascii.is_empty() { du_phong } else { &ascii },
        quote(ten, b"/")
    )
}

/// Response(bytes, media_type=…) của tệp: thân là cả tệp, content-length = số byte.
fn response_tep(tep: std::fs::File, kieu: &str) -> Kq<TraTep> {
    let co = tep.metadata().map_err(|_| Loi::Nhuong("không đọc được tệp"))?.len();
    Ok(TraTep::tep(LuongTep::moi(tep, co))
        .dau(header::CONTENT_TYPE, gt(&kieu_co_charset(kieu))?)
        .dau(header::CONTENT_LENGTH, HeaderValue::from(co)))
}

/// Starlette: media type `text/*` chưa có charset thì thêm `; charset=utf-8`.
fn kieu_co_charset(kieu: &str) -> String {
    if kieu.starts_with("text/") && !kieu.to_lowercase().contains("charset=") {
        format!("{kieu}; charset=utf-8")
    } else {
        kieu.to_string()
    }
}

/// (`str(st_mtime)` của Python, giây theo time.gmtime — lấy sàn). st_mtime = giây + nano × 1e-9 (fill_time của CPython). Giờ trước 1970
/// hay quá năm 9999 → nhường.
fn mtime_py(t: SystemTime) -> Kq<(String, u64)> {
    let d = t.duration_since(UNIX_EPOCH).map_err(|_| Loi::Nhuong("giờ sửa tệp trước 1970"))?;
    let x = d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9;
    if !(x == 0.0 || (1e-4..2.5e11).contains(&x)) {
        return Err(Loi::Nhuong("giờ sửa tệp lạ"));
    }
    let mut s = x.to_string();
    if !s.contains('.') {
        s.push_str(".0");
    }
    Ok((s, x.floor() as u64))
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// urllib.parse.quote(s, safe): giữ chữ, số, `_.-~` và các byte trong `safe`, còn lại `%XX` (chữ hoa) theo UTF-8.
pub(crate) fn quote(s: &str, safe: &[u8]) -> String {
    let mut ra = String::with_capacity(s.len());
    for &b in s.as_bytes() {
        if b.is_ascii_alphanumeric() || b"_.-~".contains(&b) || safe.contains(&b) {
            ra.push(char::from(b));
        } else {
            ra.push_str(&format!("%{b:02X}"));
        }
    }
    ra
}

/// Giao dịch ghi khi xác thực (lần dùng cuối, gia hạn phiên web) commit trước khi phát tệp.
async fn xong(kn: KetNoi) -> Kq<()> {
    if let KetNoi::GiaoDich(gd) = kn {
        gd.commit().await?;
    }
    Ok(())
}

/// Điều phối một yêu cầu đã khớp [`BANG`].
pub async fn xu_ly(app: Arc<UngDung>, i: usize, phan: Vec<String>, yeu_cau: Request<Body>) -> Response<Body> {
    match app.cong_tac.che_do(cho_cong_tac(i)) {
        CheDo::Python | CheDo::So => chuyen_tiep::chuyen(&app, yeu_cau).await,
        CheDo::Rust => {
            let (dau, than) = yeu_cau.into_parts();
            match chay(&app, i, phan, &dau).await {
                Some(tl) => tl,
                None => chuyen_tiep::chuyen(&app, Request::from_parts(dau, than)).await,
            }
        }
    }
}

async fn chay(app: &UngDung, i: usize, phan: Vec<String>, dau: &Parts) -> Option<Response<Body>> {
    let t = BANG.get(i)?;
    let yc = YeuCau {
        app,
        dau,
        phan,
        cho_tho: t.cho_tho,
    };
    let ly_do = match tokio::time::timeout(HAN_TUYEN, (t.lam)(&yc)).await {
        Ok(Ok(mut tl)) => {
            // commit ngoài hạn tuyến (như tuyến ghi): đã commit thì không nhường nữa; hỏng → 500 như bản Python (có thể đã ghi)
            if let Some(gd) = tl.gd.take()
                && let Err(e) = gd.commit().await
            {
                let than = tuyen_ghi::than_loi_500(&format!("{} commit hỏng ({})", t.ten, loai_csdl(&e)));
                return Some(ra(app, dau, TraTep::json(StatusCode::INTERNAL_SERVER_ERROR, than)));
            }
            return Some(ra(app, dau, tl));
        }
        Ok(Err(Loi::Api { status, than })) => return Some(ra(app, dau, TraTep::json(status, than.to_string().into_bytes()))),
        Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
        Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", loai_csdl(&e)),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{} nhường Python: {ly_do}", t.ten);
    None
}

/// Header của các lớp bản Python bọc mọi trả lời (ung_dung.py): GanMaBanWeb (chỉ /api/v1/*), LopBaoMat (nosniff, Referrer-Policy, COOP, CORP, CSP của
/// bản web cho HTML chưa tự đặt CSP, CSP `sandbox` cho ảnh `image/*` chưa tự đặt CSP — #1033, bao_mat.CSP_IMAGE), CORS (Vary: Origin; nguồn gốc
/// của app thì Access-Control-Allow-Origin); thêm `x-banin-cua: rust`.
fn ra(app: &UngDung, dau: &Parts, tl: TraTep) -> Response<Body> {
    let mut r = Response::new(match tl.than {
        Than::Byte(b) => Body::from(b),
        Than::Tep(l) => Body::new(l),
        Than::Goi(g) => Body::new(g),
    });
    *r.status_mut() = tl.status;
    let h = r.headers_mut();
    for (k, v) in tl.dau {
        h.append(k, v);
    }
    if dau.uri.path().starts_with("/api/v1/")
        && let Ok(ma) = HeaderValue::from_str(&app.ban_web.ma())
        && !ma.is_empty()
    {
        h.insert(HeaderName::from_static("x-banin-ban-web"), ma);
    }
    h.entry(header::X_CONTENT_TYPE_OPTIONS)
        .or_insert(HeaderValue::from_static("nosniff"));
    h.entry(header::REFERRER_POLICY).or_insert(HeaderValue::from_static("same-origin"));
    for (ten, gt) in [crate::tra_loi::COOP, crate::tra_loi::CORP] {
        h.entry(ten).or_insert(gt);
    }
    // bao_mat gắn no-store cho mọi JSON chưa tự đặt Cache-Control (#1034) — kể cả lỗi/JSON của tuyến tệp
    if h.get(header::CONTENT_TYPE).is_some_and(|k| k.as_bytes().starts_with(b"application/json")) {
        h.entry(header::CACHE_CONTROL)
            .or_insert(HeaderValue::from_static("no-store"));
    }
    let kieu = h.get(header::CONTENT_TYPE).map(|k| k.as_bytes().to_ascii_lowercase());
    if kieu.as_deref().is_some_and(|k| k.starts_with(b"text/html")) && !h.contains_key(header::CONTENT_SECURITY_POLICY) {
        h.insert(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static(web::CSP_WEB));
        h.entry(HeaderName::from_static("permissions-policy"))
            .or_insert(HeaderValue::from_static(web::PERMISSIONS_WEB));
    } else if kieu.as_deref().is_some_and(|k| k.starts_with(b"image/")) && !h.contains_key(header::CONTENT_SECURITY_POLICY) {
        // #1033: ảnh hiện inline (don-mo/ra-soat-dong/tiep-nhan/viec + tệp đơn) mở thẳng không chạy script cùng nguồn — bao_mat.CSP_IMAGE
        h.insert(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static("sandbox"));
    }
    if let Some(nguon) = dau.headers.get(header::ORIGIN)
        && app.cau_hinh.nguon_goc.iter().any(|n| n.as_bytes() == nguon.as_bytes())
    {
        h.insert(header::ACCESS_CONTROL_ALLOW_ORIGIN, nguon.clone());
    }
    h.insert(header::VARY, HeaderValue::from_static("Origin"));
    h.insert(crate::tra_loi::HEADER_CUA, HeaderValue::from_static("rust"));
    r
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn khop_duong_dan() {
        let tim = |d| tim(d).map(|(i, p)| (BANG[i].ten, p));
        assert_eq!(tim("/"), Some(("GET /", vec![])));
        assert_eq!(tim("/lam-viec"), Some(("GET /lam-viec", vec![])));
        assert_eq!(tim("/lam-viec/"), Some(("GET /lam-viec/{*}", vec!["".into()])));
        assert_eq!(
            tim("/lam-viec/assets/a.js"),
            Some(("GET /lam-viec/{*}", vec!["assets/a.js".into()]))
        );
        assert_eq!(
            tim("/api/v1/ban-app/android-apk/tep/a.apk"),
            Some(("GET /api/v1/ban-app/{chu}/tep/{chu}", vec!["android-apk".into(), "a.apk".into()]))
        );
        assert_eq!(
            tim("/api/v1/tai-zip-ho-so/a-B_9"),
            Some(("GET /api/v1/tai-zip-ho-so/{chu}", vec!["a-B_9".into()]))
        );
        assert_eq!(
            tim("/api/v1/so-theo-doi/3/ho-so/tep/4"),
            Some(("GET /api/v1/so-theo-doi/{id}/ho-so/tep/{id}", vec!["3".into(), "4".into()]))
        );
        for d in [
            "/lam-viec/%41",
            "/api/v1/don/x/tep/don",
            "/api/v1/don/1/tep/",
            "/api/v1/ban-app//tep/a",
            "/api/v1/ban-app/a/",
            "/api/v1/suc-khoe",
            "/api/v1/tai-zip-chia/",
            "/api/v1/tai-zip-ho-so/",
            "",
        ] {
            assert_eq!(tim(d), None, "{d}");
        }
    }

    #[test]
    fn host_nhu_starlette() {
        for h in ["a.b", "A-1.b:443", "x:0", "x:00080", "x:65535"] {
            assert!(host_thuong(h), "{h}");
        }
        for h in ["", ":1", "a b", "a:", "a:65536", "a:1x", "[::1]", "a_b", "á"] {
            assert!(!host_thuong(h), "{h}");
        }
    }

    #[test]
    fn mtime_va_quote_nhu_python() {
        let t = |s, n| mtime_py(UNIX_EPOCH + Duration::new(s, n)).unwrap();
        assert_eq!(t(1_700_000_000, 0), ("1700000000.0".into(), 1_700_000_000));
        assert_eq!(t(1_700_000_000, 123_456_789), ("1700000000.1234567".into(), 1_700_000_000));
        assert_eq!(t(1_764_000_000, 500_000_000), ("1764000000.5".into(), 1_764_000_000));
        assert_eq!(quote("Ấ b/\"c\".pdf", b"/"), "%E1%BA%A4%20b/%22c%22.pdf");
        assert_eq!(quote("a~b-c_d.e", b""), "a~b-c_d.e");
        assert_eq!(kieu_co_charset("text/css"), "text/css; charset=utf-8");
        assert_eq!(kieu_co_charset("image/png"), "image/png");
    }
}
