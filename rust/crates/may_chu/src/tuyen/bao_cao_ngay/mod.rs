//! Tab Báo cáo ngày của trang Tiến độ (trung_tam/routers/tien_do_bao_cao_ngay.py) — hai tuyến chỉ đọc GET …/bao-cao-ngay/trang-thai và
//! …/bao-cao-ngay/bao-cao, cùng phần dùng chung với tuyến ghi (tuyen_ghi/bao_cao_ngay.rs): file báo cáo / tóm tắt trong cây tệp của địa
//! bàn (tep_dia_ban + kho tệp), mở sổ như `_mo_bao_cao`, câu lỗi đọc, nguồn CSDL ([`nguon`]), khuôn trả lời ([`hien`]).
//!
//! Nhường Python: máy chủ chưa đặt kho tệp (hay đặt bằng đường dẫn tương đối), tệp không còn trên đĩa (bản Python tải lại từ Drive hay báo
//! "không còn trong kho"), sổ hỏng kiểu khác "không phải zip" / thiếu phần (openpyxl ném lỗi khác), `bao_cao_ngay.json` không đọc được
//! mà vẫn là UTF-8 (json.loads của Python nhận NaN…), mọi dạng dữ liệu lạ.

pub(crate) mod hien;
pub(crate) mod nguon;

use std::fs::{File, FileTimes};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use hyper::StatusCode;
use loi::gia::V;
use serde_json::Value;
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ban_do::json::{self, J};
use super::dia_ban::cac_cap;
use crate::UngDung;
use crate::csdl::KetNoi;
use crate::loi_api::{Kq, Loi, api};
use crate::xac_thuc::dia_ban_duoc_xem;

/// config.BAO_CAO_NGAY_FILE
pub const TEP: &str = "BAO_CAO_CONG_VIEC.xlsx";
/// Đường dẫn file báo cáo / tóm tắt trong cây tệp của địa bàn.
pub const DUONG: &str = "bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx";
pub const DUONG_TOM_TAT: &str = "bao_cao_ngay/bao_cao_ngay.json";
pub const CAU_CHUA_CO_FILE: &str = "Chưa có file báo cáo.";
pub const FILE_HONG: &str = "file_hong";
/// Câu ValueError của `_mo_bao_cao` (sổ không phải zip), phần trước " — ".
const CAU_HONG: &str = "file báo cáo BAO_CAO_CONG_VIEC.xlsx hỏng hoặc rỗng (không phải file Excel đọc được)";
/// `_cau_loi_doc` của lỗi đọc không phải ValueError (KeyError…).
const CAU_KHONG_DOC: &str = "không đọc được file";
/// kho_tep.CHAM_LAI_GIAY
const CHAM_LAI: Duration = Duration::from_secs(3600);

/// Kết quả có thể là lỗi đọc của bản Python (`READ_ERRORS`): Err = câu `_read_error_text(e)`.
pub type Doc<T> = Result<T, String>;

/// Lỗi của crate `bao_cao_ngay` / `loi`: ValueError → câu `_cau_loi_doc` (phần trước " — "); không chắc → nhường.
pub fn loi_doc<T>(r: loi::Kq<T>) -> Kq<Doc<T>> {
    match r {
        Ok(v) => Ok(Ok(v)),
        Err(loi::Loi::GiaTri(c)) => Ok(Err(c.split(" — ").next().unwrap_or_default().to_string())),
        Err(loi::Loi::KhongChac(_)) => Err(Loi::Nhuong("báo cáo ngày: bản Rust không chắc")),
    }
}

/// `_cau_file_hong(e)`
pub fn cau_file_hong(cau: &str) -> String {
    format!("Không đọc được file báo cáo trên máy chủ ({cau}) — báo quản trị viên.")
}

/// Gốc kho tệp (TRUNG_TAM_KHO_TEP); chưa đặt / tương đối → nhường.
pub fn goc_kho(app: &UngDung) -> Kq<PathBuf> {
    match &app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => Ok(p.clone()),
        _ => Err(Loi::Nhuong("kho tệp chưa đặt hay là đường dẫn tương đối")),
    }
}

/// sha256 của một file trong cây tệp của địa bàn (tep_dia_ban.mot); không có → None.
pub async fn sha_tep(kn: &mut PgConnection, dia_ban_id: i64, duong: &str) -> Kq<Option<String>> {
    Ok(
        sqlx::query_scalar("SELECT t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
            .bind(dia_ban_id)
            .bind(duong)
            .fetch_optional(kn)
            .await?,
    )
}

/// `<gốc>/<2>/<2>/<sha256>` của kho tệp; sha256 sai dạng → nhường.
pub fn duong_kho(goc: &Path, sha: &str) -> Kq<PathBuf> {
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err(Loi::Nhuong("sha256 không hợp lệ"));
    }
    Ok(goc.join(&sha[..2]).join(&sha[2..4]).join(sha))
}

