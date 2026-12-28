//! routers/tho.py — Bước 1 của trang Chạy bước Excel trên máy chủ: kiểm lựa chọn + câu cảnh báo (`POST /dia-ban/{id}/buoc-1/kiem`,
//! quyền xem, không ghi gì) và xếp việc `buoc_1` (`POST /dia-ban/{id}/buoc-1`, quyền sửa — máy làm việc của máy chủ nhận ngay). Cùng quy
//! tắc với may_tho.tham_so_buoc_1 / canh_bao_buoc_1 / kiem_buoc_1 / xep_buoc_1; phiên / TDP / cây tệp ở tuyen/buoc_1.rs.
//!
//! Nhường Python: như tuyen/buoc_1.rs (phan_loai.json không còn trên đĩa, dạng lạ), đường dẫn file có NUL, lỗi lồng / số pydantic tự đổi kiểu.

use hyper::StatusCode;
use loi::chu::{chuan_tdp, nfc};
use serde::Serialize;
use serde_json::{Map, Value};

use super::nhap::{chu, chuan_duong, dia_ban};
use super::than::{CHU_TU_DO, Than};
use super::tho_xep::xep;
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::buoc_1::{PHAN_LOAI_FILE, cac_tdp, kho, tdp_tu_ten_file};

const KIEU: [&str; 3] = ["phan_loai", "tach_thon", "tach_thon_cu"];
/// commands.STEP1_OVERWRITE_NOTE
const CAU_GHI_DE_B1: &str = "Danh sách phân loại đã có kết quả Bước 1";
/// config.PHAN_LOAI_THEO_THON / PHAN_LOAI_THEO_THON_CU
const THEO_THON: &str = "theo_thon";
const THEO_THON_CU: &str = "theo_thon_cu";

/// Lỗi 422 của tham_so_buoc_1 (LoiApi: mã, câu, trường) — kiem trả trong thân 200, buoc-1 trả 422.
struct Sai {
    ma: &'static str,
    cau: String,
    truong: &'static str,
}

fn sai(cau: impl Into<String>, truong: &'static str) -> Sai {
    Sai {
        ma: "du_lieu_sai",
        cau: cau.into(),
        truong,
    }
}

/// Thân Buoc1Vao (+ da_thay_ghi_de của Buoc1Xep).
struct Vao {
    kieu: String,
    dot: String,
    moi: String,
    cu: String,
    da_xu_ly: String,
    da_xu_ly_sheet: String,
    tdp: String,
    loc_chu: String,
    da_lam_dia_ban: bool,
    da_thay_ghi_de: Option<String>,
}

fn doc_vao(g: &Ghi<'_>, xep: bool) -> Kq<Vao> {
    let mut t = g.than()?;
    let tu_do = |t: &mut Than, ten: &'static str, mac: &str| {
        let v = t.chu(ten, &CHU_TU_DO);
        t.mac_dinh(ten, v, mac.to_string())
    };
    let kieu = tu_do(&mut t, "kieu", "phan_loai");
    let dot = t.chu("dot", &chu(1, 120));
    let dot = t.bat_buoc("dot", dot);
    let moi = tu_do(&mut t, "moi", "");
    let cu = tu_do(&mut t, "cu", "");
    let da_xu_ly = tu_do(&mut t, "da_xu_ly", "");
    let sheet = t.chu("da_xu_ly_sheet", &chu(0, 100));
    let da_xu_ly_sheet = t.mac_dinh("da_xu_ly_sheet", sheet, String::new());
    let tdp = t.chu("tdp", &chu(0, 200));
    let tdp = t.mac_dinh("tdp", tdp, String::new());
    let loc_chu = tu_do(&mut t, "loc_chu", "tat_ca");
    let dl = t.co_khong("da_lam_dia_ban");
    let da_lam_dia_ban = t.mac_dinh("da_lam_dia_ban", dl, false);
    let da_thay_ghi_de = if xep {
        let v = t.chu("da_thay_ghi_de", &chu(0, 120));
        Than::hay_rong(v).flatten()
    } else {
        None
    };
    t.xong()?;
    Ok(Vao {
        kieu,
        dot,
        moi,
        cu,
        da_xu_ly,
        da_xu_ly_sheet,
        tdp,
        loc_chu,
        da_lam_dia_ban,
        da_thay_ghi_de,
    })
}

