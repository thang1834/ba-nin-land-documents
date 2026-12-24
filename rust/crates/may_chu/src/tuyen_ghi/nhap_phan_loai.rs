//! PUT /api/v1/nhap/dia-ban/{id}/ban-do/phan-loai (routers/nhap.ban_do_phan_loai): kết quả Bước 1 + quy chủ của máy quản trị (`day_len`)
//! — như `ban_do.giu_buoc_1_may_tho` (TDP mà Bước 1 chạy ở máy thợ mới hơn bản gửi lên thì giữ bản máy chủ, khóa `phan_loai:<id>` chung
//! với máy thợ) rồi `ban_do.ap_phan_loai` (thay cả `phan_loai_thua` + `quy_chu_thua`, thêm theo thứ tự TDP / thửa) và `ban_do.bao_doi`
//! (nhật ký `day_len` của người đẩy, kèm `luc` từng phiên — cột Xong lúc của trang Tiến độ — + sự kiện `ban_do`).
//!
//! Nhường Python: lỗi lồng trong `tdp` / `quy_chu` (pydantic báo ở loc lồng), hơn một TDP giữ bản máy chủ hay hai TDP trên máy chủ cùng
//! khóa `chuan_tdp` (thứ tự theo câu SELECT DISTINCT không ORDER BY của bản Python), dòng nhật ký `tho_buoc_1` dạng lạ (bản Python lỗi),
//! mã tờ-thửa dài hơn 80 ký tự / có NUL, giá trị có NUL (PostgreSQL từ chối).

use hyper::StatusCode;
use loi::chu::chuan_tdp;
use loi::gia::{Tu, V};
use sqlx::Row;

use super::nhap::{chu, day_len, jsonb, sai};
use super::nhap_chung::{chu_hoac_rong, la_rong, vua_cot};
use super::than::Than;
use super::tra_v::in_ra;
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio_vn;
use crate::tuyen::ban_do::json::{self as bj, J};

/// Các cặp (khóa, giá trị) của một dict JSON, giữ thứ tự như dict của Python.
type Cap = Vec<(Box<str>, J)>;

/// Số dòng mỗi câu INSERT (unnest).
const LO: usize = 2000;

/// Một TDP của kết quả Bước 1 (TdpVao / dòng giữ của máy chủ).
struct Tdp {
    tdp: String,
    phien: String,
    /// None: TDP giữ bản máy chủ (không có khóa 'luc')
    luc: Option<String>,
    dong: Cap,
}

/// TDP giữ bản máy chủ ({'tdp', 'phien', 'luc'}).
struct Giu {
    tdp: String,
    phien: String,
    luc: String,
}

/// `dict[str, dict]`: đối tượng JSON mà mọi giá trị là đối tượng → các cặp (thứ tự, khóa lặp như dict). Không gửi → None; không phải
/// đối tượng → Err(()) (lỗi của trường); giá trị không phải dict → lỗi lồng (nhường).
fn dict_dict(t: &Than, ten: &str) -> Kq<Option<Result<Cap, ()>>> {
    let Some(v) = t.tho_gt(ten) else { return Ok(None) };
    if !v.get().trim_start().starts_with('{') {
        return Ok(Some(Err(())));
    }
    match bj::doc(v.get().as_bytes())? {
        J::Tu(cap) if cap.iter().all(|(_, x)| matches!(x, J::Tu(_))) => Ok(Some(Ok(cap))),
        _ => Err(Loi::Nhuong("giá trị không phải dict (lỗi lồng của pydantic)")),
    }
}

