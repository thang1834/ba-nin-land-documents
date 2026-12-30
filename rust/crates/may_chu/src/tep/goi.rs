//! GET /api/v1/tho/viec/{id}/goi (routers/tho.py::goi_vung_tam): gói vùng tạm cho máy thợ đang giữ việc — cây data/ của địa bàn
//! (dia_ban.json + Biểu 1 + thon.json), JSON hồ sơ + bảng rà soát của phiên, rồi ZIP cả cây. Máy thợ kéo từng PDF trong gói qua
//! /tho/tep/{sha256} (ghi_tep_goi khóa đúng các tệp này).
//!
//! Luồng đúng như bản Python: khóa việc (409 mat_viec nếu máy này không giữ) → loại phải là ocr / buoc_1 / doc_ban_do (422) →
//! việc ocr chuẩn hóa (chuan_hoa_viec_ocr: tệp kèm việc → hồ sơ quét của thôn) → commit (nhả khóa dòng việc trước khi dựng gói,
//! vài giây) → dựng cây trong thư mục tạm → lô OCR thì cất bản gốc manifest / tong_ket vào kho (ghi_goc_lo) + commit → ZIP cây →
//! rollback → ghi_tep_goi + commit → phát ZIP `viec_{id}.zip`.
//!
//! Nhường Python: chưa đặt kho tệp (chỉ ghi_goc_lo bỏ qua khi không có kho, như bản Python — gói vẫn phát), dung_dia_ban / ghi_bang
//! lỗi, tệp của gói không có trên đĩa, dữ liệu dạng lạ (tham_so, JSON hồ sơ, bảng rà soát, cây tệp địa bàn), tên tệp / đường dẫn lạ.
//! Tuyến TẮT mặc định (công tắc `ghi`), bật sau khi test parity pass trên máy quản trị với dữ liệu thật.
//!
//! Khác bản Python (đã khai): ZIP là STORED thay vì DEFLATED (gói to hơn trên đường truyền) và mọi mục cùng mốc giờ 1980 (GoiZip
//! luc=None) thay vì giờ sửa từng tệp — parity so theo cấu trúc sau khi giải nén, như nhóm A đã chốt cho ZIP (quyết định 07/12/2026).
//! Gói giữ cả cây trong bộ nhớ lúc dựng (Nguon::Byte) như A3 — cây vùng tạm không nằm trong kho nên không phát trực tiếp từ kho được.
//! `loc_chu` null trong tham_so: bản Python nối None vào đối số, bản Rust coi như mặc định 'tat_ca' (J không phân biệt khóa vắng mặt
//! với null).

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

use axum::body::Bytes;
use hyper::StatusCode;
use hyper::header::{self, HeaderValue};
use sha2::{Digest, Sha256};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::bao_cao::{commit, giao_dich};
use super::goi_zip::{GoiZip, Nguon};
use super::kho::goc;
use super::{Than, TraTep, YeuCau, gt};
use crate::json_py::J as Jp;
use crate::loi_api::{Kq, Loi, api, cam, khong_co};
use crate::tuyen::ra_soat_dong::{self as rd};
use crate::tuyen::viec::{MOT, Viec, ra_viec};
use crate::tuyen_ghi::kho::nhan as kho_nhan;
use crate::tuyen_ghi::{KHOA_SU_KIEN, dat_ngu_canh, uuid4_hex};
use crate::viec_chung::{DON_TEP_GOI, THEM_TEP_GOI};
use cau_hinh::duong_dan::{CuaDiaBan, cua_dia_ban, thu_muc_dot};
use cau_hinh::nguon::{parse_name, safe_stem};
use cau_hinh::phien::{phien_ddk_cua, phien_ocr_cua};
use loi::chu::ten_don_vi;
use loi::gia::{Tu, V};
use loi::ma::{khoa_ma_ho_so, ten_thu_muc_ho_so};

/// viec.MAT_VIEC — câu 409 khi máy này không còn giữ việc.
const CAU_MAT_VIEC: &str =
    "Máy này không còn giữ việc đó (việc đã bị hủy, đã xong, hoặc hết hạn thuê và máy khác đã nhận) — dừng làm, không gửi kết quả.";
/// may_tho.FILE_THO — _tho.json trong gói vùng tạm.
const FILE_THO: &str = "_tho.json";
/// may_tho.DAT — chỗ giữ thư mục địa bàn trong đối số script.
const DAT: &str = "{dia_ban}";
/// bo_chay.COT_BIEU_1 — (khóa, cột, tiêu đề) của Biểu 1 tối giản.
const COT_BIEU_1: [(&str, u32, &str); 5] = [
    ("ma", 3, "Số phát hành GCN"),
    ("chu", 8, "Họ và tên chủ sử dụng"),
    ("to", 22, "Số hiệu tờ trên bản đồ địa chính"),
    ("thua", 23, "Số thứ tự thửa trên bản đồ địa chính"),
    ("dia_chi", 24, "Địa chỉ thửa đất"),
];
/// Nhóm E+B đã hoãn tuyến này (PR #990) vì RS/review chưa có bản Rust — nay nhóm A đã port xong nên không còn chặn (xem khảo sát
/// ~/workspace/nhom-goi/KHAO-SAT-GOI.md).
///
/// Kết quả của viec._dang_giu: việc đã khóa, hoặc việc đó nhưng máy này không giữ (409 kèm việc hiện tại).
enum Giu {
    Co(Viec),
    Mat(Viec),
}

/// Gói vùng tạm đã dựng: sha256 các tệp của gói theo thứ tự trong _tho.json (để ghi_tep_goi), và có phải lô OCR không (để ghi_goc_lo).
struct Tho {
    tep: Vec<String>,
    nhom: bool,
}

/// Thư mục tạm tự xóa khi ra khỏi hàm (kể cả khi lỗi giữa chừng).
struct Tam(PathBuf);

impl Drop for Tam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// GET /api/v1/tho/viec/{id}/goi?lan_nhan= — quyền ADMIN (quản trị viên, thiết bị máy thợ hay không).
pub async fn goi(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let (mut gd, ai) = giao_dich(yc).await?;
    if !ai.la_admin() {
        return Err(cam("Chỉ quản trị viên làm được việc này."));
    }
    let lan_nhan = match yc.tham_so("lan_nhan")? {
        Some(s) => s.parse::<i64>().map_err(|_| Loi::Nhuong("lan_nhan không phải số"))?,
        None => return Err(Loi::Nhuong("thiếu tham số lan_nhan")),
    };
    let tho = thiet_bi_tho(&mut gd, ai.thiet_bi_id).await?;
    let mut v = match dang_giu(&mut gd, ai.thiet_bi_id, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(v) => return mat_viec(v),
    };
    if !matches!(v.loai.as_str(), "ocr" | "buoc_1" | "doc_ban_do") {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Việc này không có gói vùng tạm.",
            None,
        ));
    }
    if v.loai == "ocr" {
        chuan_hoa_viec_ocr(&mut gd, &mut v).await?;
    }
    gd.commit().await?; // nhả khóa dòng việc trước khi dựng gói (vài giây)
    // Kho tệp chỉ ghi_goc_lo cần; không có kho thì bỏ qua bước đó như bản Python, gói vẫn phát.
    let kho = goc(yc).ok();
    let mut tx2 = yc.app.be.begin().await?;
    dat_ngu_canh(&mut tx2, &ai, if tho { "ocr" } else { "tay" }).await?;
    let v2 = doc_viec(&mut tx2, id).await?;
    let tam = std::env::temp_dir().join(format!("banin_goi_{}", uuid4_hex()?));
    let goc_tam = tam.join("goc");
    std::fs::create_dir_all(&goc_tam).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
    let _tam = Tam(tam);
    let dung = if v2.loai == "ocr" {
        dung_goi_ocr(&mut tx2, &v2, &goc_tam).await?
    } else {
        dung_goi_buoc(&mut tx2, &v2, &goc_tam).await?
    };
    if dung.nhom
        && let Some(kho) = &kho
    {
        ghi_goc_lo(&mut tx2, kho, &v2).await?;
        tx2.commit().await?;
    }
    let muc = thu_thap(&goc_tam)?;
    let goi_zip = GoiZip::moi(muc.into_iter().map(|(t, b)| (t, Nguon::Byte(b))).collect(), None)?;
    let mut tx3 = yc.app.be.begin().await?;
    dat_ngu_canh(&mut tx3, &ai, if tho { "ocr" } else { "tay" }).await?;
    ghi_tep_goi(&mut tx3, id, &dung.tep).await?;
    let co = goi_zip.co;
    let mut tl = TraTep::byte(StatusCode::OK, Vec::new())
        .dau(header::CONTENT_DISPOSITION, gt(&format!("attachment; filename=\"viec_{id}.zip\""))?)
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store, no-transform"))
        .dau(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"))
        .dau(header::ACCEPT_RANGES, HeaderValue::from_static("bytes"))
        .dau(header::CONTENT_LENGTH, HeaderValue::from(co))
        .dau(header::CONTENT_TYPE, HeaderValue::from_static("application/zip"));
    tl.than = Than::Goi(goi_zip.phat(kho.unwrap_or_default(), 0, co.saturating_sub(1)));
    commit(tx3, tl)
}

