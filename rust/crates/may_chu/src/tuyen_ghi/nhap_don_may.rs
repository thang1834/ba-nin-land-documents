//! PUT /api/v1/nhap/dia-ban/{id}/don (routers/nhap.so_don): sổ đơn của trang Nhập đơn trên máy quản trị (`day_len.day_so_don`) vào bảng
//! don_dkdd — mỗi đơn trên máy một đơn (`ma_khach` = 'may_quan_tri:<id>'), giữ ngày / giờ lưu, so ba phía bằng `form.may_quan_tri`
//! {id, rev, phien_ban, gio_ro}: máy không đổi → không đụng (chỉ cập nhật nhãn gio_ro); máy đổi mà máy chủ cũng đổi → `giu_may_chu` (trừ
//! khi ghi_de; đơn đã chuyển OCR trên web thì không đè cả khi ghi_de); mã trùng đơn khác → `trung_ma`; mã / thôn sai → `loi`.
//!
//! Nhường Python: lỗi lồng trong một đơn (pydantic báo ở loc lồng — kể cả thiếu trường), số pydantic tự đổi kiểu, ngày / giờ viết khác
//! `YYYY-MM-DD` / `YYYY-MM-DDTHH:MM:SS` (pydantic còn nhận nhiều cách viết, có múi giờ), id đơn có chữ số ngoài ASCII (`\d` của pydantic),
//! chữ dài hơn cột hay có NUL (Python lỗi CSDL), tệp chỉ còn trên Drive (bản Python tải về), form / form.may_quan_tri của đơn trong CSDL
//! không phải dict (Python lỗi), form gửi lên có chữ / số bản Rust không ghi trùng Python.

use hyper::StatusCode;
use loi::ma::{khoa_ma_ho_so, ma_tu_thu_muc};
use loi::py::noi_tu;
use serde::Serialize;
use sqlx::Row;

use super::don::{KHOA_DON, LOI_MA, dat_khoa, dung};
use super::nhap::{bang, chu, day_len, dia_ban, jsonb, kho, kho_co_byte, loi_thieu, thieu};
use super::nhap_chung::gio_thuong;
use super::than::{Chu, Than, mau};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(MAU_ID, r"^\d{8}_\d{6}_[0-9a-f]{4}$");
mau!(MAU_SHA, r"^[0-9a-f]{64}$");
mau!(MAU_TRANG_THAI, r"^(da_luu|da_chuyen|huy)$");
/// don_dkdd.ADMIN_MACHINE_CLIENT_PREFIX
const MA_KHACH_MAY: &str = "may_quan_tri:";
/// routers/nhap.ADMIN_MACHINE_SOURCE
const NGUON_MAY: &str = "may_quan_tri";

/// Một đơn gửi lên (DonMay).
struct DonMay {
    id: String,
    rev: i64,
    ngay_luu: String,
    /// `YYYY-MM-DDTHH:MM:SS`, giờ Việt Nam không múi
    tao_luc: String,
    gio_ro: bool,
    ma: String,
    thon: String,
    ho_ten: String,
    mau: String,
    so_thua: i64,
    trang_thai: String,
    form: J,
    ky_bu_luc: Option<String>,
    phien: String,
    tep: Vec<Option<String>>,
}

fn rb(it: usize, nhieu: usize, mau: Option<&'static std::sync::LazyLock<Option<regex::Regex>>>) -> Chu {
    Chu { it, nhieu, mau }
}

/// Chữ ngày / giờ bắt buộc: chỉ dạng máy quản trị gửi; còn lại nhường.
fn ngay(c: &mut Than, ten: &'static str) -> Kq<String> {
    let co = c.chu(ten, &chu(0, usize::MAX));
    let s = c.bat_buoc(ten, co);
    if crate::json_py::ngay_thuong(&s).is_none() {
        return Err(Loi::Nhuong("ngày viết khác YYYY-MM-DD"));
    }
    Ok(s)
}

fn gio(s: &str) -> Kq<String> {
    gio_thuong(s)?.ok_or(Loi::Nhuong("giờ rỗng"))
}

