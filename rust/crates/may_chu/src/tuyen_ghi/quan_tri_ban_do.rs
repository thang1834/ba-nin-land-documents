//! routers/quan_tri_ban_do.py + trung_tam/quan_tri_ban_do.py — tuyến ghi của trang Quản trị → Bộ bản đồ: Thêm / Sửa / Đặt chính / Bỏ bộ,
//! xếp việc đọc bản đồ ở máy thợ, Xóa hẳn tờ không rõ nguồn. Chỉ quản trị viên; không Idempotency-Key (bản Python không có). Mọi lệnh khóa
//! theo địa bàn (khóa tư vấn trong giao dịch), đang có việc đọc bản đồ chờ / chạy → 423, nhật ký + sự kiện 'ban_do' (ban_do.bao_doi).

use hyper::StatusCode;
use loi::chu::{chuan_tdp, nfc};
use loi::py;
use loi::ui_core::ban_do::ma_bo_tu_ten;
use loi::ui_core::to_ban_do::{CAN_DOC, TepDgn, ToNguon, XepDgn, chuan_gio, xep_dgn};
use serde::Serialize;
use serde_json::Value;
use sqlx::PgConnection;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{Chu, Co, Than, mau};
use super::{Ghi, NhatKy, TraLoi, tra};
use crate::bang_py::SHEET_CONVERSION;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ra_soat_dong::viec_json;

const DGN: &str = "dau_vao/ban_do/";
const TO: &str = "ban_do/";
const CAU_DANG_DOC: &str = "Đang đọc bản đồ ở máy thợ — chờ xong (hoặc Hủy việc ở bảng Việc đọc bản đồ) rồi làm lại.";
/// config.BAN_DO_BO_MAU
const BAN_DO_BO_MAU: [&str; 5] = ["#e53935", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa"];

const fn chu(nhieu: usize) -> Chu {
    Chu { it: 0, nhieu, mau: None }
}

// routers/quan_tri_ban_do.MAU_BO: '' = màu mặc định; chặn CSS injection qua màu bộ (#1032), kiem_mau kiểm lại
mau!(MAU_BO, r"^(#[0-9a-fA-F]{6}\n?)?$");
const CHU_MAU_BO: Chu = Chu { it: 0, nhieu: 20, mau: Some(&MAU_BO) };

fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// Một bộ đang dùng. Dùng chung với tuyến đọc `bo/file` (tuyen/quan_tri.rs).
pub(crate) struct Bo {
    pub(crate) id: i64,
    pub(crate) ma: String,
    pub(crate) ten: String,
    pub(crate) mau: String,
    pub(crate) xa_cu: Option<String>,
    pub(crate) chinh: bool,
    pub(crate) thu_tu: i32,
}

/// quan_tri_ban_do._anh
#[derive(Serialize, PartialEq)]
struct Anh {
    ma: String,
    ten: String,
    mau: String,
    xa_cu: Option<String>,
    chinh: bool,
}

impl Bo {
    fn doc(r: &PgRow) -> Kq<Self> {
        Ok(Self {
            id: r.try_get("id")?,
            ma: r.try_get("ma")?,
            ten: r.try_get("ten")?,
            mau: r.try_get("mau")?,
            xa_cu: r.try_get("xa_cu")?,
            chinh: r.try_get("chinh")?,
            thu_tu: r.try_get("thu_tu")?,
        })
    }

    fn anh(&self) -> Anh {
        Anh {
            ma: self.ma.clone(),
            ten: self.ten.clone(),
            mau: self.mau.clone(),
            xa_cu: self.xa_cu.clone(),
            chinh: self.chinh,
        }
    }
}

/// _db: địa bàn theo id (kể cả đã cất) → (id, mã, quy_doi_to của cau_hinh).
async fn dia_ban(g: &mut Ghi<'_>) -> Kq<(i64, String, Option<Value>)> {
    let id = g.id()?;
    let r = sqlx::query("SELECT ma, cau_hinh -> 'quy_doi_to' AS qd FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(r) = r else {
        return Err(khong_co("Không có địa bàn này."));
    };
    let qd: Option<sqlx::types::Json<Value>> = r.try_get("qd")?;
    Ok((id, r.try_get("ma")?, qd.map(|x| x.0)))
}

/// khoa + can_khong_doc (thứ tự như bản Python).
async fn khoa_va_kiem(g: &mut Ghi<'_>, db_id: i64) -> Kq<()> {
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("ban_do:bo:{db_id}"))
        .execute(&mut *g.kn)
        .await?;
    let dang: Option<i64> = sqlx::query_scalar(
        "SELECT id FROM viec WHERE dia_ban_id = $1 AND loai = 'doc_ban_do' AND trang_thai IN ('cho', 'dang_lam') LIMIT 1",
    )
    .bind(db_id)
    .fetch_optional(&mut *g.kn)
    .await?;
    if dang.is_some() {
        return Err(api(StatusCode::LOCKED, "dang_chay_viec", CAU_DANG_DOC, None));
    }
    Ok(())
}

