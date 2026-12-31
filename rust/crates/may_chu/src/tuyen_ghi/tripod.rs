//! routers/tripod.py + trung_tam/tripod.py: điện thoại tripod của từng (địa bàn, tài khoản) ở bảng `tripod` (UNLOGGED), mỗi bước một câu
//! SQL có điều kiện — Python và cửa cùng làm trên một bảng vẫn chỉ một bên được (ra lệnh, nhận lệnh, báo xong).
//!
//! Hai lượt chờ dài chạy SAU commit (`TraLoi::sau`), không giữ kết nối CSDL: mỗi [`BUOC`] hỏi một câu ngắn ở bể chung.
//! - GET …/tripod/lenh (điện thoại, ≤ 25 giây): khách ngắt thì thôi hỏi (bản Python hỏi `is_disconnected` mỗi giây) — lệnh không bị đánh dấu
//!   đã giao cho kết nối đã chết; nhịp cuối vẫn gửi.
//! - POST …/tripod/chup (máy tính, ≤ 30 giây): chạy đến cùng dù khách ngắt (bản Python không bị hủy), rồi bỏ lệnh.
//!
//! Ở lại Python: nhận ảnh của lệnh (POST /tripod/lenh/{id}/anh — trang hồ sơ qua chuẩn hóa ảnh). Báo lỗi (…/loi): tripod_loi.rs.
//! Nhật ký (27/11/2026, đối tượng `tripod`): Bật, Tắt, Ra lệnh chụp — như bản Python; lượt hỏi lệnh không ghi.

use std::time::Duration;

use hyper::StatusCode;
use serde::Serialize;
use serde::ser::SerializeMap;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::postgres::{PgPool, PgRow};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};
use tokio::time::Instant;

use super::don_mo::tra_tho;
use super::than::{CHU_TU_DO, Co};
use super::{Ghi, TraLoi, ngau_nhien};
use crate::bang_py::{TN_TEN_TRANG_THAI, TRIPOD_CAU};
use crate::csdl::json;
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, api, khong_co};

/// routers/tripod.DOI_TUONG (nhật ký)
pub(super) const DOI_TUONG: &str = "tripod";
/// trung_tam/tripod.BUOC: giây giữa hai lần hỏi CSDL của một lượt chờ.
const BUOC: Duration = Duration::from_millis(100);
/// tripod.NHIP_GIAY
const NHIP: Duration = Duration::from_secs(2);
/// scripts/may_chu/tripod.CHO_LENH / CHO_ANH
const CHO_LENH: Duration = Duration::from_secs(25);
const CHO_ANH: Duration = Duration::from_secs(30);

/// Điều kiện của trung_tam/tripod.py (giờ của CSDL): lệnh còn hạn (HAN_LENH = CHO_ANH + 5 giây), đang chụp, điện thoại sẵn sàng (SONG 6 giây).
macro_rules! dang_chup {
    () => {
        "(lenh_id IS NOT NULL AND lenh_luc > clock_timestamp() - interval '35 seconds' AND lenh_xong IS false)"
    };
}
macro_rules! san_sang {
    () => {
        "(thiet_bi_id IS NOT NULL AND lan_cuoi > clock_timestamp() - interval '6 seconds')"
    };
}

fn cau(ten: &str) -> &'static str {
    TRIPOD_CAU.iter().find(|(k, _)| *k == ten).map_or("", |(_, v)| v)
}

/// routers/tripod._dia_ban: địa bàn (404), quyền sửa (403).
async fn dia_ban(g: &mut Ghi<'_>, id: i64) -> Kq<()> {
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await
}

/// Tên thiết bị của người gọi (routers/tripod._tb).
async fn ten_tb(g: &mut Ghi<'_>) -> Kq<String> {
    Ok(sqlx::query_scalar("SELECT ten FROM thiet_bi WHERE id = $1")
        .bind(g.ai.thiet_bi_id)
        .fetch_one(&mut *g.kn)
        .await?)
}

/// scripts/may_chu/tripod._thong_so
#[derive(Serialize)]
struct ThongSo {
    rong: i64,
    cao: i64,
    kieu: &'static str,
}

