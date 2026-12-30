//! routers/dia_ban.py (tuyến ghi mẫu: quyền → Idempotency-Key → khóa lạc quan → nhật ký → sự kiện → lưu phản hồi) và
//! routers/quan_tri_dia_ban.py POST /cat (cất mềm — phần duy nhất của trang Quản trị địa bàn không gọi ui/core).

use hyper::StatusCode;
use loi::py::{cat as strip, gop_trang, isdigit};
use serde::ser::SerializeMap;
use serde::{Deserialize, Serialize, Serializer};
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgRow;
use sqlx::types::Json;

use super::than::{CHU_TU_DO, Chu, Than, mau};
use super::{Ghi, NhatKy, Rong, TraLoi, du_lieu_doi, tra, vi_pham_rang_buoc};
use crate::csdl::{gio_hay_trong, json};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio;

mau!(MAU_DIA_BAN, r"^[a-z0-9_]+/[a-z0-9_]+$");
mau!(MAU_MA_XA, r"^\d{5}$");

const CHU_TEN: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};
const CHU_MA_XA: Chu = Chu {
    mau: Some(&MAU_MA_XA),
    ..CHU_TU_DO
};
const I32: (i64, i64) = (i32::MIN as i64, i32::MAX as i64);

// ------------------------------------------------------------------------------------------------------------ địa bàn
/// dia_ban.ra_dia_ban
#[derive(Serialize)]
struct DiaBan {
    id: i64,
    ma: String,
    ten_tinh: String,
    ten_xa: String,
    ma_xa: Option<String>,
    phien_ban: i32,
}

/// dia_ban.LOCALITY_COLUMNS
#[derive(Serialize)]
struct AnhDiaBan<'a> {
    ma: &'a str,
    ten_tinh: &'a str,
    ten_xa: &'a str,
    ma_xa: Option<&'a str>,
}

macro_rules! cot_dia_ban {
    () => {
        "id, ma, ten_tinh, ten_xa, ma_xa, phien_ban"
    };
}

impl DiaBan {
    fn doc(r: &PgRow) -> Kq<Self> {
        Ok(Self {
            id: r.try_get("id")?,
            ma: r.try_get("ma")?,
            ten_tinh: r.try_get("ten_tinh")?,
            ten_xa: r.try_get("ten_xa")?,
            ma_xa: r.try_get("ma_xa")?,
            phien_ban: r.try_get("phien_ban")?,
        })
    }

    fn anh(&self) -> AnhDiaBan<'_> {
        AnhDiaBan {
            ma: &self.ma,
            ten_tinh: &self.ten_tinh,
            ten_xa: &self.ten_xa,
            ma_xa: self.ma_xa.as_deref(),
        }
    }
}

async fn doc_dia_ban(g: &mut Ghi<'_>, id: i64) -> Kq<Option<DiaBan>> {
    let sql = concat!("SELECT ", cot_dia_ban!(), " FROM dia_ban WHERE id = $1");
    sqlx::query(sql)
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
        .as_ref()
        .map(DiaBan::doc)
        .transpose()
}

