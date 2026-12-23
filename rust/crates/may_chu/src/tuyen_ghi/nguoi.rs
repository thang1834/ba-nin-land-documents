//! routers/quan_tri_nguoi.py — thêm / sửa người, cấp / bỏ quyền địa bàn, thu hồi thiết bị. Chỉ admin; không dùng Idempotency-Key, không
//! phát sự kiện (như bản Python).

use hyper::StatusCode;
use loi::py::cat;
use serde::Serialize;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{CHU_TU_DO, Chu, Than, mau};
use super::{Ghi, NhatKy, Rong, TraLoi, du_lieu_doi, tra, vi_pham_rang_buoc};
use crate::csdl::{gio, gio_hay_trong};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio;

/// mo_hinh.VAI_NGUOI, VAI_DIA_BAN
const VAI_NGUOI: [&str; 2] = ["admin", "nhan_vien"];
const VAI_DIA_BAN: [&str; 2] = ["sua", "xem"];

mau!(MAU_EMAIL, r"^[^@\s]+@[^@\s]+$");

/// dang_nhap.ra_nguoi
#[derive(Serialize)]
struct Nguoi {
    id: i64,
    email: String,
    ho_ten: String,
    vai: String,
    khoa: bool,
    phien_ban: i32,
}

/// quan_tri_nguoi.USER_COLUMNS — ảnh trước / sau của nhật ký.
#[derive(Serialize)]
struct AnhNguoi<'a> {
    email: &'a str,
    ho_ten: &'a str,
    vai: &'a str,
    khoa: bool,
}

macro_rules! cot_nguoi {
    () => {
        "id, email, ho_ten, vai, khoa, phien_ban"
    };
}

fn ra_nguoi(r: &PgRow) -> Kq<Nguoi> {
    Ok(Nguoi {
        id: r.try_get("id")?,
        email: r.try_get("email")?,
        ho_ten: r.try_get("ho_ten")?,
        vai: r.try_get("vai")?,
        khoa: r.try_get("khoa")?,
        phien_ban: r.try_get("phien_ban")?,
    })
}

impl Nguoi {
    fn anh(&self) -> AnhNguoi<'_> {
        AnhNguoi {
            email: &self.email,
            ho_ten: &self.ho_ten,
            vai: &self.vai,
            khoa: self.khoa,
        }
    }
}

async fn doc_nguoi(g: &mut Ghi<'_>, id: i64) -> Kq<Option<Nguoi>> {
    let sql = concat!("SELECT ", cot_nguoi!(), " FROM nguoi_dung WHERE id = $1");
    sqlx::query(sql)
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
        .as_ref()
        .map(ra_nguoi)
        .transpose()
}

/// quan_tri_nguoi._require_user
async fn tim_nguoi(g: &mut Ghi<'_>, id: i64) -> Kq<Nguoi> {
    doc_nguoi(g, id).await?.ok_or_else(|| khong_co("Không có người dùng này."))
}

/// quan_tri_nguoi._require_locality: (id, mã) theo mã.
async fn tim_dia_ban(g: &mut Ghi<'_>, ma: &str) -> Kq<i64> {
    sqlx::query_scalar("SELECT id FROM dia_ban WHERE ma = $1")
        .bind(ma)
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or_else(|| khong_co("Không có địa bàn này."))
}

