//! routers/ra_soat.py — tuyến ghi của trang Rà soát OCR: lưu một dòng (PATCH /ra-soat-dong/{id}), thêm dòng chép (POST …/chep), xóa dòng
//! (DELETE), ai đang làm hồ sơ nào (PUT / DELETE /dia-ban/{id}/dang-lam). Quy tắc ô của `loi::ui_core::ra_soat` (gia_tri_form,
//! tinh_thay_doi, dong_chep, ly_do_khong_xoa, dong_json); hẹn ghi sổ nền (so_nen.hen → bảng `viec`) và 423 khi phiên đang Ép chạy lại như
//! bản Python. Đọc dòng / câu sổ nền dùng chung với tuyến đọc: `tuyen/ra_soat_dong.rs`.
//!
//! Giá trị `V` chỉ sống trong các hàm đồng bộ (`tinh_*`): kết quả của chúng là chữ JSON và chữ SQL, gửi được qua điểm chờ.

use std::borrow::Cow;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::py;
use loi::quy_tac::la_dong_ddk;
use loi::ui_core::o;
use loi::ui_core::ra_soat as rs;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;

use super::than::{CHU_TU_DO, Chu, Than};
use super::{Ghi, NhatKy, Rong, TraLoi, du_lieu_doi};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ra_soat_dong::{self as rd, BanGhi, DOI_TUONG, J, KHONG_COT, PhienOcr, STATUS_CHUA, STATUSES, tho};

const KHONG_CO_DONG: &str = "Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.";
const NHUONG: Loi = Loi::Nhuong("dòng rà soát dạng lạ");
const CHU_TAB: Chu = Chu {
    it: 1,
    nhieu: 64,
    mau: None,
};
const CHU_200: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};
/// dang_lam.HET_HAN (giây)
const HET_HAN_DANG_LAM: i64 = 90;

/// Thân PATCH / POST chep (routers/ra_soat.Luu).
pub(super) struct Luu {
    pub phien_ban: i64,
    form: Vec<(String, String)>,
    pub trang_thai: String,
    ghi_chu: String,
}

fn doc_luu(g: &Ghi<'_>) -> Kq<Luu> {
    let mut t = g.than()?;
    let pb = t.so("phien_ban", i64::MIN, i64::MAX);
    let phien_ban = t.bat_buoc("phien_ban", pb);
    let f = t.tu_dien_chu("form", 0);
    let form = t.mac_dinh("form", f, Vec::new());
    let tt = t.chu("trang_thai", &CHU_TU_DO);
    let trang_thai = t.bat_buoc("trang_thai", tt);
    let gc = t.chu("ghi_chu", &CHU_TU_DO);
    let ghi_chu = t.mac_dinh("ghi_chu", gc, String::new());
    t.xong()?;
    Ok(Luu {
        phien_ban,
        form,
        trang_thai,
        ghi_chu,
    })
}

fn loi_422(cau: &str, truong: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// Lỗi chủ động mà thân giữ thứ tự khóa của bản Python (`hien_tai` là một dòng): trả lời rồi rollback.
fn loi_co_dong(status: StatusCode, cau: &str, ma: &str, hien_tai: &RawValue) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Than<'a> {
        loi: &'a str,
        ma: &'a str,
        hien_tai: &'a RawValue,
    }
    let than = serde_json::to_vec(&Than { loi: cau, ma, hien_tai }).map_err(|_| NHUONG)?;
    Ok(tra_tho(status, than, true))
}

/// Trả lời đã viết sẵn thân; `huy`: lỗi chủ động — trả lời rồi rollback.
pub(super) fn tra_tho(status: StatusCode, than: Vec<u8>, huy: bool) -> TraLoi {
    TraLoi {
        status,
        than,
        phat_lai: false,
        huy,
        sau: None,
    }
}

/// Bản ghi `bg` như vừa đọc lại cùng các dòng của hồ sơ (identity map của SQLAlchemy: câu đọc cung_ho_so làm mới cả `bg`).
pub(super) fn hien<'a>(bg: &'a BanGhi, cung: &'a [BanGhi]) -> &'a BanGhi {
    cung.iter().find(|x| x.id == bg.id).unwrap_or(bg)
}

