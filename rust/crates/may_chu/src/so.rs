//! Chạy kèm để so (chế độ `so` của công tắc): người dùng nhận trả lời của Python; bản Rust chạy song song, không ghi gì, chỗ lệch ghi nhật ký
//! (chỉ tuyến, mã, đường dẫn trong JSON — không ghi giá trị). Lệch ở lần chạy song song thì chạy lại sau khi Python xong: cả hai lần lệch mới
//! báo (dữ liệu đổi đúng lúc đọc thì lần sau khớp).
//!
//! Mỗi lần so CÓ KẾT LUẬN (khớp, hoặc lệch cả hai lần) cộng một vào bảng `kt1_so_ngay` (migration sqlx `0010`, KT-1 #1073):
//! trước đây lượt khớp không được đếm ở đâu bền vững nên điều kiện KT-1 (≥ 20 lượt trải ≥ 3 ngày, 0 lệch, 0 lỗi 5xx) không
//! chứng minh được. Lần so không kết luận được (bản Rust nhường Python / quá giờ / trả lời quá lớn) không đếm — không phải
//! bằng chứng khớp. Nguồn `kiem_soat` khi yêu cầu mang header `X-Banin-KT1: so-co-kiem-soat` (scripts/kt1_so.py --tao-luot,
//! chỉ chạy khi Walter chốt), còn lại `that`. Ghi hỏng (kể cả bảng chưa có vì migration chưa chạy) chỉ ghi nhật ký một lần,
//! không làm hỏng yêu cầu và không tự bật tuyến Rust nào.
//!
//! Bốn tuyến đọc còn giữ `so` ở KT-1 (#1073) so nội dung theo bản chất của chúng, không so nguyên văn số sống:
//! `quan-tri/so-do` và `quan-tri/truy-van-cham` chỉ so hình dạng + phần ổn định (khóa, kiểu, ngưỡng, `bat`/`ly_do`, tập câu
//! đã rút gọn, thứ tự sắp xếp trong từng bản) vì số đo theo tiến trình / `pg_stat_statements` trôi giữa hai lượt gọi;
//! `suc-khoe` so nguyên văn; `su-kien` chỉ so khi `mot_lan=1|true` (luồng đóng ngay, so từng byte SSE), luồng mở vẫn
//! Python trả lời và không đếm. Chuẩn hoá chỉ áp khi cả hai bản cùng 200 — lỗi 401/403/422/5xx vẫn so nguyên văn.

use std::pin::Pin;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::task::{Context, Poll};

use axum::body::{Body, Bytes, to_bytes};
use http_body::{Body as _, Frame, SizeHint};
use hyper::{Request, Response, StatusCode};
use serde_json::Value;

use crate::{UngDung, chay, chuyen_tiep, ghi, su_kien, tuyen};

const TRAN_SO: usize = 16 * 1024 * 1024;
/// Bốn tuyến KT-1 còn giữ `so` (#1073): tên đúng như `tuyen::BANG`.
const TUYEN_SO_DO: &str = "GET /api/v1/quan-tri/so-do";
const TUYEN_TRUY_VAN_CHAM: &str = "GET /api/v1/quan-tri/truy-van-cham";
const SO_CHO_LECH: usize = 8;
/// Header nhãn lượt so có kiểm soát (scripts/kt1_so.py gắn; phân biệt với lượt thật khi đếm KT-1).
pub const HEADER_KT1: &str = "x-banin-kt1";
pub const NHAN_KIEM_SOAT: &str = "so-co-kiem-soat";

/// Nguồn của một lần so để đếm KT-1: `kiem_soat` chỉ khi header nhãn đúng nguyên văn, còn lại `that`.
fn nguon_kt1(dau: &hyper::http::request::Parts) -> &'static str {
    match dau.headers.get(HEADER_KT1).and_then(|v| v.to_str().ok()) {
        Some(NHAN_KIEM_SOAT) => "kiem_soat",
        _ => "that",
    }
}

