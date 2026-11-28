//! Nút "Mở trên Google Sheets" và hộp Chia sẻ của ba Sheet cố định (bản Python: `routers/so_theo_doi.py`, `routers/tho.py` phần
//! `buoc-1/google-sheet`, `routers/tien_do_bao_cao_ngay.py` phần cuối; nghiệp vụ `bao_cao_drive.py`, `so_theo_doi_sheet.py`,
//! `phan_loai_sheet.py`):
//!
//! ```text
//! POST   /api/v1/dia-ban/{id}/so-theo-doi/google-sheet            quyền xem → {url}
//! GET    /api/v1/dia-ban/{id}/so-theo-doi/chia-se                 quyền sửa → {url, nguoi}
//! POST   /api/v1/dia-ban/{id}/so-theo-doi/chia-se                 quyền sửa, {email} → {cau}
//! DELETE /api/v1/dia-ban/{id}/so-theo-doi/chia-se?email=          quyền sửa → {cau}
//! …/bao-cao-ngay/google-sheet, …/bao-cao-ngay/chia-se             (như trên, Sheet Báo cáo ngày)
//! POST   /api/v1/dia-ban/{id}/buoc-1/google-sheet                 quyền xem, {dot} → {url}
//! …/buoc-1/google-sheet/chia-se?dot=                              (như trên, Danh sách phân loại của phiên)
//! ```
//!
//! Hai phần, như thứ tự của bản Python:
//! - **Trước commit** (giao dịch của yêu cầu, hạn [`crate::HAN_TUYEN`]): xác thực, thân / tham số (422), địa bàn (404 trước 403), email
//!   sai dạng (422), chưa nối Drive / chưa có kho tệp (503), chưa có sổ / file (404) — lỗi thì rollback như bản Python; dạng lạ (email
//!   có sigma hoa, phường / đặc khu, file không còn trên đĩa, token đọc hỏng) thì nhường.
//! - **Sau commit** (ngoài hạn 15 giây — Drive có thể chậm; chạy ở tác vụ riêng nên khách ngắt cũng làm cho xong, như luồng của FastAPI):
//!   đồng bộ Sheet (`kho_drive::sheet` — khóa chung `sheet:…`, `sheet_nho`, dấu), rồi người xem dưới khóa chung `chia_se:<id Sheet>`, rồi
//!   nhật ký (+ `phan_loai_da_mo` của Danh sách phân loại) trong một giao dịch mới. Gặp dạng lạ lúc dựng / phủ Sheet hay lúc đọc danh sách
//!   quyền (email có sigma hoa, `role` / `emailAddress` dạng lạ, quyền thiếu id) thì nhường cả yêu cầu ([`super::NHUONG_SAU`]) — luôn
//!   TRƯỚC lần cấp / bỏ quyền. Phần đồng bộ Sheet có thể đã ghi (tải bản mới lên, tạo Sheet / thư mục "0. Bảng theo dõi", `sheet_nho`)
//!   nhưng bản Python làm lại thì không ghi thêm gì nhờ dấu; lệnh ghi của xác thực đã commit thì Python ghi lại y như vậy.
//!
//! Lỗi Drive như `_goi_drive`: token hết hiệu lực → 503 `drive_het_dang_nhap`; lỗi khác (Drive, CSDL của khóa chung, hết kết nối bể) → 502
//! `loi_drive`. Khác bản Python: lỗi 502 / 503 và 404 của Bỏ (email không có trong danh sách) xảy ra sau khi lệnh ghi của xác thực (lần
//! dùng cuối thiết bị, hạn phiên web) đã commit — bản Python rollback cả hai.

use std::sync::Arc;

use google::drive::Drive;
use google::{CauHinh as CauHinhHttps, Https, TokenTep};
use hyper::StatusCode;
use kho_drive::kho::{Kho, la_sha};
use kho_drive::sheet::{LoiSheet, mo, phan_loai, so_theo_doi};
use serde::Serialize;
use serde_json::{Value, json};
use sqlx::postgres::PgPool;

use super::than::{Chu, Than};
use super::{Ghi, NHUONG_SAU, TraLoi, dat_ngu_canh};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::bao_cao_ngay::{CAU_CHUA_CO_FILE, DUONG as DUONG_BCN};
use crate::xac_thuc::{Ai, dia_ban_duoc_sua, dia_ban_duoc_xem};
use crate::{ghi, ma_yeu_cau};

