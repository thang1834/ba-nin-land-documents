//! Hai tuyến đọc của trung_tam/routers/nhap.py (máy quản trị kéo về — `day_len --keo-khai-bao`, kéo quy chủ): chỉ quản trị viên. Thân trùng
//! từng byte với `JSONResponse` của bản Python: JSONB đọc như `json.loads` (giữ thứ tự khóa của chữ JSONB, số thực theo repr) rồi in gọn.
//! `GET /nhap/phien-ocr/{id}/bang/{tên}` (ghi nhật ký `tai_ve`, dựng dòng như file Bước 5 — bo_chay.dong_de_keo) ở lại Python.

use loi::gia::{Tu, V};
use serde_json::value::RawValue;
use sqlx::Row;

use super::YeuCau;
use super::ban_do::json::{self as bj, J};
use crate::loi_api::{Kq, Loi, khong_co};

fn cot(r: &sqlx::postgres::PgRow, ten: &str) -> Kq<J> {
    Ok(match r.try_get::<Option<String>, _>(ten)? {
        Some(s) => bj::doc(s.as_bytes())?,
        None => J::Rong,
    })
}

/// `bool(v)` của Python với giá trị JSON.
fn co(v: &J) -> bool {
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

/// Thân đã dựng → chữ JSON (jsonable_encoder bỏ khóa `_sa…` ở mọi tầng: có chữ đó thì nhường).
fn in_than(v: &V) -> Kq<Box<RawValue>> {
    let s = String::from_utf8(bj::in_ra(v)?).map_err(|_| Loi::Nhuong("JSON không phải UTF-8"))?;
    if crate::csdl::co_chu_sa(&s) {
        return Err(Loi::Nhuong("có khóa _sa… FastAPI bỏ"));
    }
    RawValue::from_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// GET /api/v1/nhap/dia-ban?ma=<tỉnh/xã> → khai báo đang có (cùng dạng thân PUT /nhap/dia-ban nhận).
pub async fn khai_bao(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let ma = loi::py::cat(yc.truy_van().chu("ma")?.unwrap_or_default()).to_string();
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let db = sqlx::query("SELECT id, ma, ten_tinh, ten_xa, ma_xa, cau_hinh::text AS cau_hinh FROM dia_ban WHERE ma = $1")
        .bind(&ma)
        .fetch_optional(&mut *kn)
        .await?
        .ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let id: i64 = db.try_get("id")?;
    let thon = sqlx::query(
        "SELECT ten, thu_tu, to_ban_do::text AS to_ban_do, thon_cu::text AS thon_cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id",
    )
    .bind(id)
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::with_capacity(thon.len());
    for r in &thon {
        ds.push((
            r.try_get::<String, _>("ten")?,
            r.try_get::<i32, _>("thu_tu")?,
            cot(r, "to_ban_do")?,
            cot(r, "thon_cu")?,
        ));
    }
    let (ma_db, ten_tinh, ten_xa, ma_xa): (String, String, String, Option<String>) = (
        db.try_get("ma")?,
        db.try_get("ten_tinh")?,
        db.try_get("ten_xa")?,
        db.try_get("ma_xa")?,
    );
    let cau_hinh = cot(&db, "cau_hinh")?;
    let than = dung_khai_bao(id, ma_db, ten_tinh, ten_xa, ma_xa, &cau_hinh, &ds)?;
    kn.tra(&than).await
}

type DongThon = (String, i32, J, J);

fn dung_khai_bao(
    id: i64,
    ma: String,
    ten_tinh: String,
    ten_xa: String,
    ma_xa: Option<String>,
    cau_hinh: &J,
    thon: &[DongThon],
) -> Kq<Box<RawValue>> {
    let mut ra = Tu::default();
    ra.dat("id", id);
    ra.dat("ma", ma);
    ra.dat("ten_tinh", ten_tinh);
    ra.dat("ten_xa", ten_xa);
    ra.dat("ma_xa", ma_xa.map_or(V::Rong, V::Chu));
    ra.dat("cau_hinh", if co(cau_hinh) { cau_hinh.v() } else { V::Tu(Tu::default()) });
    let mut ds = Vec::with_capacity(thon.len());
    for (ten, thu_tu, to, thon_cu) in thon {
        let mut t = Tu::default();
        t.dat("ten", ten.as_str());
        t.dat("thu_tu", i64::from(*thu_tu));
        t.dat(
            "to_ban_do",
            match to {
                J::Ds(_) => to.v(),
                x if !co(x) => V::Ds(Vec::new()),
                _ => return Err(Loi::Nhuong("to_ban_do không phải danh sách")),
            },
        );
        t.dat("thon_cu", thon_cu_dict(thon_cu)?);
        ds.push(V::Tu(t));
    }
    ra.dat("thon", V::Ds(ds));
    in_than(&V::Tu(ra))
}

/// mo_hinh.ThonCuGiuThuTu → `dict(t.thon_cu or {})`: danh sách [{"ten", "to"}] thành {thôn cũ: [tờ]} theo thứ tự (tên lặp: giá trị sau,
/// chỗ cũ); dạng object cũ (chưa migration) giữ nguyên.
fn thon_cu_dict(v: &J) -> Kq<V> {
    match v {
        J::Tu(_) => Ok(v.v()),
        J::Rong => Ok(V::Tu(Tu::default())),
        J::Ds(ds) => {
            let mut t = Tu::default();
            for x in ds {
                let ten = x.lay("ten").and_then(J::chu).ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?;
                let to = x.lay("to").ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?;
                match t.0.iter_mut().find(|(k, _)| k == ten) {
                    Some(c) => c.1 = to.v(),
                    None => t.0.push((std::borrow::Cow::Owned(ten.to_string()), to.v())),
                }
            }
            Ok(V::Tu(t))
        }
        _ => Err(Loi::Nhuong("thôn cũ dạng lạ")),
    }
}

/// GET /api/v1/nhap/dia-ban/{id}/ban-do/quy-chu-sua → [{ma, gia_tri, nguoi}] (ban_do.ds_quy_chu_sua).
pub async fn quy_chu_sua(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let co_db: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?;
    co_db.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let dong = sqlx::query(
        "SELECT q.ma_to_thua, q.gia_tri::text AS gia_tri, n.ho_ten, n.email FROM quy_chu_sua q
           LEFT OUTER JOIN nguoi_dung n ON n.id = q.nguoi_dung_id WHERE q.dia_ban_id = $1 ORDER BY q.ma_to_thua",
    )
    .bind(id)
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::with_capacity(dong.len());
    for r in &dong {
        let ho_ten: Option<String> = r.try_get("ho_ten")?;
        let email: Option<String> = r.try_get("email")?;
        let nguoi = match ho_ten.filter(|h| !h.is_empty()) {
            Some(h) => h,
            None => email.unwrap_or_default().split('@').next().unwrap_or_default().to_string(),
        };
        ds.push((r.try_get::<String, _>("ma_to_thua")?, cot(r, "gia_tri")?, nguoi));
    }
    let than = dung_quy_chu(&ds)?;
    kn.tra(&than).await
}

fn dung_quy_chu(ds: &[(String, J, String)]) -> Kq<Box<RawValue>> {
    let ra = ds
        .iter()
        .map(|(ma, gia_tri, nguoi)| {
            let mut t = Tu::default();
            t.dat("ma", ma.as_str());
            t.dat("gia_tri", gia_tri.v());
            t.dat("nguoi", nguoi.as_str());
            V::Tu(t)
        })
        .collect();
    in_than(&V::Ds(ra))
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        bj::doc(s.as_bytes()).unwrap()
    }

    #[test]
    fn khai_bao_nhu_python() {
        let thon = vec![
            (
                "Thôn A".to_string(),
                0,
                j(r#"["5", "6"]"#),
                j(r#"[{"ten": "Cũ", "to": ["1"]}, {"ten": "Ba", "to": []}, {"ten": "Cũ", "to": ["2"]}]"#),
            ),
            ("Thôn B".to_string(), 1, J::Rong, J::Rong),
        ];
        let than = dung_khai_bao(
            3,
            "t/x".into(),
            "Tỉnh".into(),
            "Xã".into(),
            None,
            &j(r#"{"b": 1.10, "a": [1e2]}"#),
            &thon,
        )
        .unwrap();
        assert_eq!(
            than.get(),
            r#"{"id":3,"ma":"t/x","ten_tinh":"Tỉnh","ten_xa":"Xã","ma_xa":null,"cau_hinh":{"b":1.1,"a":[100.0]},"thon":[{"ten":"Thôn A","thu_tu":0,"to_ban_do":["5","6"],"thon_cu":{"Cũ":["2"],"Ba":[]}},{"ten":"Thôn B","thu_tu":1,"to_ban_do":[],"thon_cu":{}}]}"#
        );
        assert!(dung_khai_bao(3, String::new(), String::new(), String::new(), None, &j(r#"{"_sa": 1}"#), &[]).is_err());
        assert!(
            dung_khai_bao(3, String::new(), String::new(), String::new(), None, &J::Rong, &[])
                .unwrap()
                .get()
                .contains(r#""cau_hinh":{}"#)
        );
    }

    #[test]
    fn quy_chu_nhu_python() {
        let ds = vec![(
            "1_2".to_string(),
            j(r#"{"Tên chủ": "A", "luc": {"Tên chủ": "x"}}"#),
            "nv".to_string(),
        )];
        assert_eq!(
            dung_quy_chu(&ds).unwrap().get(),
            r#"[{"ma":"1_2","gia_tri":{"Tên chủ":"A","luc":{"Tên chủ":"x"}},"nguoi":"nv"}]"#
        );
    }
}
