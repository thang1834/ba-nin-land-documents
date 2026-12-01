//! routers/tho.py — xếp việc cho máy thợ không cần quy tắc Bước 4 / Bước 1 (may_tho.py): đẩy dữ liệu từ máy quản trị
//! (`POST /dia-ban/{id}/day-len`), Chỉ tạo lại bảng rà soát (`POST /dia-ban/{id}/ocr/tao-lai`), đọc bản đồ DGN (`POST
//! /dia-ban/{id}/ban-do/doc`), đọc mã / đổi tên theo mã GCN (`POST /dia-ban/{id}/doi-ten/doc`, `…/doi`). Cùng thứ tự kiểm, cùng câu lỗi,
//! cùng tham số việc và khóa trùng như bản Python; thêm việc bằng `viec::them` (= viec.tao), nhật ký `them` của tuyến, trả lời 201 qua
//! Idempotency-Key.
//!
//! Nhường Python: `thiet_bi.thong_tin` / `phien_ocr.manifest` dạng làm bản Python lỗi hay đổi kiểu (str(số), `in` của chuỗi), đường dẫn
//! máy trong mạng (`\\máy\…` — PureWindowsPath), số thực / chữ có NUL trong `sua`, lỗi lồng trong `sua`.

use std::collections::BTreeMap;

use hyper::StatusCode;
use serde::Serialize;
use serde_json::value::RawValue;
use serde_json::{Map, Value, json};
use sqlx::Row;

use super::nhap::{chu, dia_ban, sai};
use super::than::Than;
use super::viec::{chuan, so_khoang, them};
use super::{Ghi, NhatKy, TraLoi, xung_dot};
use crate::ban_web::bam_hex;
use crate::bang_py::CAU_BAT_MAY_THO;
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api};
use crate::sql_gio;
use crate::tuyen::tho::{MayTho, PHUT_HOAT_DONG, chon as chon_may, chon_may_tho, ra_may};
use crate::tuyen::viec::{Viec, chon, ra_viec};

const LO: (i64, i64) = (i64::MIN, i64::MAX);
pub(super) const CHUA_CO_MAY_THO: &str = "chua_co_may_tho";

pub(super) fn loi(status: StatusCode, ma: &str, cau: &str, truong: Option<&str>) -> Loi {
    api(status, ma, cau, truong.map(|t| ("truong", t.into())))
}

/// may_tho.kiem_quyen_llm → 403 chi_quan_tri_llm.
pub(super) fn chi_quan_tri(g: &Ghi<'_>, cau: &str) -> Kq<()> {
    if g.ai.la_admin() {
        Ok(())
    } else {
        Err(loi(StatusCode::FORBIDDEN, "chi_quan_tri_llm", cau, None))
    }
}

fn viet<T: Serialize>(v: &T) -> Kq<String> {
    serde_json::to_string(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'tham_so': …}, dia_ban_id=…) của tuyến xếp việc; `bo` là khóa bỏ khỏi
/// tham_so (đổi tên: `sua`).
pub(super) async fn ghi_them(g: &mut Ghi<'_>, v: &Viec, bo: Option<&str>) -> Kq<()> {
    #[derive(Serialize)]
    struct Sau<'a> {
        loai: &'a str,
        tham_so: BTreeMap<String, Box<RawValue>>,
    }
    let mut tham_so: BTreeMap<String, Box<RawValue>> = match v.tham_so.as_deref() {
        Some(r) => serde_json::from_str(r.get()).map_err(|_| Loi::Nhuong("tham_so của việc không phải dict"))?,
        None => return Err(Loi::Nhuong("việc không có tham_so")),
    };
    if let Some(k) = bo {
        tham_so.remove(k);
    }
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "viec",
        doi_tuong_id: Some(v.id.to_string()),
        truoc: None::<super::Rong>,
        sau: Some(Sau { loai: &v.loai, tham_so }),
        dia_ban_id: Some(v.dia_ban_id),
    })
    .await
}

/// Thêm việc, ghi nhật ký của tuyến, trả 201 (lưu phản hồi cho Idempotency-Key).
pub(super) async fn xep(
    g: &mut Ghi<'_>,
    lap: &super::Lap,
    db: i64,
    loai: &str,
    tham_so: &Value,
    phien_ocr_id: Option<i64>,
    khoa: &str,
) -> Kq<TraLoi> {
    // nhật ký của tuyến đổi tên bỏ `sua` khỏi tham_so (bảng sửa có thể rất dài)
    let bo = loai.starts_with("doi_ten_").then_some("sua");
    let v = match them(g, db, loai, &viet(tham_so)?, phien_ocr_id, Some(khoa)).await? {
        Ok(v) => v,
        Err(tl) => return Ok(tl),
    };
    ghi_them(g, &v, bo).await?;
    g.tra_lap(lap, StatusCode::CREATED, &v).await
}

