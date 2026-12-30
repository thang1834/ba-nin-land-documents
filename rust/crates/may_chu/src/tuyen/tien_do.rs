//! Trang Tiến độ của bản web (trung_tam/routers/tien_do.py): GET …/dia-ban/{id}/tien-do, …/tien-do/theo-thoi-gian, /tien-do/tong-quan.
//! Đọc CSDL như `tinh()` của bản Python rồi tính bằng `loi::ui_core::tien_do` (bản Rust của ui/core/tien_do.py). Phần dựng khuôn trả
//! lời (ui/core/tien_do_hien.py) và sổ bàn giao (`so_sach.doc_so` + `ban_giao.latest_by_record`) chưa có bản Rust: viết lại phần các tuyến này cần.
//!
//! Đọc CSDL ở phần async thành dữ liệu thô ([`Tho`], gửi được qua luồng), tính trong phần đồng bộ (`block_in_place`) vì [`V`] không qua
//! điểm chờ. Không nhớ đệm (như bản Python: mỗi lượt đọc tính lại). Hai câu không ORDER BY của bản Python (phien_ocr, ho_so_quet) viết
//! cùng điều kiện để CSDL trả cùng thứ tự: thứ tự đó quyết định thứ tự và tên hiện của thôn chỉ có ở hồ sơ quét / phiên OCR.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use loi::chu::{chuan_tdp, nfc};
use loi::gia::{Tu, V};
use loi::ma::khoa_ma_ho_so;
use loi::ngay::Ngay;
use loi::py;
use loi::to::{chuan_to, chuoi_day_to};
use loi::ui_core::gio::{Gio, doc_ngay_iso, thanh_tap};
use loi::ui_core::o::{self, Dict};
use loi::ui_core::tien_do as td;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ban_do::du_lieu::{self as dl, Bang, ghep_quy_chu, str_j};
use super::ban_do::json::{self, J};
use super::ban_do::{ma_gia_tri, quy_doi};
use crate::csdl::KetNoi;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio_vn;
use crate::xac_thuc::dia_ban_duoc_xem;

const BANG_RA_SOAT: &str = "ra_soat.xlsx";
const DA_KIEM: &str = "Đã kiểm";
const CHUA_KIEM: &str = "Chưa kiểm";
const LOAI_BO: &str = "Loại bỏ";
/// = config.PHIEN_DDK_TIEN_TO
const PHIEN_DDK: &str = "ddk_";
/// tien_do.SHEET_SO
const SHEET_SO: [&str; 2] = ["THEO DÕI", "HỒ SƠ OCR"];
/// tien_do.COT_SO trừ 'Mã tờ-thửa'
const COT_SO: [&str; 6] = [
    "Đã thu GCN",
    "Đơn ĐKĐĐ",
    "Hồ sơ GCN/GT",
    "Đã thu CCCD",
    "Xã 3 cấp",
    "Số tờ bản đồ (3 cấp)",
];
/// routers/tien_do.STEP1_COLUMNS
const COT_B1: [&str; 5] = ["Sheet nguồn", "Tên chủ", "Thông tin chủ", "Xã 3 cấp", "Số tờ bản đồ (3 cấp)"];
/// routers/tien_do.WEB_HINTS
const GOI_Y_WEB: [(&str, &str); 2] = [
    ("Hồ sơ quét", "Hồ sơ đã đưa lên chờ OCR và hồ sơ đã OCR của phiên thôn"),
    ("Đã OCR", "Hồ sơ đã có kết quả Bước 4 của phiên thôn"),
];
const CAU_CHUA_CO_KQ: &str =
    "Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay lại.";
const CHUA_GAN: &str = "(chưa gán thôn)";
const MAU_XAM: [&str; 9] = [
    "#0d0d0d", "#6e6e6e", "#a3a3a3", "#cfcfcf", "#3d3d3d", "#8f8f8f", "#bdbdbd", "#e0e0e0", "#555555",
];
/// tien_do_hien.MAU_TRANG_THAI (thứ tự là thứ tự chồng / chú giải)
const MAU_TRANG_THAI: [(&str, &str); 11] = [
    ("Đã kiểm", "#0d0d0d"),
    ("Loại bỏ", "#a3a3a3"),
    ("Chưa kiểm", "#e0e0e0"),
    ("Đã OCR", "#0d0d0d"),
    ("Chưa OCR", "#e0e0e0"),
    ("Có chủ", "#0d0d0d"),
    ("Đã quy chủ", "#6e6e6e"),
    ("Chưa quy chủ", "#e0e0e0"),
    ("Đã thu GCN", "#0d0d0d"),
    ("Đã nộp đơn ĐKĐĐ", "#6e6e6e"),
    ("Còn thu hồ sơ / đơn", "#bdbdbd"),
];
const LOAI_PHIEN: [(&str, &str); 3] = [("ocr", "OCR hồ sơ"), ("ddk", "OCR đơn ĐKĐĐ"), ("phan_loai", "Bước 1")];
/// tien_do.LOAI_SU_KIEN trừ 'phan_loai' (tab Theo thời gian bỏ — người dùng chốt 09/11/2026)
const LOAI_SU_KIEN: [(&str, &str, &str); 2] = [("ocr", "Hồ sơ OCR mới", "hồ sơ"), ("bao_cao", "Lần xuất báo cáo Bước 5", "lần")];
/// tien_do.CHI_SO_MOC
const CHI_SO_MOC: [(&str, &str); 5] = [
    ("da_kiem", "Dòng đã kiểm"),
    ("da_thu_gcn", "Thửa đã thu GCN (sổ)"),
    ("don_da_nop", "Thửa đã nộp đơn ĐKĐĐ (sổ)"),
    ("da_ocr", "Hồ sơ đã OCR"),
    ("b1_da_quy_chu", "Thửa đã quy chủ (Bước 1)"),
];

/// Lỗi của `loi` (dữ liệu dạng lạ, đầu vào không chắc làm trùng): Python trả lời.
trait Nhuong<T> {
    fn n(self) -> Kq<T>;
}

impl<T> Nhuong<T> for loi::Kq<T> {
    fn n(self) -> Kq<T> {
        self.map_err(|_| Loi::Nhuong("lõi tiến độ nhường"))
    }
}

fn nhuong<T>(ly_do: &'static str) -> Kq<T> {
    Err(Loi::Nhuong(ly_do))
}

/// Tính đồng bộ: không giữ luồng của bộ chạy async.
fn dong_bo<T>(f: impl FnOnce() -> T) -> T {
    tokio::task::block_in_place(f)
}

/// Trả kết nối về bể khi đã đọc xong, TRƯỚC phần tính: bể của cửa nhỏ (5 kết nối, chờ tối đa 2 giây rồi nhường Python) — giữ kết nối
/// suốt phần tính (vài trăm ms mỗi xã cỡ thật) thì 20 người mở trang cùng lúc đã sát hạn chờ.
async fn tra(kn: KetNoi) -> Kq<()> {
    if let KetNoi::GiaoDich(gd) = kn {
        gd.commit().await?;
    }
    Ok(())
}

/// Mốc giờ của CSDL đổi sang giờ Việt Nam không múi, đủ phần micro giây (`_vn` của bản Python).
macro_rules! gio_sql {
    ($cot:literal) => {
        sql_gio_vn!($cot, "YYYY-MM-DD\"T\"HH24:MI:SS.US")
    };
}

// ------------------------------------------------------------------------------------------------------------ đọc CSDL
/// dict JSON (khóa, giá trị) giữ thứ tự
pub(super) type DictJ = [(Box<str>, J)];
/// dòng sổ theo dõi: (tab, mã tờ-thửa, cột COT_SO)
pub(super) type DongSo = (String, String, Vec<Option<String>>);

/// Dữ liệu thô của một địa bàn, đọc từ CSDL.
pub(crate) struct Tho {
    pub(super) ma: String,
    pub(super) ten: String,
    pub(super) quy_doi: J,
    /// (tên, to_ban_do, thon_cu) theo thứ tự thôn
    pub(super) thon: Vec<(String, J, J)>,
    /// sổ theo dõi: (lúc sửa cuối, [(tab, mã, cột COT_SO)]); chưa có dòng nào → None
    pub(super) so: Option<(String, Vec<DongSo>)>,
    /// nhật ký 'ban_do' day_len / tho_buoc_1: (hành động, sau, lúc)
    pub(super) nhat_ky_b1: Vec<(String, J, Option<String>)>,
    /// quy chủ đã ghép (ghep_quy_chu)
    pub(super) moi: Bang,
    /// phan_loai_thua: (tdp, phiên, mã, cột COT_B1)
    pub(super) b1: Vec<(String, String, String, Vec<Option<String>>)>,
    /// bao_cao: (id phiên OCR, tên, kiem, lúc tạo)
    pub(super) bao_cao: Vec<(Option<i64>, String, J, String)>,
    /// phien_ocr: (id, mã, tong_ket, manifest, lúc tạo)
    pub(super) phien_ocr: Vec<(i64, String, J, J, String)>,
    pub(super) so_ho_so: HashMap<i64, i64>,
    /// ra_soat_dong của bảng ra_soat.xlsx: (id phiên, trạng thái, số dòng, lúc sửa cuối)
    pub(super) ra_soat: Vec<(i64, String, i64, Option<String>)>,
    /// (id phiên, mã hồ sơ) có dòng Đã kiểm
    pub(super) da_kiem: Vec<(i64, String)>,
    /// ho_so_quet loại gcn: (đơn vị, đường)
    pub(super) ho_so_quet: Vec<(String, String)>,
    /// ho_so của phiên OCR hồ sơ GCN: (id phiên, mã)
    pub(super) ho_so: Vec<(i64, String)>,
    /// ban_giao theo giờ ghi: (mã hồ sơ, phiên, thôn)
    pub(super) so_bg: Vec<(String, String, String)>,
}

