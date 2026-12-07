//! routers/tiep_nhan.py — các tuyến ghi chỉ đụng CSDL (quy tắc ở trung_tam/tiep_nhan.py): tạo hồ sơ, đặt mã, đổi thôn, Hoàn tất, Mở lại,
//! Hủy, xoay / sửa / xóa trang, đổi nhóm GCN ↔ GT, dùng GT của hồ sơ khác. Cùng địa bàn sửa hồ sơ của nhau (24/11/2026); Hủy chỉ người
//! gửi + quản trị viên (403).
//!
//! Nhường Python (đã rollback, Python làm lại từ đầu) khi việc của bản Python kéo theo phần bản Rust không làm:
//! - bìa (trang GCN 1) đổi hình mà máy chủ sẽ đọc lại mã từ bìa (`_hen_doc_bia` xếp việc `doc_bia` vào hàng việc — KT-5);
//! - điện thoại xóa trang / lấy GT cho hồ sơ ĐÃ CHUYỂN (`_mo_cho_dien_thoai` tự Thu hồi: gỡ việc OCR, gỡ kết quả OCR khỏi phiên).
//!
//! Chỉnh 4 góc, Thu hồi, Dọn ảnh cũ: `tiep_nhan_anh.rs` (dùng chung các hàm `pub(super)` ở đây); gửi trang (giữ byte gốc, việc ảnh cho máy
//! thợ — cố ý khác bản Python): `tiep_nhan_trang.rs`; đọc vùng: `tiep_nhan_doc_vung.rs`; xem ảnh trang: `tep/tiep_nhan.rs`. Ở lại Python
//! cả tuyến: Chuyển (ghép PDF).

use hyper::StatusCode;
use loi::ma::{khoa_ma_ho_so, ma_tu_thu_muc};
use loi::py::noi_tu;
use serde::Serialize;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{Chu, Co, Than};
use super::{Ghi, Lap, NhatKy, Rong, TraLoi, tra};
use crate::bang_py::{TN_LOI_MA, TN_TEN_TRANG_THAI};
use crate::loi_api::{Kq, Loi, api, cam, khong_co};
use crate::tuyen::tiep_nhan::json_mot;

pub(super) const DOI_TUONG: &str = "tn_ho_so";
const KHONG_CO: &str = "Không có hồ sơ tiếp nhận này (có thể đã bị xóa).";
pub(super) const KHONG_CO_TRANG: &str = "Trang này không còn trong hồ sơ.";
/// tiep_nhan.CHO: đã Hoàn tất, chưa chuyển.
const CHO: [&str; 3] = ["cho_chuyen", "trung", "loi_chuyen"];
/// tiep_nhan.XONG
const XONG: [&str; 2] = ["da_chuyen", "huy"];
const CHU_THON: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};
const CHU_MA: Chu = Chu {
    it: 1,
    nhieu: 60,
    mau: None,
};

pub(super) fn la_xong(tt: &str) -> bool {
    XONG.contains(&tt)
}

/// Tên trạng thái viết thường như `TEN_TRANG_THAI[tt].lower()` của câu báo — câu bản Python ghép "Hồ sơ đã {…}" nên ra hai chữ "đã".
pub(super) fn ten_thuong(tt: &str) -> String {
    TN_TEN_TRANG_THAI
        .iter()
        .find(|(k, _)| *k == tt)
        .map_or(tt, |(_, v)| v)
        .to_lowercase()
}

pub(super) fn loi_409(ma: &str, cau: &str) -> Loi {
    api(StatusCode::CONFLICT, ma, cau, None)
}

pub(super) fn loi_422(ma: &str, cau: &str, truong: Option<&str>) -> Loi {
    api(StatusCode::UNPROCESSABLE_ENTITY, ma, cau, truong.map(|t| ("truong", json!(t))))
}

/// `tiep_nhan.cau_thon_la`: phường → TDP (28/11/2026).
async fn khong_co_thon(g: &mut Ghi<'_>, dia_ban_id: i64, thon: &str) -> Kq<Loi> {
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, dia_ban_id).await?.2;
    let cau = format!(
        "{} \"{thon}\" không có trong danh sách {} của địa bàn.",
        loi::thon::chu_thon_dau(cap),
        loi::thon::chu_thon(cap)
    );
    Ok(loi_422("du_lieu_sai", &cau, Some("thon")))
}

// ------------------------------------------------------------------------------------------------------------ đọc
/// Các cột của tn_ho_so bản Rust cần để quyết định (JSON trả về đọc lại bằng `json_mot`).
pub(super) struct Hs {
    pub(super) id: i64,
    pub(super) dia_ban_id: i64,
    pub(super) ngay: String,
    pub(super) ma: Option<String>,
    pub(super) trang_thai: String,
    pub(super) phien_ban: i32,
    pub(super) nguoi_dung_id: Option<i64>,
    pub(super) gt_chep_tu: Option<i64>,
}