/// POST /api/v1/quan-tri/nguoi-dung {email, ho_ten?, vai?} → 201.
pub async fn them(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let email = t.chu(
        "email",
        &Chu {
            it: 3,
            nhieu: 320,
            mau: Some(&MAU_EMAIL),
        },
    );
    let email = t.bat_buoc("email", email);
    let ho_ten = t.chu("ho_ten", &Chu { nhieu: 200, ..CHU_TU_DO });
    let ho_ten = t.mac_dinh("ho_ten", ho_ten, String::new());
    let vai = t.chon("vai", &VAI_NGUOI);
    let vai = t.mac_dinh("vai", vai, "nhan_vien");
    t.xong()?;
    let email = cat(&email);
    if !email.is_ascii() {
        return Err(Loi::Nhuong("email ngoài ASCII: lower() của Python")); // ràng buộc email = lower(email) của CSDL cũng theo lower của nó
    }
    let sql = concat!(
        "INSERT INTO nguoi_dung (email, ho_ten, vai) VALUES ($1, $2, $3) RETURNING ",
        cot_nguoi!()
    );
    let r = match sqlx::query(sql)
        .bind(email.to_ascii_lowercase())
        .bind(cat(&ho_ten))
        .bind(vai)
        .fetch_one(&mut *g.kn)
        .await
    {
        Ok(r) => r,
        Err(e) if vi_pham_rang_buoc(&e) => {
            return Err(api(
                StatusCode::CONFLICT,
                "da_co",
                "Gmail này đã có trong danh sách người dùng.",
                None,
            ));
        }
        Err(e) => return Err(e.into()),
    };
    let nd = ra_nguoi(&r)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "nguoi_dung",
        doi_tuong_id: Some(nd.id.to_string()),
        truoc: None::<Rong>,
        sau: Some(nd.anh()),
        dia_ban_id: None,
    })
    .await?;
    tra(StatusCode::CREATED, &nd)
}

/// PATCH /api/v1/quan-tri/nguoi-dung/{id} {phien_ban, ho_ten?, vai?, khoa?} — null = không đổi.
pub async fn sua(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", i64::from(i32::MIN), i64::from(i32::MAX));
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let ho_ten = t.chu("ho_ten", &Chu { nhieu: 200, ..CHU_TU_DO });
    let ho_ten = Than::hay_rong(ho_ten).flatten();
    let vai = t.chon("vai", &VAI_NGUOI);
    let vai = Than::hay_rong(vai).flatten();
    let khoa = t.co_khong("khoa");
    let khoa = Than::hay_rong(khoa).flatten();
    t.xong()?;
    if id == g.ai.nguoi_id && (khoa == Some(true) || vai.is_some_and(|v| v != "admin")) {
        let cau = "Không tự khóa hay tự bỏ quyền quản trị của chính mình — nhờ quản trị khác làm.";
        return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "du_lieu_sai", cau, None));
    }
    let truoc = tim_nguoi(g, id).await?;
    let sql = concat!(
        "UPDATE nguoi_dung SET ho_ten = coalesce($3, ho_ten), vai = coalesce($4, vai), khoa = coalesce($5, khoa),
                phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING ",
        cot_nguoi!()
    );
    let moi = sqlx::query(sql)
        .bind(id)
        .bind(phien_ban)
        .bind(ho_ten)
        .bind(vai)
        .bind(khoa)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(moi) = moi else {
        // dong_bo._con_khong: còn thì 409 kèm bản mới, không thì 404
        return match doc_nguoi(g, id).await? {
            Some(hien) => du_lieu_doi(&hien),
            None => Err(khong_co("Không có bản ghi này (có thể đã bị xóa).")),
        };
    };
    let nd = ra_nguoi(&moi)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "nguoi_dung",
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(truoc.anh()),
        sau: Some(nd.anh()),
        dia_ban_id: None,
    })
    .await?;
    tra(StatusCode::OK, &nd)
}

/// PUT /api/v1/quan-tri/nguoi-dung/{id}/quyen/{dia_ban} {vai: sua|xem}.
pub async fn cap_quyen(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Vai<'a> {
        vai: &'a str,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        nguoi_dung_id: i64,
        dia_ban: &'a str,
        vai: &'a str,
    }
    let (id, ma) = (g.id()?, g.ma()?);
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let vai = t.chon("vai", &VAI_DIA_BAN);
    let vai = t.bat_buoc("vai", vai);
    t.xong()?;
    let nd = tim_nguoi(g, id).await?;
    let db = tim_dia_ban(g, ma).await?;
    let cu = sqlx::query("SELECT id, vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2 FOR UPDATE")
        .bind(nd.id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    let truoc = match &cu {
        Some(r) => {
            let vai_cu: String = r.try_get("vai")?;
            sqlx::query("UPDATE quyen_dia_ban SET vai = $2 WHERE id = $1")
                .bind(r.try_get::<i64, _>("id")?)
                .bind(vai)
                .execute(&mut *g.kn)
                .await?;
            Some(vai_cu)
        }
        None => {
            sqlx::query("INSERT INTO quyen_dia_ban (nguoi_dung_id, dia_ban_id, vai) VALUES ($1, $2, $3)")
                .bind(nd.id)
                .bind(db)
                .bind(vai)
                .execute(&mut *g.kn)
                .await?;
            None
        }
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "cap_quyen",
        doi_tuong: "quyen_dia_ban",
        doi_tuong_id: Some(format!("{}:{ma}", nd.id)),
        truoc: truoc.as_deref().map(|v| Vai { vai: v }),
        sau: Some(Vai { vai }),
        dia_ban_id: Some(db),
    })
    .await?;
    tra(
        StatusCode::OK,
        &Ra {
            nguoi_dung_id: nd.id,
            dia_ban: ma,
            vai,
        },
    )
}

