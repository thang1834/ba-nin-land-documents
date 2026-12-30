//! Tuyến ghi đơn ĐKĐĐ (routers/don_dkdd.py): lưu đơn (kèm tự điền Thông tin chủ), hủy, ký bù, bổ sung CCCD, tệp thiếu. Cùng địa bàn
//! sửa đơn của nhau (24/11/2026); Hủy chỉ người lưu + quản trị viên (403).
//!
//! Nhường Python: đơn đã chuyển vào OCR mà lần ghi phải gỡ / thay phần của đơn ở OCR (`_detach_from_ocr`, `_replace_transferred_form` — việc máy thợ, hồ sơ
//! quét, phiên OCR), tệp đã bị dọn khỏi đĩa mà chỉ còn trên Drive (bản Python tải về), kho tệp đặt bằng đường dẫn tương đối.
//! Tải tệp lên (PUT …/tep/{sha256}) ở don_tep.rs, chữ ký chờ ở don_ky_cho.rs, Chuyển vào OCR ở don_chuyen.rs. Ở lại Python: In cả ngày
//! (GET …/don/in — ghép PDF bằng pypdf, bản Rust không dựng trùng từng byte được).

use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ma::{khoa_ma_ho_so, ma_tu_thu_muc};
use loi::py::noi_tu;
use regex::Regex;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::chu_don::dien_chu;
use super::than::{Chu, Than, mau};
use super::tra_v;
use super::{Ghi, TraLoi};
use crate::csdl::{gio, gio_hay_trong};
use crate::loi_api::{Kq, Loi, api, cam, khong_co};
use crate::tuyen::ban_do::json::{self, J};
use crate::{sql_gio, sql_gio_vn};

const DOI_TUONG: &str = "don_dkdd";
/// don_dkdd.FORM_LOCK_KEY
pub(super) const KHOA_DON: i32 = 731_420_003;
/// kho_tam.LOI_MA
pub(super) const LOI_MA: &str = "Mã hồ sơ phải có chữ số, không chứa \\ / : * ? \" < > |, tối đa 40 ký tự (ví dụ AA 00305474)";
/// don_dang_ky.MAU
const MAU: [(&str, &str); 3] = [("dat_o", "Đất ở"), ("nn1", "Nông nghiệp 1 thửa"), ("nnN", "Nông nghiệp nhiều thửa")];
/// don_dkdd.ID_CARD_FIELDS
pub(super) const O_THE: [&str; 6] = ["so", "ho_ten", "ngay_sinh", "gioi_tinh", "dia_chi", "nguon"];
/// (khóa của `tep`, cột) — don_dkdd.FILE_KINDS
const FILE_KINDS: [(&str, &str); 5] = [
    ("don", "tep_don_id"),
    ("cccd", "tep_cccd_id"),
    ("chu_ky", "tep_chu_ky_id"),
    ("truoc", "tep_truoc_id"),
    ("sau", "tep_sau_id"),
];
const DANH_SACH_BAM_TOI_DA: usize = 500;
const I64: (i64, i64) = (i64::MIN, i64::MAX);

mau!(SHA, r"^[0-9a-f]{64}$");
static SHA_DUNG: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"\A[0-9a-f]{64}\z").ok());

const CHU_MA_KHACH: Chu = Chu {
    it: 4,
    nhieu: 80,
    mau: None,
};
const CHU_MA: Chu = Chu {
    it: 1,
    nhieu: 60,
    mau: None,
};
const CHU_THON: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};
const CHU_HO_TEN: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};
const CHU_MAU: Chu = Chu {
    it: 0,
    nhieu: 10,
    mau: None,
};
const CHU_DON_ID: Chu = Chu {
    it: 0,
    nhieu: 40,
    mau: None,
};
const CHU_SHA: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&SHA),
};

// ------------------------------------------------------------------------------------------------------------ kho tệp
/// Kho tệp (trung_tam/kho_tep.KhoTep): chưa đặt → 503; đường dẫn tương đối (hai tiến trình khác thư mục chạy) → nhường.
pub(super) fn kho(g: &Ghi<'_>) -> Kq<PathBuf> {
    match &g.app.cau_hinh.kho_tep {
        None => Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_co_kho_tep",
            "Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — báo quản trị viên.",
            None,
        )),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

fn la_tep(p: &Path) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_file())
}

/// KhoTep.co: có trên đĩa, hoặc có dấu "đã lên Drive" khi máy chủ nối Drive.
fn kho_co(g: &Ghi<'_>, goc: &Path, sha: &str) -> bool {
    let (a, b) = (sha.get(..2).unwrap_or_default(), sha.get(2..4).unwrap_or_default());
    la_tep(&goc.join(a).join(b).join(sha)) || (g.app.cau_hinh.co_drive && la_tep(&goc.join(".drive").join(a).join(b).join(sha)))
}

/// _uploaded_file_ids: {sha256: tep_id} của các tệp đã tải lên ở địa bàn này và còn trong kho.
async fn da_tai_len(g: &mut Ghi<'_>, goc: &Path, db: i64, shas: &[String]) -> Kq<Vec<(String, i64)>> {
    if shas.is_empty() {
        return Ok(Vec::new());
    }
    let co: Vec<(String, i64)> = sqlx::query_as(
        "SELECT t.sha256, t.id FROM tep t JOIN tep_tai_len l ON l.tep_id = t.id WHERE l.dia_ban_id = $1 AND t.sha256 = ANY($2)",
    )
    .bind(db)
    .bind(shas)
    .fetch_all(&mut *g.kn)
    .await?;
    Ok(co.into_iter().filter(|(s, _)| kho_co(g, goc, s)).collect())
}