macro_rules! cot_hs {
    () => {
        "id, dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, ma, trang_thai, phien_ban, nguoi_dung_id, gt_chep_tu"
    };
}

impl Hs {
    fn doc(r: &PgRow) -> Kq<Self> {
        Ok(Self {
            id: r.try_get("id")?,
            dia_ban_id: r.try_get("dia_ban_id")?,
            ngay: r.try_get("ngay")?,
            ma: r.try_get("ma")?,
            trang_thai: r.try_get("trang_thai")?,
            phien_ban: r.try_get("phien_ban")?,
            nguoi_dung_id: r.try_get("nguoi_dung_id")?,
            gt_chep_tu: r.try_get("gt_chep_tu")?,
        })
    }
}

/// tiep_nhan.doc (khoa: FOR UPDATE) — không có → 404.
pub(super) async fn doc(g: &mut Ghi<'_>, id: i64, khoa: bool) -> Kq<Hs> {
    let sql = if khoa {
        concat!("SELECT ", cot_hs!(), " FROM tn_ho_so WHERE id = $1 FOR UPDATE")
    } else {
        concat!("SELECT ", cot_hs!(), " FROM tn_ho_so WHERE id = $1")
    };
    match sqlx::query(sql).bind(id).fetch_optional(&mut *g.kn).await? {
        Some(r) => Hs::doc(&r),
        None => Err(khong_co(KHONG_CO)),
    }
}

/// tiep_nhan.kiem_xoa: Hủy / Thu hồi chỉ người gửi + quản trị viên, không thì 403 khong_du_quyen.
pub(super) fn kiem_xoa(g: &Ghi<'_>, h: &Hs, viec: &str) -> Kq<()> {
    if g.ai.la_admin() || h.nguoi_dung_id == Some(g.ai.nguoi_id) {
        Ok(())
    } else {
        Err(cam(&format!("Chỉ người gửi hồ sơ này hoặc quản trị viên mới {viec} được.")))
    }
}

/// routers/tiep_nhan._ho_so(…, 'sua'): hồ sơ (404), quyền sửa ở địa bàn (403) — cùng địa bàn sửa hồ sơ của nhau.
pub(super) async fn ho_so_sua(g: &mut Ghi<'_>, id: i64, khoa: bool) -> Kq<Hs> {
    let h = doc(g, id, khoa).await?;
    g.kiem_quyen(h.dia_ban_id, true).await?;
    Ok(h)
}

/// routers/tiep_nhan._dia_ban(…, 'sua')
pub(super) async fn dia_ban_sua(g: &mut Ghi<'_>, id: i64) -> Kq<()> {
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await
}

/// Thôn `ten` có trong danh sách thôn của địa bàn.
async fn co_thon(g: &mut Ghi<'_>, dia_ban_id: i64, ten: &str) -> Kq<bool> {
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM thon WHERE dia_ban_id = $1 AND ten = $2 LIMIT 1")
        .bind(dia_ban_id)
        .bind(ten)
        .fetch_optional(&mut *g.kn)
        .await?;
    Ok(co.is_some())
}

/// Một trang (id, loại, stt).
#[derive(Clone)]
pub(super) struct Tr {
    pub(super) id: i64,
    pub(super) loai: String,
    pub(super) stt: i32,
}

/// tiep_nhan.cac_trang của một hồ sơ: GCN trước, theo stt (cùng ORDER BY với bản Python).
async fn cac_trang(g: &mut Ghi<'_>, ho_so_id: i64) -> Kq<Vec<Tr>> {
    sqlx::query("SELECT id, loai, stt FROM tn_trang WHERE ho_so_id = $1 ORDER BY ho_so_id, loai, stt")
        .bind(ho_so_id)
        .fetch_all(&mut *g.kn)
        .await?
        .iter()
        .map(|r| {
            Ok(Tr {
                id: r.try_get("id")?,
                loai: r.try_get("loai")?,
                stt: r.try_get("stt")?,
            })
        })
        .collect()
}

/// phien.get(M.TnTrang, id) thuộc hồ sơ này, không thì None.
pub(super) async fn trang_cua(g: &mut Ghi<'_>, ho_so_id: i64, trang_id: i64) -> Kq<Option<Tr>> {
    sqlx::query("SELECT id, loai, stt, ho_so_id FROM tn_trang WHERE id = $1")
        .bind(trang_id)
        .fetch_optional(&mut *g.kn)
        .await?
        .filter(|r| r.try_get::<i64, _>("ho_so_id").ok() == Some(ho_so_id))
        .map(|r| {
            Ok(Tr {
                id: r.try_get("id")?,
                loai: r.try_get("loai")?,
                stt: r.try_get("stt")?,
            })
        })
        .transpose()
}

