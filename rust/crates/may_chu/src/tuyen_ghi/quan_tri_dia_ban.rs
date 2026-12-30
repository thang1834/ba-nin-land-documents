//! routers/quan_tri_dia_ban.py — tuyến ghi của trang Quản trị địa bàn (trừ POST /cat ở dia_ban.rs): tỉnh, kiểm tên / tạo xã, hộp Sửa xã,
//! bảng thôn, bảng tờ, bảng quy đổi tờ. Chỉ quản trị viên; không Idempotency-Key, không khóa lạc quan (bản Python khóa dòng địa bàn).
//!
//! Cách ghi như bản Python ("vùng tạm"): dựng dia_ban.json + thon.json của địa bàn từ CSDL vào một thư mục tạm, sửa bằng chính các hàm
//! của bản trên máy (crates/cau_hinh — config.luu_*; crates/loi::ui_core::quan_tri_dia_ban — core.quan_tri_dia_ban) rồi đưa hai file về
//! CSDL (quan_tri.ap_dia_ban: nhật ký + sự kiện từng bản ghi đổi, thôn không còn trong file thì xóa).

use std::path::{Path, PathBuf};

use cau_hinh::json::{self as cj, J, Tu};
use cau_hinh::khai_bao as kb;
use hyper::StatusCode;
use loi::chu::{chuan_hoa_ten, chuan_tdp, nfc, ten_don_vi};
use loi::ma::loi_ma_xa;
use loi::py;
use loi::quy_doi::{Bang, Muc};
use loi::ui_core::quan_tri_dia_ban::{self as qt, CAP_TINH, CAU_TEN_SAI, DiaChi, DongThon};
use regex::Regex;
use serde::Serialize;
use serde_json::Value;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{CHU_TU_DO, Co, Than, mau};
use super::{Ghi, NhatKy, TraLoi, tra};
use crate::bang_py::{ADDRESS_2_LEVEL, SHEET_CONVERSION, STANDARD_PROVINCE_NAME};
use crate::csdl::thoat_like;
use crate::json_py::J as Jp;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio;

/// config._TEN_KHONG_DIA_BAN
const TEN_KHONG_DIA_BAN: [&str; 2] = ["templates", "chuan"];
const CAU_KHONG_CO: &str = "Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.";

fn sai(cau: &str, truong: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// _sai(…, loi_dong=…): thân giữ thứ tự khóa loi, ma, truong, loi_dong; chưa ghi gì nên rollback.
fn sai_dong(loi: &[String], truong: &str) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Than<'a> {
        loi: String,
        ma: &'a str,
        truong: &'a str,
        loi_dong: &'a [String],
    }
    let than = Than {
        loi: loi.join("; "),
        ma: "du_lieu_sai",
        truong,
        loi_dong: loi,
    };
    Ok(TraLoi {
        huy: true,
        ..tra(StatusCode::UNPROCESSABLE_ENTITY, &than)?
    })
}

/// config._TEN_WINDOWS_CAM
fn ten_windows_cam(t: &str) -> bool {
    let t = t.to_uppercase();
    matches!(t.as_str(), "CON" | "PRN" | "AUX" | "NUL")
        || ((t.starts_with("COM") || t.starts_with("LPT")) && t.len() == 4 && matches!(t.as_bytes()[3], b'1'..=b'9'))
}

/// Lỗi của crates/cau_hinh: ValueError → câu cho người dùng; còn lại nhường.
fn cau_gia_tri<T>(kq: cau_hinh::Kq<T>) -> Kq<Result<T, String>> {
    match kq {
        Ok(v) => Ok(Ok(v)),
        Err(cau_hinh::Loi::GiaTri(c)) => Ok(Err(c)),
        Err(_) => Err(Loi::Nhuong("khai báo địa bàn: lỗi ngoài ValueError")),
    }
}

fn kq_ch<T>(kq: cau_hinh::Kq<T>) -> Kq<T> {
    kq.map_err(|_| Loi::Nhuong("khai báo địa bàn: lỗi ở vùng tạm"))
}

pub(crate) fn doc_j(s: &str) -> Kq<J> {
    cj::doc(s).map_err(|_| Loi::Nhuong("JSON của CSDL không đọc được"))
}

/// Cột cau_hinh dạng chữ → dict (`db.cau_hinh or {}`); NULL / giá trị rỗng → {}; kiểu khác → nhường.
pub(crate) fn cau_hinh_dict(ch: Option<&str>) -> Kq<Tu> {
    match ch.map(doc_j).transpose()? {
        Some(J::Tu(t)) => Ok(t),
        Some(v) if !v.co() => Ok(Tu::default()),
        None => Ok(Tu::default()),
        Some(_) => Err(Loi::Nhuong("cau_hinh không phải dict")),
    }
}

/// _dc: Địa chỉ 2 cấp — "dia_chi_2_cap" của cau_hinh (dict) → bảng có sẵn của chương trình (config.ADDRESS_2_LEVEL) → {}.
pub(crate) fn dia_chi_2_cap(ma: &str, cau_hinh: &Tu) -> Kq<Tu> {
    if let Some(J::Tu(t)) = cau_hinh.lay("dia_chi_2_cap") {
        return Ok(t.clone());
    }
    match ADDRESS_2_LEVEL.iter().find(|x| x.0 == ma) {
        Some(x) => match doc_j(x.1)? {
            J::Tu(t) => Ok(t),
            _ => Err(Loi::Nhuong("ADDRESS_2_LEVEL dạng lạ")),
        },
        None => Ok(Tu::default()),
    }
}

/// BD.quy_doi: "quy_doi_to" của cau_hinh (dict) → SHEET_CONVERSION[mã] → None.
pub(crate) fn quy_doi(ma: &str, cau_hinh: &Tu) -> Kq<Option<J>> {
    if let Some(v @ J::Tu(_)) = cau_hinh.lay("quy_doi_to") {
        return Ok(Some(v.clone()));
    }
    SHEET_CONVERSION.iter().find(|x| x.0 == ma).map(|x| doc_j(x.1)).transpose()
}

/// Bảng quy đổi → dạng `qt::nguon_to` tính, đúng phần `QT.nguon_to` đọc: danh sách `bang.get('xa_cu') or bang.get('mac_dinh')` (đặt
/// vào `xa_cu`), mục có `m.get('cong') or 0` khác 0 (mục số cộng 0 bỏ — không bao giờ khớp). Chỗ bản Python lỗi (danh sách không phải
/// list, mục không phải dict) hay đổi kiểu (`int('5')`, `int(True)`) → nhường.
pub(crate) fn bang_nguon_to(bang: Option<&J>) -> Kq<Option<Bang>> {
    let la = || Loi::Nhuong("bảng quy đổi tờ dạng lạ");
    let Some(bang) = bang.filter(|v| v.co()) else {
        return Ok(None);
    };
    let co = |k: &str| bang.lay(k).filter(|v| v.co());
    let cac = match co("xa_cu").or_else(|| co("mac_dinh")) {
        None => return Ok(Some(Bang::default())),
        Some(J::Ds(ds)) => ds,
        Some(_) => return Err(la()),
    };
    let mut xa_cu = Vec::new();
    for m in cac {
        if !matches!(m, J::Tu(_)) {
            return Err(la());
        }
        let so = |k: &str| match m.lay(k) {
            Some(J::Nguyen(n)) => Ok(*n),
            _ => Err(la()),
        };
        let cong = match m.lay("cong").filter(|v| v.co()) {
            None => continue,
            Some(_) => so("cong")?,
        };
        let ten = match m.lay("ten").filter(|v| v.co()) {
            None => String::new(),
            Some(J::Chu(s)) => s.clone(),
            Some(_) => return Err(la()),
        };
        xa_cu.push(Muc {
            ten,
            to_tu: so("to_tu")?,
            to_den: so("to_den")?,
            cong,
        });
    }
    Ok(Some(Bang { xa_cu, ..Bang::default() }))
}

// ------------------------------------------------------------------------------------------------------------ đọc CSDL
/// Một địa bàn đang ghi.
struct DiaBan {
    id: i64,
    ma: String,
    ten_tinh: String,
    ten_xa: String,
    ma_xa: Option<String>,
    /// cột cau_hinh (dict; NULL / JSON rỗng → {})
    cau_hinh: Tu,
}

macro_rules! cot_db {
    () => {
        "id, ma, ten_tinh, ten_xa, ma_xa, cau_hinh::text AS cau_hinh"
    };
}

impl DiaBan {
    fn doc(r: &PgRow) -> Kq<Self> {
        let ch: Option<String> = r.try_get("cau_hinh")?;
        Ok(Self {
            id: r.try_get("id")?,
            ma: r.try_get("ma")?,
            ten_tinh: r.try_get("ten_tinh")?,
            ten_xa: r.try_get("ten_xa")?,
            ma_xa: r.try_get("ma_xa")?,
            cau_hinh: cau_hinh_dict(ch.as_deref())?,
        })
    }

    fn tinh(&self) -> &str {
        self.ma.split('/').next().unwrap_or_default()
    }

    fn dc(&self) -> Kq<Tu> {
        dia_chi_2_cap(&self.ma, &self.cau_hinh)
    }

    fn quy_doi(&self) -> Kq<Option<J>> {
        quy_doi(&self.ma, &self.cau_hinh)
    }
}

/// _dia_ban: địa bàn theo mã (cắt trắng; kể cả đã cất); khoa = FOR UPDATE.
async fn dia_ban(g: &mut Ghi<'_>, ma: &str, khoa: bool) -> Kq<DiaBan> {
    let sql = if khoa {
        concat!("SELECT ", cot_db!(), " FROM dia_ban WHERE ma = $1 FOR UPDATE")
    } else {
        concat!("SELECT ", cot_db!(), " FROM dia_ban WHERE ma = $1")
    };
    match sqlx::query(sql).bind(py::cat(ma)).fetch_optional(&mut *g.kn).await? {
        Some(r) => DiaBan::doc(&r),
        None => Err(khong_co(CAU_KHONG_CO)),
    }
}

/// Một thôn trong CSDL.
struct Thon {
    ten: String,
    /// to_ban_do (JSON)
    to: J,
    /// thon_cu dạng dict {thôn cũ: [tờ]} theo thứ tự khai (cột là danh sách [{ten, to}])
    cu: Tu,
}

macro_rules! cot_thon {
    () => {
        "ten, to_ban_do::text AS to_ban_do, thon_cu::text AS thon_cu"
    };
}

impl Thon {
    fn doc(r: &PgRow) -> Kq<Self> {
        let to: Option<String> = r.try_get("to_ban_do")?;
        let cu: Option<String> = r.try_get("thon_cu")?;
        Ok(Self {
            ten: r.try_get("ten")?,
            to: to.as_deref().map(doc_j).transpose()?.unwrap_or_default(),
            cu: thon_cu_dict(cu.as_deref().map(doc_j).transpose()?.unwrap_or_default())?,
        })
    }

    /// `list(t.to_ban_do or [])` dạng chữ (config.chuan_to nhận str(v)).
    fn cac_to(&self) -> Kq<Vec<String>> {
        match &self.to {
            J::Rong => Ok(Vec::new()),
            J::Ds(ds) => ds
                .iter()
                .map(|v| match v {
                    J::Chu(s) => Ok(s.clone()),
                    J::Nguyen(n) => Ok(n.to_string()),
                    _ => Err(Loi::Nhuong("tờ của thôn dạng lạ")),
                })
                .collect(),
            _ => Err(Loi::Nhuong("tờ của thôn dạng lạ")),
        }
    }
}

/// ThonCuGiuThuTu.process_result_value
fn thon_cu_dict(v: J) -> Kq<Tu> {
    match v {
        J::Rong => Ok(Tu::default()),
        J::Tu(t) => Ok(t),
        J::Ds(ds) => {
            let mut ra = Tu::default();
            for x in ds {
                let (Some(J::Chu(ten)), Some(to)) = (x.lay("ten"), x.lay("to")) else {
                    return Err(Loi::Nhuong("thôn cũ dạng lạ"));
                };
                ra.dat(ten, to.clone());
            }
            Ok(ra)
        }
        _ => Err(Loi::Nhuong("thôn cũ dạng lạ")),
    }
}

async fn cac_thon(g: &mut Ghi<'_>, db_id: i64) -> Kq<Vec<Thon>> {
    sqlx::query(concat!(
        "SELECT ",
        cot_thon!(),
        " FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id"
    ))
    .bind(db_id)
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(Thon::doc)
    .collect()
}

/// _province_records: ({mã: (tên, cấp)} bản ghi riêng, mã các tỉnh đang có: tỉnh của các địa bàn (cả đã cất) rồi tỉnh có bản ghi riêng).
async fn ds_tinh(g: &mut Ghi<'_>) -> Kq<(Vec<(String, String, String)>, Vec<String>)> {
    let mut rieng = Vec::new();
    for r in sqlx::query("SELECT ma, ten, cap FROM tinh ORDER BY ma")
        .fetch_all(&mut *g.kn)
        .await?
    {
        rieng.push((r.try_get("ma")?, r.try_get("ten")?, r.try_get("cap")?));
    }
    let mut ma_tinh: Vec<String> = Vec::new();
    for ma in sqlx::query_scalar::<_, String>("SELECT ma FROM dia_ban ORDER BY ma")
        .fetch_all(&mut *g.kn)
        .await?
    {
        let t = ma.split('/').next().unwrap_or_default().to_string();
        if !ma_tinh.contains(&t) {
            ma_tinh.push(t);
        }
    }
    for (m, _, _) in &rieng {
        if !ma_tinh.contains(m) {
            ma_tinh.push(m.clone());
        }
    }
    Ok((rieng, ma_tinh))
}