/// Thân PhanLoaiVao → (các TDP, quy chủ).
fn doc_than(g: &Ghi<'_>) -> Kq<(Vec<Tdp>, Cap)> {
    let mut t = g.than()?;
    let ds = t.ds_con("tdp");
    let ds = t.bat_buoc("tdp", ds);
    t.kiem_dai("tdp", &ds, 0, 500);
    let mut cac = Vec::with_capacity(ds.len());
    for mut c in ds {
        let co = c.chu("tdp", &chu(0, 200));
        let tdp = c.mac_dinh("tdp", co, String::new());
        let co = c.chu("phien", &chu(0, 120));
        let phien = c.mac_dinh("phien", co, String::new());
        let co = c.chu("luc", &chu(0, 40));
        let luc = c.mac_dinh("luc", co, String::new());
        let dong = match dict_dict(&c, "dong")? {
            Some(Ok(d)) => d,
            _ => {
                c.sai("dong");
                Vec::new()
            }
        };
        t.nhan_con(c);
        cac.push(Tdp {
            tdp,
            phien,
            luc: Some(luc),
            dong,
        });
    }
    let quy_chu = match dict_dict(&t, "quy_chu")? {
        None => Vec::new(),
        Some(Ok(d)) => d,
        Some(Err(())) => {
            t.sai("quy_chu");
            Vec::new()
        }
    };
    t.xong()?;
    Ok((cac, quy_chu))
}

/// `ban_do.giu_buoc_1_may_tho` → (TDP để ghi, TDP giữ bản máy chủ).
async fn giu_buoc_1_may_tho(g: &mut Ghi<'_>, db: i64, cac: Vec<Tdp>) -> Kq<(Vec<Tdp>, Vec<Giu>)> {
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("phan_loai:{db}"))
        .execute(&mut *g.kn)
        .await?;
    let mut hien: Vec<(String, String, String)> = Vec::new(); // (khóa chuan_tdp, tdp, phiên)
    for r in sqlx::query("SELECT DISTINCT tdp, phien FROM phan_loai_thua WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?
    {
        let (tdp, phien): (String, String) = (r.try_get("tdp")?, r.try_get("phien")?);
        let k = chuan_tdp(&tdp);
        if hien.iter().any(|x| x.0 == k) {
            return Err(Loi::Nhuong("hai TDP trên máy chủ cùng khóa chuan_tdp (thứ tự SELECT DISTINCT)"));
        }
        hien.push((k, tdp, phien));
    }
    if hien.is_empty() {
        return Ok((cac, Vec::new()));
    }
    // dòng nhật ký 'tho_buoc_1' gần nhất của từng TDP: (phiên, lúc theo giờ Việt Nam)
    let mut tho: Vec<(String, Option<J>, String)> = Vec::new();
    for r in sqlx::query(concat!(
        "SELECT jsonb_typeof(sau) = 'object' AS la_dict, CASE WHEN jsonb_typeof(sau) = 'object' THEN NULL ELSE sau::text END AS khac,
                (sau -> 'phan_loai')::text AS pl, ",
        sql_gio_vn!("luc"),
        " AS luc FROM nhat_ky WHERE dia_ban_id = $1 AND doi_tuong = 'ban_do' AND hanh_dong = 'tho_buoc_1' ORDER BY id DESC"
    ))
    .bind(db)
    .fetch_all(&mut *g.kn)
    .await?
    {
        let doc = |ten: &str| -> Kq<Option<J>> { r.try_get::<Option<String>, _>(ten)?.map(|s| bj::doc(s.as_bytes())).transpose() };
        let pl = if r.try_get::<Option<bool>, _>("la_dict")?.unwrap_or(false) {
            doc("pl")?
        } else {
            match doc("khac")? {
                v if la_rong(v.as_ref()) => None,
                _ => return Err(Loi::Nhuong("nhật ký tho_buoc_1 có sau không phải dict (Python lỗi)")),
            }
        };
        let pl = match pl {
            v if la_rong(v.as_ref()) => J::Tu(Vec::new()),
            Some(x @ J::Tu(_)) => x,
            _ => return Err(Loi::Nhuong("phan_loai của nhật ký tho_buoc_1 không phải dict (Python lỗi)")),
        };
        let k = chuan_tdp(&chu_hoac_rong(pl.lay("tdp"))?);
        if !tho.iter().any(|x| x.0 == k) {
            tho.push((k, pl.lay("phien").cloned(), r.try_get("luc")?));
        }
    }
    // gui = {chuan_tdp(tdp): d}: TDP gửi sau thắng
    let luc_gui = |k: &str| {
        cac.iter()
            .rev()
            .find(|d| chuan_tdp(&d.tdp) == k)
            .map(|d| d.luc.clone().unwrap_or_default())
    };
    let mut giu = Vec::new();
    for (k, t, p) in &hien {
        let Some((_, phien_tho, luc)) = tho.iter().find(|x| x.0 == *k) else {
            continue;
        };
        if phien_tho.as_ref().and_then(J::chu) != Some(p.as_str()) {
            continue;
        }
        if luc_gui(k).is_some_and(|l| l.as_str() > luc.as_str()) {
            continue; // máy quản trị chạy Bước 1 của TDP này sau lượt ở máy thợ → bản của máy quản trị
        }
        giu.push(Giu {
            tdp: t.clone(),
            phien: p.clone(),
            luc: luc.clone(),
        });
    }
    if giu.is_empty() {
        return Ok((cac, giu));
    }
    if giu.len() > 1 {
        return Err(Loi::Nhuong(
            "hơn một TDP giữ bản máy chủ (thứ tự theo SELECT DISTINCT của bản Python)",
        ));
    }
    let khoa_giu: Vec<String> = giu.iter().map(|x| chuan_tdp(&x.tdp)).collect();
    let ten_giu: Vec<String> = giu.iter().map(|x| x.tdp.clone()).collect();
    let mut dong_giu: Vec<(String, Cap)> = ten_giu.iter().map(|t| (t.clone(), Vec::new())).collect();
    for r in sqlx::query(
        "SELECT tdp, ma_to_thua, gia_tri::text AS gia_tri FROM phan_loai_thua WHERE dia_ban_id = $1 AND tdp = ANY($2) ORDER BY id",
    )
    .bind(db)
    .bind(&ten_giu)
    .fetch_all(&mut *g.kn)
    .await?
    {
        let (tdp, ma, gt): (String, String, String) = (r.try_get("tdp")?, r.try_get("ma_to_thua")?, r.try_get("gia_tri")?);
        let gt = bj::doc(gt.as_bytes())?;
        if let Some((_, d)) = dong_giu.iter_mut().find(|x| x.0 == tdp) {
            match d.iter_mut().find(|x| x.0.as_ref() == ma) {
                Some(x) => x.1 = gt,
                None => d.push((ma.into(), gt)),
            }
        }
    }
    let mut ra: Vec<Tdp> = giu
        .iter()
        .zip(dong_giu)
        .map(|(x, (_, dong))| Tdp {
            tdp: x.tdp.clone(),
            phien: x.phien.clone(),
            luc: None,
            dong,
        })
        .collect();
    ra.extend(cac.into_iter().filter(|d| !khoa_giu.contains(&chuan_tdp(&d.tdp))));
    Ok((ra, giu))
}

