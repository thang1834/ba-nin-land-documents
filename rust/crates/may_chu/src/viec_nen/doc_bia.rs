//! Thân việc nền `doc_bia` bằng Rust (= `tiep_nhan.lam_doc_bia` + `doc_bia_nen` + `ghi_goi_y`): đọc mã từ bìa (trang GCN 1) của
//! hồ sơ Tiếp nhận, ghi gợi ý mã, xóa việc khỏi bảng; bìa đổi trong lúc đọc mà vẫn cần đọc → xếp lượt mới. Đọc mã chạy
//! `banin-ocr --bia` (crate `ocr`, đích gnu — nạp onnxruntime động, bộ musl của máy chủ không nạp được) làm tiến trình con như
//! tuyến `doc-vung` của cửa (`tuyen_ghi/tiep_nhan_doc_vung.rs`): cùng biến `BANIN_CUA_OCR` / `BANIN_CUA_OCR_ORT` /
//! `BANIN_CUA_OCR_MO_HINH` (đường dẫn tuyệt đối, cài bằng `cai_ocr.sh`), môi trường tiến trình con đã xóa, chỉ giữ biến hệ
//! thống cần để nạp thư viện.
//!
//! Giao cả việc cho bản Python trước khi ghi gì khi: chưa đặt đủ `BANIN_CUA_OCR*`; trang bìa có góc nắn (`goc` — bản Python nắn
//! bằng Pillow / OpenCV) hay độ xoay không phải bội 90; tệp bìa không có trên đĩa (bản Python tải về từ Drive); chạy song song
//! so bìa đang bật (`TRUNG_TAM_ANH_SO` có `bia` — lượt xếp lại phải kèm việc so); `banin-ocr` không khởi chạy được / không nạp
//! được onnxruntime hay mô hình / quá hạn / trả dòng lạ / ảnh bản Rust chưa chắc đọc như bản Python (`nhuong`) / không mở được
//! ảnh (bản Python đọc bằng Pillow, lỗi thì ghi `bien_the_loi` như cũ). Hạn một lượt [`HAN_OCR`]: việc nền không bị hạn tuyến,
//! nhưng thuê việc là 1.800 giây — quá hạn thì giao Python đọc lại thay vì treo việc.
//!
//! Khác bản Python đã biết: ảnh xoay (`xoay`) đọc thẳng điểm ảnh đã chuyển vị, bản Python ghi lại JPEG q92 rồi mới đọc (chữ có
//! thể lệch rất ít, như tuyến doc-vung); JPEG giải nén bằng crate `image` khác libjpeg-turbo ở vài phần trăm điểm ảnh. Tiền xử
//! lý ảnh mã (`config.TIEN_XU_LY_ANH_MA`, mặc định tắt trong repo) bản Rust không làm — bật nó trong `scripts/config.py` thì
//! thân này đọc thiếu lượt tiền xử lý.

use std::path::PathBuf;
use std::time::Duration;

use serde_json::{Value, json};
use sqlx::{Connection, PgConnection, Row};
use tokio::sync::watch;

use super::lam_viec::{KqThan, Nen, bao_loi, goc_kho};
use super::{Kq, Thoat};
use crate::viec_chung::{self, DaNhan};

/// Câu báo lỗi xin thử lại của `lam_doc_bia` khi hỏng bất ngờ.
const CAU_LOI: &str = "Máy chủ gặp lỗi khi đọc mã từ bìa — báo quản trị viên.";
/// Hạn một lượt `banin-ocr --bia` (nạp mô hình + tối đa 7 biến thể): dưới hạn thuê việc 1.800 giây.
const HAN_OCR: Duration = Duration::from_secs(300);
/// Biến môi trường giữ lại cho tiến trình con (như tuyến doc-vung).
const BIEN_GIU: [&str; 7] = ["PATH", "SystemRoot", "SYSTEMROOT", "windir", "TEMP", "TMP", "TMPDIR"];

/// Kết quả đọc mã (`goi_y_ma.doc_ma`): mã, cần kiểm, ứng viên, lý do.
struct KqMa {
    ma: Option<String>,
    can_kiem: bool,
    ung_vien: Vec<String>,
    ly_do: String,
}

