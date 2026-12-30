//! routers/dang_nhap.py — hai tuyến đăng nhập KHÔNG cần phiên: `POST /api/v1/dang-nhap/google` (ID token Google) và
//! `POST /api/v1/dang-nhap/ma-ghep` (mã ghép một lần của điện thoại / bộ cài máy thợ), cùng `xac_thuc.dang_nhap`, `xac_thuc.kiem_google`
//! và phần giới hạn tần suất của `bao_mat.LopBaoMat` ([`super::gioi_han`]).
//!
//! Thứ tự như bản Python: đếm lần gọi (429 / 503 trước mọi thứ) → thân (422) → bản app (426) → kiểm token / mã → người, thiết bị, phiên.
//! Lần đếm chỉ làm MỘT lần cho mỗi yêu cầu: mọi chỗ bản Rust không chắc trùng Python mà biết được trước khi đếm (thân / header dạng lạ,
//! thân quá trần, lỗi 422 lồng trong `thiet_bi`) thì chuyển nguyên yêu cầu sang Python TRƯỚC khi đếm — Python đếm. Sau khi đếm mà vẫn phải
//! nhường (lỗi CSDL, quá giờ) thì Python đếm thêm một lần: chặt hơn, không lỏng hơn.
//!
//! An toàn: ID token kiểm chữ ký (khóa Google, crate `google`), `aud` ∈ client ID, `iss`, `iat` / `exp`, rồi `email` có và
//! `email_verified` đúng (`true` hay chữ `"true"` — Google từng gửi dạng chữ); mọi lỗi kiểm cùng một câu 401 như Python. Mã ghép: CSDL
//! chỉ giữ sha256, tìm theo băm (so trên băm, không so chữ mã — không lộ thời gian so từng ký tự), chưa dùng, còn hạn, `FOR UPDATE` —
//! hai lần cùng mã thì lần sau thấy đã dùng. Lượt bị từ chối (token / mã sai, Gmail chưa được cấp, người bị khóa) ghi một dòng nhật ký
//! `dang_nhap_hong` (IP, cách, lý do; email chỉ khi đã xác minh) ở giao dịch riêng. Không ghi token, mã hay email ra nhật ký của cửa.

use std::sync::OnceLock;
use std::time::Duration;

use axum::body::Body;
use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use google::{CauHinh as CauHinhHttps, Https, KiemIdToken};
use hyper::header::HeaderValue;
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use serde::Serialize;
use serde_json::{Map, Value, json};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::gioi_han::{self, KhongDem};
use super::than::{Chu, Co, Than, json_hong_truoc_xac_thuc};
use super::{DocThan, TRAN_THAN, doc_than, loi_500, ngau_nhien};
use crate::ban_web::bam_hex;
use crate::csdl::gio;
use crate::loi_api::{CHUA_DUOC_CAP, Kq, Loi, api, loai_csdl};
use crate::{HAN_TUYEN, TuIp, UngDung, chuyen_tiep, ghi, sql_gio, tra_loi, xac_thuc};

pub const GOOGLE: &str = "POST /api/v1/dang-nhap/google";
pub const MA_GHEP: &str = "POST /api/v1/dang-nhap/ma-ghep";

/// loi.TOKEN_SAI
const TOKEN_SAI: &str = "token_sai";
/// dang_nhap.LOGIN_DEVICE_KINDS: mọi loại thiết bị trừ `tho` (khóa máy thợ chỉ cấp ở POST /quan-tri/may-tho).
const LOAI_DANG_NHAP: [&str; 6] = ["windows", "mac", "android", "ios", "khac", "web"];
const CAU_GOOGLE_SAI: &str = "Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.";
const CAU_CHUA_XAC_MINH: &str = "Tài khoản Google chưa xác minh email — không dùng được.";
const CAU_MA_SAI: &str = "Mã ghép sai, đã dùng hoặc đã hết hạn — tạo mã mới trên app máy tính rồi quét lại.";
/// bao_mat.TIN_PROXY / loi.THU_LAI_SAU_GIAY
const THU_LAI_SAU_GIAY: i64 = 3;
/// xac_thuc.TRAN_PHIEN_WEB, HAN_PHIEN_DIEN_THOAI, HAN_PHIEN_CAI_MAY_THO (giây)
const TRAN_PHIEN_WEB: i64 = 30 * 86_400;
const HAN_PHIEN_DIEN_THOAI: i64 = 72 * 3_600;
const HAN_PHIEN_CAI_MAY_THO: i64 = 3_600;