fn doc_j(s: Option<String>) -> Kq<J> {
    s.map_or(Ok(J::Rong), |s| json::doc(s.as_bytes()))
}

fn cac_cot(r: &sqlx::postgres::PgRow, tu: usize, n: usize) -> Kq<Vec<Option<String>>> {
    (tu..tu + n).map(|i| Ok(r.try_get::<Option<String>, _>(i)?)).collect()
}

#[allow(clippy::too_many_lines)]
pub(crate) async fn doc(kn: &mut PgConnection, id: i64) -> Kq<Tho> {
    let r = sqlx::query("SELECT ma, ten_tinh, ten_xa, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    let ma: String = r.try_get("ma")?;
    let ten = format!("{} › {}", r.try_get::<String, _>("ten_tinh")?, r.try_get::<String, _>("ten_xa")?);
    let quy_doi = quy_doi(&ma, r.try_get("ch")?)?;
    let mut thon = Vec::new();
    for r in sqlx::query("SELECT ten, to_ban_do::text AS t, thon_cu::text AS c FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
    {
        thon.push((r.try_get("ten")?, doc_j(r.try_get("t")?)?, doc_j(r.try_get("c")?)?));
    }
    // sổ theo dõi (_so_theo_doi)
    let r = sqlx::query(concat!(
        "SELECT count(*) AS n, ",
        gio_sql!("max(sua_luc)"),
        " AS luc FROM theo_doi_thua WHERE dia_ban_id = $1"
    ))
    .bind(id)
    .fetch_one(&mut *kn)
    .await?;
    let so = if r.try_get::<i64, _>("n")? == 0 {
        None
    } else {
        let luc: Option<String> = r.try_get("luc")?;
        let mut q = sqlx::query(
            "SELECT tab, ma_to_thua, gia_tri ->> $2, gia_tri ->> $3, gia_tri ->> $4, gia_tri ->> $5, gia_tri ->> $6, gia_tri ->> $7
               FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab IN ($8, $9) ORDER BY thu_tu",
        )
        .bind(id);
        for c in COT_SO.into_iter().chain(SHEET_SO) {
            q = q.bind(c);
        }
        let mut dong = Vec::new();
        for r in q.fetch_all(&mut *kn).await? {
            dong.push((r.try_get(0)?, r.try_get(1)?, cac_cot(&r, 2, COT_SO.len())?));
        }
        Some((luc.ok_or(Loi::Nhuong("sổ không có giờ sửa"))?, dong))
    };
    // nhật ký Bước 1 (_luc_buoc_1)
    let mut nhat_ky_b1 = Vec::new();
    for r in sqlx::query(concat!(
        "SELECT hanh_dong, sau::text AS sau, ",
        gio_sql!("luc"),
        " AS luc FROM nhat_ky WHERE dia_ban_id = $1 AND doi_tuong = 'ban_do' AND hanh_dong IN ('day_len', 'tho_buoc_1') ORDER BY id"
    ))
    .bind(id)
    .fetch_all(&mut *kn)
    .await?
    {
        nhat_ky_b1.push((r.try_get("hanh_dong")?, doc_j(r.try_get("sau")?)?, r.try_get("luc")?));
    }
    let qt = ma_gia_tri(
        &mut *kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_thua WHERE dia_ban_id = $1",
        id,
    )
    .await?;
    let qs = ma_gia_tri(
        &mut *kn,
        "SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_sua WHERE dia_ban_id = $1",
        id,
    )
    .await?;
    let moi = ghep_quy_chu(&qt, &qs, false)?;
    // Bước 1 (_phan_loai)
    let mut q = sqlx::query(
        "SELECT tdp, phien, ma_to_thua, gia_tri ->> $2, gia_tri ->> $3, gia_tri ->> $4, gia_tri ->> $5, gia_tri ->> $6
           FROM phan_loai_thua WHERE dia_ban_id = $1 ORDER BY thu_tu_tdp, id",
    )
    .bind(id);
    for c in COT_B1 {
        q = q.bind(c);
    }
    let mut b1 = Vec::new();
    for r in q.fetch_all(&mut *kn).await? {
        b1.push((r.try_get(0)?, r.try_get(1)?, r.try_get(2)?, cac_cot(&r, 3, COT_B1.len())?));
    }
    // báo cáo (_bao_cao)
    let mut bao_cao = Vec::new();
    for r in sqlx::query(concat!(
        "SELECT phien_ocr_id, ten, kiem::text AS kiem, ",
        gio_sql!("tao_luc"),
        " AS luc FROM bao_cao WHERE dia_ban_id = $1 ORDER BY tao_luc, id"
    ))
    .bind(id)
    .fetch_all(&mut *kn)
    .await?
    {
        bao_cao.push((
            r.try_get("phien_ocr_id")?,
            r.try_get("ten")?,
            doc_j(r.try_get("kiem")?)?,
            r.try_get("luc")?,
        ));
    }
    // phiên OCR (_phien_ocr) — ORDER BY id như bản Python (thứ tự thôn xác định)
    let mut phien_ocr = Vec::new();
    for r in sqlx::query(concat!(
        "SELECT id, ma, manifest::text AS mf, tong_ket::text AS tk, ",
        gio_sql!("tao_luc"),
        " AS luc FROM phien_ocr WHERE dia_ban_id = $1 ORDER BY id"
    ))
    .bind(id)
    .fetch_all(&mut *kn)
    .await?
    {
        phien_ocr.push((
            r.try_get("id")?,
            r.try_get::<String, _>("ma")?,
            doc_j(r.try_get("tk")?)?,
            doc_j(r.try_get("mf")?)?,
            r.try_get("luc")?,
        ));
    }
    let ids: Vec<i64> = phien_ocr.iter().map(|p| p.0).collect();
    let (mut so_ho_so, mut ra_soat, mut da_kiem, mut ho_so) = (HashMap::new(), Vec::new(), Vec::new(), Vec::new());
    if !ids.is_empty() {
        for r in sqlx::query("SELECT phien_ocr_id, count(*) AS n FROM ho_so WHERE phien_ocr_id = ANY($1) GROUP BY phien_ocr_id")
            .bind(&ids)
            .fetch_all(&mut *kn)
            .await?
        {
            so_ho_so.insert(r.try_get("phien_ocr_id")?, r.try_get("n")?);
        }
        for r in sqlx::query(concat!(
            "SELECT phien_ocr_id, trang_thai, count(*) AS n, ",
            gio_sql!("max(sua_luc)"),
            " AS luc FROM ra_soat_dong WHERE phien_ocr_id = ANY($1) AND bang = $2 GROUP BY phien_ocr_id, trang_thai"
        ))
        .bind(&ids)
        .bind(BANG_RA_SOAT)
        .fetch_all(&mut *kn)
        .await?
        {
            ra_soat.push((
                r.try_get("phien_ocr_id")?,
                r.try_get("trang_thai")?,
                r.try_get("n")?,
                r.try_get("luc")?,
            ));
        }
        for r in sqlx::query(
            "SELECT DISTINCT phien_ocr_id, ma_ho_so FROM ra_soat_dong WHERE phien_ocr_id = ANY($1) AND bang = $2 AND trang_thai = $3",
        )
        .bind(&ids)
        .bind(BANG_RA_SOAT)
        .bind(DA_KIEM)
        .fetch_all(&mut *kn)
        .await?
        {
            da_kiem.push((r.try_get("phien_ocr_id")?, r.try_get("ma_ho_so")?));
        }
        let ocr: Vec<i64> = phien_ocr.iter().filter(|p| !p.1.starts_with(PHIEN_DDK)).map(|p| p.0).collect();
        if !ocr.is_empty() {
            for r in sqlx::query("SELECT phien_ocr_id, ma FROM ho_so WHERE phien_ocr_id = ANY($1)")
                .bind(&ocr)
                .fetch_all(&mut *kn)
                .await?
            {
                ho_so.push((r.try_get("phien_ocr_id")?, r.try_get("ma")?));
            }
        }
    }
    // hồ sơ quét (_ho_so_nguon) — ORDER BY id như bản Python
    let mut ho_so_quet = Vec::new();
    for r in sqlx::query("SELECT don_vi, duong FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = 'gcn' ORDER BY id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
    {
        ho_so_quet.push((r.try_get("don_vi")?, r.try_get("duong")?));
    }
    // sổ bàn giao (so_sach.doc_so)
    let mut so_bg = Vec::new();
    for r in sqlx::query("SELECT ma_ho_so, phien, thon FROM ban_giao WHERE dia_ban_id = $1 ORDER BY tao_luc, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
    {
        so_bg.push((r.try_get("ma_ho_so")?, r.try_get("phien")?, r.try_get("thon")?));
    }
    Ok(Tho {
        ma,
        ten,
        quy_doi,
        thon,
        so,
        nhat_ky_b1,
        moi,
        b1,
        bao_cao,
        phien_ocr,
        so_ho_so,
        ra_soat,
        da_kiem,
        ho_so_quet,
        ho_so,
        so_bg,
    })
}

// ------------------------------------------------------------------------------------------------------------ tinh()
/// Mốc giờ đọc từ CSDL (giờ Việt Nam không múi).
fn gio(s: &str) -> Kq<Gio> {
    match Gio::doc(s).n()? {
        Some((g, false)) => Ok(g),
        _ => nhuong("giờ của CSDL dạng lạ"),
    }
}

fn ds_j<'a>(t: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    t.iter().find(|(x, _)| x.as_ref() == k).map(|x| &x.1)
}

/// `v or {}` của một dict JSON; dạng khác → nhường (bản Python lỗi `.get`).
pub(super) fn tu_hoac(v: &J) -> Kq<&DictJ> {
    match v {
        J::Tu(t) => Ok(t),
        x if !dl::co(x) => Ok(&[]),
        _ => nhuong("không phải dict"),
    }
}

fn tu_v(t: &DictJ) -> Tu {
    json::tu_v(t)
}

/// `str(v if v is not None else '')`
fn str_none(v: &J) -> Kq<String> {
    if matches!(v, J::Rong) { Ok(String::new()) } else { str_j(v) }
}

/// `{x['ten']: x['to'] for x in value or []}` của cột thon_cu (ThonCuGiuThuTu); dạng dict cũ giữ nguyên.
fn thon_cu_v(v: &J) -> Kq<V> {
    match v {
        J::Tu(_) => Ok(v.v()),
        J::Ds(ds) => {
            let mut t = Tu::default();
            for x in ds {
                let (Some(J::Chu(ten)), Some(to)) = (x.lay("ten"), x.lay("to")) else {
                    return nhuong("thôn cũ dạng lạ");
                };
                o::dat(&mut t, ten, to.v());
            }
            Ok(V::Tu(t))
        }
        x if !dl::co(x) => Ok(V::Rong),
        _ => nhuong("thôn cũ dạng lạ"),
    }
}

/// `_luc_buoc_1`: {mã phiên Bước 1: lúc xong}.
fn luc_buoc_1(dong: &[(String, J, Option<String>)]) -> Kq<HashMap<String, Gio>> {
    let (mut day, mut tho): (Option<&DictJ>, HashMap<String, Gio>) = (None, HashMap::new());
    for (hd, sau, luc) in dong {
        let sau = tu_hoac(sau)?;
        if hd == "tho_buoc_1" {
            let pl = ds_j(sau, "phan_loai").map_or(Ok(&[][..]), tu_hoac)?;
            match ds_j(pl, "phien") {
                Some(J::Chu(p)) if !p.is_empty() => {
                    let luc = gio(luc.as_deref().ok_or(Loi::Nhuong("nhật ký không có giờ"))?)?;
                    tho.insert(p.to_string(), luc);
                }
                Some(x @ (J::Ds(_) | J::Tu(_))) if dl::co(x) => return nhuong("phiên Bước 1 dạng lạ"),
                _ => {} // trống, hay số / bool: không khớp mã phiên nào
            }
        } else if let Some(J::Tu(t)) = ds_j(sau, "luc") {
            day = Some(t);
        }
    }
    let mut out = HashMap::new();
    for (p, s) in day.unwrap_or_default() {
        if let Some(g) = td::gio(&s.v()).n()? {
            out.insert(p.to_string(), g);
        }
    }
    for (p, g) in tho {
        let o = out.entry(p).or_insert(g);
        *o = (*o).max(g);
    }
    Ok(out)
}

/// `_so_theo_doi` → (số liệu sổ | None, {Mã tờ-thửa: …}).
pub(super) fn so_theo_doi(t: &Tho) -> Kq<(V, Tu)> {
    let Some((luc, dong)) = &t.so else {
        return Ok((V::Rong, Tu::default()));
    };
    let mut ds: Vec<_> = dong.iter().collect();
    ds.sort_by_key(|r| SHEET_SO.iter().position(|s| *s == r.0)); // sheet THEO DÕI trước, như thứ tự đọc file
    let mut cac = Vec::with_capacity(ds.len());
    for (tab, ma, cot) in ds {
        let mut d = Tu::default();
        d.dat("Mã tờ-thửa", ma.as_str());
        for (c, v) in COT_SO.into_iter().zip(cot) {
            if let Some(v) = v.as_deref().filter(|v| !v.is_empty()) {
                d.dat(c, py::cat(v));
            }
        }
        cac.push(V::Bo(vec![V::Chu(tab.clone()), V::Tu(d)]));
    }
    let (so, thua) = td::dem_dong_so(&cac, &gio(luc)?.thanh_v()).n()?;
    let V::Tu(thua) = thua else {
        return nhuong("thửa sổ không phải dict");
    };
    Ok((V::Tu(so), thua))
}

type TdpPhien<'a> = (&'a str, &'a str);

/// `_phan_loai`: kết quả Bước 1 phủ quy chủ; thêm phiên Bước 1 vào `phien`, thửa vào `thua_b1`.
fn phan_loai(t: &Tho, thua_so: &Tu, phien: &mut Dict<Tu>, thua_b1: &mut Dict<V>) -> Kq<V> {
    let luc = luc_buoc_1(&t.nhat_ky_b1)?;
    let so = o::muc_luc(thua_so);
    let mut nhom: Vec<(TdpPhien, Dict<Vec<V>>)> = Vec::new();
    let mut vi_tri: HashMap<TdpPhien, usize> = HashMap::new();
    for (tdp, ma_phien, ma, cot) in &t.b1 {
        let o_v = |i: usize| cot.get(i).cloned().flatten().map_or(V::Rong, V::Chu);
        let ma_n = nfc(ma);
        let nk = match t.moi.lay(&ma_n) {
            Some(x) => Tu(vec![(Cow::Owned(ma_n), x.v())]),
            None => Tu::default(),
        };
        let mut d = td::dong_phan_loai(&V::Chu(ma.clone()), &o_v(1), &o_v(2), &o_v(3), &o_v(4), &nk).n()?;
        if let V::Bo(p) = &mut d
            && let [m, _, xa3, to3] = p.as_mut_slice()
            && !to3.co()
            && let Some(s) = m.chu().and_then(|m| so.get(m)).filter(|s| s.co())
        {
            *xa3 = s.o("xa3").n()?.clone(); // tờ 3 cấp: bảng không giữ → theo dòng cùng mã của sổ theo dõi
            *to3 = s.o("to3").n()?.clone();
        }
        let k = (tdp.as_str(), ma_phien.as_str());
        let i = *vi_tri.entry(k).or_insert_with(|| {
            nhom.push((k, Dict::default()));
            nhom.len() - 1
        });
        let sheet = cot.first().cloned().flatten().unwrap_or_default();
        if let Some(x) = nhom.get_mut(i) {
            x.1.mac_dinh(&sheet, Vec::new).push(d);
        }
    }
    let mut cac_ds = Vec::with_capacity(nhom.len());
    for ((tdp, ma_phien), theo_sheet) in nhom {
        let theo_sheet = Tu(theo_sheet.ds.into_iter().map(|(k, v)| (Cow::Owned(k), V::Ds(v))).collect());
        let (ds, thua) = td::dem_phan_loai_dong(&theo_sheet).n()?;
        let V::Tu(thua) = thua else {
            return nhuong("thửa Bước 1 không phải dict");
        };
        for (k, v) in thua.0 {
            thua_b1.mac_dinh(&k, || v);
        }
        let (mut so_thua, mut co_chu) = (0_i64, 0_i64);
        for r in &ds {
            so_thua = o::cong_so(so_thua, o::nguyen(r.o("so_thua").n()?).n()?).n()?;
            co_chu = o::cong_so(co_chu, o::nguyen(r.o("co_chu").n()?).n()?).n()?;
        }
        cac_ds.push(V::Ds(ds));
        let p = phien.mac_dinh(ma_phien, || td::phien_trong(ma_phien));
        p.dat("loai", "phan_loai");
        p.dat("don_vi", tdp);
        let mut pl = Tu::default();
        pl.dat("luc", luc.get(ma_phien).map_or(V::Rong, |g| g.thanh_v()));
        pl.dat("so_thua", so_thua);
        pl.dat("co_chu", co_chu);
        pl.dat("can_quy_chu", so_thua - co_chu);
        p.dat("phan_loai", V::Tu(pl));
    }
    td::gop_phan_loai(&cac_ds).n()
}

/// `PurePosixPath(ten).name`
fn ten_tep(ten: &str) -> &str {
    ten.split('/').rfind(|x| !x.is_empty() && *x != ".").unwrap_or("")
}

/// `_bao_cao`: {id phiên OCR | None (gom cả xã): [báo cáo theo giờ xuất]}.
fn bao_cao(t: &Tho) -> Kq<HashMap<Option<i64>, Vec<V>>> {
    let mut out: HashMap<Option<i64>, Vec<V>> = HashMap::new();
    for (pid, ten, kiem, luc) in &t.bao_cao {
        let kiem = tu_hoac(kiem)?;
        let lay = |k: &str| ds_j(kiem, k).map_or(V::Rong, J::v);
        let dat = match ds_j(kiem, "kiem_cong_thuc") {
            Some(J::Tu(kc)) => ds_j(kc, "dat").map_or(V::Rong, J::v),
            _ => V::Rong,
        };
        let mut b = Tu::default();
        b.dat("file", ten_tep(ten));
        b.dat("luc", gio(luc)?.thanh_v());
        b.dat("dong", lay("dong"));
        b.dat("dat", dat);
        b.dat("chua_kiem", lay("chua_kiem"));
        out.entry(*pid).or_default().push(V::Tu(b));
    }
    Ok(out)
}

/// `_phien_ocr`: mọi phiên OCR vào `phien`. → [(id phiên OCR, mã)] theo thứ tự đọc.
fn phien_ocr(t: &Tho, phien: &mut Dict<Tu>, bao_cao: &HashMap<Option<i64>, Vec<V>>) -> Kq<Vec<(i64, String)>> {
    let mut ra_soat: HashMap<i64, ([i64; 4], Gio)> = HashMap::new();
    for (pid, tt, n, luc) in &t.ra_soat {
        let i = match tt.as_str() {
            DA_KIEM => 0,
            CHUA_KIEM => 1,
            LOAI_BO => 2,
            _ => return nhuong("trạng thái rà soát lạ"), // bản Python: KeyError
        };
        let luc = gio(luc.as_deref().ok_or(Loi::Nhuong("dòng rà soát không có giờ"))?)?;
        let o_pid = ra_soat.entry(*pid).or_insert(([0; 4], luc));
        for j in [i, 3] {
            if let Some(x) = o_pid.0.get_mut(j) {
                *x = o::cong_so(*x, *n).n()?;
            }
        }
        o_pid.1 = o_pid.1.max(luc);
    }
    let mut da_kiem: HashMap<i64, Vec<V>> = HashMap::new();
    for (pid, ma) in &t.da_kiem {
        da_kiem.entry(*pid).or_default().push(V::Chu(ma.clone()));
    }
    let mut cua = Vec::with_capacity(t.phien_ocr.len());
    for (id, ma, tk, mf, luc) in &t.phien_ocr {
        let p = phien.mac_dinh(ma, || td::phien_trong(ma));
        let ho_so = V::So(t.so_ho_so.get(id).copied().unwrap_or(0));
        let co_tk = !matches!(tk, J::Rong);
        let mut moi = td::dien_ocr(p, &tu_v(tu_hoac(tk)?), &tu_v(tu_hoac(mf)?), co_tk, &ho_so, &gio(luc)?.thanh_v()).n()?;
        let (rs, rs_luc) = match ra_soat.get(id) {
            Some((dem, luc)) => {
                let mut d = Tu::default();
                for (k, n) in [DA_KIEM, CHUA_KIEM, LOAI_BO, "dong"].into_iter().zip(dem) {
                    d.dat(k, *n);
                }
                (V::Tu(d), luc.thanh_v())
            }
            None => (V::Rong, V::Rong),
        };
        moi.dat("ra_soat", rs);
        moi.dat("ra_soat_luc", rs_luc);
        moi.dat("ma_da_kiem", thanh_tap(da_kiem.get(id).cloned().unwrap_or_default()));
        moi.dat("bao_cao", bao_cao.get(&Some(*id)).cloned().unwrap_or_default());
        *p = moi;
        cua.push((*id, ma.clone()));
    }
    Ok(cua)
}

/// `_ho_so_nguon`: {đơn vị: số hồ sơ quét} = hợp thư mục <Mã>/ của ho_so_quet và mã hồ sơ đã có ở phiên OCR hồ sơ GCN của đơn vị.
fn ho_so_nguon(t: &Tho, phien: &Dict<Tu>, cua: &[(i64, String)]) -> Kq<Tu> {
    let (mut ten, mut ma): (Dict<String>, Dict<HashSet<String>>) = (Dict::default(), Dict::default());
    let mut da_ocr: HashMap<String, i64> = HashMap::new();
    for (don_vi, duong) in &t.ho_so_quet {
        let (dau, con) = duong.split_once('/').unwrap_or((duong, ""));
        if !con.is_empty() && !dau.starts_with('_') && !don_vi.starts_with('_') {
            let k = chuan_tdp(don_vi);
            ten.mac_dinh(&k, || don_vi.clone());
            ma.mac_dinh(&k, HashSet::new).insert(khoa_ma_ho_so(dau));
        }
    }
    let mut khoa_phien: HashMap<i64, String> = HashMap::new();
    for (pid, m) in cua {
        let Some(p) = phien.lay(m) else { continue };
        if p.lay("loai").and_then(V::chu) != Some("ocr") {
            continue;
        }
        let dv = o::o_chu(p, "don_vi").n()?;
        let k = chuan_tdp(dv);
        ten.mac_dinh(&k, || dv.to_string());
        ma.mac_dinh(&k, HashSet::new);
        let n = o::nguyen(o::o(p, "ho_so").n()?).n()?;
        let o_k = da_ocr.entry(k.clone()).or_insert(0);
        *o_k = o::cong_so(*o_k, n).n()?;
        khoa_phien.insert(*pid, k);
    }
    for (pid, m) in &t.ho_so {
        if let Some(k) = khoa_phien.get(pid) {
            ma.mac_dinh(k, HashSet::new).insert(khoa_ma_ho_so(m));
        }
    }
    let mut out = Tu::default();
    for (k, s) in &ma.ds {
        let n = i64::try_from(s.len()).unwrap_or(i64::MAX).max(da_ocr.get(k).copied().unwrap_or(0));
        o::dat(&mut out, ten.lay(k).map_or("", String::as_str), n);
    }
    Ok(out)
}

/// `ban_giao.latest_by_record(so_sach.doc_so(…))`; sổ chưa có dòng nào → None.
fn so_ban_giao(t: &Tho) -> V {
    if t.so_bg.is_empty() {
        return V::Rong;
    }
    let mut d: Dict<V> = Dict::default();
    for (ma, phien, thon) in &t.so_bg {
        let mut x = Tu::default();
        x.dat("ma", ma.as_str());
        x.dat("phien", phien.as_str());
        x.dat("thon", thon.as_str());
        d.dat(&khoa_ma_ho_so(ma), V::Tu(x));
    }
    d.v()
}

/// routers/tien_do.tinh: số liệu tiến độ của một địa bàn — cùng kết quả với core/tien_do.tinh() của bản trên máy.
pub(crate) fn tinh(t: &Tho) -> Kq<Tu> {
    let ds_thon: Vec<&str> = t.thon.iter().map(|x| x.0.as_str()).collect();
    let (mut to_thon, mut thon_cu): (td::ToThon, Tu) = (Vec::new(), Tu::default());
    for (ten, to_ban_do, cu) in &t.thon {
        let cac: &[J] = match to_ban_do {
            J::Ds(d) => d,
            x if !dl::co(x) => &[],
            _ => return nhuong("to_ban_do không phải danh sách"),
        };
        let mut ds: Vec<String> = Vec::new();
        for x in cac {
            let c = chuan_to(&str_none(x)?);
            if !c.is_empty() && !ds.contains(&c) {
                ds.push(c);
            }
        }
        if !ds.is_empty() {
            match to_thon.iter_mut().find(|x| x.0 == *ten) {
                Some(x) => x.1 = ds,
                None => to_thon.push((ten.clone(), ds)),
            }
        }
        let cu = thon_cu_v(cu)?;
        if cu.co() {
            o::dat(&mut thon_cu, ten, cu);
        }
    }
    let mut phien: Dict<Tu> = Dict::default();
    let (so, thua_so) = so_theo_doi(t)?;
    let mut thua_b1: Dict<V> = Dict::default();
    let chi_tiet = phan_loai(t, &thua_so, &mut phien, &mut thua_b1)?;
    let mut bc = bao_cao(t)?;
    let cua = phien_ocr(t, &mut phien, &bc)?;
    let nguon = ho_so_nguon(t, &phien, &cua)?;
    let mut ds_phien = phien.ds;
    ds_phien.sort_by_cached_key(|x| py::casefold(&x.0));
    let ds_phien: Vec<V> = ds_phien.into_iter().map(|x| V::Tu(x.1)).collect();
    let so_bg = so_ban_giao(t);
    let V::Tu(thua_b1) = thua_b1.v() else {
        return nhuong("thửa Bước 1 không phải dict");
    };
    let theo_to = td::theo_to_dia_ban(&thua_b1, &thua_so, &to_thon, &ds_thon, &thon_cu, &t.quy_doi.v()).n()?;
    let thon = td::theo_thon_tu(&ds_thon, &nguon, &ds_phien, &so_bg).n()?;
    let gom = bc.remove(&None).unwrap_or_default();
    td::tong_hop(&td::PhanDaTinh {
        dia_ban: &V::Chu(t.ma.clone()),
        ten: &V::Chu(t.ten.clone()),
        phien: &ds_phien,
        thon: &thon,
        so: &so,
        gom: &gom,
        chi_tiet: &chi_tiet,
        theo_to: &theo_to,
        so_bg: &so_bg,
        loi_bg: &V::Chu(String::new()),
    })
    .n()
}

// ------------------------------------------------------------------------------------------------------------ tien_do_hien
/// dict theo thứ tự cặp.
fn d(cap: Vec<(&'static str, V)>) -> V {
    V::Tu(Tu(cap.into_iter().map(|(k, v)| (Cow::Borrowed(k), v)).collect()))
}

fn o<'a>(t: &'a Tu, k: &str) -> Kq<&'a V> {
    o::o(t, k).n()
}

fn n(t: &Tu, k: &str) -> Kq<i64> {
    o::nguyen(o(t, k)?).n()
}

/// `t[k] or 0`
fn n0(t: &Tu, k: &str) -> Kq<i64> {
    o::nguyen_hoac(o(t, k)?).n()
}

fn tu(v: &V) -> Kq<&Tu> {
    o::tu(v).n()
}

fn cong(a: i64, b: i64) -> Kq<i64> {
    o::cong_so(a, b).n()
}

/// `so(n)`: số nguyên kiểu Việt (dấu chấm ngăn nghìn).
fn so_n(n: i64) -> String {
    let s = n.unsigned_abs().to_string();
    let mut ra = String::with_capacity(s.len() + s.len() / 3 + 1);
    if n < 0 {
        ra.push('-');
    }
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i).is_multiple_of(3) {
            ra.push('.');
        }
        ra.push(c);
    }
    ra
}