/// Thiết bị gọi có phải máy thợ không (để đặt ngữ cảnh `banin.nguon` cho các giao dịch sau, như giao_dich).
async fn thiet_bi_tho(kn: &mut PgConnection, thiet_bi_id: i64) -> Kq<bool> {
    let loai: Option<String> = sqlx::query_scalar("SELECT loai FROM thiet_bi WHERE id = $1")
        .bind(thiet_bi_id)
        .fetch_optional(&mut *kn)
        .await?;
    Ok(loai.as_deref() == Some("tho"))
}

/// viec._dang_giu: việc thiết bị này đang giữ đúng lần nhận `lan_nhan` (đã khóa dòng FOR UPDATE).
async fn dang_giu(kn: &mut PgConnection, thiet_bi_id: i64, id: i64, lan_nhan: i64) -> Kq<Giu> {
    // Câu SQL chỉ ghép hằng MOT nội bộ (không có input người dùng) nên bọc `AssertSqlSafe` là an toàn.
    let cau = format!("{MOT} FOR UPDATE");
    let r = sqlx::query(sqlx::AssertSqlSafe(cau)).bind(id).fetch_optional(&mut *kn).await?;
    let Some(r) = r else {
        return Err(khong_co("Không có việc này."));
    };
    let v = ra_viec(&r)?;
    if v.trang_thai == "dang_lam" && v.thiet_bi_nhan_id == Some(thiet_bi_id) && i64::from(v.lan_nhan) == lan_nhan {
        Ok(Giu::Co(v))
    } else {
        Ok(Giu::Mat(v))
    }
}

/// viec theo id, không khóa (đọc lại sau khi commit lần 1, như `phien.get` của bản Python).
async fn doc_viec(kn: &mut PgConnection, id: i64) -> Kq<Viec> {
    let r = sqlx::query(MOT).bind(id).fetch_optional(&mut *kn).await?;
    match r {
        Some(r) => ra_viec(&r),
        None => Err(khong_co("Không có việc này.")),
    }
}

/// 409 mat_viec kèm việc hiện tại — thân giữ thứ tự khóa như bản Python ({loi, ma, hien_tai}).
fn mat_viec(v: Viec) -> Kq<TraTep> {
    let than = format!(
        "{{\"loi\": {}, \"ma\": \"mat_viec\", \"hien_tai\": {}}}",
        serde_json::to_string(CAU_MAT_VIEC).map_err(|_| Loi::Nhuong("không viết được trả lời"))?,
        serde_json::to_string(&v).map_err(|_| Loi::Nhuong("không viết được trả lời"))?,
    );
    Ok(TraTep::json(StatusCode::CONFLICT, than.into_bytes()))
}

/// `v.tham_so or {}` của bản Python, giữ thứ tự khóa; không phải dict → nhường.
fn tham_so(v: &Viec) -> Kq<Vec<(String, Jp)>> {
    let text = v.tham_so.as_deref().map(|r| r.get()).unwrap_or("null");
    match Jp::doc(text)? {
        Jp::Dict(ds) => Ok(ds),
        Jp::Trong => Ok(Vec::new()),
        _ => Err(Loi::Nhuong("tham_so của việc không phải dict")),
    }
}

/// `d[k] = v` trên dict giữ thứ tự khóa: khóa đã có giữ chỗ (như gán dict của Python).
fn dat(ds: &mut Vec<(String, Jp)>, k: &str, v: Jp) {
    if let Some(x) = ds.iter_mut().find(|(x, _)| x == k) {
        x.1 = v;
    } else {
        ds.push((k.to_string(), v));
    }
}

/// `d.get(k)` trên dict giữ thứ tự khóa; không có → Jp::Trong.
fn lay<'a>(ds: &'a [(String, Jp)], k: &str) -> &'a Jp {
    ds.iter().find(|(x, _)| x == k).map(|(_, v)| v).unwrap_or(&Jp::Trong)
}

/// Giá trị truthy như bản Python ('' / 0 / [] / {} / False / null đều falsy).
fn truthy(j: &Jp) -> bool {
    match j {
        Jp::Trong => false,
        Jp::Dung(b) => *b,
        Jp::So(s) => s != "0" && s != "0.0",
        Jp::Chu(s) => !s.is_empty(),
        Jp::Ds(ds) => !ds.is_empty(),
        Jp::Dict(ds) => !ds.is_empty(),
    }
}

/// `json.dumps(v, ensure_ascii=False)` của một dict đã parse từ JSONB — đúng từng byte như bản Python (Jp::dumps).
fn dumps(ds: &[(String, Jp)]) -> Kq<String> {
    Jp::Dict(ds.to_vec()).dumps()
}

/// Ghi chữ / byte vào cây tạm (tạo thư mục cha như _write_json của bản Python).
fn ghi_tam(duong: &Path, noi_dung: &[u8]) -> Kq<()> {
    if let Some(cha) = duong.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
    }
    std::fs::write(duong, noi_dung).map_err(|_| Loi::Nhuong("không ghi được tệp tạm"))?;
    Ok(())
}

/// Đường dẫn trong cây tạm, dạng posix tương đối goc (như `Path.relative_to(goc).as_posix()`).
fn tuong_doi(goc: &Path, duong: &Path) -> Kq<String> {
    let rel = duong.strip_prefix(goc).map_err(|_| Loi::Nhuong("đường dẫn ngoài cây tạm"))?;
    Ok(rel
        .components()
        .map(|c| c.as_os_str().to_string_lossy().into_owned())
        .collect::<Vec<_>>()
        .join("/"))
}

/// Thu thập mọi tệp dưới cây tạm (chỉ tệp, không thư mục), xếp theo đường tương đối như `sorted(goc.rglob('*'))` của bản Python.
fn thu_thap(goc: &Path) -> Kq<Vec<(String, Vec<u8>)>> {
    fn di(duong: &Path, goc: &Path, ra: &mut Vec<(String, Vec<u8>)>) -> Kq<()> {
        let mut muc: Vec<PathBuf> = std::fs::read_dir(duong)
            .map_err(|_| Loi::Nhuong("không đọc được thư mục tạm"))?
            .filter_map(|e| e.ok().map(|e| e.path()))
            .collect();
        muc.sort();
        for m in muc {
            if m.is_dir() {
                di(&m, goc, ra)?;
            } else if m.is_file() {
                let noi_dung = std::fs::read(&m).map_err(|_| Loi::Nhuong("không đọc được tệp tạm"))?;
                ra.push((tuong_doi(goc, &m)?, noi_dung));
            }
        }
        Ok(())
    }
    let mut ra = Vec::new();
    di(goc, goc, &mut ra)?;
    ra.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(ra)
}

/// `ho_so_quet.chuan_duong` (nhap.rs): → 'a/b.pdf'; đường dẫn bản Python từ chối → nhường.
fn chuan_duong(duong: &str) -> Kq<String> {
    let p = duong.replace('\\', "/");
    let p = loi::py::cat_chu(loi::py::cat(&p), "/");
    let phan: Vec<&str> = p.split('/').filter(|x| !x.is_empty() && *x != ".").collect();
    if phan.is_empty() || phan.iter().any(|x| *x == ".." || x.contains(':')) || p.contains('\0') {
        return Err(Loi::Nhuong("đường dẫn tệp không hợp lệ"));
    }
    Ok(phan.join("/"))
}

