//! POST /api/v1/dia-ban/{id_}/tiep-nhan/chuyen — routers/tiep_nhan.chuyen + tiep_nhan.chuyen (nhóm C).
//!
//! Chuyển hồ sơ chờ chuyển của một ngày vào OCR: khóa hàng mọi hồ sơ của ngày (`FOR UPDATE`), kiểm lô
//! (trùng mã trong ngày), lọc hồ sơ chuyển được (chờ chuyển, hoặc đang chụp mà 120 giây không có trang mới;
//! lọc `ids` / `nguoi` / phiên điện thoại), chặn 409 `dang_ocr` nếu thôn đang chạy OCR, rồi mỗi hồ sơ ghép
//! PDF `"<Mã> - GCN.pdf"` / `"<Mã> - GT.pdf"` từ ảnh trang đã lưu và xếp một việc OCR mỗi thôn.
//!
//! Đánh giá chất lượng (giai đoạn 1, `~/workspace/nhom-c/DANH-GIA-GIAI-DOAN-1.md`): Rust làm toàn bộ —
//! ghép PDF bằng lopdf nhúng nguyên byte JPEG gốc (tốt hơn Pillow tái mã hóa quality 90); warp bằng
//! `anh::nan` (Pillow PERSPECTIVE+BICUBIC, đã kiểm chứng trên 860 ảnh thật); xoay 90° bội bằng
//! `image::imageops` (= PIL `rotate(-xoay)`); thiếu cache `.lam_ro_gt` thì dựng lại bằng
//! `anh::lam_ro_the` (mirror `cccd.lam_ro_the`) rồi ghi lại cache như bản Python. Không nhường Python
//! điểm nào; lật quyết định cũ "Ở lại Python cả tuyến: Chuyển" với điều kiện Rust đủ tốt.
//!
//! Parity PDF theo cấu trúc (số trang, khổ trang, nội dung ảnh), không so sha256 byte — encoder JPEG của
//! Rust khác Pillow từng byte. `MAY_CHU_LAM_RO_PDF = False` hard-code nên cả hai bên đều bỏ nhánh làm nét
//! khi ghép PDF. Tuyến TẮT mặc định như các nhóm trước.

use std::collections::{HashMap, HashSet};
use std::io::{Cursor, Read};
use std::path::Path;

use axum::body::Bytes;
use hyper::StatusCode;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::{PgConnection, Row};

use super::don_chuyen::ds_so;
use super::kho::nhan as nhan_kho;
use super::than::{CHU_TU_DO, Than};
use super::tiep_nhan::{DOI_TUONG, dia_ban_sua, loi_409};
use super::viec::{phat_viec, them as them_viec};
use super::{Ghi, NhatKy, TraLoi};
use crate::ban_web::bam_hex;
use crate::csdl::json;
use crate::json_py::{J, ngay_thuong};
use crate::loi_api::{Kq, Loi, api};
use crate::tep::ghep_pdf;
use crate::tep::kho::mo as mo_kho;
use crate::tep::tiep_nhan::{THU_MUC_LAM_RO, la_the};
use crate::tuyen::bao_cao_ngay::cap_xa;
use crate::tuyen::tiep_nhan::{HoSo, Trang, chuyen_duoc, ho_so_ngay_khoa, kiem_ngay};
use crate::tuyen::viec::Viec;

/// tiep_nhan.LECH_THE_GOC: trang GT có góc, ảnh nắn lệch tỉ lệ thẻ dưới 25%: thẻ bị kéo giãn — đưa về tỉ lệ thẻ.
const LECH_THE_GOC: f64 = 0.25;
/// Tỉ lệ tấm thẻ 85,6 : 54 (như `tep::tiep_nhan::la_the`).
const TI_LE_THE: f64 = 85.6 / 54.0;
/// Chất lượng JPEG khi mã hóa lại trang đã biến đổi (như `jpeg_trang`: 92, không thu nhỏ).
const CHAT_LUONG_JPEG: u8 = 92;

/// Lỗi khi dựng PDF cho một hồ sơ: bản Python bắt `(OSError, ValueError, KhongCoTep)` ở `dung_pdf` rồi
/// đánh hồ sơ `loi_chuyen`; lỗi khác (CSDL, lopdf) thì 500 — bản Rust nhường Python.
#[derive(Debug)]
enum DungLoi {
    /// Không dựng được hồ sơ: thiếu ảnh trang trong kho tệp (câu lỗi như bản Python).
    KhongDungDuoc,
    /// Nhường Python.
    Nhuong(Loi),
}

impl From<Loi> for DungLoi {
    fn from(e: Loi) -> Self {
        DungLoi::Nhuong(e)
    }
}

/// Một tệp PDF đã ghép của hồ sơ (`dung_pdf` trả về): tên, sha256 trong kho, số trang.
struct TepChuyen {
    ten: String,
    sha256: String,
    so_trang: usize,
}

/// Một dòng `ket_qua` của trả lời — thứ tự trường = thứ tự khóa của dict bản Python
/// (`_so_tra_loi` so cả thứ tự khóa; `json!` xếp khóa theo alphabet nên không dùng được ở đây).
#[derive(serde::Serialize)]
struct KetQua {
    id: i64,
    ma: String,
    thon: String,
    ket_qua: String,
    ghi_chu: String,
}

/// Một dòng `viec` của trả lời — thứ tự trường như bản Python.
#[derive(serde::Serialize)]
struct ViecRa {
    id: i64,
    thon: String,
    so_ho_so: usize,
}