/// Mọi máy thợ còn hiệu lực, dùng gần nhất trước (thứ tự của may_tho_cua / may_tho_cung_may / may_tho_day_len).
pub(super) async fn cac_may_tho(g: &mut Ghi<'_>) -> Kq<Vec<MayTho>> {
    sqlx::query(chon_may!(" ORDER BY thiet_bi.dung_cuoi_luc DESC, id DESC"))
        .bind(PHUT_HOAT_DONG)
        .fetch_all(&mut *g.kn)
        .await?
        .iter()
        .map(ra_may)
        .collect()
}

// ------------------------------------------------------------------------------------------------------------ đẩy dữ liệu
/// `x in (tt.get(khoa) or [])`: danh sách → có phần tử bằng `x`; chuỗi → chuỗi con; dict → khóa; số / True (TypeError) → nhường.
fn co_trong(tt: &J, khoa: &str, x: &str) -> Kq<bool> {
    match tt.lay(khoa) {
        v if !v.dung() => Ok(false),
        J::Ds(ds) => Ok(ds.iter().any(|d| d.chu() == Some(x))),
        J::Chu(s) => Ok(s.contains(x)),
        J::Dict(d) => Ok(d.iter().any(|(k, _)| k == x)),
        _ => Err(Loi::Nhuong("thong_tin của máy thợ dạng lạ")),
    }
}

