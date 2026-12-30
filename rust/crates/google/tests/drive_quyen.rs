//! `Drive::quyen_liet_ke` / `quyen_tao` / `quyen_bo` như `drive_rest.quyen_*`: đường dẫn, tham số (`fields`, `sendNotificationEmail`),
//! thân JSON, mã nhận (`DELETE` 200 / 204), lỗi 403 không thử lại, `permissions` thiếu → danh sách rỗng.
#![allow(clippy::unwrap_used, clippy::panic)]

mod chung;

use std::sync::Arc;

use chung::TraLoi;
use google::drive::Drive;
use google::{Loi, NguonToken};
use serde_json::json;

struct TokenCo;

impl NguonToken for TokenCo {
    async fn token(&self, _bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        Ok("tk".into())
    }
}

#[tokio::test]
async fn quyen_liet_ke_tao_bo() {
    let may = chung::chay(
        |y, _| match (y.phuong_thuc.as_str(), y.duong_dan.split('?').next().unwrap_or_default()) {
            ("GET", "/drive/v3/files/s1/permissions") => TraLoi::json(
                200,
                json!({"permissions": [{"id": "q1", "type": "user", "role": "owner", "emailAddress": "k@x.vn"}]}),
            ),
            ("GET", "/drive/v3/files/rong/permissions") => TraLoi::json(200, json!({})),
            ("POST", "/drive/v3/files/s1/permissions") => TraLoi::json(200, json!({"id": "q2"})),
            ("DELETE", "/drive/v3/files/s1/permissions/q2") => TraLoi::moi(204, ""),
            ("DELETE", "/drive/v3/files/s1/permissions/q9") => TraLoi::json(403, json!({"error": {"errors": [{"reason": "forbidden"}]}})),
            _ => TraLoi::json(404, json!({})),
        },
    )
    .await;
    let dr = Drive::moi(may.https(), Arc::new(TokenCo));
    let ds = dr.quyen_liet_ke("s1").await.unwrap();
    assert_eq!(ds.len(), 1);
    assert_eq!(ds[0]["emailAddress"], "k@x.vn");
    assert!(dr.quyen_liet_ke("rong").await.unwrap().is_empty());
    let q = dr
        .quyen_tao("s1", &json!({"type": "user", "role": "reader", "emailAddress": "a@b.vn"}), true)
        .await
        .unwrap();
    assert_eq!(q["id"], "q2");
    dr.quyen_bo("s1", "q2").await.unwrap();
    let e = dr.quyen_bo("s1", "q9").await.err().unwrap();
    assert_eq!(e.ten(), "StoreNoPermission");
    let y = may.da_nhan();
    assert_eq!(y.len(), 5); // 403 không thử lại
    assert!(
        y[0].duong_dan
            .contains("fields=permissions%28id%2Ctype%2CemailAddress%2Crole%2CpendingOwner%29"),
        "{}",
        y[0].duong_dan
    );
    let tao = &y[2];
    assert!(
        tao.duong_dan.contains("sendNotificationEmail=true") && tao.duong_dan.contains("fields=id%2Ctype"),
        "{}",
        tao.duong_dan
    );
    let than: serde_json::Value = serde_json::from_slice(&tao.than).unwrap();
    assert_eq!(than, json!({"type": "user", "role": "reader", "emailAddress": "a@b.vn"}));
    assert_eq!(y[3].phuong_thuc, "DELETE");
}
