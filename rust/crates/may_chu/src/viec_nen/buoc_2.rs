//! Thân việc nền `buoc_2` bản Rust = `trung_tam/buoc_2.lam`: dựng vùng tạm (dia_ban.json / thon.json / Biểu 1 như
//! `bo_chay.dung_dia_ban`, danh sách phân loại từ cây tệp, sổ theo dõi dựng lại từ CSDL như `theo_doi.dung_file` bằng
//! `buoc_2::ghi::write_tracker`), chạy Bước 2 đúng lệnh bản Python chạy (`scripts/lenh_rust.py`: `banin buoc-2` khi
//! `BANIN_LENH_RUST` bật buoc-2 và có nhị phân, nhường mã 75 thì script `scripts/2_gcn_tracker.py`; không bật thì script
//! Python — cùng môi trường `GTDD_DATA_ROOT` / `GTDD_DIA_BAN`, hạn 1.500 giây), đọc sheet "Xung đột nguồn", rồi một giao
//! dịch cuối: khóa ghi sổ theo địa bàn, ngữ cảnh lịch sử `tu_dong` (người xếp việc, thêm hàng loạt không vào lịch sử từng
//! ô), áp thửa mới + ô `COT_DIEN` vừa điền như `theo_doi.ap_tu_file(chi_cot=COT_DIEN)` (ô người khác vừa sửa giữ của họ),
//! nhật ký + sự kiện khi có đổi, báo xong kèm `ket_qua` như bản Python. Hỏng kiểu `KhongChayDuoc` / lỗi không lường thì
//! báo lỗi việc kèm đúng câu bản Python (không thử lại).
//!
//! Dạng chưa chắc làm trùng thì giao cả việc cho bản Python TRƯỚC khi ghi gì: `tham_so.dot` không phải chuỗi không trống,
//! mã địa bàn / mã phiên dạng lạ, `cau_hinh` không phải dict, ô sổ không phải chữ, tệp nguồn đã rời bộ đệm mà máy chủ nối
//! Drive (bản Python tải về), không thấy script Bước 2 ở thư mục đang chạy (gốc dự án của bản Python), phần dựng sổ
//! nhường. Tín hiệu dừng: xét trước khi chạy Bước 2, trong lúc chạy (giết tiến trình con) và trước giao dịch cuối, rồi trả
//! việc về hàng như đường Python.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use buoc_2::cot::{ALL_COLUMNS, CAC_SHEET_THUA, CHECK_COLUMN, CONFLICT_COLUMNS, CONFLICT_SHEET, COT_DIEN, KHOA};
use buoc_2::ghi::{KieuO, SheetRa};
use buoc_2::khung::Khung;
use buoc_2::o::{O, chuan_so, s as s_o};
use cau_hinh::duong_dan::{PHAN_LOAI_FILE, cua_dia_ban, thu_muc_dot};
use loi::gia::{Tu, V};
use loi::ui_core::so_theo_doi as so_io;
use serde_json::{Map, Value, json};
use sqlx::{Connection, PgConnection, Row};
use tokio::sync::watch;
use xlsx::{CacVung, Cua, Doi, GiaTri, Luc, Nen, Phong, So, Vien};

use super::lam_viec::{KqThan, Nen as NenViec};
use super::{Kq, Thoat};
use crate::viec_chung::{self, DaNhan};

/// buoc_2.HAN_SCRIPT / SO_XUNG_DOT_GIU
const HAN_SCRIPT: u64 = 1500;
const SO_XUNG_DOT_GIU: usize = 200;
/// theo_doi.LO_KHOA / KHOA_GHI_SO, dong_bo.KHOA_SU_KIEN
const LO_KHOA: usize = 5000;
const KHOA_GHI_SO: i32 = 731_420_004;
const KHOA_SU_KIEN: i64 = 731_420_001;
/// kho_tep.CHAM_LAI_GIAY
const CHAM_LAI_GIAY: u64 = 3600;
const CAU_CHUNG: &str = "Máy chủ gặp lỗi khi chạy Bước 2 — báo quản trị viên.";

/// Lỗi của thân việc, theo đúng ba nhánh `except` của `buoc_2.lam` cộng hai dạng riêng của vòng nhận việc.
pub(super) enum Hong {
    /// KhongChayDuoc(câu, nhật ký)
    KhongChay(String, String),
    /// Lỗi không lường: câu chung, không nhật ký.
    Chung,
    /// Dạng chưa chắc, chưa ghi gì: giao cả việc cho bản Python.
    Giao(String),
    /// Cờ dừng bật giữa chừng.
    Dung,
}

pub(super) type KqB<T> = Result<T, Hong>;

pub(super) fn giao<T>(vi: &str) -> KqB<T> {
    Err(Hong::Giao(vi.to_string()))
}

/// Dòng sổ / dòng file: {tên cột: chữ} giữ thứ tự cột.
pub(super) type Dong = Vec<(String, String)>;

fn lay<'a>(d: &'a Dong, c: &str) -> &'a str {
    d.iter().find(|x| x.0 == c).map_or("", |x| x.1.as_str())
}

/// theo_doi.cot_gia_tri: mọi cột trừ STT và Kiểm tra.
fn cot_gia_tri() -> Vec<&'static str> {
    ALL_COLUMNS.iter().copied().filter(|c| *c != "STT" && *c != CHECK_COLUMN).collect()
}

/// tracker_io._s trên chữ: NFC + bỏ khoảng trắng hai đầu.
fn s_chu(v: &str) -> String {
    s_o(&O::Chu(v.to_string()))
}

/// theo_doi._tu_dong: gia_tri chỉ ô có giá trị (đã _s) + khoa_tim / da_nop tính lại. None khi phần tính của loi nhường.
fn tu_dong(d: &Dong) -> Option<(Map<String, Value>, String, bool, bool)> {
    let mut gia_tri = Map::new();
    let mut rec = Tu(Vec::new());
    for c in cot_gia_tri() {
        let v = s_chu(lay(d, c));
        rec.0.push((c.into(), V::from(v.clone())));
        if !v.is_empty() {
            gia_tri.insert(c.to_string(), Value::String(v));
        }
    }
    Some((
        gia_tri,
        so_io::khoa_tim(&rec).ok()?,
        so_io::da_nop_gcn(&rec).ok()?,
        so_io::da_nop_don(&rec).ok()?,
    ))
}

