//! POST /api/v1/tho/viec/{id}/anh-xong — tuyến CHỈ có bản Rust (bản Python không có; docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR
//! sang máy thợ*, khung GĐ A 01/12/2026): máy thợ đang giữ việc `anh_trang` (một trang Tiếp nhận — `tham_so.trang_id`) báo kết quả xử lý
//! ảnh trong MỘT giao dịch:
//!
//! - ảnh mới đã chuẩn hóa (`sha_moi`, tải lên kho tệp trước bằng PUT /dia-ban/{id}/tep/{sha256}) + cỡ `rong` × `cao`, góc 4 điểm `goc`
//!   (0–1 theo ảnh), số độ xoay `xoay`; `lam_ro_sha` / `anh_hien_sha` (bản làm rõ / ảnh hiện máy thợ dựng — GĐ B / C mới dùng) ghi vào
//!   kết quả của việc;
//! - ĐIỀU KIỆN GHI như `tiep_nhan.xu_ly_gt_nen`: hồ sơ còn chưa chuyển / hủy, trang còn thuộc hồ sơ, tệp của trang vẫn là `sha_goc` (chưa
//!   bị thay), trang CHƯA có góc người chỉnh và CHƯA xoay — bất kể máy gửi gì (góc người chỉnh tính theo ảnh gốc, không được áp lên ảnh
//!   khác). Sai một điều kiện → bỏ kết quả ảnh (CSDL của trang không đổi), việc VẪN xong với `ket_qua.ap = false` + lý do. `xoay` 0 coi
//!   như không gửi; góc làm tròn 4 chữ số như `nan.kiem_goc`. Đủ điều kiện mà không đổi gì (cùng ảnh, cùng cỡ, không góc / xoay) → không
//!   ghi gì vào trang / hồ sơ (`ket_qua.khong_doi`), như `xu_ly_gt_nen` trả sớm;
//! - ghi được: cột của trang, phiên bản hồ sơ + sự kiện `tn_ho_so` `sua`, nhật ký `anh_may_tho` (nguồn lịch sử `tu_dong` như dò thẻ GT
//!   của máy chủ); rồi báo xong như `viec.xong` + sự kiện `viec`.
//!
//! Việc `anh_don` (một mặt thẻ của đơn đang mở, thân có `don_id` thay `trang_id` — GĐ F 02/12/2026) báo xong cùng tuyến: tho_anh_don.rs.
//!
//! Gửi lại cùng Idempotency-Key → phản hồi đã lưu. Tệp nêu trong thân phải có trong kho tệp (409 `thieu_tep`). Không có chỗ nhường Python:
//! chỗ khung tuyến ghi nhường thì cửa trả 503 `chua_xu_ly_duoc` (tuyen_ghi/mod.rs `chi_rust`).

use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{dict_tuy, jsonb, kho_co, kho_co_byte, loi_thieu, sai, tep_id};
use super::than::{Chu, Than, mau};
use super::tiep_nhan::{la_xong, sua_va_phat};
use super::viec::{Giu, dang_giu, phat_viec};
use super::{Ghi, NhatKy, TraLoi, tho_cay};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(SHA, r"^[0-9a-f]{64}$");

const LO: (i64, i64) = (i64::MIN, i64::MAX);
/// Cạnh ảnh lớn nhất nhận (px) — chỉ chặn số lạ (20.000² = 400 MP; ảnh trang thật dưới trần 60 MP của máy chủ).
const CANH_TOI_DA: i64 = 20_000;
const CHU_SHA: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&SHA),
};
/// Loại việc báo xong bằng tuyến này.
const LOAI_ANH_TRANG: &str = "anh_trang";

