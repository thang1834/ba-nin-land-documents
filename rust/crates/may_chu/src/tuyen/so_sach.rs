//! routers/so_sach.py (danh sách đã làm, sổ bàn giao) và routers/bao_cao.py GET /phien-ocr/{id}/bao-cao.

use std::collections::{HashMap, HashSet};

use loi::ma::khoa_ma_ho_so;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::csdl::{gio, json};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::{dia_ban_duoc_xem, kiem_quyen};
use crate::{sql_gio, sql_gio_vn};

#[derive(Serialize)]
pub(super) struct Dong {
    pub(super) ma: String,
    pub(super) phien: String,
    pub(super) thon: String,
    pub(super) bao_cao: String,
    pub(super) ngay: String,
    pub(super) ghi_chu: String,
    pub(super) dong: String,
    pub(super) dau: String,
    /// Giờ Việt Nam không kèm múi (so_sach.GIO_VN).
    pub(super) luc: String,
    pub(super) may: String,
    pub(super) nguoi_dung_id: Option<i64>,
}

/// so_sach.doc_so
pub(super) async fn doc_so(kn: &mut PgConnection, dia_ban_id: i64, bao_cao: Option<&str>) -> Kq<Vec<Dong>> {
    sqlx::query(concat!(
        "SELECT ma_ho_so, phien, thon, bao_cao, to_char(ngay, 'YYYY-MM-DD') AS ngay, ghi_chu, coalesce(so_dong::text, '') AS dong, dau, ",
        sql_gio_vn!("tao_luc"),
        " AS luc, may, nguoi_dung_id FROM ban_giao WHERE dia_ban_id = $1 AND ($2::text IS NULL OR bao_cao = $2) ORDER BY tao_luc, id"
    ))
    .bind(dia_ban_id)
    .bind(bao_cao)
    .fetch_all(kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Dong {
            ma: r.try_get("ma_ho_so")?,
            phien: r.try_get("phien")?,
            thon: r.try_get("thon")?,
            bao_cao: r.try_get("bao_cao")?,
            ngay: r.try_get("ngay")?,
            ghi_chu: r.try_get("ghi_chu")?,
            dong: r.try_get("dong")?,
            dau: r.try_get("dau")?,
            luc: r.try_get("luc")?,
            may: r.try_get("may")?,
            nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        })
    })
    .collect()
}

pub async fn ho_so_ban_giao(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let bao_cao = tv.chu("bao_cao")?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ra = doc_so(&mut kn, id, bao_cao).await?;
    kn.tra(&ra).await
}

/// ban_giao.report_summaries
#[derive(Serialize, Clone)]
pub(super) struct DaGiao {
    ngay: String,
    ghi_chu: String,
    so_ho_so: i64,
    luc: String,
}

pub(super) fn cac_bao_cao(dong: &[Dong]) -> Vec<(String, DaGiao)> {
    let mut vi_tri: HashMap<&str, usize> = HashMap::new();
    let mut ra: Vec<(String, DaGiao)> = Vec::new();
    for d in dong {
        let i = *vi_tri.entry(&d.bao_cao).or_insert_with(|| {
            ra.push((
                d.bao_cao.clone(),
                DaGiao {
                    ngay: d.ngay.clone(),
                    ghi_chu: d.ghi_chu.clone(),
                    so_ho_so: 0,
                    luc: d.luc.clone(),
                },
            ));
            ra.len() - 1
        });
        ra[i].1.so_ho_so += 1;
    }
    ra
}

pub async fn ban_giao(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct BaoCao {
        bao_cao: String,
        #[serde(flatten)]
        giao: DaGiao,
    }
    #[derive(Serialize)]
    struct Ra {
        bao_cao: Vec<BaoCao>,
        so_ho_so: usize,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let dong = doc_so(&mut kn, id, None).await?;
    let mut bao_cao: Vec<BaoCao> = cac_bao_cao(&dong)
        .into_iter()
        .map(|(bao_cao, giao)| BaoCao { bao_cao, giao })
        .collect();
    bao_cao.sort_by(|a, b| (&b.giao.luc, &b.bao_cao).cmp(&(&a.giao.luc, &a.bao_cao)));
    let so_ho_so = dong.iter().map(|d| khoa_ma_ho_so(&d.ma)).collect::<HashSet<_>>().len(); // ban_giao.latest_by_record
    kn.tra(&Ra { bao_cao, so_ho_so }).await
}

pub async fn da_lam(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize, Default)]
    struct Ra {
        co: bool,
        ten: String,
        sheet: String,
        so_ma: i64,
        so_thua: i64,
        so_dong: i64,
        luc: Option<String>,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let nguon = sqlx::query(
        "SELECT n.ten, n.sheet, n.so_dong, to_char(n.tao_luc, 'YYYY-MM-DD\"T\"HH24:MI:SSTZH:TZM') AS luc, d.so_ma, d.so_thua
           FROM da_lam_nguon n
          CROSS JOIN (SELECT count(DISTINCT nullif(khoa_ma, '')) AS so_ma, count(DISTINCT nullif(to_thua, '')) AS so_thua
                        FROM da_lam_dong WHERE dia_ban_id = $1) d
          WHERE n.dia_ban_id = $1",
    )
    .bind(id)
    .fetch_optional(&mut *kn)
    .await?;
    let ra = match nguon {
        None => Ra::default(),
        Some(r) => Ra {
            co: true,
            ten: r.try_get("ten")?,
            sheet: r.try_get("sheet")?,
            so_ma: r.try_get("so_ma")?,
            so_thua: r.try_get("so_thua")?,
            so_dong: r.try_get::<i32, _>("so_dong")?.into(),
            luc: r.try_get("luc")?,
        },
    };
    kn.tra(&ra).await
}

