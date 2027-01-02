//! Thân việc nền `bao_cao` bản Rust = `trung_tam/bo_chay.lam_bao_cao`: dựng vùng tạm cây `data/` từ CSDL
//! (dia_ban.json / thon.json / Biểu 1 như `bo_chay.dung_dia_ban`, sổ theo dõi dựng lại như `theo_doi.dung_file`,
//! sổ số thông báo từ file kiểm các báo cáo đã cất, sổ bàn giao từ bảng `ban_giao`, từng phiên manifest /
//! tổng kết / JSON hồ sơ / bảng rà soát như `bo_chay.ghi_bang`), gia hạn thuê kèm câu "dựng báo cáo Excel",
//! chạy Bước 5 đúng lệnh bản Python chạy (`scripts/lenh_rust.py`: `banin buoc-5` khi `BANIN_LENH_RUST` bật
//! buoc-5 và có nhị phân, nhường mã 75 thì script `scripts/5_export_ocr_report.py`; không bật thì script
//! Python — cùng môi trường `GTDD_DATA_ROOT` / `GTDD_DIA_BAN`, hạn 1.500 giây), rồi một giao dịch cuối:
//! ngữ cảnh lịch sử `tu_dong`, cất báo cáo (+ file Word thông báo) vào kho tệp + bảng `bao_cao`, khóa ghi sổ,
//! nhật ký `them bao_cao`, áp sổ theo dõi như `theo_doi.ap_tu_file` (mọi cột, ô người khác vừa sửa giữ của
//! họ), sự kiện `them bao_cao` (+ `sua theo_doi` khi sổ đổi), báo xong kèm `ket_qua` như bản Python. Hỏng
//! kiểu `KhongChayDuoc` / lỗi không lường thì báo lỗi việc kèm đúng câu bản Python (không thử lại).
//!
//! Dạng chưa chắc làm trùng thì giao cả việc cho bản Python TRƯỚC khi ghi gì: việc xuất kèm hồ sơ GCN/GT
//! (`tham_so.xuat_ho_so` — kéo PDF từ kho/Drive), việc đánh dấu bàn giao khi xuất xong (`tham_so.ban_giao`
//! là dict — kiểm quyền + sổ bàn giao), `tham_so` / `cac_phien` / `bang` / `pham_vi` dạng lạ, mã địa bàn /
//! mã phiên dạng lạ, `cau_hinh` không phải dict, ô sổ không phải chữ, không thấy script Bước 5 ở thư mục
//! đang chạy (gốc dự án của bản Python), phần dựng bảng rà soát / sổ nhường. Tín hiệu dừng: xét trước khi
//! chạy Bước 5, trong lúc chạy (giết tiến trình con) và trước giao dịch cuối, rồi trả việc về hàng như
//! đường Python.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::time::Duration;

use buoc_2::khung::Khung;
use buoc_2::o::O;
use cau_hinh::duong_dan::{cua_dia_ban, thu_muc_dot};
use cau_hinh::json::Tu as TuJson;
use loi::gia::{Tu, V};
use serde_json::{Map, Value, json};
use sha2::{Digest, Sha256};
use sqlx::{Connection, PgConnection, Row};
use tokio::sync::watch;

use super::buoc_2::{
    ApTab, DaLam, Dong, DongSoCu, Hong, KetQuaAp, KqB, ViecDoc, ap_tab, cau_loi_buoc, chuan_bi_ap, dat_lich_su, ghi_bieu_1, ghi_json, giao,
    luot_moi, so_buoc_2, vung_tam_moi,
};
use super::lam_viec::{KqThan, Nen as NenViec};
use super::{Kq, Thoat};
use crate::tuyen::dia_ban::cac_cap;
use crate::tuyen::ra_soat_dong::{self as rd, BanGhi};
use crate::viec_chung::{self, DaNhan};

/// bo_chay.HAN_SCRIPT / GIAY_THUE / CAU_CHAY_BUOC_5 / BANG_MAC_DINH
const HAN_SCRIPT: u64 = 1500;
const GIAY_THUE: i64 = 1800;
const CAU_CHAY_BUOC_5: &str = "dựng báo cáo Excel";
const BANG_MAC_DINH: &str = "ra_soat.xlsx";
const CAU_CHUNG: &str = "Máy chủ gặp lỗi khi xuất báo cáo — báo quản trị viên.";
/// theo_doi.KHOA_GHI_SO, dong_bo.KHOA_SU_KIEN
const KHOA_GHI_SO: i32 = 731_420_004;
const KHOA_SU_KIEN: i64 = 731_420_001;

// ------------------------------------------------------------------------------------------------------------ đọc chuẩn bị
struct Po {
    id: i64,
    ma: String,
    manifest: Value,
    tong_ket: Value,
    bang: Vec<BanGhi>,
    ho_so: Vec<(String, Value)>,
}

struct ChuanBi {
    v: ViecDoc,
    tham_so: Map<String, Value>,
    cac_po: Vec<Po>,
    gom: bool,
    bang: String,
    thon: Value,
    da_lam: Option<DaLam>,
    so: Vec<DongSoCu>,
    so_thong_bao: Vec<Value>,
    so_ban_giao: Vec<TuJson>,
}

fn that(v: Option<&Value>) -> bool {
    // bool() của Python trên JSON
    match v {
        None | Some(Value::Null) | Some(Value::Bool(false)) => false,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|x| x != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
        Some(Value::Bool(true)) => true,
    }
}

async fn doc_po(kn: &mut PgConnection, id: i64) -> KqB<Option<(String, Value, Value)>> {
    let r = sqlx::query("SELECT ma, manifest, tong_ket FROM phien_ocr WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    match r {
        None => Ok(None),
        Some(r) => Ok(Some((
            r.try_get("ma").map_err(|_| Hong::Chung)?,
            r.try_get("manifest").map_err(|_| Hong::Chung)?,
            r.try_get("tong_ket").map_err(|_| Hong::Chung)?,
        ))),
    }
}

