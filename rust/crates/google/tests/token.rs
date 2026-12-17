//! `TokenTep` + `Https::gui_token` trên máy chủ giả (như google-auth `Credentials` + `AuthorizedSession`).

#![allow(clippy::unwrap_used, clippy::panic)] // hàm phụ của test nằm ngoài #[test]

mod chung;

use std::sync::Arc;
use std::time::Duration;

use chrono::{TimeDelta, Utc};
use chung::{MayGia, TraLoi, chay, ngu_ghi};
use google::{KieuMang, Loi, LoiToken, NguonToken, ThuLai, TokenTep, YeuCau};
use serde_json::{Value, json};

const PHAM_VI: &[&str] = &["https://www.googleapis.com/auth/drive.file"];

fn han(giay: i64) -> String {
    (Utc::now() + TimeDelta::seconds(giay)).format("%Y-%m-%dT%H:%M:%S%.6fZ").to_string()
}

fn info(token: Option<&str>, expiry: Option<String>) -> Value {
    let mut v = json!({
        "client_id": "cid.apps.googleusercontent.com",
        "client_secret": "bi-mat",
        "refresh_token": "rt-1",
        "token_uri": "https://bi-bo-qua.example/token",
        "scopes": ["khac"],
    });
    if let Some(t) = token {
        v["token"] = json!(t);
    }
    if let Some(e) = expiry {
        v["expiry"] = json!(e);
    }
    v
}

fn token_tep(may: &MayGia, v: &Value) -> (TokenTep, std::sync::Arc<std::sync::Mutex<Vec<Duration>>>) {
    let (ngu, ghi) = ngu_ghi();
    (TokenTep::tu_json(v, PHAM_VI, may.https()).unwrap().voi_ngu(ngu), ghi)
}

/// Máy giả: `/token` trả lần lượt theo `lam_moi(thứ tự lượt làm mới)`, `/drive/v3/about` trả 200 khi đúng token `at-<n>` mới nhất
/// hay `ok_token`, còn lại 401.
async fn may_google(
    lam_moi: impl Fn(usize) -> TraLoi + Send + Sync + 'static,
    api: impl Fn(&str, usize) -> TraLoi + Send + Sync + 'static,
) -> MayGia {
    let dem = std::sync::Mutex::new((0usize, 0usize));
    chay(move |y, _| {
        let mut d = dem.lock().unwrap();
        if y.duong_dan == "/token" {
            d.0 += 1;
            lam_moi(d.0 - 1)
        } else {
            d.1 += 1;
            api(y.header("authorization").unwrap_or(""), d.1 - 1)
        }
    })
    .await
}

fn tra_token(n: usize) -> TraLoi {
    TraLoi::json(
        200,
        json!({"access_token": format!("at-{n}"), "expires_in": 3599, "scope": PHAM_VI[0], "token_type": "Bearer"}),
    )
}

#[tokio::test]
async fn token_con_han_thi_dung_luon() {
    let may = may_google(tra_token, |auth, _| {
        if auth == "Bearer cu" {
            TraLoi::moi(200, "{}")
        } else {
            TraLoi::moi(401, "")
        }
    })
    .await;
    let (t, _) = token_tep(&may, &info(Some("cu"), Some(han(3600))));
    let h = may.https();
    let p = h.gui_token(&t, YeuCau::get(format!("{}/drive/v3/about", may.goc))).await.unwrap();
    assert_eq!(p.ma, 200);
    assert_eq!(may.so_lan("/token"), 0);
}

#[tokio::test]
async fn token_het_han_thi_lam_moi_truoc() {
    let may = may_google(tra_token, |auth, _| {
        if auth == "Bearer at-0" {
            TraLoi::moi(200, "{}")
        } else {
            TraLoi::moi(401, "")
        }
    })
    .await;
    // còn 3 phút: dưới ngưỡng 3 phút 45 giây của google-auth → coi như hết hạn
    let (t, _) = token_tep(&may, &info(Some("cu"), Some(han(180))));
    let h = may.https();
    let p = h.gui_token(&t, YeuCau::get(format!("{}/drive/v3/about", may.goc))).await.unwrap();
    assert_eq!(p.ma, 200);
    let ds = may.da_nhan();
    assert_eq!(ds.len(), 2);
    let lm = &ds[0];
    assert_eq!(lm.duong_dan, "/token");
    assert_eq!(lm.phuong_thuc, "POST");
    assert_eq!(lm.header("content-type"), Some("application/x-www-form-urlencoded"));
    let form = lm.form();
    let mong: Vec<(String, String)> = [
        ("grant_type", "refresh_token"),
        ("client_id", "cid.apps.googleusercontent.com"),
        ("client_secret", "bi-mat"),
        ("refresh_token", "rt-1"),
        ("scope", PHAM_VI[0]),
    ]
    .iter()
    .map(|(a, b)| (a.to_string(), b.to_string()))
    .collect();
    assert_eq!(form, mong);
    // token mới còn hạn: lượt sau không làm mới
    h.gui_token(&t, YeuCau::get(format!("{}/drive/v3/about", may.goc))).await.unwrap();
    assert_eq!(may.so_lan("/token"), 1);
}

