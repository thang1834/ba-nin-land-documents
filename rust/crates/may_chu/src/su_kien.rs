//! GET /api/v1/su-kien — luồng sự kiện (SSE) như routers/su_kien.py + dong_bo.doc_su_kien sau #653:
//!
//! - Mở: kiểm phiên như mọi tuyến (xac_thuc.nguoi_hien_tai, kể cả hai lệnh ghi lần dùng cuối / hạn phiên web; khóa máy thợ → 403), con trỏ
//!   = `tu`, không có thì header `Last-Event-ID` (chữ số), không có nữa thì id sự kiện mới nhất.
//! - Luồng đang mở không giữ kết nối CSDL: MỘT tác vụ canh mỗi cửa ([`Chuong`]) mỗi giây hỏi id sự kiện mới nhất và những phiên còn dùng
//!   được, có gì mới thì đánh thức các luồng; luồng được đánh thức tự đọc phần của mình (phiên + quyền đọc lại mỗi lần, ≤ 200 sự kiện một
//!   lần, theo id). Mọi lần chạm CSDL của tuyến (mở, đọc) qua [`SO_LUONG`] chỗ — bao nhiêu app mở cùng lúc cũng chỉ chừng đó kết nối.
//! - Đăng ký với tác vụ canh TRƯỚC lần đọc đầu, xóa cờ TRƯỚC mỗi lần đọc: sự kiện commit sau lần đọc chắc chắn đặt lại cờ. 15 giây không
//!   gửi gì → `: ping`. Phiên hết hiệu lực / người bị khóa → `event: het_phien` rồi đóng. `mot_lan=1`: gửi phần còn thiếu rồi đóng.
//! - Dòng `data:` viết như `json.dumps(…, ensure_ascii=False)` của bản Python (dấu cách sau `,` / `:`, số thực theo repr) — trùng từng byte.
//! - Cửa tắt: mọi luồng đóng ngay (không giữ máy tới hết hạn tắt êm).

use std::collections::HashSet;
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};
use std::task::{Context, Poll};
use std::time::Duration;

use axum::body::{Body, Bytes};
use http_body::Frame;
use hyper::header::{self, HeaderValue};
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgPool;
use sqlx::types::Json;
use tokio::sync::{Notify, Semaphore, SemaphorePermit, mpsc, watch};
use tokio::time::Instant;

use crate::ban_web::bam_hex;
use crate::csdl::KetNoi;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, loai_csdl};
use crate::{UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};

pub const DUONG: &str = "/api/v1/su-kien";
/// routers/su_kien.MAX_EVENTS_PER_READ, POLL_INTERVAL_SECONDS, PING_INTERVAL_SECONDS, POOL_WORKERS
const LO: usize = 200;
const NHIP: Duration = Duration::from_secs(1);
const PING: Duration = Duration::from_secs(15);
pub const SO_LUONG: usize = 3;

/// Một luồng đang mở: `co` được đặt khi có thể có gì để đọc.
struct Nghe {
    bam: String,
    co: AtomicBool,
    bao: Notify,
}

impl Nghe {
    fn danh_thuc(&self) {
        self.co.store(true, Ordering::SeqCst);
        self.bao.notify_one();
    }
}

#[derive(Default)]
struct Trong {
    nghe: Vec<Arc<Nghe>>,
    dang_canh: bool,
}

/// Tác vụ canh chung của các luồng sự kiện trong cửa; chỉ chạy khi có luồng đang mở.
pub struct Chuong {
    trong: Mutex<Trong>,
    cho: Semaphore,
    tat: watch::Sender<bool>,
}

impl Default for Chuong {
    fn default() -> Self {
        Self {
            trong: Mutex::default(),
            cho: Semaphore::new(SO_LUONG),
            tat: watch::Sender::new(false),
        }
    }
}

impl Chuong {
    fn khoa(&self) -> MutexGuard<'_, Trong> {
        self.trong.lock().unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    fn vao(self: &Arc<Self>, be: &PgPool, bam: String) -> Arc<Nghe> {
        let n = Arc::new(Nghe {
            bam,
            co: AtomicBool::new(false),
            bao: Notify::new(),
        });
        let mut t = self.khoa();
        t.nghe.push(Arc::clone(&n));
        if !t.dang_canh {
            t.dang_canh = true;
            tokio::spawn(canh(Arc::clone(self), be.clone()));
        }
        n
    }