const DU_LIEU_SAI: &str = "du_lieu_sai";
const CAU_CHUA_DRIVE: &str = "Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.";
const CAU_CHUA_DRIVE_PL: &str = "Máy chủ chưa nối Google Drive nên chưa mở được trên Google Sheets — báo quản trị viên.";
const CHU_EMAIL: Chu = Chu {
    it: 3,
    nhieu: 320,
    mau: None,
};
const CHU_PHIEN: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};

/// Sheet nào, kèm phần đã đọc trước commit.
enum Loai {
    So { ten_xa: String, cap_xa: &'static str },
    Bcn { ten_xa: String, sha: String },
    Pl { ten_xa: String, dot: String, sha: String },
}

/// Việc trên Sheet sau khi đồng bộ.
enum Viec {
    /// Mở: cho Gmail người bấm quyền xem (không gửi thư); (email như trong CSDL — vào nhật ký, email đã strip / lower).
    Mo(String, String),
    Xem,
    Them(String),
    Bo(String),
}

struct Lam {
    be: PgPool,
    db_url: String,
    dr: Drive<TokenTep>,
    kho: Option<Kho>,
    db: i64,
    loai: Loai,
    viec: Viec,
    ai: Ai,
    bay_gio: String,
}

// ------------------------------------------------------------------------------------------------------------ chung
fn chep_ai(a: &Ai) -> Ai {
    Ai {
        nguoi_id: a.nguoi_id,
        email: a.email.clone(),
        ho_ten: a.ho_ten.clone(),
        vai: a.vai.clone(),
        nguoi_phien_ban: a.nguoi_phien_ban,
        thiet_bi_id: a.thiet_bi_id,
    }
}

/// Tham số truy vấn kiểu str bắt buộc (giá trị cuối khi lặp, như FastAPI); thiếu → lỗi 422 của trường; NUL → nhường.
fn chu_truy_van(g: &Ghi<'_>, ten: &'static str, t: &mut Than) -> Kq<String> {
    let gt = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == ten)
        .last()
        .map(|(_, v)| v.into_owned());
    match gt {
        None => {
            t.sai(ten);
            Ok(String::new())
        }
        Some(v) if v.contains('\0') => Err(Loi::Nhuong("tham số có NUL")),
        Some(v) => Ok(v),
    }
}

/// `email.strip().lower()` — chữ lower() không chắc trùng Python (sigma hoa) → nhường.
fn chuan_email(s: &str) -> Kq<String> {
    mo::lower_py(mo::strip_py(s)).ok_or(Loi::Nhuong("email có sigma hoa (str.lower của Python)"))
}

/// Email gửi lên (POST chia-se) → email đã chuẩn; sai dạng → 422 như `BCD.EMAIL.match`.
fn email_them(s: &str) -> Kq<String> {
    let e = chuan_email(s)?;
    if !mo::la_email(&e) {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            DU_LIEU_SAI,
            "Địa chỉ Gmail không hợp lệ.",
            Some(("truong", "email".into())),
        ));
    }
    Ok(e)
}

/// Quyền ở địa bàn (404 trước 403).
async fn quyen(g: &mut Ghi<'_>, id: i64, can_sua: bool) -> Kq<()> {
    if can_sua {
        dia_ban_duoc_sua(g.kn, &g.ai, id).await?;
    } else {
        dia_ban_duoc_xem(g.kn, &g.ai, id).await?;
    }
    Ok(())
}

/// `request.app.state.drive_kho()`: token đặt → Drive (đọc file token mỗi lần như `kho_drive.tao_drive`); chưa đặt → None.
fn drive(g: &Ghi<'_>) -> Kq<Option<Drive<TokenTep>>> {
    let Some(tep) = &g.app.cau_hinh.kho_drive_token else {
        return Ok(None);
    };
    let goc = kho_drive::goc_google().map_err(|_| Loi::Nhuong("BANIN_GOOGLE_GOC_THU lạ"))?;
    let http = Https::moi(CauHinhHttps {
        goc,
        ..CauHinhHttps::default()
    })
    .map_err(|_| Loi::Nhuong("không dựng được HTTPS"))?;
    let token = TokenTep::doc(tep, &[kho_drive::PHAM_VI], http.clone()).map_err(|_| Loi::Nhuong("file token Drive đọc hỏng"))?;
    Ok(Some(Drive::moi(http, Arc::new(token))))
}

