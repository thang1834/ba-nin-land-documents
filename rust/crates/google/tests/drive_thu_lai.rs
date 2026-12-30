//! `Drive` (kiểm chéo #750): thử lại / không thử lại / lật trang / tải lên nối tiếp như `scripts/kho/drive_rest.DriveRest` — mã 429,
//! 5xx, 403 quá hạn mức thử lại (theo `Retry-After`), 404 / 403 thiếu quyền / 401 không thử lại, tám lần 429 → câu "quá hạn mức",
//! `files.list` theo `nextPageToken`, khối nối tiếp đứt → hỏi vị trí rồi gửi tiếp, phiên hết hạn (404) → mở phiên mới một lần.
#![allow(clippy::unwrap_used, clippy::panic)]

mod chung;

use std::sync::Arc;
use std::time::Duration;

use chung::{TraLoi, YeuCauGia, ngu_ghi};
use google::drive::{Drive, NGUONG_NOI_TIEP};
use google::{Loi, NguonToken, ThuLai};
use serde_json::json;

struct TokenCo;

impl NguonToken for TokenCo {
    async fn token(&self, _bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        Ok("tk".into())
    }
}

fn loi(ly_do: &str) -> serde_json::Value {
    json!({"error": {"errors": [{"reason": ly_do}]}})
}

async fn drive(
    xu_ly: impl Fn(&YeuCauGia, usize) -> TraLoi + Send + Sync + 'static,
) -> (Drive<TokenCo>, chung::MayGia, Arc<std::sync::Mutex<Vec<Duration>>>) {
    let may = chung::chay(xu_ly).await;
    let (ngu, ghi) = ngu_ghi();
    let dr = Drive::moi(may.https(), Arc::new(TokenCo)).voi_thu_lai(ThuLai { ngu, ..ThuLai::default() });
    (dr, may, ghi)
}

#[tokio::test]
async fn thu_lai_5xx_403_han_muc_theo_retry_after() {
    let (dr, may, cho) = drive(|_, i| match i {
        0 => TraLoi::json(503, json!({})).header("Retry-After", "7"),
        1 => TraLoi::json(403, loi("userRateLimitExceeded")),
        2 => TraLoi::json(500, loi("backendError")),
        _ => TraLoi::json(200, json!({"id": "x"})),
    })
    .await;
    let f = dr.files_get("x", "id").await.unwrap();
    assert_eq!(f["id"], "x");
    assert_eq!(may.da_nhan().len(), 4);
    let cho = cho.lock().unwrap().clone();
    assert_eq!(cho.len(), 3);
    assert_eq!(cho[0], Duration::from_secs(7)); // Retry-After
    assert!(cho[1] >= Duration::from_secs(2) && cho[1] < Duration::from_secs(3), "{cho:?}"); // 2¹ + ngẫu nhiên
    assert!(cho[2] >= Duration::from_secs(4) && cho[2] < Duration::from_secs(5), "{cho:?}");
}

#[tokio::test]
async fn tam_lan_429_bao_qua_han_muc() {
    let (dr, may, cho) = drive(|_, _| TraLoi::json(429, loi("rateLimitExceeded"))).await;
    let e = dr.files_get("x", "id").await.err().unwrap();
    assert_eq!(e.ten(), "StoreDisconnected");
    let cau = e.to_string();
    assert!(
        cau.starts_with("Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau 8 lần thử"),
        "{cau}"
    );
    assert!(
        cau.ends_with("(Drive HTTP 429 rateLimitExceeded: {\"error\":{\"errors\":[{\"reason\":\"rateLimitExceeded\"}]}})"),
        "{cau}"
    );
    assert_eq!(may.da_nhan().len(), 8);
    // như bản Python: lần thử cuối hỏng vẫn chờ một lượt rồi mới báo; chờ không quá 64 giây
    let cho = cho.lock().unwrap().clone();
    assert_eq!(cho.len(), 8);
    assert!(cho.iter().all(|d| *d <= Duration::from_secs(64)));
    assert_eq!(cho[7], Duration::from_secs(64));
}

#[tokio::test]
async fn tam_lan_5xx_roi_loi_cuoi_khong_phai_han_muc() {
    // 429 rồi 500 ở lần cuối: câu "không phản hồi" (han_muc theo lần cuối)
    let (dr, _may, _) = drive(|_, i| {
        if i < 7 {
            TraLoi::json(429, json!({}))
        } else {
            TraLoi::json(500, json!({}))
        }
    })
    .await;
    let e = dr.files_get("x", "id").await.err().unwrap();
    assert_eq!(e.to_string(), "Drive không phản hồi sau 8 lần thử (Drive HTTP 500: {})");
}