    fn ra(&self, n: &Arc<Nghe>) {
        self.khoa().nghe.retain(|x| !Arc::ptr_eq(x, n));
    }

    /// Cửa đang tắt: đóng mọi luồng, dừng tác vụ canh.
    pub fn tat(&self) {
        self.tat.send_replace(true);
    }

    /// Số luồng đang mở (đo, test).
    pub fn so_luong(&self) -> usize {
        self.khoa().nghe.len()
    }

    /// Chờ một trong [`SO_LUONG`] chỗ chạm CSDL của tuyến sự kiện; giữ giấy phép suốt lần chạm.
    /// None khi semaphore đã đóng (cửa đang tắt).
    async fn cho_cham_csdl(&self) -> Option<SemaphorePermit<'_>> {
        self.cho.acquire().await.ok()
    }
}

/// Chuong._chay: mỗi NHIP hỏi CSDL một lần cho mọi luồng.
async fn canh(ch: Arc<Chuong>, be: PgPool) {
    let mut moc: Option<i64> = None; // None: lượt đầu / vừa không hỏi được → đánh thức tất cả
    let mut tat = ch.tat.subscribe();
    loop {
        let ds = {
            let mut t = ch.khoa();
            if t.nghe.is_empty() || *tat.borrow() {
                t.dang_canh = false;
                return;
            }
            t.nghe.clone()
        };
        let cac_bam: Vec<&str> = ds.iter().map(|n| n.bam.as_str()).collect::<HashSet<_>>().into_iter().collect();
        match hoi(&be, &cac_bam).await {
            Ok((moi, con)) => {
                // luồng vào trong lúc hỏi: lần đọc đầu của nó có thể trước sự kiện câu hỏi vừa thấy → đánh thức
                let sau = ch.khoa().nghe.clone();
                for n in sau {
                    if Some(moi) != moc || !con.contains(&n.bam) || !ds.iter().any(|x| Arc::ptr_eq(x, &n)) {
                        n.danh_thuc();
                    }
                }
                moc = Some(moi);
            }
            Err(e) => {
                ghi!("luồng canh sự kiện không hỏi được CSDL ({})", loai_csdl(&e));
                moc = None;
            }
        }
        tokio::select! {
            () = tokio::time::sleep(NHIP) => {}
            _ = tat.changed() => {}
        }
    }
}

/// (id sự kiện mới nhất, những băm phiên còn hiệu lực và người chưa bị khóa) — dong_bo.id_su_kien_moi_nhat + xac_thuc.con_dung_duoc.
async fn hoi(be: &PgPool, cac_bam: &[&str]) -> Result<(i64, HashSet<String>), sqlx::Error> {
    let mut kn = be.acquire().await?;
    let moi: i64 = sqlx::query_scalar("SELECT coalesce(max(id), 0) FROM su_kien")
        .fetch_one(&mut *kn)
        .await?;
    let con: Vec<String> = sqlx::query_scalar(
        "SELECT u.b FROM phien_dang_nhap p JOIN thiet_bi t ON t.id = p.thiet_bi_id JOIN nguoi_dung n ON n.id = t.nguoi_dung_id,
                unnest(ARRAY[p.bam, CASE WHEN p.xoay_luc > now() - interval '10 minutes' THEN p.bam_cu END]) AS u(b)
          WHERE (p.bam = ANY($1) OR p.bam_cu = ANY($1)) AND u.b = ANY($1)
            AND n.khoa IS false AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now() AND t.thu_hoi_luc IS NULL
            AND (t.loai <> 'web' OR p.tao_luc > now() - interval '30 days')",
    )
    .bind(cac_bam)
    .fetch_all(&mut *kn)
    .await?;
    Ok((moi, con.into_iter().collect()))
}

// ------------------------------------------------------------------------------------------------------------ mở luồng
/// Tham số của tuyến: `tu` (int | None), `mot_lan` (bool). Dạng pydantic còn tự hiểu (dấu, khoảng trắng, "yes"…) hay tham số lặp → nhường.
fn tham_so(dau: &Parts) -> Kq<(Option<i64>, bool)> {
    tham_so_truy_van(dau.uri.query())
}