async fn doc_chuan_bi(kn: &mut PgConnection, v: &DaNhan) -> KqB<Option<ChuanBi>> {
    let dong = sqlx::query(
        "SELECT v.dia_ban_id, v.phien_ocr_id, v.tham_so, v.nguoi_tao_id, d.ma, d.cau_hinh,
                (SELECT email FROM nguoi_dung WHERE id = v.nguoi_tao_id) AS email_xep
           FROM viec v JOIN dia_ban d ON d.id = v.dia_ban_id WHERE v.id = $1",
    )
    .bind(v.id)
    .fetch_optional(&mut *kn)
    .await
    .map_err(|_| Hong::Chung)?;
    let Some(dong) = dong else {
        return Ok(None); // việc không còn: mất việc như LoiApi của bản Python
    };
    let dia_ban_id: i64 = dong.try_get("dia_ban_id").map_err(|_| Hong::Chung)?;
    let phien_ocr_id: Option<i64> = dong.try_get("phien_ocr_id").map_err(|_| Hong::Chung)?;
    let tham_so_v: Value = dong.try_get("tham_so").map_err(|_| Hong::Chung)?;
    let tham_so: Map<String, Value> = match tham_so_v {
        Value::Null => Map::new(),
        Value::Object(o) => o,
        _ => return giao("tham_so không phải dict"),
    };
    // dạng giao bản Python trước khi ghi gì (kéo PDF hồ sơ / đánh dấu bàn giao khi xuất xong)
    if matches!(tham_so.get("xuat_ho_so"), Some(Value::String(s)) if s == "theo-ho-so" || s == "chung") {
        return giao("xuất kèm hồ sơ GCN/GT");
    }
    if matches!(tham_so.get("ban_giao"), Some(Value::Object(_))) {
        return giao("đánh dấu bàn giao khi xuất xong");
    }
    if let Some(pv) = tham_so.get("pham_vi")
        && that(Some(pv))
        && !matches!(pv, Value::String(s) if ["chua-ban-giao", "tat-ca", "sua-sau-ban-giao"].contains(&s.as_str()))
    {
        return giao("tham_so.pham_vi dạng lạ");
    }
    let ma: String = dong.try_get("ma").map_err(|_| Hong::Chung)?;
    let cau_hinh: Value = dong.try_get("cau_hinh").map_err(|_| Hong::Chung)?;
    let Value::Object(cau_hinh) = cau_hinh else {
        return giao("dia_ban.cau_hinh không phải dict");
    };
    let dd = match cua_dia_ban(Path::new(""), &ma) {
        Ok(dd) => dd,
        Err(_) => return giao("mã địa bàn dạng lạ"),
    };
    // bo_chay.phien_cua_viec
    let mut tho: Vec<(i64, String, Value, Value)> = Vec::new();
    if let Some(po_id) = phien_ocr_id {
        if let Some(po) = doc_po(kn, po_id).await? {
            tho.push((po_id, po.0, po.1, po.2));
        }
    } else {
        let cac_ma: Vec<String> = match tham_so.get("cac_phien") {
            None | Some(Value::Null) => Vec::new(),
            Some(Value::Array(a)) => {
                let mut ra: Vec<String> = Vec::new();
                for x in a {
                    match x {
                        Value::String(s) if !ra.contains(s) => ra.push(s.clone()),
                        Value::String(_) => {}
                        _ => return giao("tham_so.cac_phien dạng lạ"),
                    }
                }
                ra
            }
            Some(_) => return giao("tham_so.cac_phien dạng lạ"),
        };
        let mut co: HashMap<String, (i64, Value, Value)> = HashMap::new();
        if !cac_ma.is_empty() {
            let cac = sqlx::query("SELECT id, ma, manifest, tong_ket FROM phien_ocr WHERE dia_ban_id = $1 AND ma = ANY($2)")
                .bind(dia_ban_id)
                .bind(&cac_ma)
                .fetch_all(&mut *kn)
                .await
                .map_err(|_| Hong::Chung)?;
            for r in &cac {
                co.insert(
                    r.try_get("ma").map_err(|_| Hong::Chung)?,
                    (
                        r.try_get("id").map_err(|_| Hong::Chung)?,
                        r.try_get("manifest").map_err(|_| Hong::Chung)?,
                        r.try_get("tong_ket").map_err(|_| Hong::Chung)?,
                    ),
                );
            }
        }
        let thieu: Vec<&str> = cac_ma.iter().map(String::as_str).filter(|m| !co.contains_key(*m)).collect();
        if !thieu.is_empty() {
            return Err(Hong::KhongChay(
                format!(
                    "Phiên {} không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại.",
                    thieu.join(", ")
                ),
                String::new(),
            ));
        }
        for m in &cac_ma {
            let (id, manifest, tong_ket) = co.remove(m).unwrap();
            tho.push((id, m.clone(), manifest, tong_ket));
        }
    }
    if tho.is_empty() {
        return Err(Hong::KhongChay(
            "Việc xuất báo cáo này không gắn với phiên OCR nào.".into(),
            String::new(),
        ));
    }
    let gom = tho.len() > 1;
    let bang = if gom {
        BANG_MAC_DINH.to_string()
    } else {
        match tham_so.get("bang") {
            None | Some(Value::Null) => BANG_MAC_DINH.to_string(),
            Some(Value::String(s)) if !s.is_empty() => s.clone(),
            Some(v) if !that(Some(v)) => BANG_MAC_DINH.to_string(),
            Some(_) => return giao("tham_so.bang dạng lạ"),
        }
    };
    for (_, ma_po, _, _) in &tho {
        if thu_muc_dot(ma_po, &dd.dot).is_err() {
            return giao("mã phiên dạng lạ");
        }
    }
    // bo_chay.sessions_table: chữ thôn/TDP theo cấp địa bàn (#1677 — phường TDP, đặc khu thôn / TDP, xã/chưa biết thôn);
    // địa chỉ 2 cấp dạng lạ thì giao bản Python như các dạng lạ khác của việc này
    let t = if gom {
        match cac_cap(&ma, cau_hinh.get("dia_chi_2_cap")) {
            Ok((_, cap)) => loi::thon::chu_thon(cap),
            Err(_) => return giao("địa chỉ 2 cấp dạng lạ"),
        }
    } else {
        "thôn"
    };
    let mut cac_po = Vec::with_capacity(tho.len());
    for (id, ma_po, manifest, tong_ket) in tho {
        let ten = if gom {
            format!("Phiên {ma_po}")
        } else {
            "Phiên này".to_string()
        };
        if manifest.is_null() || tong_ket.is_null() {
            return Err(Hong::KhongChay(
                format!("{ten} chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so)."),
                String::new(),
            ));
        }
        let bang_rows = rd::doc_bang(kn, id, &bang)
            .await
            .map_err(|_| Hong::Giao("đọc bảng rà soát nhường".into()))?;
        if bang_rows.is_empty() {
            return Err(Hong::KhongChay(
                if gom {
                    format!("{ten} chưa có bảng rà soát {bang} trên máy chủ — bỏ {t} đó khỏi báo cáo gom.")
                } else {
                    "Phiên này chưa có bảng rà soát đó trên máy chủ.".to_string()
                },
                String::new(),
            ));
        }
        let ho_so = sqlx::query("SELECT ma, ket_qua FROM ho_so WHERE phien_ocr_id = $1")
            .bind(id)
            .fetch_all(&mut *kn)
            .await
            .map_err(|_| Hong::Chung)?
            .iter()
            .map(|r| {
                Ok((
                    r.try_get::<String, _>("ma").map_err(|_| Hong::Chung)?,
                    r.try_get::<Value, _>("ket_qua").map_err(|_| Hong::Chung)?,
                ))
            })
            .collect::<KqB<Vec<_>>>()?;
        cac_po.push(Po {
            id,
            ma: ma_po,
            manifest,
            tong_ket,
            bang: bang_rows,
            ho_so,
        });
    }
    let v_doc = ViecDoc {
        dia_ban_id,
        ma,
        cau_hinh,
        dot: cac_po[0].ma.clone(),
        nguoi_xep: dong.try_get("nguoi_tao_id").map_err(|_| Hong::Chung)?,
        email_xep: dong.try_get("email_xep").map_err(|_| Hong::Chung)?,
    };
    // bo_chay.dung_dia_ban: thon.json từ bảng thon (như thân buoc_2)
    let cac_thon = sqlx::query("SELECT ten, to_ban_do, thon_cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    let (mut ten_thon, mut to_ban_do, mut thon_cu) = (Vec::new(), Map::new(), Map::new());
    for t in &cac_thon {
        let ten: String = t.try_get("ten").map_err(|_| Hong::Chung)?;
        let to: Value = t.try_get("to_ban_do").map_err(|_| Hong::Chung)?;
        let cu: Value = t.try_get("thon_cu").map_err(|_| Hong::Chung)?;
        if that(Some(&to)) {
            to_ban_do.insert(ten.clone(), to);
        }
        let cu_dict = match &cu {
            Value::Array(ds) => {
                let mut m = Map::new();
                for x in ds {
                    match (x.get("ten").and_then(Value::as_str), x.get("to")) {
                        (Some(ten_cu), Some(to_cu)) => {
                            m.insert(ten_cu.to_string(), to_cu.clone());
                        }
                        _ => return giao("thon_cu dạng lạ"),
                    }
                }
                Value::Object(m)
            }
            Value::Object(_) => cu.clone(),
            Value::Null => json!({}),
            _ => return giao("thon_cu dạng lạ"),
        };
        if cu_dict != json!({}) {
            thon_cu.insert(ten.clone(), cu_dict);
        }
        ten_thon.push(Value::String(ten));
    }
    let thon = json!({"thon": ten_thon, "to_ban_do": to_ban_do, "thon_cu": thon_cu});
    // danh sách đã làm (Biểu 1) khi địa bàn đã nhập (như thân buoc_2)
    let nguon_dl = sqlx::query("SELECT ten, sheet FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_optional(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    let da_lam = match nguon_dl {
        None => None,
        Some(ng) => {
            let ten: String = ng.try_get("ten").map_err(|_| Hong::Chung)?;
            let sheet: String = ng.try_get("sheet").map_err(|_| Hong::Chung)?;
            if sheet.is_empty()
                || sheet.chars().count() > 31
                || sheet.chars().any(|c| "[]:*?/\\".contains(c))
                || ten.is_empty()
                || ten.contains(['/', '\\'])
            {
                return giao("tên file / sheet Biểu 1 dạng lạ");
            }
            let cac_dong =
                sqlx::query("SELECT dong, ma, khoa_ma, to_thua, chu, dia_chi FROM da_lam_dong WHERE dia_ban_id = $1 ORDER BY dong")
                    .bind(dia_ban_id)
                    .fetch_all(&mut *kn)
                    .await
                    .map_err(|_| Hong::Chung)?;
            let mut theo_dong = BTreeMap::new();
            for d in &cac_dong {
                let khoa_ma: Option<String> = d.try_get("khoa_ma").map_err(|_| Hong::Chung)?;
                let to_thua: Option<String> = d.try_get("to_thua").map_err(|_| Hong::Chung)?;
                if khoa_ma.as_deref().is_none_or(str::is_empty) && to_thua.as_deref().is_none_or(str::is_empty) {
                    continue;
                }
                let dong_so: i32 = d.try_get("dong").map_err(|_| Hong::Chung)?;
                if dong_so < 1 {
                    return giao("số dòng Biểu 1 dạng lạ");
                }
                theo_dong.insert(
                    dong_so,
                    (
                        d.try_get::<String, _>("ma").map_err(|_| Hong::Chung)?,
                        d.try_get("chu").map_err(|_| Hong::Chung)?,
                        to_thua.unwrap_or_default(),
                        d.try_get("dia_chi").map_err(|_| Hong::Chung)?,
                    ),
                );
            }
            Some(DaLam { ten, sheet, theo_dong })
        }
    };
    // theo_doi.dung_file: cả sổ, THEO DÕI trước HỒ SƠ OCR (tab desc), rồi thu_tu, id (như thân buoc_2)
    let cot = cot_gia_tri();
    let cac = sqlx::query("SELECT tab, ma_to_thua, gia_tri FROM theo_doi_thua WHERE dia_ban_id = $1 ORDER BY tab DESC, thu_tu, id")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    let mut so = Vec::with_capacity(cac.len());
    for r in &cac {
        let tab: String = r.try_get("tab").map_err(|_| Hong::Chung)?;
        let ma_to_thua: String = r.try_get("ma_to_thua").map_err(|_| Hong::Chung)?;
        let gia_tri: Value = r.try_get("gia_tri").map_err(|_| Hong::Chung)?;
        let Value::Object(gt) = gia_tri else {
            return giao("gia_tri không phải dict");
        };
        let mut dong_so: Vec<(String, Option<String>)> = Vec::with_capacity(cot.len());
        for c in &cot {
            match gt.get(*c) {
                None | Some(Value::Null) => dong_so.push((c.to_string(), None)),
                Some(Value::String(s)) => dong_so.push((c.to_string(), Some(s.clone()))),
                Some(_) => return giao("ô sổ không phải chữ"),
            }
        }
        so.push((tab, ma_to_thua, dong_so));
    }
    // bo_chay.so_thong_bao: số đã cấp trong file kiểm mọi báo cáo đã cất, theo thứ tự cất, trùng chỉ giữ một
    let mut cap: Vec<Value> = Vec::new();
    let mut da: HashSet<String> = HashSet::new();
    let cac_kiem = sqlx::query("SELECT kiem FROM bao_cao WHERE dia_ban_id = $1 ORDER BY id")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    for r in &cac_kiem {
        let kiem: Value = r.try_get("kiem").map_err(|_| Hong::Chung)?;
        let tb = kiem.get("thong_bao").cloned().unwrap_or(Value::Null);
        for khoa in ["cap", "giu_so"] {
            if let Some(Value::Array(ds)) = tb.get(khoa) {
                for c in ds {
                    if c.is_object() {
                        let khoa_trung = json!([c.get("nam"), c.get("so"), c.get("ma")]).to_string();
                        if da.insert(khoa_trung) {
                            cap.push(c.clone());
                        }
                    }
                }
            }
        }
    }
    // so_sach.doc_so + dong_so: sổ bàn giao của địa bàn, cũ trước
    let cac_bg = sqlx::query(concat!(
        "SELECT ma_ho_so, phien, thon, bao_cao, to_char(ngay, 'YYYY-MM-DD') AS ngay, ghi_chu, coalesce(so_dong::text, '') AS dong, dau, ",
        crate::sql_gio_vn!("tao_luc"),
        " AS luc, may FROM ban_giao WHERE dia_ban_id = $1 ORDER BY tao_luc, id"
    ))
    .bind(dia_ban_id)
    .fetch_all(&mut *kn)
    .await
    .map_err(|_| Hong::Chung)?;
    let mut so_ban_giao = Vec::with_capacity(cac_bg.len());
    for r in &cac_bg {
        let mut d = TuJson(Vec::new());
        for (khoa, cot) in [
            ("ma", "ma_ho_so"),
            ("phien", "phien"),
            ("thon", "thon"),
            ("bao_cao", "bao_cao"),
            ("ngay", "ngay"),
            ("ghi_chu", "ghi_chu"),
            ("dong", "dong"),
            ("dau", "dau"),
            ("luc", "luc"),
            ("may", "may"),
        ] {
            let v: String = r.try_get(cot).map_err(|_| Hong::Chung)?;
            d.dat(khoa, v.as_str());
        }
        so_ban_giao.push(d);
    }
    Ok(Some(ChuanBi {
        v: v_doc,
        tham_so,
        cac_po,
        gom,
        bang,
        thon,
        da_lam,
        so,
        so_thong_bao: cap,
        so_ban_giao,
    }))
}

/// theo_doi.cot_gia_tri: mọi cột trừ STT và Kiểm tra (như thân buoc_2).
fn cot_gia_tri() -> Vec<&'static str> {
    buoc_2::cot::ALL_COLUMNS
        .iter()
        .copied()
        .filter(|c| *c != "STT" && *c != buoc_2::cot::CHECK_COLUMN)
        .collect()
}