/// `tien_do_hien.so(v)`: số nguyên → kiểu Việt, còn lại `str(v)`; bool (format của int) nhường.
fn so(v: &V) -> Kq<String> {
    match v.that() {
        V::So(n) => Ok(so_n(*n)),
        V::Dung(_) => nhuong("bool ở ô số"),
        x => x.str().n(),
    }
}

/// `'a/b (p %)'` làm tròn như Python; mẫu số 0 → '—'.
fn ty_le(a: i64, b: i64) -> Kq<String> {
    if b == 0 {
        return Ok("—".into());
    }
    Ok(format!("{}/{} ({} %)", so_n(a), so_n(b), lam_tron(chia(cong_nhan(a, 100)?, b)?)?))
}

fn cong_nhan(a: i64, k: i64) -> Kq<i64> {
    a.checked_mul(k).ok_or(Loi::Nhuong("tràn số"))
}

/// `a / b` của hai số nguyên Python (làm tròn đúng khi cả hai vừa 2^53).
#[allow(clippy::cast_precision_loss)]
fn chia(a: i64, b: i64) -> Kq<f64> {
    const TOI_DA: u64 = 1 << 53;
    if a.unsigned_abs() > TOI_DA || b.unsigned_abs() > TOI_DA {
        return nhuong("số quá lớn để chia như Python");
    }
    Ok(a as f64 / b as f64)
}

