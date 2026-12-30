//! routers/tho.py phần tải tệp của người dùng: ảnh cắt dòng mã trong kế hoạch đổi tên của một việc (`GET /viec/{id}/anh/{sha256}`), tải
//! một file của cây tệp địa bàn (`GET /dia-ban/{id}/tep/tai` — mỗi lượt một dòng nhật ký `tai_ve`, GET có ghi như tep/bao_cao.rs).
//!
//! Nhường Python: Range, chưa đặt kho tệp (503), tệp không có trên đĩa (Python tải về từ Drive hay 404 `chua_co_tep`), `phu_quy_chu` với
//! danh sách phân loại của một phiên (bản xlsx phủ quy chủ dựng bằng openpyxl — trung_tam/phan_loai_sheet.py), tham số truy vấn thiếu /
//! lặp / dạng bool lạ (FastAPI tự đọc), `ket_qua` của việc dạng lạ (bản Python lỗi 500).

use hyper::header::{self, HeaderValue};
use sqlx::Row;
use sqlx::types::Json;

use super::bao_cao::{commit, giao_dich};
use super::kho::{goc, mo};
use super::{TraTep, YeuCau, dau_ten_file, file_response, gt, xong};
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::kiem_quyen;

/// GET /api/v1/viec/{id}/anh/{sha256} — tho.anh_ke_hoach (quyền xem địa bàn của việc).
pub async fn anh_ke_hoach(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let id = yc.so(0)?;
    let sha = yc.phan(1)?;
    let (mut kn, ai) = yc.vao().await?;
    let Some(r) = sqlx::query("SELECT dia_ban_id, ket_qua FROM viec WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có việc này."));
    };
    kiem_quyen(&mut kn, &ai, r.try_get("dia_ban_id")?, false).await?;
    if !co_anh(&J::cot(json(&r, "ket_qua")?)?, sha)? {
        return Err(khong_co("Kế hoạch của việc này không có ảnh đó."));
    }
    let tl = file_response(mo(&goc(yc)?, sha)?, "image/jpeg", None)?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, max-age=86400"));
    xong(kn).await?;
    Ok(tl)
}

/// `sha256 in {d.get('anh') for d in (v.ket_qua or {}).get('ke_hoach') or ()}`; dạng làm bản Python lỗi (không phải dict, dòng không phải
/// dict, ảnh là list / dict — không băm được) → nhường.
fn co_anh(ket_qua: &J, sha: &str) -> Kq<bool> {
    const LA: Loi = Loi::Nhuong("kế hoạch của việc dạng lạ");
    let kh = match ket_qua {
        v if !v.dung() => &J::Trong,
        J::Dict(_) => ket_qua.lay("ke_hoach"),
        _ => return Err(LA),
    };
    let ds: &[J] = match kh {
        v if !v.dung() => &[],
        J::Ds(ds) => ds,
        _ => return Err(LA),
    };
    let mut co = false;
    for d in ds {
        match (d, d.lay("anh")) {
            (J::Dict(_), J::Ds(_) | J::Dict(_)) | (J::Trong | J::Dung(_) | J::So(_) | J::Chu(_) | J::Ds(_), _) => return Err(LA),
            (_, J::Chu(s)) => co |= s == sha,
            _ => {}
        }
    }
    Ok(co)
}

/// tho.CLASSIFICATION_RE `^dot/([^/]+)/phan_loai/PHAN_LOAI_DAT\.xlsx$` (`$` của Python khớp cả trước một `\n` cuối).
fn la_phan_loai(duong: &str) -> bool {
    let d = duong.strip_suffix('\n').unwrap_or(duong);
    d.strip_prefix("dot/")
        .and_then(|d| d.strip_suffix("/phan_loai/PHAN_LOAI_DAT.xlsx"))
        .is_some_and(|ma| !ma.is_empty() && !ma.contains('/'))
}

/// Tham số `bool` của FastAPI: thiếu → mặc định; `true` / `1` / `false` / `0` đọc được, dạng khác (pydantic nhận thêm yes / on…) → nhường.
fn bool_truy_van(gt: Option<&str>) -> Kq<bool> {
    match gt {
        None => Ok(false),
        Some("true" | "1") => Ok(true),
        Some("false" | "0") => Ok(false),
        Some(_) => Err(Loi::Nhuong("tham số bool dạng lạ")),
    }
}

