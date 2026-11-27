//! routers/nhat_ky.py: danh sách, ô lọc, chi tiết một dòng (trung_tam/nhat_ky_xem.py).

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::postgres::PgRow;
use sqlx::{Postgres, QueryBuilder, Row};

use super::chung::{Cap, tra};
use super::{TruyVan, YeuCau};
use crate::bang_py::{COT_RA_SOAT, NHAT_KY_BANG_CUA, TEN_DOI_TUONG, TEN_HANH_DONG, TEN_NGUON, TEN_O};
use crate::csdl::{gio, json};
use crate::json_py::{J, chu_so, ngay_thuong};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio;

#[derive(Serialize)]
struct Dong {
    id: i64,
    luc: String,
    nguoi_dung_id: Option<i64>,
    thiet_bi_id: Option<i64>,
    dia_ban_id: Option<i64>,
    hanh_dong: String,
    doi_tuong: String,
    doi_tuong_id: Option<String>,
    truoc: Option<Box<RawValue>>,
    sau: Option<Box<RawValue>>,
    email: Option<String>,
    nguon: Option<String>,
    luot: Option<String>,
    ma: Option<String>,
}

macro_rules! chon {
    () => {
        concat!(
            "SELECT id, ",
            sql_gio!("luc"),
            " AS luc, nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau, email, nguon, luot, ma FROM nhat_ky"
        )
    };
}

fn ra_dong(r: &PgRow) -> Kq<Dong> {
    Ok(Dong {
        id: r.try_get("id")?,
        luc: gio(r, "luc")?,
        nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        thiet_bi_id: r.try_get("thiet_bi_id")?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        hanh_dong: r.try_get("hanh_dong")?,
        doi_tuong: r.try_get("doi_tuong")?,
        doi_tuong_id: r.try_get("doi_tuong_id")?,
        truoc: json(r, "truoc")?,
        sau: json(r, "sau")?,
        email: r.try_get("email")?,
        nguon: r.try_get("nguon")?,
        luot: r.try_get("luot")?,
        ma: r.try_get("ma")?,
    })
}

/// nhat_ky_xem.TRANG_TOI_DA
const TRANG_TOI_DA: i64 = 1_000_000;

pub async fn nhat_ky(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Trang {
        dong: Vec<Dong>,
        tong: i64,
    }
    let tv = yc.truy_van();
    let gioi_han = tv.so("gioi_han")?.unwrap_or(100);
    if !(1..=500).contains(&gioi_han) {
        return Err(Loi::Nhuong("gioi_han ngoài 1–500"));
    }
    let trang = tv.so("trang")?;
    if trang.is_some_and(|t| !(1..=TRANG_TOI_DA).contains(&t)) {
        return Err(Loi::Nhuong("trang ngoài 1–1.000.000"));
    }
    let truoc_id = tv.so("truoc_id")?;
    let loc = |dau: &'static str| -> Kq<QueryBuilder<Postgres>> {
        let mut cau = QueryBuilder::new(dau);
        dieu_kien(&tv, &mut cau)?;
        if let Some(v) = truoc_id {
            cau.push(" AND id < ").push_bind(v);
        }
        Ok(cau)
    };
    let mut cau = loc(concat!(chon!(), " WHERE true"))?;
    cau.push(" ORDER BY nhat_ky.id DESC LIMIT ").push_bind(gioi_han);
    if let Some(t) = trang {
        cau.push(" OFFSET ").push_bind((t - 1) * gioi_han);
    }

    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let tong = match trang {
        Some(_) => Some(
            loc("SELECT count(*) FROM nhat_ky WHERE true")?
                .build_query_scalar::<i64>()
                .fetch_one(&mut *kn)
                .await?,
        ),
        None => None,
    };
    let dong = cau.build().fetch_all(&mut *kn).await?.iter().map(ra_dong).collect::<Kq<Vec<_>>>()?;
    match tong {
        Some(tong) => kn.tra(&Trang { dong, tong }).await,
        None => kn.tra(&dong).await,
    }
}

/// nhat_ky_xem.ma_co_ten: mã của bảng tên mà tên có chứa `tim` (không phân biệt hoa thường).
fn ma_co_ten(bang: &[(&str, &str)], tim: &str) -> Vec<String> {
    let t = tim.to_lowercase();
    bang.iter()
        .filter(|(_, ten)| ten.to_lowercase().contains(&t))
        .map(|(ma, _)| (*ma).to_string())
        .collect()
}

