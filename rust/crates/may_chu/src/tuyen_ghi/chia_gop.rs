//! Chia phiên thành các phần (nhóm A, tuyến A2 + A5/A6/A7):
//! `POST /api/v1/phien-ocr/{id}/chia-gop/chia` (A2), `PUT .../chia-gop/nap` (A5),
//! `POST .../chia-gop/so-sanh` (A6), `POST .../chia-gop/ghi` (A7).
//!
//! A2 — quyền `sửa`, `Idempotency-Key`, 201 `{lan_chia, cau, canh_bao}`; giao sai → 422
//! kèm câu; 423 khi phiên đang Ép chạy lại; ghi 1 dòng nhật ký `chia`.
//!
//! A5 — quyền `sửa`, thân là MỘT file .xlsx (≤ 30 MB, không multipart), trả
//! `{token, bo_qua, ban, ung_vien}`; bảng phiên khác / không phải bảng rà soát vào
//! `bo_qua` kèm lý do; lần nạp sống qua khởi động lại (bảng `gop_nap_bang`), lần nạp
//! bỏ dở quá 2 ngày bị dọn ở lần nạp sau.
//!
//! A6 — quyền `sửa`, `{token, goc: {thứ tự bảng: khóa bản gốc}}` → ô tự gộp / xung
//! đột, dòng thêm, dòng đề xuất xóa; kết quả so ghi vào `gop_ket_qua_so` (UNLOGGED,
//! upsert theo token).
//!
//! A7 — quyền `sửa`, `Idempotency-Key`, 423 khi Ép chạy lại; lấy kết quả so ra khỏi
//! bảng (`DELETE ... RETURNING`), không còn → 409 `chua_so_sanh`; còn xung đột chưa
//! chọn → 422 kèm `thieu` (tối đa 50); ghi kiểm từng ô, KHÔNG đòi "bảng không đổi từ
//! lúc so": mỗi ô so giá trị đang có với giá trị lúc so — còn nguyên thì ghi, người
//! khác vừa sửa thì GIỮ CỦA HỌ + `canh_bao`, đếm ở `giu_cua_nguoi_khac`.
//!
//! `goc.xlsx` dựng bằng `so_sach::ra_soat::tao` + `sua` (tương đương `bo_chay.ghi_bang`:
//! `review.write_review` rồi `update_review` cho dòng đã kiểm / có ghi chú) — KHÔNG dùng
//! `so_sach::chia::chia_phien` (bản đó viết cây thư mục + ZIP trên máy, không khớp luồng máy chủ
//! ghi vào kho tệp + `tep_dia_ban`).
//!
//! Các hàm dùng chung (`doc_chia`, `chan_ep_chay_lai`, `tep_id`, `ghi_tep_dia_ban`,
//! `nhap_noi_dung`, `viet_json_1`, `cac_lan_chia`, `_goi`/`_mo_goi`, `ke_hoach_ghi`,
//! `ghi_thay_doi`, `hen_so_nen`, `SuKien`, `hien`) viết ở đây để các handler dùng lại.
//!
//! Cửa Rust TẮT mặc định: tuyến ghi chỉ chạy bản Rust khi có dòng `rust <tuyến>` hay
//! `rust ghi *` trong file công tắc — xem GHI-CHU.md §5. Bật tuyến ghi chỉ sau CN-6.

use std::borrow::Cow;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::pin::Pin;

use axum::body::{Body, Bytes};
use http_body::Body as _;
use hyper::header;
use hyper::{Request, Response, StatusCode};
use serde::Serialize;
use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use serde_json::value::RawValue;
use sha2::{Digest, Sha256};
use sqlx::PgConnection;
use sqlx::types::Json;
use sqlx::Row;

use super::than::{CHU_TU_DO, Chu, Co};
use super::{Ghi, NhatKy, Rong, TraLoi, dat_ngu_canh, loi_500, ngau_nhien, tra};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tep::chia::{LOAI_VE, doc_phien_chia, goi_chia};
use crate::tep::ho_so::HAN_VE_GIAY;
use crate::tep::kho::mo as mo_kho;
use crate::tuyen::ra_soat_dong::{self as rd, BanGhi, PhienOcr};
use crate::xac_thuc::Ai;
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, xac_thuc};
use loi::gia::{Tu, V};
use loi::py;
use loi::ui_core::chia_gop;
use loi::ui_core::gio::{self as gio, Gio};
use loi::ui_core::o;
use loi::ui_core::ra_soat as rs_core;
use so_sach::chia::{CAU_KHONG_DOC_DUOC, bay_gio, doc_bang_tra_ve};
use so_sach::ra_soat::doc_byte;

/// `ChiaVao.bang` / `Giao.ten`: chữ, tối đa 200 ký tự như pydantic `max_length=200`.
const CHU_200: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};

/// `POST /api/v1/phien-ocr/{id}/chia-gop/chia` — như Python
/// `trung_tam/routers/ra_soat_chia_gop.py::chia`.
pub async fn chia(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let (bang_hoi, giao_tho) = doc_chia(g)?;
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp (Python trả 503)")),
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let cac = rd::cac_bang(&mut *g.kn, po.id).await?;
    if cac.is_empty() {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_bang",
            "Phiên này chưa có bảng rà soát trên máy chủ.",
            None,
        ));
    }
    let ten = if bang_hoi.is_empty() {
        rd::BANG_MAC_DINH.to_string()
    } else {
        bang_hoi
    };
    if !cac.contains(&ten) {
        return Err(khong_co("Phiên này không có bảng rà soát tên đó."));
    }
    if let Some(tl) = chan_ep_chay_lai(g, &po, &ten).await? {
        return Ok(tl);
    }
    let ds = rd::doc_bang(&mut *g.kn, po.id, &ten).await?;
    // Kiểm giao (như `CG.chia`): mã giao đã NFC + strip như bản Python; lỗi ValueError
    // của lõi → 422 kèm câu, trường `giao`.
    let ma_bang: HashSet<&str> = ds.iter().map(|b| b.ma_ho_so.as_str()).collect();
    let giao_chuan: Vec<(String, Vec<String>)> = giao_tho
        .iter()
        .map(|(ten, ma)| {
            (
                ten.clone(),
                ma.iter().map(|m| py::cat(&py::nfc(m)).to_string()).collect(),
            )
        })
        .collect();
    let giao_ref: Vec<(String, Vec<&str>)> = giao_chuan
        .iter()
        .map(|(t, m)| (t.clone(), m.iter().map(String::as_str).collect()))
        .collect();
    let phan = match chia_gop::kiem_giao(&giao_ref, &ma_bang) {
        Ok(p) => p,
        Err(loi::Loi::GiaTri(cau)) => return Err(loi_422(&cau)),
        Err(loi::Loi::KhongChac(vi)) => return Err(Loi::Nhuong(vi)),
    };
    // Mã đã có / chưa có hồ sơ (để tính `thieu_ho_so` từng phần).
    let co_ho_so: HashSet<String> = sqlx::query_scalar("SELECT ma FROM ho_so WHERE phien_ocr_id = $1")
        .bind(po.id)
        .fetch_all(&mut *g.kn)
        .await?
        .into_iter()
        .collect();
    let mut so_dong: HashMap<&str, i64> = HashMap::new();
    for b in &ds {
        *so_dong.entry(b.ma_ho_so.as_str()).or_default() += 1;
    }
    // Mã lần chia: giờ hiện tại, thêm hậu tố _2, _3… khi trùng (như bản Python).
    let luc = bay_gio();
    let ma_truoc = ma_lan_chia(&mut *g.kn, po.dia_ban_id, &po.ma).await?;
    let goc_id = luc.format("%Y%m%d_%H%M%S").to_string();
    let mut ma_chia = goc_id.clone();
    let mut n = 1;
    while ma_truoc.contains(ma_chia.as_str()) {
        n += 1;
        ma_chia = format!("{goc_id}_{n}");
    }
    let luc_iso = luc.format("%Y-%m-%dT%H:%M:%S").to_string();
    // Dòng máy đọc để điền cột bảng gốc không có — chỉ đọc khi bảng có dòng thiếu cột (bảng cũ).
    let mut may_doc = HashMap::new();
    if ds
        .iter()
        .any(|b| matches!(b.khong_cot(), Ok(v) if !v.is_empty()))
    {
        may_doc = may_doc_cua_bang(&mut *g.kn, po.id).await?;
    }
    // Dựng goc.xlsx + chia.json rồi nhập vào kho (đồng bộ, ghi tệp).
    let (sha_goc, co_goc, sha_chia, co_chia, kq) = tokio::task::block_in_place(|| -> Kq<(String, i64, String, i64, Tu)> {
        let (goc_bytes, chia_bytes, kq) = dung_chia(
            &ds, &po, &ten, &phan, &so_dong, &co_ho_so, &ma_chia, &luc_iso, &may_doc,
        )?;
        let (sha_goc, co_goc) = nhap_noi_dung(&kho, &goc_bytes)?;
        let (sha_chia, co_chia) = nhap_noi_dung(&kho, &chia_bytes)?;
        Ok((sha_goc, co_goc, sha_chia, co_chia, kq))
    })?;
    let thu_muc = format!("dot/{}/chia/{ma_chia}/", po.ma);
    let id_goc = tep_id(&mut *g.kn, &sha_goc, co_goc).await?;
    let id_chia = tep_id(&mut *g.kn, &sha_chia, co_chia).await?;
    ghi_tep_dia_ban(
        &mut *g.kn,
        po.dia_ban_id,
        &format!("{thu_muc}goc.xlsx"),
        id_goc,
        Some(g.ai.nguoi_id),
    )
    .await?;
    ghi_tep_dia_ban(
        &mut *g.kn,
        po.dia_ban_id,
        &format!("{thu_muc}chia.json"),
        id_chia,
        Some(g.ai.nguoi_id),
    )
    .await?;
    // Nhật ký: 1 dòng `chia` (như bản Python).
    let sau = SauChia {
        phien: &po.ma,
        bang: &ten,
        lan_chia: &ma_chia,
        phan: phan
            .iter()
            .map(|(ten, _, ma)| PhanSau {
                ten,
                so_ho_so: ma.len(),
            })
            .collect(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "chia",
        doi_tuong: "ra_soat_bang",
        doi_tuong_id: Some(po.id.to_string()),
        truoc: None::<Rong>,
        sau: Some(&sau),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    // 201 {lan_chia, cau, canh_bao} — thứ tự khóa như bản Python.
    let lan_tu = chia_gop::lan_chia_json(&kq)?;
    let lan = rd::tho(rd::chu_json(&V::Tu(lan_tu))?)?;
    let thieu: BTreeSet<&str> = phan
        .iter()
        .flat_map(|(_, _, ma)| ma.iter().map(String::as_str))
        .filter(|m| !co_ho_so.contains(*m))
        .collect();
    let canh_bao = if thieu.is_empty() {
        Vec::new()
    } else {
        let ds: Vec<&str> = thieu.iter().copied().collect();
        vec![format!(
            "Máy chủ chưa có hồ sơ của {} — file ZIP vẫn có bảng nhưng thiếu ảnh các hồ sơ đó.",
            chia_gop::rut_gon(&ds, 8)
        )]
    };
    let cau = format!(
        "Đã chia phiên {} thành {} phần — bấm Tải ZIP ở từng phần để lấy file gửi đi.",
        po.ma,
        phan.len()
    );
    let ra = Ra {
        lan_chia: &lan,
        cau,
        canh_bao,
    };
    g.tra_lap(&lap, StatusCode::CREATED, &ra).await
}

/// Thân 201.
#[derive(Serialize)]
struct Ra<'a> {
    lan_chia: &'a RawValue,
    cau: String,
    canh_bao: Vec<String>,
}

/// `sau` của dòng nhật ký `chia`.
#[derive(Serialize)]
struct SauChia<'a> {
    phien: &'a str,
    bang: &'a str,
    lan_chia: &'a str,
    phan: Vec<PhanSau<'a>>,
}

/// Một phần trong `sau` của nhật ký.
#[derive(Serialize)]
struct PhanSau<'a> {
    ten: &'a str,
    so_ho_so: usize,
}

/// 422 `du_lieu_sai`, trường `giao` — ValueError của `CG.chia`.
fn loi_422(cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", "giao".into())),
    )
}

/// Thân `ChiaVao` (`bang`, `giao: [Giao{ten, ma}]`) — như pydantic.
/// Lỗi trong mô hình con (`ten`/`ma` của một phần) → nhường Python: bản Python báo 422
/// với `truong` dạng `giao.0.ma` mà `Than` không viết lại được (xem `Than::nhan_con`).
fn doc_chia(g: &Ghi<'_>) -> Kq<(String, Vec<(String, Vec<String>)>)> {
    let mut t = g.than()?;
    let bang_co = t.chu("bang", &CHU_200);
    let bang = t.mac_dinh("bang", bang_co, String::new());
    let co_giao = t.ds_con("giao");
    let co = matches!(co_giao, Co::Gt(_));
    let ds = t.bat_buoc("giao", co_giao);
    if co {
        t.kiem_dai("giao", &ds, 1, 200);
    }
    let mut giao = Vec::with_capacity(ds.len());
    for mut con in ds {
        let ten_co = con.chu("ten", &CHU_200);
        let ten = con.bat_buoc("ten", ten_co);
        let ma_co = con.ds_chu("ma");
        let ma = con.bat_buoc("ma", ma_co);
        t.nhan_con(con);
        giao.push((ten, ma));
    }
    t.xong()?;
    Ok((bang, giao))
}

/// 423 khi phiên đang Ép chạy lại — sao từ `tuyen_ghi/ra_soat.rs::chan_ep_chay_lai`
/// (hàm đó là `pub(super)` nên không dùng chung được).
async fn chan_ep_chay_lai(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str) -> Kq<Option<TraLoi>> {
    let Some(v) = rd::ep_chay_lai(&mut *g.kn, po, bang).await? else {
        return Ok(None);
    };
    // viec.tham_so là chữ JSONB (`{"ghi_de": true}`): viết gọn như JSONResponse của bản Python.
    let than = rd::than_423(&mut *g.kn, &v).await?;
    let than = super::than_gon(std::str::from_utf8(&than).map_err(|_| Loi::Nhuong("thân 423 không phải UTF-8"))?)?;
    Ok(Some(tra_tho(StatusCode::LOCKED, than.into_bytes(), true)))
}

