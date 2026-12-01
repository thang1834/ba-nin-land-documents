//! Bước 1 trên máy chủ (may_tho.py phần "Bước 1"): phiên Bước 1 trong cây tệp của địa bàn, danh sách phiên trang Chạy bước Excel làm việc,
//! TDP đã có Bước 1 — dùng chung cho tuyến đọc `GET /dia-ban/{id}/buoc-1/ngu-canh` (ở đây) và hai tuyến ghi `POST …/buoc-1/kiem`,
//! `POST …/buoc-1` (tuyen_ghi/tho_buoc_1.rs). Quy tắc của ui/core/commands.py (`danh_sach_buoc_1`, `tdp_theo_file`) và paths.tdp_tu_log.
//!
//! Nhường Python: phan_loai.json không còn trên đĩa kho tệp (Python tải từ Drive hay lỗi 500), JSON đọc không được bằng bộ đọc của cửa,
//! `tdp` / `doc_file` dạng bản Python đổi kiểu (str(số)) hay lỗi, tên file có `\` / `:` (Path của từng hệ điều hành tách khác nhau).

use std::path::Path;

use loi::chu::{chuan_tdp, nfc};
use loi::py::noi_tu;
use serde::Serialize;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::kiem_quyen;

/// commands.MA_BUOC_1
pub(crate) const MA_BUOC_1: &str = "buoc_1";
/// config.PHAN_LOAI_FILE
pub(crate) const PHAN_LOAI_FILE: &str = "PHAN_LOAI_DAT.xlsx";

/// `config.tdp_tu_ten_file(ten)` với `Path(ten).stem`: lấy phần sau `/` cuối; còn `\` / `:` → nhường.
pub(crate) fn tdp_tu_ten_file(ten: &str) -> Kq<String> {
    // Path(ten).stem: bỏ `/` cuối rồi lấy khúc cuối
    let ten = ten.trim_end_matches('/').rsplit('/').next().unwrap_or_default();
    if ten.contains(['\\', ':']) {
        return Err(Loi::Nhuong("tên file có \\ hay :"));
    }
    if ten.is_empty() {
        return Ok(String::new());
    }
    loi::chu::tdp_tu_ten_file(ten).map_err(|_| Loi::Nhuong("tên file TDP lạ"))
}

/// paths.tdp_tu_log(log)[0] trong `try … except (OSError, ValueError, AttributeError)` của may_tho.cac_phien_buoc_1.
/// Dict JSON có khóa lặp: json.loads lấy giá trị sau, J::lay lấy giá trị đầu → nhường.
fn khoa_lap(j: &J) -> Kq<()> {
    let d = j.dict();
    if d.iter().enumerate().any(|(i, (k, _))| d[..i].iter().any(|(x, _)| x == k)) {
        return Err(Loi::Nhuong("phan_loai.json có khóa lặp"));
    }
    Ok(())
}

fn tdp_tu_log(log: &J) -> Kq<String> {
    if !log.la_dict() {
        return Ok(String::new()); // log.get → AttributeError
    }
    khoa_lap(log)?;
    match log.lay("tdp") {
        v if !v.dung() => {}
        J::Chu(s) => return Ok(noi_tu(&nfc(s))),
        _ => return Err(Loi::Nhuong("tdp của phan_loai.json không phải chữ")),
    }
    match log.lay("doc_file") {
        v if !v.dung() => Ok(String::new()),
        J::Ds(ds) => match ds.first() {
            // tdp_tu_ten_file(files[0].get('file', '')) — str(ten or '')
            Some(d @ J::Dict(_)) => match khoa_lap(d).map(|()| d.lay("file"))? {
                v if !v.dung() => Ok(String::new()),
                J::Chu(s) => tdp_tu_ten_file(s),
                _ => Err(Loi::Nhuong("doc_file[0].file không phải chữ")),
            },
            _ => Ok(String::new()),
        },
        J::Chu(_) => Ok(String::new()),
        _ => Err(Loi::Nhuong("doc_file của phan_loai.json dạng lạ")),
    }
}