/// _province_level: cấp tỉnh theo xã đầu tiên cùng tỉnh đã khai Địa chỉ 2 cấp (thoát ký tự đại diện của mã tỉnh, #1031).
async fn cap_tinh_khac(g: &mut Ghi<'_>, ma_tinh: &str) -> Kq<&'static str> {
    let ds: Vec<DiaBan> = sqlx::query(concat!("SELECT ", cot_db!(), " FROM dia_ban WHERE ma LIKE $1 ESCAPE '\\' ORDER BY ma"))
        .bind(format!("{}/%", thoat_like(ma_tinh)))
        .fetch_all(&mut *g.kn)
        .await?
        .iter()
        .map(DiaBan::doc)
        .collect::<Kq<_>>()?;
    for db in &ds {
        let cap = qt::cap_dau(&chu_hay_rong(db.dc()?.lay("tinh_moi"))?, &CAP_TINH);
        if !cap.is_empty() {
            return Ok(cap);
        }
    }
    Ok("")
}

/// Chữ của một khóa (None / thiếu → ''); kiểu khác → nhường.
fn chu_hay_rong(v: Option<&J>) -> Kq<String> {
    match v {
        None | Some(J::Rong) => Ok(String::new()),
        Some(J::Chu(s)) => Ok(s.clone()),
        Some(_) => Err(Loi::Nhuong("khai báo dạng lạ")),
    }
}

/// Danh sách chữ (None → None); phần tử khác chữ → nhường.
fn ds_chu(v: Option<&J>) -> Kq<Option<Vec<String>>> {
    match v {
        None | Some(J::Rong) => Ok(None),
        Some(J::Ds(ds)) => ds
            .iter()
            .map(|x| x.chu().map(str::to_string).ok_or(Loi::Nhuong("khai báo dạng lạ")))
            .collect::<Kq<_>>()
            .map(Some),
        Some(_) => Err(Loi::Nhuong("khai báo dạng lạ")),
    }
}

/// thon_doi của Địa chỉ 2 cấp → [(thôn cũ, [thôn mới])] (chuỗi → một thôn) cho `qt::cap_doi`. Giá trị không phải chữ / danh sách chữ
/// (cả null: `for m in None` của QT.cap_doi lỗi 500) → nhường.
pub(crate) fn thon_doi(dc: &Tu) -> Kq<Vec<(String, Vec<String>)>> {
    match dc.lay("thon_doi") {
        None | Some(J::Rong) => Ok(Vec::new()),
        Some(J::Tu(t)) => {
            t.0.iter()
                .map(|(k, v)| match v {
                    J::Chu(s) => Ok((k.clone(), vec![s.clone()])),
                    J::Ds(_) => Ok((k.clone(), ds_chu(Some(v))?.unwrap_or_default())),
                    _ => Err(Loi::Nhuong("thon_doi dạng lạ")),
                })
                .collect()
        }
        Some(v) if !v.co() => Ok(Vec::new()),
        Some(_) => Err(Loi::Nhuong("thon_doi dạng lạ")),
    }
}

// ------------------------------------------------------------------------------------------------------------ vùng tạm
/// Thư mục tạm của một lệnh ghi; bỏ khi xong (kể cả khi lỗi).
struct VungTam(PathBuf);

impl Drop for VungTam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Bộ đường dẫn của một địa bàn trong vùng tạm.
struct Tep {
    dia_ban: PathBuf,
    thon: PathBuf,
    ho_so: PathBuf,
}

impl VungTam {
    fn moi() -> Kq<Self> {
        let mut b = [0u8; 12];
        getrandom::fill(&mut b).map_err(|_| Loi::Nhuong("không lấy được số ngẫu nhiên"))?;
        let ten: String = b.iter().map(|x| format!("{x:02x}")).collect();
        let p = std::env::temp_dir().join(format!("banin_quan_tri_{ten}"));
        // chỉ chủ tiến trình đọc được (như tempfile.TemporaryDirectory: 0700); thư mục đã có → lỗi, không dùng chung với ai
        #[cfg(unix)]
        let tao = {
            use std::os::unix::fs::DirBuilderExt as _;
            let mut b = std::fs::DirBuilder::new();
            b.mode(0o700);
            b
        };
        #[cfg(not(unix))]
        let tao = std::fs::DirBuilder::new();
        tao.create(&p).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
        Ok(Self(p))
    }

    /// Dựng dia_ban.json + thon.json của địa bàn (thứ `i` trong lệnh) từ CSDL. "ten" / "ma_xa" theo cột của CSDL.
    async fn dung(&self, g: &mut Ghi<'_>, i: usize, db: &DiaBan) -> Kq<Tep> {
        let goc = self.0.join(i.to_string());
        let tep = Tep {
            dia_ban: goc.join("dia_ban.json"),
            thon: goc.join("thon.json"),
            ho_so: goc.join("ho_so"),
        };
        let mut ch = db.cau_hinh.clone();
        ch.dat("ten", J::from(vec![db.ten_tinh.as_str(), db.ten_xa.as_str()]));
        if let Some(m) = db.ma_xa.as_deref().filter(|m| !m.is_empty()) {
            ch.dat("ma_xa", m);
        }
        kq_ch(cau_hinh::tep::ghi_byte(&tep.dia_ban, cj::ghi(&J::Tu(ch), None, false).as_bytes()))?;
        let thon = cac_thon(g, db.id).await?;
        let mut d = Tu::default();
        d.dat("thon", J::Ds(thon.iter().map(|t| J::from(t.ten.as_str())).collect()));
        d.dat(
            "to_ban_do",
            Tu(thon.iter().filter(|t| t.to.co()).map(|t| (t.ten.clone(), t.to.clone())).collect()),
        );
        d.dat(
            "thon_cu",
            Tu(thon
                .iter()
                .filter(|t| !t.cu.0.is_empty())
                .map(|t| (t.ten.clone(), J::Tu(t.cu.clone())))
                .collect()),
        );
        kq_ch(cau_hinh::tep::ghi_byte(&tep.thon, cj::ghi(&J::Tu(d), None, false).as_bytes()))?;
        Ok(tep)
    }
}

/// _sync_workspace_to_db: dia_ban.json + thon.json của vùng tạm về CSDL (quan_tri.ap_dia_ban, xoa_thua=True).
async fn ve_csdl(g: &mut Ghi<'_>, db: &DiaBan, tep: &Tep) -> Kq<()> {
    let ch = match cau_hinh::tep::json(&tep.dia_ban) {
        Some(J::Tu(t)) => t,
        _ => return Err(Loi::Nhuong("dia_ban.json vùng tạm hỏng")),
    };
    let (ten_tinh, ten_xa) = match ch.lay("ten") {
        Some(J::Ds(ds)) if ds.len() == 2 && ds.iter().all(|x| x.chu().is_some_and(|s| !s.is_empty())) => (ds[0].str(), ds[1].str()),
        _ => (db.ten_tinh.clone(), db.ten_xa.clone()),
    };
    let ma_xa = match ch.lay("ma_xa") {
        None => String::new(),
        Some(v) if !v.co() => String::new(),
        Some(J::Chu(s)) => s.clone(),
        Some(J::Nguyen(n)) => n.to_string(),
        Some(_) => return Err(Loi::Nhuong("ma_xa dạng lạ")),
    };
    // re.fullmatch(r'\d{5}') nhận cả chữ số Unicode ('٠١٢٣٤'): năm ký tự có chữ ngoài ASCII → nhường
    if ma_xa.chars().count() == 5 && !ma_xa.is_ascii() {
        return Err(Loi::Nhuong("ma_xa có ký tự ngoài ASCII"));
    }
    let ma_xa = if ma_xa.len() == 5 && ma_xa.bytes().all(|b| b.is_ascii_digit()) {
        Some(ma_xa)
    } else {
        db.ma_xa.clone()
    };
    let to = kb::doc_to_thon(&tep.thon);
    let cu = kb::doc_thon_cu(&tep.thon);
    let thon: Vec<ThonMoi> = kb::doc_thon(&tep.thon)
        .into_iter()
        .enumerate()
        .map(|(i, t)| ThonMoi {
            to: to.iter().find(|x| x.0 == t).map(|x| x.1.clone()).unwrap_or_default(),
            cu: cu.iter().find(|x| x.0 == t).map(|x| x.1.clone()).unwrap_or_default(),
            thu_tu: i64::try_from(i).unwrap_or(i64::MAX),
            ten: t,
        })
        .collect();
    let gia_tri = GiaTriDiaBan {
        ma: &db.ma,
        ten_tinh: &ten_tinh,
        ten_xa: &ten_xa,
        ma_xa: ma_xa.as_deref(),
        cau_hinh: cj::ghi(&J::Tu(ch), None, false),
        cau_hinh_py: None,
    };
    ap_dia_ban(g, &gia_tri, &thon, true, true).await.map(|_| ())
}

/// Một dòng thôn ghi về CSDL.
pub(super) struct ThonMoi {
    pub ten: String,
    pub thu_tu: i64,
    pub to: Vec<String>,
    pub cu: Vec<(String, Vec<String>)>,
}

pub(super) struct GiaTriDiaBan<'a> {
    pub ma: &'a str,
    pub ten_tinh: &'a str,
    pub ten_xa: &'a str,
    pub ma_xa: Option<&'a str>,
    /// JSON của cau_hinh
    pub cau_hinh: String,
    /// cau_hinh như dict Python đọc từ thân (máy quản trị đẩy lên): có thì so với cột bằng `==` của Python (1 == True) thay vì JSONB.
    pub cau_hinh_py: Option<&'a crate::tuyen::ban_do::json::J>,
}

/// Kết quả của quan_tri.ap_dia_ban: id, 'them' / 'sua' / None của địa bàn, thôn thêm / sửa (thứ tự ds), thôn chỉ có trong CSDL (chưa xếp —
/// đã xóa khi xoa_thua).
pub(super) struct KqDiaBan {
    pub id: i64,
    pub viec: Option<&'static str>,
    pub them: Vec<String>,
    pub sua: Vec<String>,
    pub con: Vec<String>,
}

/// nhat_ky.anh(dia_ban, COT_DIA_BAN) — dựng ở CSDL (JSONB như cột).
macro_rules! anh_dia_ban {
    () => {
        "jsonb_build_object('ma', ma, 'ten_tinh', ten_tinh, 'ten_xa', ten_xa, 'ma_xa', ma_xa, 'cau_hinh', cau_hinh)::text"
    };
}

/// nhat_ky.anh(thon, COT_THON) — thon_cu là dict như ORM thấy.
macro_rules! anh_thon {
    () => {
        "jsonb_build_object('ten', ten, 'thu_tu', thu_tu, 'to_ban_do', to_ban_do, 'thon_cu',
            CASE WHEN jsonb_typeof(thon_cu) = 'array'
                 THEN (SELECT coalesce(jsonb_object_agg(x ->> 'ten', x -> 'to' ORDER BY n), '{}') FROM jsonb_array_elements(thon_cu)
                       WITH ORDINALITY AS a(x, n))
                 ELSE thon_cu END)::text"
    };
}

fn tho(s: String) -> Kq<Box<RawValue>> {
    RawValue::from_string(s).map_err(|_| Loi::Nhuong("JSON không đọc được"))
}