/// Trả lời của tuyến: {'ket_qua': [...], 'viec': [...]}.
#[derive(serde::Serialize)]
struct Ra {
    ket_qua: Vec<KetQua>,
    viec: Vec<ViecRa>,
}

/// Hồ sơ đã chuyển theo thôn: [(tên thôn, [(id hồ sơ, mã, [tệp chuyển])])].
type TheoThon = Vec<(String, Vec<(i64, String, Vec<TepChuyen>)>)>;

/// POST /api/v1/dia-ban/{id_}/tiep-nhan/chuyen {ngay, ca_chua_kiem?, ids?, nguoi?}
pub async fn chuyen(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ngay = t.chu("ngay", &CHU_TU_DO);
    let ngay = t.bat_buoc("ngay", ngay);
    let ca_chua_kiem = t.co_khong("ca_chua_kiem");
    let ca_chua_kiem = t.mac_dinh("ca_chua_kiem", ca_chua_kiem, false);
    let ids = ds_so(&t, "ids")?;
    let nguoi = Than::hay_rong(t.so("nguoi", i64::MIN, i64::MAX)).flatten();
    t.xong()?;
    // Ngày chỉ nhận yyyy-mm-dd (tuyen::chung::ngay); dạng khác → nhường Python (pydantic báo 422).
    let ngay = match ngay_thuong(&ngay) {
        Some(_) => ngay,
        None => return Err(Loi::Nhuong("ngày không viết yyyy-mm-dd")),
    };
    // _dia_ban + _kho (404 / 403 / 503 của bản Python) TRƯỚC khi đọc phản hồi đã lưu.
    dia_ban_sua(g, id).await?;
    let goc_kho = g
        .app
        .cau_hinh
        .kho_tep
        .clone()
        .ok_or(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503"))?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let cac = ho_so_ngay_khoa(&mut *g.kn, id, &ngay).await?;
    let kiem = kiem_ngay(&cac)?;
    let mut da_co = da_co_ma(&mut *g.kn, id).await?;
    let chi_id: Option<HashSet<i64>> = ids.map(|ds| ds.into_iter().collect());
    // tiep_nhan.chuyen: chờ chuyển, hoặc đang chụp mà không vừa nhận trang (dang_nhan đã tính trong SQL);
    // lọc ids / nguoi; kiểm lô. Phiên điện thoại không tới được đây — cổng xác thực nhường Python mọi
    // tuyến chứa `/tiep-nhan` của phiên điện thoại (xac_thuc.chan_phien_gioi_han), nên nhánh phiên điện
    // thoại của `thay_duoc` không cần xét.
    let duoc: Vec<&HoSo> = cac
        .iter()
        .filter(|h| {
            (h.trang_thai == "cho_chuyen" || h.trang_thai == "dang_chup" && !h.dang_nhan)
                && chi_id.as_ref().is_none_or(|ds| ds.contains(&h.id))
                && h.thay_duoc(nguoi)
                && chuyen_duoc(kiem.get(&h.id).map(Vec::as_slice).unwrap_or(&[]), ca_chua_kiem)
        })
        .collect();
    kiem_dang_ocr(
        g,
        id,
        duoc.iter()
            .filter(|h| h.ma.as_deref().is_some_and(|m| !m.is_empty()))
            .map(|h| h.thon.as_str())
            .collect(),
    )
    .await?;
    let sha_trang = sha_cac_trang(&mut *g.kn, &cac).await?;
    let mut ket_qua = Vec::new();
    // (thôn, hồ sơ đã chuyển) theo thứ tự thôn xuất hiện lần đầu — như dict `theo_thon` của bản Python.
    let mut theo_thon: TheoThon = Vec::new();
    for h in &duoc {
        let ma = h.ma.clone().unwrap_or_default();
        let (mut ly_do, mut tt) = if ma.is_empty() {
            ("Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại".to_string(), "loi_chuyen")
        } else if let Some(cau) = da_co.get(&loi::ma::khoa_ma_ho_so(&ma)) {
            (cau.clone(), "trung")
        } else {
            (String::new(), "")
        };
        let mut tep = Vec::new();
        if ly_do.is_empty() {
            match dung_pdf(g, &goc_kho, h, &ma, &sha_trang).await {
                Ok(t) => tep = t,
                Err(DungLoi::KhongDungDuoc) => {
                    ly_do = "Không dựng được hồ sơ: thiếu ảnh trang trong kho tệp".to_string();
                    tt = "loi_chuyen";
                }
                Err(DungLoi::Nhuong(e)) => return Err(e),
            }
        }
        let truoc = h.trang_thai.clone();
        let moi = if ly_do.is_empty() { "da_chuyen" } else { tt };
        let luc = (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7))
            .format("%Y-%m-%dT%H:%M:%S+07:00")
            .to_string();
        let mut chuyen_json = json!({ "luc": luc, "ly_do": ly_do });
        if ly_do.is_empty() {
            chuyen_json["tep"] = json!(
                tep.iter()
                    .map(|t| json!({ "ten": t.ten, "sha256": t.sha256, "so_trang": t.so_trang }))
                    .collect::<Vec<_>>()
            );
        }
        let chu_chuyen = serde_json::to_string(&chuyen_json).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        let dang_chup = truoc == "dang_chup";
        let r = sqlx::query(
            "UPDATE tn_ho_so SET trang_thai = $2, chuyen = $3::jsonb,
                    hoan_tat_luc = CASE WHEN $4 THEN now() ELSE hoan_tat_luc END,
                    mo_lai = CASE WHEN $4 THEN false ELSE mo_lai END,
                    phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1
             RETURNING to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai, phien_ban",
        )
        .bind(h.id)
        .bind(moi)
        .bind(&chu_chuyen)
        .bind(dang_chup)
        .fetch_one(&mut *g.kn)
        .await?;
        if ly_do.is_empty() {
            da_co.insert(
                loi::ma::khoa_ma_ho_so(&ma),
                format!("Trùng mã với hồ sơ đã chuyển ngày {}", ngay_dd_mm_yyyy(&ngay)),
            );
            match theo_thon.iter_mut().find(|(t, _)| t == &h.thon) {
                Some((_, ds)) => ds.push((h.id, ma.clone(), tep)),
                None => theo_thon.push((h.thon.clone(), vec![(h.id, ma.clone(), tep)])),
            }
        }
        g.nhat_ky(NhatKy {
            hanh_dong: "chuyen",
            doi_tuong: DOI_TUONG,
            doi_tuong_id: Some(h.id.to_string()),
            truoc: Some(json!({ "trang_thai": truoc })),
            sau: Some(json!({ "trang_thai": moi, "ly_do": ly_do })),
            dia_ban_id: Some(id),
        })
        .await?;
        #[derive(serde::Serialize)]
        struct DuLieu {
            ngay: String,
            trang_thai: String,
            phien_ban: i32,
        }
        g.phat(
            "sua",
            DOI_TUONG,
            h.id,
            id,
            &DuLieu {
                ngay: r.try_get("ngay")?,
                trang_thai: r.try_get("trang_thai")?,
                phien_ban: r.try_get("phien_ban")?,
            },
        )
        .await?;
        ket_qua.push(KetQua {
            id: h.id,
            ma,
            thon: h.thon.clone(),
            ket_qua: moi.to_string(),
            ghi_chu: ly_do,
        });
    }
    if ket_qua.is_empty() {
        return Err(loi_409(
            "khong_co_ho_so",
            "Không có hồ sơ nào chuyển được (hồ sơ lỗi / cần kiểm mã ở lại; hồ sơ vừa nhận ảnh trong 2 phút chờ lượt sau).",
        ));
    }
    let mut cac_viec = Vec::new();
    for (thon, ds) in &theo_thon {
        let v = match xep_viec_ocr(g, id, thon, ds).await? {
            Ok(v) => v,
            Err(tl) => return Ok(tl),
        };
        for (ho_so_id, _, tep) in ds {
            let chuyen_json = json!({
                "luc": (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7)).format("%Y-%m-%dT%H:%M:%S+07:00").to_string(),
                "ly_do": "",
                "tep": tep.iter().map(|t| json!({ "ten": t.ten, "sha256": t.sha256, "so_trang": t.so_trang })).collect::<Vec<_>>(),
                "viec_id": v.id,
            });
            sqlx::query("UPDATE tn_ho_so SET chuyen = $2::jsonb WHERE id = $1")
                .bind(ho_so_id)
                .bind(serde_json::to_string(&chuyen_json).map_err(|_| Loi::Nhuong("không viết được JSON"))?)
                .execute(&mut *g.kn)
                .await?;
        }
        cac_viec.push(ViecRa {
            id: v.id,
            thon: thon.clone(),
            so_ho_so: ds.len(),
        });
    }
    g.tra_lap(&lap, StatusCode::OK, &Ra { ket_qua, viec: cac_viec }).await
}

