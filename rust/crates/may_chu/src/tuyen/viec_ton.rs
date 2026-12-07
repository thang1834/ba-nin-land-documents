//! routers/viec.py + trung_tam/viec_ton.py: việc tồn của một địa bàn + trạng thái máy thợ, cho thanh bên của giao diện.
//! Một lượt đọc nhẹ — chỉ đếm bằng SQL trên chỉ mục sẵn có, không ghi gì.

use std::collections::{HashMap, HashSet};

use serde::Serialize;
use sqlx::Row;

use super::YeuCau;
use super::chung::su_kien_hom_nay;
use super::ra_soat_dong::{BANG_MAC_DINH, STATUS_CHUA};
use crate::csdl::gio_hay_trong;
use crate::loi_api::Kq;
use crate::sql_gio;
use crate::viec_chung::LOAI_ANH;
use crate::xac_thuc::dia_ban_duoc_xem;

/// viec_ton.NGAY_TON_TIEP_NHAN — hồ sơ Tiếp nhận nhận từ chừng này ngày trước mà chưa chuyển vào OCR: tính là tồn.
const NGAY_TON_TIEP_NHAN: i64 = 3;
/// viec_ton.SO_VIEC_CUA_TOI — `cua_toi` chỉ giữ chừng này việc mới nhất (`so_cua_toi` đếm đủ).
const SO_VIEC_CUA_TOI: usize = 5;
/// viec.DANG_MO — việc đang chờ / đang làm.
const DANG_MO: [&str; 2] = ["cho", "dang_lam"];
/// tiep_nhan.CHUA_CHUYEN — hồ sơ Tiếp nhận chưa chuyển: đang chụp, chờ chuyển, trùng mã, lỗi chuyển.
const CHUA_CHUYEN: [&str; 4] = ["dang_chup", "cho_chuyen", "trung", "loi_chuyen"];

#[derive(Serialize)]
struct Ra {
    may_tho: MayTho,
    viec: Viec,
    ton: Ton,
}

#[derive(Serialize)]
struct MayTho {
    song: bool,
    nghe_luc: Option<String>,
}

#[derive(Serialize)]
struct Viec {
    cho: i64,
    dang_lam: i64,
    so_cua_toi: usize,
    cua_toi: Vec<ViecNho>,
    anh_cho: i64,
}

#[derive(Serialize)]
struct ViecNho {
    id: i64,
    loai: String,
    trang_thai: String,
    tien_do: i32,
}

#[derive(Serialize)]
struct Ton {
    tiep_nhan: i64,
    tiep_nhan_tong: i64,
    so_ngay: i64,
    chua_kiem: i64,
    bao_cao: i64,
}

/// GET /api/v1/dia-ban/{id}/viec-ton — quyền xem; chỉ đếm, không tên máy thợ.
pub async fn tinh(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let may_tho = may_tho(&mut kn).await?;
    let viec = viec(&mut kn, id, ai.nguoi_id).await?;
    let ton = ton(&mut kn, id).await?;
    kn.tra(&Ra { may_tho, viec, ton }).await
}

/// viec_ton._may_tho: có máy thợ nào còn hỏi việc trong may_tho.PHUT_HOAT_DONG (10) phút không + lần nghe thấy gần nhất.
async fn may_tho(kn: &mut sqlx::PgConnection) -> Kq<MayTho> {
    let r = sqlx::query(concat!(
        "SELECT ",
        sql_gio!("max(dung_cuoi_luc)"),
        " AS nghe_luc, max(dung_cuoi_luc) >= now() - interval '10 minutes' AS song \
         FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL"
    ))
    .fetch_one(&mut *kn)
    .await?;
    Ok(MayTho {
        song: r.try_get::<Option<bool>, _>("song")?.unwrap_or(false),
        nghe_luc: gio_hay_trong(&r, "nghe_luc")?,
    })
}