/// quan_tri.ap_dia_ban (+ _ghi): địa bàn rồi từng thôn — thêm / sửa khi khác; xoa_thua: thôn trong CSDL không có trong ds thì xóa.
/// `nguoi`: dòng nhật ký mang người đang làm (trang Quản trị); false = `ai=None` (máy quản trị đẩy lên — routers/nhap.dia_ban).
pub(super) async fn ap_dia_ban(g: &mut Ghi<'_>, gt: &GiaTriDiaBan<'_>, ds: &[ThonMoi], xoa_thua: bool, nguoi: bool) -> Kq<KqDiaBan> {
    let cu = sqlx::query(concat!(
        "SELECT id, ",
        anh_dia_ban!(),
        " AS anh, ten_tinh = $2 AND ten_xa = $3 AND ma_xa IS NOT DISTINCT FROM $4 AS giong_ten, cau_hinh IS NOT DISTINCT FROM $5::jsonb AS giong,
                cau_hinh::text AS ch FROM dia_ban WHERE ma = $1 FOR UPDATE"
    ))
    .bind(gt.ma)
    .bind(gt.ten_tinh)
    .bind(gt.ten_xa)
    .bind(gt.ma_xa)
    .bind(&gt.cau_hinh)
    .fetch_optional(&mut *g.kn)
    .await?;
    let (db_id, viec) = match cu {
        None => {
            let r = sqlx::query(concat!(
                "INSERT INTO dia_ban (ma, ten_tinh, ten_xa, ma_xa, cau_hinh) VALUES ($1, $2, $3, $4, $5::jsonb) RETURNING id, ",
                anh_dia_ban!(),
                " AS anh"
            ))
            .bind(gt.ma)
            .bind(gt.ten_tinh)
            .bind(gt.ten_xa)
            .bind(gt.ma_xa)
            .bind(&gt.cau_hinh)
            .fetch_one(&mut *g.kn)
            .await?;
            let (id, anh): (i64, String) = (r.try_get("id")?, r.try_get("anh")?);
            ghi_doi(g, "them", "dia_ban", id, id, None, tho(anh)?, nguoi).await?;
            (id, Some("them"))
        }
        Some(r) => {
            let id: i64 = r.try_get("id")?;
            let giong = r.try_get::<bool, _>("giong_ten")?
                && match gt.cau_hinh_py {
                    None => r.try_get::<bool, _>("giong")?,
                    Some(j) => match r.try_get::<Option<String>, _>("ch")? {
                        None => false,
                        Some(ch) => super::nhap::bang(&crate::tuyen::ban_do::json::doc(ch.as_bytes())?, j)?,
                    },
                };
            if giong {
                (id, None)
            } else {
                let truoc = tho(r.try_get("anh")?)?;
                let sau: String = sqlx::query_scalar(concat!(
                    "UPDATE dia_ban SET ten_tinh = $2, ten_xa = $3, ma_xa = $4, cau_hinh = $5::jsonb, phien_ban = phien_ban + 1, sua_luc = now()
                      WHERE id = $1 RETURNING ",
                    anh_dia_ban!()
                ))
                .bind(id)
                .bind(gt.ten_tinh)
                .bind(gt.ten_xa)
                .bind(gt.ma_xa)
                .bind(&gt.cau_hinh)
                .fetch_one(&mut *g.kn)
                .await?;
                ghi_doi(g, "sua", "dia_ban", id, id, Some(truoc), tho(sau)?, nguoi).await?;
                (id, Some("sua"))
            }
        }
    };
    let mut kq = KqDiaBan {
        id: db_id,
        viec,
        them: Vec::new(),
        sua: Vec::new(),
        con: Vec::new(),
    };
    // thôn đang có, theo thứ tự câu của bản Python (không ORDER BY — thứ tự xóa thôn thừa)
    let mut co: Vec<(String, i64)> = Vec::new();
    for r in sqlx::query("SELECT id, ten FROM thon WHERE dia_ban_id = $1 FOR UPDATE")
        .bind(db_id)
        .fetch_all(&mut *g.kn)
        .await?
    {
        let ten: String = r.try_get("ten")?;
        let id: i64 = r.try_get("id")?;
        match co.iter_mut().find(|x| x.0 == ten) {
            Some(x) => x.1 = id,
            None => co.push((ten, id)),
        }
    }
    for t in ds {
        let thu_tu = i32::try_from(t.thu_tu).map_err(|_| Loi::Nhuong("thu_tu tràn"))?;
        let to = serde_json::to_string(&t.to).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        #[derive(Serialize)]
        struct MucCu<'a> {
            ten: &'a str,
            to: &'a [String],
        }
        let cu_ds: Vec<MucCu> = t.cu.iter().map(|(k, v)| MucCu { ten: k, to: v }).collect();
        let cu_ds = serde_json::to_string(&cu_ds).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        match co.iter().position(|x| x.0 == t.ten) {
            None => {
                let r = sqlx::query(concat!(
                    "INSERT INTO thon (dia_ban_id, ten, thu_tu, to_ban_do, thon_cu) VALUES ($1, $2, $3, $4::jsonb, $5::jsonb) RETURNING id, ",
                    anh_thon!(),
                    " AS anh"
                ))
                .bind(db_id)
                .bind(&t.ten)
                .bind(thu_tu)
                .bind(&to)
                .bind(&cu_ds)
                .fetch_one(&mut *g.kn)
                .await?;
                ghi_doi(g, "them", "thon", r.try_get("id")?, db_id, None, tho(r.try_get("anh")?)?, nguoi).await?;
                kq.them.push(t.ten.clone());
            }
            Some(i) => {
                let (_, id) = co.remove(i);
                let r = sqlx::query(concat!(
                    "SELECT jsonb_typeof(thon_cu) = 'array' AS ds, thu_tu = $2 AND to_ban_do = $3::jsonb AND thon_cu = $4::jsonb AS giong, ",
                    anh_thon!(),
                    " AS anh FROM thon WHERE id = $1"
                ))
                .bind(id)
                .bind(thu_tu)
                .bind(&to)
                .bind(&cu_ds)
                .fetch_one(&mut *g.kn)
                .await?;
                if !r.try_get::<bool, _>("ds")? {
                    return Err(Loi::Nhuong("thôn cũ dạng object (CSDL chưa nâng cấp)"));
                }
                if r.try_get::<bool, _>("giong")? {
                    continue;
                }
                let truoc = tho(r.try_get("anh")?)?;
                let sau: String = sqlx::query_scalar(concat!(
                    "UPDATE thon SET ten = $2, thu_tu = $3, to_ban_do = $4::jsonb, thon_cu = $5::jsonb, dia_ban_id = $6,
                            phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1 RETURNING ",
                    anh_thon!()
                ))
                .bind(id)
                .bind(&t.ten)
                .bind(thu_tu)
                .bind(&to)
                .bind(&cu_ds)
                .bind(db_id)
                .fetch_one(&mut *g.kn)
                .await?;
                ghi_doi(g, "sua", "thon", id, db_id, Some(truoc), tho(sau)?, nguoi).await?;
                kq.sua.push(t.ten.clone());
            }
        }
    }
    kq.con = co.iter().map(|x| x.0.clone()).collect();
    if !xoa_thua {
        return Ok(kq);
    }
    for (_, id) in co {
        let truoc: String = sqlx::query_scalar(concat!("DELETE FROM thon WHERE id = $1 RETURNING ", anh_thon!()))
            .bind(id)
            .fetch_one(&mut *g.kn)
            .await?;
        if nguoi {
            g.nhat_ky(NhatKy {
                hanh_dong: "xoa",
                doi_tuong: "thon",
                doi_tuong_id: Some(id.to_string()),
                truoc: Some(tho(truoc)?),
                sau: None::<()>,
                dia_ban_id: Some(db_id),
            })
            .await?;
        } else {
            super::nhap_chung::nhat_ky_khong_nguoi(g, "xoa", "thon", Some(id.to_string()), Some(truoc), None, db_id).await?;
        }
        #[derive(Serialize)]
        struct Id {
            id: i64,
        }
        g.phat("xoa", "thon", id, db_id, &Id { id }).await?;
    }
    Ok(kq)
}

/// Nhật ký them / sua + sự kiện cùng tên (quan_tri._ghi).
#[allow(clippy::too_many_arguments)]
async fn ghi_doi(
    g: &mut Ghi<'_>,
    hd: &str,
    doi_tuong: &str,
    id: i64,
    db_id: i64,
    truoc: Option<Box<RawValue>>,
    sau: Box<RawValue>,
    nguoi: bool,
) -> Kq<()> {
    if nguoi {
        g.nhat_ky(NhatKy {
            hanh_dong: hd,
            doi_tuong,
            doi_tuong_id: Some(id.to_string()),
            truoc,
            sau: Some(&sau),
            dia_ban_id: Some(db_id),
        })
        .await?;
    } else {
        let truoc = truoc.map(|t| t.get().to_string());
        super::nhap_chung::nhat_ky_khong_nguoi(g, hd, doi_tuong, Some(id.to_string()), truoc, Some(sau.get().to_string()), db_id).await?;
    }
    g.phat(hd, doi_tuong, id, db_id, &sau).await
}

// ------------------------------------------------------------------------------------------------------------ Tỉnh / thành phố
/// _save_province: thêm / sửa bản ghi riêng của tỉnh; nhật ký khi đổi (không sự kiện).
async fn luu_tinh_csdl(g: &mut Ghi<'_>, ma: &str, ten: &str, cap: &str) -> Kq<()> {
    #[derive(Serialize, PartialEq)]
    struct TenCap {
        ten: String,
        cap: String,
    }
    let cu = sqlx::query("SELECT ten, cap FROM tinh WHERE ma = $1 FOR UPDATE")
        .bind(ma)
        .fetch_optional(&mut *g.kn)
        .await?;
    let truoc = cu
        .map(|r| -> Kq<TenCap> {
            Ok(TenCap {
                ten: r.try_get("ten")?,
                cap: r.try_get("cap")?,
            })
        })
        .transpose()?;
    sqlx::query(
        "INSERT INTO tinh (ma, ten, cap, sua_luc) VALUES ($1, $2, $3, now())
         ON CONFLICT (ma) DO UPDATE SET ten = excluded.ten, cap = excluded.cap, sua_luc = excluded.sua_luc",
    )
    .bind(ma)
    .bind(ten)
    .bind(cap)
    .execute(&mut *g.kn)
    .await?;
    let sau = TenCap {
        ten: ten.into(),
        cap: cap.into(),
    };
    if truoc.as_ref() != Some(&sau) {
        g.nhat_ky(NhatKy {
            hanh_dong: if truoc.is_some() { "sua" } else { "them" },
            doi_tuong: "tinh",
            doi_tuong_id: Some(ma.to_string()),
            truoc,
            sau: Some(sau),
            dia_ban_id: None,
        })
        .await?;
    }
    Ok(())
}

/// POST /api/v1/quan-tri-dia-ban/tinh {ten, cap} → {ma, ten, cap}
pub async fn them_tinh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ten = t.chu("ten", &super::than::CHU_TU_DO);
    let ten = t.mac_dinh("ten", ten, String::new());
    let cap = t.chu("cap", &super::than::CHU_TU_DO);
    let cap = t.mac_dinh("cap", cap, String::new());
    t.xong()?;
    let (ten, ok) = qt::ten_go(&ten);
    if !ok {
        return Err(sai(CAU_TEN_SAI, "ten"));
    }
    let (ten, cap) = (ten_don_vi(&ten), py::cat(&cap).to_string());
    if ten.is_empty() {
        return Err(sai("Gõ tên tỉnh / thành phố", "ten"));
    }
    if !CAP_TINH.contains(&cap.as_str()) {
        return Err(sai(&format!("Cấp phải là một trong: {}", CAP_TINH.join(", ")), "ten"));
    }
    let ma = chuan_hoa_ten(&ten);
    if ma.is_empty() {
        return Err(sai("Tên tỉnh / thành phố phải có chữ hoặc số", "ten"));
    }
    if TEN_KHONG_DIA_BAN.contains(&ma.as_str()) || ten_windows_cam(ma.split('.').next().unwrap_or_default()) {
        return Err(sai(
            &format!("Tên tỉnh \"{ten}\" trùng tên dành riêng của chương trình — đặt tên khác"),
            "ten",
        ));
    }
    if ds_tinh(g).await?.1.contains(&ma) {
        return Err(sai(&format!("Đã có tỉnh / thành phố \"{ten}\" trong danh sách"), "ten"));
    }
    luu_tinh_csdl(g, &ma, &ten, &cap).await?;
    #[derive(Serialize)]
    struct Ra {
        ma: String,
        ten: String,
        cap: String,
    }
    tra(StatusCode::OK, &Ra { ma, ten, cap })
}

/// config.ten_co_dau(db, root=vùng tạm): "ten" trong dia_ban.json (hai chữ khác trống) — luôn có vì vùng tạm ghi từ cột.
fn ten_trong_file(p: &Path) -> Kq<(String, String)> {
    match kb::doc_dia_ban(p).lay("ten") {
        Some(J::Ds(ds)) if ds.len() == 2 && ds.iter().all(|x| x.chu().is_some_and(|s| !py::cat(s).is_empty())) => {
            Ok((ds[0].str(), ds[1].str()))
        }
        _ => Err(Loi::Nhuong("tên địa bàn trống")),
    }
}

