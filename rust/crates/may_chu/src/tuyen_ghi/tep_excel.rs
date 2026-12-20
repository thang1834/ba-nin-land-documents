//! PUT /api/v1/dia-ban/{id}/tep-excel?ten= (routers/tho.tai_len_excel): trang Chạy bước Excel đưa một file TDP lên cây tệp
//! `dau_vao/excel/<ten>` của địa bàn (đầu vào Bước 1 trên máy chủ). Như bản Python, ba bước: (1) giao dịch xác thực + địa bàn (404) + quyền
//! sửa (403) + tên file (422) → commit (`nha(phien)`: không giữ kết nối CSDL trong lúc nhận thân); (2) nhận thân theo khúc ra tệp tạm
//! (≤ 60 MB, rỗng → 422, #1029 — không gom cả thân vào RAM), băm sha256, ghi vào kho tệp (kho::nhan_tu_tep); (3) giao dịch mới: kiểm quyền lại, `tep_dia_ban.ghi`, nhật ký `tai_len`.
//!
//! Nhường Python (trước khi đọc thân, thân chuyển nguyên): không có `Authorization` / `Content-Length`, thân quá 60 MB (bản Python trả 413
//! sau khi kiểm quyền và tên), `Transfer-Encoding`, tham số `ten` thiếu / lặp, chưa đặt kho tệp (bản Python trả 503 sau khi nhận thân) hay
//! kho là đường dẫn tương đối, lỗi CSDL / quá giờ ở bước (1).

use std::sync::LazyLock;

use axum::body::Body;
use http_body::Body as _;
use hyper::header;
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use regex::Regex;
use serde::Serialize;
use sha2::{Digest, Sha256};

use super::nhap::{self, Kq3};
use super::kho;
use super::{Ghi, dat_ngu_canh, loi_500};
use crate::loi_api::{Kq, Loi, api};
use crate::xac_thuc::Ai;
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};

/// Tên trong file công tắc / BANG.
pub const TEN: &str = "PUT /api/v1/dia-ban/{id}/tep-excel";
/// tho.CO_EXCEL_TOI_DA
const CO_EXCEL_TOI_DA: u64 = 60 * 1024 * 1024;

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static TEP_EXCEL: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r#"(?i)^[^/\\:*?"<>|\x00-\x1f]{1,200}\.(xlsx|xlsm|xls)$"#).expect("mẫu viết sẵn"));

/// Hàm của dòng BANG: không bao giờ chạy — `mod.rs::xu_ly` chuyển tuyến này sang [`xu_ly`] trước khi đọc thân.
pub async fn khong_dung(_: &mut Ghi<'_>) -> Kq<super::TraLoi> {
    Err(Loi::Nhuong("tuyến nhận tệp chạy ở tep_excel::xu_ly"))
}

/// `ten.strip()` hợp lệ cho cây tệp (TEP_EXCEL fullmatch, không bắt đầu bằng `.`).
fn ten_dung(ten: &str) -> bool {
    TEP_EXCEL.is_match(ten) && !ten.starts_with('.')
}

fn chep(ai: &Ai) -> Ai {
    Ai {
        nguoi_id: ai.nguoi_id,
        email: ai.email.clone(),
        ho_ten: ai.ho_ten.clone(),
        vai: ai.vai.clone(),
        nguoi_phien_ban: ai.nguoi_phien_ban,
        thiet_bi_id: ai.thiet_bi_id,
    }
}

/// Bước (1) trong một giao dịch: xác thực, địa bàn, quyền sửa, tên file → (người gọi, id phiên).
async fn kiem(app: &UngDung, dau: &Parts, db: i64, ten: &str, kn: &mut sqlx::PgConnection) -> Kq<(Ai, i64)> {
    let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, &mut *kn, false).await?;
    let ai2 = chep(&ai);
    let mut g = Ghi {
        app,
        dau,
        than: &[],
        so: vec![db],
        ma: None,
        kn,
        ai,
        phien_id,
        tho,
    };
    nhap::dia_ban(&mut g, db).await?;
    g.kiem_quyen(db, true).await?;
    if !ten_dung(ten) {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Chỉ nhận file Excel (.xlsx, .xlsm, .xls); tên file không chứa / \\ : * ? \" < > |.",
            Some(("truong", "ten".into())),
        ));
    }
    Ok((ai2, phien_id))
}

