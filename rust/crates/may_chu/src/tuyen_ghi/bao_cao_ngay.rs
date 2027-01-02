//! Tuyến ghi của tab Báo cáo ngày (trung_tam/routers/tien_do_bao_cao_ngay.py): POST …/bao-cao-ngay/tao-file, PUT …/nhap-tay, PUT
//! …/ky-theo-doi, POST …/cap-nhat, và GET …/tai-file (lượt tải ghi nhật ký). File báo cáo / tóm tắt nằm trong cây tệp của địa bàn (kho tệp +
//! tep_dia_ban, như tep_dia_ban.ghi); mọi lệnh ghi của một địa bàn đi lần lượt dưới khóa tư vấn của giao dịch như bản Python. Sổ dựng
//! bằng crate `bao_cao_ngay` (mô hình + `bang_xlsx`), ô và kiểu trùng openpyxl nhưng byte của tệp xlsx khác (gói zip của crate `xlsx`).
//!
//! Nhường Python: máy chủ nối Google Drive (bản Python hẹn việc nền `dong_bo_nen` đưa bản mới lên Google Sheet sau mỗi lần file đổi — cửa
//! chưa gọi Drive) khi lệnh ghi thành công (lỗi 403 / 404 / 409 / 422 thì cửa vẫn trả lời; nhường trước khi ghi tệp nào vào kho); kho tệp
//! chưa đặt / tệp không còn trên đĩa; sổ hỏng kiểu lạ; số pydantic tự đổi kiểu, lỗi lồng trong `ban_giao`; câu `cau_khai_dia_ban` của bản
//! đóng gói (máy chủ luôn là bản quản trị: "… ở trang Quản trị"). Lịch 23:00 dùng lại [`chay`] / [`ghi_het`] (viec_nen::lich).

use std::path::Path;

use axum::body::Bytes;
use bao_cao_ngay::bang_xlsx;
use bao_cao_ngay::cua::{self, CauKhaiCa};
use bao_cao_ngay::so_lieu::{Nguon, so_lieu_hien_tai};
use bao_cao_ngay::tom_tat::{ca_tu_j, j_tu_ca};
use bao_cao_ngay::{LOAI_DAT, PHIEN_BAN, dien_bao_cao, dung_sheet_dia_ban, dung_sheet_luu_y, sheet_tong, tao_mau};
use cau_hinh::json::{self as cj, J as Cj, Tu as CjTu};
use hyper::header::{self, HeaderValue};
use hyper::{Response, StatusCode};
use loi::ngay::Ngay;
use serde::Serialize;
use serde_json::Value;
use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};

use super::than::{Chu, Co};
use super::{Ghi, NhatKy, Rong, TraLoi, kho, tra};
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::bao_cao_ngay::nguon::{self, NguonCsdl};
use crate::tuyen::bao_cao_ngay::{
    CAU_CHUA_CO_FILE, DUONG, DUONG_TOM_TAT, Doc, FILE_HONG, TEP, cap_xa, cau_file_hong, doc_kho, goc_kho, loi_doc, mo_hinh, mo_so, sha_tep,
    tom_tat,
};
use crate::xac_thuc::{dia_ban_duoc_sua, dia_ban_duoc_xem};

/// Tên công tắc của GET …/tai-file: trả lời là tệp xlsx (mod.rs đổi header sau commit).
pub const TAI_FILE: &str = "GET /api/v1/dia-ban/{id}/bao-cao-ngay/tai-file";
const MIME_XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
/// REPORT_LOCK_KEY của bản Python (pg_advisory_xact_lock(khóa, id địa bàn))
const KHOA: i32 = 731_420_021;
const SO_TOI_DA: i64 = 9_999_999;
/// MAY của bản Python: 'may' của tóm tắt
const MAY: &str = "chủ trung tâm";
const CAU_CHUA_TAO: &str = "Chưa có file báo cáo của địa bàn — người có quyền sửa địa bàn mở tab này thì file được tạo theo mẫu.";
/// config.cau_khai_dia_ban('thon') của bản quản trị (máy chủ trung tâm không phải bản đóng gói)
/// `config.cau_khai_dia_ban("thon", cap)` (bản quản trị): phường → TDP.
fn cau_khai_thon(cap: &str) -> String {
    format!("khai danh sách {} ở trang Quản trị", loi::thon::chu_thon(cap))
}