fn tham_so_truy_van(truy_van: Option<&str>) -> Kq<(Option<i64>, bool)> {
    let cap: Vec<(String, String)> = form_urlencoded::parse(truy_van.unwrap_or_default().as_bytes())
        .into_owned()
        .collect();
    let mot = |ten: &str| -> Kq<Option<&str>> {
        let mut co = cap.iter().filter(|(k, _)| k == ten);
        let gt = co.next().map(|(_, v)| v.as_str());
        if co.next().is_some() {
            return Err(Loi::Nhuong("tham số lặp"));
        }
        Ok(gt)
    };
    let tu = mot("tu")?
        .map(|v| so_thuan(v).ok_or(Loi::Nhuong("tu không phải số thường")))
        .transpose()?;
    let mot_lan = match mot("mot_lan")? {
        None | Some("false" | "0") => false,
        Some("true" | "1") => true,
        Some(_) => return Err(Loi::Nhuong("mot_lan viết lạ")),
    };
    Ok((tu, mot_lan))
}

fn so_thuan(s: &str) -> Option<i64> {
    (!s.is_empty() && s.len() <= 18 && s.bytes().all(|b| b.is_ascii_digit()))
        .then(|| s.parse().ok())
        .flatten()
}

/// `request.headers.get('Last-Event-ID', '').isdigit()` → con trỏ; chữ số Unicode (int() của Python lỗi / hiểu khác) → nhường.
fn last_event_id(dau: &Parts) -> Kq<Option<i64>> {
    let Some(v) = dau.headers.get("last-event-id") else {
        return Ok(None);
    };
    let b = v.as_bytes();
    if !b.is_ascii() {
        return Err(Loi::Nhuong("Last-Event-ID không phải ASCII"));
    }
    if b.is_empty() || !b.iter().all(u8::is_ascii_digit) {
        return Ok(None);
    }
    std::str::from_utf8(b)
        .ok()
        .and_then(so_thuan)
        .map(Some)
        .ok_or(Loi::Nhuong("Last-Event-ID quá dài"))
}

/// Yêu cầu có `mot_lan=1|true` đúng dạng bản Rust hiểu không (#1073): chỉ dạng này mới so nội dung ở chế độ
/// `so` được (luồng đóng ngay). Dạng lạ / luồng mở → false, Python trả lời như cũ và không đếm lượt so.
pub fn mot_lan(uri: &hyper::Uri) -> bool {
    tham_so_truy_van(uri.query()).is_ok_and(|(_, m)| m)
}

/// Chạy kèm để so ở chế độ `so` (`mot_lan`, #1073): chỉ đọc (không ghi lần dùng cuối của phiên — Python đã
/// ghi ở lượt trả lời người dùng), trả luồng đóng ngay / lỗi đăng nhập như Python để so từng byte; phải
/// nhường (dạng lạ, CSDL lỗi) thì None — không kết luận, không đếm, không chuyển Python lần hai.
pub async fn chay_so(app: Arc<UngDung>, dau: Parts) -> Option<Response<Body>> {
    match mo(&app, &dau, true).await {
        Ok(tl) => Some(tl),
        Err(Loi::Api { status, than }) => Some(tra_loi::cua_tuyen(&app, &dau, status, than.to_string().into_bytes())),
        Err(e) => {
            let vi = match e {
                Loi::Nhuong(vi) => vi.to_string(),
                Loi::Csdl(e) => format!("CSDL — {}", loai_csdl(&e)),
                Loi::Api { .. } => String::new(),
            };
            ghi!("GET {DUONG} nhường Python: {vi}");
            None
        }
    }
}

/// Yêu cầu GET /api/v1/su-kien đã bật bản Rust: trả luồng, lỗi đăng nhập như Python, hay chuyển Python khi phải nhường.
pub async fn xu_ly(app: Arc<UngDung>, yeu_cau: Request<Body>) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    match mo(&app, &dau, false).await {
        Ok(tl) => tl,
        Err(Loi::Api { status, than }) => tra_loi::cua_tuyen(&app, &dau, status, than.to_string().into_bytes()),
        Err(e) => {
            let vi = match e {
                Loi::Nhuong(vi) => vi.to_string(),
                Loi::Csdl(e) => format!("CSDL — {}", loai_csdl(&e)),
                Loi::Api { .. } => String::new(),
            };
            ghi!("GET {DUONG} nhường Python: {vi}");
            chuyen_tiep::chuyen(&app, Request::from_parts(dau, than)).await
        }
    }
}

