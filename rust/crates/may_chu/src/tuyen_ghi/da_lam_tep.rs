//! PUT /api/v1/dia-ban/{id}/da-lam (routers/so_sach.luu_da_lam → so_sach.luu_da_lam_tu_tep): ô Tổng hợp thửa đã xử lý của bản web — file
//! Excel `dau_vao/excel/<tên>` trong cây tệp của địa bàn thành danh sách đã làm (thay cả danh sách, `so_sach.nhap_da_lam` kèm tệp nguồn và
//! người lưu) → {ten, sheet, so_dong, so_ma, so_thua}. Đọc file bằng crate `cau_hinh` (`da_lam::doc_tu_so` — bản Rust của
//! `da_lam.doc_tu_wb`).
//!
//! Nhường Python: file không đọc được hay đọc ra lỗi (thiếu sheet, thiếu cột tờ - thửa, file hỏng — câu lỗi do bản Python viết), file phải
//! qua LibreOffice (khác `.xlsx` / `.xlsm`, ô công thức chưa có giá trị lưu), tệp chỉ còn trên Drive (bản Python tải về), đường dẫn
//! `chuan_duong` từ chối, ô chủ / địa chỉ không phải chữ (Python ghi giá trị khác kiểu vào cột chữ), kho tệp đặt bằng đường dẫn tương đối.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use cau_hinh::bang_tinh;
use cau_hinh::da_lam::{self, Dong, SHEET_MAC_DINH};
use cau_hinh::json::J as JC;
use hyper::StatusCode;
use loi::chu::nfc;
use loi::py::noi_tu;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{chu, chuan_duong, kho_co_byte};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, api};

const DU_LIEU_SAI: &str = "du_lieu_sai";

/// request.app.state.kho_tep của tuyến này: chưa đặt → 503 (câu riêng của so_sach.luu_da_lam).
fn kho(g: &Ghi<'_>) -> Kq<PathBuf> {
    match &g.app.cau_hinh.kho_tep {
        None => Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_co_kho_tep",
            "Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.",
            None,
        )),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

fn sai(ma: &str, cau: &str) -> Loi {
    api(StatusCode::UNPROCESSABLE_ENTITY, ma, cau, Some(("truong", "tep".into())))
}

/// Ô chủ / địa chỉ → cột chữ: None / chữ; kiểu khác → nhường.
fn chu_o(v: &JC) -> Kq<Option<&str>> {
    match v {
        JC::Rong => Ok(None),
        JC::Chu(s) if !s.contains('\0') => Ok(Some(s)),
        _ => Err(Loi::Nhuong("ô chủ / địa chỉ không phải chữ")),
    }
}

/// Đọc file đã làm từ kho tệp (`path` thật) với tên file `ten` → DaLam; mọi lỗi → nhường.
fn doc(path: &Path, ten: &Path, sheet: &str) -> Kq<da_lam::DaLam> {
    let duoi = ten
        .extension()
        .and_then(|e| e.to_str())
        .map(str::to_ascii_lowercase)
        .unwrap_or_default();
    if duoi != "xlsx" && duoi != "xlsm" {
        return Err(Loi::Nhuong("file đã làm phải qua LibreOffice"));
    }
    let mut so = bang_tinh::mo(path).map_err(|_| Loi::Nhuong("không mở được file Excel"))?;
    if so.cong_thuc_chua_tinh().map_err(|_| Loi::Nhuong("không đọc được công thức"))? > 0 {
        return Err(Loi::Nhuong("ô công thức chưa có giá trị lưu (LibreOffice)"));
    }
    let ten_file = ten.file_name().and_then(|t| t.to_str()).unwrap_or_default().to_string();
    da_lam::doc_tu_so(so.as_mut(), sheet, &ten_file, ten).map_err(|_| Loi::Nhuong("đọc file đã làm lỗi (câu của bản Python)"))
}