/// RS.ra_dong(bg, cung) ra chữ JSON kèm `la_dong_don` của dòng.
pub(super) fn ra_dong_va_don(bg: &BanGhi, cung: &[BanGhi]) -> Kq<(Box<RawValue>, bool)> {
    let t = tokio::task::block_in_place(|| rd::ra_dong(bg, &rd::cac_dong(cung)?))?;
    let don = matches!(t.lay("la_dong_don"), Some(V::Dung(true)));
    Ok((tho(rd::chu_json(&V::Tu(t))?)?, don))
}

/// routers/ra_soat._du_lieu_su_kien
#[derive(Serialize)]
pub(super) struct SuKien<'a> {
    phien_ocr_id: i64,
    bang: &'a str,
    id: i64,
    ma_dong: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    dong: Option<&'a RawValue>,
}

impl<'a> SuKien<'a> {
    pub(super) fn moi(bg: &'a BanGhi, dong: Option<&'a RawValue>) -> Self {
        SuKien {
            phien_ocr_id: bg.phien_ocr_id,
            bang: &bg.bang,
            id: bg.id,
            ma_dong: &bg.ma_dong,
            dong,
        }
    }
}

// ------------------------------------------------------------------------------------------------------------ đầu mỗi tuyến
/// routers/ra_soat._dong + kiem_quyen(sua) + may_tho.chan_khi_ep_chay_lai → (bản ghi, phiên) hoặc trả lời 423.
pub(super) async fn dong_duoc_sua(g: &mut Ghi<'_>, id: i64) -> Kq<Result<(BanGhi, PhienOcr), TraLoi>> {
    let Some(bg) = rd::mot(&mut *g.kn, id).await? else {
        return Err(khong_co(KHONG_CO_DONG));
    };
    let po = rd::phien_ocr(&mut *g.kn, bg.phien_ocr_id).await?.ok_or(NHUONG)?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    if let Some(tl) = chan_ep_chay_lai(g, &po, &bg.bang).await? {
        return Ok(Err(tl));
    }
    Ok(Ok((bg, po)))
}

/// may_tho.chan_khi_ep_chay_lai: phiên đang có việc OCR Ép chạy lại → 423 (rollback).
pub(super) async fn chan_ep_chay_lai(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str) -> Kq<Option<TraLoi>> {
    let Some(v) = rd::ep_chay_lai(&mut *g.kn, po, bang).await? else {
        return Ok(None);
    };
    // viec.tham_so là chữ JSONB (`{"ghi_de": true}`): viết gọn như JSONResponse của bản Python
    let than = rd::than_423(&mut *g.kn, &v).await?;
    let than = super::than_gon(std::str::from_utf8(&than).map_err(|_| Loi::Nhuong("thân 423 không phải UTF-8"))?)?;
    Ok(Some(tra_tho(StatusCode::LOCKED, than.into_bytes(), true)))
}

pub(super) async fn ma_xa(g: &mut Ghi<'_>, dia_ban_id: i64) -> Kq<String> {
    Ok(sqlx::query_scalar("SELECT coalesce(ma_xa, '') FROM dia_ban WHERE id = $1")
        .bind(dia_ban_id)
        .fetch_one(&mut *g.kn)
        .await?)
}

// ------------------------------------------------------------------------------------------------------------ tính (đồng bộ)
/// routers/ra_soat._thay_doi: form thô → (dòng gốc, giá trị sau đổi kiểu, thay đổi so với bản ghi). Sai → 422.
fn thay_doi(bg: &BanGhi, vao: &Luu, ma_xa: &str) -> Kq<(Tu, Tu, Tu)> {
    if !STATUSES.contains(&vao.trang_thai.as_str()) {
        return Err(loi_422(
            &format!("Trạng thái phải là một trong {}.", STATUSES.join(", ")),
            "trang_thai",
        ));
    }
    let goc = rd::dong(bg)?;
    let form = Tu(vao.form.iter().map(|(k, v)| (Cow::Owned(k.clone()), V::from(v.as_str()))).collect());
    let (vals, loi_so) = match rs::gia_tri_form(&form, &goc, la_dong_ddk(&goc)?, ma_xa)? {
        Ok(x) => x,
        Err(e) => return Err(loi_422(&e.cau, e.truong)),
    };
    if !loi_so.is_empty() {
        let cau = format!(
            "Chưa lưu — ô diện tích sai: {}. Sửa lại rồi Lưu (các ô đã gõ còn trên form).",
            loi_so.join("; ")
        );
        return Err(loi_422(&cau, "form"));
    }
    let ghi_chu = py::cat(&py::nfc(&vao.ghi_chu)).to_string();
    let doi = rs::tinh_thay_doi(&goc, &vals, &V::from(vao.trang_thai.as_str()), &V::from(ghi_chu))?;
    Ok((goc, vals, doi))
}

