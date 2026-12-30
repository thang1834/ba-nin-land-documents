//! routers/don_mo.py — đơn đang mở trên trang Nhập đơn, điện thoại gửi ảnh CCCD / chữ ký vào. Từ 27/11/2026 người có quyền sửa ở địa bàn
//! sửa được đơn đang mở của nhau, Đóng chỉ người mở + quản trị viên (403 khong_du_quyen); mỗi lệnh ghi một dòng nhật ký (đối tượng don_mo,
//! không số / họ tên CCCD). Không Idempotency-Key, như bản Python. Ảnh gốc giữ nguyên byte trong kho tệp (máy chủ không xử lý ảnh — app
//! máy tính tải về xử lý).

use axum::body::Bytes;
use hyper::StatusCode;
use serde::Serialize;
use serde_json::json;
use sqlx::Row;
use sqlx::postgres::PgRow;
use sqlx::types::Json;

use super::than::{Co, Than};
use super::{Ghi, TraLoi, kho, nhieu_phan};
use crate::ban_web::bam_hex;
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, cam, khong_co};
use crate::tuyen::don::{CHON_MO_ID, json_mo};

const DOI_TUONG: &str = "don_mo";
pub(super) const LOAI: [&str; 3] = ["truoc", "sau", "chu_ky"];
/// routers/don_mo.MAX_IMAGE_BYTES
pub const ANH_TOI_DA: usize = 25 * 1024 * 1024;
const LA: Loi = Loi::Nhuong("đơn đang mở dạng lạ");

/// routers/don_mo.IMAGE_LABELS
fn ten_anh(loai: &str) -> &'static str {
    match loai {
        "truoc" => "Mặt trước CCCD",
        "sau" => "Mặt sau CCCD",
        _ => "Chữ ký",
    }
}

pub(super) fn tra_tho(status: StatusCode, than: Vec<u8>) -> TraLoi {
    TraLoi {
        status,
        than,
        phat_lai: false,
        huy: false,
        sau: None,
    }
}

/// Dòng đơn (CHON_MO_ID) + cột anh.
pub(super) struct Don {
    r: PgRow,
    anh: J,
}

impl Don {
    fn id(&self) -> Kq<i64> {
        Ok(self.r.try_get("id")?)
    }

    fn dia_ban_id(&self) -> Kq<i64> {
        Ok(self.r.try_get("dia_ban_id")?)
    }

    pub(super) fn json(&self, du: bool) -> Kq<Vec<u8>> {
        json_mo(&self.r, &self.anh, du)
    }
}

async fn doc_don(g: &mut Ghi<'_>, id: i64) -> Kq<Don> {
    let r = sqlx::query(CHON_MO_ID).bind(id).fetch_one(&mut *g.kn).await?;
    let anh = J::cot(json(&r, "anh")?)?;
    if !(anh.la_dict() || !anh.dung()) {
        return Err(LA);
    }
    Ok(Don { r, anh })
}

/// routers/don_mo._require_open_form(…, lock=True): đơn đang mở của ai cũng được, quyền sửa ở địa bàn của đơn.
pub(super) async fn cua(g: &mut Ghi<'_>, id: i64) -> Kq<Don> {
    let r = sqlx::query("SELECT dia_ban_id FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(r) = r else {
        return Err(khong_co("Không có đơn đang mở này."));
    };
    g.kiem_quyen(r.try_get("dia_ban_id")?, true).await?;
    doc_don(g, id).await
}

/// nhat_ky.ghi(…, DOI_TUONG, id, truoc, sau, dia_ban_id) với trước / sau dựng bằng json!.
async fn ghi_nk(g: &mut Ghi<'_>, viec: &str, id: i64, truoc: Option<serde_json::Value>, sau: Option<serde_json::Value>, db: i64) -> Kq<()> {
    let chu = |v: Option<serde_json::Value>| v.map(|v| v.to_string());
    g.nhat_ky_v(viec, DOI_TUONG, Some(id.to_string()), chu(truoc), chu(sau), Some(db))
        .await
}