/// Trả lời đã viết sẵn thân; `huy`: lỗi chủ động — trả lời rồi rollback.
/// Sao từ `tuyen_ghi/ra_soat.rs::tra_tho` (`pub(super)`).
fn tra_tho(status: StatusCode, than: Vec<u8>, huy: bool) -> TraLoi {
    TraLoi {
        status,
        than,
        phat_lai: false,
        huy,
        sau: None,
    }
}

/// Mã các lần chia đã có của phiên (tên thư mục con của `dot/<mã phiên>/chia/`).
async fn ma_lan_chia(kn: &mut PgConnection, dia_ban_id: i64, ma_po: &str) -> Kq<HashSet<String>> {
    let tien_to = format!("dot/{ma_po}/chia/");
    let ds: Vec<String> = sqlx::query_scalar(
        "SELECT duong FROM tep_dia_ban WHERE dia_ban_id = $1 AND left(duong, char_length($2)) = $2",
    )
    .bind(dia_ban_id)
    .bind(&tien_to)
    .fetch_all(&mut *kn)
    .await?;
    let mut ra = HashSet::new();
    for d in &ds {
        if let Some(p) = d
            .strip_prefix(&tien_to)
            .and_then(|r| r.strip_suffix("/chia.json"))
        {
            ra.insert(p.to_string());
        }
    }
    Ok(ra)
}

/// Dựng `goc.xlsx` + nội dung `chia.json` (đồng bộ: đọc / ghi tệp). Trả
/// (bytes goc.xlsx, bytes chia.json, dict lần chia dạng `lan_chia_json` nhận).
///
/// `goc.xlsx` = `bo_chay.ghi_bang`: dòng đủ cột theo thứ tự bảng gốc (`_dong_du_cot`,
/// cột bảng không có thì điền giá trị máy đọc) → `so_sach::ra_soat::tao` rồi `sua` cho
/// dòng đã kiểm / có ghi chú. Lỗi của `so_sach` (kể cả file đang mở trong Excel) → nhường
/// Python, bản Python dựng lại từ đầu.
#[allow(clippy::too_many_arguments)]
fn dung_chia(
    ds: &[BanGhi],
    po: &PhienOcr,
    bang: &str,
    phan: &[(String, String, Vec<String>)],
    so_dong: &HashMap<&str, i64>,
    co_ho_so: &HashSet<String>,
    ma_chia: &str,
    luc_iso: &str,
    may_doc: &HashMap<String, Tu>,
) -> Kq<(Vec<u8>, Vec<u8>, Tu)> {
    let tam = std::env::temp_dir().join(format!("banin_chia_{}", super::uuid4_hex()?));
    std::fs::create_dir_all(&tam).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
    let kq = (|| {
        // Dòng đủ cột: `rd::dong` đã bỏ cột bảng không có; điền lại từ máy đọc
        // (`_dong_du_cot`: thiếu thì ô trống), thêm vào cuối như bản Python.
        // Thứ tự dòng của goc.xlsx: theo `id` như `_dong_du_cot` của bản Python
        // (thứ tự ghi file gốc) — KHÔNG theo `_thu_tu` của `doc_bang` (sắp
        // theo mã hồ sơ, CHUACOGIAY lên đầu): goc.xlsx lúc chia phải trùng
        // đúng thứ tự bảng chính.
        let mut ds_sap: Vec<&BanGhi> = ds.iter().collect();
        ds_sap.sort_by_key(|b| b.id);
        let mut rows: Vec<Tu> = Vec::with_capacity(ds.len());
        for bg in ds_sap {
            let mut d = rd::dong(bg)?;
            for c in bg.khong_cot()? {
                let v = may_doc
                    .get(bg.ma_dong.as_str())
                    .and_then(|m| m.lay(c))
                    .cloned()
                    .unwrap_or_else(|| V::from(""));
                d.0.push((Cow::Owned(c.to_string()), v));
            }
            chuan_van_de(&mut d);
            rows.push(d);
        }
        let goc_path = tam.join("goc.xlsx");
        so_sach::ra_soat::tao(&goc_path, None, &rows, &[], &[])
            .map_err(|_| Loi::Nhuong("không dựng được goc.xlsx"))?;
        // Dòng đã kiểm / có ghi chú: `tao` ghi mặc định Chưa kiểm / trống.
        let doi: Vec<(String, Tu)> = rows
            .iter()
            .filter(|r| {
                r.lay("_trang_thai").and_then(V::chu) != Some(rd::STATUS_CHUA)
                    || r.lay("_ghi_chu_kiem").is_some_and(|v| !v.trong())
            })
            .map(|r| {
                let mut c = Tu::default();
                c.dat(
                    "_trang_thai",
                    r.lay("_trang_thai").cloned().unwrap_or_else(|| V::from("")),
                );
                c.dat(
                    "_ghi_chu",
                    r.lay("_ghi_chu_kiem").cloned().unwrap_or_else(|| V::from("")),
                );
                (
                    r.lay("_id").and_then(V::chu).unwrap_or_default().to_string(),
                    c,
                )
            })
            .collect();
        if !doi.is_empty() {
            so_sach::ra_soat::sua(&goc_path, None, &doi, &[], None)
                .map_err(|_| Loi::Nhuong("không dựng được goc.xlsx"))?;
        }
        let goc_bytes = std::fs::read(&goc_path).map_err(|_| Loi::Nhuong("không đọc được goc.xlsx"))?;
        // Nội dung chia.json — thứ tự khóa như bản Python.
        let mut nguoi = Vec::with_capacity(phan.len());
        for (ten, tep, ma) in phan {
            let thieu: Vec<V> = ma
                .iter()
                .filter(|m| !co_ho_so.contains(*m))
                .map(|m| V::from(m.as_str()))
                .collect();
            nguoi.push(V::Tu(Tu(vec![
                (Cow::Borrowed("ten"), V::from(ten.as_str())),
                (
                    Cow::Borrowed("ma"),
                    V::Ds(ma.iter().map(|m| V::from(m.as_str())).collect()),
                ),
                (
                    Cow::Borrowed("so_dong"),
                    V::So(ma.iter().map(|m| so_dong.get(m.as_str()).copied().unwrap_or(0)).sum()),
                ),
                (
                    Cow::Borrowed("zip"),
                    V::from(format!("{}__{tep}.zip", po.ma)),
                ),
                (Cow::Borrowed("thieu_ho_so"), V::Ds(thieu)),
                (Cow::Borrowed("gop"), V::Rong),
            ])));
        }
        let mut kq = Tu::default();
        kq.dat("id", ma_chia);
        kq.dat("phien", po.ma.as_str());
        kq.dat("luc", luc_iso);
        kq.dat("bang", bang);
        kq.dat("nguoi", V::Ds(nguoi));
        let mut chu = String::new();
        viet_json_1(&V::Tu(kq.clone()), &mut chu, 0)?;
        Ok((goc_bytes, chu.into_bytes(), kq))
    })();
    let _ = std::fs::remove_dir_all(&tam);
    kq
}

/// `_issues` của dòng (`rd::dong` để dạng chuỗi `'a | b'`) → danh sách, như Python
/// `hang_cho_canh_bao` làm trước `write_review` (bản Rust `so_sach::ra_soat::tao` chỉ nhận
/// danh sách). `_fields_src` thiếu thì thôi: `tao` coi như không có ô tin thấp.
fn chuan_van_de(d: &mut Tu) {
    let Some(i) = d.0.iter().position(|(k, _)| k.as_ref() == "_issues") else {
        return;
    };
    let V::Chu(s) = d.0[i].1.clone() else {
        return;
    };
    let ds: Vec<V> = s
        .split(" | ")
        .filter(|x| !x.is_empty())
        .map(V::from)
        .collect();
    d.0[i].1 = V::Ds(ds);
}

/// Dòng máy đọc của phiên để điền cột bảng gốc không có (`bo_chay.may_doc_cua_bang`):
/// `{_id dòng máy đọc: dòng}` — chỉ đọc JSON hồ sơ khi bảng có dòng thiếu cột (bảng cũ).
/// Ngày `D`/`J` dạng chuỗi `yyyy-mm-dd` → `V::Ngay` như `_ngay_json` (không parse được thì
/// giữ nguyên chuỗi). Nhánh này chưa có parity test (dữ liệu thử không có bảng cũ) — cần
/// kiểm với bảng cũ thật trên máy quản trị.
async fn may_doc_cua_bang(kn: &mut PgConnection, phien_ocr_id: i64) -> Kq<HashMap<String, Tu>> {
    let ds: Vec<(String, String)> =
        sqlx::query_as("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1")
            .bind(phien_ocr_id)
            .fetch_all(&mut *kn)
            .await?;
    let mut ra: HashMap<String, Tu> = HashMap::new();
    for (ma, chu) in ds {
        let j = rd::doc_json(&chu)?;
        let Some(rows_j) = j.lay("rows") else {
            continue;
        };
        let rows_v = rows_j.v();
        let ds_rows = rows_v.ds()?;
        for (n, r) in ds_rows.iter().enumerate() {
            let V::Tu(t) = r else { continue };
            let id = t
                .lay("_id")
                .and_then(V::chu)
                .map(str::to_string)
                .unwrap_or_else(|| format!("{ma}#{}", n + 1));
            let mut d = Tu::default();
            for (k, v) in &t.0 {
                let v = match (k.as_ref(), v) {
                    ("D" | "J", V::Chu(s))
                        if s.len() == 10 && s.as_bytes().get(4) == Some(&b'-') =>
                    {
                        match loi::ngay::ngay(s) {
                            Some(ng) => V::Ngay(ng),
                            None => v.clone(),
                        }
                    }
                    _ => v.clone(),
                };
                d.0.push((k.clone(), v));
            }
            ra.insert(id, d);
        }
    }
    Ok(ra)
}

/// `json.dumps(v, ensure_ascii=False, indent=1)` của Python — đúng từng byte để sha256 của
/// `chia.json` trùng bản Python (trừ `id`/`luc` theo giờ). `chia.json` chỉ có chữ, số
/// nguyên, null, danh sách, dict nên không cần dạng số thực.
fn viet_json_1(v: &V, ra: &mut String, muc: usize) -> Kq<()> {
    match v {
        V::Rong => ra.push_str("null"),
        V::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
        V::So(n) => ra.push_str(&n.to_string()),
        V::Thuc(_) => return Err(Loi::Nhuong("chia.json có số thực")),
        V::Chu(s) => ra.push_str(
            &serde_json::to_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))?,
        ),
        V::Ds(ds) => {
            if ds.is_empty() {
                ra.push_str("[]");
                return Ok(());
            }
            ra.push_str("[\n");
            for (i, x) in ds.iter().enumerate() {
                ra.push_str(&" ".repeat(muc + 1));
                viet_json_1(x, ra, muc + 1)?;
                if i + 1 < ds.len() {
                    ra.push(',');
                }
                ra.push('\n');
            }
            ra.push_str(&" ".repeat(muc));
            ra.push(']');
        }
        V::Tu(t) => {
            if t.0.is_empty() {
                ra.push_str("{}");
                return Ok(());
            }
            ra.push_str("{\n");
            for (i, (k, x)) in t.0.iter().enumerate() {
                ra.push_str(&" ".repeat(muc + 1));
                ra.push_str(
                    &serde_json::to_string(k.as_ref())
                        .map_err(|_| Loi::Nhuong("không viết được JSON"))?,
                );
                ra.push_str(": ");
                viet_json_1(x, ra, muc + 1)?;
                if i + 1 < t.0.len() {
                    ra.push(',');
                }
                ra.push('\n');
            }
            ra.push_str(&" ".repeat(muc));
            ra.push('}');
        }
        V::Ngay(_) | V::Bo(_) | V::Chung(_) => {
            return Err(Loi::Nhuong("chia.json có giá trị lạ"));
        }
    }
    Ok(())
}

/// `kho.nhap` / `_nhap_noi_dung`: bytes → kho tệp theo sha256, trả (sha256, số byte).
/// Đã có (cùng cỡ) thì dùng lại — cùng sha là cùng nội dung.
fn nhap_noi_dung(kho: &Path, nd: &[u8]) -> Kq<(String, i64)> {
    let sha: String = Sha256::digest(nd).iter().map(|b| format!("{b:02x}")).collect();
    let p = kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    let co = i64::try_from(nd.len()).map_err(|_| Loi::Nhuong("tệp quá lớn"))?;
    let giong = std::fs::metadata(&p).is_ok_and(|m| m.is_file() && m.len() == nd.len() as u64);
    if !giong {
        std::fs::create_dir_all(p.parent().ok_or(Loi::Nhuong("đường kho lạ"))?)
            .map_err(|_| Loi::Nhuong("không tạo được thư mục kho"))?;
        let tam = p.with_file_name(format!(".{sha}.tam-{}", super::uuid4_hex()?));
        std::fs::write(&tam, nd).map_err(|_| Loi::Nhuong("không ghi được tệp vào kho"))?;
        std::fs::rename(&tam, &p).map_err(|_| Loi::Nhuong("không ghi được tệp vào kho"))?;
    }
    Ok((sha, co))
}

/// `tep_dia_ban.tep_id`: lấy hoặc tạo dòng `tep` theo sha256.
async fn tep_id(kn: &mut PgConnection, sha: &str, co: i64) -> Kq<i64> {
    let co_id: Option<i64> = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_optional(&mut *kn)
        .await?;
    if let Some(id) = co_id {
        return Ok(id);
    }
    let moi: Option<i64> = sqlx::query_scalar(
        "INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING RETURNING id",
    )
    .bind(sha)
    .bind(co)
    .fetch_optional(&mut *kn)
    .await?;
    match moi {
        Some(id) => Ok(id),
        None => sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
            .bind(sha)
            .fetch_one(&mut *kn)
            .await
            .map_err(Into::into),
    }
}

