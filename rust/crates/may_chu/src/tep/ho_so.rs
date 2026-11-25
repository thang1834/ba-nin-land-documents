//! Gói hồ sơ GCN / GT xuất kèm báo cáo Bước 5 (routers/bao_cao.py): `GET /bao-cao/{id}/ho-so` (đăng nhập) và `GET /tai-zip-ho-so/{vé}`
//! (vé là quyền — trung_tam/ve_tai.py; quyền xem + cờ khóa kiểm lại mỗi lần dùng). Gói dựng như `_goi_ho_so` (danh sách tệp Bước 5 ghi
//! trong kho, bỏ tệp kho không còn), phát như `goi_zip.tra_loi` (200 / 206 / 416, ETag, If-Range). Mỗi lượt tải một dòng nhật ký
//! `tai_zip` (ai, IP nào) khi bắt đầu từ byte 0 hay IP chưa có dòng nào trong hạn vé (`ve_tai.luot_moi`) — commit xong mới phát.
//!
//! Nhường Python: chưa đặt kho tệp (503), danh sách / tệp của gói không có trên đĩa (Python tải về từ Drive), dấu `.drive/` của tệp đã
//! rời bộ đệm, JSON danh sách / vé dạng lạ, header Range / If-Range / X-Forwarded-For không phải ASCII hay lặp.

use std::path::Path;

use hyper::StatusCode;
use hyper::header::{self, HeaderValue};
use sha2::{Digest, Sha256};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::bao_cao::{commit, giao_dich};
use super::goi_zip::{GoiZip, Nguon, chon_khoang};
use super::kho::goc;
use super::{Than, TraTep, YeuCau, gt, quote};
use crate::TuIp;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::xac_thuc::kiem_quyen;

/// routers/bao_cao.HAN_VE_GIAY
pub(crate) const HAN_VE_GIAY: i64 = 12 * 3600;
/// routers/bao_cao.LOAI_VE
pub(crate) const LOAI_VE: &str = "ho_so";
const CAU_VE_HET_HAN: &str =
    "Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang Rà soát OCR, bấm nút Hồ sơ để lấy liên kết mới.";
const CAU_VE_TU_CHOI: &str =
    "Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền xem địa bàn) — bấm nút Hồ sơ lại.";

/// Báo cáo cần cho gói: địa bàn, tên, lúc xuất (isoformat giờ Việt Nam không múi), kiem.
pub(crate) struct BaoCao {
    pub dia_ban_id: i64,
    pub ten: String,
    luc: String,
    kiem: String,
}

/// phien.get(M.BaoCao, id)
pub(crate) async fn doc_bao_cao(kn: &mut PgConnection, id: i64) -> Kq<Option<BaoCao>> {
    let r = sqlx::query(
        "SELECT dia_ban_id, ten, to_char(tao_luc AT TIME ZONE interval '7 hours', 'YYYY-MM-DD\"T\"HH24:MI:SS.US') AS luc, kiem::text AS kiem
           FROM bao_cao WHERE id = $1",
    )
    .bind(id)
    .fetch_optional(kn)
    .await?;
    r.map(|r| {
        let luc: String = r.try_get("luc")?;
        Ok(BaoCao {
            dia_ban_id: r.try_get("dia_ban_id")?,
            ten: r.try_get("ten")?,
            luc: luc.strip_suffix(".000000").map_or_else(|| luc.clone(), str::to_string),
            kiem: r.try_get("kiem")?,
        })
    })
    .transpose()
}

