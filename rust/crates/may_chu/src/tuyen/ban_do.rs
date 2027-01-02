//! Trang Bản đồ (routers/ban_do.py + phần đọc của trung_tam/ban_do.py): tổng quan, một tờ, lớp tất cả tờ (bản gọn), Cần quy chủ, tìm
//! theo tên, thẻ thửa (tab Quy chủ), app điện thoại. Quy tắc trạng thái / ghép / GeoJSON / nhãn là của `loi::ui_core::ban_do` (bản Rust
//! của ui/core/ban_do.py); ở đây đọc CSDL, nhớ đệm ([`du_lieu`]) và dựng thân trả lời cùng byte với bản Python.
//!
//! Đọc CSDL ở phần async, mọi giá trị [`V`] chỉ sống trong phần tính đồng bộ (`block_in_place`, không qua điểm chờ): `V` không gửi
//! được qua luồng, và tính một lượt tất cả tờ không giữ luồng phục vụ yêu cầu khác.

pub(crate) mod du_lieu;
pub(crate) mod ghi;
pub(crate) mod json;

use std::collections::{HashMap, HashSet};
use std::io::Read as _;
use std::sync::Arc;

use hyper::StatusCode;
use loi::chu::chuan_tdp;
use loi::gia::{Tu, V};
use loi::py;
use loi::ui_core::ban_do as bd;
use loi::ui_core::o;
use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};

use super::{TruyVan, YeuCau};
use crate::csdl::KetNoi;
use crate::loi_api::{Kq, Loi, api};
use crate::xac_thuc::{Ai, dia_ban_duoc_xem};
use du_lieu::{DongB1, DuLieu, Moc};
use json::J;

const CACH_HAI_CAP: &str = "hai_cap";
const TEN_HAI_CAP: &str = "bản đồ các xã cũ";
const NHIEU_TO_TOI_DA: usize = 40;
const TIM_CHU_TOI_DA: usize = 200;
const CHUA_CO_BO: &str = "Chưa có bộ bản đồ nào trên máy chủ trung tâm — quản trị viên đẩy bản đồ lên bằng lệnh day_len.";
const O_QUY_CHU: [(&str, &str); 2] = [("chu", "Tên chủ"), ("ghi_chu", "Ghi chú")];
/// Ô tab Tiến độ đơn → cột (ban_do.O_TRANG_THAI_DON, 13/12/2026).
pub(crate) const O_TRANG_THAI_DON: [(&str, &str); 3] = [
    ("trang_thai", "Trạng thái đơn"),
    ("in_lai", "In lại"),
    ("ghi_chu_don", "Ghi chú đơn"),
];
/// Trạng thái đơn cho phép (ban_do.TRANG_THAI_DON).
pub(crate) const TRANG_THAI_DON: [&str; 7] = [
    "",
    "đã thu đơn",
    "đã thu hồi",
    "đã scan gcn",
    "đã kiểm, chưa ký",
    "bán",
    "đất đấu thầu",
];
/// In lại cho phép (ban_do.IN_LAI).
pub(crate) const IN_LAI: [&str; 3] = ["", "đã in", "chưa in"];
/// config.BAN_DO_BO_MAU
const BAN_DO_BO_MAU: [&str; 5] = ["#e53935", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa"];
/// ban_do.TRANG_THAI (thứ tự là thứ tự chú giải)
const TRANG_THAI: [(&str, &str); 8] = [
    ("Đã xác minh", "#2962ff"),
    ("Có chủ", "#00c853"),
    ("Chưa có chủ", "#ff9100"),
    ("Đất UBND", "#aa00ff"),
    ("Cần rà soát", "#e91e63"),
    ("Khác", "#8d6e63"),
    ("Không có trong danh sách phân loại", "#9e9e9e"),
    ("TDP khác", "#cfd8dc"),
];
/// config.SHEET_CONVERSION — bảng quy đổi tờ dự phòng khi địa bàn chưa khai "quy_doi_to"; test_cua_rust.py giữ khớp config.py.
const QUY_DOI_TO: &str = r#"{"bac_ninh/viet_yen":{"mac_dinh":[{"to_tu":1,"to_den":54,"cong":100},{"to_tu":55,"to_den":9999,"cong":0}]},"bac_ninh/cam_ly":{"xa_moi":"Cẩm Lý","thon_xa_cu":{"An Đức":"Đan Hội"},"xa_cu":[{"ten":"Cẩm Lý","to_tu":1,"to_den":250,"cong":0},{"ten":"Vũ Xá","to_tu":1,"to_den":47,"cong":129,"to_doi_thua":[130,131,132,133,134,135,136,137,138,147]},{"ten":"Đan Hội","to_tu":1,"to_den":74,"cong":176,"to_doi_thua":[226,227,228,230,231,232,234]}]}}"#;
/// dạng tờ của app điện thoại (trung_tam/ban_do.DT_DANG)
const DT_DANG: i64 = 2;

/// Lỗi của `loi` (dữ liệu dạng lạ, đầu vào không chắc làm trùng): Python trả lời.
fn nhuong<T>(r: loi::Kq<T>) -> Kq<T> {
    r.map_err(|_| Loi::Nhuong("lõi bản đồ nhường"))
}

fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// trung_tam/ban_do.trong: `str(v or '').strip()` phải có trong danh sách.
fn trong(v: &str, ds: &[&str], truong: &str, cau: &str) -> Kq<String> {
    let v = py::cat(v);
    if ds.contains(&v) {
        Ok(v.to_string())
    } else {
        Err(sai(truong, cau))
    }
}

const TAI_LAI: &str = "Không có trong danh sách — tải lại trang.";

/// Tính đồng bộ nặng (tạo / ghép / đóng gói nhiều tờ): không giữ luồng của bộ chạy async.
fn tinh<T>(f: impl FnOnce() -> T) -> T {
    tokio::task::block_in_place(f)
}

async fn xong(kn: KetNoi, than: Vec<u8>) -> Kq<Vec<u8>> {
    if let KetNoi::GiaoDich(gd) = kn {
        gd.commit().await?;
    }
    Ok(than)
}

// ------------------------------------------------------------------------------------------------------------ tham số
/// Tham số chữ như `Query(…, max_length=n)`: thiếu (khi bắt buộc), quá dài, lặp, giải mã % hỏng → Python (422 của pydantic).
fn tham<'a>(tv: &'a TruyVan, ten: &str, toi_da: usize, bat_buoc: bool) -> Kq<Option<&'a str>> {
    match tv.chu(ten)? {
        None if bat_buoc => Err(Loi::Nhuong("thiếu tham số")),
        Some(v) if v.chars().count() > toi_da || v.contains('\u{fffd}') => Err(Loi::Nhuong("tham số quá dài / mã hóa lạ")),
        x => Ok(x),
    }
}

fn tham_chu<'a>(tv: &'a TruyVan, ten: &str, toi_da: usize) -> Kq<&'a str> {
    Ok(tham(tv, ten, toi_da, false)?.unwrap_or_default())
}

fn tham_buoc<'a>(tv: &'a TruyVan, ten: &str, toi_da: usize) -> Kq<&'a str> {
    tham(tv, ten, toi_da, true)?.ok_or(Loi::Nhuong("thiếu tham số"))
}

// ------------------------------------------------------------------------------------------------------------ đọc CSDL
struct DiaBan {
    id: i64,
    ma: String,
    /// quy_doi(db): "quy_doi_to" của cau_hinh, không thì bảng của chương trình, không thì None
    quy_doi: J,
}

async fn vao(yc: &YeuCau<'_>) -> Kq<(KetNoi, Ai, DiaBan)> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let r = sqlx::query("SELECT ma, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    let ma: String = r.try_get("ma")?;
    let quy_doi = quy_doi(&ma, r.try_get("ch")?)?;
    Ok((kn, ai, DiaBan { id, ma, quy_doi }))
}

/// trung_tam/ban_do.quy_doi(db): "quy_doi_to" của cột cau_hinh (chữ JSON), không thì bảng của chương trình, không thì None.
pub(crate) fn quy_doi(ma: &str, cau_hinh: Option<String>) -> Kq<J> {
    let ch = match cau_hinh {
        Some(s) => json::doc(s.as_bytes())?,
        None => J::Rong,
    };
    let qd = match &ch {
        J::Rong => None,
        J::Tu(_) => ch.lay("quy_doi_to").filter(|v| matches!(v, J::Tu(_))).cloned(),
        _ => return Err(Loi::Nhuong("cau_hinh không phải dict")),
    };
    Ok(match qd {
        Some(q) => q,
        None => json::doc(QUY_DOI_TO.as_bytes())?.lay(ma).cloned().unwrap_or(J::Rong),
    })
}

/// xac_thuc.kiem_quyen(…, 'sua') không lỗi.
async fn sua_duoc(kn: &mut PgConnection, ai: &Ai, db: i64) -> Kq<bool> {
    if ai.la_admin() {
        return Ok(true);
    }
    let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
        .bind(ai.nguoi_id)
        .bind(db)
        .fetch_optional(kn)
        .await?;
    Ok(vai.as_deref() == Some("sua"))
}

async fn su_kien_id(kn: &mut PgConnection) -> Kq<i64> {
    Ok(sqlx::query_scalar("SELECT coalesce(max(id), 0) FROM su_kien").fetch_one(kn).await?)
}

/// cac_bo: bộ đang dùng theo thứ tự, bộ chính, tờ của từng bộ (xếp như paths.sap_xep_to), (mã bộ, tờ) → (id, sha256).
pub(crate) struct CacBo {
    /// (mã, tên, màu, xã cũ)
    pub(crate) bo: Vec<(String, String, String, Option<String>)>,
    pub(crate) chinh: Option<String>,
    pub(crate) theo_bo: Vec<Vec<String>>,
    tep: HashMap<(String, String), (i64, String)>,
}

impl CacBo {
    fn vi_tri(&self, ma: &str) -> Option<usize> {
        self.bo.iter().position(|b| b.0 == ma)
    }

    fn cua(&self, ma: &str) -> &[String] {
        self.vi_tri(ma).and_then(|i| self.theo_bo.get(i)).map_or(&[], Vec::as_slice)
    }

    fn mau(&self, ma: &str) -> &str {
        self.vi_tri(ma).and_then(|i| self.bo.get(i)).map_or("", |b| b.2.as_str())
    }

    /// `{'chinh', 'bo': {mã: {'ten', 'mau'[, 'xa_cu']}}}`
    pub(crate) fn v(&self) -> Tu {
        let mut cac = Tu::default();
        for (ma, ten, mau, xa_cu) in &self.bo {
            let mut b = Tu::default();
            b.dat("ten", ten.as_str());
            b.dat("mau", mau.as_str());
            if let Some(x) = xa_cu {
                b.dat("xa_cu", x.as_str());
            }
            o::dat(&mut cac, ma, V::Tu(b));
        }
        let mut t = Tu::default();
        t.dat("chinh", self.chinh.clone());
        t.dat("bo", V::Tu(cac));
        t
    }

    pub(crate) fn theo_bo_v(&self) -> Tu {
        let mut t = Tu::default();
        for ((ma, ..), ds) in self.bo.iter().zip(&self.theo_bo) {
            o::dat(&mut t, ma, V::from(ds.clone()));
        }
        t
    }

    /// ds_to: mọi tờ của mọi bộ, không lặp, xếp như paths.sap_xep_to.
    pub(super) fn ds_to(&self) -> Kq<Vec<String>> {
        let tap: HashSet<&String> = self.theo_bo.iter().flatten().collect();
        sap_xep_to(tap.into_iter().cloned().collect())
    }

