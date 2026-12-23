//! `PUT /api/v1/dia-ban/{id}/ho-so-quet/zip` (routers/tho.tai_len_zip_ho_so_quet): thân = một file .zip (tới 300 MB) → giải nén an toàn
//! (`trung_tam/ho_so_quet.giai_nen_zip` + `scripts/ocr/ingest.check_zip`) vào kho tệp + hồ sơ quét của đơn vị, như Đưa thư mục hồ sơ lên.
//!
//! Như bản Python, theo thứ tự: địa bàn có không (404) → quyền sửa (403) → `loai` phải gcn/ddk (422) → `don_vi` (422) → kho chưa đặt
//! (503) → Content-Length > 300 MB (413) → commit (`nha(phien)`: không giữ kết nối CSDL trong lúc nhận thân) → nhận thân theo khúc ra
//! file tạm (vượt 300 MB giữa chừng → 413; thân rỗng → 422 `File rỗng.`) → giải nén + ghi kho (không giữ giao dịch) → một giao dịch ghi
//! `tep_tai_len` + `ho_so_quet` + nhật ký + sự kiện → trả `{them, thay, giu, bo, don_vi, so_tep, bo_qua, so_bo_qua}`.
//!
//! Khác bản Python: thân đi thẳng xuống đĩa theo từng khúc, không gom vào bộ nhớ; giải nén bằng crate `zip` (tên file không phải UTF-8
//! thì crate đọc mất dấu thay vì giải mã cp437 như `zipfile` của Python — hiếm, chỉ gặp ở ZIP nén từ máy cũ). Đường dẫn có ký tự NUL:
//! bản Rust bỏ vào `bo` (`đường dẫn không hợp lệ`), bản Python để lọt rồi lỗi 500 lúc ghi CSDL.

use std::collections::HashMap;
use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};

use axum::body::Body;
use http_body::Body as _;
use hyper::header;
use hyper::http::request::Parts;
use hyper::{Request, Response, StatusCode};
use serde::Serialize;
use sha2::{Digest, Sha256};
use zip::ZipArchive;

use super::{Ghi, dat_ngu_canh, kho, loi_500, nhap};
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::TruyVan;
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};

/// Tên trong file công tắc / BANG.
pub const TEN: &str = "PUT /api/v1/dia-ban/{id}/ho-so-quet/zip";
/// ho_so_quet.CO_ZIP_TOI_DA = bao_mat.TRAN_THAN
const CO_ZIP_TOI_DA: u64 = 300 * 1024 * 1024;
/// ho_so_quet.CO_TEP_TRONG_ZIP
const CO_TEP_TRONG_ZIP: u64 = 60 * 1024 * 1024;
/// ingest.ZIP_MAX_FILES / ZIP_MAX_TOTAL_BYTES / ZIP_MAX_RATIO (config.py)
const ZIP_TOI_DA_MUC: usize = 5000;
const ZIP_TOI_DA_TONG: u64 = 4 * 1024 * 1024 * 1024;
const ZIP_TOI_DA_TY_LE: f64 = 200.0;
/// ho_so_quet.DUOI_HO_SO
const DUOI_HO_SO: [&str; 6] = [".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff"];

/// Hàm của dòng BANG: không bao giờ chạy — `mod.rs::xu_ly` chuyển tuyến này sang [`xu_ly`] trước khi đọc thân.
pub async fn khong_dung(_: &mut super::Ghi<'_>) -> Kq<super::TraLoi> {
    Err(Loi::Nhuong("tuyến giải nén ZIP chạy ở zip_ho_so_quet::xu_ly"))
}

