//! POST /api/v1/dia-ban/{id}/don/chuyen (routers/don_dkdd.chuyen): đơn đã lưu (có PDF đơn) của địa bàn → da_chuyen + một việc OCR đơn
//! ĐKĐĐ mỗi thôn cho máy thợ (tiep_nhan.kiem_dang_ocr / xep_viec_ocr với loai_ho_so 'ddk', nguon 'don_dkdd'). Thứ tự lệnh ghi như lần
//! flush của SQLAlchemy: mọi đơn sang da_chuyen (nhật ký + sự kiện từng đơn), rồi từng thôn: việc (thêm mới hay gộp vào việc còn chờ —
//! sự kiện `viec`), `chuyen.viec_id` của các đơn của thôn.
//!
//! Nhường Python: thân `ids` / `ngay` / `nguoi` dạng pydantic tự đổi kiểu, việc còn chờ để gộp mà tham_so có số thực hay phần tử lạ
//! (bản Python đọc rồi ghi lại cả tham_so qua json — số thực đổi chữ), trùng khóa việc lúc thêm (lần khác vừa thêm cùng lúc).

use hyper::StatusCode;
use serde::Serialize;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::Row;

use super::ban_giao::ngay_than;
use super::than::Than;
use super::viec::phat_viec;
use super::{Ghi, TraLoi};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api};
use crate::sql_gio_vn;

const DOI_TUONG: &str = "don_dkdd";
/// ChuyenVao.ids = Field(max_length=2000)
const IDS_TOI_DA: usize = 2000;
/// tiep_nhan.LOAI_VIEC_OCR
const LOAI_VIEC_OCR: &str = "ocr";
const LOAI_HO_SO: &str = "ddk";

/// Đơn được chuyển (đã khóa hàng).
struct Don {
    id: i64,
    ma: String,
    thon: String,
    ngay_luu: String,
    phien_ban: i32,
    sha_don: String,
    sha_cccd: Option<String>,
}

/// `list[int] | None`: không gửi / null → None; chỉ nhận mảng số nguyên viết thường, tối đa 2000 phần tử — dạng khác pydantic tự đổi
/// kiểu hay báo lỗi lồng: nhường.
pub(super) fn ds_so(t: &Than, ten: &str) -> Kq<Option<Vec<i64>>> {
    let Some(v) = t.tho_gt(ten) else { return Ok(None) };
    if v.get().trim() == "null" {
        return Ok(None);
    }
    let ds: Vec<Box<RawValue>> = serde_json::from_str(v.get()).map_err(|_| Loi::Nhuong("ids không phải danh sách"))?;
    if ds.len() > IDS_TOI_DA {
        return Err(Loi::Nhuong("ids quá 2000 phần tử"));
    }
    ds.iter()
        .map(|x| {
            let s = x.get().trim();
            let nguyen = !s.is_empty() && s.trim_start_matches('-').bytes().all(|b| b.is_ascii_digit());
            s.parse::<i64>()
                .ok()
                .filter(|_| nguyen)
                .ok_or(Loi::Nhuong("ids có phần tử không phải số nguyên thường"))
        })
        .collect::<Kq<Vec<i64>>>()
        .map(Some)
}

/// tiep_nhan.khoa_ocr(thon, 'ddk'): 'ocr:ddk_<thôn>'; tên thôn không làm mã phiên được → None.
fn khoa_ocr(thon: &str) -> Option<String> {
    cau_hinh::phien::phien_ddk_cua(thon).ok().map(|p| format!("ocr:{p}"))
}

/// Việc OCR đang mở của phiên (tiep_nhan._viec_mo): cả các lô '<khoa>#<lô>', đang chạy trước → (id, trang_thai, tham_so).
pub(super) async fn viec_mo(g: &mut Ghi<'_>, db: i64, khoa: &str, khoa_hang: bool) -> Kq<Option<(i64, String, J)>> {
    let sql = if khoa_hang {
        "SELECT id, trang_thai, tham_so::text AS ts FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam')
           AND (khoa_trung = $2 OR starts_with(khoa_trung, $2 || '#')) ORDER BY trang_thai DESC, id FOR UPDATE"
    } else {
        "SELECT id, trang_thai, tham_so::text AS ts FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam')
           AND (khoa_trung = $2 OR starts_with(khoa_trung, $2 || '#')) ORDER BY trang_thai DESC, id"
    };
    let ds = sqlx::query(sql).bind(db).bind(khoa).fetch_all(&mut *g.kn).await?;
    let Some(r) = ds.first() else { return Ok(None) };
    let ts: Option<String> = r.try_get("ts")?;
    let ts = match ts {
        Some(s) => J::doc(&s)?,
        None => J::Trong,
    };
    Ok(Some((r.try_get("id")?, r.try_get("trang_thai")?, ts)))
}