static DA_BAO_LOI_DEM: AtomicBool = AtomicBool::new(false);

/// (khớp, lệch, 5xx) của một lần so có kết luận. 5xx tính cả hai phía: Python 200 mà Rust 502
/// là lỗi 5xx của cửa (điều kiện KT-1), không chỉ là một lượt lệch thường.
fn tinh_dem(khop: bool, ma_py: StatusCode, ma_rust: StatusCode) -> (i64, i64, i64) {
    let (so_khop, so_lech) = if khop { (1_i64, 0_i64) } else { (0, 1) };
    let so_5xx = i64::from(ma_py.as_u16() >= 500 || ma_rust.as_u16() >= 500);
    (so_khop, so_lech, so_5xx)
}

/// Cộng một lần so có kết luận vào `kt1_so_ngay` (ngày giờ Việt Nam). Không kết luận được thì nơi gọi không gọi hàm này.
async fn dem_kt1(app: &UngDung, tuyen: &str, nguon: &str, khop: bool, ma_py: StatusCode, ma_rust: StatusCode) {
    let (so_khop, so_lech, so_5xx) = tinh_dem(khop, ma_py, ma_rust);
    let kq = sqlx::query(
        "INSERT INTO kt1_so_ngay (tuyen, ngay, nguon, so_khop, so_lech, so_5xx)
         VALUES ($1, (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date, $2, $3, $4, $5)
         ON CONFLICT (tuyen, ngay, nguon) DO UPDATE SET
             so_khop = kt1_so_ngay.so_khop + EXCLUDED.so_khop,
             so_lech = kt1_so_ngay.so_lech + EXCLUDED.so_lech,
             so_5xx = kt1_so_ngay.so_5xx + EXCLUDED.so_5xx,
             cap_nhat = now()",
    )
    .bind(tuyen)
    .bind(nguon)
    .bind(so_khop)
    .bind(so_lech)
    .bind(so_5xx)
    .execute(&app.be)
    .await;
    if let Err(e) = kq
        && !DA_BAO_LOI_DEM.swap(true, Ordering::Relaxed)
    {
        ghi!(
            "KT-1: không đếm được lượt so vào kt1_so_ngay ({}); lượt so vẫn chạy, chỉ thiếu bằng chứng đếm",
            crate::loi_api::loai_csdl(&e)
        );
    }
}

pub async fn chay_kem(app: Arc<UngDung>, i: usize, so: Vec<i64>, yeu_cau: Request<Body>) -> Response<Body> {
    chay_kem_chung(app, i, yeu_cau, move |a, d| {
        let s = so.clone();
        async move { doc(chay(&a, i, s, &d, true).await).await }
    })
    .await
}

/// `su-kien` ở chế độ `so` với `mot_lan=1|true` (#1073): Python vẫn trả lời người dùng, bản Rust chạy kèm
/// (chỉ đọc, không ghi lần dùng cuối của phiên) rồi so từng byte luồng đóng ngay. Luồng mở không vào đây.
pub async fn chay_kem_su_kien(app: Arc<UngDung>, i: usize, yeu_cau: Request<Body>) -> Response<Body> {
    chay_kem_chung(app, i, yeu_cau, |a, d| async move { doc(su_kien::chay_so(a, d).await).await }).await
}

async fn chay_kem_chung<F, Fut>(app: Arc<UngDung>, i: usize, yeu_cau: Request<Body>, chay_rust: F) -> Response<Body>
where
    F: Fn(Arc<UngDung>, hyper::http::request::Parts) -> Fut + Clone + Send + 'static,
    Fut: std::future::Future<Output = Option<(StatusCode, Vec<u8>)>> + Send + 'static,
{
    let (dau, than) = yeu_cau.into_parts();
    let (a, d, f) = (Arc::clone(&app), dau.clone(), chay_rust.clone());
    // tác vụ mới không mang mã yêu cầu theo: gắn lại để dòng nhường Python của lần chạy song song cũng có mã
    let ma_yc = crate::ma_yeu_cau::hien_tai();
    let rust = tokio::spawn(crate::ma_yeu_cau::trong(ma_yc.clone(), async move { f(a, d).await }));
    let (dau_tl, than_tl) = chuyen_tiep::chuyen(&app, Request::from_parts(dau.clone(), than)).await.into_parts();
    let b = match gom(than_tl).await {
        Gom::Du(b) => b,
        // trả lời lớn: người dùng vẫn nhận nguyên trả lời của Python, chỉ không so
        Gom::Qua(dau_than, con) => {
            ghi!(
                "{}: trả lời quá {} MB, không so",
                tuyen::BANG.get(i).map_or("?", |t| t.ten),
                TRAN_SO >> 20
            );
            return Response::from_parts(dau_tl, Body::new(Noi { dau: Some(dau_than), con }));
        }
        Gom::Hong => {
            let cau = "Máy chủ ngắt giữa chừng — thử lại.";
            return crate::tra_loi::loi(&app, &dau.headers, StatusCode::BAD_GATEWAY, "may_chu_dang_ban", cau);
        }
    };
    let (ma_py, tl_py) = (dau_tl.status, b.clone());
    let nguon = nguon_kt1(&dau);
    tokio::spawn(crate::ma_yeu_cau::trong(ma_yc, async move {
        let Some(t) = tuyen::BANG.get(i) else { return };
        let truy_van = dau.uri.query().map(str::to_string);
        let lan_1 = rust.await.ok().flatten();
        if let Some((ma_rust, than_rust)) = &lan_1
            && so_hai(t.ten, truy_van.as_deref(), ma_py, &tl_py, *ma_rust, than_rust).is_empty()
        {
            dem_kt1(&app, t.ten, nguon, true, ma_py, *ma_rust).await;
            return;
        }
        // Lần một lệch hoặc không chạy được: chạy lại sau khi Python xong mới kết luận (không kết luận được thì không đếm).
        let Some((ma, than)) = chay_rust(Arc::clone(&app), dau).await else {
            return;
        };
        let lech = so_hai(t.ten, truy_van.as_deref(), ma_py, &tl_py, ma, &than);
        if lech.is_empty() {
            dem_kt1(&app, t.ten, nguon, true, ma_py, ma).await;
        } else {
            ghi!("LỆCH {}: {}", t.ten, lech.join(", "));
            dem_kt1(&app, t.ten, nguon, false, ma_py, ma).await;
        }
    }));
    Response::from_parts(dau_tl, Body::from(b))
}

enum Gom {
    Du(Bytes),
    /// Phần đã đọc (vượt TRAN_SO) và phần thân còn lại.
    Qua(Bytes, Body),
    Hong,
}

/// Đọc thân tới TRAN_SO.
async fn gom(mut than: Body) -> Gom {
    let mut b = Vec::new();
    loop {
        match std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
            None => return Gom::Du(b.into()),
            Some(Err(_)) => return Gom::Hong,
            Some(Ok(f)) => {
                if let Some(d) = f.data_ref() {
                    b.extend_from_slice(d);
                    if b.len() > TRAN_SO {
                        return Gom::Qua(b.into(), than);
                    }
                }
            }
        }
    }
}

