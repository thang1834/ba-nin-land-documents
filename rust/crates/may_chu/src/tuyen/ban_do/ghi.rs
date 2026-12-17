//! Phần đọc của trang Bản đồ mà tuyến ghi quy chủ dùng (`tuyen_ghi/quy_chu.rs`: PUT …/ban-do/quy-chu, Thông tin chủ của trang Nhập đơn),
//! chạy trong giao dịch của tuyến ghi: tìm thửa (trung_tam/ban_do.tim_thua), dữ liệu ghép KHÔNG cất vào nhớ (`du_lieu(…, nho=False)`
//! — giao dịch có thể vừa ghi quy_chu_sua chưa commit), tab Quy chủ của thẻ (`_the`), thuộc tính GeoJSON của thửa (`_props`).
//! Trả [`J`] (gửi được qua điểm chờ); [`V`] chỉ sống trong phần tính đồng bộ.

use std::sync::Arc;

use loi::gia::{Tu, V};
use loi::py;
use loi::ui_core::ban_do as bd;
use sqlx::{PgConnection, Row};

use super::du_lieu::{self, DongB1, DuLieu};
use super::json::{self, J};
use super::{TAI_LAI, cac_bo, chon_tdp, doc_to, ghep, hai_cap, ma_gia_tri, moc, nhuong, quy_doi, sai, the, tinh, trong};
use crate::loi_api::{Kq, Loi};

/// Thửa đã tìm: số tờ (JSON tờ), thửa (JSON), mã bộ của tờ, mã tờ-thửa.
pub(crate) struct Thua {
    pub so: J,
    pub thua: J,
    pub ma_bo: String,
    pub ma: String,
}