pub(crate) async fn cac_bo(kn: &mut PgConnection, db_id: i64, khoa: bool) -> Kq<Vec<Bo>> {
    let sql = if khoa {
        "SELECT id, ma, ten, mau, xa_cu, chinh, thu_tu FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY thu_tu, id FOR UPDATE"
    } else {
        "SELECT id, ma, ten, mau, xa_cu, chinh, thu_tu FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY thu_tu, id"
    };
    sqlx::query(sql)
        .bind(db_id)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(Bo::doc)
        .collect()
}

/// _bo: mã gửi lên (cắt trắng) phải là một bộ đang dùng → chỗ trong ds.
pub(crate) fn tim_bo(ds: &[Bo], ma: &str) -> Kq<usize> {
    let ma = py::cat(ma);
    ds.iter()
        .position(|b| b.ma == ma)
        .ok_or_else(|| sai("ma", "Không có bộ này — tải lại trang."))
}

fn kiem_mau(mau: &str) -> Kq<()> {
    let b = mau.strip_suffix('\n').unwrap_or(mau).as_bytes(); // `$` của re khớp cả trước '\n' cuối
    let dung = b.len() == 7 && b.first() == Some(&b'#') && b.iter().skip(1).all(u8::is_ascii_hexdigit);
    if !mau.is_empty() && !dung {
        return Err(sai("mau", "Màu phải dạng #rrggbb."));
    }
    Ok(())
}

/// _ten: NFC gọn dấu cách; không có chữ / số hoặc trùng tên bộ khác (chuan_tdp) → 422.
fn ten_bo(ten: &str, ds: &[Bo], tru: Option<usize>) -> Kq<String> {
    let ten = py::noi_tu(&nfc(ten));
    if !ten.chars().any(py::la_tu) {
        return Err(sai("ten", "Tên bộ phải có ít nhất một chữ hoặc số"));
    }
    let k = chuan_tdp(&ten);
    if ds.iter().enumerate().any(|(i, b)| Some(i) != tru && chuan_tdp(&b.ten) == k) {
        return Err(sai("ten", &format!("Đã có bộ tên \"{ten}\"")));
    }
    Ok(ten)
}

/// ban_do.bao_doi: nhật ký + sự kiện 'ban_do'.
pub(super) async fn bao_doi<T: Serialize + Sync>(g: &mut Ghi<'_>, db_id: i64, hanh_dong: &str, tom_tat: &T) -> Kq<()> {
    #[derive(Serialize)]
    struct SuKien<'a, T> {
        hanh_dong: &'a str,
        #[serde(flatten)]
        tom_tat: &'a T,
    }
    g.nhat_ky(NhatKy {
        hanh_dong,
        doi_tuong: "ban_do",
        doi_tuong_id: Some(db_id.to_string()),
        truoc: None::<()>,
        sau: Some(tom_tat),
        dia_ban_id: Some(db_id),
    })
    .await?;
    g.phat("sua", "ban_do", db_id, db_id, &SuKien { hanh_dong, tom_tat }).await
}

#[derive(Serialize)]
struct RaMa<'a> {
    ma: &'a str,
}

