//! POST /api/v1/don/{id}/chu-ky-cho (routers/don_dkdd.chu_ky_cho): điện thoại ký bù đơn làm trên máy tính — multipart `anh` (PNG / JPEG
//! chữ ký, giữ nguyên byte trong kho tệp) thành chữ ký chờ; app máy tính dựng lại đơn kèm chữ ký rồi gọi /ky-bu. Không Idempotency-Key,
//! như bản Python. Thứ tự kiểm như bản Python (từ 28/11/2026 kiểm quyền trước khi đọc thân — BM-11): kho tệp chưa đặt 503 → đơn (khóa
//! hàng): không có 404, không quyền sửa 403 → ảnh quá 25 MB 413 → không phải PNG / JPEG 415 → đã hủy / đã ký / đơn điện thoại 409.
//!
//! Nhường Python: thiếu / lặp trường `anh` hay `anh` không phải tệp (FastAPI báo 422), kho tệp là đường dẫn tương đối, form của đơn dạng
//! lạ (đọc đơn của don.rs).

use axum::body::Bytes;
use hyper::StatusCode;
use serde::Serialize;
use serde_json::json;
use sqlx::Row;

use super::don::kho;
use super::{Ghi, TraLoi, kho as kho_tep, nhieu_phan, tra};
use crate::ban_web::bam_hex;
use crate::loi_api::{Kq, Loi, api, khong_co};

const DOI_TUONG: &str = "don_dkdd";
/// routers/don_dkdd.MAX_IMAGE_BYTES
const ANH_TOI_DA: usize = 25 * 1024 * 1024;

#[derive(Serialize)]
struct Ra<'a> {
    ma: &'a str,
    thon: &'a str,
    ho_ten: &'a str,
    ngay_don: &'a str,
    loi_phien: &'a str,
    cho_ghep: bool,
}

/// tiep_nhan.tep_id: id dòng `tep` của nội dung (thêm nếu chưa có — INSERT … ON CONFLICT tiêu một số của bộ đếm id như bản Python).
async fn tep_id(g: &mut Ghi<'_>, sha: &str, co: i64) -> Kq<i64> {
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    Ok(sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_one(&mut *g.kn)
        .await?)
}

pub async fn chu_ky_cho(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    let anh = nhieu_phan::mot(&cac, "anh")?
        .filter(|p| p.la_tep)
        .ok_or(Loi::Nhuong("thiếu tệp anh: FastAPI báo 422"))?;
    let goc = kho(g)?;
    // _don(phien, ai, id_, 'sua') TRƯỚC khi xét ảnh (BM-11 — bản Python kiểm quyền rồi mới đọc thân); khóa hàng luôn ở đây
    let r = sqlx::query(
        "SELECT dia_ban_id, ma, thon, ho_ten, to_char(ngay_luu, 'DD/MM/YYYY') AS ngay_vn, trang_thai, nguon, phien_ban,
                tep_chu_ky_id IS NOT NULL AS da_ky
           FROM don_dkdd WHERE id = $1 FOR UPDATE",
    )
    .bind(id)
    .fetch_optional(&mut *g.kn)
    .await?
    .ok_or_else(|| khong_co("Không có đơn này (có thể đã bị xóa)."))?;
    let dia_ban_id: i64 = r.try_get("dia_ban_id")?;
    g.kiem_quyen(dia_ban_id, true).await?;
    if anh.du_lieu.len() > ANH_TOI_DA {
        return Err(api(StatusCode::PAYLOAD_TOO_LARGE, "qua_lon", "Ảnh chữ ký quá lớn.", None));
    }
    let du_lieu = Bytes::copy_from_slice(anh.du_lieu);
    if !(du_lieu.starts_with(b"\x89PNG\r\n\x1a\n") || du_lieu.starts_with(b"\xff\xd8\xff")) {
        return Err(api(
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
            "anh_sai",
            "Chữ ký phải là ảnh PNG hoặc JPEG.",
            Some(("truong", json!("anh"))),
        ));
    }
    let trang_thai: String = r.try_get("trang_thai")?;
    if trang_thai == "huy" {
        return Err(api(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy.", None));
    }
    if r.try_get::<bool, _>("da_ky")? {
        return Err(api(StatusCode::CONFLICT, "da_ky", "Đơn này đã có chữ ký.", None));
    }
    if r.try_get::<String, _>("nguon")? != "may_tinh" {
        return Err(api(
            StatusCode::CONFLICT,
            "don_dien_thoai",
            "Đơn làm trên điện thoại — ký trong đơn trên điện thoại đó rồi gửi lại lô đơn.",
            None,
        ));
    }
    let phien_ban: i32 = r.try_get("phien_ban")?;
    let sha = bam_hex(&du_lieu);
    let co = i64::try_from(du_lieu.len()).map_err(|_| Loi::Nhuong("cỡ ảnh"))?;
    kho_tep::nhan(&goc, &sha, du_lieu).await?;
    // _record_upload (tep_id + tep_tai_len) rồi tep_id lần nữa — như bản Python
    let tid = tep_id(g, &sha, co).await?;
    sqlx::query(
        "INSERT INTO tep_tai_len (dia_ban_id, tep_id, nguoi_dung_id) VALUES ($1, $2, $3) ON CONFLICT (dia_ban_id, tep_id) DO NOTHING",
    )
    .bind(dia_ban_id)
    .bind(tid)
    .bind(g.ai.nguoi_id)
    .execute(&mut *g.kn)
    .await?;
    let tid = tep_id(g, &sha, co).await?;
    // dong_bo.cap_nhat — hàng đã khóa nên phiên bản không lệch được
    let moi = sqlx::query(
        "UPDATE don_dkdd SET chu_ky_cho_tep_id = $3, chu_ky_cho_luc = now(),
                chu_ky_cho_boi = (SELECT left(ten, 200) FROM thiet_bi WHERE id = $4), phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2
         RETURNING to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_luu, trang_thai, phien_ban",
    )
    .bind(id)
    .bind(phien_ban)
    .bind(tid)
    .bind(g.ai.thiet_bi_id)
    .fetch_optional(&mut *g.kn)
    .await?
    .ok_or(Loi::Nhuong("đơn đã khóa mà phiên bản lệch"))?;
    let ma: String = r.try_get("ma")?;
    g.nhat_ky_v(
        "chu_ky_cho",
        DOI_TUONG,
        Some(id.to_string()),
        None,
        Some(json!({ "ma": ma }).to_string()),
        Some(dia_ban_id),
    )
    .await?;
    let du_lieu = json!({
        "ngay_luu": moi.try_get::<String, _>("ngay_luu")?,
        "trang_thai": moi.try_get::<String, _>("trang_thai")?,
        "phien_ban": moi.try_get::<i32, _>("phien_ban")?,
    })
    .to_string();
    g.phat_v("sua", DOI_TUONG, &id.to_string(), dia_ban_id, du_lieu).await?;
    let (thon, ho_ten, ngay_vn): (String, String, String) = (r.try_get("thon")?, r.try_get("ho_ten")?, r.try_get("ngay_vn")?);
    tra(
        StatusCode::OK,
        &Ra {
            ma: &ma,
            thon: &thon,
            ho_ten: &ho_ten,
            ngay_don: &ngay_vn,
            loi_phien: "",
            cho_ghep: true,
        },
    )
}