/// _attached_file_ids: [(cột, tep_id)] của các tệp gửi kèm (theo thứ tự FILE_KINDS); thiếu → 409 thieu_tep.
async fn tep_ids(g: &mut Ghi<'_>, goc: &Path, db: i64, tep: &[(&str, Option<String>)]) -> Kq<Result<Vec<(&'static str, i64)>, TraLoi>> {
    let gui: Vec<(&str, &String)> = tep
        .iter()
        .filter_map(|(k, v)| v.as_ref().filter(|s| !s.is_empty()).map(|s| (*k, s)))
        .collect();
    let mut shas: Vec<String> = gui.iter().map(|x| x.1.clone()).collect();
    shas.sort_unstable();
    shas.dedup();
    let co = da_tai_len(g, goc, db, &shas).await?;
    let thieu: Vec<&String> = shas.iter().filter(|s| !co.iter().any(|(x, _)| x == *s)).collect();
    if !thieu.is_empty() {
        let cau = format!("{} tệp của đơn chưa có trên máy chủ — tải tệp lên trước.", thieu.len());
        let ds = V::Ds(thieu.iter().map(|s| V::from(s.as_str())).collect());
        return Ok(Err(tra_v::loi(StatusCode::CONFLICT, "thieu_tep", &cau, vec![("thieu", ds)])?));
    }
    let mut ra = Vec::new();
    for (k, s) in gui {
        let cot = FILE_KINDS.iter().find(|x| x.0 == k).map(|x| x.1).ok_or(Loi::Nhuong("loại tệp"))?;
        let id = co.iter().find(|(x, _)| x == s).map(|x| x.1).ok_or(Loi::Nhuong("tệp"))?;
        ra.push((cot, id));
    }
    Ok(Ok(ra))
}

// ------------------------------------------------------------------------------------------------------------ một đơn
macro_rules! cot_don {
    () => {
        concat!(
            "d.id, d.dia_ban_id, d.ma_khach, d.ma, d.khoa_ma, d.thon, d.ho_ten, d.mau, d.so_thua, to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay_luu,
             to_char(d.ngay_luu, 'DD/MM/YYYY') AS ngay_vn, ",
            sql_gio!("d.ky_bu_luc"),
            " AS ky_bu_luc, d.trang_thai, d.nguon, d.phien_ban,
               CASE WHEN d.form #> '{may_quan_tri,gio_ro}' = 'false' THEN '' ELSE ",
            sql_gio_vn!("d.tao_luc", "HH24:MI"),
            " END AS gio, ",
            sql_gio!("d.tao_luc"),
            " AS tao_luc, d.chuyen::text AS chuyen, d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id,
               (SELECT sha256 FROM tep WHERE id = d.tep_don_id) AS sha_don, (SELECT sha256 FROM tep WHERE id = d.tep_cccd_id) AS sha_cccd,
               (SELECT sha256 FROM tep WHERE id = d.tep_chu_ky_id) AS sha_chu_ky, (SELECT sha256 FROM tep WHERE id = d.tep_truoc_id) AS sha_truoc,
               (SELECT sha256 FROM tep WHERE id = d.tep_sau_id) AS sha_sau,
               d.chu_ky_cho_tep_id IS NOT NULL AS chu_ky_cho, d.chu_ky_cho_boi, ",
            sql_gio!("d.chu_ky_cho_luc"),
            " AS chu_ky_cho_luc, d.nguoi_dung_id, d.form::text AS form"
        )
    };
}