// ------------------------------------------------------------------------------------------------------------ đọc chuẩn bị
pub(super) struct ViecDoc {
    pub(super) dia_ban_id: i64,
    pub(super) ma: String,
    pub(super) cau_hinh: Map<String, Value>,
    pub(super) dot: String,
    pub(super) nguoi_xep: Option<i64>,
    pub(super) email_xep: Option<String>,
}

pub(super) struct DaLam {
    pub(super) ten: String,
    pub(super) sheet: String,
    /// dong → (ma, chu, to_thua, dia_chi) của các dòng vào Biểu 1 (doc_da_lam: chỉ dòng có khoa_ma / to_thua).
    pub(super) theo_dong: BTreeMap<i32, (String, Option<String>, String, Option<String>)>,
}

/// Một dòng sổ hiện có: (tab, mã, dòng gia_tri đủ cột; None = cột không có trong gia_tri).
pub(super) type DongSoCu = (String, String, Vec<(String, Option<String>)>);
/// Một dòng đổi khi áp: (mã, dòng lúc dựng, cột COT_DIEN đổi).
type DongDoi = (String, Dong, Vec<(String, String)>);

struct ChuanBi {
    v: ViecDoc,
    nguon_trong_kho: PathBuf,
    thon: Value,
    da_lam: Option<DaLam>,
    /// Sổ hiện có theo thứ tự dung_file: (tab, mã, dòng gia_tri đủ cột; None = cột không có trong gia_tri).
    so: Vec<DongSoCu>,
}

async fn doc_chuan_bi(kn: &mut PgConnection, v: &DaNhan, goc_kho: &Path) -> KqB<Option<ChuanBi>> {
    let dong = sqlx::query(
        "SELECT v.dia_ban_id, v.tham_so, v.nguoi_tao_id, d.ma, d.cau_hinh,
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
    let tham_so: Value = dong.try_get("tham_so").map_err(|_| Hong::Chung)?;
    let dot = match tham_so.get("dot") {
        Some(Value::String(s)) if !s.is_empty() => s.clone(),
        _ => return giao("tham_so.dot dạng lạ"),
    };
    let ma: String = dong.try_get("ma").map_err(|_| Hong::Chung)?;
    let cau_hinh: Value = dong.try_get("cau_hinh").map_err(|_| Hong::Chung)?;
    let Value::Object(cau_hinh) = cau_hinh else {
        return giao("dia_ban.cau_hinh không phải dict");
    };
    // vùng tạm đặt dưới thư mục tạm của hệ điều hành; đường dẫn địa bàn / phiên tính từ một gốc giả để kiểm dạng trước
    let dd = match cua_dia_ban(Path::new(""), &ma) {
        Ok(dd) => dd,
        Err(_) => return giao("mã địa bàn dạng lạ"),
    };
    if thu_muc_dot(&dot, &dd.dot).is_err() {
        return giao("mã phiên dạng lạ");
    }
    let v_doc = ViecDoc {
        dia_ban_id,
        ma,
        cau_hinh,
        dot,
        nguoi_xep: dong.try_get("nguoi_tao_id").map_err(|_| Hong::Chung)?,
        email_xep: dong.try_get("email_xep").map_err(|_| Hong::Chung)?,
    };
    // dung_vung_tam: tệp danh sách phân loại trong cây tệp trước tiên
    let duong_nguon = format!("dot/{}/phan_loai/{PHAN_LOAI_FILE}", v_doc.dot);
    let sha: Option<String> =
        sqlx::query_scalar("SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2")
            .bind(dia_ban_id)
            .bind(&duong_nguon)
            .fetch_optional(&mut *kn)
            .await
            .map_err(|_| Hong::Chung)?;
    let Some(sha) = sha else {
        return Err(Hong::KhongChay(
            "Máy chủ không còn danh sách phân loại — chạy Bước 1 chế độ Phân loại rồi chạy lại.".into(),
            String::new(),
        ));
    };
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return giao("sha256 tệp nguồn dạng lạ");
    }
    let nguon_trong_kho = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    if !nguon_trong_kho.is_file() {
        // kho.mo: đã rời bộ đệm thì tải về từ Drive khi máy chủ nối Drive — phần đó giao bản Python
        if crate::cau_hinh::lay("TRUNG_TAM_KHO_DRIVE_TOKEN").is_some() {
            return giao("tệp nguồn đã rời bộ đệm, máy chủ nối Drive");
        }
        return Err(Hong::KhongChay(
            "Máy chủ thiếu tệp danh sách phân loại — quản trị viên đưa file lên lại.".into(),
            String::new(),
        ));
    }
    // kho.mo chạm lại giờ sửa tối đa mỗi giờ (thứ tự dọn bộ đệm); hỏng thì thôi như bản Python
    if let Ok(md) = std::fs::metadata(&nguon_trong_kho)
        && let Ok(sua) = md.modified()
        && SystemTime::now().duration_since(sua).is_ok_and(|d| d.as_secs() > CHAM_LAI_GIAY)
        && let Ok(f) = std::fs::File::options().write(true).open(&nguon_trong_kho)
    {
        let _ = f.set_modified(SystemTime::now());
    }
    // bo_chay.dung_dia_ban: thon.json từ bảng thon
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
        if !to.is_null() && to != json!([]) && to != json!("") && to != json!(false) && to != json!(0) {
            to_ban_do.insert(ten.clone(), to);
        }
        // thon_cu dưới CSDL là danh sách [{"ten","to"}] giữ thứ tự khai (ThonCuGiuThuTu); dạng dict cũ giữ nguyên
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
    // danh sách đã làm (Biểu 1) khi địa bàn đã nhập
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
                // doc_da_lam: dòng chỉ vào dl.ma (có khoa_ma) / dl.to_thua (có to_thua); ghi_bieu_1 gộp theo số dòng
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
    // theo_doi.dung_file: cả sổ, THEO DÕI trước HỒ SƠ OCR (tab desc), rồi thu_tu, id
    let cac = sqlx::query("SELECT tab, ma_to_thua, gia_tri FROM theo_doi_thua WHERE dia_ban_id = $1 ORDER BY tab DESC, thu_tu, id")
        .bind(dia_ban_id)
        .fetch_all(&mut *kn)
        .await
        .map_err(|_| Hong::Chung)?;
    let cot = cot_gia_tri();
    let mut so = Vec::with_capacity(cac.len());
    for r in &cac {
        let tab: String = r.try_get("tab").map_err(|_| Hong::Chung)?;
        let ma_to_thua: String = r.try_get("ma_to_thua").map_err(|_| Hong::Chung)?;
        let gia_tri: Value = r.try_get("gia_tri").map_err(|_| Hong::Chung)?;
        let Value::Object(gt) = gia_tri else {
            return giao("gia_tri không phải dict");
        };
        let mut dong: Vec<(String, Option<String>)> = Vec::with_capacity(cot.len());
        for c in &cot {
            match gt.get(*c) {
                None | Some(Value::Null) => dong.push((c.to_string(), None)),
                Some(Value::String(s)) => dong.push((c.to_string(), Some(s.clone()))),
                Some(_) => return giao("ô sổ không phải chữ"),
            }
        }
        so.push((tab, ma_to_thua, dong));
    }
    Ok(Some(ChuanBi {
        v: v_doc,
        nguon_trong_kho,
        thon,
        da_lam,
        so,
    }))
}