/// `round(x)` của số thực → số nguyên (làm tròn nửa về chẵn).
#[allow(clippy::cast_possible_truncation)]
fn lam_tron(x: f64) -> Kq<i64> {
    let r = x.round_ties_even();
    if r.abs() < 9.0e15 {
        Ok(r as i64)
    } else {
        nhuong("số quá lớn")
    }
}

/// `gio(luc)`: datetime → 'dd/mm/yyyy HH:MM'; None → ''.
fn gio_hien(v: &V) -> Kq<String> {
    if !v.co() {
        return Ok(String::new());
    }
    match Gio::tu_v(v).n()? {
        Some(g) => g.hien().n(),
        None => nhuong("không phải datetime"),
    }
}

fn mau(loai: &str, i: usize) -> &'static str {
    MAU_TRANG_THAI
        .iter()
        .find(|x| x.0 == loai)
        .map_or_else(|| MAU_XAM.get(i % MAU_XAM.len()).copied().unwrap_or_default(), |x| x.1)
}

/// `bieu_do`: dong = [(nhóm, loại, số)]; theo_trang_thai = false: loại xếp không phân biệt hoa thường.
fn bieu_do(dong: Vec<(V, String, V)>, nhom: &str, loai_cot: &str, thu_tu: Vec<V>, theo_trang_thai: bool) -> V {
    let co: HashSet<&str> = dong.iter().map(|x| x.1.as_str()).collect();
    let loai: Vec<String> = if theo_trang_thai {
        MAU_TRANG_THAI
            .iter()
            .filter(|x| co.contains(x.0))
            .map(|x| x.0.to_string())
            .collect()
    } else {
        let mut l: Vec<String> = co.iter().map(|x| (*x).to_string()).collect();
        l.sort_by_cached_key(|x| (py::casefold(x), x.clone())); // bên gọi đã nhường khi hai tên chỉ khác hoa thường
        l
    };
    let mau_ds: Vec<V> = loai.iter().enumerate().map(|(i, t)| V::from(mau(t, i))).collect();
    let dong: Vec<V> = dong
        .into_iter()
        .map(|(n, l, s)| d(vec![("nhom", n), ("loai", V::Chu(l)), ("so", s)]))
        .collect();
    d(vec![
        ("truc_nhom", V::from(nhom)),
        ("truc_so", V::from(loai_cot)),
        ("thu_tu", V::Ds(thu_tu)),
        ("loai", V::from(loai)),
        ("mau", V::Ds(mau_ds)),
        ("dong", V::Ds(dong)),
    ])
}