/// `tham_so.ho_so_id` của bản Python: chỉ số nguyên mới đọc (`isinstance(…, int)` — JSON true/false là int 1/0 của Python).
fn ho_so_id(tham_so: &Value) -> Option<i64> {
    match tham_so.get("ho_so_id") {
        Some(Value::Number(n)) => n.as_i64(),
        Some(Value::Bool(b)) => Some(i64::from(*b)),
        _ => None,
    }
}

/// tiep_nhan.anh_so_bat('bia'): TRUNG_TAM_ANH_SO có mục 'bia' (mục mặc định của '1' chỉ có 'gt').
fn anh_so_bia_bat() -> bool {
    std::env::var("TRUNG_TAM_ANH_SO")
        .map(|s| s.split(',').any(|x| x.trim() == "bia"))
        .unwrap_or(false)
}

/// Đường dẫn của `banin-ocr` trên máy chủ (như tuyến doc-vung): chưa đặt đủ / không tuyệt đối → None (giao Python).
struct Ocr {
    tep: PathBuf,
    ort: PathBuf,
    mo_hinh: PathBuf,
}

fn ocr() -> Option<Ocr> {
    let lay = |k: &str| std::env::var_os(k).map(PathBuf::from).filter(|p| p.is_absolute());
    Some(Ocr {
        tep: lay("BANIN_CUA_OCR")?,
        ort: lay("BANIN_CUA_OCR_ORT")?,
        mo_hinh: lay("BANIN_CUA_OCR_MO_HINH")?,
    })
}

/// Chạy `banin-ocr --bia` trên tệp bìa → kết quả đọc mã; mọi dạng chưa chắc trùng bản Python → Err(lý do giao Python).
async fn chay_ocr(o: &Ocr, tep: &std::path::Path, xoay: i32) -> Result<KqMa, String> {
    let mut lenh = tokio::process::Command::new(&o.tep);
    lenh.env_clear();
    for k in BIEN_GIU {
        if let Some(v) = std::env::var_os(k) {
            lenh.env(k, v);
        }
    }
    lenh.arg("--ort")
        .arg(&o.ort)
        .arg("--mo-hinh")
        .arg(&o.mo_hinh)
        .args(["--luong", "2", "--bia", "--xoay", &xoay.to_string()])
        .arg(tep)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .kill_on_drop(true);
    let con = lenh.spawn().map_err(|_| "banin-ocr không khởi chạy được".to_string())?;
    let ra = match tokio::time::timeout(HAN_OCR, con.wait_with_output()).await {
        Ok(Ok(ra)) if ra.status.success() => ra,
        Ok(_) => return Err("banin-ocr thoát lỗi / bị giết".into()),
        Err(_) => return Err("banin-ocr quá hạn (tiến trình con bị giết)".into()),
    };
    let dong: Value = String::from_utf8_lossy(&ra.stdout)
        .lines()
        .next()
        .and_then(|d| serde_json::from_str(d).ok())
        .ok_or("banin-ocr trả dòng lạ")?;
    if dong.get("nhuong").is_some() {
        return Err("banin-ocr: ảnh bản Rust chưa chắc đọc như bản Python".into());
    }
    if dong.get("loi").is_some() {
        return Err("banin-ocr: không mở được ảnh (bản Python đọc bằng Pillow)".into());
    }
    let ma = match dong.get("ma") {
        Some(Value::Null) => None,
        Some(Value::String(s)) => Some(s.clone()),
        _ => return Err("banin-ocr trả mã lạ".into()),
    };
    let ung_vien: Vec<String> = match dong.get("ung_vien").and_then(Value::as_array) {
        Some(a) if a.iter().all(Value::is_string) => a.iter().filter_map(Value::as_str).map(str::to_string).collect(),
        _ => return Err("banin-ocr trả ứng viên lạ".into()),
    };
    Ok(KqMa {
        ma,
        can_kiem: dong.get("can_kiem").and_then(Value::as_bool).ok_or("banin-ocr trả can_kiem lạ")?,
        ung_vien,
        ly_do: dong
            .get("ly_do")
            .and_then(Value::as_str)
            .ok_or("banin-ocr trả ly_do lạ")?
            .to_string(),
    })
}