    fn ten_bo(&self, ma: Option<&str>) -> String {
        match ma.and_then(|m| self.vi_tri(m)).and_then(|i| self.bo.get(i)) {
            Some(b) => b.1.clone(),
            None => ma.unwrap_or_default().to_string(),
        }
    }

    fn can_bo(&self) -> Kq<&str> {
        self.chinh
            .as_deref()
            .ok_or_else(|| api(StatusCode::CONFLICT, "chua_co_bo", CHUA_CO_BO, None))
    }
}

/// paths.sap_xep_to: số trước (theo giá trị), chữ sau (theo mã ký tự). Hai tờ cùng khóa ('01', '1') thì thứ tự tùy CSDL → nhường.
pub(super) fn sap_xep_to(mut ds: Vec<String>) -> Kq<Vec<String>> {
    let khoa = |s: &str| -> Kq<(bool, i64)> {
        if py::isdigit(s) {
            py::so_nguyen(s).map(|n| (false, n)).ok_or(Loi::Nhuong("số tờ lạ"))
        } else {
            Ok((true, 0))
        }
    };
    let mut k = Vec::with_capacity(ds.len());
    for s in ds.drain(..) {
        k.push((khoa(&s)?, s));
    }
    k.sort_by(|a, b| {
        a.0.cmp(&b.0)
            .then_with(|| if a.0.0 { a.1.cmp(&b.1) } else { std::cmp::Ordering::Equal })
    });
    if k.windows(2).any(|w| matches!(w, [a, b] if a.0 == b.0 && !a.0.0)) {
        return Err(Loi::Nhuong("hai tờ cùng số"));
    }
    Ok(k.into_iter().map(|x| x.1).collect())
}

pub(crate) async fn cac_bo(kn: &mut PgConnection, db: i64) -> Kq<CacBo> {
    let mut cb = CacBo {
        bo: Vec::new(),
        chinh: None,
        theo_bo: Vec::new(),
        tep: HashMap::new(),
    };
    let mut theo_id: HashMap<i64, usize> = HashMap::new();
    for r in
        sqlx::query("SELECT id, ma, ten, mau, xa_cu, chinh FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY thu_tu, id")
            .bind(db)
            .fetch_all(&mut *kn)
            .await?
    {
        let ma: String = r.try_get("ma")?;
        if cb.vi_tri(&ma).is_some() {
            return Err(Loi::Nhuong("hai bộ cùng mã"));
        }
        theo_id.insert(r.try_get("id")?, cb.bo.len());
        if r.try_get("chinh")? {
            cb.chinh = Some(ma.clone());
        }
        cb.bo.push((ma, r.try_get("ten")?, r.try_get("mau")?, r.try_get("xa_cu")?));
    }
    if cb.chinh.as_deref().is_none_or(|c| cb.vi_tri(c).is_none()) {
        cb.chinh = cb.bo.first().map(|b| b.0.clone());
    }
    let mut theo_bo: Vec<Vec<String>> = vec![Vec::new(); cb.bo.len()];
    if !theo_id.is_empty() {
        let ids: Vec<i64> = theo_id.keys().copied().collect();
        for r in sqlx::query("SELECT bo_id, so_to, id, sha256 FROM to_ban_do WHERE bo_id = ANY($1)")
            .bind(&ids)
            .fetch_all(&mut *kn)
            .await?
        {
            let i = theo_id.get(&r.try_get::<i64, _>("bo_id")?).copied().ok_or(Loi::Nhuong("bộ lạ"))?;
            let so_to: String = r.try_get("so_to")?;
            let ma = cb.bo.get(i).map(|b| b.0.clone()).unwrap_or_default();
            cb.tep.insert((ma, so_to.clone()), (r.try_get("id")?, r.try_get("sha256")?));
            if let Some(ds) = theo_bo.get_mut(i) {
                ds.push(so_to);
            }
        }
    }
    cb.theo_bo = theo_bo.into_iter().map(sap_xep_to).collect::<Kq<_>>()?;
    Ok(cb)
}

/// cac_tdp: TDP có phiên Bước 1 riêng, theo thứ tự TDP.
pub(crate) async fn cac_tdp(kn: &mut PgConnection, db: i64) -> Kq<Vec<String>> {
    Ok(
        sqlx::query_scalar("SELECT tdp FROM phan_loai_thua WHERE dia_ban_id = $1 AND tdp <> '' GROUP BY tdp ORDER BY min(thu_tu_tdp)")
            .bind(db)
            .fetch_all(kn)
            .await?,
    )
}