/// `o_so`: sáu ô số; gợi ý của hai ô tả thư mục / file trên máy theo GOI_Y_WEB.
fn o_so(kq: &Tu) -> Kq<V> {
    let t = tu(o(kq, "tong")?)?;
    let co_so = o(kq, "so")?.co();
    let s = |k: &str| so(o(t, k)?);
    let (co_chu, can) = (o(t, "b1_co_chu")?, o(t, "b1_can_quy_chu")?);
    let mut goi_y_b1 = "Thửa trong kết quả Bước 1, kể cả thửa UBND".to_string();
    if !co_chu.rong() {
        goi_y_b1 += &format!(
            ": {} có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), {} cần quy chủ (đất ở / nông nghiệp chưa có chủ + UBND + đất khác)",
            so(co_chu)?,
            so(can)?
        );
    }
    let goi_y_so = format!(
        "Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu){}",
        if co_so {
            format!(
                "; sổ {} thửa, {} đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh sách phân loại, tính riêng: {} thửa, {} đã thu GCN",
                s("so_thua")?,
                s("don_da_nop")?,
                s("ngoai_so_thua")?,
                s("ngoai_da_thu_gcn")?
            )
        } else {
            " — chưa có sổ theo dõi".to_string()
        }
    );
    let (ho_so, da_ocr) = (n(t, "ho_so")?, n(t, "da_ocr")?);
    let (da_bg, cho_bg) = (o(t, "da_ban_giao")?, o(t, "cho_ban_giao")?);
    let ngoai_gcn = o(t, "ngoai_da_thu_gcn")?;
    let thua_b1 = o(t, "thua_buoc1")?;
    let o_ = |nhan: &str, gia_tri: String, phu: String, mau_phu: &str, goi_y: String| {
        let goi_y = GOI_Y_WEB.iter().find(|x| x.0 == nhan).map_or(goi_y, |x| x.1.to_string());
        d(vec![
            ("nhan", V::from(nhan)),
            ("gia_tri", V::Chu(gia_tri)),
            ("phu", V::Chu(phu)),
            ("mau_phu", V::from(mau_phu)),
            ("goi_y", V::Chu(goi_y)),
        ])
    };
    Ok(V::Ds(vec![
        o_(
            "Thửa Bước 1",
            if thua_b1.co() { so(thua_b1)? } else { "—".into() },
            if can.co() {
                format!("còn {} cần quy chủ", so(can)?)
            } else {
                String::new()
            },
            "do",
            goi_y_b1,
        ),
        o_("Hồ sơ quét", so_n(ho_so), String::new(), "", String::new()),
        o_(
            "Đã OCR",
            so_n(da_ocr),
            if ho_so > da_ocr {
                format!("còn {}", so_n(ho_so - da_ocr))
            } else {
                String::new()
            },
            "do",
            String::new(),
        ),
        o_(
            "Dòng đã kiểm",
            format!("{}/{}", so_n(cong(n(t, "da_kiem")?, n(t, "loai_bo")?)?), s("dong")?),
            if o(t, "chua_kiem")?.co() {
                format!("còn {}", s("chua_kiem")?)
            } else {
                String::new()
            },
            "do",
            "Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát".into(),
        ),
        o_(
            "Báo cáo Bước 5",
            s("so_bao_cao")?,
            if da_bg.rong() {
                String::new()
            } else {
                format!("{} hồ sơ đã bàn giao", so(da_bg)?)
            },
            "xam",
            format!(
                "Số file báo cáo đã xuất; {}/{} thôn đã có báo cáo{}",
                o(t, "thon_co_bao_cao")?.str().n()?,
                o(t, "so_thon")?.str().n()?,
                if da_bg.rong() {
                    String::new()
                } else {
                    format!(
                        ". Sổ bàn giao: {} hồ sơ đã bàn giao, {} hồ sơ đã kiểm chờ bàn giao",
                        so(da_bg)?,
                        so(cho_bg)?
                    )
                }
            ),
        ),
        o_(
            "Đã thu GCN (sổ)",
            if co_so { so_n(n0(t, "da_thu_gcn")?) } else { "—".into() },
            if co_so && ngoai_gcn.co() {
                format!("+{} ngoài phân loại", so(ngoai_gcn)?)
            } else {
                String::new()
            },
            "xam",
            goi_y_so,
        ),
    ]))
}