/// Yêu cầu đã khớp tuyến và tuyến đang bật (`mod.rs::xu_ly`).
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, id: Option<i64>) -> Response<Body> {
    let Some(id) = id else {
        ghi!("{TEN} nhường Python: thiếu id");
        return chuyen_tiep::chuyen(app, yeu_cau).await;
    };
    let (dau, than) = yeu_cau.into_parts();
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|v| v.parse::<u64>().ok());
    // Không có phiên: chỉ nhường Python khi không rõ cỡ thân hoặc thân > 1 MB (trần của bản Python cho yêu cầu chưa đăng
    // nhập — để Python trả 413); thân nhỏ thì bản Rust tự trả 401 như các tuyến ghi khác, không đọc thân trước.
    let ly_do = if !crate::xac_thuc::co_phien(&dau.headers) && (dai.is_none() || dai.is_some_and(|d| d > super::TRAN_THAN as u64)) {
        Some("không có Authorization / cookie phiên và (không có Content-Length hoặc thân > 1 MB)")
    } else if dau.headers.contains_key(header::TRANSFER_ENCODING) {
        Some("Transfer-Encoding")
    } else if dai.is_none() {
        Some("không có Content-Length")
    } else if dai.is_some_and(|d| d > CO_ZIP_TOI_DA) {
        Some("quá 300 MB")
    } else {
        None
    };
    if let Some(vi) = ly_do {
        ghi!("{TEN} nhường Python: {vi}");
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    }
    // Tham số truy vấn: lặp → nhường Python (pydantic tự hiểu); thiếu don_vi → nhường Python (FastAPI trả 422 của nó).
    let tv = TruyVan::cua(&dau);
    let (loai, don_vi, ten) = match (tv.chu("loai"), tv.chu("don_vi"), tv.chu("ten")) {
        (Ok(l), Ok(d), Ok(t)) => (l, d, t),
        _ => {
            ghi!("{TEN} nhường Python: tham số lặp");
            return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
        }
    };
    if don_vi.is_none() {
        ghi!("{TEN} nhường Python: thiếu don_vi");
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    }
    let (loai, don_vi, ten) = (loai.unwrap_or("gcn"), don_vi.unwrap_or_default(), ten.unwrap_or_default());
    // `ten[:200]` như bản Python (chỉ ghi vào nhật ký).
    let ten: String = ten.chars().take(200).collect();
    match truoc(app, &dau, id, loai, don_vi).await {
        None => return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await,
        Some(Err(tl)) => tl,
        Some(Ok(ctx)) => {
            return chay(app, &dau, than, id, loai, &ctx.ten_dv, &ctx.goc, &ten).await;
        }
    }
}

/// Kết quả phần trước commit: thư mục kho + tên đơn vị đã chuẩn hóa.
struct Truoc {
    goc: PathBuf,
    ten_dv: String,
}

/// Phần trước commit: Ok(ctx) — đi tiếp; Err(trả lời) — trả ngay; None — nhường Python.
async fn truoc(app: &UngDung, dau: &Parts, id: i64, loai: &str, don_vi: &str) -> Option<Result<Truoc, Response<Body>>> {
    let kq = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = crate::csdl::bat_dau(&app.be, &app.so_do).await?;
        let kq = kiem(app, dau, id, loai, don_vi, &mut gd).await;
        match kq {
            Ok(ctx) => match gd.commit().await {
                Ok(()) => Ok(Ok(ctx)),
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
        Ok(Ok(Ok(ctx))) => return Some(Ok(ctx)),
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

async fn kiem(app: &UngDung, dau: &Parts, id: i64, loai: &str, don_vi: &str, kn: &mut sqlx::PgConnection) -> Kq<Truoc> {
    // Tuyến này không nằm trong TUYEN_CUA_THO của bản Python: thiết bị máy thợ không gọi được.
    let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, kn, false).await?;
    let mut g = Ghi {
        app,
        dau,
        than: b"",
        so: vec![id],
        ma: None,
        kn,
        ai,
        phien_id,
        tho,
    };
    nhap::dia_ban(&mut g, id).await?;
    g.kiem_quyen(id, true).await?;
    if loai != "gcn" && loai != "ddk" {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Loại phải là gcn hoặc ddk.",
            Some(("truong", "loai".into())),
        ));
    }
    let dv200: String = don_vi.chars().take(200).collect();
    let loi_dv = loi::chu::loi_don_vi(&dv200);
    if !loi_dv.is_empty() {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &loi_dv,
            Some(("truong", "don_vi".into())),
        ));
    }
    let goc = nhap::kho(&g)?;
    Ok(Truoc {
        goc,
        ten_dv: loi::chu::ten_don_vi(&dv200),
    })
}