/// `tien_do_bao_cao_ngay._village_word`: xã → thôn, phường → TDP, chưa biết → thôn / TDP (28/11/2026).
fn chu_thon_bcn(cap: &str) -> &'static str {
    match cap {
        "Xã" => "thôn",
        "Phường" => "TDP",
        _ => "thôn / TDP",
    }
}
const CAU: CauKhaiCa = CauKhaiCa { ban_phat_hanh: false };

fn nhuong<T>(vi: &'static str) -> Kq<T> {
    Err(Loi::Nhuong(vi))
}

/// Lỗi của crate `bao_cao_ngay` ở chỗ bản Python không bắt (lỗi chương trình) hay bản Rust không chắc → nhường.
fn khong_chac(_: &loi::Loi) -> Loi {
    Loi::Nhuong("báo cáo ngày: bản Rust không chắc")
}

/// Đổi header của trả lời GET …/tai-file: Response(nd, media_type=MIME_XLSX, headers={'Content-Disposition': …,
/// 'Cache-Control': 'private, no-store'}) — #1034: dữ liệu báo cáo không đệm, ghi đè cái gan_du đã gắn.
pub fn dau_tep(r: &mut Response<axum::body::Body>) {
    let h = r.headers_mut();
    h.insert(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    h.insert(header::CONTENT_TYPE, HeaderValue::from_static(MIME_XLSX));
    h.insert(
        header::CONTENT_DISPOSITION,
        HeaderValue::from_static("attachment; filename=\"BAO_CAO_CONG_VIEC.xlsx\"; filename*=UTF-8''BAO_CAO_CONG_VIEC.xlsx"),  // #1033 khớp dau_ten_file Python
    );
}

/// `_khoa(phien, id_)`
pub(crate) async fn khoa(kn: &mut PgConnection, id: i64) -> Kq<()> {
    let b = i32::try_from(id % 2_000_000_000).map_err(|_| Loi::Nhuong("id lạ"))?;
    sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
        .bind(KHOA)
        .bind(b)
        .execute(kn)
        .await?;
    Ok(())
}

/// Máy chủ nối Drive: bản Python hẹn đồng bộ Google Sheet sau khi trả lời — nhường trước lần ghi đầu.
fn can_nhuong_drive(g: &Ghi<'_>) -> Kq<()> {
    if g.app.cau_hinh.co_drive {
        return nhuong("máy chủ nối Drive: lệnh ghi hẹn đồng bộ Google Sheet nền");
    }
    Ok(())
}

/// `NguonCsdl._ghi`: tệp vào kho rồi vào cây tệp của địa bàn (tep_dia_ban.ghi). `nguoi`: người sửa (None: lịch 23:00, không người).
async fn ghi_tep(kn: &mut PgConnection, nguoi: Option<i64>, goc: &Path, id: i64, duong: &str, nd: Vec<u8>) -> Kq<()> {
    let sha: String = Sha256::digest(&nd).iter().map(|b| format!("{b:02x}")).collect();
    let co = i64::try_from(nd.len()).map_err(|_| Loi::Nhuong("tệp quá lớn"))?;
    kho::nhan(goc, &sha, Bytes::from(nd)).await?;
    let tid: Option<i64> = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(&sha)
        .fetch_optional(&mut *kn)
        .await?;
    let tid = match tid {
        Some(t) => t,
        None => {
            sqlx::query_scalar("INSERT INTO tep (sha256, co) VALUES ($1, $2) RETURNING id")
                .bind(&sha)
                .bind(co)
                .fetch_one(&mut *kn)
                .await?
        }
    };
    let bg = sqlx::query("SELECT id, tep_id, phien_ban FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = $2 FOR UPDATE")
        .bind(id)
        .bind(duong)
        .fetch_optional(&mut *kn)
        .await?;
    match bg {
        None => {
            sqlx::query("INSERT INTO tep_dia_ban (dia_ban_id, duong, tep_id, nguoi_sua_id, viec_id) VALUES ($1, $2, $3, $4, NULL)")
                .bind(id)
                .bind(duong)
                .bind(tid)
                .bind(nguoi)
                .execute(&mut *kn)
                .await?;
        }
        Some(r) if r.try_get::<i64, _>("tep_id")? != tid => {
            sqlx::query(
                "UPDATE tep_dia_ban SET tep_id = $2, phien_ban = $3, nguoi_sua_id = $4, viec_id = NULL, sua_luc = now() WHERE id = $1",
            )
            .bind(r.try_get::<i64, _>("id")?)
            .bind(tid)
            .bind(r.try_get::<i32, _>("phien_ban")? + 1)
            .bind(nguoi)
            .execute(&mut *kn)
            .await?;
        }
        Some(_) => {}
    }
    Ok(())
}

/// Ghi lần lượt các tệp đã dựng (cùng thứ tự lệnh ghi của bản Python).
pub(crate) async fn ghi_het(kn: &mut PgConnection, nguoi: Option<i64>, goc: &Path, id: i64, cac: Vec<(&'static str, Vec<u8>)>) -> Kq<()> {
    for (duong, nd) in cac {
        ghi_tep(&mut *kn, nguoi, goc, id, duong, nd).await?;
    }
    Ok(())
}

/// Mốc giờ Việt Nam lúc này (TDR._hom_nay): (ngày, isoformat(timespec='seconds')).
pub(crate) async fn hom_nay(kn: &mut PgConnection) -> Kq<(Ngay, String)> {
    let luc: String = sqlx::query_scalar(concat!("SELECT ", crate::sql_gio_vn!("clock_timestamp()")))
        .fetch_one(kn)
        .await?;
    let so = |a: usize, z: usize| luc.get(a..z).and_then(|s| s.parse::<i64>().ok());
    let ngay = match (so(0, 4), so(5, 7), so(8, 10)) {
        (Some(y), Some(m), Some(d)) => Ngay::moi(y, m, d),
        _ => None,
    };
    Ok((ngay.ok_or(Loi::Nhuong("ngày hôm nay lạ"))?, luc))
}

/// `wb.save(buf)` của sổ đã mở: bỏ giá trị tính sẵn của ô công thức, giờ sửa của sổ = lúc này (như openpyxl), → byte.
fn luu(mut so: xlsx::So<'_>) -> Kq<Vec<u8>> {
    bang_xlsx::bo_gia_tri_nho(&mut so).map_err(|_| Loi::Nhuong("bỏ giá trị tính sẵn"))?;
    let giay = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| Loi::Nhuong("đồng hồ lạ"))?
        .as_secs();
    so.dat_ngay_sua(i64::try_from(giay).unwrap_or(i64::MAX))
        .map_err(|_| Loi::Nhuong("ghi giờ sửa của sổ"))?;
    so.xong().map_err(|_| Loi::Nhuong("ghi xlsx"))
}

/// Mô hình sổ → sổ mới dựng (`openpyxl.Workbook()` + các lệnh sửa) → byte.
fn luu_moi(m: &mut bao_cao_ngay::bang::So) -> Kq<Vec<u8>> {
    let mut so = xlsx::So::moi("Sheet").map_err(|_| Loi::Nhuong("sổ mới"))?;
    bang_xlsx::ap(&mut so, &m.lay_sua()).map_err(|e| khong_chac(&e))?;
    luu(so)
}

/// Áp các lệnh sửa của mô hình vào sổ mở lại từ `nd` → byte.
fn luu_sua(nd: &[u8], m: &mut bao_cao_ngay::bang::So) -> Kq<Vec<u8>> {
    let Ok(mut so) = mo_so(nd.to_vec())? else {
        return nhuong("sổ mở lần hai hỏng");
    };
    bang_xlsx::ap(&mut so, &m.lay_sua()).map_err(|e| khong_chac(&e))?;
    luu(so)
}

/// `NguonCsdl.tao_bao_cao(thon)`: tao_mau + dung_sheet_dia_ban → byte của file mới.
fn tao_bao_cao(ng: &NguonCsdl, ten_xa: &str, cap: &str, thon: &[String]) -> Kq<Doc<Vec<u8>>> {
    let mut m = match loi_doc(tao_mau(ten_xa, thon, cap, "", &CAU))? {
        Ok(m) => m,
        Err(_) => return nhuong("tao_mau ValueError (bản Python lỗi 500)"),
    };
    let to_thon = ng.to_thon().map_err(|e| khong_chac(&e))?;
    let thon_cu = ng.thon_cu().map_err(|e| khong_chac(&e))?;
    let quy_doi = ng.quy_doi_to().map_err(|e| khong_chac(&e))?;
    if let Err(c) = loi_doc(dung_sheet_dia_ban(&mut m, thon, &to_thon, &thon_cu, quy_doi.as_ref()))? {
        return Ok(Err(c));
    }
    Ok(Ok(luu_moi(&mut m)?))
}

// ------------------------------------------------------------------------------------------------------------ GET tai-file
/// GET /api/v1/dia-ban/{id}/bao-cao-ngay/tai-file — tệp xlsx, nhật ký `tai_ve`.
pub async fn tai_file(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    dia_ban_duoc_xem(&mut *g.kn, &g.ai, id).await?;
    let Some(sha) = sha_tep(&mut *g.kn, id, DUONG).await? else {
        return Err(api(StatusCode::NOT_FOUND, "chua_co_file", CAU_CHUA_CO_FILE, None));
    };
    let nd = tokio::task::block_in_place(|| doc_kho(g.app, &sha))?;
    #[derive(Serialize)]
    struct Sau {
        tep: &'static str,
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "tai_ve",
        doi_tuong: "bao_cao_ngay",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: Some(Sau { tep: TEP }),
        dia_ban_id: Some(id),
    })
    .await?;
    Ok(TraLoi {
        status: StatusCode::OK,
        than: nd,
        phat_lai: false,
        huy: false,
        sau: None,
    })
}