/// Lệnh ghi một dòng (routers/ra_soat._ghi_thay_doi, phần không đụng CSDL): cột sẽ đặt + trước / sau cho nhật ký, dạng chữ.
pub(super) struct GhiDong {
    trang_thai: Option<String>,
    ghi_chu: Option<String>,
    may: Option<String>,
    gia_tri: String,
    truoc: String,
    sau: String,
}

/// `vang_lai` (khôi phục): cột trước lần sửa thuộc nhóm "bảng không có" — ô trống lại thì lại vắng.
pub(super) fn ke_hoach_ghi(bg: &BanGhi, doi: &Tu, vang_lai: &[String]) -> Kq<GhiDong> {
    let J::Tu(_) = &bg.gia_tri else { return Err(NHUONG) };
    let V::Tu(mut gia_tri) = bg.gia_tri.v() else { return Err(NHUONG) };
    let (mut truoc, mut sau) = (Tu::default(), Tu::default());
    truoc.dat("ma_dong", bg.ma_dong.as_str());
    let (mut trang_thai, mut ghi_chu) = (None, None);
    for (k, v) in &doi.0 {
        match k.as_ref() {
            "_trang_thai" => {
                truoc.dat("trang_thai", bg.trang_thai.as_str());
                sau.dat("trang_thai", v.clone());
                trang_thai = Some(v.str()?);
            }
            "_ghi_chu" => {
                truoc.dat("ghi_chu", bg.ghi_chu.as_str());
                sau.dat("ghi_chu", v.clone());
                ghi_chu = Some(v.str()?);
            }
            k => {
                let moi = rd::ma_hoa(v)?;
                o::dat(&mut truoc, k, gia_tri.lay(k).cloned().unwrap_or(V::Rong));
                o::dat(&mut sau, k, moi.clone().unwrap_or(V::Rong));
                match moi {
                    None => gia_tri.0.retain(|(x, _)| x != k),
                    Some(m) => o::dat(&mut gia_tri, k, m),
                }
            }
        }
    }
    let cu: Vec<&str> = bg.khong_cot()?;
    let co = |c: &str| gia_tri.lay(c).is_some();
    let mut vang: Vec<&str> = cu.iter().copied().filter(|c| !co(c)).collect();
    if vang_lai.iter().any(|c| !vang.contains(&c.as_str())) {
        vang = rs::DATA_COLUMNS
            .iter()
            .map(|x| x.0)
            .filter(|c| vang.contains(c) || (vang_lai.iter().any(|x| x == c) && !co(c)))
            .collect();
    }
    let may = if vang == cu {
        None
    } else {
        let V::Tu(mut m) = bg.may.v() else { return Err(NHUONG) };
        m.0.retain(|(k, _)| k != KHONG_COT);
        if !vang.is_empty() {
            m.0.push((KHONG_COT.into(), o::ds_chu(vang.iter().copied())));
        }
        Some(rd::chu_json(&V::Tu(m))?)
    };
    Ok(GhiDong {
        trang_thai,
        ghi_chu,
        may,
        gia_tri: rd::chu_json(&V::Tu(gia_tri))?,
        truoc: rd::chu_json(&V::Tu(truoc))?,
        sau: rd::chu_json(&V::Tu(sau))?,
    })
}

/// Lưu: lệnh ghi (None = không có gì đổi) và phần câu "— C thành …" khi C đổi.
fn tinh_luu(bg: &BanGhi, vao: &Luu, ma_xa: &str) -> Kq<Option<(GhiDong, Option<String>)>> {
    tokio::task::block_in_place(|| {
        let (_, _, doi) = thay_doi(bg, vao, ma_xa)?;
        if doi.0.is_empty() {
            return Ok(None);
        }
        let c = match doi.lay("C") {
            None => None,
            Some(v) if v.co() => Some(v.str()?),
            Some(_) => Some("(trống: thiếu tờ / thửa)".to_string()),
        };
        Ok(Some((ke_hoach_ghi(bg, &doi, &[])?, c)))
    })
}

