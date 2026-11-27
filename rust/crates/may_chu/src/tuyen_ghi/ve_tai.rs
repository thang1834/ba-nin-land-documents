//! POST /api/v1/bao-cao/{id}/ho-so/ve-tai (routers/bao_cao.cap_ve_tai_ho_so): cấp VÉ TẢI 12 giờ cho gói hồ sơ xuất kèm báo cáo — vé
//! `secrets.token_urlsafe(32)`, bảng ve_tai chỉ giữ sha256 của vé, du_lieu mang danh sách mục của gói (`GoiZip.ra_json`) để mọi lần dùng
//! vé ra đúng từng byte; vé quá hạn của mọi người dọn luôn (`ve_tai.cap`). Gói dựng như tuyến tải (tep/ho_so.rs).

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use hyper::StatusCode;
use serde::Serialize;
use sha2::{Digest, Sha256};
use sqlx::types::Json;

use super::{Ghi, TraLoi, ngau_nhien, tra};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tep::ho_so::{HAN_VE_GIAY, LOAI_VE, doc_bao_cao, goi_ho_so};

/// ve_tai.cap → vé mới.
async fn cap(g: &mut Ghi<'_>, du_lieu: &serde_json::Value) -> Kq<String> {
    sqlx::query("DELETE FROM ve_tai WHERE bam IN (SELECT bam FROM ve_tai WHERE het_han_luc < clock_timestamp() FOR UPDATE SKIP LOCKED)")
        .execute(&mut *g.kn)
        .await?;
    let ve = URL_SAFE_NO_PAD.encode(ngau_nhien::<32>()?);
    let bam: String = Sha256::digest(ve.as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    sqlx::query("INSERT INTO ve_tai (bam, loai, du_lieu, het_han_luc) VALUES ($1, $2, $3, clock_timestamp() + make_interval(secs => $4))")
        .bind(&bam)
        .bind(LOAI_VE)
        .bind(Json(du_lieu))
        .bind(HAN_VE_GIAY as f64)
        .execute(&mut *g.kn)
        .await?;
    Ok(ve)
}

/// POST /api/v1/bao-cao/{id}/ho-so/ve-tai — quyền xem.
pub async fn cap_ve_ho_so(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        duong: String,
        ten: &'a str,
        co: u64,
        het_han_giay: i64,
    }
    let id = g.id()?;
    let Some(bc) = doc_bao_cao(&mut *g.kn, id).await? else {
        return Err(khong_co("Không có báo cáo này."));
    };
    g.kiem_quyen(bc.dia_ban_id, false).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp (Python trả 503)")),
    };
    let (ten, goi) = goi_ho_so(&mut *g.kn, &kho, g.app.cau_hinh.co_drive, &bc).await?;
    let du_lieu = serde_json::json!({ "nguoi_id": g.ai.nguoi_id, "bao_cao_id": id, "ten": ten, "goi": goi.ra_json() });
    let ve = cap(g, &du_lieu).await?;
    tra(
        StatusCode::OK,
        &Ra {
            duong: format!("/api/v1/tai-zip-ho-so/{ve}"),
            ten: &ten,
            co: goi.co,
            het_han_giay: HAN_VE_GIAY,
        },
    )
}