async fn mo(app: &Arc<UngDung>, dau: &Parts, chi_doc: bool) -> Kq<Response<Body>> {
    let (tu, mot_lan) = tham_so(dau)?;
    let tu = {
        let _cho = app.su_kien.cho_cham_csdl().await.ok_or(Loi::Nhuong("cửa đang tắt"))?;
        let (mut kn, _ai) = tokio::time::timeout(crate::HAN_TUYEN, xac_thuc::vao(app, dau, false, chi_doc))
            .await
            .map_err(|_| Loi::Nhuong("quá giờ"))??;
        let tu = match tu {
            Some(t) => t,
            None => match last_event_id(dau)? {
                Some(t) => t,
                None => {
                    sqlx::query_scalar("SELECT coalesce(max(id), 0) FROM su_kien")
                        .fetch_one(&mut *kn)
                        .await?
                }
            },
        };
        if let KetNoi::GiaoDich(gd) = kn {
            gd.commit().await?;
        }
        tu
    };
    let chuoi = xac_thuc::chuoi_phien(dau);
    let (tx, rx) = mpsc::channel(4);
    tokio::spawn(luong(Arc::clone(app), chuoi, tu, mot_lan, tx));
    let (mut tl, _) = tra_loi::cua_tuyen(app, dau, StatusCode::OK, Vec::new()).into_parts();
    tl.headers
        .insert(header::CONTENT_TYPE, HeaderValue::from_static("text/event-stream; charset=utf-8"));
    tl.headers.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    tl.headers.insert("x-accel-buffering", HeaderValue::from_static("no"));
    Ok(Response::from_parts(tl, Body::new(Than { rx })))
}

// ------------------------------------------------------------------------------------------------------------ luồng
/// Khúc gửi đi; Err: CSDL hỏng giữa chừng — ngắt kết nối như bản Python (lỗi trong bộ sinh của StreamingResponse).
type Khuc = Result<Bytes, ()>;

struct Than {
    rx: mpsc::Receiver<Khuc>,
}

impl http_body::Body for Than {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        self.rx.poll_recv(cx).map(|k| {
            k.map(|k| {
                k.map(Frame::data)
                    .map_err(|()| axum::Error::new(std::io::Error::other("CSDL hỏng giữa luồng sự kiện")))
            })
        })
    }
}

/// Bỏ đăng ký khi luồng kết thúc bằng bất cứ cách nào.
struct Ra<'a>(&'a Chuong, Option<Arc<Nghe>>);

impl Drop for Ra<'_> {
    fn drop(&mut self) {
        if let Some(n) = &self.1 {
            self.0.ra(n);
        }
    }
}

const PING_KHUC: &[u8] = b": ping\n\n";

async fn luong(app: Arc<UngDung>, chuoi: String, tu: i64, mot_lan: bool, tx: mpsc::Sender<Khuc>) {
    let ch = Arc::clone(&app.su_kien);
    let mut tat = ch.tat.subscribe();
    let nghe = (!mot_lan).then(|| ch.vao(&app.be, bam_hex(chuoi.as_bytes())));
    let _ra = Ra(&ch, nghe.clone());
    let gui = |b: Bytes| {
        let tx = tx.clone();
        async move { tx.send(Ok(b)).await.is_ok() }
    };
    let mut con_tro = tu;
    let mut han_ping = Instant::now() + PING;
    loop {
        if let Some(n) = &nghe {
            n.co.store(false, Ordering::SeqCst);
        }
        loop {
            let ds = match mot_vong(&app, &chuoi, con_tro).await {
                Ok(ds) => ds,
                Err(e) => {
                    ghi!("luồng sự kiện ngắt: CSDL — {}", loai_csdl(&e));
                    let _ = tx.send(Err(())).await;
                    return;
                }
            };
            let Some(ds) = ds else {
                let _ = gui(Bytes::from_static(b"event: het_phien\ndata: {}\n\n")).await;
                return;
            };
            let het = ds.len() < LO;
            for (id, khuc) in ds {
                if !gui(Bytes::from(khuc)).await {
                    return;
                }
                con_tro = id;
                han_ping = Instant::now() + PING;
            }
            if het {
                break;
            }
        }
        let Some(n) = &nghe else { return };
        while !n.co.load(Ordering::SeqCst) {
            tokio::select! {
                () = n.bao.notified() => {}
                () = tokio::time::sleep_until(han_ping) => {
                    if !gui(Bytes::from_static(PING_KHUC)).await {
                        return;
                    }
                    han_ping = Instant::now() + PING;
                }
                () = tx.closed() => return,
                _ = tat.changed() => return,
            }
        }
        if *tat.borrow() {
            return;
        }
        if Instant::now() >= han_ping {
            // cứ bị đánh thức mà không có gì của mình: vẫn giữ kết nối
            if !gui(Bytes::from_static(PING_KHUC)).await {
                return;
            }
            han_ping = Instant::now() + PING;
        }
    }
}