/// POST /api/v1/dia-ban/{id}/day-len {ten_may?} — tho.xep_day_len (quản trị viên): việc `day_len` cho máy thợ nhận loại này có dữ liệu
/// của địa bàn (may_tho.may_tho_day_len).
pub async fn day_len(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ten_may = t.chu("ten_may", &chu(0, 100));
    let ten_may = t.mac_dinh("ten_may", ten_may, String::new());
    t.xong()?;
    dia_ban(g, id).await?;
    let ma: String = sqlx::query_scalar("SELECT ma FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let mut chon_duoc = Vec::new();
    // may_tho_day_len: máy có thong_tin không phải dict thì bỏ qua (isinstance), không nhường
    let cac = sqlx::query(chon_may!(" ORDER BY thiet_bi.dung_cuoi_luc DESC, id DESC"))
        .bind(PHUT_HOAT_DONG)
        .fetch_all(&mut *g.kn)
        .await?;
    for r in &cac {
        if !J::cot(json(r, "thong_tin")?)?.la_dict() {
            continue;
        }
        let m = ra_may(r)?;
        if co_trong(&m.thong_tin, "loai", "day_len")? && co_trong(&m.thong_tin, "dia_ban", &ma)? && m.hoat_dong {
            chon_duoc.push(m);
        }
    }
    // sort ổn định theo (không cùng tên máy, máy của người khác)
    let mut khoa = Vec::with_capacity(chon_duoc.len());
    for m in &chon_duoc {
        khoa.push((!m.mang_ten(&ten_may)?, m.nguoi_dung_id != g.ai.nguoi_id));
    }
    let Some(i) = (0..chon_duoc.len()).min_by_key(|&i| (khoa[i], i)) else {
        let cau = format!(
            "Chưa có máy thợ nào nhận việc đẩy dữ liệu đang chạy — máy thợ trên máy quản trị (máy có thư mục data/{ma}/) tự nhận khi chạy \
             bản mới; bật: {CAU_BAT_MAY_THO}."
        );
        return Err(loi(StatusCode::CONFLICT, CHUA_CO_MAY_THO, &cau, None));
    };
    let ts = json!({"ma": ma, "may_tho": chon_duoc[i].id});
    xep(g, &lap, id, "day_len", &ts, None, "day_len").await
}

// ------------------------------------------------------------------------------------------------------------ Chỉ tạo lại bảng rà soát
/// POST /api/v1/dia-ban/{id}/ocr/tao-lai {phien} — tho.xep_tao_lai (quyền sửa): việc `ocr` --chi-tao-ra-soat của một phiên đã có hồ sơ.
pub async fn tao_lai(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien = t.chu("phien", &chu(1, 120));
    let phien = t.bat_buoc("phien", phien);
    t.xong()?;
    dia_ban(g, id).await?;
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let ma_phien = loi::chu::nfc(&phien);
    let po = sqlx::query(
        "SELECT p.id, p.manifest::text AS manifest, EXISTS (SELECT 1 FROM ho_so h WHERE h.phien_ocr_id = p.id) AS co
           FROM phien_ocr p WHERE p.dia_ban_id = $1 AND p.ma = $2 ORDER BY p.id LIMIT 1",
    )
    .bind(id)
    .bind(&ma_phien)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(po) = po.filter(|r| r.try_get::<bool, _>("co").unwrap_or(false)) else {
        return Err(sai(
            &format!("Phiên \"{ma_phien}\" chưa có hồ sơ đã OCR trên máy chủ — không có gì để dựng lại bảng."),
            "phien",
        ));
    };
    let manifest = match po.try_get::<Option<String>, _>("manifest")? {
        Some(s) => J::doc(&s)?,
        None => J::Trong,
    };
    if manifest == J::Trong {
        return Err(sai(
            &format!("Phiên \"{ma_phien}\" thiếu manifest trên máy chủ — không dựng lại bảng được."),
            "phien",
        ));
    }
    let khoa = format!("ocr:{ma_phien}");
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("ocr:{id}:{ma_phien}"))
        .execute(&mut *g.kn)
        .await?;
    // may_tho.viec_ocr_mo: việc cả phiên và các lô, cũ trước
    let mo = sqlx::query(chon!(
        "ket_qua",
        "dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam') AND (khoa_trung = $2 OR starts_with(khoa_trung, $2 || '#')) ORDER BY id LIMIT 1"
    ))
    .bind(id)
    .bind(&khoa)
    .fetch_optional(&mut *g.kn)
    .await?;
    if let Some(r) = mo {
        let cau = "Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.";
        return xung_dot("da_co", cau, &chuan(ra_viec(&r)?)?);
    }
    // str((po.manifest or {}).get('don_vi') or '')
    let don_vi = match &manifest {
        m if !m.dung() => "",
        J::Dict(_) => match manifest.lay("don_vi") {
            v if !v.dung() => "",
            J::Chu(s) => s,
            _ => return Err(Loi::Nhuong("manifest.don_vi không phải chữ")),
        },
        _ => return Err(Loi::Nhuong("manifest không phải dict")),
    };
    let loai = if ma_phien.starts_with("ddk_") { "ddk" } else { "gcn" };
    let ts = json!({"chi_tao_ra_soat": true, "don_vi": don_vi, "loai": loai, "ma_phien": ma_phien, "ghi_de": false, "ocr_lai": [],
                    "ke_ca_da_lam": false});
    let po_id: i64 = po.try_get("id")?;
    xep(g, &lap, id, "ocr", &ts, Some(po_id), &khoa).await
}