/// tiep_nhan._gop_duoc(v, 'ddk'): còn chờ, không phải việc OCR cả đơn vị, cùng loại hồ sơ, ho_so là danh sách. tham_so không phải dict
/// (bản Python lỗi ở `.get`) → nhường.
fn gop_duoc(trang_thai: &str, ts: &J) -> Kq<bool> {
    ts.dict_hay_trong()?;
    Ok(trang_thai == "cho"
        && !ts.lay("don_vi").dung()
        && ts.lay("loai_ho_so").chu() == Some(LOAI_HO_SO)
        && matches!(ts.lay("ho_so"), J::Ds(_)))
}

/// tiep_nhan.kiem_dang_ocr: thôn nào có việc OCR đang mở không gộp được → 409 dang_ocr (chưa đổi gì). Việc gộp được mà tham_so dạng
/// bản Rust không ghi trùng (`gop_la`) → nhường ngay ở đây, TRƯỚC lệnh ghi đầu tiên: nhường sau khi đã ghi thì lần rollback vẫn tiêu số
/// của bộ đếm id (lich_su, nhat_ky, su_kien) — bản Python làm lại sẽ ra id khác.
async fn kiem_dang_ocr(g: &mut Ghi<'_>, db: i64, cac: &[Don]) -> Kq<()> {
    let mut thon: Vec<&str> = cac.iter().map(|d| d.thon.as_str()).collect();
    thon.sort_unstable();
    thon.dedup();
    let mut ban: Vec<String> = Vec::new();
    let mut la = None;
    for t in thon {
        let Some(khoa) = khoa_ocr(t) else { continue };
        if let Some((_, tt, ts)) = viec_mo(g, db, &khoa, false).await? {
            if !gop_duoc(&tt, &ts)? {
                ban.push(t.to_string());
            } else if let Err(e) = gop_la(&ts) {
                la.get_or_insert(e);
            }
        }
    }
    if let (true, Some(e)) = (ban.is_empty(), la) {
        return Err(e);
    }
    if ban.is_empty() {
        return Ok(());
    }
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
    let cau = format!(
        "{} {} đang chạy OCR (hoặc đã có việc OCR khác chờ chạy) — chờ xong rồi chuyển.",
        loi::thon::chu_thon_dau(cap),
        ban.join(", ")
    );
    Err(api(StatusCode::CONFLICT, "dang_ocr", &cau, Some(("thon", json!(ban)))))
}

/// Số JSON không phải số nguyên viết thường: tham_so mà bản Python đọc rồi ghi lại (json) sẽ đổi chữ số đó.
fn co_so_la(v: &J) -> bool {
    match v {
        J::So(s) => !(s.trim_start_matches('-').bytes().all(|b| b.is_ascii_digit()) && !s.starts_with("-0")),
        J::Ds(ds) => ds.iter().any(co_so_la),
        J::Dict(ds) => ds.iter().any(|(_, x)| co_so_la(x)),
        _ => false,
    }
}

/// `{h.get('id') for h in ts['ho_so']}` — chỉ số nguyên (hay không có id); phần tử không phải dict, id là số thực / true / false (Python
/// coi 1.0 == 1, True == 1) → nhường.
fn id_da_co(ho_so: &J) -> Kq<Vec<i64>> {
    let J::Ds(ds) = ho_so else {
        return Err(Loi::Nhuong("ho_so không phải danh sách"));
    };
    let mut ra = Vec::new();
    for h in ds {
        if !h.la_dict() {
            return Err(Loi::Nhuong("phần tử ho_so không phải dict"));
        }
        match h.lay("id") {
            J::So(s) => ra.push(s.parse::<i64>().map_err(|_| Loi::Nhuong("id hồ sơ của việc lạ"))?),
            J::Dung(_) => return Err(Loi::Nhuong("id hồ sơ của việc là true / false")),
            _ => {}
        }
    }
    Ok(ra)
}