/// tripod._them: điện thoại `tb` thành máy tripod; chi_khi_trong: chỉ khi chưa có máy nào (lượt hỏi lệnh).
async fn them(kn: &mut PgConnection, dia_ban_id: i64, nguoi_id: i64, tb: (i64, &str), ts: &ThongSo, chi_khi_trong: bool) -> Kq<()> {
    let sql = if chi_khi_trong {
        "INSERT INTO tripod (dia_ban_id, nguoi_dung_id, thiet_bi_id, ten, thong_so, lan_cuoi) VALUES ($1, $2, $3, $4, $5, clock_timestamp())
         ON CONFLICT (dia_ban_id, nguoi_dung_id) DO UPDATE SET thiet_bi_id = $3, ten = $4, thong_so = $5, lan_cuoi = clock_timestamp()
         WHERE tripod.thiet_bi_id IS NULL"
    } else {
        "INSERT INTO tripod (dia_ban_id, nguoi_dung_id, thiet_bi_id, ten, thong_so, lan_cuoi) VALUES ($1, $2, $3, $4, $5, clock_timestamp())
         ON CONFLICT (dia_ban_id, nguoi_dung_id) DO UPDATE SET thiet_bi_id = $3, ten = $4, thong_so = $5, lan_cuoi = clock_timestamp()"
    };
    sqlx::query(sql)
        .bind(dia_ban_id)
        .bind(nguoi_id)
        .bind(tb.0)
        .bind(tb.1)
        .bind(Json(ts))
        .execute(kn)
        .await?;
    Ok(())
}

/// tripod.nhip
async fn nhip(kn: &mut PgConnection, cua: (i64, i64, i64)) -> Kq<()> {
    sqlx::query("UPDATE tripod SET lan_cuoi = clock_timestamp() WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND thiet_bi_id = $3")
        .bind(cua.0)
        .bind(cua.1)
        .bind(cua.2)
        .execute(kn)
        .await?;
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ điện thoại
/// POST /api/v1/dia-ban/{id}/tripod/bat {rong?, cao?, kieu?} → {ok, thay: tên máy tripod bị thay | ''}
pub async fn bat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let so = |t: &mut super::Than, ten: &'static str| match t.so(ten, i64::MIN, i64::MAX) {
        Co::Gt(v) => v.clamp(0, 100_000),
        _ => 0,
    };
    let rong = so(&mut t, "rong");
    let cao = so(&mut t, "cao");
    let kieu = match t.chu("kieu", &CHU_TU_DO) {
        Co::Gt(k) if k == "anh" => "anh",
        _ => "khung",
    };
    t.xong()?;
    dia_ban(g, id).await?;
    let ten = ten_tb(g).await?;
    let cu = sqlx::query("SELECT thiet_bi_id, ten FROM tripod WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 FOR UPDATE")
        .bind(id)
        .bind(g.ai.nguoi_id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let nguoi = g.ai.nguoi_id;
    let tb = g.ai.thiet_bi_id;
    them(g.kn, id, nguoi, (tb, &ten), &ThongSo { rong, cao, kieu }, false).await?;
    let thay = match cu {
        Some(r) if r.try_get::<Option<i64>, _>("thiet_bi_id")?.is_some_and(|x| x != tb) => r.try_get::<String, _>("ten")?,
        _ => String::new(),
    };
    let sau = if thay.is_empty() {
        json!({"dien_thoai": ten})
    } else {
        json!({"dien_thoai": ten, "thay": thay})
    };
    g.nhat_ky_v("bat", DOI_TUONG, None, None, Some(sau.to_string()), Some(id)).await?;
    Ok(tra_tho(
        StatusCode::OK,
        serde_json::to_vec(&json!({"ok": true, "thay": thay})).map_err(|_| Loi::Nhuong("JSON"))?,
    ))
}