/// `Path(kho.mo(sha)).read_bytes()`: giờ sửa cũ quá một giờ thì đặt lại (thứ tự dọn bộ đệm); không có trên đĩa → nhường.
pub fn doc_kho(app: &UngDung, sha: &str) -> Kq<Vec<u8>> {
    doc_kho_goc(&goc_kho(app)?, sha)
}

/// [`doc_kho`] với gốc kho tệp có sẵn (lịch 23:00 — viec_nen::lich — chạy ngoài cửa, không có `UngDung`).
pub fn doc_kho_goc(goc: &Path, sha: &str) -> Kq<Vec<u8>> {
    let p = duong_kho(goc, sha)?;
    let m = std::fs::metadata(&p).map_err(|_| Loi::Nhuong("tệp không có trên đĩa"))?;
    let bay_gio = SystemTime::now();
    if m.modified().is_ok_and(|t| bay_gio.duration_since(t).is_ok_and(|d| d > CHAM_LAI)) {
        let _ = File::options()
            .write(true)
            .open(&p)
            .and_then(|f| f.set_times(FileTimes::new().set_accessed(bay_gio).set_modified(bay_gio)));
    }
    std::fs::read(&p).map_err(|_| Loi::Nhuong("không đọc được tệp trong kho"))
}

/// `_mo_bao_cao(nd)`: không phải zip → ValueError câu tiếng Việt; thiếu phần bắt buộc → KeyError; hỏng kiểu khác → nhường.
pub fn mo_so(nd: Vec<u8>) -> Kq<Doc<xlsx::So<'static>>> {
    match cau_hinh::bang_tinh::mo_so(nd) {
        Ok(s) => Ok(Ok(s)),
        Err(cau_hinh::Loi::Khac("BadZipFile", c)) if c == "File is not a zip file" => Ok(Err(CAU_HONG.to_string())),
        Err(cau_hinh::Loi::Khac("KeyError", _)) => Ok(Err(CAU_KHONG_DOC.to_string())),
        Err(_) => Err(Loi::Nhuong("sổ hỏng kiểu lạ")),
    }
}

/// Mở sổ và dựng mô hình (`load_workbook`, không data_only).
pub fn mo_hinh(nd: Vec<u8>) -> Kq<Doc<(xlsx::So<'static>, bao_cao_ngay::bang::So)>> {
    let mut so = match mo_so(nd)? {
        Ok(s) => s,
        Err(c) => return Ok(Err(c)),
    };
    Ok(loi_doc(bao_cao_ngay::bang_xlsx::mo_hinh(&mut so, false))?.map(|m| (so, m)))
}

/// `NguonCsdl.doc_tom_tat` từ nội dung tệp: None khi không phải dict / của mẫu cũ; Err(()) khi không đọc được (ValueError). Không phải
/// UTF-8 → ValueError chắc chắn; JSON bản Rust không đọc được mà là UTF-8 → nhường (json.loads của Python nhận NaN, Infinity…).
pub fn tom_tat(nd: &[u8]) -> Kq<Result<Option<J>, ()>> {
    if std::str::from_utf8(nd).is_err() {
        return Ok(Err(()));
    }
    let tt = json::doc(nd)?;
    match tt.lay("phien_ban") {
        _ if !matches!(tt, J::Tu(_)) => Ok(Ok(None)),
        Some(J::So(n)) if *n == bao_cao_ngay::PHIEN_BAN => Ok(Ok(Some(tt))),
        Some(J::Thuc(_) | J::Dung(_)) => Err(Loi::Nhuong("phien_ban viết lạ")), // 3.0 == 3, True == 1 của Python
        _ => Ok(Ok(None)),
    }
}