/// lich_su.dat(nguon='tu_dong'): biến phiên banin.* cho trigger lịch sử + nhật ký, trong giao dịch ghi gợi ý.
async fn dat_lich_su(kn: &mut PgConnection) -> Result<(), sqlx::Error> {
    let mut b = [0u8; 16];
    if getrandom::fill(&mut b).is_err() {
        let n = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos());
        b[..16].copy_from_slice(&n.to_le_bytes());
    }
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let luot: String = b.iter().map(|x| format!("{x:02x}")).collect();
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', '', true), set_config('banin.email', '', true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                set_config('banin.luot', $1, true), set_config('banin.bo_them', '', true)",
    )
    .bind(luot)
    .execute(&mut *kn)
    .await?;
    Ok(())
}

enum GhiKq {
    /// Đã ghi / không đổi / bìa đã đổi: sang giao dịch cuối.
    Tiep,
    /// Dạng lạ chưa ghi gì: giao cả việc cho bản Python.
    GiaoPython(String),
    /// Lỗi CSDL trước commit: báo lỗi việc như lỗi không lường của bản Python.
    Loi,
    /// Commit hỏng: không biết đã ghi hay chưa — không báo lỗi đè.
    Hong(String),
}

/// doc_bia_nen phần ghi + ghi_goi_y: khóa hồ sơ, bìa đổi (bia_rev khác) thì bỏ kết quả; luôn ghi ma_goi_y / ứng viên / lý do,
/// đặt làm mã khi mã chưa do người / điện thoại đặt và hồ sơ chưa chuyển; kết quả như cũ thì không tăng rev.
async fn ghi_goi_y(kn: &mut PgConnection, v: &DaNhan, ho_so_id: i64, bia_rev: i32, kq: &KqMa) -> GhiKq {
    let mut gd = match kn.begin().await {
        Ok(gd) => gd,
        Err(_) => return GhiKq::Loi,
    };
    let lam = async {
        dat_lich_su(&mut gd).await?;
        let h = sqlx::query(
            "SELECT dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai, bia_rev, ma_goi_y, ma_ung_vien,
                    ly_do_kiem, ma, khoa_ma, can_kiem, ma_nguon
               FROM tn_ho_so WHERE id = $1 FOR UPDATE",
        )
        .bind(ho_so_id)
        .fetch_optional(&mut *gd)
        .await?;
        let Some(h) = h else { return Ok(GhiKq::Tiep) };
        if h.try_get::<i32, _>("bia_rev")? != bia_rev {
            return Ok(GhiKq::Tiep);
        }
        let ung_cu: Value = h.try_get("ma_ung_vien")?;
        if !ung_cu.is_array() && !ung_cu.is_null() {
            return Ok(GhiKq::GiaoPython("ma_ung_vien dạng lạ".into()));
        }
        let ma_goi_y_cu: Option<String> = h.try_get("ma_goi_y")?;
        let ly_do_cu: String = h.try_get("ly_do_kiem")?;
        let ma_cu: Option<String> = h.try_get("ma")?;
        let khoa_cu: Option<String> = h.try_get("khoa_ma")?;
        let can_kiem_cu: bool = h.try_get("can_kiem")?;
        let ma_nguon_cu: String = h.try_get("ma_nguon")?;
        let trang_thai: String = h.try_get("trang_thai")?;

        let ma = kq.ma.clone().filter(|m| !m.is_empty());
        let ung: Vec<Value> = kq.ung_vien.iter().map(|u| Value::String(u.clone())).collect();
        let ly_do = if kq.ly_do.is_empty() && ma.is_none() {
            "khong_doc_duoc".to_string()
        } else {
            kq.ly_do.clone()
        };
        let (ma_moi, khoa_moi, can_kiem_moi, ma_nguon_moi) =
            if ma_nguon_cu != "dien_thoai" && ma_nguon_cu != "tay" && (trang_thai == "dang_chup" || trang_thai == "cho_chuyen") {
                let sach = ma.as_deref().map(loi::ma::ma_tu_thu_muc).unwrap_or_default();
                (
                    (!sach.is_empty()).then(|| sach.clone()),
                    (!sach.is_empty()).then(|| loi::ma::khoa_ma_ho_so(&sach)),
                    kq.can_kiem || sach.is_empty(),
                    if sach.is_empty() { String::new() } else { "rapidocr".into() },
                )
            } else {
                (ma_cu.clone(), khoa_cu.clone(), can_kiem_cu, ma_nguon_cu.clone())
            };
        // đọc lại ra như cũ: không tăng rev (điện thoại đang giữ rev khỏi bị 409)
        if ma_goi_y_cu == ma
            && ung_cu == Value::Array(ung.clone())
            && ly_do_cu == ly_do
            && ma_cu == ma_moi
            && can_kiem_cu == can_kiem_moi
            && ma_nguon_cu == ma_nguon_moi
        {
            return Ok(GhiKq::Tiep);
        }
        let dia_ban_id: i64 = h.try_get("dia_ban_id")?;
        let ngay: String = h.try_get("ngay")?;
        let phien_ban: i32 = sqlx::query_scalar(
            "UPDATE tn_ho_so SET ma_goi_y = $2, ma_ung_vien = $3, ly_do_kiem = $4, ma = $5, khoa_ma = $6,
                    can_kiem = $7, ma_nguon = $8, phien_ban = phien_ban + 1, sua_luc = now()
              WHERE id = $1 RETURNING phien_ban",
        )
        .bind(ho_so_id)
        .bind(&ma)
        .bind(sqlx::types::Json(Value::Array(ung)))
        .bind(&ly_do)
        .bind(&ma_moi)
        .bind(&khoa_moi)
        .bind(can_kiem_moi)
        .bind(&ma_nguon_moi)
        .fetch_one(&mut *gd)
        .await?;
        // nhat_ky.ghi(phien, None, 'goi_y_ma', 'tn_ho_so', id, sau={ma, can_kiem, ly_do}, dia_ban_id)
        let sau = json!({"ma": ma, "can_kiem": can_kiem_moi, "ly_do": ly_do});
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES (NULL, NULL, $1, 'goi_y_ma', 'tn_ho_so', $2, 'null'::jsonb, $3)",
        )
        .bind(dia_ban_id)
        .bind(ho_so_id.to_string())
        .bind(&sau)
        .execute(&mut *gd)
        .await?;
        // phat(phien, 'sua', h): sự kiện tn_ho_so {ngay, trang_thai, phien_ban}
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(crate::tuyen_ghi::KHOA_SU_KIEN)
            .execute(&mut *gd)
            .await?;
        let du_lieu = json!({"ngay": ngay, "trang_thai": trang_thai, "phien_ban": phien_ban});
        sqlx::query(
            "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
             VALUES ($1, 'sua', 'tn_ho_so', $2, $3)",
        )
        .bind(dia_ban_id)
        .bind(ho_so_id.to_string())
        .bind(&du_lieu)
        .execute(&mut *gd)
        .await?;
        Ok::<GhiKq, sqlx::Error>(GhiKq::Tiep)
    }
    .await;
    match lam {
        Ok(GhiKq::Tiep) => match gd.commit().await {
            Ok(()) => GhiKq::Tiep,
            Err(e) => GhiKq::Hong(format!("việc {}: ghi gợi ý mã hỏng: {}", v.id, super::loai_loi(&e))),
        },
        Ok(khac) => {
            let _ = gd.rollback().await;
            khac
        }
        Err(_) => {
            let _ = gd.rollback().await;
            GhiKq::Loi
        }
    }
}