/// Nhận thân theo khúc ra file tạm (như `tempfile.NamedTemporaryFile(prefix='banin_zip_')`); trả đường dẫn file tạm.
#[allow(clippy::result_large_err)]
async fn nhan_than(app: &UngDung, dau: &Parts, mut than: Body) -> Result<Option<PathBuf>, Response<Body>> {
    let tam_p = std::env::temp_dir().join(format!(
        "banin_zip_{}.zip",
        super::ngau_nhien::<8>()
            .map_err(|_| loi_500(app, dau, TEN, "không tạo được tên tạm"))?
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>()
    ));
    let mut tam = Tam(Some(tam_p.clone()));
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
    while let Some(khuc) = std::future::poll_fn(|cx| std::pin::Pin::new(&mut than).poll_frame(cx)).await {
        let Ok(f) = khuc else {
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
            if co > CO_ZIP_TOI_DA {
                return Err(tra_loi::cua_tuyen(
                    app,
                    dau,
                    StatusCode::PAYLOAD_TOO_LARGE,
                    serde_json::json!({"loi": "File ZIP lớn hơn 300 MB — chia nhỏ hoặc đưa cả thư mục lên.", "ma": "tep_qua_lon"})
                        .to_string()
                        .into_bytes(),
                ));
            }
            tokio::task::block_in_place(|| std::io::Write::write_all(&mut tep, b))
                .map_err(|_| loi_500(app, dau, TEN, "không ghi được file tạm"))?;
        }
    }
    tokio::task::block_in_place(|| std::io::Write::flush(&mut tep)).map_err(|_| loi_500(app, dau, TEN, "không ghi được file tạm"))?;
    drop(tep);
    if co == 0 {
        return Ok(None);
    }
    tam.0 = None;
    Ok(Some(tam_p))
}

/// File tạm đang ghi / đã nhận — bỏ khi không dùng nữa (lỗi, ngắt).
struct Tam(Option<PathBuf>);

impl Drop for Tam {
    fn drop(&mut self) {
        if let Some(p) = self.0.take() {
            let _ = std::fs::remove_file(p);
        }
    }
}

#[allow(clippy::too_many_arguments)]
async fn chay(app: &UngDung, dau: &Parts, than: Body, id: i64, loai: &str, ten_dv: &str, goc: &Path, ten: &str) -> Response<Body> {
    let tam = match nhan_than(app, dau, than).await {
        Ok(Some(p)) => p,
        Ok(None) => {
            return tra_loi::cua_tuyen(
                app,
                dau,
                StatusCode::UNPROCESSABLE_ENTITY,
                serde_json::json!({"loi": "File rỗng.", "ma": "du_lieu_sai"})
                    .to_string()
                    .into_bytes(),
            );
        }
        Err(tl) => return tl,
    };
    let _giu = Tam(Some(tam.clone())); // xong thì bỏ file tạm
    let kq = match giai_nen(&tam, ten_dv, goc).await {
        Ok(kq) => kq,
        Err(GiaiNen::Loi422(cau)) => {
            return tra_loi::cua_tuyen(
                app,
                dau,
                StatusCode::UNPROCESSABLE_ENTITY,
                serde_json::json!({"loi": cau, "ma": "du_lieu_sai", "truong": "zip"})
                    .to_string()
                    .into_bytes(),
            );
        }
        Err(GiaiNen::Loi500(vi)) => return loi_500(app, dau, TEN, vi),
    };
    if kq.tep.is_empty() {
        // `Trong ZIP không có file PDF / ảnh nào dùng được` + (lý do của file bị bỏ đầu tiên) + '.'; kèm danh sách đã bỏ (tối đa 50).
        let cau = format!(
            "Trong ZIP không có file PDF / ảnh nào dùng được{}.",
            kq.bo.first().map_or(String::new(), |b| format!(" ({})", b.ly_do))
        );
        #[derive(Serialize)]
        struct LoiKhongTep<'a> {
            loi: String,
            ma: &'a str,
            truong: &'a str,
            bo_qua: Vec<BoQua>,
        }
        let than = serde_json::to_vec(&LoiKhongTep {
            loi: cau,
            ma: "du_lieu_sai",
            truong: "zip",
            bo_qua: kq.bo.iter().take(50).cloned().collect(),
        });
        return match than {
            Ok(b) => tra_loi::cua_tuyen(app, dau, StatusCode::UNPROCESSABLE_ENTITY, b),
            Err(_) => loi_500(app, dau, TEN, "không viết được JSON"),
        };
    }
    ghi_db(app, dau, id, loai, ten_dv, ten, &kq).await
}