/// Phần đã đọc rồi tới phần còn lại.
struct Noi {
    dau: Option<Bytes>,
    con: Body,
}

impl http_body::Body for Noi {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        if let Some(d) = self.dau.take() {
            return Poll::Ready(Some(Ok(Frame::data(d))));
        }
        Pin::new(&mut self.con).poll_frame(cx)
    }

    fn is_end_stream(&self) -> bool {
        self.dau.is_none() && self.con.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        let con = self.con.size_hint();
        let n = self.dau.as_ref().map_or(0, |d| d.len() as u64);
        let mut h = SizeHint::new();
        if let Some(c) = con.upper() {
            h.set_upper(c + n); // trước set_lower: cận dưới không được vượt cận trên
        }
        h.set_lower(con.lower() + n);
        h
    }
}

async fn doc(tl: Option<Response<Body>>) -> Option<(StatusCode, Vec<u8>)> {
    let (dau, than) = tl?.into_parts();
    Some((dau.status, to_bytes(than, TRAN_SO).await.ok()?.to_vec()))
}

/// Chỗ lệch của hai trả lời (tối đa SO_CHO_LECH chỗ). `tuyen`/`truy_van` chỉ để chọn cách so nội dung
/// của hai tuyến số đo sống khi cả hai cùng 200 (#1073); mọi trường hợp còn lại so nguyên văn như cũ.
fn so_hai(tuyen: &str, truy_van: Option<&str>, ma_a: StatusCode, a: &[u8], ma_b: StatusCode, b: &[u8]) -> Vec<String> {
    if ma_a != ma_b {
        return vec![format!("mã {} / {}", ma_a.as_u16(), ma_b.as_u16())];
    }
    let mut ra = Vec::new();
    match (serde_json::from_slice::<Value>(a), serde_json::from_slice::<Value>(b)) {
        (Ok(a), Ok(b)) if ma_a == StatusCode::OK && tuyen == TUYEN_SO_DO => lech_so_do(&a, &b, &mut ra),
        (Ok(a), Ok(b)) if ma_a == StatusCode::OK && tuyen == TUYEN_TRUY_VAN_CHAM => lech_truy_van_cham(&a, &b, truy_van, &mut ra),
        (Ok(a), Ok(b)) => lech(&a, &b, "$", &mut ra),
        _ if a != b => ra.push("thân không phải JSON".into()),
        _ => {}
    }
    ra.truncate(SO_CHO_LECH);
    ra
}