/// Một đơn đọc từ CSDL: ra_don dựng sẵn (dạng J) và các cột tuyến cần.
pub(super) struct Don {
    pub(super) id: i64,
    dia_ban_id: i64,
    pub(super) ma: String,
    khoa_ma: String,
    pub(super) thon: String,
    ho_ten: String,
    mau: String,
    ngay_luu: String,
    ngay_vn: String,
    pub(super) trang_thai: String,
    nguon: String,
    pub(super) phien_ban: i32,
    nguoi_dung_id: Option<i64>,
    co_gt: bool,
    pub(super) tep: [Option<i64>; 5],
    pub(super) form: J,
    /// ra_don(d, sha, form=True) — chỉ các phần dựng từ cột
    ra: Vec<(&'static str, J)>,
    pub(super) sha: [Option<String>; 5],
}

fn chu_j(s: impl Into<Box<str>>) -> J {
    J::Chu(s.into())
}

fn hay_rong(v: Option<String>) -> J {
    v.map_or(J::Rong, chu_j)
}

fn doc_don(r: &PgRow) -> Kq<Don> {
    let tep: [Option<i64>; 5] = [
        r.try_get("tep_don_id")?,
        r.try_get("tep_cccd_id")?,
        r.try_get("tep_chu_ky_id")?,
        r.try_get("tep_truoc_id")?,
        r.try_get("tep_sau_id")?,
    ];
    let sha: [Option<String>; 5] = [
        r.try_get("sha_don")?,
        r.try_get("sha_cccd")?,
        r.try_get("sha_chu_ky")?,
        r.try_get("sha_truoc")?,
        r.try_get("sha_sau")?,
    ];
    let form = tra_v::cot_j(r, "form")?.unwrap_or(J::Rong);
    let chuyen = tra_v::cot_j(r, "chuyen")?.unwrap_or(J::Rong);
    let (id, dia_ban_id): (i64, i64) = (r.try_get("id")?, r.try_get("dia_ban_id")?);
    let so_thua: i32 = r.try_get("so_thua")?;
    let phien_ban: i32 = r.try_get("phien_ban")?;
    let co_gt = tep[1].is_some() || tep[3].is_some();
    let ra = vec![
        ("id", J::So(id)),
        ("dia_ban_id", J::So(dia_ban_id)),
        ("ma_khach", chu_j(r.try_get::<String, _>("ma_khach")?)),
        ("ma", chu_j(r.try_get::<String, _>("ma")?)),
        ("thon", chu_j(r.try_get::<String, _>("thon")?)),
        ("ho_ten", chu_j(r.try_get::<String, _>("ho_ten")?)),
        ("mau", chu_j(r.try_get::<String, _>("mau")?)),
        ("so_thua", J::So(i64::from(so_thua))),
        ("ngay_luu", chu_j(r.try_get::<String, _>("ngay_luu")?)),
        ("ky_bu_luc", hay_rong(gio_hay_trong(r, "ky_bu_luc")?)),
        ("trang_thai", chu_j(r.try_get::<String, _>("trang_thai")?)),
        ("nguon", chu_j(r.try_get::<String, _>("nguon")?)),
        ("phien_ban", J::So(i64::from(phien_ban))),
        ("gio", chu_j(r.try_get::<String, _>("gio")?)),
        ("tao_luc", chu_j(gio(r, "tao_luc")?)),
        ("chuyen", chuyen),
        ("co_chu_ky", J::Dung(tep[2].is_some())),
        ("co_gt", J::Dung(co_gt)),
        ("tep", J::Rong), // thay theo có / không sha ở ra_don
        ("chu_ky_cho", J::Dung(r.try_get("chu_ky_cho")?)),
        ("chu_ky_cho_boi", chu_j(r.try_get::<String, _>("chu_ky_cho_boi")?)),
        ("chu_ky_cho_luc", hay_rong(gio_hay_trong(r, "chu_ky_cho_luc")?)),
    ];
    if crate::csdl::co_chu_sa(&in_j(&form)?) || crate::csdl::co_chu_sa(&in_j(&ra[15].1)?) {
        return Err(Loi::Nhuong("JSONB có khóa _sa…"));
    }
    kiem_gio_ro(&form)?;
    Ok(Don {
        id,
        dia_ban_id,
        ma: r.try_get("ma")?,
        khoa_ma: r.try_get("khoa_ma")?,
        thon: r.try_get("thon")?,
        ho_ten: r.try_get("ho_ten")?,
        mau: r.try_get("mau")?,
        ngay_luu: r.try_get("ngay_luu")?,
        ngay_vn: r.try_get("ngay_vn")?,
        trang_thai: r.try_get("trang_thai")?,
        nguon: r.try_get("nguon")?,
        phien_ban,
        nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        co_gt,
        tep,
        form,
        ra,
        sha,
    })
}

/// don_dkdd.gio_ro: `((d.form or {}).get('may_quan_tri') or {}).get(…)` — form hay form.may_quan_tri có giá trị mà không phải dict thì
/// ra_don của Python lỗi 500 (giao dịch bỏ, đơn không được lưu): nhường — kiểm trước khi ghi để khỏi tốn số id của đơn.
fn kiem_gio_ro(form: &J) -> Kq<()> {
    let hong = match form {
        J::Tu(_) => form.lay("may_quan_tri").is_some_and(|v| dung(v) && !matches!(v, J::Tu(_))),
        v => dung(v),
    };
    if hong {
        return Err(Loi::Nhuong("form.may_quan_tri không phải dict: ra_don của Python lỗi"));
    }
    Ok(())
}

pub(super) fn in_j(v: &J) -> Kq<String> {
    tra_v::in_ra(&v.v())
}

impl Don {
    /// don_dkdd.ra_don(d, sha?, form?) dạng J; `them`: các khóa thêm sau cùng.
    pub(super) fn ra_don(&self, co_sha: bool, co_form: bool, them: Vec<(&'static str, J)>) -> J {
        let mut ra: Vec<(Box<str>, J)> = Vec::with_capacity(self.ra.len() + 4);
        for (k, v) in &self.ra {
            let v = if *k == "tep" {
                J::Tu(
                    FILE_KINDS
                        .iter()
                        .zip(&self.sha)
                        .map(|((k, _), s)| ((*k).into(), if co_sha { hay_rong(s.clone()) } else { J::Rong }))
                        .collect(),
                )
            } else {
                v.clone()
            };
            ra.push(((*k).into(), v));
        }
        if co_form {
            ra.push(("form".into(), self.form.clone()));
        }
        for (k, v) in them {
            ra.push((k.into(), v));
        }
        J::Tu(ra)
    }

    /// don_dkdd.xoa_duoc: hủy được — người lưu + quản trị viên.
    fn xoa_duoc(&self, g: &Ghi<'_>) -> bool {
        g.ai.la_admin() || self.nguoi_dung_id == Some(g.ai.nguoi_id)
    }
}

pub(super) async fn doc(g: &mut Ghi<'_>, sql: &'static str, id: i64) -> Kq<Option<Don>> {
    sqlx::query(sql)
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
        .map(|r| doc_don(&r))
        .transpose()
}

pub(super) const MOT: &str = concat!("SELECT ", cot_don!(), " FROM don_dkdd d WHERE d.id = $1");

/// _don(phien, ai, id_, 'sua'): không có → 404, không quyền sửa địa bàn → 403 (cùng địa bàn sửa đơn của nhau).
async fn don_sua(g: &mut Ghi<'_>, id: i64) -> Kq<Don> {
    let d = doc(g, MOT, id)
        .await?
        .ok_or_else(|| khong_co("Không có đơn này (có thể đã bị xóa)."))?;
    g.kiem_quyen(d.dia_ban_id, true).await?;
    Ok(d)
}

fn tra_j(g_status: StatusCode, j: &J) -> Kq<(StatusCode, String)> {
    Ok((g_status, in_j(j)?))
}

/// dong_bo._phat của đơn: {'ngay_luu', 'trang_thai', 'phien_ban'}.
pub(super) async fn phat_don(g: &mut Ghi<'_>, loai: &str, d: &Don) -> Kq<()> {
    let du_lieu = in_j(&J::Tu(vec![
        ("ngay_luu".into(), chu_j(d.ngay_luu.as_str())),
        ("trang_thai".into(), chu_j(d.trang_thai.as_str())),
        ("phien_ban".into(), J::So(i64::from(d.phien_ban))),
    ]))?;
    g.phat_v(loai, DOI_TUONG, &d.id.to_string(), d.dia_ban_id, du_lieu).await
}

fn dict_j(cap: Vec<(&str, J)>) -> J {
    J::Tu(cap.into_iter().map(|(k, v)| (k.into(), v)).collect())
}

/// dong_bo.cap_nhat lệch phiên bản / không còn → 409 kèm bản mới (ra_don không sha) / 404.
async fn con_khong(g: &mut Ghi<'_>, id: i64) -> Kq<TraLoi> {
    match doc(g, MOT, id).await? {
        None => Err(khong_co("Không có bản ghi này (có thể đã bị xóa).")),
        Some(h) => tra_v::loi(
            StatusCode::CONFLICT,
            "du_lieu_doi",
            "Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.",
            vec![("hien_tai", h.ra_don(false, false, Vec::new()).v())],
        ),
    }
}

// ------------------------------------------------------------------------------------------------------------ POST /dia-ban/{id}/tep/thieu
pub async fn tep_thieu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = g.than()?;
    let ds = t.ds_chu("sha256");
    let ds = t.bat_buoc("sha256", ds);
    if ds.len() > DANH_SACH_BAM_TOI_DA {
        t.sai("sha256");
    }
    t.xong()?;
    g.dia_ban(db, true).await?;
    let goc = kho(g)?;
    let mut ds_rieng: Vec<String> = Vec::new();
    for s in ds {
        if !ds_rieng.contains(&s) {
            ds_rieng.push(s);
        }
    }
    let dung = SHA_DUNG.as_ref().ok_or(Loi::Nhuong("mẫu regex"))?;
    if ds_rieng.iter().any(|s| !dung.is_match(s)) {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Có sha256 sai dạng trong danh sách.",
            vec![("truong", V::from("sha256"))],
        );
    }
    let co = da_tai_len(g, &goc, db, &ds_rieng).await?;
    let thieu: Vec<V> = ds_rieng
        .iter()
        .filter(|s| !co.iter().any(|(x, _)| x == *s))
        .map(|s| V::from(s.as_str()))
        .collect();
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("thieu", thieu);
        V::Tu(t)
    })?;
    Ok(TraLoi {
        status: StatusCode::OK,
        than: than.into_bytes(),
        phat_lai: false,
        huy: false,
        sau: None,
    })
}