// ------------------------------------------------------------------------------------------------------------ dựng vùng tạm
struct VungTam {
    goc: PathBuf,
    bao_cao: PathBuf,
    log: PathBuf,
    so_theo_doi: PathBuf,
    truoc: Option<HashMap<(String, String), Dong>>,
}

/// `_issues` dạng chuỗi 'a | b' → danh sách (như chia_gop.chuan_van_de).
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

fn v_tu_json(v: &Value) -> V {
    match v {
        Value::Null => V::Rong,
        Value::Bool(b) => V::Dung(*b),
        Value::Number(n) => n.as_i64().map_or_else(|| V::Thuc(n.as_f64().unwrap_or(0.0)), V::So),
        Value::String(s) => V::from(s.as_str()),
        Value::Array(a) => V::Ds(a.iter().map(v_tu_json).collect()),
        Value::Object(o) => V::Tu(Tu(o
            .iter()
            .map(|(k, x)| (std::borrow::Cow::Owned(k.clone()), v_tu_json(x)))
            .collect())),
    }
}

/// bo_chay.ghi_ho_so_json + _gom_may_doc: JSON hồ sơ vào ho_so/<Mã>/<Mã>.json, trả {mã dòng máy đọc: dòng}
/// (ngày D/J dạng yyyy-mm-dd → V::Ngay như _ngay_json).
fn ghi_ho_so_json(td_dot: &Path, ho_so: &[(String, Value)]) -> KqB<HashMap<String, Tu>> {
    let mut may_doc: HashMap<String, Tu> = HashMap::new();
    for (ma, ket_qua) in ho_so {
        let thu_muc = td_dot.join("ho_so").join(loi::ma::ten_thu_muc_ho_so(ma));
        ghi_json(&thu_muc.join(format!("{}.json", cau_hinh::nguon::safe_stem(ma))), ket_qua)?;
        let Some(rows) = ket_qua.get("rows").and_then(Value::as_array) else {
            continue;
        };
        for (n, r) in rows.iter().enumerate() {
            let Some(obj) = r.as_object() else { continue };
            let id = obj
                .get("_id")
                .and_then(Value::as_str)
                .map(str::to_string)
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| {
                    let ma_ho_so = ket_qua
                        .get("ma_ho_so")
                        .and_then(Value::as_str)
                        .filter(|s| !s.is_empty())
                        .unwrap_or(ma);
                    format!("{ma_ho_so}#{}", n + 1)
                });
            let mut d = Tu(Vec::new());
            for (k, val) in obj {
                let v = match (k.as_str(), val) {
                    ("D" | "J", Value::String(s)) if s.len() == 10 && s.as_bytes().get(4) == Some(&b'-') => match loi::ngay::ngay(s) {
                        Some(ng) => V::Ngay(ng),
                        None => v_tu_json(val),
                    },
                    _ => v_tu_json(val),
                };
                d.0.push((std::borrow::Cow::Owned(k.clone()), v));
            }
            may_doc.insert(id, d);
        }
    }
    Ok(may_doc)
}

