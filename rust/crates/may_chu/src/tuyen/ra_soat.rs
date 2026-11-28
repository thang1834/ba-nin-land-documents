//! routers/ra_soat.py GET /dia-ban/{id}/phien-ocr.

use std::collections::{BTreeMap, HashMap};

use loi::chu::nfc;
use loi::py::{cat_chu, noi_tu};
use serde::Serialize;
use serde_json::Value;
use sqlx::Row;
use sqlx::types::Json;

use super::YeuCau;
use crate::loi_api::{Kq, Loi};
use crate::xac_thuc::dia_ban_duoc_xem;

#[derive(Serialize)]
struct Phien {
    id: i64,
    ma: String,
    ten: String,
    bang: Vec<Bang>,
}

#[derive(Serialize, Default)]
struct Bang {
    ten: String,
    tong: i64,
    da: i64,
    loai: i64,
    chua: i64,
}

pub async fn danh_sach_phien(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let hang =
        sqlx::query("SELECT id, ma, CASE WHEN jsonb_typeof(manifest) = 'object' THEN manifest -> 'don_vi' END AS don_vi FROM phien_ocr WHERE dia_ban_id = $1 ORDER BY id DESC")
            .bind(id)
            .fetch_all(&mut *kn)
            .await?;
    // ra_soat.cac_bang: bảng ra_soat.xlsx trước, còn lại theo tên
    let mut bang: HashMap<i64, BTreeMap<(bool, String), Bang>> = HashMap::new();
    for r in sqlx::query(
        "SELECT d.phien_ocr_id, d.bang, d.trang_thai, count(*) AS n FROM ra_soat_dong d JOIN phien_ocr p ON p.id = d.phien_ocr_id
          WHERE p.dia_ban_id = $1 GROUP BY d.phien_ocr_id, d.bang, d.trang_thai",
    )
    .bind(id)
    .fetch_all(&mut *kn)
    .await?
    {
        let ten: String = r.try_get("bang")?;
        let n: i64 = r.try_get("n")?;
        let b = bang
            .entry(r.try_get("phien_ocr_id")?)
            .or_default()
            .entry((ten != "ra_soat.xlsx", ten.clone()))
            .or_default();
        b.ten = ten;
        b.tong += n;
        match r.try_get("trang_thai")? {
            "Đã kiểm" => b.da += n,
            "Loại bỏ" => b.loai += n,
            "Chưa kiểm" => b.chua += n,
            _ => {}
        }
    }
    let ra = hang
        .iter()
        .map(|r| {
            let (id, ma): (i64, String) = (r.try_get("id")?, r.try_get("ma")?);
            let don_vi = match r.try_get::<Option<Json<Value>>, _>("don_vi")?.map(|j| j.0) {
                None | Some(Value::Null) => String::new(),
                Some(Value::String(s)) => s,
                Some(_) => return Err(Loi::Nhuong("đơn vị của phiên không phải chữ")),
            };
            let ten = ten_phien(&ma, &don_vi);
            Ok(Phien {
                id,
                ma,
                ten,
                bang: bang.remove(&id).unwrap_or_default().into_values().collect(),
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

/// config.ten_phien
pub(super) fn ten_phien(ma: &str, don_vi: &str) -> String {
    let ma = nfc(ma);
    let sach: String = nfc(don_vi)
        .chars()
        .map(|c| if c <= '\u{1f}' || r#"\/:*?"<>|"#.contains(c) { ' ' } else { c })
        .collect();
    let sach = noi_tu(&sach);
    match cat_chu(&sach, " .") {
        "" => ma,
        ten => format!("{} {ten}", if ma.starts_with("ddk_") { "Đơn ĐKĐĐ" } else { "Rà soát" }),
    }
}

#[cfg(test)]
mod test {
    use super::ten_phien;

    #[test]
    fn ten_phien_nhu_config() {
        assert_eq!(ten_phien("ddk_an_duc", " An  Đức. "), "Đơn ĐKĐĐ An Đức");
        assert_eq!(ten_phien("ocr_an_duc", "An/Đức\n"), "Rà soát An Đức");
        assert_eq!(ten_phien("ocr_x", " . / "), "ocr_x");
        assert_eq!(ten_phien("ocr_x", ""), "ocr_x");
    }
}