fn sha_dung(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// PurePosixPath(ten).stem
fn stem(ten: &str) -> &str {
    let ten = ten.trim_end_matches('/').rsplit('/').next().unwrap_or_default();
    match ten.rfind('.') {
        Some(i) if i > 0 && i + 1 < ten.len() => &ten[..i],
        _ => ten,
    }
}

/// routers/bao_cao._goi_ho_so → (tên file ZIP, gói). `kho`: gốc kho tệp (đã kiểm có).
pub(crate) async fn goi_ho_so(kn: &mut PgConnection, kho: &Path, co_drive: bool, bc: &BaoCao) -> Kq<(String, GoiZip)> {
    let kiem = J::doc(&bc.kiem)?;
    let xh = kiem
        .dict_hay_trong()?
        .iter()
        .find(|(k, _)| k == "xuat_ho_so")
        .map_or(&J::Trong, |(_, v)| v);
    let xh = if xh.dung() { xh } else { &J::Trong };
    if !xh.la_dict() && *xh != J::Trong {
        return Err(Loi::Nhuong("xuat_ho_so của kiem không phải dict"));
    }
    let tep_id = match xh.lay("tep_id") {
        v if !v.dung() => return Err(khong_co("Báo cáo này không xuất kèm hồ sơ GCN/GT.")),
        J::So(s) => s.parse::<i64>().map_err(|_| Loi::Nhuong("tep_id của gói dạng lạ"))?,
        _ => return Err(Loi::Nhuong("tep_id của gói dạng lạ")),
    };
    let sha: Option<String> = sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = $1")
        .bind(tep_id)
        .fetch_optional(&mut *kn)
        .await?;
    let sha = sha
        .filter(|s| sha_dung(s))
        .ok_or(Loi::Nhuong("tệp danh sách của gói không có trong bảng tep"))?;
    let duong = kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    if !duong.is_file() {
        return Err(Loi::Nhuong("danh sách của gói không có trên đĩa"));
    }
    let khong_con = || {
        api(
            StatusCode::NOT_FOUND,
            "chua_co_tep",
            "Danh sách hồ sơ xuất kèm của báo cáo này không còn trên máy chủ — xuất lại báo cáo.",
            None,
        )
    };
    let byte = super::kho::mo(kho, &sha).and_then(|mut f| {
        let mut b = Vec::new();
        std::io::Read::read_to_end(&mut f, &mut b).map_err(|_| Loi::Nhuong("không đọc được danh sách của gói"))?;
        Ok(b)
    })?;
    let Ok(chu) = String::from_utf8(byte) else {
        return Err(khong_con());
    };
    let J::Ds(ds) = J::doc(&chu)? else {
        return Err(Loi::Nhuong("danh sách của gói không phải mảng"));
    };
    let goc_ten = match xh.lay("ten") {
        v if !v.dung() => format!("{}_ho_so", stem(&bc.ten)),
        J::Chu(s) => s.clone(),
        _ => return Err(Loi::Nhuong("tên gói dạng lạ")),
    };
    let mut muc = Vec::with_capacity(ds.len());
    for x in &ds {
        let J::Ds(b) = x else {
            return Err(Loi::Nhuong("mục của gói dạng lạ"));
        };
        let [J::Chu(d), J::Chu(sha), J::So(co)] = b.as_slice() else {
            return Err(Loi::Nhuong("mục của gói dạng lạ"));
        };
        if !sha_dung(sha) || !co.bytes().all(|c| c.is_ascii_digit()) {
            return Err(Loi::Nhuong("mục của gói dạng lạ"));
        }
        let tren_dia = kho.join(&sha[..2]).join(&sha[2..4]).join(sha).is_file();
        if !tren_dia && co_drive && kho.join(".drive").join(&sha[..2]).join(&sha[2..4]).join(sha).is_file() {
            return Err(Loi::Nhuong("tệp của gói đã rời bộ đệm (Drive)"));
        }
        if tren_dia {
            let co = co.parse::<u64>().map_err(|_| Loi::Nhuong("số byte của mục quá lớn"))?;
            muc.push((format!("{goc_ten}/{d}"), Nguon::Kho(sha.clone(), co)));
        }
    }
    Ok((format!("{goc_ten}.zip"), GoiZip::moi(muc, Some(bc.luc.clone()))?))
}

/// bao_mat.ip_that như bản Python thấy sau cửa: kết nối từ chính máy (Caddy) → phần tử cuối X-Forwarded-For (cửa giữ nguyên), không có
/// thì 127.0.0.1 (địa chỉ cửa gọi Python); từ máy khác → IP đó (cửa đặt X-Forwarded-For).
pub(super) fn ip_that(yc: &YeuCau<'_>) -> Kq<String> {
    let ip = yc.dau.extensions.get::<TuIp>().map(|TuIp(ip)| ip.to_canonical());
    match ip {
        Some(ip) if !ip.is_loopback() => Ok(ip.to_string()),
        _ => {
            let xff = match yc.dau.headers.get("x-forwarded-for") {
                None => "",
                Some(v) => v.to_str().map_err(|_| Loi::Nhuong("X-Forwarded-For không phải ASCII"))?,
            };
            let cuoi = loi::py::cat(xff.rsplit(',').next().unwrap_or_default());
            Ok(if cuoi.is_empty() {
                "127.0.0.1".to_string()
            } else {
                cuoi.to_string()
            })
        }
    }
}

/// Dòng nhật ký `tai_zip` của một lượt tải: đối tượng, người, các khóa khớp thêm (`khop` của ve_tai.luot_moi) và `sau` (thêm tu_byte, ip).
pub(super) struct NhatKyTai {
    pub dia_ban_id: i64,
    pub doi_tuong: &'static str,
    pub doi_tuong_id: String,
    pub nguoi_id: i64,
    /// (lan_chia, phan) của `khop` (ZIP Chia).
    pub khop: Option<(String, String)>,
    pub sau: serde_json::Map<String, serde_json::Value>,
}

/// ve_tai.luot_moi
async fn luot_moi(kn: &mut PgConnection, dau: u64, ip: &str, nk: &NhatKyTai) -> Kq<bool> {
    if dau == 0 {
        return Ok(true);
    }
    let (lan_chia, phan) = nk.khop.clone().unzip();
    let co: bool = sqlx::query_scalar(
        "SELECT EXISTS (SELECT 1 FROM nhat_ky WHERE dia_ban_id = $1 AND luc >= now() - make_interval(secs => $2)
                 AND hanh_dong = 'tai_zip' AND doi_tuong = $3 AND doi_tuong_id = $4 AND nguoi_dung_id = $5 AND sau ->> 'ip' = $6
                 AND ($7::text IS NULL OR sau ->> 'lan_chia' = $7) AND ($8::text IS NULL OR sau ->> 'phan' = $8))",
    )
    .bind(nk.dia_ban_id)
    .bind(HAN_VE_GIAY as f64)
    .bind(nk.doi_tuong)
    .bind(&nk.doi_tuong_id)
    .bind(nk.nguoi_id)
    .bind(ip)
    .bind(lan_chia)
    .bind(phan)
    .fetch_one(kn)
    .await?;
    Ok(!co)
}