/// bo_chay.ghi_bang: dòng đủ cột thứ tự bảng gốc → so_sach::ra_soat::tao rồi sua dòng đã kiểm / có ghi chú.
fn ghi_bang(tep_bang: &Path, ban_ghi: &[BanGhi], may_doc: &HashMap<String, Tu>) -> KqB<usize> {
    let mut ds: Vec<&BanGhi> = ban_ghi.iter().collect();
    ds.sort_by_key(|b| b.id);
    let mut rows: Vec<Tu> = Vec::with_capacity(ds.len());
    for bg in ds {
        let mut d = rd::dong(bg).map_err(|_| Hong::Giao("dòng bảng rà soát dạng lạ".into()))?;
        for c in bg.khong_cot().map_err(|_| Hong::Giao("cột vắng dạng lạ".into()))? {
            let v = may_doc
                .get(bg.ma_dong.as_str())
                .and_then(|m| m.lay(c))
                .cloned()
                .unwrap_or_else(|| V::from(""));
            d.0.push((std::borrow::Cow::Owned(c.to_string()), v));
        }
        chuan_van_de(&mut d);
        rows.push(d);
    }
    if let Some(cha) = tep_bang.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    }
    so_sach::ra_soat::tao(tep_bang, None, &rows, &[], &[]).map_err(|_| Hong::Giao("không dựng được bảng rà soát".into()))?;
    let doi: Vec<(String, Tu)> = rows
        .iter()
        .filter(|r| r.lay("_trang_thai").and_then(V::chu) != Some(rd::STATUS_CHUA) || r.lay("_ghi_chu_kiem").is_some_and(|v| !v.trong()))
        .map(|r| {
            let mut c = Tu(Vec::new());
            c.dat("_trang_thai", r.lay("_trang_thai").cloned().unwrap_or_else(|| V::from("")));
            c.dat("_ghi_chu", r.lay("_ghi_chu_kiem").cloned().unwrap_or_else(|| V::from("")));
            (r.lay("_id").and_then(V::chu).unwrap_or_default().to_string(), c)
        })
        .collect();
    if !doi.is_empty() {
        so_sach::ra_soat::sua(tep_bang, None, &doi, &[], None).map_err(|_| Hong::Giao("không dựng được bảng rà soát".into()))?;
    }
    Ok(rows.len())
}

/// bo_chay.dung_vung_tam (không xuất kèm hồ sơ), trong luồng chặn (ghi file).
fn dung_vung_tam(cb: ChuanBi, goc: PathBuf) -> KqB<(ChuanBi, VungTam)> {
    let dd = cua_dia_ban(&goc, &cb.v.ma).map_err(|_| Hong::Giao("mã địa bàn dạng lạ".into()))?;
    let mut cau_hinh = cb.v.cau_hinh.clone();
    cau_hinh.remove("da_lam");
    if let Some(dl) = &cb.da_lam {
        ghi_bieu_1(&dd.input_excel.join(&dl.ten), dl)?;
        cau_hinh.insert("da_lam".into(), json!({"file": dl.ten, "sheet": dl.sheet}));
    }
    ghi_json(&dd.dia_ban, &Value::Object(cau_hinh))?;
    ghi_json(&dd.thon, &cb.thon)?;
    // theo_doi.dung_file
    let so_duong = dd.theo_doi.clone();
    let truoc = if cb.so.is_empty() {
        None
    } else {
        let cot = cot_gia_tri();
        let dong: Vec<Vec<(String, O)>> = cb
            .so
            .iter()
            .map(|(_, _, d)| {
                d.iter()
                    .map(|(c, v)| (c.clone(), v.as_ref().map_or(O::Trong, |s| O::Chu(s.clone()))))
                    .collect()
            })
            .collect();
        let khung = Khung::tu_dong(&cot, &dong);
        let sheets = buoc_2::ghi::write_tracker(&khung, &[]).map_err(|_| Hong::Giao("dựng sổ nhường".into()))?;
        let byte = so_buoc_2(&sheets)?;
        if let Some(cha) = so_duong.parent() {
            std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
        }
        std::fs::write(&so_duong, byte).map_err(|_| Hong::Chung)?;
        Some(
            cb.so
                .iter()
                .map(|(tab, ma, d)| {
                    (
                        (tab.clone(), ma.clone()),
                        d.iter().map(|(c, v)| (c.clone(), v.clone().unwrap_or_default())).collect::<Dong>(),
                    )
                })
                .collect(),
        )
    };
    if !cb.so_thong_bao.is_empty() {
        ghi_json(
            &dd.dir.join("thong_bao").join("so_thong_bao.json"),
            &json!({"cap": cb.so_thong_bao}),
        )?;
    }
    if !cb.so_ban_giao.is_empty() {
        let byte = so_sach::ban_giao::noi_dung(&cb.so_ban_giao).map_err(|_| Hong::Giao("dựng sổ bàn giao nhường".into()))?;
        let duong = cau_hinh::ban_giao::duong_dan(&dd.dir);
        if let Some(cha) = duong.parent() {
            std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
        }
        std::fs::write(&duong, byte).map_err(|_| Hong::Chung)?;
    }
    let mut cac_td = Vec::with_capacity(cb.cac_po.len());
    for po in &cb.cac_po {
        let td = thu_muc_dot(&po.ma, &dd.dot).map_err(|_| Hong::Giao("mã phiên dạng lạ".into()))?;
        ghi_json(&td.manifest, &po.manifest)?;
        ghi_json(&td.tong_ket, &po.tong_ket)?;
        let may_doc = ghi_ho_so_json(&td.dot, &po.ho_so)?;
        ghi_bang(&td.dot.join(&cb.bang), &po.bang, &may_doc)?;
        cac_td.push(td);
    }
    let (bao_cao, log) = if cb.gom {
        (dd.bao_cao_ocr.clone(), dd.bao_cao_ocr.join("log"))
    } else {
        (cac_td[0].bao_cao.clone(), cac_td[0].log.clone())
    };
    Ok((
        cb,
        VungTam {
            goc,
            bao_cao,
            log,
            so_theo_doi: so_duong,
            truoc,
        },
    ))
}