async fn dem_loai(g: &mut Ghi<'_>, ho_so_id: i64, loai: &str) -> Kq<i64> {
    Ok(
        sqlx::query_scalar("SELECT count(*) FROM tn_trang WHERE ho_so_id = $1 AND loai = $2")
            .bind(ho_so_id)
            .bind(loai)
            .fetch_one(&mut *g.kn)
            .await?,
    )
}

// ------------------------------------------------------------------------------------------------------------ bìa
/// tiep_nhan._hinh_bia: (id, tệp, góc) của trang GCN 1.
pub(super) type HinhBia = Option<(i64, i64, Option<String>)>;

pub(super) async fn hinh_bia(g: &mut Ghi<'_>, ho_so_id: i64) -> Kq<HinhBia> {
    sqlx::query("SELECT id, tep_id, goc::text AS goc FROM tn_trang WHERE ho_so_id = $1 AND loai = 'GCN' ORDER BY stt, id LIMIT 1")
        .bind(ho_so_id)
        .fetch_optional(&mut *g.kn)
        .await?
        .map(|r| Ok((r.try_get("id")?, r.try_get("tep_id")?, r.try_get("goc")?)))
        .transpose()
}

/// tiep_nhan._sau_doi_bia → bìa đổi hình (bia_rev + 1; mã máy chủ đọc thì cần kiểm lại, lý do 'bia_doi').
pub(super) async fn sau_doi_bia(g: &mut Ghi<'_>, ho_so_id: i64, truoc: &HinhBia) -> Kq<bool> {
    if hinh_bia(g, ho_so_id).await? == *truoc {
        return Ok(false);
    }
    sqlx::query(
        "UPDATE tn_ho_so SET bia_rev = coalesce(bia_rev, 0) + 1,
                can_kiem = CASE WHEN ma_nguon = 'rapidocr' THEN true ELSE can_kiem END,
                ly_do_kiem = CASE WHEN ma_nguon = 'rapidocr' THEN 'bia_doi' ELSE ly_do_kiem END
          WHERE id = $1",
    )
    .bind(ho_so_id)
    .execute(&mut *g.kn)
    .await?;
    Ok(true)
}

/// Bìa vừa đổi hình và bản Python sẽ hẹn đọc mã từ bìa (routers/tiep_nhan._hen_doc_bia → tiep_nhan.can_doc_bia): từ KT-5 (28/11/2026)
/// bản Python xếp việc `doc_bia` vào hàng việc trong giao dịch của yêu cầu (tiep_nhan.hen_doc_bia) — cửa chưa tự xếp việc đó, vẫn nhường
/// cả yêu cầu để việc xếp đúng một chỗ.
pub(super) async fn nhuong_neu_doc_bia(g: &mut Ghi<'_>, ho_so_id: i64, doi_bia: bool) -> Kq<()> {
    if !doi_bia {
        return Ok(());
    }
    let doc: bool = sqlx::query_scalar(
        "SELECT trang_thai IN ('dang_chup', 'cho_chuyen') AND ma_nguon NOT IN ('dien_thoai', 'tay')
                AND EXISTS (SELECT 1 FROM tn_trang WHERE ho_so_id = $1 AND loai = 'GCN')
           FROM tn_ho_so WHERE id = $1",
    )
    .bind(ho_so_id)
    .fetch_one(&mut *g.kn)
    .await?;
    if doc {
        return Err(Loi::Nhuong("bìa đổi: bản Python đọc lại mã từ bìa sau khi ghi"));
    }
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ ghi chung
/// tiep_nhan._sua + phat(phien, 'sua', h): rev + 1, sự kiện tn_ho_so.
pub(super) async fn sua_va_phat(g: &mut Ghi<'_>, ho_so_id: i64, loai: &str) -> Kq<()> {
    let r = sqlx::query(
        "UPDATE tn_ho_so SET phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1
         RETURNING dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai, phien_ban",
    )
    .bind(ho_so_id)
    .fetch_one(&mut *g.kn)
    .await?;
    phat(g, &r, ho_so_id, loai).await
}

async fn phat(g: &mut Ghi<'_>, r: &PgRow, ho_so_id: i64, loai: &str) -> Kq<()> {
    #[derive(Serialize)]
    struct DuLieu {
        ngay: String,
        trang_thai: String,
        phien_ban: i32,
    }
    let du_lieu = DuLieu {
        ngay: r.try_get("ngay")?,
        trang_thai: r.try_get("trang_thai")?,
        phien_ban: r.try_get("phien_ban")?,
    };
    let dia_ban_id: i64 = r.try_get("dia_ban_id")?;
    g.phat(loai, DOI_TUONG, ho_so_id, dia_ban_id, &du_lieu).await
}

/// nhat_ky.ghi cho hồ sơ tiếp nhận.
pub(super) async fn nhat_ky<T: Serialize + Sync, S: Serialize + Sync>(
    g: &mut Ghi<'_>,
    h: &Hs,
    hanh_dong: &str,
    truoc: Option<T>,
    sau: Option<S>,
) -> Kq<()> {
    g.nhat_ky(NhatKy {
        hanh_dong,
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(h.id.to_string()),
        truoc,
        sau,
        dia_ban_id: Some(h.dia_ban_id),
    })
    .await
}

/// RevVao.rev (`int | None = None`).
pub(super) fn doc_rev(t: &mut Than) -> Option<i64> {
    match t.so("rev", i64::MIN, i64::MAX) {
        Co::Gt(v) => Some(v),
        _ => None,
    }
}

/// routers/tiep_nhan._ghi phần trước việc: hồ sơ (404), quyền sửa (403), của người khác (404), Idempotency-Key (gửi lại → phản hồi đã
/// lưu), khóa hàng, `rev` lệch → 409 du_lieu_doi kèm hồ sơ hiện tại (không kèm kiểm lô).
pub(super) async fn vao_viec(g: &mut Ghi<'_>, id: i64, lap: &mut Lap, rev: Option<i64>) -> Kq<Result<Hs, TraLoi>> {
    ho_so_sua(g, id, false).await?;
    if let Some(cu) = g.lap_lai(lap).await? {
        return Ok(Err(cu));
    }
    let h = doc(g, id, true).await?;
    if rev.is_some_and(|r| r != i64::from(h.phien_ban)) {
        #[derive(Serialize)]
        struct Doi<'a> {
            loi: &'a str,
            ma: &'a str,
            hien_tai: &'a RawValue,
        }
        let hien = json_mot(g.kn, &g.ai, id, false).await?;
        let than = Doi {
            loi: "Hồ sơ vừa được sửa ở nơi khác — đã tải bản mới, làm lại thao tác.",
            ma: "du_lieu_doi",
            hien_tai: &hien,
        };
        return Ok(Err(TraLoi {
            huy: true,
            ..tra(StatusCode::CONFLICT, &than)?
        }));
    }
    Ok(Ok(h))
}