/// POST /api/v1/dia-ban {ma, ten_tinh, ten_xa, ma_xa?} → 201; mã đã có → 409 da_co.
pub async fn them_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ma = t.chu(
        "ma",
        &Chu {
            nhieu: 120,
            mau: Some(&MAU_DIA_BAN),
            ..CHU_TU_DO
        },
    );
    let ma = t.bat_buoc("ma", ma);
    let ten_tinh = t.chu("ten_tinh", &CHU_TEN);
    let ten_tinh = t.bat_buoc("ten_tinh", ten_tinh);
    let ten_xa = t.chu("ten_xa", &CHU_TEN);
    let ten_xa = t.bat_buoc("ten_xa", ten_xa);
    let ma_xa = t.chu("ma_xa", &CHU_MA_XA);
    let ma_xa = Than::hay_rong(ma_xa).flatten();
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let sql = concat!(
        "INSERT INTO dia_ban (ma, ten_tinh, ten_xa, ma_xa) VALUES ($1, $2, $3, $4) RETURNING ",
        cot_dia_ban!()
    );
    let r = match sqlx::query(sql)
        .bind(ma)
        .bind(ten_tinh)
        .bind(ten_xa)
        .bind(ma_xa)
        .fetch_one(&mut *g.kn)
        .await
    {
        Ok(r) => r,
        Err(e) if vi_pham_rang_buoc(&e) => return Err(api(StatusCode::CONFLICT, "da_co", "Mã địa bàn này đã có.", None)),
        Err(e) => return Err(e.into()),
    };
    let db = DiaBan::doc(&r)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "dia_ban",
        doi_tuong_id: Some(db.id.to_string()),
        truoc: None::<Rong>,
        sau: Some(db.anh()),
        dia_ban_id: Some(db.id),
    })
    .await?;
    g.phat("them", "dia_ban", db.id, db.id, &db).await?;
    g.tra_lap(&lap, StatusCode::CREATED, &db).await
}

/// PATCH /api/v1/dia-ban/{id} {phien_ban, ten_tinh?, ten_xa?, ma_xa?} — chỉ trường đã gửi (ma_xa null = xóa mã).
pub async fn sua_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    g.ai.chi_admin()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", I32.0, I32.1);
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let ten_tinh = t.chu("ten_tinh", &CHU_TEN);
    let ten_tinh = Than::hay_rong(ten_tinh);
    let ten_xa = t.chu("ten_xa", &CHU_TEN);
    let ten_xa = Than::hay_rong(ten_xa);
    let ma_xa = t.chu("ma_xa", &CHU_MA_XA);
    let ma_xa = Than::hay_rong(ma_xa);
    t.xong()?;
    if matches!(ten_tinh, Some(None)) || matches!(ten_xa, Some(None)) {
        return Err(Loi::Nhuong("null ở cột NOT NULL: Python báo lỗi chương trình"));
    }
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let truoc = doc_dia_ban(g, id).await?.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let sql = concat!(
        "UPDATE dia_ban SET ten_tinh = coalesce($3, ten_tinh), ten_xa = coalesce($4, ten_xa), ma_xa = CASE WHEN $5 THEN $6 ELSE ma_xa END,
                phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING ",
        cot_dia_ban!()
    );
    let moi = sqlx::query(sql)
        .bind(id)
        .bind(phien_ban)
        .bind(ten_tinh.flatten())
        .bind(ten_xa.flatten())
        .bind(ma_xa.is_some())
        .bind(ma_xa.flatten())
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(moi) = moi else {
        return match doc_dia_ban(g, id).await? {
            Some(hien) => du_lieu_doi(&hien),
            None => Err(khong_co("Không có bản ghi này (có thể đã bị xóa).")),
        };
    };
    let db = DiaBan::doc(&moi)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "dia_ban",
        doi_tuong_id: Some(db.id.to_string()),
        truoc: Some(truoc.anh()),
        sau: Some(db.anh()),
        dia_ban_id: Some(db.id),
    })
    .await?;
    g.phat("sua", "dia_ban", db.id, db.id, &db).await?;
    g.tra_lap(&lap, StatusCode::OK, &db).await
}