/// may_tho._loi_gach_dau
fn gach_dau(gia_tri: &str, ten: &str) -> String {
    if gia_tri.starts_with('-') {
        format!("{ten} không được bắt đầu bằng dấu \"-\" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu \"-\" ở đầu.")
    } else {
        String::new()
    }
}

/// tep_dia_ban.mot(…) is not None
async fn co_tep(g: &mut Ghi<'_>, db: i64, duong: &str) -> Kq<bool> {
    Ok(sqlx::query_scalar::<_, i64>(
        "SELECT d.id FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2",
    )
    .bind(db)
    .bind(duong)
    .fetch_optional(&mut *g.kn)
    .await?
    .is_some())
}

async fn cap_xa(g: &mut Ghi<'_>, db: i64) -> Kq<&'static str> {
    Ok(crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2)
}

/// may_tho.tham_so_buoc_1 → tham_so của việc, hoặc lỗi 422 (mã, câu, trường).
async fn tham_so(g: &mut Ghi<'_>, db: i64, v: &Vao) -> Kq<Result<Map<String, Value>, Sai>> {
    if !KIEU.contains(&v.kieu.as_str()) {
        return Ok(Err(sai(format!("Chế độ phải là một trong {}.", KIEU.join(", ")), "kieu")));
    }
    let dot = nfc(&v.dot);
    let loi_dot = |dot: &str| {
        let l = loi::chu::loi_ma_phien(dot);
        if l.is_empty() { gach_dau(dot, "Mã phiên") } else { l }
    };
    if dot.is_empty() {
        return Ok(Err(sai("Thiếu mã phiên.", "dot")));
    }
    let l = loi_dot(&dot);
    if !l.is_empty() {
        return Ok(Err(sai(l, "dot")));
    }
    if !["tat_ca", "co_chu", "can_quy_chu"].contains(&v.loc_chu.as_str()) {
        return Ok(Err(sai("Lọc theo chủ phải là tat_ca, co_chu hoặc can_quy_chu.", "loc_chu")));
    }
    let mut ts = Map::new();
    ts.insert("kieu".into(), v.kieu.clone().into());
    ts.insert("dot".into(), dot.clone().into());
    if v.kieu == "phan_loai" {
        if v.loc_chu != "tat_ca" {
            let thon = loi::thon::chu_thon(cap_xa(g, db).await?);
            return Ok(Err(sai(format!("Lọc theo chủ chỉ dùng khi tách theo {thon}."), "loc_chu")));
        }
        if v.da_lam_dia_ban && !v.da_xu_ly.is_empty() {
            let cau = "Chọn một trong hai: danh sách đã làm của địa bàn hoặc một file Tổng hợp thửa đã xử lý.";
            return Ok(Err(sai(cau, "da_xu_ly")));
        }
        for (ten, duong) in [("moi", &v.moi), ("cu", &v.cu), ("da_xu_ly", &v.da_xu_ly)] {
            if duong.is_empty() {
                if ten == "moi" {
                    return Ok(Err(sai("Chọn file TDP mới.", "moi")));
                }
                continue;
            }
            let Ok(d) = chuan_duong(duong) else {
                if duong.contains('\0') {
                    return Err(Loi::Nhuong("đường dẫn có NUL"));
                }
                return Ok(Err(sai(format!("Đường dẫn file không hợp lệ: {duong}"), ten)));
            };
            if !co_tep(g, db, &d).await? {
                return Ok(Err(Sai {
                    ma: "chua_co_tep",
                    cau: format!("Máy chủ chưa có file {d} của địa bàn — đưa file lên trước."),
                    truong: ten,
                }));
            }
            ts.insert(ten.into(), d.into());
        }
        let sheet = nfc(&v.da_xu_ly_sheet);
        let l = gach_dau(&sheet, "Tên sheet đã xử lý");
        if !l.is_empty() {
            return Ok(Err(sai(l, "da_xu_ly_sheet")));
        }
        let mut tdp = loi::py::noi_tu(&nfc(&v.tdp));
        if !tdp.is_empty() {
            let mut l = loi::chu::loi_don_vi(&tdp);
            if l.is_empty() {
                l = gach_dau(&tdp, "Tên tổ dân phố");
            }
            if !l.is_empty() {
                return Ok(Err(sai(l.replace("đơn vị OCR", "tổ dân phố"), "tdp")));
            }
            let goc = kho(g.app.cau_hinh.kho_tep.as_ref())?;
            let k = chuan_tdp(&tdp);
            if let Some(t) = cac_tdp(&mut *g.kn, goc, db).await?.into_iter().find(|t| chuan_tdp(t) == k) {
                tdp = t;
            }
        }
        ts.insert("da_xu_ly_sheet".into(), sheet.into());
        ts.insert("tdp".into(), tdp.into());
        if v.da_lam_dia_ban {
            let co: Option<i64> = sqlx::query_scalar("SELECT id FROM da_lam_nguon WHERE dia_ban_id = $1")
                .bind(db)
                .fetch_optional(&mut *g.kn)
                .await?;
            if co.is_none() {
                let cau = "Địa bàn chưa có danh sách đã làm trên máy chủ — chọn một file, hoặc nhờ quản trị viên đưa danh sách đã làm của địa bàn lên.";
                return Ok(Err(sai(cau, "da_xu_ly")));
            }
            ts.insert("da_lam_dia_ban".into(), true.into());
        }
    } else {
        if !co_tep(g, db, &format!("dot/{dot}/phan_loai/{PHAN_LOAI_FILE}")).await? {
            return Ok(Err(Sai {
                ma: "chua_co_tep",
                cau: "Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.".into(),
                truong: "dot",
            }));
        }
        ts.insert("loc_chu".into(), v.loc_chu.clone().into());
    }
    Ok(Ok(ts))
}

fn chu_ts<'a>(ts: &'a Map<String, Value>, k: &str) -> &'a str {
    ts.get(k).and_then(Value::as_str).unwrap_or_default()
}