// ------------------------------------------------------------------------------------------------------------ POST tao-file
#[derive(Serialize)]
struct Cau<'a> {
    cau: &'a str,
}

/// File mới dựng (lỗi đọc → câu)
type TepMoi = Doc<Vec<u8>>;

/// POST /api/v1/dia-ban/{id}/bao-cao-ngay/tao-file — có thôn mà chưa có file → dựng file theo mẫu.
pub async fn tao_file(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let goc = goc_kho(g.app)?;
    if !dia_ban_duoc_xem(&mut *g.kn, &g.ai, id).await? {
        return Err(api(StatusCode::FORBIDDEN, "khong_du_quyen", CAU_CHUA_TAO, None));
    }
    khoa(&mut *g.kn, id).await?;
    if sha_tep(&mut *g.kn, id, DUONG).await?.is_some() {
        return Err(api(StatusCode::CONFLICT, "da_co", "File báo cáo đã có.", None));
    }
    let tho = nguon::doc(&mut *g.kn, id).await?;
    let (_, ten_xa, cap) = cap_xa(&mut *g.kn, id).await?;
    let (thon, nd) = tokio::task::block_in_place(|| -> Kq<(Vec<String>, Option<TepMoi>)> {
        let ng = NguonCsdl::dung(&tho)?;
        let thon = ng.danh_sach_thon().map_err(|e| khong_chac(&e))?;
        if thon.is_empty() {
            return Ok((thon, None));
        }
        let nd = tao_bao_cao(&ng, &ten_xa, cap, &thon)?;
        Ok((thon, Some(nd)))
    })?;
    let nd = match nd {
        None => {
            let cau = format!("Chưa có {} nào — {} rồi mở lại trang.", chu_thon_bcn(cap), cau_khai_thon(cap));
            return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "chua_co_thon", &cau, None));
        }
        Some(Err(_)) => return nhuong("dựng sheet địa bàn ValueError (bản Python lỗi 500)"),
        Some(Ok(nd)) => nd,
    };
    can_nhuong_drive(g)?;
    ghi_het(&mut *g.kn, Some(g.ai.nguoi_id), &goc, id, vec![(DUONG, nd)]).await?;
    #[derive(Serialize)]
    struct SauNk<'a> {
        thon: &'a [String],
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "bao_cao_ngay",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: Some(SauNk { thon: &thon }),
        dia_ban_id: Some(id),
    })
    .await?;
    #[derive(Serialize)]
    struct Ra<'a> {
        thon: &'a [String],
        cau: String,
    }
    let cau = format!(
        "Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: {} {} ({}). Bấm **▶ Cập nhật hôm nay** để ghi số liệu.",
        thon.len(),
        chu_thon_bcn(cap),
        thon.join(", ")
    );
    tra(StatusCode::OK, &Ra { thon: &thon, cau })
}