/// `tep_dia_ban.ghi` cho một dòng: chưa có thì thêm (phien_ban 1), có rồi mà tep_id đổi
/// thì tăng phien_ban + ghi người sửa / việc / giờ sửa, có rồi mà giống thì để nguyên.
async fn ghi_tep_dia_ban(
    kn: &mut PgConnection,
    dia_ban_id: i64,
    duong: &str,
    tep_id: i64,
    nguoi_id: Option<i64>,
) -> Kq<()> {
    let cu: Option<(i64, i64)> = sqlx::query_as(
        "SELECT id, tep_id FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = $2 FOR UPDATE",
    )
    .bind(dia_ban_id)
    .bind(duong)
    .fetch_optional(&mut *kn)
    .await?;
    match cu {
        None => {
            sqlx::query(
                "INSERT INTO tep_dia_ban (dia_ban_id, duong, tep_id, nguoi_sua_id) VALUES ($1, $2, $3, $4)",
            )
            .bind(dia_ban_id)
            .bind(duong)
            .bind(tep_id)
            .bind(nguoi_id)
            .execute(&mut *kn)
            .await?;
        }
        Some((id, cu_tep)) if cu_tep != tep_id => {
            sqlx::query(
                "UPDATE tep_dia_ban SET tep_id = $2, phien_ban = phien_ban + 1, nguoi_sua_id = $3, viec_id = NULL, sua_luc = now() WHERE id = $1",
            )
            .bind(id)
            .bind(tep_id)
            .bind(nguoi_id)
            .execute(&mut *kn)
            .await?;
        }
        Some(_) => {}
    }
    Ok(())
}

/* =========================================================================
   A5 / A6 / A7 — nạp bảng trả về, so sánh, ghi gộp.
   ========================================================================= */

/// Tên trong file công tắc / BANG.
pub const TEN: &str = "PUT /api/v1/phien-ocr/{id}/chia-gop/nap";
/// `ra_soat_chia_gop.CO_BANG_TOI_DA`: 30 MB.
const CO_BANG_TOI_DA: u64 = 30 * 1024 * 1024;
/// `ra_soat_chia_gop.SO_BANG_TOI_DA`: tối đa 30 bảng / lần nạp.
const SO_BANG_TOI_DA: usize = 30;
/// `ra_soat_chia_gop.CAU_HET_HAN`.
const CAU_HET_HAN: &str = "Lần nạp bảng này không còn — nạp lại các bảng trả về.";
/// `ra_soat_chia_gop.CHUA_SO_SANH`.
const CHUA_SO_SANH: &str = "chua_so_sanh";
/// `ra_soat_chia_gop.CAU_CHUA_SO`.
const CAU_CHUA_SO: &str = "Kết quả so sánh không còn — bấm So sánh lại rồi ghi.";
/// `ra_soat_chia_gop.CAU_NGUOI_KHAC`.
const CAU_NGUOI_KHAC: &str = "vừa được người khác sửa trên máy chủ — giữ giá trị của họ";
/// `ui/core/chia_gop_ra_soat.THU_MUC / TEP_GOC / TEP_CHIA`.
const THU_MUC: &str = "chia";
const TEP_GOC: &str = "goc.xlsx";
const TEP_CHIA: &str = "chia.json";
/// Khóa nguồn trong kết quả so của lõi (`ui/core/chia_gop.py`).
const NGUON_CHINH: &str = "chinh";
const NGUON_GOC: &str = "goc";
const LOAI_XOA: &str = "xoa";
/// Lỗi chung khi dòng rà soát có dạng lạ (sao từ `tuyen_ghi/ra_soat.rs`).
const NHUONG: Loi = Loi::Nhuong("dòng rà soát dạng lạ");

/// Hàm của dòng BANG cho A5: không bao giờ chạy — `mod.rs::xu_ly` chuyển tuyến này
/// sang [`xu_ly`] trước khi đọc thân (thân 30 MB vượt trần thân thường 1 MB).
pub async fn khong_dung(_: &mut Ghi<'_>) -> Kq<TraLoi> {
    Err(Loi::Nhuong("tuyến nhận tệp chạy ở chia_gop::xu_ly"))
}

/// base64url không đệm của 12 byte ngẫu nhiên — đúng 16 ký tự, tương đương
/// `secrets.token_urlsafe(12)` của bản Python (12 byte → 16 ký tự base64url).
fn token_moi() -> Kq<String> {
    let b = super::ngau_nhien::<12>()?;
    const BANG: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let mut ra = String::with_capacity(16);
    for khoi in b.chunks(3) {
        let n = ((khoi[0] as u32) << 16) | ((khoi.get(1).copied().unwrap_or(0) as u32) << 8) | (khoi.get(2).copied().unwrap_or(0) as u32);
        ra.push(BANG[((n >> 18) & 63) as usize] as char);
        ra.push(BANG[((n >> 12) & 63) as usize] as char);
        if khoi.len() > 1 {
            ra.push(BANG[((n >> 6) & 63) as usize] as char);
        }
        if khoi.len() > 2 {
            ra.push(BANG[(n & 63) as usize] as char);
        }
    }
    Ok(ra)
}

/// `ra_soat_chia_gop._goi`: giá trị `V` → JSON có thẻ kiểu (`__ngay` / `__luc` /
/// `__tap`), để ghi vào `gop_ket_qua_so.kq` rồi đọc lại đúng kiểu bằng [`mo_goi`].
///
/// - `V::Ngay` → `{"__ngay": "yyyy-mm-dd"}`;
/// - `V::Tu` một khóa `$gio` (giờ của lõi) → `{"__luc": iso}`;
/// - `V::Bo` → `{"__tap": [chuỗi đã sắp]}`;
/// - `V::Thuc` không hữu hạn → `null` (bản Python ghi `NaN` — JSONB PostgreSQL
///   không nhận `NaN`, nên giá trị đó không thể có trong CSDL thật).
fn goi(v: &V) -> Kq<serde_json::Value> {
    use serde_json::Value as JV;
    Ok(match v {
        V::Rong => JV::Null,
        V::Dung(b) => JV::Bool(*b),
        V::So(n) => JV::from(*n),
        V::Thuc(x) => serde_json::Number::from_f64(*x).map_or(JV::Null, JV::Number),
        V::Chu(s) => JV::String(s.clone()),
        // Ngày → {"__ngay": iso} như `_goi` của bản Python (đọc lại bằng
        // `mo_goi`); chuỗi trơn làm mất kiểu ngày khi đọc lại từ bảng kết quả so.
        V::Ngay(n) => JV::Object(serde_json::Map::from_iter([(
            "__ngay".to_string(),
            JV::from(n.iso()),
        )])),
        V::Ds(ds) => JV::Array(ds.iter().map(goi).collect::<Kq<Vec<_>>>()?),
        V::Bo(ds) => {
            let mut chu: Vec<String> = ds.iter().map(|x| x.str().map_err(Loi::from)).collect::<Kq<_>>()?;
            chu.sort();
            chu.dedup();
            JV::Object(serde_json::Map::from_iter([(
                "__tap".to_string(),
                JV::Array(chu.into_iter().map(JV::String).collect()),
            )]))
        }
        V::Tu(t) => {
            if t.0.len() == 1 && t.0[0].0.as_ref() == gio::DAU_GIO {
                let iso = t.0[0].1.str()?;
                JV::Object(serde_json::Map::from_iter([("__luc".to_string(), JV::String(iso))]))
            } else {
                JV::Object(
                    t.0.iter()
                        .map(|(k, w)| Ok((k.to_string(), goi(w)?)))
                        .collect::<Kq<_>>()?,
                )
            }
        }
        V::Chung(rc) => goi(rc)?,
    })
}

/// `ra_soat_chia_gop._mo_goi`: ngược lại [`goi`] — JSON đã đọc từ JSONB (`J`) → `V`.
/// Thẻ `__ngay` → `V::Ngay`; thẻ `__luc` → `V::Ngay` (lấy phần ngày, bỏ giờ);
/// thẻ `__tap` → `V::Bo`. Số nguyên vừa i64 → `V::So`, còn lại → `V::Thuc`
/// (số quá lớn cho cả hai → nhường Python).
fn mo_goi(j: &J) -> Kq<V> {
    Ok(match j {
        J::Trong => V::Rong,
        J::Dung(b) => V::Dung(*b),
        J::So(s) => {
            if let Ok(n) = s.parse::<i64>() {
                V::So(n)
            } else {
                V::Thuc(crate::json_py::thuc(s)?)
            }
        }
        J::Chu(s) => V::Chu(s.clone()),
        J::Ds(ds) => V::Ds(ds.iter().map(mo_goi).collect::<Kq<Vec<_>>>()?),
        J::Dict(ds) => {
            if ds.len() == 1 {
                match ds[0].0.as_str() {
                    "__ngay" => {
                        let s = ds[0]
                            .1
                            .chu()
                            .ok_or_else(|| Loi::Nhuong("thẻ __ngay không phải chữ"))?;
                        return Ok(V::Ngay(
                            loi::ngay::ngay(s).ok_or_else(|| Loi::Nhuong("thẻ __ngay sai ngày"))?,
                        ));
                    }
                    "__luc" => {
                        let s = ds[0]
                            .1
                            .chu()
                            .ok_or_else(|| Loi::Nhuong("thẻ __luc không phải chữ"))?;
                        let (g, _) = Gio::doc(s)?.ok_or_else(|| Loi::Nhuong("thẻ __luc sai giờ"))?;
                        return Ok(V::Ngay(g.ngay));
                    }
                    "__tap" => {
                        return match &ds[0].1 {
                            J::Ds(ds2) => Ok(V::Bo(ds2.iter().map(mo_goi).collect::<Kq<Vec<_>>>()?)),
                            _ => Err(Loi::Nhuong("thẻ __tap không phải danh sách")),
                        };
                    }
                    _ => {}
                }
            }
            V::Tu(Tu(
                ds.iter()
                    .map(|(k, w)| Ok((Cow::Owned(k.clone()), mo_goi(w)?)))
                    .collect::<Kq<Vec<_>>>()?,
            ))
        }
    })
}

/// `ra_soat.dong_ra_json`: một dòng `Tu` → chuỗi JSON để lưu vào
/// `gop_nap_bang.dong`. Bỏ khóa `_row`; `V::Ngay` → `{"ngay": iso}`; `_yellow`
/// (tập / danh sách) → danh sách chuỗi đã sắp (sắp + bỏ trùng như `set` Python).
/// Danh sách ở cột khác (không xảy ra với dòng rà soát) ghi thành mảng JSON —
/// bản Python ghi `str(danh_sách)` ở đó, xem GHI-CHU.md §4.6.
fn dong_ra_json(r: &Tu) -> Kq<String> {
    let mut o = serde_json::Map::new();
    for (k, v) in &r.0 {
        if k.as_ref() == "_row" {
            continue;
        }
        let j = if k.as_ref() == "_yellow" {
            match v {
                V::Ds(ds) | V::Bo(ds) => {
                    let mut chu: Vec<String> = ds.iter().map(|x| x.str().map_err(Loi::from)).collect::<Kq<_>>()?;
                    chu.sort();
                    chu.dedup();
                    serde_json::Value::Array(chu.into_iter().map(serde_json::Value::String).collect())
                }
                _ => goi(v)?,
            }
        } else if let V::Ngay(n) = v {
            // Ngày trong dòng nạp: {"ngay": iso} như `ma_hoa` của bản Python
            // (KHÔNG dùng `goi` — `goi` viết {"__ngay": iso} cho bảng kết quả
            // so, còn `dong_tu_json` bên đọc chờ khóa "ngay"). Viết chuỗi trơn
            // làm mất kiểu ngày: so sánh ô ngày luôn lệch, sinh ô 'tu_gop' giả.
            serde_json::Value::Object(serde_json::Map::from_iter([(
                "ngay".to_string(),
                serde_json::Value::String(n.iso()),
            )]))
        } else {
            goi(v)?
        };
        o.insert(k.to_string(), j);
    }
    Ok(serde_json::Value::Object(o).to_string())
}

/// `ra_soat.dong_tu_json`: ngược lại [`dong_ra_json`] — một dict JSON đã đọc từ
/// JSONB → dòng `Tu`. `_yellow` (danh sách) → `V::Bo`; dict một khóa
/// `{"ngay": iso}` → `V::Ngay` (ngày hỏng → nhường); dict khác giữ nguyên dạng
/// `Tu` (nới lỏng so với bản Python, vốn `KeyError` ở đó — không xảy ra với dữ
/// liệu do máy chủ viết).
fn dong_tu_json(j: &J) -> Kq<Tu> {
    let mut t = Tu(Vec::new());
    for (k, v) in j.dict() {
        let w = if k == "_yellow" {
            match v {
                J::Ds(ds) => V::Bo(ds.iter().map(mo_goi).collect::<Kq<Vec<_>>>()?),
                _ => mo_goi(v)?,
            }
        } else if let Some(ng) = v.ngay() {
            let s = ng
                .chu()
                .ok_or_else(|| Loi::Nhuong("ngày trong dòng không phải chữ"))?;
            V::Ngay(loi::ngay::ngay(s).ok_or_else(|| Loi::Nhuong("ngày trong dòng sai"))?)
        } else {
            mo_goi(v)?
        };
        t.0.push((Cow::Owned(k.clone()), w));
    }
    Ok(t)
}

