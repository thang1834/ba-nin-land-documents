//! routers/bao_cao.py: tải file báo cáo xlsx (`GET /bao-cao/{id}/tai`) và file Word Thông báo kết quả xuất kèm (`…/thong-bao`). Mỗi lượt
//! tải ghi một dòng nhật ký `tai_ve` — GET có ghi: như tuyến ghi, một giao dịch (xác thực + ngữ cảnh `banin.*` + nhật ký), commit xong
//! mới phát tệp (bản Python cũng commit khi hàm tuyến trả về, trước khi phát); công tắc mặc định về Python như mọi tuyến ghi.
//!
//! Nhường Python: Range (FileResponse làm 206 / 416), chưa đặt kho tệp (503), tệp không có trên đĩa (Python tải về từ Drive hay 404
//! `chua_co_tep`), `kiem.thong_bao` dạng lạ, lỗi CSDL trước commit. Commit hỏng → 500 như bản Python (có thể đã ghi).

use sqlx::types::Json;
use sqlx::{PgConnection, Postgres, Row, Transaction};

use axum::http::{HeaderValue, header};

use super::kho::{goc, mo};
use super::{TraTep, YeuCau, file_response};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen_ghi;
use crate::xac_thuc::{self, Ai, kiem_quyen};

/// routers/bao_cao.XLSX / DOCX
const XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const DOCX: &str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

/// Giao dịch của yêu cầu: xác thực (hai lệnh ghi lần dùng cuối / hạn phiên) + ngữ cảnh lịch sử, như tuyến ghi.
pub(super) async fn giao_dich(yc: &YeuCau<'_>) -> Kq<(Transaction<'static, Postgres>, Ai)> {
    let mut gd = yc.app.be.begin().await?;
    let (ai, _, tho) = xac_thuc::vao_ghi(yc.app, yc.dau, &mut gd, yc.cho_tho).await?;
    tuyen_ghi::dat_ngu_canh(&mut gd, &ai, if tho { "ocr" } else { "tay" }).await?;
    Ok((gd, ai))
}

/// Giao dịch đi kèm trả lời: tep::chay commit NGOÀI hạn HAN_TUYEN rồi mới phát (như tuyến ghi — quá giờ giữa lúc commit mà nhường thì
/// Python ghi nhật ký lần hai); commit hỏng → 500 như bản Python.
pub(super) fn commit(gd: Transaction<'static, Postgres>, mut tl: TraTep) -> Kq<TraTep> {
    tl.gd = Some(gd);
    Ok(tl)
}

/// routers/bao_cao._require_report(…, 'xem') → (địa bàn, tên, sha256 file xlsx, kiem).
async fn bao_cao_xem(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<(i64, String, Option<String>, String)> {
    let r = sqlx::query(
        "SELECT b.dia_ban_id, b.ten, t.sha256, b.kiem::text AS kiem FROM bao_cao b LEFT JOIN tep t ON t.id = b.tep_id WHERE b.id = $1",
    )
    .bind(id)
    .fetch_optional(&mut *kn)
    .await?;
    let Some(r) = r else {
        return Err(khong_co("Không có báo cáo này."));
    };
    let dia_ban_id: i64 = r.try_get("dia_ban_id")?;
    kiem_quyen(kn, ai, dia_ban_id, false).await?;
    Ok((dia_ban_id, r.try_get("ten")?, r.try_get("sha256")?, r.try_get("kiem")?))
}

/// nhat_ky.ghi(phien, ai, 'tai_ve', 'bao_cao', bc.id, sau=…, dia_ban_id=…) — trước None là JSON null.
async fn ghi_nhat_ky(kn: &mut PgConnection, ai: &Ai, id: i64, dia_ban_id: i64, sau: &serde_json::Value) -> Kq<()> {
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES ($1, $2, $3, 'tai_ve', 'bao_cao', $4, 'null'::jsonb, $5)",
    )
    .bind(ai.nguoi_id)
    .bind(ai.thiet_bi_id)
    .bind(dia_ban_id)
    .bind(id.to_string())
    .bind(Json(sau))
    .execute(kn)
    .await?;
    Ok(())
}

/// GET /api/v1/bao-cao/{id}/tai — quyền xem.
pub async fn tai(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let id = yc.so(0)?;
    let (mut gd, ai) = giao_dich(yc).await?;
    let (dia_ban_id, ten, sha, _) = bao_cao_xem(&mut gd, &ai, id).await?;
    let f = mo(&goc(yc)?, &sha.ok_or(Loi::Nhuong("tệp của báo cáo không có trong bảng tep"))?)?;
    ghi_nhat_ky(&mut gd, &ai, id, dia_ban_id, &serde_json::json!({ "bao_cao": ten })).await?;
    // #1034: file báo cáo chứa dữ liệu hồ sơ — không đệm (bao_cao.tai_bao_cao)
    let tl = file_response(f, XLSX, Some(("attachment", &ten)))?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    commit(gd, tl)
}

/// GET /api/v1/bao-cao/{id}/thong-bao — quyền xem; báo cáo không xuất kèm thông báo → 404.
pub async fn thong_bao(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let id = yc.so(0)?;
    let (mut gd, ai) = giao_dich(yc).await?;
    let (dia_ban_id, ten_bc, _, kiem) = bao_cao_xem(&mut gd, &ai, id).await?;
    let kiem = J::doc(&kiem)?;
    // tb = (bc.kiem or {}).get('thong_bao') or {}
    let tb = kiem
        .dict_hay_trong()?
        .iter()
        .find(|(k, _)| k == "thong_bao")
        .map_or(&J::Trong, |(_, v)| v);
    let tb = if tb.dung() { tb } else { &J::Trong };
    if !tb.la_dict() && *tb != J::Trong {
        return Err(Loi::Nhuong("thong_bao của kiem không phải dict"));
    }
    let tep_id = tb.lay("tep_id");
    if !tep_id.dung() {
        return Err(khong_co("Báo cáo này không xuất kèm Thông báo kết quả đăng ký."));
    }
    let tep_id: i64 = match tep_id {
        J::So(s) => s.parse().map_err(|_| Loi::Nhuong("tep_id của thông báo dạng lạ"))?,
        _ => return Err(Loi::Nhuong("tep_id của thông báo dạng lạ")),
    };
    let sha: Option<String> = sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = $1")
        .bind(tep_id)
        .fetch_optional(&mut *gd)
        .await?;
    let f = mo(&goc(yc)?, &sha.ok_or(Loi::Nhuong("tệp của thông báo không có trong bảng tep"))?)?;
    let ten = match tb.lay("ten") {
        v if !v.dung() => "ThongBao_KetQua.docx".to_string(),
        J::Chu(s) => s.clone(),
        _ => return Err(Loi::Nhuong("tên thông báo dạng lạ")),
    };
    let sau = serde_json::json!({ "bao_cao": ten_bc, "tep": ten });
    ghi_nhat_ky(&mut gd, &ai, id, dia_ban_id, &sau).await?;
    let tl = file_response(f, DOCX, Some(("attachment", &ten)))?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    commit(gd, tl)
}