/// Chữ JSON (V có Rc, không qua điểm chờ): dòng nhật ký `bao_doi`, sự kiện `ban_do`, trả lời
/// `{**kq, 'giu_may_chu', 'canh_bao_nham_so_thua'}` (hậu kiểm #1115 vào nhật ký chỉ khi có cảnh báo).
fn in_ket_qua(
    cac: &[Tdp],
    giu: &[Giu],
    so_thua: usize,
    so_quy_chu: usize,
    canh_bao: &super::nhap_hau_kiem::CanhBao,
) -> Kq<(String, String, String)> {
    let so = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
    let mut kq = Tu::default();
    kq.dat("so_thua", so(so_thua));
    kq.dat("so_tdp", so(cac.len()));
    kq.dat("so_quy_chu", so(so_quy_chu));
    let giu_v = V::Ds(
        giu.iter()
            .map(|x| {
                let mut t = Tu::default();
                t.dat("tdp", V::Chu(x.tdp.clone()));
                t.dat("phien", V::Chu(x.phien.clone()));
                t.dat("luc", V::Chu(x.luc.clone()));
                V::Tu(t)
            })
            .collect(),
    );
    let mut luc = Tu::default();
    for d in cac {
        if let Some(l) = d.luc.as_ref().filter(|l| !l.is_empty()) {
            super::tra_v::dat(&mut luc, &d.phien, V::Chu(l.clone()));
        }
    }
    let mut tom_tat = Tu::default();
    tom_tat.dat("phan_loai", V::Tu(kq.clone()));
    tom_tat.dat("luc", V::Tu(luc));
    if !giu.is_empty() {
        tom_tat.dat("giu_may_chu", giu_v.clone());
    }
    if canh_bao.so > 0 {
        tom_tat.dat("canh_bao_nham_so_thua", canh_bao.v());
    }
    let sau = in_ra(&V::Tu(tom_tat.clone()))?;
    let mut su_kien = Tu::default();
    su_kien.dat("hanh_dong", V::Chu("day_len".into()));
    su_kien.0.extend(tom_tat.0);
    kq.dat("giu_may_chu", giu_v);
    kq.dat("canh_bao_nham_so_thua", canh_bao.v());
    Ok((sau, in_ra(&V::Tu(su_kien))?, in_ra(&V::Tu(kq))?))
}