/// Hàm của bảng tuyến (không dùng): hai tuyến chạy ở [`xu_ly`] — không có bước xác thực phiên của tuyến ghi thường.
pub async fn khong_dung(_: &mut super::Ghi<'_>) -> Kq<super::TraLoi> {
    Err(Loi::Nhuong("tuyến đăng nhập chạy ở dang_nhap_vao::xu_ly"))
}

pub fn la_tuyen(ten: &str) -> bool {
    ten == GOOGLE || ten == MA_GHEP
}

struct ThietBiVao {
    ten: String,
    loai: &'static str,
}

/// DangNhapVao / DangNhapMaVao: `bi_mat` = id_token hay mã ghép.
struct Vao {
    bi_mat: String,
    tb: ThietBiVao,
    thiet_bi_id: Option<i64>,
}

/// Yêu cầu đã khớp một trong hai tuyến và tuyến đang bật (`mod.rs::xu_ly`).
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, ten: &'static str) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let than = match doc_than(than, &dau, TRAN_THAN).await {
        Ok(b) => b,
        // quá 1 MB (bao_mat.TRAN_KHONG_DANG_NHAP): Python đếm rồi trả 413
        Err(DocThan::Nhuong(con)) => return chuyen_tiep::chuyen(app, Request::from_parts(dau, con)).await,
        Err(DocThan::Ngat) => {
            return tra_loi::loi(app, &dau.headers, StatusCode::BAD_REQUEST, "du_lieu_sai", "Yêu cầu không hợp lệ.");
        }
    };
    let google = ten == GOOGLE;
    // --- trước khi đếm: mọi thứ không cần CSDL; chỗ phải nhường thì nhường lúc này (Python đếm)
    let truoc = (|| -> Kq<_> {
        let ip = ip_that(&dau)?;
        if google {
            bo_kiem()?; // dựng hỏng (biến máy chủ giả lạ, TLS): Python làm — trước khi đếm, không đếm hai lần
        }
        let vao = match doc_vao(&dau, &than, google) {
            Ok(v) => Ok(v),
            Err(Loi::Api { status, than }) => Err((status, than)),
            Err(e) => return Err(e),
        };
        let ban = match xac_thuc::kiem_ban_app(&dau, app.cau_hinh.ban_toi_thieu) {
            Ok(b) => Ok(b),
            Err(Loi::Api { status, than }) => Err((status, than)),
            Err(e) => return Err(e),
        };
        Ok((ip, vao, ban))
    })();
    let (ip, vao, ban) = match truoc {
        Ok(x) => x,
        Err(e) => {
            ghi!("{ten} nhường Python: {}", ly_do(&e));
            return chuyen_tiep::chuyen(app, Request::from_parts(dau, Body::from(than))).await;
        }
    };
    let duong = dau.uri.path();
    match gioi_han::dem(app, duong, &ip).await {
        Ok(cho) if cho > 0.0 => {
            ghi!("quá giới hạn tần suất · POST {duong} · IP {ip}");
            let giay = (cho.ceil() as i64).max(1);
            let cau = format!("Thử quá nhiều lần — đợi {giay} giây rồi thử lại.");
            return tra_som(
                app,
                &dau,
                StatusCode::TOO_MANY_REQUESTS,
                json!({"loi": cau, "ma": "qua_nhieu_lan"}),
                giay,
            );
        }
        Ok(_) => {}
        Err(k) => {
            let (ma, cau) = match k {
                KhongDem::QuaTai => ("qua_tai", "Máy chủ đang bận — đợi vài giây rồi thử lại."),
                KhongDem::Csdl => ("csdl_loi", "Máy chủ chưa tới được cơ sở dữ liệu — đợi vài giây rồi thử lại."),
            };
            let than = json!({"loi": cau, "ma": ma, "thu_lai_sau": THU_LAI_SAU_GIAY});
            return tra_som(app, &dau, StatusCode::SERVICE_UNAVAILABLE, than, THU_LAI_SAU_GIAY);
        }
    }
    // --- đã đếm
    let vao = match vao {
        Ok(v) => v,
        Err((status, than)) => return tra_loi::cua_tuyen(app, &dau, status, than.to_string().into_bytes()),
    };
    let ban = match ban {
        Ok(b) => b,
        Err((status, than)) => return tra_loi::cua_tuyen(app, &dau, status, than.to_string().into_bytes()),
    };
    let vi = match tokio::time::timeout(HAN_TUYEN, lam(app, &vao, ban, &ip, google)).await {
        Ok(Ok(Xong::Duoc(than))) => return tra_loi::cua_tuyen(app, &dau, StatusCode::OK, than),
        Ok(Ok(Xong::CommitHong(vi))) => return loi_500(app, &dau, ten, &format!("commit hỏng ({vi})")),
        Ok(Err(Loi::Api { status, than })) => return tra_loi::cua_tuyen(app, &dau, status, than.to_string().into_bytes()),
        Ok(Err(e)) => ly_do(&e),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{ten} nhường Python sau khi đếm: {vi}");
    chuyen_tiep::chuyen(app, Request::from_parts(dau, Body::from(than))).await
}