// ------------------------------------------------------------------------------------------------------------ dựng vùng tạm
struct VungTam {
    goc: PathBuf,
    nguon: PathBuf,
    so: PathBuf,
    /// Bản sổ lúc dựng {(tab, mã): dòng} của dung_file; None khi địa bàn chưa có sổ.
    truoc: Option<HashMap<(String, String), Dong>>,
}

pub(super) fn ghi_json(duong: &Path, noi_dung: &Value) -> KqB<()> {
    if let Some(cha) = duong.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    }
    // _ghi_json: json.dumps(ensure_ascii=False) — thứ tự khóa của dict giữ nguyên
    let chu = serde_json::to_string(noi_dung).map_err(|_| Hong::Chung)?;
    std::fs::write(duong, chu).map_err(|_| Hong::Chung)
}

/// bo_chay.ghi_bieu_1: Biểu 1 tối giản, tiêu đề dòng 1, mỗi dòng dữ liệu đúng số dòng của file gốc, ô chữ thuần.
pub(super) fn ghi_bieu_1(duong: &Path, dl: &DaLam) -> KqB<()> {
    // COT_BIEU_1 + tiêu đề da_lam (CODE/OWNER/MAP_SHEET/PARCEL/ADDRESS_COLUMN)
    const COT: [(u32, &str); 5] = [
        (3, "Số phát hành GCN"),
        (8, "Họ và tên chủ sử dụng"),
        (22, "Số hiệu tờ trên bản đồ địa chính"),
        (23, "Số thứ tự thửa trên bản đồ địa chính"),
        (24, "Địa chỉ thửa đất"),
    ];
    let mut so = So::moi(&dl.sheet).map_err(|_| Hong::Chung)?;
    {
        let (ws, k) = so.sua(0).map_err(|_| Hong::Chung)?;
        let dat = |ws: &mut xlsx::Sheet, k: &mut xlsx::Kieu, dong: u32, cot: u32, v: &str| -> KqB<()> {
            if v.is_empty() {
                return Ok(());
            }
            let gt = GiaTri::chu_thuan(v).map_err(|_| Hong::Chung)?;
            ws.dat(k, dong, cot, gt).map_err(|_| Hong::Chung)
        };
        for (cot, tieu_de) in COT {
            dat(ws, k, 1, cot, tieu_de)?;
        }
        for (dong, (ma, chu, to_thua, dia_chi)) in &dl.theo_dong {
            let dong = u32::try_from(*dong).map_err(|_| Hong::Chung)?;
            let (to, thua) = match to_thua.split_once('_') {
                Some((to, thua)) => (to, thua),
                None => (to_thua.as_str(), ""),
            };
            for (cot, v) in [
                (3, Some(ma.as_str())),
                (8, chu.as_deref()),
                (22, Some(to)),
                (23, Some(thua)),
                (24, dia_chi.as_deref()),
            ] {
                if let Some(v) = v {
                    dat(ws, k, dong, cot, v)?;
                }
            }
        }
    }
    so.tinh_lai_mac_dinh();
    let byte = so.xong().map_err(|_| Hong::Chung)?;
    if let Some(cha) = duong.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    }
    std::fs::write(duong, byte).map_err(|_| Hong::Chung)
}