// ------------------------------------------------------------------------------------------------------------ sửa file
/// `_sua_file`: đọc – sửa – ghi file báo cáo dưới khóa của địa bàn. `ham` sửa mô hình (lỗi ValueError → câu).
async fn sua_file(g: &mut Ghi<'_>, id: i64, ham: impl FnOnce(&mut bao_cao_ngay::bang::So, Ngay) -> loi::Kq<()>) -> Kq<()> {
    dia_ban_duoc_sua(&mut *g.kn, &g.ai, id).await?;
    let goc = goc_kho(g.app)?;
    khoa(&mut *g.kn, id).await?;
    let Some(sha) = sha_tep(&mut *g.kn, id, DUONG).await? else {
        return Err(api(StatusCode::NOT_FOUND, "chua_co_file", CAU_CHUA_CO_FILE, None));
    };
    let (ngay, _) = hom_nay(&mut *g.kn).await?;
    let app = g.app;
    let kq = tokio::task::block_in_place(|| -> Kq<Doc<Vec<u8>>> {
        let cu = doc_kho(app, &sha)?;
        let mut m = match mo_hinh(cu.clone())? {
            Ok((_, m)) => m,
            Err(c) => return Ok(Err(c)),
        };
        if let Err(c) = loi_doc(ham(&mut m, ngay))? {
            return Ok(Err(c));
        }
        Ok(Ok(luu_sua(&cu, &mut m)?))
    })?;
    let nd = match kq {
        Ok(nd) => nd,
        Err(c) => {
            return Err(api(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &format!("Không lưu được: {c}"),
                None,
            ));
        }
    };
    can_nhuong_drive(g)?;
    ghi_het(&mut *g.kn, Some(g.ai.nguoi_id), &goc, id, vec![(DUONG, nd)]).await
}