/// nhat_ky_xem.dieu_kien (trừ `truoc_id`): nối các điều kiện của bộ lọc vào `cau` (đã có " WHERE …"). Lọc theo giờ → nhường.
pub(crate) fn dieu_kien(tv: &TruyVan, cau: &mut QueryBuilder<Postgres>) -> Kq<()> {
    if tv.chu("tu_luc")?.is_some() || tv.chu("den_luc")?.is_some() {
        return Err(Loi::Nhuong("lọc theo giờ: pydantic nhận nhiều dạng ngày giờ"));
    }
    // việc nền, đẩy dữ liệu: dòng chỉ có email của người đó (như nhat_ky_xem.dieu_kien)
    if let Some(v) = tv.so("nguoi_dung_id")? {
        cau.push(" AND (nguoi_dung_id = ")
            .push_bind(v)
            .push(" OR (nguoi_dung_id IS NULL AND email = (SELECT email FROM nguoi_dung WHERE id = ")
            .push_bind(v)
            .push(")))");
    }
    for (ten, dieu_kien) in [("thiet_bi_id", " AND thiet_bi_id = "), ("dia_ban_id", " AND dia_ban_id = ")] {
        if let Some(v) = tv.so(ten)? {
            cau.push(dieu_kien).push_bind(v);
        }
    }
    for (ten, dieu_kien) in [
        ("doi_tuong", " AND doi_tuong = "),
        ("hanh_dong", " AND hanh_dong = "),
        ("nguon", " AND nguon = "),
        ("luot", " AND luot = "),
    ] {
        if let Some(v) = tv.chu(ten)? {
            cau.push(dieu_kien).push_bind(v.to_string());
        }
    }
    if let Some(v) = tv.chu("tim")?.filter(|v| !v.is_empty()) {
        // không "… OR luot IN (…)": lịch sử lớn thì PostgreSQL dò lại danh sách lượt cho từng dòng (như nhat_ky_xem.dieu_kien)
        let co = |cau: &mut QueryBuilder<Postgres>, cot: &[&str]| {
            for (i, c) in cot.iter().enumerate() {
                cau.push(format!("{} strpos(lower({c}), lower(", if i > 0 { " OR" } else { "" }))
                    .push_bind(v.to_string())
                    .push(")) > 0");
            }
        };
        // mã, phần trước / sau, Gmail / họ tên người làm, tên máy, tên xã, tên việc / loại / nguồn
        cau.push(" AND id IN (SELECT id FROM nhat_ky WHERE");
        co(cau, &["ma", "doi_tuong_id", "email", "truoc::text", "sau::text"]);
        cau.push(" OR nguoi_dung_id IN (SELECT id FROM nguoi_dung WHERE");
        co(cau, &["email", "ho_ten"]);
        cau.push(") OR thiet_bi_id IN (SELECT id FROM thiet_bi WHERE");
        co(cau, &["ten"]);
        cau.push(") OR dia_ban_id IN (SELECT id FROM dia_ban WHERE");
        co(cau, &["ten_xa"]);
        cau.push(")");
        for (cot, bang) in [("hanh_dong", TEN_HANH_DONG), ("doi_tuong", TEN_DOI_TUONG), ("nguon", TEN_NGUON)] {
            let ma = ma_co_ten(bang, v);
            if !ma.is_empty() {
                cau.push(format!(" OR {cot} = ANY(")).push_bind(ma).push(")");
            }
        }
        cau.push(" UNION SELECT n.id FROM nhat_ky n JOIN (SELECT DISTINCT luot FROM lich_su WHERE");
        co(cau, &["ma", "ma_ho_so"]);
        cau.push(") k ON k.luot = n.luot)");
    }
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ ô lọc, chi tiết
pub async fn o_loc(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        hanh_dong: Cap<'static, &'static str>,
        doi_tuong: Cap<'static, &'static str>,
    }
    let (kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    kn.tra(&Ra {
        hanh_dong: Cap(TEN_HANH_DONG),
        doi_tuong: Cap(TEN_DOI_TUONG),
    })
    .await
}

/// nhat_ky_xem.TRAN_CHI_TIET
const TRAN_CHI_TIET: i64 = 200;

#[derive(Serialize, Debug, PartialEq)]
pub(crate) struct O {
    pub cot: String,
    pub ten: String,
    pub cu: String,
    pub moi: String,
}

pub async fn chi_tiet(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct LichSu {
        bang: String,
        ten_bang: String,
        viec: String,
        ma: Option<String>,
        nhom: Option<String>,
        o: Vec<O>,
    }
    #[derive(Serialize)]
    struct Ra {
        #[serde(flatten)]
        dong_nhat_ky: Dong,
        o: Vec<O>,
        dong: Vec<LichSu>,
        con: i64,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let Some(r) = sqlx::query(concat!(chon!(), " WHERE id = $1"))
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có dòng nhật ký này."));
    };
    let d = ra_dong(&r)?;
    let tong: i64 = sqlx::query_scalar("SELECT count(*) FROM lich_su WHERE luot = $1")
        .bind(&d.luot)
        .fetch_one(&mut *kn)
        .await?;
    // dòng của đúng bản ghi của dòng nhật ký đứng trước
    let khoa = d.doi_tuong_id.as_deref().filter(|k| !k.is_empty());
    let bang = tra(NHAT_KY_BANG_CUA, &d.doi_tuong).filter(|_| khoa.is_some());
    let ds = sqlx::query(
        "SELECT bang, viec, ma, nhom, truoc, sau FROM lich_su WHERE luot = $1
          ORDER BY coalesce(bang = $2 AND CASE WHEN $2 = 'quy_chu_sua' THEN ma ELSE ban_ghi_id::text END = $3, false) DESC, id LIMIT $4",
    )
    .bind(&d.luot)
    .bind(bang)
    .bind(khoa)
    .bind(TRAN_CHI_TIET)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        let bang: String = r.try_get("bang")?;
        Ok(LichSu {
            ten_bang: ten_bang(&bang).to_string(),
            viec: r.try_get("viec")?,
            ma: r.try_get("ma")?,
            nhom: r.try_get("nhom")?,
            o: cac_o(&J::cot(json(r, "truoc")?)?, &J::cot(json(r, "sau")?)?, &bang)?,
            bang,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    let doc = |v: &Option<Box<RawValue>>| v.as_ref().map_or(Ok(J::Trong), |v| J::doc(v.get()));
    let (mut truoc, sau) = (doc(&d.truoc)?, doc(&d.sau)?);
    if let (J::Dict(t), J::Dict(_)) = (&mut truoc, &sau) {
        // khóa của dòng (dòng sửa ô ghi ở `truoc`), không phải ô vừa bị xóa
        t.retain(|(k, _)| sau.co(k) || !["ma_dong", "ma_to_thua"].contains(&k.as_str()));
    }
    let o = cac_o(&truoc, &sau, &d.doi_tuong)?;
    let con = tong - i64::try_from(ds.len()).map_err(|_| Loi::Nhuong("quá nhiều dòng"))?;
    kn.tra(&Ra {
        dong_nhat_ky: d,
        o,
        dong: ds,
        con,
    })
    .await
}

/// nhat_ky_xem.TEN_BANG
pub(crate) fn ten_bang(bang: &str) -> &str {
    let doi_tuong = NHAT_KY_BANG_CUA.iter().find(|x| x.1 == bang).map(|x| x.0);
    doi_tuong.and_then(|dt| tra(TEN_DOI_TUONG, dt)).unwrap_or(bang)
}

/// nhat_ky_xem.ten_o
pub(crate) fn ten_o(cot: &str, bang: &str) -> String {
    if bang == "ra_soat_dong"
        && let Some(ten) = tra(COT_RA_SOAT, cot)
    {
        return if cot.starts_with('_') {
            ten.into()
        } else {
            format!("{cot} · {ten}")
        };
    }
    match cot.strip_prefix("form.") {
        Some(con) => format!("Form đơn: {}", con.replace('.', " › ")),
        None => tra(TEN_O, cot).unwrap_or(cot).into(),
    }
}

/// nhat_ky_xem.chu
pub(crate) fn chu(v: &J) -> Kq<String> {
    if let Some(n) = v.ngay().and_then(J::chu) {
        if let Some((y, m, d)) = ngay_thuong(n) {
            return Ok(format!("{d}/{m}/{y}"));
        }
        if n.len() >= 7 && n.bytes().all(|c| c.is_ascii_digit() || matches!(c, b'-' | b'W')) {
            return Err(Loi::Nhuong("ngày viết lạ")); // date.fromisoformat còn nhận yyyymmdd, yyyy-Www-d, năm nhỏ
        }
    }
    Ok(match v {
        J::Trong => String::new(),
        J::Dict(ds) if ds.is_empty() => String::new(),
        J::Dung(b) => if *b { "có" } else { "không" }.into(),
        J::Chu(s) => s.clone(),
        J::Ds(ds) if ds.iter().all(|x| matches!(x, J::Chu(_) | J::So(_))) => {
            let cac = ds.iter().map(|x| match x {
                J::So(s) => chu_so(s),
                x => Ok(x.chu().unwrap_or_default().to_string()),
            });
            cac.collect::<Kq<Vec<_>>>()?.join(", ")
        }
        v => v.dumps()?,
    })
}

/// nhat_ky_xem._trai: dict / danh sách dict lồng nhau → [(đường dẫn, giá trị)].
pub(crate) fn trai(v: &[(String, J)], dau: &str, ra: &mut Vec<(String, J)>) {
    for (k, v) in v {
        let k = format!("{dau}{k}");
        let danh_so;
        let v = match v {
            J::Ds(ds) if !ds.is_empty() && ds.iter().all(J::la_dict) => {
                danh_so = J::Dict(ds.iter().enumerate().map(|(i, x)| ((i + 1).to_string(), x.clone())).collect());
                &danh_so
            }
            v => v,
        };
        match v {
            J::Dict(ds) if !ds.is_empty() && v.ngay().is_none() => trai(ds, &format!("{k}."), ra),
            _ => match ra.iter_mut().find(|x| x.0 == k) {
                Some(x) => x.1 = v.clone(),
                None => ra.push((k, v.clone())),
            },
        }
    }
}

/// nhat_ky_xem.cac_o
pub(crate) fn cac_o(truoc: &J, sau: &J, bang: &str) -> Kq<Vec<O>> {
    let phang = |v: &J| {
        let mut ra = Vec::new();
        match v {
            J::Dict(ds) => trai(ds, "", &mut ra),
            J::Trong => {}
            v => trai(&[("gia_tri".into(), v.clone())], "", &mut ra),
        }
        ra
    };
    let (a, b) = (phang(truoc), phang(sau));
    let tim = |ds: &[(String, J)], k: &str| ds.iter().find(|x| x.0 == k).map_or(Ok(String::new()), |x| chu(&x.1));
    let mut ra = Vec::new();
    for (k, _) in a.iter().chain(b.iter().filter(|x| a.iter().all(|y| y.0 != x.0))) {
        let (cu, moi) = (tim(&a, k)?, tim(&b, k)?);
        if cu != moi {
            ra.push(O {
                cot: k.clone(),
                ten: ten_o(k, bang),
                cu,
                moi,
            });
        }
    }
    Ok(ra)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ma_theo_ten() {
        assert_eq!(ma_co_ten(TEN_NGUON, "GỘP"), ["gop"]);
        assert_eq!(ma_co_ten(&[("a", "Sửa tay"), ("b", "Sửa thẳng"), ("c", "Xóa")], "sửa"), ["a", "b"]);
        assert!(ma_co_ten(TEN_HANH_DONG, "không có tên này").is_empty());
    }

    #[test]
    fn o_khac_nhau() {
        let o = |a: &str, b: &str| {
            cac_o(&J::doc(a).unwrap(), &J::doc(b).unwrap(), "ra_soat_dong")
                .unwrap()
                .into_iter()
                .map(|o| [o.cot, o.ten, o.cu, o.moi].join("|"))
                .collect::<Vec<_>>()
        };
        assert_eq!(
            o(
                r#"{"C": "a", "x": {"y": [{"z": 1}]}, "D": {"ngay": "2026-11-03"}}"#,
                r#"{"C": "a", "ma": [1, 2.50, "b"], "D": {"ngay": "x"}}"#
            ),
            [
                "x.y.1.z|x.y.1.z|1|",
                r#"D|D · Ngày cấp GCN|03/11/2026|{"ngay": "x"}"#,
                "ma|Mã||1, 2.5, b"
            ]
        );
        assert_eq!(o("null", r#""chữ""#), ["gia_tri|Giá trị||chữ"]);
        assert_eq!(o("{}", r#"{"form.a.b": true}"#), ["form.a.b|Form đơn: a › b||có"]);
        assert!(cac_o(&J::Trong, &J::doc(r#"{"D": {"ngay": "20261103"}}"#).unwrap(), "").is_err());
    }
}