#[tokio::test]
async fn khong_thu_lai_404_403_401() {
    for (ma, than, ten, so_lan) in [
        (404, loi("notFound"), "StoreHttpError", 1),
        (403, loi("insufficientFilePermissions"), "StoreNoPermission", 1),
        (403, loi("storageQuotaExceeded"), "StoreOutOfSpace", 1),
        (400, loi("badRequest"), "StoreHttpError", 1),
        // 401: AuthorizedSession làm mới token rồi gửi lại tối đa 2 lần, rồi _goi báo chưa đăng nhập (không thử lại)
        (401, loi("authError"), "StoreNotSignedIn", 3),
    ] {
        let t = than.clone();
        let (dr, may, cho) = drive(move |_, _| TraLoi::json(ma, t.clone())).await;
        let e = dr.files_get("x", "id").await.err().unwrap();
        assert_eq!(e.ten(), ten, "{ma} {than}");
        assert_eq!(may.da_nhan().len(), so_lan, "{ma} {than}");
        assert!(cho.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn files_list_lat_trang() {
    let (dr, may, _) = drive(|y, _| {
        let trang = y
            .duong_dan
            .split("pageToken=")
            .nth(1)
            .map(|s| s.split('&').next().unwrap_or("").to_string());
        match trang.as_deref() {
            None => TraLoi::json(200, json!({"files": [{"id": "a"}, {"id": "b"}], "nextPageToken": "t2"})),
            Some("t2") => TraLoi::json(200, json!({"nextPageToken": "t3"})), // trang không có 'files'
            Some("t3") => TraLoi::json(200, json!({"files": [{"id": "c"}], "nextPageToken": ""})),
            _ => TraLoi::json(500, json!({})),
        }
    })
    .await;
    let ds = dr.files_list("name = 'x'", "id", Some("createdTime")).await.unwrap();
    assert_eq!(ds.iter().map(|f| f["id"].as_str().unwrap()).collect::<Vec<_>>(), ["a", "b", "c"]);
    let yc = may.da_nhan();
    assert_eq!(yc.len(), 3);
    assert!(
        yc.iter()
            .all(|y| y.duong_dan.contains("pageSize=1000") && y.duong_dan.contains("orderBy=createdTime"))
    );
    assert!(
        yc[0].duong_dan.contains("fields=nextPageToken%2Cfiles%28id%29"),
        "{}",
        yc[0].duong_dan
    );
}

#[tokio::test]
async fn tao_409_lay_file_da_co() {
    let (dr, may, _) = drive(|y, _| {
        if y.phuong_thuc == "POST" {
            TraLoi::json(409, loi("duplicate"))
        } else {
            TraLoi::json(200, json!({"id": "id_san"}))
        }
    })
    .await;
    let f = dr.tao(&json!({"id": "id_san", "name": "x"}), "id").await.unwrap();
    assert_eq!(f["id"], "id_san");
    assert_eq!(may.da_nhan()[1].phuong_thuc, "GET");
    // không mang id dựng sẵn → 409 là lỗi
    let (dr, _, _) = drive(|_, _| TraLoi::json(409, loi("duplicate"))).await;
    assert_eq!(dr.tao(&json!({"name": "x"}), "id").await.err().unwrap().ten(), "StoreHttpError");
}

#[tokio::test]
async fn vao_thung_rac_la_patch_trashed() {
    let (dr, may, _) = drive(|_, _| TraLoi::json(200, json!({"id": "f1"}))).await;
    dr.vao_thung_rac("f1").await.unwrap();
    let y = &may.da_nhan()[0];
    assert_eq!(y.phuong_thuc, "PATCH");
    assert!(y.duong_dan.starts_with("/drive/v3/files/f1?"));
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(&y.than).unwrap(),
        json!({"trashed": true})
    );
}

fn khoang(y: &YeuCauGia) -> String {
    y.header("content-range").unwrap_or("").to_string()
}

#[tokio::test]
async fn noi_tiep_khoi_dut_hoi_vi_tri_roi_gui_tiep() {
    let tong = NGUONG_NOI_TIEP as usize + 1_000_000; // 6.242.880 byte: một khối 8 MB
    let noi: Vec<u8> = (0..tong).map(|i| (i % 251) as u8).collect();
    let (dr, may, _) = drive(move |y, _| {
        if y.phuong_thuc == "POST" {
            return TraLoi::json(200, json!({})).header("Location", &format!("http://{}/phien/1", y.header("host").unwrap_or("")));
        }
        let cr = khoang(y);
        if cr.starts_with("bytes 0-") {
            TraLoi::json(503, json!({})) // khối đầu đứt
        } else if cr.starts_with("bytes */") {
            TraLoi::moi(308, "").header("Range", "bytes=0-4194303") // Drive đã nhận 4 MiB
        } else {
            TraLoi::json(200, json!({"id": "moi", "n": y.than.len()}))
        }
    })
    .await;
    let f = dr
        .tai_len_byte(&noi, &json!({"name": "x"}), None, "application/octet-stream", "id")
        .await
        .unwrap();
    assert_eq!(f["id"], "moi");
    assert_eq!(f["n"], tong - 4_194_304);
    let yc = may.da_nhan();
    let cr: Vec<String> = yc.iter().map(khoang).collect();
    assert_eq!(
        cr,
        [
            String::new(),
            format!("bytes 0-{}/{tong}", tong - 1),
            format!("bytes */{tong}"),
            format!("bytes 4194304-{}/{tong}", tong - 1),
        ]
    );
    assert!(yc[0].duong_dan.contains("uploadType=resumable"));
    assert_eq!(yc[0].header("x-upload-content-length"), Some(tong.to_string().as_str()));
    assert_eq!(yc[3].than, noi[4_194_304..]);
}

#[tokio::test]
async fn noi_tiep_phien_het_han_mo_lai_mot_lan() {
    let tong = NGUONG_NOI_TIEP as usize + 10;
    let noi = vec![7u8; tong];
    let (dr, may, _) = drive(|y, i| {
        if y.phuong_thuc == "POST" {
            return TraLoi::json(200, json!({})).header("Location", &format!("http://{}/phien/{i}", y.header("host").unwrap_or("")));
        }
        if y.duong_dan == "/phien/0" {
            TraLoi::json(410, json!({}))
        } else {
            TraLoi::json(200, json!({"id": "moi"}))
        }
    })
    .await;
    let f = dr
        .tai_len_byte(&noi, &json!({"name": "x"}), None, "application/octet-stream", "id")
        .await
        .unwrap();
    assert_eq!(f["id"], "moi");
    let pt: Vec<String> = may.da_nhan().iter().map(|y| y.phuong_thuc.clone()).collect();
    assert_eq!(pt, ["POST", "PUT", "POST", "PUT"]);
    // hết hạn cả hai lần → dừng sau hai phiên
    let (dr, may, _) = drive(|y, i| {
        if y.phuong_thuc == "POST" {
            TraLoi::json(200, json!({})).header("Location", &format!("http://{}/phien/{i}", y.header("host").unwrap_or("")))
        } else {
            TraLoi::json(404, json!({}))
        }
    })
    .await;
    let e = dr
        .tai_len_byte(&noi, &json!({"name": "x"}), None, "application/octet-stream", "id")
        .await
        .err()
        .unwrap();
    assert_eq!(e.to_string(), "Drive liên tục hủy phiên tải lên");
    assert_eq!(may.da_nhan().len(), 4);
}

#[tokio::test]
async fn thay_noi_dung_sheet_la_patch_multipart() {
    let (dr, may, _) = drive(|_, _| TraLoi::json(200, json!({"id": "s1"}))).await;
    let f = dr
        .tai_len_byte(
            b"PK..",
            &json!({"properties": {"banin_sha256": "d"}}),
            Some("s1"),
            "application/x",
            "id",
        )
        .await
        .unwrap();
    assert_eq!(f["id"], "s1");
    let y = &may.da_nhan()[0];
    assert_eq!(y.phuong_thuc, "PATCH");
    assert!(
        y.duong_dan.starts_with("/upload/drive/v3/files/s1?uploadType=multipart"),
        "{}",
        y.duong_dan
    );
    let ct = y.header("content-type").unwrap();
    let ranh = ct.strip_prefix("multipart/related; boundary=").unwrap();
    let than = String::from_utf8_lossy(&y.than);
    assert!(than.starts_with(&format!("--{ranh}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n")));
    assert!(than.ends_with(&format!("\r\n--{ranh}\r\nContent-Type: application/x\r\n\r\nPK..\r\n--{ranh}--")));
    // 409 khi THAY nội dung (có file_id) không đổi thành files.get
    let (dr, may, _) = drive(|_, _| TraLoi::json(409, loi("conflict"))).await;
    let e = dr
        .tai_len_byte(b"x", &json!({"id": "s1"}), Some("s1"), "application/x", "id")
        .await
        .err()
        .unwrap();
    assert_eq!(e.ten(), "StoreHttpError");
    assert_eq!(may.da_nhan().len(), 1);
}