/// Phần chung của routers/bao_cao._tra_goi_ho_so và ra_soat_chia_gop.tai_zip_bang_ve: nhật ký (nếu là lượt mới — ve_tai.luot_moi),
/// commit, phát (goi_zip.tra_loi: 200 / 206 / 416).
pub(super) async fn tra_goi(
    yc: &YeuCau<'_>,
    mut gd: sqlx::Transaction<'static, sqlx::Postgres>,
    mut nk: NhatKyTai,
    ten: &str,
    goi: GoiZip,
) -> Kq<TraTep> {
    let kho = goc(yc)?;
    let khoang = chon_khoang(&yc.dau.headers, &goi)?;
    let ip = ip_that(yc)?;
    if let Some((dau, _)) = khoang {
        if !goi.du_tep(&kho) {
            return Err(Loi::Nhuong("tệp của gói không có trên đĩa"));
        }
        if luot_moi(&mut gd, dau, &ip, &nk).await? {
            nk.sau.insert("tu_byte".into(), dau.into());
            nk.sau.insert("ip".into(), ip.into());
            sqlx::query(
                "INSERT INTO nhat_ky (nguoi_dung_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, sau)
                 VALUES ($1, $2, 'tai_zip', $3, $4, $5)",
            )
            .bind(nk.nguoi_id)
            .bind(nk.dia_ban_id)
            .bind(nk.doi_tuong)
            .bind(&nk.doi_tuong_id)
            .bind(Json(&nk.sau))
            .execute(&mut *gd)
            .await?;
        }
    }
    let mut tl = TraTep::byte(StatusCode::OK, Vec::new())
        .dau(
            header::CONTENT_DISPOSITION,
            gt(&format!("attachment; filename*=UTF-8''{}", quote(ten, b"/")))?,
        )
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store, no-transform"))
        .dau(header::ACCEPT_RANGES, HeaderValue::from_static("bytes"))
        .dau(header::ETAG, gt(&goi.etag)?);
    match khoang {
        None => {
            tl.status = StatusCode::RANGE_NOT_SATISFIABLE;
            tl = tl.dau(header::CONTENT_RANGE, gt(&format!("bytes */{}", goi.co))?);
        }
        Some((a, b)) => {
            tl = tl.dau(header::CONTENT_LENGTH, HeaderValue::from(b - a + 1));
            if (a, b) != (0, goi.co - 1) {
                tl.status = StatusCode::PARTIAL_CONTENT;
                tl = tl.dau(header::CONTENT_RANGE, gt(&format!("bytes {a}-{b}/{}", goi.co))?);
            }
            tl = tl.dau(header::CONTENT_TYPE, HeaderValue::from_static("application/zip"));
            tl.than = Than::Goi(goi.phat(kho, a, b));
        }
    }
    commit(gd, tl).await
}

