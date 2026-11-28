//! GET /api/v1/nhap/phien-ocr/{id}/bang/{tên} (routers/nhap.keo_bang_ra_soat): bảng rà soát đang có trên máy chủ để `day_len
//! --keo-ra-soat` ghi về máy quản trị — dòng như `bo_chay.dong_de_keo` (`RS.dong_tu_ban_ghi` từng bản ghi theo id) ở dạng
//! `RS.dong_ra_json` (ngày `{"ngay": …}`, ô vàng thành danh sách xếp). Lượt tải ghi một dòng nhật ký `tai_ve` (người + thiết bị) nên tuyến
//! nằm ở bảng tuyến ghi. Bảng không có dòng → 404.
//!
//! Nhường Python: bảng cũ có dòng thiếu cột (`_khong_cot` — điền giá trị máy đọc từ JSON hồ sơ, `may_doc_cua_bang`), JSONB dạng lạ
//! (`gia_tri` / `may` không phải dict, ô dict không phải ngày `yyyy-mm-dd`, ô vàng không phải danh sách chữ — bản Python lỗi hay xếp theo
//! cách riêng).

use std::borrow::Cow;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ui_core::ra_soat::DATA_COLUMNS;
use serde::Serialize;
use sqlx::Row;

use super::nhap::cot_j;
use super::nhap_chung::json;
use super::tra_v::in_ra;
use super::{Ghi, TraLoi};
use crate::json_py::ngay_thuong;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::J;
use crate::tuyen::ra_soat_dong::{COT_MAY, KHONG_COT};

/// `RS.giai_ma` rồi `RS.dong_ra_json` của một ô: dict ngày → `{"ngay": iso}`, None → '', còn lại giữ nguyên.
fn o_ra(v: Option<&J>) -> Kq<V> {
    match v {
        None => Ok(V::Chu(String::new())),
        Some(J::Tu(_)) => match v.and_then(|x| x.lay("ngay")) {
            Some(J::Chu(s)) if ngay_thuong(s).is_some() => {
                let mut t = Tu::default();
                t.dat("ngay", s.to_string());
                Ok(V::Tu(t))
            }
            _ => Err(Loi::Nhuong("ô dict không phải ngày yyyy-mm-dd (Python lỗi hay đọc cách khác)")),
        },
        Some(x) => Ok(x.v()),
    }
}

fn dict(v: Option<J>) -> Kq<Vec<(Box<str>, J)>> {
    match v {
        Some(J::Tu(t)) => Ok(t),
        _ => Err(Loi::Nhuong("gia_tri / may không phải dict")),
    }
}

/// Một bản ghi: mã dòng, mã hồ sơ, trạng thái, ghi chú, gia_tri, may.
type BanGhi = (String, String, String, String, Vec<(Box<str>, J)>, Vec<(Box<str>, J)>);

/// Thân trả lời {so_dong, dong} (V có Rc, không qua điểm chờ: dựng và in trong hàm đồng bộ).
fn in_bang(cac: &[BanGhi]) -> Kq<(String, usize)> {
    let lay = |t: &[(Box<str>, J)], k: &str| t.iter().find(|(x, _)| x.as_ref() == k).map(|(_, v)| v.clone());
    let mut ds: Vec<V> = Vec::with_capacity(cac.len());
    for (ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri, may) in cac {
        // may_doc_cua_bang: bảng cũ có cột thiếu thì điền giá trị máy đọc từ JSON hồ sơ — để Python
        if lay(may, KHONG_COT).is_some_and(|v| !super::nhap_chung::la_rong(Some(&v))) {
            return Err(Loi::Nhuong("bảng cũ có cột thiếu (_khong_cot — giá trị máy đọc)"));
        }
        let mut d = Tu::default();
        let mut dat = |k: &str, v: V| d.0.push((Cow::Owned(k.to_string()), v));
        dat("_id", V::Chu(ma_dong.clone()));
        dat("_ma_ho_so", V::Chu(ma_ho_so.clone()));
        dat("_trang_thai", V::Chu(trang_thai.clone()));
        dat("_ghi_chu_kiem", V::Chu(ghi_chu.clone()));
        for (c, _) in DATA_COLUMNS {
            dat(c, o_ra(lay(gia_tri, c).filter(|v| *v != J::Rong).as_ref())?);
        }
        for k in COT_MAY {
            dat(k, lay(may, k).map_or(V::Chu(String::new()), |v| v.v()));
        }
        let mut vang: Vec<String> = match lay(may, "_yellow") {
            None => Vec::new(),
            Some(J::Ds(x)) => x
                .iter()
                .map(|e| e.chu().map(str::to_string))
                .collect::<Option<_>>()
                .ok_or(Loi::Nhuong("ô vàng có phần tử không phải chữ"))?,
            Some(_) => return Err(Loi::Nhuong("ô vàng không phải danh sách")),
        };
        vang.sort_unstable();
        vang.dedup();
        dat("_yellow", V::Ds(vang.into_iter().map(V::Chu).collect()));
        ds.push(V::Tu(d));
    }
    let n = ds.len();
    let mut ra = Tu::default();
    ra.dat("so_dong", V::So(i64::try_from(n).unwrap_or(i64::MAX)));
    ra.dat("dong", V::Ds(ds));
    Ok((in_ra(&V::Tu(ra))?, n))
}

pub async fn keo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        phien: &'a str,
        bang: &'a str,
        so_dong: usize,
    }
    g.ai.chi_admin()?;
    let po_id = g.id()?;
    let ten = g.ma()?;
    let po = sqlx::query("SELECT dia_ban_id, ma FROM phien_ocr WHERE id = $1")
        .bind(po_id)
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    let (db, ma_phien): (i64, String) = (po.try_get("dia_ban_id")?, po.try_get("ma")?);
    let rows = sqlx::query(
        "SELECT ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri::text AS gia_tri, may::text AS may FROM ra_soat_dong
          WHERE phien_ocr_id = $1 AND bang = $2 ORDER BY id",
    )
    .bind(po_id)
    .bind(ten)
    .fetch_all(&mut *g.kn)
    .await?;
    if rows.is_empty() {
        return Err(khong_co(&format!("Phiên {ma_phien} chưa có bảng rà soát {ten} trên máy chủ.")));
    }
    let mut cac: Vec<BanGhi> = Vec::with_capacity(rows.len());
    for r in &rows {
        cac.push((
            r.try_get("ma_dong")?,
            r.try_get("ma_ho_so")?,
            r.try_get("trang_thai")?,
            r.try_get("ghi_chu")?,
            dict(cot_j(r, "gia_tri")?)?,
            dict(cot_j(r, "may")?)?,
        ));
    }
    let (than, n) = in_bang(&cac)?;
    let sau = Sau {
        phien: &ma_phien,
        bang: ten,
        so_dong: n,
    };
    g.nhat_ky_v("tai_ve", "ra_soat_bang", Some(po_id.to_string()), None, Some(json(&sau)?), Some(db))
        .await?;
    Ok(TraLoi {
        status: StatusCode::OK,
        than: than.into_bytes(),
        phat_lai: false,
        huy: false,
        sau: None,
    })
}
