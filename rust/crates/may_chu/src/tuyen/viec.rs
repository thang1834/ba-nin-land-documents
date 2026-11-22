//! routers/viec.py: danh sách việc của địa bàn (tuyến gọi nhiều nhất) và xem một việc.

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::YeuCau;
use crate::csdl::{gio, gio_hay_trong, json};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio;
use crate::xac_thuc::{dia_ban_duoc_xem, khong_duoc_xem};

/// mo_hinh.TRANG_THAI_VIEC
const TRANG_THAI: [&str; 5] = ["cho", "dang_lam", "xong", "loi", "huy"];

#[derive(Serialize)]
struct Viec {
    id: i64,
    dia_ban_id: i64,
    phien_ocr_id: Option<i64>,
    loai: String,
    khoa_trung: Option<String>,
    tham_so: Option<Box<RawValue>>,
    trang_thai: String,
    tien_do: i32,
    thong_bao: String,
    ket_qua: Option<Box<RawValue>>,
    loi: Option<String>,
    nguoi_tao_id: Option<i64>,
    thiet_bi_nhan_id: Option<i64>,
    lan_nhan: i32,
    han_thue: Option<String>,
    khong_truoc: Option<String>,
    qua_han: bool,
    tao_luc: String,
    bat_dau_luc: Option<String>,
    xong_luc: Option<String>,
}

macro_rules! chon {
    ($ket_qua:expr, $dieu_kien:literal) => {
        concat!(
            "SELECT id, dia_ban_id, phien_ocr_id, loai, khoa_trung, tham_so, trang_thai, tien_do, thong_bao, ",
            $ket_qua,
            " AS ket_qua, loi, nguoi_tao_id, thiet_bi_nhan_id, so_lan_nhan, ",
            sql_gio!("han_thue"),
            " AS han_thue, ",
            sql_gio!("khong_truoc"),
            " AS khong_truoc, trang_thai = 'dang_lam' AND han_thue IS NOT NULL AND han_thue < clock_timestamp() AS qua_han, ",
            sql_gio!("tao_luc"),
            " AS tao_luc, ",
            sql_gio!("bat_dau_luc"),
            " AS bat_dau_luc, ",
            sql_gio!("xong_luc"),
            " AS xong_luc FROM viec WHERE ",
            $dieu_kien
        )
    };
}

/// routers/viec.KHOA_NANG, đúng thứ tự (thứ tự trong `rut_gon`).
macro_rules! khoa_nang {
    () => {
        "ARRAY['ke_hoach', 'thu_tu', 'trung_da_co', 'nhat_ky_doc', 'nhat_ky_doi_ten', 'ket_qua']"
    };
}

/// ket_qua bỏ khóa nặng, ghi tên khóa đã bỏ ở `rut_gon` (routers/viec.ra_viec_gon) — bỏ ngay ở CSDL, không kéo về.
macro_rules! ket_qua_gon {
    () => {
        concat!(
            "CASE WHEN jsonb_typeof(ket_qua) = 'object' AND ket_qua ?| ",
            khoa_nang!(),
            " THEN (ket_qua - ",
            khoa_nang!(),
            ") || jsonb_build_object('rut_gon', (SELECT jsonb_agg(k ORDER BY thu_tu) FROM unnest(",
            khoa_nang!(),
            ") WITH ORDINALITY AS u(k, thu_tu) WHERE ket_qua ? k)) ELSE ket_qua END"
        )
    };
}

const DANH_SACH: &str = chon!(
    "ket_qua",
    "dia_ban_id = $1 AND ($3 = '' OR trang_thai = $3) ORDER BY viec.id DESC LIMIT $2"
);
const DANH_SACH_GON: &str = chon!(
    ket_qua_gon!(),
    "dia_ban_id = $1 AND ($3 = '' OR trang_thai = $3) ORDER BY viec.id DESC LIMIT $2"
);
const MOT: &str = chon!("ket_qua", "id = $1");

fn ra_viec(r: &PgRow) -> Kq<Viec> {
    Ok(Viec {
        id: r.try_get("id")?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        phien_ocr_id: r.try_get("phien_ocr_id")?,
        loai: r.try_get("loai")?,
        khoa_trung: r.try_get("khoa_trung")?,
        tham_so: json(r, "tham_so")?,
        trang_thai: r.try_get("trang_thai")?,
        tien_do: r.try_get("tien_do")?,
        thong_bao: r.try_get("thong_bao")?,
        ket_qua: json(r, "ket_qua")?,
        loi: r.try_get("loi")?,
        nguoi_tao_id: r.try_get("nguoi_tao_id")?,
        thiet_bi_nhan_id: r.try_get("thiet_bi_nhan_id")?,
        lan_nhan: r.try_get("so_lan_nhan")?,
        han_thue: gio_hay_trong(r, "han_thue")?,
        khong_truoc: gio_hay_trong(r, "khong_truoc")?,
        qua_han: r.try_get("qua_han")?,
        tao_luc: gio(r, "tao_luc")?,
        bat_dau_luc: gio_hay_trong(r, "bat_dau_luc")?,
        xong_luc: gio_hay_trong(r, "xong_luc")?,
    })
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let trang_thai = tv.chu("trang_thai")?.unwrap_or_default();
    if !trang_thai.is_empty() && !TRANG_THAI.contains(&trang_thai) {
        return Err(Loi::Nhuong("trạng thái lạ"));
    }
    let gioi_han = tv.so("gioi_han")?.unwrap_or(50).clamp(1, 200);
    let cau = if tv.co_khong("gon")? { DANH_SACH_GON } else { DANH_SACH };

    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ra = sqlx::query(cau)
        .bind(id)
        .bind(gioi_han)
        .bind(trang_thai)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(ra_viec)
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

pub async fn xem(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let Some(r) = sqlx::query(MOT).bind(id).fetch_optional(&mut *kn).await? else {
        return Err(khong_co("Không có việc này."));
    };
    let v = ra_viec(&r)?;
    if !ai.la_admin() {
        let duoc: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2)")
            .bind(ai.nguoi_id)
            .bind(v.dia_ban_id)
            .fetch_one(&mut *kn)
            .await?;
        if !duoc {
            return Err(khong_duoc_xem());
        }
    }
    kn.tra(&v).await
}