/// Góc 4 điểm [[x, y] × 4], mỗi số 0–1 (như Chỉnh 4 góc — may_chu/nan.py).
fn doc_goc(t: &Than) -> Kq<Option<Option<Vec<[f64; 2]>>>> {
    let Some(v) = t.tho_gt("goc") else { return Ok(None) };
    let j = bj::doc(v.get().as_bytes())?;
    let ds = match j {
        J::Rong => return Ok(Some(None)),
        J::Ds(d) if d.len() == 4 => d,
        _ => return Ok(Some(Some(Vec::new()))),
    };
    let mut ra = Vec::with_capacity(4);
    for d in ds {
        let J::Ds(xy) = d else { return Ok(Some(Some(Vec::new()))) };
        let so = |x: &J| match x {
            J::So(n) => Some(*n as f64),
            J::Thuc(f) => Some(*f),
            _ => None,
        };
        match xy.as_slice() {
            [x, y] => match (so(x), so(y)) {
                (Some(x), Some(y)) if (0.0..=1.0).contains(&x) && (0.0..=1.0).contains(&y) => ra.push([x, y]),
                _ => return Ok(Some(Some(Vec::new()))),
            },
            _ => return Ok(Some(Some(Vec::new()))),
        }
    }
    Ok(Some(Some(ra)))
}

#[derive(Serialize)]
struct KetQua<'a> {
    ap: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    ly_do: Option<&'static str>,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    khong_doi: bool,
    trang_id: i64,
    #[serde(skip_serializing_if = "Option::is_none")]
    sha_moi: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    lam_ro_sha: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    anh_hien_sha: Option<&'a str>,
}