fn doc_don(c: &mut Than) -> Kq<DonMay> {
    let co = c.chu("id", &rb(0, usize::MAX, Some(&MAU_ID)));
    let id = c.bat_buoc("id", co);
    if !id.is_ascii() {
        return Err(Loi::Nhuong("id đơn có chữ số ngoài ASCII"));
    }
    let co = c.so("rev", 0, i64::MAX);
    let rev = c.bat_buoc("rev", co);
    let ngay_luu = ngay(c, "ngay_luu")?;
    let co = c.chu("tao_luc", &chu(0, usize::MAX));
    let tao_luc = gio(&c.bat_buoc("tao_luc", co))?;
    let co = c.co_khong("gio_ro");
    let gio_ro = c.mac_dinh("gio_ro", co, true);
    let co = c.chu("ma", &chu(1, 60));
    let ma = c.bat_buoc("ma", co);
    let co = c.chu("thon", &chu(1, 200));
    let thon = c.bat_buoc("thon", co);
    let co = c.chu("ho_ten", &chu(0, 200));
    let ho_ten = c.mac_dinh("ho_ten", co, String::new());
    let co = c.chu("mau", &chu(0, 10));
    let mau = c.mac_dinh("mau", co, String::new());
    let co = c.so("so_thua", 0, 1000);
    let so_thua = c.mac_dinh("so_thua", co, 0);
    let co = c.chu("trang_thai", &rb(0, usize::MAX, Some(&MAU_TRANG_THAI)));
    let trang_thai = c.bat_buoc("trang_thai", co);
    let co = c.dict_py("form");
    let form = c.mac_dinh("form", co, "{}".to_string());
    let co = c.chu("ky_bu_luc", &chu(0, usize::MAX));
    let ky_bu_luc = match Than::hay_rong(co).flatten() {
        None => None,
        Some(s) => Some(gio(&s)?),
    };
    let co = c.chu("phien", &chu(0, 120));
    let phien = c.mac_dinh("phien", co, String::new());
    let co = c.mo_hinh_chu("tep", &["don", "cccd", "chu_ky", "truoc", "sau"], &MAU_SHA);
    let tep = c.mac_dinh("tep", co, vec![None; 5]);
    Ok(DonMay {
        id,
        rev,
        ngay_luu,
        tao_luc,
        gio_ro,
        ma,
        thon,
        ho_ten,
        mau,
        so_thua,
        trang_thai,
        form: bj::doc(form.as_bytes())?,
        ky_bu_luc,
        phien,
        tep,
    })
}

fn chu_j(s: &str) -> J {
    J::Chu(s.into())
}

fn tu(cap: Vec<(&str, J)>) -> J {
    J::Tu(cap.into_iter().map(|(k, v)| (k.into(), v)).collect())
}

/// Đơn đang có trên máy chủ (cùng ma_khach), khóa dòng.
struct Cu {
    id: i64,
    form: J,
    phien_ban: i32,
    trang_thai: String,
    chuyen: J,
    ma: String,
    sua_luc: String,
}

#[derive(Serialize)]
struct Giu {
    ma: String,
    nguoi: String,
    luc: String,
    ly_do: &'static str,
}

#[derive(Serialize)]
struct Trung {
    ma: String,
    ngay: String,
    nguon: String,
    tu_may: bool,
}

#[derive(Serialize)]
struct LoiDon {
    ma: String,
    cau: String,
}

#[derive(Serialize, Default)]
struct Ra {
    them: i64,
    sua: i64,
    huy: i64,
    khong_doi: i64,
    bo_qua: i64,
    giu_may_chu: Vec<Giu>,
    trung_ma: Vec<Trung>,
    loi: Vec<LoiDon>,
}

/// TN.tep_id: INSERT … ON CONFLICT DO NOTHING rồi đọc id (câu như bản Python — số của bộ đếm id cũng tiêu như vậy).
async fn tep_id(g: &mut Ghi<'_>, sha: &str, co: i64) -> Kq<i64> {
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    Ok(sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_one(&mut *g.kn)
        .await?)
}

