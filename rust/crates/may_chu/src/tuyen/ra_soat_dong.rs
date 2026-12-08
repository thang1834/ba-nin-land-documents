//! Bảng rà soát OCR trong CSDL — phần dùng chung của trang Rà soát (trung_tam/ra_soat.py, so_nen.cau, may_tho.ep_chay_lai_dang_mo):
//! đọc bản ghi `ra_soat_dong`, đổi sang "dòng bảng" của lõi (`loi::ui_core::ra_soat`, như `RS.dong_tu_ban_ghi`), dòng gửi app
//! (`RS.ra_dong`), câu ghi sổ nền, việc Ép chạy lại đang mở. Hai tuyến đọc GET /phien-ocr/{id}/ra-soat, /so-nen ở đây; tuyến ghi ở
//! `tuyen_ghi/ra_soat.rs`, khôi phục ở `tuyen_ghi/khoi_phuc.rs`.
//!
//! `V` có `Rc` nên không qua điểm chờ: đọc CSDL thành [`BanGhi`] (gửi được qua luồng), đổi sang `V` trong hàm đồng bộ rồi trả chữ JSON.
//! Dữ liệu dạng lạ (JSONB không phải dict, ngày không viết `yyyy-mm-dd`, số quá 18 chữ số trong mã dòng…) → nhường Python.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::py;
use loi::ui_core::gio::thanh_tap;
use loi::ui_core::ra_soat::{self as rs, DaLam, Rong};
use serde_json::Value;
use serde_json::value::RawValue;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ban_do::json;
pub(crate) use super::ban_do::json::J;
use super::dia_ban::DIA_CHI_2_CAP;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::xac_thuc::kiem_quyen;

pub const DOI_TUONG: &str = "ra_soat_dong";
/// ra_soat.KHONG_COT: cột dữ liệu bảng không có (may_tu_dong)
pub const KHONG_COT: &str = "_khong_cot";
/// ra_soat.COT_MAY
pub const COT_MAY: [&str; 6] = ["_phan_loai", "_rel", "_issues", "_file_gcn", "_file_gt", "_so_trang"];
/// ra_soat.REL_THEM_TAY
pub const REL_THEM_TAY: &str = "Dòng người kiểm thêm tay";
/// review.STATUSES (= mo_hinh.TRANG_THAI_RA_SOAT)
pub const STATUSES: [&str; 3] = ["Chưa kiểm", "Đã kiểm", "Loại bỏ"];
pub const STATUS_CHUA: &str = "Chưa kiểm";
const STATUS_DA: &str = "Đã kiểm";
const STATUS_LOAI: &str = "Loại bỏ";
/// bo_chay.BANG_MAC_DINH
pub const BANG_MAC_DINH: &str = "ra_soat.xlsx";
/// so_nen.LOAI_VIEC, GOM_GIAY, CAU_LOI; ui/core/so_nen.LOG
pub const LOAI_SO_NEN: &str = "cap_nhat_so";
pub const GOM_GIAY: i64 = 60;
pub const GOM_TOI_DA: i64 = 300;
const CAU_LOI_SO_NEN: &str = "Sổ theo dõi: lần ghi nền không chạy được — báo quản trị viên";
const LOG_SO_NEN: &str = "cap_nhat_so.log";
/// ui/core/so_nen._LY_DO
const LY_DO: [(&str, &str); 4] = [
    ("PermissionError", "sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi"),
    ("SoDaDoi", "sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi"),
    ("SoCauTrucCu", "sổ còn cấu trúc cũ — chạy Bước 1 (Phân loại) một lần"),
    ("chua_co_so", "chưa có sổ theo dõi (Bước 1 phân loại tạo sổ)"),
];
/// Mã loại đất của mẫu (ra_soat.ma_loai_dat_mau): đường dẫn tính từ thư mục đang chạy — cửa chạy ở gốc dự án như máy chủ Python.
const TEP_LOAI_DAT: &str = "data/templates/reference/land-classification-codes.json";
const NHUONG: Loi = Loi::Nhuong("dòng rà soát dạng lạ");

/// Các cột đọc của một bản ghi `ra_soat_dong` (JSONB lấy dạng chữ, đọc như json.loads).
macro_rules! cot_ban_ghi {
    () => {
        "id, phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri::text AS gia_tri, may::text AS may, phien_ban"
    };
}
pub(crate) use cot_ban_ghi;

/// Một bản ghi `ra_soat_dong` (mo_hinh.RaSoatDong).
#[derive(Clone)]
pub struct BanGhi {
    pub id: i64,
    pub phien_ocr_id: i64,
    pub bang: String,
    pub ma_dong: String,
    pub ma_ho_so: String,
    pub trang_thai: String,
    pub ghi_chu: String,
    pub gia_tri: J,
    pub may: J,
    pub phien_ban: i32,
}

impl BanGhi {
    pub fn doc(r: &PgRow) -> Kq<BanGhi> {
        let jsonb = |cot: &str| -> Kq<J> { json::doc(r.try_get::<String, _>(cot)?.as_bytes()) };
        Ok(BanGhi {
            id: r.try_get("id")?,
            phien_ocr_id: r.try_get("phien_ocr_id")?,
            bang: r.try_get("bang")?,
            ma_dong: r.try_get("ma_dong")?,
            ma_ho_so: r.try_get("ma_ho_so")?,
            trang_thai: r.try_get("trang_thai")?,
            ghi_chu: r.try_get("ghi_chu")?,
            gia_tri: jsonb("gia_tri")?,
            may: jsonb("may")?,
            phien_ban: r.try_get("phien_ban")?,
        })
    }

    /// `bg.may.get(KHONG_COT, ())` — danh sách chữ; dạng khác (chữ thì `in` thành so chuỗi con) → nhường.
    pub fn khong_cot(&self) -> Kq<Vec<&str>> {
        match self.may.lay(KHONG_COT) {
            None => Ok(Vec::new()),
            Some(J::Ds(ds)) => ds.iter().map(|x| x.chu().ok_or(NHUONG)).collect(),
            Some(_) => Err(NHUONG),
        }
    }

    /// RS.anh: ảnh đủ một dòng cho nhật ký.
    pub fn anh(&self) -> V {
        let mut t = Tu::default();
        t.dat("ma_dong", self.ma_dong.as_str());
        t.dat("ma_ho_so", self.ma_ho_so.as_str());
        t.dat("trang_thai", self.trang_thai.as_str());
        t.dat("ghi_chu", self.ghi_chu.as_str());
        t.dat("gia_tri", self.gia_tri.v());
        t.dat("may", self.may.v());
        V::Tu(t)
    }
}

// ------------------------------------------------------------------------------------------------------------ dòng bảng ↔ bản ghi
/// `date.fromisoformat` của chữ ngày bản Python ghi (`isoformat`): chỉ nhận `yyyy-mm-dd`; dạng khác → nhường.
fn ngay_iso(s: &str) -> Kq<Ngay> {
    let b = s.as_bytes();
    let so = |a: usize, z: usize| -> Option<i64> {
        let d = b.get(a..z)?;
        d.iter()
            .all(u8::is_ascii_digit)
            .then(|| std::str::from_utf8(d).ok()?.parse().ok())?
    };
    if b.len() != 10 || b.get(4) != Some(&b'-') || b.get(7) != Some(&b'-') {
        return Err(NHUONG);
    }
    match (so(0, 4), so(5, 7), so(8, 10)) {
        (Some(y), Some(m), Some(d)) if y >= 1 => Ngay::moi(y, m, d).ok_or(NHUONG),
        _ => Err(NHUONG),
    }
}