// ------------------------------------------------------------------------------------------------------------ báo cáo của phiên
const KIEM_LA: Loi = Loi::Nhuong("kết quả kiểm của báo cáo dạng lạ");

#[derive(Serialize)]
struct ThongBao {
    ten: String,
    so_ho_so: J,
    so: Vec<i64>,
}

#[derive(Serialize)]
struct HoSoKem {
    ten: String,
    cach: J,
    so_ho_so: J,
    so_tep: J,
    co: J,
    thieu_tep: J,
    ho_so_khong_tep: J,
}

/// bo_chay._ra_thong_bao
fn thong_bao(tb: &J) -> Kq<Option<ThongBao>> {
    if !tb.lay("tep_id").dung() {
        return Ok(None);
    }
    let cap: &[J] = match tb.lay("cap") {
        J::Ds(ds) => ds,
        v if !v.dung() => &[],
        _ => return Err(KIEM_LA),
    };
    let mut so = Vec::new();
    for c in cap.iter().filter(|c| c.la_dict()) {
        match c.lay("so") {
            J::So(s) => so.push(s.parse().map_err(|_| KIEM_LA)?),
            _ => return Err(KIEM_LA),
        }
    }
    so.sort_unstable();
    Ok(Some(ThongBao {
        ten: tb.lay("ten").chu_hay_rong()?.into(),
        so_ho_so: tb.lay("ho_so").clone(),
        so,
    }))
}

/// bo_chay._ra_ho_so_kem
fn ho_so_kem(xh: &J) -> Kq<Option<HoSoKem>> {
    if !xh.lay("tep_id").dung() {
        return Ok(None);
    }
    let hay_0 = |k| match xh.lay(k) {
        v if v.dung() => v.clone(),
        _ => J::So("0".into()),
    };
    let ten = xh.lay("ten").chu_hay_rong()?;
    Ok(Some(HoSoKem {
        ten: format!("{}.zip", if ten.is_empty() { "ho_so" } else { ten }),
        cach: xh.lay("cach").clone(),
        so_ho_so: xh.lay("ho_so").clone(),
        so_tep: xh.lay("so_tep").clone(),
        co: xh.lay("co").clone(),
        thieu_tep: hay_0("thieu"),
        ho_so_khong_tep: hay_0("ho_so_khong_file"),
    }))
}

/// Một báo cáo đã xuất (bo_chay.ra_bao_cao).
#[derive(Serialize)]
pub(super) struct BaoCao {
    id: i64,
    phien_ocr_id: Option<i64>,
    cac_phien: Option<Box<RawValue>>,
    ten: String,
    duong_dan: String,
    tao_luc: String,
    nguoi_tao_id: Option<i64>,
    tham_so: Option<Box<RawValue>>,
    so_dong: Option<Box<RawValue>>,
    chua_dat_chuan: Option<Box<RawValue>>,
    so_ho_so: i64,
    dat_kiem_cong_thuc: J,
    pham_vi: Option<Box<RawValue>>,
    ban_giao: Option<DaGiao>,
    thong_bao: Option<ThongBao>,
    ho_so_kem: Option<HoSoKem>,
}