/// `ng.cap_xa()` của địa bàn: Địa chỉ 2 cấp ở cột cau_hinh → bảng có sẵn → ''.
pub async fn cap_xa(kn: &mut PgConnection, id: i64) -> Kq<(String, String, &'static str)> {
    let r = sqlx::query("SELECT ma, ten_xa, cau_hinh -> 'dia_chi_2_cap' AS dc FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(kn)
        .await?;
    let ma: String = r.try_get("ma")?;
    let dc = r.try_get::<Option<Json<Value>>, _>("dc")?.map(|j| j.0);
    let cap = cac_cap(&ma, dc.as_ref())?.1;
    Ok((ma, r.try_get("ten_xa")?, cap))
}

fn d(cap: Vec<(&str, V)>) -> V {
    let mut t = loi::gia::Tu::default();
    for (k, v) in cap {
        loi::ui_core::o::dat(&mut t, k, v);
    }
    V::Tu(t)
}

async fn tra(kn: KetNoi) -> Kq<()> {
    if let KetNoi::GiaoDich(gd) = kn {
        gd.commit().await?;
    }
    Ok(())
}

/// GET /api/v1/dia-ban/{id}/bao-cao-ngay/trang-thai — thôn, có file chưa, lúc sửa, tóm tắt lần cập nhật gần nhất, `duoc_sua`.
pub async fn trang_thai(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let duoc_sua = dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let (ma, _, cap) = cap_xa(&mut kn, id).await?;
    let thon: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?;
    let tep = sqlx::query(concat!(
        "SELECT t.sha256, ",
        crate::sql_gio_vn!("d.sua_luc", "DD/MM/YYYY HH24:MI"),
        " AS luc FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2"
    ))
    .bind(id)
    .bind(DUONG)
    .fetch_optional(&mut *kn)
    .await?;
    let tep: Option<(String, String)> = tep.map(|r| Ok::<_, sqlx::Error>((r.try_get(0)?, r.try_get(1)?))).transpose()?;
    let sha_tt = sha_tep(&mut kn, id, DUONG_TOM_TAT).await?;
    tra(kn).await?;
    tokio::task::block_in_place(|| {
        let (mut ds, mut loi_thon) = (Vec::new(), String::new());
        if !thon.is_empty() {
            ds = thon;
        } else if let Some((sha, _)) = &tep {
            match mo_so(doc_kho(yc.app, sha)?)? {
                Ok(so) => {
                    let ten: Vec<String> = so.cac_sheet().iter().map(|m| m.ten.clone()).collect();
                    match loi_doc(bao_cao_ngay::khop_sheet_tdp(&ten))? {
                        Ok(k) => ds = k.0.into_iter().map(|(_, t)| t).collect(),
                        Err(c) => loi_thon = cau_file_hong(&c),
                    }
                }
                Err(c) => loi_thon = cau_file_hong(&c),
            }
        }
        let (mut tom, mut loi_tom) = (V::Rong, String::new());
        if let Some(sha) = &sha_tt {
            match tom_tat(&doc_kho(yc.app, sha)?)? {
                Ok(Some(tt)) => tom = hien::tom_tat(&tt)?,
                Ok(None) => {}
                Err(()) => loi_tom = "Không đọc được thông tin lần cập nhật gần nhất — bấm **▶ Cập nhật hôm nay** để ghi lại.".to_string(),
            }
        }
        let chu_thon = Some(bao_cao_ngay::chu_thon(cap)).filter(|c| !c.is_empty()).unwrap_or("Thôn / TDP");
        json::in_ra(&d(vec![
            ("dia_ban", V::Chu(ma)),
            ("thon", V::Ds(ds.into_iter().map(V::Chu).collect())),
            ("loi_thon", V::Chu(loi_thon)),
            ("co_file", V::Dung(tep.is_some())),
            ("tep", V::Chu(TEP.into())),
            ("ten_file", V::Chu(TEP.into())),
            ("sua_luc", V::Chu(tep.as_ref().map(|t| t.1.clone()).unwrap_or_default())),
            ("tom_tat", tom),
            ("loi_tom_tat", V::Chu(loi_tom)),
            ("chu_thon", V::Chu(chu_thon.into())),
            ("duoc_sua", V::Dung(duoc_sua)),
            // _co_drive: token Drive VÀ kho tệp (kho tệp chưa đặt thì bản Python không có bản Google Sheet)
            (
                "google_sheet",
                V::Dung(yc.app.cau_hinh.co_drive && yc.app.cau_hinh.kho_tep.is_some()),
            ),
        ]))
    })
}

/// GET /api/v1/dia-ban/{id}/bao-cao-ngay/bao-cao — nội dung file cho trang (tien_do_hien.bao_cao_ngay(doc_noi_dung(…))).
pub async fn bao_cao(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let sha = sha_tep(&mut kn, id, DUONG).await?;
    tra(kn).await?;
    let Some(sha) = sha else {
        return Err(api(StatusCode::NOT_FOUND, "chua_co_file", CAU_CHUA_CO_FILE, None));
    };
    tokio::task::block_in_place(|| {
        let nd = match mo_hinh(doc_kho(yc.app, &sha)?)? {
            Ok((_, m)) => loi_doc(bao_cao_ngay::doc_noi_dung(&m))?,
            Err(c) => Err(c),
        };
        match nd {
            Ok(nd) => json::in_ra(&hien::bao_cao(&nd)?),
            Err(c) => Err(api(StatusCode::UNPROCESSABLE_ENTITY, FILE_HONG, &cau_file_hong(&c), None)),
        }
    })
}