/// routers/don_mo._require_still_open
fn con_mo(d: &Don) -> Kq<()> {
    if d.r.try_get::<bool, _>("dong")? {
        let cau = "Đơn này đã đóng trên máy tính — mở lại màn CCCD + chữ ký để lấy đơn đang mở.";
        return Err(api(StatusCode::CONFLICT, "da_dong", cau, None));
    }
    Ok(())
}

/// routers/don_mo._touch_open_form: rev + 1, sự kiện don_mo (mo_luc: lần mở lại).
pub(super) async fn sua(g: &mut Ghi<'_>, id: i64, mo_lai: bool) -> Kq<()> {
    #[derive(Serialize)]
    struct DuLieu {
        phien_ban: i32,
    }
    let r = sqlx::query(
        "UPDATE don_mo SET phien_ban = phien_ban + 1, sua_luc = now(), mo_luc = CASE WHEN $2 THEN now() ELSE mo_luc END
          WHERE id = $1 RETURNING dia_ban_id, phien_ban",
    )
    .bind(id)
    .bind(mo_lai)
    .fetch_one(&mut *g.kn)
    .await?;
    let du_lieu = DuLieu {
        phien_ban: r.try_get("phien_ban")?,
    };
    g.phat("sua", DOI_TUONG, id, r.try_get("dia_ban_id")?, &du_lieu).await
}

fn loai_duong(g: &Ghi<'_>) -> Kq<&'static str> {
    let ma = g.ma()?;
    LOAI.iter()
        .copied()
        .find(|l| *l == ma)
        .ok_or(Loi::Nhuong("loại ảnh lạ: FastAPI báo 422"))
}

/// POST /api/v1/dia-ban/{id}/don-mo {id?}: mở đơn mới, hoặc đặt lại đơn `id` (ở địa bàn này, chưa đóng) là đơn đang mở → trạng thái đầy đủ.
pub async fn mo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let don_id = match t.so("id", i64::MIN, i64::MAX) {
        Co::Gt(v) => Some(v),
        _ => None,
    };
    t.xong()?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await?;
    let don_id = mo_don(g, id, don_id).await?;
    Ok(tra_tho(StatusCode::OK, doc_don(g, don_id).await?.json(true)?))
}