/// `tep_id` (nhap.rs): id của tep theo sha256, chưa có thì thêm.
async fn tep_id(kn: &mut PgConnection, sha: &str, co: i64) -> Kq<i64> {
    let id: Option<i64> = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_optional(&mut *kn)
        .await?;
    if let Some(id) = id {
        return Ok(id);
    }
    Ok(sqlx::query_scalar("INSERT INTO tep (sha256, co) VALUES ($1, $2) RETURNING id")
        .bind(sha)
        .bind(co)
        .fetch_one(&mut *kn)
        .await?)
}

/// Kết quả của `ho_so_quet.ghi` (nhap.rs::Kq4).
struct Kq4 {
    them: i64,
    thay: i64,
    giu: i64,
    bo: i64,
}

/// `ho_so_quet.ghi` (nhap.rs::ghi_ho_so_quet) viết lại cho `&mut PgConnection` — bản gốc nhận `&mut Ghi` (không dựng được ở tep/)
/// và lấy `nguoi_tao_id` của người gọi; bản Python ở đây ghi người tạo việc. `bo_khac` luôn False (chuan_hoa không truyền).
async fn ghi_ho_so_quet(
    kn: &mut PgConnection,
    db: i64,
    loai: &str,
    ten_dv: &str,
    cac_tep: &[(String, String, i64)],
    nguoi_tao_id: Option<i64>,
) -> Kq<Kq4> {
    let mut co: HashMap<String, (i64, i64)> = HashMap::new();
    for r in sqlx::query("SELECT id, duong, tep_id FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3")
        .bind(db)
        .bind(loai)
        .bind(ten_dv)
        .fetch_all(&mut *kn)
        .await?
    {
        co.insert(r.try_get("duong")?, (r.try_get("id")?, r.try_get("tep_id")?));
    }
    let mut kq = Kq4 {
        them: 0,
        thay: 0,
        giu: 0,
        bo: 0,
    };
    let mut da = HashSet::new();
    for (duong, sha, so_byte) in cac_tep {
        let duong = chuan_duong(duong)?;
        if !da.insert(duong.clone()) {
            continue;
        }
        let tid = tep_id(kn, sha, *so_byte).await?;
        match co.get(&duong) {
            None => {
                sqlx::query(
                    "INSERT INTO ho_so_quet (dia_ban_id, loai, don_vi, duong, tep_id, nguoi_tao_id) VALUES ($1, $2, $3, $4, $5, $6)",
                )
                .bind(db)
                .bind(loai)
                .bind(ten_dv)
                .bind(&duong)
                .bind(tid)
                .bind(nguoi_tao_id)
                .execute(&mut *kn)
                .await?;
                kq.them += 1;
            }
            Some((id, cu)) if *cu != tid => {
                sqlx::query("UPDATE ho_so_quet SET tep_id = $2 WHERE id = $1")
                    .bind(id)
                    .bind(tid)
                    .execute(&mut *kn)
                    .await?;
                kq.thay += 1;
            }
            Some(_) => kq.giu += 1,
        }
    }
    Ok(kq)
}

/// `MT.chuan_hoa_viec_ocr`: việc ocr còn thiếu đơn vị / phiên → tìm thôn từ tham_so, ghi các tệp kèm việc vào hồ sơ quét của thôn,
/// tra phiên ocr của đơn vị, bổ sung tham_so + phien_ocr_id, báo sự kiện đồng bộ nếu có thay đổi hồ sơ quét.
async fn chuan_hoa_viec_ocr(kn: &mut PgConnection, v: &mut Viec) -> Kq<()> {
    let mut ts = tham_so(v)?;
    if matches!(lay(&ts, "don_vi"), Jp::Chu(s) if !s.is_empty()) {
        return Ok(());
    }
    let thon = match lay(&ts, "thon") {
        Jp::Chu(s) if !s.is_empty() => s.clone(),
        _ => return Ok(()),
    };
    let loai = if matches!(lay(&ts, "loai_ho_so"), Jp::Chu(s) if s == "ddk") {
        "ddk"
    } else {
        "gcn"
    };
    let don_vi = ten_don_vi(&thon);
    let mut cac_tep: Vec<(String, String)> = Vec::new();
    let mut cac_sha: Vec<String> = Vec::new();
    if let Jp::Ds(ho_so) = lay(&ts, "ho_so") {
        for h in ho_so {
            let Jp::Dict(hd) = h else {
                return Err(Loi::Nhuong("ho_so trong tham_so không phải dict"));
            };
            let ma = match lay(hd, "ma") {
                Jp::Chu(s) => s.clone(),
                _ => return Err(Loi::Nhuong("ho_so trong tham_so thiếu mã")),
            };
            if let Jp::Ds(tep) = lay(hd, "tep") {
                for t in tep {
                    let Jp::Dict(td) = t else {
                        return Err(Loi::Nhuong("tep trong tham_so không phải dict"));
                    };
                    let ten = match lay(td, "ten") {
                        Jp::Chu(s) => s.clone(),
                        _ => return Err(Loi::Nhuong("tep trong tham_so thiếu tên")),
                    };
                    let sha = match lay(td, "sha256") {
                        Jp::Chu(s) => s.clone(),
                        _ => return Err(Loi::Nhuong("tep trong tham_so thiếu sha256")),
                    };
                    cac_tep.push((format!("{ma}/{ten}"), sha.clone()));
                    cac_sha.push(sha);
                }
            }
        }
    }
    if cac_sha.is_empty() {
        cac_sha.push(String::new()); // [''] như bản Python khi không có tệp kèm
    }
    let hang = sqlx::query("SELECT sha256, co FROM tep WHERE sha256 = ANY($1)")
        .bind(&cac_sha)
        .fetch_all(&mut *kn)
        .await?;
    let mut co = HashMap::new();
    for r in hang {
        co.insert(r.try_get::<String, _>("sha256")?, r.try_get::<i64, _>("co")?);
    }
    let cac: Vec<(String, String, i64)> = cac_tep
        .into_iter()
        .map(|(d, s)| {
            let c = co.get(&s).copied().unwrap_or(0);
            (d, s, c)
        })
        .collect();
    let kq = ghi_ho_so_quet(kn, v.dia_ban_id, loai, &don_vi, &cac, v.nguoi_tao_id).await?;
    let ma_phien = if loai == "ddk" {
        phien_ddk_cua(&don_vi).map_err(|_| Loi::Nhuong("đơn vị lạ"))?
    } else {
        phien_ocr_cua(&don_vi).map_err(|_| Loi::Nhuong("đơn vị lạ"))?
    };
    let phien_id: Option<i64> = sqlx::query_scalar("SELECT id FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2")
        .bind(v.dia_ban_id)
        .bind(&ma_phien)
        .fetch_optional(&mut *kn)
        .await?;
    dat(&mut ts, "don_vi", Jp::Chu(don_vi.clone()));
    dat(&mut ts, "loai", Jp::Chu(loai.to_string()));
    dat(&mut ts, "ma_phien", Jp::Chu(ma_phien.clone()));
    dat(&mut ts, "ghi_de", Jp::Dung(false));
    dat(&mut ts, "ocr_lai", Jp::Ds(vec![]));
    dat(&mut ts, "ke_ca_da_lam", Jp::Dung(false));
    let ts_moi = dumps(&ts)?;
    if let Some(p) = phien_id {
        if v.phien_ocr_id.is_none() {
            sqlx::query("UPDATE viec SET tham_so = $1::jsonb, phien_ocr_id = $2 WHERE id = $3")
                .bind(&ts_moi)
                .bind(p)
                .bind(v.id)
                .execute(&mut *kn)
                .await?;
        } else {
            sqlx::query("UPDATE viec SET tham_so = $1::jsonb WHERE id = $2")
                .bind(&ts_moi)
                .bind(v.id)
                .execute(&mut *kn)
                .await?;
        }
    } else {
        sqlx::query("UPDATE viec SET tham_so = $1::jsonb WHERE id = $2")
            .bind(&ts_moi)
            .bind(v.id)
            .execute(&mut *kn)
            .await?;
    }
    if kq.them > 0 || kq.thay > 0 {
        let du_lieu = serde_json::json!({"loai": loai, "don_vi": don_vi, "them": kq.them, "thay": kq.thay, "giu": kq.giu, "bo": kq.bo});
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(KHOA_SU_KIEN)
            .execute(&mut *kn)
            .await?;
        sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, 'sua', 'ho_so_quet', $2, $3)")
            .bind(v.dia_ban_id)
            .bind(v.dia_ban_id.to_string())
            .bind(Json(&du_lieu))
            .execute(&mut *kn)
            .await?;
    }
    Ok(())
}