/// RS.giai_ma: giá trị trong JSONB → giá trị ô (ngày `{"ngay": …}`, None → '').
pub fn giai_ma(v: Option<&J>) -> Kq<V> {
    match v {
        None | Some(J::Rong) => Ok(V::from("")),
        Some(J::Tu(_)) => match v.and_then(|x| x.lay("ngay")) {
            Some(J::Chu(s)) => Ok(V::Ngay(ngay_iso(s)?)),
            _ => Err(NHUONG),
        },
        Some(J::Ds(_)) => Err(NHUONG),
        Some(x) => Ok(x.v()),
    }
}

/// RS.dong_tu_ban_ghi: dòng bảng như review.read_review(full=True).
pub fn dong(bg: &BanGhi) -> Kq<Tu> {
    if !matches!((&bg.gia_tri, &bg.may), (J::Tu(_), J::Tu(_))) {
        return Err(NHUONG);
    }
    let vang = bg.khong_cot()?;
    let mut d: Vec<(Cow<'static, str>, V)> = Vec::with_capacity(rs::DATA_COLUMNS.len() + 12);
    d.push(("_id".into(), V::from(bg.ma_dong.as_str())));
    d.push(("_ma_ho_so".into(), V::from(bg.ma_ho_so.as_str())));
    d.push(("_trang_thai".into(), V::from(bg.trang_thai.as_str())));
    d.push(("_ghi_chu_kiem".into(), V::from(bg.ghi_chu.as_str())));
    for (c, _) in rs::DATA_COLUMNS {
        if !vang.contains(&c) {
            d.push((c.into(), giai_ma(bg.gia_tri.lay(c))?));
        }
    }
    for k in COT_MAY {
        d.push((k.into(), bg.may.lay(k).map_or_else(|| V::from(""), J::v)));
    }
    let vang_o = match bg.may.lay("_yellow") {
        None => Vec::new(),
        Some(J::Ds(ds)) => {
            let mut co = HashSet::new();
            let mut ra = Vec::new();
            for x in ds {
                let s = x.chu().ok_or(NHUONG)?;
                if co.insert(s) {
                    ra.push(V::from(s));
                }
            }
            ra
        }
        Some(_) => return Err(NHUONG),
    };
    d.push(("_yellow".into(), thanh_tap(vang_o)));
    Ok(Tu(d))
}

pub fn cac_dong(ds: &[BanGhi]) -> Kq<Vec<V>> {
    ds.iter().map(|b| Ok(V::Tu(dong(b)?))).collect()
}

/// RS.ra_dong: dòng gửi app (ra_soat.dong_json) + id, phien_ban của bản ghi. `cung`: dòng bảng mọi bản ghi cùng hồ sơ.
pub fn ra_dong(bg: &BanGhi, cung: &[V]) -> Kq<Tu> {
    let mut t = rs::dong_json(&dong(bg)?, cung)?;
    t.0.push(("id".into(), V::So(bg.id)));
    t.0.push(("phien_ban".into(), V::So(i64::from(bg.phien_ban))));
    Ok(t)
}

/// `json.dumps(…, separators=(',', ':'), ensure_ascii=False)` như JSONResponse.
pub fn chu_json(v: &V) -> Kq<String> {
    String::from_utf8(json::in_ra(v)?).map_err(|_| NHUONG)
}

/// Chữ JSON (cột JSONB dạng chữ) → J, đọc như json.loads.
pub fn doc_json(s: &str) -> Kq<J> {
    json::doc(s.as_bytes())
}

pub fn tho(s: String) -> Kq<Box<RawValue>> {
    RawValue::from_string(s).map_err(|_| NHUONG)
}

/// Chữ số `\d+` (kể cả chữ số Unicode, int() đọc được) → số; không phải dãy chữ số → None; quá 18 chữ số → nhường.
fn so_d(s: &str) -> Kq<Option<i64>> {
    if s.is_empty() || !s.chars().all(py::la_d) {
        return Ok(None);
    }
    py::so_nguyen(s).map(Some).ok_or(NHUONG)
}

/// RS._thu_tu: theo mã hồ sơ, dòng máy đọc #n trước, dòng thêm tay #tay<n> sau (`re.fullmatch(r'.*#(tay)?(\d+)')`).
fn thu_tu(ma_dong: &str) -> Kq<(u8, i64)> {
    let Some((dau, duoi)) = ma_dong.rsplit_once('#') else {
        return Ok((2, 0));
    };
    if dau.contains('\n') {
        return Ok((2, 0));
    }
    if let Some(n) = so_d(duoi)? {
        return Ok((0, n));
    }
    match duoi.strip_prefix("tay").map(so_d).transpose()?.flatten() {
        Some(n) => Ok((1, n)),
        None => Ok((2, 0)),
    }
}

fn sap_xep(ds: Vec<BanGhi>) -> Kq<Vec<BanGhi>> {
    let mut co_khoa = ds.into_iter().map(|b| Ok((thu_tu(&b.ma_dong)?, b))).collect::<Kq<Vec<_>>>()?;
    co_khoa.sort_by(|(x, a), (y, b)| (&a.ma_ho_so, x, &a.ma_dong).cmp(&(&b.ma_ho_so, y, &b.ma_dong)));
    Ok(co_khoa.into_iter().map(|x| x.1).collect())
}

/// RS.ma_dong_tay: ID dòng thêm tay kế tiếp của hồ sơ — số lớn nhất + 1.
pub fn ma_dong_tay<'a>(ma_ho_so: &str, cac: impl Iterator<Item = &'a str>) -> Kq<String> {
    let dau = format!("{ma_ho_so}#tay");
    let mut lon = 0;
    for k in cac {
        if let Some(n) = k.strip_prefix(&dau).map(so_d).transpose()?.flatten() {
            lon = lon.max(n);
        }
    }
    Ok(format!("{dau}{}", lon.checked_add(1).ok_or(NHUONG)?))
}

/// RS.ma_hoa: giá trị ô → giá trị JSONB; None = ô trống (không lưu).
pub fn ma_hoa(v: &V) -> Kq<Option<V>> {
    Ok(match v.that() {
        V::Ngay(n) => {
            let mut t = Tu::default();
            t.dat("ngay", n.iso());
            Some(V::Tu(t))
        }
        V::Rong => None,
        V::Chu(s) if s.is_empty() => None,
        x @ (V::So(_) | V::Thuc(_)) => Some(x.clone()),
        x @ (V::Chu(_) | V::Dung(_)) => Some(V::Chu(x.str()?)),
        _ => return Err(NHUONG),
    })
}

/// RS.gia_tri_tu_dong
pub fn gia_tri_tu_dong(d: &Tu) -> Kq<V> {
    let mut t = Tu::default();
    for (c, _) in rs::DATA_COLUMNS {
        if let Some(m) = ma_hoa(d.lay(c).unwrap_or(&V::Rong))? {
            t.0.push((c.into(), m));
        }
    }
    Ok(V::Tu(t))
}