/// PUT /api/v1/quan-tri-dia-ban/tinh {tinh, ten, cap} → {ok, doi_ten, doi_cap}
pub async fn luu_tinh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let doc = |t: &mut Than, k: &'static str| {
        let v = t.chu(k, &super::than::CHU_TU_DO);
        t.mac_dinh(k, v, String::new())
    };
    let tinh = doc(&mut t, "tinh");
    let ten = doc(&mut t, "ten");
    let cap = doc(&mut t, "cap");
    t.xong()?;
    let (rieng, ma_tinh) = ds_tinh(g).await?;
    let tinh = py::cat(&tinh).to_string();
    if !ma_tinh.contains(&tinh) {
        return Err(sai(
            "Không có tỉnh / thành phố này trong danh sách — tải lại trang rồi chọn lại.",
            "tinh",
        ));
    }
    let (ten, ok) = qt::ten_go(&ten);
    if !ok {
        return Err(sai(CAU_TEN_SAI, "ten"));
    }
    let cap = py::cat(&cap).to_string();
    let cua: Vec<DiaBan> = sqlx::query(concat!(
        "SELECT ",
        cot_db!(),
        " FROM dia_ban WHERE ma LIKE $1 ESCAPE '\\' ORDER BY ma FOR UPDATE"
    ))
    .bind(format!("{}/%", thoat_like(&tinh)))
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(DiaBan::doc)
    .collect::<Kq<_>>()?;
    let vt = VungTam::moi()?;
    let mut tep = Vec::with_capacity(cua.len());
    for (i, d) in cua.iter().enumerate() {
        tep.push(vt.dung(g, i, d).await?);
    }
    // QT.doi_tinh
    let ten_moi = ten_don_vi(&ten);
    if ten_moi.is_empty() {
        return Err(sai("Tên tỉnh / thành phố không được để trống", "ten"));
    }
    if !cap.is_empty() && !CAP_TINH.contains(&cap.as_str()) {
        return Err(sai(&format!("Cấp phải là một trong: {}", CAP_TINH.join(", ")), "ten"));
    }
    let (mut doi_ten, mut doi_cap) = (Vec::new(), Vec::new());
    for (d, f) in cua.iter().zip(&tep) {
        let (tinh_cu, xa) = ten_trong_file(&f.dia_ban)?;
        if tinh_cu != ten_moi {
            if let Err(e) = cau_gia_tri(kb::luu_ten(&ten_moi, &xa, &f.dia_ban))? {
                return Err(sai(&e, "ten"));
            }
            doi_ten.push(d.ma.clone());
        }
        // config.dia_chi_2_cap(db, f): "dia_chi_2_cap" trong file (dict) → ADDRESS_2_LEVEL[db]
        let c = match kb::doc_dia_ban(&f.dia_ban).lay("dia_chi_2_cap") {
            Some(J::Tu(t)) => t.clone(),
            _ => DiaBan {
                cau_hinh: Tu::default(),
                ..clone_db(d)
            }
            .dc()?,
        };
        let tinh_moi = chu_hay_rong(c.lay("tinh_moi"))?;
        let cap_cu = qt::cap_dau(&tinh_moi, &CAP_TINH);
        let moi = format!("{} {ten_moi}", if cap.is_empty() { cap_cu } else { &cap });
        if !cap_cu.is_empty() && py::noi_tu(&nfc(&tinh_moi)) != moi {
            let mut ghi = Tu::default();
            for k in ["xa_moi", "xa_cu", "thon_doi"] {
                if let Some(v) = c.lay(k) {
                    ghi.dat(k, v.clone());
                }
            }
            ghi.dat("tinh_moi", moi.as_str());
            if let Err(e) = cau_gia_tri(kb::luu_dia_chi_2_cap(Some(&J::Tu(ghi)), &f.dia_ban))? {
                return Err(sai(&e, "ten"));
            }
            if !cap.is_empty() && cap != cap_cu {
                doi_cap.push(d.ma.clone());
            }
        }
    }
    for (d, f) in cua.iter().zip(&tep) {
        ve_csdl(g, d, f).await?;
    }
    drop(vt);
    let cap_rieng = rieng.iter().find(|x| x.0 == tinh).map(|x| x.2.clone()).unwrap_or_default();
    luu_tinh_csdl(g, &tinh, &ten_moi, if cap.is_empty() { &cap_rieng } else { &cap }).await?;
    #[derive(Serialize)]
    struct Ra {
        ok: bool,
        doi_ten: Vec<String>,
        doi_cap: Vec<String>,
    }
    tra(
        StatusCode::OK,
        &Ra {
            ok: true,
            doi_ten,
            doi_cap,
        },
    )
}

fn clone_db(d: &DiaBan) -> DiaBan {
    DiaBan {
        id: d.id,
        ma: d.ma.clone(),
        ten_tinh: d.ten_tinh.clone(),
        ten_xa: d.ten_xa.clone(),
        ma_xa: d.ma_xa.clone(),
        cau_hinh: d.cau_hinh.clone(),
    }
}

// ------------------------------------------------------------------------------------------------------------ Xã / phường
#[derive(Serialize)]
struct KiemTen {
    tinh: String,
    phuong: String,
    ma_xa: String,
    loi: Vec<String>,
    ma: String,
    du: bool,
    da_co: bool,
    ma_tinh: String,
    da_cat: bool,
}

/// Thân TenDiaBan {tinh_ma, phuong, ma_xa}.
fn than_ten(g: &Ghi<'_>) -> Kq<(String, String, String)> {
    let mut t = g.than()?;
    let mut doc = |k: &'static str| {
        let v = t.chu(k, &super::than::CHU_TU_DO);
        t.mac_dinh(k, v, String::new())
    };
    let kq = (doc("tinh_ma"), doc("phuong"), doc("ma_xa"));
    t.xong()?;
    Ok(kq)
}

/// _check_names
async fn kiem_ten(g: &mut Ghi<'_>, tinh_ma: &str, phuong: &str, ma_xa: &str) -> Kq<KiemTen> {
    let (rieng, ma_tinh) = ds_tinh(g).await?;
    let tinh_ma = py::cat(tinh_ma).to_string();
    let co_tinh = ma_tinh.contains(&tinh_ma);
    let tinh = if co_tinh {
        let rieng_ten = rieng.iter().find(|x| x.0 == tinh_ma).map(|x| x.1.clone()).unwrap_or_default();
        if rieng_ten.is_empty() {
            let xa_dau: Option<String> = sqlx::query_scalar("SELECT ten_tinh FROM dia_ban WHERE ma LIKE $1 ESCAPE '\\' ORDER BY ma LIMIT 1")
                .bind(format!("{}/%", thoat_like(&tinh_ma)))
                .fetch_optional(&mut *g.kn)
                .await?;
            xa_dau.unwrap_or_else(|| {
                STANDARD_PROVINCE_NAME
                    .iter()
                    .find(|x| x.0 == tinh_ma)
                    .map_or(tinh_ma.clone(), |x| x.1.to_string())
            })
        } else {
            rieng_ten
        }
    } else {
        String::new()
    };
    let (phuong, ok) = qt::ten_go(phuong);
    let ma_xa = py::cat(ma_xa).to_string();
    let mut loi = Vec::new();
    if !co_tinh && !tinh_ma.is_empty() {
        loi.push("Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.".to_string());
    }
    if !ok {
        loi.push(CAU_TEN_SAI.to_string());
    }
    if !ma_xa.is_empty() {
        let e = loi_ma_xa(&ma_xa);
        if !e.is_empty() {
            loi.push(e);
        }
    }
    let cp = chuan_hoa_ten(&phuong);
    if !cp.is_empty() && ten_windows_cam(cp.split('.').next().unwrap_or_default()) {
        loi.push(format!("Tên \"{phuong}\" trùng tên thiết bị của Windows — đặt tên khác."));
    }
    let du = loi.is_empty() && co_tinh && !cp.is_empty();
    let ma = format!("{tinh_ma}/{cp}");
    let co: Option<bool> = if du {
        sqlx::query_scalar("SELECT cat_luc IS NOT NULL FROM dia_ban WHERE ma = $1")
            .bind(&ma)
            .fetch_optional(&mut *g.kn)
            .await?
    } else {
        None
    };
    Ok(KiemTen {
        tinh,
        phuong,
        ma_xa,
        loi,
        ma,
        du,
        da_co: co.is_some(),
        ma_tinh: tinh_ma,
        da_cat: co == Some(true),
    })
}

/// POST /api/v1/quan-tri-dia-ban/kiem-ten {tinh_ma, phuong, ma_xa} (không ghi)
pub async fn kiem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let (tinh_ma, phuong, ma_xa) = than_ten(g)?;
    let k = kiem_ten(g, &tinh_ma, &phuong, &ma_xa).await?;
    let chu_thich = if !k.du {
        String::new()
    } else if k.da_cat {
        format!(
            "Địa bàn `{}` đã cất trên máy chủ — bấm Đưa lại để dùng tiếp (dữ liệu cũ còn nguyên).",
            k.ma
        )
    } else if k.da_co {
        format!("Đã có địa bàn `{}` trên máy chủ — chuyển sang địa bàn này.", k.ma)
    } else {
        format!(
            "Mã địa bàn sẽ tạo: `{}`. Tạo xong thì cấp quyền cho từng người ở mục Người dùng.",
            k.ma
        )
    };
    let nut = if k.da_cat {
        "Đưa lại"
    } else if k.da_co {
        "Chuyển sang"
    } else {
        "Tạo địa bàn"
    };
    #[derive(Serialize)]
    struct Ra {
        #[serde(flatten)]
        k: KiemTen,
        chu_thich: String,
        nut: &'static str,
        ghi_de: [(); 0],
    }
    tra(
        StatusCode::OK,
        &Ra {
            k,
            chu_thich,
            nut,
            ghi_de: [],
        },
    )
}

/// POST /api/v1/quan-tri-dia-ban/tao {tinh_ma, phuong, ma_xa} → {dia_ban, ghi_de}: tạo; đã có thì chỉ trả mã; đã cất thì đưa lại.
pub async fn tao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let (tinh_ma, phuong, ma_xa) = than_ten(g)?;
    let k = kiem_ten(g, &tinh_ma, &phuong, &ma_xa).await?;
    if !k.du {
        let cau = if k.loi.is_empty() {
            "Chọn tỉnh / thành phố và gõ tên phường / xã.".to_string()
        } else {
            k.loi.join("; ")
        };
        return Err(sai(&cau, "ten"));
    }
    if k.da_cat {
        dua_lai(g, &k.ma).await?;
    } else if !k.da_co {
        let ten = [k.tinh.clone(), ten_don_vi(&k.phuong)];
        let mut ch = Tu::default();
        ch.dat("ten", J::from(ten.to_vec()));
        if !k.ma_xa.is_empty() {
            ch.dat("ma_xa", k.ma_xa.as_str());
        }
        let gt = GiaTriDiaBan {
            ma: &k.ma,
            ten_tinh: &ten[0],
            ten_xa: &ten[1],
            ma_xa: Some(k.ma_xa.as_str()).filter(|m| !m.is_empty()),
            cau_hinh: cj::ghi(&J::Tu(ch), None, false),
            cau_hinh_py: None,
        };
        ap_dia_ban(g, &gt, &[], false, true).await?;
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        dia_ban: &'a str,
        ghi_de: [(); 0],
    }
    tra(
        StatusCode::OK,
        &Ra {
            dia_ban: &k.ma,
            ghi_de: [],
        },
    )
}

/// _set_archived(…, None): đưa lại địa bàn đã cất — nhật ký 'dua_lai' + sự kiện sửa địa bàn.
async fn dua_lai(g: &mut Ghi<'_>, ma: &str) -> Kq<()> {
    #[derive(Serialize)]
    struct CatLuc {
        cat_luc: Option<String>,
    }
    #[derive(Serialize)]
    struct SuKien {
        id: i64,
        ma: String,
        ten_tinh: String,
        ten_xa: String,
        ma_xa: Option<String>,
        phien_ban: i32,
        cat: bool,
    }
    let cu = sqlx::query(concat!(
        "SELECT id, phien_ban, ",
        sql_gio!("cat_luc"),
        " AS cat_luc FROM dia_ban WHERE ma = $1 FOR UPDATE"
    ))
    .bind(ma)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(cu) = cu else { return Err(khong_co(CAU_KHONG_CO)) };
    let id: i64 = cu.try_get("id")?;
    let truoc = CatLuc {
        cat_luc: crate::csdl::gio_hay_trong(&cu, "cat_luc")?,
    };
    let r =
        sqlx::query("UPDATE dia_ban SET cat_luc = NULL, phien_ban = $2 WHERE id = $1 RETURNING id, ma, ten_tinh, ten_xa, ma_xa, phien_ban")
            .bind(id)
            .bind(
                cu.try_get::<i32, _>("phien_ban")?
                    .checked_add(1)
                    .ok_or(Loi::Nhuong("phien_ban tràn"))?,
            )
            .fetch_one(&mut *g.kn)
            .await?;
    g.nhat_ky(NhatKy {
        hanh_dong: "dua_lai",
        doi_tuong: "dia_ban",
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(truoc),
        sau: Some(CatLuc { cat_luc: None }),
        dia_ban_id: Some(id),
    })
    .await?;
    let sk = SuKien {
        id,
        ma: r.try_get("ma")?,
        ten_tinh: r.try_get("ten_tinh")?,
        ten_xa: r.try_get("ten_xa")?,
        ma_xa: r.try_get("ma_xa")?,
        phien_ban: r.try_get("phien_ban")?,
        cat: false,
    };
    g.phat("sua", "dia_ban", id, id, &sk).await
}

/// DiaChi của loi từ Địa chỉ 2 cấp đang có.
fn dia_chi(dc: &Tu) -> Kq<DiaChi> {
    let chu = |k: &str| -> Kq<Option<String>> {
        match dc.lay(k) {
            None => Ok(None),
            v => chu_hay_rong(v).map(Some),
        }
    };
    let xa_cu = match dc.lay("xa_cu") {
        Some(v) if !v.co() => Some(Vec::new()), // `c.get('xa_cu') or []`
        v => ds_chu(v)?,
    };
    Ok(DiaChi {
        xa_moi: chu("xa_moi")?,
        tinh_moi: chu("tinh_moi")?,
        xa_cu,
    })
}