/// Nhật ký của lượt tải gói hồ sơ báo cáo `bc_id`.
fn nhat_ky_bao_cao(bc_id: i64, bc: &BaoCao, nguoi_id: i64, ten: &str, goi: &GoiZip) -> NhatKyTai {
    let mut sau = serde_json::Map::new();
    sau.insert("bao_cao".into(), bc.ten.clone().into());
    sau.insert("goi".into(), ten.into());
    sau.insert("so_tep".into(), goi.so_tep().into());
    sau.insert("byte".into(), goi.co.into());
    NhatKyTai {
        dia_ban_id: bc.dia_ban_id,
        doi_tuong: "bao_cao",
        doi_tuong_id: bc_id.to_string(),
        nguoi_id,
        khop: None,
        sau,
    }
}

/// GET /api/v1/bao-cao/{id}/ho-so — quyền xem; nhận Range.
pub async fn tai_ho_so(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let (mut gd, ai) = giao_dich(yc).await?;
    let Some(bc) = doc_bao_cao(&mut gd, id).await? else {
        return Err(khong_co("Không có báo cáo này."));
    };
    kiem_quyen(&mut gd, &ai, bc.dia_ban_id, false).await?;
    let kho = goc(yc)?;
    let (ten, goi) = goi_ho_so(&mut gd, &kho, yc.app.cau_hinh.co_drive, &bc).await?;
    let nk = nhat_ky_bao_cao(id, &bc, ai.nguoi_id, &ten, &goi);
    tra_goi(yc, gd, nk, &ten, goi).await
}

/// GET /api/v1/tai-zip-ho-so/{vé} — không đăng nhập, vé là quyền.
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
        J::So(s) => s.parse::<i64>().map_err(|_| Loi::Nhuong("vé dạng lạ")),
        _ => Err(Loi::Nhuong("vé dạng lạ")),
    };
    let (bc_id, nguoi_id) = (so("bao_cao_id")?, so("nguoi_id")?);
    let bc = doc_bao_cao(&mut gd, bc_id).await?;
    let nd = sqlx::query("SELECT vai, khoa FROM nguoi_dung WHERE id = $1")
        .bind(nguoi_id)
        .fetch_optional(&mut *gd)
        .await?;
    let tu_choi = || khong_co(CAU_VE_TU_CHOI);
    let (Some(bc), Some(nd)) = (bc, nd) else { return Err(tu_choi()) };
    if nd.try_get::<bool, _>("khoa")? {
        return Err(tu_choi());
    }
    if nd.try_get::<String, _>("vai")? != "admin" {
        let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
            .bind(nguoi_id)
            .bind(bc.dia_ban_id)
            .fetch_optional(&mut *gd)
            .await?;
        if vai.is_none() {
            return Err(tu_choi());
        }
    }
    let J::Chu(ten) = v.lay("ten") else {
        return Err(Loi::Nhuong("vé dạng lạ"));
    };
    let goi = GoiZip::tu_json(v.lay("goi"))?;
    let ten = ten.clone();
    let nk = nhat_ky_bao_cao(bc_id, &bc, nguoi_id, &ten, &goi);
    tra_goi(yc, gd, nk, &ten, goi).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn stem_nhu_pure_posix_path() {
        for (ten, ra) in [
            ("Báo cáo 1.xlsx", "Báo cáo 1"),
            ("a/b.c.xlsx", "b.c"),
            (".an", ".an"),
            ("khong_duoi", "khong_duoi"),
            ("x.", "x."),
            ("a..", "a.."),
            ("a/", "a"),
            ("", ""),
        ] {
            assert_eq!(stem(ten), ra, "{ten}");
        }
    }
}