/// DELETE /api/v1/quan-tri/nguoi-dung/{id}/quyen/{dia_ban}.
pub async fn bo_quyen(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Vai {
        vai: String,
    }
    let (id, ma) = (g.id()?, g.ma()?);
    g.ai.chi_admin()?;
    let nd = tim_nguoi(g, id).await?;
    let db = tim_dia_ban(g, ma).await?;
    let Some(r) = sqlx::query("SELECT id, vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
        .bind(nd.id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?
    else {
        return Err(khong_co("Người này không có quyền ở địa bàn này."));
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "bo_quyen",
        doi_tuong: "quyen_dia_ban",
        doi_tuong_id: Some(format!("{}:{ma}", nd.id)),
        truoc: Some(Vai { vai: r.try_get("vai")? }),
        sau: None::<Rong>,
        dia_ban_id: Some(db),
    })
    .await?;
    sqlx::query("DELETE FROM quyen_dia_ban WHERE id = $1")
        .bind(r.try_get::<i64, _>("id")?)
        .execute(&mut *g.kn)
        .await?;
    tra(StatusCode::OK, &serde_json::json!({"ok": true}))
}

/// POST /api/v1/quan-tri/thiet-bi/{id}/thu-hoi: mọi phiên của thiết bị hết hiệu lực ngay. Đã thu hồi thì trả như cũ, không ghi lại.
pub async fn thu_hoi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau {
        ten: String,
        nguoi_dung_id: i64,
    }
    #[derive(Serialize)]
    struct Ra {
        id: i64,
        ten: String,
        loai: String,
        ban_app: Option<i32>,
        tao_luc: String,
        dung_cuoi_luc: String,
        thu_hoi_luc: Option<String>,
        nguoi_dung_id: i64,
    }
    let id = g.id()?;
    g.ai.chi_admin()?;
    let Some(r) = sqlx::query("SELECT ten, nguoi_dung_id, thu_hoi_luc IS NULL AS con FROM thiet_bi WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
    else {
        return Err(khong_co("Không có thiết bị này."));
    };
    if r.try_get::<bool, _>("con")? {
        sqlx::query("UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = $1")
            .bind(id)
            .execute(&mut *g.kn)
            .await?;
        g.nhat_ky(NhatKy {
            hanh_dong: "thu_hoi",
            doi_tuong: "thiet_bi",
            doi_tuong_id: Some(id.to_string()),
            truoc: None::<Rong>,
            sau: Some(Sau {
                ten: r.try_get("ten")?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
            }),
            dia_ban_id: None,
        })
        .await?;
    }
    let r = sqlx::query(concat!(
        "SELECT id, nguoi_dung_id, ten, loai, ban_app, ",
        sql_gio!("tao_luc"),
        " AS tao_luc, ",
        sql_gio!("dung_cuoi_luc"),
        " AS dung_cuoi_luc, ",
        sql_gio!("thu_hoi_luc"),
        " AS thu_hoi_luc FROM thiet_bi WHERE id = $1"
    ))
    .bind(id)
    .fetch_one(&mut *g.kn)
    .await?;
    tra(
        StatusCode::OK,
        &Ra {
            id: r.try_get("id")?,
            ten: r.try_get("ten")?,
            loai: r.try_get("loai")?,
            ban_app: r.try_get("ban_app")?,
            tao_luc: gio(&r, "tao_luc")?,
            dung_cuoi_luc: gio(&r, "dung_cuoi_luc")?,
            thu_hoi_luc: gio_hay_trong(&r, "thu_hoi_luc")?,
            nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        },
    )
}
