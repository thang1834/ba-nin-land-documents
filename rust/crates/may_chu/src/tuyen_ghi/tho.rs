//! routers/tho.py — các tuyến ghi nhỏ của máy thợ (không đụng tệp, không xử lý nặng): cấp khóa thợ (lệnh `tho dang-ky`), nhật ký trực tiếp
//! kiêm gia hạn, máy thợ tự báo thông tin. Tuyến đẩy / kéo tệp, áp kết quả OCR và các tuyến xếp việc có quy tắc của may_tho.py ở lại Python.

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use hyper::StatusCode;
use serde::Serialize;
use sqlx::types::Json;

use super::than::{Chu, Co, Than};
use super::viec::{lui_han, so_khoang};
use super::{Ghi, NhatKy, Rong, TraLoi, ngau_nhien, tra};
use crate::ban_web::bam_hex;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi};

const LO: (i64, i64) = (i64::MIN, i64::MAX);
/// may_tho.GIAY_THUE_THO; Field(ge=30, le=3600)
const GIAY_THUE_THO: (i64, i64, i64) = (300, 30, 3600);
/// may_tho.TRAN_DONG_NHAT_KY, TRAN_KY_TU_NHAT_KY, TRAN_DONG_MOT_LO, TRAN_KY_TU_MOT_DONG
const TRAN_DONG_NHAT_KY: usize = 1000;
const TRAN_KY_TU_NHAT_KY: usize = 200_000;
const TRAN_DONG_MOT_LO: usize = 500;
const TRAN_KY_TU_MOT_DONG: usize = 2000;

const fn chu(it: usize, nhieu: usize) -> Chu {
    Chu { it, nhieu, mau: None }
}