/// Mô tả sổ Bước 2 (SheetRa) → byte xlsx, như `banin::ghi_xlsx::so_buoc_2`; dạng chưa làm trùng → giao bản Python.
pub(super) fn so_buoc_2(sheets: &[SheetRa]) -> KqB<Vec<u8>> {
    fn chu(s: &str, cong_thuc: bool) -> KqB<Option<GiaTri>> {
        if s.is_empty() {
            return Ok(None);
        }
        let gt = if cong_thuc { GiaTri::tu_chu(s) } else { GiaTri::chu_thuan(s) };
        gt.map(Some).map_err(|_| Hong::Giao("ô sổ dạng lạ".into()))
    }
    fn gia_tri(o: &O, cong_thuc: bool) -> KqB<Option<GiaTri>> {
        Ok(Some(match o {
            O::Trong => return Ok(None),
            O::Chu(s) => return chu(s, cong_thuc),
            O::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
            O::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
            O::Thuc(_) => return Ok(None),
            O::Bool(b) => GiaTri::Dung(*b),
            O::Ngay(s) => match doc_ngay_gio(s) {
                Some(n) => GiaTri::Luc(Luc::NgayGio(n)),
                None => return giao("ngày giờ dạng lạ"),
            },
            O::Gio(s) => match doc_gio(s) {
                Some(g) => GiaTri::Luc(Luc::Gio(g)),
                None => return giao("giờ dạng lạ"),
            },
            O::Loi(_) | O::NaT => return giao("ô ghi ra dạng lạ"),
        }))
    }
    fn doi(k: &KieuO) -> Doi {
        let mut d = Doi::default();
        if k.dam {
            d = d.phong(Phong {
                dam: true,
                ..Phong::default()
            });
        }
        if let Some(m) = k.nen {
            d.nen = Some(Cua::Moi(Nen { mau: m, mau_sau: None }));
        }
        if k.giua {
            d = d.canh(Some("center"), Some("center"), true);
        }
        if k.vien {
            d.vien = Some(Cua::Moi(Vien { net: "thin", mau: None }));
        }
        if let Some(m) = k.dinh_dang {
            d = d.dang_so(m);
        }
        d
    }
    let ten: Vec<&str> = sheets.iter().map(|s| s.ten.as_str()).collect();
    let Some(dau) = ten.first() else {
        return giao("sổ không có sheet");
    };
    let mut so = So::moi(dau).map_err(|_| Hong::Giao("không dựng được sổ".into()))?;
    for t in ten.iter().skip(1) {
        so.them_sheet(t, None).map_err(|_| Hong::Giao("không dựng được sổ".into()))?;
    }
    if so.cac_sheet().iter().map(|m| m.ten.as_str()).ne(ten.iter().copied()) {
        return giao("tên sheet bị đổi khi thêm");
    }
    for (i, s) in sheets.iter().enumerate() {
        let (ws, k) = so.sua(i).map_err(|_| Hong::Giao("không dựng được sổ".into()))?;
        for (r, dong) in s.o.iter().enumerate() {
            for (c, o) in dong.iter().enumerate() {
                if let Some(g) = gia_tri(o, s.cong_thuc.contains(&(r + 1, c + 1)))? {
                    let (r, c) = (u32::try_from(r + 1), u32::try_from(c + 1));
                    match (r, c) {
                        (Ok(r), Ok(c)) => ws.dat(k, r, c, g).map_err(|_| Hong::Giao("ô sổ dạng lạ".into()))?,
                        _ => return giao("sổ quá lớn"),
                    }
                }
            }
        }
        for (&(r, c), kieu) in &s.kieu {
            match (u32::try_from(r), u32::try_from(c)) {
                (Ok(r), Ok(c)) => ws.doi_kieu(k, r, c, &doi(kieu)).map_err(|_| Hong::Giao("kiểu ô dạng lạ".into()))?,
                _ => return giao("sổ quá lớn"),
            }
        }
        for (chu_c, rong) in &s.rong_cot {
            let Some(c) = xlsx::so_cot(chu_c) else {
                return giao("chữ cột lạ");
            };
            ws.rong_cot(c, *rong);
        }
        for &(r, cao) in &s.cao_dong {
            match u32::try_from(r) {
                Ok(r) => ws.cao_dong(r, cao),
                Err(_) => return giao("sổ quá lớn"),
            }
        }
        for ch in &s.chon {
            let mut tt: Vec<(&str, &str)> = Vec::new();
            if ch.cho_trong {
                tt.push(("allowBlank", "1"));
            }
            if ch.hien_loi {
                tt.push(("showErrorMessage", "1"));
            }
            if let Some(e) = &ch.bao_loi {
                tt.push(("error", e.as_str()));
            }
            let vung = CacVung::doc(&ch.sqref()).map_err(|_| Hong::Giao("vùng chọn dạng lạ".into()))?;
            ws.them_kiem(&vung, "list", &ch.cong_thuc, &tt);
        }
        if let Some(o) = &s.co_dinh {
            ws.khoa_khung(o).map_err(|_| Hong::Giao("khóa khung dạng lạ".into()))?;
        }
        if let Some(v) = &s.loc {
            ws.loc(v);
        }
    }
    so.tinh_lai_mac_dinh();
    so.xong().map_err(|_| Hong::Giao("không dựng được sổ".into()))
}

/// "YYYY-MM-DDTHH:MM:SS[.ffffff]" (datetime.isoformat) → Luc::NgayGio.
fn doc_ngay_gio(s: &str) -> Option<xlsx::ngay::NgayGio> {
    let (n, g) = s.split_once('T')?;
    let p: Vec<&str> = n.split('-').collect();
    let [y, m, d] = p.as_slice() else { return None };
    let so = |x: &str, n: usize| {
        (x.len() == n && x.bytes().all(|b| b.is_ascii_digit()))
            .then(|| x.parse::<u32>().ok())
            .flatten()
    };
    let ngay = loi::ngay::Ngay::moi(i64::from(so(y, 4)?), i64::from(so(m, 2)?), i64::from(so(d, 2)?))?;
    Some(xlsx::ngay::NgayGio { ngay, gio: doc_gio(g)? })
}

/// "HH:MM:SS[.ffffff]" (time.isoformat) → Luc::Gio.
fn doc_gio(s: &str) -> Option<xlsx::ngay::Gio> {
    let (chinh, le) = s.split_once('.').unwrap_or((s, ""));
    let so = |x: &str, n: usize| {
        (x.len() == n && x.bytes().all(|b| b.is_ascii_digit()))
            .then(|| x.parse::<u32>().ok())
            .flatten()
    };
    let p: Vec<&str> = chinh.split(':').collect();
    let [g, m, giay] = p.as_slice() else { return None };
    let micro = if le.is_empty() { 0 } else { so(le, 6)? };
    let g = xlsx::ngay::Gio {
        gio: so(g, 2)?,
        phut: so(m, 2)?,
        giay: so(giay, 2)?,
        micro,
    };
    (g.gio < 24 && g.phut < 60 && g.giay < 60).then_some(g)
}

/// buoc_2.dung_vung_tam + bo_chay.dung_dia_ban + theo_doi.dung_file, trong luồng chặn (ghi file).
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
    let phien = thu_muc_dot(&cb.v.dot, &dd.dot).map_err(|_| Hong::Giao("mã phiên dạng lạ".into()))?;
    let nguon = phien.phan_loai.join(PHAN_LOAI_FILE);
    if let Some(cha) = nguon.parent() {
        std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    }
    std::fs::copy(&cb.nguon_trong_kho, &nguon).map_err(|_| Hong::Chung)?;
    let so_duong = dd.theo_doi;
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
    Ok((
        cb,
        VungTam {
            goc,
            nguon,
            so: so_duong,
            truoc,
        },
    ))
}

// ------------------------------------------------------------------------------------------------------------ chạy Bước 2
/// bo_chay.cau_loi(log, goc, 'Bước 2'): dòng ✗ cuối cùng, bỏ đường dẫn vùng tạm, tối đa 1.000 ký tự.
pub(super) fn cau_loi_buoc(log: &str, goc: &Path, buoc: &str) -> String {
    let dong: Vec<&str> = log.lines().map(str::trim).filter(|d| d.starts_with('✗')).collect();
    let Some(cuoi) = dong.last() else {
        return format!("{buoc} dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.");
    };
    let mut cau = cuoi.trim_start_matches(['✗', ' ']).trim().to_string();
    let goc = goc.to_string_lossy();
    for duong in [goc.as_ref(), &goc.replace('\\', "/")] {
        cau = cau.replace(duong, "").replace(&duong.to_lowercase(), "");
    }
    cau = cau.replace("chạy với --tach-chua-dat", "chọn chế độ Tách");
    cau.chars().take(1000).collect()
}