fn khoa_dung(v: &Value, khoa: &[&str]) -> bool {
    v.as_object()
        .is_some_and(|o| o.len() == khoa.len() && khoa.iter().all(|k| o.contains_key(*k)))
}

fn so_nguyen_khong_am(v: Option<&Value>) -> bool {
    v.and_then(Value::as_i64).is_some_and(|n| n >= 0)
}

fn so_khong_am(v: Option<&Value>) -> bool {
    v.and_then(Value::as_f64).is_some_and(|n| n.is_finite() && n >= 0.0)
}

/// `quan-tri/so-do` (#1073): số đo theo tiến trình của hai bản không bao giờ bằng nhau (giờ khởi động, số đếm
/// theo tuyến, bể kết nối/cổng) và `viec` là số sống từ CSDL chung — chỉ so hình dạng đủ khóa/kiểu/số không âm
/// như `tests/may_chu_trung_tam/so_cua.py`, cộng `nguong_cham_ms` phải bằng nhau (cùng cấu hình). Sai dạng ở
/// một bên vẫn là lệch; giá trị số đo lệch nhau thì không.
fn lech_so_do(a: &Value, b: &Value, ra: &mut Vec<String>) {
    let khoa = ["tien_trinh", "yeu_cau", "tuyen", "be_ket_noi", "cong", "viec"];
    if !khoa_dung(a, &khoa) || !khoa_dung(b, &khoa) {
        ra.push("so-do: thiếu khóa".into());
        return;
    }
    let dung = |v: &Value| {
        let (tt, yc) = (&v["tien_trinh"], &v["yeu_cau"]);
        khoa_dung(tt, &["tu_luc", "giay_chay"])
            && tt["tu_luc"].is_string()
            && so_khong_am(tt.get("giay_chay"))
            && khoa_dung(yc, &["tong", "loi_5xx", "cham", "nguong_cham_ms"])
            && ["tong", "loi_5xx", "cham", "nguong_cham_ms"]
                .iter()
                .all(|k| so_nguyen_khong_am(yc.get(k)))
            && v["tuyen"].as_array().is_some_and(|ds| {
                ds.iter().all(|d| {
                    khoa_dung(d, &["tuyen", "so", "loi_5xx", "cham", "tb_ms", "lon_nhat_ms"])
                        && d["tuyen"].is_string()
                        && ["so", "loi_5xx", "cham"].iter().all(|k| so_nguyen_khong_am(d.get(k)))
                        && ["tb_ms", "lon_nhat_ms"].iter().all(|k| so_khong_am(d.get(k)))
                })
            })
            // bể kết nối của Python có thể là null (bể không có hàm đếm), của Rust là số nguyên.
            // Riêng `vuot` của Python là pool.overflow() của SQLAlchemy: âm khi bể chưa tạo đủ
            // pool_size kết nối (mới tạo: -5, mượn 1: -4 — Kiểm tổng #757 đỏ đúng chỗ này), dương
            // khi đã vượt cỡ bể; của Rust luôn 0 (sqlx không có tràn bể). Chỉ đòi số nguyên/null.
            && khoa_dung(&v["be_ket_noi"], &["so_ket_noi", "dang_muon", "ranh", "vuot"])
            && ["so_ket_noi", "dang_muon", "ranh"]
                .iter()
                .all(|k| v["be_ket_noi"].get(k).is_some_and(|x| x.is_null() || so_nguyen_khong_am(Some(x))))
            && v["be_ket_noi"].get("vuot").is_some_and(|x| x.is_null() || x.as_i64().is_some())
            && khoa_dung(&v["cong"], &["so_cho", "dang_giu", "dang_cho", "tu_choi"])
            && ["so_cho", "dang_giu", "dang_cho", "tu_choi"]
                .iter()
                .all(|k| so_nguyen_khong_am(v["cong"].get(k)))
            && khoa_dung(&v["viec"], &["cho", "cho_lau_nhat_phut", "dang_lam", "qua_han_thue"])
            && ["cho", "cho_lau_nhat_phut", "dang_lam", "qua_han_thue"]
                .iter()
                .all(|k| so_nguyen_khong_am(v["viec"].get(k)))
    };
    if !dung(a) || !dung(b) {
        ra.push("so-do: sai dạng".into());
    } else if a["yeu_cau"]["nguong_cham_ms"] != b["yeu_cau"]["nguong_cham_ms"] {
        ra.push("$.yeu_cau.nguong_cham_ms".into());
    }
}