/// POST /api/v1/dia-ban/{id}/tripod/tat
pub async fn tat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    dia_ban(g, id).await?;
    sqlx::query(
        "UPDATE tripod SET thiet_bi_id = NULL, ten = '', thong_so = '{}' WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND thiet_bi_id = $3",
    )
    .bind(id)
    .bind(g.ai.nguoi_id)
    .bind(g.ai.thiet_bi_id)
    .execute(&mut *g.kn)
    .await?;
    let sau = json!({"dien_thoai": ten_tb(g).await?});
    g.nhat_ky_v("tat", DOI_TUONG, None, None, Some(sau.to_string()), Some(id)).await?;
    Ok(tra_tho(StatusCode::OK, br#"{"ok":true}"#.to_vec()))
}

/// GET /api/v1/dia-ban/{id}/tripod/lenh — long-poll ≤ 25 giây → {lenh: {id, kieu, nhan} | null}; điện thoại khác vừa bật → 409 bi_thay.
/// Phần trước commit: nhận điện thoại đang hỏi làm máy tripod khi chưa có máy nào (tripod.vao_cho) + nhịp.
pub async fn lenh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    dia_ban(g, id).await?;
    let ten = ten_tb(g).await?;
    let cua = (id, g.ai.nguoi_id, g.ai.thiet_bi_id);
    let ts = ThongSo {
        rong: 0,
        cao: 0,
        kieu: "khung",
    };
    them(g.kn, cua.0, cua.1, (cua.2, &ten), &ts, true).await?;
    nhip(g.kn, cua).await?;
    let be = g.app.be.clone();
    Ok(TraLoi {
        sau: Some(Box::pin(cho_lenh(be, cua))),
        ..tra_tho(StatusCode::OK, Vec::new())
    })
}

/// Gửi nhịp cuối của lượt hỏi lệnh cả khi lượt bị bỏ giữa chừng (khách ngắt).
struct NhipCuoi {
    be: PgPool,
    cua: (i64, i64, i64),
    xong: bool,
}

impl Drop for NhipCuoi {
    fn drop(&mut self) {
        if self.xong {
            return;
        }
        let (be, cua) = (self.be.clone(), self.cua);
        if let Ok(h) = tokio::runtime::Handle::try_current() {
            h.spawn(async move {
                if let Ok(mut kn) = be.acquire().await {
                    let _ = nhip(&mut kn, cua).await;
                }
            });
        }
    }
}

async fn cho_lenh(be: PgPool, cua: (i64, i64, i64)) -> Kq<(StatusCode, Vec<u8>)> {
    let mut gac = NhipCuoi {
        be: be.clone(),
        cua,
        xong: false,
    };
    let bat_dau = Instant::now();
    let (han, mut nhip_luc) = (bat_dau + CHO_LENH, bat_dau + NHIP);
    let (la, l) = loop {
        let (la, l) = hoi(&be, cua).await?;
        let bay_gio = Instant::now();
        if !la || l.is_some() || bay_gio >= han {
            break (la, l);
        }
        if bay_gio >= nhip_luc {
            nhip(&mut *be.acquire().await?, cua).await?;
            nhip_luc = bay_gio + NHIP;
        }
        tokio::time::sleep(BUOC).await;
    };
    gac.xong = true;
    nhip(&mut *be.acquire().await?, cua).await?;
    if !la {
        return Err(api(StatusCode::CONFLICT, "bi_thay", cau("SENTENCE_PASSIVE_REPLACE"), None));
    }
    #[derive(Serialize)]
    struct Ra {
        lenh: Option<LenhRa>,
    }
    let than = serde_json::to_vec(&Ra { lenh: l }).map_err(|_| Loi::Nhuong("JSON"))?;
    Ok((StatusCode::OK, than))
}

#[derive(Serialize)]
struct LenhRa {
    id: String,
    kieu: J,
    nhan: J,
}

