//! PUT /api/v1/dia-ban/{id}/tep/{sha256} (routers/don_dkdd.tai_tep): app trang Nhập đơn tải một tệp của đơn (thân = nội dung, ≤ 60 MB)
//! lên kho tệp rồi ghi "đã tải lên ở địa bàn này" (bảng tep_tai_len). Như bản Python, ba bước: (1) giao dịch xác thực + địa bàn (404) +
//! quyền sửa (403) → kho chưa đặt 503 → sha256 sai dạng 422 → commit (`nha(phien)`: không giữ kết nối CSDL trong lúc nhận thân);
//! (2) nhận thân theo từng khúc vào kho (nhap_tep::nhan — băm lệch 422 `sai_sha256`, không để lại gì); (3) giao dịch mới: dòng `tep` +
//! `tep_tai_len` (tiep_nhan.tep_id, ON CONFLICT DO NOTHING).
//!
//! Nhường Python (trước khi đọc thân, thân chuyển nguyên): không có `Authorization` / `Content-Length`, thân quá 60 MB (bản Python trả 413
//! sau khi kiểm quyền), `Transfer-Encoding`, kho tệp là đường dẫn tương đối, lỗi CSDL / quá giờ ở bước (1).

use std::path::PathBuf;

use axum::body::Body;
use hyper::header;
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use serde::Serialize;

use super::nhap_tep::{Nhan, nhan};
use super::{Ghi, loi_500};
use crate::loi_api::{Kq, Loi, api};
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};

/// Tên trong file công tắc / BANG.
pub const TEN: &str = "PUT /api/v1/dia-ban/{id}/tep/{ten}";
/// routers/don_dkdd.MAX_FILE_BYTES
const CO_TEP_TOI_DA: u64 = 60 * 1024 * 1024;

/// Hàm của dòng BANG: không bao giờ chạy — `mod.rs::xu_ly` chuyển tuyến này sang [`xu_ly`] trước khi đọc thân.
pub async fn khong_dung(_: &mut Ghi<'_>) -> Kq<super::TraLoi> {
    Err(Loi::Nhuong("tuyến nhận tệp chạy ở don_tep::xu_ly"))
}

/// Bước (1): Ok((thư mục kho, id người)) — đi tiếp; Err(trả lời) — trả ngay; None — nhường Python.
async fn truoc(app: &UngDung, dau: &Parts, db: i64, sha: &str) -> Option<Result<(PathBuf, i64), Response<Body>>> {
    let kq = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = app.be.begin().await?;
        match kiem(app, dau, db, sha, &mut gd).await {
            Ok(x) => Ok(gd.commit().await.map(|()| x).map_err(|_| ())),
            Err(e) => {
                let _ = gd.rollback().await;
                Err(e)
            }
        }
    })
    .await;
    let ly_do = match kq {
        Ok(Ok(Ok(x))) => return Some(Ok(x)),
        Ok(Ok(Err(()))) => return Some(Err(loi_500(app, dau, TEN, "commit hỏng"))),
        Ok(Err(Loi::Api { status, than })) => {
            return Some(Err(tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes())));
        }
        Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
        Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", crate::loi_api::loai_csdl(&e)),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{TEN} nhường Python: {ly_do}");
    None
}

async fn kiem(app: &UngDung, dau: &Parts, db: i64, sha: &str, kn: &mut sqlx::PgConnection) -> Kq<(PathBuf, i64)> {
    let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, &mut *kn, false).await?;
    let nguoi = ai.nguoi_id;
    let mut g = Ghi {
        app,
        dau,
        than: &[],
        so: vec![db],
        ma: Some(sha),
        kn,
        ai,
        phien_id,
        tho,
    };
    g.dia_ban(db, true).await?;
    let goc = super::don::kho(&g)?;
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "sha256 sai dạng.",
            Some(("truong", "sha256".into())),
        ));
    }
    Ok((goc, nguoi))
}

/// Bước (3): _record_upload trong giao dịch mới.
async fn ghi_tai_len(app: &UngDung, db: i64, nguoi: i64, sha: &str, co: u64) -> Kq<()> {
    let co = i64::try_from(co).map_err(|_| Loi::Nhuong("cỡ tệp"))?;
    let mut gd = app.be.begin().await?;
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(sha)
        .bind(co)
        .execute(&mut *gd)
        .await?;
    let tid: i64 = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_one(&mut *gd)
        .await?;
    sqlx::query(
        "INSERT INTO tep_tai_len (dia_ban_id, tep_id, nguoi_dung_id) VALUES ($1, $2, $3) ON CONFLICT (dia_ban_id, tep_id) DO NOTHING",
    )
    .bind(db)
    .bind(tid)
    .bind(nguoi)
    .execute(&mut *gd)
    .await?;
    gd.commit().await?;
    Ok(())
}

/// Yêu cầu đã khớp tuyến và tuyến đang bật (`mod.rs::xu_ly`).
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, db: Option<i64>, sha: &str) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|v| v.parse::<u64>().ok());
    let ly_do = if db.is_none() {
        Some("thiếu id địa bàn")
    } else if !crate::xac_thuc::co_phien(&dau.headers) {
        Some("không có Authorization / cookie phiên")
    } else if dau.headers.contains_key(header::TRANSFER_ENCODING) {
        Some("Transfer-Encoding")
    } else if dai.is_none_or(|d| d > CO_TEP_TOI_DA) {
        Some("không có Content-Length hay quá 60 MB")
    } else {
        None
    };
    let (Some(db), None) = (db, ly_do) else {
        ghi!("{TEN} nhường Python: {}", ly_do.unwrap_or_default());
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    };
    let (goc, nguoi) = match truoc(app, &dau, db, sha).await {
        None => return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await,
        Some(Err(tl)) => return tl,
        Some(Ok(x)) => x,
    };
    match nhan(&goc, sha, than).await {
        Ok(Nhan::Xong { co, moi }) => {
            if let Err(e) = ghi_tai_len(app, db, nguoi, sha, co).await {
                let vi = match &e {
                    Loi::Csdl(e) => crate::loi_api::loai_csdl(e),
                    _ => "ghi tep_tai_len".to_string(),
                };
                return loi_500(app, &dau, TEN, &vi);
            }
            #[derive(Serialize)]
            struct Ra<'a> {
                sha256: &'a str,
                co: u64,
                moi: bool,
            }
            match serde_json::to_vec(&Ra { sha256: sha, co, moi }) {
                Ok(b) => tra_loi::cua_tuyen(app, &dau, StatusCode::OK, b),
                Err(_) => loi_500(app, &dau, TEN, "không viết được JSON"),
            }
        }
        Ok(Nhan::SaiBam) => {
            let than = serde_json::json!({"loi": "Nội dung tệp không khớp sha256 — tải lại tệp này.", "ma": "sai_sha256"});
            tra_loi::cua_tuyen(app, &dau, StatusCode::UNPROCESSABLE_ENTITY, than.to_string().into_bytes())
        }
        Ok(Nhan::Ngat) => tra_loi::loi(app, &dau.headers, StatusCode::BAD_REQUEST, "du_lieu_sai", "Yêu cầu không hợp lệ."),
        Err(vi) => loi_500(app, &dau, TEN, vi),
    }
}