// ------------------------------------------------------------------------------------------------------------ chạy Bước 5
/// bo_chay.chay_buoc_5: đúng lệnh `lenh_rust.lenh(script, ['--dot', …])` của bản Python + cờ theo tham_so,
/// cùng môi trường, thư mục làm việc là gốc dự án; hạn HAN_SCRIPT giây thì giết và trả mã 124 kèm câu quá
/// hạn; cờ dừng bật thì giết và trả Dung. → (mã thoát, stdout + stderr).
async fn chay_buoc_5(goc_du_an: &Path, vung: &VungTam, cb: &ChuanBi, dung: &mut watch::Receiver<bool>) -> KqB<(i32, String)> {
    let python = std::env::var("BANIN_VIEC_PYTHON")
        .ok()
        .filter(|p| !p.is_empty())
        .unwrap_or_else(|| "python3".into());
    let script = goc_du_an.join("scripts").join("5_export_ocr_report.py");
    let bat = std::env::var("BANIN_LENH_RUST")
        .unwrap_or_default()
        .replace(',', " ")
        .split_whitespace()
        .any(|x| x == "buoc-5");
    let nhi_phan = if bat {
        let tep = std::env::var("BANIN_LENH_RUST_TEP").unwrap_or_default();
        if Path::new(&tep).is_file() {
            Some(tep)
        } else {
            eprintln!("lam-viec: BANIN_LENH_RUST bật buoc-5 nhưng BANIN_LENH_RUST_TEP không trỏ tới file nào — chạy bản Python");
            None
        }
    } else {
        None
    };
    let mut lenh = tokio::process::Command::new(&python);
    lenh.arg("-X").arg("utf8");
    if let Some(nhi_phan) = nhi_phan {
        lenh.arg(goc_du_an.join("scripts").join("lenh_rust.py"))
            .arg(nhi_phan)
            .arg("buoc-5")
            .arg(&script);
    } else {
        lenh.arg(&script);
    }
    lenh.arg("--dot");
    for po in &cb.cac_po {
        lenh.arg(&po.ma);
    }
    if !vung.so_theo_doi.is_file() {
        lenh.arg("--khong-cap-nhat-so");
    }
    if cb.bang != BANG_MAC_DINH && cb.cac_po.len() == 1 {
        let dd = cua_dia_ban(&vung.goc, &cb.v.ma).map_err(|_| Hong::Giao("mã địa bàn dạng lạ".into()))?;
        let td = thu_muc_dot(&cb.cac_po[0].ma, &dd.dot).map_err(|_| Hong::Giao("mã phiên dạng lạ".into()))?;
        lenh.arg("--ra-soat").arg(td.dot.join(&cb.bang));
    }
    if that(cb.tham_so.get("tach_chua_dat")) {
        lenh.arg("--tach-chua-dat");
    }
    match cb.tham_so.get("pham_vi").and_then(Value::as_str) {
        Some("tat-ca") => {
            lenh.arg("--ke-ca-da-ban-giao");
        }
        Some("sua-sau-ban-giao") => {
            lenh.arg("--chi-sua-sau-ban-giao");
        }
        _ => {}
    }
    if that(cb.tham_so.get("thong_bao")) {
        lenh.arg("--thong-bao");
        for (khoa, co) in [("tb_so_dau", "--tb-so-dau"), ("tb_ngay", "--tb-ngay")] {
            if let Some(v) = cb.tham_so.get(khoa)
                && that(Some(v))
            {
                let chu = match v {
                    Value::String(s) => s.clone(),
                    Value::Number(n) => n.to_string(),
                    _ => return giao("tham_so thông báo dạng lạ"),
                };
                lenh.arg(co).arg(chu);
            }
        }
    }
    lenh.current_dir(goc_du_an)
        .env("GTDD_DATA_ROOT", &vung.goc)
        .env("GTDD_DIA_BAN", &cb.v.ma)
        .env("PYTHONIOENCODING", "utf-8")
        .env("KHO_BACKEND", "local")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .kill_on_drop(true);
    let con = lenh.spawn().map_err(|_| Hong::Chung)?;
    let ra = tokio::select! {
        ra = tokio::time::timeout(Duration::from_secs(HAN_SCRIPT), con.wait_with_output()) => ra,
        _ = async { let _ = dung.wait_for(|d| *d).await; } => return Err(Hong::Dung),
    };
    match ra {
        Ok(Ok(ra)) => {
            let ma = ra.status.code().unwrap_or(-1);
            let mut log = String::from_utf8_lossy(&ra.stdout).into_owned();
            log.push_str(&String::from_utf8_lossy(&ra.stderr));
            Ok((ma, log))
        }
        // quá hạn: nhật ký đã in không lấy lại được như TimeoutExpired của bản Python — câu quá hạn vẫn đủ
        Err(_) => Ok((124, format!("\n✗ Bước 5 chạy quá {} phút — đã dừng.", HAN_SCRIPT / 60))),
        Ok(Err(_)) => Err(Hong::Chung),
    }
}

/// viec.gia_han(phiên, None, id, lần nhận, GIAY_THUE, thong_bao=câu) trong một giao dịch riêng; không còn
/// giữ việc → false (LoiApi của bản Python).
async fn bao_tien_do(kn: &mut PgConnection, v: &DaNhan, cau: &str) -> Result<bool, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let hien: Option<(String, Option<i64>, i32, String)> =
        sqlx::query_as("SELECT trang_thai, thiet_bi_nhan_id, so_lan_nhan, thong_bao FROM viec WHERE id = $1 FOR UPDATE")
            .bind(v.id)
            .fetch_optional(&mut *gd)
            .await?;
    let Some((trang_thai, thiet_bi, lan_nhan, thong_bao_cu)) = hien else {
        gd.rollback().await?;
        return Ok(false);
    };
    if trang_thai != "dang_lam" || thiet_bi.is_some() || lan_nhan != v.lan_nhan {
        gd.rollback().await?;
        return Ok(false);
    }
    viec_chung::lui_han(&mut gd, v.id, GIAY_THUE, None, Some(cau)).await?;
    if thong_bao_cu != cau {
        super::lam_viec::phat(&mut gd, v.id).await?;
    }
    gd.commit().await?;
    Ok(true)
}

// ------------------------------------------------------------------------------------------------------------ cất kết quả
/// kho_tep.KhoTep.nhap: băm file, chép qua tên tạm cùng thư mục rồi đổi tên → (sha256, số byte).
fn nhap_kho(goc_kho: &Path, nguon: &Path) -> KqB<(String, i64)> {
    let byte = std::fs::read(nguon).map_err(|_| Hong::Chung)?;
    let sha: String = Sha256::digest(&byte).iter().map(|b| format!("{b:02x}")).collect();
    let co = i64::try_from(byte.len()).map_err(|_| Hong::Chung)?;
    let dich = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    if dich.is_file() && std::fs::metadata(&dich).is_ok_and(|m| m.len() == byte.len() as u64) {
        return Ok((sha, co));
    }
    if let Some(cha) = dich.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    }
    let tam = dich.with_extension(format!("{}.tam", std::process::id()));
    std::fs::write(&tam, &byte).map_err(|_| Hong::Chung)?;
    std::fs::rename(&tam, &dich).map_err(|_| {
        let _ = std::fs::remove_file(&tam);
        Hong::Chung
    })?;
    Ok((sha, co))
}

