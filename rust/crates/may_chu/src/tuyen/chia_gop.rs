//! Tổng quan chia/gộp (nhóm A, tuyến A1): `GET /api/v1/phien-ocr/{id}/chia-gop?bang=`.
//!
//! Trả `{phien, bang, ho_so, lan_chia}`; quyền `xem`; không ghi CSDL.
//!
//! `lan_chia` liệt kê theo CSDL (bảng `tep_dia_ban`), như bản Python
//! `trung_tam/chia_gop.py::cac_lan_chia` và mẫu `tep/chia.rs::phan_cua_lan_chia` — KHÔNG dùng
//! bản đọc glob trên đĩa của `so_sach::chia::cac_lan_chia` (bản đó chỉ khớp luồng trên máy,
//! không khớp luồng máy chủ). Hàm liệt kê viết dạng private ngay trong file này; không sửa
//! `tep/chia.rs` (phiên A3+A4 đang làm file đó).
//!
//! Tuyến đọc: chạy bản Rust khi cửa bật (mặc định Rust; `so *` chạy kèm để so). Cửa TẮT mặc định
//! theo nghĩa không thêm dòng nào vào file công tắc — xem GHI-CHU.md §5.

use std::borrow::Cow;
use std::path::Path;

use hyper::StatusCode;
use sqlx::{PgConnection, Row};

use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tep::kho::mo;
use crate::tuyen::YeuCau;
use crate::tuyen::ban_do::json;
use crate::tuyen::ra_soat_dong as rd;
use crate::xac_thuc::kiem_quyen;
use loi::gia::{Tu, V};
use loi::ui_core::chia_gop;

/// `ui/core/chia_gop_ra_soat.THU_MUC / TEP_GOC / TEP_CHIA`.
const THU_MUC: &str = "chia";
const TEP_GOC: &str = "goc.xlsx";
const TEP_CHIA: &str = "chia.json";

/// `GET /api/v1/phien-ocr/{id}/chia-gop?bang=` — như Python
/// `trung_tam/routers/ra_soat_chia_gop.py::tong_quan`.
pub async fn tong_quan(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let hoi = yc.truy_van().chu("bang")?.unwrap_or_default().to_string();
    if hoi.contains('\0') {
        return Err(Loi::Nhuong("tên bảng có ký tự NUL"));
    }
    let (mut kn, ai) = yc.vao().await?;
    let po = rd::phien_ocr(&mut kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    kiem_quyen(&mut kn, &ai, po.dia_ban_id, false).await?;
    let cac = rd::cac_bang(&mut kn, po.id).await?;
    if cac.is_empty() {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_bang",
            "Phiên này chưa có bảng rà soát trên máy chủ.",
            None,
        ));
    }
    let ten = if hoi.is_empty() {
        rd::BANG_MAC_DINH.to_string()
    } else {
        hoi
    };
    if !cac.contains(&ten) {
        return Err(khong_co("Phiên này không có bảng rà soát tên đó."));
    }
    let ds = rd::doc_bang(&mut kn, po.id, &ten).await?;
    // Như Python: kho tệp chỉ cần lúc liệt kê lần chia (sau khi đã đọc bảng). Chưa đặt kho
    // thì nhường Python, bản Python trả 503 `chua_co_kho_tep`.
    let kho = match &yc.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp (Python trả 503)")),
    };
    let lan = cac_lan_chia(&mut kn, &kho, po.dia_ban_id, &po.ma).await?;
    // `lan` chứa `Rc` nên không để sống qua await: làm phần JSON đồng bộ xong
    // rồi mới trả kết nối (tuyến chỉ đọc nên commit sau cũng an toàn).
    let ra = tokio::task::block_in_place(|| {
        let dong = rd::cac_dong(&ds)?;
        let ho_so = chia_gop::ho_so_cua_bang(&dong)?;
        let mut lan_chia = Vec::with_capacity(lan.len());
        for tu in &lan {
            lan_chia.push(V::Tu(chia_gop::lan_chia_json(tu)?));
        }
        // Thứ tự khóa theo bản Python: phien, bang, ho_so, lan_chia.
        let than = V::Tu(Tu(vec![
            (Cow::Borrowed("phien"), V::from(po.ma.as_str())),
            (Cow::Borrowed("bang"), V::from(ten.as_str())),
            (Cow::Borrowed("ho_so"), ho_so),
            (Cow::Borrowed("lan_chia"), V::Ds(lan_chia)),
        ]));
        json::in_ra(&than)
    })?;
    kn.tra(&()).await?;
    Ok(ra)
}

/// Các lần chia của phiên, mới nhất trước — như Python
/// `trung_tam/chia_gop.py::cac_lan_chia(phien, kho, po)`: liệt kê qua bảng `tep_dia_ban`
/// (tiền tố `dot/<mã phiên>/chia/`), đọc từng `chia.json` từ kho theo sha256, thêm `_goc` =
/// sha256 của `goc.xlsx` cùng thư mục (null khi thiếu).
///
/// Quy tắc lệch (theo bản Python):
/// - tệp không có trên đĩa, đọc hỏng, không phải UTF-8, JSON parse hỏng → bỏ lần đó;
/// - JSON parse được nhưng không phải dict → NHƯỜNG Python (bản Python xử lý đúng hành vi gốc).
async fn cac_lan_chia(
    kn: &mut PgConnection,
    kho: &Path,
    dia_ban_id: i64,
    ma_po: &str,
) -> Kq<Vec<Tu>> {
    let tien_to = format!("dot/{ma_po}/{THU_MUC}/");
    let ds = sqlx::query(
        "SELECT d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id
          WHERE d.dia_ban_id = $1 AND left(d.duong, char_length($2)) = $2",
    )
    .bind(dia_ban_id)
    .bind(&tien_to)
    .fetch_all(&mut *kn)
    .await?;
    let mut tep: Vec<(String, String)> = ds
        .iter()
        .map(|r| Ok((r.try_get("duong")?, r.try_get("sha256")?)))
        .collect::<Kq<_>>()?;
    tep.sort_by(|a, b| b.0.cmp(&a.0));
    let mut lan = Vec::new();
    for (duong, sha) in &tep {
        let Some(thu_muc) = duong.strip_suffix(TEP_CHIA).filter(|t| t.ends_with('/')) else {
            continue;
        };
        let Ok(mut f) = mo(kho, sha) else { continue };
        let mut b = Vec::new();
        if std::io::Read::read_to_end(&mut f, &mut b).is_err() {
            continue;
        }
        let Ok(chu) = String::from_utf8(b) else { continue };
        let Ok(j) = rd::doc_json(&chu) else { continue };
        let mut t = match j.v() {
            V::Tu(t) => t,
            _ => return Err(Loi::Nhuong("chia.json không phải dict")),
        };
        let goc = tep
            .iter()
            .find(|(d, _)| d == &format!("{thu_muc}{TEP_GOC}"))
            .map(|(_, s)| V::from(s.as_str()))
            .unwrap_or(V::Rong);
        t.dat("_goc", goc);
        lan.push(t);
    }
    Ok(lan)
}