// ------------------------------------------------------------------------------------------------------------ đọc bản đồ
/// POST /api/v1/dia-ban/{id}/ban-do/doc {bo, dgn?, ghi_de?} — tho.xep_doc_ban_do (quản trị viên): việc `doc_ban_do` của một bộ.
pub async fn doc_ban_do(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let bo = t.chu("bo", &chu(1, 60));
    let bo = t.bat_buoc("bo", bo);
    let dgn = t.ds_chu("dgn");
    let dgn = t.mac_dinh("dgn", dgn, Vec::new());
    t.kiem_dai("dgn", &dgn, 0, 500);
    let ghi_de = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", ghi_de, false);
    t.xong()?;
    dia_ban(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let co_bo: Option<i64> = sqlx::query_scalar("SELECT id FROM bo_ban_do WHERE dia_ban_id = $1 AND ma = $2 AND bo_luc IS NULL LIMIT 1")
        .bind(id)
        .bind(&bo)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co_bo.is_none() {
        return Err(sai(
            &format!("Chưa có bộ bản đồ \"{bo}\" trên máy chủ — quản trị viên đẩy danh sách bộ lên trước."),
            "bo",
        ));
    }
    let co: Vec<String> = sqlx::query_scalar(
        "SELECT d.duong FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND starts_with(d.duong, $2)",
    )
    .bind(id)
    .bind(format!("dau_vao/ban_do/{bo}/"))
    .fetch_all(&mut *g.kn)
    .await?;
    let co: Vec<String> = co.into_iter().filter(|d| d.to_lowercase().ends_with(".dgn")).collect();
    if !dgn.is_empty() {
        let thieu: Vec<&str> = dgn.iter().filter(|d| !co.contains(d)).map(String::as_str).collect();
        if !thieu.is_empty() {
            let cau = format!(
                "Máy chủ chưa có file {} của bộ — đưa file lên trước.",
                thieu.iter().take(5).copied().collect::<Vec<_>>().join(", ")
            );
            return Err(loi(StatusCode::UNPROCESSABLE_ENTITY, "chua_co_tep", &cau, Some("dgn")));
        }
    } else if co.is_empty() {
        let cau = format!("Bộ \"{bo}\" chưa có file .dgn nào trên máy chủ — báo quản trị viên đưa file .dgn của bộ lên trước.");
        return Err(loi(StatusCode::UNPROCESSABLE_ENTITY, "chua_co_tep", &cau, Some("bo")));
    }
    let ts = json!({"bo": bo, "dgn": dgn, "ghi_de": ghi_de});
    xep(g, &lap, id, "doc_ban_do", &ts, None, &format!("ban_do:{bo}")).await
}

// ------------------------------------------------------------------------------------------------------------ đổi tên theo mã GCN
/// `sua: dict[str, dict]` (Field max_length=20000) → {khóa: {ma?, doi?}} như `{str(k): {kk: vv … if kk in ('ma', 'doi')}}` của
/// may_tho.xep_doi_ten. Không phải dict → lỗi của trường; giá trị không phải dict → lỗi lồng (nhường); số thực / NUL → nhường (JSONB
/// ghi khác bản Python).
fn doc_sua(t: &mut Than) -> Map<String, Value> {
    let Some(tho) = t.tho_gt("sua").map(|v| v.get().to_string()) else {
        return Map::new();
    };
    let tho = tho.trim();
    if !tho.starts_with('{') {
        t.sai("sua");
        return Map::new();
    }
    let Ok(ds) = serde_json::from_str::<Map<String, Value>>(tho) else {
        t.nhuong_vi("sua đọc không được");
        return Map::new();
    };
    if ds.len() > 20000 {
        t.sai("sua");
        return Map::new();
    }
    fn sach(v: &Value) -> bool {
        match v {
            Value::Number(n) => n.is_i64() || n.is_u64(),
            Value::String(s) => !s.contains('\0'),
            Value::Array(a) => a.iter().all(sach),
            Value::Object(o) => o.iter().all(|(k, v)| !k.contains('\0') && sach(v)),
            _ => true,
        }
    }
    let mut ra = Map::new();
    for (k, v) in ds {
        let Value::Object(o) = v else {
            t.nhuong_vi("sua có giá trị không phải dict");
            return Map::new();
        };
        let giu: Map<String, Value> = o.into_iter().filter(|(kk, _)| kk == "ma" || kk == "doi").collect();
        if k.contains('\0') || !giu.values().all(sach) {
            t.nhuong_vi("sua có số thực hay NUL");
            return Map::new();
        }
        ra.insert(k, Value::Object(giu));
    }
    ra
}

/// may_tho._duong_dan_tuyet_doi: → đường dẫn đã gọn; không phải đường dẫn tuyệt đối → 422. Máy trong mạng (`\\…`) → nhường.
fn duong_dan_tuyet_doi(d: &str) -> Kq<String> {
    let d = loi::py::cat(loi::py::cat(d).trim_matches('"'));
    let c: Vec<char> = d.chars().take(3).collect();
    let tuyet_doi = if d.starts_with("\\\\") {
        return Err(Loi::Nhuong("đường dẫn máy trong mạng"));
    } else {
        d.starts_with('/') || (c.len() == 3 && !matches!(c[0], '\\' | '/') && c[1] == ':' && matches!(c[2], '\\' | '/'))
    };
    if d.is_empty() || d.chars().count() > 1000 || d.chars().any(|c| (c as u32) < 32) || !tuyet_doi {
        return Err(sai(r"Đường dẫn thư mục phải đầy đủ, ví dụ D:\Quét\Thôn A.", "duong_dan"));
    }
    Ok(d.to_string())
}

/// Máy thợ của một việc đổi tên đã chọn: id, tên, chủ.
struct May {
    id: i64,
    ten: String,
    nguoi: i64,
}

/// `{x[khoa]: x for x in (d.get(ds) or ())}` — các mục dict có khóa `khoa` → [(giá trị chữ, mục)]; mục không phải dict / thiếu khóa / khóa
/// không băm được → nhường. Giá trị không phải chữ không bao giờ trùng chữ người dùng gửi nên bỏ.
fn cac_muc<'a>(d: &'a J, ds: &str, khoa: &str) -> Kq<Vec<(&'a str, &'a J)>> {
    const LA: Loi = Loi::Nhuong("thư mục đổi tên của máy thợ dạng lạ");
    let cac: &[J] = match d.lay(ds) {
        v if !v.dung() => &[],
        J::Ds(x) => x,
        _ => return Err(LA),
    };
    let mut ra = Vec::new();
    for x in cac {
        if !x.co(khoa) {
            return Err(LA);
        }
        match x.lay(khoa) {
            J::Chu(s) => ra.push((s.as_str(), x)),
            J::Ds(_) | J::Dict(_) => return Err(LA),
            _ => {}
        }
    }
    Ok(ra)
}