/// Kết quả giải nén: tệp đã vào kho + tệp đã bỏ.
struct KqZip {
    tep: Vec<(String, String, i64)>,
    bo: Vec<BoQua>,
}

#[derive(Clone, Serialize)]
struct BoQua {
    ten: String,
    ly_do: String,
}

enum GiaiNen {
    /// Cả ZIP bị từ chối (422 `truong='zip'`).
    Loi422(String),
    /// Lỗi đọc / giải nén giữa chừng (500 như bản Python để lỗi thoát ra).
    Loi500(&'static str),
}

/// `ho_so_quet.giai_nen_zip`: kiểm bằng `ingest.check_zip` rồi đọc từng mục vào kho tệp.
async fn giai_nen(tep_zip: &Path, ten_dv: &str, goc: &Path) -> Result<KqZip, GiaiNen> {
    // Mở không được = ZIP hỏng (bản Python bắt BadZipFile ở check_zip → 422).
    match kiem_zip(tep_zip) {
        Err(()) => return Err(GiaiNen::Loi422("File ZIP hỏng, không mở được.".to_string())),
        Ok(Some(loi)) => return Err(GiaiNen::Loi422(format!("ZIP bị từ chối: {}", loi.join("; ")))),
        Ok(None) => {}
    }
    let tep = File::open(tep_zip).map_err(|_| GiaiNen::Loi500("không mở được file ZIP"))?;
    let mut luu = tokio::task::block_in_place(|| ZipArchive::new(tep)).map_err(|_| GiaiNen::Loi500("không mở được file ZIP"))?;
    // Mục cần đọc: (chỉ số, đường dẫn đã NFC + bỏ '/' hai đầu), bỏ thư mục, file ẩn, __MACOSX.
    let muc: Vec<(usize, String)> = {
        let mut muc = Vec::new();
        for i in 0..luu.len() {
            let f = luu.by_index(i).map_err(|_| GiaiNen::Loi500("không đọc được mục ZIP"))?;
            if f.is_dir() {
                continue;
            }
            let ten = f.name().map_err(|_| GiaiNen::Loi500("không đọc được mục ZIP"))?;
            let ten_gach = ten.replace('\\', "/");
            let t = loi::py::nfc(&ten_gach);
            let t = t.trim_matches('/').to_string();
            if t.split('/').any(|x| x.starts_with('.') || x == "__MACOSX") {
                continue;
            }
            muc.push((i, t));
        }
        muc
    };
    // Bỏ thư mục gốc trùng tên đơn vị (nén cả thư mục "Thôn A"): chỉ một thư mục đầu, mọi mục đều có '/', tên trùng (casefold).
    let dau: std::collections::HashSet<&str> = muc.iter().map(|(_, t)| t.split('/').next().unwrap_or_default()).collect();
    let bo_goc = dau.len() == 1
        && muc.iter().all(|(_, t)| t.contains('/'))
        && dau
            .iter()
            .next()
            .is_some_and(|d| loi::py::casefold(d) == loi::py::casefold(loi::py::cat(&loi::py::nfc(ten_dv))));
    let mut tep = Vec::new();
    let mut bo = Vec::new();
    let mut tong_thuc: u64 = 0;
    for (chi_so, (i, t)) in muc.iter().enumerate() {
        let duong = if bo_goc {
            t.split_once('/').map_or(t.as_str(), |(_, s)| s).to_string()
        } else {
            t.clone()
        };
        let thap = duong.to_lowercase();
        if !DUOI_HO_SO.iter().any(|d| thap.ends_with(d)) {
            bo.push(BoQua {
                ten: t.clone(),
                ly_do: if thap.ends_with(".zip") {
                    "ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại".to_string()
                } else {
                    "không phải PDF / ảnh".to_string()
                },
            });
            continue;
        }
        let co_tep = tokio::task::block_in_place(|| luu.by_index(*i).map(|f| f.size()).map_err(|_| ()))
            .map_err(|_| GiaiNen::Loi500("không đọc được mục ZIP"))?;
        if co_tep > CO_TEP_TRONG_ZIP {
            bo.push(BoQua {
                ten: t.clone(),
                ly_do: "lớn hơn 60 MB".to_string(),
            });
            continue;
        }
        let duong = match nhap::chuan_duong(&duong) {
            Ok(d) => d,
            Err(_) => {
                bo.push(BoQua {
                    ten: t.clone(),
                    ly_do: "đường dẫn không hợp lệ".to_string(),
                });
                continue;
            }
        };
        // #1029: chép mục theo khúc ra tệp tạm, đếm byte thực + băm trong lúc chép — không mục 60 MB nào nằm trọn
        // trong RAM; giải nén thật vượt trần (header file_size nói dối) thì bỏ mục như bản Python, không 500.
        let tam_p = std::env::temp_dir().join(format!(
            "banin_muc_zip_{}.tam",
            super::ngau_nhien::<8>()
                .map_err(|_| GiaiNen::Loi500("không tạo được tên tạm"))?
                .iter()
                .map(|b| format!("{b:02x}"))
                .collect::<String>()
        ));
        let mut tam = Tam(Some(tam_p.clone()));
        let kq_muc = tokio::task::block_in_place(|| -> Result<Option<(String, i64)>, ()> {
            let mut f = luu.by_index(*i).map_err(|_| ())?;
            let mut mo = std::fs::OpenOptions::new();
            mo.write(true).create_new(true);
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                mo.mode(0o600);
            }
            let mut ra = mo.open(&tam_p).map_err(|_| ())?;
            let mut bam = Sha256::new();
            let mut co: u64 = 0;
            let mut buf = vec![0u8; 1024 * 1024];
            loop {
                let n = f.read(&mut buf).map_err(|_| ())?;
                if n == 0 {
                    break;
                }
                co += n as u64;
                if co > CO_TEP_TRONG_ZIP {
                    return Ok(None);
                }
                bam.update(&buf[..n]);
                std::io::Write::write_all(&mut ra, &buf[..n]).map_err(|_| ())?;
            }
            std::io::Write::flush(&mut ra).map_err(|_| ())?;
            let sha: String = bam.finalize().iter().map(|b| format!("{b:02x}")).collect();
            Ok(Some((sha, i64::try_from(co).map_err(|_| ())?)))
        })
        .map_err(|_| GiaiNen::Loi500("không đọc được mục ZIP"))?;
        let Some((sha, co)) = kq_muc else {
            bo.push(BoQua {
                ten: t.clone(),
                ly_do: "lớn hơn 60 MB".to_string(),
            });
            continue;
        };
        // #1029: tổng byte thực đã vào kho + mục này vượt trần tổng ZIP_TOI_DA_TONG (kiem_zip chỉ xét header khai
        // báo): bỏ mục này và mọi mục còn lại, không giải nén tiếp — như bản Python ho_so_quet.giai_nen_zip.
        if vuot_tran_tong(tong_thuc, co as u64, ZIP_TOI_DA_TONG) {
            let ly_do = "tổng dung lượng giải nén của ZIP vượt trần".to_string();
            bo.push(BoQua {
                ten: t.clone(),
                ly_do: ly_do.clone(),
            });
            for (_, t_con) in &muc[chi_so + 1..] {
                bo.push(BoQua {
                    ten: t_con.clone(),
                    ly_do: ly_do.clone(),
                });
            }
            break;
        }
        tong_thuc += co as u64;
        kho::nhan_tu_tep(goc, &sha, &tam_p)
            .await
            .map_err(|_| GiaiNen::Loi500("không ghi được vào kho tệp"))?;
        tam.0 = None;
        let _ = std::fs::remove_file(&tam_p);
        tep.push((duong, sha, co));
    }
    Ok(KqZip { tep, bo })
}