/// GET /api/v1/dia-ban/{id}/tep/tai?duong=&phu_quy_chu= — tho.tai_tep_dia_ban (quyền xem).
pub async fn tai_tep_dia_ban(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let id = yc.so(0)?;
    let duong = yc.tham_so("duong")?.ok_or(Loi::Nhuong("thiếu duong (FastAPI trả 422)"))?;
    let phu = bool_truy_van(yc.tham_so("phu_quy_chu")?.as_deref())?;
    let (mut gd, ai) = giao_dich(yc).await?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *gd)
        .await?;
    if co.is_none() {
        return Err(khong_co("Không có địa bàn này."));
    }
    kiem_quyen(&mut gd, &ai, id, false).await?;
    let Some(r) =
        sqlx::query("SELECT d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
            .bind(id)
            .bind(&duong)
            .fetch_optional(&mut *gd)
            .await?
    else {
        return Err(khong_co("Địa bàn không có file này trên máy chủ."));
    };
    let ten_day: String = r.try_get("duong")?;
    if phu && la_phan_loai(&ten_day) {
        return Err(Loi::Nhuong("bản phủ quy chủ (xlsx dựng ở bản Python)"));
    }
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES ($1, $2, $3, 'tai_ve', 'tep_dia_ban', $4, 'null'::jsonb, $5)",
    )
    .bind(ai.nguoi_id)
    .bind(ai.thiet_bi_id)
    .bind(id)
    .bind(id.to_string())
    .bind(Json(serde_json::json!({ "tep": ten_day })))
    .execute(&mut *gd)
    .await?;
    let f = mo(&goc(yc)?, &r.try_get::<String, _>("sha256")?)?;
    // Path(r[0]).name: phần sau `/` cuối (đường dẫn đã chuẩn hóa — không `\`, không `/` cuối)
    let ten = ten_day.rsplit('/').next().unwrap_or_default();
    if ten.is_empty() || ten == "." || ten == ".." {
        return Err(Loi::Nhuong("tên file lạ"));
    }
    // Header tải về như bản Python `_dau_tai_ve` (filename ASCII + filename* UTF-8), không chép
    // FileResponse(filename=…) chỉ có filename* khi tên có dấu (docs/quy-uoc-ten-file.md, #1041).
    let tl = file_response(f, "application/octet-stream", None)?
        .dau(header::CONTENT_DISPOSITION, gt(&dau_ten_file(ten, "attachment"))?)
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"));
    commit(gd, tl)
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        J::doc(s).unwrap()
    }

    #[test]
    fn anh_trong_ke_hoach_nhu_python() {
        let s = "a".repeat(64);
        assert!(co_anh(&j(&format!(r#"{{"ke_hoach": [{{"anh": null}}, {{"anh": "{s}"}}]}}"#)), &s).unwrap());
        for v in [
            "null",
            "{}",
            "[]",
            "0",
            r#"{"ke_hoach": null}"#,
            r#"{"ke_hoach": []}"#,
            r#"{"ke_hoach": [{}, {"anh": 1}]}"#,
        ] {
            assert!(!co_anh(&j(v), &s).unwrap(), "{v}");
        }
        for v in [
            "[1]",
            r#""x""#,
            r#"{"ke_hoach": {"a": 1}}"#,
            r#"{"ke_hoach": "ab"}"#,
            r#"{"ke_hoach": [1]}"#,
            r#"{"ke_hoach": [{"anh": []}]}"#,
        ] {
            assert!(co_anh(&j(v), &s).is_err(), "{v}");
        }
    }

    #[test]
    fn dau_ten_file_rfc5987_nhu_python() {
        // Cùng kỳ vọng với tests/may_chu_trung_tam/test_dau_tai_ve.py (trung_tam/dau_tep.py).
        assert_eq!(
            dau_ten_file("Mỏ Thổ phân loại đất.xlsx", "attachment"),
            "attachment; filename=\"Mo Tho phan loai dat.xlsx\"; filename*=UTF-8''M%E1%BB%8F%20Th%E1%BB%95%20ph%C3%A2n%20lo%E1%BA%A1i%20%C4%91%E1%BA%A5t.xlsx"
        );
        assert_eq!(
            dau_ten_file("PHAN_LOAI_DAT.xlsx", "attachment"),
            "attachment; filename=\"PHAN_LOAI_DAT.xlsx\"; filename*=UTF-8''PHAN_LOAI_DAT.xlsx"
        );
        assert_eq!(
            dau_ten_file("Tờ \"a\" b.xlsx", "attachment"),
            "attachment; filename=\"To a b.xlsx\"; filename*=UTF-8''T%E1%BB%9D%20%22a%22%20b.xlsx"
        );
        assert!(dau_ten_file("\"\\\r\n", "attachment").starts_with("attachment; filename=\"tai_ve\";"));
        // Gói ZIP (tep/chia.rs, tep/ho_so.rs) và xem tệp đơn inline (tep/kho.rs) cùng mẫu — trước chỉ có filename* (#1041).
        assert_eq!(
            dau_ten_file("Gói hồ sơ Mỏ Thổ.zip", "attachment"),
            "attachment; filename=\"Goi ho so Mo Tho.zip\"; filename*=UTF-8''G%C3%B3i%20h%E1%BB%93%20s%C6%A1%20M%E1%BB%8F%20Th%E1%BB%95.zip"
        );
        assert_eq!(
            dau_ten_file("Đơn ĐKĐĐ - GCN.pdf", "inline"),
            "inline; filename=\"Don DKDD - GCN.pdf\"; filename*=UTF-8''%C4%90%C6%A1n%20%C4%90K%C4%90%C4%90%20-%20GCN.pdf"
        );
        // Báo cáo / thông báo (tep/bao_cao.rs), bộ cài / gói mã (tep/ban_app.rs, tep/ban_tho.rs)
        // attachment và PDF hồ sơ sổ theo dõi inline (tep/kho.rs) qua file_response cùng mẫu —
        // trước tên có dấu chỉ có filename*, thiếu bản ASCII dự phòng (#1041).
        assert_eq!(
            dau_ten_file("Báo cáo Mỏ Thổ.xlsx", "attachment"),
            "attachment; filename=\"Bao cao Mo Tho.xlsx\"; filename*=UTF-8''B%C3%A1o%20c%C3%A1o%20M%E1%BB%8F%20Th%E1%BB%95.xlsx"
        );
        assert_eq!(
            dau_ten_file("Thông báo kết quả ĐKĐĐ.docx", "attachment"),
            "attachment; filename=\"Thong bao ket qua DKDD.docx\"; filename*=UTF-8''Th%C3%B4ng%20b%C3%A1o%20k%E1%BA%BFt%20qu%E1%BA%A3%20%C4%90K%C4%90%C4%90.docx"
        );
        assert_eq!(
            dau_ten_file("Hồ sơ GCN - Nguyễn Văn Đức.pdf", "inline"),
            "inline; filename=\"Ho so GCN - Nguyen Van Duc.pdf\"; filename*=UTF-8''H%E1%BB%93%20s%C6%A1%20GCN%20-%20Nguy%E1%BB%85n%20V%C4%83n%20%C4%90%E1%BB%A9c.pdf"
        );
        assert_eq!(
            dau_ten_file("BaNin_0.2.0_x64-setup.exe", "attachment"),
            "attachment; filename=\"BaNin_0.2.0_x64-setup.exe\"; filename*=UTF-8''BaNin_0.2.0_x64-setup.exe"
        );
        // Xuất Excel nhật ký (tuyen_ghi/nhat_ky_xuat.rs) + báo cáo ngày: tên ASCII cũng đủ hai bản (Kiểm tổng #760).
        assert_eq!(
            dau_ten_file("nhat_ky_2026-12-25_1810.xlsx", "attachment"),
            "attachment; filename=\"nhat_ky_2026-12-25_1810.xlsx\"; filename*=UTF-8''nhat_ky_2026-12-25_1810.xlsx"
        );
        assert_eq!(
            dau_ten_file("BAO_CAO_CONG_VIEC.xlsx", "attachment"),
            "attachment; filename=\"BAO_CAO_CONG_VIEC.xlsx\"; filename*=UTF-8''BAO_CAO_CONG_VIEC.xlsx"
        );
    }

    #[test]
    fn phan_loai_va_bool() {
        assert!(la_phan_loai("dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx") && la_phan_loai("dot/p 1/phan_loai/PHAN_LOAI_DAT.xlsx\n"));
        for d in [
            "dot//phan_loai/PHAN_LOAI_DAT.xlsx",
            "dot/a/b/phan_loai/PHAN_LOAI_DAT.xlsx",
            "dot/a/phan_loai/phan_loai_dat.xlsx",
        ] {
            assert!(!la_phan_loai(d), "{d}");
        }
        assert!(!bool_truy_van(None).unwrap());
        assert!(bool_truy_van(Some("1")).unwrap() && !bool_truy_van(Some("false")).unwrap());
        assert!(bool_truy_van(Some("yes")).is_err());
    }
}
