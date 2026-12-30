//! POST /api/v1/tho/viec/{id}/anh-xong cho việc `anh_don` (thân có `don_id` — tho_anh.rs chuyển sang đây; tuyến CHỈ có bản Rust, GĐ5 F
//! 02/12/2026): máy thợ đang giữ việc làm rõ / đọc chữ in một mặt thẻ của đơn đang mở (xếp ở POST nhap-don/anh — nhap_don_anh.rs) báo kết
//! quả trong MỘT giao dịch:
//!
//! - thẻ đã làm rõ / xoay đúng chiều `sha_moi` (tải lên kho tệp trước bằng PUT /nhap/tep/{sha256}) cỡ `rong` × `cao`, kết quả đọc thẻ
//!   `cccd` (khi việc có `doc_chu` — QR đọc lại trên thẻ đã làm rõ, không thì chữ in: {so, ho_ten, ngay_sinh, nguon});
//! - ĐIỀU KIỆN GHI: đơn còn mở, ảnh gốc của mặt đó vẫn là `sha_goc`, `ket_qua` của mặt đó là của lượt xếp việc (cùng `sha_goc`), mục ảnh
//!   trong phiên còn `cho` (chưa bị bản Python xử lý lại / gỡ). Sai một điều kiện → không đổi gì, việc VẪN xong với `ket_qua.ap = false` +
//!   lý do. Kết quả đọc thẻ chỉ ghi khi phiên CHƯA có kết quả QR (QR chính xác tuyệt đối — `doc_cccd`);
//! - ghi được: thẻ vào phiên (bỏ `cho`, giữ lời hướng dẫn chụp lại), `ket_qua.cccd` của đơn, `don_mo._touch_open_form` (sự kiện `sua` — trang hỏi lại
//!   phiên thấy rev mới), nhật ký `anh_may_tho` đối tượng `don_mo` (không số / họ tên CCCD); rồi việc xong + sự kiện `viec`.
//!
//! Gửi lại cùng Idempotency-Key → phản hồi đã lưu. Thẻ nêu trong thân phải có trong kho tệp (409 `thieu_tep`).

use hyper::StatusCode;
use serde::Serialize;
use serde_json::Value;
use sqlx::Row;

use super::nhap::{dict_tuy, kho_co, kho_co_byte, loi_thieu, sai};
use super::nhap_don_anh::{self as nda, MucAnh};
use super::nhap_don_phien as ph;
use super::than::{Chu, Than, mau};
use super::viec::{Giu, dang_giu, phat_viec};
use super::{Ghi, NhatKy, TraLoi, don_mo, kho, tho_cay};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(SHA, r"^[0-9a-f]{64}$");
mau!(LOAI, r"^(truoc|sau)$");

const CHU_SHA: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&SHA),
};
const CHU_LOAI: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&LOAI),
};
const CANH_TOI_DA: i64 = 20_000;
/// Khóa của `cccd` máy thợ gửi (routers/don_dkdd.ID_CARD_FIELDS), mỗi giá trị chữ ≤ 300 ký tự; `nguon` 'qr' / 'ocr'.
const O_THE: [&str; 6] = ["so", "ho_ten", "ngay_sinh", "gioi_tinh", "dia_chi", "nguon"];

/// `cccd` của thân: dict chỉ khóa O_THE, giá trị chữ ≤ 300 ký tự, `nguon` 'qr' / 'ocr' → dict của phiên (cj) hay None (không gửi); sai dạng → Err.
fn doc_cccd(v: Option<J>) -> Result<Option<cau_hinh::json::Tu>, ()> {
    let Some(v) = v else { return Ok(None) };
    let J::Tu(t) = v else { return Err(()) };
    let mut ra = cau_hinh::json::Tu::default();
    for (k, x) in &t {
        let J::Chu(s) = x else { return Err(()) };
        if !O_THE.contains(&&**k) || s.chars().count() > 300 || (&**k == "nguon" && !matches!(&**s, "qr" | "ocr")) {
            return Err(());
        }
        ra.dat(k, s.to_string());
    }
    if !matches!(ra.lay("nguon").and_then(cau_hinh::json::J::chu), Some("qr" | "ocr")) {
        return Err(());
    }
    Ok(Some(ra))
}