fn ly_do(e: &Loi) -> String {
    match e {
        Loi::Nhuong(vi) => (*vi).to_string(),
        Loi::Csdl(e) => format!("CSDL — {}", loai_csdl(e)),
        Loi::Api { status, .. } => format!("lỗi {status}"),
    }
}

/// Trả lời của lớp giới hạn (bao_mat._tra_json): đủ Referrer-Policy / COOP / CORP / Cache-Control như lỗi tuyến (#1034), thêm Retry-After.
fn tra_som(app: &UngDung, dau: &Parts, status: StatusCode, than: Value, giay: i64) -> Response<Body> {
    let mut r = tra_loi::loi(app, &dau.headers, status, "", "");
    *r.body_mut() = Body::from(than.to_string());
    let h = r.headers_mut();
    h.insert(hyper::header::RETRY_AFTER, HeaderValue::from(giay));
    h.insert(tra_loi::HEADER_CUA, HeaderValue::from_static("rust"));
    r
}

/// bao_mat.ip_that như bản Python thấy sau cửa: kết nối từ chính máy (Caddy) → phần tử cuối X-Forwarded-For (cửa giữ nguyên), không có
/// thì 127.0.0.1 (địa chỉ cửa gọi Python); từ máy khác → IP đó (cửa đặt X-Forwarded-For, bỏ thứ người gọi tự khai). Không biết IP kết nối
/// (yêu cầu không qua `may.rs`) → "?" như Python không có `client`, không tin header.
pub fn ip_that(dau: &Parts) -> Kq<String> {
    let ip = dau.extensions.get::<TuIp>().map(|TuIp(ip)| ip.to_canonical());
    match ip {
        None => Ok("?".to_string()),
        Some(ip) if !ip.is_loopback() => Ok(ip.to_string()),
        Some(_) => {
            let xff = match dau.headers.get("x-forwarded-for") {
                None => "",
                Some(v) => v.to_str().map_err(|_| Loi::Nhuong("X-Forwarded-For không phải ASCII"))?,
            };
            let cuoi = loi::py::cat(xff.rsplit(',').next().unwrap_or_default());
            Ok(if cuoi.is_empty() {
                "127.0.0.1".to_string()
            } else {
                cuoi.to_string()
            })
        }
    }
}

