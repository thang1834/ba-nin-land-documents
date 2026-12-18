//! Hồ sơ quét + cây tệp của máy quản trị đẩy lên (`day_len`), tách từ `nhap.rs` (KT-11 #1081): PUT
//! `/api/v1/nhap/dia-ban/{id}/ho-so-quet` (`ho_so_quet.ghi`) và PUT `/api/v1/nhap/dia-ban/{id}/tep` (`tep_dia_ban.ghi`). `nhap.rs`
//! re-export `ho_so_quet` / `tep_dia_ban` / `ghi_ho_so_quet` / `ghi_cay` / `Kq4` / `Kq3` nên caller giữ nguyên đường `nhap::…`.
//!
//! Nhường Python: đường dẫn tệp `chuan_duong` từ chối (câu có `repr` của Python), cây tệp có file `bao_cao_ngay/` (hẹn đồng bộ
//! Google Sheet nền — `BackgroundTasks`).

use std::collections::{HashMap, HashSet};

use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{SHA, chu, chu_mau, chuan_duong, day_len, dia_ban, ghi_day_len, kho, kho_co_byte, loi_thieu, phat, sai, tep_id, thieu};
use super::than::Than;
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi};

/// routers/nhap.THU_MUC_BAO_CAO_NGAY
const THU_MUC_BAO_CAO_NGAY: &str = "bao_cao_ngay/";

struct TepQuet {
    duong: String,
    sha: String,
}

/// list[TepQuet] (duong 1..600 ký tự, sha256): lỗi bên trong → nhường.
fn doc_tep_quet(t: &mut Than, it: usize, nhieu: usize) -> Vec<TepQuet> {
    let ds = t.ds_con("tep");
    let ds = t.bat_buoc("tep", ds);
    t.kiem_dai("tep", &ds, it, nhieu);
    let mut ra = Vec::with_capacity(ds.len());
    for mut c in ds {
        let duong = c.chu("duong", &chu(1, 600));
        let duong = c.bat_buoc("duong", duong);
        let sha = c.chu("sha256", &chu_mau(&SHA));
        let sha = c.bat_buoc("sha256", sha);
        t.nhan_con(c);
        ra.push(TepQuet { duong, sha });
    }
    ra
}

/// Kết quả của `ho_so_quet.ghi`.
#[derive(Serialize)]
pub(super) struct Kq4 {
    pub them: i64,
    pub thay: i64,
    pub giu: i64,
    pub bo: i64,
}

/// `ho_so_quet.ghi(phien, db, loai, don_vi, cac_tep, nguoi, bo_khac)`: cac_tep [(đường dẫn đã chuẩn hóa, sha256, số byte)] — tệp đã trong kho.
pub(super) async fn ghi_ho_so_quet(
    g: &mut Ghi<'_>,
    db: i64,
    loai: &str,
    ten_dv: &str,
    cac_tep: &[(String, &str, i64)],
    bo_khac: bool,
) -> Kq<Kq4> {
    let mut co: HashMap<String, (i64, i64)> = HashMap::new();
    for r in sqlx::query("SELECT id, duong, tep_id FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3")
        .bind(db)
        .bind(loai)
        .bind(ten_dv)
        .fetch_all(&mut *g.kn)
        .await?
    {
        co.insert(r.try_get("duong")?, (r.try_get("id")?, r.try_get("tep_id")?));
    }
    let mut kq = Kq4 {
        them: 0,
        thay: 0,
        giu: 0,
        bo: 0,
    };
    let mut da = HashSet::new();
    for (duong, sha, so_byte) in cac_tep {
        if !da.insert(duong.clone()) {
            continue;
        }
        let tid = tep_id(g, sha, *so_byte).await?;
        match co.get(duong) {
            None => {
                sqlx::query(
                    "INSERT INTO ho_so_quet (dia_ban_id, loai, don_vi, duong, tep_id, nguoi_tao_id) VALUES ($1, $2, $3, $4, $5, $6)",
                )
                .bind(db)
                .bind(loai)
                .bind(ten_dv)
                .bind(duong)
                .bind(tid)
                .bind(g.ai.nguoi_id)
                .execute(&mut *g.kn)
                .await?;
                kq.them += 1;
            }
            Some((id, cu)) if *cu != tid => {
                sqlx::query("UPDATE ho_so_quet SET tep_id = $2 WHERE id = $1")
                    .bind(id)
                    .bind(tid)
                    .execute(&mut *g.kn)
                    .await?;
                kq.thay += 1;
            }
            Some(_) => kq.giu += 1,
        }
    }
    if bo_khac {
        let bo: Vec<i64> = co.iter().filter(|(d, _)| !da.contains(*d)).map(|(_, (id, _))| *id).collect();
        if !bo.is_empty() {
            sqlx::query("DELETE FROM ho_so_quet WHERE id = ANY($1)")
                .bind(&bo)
                .execute(&mut *g.kn)
                .await?;
            kq.bo = i64::try_from(bo.len()).unwrap_or(i64::MAX);
        }
    }
    Ok(kq)
}