/// may_tho.cac_phien_buoc_1: phiên có PHAN_LOAI_DAT.xlsx trong cây tệp (dot/<mã>/phan_loai/) → [(mã phiên, TDP)], file mới nhất trước;
/// TDP đọc từ phan_loai.json của phiên (kho None: '').
pub(crate) async fn cac_phien(kn: &mut PgConnection, kho: Option<&Path>, db: i64) -> Kq<Vec<(String, String)>> {
    struct P {
        ma: String,
        tdp: String,
        moc: Option<i64>,
    }
    let mut theo: Vec<P> = Vec::new();
    for r in sqlx::query(
        "SELECT d.duong, t.sha256, (extract(epoch FROM d.sua_luc) * 1000000)::bigint AS sua_luc FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id
          WHERE d.dia_ban_id = $1 AND starts_with(d.duong, 'dot/') ORDER BY d.duong",
    )
    .bind(db)
    .fetch_all(&mut *kn)
    .await?
    {
        let duong: String = r.try_get("duong")?;
        // re.fullmatch(r'dot/([^/]+)/phan_loai/(.+)', duong) — `.` không khớp xuống dòng
        let Some((ma, sau)) = duong.strip_prefix("dot/").and_then(|d| d.split_once('/')) else { continue };
        let Some(ten) = sau.strip_prefix("phan_loai/") else { continue };
        if ma.is_empty() || ten.is_empty() || ten.contains('\n') {
            continue;
        }
        let i = match theo.iter().position(|p| p.ma == ma) {
            Some(i) => i,
            None => {
                theo.push(P {
                    ma: ma.to_string(),
                    tdp: String::new(),
                    moc: None,
                });
                theo.len() - 1
            }
        };
        if ten == PHAN_LOAI_FILE {
            theo[i].moc = Some(r.try_get("sua_luc")?);
        } else if ten == "phan_loai.json"
            && let Some(kho) = kho
        {
            let sha: String = r.try_get("sha256")?;
            let p = kho.join(sha.get(..2).unwrap_or_default()).join(sha.get(2..4).unwrap_or_default()).join(&sha);
            let b = std::fs::read(&p).map_err(|_| Loi::Nhuong("phan_loai.json không có trên đĩa kho tệp"))?;
            theo[i].tdp = match std::str::from_utf8(&b) {
                Err(_) => String::new(), // UnicodeDecodeError (ValueError)
                Ok(s) => tdp_tu_log(&J::doc(s).map_err(|_| Loi::Nhuong("phan_loai.json đọc không được"))?)?,
            };
        }
    }
    // sorted(theo.items(), key=moc, reverse=True): ổn định, phiên chưa có file phân loại bị bỏ
    theo.retain(|p| p.moc.is_some());
    theo.sort_by_key(|p| std::cmp::Reverse(p.moc));
    Ok(theo.into_iter().map(|p| (p.ma, p.tdp)).collect())
}

/// Một mục của danh_sach_buoc_1.
#[derive(Serialize, Clone)]
pub(crate) struct Muc {
    pub phien: String,
    pub tdp: String,
    pub co: bool,
}

/// may_tho.danh_sach_buoc_1 (= commands.danh_sach_buoc_1 trên phiên của bảng phan_loai_thua rồi của cây tệp).
pub(crate) async fn danh_sach(kn: &mut PgConnection, kho: Option<&Path>, db: i64, ten_xa: &str) -> Kq<Vec<Muc>> {
    let bang: Vec<(String, Option<String>)> = sqlx::query_as(
        "SELECT phien, tdp FROM phan_loai_thua WHERE dia_ban_id = $1 AND phien <> '' GROUP BY phien, tdp ORDER BY min(thu_tu_tdp)",
    )
    .bind(db)
    .fetch_all(&mut *kn)
    .await?;
    let cay = cac_phien(kn, kho, db).await?;
    let mut ra: Vec<(String, Muc)> = Vec::new();
    let mut da: Vec<&str> = Vec::new();
    let tat_ca = bang
        .iter()
        .map(|(m, t)| (m.as_str(), t.as_deref().unwrap_or("")))
        .chain(cay.iter().map(|(m, t)| (m.as_str(), t.as_str())));
    for (ma, tdp) in tat_ca {
        if !da.contains(&ma) {
            let tdp = if tdp.is_empty() { ten_xa } else { tdp };
            let k = chuan_tdp(tdp);
            if !ra.iter().any(|(x, _)| *x == k) {
                ra.push((
                    k,
                    Muc {
                        phien: ma.to_string(),
                        tdp: tdp.to_string(),
                        co: true,
                    },
                ));
            }
        }
        da.push(ma);
    }
    let mut ds: Vec<Muc> = ra.into_iter().map(|(_, m)| m).collect();
    if ds.is_empty() {
        ds.push(Muc {
            phien: MA_BUOC_1.into(),
            tdp: ten_xa.into(),
            co: false,
        });
    }
    for m in &mut ds {
        m.co = cay.iter().any(|(x, _)| *x == m.phien);
    }
    Ok(ds)
}

/// may_tho.cac_tdp_buoc_1: TDP của các phiên trong cây tệp (mới nhất trước) rồi TDP của bảng phan_loai_thua, gom theo chuan_tdp.
pub(crate) async fn cac_tdp(kn: &mut PgConnection, kho: Option<&Path>, db: i64) -> Kq<Vec<String>> {
    let mut ds: Vec<String> = cac_phien(kn, kho, db).await?.into_iter().map(|(_, t)| t).collect();
    ds.extend(super::ban_do::cac_tdp(kn, db).await?);
    let mut ra: Vec<(String, String)> = Vec::new();
    for t in ds.into_iter().filter(|t| !t.is_empty()) {
        let k = chuan_tdp(&t);
        if !ra.iter().any(|(x, _)| *x == k) {
            ra.push((k, t));
        }
    }
    Ok(ra.into_iter().map(|(_, t)| t).collect())
}

