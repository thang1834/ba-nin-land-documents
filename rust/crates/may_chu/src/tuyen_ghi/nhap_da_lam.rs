//! PUT /api/v1/nhap/dia-ban/{id}/da-lam (routers/nhap.da_lam): danh sách đã làm của máy quản trị (`day_len`) — như
//! `so_sach.da_lam_tu_json` + `nguoi_luu_da_lam` / `da_lam_giong` + `nhap_da_lam` (không kho tệp, không người làm) rồi dòng nhật ký
//! `day_len`. Danh sách đang có là bản một người vừa lưu trên máy chủ mà bản gửi lên khác (và không `ghi_de`) → không ghi, trả `giu_may_chu`.
//!
//! Nhường Python: số dòng không phải số nguyên JSON (pydantic / int() hiểu chữ, số thực, đúng / sai theo cách riêng), mã / tờ_thửa / chủ /
//! địa chỉ kiểu khác chữ, mã có chữ số Unicode hay khoảng trắng \x1c–\x1f (str.isdigit / str.split của Python), phần tử không phải dict
//! (lỗi lồng của pydantic, báo cùng các lỗi khác của thân), tên file có `/`, `\`, `:` hay là `.` (`DaLam.ten` = `Path(ten).name`) — cả
//! tên nguồn đang có trong CSDL.

use std::collections::BTreeMap;

use hyper::StatusCode;
use loi::chu::nfc;
use loi::ma::khoa_ma_ho_so;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{chu, day_len, dia_ban, ghi_day_len, phat, sai};
use super::{Ghi, TraLoi, tra};
use crate::csdl::gio;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;
use crate::tuyen::ban_do::json::{self as bj, J};

/// Một dòng của danh sách (so_sach: {'dong', 'ma', 'to_thua', 'chu', 'dia_chi'}).
#[derive(Clone)]
struct Dong {
    dong: i64,
    ma: String,
    to_thua: String,
    chu: Option<String>,
    dia_chi: Option<String>,
}

/// da_lam.DaLam: các dòng + nhóm theo khóa mã / tờ_thửa (thứ tự chèn của dict), chỉ số trỏ vào `dong`.
#[derive(Default)]
struct DaLam {
    dong: Vec<Dong>,
    ma: Vec<(String, Vec<usize>)>,
    to_thua: Vec<(String, Vec<usize>)>,
}

impl DaLam {
    fn them(&mut self, d: Dong, khoa: &str) {
        let i = self.dong.len();
        let to_thua = d.to_thua.clone();
        self.dong.push(d);
        let dat = |nhom: &mut Vec<(String, Vec<usize>)>, k: &str| match nhom.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1.push(i),
            None => nhom.push((k.to_string(), vec![i])),
        };
        if !khoa.is_empty() {
            dat(&mut self.ma, khoa);
        }
        if !to_thua.is_empty() {
            dat(&mut self.to_thua, &to_thua);
        }
    }

    /// `theo_dong` của da_lam_ra_json / nhap_da_lam: số dòng → dòng (nhóm mã rồi nhóm tờ_thửa, gặp sau thắng), theo số dòng.
    fn theo_dong(&self) -> BTreeMap<i64, &Dong> {
        let mut ra = BTreeMap::new();
        for (_, ds) in self.ma.iter().chain(self.to_thua.iter()) {
            for &i in ds {
                if let Some(d) = self.dong.get(i) {
                    ra.insert(d.dong, d);
                }
            }
        }
        ra
    }

    /// Dạng so sánh của da_lam_giong.
    fn dang(&self) -> Vec<(i64, String, String, String, String)> {
        self.theo_dong()
            .values()
            .map(|d| {
                let x = |v: &Option<String>| v.clone().unwrap_or_default();
                (d.dong, d.ma.clone(), d.to_thua.clone(), x(&d.chu), x(&d.dia_chi))
            })
            .collect()
    }
}

