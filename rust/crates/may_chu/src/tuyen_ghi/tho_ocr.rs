//! routers/tho.py — xếp việc Bước 4 (`POST /dia-ban/{id}/ocr`, may_tho.xep_ocr): chỉ quản trị viên (gọi 9router), việc nhắm máy thợ của
//! chính người xếp (cùng tên máy đang mở app, không thì máy nào của họ), OCR lại hồ sơ chọn, chỉ kéo nguồn của hồ sơ lần này OCR (`nhom`),
//! chia lô cho nhiều máy thợ (`so_may` > 1: một việc mỗi lô, khóa `ocr:<phiên>#<lô>`, phiên OCR tạo trước). Tình trạng của đơn vị tính
//! bằng chính hàm của tuyến đọc `GET …/ocr/tinh-trang` (tuyen/ocr.rs).
//!
//! Nhường Python: như tuyen/ocr.rs, `thong_tin` máy thợ dạng lạ khi chọn máy, lỗi lồng / số pydantic tự đổi kiểu trong thân.

use std::collections::BTreeSet;

use hyper::StatusCode;
use loi::chu::{loi_don_vi, ten_don_vi};
use loi::ma::khoa_ma_ho_so;
use serde::Serialize;
use serde_json::{Map, Value};

use super::nhap::{chu, dia_ban, sai};
use super::tho_xep::{CHUA_CO_MAY_THO, cac_may_tho, chi_quan_tri, ghi_them, loi};
use super::viec::{chuan, so_khoang, them};
use super::{Ghi, TraLoi, xung_dot};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;
use crate::tuyen::ocr::{Ra, tinh};
use crate::tuyen::tho::chon_may_tho;
use crate::tuyen::viec::{Viec, chon, ra_viec};

/// may_tho.TRAN_WORKERS
const TRAN_WORKERS: i64 = 16;

/// may_tho.khoa_nhom: hồ sơ mà một file nguồn thuộc về — thư mục cấp một, không thì mã trong tên file; không đọc được mã → ''.
fn khoa_nhom(duong: &str) -> String {
    if let Some((dau, _)) = duong.split_once('/') {
        return khoa_ma_ho_so(dau);
    }
    let t = cau_hinh::nguon::parse_name(duong);
    if !t.ma.is_empty() && t.ly_do.is_empty() {
        khoa_ma_ho_so(&t.ma)
    } else {
        String::new()
    }
}

/// may_tho.chia_lo → [[khóa nhóm]]: hồ sơ chưa OCR chia đều trước, đã OCR rải tiếp; file rời không mã ('') vào lô đầu.
fn chia_lo(cac_duong: &[String], da_ocr: &BTreeSet<String>, so_lo: usize) -> Vec<Vec<String>> {
    let nhom: BTreeSet<String> = cac_duong.iter().map(|d| khoa_nhom(d)).collect();
    let moi: Vec<&String> = nhom.iter().filter(|k| !k.is_empty() && !da_ocr.contains(*k)).collect();
    let n = so_lo.min(moi.len()).max(1);
    let mut lo: Vec<Vec<String>> = vec![Vec::new(); n];
    if nhom.contains("") {
        lo[0].push(String::new());
    }
    let cu = nhom.iter().filter(|k| !k.is_empty() && da_ocr.contains(*k));
    for (i, k) in moi.into_iter().chain(cu).enumerate() {
        lo[i % n].push(k.clone());
    }
    lo
}