/// buoc_2.chay_buoc_2: đúng lệnh `lenh_rust.lenh(script, ['--input', nguon])` của bản Python, cùng môi trường, thư mục
/// làm việc là gốc dự án (thư mục đang chạy của vòng nhận việc, như `python -m trung_tam.lam_viec`); hạn HAN_SCRIPT giây
/// thì giết và trả mã 124 kèm câu quá hạn; cờ dừng bật thì giết và trả Dung. → (mã thoát, stdout + stderr).
async fn chay_buoc_2(goc_du_an: &Path, vung: &VungTam, ma_dia_ban: &str, dung: &mut watch::Receiver<bool>) -> KqB<(i32, String)> {
    let python = std::env::var("BANIN_VIEC_PYTHON")
        .ok()
        .filter(|p| !p.is_empty())
        .unwrap_or_else(|| "python3".into());
    let script = goc_du_an.join("scripts").join("2_gcn_tracker.py");
    // lenh_rust.nhi_phan('buoc-2'): bật trong BANIN_LENH_RUST và BANIN_LENH_RUST_TEP trỏ tới file; bật mà thiếu file thì
    // một dòng cảnh báo rồi chạy Python. Lệnh trong NHUONG nên qua lớp bọc scripts/lenh_rust.py.
    let bat = std::env::var("BANIN_LENH_RUST")
        .unwrap_or_default()
        .replace(',', " ")
        .split_whitespace()
        .any(|x| x == "buoc-2");
    let nhi_phan = if bat {
        let tep = std::env::var("BANIN_LENH_RUST_TEP").unwrap_or_default();
        if Path::new(&tep).is_file() {
            Some(tep)
        } else {
            eprintln!("lam-viec: BANIN_LENH_RUST bật buoc-2 nhưng BANIN_LENH_RUST_TEP không trỏ tới file nào — chạy bản Python");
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
            .arg("buoc-2")
            .arg(&script);
    } else {
        lenh.arg(&script);
    }
    lenh.arg("--input")
        .arg(&vung.nguon)
        .current_dir(goc_du_an)
        .env("GTDD_DATA_ROOT", &vung.goc)
        .env("GTDD_DIA_BAN", ma_dia_ban)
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
        // quá hạn: wait_with_output bị hủy, kill_on_drop giết tiến trình con; nhật ký đã in không lấy lại được như
        // TimeoutExpired của bản Python (e.stdout) — câu quá hạn vẫn đủ, phần nhật ký trước đó mất (ghi ở caveat PR)
        Err(_) => Ok((124, format!("\n✗ Bước 2 chạy quá {} phút — đã dừng.", HAN_SCRIPT / 60))),
        Ok(Err(_)) => Err(Hong::Chung),
    }
}

// ------------------------------------------------------------------------------------------------------------ đọc sổ sau khi chạy
/// Ô xlsx → O như openpyxl đọc (data_only theo `nho` ở nơi đọc): số nguyên / thực, bool, ngày giờ, lỗi, công thức.
fn o_tu(g: &GiaTri) -> O {
    match g {
        GiaTri::Rong => O::Trong,
        GiaTri::Chu(s) => O::Chu(s.clone()),
        GiaTri::Nguyen(n) => i64::try_from(*n).map_or_else(|_| O::Thuc(*n as f64), O::Nguyen),
        GiaTri::Thuc(x) => O::Thuc(*x),
        GiaTri::Dung(b) => O::Bool(*b),
        GiaTri::Luc(Luc::Ngay(n)) => O::Ngay(format!("{}T00:00:00", n.iso())),
        GiaTri::Luc(Luc::NgayGio(n)) => O::Ngay(format!("{}T{}", n.ngay.iso(), n.gio)),
        GiaTri::Luc(Luc::Gio(g)) => O::Gio(g.to_string()),
        GiaTri::Luc(Luc::Khoang(us)) => O::Chu(us.to_string()),
        GiaTri::Loi(s) | GiaTri::CongThuc(s) => O::Chu(s.clone()),
        GiaTri::DoiTuong => O::Trong,
    }
}

/// buoc_2.doc_xung_dot: sheet "Xung đột nguồn" → JSON {tong, khong_con_trong_nguon, cot, dong} (200 dòng đầu).
fn doc_xung_dot(so: &Path) -> KqB<Value> {
    let mut kq = json!({
        "tong": 0,
        "khong_con_trong_nguon": 0,
        "cot": CONFLICT_COLUMNS,
        "dong": [],
    });
    let byte = std::fs::read(so).map_err(|_| Hong::Chung)?;
    let mut wb = So::mo(byte).map_err(|_| Hong::Chung)?;
    let Some(i) = wb.vi_tri(CONFLICT_SHEET) else {
        return Ok(kq);
    };
    // iter_rows(min_row=2, max_col=5, values_only=True), data_only=False
    let cac_dong = wb.dong_ro(i, 2, false).map_err(|_| Hong::Chung)?;
    let (mut tong, mut khong_con, mut dong) = (0usize, 0usize, Vec::new());
    for d in &cac_dong {
        let o: Vec<O> = (0..CONFLICT_COLUMNS.len()).map(|c| d.get(c).map_or(O::Trong, o_tu)).collect();
        if o.iter().all(|v| v.trong_hoac_rong()) {
            continue;
        }
        tong += 1;
        khong_con += usize::from(o.get(1).is_some_and(|v| *v == O::Chu("(dòng)".into())));
        if dong.len() < SO_XUNG_DOT_GIU {
            dong.push(
                o.iter()
                    .map(|v| if matches!(v, O::Trong) { String::new() } else { v.str_py() })
                    .collect::<Vec<_>>(),
            );
        }
    }
    kq["tong"] = json!(tong);
    kq["khong_con_trong_nguon"] = json!(khong_con);
    kq["dong"] = json!(dong);
    Ok(kq)
}