/// POST /api/v1/dia-ban/{id}/quan-tri-ban-do/bo {ten, mau?} → {ma}
pub async fn tao_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ten = t.chu("ten", &chu(200));
    let ten = t.bat_buoc("ten", ten);
    let mau = t.chu("mau", &CHU_MAU_BO);
    let mau = t.mac_dinh("mau", mau, String::new());
    t.xong()?;
    let (db_id, _, _) = dia_ban(g).await?;
    kiem_mau(&mau)?;
    khoa_va_kiem(g, db_id).await?;
    let ds = cac_bo(&mut *g.kn, db_id, true).await?;
    let ten = ten_bo(&ten, &ds, None)?;
    let da_co: Vec<&str> = ds.iter().map(|b| b.ma.as_str()).collect();
    let ma = match ma_bo_tu_ten(&ten, &da_co) {
        Ok(m) => m,
        Err(loi::Loi::GiaTri(c)) => return Err(sai("ten", &c)),
        Err(_) => return Err(Loi::Nhuong("mã bộ không chắc")),
    };
    let mau = if mau.is_empty() {
        BAN_DO_BO_MAU[ds.len() % BAN_DO_BO_MAU.len()].to_string()
    } else {
        mau
    };
    let thu_tu = ds
        .iter()
        .map(|b| b.thu_tu)
        .max()
        .map_or(Ok(0), |x| x.checked_add(1).ok_or(Loi::Nhuong("thu_tu tràn")))?;
    let chinh = !ds.iter().any(|b| b.chinh);
    let r = sqlx::query(
        "INSERT INTO bo_ban_do (dia_ban_id, ma, ten, mau, thu_tu, chinh, sua_web_luc) VALUES ($1, $2, $3, $4, $5, $6, now())
         RETURNING id, ma, ten, mau, xa_cu, chinh, thu_tu",
    )
    .bind(db_id)
    .bind(&ma)
    .bind(&ten)
    .bind(&mau)
    .bind(thu_tu)
    .bind(chinh)
    .fetch_one(&mut *g.kn)
    .await?;
    let b = Bo::doc(&r)?;
    #[derive(Serialize)]
    struct TomTat {
        bo: Anh,
    }
    bao_doi(g, db_id, "them_bo", &TomTat { bo: b.anh() }).await?;
    tra(StatusCode::OK, &RaMa { ma: &ma })
}

/// PUT /api/v1/dia-ban/{id}/quan-tri-ban-do/bo {ma, ten?, mau?, xa_cu?} → {ma}
pub async fn sua_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = t.chu("ma", &chu(60));
    let ma = t.bat_buoc("ma", ma);
    let ten = Than::hay_rong(t.chu("ten", &chu(200))).flatten();
    let mau = Than::hay_rong(t.chu("mau", &CHU_MAU_BO)).flatten();
    let xa_cu = Than::hay_rong(t.chu("xa_cu", &chu(200))).flatten();
    t.xong()?;
    let (db_id, ma_db, qd) = dia_ban(g).await?;
    let mau = mau.filter(|m| !m.is_empty()); // than.mau or None
    kiem_mau(mau.as_deref().unwrap_or_default())?;
    let xa_cu = match xa_cu {
        Some(x) if !x.is_empty() => {
            let ds = ten_xa_cu(qd.as_ref(), &ma_db)?;
            let v = py::cat(&nfc(&x)).to_string();
            if !ds.contains(&v) {
                return Err(sai("xa_cu", "Không có trong danh sách — tải lại trang."));
            }
            Some(v)
        }
        x => x,
    };
    khoa_va_kiem(g, db_id).await?;
    let mut ds = cac_bo(&mut *g.kn, db_id, true).await?;
    let i = tim_bo(&ds, &ma)?;
    let truoc = ds[i].anh();
    if let Some(ten) = ten {
        let moi = ten_bo(&ten, &ds, Some(i))?;
        ds[i].ten = moi;
    }
    if let Some(m) = mau {
        ds[i].mau = m;
    }
    if let Some(x) = xa_cu {
        ds[i].xa_cu = Some(nfc(&x));
    }
    let b = &ds[i];
    if b.anh() != truoc {
        sqlx::query("UPDATE bo_ban_do SET ten = $2, mau = $3, xa_cu = $4, sua_luc = now(), sua_web_luc = now() WHERE id = $1")
            .bind(b.id)
            .bind(&b.ten)
            .bind(&b.mau)
            .bind(&b.xa_cu)
            .execute(&mut *g.kn)
            .await?;
        #[derive(Serialize)]
        struct TomTat {
            truoc: Anh,
            bo: Anh,
        }
        let tom = TomTat { truoc, bo: b.anh() };
        bao_doi(g, db_id, "sua_bo", &tom).await?;
    }
    let ma = ds[i].ma.clone();
    tra(StatusCode::OK, &RaMa { ma: &ma })
}