/// Bước (3): `_ghi_excel` trong giao dịch mới → thân trả lời.
#[allow(clippy::too_many_arguments)]
async fn ghi_excel(app: &UngDung, dau: &Parts, db: i64, ai: Ai, phien_id: i64, duong: &str, sha: &str, co: u64) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Sau<'a> {
        sha256: &'a str,
        #[serde(flatten)]
        kq: &'a Kq3,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        duong: &'a str,
        sha256: &'a str,
        co: u64,
        #[serde(flatten)]
        kq: &'a Kq3,
    }
    let co_i = i64::try_from(co).map_err(|_| Loi::Nhuong("cỡ tệp"))?;
    let mut gd = app.be.begin().await?;
    dat_ngu_canh(&mut gd, &ai, "tay").await?;
    let mut g = Ghi {
        app,
        dau,
        than: &[],
        so: vec![db],
        ma: None,
        kn: &mut gd,
        ai,
        phien_id,
        tho: false,
    };
    g.kiem_quyen(db, true).await?;
    let kq = nhap::ghi_cay(&mut g, db, &[(duong, sha, co_i)], None).await?;
    let sau = serde_json::to_string(&Sau { sha256: sha, kq: &kq }).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    g.nhat_ky_v("tai_len", "tep_dia_ban", Some(duong.to_string()), None, Some(sau), Some(db))
        .await?;
    let than = serde_json::to_vec(&Ra {
        duong,
        sha256: sha,
        co,
        kq: &kq,
    })
    .map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    gd.commit().await?;
    Ok(than)
}

/// Yêu cầu đã khớp tuyến và tuyến đang bật (`mod.rs::xu_ly`).
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, db: Option<i64>) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|v| v.parse::<u64>().ok());
    let mut ten_q = form_urlencoded::parse(dau.uri.query().unwrap_or_default().as_bytes()).filter(|(k, _)| k == "ten");
    let ten = ten_q.next().map(|(_, v)| v.into_owned());
    let lap = ten_q.next().is_some();
    let goc = match &app.cau_hinh.kho_tep {
        Some(p) if !p.is_relative() => Some(p.clone()),
        _ => None,
    };
    let ly_do = if db.is_none() {
        Some("thiếu id địa bàn")
    } else if !crate::xac_thuc::co_phien(&dau.headers) {
        Some("không có Authorization / cookie phiên")
    } else if dau.headers.contains_key(header::TRANSFER_ENCODING) {
        Some("Transfer-Encoding")
    } else if dai.is_none_or(|d| d > CO_EXCEL_TOI_DA) {
        Some("không có Content-Length hay quá 60 MB")
    } else if ten.is_none() || lap {
        Some("tham số ten thiếu hay lặp")
    } else if goc.is_none() {
        Some("chưa đặt kho tệp hay kho là đường dẫn tương đối")
    } else {
        None
    };
    let (Some(db), Some(ten), Some(goc), None) = (db, ten, goc, ly_do) else {
        ghi!("{TEN} nhường Python: {}", ly_do.unwrap_or_default());
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    };
    let ten = loi::py::cat(&ten).to_string();
    // bước (1)
    let kq = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = app.be.begin().await?;
        match kiem(app, &dau, db, &ten, &mut gd).await {
            Ok(x) => Ok(gd.commit().await.map(|()| x).map_err(|_| ())),
            Err(e) => {
                let _ = gd.rollback().await;
                Err(e)
            }
        }
    })
    .await;
    let (ai, phien_id) = match kq {
        Ok(Ok(Ok(x))) => x,
        Ok(Ok(Err(()))) => return loi_500(app, &dau, TEN, "commit hỏng"),
        Ok(Err(Loi::Api { status, than: t })) => return tra_loi::cua_tuyen(app, &dau, status, t.to_string().into_bytes()),
        kq => {
            let vi = match kq {
                Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", crate::loi_api::loai_csdl(&e)),
                Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
                _ => "quá giờ".to_string(),
            };
            ghi!("{TEN} nhường Python: {vi}");
            return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
        }
    };
    // bước (2): thân theo khúc ra tệp tạm, đếm byte thực + băm trong lúc nhận (#1029)
    let (tam_p, co, sha) = match nhan_than_excel(app, &dau, than).await {
        Ok(x) => x,
        Err(tl) => return tl,
    };
    if co == 0 {
        let _ = std::fs::remove_file(&tam_p);
        let t = serde_json::json!({"loi": "File rỗng.", "ma": "du_lieu_sai"});
        return tra_loi::cua_tuyen(app, &dau, StatusCode::UNPROCESSABLE_ENTITY, t.to_string().into_bytes());
    }
    let kq_nhan = kho::nhan_tu_tep(&goc, &sha, &tam_p).await;
    let _ = std::fs::remove_file(&tam_p);
    if kq_nhan.is_err() {
        return loi_500(app, &dau, TEN, "không ghi được vào kho tệp");
    }
    // bước (3)
    let duong = format!("dau_vao/excel/{ten}");
    match tokio::time::timeout(HAN_TUYEN, ghi_excel(app, &dau, db, ai, phien_id, &duong, &sha, co)).await {
        Ok(Ok(than)) => tra_loi::cua_tuyen(app, &dau, StatusCode::OK, than),
        Ok(Err(Loi::Api { status, than: t })) => tra_loi::cua_tuyen(app, &dau, status, t.to_string().into_bytes()),
        Ok(Err(e)) => {
            let vi = match &e {
                Loi::Csdl(e) => crate::loi_api::loai_csdl(e),
                _ => "ghi cây tệp".to_string(),
            };
            loi_500(app, &dau, TEN, &vi)
        }
        Err(_) => loi_500(app, &dau, TEN, "quá giờ ghi cây tệp"),
    }
}