/// bo_chay.luu_bao_cao phần đọc file vùng tạm: file báo cáo mới nhất, file kiểm đã chuẩn hóa đường dẫn.
/// → (tên gốc, thư mục chứa, kiem).
fn doc_ket_qua(vung: &VungTam) -> KqB<(String, PathBuf, Value)> {
    let mut ds: Vec<PathBuf> = cau_hinh::phien::file_bao_cao(&vung.bao_cao)
        .into_iter()
        .filter(|p| {
            p.file_name()
                .and_then(|n| n.to_str())
                .is_some_and(|n| n.starts_with("BaoCao_ThuThap_OCR_"))
        })
        .collect();
    ds.sort_by_key(|p| std::fs::metadata(p).and_then(|m| m.modified()).ok());
    let Some(f) = ds.pop() else {
        return Err(Hong::KhongChay(
            "Bước 5 chạy xong nhưng không thấy file báo cáo — báo quản trị viên xem nhật ký của việc.".into(),
            String::new(),
        ));
    };
    let ten_goc = f.file_name().unwrap().to_string_lossy().into_owned();
    let stem = Path::new(&ten_goc).file_stem().unwrap().to_string_lossy().into_owned();
    let kiem = std::fs::read_to_string(vung.log.join(format!("{stem}_kiem.json")))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .unwrap_or_else(|| json!({}));
    let mut kiem = match kiem {
        Value::Object(o) => o,
        _ => return Err(Hong::Chung), // kiem không phải dict: bản Python lỗi không lường ở luu_bao_cao
    };
    for k in ["bao_cao", "mau", "ra_soat"] {
        match kiem.get(k).cloned() {
            Some(Value::String(s)) => {
                let ten = Path::new(&s)
                    .file_name()
                    .map(|n| n.to_string_lossy().into_owned())
                    .unwrap_or_default();
                kiem.insert(k.into(), Value::String(ten));
            }
            Some(Value::Array(a)) => {
                let moi: Vec<Value> = a
                    .iter()
                    .map(|x| {
                        let s = x.as_str().map(str::to_string).unwrap_or_else(|| x.to_string());
                        let p = Path::new(&s);
                        let cha = p
                            .parent()
                            .and_then(|c| c.file_name())
                            .map(|n| n.to_string_lossy().into_owned())
                            .unwrap_or_default();
                        let ten = p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
                        Value::String(format!("{cha}/{ten}"))
                    })
                    .collect();
                kiem.insert(k.into(), Value::Array(moi));
            }
            _ => {}
        }
    }
    Ok((ten_goc, f.parent().unwrap().to_path_buf(), Value::Object(kiem)))
}

/// thong_bao_kq.ten_file: BaoCao_ThuThap_OCR_<x>.xlsx → ThongBao_KetQua_<x>.docx.
fn ten_file_thong_bao(bao_cao: &str) -> String {
    let stem = Path::new(bao_cao)
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default();
    format!("ThongBao_KetQua_{}.docx", stem.strip_prefix("BaoCao_ThuThap_OCR_").unwrap_or(&stem))
}

/// bo_chay._ra_thong_bao / _ra_ho_so_kem trên kiem đã cất.
fn ra_thong_bao(tb: Option<&Value>) -> Value {
    let Some(tb) = tb.filter(|t| t.is_object() && that(t.get("tep_id"))) else {
        return Value::Null;
    };
    let mut so: Vec<Value> = tb
        .get("cap")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter(|c| c.is_object()).filter_map(|c| c.get("so").cloned()).collect())
        .unwrap_or_default();
    so.sort_by(|a, b| a.as_i64().cmp(&b.as_i64()));
    json!({"ten": tb.get("ten").cloned().unwrap_or_else(|| json!("")), "so_ho_so": tb.get("ho_so"), "so": so})
}

fn ra_ho_so_kem(xh: Option<&Value>) -> Value {
    let Some(xh) = xh.filter(|t| t.is_object() && that(t.get("tep_id"))) else {
        return Value::Null;
    };
    json!({
        "ten": format!("{}.zip", xh.get("ten").and_then(Value::as_str).unwrap_or("ho_so")),
        "cach": xh.get("cach"),
        "so_ho_so": xh.get("ho_so"),
        "so_tep": xh.get("so_tep"),
        "co": xh.get("co"),
        "thieu_tep": xh.get("thieu").cloned().unwrap_or_else(|| json!(0)),
        "ho_so_khong_tep": xh.get("ho_so_khong_file").cloned().unwrap_or_else(|| json!(0)),
    })
}

enum KetThuc {
    Xong,
    MatViec,
    Chung,
    Hong(String),
}

/// dong_bo.phat: khóa sự kiện rồi thêm dòng su_kien.
async fn phat_su_kien(
    gd: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    dia_ban_id: i64,
    loai: &str,
    doi_tuong: &str,
    doi_tuong_id: Option<&str>,
    du_lieu: &Value,
) -> Result<(), sqlx::Error> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(KHOA_SU_KIEN)
        .execute(&mut **gd)
        .await?;
    sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, $2, $3, $4, $5)")
        .bind(dia_ban_id)
        .bind(loai)
        .bind(doi_tuong)
        .bind(doi_tuong_id)
        .bind(du_lieu)
        .execute(&mut **gd)
        .await?;
    Ok(())
}

/// bo_chay._cat_tep: file → kho tệp + bảng tep → id.
async fn cat_tep(gd: &mut sqlx::Transaction<'_, sqlx::Postgres>, goc_kho: &Path, f: &Path) -> Result<i64, sqlx::Error> {
    let (sha, co) = nhap_kho(goc_kho, f).map_err(|_| sqlx::Error::Io(std::io::Error::other("cất tệp hỏng")))?;
    let co_san: Option<i64> = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(&sha)
        .fetch_optional(&mut **gd)
        .await?;
    match co_san {
        Some(id) => Ok(id),
        None => {
            sqlx::query_scalar("INSERT INTO tep (sha256, co) VALUES ($1, $2) RETURNING id")
                .bind(&sha)
                .bind(co)
                .fetch_one(&mut **gd)
                .await
        }
    }
}

