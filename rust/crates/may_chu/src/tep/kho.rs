//! Tải tệp trong kho tệp (trung_tam/kho_tep.KhoTep `<gốc>/<2>/<2>/<sha256>`): tệp / ảnh của đơn (routers/don_dkdd.py, don_mo.py), PDF hồ sơ
//! của một dòng sổ theo dõi (routers/so_theo_doi.py), tệp cho máy thợ (routers/tho.py). Quyền và câu lỗi như bản Python, cùng thứ tự kiểm.
//! Tệp không có trên đĩa (đã dọn khỏi bộ đệm — Python tải về từ Drive — hay mất thật) → nhường; chưa đặt TRUNG_TAM_KHO_TEP (Python 503)
//! → nhường.
//!
//! Tệp / ảnh của đơn, ảnh đơn đang mở, PDF hồ sơ của sổ theo dõi ghi nhật ký lượt xem `xem_giay_to` (BM-7, [`ghi_xem`]): GET có ghi như
//! tep/bao_cao.rs — một giao dịch, commit xong mới phát; công tắc mặc định về Python.

use std::fs::{File, FileTimes};
use std::io::{Read, Seek, SeekFrom};
use std::path::PathBuf;
use std::time::{Duration, SystemTime};

use hyper::header::{self, HeaderName, HeaderValue};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::bao_cao::{commit, giao_dich};
use super::{TraTep, YeuCau, dau_ten_file, file_response, gt, response_tep, xong};
use crate::bang_py::{CAU_XEM_GIAY_TO, KHOA_XEM_GIAY_TO};
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, cam, khong_co};
use crate::tuyen::don::duoc_xem;
use crate::tuyen::so_theo_doi as td;
use crate::xac_thuc::{Ai, kiem_quyen};

/// kho_tep.CHAM_LAI_GIAY: `mo` đặt lại giờ sửa của tệp (thứ tự dọn bộ đệm) tối đa mỗi giờ một lần.
const CHAM_LAI: Duration = Duration::from_secs(3600);
const LA: Loi = Loi::Nhuong("kho tệp không đọc được");