/// tripod.hoi → (điện thoại này còn là máy tripod, lệnh vừa nhận). Lệnh đang chờ được đánh dấu đã giao — một giao dịch như bản Python.
async fn hoi(be: &PgPool, cua: (i64, i64, i64)) -> Kq<(bool, Option<LenhRa>)> {
    let mut gd = be.begin().await?;
    let r = sqlx::query(concat!(
        "SELECT thiet_bi_id, ",
        dang_chup!(),
        " AND lenh_thiet_bi_id = $3 AND lenh_giao IS false AS co FROM tripod WHERE dia_ban_id = $1 AND nguoi_dung_id = $2"
    ))
    .bind(cua.0)
    .bind(cua.1)
    .bind(cua.2)
    .fetch_optional(&mut *gd)
    .await?;
    let Some(r) = r else {
        gd.commit().await?;
        return Ok((false, None));
    };
    if r.try_get::<Option<i64>, _>("thiet_bi_id")? != Some(cua.2) {
        gd.commit().await?;
        return Ok((false, None));
    }
    if r.try_get::<Option<bool>, _>("co")? != Some(true) {
        gd.commit().await?;
        return Ok((true, None));
    }
    let l = sqlx::query(concat!(
        "UPDATE tripod SET lenh_giao = true WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND ",
        dang_chup!(),
        " AND lenh_thiet_bi_id = $3 AND lenh_giao IS false RETURNING lenh_id, lenh"
    ))
    .bind(cua.0)
    .bind(cua.1)
    .bind(cua.2)
    .fetch_optional(&mut *gd)
    .await?;
    gd.commit().await?;
    let Some(l) = l else { return Ok((true, None)) };
    let lenh = J::cot(json(&l, "lenh")?)?;
    // l.lenh['kieu'] / ['nhan']: thiếu khóa thì bản Python lỗi 500 — lệnh luôn do tripod.ra_lenh ghi đủ
    if !lenh.co("kieu") || !lenh.co("nhan") {
        return Err(Loi::Nhuong("lệnh tripod dạng lạ"));
    }
    Ok((
        true,
        Some(LenhRa {
            id: l.try_get("lenh_id")?,
            kieu: lenh.lay("kieu").clone(),
            nhan: lenh.lay("nhan").clone(),
        }),
    ))
}