/// chon_tdp: '' = cả xã; TDP không có phiên Bước 1 riêng → 422.
async fn chon_tdp(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<String> {
    let tdp = py::cat(tdp);
    if tdp.is_empty() {
        return Ok(String::new());
    }
    let k = chuan_tdp(tdp);
    if let Some(t) = cac_tdp(kn, db).await?.into_iter().find(|t| chuan_tdp(t) == k) {
        return Ok(t);
    }
    // chữ thôn theo cấp địa bàn (#1677) như ban_do.choose_tdp: xã / chưa biết "Thôn", phường "TDP", đặc khu "Thôn / TDP"
    let cap = super::bao_cao_ngay::cap_xa(kn, db).await?.2;
    Err(sai(
        "tdp",
        &format!(
            "{} này không có kết quả Bước 1 riêng trên máy chủ trung tâm — tải lại trang.",
            loi::thon::chu_thon_dau(cap)
        ),
    ))
}

async fn moc(kn: &mut PgConnection, db: i64) -> Kq<Moc> {
    let r = sqlx::query(
        "SELECT p.n AS a, p.m AS b, q.n AS c, q.m AS d, s.n, s.m, s.t
           FROM (SELECT count(*) AS n, max(id) AS m FROM phan_loai_thua WHERE dia_ban_id = $1) p,
                (SELECT count(*) AS n, max(id) AS m FROM quy_chu_thua WHERE dia_ban_id = $1) q,
                (SELECT count(*) AS n, max(id) AS m, coalesce(sum(phien_ban), 0)::bigint AS t FROM quy_chu_sua WHERE dia_ban_id = $1) s",
    )
    .bind(db)
    .fetch_one(kn)
    .await?;
    Ok(Moc {
        phan_loai: (r.try_get("a")?, r.try_get("b")?),
        quy_chu: (r.try_get("c")?, r.try_get("d")?),
        sua: (r.try_get("n")?, r.try_get("m")?, r.try_get("t")?),
    })
}

pub(super) async fn ma_gia_tri(kn: &mut PgConnection, sql: &'static str, db: i64) -> Kq<Vec<(String, J)>> {
    let mut ra = Vec::new();
    for r in sqlx::query(sql).bind(db).fetch_all(kn).await? {
        ra.push((r.try_get("ma_to_thua")?, json::doc(r.try_get::<String, _>("gt")?.as_bytes())?));
    }
    Ok(ra)
}

/// du_lieu(phien, db, tdp): tdp đã qua chon_tdp.
async fn du_lieu(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<Arc<DuLieu>> {
    let m = moc(kn, db).await?;
    if let Some(d) = du_lieu::lay_dl(db, tdp, &m) {
        return Ok(d);
    }
    let khoa = du_lieu::khoa_tinh(db, tdp);
    let _giu = khoa.lock().await;
    if let Some(d) = du_lieu::lay_dl(db, tdp, &m) {
        return Ok(d); // lượt khác vừa tính xong cùng mốc
    }
    let b1 = match du_lieu::lay_b1(db, &m) {
        Some(b) => b,
        None => {
            let mut dong: Vec<DongB1> = Vec::new();
            for r in sqlx::query(
                "SELECT tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri::text AS gt FROM phan_loai_thua WHERE dia_ban_id = $1 ORDER BY thu_tu_tdp, id",
            )
            .bind(db)
            .fetch_all(&mut *kn)
            .await?
            {
                dong.push((
                    r.try_get("tdp")?,
                    r.try_get("thu_tu_tdp")?,
                    r.try_get("phien")?,
                    r.try_get("ma_to_thua")?,
                    json::doc(r.try_get::<String, _>("gt")?.as_bytes())?,
                ));
            }
            let b = Arc::new(tinh(|| du_lieu::nhom_b1(dong)));
            du_lieu::cat_b1(db, &m, Arc::clone(&b));
            b
        }
    };
    let qt = ma_gia_tri(
        kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_thua WHERE dia_ban_id = $1",
        db,
    )
    .await?;
    let qs = ma_gia_tri(
        kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_sua WHERE dia_ban_id = $1",
        db,
    )
    .await?;
    let d = Arc::new(tinh(|| du_lieu::tinh(m, tdp, &b1, &qt, &qs))?);
    du_lieu::cat_dl(db, Arc::clone(&d));
    Ok(d)
}

/// doc_to: JSON tờ (đã giải nén) theo id + sha256.
async fn doc_to(kn: &mut PgConnection, id: i64, sha: &str) -> Kq<Arc<Vec<u8>>> {
    if let Some(b) = du_lieu::lay_to(id, sha) {
        return Ok(b);
    }
    let nd: Vec<u8> = sqlx::query_scalar("SELECT noi_dung FROM to_ban_do WHERE id = $1")
        .bind(id)
        .fetch_one(kn)
        .await?;
    let b = tinh(|| {
        let mut b = Vec::new();
        // #1029: trần giải nén một tờ như ban_do.TRAN_TO_GIAI_NEN
        std::io::Read::take(&mut flate2::read::GzDecoder::new(nd.as_slice()), 64 * 1024 * 1024 + 1)
            .read_to_end(&mut b)
            .and_then(|_| {
                if b.len() > 64 * 1024 * 1024 {
                    Err(std::io::Error::new(std::io::ErrorKind::InvalidData, "tờ giải nén quá lớn"))
                } else {
                    Ok(b)
                }
            })
    })
    .map_err(|_| Loi::Nhuong("tờ không phải gzip"))?;
    let b = Arc::new(b);
    du_lieu::cat_to(id, sha, Arc::clone(&b));
    Ok(b)
}

/// mo_goi_to: dict có danh sách 'thua' — không thì bản Python báo lỗi.
fn to_v(b: &[u8]) -> Kq<Tu> {
    match json::doc(b)?.v() {
        V::Tu(t) if matches!(t.lay("thua"), Some(V::Ds(_))) => Ok(t),
        _ => Err(Loi::Nhuong("JSON tờ thiếu danh sách thửa")),
    }
}

// ------------------------------------------------------------------------------------------------------------ cách xem 2 cấp
/// Tờ 2 cấp: {tờ: [nguồn]} theo thứ tự to_hai_cap, và danh sách tờ đã xếp.
struct HaiCap {
    to: Tu,
    xep: Vec<String>,
}

impl HaiCap {
    fn nguon(&self, t: &str) -> Kq<&[V]> {
        nhuong(self.to.lay(t).map_or(Ok(&[][..]), V::ds))
    }

    /// (tờ trong bộ, là nguồn đầu) của nguồn đầu tiên thuộc bộ `ma` — None: tờ không có bản của bộ đó.
    fn cua_bo(&self, t: &str, ma: &str) -> Kq<Option<(String, bool)>> {
        for (i, n) in self.nguon(t)?.iter().enumerate() {
            if nhuong(n.o("bo").and_then(V::str))? == ma {
                return Ok(Some((nhuong(n.o("to_cu").and_then(V::str))?, i == 0)));
            }
        }
        Ok(None)
    }

    /// (mã bộ, tờ trong bộ, xã cũ) của nguồn đầu.
    fn dau(&self, t: &str) -> Kq<(String, String)> {
        let n = self.nguon(t)?.first().ok_or(Loi::Nhuong("tờ không có nguồn"))?;
        let s = |k| nhuong(n.o(k).and_then(V::str));
        Ok((s("bo")?, s("to_cu")?))
    }
}

fn to_hai_cap(cb: &CacBo, qd: &V) -> Kq<HaiCap> {
    let to = match nhuong(bd::to_hai_cap(&cb.v(), &cb.theo_bo_v(), qd))? {
        V::Tu(t) => t,
        _ => return Err(Loi::Nhuong("to_hai_cap lạ")),
    };
    let xep = sap_xep_to(to.0.iter().map(|(k, _)| k.to_string()).collect())?;
    Ok(HaiCap { to, xep })
}

/// hai_cap(db, bo, theo_bo, cach): '' → None; cách lạ / không có tờ 2 cấp → 422.
fn hai_cap(cb: &CacBo, qd: &V, cach: &str) -> Kq<Option<HaiCap>> {
    if cach.is_empty() {
        return Ok(None);
    }
    let hc = if cach == CACH_HAI_CAP { Some(to_hai_cap(cb, qd)?) } else { None };
    match hc {
        Some(h) if !h.to.0.is_empty() => Ok(Some(h)),
        _ => Err(sai("cach", "Địa bàn này không có cách xem tờ 2 cấp — tải lại trang.")),
    }
}

fn to_doi_thua(qd: &V) -> Kq<HashSet<String>> {
    let v = nhuong(bd::to_doi_thua(qd))?;
    nhuong(loi::ui_core::gio::tap(&v))?.iter().map(|x| nhuong(x.str())).collect()
}

fn ten_bo_v(cb: &CacBo, ma: &str) -> V {
    V::Chu(cb.ten_bo(Some(ma)))
}

/// {'ma', 'ten', 'mau'} của một bộ.
fn bo_tom(cb: &CacBo, ma: &str) -> V {
    let mut t = Tu::default();
    t.dat("ma", ma);
    t.dat("ten", cb.ten_bo(Some(ma)));
    t.dat("mau", cb.mau(ma));
    V::Tu(t)
}

/// Mã tờ-thửa của các thửa trong tờ (để lấy phần dữ liệu ghép cần).
fn ma_cua_to(tj: &Tu) -> Kq<Vec<String>> {
    let so_to = tj.lay("to").cloned().unwrap_or(V::Rong);
    let mut ra = Vec::new();
    for t in nhuong(tj.lay("thua").map_or(Ok(&[][..]), V::ds))? {
        let so = t.lay("so_thua").cloned().unwrap_or(V::Rong);
        ra.push(nhuong(bd::ma_to_thua(&so_to, &so))?);
    }
    Ok(ra)
}

/// BD.ghep(tj, gd1, cap_nhat, tdp) với phần dữ liệu ghép của các thửa trong tờ.
fn ghep(tj: &Tu, dl: &DuLieu, tdp: &str) -> Kq<Vec<V>> {
    let ma = ma_cua_to(tj)?;
    let gd1 = dl.gd1.con(ma.iter().map(String::as_str));
    let cn = dl.cap_nhat.con(ma.iter().map(String::as_str));
    nhuong(bd::ghep(tj, &gd1, &cn, &V::Chu(tdp.to_string())))
}

fn ghep_trong(tj: &Tu) -> Kq<Vec<V>> {
    nhuong(bd::ghep(tj, o::TRONG, o::TRONG, &V::from("")))
}

fn to_2_cap(tj: &Tu, so_to: &str) -> Kq<Tu> {
    nhuong(bd::to_2_cap(tj, &V::from(so_to)))
}

fn loi_cua_to(tj: &Tu) -> Kq<Option<String>> {
    match tj.lay("loi") {
        Some(v) if v.co() => Ok(Some(nhuong(v.str())?)),
        _ => Ok(None),
    }
}

fn mau_trang_thai() -> V {
    let mut t = Tu::default();
    for (k, m) in TRANG_THAI {
        t.dat(k, m);
    }
    V::Tu(t)
}

fn in_v(v: &V) -> Kq<Vec<u8>> {
    json::in_ra(v)
}

fn ds_chu(ds: &[String]) -> V {
    V::from(ds.to_vec())
}

// ------------------------------------------------------------------------------------------------------------ tổng quan
pub async fn tong_quan(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let (mut kn, ai, db) = vao(yc).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    let dl = du_lieu(&mut kn, db.id, "").await?;
    let to_thon = to_thon(&mut kn, db.id).await?;
    let tdp_ds = cac_tdp(&mut kn, db.id).await?;
    let sk = su_kien_id(&mut kn).await?;
    let sua = sua_duoc(&mut kn, &ai, db.id).await?;
    let than = tinh(|| -> Kq<Vec<u8>> {
        let qd = db.quy_doi.v();
        let bo_v = cb.v();
        let theo_bo_v = cb.theo_bo_v();
        let hc = to_hai_cap(&cb, &qd)?;
        let doi_thua = to_doi_thua(&qd)?;
        let xa = nhuong(bd::xa_cu_cua_bo(&bo_v, &qd))?;
        let xa_ten = |ma: &str| -> Kq<V> {
            match xa.iter().find(|x| x.0 == ma).and_then(|x| x.1) {
                Some(m) if m.co() => Ok(o::tu(m).ok().and_then(|m| m.lay("ten")).cloned().unwrap_or_else(|| V::from(""))),
                _ => Ok(V::from("")),
            }
        };
        let mut ds_bo = Vec::new();
        for ((ma, ten, mau, _), to) in cb.bo.iter().zip(&cb.theo_bo) {
            let mut b = Tu::default();
            b.dat("ma", ma.as_str());
            b.dat("ten", ten.as_str());
            b.dat("mau", mau.as_str());
            b.dat("so_to", o::so_dem(to.len()));
            b.dat("xa_cu", xa_ten(ma)?);
            ds_bo.push(V::Tu(b));
        }
        let mut bo = Tu::default();
        bo.dat("chinh", cb.chinh.clone());
        bo.dat("ds", ds_bo);
        let mut cac_to = Vec::new();
        for t in cb.ds_to()? {
            let tv = V::from(t.as_str());
            let mut x = Tu::default();
            x.dat("to", t.as_str());
            x.dat("nhan", nhuong(bd::nhan_to(&tv, &bo_v, &theo_bo_v, &V::from(""), o::TRONG))?);
            x.dat(
                "co_o_bo",
                ds_chu(
                    &cb.bo
                        .iter()
                        .zip(&cb.theo_bo)
                        .filter(|(_, d)| d.contains(&t))
                        .map(|(b, _)| b.0.clone())
                        .collect::<Vec<_>>(),
                ),
            );
            cac_to.push(V::Tu(x));
        }
        // (qd or {}).get('xa_cu', ())
        let muc_xa: &[V] = match &qd {
            V::Tu(t) => match t.lay("xa_cu") {
                None => &[],
                Some(V::Ds(d)) => d,
                Some(_) => return Err(Loi::Nhuong("xa_cu không phải danh sách")),
            },
            _ => &[],
        };
        let mut xa_cu = Vec::new();
        for m in muc_xa {
            xa_cu.push(nhuong(m.o("ten"))?.clone());
        }
        let hai_cap = if hc.to.0.is_empty() {
            V::Rong
        } else {
            let mut ds = Vec::new();
            for t in &hc.xep {
                let ng = hc.nguon(t)?;
                let mut nguon = Vec::new();
                for n in ng {
                    let mut x = Tu::default();
                    x.dat("bo", nhuong(n.o("bo"))?.clone());
                    x.dat("ten", ten_bo_v(&cb, &nhuong(nhuong(n.o("bo"))?.str())?));
                    x.dat("to_cu", nhuong(n.o("to_cu"))?.clone());
                    x.dat("xa_cu", nhuong(n.o("xa_cu"))?.clone());
                    nguon.push(V::Tu(x));
                }
                let mut x = Tu::default();
                x.dat("to", t.as_str());
                x.dat(
                    "nhan",
                    nhuong(bd::nhan_to_hai_cap(&V::from(t.as_str()), ng, &V::from(""), o::TRONG))?,
                );
                x.dat("doi_thua", doi_thua.contains(t));
                x.dat("nguon", nguon);
                ds.push(V::Tu(x));
            }
            let mut h = Tu::default();
            h.dat("to", ds);
            V::Tu(h)
        };
        let co_bo: HashSet<String> = xa
            .iter()
            .filter_map(|x| x.1)
            .filter(|m| m.co())
            .filter_map(|m| m.lay("ten").and_then(|t| t.str().ok()))
            .collect();
        let mut goi_y_ten = V::from("");
        for m in muc_xa {
            let ten = nhuong(m.o("ten"))?;
            if !co_bo.contains(&nhuong(ten.str())?) {
                goi_y_ten = ten.clone();
                break;
            }
        }
        let mut goi_y = Tu::default();
        goi_y.dat("ten", goi_y_ten);
        goi_y.dat(
            "mau",
            BAN_DO_BO_MAU.get(cb.bo.len() % BAN_DO_BO_MAU.len()).copied().unwrap_or_default(),
        );
        let mut out = Tu::default();
        out.dat("dia_ban", db.ma.as_str());
        out.dat("che_do", "trung_tam");
        out.dat("doc_duoc", false);
        out.dat("ly_do_khong_doc", "");
        out.dat("phang", V::Rong);
        out.dat("dang_doc", V::Rong);
        out.dat("so_viec_xong", 0_i64);
        out.dat("bo", V::Tu(bo));
        out.dat("to", cac_to);
        out.dat("xa_cu", xa_cu);
        out.dat("hai_cap", hai_cap);
        out.dat("tdp", "");
        out.dat("co_buoc_1", !dl.dot.is_empty());
        out.dat(
            "to_thon",
            to_thon
                .iter()
                .map(|(ten, to)| {
                    let mut x = Tu::default();
                    x.dat("ten", ten.as_str());
                    x.dat("to", to.v());
                    V::Tu(x)
                })
                .collect::<Vec<_>>(),
        );
        out.dat("thu_muc_dgn_chinh", "");
        out.dat("tdp_ds", ds_chu(&tdp_ds));
        out.dat("goi_y_bo", V::Tu(goi_y));
        out.dat("su_kien_id", sk);
        out.dat("sua_duoc", sua);
        in_v(&V::Tu(out))
    })?;
    xong(kn, than).await
}

/// to_thon: [(tên thôn, to_ban_do)] của thôn có khai tờ, theo thứ tự thôn.
async fn to_thon(kn: &mut PgConnection, db: i64) -> Kq<Vec<(String, J)>> {
    let mut ra = Vec::new();
    for r in sqlx::query("SELECT ten, to_ban_do::text AS t FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db)
        .fetch_all(kn)
        .await?
    {
        let Some(t) = r.try_get::<Option<String>, _>("t")? else { continue };
        let t = json::doc(t.as_bytes())?;
        if !du_lieu::co(&t) {
            continue;
        }
        // list(t.to_ban_do): danh sách thì giữ, chuỗi thì từng ký tự, dict thì các khóa — dạng lạ để Python
        if !matches!(t, J::Ds(_)) {
            return Err(Loi::Nhuong("to_ban_do không phải danh sách"));
        }
        ra.push((r.try_get("ten")?, t));
    }
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ một tờ
pub async fn mot_to(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let so_to = tham_buoc(&tv, "so_to", 30)?;
    let bo_phu = tham_chu(&tv, "bo_phu", 60)?;
    let cach = tham_chu(&tv, "cach", 20)?;
    let tdp = tham_chu(&tv, "tdp", 200)?;
    let (mut kn, _, db) = vao(yc).await?;
    let tdp = chon_tdp(&mut kn, db.id, tdp).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    let chinh_bo = cb.can_bo()?.to_string();
    // phần chọn tờ / bộ (giá trị V không qua điểm chờ: chỉ giữ chữ)
    let (so_to, chinh, to_chinh, phu, to_phu, nguon, canh_bao, hc_co) = {
        let qd = db.quy_doi.v();
        let hc = hai_cap(&cb, &qd, cach)?;
        match &hc {
            Some(hc) => {
                let xep: Vec<&str> = hc.xep.iter().map(String::as_str).collect();
                let so_to = trong(so_to, &xep, "so_to", TAI_LAI)?;
                let ng = hc.nguon(&so_to)?;
                let (chinh, to_chinh) = hc.dau(&so_to)?;
                let xa_cu = nhuong(nhuong(ng.first().ok_or(Loi::Nhuong("tờ không có nguồn"))?.o("xa_cu"))?.str())?;
                let mut theo_bo: Vec<(String, String)> = Vec::new();
                for n in ng.iter().skip(1) {
                    let b = nhuong(nhuong(n.o("bo"))?.str())?;
                    let t = nhuong(nhuong(n.o("to_cu"))?.str())?;
                    match theo_bo.iter_mut().find(|x| x.0 == b) {
                        Some(x) => x.1 = t,
                        None => theo_bo.push((b, t)),
                    }
                }
                let phu = if bo_phu.is_empty() {
                    None
                } else {
                    Some(trong(
                        bo_phu,
                        &theo_bo.iter().map(|x| x.0.as_str()).collect::<Vec<_>>(),
                        "bo_phu",
                        TAI_LAI,
                    )?)
                };
                let to_phu = phu.as_ref().and_then(|p| theo_bo.iter().find(|x| &x.0 == p)).map(|x| x.1.clone());
                let mut cb_ = Vec::new();
                if to_doi_thua(&qd)?.contains(&so_to) {
                    cb_.push(format!(
                        "Tờ {so_to} đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ {xa_cu} cũ (tờ {to_chinh}) có thể khác Bước 1: kiểm số thửa trước khi quy chủ."
                    ));
                }
                (
                    so_to,
                    chinh,
                    Some(to_chinh.clone()),
                    phu,
                    to_phu,
                    Some((xa_cu, to_chinh)),
                    cb_,
                    true,
                )
            }
            None => {
                let ds = cb.ds_to()?;
                let so_to = trong(so_to, &ds.iter().map(String::as_str).collect::<Vec<_>>(), "so_to", TAI_LAI)?;
                let phu = if bo_phu.is_empty() {
                    None
                } else {
                    Some(trong(
                        bo_phu,
                        &cb.bo.iter().map(|b| b.0.as_str()).collect::<Vec<_>>(),
                        "bo_phu",
                        TAI_LAI,
                    )?)
                };
                if phu.as_deref() == Some(chinh_bo.as_str()) {
                    return Err(sai("bo_phu", "Bộ so sánh phải khác bộ chính."));
                }
                let to_chinh = cb.cua(&chinh_bo).contains(&so_to).then(|| so_to.clone());
                let to_phu = phu.as_ref().filter(|p| cb.cua(p).contains(&so_to)).map(|_| so_to.clone());
                (so_to, chinh_bo.clone(), to_chinh, phu, to_phu, None, Vec::new(), false)
            }
        }
    };
    let dl = du_lieu(&mut kn, db.id, &tdp).await?;
    let tep = |ma: &str, t: &str| cb.tep.get(&(ma.to_string(), t.to_string())).cloned().ok_or(Loi::Nhuong("thiếu tờ"));
    let b_chinh = match &to_chinh {
        Some(t) => {
            let (id, sha) = tep(&chinh, t)?;
            Some(doc_to(&mut kn, id, &sha).await?)
        }
        None => None,
    };
    let b_phu = match (&phu, &to_phu) {
        (Some(p), Some(t)) => {
            let (id, sha) = tep(p, t)?;
            Some(doc_to(&mut kn, id, &sha).await?)
        }
        _ => None,
    };
    // thân theo mọi đầu vào + dấu dữ liệu ghép của các thửa lớp chính
    let tep_s = |m: &str, t: &Option<String>| {
        t.as_ref()
            .and_then(|t| cb.tep.get(&(m.to_string(), t.clone())))
            .map(|x| format!("{}:{}", x.0, x.1))
    };
    let khoa = format!(
        "{}|{}|{}|{so_to}|{hc_co}|{chinh}|{:?}|{}|{}|{phu:?}|{:?}|{}|{}|{nguon:?}|{canh_bao:?}",
        db.id,
        db.ma,
        dl.tdp,
        tep_s(&chinh, &to_chinh),
        cb.ten_bo(Some(&chinh)),
        cb.mau(&chinh),
        phu.as_deref().map(|p| tep_s(p, &to_phu)),
        cb.ten_bo(phu.as_deref()),
        phu.as_deref().map_or("", |p| cb.mau(p)),
    );
    if let Some(b) = du_lieu::lay_mot(&khoa)
        && b.dau == dl.dau(&b.ma)
    {
        return xong(kn, b.than.to_vec()).await;
    }
    let (than, ma_chinh, co_loi) = tinh(|| -> Kq<(Vec<u8>, Vec<String>, bool)> {
        let mut loi_to: Vec<String> = Vec::new();
        let mut nap = |b: &[u8], ma_bo: &str, to_file: &str| -> Kq<Tu> {
            let tj = to_v(b)?;
            if let Some(l) = loi_cua_to(&tj)? {
                loi_to.push(format!("Tờ {to_file} ({}): {l}", cb.ten_bo(Some(ma_bo))));
            }
            if hc_co { to_2_cap(&tj, &so_to) } else { Ok(tj) }
        };
        let tj = match (&b_chinh, &to_chinh) {
            (Some(b), Some(t)) => nap(b, &chinh, t)?,
            _ => {
                let mut t = Tu::default();
                t.dat("to", nhuong(bd::so_to_json(&V::from(so_to.as_str())))?);
                t.dat("thua", Vec::<V>::new());
                t.dat("loi", "");
                t
            }
        };
        let ma_chinh = ma_cua_to(&tj)?;
        let mut thua = ghep(&tj, &dl, &dl.tdp)?;
        let mut thua_phu = Vec::new();
        if let (Some(b), Some(p), Some(t)) = (&b_phu, &phu, &to_phu) {
            thua_phu = ghep_trong(&nap(b, p, t)?)?;
            let g = nhuong(bd::ghep_hai_bo(&thua, &thua_phu))?;
            for (t, d) in thua.iter_mut().zip(g.chinh) {
                t.dat("doi_ung", d);
            }
            for (u, d) in thua_phu.iter_mut().zip(g.phu) {
                u.dat("doi_ung", d);
            }
        }
        let mut khung = nhuong(bd::khung_bao_wgs84(&thua))?;
        if !khung.co() {
            khung = nhuong(bd::khung_bao_wgs84(&thua_phu))?;
        }
        let tam = if khung.co() {
            tam_khung(&khung)?
        } else {
            V::Ds(vec![V::Thuc(21.27), V::Thuc(106.1)])
        };
        let mut bo = Tu::default();
        bo.dat("chinh", bo_tom(&cb, &chinh));
        bo.dat(
            "phu",
            if thua_phu.is_empty() {
                V::Rong
            } else {
                bo_tom(&cb, phu.as_deref().unwrap_or_default())
            },
        );
        let mut out = Tu::default();
        out.dat("dia_ban", db.ma.as_str());
        out.dat("to", so_to.as_str());
        out.dat("bo", V::Tu(bo));
        out.dat("khung", khung);
        out.dat("tam", tam);
        out.dat("co_o_chinh", to_chinh.is_some());
        out.dat("chinh", nhuong(bd::geojson(&thua, &V::from(chinh.as_str())))?);
        out.dat("phu", nhuong(bd::geojson(&thua_phu, &V::from(phu.as_deref().unwrap_or_default())))?);
        // xứ đồng: tờ đã xuất lại có sẵn lớp (tên + ranh) thì dùng; tờ cũ chưa có thì tính nhãn từ tên trong thửa
        let xu_dong = match tj.lay("xu_dong") {
            Some(v) if v.co() => v.clone(),
            _ => nhuong(bd::xu_dong_tu_thua(tj.lay("thua").map_or(Ok(&[][..]), V::ds)?))?,
        };
        out.dat("xu_dong", xu_dong);
        out.dat("mau_trang_thai", mau_trang_thai());
        out.dat("loi", V::Rong);
        out.dat("tdp", V::Rong);
        out.dat("cach", if hc_co { CACH_HAI_CAP } else { "" });
        out.dat(
            "nguon",
            match &nguon {
                Some((xa_cu, to_cu)) => {
                    let mut n = Tu::default();
                    n.dat("xa_cu", xa_cu.as_str());
                    n.dat("to_cu", to_cu.as_str());
                    V::Tu(n)
                }
                None => V::Rong,
            },
        );
        out.dat("canh_bao", canh_bao.clone());
        let co_loi = !loi_to.is_empty();
        out.dat("loi", loi_to);
        out.dat("tdp", dl.tdp.as_str());
        Ok((in_v(&V::Tu(out))?, ma_chinh, co_loi))
    })?;
    if !co_loi {
        let dau = dl.dau(&ma_chinh);
        du_lieu::cat_mot(
            khoa,
            du_lieu::Ban {
                ma: Arc::new(ma_chinh),
                dau,
                than: Arc::new(than.clone()),
            },
        );
    }
    xong(kn, than).await
}

/// `[(k[0][0] + k[1][0]) / 2, (k[0][1] + k[1][1]) / 2]` — số nguyên cộng như int rồi chia thật như Python.
fn tam_khung(k: &V) -> Kq<V> {
    let cap = |i: usize| -> Kq<(&V, &V)> {
        let a = nhuong(k.ds())?;
        match (a.first().map(V::ds), a.get(1).map(V::ds)) {
            (Some(Ok(x)), Some(Ok(y))) => match (x.get(i), y.get(i)) {
                (Some(p), Some(q)) => Ok((p, q)),
                _ => Err(Loi::Nhuong("khung lạ")),
            },
            _ => Err(Loi::Nhuong("khung lạ")),
        }
    };
    let nua = |(p, q): (&V, &V)| -> Kq<V> {
        #[allow(clippy::cast_precision_loss)]
        let f = |v: &V| match v {
            V::So(n) if n.unsigned_abs() < 1 << 53 => Ok(*n as f64),
            V::Thuc(x) => Ok(*x),
            _ => Err(Loi::Nhuong("tọa độ lạ")),
        };
        match (p, q) {
            #[allow(clippy::cast_precision_loss)]
            (V::So(a), V::So(b)) if a.unsigned_abs() < 1 << 52 && b.unsigned_abs() < 1 << 52 => Ok(V::Thuc((a + b) as f64 / 2.0)),
            _ => Ok(V::Thuc((f(p)? + f(q)?) / 2.0)),
        }
    };
    Ok(V::Ds(vec![nua(cap(0)?)?, nua(cap(1)?)?]))
}

// ------------------------------------------------------------------------------------------------------------ lớp tất cả tờ
fn tach_to(so_to: &str, cau: &str) -> Kq<Vec<String>> {
    let ds: Vec<String> = so_to
        .split(',')
        .map(py::cat)
        .filter(|x| !x.is_empty())
        .map(str::to_string)
        .collect();
    if ds.is_empty() || ds.len() > NHIEU_TO_TOI_DA {
        return Err(sai("so_to", cau));
    }
    Ok(ds)
}

/// `_xu_dong_gon` của Python (#1079): xứ đồng cho lớp tất cả tờ — cùng nguồn với GET /to nhưng chỉ tên + tâm, bỏ đa giác ranh.
fn xu_dong_gon(tj: &Tu) -> Kq<V> {
    let ds = match tj.lay("xu_dong") {
        Some(v) if v.co() => v.clone(),
        _ => nhuong(bd::xu_dong_tu_thua(tj.lay("thua").map_or(Ok(&[][..]), V::ds)?))?,
    };
    let mut ra = Vec::new();
    for e in nhuong(ds.ds())? {
        if let V::Tu(t) = e.that() {
            if let (Some(ten), Some(tam)) = (t.lay("ten"), t.lay("tam")) {
                let mut x = Tu::default();
                x.dat("ten", ten.clone());
                x.dat("tam", tam.clone());
                x.dat("ranh", V::Rong);
                ra.push(V::Tu(x));
            }
        }
    }
    Ok(V::Ds(ra))
}

pub async fn nhieu_to(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let so_to = tham_buoc(&tv, "so_to", 2000)?;
    let cach = tham_chu(&tv, "cach", 20)?;
    let tdp = tham_chu(&tv, "tdp", 200)?;
    let bo_xem = tham_chu(&tv, "bo", 60)?;
    let (mut kn, _, db) = vao(yc).await?;
    let tdp = chon_tdp(&mut kn, db.id, tdp).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    let chinh = cb.can_bo()?.to_string();
    // (tờ hiện, mã bộ, tờ trong bộ, ghép Bước 1) — bo (ô Phạm vi "Bộ …"): bản của bộ đó, ghép Bước 1 chỉ khi bộ đó là lớp chính của tờ
    let (cac, hc_co) = {
        let qd = db.quy_doi.v();
        let hc = hai_cap(&cb, &qd, cach)?;
        let xem = if bo_xem.is_empty() {
            String::new()
        } else {
            let ma: Vec<&str> = cb.bo.iter().map(|b| b.0.as_str()).collect();
            trong(bo_xem, &ma, "bo", TAI_LAI)?
        };
        let hop_le: Vec<&str> = match &hc {
            Some(h) if !xem.is_empty() => {
                let mut v = Vec::new();
                for t in &h.xep {
                    if h.cua_bo(t, &xem)?.is_some() {
                        v.push(t.as_str());
                    }
                }
                v
            }
            Some(h) => h.xep.iter().map(String::as_str).collect(),
            None => cb
                .cua(if xem.is_empty() { &chinh } else { &xem })
                .iter()
                .map(String::as_str)
                .collect(),
        };
        let ds = tach_to(so_to, &format!("Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ — tải lại trang."))?;
        let mut cac = Vec::new();
        for t in ds {
            let t = trong(&t, &hop_le, "so_to", TAI_LAI)?;
            let (m, f, gd1) = match &hc {
                Some(h) if !xem.is_empty() => {
                    let (f, dau) = h.cua_bo(&t, &xem)?.ok_or(Loi::Nhuong("tờ không có bộ"))?;
                    (xem.clone(), f, dau)
                }
                Some(h) => {
                    let (m, f) = h.dau(&t)?;
                    (m, f, true)
                }
                None if xem.is_empty() => (chinh.clone(), t.clone(), true),
                None => (xem.clone(), t.clone(), xem == chinh),
            };
            cac.push((t, m, f, gd1));
        }
        (cac, hc.is_some())
    };
    let dl = du_lieu(&mut kn, db.id, &tdp).await?;
    // thân từng tờ: nhớ (dấu dữ liệu ghép các thửa của tờ còn khớp) hoặc phải đóng gói
    let mut out: Vec<Option<Arc<Vec<u8>>>> = Vec::with_capacity(cac.len());
    let mut thieu = Vec::new();
    for (i, (t, ma_bo, to_file, gd1)) in cac.iter().enumerate() {
        let (id, sha) = cb
            .tep
            .get(&(ma_bo.clone(), to_file.clone()))
            .cloned()
            .ok_or(Loi::Nhuong("thiếu tờ"))?;
        let ten = cb.ten_bo(Some(ma_bo));
        let k = format!(
            "{id}|{sha}|{t}|{hc_co}|{ten}|{}|{}{}",
            cb.mau(ma_bo),
            db.ma,
            if *gd1 { "" } else { "|ban_ve" }
        );
        match du_lieu::lay_gon(db.id, &dl.tdp, &k) {
            Some(b) if b.dau == dl.dau(&b.ma) => out.push(Some(b.than)),
            _ => {
                out.push(None);
                thieu.push((i, k, doc_to(&mut kn, id, &sha).await?));
            }
        }
    }
    let goi_mot = |i: usize, b: &[u8]| -> Kq<(Vec<u8>, Vec<String>, bool)> {
        let (t, ma_bo, to_file, gd1) = cac.get(i).ok_or(Loi::Nhuong("tờ"))?;
        let tj = to_v(b)?;
        let loi_to: Vec<String> = loi_cua_to(&tj)?
            .map(|l| format!("Tờ {to_file} ({}): {l}", cb.ten_bo(Some(ma_bo))))
            .into_iter()
            .collect();
        let tj = if hc_co { to_2_cap(&tj, t)? } else { tj };
        let ma = ma_cua_to(&tj)?;
        let thua = if *gd1 { ghep(&tj, &dl, &dl.tdp)? } else { ghep_trong(&tj)? };
        let mut bo = Tu::default();
        bo.dat("chinh", bo_tom(&cb, ma_bo));
        bo.dat("phu", V::Rong);
        let mut x = Tu::default();
        x.dat("dia_ban", db.ma.as_str());
        x.dat("to", t.as_str());
        x.dat("cach", if hc_co { CACH_HAI_CAP } else { "" });
        x.dat("bo", V::Tu(bo));
        x.dat("chinh", nhuong(bd::geojson_gon(&thua))?);
        x.dat("xu_dong", xu_dong_gon(&tj)?);
        let co_loi = !loi_to.is_empty();
        x.dat("loi", loi_to);
        Ok((in_v(&V::Tu(x))?, ma, co_loi))
    };
    let xong_goi = tinh(|| song_song(&thieu, |(i, _, b)| goi_mot(*i, b)))?;
    for ((i, k, _), kq) in thieu.into_iter().zip(xong_goi) {
        let (than, ma, co_loi) = kq?;
        let than = Arc::new(than);
        if !co_loi {
            let dau = dl.dau(&ma);
            du_lieu::cat_gon(
                db.id,
                &dl.tdp,
                k,
                du_lieu::Ban {
                    ma: Arc::new(ma),
                    dau,
                    than: Arc::clone(&than),
                },
            );
        }
        if let Some(o) = out.get_mut(i) {
            *o = Some(than);
        }
    }
    let out: Vec<Arc<Vec<u8>>> = out.into_iter().collect::<Option<_>>().ok_or(Loi::Nhuong("thiếu thân tờ"))?;
    let mut than = Vec::with_capacity(out.iter().map(|b| b.len() + 1).sum::<usize>() + 32);
    than.extend_from_slice(b"{\"to\":[");
    for (i, b) in out.iter().enumerate() {
        if i > 0 {
            than.push(b',');
        }
        than.extend_from_slice(b);
    }
    than.extend_from_slice(b"],\"loi_gd1\":\"\"}");
    xong(kn, than).await
}

/// Làm `f` cho từng mục trên vài luồng (tối đa 4, không quá số lõi), giữ thứ tự. Mỗi luồng dựng `V` của riêng nó.
fn song_song<T: Sync, R: Send>(ds: &[T], f: impl Fn(&T) -> Kq<R> + Sync) -> Kq<Vec<Kq<R>>> {
    let luong = std::thread::available_parallelism()
        .map_or(1, |n| n.get())
        .clamp(1, 4)
        .min(ds.len().max(1));
    if luong <= 1 {
        return Ok(ds.iter().map(&f).collect());
    }
    let co = ds.len().div_ceil(luong);
    std::thread::scope(|s| {
        let viec: Vec<_> = ds
            .chunks(co)
            .map(|phan| s.spawn(|| phan.iter().map(&f).collect::<Vec<_>>()))
            .collect();
        let mut ra = Vec::with_capacity(ds.len());
        for v in viec {
            ra.extend(v.join().map_err(|_| Loi::Nhuong("luồng tính tờ hỏng"))?);
        }
        Ok(ra)
    })
}

// ------------------------------------------------------------------------------------------------------------ Cần quy chủ, tìm theo tên
pub async fn can_quy_chu(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let cach = tham_chu(&tv, "cach", 20)?;
    let tdp = tham_chu(&tv, "tdp", 200)?;
    let (mut kn, _, db) = vao(yc).await?;
    let tdp = chon_tdp(&mut kn, db.id, tdp).await?;
    let dl = du_lieu(&mut kn, db.id, &tdp).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    // Nguồn tờ của cách xem đang chọn (2 cấp: nguồn đầu từng tờ hiện; theo bộ: bộ chính) → tập mã thửa trên bản đồ,
    // nhớ theo dấu vân tay nguồn tờ như xứ đồng của tim_chu.
    let (to_co, to_chinh, ten_chinh, nguon) = {
        let qd = db.quy_doi.v();
        match hai_cap(&cb, &qd, cach)? {
            Some(h) => {
                let mut nguon = Vec::with_capacity(h.xep.len());
                for t in &h.xep {
                    let (ma_bo, to_file) = h.dau(t)?;
                    nguon.push((ma_bo, to_file, t.clone()));
                }
                (h.xep.clone(), h.xep, TEN_HAI_CAP.to_string(), nguon)
            }
            None => {
                let nguon = cb
                    .chinh
                    .as_deref()
                    .map_or(&[][..], |c| cb.cua(c))
                    .iter()
                    .map(|t| (cb.chinh.clone().unwrap_or_default(), t.clone(), t.clone()))
                    .collect();
                (
                    cb.ds_to()?,
                    cb.chinh.as_deref().map_or(&[][..], |c| cb.cua(c)).to_vec(),
                    cb.ten_bo(cb.chinh.as_deref()),
                    nguon,
                )
            }
        }
    };
    let mut ds_nguon: Vec<(String, String, i64, String, String)> = Vec::with_capacity(nguon.len());
    for (ma_bo, to_file, hien) in nguon {
        let (id, sha) = cb
            .tep
            .get(&(ma_bo.clone(), to_file.clone()))
            .cloned()
            .ok_or(Loi::Nhuong("thiếu tệp tờ"))?;
        ds_nguon.push((ma_bo, to_file, id, sha, hien));
    }
    let mut bam = std::collections::hash_map::DefaultHasher::new();
    std::hash::Hash::hash(&ds_nguon, &mut bam);
    let dau = std::hash::Hasher::finish(&bam);
    // Thân đóng gói nhớ theo mốc dữ liệu ghép + dấu vân tay tờ (như _NHO_CQC của Python): không nhớ thì mỗi lượt
    // mở thẻ lại quét/xếp ~15.600 thửa + in JSON vài MB.
    let khoa_cqc = format!("{}|{}|{cach}|{}|{dau}|{ten_chinh}", db.id, dl.tdp, dl.moc.repr());
    if let Some(than) = du_lieu::lay_cqc(&khoa_cqc) {
        return xong(kn, (*than).clone()).await;
    }
    let ma_bd = match du_lieu::lay_ma_bd(db.id, dau) {
        Some(m) => m,
        None => {
            let mut tep_to: Vec<(String, Arc<Vec<u8>>)> = Vec::with_capacity(ds_nguon.len());
            for (_, _, id, sha, hien) in &ds_nguon {
                tep_to.push((hien.clone(), doc_to(&mut kn, *id, sha).await?));
            }
            let m = tinh(|| -> Kq<Arc<HashSet<String>>> {
                let mut ma = HashSet::new();
                for (hien, b) in &tep_to {
                    let tj = to_v(b)?;
                    for t in nhuong(tj.lay("thua").map_or(Ok(&[][..]), V::ds))? {
                        let so = t.lay("so_thua").cloned().unwrap_or(V::Rong);
                        let k = nhuong(bd::ma_to_thua(&V::from(hien.as_str()), &so))?;
                        if !k.is_empty() {
                            ma.insert(k);
                        }
                    }
                }
                Ok(Arc::new(ma))
            })?;
            du_lieu::cat_ma_bd(db.id, dau, Arc::clone(&m));
            m
        }
    };
    let than = tinh(|| -> Kq<Vec<u8>> {
        let tu_ban_do: HashSet<&str> = dl
            .moi_nk
            .cac()
            .filter(|(_, d)| d.lay("Tên chủ").is_some())
            .map(|(m, _)| m)
            .collect();
        let ds = nhuong(bd::danh_sach_quy_chu(
            &dl.gd1.tat_ca(),
            &dl.cap_nhat.tat_ca(),
            &V::Chu(dl.tdp.clone()),
            &tu_ban_do,
        ))?;
        let mut con = 0_i64;
        let mut dong = Vec::with_capacity(ds.len());
        for r in &ds {
            let g = |k: &str| nhuong(r.o(k)).cloned();
            if !g("Đã quy chủ")?.co() {
                con += 1;
            }
            let mut x = Tu::default();
            x.dat("ma", g("Mã tờ-thửa")?);
            x.dat("to", nhuong(g("Tờ")?.str())?);
            x.dat("thua", g("Thửa")?);
            x.dat("loai_dat", g("Loại đất")?);
            x.dat("dien_tich", g("Diện tích")?);
            x.dat("sheet", g("Sheet")?);
            x.dat("da_quy_chu", g("Đã quy chủ")?);
            x.dat("chu", g("Chủ xác minh")?);
            dong.push(V::Tu(x));
        }
        // Sheet con "không có số thửa trong tờ bản đồ": thửa sheet TDP (mọi sheet, trong phạm vi TDP) không có mã trên bản đồ.
        let o = |r: &J, k: &str| match r.lay(k) {
            Some(v) if du_lieu::co(v) => v.v(),
            _ => V::from(""),
        };
        let mut kst: Vec<(&str, &J)> = Vec::new();
        for (khoa, r) in dl.gd1.cac() {
            if ma_bd.contains(khoa) || nhuong(bd::ngoai_pham_vi(&r.v(), &V::Chu(dl.tdp.clone())))? {
                continue;
            }
            kst.push((khoa, r));
        }
        kst.sort_by(|a, b| khoa_sap(a.0).cmp(&khoa_sap(b.0)));
        let khong_so_thua: Vec<V> = kst
            .iter()
            .map(|(khoa, r)| {
                let mut x = Tu::default();
                x.dat("ma", *khoa);
                x.dat(
                    "to",
                    match r.lay("Số tờ bản đồ") {
                        Some(v) => du_lieu::str_j(v)?,
                        None => String::new(),
                    },
                );
                x.dat("thua", o(r, "Số thứ tự thửa đất"));
                let chu = o(r, "Tên chủ");
                x.dat("chu", if chu.co() { chu } else { o(r, "Thông tin chủ") });
                x.dat("loai_dat", o(r, "Mã loại đất"));
                x.dat("dien_tich", o(r, "Diện tích"));
                x.dat("sheet", o(r, "Sheet nguồn"));
                x.dat("trang_thai_don", o(r, "Trạng thái đơn"));
                Ok(V::Tu(x))
            })
            .collect::<Kq<_>>()?;
        let mut out = Tu::default();
        out.dat("co_buoc_1", !dl.dot.is_empty());
        out.dat("loi", "");
        out.dat("con", con);
        out.dat("tong", o::so_dem(ds.len()));
        out.dat("to_co_ban_do", ds_chu(&to_co));
        out.dat("to_bo_chinh", ds_chu(&to_chinh));
        out.dat("ten_bo_chinh", ten_chinh.as_str());
        out.dat("ds", dong);
        out.dat("khong_so_thua", khong_so_thua);
        in_v(&V::Tu(out))
    })?;
    du_lieu::cat_cqc(khoa_cqc, Arc::new(than.clone()));
    xong(kn, than).await
}

/// `ban_do._khoa_sap`: xếp mã tờ-thửa theo số tờ rồi số thửa.
fn khoa_sap(k: &str) -> (i64, String, i64, String) {
    let (a, b) = k.split_once('_').unwrap_or((k, ""));
    let so = |x: &str| {
        if py::isdigit(x) {
            py::so_nguyen(x).unwrap_or(1_000_000_000)
        } else {
            1_000_000_000
        }
    };
    (so(a), a.to_string(), so(b), b.to_string())
}

pub async fn tim_chu(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let q = tham_buoc(&tv, "q", 100)?.to_string();
    let (mut kn, _, db) = vao(yc).await?;
    let dl = du_lieu(&mut kn, db.id, "").await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    // Xứ đồng mọi tờ chỉ đổi khi bản vẽ đổi: nhớ theo dấu vân tay danh sách tờ (bộ, tờ, id, sha256, tờ hiện) — không nhớ thì
    // mỗi lượt gõ tìm lại đọc + giải nén + phân tích JSON cả ~313 tờ (nhớ tờ chỉ giữ 60) rồi tính lại xu_dong_tu_thua.
    let mut tep_to: Vec<(String, Arc<Vec<u8>>)> = Vec::new();
    let (dau_xd, xd_nho) = {
        let hc = to_hai_cap(&cb, &db.quy_doi.v())?;
        let mut to_hien: HashMap<(String, String), String> = HashMap::new();
        for (t, nguon) in &hc.to.0 {
            for n in nhuong(nguon.ds())? {
                to_hien.insert(
                    (nhuong(n.o("bo").and_then(V::str))?, nhuong(n.o("to_cu").and_then(V::str))?),
                    t.to_string(),
                );
            }
        }
        let mut ds_to: Vec<(String, i64, String)> = Vec::new();
        for (i, (ma_bo, ..)) in cb.bo.iter().enumerate() {
            for so_to in &cb.theo_bo[i] {
                let (id, sha) = cb.tep.get(&(ma_bo.clone(), so_to.clone())).ok_or(Loi::Nhuong("thiếu tệp tờ"))?;
                let hien = to_hien
                    .get(&(ma_bo.clone(), so_to.clone()))
                    .cloned()
                    .unwrap_or_else(|| so_to.clone());
                ds_to.push((hien, *id, sha.clone()));
            }
        }
        let mut bam = std::collections::hash_map::DefaultHasher::new();
        std::hash::Hash::hash(&ds_to, &mut bam);
        let dau = std::hash::Hasher::finish(&bam);
        let nho = du_lieu::lay_xd(db.id, dau);
        if nho.is_none() {
            for (hien, id, sha) in &ds_to {
                tep_to.push((hien.clone(), doc_to(&mut kn, *id, sha).await?));
            }
        }
        (dau, nho)
    };
    // Chỉ mục tên chủ theo mốc dữ liệu ghép: bỏ dấu + xếp một lần, mỗi lượt gõ chỉ quét chuỗi đã bỏ dấu.
    let tim_nho = du_lieu::lay_tim(db.id, &dl.moc);
    let than = tinh(|| -> Kq<Vec<u8>> {
        let muc_tim = match &tim_nho {
            Some(x) => Arc::clone(x),
            None => {
                let muc = Arc::new(nhuong(bd::chi_muc_tim(thua_tim(&dl), |r: &Option<&J>| Ok(chi_tiet(*r))))?);
                du_lieu::cat_tim(db.id, dl.moc, Arc::clone(&muc));
                muc
            }
        };
        let (ds, tong) = bd::tim_trong_chi_muc(&muc_tim, &q, TIM_CHU_TOI_DA);
        let muc_xd = match &xd_nho {
            Some(x) => Arc::clone(x),
            None => {
                let mut cac_to: Vec<(String, V)> = Vec::new();
                for (to, b) in &tep_to {
                    let tj = to_v(b)?;
                    let xd = match tj.lay("xu_dong") {
                        Some(v) if v.co() => v.clone(),
                        _ => nhuong(bd::xu_dong_tu_thua(tj.lay("thua").map_or(Ok(&[][..]), V::ds)?))?,
                    };
                    cac_to.push((to.clone(), xd));
                }
                let muc = Arc::new(nhuong(bd::chi_muc_xu_dong(&cac_to))?);
                du_lieu::cat_xd(db.id, dau_xd, Arc::clone(&muc));
                muc
            }
        };
        let mut out = Tu::default();
        out.dat("co_buoc_1", !dl.dot.is_empty());
        out.dat("loi", "");
        out.dat("tong", tong);
        out.dat("ds", ds);
        out.dat("xu_dong", nhuong(bd::tim_xu_dong_chi_muc(&muc_xd, &q, 50))?);
        in_v(&V::Tu(out))
    })?;
    xong(kn, than).await
}

/// `x.get(k) or ''` của dict J dạng chữ cho tên tìm; giá trị khác chuỗi mà có → nhường (bản Python: TypeError khi nối chuỗi).
fn ten_j<'a>(d: Option<&'a J>, k: &str) -> loi::Kq<&'a str> {
    match d.and_then(|d| d.lay(k)) {
        Some(v) if du_lieu::co(v) => v.chu().ok_or(loi::Loi::KhongChac("tên không phải chuỗi")),
        _ => Ok(""),
    }
}

/// bd::thua_tim trên dữ liệu ghép đã nhớ (không đổi cả Bước 1 sang V): thửa Bước 1 rồi thửa ngoài danh sách có trong bảng cập nhật.
fn thua_tim(dl: &DuLieu) -> impl Iterator<Item = loi::Kq<bd::ThuaTim<'_, Option<&J>>>> {
    let ngoai = dl.cap_nhat.cac().filter(|(k, _)| !dl.gd1.co(k)).map(|(k, _)| (k, None));
    let cac = dl.gd1.cac().map(|(k, r)| (k, Some(r)));
    cac.chain(ngoai).map(move |(ma, r)| {
        if let Some(r) = r
            && !matches!(r, J::Tu(_))
        {
            return Err(loi::Loi::KhongChac("dòng Bước 1 không phải dict"));
        }
        let cn = dl.cap_nhat.lay(ma).filter(|v| du_lieu::co(v));
        if cn.is_some_and(|c| !matches!(c, J::Tu(_))) {
            return Err(loi::Loi::KhongChac("cập nhật không phải dict"));
        }
        let [k0, k1, k2] = bd::COT_TEN;
        Ok((
            std::borrow::Cow::Borrowed(ma),
            [ten_j(cn, k0)?.into(), ten_j(r, k1)?.into(), ten_j(r, k2)?.into()],
            r,
        ))
    })
}

/// Loại đất, diện tích, TDP, trạng thái đơn (`r.get(k) or ''`).
fn chi_tiet(r: Option<&J>) -> [V; 6] {
    bd::COT_CHI_TIET.map(|k| match r.and_then(|r| r.lay(k)) {
        Some(v) if du_lieu::co(v) => v.v(),
        _ => V::from(""),
    })
}

// ------------------------------------------------------------------------------------------------------------ thẻ thửa
pub async fn the_thua(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let so_to = tham_buoc(&tv, "so_to", 30)?;
    let ma = tham_buoc(&tv, "ma", 80)?;
    let cach = tham_chu(&tv, "cach", 20)?;
    let tdp = tham_chu(&tv, "tdp", 200)?;
    let (mut kn, _, db) = vao(yc).await?;
    let tdp = chon_tdp(&mut kn, db.id, tdp).await?;
    // tim_thua
    let cb = cac_bo(&mut kn, db.id).await?;
    let chinh = cb.can_bo()?.to_string();
    let (so_to, ma_bo, to_file, hc_co) = {
        let qd = db.quy_doi.v();
        match hai_cap(&cb, &qd, cach)? {
            Some(h) => {
                let so_to = trong(so_to, &h.xep.iter().map(String::as_str).collect::<Vec<_>>(), "so_to", TAI_LAI)?;
                let (m, f) = h.dau(&so_to)?;
                (so_to, m, f, true)
            }
            None => {
                let so_to = trong(
                    so_to,
                    &cb.cua(&chinh).iter().map(String::as_str).collect::<Vec<_>>(),
                    "so_to",
                    TAI_LAI,
                )?;
                (so_to.clone(), chinh.clone(), so_to, false)
            }
        }
    };
    let (id, sha) = cb.tep.get(&(ma_bo.clone(), to_file)).cloned().ok_or(Loi::Nhuong("thiếu tờ"))?;
    let b = doc_to(&mut kn, id, &sha).await?;
    let ma = py::cat(&py::nfc(ma)).to_string();
    // thửa có mã `ma`: đọc tờ dạng J (gửi được qua điểm chờ), chỉ đổi số tờ / số thửa sang V để so mã
    let (so_v, thua_j) = {
        let j = json::doc(&b)?;
        let thua = match j.lay("thua") {
            Some(J::Ds(d)) if matches!(j, J::Tu(_)) => d,
            _ => return Err(Loi::Nhuong("JSON tờ thiếu danh sách thửa")),
        };
        let so = if hc_co {
            nhuong(bd::so_to_json(&V::from(so_to.as_str())))?
        } else {
            j.lay("to").ok_or(Loi::Nhuong("tờ thiếu số tờ"))?.v()
        };
        let mut tim = None;
        for t in thua {
            if !matches!(t, J::Tu(_)) {
                return Err(Loi::Nhuong("thửa không phải dict"));
            }
            let s = t.lay("so_thua").map_or(V::Rong, J::v);
            if !s.rong() && nhuong(bd::ma_to_thua(&so, &s))? == ma {
                tim = Some(t.clone());
                break;
            }
        }
        match tim {
            Some(t) if !ma.is_empty() => (J::tu_v(&so)?, t),
            _ => {
                let dau: String = ma.chars().take(30).collect();
                return Err(sai(
                    "ma",
                    &format!("Không có thửa {dau} trên tờ {so_to} — tải lại trang rồi chọn lại."),
                ));
            }
        }
    };
    let dl = du_lieu(&mut kn, db.id, &tdp).await?;
    // người sửa trên máy chủ
    let sua = sqlx::query(
        "SELECT n.ho_ten, n.email, q.gia_tri::text AS gt FROM nguoi_dung n JOIN quy_chu_sua q ON q.nguoi_dung_id = n.id
          WHERE q.dia_ban_id = $1 AND q.ma_to_thua = $2 LIMIT 1",
    )
    .bind(db.id)
    .bind(&ma)
    .fetch_optional(&mut *kn)
    .await?;
    let sua = match sua {
        Some(r) => Some((
            r.try_get::<Option<String>, _>("ho_ten")?,
            r.try_get::<String, _>("email")?,
            json::doc(r.try_get::<String, _>("gt")?.as_bytes())?,
        )),
        None => None,
    };
    let than = tinh(|| -> Kq<Vec<u8>> {
        let mut tj = Tu::default();
        tj.dat("to", so_v.v());
        in_v(&V::Tu(the(&tj, thua_j.v(), &dl, sua.as_ref())?))
    })?;
    xong(kn, than).await
}

/// `T.chuan_so(v)`: NFC(text(v)) — text: None → '', str(v).strip(), bỏ '.0' sau số.
fn chuan_so(v: Option<&V>) -> Kq<String> {
    let s = match v {
        None => String::new(),
        Some(v) if v.rong() => String::new(),
        Some(V::Thuc(x)) if x.is_nan() => String::new(),
        Some(v) => nhuong(v.str())?,
    };
    let s = py::cat(&s);
    let s = s.strip_suffix(".0").filter(|t| py::isdigit(t)).unwrap_or(s);
    Ok(py::nfc(s).into_owned())
}

/// _the: tab Quy chủ của một thửa bộ chính.
fn the(tj: &Tu, t: V, dl: &DuLieu, sua: Option<&(Option<String>, String, J)>) -> Kq<Tu> {
    let so_to = tj.lay("to").cloned().unwrap_or(V::Rong);
    let so_thua = nhuong(t.o("so_thua"))?.clone();
    let ma = nhuong(bd::ma_to_thua(&so_to, &so_thua))?;
    let mut mot = Tu::default();
    mot.dat("to", so_to.clone());
    mot.dat("thua", vec![t]);
    let g = ghep(&mot, dl, &dl.tdp)?.into_iter().next().ok_or(Loi::Nhuong("ghép rỗng"))?;
    let gg = |k: &str| nhuong(g.o(k)).cloned();
    let r = dl.gd1.lay(&ma).filter(|v| !matches!(v, J::Rong));
    let cn = dl.cap_nhat.lay(&ma).filter(|v| du_lieu::co(v));
    let mut out = Tu::default();
    out.dat("ma", ma.as_str());
    out.dat("to", nhuong(so_to.str())?);
    out.dat("so_thua", so_thua);
    out.dat("trang_thai", gg("trang_thai")?);
    out.dat("tdp", gg("tdp")?);
    out.dat("che_do", "trung_tam");
    out.dat("chu_b1", gg("chu_gd1")?);
    out.dat("sheet", gg("sheet_nguon")?);
    out.dat("ly_do", "");
    out.dat(
        "sua_luc",
        match cn {
            Some(c) => {
                if !matches!(c, J::Tu(_)) {
                    return Err(Loi::Nhuong("cập nhật không phải dict"));
                }
                c.lay("Cập nhật lúc").map_or_else(|| V::from(""), J::v)
            }
            None => V::from(""),
        },
    );
    out.dat("phien", "");
    let o_trong = |t: &mut Tu| {
        let mut x = Tu::default();
        x.dat("chu", "");
        x.dat("ghi_chu", "");
        t.dat("o", V::Tu(x));
    };
    o_trong(&mut out);
    let don_trong = |t: &mut Tu| {
        let mut x = Tu::default();
        x.dat("trang_thai", "");
        x.dat("in_lai", "");
        x.dat("ghi_chu_don", "");
        t.dat("don", V::Tu(x));
    };
    don_trong(&mut out);
    out.dat("ghi_nen", V::Rong);
    out.dat("sua_boi", "");
    out.dat("ngoai_ds", r.is_none());
    let o_tu = |d: Option<&J>| -> Kq<V> {
        if d.is_some_and(|d| du_lieu::co(d) && !matches!(d, J::Tu(_))) {
            return Err(Loi::Nhuong("quy chủ không phải dict"));
        }
        let mut x = Tu::default();
        for (k, c) in O_QUY_CHU {
            let v = d.and_then(|d| d.lay(c)).map(J::v);
            x.dat(k, chuan_so(v.as_ref())?);
        }
        Ok(V::Tu(x))
    };
    let don_tu = |d: Option<&J>| -> Kq<V> {
        if d.is_some_and(|d| du_lieu::co(d) && !matches!(d, J::Tu(_))) {
            return Err(Loi::Nhuong("quy chủ không phải dict"));
        }
        let mut x = Tu::default();
        for (k, c) in O_TRANG_THAI_DON {
            let v = d.and_then(|d| d.lay(c)).map(J::v);
            x.dat(k, chuan_so(v.as_ref())?);
        }
        Ok(V::Tu(x))
    };
    if gg("trang_thai")?.chu() == Some("TDP khác") {
        out.dat("ly_do", "tdp_khac");
    } else if r.is_none() {
        out.dat("o", o_tu(dl.ngoai.lay(&ma).filter(|v| du_lieu::co(v)))?);
        out.dat("don", don_tu(dl.ngoai.lay(&ma).filter(|v| du_lieu::co(v)))?);
    } else {
        // dot.get(r.get('TDP', ''), ''): khóa của dot là chuỗi — TDP kiểu khác không trùng khóa nào
        let tdp = match r.and_then(|r| r.lay("TDP")) {
            Some(J::Chu(s)) => Some(s.to_string()),
            None => Some(String::new()),
            Some(_) => None,
        };
        out.dat("phien", tdp.as_deref().map_or("", |t| dl.phien_cua(t)));
        out.dat("o", o_tu(r)?);
        out.dat("don", don_tu(r)?);
    }
    if let Some((ho_ten, email, gt)) = sua {
        let bang = if r.is_none() { &dl.ngoai } else { &dl.moi_nk };
        let hien = bang
            .lay(&ma)
            .filter(|v| du_lieu::co(v))
            .and_then(|d| d.lay("luc"))
            .filter(|v| du_lieu::co(v));
        let luc = match gt {
            J::Rong => None,
            J::Tu(_) => gt.lay("luc").filter(|v| du_lieu::co(v)),
            _ => return Err(Loi::Nhuong("quy_chu_sua không phải dict")),
        };
        let mut trung = false;
        if let Some(J::Tu(cac)) = luc {
            for (c, l) in cac {
                let h = match hien {
                    Some(J::Tu(_)) => hien.and_then(|h| h.lay(c)).cloned().unwrap_or(J::Rong),
                    Some(_) => return Err(Loi::Nhuong("luc không phải dict")),
                    None => J::Rong,
                };
                if bang_j(&h, l)? {
                    trung = true;
                    break;
                }
            }
        } else if luc.is_some() {
            return Err(Loi::Nhuong("luc không phải dict"));
        }
        if trung {
            let ten = match ho_ten.as_deref().filter(|s| !s.is_empty()) {
                Some(t) => t.to_string(),
                None => email.split('@').next().unwrap_or_default().to_string(),
            };
            out.dat("sua_boi", ten);
        }
    }
    Ok(out)
}

/// `a == b` của Python cho giá trị JSON đơn; danh sách / dict → nhường.
fn bang_j(a: &J, b: &J) -> Kq<bool> {
    nhuong(a.v().bang(&b.v()))
}

// ------------------------------------------------------------------------------------------------------------ app điện thoại
/// (tờ hiện, mã bộ, tờ trong bộ, nhãn)
type ToDt = (String, String, String, String);

/// _cach_dien_thoai → (xem {'cach', 'bo', 'ten'}, [(tờ hiện, mã bộ, tờ trong bộ, nhãn)], ghép Bước 1?)
fn cach_dien_thoai(cb: &CacBo, qd: &V, cach: Option<&str>, ma_bo: &str) -> Kq<(V, Vec<ToDt>, bool)> {
    let chinh = cb.can_bo()?;
    let cach = match cach {
        Some(c) => c.to_string(),
        None if ma_bo.is_empty() && !to_hai_cap(cb, qd)?.to.0.is_empty() => CACH_HAI_CAP.to_string(),
        None => String::new(),
    };
    let mut xem = Tu::default();
    if !cach.is_empty() {
        if !ma_bo.is_empty() {
            return Err(sai("bo", "Cách xem tờ 2 cấp gồm mọi bộ — không chọn bộ."));
        }
        let hc = hai_cap(cb, qd, &cach)?.ok_or(Loi::Nhuong("hai cấp"))?;
        let mut ds = Vec::new();
        for t in &hc.xep {
            let (m, f) = hc.dau(t)?;
            let nhan = nhuong(bd::nhan_to_hai_cap(&V::from(t.as_str()), hc.nguon(t)?, &V::from(""), o::TRONG))?;
            ds.push((t.clone(), m, f, nhan));
        }
        xem.dat("cach", cach);
        xem.dat("bo", "");
        xem.dat("ten", "Tờ 2 cấp");
        return Ok((V::Tu(xem), ds, true));
    }
    let ma = if ma_bo.is_empty() {
        chinh.to_string()
    } else {
        trong(ma_bo, &cb.bo.iter().map(|b| b.0.as_str()).collect::<Vec<_>>(), "bo", TAI_LAI)?
    };
    xem.dat("cach", "");
    xem.dat("bo", ma.as_str());
    xem.dat("ten", cb.ten_bo(Some(&ma)));
    let ds = cb.cua(&ma).iter().map(|t| (t.clone(), ma.clone(), t.clone(), t.clone())).collect();
    Ok((V::Tu(xem), ds, ma == chinh))
}

fn phien_ban_dt(sha: &str, moc: &str, t: &str) -> String {
    let h = Sha256::digest(format!("{DT_DANG}|{sha}|{moc}|{t}").as_bytes());
    h.iter().take(8).map(|b| format!("{b:02x}")).collect()
}

pub async fn dien_thoai(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let cach = tham(&tv, "cach", 20, false)?.map(str::to_string);
    let ma_bo = tham_chu(&tv, "bo", 60)?.to_string();
    let (mut kn, _, db) = vao(yc).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    cb.can_bo()?;
    let ghep_b1 = {
        let qd = db.quy_doi.v();
        cach_dien_thoai(&cb, &qd, cach.as_deref(), &ma_bo)?.2
    };
    let m = if ghep_b1 {
        moc(&mut kn, db.id).await?.repr()
    } else {
        String::new()
    };
    let than = tinh(|| -> Kq<Vec<u8>> {
        let qd = db.quy_doi.v();
        let (xem, ds, _) = cach_dien_thoai(&cb, &qd, cach.as_deref(), &ma_bo)?;
        let bo_v = cb.v();
        let xa = nhuong(bd::xa_cu_cua_bo(&bo_v, &qd))?;
        let mut bo = Vec::new();
        for ((ma, ten, ..), to) in cb.bo.iter().zip(&cb.theo_bo) {
            let xa_cu = match xa.iter().find(|x| x.0 == ma).and_then(|x| x.1) {
                Some(m) if m.co() => o::tu(m).ok().and_then(|m| m.lay("ten")).cloned().unwrap_or_else(|| V::from("")),
                _ => V::from(""),
            };
            let mut b = Tu::default();
            b.dat("ma", ma.as_str());
            b.dat("ten", ten.as_str());
            b.dat("so_to", o::so_dem(to.len()));
            b.dat("xa_cu", xa_cu);
            bo.push(V::Tu(b));
        }
        let mut cac_to = Vec::new();
        for (t, mb, tc, nhan) in &ds {
            let (_, sha) = cb.tep.get(&(mb.clone(), tc.clone())).ok_or(Loi::Nhuong("thiếu tờ"))?;
            let mut x = Tu::default();
            x.dat("to", t.as_str());
            x.dat("nhan", nhan.as_str());
            x.dat("phien_ban", phien_ban_dt(sha, &m, t));
            cac_to.push(V::Tu(x));
        }
        let mut out = Tu::default();
        out.dat("xem", xem);
        out.dat("hai_cap", !to_hai_cap(&cb, &qd)?.to.0.is_empty());
        out.dat("chinh", cb.chinh.clone());
        out.dat("bo", bo);
        out.dat("to", cac_to);
        in_v(&V::Tu(out))
    })?;
    xong(kn, than).await
}

pub async fn dien_thoai_to(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let so_to = tham_buoc(&tv, "so_to", 2000)?;
    let cach = tham(&tv, "cach", 20, false)?.map(str::to_string);
    let ma_bo = tham_chu(&tv, "bo", 60)?.to_string();
    let (mut kn, _, db) = vao(yc).await?;
    let cb = cac_bo(&mut kn, db.id).await?;
    let (cac, ghep_b1, hc_co) = {
        let qd = db.quy_doi.v();
        let (xem, ds, ghep_b1) = cach_dien_thoai(&cb, &qd, cach.as_deref(), &ma_bo)?;
        let hc_co = xem.lay("cach").is_some_and(V::co);
        let ten = tach_to(so_to, &format!("Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ."))?;
        let hop_le: Vec<&str> = ds.iter().map(|x| x.0.as_str()).collect();
        let mut cac = Vec::new();
        for t in ten {
            let t = trong(&t, &hop_le, "so_to", "Không có tờ này — tải lại danh sách tờ.")?;
            let x = ds.iter().find(|x| x.0 == t).cloned().ok_or(Loi::Nhuong("tờ"))?;
            cac.push(x);
        }
        (cac, ghep_b1, hc_co)
    };
    let (m, dl) = if ghep_b1 {
        let m = moc(&mut kn, db.id).await?.repr();
        (m, Some(du_lieu(&mut kn, db.id, "").await?))
    } else {
        (String::new(), None)
    };
    // Thân từng tờ đóng gói nhớ trong lứa bản gọn (khóa mang mốc dữ liệu ghép + sha256 tờ, như _NHO_DT của Python):
    // app xin lại cùng lô tờ thì khỏi ghép + in JSON lại 40 tờ; tờ thiếu đóng gói song song như nhieu-to.
    let mut out: Vec<Option<Arc<Vec<u8>>>> = Vec::with_capacity(cac.len());
    let mut thieu = Vec::new();
    for (i, (t, mb, tc, nhan)) in cac.iter().enumerate() {
        let (id, sha) = cb.tep.get(&(mb.clone(), tc.clone())).cloned().ok_or(Loi::Nhuong("thiếu tờ"))?;
        let k = format!("dt|{m}|{id}|{sha}|{t}|{nhan}|{mb}|{tc}|{hc_co}");
        match du_lieu::lay_gon(db.id, "", &k) {
            Some(b) => out.push(Some(b.than)),
            None => {
                out.push(None);
                thieu.push((i, k, sha.clone(), doc_to(&mut kn, id, &sha).await?));
            }
        }
    }
    let goi_mot = |i: usize, sha: &str, b: &[u8]| -> Kq<Vec<u8>> {
        let (t, mb, tc, nhan) = cac.get(i).ok_or(Loi::Nhuong("tờ"))?;
        let tj = to_v(b)?;
        let loi = match tj.lay("loi") {
            Some(v) if v.co() => v.clone(),
            _ => V::from(""),
        };
        let tj2 = if hc_co { to_2_cap(&tj, t)? } else { tj };
        let thua = match &dl {
            Some(dl) => ghep(&tj2, dl, "")?,
            None => ghep_trong(&tj2)?,
        };
        let mut ds = Vec::new();
        for x in &thua {
            if !x.lay("vn2000").is_some_and(V::co) {
                continue;
            }
            ds.push(V::Tu(thua_dt(x)?));
        }
        let mut d = Tu::default();
        d.dat("to", t.as_str());
        d.dat("nhan", nhan.as_str());
        d.dat("bo", mb.as_str());
        d.dat("to_cu", tc.as_str());
        d.dat("loi", loi);
        d.dat("phien_ban", phien_ban_dt(sha, &m, t));
        d.dat("thua", ds);
        in_v(&V::Tu(d))
    };
    let xong_goi = tinh(|| song_song(&thieu, |(i, _, sha, b)| goi_mot(*i, sha, b)))?;
    for ((i, k, _, _), kq) in thieu.into_iter().zip(xong_goi) {
        let than = Arc::new(kq?);
        du_lieu::cat_gon(
            db.id,
            "",
            k,
            du_lieu::Ban { ma: Arc::new(Vec::new()), dau: 0, than: Arc::clone(&than) },
        );
        if let Some(o) = out.get_mut(i) {
            *o = Some(than);
        }
    }
    let out: Vec<Arc<Vec<u8>>> = out.into_iter().collect::<Option<_>>().ok_or(Loi::Nhuong("thiếu thân tờ"))?;
    let mut than = Vec::with_capacity(out.iter().map(|b| b.len() + 1).sum::<usize>() + 16);
    than.extend_from_slice(b"{\"to\":[");
    for (i, b) in out.iter().enumerate() {
        if i > 0 {
            than.push(b',');
        }
        than.extend_from_slice(b);
    }
    than.extend_from_slice(b"]}");
    xong(kn, than).await
}

/// Một thửa cho app điện thoại.
fn thua_dt(x: &V) -> Kq<Tu> {
    let o_ = |k: &str| nhuong(x.o(k)).cloned();
    let get = |k: &str| x.lay(k).cloned().unwrap_or(V::Rong);
    let hoac = |v: V| if v.co() { v } else { V::from("") };
    let hoac3 = |a: V, b: V, c: V| {
        if a.co() {
            a
        } else if b.co() {
            b
        } else {
            hoac(c)
        }
    };
    let so_khac = match x.lay("so_khac") {
        Some(v) if v.co() => nhuong(v.ds())?.iter().map(|s| nhuong(s.str())).collect::<Kq<Vec<_>>>()?.join(", "),
        _ => String::new(),
    };
    let mut t = Tu::default();
    t.dat("so_thua", o_("so_thua")?);
    t.dat("so_khac", so_khac);
    t.dat("ma_loai_dat", hoac(get("ma_loai_dat")));
    t.dat("dien_tich", get("dien_tich"));
    t.dat("dien_tich_tinh", get("dien_tich_tinh"));
    t.dat("chu", hoac3(o_("chu_xac_minh")?, o_("chu_gd1")?, get("chu")));
    t.dat("chu_ban_do", hoac(get("chu")));
    t.dat("dia_chi", hoac3(o_("dia_chi_gd1")?, get("dia_chi"), V::Rong));
    t.dat("ghi_chu", hoac(get("ghi_chu")));
    t.dat("canh_bao", hoac(get("canh_bao")));
    t.dat("vn2000", o_("vn2000")?);
    let w = get("wgs84");
    t.dat("wgs84", if w.co() { w } else { V::Ds(Vec::new()) });
    t.dat("trang_thai", o_("trang_thai")?);
    t.dat("mau", o_("mau")?);
    Ok(t)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn sap_xep_to_nhu_paths() {
        let s = |d: &[&str]| sap_xep_to(d.iter().map(|x| x.to_string()).collect());
        assert_eq!(s(&["10", "2", "b", "A", "1a", "3"]).unwrap(), ["2", "3", "10", "1a", "A", "b"]);
        assert!(s(&["01", "1"]).is_err());
        assert!(s(&["²"]).is_err());
    }

    #[test]
    fn phien_ban_nhu_python() {
        // hashlib.sha256(b'2|abc|((1, 2), (0, None), (0, None, 0))|5').hexdigest()[:16]
        assert_eq!(phien_ban_dt("abc", "((1, 2), (0, None), (0, None, 0))", "5").len(), 16);
    }

    #[test]
    fn tam_nhu_python() {
        let k = V::Ds(vec![V::Ds(vec![V::Thuc(21.1), V::So(106)]), V::Ds(vec![V::Thuc(21.3), V::So(107)])]);
        let t = tam_khung(&k).unwrap();
        assert_eq!(String::from_utf8(json::in_ra(&t).unwrap()).unwrap(), "[21.200000000000003,106.5]");
    }
}
