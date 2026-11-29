//! routers/dang_nhap.py — đăng xuất, tạo mã ghép (phần không dựng mã QR). Đăng nhập Google và đăng nhập bằng mã ghép: dang_nhap_vao.rs.

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;

use super::than::{CHU_TU_DO, Chu, Than, mau};
use super::{Ghi, NhatKy, Rong, TraLoi, ngau_nhien, tra};
use crate::ban_web::bam_hex;
use crate::csdl::gio;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio;

/// dang_nhap.HAN_MA_GHEP (giây) — câu thêm ma_ghep ghi cùng hạn: interval '10 minutes'
const HAN_MA_GHEP: i64 = 600;

mau!(MAU_GOC, r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$");

/// POST /api/v1/dang-xuat: kết thúc phiên đang dùng.
pub async fn dang_xuat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    sqlx::query("UPDATE phien_dang_nhap SET ket_thuc_luc = now() WHERE id = $1")
        .bind(g.phien_id)
        .execute(&mut *g.kn)
        .await?;
    let tb = g.ai.thiet_bi_id;
    g.nhat_ky(NhatKy {
        hanh_dong: "dang_xuat",
        doi_tuong: "thiet_bi",
        doi_tuong_id: Some(tb.to_string()),
        truoc: None::<Rong>,
        sau: None::<Rong>,
        dia_ban_id: None,
    })
    .await?;
    tra(StatusCode::OK, &serde_json::json!({"ok": true}))
}

/// POST /api/v1/ma-ghep {dia_ban_id?, goc?, trang?, muc_dich?} → 201 {ma, het_han_luc, giay}. Có `goc` (liên kết + mã QR PNG của segno)
/// hay `muc_dich` 'cai_may_tho' (mã cài máy thợ — kiểm quản trị viên, ghi mục đích vào nhật ký) → Python. Mã của cửa: `muc_dich` mặc định
/// của cột (dien_thoai).
pub async fn tao_ma_ghep(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        ma: String,
        het_han_luc: String,
        giay: i64,
    }
    let mut t = g.than()?;
    let dia_ban_id = t.so("dia_ban_id", i64::MIN, i64::MAX);
    let dia_ban_id = Than::hay_rong(dia_ban_id).flatten();
    let goc = t.chu(
        "goc",
        &Chu {
            nhieu: 200,
            mau: Some(&MAU_GOC),
            ..CHU_TU_DO
        },
    );
    let goc = Than::hay_rong(goc).flatten();
    let trang = t.chon("trang", &["chup", "ho_so"]);
    let _ = Than::hay_rong(trang);
    let muc_dich = t.chon("muc_dich", &["dien_thoai", "cai_may_tho"]);
    let muc_dich = t.mac_dinh("muc_dich", muc_dich, "dien_thoai");
    t.xong()?;
    if goc.is_some_and(|g| !g.is_empty()) {
        return Err(Loi::Nhuong("có goc: mã QR dựng ở Python"));
    }
    if muc_dich == "cai_may_tho" {
        return Err(Loi::Nhuong("mã cài máy thợ: Python"));
    }
    if let Some(id) = dia_ban_id {
        let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
            .bind(id)
            .fetch_one(&mut *g.kn)
            .await?;
        if !co {
            return Err(khong_co("Không có địa bàn này."));
        }
        g.kiem_quyen(id, false).await?;
    }
    let chuoi = URL_SAFE_NO_PAD.encode(ngau_nhien::<24>()?); // secrets.token_urlsafe(24)
    let r = sqlx::query(concat!(
        "INSERT INTO ma_ghep (bam, nguoi_dung_id, tao_boi_thiet_bi_id, dia_ban_id, het_han_luc)
         VALUES ($1, $2, $3, $4, now() + interval '10 minutes') RETURNING id, ",
        sql_gio!("het_han_luc"),
        " AS het_han_luc"
    ))
    .bind(bam_hex(chuoi.as_bytes()))
    .bind(g.ai.nguoi_id)
    .bind(g.ai.thiet_bi_id)
    .bind(dia_ban_id)
    .fetch_one(&mut *g.kn)
    .await?;
    let id: i64 = r.try_get("id")?;
    g.nhat_ky(NhatKy {
        hanh_dong: "tao_ma_ghep",
        doi_tuong: "ma_ghep",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: None::<Rong>,
        dia_ban_id,
    })
    .await?;
    tra(
        StatusCode::CREATED,
        &Ra {
            ma: chuoi,
            het_han_luc: gio(&r, "het_han_luc")?,
            giay: HAN_MA_GHEP,
        },
    )
}