// ------------------------------------------------------------------------------------------------------------ ghi
/// routers/ra_soat._ghi_thay_doi: đúng phiên bản app đã đọc (lệch → 409 kèm bản mới), khóa lạc quan (dong_bo.cap_nhat), nhật ký → bản ghi mới.
pub(super) async fn ghi_thay_doi(
    g: &mut Ghi<'_>,
    bg: &BanGhi,
    po: &PhienOcr,
    phien_ban_doc: i64,
    kh: GhiDong,
) -> Kq<Result<BanGhi, TraLoi>> {
    if phien_ban_doc != i64::from(bg.phien_ban) {
        let cung = rd::cung_ho_so(&mut *g.kn, bg, false).await?;
        let (dong, _) = ra_dong_va_don(hien(bg, &cung), &cung)?;
        let cau = "Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.";
        return Ok(Err(loi_co_dong(StatusCode::CONFLICT, cau, "du_lieu_doi", &dong)?));
    }
    let id: Option<i64> = sqlx::query_scalar(
        "UPDATE ra_soat_dong SET trang_thai = coalesce($3, trang_thai), ghi_chu = coalesce($4, ghi_chu),
                may = coalesce($5::jsonb, may), gia_tri = $6::jsonb, phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING id",
    )
    .bind(bg.id)
    .bind(phien_ban_doc)
    .bind(&kh.trang_thai)
    .bind(&kh.ghi_chu)
    .bind(&kh.may)
    .bind(&kh.gia_tri)
    .fetch_optional(&mut *g.kn)
    .await?;
    if id.is_none() {
        return con_khong(g, bg.id).await.map(Err);
    }
    let moi = rd::mot(&mut *g.kn, bg.id).await?.ok_or(NHUONG)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(bg.id.to_string()),
        truoc: Some(tho(kh.truoc)?),
        sau: Some(tho(kh.sau)?),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    Ok(Ok(moi))
}

/// dong_bo._con_khong: bản ghi không còn → 404; người khác vừa sửa → 409 kèm bản mới nhất.
pub(super) async fn con_khong(g: &mut Ghi<'_>, id: i64) -> Kq<TraLoi> {
    let Some(hien_tai) = rd::mot(&mut *g.kn, id).await? else {
        return Err(khong_co("Không có bản ghi này (có thể đã bị xóa)."));
    };
    let cung = rd::cung_ho_so(&mut *g.kn, &hien_tai, false).await?;
    let (dong, _) = ra_dong_va_don(hien(&hien_tai, &cung), &cung)?;
    du_lieu_doi(&dong)
}