/// `_thanh`: mẫu số 0 → None.
fn thanh_mot(nhan: &str, a: i64, b: i64, chu_thich: &str) -> Kq<V> {
    if b == 0 {
        return Ok(V::Rong);
    }
    let x = chia(a, b)?;
    Ok(d(vec![
        ("chu", V::Chu(format!("{nhan}: {}", ty_le(a, b)?))),
        ("ty_le", V::Thuc(if x < 1.0 { x } else { 1.0 })),
        ("chu_thich", V::from(chu_thich)),
    ]))
}

fn thanh(kq: &Tu) -> Kq<V> {
    let t = tu(o(kq, "tong")?)?;
    let mut ra = vec![
        thanh_mot(
            "Quy chủ",
            n0(t, "b1_da_quy_chu")?,
            n0(t, "b1_can_quy_chu")?,
            "thửa cần quy chủ đã có tên chủ",
        )?,
        thanh_mot(
            "Hồ sơ đã nộp",
            cong(n0(t, "da_thu_gcn")?, n0(t, "don_da_nop")?)?,
            n0(t, "b1_co_chu")?,
            "thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)",
        )?,
        thanh_mot("OCR hồ sơ", n(t, "da_ocr")?, n(t, "ho_so")?, "hồ sơ quét đã có kết quả Bước 4")?,
        thanh_mot(
            "Rà soát OCR",
            cong(n(t, "da_kiem")?, n(t, "loai_bo")?)?,
            n(t, "dong")?,
            "dòng rà soát đã kiểm hoặc loại bỏ",
        )?,
    ];
    if !o(t, "da_ban_giao")?.rong() {
        let da = n(t, "da_ban_giao")?;
        ra.push(thanh_mot(
            "Bàn giao",
            da,
            cong(da, n0(t, "cho_ban_giao")?)?,
            "hồ sơ đã kiểm đã đánh dấu bàn giao (sổ bàn giao)",
        )?);
    }
    Ok(V::Ds(ra))
}

fn phan_loai_hien(kq: &Tu) -> Kq<V> {
    let pl = o(kq, "phan_loai")?;
    if !pl.co() {
        return Ok(V::Rong);
    }
    let pl = tu(pl)?;
    let nhom = o(pl, "nhom")?.ds().n()?;
    let mut hang = Vec::with_capacity(nhom.len() + 1);
    for r in nhom {
        let r = tu(r)?;
        hang.push((o(r, "nhom")?.clone(), r));
    }
    hang.push((V::from("Tổng"), tu(o(pl, "tong")?)?));
    let mut bang = Vec::new();
    for (ten, r) in hang {
        let can = n(r, "can_quy_chu")?;
        let da = n(r, "da_quy_chu")?;
        bang.push(d(vec![
            ("nhom", ten),
            ("so_thua", o(r, "so_thua")?.clone()),
            ("co_chu", o(r, "co_chu")?.clone()),
            ("can_quy_chu", V::So(can)),
            ("da_quy_chu", V::So(da)),
            ("chua_quy_chu", V::So(can - da)),
        ]));
    }
    let mut dong = Vec::new();
    let mut thu_tu = Vec::new();
    for r in nhom {
        let r = tu(r)?;
        let ten = o(r, "nhom")?;
        let (can, da) = (n(r, "can_quy_chu")?, n(r, "da_quy_chu")?);
        for (tt, so) in [
            ("Có chủ", o(r, "co_chu")?.clone()),
            ("Đã quy chủ", V::So(da)),
            ("Chưa quy chủ", V::So(can - da)),
        ] {
            dong.push((ten.clone(), tt.to_string(), so));
        }
        thu_tu.push(ten.clone());
    }
    Ok(d(vec![
        ("bang", V::Ds(bang)),
        ("bieu_do", bieu_do(dong, "Nhóm", "Thửa", thu_tu, true)),
    ]))
}

fn theo_to_hien(kq: &Tu) -> Kq<V> {
    let tt = o(kq, "theo_to")?;
    if !tt.co() {
        return Ok(V::Rong);
    }
    let tt = tu(tt)?;
    let cu = o::tu_hoac(o::get(tt, "thon_cu")).n()?;
    let thon = o(tt, "thon")?.ds().n()?;
    let (mut bang, mut dong, mut thu_tu) = (Vec::new(), Vec::new(), Vec::new());
    let mut chua_gan_to = true;
    for r in thon {
        let r = tu(r)?;
        let ten_v = o(r, "thon")?;
        let ten = if ten_v.co() { ten_v.clone() } else { V::from(CHUA_GAN) };
        let to: Vec<&str> = o::cac_chu(o(r, "to")?).n()?;
        if ten_v.co() && !to.is_empty() {
            chua_gan_to = false;
        }
        let cu_thon = o::tu_hoac(o::get(cu, &ten_v.str_hoac().n()?)).n()?;
        bang.push(d(vec![
            ("thon", ten.clone()),
            ("so_thua", o(r, "so_thua")?.clone()),
            ("con_quy_chu", o(r, "con_quy_chu")?.clone()),
            ("da_thu_gcn", o(r, "da_thu_gcn")?.clone()),
            ("da_nop_don", o(r, "da_nop_don")?.clone()),
            ("con_ho_so", o(r, "con_ho_so")?.clone()),
            ("to_2_cap", V::Chu(chuoi_day_to(&to).n()?)),
            ("to_3_cap", V::Chu(td::chuoi_to3(&td::nhom(tu(o(r, "to3")?)?).n()?).n()?)),
            ("thon_cu", V::Chu(td::chuoi_thon_cu(&td::nhom(cu_thon).n()?).n()?)),
        ]));
        for (k, c) in [
            ("Đã thu GCN", "da_thu_gcn"),
            ("Đã nộp đơn ĐKĐĐ", "da_nop_don"),
            ("Còn thu hồ sơ / đơn", "con_ho_so"),
            ("Chưa quy chủ", "con_quy_chu"),
        ] {
            dong.push((ten.clone(), k.to_string(), o(r, c)?.clone()));
        }
        thu_tu.push(ten);
    }
    Ok(d(vec![
        ("chua_gan_to", V::Dung(chua_gan_to)),
        ("co_thon_cu", V::Dung(!cu.0.is_empty())),
        ("bang", V::Ds(bang)),
        ("bieu_do", bieu_do(dong, "Thôn", "Thửa", thu_tu, true)),
    ]))
}

fn bao_cao_gan(bc: &V) -> Kq<String> {
    if !bc.co() {
        return Ok(String::new());
    }
    let bc = tu(bc)?;
    let dat = o(bc, "dat")?;
    let duoi = if dat.co() {
        " · đạt"
    } else if matches!(dat.that(), V::Dung(false)) {
        " · chưa đạt"
    } else {
        ""
    };
    Ok(format!("{}{duoi}", gio_hien(o(bc, "luc")?)?))
}

fn thon_hien(kq: &Tu) -> Kq<V> {
    let ds = o(kq, "thon")?.ds().n()?;
    if ds.is_empty() {
        return Ok(V::Rong);
    }
    let (mut bang, mut viec, mut chua) = (Vec::new(), Vec::new(), Vec::new());
    let (mut ocr, mut rs, mut ten) = (Vec::new(), Vec::new(), Vec::new());
    for r in ds {
        let r = tu(r)?;
        let don = o(r, "don")?;
        let don_t = if don.co() { Some(tu(don)?) } else { None };
        let mut cap = vec![
            ("thon", o(r, "thon")?.clone()),
            ("ho_so", o(r, "ho_so")?.clone()),
            ("da_ocr", o(r, "da_ocr")?.clone()),
            ("dong", o(r, "dong")?.clone()),
            ("da_kiem", o(r, "da_kiem")?.clone()),
            ("loai_bo", o(r, "loai_bo")?.clone()),
            ("chua_kiem", o(r, "chua_kiem")?.clone()),
            (
                "don",
                V::Chu(match don_t {
                    Some(x) => format!(
                        "{} hồ sơ, {} dòng chưa kiểm",
                        o(x, "ho_so")?.str().n()?,
                        o(x, "chua_kiem")?.str().n()?
                    ),
                    None => String::new(),
                }),
            ),
            ("bao_cao_gan_nhat", V::Chu(bao_cao_gan(o(r, "bao_cao")?)?)),
            ("ocr_gan_nhat", V::Chu(gio_hien(o(r, "ocr_luc")?)?)),
            ("viec", o(r, "viec")?.clone()),
        ];
        if !o::get(r, "da_ban_giao").rong() {
            cap.push(("da_ban_giao", o(r, "da_ban_giao")?.clone()));
            cap.push(("cho_ban_giao", o(r, "cho_ban_giao")?.clone()));
        }
        bang.push(d(cap));
        let ten_r = o(r, "thon")?;
        let (ho_so, da_ocr) = (o(r, "ho_so")?, o(r, "da_ocr")?);
        if ho_so.co() || da_ocr.co() {
            let (h, x) = (o::nguyen(ho_so).n()?, o::nguyen(da_ocr).n()?);
            ten.push(ten_r.clone());
            ocr.push((ten_r.clone(), "Đã OCR".to_string(), da_ocr.clone()));
            ocr.push((ten_r.clone(), "Chưa OCR".to_string(), V::So((h - x).max(0))));
            for (tt, k) in [(DA_KIEM, "da_kiem"), (LOAI_BO, "loai_bo"), (CHUA_KIEM, "chua_kiem")] {
                rs.push((ten_r.clone(), tt.to_string(), o(r, k)?.clone()));
            }
        }
        if ho_so.co() || da_ocr.co() || don.co() {
            let mut cau = o(r, "viec")?.str().n()?;
            if let Some(x) = don_t
                && o(x, "chua_kiem")?.co()
            {
                cau += &format!(" Đơn ĐKĐĐ: {} dòng chưa kiểm.", o(x, "chua_kiem")?.str().n()?);
            }
            viec.push(d(vec![("thon", ten_r.clone()), ("cau", V::Chu(cau))]));
        } else {
            chua.push(ten_r.clone());
        }
    }
    let co_viec = !ten.is_empty();
    Ok(d(vec![
        ("bang", V::Ds(bang)),
        (
            "bieu_do_ocr",
            if co_viec {
                bieu_do(ocr, "Thôn", "Hồ sơ quét", ten.clone(), true)
            } else {
                V::Rong
            },
        ),
        (
            "bieu_do_ra_soat",
            if co_viec {
                bieu_do(rs, "Thôn", "Dòng rà soát", ten, true)
            } else {
                V::Rong
            },
        ),
        ("viec", V::Ds(viec)),
        ("chua_ho_so", V::Ds(chua)),
    ]))
}