/// Thân như pydantic: `id_token` 10–8000 ký tự (Google) hay `ma` 20–100 (mã ghép), `thiet_bi` {ten 1–200, loai}, `thiet_bi_id` int | None.
/// Lỗi trong `thiet_bi` (pydantic báo ở chỗ lồng) → nhường.
fn doc_vao(dau: &Parts, than: &[u8], google: bool) -> Kq<Vao> {
    json_hong_truoc_xac_thuc(dau, than)?;
    let mut t = Than::doc(dau, than)?;
    let (ten, it, nhieu) = if google { ("id_token", 10, 8000) } else { ("ma", 20, 100) };
    let bi_mat = t.chu(ten, &Chu { it, nhieu, mau: None });
    let bi_mat = t.bat_buoc(ten, bi_mat);
    let tb = match t.con("thiet_bi") {
        Co::Gt(mut c) => {
            let ten = c.chu(
                "ten",
                &Chu {
                    it: 1,
                    nhieu: 200,
                    mau: None,
                },
            );
            let ten = c.bat_buoc("ten", ten);
            let loai = c.chon("loai", &LOAI_DANG_NHAP);
            let loai = c.bat_buoc("loai", loai);
            t.nhan_con(c);
            ThietBiVao { ten, loai }
        }
        Co::Thieu | Co::Rong => {
            t.sai("thiet_bi");
            ThietBiVao {
                ten: String::new(),
                loai: "",
            }
        }
        Co::Loi => ThietBiVao {
            ten: String::new(),
            loai: "",
        },
    };
    let thiet_bi_id = t.so("thiet_bi_id", i64::MIN, i64::MAX);
    let thiet_bi_id = Than::hay_rong(thiet_bi_id).flatten();
    if t.tho_gt("cookie").is_some() {
        // bản web xin giữ phiên bằng cookie (BM-8 bước hai): Python kiểm cùng nguồn, đặt cookie — cửa không đặt cookie
        t.nhuong_vi("đăng nhập giữ phiên bằng cookie");
    }
    t.xong()?;
    Ok(Vao { bi_mat, tb, thiet_bi_id })
}

enum Xong {
    Duoc(Vec<u8>),
    /// Commit hỏng (có thể đã ghi): 500 như Python, không chuyển.
    CommitHong(String),
}

/// Một giao dịch: kiểm, người, thiết bị, phiên, nhật ký; commit. Lượt bị từ chối → rollback rồi ghi `dang_nhap_hong` (_log_failed_login).
async fn lam(app: &UngDung, vao: &Vao, ban: Option<i32>, ip: &str, google: bool) -> Kq<Xong> {
    let mut email = None;
    let mut gd = app.be.begin().await?;
    let kq = if google {
        dang_nhap_google(app, &mut gd, vao, ban, &mut email).await
    } else {
        dang_nhap_ma_ghep(app, &mut gd, vao, ban, &mut email).await
    };
    match kq {
        Ok(than) => Ok(match gd.commit().await {
            Ok(()) => Xong::Duoc(than),
            Err(e) => Xong::CommitHong(loai_csdl(&e)),
        }),
        Err(e) => {
            let _ = gd.rollback().await; // nhả khóa của yêu cầu (dòng ma_ghep) trước khi mở giao dịch thứ hai
            if let Loi::Api { than, .. } = &e
                && let Some(ma @ (TOKEN_SAI | CHUA_DUOC_CAP)) = than.get("ma").and_then(Value::as_str)
            {
                let cau = than.get("loi").and_then(Value::as_str).unwrap_or_default();
                ghi_hong(
                    app,
                    if google { "google" } else { "ma_ghep" },
                    ma,
                    cau,
                    ip,
                    vao.tb.loai,
                    email.as_deref(),
                )
                .await?;
            }
            Err(e)
        }
    }
}

/// _log_failed_login: một dòng nhat_ky 'dang_nhap_hong' ở giao dịch riêng (giao dịch của yêu cầu đã bỏ).
async fn ghi_hong(app: &UngDung, cach: &str, ly_do: &str, cau: &str, ip: &str, loai: &str, email: Option<&str>) -> Kq<()> {
    let sau = json!({"cach": cach, "ly_do": ly_do, "cau": cau, "ip": ip, "loai": loai});
    let mut gd = app.be.begin().await?;
    sqlx::query("INSERT INTO nhat_ky (hanh_dong, doi_tuong, email, nguon, sau) VALUES ('dang_nhap_hong', 'dang_nhap', $1, 'tay', $2)")
        .bind(email)
        .bind(Json(sau))
        .execute(&mut *gd)
        .await?;
    gd.commit().await?;
    Ok(())
}