// ------------------------------------------------------------------------------------------------------------ POST /dia-ban/{id}/don
/// Mã các phiên OCR của địa bàn có hồ sơ cùng khóa mã (ma_da_ocr), xếp tên.
pub(super) async fn ma_da_ocr(g: &mut Ghi<'_>, db: i64, khoa: &str) -> Kq<Vec<String>> {
    let cap: Vec<(String, String)> =
        sqlx::query_as("SELECT h.ma, p.ma FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id WHERE p.dia_ban_id = $1")
            .bind(db)
            .fetch_all(&mut *g.kn)
            .await?;
    let mut ra: Vec<String> = cap.into_iter().filter(|(m, _)| khoa_ma_ho_so(m) == khoa).map(|x| x.1).collect();
    ra.sort_unstable();
    ra.dedup();
    Ok(ra)
}

/// _read_id_card: kết quả đọc thẻ của đơn đang mở `don_id` (ở địa bàn — của ai cũng được từ 27/11/2026) → dict | None.
async fn the_da_doc(g: &mut Ghi<'_>, db: i64, don_id: &str) -> Kq<Option<J>> {
    if don_id.is_empty() || don_id.chars().count() > 18 || !don_id.chars().all(char::is_numeric) {
        return Ok(None);
    }
    if !don_id.bytes().all(|b| b.is_ascii_digit()) {
        return Err(Loi::Nhuong("mã đơn đang mở là chữ số Unicode"));
    }
    let id: i64 = don_id.parse().map_err(|_| Loi::Nhuong("mã đơn đang mở"))?;
    let kq: Option<Option<String>> = sqlx::query_scalar("SELECT ket_qua::text FROM don_mo WHERE id = $1 AND dia_ban_id = $2")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    let kq = match kq.flatten() {
        Some(s) => json::doc(s.as_bytes())?,
        None => J::Rong,
    };
    let c = match &kq {
        J::Rong => J::Rong,
        J::Tu(_) => kq.lay("cccd").cloned().unwrap_or(J::Rong),
        _ if !dung(&kq) => J::Rong,
        _ => return Err(Loi::Nhuong("ket_qua không phải dict")),
    };
    let c = match c {
        J::Tu(_) => c,
        x if !dung(&x) => J::Tu(Vec::new()),
        _ => return Err(Loi::Nhuong("cccd không phải dict")),
    };
    if !c.lay("so").is_some_and(dung) || !c.lay("ngay_sinh").is_some_and(dung) {
        return Ok(None);
    }
    Ok(Some(J::Tu(
        O_THE
            .iter()
            .map(|k| ((*k).into(), c.lay(k).filter(|v| dung(v)).cloned().unwrap_or_else(|| chu_j(""))))
            .collect(),
    )))
}