fn phien_hien(kq: &Tu) -> Kq<V> {
    let mut out = Vec::new();
    for p in o(kq, "phien")?.ds().n()? {
        let p = tu(p)?;
        let loai = o::o_chu(p, "loai").n()?;
        let b1 = loai == "phan_loai";
        let pl = o(p, "phan_loai")?;
        let (ho_so, lan, xong) = if b1 {
            let pl = tu(pl)?;
            let st = o(pl, "so_thua")?;
            (if st.co() { st.clone() } else { V::So(0) }, V::So(1), gio_hien(o(pl, "luc")?)?)
        } else {
            (
                o(p, "ho_so")?.clone(),
                o::so_dem(o(p, "lan_chay")?.ds().n()?.len()),
                gio_hien(o(p, "ocr_luc")?)?,
            )
        };
        let xong = format!("{xong}{}", if o(p, "dang_chay")?.co() { " (đang chạy)" } else { "" });
        let rs = o(p, "ra_soat")?;
        let ra_soat = if rs.co() {
            let rs = tu(rs)?;
            format!("{}/{} đã kiểm", cong(n(rs, DA_KIEM)?, n(rs, LOAI_BO)?)?, o(rs, "dong")?.str().n()?)
        } else {
            String::new()
        };
        let bc = o(p, "bao_cao")?.ds().n()?;
        let bao_cao = match bc.last() {
            Some(cuoi) => format!("{} lần, gần nhất {}", bc.len(), gio_hien(o(tu(cuoi)?, "luc")?)?),
            None => String::new(),
        };
        let Some(ten_loai) = LOAI_PHIEN.iter().find(|x| x.0 == loai) else {
            return nhuong("loại phiên lạ");
        };
        out.push(d(vec![
            ("ma", o(p, "ma")?.clone()),
            ("don_vi", o(p, "don_vi")?.clone()),
            ("loai", V::from(ten_loai.1)),
            ("ho_so", ho_so),
            ("lan_chay", lan),
            ("xong_luc", V::Chu(xong)),
            ("ra_soat", V::Chu(ra_soat)),
            ("bao_cao", V::Chu(bao_cao)),
        ]));
    }
    Ok(V::Ds(out))
}

/// `than_dia_ban` + gợi ý của bản web + su_kien_id.
fn than_dia_ban(kq: &Tu, dia_ban: &str, su_kien_id: i64) -> Kq<V> {
    let mut cap = vec![
        ("dia_ban", V::from(dia_ban)),
        ("ten", o(kq, "ten")?.clone()),
        ("co_du_lieu", o(kq, "co_du_lieu")?.clone()),
    ];
    if !o(kq, "co_du_lieu")?.co() {
        cap.push(("cau", V::from(CAU_CHUA_CO_KQ)));
    } else {
        let mut gom = Vec::new();
        for b in o(kq, "bao_cao_gom")?.ds().n()? {
            let b = tu(b)?;
            gom.push(d(vec![("file", o(b, "file")?.clone()), ("luc", V::Chu(gio_hien(o(b, "luc")?)?))]));
        }
        let loi_bg = o::get(kq, "loi_ban_giao");
        cap.extend([
            ("o_so", o_so(kq)?),
            ("thanh", thanh(kq)?),
            ("phan_loai", phan_loai_hien(kq)?),
            ("theo_to", theo_to_hien(kq)?),
            ("thon", thon_hien(kq)?),
            ("phien", phien_hien(kq)?),
            ("bao_cao_gom", V::Ds(gom)),
            ("canh_bao_ban_giao", if loi_bg.co() { loi_bg.clone() } else { V::from("") }),
        ]);
    }
    cap.push(("su_kien_id", V::So(su_kien_id)));
    Ok(d(cap))
}

/// `dong_dia_ban`: một dòng bảng Mọi địa bàn.
fn dong_dia_ban(kq: &Tu) -> Kq<V> {
    let t = tu(o(kq, "tong")?)?;
    let co_so = o(kq, "so")?.co();
    let s = |k: &str| so(o(t, k)?);
    let thua_b1 = if !o(t, "thua_buoc1")?.co() {
        "0".to_string()
    } else if o(t, "b1_co_chu")?.rong() {
        s("thua_buoc1")?
    } else {
        format!(
            "{} — {} có chủ / {} cần quy chủ",
            s("thua_buoc1")?,
            s("b1_co_chu")?,
            s("b1_can_quy_chu")?
        )
    };
    let cap_nhat = gio_hien(o(kq, "cap_nhat")?)?;
    Ok(d(vec![
        ("ma", o(kq, "dia_ban")?.clone()),
        ("ten", o(kq, "ten")?.clone()),
        ("thua_buoc1", V::Chu(thua_b1)),
        ("ho_so", o(t, "ho_so")?.clone()),
        ("da_ocr", o(t, "da_ocr")?.clone()),
        (
            "dong_da_kiem",
            V::Chu(ty_le(cong(n(t, "da_kiem")?, n(t, "loai_bo")?)?, n(t, "dong")?)?),
        ),
        (
            "thon_co_bao_cao",
            V::Chu(format!("{}/{}", o(t, "thon_co_bao_cao")?.str().n()?, o(t, "so_thon")?.str().n()?)),
        ),
        (
            "da_thu_gcn",
            V::Chu(if co_so {
                ty_le(n0(t, "da_thu_gcn")?, n0(t, "so_thua")?)?
            } else {
                "chưa có sổ".into()
            }),
        ),
        (
            "ngoai_phan_loai",
            V::Chu(if co_so && o(t, "ngoai_so_thua")?.co() {
                format!("{} thửa, {} đã thu GCN", s("ngoai_so_thua")?, s("ngoai_da_thu_gcn")?)
            } else {
                String::new()
            }),
        ),
        (
            "cap_nhat",
            V::Chu(if cap_nhat.is_empty() {
                "chưa có dữ liệu".into()
            } else {
                cap_nhat
            }),
        ),
    ]))
}