/// so_nen.hen: hẹn ghi sổ theo dõi cho (phiên, bảng) → true khi có việc sẽ ghi (false: phiên không ghi sổ nền).
pub(super) async fn hen_so_nen(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str) -> Kq<bool> {
    if !rd::bat_so_nen(&mut *g.kn, po).await? {
        return Ok(false);
    }
    let khoa = rd::khoa_so_nen(po.id, bang);
    let v = sqlx::query(
        "SELECT id, trang_thai, jsonb_typeof(tham_so) = 'object' AS dict FROM viec
          WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam') FOR UPDATE",
    )
    .bind(po.dia_ban_id)
    .bind(&khoa)
    .fetch_optional(&mut *g.kn)
    .await?;
    match v {
        None => tao_viec_so_nen(g, po, bang, &khoa).await?,
        Some(v) if v.try_get::<String, _>("trang_thai")? == "cho" => {
            sqlx::query(
                "UPDATE viec SET khong_truoc = least(now() + make_interval(secs => $2), tao_luc + make_interval(secs => $3)) WHERE id = $1",
            )
            .bind(v.try_get::<i64, _>("id")?)
            .bind(rd::GOM_GIAY as f64)
            .bind(rd::GOM_TOI_DA as f64)
            .execute(&mut *g.kn)
            .await?;
        }
        Some(v) => {
            // lượt đang chạy đã đọc bảng trước lần lưu này: xong thì hẹn thêm một lượt
            if !v.try_get::<bool, _>("dict")? {
                return Err(NHUONG);
            }
            sqlx::query("UPDATE viec SET tham_so = tham_so || '{\"lai\": true}'::jsonb WHERE id = $1")
                .bind(v.try_get::<i64, _>("id")?)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    Ok(true)
}

/// viec.tao (một lớp savepoint như begin_nested): người khác vừa hẹn đúng lúc này (trùng khóa) thì thôi — việc của họ đọc cả lần lưu này.
async fn tao_viec_so_nen(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str, khoa: &str) -> Kq<()> {
    sqlx::query("SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
    let id = sqlx::query_scalar::<_, i64>(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, phien_ocr_id, khoa_trung, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3::jsonb, $4, $5, $6, now() + make_interval(secs => $7)) RETURNING id",
    )
    .bind(po.dia_ban_id)
    .bind(rd::LOAI_SO_NEN)
    .bind(serde_json::json!({ "bang": bang }).to_string())
    .bind(po.id)
    .bind(khoa)
    .bind(g.ai.nguoi_id)
    .bind(rd::GOM_GIAY as f64)
    .fetch_one(&mut *g.kn)
    .await;
    match id {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
            let viec = rd::viec_json(&mut *g.kn, id).await?;
            g.phat("them", "viec", id, po.dia_ban_id, &viec).await
        }
        Err(e) if super::vi_pham_rang_buoc(&e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
            let co: bool = sqlx::query_scalar(
                "SELECT EXISTS (SELECT 1 FROM viec WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam'))",
            )
            .bind(po.dia_ban_id)
            .bind(khoa)
            .fetch_one(&mut *g.kn)
            .await?;
            if co { Ok(()) } else { Err(Loi::Csdl(e)) }
        }
        Err(e) => Err(Loi::Csdl(e)),
    }
}

/// routers/ra_soat._hen_so_nen: sau một lần lưu có trạng thái Đã kiểm / Loại bỏ → (đã hẹn?, câu ghi sổ của bảng).
pub(super) async fn hen_va_cau(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str, trang_thai: &str) -> Kq<(bool, Option<String>)> {
    let da_hen = trang_thai != STATUS_CHUA && hen_so_nen(g, po, bang).await?;
    Ok((da_hen, rd::cau_so_nen(&mut *g.kn, po, bang).await?))
}

/// Trả lời của lưu / khôi phục.
#[derive(Serialize)]
pub(super) struct TraLuu<'a> {
    pub khong_doi: bool,
    pub thong_bao: &'a str,
    pub dong: &'a RawValue,
    pub so_nen: Option<String>,
    pub da_hen_so_nen: bool,
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// PATCH /api/v1/ra-soat-dong/{id}
pub async fn luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let vao = doc_luu(g)?;
    let (bg, po) = match dong_duoc_sua(g, id).await? {
        Ok(x) => x,
        Err(tl) => return Ok(tl),
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ma_xa = ma_xa(g, po.dia_ban_id).await?;
    let Some((kh, c_moi)) = tinh_luu(&bg, &vao, &ma_xa)? else {
        let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
        let (dong, _) = ra_dong_va_don(hien(&bg, &cung), &cung)?;
        let so_nen = rd::cau_so_nen(&mut *g.kn, &po, &bg.bang).await?;
        let than = TraLuu {
            khong_doi: true,
            thong_bao: "Không có gì thay đổi.",
            dong: &dong,
            so_nen,
            da_hen_so_nen: false,
        };
        return g.tra_lap(&lap, StatusCode::OK, &than).await;
    };
    let bg = match ghi_thay_doi(g, &bg, &po, vao.phien_ban, kh).await? {
        Ok(b) => b,
        Err(tl) => return Ok(tl),
    };
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
    let bg = hien(&bg, &cung).clone();
    let (dong, la_don) = ra_dong_va_don(&bg, &cung)?;
    g.phat("sua", DOI_TUONG, bg.id, po.dia_ban_id, &SuKien::moi(&bg, Some(&dong)))
        .await?;
    let mut tb = format!("Đã lưu {}", bg.ma_dong);
    if let (true, Some(c)) = (la_don, c_moi) {
        tb.push_str(&format!(" — C thành {c}"));
    }
    let (da_hen, so_nen) = hen_va_cau(g, &po, &bg.bang, &vao.trang_thai).await?;
    let than = TraLuu {
        khong_doi: false,
        thong_bao: &tb,
        dong: &dong,
        so_nen,
        da_hen_so_nen: da_hen,
    };
    g.tra_lap(&lap, StatusCode::OK, &than).await
}

/// Dòng thêm chép (phần đồng bộ của them_dong_chep).
struct DongMoi {
    ma_dong: String,
    trang_thai: String,
    ghi_chu: String,
    gia_tri: String,
    may: String,
}

fn tinh_chep(goc_bg: &BanGhi, bg: &BanGhi, vao: &Luu, ma_xa: &str, cung: &[BanGhi]) -> Kq<DongMoi> {
    tokio::task::block_in_place(|| {
        let (mut goc, vals, _) = thay_doi(goc_bg, vao, ma_xa)?;
        for (k, v) in vals.0 {
            o::dat(&mut goc, &k, v);
        }
        let chep = rs::dong_chep(&goc, &rd::cac_dong(cung)?)?;
        let mut may = Tu::default();
        may.dat("_rel", rd::REL_THEM_TAY);
        for k in ["_file_gcn", "_file_gt"] {
            if let Some(v) = chep.lay(k).filter(|v| v.co()) {
                may.dat(k, v.clone());
            }
        }
        let chu = |k: &str| o::o(&chep, k).and_then(V::str).map_err(Loi::from);
        Ok(DongMoi {
            ma_dong: rd::ma_dong_tay(&bg.ma_ho_so, cung.iter().map(|x| x.ma_dong.as_str()))?,
            trang_thai: chu("_trang_thai")?,
            ghi_chu: chu("_ghi_chu")?,
            gia_tri: rd::chu_json(&rd::gia_tri_tu_dong(&chep)?)?,
            may: rd::chu_json(&V::Tu(may))?,
        })
    })
}

/// POST /api/v1/ra-soat-dong/{id}/chep
pub async fn them_dong_chep(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        thong_bao: &'a str,
        dong: &'a RawValue,
        dong_moi: &'a RawValue,
        so_nen: Option<String>,
        da_hen_so_nen: bool,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let vao = doc_luu(g)?;
    let (goc_bg, po) = match dong_duoc_sua(g, id).await? {
        Ok(x) => x,
        Err(tl) => return Ok(tl),
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ma_xa = ma_xa(g, po.dia_ban_id).await?;
    let kh = tinh_luu(&goc_bg, &vao, &ma_xa)?;
    let da_sua = kh.is_some();
    let bg = match kh {
        Some((kh, _)) => match ghi_thay_doi(g, &goc_bg, &po, vao.phien_ban, kh).await? {
            Ok(b) => b,
            Err(tl) => return Ok(tl),
        },
        None => goc_bg.clone(),
    };
    // giữ khóa cả hồ sơ: hai người thêm cùng lúc không trùng #tay<n>
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, true).await?;
    if !cung.iter().any(|x| x.id == bg.id) {
        return Err(khong_co(KHONG_CO_DONG));
    }
    let m = tinh_chep(&goc_bg, &bg, &vao, &ma_xa, &cung)?;
    let moi_id: i64 = sqlx::query_scalar(
        "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_ho_so, ma_dong, trang_thai, ghi_chu, gia_tri, may)
         VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb) RETURNING id",
    )
    .bind(bg.phien_ocr_id)
    .bind(&bg.bang)
    .bind(&bg.ma_ho_so)
    .bind(&m.ma_dong)
    .bind(&m.trang_thai)
    .bind(&m.ghi_chu)
    .bind(&m.gia_tri)
    .bind(&m.may)
    .fetch_one(&mut *g.kn)
    .await?;
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
    let bg = hien(&bg, &cung).clone();
    let moi = cung.iter().find(|x| x.id == moi_id).cloned().ok_or(NHUONG)?;
    let (dong, _) = ra_dong_va_don(&bg, &cung)?;
    let (dong_moi, _) = ra_dong_va_don(&moi, &cung)?;
    let anh = tho(rd::chu_json(&moi.anh())?)?;
    g.nhat_ky(NhatKy::<Rong, _> {
        hanh_dong: "them",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(moi.id.to_string()),
        truoc: None,
        sau: Some(anh),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    if da_sua {
        g.phat("sua", DOI_TUONG, bg.id, po.dia_ban_id, &SuKien::moi(&bg, Some(&dong)))
            .await?;
    }
    g.phat("them", DOI_TUONG, moi.id, po.dia_ban_id, &SuKien::moi(&moi, Some(&dong_moi)))
        .await?;
    let tb = format!(
        "Đã thêm dòng {} (chép đủ các ô của {}{}) — sửa rồi Lưu",
        moi.ma_dong,
        bg.ma_dong,
        if da_sua {
            ", ô đã sửa của dòng này cũng đã lưu"
        } else {
            ""
        }
    );
    let (da_hen, so_nen) = hen_va_cau(g, &po, &bg.bang, &vao.trang_thai).await?;
    let than = Ra {
        thong_bao: &tb,
        dong: &dong,
        dong_moi: &dong_moi,
        so_nen,
        da_hen_so_nen: da_hen,
    };
    g.tra_lap(&lap, StatusCode::CREATED, &than).await
}

fn ly_do_khong_xoa(bg: &BanGhi, cung: &[BanGhi]) -> Kq<Option<String>> {
    tokio::task::block_in_place(|| Ok(rs::ly_do_khong_xoa(&rd::cac_dong(cung)?, &rd::dong(bg)?)?))
}

/// DELETE /api/v1/ra-soat-dong/{id}?phien_ban=
pub async fn xoa_dong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        ok: bool,
        id: i64,
        thong_bao: String,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = Than::rong();
    let phien_ban = g.so_truy_van("phien_ban", &mut t)?;
    t.xong()?;
    let (bg, po) = match dong_duoc_sua(g, id).await? {
        Ok(x) => x,
        Err(tl) => return Ok(tl),
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    // lý do không xóa tính trên các dòng đang giữ khóa của hồ sơ
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, true).await?;
    if let Some(ly_do) = ly_do_khong_xoa(hien(&bg, &cung), &cung)? {
        return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "khong_duoc_xoa", &ly_do, None));
    }
    let cu = sqlx::query(concat!(
        "SELECT ",
        rd::cot_ban_ghi!(),
        " FROM ra_soat_dong WHERE id = $1 AND phien_ban = $2 FOR UPDATE"
    ))
    .bind(id)
    .bind(phien_ban)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(cu) = cu.as_ref().map(BanGhi::doc).transpose()? else {
        return con_khong(g, id).await;
    };
    sqlx::query("DELETE FROM ra_soat_dong WHERE id = $1")
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    let anh = tho(rd::chu_json(&cu.anh())?)?;
    g.nhat_ky(NhatKy::<_, Rong> {
        hanh_dong: "xoa",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(anh),
        sau: None,
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    g.phat("xoa", DOI_TUONG, id, po.dia_ban_id, &SuKien::moi(&cu, None)).await?;
    let than = Ra {
        ok: true,
        id,
        thong_bao: format!("Đã xóa dòng {}", cu.ma_dong),
    };
    g.tra_lap(&lap, StatusCode::OK, &than).await
}

// ------------------------------------------------------------------------------------------------------------ ai đang làm hồ sơ nào
/// dang_lam.Muc: (tên người, id phiên OCR, mã phiên, bảng, mã hồ sơ, mã dòng).
type MucDangLam<'a> = (&'a str, i64, &'a str, &'a str, &'a str, &'a str);