#[tokio::test]
async fn khong_co_expiry_hay_token_thi_lam_moi() {
    for v in [
        info(Some("cu"), None),
        info(None, Some(han(3600))),
        info(Some("cu"), Some(String::new())),
    ] {
        let may = may_google(tra_token, |_, _| TraLoi::moi(200, "")).await;
        let (t, _) = token_tep(&may, &v);
        assert_eq!(t.token(None).await.unwrap(), "at-0");
        assert_eq!(may.so_lan("/token"), 1);
    }
}

#[tokio::test]
async fn pham_vi_rong_thi_lay_scopes_cua_file() {
    let may = may_google(tra_token, |_, _| TraLoi::moi(200, "")).await;
    let t = TokenTep::tu_json(&info(None, None), &[], may.https()).unwrap();
    t.token(None).await.unwrap();
    let form = may.da_nhan()[0].form();
    assert!(form.contains(&("scope".to_string(), "khac".to_string())), "{form:?}");
}

#[tokio::test]
async fn loi_401_thi_lam_moi_roi_gui_lai() {
    let may = may_google(tra_token, |auth, _| {
        if auth == "Bearer at-0" {
            TraLoi::moi(200, "ok")
        } else {
            TraLoi::moi(401, "")
        }
    })
    .await;
    let (t, _) = token_tep(&may, &info(Some("cu"), Some(han(3600))));
    let h = may.https();
    let p = h.gui_token(&t, YeuCau::get(format!("{}/drive/v3/about", may.goc))).await.unwrap();
    assert_eq!(p.chu(), "ok");
    let duong: Vec<String> = may.da_nhan().into_iter().map(|y| y.duong_dan).collect();
    assert_eq!(duong, ["/drive/v3/about", "/token", "/drive/v3/about"]);
}

#[tokio::test]
async fn loi_401_mai_thi_gui_lai_toi_da_2_lan() {
    let may = may_google(tra_token, |_, _| TraLoi::moi(401, "không")).await;
    let (t, _) = token_tep(&may, &info(Some("cu"), Some(han(3600))));
    let h = may.https();
    let p = h.gui_token(&t, YeuCau::get(format!("{}/drive/v3/about", may.goc))).await.unwrap();
    assert_eq!(p.ma, 401);
    assert_eq!(may.so_lan("/drive/v3/about"), 3);
    assert_eq!(may.so_lan("/token"), 2);
    let auth: Vec<String> = may
        .da_nhan()
        .iter()
        .filter(|y| y.duong_dan != "/token")
        .map(|y| y.header("authorization").unwrap().to_string())
        .collect();
    assert_eq!(auth, ["Bearer cu", "Bearer at-0", "Bearer at-1"]);
}

#[tokio::test]
async fn lam_moi_5xx_thu_lai_3_lan() {
    let may = may_google(
        |i| if i < 2 { TraLoi::moi(503, "bận") } else { tra_token(i) },
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, ghi) = token_tep(&may, &info(None, None));
    assert_eq!(t.token(None).await.unwrap(), "at-2");
    let cho: Vec<f64> = ghi.lock().unwrap().iter().map(Duration::as_secs_f64).collect();
    assert_eq!(cho.len(), 2);
    assert!((0.9..=1.1).contains(&cho[0]), "{cho:?}");
    assert!((1.8..=2.2).contains(&cho[1]), "{cho:?}");
}

#[tokio::test]
async fn lam_moi_het_3_lan_thi_bao_thu_lai_duoc() {
    let may = may_google(
        |_| TraLoi::json(500, json!({"error": "internal_failure"})),
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, ghi) = token_tep(&may, &info(None, None));
    match t.token(None).await {
        Err(Loi::Token(LoiToken {
            thong_bao,
            thu_lai_duoc: true,
        })) => assert_eq!(thong_bao, "internal_failure: None"),
        khac => panic!("{khac:?}"),
    }
    assert_eq!(may.so_lan("/token"), 3);
    assert_eq!(ghi.lock().unwrap().len(), 2);
}

