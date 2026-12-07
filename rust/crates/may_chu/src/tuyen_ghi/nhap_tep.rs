//! PUT /api/v1/nhap/tep/{sha256} (routers/nhap.tai_tep): thân = nội dung một tệp (tới 300 MB) → kho tệp. Như bản Python: xác thực + chỉ
//! quản trị viên → kho chưa đặt 503 → sha256 sai dạng 422 → commit (`nha(phien)`: không giữ kết nối CSDL trong lúc nhận thân) → nhận
//! thân, băm, ghi vào tên tạm `tmp….tam` cùng thư mục (quyền 0600) rồi đổi tên như `KhoTep.nhan`; băm lệch → 422 `sai_sha256`, không để
//! lại gì; đã có sẵn thì vẫn đọc hết thân rồi bỏ. Khác bản Python một chỗ: thân đi thẳng xuống đĩa theo từng khúc, không gom vào bộ nhớ.
//!
//! Nhường Python (trước khi đọc thân, thân chuyển nguyên): không có `Authorization` / `Content-Length` (trần của `bao_mat` khác), thân quá
//! 300 MB (`bao_mat` trả 413), `Transfer-Encoding`, mã có `/` (FastAPI không khớp tuyến), kho tệp là đường dẫn tương đối, lỗi CSDL / quá
//! giờ trước commit.

use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::pin::Pin;

use axum::body::Body;
use http_body::Body as _;
use hyper::header;
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use serde::Serialize;
use sha2::{Digest, Sha256};

use super::{loi_500, ngau_nhien};
use crate::loi_api::{Kq, Loi, api};
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};

/// Tên trong file công tắc / BANG.
pub const TEN: &str = "PUT /api/v1/nhap/tep/{ma}";
/// routers/nhap.CO_TEP_TOI_DA = bao_mat.TRAN_THAN
const CO_TEP_TOI_DA: u64 = 300 * 1024 * 1024;

/// Phần trước commit: Ok(thư mục kho) — đi tiếp; Err(trả lời) — trả ngay; None — nhường Python.
async fn truoc(app: &UngDung, dau: &Parts, sha: &str) -> Option<Result<PathBuf, Response<Body>>> {
    let kq = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = crate::csdl::bat_dau(&app.be, &app.so_do).await?;
        let kq = kiem(app, dau, sha, &mut gd).await;
        match kq {
            Ok(goc) => match gd.commit().await {
                Ok(()) => Ok(Ok(goc)),
                Err(_) => Ok(Err(())),
            },
            Err(e) => {
                let _ = gd.rollback().await;
                Err(e)
            }
        }
    })
    .await;
    let ly_do = match kq {
        Ok(Ok(Ok(goc))) => return Some(Ok(goc)),
        Ok(Ok(Err(()))) => return Some(Err(loi_500(app, dau, TEN, "commit hỏng"))),
        Ok(Err(Loi::Api { status, than })) => {
            return Some(Err(tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes())));
        }
        Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
        Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", crate::loi_api::loai_csdl(&e)),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{TEN} nhường Python: {ly_do}");
    None
}

async fn kiem(app: &UngDung, dau: &Parts, sha: &str, kn: &mut sqlx::PgConnection) -> Kq<PathBuf> {
    // tuyến nằm trong TUYEN_CUA_THO của bản Python: khóa máy thợ tải kết quả lên được (việc OCR, thẻ đã làm rõ của việc anh_don)
    let (ai, _, _) = xac_thuc::vao_ghi(app, dau, kn, true).await?;
    ai.chi_admin()?;
    let goc = match &app.cau_hinh.kho_tep {
        None => {
            return Err(api(
                StatusCode::SERVICE_UNAVAILABLE,
                "chua_co_kho_tep",
                "Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — đặt TRUNG_TAM_KHO_TEP.",
                None,
            ));
        }
        Some(p) if p.is_relative() => return Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => p.clone(),
    };
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "sha256 sai dạng.",
            Some(("truong", "sha256".into())),
        ));
    }
    Ok(goc)
}

/// Hàm của dòng BANG: không bao giờ chạy — `mod.rs::xu_ly` chuyển tuyến này sang [`xu_ly`] trước khi đọc thân.
pub async fn khong_dung(_: &mut super::Ghi<'_>) -> Kq<super::TraLoi> {
    Err(Loi::Nhuong("tuyến nhận tệp chạy ở nhap_tep::xu_ly"))
}