/// `bool(v)`
pub(super) fn dung(v: &J) -> bool {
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

/// `{**a, k: v}`
pub(super) fn dat_khoa(a: &mut J, k: &str, v: J) {
    if let J::Tu(t) = a {
        match t.iter_mut().find(|(x, _)| &**x == k) {
            Some(x) => x.1 = v,
            None => t.push((k.into(), v)),
        }
    }
}

pub async fn luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ma_khach = t.chu("ma_khach", &CHU_MA_KHACH);
    let ma_khach = t.bat_buoc("ma_khach", ma_khach);
    let ma_vao = t.chu("ma", &CHU_MA);
    let ma_vao = t.bat_buoc("ma", ma_vao);
    let thon_vao = t.chu("thon", &CHU_THON);
    let thon_vao = t.bat_buoc("thon", thon_vao);
    let ho_ten = t.chu("ho_ten", &CHU_HO_TEN);
    let ho_ten = t.mac_dinh("ho_ten", ho_ten, String::new());
    let mau_vao = t.chu("mau", &CHU_MAU);
    let mau_vao = t.mac_dinh("mau", mau_vao, String::new());
    let form = t.tu_dien_tho("form");
    let form = t.mac_dinh("form", form, "{}".to_string());
    let so_thua = t.so("so_thua", 0, 1000);
    let so_thua = t.mac_dinh("so_thua", so_thua, 0);
    let nguon = t.chon("nguon", &["may_tinh", "dien_thoai"]);
    let nguon = t.mac_dinh("nguon", nguon, "may_tinh");
    let tep = t.mo_hinh_chu("tep", &FILE_KINDS.map(|x| x.0), &SHA);
    let tep = t.mac_dinh("tep", tep, vec![None; 5]);
    let phien_ban = t.so("phien_ban", I64.0, I64.1);
    let phien_ban = Than::hay_rong(phien_ban).flatten();
    let don_id = t.chu("don_id", &CHU_DON_ID);
    let don_id = t.mac_dinh("don_id", don_id, String::new());
    t.xong()?;
    let mut form_vao = json::doc(form.as_bytes())?;
    g.dia_ban(db, true).await?;
    let goc = kho(g)?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ma = ma_tu_thu_muc(&ma_vao);
    if ma.is_empty() {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            LOI_MA,
            vec![("truong", V::from("ma"))],
        );
    }
    let thon = noi_tu(&thon_vao);
    let co_thon: Option<i64> = sqlx::query_scalar("SELECT id FROM thon WHERE dia_ban_id = $1 AND ten = $2 LIMIT 1")
        .bind(db)
        .bind(&thon)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co_thon.is_none() {
        let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
        let cau = format!(
            "{} \"{thon}\" không có trong danh sách {} của địa bàn.",
            loi::thon::chu_thon_dau(cap),
            loi::thon::chu_thon(cap)
        );
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            vec![("truong", V::from("thon"))],
        );
    }
    let khoa = khoa_ma_ho_so(&ma);
    let tep_gui: Vec<(&str, Option<String>)> = FILE_KINDS.iter().map(|x| x.0).zip(tep).collect();
    let tep = match tep_ids(g, &goc, db, &tep_gui).await? {
        Ok(t) => t,
        Err(tl) => return Ok(tl),
    };
    sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
        .bind(KHOA_DON)
        .bind(i32::try_from(db % 2_000_000_000).map_err(|_| Loi::Nhuong("id địa bàn"))?)
        .execute(&mut *g.kn)
        .await?;
    let d = sqlx::query(concat!(
        "SELECT ",
        cot_don!(),
        " FROM don_dkdd d WHERE d.dia_ban_id = $1 AND d.ma_khach = $2 FOR UPDATE"
    ))
    .bind(db)
    .bind(&ma_khach)
    .fetch_optional(&mut *g.kn)
    .await?
    .map(|r| doc_don(&r))
    .transpose()?;
    let trung = sqlx::query(concat!(
        "SELECT ",
        cot_don!(),
        " FROM don_dkdd d WHERE d.dia_ban_id = $1 AND d.khoa_ma = $2 AND d.trang_thai <> 'huy' AND d.ma_khach <> $3"
    ))
    .bind(db)
    .bind(&khoa)
    .bind(&ma_khach)
    .fetch_optional(&mut *g.kn)
    .await?
    .map(|r| doc_don(&r))
    .transpose()?;
    if let Some(tr) = trung {
        let ten = if tr.ho_ten.is_empty() {
            "chưa có tên"
        } else {
            tr.ho_ten.as_str()
        };
        let cau = format!(
            "Mã {ma} đã có đơn khác lưu ngày {} ({ten}) — sửa đơn đó thay vì lưu đơn mới.",
            tr.ngay_vn
        );
        return tra_v::loi(
            StatusCode::CONFLICT,
            "trung_ma",
            &cau,
            vec![("hien_tai", tr.ra_don(false, false, Vec::new()).v())],
        );
    }
    if d.as_ref().is_none_or(|d| d.khoa_ma != khoa) {
        let da_ocr = ma_da_ocr(g, db, &khoa).await?;
        if !da_ocr.is_empty() {
            let cau = format!(
                "Mã {ma} đã OCR ở phiên {} — không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).",
                da_ocr.join(", ")
            );
            let ds = V::Ds(da_ocr.iter().map(|s| V::from(s.as_str())).collect());
            return tra_v::loi(StatusCode::CONFLICT, "trung_ma", &cau, vec![("phien", ds)]);
        }
    }
    let ho_ten = noi_tu(&ho_ten);
    let the = the_da_doc(g, db, &don_id).await?;
    let tep_cot = |c: &str| tep.iter().find(|x| x.0 == c).map(|x| x.1);
    let (id_don, ma_http) = match d {
        None => {
            if let Some(th) = &the {
                dat_khoa(&mut form_vao, "cccd", th.clone());
            }
            kiem_gio_ro(&form_vao)?;
            let id: i64 = sqlx::query_scalar(
                "INSERT INTO don_dkdd (dia_ban_id, ma_khach, ngay_luu, nguon, nguoi_dung_id, thiet_bi_id, ma, khoa_ma, thon, ho_ten, mau, form,
                                       so_thua, tep_don_id, tep_cccd_id, tep_chu_ky_id, tep_truoc_id, tep_sau_id)
                 VALUES ($1, $2, (clock_timestamp() AT TIME ZONE interval '7 hours')::date, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12,
                         $13, $14, $15, $16, $17) RETURNING id",
            )
            .bind(db)
            .bind(&ma_khach)
            .bind(nguon)
            .bind(g.ai.nguoi_id)
            .bind(g.ai.thiet_bi_id)
            .bind(&ma)
            .bind(&khoa)
            .bind(&thon)
            .bind(&ho_ten)
            .bind(&mau_vao)
            .bind(in_j(&form_vao)?)
            .bind(i32::try_from(so_thua).map_err(|_| Loi::Nhuong("số thửa"))?)
            .bind(tep_cot("tep_don_id"))
            .bind(tep_cot("tep_cccd_id"))
            .bind(tep_cot("tep_chu_ky_id"))
            .bind(tep_cot("tep_truoc_id"))
            .bind(tep_cot("tep_sau_id"))
            .fetch_one(&mut *g.kn)
            .await?;
            let sau = in_j(&dict_j(vec![
                ("ma", chu_j(ma.as_str())),
                ("thon", chu_j(thon.as_str())),
                ("nguon", chu_j(nguon)),
            ]))?;
            g.nhat_ky_v("them", DOI_TUONG, Some(id.to_string()), None, Some(sau), Some(db))
                .await?;
            let moi = doc(g, MOT, id).await?.ok_or(Loi::Nhuong("đơn vừa thêm"))?;
            phat_don(g, "them", &moi).await?;
            (id, StatusCode::CREATED)
        }
        Some(d) => {
            let hien = |d: &Don| vec![("hien_tai", d.ra_don(false, false, Vec::new()).v())];
            if d.trang_thai == "huy" {
                return tra_v::loi(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy — không lưu đè được.", hien(&d));
            }
            if phien_ban.is_some_and(|p| p != i64::from(d.phien_ban)) {
                let cau =
                    "Đơn này vừa được người khác sửa (hoặc vừa ký bù) — chưa lưu; bấm lại đơn ở cột Theo ngày để lấy bản mới rồi sửa lại.";
                return tra_v::loi(StatusCode::CONFLICT, "du_lieu_doi", cau, hien(&d));
            }
            if nguon == "may_tinh"
                && let Some((_, nhan)) = MAU.iter().find(|x| x.0 == d.mau)
                && mau_vao != d.mau
            {
                let cau = format!(
                    "Đơn đã lưu là mẫu {nhan} — sửa được nội dung, không đổi được loại đơn. Muốn đổi loại: hủy đơn này ở cột Theo ngày rồi nhập đơn mới."
                );
                return tra_v::loi(
                    StatusCode::UNPROCESSABLE_ENTITY,
                    "du_lieu_sai",
                    &cau,
                    vec![("truong", V::from("mau"))],
                );
            }
            let la_dict = |v: Option<&J>| matches!(v, Some(J::Tu(_)));
            if !matches!(d.form, J::Tu(_) | J::Rong) {
                return Err(Loi::Nhuong("form của đơn không phải dict"));
            }
            let sua_may_tinh = d.nguon == "dien_thoai" && la_dict(d.form.lay("o_nhap"));
            if nguon == "dien_thoai" && phien_ban.is_none() && sua_may_tinh {
                // điện thoại gửi lại đúng bản đã gửi trước lần sửa trên máy tính → 200, không ghi gì
                let cu_dt = d.form.lay("dien_thoai").map(in_j).transpose()?;
                let bang: bool = sqlx::query_scalar("SELECT $1::jsonb = $2::jsonb")
                    .bind(&form)
                    .bind(cu_dt.unwrap_or_else(|| "null".into()))
                    .fetch_one(&mut *g.kn)
                    .await?;
                if bang {
                    let j = d.ra_don(true, true, vec![("dien_chu", J::So(0)), ("lech_chu", J::So(0))]);
                    let (st, than) = tra_j(StatusCode::OK, &j)?;
                    return g.tra_lap_v(&lap, st, than).await;
                }
                let cau = format!(
                    "Đơn {} đã được sửa trên máy tính sau lần gửi trước — máy chủ giữ bản sửa đó, không nhận bản điện thoại gửi lại. Sửa tiếp đơn này ở trang Nhập đơn trên máy tính; muốn gửi các đơn khác của lô thì bỏ đơn này khỏi lô.",
                    d.ma
                );
                return tra_v::loi(StatusCode::CONFLICT, "da_sua_tren_may_tinh", &cau, hien(&d));
            }
            if d.nguon == "dien_thoai" && la_dict(form_vao.lay("o_nhap")) {
                let dt = if sua_may_tinh {
                    d.form.lay("dien_thoai").cloned().unwrap_or(J::Rong)
                } else {
                    d.form.clone()
                };
                dat_khoa(&mut form_vao, "dien_thoai", dt);
            }
            if let Some(mq) = d.form.lay("may_quan_tri").filter(|v| matches!(v, J::Tu(_))) {
                dat_khoa(&mut form_vao, "may_quan_tri", mq.clone());
            }
            let the = the.or_else(|| d.form.lay("cccd").cloned());
            if let Some(th) = the.filter(dung) {
                dat_khoa(&mut form_vao, "cccd", th);
            }
            let doi_tep = |cot: &str, i: usize| tep_cot(cot).is_some_and(|x| Some(x) != d.tep[i]);
            if d.trang_thai == "da_chuyen" && (khoa != d.khoa_ma || thon != d.thon || doi_tep("tep_don_id", 0) || doi_tep("tep_cccd_id", 1))
            {
                return Err(Loi::Nhuong("đơn đã chuyển vào OCR: gỡ phần ở OCR"));
            }
            kiem_gio_ro(&form_vao)?;
            sqlx::query(
                "UPDATE don_dkdd SET ma = $2, khoa_ma = $3, thon = $4, ho_ten = $5, mau = $6, form = $7::jsonb, so_thua = $8,
                        tep_don_id = coalesce($9, tep_don_id), tep_cccd_id = coalesce($10, tep_cccd_id),
                        tep_chu_ky_id = coalesce($11, tep_chu_ky_id), tep_truoc_id = coalesce($12, tep_truoc_id),
                        tep_sau_id = coalesce($13, tep_sau_id), phien_ban = phien_ban + 1, sua_luc = now()
                  WHERE id = $1",
            )
            .bind(d.id)
            .bind(&ma)
            .bind(&khoa)
            .bind(&thon)
            .bind(&ho_ten)
            .bind(&mau_vao)
            .bind(in_j(&form_vao)?)
            .bind(i32::try_from(so_thua).map_err(|_| Loi::Nhuong("số thửa"))?)
            .bind(tep_cot("tep_don_id"))
            .bind(tep_cot("tep_cccd_id"))
            .bind(tep_cot("tep_chu_ky_id"))
            .bind(tep_cot("tep_truoc_id"))
            .bind(tep_cot("tep_sau_id"))
            .execute(&mut *g.kn)
            .await?;
            let truoc = in_j(&dict_j(vec![
                ("ma", chu_j(d.ma.as_str())),
                ("thon", chu_j(d.thon.as_str())),
                ("ho_ten", chu_j(d.ho_ten.as_str())),
            ]))?;
            let sau = in_j(&dict_j(vec![
                ("ma", chu_j(ma.as_str())),
                ("thon", chu_j(thon.as_str())),
                ("ho_ten", chu_j(ho_ten.as_str())),
            ]))?;
            g.nhat_ky_v("sua", DOI_TUONG, Some(d.id.to_string()), Some(truoc), Some(sau), Some(db))
                .await?;
            let moi = doc(g, MOT, d.id).await?.ok_or(Loi::Nhuong("đơn vừa sửa"))?;
            phat_don(g, "sua", &moi).await?;
            (d.id, StatusCode::OK)
        }
    };
    let chu = dien_chu(g, db, id_don, false).await?;
    let d = doc(g, MOT, id_don).await?.ok_or(Loi::Nhuong("đơn vừa lưu"))?;
    let j = d.ra_don(true, true, vec![("dien_chu", J::So(chu.dien)), ("lech_chu", J::So(chu.lech))]);
    let (st, than) = tra_j(ma_http, &j)?;
    g.tra_lap_v(&lap, st, than).await
}