/// POST /api/v1/quan-tri-dia-ban/cat {dia_ban}: cất mềm (cat_luc), dữ liệu giữ nguyên. Đang có việc chờ / chạy → 423.
pub async fn cat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct CatLuc {
        cat_luc: Option<String>,
    }
    #[derive(Serialize)]
    struct SuKien<'a> {
        #[serde(flatten)]
        db: &'a DiaBan,
        cat: bool,
    }
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = t.chu("dia_ban", &CHU_TU_DO);
    let ma = t.mac_dinh("dia_ban", ma, String::new());
    t.xong()?;
    let sql = concat!(
        "SELECT ",
        cot_dia_ban!(),
        ", cat_luc IS NOT NULL AS da_cat FROM dia_ban WHERE ma = $1 FOR UPDATE"
    );
    let Some(r) = sqlx::query(sql).bind(strip(&ma)).fetch_optional(&mut *g.kn).await? else {
        return Err(khong_co("Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại."));
    };
    if r.try_get::<bool, _>("da_cat")? {
        return Err(khong_co("Địa bàn này đã cất — tải lại trang."));
    }
    let cu = DiaBan::doc(&r)?;
    let dang_mo: Option<i64> =
        sqlx::query_scalar("SELECT id FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam') LIMIT 1")
            .bind(cu.id)
            .fetch_optional(&mut *g.kn)
            .await?;
    if dang_mo.is_some() {
        let cau = "Địa bàn đang có việc chờ / đang chạy (máy thợ, máy chủ) — chờ xong hoặc hủy việc rồi cất.";
        return Err(api(StatusCode::LOCKED, "dang_chay_viec", cau, None));
    }
    // ORM của bản Python ghi đúng hai cột: cat_luc và phien_ban (= bản đã đọc + 1); sua_luc giữ nguyên
    let sql = concat!(
        "UPDATE dia_ban SET cat_luc = now(), phien_ban = $2 WHERE id = $1 RETURNING ",
        cot_dia_ban!(),
        ", ",
        sql_gio!("cat_luc"),
        " AS cat_luc"
    );
    let r = sqlx::query(sql)
        .bind(cu.id)
        .bind(cu.phien_ban.checked_add(1).ok_or(Loi::Nhuong("phien_ban tràn"))?)
        .fetch_one(&mut *g.kn)
        .await?;
    let db = DiaBan::doc(&r)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "cat",
        doi_tuong: "dia_ban",
        doi_tuong_id: Some(db.id.to_string()),
        truoc: Some(CatLuc { cat_luc: None }),
        sau: Some(CatLuc {
            cat_luc: gio_hay_trong(&r, "cat_luc")?,
        }),
        dia_ban_id: Some(db.id),
    })
    .await?;
    g.phat("sua", "dia_ban", db.id, db.id, &SuKien { db: &db, cat: true }).await?;
    tra(StatusCode::OK, &serde_json::json!({"dia_ban": db.ma}))
}

// ------------------------------------------------------------------------------------------------------------ thôn
/// dia_ban.ra_thon
#[derive(Serialize)]
struct Thon {
    id: i64,
    dia_ban_id: i64,
    ten: String,
    thu_tu: i32,
    to_ban_do: Option<Box<RawValue>>,
    thon_cu: ThonCu,
    phien_ban: i32,
}

/// dia_ban.VILLAGE_COLUMNS
#[derive(Serialize)]
struct AnhThon<'a> {
    ten: &'a str,
    thu_tu: i32,
    to_ban_do: &'a Option<Box<RawValue>>,
    thon_cu: &'a ThonCu,
}

macro_rules! cot_thon {
    () => {
        "id, dia_ban_id, ten, thu_tu, to_ban_do, thon_cu, phien_ban"
    };
}

impl Thon {
    fn doc(r: &PgRow) -> Kq<Self> {
        Ok(Self {
            id: r.try_get("id")?,
            dia_ban_id: r.try_get("dia_ban_id")?,
            ten: r.try_get("ten")?,
            thu_tu: r.try_get("thu_tu")?,
            to_ban_do: json(r, "to_ban_do")?,
            thon_cu: ThonCu::doc(json(r, "thon_cu")?)?,
            phien_ban: r.try_get("phien_ban")?,
        })
    }

    fn anh(&self) -> AnhThon<'_> {
        AnhThon {
            ten: &self.ten,
            thu_tu: self.thu_tu,
            to_ban_do: &self.to_ban_do,
            thon_cu: &self.thon_cu,
        }
    }
}