/// Tên các xã cũ của bảng quy đổi tờ (BD.quy_doi: cột cau_hinh → bảng có sẵn) — mục thiếu 'ten' / dạng lạ → nhường.
fn ten_xa_cu(qd: Option<&Value>, ma: &str) -> Kq<Vec<String>> {
    let san;
    let bang = match qd {
        Some(v @ Value::Object(_)) => v,
        _ => match SHEET_CONVERSION.iter().find(|x| x.0 == ma) {
            Some(x) => {
                san = serde_json::from_str::<Value>(x.1).map_err(|_| Loi::Nhuong("bảng quy đổi dạng lạ"))?;
                &san
            }
            None => return Ok(Vec::new()),
        },
    };
    match bang.get("xa_cu") {
        None => Ok(Vec::new()),
        Some(Value::Array(ds)) => ds
            .iter()
            .map(|m| {
                m.get("ten")
                    .and_then(Value::as_str)
                    .map(str::to_string)
                    .ok_or(Loi::Nhuong("xã cũ dạng lạ"))
            })
            .collect(),
        Some(_) => Err(Loi::Nhuong("xã cũ dạng lạ")),
    }
}

/// PUT /api/v1/dia-ban/{id}/quan-tri-ban-do/bo-chinh {ma} → {ma}
pub async fn dat_bo_chinh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = t.chu("ma", &chu(60));
    let ma = t.bat_buoc("ma", ma);
    t.xong()?;
    let (db_id, _, _) = dia_ban(g).await?;
    khoa_va_kiem(g, db_id).await?;
    let ds = cac_bo(&mut *g.kn, db_id, true).await?;
    let i = tim_bo(&ds, &ma)?;
    let b = &ds[i];
    if !b.chinh {
        let cu = ds.iter().find(|x| x.chinh).map(|x| x.ma.clone());
        // ORM chỉ ghi dòng có giá trị đổi
        sqlx::query("UPDATE bo_ban_do SET chinh = (id = $2) WHERE id = ANY($1) AND chinh <> (id = $2)")
            .bind(ds.iter().map(|x| x.id).collect::<Vec<_>>())
            .bind(b.id)
            .execute(&mut *g.kn)
            .await?;
        sqlx::query("UPDATE bo_ban_do SET sua_web_luc = now() WHERE id = $1")
            .bind(b.id)
            .execute(&mut *g.kn)
            .await?;
        #[derive(Serialize)]
        struct TomTat<'a> {
            truoc: Option<String>,
            chinh: &'a str,
        }
        let ma = b.ma.clone();
        bao_doi(g, db_id, "bo_chinh", &TomTat { truoc: cu, chinh: &ma }).await?;
    }
    tra(StatusCode::OK, &RaMa { ma: &ds[i].ma })
}

/// Tham số truy vấn chữ (FastAPI lấy giá trị cuối khi lặp): Query(..., min_length=1, max_length=60).
fn ma_truy_van(g: &Ghi<'_>, t: &mut Than) -> String {
    let gt = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == "ma")
        .last()
        .map(|(_, v)| v.into_owned());
    match gt {
        Some(v) if (1..=60).contains(&v.chars().count()) && !v.contains('\0') => v,
        _ => {
            t.sai("ma");
            String::new()
        }
    }
}

/// _doi_tien_to: dời mọi file của cây tệp dưới `cu` sang `moi` → số file.
async fn doi_tien_to(g: &mut Ghi<'_>, db_id: i64, cu: &str, moi: &str) -> Kq<u64> {
    let r = sqlx::query(
        "UPDATE tep_dia_ban SET duong = concat($3::text, substr(duong, $4)), phien_ban = phien_ban + 1, sua_luc = now()
          WHERE dia_ban_id = $1 AND starts_with(duong, $2)",
    )
    .bind(db_id)
    .bind(cu)
    .bind(moi)
    .bind(i32::try_from(cu.chars().count() + 1).map_err(|_| Loi::Nhuong("đường dẫn quá dài"))?)
    .execute(&mut *g.kn)
    .await?;
    Ok(r.rows_affected())
}