/// trung_tam/dang_lam.dat: ghi (hoặc thay) dòng của tab; `muc` None = tab không mở hồ sơ nào / đã rời trang (xóa dòng). Rồi dọn dòng quá hạn
/// mà không yêu cầu nào khác đang giữ.
async fn dat_dang_lam(g: &mut Ghi<'_>, dia_ban_id: i64, tab: &str, muc: Option<MucDangLam<'_>>) -> Kq<()> {
    let nd = g.ai.nguoi_id;
    match muc {
        None => {
            sqlx::query("DELETE FROM dang_lam WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND tab = $3")
                .bind(dia_ban_id)
                .bind(nd)
                .bind(tab)
                .execute(&mut *g.kn)
                .await?;
        }
        Some((ten, phien_ocr_id, phien, bang, ma_ho_so, ma_dong)) => {
            sqlx::query(
                "INSERT INTO dang_lam (dia_ban_id, nguoi_dung_id, tab, ten, phien_ocr_id, phien, bang, ma_ho_so, ma_dong, luc)
                 VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, clock_timestamp())
                 ON CONFLICT (dia_ban_id, nguoi_dung_id, tab) DO UPDATE SET ten = excluded.ten, phien_ocr_id = excluded.phien_ocr_id,
                   phien = excluded.phien, bang = excluded.bang, ma_ho_so = excluded.ma_ho_so, ma_dong = excluded.ma_dong,
                   luc = clock_timestamp()",
            )
            .bind(dia_ban_id)
            .bind(nd)
            .bind(tab)
            .bind(ten)
            .bind(phien_ocr_id)
            .bind(phien)
            .bind(bang)
            .bind(ma_ho_so)
            .bind(ma_dong)
            .execute(&mut *g.kn)
            .await?;
        }
    }
    // dòng đang bị yêu cầu khác giữ thì bỏ qua: hai máy cùng thức dậy, mỗi bên ghi dòng mình rồi dọn dòng bên kia sẽ khóa chéo
    sqlx::query(
        "DELETE FROM dang_lam WHERE (dia_ban_id, nguoi_dung_id, tab) IN (SELECT dia_ban_id, nguoi_dung_id, tab FROM dang_lam
          WHERE dia_ban_id = $1 AND luc < clock_timestamp() - make_interval(secs => $2) FOR UPDATE SKIP LOCKED)",
    )
    .bind(dia_ban_id)
    .bind(HET_HAN_DANG_LAM as f64)
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