/// don_dkdd._record_upload + TN.tep_id (so_don gọi cả hai cho mỗi tệp mới).
async fn tep_cua(g: &mut Ghi<'_>, db: i64, sha: &str, co: i64) -> Kq<i64> {
    let tid = tep_id(g, sha, co).await?;
    sqlx::query(
        "INSERT INTO tep_tai_len (dia_ban_id, tep_id, nguoi_dung_id) VALUES ($1, $2, $3) ON CONFLICT (dia_ban_id, tep_id) DO NOTHING",
    )
    .bind(db)
    .bind(tid)
    .bind(g.ai.nguoi_id)
    .execute(&mut *g.kn)
    .await?;
    tep_id(g, sha, co).await
}

async fn doc_cu(g: &mut Ghi<'_>, db: i64, ma_khach: &str) -> Kq<Option<Cu>> {
    let r = sqlx::query(concat!(
        "SELECT id, form::text AS form, phien_ban, trang_thai, chuyen::text AS chuyen, ma, ",
        sql_gio!("sua_luc"),
        " AS sua_luc FROM don_dkdd WHERE dia_ban_id = $1 AND ma_khach = $2 FOR UPDATE"
    ))
    .bind(db)
    .bind(ma_khach)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(r) = r else { return Ok(None) };
    let doc = |ten: &str| -> Kq<J> {
        match r.try_get::<Option<String>, _>(ten)? {
            None => Ok(J::Rong),
            Some(s) => bj::doc(s.as_bytes()),
        }
    };
    Ok(Some(Cu {
        id: r.try_get("id")?,
        form: doc("form")?,
        phien_ban: r.try_get("phien_ban")?,
        trang_thai: r.try_get("trang_thai")?,
        chuyen: doc("chuyen")?,
        ma: r.try_get("ma")?,
        sua_luc: r.try_get("sua_luc")?,
    }))
}

/// `dict((d.form or {}).get('may_quan_tri') or {})`; form / may_quan_tri có mà không phải dict → nhường (Python lỗi).
fn may_cua(form: &J) -> Kq<J> {
    let form = match form {
        J::Tu(_) => form,
        v if !dung(v) => return Ok(J::Tu(Vec::new())),
        _ => return Err(Loi::Nhuong("form của đơn không phải dict")),
    };
    match form.lay("may_quan_tri") {
        Some(v @ J::Tu(_)) => Ok(v.clone()),
        Some(v) if dung(v) => Err(Loi::Nhuong("form.may_quan_tri không phải dict")),
        _ => Ok(J::Tu(Vec::new())),
    }
}

/// _last_form_editor: (Gmail, lúc) của lần đổi gần nhất ngay trên máy chủ.
async fn nguoi_sua_don(g: &mut Ghi<'_>, d: &Cu) -> Kq<(String, String)> {
    let nk = sqlx::query(concat!(
        "SELECT coalesce(u.email, '') AS email, ",
        sql_gio!("n.luc"),
        " AS luc FROM nhat_ky n LEFT JOIN nguoi_dung u ON u.id = n.nguoi_dung_id
          WHERE n.doi_tuong = 'don_dkdd' AND n.doi_tuong_id = $1 AND n.hanh_dong NOT IN ('day_len', 'tai_ve', 'xem_giay_to')
          ORDER BY n.id DESC LIMIT 1"
    ))
    .bind(d.id.to_string())
    .fetch_optional(&mut *g.kn)
    .await?;
    Ok(match nk {
        Some(r) => (r.try_get("email")?, r.try_get("luc")?),
        None => (String::new(), d.sua_luc.clone()),
    })
}