pub async fn phan_loai(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    day_len(g).await?;
    let db = g.id()?;
    let (cac, quy_chu) = doc_than(g)?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    co.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let mut da = std::collections::HashSet::new();
    if !cac.iter().all(|d| da.insert(d.tdp.as_str())) {
        return Err(sai("Một TDP có hai lần trong danh sách.", "tdp"));
    }
    let (cac, giu) = giu_buoc_1_may_tho(g, db, cac).await?;
    // ap_phan_loai: thay cả bảng
    let (mut tdp, mut thu_tu, mut phien, mut ma, mut gt) = (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for (i, d) in cac.iter().enumerate() {
        for (m, v) in &d.dong {
            vua_cot(m, 80)?;
            tdp.push(d.tdp.as_str());
            thu_tu.push(i32::try_from(i).map_err(|_| Loi::Nhuong("quá nhiều TDP"))?);
            phien.push(d.phien.as_str());
            ma.push(m.as_ref());
            gt.push(jsonb(v)?);
        }
    }
    let mut qc_ma = Vec::with_capacity(quy_chu.len());
    let mut qc_gt = Vec::with_capacity(quy_chu.len());
    for (m, v) in &quy_chu {
        vua_cot(m, 80)?;
        qc_ma.push(m.as_ref());
        qc_gt.push(jsonb(v)?);
    }
    sqlx::query("DELETE FROM phan_loai_thua WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("DELETE FROM quy_chu_thua WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    for dau in (0..ma.len()).step_by(LO) {
        let cuoi = (dau + LO).min(ma.len());
        sqlx::query(
            "INSERT INTO phan_loai_thua (dia_ban_id, tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri)
             SELECT $1, t, n, p, m, g::jsonb FROM unnest($2::text[], $3::int4[], $4::text[], $5::text[], $6::text[])
                    WITH ORDINALITY AS x(t, n, p, m, g, i) ORDER BY i",
        )
        .bind(db)
        .bind(tdp.get(dau..cuoi))
        .bind(thu_tu.get(dau..cuoi))
        .bind(phien.get(dau..cuoi))
        .bind(ma.get(dau..cuoi))
        .bind(gt.get(dau..cuoi))
        .execute(&mut *g.kn)
        .await?;
    }
    for dau in (0..qc_ma.len()).step_by(LO) {
        let cuoi = (dau + LO).min(qc_ma.len());
        sqlx::query(
            "INSERT INTO quy_chu_thua (dia_ban_id, ma_to_thua, gia_tri)
             SELECT $1, m, g::jsonb FROM unnest($2::text[], $3::text[]) WITH ORDINALITY AS x(m, g, i) ORDER BY i",
        )
        .bind(db)
        .bind(qc_ma.get(dau..cuoi))
        .bind(qc_gt.get(dau..cuoi))
        .execute(&mut *g.kn)
        .await?;
    }
    // hậu kiểm nhầm số thửa (#1115) toàn bộ tờ lớp chính với phân loại vừa thay — như bản Python
    let canh_bao = super::nhap_hau_kiem::canh_bao_nham_so_thua(g.kn, db, None).await?;
    let (sau, su_kien, than) = in_ket_qua(&cac, &giu, ma.len(), qc_ma.len(), &canh_bao)?;
    g.nhat_ky_v("day_len", "ban_do", Some(db.to_string()), None, Some(sau), Some(db))
        .await?;
    g.phat_v("sua", "ban_do", &db.to_string(), db, su_kien).await?;
    Ok(TraLoi {
        than: than.into_bytes(),
        ..tra(StatusCode::OK, &())?
    })
}