/// PUT /api/v1/dia-ban/{id}/dang-lam
pub async fn dang_lam(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Nguoi {
        nguoi_dung_id: i64,
        ten: String,
        phien_ocr_id: i64,
        phien: String,
        bang: String,
        ma_ho_so: String,
        ma_dong: String,
    }
    #[derive(Serialize)]
    struct Ra {
        nguoi: Vec<Nguoi>,
    }
    let id = g.id()?;
    let mut t = g.than()?;
    let tab = t.chu("tab", &CHU_TAB);
    let tab = t.bat_buoc("tab", tab);
    let phien_ocr_id = Than::hay_rong(t.so("phien_ocr_id", i64::MIN, i64::MAX)).flatten();
    let bang = t.chu("bang", &CHU_200);
    let bang = t.mac_dinh("bang", bang, String::new());
    let ma_ho_so = t.chu("ma_ho_so", &CHU_200);
    let ma_ho_so = t.mac_dinh("ma_ho_so", ma_ho_so, String::new());
    let ma_dong = t.chu("ma_dong", &CHU_200);
    let ma_dong = t.mac_dinh("ma_dong", ma_dong, String::new());
    t.xong()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, false).await?;
    let mut muc = None;
    if let (Some(po_id), false) = (phien_ocr_id, ma_ho_so.is_empty()) {
        let po = sqlx::query("SELECT id, ma FROM phien_ocr WHERE id = $1 AND dia_ban_id = $2")
            .bind(po_id)
            .bind(id)
            .fetch_optional(&mut *g.kn)
            .await?
            .ok_or_else(|| khong_co("Không có phiên OCR này ở địa bàn."))?;
        muc = Some((po.try_get::<i64, _>("id")?, po.try_get::<String, _>("ma")?));
    }
    let ten = rd::ten_nguoi(&g.ai.ho_ten, &g.ai.email);
    let muc_ref = muc
        .as_ref()
        .map(|(i, ma)| (ten.as_str(), *i, ma.as_str(), bang.as_str(), ma_ho_so.as_str(), ma_dong.as_str()));
    dat_dang_lam(g, id, &tab, muc_ref).await?;
    let ds = sqlx::query(
        "SELECT nguoi_dung_id, ten, phien_ocr_id, phien, bang, ma_ho_so, ma_dong FROM dang_lam
          WHERE dia_ban_id = $1 AND luc >= clock_timestamp() - make_interval(secs => $2) AND nguoi_dung_id <> $3",
    )
    .bind(id)
    .bind(HET_HAN_DANG_LAM as f64)
    .bind(g.ai.nguoi_id)
    .fetch_all(&mut *g.kn)
    .await?;
    let mut nguoi = ds
        .iter()
        .map(|r| {
            Ok(Nguoi {
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
                ten: r.try_get("ten")?,
                phien_ocr_id: r.try_get("phien_ocr_id")?,
                phien: r.try_get("phien")?,
                bang: r.try_get("bang")?,
                ma_ho_so: r.try_get("ma_ho_so")?,
                ma_dong: r.try_get("ma_dong")?,
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    // sorted(key=(ten.lower(), ma_ho_so)) — ổn định như sorted của Python
    nguoi.sort_by_cached_key(|n| (n.ten.to_lowercase(), n.ma_ho_so.clone()));
    super::tra(StatusCode::OK, &Ra { nguoi })
}

/// DELETE /api/v1/dia-ban/{id}/dang-lam?tab= — tab rời trang (204). Như tuyến PUT: địa bàn phải có, người gọi phải có quyền xem.
pub async fn roi_dang_lam(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = Than::rong();
    let tab = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == "tab")
        .last()
        .map(|(_, v)| v.into_owned());
    match &tab {
        Some(s) if s.contains('\0') => return Err(Loi::Nhuong("tab có NUL")),
        Some(s) if (1..=64).contains(&s.chars().count()) => {}
        _ => t.sai("tab"),
    }
    t.xong()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, false).await?;
    dat_dang_lam(g, id, tab.as_deref().unwrap_or_default(), None).await?;
    Ok(tra_tho(StatusCode::NO_CONTENT, Vec::new(), false))
}