/// Việc gộp được mà bản Rust ghi trùng bản Python: tham_so không có số thực, ho_so toàn dict với id nguyên → các id đã có.
fn gop_la(ts: &J) -> Kq<Vec<i64>> {
    if co_so_la(ts) {
        return Err(Loi::Nhuong("tham_so của việc gộp có số thực"));
    }
    id_da_co(ts.lay("ho_so"))
}

fn tep_cua(d: &Don) -> serde_json::Value {
    let mut tep = vec![json!({"ten": format!("{} - GCN.pdf", d.ma), "sha256": d.sha_don})];
    if let Some(s) = &d.sha_cccd {
        tep.push(json!({"ten": format!("{} - GT.pdf", d.ma), "sha256": s}));
    }
    serde_json::Value::Array(tep)
}

#[derive(Serialize)]
struct ViecRa<'a> {
    id: i64,
    thon: &'a str,
    so_ho_so: usize,
}

#[derive(Serialize)]
struct Ra<'a> {
    so_don: usize,
    viec: Vec<ViecRa<'a>>,
}

/// tiep_nhan.xep_viec_ocr(…, 'ddk', 'don_dkdd', ho_so) → id việc.
async fn xep_viec(g: &mut Ghi<'_>, db: i64, thon: &str, ho_so: Vec<serde_json::Value>) -> Kq<i64> {
    let khoa = khoa_ocr(thon);
    if let Some(k) = &khoa
        && let Some((vid, tt, ts)) = viec_mo(g, db, k, true).await?
    {
        if !gop_duoc(&tt, &ts)? {
            let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
            let cau = format!(
                "{} {thon} vừa bắt đầu chạy OCR — chờ xong rồi chuyển.",
                loi::thon::chu_thon_dau(cap)
            );
            return Err(api(StatusCode::CONFLICT, "dang_ocr", &cau, Some(("thon", json!([thon])))));
        }
        let co = gop_la(&ts)?;
        let them: Vec<&serde_json::Value> = ho_so
            .iter()
            .filter(|h| !h.get("id").and_then(serde_json::Value::as_i64).is_some_and(|i| co.contains(&i)))
            .collect();
        if !them.is_empty() {
            sqlx::query("UPDATE viec SET tham_so = jsonb_set(tham_so, '{ho_so}', (tham_so -> 'ho_so') || $2::jsonb) WHERE id = $1")
                .bind(vid)
                .bind(serde_json::to_string(&them).map_err(|_| Loi::Nhuong("không viết được JSON"))?)
                .execute(&mut *g.kn)
                .await?;
        }
        return Ok(phat_viec(g, vid, "sua").await?.id);
    }
    let tham_so = json!({"nguon": DOI_TUONG, "loai_ho_so": LOAI_HO_SO, "thon": thon, "ho_so": ho_so});
    // viec.tao: trùng khoa_trung đang mở (lần khác vừa thêm) → lỗi CSDL → nhường, bản Python làm lại từ đầu
    let vid: i64 = sqlx::query_scalar(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, phien_ocr_id, khoa_trung, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3::jsonb, NULL, $4, $5, NULL) RETURNING id",
    )
    .bind(db)
    .bind(LOAI_VIEC_OCR)
    .bind(tham_so.to_string())
    .bind(khoa.as_deref())
    .bind(g.ai.nguoi_id)
    .fetch_one(&mut *g.kn)
    .await?;
    Ok(phat_viec(g, vid, "them").await?.id)
}