/// Nhận thân theo khúc ra tệp tạm → (đường dẫn, số byte, sha256). Vượt trần / ngắt giữa chừng → 400 như `to_bytes` cũ
/// (tuyến chỉ chạy khi Content-Length ≤ trần nên vượt trần thật chỉ do phía gửi gian); lỗi ghi đĩa → 500.
#[allow(clippy::result_large_err)]
async fn nhan_than_excel(app: &UngDung, dau: &Parts, mut than: Body) -> Result<(std::path::PathBuf, u64, String), Response<Body>> {
    let tam_p = std::env::temp_dir().join(format!(
        "banin_excel_{}.tam",
        super::ngau_nhien::<8>()
            .map_err(|_| loi_500(app, dau, TEN, "không tạo được tên tạm"))?
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>()
    ));
    let mut tep = tokio::task::block_in_place(|| {
        let mut mo = std::fs::OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        mo.open(&tam_p)
    })
    .map_err(|_| loi_500(app, dau, TEN, "không ghi được file tạm"))?;
    let mut co: u64 = 0;
    let mut bam = Sha256::new();
    while let Some(khuc) = std::future::poll_fn(|cx| std::pin::Pin::new(&mut than).poll_frame(cx)).await {
        let Ok(f) = khuc else {
            let _ = std::fs::remove_file(&tam_p);
            return Err(tra_loi::loi(
                app,
                &dau.headers,
                StatusCode::BAD_REQUEST,
                "du_lieu_sai",
                "Yêu cầu không hợp lệ.",
            ));
        };
        if let Some(b) = f.data_ref() {
            co += b.len() as u64;
            if co > CO_EXCEL_TOI_DA {
                let _ = std::fs::remove_file(&tam_p);
                return Err(tra_loi::loi(
                    app,
                    &dau.headers,
                    StatusCode::BAD_REQUEST,
                    "du_lieu_sai",
                    "Yêu cầu không hợp lệ.",
                ));
            }
            bam.update(b);
            if tokio::task::block_in_place(|| std::io::Write::write_all(&mut tep, b)).is_err() {
                let _ = std::fs::remove_file(&tam_p);
                return Err(loi_500(app, dau, TEN, "không ghi được file tạm"));
            }
        }
    }
    if tokio::task::block_in_place(|| std::io::Write::flush(&mut tep)).is_err() {
        let _ = std::fs::remove_file(&tam_p);
        return Err(loi_500(app, dau, TEN, "không ghi được file tạm"));
    }
    drop(tep);
    let sha: String = bam.finalize().iter().map(|b| format!("{b:02x}")).collect();
    Ok((tam_p, co, sha))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ten_excel_nhu_python() {
        for t in ["TDP A.xlsx", "a.XLS", "Tờ 1.xlsm", "a..xlsx"] {
            assert!(ten_dung(t), "{t}");
        }
        for t in [
            ".a.xlsx",
            "a.csv",
            "a/b.xlsx",
            "a\\b.xlsx",
            "a:b.xlsx",
            "a.xlsx\n",
            ".xlsx",
            &format!("{}.xlsx", "x".repeat(201)),
        ] {
            assert!(!ten_dung(t), "{t}");
        }
    }
}