/// PUT /api/v1/nhap/dia-ban/{id}/ho-so-quet {loai, don_vi, tep: [{duong, sha256}], bo_khac?} → {them, thay, giu, bo} (ho_so_quet.ghi).
pub async fn ho_so_quet(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        loai: &'a str,
        don_vi: &'a str,
        #[serde(flatten)]
        kq: &'a Kq4,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let loai = t.chon("loai", &["gcn", "ddk"]);
    let loai = t.mac_dinh("loai", loai, "gcn");
    let don_vi = t.chu("don_vi", &chu(1, 200));
    let don_vi = t.bat_buoc("don_vi", don_vi);
    let tep = doc_tep_quet(&mut t, 0, 20000);
    let bo_khac = t.co_khong("bo_khac");
    let bo_khac = t.mac_dinh("bo_khac", bo_khac, false);
    t.xong()?;
    let goc = kho(g)?;
    dia_ban(g, db).await?;
    let loi_dv = loi::chu::loi_don_vi(&don_vi);
    if !loi_dv.is_empty() {
        return Err(sai(&loi_dv, "don_vi"));
    }
    let cac: Vec<&str> = tep.iter().map(|x| x.sha.as_str()).collect();
    let thieu = thieu(g, &goc, &cac);
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let mut cac_tep = Vec::with_capacity(tep.len());
    for x in &tep {
        cac_tep.push((x.duong.as_str(), x.sha.as_str(), kho_co_byte(&goc, &x.sha)?));
    }
    // ho_so_quet.ghi: mọi đường dẫn chuẩn hóa được thì mới ghi (ValueError giữa chừng của bản Python → 422 kèm repr: nhường)
    let cac_tep = cac_tep
        .into_iter()
        .map(|(d, s, c)| Ok((chuan_duong(d)?, s, c)))
        .collect::<Kq<Vec<_>>>()?;
    let ten_dv = loi::chu::ten_don_vi(&don_vi);
    let kq = ghi_ho_so_quet(g, db, loai, &ten_dv, &cac_tep, bo_khac).await?;
    if kq.them > 0 || kq.thay > 0 || kq.bo > 0 {
        let sau = Sau {
            loai,
            don_vi: &don_vi,
            kq: &kq,
        };
        ghi_day_len(g, "ho_so_quet", db, &sau).await?;
        phat(g, "sua", "ho_so_quet", db, db, &sau).await?;
    }
    tra(StatusCode::OK, &kq)
}

/// Kết quả của `tep_dia_ban.ghi`.
#[derive(Serialize)]
pub(super) struct Kq3 {
    pub them: i64,
    pub thay: i64,
    pub giu: i64,
}