/// quy_doi(db) của địa bàn.
pub(crate) async fn quy_doi_cua(kn: &mut PgConnection, db: i64) -> Kq<J> {
    let r = sqlx::query("SELECT ma, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_one(&mut *kn)
        .await?;
    quy_doi(&r.try_get::<String, _>("ma")?, r.try_get("ch")?)
}

/// ban_do.chon_tdp
pub(crate) async fn tdp(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<String> {
    chon_tdp(kn, db, tdp).await
}

/// ban_do.tim_thua: tờ / thửa ngoài danh sách → 422.
pub(crate) async fn tim_thua(kn: &mut PgConnection, db: i64, qd: &J, so_to: &str, ma: &str, cach: &str) -> Kq<Thua> {
    let cb = cac_bo(kn, db).await?;
    let chinh = cb.can_bo()?.to_string();
    let (so_to, ma_bo, to_file, hc_co) = {
        let qd = qd.v();
        match hai_cap(&cb, &qd, cach)? {
            Some(h) => {
                let so_to = trong(so_to, &h.xep.iter().map(String::as_str).collect::<Vec<_>>(), "so_to", TAI_LAI)?;
                let (m, f) = h.dau(&so_to)?;
                (so_to, m, f, true)
            }
            None => {
                let so_to = trong(
                    so_to,
                    &cb.cua(&chinh).iter().map(String::as_str).collect::<Vec<_>>(),
                    "so_to",
                    TAI_LAI,
                )?;
                (so_to.clone(), chinh.clone(), so_to, false)
            }
        }
    };
    let (id, sha) = cb.tep.get(&(ma_bo.clone(), to_file)).cloned().ok_or(Loi::Nhuong("thiếu tờ"))?;
    let b = doc_to(kn, id, &sha).await?;
    let ma = py::cat(&py::nfc(ma)).to_string();
    let j = json::doc(&b)?;
    let thua = match j.lay("thua") {
        Some(J::Ds(d)) if matches!(j, J::Tu(_)) => d,
        _ => return Err(Loi::Nhuong("JSON tờ thiếu danh sách thửa")),
    };
    let so = if hc_co {
        nhuong(bd::so_to_json(&V::from(so_to.as_str())))?
    } else {
        j.lay("to").ok_or(Loi::Nhuong("tờ thiếu số tờ"))?.v()
    };
    let mut tim = None;
    for t in thua {
        if !matches!(t, J::Tu(_)) {
            return Err(Loi::Nhuong("thửa không phải dict"));
        }
        let s = t.lay("so_thua").map_or(V::Rong, J::v);
        if !s.rong() && nhuong(bd::ma_to_thua(&so, &s))? == ma {
            tim = Some(t.clone());
            break;
        }
    }
    match tim {
        Some(t) if !ma.is_empty() => Ok(Thua {
            so: J::tu_v(&so)?,
            thua: t,
            ma_bo,
            ma,
        }),
        _ => {
            let dau: String = ma.chars().take(30).collect();
            Err(sai(
                "ma",
                &format!("Không có thửa {dau} trên tờ {so_to} — tải lại trang rồi chọn lại."),
            ))
        }
    }
}

/// ban_do.du_lieu(…, nho=False): đọc nhớ đệm khi cùng mốc, không cất bản vừa tính.
pub(crate) async fn du_lieu_ghi(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<Arc<DuLieu>> {
    let m = moc(kn, db).await?;
    if let Some(d) = du_lieu::lay_dl(db, tdp, &m) {
        return Ok(d);
    }
    let b1 = match du_lieu::lay_b1(db, &m) {
        Some(b) => b,
        None => {
            let mut dong: Vec<DongB1> = Vec::new();
            for r in sqlx::query(
                "SELECT tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri::text AS gt FROM phan_loai_thua WHERE dia_ban_id = $1 ORDER BY thu_tu_tdp, id",
            )
            .bind(db)
            .fetch_all(&mut *kn)
            .await?
            {
                dong.push((
                    r.try_get("tdp")?,
                    r.try_get("thu_tu_tdp")?,
                    r.try_get("phien")?,
                    r.try_get("ma_to_thua")?,
                    json::doc(r.try_get::<String, _>("gt")?.as_bytes())?,
                ));
            }
            // phan_loai_thua không đổi trong tuyến ghi quy chủ: bản theo mốc của nó cất được như lượt đọc
            let b = Arc::new(tinh(|| du_lieu::nhom_b1(dong)));
            du_lieu::cat_b1(db, &m, Arc::clone(&b));
            b
        }
    };
    let qt = ma_gia_tri(
        kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_thua WHERE dia_ban_id = $1",
        db,
    )
    .await?;
    let qs = ma_gia_tri(
        kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_sua WHERE dia_ban_id = $1",
        db,
    )
    .await?;
    Ok(Arc::new(tinh(|| du_lieu::tinh(m, tdp, &b1, &qt, &qs))?))
}

/// ban_do._the: tab Quy chủ của thửa (người sửa trên máy chủ đọc trong giao dịch).
pub(crate) async fn the_cua(kn: &mut PgConnection, db: i64, t: &Thua, dl: &DuLieu) -> Kq<J> {
    let sua = sqlx::query(
        "SELECT n.ho_ten, n.email, q.gia_tri::text AS gt FROM nguoi_dung n JOIN quy_chu_sua q ON q.nguoi_dung_id = n.id
          WHERE q.dia_ban_id = $1 AND q.ma_to_thua = $2 LIMIT 1",
    )
    .bind(db)
    .bind(&t.ma)
    .fetch_optional(&mut *kn)
    .await?;
    let sua = match sua {
        Some(r) => Some((
            r.try_get::<Option<String>, _>("ho_ten")?,
            r.try_get::<String, _>("email")?,
            json::doc(r.try_get::<String, _>("gt")?.as_bytes())?,
        )),
        None => None,
    };
    tinh(|| -> Kq<J> {
        let mut tj = Tu::default();
        tj.dat("to", t.so.v());
        J::tu_v(&V::Tu(the(&tj, t.thua.v(), dl, sua.as_ref())?))
    })
}

/// ban_do._props: thuộc tính GeoJSON mới của thửa (None khi thửa không có tọa độ).
pub(crate) fn props(t: &Thua, dl: &DuLieu) -> Kq<J> {
    tinh(|| -> Kq<J> {
        let mut mot = Tu::default();
        mot.dat("to", t.so.v());
        mot.dat("thua", vec![t.thua.v()]);
        let g = ghep(&mot, dl, &dl.tdp)?;
        let gj = nhuong(bd::geojson(&g, &V::from(t.ma_bo.as_str())))?;
        let p = match gj {
            V::Tu(x) => x.lay("features").cloned().unwrap_or(V::Rong),
            _ => return Err(Loi::Nhuong("GeoJSON không phải dict")),
        };
        match p {
            V::Ds(ds) => match ds.first() {
                None => Ok(J::Rong),
                Some(V::Tu(f)) => J::tu_v(f.lay("properties").ok_or(Loi::Nhuong("thiếu properties"))?),
                Some(_) => Err(Loi::Nhuong("feature không phải dict")),
            },
            _ => Err(Loi::Nhuong("features không phải danh sách")),
        }
    })
}

/// `T.chuan_so` của một chữ.
pub(crate) fn chuan_so_chu(s: &str) -> Kq<String> {
    super::chuan_so(Some(&V::from(s)))
}

/// Ô của tab Quy chủ trên thẻ → cột (ban_do.O_QUY_CHU).
pub(crate) const O_QUY_CHU: [(&str, &str); 2] = super::O_QUY_CHU;

/// ban_do.du_lieu(…) có nhớ (lượt chưa ghi quy chủ trong giao dịch này — như bản Python gọi nho=True).
pub(crate) async fn du_lieu_doc(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<Arc<DuLieu>> {
    super::du_lieu(kn, db, tdp).await
}

/// {TDP: phiên} của dữ liệu ghép dạng dict.
pub(crate) fn dot_tu(dl: &DuLieu) -> Tu {
    let mut t = Tu::default();
    for (k, v) in &dl.dot {
        match t.0.iter_mut().find(|(x, _)| x == k) {
            Some(x) => x.1 = V::from(v.as_str()),
            None => t.0.push((std::borrow::Cow::Owned(k.clone()), V::from(v.as_str()))),
        }
    }
    t
}