/// Giao dịch cuối của lam_bao_cao: lịch sử tu_dong → cất báo cáo → khóa ghi sổ → nhật ký them bao_cao →
/// áp sổ → sự kiện them bao_cao (+ sua theo_doi) → báo xong kèm ket_qua. Mất việc ở bước báo xong thì bỏ
/// cả giao dịch như bản Python.
#[allow(clippy::too_many_arguments)]
async fn giao_dich_cuoi(
    kn: &mut PgConnection,
    v: &DaNhan,
    cb: &ChuanBi,
    vung: &VungTam,
    goc_kho: &Path,
    ten_goc: &str,
    thu_muc: &Path,
    mut kiem: Value,
    cac_ap: &[ApTab],
    log_sach: &str,
) -> KetThuc {
    let mut gd = match kn.begin().await {
        Ok(gd) => gd,
        Err(_) => return KetThuc::Chung,
    };
    let lam = async {
        // lich_su.dat_viec(nguoi_tao): người xếp việc còn tồn tại mới ghi id + email
        let v_doc = ViecDoc {
            dia_ban_id: cb.v.dia_ban_id,
            ma: cb.v.ma.clone(),
            cau_hinh: Map::new(),
            dot: cb.v.dot.clone(),
            nguoi_xep: if cb.v.email_xep.is_some() { cb.v.nguoi_xep } else { None },
            email_xep: cb.v.email_xep.clone(),
        };
        let luot = luot_moi();
        dat_lich_su(&mut gd, &v_doc, &luot, false).await?;
        // luu_bao_cao: cất file báo cáo + Word thông báo, tên trùng thì thêm (2), (3)…
        let tep_id = cat_tep(&mut gd, goc_kho, &thu_muc.join(ten_goc)).await?;
        let dau = if cb.gom {
            "bao_cao_ocr".to_string()
        } else {
            format!("dot/{}/bao_cao", cb.cac_po[0].ma)
        };
        let (stem, duoi) = match ten_goc.rsplit_once('.') {
            Some((s, d)) => (s.to_string(), format!(".{d}")),
            None => (ten_goc.to_string(), String::new()),
        };
        let mut ten = ten_goc.to_string();
        let mut n = 1;
        loop {
            let trung: Option<i64> = sqlx::query_scalar("SELECT id FROM bao_cao WHERE dia_ban_id = $1 AND duong_dan = $2")
                .bind(cb.v.dia_ban_id)
                .bind(format!("{dau}/{ten}"))
                .fetch_optional(&mut *gd)
                .await?;
            if trung.is_none() {
                break;
            }
            n += 1;
            ten = format!("{stem} ({n}){duoi}");
        }
        if let Some(tb) = kiem.get("thong_bao").cloned()
            && tb.is_object()
            && let Some(tep_tb) = tb.get("tep").and_then(Value::as_str)
        {
            let ten_tb = Path::new(tep_tb)
                .file_name()
                .map(|x| x.to_string_lossy().into_owned())
                .unwrap_or_default();
            let f_tb = thu_muc.join(&ten_tb);
            if f_tb.is_file() {
                let tep_tb_id = cat_tep(&mut gd, goc_kho, &f_tb).await?;
                let mut tb_moi = tb.as_object().unwrap().clone();
                tb_moi.insert("tep_id".into(), json!(tep_tb_id));
                tb_moi.insert("ten".into(), json!(ten_file_thong_bao(&ten)));
                kiem.as_object_mut().unwrap().insert("thong_bao".into(), Value::Object(tb_moi));
            }
        }
        kiem.as_object_mut().unwrap().insert("drive".into(), json!({"trang_thai": "cho"}));
        let cac_phien: Vec<String> = if cb.gom {
            cb.cac_po.iter().map(|p| p.ma.clone()).collect()
        } else {
            Vec::new()
        };
        let (bc_id, tao_luc): (i64, String) = sqlx::query_as(concat!(
            "INSERT INTO bao_cao (dia_ban_id, phien_ocr_id, cac_phien, viec_id, ten, duong_dan, tep_id, tham_so, kiem, nguoi_tao_id)
             VALUES ($1, $2, $3::jsonb, $4, $5, $6, $7, $8::jsonb, $9::jsonb, $10) RETURNING id, ",
            crate::sql_gio!("tao_luc")
        ))
        .bind(cb.v.dia_ban_id)
        .bind(if cb.gom { None } else { Some(cb.cac_po[0].id) })
        .bind(json!(cac_phien).to_string())
        .bind(v.id)
        .bind(&ten)
        .bind(format!("{dau}/{ten}"))
        .bind(tep_id)
        .bind(Value::Object(cb.tham_so.clone()).to_string())
        .bind(kiem.to_string())
        .bind(cb.v.nguoi_xep)
        .fetch_one(&mut *gd)
        .await?;
        let tao_luc = if tao_luc.get(19..26) == Some(".000000") {
            format!("{}{}", &tao_luc[..19], &tao_luc[26..])
        } else {
            tao_luc
        };
        // theo_doi.khoa_ghi_so trước khóa dòng sổ / khóa sự kiện
        sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
            .bind(KHOA_GHI_SO)
            .bind(i32::try_from(cb.v.dia_ban_id.rem_euclid(2_000_000_000)).unwrap_or(0))
            .execute(&mut *gd)
            .await?;
        let cac_ma: Vec<&str> = cb.cac_po.iter().map(|p| p.ma.as_str()).collect();
        // nhat_ky.ghi(phiên, None, 'them', 'bao_cao', bc.id, sau={ten, phien, tham_so}, dia_ban_id)
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES (NULL, NULL, $1, 'them', 'bao_cao', $2, 'null'::jsonb, $3)",
        )
        .bind(cb.v.dia_ban_id)
        .bind(bc_id.to_string())
        .bind(json!({"ten": ten, "phien": cac_ma.join(", "), "tham_so": cb.tham_so}))
        .execute(&mut *gd)
        .await?;
        // theo_doi.ap_tu_file (mọi cột) khi địa bàn có sổ và Bước 5 để lại file sổ
        let so = if vung.truoc.is_some() && vung.so_theo_doi.is_file() {
            let mut kq = KetQuaAp::default();
            for ap in cac_ap {
                ap_tab(&mut gd, cb.v.dia_ban_id, ap, &mut kq).await?;
            }
            Some(kq)
        } else {
            None
        };
        // dong_bo.phat(phiên, 'them', 'bao_cao', bc.id, dia_ban_id, ra_bao_cao(bc))
        let k = &kiem;
        let ra = json!({
            "id": bc_id,
            "phien_ocr_id": if cb.gom { Value::Null } else { json!(cb.cac_po[0].id) },
            "cac_phien": cac_phien,
            "ten": ten,
            "duong_dan": format!("{dau}/{ten}"),
            "tao_luc": tao_luc,
            "nguoi_tao_id": cb.v.nguoi_xep,
            "tham_so": cb.tham_so,
            "so_dong": k.get("dong"),
            "chua_dat_chuan": k.get("chua_dat_chuan"),
            "so_ho_so": k.get("ho_so").and_then(Value::as_object).map_or(0, |o| o.len()),
            "dat_kiem_cong_thuc": k.get("kiem_cong_thuc").and_then(|x| x.get("dat")),
            "pham_vi": k.get("pham_vi"),
            "ban_giao": Value::Null,
            "thong_bao": ra_thong_bao(k.get("thong_bao")),
            "ho_so_kem": ra_ho_so_kem(k.get("xuat_ho_so")),
        });
        phat_su_kien(&mut gd, cb.v.dia_ban_id, "them", "bao_cao", Some(&bc_id.to_string()), &ra).await?;
        if let Some(so) = &so
            && (so.sua > 0 || so.them > 0)
        {
            let tom_tat = json!({
                "sua": so.sua, "them": so.them, "giu_cua_nguoi_khac": so.giu_cua_nguoi_khac, "bao_cao": ten,
            });
            sqlx::query(
                "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
                 VALUES (NULL, NULL, $1, 'cap_nhat', 'theo_doi', $2, 'null'::jsonb, $3)",
            )
            .bind(cb.v.dia_ban_id)
            .bind(cb.v.dia_ban_id.to_string())
            .bind(&tom_tat)
            .execute(&mut *gd)
            .await?;
            phat_su_kien(
                &mut gd,
                cb.v.dia_ban_id,
                "sua",
                "theo_doi",
                Some(&cb.v.dia_ban_id.to_string()),
                &tom_tat,
            )
            .await?;
        }
        let mut ket_qua = json!({
            "bao_cao_id": bc_id,
            "ten": ten,
            "so_theo_doi": so.as_ref().map(|s| json!({"sua": s.sua, "them": s.them, "giu_cua_nguoi_khac": s.giu_cua_nguoi_khac})),
            "nhat_ky": log_sach,
        });
        if that(cb.tham_so.get("xuat_ho_so")) {
            // xuat_ho_so hợp lệ đã giao Python; giá trị lạ thì ho_so_kem = _ra_ho_so_kem(kiem) như bản Python
            ket_qua
                .as_object_mut()
                .unwrap()
                .insert("ho_so_kem".into(), ra_ho_so_kem(k.get("xuat_ho_so")));
        }
        let con_giu = viec_chung::xong_ket_qua(&mut NenViec(&mut gd), v.id, v.lan_nhan, &ket_qua.to_string())
            .await?
            .is_some();
        Ok::<bool, sqlx::Error>(con_giu)
    }
    .await;
    match lam {
        Ok(true) => match gd.commit().await {
            Ok(()) => KetThuc::Xong,
            Err(e) => KetThuc::Hong(format!("việc {}: giao dịch cuối hỏng: {}", v.id, super::loai_loi(&e))),
        },
        Ok(false) => {
            let _ = gd.rollback().await;
            KetThuc::MatViec
        }
        Err(_) => {
            let _ = gd.rollback().await;
            KetThuc::Chung
        }
    }
}