/// Các lần chia của phiên, mới nhất trước — sao từ file A1
/// (`tuyen/chia_gop.rs::cac_lan_chia`, liệt kê qua bảng `tep_dia_ban`, KHÔNG dùng
/// bản đọc glob trên đĩa của `so_sach::chia::cac_lan_chia`).
///
/// Quy tắc lệch (theo bản Python):
/// - tệp không có trên đĩa, đọc hỏng, không phải UTF-8, JSON parse hỏng → bỏ lần đó;
/// - JSON parse được nhưng không phải dict → NHƯỜNG Python (bản Python xử lý đúng hành vi gốc).
async fn cac_lan_chia(kn: &mut PgConnection, kho: &Path, dia_ban_id: i64, ma_po: &str) -> Kq<Vec<Tu>> {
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
        let Ok(mut f) = mo_kho(kho, sha) else { continue };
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

/// `chia_gop.ung_vien_goc` viết lại trên `&[Tu]` (bản helper `so_sach::chia`
/// nhận danh sách J (kiểu JSON của crate cau_hinh), còn `cac_lan_chia` bản máy chủ trả `Vec<Tu>`):
/// mục đầu là bảng chính, sau đó một mục `chia:<id>` cho mỗi lần chia còn `_goc`.
/// Lần chia thiếu `id` thì bỏ (nới lỏng so với bản Python, vốn `KeyError`).
fn ung_vien_goc(lan_chia: &[Tu]) -> Vec<Tu> {
    let mut ra = vec![Tu(vec![
        (Cow::Borrowed("khoa"), V::from(NGUON_CHINH)),
        (
            Cow::Borrowed("nhan"),
            V::from("Bảng chính hiện tại (so thẳng hai bảng)"),
        ),
    ])];
    for lan in lan_chia {
        if !matches!(o::get(lan, "_goc"), V::Chu(s) if !s.is_empty()) {
            continue;
        }
        let Some(id) = o::get(lan, "id").chu().filter(|s| !s.is_empty()) else {
            continue;
        };
        ra.push(Tu(vec![
            (Cow::Borrowed("khoa"), V::from(format!("chia:{id}"))),
            (
                Cow::Borrowed("nhan"),
                V::from(format!(
                    "Bảng lúc chia {}",
                    chia_gop::gio_hien(o::get(lan, "luc")).unwrap_or_default()
                )),
            ),
        ]));
    }
    ra
}

/// Nhãn cột như `ui/core/chia_gop.py::_nhan_cot` (bản lõi giữ `nhan_cot` là
/// private): `_trang_thai` → "Trạng thái rà soát", `_ghi_chu` → "Ghi chú người
/// kiểm", còn lại `tieu_de_cot` của `DATA_COLUMNS`.
fn nhan_cot(cot: &str) -> String {
    match cot {
        "_trang_thai" => "Trạng thái rà soát".to_string(),
        "_ghi_chu" => "Ghi chú người kiểm".to_string(),
        c => rs_core::DATA_COLUMNS
            .iter()
            .find(|(k, _)| *k == c)
            .map_or_else(String::new, |(k, ten)| rs_core::tieu_de_cot(k, ten)),
    }
}

/// Các cột dùng để so dòng (`ui/core/chia_gop.py::COT_SO`, bản lõi giữ private):
/// `_trang_thai`, `_ghi_chu` rồi toàn bộ `DATA_COLUMNS`.
fn cot_so() -> Vec<&'static str> {
    let mut ra = vec!["_trang_thai", "_ghi_chu"];
    ra.extend(rs_core::DATA_COLUMNS.iter().map(|x| x.0));
    ra
}

/* -------------------------------------------------------------------------
   A5 — PUT /api/v1/phien-ocr/{id}/chia-gop/nap
   ------------------------------------------------------------------------- */

/// Một bảng trong một lần nạp (`GopNapBang` + `thong_tin`).
struct BanNap {
    ten_tep: String,
    rows: Vec<Tu>,
    nguoi: String,
    chia: Option<String>,
    ma: Option<HashSet<String>>,
    da_gop: String,
}

/// Một lần nạp: các bảng theo `token`.
struct LanNap {
    token: String,
    bang: String,
    ban: Vec<BanNap>,
}

/// `ra_soat_chia_gop._lan_nap`: các bảng của lần nạp theo token + người nạp +
/// phiên, sắp theo `thu_tu`, `id`. Không có → 409 `du_lieu_doi` + `CAU_HET_HAN`.
async fn lan_nap(g: &mut Ghi<'_>, po: &PhienOcr, token: &str) -> Kq<LanNap> {
    let ds = sqlx::query(
        "SELECT ten_tep, bang, dong::text AS dong, thong_tin::text AS thong_tin FROM gop_nap_bang
          WHERE token = $1 AND nguoi_dung_id = $2 AND phien_ocr_id = $3 ORDER BY thu_tu, id",
    )
    .bind(token)
    .bind(g.ai.nguoi_id)
    .bind(po.id)
    .fetch_all(&mut *g.kn)
    .await?;
    if ds.is_empty() {
        return Err(api(StatusCode::CONFLICT, "du_lieu_doi", CAU_HET_HAN, None));
    }
    let mut ban = Vec::new();
    for r in &ds {
        let ten_tep: String = r.try_get("ten_tep")?;
        let dong_j = J::doc(&r.try_get::<String, _>("dong")?)?;
        let rows = match &dong_j {
            J::Ds(ds2) => ds2.iter().map(dong_tu_json).collect::<Kq<Vec<_>>>()?,
            _ => return Err(Loi::Nhuong("gop_nap_bang.dong không phải danh sách")),
        };
        let tt = J::doc(&r.try_get::<String, _>("thong_tin")?)?;
        let nguoi = tt.lay("nguoi").chu().unwrap_or("").to_string();
        let chia = tt.lay("chia").chu().map(|s| s.to_string());
        let ma = match tt.lay("ma") {
            J::Ds(ds2) => Some(
                ds2.iter()
                    .filter_map(|x| x.chu().map(|s| s.to_string()))
                    .collect(),
            ),
            _ => None,
        };
        let da_gop = tt.lay("da_gop").chu().unwrap_or("").to_string();
        ban.push(BanNap {
            ten_tep,
            rows,
            nguoi,
            chia,
            ma,
            da_gop,
        });
    }
    Ok(LanNap {
        token: token.to_string(),
        bang: ds[0].try_get("bang")?,
        ban,
    })
}

/// `ra_soat_chia_gop._bang`: bảng hỏi, hay bảng đầu tiên của phiên
/// (`bang or cac[0]` — KHÁC `BANG_MAC_DINH` của A1/A2: lệch nhau chỉ khi phiên
/// có bảng khác mà không có `ra_soat.xlsx`).
async fn bang_cua(g: &mut Ghi<'_>, po: &PhienOcr, bang_hoi: &str) -> Kq<String> {
    let cac = rd::cac_bang(&mut *g.kn, po.id).await?;
    if cac.is_empty() {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_bang",
            "Phiên này chưa có bảng rà soát trên máy chủ.",
            None,
        ));
    }
    if bang_hoi.is_empty() {
        Ok(cac[0].clone())
    } else if cac.iter().any(|c| c == bang_hoi) {
        Ok(bang_hoi.to_string())
    } else {
        Err(khong_co("Phiên này không có bảng rà soát tên đó."))
    }
}

/// `ra_soat_chia_gop._nap_json`: thân trả lời của lần nạp — `{token, bo_qua,
/// ban, ung_vien}`. `bo_qua`: `[{ten, ly_do}]` của bảng vừa nạp (rỗng khi bảng
/// được chấp nhận); `ban`: `{ten_tep, nguoi, so_dong, can_goc, da_gop}`;
/// `ung_vien` luôn có (rỗng khi mọi bảng đã có `chia`).
fn nap_json(n: &LanNap, bo_qua: &[(String, String)], lan_chia: &[Tu]) -> Kq<V> {
    let mut ban = Vec::new();
    for b in &n.ban {
        let mut t = Tu::default();
        o::dat(&mut t, "ten_tep", b.ten_tep.as_str());
        o::dat(&mut t, "nguoi", b.nguoi.as_str());
        o::dat(&mut t, "so_dong", o::so_dem(b.rows.len()));
        o::dat(&mut t, "can_goc", V::Dung(b.chia.is_none()));
        o::dat(&mut t, "da_gop", b.da_gop.as_str());
        ban.push(V::Tu(t));
    }
    let mut bo = Vec::new();
    for (ten, ly_do) in bo_qua {
        let mut t = Tu::default();
        o::dat(&mut t, "ten", ten.as_str());
        o::dat(&mut t, "ly_do", ly_do.as_str());
        bo.push(V::Tu(t));
    }
    let mut ra = Tu::default();
    o::dat(&mut ra, "token", n.token.as_str());
    o::dat(&mut ra, "bo_qua", V::Ds(bo));
    o::dat(&mut ra, "ban", V::Ds(ban));
    let uv = if n.ban.iter().any(|b| b.chia.is_none()) {
        ung_vien_goc(lan_chia)
    } else {
        Vec::new()
    };
    o::dat(&mut ra, "ung_vien", V::Ds(uv.into_iter().map(V::Tu).collect()));
    Ok(V::Tu(ra))
}

/// Lõi của `_nap`: kiểm bảng theo đúng thứ tự bản Python, rồi trả thân JSON
/// (đã serialize) của lần nạp.
///
/// Thứ tự kiểm: `_bang` (404) → token (409; lần nạp của bảng khác → 409) →
/// `cac_lan_chia` → tối đa 30 bảng (422) → đuôi `.xlsx` (vào `bo_qua`) →
/// `doc_bang_tra_ve` (lỗi → `bo_qua`) → `dau['phien'] != po.ma` (vào `bo_qua`)
/// → chấp nhận (xóa stale + INSERT). Không còn bảng nào dùng được → 422.
async fn nap_trong(
    g: &mut Ghi<'_>,
    kho: &Path,
    po_id: i64,
    bang_hoi: &str,
    ten_hoi: &str,
    token_hoi: Option<&str>,
    du_lieu: &[u8],
) -> Kq<Vec<u8>> {
    let po = rd::phien_ocr(&mut *g.kn, po_id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    let bang = bang_cua(g, &po, bang_hoi).await?;
    let mut n = match token_hoi {
        Some(t) if !t.is_empty() => {
            let n = lan_nap(g, &po, t).await?;
            if n.bang != bang {
                return Err(api(StatusCode::CONFLICT, "du_lieu_doi", CAU_HET_HAN, None));
            }
            n
        }
        _ => LanNap {
            token: token_moi()?,
            bang: bang.clone(),
            ban: Vec::new(),
        },
    };
    let lan_chia = cac_lan_chia(&mut *g.kn, kho, po.dia_ban_id, &po.ma).await?;
    if n.ban.len() >= SO_BANG_TOI_DA {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Mỗi lần gộp tối đa 30 bảng — chọn ít hơn.",
            Some(("truong", "tep".into())),
        ));
    }
    let ten_tep = {
        let t = py::nfc(ten_hoi).replace('\\', "/");
        let t = t.rsplit('/').next().unwrap_or_default();
        let mut t: String = t.chars().take(200).collect();
        if t.is_empty() {
            t = "bang.xlsx".to_string();
        }
        t
    };
    let mut bo_qua: Vec<(String, String)> = Vec::new();
    if !ten_tep.to_lowercase().ends_with(".xlsx") {
        bo_qua.push((ten_tep.clone(), "không phải file .xlsx".to_string()));
    } else {
        match doc_bang_tra_ve(du_lieu) {
            Err(_) => bo_qua.push((ten_tep.clone(), CAU_KHONG_DOC_DUOC.to_string())),
            Ok((rows, dau)) => {
                let phien_dau = dau
                    .as_ref()
                    .and_then(|d| d.lay("phien"))
                    .and_then(|p| p.chu())
                    .unwrap_or("None");
                if dau.is_some() && phien_dau != po.ma {
                    bo_qua.push((
                        ten_tep.clone(),
                        format!("bảng này chia từ phiên {phien_dau}, không phải phiên {}", po.ma),
                    ));
                } else {
                    // Chấp nhận: `lc` là lần chia của bảng (theo `dau['id']`, còn `_goc`);
                    // `ng` là phần trong `lc['nguoi']` có `ten` bằng `dau['nguoi']`.
                    let mut chia: Option<String> = None;
                    let mut ma: Option<HashSet<String>> = None;
                    let mut da_gop = String::new();
                    let mut nguoi = String::new();
                    if let Some(d) = &dau {
                        nguoi = d
                            .lay("nguoi")
                            .and_then(|v| v.chu())
                            .unwrap_or("")
                            .to_string();
                        if let Some(id) = d.lay("id").and_then(|v| v.chu()) {
                            if let Some(lc) =
                                lan_chia.iter().find(|lan| o::get(lan, "id").chu() == Some(id))
                            {
                                if !o::get(lc, "_goc").trong() {
                                    chia = Some(id.to_string());
                                }
                                if let Ok(ds2) = o::get(lc, "nguoi").ds() {
                                    for x in ds2 {
                                        let Ok(ng) = o::tu(x) else { continue };
                                        if o::get_chu(ng, "ten").chu().as_deref() == Some(nguoi.as_str()) {
                                            let gop = o::get(ng, "gop");
                                            if gop.co() {
                                                da_gop = chia_gop::gio_hien(gop).unwrap_or_default();
                                            }
                                            break;
                                        }
                                    }
                                }
                            }
                        }
                        ma = d
                            .lay("ma")
                            .and_then(|v| v.ds())
                            .map(|ds2| {
                                ds2.iter()
                                    .filter_map(|x| x.chu().map(|s| s.to_string()))
                                    .collect()
                            });
                    }
                    // Dọn lần nạp bỏ dở quá 2 ngày, rồi INSERT.
                    sqlx::query(
                        "DELETE FROM gop_nap_bang WHERE tao_luc < now() - interval '2 days'",
                    )
                    .execute(&mut *g.kn)
                    .await?;
                    sqlx::query(
                        "DELETE FROM gop_ket_qua_so WHERE tao_luc < now() - interval '2 days' OR token = $1",
                    )
                    .bind(&n.token)
                    .execute(&mut *g.kn)
                    .await?;
                    let mut dong = String::from("[");
                    for (i, r) in rows.iter().enumerate() {
                        if i > 0 {
                            dong.push(',');
                        }
                        dong.push_str(&dong_ra_json(r)?);
                    }
                    dong.push(']');
                    let mut thong_tin = Tu::default();
                    o::dat(&mut thong_tin, "nguoi", nguoi.as_str());
                    o::dat(
                        &mut thong_tin,
                        "chia",
                        chia.clone().map_or(V::Rong, V::Chu),
                    );
                    o::dat(
                        &mut thong_tin,
                        "ma",
                        ma.clone().map_or(V::Rong, |m| {
                            let mut ds: Vec<String> = m.into_iter().collect();
                            ds.sort();
                            V::Ds(ds.into_iter().map(V::Chu).collect())
                        }),
                    );
                    o::dat(&mut thong_tin, "da_gop", da_gop.as_str());
                    let thong_tin_s = rd::chu_json(&V::Tu(thong_tin))?;
                    sqlx::query(
                        "INSERT INTO gop_nap_bang (token, nguoi_dung_id, phien_ocr_id, bang, thu_tu, ten_tep, dong, thong_tin)
                          VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb)",
                    )
                    .bind(&n.token)
                    .bind(g.ai.nguoi_id)
                    .bind(po.id)
                    .bind(&bang)
                    .bind(i64::try_from(n.ban.len()).unwrap_or(i64::MAX))
                    .bind(&ten_tep)
                    .bind(&dong)
                    .bind(&thong_tin_s)
                    .execute(&mut *g.kn)
                    .await?;
                    n.ban.push(BanNap {
                        ten_tep,
                        rows,
                        nguoi,
                        chia,
                        ma,
                        da_gop,
                    });
                }
            }
        }
    }
    if n.ban.is_empty() {
        let cau = format!(
            "Không có bảng nào dùng được: {}",
            bo_qua
                .iter()
                .map(|(ten, ly_do)| format!("{ten} — {ly_do}"))
                .collect::<Vec<_>>()
                .join("; ")
        );
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            Some(("truong", "tep".into())),
        ));
    }
    let ra = nap_json(&n, &bo_qua, &lan_chia)?;
    Ok(rd::chu_json(&ra)?.into_bytes())
}