fn chua_drive(cau: &str) -> Loi {
    api(StatusCode::SERVICE_UNAVAILABLE, "chua_co_drive", cau, None)
}

/// `tep_dia_ban.mot(...)[1]`: sha256 của một file trong cây tệp của địa bàn.
async fn sha_tep(g: &mut Ghi<'_>, db: i64, duong: &str) -> Kq<Option<String>> {
    Ok(sqlx::query_scalar(
        "SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2 LIMIT 1",
    )
    .bind(db)
    .bind(duong)
    .fetch_optional(&mut *g.kn)
    .await?)
}

async fn ten_xa(g: &mut Ghi<'_>, db: i64) -> Kq<String> {
    sqlx::query_scalar("SELECT ten_xa FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or(Loi::Nhuong("địa bàn vừa mất"))
}

/// File của kho tệp phải còn trên đĩa (bản Python tải lại từ Drive khi đã rời bộ đệm — không làm ở đây).
fn tren_dia(kho: &Kho, sha: &str) -> Kq<()> {
    if la_sha(sha) && kho.duong(sha).is_file() {
        Ok(())
    } else {
        Err(Loi::Nhuong("file không có trên đĩa kho tệp"))
    }
}

/// Giờ Việt Nam cho dòng "Cập nhật lúc …" của Sổ theo dõi theo thôn.
fn bay_gio() -> String {
    (chrono::Utc::now() + chrono::TimeDelta::hours(7))
        .format("%H:%M %d/%m/%Y")
        .to_string()
}

fn tra_sau(lam: Lam) -> Kq<TraLoi> {
    let ma = ma_yeu_cau::hien_tai();
    Ok(TraLoi {
        status: StatusCode::OK,
        than: Vec::new(),
        phat_lai: false,
        huy: false,
        sau: Some(Box::pin(async move {
            // tác vụ riêng: khách ngắt giữa chừng thì việc vẫn làm xong (đã có thể cấp quyền trên Drive) và ghi nhật ký
            match tokio::spawn(ma_yeu_cau::trong(ma, lam_drive(lam))).await {
                Ok(kq) => kq,
                Err(_) => Err(Loi::Nhuong("tác vụ Google Sheet dừng ngang")),
            }
        })),
    })
}

fn json_vec<T: Serialize>(v: &T) -> Kq<Vec<u8>> {
    serde_json::to_vec(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// Lỗi của phần Drive → trả lời như `_goi_drive`; nhường → cả yêu cầu sang Python (chưa cấp / bỏ quyền; đồng bộ Sheet có thể đã ghi —
/// làm lại không đổi gì nhờ dấu).
fn loi_drive(e: LoiSheet) -> Loi {
    match e {
        LoiSheet::Nhuong(vi) => {
            ghi!("Google Sheet: nhường Python ({vi})");
            Loi::Nhuong(NHUONG_SAU)
        }
        e if e.la_chua_dang_nhap() => api(
            StatusCode::SERVICE_UNAVAILABLE,
            "drive_het_dang_nhap",
            "Máy chủ hết quyền vào Google Drive (token tài khoản kho hết hiệu lực) — báo quản trị viên.",
            None,
        ),
        LoiSheet::Loi(s) => {
            // chỉ lớp lỗi (phần sau có thể mang thân trả lời của Drive)
            ghi!("Lỗi Drive ở bản Google Sheet: {}", s.split(':').next().unwrap_or_default());
            loi_502()
        }
    }
}

/// `_goi_drive`: lỗi khác (Drive, CSDL trong lúc gọi Drive) → 502.
fn loi_502() -> Loi {
    api(
        StatusCode::BAD_GATEWAY,
        "loi_drive",
        "Google Drive chưa trả lời — thử lại sau ít phút.",
        None,
    )
}

// ------------------------------------------------------------------------------------------------------------ sau commit
/// (mã, thân JSON) trả lời của phần sau commit.
type TraSau = (StatusCode, Vec<u8>);
/// Dòng nhật ký: (hành động, trước, sau).
type DongNk = (&'static str, Value, Value);

async fn lam_drive(lam: Lam) -> Kq<(StatusCode, Vec<u8>)> {
    let id_sheet = {
        // bản Python: lỗi CSDL trong hàm gọi Drive cũng là 502 loi_drive
        let mut kn = lam.be.acquire().await.map_err(|_| loi_502())?;
        let kq = match &lam.loai {
            Loai::So { ten_xa, cap_xa } => so_theo_doi::dong_bo(&lam.db_url, &mut kn, &lam.dr, lam.db, ten_xa, cap_xa, &lam.bay_gio).await,
            Loai::Bcn { ten_xa, sha } => match &lam.kho {
                Some(kho) => mo::bao_cao_ngay(&lam.db_url, &mut kn, &lam.dr, kho, lam.db, ten_xa, DUONG_BCN, sha.clone()).await,
                None => Err(LoiSheet::Nhuong("thiếu kho tệp".into())),
            },
            Loai::Pl { ten_xa, dot, sha } => match &lam.kho {
                Some(kho) => phan_loai::dong_bo(&lam.db_url, &mut kn, &lam.dr, kho, lam.db, ten_xa, dot, sha.clone()).await,
                None => Err(LoiSheet::Nhuong("thiếu kho tệp".into())),
            },
        };
        kq.map_err(loi_drive)?
    };
    let url = mo::url(&id_sheet);
    let (doi_tuong, phien) = match &lam.loai {
        Loai::So { .. } => ("so_theo_doi_chia_se", None),
        Loai::Bcn { .. } => ("bao_cao_ngay_chia_se", None),
        Loai::Pl { dot, .. } => ("phan_loai_chia_se", Some(dot.as_str())),
    };
    // (trả lời, dòng nhật ký: (hành động, trước, sau))
    let (tra, nk): (TraSau, Option<DongNk>) = match &lam.viec {
        Viec::Mo(email_nd, email) => {
            let moi = mo::them_nguoi_xem(&lam.db_url, &lam.dr, &id_sheet, email, false)
                .await
                .map_err(loi_drive)?;
            #[derive(Serialize)]
            struct Ra<'a> {
                url: &'a str,
            }
            let sau = match phien {
                Some(p) => json!({"phien": p, "email": email_nd, "tu_mo": true}),
                None => json!({"email": email_nd, "tu_mo": true}),
            };
            (
                (StatusCode::OK, json_vec(&Ra { url: &url })?),
                moi.then_some(("them", Value::Null, sau)),
            )
        }
        Viec::Xem => {
            let nguoi = mo::nguoi_xem(&lam.dr, &id_sheet).await.map_err(loi_drive)?;
            #[derive(Serialize)]
            struct Nguoi<'a> {
                email: &'a str,
                vai: &'a str,
            }
            #[derive(Serialize)]
            struct Ra<'a> {
                url: &'a str,
                nguoi: Vec<Nguoi<'a>>,
            }
            let nguoi = nguoi
                .iter()
                .map(|p| Nguoi {
                    email: &p.email,
                    vai: &p.vai,
                })
                .collect();
            ((StatusCode::OK, json_vec(&Ra { url: &url, nguoi })?), None)
        }
        Viec::Them(email) => {
            let moi = mo::them_nguoi_xem(&lam.db_url, &lam.dr, &id_sheet, email, true)
                .await
                .map_err(loi_drive)?;
            if moi {
                let cau = format!("Đã chia sẻ Google Sheet cho {email} (quyền xem) — Google gửi thư kèm link tới địa chỉ này.");
                let sau = match phien {
                    Some(p) => json!({"phien": p, "email": email}),
                    None => json!({"email": email}),
                };
                ((StatusCode::OK, json_vec(&json!({"cau": cau}))?), Some(("them", Value::Null, sau)))
            } else {
                let cau = format!("{email} đã xem được Google Sheet này.");
                ((StatusCode::OK, json_vec(&json!({"cau": cau}))?), None)
            }
        }
        Viec::Bo(email) => {
            if !mo::bo_nguoi_xem(&lam.db_url, &lam.dr, &id_sheet, email).await.map_err(loi_drive)? {
                // LoiApi → giao dịch của bản Python rollback: không nhật ký, không phan_loai_da_mo
                return Err(khong_co(&format!("{email} không có trong danh sách chia sẻ.")));
            }
            let truoc = match phien {
                Some(p) => json!({"phien": p, "email": email}),
                None => json!({"email": email}),
            };
            let cau = format!("Đã bỏ quyền xem của {email}.");
            ((StatusCode::OK, json_vec(&json!({"cau": cau}))?), Some(("xoa", truoc, Value::Null)))
        }
    };
    if nk.is_none() && phien.is_none() {
        return Ok(tra);
    }
    let mut gd = lam.be.begin().await?;
    dat_ngu_canh(&mut gd, &lam.ai, "tay").await?;
    if let Some(dot) = phien {
        // PLS.da_mo: phiên vừa có người bấm Mở / xem chia sẻ — luồng nền giữ Sheet đó theo kịp quy chủ
        sqlx::query(
            "INSERT INTO phan_loai_da_mo (dia_ban_id, phien, luc) VALUES ($1, $2, clock_timestamp())
             ON CONFLICT (dia_ban_id, phien) DO UPDATE SET luc = excluded.luc",
        )
        .bind(lam.db)
        .bind(dot)
        .execute(&mut *gd)
        .await?;
    }
    if let Some((hanh_dong, truoc, sau)) = nk {
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
        )
        .bind(lam.ai.nguoi_id)
        .bind(lam.ai.thiet_bi_id)
        .bind(lam.db)
        .bind(hanh_dong)
        .bind(doi_tuong)
        .bind(lam.db.to_string())
        .bind(sqlx::types::Json(truoc))
        .bind(sqlx::types::Json(sau))
        .execute(&mut *gd)
        .await?;
    }
    gd.commit().await?;
    Ok(tra)
}

