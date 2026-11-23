//! PATCH /api/v1/so-theo-doi/{id} (routers/so_theo_doi.sua_dong, theo trung_tam/theo_doi.py: kiem_thay_doi, gia_tri_sau, ra_dong).
//! Các tuyến Google Sheet / chia sẻ ở lại Python (gọi Drive).

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ui_core::o::nfc_none;
use loi::ui_core::so_theo_doi as so;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::tra_v::{self, dat};
use super::{Ghi, TraLoi};
use crate::bang_py::SO_COT;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::J;

const DOI_TUONG: &str = "theo_doi_thua";
const STT: &str = "STT";
const KIEM_TRA: &str = "Kiểm tra";
const I32: (i64, i64) = (i32::MIN as i64, i32::MAX as i64);

/// Một dòng sổ đọc từ CSDL.
struct Dong {
    id: i64,
    dia_ban_id: i64,
    tab: String,
    ma_to_thua: String,
    thu_tu: i32,
    phien_ban: i32,
    /// gia_tri (dict) — giá trị không phải chữ: nhường (str() của Python khác dạng JSON).
    gia_tri: Vec<(String, String)>,
}

const COT: &str = "SELECT id, dia_ban_id, tab, ma_to_thua, thu_tu, phien_ban, gia_tri::text AS gt FROM theo_doi_thua WHERE id = $1";

fn doc(r: &PgRow) -> Kq<Dong> {
    let gt = tra_v::cot_j(r, "gt")?.unwrap_or(J::Tu(Vec::new()));
    let J::Tu(cap) = gt else {
        return Err(Loi::Nhuong("gia_tri không phải dict"));
    };
    let gia_tri = cap
        .into_iter()
        .map(|(k, v)| match v {
            J::Chu(s) => Ok((k.to_string(), s.to_string())),
            _ => Err(Loi::Nhuong("ô sổ không phải chữ")),
        })
        .collect::<Kq<_>>()?;
    Ok(Dong {
        id: r.try_get("id")?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        tab: r.try_get("tab")?,
        ma_to_thua: r.try_get("ma_to_thua")?,
        thu_tu: r.try_get("thu_tu")?,
        phien_ban: r.try_get("phien_ban")?,
        gia_tri,
    })
}

impl Dong {
    fn lay(&self, c: &str) -> &str {
        self.gia_tri.iter().find(|(k, _)| k == c).map_or("", |x| x.1.as_str())
    }

    /// theo_doi.ra_dong: mọi cột theo thứ tự sổ (STT, Kiểm tra cuối) + id, tab, phien_ban.
    fn ra(&self) -> Kq<V> {
        let mut t = Tu::default();
        for c in SO_COT.iter().filter(|c| **c != STT && **c != KIEM_TRA) {
            dat(&mut t, c, V::from(self.lay(c)));
        }
        dat(&mut t, STT, V::from((i64::from(self.thu_tu) + 1).to_string()));
        let kiem = so::check_rules(&t)?;
        dat(&mut t, KIEM_TRA, V::from(kiem));
        t.dat("id", self.id);
        t.dat("tab", self.tab.as_str());
        t.dat("phien_ban", i64::from(self.phien_ban));
        Ok(V::Tu(t))
    }
}

/// tracker_io._s
fn s(v: &str) -> Kq<String> {
    Ok(nfc_none(&V::from(v))?)
}

