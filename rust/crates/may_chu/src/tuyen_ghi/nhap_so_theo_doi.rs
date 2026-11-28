//! PUT /api/v1/nhap/dia-ban/{id}/so-theo-doi (routers/nhap.so_theo_doi): sổ theo dõi của máy quản trị (`day_len`) vào `theo_doi_thua` —
//! như `theo_doi.nhap_so`: sổ đã có dòng mà không `ghi_de` → 422 `khong_nhap_duoc`; sổ trống thì thêm cả sổ (dòng thêm không vào lịch sử —
//! `bo_them`); có thì so theo (tab, Mã tờ-thửa): xóa thửa không còn (lô 5.000 id), sửa thửa khác (giữ id, `phien_ban` + 1), thêm thửa mới.
//! Ô ghi như `tracker_io._s` (NFC, bỏ khoảng trắng hai đầu, ô rỗng không lưu), `khoa_tim` / `da_nop_gcn` / `da_nop_don` tính lại bằng quy
//! tắc dùng chung (`loi::ui_core::so_theo_doi`). Một dòng nhật ký `nhap` không người làm + sự kiện `nhap`, rồi dòng `day_len`.
//!
//! Nhường Python: lỗi lồng trong `theo_tab` (giá trị không phải danh sách dict), ô kiểu danh sách / dict (`str()` của Python), Mã tờ-thửa
//! dài hơn 80 ký tự / có NUL, ô có NUL (Python lỗi CSDL) — mọi chỗ nhường đều trước lần ghi đầu (DELETE lô đầu), ô sổ đang có trên máy chủ
//! không phải chữ.

use std::collections::HashMap;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ui_core::o::nfc_none;
use loi::ui_core::so_theo_doi::{KEY, da_nop_don, da_nop_gcn, khoa_tim};
use sqlx::Row;

use super::nhap::{bang, cot_j, day_len, jsonb, sai};
use super::nhap_chung::{khong_nhap_duoc, nhat_ky_khong_nguoi, vua_cot};
use super::tra_v::{dat, in_ra};
use super::{Ghi, TraLoi, tra};
use crate::bang_py::{SO_COT, SO_TAB};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::{self as bj, J};

/// theo_doi.LO_KHOA
const LO_KHOA: usize = 5000;
/// Số dòng mỗi câu INSERT (unnest) — như lô 2.000 của bản Python.
const LO: usize = 2000;

/// Một bản ghi sẽ ghi (các cột COT_GHI + khóa).
struct BanGhi {
    tab: String,
    ma: String,
    thu_tu: i32,
    gia_tri: J,
    /// chữ JSONB của `gia_tri`, tính lúc dựng: ô có NUL nhường trước lần ghi đầu (DELETE / UPDATE / INSERT)
    gia_tri_s: String,
    khoa_tim: String,
    gcn: bool,
    don: bool,
}

/// `_tu_dong(dong)`: gia_tri = {cột: _s(ô)} các ô khác '' (mọi cột của sổ trừ STT, Kiểm tra) + ba cột tính sẵn.
fn tu_dong(dong: &Tu) -> Kq<(J, String, bool, bool)> {
    let mut gt = Tu::default();
    for c in SO_COT.iter().filter(|c| **c != "STT" && **c != "Kiểm tra") {
        let v = nfc_none(dong.lay(c).unwrap_or(&V::Rong))?;
        if !v.is_empty() {
            dat(&mut gt, c, V::Chu(v));
        }
    }
    let j = J::tu_v(&V::Tu(gt.clone()))?;
    Ok((j, khoa_tim(&gt)?, da_nop_gcn(&gt)?, da_nop_don(&gt)?))
}

/// Thân SoVao → theo_tab (thứ tự khóa như dict) dạng J; không phải dict → lỗi của trường; giá trị không phải danh sách dict → nhường.
fn theo_tab(t: &mut super::than::Than) -> Kq<Vec<(Box<str>, Vec<J>)>> {
    let Some(v) = t.tho_gt("theo_tab").filter(|v| v.get().trim_start().starts_with('{')) else {
        t.sai("theo_tab");
        return Ok(Vec::new());
    };
    let J::Tu(cap) = bj::doc(v.get().as_bytes())? else {
        return Err(Loi::Nhuong("dict đọc không được"));
    };
    cap.into_iter()
        .map(|(k, v)| match v {
            J::Ds(ds) if ds.iter().all(|x| matches!(x, J::Tu(_))) => Ok((k, ds)),
            _ => Err(Loi::Nhuong("sheet không phải danh sách dict (lỗi lồng của pydantic)")),
        })
        .collect()
}