/// Bộ kiểm ID token của tiến trình (nhớ bộ khóa Google theo Cache-Control). Máy chủ Google giả của test: BANIN_GOOGLE_GOC_THU. Chỉ nhớ
/// lần dựng được: dựng hỏng thì lần sau dựng lại (không nhớ lỗi tới khi khởi động lại).
fn bo_kiem() -> Kq<&'static KiemIdToken> {
    static K: OnceLock<KiemIdToken> = OnceLock::new();
    if let Some(k) = K.get() {
        return Ok(k);
    }
    let goc = kho_drive::goc_google().map_err(|_| Loi::Nhuong("BANIN_GOOGLE_GOC_THU lạ"))?;
    let http = Https::moi(CauHinhHttps {
        goc,
        ket_noi: Duration::from_secs(5),
        doc: Duration::from_secs(8),
        ..CauHinhHttps::default()
    })
    .map_err(|_| Loi::Nhuong("không dựng được HTTPS tới Google"))?;
    Ok(K.get_or_init(|| KiemIdToken::moi(http)))
}

fn api_401(cau: &str) -> Loi {
    api(StatusCode::UNAUTHORIZED, TOKEN_SAI, cau, None)
}

/// email_verified như Google gửi: true, hay chữ "true" (bản token cũ).
fn da_xac_minh(v: Option<&Value>) -> bool {
    match v {
        Some(Value::Bool(b)) => *b,
        Some(Value::String(s)) => s.eq_ignore_ascii_case("true"),
        _ => false,
    }
}

/// str.strip().lower() của Python cho email (Gmail là ASCII; chữ khác dùng chữ thường Unicode của Rust).
fn email_chuan(s: &str) -> String {
    let s = loi::py::cat(s);
    if s.is_ascii() { s.to_ascii_lowercase() } else { s.to_lowercase() }
}

/// xac_thuc.kiem_google → (email, tên Google).
async fn kiem_google(token: &str, client_ids: &[String]) -> Kq<(String, Option<String>)> {
    if client_ids.is_empty() {
        let cau = "Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.";
        return Err(api(StatusCode::SERVICE_UNAVAILABLE, "chua_cau_hinh", cau, None));
    }
    // google.auth.jwt giữ nguyên chuỗi: khoảng trắng đầu nằm trong phần được ký → chữ ký sai (bản crate bỏ khoảng trắng hai đầu)
    if token.starts_with(char::is_whitespace) {
        return Err(api_401(CAU_GOOGLE_SAI));
    }
    let claims = bo_kiem()?.kiem(token, client_ids).await.map_err(|_| api_401(CAU_GOOGLE_SAI))?;
    let email = claims.get("email").and_then(Value::as_str).filter(|s| !s.is_empty());
    let (Some(email), true) = (email, da_xac_minh(claims.get("email_verified"))) else {
        return Err(api_401(CAU_CHUA_XAC_MINH));
    };
    let ten = claims
        .get("name")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string);
    Ok((email.to_string(), ten))
}

async fn dang_nhap_google(app: &UngDung, kn: &mut PgConnection, vao: &Vao, ban: Option<i32>, email: &mut Option<String>) -> Kq<Vec<u8>> {
    let (e, ten) = kiem_google(&vao.bi_mat, &app.cau_hinh.google_client_ids).await?;
    let e = email_chuan(&e);
    *email = Some(e.chars().take(320).collect());
    let dn = dang_nhap(app, kn, &e, ten.as_deref(), vao, ban, None).await?;
    to_vec(&dn)
}