/// POST /api/v1/tho/viec/{id}/anh-xong {lan_nhan, trang_id, sha_goc, sha_moi?, rong, cao, goc?, xoay?, lam_ro_sha?, anh_hien_sha?} →
/// việc (quyền quản trị; khóa thợ).
#[allow(clippy::too_many_lines)]
pub async fn anh_xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        viec_id: i64,
        trang: i64,
        #[serde(skip_serializing_if = "Option::is_none")]
        sha_moi: Option<&'a str>,
        #[serde(skip_serializing_if = "Option::is_none")]
        goc: Option<&'a [[f64; 2]]>,
        #[serde(skip_serializing_if = "Option::is_none")]
        xoay: Option<i64>,
    }
    if super::tho_anh_don::la_don(&g.than()?) {
        // việc anh_don (một mặt thẻ của đơn đang mở — GĐ F): thân có don_id thay trang_id
        return super::tho_anh_don::anh_xong(g).await;
    }
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let trang_id = t.so("trang_id", 1, LO.1);
    let trang_id = t.bat_buoc("trang_id", trang_id);
    let sha_goc = t.chu("sha_goc", &CHU_SHA);
    let sha_goc = t.bat_buoc("sha_goc", sha_goc);
    let sha_moi = t.chu("sha_moi", &CHU_SHA);
    let sha_moi = Than::hay_rong(sha_moi).flatten();
    let rong = t.so("rong", 1, CANH_TOI_DA);
    let rong = t.bat_buoc("rong", rong);
    let cao = t.so("cao", 1, CANH_TOI_DA);
    let cao = t.bat_buoc("cao", cao);
    let goc = doc_goc(&t)?.flatten();
    if goc.as_ref().is_some_and(Vec::is_empty) {
        t.sai("goc");
    }
    // nan.kiem_goc: round(v, 4) — định dạng thập phân của Rust làm tròn đúng giá trị nhị phân như round() của Python
    let goc: Option<Vec<[f64; 2]>> = goc.map(|d| d.iter().map(|p| p.map(|v| format!("{v:.4}").parse::<f64>().unwrap_or(v))).collect());
    let xoay = t.so("xoay", 0, 270);
    let xoay = Than::hay_rong(xoay).flatten();
    if xoay.is_some_and(|x| x % 90 != 0) {
        t.sai("xoay");
    }
    let xoay = xoay.filter(|x| *x != 0); // 0 = không xoay: không ghi đè hướng đang có
    let lam_ro = t.chu("lam_ro_sha", &CHU_SHA);
    let lam_ro = Than::hay_rong(lam_ro).flatten();
    let anh_hien = t.chu("anh_hien_sha", &CHU_SHA);
    let anh_hien = Than::hay_rong(anh_hien).flatten();
    t.xong()?;
    let goc_kho = tho_cay::kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    // ảnh do máy tự làm: nguồn lịch sử như dò thẻ GT của máy chủ (lich_su.dat(nguon='tu_dong'))
    sqlx::query("SELECT set_config('banin.nguon', 'tu_dong', true)")
        .execute(&mut *g.kn)
        .await?;
    let mut can: Vec<&str> = [&sha_moi, &lam_ro, &anh_hien].into_iter().flatten().map(String::as_str).collect();
    can.sort_unstable();
    can.dedup();
    let thieu: Vec<String> = can.iter().filter(|s| !kho_co(g, &goc_kho, s)).map(|s| (*s).to_string()).collect();
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp kết quả chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let co_moi = sha_moi.as_deref().map(|s| kho_co_byte(&goc_kho, s)).transpose()?;
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    if v.loai != LOAI_ANH_TRANG {
        return Err(sai("Việc này không báo xong bằng kết quả ảnh trang.", "viec"));
    }
    let ts = tham_so(&v.tham_so)?;
    if la_so(&ts) {
        return Err(sai("Việc chạy song song báo xong bằng anh-so, không ghi vào trang.", "viec"));
    }
    let ts_trang = ts.iter().find(|(k, _)| &**k == "trang_id").map(|(_, x)| x.clone());
    if ts_trang != Some(J::So(trang_id)) {
        return Err(sai("Trang gửi lên không phải trang của việc này.", "trang_id"));
    }
    // ---- điều kiện ghi (như xu_ly_gt_nen): khóa hồ sơ của trang
    let tr = sqlx::query("SELECT tr.ho_so_id, coalesce(tr.goc <> 'null'::jsonb, false) AS co_goc, tr.xoay, tr.rong, tr.cao, t.sha256 FROM tn_trang tr JOIN tep t ON t.id = tr.tep_id WHERE tr.id = $1")
        .bind(trang_id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let mut cu: Option<(i32, i32)> = None; // (rộng, cao) của trang lúc đủ điều kiện ghi
    let ly_do = match &tr {
        None => Some("trang đã bị xóa"),
        Some(r) => {
            let ho_so_id: i64 = r.try_get("ho_so_id")?;
            let h = sqlx::query("SELECT trang_thai FROM tn_ho_so WHERE id = $1 FOR UPDATE")
                .bind(ho_so_id)
                .fetch_optional(&mut *g.kn)
                .await?;
            // đọc lại trang sau khi giữ khóa hồ sơ (lượt sửa trang khác giữ cùng khóa)
            let lai = sqlx::query("SELECT tr.ho_so_id, coalesce(tr.goc <> 'null'::jsonb, false) AS co_goc, tr.xoay, tr.rong, tr.cao, t.sha256 FROM tn_trang tr JOIN tep t ON t.id = tr.tep_id WHERE tr.id = $1")
                .bind(trang_id)
                .fetch_optional(&mut *g.kn)
                .await?;
            match (h, lai) {
                (None, _) => Some("hồ sơ đã bị xóa"),
                (Some(h), _) if la_xong(&h.try_get::<String, _>("trang_thai")?) => Some("hồ sơ đã chuyển / hủy"),
                (_, None) => Some("trang đã bị xóa"),
                (_, Some(r)) if r.try_get::<i64, _>("ho_so_id")? != ho_so_id => Some("trang đã đổi hồ sơ"),
                (_, Some(r)) if r.try_get::<String, _>("sha256")? != sha_goc => Some("ảnh của trang đã bị thay"),
                (_, Some(r)) if r.try_get::<bool, _>("co_goc")? => Some("người dùng đã chỉnh góc"),
                (_, Some(r)) if r.try_get::<i32, _>("xoay")? != 0 => Some("người dùng đã xoay trang"),
                (_, Some(r)) => {
                    cu = Some((r.try_get::<i32, _>("rong")?, r.try_get::<i32, _>("cao")?));
                    None
                }
            }
        }
    };
    let rong = i32::try_from(rong).map_err(|_| Loi::Nhuong("cỡ ảnh"))?;
    let cao = i32::try_from(cao).map_err(|_| Loi::Nhuong("cỡ ảnh"))?;
    let doi = sha_moi.as_deref().is_some_and(|s| s != sha_goc) || cu != Some((rong, cao)) || goc.is_some() || xoay.is_some();
    if ly_do.is_none() && doi {
        let ho_so_id: i64 = tr
            .as_ref()
            .map(|r| r.try_get("ho_so_id"))
            .transpose()?
            .ok_or(Loi::Nhuong("trang vừa mất"))?;
        let tid = match (&sha_moi, co_moi) {
            (Some(s), Some(n)) => {
                // tiep_nhan.khoa_tep như nhan_trang: lượt dọn ảnh cũ (xoa_tep_neu_bo) không xóa tệp đang thành dòng `tep`
                sqlx::query("SELECT pg_advisory_xact_lock($1)")
                    .bind(crate::viec_nen::khoa_chung::so(&["tep", s]))
                    .execute(&mut *g.kn)
                    .await?;
                Some(tep_id(g, s, n).await?)
            }
            _ => None,
        };
        let goc_chu = goc
            .as_ref()
            .map(|d| serde_json::to_string(d).map_err(|_| Loi::Nhuong("góc không ghi ra JSON được")))
            .transpose()?;
        sqlx::query(
            "UPDATE tn_trang SET tep_id = coalesce($2, tep_id), rong = $3, cao = $4, goc = CASE WHEN $5::text IS NULL THEN goc ELSE $5::jsonb END,
                    xoay = coalesce($6, xoay)
              WHERE id = $1",
        )
        .bind(trang_id)
        .bind(tid)
        .bind(rong)
        .bind(cao)
        .bind(goc_chu)
        .bind(xoay.map(i32::try_from).transpose().map_err(|_| Loi::Nhuong("xoay"))?)
        .execute(&mut *g.kn)
        .await?;
        sua_va_phat(g, ho_so_id, "sua").await?;
        let dia_ban_id: i64 = sqlx::query_scalar("SELECT dia_ban_id FROM tn_ho_so WHERE id = $1")
            .bind(ho_so_id)
            .fetch_one(&mut *g.kn)
            .await?;
        let sau = Sau {
            viec_id: v.id,
            trang: trang_id,
            sha_moi: sha_moi.as_deref(),
            goc: goc.as_deref(),
            xoay,
        };
        g.nhat_ky(NhatKy {
            hanh_dong: "anh_may_tho",
            doi_tuong: "tn_ho_so",
            doi_tuong_id: Some(ho_so_id.to_string()),
            truoc: None::<super::Rong>,
            sau: Some(&sau),
            dia_ban_id: Some(dia_ban_id),
        })
        .await?;
    }
    // ---- viec.xong
    let kq = KetQua {
        ap: ly_do.is_none(),
        ly_do,
        khong_doi: ly_do.is_none() && !doi,
        trang_id,
        sha_moi: sha_moi.as_deref(),
        lam_ro_sha: lam_ro.as_deref(),
        anh_hien_sha: anh_hien.as_deref(),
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

/// `tham_so` của việc → các cặp khóa / giá trị (không phải dict → rỗng).
fn tham_so(raw: &Option<Box<serde_json::value::RawValue>>) -> Kq<Vec<(Box<str>, J)>> {
    Ok(match raw.as_deref().map(|x| bj::doc(x.get().as_bytes())).transpose()? {
        Some(J::Tu(ts)) => ts,
        _ => Vec::new(),
    })
}

/// Việc chạy song song (tiep_nhan.hen_so — GĐ B): `tham_so.so` = true.
fn la_so(ts: &[(Box<str>, J)]) -> bool {
    ts.iter().any(|(k, x)| &**k == "so" && *x == J::Dung(true))
}

/// Kết quả việc so đúng dạng của mục: 'gt' {goc?: null | [[x, y] × 4] 0–1, xoay?: null | 0 / 90 / 180 / 270}; 'bia' {ma?: null | chữ
/// ≤ 60, can_kiem?: bool, ung_vien?: [chữ ≤ 60] ≤ 10, ly_do?: chữ ≤ 40, khong_chac?: bool}. Khóa lạ / sai dạng → câu lỗi.
fn kiem_ket_qua(muc: &J, kq: &J) -> Result<(), &'static str> {
    let J::Tu(t) = kq else {
        return Err("Kết quả phải là một đối tượng.");
    };
    let chu = |x: &J, n: usize| matches!(x, J::Rong) || matches!(x, J::Chu(s) if s.chars().count() <= n);
    let so01 = |x: &J| match x {
        J::So(n) => (0..=1).contains(n),
        J::Thuc(f) => (0.0..=1.0).contains(f),
        _ => false,
    };
    for (k, x) in t {
        let dung = match (muc, &**k) {
            (J::Chu(m), "goc") if &**m == "gt" => match x {
                J::Rong => true,
                J::Ds(d) => d.len() == 4 && d.iter().all(|p| matches!(p, J::Ds(xy) if xy.len() == 2 && xy.iter().all(so01))),
                _ => false,
            },
            (J::Chu(m), "xoay") if &**m == "gt" => matches!(x, J::Rong) || matches!(x, J::So(0 | 90 | 180 | 270)),
            (J::Chu(m), "ma") if &**m == "bia" => chu(x, 60),
            (J::Chu(m), "ly_do") if &**m == "bia" => matches!(x, J::Chu(s) if s.chars().count() <= 40),
            (J::Chu(m), "can_kiem" | "khong_chac") if &**m == "bia" => matches!(x, J::Dung(_)),
            (J::Chu(m), "ung_vien") if &**m == "bia" => {
                matches!(x, J::Ds(d) if d.len() <= 10 && d.iter().all(|u| matches!(u, J::Chu(s) if s.chars().count() <= 60)))
            }
            _ => false,
        };
        if !dung {
            return Err("Kết quả việc so sai dạng (khóa lạ hay giá trị ngoài khoảng).");
        }
    }
    Ok(())
}

/// POST /api/v1/tho/viec/{id}/anh-so {lan_nhan, ket_qua} — tuyến CHỈ có bản Rust (GĐ B, chạy song song một tuần): máy thợ đang giữ việc
/// `anh_trang` chế độ so (`tham_so.so`) gửi kết quả xử lý ảnh của nó (`muc` 'gt': {goc, xoay}; 'bia': {ma, ung_vien, can_kiem, ly_do}) —
/// KHÔNG đổi trang / hồ sơ: việc xong với `ket_qua` = {muc, may_tho: ket_qua}; `python -m trung_tam.anh_so` so với kết quả máy chủ.
pub async fn anh_so(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let ket_qua = dict_tuy(&t, "ket_qua")?;
    if ket_qua.is_none() {
        t.sai("ket_qua");
    }
    t.xong()?;
    let ket_qua = ket_qua.unwrap_or(J::Rong);
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    let ts = tham_so(&v.tham_so)?;
    if v.loai != LOAI_ANH_TRANG || !la_so(&ts) {
        return Err(sai("Việc này không phải việc chạy song song.", "viec"));
    }
    let muc = ts.iter().find(|(k, _)| &**k == "muc").map_or(J::Rong, |(_, x)| x.clone());
    if let Err(cau) = kiem_ket_qua(&muc, &ket_qua) {
        return Err(sai(cau, "ket_qua"));
    }
    let kq = jsonb(&J::Tu(vec![("muc".into(), muc), ("may_tho".into(), ket_qua)]))?;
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
