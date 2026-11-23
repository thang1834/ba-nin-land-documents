//! Phần chung của nhiều tuyến: tên người, ngày giờ Việt Nam, con trỏ sự kiện, bảng hằng của bản Python.

use loi::py::cat;
use serde::Serialize;
use serde::ser::SerializeMap;
use sqlx::{PgConnection, Row};

use crate::json_py::ngay_thuong;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio_vn;

/// Tên hiện của một người: họ tên, chưa khai thì phần trước @ của Gmail.
pub fn ten_nguoi(ho_ten: &str, email: &str) -> String {
    let ten = cat(ho_ten);
    if ten.is_empty() {
        email.split('@').next().unwrap_or_default()
    } else {
        ten
    }
    .to_string()
}

pub fn tra<'a>(bang: &[(&str, &'a str)], khoa: &str) -> Option<&'a str> {
    bang.iter().find(|x| x.0 == khoa).map(|x| x.1)
}

/// Danh sách cặp → dict JSON, giữ thứ tự.
pub struct Cap<'a, V>(pub &'a [(&'a str, V)]);

impl<V: Serialize> Serialize for Cap<'_, V> {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let mut m = s.serialize_map(Some(self.0.len()))?;
        for (k, v) in self.0 {
            m.serialize_entry(k, v)?;
        }
        m.end()
    }
}

/// (id sự kiện mới nhất, hôm nay theo giờ Việt Nam).
pub async fn su_kien_hom_nay(kn: &mut PgConnection) -> Kq<(i64, String)> {
    let r = sqlx::query(concat!(
        "SELECT (SELECT coalesce(max(id), 0) FROM su_kien) AS su_kien_id, ",
        sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD"),
        " AS hom_nay"
    ))
    .fetch_one(kn)
    .await?;
    Ok((r.try_get("su_kien_id")?, r.try_get("hom_nay")?))
}

/// Ngày trên truy vấn: chỉ nhận yyyy-mm-dd, dạng khác (date.fromisoformat còn nhận nhiều dạng) nhường Python.
pub fn ngay(s: &str) -> Kq<String> {
    ngay_thuong(s)
        .map(|_| s.to_string())
        .ok_or(Loi::Nhuong("ngày không viết yyyy-mm-dd"))
}

/// Thôn của địa bàn cho ô chọn (theo thứ tự rồi theo tên).
pub async fn ten_thon(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Vec<String>> {
    Ok(
        sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, ten")
            .bind(dia_ban_id)
            .fetch_all(kn)
            .await?,
    )
}

/// [(id người, tên hiện)] — quản trị viên xem danh sách.
pub async fn ten_cac_nguoi(kn: &mut PgConnection, ids: &[i64]) -> Kq<Vec<(i64, String)>> {
    if ids.is_empty() {
        return Ok(Vec::new());
    }
    sqlx::query("SELECT id, ho_ten, email FROM nguoi_dung WHERE id = ANY($1)")
        .bind(ids)
        .fetch_all(kn)
        .await?
        .iter()
        .map(|r| Ok((r.try_get("id")?, ten_nguoi(r.try_get("ho_ten")?, r.try_get("email")?))))
        .collect()
}

pub fn ten_cua(ten: &[(i64, String)], id: Option<i64>) -> String {
    ten.iter().find(|x| Some(x.0) == id).map_or_else(String::new, |x| x.1.clone())
}

/// Một người ở ô Người làm của quản trị viên.
#[derive(Serialize)]
pub struct NguoiLam {
    pub id: i64,
    pub ten: String,
    pub so: i64,
}

/// `sorted(…, key=(ten.lower(), id))`
pub fn xep_nguoi_lam(ds: &mut [NguoiLam]) {
    ds.sort_by_cached_key(|x| (x.ten.to_lowercase(), x.id));
}

/// Chữ trên truy vấn có độ dài (số ký tự) vừa; không thì nhường Python trả 422.
pub fn vua_dai(s: &str, it_nhat: usize, nhieu_nhat: usize) -> Kq<&str> {
    if (it_nhat..=nhieu_nhat).contains(&loi::py::dai(s)) {
        Ok(s)
    } else {
        Err(Loi::Nhuong("tham số chữ quá ngắn hay quá dài"))
    }
}