/// may_tho.canh_bao_buoc_1 → ([câu], phiên đã có kết quả Bước 1 sẽ bị ghi đè).
async fn canh_bao(g: &mut Ghi<'_>, db: i64, ts: &Map<String, Value>) -> Kq<(Vec<String>, bool)> {
    let dot = chu_ts(ts, "dot");
    let pl = format!("dot/{dot}/phan_loai/");
    let kieu = chu_ts(ts, "kieu");
    if kieu != "phan_loai" {
        let cap = cap_xa(g, db).await?;
        let cu = kieu == "tach_thon_cu";
        let ten = if cu { "thôn cũ" } else { loi::thon::chu_thon(cap) };
        let loc = match chu_ts(ts, "loc_chu") {
            "co_chu" => Some("đã có chủ"),
            "can_quy_chu" => Some("cần quy chủ"),
            _ => None,
        };
        let mut warn = Vec::new();
        let thieu: Vec<String> = sqlx::query_scalar(
            "SELECT ten FROM thon WHERE dia_ban_id = $1
                AND (to_ban_do IS NULL OR to_ban_do IN ('null'::jsonb, '[]'::jsonb, '{}'::jsonb, '\"\"'::jsonb, 'false'::jsonb, '0'::jsonb))
              ORDER BY thu_tu, id",
        )
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?;
        if !thieu.is_empty() {
            warn.push(format!(
                "{} chưa khai tờ bản đồ (không có file): {}",
                loi::thon::chu_thon_dau(cap),
                thieu.join(", ")
            ));
        }
        let duoi = loc.map_or_else(|| " phân loại đất.xlsx".to_string(), |l| format!(" phân loại đất - {l}.xlsx"));
        let thu_muc = format!("{pl}{}/", if cu { THEO_THON_CU } else { THEO_THON });
        let cac: Vec<String> = sqlx::query_scalar(
            "SELECT d.duong FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND starts_with(d.duong, $2)",
        )
        .bind(db)
        .bind(&thu_muc)
        .fetch_all(&mut *g.kn)
        .await?;
        if cac.iter().any(|d| d.ends_with(&duoi)) {
            let chi = loc.map_or_else(String::new, |l| format!(" (chỉ thửa {l})"));
            warn.push(format!("Đã có file tách theo {ten}{chi} — chạy lại ghi đè file của từng {ten}"));
        }
        return Ok((warn, false));
    }
    let mut warn = vec!["Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên".to_string()];
    let ghi_de = co_tep(g, db, &format!("{pl}{PHAN_LOAI_FILE}")).await?;
    if ghi_de {
        warn.push(format!("{CAU_GHI_DE_B1} — sẽ bị ghi đè"));
        // commands.tdp_mismatch_warning(ts['moi'], ts['tdp'], ten_xa)
        let ten_xa: String = sqlx::query_scalar("SELECT ten_xa FROM dia_ban WHERE id = $1")
            .bind(db)
            .fetch_one(&mut *g.kn)
            .await?;
        let goi_y = tdp_tu_ten_file(chu_ts(ts, "moi"))?;
        let tdp = chu_ts(ts, "tdp");
        if !goi_y.is_empty() && !tdp.is_empty() && chuan_tdp(tdp) != chuan_tdp(&ten_xa) && chuan_tdp(tdp) != chuan_tdp(&goi_y) {
            warn.push(format!(
                "Tên File TDP mới (\"{goi_y}\") khác tổ dân phố của danh sách phân loại đang có (\"{tdp}\") — kiểm lại đúng file trước khi chạy"
            ));
        }
    }
    if chu_ts(ts, "cu").is_empty() {
        warn.push("Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp".into());
    }
    if chu_ts(ts, "da_xu_ly").is_empty() && !ts.get("da_lam_dia_ban").and_then(Value::as_bool).unwrap_or(false) {
        warn.push("Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý".into());
    }
    Ok((warn, ghi_de))
}