pub async fn so_don(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let co = t.ds_con("don");
    let con = t.bat_buoc("don", co);
    t.kiem_dai("don", &con, 1, 200);
    let mut ds = Vec::with_capacity(con.len());
    for mut c in con {
        ds.push(doc_don(&mut c)?);
        t.nhan_con(c);
    }
    let co = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", co, false);
    t.xong()?;
    for d in &ds {
        jsonb(&d.form)?; // form có NUL: PostgreSQL từ chối giữa chừng — nhường trước lần ghi đầu
    }
    let goc = kho(g)?;
    dia_ban(g, db).await?;
    let gui: Vec<&str> = ds.iter().flat_map(|d| d.tep.iter().flatten().map(String::as_str)).collect();
    let thieu = thieu(g, &goc, &gui);
    if !thieu.is_empty() {
        let cau = format!("{} tệp của đơn chưa có trong kho tệp — tải tệp lên trước.", thieu.len());
        return Err(loi_thieu(&cau, thieu));
    }
    let thon_co: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?;
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
    let chu_thon = loi::thon::chu_thon(cap);
    sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
        .bind(KHOA_DON)
        .bind(i32::try_from(db % 2_000_000_000).map_err(|_| Loi::Nhuong("id địa bàn"))?)
        .execute(&mut *g.kn)
        .await?;
    let mut kq = Ra::default();
    let mut tep_da: Vec<(String, i64)> = Vec::new();
    ds.sort_by_key(|d| d.trang_thai != "huy"); // đơn đã xóa trước (sorted ổn định)
    for v in ds {
        let ma = ma_tu_thu_muc(&v.ma);
        let thon = noi_tu(&v.thon);
        if ma.is_empty() {
            kq.loi.push(LoiDon {
                ma: v.ma.clone(),
                cau: LOI_MA.to_string(),
            });
            continue;
        }
        if !thon_co.contains(&thon) {
            kq.loi.push(LoiDon {
                cau: format!(
                    "{} \"{thon}\" không có trong danh sách {} của địa bàn trên máy chủ",
                    chu_thon, chu_thon
                ),
                ma,
            });
            continue;
        }
        let ma_khach = format!("{MA_KHACH_MAY}{}", v.id);
        let d = doc_cu(g, db, &ma_khach).await?;
        let may = match &d {
            Some(d) => may_cua(&d.form)?,
            None => J::Tu(Vec::new()),
        };
        if d.is_none() && v.trang_thai == "huy" {
            kq.bo_qua += 1;
            continue;
        }
        if let Some(d) = &d
            && may.lay("rev").is_some_and(|r| bang(r, &J::So(v.rev)).unwrap_or(false))
        {
            kq.khong_doi += 1;
            let gio_cu = may.lay("gio_ro").cloned().unwrap_or(J::Dung(true));
            if !bang(&gio_cu, &J::Dung(v.gio_ro))? {
                sqlx::query("UPDATE don_dkdd SET form = jsonb_set(form, '{may_quan_tri,gio_ro}', to_jsonb($2::boolean)) WHERE id = $1")
                    .bind(d.id)
                    .bind(v.gio_ro)
                    .execute(&mut *g.kn)
                    .await?;
            }
            continue;
        }
        if let Some(d) = &d {
            let pb_may = may.lay("phien_ban").cloned().unwrap_or(J::Rong);
            if !bang(&J::So(i64::from(d.phien_ban)), &pb_may)? {
                let web_chuyen = d.trang_thai == "da_chuyen" && d.chuyen.lay("viec_id").is_some_and(dung);
                if !matches!(d.chuyen, J::Tu(_) | J::Rong) && d.trang_thai == "da_chuyen" {
                    return Err(Loi::Nhuong("chuyen của đơn không phải dict"));
                }
                if web_chuyen || !ghi_de {
                    let (nguoi, luc) = nguoi_sua_don(g, d).await?;
                    kq.giu_may_chu.push(Giu {
                        ma: d.ma.clone(),
                        nguoi,
                        luc,
                        ly_do: if web_chuyen { "da_chuyen_web" } else { "sua_tren_may_chu" },
                    });
                    continue;
                }
            }
        }
        let khoa = khoa_ma_ho_so(&ma);
        if v.trang_thai != "huy" {
            let trung = sqlx::query(
                "SELECT to_char(ngay_luu, 'YYYY-MM-DD') AS ngay, nguon, nguoi_dung_id IS NULL AND starts_with(ma_khach, $4) AS tu_may
                   FROM don_dkdd WHERE dia_ban_id = $1 AND khoa_ma = $2 AND trang_thai != 'huy' AND ma_khach != $3 LIMIT 1",
            )
            .bind(db)
            .bind(&khoa)
            .bind(&ma_khach)
            .bind(MA_KHACH_MAY)
            .fetch_optional(&mut *g.kn)
            .await?;
            if let Some(r) = trung {
                kq.trung_ma.push(Trung {
                    ma,
                    ngay: r.try_get("ngay")?,
                    nguon: r.try_get("nguon")?,
                    tu_may: r.try_get("tu_may")?,
                });
                continue;
            }
        }
        let mut tep: [Option<i64>; 5] = [None; 5];
        for (i, sha) in v.tep.iter().enumerate() {
            let Some(sha) = sha else { continue };
            let id = match tep_da.iter().find(|x| &x.0 == sha) {
                Some(x) => x.1,
                None => {
                    let co = kho_co_byte(&goc, sha)?;
                    let id = tep_cua(g, db, sha, co).await?;
                    tep_da.push((sha.clone(), id));
                    id
                }
            };
            tep[i] = Some(id);
        }
        let phien_ban = d.as_ref().map_or(1, |d| i64::from(d.phien_ban) + 1);
        let dau = tu(vec![
            ("id", chu_j(&v.id)),
            ("rev", J::So(v.rev)),
            ("phien_ban", J::So(phien_ban)),
            ("gio_ro", J::Dung(v.gio_ro)),
        ]);
        let ghi = if v.trang_thai == "huy" {
            let Some(d) = &d else { continue };
            let mut form = if dung(&d.form) { d.form.clone() } else { J::Tu(Vec::new()) };
            dat_khoa(&mut form, "may_quan_tri", dau);
            let r = sqlx::query(
                "UPDATE don_dkdd SET trang_thai = 'huy', form = $2::jsonb, phien_ban = $3, sua_luc = now() WHERE id = $1
                 RETURNING id, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_luu, trang_thai, phien_ban",
            )
            .bind(d.id)
            .bind(jsonb(&form)?)
            .bind(i32::try_from(phien_ban).map_err(|_| Loi::Nhuong("phien_ban"))?)
            .fetch_one(&mut *g.kn)
            .await?;
            if d.trang_thai == "huy" {
                kq.sua += 1;
            } else {
                kq.huy += 1;
            }
            ("sua", r)
        } else {
            let chuyen = if v.trang_thai == "da_chuyen" {
                let ds_tep: Vec<J> = [("don", "GCN", &v.tep[0]), ("cccd", "GT", &v.tep[1])]
                    .into_iter()
                    .filter_map(|(_, nhan, s)| {
                        s.as_ref()
                            .map(|s| tu(vec![("ten", chu_j(&format!("{ma} - {nhan}.pdf"))), ("sha256", chu_j(s))]))
                    })
                    .collect();
                tu(vec![
                    ("luc", chu_j(&format!("{}+07:00", v.tao_luc))),
                    ("nguon", chu_j(NGUON_MAY)),
                    ("phien", chu_j(&v.phien)),
                    ("tep", J::Ds(ds_tep)),
                ])
            } else {
                J::Rong
            };
            let mut form = v.form.clone();
            dat_khoa(&mut form, "may_quan_tri", dau);
            let ho_ten = noi_tu(&v.ho_ten);
            let ky_bu = v.ky_bu_luc.as_ref().map(|s| format!("{s}+07:00"));
            let r = match &d {
                None => {
                    kq.them += 1;
                    sqlx::query(
                        "INSERT INTO don_dkdd (dia_ban_id, ma_khach, nguon, nguoi_dung_id, thiet_bi_id, tao_luc, ma, khoa_ma, thon, ho_ten, mau,
                                               so_thua, ngay_luu, ky_bu_luc, trang_thai, chuyen, form, tep_don_id, tep_cccd_id, tep_chu_ky_id,
                                               tep_truoc_id, tep_sau_id)
                         VALUES ($1, $2, 'may_tinh', NULL, $3, ($4 || '+07:00')::timestamptz, $5, $6, $7, $8, $9, $10, $11::date,
                                 $12::timestamptz, $13, $14::jsonb, $15::jsonb, $16, $17, $18, $19, $20)
                         RETURNING id, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_luu, trang_thai, phien_ban",
                    )
                    .bind(db)
                    .bind(&ma_khach)
                    .bind(g.ai.thiet_bi_id)
                    .bind(&v.tao_luc)
                    .bind(&ma)
                    .bind(&khoa)
                    .bind(&thon)
                    .bind(&ho_ten)
                    .bind(&v.mau)
                    .bind(i32::try_from(v.so_thua).map_err(|_| Loi::Nhuong("so_thua"))?)
                    .bind(&v.ngay_luu)
                    .bind(&ky_bu)
                    .bind(&v.trang_thai)
                    .bind(jsonb(&chuyen)?)
                    .bind(jsonb(&form)?)
                    .bind(tep[0])
                    .bind(tep[1])
                    .bind(tep[2])
                    .bind(tep[3])
                    .bind(tep[4])
                    .fetch_one(&mut *g.kn)
                    .await?
                }
                Some(d) => {
                    kq.sua += 1;
                    // setattr(d, 'chuyen', None) khi ORM đã thấy None (cột NULL hay JSON null): không đổi → cột giữ nguyên

                    sqlx::query(
                        "UPDATE don_dkdd SET ma = $2, khoa_ma = $3, thon = $4, ho_ten = $5, mau = $6, so_thua = $7, ngay_luu = $8::date,
                                ky_bu_luc = $9::timestamptz, trang_thai = $10,
                                chuyen = CASE WHEN $11::jsonb = 'null'::jsonb AND (chuyen IS NULL OR chuyen = 'null'::jsonb) THEN chuyen
                                              ELSE $11::jsonb END,
                                form = $12::jsonb, tep_don_id = $13,
                                tep_cccd_id = $14, tep_chu_ky_id = $15, tep_truoc_id = $16, tep_sau_id = $17, phien_ban = $18, sua_luc = now()
                          WHERE id = $1 RETURNING id, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_luu, trang_thai, phien_ban",
                    )
                    .bind(d.id)
                    .bind(&ma)
                    .bind(&khoa)
                    .bind(&thon)
                    .bind(&ho_ten)
                    .bind(&v.mau)
                    .bind(i32::try_from(v.so_thua).map_err(|_| Loi::Nhuong("so_thua"))?)
                    .bind(&v.ngay_luu)
                    .bind(&ky_bu)
                    .bind(&v.trang_thai)
                    .bind(jsonb(&chuyen)?)
                    .bind(jsonb(&form)?)
                    .bind(tep[0])
                    .bind(tep[1])
                    .bind(tep[2])
                    .bind(tep[3])
                    .bind(tep[4])
                    .bind(i32::try_from(phien_ban).map_err(|_| Loi::Nhuong("phien_ban"))?)
                    .fetch_one(&mut *g.kn)
                    .await?
                }
            };
            (if d.is_none() { "them" } else { "sua" }, r)
        };
        let (loai, r) = ghi;
        let id: i64 = r.try_get("id")?;
        let sau = jsonb(&tu(vec![
            ("ma", chu_j(&ma)),
            ("thon", chu_j(&thon)),
            ("trang_thai", chu_j(&v.trang_thai)),
            ("may", chu_j(&v.id)),
        ]))?;
        g.nhat_ky_v("day_len", "don_dkdd", Some(id.to_string()), None, Some(sau), Some(db))
            .await?;
        let su_kien = jsonb(&tu(vec![
            ("ngay_luu", chu_j(&r.try_get::<String, _>("ngay_luu")?)),
            ("trang_thai", chu_j(&r.try_get::<String, _>("trang_thai")?)),
            ("phien_ban", J::So(i64::from(r.try_get::<i32, _>("phien_ban")?))),
        ]))?;
        g.phat_v(loai, "don_dkdd", &id.to_string(), db, su_kien).await?;
    }
    tra(StatusCode::OK, &kq)
}