// ------------------------------------------------------------------------------------------------------------ ký bù, bổ sung CCCD
pub async fn ky_bu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", I64.0, I64.1);
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let chu_ky = t.chu("chu_ky", &CHU_SHA);
    let chu_ky = t.bat_buoc("chu_ky", chu_ky);
    let don = t.chu("don", &CHU_SHA);
    let don = t.bat_buoc("don", don);
    t.xong()?;
    let d = don_sua(g, id).await?;
    let goc = kho(g)?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let gui = [
        ("don", Some(don)),
        ("cccd", None),
        ("chu_ky", Some(chu_ky)),
        ("truoc", None),
        ("sau", None),
    ];
    let tep = match tep_ids(g, &goc, d.dia_ban_id, &gui).await? {
        Ok(t) => t,
        Err(tl) => return Ok(tl),
    };
    if d.trang_thai == "huy" {
        return tra_v::loi(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy.", Vec::new());
    }
    if d.trang_thai == "da_chuyen" {
        return Err(Loi::Nhuong("đơn đã chuyển vào OCR: thay đơn ở OCR"));
    }
    let tep_cot = |c: &str| tep.iter().find(|x| x.0 == c).map(|x| x.1);
    let kq: Option<i64> = sqlx::query_scalar(
        "UPDATE don_dkdd SET tep_don_id = $3, tep_chu_ky_id = $4, ky_bu_luc = now(), chu_ky_cho_tep_id = NULL, chu_ky_cho_luc = NULL,
                chu_ky_cho_boi = '', phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING id",
    )
    .bind(id)
    .bind(phien_ban)
    .bind(tep_cot("tep_don_id"))
    .bind(tep_cot("tep_chu_ky_id"))
    .fetch_optional(&mut *g.kn)
    .await?;
    if kq.is_none() {
        return con_khong(g, id).await;
    }
    let d = doc(g, MOT, id).await?.ok_or(Loi::Nhuong("đơn vừa sửa"))?;
    let sau = in_j(&dict_j(vec![("ma", chu_j(d.ma.as_str()))]))?;
    g.nhat_ky_v("ky_bu", DOI_TUONG, Some(id.to_string()), None, Some(sau), Some(d.dia_ban_id))
        .await?;
    phat_don(g, "sua", &d).await?;
    let (st, than) = tra_j(StatusCode::OK, &d.ra_don(true, false, Vec::new()))?;
    g.tra_lap_v(&lap, st, than).await
}