// ------------------------------------------------------------------------------------------------------------ đọc CSDL
pub async fn mot(kn: &mut PgConnection, id: i64) -> Kq<Option<BanGhi>> {
    let r = sqlx::query(concat!("SELECT ", cot_ban_ghi!(), " FROM ra_soat_dong WHERE id = $1"))
        .bind(id)
        .fetch_optional(kn)
        .await?;
    r.as_ref().map(BanGhi::doc).transpose()
}

/// RS.cung_ho_so: mọi dòng cùng hồ sơ trong bảng của `bg`. khoa: giữ khóa các dòng tới hết giao dịch rồi ĐỌC LẠI (câu khóa chờ người
/// trước commit nhưng không thấy dòng họ vừa thêm).
pub async fn cung_ho_so(kn: &mut PgConnection, bg: &BanGhi, khoa: bool) -> Kq<Vec<BanGhi>> {
    if khoa {
        sqlx::query("SELECT id FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2 AND ma_ho_so = $3 FOR UPDATE")
            .bind(bg.phien_ocr_id)
            .bind(&bg.bang)
            .bind(&bg.ma_ho_so)
            .fetch_all(&mut *kn)
            .await?;
    }
    let ds = sqlx::query(concat!(
        "SELECT ",
        cot_ban_ghi!(),
        " FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2 AND ma_ho_so = $3"
    ))
    .bind(bg.phien_ocr_id)
    .bind(&bg.bang)
    .bind(&bg.ma_ho_so)
    .fetch_all(kn)
    .await?;
    sap_xep(ds.iter().map(BanGhi::doc).collect::<Kq<_>>()?)
}

/// RS.doc_bang
pub async fn doc_bang(kn: &mut PgConnection, phien_ocr_id: i64, bang: &str) -> Kq<Vec<BanGhi>> {
    let ds = sqlx::query(concat!(
        "SELECT ",
        cot_ban_ghi!(),
        " FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2"
    ))
    .bind(phien_ocr_id)
    .bind(bang)
    .fetch_all(kn)
    .await?;
    sap_xep(ds.iter().map(BanGhi::doc).collect::<Kq<_>>()?)
}

// MẢNH GHÉP — `dong_hien_tai` + hàm phụ nó cần, để ghép vào
// `tuyen/ra_soat_dong.rs` (sau `doc_bang`).
//
// Khi ghép: đặt toàn bộ nội dung dưới đây vào cuối file `ra_soat_dong.rs`
// (sau `doc_bang`), và thêm `HashMap` vào dòng import
// `use std::collections::HashSet;` → `use std::collections::{HashMap, HashSet};`.
// Mọi tên dùng trong mảnh (`BanGhi`, `PhienOcr`, `Kq`, `Loi`, `NHUONG`,
// `cot_ban_ghi!`, `dong`, `KHONG_COT`, `rs::DATA_COLUMNS` / `DATE_COLS` /
// `NUM_COLS` / `TEXT_COLS` / `nam_sinh`, `py`, `Ngay`, `Tu`, `V`,
// `thanh_tap`, `doc_json`) đều đã có sẵn trong file đó.

/// `chia_gop.dong_hien_tai`: bảng chính lúc này → ([bản ghi], [dòng ở đúng
/// dạng đọc từ file], `{ID dòng: (bản ghi, dòng)}`).
///
/// `khoa=true`: giữ khóa mọi dòng của bảng tới hết giao dịch (lúc ghi kết
/// quả gộp) — MỘT câu `SELECT ... FOR UPDATE` rồi sắp theo `id` như bản
/// Python (`_dong_du_cot` sắp theo `id`, KHÁC `doc_bang` sắp theo `_thu_tu`).
///
/// Dòng ở dạng đọc từ file = `dong` (RS.dong_tu_ban_ghi) → điền cột `KHONG_COT`
/// từ `HoSo.ket_qua` → chuẩn hóa từng ô theo `_cell_value` + `_norm_read`
/// của `review.py` (xem `chuan_o`).
pub async fn dong_hien_tai(
    kn: &mut PgConnection,
    po: &PhienOcr,
    bang: &str,
    khoa: bool,
) -> Kq<(Vec<BanGhi>, Vec<Tu>, HashMap<String, (BanGhi, Tu)>)> {
    let cau = if khoa {
        format!(
            "SELECT {} FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2 FOR UPDATE ORDER BY id",
            cot_ban_ghi!()
        )
    } else {
        format!(
            "SELECT {} FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2 ORDER BY id",
            cot_ban_ghi!()
        )
    };
    // Câu SQL chỉ ghép danh sách cột cố định nội bộ (`cot_ban_ghi!()`), không có
    // input người dùng nên bọc `AssertSqlSafe` là an toàn.
    let ds: Vec<BanGhi> = sqlx::query(sqlx::AssertSqlSafe(cau))
        .bind(po.id)
        .bind(bang)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(BanGhi::doc)
        .collect::<Kq<_>>()?;
    let dong = dong_nhu_buoc_5(kn, po.id, &ds).await?;
    let mut theo_id = HashMap::new();
    for (bg, d) in ds.iter().zip(dong.iter()) {
        theo_id.insert(bg.ma_dong.clone(), (bg.clone(), d.clone()));
    }
    Ok((ds, dong, theo_id))
}

/// `bo_chay.dong_nhu_buoc_5`: `RS.doc_bang` (đã sắp theo `id` ở
/// `dong_hien_tai`) → `_dong_du_cot` (điền cột `KHONG_COT` từ `HoSo.ket_qua`,
/// ngày `D`/`J` dạng chuỗi → date) → `_norm_read` từng ô `DATA_COLUMNS`.
async fn dong_nhu_buoc_5(
    kn: &mut PgConnection,
    phien_ocr_id: i64,
    ds: &[BanGhi],
) -> Kq<Vec<Tu>> {
    let mut may_doc: Option<HashMap<String, Tu>> = None;
    let mut ra = Vec::with_capacity(ds.len());
    for bg in ds {
        let mut d = dong(bg)?;
        for c in bg.khong_cot()? {
            if may_doc.is_none() {
                may_doc = Some(may_doc_cua_bang(kn, phien_ocr_id).await?);
            }
            let v = may_doc
                .as_ref()
                .and_then(|m| m.get(bg.ma_dong.as_str()))
                .and_then(|m| m.lay(c))
                .cloned()
                .unwrap_or_else(|| V::from(""));
            d.0.push((Cow::Owned(c.to_string()), v));
        }
        // Chỉ chuẩn hóa cột đang có trong dòng (`if c in d` của bản Python) —
        // sau `_dong_du_cot` mọi cột `DATA_COLUMNS` đều có mặt (từ `gia_tri`
        // hoặc điền từ máy đọc), nên nhánh "thêm mới" không xảy ra.
        for (c, _) in rs::DATA_COLUMNS {
            if let Some((_, v)) = d.0.iter_mut().find(|(k, _)| k.as_ref() == c) {
                let v2 = chuan_o(c, v.clone())?;
                *v = v2;
            }
        }
        ra.push(d);
    }
    Ok(ra)
}