/// Giao dịch báo lỗi việc (viec.bao_loi không thử lại) như cuối lam_bao_cao; lỗi CSDL ở đây bản Python không bắt → Hong.
async fn bao_loi(kn: &mut PgConnection, v: &DaNhan, cau: &str, log: &str) -> Kq<KqThan> {
    let hong = |e: sqlx::Error| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e)));
    let mut gd = kn.begin().await.map_err(hong)?;
    let ket_qua = (!log.is_empty()).then(|| json!({"nhat_ky": log}).to_string());
    let con_giu = viec_chung::bao_loi_ket_thuc(&mut NenViec(&mut gd), v.id, v.lan_nhan, cau, ket_qua.as_deref())
        .await
        .map_err(hong)?;
    gd.commit().await.map_err(hong)?;
    Ok(if con_giu { KqThan::Loi } else { KqThan::MatViec })
}

/// Thân việc `bao_cao` (bo_chay.lam_bao_cao) cho vòng nhận việc bản Rust.
pub(super) async fn lam(kn: &mut PgConnection, v: &DaNhan, dung: &mut watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc_kho) = super::lam_viec::goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    let goc_du_an = match std::env::current_dir() {
        Ok(d) if d.join("scripts").join("5_export_ocr_report.py").is_file() => d,
        _ => {
            return Ok(KqThan::GiaoPython(
                "không thấy scripts/5_export_ocr_report.py ở thư mục đang chạy".into(),
            ));
        }
    };
    match lam_trong(kn, v, dung, &goc_kho, &goc_du_an).await {
        Ok(kq) => Ok(kq),
        Err(LamHong::Thoat(t)) => Err(t),
        Err(LamHong::Hong(Hong::Giao(vi))) => Ok(KqThan::GiaoPython(vi)),
        Err(LamHong::Hong(Hong::Dung)) => Ok(KqThan::Dung),
        Err(LamHong::Hong(Hong::KhongChay(cau, log))) => bao_loi(kn, v, &cau, &log).await,
        Err(LamHong::Hong(Hong::Chung)) => {
            eprintln!("lam-viec: lỗi khi làm việc bao_cao {}", v.id);
            bao_loi(kn, v, CAU_CHUNG, "").await
        }
    }
}

enum LamHong {
    Hong(Hong),
    Thoat(Thoat),
}

impl From<Hong> for LamHong {
    fn from(h: Hong) -> Self {
        LamHong::Hong(h)
    }
}

async fn lam_trong(
    kn: &mut PgConnection,
    v: &DaNhan,
    dung: &mut watch::Receiver<bool>,
    goc_kho: &Path,
    goc_du_an: &Path,
) -> Result<KqThan, LamHong> {
    let Some(cb) = doc_chuan_bi(kn, v).await? else {
        return Ok(KqThan::MatViec);
    };
    let vung_xoa = vung_tam_moi("banin_buoc5")?;
    let goc = vung_xoa.0.clone();
    let (cb, vung) = tokio::task::spawn_blocking(move || dung_vung_tam(cb, goc))
        .await
        .map_err(|_| Hong::Chung)??;
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    // bao(CAU_CHAY_BUOC_5): gia hạn thuê; mất việc thì dừng ở đó như LoiApi của bản Python
    match bao_tien_do(kn, v, CAU_CHAY_BUOC_5).await {
        Ok(true) => {}
        Ok(false) => return Ok(KqThan::MatViec),
        Err(_) => return Err(Hong::Chung.into()),
    }
    let (ma, log) = chay_buoc_5(goc_du_an, &vung, &cb, dung).await?;
    let goc_chu = vung.goc.to_string_lossy();
    let log_sach: String = {
        let sach = log.replace(goc_chu.as_ref(), "");
        let n = sach.chars().count();
        sach.chars().skip(n.saturating_sub(6000)).collect()
    };
    if ma != 0 {
        return Err(Hong::KhongChay(cau_loi_buoc(&log, &vung.goc, "Bước 5"), log_sach).into());
    }
    let (ten_goc, thu_muc, kiem) = doc_ket_qua(&vung)?;
    let cac_ap = if vung.truoc.is_some() && vung.so_theo_doi.is_file() {
        let so_duong = vung.so_theo_doi.clone();
        let truoc = vung.truoc.clone().unwrap_or_default();
        tokio::task::spawn_blocking(move || chuan_bi_ap(&so_duong, &truoc, None))
            .await
            .map_err(|_| Hong::Chung)??
    } else {
        Vec::new()
    };
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    match giao_dich_cuoi(kn, v, &cb, &vung, goc_kho, &ten_goc, &thu_muc, kiem, &cac_ap, &log_sach).await {
        KetThuc::Xong => Ok(KqThan::Xong),
        KetThuc::MatViec => Ok(KqThan::MatViec),
        KetThuc::Chung => Err(Hong::Chung.into()),
        KetThuc::Hong(cau) => Err(LamHong::Thoat(Thoat::Hong(cau))),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn cau_loi_buoc_5() {
        let goc = Path::new("/tmp/banin_buoc5_x");
        assert_eq!(
            cau_loi_buoc(
                "✗ Còn 2 dòng chưa đạt chuẩn. Đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất.",
                goc,
                "Bước 5"
            ),
            "Còn 2 dòng chưa đạt chuẩn. Đặt Đã kiểm / Loại bỏ; hoặc chọn chế độ Tách để xuất."
        );
        assert_eq!(
            cau_loi_buoc("Traceback…", goc, "Bước 5"),
            "Bước 5 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc."
        );
    }

    #[test]
    fn ten_thong_bao_theo_bao_cao() {
        assert_eq!(
            ten_file_thong_bao("BaoCao_ThuThap_OCR_thon_a_15-11-2026_10h00.xlsx"),
            "ThongBao_KetQua_thon_a_15-11-2026_10h00.docx"
        );
        assert_eq!(ten_file_thong_bao("BaoCao_ThuThap_OCR_x (2).xlsx"), "ThongBao_KetQua_x (2).docx");
    }

    #[test]
    fn that_nhu_python() {
        assert!(!that(None) && !that(Some(&json!(null))) && !that(Some(&json!(0))) && !that(Some(&json!(""))));
        assert!(that(Some(&json!(1))) && that(Some(&json!("khong"))) && that(Some(&json!({"a": 1}))));
    }
}