/// Tổng byte thực cộng dồn + một mục nữa có vượt trần tổng giải nén không (#1029; bằng trần thì chưa vượt).
fn vuot_tran_tong(tong_thuc: u64, co_muc: u64, tran: u64) -> bool {
    // checked_add: tong_thuc = u64::MAX, co_muc = 1, tran = u64::MAX vẫn là vượt trần
    // (saturating_add cho MAX, không > MAX nên lọt).
    tong_thuc.checked_add(co_muc).is_none_or(|tong| tong > tran)
}

/// `ingest.check_zip`: Ok(None) = chấp nhận; Ok(Some([lỗi…])) = từ chối; Err(()) = mở không được (gọi lại báo 500).
fn kiem_zip(tep: &Path) -> Result<Option<Vec<String>>, ()> {
    let tep = File::open(tep).map_err(|_| ())?;
    let mut luu = ZipArchive::new(tep).map_err(|_| ())?;
    let mut loi = Vec::new();
    let n = luu.len();
    if n > ZIP_TOI_DA_MUC {
        loi.push(format!("Quá nhiều mục trong ZIP ({n} > {ZIP_TOI_DA_MUC})"));
    }
    let mut tong: u64 = 0;
    let mut nen: u64 = 0;
    for i in 0..n {
        let f = luu.by_index(i).map_err(|_| ())?;
        tong += f.size();
        nen += f.compressed_size();
    }
    if tong > ZIP_TOI_DA_TONG {
        loi.push(format!("Tổng dung lượng giải nén quá lớn ({tong} byte)"));
    }
    let nen = if nen == 0 { 1 } else { nen };
    if tong as f64 / nen as f64 > ZIP_TOI_DA_TY_LE && tong > 50 * 1024 * 1024 {
        loi.push(format!("Tỷ lệ nén bất thường ({:.0}x), nghi zip bomb", tong as f64 / nen as f64));
    }
    let mut da_thay: HashMap<String, String> = HashMap::new();
    for i in 0..n {
        let f = luu.by_index(i).map_err(|_| ())?;
        let ten = f.name().map_err(|_| ())?.to_string();
        // Như `ingest.check_zip` của bản Python: '/...', '\...' hay 'X:...' (ổ đĩa) đều là tuyệt đối.
        // "a:b.pdf" trông như tên thường nhưng Python từ chối cả dạng ổ đĩa — đừng lẫn với đường kho ghi
        // (ghi theo SHA, tên không thành đường dẫn) vốn chấp nhận mọi tên.
        let o_dia = ten.len() >= 2 && ten.as_bytes()[0].is_ascii_alphabetic() && ten.as_bytes()[1] == b':';
        if ten.starts_with('/') || ten.starts_with('\\') || o_dia {
            loi.push(format!("Đường dẫn tuyệt đối: {ten}"));
        }
        if ten.replace('\\', "/").split('/').any(|x| x == "..") {
            loi.push(format!("Path traversal: {ten}"));
        }
        // `unix_mode()` chỉ có khi `version_made_by` là Unix; ZIP nén trên Windows (create_system = 0, như `zipfile`
        // của Python) cũng mang mode symlink ở 16 bit cao của external_attr — đọc trực tiếp như bản Python.
        let mode = f.external_attributes() >> 16;
        if mode & 0o170000 == 0o120000 {
            loi.push(format!("Symlink không được phép: {ten}"));
        }
        if !f.is_dir() {
            let khoa = khoa_trung(&ten);
            if let Some(truoc) = da_thay.get(&khoa) {
                loi.push(format!("Trùng tên (không phân biệt hoa thường trên Windows): {ten} ~ {truoc}"));
            }
            da_thay.insert(khoa, ten);
        }
    }
    if loi.is_empty() { Ok(None) } else { Ok(Some(loi)) }
}