// ------------------------------------------------------------------------------------------------------------ trước commit
/// Việc theo tuyến: Mở cần quyền xem, còn lại quyền sửa; thân / tham số email đọc trước quyền (422 của pydantic trước thân hàm).
enum Kieu {
    Mo,
    Xem,
    Them,
    Bo,
}

/// Đọc thân / tham số của việc (422 gộp với `t`), rồi quyền. → (Viec, email người gửi chưa chuẩn khi Them).
async fn dau_viec(g: &mut Ghi<'_>, id: i64, kieu: &Kieu, mut t: Than) -> Kq<Viec> {
    let email = match kieu {
        Kieu::Them => {
            let e = t.chu("email", &CHU_EMAIL);
            Some(t.bat_buoc("email", e))
        }
        Kieu::Bo => Some(chu_truy_van(g, "email", &mut t)?),
        _ => None,
    };
    t.xong()?;
    quyen(g, id, !matches!(kieu, Kieu::Mo)).await?;
    Ok(match kieu {
        Kieu::Mo => {
            let nd = g.ai.email.clone();
            let e = chuan_email(&nd)?;
            Viec::Mo(nd, e)
        }
        Kieu::Xem => Viec::Xem,
        Kieu::Them => Viec::Them(email_them(email.as_deref().unwrap_or_default())?),
        Kieu::Bo => Viec::Bo(chuan_email(email.as_deref().unwrap_or_default())?),
    })
}

