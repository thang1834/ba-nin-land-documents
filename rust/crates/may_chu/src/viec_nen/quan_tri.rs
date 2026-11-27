//! `banin-may-chu quan-tri <lệnh> …` = `python -m trung_tam.quan_tri <lệnh> …` (trung_tam/quan_tri.py): người dùng, quyền địa bàn,
//! thiết bị — cùng tham số, câu in, mã thoát, cùng dòng CSDL và nhật ký (người làm trống). Các lệnh `nhap-*` (đọc file của data/ bằng
//! scripts/ của Python) nhường bản Python.

use std::io::Write;
use std::process::ExitCode;

use chrono::{DateTime, Local};
use loi::py::cat;
use serde_json::{Value, json};
use sqlx::postgres::PgRow;
use sqlx::{Connection, PgConnection, Row};

use super::{DongLenh, Kq, Thoat, Tuy, doc_dong_lenh, ghi_xong, ket_noi, ma_thoat, nhat_ky};

/// mo_hinh.VAI_NGUOI; quyền: mo_hinh.VAI_DIA_BAN + 'bo'
const VAI_NGUOI: [&str; 2] = ["admin", "nhan_vien"];
const VAI_QUYEN: [&str; 3] = ["sua", "xem", "bo"];

const fn gt(ten: &'static str) -> Tuy {
    Tuy { ten, gia_tri: true }
}

pub async fn chay(args: &[String]) -> ExitCode {
    ma_thoat(lam(args).await)
}

async fn lam(args: &[String]) -> Kq<()> {
    let Some((lenh, sau)) = args.split_first() else {
        return Err(Thoat::Nhuong("thiếu lệnh"));
    };
    // dòng lệnh đọc xong mới nối CSDL (argparse cũng vậy: tham số sai thì không chạm CSDL)
    let viec = match lenh.as_str() {
        "them-nguoi" => {
            let d = doc_dong_lenh(sau, &[gt("email"), gt("ho-ten"), gt("vai")], 0)?;
            Viec::ThemNguoi {
                email: bat_buoc(&d, "email")?,
                ho_ten: d.lay("ho-ten").unwrap_or("").to_string(),
                vai: chon(&d, "vai", &VAI_NGUOI)?.unwrap_or("nhan_vien"),
            }
        }
        "quyen" => {
            let d = doc_dong_lenh(sau, &[gt("email"), gt("dia-ban"), gt("vai")], 0)?;
            Viec::Quyen {
                email: bat_buoc(&d, "email")?,
                dia_ban: bat_buoc(&d, "dia-ban")?,
                vai: chon(&d, "vai", &VAI_QUYEN)?.ok_or(Thoat::Nhuong("thiếu --vai"))?,
            }
        }
        "khoa-nguoi" => Viec::KhoaNguoi {
            email: bat_buoc(&doc_dong_lenh(sau, &[gt("email")], 0)?, "email")?,
        },
        "thiet-bi" => {
            let d = doc_dong_lenh(
                sau,
                &[
                    gt("email"),
                    Tuy {
                        ten: "ca-da-thu-hoi",
                        gia_tri: false,
                    },
                ],
                0,
            )?;
            Viec::ThietBi {
                email: d.lay("email").filter(|e| !e.is_empty()).map(String::from),
                ca: d.co("ca-da-thu-hoi"),
            }
        }
        "thu-hoi-thiet-bi" => {
            let d = doc_dong_lenh(sau, &[], 1)?;
            let so = d.vi_tri.first().map_or("", String::as_str);
            // type=int của argparse nhận cả " 7", "+7", "1_0", chữ số ngoài ASCII: chỉ làm dạng chữ số ASCII trần
            if so.is_empty() || !so.bytes().all(|c| c.is_ascii_digit()) {
                return Err(Thoat::Nhuong("số thiết bị dạng lạ"));
            }
            Viec::ThuHoi {
                id: so.parse().map_err(|_| Thoat::Nhuong("số thiết bị quá lớn"))?,
            }
        }
        _ => return Err(Thoat::Nhuong("lệnh nhap-* hay lệnh lạ")),
    };
    let mut kn = ket_noi().await?;
    let mut gd = kn.begin().await?;
    let cau = viec.lam(&mut gd).await?;
    ghi_xong(gd).await?;
    // in sau khi commit: đã in thì không nhường nữa (bản Python in lại). println! panic khi stdout đã đóng (`… | head -1`): ghi thẳng,
    // hỏng thì mã 1 như BrokenPipeError của bản Python
    let mut ra = std::io::stdout().lock();
    for dong in cau {
        writeln!(ra, "{dong}").map_err(|e| Thoat::Hong(format!("Không in được: {:?}", e.kind())))?;
    }
    ra.flush().map_err(|e| Thoat::Hong(format!("Không in được: {:?}", e.kind())))?;
    Ok(())
}