/// POST /api/v1/dia-ban/{id}/buoc-1/kiem — tho.kiem_buoc_1 (quyền xem): {loi, truong, canh_bao, ghi_de}, không ghi gì.
pub async fn kiem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        loi: String,
        truong: &'static str,
        canh_bao: Vec<String>,
        ghi_de: bool,
    }
    let id = g.id()?;
    let v = doc_vao(g, false)?;
    dia_ban(g, id).await?;
    g.kiem_quyen(id, false).await?;
    let ra = match tham_so(g, id, &v).await? {
        Err(s) => Ra {
            loi: s.cau,
            truong: s.truong,
            canh_bao: Vec::new(),
            ghi_de: false,
        },
        Ok(ts) => {
            let (canh_bao, ghi_de) = canh_bao(g, id, &ts).await?;
            Ra {
                loi: String::new(),
                truong: "",
                canh_bao,
                ghi_de,
            }
        }
    };
    tra(StatusCode::OK, &ra)
}

/// POST /api/v1/dia-ban/{id}/buoc-1 — tho.xep_buoc_1 (quyền sửa): việc `buoc_1`, khóa trùng `excel:<phiên>`; phiên đã có kết quả Bước 1
/// mà trang chưa cho thấy cảnh báo → 409 ghi_de_buoc1.
pub async fn xep_buoc_1(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct GhiDe<'a> {
        loi: &'a str,
        ma: &'a str,
        canh_bao: Vec<String>,
        phien: &'a str,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let v = doc_vao(g, true)?;
    dia_ban(g, id).await?;
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let ts = match tham_so(g, id, &v).await? {
        Ok(ts) => ts,
        Err(s) => {
            return Err(api(
                StatusCode::UNPROCESSABLE_ENTITY,
                s.ma,
                &s.cau,
                Some(("truong", s.truong.into())),
            ));
        }
    };
    let dot = chu_ts(&ts, "dot").to_string();
    if let Some(da_thay) = &v.da_thay_ghi_de {
        let (warn, ghi_de) = canh_bao(g, id, &ts).await?;
        if ghi_de && *da_thay != dot {
            let than = GhiDe {
                loi: "Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè (người khác vừa chạy Bước 1) — chưa chạy; kiểm lại rồi bấm lần nữa \
                      nếu vẫn muốn ghi đè.",
                ma: "ghi_de_buoc1",
                canh_bao: warn,
                phien: &dot,
            };
            return Ok(TraLoi {
                huy: true,
                ..tra(StatusCode::CONFLICT, &than)?
            });
        }
    }
    xep(g, &lap, id, "buoc_1", &Value::Object(ts), None, &format!("excel:{dot}")).await
}