/// dong_het_han: đơn chưa đóng không đổi gì trong 24 giờ là đơn bỏ dở (mọi người), không phát sự kiện. Chạy lại trong cùng giao dịch không
/// đổi thêm gì.
pub(super) async fn dong_het_han(g: &mut Ghi<'_>) -> Kq<()> {
    sqlx::query(
        "UPDATE don_mo SET dong_luc = now(), phien_ban = phien_ban + 1
          WHERE dong_luc IS NULL AND NOT (sua_luc > now() - interval '1 day')",
    )
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

/// Phần ghi của `mo` (sau khi kiểm địa bàn + quyền sửa): đóng đơn quá hạn, đặt lại đơn `don_id` (ở địa bàn này, chưa đóng) là đơn đang mở hoặc
/// mở đơn mới (sự kiện + nhật ký) → id đơn đang mở. Dùng chung với POST /dia-ban/{id}/nhap-don/phien (nhap_don_phien.rs — routers/nhap_don.mo_phien
/// gọi don_mo.mo).
pub(super) async fn mo_don(g: &mut Ghi<'_>, id: i64, don_id: Option<i64>) -> Kq<i64> {
    dong_het_han(g).await?;
    let cu: Option<i64> = match don_id {
        Some(d) => {
            sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL FOR UPDATE")
                .bind(d)
                .bind(id)
                .fetch_optional(&mut *g.kn)
                .await?
        }
        None => None,
    };
    let don_id = match cu {
        Some(d) => {
            sua(g, d, true).await?;
            ghi_nk(g, "mo_lai", d, None, None, id).await?;
            d
        }
        None => {
            let r = sqlx::query("INSERT INTO don_mo (dia_ban_id, nguoi_dung_id, thiet_bi_id) VALUES ($1, $2, $3) RETURNING id, phien_ban")
                .bind(id)
                .bind(g.ai.nguoi_id)
                .bind(g.ai.thiet_bi_id)
                .fetch_one(&mut *g.kn)
                .await?;
            let d: i64 = r.try_get("id")?;
            let pb: i32 = r.try_get("phien_ban")?;
            g.phat("them", DOI_TUONG, d, id, &json!({ "phien_ban": pb })).await?;
            ghi_nk(g, "them", d, None, None, id).await?;
            d
        }
    };
    Ok(don_id)
}

/// POST /api/v1/don-mo/{id}/anh — multipart `anh` (JPEG / PNG ≤ 25 MB), `loai` truoc | sau | chu_ky → khuôn gọn cho điện thoại.
pub async fn gui_anh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let goc = g
        .app
        .cau_hinh
        .kho_tep
        .clone()
        .ok_or(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503"))?;
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    let anh = nhieu_phan::mot(&cac, "anh")?
        .filter(|p| p.la_tep)
        .ok_or(Loi::Nhuong("thiếu tệp anh: FastAPI báo 422"))?;
    let loai = nhieu_phan::mot(&cac, "loai")?
        .filter(|p| !p.la_tep)
        .and_then(|p| LOAI.iter().copied().find(|l| l.as_bytes() == p.du_lieu))
        .ok_or(Loi::Nhuong("loai lạ: FastAPI báo 422"))?;
    // đơn (khóa hàng) + quyền sửa TRƯỚC khi xét ảnh (BM-11 — bản Python kiểm quyền rồi mới đọc thân)
    let d = cua(g, id).await?;
    let du_lieu = Bytes::copy_from_slice(anh.du_lieu);
    if du_lieu.len() > ANH_TOI_DA {
        return Err(Loi::Nhuong("ảnh quá 25 MB: bản Python trả 413"));
    }
    if !(du_lieu.starts_with(b"\xff\xd8\xff") || du_lieu.starts_with(b"\x89PNG\r\n\x1a\n")) {
        return Err(api(
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
            "anh_sai",
            "Chỉ nhận ảnh JPEG hoặc PNG.",
            Some(("truong", json!("anh"))),
        ));
    }
    let d = nhan_anh(g, &goc, d, loai, du_lieu).await?;
    Ok(tra_tho(StatusCode::OK, d.json(false)?))
}

/// routers/don_mo.nhan_anh: ghi ảnh gốc một loại vào đơn đang mở (đã khóa hàng) → đơn sau khi ghi, cột anh theo thứ tự của bản Python.
pub(super) async fn nhan_anh(g: &mut Ghi<'_>, goc: &std::path::Path, d: Don, loai: &str, du_lieu: Bytes) -> Kq<Don> {
    con_mo(&d)?;
    let id = d.id()?;
    let dia_ban_id = d.dia_ban_id()?;
    let sha = bam_hex(&du_lieu);
    let co = i64::try_from(du_lieu.len()).map_err(|_| LA)?;
    kho::nhan(goc, &sha, du_lieu).await?;
    // don_dkdd._record_upload (tiep_nhan.tep_id + tep_tai_len)
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(&sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    let tid: i64 = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(&sha)
        .fetch_one(&mut *g.kn)
        .await?;
    sqlx::query(
        "INSERT INTO tep_tai_len (dia_ban_id, tep_id, nguoi_dung_id) VALUES ($1, $2, $3) ON CONFLICT (dia_ban_id, tep_id) DO NOTHING",
    )
    .bind(dia_ban_id)
    .bind(tid)
    .bind(g.ai.nguoi_id)
    .execute(&mut *g.kn)
    .await?;
    // bản Python gọi tep_id lần nữa: INSERT … ON CONFLICT lần hai cũng tiêu một số của bộ đếm id — làm y vậy để id trùng
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(&sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    let luc: String = sqlx::query_scalar(concat!("SELECT ", crate::sql_gio_vn!("clock_timestamp()"), " || '+07:00'"))
        .fetch_one(&mut *g.kn)
        .await?;
    let moi = J::Dict(vec![
        ("tep_id".into(), J::So(tid.to_string())),
        ("sha256".into(), J::Chu(sha)),
        ("luc".into(), J::Chu(luc)),
    ]);
    // {**anh, loai: moi}: loại đã có giữ chỗ cũ, chưa có thì vào cuối
    let mut anh = match d.anh {
        J::Dict(ds) => ds,
        _ => Vec::new(),
    };
    match anh.iter_mut().find(|(k, _)| k == loai) {
        Some(x) => x.1 = moi,
        None => anh.push((loai.to_string(), moi)),
    }
    let anh = J::Dict(anh);
    sqlx::query("UPDATE don_mo SET anh = $2 WHERE id = $1")
        .bind(id)
        .bind(Json(&anh))
        .execute(&mut *g.kn)
        .await?;
    sua(g, id, false).await?;
    ghi_nk(g, "gui_anh", id, None, Some(json!({ "anh": ten_anh(loai) })), dia_ban_id).await?;
    let mut d = doc_don(g, id).await?;
    d.anh = anh;
    Ok(d)
}

/// DELETE /api/v1/don-mo/{id}/anh/{loai}
pub async fn xoa_anh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let loai = loai_duong(g)?;
    let d = cua(g, id).await?;
    con_mo(&d)?;
    if !d.anh.co(loai) {
        return Ok(tra_tho(StatusCode::OK, d.json(false)?));
    }
    let anh = J::Dict(d.anh.dict().iter().filter(|(k, _)| k != loai).cloned().collect());
    let kq = J::cot(json(&d.r, "ket_qua")?)?;
    let mut kq = kq.dict_hay_trong()?.to_vec();
    let cu_anh = kq.iter().find(|(k, _)| k == "anh").map_or(J::Trong, |(_, v)| v.clone());
    let con = J::Dict(cu_anh.dict_hay_trong()?.iter().filter(|(k, _)| k != loai).cloned().collect());
    match kq.iter_mut().find(|(k, _)| k == "anh") {
        Some(x) => x.1 = con,
        None => kq.push(("anh".into(), con)),
    }
    if loai == "truoc" {
        kq.retain(|(k, _)| k != "cccd");
    }
    sqlx::query("UPDATE don_mo SET anh = $2, ket_qua = $3 WHERE id = $1")
        .bind(id)
        .bind(Json(&anh))
        .bind(Json(&J::Dict(kq)))
        .execute(&mut *g.kn)
        .await?;
    sua(g, id, false).await?;
    ghi_nk(g, "xoa_anh", id, Some(json!({ "anh": ten_anh(loai) })), None, d.dia_ban_id()?).await?;
    Ok(tra_tho(StatusCode::OK, doc_don(g, id).await?.json(false)?))
}

/// Một mục `anh` của KetQuaVao (KetQuaAnh.model_dump: sha256, cat, canh_bao).
#[derive(Serialize)]
struct KetQuaAnh {
    sha256: String,
    cat: bool,
    canh_bao: Vec<String>,
}

/// Thân KetQuaVao, chỉ dạng chắc chắn hợp lệ với pydantic; khác → nhường (Python báo 422 theo cách của nó).
/// (các mục anh, cccd nếu gửi)
type KetQuaVao = (Vec<(String, KetQuaAnh)>, Option<Vec<(String, String)>>);

fn doc_ket_qua(than: &Than) -> Kq<KetQuaVao> {
    const SAI: Loi = Loi::Nhuong("kết quả dạng lạ: để pydantic kiểm");
    let chu = |v: &serde_json::Value| v.as_str().filter(|s| !s.contains('\0')).map(String::from);
    let mut anh = Vec::new();
    if let Some(v) = than.tho_gt("anh") {
        let v: serde_json::Value = serde_json::from_str(v.get()).map_err(|_| SAI)?;
        for (loai, x) in v.as_object().ok_or(SAI)? {
            if !LOAI.contains(&loai.as_str()) {
                return Err(SAI);
            }
            let x = x.as_object().ok_or(SAI)?;
            let sha256 = x.get("sha256").and_then(chu).ok_or(SAI)?;
            if sha256.len() != 64 || !sha256.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
                return Err(SAI);
            }
            let cat = match x.get("cat") {
                None => false,
                Some(c) => c.as_bool().ok_or(SAI)?,
            };
            let canh_bao = match x.get("canh_bao") {
                None => Vec::new(),
                Some(c) => c.as_array().ok_or(SAI)?.iter().map(|x| chu(x).ok_or(SAI)).collect::<Kq<Vec<_>>>()?,
            };
            if canh_bao.len() > 10 {
                return Err(SAI);
            }
            anh.push((loai.clone(), KetQuaAnh { sha256, cat, canh_bao }));
        }
    }
    let cccd = match than.tho_gt("cccd").map(|v| v.get()) {
        None | Some("null") => None,
        Some(v) => {
            let v: serde_json::Value = serde_json::from_str(v).map_err(|_| SAI)?;
            let mut ra = Vec::new();
            for (k, x) in v.as_object().ok_or(SAI)? {
                if !["so", "ho_ten", "nguon"].contains(&k.as_str()) {
                    return Err(SAI);
                }
                ra.push((k.clone(), chu(x).ok_or(SAI)?));
            }
            Some(ra)
        }
    };
    Ok((anh, cccd))
}

/// PUT /api/v1/don-mo/{id}/ket-qua {anh: {loại: {sha256, cat, canh_bao}}, cccd?}: kết quả app máy tính xử lý (bỏ mục của ảnh đã bị thay).
pub async fn ket_qua(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let t = g.than()?;
    let (moi, cccd) = doc_ket_qua(&t)?;
    t.xong()?;
    let d = cua(g, id).await?;
    // nhật ký: tên các ảnh đã xử lý theo thứ tự LOAI, có đọc được thẻ không — không số / họ tên CCCD
    let sau = json!({
        "anh": LOAI.iter().filter(|l| moi.iter().any(|(k, _)| k == *l)).map(|l| ten_anh(l)).collect::<Vec<_>>(),
        "doc_the": cccd.is_some(),
    });
    let kq = J::cot(json(&d.r, "ket_qua")?)?;
    let mut kq = kq.dict_hay_trong()?.to_vec();
    let mut anh = kq
        .iter()
        .find(|(k, _)| k == "anh")
        .map_or(Ok(Vec::new()), |(_, v)| v.dict_hay_trong().map(<[_]>::to_vec))?;
    for (loai, x) in moi {
        let goc = d.anh.lay(&loai);
        if !(goc.la_dict() || !goc.dung()) {
            return Err(LA);
        }
        if goc.lay("sha256").chu() == Some(x.sha256.as_str()) {
            let x = J::Dict(vec![
                ("sha256".into(), J::Chu(x.sha256)),
                ("cat".into(), J::Dung(x.cat)),
                ("canh_bao".into(), J::Ds(x.canh_bao.into_iter().map(J::Chu).collect())),
            ]);
            match anh.iter_mut().find(|(k, _)| *k == loai) {
                Some(o) => o.1 = x,
                None => anh.push((loai, x)),
            }
        }
    }
    let dat = |kq: &mut Vec<(String, J)>, k: &str, v: J| match kq.iter_mut().find(|(x, _)| x == k) {
        Some(o) => o.1 = v,
        None => kq.push((k.to_string(), v)),
    };
    dat(&mut kq, "anh", J::Dict(anh));
    if let Some(c) = cccd {
        dat(&mut kq, "cccd", J::Dict(c.into_iter().map(|(k, v)| (k, J::Chu(v))).collect()));
    }
    sqlx::query("UPDATE don_mo SET ket_qua = $2 WHERE id = $1")
        .bind(id)
        .bind(Json(&J::Dict(kq)))
        .execute(&mut *g.kn)
        .await?;
    sua(g, id, false).await?;
    ghi_nk(g, "ghi_ket_qua", id, None, Some(sau), d.dia_ban_id()?).await?;
    Ok(tra_tho(StatusCode::OK, doc_don(g, id).await?.json(true)?))
}

/// POST /api/v1/don-mo/{id}/dong → {ok: true}; chỉ người mở + quản trị viên.
pub async fn dong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let d = cua(g, id).await?;
    if !(g.ai.la_admin() || d.r.try_get::<i64, _>("nguoi_dung_id")? == g.ai.nguoi_id) {
        return Err(cam("Chỉ người mở đơn này hoặc quản trị viên mới đóng được."));
    }
    if !d.r.try_get::<bool, _>("dong")? {
        sqlx::query("UPDATE don_mo SET dong_luc = now() WHERE id = $1")
            .bind(id)
            .execute(&mut *g.kn)
            .await?;
        sua(g, id, false).await?;
        ghi_nk(g, "dong", id, None, None, d.dia_ban_id()?).await?;
    }
    Ok(tra_tho(StatusCode::OK, br#"{"ok":true}"#.to_vec()))
}