/// `may_doc_cua_bang` của file A2 (`tuyen_ghi/chia_gop.rs`): JSON hồ sơ
/// (`HoSo.ket_qua.rows`, mỗi dòng có `_id`) theo ID dòng — chỉ đọc khi bảng
/// có dòng thiếu cột (bảng cũ). Ngày `D`/`J` dạng chuỗi `yyyy-mm-dd` → date.
async fn may_doc_cua_bang(
    kn: &mut PgConnection,
    phien_ocr_id: i64,
) -> Kq<HashMap<String, Tu>> {
    let ds: Vec<(String, String)> =
        sqlx::query_as("SELECT ma, ket_qua::text FROM ho_so WHERE phien_ocr_id = $1")
            .bind(phien_ocr_id)
            .fetch_all(&mut *kn)
            .await?;
    let mut ra: HashMap<String, Tu> = HashMap::new();
    for (ma, chu) in ds {
        let j = doc_json(&chu)?;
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

/// `review._chu`: `''` nếu None, còn lại NFC + strip.
fn chu_cua(v: &V) -> Kq<String> {
    if v.rong() {
        Ok(String::new())
    } else {
        Ok(py::cat(&py::nfc(&v.str()?)).to_string())
    }
}

/// `review.sach`: bỏ ký tự điều khiển theo `ILLEGAL_CHARACTERS_RE` của
/// openpyxl (`\u{0}-\u{8}, \u{b}, \u{c}, \u{e}-\u{1f}, \u{7f}-\u{84},
/// \u{86}-\u{9f}`) — chỉ áp cho chuỗi.
fn sach(s: &str) -> String {
    s.chars()
        .filter(|c| {
            let n = *c as u32;
            !((0x00..=0x08).contains(&n)
                || n == 0x0b
                || n == 0x0c
                || (0x0e..=0x1f).contains(&n)
                || (0x7f..=0x84).contains(&n)
                || (0x86..=0x9f).contains(&n))
        })
        .collect()
}

/// Ngày từ chuỗi theo `ocr.validate.ngay`: `dd/mm/yyyy` (ngày/tháng 1-2 chữ
/// số, khoảng trắng quanh `/`) hoặc `yyyy-mm-dd`; khác → None.
fn ngay_tu_chu(s: &str) -> Option<Ngay> {
    let s = py::cat(s);
    if s.contains('/') {
        let mut p = s.split('/');
        let (d, m, y) = (p.next()?, p.next()?, p.next()?);
        if p.next().is_some() {
            return None;
        }
        let (d, m, y) = (
            py::cat(d).parse::<u32>().ok()?,
            py::cat(m).parse::<u32>().ok()?,
            py::cat(y).parse::<i64>().ok()?,
        );
        Ngay::moi(y, m.into(), d.into())
    } else {
        loi::ngay::ngay(s)
    }
}

/// `review._cell_value(c, v)`: giá trị ô thô → giá trị đã đổi kiểu theo cột.
/// Thứ tự trong `dong_nhu_buoc_5` là `_norm_read(c, sach(_cell_value(c, d[c])))`
/// — `sach` áp SAU `_cell_value`; `chuan_o` dưới đây làm đúng thứ tự đó.
fn chuan_o(c: &str, v: V) -> Kq<V> {
    // _cell_value
    let v = if v.trong() {
        V::Rong
    } else if rs::DATE_COLS.contains(&c) {
        match &v {
            V::Ngay(_) => v,
            // `review._cell_value`: ngày → datetime; còn lại `nam_sinh(v)` trước
            // (năm trơn '1955' giữ nguyên chuỗi năm — KHÔNG thử đọc ngày đủ trước
            // rồi bỏ khi không đọc được, như bản cũ làm), rồi J giữ chữ thô,
            // D bỏ. `_norm_read` phía dưới mới đổi chữ ngày đủ → date.
            _ => {
                let nam = rs::nam_sinh(&v);
                if !nam.is_empty() {
                    V::Chu(nam)
                } else if c == "J" {
                    let t = chu_cua(&v)?;
                    if t.is_empty() {
                        V::Rong
                    } else {
                        V::Chu(t)
                    }
                } else {
                    V::Rong
                }
            }
        }
    } else if rs::NUM_COLS.contains(&c) {
        match &v {
            V::So(n) => V::Thuc(*n as f64),
            V::Thuc(_) => v,
            V::Chu(s) => {
                // `float()` của Python nhận cả "1_0", "nan", "inf" — `parse`
                // của Rust không; các chuỗi đó không xảy ra ở ô số rà soát.
                match py::cat(s).parse::<f64>() {
                    Ok(x) if x.is_finite() => V::Thuc(x),
                    _ => V::Rong,
                }
            }
            _ => V::Rong,
        }
    } else {
        V::Chu(chu_cua(&v)?)
    };
    // sach (chỉ chuỗi)
    let v = match v {
        V::Chu(s) => V::Chu(sach(&s)),
        v => v,
    };
    // _norm_read
    Ok(match v {
        V::Rong => V::from(""),
        V::Ngay(_) => v,
        V::Thuc(x) => V::Thuc(x),
        V::So(n) => V::Thuc(n as f64),
        V::Chu(s) => {
            if rs::DATE_COLS.contains(&c) {
                if c == "J" {
                    match rs::nam_sinh(&V::Chu(s.clone())) {
                        s2 if !s2.is_empty() => V::Chu(s2),
                        _ => match ngay_tu_chu(&s) {
                            Some(ng) => V::Ngay(ng),
                            None => V::Chu(s),
                        },
                    }
                } else {
                    V::Chu(rs::nam_sinh(&V::Chu(s)))
                }
            } else if rs::NUM_COLS.contains(&c) {
                match py::cat(&s).parse::<f64>() {
                    Ok(x) if x.is_finite() => V::Thuc(x),
                    _ => V::from(""),
                }
            } else if rs::TEXT_COLS.contains(&c) {
                // chữ bỏ đuôi `.0` nếu toàn số
                let t = s.strip_suffix(".0").unwrap_or(&s);
                if !t.is_empty()
                    && t.bytes().all(|b| b.is_ascii_digit())
                    && t.parse::<f64>().is_ok()
                {
                    V::Chu(t.to_string())
                } else {
                    V::Chu(s)
                }
            } else {
                V::Chu(s)
            }
        }
        v => v,
    })
}

/// Tên các bảng của phiên (RS.cac_bang): ra_soat.xlsx trước, còn lại theo tên.
pub async fn cac_bang(kn: &mut PgConnection, phien_ocr_id: i64) -> Kq<Vec<String>> {
    let mut ds: Vec<String> = sqlx::query_scalar("SELECT DISTINCT bang FROM ra_soat_dong WHERE phien_ocr_id = $1")
        .bind(phien_ocr_id)
        .fetch_all(kn)
        .await?;
    ds.sort_by(|a, b| (a != BANG_MAC_DINH, a).cmp(&(b != BANG_MAC_DINH, b)));
    Ok(ds)
}

/// Phiên OCR (mo_hinh.PhienOcr) — phần các tuyến rà soát cần.
pub struct PhienOcr {
    pub id: i64,
    pub dia_ban_id: i64,
    pub ma: String,
    /// manifest và tong_ket đều có (so_nen.bat: Bước 5 cần) — JSON null cũng là không có, như SQLAlchemy đọc.
    co_tong_ket: bool,
}

pub async fn phien_ocr(kn: &mut PgConnection, id: i64) -> Kq<Option<PhienOcr>> {
    let r = sqlx::query(
        "SELECT id, dia_ban_id, ma, coalesce(jsonb_typeof(manifest) <> 'null' AND jsonb_typeof(tong_ket) <> 'null', false) AS co
           FROM phien_ocr WHERE id = $1",
    )
    .bind(id)
    .fetch_optional(kn)
    .await?;
    r.map(|r| {
        Ok(PhienOcr {
            id: r.try_get("id")?,
            dia_ban_id: r.try_get("dia_ban_id")?,
            ma: r.try_get("ma")?,
            co_tong_ket: r.try_get("co")?,
        })
    })
    .transpose()
}

// ------------------------------------------------------------------------------------------------------------ sổ nền, Ép chạy lại
/// so_nen.khoa: `khoa_trung` của việc ghi sổ của (phiên, bảng), 200 ký tự đầu.
pub fn khoa_so_nen(phien_ocr_id: i64, bang: &str) -> String {
    format!("so_nen:{phien_ocr_id}:{bang}").chars().take(200).collect()
}

/// so_nen.bat: phiên có ghi sổ nền không (địa bàn đã có sổ trong CSDL, phiên có tổng kết Bước 4).
pub async fn bat_so_nen(kn: &mut PgConnection, po: &PhienOcr) -> Kq<bool> {
    if !po.co_tong_ket {
        return Ok(false);
    }
    Ok(
        sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM theo_doi_thua WHERE dia_ban_id = $1)")
            .bind(po.dia_ban_id)
            .fetch_one(kn)
            .await?,
    )
}

/// so_nen.cau: câu ghi sổ nền cho thanh trạng thái trang Rà soát; None khi phiên không ghi sổ nền hay chưa có lần ghi nào.
pub async fn cau_so_nen(kn: &mut PgConnection, po: &PhienOcr, bang: &str) -> Kq<Option<String>> {
    if !bat_so_nen(&mut *kn, po).await? {
        return Ok(None);
    }
    let v = sqlx::query(
        "SELECT trang_thai, ket_qua::text AS ket_qua FROM viec
          WHERE dia_ban_id = $1 AND loai = $2 AND phien_ocr_id = $3 AND khoa_trung = $4 ORDER BY id DESC LIMIT 1",
    )
    .bind(po.dia_ban_id)
    .bind(LOAI_SO_NEN)
    .bind(po.id)
    .bind(khoa_so_nen(po.id, bang))
    .fetch_optional(kn)
    .await?;
    let Some(v) = v else { return Ok(None) };
    let trang_thai: String = v.try_get("trang_thai")?;
    if trang_thai == "loi" {
        return Ok(Some(CAU_LOI_SO_NEN.into()));
    }
    let ket_qua: Option<String> = v.try_get("ket_qua")?;
    let c = cau_trang_thai(&trang_thai, ket_qua.as_deref())?;
    Ok(c.map(|c| if c.contains(LOG_SO_NEN) { CAU_LOI_SO_NEN.into() } else { c }))
}

/// `bool(v)`
fn dung(v: &J) -> bool {
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

/// `str(v)` của giá trị đơn; danh sách / dict → nhường.
fn str_py(v: &J) -> Kq<String> {
    Ok(match v {
        J::Rong => "None".into(),
        J::Dung(b) => if *b { "True" } else { "False" }.into(),
        J::So(n) => n.to_string(),
        J::Thuc(x) => py::repr(*x),
        J::Chu(s) => s.to_string(),
        J::Ds(_) | J::Tu(_) => return Err(NHUONG),
    })
}

/// `x.get(k)` của dict
fn lay<'a>(t: &'a J, k: &str) -> &'a J {
    t.lay(k).unwrap_or(&J::Rong)
}