/// DELETE /api/v1/dia-ban/{id}/quan-tri-ban-do/bo?ma= → {ma, chinh}: Bỏ bộ (cất mềm, .dgn dời sang _cu_<giờ>/)
pub async fn bo_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = Than::rong();
    let ma = ma_truy_van(g, &mut t);
    t.xong()?;
    let (db_id, _, _) = dia_ban(g).await?;
    khoa_va_kiem(g, db_id).await?;
    let ds = cac_bo(&mut *g.kn, db_id, true).await?;
    let i = tim_bo(&ds, &ma)?;
    let b = &ds[i];
    if b.chinh && ds.len() > 1 {
        return Err(sai("ma", "Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới bỏ."));
    }
    // datetime.now(GIO_VN): đồng hồ lúc chạy, giờ Việt Nam (+7 cố định)
    let cu: String =
        sqlx::query_scalar("SELECT '_cu_' || to_char((clock_timestamp() AT TIME ZONE 'UTC') + interval '7 hours', 'YYYYMMDD_HH24MISS')")
            .fetch_one(&mut *g.kn)
            .await?;
    let (bo_id, ma_bo) = (b.id, b.ma.clone());
    let so_dgn = doi_tien_to(g, db_id, &format!("{DGN}{ma_bo}/"), &format!("{DGN}{cu}/{ma_bo}/")).await?;
    let so_json = doi_tien_to(g, db_id, &format!("{TO}{ma_bo}/"), &format!("{TO}{cu}/{ma_bo}/")).await?;
    let so_to: i64 = sqlx::query_scalar("SELECT count(*) FROM to_ban_do WHERE bo_id = $1")
        .bind(bo_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let r = sqlx::query(
        "UPDATE bo_ban_do SET bo_luc = now(), chinh = false, sua_luc = now(), sua_web_luc = now() WHERE id = $1
         RETURNING id, ma, ten, mau, xa_cu, chinh, thu_tu",
    )
    .bind(bo_id)
    .fetch_one(&mut *g.kn)
    .await?;
    let moi = Bo::doc(&r)?;
    #[derive(Serialize)]
    struct TomTat {
        bo: Anh,
        so_to: i64,
        so_dgn: u64,
        so_json: u64,
        cat_vao: String,
    }
    let tom = TomTat {
        bo: moi.anh(),
        so_to,
        so_dgn,
        so_json,
        cat_vao: format!("{DGN}{cu}/{ma_bo}/"),
    };
    bao_doi(g, db_id, "bo_bo", &tom).await?;
    #[derive(Serialize)]
    struct Ra<'a> {
        ma: &'a str,
        chinh: Option<&'a str>,
    }
    let chinh = ds.iter().enumerate().find(|(j, x)| *j != i && x.chinh).map(|(_, x)| x.ma.as_str());
    tra(StatusCode::OK, &Ra { ma: &ma, chinh })
}