/// `khoa_nhom` (may_tho.py): nhóm của một đường dẫn nguồn — thư mục đầu khóa, nếu không thì mã trong tên tệp, còn lại ''.
fn khoa_nhom(duong: &str) -> String {
    if let Some(i) = duong.find('/') {
        return khoa_ma_ho_so(&duong[..i]);
    }
    let tf = parse_name(duong);
    if tf.ly_do.is_empty() {
        khoa_ma_ho_so(&tf.ma)
    } else {
        String::new()
    }
}

/// `HQ._ma_ung_vien` (may_tho.py): các ứng viên từ một đường dẫn nguồn — thư mục cha, cộng mã trong tên tệp nếu parse được.
fn ma_ung_vien(duong: &str) -> HashSet<String> {
    let mut ung = HashSet::new();
    let mut phan: Vec<&str> = duong.split('/').collect();
    if let Some(ten) = phan.pop() {
        for c in phan {
            ung.insert(c.to_string());
        }
        let tf = parse_name(ten);
        if tf.ly_do.is_empty() {
            ung.insert(tf.ma);
        }
    }
    ung.into_iter().filter(|x| !x.is_empty()).map(|x| khoa_ma_ho_so(&x)).collect()
}

/// Một dòng của danh sách đã làm (SS.doc_da_lam): `dong` và `ma` luôn có; `to_thua` / `chu` / `dia_chi` NULL giữ None.
struct DongDaLam {
    dong: i32,
    ma: String,
    to_thua: Option<String>,
    chu: Option<String>,
    dia_chi: Option<String>,
}