#[derive(Serialize)]
struct KetQua<'a> {
    ap: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    ly_do: Option<&'static str>,
    don_id: i64,
    loai: &'a str,
    sha_moi: &'a str,
    /// kết quả đọc thẻ đã ghi vào đơn
    doc_the: bool,
}

/// `ket_qua` của việc `anh_don` (đọc từ tham_so) phải khớp thân.
fn khop(ts: &[(Box<str>, J)], don_id: i64, loai: &str, sha_goc: &str) -> bool {
    let lay = |k: &str| ts.iter().find(|(x, _)| &**x == k).map(|(_, v)| v);
    lay("don_id") == Some(&J::So(don_id)) && lay("loai") == Some(&J::Chu(loai.into())) && lay("sha_goc") == Some(&J::Chu(sha_goc.into()))
}

/// POST /api/v1/tho/viec/{id}/anh-xong {lan_nhan, don_id, loai, sha_goc, sha_moi, rong, cao, cccd?} → việc (quyền quản trị; khóa thợ).
#[allow(clippy::too_many_lines)]
pub async fn anh_xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        viec_id: i64,
        loai: &'a str,
        sha_moi: &'a str,
        doc_the: bool,
    }
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", i64::MIN, i64::MAX);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let don_id = t.so("don_id", 1, i64::MAX);
    let don_id = t.bat_buoc("don_id", don_id);
    let loai = t.chu("loai", &CHU_LOAI);
    let loai = t.bat_buoc("loai", loai);
    let sha_goc = t.chu("sha_goc", &CHU_SHA);
    let sha_goc = t.bat_buoc("sha_goc", sha_goc);
    let sha_moi = t.chu("sha_moi", &CHU_SHA);
    let sha_moi = t.bat_buoc("sha_moi", sha_moi);
    let rong = t.so("rong", 1, CANH_TOI_DA);
    let rong = t.bat_buoc("rong", rong);
    let cao = t.so("cao", 1, CANH_TOI_DA);
    let cao = t.bat_buoc("cao", cao);
    let cccd = match doc_cccd(dict_tuy(&t, "cccd")?) {
        Ok(c) => c,
        Err(()) => {
            t.sai("cccd");
            None
        }
    };
    t.xong()?;
    let goc_kho = tho_cay::kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    sqlx::query("SELECT set_config('banin.nguon', 'tu_dong', true)")
        .execute(&mut *g.kn)
        .await?;
    if !kho_co(g, &goc_kho, &sha_moi) {
        return Err(loi_thieu("1 tệp kết quả chưa có trong kho tệp — tải tệp lên trước.", vec![sha_moi]));
    }
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    if v.loai != nda::LOAI_VIEC {
        return Err(sai("Việc này không báo xong bằng kết quả ảnh đơn.", "viec"));
    }
    let ts = match v.tham_so.as_deref().map(|x| bj::doc(x.get().as_bytes())).transpose()? {
        Some(J::Tu(ts)) => ts,
        _ => Vec::new(),
    };
    if !khop(&ts, don_id, &loai, &sha_goc) {
        return Err(sai("Đơn / mặt thẻ gửi lên không phải của việc này.", "don_id"));
    }
    // ---- điều kiện ghi: khóa hàng đơn (lượt gửi ảnh cùng đơn đi lần lượt)
    let r = sqlx::query(
        "SELECT dia_ban_id, dong_luc IS NOT NULL AS dong, anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 FOR UPDATE",
    )
    .bind(don_id)
    .fetch_optional(&mut *g.kn)
    .await?;
    let doc = |r: &sqlx::postgres::PgRow, c: &str| -> Kq<Value> {
        Ok(r.try_get::<Option<String>, _>(c)?
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null))
    };
    let sha_cua = |v: &Value| {
        v.get(&*loai)
            .and_then(|x| x.get("sha256"))
            .and_then(Value::as_str)
            .map(str::to_string)
    };
    let tm = ph::thu_muc(g, don_id)?;
    let mut muc_phien = None;
    let ly_do = match &r {
        None => Some("đơn đã bị xóa"),
        Some(r) if r.try_get::<bool, _>("dong")? => Some("đơn đã đóng"),
        Some(r) if sha_cua(&doc(r, "anh")?).as_deref() != Some(sha_goc.as_str()) => Some("ảnh của đơn đã bị thay"),
        Some(r) if sha_cua(doc(r, "ket_qua")?.get("anh").unwrap_or(&Value::Null)).as_deref() != Some(sha_goc.as_str()) => {
            Some("ảnh đã được xử lý lại")
        }
        Some(_) => match ph::doc_phien(&tm) {
            Ok(Some(p)) => {
                let a = ph::anh_phien(&p).ok().and_then(|a| ph::lay(a, &loai)).cloned();
                match a {
                    Some(J::Tu(a)) if ph::lay(&a, "cho").is_some_and(ph::dung) => {
                        muc_phien = Some((a, p));
                        None
                    }
                    _ => Some("ảnh trong phiên đã đổi"),
                }
            }
            _ => Some("phiên đơn không còn"),
        },
    };
    let mut doc_the = false;
    if let (None, Some((a, p)), Some(r)) = (ly_do, &muc_phien, &r) {
        let dia_ban_id: i64 = r.try_get("dia_ban_id")?;
        kho_co_byte(&goc_kho, &sha_moi)?;
        let byte = std::fs::read(kho::duong(&goc_kho, &sha_moi)?).map_err(|_| Loi::Nhuong("không đọc được thẻ trong kho tệp"))?;
        let canh_bao = match ph::lay(a, "canh_bao") {
            Some(J::Ds(d)) => d.iter().filter_map(|x| x.chu().map(str::to_string)).collect(),
            _ => Vec::new(),
        };
        // QR đã có thì giữ (chính xác tuyệt đối); chưa có thì ghi kết quả máy thợ đọc
        let co_qr = ph::lay(p, "cccd").and_then(|c| c.lay("nguon")) == Some(&J::Chu("qr".into()));
        let cccd_moi = cccd.filter(|_| !co_qr).map(cau_hinh::json::J::Tu);
        doc_the = cccd_moi.is_some();
        let m = MucAnh {
            byte: &byte,
            rong: u32::try_from(rong).map_err(|_| Loi::Nhuong("cỡ"))?,
            cao: u32::try_from(cao).map_err(|_| Loi::Nhuong("cỡ"))?,
            cat: true,
            canh_bao,
            cho: false,
        };
        let p = nda::ghi_phien(&tm, &loai, Some(&m), cccd_moi)?;
        let muc = doc(r, "ket_qua")?
            .get("anh")
            .and_then(|x| x.get(&*loai))
            .cloned()
            .unwrap_or(Value::Null);
        nda::ghi_ket_qua(g, don_id, &loai, muc, &p).await?;
        don_mo::sua(g, don_id, false).await?;
        let sau = Sau {
            viec_id: v.id,
            loai: &loai,
            sha_moi: &sha_moi,
            doc_the,
        };
        g.nhat_ky(NhatKy {
            hanh_dong: "anh_may_tho",
            doi_tuong: "don_mo",
            doi_tuong_id: Some(don_id.to_string()),
            truoc: None::<super::Rong>,
            sau: Some(&sau),
            dia_ban_id: Some(dia_ban_id),
        })
        .await?;
    }
    let kq = KetQua {
        ap: ly_do.is_none(),
        ly_do,
        don_id,
        loai: &loai,
        sha_moi: &sha_moi,
        doc_the,
    };
    let kq = serde_json::to_string(&kq).map_err(|_| Loi::Nhuong("kết quả không ghi ra JSON được"))?;
    sqlx::query(concat!(
        "UPDATE viec SET trang_thai = 'xong', tien_do = 100, xong_luc = now(), han_thue = NULL, ket_qua = $2::jsonb, ",
        "nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END",
        " WHERE id = $1"
    ))
    .bind(id)
    .bind(kq)
    .execute(&mut *g.kn)
    .await?;
    let v = phat_viec(g, id, "sua").await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}

/// Thân của anh-xong là của việc `anh_don` (có `don_id`).
pub fn la_don(t: &Than) -> bool {
    t.tho_gt("don_id").is_some()
}