pub async fn chuyen(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ngay = ngay_than(&t, "ngay")?;
    let ids = ds_so(&t, "ids")?;
    let nguoi = t.so("nguoi", i64::MIN, i64::MAX);
    let nguoi = Than::hay_rong(nguoi).flatten();
    t.xong()?;
    g.dia_ban(db, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    // loc_nguoi: nguoi = 0 → đơn sổ đơn máy quản trị đẩy lên (thoát `_` của tiền tố như startswith(autoescape=True), #1031)
    let hang = sqlx::query(
        "SELECT d.id, d.ma, d.thon, to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay_luu, d.phien_ban, d.tep_don_id, d.tep_cccd_id
           FROM don_dkdd d
          WHERE d.dia_ban_id = $1 AND d.trang_thai = 'da_luu' AND d.tep_don_id IS NOT NULL
            AND ($2::date IS NULL OR d.ngay_luu = $2::date) AND ($3::bigint[] IS NULL OR d.id = ANY($3))
            AND ($4::bigint IS NULL OR CASE WHEN $4 = 0 THEN d.nguoi_dung_id IS NULL AND d.ma_khach LIKE 'may\\_quan\\_tri:' || '%' ESCAPE '\\'
                                            ELSE d.nguoi_dung_id = $4 END)
          ORDER BY d.id FOR UPDATE",
    )
    .bind(db)
    .bind(ngay.as_deref())
    .bind(ids.as_deref())
    .bind(nguoi)
    .fetch_all(&mut *g.kn)
    .await?;
    if hang.is_empty() {
        return Err(api(
            StatusCode::CONFLICT,
            "khong_co_ho_so",
            "Không có đơn đã lưu nào (có file đơn) để chuyển.",
            None,
        ));
    }
    let mut cac: Vec<Don> = Vec::with_capacity(hang.len());
    for r in &hang {
        cac.push(Don {
            id: r.try_get("id")?,
            ma: r.try_get("ma")?,
            thon: r.try_get("thon")?,
            ngay_luu: r.try_get("ngay_luu")?,
            phien_ban: r.try_get("phien_ban")?,
            sha_don: String::new(),
            sha_cccd: None,
        });
    }
    kiem_dang_ocr(g, db, &cac).await?;
    // _file_hashes
    for (d, r) in cac.iter_mut().zip(&hang) {
        let (td, tc): (i64, Option<i64>) = (r.try_get("tep_don_id")?, r.try_get("tep_cccd_id")?);
        d.sha_don = sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = $1")
            .bind(td)
            .fetch_one(&mut *g.kn)
            .await?;
        if let Some(tc) = tc {
            d.sha_cccd = Some(
                sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = $1")
                    .bind(tc)
                    .fetch_one(&mut *g.kn)
                    .await?,
            );
        }
    }
    let luc: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()"), " || '+07:00'"))
        .fetch_one(&mut *g.kn)
        .await?;
    let mut theo_thon: Vec<(String, Vec<usize>)> = Vec::new();
    for (i, d) in cac.iter().enumerate() {
        let chuyen = json!({"luc": luc, "tep": tep_cua(d)});
        sqlx::query("UPDATE don_dkdd SET trang_thai = 'da_chuyen', chuyen = $2::jsonb, phien_ban = $3, sua_luc = now() WHERE id = $1")
            .bind(d.id)
            .bind(chuyen.to_string())
            .bind(d.phien_ban + 1)
            .execute(&mut *g.kn)
            .await?;
        match theo_thon.iter_mut().find(|x| x.0 == d.thon) {
            Some(x) => x.1.push(i),
            None => theo_thon.push((d.thon.clone(), vec![i])),
        }
        let sau = json!({"ma": d.ma}).to_string();
        g.nhat_ky_v("chuyen", DOI_TUONG, Some(d.id.to_string()), None, Some(sau), Some(db))
            .await?;
        let du_lieu = json!({"ngay_luu": d.ngay_luu, "trang_thai": "da_chuyen", "phien_ban": d.phien_ban + 1}).to_string();
        g.phat_v("sua", DOI_TUONG, &d.id.to_string(), db, du_lieu).await?;
    }
    let mut viec = Vec::with_capacity(theo_thon.len());
    for (thon, ds) in &theo_thon {
        let ho_so: Vec<serde_json::Value> = ds
            .iter()
            .filter_map(|i| cac.get(*i))
            .map(|d| json!({"id": d.id, "ma": d.ma, "tep": tep_cua(d)}))
            .collect();
        let vid = xep_viec(g, db, thon, ho_so).await?;
        for d in ds.iter().filter_map(|i| cac.get(*i)) {
            let chuyen = json!({"luc": luc, "tep": tep_cua(d), "viec_id": vid});
            sqlx::query("UPDATE don_dkdd SET chuyen = $2::jsonb WHERE id = $1")
                .bind(d.id)
                .bind(chuyen.to_string())
                .execute(&mut *g.kn)
                .await?;
        }
        viec.push(ViecRa {
            id: vid,
            thon,
            so_ho_so: ds.len(),
        });
    }
    let than = serde_json::to_string(&Ra { so_don: cac.len(), viec }).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}