/// Kho tệp của cửa (đường dẫn tương đối: hai tiến trình khác thư mục chạy → nhường).
pub(crate) fn kho(p: Option<&std::path::PathBuf>) -> Kq<Option<&Path>> {
    match p {
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        p => Ok(p.map(|p| p.as_path())),
    }
}

/// GET /api/v1/dia-ban/{id}/buoc-1/ngu-canh?moi= — tho.ngu_canh_buoc_1 (quyền xem).
pub async fn ngu_canh(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct DaLam {
        co: bool,
        ten: String,
        sheet: String,
        so_ma: i64,
        so_thua: i64,
    }
    #[derive(Serialize)]
    struct Ra {
        danh_sach: Vec<Muc>,
        tdp_theo_file: String,
        da_lam: DaLam,
    }
    let id = yc.id()?;
    let moi: String = yc.truy_van().chu("moi")?.unwrap_or_default().chars().take(600).collect();
    let kho = kho(yc.app.cau_hinh.kho_tep.as_ref())?;
    let (mut kn, ai) = yc.vao().await?;
    let Some(ten_xa) = sqlx::query_scalar::<_, String>("SELECT ten_xa FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có địa bàn này."));
    };
    kiem_quyen(&mut kn, &ai, id, false).await?;
    let ds = danh_sach(&mut kn, kho, id, &ten_xa).await?;
    // commands.tdp_theo_file
    let goi_y = if moi.is_empty() {
        String::new()
    } else {
        chuan_tdp(&tdp_tu_ten_file(&moi)?)
    };
    let tdp_theo_file = ds
        .iter()
        .find(|d| !goi_y.is_empty() && chuan_tdp(&d.tdp) == goi_y)
        .map(|d| d.tdp.clone())
        .unwrap_or_default();
    let ng = sqlx::query(
        "SELECT n.ten, n.sheet,
                (SELECT count(DISTINCT khoa_ma) FROM da_lam_dong d WHERE d.dia_ban_id = n.dia_ban_id AND d.khoa_ma <> '') AS so_ma,
                (SELECT count(DISTINCT to_thua) FROM da_lam_dong d WHERE d.dia_ban_id = n.dia_ban_id AND d.to_thua <> '') AS so_thua
           FROM da_lam_nguon n WHERE n.dia_ban_id = $1",
    )
    .bind(id)
    .fetch_optional(&mut *kn)
    .await?;
    let da_lam = match ng {
        Some(r) => DaLam {
            co: true,
            ten: r.try_get("ten")?,
            sheet: r.try_get("sheet")?,
            so_ma: r.try_get("so_ma")?,
            so_thua: r.try_get("so_thua")?,
        },
        None => DaLam {
            co: false,
            ten: String::new(),
            sheet: String::new(),
            so_ma: 0,
            so_thua: 0,
        },
    };
    kn.tra(&Ra {
        danh_sach: ds,
        tdp_theo_file,
        da_lam,
    })
    .await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn tdp_tu_log_nhu_python() {
        let t = |s: &str| tdp_tu_log(&J::doc(s).unwrap()).unwrap();
        assert_eq!(t(r#"{"tdp": "  Bích   Động "}"#), "Bích Động");
        assert_eq!(t(r#"{"tdp": "", "doc_file": [{"file": "a/TDP Dục Quang (1).xlsx"}]}"#), "Dục Quang");
        assert_eq!(t(r#"{"doc_file": [{}]}"#), "");
        assert_eq!(t(r#"{"doc_file": ["x"]}"#), "");
        assert_eq!(t(r#"{"doc_file": "abc"}"#), "");
        assert_eq!(t("[1]"), "");
        assert!(tdp_tu_log(&J::doc(r#"{"tdp": 5}"#).unwrap()).is_err());
        assert!(tdp_tu_log(&J::doc(r#"{"tdp": "a", "tdp": "b"}"#).unwrap()).is_err());
        assert!(tdp_tu_log(&J::doc(r#"{"doc_file": [{"file": "a.xlsx", "file": "TDP B.xlsx"}]}"#).unwrap()).is_err());
        assert_eq!(tdp_tu_ten_file("x/TDP Dục Quang_1.xlsx/").unwrap(), "Dục Quang");
        assert!(tdp_tu_log(&J::doc(r#"{"doc_file": {"a": 1}}"#).unwrap()).is_err());
    }
}