async fn dang_nhap_ma_ghep(app: &UngDung, kn: &mut PgConnection, vao: &Vao, ban: Option<i32>, email: &mut Option<String>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        #[serde(flatten)]
        dn: DangNhap,
        dia_ban_id: Option<i64>,
    }
    let mg = sqlx::query(
        "SELECT m.id, m.dia_ban_id, m.muc_dich, n.email FROM ma_ghep m JOIN nguoi_dung n ON n.id = m.nguoi_dung_id
          WHERE m.bam = $1 AND m.dung_luc IS NULL AND m.het_han_luc > now() FOR UPDATE OF m",
    )
    .bind(bam_hex(vao.bi_mat.as_bytes()))
    .fetch_optional(&mut *kn)
    .await?;
    let Some(mg) = mg else {
        return Err(api_401(CAU_MA_SAI));
    };
    let (id, dia_ban_id): (i64, Option<i64>) = (mg.try_get("id")?, mg.try_get("dia_ban_id")?);
    let (muc_dich, e): (String, String) = (mg.try_get("muc_dich")?, mg.try_get("email")?);
    *email = Some(e.clone());
    let dn = dang_nhap(app, kn, &email_chuan(&e), None, vao, ban, Some(&muc_dich)).await?;
    sqlx::query("UPDATE ma_ghep SET dung_luc = now(), thiet_bi_id = $1 WHERE id = $2")
        .bind(dn.thiet_bi_id)
        .bind(id)
        .execute(&mut *kn)
        .await?;
    to_vec(&Ra { dn, dia_ban_id })
}