/// POST /api/v1/tho/viec/{id}/nhat-ky {lan_nhan, dau, dong, giay_thue?, tien_do?, thong_bao?} — may_tho.ghi_nhat_ky_truc_tiep.
pub async fn nhat_ky(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let dau = so_khoang(&mut t, "dau", 1, LO.1);
    let dau = t.bat_buoc("dau", dau);
    let dong = match t.ds_chu("dong") {
        Co::Gt(ds) => {
            t.kiem_dai("dong", &ds, 0, TRAN_DONG_MOT_LO);
            ds
        }
        co => t.bat_buoc("dong", co),
    };
    let giay = so_khoang(&mut t, "giay_thue", GIAY_THUE_THO.1, GIAY_THUE_THO.2);
    let giay = t.mac_dinh("giay_thue", giay, GIAY_THUE_THO.0);
    let tien_do = so_khoang(&mut t, "tien_do", 0, 100);
    let tien_do = Than::hay_rong(tien_do).flatten();
    let thong_bao = t.chu("thong_bao", &chu(0, 500));
    let thong_bao = Than::hay_rong(thong_bao).flatten();
    t.xong()?;
    let v = match lui_han(g, id, lan_nhan, giay, tien_do, thong_bao.as_deref()).await? {
        Ok(v) => v,
        Err(tl) => return Ok(tl),
    };
    let cu: Option<Json<Box<serde_json::value::RawValue>>> = sqlx::query_scalar("SELECT nhat_ky_truc_tiep FROM viec WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let cu = J::cot(cu.map(|j| j.0))?;
    if let Some(moi) = noi_nhat_ky(&cu, dau, &dong)? {
        sqlx::query("UPDATE viec SET nhat_ky_truc_tiep = $2 WHERE id = $1")
            .bind(id)
            .bind(Json(moi))
            .execute(&mut *g.kn)
            .await?;
    }
    tra(StatusCode::OK, &v)
}

/// Phần đuôi nhật ký có trần sau khi nhận một lô (dòng `dau` trở đi) → giá trị mới của cột, None khi lô không có gì mới.
fn noi_nhat_ky(cu: &J, dau: i64, dong: &[String]) -> Kq<Option<serde_json::Value>> {
    let khac = || Loi::Nhuong("nhật ký trực tiếp đang lưu dạng lạ");
    let cu = if cu.la_dict() { cu.dict() } else { &[] };
    let lay = |k: &str| cu.iter().rev().find(|(x, _)| x == k).map_or(&J::Trong, |(_, v)| v);
    // int(cu.get('tong') or 0), list(cu.get('dong') or [])
    let tong: i128 = match lay("tong") {
        x if !x.dung() => 0,
        J::So(s) if !s.contains(['.', 'e', 'E']) => s.parse().map_err(|_| khac())?,
        _ => return Err(khac()),
    };
    let mut ds: Vec<String> = match lay("dong") {
        x if !x.dung() => Vec::new(),
        J::Ds(ds) => ds.iter().map(|d| d.chu().map(str::to_string).ok_or_else(khac)).collect::<Kq<_>>()?,
        _ => return Err(khac()),
    };
    let mut moi: Vec<String> = dong.iter().map(|d| d.chars().take(TRAN_KY_TU_MOT_DONG).collect()).collect();
    let mut dau = i128::from(dau);
    if dau <= tong {
        let bo = usize::try_from(tong - dau + 1).unwrap_or(usize::MAX).min(moi.len());
        moi.drain(..bo);
        dau = tong + 1;
    }
    if moi.is_empty() {
        return Ok(None);
    }
    if dau > tong + 1 {
        ds = vec![format!(
            "… ({} dòng nhật ký không gửi kịp — máy thợ bỏ bớt khi in quá nhanh)",
            dau - tong - 1
        )];
    }
    let tong = dau + i128::try_from(moi.len()).map_err(|_| khac())? - 1;
    ds.extend(moi);
    let ds = ds.split_off(ds.len().saturating_sub(TRAN_DONG_NHAT_KY));
    let mut ky_tu: usize = ds.iter().map(|d| d.chars().count()).sum();
    let mut bo = 0;
    while ky_tu > TRAN_KY_TU_NHAT_KY && bo + 1 < ds.len() {
        ky_tu -= ds.get(bo).map_or(0, |d| d.chars().count());
        bo += 1;
    }
    let tong = i64::try_from(tong).map_err(|_| Loi::Nhuong("số dòng nhật ký quá lớn"))?;
    Ok(Some(serde_json::json!({"tong": tong, "dong": ds.get(bo..).unwrap_or_default()})))
}

/// PUT /api/v1/tho/thong-tin {loai, thu_muc_doi_ten, ten_may?, ten_may_nb?} — may_tho.luu_thong_tin. Thân có `dia_ban` → nhường Python.
pub async fn thong_tin(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let loai = match t.ds_chu("loai") {
        Co::Gt(ds) => {
            t.kiem_dai("loai", &ds, 0, 20);
            ds
        }
        co => t.mac_dinh("loai", co, Vec::new()),
    };
    let thu_muc = match t.ds_con("thu_muc_doi_ten") {
        Co::Gt(ds) => {
            t.kiem_dai("thu_muc_doi_ten", &ds, 0, 50);
            let mut ra = Vec::with_capacity(ds.len());
            for c in ds {
                ra.push(thu_muc_doi_ten(&mut t, c));
            }
            ra
        }
        co => {
            let _ = t.mac_dinh("thu_muc_doi_ten", co, Vec::new());
            Vec::new()
        }
    };
    let ten_may = t.chu("ten_may", &chu(0, 100));
    let ten_may = Than::hay_rong(ten_may).flatten();
    let ten_may_nb = t.chu("ten_may_nb", &chu(0, 100));
    let ten_may_nb = Than::hay_rong(ten_may_nb).flatten();
    // dia_ban (28/11/2026 — máy thợ Python nhận day_len báo các địa bàn nó có data/): bản Rust chưa lưu trường này — nhường Python
    if t.tho_gt("dia_ban").is_some() {
        t.nhuong_vi("dia_ban của máy thợ nhận day_len chỉ bản Python lưu");
    }
    t.xong()?;
    // model_dump(exclude_none=True)
    let mut moi = serde_json::Map::new();
    moi.insert("loai".into(), loai.into());
    moi.insert("thu_muc_doi_ten".into(), thu_muc.into());
    if let Some(x) = ten_may {
        moi.insert("ten_may".into(), x.into());
    }
    if let Some(x) = ten_may_nb {
        moi.insert("ten_may_nb".into(), x.into());
    }
    let tb = g.ai.thiet_bi_id;
    let loai_cot: Option<String> = sqlx::query_scalar("SELECT jsonb_typeof(thong_tin) FROM thiet_bi WHERE id = $1")
        .bind(tb)
        .fetch_one(&mut *g.kn)
        .await?;
    if loai_cot.as_deref().is_some_and(|l| l != "object" && l != "null") {
        return Err(Loi::Nhuong("thong_tin của thiết bị không phải dict"));
    }
    // tên máy / 9router báo lúc hỏi việc giữ lại khi lần báo này không mang; chỉ ghi khi đổi
    sqlx::query(
        "WITH m AS (
           SELECT coalesce((SELECT jsonb_object_agg(key, value) FROM jsonb_each(CASE WHEN jsonb_typeof(thong_tin) = 'object'
                                                                                 THEN thong_tin ELSE '{}'::jsonb END)
                             WHERE key IN ('ten_may', 'ten_may_nb', 'llm')), '{}'::jsonb) || $2::jsonb AS moi
             FROM thiet_bi WHERE id = $1)
         UPDATE thiet_bi SET thong_tin = m.moi FROM m WHERE id = $1 AND thong_tin IS DISTINCT FROM m.moi",
    )
    .bind(tb)
    .bind(serde_json::Value::Object(moi).to_string())
    .execute(&mut *g.kn)
    .await?;
    let ten: String = sqlx::query_scalar("SELECT ten FROM thiet_bi WHERE id = $1")
        .bind(tb)
        .fetch_one(&mut *g.kn)
        .await?;
    #[derive(Serialize)]
    struct Ra {
        id: i64,
        ten: String,
    }
    tra(StatusCode::OK, &Ra { id: tb, ten })
}