/// Cuối routers/tiep_nhan._ghi: hồ sơ mới (kèm kiểm lô) → lưu phản hồi cho Idempotency-Key.
pub(super) async fn ra_ho_so(g: &mut Ghi<'_>, lap: &Lap, id: i64, status: StatusCode) -> Kq<TraLoi> {
    let than = json_mot(g.kn, &g.ai, id, true).await?;
    g.tra_lap(lap, status, &than).await
}

/// Tuyến dạng `_ghi` thân RevVao: (id, khóa lặp, rev) theo thứ tự FastAPI kiểm.
pub(super) fn dau_rev(g: &Ghi<'_>) -> Kq<(i64, Lap, Option<i64>)> {
    let id = g.id()?;
    let lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    t.xong()?;
    Ok((id, lap, rev))
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// POST /api/v1/dia-ban/{id}/tiep-nhan {thon} → 201 hồ sơ mới (Đang chụp) của người gọi, ngày hôm nay theo giờ Việt Nam.
pub async fn tao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let thon = t.chu("thon", &CHU_THON);
    let thon = t.bat_buoc("thon", thon);
    t.xong()?;
    dia_ban_sua(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let thon = noi_tu(&thon);
    if !co_thon(g, id, &thon).await? {
        return Err(khong_co_thon(g, id, &thon).await?);
    }
    let r = sqlx::query(
        "INSERT INTO tn_ho_so (dia_ban_id, ngay, thon, nguoi_dung_id, thiet_bi_id, ten_thiet_bi)
         SELECT $1, (clock_timestamp() AT TIME ZONE interval '7 hours')::date, $2, $3, id, ten FROM thiet_bi WHERE id = $4
         RETURNING id, dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai, phien_ban",
    )
    .bind(id)
    .bind(&thon)
    .bind(g.ai.nguoi_id)
    .bind(g.ai.thiet_bi_id)
    .fetch_one(&mut *g.kn)
    .await?;
    let ho_so_id: i64 = r.try_get("id")?;
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(ho_so_id.to_string()),
        truoc: None::<Rong>,
        sau: Some(json!({ "thon": thon })),
        dia_ban_id: Some(id),
    })
    .await?;
    phat(g, &r, ho_so_id, "them").await?;
    ra_ho_so(g, &lap, ho_so_id, StatusCode::CREATED).await
}