/// mo_hinh.ThonCuGiuThuTu: dưới CSDL là danh sách [{"ten", "to"}], ra ngoài là {thôn cũ: [tờ]} đúng thứ tự khai (dạng object cũ: nguyên văn).
enum ThonCu {
    NguyenVan(Box<RawValue>),
    Muc(Vec<(String, Box<RawValue>)>),
}

#[derive(Deserialize)]
struct MucThonCu {
    ten: String,
    to: Box<RawValue>,
}

impl ThonCu {
    fn doc(v: Option<Box<RawValue>>) -> Kq<Self> {
        let Some(v) = v.filter(|v| v.get() != "null") else {
            return Ok(ThonCu::Muc(Vec::new()));
        };
        if v.get().starts_with('{') {
            return Ok(ThonCu::NguyenVan(v));
        }
        let ds: Vec<MucThonCu> = serde_json::from_str(v.get()).map_err(|_| Loi::Nhuong("thôn cũ dạng lạ"))?;
        let mut ra: Vec<(String, Box<RawValue>)> = Vec::with_capacity(ds.len());
        for x in ds {
            match ra.iter_mut().find(|y| y.0 == x.ten) {
                Some(y) => y.1 = x.to,
                None => ra.push((x.ten, x.to)),
            }
        }
        Ok(ThonCu::Muc(ra))
    }
}

impl Serialize for ThonCu {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            ThonCu::NguyenVan(v) => v.serialize(s),
            ThonCu::Muc(ds) => {
                let mut m = s.serialize_map(Some(ds.len()))?;
                for (k, v) in ds {
                    m.serialize_entry(k, v)?;
                }
                m.end()
            }
        }
    }
}

/// Dạng ghi xuống cột thon_cu (ThonCuGiuThuTu.process_bind_param).
#[derive(Serialize)]
struct GhiThonCu<'a> {
    ten: &'a str,
    to: &'a [String],
}

fn ghi_thon_cu(ds: &[(String, Vec<String>)]) -> Vec<GhiThonCu<'_>> {
    ds.iter().map(|(ten, to)| GhiThonCu { ten, to }).collect()
}

/// dia_ban._clean_sheet_numbers: số tờ bỏ trống, bỏ 0 đầu, giữ thứ tự, không trùng.
fn sach_to(ds: Vec<String>) -> Vec<String> {
    let mut ra: Vec<String> = Vec::new();
    for x in ds {
        let s = strip(&x);
        let s = if isdigit(s) {
            let bo = s.trim_start_matches('0');
            if bo.is_empty() { "0" } else { bo }
        } else {
            s
        };
        if !s.is_empty() && !ra.iter().any(|y| y == s) {
            ra.push(s.to_string());
        }
    }
    ra
}

/// dia_ban._clean_village_values (phần thôn cũ): khóa cắt trắng, bỏ khóa rỗng; khóa trùng sau khi cắt: giá trị sau, chỗ của lần đầu.
fn sach_thon_cu(ds: Vec<(String, Vec<String>)>) -> Vec<(String, Vec<String>)> {
    let mut ra: Vec<(String, Vec<String>)> = Vec::new();
    for (k, v) in ds {
        let k = strip(&k);
        if k.is_empty() {
            continue;
        }
        let v = sach_to(v);
        match ra.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1 = v,
            None => ra.push((k.to_string(), v)),
        }
    }
    ra
}

fn sach_ten(ten: &str) -> String {
    strip(&gop_trang(ten)).to_string()
}

async fn doc_thon(g: &mut Ghi<'_>, id: i64, khoa: Option<i32>) -> Kq<Option<Thon>> {
    let sql = match khoa {
        None => concat!("SELECT ", cot_thon!(), " FROM thon WHERE id = $1"),
        Some(_) => concat!("SELECT ", cot_thon!(), " FROM thon WHERE id = $1 AND phien_ban = $2 FOR UPDATE"),
    };
    let mut q = sqlx::query(sql).bind(id);
    if let Some(pb) = khoa {
        q = q.bind(pb);
    }
    q.fetch_optional(&mut *g.kn).await?.as_ref().map(Thon::doc).transpose()
}