/// ds_dgn: (file, tờ không rõ nguồn) của bộ theo luật của máy (kho.to_ban_do.sort_dgn). Dùng chung với tuyến đọc `bo/file`.
pub(crate) async fn ds_dgn(kn: &mut PgConnection, db_id: i64, bo: &Bo) -> Kq<XepDgn> {
    let mut theo_nguon: Vec<(String, Vec<ToNguon>)> = Vec::new();
    // goc NULL: tờ đẩy lên trước khi có cột nguồn — không tính cho file nào
    let hang = sqlx::query(
        "SELECT so_to, so_thua, jsonb_typeof(goc) AS kieu,
                goc -> 'nguon' AS nguon, goc -> 'xuat_luc' AS xuat_luc, goc -> 'loi' AS loi, goc -> 'sha_nguon' AS sha
           FROM to_ban_do WHERE bo_id = $1 AND goc IS NOT NULL AND jsonb_typeof(goc) <> 'null'",
    )
    .bind(bo.id)
    .fetch_all(&mut *kn)
    .await?;
    for r in &hang {
        if r.try_get::<Option<String>, _>("kieu")?.as_deref() != Some("object") {
            return Err(Loi::Nhuong("nguồn tờ dạng lạ"));
        }
        // goc.get(k) or '' — chỉ nhận chữ / null / thiếu
        let chu = |k: &str| -> Kq<String> {
            let v: Option<sqlx::types::Json<Value>> = r.try_get(k)?;
            match v.map(|x| x.0) {
                None | Some(Value::Null) => Ok(String::new()),
                Some(Value::String(s)) => Ok(s),
                Some(Value::Bool(false)) => Ok(String::new()),
                Some(_) => Err(Loi::Nhuong("nguồn tờ dạng lạ")),
            }
        };
        let t = ToNguon {
            to: r.try_get("so_to")?,
            xuat_luc: chu("xuat_luc")?,
            loi: chu("loi")?,
            so_thua: i64::from(r.try_get::<i32, _>("so_thua")?),
            sha: chu("sha")?,
        };
        let nguon = chu("nguon")?;
        match theo_nguon.iter_mut().find(|(n, _)| *n == nguon) {
            Some(x) => x.1.push(t),
            None => theo_nguon.push((nguon, vec![t])),
        }
    }
    let goc = format!("{DGN}{}/", bo.ma);
    let hang = sqlx::query(
        "SELECT d.duong, t.co, t.sha256,
                to_char((d.sua_luc AT TIME ZONE 'UTC') + interval '7 hours', 'YYYY-MM-DD\"T\"HH24:MI:SS.US') AS sua_luc
           FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND starts_with(d.duong, $2) ORDER BY d.duong",
    )
    .bind(db_id)
    .bind(&goc)
    .fetch_all(&mut *kn)
    .await?;
    let mut files = Vec::new();
    for r in &hang {
        let duong: String = r.try_get("duong")?;
        let ten = duong.get(goc.len()..).unwrap_or_default().to_string();
        if !duong.to_lowercase().ends_with(".dgn") || ten.contains('/') {
            continue;
        }
        files.push(TepDgn {
            ten,
            kich_thuoc: r.try_get("co")?,
            sua_luc: chuan_gio(&r.try_get::<String, _>("sua_luc")?)?,
            sha: r.try_get("sha256")?,
        });
    }
    // sorted(..., key=lambda x: x[0].lower()) — ổn định
    files.sort_by_key(|f| f.ten.to_lowercase());
    Ok(xep_dgn(&files, theo_nguon)?)
}

/// quan_tri_ban_do._so_to: '' hoặc số nguyên dương (giữ chữ đã cắt trắng).
fn so_to_doc(s: &str) -> Kq<String> {
    let s = py::cat(s);
    if !s.is_empty() && !(py::isdigit(s) && py::so_nguyen(s).is_some_and(|n| n > 0)) {
        if py::isdigit(s) && py::so_nguyen(s).is_none() {
            return Err(Loi::Nhuong("số tờ quá dài"));
        }
        return Err(sai("so_to", "Số tờ phải là số nguyên (ví dụ 85) hoặc để trống."));
    }
    Ok(s.to_string())
}