/// Bước (1) trong một giao dịch: xác thực, phiên, quyền sửa, kho → (người gọi,
/// id phiên đăng nhập, kho). Thứ tự kiểm như bản Python: 404/403 trước 503.
async fn kiem_nap(
    app: &UngDung,
    dau: &hyper::http::request::Parts,
    id: i64,
    kn: &mut PgConnection,
) -> Kq<(Ai, i64, PathBuf)> {
    let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, &mut *kn, false).await?;
    let ai2 = chep(&ai);
    let mut g = Ghi {
        app,
        dau,
        than: &[],
        so: vec![id],
        ma: None,
        kn,
        ai,
        phien_id,
        tho,
    };
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => {
            return Err(api(
                StatusCode::SERVICE_UNAVAILABLE,
                "chua_co_kho_tep",
                "Chưa đặt kho tệp trên máy chủ.",
                None,
            ));
        }
    };
    Ok((ai2, phien_id, kho))
}

fn chep(ai: &Ai) -> Ai {
    Ai {
        nguoi_id: ai.nguoi_id,
        email: ai.email.clone(),
        ho_ten: ai.ho_ten.clone(),
        vai: ai.vai.clone(),
        nguoi_phien_ban: ai.nguoi_phien_ban,
        thiet_bi_id: ai.thiet_bi_id,
    }
}

/// Bước (3): `nap_trong` trong giao dịch mới → thân trả lời.
async fn nap_ghi(
    app: &UngDung,
    dau: &hyper::http::request::Parts,
    id: i64,
    ai: Ai,
    phien_id: i64,
    kho: PathBuf,
    bang: String,
    ten_tep: String,
    token: Option<String>,
    du_lieu: Vec<u8>,
) -> Kq<Vec<u8>> {
    let mut gd = app.be.begin().await?;
    dat_ngu_canh(&mut gd, &ai, "tay").await?;
    let mut g = Ghi {
        app,
        dau,
        than: &[],
        so: vec![id],
        ma: None,
        kn: &mut gd,
        ai,
        phien_id,
        tho: false,
    };
    let than = nap_trong(&mut g, &kho, id, &bang, &ten_tep, token.as_deref(), &du_lieu).await?;
    gd.commit().await?;
    Ok(than)
}

enum DocThan {
    Xong(Bytes),
    QuaLon,
    Ngat,
}

/// Đọc thân theo khung: quá 30 MB giữa chừng → `QuaLon` (413), lỗi khung /
/// ngắt giữa chừng → `Ngat` (499, thân rỗng — như bản Python `_ngat`).
async fn doc_than_nap(than: Body) -> DocThan {
    use std::future::poll_fn;
    let mut than = than;
    let mut ra = Vec::new();
    loop {
        match poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
            None => return DocThan::Xong(Bytes::from(ra)),
            Some(Ok(khung)) => {
                if let Ok(d) = khung.into_data() {
                    ra.extend_from_slice(&d);
                    if ra.len() as u64 > CO_BANG_TOI_DA {
                        return DocThan::QuaLon;
                    }
                }
            }
            Some(Err(_)) => return DocThan::Ngat,
        }
    }
}

fn tra_499() -> Response<Body> {
    Response::builder()
        .status(StatusCode::from_u16(499).unwrap_or(StatusCode::BAD_GATEWAY))
        .body(Body::empty())
        .unwrap_or_else(|_| Response::new(Body::empty()))
}

/// Yêu cầu đã khớp tuyến và tuyến đang bật (`mod.rs::xu_ly`).
///
/// Ba bước như mẫu `tep_excel::xu_ly`: (1) giao dịch xác thực + phiên (404) +
/// quyền sửa (403) + kho (503) → commit; (2) nhận thân (≤ 30 MB; ngắt → 499);
/// (3) giao dịch mới: nạp bảng.
///
/// Kiểm trước (nhường Python khi không chắc — nhường luôn cho ra cùng đáp án
/// với bản Python): thiếu id, không có phiên đăng nhập, `Transfer-Encoding`,
/// không có / không parse được `Content-Length`, `Content-Length` > 30 MB,
/// tham số `bang`/`ten`/`token` lặp hay chứa NUL, chưa đặt kho tệp hay kho là
/// đường dẫn tương đối.
pub async fn xu_ly(app: &UngDung, yeu_cau: Request<Body>, id: Option<i64>) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|v| v.parse::<u64>().ok());
    let hoi: Vec<(String, String)> = form_urlencoded::parse(dau.uri.query().unwrap_or_default().as_bytes())
        .map(|(k, v)| (k.into_owned(), v.into_owned()))
        .collect();
    let lay = |k: &str| -> (Option<String>, bool) {
        let mut it = hoi.iter().filter(|(kk, _)| kk == k);
        let v = it.next().map(|(_, v)| v.clone());
        (v, it.next().is_some())
    };
    let (bang, lap_bang) = lay("bang");
    let (ten, lap_ten) = lay("ten");
    let (token, lap_token) = lay("token");
    let goc = match &app.cau_hinh.kho_tep {
        Some(p) if !p.is_relative() => Some(p.clone()),
        _ => None,
    };
    let ly_do = if id.is_none() {
        Some("thiếu id phiên")
    } else if !crate::xac_thuc::co_phien(&dau.headers) {
        Some("không có Authorization / cookie phiên")
    } else if dau.headers.contains_key(header::TRANSFER_ENCODING) {
        Some("Transfer-Encoding")
    } else if dai.is_none_or(|d| d > CO_BANG_TOI_DA) {
        Some("không có Content-Length hay quá 30 MB")
    } else if lap_bang || lap_ten || lap_token {
        Some("tham số bang/ten/token lặp")
    } else if bang.as_deref().is_some_and(|s| s.contains('\0'))
        || ten.as_deref().is_some_and(|s| s.contains('\0'))
        || token.as_deref().is_some_and(|s| s.contains('\0'))
    {
        Some("tham số có ký tự NUL")
    } else if goc.is_none() {
        Some("chưa đặt kho tệp hay kho là đường dẫn tương đối")
    } else {
        None
    };
    let (Some(id), Some(_goc), None) = (id, goc, ly_do) else {
        ghi!("{TEN} nhường Python: {}", ly_do.unwrap_or_default());
        return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
    };
    let bang = bang.unwrap_or_default();
    let ten = ten.unwrap_or_default();
    // bước (1)
    let kq = tokio::time::timeout(HAN_TUYEN, async {
        let mut gd = app.be.begin().await?;
        match kiem_nap(app, &dau, id, &mut gd).await {
            Ok(x) => Ok(gd.commit().await.map(|()| x).map_err(|_| ())),
            Err(e) => {
                let _ = gd.rollback().await;
                Err(e)
            }
        }
    })
    .await;
    let (ai, phien_id, kho) = match kq {
        Ok(Ok(Ok(x))) => x,
        Ok(Ok(Err(()))) => return loi_500(app, &dau, TEN, "commit hỏng"),
        Ok(Err(Loi::Api { status, than: t })) => {
            return tra_loi::cua_tuyen(app, &dau, status, t.to_string().into_bytes());
        }
        kq => {
            let vi = match kq {
                Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", crate::loi_api::loai_csdl(&e)),
                Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
                _ => "quá giờ".to_string(),
            };
            ghi!("{TEN} nhường Python: {vi}");
            return chuyen_tiep::chuyen(app, Request::from_parts(dau, than)).await;
        }
    };
    // bước (2): cả thân
    let du_lieu = match doc_than_nap(than).await {
        DocThan::Xong(b) => b.to_vec(),
        DocThan::QuaLon => {
            return tra_loi::loi(
                app,
                &dau.headers,
                StatusCode::PAYLOAD_TOO_LARGE,
                "tep_qua_lon",
                "Bảng lớn hơn 30 MB.",
            );
        }
        DocThan::Ngat => return tra_499(),
    };
    // bước (3)
    match tokio::time::timeout(
        HAN_TUYEN,
        nap_ghi(app, &dau, id, ai, phien_id, kho, bang, ten, token, du_lieu),
    )
    .await
    {
        Ok(Ok(than)) => tra_loi::cua_tuyen(app, &dau, StatusCode::OK, than),
        Ok(Err(Loi::Api { status, than: t })) => {
            tra_loi::cua_tuyen(app, &dau, status, t.to_string().into_bytes())
        }
        Ok(Err(e)) => {
            let vi = match &e {
                Loi::Csdl(e) => crate::loi_api::loai_csdl(e),
                _ => "nạp bảng".to_string(),
            };
            loi_500(app, &dau, TEN, &vi)
        }
        Err(_) => loi_500(app, &dau, TEN, "quá giờ nạp bảng"),
    }
}

/* -------------------------------------------------------------------------
   A6 — POST /api/v1/phien-ocr/{id}/chia-gop/so-sanh
   ------------------------------------------------------------------------- */

/// `SoSanhVao`: `token` bắt buộc; `goc` là dict thứ tự bảng → khóa bản gốc
/// (mặc định rỗng — bảng nào cũng chưa chọn gốc).
fn doc_so_sanh(g: &mut Ghi<'_>) -> Kq<(String, HashMap<String, String>)> {
    let mut t = g.than()?;
    let token_co = t.chu("token", &CHU_TU_DO);
    let token = t.bat_buoc("token", token_co);
    let goc_co = t.tu_dien_chu("goc", 0);
    let goc = t.mac_dinh("goc", goc_co, Vec::new());
    t.xong()?;
    Ok((token, goc.into_iter().collect()))
}

/// `chia_gop.doc_goc`: dòng của bảng lúc chia (`goc.xlsx` trong kho tệp).
/// Lỗi bất kỳ → bên gọi đổi thành 422 `loi_nghiep_vu`.
async fn doc_goc(kho: &Path, sha: &str) -> Kq<Vec<V>> {
    let mut f = mo_kho(kho, sha)?;
    let mut b = Vec::new();
    std::io::Read::read_to_end(&mut f, &mut b)
        .map_err(|_| Loi::Nhuong("không đọc được goc.xlsx"))?;
    let rows = doc_byte(b, "goc.xlsx", true).map_err(|_| Loi::Nhuong("không đọc được goc.xlsx"))?;
    Ok(rows.into_iter().map(V::Tu).collect())
}