/// dong_bo._con_khong của thôn: còn → 409 kèm bản mới, không → 404.
async fn thon_doi(g: &mut Ghi<'_>, id: i64) -> Kq<TraLoi> {
    match doc_thon(g, id, None).await? {
        Some(hien) => du_lieu_doi(&hien),
        None => Err(khong_co("Không có bản ghi này (có thể đã bị xóa).")),
    }
}

fn trung_ten() -> Loi {
    api(StatusCode::CONFLICT, "da_co", "Địa bàn đã có thôn / TDP cùng tên.", None)
}

fn i32_cua(v: i64) -> Kq<i32> {
    i32::try_from(v).map_err(|_| Loi::Nhuong("số ngoài khoảng int"))
}

/// POST /api/v1/dia-ban/{id}/thon {ten, thu_tu?, to_ban_do?, thon_cu?} — quyền sửa → 201; tên trùng → 409 da_co.
pub async fn them_thon(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ten = t.chu("ten", &CHU_TEN);
    let ten = t.bat_buoc("ten", ten);
    let thu_tu = t.so("thu_tu", I32.0, I32.1);
    let thu_tu = t.mac_dinh("thu_tu", thu_tu, 0);
    let to_ban_do = t.ds_chu("to_ban_do");
    let to_ban_do = t.mac_dinh("to_ban_do", to_ban_do, Vec::new());
    let thon_cu = t.tu_dien("thon_cu");
    let thon_cu = t.mac_dinh("thon_cu", thon_cu, Vec::new());
    t.xong()?;
    if doc_dia_ban(g, id).await?.is_none() {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let (to_ban_do, thon_cu) = (sach_to(to_ban_do), sach_thon_cu(thon_cu));
    let sql = concat!(
        "INSERT INTO thon (dia_ban_id, ten, thu_tu, to_ban_do, thon_cu) VALUES ($1, $2, $3, $4, $5) RETURNING ",
        cot_thon!()
    );
    let r = match sqlx::query(sql)
        .bind(id)
        .bind(sach_ten(&ten))
        .bind(i32_cua(thu_tu)?)
        .bind(Json(&to_ban_do))
        .bind(Json(ghi_thon_cu(&thon_cu)))
        .fetch_one(&mut *g.kn)
        .await
    {
        Ok(r) => r,
        Err(e) if vi_pham_rang_buoc(&e) => return Err(trung_ten()),
        Err(e) => return Err(e.into()),
    };
    let th = Thon::doc(&r)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "thon",
        doi_tuong_id: Some(th.id.to_string()),
        truoc: None::<Rong>,
        sau: Some(th.anh()),
        dia_ban_id: Some(id),
    })
    .await?;
    g.phat("them", "thon", th.id, id, &th).await?;
    g.tra_lap(&lap, StatusCode::CREATED, &th).await
}