/// Thân `BanGiao` của một loại đất: số nguyên 0…SO_TOI_DA hay null; dạng khác (pydantic tự đổi kiểu / lỗi lồng) → nhường.
fn so_ban_giao(v: Option<&Value>) -> Kq<Option<i64>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::Number(n)) => match n.as_i64() {
            Some(s) if (0..=SO_TOI_DA).contains(&s) => Ok(Some(s)),
            _ => nhuong("số bàn giao ngoài khoảng hay không phải số nguyên"),
        },
        Some(_) => nhuong("số bàn giao kiểu khác"),
    }
}

/// PUT /api/v1/dia-ban/{id}/bao-cao-ngay/nhap-tay {thon, phan_khai_2026?, phan_khai_2027?, ban_giao?} — số nhập tay của một thôn.
pub async fn nhap_tay(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let thon = t.chu(
        "thon",
        &Chu {
            it: 1,
            nhieu: 120,
            mau: None,
        },
    );
    let thon = t.bat_buoc("thon", thon);
    let pk = ["phan_khai_2026", "phan_khai_2027"].map(|k| match t.so(k, 0, SO_TOI_DA) {
        Co::Gt(s) => Some(s),
        _ => None,
    });
    // ban_giao: dict[str, BanGiao] (max 7) — giữ thứ tự khóa không cần: chỉ tra theo mã loại, nhật ký JSONB tự xếp khóa
    let mut ban_giao: Vec<(String, Vec<Option<i64>>)> = Vec::new();
    match t.tho_gt("ban_giao").map(|v| v.get().trim_start().as_bytes().first().copied()) {
        None => {}
        Some(Some(b'{')) => {
            let raw = t.tho_gt("ban_giao").map(|v| v.get().to_string()).unwrap_or_default();
            let m: serde_json::Map<String, Value> = serde_json::from_str(&raw).map_err(|_| Loi::Nhuong("ban_giao đọc không được"))?;
            for (k, v) in &m {
                let Value::Object(o) = v else {
                    return nhuong("lỗi lồng trong ban_giao");
                };
                if k.contains('\0') {
                    return nhuong("khóa có NUL");
                }
                ban_giao.push((k.clone(), vec![so_ban_giao(o.get("giao_gcn"))?, so_ban_giao(o.get("giao_don"))?]));
            }
            if ban_giao.len() > 7 {
                t.sai("ban_giao");
            }
        }
        Some(_) => t.sai("ban_giao"), // dict_type (null cũng vậy: trường không nhận None)
    }
    t.xong()?;
    let mut la: Vec<&str> = ban_giao
        .iter()
        .map(|(k, _)| k.as_str())
        .filter(|k| !LOAI_DAT.iter().any(|(m, _)| m == k))
        .collect();
    la.sort_unstable();
    la.dedup();
    if !la.is_empty() {
        let cau = format!("Loại đất không có trong mẫu: {}", la.join(", "));
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            Some(("truong", "ban_giao".into())),
        ));
    }
    let bg = ban_giao.clone();
    let ten = thon.clone();
    sua_file(g, id, move |m, ngay| bao_cao_ngay::ghi_nhap_tay(m, &ten, &pk, &bg, ngay)).await?;
    #[derive(Serialize)]
    struct BanGiao {
        giao_gcn: Option<i64>,
        giao_don: Option<i64>,
    }
    #[derive(Serialize)]
    struct Sau<'a> {
        thon: &'a str,
        phan_khai_2026: Option<i64>,
        phan_khai_2027: Option<i64>,
        ban_giao: std::collections::BTreeMap<&'a str, BanGiao>,
    }
    let sau = Sau {
        thon: &thon,
        phan_khai_2026: pk[0],
        phan_khai_2027: pk[1],
        ban_giao: ban_giao
            .iter()
            .map(|(k, v)| {
                (
                    k.as_str(),
                    BanGiao {
                        giao_gcn: v.first().copied().flatten(),
                        giao_don: v.get(1).copied().flatten(),
                    },
                )
            })
            .collect(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "bao_cao_ngay",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: Some(sau),
        dia_ban_id: Some(id),
    })
    .await?;
    tra(
        StatusCode::OK,
        &Cau {
            cau: &format!("Đã lưu số nhập tay của {thon}."),
        },
    )
}