/// da_lam.khoa_ma: NFC, gộp khoảng trắng; không có chữ số → ''.
fn khoa_ma(ma: &str) -> Kq<String> {
    if ma
        .chars()
        .any(|c| ('\u{1c}'..='\u{1f}').contains(&c) || (!c.is_ascii() && c.is_numeric()))
    {
        return Err(Loi::Nhuong("mã có khoảng trắng / chữ số Unicode"));
    }
    let s = nfc(ma).split_whitespace().collect::<Vec<_>>().join(" ");
    Ok(if s.bytes().any(|b| b.is_ascii_digit()) {
        khoa_ma_ho_so(&s)
    } else {
        String::new()
    })
}

/// `d.get(k) or ''`: rỗng / sai / 0 → ''; chữ → chữ; kiểu khác → nhường.
fn chu_hoac_rong(v: Option<&J>) -> Kq<String> {
    match v {
        None | Some(J::Rong | J::Dung(false) | J::So(0)) => Ok(String::new()),
        Some(J::Thuc(x)) if *x == 0.0 => Ok(String::new()),
        Some(J::Ds(d)) if d.is_empty() => Ok(String::new()),
        Some(J::Tu(d)) if d.is_empty() => Ok(String::new()),
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(_) => Err(Loi::Nhuong("ô không phải chữ (Python ghi giá trị khác kiểu)")),
    }
}

/// `d.get(k)`: None / chữ; kiểu khác → nhường.
fn chu_tuy(v: Option<&J>) -> Kq<Option<String>> {
    match v {
        None | Some(J::Rong) => Ok(None),
        Some(J::Chu(s)) => Ok(Some(s.to_string())),
        Some(_) => Err(Loi::Nhuong("ô không phải chữ")),
    }
}

/// so_sach.da_lam_tu_json → Ok(DaLam), hay Err(()) = KeyError / TypeError / ValueError của bản Python (422).
fn tu_json(dong: &[J]) -> Kq<Result<DaLam, ()>> {
    let mut dl = DaLam::default();
    for d in dong {
        let J::Tu(_) = d else {
            return Err(Loi::Nhuong("phần tử không phải dict (lỗi lồng của pydantic)"));
        };
        let so = match d.lay("dong") {
            None | Some(J::Rong | J::Ds(_) | J::Tu(_)) => return Ok(Err(())),
            Some(J::So(n)) => *n,
            Some(_) => return Err(Loi::Nhuong("số dòng không phải số nguyên JSON (int() của Python)")),
        };
        let ma = chu_hoac_rong(d.lay("ma"))?;
        let to_thua = chu_hoac_rong(d.lay("to_thua"))?;
        let x = Dong {
            dong: so,
            ma,
            to_thua,
            chu: chu_tuy(d.lay("chu"))?,
            dia_chi: chu_tuy(d.lay("dia_chi"))?,
        };
        let khoa = khoa_ma(&x.ma)?;
        if khoa.is_empty() && x.to_thua.is_empty() {
            continue;
        }
        dl.them(x, &khoa);
    }
    Ok(Ok(dl))
}

/// `da_lam.DaLam(ten, sheet).ten` là `Path(ten).name`: tên có dấu phân cách / ổ đĩa (`/`, `\`, `:`) hay là `.` thì Python cắt lấy phần cuối
/// (Linux và Windows cắt khác nhau) — nhường. Tên thường (máy quản trị gửi `path.name`) thì `Path(ten).name == ten`.
fn ten_nhu_path(ten: &str) -> Kq<()> {
    if ten == "." || ten.contains(['/', '\\', ':']) {
        return Err(Loi::Nhuong("tên file có dấu phân cách đường dẫn (Path(ten).name của Python)"));
    }
    Ok(())
}