/// PUT /api/v1/quan-tri-dia-ban/xa {dia_ban, ten, ma_xa, cap_xa, xa_cu?} → {ok, dia_ban}
pub async fn sua_xa(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let doc = |t: &mut Than, k: &'static str| {
        let v = t.chu(k, &super::than::CHU_TU_DO);
        t.mac_dinh(k, v, String::new())
    };
    let ma_db = doc(&mut t, "dia_ban");
    let ten = doc(&mut t, "ten");
    let ma_xa = doc(&mut t, "ma_xa");
    let cap_xa = doc(&mut t, "cap_xa");
    let xa_cu = Than::hay_rong(t.ds_chu("xa_cu")).flatten();
    t.xong()?;
    let db = dia_ban(g, &ma_db, true).await?;
    let (ten, ok) = qt::ten_go(&ten);
    if !ok {
        return Err(sai(CAU_TEN_SAI, "ten"));
    }
    if ten.is_empty() {
        return Err(sai("Gõ tên xã / phường.", "ten"));
    }
    let ma = py::cat(&ma_xa).to_string();
    if !ma.is_empty() {
        let e = loi_ma_xa(&ma);
        if !e.is_empty() {
            return Err(sai(&e, "ma_xa"));
        }
    }
    let ma_tinh = db.tinh().to_string();
    let rieng = sqlx::query("SELECT ten, cap FROM tinh WHERE ma = $1")
        .bind(&ma_tinh)
        .fetch_optional(&mut *g.kn)
        .await?;
    let (rieng_ten, rieng_cap) = match &rieng {
        Some(r) => (r.try_get::<String, _>("ten")?, r.try_get::<String, _>("cap")?),
        None => (String::new(), String::new()),
    };
    let tinh = if rieng_ten.is_empty() { db.ten_tinh.clone() } else { rieng_ten };
    let c = db.dc()?;
    let khac = cap_tinh_khac(g, &ma_tinh).await?;
    let dc = match qt::dia_chi_xa(&dia_chi(&c)?, &ten, &tinh, &cap_xa, xa_cu, &rieng_cap, khac) {
        Ok(v) => v,
        Err(loi::Loi::GiaTri(e)) => return Err(sai(&e, "cap_xa")),
        Err(e) => return Err(e.into()),
    };
    // {'xa_moi', 'tinh_moi', 'xa_cu', 'thon_doi': c.get('thon_doi') or {}}
    let dc = dc.map(|d| {
        let mut ra = Tu::default();
        ra.dat("xa_moi", d.xa_moi.as_str());
        ra.dat("tinh_moi", d.tinh_moi.as_str());
        ra.dat("xa_cu", J::from(d.xa_cu));
        ra.dat(
            "thon_doi",
            c.lay("thon_doi").filter(|v| v.co()).cloned().unwrap_or(J::Tu(Tu::default())),
        );
        J::Tu(ra)
    });
    let vt = VungTam::moi()?;
    let f = vt.dung(g, 0, &db).await?;
    let viec = || -> cau_hinh::Kq<()> {
        if let Some(dc) = &dc {
            kb::chuan_dia_chi_2_cap(dc)?;
        }
        kb::luu_ten(&tinh, &ten, &f.dia_ban)?;
        if !ma.is_empty() {
            kb::luu_ma_xa(&ma, &f.dia_ban)?;
        }
        if let Some(dc) = &dc {
            kb::luu_dia_chi_2_cap(Some(dc), &f.dia_ban)?;
        }
        Ok(())
    };
    if let Err(e) = cau_gia_tri(viec())? {
        return Err(sai(&e, "ten"));
    }
    ve_csdl(g, &db, &f).await?;
    drop(vt);
    #[derive(Serialize)]
    struct Ra<'a> {
        ok: bool,
        dia_ban: &'a str,
    }
    tra(StatusCode::OK, &Ra { ok: true, dia_ban: &db.ma })
}

// ------------------------------------------------------------------------------------------------------------ Thôn / TDP
/// Thân BangThon {dong: [DongThon], them: [str], dia_ban}: lỗi lồng trong 'dong' → nhường.
fn than_bang_thon(g: &Ghi<'_>) -> Kq<(Vec<DongThon>, Vec<String>, String)> {
    let mut t = g.than()?;
    let goc: std::collections::BTreeMap<String, Value> = serde_json::from_slice(g.than).map_err(|_| Loi::Nhuong("thân không đọc được"))?;
    let dong = match goc.get("dong") {
        None => Vec::new(),
        Some(Value::Array(ds)) => ds.iter().map(dong_thon).collect::<Kq<_>>()?,
        Some(_) => {
            t.sai("dong");
            Vec::new()
        }
    };
    let them = t.ds_chu("them");
    let them = t.mac_dinh("them", them, Vec::new());
    let db = t.chu("dia_ban", &super::than::CHU_TU_DO);
    let db = t.mac_dinh("dia_ban", db, String::new());
    t.xong()?;
    Ok((dong, them, db))
}

const LONG: Loi = Loi::Nhuong("lỗi lồng trong thân");

fn chu_long(v: Option<&Value>) -> Kq<String> {
    match v {
        None => Ok(String::new()),
        Some(Value::String(s)) if !s.contains('\0') => Ok(s.clone()),
        _ => Err(LONG),
    }
}

fn ds_long(v: Option<&Value>) -> Kq<Vec<String>> {
    match v {
        None => Ok(Vec::new()),
        Some(Value::Array(ds)) => ds.iter().map(|x| chu_long(Some(x))).collect(),
        _ => Err(LONG),
    }
}

fn dong_thon(v: &Value) -> Kq<DongThon> {
    let Value::Object(o) = v else { return Err(LONG) };
    let thon_cu = match o.get("thon_cu") {
        None | Some(Value::Null) => None,
        Some(Value::Array(ds)) => Some(
            ds.iter()
                .map(|x| match x {
                    Value::Object(c) => Ok((chu_long(c.get("ten"))?, ds_long(c.get("to"))?)),
                    _ => Err(LONG),
                })
                .collect::<Kq<Vec<_>>>()?,
        ),
        _ => return Err(LONG),
    };
    let ten_cu = match o.get("ten_cu") {
        None | Some(Value::Null) => None,
        v => Some(ds_long(v)?),
    };
    Ok(DongThon {
        ten: chu_long(o.get("ten"))?,
        to_ban_do: ds_long(o.get("to_ban_do"))?,
        thon_cu,
        ten_cu,
    })
}

/// _ho_so(phien, db_id)[db_id]: {đơn vị: số thư mục <Mã>/ hồ sơ GCN}.
async fn ho_so(g: &mut Ghi<'_>, db_id: i64) -> Kq<Vec<(String, i64)>> {
    let mut ra = Vec::new();
    for r in sqlx::query(
        "SELECT don_vi, count(DISTINCT split_part(duong, '/', 1)) AS n FROM ho_so_quet
          WHERE dia_ban_id = $1 AND loai = 'gcn' AND strpos(duong, '/') > 0 GROUP BY don_vi",
    )
    .bind(db_id)
    .fetch_all(&mut *g.kn)
    .await?
    {
        ra.push((r.try_get("don_vi")?, r.try_get("n")?));
    }
    Ok(ra)
}

/// _record_counter: số hồ sơ của một thôn (so tên như chuan_tdp).
fn dem_ho_so(ho_so: &[(String, i64)]) -> impl Fn(&str) -> i64 + '_ {
    move |ten: &str| {
        let k = chuan_tdp(ten);
        ho_so.iter().filter(|(dv, _)| chuan_tdp(dv) == k).map(|(_, n)| n).sum()
    }
}

/// _check_villages → (kết quả của QT.kiem_thon, lỗi gộp loi_doi, Địa chỉ 2 cấp đang có, thon_doi mới).
async fn kiem_bang_thon(
    g: &mut Ghi<'_>,
    dong: &[DongThon],
    them: &[String],
    db: &DiaBan,
) -> Kq<(qt::KiemThon, Tu, Option<qt::Cap<Vec<String>>>)> {
    let goc: Vec<String> = cac_thon(g, db.id).await?.into_iter().map(|t| t.ten).collect();
    let hs = ho_so(g, db.id).await?;
    let gy = qt::goi_y(&db.ma, hs.iter().map(|x| x.0.as_str()), &goc);
    // chon_them: tên phải là một gợi ý (so NFC) — lỗi ở tên đầu tiên lạ
    let mut ten_them = Vec::new();
    for x in them {
        match gy.iter().find(|y| nfc(y) == nfc(x)) {
            Some(y) => ten_them.push(y.clone()),
            None => {
                let ngan: String = x.chars().take(60).collect();
                return Err(sai(
                    &format!("Không có {ngan} trong danh sách hiện có — tải lại trang rồi chọn lại."),
                    "them",
                ));
            }
        }
    }
    let t = chu_thon_db(g, db.id).await?;
    let mut k = qt::kiem_thon(dong, &ten_them, &goc, dem_ho_so(&hs), t)?;
    let dc = db.dc()?;
    let (doi, loi_doi) = qt::thon_doi_moi(dong, &goc, !dc.0.is_empty(), &thon_doi(&dc)?);
    k.loi.extend(loi_doi);
    Ok((k, dc, doi))
}

/// `_village_word`: chữ thôn theo cấp của địa bàn (phường: TDP — 28/11/2026).
async fn chu_thon_db(g: &mut Ghi<'_>, db_id: i64) -> Kq<&'static str> {
    Ok(loi::thon::chu_thon(crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db_id).await?.2))
}

/// _sheets_by_set: ({tên bộ: [tờ]} theo thứ tự bộ, mọi tờ đã đọc xếp theo số).
async fn to_theo_bo(g: &mut Ghi<'_>, db_id: i64) -> Kq<(Vec<(String, Vec<String>)>, Vec<String>)> {
    let bo = sqlx::query("SELECT id, ten FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY thu_tu, id")
        .bind(db_id)
        .fetch_all(&mut *g.kn)
        .await?;
    let mut theo: Vec<(String, Vec<String>)> = Vec::new();
    let mut tat_ca = std::collections::HashSet::new();
    for b in &bo {
        let to: Vec<String> = sqlx::query_scalar("SELECT so_to FROM to_ban_do WHERE bo_id = $1")
            .bind(b.try_get::<i64, _>("id")?)
            .fetch_all(&mut *g.kn)
            .await?;
        tat_ca.extend(to.iter().cloned());
        let ten: String = b.try_get("ten")?;
        match theo.iter_mut().find(|x| x.0 == ten) {
            Some(x) => x.1 = to,
            None => theo.push((ten, to)),
        }
    }
    Ok((theo, qt::sap_xep_to(tat_ca)?))
}

/// POST /api/v1/quan-tri-dia-ban/thon/kiem (không ghi) → {loi, trung, canh_bao, ghi_chu}
pub async fn thon_kiem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let (dong, them, ma_db) = than_bang_thon(g)?;
    let db = dia_ban(g, &ma_db, false).await?;
    let (k, _, _) = kiem_bang_thon(g, &dong, &them, &db).await?;
    let (_, to_doc) = to_theo_bo(g, db.id).await?;
    let ghi_chu = qt::ghi_chu_to(&k.to_moi, &to_doc, chu_thon_db(g, db.id).await?)?;
    #[derive(Serialize)]
    struct Ra {
        loi: Vec<String>,
        trung: Vec<String>,
        canh_bao: Vec<String>,
        ghi_chu: Vec<String>,
    }
    tra(
        StatusCode::OK,
        &Ra {
            loi: k.loi,
            trung: k.trung,
            canh_bao: k.canh_bao,
            ghi_chu,
        },
    )
}

fn tu_nhom(n: &[(String, Vec<String>)]) -> Tu {
    Tu(n.iter().map(|(k, v)| (k.clone(), J::from(v.clone()))).collect())
}

/// PUT /api/v1/quan-tri-dia-ban/thon → {thon, dia_ban}: lưu CẢ bảng thôn (thôn bỏ khỏi bảng thì xóa) và "thon_doi" khi dòng gửi 'ten_cu'.
pub async fn thon_luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let (dong, them, ma_db) = than_bang_thon(g)?;
    let db = dia_ban(g, &ma_db, true).await?;
    let (mut k, dc, doi) = kiem_bang_thon(g, &dong, &them, &db).await?;
    let moi_dc = doi.map(|doi| {
        let mut ra = Tu::default();
        for key in ["xa_moi", "tinh_moi", "xa_cu"] {
            if let Some(v) = dc.lay(key) {
                ra.dat(key, v.clone());
            }
        }
        ra.dat("thon_doi", tu_nhom(&doi));
        J::Tu(ra)
    });
    if let Some(m) = &moi_dc
        && let Err(e) = cau_gia_tri(kb::chuan_dia_chi_2_cap(m))?
    {
        k.loi.push(format!("Tên thôn cũ trong địa chỉ: {e}"));
    }
    if !k.loi.is_empty() {
        return sai_dong(&k.loi, "dong");
    }
    let vt = VungTam::moi()?;
    let f = vt.dung(g, 0, &db).await?;
    let cu = k
        .cu_moi
        .as_ref()
        .map(|c| Tu(c.iter().map(|(t, ds)| (t.clone(), J::Tu(tu_nhom(ds)))).collect()));
    let ds = kq_ch(kb::luu_thon(&k.ten, &f.thon, &f.ho_so, Some(&tu_nhom(&k.to_moi)), cu.as_ref()))?;
    if let Some(m) = &moi_dc {
        kq_ch(kb::luu_dia_chi_2_cap(Some(m), &f.dia_ban))?;
    }
    ve_csdl(g, &db, &f).await?;
    drop(vt);
    #[derive(Serialize)]
    struct Ra<'a> {
        thon: Vec<String>,
        dia_ban: &'a str,
    }
    tra(StatusCode::OK, &Ra { thon: ds, dia_ban: &db.ma })
}