/// `theo_thoi_gian` + `them_moc`: moc = [(ngày, nội dung mốc)] theo ngày.
fn theo_thoi_gian(kq: &Tu, ky: &str, moc: &[(Ngay, V)], den: Ngay) -> Kq<V> {
    let tuan = ky == "tuan";
    let cac_su_kien = o(kq, "su_kien")?.ds().n()?;
    let mut su_kien = Vec::new();
    for (loai, nhan, don_vi) in LOAI_SU_KIEN {
        // sorted(set, key=casefold): hai tên chỉ khác hoa thường thì thứ tự của Python tùy lần chạy
        let mut ten: HashMap<String, &str> = HashMap::new();
        for e in cac_su_kien {
            let e = tu(e)?;
            if o(e, "loai")?.chu() == Some(loai) {
                let t = o::o_chu(e, "thon").n()?;
                if ten.insert(py::casefold(t), t).is_some_and(|cu| cu != t) {
                    return nhuong("hai thôn chỉ khác hoa thường");
                }
            }
        }
        let g = td::gom(cac_su_kien, &V::from(loai), tuan, den).n()?;
        if !g.co() {
            continue;
        }
        let g = tu(&g)?;
        let cac_ky = o(g, "ky")?.ds().n()?.to_vec();
        let cong_don = o(g, "cong_don")?.ds().n()?;
        let mut cot = Vec::new();
        for r in o(g, "bang")?.ds().n()? {
            let r = tu(r)?;
            cot.push((o(r, "Kỳ")?.clone(), o::o_chu(r, "Thôn").n()?.to_string(), o(r, "Số")?.clone()));
        }
        let mut dong_cd = Vec::new();
        for x in cong_don {
            let [k, so] = x.ds().n()? else {
                return nhuong("cộng dồn không phải cặp");
            };
            dong_cd.push(d(vec![("ky", k.clone()), ("so", so.clone())]));
        }
        let cuoi = match cong_don.last().map(|x| x.ds()) {
            Some(Ok([_, so])) => so.clone(),
            _ => return nhuong("cộng dồn trống"),
        };
        su_kien.push(d(vec![
            ("loai", V::from(loai)),
            ("nhan", V::from(nhan)),
            ("don_vi", V::from(don_vi)),
            ("cong_don_cuoi", cuoi),
            ("cot", bieu_do(cot, "Kỳ", &format!("{nhan} ({don_vi})"), cac_ky.clone(), false)),
            (
                "cong_don",
                d(vec![
                    ("truc_so", V::Chu(format!("Cộng dồn ({don_vi})"))),
                    ("thu_tu", V::Ds(cac_ky)),
                    ("dong", V::Ds(dong_cd)),
                ]),
            ),
        ]));
    }
    let (mut cau_mot_moc, mut duong, mut chu_thich_ky, mut cot_ky, mut bang_ky) =
        (String::new(), V::Rong, String::new(), Vec::new(), Vec::new());
    if let [(ngay, nd)] = moc {
        let t = tu(o(tu(nd)?, "tong")?)?;
        let lay = |k: &str| o::get(t, k);
        let gcn = lay("da_thu_gcn");
        cau_mot_moc = format!(
            "Mới có một mốc ({ngay}): dòng đã kiểm {}, đã thu GCN {}, hồ sơ đã OCR {}. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ.",
            t.lay("da_kiem").map_or_else(|| Ok("0".into()), V::str).n()?,
            if gcn.co() { gcn.str().n()? } else { "0".into() },
            t.lay("da_ocr").map_or_else(|| Ok("0".into()), V::str).n()?,
        );
    } else if !moc.is_empty() {
        let cap: Vec<V> = moc.iter().map(|(n, x)| V::Bo(vec![V::Ngay(*n), x.clone()])).collect();
        let ch = td::chuoi_moc(&cap, tuan).n()?;
        let ch = tu(&ch)?;
        let mut dong = Vec::new();
        for r in o(ch, "ngay")?.ds().n()? {
            let r = tu(r)?;
            let Some(ngay) = o(r, "Ngày")?.ngay() else {
                return nhuong("mốc không có ngày");
            };
            for (_, nh) in CHI_SO_MOC {
                dong.push(d(vec![
                    ("ngay", V::Chu(ngay.iso())),
                    ("chi_so", V::from(nh)),
                    ("so", o(r, nh)?.clone()),
                ]));
            }
        }
        duong = d(vec![
            ("chi_so", V::from(CHI_SO_MOC.iter().map(|x| x.1.to_string()).collect::<Vec<_>>())),
            (
                "mau",
                V::from(MAU_XAM.iter().take(CHI_SO_MOC.len()).map(|x| (*x).to_string()).collect::<Vec<_>>()),
            ),
            ("dong", V::Ds(dong)),
        ]);
        chu_thich_ky = format!(
            "Tăng trong {} (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)",
            if tuan { "tuần" } else { "tháng" }
        );
        cot_ky.push(d(vec![("khoa", V::from("ky")), ("nhan", V::from("Kỳ"))]));
        for (k, nh) in CHI_SO_MOC {
            cot_ky.push(d(vec![("khoa", V::from(k)), ("nhan", V::from(nh)), ("so", V::Dung(true))]));
        }
        for r in o(ch, "ky")?.ds().n()? {
            let r = tu(r)?;
            let mut cap = vec![("ky", o(r, "Kỳ")?.clone())];
            for (k, nh) in CHI_SO_MOC {
                cap.push((k, o(r, nh)?.clone()));
            }
            bang_ky.push(d(cap));
        }
    }
    Ok(d(vec![
        ("ky", V::from(ky)),
        ("su_kien", V::Ds(su_kien)),
        ("so_moc", o::so_dem(moc.len())),
        ("cau_mot_moc", V::Chu(cau_mot_moc)),
        ("duong", duong),
        ("chu_thich_ky", V::Chu(chu_thich_ky)),
        ("cot_ky", V::Ds(cot_ky)),
        ("bang_ky", V::Ds(bang_ky)),
        ("loi_moc", V::from("")),
    ]))
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// Địa bàn phường / đặc khu: chữ TDP, "(cả phường)" (routers/tien_do.theo_cap, 28/11/2026) — bản Python trả lời.
async fn khong_phai_xa(kn: &mut PgConnection, id: i64) -> Kq<()> {
    if loi::thon::chu_thon(super::bao_cao_ngay::cap_xa(kn, id).await?.2) != "thôn" {
        return Err(Loi::Nhuong("địa bàn phường / đặc khu"));
    }
    Ok(())
}

/// GET /api/v1/dia-ban/{id}/tien-do
pub async fn dia_ban(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    khong_phai_xa(&mut kn, id).await?;
    // đọc TRƯỚC khi tính: thay đổi xen giữa vẫn tới trang qua luồng sự kiện
    let su_kien_id: i64 = sqlx::query_scalar("SELECT coalesce(max(id), 0) FROM su_kien")
        .fetch_one(&mut *kn)
        .await?;
    let t = doc(&mut kn, id).await?;
    tra(kn).await?;
    dong_bo(|| json::in_ra(&than_dia_ban(&tinh(&t)?, &t.ma, su_kien_id)?))
}

/// GET /api/v1/dia-ban/{id}/tien-do/theo-thoi-gian?ky=
pub async fn theo_thoi_gian_tuyen(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let ky = yc.truy_van().chu("ky")?.unwrap_or("tuan").to_string();
    if ky != "tuan" && ky != "thang" {
        return nhuong("kỳ lạ"); // 422 do Python viết
    }
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    khong_phai_xa(&mut kn, id).await?;
    let mut moc = Vec::new();
    for r in
        sqlx::query("SELECT to_char(ngay, 'YYYY-MM-DD') AS ngay, du_lieu::text AS d FROM tien_do_moc WHERE dia_ban_id = $1 ORDER BY ngay")
            .bind(id)
            .fetch_all(&mut *kn)
            .await?
    {
        let ngay: String = r.try_get("ngay")?;
        let ngay = doc_ngay_iso(&ngay).n()?.ok_or(Loi::Nhuong("ngày mốc lạ"))?;
        moc.push((ngay, doc_j(r.try_get("d")?)?));
    }
    let t = doc(&mut kn, id).await?;
    let hom_nay: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
        .fetch_one(&mut *kn)
        .await?;
    let den = doc_ngay_iso(&hom_nay).n()?.ok_or(Loi::Nhuong("ngày hôm nay lạ"))?;
    tra(kn).await?;
    dong_bo(|| {
        let moc: Vec<(Ngay, V)> = moc.iter().map(|(n, x)| (*n, x.v())).collect();
        json::in_ra(&theo_thoi_gian(&tinh(&t)?, &ky, &moc, den)?)
    })
}

/// GET /api/v1/tien-do/tong-quan: địa bàn người này được xem (quản trị viên: tất cả, trừ địa bàn đã cất), theo mã.
pub async fn tong_quan(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let (mut kn, ai) = yc.vao().await?;
    let ids: Vec<i64> = if ai.la_admin() {
        sqlx::query_scalar("SELECT id FROM dia_ban WHERE cat_luc IS NULL ORDER BY ma")
            .fetch_all(&mut *kn)
            .await?
    } else {
        sqlx::query_scalar(
            "SELECT id FROM dia_ban WHERE cat_luc IS NULL AND id IN (SELECT dia_ban_id FROM quyen_dia_ban WHERE nguoi_dung_id = $1) ORDER BY ma",
        )
        .bind(ai.nguoi_id)
        .fetch_all(&mut *kn)
        .await?
    };
    // đọc hết rồi trả kết nối, tính sau (xem `tra`): bộ nhớ giữ dữ liệu thô của mọi địa bàn được xem cùng lúc
    let mut cac = Vec::with_capacity(ids.len());
    for id in ids {
        cac.push(doc(&mut kn, id).await?);
    }
    tra(kn).await?;
    let mut dong = Vec::with_capacity(cac.len());
    for t in cac {
        dong.push(dong_bo(|| -> Kq<String> {
            let mut s = String::new();
            json::viet(&mut s, &dong_dia_ban(&tinh(&t)?)?)?;
            Ok(s)
        })?);
    }
    Ok(format!("{{\"dong\":[{}],\"loi\":[]}}", dong.join(",")).into_bytes())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn so_kieu_viet() {
        for (n, s) in [(0, "0"), (999, "999"), (1000, "1.000"), (28631, "28.631"), (-1234567, "-1.234.567")] {
            assert_eq!(so_n(n), s);
        }
    }

    #[test]
    fn ty_le_nhu_python() {
        assert_eq!(ty_le(13, 40).unwrap(), "13/40 (32 %)");
        assert_eq!(ty_le(1, 8).unwrap(), "1/8 (12 %)"); // 12.5 → 12
        assert_eq!(ty_le(3, 8).unwrap(), "3/8 (38 %)"); // 37.5 → 38
        assert_eq!(ty_le(5, 0).unwrap(), "—");
    }

    #[test]
    fn ten_tep_nhu_purepath() {
        for (a, b) in [
            ("dot/a/b.xlsx", "b.xlsx"),
            ("b.xlsx", "b.xlsx"),
            ("a/b/", "b"),
            ("", ""),
            (".", ""),
            ("a/.", "a"),
            ("..", ".."),
        ] {
            assert_eq!(ten_tep(a), b, "{a}");
        }
    }
}