/// so_sach.doc_da_lam: danh sách đang có trong CSDL (None khi chưa nhập) + (tên, sheet, số dòng) của nguồn.
async fn doc_cu(g: &mut Ghi<'_>, db: i64) -> Kq<Option<(DaLam, String, String, i64)>> {
    let Some(ng) = sqlx::query("SELECT ten, sheet, so_dong FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?
    else {
        return Ok(None);
    };
    let mut dl = DaLam::default();
    for r in sqlx::query("SELECT dong, ma, khoa_ma, to_thua, chu, dia_chi FROM da_lam_dong WHERE dia_ban_id = $1 ORDER BY dong")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?
    {
        let d = Dong {
            dong: i64::from(r.try_get::<i32, _>("dong")?),
            ma: r.try_get("ma")?,
            to_thua: r.try_get::<Option<String>, _>("to_thua")?.unwrap_or_default(),
            chu: r.try_get("chu")?,
            dia_chi: r.try_get("dia_chi")?,
        };
        let khoa: Option<String> = r.try_get("khoa_ma")?;
        dl.them(d, khoa.as_deref().unwrap_or_default());
    }
    let ten: String = ng.try_get("ten")?;
    ten_nhu_path(&ten)?;
    Ok(Some((
        dl,
        ten,
        ng.try_get("sheet")?,
        i64::from(ng.try_get::<i32, _>("so_dong")?),
    )))
}

pub async fn da_lam(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Giu {
        ten: String,
        nguoi: String,
        luc: String,
    }
    #[derive(Serialize)]
    struct RaGiu {
        so_dong: i64,
        giu_may_chu: Giu,
    }
    #[derive(Serialize)]
    struct Ra {
        so_dong: usize,
    }
    #[derive(Serialize)]
    struct TomTat<'a> {
        ten: &'a str,
        sheet: &'a str,
        so_dong: usize,
        so_ma: usize,
        so_thua: usize,
    }
    #[derive(Serialize)]
    struct Truoc {
        ten: String,
        sheet: String,
        so_dong: i64,
    }
    #[derive(Serialize)]
    struct DayLen<'a> {
        ten: &'a str,
        so_dong: usize,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let co = t.chu("ten", &chu(1, 300));
    let ten = t.bat_buoc("ten", co);
    let co = t.chu("sheet", &chu(1, 100));
    let sheet = t.bat_buoc("sheet", co);
    let dong = match t
        .tho_gt("dong")
        .map(|v| (v.get().trim_start().as_bytes().first().copied(), v.get().to_string()))
    {
        Some((Some(b'['), s)) => match bj::doc(s.as_bytes())? {
            // phần tử không phải dict: lỗi lồng `dong.<i>` của pydantic, báo CÙNG các lỗi khác của thân → nhường trước `xong`
            J::Ds(ds) if ds.iter().all(|x| matches!(x, J::Tu(_))) => ds,
            J::Ds(_) => return Err(Loi::Nhuong("phần tử của dong không phải dict (lỗi lồng của pydantic)")),
            _ => return Err(Loi::Nhuong("danh sách đọc không được")),
        },
        _ => {
            t.sai("dong");
            Vec::new()
        }
    };
    let co = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", co, false);
    t.xong()?;
    ten_nhu_path(&ten)?;
    dia_ban(g, db).await?;
    let Ok(dl) = tu_json(&dong)? else {
        return Err(sai(
            "Danh sách đã làm gửi lên sai dạng (mỗi dòng cần số dòng, mã hoặc tờ_thửa).",
            "dong",
        ));
    };
    if !ghi_de {
        // nguoi_luu_da_lam: lần thay gần nhất do một người lưu trên máy chủ (dòng nhật ký 'nhap' có người)
        let nk = sqlx::query(concat!(
            "SELECT n.nguoi_dung_id, coalesce(u.email, '') AS email, ",
            sql_gio!("n.luc"),
            " AS luc FROM nhat_ky n LEFT JOIN nguoi_dung u ON u.id = n.nguoi_dung_id
              WHERE n.dia_ban_id = $1 AND n.doi_tuong = 'da_lam' AND n.hanh_dong = 'nhap' ORDER BY n.id DESC LIMIT 1"
        ))
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
        if let Some(nk) = nk.filter(|r| r.try_get::<Option<i64>, _>("nguoi_dung_id").ok().flatten().is_some()) {
            let cu = doc_cu(g, db).await?;
            let giong = cu
                .as_ref()
                .is_some_and(|(h, t_, s_, _)| *t_ == ten && *s_ == sheet && h.dang() == dl.dang());
            if !giong {
                // không còn nguồn mà có dòng nhật ký người lưu: bản Python lỗi (ng.so_dong của None)
                let (_, ten_cu, _, so) = cu.ok_or(Loi::Nhuong("có người lưu mà không còn nguồn (Python lỗi)"))?;
                return tra(
                    StatusCode::OK,
                    &RaGiu {
                        so_dong: so,
                        giu_may_chu: Giu {
                            ten: ten_cu,
                            nguoi: nk.try_get("email")?,
                            luc: gio(&nk, "luc")?,
                        },
                    },
                );
            }
        }
    }
    // nhap_da_lam(phien, db, dl): thay cả danh sách; nhật ký 'nhap' không người làm + sự kiện
    let truoc = sqlx::query("SELECT ten, sheet, so_dong FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?
        .map(|r| -> Kq<Truoc> {
            Ok(Truoc {
                ten: r.try_get("ten")?,
                sheet: r.try_get("sheet")?,
                so_dong: i64::from(r.try_get::<i32, _>("so_dong")?),
            })
        })
        .transpose()?;
    sqlx::query("DELETE FROM da_lam_dong WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("DELETE FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    let theo = dl.theo_dong();
    for d in theo.values() {
        let k = khoa_ma(&d.ma)?;
        sqlx::query(
            "INSERT INTO da_lam_dong (dia_ban_id, dong, ma, khoa_ma, to_thua, chu, dia_chi) VALUES ($1, $2::integer, $3, $4, $5, $6, $7)",
        )
        .bind(db)
        .bind(d.dong)
        .bind(&d.ma)
        .bind((!k.is_empty()).then_some(k))
        .bind((!d.to_thua.is_empty()).then_some(&d.to_thua))
        .bind(&d.chu)
        .bind(&d.dia_chi)
        .execute(&mut *g.kn)
        .await?;
    }
    let n = theo.len();
    sqlx::query("INSERT INTO da_lam_nguon (dia_ban_id, ten, sheet, tep_id, so_dong) VALUES ($1, $2, $3, NULL, $4::integer)")
        .bind(db)
        .bind(&ten)
        .bind(&sheet)
        .bind(i64::try_from(n).unwrap_or(i64::MAX))
        .execute(&mut *g.kn)
        .await?;
    let sau = TomTat {
        ten: &ten,
        sheet: &sheet,
        so_dong: n,
        so_ma: dl.ma.len(),
        so_thua: dl.to_thua.len(),
    };
    let j = |r: serde_json::Result<String>| r.map_err(|_| Loi::Nhuong("không viết được JSON"));
    let truoc_s = truoc.as_ref().map(|x| j(serde_json::to_string(x))).transpose()?;
    let sau_s = j(serde_json::to_string(&sau))?;
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, 'nhap', 'da_lam', $2, $3::jsonb, $4::jsonb)",
    )
    .bind(db)
    .bind(db.to_string())
    .bind(truoc_s.unwrap_or_else(|| "null".to_string()))
    .bind(sau_s)
    .execute(&mut *g.kn)
    .await?;
    phat(g, "nhap", "da_lam", db, db, &sau).await?;
    ghi_day_len(g, "da_lam", db, &DayLen { ten: &ten, so_dong: n }).await?;
    tra(StatusCode::OK, &Ra { so_dong: n })
}