pub async fn luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        ten: &'a str,
        sheet: &'a str,
        so_dong: usize,
        so_ma: usize,
        so_thua: usize,
    }
    #[derive(Serialize)]
    struct Truoc {
        ten: String,
        sheet: String,
        so_dong: i64,
    }
    let db = g.id()?;
    let mut t = g.than()?;
    let co = t.chu("tep", &chu(1, 600));
    let tep = t.bat_buoc("tep", co);
    let co = t.chu("sheet", &chu(0, 100));
    let sheet = t.mac_dinh("sheet", co, String::new());
    t.xong()?;
    g.dia_ban(db, true).await?;
    let goc = kho(g)?;
    let duong = chuan_duong(&tep)?;
    if !duong.starts_with("dau_vao/excel/") {
        return Err(sai(DU_LIEU_SAI, "Chọn một file Excel trong dau_vao/excel/ của địa bàn."));
    }
    let sheet = Some(noi_tu(&nfc(&sheet)))
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| SHEET_MAC_DINH.to_string());
    let co_tep =
        sqlx::query("SELECT t.id, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
            .bind(db)
            .bind(&duong)
            .fetch_optional(&mut *g.kn)
            .await?;
    let Some(r) = co_tep else {
        return Err(sai(
            "chua_co_tep",
            &format!("Máy chủ chưa có file {duong} của địa bàn — tải file lên trước."),
        ));
    };
    let (tep_id, sha): (i64, String) = (r.try_get("id")?, r.try_get("sha256")?);
    kho_co_byte(&goc, &sha)?; // KhoTep.mo: tệp trên đĩa (đặt lại giờ sửa), chỉ còn trên Drive → nhường
    let that = goc
        .join(sha.get(..2).unwrap_or_default())
        .join(sha.get(2..4).unwrap_or_default())
        .join(&sha);
    let dl = doc(&that, Path::new(&duong), &sheet)?;
    // nhap_da_lam: theo số dòng (nhóm mã rồi nhóm tờ_thửa, gặp sau thắng)
    let mut theo: BTreeMap<u32, &Dong> = BTreeMap::new();
    for (_, ds) in dl.ma.cac().iter().chain(dl.to_thua.cac()) {
        for d in ds {
            theo.insert(d.dong, d);
        }
    }
    for d in theo.values() {
        chu_o(&d.chu)?;
        chu_o(&d.dia_chi)?;
        if d.ma.contains('\0') || d.to_thua.contains('\0') {
            return Err(Loi::Nhuong("ô có NUL"));
        }
    }
    let ten = dl.ten();
    let truoc = sqlx::query("SELECT ten, sheet, so_dong FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?
        .map(|r| -> Kq<Truoc> {
            Ok(Truoc {
                ten: r.try_get("ten")?,
                sheet: r.try_get("sheet")?,
                so_dong: i64::from(r.try_get::<i32, _>("so_dong")?),
            })
        })
        .transpose()?;
    sqlx::query("DELETE FROM da_lam_dong WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("DELETE FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(db)
        .execute(&mut *g.kn)
        .await?;
    for d in theo.values() {
        let k = da_lam::khoa_ma(&d.ma);
        sqlx::query(
            "INSERT INTO da_lam_dong (dia_ban_id, dong, ma, khoa_ma, to_thua, chu, dia_chi) VALUES ($1, $2::integer, $3, $4, $5, $6, $7)",
        )
        .bind(db)
        .bind(i64::from(d.dong))
        .bind(&d.ma)
        .bind((!k.is_empty()).then_some(k))
        .bind((!d.to_thua.is_empty()).then_some(&d.to_thua))
        .bind(chu_o(&d.chu)?)
        .bind(chu_o(&d.dia_chi)?)
        .execute(&mut *g.kn)
        .await?;
    }
    let n = theo.len();
    sqlx::query("INSERT INTO da_lam_nguon (dia_ban_id, ten, sheet, tep_id, so_dong) VALUES ($1, $2, $3, $4, $5::integer)")
        .bind(db)
        .bind(&ten)
        .bind(&dl.sheet)
        .bind(tep_id)
        .bind(i64::try_from(n).unwrap_or(i64::MAX))
        .execute(&mut *g.kn)
        .await?;
    let sau = Ra {
        ten: &ten,
        sheet: &dl.sheet,
        so_dong: n,
        so_ma: dl.ma.dai(),
        so_thua: dl.to_thua.dai(),
    };
    let j = |r: serde_json::Result<String>| r.map_err(|_| Loi::Nhuong("không viết được JSON"));
    let truoc_s = truoc.as_ref().map(|x| j(serde_json::to_string(x))).transpose()?;
    let sau_s = j(serde_json::to_string(&sau))?;
    g.nhat_ky_v("nhap", "da_lam", Some(db.to_string()), truoc_s, Some(sau_s.clone()), Some(db))
        .await?;
    g.phat_v("nhap", "da_lam", &db.to_string(), db, sau_s).await?;
    tra(StatusCode::OK, &sau)
}