/// `v or {}` rồi dùng như dict: dict (kể cả rỗng) hay giá trị sai; giá trị đúng mà không phải dict → nhường (Python lỗi).
fn dict_hoac_rong(v: &J) -> Kq<&J> {
    match v {
        J::Tu(_) => Ok(v),
        x if !dung(x) => Ok(&J::Rong),
        _ => Err(NHUONG),
    }
}

/// ui/core/so_nen.cau_trang_thai (tt của so_nen.cau: chỉ đang chạy / chờ, không lỗi, mã thoát 0).
fn cau_trang_thai(trang_thai: &str, ket_qua: Option<&str>) -> Kq<Option<String>> {
    if trang_thai == "dang_lam" {
        return Ok(Some("Sổ theo dõi: đang ghi…".into()));
    }
    if trang_thai == "cho" {
        return Ok(Some(format!("Sổ theo dõi: ghi sau {GOM_GIAY} giây kể từ lần lưu cuối")));
    }
    let kq = ket_qua.map(|s| json::doc(s.as_bytes())).transpose()?.unwrap_or(J::Rong);
    let tom_tat = lay(dict_hoac_rong(&kq)?, "tom_tat");
    if !dung(tom_tat) {
        return Ok(None);
    }
    if !matches!(tom_tat, J::Tu(_)) {
        return Err(NHUONG);
    }
    let gio = match lay(tom_tat, "thoi_gian") {
        x if !dung(x) => String::new(),
        x => str_py(x)?.chars().skip(11).take(5).collect(),
    };
    let so = dict_hoac_rong(lay(tom_tat, "cap_nhat_so"))?;
    let cho = match lay(tom_tat, "ho_so_cho") {
        x if !dung(x) => 0,
        J::Ds(d) => d.len(),
        J::Tu(t) => t.len(),
        J::Chu(s) => s.chars().count(),
        _ => return Err(NHUONG),
    };
    let duoi = if cho > 0 {
        format!(" · {cho} hồ sơ chờ kiểm hết dòng")
    } else {
        String::new()
    };
    let ly_do = |k: &str| LY_DO.iter().find(|x| x.0 == k).map(|x| x.1);
    if dung(lay(so, "loi")) {
        let ten = str_py(lay(so, "loi"))?;
        let ten = ten.split(':').next().unwrap_or_default();
        let ly = ly_do(ten).map_or_else(|| format!("xem log/{LOG_SO_NEN}"), str::to_string);
        return Ok(Some(format!("Sổ theo dõi {gio}: không ghi được, {ly}{duoi}")));
    }
    let bo_qua = lay(so, "bo_qua");
    if dung(bo_qua) {
        if bo_qua.chu() == Some("khong_co_dong") {
            return Ok(Some(format!("Sổ theo dõi {gio}: chưa có hồ sơ nào kiểm hết dòng{duoi}")));
        }
        let ly = match bo_qua.chu().and_then(ly_do) {
            Some(l) => l.to_string(),
            None => str_py(bo_qua)?,
        };
        return Ok(Some(format!("Sổ theo dõi {gio}: {ly}")));
    }
    let danh_dau = so.lay("danh_dau").map_or_else(|| Ok("0".into()), str_py)?;
    let mut phan = vec![format!("{danh_dau} thửa đánh dấu")];
    for (k, chu) in [
        ("da_co", "đã có từ trước"),
        ("them", "thêm vào HỒ SƠ OCR"),
        ("khong_co", "không có trong sổ"),
        ("thieu_vw", "dòng thiếu V/W"),
        ("xung_dot", "thửa đã có mã khác"),
    ] {
        let v = lay(so, k);
        if dung(v) {
            phan.push(format!("{} {chu}", str_py(v)?));
        }
    }
    Ok(Some(format!("Sổ theo dõi {gio}: {}{duoi}", phan.join(", "))))
}