/// `SS.doc_da_lam` (so_sach.py): danh sách đã làm của địa bàn → (các dòng theo số dòng, tên file, sheet), hoặc None khi chưa nhập.
/// `da_lam_nguon` một dòng theo dia_ban_id; `da_lam_dong` theo dia_ban_id, xếp theo dong.
async fn doc_da_lam(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Option<(Vec<DongDaLam>, String, String)>> {
    let nguon = sqlx::query("SELECT ten, sheet FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_optional(&mut *kn)
        .await?;
    let Some(nguon) = nguon else {
        return Ok(None);
    };
    let ten: String = nguon.try_get("ten")?;
    let sheet: String = nguon.try_get("sheet")?;
    let hang = sqlx::query("SELECT dong, ma, to_thua, chu, dia_chi FROM da_lam_dong WHERE dia_ban_id = $1 ORDER BY dong")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    let mut dong = Vec::new();
    for r in hang {
        dong.push(DongDaLam {
            dong: r.try_get("dong")?,
            ma: r.try_get("ma")?,
            to_thua: r.try_get("to_thua")?,
            chu: r.try_get("chu")?,
            dia_chi: r.try_get("dia_chi")?,
        });
    }
    Ok(Some((dong, ten, sheet)))
}

/// `mo_hinh.ThonCuGiuThuTu`: dưới CSDL là danh sách [{"ten", "to"}] (dạng cũ là dict), ra ngoài là {thôn cũ: [tờ]} đúng thứ tự
/// khai; tên lặp thì giá trị sau giữ chỗ cũ (dict của Python).
fn thon_cu_dict(text: &str) -> Kq<Vec<(String, Jp)>> {
    match Jp::doc(text)? {
        Jp::Trong => Ok(Vec::new()),
        Jp::Dict(ds) => Ok(ds),
        Jp::Ds(items) => {
            let mut ds: Vec<(String, Jp)> = Vec::new();
            for it in items {
                let Jp::Dict(d) = it else {
                    return Err(Loi::Nhuong("thon_cu dạng lạ"));
                };
                let ten = match lay(&d, "ten") {
                    Jp::Chu(s) => s.clone(),
                    _ => return Err(Loi::Nhuong("thon_cu dạng lạ")),
                };
                let to = lay(&d, "to").clone();
                dat(&mut ds, &ten, to);
            }
            Ok(ds)
        }
        _ => Err(Loi::Nhuong("thon_cu dạng lạ")),
    }
}

/// `bo_chay.dung_dia_ban`: cây địa bàn của gói — dia_ban.json (kèm Biểu 1 nếu có danh sách đã làm), thon.json; trả về đường dẫn
/// của địa bàn và mã địa bàn (cho _tho.json).
async fn dung_dia_ban(kn: &mut PgConnection, goc: &Path, dia_ban_id: i64) -> Kq<(CuaDiaBan, String)> {
    let (ma, cau_hinh_text): (String, String) = sqlx::query_as("SELECT ma, cau_hinh::text FROM dia_ban WHERE id = $1")
        .bind(dia_ban_id)
        .fetch_one(&mut *kn)
        .await
        .map_err(|_| Loi::Nhuong("không có địa bàn này"))?;
    let dd = cua_dia_ban(goc, &ma).map_err(|_| Loi::Nhuong("mã địa bàn lạ"))?;
    let mut cau_hinh = match Jp::doc(&cau_hinh_text)? {
        Jp::Dict(ds) => ds.into_iter().filter(|(k, _)| k != "da_lam").collect::<Vec<_>>(),
        Jp::Trong => Vec::new(),
        _ => return Err(Loi::Nhuong("cau_hinh địa bàn không phải dict")),
    };
    if let Some((dl, ten, sheet)) = doc_da_lam(kn, dia_ban_id).await? {
        let duong = dd.input_excel.join(&ten);
        ghi_bieu_1(&duong, &dl, &sheet)?;
        cau_hinh.push((
            "da_lam".to_string(),
            Jp::Dict(vec![("file".to_string(), Jp::Chu(ten)), ("sheet".to_string(), Jp::Chu(sheet))]),
        ));
    }
    ghi_tam(&dd.dia_ban, dumps(&cau_hinh)?.as_bytes())?;
    let hang = sqlx::query("SELECT ten, to_ban_do::text, thon_cu::text FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    let mut ten_ds = Vec::new();
    let mut to_ban_do = Vec::new();
    let mut thon_cu = Vec::new();
    for r in hang {
        let t: String = r.try_get("ten")?;
        ten_ds.push(Jp::Chu(t.clone()));
        let to: Option<String> = r.try_get("to_ban_do")?;
        if let Some(to) = to
            && let Jp::Ds(ds) = Jp::doc(&to)?
            && !ds.is_empty()
        {
            to_ban_do.push((t.clone(), Jp::Ds(ds)));
        }
        let cu: Option<String> = r.try_get("thon_cu")?;
        if let Some(cu) = cu {
            let ds = thon_cu_dict(&cu)?;
            if !ds.is_empty() {
                thon_cu.push((t, Jp::Dict(ds)));
            }
        }
    }
    ghi_tam(
        &dd.thon,
        dumps(&[
            ("thon".to_string(), Jp::Ds(ten_ds)),
            ("to_ban_do".to_string(), Jp::Dict(to_ban_do)),
            ("thon_cu".to_string(), Jp::Dict(thon_cu)),
        ])?
        .as_bytes(),
    )?;
    Ok((dd, ma))
}

/// `SS.ghi_bieu_1` (bo_chay.py): Biểu 1 tối giản từ danh sách đã làm — tiêu đề ở dòng 1 (tên sheet là tên sheet của danh sách đã
/// làm), dữ liệu ở dòng gốc của chúng, chỉ ghi ô có chữ. `dong < 1` thì nhường (bản Python sẽ lỗi 500 trên openpyxl).
fn ghi_bieu_1(duong: &Path, dl: &[DongDaLam], sheet: &str) -> Kq<()> {
    let mut so = xlsx::So::moi(sheet).map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
    let (ws, k) = so.sua(0).map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
    for (_, cot, tieu_de) in COT_BIEU_1 {
        ws.dat(k, 1, cot, xlsx::GiaTri::Chu(tieu_de.to_string()))
            .map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
    }
    let mut theo_dong: Vec<(i64, &DongDaLam)> = dl.iter().map(|d| (i64::from(d.dong), d)).collect();
    theo_dong.sort_by_key(|(d, _)| *d);
    for (dong, d) in theo_dong {
        if dong < 1 {
            return Err(Loi::Nhuong("dòng Biểu 1 không hợp lệ"));
        }
        let to_thua = d.to_thua.as_deref().unwrap_or("");
        let (to, thua) = match to_thua.split_once('_') {
            Some((to, thua)) => (to, thua),
            None => (to_thua, ""),
        };
        let o = [
            ("ma", d.ma.as_str()),
            ("chu", d.chu.as_deref().unwrap_or("")),
            ("to", to),
            ("thua", thua),
            ("dia_chi", d.dia_chi.as_deref().unwrap_or("")),
        ];
        for (khoa, gia_tri) in o {
            if gia_tri.is_empty() {
                continue;
            }
            let cot = COT_BIEU_1
                .iter()
                .find(|(k, _, _)| *k == khoa)
                .map(|(_, c, _)| *c)
                .ok_or_else(|| Loi::Nhuong("cột Biểu 1"))?;
            ws.dat(k, dong as u32, cot, xlsx::GiaTri::Chu(gia_tri.to_string()))
                .map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
        }
    }
    so.tinh_lai_mac_dinh();
    let giay = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(0));
    so.dat_ngay_sua(giay).map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
    let du_lieu = so.xong().map_err(|_| Loi::Nhuong("không dựng được Biểu 1"))?;
    ghi_tam(duong, &du_lieu)
}

/// `_issues` của dòng (`rd::dong` để dạng chuỗi `'a | b'`) → danh sách, như `dung_chia.chuan_van_de` (chia_gop.rs).
fn chuan_van_de(d: &mut Tu) {
    let Some(i) = d.0.iter().position(|(k, _)| k.as_ref() == "_issues") else {
        return;
    };
    let V::Chu(s) = d.0[i].1.clone() else {
        return;
    };
    let ds: Vec<V> = s.split(" | ").filter(|x| !x.is_empty()).map(V::from).collect();
    d.0[i].1 = V::Ds(ds);
}

/// `bo_chay.ghi_bang` + `ghi_tep_bang`: viết một bảng rà soát ra xlsx — các dòng đủ cột theo thứ tự id (như bảng gốc), rồi áp
/// trạng thái / ghi chú kiểm vào. Đúng mẫu `dung_chia` của nhóm A (tao rồi sua, khóa dòng bằng `_id`).
async fn ghi_bang(duong: &Path, kn: &mut PgConnection, phien_id: i64, ten_bang: &str, may_doc: &HashMap<String, Tu>) -> Kq<()> {
    let mut hang = rd::doc_bang(kn, phien_id, ten_bang).await?;
    hang.sort_by_key(|b| b.id);
    let mut rows: Vec<Tu> = Vec::with_capacity(hang.len());
    for b in &hang {
        let mut d = rd::dong(b)?;
        for c in b.khong_cot()? {
            let v = may_doc
                .get(b.ma_dong.as_str())
                .and_then(|m| m.lay(c))
                .cloned()
                .unwrap_or_else(|| V::from(""));
            d.0.push((Cow::Owned(c.to_string()), v));
        }
        chuan_van_de(&mut d);
        rows.push(d);
    }
    if let Some(cha) = duong.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
    }
    so_sach::ra_soat::tao(duong, None, &rows, &[], &[]).map_err(|_| Loi::Nhuong("không dựng được bảng rà soát"))?;
    let doi: Vec<(String, Tu)> = rows
        .iter()
        .filter(|r| r.lay("_trang_thai").and_then(V::chu) != Some(rd::STATUS_CHUA) || r.lay("_ghi_chu_kiem").is_some_and(|v| !v.trong()))
        .map(|r| {
            let mut c = Tu::default();
            c.dat("_trang_thai", r.lay("_trang_thai").cloned().unwrap_or_else(|| V::from("")));
            c.dat("_ghi_chu", r.lay("_ghi_chu_kiem").cloned().unwrap_or_else(|| V::from("")));
            (r.lay("_id").and_then(V::chu).unwrap_or_default().to_string(), c)
        })
        .collect();
    if !doi.is_empty() {
        so_sach::ra_soat::sua(duong, None, &doi, &[], None).map_err(|_| Loi::Nhuong("không dựng được bảng rà soát"))?;
    }
    Ok(())
}

/// `bo_chay.ghi_ho_so_json`: JSON kết quả của từng hồ sơ — ghi nguyên ket_qua (D/J đã nằm trong đó), không qua chuyển đổi.
async fn ghi_ho_so_json(kn: &mut PgConnection, dot: &Path, phien_id: i64, chi_ma: Option<&[String]>) -> Kq<()> {
    let hang = if let Some(ma) = chi_ma {
        sqlx::query("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1 AND ma = ANY($2::text[])")
            .bind(phien_id)
            .bind(ma)
            .fetch_all(&mut *kn)
            .await?
    } else {
        sqlx::query("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1")
            .bind(phien_id)
            .fetch_all(&mut *kn)
            .await?
    };
    for r in hang {
        let ma: String = r.try_get("ma")?;
        let ket_qua: Option<String> = r.try_get("ket_qua")?;
        let Some(text) = ket_qua else {
            continue;
        };
        let chuoi = Jp::doc(&text)?;
        let Jp::Dict(kq_ds) = chuoi else {
            return Err(Loi::Nhuong("ket_qua hồ sơ không phải dict"));
        };
        let duong = dot
            .join("ho_so")
            .join(ten_thu_muc_ho_so(&ma))
            .join(format!("{}.json", safe_stem(&ma)));
        ghi_tam(&duong, Jp::Dict(kq_ds).dumps()?.as_bytes())?;
    }
    Ok(())
}

/// `bo_chay._gom_may_doc`: dữ liệu máy của một phiên — {_id dòng máy đọc: dòng}, khóa là `_id` của dòng, không có thì
/// `ma_ho_so#n` (ma_ho_so ở mức hồ sơ, không phải mức dòng — như bản Python; `may_doc_cua_bang` của chia_gop dùng mã hồ sơ trực
/// tiếp nên không dùng chung được); D/J dạng ngày 'yyyy-mm-dd' thành ngày JSON, còn lại giữ nguyên, ngày không hợp lệ giữ chuỗi.
async fn gom_may_doc(kn: &mut PgConnection, phien_id: i64, chi_ma: Option<&[String]>) -> Kq<HashMap<String, Tu>> {
    let hang = if let Some(ma) = chi_ma {
        sqlx::query("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1 AND ma = ANY($2::text[])")
            .bind(phien_id)
            .bind(ma)
            .fetch_all(&mut *kn)
            .await?
    } else {
        sqlx::query("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1")
            .bind(phien_id)
            .fetch_all(&mut *kn)
            .await?
    };
    let mut may_doc = HashMap::new();
    for r in hang {
        let ma: String = r.try_get("ma")?;
        let ket_qua: Option<String> = r.try_get("ket_qua")?;
        let Some(text) = ket_qua else {
            continue;
        };
        let j = rd::doc_json(&text)?;
        let ma_ho_so = j.lay("ma_ho_so").and_then(|x| x.chu()).unwrap_or(ma.as_str()).to_string();
        let ma_ho_so = if ma_ho_so.is_empty() { ma } else { ma_ho_so };
        let Some(rows_j) = j.lay("rows") else {
            continue;
        };
        let rows_v = rows_j.v();
        let ds_rows = rows_v.ds()?;
        for (n, r) in ds_rows.iter().enumerate() {
            let V::Tu(t) = r else {
                continue;
            };
            let id = t
                .lay("_id")
                .and_then(V::chu)
                .map(str::to_string)
                .unwrap_or_else(|| format!("{ma_ho_so}#{}", n + 1));
            let mut d = Tu::default();
            for (k, v) in &t.0 {
                let v = match (k.as_ref(), v) {
                    ("D" | "J", V::Chu(s)) if s.len() == 10 && s.as_bytes().get(4) == Some(&b'-') => match loi::ngay::ngay(s) {
                        Some(ng) => V::Ngay(ng),
                        None => v.clone(),
                    },
                    _ => v.clone(),
                };
                d.0.push((k.clone(), v));
            }
            may_doc.insert(id, d);
        }
    }
    Ok(may_doc)
}

/// `may_tho.ke_hoach`: kế hoạch chạy trên máy thợ — script, đối số, danh sách tệp cần kéo, thư mục cần xem, mẫu bỏ qua.
/// doc_ban_do lấy tệp .dgn (và .json bản đồ khi không ghi đè); buoc_1 phan_loai lấy các tệp phân loại / đã xử lý, tách_thon_*
/// lấy thêm lịch quy chuẩn bản đồ.
async fn ke_hoach(
    kn: &mut PgConnection,
    dia_ban_id: i64,
    loai: &str,
    ts: &[(String, Jp)],
) -> Kq<(String, Vec<String>, Vec<String>, Vec<String>, Vec<String>)> {
    // loại việc lấy từ cột viec.loai như bản Python (may_tho.ke_hoach dùng v.loai) — tham_so của buoc_1 / doc_ban_do
    // không có khóa 'loai' (tham_so_buoc_1 / xep_doc_ban_do), đọc trong tham_so thì mọi việc đều rơi vào nhánh 422
    if loai == "doc_ban_do" {
        let bo = match lay(ts, "bo") {
            Jp::Chu(s) => s.clone(),
            _ => return Err(Loi::Nhuong("tham_so việc thiếu bo")),
        };
        let ghi_de = truthy(lay(ts, "ghi_de"));
        let mut dgn: Vec<String> = match lay(ts, "dgn") {
            Jp::Ds(ds) => {
                let mut ra = Vec::new();
                for x in ds {
                    match x {
                        Jp::Chu(s) => ra.push(s.clone()),
                        _ => return Err(Loi::Nhuong("dgn trong tham_so không phải chữ")),
                    }
                }
                ra
            }
            _ => Vec::new(),
        };
        if dgn.is_empty() {
            dgn = doc_tep_dia_ban(kn, dia_ban_id, &format!("dau_vao/ban_do/{bo}/"))
                .await?
                .into_iter()
                .filter(|d| d.to_lowercase().ends_with(".dgn"))
                .collect();
        }
        let mut keo = dgn.clone();
        if !ghi_de {
            keo.extend(
                doc_tep_dia_ban(kn, dia_ban_id, &format!("ban_do/{bo}/"))
                    .await?
                    .into_iter()
                    .filter(|d| d.ends_with(".json") && !d.contains("/raw/")),
            );
        }
        let mut doi_so = vec!["--bo".to_string(), bo.clone(), "--dgn".to_string()];
        doi_so.extend(dgn.iter().map(|d| format!("{DAT}/{d}")));
        if ghi_de {
            doi_so.push("--ghi-de".to_string());
        }
        if truthy(lay(ts, "so_to")) {
            let so_to = match lay(ts, "so_to") {
                Jp::Chu(s) => s.clone(),
                Jp::So(s) => s.clone(),
                _ => return Err(Loi::Nhuong("so_to trong tham_so dạng lạ")),
            };
            doi_so.push("--to".to_string());
            doi_so.push(so_to);
        }
        Ok((
            "xuat_ban_do.py".to_string(),
            doi_so,
            keo,
            vec![format!("ban_do/{bo}/")],
            vec!["*/raw/*".to_string(), "*.pid".to_string()],
        ))
    } else if loai == "buoc_1" {
        let dot = match lay(ts, "dot") {
            Jp::Chu(s) => s.clone(),
            _ => return Err(Loi::Nhuong("tham_so việc thiếu dot")),
        };
        let kieu = match lay(ts, "kieu") {
            Jp::Chu(s) => s.clone(),
            _ => return Err(Loi::Nhuong("tham_so việc thiếu kieu")),
        };
        let phan_loai = format!("dot/{dot}/phan_loai/");
        let mut keo = doc_tep_dia_ban(kn, dia_ban_id, &phan_loai).await?;
        let mut doi_so = vec!["--dot".to_string(), dot.clone()];
        if kieu == "phan_loai" {
            for (ten, co) in [("moi", "--moi"), ("cu", "--cu"), ("da_xu_ly", "--da-xu-ly")] {
                if let Jp::Chu(duong) = lay(ts, ten)
                    && !duong.is_empty()
                {
                    keo.push(duong.clone());
                    doi_so.push(co.to_string());
                    doi_so.push(format!("{DAT}/{duong}"));
                }
            }
            if truthy(lay(ts, "da_xu_ly_sheet")) && truthy(lay(ts, "da_xu_ly")) {
                let sheet = match lay(ts, "da_xu_ly_sheet") {
                    Jp::Chu(s) => s.clone(),
                    _ => String::new(),
                };
                doi_so.push("--da-xu-ly-sheet".to_string());
                doi_so.push(sheet);
            }
            if truthy(lay(ts, "da_lam_dia_ban")) {
                let dl = doc_da_lam(kn, dia_ban_id).await?;
                if let Some((_, ten, sheet)) = dl {
                    doi_so.push("--da-xu-ly".to_string());
                    doi_so.push(format!("{DAT}/dau_vao/excel/{ten}"));
                    doi_so.push("--da-xu-ly-sheet".to_string());
                    doi_so.push(sheet);
                }
            }
            if let Jp::Chu(tdp) = lay(ts, "tdp")
                && !tdp.is_empty()
            {
                doi_so.push("--tdp".to_string());
                doi_so.push(tdp.clone());
            }
            keo.extend(doc_tep_dia_ban(kn, dia_ban_id, "ban_do/nhat_ky_quy_chu.xlsx").await?);
        } else {
            doi_so.push(if kieu == "tach_thon_cu" {
                "--tach-theo-thon-cu".to_string()
            } else {
                "--tach-theo-thon".to_string()
            });
            let loc_chu = match lay(ts, "loc_chu") {
                Jp::Chu(s) => s.clone(),
                _ => "tat_ca".to_string(),
            };
            if loc_chu != "tat_ca" {
                doi_so.push("--loc-chu".to_string());
                doi_so.push(loc_chu);
            }
        }
        let keo = keo.into_iter().fold(Vec::new(), |mut acc: Vec<String>, x| {
            if !acc.contains(&x) {
                acc.push(x);
            }
            acc
        });
        Ok(("1_process_land_data.py".to_string(), doi_so, keo, vec![phan_loai], vec![]))
    } else {
        Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Việc này không chạy trên cây tệp.",
            None,
        ))
    }
}

