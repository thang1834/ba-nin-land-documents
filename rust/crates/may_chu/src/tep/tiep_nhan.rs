//! GET /api/v1/tiep-nhan/{id}/trang/{trang_id}/anh?canh=&nan= — routers/tiep_nhan.anh_trang + tiep_nhan.jpeg_trang. Bản Rust chỉ phát
//! những ảnh bản Python trả NGUYÊN BYTE: ảnh trang trong kho tệp khi không xoay, không thu nhỏ (`canh`), không nắn (chưa có góc, hay
//! `nan=false`), và bản làm rõ đã có sẵn của trang GT ra hình tấm thẻ (`<kho>/.lam_ro_gt/…`, không xoay). Phải nắn / xoay / thu nhỏ / làm
//! rõ (Pillow / OpenCV — giải nén và ghi JPEG của bản Rust không trùng từng byte) → nhường Python; cùng thứ tự kiểm, cùng câu lỗi.
//! Lượt xem ghi nhật ký `xem_giay_to` như bản Python (BM-7, kho::ghi_xem): GET có ghi, công tắc mặc định về Python.

use hyper::header::{self, HeaderValue};
use sqlx::Row;

use super::bao_cao::{commit, giao_dich};
use super::kho::{ghi_xem, goc as goc_kho, mo};
use super::{TraTep, YeuCau, response_tep};
use crate::ban_web::bam_hex;
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::kiem_quyen;

/// tiep_nhan.THU_MUC_LAM_RO: bản làm rõ trang GT trong kho tệp.
pub(crate) const THU_MUC_LAM_RO: &str = ".lam_ro_gt";
/// tiep_nhan.LECH_THE
const LECH_THE: f64 = 0.08;

/// tiep_nhan._la_the: cỡ ảnh ra tỉ lệ tấm thẻ 85,6 : 54 (lệch dưới LECH_THE).
pub(crate) fn la_the(rong: i32, cao: i32) -> bool {
    if rong == 0 || cao == 0 {
        return false;
    }
    let (lon, nho) = (f64::from(rong.max(cao)), f64::from(rong.min(cao)));
    (lon / nho / (85.6 / 54.0) - 1.0).abs() < LECH_THE
}

/// Tham số `nan: bool = True`: chỉ dạng chắc (true / false / 1 / 0); dạng khác pydantic tự đọc hay báo 422 → nhường.
fn doc_nan(v: Option<&str>) -> Kq<bool> {
    match v {
        None | Some("true" | "1") => Ok(true),
        Some("false" | "0") => Ok(false),
        Some(_) => Err(Loi::Nhuong("nan dạng lạ")),
    }
}

pub async fn anh_trang(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let (id, trang_id) = (yc.so(0)?, yc.so(1)?);
    if yc.tham_so("canh")?.is_some() {
        return Err(Loi::Nhuong("canh: ảnh thu nhỏ do Pillow dựng"));
    }
    let nan = doc_nan(yc.tham_so("nan")?.as_deref())?;
    let (mut kn, ai) = giao_dich(yc).await?;
    let kho = goc_kho(yc)?; // _kho trước khi đọc hồ sơ (503 của bản Python)
    let hs = sqlx::query("SELECT dia_ban_id, ma FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?;
    let Some(hs) = hs else {
        return Err(khong_co("Không có hồ sơ tiếp nhận này (có thể đã bị xóa)."));
    };
    let dia_ban: i64 = hs.try_get("dia_ban_id")?;
    kiem_quyen(&mut kn, &ai, dia_ban, false).await?;
    let t = sqlx::query(
        "SELECT t.ho_so_id, t.loai, t.rong, t.cao, t.xoay, t.goc, p.sha256 FROM tn_trang t LEFT JOIN tep p ON p.id = t.tep_id WHERE t.id = $1",
    )
    .bind(trang_id)
    .fetch_optional(&mut *kn)
    .await?
    .filter(|r| r.try_get::<i64, _>("ho_so_id").ok() == Some(id));
    let Some(t) = t else {
        return Err(khong_co("Trang này không còn trong hồ sơ."));
    };
    let sha: String = t
        .try_get::<Option<String>, _>("sha256")?
        .ok_or(Loi::Nhuong("tệp của trang không có trong bảng tep"))?;
    let mut tep = mo(&kho, &sha)?; // KhoTep.mo: không có trên đĩa → bản Python tải về từ Drive / 404
    let goc = if nan { J::cot(json(&t, "goc")?)? } else { J::Trong };
    let (loai, xoay): (String, i32) = (t.try_get("loai")?, t.try_get("xoay")?);
    let mut con_goc = goc.dung();
    if nan && loai == "GT" && (con_goc || la_the(t.try_get("rong")?, t.try_get("cao")?)) {
        // _duong_lam_ro: mỗi bộ góc một tệp — khóa = 12 ký tự đầu sha256 của json.dumps(goc)
        let khoa = if con_goc {
            let chu = goc.dumps()?;
            if !chu.is_ascii() {
                return Err(Loi::Nhuong("góc có chữ ngoài ASCII"));
            }
            bam_hex(chu.as_bytes()).get(..12).unwrap_or_default().to_string()
        } else {
            "nguyen".to_string()
        };
        let p = kho.join(THU_MUC_LAM_RO).join(&sha[..2]).join(format!("{sha}_{khoa}.jpg"));
        if !std::fs::metadata(&p).is_ok_and(|m| m.is_file()) {
            return Err(Loi::Nhuong("trang GT chưa có bản làm rõ: OpenCV dựng"));
        }
        tep = std::fs::File::open(&p).map_err(|_| Loi::Nhuong("không mở được bản làm rõ"))?;
        con_goc = false;
    }
    if xoay != 0 || con_goc {
        return Err(Loi::Nhuong("trang phải nắn / xoay: Pillow dựng"));
    }
    let ma: Option<String> = hs.try_get("ma")?;
    ghi_xem(&mut kn, &ai, dia_ban, "tn_ho_so", id, &format!("Ảnh trang {loai}"), ma.as_deref()).await?;
    let tl = response_tep(tep, "image/jpeg")?.dau(header::CACHE_CONTROL, HeaderValue::from_static("private, max-age=86400"));
    commit(kn, tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn la_the_va_nan() {
        assert!(la_the(856, 540) && la_the(540, 856) && la_the(900, 540));
        assert!(la_the(100, 150) && !la_the(100, 100) && !la_the(0, 540) && !la_the(1000, 540));
        assert!(doc_nan(None).unwrap() && doc_nan(Some("1")).unwrap() && !doc_nan(Some("false")).unwrap());
        assert!(doc_nan(Some("yes")).is_err() && doc_nan(Some("")).is_err());
    }
}