#[tokio::test]
async fn lam_moi_invalid_grant_khong_thu_lai() {
    let may = may_google(
        |_| {
            TraLoi::json(
                400,
                json!({"error": "invalid_grant", "error_description": "Token has been expired or revoked."}),
            )
        },
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, _) = token_tep(&may, &info(None, None));
    match t.token(None).await {
        Err(Loi::Token(LoiToken {
            thong_bao,
            thu_lai_duoc: false,
        })) => {
            assert_eq!(thong_bao, "invalid_grant: Token has been expired or revoked.")
        }
        khac => panic!("{khac:?}"),
    }
    assert_eq!(may.so_lan("/token"), 1);
}

#[tokio::test]
async fn lam_moi_thieu_access_token() {
    let may = may_google(|_| TraLoi::json(200, json!({"expires_in": 10})), |_, _| TraLoi::moi(200, "")).await;
    let (t, _) = token_tep(&may, &info(None, None));
    match t.token(None).await {
        Err(Loi::Token(LoiToken { thong_bao, .. })) => assert_eq!(thong_bao, "No access token in response."),
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn refresh_token_moi_thay_cai_cu() {
    let may = may_google(
        |i| {
            TraLoi::json(
                200,
                json!({"access_token": format!("at-{i}"), "expires_in": "3599", "refresh_token": "rt-2"}),
            )
        },
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, _) = token_tep(&may, &info(None, None));
    t.token(None).await.unwrap();
    assert_eq!(t.token(Some("at-0")).await.unwrap(), "at-1");
    let rt: Vec<String> = may
        .da_nhan()
        .iter()
        .map(|y| y.form().into_iter().find(|(k, _)| k == "refresh_token").unwrap().1)
        .collect();
    assert_eq!(rt, ["rt-1", "rt-2"]);
}

#[tokio::test]
async fn mat_mang_luc_lam_moi_la_loi_mang_de_thu_lai_ca_luot() {
    let goc = chung::cong_dong().await;
    let h = google::Https::moi(google::CauHinh {
        goc: google::Goc::mot_cho(&goc),
        ..Default::default()
    })
    .unwrap();
    let t = TokenTep::tu_json(&info(None, None), PHAM_VI, h.clone()).unwrap();
    assert!(matches!(
        t.token(None).await,
        Err(Loi::Mang {
            kieu: KieuMang::ConnectionError,
            ..
        })
    ));
    // ThuLai thử lại lỗi mạng của bước làm mới, nhưng không thử lại lỗi token
    let (ngu, ghi) = ngu_ghi();
    let tl = ThuLai {
        so_lan: 2,
        ngu,
        ..ThuLai::default()
    };
    let url = format!("{goc}/drive/v3/about");
    assert!(matches!(
        tl.chay(&[200], || h.gui_token(&t, YeuCau::get(&url))).await,
        Err(Loi::HetLanThu { so_lan: 2, .. })
    ));
    assert_eq!(ghi.lock().unwrap().len(), 2);
}

#[tokio::test]
async fn loi_token_khong_thu_lai_trong_thu_lai() {
    let may = may_google(
        |_| TraLoi::json(400, json!({"error": "invalid_grant"})),
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, _) = token_tep(&may, &info(None, None));
    let h = may.https();
    let (ngu, ghi) = ngu_ghi();
    let tl = ThuLai { ngu, ..ThuLai::default() };
    let url = format!("{}/drive/v3/about", may.goc);
    assert!(matches!(
        tl.chay(&[200], || h.gui_token(&t, YeuCau::get(&url))).await,
        Err(Loi::Token(_))
    ));
    assert!(ghi.lock().unwrap().is_empty());
}

#[tokio::test]
async fn file_token_thieu_truong_hay_sai_dang() {
    let may = may_google(tra_token, |_, _| TraLoi::moi(200, "")).await;
    let h = may.https();
    match TokenTep::tu_json(&json!({"client_id": "a"}), PHAM_VI, h.clone()) {
        Err(Loi::Json(s)) => {
            assert_eq!(
                s,
                "Authorized user info was not in the expected format, missing fields client_secret, refresh_token."
            )
        }
        khac => panic!("{:?}", khac.err()),
    }
    assert!(matches!(TokenTep::tu_json(&json!([1]), PHAM_VI, h.clone()), Err(Loi::Json(_))));
    let mut v = info(None, None);
    v["expiry"] = json!("ngày mai");
    assert!(matches!(TokenTep::tu_json(&v, PHAM_VI, h.clone()), Err(Loi::Json(_))));

    let thu_muc = std::env::temp_dir().join(format!("google-token-{}", std::process::id()));
    std::fs::create_dir_all(&thu_muc).unwrap();
    let tep = thu_muc.join("token.json");
    std::fs::write(&tep, info(Some("cu"), Some(han(3600))).to_string()).unwrap();
    let t = TokenTep::doc(&tep, PHAM_VI, h.clone()).unwrap();
    assert_eq!(t.token(None).await.unwrap(), "cu");
    std::fs::write(&tep, "{hỏng").unwrap();
    assert!(matches!(TokenTep::doc(&tep, PHAM_VI, h.clone()), Err(Loi::Json(_))));
    assert!(matches!(TokenTep::doc(&thu_muc.join("khong-co.json"), PHAM_VI, h), Err(Loi::Io(_))));
    std::fs::remove_dir_all(&thu_muc).unwrap();
}

// ---- Kiểm chéo PR #737 ----

#[tokio::test]
async fn nhieu_luot_401_cung_luc_chi_lam_moi_mot_lan() {
    // token "cu" bị thu hồi phía Google: 6 lượt Drive cùng nhận 401 thì chỉ một lượt làm mới, các lượt kia dùng token vừa có
    let may = may_google(tra_token, |auth, _| {
        if auth == "Bearer at-0" {
            TraLoi::moi(200, "ok").cho(Duration::from_millis(20))
        } else {
            TraLoi::moi(401, "").cho(Duration::from_millis(50))
        }
    })
    .await;
    let (t, _) = token_tep(&may, &info(Some("cu"), Some(han(3600))));
    let t = std::sync::Arc::new(t);
    let h = may.https();
    let url = format!("{}/drive/v3/about", may.goc);
    let mut viec = Vec::new();
    for _ in 0..6 {
        let (t, h, url) = (Arc::clone(&t), h.clone(), url.clone());
        viec.push(tokio::spawn(async move { h.gui_token(&*t, YeuCau::get(url)).await.unwrap().ma }));
    }
    for v in viec {
        assert_eq!(v.await.unwrap(), 200);
    }
    assert_eq!(may.so_lan("/token"), 1);
}

#[tokio::test]
async fn nhieu_luot_token_het_han_cung_luc_chi_lam_moi_mot_lan() {
    let may = may_google(|i| tra_token(i).cho(Duration::from_millis(50)), |_, _| TraLoi::moi(200, "")).await;
    let (t, _) = token_tep(&may, &info(None, None));
    let t = std::sync::Arc::new(t);
    let mut viec = Vec::new();
    for _ in 0..6 {
        let t = Arc::clone(&t);
        viec.push(tokio::spawn(async move { t.token(None).await.unwrap() }));
    }
    for v in viec {
        assert_eq!(v.await.unwrap(), "at-0");
    }
    assert_eq!(may.so_lan("/token"), 1);
}

#[tokio::test]
async fn expires_in_khong_lo_khong_hoang() {
    // expires_in là dữ liệu từ mạng: số quá lớn không được làm tràn DateTime / TimeDelta (panic)
    for gia_tri in [json!(1e300), json!("9223372036854775807"), json!(-1e300), json!(i64::MAX)] {
        let g = gia_tri.clone();
        let may = may_google(
            move |_| TraLoi::json(200, json!({"access_token": "at", "expires_in": g.clone()})),
            |_, _| TraLoi::moi(200, ""),
        )
        .await;
        let (t, _) = token_tep(&may, &info(None, None));
        assert!(matches!(t.token(None).await, Err(Loi::Json(_))), "{gia_tri}");
    }
}

#[tokio::test]
async fn loi_lam_moi_khong_lo_bi_mat() {
    let may = may_google(
        |_| TraLoi::json(400, json!({"error": "invalid_grant", "error_description": "Bad Request"})),
        |_, _| TraLoi::moi(200, ""),
    )
    .await;
    let (t, _) = token_tep(&may, &info(Some("at-bi-mat"), None));
    let e = t.token(None).await.unwrap_err();
    for chu in [format!("{e}"), format!("{e:?}")] {
        for bi_mat in ["bi-mat", "rt-1", "at-bi-mat"] {
            assert!(!chu.contains(bi_mat), "{chu}");
        }
    }
    // mất mạng lúc làm mới: câu lỗi có URL nhưng không có thân form
    let goc = chung::cong_dong().await;
    let h = google::Https::moi(google::CauHinh {
        goc: google::Goc::mot_cho(&goc),
        ..Default::default()
    })
    .unwrap();
    let t = TokenTep::tu_json(&info(None, None), PHAM_VI, h).unwrap();
    let e = t.token(None).await.unwrap_err();
    for chu in [format!("{e}"), format!("{e:?}")] {
        assert!(!chu.contains("bi-mat") && !chu.contains("rt-1"), "{chu}");
    }
}