/// PUT /api/v1/dia-ban/{id}/bao-cao-ngay/ky-theo-doi {ky} — dòng "Kỳ theo dõi: …".
pub async fn ky_theo_doi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let ky = t.chu(
        "ky",
        &Chu {
            it: 0,
            nhieu: 80,
            mau: None,
        },
    );
    let ky = t.mac_dinh("ky", ky, String::new());
    t.xong()?;
    let k = ky.clone();
    sua_file(g, id, move |m, _| bao_cao_ngay::ghi_ky(m, Some(&k))).await?;
    #[derive(Serialize)]
    struct Sau<'a> {
        ky: &'a str,
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "bao_cao_ngay",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: Some(Sau { ky: &ky }),
        dia_ban_id: Some(id),
    })
    .await?;
    tra(
        StatusCode::OK,
        &Cau {
            cau: "Đã lưu kỳ theo dõi.",
        },
    )
}

// ------------------------------------------------------------------------------------------------------------ POST cap-nhat
/// Kết quả phần tính của ▶ Cập nhật hôm nay.
pub(crate) struct CapNhat {
    pub tep: Vec<(&'static str, Vec<u8>)>,
    pub tdp: Vec<String>,
    bo_qua: Vec<String>,
    canh_bao: Vec<String>,
}

/// `(ng.doc_tom_tat() or {}).get('tu_dem')` (ValueError → None).
fn tu_dem_cu(nd: Option<&[u8]>) -> Kq<Option<bao_cao_ngay::TuDem>> {
    let Some(nd) = nd else { return Ok(None) };
    let Ok(Some(_)) = tom_tat(nd)? else { return Ok(None) };
    let Ok(Cj::Tu(t)) = cj::doc_byte(nd) else {
        return nhuong("tóm tắt đọc không được bằng JSON của cau_hinh");
    };
    match t.lay("tu_dem") {
        None | Some(Cj::Rong) => Ok(None),
        Some(td) => cua::tu_dem(&ca_tu_j(td).map_err(|e| khong_chac(&e))?).map_err(|e| khong_chac(&e)),
    }
}

/// `chay(ng, ngay, tinh_lai=False, email)` của scripts/bao_cao_ngay.py trên nguồn CSDL. Err(câu) = không cập nhật được (câu ✗ đã sửa
/// như bản Python), lỗi đọc → câu của `_cau_file_hong`.
#[allow(clippy::too_many_arguments)]
pub(crate) fn chay(
    ng: &NguonCsdl,
    file: Option<Vec<u8>>,
    tom: Option<&[u8]>,
    ten_xa: &str,
    cap: &str,
    ngay: Ngay,
    luc: &str,
    email: &str,
) -> Kq<Result<CapNhat, (&'static str, String)>> {
    let hong = |c: String| Ok(Err((FILE_HONG, cau_file_hong(&c))));
    let mut tep = Vec::new();
    let file = match file {
        Some(f) => f,
        None => {
            let thon = ng.danh_sach_thon().map_err(|e| khong_chac(&e))?;
            if thon.is_empty() {
                return Ok(Err((
                    "khong_cap_nhat_duoc",
                    // câu của scripts/bao_cao_ngay.chay (dòng lệnh — chưa theo cấp)
                    format!("Chưa có thôn / TDP nào của địa bàn — {}.", cau_khai_thon("")),
                )));
            }
            match tao_bao_cao(ng, ten_xa, cap, &thon)? {
                Ok(nd) => {
                    tep.push((DUONG, nd.clone()));
                    nd
                }
                Err(c) => return hong(c),
            }
        }
    };
    let cac_sheet: Vec<String> = match mo_so(file.clone())? {
        Ok(so) => so.cac_sheet().map(|m| m.ten().to_string()).collect(),
        Err(c) => return hong(c),
    };
    let ng_file = ng.theo_file(&cac_sheet);
    let sl = match loi_doc(so_lieu_hien_tai(&ng_file, &cac_sheet, &CAU))? {
        Ok(sl) => sl,
        Err(c) => return hong(c),
    };
    if sl.tdp.is_empty() {
        let dau: Vec<&str> = sl.bo_qua.iter().take(5).map(String::as_str).collect();
        let cau = format!(
            "Chưa thôn nào có thửa Bước 1 hay hồ sơ đã thu (sheet: {}{}).",
            dau.join(", "),
            if sl.bo_qua.len() > 5 { "…" } else { "" }
        );
        return Ok(Err(("khong_cap_nhat_duoc", cau)));
    }
    let tu_dem = tu_dem_cu(tom)?;
    let mut m = match mo_hinh(file.clone())? {
        Ok((_, m)) => m,
        Err(c) => return hong(c),
    };
    let buoc = (|| -> loi::Kq<bao_cao_ngay::KqDien> {
        sheet_tong(&m)?;
        let kq = dien_bao_cao(&mut m, ngay, &sl.tdp, tu_dem.as_ref(), Some(&sl.phan_khai), cap)?;
        dung_sheet_dia_ban(
            &mut m,
            &ng_file.danh_sach_thon()?,
            &ng.to_thon()?,
            &ng.thon_cu()?,
            ng.quy_doi_to()?.as_ref(),
        )?;
        dung_sheet_luu_y(&mut m, ngay, &sl.phan_khai, &sl.bo_qua, &CAU, cap)?;
        Ok(kq)
    })();
    let kq = match loi_doc(buoc)? {
        Ok(kq) => kq,
        Err(c) => return hong(c),
    };
    let mut canh_bao = sl.canh_bao.clone();
    canh_bao.extend(kq.canh_bao.iter().cloned());
    tep.push((DUONG, luu_sua(&file, &mut m)?));
    // bao_cao_ngay.json: {'phien_ban', 'luc', 'may', 'email', **kq} (luc, may của máy chủ)
    let kc = |e: loi::Loi| khong_chac(&e);
    let Cj::Tu(tom) = j_tu_ca(&cua::kq_dien_json(&kq)).map_err(kc)? else {
        return nhuong("kết quả điền");
    };
    let mut tt = CjTu::default();
    tt.dat("phien_ban", Cj::Nguyen(PHIEN_BAN));
    tt.dat("luc", Cj::Chu(luc.to_string()));
    tt.dat("may", Cj::Chu(MAY.to_string()));
    tt.dat("email", Cj::Chu(email.to_string()));
    let mut tom = tom;
    tom.dat("canh_bao", Cj::Ds(canh_bao.iter().map(|s| Cj::Chu(s.clone())).collect()));
    tom.dat("bo_qua", Cj::Ds(sl.bo_qua.iter().map(|s| Cj::Chu(s.clone())).collect()));
    tom.dat("phan_khai", j_tu_ca(&cua::thong_ke_json(&sl.phan_khai)).map_err(kc)?);
    tom.dat("tinh_lai", Cj::Rong);
    tt.0.extend(tom.0);
    tep.push((DUONG_TOM_TAT, cj::ghi(&Cj::Tu(tt), Some(1), false).into_bytes()));
    let mut tdp: Vec<String> = kq.tdp.iter().map(|(t, _, _)| t.clone()).collect();
    tdp.sort();
    Ok(Ok(CapNhat {
        tep,
        tdp,
        bo_qua: sl.bo_qua,
        canh_bao,
    }))
}

/// POST /api/v1/dia-ban/{id}/bao-cao-ngay/cap-nhat — ▶ Cập nhật hôm nay, chạy ngay trong yêu cầu.
pub async fn cap_nhat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    dia_ban_duoc_sua(&mut *g.kn, &g.ai, id).await?;
    let goc = goc_kho(g.app)?;
    khoa(&mut *g.kn, id).await?;
    let tho = nguon::doc(&mut *g.kn, id).await?;
    let (_, ten_xa, cap) = cap_xa(&mut *g.kn, id).await?;
    let sha = sha_tep(&mut *g.kn, id, DUONG).await?;
    let sha_tt = sha_tep(&mut *g.kn, id, DUONG_TOM_TAT).await?;
    let (ngay, luc) = hom_nay(&mut *g.kn).await?;
    let email = g.ai.email.clone();
    let app = g.app;
    let kq = tokio::task::block_in_place(|| {
        let file = sha.as_deref().map(|s| doc_kho(app, s)).transpose()?;
        let tom = sha_tt.as_deref().map(|s| doc_kho(app, s)).transpose()?;
        let ng = NguonCsdl::dung(&tho)?;
        chay(&ng, file, tom.as_deref(), &ten_xa, cap, ngay, &luc, &email)
    })?;
    let kq = match kq {
        Ok(kq) => kq,
        Err((ma, cau)) => return Err(api(StatusCode::UNPROCESSABLE_ENTITY, ma, &cau, None)),
    };
    can_nhuong_drive(g)?;
    ghi_het(&mut *g.kn, Some(g.ai.nguoi_id), &goc, id, kq.tep).await?;
    #[derive(Serialize)]
    struct SauNk<'a> {
        cap_nhat: String,
        thon: &'a [String],
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "bao_cao_ngay",
        doi_tuong_id: Some(id.to_string()),
        truoc: None::<Rong>,
        sau: Some(SauNk {
            cap_nhat: ngay.iso(),
            thon: &kq.tdp,
        }),
        dia_ban_id: Some(id),
    })
    .await?;
    #[derive(Serialize)]
    struct Ra<'a> {
        cau: String,
        ma: i64,
        so_thon: usize,
        bo_qua: &'a [String],
        canh_bao: &'a [String],
    }
    tra(
        StatusCode::OK,
        &Ra {
            cau: format!("Đã cập nhật báo cáo: {} {} có số liệu.", kq.tdp.len(), chu_thon_bcn(cap)),
            ma: 0,
            so_thon: kq.tdp.len(),
            bo_qua: &kq.bo_qua,
            canh_bao: &kq.canh_bao,
        },
    )
}