// ------------------------------------------------------------------------------------------------------------ máy tính
/// POST /api/v1/dia-ban/{id}/tripod/chup {kieu: ho_so, ho_so_id, loai: GCN | GT, thay?} | {kieu: don, don_mo_id, loai: truoc | sau}
/// → chờ ảnh về ≤ 30 giây: {…kết quả nhận ảnh, thiet_bi}; chưa có điện thoại / đang chụp → 409; không trả lời → 504; lỗi → 502.
pub async fn chup(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let kieu = t.chon("kieu", &["ho_so", "don"]);
    let kieu = t.mac_dinh("kieu", kieu, "ho_so");
    let so = |t: &mut super::Than, ten: &'static str| match t.so(ten, i64::MIN, i64::MAX) {
        Co::Gt(v) => Some(v),
        _ => None,
    };
    let ho_so_id = so(&mut t, "ho_so_id");
    let don_mo_id = so(&mut t, "don_mo_id");
    let loai = t.chu("loai", &CHU_TU_DO);
    let loai = t.bat_buoc("loai", loai);
    let thay = so(&mut t, "thay");
    t.xong()?;
    dia_ban(g, id).await?;
    let sai = |cau: &str, truong: &str| {
        api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            cau,
            Some(("truong", json!(truong))),
        )
    };
    let (dich, nhan) = if kieu == "don" {
        if loai != "truoc" && loai != "sau" {
            return Err(sai("Chế độ tripod chỉ chụp mặt trước hoặc mặt sau của thẻ.", "loai"));
        }
        let Some(don_id) = don_mo_id else {
            return Err(sai("Thiếu đơn đang mở.", "don_mo_id"));
        };
        let r = sqlx::query("SELECT dia_ban_id, dong_luc IS NOT NULL AS dong FROM don_mo WHERE id = $1")
            .bind(don_id)
            .fetch_optional(&mut *g.kn)
            .await?;
        let khong = || khong_co("Không có đơn đang mở này.");
        let r = r.ok_or_else(khong)?; // đơn đang mở của ai cũng được (27/11/2026)
        let don_dia_ban: i64 = r.try_get("dia_ban_id")?;
        g.kiem_quyen(don_dia_ban, true).await?;
        if r.try_get::<bool, _>("dong")? {
            let cau = "Đơn này đã đóng trên máy tính — mở lại màn CCCD + chữ ký để lấy đơn đang mở.";
            return Err(api(StatusCode::CONFLICT, "da_dong", cau, None));
        }
        if don_dia_ban != id {
            return Err(khong());
        }
        let mat = if loai == "truoc" { "trước" } else { "sau" };
        (json!({"don_mo_id": don_id, "loai": loai}), format!("CCCD mặt {mat}"))
    } else {
        let loai = loai.to_uppercase();
        if loai != "GCN" && loai != "GT" {
            return Err(sai("Loại trang phải là GCN hoặc GT.", "loai"));
        }
        let Some(hs) = ho_so_id else {
            return Err(sai("Thiếu hồ sơ.", "ho_so_id"));
        };
        let r = sqlx::query("SELECT dia_ban_id, trang_thai, ma FROM tn_ho_so WHERE id = $1")
            .bind(hs)
            .fetch_optional(&mut *g.kn)
            .await?;
        let khong_hs = || khong_co("Không có hồ sơ tiếp nhận này (có thể đã bị xóa).");
        let r = r.ok_or_else(khong_hs)?;
        if r.try_get::<i64, _>("dia_ban_id")? != id {
            return Err(khong_co("Không có hồ sơ tiếp nhận này."));
        }
        let tt: String = r.try_get("trang_thai")?;
        if tt == "da_chuyen" || tt == "huy" {
            let ten = TN_TEN_TRANG_THAI
                .iter()
                .find(|(k, _)| *k == tt)
                .map_or(tt.as_str(), |(_, v)| v)
                .to_lowercase();
            let sau = if tt == "da_chuyen" {
                "bấm Thu hồi rồi chụp tiếp."
            } else {
                "chụp hồ sơ mới."
            };
            return Err(api(StatusCode::CONFLICT, "khong_dang_chup", &format!("Hồ sơ {ten} — {sau}"), None));
        }
        let cac = sqlx::query("SELECT id, loai, stt FROM tn_trang WHERE ho_so_id = $1 ORDER BY ho_so_id, loai, stt")
            .bind(hs)
            .fetch_all(&mut *g.kn)
            .await?;
        let viec = match thay {
            Some(tid) => {
                let tr = cac.iter().find(|x| x.try_get::<i64, _>("id").ok() == Some(tid));
                let Some(tr) = tr else {
                    return Err(khong_co("Trang cần chụp lại không còn trong hồ sơ — tải lại."));
                };
                format!(
                    "chụp lại {} trang {}",
                    tr.try_get::<String, _>("loai")?,
                    tr.try_get::<i32, _>("stt")?
                )
            }
            None => {
                let n = cac
                    .iter()
                    .filter(|x| x.try_get::<String, _>("loai").ok().as_deref() == Some(loai.as_str()))
                    .count();
                format!("{loai} trang {}", n + 1)
            }
        };
        let ma: Option<String> = r.try_get("ma")?;
        let ma = ma.filter(|m| !m.is_empty()).unwrap_or_else(|| "Hồ sơ chưa có mã".into());
        (json!({"ho_so_id": hs, "loai": loai, "thay": thay}), format!("{ma} · {viec}"))
    };
    let lenh_id: String = ngau_nhien::<8>()?.iter().map(|b| format!("{b:02x}")).collect();
    let lenh = json!({"kieu": kieu, "dich": dich, "nhan": nhan});
    let da_ra: Option<String> = sqlx::query_scalar(concat!(
        "UPDATE tripod SET lenh_id = $3, lenh_thiet_bi_id = thiet_bi_id, lenh = $4, lenh_luc = clock_timestamp(), lenh_ket_qua = NULL,
                lenh_loi = '', lenh_giao = false, lenh_xong = false
          WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND ",
        san_sang!(),
        " AND (lenh_id IS NULL OR NOT ",
        dang_chup!(),
        ") RETURNING lenh_id"
    ))
    .bind(id)
    .bind(g.ai.nguoi_id)
    .bind(&lenh_id)
    .bind(Json(&lenh))
    .fetch_optional(&mut *g.kn)
    .await?;
    if da_ra.is_none() {
        let san: Option<bool> = sqlx::query_scalar(concat!(
            "SELECT ",
            san_sang!(),
            " FROM tripod WHERE dia_ban_id = $1 AND nguoi_dung_id = $2"
        ))
        .bind(id)
        .bind(g.ai.nguoi_id)
        .fetch_optional(&mut *g.kn)
        .await?
        .flatten();
        return Err(if san == Some(true) {
            api(StatusCode::CONFLICT, "dang_chup", cau("SENTENCE_CAPTURING"), None)
        } else {
            api(StatusCode::CONFLICT, "tripod_chua_san_sang", cau("SENTENCE_MISSING"), None)
        });
    }
    g.nhat_ky_v(
        "ra_lenh_chup",
        DOI_TUONG,
        None,
        None,
        Some(json!({"chup": nhan}).to_string()),
        Some(id),
    )
    .await?;
    let be = g.app.be.clone();
    let cua = (id, g.ai.nguoi_id);
    // việc chờ chạy riêng: khách ngắt vẫn chờ đến cùng rồi bỏ lệnh, như bản Python
    let viec = tokio::spawn(cho_anh(be, cua, lenh_id));
    let sau = async move { viec.await.map_err(|_| Loi::Nhuong("việc chờ ảnh dừng bất thường"))? };
    Ok(TraLoi {
        sau: Some(Box::pin(sau)),
        ..tra_tho(StatusCode::OK, Vec::new())
    })
}

