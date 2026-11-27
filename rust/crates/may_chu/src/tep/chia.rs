//! GET /api/v1/tai-zip-chia/{vé} (routers/ra_soat_chia_gop.tai_zip_bang_ve): ZIP của một phần Chia phiên — không đăng nhập, vé là quyền
//! (quyền SỬA + cờ khóa kiểm lại mỗi lần dùng). Gói đã dựng một lần lúc cấp vé (bảng xlsx bản Python dựng, giữ trong vé dạng base64)
//! nên bản Rust phát lại đúng từng byte mà không dựng xlsx; phần của lần chia đọc lại như `_phan_cua_lan_chia` (chia.json trong cây tệp
//! của địa bàn). Cấp vé / dựng gói (`…/chia-gop/{mã}/ve-tai`, `…/zip`) vẫn ở Python.
//!
//! Nhường Python: chưa đặt kho tệp, chia.json không có trên đĩa (Drive) hay JSON / vé dạng lạ, tệp của gói không có trên đĩa.

use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};

use super::goi_zip::GoiZip;
use super::ho_so::{NhatKyTai, tra_goi};
use super::kho::{goc, mo};
use super::{TraTep, YeuCau};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};

/// routers/ra_soat_chia_gop.LOAI_VE
const LOAI_VE: &str = "zip_chia";
const CAU_VE_HET_HAN: &str = "Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang, bấm Tải ZIP để lấy liên kết mới.";
const CAU_VE_TU_CHOI: &str = "Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền sửa) — bấm Tải ZIP lại.";
/// ui/core/chia_gop_ra_soat.THU_MUC / TEP_GOC / TEP_CHIA
const THU_MUC: &str = "chia";
const TEP_GOC: &str = "goc.xlsx";
const TEP_CHIA: &str = "chia.json";
const LA: Loi = Loi::Nhuong("lần chia / vé dạng lạ");

/// chia_gop.cac_lan_chia + routers/ra_soat_chia_gop._phan_cua_lan_chia → (mã lần chia, tên phần, tên file ZIP của phần).
async fn phan_cua_lan_chia(
    kn: &mut PgConnection,
    kho: &std::path::Path,
    dia_ban_id: i64,
    ma_po: &str,
    ma_chia: &str,
    phan: &str,
) -> Kq<(String, String, String)> {
    let tien_to = format!("dot/{ma_po}/{THU_MUC}/");
    let ds = sqlx::query(
        "SELECT d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id
          WHERE d.dia_ban_id = $1 AND left(d.duong, char_length($2)) = $2",
    )
    .bind(dia_ban_id)
    .bind(&tien_to)
    .fetch_all(&mut *kn)
    .await?;
    let mut tep: Vec<(String, String)> = ds
        .iter()
        .map(|r| Ok((r.try_get("duong")?, r.try_get("sha256")?)))
        .collect::<Kq<_>>()?;
    tep.sort_by(|a, b| b.0.cmp(&a.0));
    let mut lan: Vec<(J, bool)> = Vec::new();
    for (duong, sha) in &tep {
        let Some(thu_muc) = duong.strip_suffix(TEP_CHIA).filter(|t| t.ends_with('/')) else {
            continue;
        };
        let mut f = mo(kho, sha)?; // không có trên đĩa: Python tải về từ Drive → nhường
        let mut b = Vec::new();
        std::io::Read::read_to_end(&mut f, &mut b).map_err(|_| Loi::Nhuong("không đọc được chia.json"))?;
        let Ok(chu) = String::from_utf8(b) else { continue }; // bản Python bỏ lần chia đọc không được
        let c = J::doc(&chu)?;
        if !c.la_dict() {
            return Err(LA);
        }
        let co_goc = tep.iter().any(|(d, _)| d == &format!("{thu_muc}{TEP_GOC}"));
        lan.push((c, co_goc));
    }
    let phan = loi::py::cat(&loi::py::nfc(phan)).to_string();
    let mut tim = None;
    for (c, co_goc) in &lan {
        if !c.co("id") {
            return Err(LA); // c['id']: KeyError ở bản Python
        }
        if c.lay("id").chu() == Some(ma_chia) {
            tim = Some((c, *co_goc));
            break;
        }
    }
    let khong_con = || khong_co("Phần này của lần chia không còn — chia lại.");
    let Some((c, co_goc)) = tim else { return Err(khong_con()) };
    let nguoi = match c.lay("nguoi") {
        J::Ds(ds) => ds.as_slice(),
        _ if !c.co("nguoi") => &[],
        _ => return Err(LA),
    };
    let mut ng = None;
    for n in nguoi {
        if !n.la_dict() {
            return Err(LA);
        }
        if n.lay("ten").chu() == Some(phan.as_str()) {
            ng = Some(n);
            break;
        }
    }
    let Some(ng) = ng else { return Err(khong_con()) };
    if !co_goc {
        return Err(khong_con());
    }
    let zip = match ng.lay("zip") {
        v if !v.dung() => format!("{ma_po}.zip"),
        J::Chu(s) => s.clone(),
        _ => return Err(LA),
    };
    Ok((ma_chia.to_string(), phan, zip))
}