// ------------------------------------------------------------------------------------------------------------ Tờ bản đồ
/// Tham số truy vấn `dia_ban` (str = '': FastAPI lấy giá trị cuối khi lặp).
fn dia_ban_truy_van(g: &Ghi<'_>) -> Kq<String> {
    let v = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == "dia_ban")
        .last()
        .map(|(_, v)| v.into_owned())
        .unwrap_or_default();
    if v.contains('\0') {
        return Err(Loi::Nhuong("tham số có NUL"));
    }
    Ok(v)
}

/// Bảng quy đổi (dict) → dạng crates/loi tính; số không nguyên → nhường.
fn bang_loi(v: Option<&J>) -> Kq<Option<Bang>> {
    kb::bang_quy_doi(v).map_err(|_| Loi::Nhuong("bảng quy đổi có ô không phải số nguyên"))
}

/// _sheet_table: {dong: QT.bang_to(...), thon: [tên]}
async fn bang_to(g: &mut Ghi<'_>, db: &DiaBan) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Dong {
        to: String,
        thon: Vec<String>,
        bo: Vec<String>,
        tu: Vec<String>,
    }
    #[derive(Serialize)]
    struct Ra {
        dong: Vec<Dong>,
        thon: Vec<String>,
    }
    let thon = cac_thon(g, db.id).await?;
    let mut to_thon = Vec::new();
    for t in &thon {
        let ds = t.cac_to()?;
        if !ds.is_empty() {
            to_thon.push((t.ten.clone(), ds));
        }
    }
    let (theo_bo, _) = to_theo_bo(g, db.id).await?;
    let bang = bang_nguon_to(db.quy_doi()?.as_ref())?;
    let dong = qt::bang_to(&to_thon, &theo_bo, bang.as_ref())?
        .into_iter()
        .map(|d| Dong {
            to: d.to,
            thon: d.thon,
            bo: d.bo,
            tu: d.tu,
        })
        .collect();
    tra(
        StatusCode::OK,
        &Ra {
            dong,
            thon: thon.into_iter().map(|t| t.ten).collect(),
        },
    )
}

/// PUT /api/v1/quan-tri-dia-ban/to?dia_ban= {dong: [{to, thon}]} → bảng mới
pub async fn to_luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let goc: std::collections::BTreeMap<String, Value> = serde_json::from_slice(g.than).map_err(|_| Loi::Nhuong("thân không đọc được"))?;
    let dong: Vec<(String, Vec<String>)> = match goc.get("dong") {
        None => Vec::new(),
        Some(Value::Array(ds)) => ds
            .iter()
            .map(|x| match x {
                Value::Object(o) => Ok((chu_long(o.get("to"))?, ds_long(o.get("thon"))?)),
                _ => Err(LONG),
            })
            .collect::<Kq<_>>()?,
        Some(_) => {
            t.sai("dong");
            Vec::new()
        }
    };
    t.xong()?;
    let ma_db = dia_ban_truy_van(g)?;
    let db = dia_ban(g, &ma_db, true).await?;
    let ds_thon: Vec<String> = cac_thon(g, db.id).await?.into_iter().map(|t| t.ten).collect();
    let t = chu_thon_db(g, db.id).await?;
    if ds_thon.is_empty() {
        let cau = format!("Địa bàn chưa có {t} nào — khai danh sách {t} ở mục Thôn / TDP rồi mới gán tờ.");
        return Err(sai(&cau, "dong"));
    }
    let dong: Vec<(String, Vec<String>)> = dong.into_iter().filter(|(to, _)| !py::cat(to).is_empty()).collect();
    let (moi, loi) = qt::to_thon_tu_bang(&dong, &ds_thon, t)?;
    if !loi.is_empty() {
        return sai_dong(&loi, "dong");
    }
    let vt = VungTam::moi()?;
    let f = vt.dung(g, 0, &db).await?;
    kq_ch(kb::luu_thon(&ds_thon, &f.thon, &f.ho_so, Some(&tu_nhom(&moi)), None))?;
    ve_csdl(g, &db, &f).await?;
    drop(vt);
    let db = dia_ban(g, &db.ma, false).await?;
    bang_to(g, &db).await
}

// ------------------------------------------------------------------------------------------------------------ quy đổi tờ
/// Trường `bang: dict | None` của thân: object → JSON giữ thứ tự khóa; null / thiếu → None; kiểu khác → lỗi 422 của trường.
fn bang_than(g: &Ghi<'_>, t: &mut Than) -> Kq<Option<J>> {
    let goc: std::collections::BTreeMap<String, Box<RawValue>> =
        serde_json::from_slice(g.than).map_err(|_| Loi::Nhuong("thân không đọc được"))?;
    match goc.get("bang") {
        None => Ok(None),
        Some(v) if v.get().trim_start().starts_with('{') => {
            if v.get().contains("\\u0000") {
                return Err(Loi::Nhuong("chữ có NUL"));
            }
            Ok(Some(doc_j(v.get())?))
        }
        Some(v) if v.get().trim() == "null" => Ok(None),
        Some(_) => {
            t.sai("bang");
            Ok(None)
        }
    }
}

/// _sheet_conversion: {bang, nguon, thon} (như GET /quy-doi-to).
async fn ra_quy_doi(g: &mut Ghi<'_>, id: i64, ma: &str) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        bang: Box<RawValue>,
        nguon: &'static str,
        thon: Vec<String>,
    }
    let r = sqlx::query("SELECT cau_hinh -> 'quy_doi_to' AS bang FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let khai = crate::csdl::json(&r, "bang")?.filter(|v| v.get().starts_with('{'));
    let san = SHEET_CONVERSION.iter().find(|x| x.0 == ma).map(|x| x.1);
    let nguon = match (&khai, san) {
        (Some(_), _) => "file",
        (None, Some(_)) => "code",
        (None, None) => "",
    };
    // JSONResponse viết gọn (không dấu cách sau , :) như bản Python
    let bang = tho(super::than_gon(khai.as_ref().map_or(san.unwrap_or("{}"), |v| v.get()))?)?;
    let thon = cac_thon(g, id).await?.into_iter().map(|t| t.ten).collect();
    tra(StatusCode::OK, &Ra { bang, nguon, thon })
}

/// PUT /api/v1/quan-tri-dia-ban/quy-doi-to?dia_ban= {bang} — bang null = bỏ khai báo của địa bàn.
pub async fn luu_quy_doi_to(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let bang = bang_than(g, &mut t)?;
    t.xong()?;
    let ma_db = dia_ban_truy_van(g)?;
    let db = dia_ban(g, &ma_db, true).await?;
    let vt = VungTam::moi()?;
    let f = vt.dung(g, 0, &db).await?;
    if let Err(e) = cau_gia_tri(kb::luu_quy_doi_to(bang.as_ref(), &f.dia_ban))? {
        return Err(sai(&e, "bang"));
    }
    ve_csdl(g, &db, &f).await?;
    drop(vt);
    ra_quy_doi(g, db.id, &db.ma).await
}

/// POST /api/v1/quan-tri-dia-ban/quy-doi-to/thu?dia_ban= {bang?, to, xa_cu} → {to, ly_do} (không ghi)
pub async fn thu_quy_doi_to(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let bang = bang_than(g, &mut t)?;
    let to = t.chu("to", &super::than::CHU_TU_DO);
    let to = t.mac_dinh("to", to, String::new());
    let xa_cu = t.chu("xa_cu", &super::than::CHU_TU_DO);
    let xa_cu = t.mac_dinh("xa_cu", xa_cu, String::new());
    t.xong()?;
    let ma_db = dia_ban_truy_van(g)?;
    let db = dia_ban(g, &ma_db, false).await?;
    let bang = match bang {
        None => db.quy_doi()?,
        Some(b) => match cau_gia_tri(kb::chuan_quy_doi_to(&b))? {
            Ok(v) => Some(v),
            Err(e) => return Err(sai(&e, "bang")),
        },
    };
    let to = py::cat(&to).to_string();
    if !py::isdigit(&to) {
        return Err(sai("Gõ số tờ ghi trên GCN (chỉ chữ số).", "to"));
    }
    let xa = ten_don_vi(&xa_cu);
    let dia_chi = if xa.is_empty() { String::new() } else { format!("xã {xa}") };
    let (v, _, ly_do) = loi::quy_doi::to_thua_bddc(&to, "", &dia_chi, bang_loi(bang.as_ref())?.as_ref(), None)?;
    #[derive(Serialize)]
    struct Ra {
        to: String,
        ly_do: String,
    }
    tra(StatusCode::OK, &Ra { to: v, ly_do })
}

// ------------------------------------------------------------------------------------------------------------ VBDLIS
/// routers/quan_tri_dia_ban.py `sua_vbdlis` (GĐ C, 07/12/2026): sửa cấu hình VBDLIS của một địa bàn — ghi đè toàn bộ cột
/// `dia_ban.cau_hinh_vbdlis` bằng khuôn `trung_tam/vbdlis_cau_hinh.py` (CauHinhVbdlis); `phien_ban_cau_hinh` tự tăng 1 (giá trị
/// gửi lên bị ghi đè); ghi nhật ký trước / sau; khóa dòng địa bàn (FOR UPDATE). Chỉ quản trị viên; không Idempotency-Key,
/// không sự kiện, không khóa lạc quan.
pub async fn sua_vbdlis(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = match t.chu("dia_ban", &CHU_TU_DO) {
        Co::Gt(s) => s,
        Co::Thieu => String::new(),
        Co::Rong => {
            t.sai("dia_ban");
            String::new()
        }
        Co::Loi => String::new(),
    };
    let ch = match t.tho_gt("cau_hinh") {
        None => None,
        Some(r) => {
            if r.get().trim_start().starts_with('{') {
                Some(Jp::doc(r.get()).map_err(|_| Loi::Nhuong("cau_hinh đọc không được"))?)
            } else {
                t.sai("cau_hinh");
                None
            }
        }
    };
    t.xong()?;
    let r = sqlx::query("SELECT id, ma, ma_xa, phien_ban, cau_hinh_vbdlis::text AS cau_hinh_vbdlis FROM dia_ban WHERE ma = $1 FOR UPDATE")
        .bind(py::cat(&ma))
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or_else(|| khong_co(CAU_KHONG_CO))?;
    let id: i64 = r.try_get("id")?;
    let ma_db: String = r.try_get("ma")?;
    let ma_xa: Option<String> = r.try_get("ma_xa")?;
    let phien_ban: Option<i32> = r.try_get("phien_ban")?;
    let cu_ch: Option<String> = r.try_get("cau_hinh_vbdlis")?;
    let cu = match cu_ch.as_deref() {
        None => Jp::Dict(Vec::new()),
        Some(s) => Jp::doc(s).map_err(|_| Loi::Nhuong("cau_hinh_vbdlis cũ trong CSDL không phải JSON"))?,
    };
    let cu_cap = cap_theo_thu_tu(&cu).ok_or(Loi::Nhuong("cau_hinh_vbdlis cũ không phải đối tượng"))?;
    let cu_phien = match lay(&cu_cap, "phien_ban_cau_hinh") {
        None | Some(Jp::Trong) => 0i64,
        Some(Jp::So(raw)) => match so_nguyen(raw) {
            Some(n) => n,
            None => return Err(Loi::Nhuong("phien_ban_cau_hinh cũ không phải số nguyên vừa i64")),
        },
        Some(_) => return Err(Loi::Nhuong("phien_ban_cau_hinh cũ không phải số")),
    };
    let mut moi = kiem_cau_hinh(ch.as_ref().unwrap_or(&Jp::Dict(Vec::new())))?;
    if let (Some(m), Some(x)) = (lay_chu(&moi, "ma_dvhc"), ma_xa.as_deref())
        && m != x
    {
        return Err(sai(
            &format!("Mã ĐVHC trong cấu hình ({m}) khác mã xã của địa bàn ({x})."),
            "cau_hinh",
        ));
    }
    let phien_moi = cu_phien.checked_add(1).ok_or(Loi::Nhuong("phien_ban_cau_hinh cũ quá lớn"))?;
    if let Jp::Dict(ds) = &mut moi
        && let Some((_, v)) = ds.iter_mut().find(|(k, _)| k == "phien_ban_cau_hinh")
    {
        *v = Jp::So(phien_moi.to_string());
    }
    let moi_chu = serde_json::to_string(&moi).map_err(|_| Loi::Nhuong("không viết được JSON cấu hình"))?;
    let truoc = Jp::Dict(vec![("cau_hinh_vbdlis".to_string(), cu)]);
    let sau = Jp::Dict(vec![("cau_hinh_vbdlis".to_string(), moi.clone())]);
    let phien_ban_moi = phien_ban
        .filter(|n| *n != 0)
        .unwrap_or(1)
        .checked_add(1)
        .ok_or(Loi::Nhuong("phien_ban địa bàn quá lớn"))?;
    sqlx::query("UPDATE dia_ban SET cau_hinh_vbdlis = $1::jsonb, phien_ban = $2 WHERE id = $3")
        .bind(&moi_chu)
        .bind(phien_ban_moi)
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    g.nhat_ky(NhatKy {
        hanh_dong: "sua",
        doi_tuong: "dia_ban",
        doi_tuong_id: Some(id.to_string()),
        truoc: Some(truoc),
        sau: Some(sau),
        dia_ban_id: Some(id),
    })
    .await?;
    #[derive(Serialize)]
    struct Tra {
        ok: bool,
        dia_ban: String,
        phien_ban_cau_hinh: i64,
    }
    tra(
        StatusCode::OK,
        &Tra {
            ok: true,
            dia_ban: ma_db,
            phien_ban_cau_hinh: phien_moi,
        },
    )
}