/// routers/su_kien._mot_vong: None khi phiên hết hiệu lực / người bị khóa, không thì các sự kiện mới (id, khúc SSE).
async fn mot_vong(app: &UngDung, chuoi: &str, con_tro: i64) -> Result<Option<Vec<(i64, String)>>, sqlx::Error> {
    let _cho = app.su_kien.cho_cham_csdl().await.ok_or(sqlx::Error::PoolClosed)?;
    let mut kn = app.be.acquire().await?;
    let nguoi = if chuoi.is_empty() {
        None
    } else {
        sqlx::query(
            "SELECT n.id, n.vai, n.khoa FROM phien_dang_nhap p JOIN thiet_bi t ON t.id = p.thiet_bi_id
               JOIN nguoi_dung n ON n.id = t.nguoi_dung_id
              WHERE (p.bam = $1 OR (p.bam_cu = $1 AND p.xoay_luc > now() - interval '10 minutes'))
                AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now() AND t.thu_hoi_luc IS NULL
                AND (t.loai <> 'web' OR p.tao_luc > now() - interval '30 days')",
        )
        .bind(bam_hex(chuoi.as_bytes()))
        .fetch_optional(&mut *kn)
        .await?
    };
    let Some(nguoi) = nguoi else { return Ok(None) };
    if nguoi.try_get::<bool, _>("khoa")? {
        return Ok(None);
    }
    let la_admin = nguoi.try_get::<String, _>("vai")? == "admin";
    let nguoi_id: i64 = nguoi.try_get("id")?;
    // dong_bo.doc_su_kien: admin mọi sự kiện; nhân viên sự kiện chung + địa bàn có quyền (đọc quyền mỗi lần)
    let ds = sqlx::query(
        "SELECT id, loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu FROM su_kien
          WHERE id > $1 AND ($2 OR dia_ban_id IS NULL OR dia_ban_id IN (SELECT dia_ban_id FROM quyen_dia_ban WHERE nguoi_dung_id = $3))
          ORDER BY id LIMIT 200",
    )
    .bind(con_tro)
    .bind(la_admin)
    .bind(nguoi_id)
    .fetch_all(&mut *kn)
    .await?;
    drop(kn);
    ds.iter()
        .map(|r| {
            let id: i64 = r.try_get("id")?;
            Ok((id, khuc(id, r)?))
        })
        .collect::<Result<Vec<_>, sqlx::Error>>()
        .map(Some)
}

/// routers/su_kien._dong
fn khuc(id: i64, r: &sqlx::postgres::PgRow) -> Result<String, sqlx::Error> {
    let loai: String = r.try_get("loai")?;
    let doi_tuong: String = r.try_get("doi_tuong")?;
    let doi_tuong_id: Option<String> = r.try_get("doi_tuong_id")?;
    let dia_ban_id: Option<i64> = r.try_get("dia_ban_id")?;
    let du_lieu: Option<Json<Box<RawValue>>> = r.try_get("du_lieu")?;
    Ok(format!(
        "id: {id}\nevent: {loai}\ndata: {{\"doi_tuong\": {}, \"doi_tuong_id\": {}, \"dia_ban_id\": {}, \"du_lieu\": {}}}\n\n",
        chu_json(&doi_tuong),
        doi_tuong_id.as_deref().map_or_else(|| "null".into(), chu_json),
        dia_ban_id.map_or_else(|| "null".into(), |x| x.to_string()),
        du_lieu.map_or_else(|| "null".into(), |j| dumps(&j.0)),
    ))
}

fn chu_json(s: &str) -> String {
    serde_json::to_string(s).unwrap_or_else(|_| "\"\"".into())
}