fn than_cua(g: &Ghi<'_>, kieu: &Kieu) -> Kq<Than> {
    match kieu {
        Kieu::Them => g.than(),
        _ => Ok(Than::rong()),
    }
}

fn lam_moi(g: &Ghi<'_>, dr: Drive<TokenTep>, db: i64, loai: Loai, viec: Viec) -> Lam {
    Lam {
        be: g.app.be.clone(),
        db_url: g.app.cau_hinh.db_url.clone(),
        dr,
        kho: g.app.cau_hinh.kho_tep.as_ref().map(Kho::moi),
        db,
        loai,
        viec,
        ai: chep_ai(&g.ai),
        bay_gio: bay_gio(),
    }
}

// ---- Sổ theo dõi
async fn so(g: &mut Ghi<'_>, kieu: Kieu) -> Kq<TraLoi> {
    let id = g.id()?;
    let t = than_cua(g, &kieu)?;
    let viec = dau_viec(g, id, &kieu, t).await?;
    let Some(dr) = drive(g)? else {
        return Err(chua_drive(CAU_CHUA_DRIVE));
    };
    if !so_theo_doi::co_so(g.kn, id).await.map_err(|_| Loi::Nhuong("CSDL"))? {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_so",
            "Chưa có sổ theo dõi của địa bàn này.",
            None,
        ));
    }
    let Some((ten_xa, cap_xa)) = so_theo_doi::xa_cua(g.kn, id).await.map_err(|_| Loi::Nhuong("CSDL"))? else {
        return Err(Loi::Nhuong("địa bàn vừa mất"));
    };
    if loi::thon::chu_thon(cap_xa) != "thôn" {
        return Err(Loi::Nhuong("phường / đặc khu: Sheet chữ TDP do bản Python dựng"));
    }
    let lam = lam_moi(g, dr, id, Loai::So { ten_xa, cap_xa }, viec);
    tra_sau(lam)
}