/// tracker_io.load(sheet) trên file sổ: dòng dict đủ ALL_COLUMNS (trừ Kiểm tra tính lại — áp sổ không dùng), giá trị
/// chuan_so; dòng trống bỏ qua; tiêu đề _s, trùng tiêu đề thì cột sau thắng như dict(zip(hdr, r)).
fn doc_tab(wb: &mut So, tab: &str) -> KqB<Vec<Dong>> {
    let Some(i) = wb.vi_tri(tab) else {
        return Ok(Vec::new());
    };
    // dong_nhanh(wb, ws) hoặc iter_rows(values_only=True), data_only=True
    let rows = match wb.dong_nhanh(i).map_err(|_| Hong::Chung)? {
        Some(rows) => rows,
        None => wb.dong_ro(i, 1, true).map_err(|_| Hong::Chung)?,
    };
    let Some((dau, than)) = rows.split_first() else {
        return Ok(Vec::new());
    };
    let hdr: Vec<String> = dau.iter().map(|h| s_o(&o_tu(h))).collect();
    let mut ra = Vec::new();
    for r in than {
        let o: Vec<O> = r.iter().map(o_tu).collect();
        if o.iter().all(|v| v.trong_hoac_rong()) {
            continue;
        }
        let mut theo_tieu_de: HashMap<&str, &O> = HashMap::new();
        for (h, v) in hdr.iter().zip(&o) {
            theo_tieu_de.insert(h.as_str(), v);
        }
        let dong: Dong = ALL_COLUMNS
            .iter()
            .filter(|c| **c != CHECK_COLUMN)
            .map(|c| (c.to_string(), theo_tieu_de.get(c).map_or_else(String::new, |v| chuan_so(v))))
            .collect();
        ra.push(dong);
    }
    Ok(ra)
}

/// Phần áp của một tab đã chuẩn bị từ file: doi {mã: (dòng lúc dựng, {cột COT_DIEN: giá trị mới})} + moi (dòng thêm mới).
pub(super) struct ApTab {
    tab: String,
    doi: Vec<DongDoi>,
    moi: Vec<Dong>,
}

/// theo_doi.ap_tu_file phần đọc file + so với bản lúc dựng (chi_cot=COT_DIEN); phần ghi CSDL ở giao dịch cuối.
pub(super) fn chuan_bi_ap(so: &Path, truoc: &HashMap<(String, String), Dong>, chi_cot: Option<&[&str]>) -> KqB<Vec<ApTab>> {
    let byte = std::fs::read(so).map_err(|_| Hong::Chung)?;
    let mut wb = So::mo(byte).map_err(|_| Hong::Chung)?;
    let cot_so: Vec<&str> = cot_gia_tri()
        .into_iter()
        .filter(|c| chi_cot.is_none_or(|ds| ds.contains(c)))
        .collect();
    let mut ra = Vec::new();
    for tab in CAC_SHEET_THUA {
        if wb.vi_tri(tab).is_none() {
            continue;
        }
        let (mut doi, mut moi) = (Vec::new(), Vec::new());
        for d in doc_tab(&mut wb, tab)? {
            let khoa = s_chu(lay(&d, KHOA));
            match truoc.get(&(tab.to_string(), khoa.clone())) {
                None => {
                    if !khoa.is_empty() {
                        moi.push(d);
                    }
                }
                Some(cu) => {
                    let khac: Vec<(String, String)> = cot_so
                        .iter()
                        .filter(|c| s_chu(lay(&d, c)) != lay(cu, c))
                        .map(|c| (c.to_string(), s_chu(lay(&d, c))))
                        .collect();
                    if !khac.is_empty() {
                        doi.push((khoa, cu.clone(), khac));
                    }
                }
            }
        }
        ra.push(ApTab {
            tab: tab.to_string(),
            doi,
            moi,
        });
    }
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ giao dịch cuối
#[derive(Default)]
pub(super) struct KetQuaAp {
    pub(super) sua: usize,
    pub(super) them: usize,
    pub(super) giu_cua_nguoi_khac: usize,
}

/// theo_doi._ap_tab: ghi phần đã đổi của một tab (ô người khác vừa sửa giữ của họ), thêm thửa mới nối cuối tab.
pub(super) async fn ap_tab(kn: &mut PgConnection, dia_ban_id: i64, ap: &ApTab, kq: &mut KetQuaAp) -> Result<(), sqlx::Error> {
    let cac_khoa: Vec<&str> = ap.doi.iter().map(|x| x.0.as_str()).collect();
    let doi_theo_khoa: HashMap<&str, &DongDoi> = ap.doi.iter().map(|x| (x.0.as_str(), x)).collect();
    for dau in (0..cac_khoa.len()).step_by(LO_KHOA) {
        let lo: Vec<String> = cac_khoa[dau..(dau + LO_KHOA).min(cac_khoa.len())]
            .iter()
            .map(|s| s.to_string())
            .collect();
        let cac = sqlx::query(
            "SELECT id, ma_to_thua, gia_tri FROM theo_doi_thua
              WHERE dia_ban_id = $1 AND tab = $2 AND ma_to_thua = ANY($3) FOR UPDATE",
        )
        .bind(dia_ban_id)
        .bind(&ap.tab)
        .bind(&lo)
        .fetch_all(&mut *kn)
        .await?;
        for bg in &cac {
            let id: i64 = bg.try_get("id")?;
            let ma: String = bg.try_get("ma_to_thua")?;
            let gia_tri: Value = bg.try_get("gia_tri")?;
            let Some((_, cu, khac)) = doi_theo_khoa.get(ma.as_str()).copied() else {
                continue;
            };
            let hien_tai = |c: &str| gia_tri.get(c).and_then(Value::as_str).unwrap_or("");
            let ghi: Vec<(String, String)> = khac.iter().filter(|(c, _)| hien_tai(c) == lay(cu, c)).cloned().collect();
            kq.giu_cua_nguoi_khac += khac
                .iter()
                .filter(|(c, v)| !ghi.iter().any(|x| &x.0 == c) && hien_tai(c) != v)
                .count();
            if ghi.is_empty() {
                continue;
            }
            // gia_tri_sau(bg, ghi) = _tu_dong({**gia_tri, **ghi})
            let mut dong: Dong = cot_gia_tri().iter().map(|c| (c.to_string(), hien_tai(c).to_string())).collect();
            for (c, v) in &ghi {
                if let Some(o) = dong.iter_mut().find(|x| &x.0 == c) {
                    o.1 = v.clone();
                }
            }
            let Some((gia_tri_moi, khoa_tim, da_nop_gcn, da_nop_don)) = tu_dong(&dong) else {
                return Err(sqlx::Error::Io(std::io::Error::other("tính khóa tìm sổ nhường")));
            };
            sqlx::query(
                "UPDATE theo_doi_thua SET gia_tri = $2, khoa_tim = $3, da_nop_gcn = $4, da_nop_don = $5,
                        phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
            )
            .bind(id)
            .bind(Value::Object(gia_tri_moi))
            .bind(khoa_tim)
            .bind(da_nop_gcn)
            .bind(da_nop_don)
            .execute(&mut *kn)
            .await?;
            kq.sua += 1;
        }
    }
    let mut moi: Vec<&Dong> = ap.moi.iter().collect();
    if !moi.is_empty() {
        // thửa lượt chạy khác vừa thêm vào sổ: đã có thì thôi, không thêm lần hai
        let khoa_moi: Vec<String> = moi.iter().map(|d| s_chu(lay(d, KHOA))).collect();
        let mut da_co: HashSet<String> = HashSet::new();
        for dau in (0..khoa_moi.len()).step_by(LO_KHOA) {
            let lo = &khoa_moi[dau..(dau + LO_KHOA).min(khoa_moi.len())];
            let cac: Vec<String> =
                sqlx::query_scalar("SELECT ma_to_thua FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2 AND ma_to_thua = ANY($3)")
                    .bind(dia_ban_id)
                    .bind(&ap.tab)
                    .bind(lo)
                    .fetch_all(&mut *kn)
                    .await?;
            da_co.extend(cac);
        }
        moi.retain(|d| !da_co.contains(&s_chu(lay(d, KHOA))));
    }
    if !moi.is_empty() {
        let cuoi: i32 = sqlx::query_scalar("SELECT coalesce(max(thu_tu), -1) FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2")
            .bind(dia_ban_id)
            .bind(&ap.tab)
            .fetch_one(&mut *kn)
            .await?;
        let mut thu_tu = cuoi;
        for nhom in moi.chunks(500) {
            let mut qb = sqlx::QueryBuilder::new(
                "INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri, khoa_tim, da_nop_gcn, da_nop_don) ",
            );
            let mut loi_tu_dong = false;
            qb.push_values(nhom, |mut b, d| {
                thu_tu += 1;
                let (gia_tri, khoa_tim, da_nop_gcn, da_nop_don) = match tu_dong(d) {
                    Some(x) => x,
                    None => {
                        loi_tu_dong = true;
                        (serde_json::Map::new(), String::new(), false, false)
                    }
                };
                b.push_bind(dia_ban_id)
                    .push_bind(&ap.tab)
                    .push_bind(s_chu(lay(d, KHOA)))
                    .push_bind(thu_tu)
                    .push_bind(Value::Object(gia_tri))
                    .push_bind(khoa_tim)
                    .push_bind(da_nop_gcn)
                    .push_bind(da_nop_don);
            });
            if loi_tu_dong {
                return Err(sqlx::Error::Io(std::io::Error::other("tính khóa tìm sổ nhường")));
            }
            qb.build().execute(&mut *kn).await?;
            kq.them += nhom.len();
        }
    }
    Ok(())
}

/// lich_su.dat_viec / dat(bo_them=…): biến phiên banin.* cho trigger lịch sử + nhật ký, trong giao dịch.
pub(super) async fn dat_lich_su(kn: &mut PgConnection, v: &ViecDoc, luot: &str, bo_them: bool) -> Result<(), sqlx::Error> {
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', $1, true), set_config('banin.email', $2, true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                set_config('banin.luot', $3, true), set_config('banin.bo_them', $4, true)",
    )
    .bind(v.nguoi_xep.map_or_else(String::new, |id| id.to_string()))
    .bind(v.email_xep.clone().unwrap_or_default())
    .bind(luot)
    .bind(if bo_them { "1" } else { "" })
    .execute(&mut *kn)
    .await?;
    Ok(())
}