/// `POST /api/v1/phien-ocr/{id}/chia-gop/so-sanh` — như Python
/// `trung_tam/routers/ra_soat_chia_gop.py::so_sanh`. Không có
/// `Idempotency-Key` (bản Python cũng không có cho tuyến này).
pub async fn so_sanh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let (token, goc) = doc_so_sanh(g)?;
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => {
            return Err(api(
                StatusCode::SERVICE_UNAVAILABLE,
                "chua_co_kho_tep",
                "Chưa đặt kho tệp trên máy chủ.",
                None,
            ));
        }
    };
    let n = lan_nap(g, &po, &token).await?;
    // Đọc lần chia trước bảng chính: `chinh_v` (chứa `Rc`) chỉ được dựng sau lần
    // await này, và `lan_chia` được đổi sang bảng tra owned rồi bỏ ngay để
    // không còn giá trị chứa `Rc` sống qua await.
    let lan_chia = cac_lan_chia(&mut *g.kn, &kho, po.dia_ban_id, &po.ma).await?;
    let mut goc_cua_lan: HashMap<String, String> = HashMap::new();
    for c in &lan_chia {
        if let (Some(id_c), Some(goc_s)) = (o::get(c, "id").chu(), o::get(c, "_goc").chu()) {
            if !goc_s.is_empty() {
                goc_cua_lan.insert(id_c.to_string(), goc_s.to_string());
            }
        }
    }
    drop(lan_chia);
    let (_, chinh, _) = rd::dong_hien_tai(&mut *g.kn, &po, &n.bang, false).await?;
    let chinh_v: Vec<V> = chinh.into_iter().map(V::Tu).collect();
    let mut da_doc: HashMap<String, Vec<V>> = HashMap::new();
    let mut rows_luu: Vec<Vec<V>> = Vec::new();
    let mut goc_luu: Vec<Vec<V>> = Vec::new();
    let mut hai_luu: Vec<bool> = Vec::new();
    let mut nhan_luu: Vec<String> = Vec::new();
    for (i, b) in n.ban.iter().enumerate() {
        let nhan = if b.nguoi.is_empty() {
            b.ten_tep.clone()
        } else {
            b.nguoi.clone()
        };
        let khoa = goc.get(&i.to_string()).map(|s| s.as_str()).unwrap_or("");
        let hai = b.chia.is_none() && khoa == NGUON_CHINH;
        let goc_rows = if hai {
            Vec::new()
        } else {
            let ma_chia = b
                .chia
                .clone()
                .or_else(|| khoa.strip_prefix("chia:").map(|s| s.to_string()))
                .unwrap_or_default();
            let Some(sha) = goc_cua_lan.get(ma_chia.as_str()) else {
                return Err(api(
                    StatusCode::UNPROCESSABLE_ENTITY,
                    "du_lieu_sai",
                    &format!(
                        "Chưa chọn bản gốc cho bảng {} — chọn bảng lúc chia, hoặc so thẳng với bảng chính.",
                        b.ten_tep
                    ),
                    Some(("truong", "goc".into())),
                ));
            };
            if let Some(d) = da_doc.get(sha.as_str()) {
                d.clone()
            } else {
                let d = doc_goc(&kho, sha).await.map_err(|_| {
                    api(
                        StatusCode::UNPROCESSABLE_ENTITY,
                        "loi_nghiep_vu",
                        "Không đọc được bảng lúc chia trên máy chủ — so thẳng với bảng chính, hoặc chia lại.",
                        None,
                    )
                })?;
                da_doc.insert(sha.to_string(), d.clone());
                d
            }
        };
        rows_luu.push(b.rows.iter().cloned().map(V::Tu).collect());
        goc_luu.push(goc_rows);
        hai_luu.push(hai);
        nhan_luu.push(nhan);
    }
    let mut ban: Vec<chia_gop::Ban<'_>> = Vec::new();
    for i in 0..n.ban.len() {
        ban.push(chia_gop::Ban {
            nhan: &nhan_luu[i],
            rows: &rows_luu[i],
            goc: if hai_luu[i] { &chinh_v } else { &goc_luu[i] },
            ma: n.ban[i]
                .ma
                .as_ref()
                .map(|m| m.iter().map(|s| s.as_str()).collect()),
            hai_chieu: hai_luu[i],
        });
    }
    let ss = chia_gop::so_sanh(&chinh_v, &ban)?;
    let can: HashSet<&str> = o::get(&ss, "xoa")
        .ds()?
        .iter()
        .filter_map(|x| o::tu(x).ok().and_then(|t| o::o_chu(t, "id").ok()))
        .collect();
    let mut chinh_map = Tu::default();
    for r in &chinh_v {
        let Ok(t) = o::tu(r) else { continue };
        if let Ok(id) = o::o_chu(t, "_id") {
            if can.contains(id) {
                o::dat(&mut chinh_map, id, r.clone());
            }
        }
    }
    let mut goi_kq = Tu::default();
    o::dat(&mut goi_kq, "kq", V::Tu(ss.clone()));
    o::dat(&mut goi_kq, "chinh", V::Tu(chinh_map));
    let kq_s = goi(&V::Tu(goi_kq))?.to_string();
    let kq = chia_gop::ket_qua_json(
        &ss,
        &nhan_luu
            .iter()
            .zip(hai_luu.iter())
            .map(|(nhan, hai)| (nhan.as_str(), *hai))
            .collect::<Vec<_>>(),
        &chinh_v,
    )?;
    let mut ra = Tu::default();
    o::dat(&mut ra, "token", n.token.as_str());
    o::dat(&mut ra, "phien", po.ma.as_str());
    o::dat(&mut ra, "bang", n.bang.as_str());
    for (k, v) in &kq.0 {
        o::dat(&mut ra, k.as_ref(), v.clone());
    }
    let than = rd::chu_json(&V::Tu(ra))?.into_bytes();
    let token = n.token.clone();
    // Giải phóng các giá trị chứa `Rc` trước lần await cuối để future là `Send`.
    drop(ban);
    drop(n);
    drop(ss);
    drop(chinh_v);
    drop(rows_luu);
    drop(goc_luu);
    drop(da_doc);
    drop(kq);
    sqlx::query(
        "INSERT INTO gop_ket_qua_so (token, kq, tao_luc) VALUES ($1, $2::jsonb, now())
          ON CONFLICT (token) DO UPDATE SET kq = EXCLUDED.kq, tao_luc = now()",
    )
    .bind(&token)
    .bind(&kq_s)
    .execute(&mut *g.kn)
    .await?;
    Ok(tra_tho(StatusCode::OK, than, false))
}

/* -------------------------------------------------------------------------
   A7 — POST /api/v1/phien-ocr/{id}/chia-gop/ghi
   ------------------------------------------------------------------------- */

/// Kết quả `_ap_dung`: thứ tự khóa khi serialize làm `tom_tat` là
/// `o, dong, them, xoa, giu_cua_nguoi_khac, co_trang_thai` (như bản Python
/// trừ `canh_bao` — `canh_bao` không serialize vào `ket_qua`).
#[derive(Serialize)]
struct KetQuaGop {
    o: i64,
    dong: i64,
    them: i64,
    xoa: i64,
    giu_cua_nguoi_khac: i64,
    co_trang_thai: bool,
    #[serde(skip_serializing)]
    canh_bao: Vec<String>,
}

/// `GhiVao`: `token` bắt buộc; `chon` là dict khóa → chữ hay bool (không dùng
/// `Than::tu_dien_chu` vì bool bị từ chối — đọc thô rồi tự parse; giá trị
/// khác chữ/bool → nhường Python).
fn doc_ghi(g: &mut Ghi<'_>) -> Kq<(String, Tu)> {
    let mut t = g.than()?;
    let token_co = t.chu("token", &CHU_TU_DO);
    let token = t.bat_buoc("token", token_co);
    let mut chon = Tu::default();
    if let Some(tho) = t.tho_gt("chon") {
        let v: serde_json::Value = serde_json::from_str(tho.get())
            .map_err(|_| Loi::Nhuong("chon không phải đối tượng JSON"))?;
        let m = v
            .as_object()
            .ok_or_else(|| Loi::Nhuong("chon không phải đối tượng"))?;
        for (k, w) in m {
            if k.contains('\0') {
                return Err(Loi::Nhuong("khóa chon có NUL"));
            }
            match w {
                serde_json::Value::String(s) => o::dat(&mut chon, k, s.as_str()),
                serde_json::Value::Bool(b) => o::dat(&mut chon, k, V::Dung(*b)),
                _ => return Err(Loi::Nhuong("giá trị chon không phải chữ hay bool")),
            }
        }
    }
    t.xong()?;
    Ok((token, chon))
}

/// `ra_soat_chia_gop._lay_ket_qua_so`: kết quả so của lần nạp, lấy ra khỏi
/// bảng (`DELETE ... RETURNING` — hai lệnh ghi cùng lúc chỉ một lệnh có) →
/// None khi không còn. Trả `(kq, chinh)`: `kq` là kết quả `so_sanh` của lõi,
/// `chinh` là `{id dòng: dòng lúc so}` của các dòng đề xuất xóa.
async fn lay_ket_qua_so(g: &mut Ghi<'_>, token: &str) -> Kq<Option<(Tu, HashMap<String, Tu>)>> {
    let kq: Option<String> = sqlx::query_scalar(
        "DELETE FROM gop_ket_qua_so WHERE token = $1 RETURNING kq::text",
    )
    .bind(token)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(kq) = kq else { return Ok(None) };
    let j = J::doc(&kq)?;
    let v = mo_goi(&j)?;
    let t = o::tu(&v)?;
    let kq_tu = o::tu(o::get(t, "kq"))?.clone();
    let mut chinh = HashMap::new();
    if let Ok(chinh_tu) = o::tu(o::get(t, "chinh")) {
        for (k, w) in &chinh_tu.0 {
            if let Ok(r) = o::tu(w) {
                chinh.insert(k.to_string(), r.clone());
            }
        }
    }
    Ok(Some((kq_tu, chinh)))
}

/// `chia_gop.danh_dau_da_gop` bản máy chủ: ghi giờ gộp (`luc`, giờ ISO không
/// phần lẻ giây) vào `chia.json` của các lần chia vừa gộp (bỏ khóa `_goc`
/// trước khi ghi lại — dựng lại `Tu` mới vì `Tu` không có hàm xóa khóa).
async fn danh_dau_da_gop(
    g: &mut Ghi<'_>,
    kho: &Path,
    po: &PhienOcr,
    da_gop: &HashSet<(String, String)>,
) -> Kq<()> {
    let luc = bay_gio().format("%Y-%m-%dT%H:%M:%S").to_string();
    for c in cac_lan_chia(&mut *g.kn, kho, po.dia_ban_id, &po.ma).await? {
        let Some(id) = o::get(&c, "id").chu().map(|s| s.to_string()) else {
            continue;
        };
        let doi = match o::get(&c, "nguoi").ds() {
            Ok(ds) => ds.iter().any(|x| {
                o::tu(x).is_ok_and(|ng| {
                    o::get_chu(ng, "ten")
                        .chu()
                        .is_some_and(|ten| da_gop.contains(&(id.clone(), ten.to_string())))
                })
            }),
            Err(_) => false,
        };
        if !doi {
            continue;
        }
        let mut moi = Tu::default();
        for (k, v) in &c.0 {
            if k.as_ref() == "_goc" {
                continue;
            }
            if k.as_ref() == "nguoi" {
                if let Ok(ds) = v.ds() {
                    let mut nguoi: Vec<V> = Vec::new();
                    for x in ds {
                        let Ok(ng) = o::tu(x) else {
                            nguoi.push(x.clone());
                            continue;
                        };
                        let mut ng_moi = ng.clone();
                        if o::get_chu(ng, "ten")
                            .chu()
                            .is_some_and(|ten| da_gop.contains(&(id.clone(), ten.to_string())))
                        {
                            o::dat(&mut ng_moi, "gop", luc.as_str());
                        }
                        nguoi.push(V::Tu(ng_moi));
                    }
                    o::dat(&mut moi, "nguoi", V::Ds(nguoi));
                    continue;
                }
            }
            o::dat(&mut moi, k.as_ref(), v.clone());
        }
        let mut chu = String::new();
        viet_json_1(&V::Tu(moi), &mut chu, 0)?;
        let (sha, co) = nhap_noi_dung(kho, chu.as_bytes())?;
        let id_tep = tep_id(&mut *g.kn, &sha, co).await?;
        ghi_tep_dia_ban(
            &mut *g.kn,
            po.dia_ban_id,
            &format!("dot/{}/{}/{}/{}", po.ma, THU_MUC, id, TEP_CHIA),
            id_tep,
            Some(g.ai.nguoi_id),
        )
        .await?;
    }
    Ok(())
}