/// POST /api/v1/dia-ban/{id}/quan-tri-ban-do/doc {ma, kieu, ten?, so_to?} → 201 {viec, dung_so_to}
pub async fn doc(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = t.chu("ma", &chu(60));
    let ma = t.bat_buoc("ma", ma);
    let kieu = t.chu("kieu", &chu(20));
    let kieu = t.bat_buoc("kieu", kieu);
    let ten = match t.ds_chu("ten") {
        Co::Gt(ds) if ds.len() > 500 => {
            t.sai("ten");
            Vec::new()
        }
        co => t.mac_dinh("ten", co, Vec::new()),
    };
    let so_to = t.chu("so_to", &chu(10));
    let so_to = t.mac_dinh("so_to", so_to, String::new());
    t.xong()?;
    let (db_id, _, _) = dia_ban(g).await?;
    let mut so_to = so_to_doc(&so_to)?;
    khoa_va_kiem(g, db_id).await?;
    let ds_bo = cac_bo(&mut *g.kn, db_id, false).await?;
    let i = tim_bo(&ds_bo, &ma)?;
    let b = &ds_bo[i];
    let (ds, _) = ds_dgn(&mut *g.kn, db_id, b).await?;
    let chon: Vec<String> = match kieu.as_str() {
        "can_doc" => {
            so_to.clear();
            let chon: Vec<String> = ds
                .iter()
                .filter(|f| CAN_DOC.contains(&f.trang_thai))
                .map(|f| f.ten.clone())
                .collect();
            if chon.is_empty() {
                return Err(api(
                    StatusCode::UNPROCESSABLE_ENTITY,
                    "khong_co_file",
                    "Không có file nào cần đọc.",
                    None,
                ));
            }
            chon
        }
        "chon" => {
            if ten.is_empty() {
                return Err(sai("ten", "Chưa chọn file nào."));
            }
            let mut chon: Vec<String> = Vec::new();
            for x in &ten {
                let x = py::cat(x);
                if !ds.iter().any(|f| f.ten == x) {
                    return Err(sai("ten", "File này không còn trên máy chủ — tải lại trang."));
                }
                if !chon.iter().any(|c| c == x) {
                    chon.push(x.to_string());
                }
            }
            let nhieu_to = |c: &str| ds.iter().find(|f| f.ten == c).is_some_and(|f| f.to.len() > 1);
            if chon.len() != 1 || nhieu_to(&chon[0]) {
                so_to.clear(); // nhiều file / file tổng nhiều tờ: không nhận số tờ
            }
            chon
        }
        "tat_ca" => {
            so_to.clear();
            if ds.is_empty() {
                let cau = format!("Bộ \"{}\" chưa có file .dgn nào.", b.ten);
                return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "khong_co_file", &cau, None));
            }
            Vec::new()
        }
        _ => return Err(sai("kieu", "Kiểu đọc không hợp lệ.")),
    };
    // may_tho.xep_doc_ban_do: bộ chắc chắn đang dùng và mọi file chọn đều nằm trong cây tệp của bộ (vừa đọc ở trên)
    let ma_bo = b.ma.clone();
    #[derive(Serialize)]
    struct ThamSo<'a> {
        bo: &'a str,
        dgn: Vec<String>,
        ghi_de: bool,
        #[serde(skip_serializing_if = "str::is_empty")]
        so_to: &'a str,
    }
    let ts = ThamSo {
        bo: &ma_bo,
        dgn: chon.iter().map(|c| format!("{DGN}{ma_bo}/{c}")).collect(),
        ghi_de: true,
        so_to: &so_to,
    };
    // viec.tao: khóa trùng ban_do:<bộ> — việc đọc đang mở đã bị chặn ở trên (423) nên không trùng; lỗi khác → nhường
    let id: i64 = sqlx::query_scalar(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, khoa_trung, nguoi_tao_id) VALUES ($1, 'doc_ban_do', $2, $3, $4) RETURNING id",
    )
    .bind(db_id)
    .bind(sqlx::types::Json(&ts))
    .bind(format!("ban_do:{ma_bo}"))
    .bind(g.ai.nguoi_id)
    .fetch_one(&mut *g.kn)
    .await?;
    let viec = viec_json(&mut *g.kn, id).await?;
    g.phat("them", "viec", id, db_id, &viec).await?;
    #[derive(Serialize)]
    struct NkViec<'a, T> {
        loai: &'a str,
        tham_so: &'a T,
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "viec",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<()>,
        sau: Some(NkViec {
            loai: "doc_ban_do",
            tham_so: &ts,
        }),
        dia_ban_id: Some(db_id),
    })
    .await?;
    #[derive(Serialize)]
    struct Ra {
        viec: Box<serde_json::value::RawValue>,
        dung_so_to: bool,
    }
    // tham_so của viec_json là chữ của JSONB (", " ": "): viết gọn như JSONResponse của bản Python
    let viec = serde_json::value::RawValue::from_string(super::than_gon(viec.get())?).map_err(|_| Loi::Nhuong("JSON không đọc được"))?;
    tra(
        StatusCode::CREATED,
        &Ra {
            viec,
            dung_so_to: !so_to.is_empty(),
        },
    )
}

/// Đường dẫn đã ở dạng ho_so_quet.chuan_duong trả nguyên (không '\\', ':', '.', '..', đoạn rỗng, trắng đầu / cuối).
fn la_duong_chuan(d: &str) -> bool {
    !d.contains(['\\', ':']) && py::cat(d) == d && d.split('/').all(|x| !x.is_empty() && x != "." && x != "..")
}