/// Khóa trùng tên của `check_zip`: `str(Path(tên)).lower()` — chuẩn hóa dấu phân cách / bỏ '.' / bỏ '/' thừa, rồi chữ thường (không casefold).
fn khoa_trung(ten: &str) -> String {
    let p = ten.replace('\\', "/");
    let s = std::path::Path::new(&p).to_string_lossy();
    let s = if s.is_empty() { ".".to_string() } else { s.into_owned() };
    s.to_lowercase()
}

/// Ghi một giao dịch: `tep_tai_len` cho từng tệp → `ho_so_quet` → nhật ký + sự kiện (khi có thêm / thay) → trả lời.
/// Lỗi CSDL / không chắc ở đây không nhường Python được nữa (thân đã đọc hết, tệp đã vào kho — bản Python gặp lỗi này cũng trả 500).
async fn ghi_db(app: &UngDung, dau: &Parts, id: i64, loai: &str, ten_dv: &str, ten: &str, kq: &KqZip) -> Response<Body> {
    let kq_ghi = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = crate::csdl::bat_dau(&app.be, &app.so_do).await?;
        let kq_ghi = async {
            let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, &mut gd, false).await?;
            dat_ngu_canh(&mut gd, &ai, if tho { "ocr" } else { "tay" }).await?;
            let mut g = Ghi {
                app,
                dau,
                than: b"",
                so: vec![id],
                ma: None,
                kn: &mut gd,
                ai,
                phien_id,
                tho,
            };
            for (_, sha, co) in &kq.tep {
                nhap::ghi_tai_len(&mut g, id, sha, *co).await?;
            }
            let cac_tep: Vec<(String, &str, i64)> = kq.tep.iter().map(|(d, s, c)| (d.clone(), s.as_str(), *c)).collect();
            let ghi = nhap::ghi_ho_so_quet(&mut g, id, loai, ten_dv, &cac_tep, false).await?;
            if ghi.them > 0 || ghi.thay > 0 {
                #[derive(Serialize)]
                struct SauNhatKy<'a> {
                    loai: &'a str,
                    don_vi: &'a str,
                    zip: &'a str,
                    #[serde(flatten)]
                    kq: &'a nhap::Kq4,
                }
                #[derive(Serialize)]
                struct SauPhat<'a> {
                    loai: &'a str,
                    don_vi: &'a str,
                    #[serde(flatten)]
                    kq: &'a nhap::Kq4,
                }
                let sau_nk = SauNhatKy {
                    loai,
                    don_vi: ten_dv,
                    zip: ten,
                    kq: &ghi,
                };
                let chu_sau = serde_json::to_string(&sau_nk).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
                g.nhat_ky_v("tai_len", "ho_so_quet", Some(id.to_string()), None, Some(chu_sau), Some(id))
                    .await?;
                nhap::phat(
                    &mut g,
                    "sua",
                    "ho_so_quet",
                    id,
                    id,
                    &SauPhat {
                        loai,
                        don_vi: ten_dv,
                        kq: &ghi,
                    },
                )
                .await?;
            }
            Ok::<nhap::Kq4, Loi>(ghi)
        }
        .await;
        match kq_ghi {
            Ok(ghi) => match gd.commit().await {
                Ok(()) => Ok(Ok(ghi)),
                Err(_) => Ok(Err(())),
            },
            Err(e) => {
                let _ = gd.rollback().await;
                Err(e)
            }
        }
    })
    .await;
    let ghi = match kq_ghi {
        Ok(Ok(Ok(ghi))) => ghi,
        Ok(Ok(Err(()))) => return loi_500(app, dau, TEN, "commit hỏng"),
        Ok(Err(Loi::Api { status, than })) => {
            return tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes());
        }
        Ok(Err(Loi::Nhuong(vi))) => {
            ghi!("{TEN} lỗi 500 (không nhường được nữa): {vi}");
            return loi_500(app, dau, TEN, vi);
        }
        Ok(Err(Loi::Csdl(e))) => {
            let vi = crate::loi_api::loai_csdl(&e);
            ghi!("{TEN} lỗi 500 (không nhường được nữa): CSDL — {vi}");
            return loi_500(app, dau, TEN, &vi);
        }
        Err(_) => return loi_500(app, dau, TEN, "quá giờ"),
    };
    #[derive(Serialize)]
    struct Ra<'a> {
        #[serde(flatten)]
        kq: &'a nhap::Kq4,
        don_vi: &'a str,
        so_tep: i64,
        bo_qua: Vec<BoQua>,
        so_bo_qua: i64,
    }
    let ra = Ra {
        kq: &ghi,
        don_vi: ten_dv,
        so_tep: kq.tep.len() as i64,
        bo_qua: kq.bo.iter().take(50).cloned().collect(),
        so_bo_qua: kq.bo.len() as i64,
    };
    match serde_json::to_vec(&ra) {
        Ok(b) => tra_loi::cua_tuyen(app, dau, StatusCode::OK, b),
        Err(_) => loi_500(app, dau, TEN, "không viết được JSON"),
    }
}

#[cfg(test)]
mod tests {
    use super::vuot_tran_tong;

    #[test]
    fn tran_tong_byte_thuc() {
        // #1029: bằng trần thì qua, hơn trần một byte thì bỏ; cộng tràn số không lọt.
        assert!(!vuot_tran_tong(8, 7, 15));
        assert!(vuot_tran_tong(8, 8, 15));
        assert!(vuot_tran_tong(u64::MAX, 1, u64::MAX));
    }
}