/// routers/tho.ThuMucDoiTen (model_dump): {goc, so_pdf, con: [{ten, so_pdf}]}.
fn thu_muc_doi_ten(t: &mut Than, mut c: Than) -> serde_json::Value {
    let goc = c.chu("goc", &chu(1, 300));
    let goc = c.bat_buoc("goc", goc);
    let so_pdf = c.so("so_pdf", LO.0, LO.1);
    let so_pdf = c.mac_dinh("so_pdf", so_pdf, 0);
    let mut con = Vec::new();
    match c.ds_con("con") {
        Co::Gt(ds) => {
            c.kiem_dai("con", &ds, 0, 2000);
            for mut x in ds {
                let ten = x.chu("ten", &chu(1, 300));
                let ten = x.bat_buoc("ten", ten);
                let so = x.so("so_pdf", LO.0, LO.1);
                let so = x.mac_dinh("so_pdf", so, 0);
                c.nhan_con(x);
                con.push(serde_json::json!({"ten": ten, "so_pdf": so}));
            }
        }
        co => {
            let _ = c.mac_dinh("con", co, Vec::new());
        }
    }
    t.nhan_con(c);
    serde_json::json!({"goc": goc, "so_pdf": so_pdf, "con": con})
}

/// POST /api/v1/quan-tri/may-tho {ten} — may_tho.cap_khoa_tho: thiết bị `tho` + phiên 90 ngày (xac_thuc.HAN_KHOA_THO, gia hạn khi dùng);
/// chuỗi khóa chỉ trả lần này.
pub async fn cap_khoa(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ten = t.chu("ten", &chu(1, 200));
    let ten = t.bat_buoc("ten", ten);
    t.xong()?;
    let tb: i64 = sqlx::query_scalar("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai) VALUES ($1, $2, 'tho') RETURNING id")
        .bind(g.ai.nguoi_id)
        .bind(&ten)
        .fetch_one(&mut *g.kn)
        .await?;
    let khoa = URL_SAFE_NO_PAD.encode(ngau_nhien::<32>()?); // secrets.token_urlsafe(32)
    sqlx::query("INSERT INTO phien_dang_nhap (thiet_bi_id, bam, het_han_luc) VALUES ($1, $2, now() + interval '90 days')")
        .bind(tb)
        .bind(bam_hex(khoa.as_bytes()))
        .execute(&mut *g.kn)
        .await?;
    #[derive(Serialize)]
    struct Anh<'a> {
        ten: &'a str,
        loai: &'a str,
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "cap_khoa_tho",
        doi_tuong: "thiet_bi",
        doi_tuong_id: Some(tb.to_string()),
        truoc: None::<Rong>,
        sau: Some(Anh { ten: &ten, loai: "tho" }),
        dia_ban_id: None,
    })
    .await?;
    #[derive(Serialize)]
    struct ThietBi<'a> {
        id: i64,
        ten: &'a str,
        loai: &'a str,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        khoa: &'a str,
        thiet_bi: ThietBi<'a>,
    }
    tra(
        StatusCode::OK,
        &Ra {
            khoa: &khoa,
            thiet_bi: ThietBi {
                id: tb,
                ten: &ten,
                loai: "tho",
            },
        },
    )
}