/// `ra_soat_chia_gop._ap_dung`: ghi kết quả gộp vào bảng chung, kiểm từng ô
/// với giá trị đang có. `theo_id`: `{id dòng: (bản ghi, dòng lúc này)}` từ
/// `rd::dong_hien_tai(..., khoa=true)` — mọi dòng đã khóa `FOR UPDATE` nên
/// không còn lệch `phien_ban` (khác `_ghi_thay_doi` của tuyến lưu thường).
#[allow(clippy::too_many_lines)]
async fn ap_dung(
    g: &mut Ghi<'_>,
    po: &PhienOcr,
    bang: &str,
    kq: &Tu,
    chinh_luc_so: &HashMap<String, Tu>,
    chon: &Tu,
) -> Kq<KetQuaGop> {
    let (ban_ghi, dong, theo_id) = rd::dong_hien_tai(&mut *g.kn, po, bang, true).await?;
    let lua = |it: &Tu| o::hoac(o::get(chon, o::o_chu(it, "khoa").unwrap_or_default()), o::get(it, "chon")).clone();
    let mut ds_xoa: Vec<Tu> = Vec::new();
    for x in o::get(kq, "xoa").ds()? {
        let x = o::tu(x)?;
        if lua(x).chu() == Some(LOAI_XOA) {
            ds_xoa.push(x.clone());
        }
    }
    let bo: HashSet<&str> = ds_xoa
        .iter()
        .filter_map(|x| o::o_chu(x, "id").ok())
        .collect();
    let (mut canh_bao, mut giu, mut co_tt) = (Vec::new(), 0_i64, false);
    // --- ô sửa: gom theo dòng, chỉ ô mà CSDL còn đúng giá trị lúc so
    let mut thay: HashMap<String, Tu> = HashMap::new();
    for it in o::get(kq, "o").ds()? {
        let it = o::tu(it)?;
        let c = lua(it);
        let id = o::o_chu(it, "id")?;
        let cot = o::o_chu(it, "cot")?;
        if c.chu() == Some(NGUON_CHINH) || bo.contains(id) {
            continue;
        }
        let ban_it = o::tu(o::get(it, "ban"))?;
        let hop_le = c.chu() == Some(NGUON_GOC)
            || c.chu()
                .is_some_and(|k| ban_it.0.iter().any(|(kk, _)| kk.as_ref() == k));
        if !hop_le {
            return Err(api(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &format!("Lựa chọn không hợp lệ cho {id} · {}.", nhan_cot(cot)),
                Some(("truong", "chon".into())),
            ));
        }
        let v = if c.chu() == Some(NGUON_GOC) {
            o::get(it, "goc")
        } else {
            o::get(ban_it, c.chu().unwrap_or_default())
        };
        if chia_gop::bang_nhau(v, o::get(it, "chinh"))? {
            continue;
        }
        let Some((_, hien_dong)) = theo_id.get(id) else {
            canh_bao.push(format!(
                "Không sửa {id} · {}: dòng vừa bị xóa khỏi bảng.",
                nhan_cot(cot)
            ));
            continue;
        };
        let dang_co = chia_gop::gia_tri(hien_dong, cot);
        if chia_gop::bang_nhau(dang_co, v)? {
            continue;
        }
        if !chia_gop::bang_nhau(dang_co, o::get(it, "chinh"))? {
            giu += 1;
            canh_bao.push(format!(
                "Không sửa {id} · {}: {} (\"{}\").",
                nhan_cot(cot),
                CAU_NGUOI_KHAC,
                chia_gop::chu_hien(dang_co)?
            ));
            continue;
        }
        if cot == "_trang_thai" && !rd::STATUSES.contains(&v.chu().unwrap_or_default()) {
            canh_bao.push(format!(
                "Không sửa {id} · {}: \"{}\" không phải trạng thái rà soát.",
                nhan_cot(cot),
                chia_gop::chu_hien(v)?
            ));
            continue;
        }
        o::dat(thay.entry(id.to_string()).or_default(), cot, v.clone());
        co_tt = co_tt || (cot == "_trang_thai" && v.chu() != Some(rd::STATUS_CHUA));
    }
    let mut so_o = 0_i64;
    for (ma_dong, thay_doi) in &thay {
        let (bg, _) = theo_id.get(ma_dong).ok_or(NHUONG)?;
        let kh = ke_hoach_ghi(bg, thay_doi, &[])?;
        let moi = ghi_thay_doi(g, bg, po, kh).await?;
        let cung = rd::cung_ho_so(&mut *g.kn, &moi, false).await?;
        let (dong_raw, _) = ra_dong_va_don(hien(&moi, &cung), &cung)?;
        g.phat("sua", rd::DOI_TUONG, moi.id, po.dia_ban_id, &SuKien::moi(&moi, Some(&dong_raw)))
            .await?;
        so_o += i64::try_from(thay_doi.0.len()).unwrap_or(0);
    }
    // --- dòng thêm
    let mut ma_dong_co: HashMap<String, Vec<String>> = HashMap::new();
    for b in &ban_ghi {
        ma_dong_co
            .entry(b.ma_ho_so.clone())
            .or_default()
            .push(b.ma_dong.clone());
    }
    let mut so_them = 0_i64;
    for t in o::get(kq, "them").ds()? {
        let t = o::tu(t)?;
        // `chon.get(khóa, True) is False` của bản Python: chỉ bool False mới bỏ.
        if let V::Dung(false) = o::get(chon, o::o_chu(t, "khoa")?) {
            continue;
        }
        let r = o::tu(o::get(t, "dong"))?;
        let tt = o::get_chu(r, "_trang_thai");
        let tt = if rd::STATUSES.contains(&tt.chu().unwrap_or_default()) {
            tt.chu().unwrap_or_default().to_string()
        } else {
            rd::STATUS_CHUA.to_string()
        };
        let ma_hs = o::get_chu(r, "_ma_ho_so").chu().unwrap_or_default().to_string();
        let ds_ma = ma_dong_co.entry(ma_hs.clone()).or_default();
        let ma_dong_moi = rd::ma_dong_tay(&ma_hs, ds_ma.iter().map(|s| s.as_str()))?;
        let ghi_chu = py::cat(&py::nfc(&chia_gop::gia_tri(r, "_ghi_chu").str()?)).to_string();
        let gia_tri = rd::gia_tri_tu_dong(r)?;
        let mut may = Tu::default();
        o::dat(&mut may, "_rel", rd::REL_THEM_TAY);
        for k in ["_file_gcn", "_file_gt"] {
            if let Some(v) = o::get(r, k).chu().filter(|s| !s.is_empty()) {
                o::dat(&mut may, k, v);
            }
        }
        let moi_id: i64 = sqlx::query_scalar(
            "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri, may)
             VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb) RETURNING id",
        )
        .bind(po.id)
        .bind(bang)
        .bind(&ma_dong_moi)
        .bind(&ma_hs)
        .bind(&tt)
        .bind(&ghi_chu)
        .bind(rd::chu_json(&gia_tri)?)
        .bind(rd::chu_json(&V::Tu(may))?)
        .fetch_one(&mut *g.kn)
        .await?;
        let moi = rd::mot(&mut *g.kn, moi_id).await?.ok_or(NHUONG)?;
        ds_ma.push(moi.ma_dong.clone());
        g.nhat_ky(NhatKy::<Rong, _> {
            hanh_dong: "them",
            doi_tuong: rd::DOI_TUONG,
            doi_tuong_id: Some(moi.id.to_string()),
            truoc: None,
            sau: Some(rd::tho(rd::chu_json(&moi.anh())?)?),
            dia_ban_id: Some(po.dia_ban_id),
        })
        .await?;
        let cung = rd::cung_ho_so(&mut *g.kn, &moi, false).await?;
        let (dong_raw, _) = ra_dong_va_don(hien(&moi, &cung), &cung)?;
        g.phat("them", rd::DOI_TUONG, moi.id, po.dia_ban_id, &SuKien::moi(&moi, Some(&dong_raw)))
            .await?;
        so_them += 1;
        co_tt = co_tt || tt != rd::STATUS_CHUA;
    }
    // --- dòng xóa: không xóa dòng vừa bị sửa sau lúc so, không xóa dòng máy đọc cuối cùng của hồ sơ
    let mut con: HashMap<String, V> = dong.iter().map(|d| (o::o_chu(d, "_id").unwrap_or_default().to_string(), V::Tu(d.clone()))).collect();
    let mut so_xoa = 0_i64;
    for x in &ds_xoa {
        let id = o::o_chu(x, "id")?;
        let Some((hien_bg, hien_dong)) = theo_id.get(id) else {
            continue;
        };
        let cu = chinh_luc_so.get(id);
        let vua_sua = cu.is_none()
            || cot_so().iter().any(|c| {
                !chia_gop::bang_nhau(chia_gop::gia_tri(hien_dong, c), chia_gop::gia_tri(cu.unwrap(), c))
                    .unwrap_or(false)
            });
        if vua_sua {
            giu += 1;
            canh_bao.push(format!("Không xóa dòng {id}: {CAU_NGUOI_KHAC}."));
            continue;
        }
        let con_ds: Vec<V> = con.values().cloned().collect();
        let con_row = con.get(id).ok_or(NHUONG)?;
        if let Some(ly_do) = rs_core::ly_do_khong_xoa(&con_ds, o::tu(con_row)?)? {
            canh_bao.push(format!("Không xóa dòng {id}: {ly_do}"));
            continue;
        }
        let bg = xoa_dong(g, hien_bg.id, hien_bg.phien_ban).await?;
        g.nhat_ky(NhatKy::<_, Rong> {
            hanh_dong: "xoa",
            doi_tuong: rd::DOI_TUONG,
            doi_tuong_id: Some(bg.id.to_string()),
            truoc: Some(rd::tho(rd::chu_json(&bg.anh())?)?),
            sau: None,
            dia_ban_id: Some(po.dia_ban_id),
        })
        .await?;
        g.phat("xoa", rd::DOI_TUONG, bg.id, po.dia_ban_id, &SuKien::moi(&bg, None))
            .await?;
        con.remove(id);
        so_xoa += 1;
    }
    Ok(KetQuaGop {
        o: so_o,
        dong: i64::try_from(thay.len()).unwrap_or(0),
        them: so_them,
        xoa: so_xoa,
        giu_cua_nguoi_khac: giu,
        co_trang_thai: co_tt,
        canh_bao,
    })
}

/// `dong_bo.xoa` cho A7: khóa dòng theo `phien_ban` rồi xóa, trả bản ghi vừa
/// xóa (đã khóa mọi dòng của bảng bằng `FOR UPDATE` nên `phien_ban` không
/// thể lệch — không còn thì nhường Python).
async fn xoa_dong(g: &mut Ghi<'_>, id: i64, phien_ban: i32) -> Kq<BanGhi> {
    let r = sqlx::query(
        "DELETE FROM ra_soat_dong WHERE id = $1 AND phien_ban = $2 RETURNING
          id, phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri::text AS gia_tri, may::text AS may, phien_ban",
    )
    .bind(id)
    .bind(phien_ban)
    .fetch_optional(&mut *g.kn)
    .await?;
    match r {
        Some(r) => BanGhi::doc(&r),
        None => Err(Loi::Nhuong("dòng rà soát vừa biến mất — gửi lại")),
    }
}

/// `POST /api/v1/phien-ocr/{id}/chia-gop/ghi` — như Python
/// `trung_tam/routers/ra_soat_chia_gop.py::ghi`.
pub async fn ghi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let (token, chon) = doc_ghi(g)?;
    // `chon` chứa `Rc` nên không để sống qua await: giữ dạng chuỗi JSON (Send)
    // rồi dựng lại sau lần await cuối trước khi dùng. `chon` chỉ có chữ/bool
    // nên `chu_json` không lỗi ngày như với dòng rà soát.
    let chon_s = rd::chu_json(&V::Tu(chon))?;
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => {
            return Err(api(
                StatusCode::SERVICE_UNAVAILABLE,
                "chua_co_kho_tep",
                "Chưa đặt kho tệp trên máy chủ.",
                None,
            ));
        }
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    // `lich_su.dat(phien, nguon='gop')`: đặt ngữ cảnh giao dịch (chỉ đổi nguồn,
    // giữ người/lượt) — phải làm sau `lap_lai` để không ghi đè nguồn của lần
    // gửi lại.
    sqlx::query("SELECT set_config('banin.nguon', 'gop', true)")
        .execute(&mut *g.kn)
        .await?;
    let n = lan_nap(g, &po, &token).await?;
    let Some((kq_ss, chinh_luc_so)) = lay_ket_qua_so(g, &n.token).await? else {
        return Err(api(StatusCode::CONFLICT, CHUA_SO_SANH, CAU_CHUA_SO, None));
    };
    if let Some(tl) = chan_ep_chay_lai(g, &po, &n.bang).await? {
        return Ok(tl);
    }
    let j = J::doc(&chon_s)?;
    let v = mo_goi(&j)?;
    let chon = o::tu(&v)?.clone();
    let thieu = chia_gop::chua_chon(&kq_ss, &chon)?;
    if !thieu.is_empty() {
        // Thân JSON giữ thứ tự khóa `loi, ma, truong, thieu` như
        // `LoiApi.than()` của bản Python; `huy=true` để rollback khôi phục
        // kết quả so đã xóa ở trên.
        let than = serde_json::json!({
            "loi": format!("Còn {} chỗ xung đột chưa chọn — chọn hết rồi ghi.", thieu.len()),
            "ma": "du_lieu_sai",
            "truong": "chon",
            "thieu": thieu.into_iter().take(50).collect::<Vec<_>>(),
        });
        return Ok(tra_tho(
            StatusCode::UNPROCESSABLE_ENTITY,
            serde_json::to_vec(&than).map_err(|_| Loi::Nhuong("không viết được JSON"))?,
            true,
        ));
    }
    let kq = ap_dung(g, &po, &n.bang, &kq_ss, &chinh_luc_so, &chon).await?;
    let mut da_gop = HashSet::new();
    for b in &n.ban {
        if let Some(chia) = &b.chia {
            da_gop.insert((chia.clone(), b.nguoi.clone()));
        }
    }
    danh_dau_da_gop(g, &kho, &po, &da_gop).await?;
    let mut ban_sau: Vec<BanSau<'_>> = Vec::new();
    for b in &n.ban {
        ban_sau.push(BanSau {
            ten_tep: &b.ten_tep,
            nguoi: &b.nguoi,
            chia: b.chia.as_deref(),
        });
    }
    let mut canh_bao_log: Vec<String> = kq.canh_bao.clone();
    if let Ok(canh_bao_ss) = o::get(&kq_ss, "canh_bao").ds() {
        for c in canh_bao_ss {
            if let Ok(s) = c.str() {
                canh_bao_log.push(s);
            }
        }
    }
    canh_bao_log.truncate(100);
    let sau = SauGop {
        phien: &po.ma,
        bang: &n.bang,
        ban: ban_sau,
        ket_qua: &kq,
        canh_bao: canh_bao_log,
    };
    g.nhat_ky(NhatKy::<Rong, _> {
        hanh_dong: "gop",
        doi_tuong: "ra_soat_bang",
        doi_tuong_id: Some(po.id.to_string()),
        truoc: None,
        sau: Some(&sau),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    let da_hen = kq.co_trang_thai && hen_so_nen(g, &po, &n.bang).await?;
    sqlx::query("DELETE FROM gop_nap_bang WHERE token = $1")
        .bind(&n.token)
        .execute(&mut *g.kn)
        .await?;
    let so_nen = rd::cau_so_nen(&mut *g.kn, &po, &n.bang).await?;
    let mut phan: Vec<String> = Vec::new();
    if kq.o > 0 {
        phan.push(format!("sửa {} ô của {} dòng", kq.o, kq.dong));
    }
    if kq.them > 0 {
        phan.push(format!("thêm {} dòng", kq.them));
    }
    if kq.xoa > 0 {
        phan.push(format!("xóa {} dòng", kq.xoa));
    }
    let thong_bao = if phan.is_empty() {
        "Không có gì phải ghi — bảng chính đã đủ.".to_string()
    } else {
        format!("Đã gộp vào {}: {}.", n.bang, phan.join(", "))
    };
    let ra = RaGhi {
        thong_bao,
        ket_qua: &kq,
        canh_bao: &kq.canh_bao,
        so_nen,
        da_hen_so_nen: da_hen,
    };
    g.tra_lap(&lap, StatusCode::OK, &ra).await
}

/// Thân 200 của A7 — thứ tự khóa như bản Python.
#[derive(Serialize)]
struct RaGhi<'a> {
    thong_bao: String,
    ket_qua: &'a KetQuaGop,
    canh_bao: &'a [String],
    so_nen: Option<String>,
    da_hen_so_nen: bool,
}