pub(super) fn goc(yc: &YeuCau<'_>) -> Kq<PathBuf> {
    match &yc.app.cau_hinh.kho_tep {
        None => Err(Loi::Nhuong("chưa đặt kho tệp")),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

fn sha_dung(sha: &str) -> bool {
    sha.len() == 64 && sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// KhoTep.mo: tệp trên đĩa, giờ sửa cũ quá một giờ thì đặt lại (os.utime — đặt cả giờ truy cập), rồi mở để đọc. Không có trên đĩa → nhường.
pub(crate) fn mo(goc: &std::path::Path, sha: &str) -> Kq<File> {
    if !sha_dung(sha) {
        return Err(Loi::Nhuong("sha256 không hợp lệ"));
    }
    let p = goc.join(&sha[..2]).join(&sha[2..4]).join(sha);
    let m = std::fs::metadata(&p).map_err(|_| Loi::Nhuong("tệp không có trên đĩa"))?;
    if !m.is_file() {
        return Err(LA);
    }
    let bay_gio = SystemTime::now();
    if m.modified().is_ok_and(|t| bay_gio.duration_since(t).is_ok_and(|d| d > CHAM_LAI)) {
        let _ = File::options()
            .write(true)
            .open(&p)
            .and_then(|f| f.set_times(FileTimes::new().set_accessed(bay_gio).set_modified(bay_gio)));
    }
    File::open(&p).map_err(|_| LA)
}

/// Trần đọc JSON danh sách trong kho vào RAM (#1029): `chia.json` (mã hồ sơ theo người, thụt 1) và danh sách gói hồ sơ
/// (`[đường dẫn, sha256, số byte]` mỗi tệp, JSON gọn). Mỗi mục danh sách ~100 byte nên gói thật đã ghi nhận 6.063 tệp cỡ 0,6 MB JSON; phiên vài nghìn
/// hồ sơ cho `chia.json` cỡ trăm KB. 16 MiB rộng hơn nhu cầu thật hơn chục lần (tới ~100 nghìn tệp / vài trăm nghìn mã)
/// mà tệp hỏng phình bất thường không nạp trọn vào RAM mỗi lượt gọi. Vượt trần → nhường Python như tệp thiếu/hỏng.
pub(crate) const TRAN_JSON_KHO: u64 = 16 * 1024 * 1024;

/// Đọc trọn một tệp JSON nhỏ trong kho nhưng có trần: đọc tối đa `tran + 1` byte, quá `tran` thì nhường Python
/// (`loi_tran`), lỗi đọc cũng nhường (`loi_doc`) — không đổi câu lỗi người dùng thấy.
pub(crate) fn doc_co_tran(f: &mut File, tran: u64, loi_doc: &'static str, loi_tran: &'static str) -> Kq<Vec<u8>> {
    let mut b = Vec::new();
    f.by_ref().take(tran + 1).read_to_end(&mut b).map_err(|_| Loi::Nhuong(loi_doc))?;
    if b.len() as u64 > tran {
        return Err(Loi::Nhuong(loi_tran));
    }
    Ok(b)
}

/// Vài byte đầu của tệp (để đoán kiểu như bản Python), rồi về đầu tệp.
fn dau_tep<const N: usize>(f: &mut File) -> Kq<Vec<u8>> {
    let mut b = Vec::with_capacity(N);
    f.by_ref().take(N as u64).read_to_end(&mut b).map_err(|_| LA)?;
    f.seek(SeekFrom::Start(0)).map_err(|_| LA)?;
    Ok(b)
}

/// nhat_ky.ghi_xem: một dòng `xem_giay_to` cho mỗi (người, đối tượng, loại giấy, giờ) — đúng hai câu của bản Python (bang_py.rs): khóa tư
/// vấn trước (chờ lượt cùng bộ commit), câu thêm sau (ảnh dữ liệu mới thấy dòng lượt kia vừa ghi).
pub(super) async fn ghi_xem(
    kn: &mut PgConnection,
    ai: &Ai,
    dia_ban_id: i64,
    doi_tuong: &str,
    doi_tuong_id: i64,
    giay: &str,
    ma: Option<&str>,
) -> Kq<()> {
    let mut sau = serde_json::Map::new();
    sau.insert("giay".into(), giay.into());
    if let Some(ma) = ma.filter(|m| !m.is_empty()) {
        sau.insert("ma".into(), ma.into());
    }
    let id = doi_tuong_id.to_string();
    sqlx::query(KHOA_XEM_GIAY_TO)
        .bind(ai.nguoi_id)
        .bind(doi_tuong)
        .bind(&id)
        .bind(giay)
        .execute(&mut *kn)
        .await?;
    sqlx::query(CAU_XEM_GIAY_TO)
        .bind(ai.nguoi_id)
        .bind(ai.thiet_bi_id)
        .bind(dia_ban_id)
        .bind(doi_tuong)
        .bind(&id)
        .bind(Json(sau))
        .bind(giay)
        .execute(kn)
        .await?;
    Ok(())
}

/// routers/don_dkdd.FILE_LABELS
fn giay_tep(loai: &str) -> &'static str {
    match loai {
        "don" => "PDF đơn",
        "cccd" => "PDF CCCD",
        "chu_ky" => "Chữ ký",
        "truoc" => "Mặt trước CCCD",
        "sau" => "Mặt sau CCCD",
        _ => "Chữ ký chờ ghép",
    }
}

/// routers/don_mo.IMAGE_LABELS
fn ten_anh(loai: &str) -> &'static str {
    match loai {
        "truoc" => "Mặt trước CCCD",
        "sau" => "Mặt sau CCCD",
        _ => "Chữ ký",
    }
}

/// Câu đọc tệp của đơn theo cột tệp.
macro_rules! cau_tep {
    ($cot:literal) => {
        concat!(
            "SELECT d.ma, d.dia_ban_id, d.nguoi_dung_id, d.",
            $cot,
            " AS tid, t.sha256 FROM don_dkdd d LEFT JOIN tep t ON t.id = d.",
            $cot,
            " WHERE d.id = $1"
        )
    };
}

/// don_dkdd.FILE_KINDS (+ chu_ky_cho): (câu đọc cột tệp, kiểu, tên đuôi).
fn loai_tep(loai: &str) -> Option<(&'static str, &'static str, &'static str)> {
    Some(match loai {
        "don" => (cau_tep!("tep_don_id"), "application/pdf", "GCN.pdf"),
        "cccd" => (cau_tep!("tep_cccd_id"), "application/pdf", "GT.pdf"),
        "chu_ky" => (cau_tep!("tep_chu_ky_id"), "image/png", "chu_ky.png"),
        "truoc" => (cau_tep!("tep_truoc_id"), "image/jpeg", "cccd_truoc.jpg"),
        "sau" => (cau_tep!("tep_sau_id"), "image/jpeg", "cccd_sau.jpg"),
        "chu_ky_cho" => (cau_tep!("chu_ky_cho_tep_id"), "image/png", "chu_ky_cho.png"),
        _ => return None,
    })
}

/// GET /api/v1/don/{id}/tep/{loai} — don_dkdd.tep_don
pub async fn tep_don(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let loai = yc.phan(1)?;
    let (cau, mut kieu, mut duoi) = loai_tep(loai).ok_or(Loi::Nhuong("loại tệp lạ (FastAPI trả 422)"))?;
    let (mut gd, ai) = giao_dich(yc).await?;
    duoc_xem(&mut gd, &ai, id).await?;
    let goc = goc(yc)?;
    let r = sqlx::query(cau)
        .bind(id)
        .fetch_optional(&mut *gd)
        .await?
        .ok_or(Loi::Nhuong("đơn vừa bị xóa"))?;
    if r.try_get::<Option<i64>, _>("tid")?.is_none_or(|t| t == 0) {
        return Err(khong_co("Đơn này chưa có tệp đó."));
    }
    let ma: String = r.try_get("ma")?;
    let sha: Option<String> = r.try_get("sha256")?;
    let mut f = mo(&goc, &sha.ok_or(Loi::Nhuong("tệp của đơn không có trong bảng tep"))?)?;
    if loai == "chu_ky_cho" && dau_tep::<3>(&mut f)? == b"\xff\xd8\xff" {
        (kieu, duoi) = ("image/jpeg", "chu_ky_cho.jpg");
    }
    let ten = if matches!(loai, "don" | "cccd") {
        format!("{ma} - {duoi}")
    } else {
        duoi.to_string()
    };
    // PDF đơn / CCCD của người khác: không đệm, lần xem lại cũng tới máy chủ (27/11/2026)
    let khac = matches!(loai, "don" | "cccd") && r.try_get::<Option<i64>, _>("nguoi_dung_id")? != Some(ai.nguoi_id);
    let luu = if khac { "private, no-store" } else { "private, max-age=600" };
    ghi_xem(&mut gd, &ai, r.try_get("dia_ban_id")?, "don_dkdd", id, giay_tep(loai), Some(&ma)).await?;
    let tl = response_tep(f, kieu)?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static(luu))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static("sandbox"))
        .dau(
            header::CONTENT_DISPOSITION,
            gt(&dau_ten_file(&ten, "inline"))?, // filename ASCII + filename* UTF-8 (#1041)
        );
    commit(gd, tl)
}