/// `quan-tri/truy-van-cham` (#1073): `pg_stat_statements` trôi giữa hai lượt gọi (chính lượt gọi trước đã ghi
/// thêm vào bảng thống kê) nên số lần/tổng/trung bình không so nguyên văn được. So phần ổn định: `bat`/`ly_do`
/// nguyên văn, tập câu đã rút gọn (không kể thứ tự — thứ tự do số trôi quyết định), hình dạng từng dòng, số
/// dòng không vượt `gioi_han`, và từng bản tự sắp xếp giảm dần theo cột `xep` đã xin. Tập câu khác nhau (câu
/// mới lọt vào top giữa hai lượt) vẫn là lệch — lần chạy lại sau Python xong là cơ hội khớp lại.
fn lech_truy_van_cham(a: &Value, b: &Value, truy_van: Option<&str>, ra: &mut Vec<String>) {
    let cap: Vec<(String, String)> = form_urlencoded::parse(truy_van.unwrap_or_default().as_bytes())
        .into_owned()
        .collect();
    let lay = |ten: &str| cap.iter().find(|(k, _)| k == ten).map(|(_, v)| v.as_str());
    let gioi_han = lay("gioi_han").and_then(|v| v.parse::<usize>().ok()).unwrap_or(10);
    let cot_xep = if lay("xep") == Some("tb") { "tb_ms" } else { "tong_ms" };
    let dung = |v: &Value| {
        khoa_dung(v, &["bat", "ly_do", "truy_van"])
            && v["bat"].is_boolean()
            && (v["ly_do"].is_null() || v["ly_do"].is_string())
            && v["truy_van"].as_array().is_some_and(|ds| {
                ds.len() <= gioi_han
                    && ds.iter().all(|d| {
                        khoa_dung(d, &["cau", "so_lan", "tong_ms", "tb_ms", "lon_nhat_ms", "so_dong"])
                            && d["cau"].is_string()
                            && ["so_lan", "so_dong"].iter().all(|k| so_nguyen_khong_am(d.get(k)))
                            && ["tong_ms", "tb_ms", "lon_nhat_ms"].iter().all(|k| so_khong_am(d.get(k)))
                    })
                    && ds
                        .windows(2)
                        .all(|w| w[0][cot_xep].as_f64().unwrap_or(0.0) >= w[1][cot_xep].as_f64().unwrap_or(0.0))
            })
    };
    if !dung(a) || !dung(b) {
        ra.push("truy-van-cham: sai dạng".into());
        return;
    }
    if a["bat"] != b["bat"] {
        ra.push("$.bat".into());
    }
    if a["ly_do"] != b["ly_do"] {
        ra.push("$.ly_do".into());
    }
    let cau = |v: &Value| {
        let mut ds: Vec<String> = v["truy_van"]
            .as_array()
            .map(|ds| ds.iter().filter_map(|d| d["cau"].as_str().map(str::to_string)).collect())
            .unwrap_or_default();
        ds.sort_unstable();
        ds
    };
    if cau(a) != cau(b) {
        ra.push("$.truy_van[].cau".into());
    }
}

