//! POST /api/v1/tripod/lenh/{lenh_id}/loi (routers/tripod.bao_loi): điện thoại tripod báo không chụp được → lệnh xong kèm câu lỗi, máy
//! tính đang chờ (lượt chờ POST …/tripod/chup, Python hay Rust) thấy ở lần hỏi kế tiếp. Lệnh không còn của điện thoại này → 409 het_han.
//!
//! Bản Python commit phần xác thực + nhật ký (`nha`) rồi báo xong trong giao dịch riêng (`tripod.xong`); ở đây cả hai trong một giao dịch —
//! cùng các dòng sau khi xong. Bảng `tripod` không có trigger lịch sử, không sự kiện; nhật ký `loi` (27/11/2026) như bản Python.

use hyper::StatusCode;
use serde_json::json;

use super::than::CHU_TU_DO;
use super::{Ghi, TraLoi, tra};
use crate::bang_py::TRIPOD_CAU;
use crate::loi_api::{Kq, api};

/// str.strip() của Python: khoảng trắng Unicode, cả \x1c–\x1f.
fn strip_py(s: &str) -> &str {
    s.trim_matches(|c: char| c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c))
}

pub async fn bao_loi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let mut t = g.than()?;
    let co = t.chu("loi", &CHU_TU_DO);
    let loi = t.mac_dinh("loi", co, String::new());
    t.xong()?;
    let lenh_id = g.ma()?.to_string();
    // tripod.lenh_cua: lệnh đang chụp (còn hạn, chưa xong) của chính điện thoại này; `lenh` là JSON null cũng như không có
    let co: Option<(i64, Option<String>)> = sqlx::query_as(
        "SELECT dia_ban_id, lenh->>'nhan' FROM tripod WHERE lenh_id = $1 AND lenh_thiet_bi_id = $2
            AND (lenh_id IS NOT NULL AND lenh_luc > clock_timestamp() - interval '35 seconds' AND lenh_xong IS false)
            AND lenh IS NOT NULL AND lenh <> 'null'::jsonb",
    )
    .bind(&lenh_id)
    .bind(g.ai.thiet_bi_id)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some((dia_ban_id, nhan)) = co else {
        let cau = TRIPOD_CAU.iter().find(|(k, _)| *k == "SENTENCE_EXPIRED").map_or("", |(_, v)| v);
        return Err(api(StatusCode::CONFLICT, "het_han", cau, None));
    };
    let ly_do: String = strip_py(&loi).chars().take(200).collect();
    let ly_do = if ly_do.is_empty() { "không rõ lý do".to_string() } else { ly_do };
    let sau = json!({"chup": nhan, "loi": ly_do});
    g.nhat_ky_v("loi", super::tripod::DOI_TUONG, None, None, Some(sau.to_string()), Some(dia_ban_id))
        .await?;
    let cau = format!("Điện thoại tripod không chụp được: {ly_do}");
    sqlx::query("UPDATE tripod SET lenh_xong = true, lenh_ket_qua = NULL, lenh_loi = $2 WHERE lenh_id = $1 AND lenh_xong IS false")
        .bind(&lenh_id)
        .bind(cau)
        .execute(&mut *g.kn)
        .await?;
    tra(StatusCode::OK, &json!({"ok": true}))
}