/// Câu đọc báo cáo cho bo_chay.ra_bao_cao; `kiem` không phải dict (hay "ho_so" trong đó) → so_ho_so âm, nhường.
macro_rules! cau_bao_cao {
    ($dk:literal) => {
        concat!(
            "SELECT id, phien_ocr_id, CASE WHEN jsonb_typeof(cac_phien) = 'array' THEN cac_phien END AS cac_phien, ten, duong_dan, ",
            sql_gio!("tao_luc"),
            " AS tao_luc, nguoi_tao_id, tham_so, kiem -> 'dong' AS so_dong, kiem -> 'chua_dat_chuan' AS chua_dat_chuan,
               CASE WHEN jsonb_typeof(kiem) <> 'object' THEN -1
                    WHEN coalesce(jsonb_typeof(kiem -> 'ho_so'), 'null') = 'null' THEN 0
                    WHEN jsonb_typeof(kiem -> 'ho_so') = 'object' THEN (SELECT count(*) FROM jsonb_object_keys(kiem -> 'ho_so')) ELSE -1 END AS so_ho_so,
               kiem -> 'kiem_cong_thuc' AS kiem_cong_thuc, kiem -> 'pham_vi' AS pham_vi, kiem -> 'thong_bao' AS thong_bao,
               kiem -> 'xuat_ho_so' AS xuat_ho_so
          FROM bao_cao WHERE ",
            $dk,
            " ORDER BY id DESC"
        )
    };
}
/// Báo cáo của một phiên ($1 id phiên).
const BAO_CAO_PHIEN: &str = cau_bao_cao!("phien_ocr_id = $1");
/// Báo cáo gom "(cả xã)" của địa bàn ($1 id địa bàn).
pub(super) const BAO_CAO_GOM: &str = cau_bao_cao!("dia_ban_id = $1 AND phien_ocr_id IS NULL");

/// `[bo_chay.ra_bao_cao(bc, da_giao.get(bc.duong_dan)) for bc in …]` của câu `cau` ([`BAO_CAO_PHIEN`] / [`BAO_CAO_GOM`]).
pub(super) async fn cac_bao_cao_ra(
    kn: &mut PgConnection,
    cau: &'static str,
    id: i64,
    da_giao: &HashMap<String, DaGiao>,
) -> Kq<Vec<BaoCao>> {
    sqlx::query(cau)
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            let duong_dan: String = r.try_get("duong_dan")?;
            let so_ho_so: i64 = r.try_get("so_ho_so")?;
            let cac_phien = json(r, "cac_phien")?.ok_or(KIEM_LA)?;
            let kct = J::cot(json(r, "kiem_cong_thuc")?)?;
            kct.dict_hay_trong()?;
            if so_ho_so < 0 {
                return Err(KIEM_LA);
            }
            Ok(BaoCao {
                id: r.try_get("id")?,
                phien_ocr_id: r.try_get("phien_ocr_id")?,
                cac_phien: Some(cac_phien),
                ten: r.try_get("ten")?,
                tao_luc: gio(r, "tao_luc")?,
                nguoi_tao_id: r.try_get("nguoi_tao_id")?,
                tham_so: json(r, "tham_so")?,
                so_dong: json(r, "so_dong")?,
                chua_dat_chuan: json(r, "chua_dat_chuan")?,
                so_ho_so,
                dat_kiem_cong_thuc: kct.lay("dat").clone(),
                pham_vi: json(r, "pham_vi")?,
                ban_giao: da_giao.get(&duong_dan).cloned(),
                thong_bao: thong_bao(&J::cot(json(r, "thong_bao")?)?)?,
                ho_so_kem: ho_so_kem(&J::cot(json(r, "xuat_ho_so")?)?)?,
                duong_dan,
            })
        })
        .collect()
}

pub async fn bao_cao_cua_phien(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let Some(db): Option<i64> = sqlx::query_scalar("SELECT dia_ban_id FROM phien_ocr WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có phiên OCR này."));
    };
    kiem_quyen(&mut kn, &ai, db, false).await?;
    let da_giao: HashMap<String, DaGiao> = cac_bao_cao(&doc_so(&mut kn, db, None).await?).into_iter().collect();
    let ra = cac_bao_cao_ra(&mut kn, BAO_CAO_PHIEN, id, &da_giao).await?;
    kn.tra(&ra).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn phan_kem_bao_cao() {
        let ra = |v: serde_json::Value| v.to_string();
        let tb = |s: &str| ra(serde_json::to_value(thong_bao(&J::doc(s).unwrap()).unwrap()).unwrap());
        assert_eq!(tb("null"), "null");
        assert_eq!(tb(r#"{"tep_id": 0}"#), "null");
        assert_eq!(
            tb(r#"{"tep_id": 1, "ho_so": 2, "cap": [{"so": 9}, "x", {"so": 2}]}"#),
            r#"{"so":[2,9],"so_ho_so":2,"ten":""}"#
        );
        assert!(thong_bao(&J::doc(r#"{"tep_id": 1, "cap": [{}]}"#).unwrap()).is_err());
        let hs = serde_json::to_string(&ho_so_kem(&J::doc(r#"{"tep_id": 1, "thieu": 3}"#).unwrap()).unwrap()).unwrap();
        assert_eq!(
            hs,
            r#"{"ten":"ho_so.zip","cach":null,"so_ho_so":null,"so_tep":null,"co":null,"thieu_tep":3,"ho_so_khong_tep":0}"#
        );
    }
}
