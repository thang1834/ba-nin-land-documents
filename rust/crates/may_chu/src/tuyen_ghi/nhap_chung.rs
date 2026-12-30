//! Phần dùng chung của các tuyến máy quản trị đẩy sổ / bảng lên (routers/nhap.py — `ban-giao`, `so-theo-doi`, `phien-ocr/{id}/bang/{tên}`):
//! thân `DongVao`, câu dừng của hàm nhập (`_nhap`: SystemExit → 422 `khong_nhap_duoc`), dòng nhật ký không người làm (`nhat_ky.ghi(phien,
//! None, …)`), `x or ''` của Python với giá trị đọc từ JSON.

use hyper::StatusCode;
use serde::Serialize;

use super::Ghi;
use super::than::Than;
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::ban_do::json::{self as bj, J};

/// routers/nhap.IMPORT_FAILED_CODE
const KHONG_NHAP_DUOC: &str = "khong_nhap_duoc";

/// `_nhap`: câu dừng (SystemExit) của hàm nhập → 422 `khong_nhap_duoc`.
pub(super) fn khong_nhap_duoc(cau: &str) -> Loi {
    api(StatusCode::UNPROCESSABLE_ENTITY, KHONG_NHAP_DUOC, cau, None)
}

/// Trường `list[dict]` bắt buộc: mảng toàn đối tượng → các phần tử; không gửi / null / kiểu khác → lỗi của trường (list_type); phần tử
/// không phải dict → lỗi lồng `ten.<i>` của pydantic, báo cùng các lỗi khác của thân → nhường.
pub(super) fn ds_dict(t: &mut Than, ten: &'static str) -> Kq<Vec<J>> {
    let v = t.tho_gt(ten).map(|v| v.get().trim_start().to_string());
    match v {
        Some(s) if s.starts_with('[') => match bj::doc(s.as_bytes())? {
            J::Ds(ds) if ds.iter().all(|x| matches!(x, J::Tu(_))) => Ok(ds),
            J::Ds(_) => Err(Loi::Nhuong("phần tử không phải dict (lỗi lồng của pydantic)")),
            _ => Err(Loi::Nhuong("danh sách đọc không được")),
        },
        _ => {
            t.sai(ten);
            Ok(Vec::new())
        }
    }
}

/// Giá trị "sai" của Python (`not x`): None, False, 0, 0.0, '', [], {}.
pub(super) fn la_rong(v: Option<&J>) -> bool {
    match v {
        None | Some(J::Rong | J::Dung(false) | J::So(0)) => true,
        Some(J::Thuc(x)) => *x == 0.0,
        Some(J::Chu(s)) => s.is_empty(),
        Some(J::Ds(d)) => d.is_empty(),
        Some(J::Tu(d)) => d.is_empty(),
        Some(_) => false,
    }
}

/// `d.get(k) or ''` rồi dùng như chữ: rỗng → ''; chữ → chữ; giá trị "đúng" kiểu khác (Python ghi số / danh sách vào cột chữ, so chữ với
/// số…) → nhường.
pub(super) fn chu_hoac_rong(v: Option<&J>) -> Kq<String> {
    if la_rong(v) {
        return Ok(String::new());
    }
    match v {
        Some(J::Chu(s)) => Ok(s.to_string()),
        _ => Err(Loi::Nhuong("ô không phải chữ (Python dùng giá trị khác kiểu)")),
    }
}

/// Chữ ghi vào cột varchar(n): dài hơn cột hay có NUL → bản Python lỗi CSDL (500) → nhường.
pub(super) fn vua_cot(s: &str, dai: usize) -> Kq<()> {
    if s.contains('\0') || s.chars().count() > dai {
        return Err(Loi::Nhuong("chữ dài hơn cột / có NUL (Python lỗi CSDL)"));
    }
    Ok(())
}