mau!(MAU_MA_DVHC, r"^\d{5}$");
mau!(MAU_CHE_DO_SBN, r"^(thua_dau|noi_moi_thua)$");
mau!(MAU_KIEU_CHU, r"^(ho_gia_dinh_chu_ho|ca_nhan)$");
mau!(MAU_MDSD_DAT_O, r"^(giu_ont|doi_odt)$");
mau!(MAU_NGAY_KIEM_LAI, r"^\d{4}-\d{2}-\d{2}$");

/// Các trường của CauHinhVbdlis theo thứ tự khai (model_dump cũng theo thứ tự này).
const CAC_TRUONG_CAU_HINH: [&str; 13] = [
    "ma_dvhc",
    "ma_vbdlis",
    "ten",
    "quy_trinh",
    "dieu_kien",
    "nguon_goc",
    "thoi_han",
    "so_bien_nhan",
    "kieu_chu",
    "mdsd_dat_o",
    "ghi_chu_kiem_lai",
    "phien_ban_cau_hinh",
    "ngay_kiem_lai",
];

/// Đối tượng JSON theo thứ tự gửi lên, khóa lặp: giá trị sau, chỗ của lần đầu (dict của Python). Không phải đối tượng → None.
fn cap_theo_thu_tu(ch: &Jp) -> Option<Vec<(&str, &Jp)>> {
    if !ch.la_dict() {
        return None;
    }
    let mut ra: Vec<(&str, &Jp)> = Vec::new();
    for (k, v) in ch.dict() {
        match ra.iter_mut().find(|(x, _)| x == k) {
            Some(x) => x.1 = v,
            None => ra.push((k, v)),
        }
    }
    Some(ra)
}

fn lay<'a>(cap: &'a [(&'a str, &'a Jp)], ten: &str) -> Option<&'a Jp> {
    cap.iter().find(|(k, _)| *k == ten).map(|(_, v)| *v)
}

/// Chữ của một trường trong đối tượng đã kiểm; không phải chữ → None.
fn lay_chu<'a>(ch: &'a Jp, ten: &str) -> Option<&'a str> {
    match ch.lay(ten) {
        Jp::Chu(s) => Some(s),
        _ => None,
    }
}

/// Số nguyên viết thường vừa i64 ("-0" → 0); số thực, chữ, bool, null → None.
fn so_nguyen(raw: &str) -> Option<i64> {
    let nguyen = !raw.is_empty() && raw.trim_start_matches('-').bytes().all(|b| b.is_ascii_digit());
    nguyen.then(|| raw.parse::<i64>().ok()).flatten()
}

/// Kết quả đọc một trường `str | None`.
enum ChuHayRong {
    /// Không gửi hay null → mặc định None.
    Trong,
    /// Chữ đã qua mẫu kiểm.
    Chu(String),
    /// Lỗi đã ghi vào danh sách.
    Loi,
}

/// Trường `str | None` (mẫu kiểm chỉ khi là chữ): lỗi theo câu của pydantic.
fn chu_khuon(cap: &[(&str, &Jp)], ten: &str, loc: &str, mau: Option<&Regex>, loi: &mut Vec<String>) -> ChuHayRong {
    let Some(v) = lay(cap, ten) else { return ChuHayRong::Trong };
    match v {
        Jp::Trong => ChuHayRong::Trong,
        Jp::Chu(s) => {
            if let Some(m) = mau
                && !m.is_match(s)
            {
                loi.push(format!("{loc}: String should match pattern '{}'", m.as_str()));
                return ChuHayRong::Loi;
            }
            ChuHayRong::Chu(s.clone())
        }
        _ => {
            loi.push(format!("{loc}: Input should be a valid string"));
            ChuHayRong::Loi
        }
    }
}

/// Giá trị chuẩn của một trường `str | None` (None → null); lỗi đã ghi vào `loi`.
fn chu_chuan(cap: &[(&str, &Jp)], ten: &str, loc: &str, mau: Option<&Regex>, loi: &mut Vec<String>) -> Jp {
    match chu_khuon(cap, ten, loc, mau, loi) {
        ChuHayRong::Trong | ChuHayRong::Loi => Jp::Trong,
        ChuHayRong::Chu(s) => Jp::Chu(s),
    }
}

/// Mô hình con của CauHinhVbdlis (`NguonGoc` / `ThoiHan` / `SoBienNhan`): các trường đều `str | None`, lỗi theo thứ tự khai,
/// khóa lạ sau cùng theo thứ tự gửi lên. Không gửi → mặc định (mọi trường None); null hay kiểu khác → lỗi cả mô hình.
fn mo_hinh_con(
    cap: &[(&str, &Jp)],
    ten: &str,
    ten_mo_hinh: &str,
    cac: &[(&str, Option<&Regex>)],
    loi: &mut Vec<String>,
) -> Vec<(String, Jp)> {
    let mac_dinh = || cac.iter().map(|(t, _)| (t.to_string(), Jp::Trong)).collect();
    let Some(v) = lay(cap, ten) else { return mac_dinh() };
    let Some(cap_con) = cap_theo_thu_tu(v) else {
        loi.push(format!("{ten}: Input should be a valid dictionary or instance of {ten_mo_hinh}"));
        return mac_dinh();
    };
    let mut ra = Vec::with_capacity(cac.len());
    for (t, mau) in cac {
        let loc = format!("{ten}.{t}");
        ra.push((t.to_string(), chu_chuan(&cap_con, t, &loc, *mau, loi)));
    }
    for (k, _) in &cap_con {
        if !cac.iter().any(|(t, _)| t == k) {
            loi.push(format!("{ten}.{k}: Extra inputs are not permitted"));
        }
    }
    ra
}

/// `date.fromisoformat` của validator `ngay_kiem_lai`: mẫu đã khớp; ngày không thật → câu của Python (năm, rồi tháng, rồi ngày).
fn kiem_ngay(s: &str, loc: &str, loi: &mut Vec<String>) {
    let b = s.as_bytes();
    let so = |a: usize, z: usize| s.get(a..z).and_then(|t| t.parse::<u32>().ok());
    let (y, m, d) = match (so(0, 4), so(5, 7), so(8, 10)) {
        (Some(y), Some(m), Some(d)) if s.is_ascii() && b.len() == 10 && b[4] == b'-' && b[7] == b'-' => (y, m, d),
        _ => {
            loi.push(format!("{loc}: Value error, Invalid isoformat string: '{s}'"));
            return;
        }
    };
    if y == 0 {
        loi.push(format!("{loc}: Value error, year 0 is out of range"));
    } else if !(1..=12).contains(&m) {
        loi.push(format!("{loc}: Value error, month must be in 1..12"));
    } else {
        let cuoi = match m {
            1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
            4 | 6 | 9 | 11 => 30,
            2 if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) => 29,
            _ => 28,
        };
        if d == 0 || d > cuoi {
            loi.push(format!("{loc}: Value error, day is out of range for month"));
        }
    }
}