/// Việc OCR Ép chạy lại đang mở (may_tho.ep_chay_lai_dang_mo); bảng đã cất (`…_cu_…`) không bị thay nên không tính.
pub struct EpChayLai {
    pub id: i64,
    pub dang_lam: bool,
}

pub async fn ep_chay_lai(kn: &mut PgConnection, po: &PhienOcr, bang: &str) -> Kq<Option<EpChayLai>> {
    if bang.contains("_cu_") {
        return Ok(None);
    }
    let r = sqlx::query(
        "SELECT id, trang_thai FROM viec WHERE dia_ban_id = $1 AND loai = 'ocr' AND khoa_trung = $2
            AND trang_thai IN ('cho', 'dang_lam') AND tham_so ->> 'ghi_de' = 'true' ORDER BY id DESC LIMIT 1",
    )
    .bind(po.dia_ban_id)
    .bind(format!("ocr:{}", po.ma))
    .fetch_optional(kn)
    .await?;
    r.map(|r| {
        Ok(EpChayLai {
            id: r.try_get("id")?,
            dang_lam: r.try_get::<String, _>("trang_thai")? == "dang_lam",
        })
    })
    .transpose()
}

/// 423 `dang_ep_chay_lai` của may_tho.chan_khi_ep_chay_lai: {loi, ma, viec: V.ra_viec(v)} (thứ tự khóa của bản Python).
pub async fn than_423(kn: &mut PgConnection, v: &EpChayLai) -> Kq<Vec<u8>> {
    #[derive(serde::Serialize)]
    struct Than {
        loi: String,
        ma: &'static str,
        viec: super::viec::Viec,
    }
    let r = sqlx::query(super::viec::MOT).bind(v.id).fetch_one(kn).await?;
    let than = Than {
        loi: cau_ep_chay_lai(v.dang_lam),
        ma: "dang_ep_chay_lai",
        viec: super::viec::ra_viec(&r)?,
    };
    serde_json::to_vec(&than).map_err(|_| NHUONG)
}

/// viec.ra_viec của một việc (dữ liệu sự kiện khi tạo việc).
pub async fn viec_json(kn: &mut PgConnection, id: i64) -> Kq<Box<RawValue>> {
    let r = sqlx::query(super::viec::MOT).bind(id).fetch_one(kn).await?;
    tho(serde_json::to_string(&super::viec::ra_viec(&r)?).map_err(|_| NHUONG)?)
}

/// lich_su_doc.hien_o: giá trị thô (dạng truoc / sau của lich_su) của một ô rà soát → chữ như trên form (bản của tuyến lịch sử).
pub fn hien_o(cot: &str, v: &J) -> Kq<String> {
    super::lich_su::hien_o(cot, &crate::json_py::J::doc(&chu_json(&v.v())?)?)
}

/// lich_su_doc.cot_ra_soat: (cột, tên) của ô người sửa được.
pub fn cot_ra_soat() -> Vec<(&'static str, &'static str)> {
    super::lich_su::cot_ra_soat().collect()
}

/// routers/ra_soat._ten: họ tên, không có thì phần trước @ của email.
pub fn ten_nguoi(ho_ten: &str, email: &str) -> String {
    super::chung::ten_nguoi(ho_ten, email)
}

/// may_tho.cau_ep_chay_lai
pub fn cau_ep_chay_lai(dang_lam: bool) -> String {
    let dau = if dang_lam {
        "Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)"
    } else {
        "Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại)"
    };
    format!(
        "{dau} — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó."
    )
}

// ------------------------------------------------------------------------------------------------------------ GET
async fn phien_duoc_xem(yc: &YeuCau<'_>) -> Kq<(crate::csdl::KetNoi, PhienOcr, String)> {
    let id = yc.id()?;
    let bang = yc.truy_van().chu("bang")?.unwrap_or_default().to_string();
    if bang.contains('\0') {
        return Err(Loi::Nhuong("tên bảng có NUL"));
    }
    let (mut kn, ai) = yc.vao().await?;
    let po = phien_ocr(&mut kn, id).await?.ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    kiem_quyen(&mut kn, &ai, po.dia_ban_id, false).await?;
    Ok((kn, po, bang))
}

/// GET /api/v1/phien-ocr/{id}/so-nen
pub async fn so_nen(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(serde::Serialize)]
    struct Ra {
        cau: Option<String>,
    }
    let (mut kn, po, bang) = phien_duoc_xem(yc).await?;
    let bang = if bang.is_empty() { BANG_MAC_DINH } else { &bang };
    let cau = cau_so_nen(&mut kn, &po, bang).await?;
    kn.tra(&Ra { cau }).await
}

/// Một dòng của danh sách đã làm: (dòng, mã, khóa mã, tờ_thửa, chủ, địa chỉ).
type DongDaLam = (i32, String, Option<String>, Option<String>, Option<String>, Option<String>);

/// Danh sách đã làm của địa bàn (so_sach.doc_da_lam): tên + các dòng theo số dòng.
struct DaLamTho {
    ten: String,
    dong: Vec<DongDaLam>,
}

