//! routers/dang_nhap.py — đăng xuất, tạo mã ghép (phần không dựng mã QR). Đăng nhập Google và đăng nhập bằng mã ghép: dang_nhap_vao.rs.

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;

use super::than::{CHU_TU_DO, Chu, Than, mau};
use super::{Ghi, NhatKy, Rong, TraLoi, ngau_nhien, tra, tra_tep};
use crate::ban_web::bam_hex;
use crate::csdl::gio;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio;
use crate::xac_thuc::{TEN_COOKIE, chuoi_phien};

/// dang_nhap.PAIRING_CODE_TTL (giây) — câu thêm ma_ghep ghi cùng hạn: interval '10 minutes'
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

/// xac_thuc.GIAY_COOKIE_WEB = TRAN_PHIEN_WEB (30 ngày): Max-Age của cookie phiên web (hạn thật do CSDL quyết).
const GIAY_COOKIE_WEB: i64 = 30 * 86_400;
/// bao_mat._THUOC_TINH_COOKIE
const THUOC_TINH_COOKIE: &str = "Path=/; Secure; HttpOnly; SameSite=Strict";

/// bao_mat.cookie_phien: giá trị Set-Cookie giữ chuỗi phiên. `giay = None`: cookie của phiên trình duyệt
/// (đóng trình duyệt là mất — phiên điện thoại ghép mã).
fn cookie_phien(chuoi: &str, giay: Option<i64>) -> String {
    match giay {
        Some(g) => format!("{TEN_COOKIE}={chuoi}; {THUOC_TINH_COOKIE}; Max-Age={g}"),
        None => format!("{TEN_COOKIE}={chuoi}; {THUOC_TINH_COOKIE}"),
    }
}

/// POST /api/v1/phien-web/cookie — xac_thuc.doi_sang_cookie: phiên web cũ (chuỗi trong header, trước 01/12/2026) → đổi
/// chuỗi mới, trả bằng cookie; chuỗi cũ còn GIU_CHUOI_CU như lần đổi định kỳ. Chỉ phiên web. Gửi bằng chuỗi vừa bị đổi
/// (còn trong GIU_CHUOI_CU — thẻ khác cùng máy vừa đổi xong, cookie mới đã về trình duyệt): 409 da_chuyen_cookie.
/// Trả qua `than tep` (`tra_tep`): thân JSON + Set-Cookie + `Cache-Control: no-store`; giao dịch commit trước khi trả lời
/// (cửa commit sau khi tuyến trả — máy khách nhận cookie là chuỗi mới đã có trong CSDL).
pub async fn doi_sang_cookie(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let r = sqlx::query(
        "SELECT t.loai, p.chi_dien_thoai, p.chi_cai_may_tho, n.khoa, n.phien_ban FROM phien_dang_nhap p \
         JOIN thiet_bi t ON t.id = p.thiet_bi_id JOIN nguoi_dung n ON n.id = t.nguoi_dung_id WHERE p.id = $1",
    )
    .bind(g.phien_id)
    .fetch_one(&mut *g.kn)
    .await?;
    let loai: String = r.try_get("loai")?;
    let chi_cai_may_tho: bool = r.try_get("chi_cai_may_tho")?;
    if loai != "web" || chi_cai_may_tho {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Chỉ bản web giữ phiên bằng cookie.",
            None,
        ));
    }
    let chi_dien_thoai: bool = r.try_get("chi_dien_thoai")?;
    let khoa: bool = r.try_get("khoa")?;
    let phien_ban: i32 = r.try_get("phien_ban")?;
    let chuoi_cu = chuoi_phien(g.dau);
    let moi = URL_SAFE_NO_PAD.encode(ngau_nhien::<32>()?); // secrets.token_urlsafe(32)
    let kq = sqlx::query("UPDATE phien_dang_nhap SET bam_cu = bam, bam = $2, xoay_luc = now() WHERE id = $1 AND bam = $3")
        .bind(g.phien_id)
        .bind(bam_hex(moi.as_bytes()))
        .bind(bam_hex(chuoi_cu.as_bytes()))
        .execute(&mut *g.kn)
        .await?;
    if kq.rows_affected() == 0 {
        return Err(api(
            StatusCode::CONFLICT,
            "da_chuyen_cookie",
            "Phiên đã chuyển sang cookie ở thẻ khác.",
            None,
        ));
    }
    #[derive(Serialize)]
    struct Ra {
        ok: bool,
        nguoi: Nguoi,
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
    let than = serde_json::to_vec(&Ra {
        ok: true,
        nguoi: Nguoi {
            id: g.ai.nguoi_id,
            email: g.ai.email.clone(),
            ho_ten: g.ai.ho_ten.clone(),
            vai: g.ai.vai.clone(),
            khoa,
            phien_ban,
        },
    })
    .map_err(|_| Loi::Nhuong("JSON lạ"))?;
    Ok(tra_tep(
        vec![
            ("content-type", "application/json".to_string()),
            ("cache-control", "no-store".to_string()),
            (
                "set-cookie",
                cookie_phien(&moi, if chi_dien_thoai { None } else { Some(GIAY_COOKIE_WEB) }),
            ),
        ],
        than,
    ))
}