/// PUT /api/v1/tiep-nhan/{id}/ma {ma, rev?, boi?} — tiep_nhan.dat_ma.
pub async fn dat_ma(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let ma = t.chu("ma", &CHU_MA);
    let ma = t.bat_buoc("ma", ma);
    let boi = t.chon("boi", &["dien_thoai", "tay"]);
    let boi = t.mac_dinh("boi", boi, "dien_thoai");
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    let sach = ma_tu_thu_muc(&ma);
    if sach.is_empty() {
        return Err(loi_422("du_lieu_sai", TN_LOI_MA, Some("ma")));
    }
    if la_xong(&h.trang_thai) {
        let cau = format!("Hồ sơ đã {} — không đổi mã ở đây được.", ten_thuong(&h.trang_thai));
        return Err(loi_409("da_chuyen", &cau));
    }
    let tt: String = sqlx::query_scalar(
        "UPDATE tn_ho_so SET ma = $2, khoa_ma = $3, ma_nguon = $4, can_kiem = false, ly_do_kiem = '',
                trang_thai = CASE WHEN trang_thai IN ('trung', 'loi_chuyen') THEN 'cho_chuyen' ELSE trang_thai END
          WHERE id = $1 RETURNING trang_thai",
    )
    .bind(id)
    .bind(&sach)
    .bind(khoa_ma_ho_so(&sach))
    .bind(boi)
    .fetch_one(&mut *g.kn)
    .await?;
    let truoc = json!({ "ma": h.ma, "trang_thai": h.trang_thai });
    nhat_ky(g, &h, "sua_ma", Some(truoc), Some(json!({ "ma": sach, "trang_thai": tt }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// PUT /api/v1/tiep-nhan/{id}/thon {thon, rev?} — tiep_nhan.doi_thon.
pub async fn doi_thon(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let thon = t.chu("thon", &CHU_THON);
    let thon = t.bat_buoc("thon", thon);
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    let thon = noi_tu(&thon);
    if !co_thon(g, h.dia_ban_id, &thon).await? {
        return Err(khong_co_thon(g, h.dia_ban_id, &thon).await?);
    }
    if la_xong(&h.trang_thai) {
        let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, h.dia_ban_id).await?.2;
        let cau = format!(
            "Hồ sơ đã {} — không đổi {} ở đây được.",
            ten_thuong(&h.trang_thai),
            loi::thon::chu_thon(cap)
        );
        return Err(loi_409("da_chuyen", &cau));
    }
    let truoc: String = sqlx::query_scalar("SELECT thon FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    sqlx::query(
        "UPDATE tn_ho_so SET thon = $2,
                trang_thai = CASE WHEN trang_thai IN ('trung', 'loi_chuyen') THEN 'cho_chuyen' ELSE trang_thai END
          WHERE id = $1",
    )
    .bind(id)
    .bind(&thon)
    .execute(&mut *g.kn)
    .await?;
    nhat_ky(g, &h, "doi_thon", Some(json!({ "thon": truoc })), Some(json!({ "thon": thon }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// POST /api/v1/tiep-nhan/{id}/hoan-tat {rev?} — lệnh của app cũ (tiep_nhan.hoan_tat).
pub async fn hoan_tat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (id, mut lap, rev) = dau_rev(g)?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    if CHO.contains(&h.trang_thai.as_str()) || h.trang_thai == "da_chuyen" {
        return ra_ho_so(g, &lap, id, StatusCode::OK).await; // gửi lại / máy chủ đã tự chuyển: không đổi gì
    }
    if h.trang_thai == "huy" {
        return Err(loi_409("khong_dang_chup", "Hồ sơ đã hủy."));
    }
    if dem_loai(g, id, "GCN").await? == 0 {
        return Err(loi_422("can_gcn", "Chưa có trang GCN — chụp bìa GCN trước khi Hoàn tất.", None));
    }
    sqlx::query(
        "UPDATE tn_ho_so SET trang_thai = 'cho_chuyen', hoan_tat_luc = now(), mo_lai = false,
                can_kiem = CASE WHEN coalesce(ma, '') = '' THEN true ELSE can_kiem END
          WHERE id = $1",
    )
    .bind(id)
    .execute(&mut *g.kn)
    .await?;
    nhat_ky(g, &h, "hoan_tat", None::<Rong>, Some(json!({ "ma": h.ma }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// POST /api/v1/tiep-nhan/{id}/mo-lai {rev?}
pub async fn mo_lai(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (id, mut lap, rev) = dau_rev(g)?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    if la_xong(&h.trang_thai) {
        let cau = format!("Hồ sơ đã {} — không mở lại được.", ten_thuong(&h.trang_thai));
        return Err(loi_409("da_chuyen", &cau));
    }
    sqlx::query("UPDATE tn_ho_so SET trang_thai = 'dang_chup', mo_lai = true WHERE id = $1")
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    nhat_ky(g, &h, "mo_lai", Some(json!({ "trang_thai": h.trang_thai })), None::<Rong>).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// DELETE /api/v1/tiep-nhan/{id} — hủy (người khác → 403, đã chuyển → 409).
pub async fn huy(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let h = match vao_viec(g, id, &mut lap, None).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    kiem_xoa(g, &h, "hủy")?;
    if h.trang_thai == "huy" {
        return ra_ho_so(g, &lap, id, StatusCode::OK).await;
    }
    if h.trang_thai == "da_chuyen" {
        return Err(loi_409("da_chuyen", "Hồ sơ đã chuyển vào OCR — không hủy được."));
    }
    sqlx::query("UPDATE tn_ho_so SET trang_thai = 'huy' WHERE id = $1")
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    nhat_ky(g, &h, "huy", Some(json!({ "trang_thai": h.trang_thai })), None::<Rong>).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/xoay {do: 90 | -90 | 180, rev?} — chỉ ghi số độ (ảnh xoay lúc xem / ghép PDF).
pub async fn xoay(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let trang_id = trang_id(g)?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let do_ = match t.so("do", -1_000_000, 1_000_000) {
        Co::Gt(v) if [90, -90, 180].contains(&v) => v,
        Co::Gt(_) => {
            t.sai("do"); // literal_error
            0
        }
        co => t.bat_buoc("do", co),
    };
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    if trang_cua(g, id, trang_id).await?.is_none() {
        return Err(khong_co(KHONG_CO_TRANG));
    }
    if la_xong(&h.trang_thai) {
        let cau = format!("Hồ sơ đã {} — không xoay trang được.", ten_thuong(&h.trang_thai));
        return Err(loi_409("khong_dang_chup", &cau));
    }
    let truoc: i32 = sqlx::query_scalar("SELECT xoay FROM tn_trang WHERE id = $1")
        .bind(trang_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let sau: i32 = sqlx::query_scalar("UPDATE tn_trang SET xoay = ((xoay + $2) % 360 + 360) % 360 WHERE id = $1 RETURNING xoay")
        .bind(trang_id)
        .bind(i32::try_from(do_).map_err(|_| Loi::Nhuong("độ xoay"))?)
        .fetch_one(&mut *g.kn)
        .await?;
    let truoc = json!({ "trang": trang_id, "xoay": truoc });
    nhat_ky(g, &h, "xoay_trang", Some(truoc), Some(json!({ "trang": trang_id, "xoay": sau }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

pub(super) fn trang_id(g: &Ghi<'_>) -> Kq<i64> {
    g.so.get(1).copied().ok_or(Loi::Nhuong("thiếu id trang"))
}

/// tiep_nhan._phai_sua_duoc
pub(super) fn phai_sua_duoc(h: &Hs) -> Kq<()> {
    phai_sua_duoc_viec(h, "sửa trang")
}

/// tiep_nhan._phai_sua_duoc(h, viec)
pub(super) fn phai_sua_duoc_viec(h: &Hs, viec: &str) -> Kq<()> {
    if la_xong(&h.trang_thai) {
        let them = if h.trang_thai == "da_chuyen" {
            " (Thu hồi trước)."
        } else {
            "."
        };
        let cau = format!("Hồ sơ đã {} — không {viec} được{them}", ten_thuong(&h.trang_thai));
        return Err(loi_409("khong_sua_duoc", &cau));
    }
    Ok(())
}

/// tiep_nhan._danh_so: stt 1..n liên tục cho các trang còn lại của loại đó.
pub(super) async fn danh_so(g: &mut Ghi<'_>, ho_so_id: i64, loai: &str) -> Kq<()> {
    sqlx::query(
        "UPDATE tn_trang t SET stt = x.so FROM (
             SELECT id, row_number() OVER (ORDER BY stt, id) AS so FROM tn_trang WHERE ho_so_id = $1 AND loai = $2) x
          WHERE t.id = x.id AND t.stt <> x.so",
    )
    .bind(ho_so_id)
    .bind(loai)
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

/// tiep_nhan._xep_lai: (id, loại, stt) mới cho MỌI trang; hồ sơ đã Hoàn tất phải còn trang GCN.
async fn xep_lai(g: &mut Ghi<'_>, h: &Hs, moi: &[Tr]) -> Kq<()> {
    if CHO.contains(&h.trang_thai.as_str()) && !moi.iter().any(|t| t.loai == "GCN") {
        return Err(loi_422("can_gcn", "Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.", None));
    }
    for t in moi {
        sqlx::query("UPDATE tn_trang SET loai = $2, stt = $3 WHERE id = $1 AND (loai <> $2 OR stt <> $3)")
            .bind(t.id)
            .bind(&t.loai)
            .bind(t.stt)
            .execute(&mut *g.kn)
            .await?;
    }
    Ok(())
}

/// POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/sua {viec: doi_loai | len | xuong, rev?} — tiep_nhan.sua_trang.
pub async fn sua_trang(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let trang_id = trang_id(g)?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let viec = t.chon("viec", &["doi_loai", "len", "xuong"]);
    let viec = t.bat_buoc("viec", viec);
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    phai_sua_duoc(&h)?;
    let Some(tr) = trang_cua(g, id, trang_id).await? else {
        return Err(khong_co("Trang này không còn trong hồ sơ — tải lại."));
    };
    let tat_ca = cac_trang(g, id).await?;
    let mut moi = tat_ca.clone();
    let cung: Vec<&Tr> = tat_ca.iter().filter(|x| x.loai == tr.loai).collect();
    let dat = |moi: &mut Vec<Tr>, id: i64, loai: &str, stt: i32| {
        if let Some(x) = moi.iter_mut().find(|x| x.id == id) {
            (x.loai, x.stt) = (loai.to_string(), stt);
        }
    };
    if viec == "doi_loai" {
        let khac = if tr.loai == "GCN" { "GT" } else { "GCN" };
        for (i, x) in cung.iter().filter(|x| x.id != tr.id).enumerate() {
            dat(&mut moi, x.id, &tr.loai, i32::try_from(i + 1).map_err(|_| Loi::Nhuong("số trang"))?);
        }
        let so_khac = tat_ca.iter().filter(|x| x.loai == khac).count();
        dat(
            &mut moi,
            tr.id,
            khac,
            i32::try_from(so_khac + 1).map_err(|_| Loi::Nhuong("số trang"))?,
        );
    } else {
        let i = cung
            .iter()
            .position(|x| x.id == tr.id)
            .ok_or(Loi::Nhuong("trang không có trong nhóm"))?;
        let j = if viec == "len" { i.checked_sub(1) } else { Some(i + 1) };
        let Some(ben) = j.and_then(|j| cung.get(j)) else {
            let cho = if viec == "len" { "đầu" } else { "cuối" };
            return Err(loi_409("het_cho", &format!("Trang này đã ở {cho} nhóm {}.", tr.loai)));
        };
        let (ben_id, ben_stt) = (ben.id, ben.stt);
        dat(&mut moi, tr.id, &tr.loai, ben_stt);
        dat(&mut moi, ben_id, &tr.loai, tr.stt);
    }
    let bia = hinh_bia(g, id).await?;
    xep_lai(g, &h, &moi).await?;
    let doi_bia = sau_doi_bia(g, id, &bia).await?;
    // trước nhật ký / sự kiện: nhường sau khi đã thêm dòng thì bộ đếm id của bản Rust lệch bản Python
    nhuong_neu_doc_bia(g, id, doi_bia).await?;
    nhat_ky(g, &h, "sua_trang", None::<Rong>, Some(json!({ "viec": viec, "trang": trang_id }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// POST /api/v1/tiep-nhan/{id}/doi-nhom {rev?}: mọi trang GCN thành GT và ngược lại, giữ thứ tự.
pub async fn doi_nhom(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (id, mut lap, rev) = dau_rev(g)?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    phai_sua_duoc(&h)?;
    let tat_ca = cac_trang(g, id).await?;
    if tat_ca.is_empty() {
        return Err(loi_409("chua_co_trang", "Hồ sơ chưa có trang nào."));
    }
    let bia = hinh_bia(g, id).await?;
    let moi: Vec<Tr> = tat_ca
        .into_iter()
        .map(|t| Tr {
            loai: if t.loai == "GCN" { "GT" } else { "GCN" }.to_string(),
            ..t
        })
        .collect();
    xep_lai(g, &h, &moi).await?;
    let doi_bia = sau_doi_bia(g, id, &bia).await?;
    // trước nhật ký / sự kiện: nhường sau khi đã thêm dòng thì bộ đếm id của bản Rust lệch bản Python
    nhuong_neu_doc_bia(g, id, doi_bia).await?;
    nhat_ky(g, &h, "doi_nhom", None::<Rong>, None::<Rong>).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// DELETE /api/v1/tiep-nhan/{id}/trang/{trang_id} → {rev, ho_so}. Không Idempotency-Key, không `rev` (như bản Python).
pub async fn xoa_trang(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let trang_id = trang_id(g)?;
    let h = ho_so_sua(g, id, true).await?;
    let Some(tr) = trang_cua(g, id, trang_id).await? else {
        return Err(khong_co(KHONG_CO_TRANG));
    };
    if h.trang_thai == "da_chuyen" {
        return Err(Loi::Nhuong("xóa trang hồ sơ đã chuyển: bản Python tự thu hồi"));
    }
    if la_xong(&h.trang_thai) {
        let cau = format!("Hồ sơ đã {} — không xóa trang được.", ten_thuong(&h.trang_thai));
        return Err(loi_409("khong_dang_chup", &cau));
    }
    if h.trang_thai != "dang_chup" && tr.loai == "GCN" && dem_loai(g, id, "GCN").await? <= 1 {
        return Err(loi_422("can_gcn", "Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.", None));
    }
    let bia = hinh_bia(g, id).await?;
    sqlx::query("DELETE FROM tn_trang WHERE id = $1")
        .bind(trang_id)
        .execute(&mut *g.kn)
        .await?;
    danh_so(g, id, &tr.loai).await?;
    let doi_bia = sau_doi_bia(g, id, &bia).await?;
    // trước nhật ký / sự kiện: nhường sau khi đã thêm dòng thì bộ đếm id của bản Rust lệch bản Python
    nhuong_neu_doc_bia(g, id, doi_bia).await?;
    let truoc = json!({ "trang": tr.id, "loai": tr.loai, "stt": tr.stt });
    nhat_ky(g, &h, "xoa_trang", Some(truoc), None::<Rong>).await?;
    sua_va_phat(g, id, "sua").await?;
    #[derive(Serialize)]
    struct Ra {
        rev: i32,
        ho_so: Box<RawValue>,
    }
    let rev: i32 = sqlx::query_scalar("SELECT phien_ban FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let ho_so = json_mot(g.kn, &g.ai, id, true).await?;
    tra(StatusCode::OK, &Ra { rev, ho_so })
}

/// POST /api/v1/tiep-nhan/{id}/gt-tu/{nguon_id} {rev?}: chép trang GT của hồ sơ nguồn (cùng tệp trong kho) — tiep_nhan.chep_gt.
pub async fn gt_tu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (id, mut lap, rev) = dau_rev(g)?;
    let nguon_id = trang_id(g)?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    let co_gt = dem_loai(g, id, "GT").await?;
    if co_gt > 0 && h.gt_chep_tu == Some(nguon_id) {
        return ra_ho_so(g, &lap, id, StatusCode::OK).await; // gửi lại cùng nguồn (mất mạng): không chép lần hai
    }
    // tiep_nhan._mo_cho_dien_thoai
    match h.trang_thai.as_str() {
        "huy" => return Err(loi_409("khong_dang_chup", "Hồ sơ đã hủy — chụp hồ sơ mới.")),
        "da_chuyen" => return Err(Loi::Nhuong("lấy GT cho hồ sơ đã chuyển: bản Python tự thu hồi")),
        "dang_chup" => {}
        _ => {
            sqlx::query("UPDATE tn_ho_so SET trang_thai = 'dang_chup' WHERE id = $1")
                .bind(id)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    if co_gt > 0 {
        let cau = "Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác.";
        return Err(loi_409("da_co_gt", cau));
    }
    if nguon_id == id {
        return Err(loi_409("nguon_sai", "Chọn một hồ sơ khác để lấy GT."));
    }
    let nguon = sqlx::query("SELECT dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai FROM tn_ho_so WHERE id = $1")
        .bind(nguon_id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(nguon) = nguon else {
        return Err(loi_409("nguon_sai", "Chỉ dùng được GT của hồ sơ cùng địa bàn."));
    };
    if nguon.try_get::<i64, _>("dia_ban_id")? != h.dia_ban_id {
        return Err(loi_409("nguon_sai", "Chỉ dùng được GT của hồ sơ cùng địa bàn."));
    }
    if nguon.try_get::<String, _>("ngay")? != h.ngay {
        return Err(loi_409("nguon_sai", "Chỉ dùng được GT của hồ sơ chụp cùng ngày."));
    }
    if nguon.try_get::<String, _>("trang_thai")? == "huy" {
        return Err(loi_409("nguon_sai", "Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác."));
    }
    let cac: Vec<i64> = cac_trang(g, nguon_id)
        .await?
        .into_iter()
        .filter(|t| t.loai == "GT")
        .map(|t| t.id)
        .collect();
    if cac.is_empty() {
        return Err(loi_409("nguon_sai", "Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác."));
    }
    for (i, tid) in cac.iter().enumerate() {
        sqlx::query(
            "INSERT INTO tn_trang (ho_so_id, loai, stt, tep_id, rong, cao, xoay, canh_bao)
             SELECT $1, 'GT', $2, tep_id, rong, cao, xoay, canh_bao FROM tn_trang WHERE id = $3",
        )
        .bind(id)
        .bind(i32::try_from(i + 1).map_err(|_| Loi::Nhuong("số trang"))?)
        .bind(tid)
        .execute(&mut *g.kn)
        .await?;
    }
    sqlx::query("UPDATE tn_ho_so SET gt_chep_tu = $2 WHERE id = $1")
        .bind(id)
        .bind(nguon_id)
        .execute(&mut *g.kn)
        .await?;
    nhat_ky(
        g,
        &h,
        "chep_gt",
        None::<Rong>,
        Some(json!({ "nguon": nguon_id, "so_trang": cac.len() })),
    )
    .await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}