/// `sau` của dòng nhật ký `gop`.
#[derive(Serialize)]
struct SauGop<'a> {
    phien: &'a str,
    bang: &'a str,
    ban: Vec<BanSau<'a>>,
    ket_qua: &'a KetQuaGop,
    canh_bao: Vec<String>,
}

/// Một bảng trong `sau` của dòng nhật ký `gop`.
#[derive(Serialize)]
struct BanSau<'a> {
    ten_tep: &'a str,
    nguoi: &'a str,
    chia: Option<&'a str>,
}

/* -------------------------------------------------------------------------
   Bản sao từ `tuyen_ghi/ra_soat.rs` (không dùng chung được: `GhiDong` /
   `SuKien` có trường không pub; tác giả A2 cũng sao `chan_ep_chay_lai` /
   `tra_tho` với cùng lý do). Các hàm chỉ cần gọi, không cần đọc trường
   (`rd::dong_hien_tai` dùng thẳng `rd::ra_dong` + `rd::chu_json` +
   `rd::tho`), xem GHI-CHU.md §4.1.
   ------------------------------------------------------------------------- */

/// Bản ghi `bg` như vừa đọc lại cùng các dòng của hồ sơ (identity map của
/// SQLAlchemy: câu đọc `cung_ho_so` làm mới cả `bg`).
fn hien<'a>(bg: &'a BanGhi, cung: &'a [BanGhi]) -> &'a BanGhi {
    cung.iter().find(|x| x.id == bg.id).unwrap_or(bg)
}

/// `RS.ra_dong(bg, cung)` ra chữ JSON kèm `la_dong_don` của dòng.
fn ra_dong_va_don(bg: &BanGhi, cung: &[BanGhi]) -> Kq<(Box<RawValue>, bool)> {
    let t = tokio::task::block_in_place(|| rd::ra_dong(bg, &rd::cac_dong(cung)?))?;
    let don = matches!(t.lay("la_dong_don"), Some(V::Dung(true)));
    Ok((rd::tho(rd::chu_json(&V::Tu(t))?)?, don))
}

/// `routers/ra_soat._du_lieu_su_kien`.
#[derive(Serialize)]
struct SuKien<'a> {
    phien_ocr_id: i64,
    bang: &'a str,
    id: i64,
    ma_dong: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    dong: Option<&'a RawValue>,
}

impl<'a> SuKien<'a> {
    fn moi(bg: &'a BanGhi, dong: Option<&'a RawValue>) -> Self {
        SuKien {
            phien_ocr_id: bg.phien_ocr_id,
            bang: &bg.bang,
            id: bg.id,
            ma_dong: &bg.ma_dong,
            dong,
        }
    }
}

/// Lệnh ghi một dòng (`routers/ra_soat._ghi_thay_doi`, phần không đụng CSDL):
/// cột sẽ đặt + trước / sau cho nhật ký, dạng chữ.
struct GhiDong {
    trang_thai: Option<String>,
    ghi_chu: Option<String>,
    may: Option<String>,
    gia_tri: String,
    truoc: String,
    sau: String,
}

/// `vang_lai` (khôi phục): cột trước lần sửa thuộc nhóm "bảng không có" — ô
/// trống lại thì lại vắng.
fn ke_hoach_ghi(bg: &BanGhi, doi: &Tu, vang_lai: &[String]) -> Kq<GhiDong> {
    let rd::J::Tu(_) = &bg.gia_tri else {
        return Err(NHUONG);
    };
    let V::Tu(mut gia_tri) = bg.gia_tri.v() else {
        return Err(NHUONG);
    };
    let (mut truoc, mut sau) = (Tu::default(), Tu::default());
    truoc.dat("ma_dong", bg.ma_dong.as_str());
    let (mut trang_thai, mut ghi_chu) = (None, None);
    for (k, v) in &doi.0 {
        match k.as_ref() {
            "_trang_thai" => {
                truoc.dat("trang_thai", bg.trang_thai.as_str());
                sau.dat("trang_thai", v.clone());
                trang_thai = Some(v.str()?);
            }
            "_ghi_chu" => {
                truoc.dat("ghi_chu", bg.ghi_chu.as_str());
                sau.dat("ghi_chu", v.clone());
                ghi_chu = Some(v.str()?);
            }
            k => {
                let moi = rd::ma_hoa(v)?;
                o::dat(&mut truoc, k, gia_tri.lay(k).cloned().unwrap_or(V::Rong));
                o::dat(&mut sau, k, moi.clone().unwrap_or(V::Rong));
                match moi {
                    None => gia_tri.0.retain(|(x, _)| x != k),
                    Some(m) => o::dat(&mut gia_tri, k, m),
                }
            }
        }
    }
    let cu: Vec<&str> = bg.khong_cot()?;
    let co = |c: &str| gia_tri.lay(c).is_some();
    let mut vang: Vec<&str> = cu.iter().copied().filter(|c| !co(c)).collect();
    if vang_lai.iter().any(|c| !vang.contains(&c.as_str())) {
        vang = rs_core::DATA_COLUMNS
            .iter()
            .map(|x| x.0)
            .filter(|c| vang.contains(c) || (vang_lai.iter().any(|x| x == c) && !co(c)))
            .collect();
    }
    let may = if vang == cu {
        None
    } else {
        let V::Tu(mut m) = bg.may.v() else {
            return Err(NHUONG);
        };
        m.0.retain(|(k, _)| k != rd::KHONG_COT);
        if !vang.is_empty() {
            m.0.push((rd::KHONG_COT.into(), o::ds_chu(vang.iter().copied())));
        }
        Some(rd::chu_json(&V::Tu(m))?)
    };
    Ok(GhiDong {
        trang_thai,
        ghi_chu,
        may,
        gia_tri: rd::chu_json(&V::Tu(gia_tri))?,
        truoc: rd::chu_json(&V::Tu(truoc))?,
        sau: rd::chu_json(&V::Tu(sau))?,
    })
}

/// `routers/ra_soat._ghi_thay_doi`, bản đơn giản hóa cho A7: mọi dòng của bảng
/// đã khóa `FOR UPDATE` trong `dong_hien_tai(..., khoa=true)` nên `phien_ban`
/// không thể lệch — KHÔNG có nhánh 409; UPDATE không trúng dòng nào → nhường
/// ("dòng rà soát vừa biến mất — gửi lại").
async fn ghi_thay_doi(g: &mut Ghi<'_>, bg: &BanGhi, po: &PhienOcr, kh: GhiDong) -> Kq<BanGhi> {
    let id: Option<i64> = sqlx::query_scalar(
        "UPDATE ra_soat_dong SET trang_thai = coalesce($3, trang_thai), ghi_chu = coalesce($4, ghi_chu),
                may = coalesce($5::jsonb, may), gia_tri = $6::jsonb, phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING id",
    )
    .bind(bg.id)
    .bind(i64::from(bg.phien_ban))
    .bind(&kh.trang_thai)
    .bind(&kh.ghi_chu)
    .bind(&kh.may)
    .bind(&kh.gia_tri)
    .fetch_optional(&mut *g.kn)
    .await?;
    if id.is_none() {
        return Err(Loi::Nhuong("dòng rà soát vừa biến mất — gửi lại"));
    }
    let moi = rd::mot(&mut *g.kn, bg.id).await?.ok_or(NHUONG)?;
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: rd::DOI_TUONG,
        doi_tuong_id: Some(bg.id.to_string()),
        truoc: Some(rd::tho(kh.truoc)?),
        sau: Some(rd::tho(kh.sau)?),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    Ok(moi)
}

/// `so_nen.hen`: hẹn ghi sổ theo dõi cho (phiên, bảng) → true khi có việc sẽ
/// ghi (false: phiên không ghi sổ nền).
async fn hen_so_nen(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str) -> Kq<bool> {
    if !rd::bat_so_nen(&mut *g.kn, po).await? {
        return Ok(false);
    }
    let khoa = rd::khoa_so_nen(po.id, bang);
    let v = sqlx::query(
        "SELECT id, trang_thai, jsonb_typeof(tham_so) = 'object' AS dict FROM viec
          WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam') FOR UPDATE",
    )
    .bind(po.dia_ban_id)
    .bind(&khoa)
    .fetch_optional(&mut *g.kn)
    .await?;
    match v {
        None => tao_viec_so_nen(g, po, bang, &khoa).await?,
        Some(v) if v.try_get::<String, _>("trang_thai")? == "cho" => {
            sqlx::query(
                "UPDATE viec SET khong_truoc = least(now() + make_interval(secs => $2), tao_luc + make_interval(secs => $3)) WHERE id = $1",
            )
            .bind(v.try_get::<i64, _>("id")?)
            .bind(rd::GOM_GIAY as f64)
            .bind(rd::GOM_TOI_DA as f64)
            .execute(&mut *g.kn)
            .await?;
        }
        Some(v) => {
            // lượt đang chạy đã đọc bảng trước lần lưu này: xong thì hẹn thêm một lượt
            if !v.try_get::<bool, _>("dict")? {
                return Err(NHUONG);
            }
            sqlx::query("UPDATE viec SET tham_so = tham_so || '{\"lai\": true}'::jsonb WHERE id = $1")
                .bind(v.try_get::<i64, _>("id")?)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    Ok(true)
}

/// `viec.tao` (một lớp savepoint như `begin_nested`): người khác vừa hẹn đúng
/// lúc này (trùng khóa) thì thôi — việc của họ đọc cả lần lưu này.
async fn tao_viec_so_nen(g: &mut Ghi<'_>, po: &PhienOcr, bang: &str, khoa: &str) -> Kq<()> {
    sqlx::query("SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
    let id = sqlx::query_scalar::<_, i64>(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, phien_ocr_id, khoa_trung, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3::jsonb, $4, $5, $6, now() + make_interval(secs => $7)) RETURNING id",
    )
    .bind(po.dia_ban_id)
    .bind(rd::LOAI_SO_NEN)
    .bind(serde_json::json!({ "bang": bang }).to_string())
    .bind(po.id)
    .bind(khoa)
    .bind(g.ai.nguoi_id)
    .bind(rd::GOM_GIAY as f64)
    .fetch_one(&mut *g.kn)
    .await;
    match id {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
            let viec = rd::viec_json(&mut *g.kn, id).await?;
            g.phat("them", "viec", id, po.dia_ban_id, &viec).await
        }
        Err(e) if super::vi_pham_rang_buoc(&e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT banin_hen_so_nen").execute(&mut *g.kn).await?;
            let co: bool = sqlx::query_scalar(
                "SELECT EXISTS (SELECT 1 FROM viec WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam'))",
            )
            .bind(po.dia_ban_id)
            .bind(khoa)
            .fetch_one(&mut *g.kn)
            .await?;
            if co { Ok(()) } else { Err(Loi::Csdl(e)) }
        }
        Err(e) => Err(Loi::Csdl(e)),
    }
}

// ------------------------------------------------------------------------------------------------------------ A4: cấp vé tải ZIP
/// `VeTaiVao.phan`: chữ, 1–200 ký tự như pydantic `Field(min_length=1, max_length=200)`.
const CHU_PHAN: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};

/// `ve_tai.cap` cho vé chia/gộp — bản sao của `tuyen_ghi/ve_tai.rs::cap` với loại vé `zip_chia`
/// (đặt tên riêng `cap_ve_chia` để khỏi đụng khi ghép vào `chia_gop.rs`).
async fn cap_ve_chia(g: &mut Ghi<'_>, du_lieu: &serde_json::Value) -> Kq<String> {
    sqlx::query("DELETE FROM ve_tai WHERE bam IN (SELECT bam FROM ve_tai WHERE het_han_luc < clock_timestamp() FOR UPDATE SKIP LOCKED)")
        .execute(&mut *g.kn)
        .await?;
    let ve = URL_SAFE_NO_PAD.encode(ngau_nhien::<32>()?);
    let bam: String = Sha256::digest(ve.as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    sqlx::query("INSERT INTO ve_tai (bam, loai, du_lieu, het_han_luc) VALUES ($1, $2, $3, clock_timestamp() + make_interval(secs => $4))")
        .bind(&bam)
        .bind(LOAI_VE)
        .bind(Json(du_lieu))
        .bind(HAN_VE_GIAY as f64)
        .execute(&mut *g.kn)
        .await?;
    Ok(ve)
}

/// POST /api/v1/phien-ocr/{id}/chia-gop/{ma_chia}/ve-tai — quyền `sửa`.
/// Bảng trong ZIP dựng lại mỗi lần sẽ khác giờ trong file xlsx: gói dựng một lần ở đây và giữ trong
/// vé, để lần tải tiếp ra đúng từng byte của lần tải đầu.
pub async fn cap_ve_tai(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        duong: String,
        ten: &'a str,
        co: u64,
        het_han_giay: i64,
    }
    let id = g.id()?;
    let ma_chia = g.ma()?.to_string();
    let mut t = g.than()?;
    let phan_co = t.chu("phan", &CHU_PHAN);
    let phan = t.bat_buoc("phan", phan_co);
    t.xong()?;
    let Some(po) = doc_phien_chia(&mut *g.kn, id).await? else {
        return Err(khong_co("Không có phiên OCR này."));
    };
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp (Python trả 503)")),
    };
    let gc = goi_chia(&mut *g.kn, &kho, &po, &ma_chia, &phan).await?;
    let du_lieu = serde_json::json!({
        "nguoi_id": g.ai.nguoi_id,
        "phien_ocr_id": po.id,
        "ma_chia": ma_chia,
        "phan": gc.ten_phan,
        "goi": gc.goi.ra_json(),
        "thieu": gc.thieu.iter().take(50).collect::<Vec<_>>(),
    });
    let ve = cap_ve_chia(g, &du_lieu).await?;
    tra(
        StatusCode::OK,
        &Ra {
            duong: format!("/api/v1/tai-zip-chia/{ve}"),
            ten: &gc.ten_zip,
            co: gc.goi.co,
            het_han_giay: HAN_VE_GIAY,
        },
    )
}