/// POST /api/v1/dia-ban/{id}/ocr {don_vi, loai?, ghi_de?, ocr_lai?, ke_ca_da_lam?, so_may?, ten_may?, workers?, sap_xep?} — tho.xep_ocr.
pub async fn xep_ocr(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra201<'a> {
        #[serde(flatten)]
        viec: &'a Viec,
        #[serde(skip_serializing_if = "Option::is_none")]
        cac_viec: Option<&'a [Viec]>,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let don_vi = t.chu("don_vi", &chu(1, 200));
    let don_vi = t.bat_buoc("don_vi", don_vi);
    let loai = t.chon("loai", &["gcn", "ddk"]);
    let loai = t.mac_dinh("loai", loai, "gcn");
    let ghi_de = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", ghi_de, false);
    let ocr_lai = t.ds_chu("ocr_lai");
    let ocr_lai = t.mac_dinh("ocr_lai", ocr_lai, Vec::new());
    t.kiem_dai("ocr_lai", &ocr_lai, 0, 500);
    let ke_ca = t.co_khong("ke_ca_da_lam");
    let ke_ca_da_lam = t.mac_dinh("ke_ca_da_lam", ke_ca, false);
    let so_may = so_khoang(&mut t, "so_may", 1, 8);
    let so_may = t.mac_dinh("so_may", so_may, 1);
    let ten_may = t.chu("ten_may", &chu(0, 100));
    let ten_may = t.mac_dinh("ten_may", ten_may, String::new());
    let workers = so_khoang(&mut t, "workers", 1, TRAN_WORKERS);
    let workers = super::Than::hay_rong(workers).flatten();
    let sap_xep = t.co_khong("sap_xep");
    let sap_xep = t.mac_dinh("sap_xep", sap_xep, true);
    t.xong()?;
    dia_ban(g, id).await?;
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    // may_tho.xep_ocr
    chi_quan_tri(
        g,
        "Chạy OCR (gọi model OCR qua 9router) chỉ quản trị viên xếp được — nhờ quản trị viên chạy.",
    )?;
    let l = loi_don_vi(&don_vi);
    if !l.is_empty() {
        return Err(sai(&l, "don_vi"));
    }
    let don_vi = ten_don_vi(&don_vi);
    if ghi_de && !ocr_lai.is_empty() {
        return Err(sai("Chọn một trong hai: Ép chạy lại cả đơn vị hoặc OCR lại vài hồ sơ.", "ocr_lai"));
    }
    if !ocr_lai.is_empty() && loai != "gcn" {
        return Err(sai("OCR lại hồ sơ chọn chỉ dùng cho hồ sơ GCN.", "ocr_lai"));
    }
    if so_may > 1 && (ghi_de || !ocr_lai.is_empty()) {
        return Err(sai(
            "Chia cho nhiều máy thợ chỉ dùng khi OCR hồ sơ mới — bỏ Ép chạy lại / OCR lại hồ sơ chọn.",
            "so_may",
        ));
    }
    let nguon: Vec<String> =
        sqlx::query_scalar("SELECT duong FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3 ORDER BY duong")
            .bind(id)
            .bind(loai)
            .bind(&don_vi)
            .fetch_all(&mut *g.kn)
            .await?;
    if nguon.is_empty() {
        let cau = format!("Đơn vị \"{don_vi}\" chưa có hồ sơ quét nào trên máy chủ — đưa hồ sơ lên trước.");
        return Err(loi(StatusCode::UNPROCESSABLE_ENTITY, "chua_co_ho_so_quet", &cau, None));
    }
    let ma_xa: String = sqlx::query_scalar::<_, Option<String>>("SELECT ma_xa FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?
        .unwrap_or_default();
    let mut ocr_lai_ra: Vec<String> = Vec::new();
    if !ocr_lai.is_empty() {
        let tt = tinh(&mut *g.kn, id, &ma_xa, &don_vi, "gcn", false, false, &[]).await?;
        let duoc: Vec<String> = match tt.ra {
            Ra::Gcn(r) => r.ma_ocr_lai.unwrap_or_default(),
            Ra::Ddk(_) => Vec::new(),
        };
        // {khoa: mã} — khóa lặp: mã sau thắng
        let tim = |m: &str| duoc.iter().rev().find(|x| khoa_ma_ho_so(x) == khoa_ma_ho_so(m)).cloned();
        let sai_ma: Vec<&String> = ocr_lai.iter().filter(|m| tim(m).is_none()).collect();
        if !sai_ma.is_empty() {
            let ds = sai_ma.iter().take(5).map(|s| s.as_str()).collect::<Vec<_>>().join(", ");
            let cau = format!("Không OCR lại được {ds} — chỉ hồ sơ đã OCR ở phiên của đơn vị (tải lại trang rồi chọn lại).");
            return Err(sai(&cau, "ocr_lai"));
        }
        for m in &ocr_lai {
            let x = tim(m).ok_or(Loi::Nhuong("ocr_lai"))?;
            if !ocr_lai_ra.contains(&x) {
                ocr_lai_ra.push(x);
            }
        }
    }
    let mut nhom_moi: Option<Vec<String>> = None;
    if loai == "gcn" && !ghi_de && ocr_lai_ra.is_empty() && so_may <= 1 {
        let lam = tinh(&mut *g.kn, id, &ma_xa, &don_vi, "gcn", false, ke_ca_da_lam, &[]).await?.lam;
        if !lam.is_empty() {
            let mut k: BTreeSet<String> = lam.iter().map(|m| khoa_ma_ho_so(m)).collect();
            if nguon.iter().any(|d| khoa_nhom(d).is_empty()) {
                k.insert(String::new());
            }
            nhom_moi = Some(k.into_iter().collect());
        }
    }
    let tinh_phien = if loai == "ddk" {
        cau_hinh::phien::phien_ddk_cua
    } else {
        cau_hinh::phien::phien_ocr_cua
    };
    let ma_phien = tinh_phien(&don_vi).map_err(|_| Loi::Nhuong("mã phiên của đơn vị (lõi không chắc)"))?;
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("ocr:{id}:{ma_phien}"))
        .execute(&mut *g.kn)
        .await?;
    let khoa = format!("ocr:{ma_phien}");
    let mo = sqlx::query(chon!(
        "ket_qua",
        "dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam') AND (khoa_trung = $2 OR starts_with(khoa_trung, $2 || '#')) ORDER BY id LIMIT 1"
    ))
    .bind(id)
    .bind(&khoa)
    .fetch_optional(&mut *g.kn)
    .await?;
    if let Some(r) = mo {
        let cau = "Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.";
        return xung_dot("da_co", cau, &chuan(ra_viec(&r)?)?);
    }
    let mut po: Option<i64> = sqlx::query_scalar("SELECT id FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2 ORDER BY id LIMIT 1")
        .bind(id)
        .bind(&ma_phien)
        .fetch_optional(&mut *g.kn)
        .await?;
    let mut ts = Map::new();
    ts.insert("don_vi".into(), don_vi.clone().into());
    ts.insert("loai".into(), loai.into());
    ts.insert("ma_phien".into(), ma_phien.clone().into());
    ts.insert("ghi_de".into(), ghi_de.into());
    ts.insert("ocr_lai".into(), ocr_lai_ra.into());
    ts.insert("ke_ca_da_lam".into(), ke_ca_da_lam.into());
    if let Some(w) = workers {
        ts.insert("workers".into(), w.clamp(1, TRAN_WORKERS).into());
    }
    if !sap_xep {
        ts.insert("sap_xep".into(), false.into());
    }
    // may_tho.nham_may_tho(phien, ai, ten_may, ca_nhom=so_may > 1)
    let ca_nhom = so_may > 1;
    let cac = cac_may_tho(g).await?;
    let (may, cau) = chon_may_tho(&cac, g.ai.nguoi_id, if ca_nhom { "" } else { &ten_may }, true)?;
    let Some(may) = may else {
        return Err(loi(StatusCode::CONFLICT, CHUA_CO_MAY_THO, &cau, None));
    };
    if !loi::py::cat(&ten_may).is_empty() && !ca_nhom {
        ts.insert("may_tho".into(), may.id.into());
    } else {
        ts.insert("may_tho_cua".into(), g.ai.nguoi_id.into());
    }
    let lo = if ca_nhom {
        let da_ocr: BTreeSet<String> =
            sqlx::query_scalar::<_, String>("SELECT h.ma FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id WHERE p.dia_ban_id = $1")
                .bind(id)
                .fetch_all(&mut *g.kn)
                .await?
                .iter()
                .map(|m| khoa_ma_ho_so(m))
                .collect();
        chia_lo(&nguon, &da_ocr, usize::try_from(so_may).unwrap_or(1))
    } else {
        vec![Vec::new()]
    };
    let mut ds: Vec<Viec> = Vec::new();
    if lo.len() == 1 {
        if let Some(n) = nhom_moi {
            ts.insert("nhom".into(), n.into());
        }
        let chu_ts = serde_json::to_string(&Value::Object(ts)).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        match them(g, id, "ocr", &chu_ts, po, Some(&khoa)).await? {
            Ok(v) => ds.push(v),
            Err(tl) => return Ok(tl),
        }
    } else {
        if po.is_none() {
            // ho_so.lay_phien_ocr: tạo phiên trước — các lô báo xong cùng lúc không tranh nhau tạo
            po = Some(
                sqlx::query_scalar("INSERT INTO phien_ocr (dia_ban_id, ma) VALUES ($1, $2) RETURNING id")
                    .bind(id)
                    .bind(&ma_phien)
                    .fetch_one(&mut *g.kn)
                    .await?,
            );
        }
        let so_lo = lo.len();
        for (i, nhom) in lo.into_iter().enumerate() {
            let mut x = ts.clone();
            x.insert("lo".into(), (i + 1).into());
            x.insert("so_lo".into(), so_lo.into());
            x.insert("nhom".into(), nhom.into());
            let chu_ts = serde_json::to_string(&Value::Object(x)).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
            match them(g, id, "ocr", &chu_ts, po, Some(&format!("{khoa}#{}", i + 1))).await? {
                Ok(v) => ds.push(v),
                Err(tl) => return Ok(tl),
            }
        }
    }
    for v in &ds {
        ghi_them(g, v, None).await?;
    }
    let dau = ds.first().ok_or(Loi::Nhuong("không có việc"))?;
    let ra = Ra201 {
        viec: dau,
        cac_viec: (ds.len() > 1).then_some(ds.as_slice()),
    };
    g.tra_lap(&lap, StatusCode::CREATED, &ra).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chia_lo_nhu_python() {
        let d = |xs: &[&str]| xs.iter().map(|x| x.to_string()).collect::<Vec<_>>();
        let da: BTreeSet<String> = ["hs2".to_string()].into();
        let lo = chia_lo(
            &d(&["HS1/a.pdf", "HS2/b.pdf", "HS3/c.pdf", "HS4 - GCN.pdf", "roi.pdf", "HS1/x.pdf"]),
            &da,
            2,
        );
        assert_eq!(
            lo,
            vec![
                vec!["".to_string(), "hs1".into(), "hs4".into()],
                vec!["hs3".to_string(), "hs2".into()]
            ]
        );
        let lo = chia_lo(&d(&["HS2/b.pdf"]), &da, 4);
        assert_eq!(lo, vec![vec!["hs2".to_string()]]);
    }
}