/// DELETE /api/v1/dia-ban/{id}/quan-tri-ban-do/to-khong-ro-nguon?ma=&da_thay= → {da_xoa}
pub async fn xoa_khong_ro(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = Than::rong();
    let ma = ma_truy_van(g, &mut t);
    let da_thay = g.so_truy_van("da_thay", &mut t)?;
    t.xong()?;
    let (db_id, _, _) = dia_ban(g).await?;
    khoa_va_kiem(g, db_id).await?;
    let ds_bo = cac_bo(&mut *g.kn, db_id, false).await?;
    let i = tim_bo(&ds_bo, &ma)?;
    let b = &ds_bo[i];
    let (_, khong_ro) = ds_dgn(&mut *g.kn, db_id, b).await?;
    let so_moi = i64::try_from(khong_ro.len()).map_err(|_| Loi::Nhuong("quá nhiều tờ"))?;
    if so_moi != da_thay {
        let cau = format!(
            "Danh sách tờ không rõ nguồn vừa đổi: lúc bấm thấy {da_thay} tờ, giờ là {so_moi} tờ — chưa xóa gì; xem lại danh sách rồi bấm Xóa hẳn lần nữa."
        );
        return Err(api(StatusCode::CONFLICT, "du_lieu_doi", &cau, Some(("so_moi", so_moi.into()))));
    }
    let to: Vec<String> = khong_ro.into_iter().map(|(t, _)| t.to).collect();
    if !to.is_empty() {
        let (bo_id, ma_bo) = (b.id, b.ma.clone());
        let duong: Vec<String> = to
            .iter()
            .map(|t| format!("{TO}{ma_bo}/{t}.json"))
            .chain(to.iter().map(|t| format!("{TO}{ma_bo}/raw/{t}.raw.json")))
            .collect();
        // TDB.xoa chuẩn hóa đường dẫn (ho_so_quet.chuan_duong): dạng khác chuẩn thì bản Python xóa đường khác hoặc lỗi 500 → nhường
        // (trước khi ghi gì)
        if !duong.iter().all(|d| la_duong_chuan(d)) {
            return Err(Loi::Nhuong("tờ không rõ nguồn có tên không làm đường dẫn được"));
        }
        sqlx::query("DELETE FROM to_ban_do WHERE bo_id = $1 AND so_to = ANY($2)")
            .bind(bo_id)
            .bind(&to)
            .execute(&mut *g.kn)
            .await?;
        sqlx::query("DELETE FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = ANY($2)")
            .bind(db_id)
            .bind(&duong)
            .execute(&mut *g.kn)
            .await?;
        #[derive(Serialize)]
        struct TomTat<'a> {
            bo: &'a str,
            to: &'a [String],
        }
        bao_doi(g, db_id, "xoa_to_khong_ro", &TomTat { bo: &ma_bo, to: &to }).await?;
    }
    #[derive(Serialize)]
    struct Ra {
        da_xoa: Vec<String>,
    }
    tra(StatusCode::OK, &Ra { da_xoa: to })
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn mau_va_so_to() {
        assert!(kiem_mau("").is_ok() && kiem_mau("#A0b1C2").is_ok());
        assert!(kiem_mau("#aabbcc\n").is_ok() && kiem_mau("#aabbcc\n\n").is_err());
        assert!(kiem_mau("#abc").is_err() && kiem_mau("a0b1c2#").is_err());
        assert!(kiem_mau("red;position:fixed").is_err() && kiem_mau("#fff;position:fixed").is_err()); // #1032
        assert_eq!(so_to_doc(" 85 ").unwrap(), "85");
        assert_eq!(so_to_doc("").unwrap(), "");
        assert!(so_to_doc("0").is_err() && so_to_doc("8a").is_err());
    }

    #[test]
    fn duong_chuan_nhu_chuan_duong() {
        // tờ "x/y": chuan_duong giữ nguyên chữ nên bản Python xóa đúng đường đó — làm giống
        for ok in ["ban_do/cam_ly/77.json", "ban_do/cam_ly/raw/7 7.raw.json", "ban_do/a/x/y.json"] {
            assert!(la_duong_chuan(ok), "{ok}");
        }
        for la in [
            "ban_do/a/../b.json",
            "ban_do/a/./b.json",
            "ban_do/a/c:d.json",
            "ban_do/a/b\\c.json",
            "ban_do/a/7.json ",
            "ban_do//b.json",
        ] {
            assert!(!la_duong_chuan(la), "{la}");
        }
    }
}