/// Yêu cầu đã khớp tuyến và tuyến đang bật (`mod.rs::xu_ly`).
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, sha: &str) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|v| v.parse::<u64>().ok());
    let ly_do = if !crate::xac_thuc::co_phien(&dau.headers) {
        Some("không có Authorization / cookie phiên")
    } else if dau.headers.contains_key(header::TRANSFER_ENCODING) {
        Some("Transfer-Encoding")
    } else if dai.is_none_or(|d| d > CO_TEP_TOI_DA) {
        Some("không có Content-Length hay quá 300 MB")
    } else if sha.contains('/') {
        Some("mã có /")
    } else {
        None
    };
    if let Some(vi) = ly_do {
        ghi!("{TEN} nhường Python: {vi}");
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    }
    let goc = match truoc(app, &dau, sha).await {
        None => return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await,
        Some(Err(tl)) => return tl,
        Some(Ok(goc)) => goc,
    };
    match nhan(&goc, sha, than).await {
        Ok(Nhan::Xong { co, moi }) => {
            #[derive(Serialize)]
            struct Ra<'a> {
                sha256: &'a str,
                co: u64,
                moi: bool,
            }
            match serde_json::to_vec(&Ra { sha256: sha, co, moi }) {
                Ok(b) => tra_loi::cua_tuyen(app, &dau, StatusCode::OK, b),
                Err(_) => loi_500(app, &dau, TEN, "không viết được JSON"),
            }
        }
        Ok(Nhan::SaiBam) => {
            let than = serde_json::json!({"loi": "Nội dung tệp không khớp sha256 — tải lại tệp này.", "ma": "sai_sha256"});
            tra_loi::cua_tuyen(app, &dau, StatusCode::UNPROCESSABLE_ENTITY, than.to_string().into_bytes())
        }
        Ok(Nhan::Ngat) => tra_loi::loi(app, &dau.headers, StatusCode::BAD_REQUEST, "du_lieu_sai", "Yêu cầu không hợp lệ."),
        Err(vi) => loi_500(app, &dau, TEN, vi),
    }
}

pub(super) enum Nhan {
    Xong {
        co: u64,
        moi: bool,
    },
    SaiBam,
    /// Phía gửi ngắt giữa chừng: không ghi gì.
    Ngat,
}

/// Tên tạm đang ghi — bỏ khi không đổi tên được thành tệp thật (lỗi, ngắt, băm lệch).
struct Tam(Option<PathBuf>);

impl Drop for Tam {
    fn drop(&mut self) {
        if let Some(p) = self.0.take() {
            let _ = fs::remove_file(p);
        }
    }
}

/// KhoTep.nhan theo từng khúc của thân.
pub(super) async fn nhan(goc: &Path, sha: &str, mut than: Body) -> Result<Nhan, &'static str> {
    const LOI_GHI: &str = "không ghi được vào kho tệp";
    let dich = super::kho::duong(goc, sha).map_err(|_| "sha256 không hợp lệ")?;
    let thu_muc = dich.parent().ok_or(LOI_GHI)?.to_path_buf();
    let ten_tam = format!(
        "tmp{}.tam",
        ngau_nhien::<6>()
            .map_err(|_| LOI_GHI)?
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>()
    );
    let tam_p = thu_muc.join(ten_tam);
    let (da_co, mut tep) = tokio::task::block_in_place(|| -> std::io::Result<(bool, File)> {
        let da_co = dich.is_file();
        fs::create_dir_all(&thu_muc)?;
        let mut mo = OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        Ok((da_co, mo.open(&tam_p)?))
    })
    .map_err(|_| LOI_GHI)?;
    let mut tam = Tam(Some(tam_p.clone()));
    let mut bam = Sha256::new();
    let mut co: u64 = 0;
    while let Some(khuc) = std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
        let Ok(f) = khuc else { return Ok(Nhan::Ngat) };
        if let Some(b) = f.data_ref() {
            bam.update(b);
            co += b.len() as u64;
            if !da_co {
                tokio::task::block_in_place(|| tep.write_all(b)).map_err(|_| LOI_GHI)?;
            }
        }
    }
    tokio::task::block_in_place(|| tep.flush()).map_err(|_| LOI_GHI)?;
    drop(tep);
    if bam.finalize().iter().map(|x| format!("{x:02x}")).collect::<String>() != sha {
        return Ok(Nhan::SaiBam);
    }
    if da_co {
        return Ok(Nhan::Xong { co, moi: false });
    }
    tokio::task::block_in_place(|| fs::rename(&tam_p, &dich)).map_err(|_| LOI_GHI)?;
    tam.0 = None;
    Ok(Nhan::Xong { co, moi: true })
}

#[cfg(test)]
mod test {
    use super::*;

    #[tokio::test(flavor = "multi_thread")]
    async fn nhan_theo_khuc_kiem_bam() {
        use futures_util::stream;
        let goc = std::env::temp_dir().join(format!("banin_nhap_tep_{}", std::process::id()));
        let noi_dung = b"tep thu nhap".to_vec();
        let sha = crate::ban_web::bam_hex(&noi_dung);
        let khuc = |b: &[u8]| -> Vec<Result<axum::body::Bytes, std::io::Error>> {
            b.chunks(3).map(|c| Ok(axum::body::Bytes::copy_from_slice(c))).collect()
        };
        let lan = |b: Vec<u8>| Body::from_stream(stream::iter(khuc(&b)));
        assert!(matches!(nhan(&goc, &sha, lan(b"khac".to_vec())).await, Ok(Nhan::SaiBam)));
        assert!(matches!(
            nhan(&goc, &sha, lan(noi_dung.clone())).await,
            Ok(Nhan::Xong { co: 12, moi: true })
        ));
        assert!(matches!(
            nhan(&goc, &sha, lan(noi_dung.clone())).await,
            Ok(Nhan::Xong { co: 12, moi: false })
        ));
        let p = goc.join(&sha[..2]).join(&sha[2..4]);
        assert_eq!(fs::read(p.join(&sha)).unwrap(), noi_dung);
        assert_eq!(fs::read_dir(&p).unwrap().count(), 1, "không còn tên tạm");
        let _ = fs::remove_dir_all(&goc);
    }
}