/// GET /api/v1/tai-zip-chia/{vé}
pub async fn tai_bang_ve(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let ve = yc.phan(0)?;
    let bam: String = Sha256::digest(ve.as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    let mut gd = yc.app.be.begin().await?;
    let v: Option<String> =
        sqlx::query_scalar("SELECT du_lieu::text FROM ve_tai WHERE bam = $1 AND loai = $2 AND het_han_luc >= clock_timestamp()")
            .bind(&bam)
            .bind(LOAI_VE)
            .fetch_optional(&mut *gd)
            .await?;
    let Some(v) = v else { return Err(khong_co(CAU_VE_HET_HAN)) };
    let v = J::doc(&v)?;
    let so = |k: &str| match v.lay(k) {
        J::So(s) => s.parse::<i64>().map_err(|_| LA),
        _ => Err(LA),
    };
    let (po_id, nguoi_id) = (so("phien_ocr_id")?, so("nguoi_id")?);
    let po = sqlx::query("SELECT dia_ban_id, ma FROM phien_ocr WHERE id = $1")
        .bind(po_id)
        .fetch_optional(&mut *gd)
        .await?;
    let nd = sqlx::query("SELECT vai, khoa FROM nguoi_dung WHERE id = $1")
        .bind(nguoi_id)
        .fetch_optional(&mut *gd)
        .await?;
    let tu_choi = || khong_co(CAU_VE_TU_CHOI);
    let (Some(po), Some(nd)) = (po, nd) else { return Err(tu_choi()) };
    let (dia_ban_id, ma_po): (i64, String) = (po.try_get("dia_ban_id")?, po.try_get("ma")?);
    if nd.try_get::<bool, _>("khoa")? {
        return Err(tu_choi());
    }
    // _con_quyen_sua
    if nd.try_get::<String, _>("vai")? != "admin" {
        let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
            .bind(nguoi_id)
            .bind(dia_ban_id)
            .fetch_optional(&mut *gd)
            .await?;
        if vai.as_deref() != Some("sua") {
            return Err(tu_choi());
        }
    }
    let kho = goc(yc)?;
    let (J::Chu(ma_chia), J::Chu(phan)) = (v.lay("ma_chia"), v.lay("phan")) else {
        return Err(LA);
    };
    let (lan_id, ten_phan, zip) = phan_cua_lan_chia(&mut gd, &kho, dia_ban_id, &ma_po, ma_chia, phan).await?;
    let goi = GoiZip::tu_json(v.lay("goi"))?;
    // v.get('thieu') or [] — danh sách, lấy 50 mục đầu
    let thieu: Vec<serde_json::Value> = match v.lay("thieu") {
        x if !x.dung() => Vec::new(),
        J::Ds(ds) => ds
            .iter()
            .take(50)
            .map(|x| serde_json::from_str(&x.dumps()?).map_err(|_| LA))
            .collect::<Kq<_>>()?,
        _ => return Err(LA),
    };
    let mut sau = serde_json::Map::new();
    sau.insert("phien".into(), ma_po.into());
    sau.insert("lan_chia".into(), lan_id.clone().into());
    sau.insert("phan".into(), ten_phan.clone().into());
    sau.insert("so_tep".into(), goi.so_tep().into());
    sau.insert("thieu_tep".into(), thieu.into());
    let nk = NhatKyTai {
        dia_ban_id,
        doi_tuong: "ra_soat_bang",
        doi_tuong_id: po_id.to_string(),
        nguoi_id,
        khop: Some((lan_id, ten_phan)),
        sau,
    };
    tra_goi(yc, gd, nk, &zip, goi).await
}