async fn cho_anh(be: PgPool, cua: (i64, i64), lenh_id: String) -> Kq<(StatusCode, Vec<u8>)> {
    let han = Instant::now() + CHO_ANH;
    let kq = loop {
        match ket_qua(&be, cua, &lenh_id).await {
            Ok(Some(r)) => break Ok(r),
            Ok(None) if Instant::now() >= han => {
                break Err(api(StatusCode::GATEWAY_TIMEOUT, "khong_tra_loi", cau("SENTENCE_NO_CHECK_ERROR"), None));
            }
            Ok(None) => tokio::time::sleep(BUOC).await,
            Err(e) => break Err(e),
        }
    };
    // tripod.bo: máy tính thôi chờ — lệnh không còn nhận ảnh
    let bo = sqlx::query(
        "UPDATE tripod SET lenh_id = NULL, lenh_thiet_bi_id = NULL, lenh = NULL, lenh_luc = NULL, lenh_ket_qua = NULL, lenh_loi = ''
          WHERE lenh_id = $1",
    )
    .bind(&lenh_id)
    .execute(&be)
    .await;
    let (ket, loi, ten) = kq?;
    bo?;
    if !loi.is_empty() {
        return Err(api(StatusCode::BAD_GATEWAY, "loi_tripod", &loi, None));
    }
    // {**ket_qua, 'thiet_bi': ten}
    let mut cap = match ket {
        J::Dict(ds) => ds,
        J::Trong => Vec::new(),
        _ => return Err(Loi::Nhuong("kết quả tripod dạng lạ")),
    };
    match cap.iter_mut().find(|(k, _)| k == "thiet_bi") {
        Some(x) => x.1 = J::Chu(ten),
        None => cap.push(("thiet_bi".into(), J::Chu(ten))),
    }
    let than = serde_json::to_vec(&Py(&J::Dict(cap))).map_err(|_| Loi::Nhuong("JSON"))?;
    Ok((StatusCode::OK, than))
}

/// tripod.ket_qua → (kết quả, lỗi, tên điện thoại) khi lệnh đã xong; chưa xong / không còn → None.
async fn ket_qua(be: &PgPool, cua: (i64, i64), lenh_id: &str) -> Kq<Option<(J, String, String)>> {
    let r: Option<PgRow> = sqlx::query(
        "SELECT lenh_xong, lenh_ket_qua, lenh_loi, CASE WHEN thiet_bi_id IS NULL THEN '' ELSE ten END AS ten
           FROM tripod WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND lenh_id = $3",
    )
    .bind(cua.0)
    .bind(cua.1)
    .bind(lenh_id)
    .fetch_optional(be)
    .await?;
    let Some(r) = r.filter(|r| r.try_get::<bool, _>("lenh_xong").unwrap_or(false)) else {
        return Ok(None);
    };
    Ok(Some((
        J::cot(json(&r, "lenh_ket_qua")?)?,
        r.try_get("lenh_loi")?,
        r.try_get("ten")?,
    )))
}

/// JSON như bản Python đọc JSONB rồi viết lại: số thực theo repr của Python.
struct Py<'a>(&'a J);

impl Serialize for Py<'_> {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self.0 {
            J::So(so) => {
                let chu = chu_so(so).map_err(|_| serde::ser::Error::custom("số"))?;
                RawValue::from_string(chu).map_err(serde::ser::Error::custom)?.serialize(s)
            }
            J::Ds(ds) => s.collect_seq(ds.iter().map(Py)),
            J::Dict(ds) => {
                let mut m = s.serialize_map(Some(ds.len()))?;
                for (k, v) in ds {
                    m.serialize_entry(k, &Py(v))?;
                }
                m.end()
            }
            v => v.serialize(s),
        }
    }
}