/// `tep_dia_ban.ghi(phien, db, cac_tep, nguoi)`: cac_tep [(đường dẫn đã chuẩn hóa, sha256, số byte)] — tệp đã trong kho; người sửa là người gọi.
pub(super) async fn ghi_cay(g: &mut Ghi<'_>, db: i64, cac_tep: &[(&str, &str, i64)], viec: Option<i64>) -> Kq<Kq3> {
    let mut kq = Kq3 { them: 0, thay: 0, giu: 0 };
    for (duong, sha, co) in cac_tep {
        let tid = tep_id(g, sha, *co).await?;
        let bg = sqlx::query("SELECT id, tep_id, phien_ban FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = $2 FOR UPDATE")
            .bind(db)
            .bind(duong)
            .fetch_optional(&mut *g.kn)
            .await?;
        match bg {
            None => {
                sqlx::query("INSERT INTO tep_dia_ban (dia_ban_id, duong, tep_id, nguoi_sua_id, viec_id) VALUES ($1, $2, $3, $4, $5)")
                    .bind(db)
                    .bind(duong)
                    .bind(tid)
                    .bind(g.ai.nguoi_id)
                    .bind(viec)
                    .execute(&mut *g.kn)
                    .await?;
                kq.them += 1;
            }
            Some(r) if r.try_get::<i64, _>("tep_id")? != tid => {
                sqlx::query(
                    "UPDATE tep_dia_ban SET tep_id = $2, phien_ban = $3, nguoi_sua_id = $4, viec_id = $5, sua_luc = now() WHERE id = $1",
                )
                .bind(r.try_get::<i64, _>("id")?)
                .bind(tid)
                .bind(r.try_get::<i32, _>("phien_ban")? + 1)
                .bind(g.ai.nguoi_id)
                .bind(viec)
                .execute(&mut *g.kn)
                .await?;
                kq.thay += 1;
            }
            Some(_) => kq.giu += 1,
        }
    }
    Ok(kq)
}

/// PUT /api/v1/nhap/dia-ban/{id}/tep {tep: [{duong, sha256}], ghi_de_bao_cao_ngay?} → {them, thay, giu} (tep_dia_ban.ghi). File
/// bao_cao_ngay/ (so với bản sửa ở tab Báo cáo ngày, hẹn đồng bộ Google Sheet nền) → nhường.
pub async fn tep_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        #[serde(flatten)]
        kq: &'a Kq3,
        tep: Vec<&'a str>,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let tep = doc_tep_quet(&mut t, 1, 5000);
    let ghi_de = t.co_khong("ghi_de_bao_cao_ngay");
    let _ = t.mac_dinh("ghi_de_bao_cao_ngay", ghi_de, false);
    t.xong()?;
    let goc = kho(g)?;
    dia_ban(g, db).await?;
    let cac: Vec<&str> = tep.iter().map(|x| x.sha.as_str()).collect();
    let thieu = thieu(g, &goc, &cac);
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let tep = tep
        .iter()
        .map(|x| Ok((chuan_duong(&x.duong)?, x.sha.as_str())))
        .collect::<Kq<Vec<_>>>()?;
    if tep.iter().any(|(d, _)| d.starts_with(THU_MUC_BAO_CAO_NGAY)) {
        return Err(Loi::Nhuong("có file bao_cao_ngay/ (giữ bản web, hẹn đồng bộ Google Sheet nền)"));
    }
    let mut cac_tep = Vec::with_capacity(tep.len());
    for (d, s) in &tep {
        cac_tep.push((d.as_str(), *s, kho_co_byte(&goc, s)?));
    }
    let kq = ghi_cay(g, db, &cac_tep, None).await?;
    if kq.them > 0 || kq.thay > 0 {
        let sau = Sau {
            kq: &kq,
            tep: tep.iter().take(50).map(|(d, _)| d.as_str()).collect(),
        };
        ghi_day_len(g, "tep_dia_ban", db, &sau).await?;
        phat(g, "sua", "tep_dia_ban", db, db, &kq).await?;
    }
    tra(StatusCode::OK, &kq)
}