/// json.dumps của giá trị JSONB đã đọc vào Python; cây quá sâu (bản Rust không đọc) thì để nguyên chữ của PostgreSQL — cùng dấu phân cách.
fn dumps(v: &RawValue) -> String {
    J::doc(v.get()).and_then(|j| j.dumps()).unwrap_or_else(|_| v.get().to_string())
}

/// Tuyến trong bảng chỉ để có công tắc và được bộ so gọi; lib.rs chặn trước khi tới đây.
pub async fn khong_dung(_: &crate::tuyen::YeuCau<'_>) -> Kq<Vec<u8>> {
    Err(Loi::Nhuong("luồng sự kiện đi đường riêng"))
}

#[cfg(test)]
mod test {
    use super::*;

    fn dau(q: &str, h: &[(&str, &[u8])]) -> Parts {
        let mut b = Request::builder().uri(format!("/api/v1/su-kien{q}"));
        for (k, v) in h {
            b = b.header(*k, *v);
        }
        b.body(()).unwrap().into_parts().0
    }

    #[test]
    fn tham_so_nhu_fastapi() {
        assert_eq!(tham_so(&dau("", &[])).unwrap(), (None, false));
        assert_eq!(tham_so(&dau("?tu=12&mot_lan=1", &[])).unwrap(), (Some(12), true));
        assert_eq!(tham_so(&dau("?mot_lan=false", &[])).unwrap(), (None, false));
        for q in [
            "?tu=",
            "?tu=-1",
            "?tu=a",
            "?tu=1&tu=2",
            "?mot_lan=yes",
            "?tu=%2B1",
            "?tu=9999999999999999999",
        ] {
            assert!(tham_so(&dau(q, &[])).is_err(), "{q}");
        }
    }

    #[test]
    fn mot_lan_chi_dang_dong_ngay_moi_so_duoc() {
        // #1073: chế độ so chỉ so nội dung khi luồng đóng ngay; luồng mở / dạng lạ vẫn Python, không đếm.
        assert!(mot_lan(&dau("?mot_lan=1", &[]).uri));
        assert!(mot_lan(&dau("?tu=0&mot_lan=true", &[]).uri));
        for q in [
            "",
            "?mot_lan=0",
            "?mot_lan=false",
            "?mot_lan=yes",
            "?tu=x&mot_lan=1",
            "?mot_lan=1&mot_lan=1",
        ] {
            assert!(!mot_lan(&dau(q, &[]).uri), "{q}");
        }
    }

    #[test]
    fn last_event_id_nhu_isdigit() {
        let id = |v: &[u8]| last_event_id(&dau("", &[("last-event-id", v)]));
        assert_eq!(id(b"15").unwrap(), Some(15));
        assert_eq!(id(b"").unwrap(), None);
        assert_eq!(id(b" 15").unwrap(), None);
        assert_eq!(id(b"-1").unwrap(), None);
        assert!(id(b"\xb2").is_err() && id(b"1234567890123456789").is_err());
        assert_eq!(last_event_id(&dau("", &[])).unwrap(), None);
    }

    #[test]
    fn du_lieu_viet_nhu_json_dumps() {
        let r = RawValue::from_string(r#"{"a": 1.10, "b": [1e2, -0, "x\u0001é"], "c": null}"#.into()).unwrap();
        assert_eq!(dumps(&r), r#"{"a": 1.1, "b": [100.0, 0, "x\u0001é"], "c": null}"#);
        assert_eq!(chu_json("a\"\n\u{7f}"), "\"a\\\"\\n\u{7f}\"");
    }

    #[tokio::test]
    async fn dang_ky_va_bo_dang_ky() {
        let ch = Arc::new(Chuong::default());
        let n = Arc::new(Nghe {
            bam: "x".into(),
            co: AtomicBool::new(false),
            bao: Notify::new(),
        });
        ch.khoa().nghe.push(Arc::clone(&n));
        {
            let _ra = Ra(&ch, Some(Arc::clone(&n)));
            assert_eq!(ch.so_luong(), 1);
        }
        assert_eq!(ch.so_luong(), 0);
        n.danh_thuc();
        assert!(n.co.load(Ordering::SeqCst));
        tokio::time::timeout(Duration::from_millis(100), n.bao.notified()).await.unwrap();
    }
}