pub async fn so_mo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    so(g, Kieu::Mo).await
}

pub async fn so_xem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    so(g, Kieu::Xem).await
}

pub async fn so_them(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    so(g, Kieu::Them).await
}

pub async fn so_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    so(g, Kieu::Bo).await
}

// ---- Báo cáo ngày
async fn bcn(g: &mut Ghi<'_>, kieu: Kieu) -> Kq<TraLoi> {
    let id = g.id()?;
    let t = than_cua(g, &kieu)?;
    let viec = dau_viec(g, id, &kieu, t).await?;
    // _co_drive: token Drive VÀ kho tệp
    let dr = match (drive(g)?, &g.app.cau_hinh.kho_tep) {
        (Some(dr), Some(_)) => dr,
        _ => return Err(chua_drive(CAU_CHUA_DRIVE)),
    };
    let Some(sha) = sha_tep(g, id, DUONG_BCN).await? else {
        return Err(api(StatusCode::NOT_FOUND, "chua_co_file", CAU_CHUA_CO_FILE, None));
    };
    if let Some(kho) = g.app.cau_hinh.kho_tep.as_ref().map(Kho::moi) {
        tren_dia(&kho, &sha)?;
    }
    let ten_xa = ten_xa(g, id).await?;
    let lam = lam_moi(g, dr, id, Loai::Bcn { ten_xa, sha }, viec);
    tra_sau(lam)
}

pub async fn bcn_mo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    bcn(g, Kieu::Mo).await
}

pub async fn bcn_xem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    bcn(g, Kieu::Xem).await
}

pub async fn bcn_them(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    bcn(g, Kieu::Them).await
}

pub async fn bcn_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    bcn(g, Kieu::Bo).await
}

// ---- Danh sách phân loại
async fn pl(g: &mut Ghi<'_>, kieu: Kieu) -> Kq<TraLoi> {
    let id = g.id()?;
    // POST …/buoc-1/google-sheet: {dot} trong thân (PhienVao); chia-se: ?dot= — lỗi của tham số truy vấn đứng trước lỗi của thân
    let (dot, t) = match kieu {
        Kieu::Mo => {
            let mut t = g.than()?;
            let d = t.chu("dot", &CHU_PHIEN);
            (t.bat_buoc("dot", d), t)
        }
        _ => {
            let mut t = than_cua(g, &kieu)?;
            (chu_truy_van(g, "dot", &mut t)?, t)
        }
    };
    let viec = dau_viec(g, id, &kieu, t).await?;
    let dot = mo::strip_py(&dot).to_string();
    let duong = format!("dot/{dot}/phan_loai/{}", cau_hinh::duong_dan::PHAN_LOAI_FILE);
    let Some(sha) = sha_tep(g, id, &duong).await? else {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_phan_loai",
            "Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.",
            None,
        ));
    };
    let Some(dr) = drive(g)? else {
        return Err(chua_drive(CAU_CHUA_DRIVE_PL));
    };
    let Some(kho) = g.app.cau_hinh.kho_tep.as_ref().map(Kho::moi) else {
        return Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_co_kho_tep",
            "Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.",
            None,
        ));
    };
    tren_dia(&kho, &sha)?;
    let ten_xa = ten_xa(g, id).await?;
    let lam = lam_moi(g, dr, id, Loai::Pl { ten_xa, dot, sha }, viec);
    tra_sau(lam)
}

pub async fn pl_mo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    pl(g, Kieu::Mo).await
}

pub async fn pl_xem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    pl(g, Kieu::Xem).await
}

pub async fn pl_them(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    pl(g, Kieu::Them).await
}

pub async fn pl_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    pl(g, Kieu::Bo).await
}