async fn doi_ten(g: &mut Ghi<'_>, la_doc: bool) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let may_tho = t.so("may_tho", LO.0, LO.1);
    let may_tho = t.mac_dinh("may_tho", may_tho, 0);
    let goc = t.chu("goc", &chu(0, 300));
    let goc = t.mac_dinh("goc", goc, String::new());
    let duong_dan = t.chu("duong_dan", &chu(0, 1000));
    let duong_dan = t.mac_dinh("duong_dan", duong_dan, String::new());
    let ten_may = t.chu("ten_may", &chu(0, 100));
    let ten_may = t.mac_dinh("ten_may", ten_may, String::new());
    let thu_muc = t.chu("thu_muc", &chu(0, 300));
    let thu_muc = t.mac_dinh("thu_muc", thu_muc, String::new());
    let llm = t.co_khong("llm");
    let llm = t.mac_dinh("llm", llm, false);
    let gcn = t.co_khong("gcn");
    let gcn = t.mac_dinh("gcn", gcn, false);
    let song_song = so_khoang(&mut t, "song_song", 1, 8);
    let song_song = t.mac_dinh("song_song", song_song, 2);
    let doc_lai = t.co_khong("doc_lai");
    let doc_lai = t.mac_dinh("doc_lai", doc_lai, false);
    let sua = doc_sua(&mut t);
    t.xong()?;
    dia_ban(g, id).await?;
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    if duong_dan.is_empty() && goc.is_empty() {
        return Err(sai("Chọn thư mục cần đổi tên.", "goc"));
    }
    // may_tho.xep_doi_ten
    if llm && la_doc {
        chi_quan_tri(
            g,
            "Đối chiếu bằng model OCR (gọi 9router) chỉ quản trị viên bật được — tắt công tắc đó rồi bấm Đọc mã.",
        )?;
    }
    let (may, mut ts, khoa) = if !duong_dan.is_empty() {
        chi_quan_tri(
            g,
            "Chọn thư mục bất kỳ trên máy chỉ quản trị viên làm được — chọn thư mục máy thợ đã khai.",
        )?;
        let dd = duong_dan_tuyet_doi(&duong_dan)?;
        let may = if may_tho != 0 {
            let r = sqlx::query("SELECT ten, nguoi_dung_id FROM thiet_bi WHERE id = $1 AND loai = 'tho' AND thu_hoi_luc IS NULL")
                .bind(may_tho)
                .fetch_optional(&mut *g.kn)
                .await?;
            match r {
                Some(r) if r.try_get::<i64, _>("nguoi_dung_id")? == g.ai.nguoi_id => May {
                    id: may_tho,
                    ten: r.try_get("ten")?,
                    nguoi: g.ai.nguoi_id,
                },
                _ => return Err(sai("Thư mục trên máy chỉ đổi tên được ở máy thợ của chính bạn.", "may_tho")),
            }
        } else {
            let cac = cac_may_tho(g).await?;
            let (m, cau) = chon_may_tho(&cac, g.ai.nguoi_id, &ten_may, false)?;
            let Some(m) = m else {
                return Err(loi(StatusCode::CONFLICT, CHUA_CO_MAY_THO, &cau, None));
            };
            May {
                id: m.id,
                ten: m.ten.clone(),
                nguoi: m.nguoi_dung_id,
            }
        };
        let bam = bam_hex(loi::py::casefold(&dd).as_bytes());
        let khoa = format!("doi_ten:{}:@{}", may.id, &bam[..24]);
        let ts = json!({"may_tho": may.id, "goc": "", "thu_muc": "", "duong_dan": dd, "gcn": gcn});
        (may, ts, khoa)
    } else {
        let r = sqlx::query(
            "SELECT ten, nguoi_dung_id, thong_tin::text AS thong_tin FROM thiet_bi WHERE id = $1 AND loai = 'tho' AND thu_hoi_luc IS NULL",
        )
        .bind(may_tho)
        .fetch_optional(&mut *g.kn)
        .await?;
        let Some(r) = r else {
            return Err(sai("Không có máy thợ này (hoặc đã bị thu hồi).", "may_tho"));
        };
        let may = May {
            id: may_tho,
            ten: r.try_get("ten")?,
            nguoi: r.try_get("nguoi_dung_id")?,
        };
        let tt = match r.try_get::<Option<String>, _>("thong_tin")? {
            Some(s) => J::doc(&s)?,
            None => J::Trong,
        };
        if tt.dung() && !tt.la_dict() {
            return Err(Loi::Nhuong("thong_tin của máy thợ không phải dict"));
        }
        let cac_goc = cac_muc(&tt, "thu_muc_doi_ten", "goc")?;
        // dict comprehension: khóa lặp thì mục sau thắng
        let Some((_, muc)) = cac_goc.iter().rev().find(|(k, _)| *k == goc) else {
            return Err(sai(&format!("Máy thợ \"{}\" không khai thư mục \"{goc}\".", may.ten), "goc"));
        };
        let thu_muc = loi::py::cat(&thu_muc).trim_matches('/').trim_matches('\\').to_string();
        if !thu_muc.is_empty() {
            if muc.dung() && !muc.la_dict() {
                return Err(Loi::Nhuong("mục thư mục đổi tên dạng lạ"));
            }
            let con = cac_muc(muc, "con", "ten")?;
            if !con.iter().any(|(k, _)| *k == thu_muc) {
                return Err(sai(
                    &format!("Thư mục \"{goc}\" trên máy thợ không có thư mục con \"{thu_muc}\"."),
                    "thu_muc",
                ));
            }
        }
        let khoa = format!("doi_ten:{}:{goc}/{thu_muc}", may.id);
        let ts = json!({"may_tho": may.id, "goc": goc, "thu_muc": thu_muc, "gcn": gcn});
        (may, ts, khoa)
    };
    if llm && la_doc && may.nguoi != g.ai.nguoi_id {
        let cau = format!(
            "Đối chiếu bằng model OCR chỉ chạy trên máy thợ của chính bạn (9router của máy bạn) — \"{}\" là máy thợ của người khác; tắt công \
             tắc đó hoặc chọn máy thợ của bạn.",
            may.ten
        );
        return Err(sai(&cau, "llm"));
    }
    let o = ts.as_object_mut().ok_or(Loi::Nhuong("tham số việc"))?;
    if la_doc {
        o.insert("llm".into(), llm.into());
        o.insert("song_song".into(), song_song.clamp(1, 8).into());
        if doc_lai {
            o.insert("doc_lai".into(), true.into());
        }
    } else {
        o.insert("sua".into(), Value::Object(sua));
    }
    let loai = if la_doc { "doi_ten_doc" } else { "doi_ten_doi" };
    xep(g, &lap, id, loai, &ts, None, &khoa).await
}