/// Chữ JSON của giá trị (nhật ký, sự kiện).
pub(super) fn json<T: Serialize>(v: &T) -> Kq<String> {
    serde_json::to_string(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// `nhat_ky.ghi(phien, None, …)`: dòng nhật ký không người làm, không thiết bị (hàm nhập dùng chung với lệnh chạy trên máy chủ).
pub(super) async fn nhat_ky_khong_nguoi(
    g: &mut Ghi<'_>,
    hanh_dong: &str,
    doi_tuong: &str,
    doi_tuong_id: Option<String>,
    truoc: Option<String>,
    sau: Option<String>,
    dia_ban_id: i64,
) -> Kq<()> {
    let j = |v: Option<String>| v.unwrap_or_else(|| "null".to_string());
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, $2, $3, $4, $5::jsonb, $6::jsonb)",
    )
    .bind(dia_ban_id)
    .bind(hanh_dong)
    .bind(doi_tuong)
    .bind(doi_tuong_id)
    .bind(j(truoc))
    .bind(j(sau))
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

/// `dong_bo.phat(…, None, …)`: sự kiện không id đối tượng.
pub(super) async fn phat_khong_id(g: &mut Ghi<'_>, loai: &str, doi_tuong: &str, dia_ban_id: i64, du_lieu: String) -> Kq<()> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(super::KHOA_SU_KIEN)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, $2, $3, NULL, $4::jsonb)")
        .bind(dia_ban_id)
        .bind(loai)
        .bind(doi_tuong)
        .bind(du_lieu)
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// `datetime.fromisoformat(s)` chỉ ở dạng sổ / máy quản trị ghi (`YYYY-MM-DDTHH:MM:SS`, không múi giờ) → Some(chữ đó); '' → None
/// (ValueError); dạng khác (Python 3.11 còn nhận nhiều cách viết) → nhường.
pub(super) fn gio_thuong(s: &str) -> Kq<Option<String>> {
    if s.is_empty() {
        return Ok(None);
    }
    let b = s.as_bytes();
    let so = |a: usize, z: usize| -> Option<u32> {
        let t = s.get(a..z)?;
        t.bytes().all(|c| c.is_ascii_digit()).then(|| t.parse().ok()).flatten()
    };
    let dung = b.len() == 19
        && s.is_ascii()
        && b[10] == b'T'
        && b[13] == b':'
        && b[16] == b':'
        && s.get(..10).and_then(crate::json_py::ngay_thuong).is_some()
        && so(11, 13).is_some_and(|h| h < 24)
        && so(14, 16).is_some_and(|m| m < 60)
        && so(17, 19).is_some_and(|x| x < 60);
    if !dung {
        return Err(Loi::Nhuong("giờ viết khác YYYY-MM-DDTHH:MM:SS"));
    }
    Ok(Some(s.to_string()))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn rong_nhu_python() {
        for v in [
            J::Rong,
            J::Dung(false),
            J::So(0),
            J::Thuc(-0.0),
            J::Chu("".into()),
            J::Ds(vec![]),
            J::Tu(vec![]),
        ] {
            assert!(la_rong(Some(&v)), "{v:?}");
        }
        assert!(la_rong(None));
        for v in [J::Dung(true), J::So(-1), J::Thuc(0.5), J::Chu(" ".into()), J::Ds(vec![J::Rong])] {
            assert!(!la_rong(Some(&v)), "{v:?}");
        }
        assert_eq!(chu_hoac_rong(Some(&J::So(0))).ok(), Some(String::new()));
        assert!(chu_hoac_rong(Some(&J::So(5))).is_err());
    }

    #[test]
    fn gio_cua_so() {
        assert_eq!(gio_thuong("").ok(), Some(None));
        assert_eq!(gio_thuong("2026-11-05T07:08:09").ok(), Some(Some("2026-11-05T07:08:09".into())));
        for s in [
            "2026-11-05 07:08:09",
            "2026-11-05T24:00:00",
            "2026-02-30T00:00:00",
            "2026-11-05",
            "2026-11-05T07:08:09+07:00",
            "x",
        ] {
            assert!(gio_thuong(s).is_err(), "{s}");
        }
    }
}