fn bat_buoc(d: &DongLenh, ten: &str) -> Kq<String> {
    d.lay(ten).map(String::from).ok_or(Thoat::Nhuong("thiếu tùy chọn bắt buộc"))
}

fn chon(d: &DongLenh, ten: &str, cac: &[&'static str]) -> Kq<Option<&'static str>> {
    match d.lay(ten) {
        None => Ok(None),
        Some(v) => cac
            .iter()
            .find(|c| **c == v)
            .copied()
            .map(Some)
            .ok_or(Thoat::Nhuong("giá trị ngoài choices")),
    }
}

/// `email.strip().lower()`: lower() của Python theo Unicode (và ràng buộc email = lower(email) của CSDL theo lower của PostgreSQL) —
/// chỉ làm Gmail ASCII.
fn chu_thuong(email: &str) -> Kq<String> {
    let e = cat(email);
    if !e.is_ascii() {
        return Err(Thoat::Nhuong("email ngoài ASCII"));
    }
    Ok(e.to_ascii_lowercase())
}

enum Viec {
    ThemNguoi { email: String, ho_ten: String, vai: &'static str },
    Quyen { email: String, dia_ban: String, vai: &'static str },
    KhoaNguoi { email: String },
    ThietBi { email: Option<String>, ca: bool },
    ThuHoi { id: i64 },
}

/// Một dòng nguoi_dung (COT của quan_tri.py + id, phiên bản).
struct Nguoi {
    id: i64,
    email: String,
    ho_ten: String,
    vai: String,
    khoa: bool,
}

macro_rules! cot_nguoi {
    () => {
        "id, email, ho_ten, vai, khoa"
    };
}

impl Nguoi {
    fn doc(r: &PgRow) -> Kq<Nguoi> {
        Ok(Nguoi {
            id: r.try_get("id")?,
            email: r.try_get("email")?,
            ho_ten: r.try_get("ho_ten")?,
            vai: r.try_get("vai")?,
            khoa: r.try_get("khoa")?,
        })
    }

    /// nhat_ky.anh(nd, COT)
    fn anh(&self) -> Value {
        json!({"email": self.email, "ho_ten": self.ho_ten, "vai": self.vai, "khoa": self.khoa})
    }
}

async fn nguoi_khoa_dong(kn: &mut PgConnection, email: &str) -> Kq<Option<Nguoi>> {
    let sql = concat!("SELECT ", cot_nguoi!(), " FROM nguoi_dung WHERE email = $1 FOR UPDATE");
    sqlx::query(sql)
        .bind(email)
        .fetch_optional(kn)
        .await?
        .as_ref()
        .map(Nguoi::doc)
        .transpose()
}

/// quan_tri._nguoi_theo_email: câu lỗi mang email như người gõ (chưa cắt / hạ chữ).
async fn nguoi_theo_email(kn: &mut PgConnection, email: &str) -> Kq<Nguoi> {
    nguoi_khoa_dong(kn, &chu_thuong(email)?)
        .await?
        .ok_or_else(|| Thoat::Dung(format!("Không có người dùng {email} — thêm bằng them-nguoi")))
}

impl Viec {
    async fn lam(self, kn: &mut PgConnection) -> Kq<Vec<String>> {
        match self {
            Viec::ThemNguoi { email, ho_ten, vai } => them_nguoi(kn, &email, &ho_ten, vai).await.map(|c| vec![c]),
            Viec::Quyen { email, dia_ban, vai } => dat_quyen(kn, &email, &dia_ban, vai).await.map(|c| vec![c]),
            Viec::KhoaNguoi { email } => khoa_nguoi(kn, &email).await.map(|c| vec![c]),
            Viec::ThietBi { email, ca } => ds_thiet_bi(kn, email.as_deref(), ca).await,
            Viec::ThuHoi { id } => thu_hoi(kn, id).await.map(|c| vec![c]),
        }
    }
}

/// quan_tri.them_nguoi + câu in của main.
async fn them_nguoi(kn: &mut PgConnection, email: &str, ho_ten: &str, vai: &str) -> Kq<String> {
    let email = chu_thuong(email)?;
    let ho_ten = cat(ho_ten);
    let (nd, da_co) = match nguoi_khoa_dong(kn, &email).await? {
        None => {
            let sql = concat!(
                "INSERT INTO nguoi_dung (email, ho_ten, vai) VALUES ($1, $2, $3) RETURNING ",
                cot_nguoi!()
            );
            let nd = Nguoi::doc(&sqlx::query(sql).bind(&email).bind(ho_ten).bind(vai).fetch_one(&mut *kn).await?)?;
            nhat_ky(kn, "them", "nguoi_dung", &nd.id.to_string(), None, Some(nd.anh()), None).await?;
            (nd, false)
        }
        Some(cu) => {
            // họ tên trống thì giữ; vai theo lệnh; mở khóa; phiên bản + 1 (sua_luc không đổi — ORM của bản Python không đặt)
            let sql = concat!(
                "UPDATE nguoi_dung SET ho_ten = CASE WHEN $2 = '' THEN ho_ten ELSE $2 END, vai = $3, khoa = false,
                        phien_ban = phien_ban + 1
                  WHERE id = $1 RETURNING ",
                cot_nguoi!()
            );
            let nd = Nguoi::doc(&sqlx::query(sql).bind(cu.id).bind(ho_ten).bind(vai).fetch_one(&mut *kn).await?)?;
            nhat_ky(kn, "sua", "nguoi_dung", &nd.id.to_string(), Some(cu.anh()), Some(nd.anh()), None).await?;
            (nd, true)
        }
    };
    let viec = if da_co { "Đã cập nhật" } else { "Đã thêm" };
    Ok(format!("{viec} {} (vai {})", nd.email, nd.vai))
}

/// quan_tri.dat_quyen
async fn dat_quyen(kn: &mut PgConnection, email: &str, ma_dia_ban: &str, vai: &str) -> Kq<String> {
    let nd = nguoi_theo_email(kn, email).await?;
    let db: Option<(i64, String)> = sqlx::query_as("SELECT id, ma FROM dia_ban WHERE ma = $1")
        .bind(ma_dia_ban)
        .fetch_optional(&mut *kn)
        .await?;
    let Some((db_id, db_ma)) = db else {
        return Err(Thoat::Dung(format!("Không có địa bàn {ma_dia_ban}")));
    };
    let q: Option<(i64, String)> =
        sqlx::query_as("SELECT id, vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2 FOR UPDATE")
            .bind(nd.id)
            .bind(db_id)
            .fetch_optional(&mut *kn)
            .await?;
    let khoa = format!("{}:{db_ma}", nd.id);
    if vai == "bo" {
        let Some((q_id, q_vai)) = q else {
            return Ok(format!("{} không có quyền ở {db_ma}", nd.email));
        };
        nhat_ky(
            kn,
            "bo_quyen",
            "quyen_dia_ban",
            &khoa,
            Some(json!({"vai": q_vai})),
            None,
            Some(db_id),
        )
        .await?;
        sqlx::query("DELETE FROM quyen_dia_ban WHERE id = $1")
            .bind(q_id)
            .execute(&mut *kn)
            .await?;
        return Ok(format!("Đã bỏ quyền của {} ở {db_ma}", nd.email));
    }
    let truoc = q.as_ref().map(|(_, v)| json!({"vai": v}));
    nhat_ky(
        kn,
        "cap_quyen",
        "quyen_dia_ban",
        &khoa,
        truoc,
        Some(json!({"vai": vai})),
        Some(db_id),
    )
    .await?;
    match q {
        None => {
            sqlx::query("INSERT INTO quyen_dia_ban (nguoi_dung_id, dia_ban_id, vai) VALUES ($1, $2, $3)")
                .bind(nd.id)
                .bind(db_id)
                .bind(vai)
                .execute(&mut *kn)
                .await?;
        }
        Some((q_id, q_vai)) if q_vai != vai => {
            sqlx::query("UPDATE quyen_dia_ban SET vai = $2 WHERE id = $1")
                .bind(q_id)
                .bind(vai)
                .execute(&mut *kn)
                .await?;
        }
        Some(_) => {}
    }
    let note = if nd.vai == "admin" {
        " (admin vốn làm được mọi địa bàn)"
    } else {
        ""
    };
    Ok(format!("{}: quyền {vai} ở {db_ma}{note}", nd.email))
}

/// quan_tri.khoa_nguoi
async fn khoa_nguoi(kn: &mut PgConnection, email: &str) -> Kq<String> {
    let nd = nguoi_theo_email(kn, email).await?;
    if nd.vai == "admin" && !nd.khoa {
        let con: i64 = sqlx::query_scalar("SELECT count(*) FROM nguoi_dung WHERE vai = 'admin' AND khoa IS false")
            .fetch_one(&mut *kn)
            .await?;
        if con <= 1 {
            return Err(Thoat::Dung("Đây là admin cuối cùng còn mở — thêm admin khác trước".into()));
        }
    }
    if nd.khoa {
        return Ok(format!("{} đã bị khóa từ trước", nd.email));
    }
    let sql = concat!(
        "UPDATE nguoi_dung SET khoa = true, phien_ban = phien_ban + 1 WHERE id = $1 RETURNING ",
        cot_nguoi!()
    );
    let moi = Nguoi::doc(&sqlx::query(sql).bind(nd.id).fetch_one(&mut *kn).await?)?;
    nhat_ky(kn, "sua", "nguoi_dung", &nd.id.to_string(), Some(nd.anh()), Some(moi.anh()), None).await?;
    Ok(format!("Đã khóa {} — mọi phiên bị từ chối từ yêu cầu kế tiếp", nd.email))
}

/// `t.astimezone().strftime('%d/%m/%Y %H:%M')`: giờ theo múi của máy chạy lệnh (TZ / /etc/localtime), không theo phiên CSDL.
fn gio(giay: i64) -> Kq<String> {
    let t = DateTime::from_timestamp(giay, 0).ok_or(Thoat::Nhuong("giờ ngoài khoảng"))?;
    Ok(t.with_timezone(&Local).format("%d/%m/%Y %H:%M").to_string())
}

/// quan_tri.ds_thiet_bi + dòng in của main.
async fn ds_thiet_bi(kn: &mut PgConnection, email: Option<&str>, ca: bool) -> Kq<Vec<String>> {
    let email = email.map(chu_thuong).transpose()?;
    let rs = sqlx::query(
        "SELECT tb.id, nd.email, tb.ten, tb.loai, tb.ban_app,
                floor(extract(epoch FROM tb.dung_cuoi_luc))::bigint AS dung, floor(extract(epoch FROM tb.thu_hoi_luc))::bigint AS thu_hoi
           FROM thiet_bi tb JOIN nguoi_dung nd ON nd.id = tb.nguoi_dung_id
          WHERE ($1::text IS NULL OR nd.email = $1) AND ($2 OR tb.thu_hoi_luc IS NULL)
          ORDER BY tb.id",
    )
    .bind(email)
    .bind(ca)
    .fetch_all(&mut *kn)
    .await?;
    let mut ra = Vec::with_capacity(rs.len());
    for r in &rs {
        let id: i64 = r.try_get("id")?;
        let email: String = r.try_get("email")?;
        let ten: String = r.try_get("ten")?;
        let loai: String = r.try_get("loai")?;
        let ban = match r.try_get::<Option<i32>, _>("ban_app")? {
            Some(b) if b != 0 => b.to_string(),
            _ => "?".into(),
        };
        let dung = gio(r.try_get("dung")?)?;
        let thu_hoi = match r.try_get::<Option<i64>, _>("thu_hoi")? {
            Some(g) => format!("\tthu hồi {}", gio(g)?),
            None => String::new(),
        };
        ra.push(format!("{id}\t{email}\t{ten}\t{loai}\tbản {ban}\tdùng cuối {dung}{thu_hoi}"));
    }
    Ok(ra)
}

/// quan_tri.thu_hoi_thiet_bi
async fn thu_hoi(kn: &mut PgConnection, id: i64) -> Kq<String> {
    let tb: Option<(String, i64, bool)> =
        sqlx::query_as("SELECT ten, nguoi_dung_id, thu_hoi_luc IS NOT NULL FROM thiet_bi WHERE id = $1 FOR UPDATE")
            .bind(id)
            .fetch_optional(&mut *kn)
            .await?;
    let Some((ten, nguoi_dung_id, da_thu)) = tb else {
        return Err(Thoat::Dung(format!("Không có thiết bị số {id}")));
    };
    if da_thu {
        return Ok(format!("Thiết bị {id} ({ten}) đã thu hồi từ trước"));
    }
    sqlx::query("UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = $1")
        .bind(id)
        .execute(&mut *kn)
        .await?;
    let sau = json!({"ten": ten, "nguoi_dung_id": nguoi_dung_id});
    nhat_ky(kn, "thu_hoi", "thiet_bi", &id.to_string(), None, Some(sau), None).await?;
    Ok(format!("Đã thu hồi thiết bị {id} ({ten}) — mọi phiên của nó hết hiệu lực ngay"))
}