pub async fn so_theo_doi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let cac_tab = theo_tab(&mut t)?;
    let co = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", co, false);
    t.xong()?;
    if cac_tab.is_empty() || cac_tab.iter().any(|(k, _)| !SO_TAB.iter().any(|(x, _)| x == &k.as_ref())) {
        let ten: Vec<&str> = SO_TAB.iter().map(|x| x.0).collect();
        return Err(sai(&format!("Sổ theo dõi chỉ có các sheet {}.", ten.join(", ")), "theo_tab"));
    }
    let ma_db: Option<String> = sqlx::query_scalar("SELECT ma FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    let ma_db = ma_db.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let co: i64 = sqlx::query_scalar("SELECT count(*) FROM theo_doi_thua WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_one(&mut *g.kn)
        .await?;
    if co > 0 && !ghi_de {
        return Err(khong_nhap_duoc(&format!(
            "Sổ theo dõi của {ma_db} trong CSDL đã có {co} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần mọi người đã sửa ở đó) và nhập lại từ file: thêm --ghi-de."
        )));
    }
    let mut kq: Vec<(String, usize)> = Vec::new();
    let mut ban_ghi: Vec<BanGhi> = Vec::new();
    for (tab, ds) in &cac_tab {
        let mut da_gap = std::collections::HashSet::new();
        for (i, d) in ds.iter().enumerate() {
            let J::Tu(cap) = d else {
                return Err(Loi::Nhuong("dòng không phải dict"));
            };
            let dong = bj::tu_v(cap);
            let khoa = nfc_none(dong.lay(KEY).unwrap_or(&V::Rong))?;
            if khoa.is_empty() || da_gap.contains(&khoa) {
                let ly_do = if khoa.is_empty() {
                    "trống Mã tờ-thửa"
                } else {
                    "Mã tờ-thửa trùng với dòng phía trên"
                };
                return Err(khong_nhap_duoc(&format!(
                    "Sổ theo dõi, sheet \"{tab}\", dòng {}: {ly_do} — sửa trong Excel rồi nhập lại.",
                    i + 2
                )));
            }
            vua_cot(&khoa, 80)?;
            da_gap.insert(khoa.clone());
            let (gia_tri, khoa_tim, gcn, don) = tu_dong(&dong)?;
            let gia_tri_s = jsonb(&gia_tri)?;
            ban_ghi.push(BanGhi {
                tab: tab.to_string(),
                ma: khoa,
                thu_tu: i32::try_from(i).map_err(|_| Loi::Nhuong("sổ quá dài"))?,
                gia_tri,
                gia_tri_s,
                khoa_tim,
                gcn,
                don,
            });
        }
        match kq.iter_mut().find(|x| x.0 == tab.as_ref()) {
            Some(x) => x.1 = ds.len(),
            None => kq.push((tab.to_string(), ds.len())),
        }
    }
    let (mut so_sua, mut so_xoa) = (0usize, 0usize);
    let them: Vec<&BanGhi> = if co > 0 {
        // _so_voi_csdl: khóa cả sổ, so theo (tab, Mã tờ-thửa)
        let rows = sqlx::query(
            "SELECT id, tab, ma_to_thua, thu_tu, gia_tri::text AS gia_tri, khoa_tim, da_nop_gcn, da_nop_don FROM theo_doi_thua
              WHERE dia_ban_id = $1 ORDER BY id FOR UPDATE",
        )
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?;
        let mut cu: Vec<(i64, i32, J, String, bool, bool)> = Vec::with_capacity(rows.len());
        let mut cho: HashMap<(String, String), usize> = HashMap::new();
        for r in &rows {
            cho.insert((r.try_get("tab")?, r.try_get("ma_to_thua")?), cu.len());
            cu.push((
                r.try_get("id")?,
                r.try_get("thu_tu")?,
                cot_j(r, "gia_tri")?.unwrap_or(J::Rong),
                r.try_get("khoa_tim")?,
                r.try_get("da_nop_gcn")?,
                r.try_get("da_nop_don")?,
            ));
        }
        let mut con = vec![true; cu.len()];
        let (mut them, mut sua) = (Vec::new(), Vec::new());
        for b in &ban_ghi {
            match cho.remove(&(b.tab.clone(), b.ma.clone())).and_then(|i| cu.get(i).map(|c| (i, c))) {
                None => them.push(b),
                Some((i, c)) => {
                    if let Some(x) = con.get_mut(i) {
                        *x = false;
                    }
                    if c.1 != b.thu_tu || !bang(&c.2, &b.gia_tri)? || c.3 != b.khoa_tim || c.4 != b.gcn || c.5 != b.don {
                        sua.push((c.0, b));
                    }
                }
            }
        }
        let xoa: Vec<i64> = cu.iter().zip(&con).filter(|(_, x)| **x).map(|(c, _)| c.0).collect();
        for lo in xoa.chunks(LO_KHOA) {
            sqlx::query("DELETE FROM theo_doi_thua WHERE id = ANY($1)")
                .bind(lo)
                .execute(&mut *g.kn)
                .await?;
        }
        for (id, b) in &sua {
            sqlx::query(
                "UPDATE theo_doi_thua SET thu_tu = $2, gia_tri = $3::jsonb, khoa_tim = $4, da_nop_gcn = $5, da_nop_don = $6,
                        phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
            )
            .bind(id)
            .bind(b.thu_tu)
            .bind(&b.gia_tri_s)
            .bind(&b.khoa_tim)
            .bind(b.gcn)
            .bind(b.don)
            .execute(&mut *g.kn)
            .await?;
        }
        (so_sua, so_xoa) = (sua.len(), xoa.len());
        them
    } else {
        sqlx::query("SELECT set_config('banin.bo_them', '1', true)")
            .execute(&mut *g.kn)
            .await?;
        ban_ghi.iter().collect()
    };
    for lo in them.chunks(LO) {
        let (mut tab, mut ma, mut thu_tu, mut gt, mut kt, mut gcn, mut don) =
            (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
        for b in lo {
            tab.push(b.tab.as_str());
            ma.push(b.ma.as_str());
            thu_tu.push(b.thu_tu);
            gt.push(b.gia_tri_s.as_str());
            kt.push(b.khoa_tim.as_str());
            gcn.push(b.gcn);
            don.push(b.don);
        }
        sqlx::query(
            "INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri, khoa_tim, da_nop_gcn, da_nop_don)
             SELECT $1, a, b, c, d::jsonb, e, f, h FROM unnest($2::text[], $3::text[], $4::int4[], $5::text[], $6::text[], $7::bool[], $8::bool[])
                    WITH ORDINALITY AS x(a, b, c, d, e, f, h, i) ORDER BY i",
        )
        .bind(db)
        .bind(&tab)
        .bind(&ma)
        .bind(&thu_tu)
        .bind(&gt)
        .bind(&kt)
        .bind(&gcn)
        .bind(&don)
        .execute(&mut *g.kn)
        .await?;
    }
    if co == 0 {
        sqlx::query("SELECT set_config('banin.bo_them', '', true)")
            .execute(&mut *g.kn)
            .await?;
    }
    let so_them = them.len();
    let (truoc, sau, su_kien, day, than) = in_json(&kq, co, so_them, so_sua, so_xoa, ghi_de)?;
    nhat_ky_khong_nguoi(g, "nhap", "theo_doi", Some(db.to_string()), truoc, Some(sau), db).await?;
    g.phat_v("nhap", "theo_doi", &db.to_string(), db, su_kien).await?;
    g.nhat_ky_v("day_len", "theo_doi", Some(db.to_string()), None, Some(day), Some(db))
        .await?;
    Ok(TraLoi {
        than: than.into_bytes(),
        ..tra(StatusCode::OK, &())?
    })
}

/// Chữ JSON (V có Rc, không qua điểm chờ): trước, sau của nhật ký `nhap`; sự kiện; dòng `day_len`; trả lời.
type Chu5 = (Option<String>, String, String, String, String);

fn in_json(kq: &[(String, usize)], co: i64, them: usize, sua: usize, xoa: usize, ghi_de: bool) -> Kq<Chu5> {
    let so = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
    let mut theo = Tu::default();
    for (k, n) in kq {
        dat(&mut theo, k, so(*n));
    }
    let truoc = (co > 0)
        .then(|| {
            let mut t = Tu::default();
            t.dat("so_dong", V::So(co));
            in_ra(&V::Tu(t))
        })
        .transpose()?;
    let mut tom_tat = Tu::default();
    tom_tat.dat("so_dong", V::Tu(theo.clone()));
    tom_tat.dat("ghi_de", V::Dung(co > 0));
    let mut sau = tom_tat.clone();
    sau.dat("them", so(them));
    sau.dat("sua", so(sua));
    sau.dat("xoa", so(xoa));
    let mut day = Tu::default();
    day.dat("so_dong", V::Tu(theo.clone()));
    day.dat("ghi_de", V::Dung(ghi_de));
    let mut ra = Tu::default();
    ra.dat("so_dong", V::Tu(theo));
    Ok((
        truoc,
        in_ra(&V::Tu(sau))?,
        in_ra(&V::Tu(tom_tat))?,
        in_ra(&V::Tu(day))?,
        in_ra(&V::Tu(ra))?,
    ))
}