async fn doc_da_lam(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Option<DaLamTho>> {
    let Some(ten) = sqlx::query_scalar::<_, String>("SELECT ten FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Ok(None);
    };
    let dong = sqlx::query_as("SELECT dong, ma, khoa_ma, to_thua, chu, dia_chi FROM da_lam_dong WHERE dia_ban_id = $1 ORDER BY dong")
        .bind(dia_ban_id)
        .fetch_all(kn)
        .await?;
    Ok(Some(DaLamTho { ten, dong }))
}

/// Phần đọc CSDL của bảng rà soát; tính ở [`than_bang`].
struct ThoBang {
    po: PhienOcr,
    ten: String,
    cac: Vec<String>,
    su_kien_id: i64,
    ds: Vec<BanGhi>,
    da_lam: Option<DaLamTho>,
    ma_xa: String,
    thon: Vec<String>,
    xa: String,
    tinh: String,
    so_nen: Option<String>,
    canh_bao: String,
    loai_dat: Vec<String>,
}

/// ra_soat.ma_loai_dat_mau (nhan.ma_loai_dat_tu_json): mã 3 chữ hoa của nhánh 'A'. Không đọc được tệp → nhường (bản Python có tệp).
fn ma_loai_dat_mau() -> Kq<Vec<String>> {
    fn di(n: &Value, ra: &mut Vec<String>) {
        match n {
            Value::Object(o) => {
                if let Some(Value::String(c)) = o.get("code")
                    && c.chars().count() == 3
                    && c.chars().any(char::is_uppercase)
                    && !c.chars().any(char::is_lowercase)
                {
                    ra.push(c.clone());
                }
                o.values().for_each(|v| di(v, ra));
            }
            Value::Array(a) => a.iter().for_each(|v| di(v, ra)),
            _ => {}
        }
    }
    let chu = std::fs::read(TEP_LOAI_DAT).map_err(|_| Loi::Nhuong("không đọc được mã loại đất của mẫu"))?;
    let data: Value = serde_json::from_slice(&chu).map_err(|_| Loi::Nhuong("mã loại đất của mẫu hỏng"))?;
    let goc = match &data {
        Value::Object(o) => o.get("landClassificationCodes").unwrap_or(&data),
        x => x,
    };
    let goc = match goc {
        Value::Object(o) => o.get("A").unwrap_or(goc),
        x => x,
    };
    let mut ra = Vec::new();
    di(goc, &mut ra);
    ra.sort_unstable();
    ra.dedup();
    Ok(ra)
}

/// RS.dia_chi_thon: xã / tỉnh mới theo "dia_chi_2_cap" của địa bàn → config.DIA_CHI_2_CAP → tên có dấu của địa bàn.
pub(crate) fn xa_tinh(ma: &str, ten_xa: String, ten_tinh: String, cau_hinh: Option<&str>) -> Kq<(String, String)> {
    let ch = cau_hinh.map(|s| json::doc(s.as_bytes())).transpose()?.unwrap_or(J::Rong);
    let c = lay(dict_hoac_rong(&ch)?, "dia_chi_2_cap");
    if let J::Tu(t) = c {
        if t.is_empty() {
            return Ok((ten_xa, ten_tinh));
        }
        return Ok((str_py(lay(c, "xa_moi"))?, str_py(lay(c, "tinh_moi"))?));
    }
    Ok(match DIA_CHI_2_CAP.iter().find(|x| x.0 == ma) {
        Some(x) => (x.1.to_string(), x.2.to_string()),
        None => (ten_xa, ten_tinh),
    })
}

/// GET /api/v1/phien-ocr/{id}/ra-soat?bang=
pub async fn bang(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let (mut kn, po, hoi) = phien_duoc_xem(yc).await?;
    // đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    let su_kien_id: i64 = sqlx::query_scalar("SELECT coalesce(max(id), 0) FROM su_kien")
        .fetch_one(&mut *kn)
        .await?;
    let cac = cac_bang(&mut kn, po.id).await?;
    let Some(dau) = cac.first() else {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_bang",
            "Phiên này chưa có bảng rà soát trên máy chủ.",
            None,
        ));
    };
    let ten = if hoi.is_empty() { dau.clone() } else { hoi };
    if !cac.contains(&ten) {
        return Err(khong_co("Phiên này không có bảng rà soát tên đó."));
    }
    let ds = doc_bang(&mut kn, po.id, &ten).await?;
    let da_lam = if ds.is_empty() {
        None
    } else {
        doc_da_lam(&mut kn, po.dia_ban_id).await?
    };
    let db = sqlx::query("SELECT ma, ten_xa, ten_tinh, ma_xa, cau_hinh::text AS cau_hinh FROM dia_ban WHERE id = $1")
        .bind(po.dia_ban_id)
        .fetch_one(&mut *kn)
        .await?;
    let thon: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(po.dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    let so_nen = cau_so_nen(&mut kn, &po, &ten).await?;
    let canh_bao = ep_chay_lai(&mut kn, &po, &ten)
        .await?
        .map_or_else(String::new, |v| cau_ep_chay_lai(v.dang_lam));
    let ma: String = db.try_get("ma")?;
    let ch: Option<String> = db.try_get("cau_hinh")?;
    let (xa, tinh) = xa_tinh(&ma, db.try_get("ten_xa")?, db.try_get("ten_tinh")?, ch.as_deref())?;
    let ma_xa: Option<String> = db.try_get("ma_xa")?;
    let loai_dat = ma_loai_dat_mau()?;
    kn.tra(&()).await?; // trả kết nối về bể trước khi tính
    let t = ThoBang {
        po,
        ten,
        cac,
        su_kien_id,
        ds,
        da_lam,
        ma_xa: ma_xa.unwrap_or_default(),
        thon,
        xa,
        tinh,
        so_nen,
        canh_bao,
        loai_dat,
    };
    tokio::task::block_in_place(|| than_bang(&t))
}