/// GET /api/v1/don-mo/{id}/anh/{loai} — don_mo.xem_anh
pub async fn anh_don_mo(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let loai = yc.phan(1)?;
    if !matches!(loai, "truoc" | "sau" | "chu_ky") {
        return Err(Loi::Nhuong("loại ảnh lạ (FastAPI trả 422)"));
    }
    let (mut gd, ai) = giao_dich(yc).await?;
    let goc = goc(yc)?;
    let r = sqlx::query("SELECT dia_ban_id, anh FROM don_mo WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *gd)
        .await?;
    // đơn đang mở của ai cũng được, quyền xem ở địa bàn (27/11/2026)
    let Some(r) = r else {
        return Err(khong_co("Không có đơn đang mở này."));
    };
    let dia_ban_id: i64 = r.try_get("dia_ban_id")?;
    kiem_quyen(&mut gd, &ai, dia_ban_id, false).await?;
    let anh = J::cot(json(&r, "anh")?)?;
    let goc_anh = match &anh {
        J::Dict(_) => anh.lay(loai),
        v if !v.dung() => &J::Trong, // `d.anh or {}`
        _ => return Err(Loi::Nhuong("anh của đơn đang mở dạng lạ")),
    };
    if !goc_anh.dung() {
        return Err(khong_co("Đơn chưa có ảnh này."));
    }
    let J::Chu(sha) = goc_anh.lay("sha256") else {
        return Err(Loi::Nhuong("ảnh của đơn đang mở dạng lạ"));
    };
    if !goc_anh.la_dict() {
        return Err(Loi::Nhuong("ảnh của đơn đang mở dạng lạ"));
    }
    let mut f = mo(&goc, sha)?;
    let kieu = if dau_tep::<4>(&mut f)? == b"\x89PNG" {
        "image/png"
    } else {
        "image/jpeg"
    };
    ghi_xem(&mut gd, &ai, dia_ban_id, "don_mo", id, ten_anh(loai), None).await?;
    let tl = response_tep(f, kieu)?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"))
        .dau(HeaderName::from_static("x-banin-sha256"), gt(sha)?);
    commit(gd, tl)
}

/// GET /api/v1/so-theo-doi/{id}/ho-so/tep/{tep_id} — so_theo_doi.tep_ho_so
pub async fn tep_ho_so(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let (id, tep_id) = (yc.so(0)?, yc.so(1)?);
    let (mut gd, ai) = giao_dich(yc).await?;
    let (ma, _, ho_so_id) = td::ho_so_cua_dong(&mut gd, &ai, id).await?;
    let Some(t) = td::tep_ho_so(&mut gd, ho_so_id).await?.into_iter().find(|t| t.id == tep_id) else {
        return Err(khong_co("Hồ sơ của dòng này không có file đó — mở lại hộp Xem hồ sơ."));
    };
    let f = mo(&goc(yc)?, &t.sha256)?;
    let dia_ban_id: i64 = sqlx::query_scalar("SELECT dia_ban_id FROM theo_doi_thua WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *gd)
        .await?;
    ghi_xem(&mut gd, &ai, dia_ban_id, "theo_doi_thua", id, "PDF hồ sơ", Some(&ma)).await?;
    // PDF hồ sơ hiện inline: CSP sandbox + nosniff như tệp đơn (#1033, so_theo_doi.tep_ho_so)
    let tl = file_response(f, "application/pdf", Some(("inline", &t.ten)))?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, max-age=600"))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static("sandbox"));
    commit(gd, tl)
}

/// may_tho.CAU_TEP_KHONG_CUA_VIEC
const CAU_TEP_KHONG_CUA_VIEC: &str = "Khóa máy thợ chỉ tải được tệp của việc máy này đang giữ.";

/// Thiết bị là máy thợ mà tệp không nằm trong gói của việc nào nó đang giữ (đang làm, chưa hết hạn thuê) — may_tho.tep_cua_viec_dang_giu.
const TEP_NGOAI_VIEC: &str = "SELECT t.loai = 'tho' AND NOT EXISTS (
    SELECT 1 FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id
     WHERE vt.sha256 = $2 AND v.thiet_bi_nhan_id = t.id AND v.trang_thai = 'dang_lam' AND v.han_thue > now())
  FROM thiet_bi t WHERE t.id = $1";

/// GET /api/v1/tho/tep/{sha256} — tho.tai_tep (quản trị viên / máy thợ: chỉ tệp của việc đang giữ, BM-6)
pub async fn tep_tho(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let sha = yc.phan(0)?;
    if !sha_dung(sha) {
        return Err(Loi::Nhuong("sha256 sai dạng (Python trả 422)"));
    }
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let goc = goc(yc)?;
    let ngoai: bool = sqlx::query_scalar(TEP_NGOAI_VIEC)
        .bind(ai.thiet_bi_id)
        .bind(sha)
        .fetch_one(&mut *kn)
        .await?;
    if ngoai {
        return Err(cam(CAU_TEP_KHONG_CUA_VIEC));
    }
    // máy thợ giữ tệp chỉ qua việc đọc phiếu: chỉ phát ảnh người dùng vừa gửi (thư mục tạm), không bao giờ một tệp của kho tệp thường
    let chi_phieu: bool = sqlx::query_scalar(crate::viec_tam::SQL_CHI_PHIEU)
        .bind(sha)
        .bind(ai.thiet_bi_id)
        .fetch_one(&mut *kn)
        .await?;
    if chi_phieu {
        let p = crate::viec_tam::duong(&goc, sha).ok_or(LA)?;
        if !std::fs::symlink_metadata(&p).is_ok_and(|m| m.is_file()) {
            return Err(Loi::Nhuong("tệp của việc đọc phiếu không có ở thư mục tạm (Python trả 404)"));
        }
        let tl = file_response(File::open(&p).map_err(|_| LA)?, "application/octet-stream", None)?
            .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"))
            .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"));
        xong(kn).await?;
        return Ok(tl);
    }
    // không có trong kho tệp: tệp của việc đọc phiếu đang làm thì lấy ở thư mục tạm `.viec_tam/` (crate::viec_tam — 02/12/2026)
    let f = match mo(&goc, sha) {
        Err(Loi::Nhuong(_))
            if sqlx::query_scalar::<_, bool>(crate::viec_tam::SQL_CUA_VIEC)
                .bind(sha)
                .fetch_one(&mut *kn)
                .await? =>
        {
            let p = crate::viec_tam::duong(&goc, sha).ok_or(LA)?;
            if !std::fs::symlink_metadata(&p).is_ok_and(|m| m.is_file()) {
                return Err(Loi::Nhuong("tệp không có trên đĩa"));
            }
            File::open(&p).map_err(|_| LA)?
        }
        r => r?,
    };
    let tl = file_response(f, "application/octet-stream", None)?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"));
    xong(kn).await?;
    Ok(tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn mo_dat_lai_gio_sua_cu() {
        let goc = std::env::temp_dir().join(format!("banin_kho_mo_{}", std::process::id()));
        let sha = "ab".repeat(32);
        let p = goc.join("ab").join("ab").join(&sha);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(&p, b"\x89PNGx").unwrap();
        let cu = SystemTime::now() - Duration::from_secs(7200);
        File::options().write(true).open(&p).unwrap().set_modified(cu).unwrap();
        let mut f = mo(&goc, &sha).unwrap();
        assert!(std::fs::metadata(&p).unwrap().modified().unwrap() > cu + Duration::from_secs(3600));
        assert_eq!(dau_tep::<4>(&mut f).unwrap(), b"\x89PNG");
        let mut ca = Vec::new();
        f.read_to_end(&mut ca).unwrap();
        assert_eq!(ca, b"\x89PNGx");
        assert!(mo(&goc, &"cd".repeat(32)).is_err() && mo(&goc, "AB").is_err());
        let _ = std::fs::remove_dir_all(&goc);
    }

    #[test]
    fn doc_co_tran_1029() {
        // #1029: đúng trần thì đọc trọn như cũ, hơn trần một byte thì nhường Python (không đọc phần còn lại).
        let p = std::env::temp_dir().join(format!("banin_kho_tran_{}", std::process::id()));
        std::fs::write(&p, b"[1,2,3,4]").unwrap(); // 9 byte
        let doc = |tran| doc_co_tran(&mut File::open(&p).unwrap(), tran, "lỗi đọc", "vượt trần");
        assert_eq!(doc(9).unwrap(), b"[1,2,3,4]");
        assert_eq!(doc(TRAN_JSON_KHO).unwrap(), b"[1,2,3,4]");
        assert!(matches!(doc(8), Err(Loi::Nhuong("vượt trần"))));
        std::fs::write(&p, b"").unwrap();
        assert_eq!(doc(0).unwrap(), b"");
        let _ = std::fs::remove_file(&p);
    }
}