/// `YYYY-MM-DD` → `DD/MM/YYYY` (câu trùng mã của `_da_co_ma`).
fn ngay_dd_mm_yyyy(ngay: &str) -> String {
    match ngay.as_bytes() {
        [y1, y2, y3, y4, b'-', m1, m2, b'-', d1, d2] => {
            format!(
                "{}{}/{}{}/{}{}{}{}",
                *d1 as char, *d2 as char, *m1 as char, *m2 as char, *y1 as char, *y2 as char, *y3 as char, *y4 as char
            )
        }
        _ => ngay.to_string(),
    }
}

/// `tiep_nhan._da_co_ma`: {khóa mã: câu} của mã đã có ở địa bàn — hồ sơ của các phiên OCR + hồ sơ tiếp nhận đã chuyển.
async fn da_co_ma(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<HashMap<String, String>> {
    let mut ra = HashMap::new();
    for r in sqlx::query("SELECT h.ma, p.ma AS phien FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id WHERE p.dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await?
    {
        let (ma, phien): (String, String) = (r.try_get("ma")?, r.try_get("phien")?);
        ra.entry(loi::ma::khoa_ma_ho_so(&ma))
            .or_insert_with(|| format!("Mã {ma} đã OCR ở phiên {phien} — hồ sơ chụp trùng hoặc đọc sai mã"));
    }
    for r in sqlx::query(
        "SELECT khoa_ma, to_char(ngay, 'DD/MM/YYYY') AS ngay FROM tn_ho_so
          WHERE dia_ban_id = $1 AND trang_thai = 'da_chuyen' AND khoa_ma IS NOT NULL",
    )
    .bind(dia_ban_id)
    .fetch_all(&mut *kn)
    .await?
    {
        let (khoa, ngay): (String, String) = (r.try_get("khoa_ma")?, r.try_get("ngay")?);
        ra.entry(khoa)
            .or_insert_with(|| format!("Trùng mã với hồ sơ đã chuyển ngày {ngay}"));
    }
    Ok(ra)
}

/// sha256 của tệp từng trang (`tn_trang` không có trong `HoSo.trang` của tuyến đọc): {id trang: sha256}.
async fn sha_cac_trang(kn: &mut PgConnection, cac: &[HoSo]) -> Kq<HashMap<i64, Option<String>>> {
    let ids: Vec<i64> = cac.iter().flat_map(|h| h.trang.iter().map(|t| t.id)).collect();
    let mut ra = HashMap::new();
    if ids.is_empty() {
        return Ok(ra);
    }
    for r in sqlx::query("SELECT t.id, p.sha256 FROM tn_trang t LEFT JOIN tep p ON p.id = t.tep_id WHERE t.id = ANY($1)")
        .bind(&ids)
        .fetch_all(&mut *kn)
        .await?
    {
        ra.insert(r.try_get("id")?, r.try_get("sha256")?);
    }
    Ok(ra)
}

/// `tiep_nhan.khoa_ocr`: khóa trùng của việc OCR một phiên — 'ocr:<mã phiên>' (như lệnh "OCR mới" của máy thợ);
/// tên thôn không dùng được làm mã phiên → None (không khóa).
fn khoa_ocr(thon: &str) -> Option<String> {
    cau_hinh::phien::phien_ocr_cua(thon).ok().map(|ma| format!("ocr:{ma}"))
}

/// `tiep_nhan._viec_mo`: việc OCR đang mở của phiên — cả các lô khi phiên chia cho nhiều máy thợ
/// (khóa '<khoa>#<lô>'); đang chạy trước. `khoa_hang`: khóa hàng việc (FOR UPDATE).
async fn viec_mo(kn: &mut PgConnection, dia_ban_id: i64, khoa: &str, khoa_hang: bool) -> Kq<Option<(i64, String, J)>> {
    // Hai câu SQL tĩnh (sqlx từ chối chuỗi động): chỉ khác `FOR UPDATE`.
    let r = if khoa_hang {
        sqlx::query(
            "SELECT id, trang_thai, tham_so FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam')
              AND (khoa_trung = $2 OR position($2 || '#' in khoa_trung) = 1)
             ORDER BY trang_thai DESC, id LIMIT 1 FOR UPDATE",
        )
        .bind(dia_ban_id)
        .bind(khoa)
        .fetch_optional(&mut *kn)
        .await?
    } else {
        sqlx::query(
            "SELECT id, trang_thai, tham_so FROM viec WHERE dia_ban_id = $1 AND trang_thai IN ('cho', 'dang_lam')
              AND (khoa_trung = $2 OR position($2 || '#' in khoa_trung) = 1)
             ORDER BY trang_thai DESC, id LIMIT 1",
        )
        .bind(dia_ban_id)
        .bind(khoa)
        .fetch_optional(&mut *kn)
        .await?
    };
    match r {
        None => Ok(None),
        Some(r) => Ok(Some((r.try_get("id")?, r.try_get("trang_thai")?, J::cot(json(&r, "tham_so")?)?))),
    }
}

/// `tiep_nhan._gop_duoc`: việc OCR đang mở mà lần chuyển này gộp thêm hồ sơ vào được — còn chờ (chưa máy thợ
/// nào nhận) và là việc tiếp nhận / nhập đơn cùng loại.
fn gop_duoc(trang_thai: &str, ts: &J) -> bool {
    trang_thai == "cho" && !ts.lay("don_vi").dung() && ts.lay("loai_ho_so").chu() == Some("gcn") && matches!(ts.lay("ho_so"), J::Ds(_))
}

/// `tiep_nhan.kiem_dang_ocr`: gọi TRƯỚC khi đổi gì — thôn nào đang chạy OCR (hay có việc OCR khác đang chờ)
/// thì không chuyển: 409 `dang_ocr`.
async fn kiem_dang_ocr(g: &mut Ghi<'_>, dia_ban_id: i64, cac_thon: Vec<&str>) -> Kq<()> {
    let mut thon: Vec<&str> = cac_thon;
    thon.sort_unstable();
    thon.dedup();
    let mut ban = Vec::new();
    for t in thon {
        let Some(khoa) = khoa_ocr(t) else { continue };
        if let Some((_, tt, ts)) = viec_mo(&mut *g.kn, dia_ban_id, &khoa, false).await?
            && !gop_duoc(&tt, &ts)
        {
            ban.push(t.to_string());
        }
    }
    if ban.is_empty() {
        return Ok(());
    }
    let cap = cap_xa(&mut *g.kn, dia_ban_id).await?.2;
    let cau = format!(
        "{} {} đang chạy OCR (hoặc đã có việc OCR khác chờ chạy) — chờ xong rồi chuyển.",
        loi::thon::chu_thon_dau(cap),
        ban.join(", ")
    );
    Err(api(StatusCode::CONFLICT, "dang_ocr", &cau, Some(("thon", json!(ban)))))
}

/// `tiep_nhan.xep_viec_ocr`: một việc OCR cho các hồ sơ vừa chuyển của một thôn. Phiên đã có việc còn chờ
/// → gộp hồ sơ vào việc đó; việc đó vừa được máy thợ nhận → 409 `dang_ocr` (cả lượt chuyển hủy).
async fn xep_viec_ocr(g: &mut Ghi<'_>, dia_ban_id: i64, thon: &str, ds: &[(i64, String, Vec<TepChuyen>)]) -> Kq<Result<Viec, TraLoi>> {
    let ho_so: Vec<serde_json::Value> = ds
        .iter()
        .map(|(id, ma, tep)| {
            json!({ "id": id, "ma": ma, "tep": tep.iter().map(|t| json!({ "ten": t.ten, "sha256": t.sha256 })).collect::<Vec<_>>() })
        })
        .collect();
    let khoa = khoa_ocr(thon);
    if let Some(k) = &khoa
        && let Some((id, tt, ts)) = viec_mo(&mut *g.kn, dia_ban_id, k, true).await?
    {
        if !gop_duoc(&tt, &ts) {
            let cap = cap_xa(&mut *g.kn, dia_ban_id).await?.2;
            let cau = format!(
                "{} {thon} vừa bắt đầu chạy OCR — chờ xong rồi chuyển.",
                loi::thon::chu_thon_dau(cap)
            );
            return Err(api(StatusCode::CONFLICT, "dang_ocr", &cau, Some(("thon", json!([thon])))));
        }
        let mut cu: Vec<serde_json::Value> = match ts.lay("ho_so") {
            J::Ds(ds) => ds
                .iter()
                .map(|v| serde_json::to_value(v).map_err(|_| Loi::Nhuong("không viết được JSON")))
                .collect::<Result<_, _>>()?,
            _ => Vec::new(),
        };
        let co: HashSet<i64> = cu.iter().filter_map(|v| v.get("id").and_then(serde_json::Value::as_i64)).collect();
        cu.extend(
            ho_so
                .iter()
                .filter(|v| v.get("id").and_then(serde_json::Value::as_i64).is_none_or(|i| !co.contains(&i)))
                .cloned(),
        );
        let mut ts_moi = serde_json::Map::new();
        if let J::Dict(ds) = &ts {
            for (k, v) in ds {
                ts_moi.insert(k.clone(), serde_json::to_value(v).map_err(|_| Loi::Nhuong("không viết được JSON"))?);
            }
        }
        ts_moi.insert("ho_so".into(), serde_json::Value::Array(cu));
        sqlx::query("UPDATE viec SET tham_so = $2::jsonb WHERE id = $1")
            .bind(id)
            .bind(serde_json::to_string(&ts_moi).map_err(|_| Loi::Nhuong("không viết được JSON"))?)
            .execute(&mut *g.kn)
            .await?;
        return Ok(Ok(phat_viec(g, id, "sua").await?));
    }
    let tham_so = serde_json::to_string(&json!({
        "nguon": "tiep_nhan", "loai_ho_so": "gcn", "thon": thon, "ho_so": ho_so,
    }))
    .map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    them_viec(g, dia_ban_id, "ocr", &tham_so, None, khoa.as_deref()).await
}

// ------------------------------------------------------------------------------------------------------------ dựng PDF

/// `tiep_nhan.dung_pdf`: ghép `"<Mã> - GCN.pdf"`, `"<Mã> - GT.pdf"` (ảnh đã xoay) vào kho tệp
/// → [{ten, sha256, so_trang}]. Loại nào không có trang thì bỏ qua. Như bản Python: chỉ nhập kho
/// (`kho.nhap`) + ghi dòng `tep` (`tep_id`) — không ghi bảng nào khác (bản cũ từng INSERT vào
/// `tn_chuyen`, bảng không tồn tại, làm cả tuyến nhường Python mỗi khi dựng PDF).
async fn dung_pdf(
    g: &mut Ghi<'_>,
    goc_kho: &Path,
    h: &HoSo,
    ma: &str,
    sha_trang: &HashMap<i64, Option<String>>,
) -> Result<Vec<TepChuyen>, DungLoi> {
    let mut ra = Vec::new();
    for loai in ["GCN", "GT"] {
        let cac: Vec<&Trang> = h.trang.iter().filter(|t| t.loai == loai).collect();
        if cac.is_empty() {
            continue;
        }
        let mut trang = Vec::with_capacity(cac.len());
        for t in cac {
            let (jpeg, rong, cao) = jpeg_trang(goc_kho, t, sha_trang.get(&t.id).and_then(|v| v.as_ref()))?;
            trang.push((jpeg, rong, cao));
        }
        let pdf = ghep_pdf::ghep(&format!("_{loai}"), &trang)?;
        let sha = bam_hex(&pdf);
        let co = i64::try_from(pdf.len()).map_err(|_| Loi::Nhuong("cỡ tệp"))?;
        nhan_kho(goc_kho, &sha, Bytes::from(pdf))
            .await
            .map_err(|_| DungLoi::KhongDungDuoc)?;
        tep_id(g, &sha, co).await?;
        ra.push(TepChuyen {
            ten: format!("{ma} - {loai}.pdf"),
            sha256: sha,
            so_trang: trang.len(),
        });
    }
    Ok(ra)
}

/// `tiep_nhan.tep_id`: giữ tới commit rồi thêm / lấy id của tệp trong bảng `tep`.
async fn tep_id(g: &mut Ghi<'_>, sha: &str, co: i64) -> Kq<i64> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::viec_nen::khoa_chung::so(&["tep", sha]))
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    let tep_id: i64 = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_one(&mut *g.kn)
        .await?;
    Ok(tep_id)
}

/// JPEG của một trang như trang hiện ra (`tiep_nhan.jpeg_trang`, `canh=None`, `nan=True`): nắn theo `goc`,
/// trang GT ra hình tấm thẻ thì làm rõ, rồi xoay theo `xoay`. Không biến đổi gì thì trả nguyên byte trong kho.
fn jpeg_trang(goc_kho: &Path, t: &Trang, sha: Option<&String>) -> Result<(Vec<u8>, u32, u32), DungLoi> {
    let sha = sha.ok_or(DungLoi::KhongDungDuoc)?;
    let mut f = mo_kho(goc_kho, sha).map_err(|_| DungLoi::KhongDungDuoc)?;
    let mut du_lieu = Vec::new();
    f.read_to_end(&mut du_lieu).map_err(|_| DungLoi::KhongDungDuoc)?;
    let mut goc = doc_goc(t)?;
    if t.loai == "GT"
        && (goc.is_some() || la_the(t.rong, t.cao))
        && let Some(the) = the_lam_ro(goc_kho, sha, &du_lieu, goc.as_ref(), t.goc.as_deref())
    {
        du_lieu = the;
        goc = None;
    }
    if t.xoay == 0 && goc.is_none() {
        let (rong, cao) = jpeg_kich_thuoc(&du_lieu)?;
        return Ok((du_lieu, rong, cao));
    }
    let mut im = anh::pil::mo(&du_lieu).map_err(|_| DungLoi::KhongDungDuoc)?;
    if let Some(g) = &goc {
        im = anh::nan(&im, g).ok_or(DungLoi::Nhuong(Loi::Nhuong("nắn trang hỏng")))?;
    }
    if t.xoay != 0 {
        im = xoay_im(im, t.xoay);
    }
    let (rong, cao) = (
        u32::try_from(im.w).map_err(|_| DungLoi::KhongDungDuoc)?,
        u32::try_from(im.h).map_err(|_| DungLoi::KhongDungDuoc)?,
    );
    Ok((ma_jpeg(&im)?, rong, cao))
}

/// Góc nắn đã lưu của trang (`t.goc`, khung ảnh gốc) → 4 điểm 0–1 cho `anh::nan`. Không có góc → None.
/// JSON null / [] / {} / false / 0 / "" cũng là "không nắn": CSDL lưu Python None thành JSON null
/// (không phải SQL NULL — SQLAlchemy + psycopg3 ghi `null` vào cột JSONB), và bản Python coi mọi giá
/// trị falsy là không nắn (`if goc:`); `goc_hien` cũng bỏ qua dạng này. Chỉ nhường Python khi có giá
/// trị thật mà sai hình (không phải danh sách 4 điểm [x, y]).
fn doc_goc(t: &Trang) -> Result<Option<anh::Tu>, DungLoi> {
    let Some(goc) = t.goc.as_deref() else { return Ok(None) };
    let j = J::doc(goc.get()).map_err(|_| DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")))?;
    if !j.dung() {
        return Ok(None);
    }
    let J::Ds(ds) = &j else {
        return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")));
    };
    if ds.len() != 4 {
        return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")));
    }
    let mut ra = [[0.0; 2]; 4];
    for (o, p) in ra.iter_mut().zip(ds) {
        let J::Ds(xy) = p else {
            return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")));
        };
        if xy.len() != 2 {
            return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")));
        }
        for (v, c) in o.iter_mut().zip(xy) {
            *v = match c {
                J::So(s) => crate::json_py::thuc(s).map_err(|_| DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")))?,
                _ => return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ"))),
            };
        }
    }
    if !ra.iter().flatten().all(|v| v.is_finite()) {
        return Err(DungLoi::Nhuong(Loi::Nhuong("góc nắn dạng lạ")));
    }
    Ok(Some(ra))
}

/// Xoay ảnh theo `xoay` độ theo chiều kim đồng hồ (PIL `im.rotate(-xoay, expand=True)`).
/// Góc khác 90/180/270 (không thể có — model chỉ cho 4 giá trị) thì giữ nguyên ảnh.
// `expect` ở dưới an toàn: cỡ ảnh đã kiểm (`d.len() == w*h*3`) ngay trước đó.
#[allow(clippy::expect_used)]
fn xoay_im(im: anh::M8, xoay: i32) -> anh::M8 {
    use image::imageops::{rotate90, rotate180, rotate270};
    let anh::M8 { w, h, c: _, d } = im;
    if !matches!(xoay, 90 | 180 | 270) {
        return anh::M8 { w, h, c: 3, d };
    }
    let (Ok(w32), Ok(h32)) = (u32::try_from(w), u32::try_from(h)) else {
        return anh::M8 { w, h, c: 3, d };
    };
    if d.len() != w32 as usize * h32 as usize * 3 {
        return anh::M8 { w, h, c: 3, d };
    }
    let anh = image::RgbImage::from_raw(w32, h32, d).expect("đã kiểm cỡ ảnh");
    let ra = match xoay {
        90 => rotate90(&anh),
        180 => rotate180(&anh),
        _ => rotate270(&anh),
    };
    anh::M8 {
        w: usize::try_from(ra.width()).unwrap_or(0),
        h: usize::try_from(ra.height()).unwrap_or(0),
        c: 3,
        d: ra.into_raw(),
    }
}

/// Mã hóa ảnh RGB thành JPEG quality 92 (như `jpeg_trang` khi không thu nhỏ).
fn ma_jpeg(im: &anh::M8) -> Result<Vec<u8>, DungLoi> {
    use image::{ExtendedColorType, ImageEncoder, codecs::jpeg::JpegEncoder};
    let mut buf = Vec::new();
    JpegEncoder::new_with_quality(&mut buf, CHAT_LUONG_JPEG)
        .write_image(
            &im.d,
            u32::try_from(im.w).map_err(|_| DungLoi::KhongDungDuoc)?,
            u32::try_from(im.h).map_err(|_| DungLoi::KhongDungDuoc)?,
            ExtendedColorType::Rgb8,
        )
        .map_err(|_| DungLoi::KhongDungDuoc)?;
    Ok(buf)
}

/// Rộng × cao của ảnh JPEG (chỉ đọc phần đầu, không giải nén hết).
fn jpeg_kich_thuoc(du_lieu: &[u8]) -> Result<(u32, u32), DungLoi> {
    use image::{ImageDecoder, ImageReader};
    let doc = ImageReader::new(Cursor::new(du_lieu))
        .with_guessed_format()
        .map_err(|_| DungLoi::KhongDungDuoc)?
        .into_decoder()
        .map_err(|_| DungLoi::KhongDungDuoc)?;
    Ok(doc.dimensions())
}

/// `tiep_nhan._the_lam_ro`: bytes JPEG tấm thẻ đã nắn + làm rõ (đọc bản đã làm sẵn, chưa có thì làm và ghi
/// lại) hoặc None khi ảnh không ra hình thẻ / lỗi — khi đó trang dùng ảnh gốc, giữ nguyên góc.
/// `goc_tho` là JSON góc đã lưu (khóa cache = sha256 của `json.dumps(goc)` như bản Python — giữ nguyên text).
fn the_lam_ro(goc_kho: &Path, sha: &str, du_lieu: &[u8], goc: Option<&anh::Tu>, goc_tho: Option<&RawValue>) -> Option<Vec<u8>> {
    let p = duong_lam_ro(goc_kho, sha, goc_tho)?;
    if p.is_file() {
        return std::fs::read(&p).ok();
    }
    let bgr = the_bgr(du_lieu, goc)?;
    ghi_lam_ro(goc_kho, sha, goc_tho, &bgr)
}

/// `tiep_nhan._duong_lam_ro`: bản làm rõ của ảnh `sha` nắn theo `goc` — mỗi bộ góc một tệp.
/// Khóa = 12 ký tự đầu sha256 của `json.dumps(goc)` (như `tep::tiep_nhan::anh_trang`); góc có chữ ngoài
/// ASCII thì không có đường cache (bản Python cũng không tính được khóa đó).
fn duong_lam_ro(goc_kho: &Path, sha: &str, goc_tho: Option<&RawValue>) -> Option<std::path::PathBuf> {
    let khoa = match goc_tho {
        Some(g) => {
            let j = J::doc(g.get()).ok()?;
            // JSON null (Python None lưu thành `null` trong JSONB) → khóa 'nguyen' như bản Python
            // (`k = sha256(json.dumps(goc))[:12] if goc else 'nguyen'`); goc falsy thì không nắn.
            if !j.dung() {
                "nguyen".to_string()
            } else {
                let chu = j.dumps().ok()?;
                if !chu.is_ascii() {
                    return None;
                }
                bam_hex(chu.as_bytes()).get(..12).unwrap_or_default().to_string()
            }
        }
        None => "nguyen".to_string(),
    };
    Some(goc_kho.join(THU_MUC_LAM_RO).join(&sha[..2]).join(format!("{sha}_{khoa}.jpg")))
}

/// `tiep_nhan._the_bgr`: ảnh trang (nắn theo góc nếu có) → mảng BGR khi ra tỉ lệ tấm thẻ, không thì None.
/// Có góc mà ảnh nắn lệch tỉ lệ thẻ dưới 25% thì co về đúng tỉ lệ thẻ, giữ cạnh dài.
fn the_bgr(du_lieu: &[u8], goc: Option<&anh::Tu>) -> Option<anh::M8> {
    let mut im = anh::pil::mo(du_lieu).ok()?;
    if let Some(g) = goc {
        im = anh::nan(&im, g)?;
        let (w, h) = (im.w, im.h);
        if !la_the(i32::try_from(w).ok()?, i32::try_from(h).ok()?)
            && (w.max(h) as f64 / w.min(h) as f64 / TI_LE_THE - 1.0).abs() < LECH_THE_GOC
        {
            let (rw, rh) = if w >= h {
                (w, (w as f64 * 54.0 / 85.6).round() as usize)
            } else {
                ((h as f64 * 54.0 / 85.6).round() as usize, h)
            };
            im = anh::pil::resize(&im, rw, rh, anh::pil::Loc::Lanczos);
        }
    }
    if !la_the(i32::try_from(im.w).ok()?, i32::try_from(im.h).ok()?) {
        return None;
    }
    Some(anh::pil::dao_kenh(im))
}

/// `tiep_nhan._ghi_lam_ro`: làm rõ tấm thẻ như CCCD của đơn → ghi vào cache (tên tạm rồi đổi tên) → bytes JPEG.
fn ghi_lam_ro(goc_kho: &Path, sha: &str, goc_tho: Option<&RawValue>, bgr: &anh::M8) -> Option<Vec<u8>> {
    let ro = anh::lam_ro_the(bgr);
    let rgb = anh::pil::dao_kenh(ro);
    let jpeg = ma_jpeg(&rgb).ok()?;
    let dich = duong_lam_ro(goc_kho, sha, goc_tho)?;
    std::fs::create_dir_all(dich.parent()?).ok()?;
    let tam = dich.with_file_name(format!(
        "tmp{}.tam",
        super::ngau_nhien::<6>()
            .ok()?
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>()
    ));
    {
        use std::io::Write;
        let mut mo = std::fs::OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        mo.open(&tam).and_then(|mut f| f.write_all(&jpeg)).ok()?;
    }
    std::fs::rename(&tam, &dich).ok()?;
    Some(jpeg)
}

#[cfg(test)]
mod test {
    use super::*;

    fn trang_mau() -> Trang {
        Trang {
            id: 1,
            loai: "GCN".into(),
            stt: 1,
            rong: 100,
            cao: 50,
            xoay: 0,
            goc: None,
            goc_hien: None,
            canh_bao: Vec::new(),
        }
    }

    #[test]
    fn ngay_dd_mm_yyyy_dung() {
        assert_eq!(ngay_dd_mm_yyyy("2026-12-09"), "09/12/2026");
        assert_eq!(ngay_dd_mm_yyyy("x"), "x");
    }

    #[test]
    fn doc_goc_dung_va_sai() {
        let mut t = trang_mau();
        t.goc = Some(RawValue::from_string("[[0.1, 0.2], [0.9, 0.2], [0.9, 0.8], [0.1, 0.8]]".to_string()).unwrap());
        assert_eq!(doc_goc(&t).unwrap(), Some([[0.1, 0.2], [0.9, 0.2], [0.9, 0.8], [0.1, 0.8]]));
        t.goc = Some(RawValue::from_string("[[0.1, 0.2]]".to_string()).unwrap());
        assert!(doc_goc(&t).is_err());
        // CSDL lưu Python None thành JSON null (không phải SQL NULL): vẫn là "không nắn", không nhường.
        // [] / {} cũng falsy như bản Python (`if goc:`) và như `goc_hien`.
        for goc in ["null", "[]", "{}", "false", "0", "\"\""] {
            t.goc = Some(RawValue::from_string(goc.to_string()).unwrap());
            assert_eq!(doc_goc(&t).unwrap(), None, "goc falsy {goc} phải là không nắn");
        }
        t.goc = None;
        assert_eq!(doc_goc(&t).unwrap(), None);
    }

    #[test]
    fn khoa_cache_gt_trung_python() {
        // sha256(json.dumps([[0.1, 0.2], [0.9, 0.2], [0.9, 0.8], [0.1, 0.8]]))[:12] = dc5f313e55ca (tính bằng Python).
        let goc = RawValue::from_string("[[0.1, 0.2], [0.9, 0.2], [0.9, 0.8], [0.1, 0.8]]".to_string()).unwrap();
        let p = duong_lam_ro(Path::new("/kho"), &"a".repeat(64), Some(&goc)).unwrap();
        assert_eq!(
            p.file_name().unwrap().to_str().unwrap(),
            format!("{}_{}.jpg", "a".repeat(64), "dc5f313e55ca")
        );
        let p = duong_lam_ro(Path::new("/kho"), &"a".repeat(64), None).unwrap();
        assert!(p.to_str().unwrap().ends_with("_nguyen.jpg"));
        // JSON null (Python None lưu thành `null`) → khóa 'nguyen' như bản Python, không phải sha256("null").
        let goc_null = RawValue::from_string("null".to_string()).unwrap();
        let p = duong_lam_ro(Path::new("/kho"), &"a".repeat(64), Some(&goc_null)).unwrap();
        assert!(p.to_str().unwrap().ends_with("_nguyen.jpg"));
    }

    #[test]
    fn xoay_bon_lan_ve_ban_dau() {
        let im = anh::M8 {
            w: 4,
            h: 2,
            c: 3,
            d: (0..24).collect(),
        };
        let r1 = xoay_im(im.clone(), 90);
        assert_eq!((r1.w, r1.h), (2, 4));
        let r2 = xoay_im(r1, 90);
        let r3 = xoay_im(r2, 90);
        let r4 = xoay_im(r3, 90);
        assert_eq!((r4.w, r4.h), (4, 2));
        assert_eq!(r4.d, im.d);
        assert_eq!(xoay_im(im.clone(), 180).d, xoay_im(xoay_im(im.clone(), 90), 90).d);
    }

    #[test]
    fn ma_jpeg_doc_lai_dung_co() {
        let im = anh::M8 {
            w: 32,
            h: 16,
            c: 3,
            d: vec![128; 32 * 16 * 3],
        };
        let jpeg = ma_jpeg(&im).unwrap();
        assert_eq!(jpeg_kich_thuoc(&jpeg).unwrap(), (32, 16));
        assert!(jpeg_kich_thuoc(b"khong phai jpeg").is_err());
    }

    #[test]
    fn gop_duoc_chi_viec_cho_cung_loai() {
        let ts = J::doc(r#"{"loai_ho_so": "gcn", "ho_so": []}"#).unwrap();
        assert!(gop_duoc("cho", &ts));
        assert!(!gop_duoc("dang_lam", &ts));
        let ts = J::doc(r#"{"loai_ho_so": "gcn", "ho_so": [], "don_vi": "X"}"#).unwrap();
        assert!(!gop_duoc("cho", &ts));
        let ts = J::doc(r#"{"loai_ho_so": "ddk", "ho_so": []}"#).unwrap();
        assert!(!gop_duoc("cho", &ts));
    }
}