/// PATCH /api/v1/thon/{id} {phien_ban, ten?, thu_tu?, to_ban_do?, thon_cu?} — quyền sửa ở địa bàn của thôn.
pub async fn sua_thon(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", I32.0, I32.1);
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let ten = t.chu("ten", &CHU_TEN);
    let ten = Than::hay_rong(ten);
    let thu_tu = t.so("thu_tu", I32.0, I32.1);
    let thu_tu = Than::hay_rong(thu_tu);
    let to_ban_do = t.ds_chu("to_ban_do");
    let to_ban_do = Than::hay_rong(to_ban_do);
    let thon_cu = t.tu_dien("thon_cu");
    let thon_cu = Than::hay_rong(thon_cu);
    t.xong()?;
    if [
        matches!(ten, Some(None)),
        matches!(thu_tu, Some(None)),
        matches!(to_ban_do, Some(None)),
        matches!(thon_cu, Some(None)),
    ]
    .contains(&true)
    {
        return Err(Loi::Nhuong("null ở trường của thôn: bản Python ghi JSON null / báo lỗi"));
    }
    let Some(cu) = doc_thon(g, id, None).await? else {
        return Err(khong_co("Không có thôn / TDP này (có thể đã bị xóa)."));
    };
    g.kiem_quyen(cu.dia_ban_id, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ten = ten.flatten().map(|x| sach_ten(&x));
    let to_ban_do = to_ban_do.flatten().map(sach_to);
    let thon_cu = thon_cu.flatten().map(sach_thon_cu);
    let sql = concat!(
        "UPDATE thon SET ten = coalesce($3, ten), thu_tu = coalesce($4, thu_tu), to_ban_do = coalesce($5, to_ban_do),
                thon_cu = coalesce($6, thon_cu), phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING ",
        cot_thon!()
    );
    let kq = sqlx::query(sql)
        .bind(id)
        .bind(phien_ban)
        .bind(ten)
        .bind(thu_tu.flatten().map(i32_cua).transpose()?)
        .bind(to_ban_do.as_ref().map(Json))
        .bind(thon_cu.as_deref().map(|x| Json(ghi_thon_cu(x))))
        .fetch_optional(&mut *g.kn)
        .await;
    let moi = match kq {
        Ok(Some(r)) => Thon::doc(&r)?,
        Ok(None) => return thon_doi(g, id).await,
        Err(e) if vi_pham_rang_buoc(&e) => return Err(trung_ten()),
        Err(e) => return Err(e.into()),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "thon",
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(cu.anh()),
        sau: Some(moi.anh()),
        dia_ban_id: Some(moi.dia_ban_id),
    })
    .await?;
    g.phat("sua", "thon", id, moi.dia_ban_id, &moi).await?;
    g.tra_lap(&lap, StatusCode::OK, &moi).await
}

/// DELETE /api/v1/thon/{id}?phien_ban=… — bản cũ còn trong nhật ký (`truoc`).
pub async fn xoa_thon(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Id {
        id: i64,
    }
    #[derive(Serialize)]
    struct Ra {
        ok: bool,
        id: i64,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = Than::rong();
    let phien_ban = g.so_truy_van("phien_ban", &mut t)?;
    t.xong()?;
    let Some(cu) = doc_thon(g, id, None).await? else {
        return Err(khong_co("Không có thôn / TDP này (có thể đã bị xóa)."));
    };
    g.kiem_quyen(cu.dia_ban_id, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let Some(th) = doc_thon(g, id, Some(i32_cua(phien_ban)?)).await? else {
        return thon_doi(g, id).await;
    };
    sqlx::query("DELETE FROM thon WHERE id = $1").bind(id).execute(&mut *g.kn).await?;
    g.nhat_ky(NhatKy {
        hanh_dong: "xoa",
        doi_tuong: "thon",
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(th.anh()),
        sau: None::<Rong>,
        dia_ban_id: Some(th.dia_ban_id),
    })
    .await?;
    g.phat("xoa", "thon", id, th.dia_ban_id, &Id { id }).await?;
    g.tra_lap(&lap, StatusCode::OK, &Ra { ok: true, id }).await
}

#[cfg(test)]
mod test {
    use super::*;

    fn v(ds: &[&str]) -> Vec<String> {
        ds.iter().map(|x| x.to_string()).collect()
    }

    #[test]
    fn sach_nhu_python() {
        assert_eq!(
            sach_to(v(&["012", "12", " ", "000", "3 ", "a0", "²"])),
            v(&["12", "0", "3", "a0", "²"])
        );
        assert_eq!(
            sach_thon_cu(vec![
                (" B ".into(), v(&["01"])),
                ("A".into(), vec![]),
                ("B".into(), v(&["2"])),
                ("  ".into(), v(&["9"]))
            ]),
            [("B".to_string(), v(&["2"])), ("A".to_string(), vec![])]
        );
        assert_eq!(sach_ten("  Thôn \u{1f}  Mới\t"), "Thôn Mới");
    }
}