pub async fn sua_dong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", I32.0, I32.1);
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let thay_doi = t.tu_dien_chu("thay_doi", 1);
    let thay_doi = t.bat_buoc("thay_doi", thay_doi);
    t.xong()?;
    let Some(r) = sqlx::query(COT).bind(id).fetch_optional(&mut *g.kn).await? else {
        return Err(khong_co("Không có dòng này trong sổ theo dõi."));
    };
    let bg = doc(&r)?;
    g.kiem_quyen(bg.dia_ban_id, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    if phien_ban != i64::from(bg.phien_ban) {
        let cau = "Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.";
        return tra_v::loi(StatusCode::CONFLICT, "du_lieu_doi", cau, vec![("hien_tai", bg.ra()?)]);
    }
    // kiem_thay_doi
    let sach: Vec<(String, String)> = thay_doi.iter().map(|(c, v)| Ok((c.clone(), s(v)?))).collect::<Kq<_>>()?;
    let loi = {
        let mut doi = Tu::default();
        let cot = tra_v::tu(sach.iter().map(|(c, v)| (c.clone(), V::from(v.as_str()))).collect());
        dat(&mut doi, &bg.ma_to_thua, cot);
        so::validate(&doi)?
    };
    if !loi.is_empty() {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &loi.join("; "),
            vec![("truong", V::from("thay_doi"))],
        );
    }
    let thay: Vec<(String, String)> = sach.into_iter().filter(|(c, v)| v != bg.lay(c)).collect();
    if thay.is_empty() {
        let than = {
            let mut than = Tu::default();
            than.dat("khong_doi", true);
            than.dat("dong", bg.ra()?);
            tra_v::in_ra(&V::Tu(than))?
        };
        return g.tra_lap_v(&lap, StatusCode::OK, than).await;
    }
    // gia_tri_sau: {**gia_tri, **thay_doi} → chỉ cột của sổ, ô khác rỗng (đã chuẩn _s)
    let mut gop = bg.gia_tri.clone();
    for (c, v) in &thay {
        match gop.iter_mut().find(|x| &x.0 == c) {
            Some(x) => x.1.clone_from(v),
            None => gop.push((c.clone(), v.clone())),
        }
    }
    let (khoa_tim, gcn, don, gia_tri) = {
        let mut moi = Tu::default();
        for c in SO_COT.iter().filter(|c| **c != STT && **c != KIEM_TRA) {
            let v = s(gop.iter().find(|x| x.0 == *c).map_or("", |x| x.1.as_str()))?;
            if !v.is_empty() {
                dat(&mut moi, c, V::from(v));
            }
        }
        (
            so::khoa_tim(&moi)?,
            so::da_nop_gcn(&moi)?,
            so::da_nop_don(&moi)?,
            tra_v::in_ra(&V::Tu(moi))?,
        )
    };
    let sau = sqlx::query(
        "UPDATE theo_doi_thua SET gia_tri = $3::jsonb, khoa_tim = $4, da_nop_gcn = $5, da_nop_don = $6, phien_ban = phien_ban + 1,
                sua_luc = now() WHERE id = $1 AND phien_ban = $2 RETURNING id, dia_ban_id, tab, ma_to_thua, thu_tu, phien_ban,
                gia_tri::text AS gt",
    )
    .bind(id)
    .bind(phien_ban)
    .bind(gia_tri)
    .bind(khoa_tim)
    .bind(gcn)
    .bind(don)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(sau) = sau else {
        // dong_bo._con_khong
        return match sqlx::query(COT).bind(id).fetch_optional(&mut *g.kn).await? {
            None => Err(khong_co("Không có bản ghi này (có thể đã bị xóa).")),
            Some(r) => {
                let cau = "Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.";
                tra_v::loi(StatusCode::CONFLICT, "du_lieu_doi", cau, vec![("hien_tai", doc(&r)?.ra()?)])
            }
        };
    };
    let bg2 = doc(&sau)?;
    let (truoc, sau_v, sk, than) = {
        let mut truoc = Tu::default();
        truoc.dat("ma_to_thua", bg2.ma_to_thua.as_str());
        for (c, _) in &thay {
            dat(&mut truoc, c, V::from(bg.lay(c)));
        }
        let sau_v = tra_v::tu(thay.iter().map(|(c, v)| (c.clone(), V::from(v.as_str()))).collect());
        let dong = bg2.ra()?;
        let mut sk = Tu::default();
        sk.dat("tab", bg2.tab.as_str());
        sk.dat("dong", dong.clone());
        let mut than = Tu::default();
        than.dat("khong_doi", false);
        than.dat("dong", dong);
        (
            tra_v::in_ra(&V::Tu(truoc))?,
            tra_v::in_ra(&sau_v)?,
            tra_v::in_ra(&V::Tu(sk))?,
            tra_v::in_ra(&V::Tu(than))?,
        )
    };
    g.nhat_ky_v(
        "sua",
        DOI_TUONG,
        Some(id.to_string()),
        Some(truoc),
        Some(sau_v),
        Some(bg2.dia_ban_id),
    )
    .await?;
    g.phat_v("sua", DOI_TUONG, &id.to_string(), bg2.dia_ban_id, sk).await?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}