fn lech(a: &Value, b: &Value, duong: &str, ra: &mut Vec<String>) {
    if ra.len() >= SO_CHO_LECH || a == b {
        return;
    }
    match (a, b) {
        (Value::Object(x), Value::Object(y)) => {
            for k in x.keys().chain(y.keys().filter(|k| !x.contains_key(*k))) {
                match (x.get(k), y.get(k)) {
                    (Some(p), Some(q)) => lech(p, q, &format!("{duong}.{k}"), ra),
                    _ => ra.push(format!("{duong}.{k} chỉ có ở một bên")),
                }
            }
        }
        (Value::Array(x), Value::Array(y)) if x.len() == y.len() => {
            for (i, (p, q)) in x.iter().zip(y).enumerate() {
                lech(p, q, &format!("{duong}[{i}]"), ra);
            }
        }
        (Value::Array(x), Value::Array(y)) => ra.push(format!("{duong} dài {} / {}", x.len(), y.len())),
        _ => ra.push(duong.to_string()),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chi_ra_cho_lech_khong_lo_gia_tri() {
        let s = |a: &str, b: &str| so_hai("GET /khac", None, StatusCode::OK, a.as_bytes(), StatusCode::OK, b.as_bytes());
        assert!(s(r#"{"a": 1.10, "b": [1]}"#, r#"{"b":[1],"a":1.1}"#).is_empty());
        assert_eq!(s(r#"{"a": 1}"#, r#"{"a": 1.0}"#), ["$.a"]);
        assert_eq!(
            s(r#"[{"ten": "x"}]"#, r#"[{"ten": "y", "them": 1}]"#),
            ["$[0].ten", "$[0].them chỉ có ở một bên"]
        );
        assert_eq!(s("[1]", "[]"), ["$ dài 1 / 0"]);
        assert_eq!(
            so_hai("GET /khac", None, StatusCode::OK, b"", StatusCode::NOT_FOUND, b""),
            ["mã 200 / 404"]
        );
        // suc-khoe so nguyên văn: ban_csdl khác nhau là lệch, không chuẩn hoá.
        let sk = |a: &str, b: &str| {
            so_hai(
                "GET /api/v1/suc-khoe",
                None,
                StatusCode::OK,
                a.as_bytes(),
                StatusCode::OK,
                b.as_bytes(),
            )
        };
        assert!(sk(r#"{"ok":true,"ban_csdl":"sqlx-0011"}"#, r#"{"ok":true,"ban_csdl":"sqlx-0011"}"#).is_empty());
        assert_eq!(
            sk(r#"{"ok":true}"#, r#"{"ok":true,"ban_csdl":null}"#),
            ["$.ban_csdl chỉ có ở một bên"]
        );
        // su-kien mot_lan: thân SSE không phải JSON, so từng byte.
        let sse = b"id: 1\nevent: them\ndata: {\"a\": 1}\n\n";
        assert!(so_hai("GET /api/v1/su-kien", Some("mot_lan=1"), StatusCode::OK, sse, StatusCode::OK, sse).is_empty());
        assert_eq!(
            so_hai("GET /api/v1/su-kien", Some("mot_lan=1"), StatusCode::OK, sse, StatusCode::OK, b""),
            ["thân không phải JSON"]
        );
    }

    #[test]
    fn so_do_chi_so_hinh_dang_khong_so_so_song() {
        let than = |tong: i64, nguong: i64, viec_cho: i64, vuot: i64| {
            format!(
                r#"{{"tien_trinh":{{"tu_luc":"2026-12-24T00:00:00+00:00","giay_chay":60.5}},
                "yeu_cau":{{"tong":{tong},"loi_5xx":0,"cham":1,"nguong_cham_ms":{nguong}}},
                "tuyen":[{{"tuyen":"GET /api/v1/toi","so":{tong},"loi_5xx":0,"cham":0,"tb_ms":1.0,"lon_nhat_ms":2.0}}],
                "be_ket_noi":{{"so_ket_noi":5,"dang_muon":1,"ranh":4,"vuot":{vuot}}},
                "cong":{{"so_cho":10,"dang_giu":1,"dang_cho":0,"tu_choi":0}},
                "viec":{{"cho":{viec_cho},"cho_lau_nhat_phut":0,"dang_lam":4,"qua_han_thue":1}}}}"#
            )
        };
        let s = |a: &str, b: &str| so_hai(TUYEN_SO_DO, None, StatusCode::OK, a.as_bytes(), StatusCode::OK, b.as_bytes());
        // Số đếm tiến trình + viec sống lệch nhau: không phải lệch nội dung.
        assert!(s(&than(10, 500, 3, 0), &than(999, 500, 0, 0)).is_empty());
        // vuot âm của Python (pool.overflow() khi bể chưa đầy) so với 0 của Rust: khớp (#757).
        assert!(s(&than(10, 500, 3, -4), &than(10, 500, 3, 0)).is_empty());
        // Ngưỡng chậm là cấu hình chung: khác nhau là lệch thật.
        assert_eq!(s(&than(10, 500, 3, 0), &than(10, 1000, 3, 0)), ["$.yeu_cau.nguong_cham_ms"]);
        // Sai dạng (số âm ngoài vuot, vuot không phải số nguyên, thiếu khóa) vẫn bị bắt; lỗi 403 so nguyên văn.
        assert_eq!(s(&than(10, 500, 3, 0), &than(-1, 500, 3, 0)), ["so-do: sai dạng"]);
        assert_eq!(
            s(&than(10, 500, 3, 0), &than(10, 500, 3, 0).replace("\"vuot\":0", "\"vuot\":0.5")),
            ["so-do: sai dạng"]
        );
        assert_eq!(s(&than(10, 500, 3, 0), r#"{"loi":"x"}"#), ["so-do: thiếu khóa"]);
        let loi = |a: &str, b: &str| {
            so_hai(
                TUYEN_SO_DO,
                None,
                StatusCode::FORBIDDEN,
                a.as_bytes(),
                StatusCode::FORBIDDEN,
                b.as_bytes(),
            )
        };
        assert_eq!(loi(r#"{"loi":"a"}"#, r#"{"loi":"b"}"#), ["$.loi"]);
    }

    #[test]
    fn truy_van_cham_so_tap_cau_khong_so_so_troi() {
        let dong =
            |cau: &str, tong: f64| format!(r#"{{"cau":"{cau}","so_lan":3,"tong_ms":{tong},"tb_ms":1.0,"lon_nhat_ms":2.0,"so_dong":4}}"#);
        let than = |ds: String| format!(r#"{{"bat":true,"ly_do":null,"truy_van":[{ds}]}}"#);
        let s =
            |a: &str, b: &str, q: Option<&str>| so_hai(TUYEN_TRUY_VAN_CHAM, q, StatusCode::OK, a.as_bytes(), StatusCode::OK, b.as_bytes());
        let a = than(format!("{},{}", dong("select 1", 30.0), dong("select 2", 10.0)));
        // Số trôi + thứ tự đổi theo số mới, tập câu như cũ: khớp.
        let b = than(format!("{},{}", dong("select 2", 40.0), dong("select 1", 31.0)));
        assert!(s(&a, &b, Some("gioi_han=3")).is_empty());
        // Câu khác lọt vào top: lệch. Chưa bật extension: bat/ly_do so nguyên văn.
        let c = than(dong("select 3", 99.0));
        assert_eq!(s(&a, &c, Some("gioi_han=3")), ["$.truy_van[].cau"]);
        let tat = r#"{"bat":false,"ly_do":"chưa cài","truy_van":[]}"#;
        assert!(s(tat, tat, None).is_empty());
        assert_eq!(s(tat, &a, None), ["$.bat", "$.ly_do", "$.truy_van[].cau"]);
        // Vượt gioi_han đã xin hoặc tự sắp xếp sai cột xep: sai dạng.
        assert_eq!(s(&a, &a, Some("gioi_han=1")), ["truy-van-cham: sai dạng"]);
        let nguoc = than(format!("{},{}", dong("select 2", 10.0), dong("select 1", 30.0)));
        assert_eq!(s(&nguoc, &nguoc, Some("gioi_han=3&xep=tong")), ["truy-van-cham: sai dạng"]);
    }

    #[test]
    fn dem_5xx_ca_hai_phia() {
        // Rust 502 trong khi Python 200: lệch + 5xx (trước đây chỉ lệch, gate thiếu bằng chứng 5xx của cửa).
        assert_eq!(tinh_dem(false, StatusCode::OK, StatusCode::BAD_GATEWAY), (0, 1, 1));
        assert_eq!(tinh_dem(false, StatusCode::BAD_GATEWAY, StatusCode::OK), (0, 1, 1));
        // Cả hai cùng 502 giống hệt nhau: khớp nhưng vẫn là ngày có 5xx, chuỗi sạch phải reset.
        assert_eq!(tinh_dem(true, StatusCode::BAD_GATEWAY, StatusCode::BAD_GATEWAY), (1, 0, 1));
        assert_eq!(tinh_dem(true, StatusCode::OK, StatusCode::OK), (1, 0, 0));
    }

    #[test]
    fn nguon_kt1_chi_kiem_soat_khi_nhan_dung_nguyen_van() {
        let dau = |nhan: Option<&str>| {
            let mut yc = Request::builder().uri("/api/v1/suc-khoe");
            if let Some(n) = nhan {
                yc = yc.header(HEADER_KT1, n);
            }
            yc.body(Body::empty()).unwrap().into_parts().0
        };
        assert_eq!(nguon_kt1(&dau(Some(NHAN_KIEM_SOAT))), "kiem_soat");
        assert_eq!(nguon_kt1(&dau(None)), "that");
        assert_eq!(nguon_kt1(&dau(Some("khac"))), "that");
    }
}