/// `CauHinhVbdlis.model_validate` — trả về cấu hình chuẩn (đúng thứ tự khai, đủ trường, mặc định đã điền) hay lỗi 422 đúng câu
/// của bản Python; số phải đổi kiểu (pydantic tự đổi "5" / 5.0 / true, số ngoài i64) thì nhường Python — đã đo bằng pydantic
/// 2.13.5, bản ghim của repo.
fn kiem_cau_hinh(ch: &Jp) -> Result<Jp, Loi> {
    let ma_dvhc_mau = (*MAU_MA_DVHC).as_ref().ok_or(Loi::Nhuong("mẫu mã ĐVHC không dịch được"))?;
    let che_do_mau = (*MAU_CHE_DO_SBN)
        .as_ref()
        .ok_or(Loi::Nhuong("mẫu chế độ số biên nhận không dịch được"))?;
    let kieu_chu_mau = (*MAU_KIEU_CHU).as_ref().ok_or(Loi::Nhuong("mẫu kiểu chủ không dịch được"))?;
    let mdsd_mau = (*MAU_MDSD_DAT_O).as_ref().ok_or(Loi::Nhuong("mẫu MĐSD đất ở không dịch được"))?;
    let ngay_mau = (*MAU_NGAY_KIEM_LAI)
        .as_ref()
        .ok_or(Loi::Nhuong("mẫu ngày kiểm lại không dịch được"))?;
    let cap = cap_theo_thu_tu(ch).ok_or(Loi::Nhuong("cau_hinh không phải đối tượng"))?;
    let mut loi: Vec<String> = Vec::new();
    let mut nhuong: Option<&'static str> = None;
    let mut ra: Vec<(String, Jp)> = Vec::with_capacity(CAC_TRUONG_CAU_HINH.len());
    ra.push((
        "ma_dvhc".to_string(),
        chu_chuan(&cap, "ma_dvhc", "ma_dvhc", Some(ma_dvhc_mau), &mut loi),
    ));
    ra.push(("ma_vbdlis".to_string(), chu_chuan(&cap, "ma_vbdlis", "ma_vbdlis", None, &mut loi)));
    ra.push(("ten".to_string(), chu_chuan(&cap, "ten", "ten", None, &mut loi)));
    ra.push(("quy_trinh".to_string(), chu_chuan(&cap, "quy_trinh", "quy_trinh", None, &mut loi)));
    ra.push(("dieu_kien".to_string(), chu_chuan(&cap, "dieu_kien", "dieu_kien", None, &mut loi)));
    ra.push((
        "nguon_goc".to_string(),
        Jp::Dict(mo_hinh_con(
            &cap,
            "nguon_goc",
            "NguonGoc",
            &[("dat_nn", None), ("dat_o", None)],
            &mut loi,
        )),
    ));
    ra.push((
        "thoi_han".to_string(),
        Jp::Dict(mo_hinh_con(
            &cap,
            "thoi_han",
            "ThoiHan",
            &[("dat_nn", None), ("dat_o", None)],
            &mut loi,
        )),
    ));
    ra.push((
        "so_bien_nhan".to_string(),
        Jp::Dict(mo_hinh_con(
            &cap,
            "so_bien_nhan",
            "SoBienNhan",
            &[("mau", None), ("che_do", Some(che_do_mau))],
            &mut loi,
        )),
    ));
    ra.push((
        "kieu_chu".to_string(),
        chu_chuan(&cap, "kieu_chu", "kieu_chu", Some(kieu_chu_mau), &mut loi),
    ));
    ra.push((
        "mdsd_dat_o".to_string(),
        chu_chuan(&cap, "mdsd_dat_o", "mdsd_dat_o", Some(mdsd_mau), &mut loi),
    ));
    let ghi_chu = match lay(&cap, "ghi_chu_kiem_lai") {
        None => Vec::new(),
        Some(Jp::Ds(ds)) => {
            let mut ra = Vec::with_capacity(ds.len());
            for (i, x) in ds.iter().enumerate() {
                match x {
                    Jp::Chu(s) => ra.push(Jp::Chu(s.clone())),
                    _ => loi.push(format!("ghi_chu_kiem_lai.{i}: Input should be a valid string")),
                }
            }
            ra
        }
        Some(_) => {
            loi.push("ghi_chu_kiem_lai: Input should be a valid list".to_string());
            Vec::new()
        }
    };
    ra.push(("ghi_chu_kiem_lai".to_string(), Jp::Ds(ghi_chu)));
    let mut phien: i64 = 1;
    match lay(&cap, "phien_ban_cau_hinh") {
        None => {}
        Some(Jp::So(raw)) => match so_nguyen(raw) {
            Some(n) if n >= 0 => phien = n,
            _ => {
                nhuong.get_or_insert("phien_ban_cau_hinh pydantic tự đổi kiểu hay ngoài i64");
            }
        },
        Some(_) => {
            nhuong.get_or_insert("phien_ban_cau_hinh không phải số nguyên viết thường");
        }
    }
    ra.push(("phien_ban_cau_hinh".to_string(), Jp::So(phien.to_string())));
    let ngay = match chu_khuon(&cap, "ngay_kiem_lai", "ngay_kiem_lai", Some(ngay_mau), &mut loi) {
        ChuHayRong::Chu(s) => {
            kiem_ngay(&s, "ngay_kiem_lai", &mut loi);
            Jp::Chu(s)
        }
        ChuHayRong::Trong | ChuHayRong::Loi => Jp::Trong,
    };
    ra.push(("ngay_kiem_lai".to_string(), ngay));
    for (k, _) in &cap {
        if !CAC_TRUONG_CAU_HINH.contains(k) {
            loi.push(format!("{k}: Extra inputs are not permitted"));
        }
    }
    if !loi.is_empty() {
        return Err(sai(&format!("Cấu hình VBDLIS không đúng khuôn: {}", loi.join("; ")), "cau_hinh"));
    }
    if let Some(vi) = nhuong {
        return Err(Loi::Nhuong(vi));
    }
    Ok(Jp::Dict(ra))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ten_windows() {
        for t in ["con", "Nul", "com1", "LPT9"] {
            assert!(ten_windows_cam(t), "{t}");
        }
        for t in ["com0", "com10", "console", "lpt"] {
            assert!(!ten_windows_cam(t), "{t}");
        }
    }

    #[test]
    fn dem_ho_so_theo_chuan_tdp() {
        let hs = vec![("Alpha".to_string(), 2), ("alpha ".to_string(), 1), ("Gamma".to_string(), 1)];
        assert_eq!(dem_ho_so(&hs)("ALPHA"), 3);
    }

    #[test]
    fn bang_nguon_to_nhu_python() {
        let j = |s: &str| doc_j(s).unwrap();
        let ok = |s: &str| {
            bang_nguon_to(Some(&j(s)))
                .unwrap()
                .map(|b| b.xa_cu.iter().map(|m| (m.ten.clone(), m.cong)).collect::<Vec<_>>())
        };
        assert_eq!(ok("{}"), None);
        assert_eq!(
            ok(r#"{"xa_cu": [], "mac_dinh": [{"to_tu": 1, "to_den": 9, "cong": 5}]}"#),
            Some(vec![(String::new(), 5)])
        );
        // mục số cộng 0 / thiếu bỏ (kể cả thiếu to_tu); tên rỗng / null → không tiền tố
        assert_eq!(
            ok(r#"{"xa_cu": [{"ten": "A", "cong": 0}, {"ten": null, "to_tu": 1, "to_den": 2, "cong": 3}]}"#),
            Some(vec![(String::new(), 3)])
        );
        for la in [
            r#"{"xa_cu": true}"#,
            r#"{"xa_cu": "abc"}"#,
            r#"{"xa_cu": {"a": 1}}"#,
            r#"{"xa_cu": [1]}"#,
            r#"{"xa_cu": [{"to_tu": "1", "to_den": 2, "cong": 3}]}"#,
            r#"{"xa_cu": [{"to_tu": 1, "to_den": 2, "cong": true}]}"#,
            r#"{"xa_cu": [{"to_tu": 1, "cong": 3}]}"#,
            r#"{"xa_cu": [{"ten": 5, "to_tu": 1, "to_den": 2, "cong": 3}]}"#,
        ] {
            assert!(bang_nguon_to(Some(&j(la))).is_err(), "{la}");
        }
    }

    #[test]
    fn thon_doi_gia_tri_la_nhuong() {
        let dc = |s: &str| match doc_j(s).unwrap() {
            J::Tu(t) => t,
            _ => Tu::default(),
        };
        assert_eq!(
            thon_doi(&dc(r#"{"thon_doi": {"A": "B", "C": ["D", "E"], "F": []}}"#)).unwrap(),
            vec![
                ("A".into(), vec!["B".into()]),
                ("C".into(), vec!["D".into(), "E".into()]),
                ("F".into(), vec![])
            ]
        );
        assert!(thon_doi(&dc(r#"{"thon_doi": []}"#)).unwrap().is_empty());
        for la in [
            r#"{"thon_doi": {"A": null}}"#,
            r#"{"thon_doi": {"A": 1}}"#,
            r#"{"thon_doi": {"A": {"x": 1}}}"#,
            r#"{"thon_doi": "x"}"#,
        ] {
            assert!(thon_doi(&dc(la)).is_err(), "{la}");
        }
    }

    #[test]
    fn dong_thon_long() {
        let v: Value = serde_json::json!({"ten": "A", "to_ban_do": ["1"], "thon_cu": [{"ten": "B"}], "ten_cu": null, "x": 1});
        let d = dong_thon(&v).unwrap();
        assert_eq!((d.ten.as_str(), d.thon_cu.unwrap()[0].0.as_str()), ("A", "B"));
        assert!(dong_thon(&serde_json::json!({"ten": null})).is_err());
        assert!(dong_thon(&serde_json::json!(["A"])).is_err());
    }

    // ------------------------------------------------------------------------------------------------------------ VBDLIS
    fn cau_hinh(s: &str) -> Jp {
        Jp::doc(s).unwrap()
    }

    fn loi_422(kq: Result<Jp, Loi>) -> String {
        match kq {
            Err(Loi::Api { than, .. }) => than["loi"].as_str().unwrap_or_default().to_string(),
            _ => panic!("mong lỗi 422, được {kq:?}"),
        }
    }

    #[test]
    fn vbdlis_cau_hinh_chuan() {
        let ra = kiem_cau_hinh(&cau_hinh(
            r#"{"ma_dvhc": "07519", "ma_vbdlis": "7519", "ten": "Xã Cẩm Lý", "quy_trinh": "BNI_XA_KH2959_DK_KCG", "dieu_kien": "3", "nguon_goc": {"dat_nn": "3", "dat_o": "2"}, "thoi_han": {"dat_nn": "năm 2076", "dat_o": "Lâu dài"}, "so_bien_nhan": {"mau": "KH2959.{ma_dvhc}.{to}.{thua}", "che_do": "thua_dau"}, "kieu_chu": "ho_gia_dinh_chu_ho", "mdsd_dat_o": "giu_ont", "ghi_chu_kiem_lai": ["a"], "phien_ban_cau_hinh": 5, "ngay_kiem_lai": "2026-01-15"}"#,
        ))
        .unwrap();
        assert_eq!(
            serde_json::to_string(&ra).unwrap(),
            r#"{"ma_dvhc":"07519","ma_vbdlis":"7519","ten":"Xã Cẩm Lý","quy_trinh":"BNI_XA_KH2959_DK_KCG","dieu_kien":"3","nguon_goc":{"dat_nn":"3","dat_o":"2"},"thoi_han":{"dat_nn":"năm 2076","dat_o":"Lâu dài"},"so_bien_nhan":{"mau":"KH2959.{ma_dvhc}.{to}.{thua}","che_do":"thua_dau"},"kieu_chu":"ho_gia_dinh_chu_ho","mdsd_dat_o":"giu_ont","ghi_chu_kiem_lai":["a"],"phien_ban_cau_hinh":5,"ngay_kiem_lai":"2026-01-15"}"#
        );
        // {} → toàn mặc định, đúng thứ tự khai
        let ra = kiem_cau_hinh(&cau_hinh("{}")).unwrap();
        assert_eq!(
            serde_json::to_string(&ra).unwrap(),
            r#"{"ma_dvhc":null,"ma_vbdlis":null,"ten":null,"quy_trinh":null,"dieu_kien":null,"nguon_goc":{"dat_nn":null,"dat_o":null},"thoi_han":{"dat_nn":null,"dat_o":null},"so_bien_nhan":{"mau":null,"che_do":null},"kieu_chu":null,"mdsd_dat_o":null,"ghi_chu_kiem_lai":[],"phien_ban_cau_hinh":1,"ngay_kiem_lai":null}"#
        );
        // khóa lặp: giá trị sau, chỗ của lần đầu; null là giá trị hợp lệ của trường chữ
        let ra = kiem_cau_hinh(&cau_hinh(r#"{"ma_dvhc": "1234", "ma_dvhc": null, "ten": "A"}"#)).unwrap();
        assert_eq!(ra.lay("ma_dvhc"), &Jp::Trong);
    }

    #[test]
    fn vbdlis_cau_hinh_loi_nhu_pydantic() {
        // lỗi theo thứ tự khai, khóa lạ sau cùng theo thứ tự gửi lên
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(
                r#"{"ma_dvhc": "1234", "kieu_chu": "x", "zz": 1, "aa": 2}"#
            ))),
            "Cấu hình VBDLIS không đúng khuôn: ma_dvhc: String should match pattern '^\\d{5}$'; kieu_chu: String should match pattern '^(ho_gia_dinh_chu_ho|ca_nhan)$'; zz: Extra inputs are not permitted; aa: Extra inputs are not permitted"
        );
        // lỗi lồng: vị trí lồng + khóa lạ của mô hình con
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(
                r#"{"nguon_goc": {"dat_nn": 5, "zz": 1}, "so_bien_nhan": {"che_do": "x"}}"#
            ))),
            "Cấu hình VBDLIS không đúng khuôn: nguon_goc.dat_nn: Input should be a valid string; nguon_goc.zz: Extra inputs are not permitted; so_bien_nhan.che_do: String should match pattern '^(thua_dau|noi_moi_thua)$'"
        );
        // mô hình con không phải đối tượng; danh sách sai kiểu / phần tử sai kiểu (ghi đủ lỗi từng phần tử)
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(r#"{"nguon_goc": "x", "thoi_han": null}"#))),
            "Cấu hình VBDLIS không đúng khuôn: nguon_goc: Input should be a valid dictionary or instance of NguonGoc; thoi_han: Input should be a valid dictionary or instance of ThoiHan"
        );
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(r#"{"ghi_chu_kiem_lai": "x"}"#))),
            "Cấu hình VBDLIS không đúng khuôn: ghi_chu_kiem_lai: Input should be a valid list"
        );
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(r#"{"ghi_chu_kiem_lai": [1, "a", 2]}"#))),
            "Cấu hình VBDLIS không đúng khuôn: ghi_chu_kiem_lai.0: Input should be a valid string; ghi_chu_kiem_lai.2: Input should be a valid string"
        );
        // ngày kiểm lại: mẫu rồi mới ngày thật (năm, tháng, ngày); chữ toàn chiều rộng khớp mẫu nhưng fromisoformat từ chối
        for (ngay, cau) in [
            ("2026-1-5", "ngay_kiem_lai: String should match pattern '^\\d{4}-\\d{2}-\\d{2}$'"),
            ("2026-13-01", "ngay_kiem_lai: Value error, month must be in 1..12"),
            ("2026-02-30", "ngay_kiem_lai: Value error, day is out of range for month"),
            ("0000-01-01", "ngay_kiem_lai: Value error, year 0 is out of range"),
            ("1900-02-29", "ngay_kiem_lai: Value error, day is out of range for month"),
        ] {
            assert_eq!(
                loi_422(kiem_cau_hinh(&cau_hinh(&format!(r#"{{"ngay_kiem_lai": "{ngay}"}}"#)))),
                format!("Cấu hình VBDLIS không đúng khuôn: {cau}"),
                "{ngay}"
            );
        }
        assert_eq!(
            loi_422(kiem_cau_hinh(&cau_hinh(r#"{"ngay_kiem_lai": "２０２６-０１-１５"}"#))),
            "Cấu hình VBDLIS không đúng khuôn: ngay_kiem_lai: Value error, Invalid isoformat string: '２０２６-０１-１５'"
        );
        assert!(kiem_cau_hinh(&cau_hinh(r#"{"ngay_kiem_lai": "2024-02-29"}"#)).is_ok()); // năm nhuận
        assert!(kiem_cau_hinh(&cau_hinh(r#"{"ma_dvhc": "１２３４５"}"#)).is_ok()); // \d khớp chữ số toàn chiều rộng như re của Python
        // số phải đổi kiểu thì nhường Python (pydantic tự đổi "5" / 5.0 / true; ngoài i64; -1 là lỗi nhưng cũng nhường)
        for s in [
            r#"{"phien_ban_cau_hinh": "5"}"#,
            r#"{"phien_ban_cau_hinh": 5.0}"#,
            r#"{"phien_ban_cau_hinh": true}"#,
            r#"{"phien_ban_cau_hinh": 1.5}"#,
            r#"{"phien_ban_cau_hinh": "abc"}"#,
            r#"{"phien_ban_cau_hinh": -1}"#,
            r#"{"phien_ban_cau_hinh": null}"#,
            r#"{"phien_ban_cau_hinh": 1180591620717411303424}"#,
            r#"{"phien_ban_cau_hinh": [1]}"#,
        ] {
            assert!(matches!(kiem_cau_hinh(&cau_hinh(s)), Err(Loi::Nhuong(_))), "{s}");
        }
        assert_eq!(
            kiem_cau_hinh(&cau_hinh(r#"{"phien_ban_cau_hinh": 0}"#))
                .unwrap()
                .lay("phien_ban_cau_hinh"),
            &Jp::So("0".to_string())
        );
    }
}