/// tiep_nhan.lam_doc_bia: đọc bìa với bia_rev lúc bắt đầu, rồi xóa việc khỏi bảng; bìa đổi trong lúc đọc mà vẫn cần đọc →
/// xếp lượt mới. Hỏng bất ngờ → báo lỗi xin thử lại đúng câu bản Python.
pub(super) async fn lam(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    if anh_so_bia_bat() {
        return Ok(KqThan::GiaoPython("so bìa song song đang bật (TRUNG_TAM_ANH_SO có bia)".into()));
    }
    // lam_doc_bia đầu việc: tham_so.ho_so_id + bia_rev lúc bắt đầu; hồ sơ không còn → không đọc gì
    let doc_dau = async {
        let tham_so: Option<Value> = sqlx::query_scalar("SELECT tham_so FROM viec WHERE id = $1")
            .bind(v.id)
            .fetch_optional(&mut *kn)
            .await?;
        let ho_so_id = tham_so.as_ref().and_then(ho_so_id);
        let bia_rev = match ho_so_id {
            Some(id) => {
                sqlx::query_scalar::<_, i32>("SELECT bia_rev FROM tn_ho_so WHERE id = $1")
                    .bind(id)
                    .fetch_optional(&mut *kn)
                    .await?
            }
            None => None,
        };
        Ok::<_, sqlx::Error>((ho_so_id, bia_rev))
    }
    .await;
    let (ho_so_id, bia_rev) = match doc_dau {
        Ok(x) => x,
        Err(_) => return bao_loi(kn, v, CAU_LOI).await,
    };
    if let (Some(ho_so_id), Some(bia_rev)) = (ho_so_id, bia_rev) {
        match doc_bia_nen(kn, v, ho_so_id, bia_rev, dung).await? {
            KqThan::Xong => {}
            khac => return Ok(khac),
        }
    }
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    // giao dịch cuối: khóa hồ sơ TRƯỚC việc (cùng thứ tự với tuyến đổi bìa), xóa việc, bìa đổi + còn cần đọc → xếp lượt mới
    let mut gd = kn
        .begin()
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo xong hỏng: {}", v.id, super::loai_loi(&e))))?;
    let lam_cuoi = async {
        let h = match (ho_so_id, bia_rev) {
            (Some(id), Some(_)) => {
                sqlx::query("SELECT dia_ban_id, trang_thai, ma_nguon, bia_rev FROM tn_ho_so WHERE id = $1 FOR UPDATE")
                    .bind(id)
                    .fetch_optional(&mut *gd)
                    .await?
            }
            _ => None,
        };
        if !viec_chung::xong_va_xoa(&mut Nen(&mut gd), v.id, v.lan_nhan).await? {
            return Ok(false);
        }
        if let (Some(h), Some(id), Some(rev_cu)) = (h, ho_so_id, bia_rev)
            && h.try_get::<i32, _>("bia_rev")? != rev_cu
        {
            // can_doc_bia: có bìa, hồ sơ chưa chuyển, mã chưa do người / điện thoại đặt
            let trang_thai: String = h.try_get("trang_thai")?;
            let ma_nguon: String = h.try_get("ma_nguon")?;
            let co_bia: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM tn_trang WHERE ho_so_id = $1 AND loai = 'GCN')")
                .bind(id)
                .fetch_one(&mut *gd)
                .await?;
            if (trang_thai == "dang_chup" || trang_thai == "cho_chuyen") && ma_nguon != "dien_thoai" && ma_nguon != "tay" && co_bia {
                // hen_doc_bia: đã có việc mở cùng khoa_trung thì thôi (LoiApi da_co bản Python nuốt)
                let dia_ban_id: i64 = h.try_get("dia_ban_id")?;
                let tham_so = json!({"ho_so_id": id}).to_string();
                let _ = viec_chung::tao(
                    &mut Nen(&mut gd),
                    None,
                    dia_ban_id,
                    "doc_bia",
                    &tham_so,
                    None,
                    Some(&format!("doc_bia:{id}")),
                    None,
                )
                .await?;
            }
        }
        Ok::<bool, sqlx::Error>(true)
    }
    .await;
    match lam_cuoi {
        Ok(true) => {
            gd.commit()
                .await
                .map_err(|e| Thoat::Hong(format!("việc {}: báo xong hỏng: {}", v.id, super::loai_loi(&e))))?;
            Ok(KqThan::Xong)
        }
        Ok(false) => {
            let _ = gd.rollback().await;
            Ok(KqThan::MatViec)
        }
        Err(e) => {
            let _ = gd.rollback().await;
            Err(Thoat::Hong(format!("việc {}: giao dịch cuối hỏng: {}", v.id, super::loai_loi(&e))))
        }
    }
}