pub async fn bo_sung_cccd(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let phien_ban = t.so("phien_ban", I64.0, I64.1);
    let phien_ban = t.bat_buoc("phien_ban", phien_ban);
    let cccd = t.chu("cccd", &CHU_SHA);
    let cccd = t.bat_buoc("cccd", cccd);
    let truoc = t.chu("truoc", &CHU_SHA);
    let truoc = Than::hay_rong(truoc).flatten();
    let sau = t.chu("sau", &CHU_SHA);
    let sau = Than::hay_rong(sau).flatten();
    t.xong()?;
    let d = don_sua(g, id).await?;
    let goc = kho(g)?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let gui = [
        ("don", None),
        ("cccd", Some(cccd)),
        ("chu_ky", None),
        ("truoc", truoc),
        ("sau", sau),
    ];
    let tep = match tep_ids(g, &goc, d.dia_ban_id, &gui).await? {
        Ok(t) => t,
        Err(tl) => return Ok(tl),
    };
    if d.trang_thai == "huy" {
        return tra_v::loi(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy.", Vec::new());
    }
    if d.co_gt {
        let cau = format!(
            "Đơn {} đã có CCCD — không đè; muốn thay CCCD thì bấm đơn đó ở cột Theo ngày, chọn lại ảnh thẻ rồi bấm Lưu thay đổi.",
            d.ma
        );
        return tra_v::loi(
            StatusCode::CONFLICT,
            "da_co_gt",
            &cau,
            vec![("hien_tai", d.ra_don(false, false, Vec::new()).v())],
        );
    }
    if d.trang_thai == "da_chuyen" {
        return Err(Loi::Nhuong("đơn đã chuyển vào OCR: gỡ phần ở OCR"));
    }
    let tep_cot = |c: &str| tep.iter().find(|x| x.0 == c).map(|x| x.1);
    let kq: Option<i64> = sqlx::query_scalar(
        "UPDATE don_dkdd SET tep_cccd_id = coalesce($3, tep_cccd_id), tep_truoc_id = coalesce($4, tep_truoc_id),
                tep_sau_id = coalesce($5, tep_sau_id), phien_ban = phien_ban + 1, sua_luc = now()
          WHERE id = $1 AND phien_ban = $2 RETURNING id",
    )
    .bind(id)
    .bind(phien_ban)
    .bind(tep_cot("tep_cccd_id"))
    .bind(tep_cot("tep_truoc_id"))
    .bind(tep_cot("tep_sau_id"))
    .fetch_optional(&mut *g.kn)
    .await?;
    if kq.is_none() {
        return con_khong(g, id).await;
    }
    let d = doc(g, MOT, id).await?.ok_or(Loi::Nhuong("đơn vừa sửa"))?;
    let sau = in_j(&dict_j(vec![("ma", chu_j(d.ma.as_str()))]))?;
    g.nhat_ky_v("bo_sung_cccd", DOI_TUONG, Some(id.to_string()), None, Some(sau), Some(d.dia_ban_id))
        .await?;
    phat_don(g, "sua", &d).await?;
    let (st, than) = tra_j(StatusCode::OK, &d.ra_don(true, false, Vec::new()))?;
    g.tra_lap_v(&lap, st, than).await
}

// ------------------------------------------------------------------------------------------------------------ DELETE /don/{id}
pub async fn huy(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = Than::rong();
    let phien_ban = g.so_truy_van("phien_ban", &mut t)?;
    t.xong()?;
    let d = don_sua(g, id).await?;
    if !d.xoa_duoc(g) {
        return Err(cam("Chỉ người lưu đơn này hoặc quản trị viên mới hủy được."));
    }
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let truoc = d.trang_thai.clone();
    if truoc == "da_chuyen" {
        return Err(Loi::Nhuong("đơn đã chuyển vào OCR: gỡ phần ở OCR"));
    }
    let kq: Option<i64> = sqlx::query_scalar(
        "UPDATE don_dkdd SET trang_thai = 'huy', phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1 AND phien_ban = $2 RETURNING id",
    )
    .bind(id)
    .bind(phien_ban)
    .fetch_optional(&mut *g.kn)
    .await?;
    if kq.is_none() {
        return con_khong(g, id).await;
    }
    let d = doc(g, MOT, id).await?.ok_or(Loi::Nhuong("đơn vừa hủy"))?;
    let (nk_truoc, nk_sau) = (
        in_j(&dict_j(vec![("trang_thai", chu_j(truoc.as_str()))]))?,
        in_j(&dict_j(vec![("trang_thai", chu_j("huy"))]))?,
    );
    g.nhat_ky_v(
        "huy",
        DOI_TUONG,
        Some(id.to_string()),
        Some(nk_truoc),
        Some(nk_sau),
        Some(d.dia_ban_id),
    )
    .await?;
    phat_don(g, "sua", &d).await?;
    let chu = dien_chu(g, d.dia_ban_id, id, true).await?;
    let (st, than) = tra_j(StatusCode::OK, &d.ra_don(false, false, vec![("tra_chu", J::So(chu.tra))]))?;
    g.tra_lap_v(&lap, st, than).await
}