/// uuid4().hex của lich_su.dat.
pub(super) fn luot_moi() -> String {
    let mut b = [0u8; 16];
    if getrandom::fill(&mut b).is_err() {
        let n = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map_or(0, |d| d.as_nanos());
        b[..16].copy_from_slice(&n.to_le_bytes());
    }
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    b.iter().map(|x| format!("{x:02x}")).collect()
}

enum KetThuc {
    Xong,
    MatViec,
    /// Lỗi trước commit: giao dịch bỏ, báo lỗi việc như lỗi không lường của bản Python.
    Chung,
    /// Commit hỏng: không biết đã ghi hay chưa — không báo lỗi đè.
    Hong(String),
}

/// Giao dịch cuối của buoc_2.lam: khóa ghi sổ → ngữ cảnh lịch sử → áp sổ → nhật ký / sự kiện khi có đổi → báo xong.
/// Mất việc ở bước báo xong (viec._dang_giu ném LoiApi) thì bỏ cả giao dịch như bản Python.
async fn giao_dich_cuoi(
    kn: &mut PgConnection,
    v: &DaNhan,
    cb: &ChuanBi,
    cac_ap: &[ApTab],
    so_moi: bool,
    xung_dot: &Value,
    log_sach: &str,
) -> KetThuc {
    let mut gd = match kn.begin().await {
        Ok(gd) => gd,
        Err(_) => return KetThuc::Chung,
    };
    let lam = async {
        // theo_doi.khoa_ghi_so
        sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
            .bind(KHOA_GHI_SO)
            .bind(i32::try_from(cb.v.dia_ban_id.rem_euclid(2_000_000_000)).unwrap_or(0))
            .execute(&mut *gd)
            .await?;
        let luot = luot_moi();
        dat_lich_su(&mut gd, &cb.v, &luot, true).await?;
        let mut kq = KetQuaAp::default();
        for ap in cac_ap {
            ap_tab(&mut gd, cb.v.dia_ban_id, ap, &mut kq).await?;
        }
        dat_lich_su(&mut gd, &cb.v, &luot, false).await?;
        let tom_tat = json!({
            "sua": kq.sua, "them": kq.them, "giu_cua_nguoi_khac": kq.giu_cua_nguoi_khac,
            "buoc_2": cb.v.dot, "so_moi": so_moi,
            "xung_dot": xung_dot.get("tong").cloned().unwrap_or(json!(0)),
        });
        if kq.sua > 0 || kq.them > 0 {
            // nhat_ky.ghi(phien, None, 'cap_nhat', 'theo_doi', dia_ban_id, sau=tom_tat, dia_ban_id=dia_ban_id)
            sqlx::query(
                "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
                 VALUES (NULL, NULL, $1, 'cap_nhat', 'theo_doi', $2, 'null'::jsonb, $3)",
            )
            .bind(cb.v.dia_ban_id)
            .bind(cb.v.dia_ban_id.to_string())
            .bind(&tom_tat)
            .execute(&mut *gd)
            .await?;
            // dong_bo.phat(phien, 'sua', 'theo_doi', dia_ban_id, dia_ban_id, tom_tat)
            sqlx::query("SELECT pg_advisory_xact_lock($1)")
                .bind(KHOA_SU_KIEN)
                .execute(&mut *gd)
                .await?;
            sqlx::query(
                "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
                 VALUES ($1, 'sua', 'theo_doi', $2, $3)",
            )
            .bind(cb.v.dia_ban_id)
            .bind(cb.v.dia_ban_id.to_string())
            .bind(&tom_tat)
            .execute(&mut *gd)
            .await?;
        }
        let ket_qua = json!({
            "so_theo_doi": {
                "sua": kq.sua, "them": kq.them, "giu_cua_nguoi_khac": kq.giu_cua_nguoi_khac, "so_moi": so_moi,
            },
            "xung_dot": xung_dot,
            "nhat_ky": log_sach,
        });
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

/// Giao dịch báo lỗi việc (viec.bao_loi không thử lại) như cuối buoc_2.lam; lỗi CSDL ở đây bản Python không bắt → Hong.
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

/// Vùng tạm riêng của việc (tempfile.TemporaryDirectory(prefix='banin_buoc2_')): xóa khi xong, kể cả khi lỗi / dừng.
pub(super) struct VungXoa(pub(super) PathBuf);

impl Drop for VungXoa {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

pub(super) fn vung_tam_moi(tien_to: &str) -> KqB<VungXoa> {
    let mut b = [0u8; 6];
    let _ = getrandom::fill(&mut b);
    let hau: String = b.iter().map(|x| format!("{x:02x}")).collect();
    let goc = std::env::temp_dir().join(format!("{tien_to}_{}_{hau}", std::process::id()));
    std::fs::create_dir_all(&goc).map_err(|_| Hong::Chung)?;
    Ok(VungXoa(goc))
}

/// Thân việc `buoc_2` (buoc_2.lam) cho vòng nhận việc bản Rust.
pub(super) async fn lam(kn: &mut PgConnection, v: &DaNhan, dung: &mut watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc_kho) = super::lam_viec::goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    let goc_du_an = match std::env::current_dir() {
        Ok(d) if d.join("scripts").join("2_gcn_tracker.py").is_file() => d,
        _ => return Ok(KqThan::GiaoPython("không thấy scripts/2_gcn_tracker.py ở thư mục đang chạy".into())),
    };
    match lam_trong(kn, v, dung, &goc_kho, &goc_du_an).await {
        Ok(kq) => Ok(kq),
        Err(LamHong::Thoat(t)) => Err(t),
        Err(LamHong::Hong(Hong::Giao(vi))) => Ok(KqThan::GiaoPython(vi)),
        Err(LamHong::Hong(Hong::Dung)) => Ok(KqThan::Dung),
        Err(LamHong::Hong(Hong::KhongChay(cau, log))) => bao_loi(kn, v, &cau, &log).await,
        Err(LamHong::Hong(Hong::Chung)) => {
            eprintln!("lam-viec: lỗi khi làm việc buoc_2 {}", v.id);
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
    let Some(cb) = doc_chuan_bi(kn, v, goc_kho).await? else {
        return Ok(KqThan::MatViec);
    };
    let vung_xoa = vung_tam_moi("banin_buoc2")?;
    let goc = vung_xoa.0.clone();
    let (cb, vung) = tokio::task::spawn_blocking(move || dung_vung_tam(cb, goc))
        .await
        .map_err(|_| Hong::Chung)??;
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    let (ma, log) = chay_buoc_2(goc_du_an, &vung, &cb.v.ma, dung).await?;
    let goc_chu = vung.goc.to_string_lossy();
    let log_sach: String = {
        let sach = log.replace(goc_chu.as_ref(), "");
        let n = sach.chars().count();
        sach.chars().skip(n.saturating_sub(6000)).collect()
    };
    if ma != 0 {
        return Err(Hong::KhongChay(cau_loi_buoc(&log, &vung.goc, "Bước 2"), log_sach).into());
    }
    if !vung.so.is_file() {
        return Err(Hong::KhongChay(
            "Bước 2 chạy xong nhưng không thấy sổ theo dõi — báo quản trị viên xem nhật ký của việc.".into(),
            log_sach,
        )
        .into());
    }
    let so_duong = vung.so.clone();
    let truoc = vung.truoc.clone().unwrap_or_default();
    let so_moi = vung.truoc.is_none();
    let (xung_dot, cac_ap) = tokio::task::spawn_blocking(move || {
        let xung_dot = doc_xung_dot(&so_duong)?;
        let cac_ap = chuan_bi_ap(&so_duong, &truoc, Some(&COT_DIEN))?;
        Ok::<_, Hong>((xung_dot, cac_ap))
    })
    .await
    .map_err(|_| Hong::Chung)??;
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    match giao_dich_cuoi(kn, v, &cb, &cac_ap, so_moi, &xung_dot, &log_sach).await {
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
    fn cau_loi_buoc_2() {
        let goc = Path::new("/tmp/banin_buoc2_x");
        assert_eq!(
            cau_loi_buoc("BƯỚC 2\n✗ Nguồn thiếu cột ['Diện tích'] (/tmp/banin_buoc2_x)", goc, "Bước 2"),
            "Nguồn thiếu cột ['Diện tích'] ()"
        );
        assert_eq!(
            cau_loi_buoc("không có dòng lỗi", goc, "Bước 2"),
            "Bước 2 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc."
        );
        // dòng ✗ cuối cùng thắng
        assert_eq!(cau_loi_buoc("✗ một\n✗ hai", goc, "Bước 2"), "hai");
    }

    #[test]
    fn tu_dong_giu_o_co_gia_tri() {
        let dong: Dong = cot_gia_tri()
            .iter()
            .map(|c| {
                (
                    c.to_string(),
                    match *c {
                        KHOA => "12_34".to_string(),
                        "Thông tin chủ" => " Nguyễn Văn Giả ".to_string(),
                        "Đã thu GCN" => "Đã thu GCN".to_string(),
                        _ => String::new(),
                    },
                )
            })
            .collect();
        let (gia_tri, khoa_tim, da_nop_gcn, da_nop_don) = tu_dong(&dong).unwrap();
        assert_eq!(gia_tri.get("Thông tin chủ").unwrap(), "Nguyễn Văn Giả");
        assert!(!gia_tri.contains_key("Ghi chú"));
        assert!(khoa_tim.contains("12_34") && da_nop_gcn && !da_nop_don);
    }
}