/// POST /api/v1/dia-ban/{id}/doi-ten/doc — tho.doi_ten_doc (quyền sửa): việc `doi_ten_doc` nhắm một máy thợ.
pub async fn doi_ten_doc(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    doi_ten(g, true).await
}

/// POST /api/v1/dia-ban/{id}/doi-ten/doi — tho.doi_ten_doi (quyền sửa): việc `doi_ten_doi`.
pub async fn doi_ten_doi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    doi_ten(g, false).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn duong_dan_nhu_pathlib() {
        for (d, ra) in [
            (r#"  "D:\Quét\Thôn A"  "#, r"D:\Quét\Thôn A"),
            ("C:/a", "C:/a"),
            ("/home/x", "/home/x"),
            ("//x", "//x"),
            ("é:\\x", "é:\\x"),
        ] {
            assert_eq!(duong_dan_tuyet_doi(d).unwrap(), ra, "{d}");
        }
        for d in ["", "  ", "C:", "C:x", "a/b", "\\x", "C:\\a\tb", "\"\""] {
            assert!(matches!(duong_dan_tuyet_doi(d), Err(Loi::Api { .. })), "{d}");
        }
        assert!(matches!(duong_dan_tuyet_doi(r"\\may\chia"), Err(Loi::Nhuong(_))));
    }
}