fn to_vec<T: Serialize>(v: &T) -> Kq<Vec<u8>> {
    serde_json::to_vec(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

#[derive(Serialize)]
struct Nguoi {
    id: i64,
    email: String,
    ho_ten: String,
    vai: String,
    khoa: bool,
    phien_ban: i32,
}

#[derive(Serialize)]
struct DangNhap {
    phien: String,
    het_han_luc: String,
    thiet_bi_id: i64,
    nguoi: Nguoi,
}

/// Hạn phiên mới (ngày, giây) như timedelta của xac_thuc.dang_nhap — CSDL cộng `now() + interval 'N days S seconds'` như psycopg gửi.
fn han_phien(app: &UngDung, loai: &str, ma_ghep: Option<&str>) -> (i64, i64) {
    let giay = match ma_ghep {
        Some("cai_may_tho") => HAN_PHIEN_CAI_MAY_THO,
        Some(_) => HAN_PHIEN_DIEN_THOAI,
        None if loai == "web" => (i64::from(app.cau_hinh.han_phien_web_gio) * 3_600).min(TRAN_PHIEN_WEB),
        None => i64::from(app.cau_hinh.han_phien_ngay) * 86_400,
    };
    (giay.div_euclid(86_400), giay.rem_euclid(86_400))
}

/// xac_thuc.dang_nhap: email (đã strip + lower) phải có sẵn trong nguoi_dung, chưa khóa; thiết bị cũ (`thiet_bi_id` của đúng người, chưa
/// thu hồi, CÙNG loại, không phải máy thợ — mã cài máy thợ luôn thiết bị mới) thì dùng lại, không thì tạo; phiên mới, nhật ký.
async fn dang_nhap(
    app: &UngDung,
    kn: &mut PgConnection,
    email: &str,
    ten_google: Option<&str>,
    vao: &Vao,
    ban: Option<i32>,
    ma_ghep: Option<&str>,
) -> Kq<DangNhap> {
    let Some(nd) = sqlx::query("SELECT id, email, ho_ten, vai, khoa, phien_ban FROM nguoi_dung WHERE email = $1")
        .bind(email)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(api(
            StatusCode::FORBIDDEN,
            CHUA_DUOC_CAP,
            "Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.",
            None,
        ));
    };
    let mut nguoi = Nguoi {
        id: nd.try_get("id")?,
        email: nd.try_get("email")?,
        ho_ten: nd.try_get("ho_ten")?,
        vai: nd.try_get("vai")?,
        khoa: nd.try_get("khoa")?,
        phien_ban: nd.try_get("phien_ban")?,
    };
    if nguoi.khoa {
        return Err(api(
            StatusCode::FORBIDDEN,
            CHUA_DUOC_CAP,
            "Tài khoản đã bị khóa — liên hệ quản trị.",
            None,
        ));
    }
    if nguoi.ho_ten.is_empty()
        && let Some(ten) = ten_google
    {
        nguoi.ho_ten = ten.chars().take(200).collect();
        sqlx::query("UPDATE nguoi_dung SET ho_ten = $1 WHERE id = $2")
            .bind(&nguoi.ho_ten)
            .bind(nguoi.id)
            .execute(&mut *kn)
            .await?;
    }
    let loai = vao.tb.loai;
    let mut tb_id: Option<i64> = None;
    if let Some(id) = vao.thiet_bi_id
        && ma_ghep != Some("cai_may_tho")
    {
        tb_id = sqlx::query_scalar(
            "SELECT id FROM thiet_bi WHERE id = $1 AND nguoi_dung_id = $2 AND loai = $3 AND loai <> 'tho' AND thu_hoi_luc IS NULL",
        )
        .bind(id)
        .bind(nguoi.id)
        .bind(loai)
        .fetch_optional(&mut *kn)
        .await?;
    }
    let tb_id = match tb_id {
        Some(id) => {
            sqlx::query("UPDATE thiet_bi SET ten = $1, ban_app = $2, dung_cuoi_luc = now() WHERE id = $3")
                .bind(&vao.tb.ten)
                .bind(ban)
                .bind(id)
                .execute(&mut *kn)
                .await?;
            id
        }
        None => {
            sqlx::query_scalar("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai, ban_app) VALUES ($1, $2, $3, $4) RETURNING id")
                .bind(nguoi.id)
                .bind(&vao.tb.ten)
                .bind(loai)
                .bind(ban)
                .fetch_one(&mut *kn)
                .await?
        }
    };
    let chuoi = URL_SAFE_NO_PAD.encode(ngau_nhien::<32>()?); // secrets.token_urlsafe(32)
    let (ngay, giay) = han_phien(app, loai, ma_ghep);
    let cai = ma_ghep == Some("cai_may_tho");
    let r = sqlx::query(concat!(
        "INSERT INTO phien_dang_nhap (thiet_bi_id, bam, het_han_luc, chi_dien_thoai, chi_cai_may_tho)
         VALUES ($1, $2, now() + make_interval(days => $3, secs => $4), $5, $6) RETURNING id, ",
        sql_gio!("het_han_luc"),
        " AS het_han_luc"
    ))
    .bind(tb_id)
    .bind(bam_hex(chuoi.as_bytes()))
    .bind(i32::try_from(ngay).map_err(|_| Loi::Nhuong("hạn phiên quá lớn"))?)
    .bind(giay as f64)
    .bind(ma_ghep.is_some() && !cai)
    .bind(cai)
    .fetch_one(&mut *kn)
    .await?;
    let mut sau = Map::new();
    sau.insert("ten".into(), vao.tb.ten.clone().into());
    sau.insert("loai".into(), loai.into());
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES ($1, $2, NULL, 'dang_nhap', 'thiet_bi', $3, 'null'::jsonb, $4)",
    )
    .bind(nguoi.id)
    .bind(tb_id)
    .bind(tb_id.to_string())
    .bind(Json(Value::Object(sau)))
    .execute(&mut *kn)
    .await?;
    Ok(DangNhap {
        phien: chuoi,
        het_han_luc: gio(&r, "het_han_luc")?,
        thiet_bi_id: tb_id,
        nguoi,
    })
}

#[cfg(test)]
mod test {
    use std::net::IpAddr;

    use super::*;

    fn dau(xff: Option<&str>, tu: &str, than_json: bool) -> Parts {
        let mut b = Request::builder().method("POST").uri("/api/v1/dang-nhap/google");
        if let Some(x) = xff {
            b = b.header("x-forwarded-for", x);
        }
        if than_json {
            b = b.header("content-type", "application/json");
        }
        let mut d = b.body(()).unwrap().into_parts().0;
        d.extensions.insert(TuIp(tu.parse::<IpAddr>().unwrap()));
        d
    }