/// `TDB.doc` (tep_dia_ban.py): các tệp của địa bàn dưới một tiền tố — chỉ tệp có hàng tep (JOIN trong, không có hàng thì loại).
async fn doc_tep_dia_ban(kn: &mut PgConnection, dia_ban_id: i64, tien_to: &str) -> Kq<Vec<String>> {
    let hang = sqlx::query(
        "SELECT d.duong FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND left(d.duong, char_length($2)) = $2 ORDER BY d.duong",
    )
    .bind(dia_ban_id)
    .bind(tien_to)
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::new();
    for r in hang {
        ds.push(r.try_get::<String, _>("duong")?);
    }
    Ok(ds)
}

/// `TDB.mot` (tep_dia_ban.py): một tệp của địa bàn — None nếu không có (bản Python bỏ qua).
async fn mot_tep_dia_ban(kn: &mut PgConnection, dia_ban_id: i64, duong: &str) -> Kq<Option<(String, i64)>> {
    let r = sqlx::query("SELECT t.sha256, t.co FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
        .bind(dia_ban_id)
        .bind(duong)
        .fetch_optional(&mut *kn)
        .await?;
    match r {
        Some(r) => Ok(Some((r.try_get("sha256")?, r.try_get("co")?))),
        None => Ok(None),
    }
}

/// `HQ.doc` (ho_so_quet.py): nguồn hồ sơ quét của đơn vị — {đường dẫn: (sha256, số byte)}, xếp theo đường dẫn.
async fn doc_ho_so_quet(kn: &mut PgConnection, dia_ban_id: i64, loai: &str, don_vi: &str) -> Kq<Vec<(String, String, i64)>> {
    let hang = sqlx::query(
        "SELECT h.duong, t.sha256, t.co FROM ho_so_quet h JOIN tep t ON t.id = h.tep_id WHERE h.dia_ban_id = $1 AND h.loai = $2 AND h.don_vi = $3 ORDER BY h.duong",
    )
    .bind(dia_ban_id)
    .bind(loai)
    .bind(don_vi)
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::new();
    for r in hang {
        ds.push((
            r.try_get::<String, _>("duong")?,
            r.try_get::<String, _>("sha256")?,
            r.try_get::<i64, _>("co")?,
        ));
    }
    Ok(ds)
}

/// `MT.dung_goi_ocr`: vùng tạm của việc OCR — cây địa bàn, JSON hồ sơ + bảng rà soát của phiên, tệp nguồn chỉ ghi tên vào
/// danh sách (máy thợ kéo sau qua /tho/tep/{sha256}), rồi _tho.json.
async fn dung_goi_ocr(kn: &mut PgConnection, v: &Viec, goc: &Path) -> Kq<Tho> {
    let ts = tham_so(v)?;
    let loai = match lay(&ts, "loai") {
        Jp::Chu(s) if !s.is_empty() => s.clone(),
        _ => "gcn".to_string(),
    };
    let don_vi = match lay(&ts, "don_vi") {
        Jp::Chu(s) => s.clone(),
        _ => return Err(Loi::Nhuong("tham_so việc thiếu don_vi")),
    };
    let ma_phien = match lay(&ts, "ma_phien") {
        Jp::Chu(s) => s.clone(),
        _ => return Err(Loi::Nhuong("tham_so việc thiếu ma_phien")),
    };
    let (dd, ma_dia_ban) = dung_dia_ban(kn, goc, v.dia_ban_id).await?;
    let mut nguon = if truthy(lay(&ts, "chi_tao_ra_soat")) {
        Vec::new()
    } else {
        doc_ho_so_quet(kn, v.dia_ban_id, &loai, &don_vi).await?
    };
    let nhom = matches!(lay(&ts, "nhom"), Jp::Ds(_));
    if nhom {
        let nhom_set: HashSet<String> = match lay(&ts, "nhom") {
            Jp::Ds(ds) => ds
                .iter()
                .filter_map(|x| match x {
                    Jp::Chu(s) => Some(s.clone()),
                    _ => None,
                })
                .collect(),
            _ => HashSet::new(),
        };
        nguon.retain(|(d, _, _)| nhom_set.contains(&khoa_nhom(d)));
    }
    let thu_muc_nguon = if loai == "ddk" {
        dd.input_bieu_mau_da_ky.join(&don_vi)
    } else {
        dd.input_ho_so.join(&don_vi)
    };
    std::fs::create_dir_all(&thu_muc_nguon).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
    let mut tep: Vec<(String, String, i64)> = Vec::new();
    for (d, s, c) in &nguon {
        let duong = tuong_doi(goc, &thu_muc_nguon.join(d))?;
        tep.push((duong, s.clone(), *c));
    }
    let khoa_nguon: HashSet<String> = if nguon.is_empty() {
        HashSet::new()
    } else {
        nguon.iter().flat_map(|(d, _, _)| ma_ung_vien(d)).collect()
    };
    let mut cac_bang: Vec<String> = Vec::new();
    let cac_phien = sqlx::query("SELECT id, ma, manifest::text, tong_ket::text FROM phien_ocr WHERE dia_ban_id = $1")
        .bind(v.dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    for po in cac_phien {
        let po_id: i64 = po.try_get("id")?;
        let po_ma: String = po.try_get("ma")?;
        let manifest: Option<String> = po.try_get("manifest")?;
        let tong_ket: Option<String> = po.try_get("tong_ket")?;
        let td = thu_muc_dot(&po_ma, &dd.dot).map_err(|_| Loi::Nhuong("mã phiên lạ"))?;
        let hs = sqlx::query("SELECT id, ma FROM ho_so WHERE phien_ocr_id = $1")
            .bind(po_id)
            .fetch_all(&mut *kn)
            .await?;
        let mut can_pdf: Vec<(i64, String)> = Vec::new();
        for h in hs {
            let ma: String = h.try_get("ma")?;
            if khoa_nguon.contains(&khoa_ma_ho_so(&ma)) {
                can_pdf.push((h.try_get("id")?, ma));
            }
        }
        if po_ma == ma_phien {
            if let Some(m) = manifest.filter(|m| m != "null") {
                ghi_tam(&td.manifest, Jp::doc(&m)?.dumps()?.as_bytes())?;
            }
            if let Some(t) = tong_ket.filter(|t| t != "null") {
                ghi_tam(&td.tong_ket, Jp::doc(&t)?.dumps()?.as_bytes())?;
            }
            let may_doc = gom_may_doc(kn, po_id, None).await?;
            ghi_ho_so_json(kn, &td.dot, po_id, None).await?;
            for ten_bang in rd::cac_bang(kn, po_id).await? {
                ghi_bang(&td.dot.join(&ten_bang), kn, po_id, &ten_bang, &may_doc).await?;
                cac_bang.push(ten_bang);
            }
        } else if !can_pdf.is_empty() {
            let chi_ma: Vec<String> = can_pdf.iter().map(|(_, ma)| ma.clone()).collect();
            ghi_ho_so_json(kn, &td.dot, po_id, Some(&chi_ma)).await?;
        }
        if !can_pdf.is_empty() {
            let ids: Vec<i64> = can_pdf.iter().map(|(id, _)| *id).collect();
            let hang = sqlx::query(
                "SELECT h.ma, ht.ten, t.sha256, t.co FROM ho_so h JOIN ho_so_tep ht ON ht.ho_so_id = h.id JOIN tep t ON t.id = ht.tep_id WHERE h.id = ANY($1)",
            )
            .bind(&ids)
            .fetch_all(&mut *kn)
            .await?;
            for r in hang {
                let ma: String = r.try_get("ma")?;
                let ten: String = r.try_get("ten")?;
                let sha256: String = r.try_get("sha256")?;
                let co: i64 = r.try_get("co")?;
                let duong = td.dot.join("ho_so").join(ten_thu_muc_ho_so(&ma)).join(&ten);
                let duong = tuong_doi(goc, &duong)?;
                tep.push((duong, sha256, co));
            }
        }
    }
    let mut tho_ds: Vec<(String, Jp)> = vec![
        ("viec_id".to_string(), Jp::So(v.id.to_string())),
        ("tham_so".to_string(), Jp::Dict(ts)),
        ("ma_dia_ban".to_string(), Jp::Chu(ma_dia_ban)),
        ("dia_ban_id".to_string(), Jp::So(v.dia_ban_id.to_string())),
        ("ma_phien".to_string(), Jp::Chu(ma_phien)),
        ("don_vi".to_string(), Jp::Chu(don_vi)),
        ("loai".to_string(), Jp::Chu(loai)),
    ];
    tho_ds.push(("thu_muc_nguon".to_string(), Jp::Chu(tuong_doi(goc, &thu_muc_nguon)?)));
    let nguon_ds: Vec<(String, Jp)> = nguon.iter().map(|(d, s, _)| (d.clone(), Jp::Chu(s.clone()))).collect();
    tho_ds.push(("nguon".to_string(), Jp::Dict(nguon_ds)));
    let tep_ds: Vec<Jp> = tep
        .iter()
        .map(|(d, s, c)| {
            Jp::Dict(vec![
                ("duong".to_string(), Jp::Chu(d.clone())),
                ("sha256".to_string(), Jp::Chu(s.clone())),
                ("co".to_string(), Jp::So(c.to_string())),
            ])
        })
        .collect();
    tho_ds.push(("tep".to_string(), Jp::Ds(tep_ds)));
    tho_ds.push(("bang".to_string(), Jp::Ds(cac_bang.into_iter().map(Jp::Chu).collect())));
    ghi_tam(&goc.join(FILE_THO), dumps(&tho_ds)?.as_bytes())?;
    Ok(Tho {
        tep: tep.into_iter().map(|(_, s, _)| s).collect(),
        nhom,
    })
}

/// Kế hoạch vùng tạm của việc chạy script (= dict `MT.dung_goi_buoc` trả): thân việc nền `buoc_1` bản Rust
/// (viec_nen/buoc_1.rs) dùng cùng gói này thay vì dựng lại kế hoạch.
pub(crate) struct GoiBuoc {
    pub ma_dia_ban: String,
    pub script: String,
    pub doi_so: Vec<String>,
    pub day: Vec<String>,
    pub bo_qua: Vec<String>,
    /// Thư mục địa bàn tương đối `goc` (posix), như `thu_muc_dia_ban` trong _tho.json.
    pub thu_muc_dia_ban: String,
    /// (đường tương đối goc, sha256, số byte) các tệp của kế hoạch có trong cây tệp.
    pub tep: Vec<(String, String, i64)>,
    /// {đường dẫn trong địa bàn: sha256 lúc kéo}.
    pub truoc: Vec<(String, String)>,
}

/// `MT.dung_goi_buoc` cho thân việc nền: việc đã nhận (id / địa bàn / tham_so dạng chữ JSONB) → gói vùng tạm.
pub(crate) async fn dung_goi_buoc_viec(kn: &mut PgConnection, id: i64, dia_ban_id: i64, tham_so_text: &str, goc: &Path) -> Kq<GoiBuoc> {
    let v = Viec {
        id,
        dia_ban_id,
        phien_ocr_id: None,
        loai: "buoc_1".into(),
        khoa_trung: None,
        tham_so: serde_json::value::RawValue::from_string(tham_so_text.to_string()).ok(),
        trang_thai: "dang_lam".into(),
        tien_do: 0,
        thong_bao: String::new(),
        ket_qua: None,
        loi: None,
        nguoi_tao_id: None,
        thiet_bi_nhan_id: None,
        lan_nhan: 0,
        han_thue: None,
        khong_truoc: None,
        qua_han: false,
        tao_luc: String::new(),
        bat_dau_luc: None,
        xong_luc: None,
    };
    dung_goi_buoc_trong(kn, &v, goc).await
}

async fn dung_goi_buoc(kn: &mut PgConnection, v: &Viec, goc: &Path) -> Kq<Tho> {
    let goi = dung_goi_buoc_trong(kn, v, goc).await?;
    Ok(Tho {
        tep: goi.tep.into_iter().map(|(_, s, _)| s).collect(),
        nhom: false,
    })
}

/// `MT.dung_goi_buoc`: vùng tạm của việc chạy script — cây địa bàn + _tho.json {tham_so, script, doi_so, day, bo_qua,
/// thu_muc_dia_ban, tep, truoc}.
async fn dung_goi_buoc_trong(kn: &mut PgConnection, v: &Viec, goc: &Path) -> Kq<GoiBuoc> {
    let ts = tham_so(v)?;
    let (dd, ma_dia_ban) = dung_dia_ban(kn, goc, v.dia_ban_id).await?;
    let thu_muc = dd.dir.clone();
    let (script, doi_so, keo, day, bo_qua) = ke_hoach(kn, v.dia_ban_id, &v.loai, &ts).await?;
    let mut tep: Vec<(String, String, i64)> = Vec::new();
    let mut truoc: Vec<(String, String)> = Vec::new();
    for duong in &keo {
        let Some((sha256, co)) = mot_tep_dia_ban(kn, v.dia_ban_id, duong).await? else {
            continue;
        };
        let duong_tuong_doi = tuong_doi(goc, &thu_muc.join(duong))?;
        tep.push((duong_tuong_doi, sha256.clone(), co));
        truoc.push((duong.clone(), sha256));
    }
    let thu_muc_dia_ban = tuong_doi(goc, &thu_muc)?;
    let mut tho_ds: Vec<(String, Jp)> = vec![
        ("viec_id".to_string(), Jp::So(v.id.to_string())),
        ("tham_so".to_string(), Jp::Dict(ts)),
        ("ma_dia_ban".to_string(), Jp::Chu(ma_dia_ban.clone())),
        ("dia_ban_id".to_string(), Jp::So(v.dia_ban_id.to_string())),
        ("script".to_string(), Jp::Chu(script.clone())),
        ("doi_so".to_string(), Jp::Ds(doi_so.iter().cloned().map(Jp::Chu).collect())),
        ("day".to_string(), Jp::Ds(day.iter().cloned().map(Jp::Chu).collect())),
        ("bo_qua".to_string(), Jp::Ds(bo_qua.iter().cloned().map(Jp::Chu).collect())),
    ];
    tho_ds.push(("thu_muc_dia_ban".to_string(), Jp::Chu(thu_muc_dia_ban.clone())));
    let tep_ds: Vec<Jp> = tep
        .iter()
        .map(|(d, s, c)| {
            Jp::Dict(vec![
                ("duong".to_string(), Jp::Chu(d.clone())),
                ("sha256".to_string(), Jp::Chu(s.clone())),
                ("co".to_string(), Jp::So(c.to_string())),
            ])
        })
        .collect();
    tho_ds.push(("tep".to_string(), Jp::Ds(tep_ds)));
    tho_ds.push((
        "truoc".to_string(),
        Jp::Dict(truoc.iter().map(|(d, s)| (d.clone(), Jp::Chu(s.clone()))).collect()),
    ));
    ghi_tam(&goc.join(FILE_THO), dumps(&tho_ds)?.as_bytes())?;
    Ok(GoiBuoc {
        ma_dia_ban,
        script,
        doi_so,
        day,
        bo_qua,
        thu_muc_dia_ban,
        tep,
        truoc,
    })
}

/// `MT.ghi_goc_lo`: cất manifest / tong_ket của phiên ở thời điểm dựng vào kho tệp, ghi sha256 vào tham_so.goc_lo (theo lần nhận).
/// _tho.json giữ tham_so cũ (ghi_goc_lo chạy sau dung_goi_ocr, chỉ CSDL đổi) — như bản Python.
async fn ghi_goc_lo(kn: &mut PgConnection, kho: &Path, v: &Viec) -> Kq<()> {
    let (manifest, tong_ket) = match v.phien_ocr_id {
        Some(po_id) => {
            let r = sqlx::query("SELECT manifest::text, tong_ket::text FROM phien_ocr WHERE id = $1")
                .bind(po_id)
                .fetch_optional(&mut *kn)
                .await?;
            match r {
                Some(r) => (
                    r.try_get::<Option<String>, _>("manifest")?,
                    r.try_get::<Option<String>, _>("tong_ket")?,
                ),
                None => (None, None),
            }
        }
        None => (None, None),
    };
    let gia_tri = |t: Option<String>| match t {
        Some(t) if t != "null" => Jp::doc(&t),
        _ => Ok(Jp::Trong),
    };
    let than = Jp::Dict(vec![
        ("manifest".to_string(), gia_tri(manifest)?),
        ("tong_ket".to_string(), gia_tri(tong_ket)?),
    ])
    .dumps()?;
    let sha = hex(&Sha256::digest(than.as_bytes()));
    kho_nhan(kho, &sha, Bytes::from(than.into_bytes())).await?;
    let mut ts = tham_so(v)?;
    dat(
        &mut ts,
        "goc_lo",
        Jp::Dict(vec![
            ("lan_nhan".to_string(), Jp::So(i64::from(v.lan_nhan).to_string())),
            ("sha256".to_string(), Jp::Chu(sha)),
        ]),
    );
    let ts_moi = dumps(&ts)?;
    sqlx::query("UPDATE viec SET tham_so = $1::jsonb WHERE id = $2")
        .bind(&ts_moi)
        .bind(v.id)
        .execute(&mut *kn)
        .await?;
    Ok(())
}

/// `MT.ghi_tep_goi`: thay danh sách tệp của việc (bảng viec_tep), dọn luôn danh sách của các việc đã thôi `dang_lam`.
async fn ghi_tep_goi(kn: &mut PgConnection, id: i64, cac_sha: &[String]) -> Kq<()> {
    sqlx::query(DON_TEP_GOI).bind(id).execute(&mut *kn).await?;
    if !cac_sha.is_empty() {
        let mut ds = cac_sha.to_vec();
        ds.sort_unstable();
        ds.dedup();
        sqlx::query(THEM_TEP_GOI).bind(id).bind(&ds).execute(&mut *kn).await?;
    }
    Ok(())
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}