#[cfg(test)]
mod test {
    use super::*;

    fn noi(cu: &str, dau: i64, dong: &[&str]) -> Option<serde_json::Value> {
        let dong: Vec<String> = dong.iter().map(|d| d.to_string()).collect();
        noi_nhat_ky(&J::doc(cu).unwrap(), dau, &dong).unwrap()
    }

    #[test]
    fn nhat_ky_truc_tiep_nhu_python() {
        assert_eq!(
            noi("null", 1, &["a", "b"]),
            Some(serde_json::json!({"tong": 2, "dong": ["a", "b"]}))
        );
        // gửi lại: bỏ phần đã nhận; không có gì mới thì không ghi
        let cu = r#"{"tong": 2, "dong": ["a", "b"]}"#;
        assert_eq!(
            noi(cu, 1, &["a", "b", "c"]),
            Some(serde_json::json!({"tong": 3, "dong": ["a", "b", "c"]}))
        );
        assert_eq!(noi(cu, 2, &["b"]), None);
        assert_eq!(noi(cu, 9, &[]), None);
        // lô hụt dòng: đuôi bắt đầu lại từ một dòng "…"
        assert_eq!(
            noi(cu, 5, &["e"]),
            Some(serde_json::json!({"tong": 5, "dong": ["… (2 dòng nhật ký không gửi kịp — máy thợ bỏ bớt khi in quá nhanh)", "e"]}))
        );
        // dòng dài cắt theo ký tự; trần số dòng và số ký tự
        let dai = "é".repeat(2100);
        let v = noi("{}", 1, &[&dai]).unwrap();
        assert_eq!(v["dong"][0].as_str().unwrap().chars().count(), 2000);
        let nhieu: Vec<String> = (0..1200).map(|i| i.to_string()).collect();
        let nhieu: Vec<&str> = nhieu.iter().map(String::as_str).collect();
        let v = noi("{}", 1, &nhieu).unwrap();
        assert_eq!(
            (v["tong"].as_i64(), v["dong"].as_array().unwrap().len(), v["dong"][0].as_str()),
            (Some(1200), 1000, Some("200"))
        );
        let to: Vec<String> = (0..150).map(|_| "x".repeat(2000)).collect();
        let to: Vec<&str> = to.iter().map(String::as_str).collect();
        assert_eq!(noi("{}", 1, &to).unwrap()["dong"].as_array().unwrap().len(), 100);
        // dạng lạ → nhường
        for cu in [r#"{"tong": 1.5}"#, r#"{"tong": "2"}"#, r#"{"dong": [1]}"#, r#"{"dong": "ab"}"#] {
            assert!(noi_nhat_ky(&J::doc(cu).unwrap(), 1, &["a".into()]).is_err(), "{cu}");
        }
        assert_eq!(
            noi(r#"{"tong": 0, "dong": []}"#, 1, &["a"]),
            Some(serde_json::json!({"tong": 1, "dong": ["a"]}))
        );
        assert_eq!(noi("[1]", 1, &["a"]), Some(serde_json::json!({"tong": 1, "dong": ["a"]})));
    }
}