/// viec_ton._viec: việc đang mở của địa bàn, bỏ việc nền máy chủ tự xếp; `anh_cho` = việc ảnh / PDF / OCR cho máy thợ đang chờ.
async fn viec(kn: &mut sqlx::PgConnection, dia_ban_id: i64, nguoi_id: i64) -> Kq<Viec> {
    // viec_ton.VIEC_NEN = so_nen.LOAI_VIEC + tiep_nhan.LOAI_VIEC_BIA / LOAI_VIEC_GT + LOAI_VIEC_SHEET +
    // tiep_nhan.LOAI_VIEC_XOA_ANH + viec.LOAI_ANH (doc_bia có ở cả hai chỗ).
    let mut nen: Vec<&str> = vec!["cap_nhat_so", "doc_bia", "do_gt", "sheet_bcn", "xoa_anh"];
    nen.extend(LOAI_ANH.iter().copied());
    let hang = sqlx::query(
        "SELECT id, loai, trang_thai, tien_do, nguoi_tao_id FROM viec WHERE dia_ban_id = $1 \
         AND trang_thai = ANY($2) AND NOT (loai = ANY($3)) ORDER BY id DESC",
    )
    .bind(dia_ban_id)
    .bind(&DANG_MO[..])
    .bind(&nen)
    .fetch_all(&mut *kn)
    .await?;
    let mut cho = 0i64;
    let mut dang_lam = 0i64;
    let mut cua_toi = Vec::new();
    for r in &hang {
        let trang_thai: String = r.try_get("trang_thai")?;
        if trang_thai == "cho" {
            cho += 1;
        } else if trang_thai == "dang_lam" {
            dang_lam += 1;
        }
        if r.try_get::<Option<i64>, _>("nguoi_tao_id")? == Some(nguoi_id) {
            cua_toi.push(ViecNho {
                id: r.try_get("id")?,
                loai: r.try_get("loai")?,
                trang_thai,
                tien_do: r.try_get("tien_do")?,
            });
        }
    }
    let so_cua_toi = cua_toi.len();
    cua_toi.truncate(SO_VIEC_CUA_TOI);
    // viec.LOAI_ANH_MAY_THO = LOAI_ANH trừ doc_bia (việc nền máy chủ).
    let anh_may_tho: Vec<&str> = LOAI_ANH.iter().copied().filter(|l| *l != "doc_bia").collect();
    let anh_cho: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM viec WHERE dia_ban_id = $1 AND trang_thai = 'cho' AND loai = ANY($2)",
    )
    .bind(dia_ban_id)
    .bind(&anh_may_tho)
    .fetch_one(&mut *kn)
    .await?;
    Ok(Viec {
        cho,
        dang_lam,
        so_cua_toi,
        cua_toi,
        anh_cho,
    })
}

async fn ton(kn: &mut sqlx::PgConnection, dia_ban_id: i64) -> Kq<Ton> {
    let (_, hom_nay) = su_kien_hom_nay(kn).await?;
    // Cột 1 = tổng chưa chuyển, cột 2 = tồn (nhận từ 3 ngày trước) — giữ đúng thứ tự này như Python (`tong, ton = ...`).
    let (tong, ton): (i64, i64) = sqlx::query_as::<_, (i64, i64)>(
        "SELECT count(*), count(*) FILTER (WHERE ngay <= $2::date - 3) FROM tn_ho_so \
         WHERE dia_ban_id = $1 AND trang_thai = ANY($3)",
    )
    .bind(dia_ban_id)
    .bind(&hom_nay)
    .bind(&CHUA_CHUYEN[..])
    .fetch_one(&mut *kn)
    .await?;
    let chua_kiem: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM ra_soat_dong WHERE phien_ocr_id IN (SELECT id FROM phien_ocr WHERE dia_ban_id = $1) \
         AND bang = $2 AND trang_thai = $3",
    )
    .bind(dia_ban_id)
    .bind(BANG_MAC_DINH)
    .bind(STATUS_CHUA)
    .fetch_one(&mut *kn)
    .await?;
    let bao_cao = bao_cao_cho(kn, dia_ban_id).await?;
    Ok(Ton {
        tiep_nhan: ton,
        tiep_nhan_tong: tong,
        so_ngay: NGAY_TON_TIEP_NHAN,
        chua_kiem,
        bao_cao,
    })
}

/// viec_ton._bao_cao_cho: báo cáo Bước 5 CHỜ BÀN GIAO = chưa đánh dấu đã bàn giao VÀ còn ít nhất một hồ sơ chưa có trong sổ bàn giao.
async fn bao_cao_cho(kn: &mut sqlx::PgConnection, dia_ban_id: i64) -> Kq<i64> {
    let hang = sqlx::query(
        "SELECT bc.id, k.ma FROM bao_cao bc CROSS JOIN LATERAL jsonb_object_keys(CASE WHEN jsonb_typeof(bc.kiem -> 'ho_so') = 'object' \
         THEN bc.kiem -> 'ho_so' ELSE '{}'::jsonb END) AS k(ma) WHERE bc.dia_ban_id = $1 AND NOT EXISTS \
         (SELECT 1 FROM ban_giao bg WHERE bg.dia_ban_id = bc.dia_ban_id AND bg.bao_cao = bc.duong_dan)",
    )
    .bind(dia_ban_id)
    .fetch_all(&mut *kn)
    .await?;
    let mut ma_cua: HashMap<i64, Vec<String>> = HashMap::new();
    for r in &hang {
        ma_cua
            .entry(r.try_get("id")?)
            .or_default()
            .push(r.try_get("ma")?);
    }
    if ma_cua.is_empty() {
        return Ok(0);
    }
    let da_giao: HashSet<String> =
        sqlx::query_scalar::<_, String>("SELECT khoa_ma FROM ban_giao WHERE dia_ban_id = $1")
            .bind(dia_ban_id)
            .fetch_all(&mut *kn)
            .await?
            .into_iter()
            .collect();
    Ok(ma_cua
        .values()
        .filter(|cac_ma| {
            cac_ma
                .iter()
                .any(|m| !da_giao.contains(&loi::ma::khoa_ma_ho_so(m)))
        })
        .count() as i64)
}