    #[test]
    fn ip_nhu_python_sau_cua() {
        assert_eq!(ip_that(&dau(Some("1.1.1.1, 2.2.2.2 "), "127.0.0.1", false)).unwrap(), "2.2.2.2");
        assert_eq!(ip_that(&dau(None, "127.0.0.1", false)).unwrap(), "127.0.0.1");
        assert_eq!(ip_that(&dau(Some(""), "::1", false)).unwrap(), "127.0.0.1");
        // máy khác nối thẳng tới cửa: không tin X-Forwarded-For tự khai
        assert_eq!(ip_that(&dau(Some("9.9.9.9"), "10.0.0.5", false)).unwrap(), "10.0.0.5");
        assert_eq!(ip_that(&dau(Some("9.9.9.9"), "::ffff:10.0.0.5", false)).unwrap(), "10.0.0.5");
        // không biết IP kết nối: không tin X-Forwarded-For
        let mut d = dau(Some("9.9.9.9"), "127.0.0.1", false);
        d.extensions.clear();
        assert_eq!(ip_that(&d).unwrap(), "?");
    }

    #[test]
    fn email_verified_chi_true() {
        for (v, ra) in [
            (json!(true), true),
            (json!("true"), true),
            (json!("TRUE"), true),
            (json!(false), false),
            (json!("false"), false),
            (json!(1), false),
            (json!(null), false),
            (json!("yes"), false),
        ] {
            assert_eq!(da_xac_minh(Some(&v)), ra, "{v}");
        }
        assert!(!da_xac_minh(None));
    }

    #[test]
    fn email_strip_lower() {
        assert_eq!(email_chuan("  A.B@Gmail.COM \n"), "a.b@gmail.com");
        assert_eq!(email_chuan("\u{3000}Ä@x.vn"), "ä@x.vn");
    }

    #[test]
    fn than_nhu_pydantic() {
        let d = dau(None, "127.0.0.1", true);
        let doc = |s: &str| doc_vao(&d, s.as_bytes(), true);
        let v = doc(r#"{"id_token": "0123456789", "thiet_bi": {"ten": "Máy", "loai": "web"}, "thiet_bi_id": 5, "la": 1}"#).unwrap();
        assert_eq!(
            (v.bi_mat.as_str(), v.tb.ten.as_str(), v.tb.loai, v.thiet_bi_id),
            ("0123456789", "Máy", "web", Some(5))
        );
        let v = doc(r#"{"id_token": "0123456789", "thiet_bi": {"ten": "M", "loai": "ios"}, "thiet_bi_id": null}"#).unwrap();
        assert_eq!(v.thiet_bi_id, None);
        let sai = |s: &str| match doc(s) {
            Err(Loi::Api { status, than }) => (status, than["truong"].clone()),
            Err(Loi::Nhuong(vi)) => panic!("nhường: {vi}"),
            _ => panic!("không lỗi"),
        };
        assert_eq!(
            sai(r#"{"id_token": "ngan"}"#),
            (StatusCode::UNPROCESSABLE_ENTITY, json!(["id_token", "thiet_bi"]))
        );
        assert_eq!(sai(r#"{"thiet_bi": null, "id_token": 5}"#).1, json!(["id_token", "thiet_bi"]));
        // lỗi lồng trong thiet_bi (pydantic báo ở chỗ lồng), số tự đổi kiểu, JSON hỏng: Python
        for s in [
            r#"{"id_token": "0123456789", "thiet_bi": {"ten": "M", "loai": "tho"}}"#,
            r#"{"id_token": "0123456789", "thiet_bi": {"ten": "", "loai": "web"}}"#,
            r#"{"id_token": "0123456789", "thiet_bi": {"ten": "M", "loai": "web"}, "thiet_bi_id": "5"}"#,
            r#"{"id_token": "0123456789", "thiet_bi": "x"}"#,
            r#"{"id_token": "#,
        ] {
            assert!(matches!(doc(s), Err(Loi::Nhuong(_))), "{s}");
        }
        let ma = doc_vao(
            &d,
            br#"{"ma": "0123456789012345678", "thiet_bi": {"ten": "M", "loai": "android"}}"#,
            false,
        );
        assert!(matches!(ma, Err(Loi::Api { .. })));
    }
}