/// doc_bia_nen: bìa còn đúng bia_rev thì đọc mã rồi ghi gợi ý. → Xong = đi tiếp giao dịch cuối; dạng khác trả thẳng ra vòng.
async fn doc_bia_nen(kn: &mut PgConnection, v: &DaNhan, ho_so_id: i64, bia_rev: i32, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    // _bia + jpeg_trang phần đọc tệp: trang GCN 1, sha của tệp, góc nắn, độ xoay
    let trang = async {
        let rev: Option<i32> = sqlx::query_scalar("SELECT bia_rev FROM tn_ho_so WHERE id = $1")
            .bind(ho_so_id)
            .fetch_optional(&mut *kn)
            .await?;
        if rev != Some(bia_rev) {
            return Ok(None);
        }
        sqlx::query(
            "SELECT t.xoay, t.goc, p.sha256 FROM tn_trang t JOIN tep p ON p.id = t.tep_id
              WHERE t.ho_so_id = $1 AND t.loai = 'GCN' ORDER BY t.stt, t.id LIMIT 1",
        )
        .bind(ho_so_id)
        .fetch_optional(&mut *kn)
        .await
    }
    .await;
    let trang = match trang {
        Ok(Some(t)) => t,
        Ok(None) => return Ok(KqThan::Xong),
        Err(_) => return bao_loi(kn, v, CAU_LOI).await,
    };
    let goc: Value = trang.try_get("goc").unwrap_or(Value::Null);
    if !goc.is_null() && goc.as_array().is_none_or(|a| !a.is_empty()) {
        return Ok(KqThan::GiaoPython("trang bìa có góc nắn".into()));
    }
    let xoay: i32 = trang.try_get("xoay").unwrap_or(0);
    let xoay = xoay.rem_euclid(360);
    if xoay % 90 != 0 {
        return Ok(KqThan::GiaoPython("độ xoay bìa không phải bội 90".into()));
    }
    let sha: String = match trang.try_get("sha256") {
        Ok(s) => s,
        Err(_) => return bao_loi(kn, v, CAU_LOI).await,
    };
    let Some(goc_kho) = goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Ok(KqThan::GiaoPython("sha256 tệp bìa lạ".into()));
    }
    let tep = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    if !tep.is_file() {
        return Ok(KqThan::GiaoPython("tệp bìa không có trên đĩa".into()));
    }
    let Some(o) = ocr() else {
        return Ok(KqThan::GiaoPython("chưa đặt BANIN_CUA_OCR / _ORT / _MO_HINH".into()));
    };
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    let kq = match chay_ocr(&o, &tep, xoay).await {
        Ok(kq) => kq,
        Err(vi) => return Ok(KqThan::GiaoPython(vi)),
    };
    // máy chủ chưa cài RapidOCR: không ghi gì (Hoàn tất không mã thì cần kiểm như cũ)
    if kq.ly_do == "khong_rapidocr" {
        return Ok(KqThan::Xong);
    }
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    match ghi_goi_y(kn, v, ho_so_id, bia_rev, &kq).await {
        GhiKq::Tiep => Ok(KqThan::Xong),
        GhiKq::GiaoPython(vi) => Ok(KqThan::GiaoPython(vi)),
        GhiKq::Loi => bao_loi(kn, v, CAU_LOI).await,
        GhiKq::Hong(cau) => Err(Thoat::Hong(cau)),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ho_so_id_dung_kieu_python() {
        assert_eq!(ho_so_id(&json!({"ho_so_id": 7})), Some(7));
        assert_eq!(ho_so_id(&json!({"ho_so_id": true})), Some(1));
        assert_eq!(ho_so_id(&json!({"ho_so_id": false})), Some(0));
        assert_eq!(ho_so_id(&json!({"ho_so_id": 7.0})), None);
        assert_eq!(ho_so_id(&json!({"ho_so_id": "7"})), None);
        assert_eq!(ho_so_id(&json!({})), None);
        assert_eq!(ho_so_id(&Value::Null), None);
    }
}