fn tu(cap: Vec<(&'static str, V)>) -> V {
    V::Tu(Tu(cap.into_iter().map(|(k, v)| (Cow::Borrowed(k), v)).collect()))
}

fn ds_chu<S: AsRef<str>>(ds: &[S]) -> V {
    V::Ds(ds.iter().map(|s| V::from(s.as_ref())).collect())
}

fn than_bang(t: &ThoBang) -> Kq<Vec<u8>> {
    let dong = cac_dong(&t.ds)?;
    // dòng xếp theo mã hồ sơ trước: các dòng cùng hồ sơ liền nhau
    let mut ra_dong_ds = Vec::with_capacity(dong.len());
    let mut i = 0;
    while i < t.ds.len() {
        let ma = &t.ds[i].ma_ho_so;
        let het = t.ds[i..].iter().position(|b| &b.ma_ho_so != ma).map_or(t.ds.len(), |n| i + n);
        let cung = dong.get(i..het).ok_or(NHUONG)?;
        for (bg, d) in t.ds[i..het].iter().zip(cung) {
            let mut x = rs::dong_json(d.lay_tu()?, cung)?;
            x.0.push(("id".into(), V::So(bg.id)));
            x.0.push(("phien_ban".into(), V::So(i64::from(bg.phien_ban))));
            ra_dong_ds.push(V::Tu(x));
        }
        i = het;
    }
    let da_lam = if dong.is_empty() {
        V::Rong
    } else {
        da_lam(&dong, t.da_lam.as_ref())?
    };
    let dem = |tt: &str| t.ds.iter().filter(|b| b.trang_thai == tt).count();
    let (da, loai) = (dem(STATUS_DA), dem(STATUS_LOAI));
    let so = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
    let thon: Vec<&str> = t.thon.iter().map(String::as_str).collect();
    let dc_thon = rs::dia_chi_cac_thon(&thon, &t.xa, &t.tinh);
    let dc: Vec<&str> = dc_thon.iter().map(String::as_str).collect();
    let ma_khac: Vec<&str> = t.loai_dat.iter().map(String::as_str).collect();
    let mut co_dinh = Tu::default();
    for c in ["I", "R", "M", "N", "AB", "AG", "AL"] {
        let ds = rs::lua_chon(c, "", &[])?;
        co_dinh.dat(c, ds_chu(ds.get(1..).unwrap_or_default()));
    }
    let bo_cuc = |ddk| {
        V::Ds(
            rs::hang_form(ddk)
                .map(|(cot, rong)| {
                    let rong = rong.iter().map(|r| match r {
                        Rong::Phan(n) => V::So(*n),
                        Rong::Gian => V::from("stretch"),
                    });
                    V::Ds(vec![ds_chu(cot), V::Ds(rong.collect())])
                })
                .collect(),
        )
    };
    let mut ten_cot = Tu::default();
    for (c, ten) in rs::DATA_COLUMNS.iter().filter(|x| !x.0.starts_with('_')) {
        ten_cot.dat(c, *ten);
    }
    let than = tu(vec![
        (
            "phien",
            tu(vec![
                ("id", V::So(t.po.id)),
                ("ma", V::from(t.po.ma.as_str())),
                ("dia_ban_id", V::So(t.po.dia_ban_id)),
            ]),
        ),
        ("bang", V::from(t.ten.as_str())),
        ("cac_bang", ds_chu(&t.cac)),
        ("su_kien_id", V::So(t.su_kien_id)),
        ("dong", V::Ds(ra_dong_ds)),
        (
            "thong_ke",
            tu(vec![
                ("tong", so(dong.len())),
                ("da", so(da)),
                ("loai", so(loai)),
                ("chua", so(dong.len() - da - loai)),
            ]),
        ),
        (
            "goi_y",
            tu(vec![
                ("loai_dat", ds_chu(&rs::lua_chon_loai_dat("", &ma_khac, &rs::dem_loai_dat(&dong)?))),
                ("dia_chi", ds_chu(&rs::lua_chon_dia_chi(&dong, &dc)?)),
                ("co_dinh", V::Tu(co_dinh)),
                ("dia_chi_phien", V::from(rs::dia_chi_cua_phien(&t.po.ma, &thon, &dc))),
            ]),
        ),
        ("ma_xa", V::from(t.ma_xa.as_str())),
        ("so_nen", t.so_nen.as_deref().map_or(V::Rong, V::from)),
        ("canh_bao_phien", V::from(t.canh_bao.as_str())),
        ("da_lam", da_lam),
        ("ten_cot", V::Tu(ten_cot)),
        ("bo_cuc", tu(vec![("thuong", bo_cuc(false)), ("don", bo_cuc(true))])),
    ]);
    json::in_ra(&than)
}

trait LayTu {
    fn lay_tu(&self) -> Kq<&Tu>;
}

impl LayTu for V {
    fn lay_tu(&self) -> Kq<&Tu> {
        match self {
            V::Tu(t) => Ok(t),
            _ => Err(NHUONG),
        }
    }
}

/// `ra_soat.da_lam_cua_phien(dong, nguon=(dl, ''))` rồi dạng gửi app: ma thành [[mã, dòng]] theo mã, to_thua thành danh sách.
fn da_lam(dong: &[V], dl: Option<&DaLamTho>) -> Kq<V> {
    let (mut ma, mut to_thua) = (Tu::default(), Tu::default());
    if let Some(dl) = dl {
        let mut theo_ma: loi::ui_core::o::Dict<Vec<V>> = loi::ui_core::o::Dict::default();
        let mut theo_tt: loi::ui_core::o::Dict<Vec<V>> = loi::ui_core::o::Dict::default();
        for (so, m, khoa, tt, chu, dia_chi) in &dl.dong {
            let chu_hay = |x: &Option<String>| x.as_deref().map_or(V::Rong, V::from);
            let d = tu(vec![
                ("dong", V::So(i64::from(*so))),
                ("ma", V::from(m.as_str())),
                ("to_thua", V::from(tt.as_deref().unwrap_or_default())),
                ("chu", chu_hay(chu)),
                ("dia_chi", chu_hay(dia_chi)),
            ]);
            if let Some(k) = khoa.as_deref().filter(|k| !k.is_empty()) {
                theo_ma.mac_dinh(k, Vec::new).push(d.clone());
            }
            if let Some(k) = tt.as_deref().filter(|k| !k.is_empty()) {
                theo_tt.mac_dinh(k, Vec::new).push(d);
            }
        }
        ma = Tu(theo_ma.ds.into_iter().map(|(k, v)| (Cow::Owned(k), V::Ds(v))).collect());
        to_thua = Tu(theo_tt.ds.into_iter().map(|(k, v)| (Cow::Owned(k), V::Ds(v))).collect());
    }
    let nguon = dl.map(|d| DaLam {
        ten: &d.ten,
        ma: &ma,
        to_thua: &to_thua,
    });
    let kq = rs::da_lam_cua_phien(dong, nguon.as_ref(), &V::from(""))?;
    let lay_kq = |k: &str| kq.lay(k).cloned().ok_or(NHUONG);
    let mut cap: Vec<(String, V)> = match lay_kq("ma")? {
        V::Tu(t) => t.0.into_iter().map(|(k, v)| (k.into_owned(), v)).collect(),
        _ => return Err(NHUONG),
    };
    cap.sort_by(|a, b| a.0.cmp(&b.0));
    let ma_ds = cap.into_iter().map(|(k, v)| V::Ds(vec![V::Chu(k), v])).collect();
    let to_thua_ds = match lay_kq("to_thua")? {
        V::Ds(d) => d
            .into_iter()
            .map(|x| V::Ds(x.ds().map(<[V]>::to_vec).unwrap_or_default()))
            .collect(),
        _ => return Err(NHUONG),
    };
    Ok(tu(vec![
        ("ten", lay_kq("ten")?),
        ("canh_bao", lay_kq("canh_bao")?),
        ("ma", V::Ds(ma_ds)),
        ("to_thua", V::Ds(to_thua_ds)),
    ]))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn thu_tu_nhu_re_python() {
        assert_eq!(thu_tu("HS#3").unwrap(), (0, 3));
        assert_eq!(thu_tu("HS#tay12").unwrap(), (1, 12));
        assert_eq!(thu_tu("#7").unwrap(), (0, 7));
        assert_eq!(thu_tu("a#tay#2").unwrap(), (0, 2));
        assert_eq!(thu_tu("a\n#2").unwrap(), (2, 0));
        assert_eq!(thu_tu("a#x2").unwrap(), (2, 0));
        assert_eq!(thu_tu("a#tay").unwrap(), (2, 0));
        assert_eq!(thu_tu("HS#٣").unwrap(), (0, 3));
        assert!(thu_tu("HS#1234567890123456789").is_err());
    }

    #[test]
    fn ma_dong_tay_so_lon_nhat_cong_mot() {
        let ds = ["A#1", "A#tay2", "A#tay10", "B#tay99", "A#tayx"];
        assert_eq!(ma_dong_tay("A", ds.into_iter()).unwrap(), "A#tay11");
        assert_eq!(ma_dong_tay("B.", ds.into_iter()).unwrap(), "B.#tay1");
    }

    #[test]
    fn ngay_chi_dang_iso() {
        assert_eq!(ngay_iso("2026-02-28").unwrap().iso(), "2026-02-28");
        for s in ["2026-02-30", "20260228", "0000-01-01", "2026-2-28", "2026-02-2x"] {
            assert!(ngay_iso(s).is_err(), "{s}");
        }
    }

    #[test]
    fn cau_so_nen_nhu_python() {
        let c = |tt, kq| cau_trang_thai(tt, kq).unwrap();
        assert_eq!(c("dang_lam", None).as_deref(), Some("Sổ theo dõi: đang ghi…"));
        assert_eq!(c("cho", None).as_deref(), Some("Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối"));
        assert_eq!(c("xong", None), None);
        assert_eq!(c("xong", Some(r#"{"tom_tat": {}}"#)), None);
        let kq = r#"{"tom_tat": {"thoi_gian": "2026-11-23T08:09:10", "cap_nhat_so": {"danh_dau": 3, "them": 2, "xung_dot": 0},
                     "ho_so_cho": ["a", "b"]}}"#;
        assert_eq!(
            c("xong", Some(kq)).as_deref(),
            Some("Sổ theo dõi 08:09: 3 thửa đánh dấu, 2 thêm vào HỒ SƠ OCR · 2 hồ sơ chờ kiểm hết dòng")
        );
        let kq = r#"{"tom_tat": {"cap_nhat_so": {"loi": "SoDaDoi: x"}}}"#;
        assert_eq!(
            c("xong", Some(kq)).as_deref(),
            Some("Sổ theo dõi : không ghi được, sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi")
        );
        let kq = r#"{"tom_tat": {"cap_nhat_so": {"bo_qua": 5}}}"#;
        assert_eq!(c("huy", Some(kq)).as_deref(), Some("Sổ theo dõi : 5"));
        assert!(cau_trang_thai("xong", Some(r#"[1]"#)).is_err());
    }
}
