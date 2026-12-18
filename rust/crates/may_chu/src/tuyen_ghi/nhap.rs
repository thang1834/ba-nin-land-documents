//! trung_tam/routers/nhap.py — máy quản trị đẩy dữ liệu lên (`python -m trung_tam.day_len` / `banin day-len`): tệp thiếu, phiên OCR,
//! hồ sơ của phiên, mốc trang Tiến độ, danh sách bộ và tờ bản đồ, hồ sơ quét, cây tệp. Nhận tệp (`PUT /nhap/tep/{sha256}`, thân dạng luồng) ở
//! `nhap_tep.rs`; hai tuyến đọc ở `tuyen/nhap.rs`.
//!
//! Như bản Python: chỉ quản trị viên; tuyến ghi (dependency `DAY_LEN`) đặt nguồn lịch sử `day_len` (`lich_su.dat(nguon='day_len')`) — cột
//! `nguon` của nhật ký trigger điền theo đó. Mỗi lần gọi có đổi gì thì một dòng nhật ký `day_len` (`_ghi`).
//!
//! Nhường Python: lỗi lồng trong mô hình (pydantic báo ở loc lồng), số pydantic tự đổi kiểu, tệp chỉ còn trên Drive (bản Python tải về
//! — `KhoTep.mo`), ngày mốc viết khác `yyyy-mm-dd`, đường dẫn tệp `chuan_duong` từ chối (câu có `repr` của Python), tờ bản đồ không giải nén
//! / đọc được, nội dung base64 lạ, cây tệp có file `bao_cao_ngay/` (hẹn đồng bộ Google Sheet nền — `BackgroundTasks`).
//!
//! Tuyến khác của routers/nhap.py ở file riêng: danh sách đã làm `nhap_da_lam.rs`, sổ bàn giao `nhap_ban_giao.rs`, sổ theo dõi
//! `nhap_so_theo_doi.rs`, bảng rà soát `nhap_bang_ra_soat.rs` (kéo về: `nhap_keo_bang.rs`), báo cáo Bước 5 đã xuất `nhap_bao_cao.rs`, Bước 1
//! và quy chủ `nhap_phan_loai.rs`, khai báo địa bàn `nhap_dia_ban.rs`, sổ đơn `nhap_don_may.rs`.

use std::collections::{HashMap, HashSet};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use base64::Engine;
use hyper::StatusCode;
use loi::gia::V;
use serde::Serialize;
use sqlx::Row;

use super::than::{Chu, Than, mau};
use super::tra_v::{in_ra, tu};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(SHA, r"^[0-9a-f]{64}$");
mau!(MAU_BO, r"^[a-z0-9_]+$");
const DU_LIEU_SAI: &str = "du_lieu_sai";
/// kho_tep.CHAM_LAI_GIAY — `mo` đặt lại giờ sửa của tệp tối đa mỗi giờ một lần.
const CHAM_LAI: Duration = Duration::from_secs(3600);
/// routers/nhap.THU_MUC_BAO_CAO_NGAY
const THU_MUC_BAO_CAO_NGAY: &str = "bao_cao_ngay/";
/// ban_do.NHIEU_TO_TOI_DA
const NHIEU_TO_TOI_DA: usize = 40;

pub(super) const fn chu(it: usize, nhieu: usize) -> Chu {
    Chu { it, nhieu, mau: None }
}

const fn chu_mau(mau: &'static std::sync::LazyLock<Option<regex::Regex>>) -> Chu {
    Chu {
        it: 0,
        nhieu: usize::MAX,
        mau: Some(mau),
    }
}

pub(super) fn sai(cau: &str, truong: &str) -> Loi {
    api(StatusCode::UNPROCESSABLE_ENTITY, DU_LIEU_SAI, cau, Some(("truong", truong.into())))
}

// ------------------------------------------------------------------------------------------------------------ dùng chung
/// Dependency `DAY_LEN`: quản trị viên; lịch sử từng ô / nhật ký mang nguồn `day_len` (thiết bị máy thợ không gọi được tuyến này).
pub(super) async fn day_len(g: &mut Ghi<'_>) -> Kq<()> {
    g.ai.chi_admin()?;
    sqlx::query("SELECT set_config('banin.nguon', 'day_len', true)")
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// `_dia_ban`: không có → 404.
pub(super) async fn dia_ban(g: &mut Ghi<'_>, id: i64) -> Kq<()> {
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    co.map(|_| ()).ok_or_else(|| khong_co("Không có địa bàn này."))
}

/// `_kho`: chưa đặt TRUNG_TAM_KHO_TEP → 503; đường dẫn tương đối (hai tiến trình khác thư mục chạy) → nhường.
pub(super) fn kho(g: &Ghi<'_>) -> Kq<PathBuf> {
    match &g.app.cau_hinh.kho_tep {
        None => Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_co_kho_tep",
            "Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — đặt TRUNG_TAM_KHO_TEP.",
            None,
        )),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

fn la_sha(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn duong_kho(goc: &Path, thu_muc: Option<&str>, sha: &str) -> PathBuf {
    let goc = thu_muc.map_or_else(|| goc.to_path_buf(), |t| goc.join(t));
    goc.join(sha.get(..2).unwrap_or_default())
        .join(sha.get(2..4).unwrap_or_default())
        .join(sha)
}

/// `KhoTep.co`: trên đĩa, hay đã lên Drive (dấu `.drive/`) khi có token Drive. `sha` đã đúng dạng.
pub(super) fn kho_co(g: &Ghi<'_>, goc: &Path, sha: &str) -> bool {
    duong_kho(goc, None, sha).is_file() || (g.app.cau_hinh.co_drive && duong_kho(goc, Some(".drive"), sha).is_file())
}

/// `KhoTep.mo(sha).stat().st_size`: số byte của tệp trên đĩa, giờ sửa đặt lại khi đã quá một giờ (thứ tự dọn bộ đệm). Tệp chỉ còn trên
/// Drive (bản Python tải về) → nhường.
pub(super) fn kho_co_byte(goc: &Path, sha: &str) -> Kq<i64> {
    let p = duong_kho(goc, None, sha);
    let md = std::fs::metadata(&p).map_err(|_| Loi::Nhuong("tệp không còn trên đĩa (chỉ ở Drive)"))?;
    let bay_gio = SystemTime::now();
    if md
        .modified()
        .ok()
        .and_then(|m| bay_gio.duration_since(m).ok())
        .is_some_and(|d| d > CHAM_LAI)
    {
        // os.utime(dich): lỗi thì thôi, như bản Python
        if let Ok(f) = std::fs::File::options().write(true).open(&p) {
            let _ = f.set_times(std::fs::FileTimes::new().set_accessed(bay_gio).set_modified(bay_gio));
        }
    }
    i64::try_from(md.len()).map_err(|_| Loi::Nhuong("tệp quá lớn"))
}

/// Các sha256 (đúng dạng) chưa có trong kho, xếp như `sorted(set(...))`.
pub(super) fn thieu(g: &Ghi<'_>, goc: &Path, cac: &[&str]) -> Vec<String> {
    let mut ra: Vec<String> = cac.iter().filter(|s| !kho_co(g, goc, s)).map(|s| (*s).to_string()).collect();
    ra.sort_unstable();
    ra.dedup();
    ra
}

/// LoiApi(409, 'thieu_tep', cau, thieu=[…])
pub(super) fn loi_thieu(cau: &str, thieu: Vec<String>) -> Loi {
    api(StatusCode::CONFLICT, "thieu_tep", cau, Some(("thieu", thieu.into())))
}

/// `review.sach_sau`: bỏ ký tự điều khiển (openpyxl ILLEGAL_CHARACTERS_RE) ở mọi chuỗi giá trị — khóa giữ nguyên.
pub(super) fn sach_sau(v: &J) -> J {
    let sach = |s: &str| -> Box<str> {
        s.chars()
            .filter(|c| !matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
            .collect::<String>()
            .into()
    };
    match v {
        J::Chu(s) => J::Chu(sach(s)),
        J::Ds(d) => J::Ds(d.iter().map(sach_sau).collect()),
        J::Tu(t) => J::Tu(t.iter().map(|(k, x)| (k.clone(), sach_sau(x))).collect()),
        x => x.clone(),
    }
}

/// `a == b` của Python với giá trị đọc từ JSON (dict không kể thứ tự khóa, 1 == 1.0 == True).
pub(super) fn bang(a: &J, b: &J) -> Kq<bool> {
    Ok(match (a, b) {
        (J::Ds(x), J::Ds(y)) => {
            if x.len() != y.len() {
                return Ok(false);
            }
            for (p, q) in x.iter().zip(y) {
                if !bang(p, q)? {
                    return Ok(false);
                }
            }
            true
        }
        (J::Tu(x), J::Tu(y)) => {
            if x.len() != y.len() {
                return Ok(false);
            }
            for (k, p) in x {
                match y.iter().find(|(kk, _)| kk == k) {
                    Some((_, q)) if bang(p, q)? => {}
                    _ => return Ok(false),
                }
            }
            true
        }
        (J::Ds(_) | J::Tu(_), _) | (_, J::Ds(_) | J::Tu(_)) => false,
        _ => a.v().bang(&b.v())?,
    })
}

/// Chữ JSON để ghi cột JSONB (`json.dumps` của SQLAlchemy — JSONB tự xếp khóa, số thực theo repr). Còn `\u0000` (khóa có NUL — `sach_sau`
/// chỉ lọc giá trị): PostgreSQL từ chối, bản Python trả 500 → nhường trước khi ghi gì (lỗi giữa chừng đã tốn số của bộ đếm id).
pub(super) fn jsonb(v: &J) -> Kq<String> {
    let s = in_ra(&v.v())?;
    if s.contains("\\u0000") {
        return Err(Loi::Nhuong("JSON có NUL: PostgreSQL từ chối"));
    }
    Ok(s)
}

/// Cột JSONB đọc như `json.loads` (câu SQL chọn `cot::text`). NULL → None.
pub(super) fn cot_j(r: &sqlx::postgres::PgRow, ten: &str) -> Kq<Option<J>> {
    r.try_get::<Option<String>, _>(ten)?.map(|s| bj::doc(s.as_bytes())).transpose()
}

/// Trường `dict | None`: đối tượng JSON → J (giữ thứ tự khóa như dict của Python); không gửi / null → None; kiểu khác → nhường (lỗi của
/// pydantic với kiểu hợp `X | None`).
pub(super) fn dict_tuy(t: &Than, ten: &'static str) -> Kq<Option<J>> {
    let Some(v) = t.tho_gt(ten) else { return Ok(None) };
    match v.get().trim_start().as_bytes().first() {
        Some(b'n') => Ok(None),
        Some(b'{') => bj::doc(v.get().as_bytes()).map(Some),
        _ => Err(Loi::Nhuong("trường dict | None gặp kiểu khác")),
    }
}

/// Trường `dict` bắt buộc: → các cặp khóa / giá trị; không gửi, null, kiểu khác → lỗi của trường (dict_type).
fn dict_buoc(t: &mut Than, ten: &'static str) -> Kq<Vec<(Box<str>, J)>> {
    let v = t.tho_gt(ten).map(|v| v.get().trim_start());
    match v.map(str::as_bytes).and_then(<[u8]>::first) {
        Some(b'{') => match bj::doc(v.unwrap_or_default().as_bytes())? {
            J::Tu(cap) => Ok(cap),
            _ => Err(Loi::Nhuong("dict đọc không được")),
        },
        _ => {
            t.sai(ten);
            Ok(Vec::new())
        }
    }
}

/// Dòng nhật ký `day_len` (`_ghi`): người + thiết bị đã đẩy, đối tượng = id địa bàn.
pub(super) async fn ghi_day_len<T: Serialize + Sync>(g: &mut Ghi<'_>, doi_tuong: &str, dia_ban_id: i64, sau: &T) -> Kq<()> {
    let sau = serde_json::to_string(sau).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    g.nhat_ky_v(
        "day_len",
        doi_tuong,
        Some(dia_ban_id.to_string()),
        None,
        Some(sau),
        Some(dia_ban_id),
    )
    .await
}

pub(super) async fn phat<T: Serialize + Sync>(
    g: &mut Ghi<'_>,
    loai: &str,
    doi_tuong: &str,
    id: i64,
    dia_ban_id: i64,
    du_lieu: &T,
) -> Kq<()> {
    let du_lieu = serde_json::to_string(du_lieu).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    g.phat_v(loai, doi_tuong, &id.to_string(), dia_ban_id, du_lieu).await
}

/// `ho_so_quet.tep_id`: id của tệp trong bảng `tep` (thêm dòng nếu chưa có).
pub(super) async fn tep_id(g: &mut Ghi<'_>, sha: &str, co: i64) -> Kq<i64> {
    let id: Option<i64> = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(sha)
        .fetch_optional(&mut *g.kn)
        .await?;
    if let Some(id) = id {
        return Ok(id);
    }
    Ok(sqlx::query_scalar("INSERT INTO tep (sha256, co) VALUES ($1, $2) RETURNING id")
        .bind(sha)
        .bind(co)
        .fetch_one(&mut *g.kn)
        .await?)
}

/// `routers/don_dkdd._ghi_tai_len`: ghi một dòng `tep_tai_len` cho tệp vừa tải lên (đã có thì thôi).
pub(super) async fn ghi_tai_len(g: &mut Ghi<'_>, db: i64, sha: &str, co: i64) -> Kq<()> {
    let tid = tep_id(g, sha, co).await?;
    sqlx::query(
        "INSERT INTO tep_tai_len (dia_ban_id, tep_id, nguoi_dung_id) VALUES ($1, $2, $3) ON CONFLICT (dia_ban_id, tep_id) DO NOTHING",
    )
    .bind(db)
    .bind(tid)
    .bind(g.ai.nguoi_id)
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

/// `ho_so_quet.chuan_duong`: → 'a/b.pdf'; đường dẫn bản Python từ chối (câu lỗi có `repr` của Python) → nhường.
pub(super) fn chuan_duong(duong: &str) -> Kq<String> {
    let p = duong.replace('\\', "/");
    let p = loi::py::cat_chu(loi::py::cat(&p), "/");
    let phan: Vec<&str> = p.split('/').filter(|x| !x.is_empty() && *x != ".").collect();
    if phan.is_empty() || phan.iter().any(|x| *x == ".." || x.contains(':')) || p.contains('\0') {
        return Err(Loi::Nhuong("đường dẫn tệp không hợp lệ"));
    }
    Ok(phan.join("/"))
}

#[derive(Serialize)]
struct Dem3 {
    them: i64,
    sua: i64,
    khong_doi: i64,
}

impl Dem3 {
    fn tang(&mut self, kq: &str) {
        match kq {
            "them" => self.them += 1,
            "sua" => self.sua += 1,
            _ => self.khong_doi += 1,
        }
    }
}

// ------------------------------------------------------------------------------------------------------------ tệp
/// POST /api/v1/nhap/tep/thieu {sha256: [...]} → {thieu: [...]} (tệp kho tệp chưa có, theo thứ tự gửi, bỏ lặp).
pub async fn tep_thieu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        thieu: Vec<String>,
    }
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ds = t.ds_chu("sha256");
    let ds = t.bat_buoc("sha256", ds);
    t.kiem_dai("sha256", &ds, 0, 2000);
    t.xong()?;
    let goc = kho(g)?;
    let mut da = HashSet::new();
    let mut ra = Vec::new();
    for s in ds {
        if !da.insert(s.clone()) {
            continue;
        }
        if !la_sha(&s) {
            return Err(sai("Có sha256 sai dạng trong danh sách.", "sha256"));
        }
        if !kho_co(g, &goc, &s) {
            ra.push(s);
        }
    }
    tra(StatusCode::OK, &Ra { thieu: ra })
}

// ------------------------------------------------------------------------------------------------------------ phiên OCR, hồ sơ
/// PUT /api/v1/nhap/dia-ban/{id}/phien-ocr/{mã} {manifest?, tong_ket?} → {id, ma} (HS.lay_phien_ocr).
pub async fn phien_ocr(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        id: i64,
        ma: &'a str,
    }
    #[derive(Serialize)]
    struct Sau<'a> {
        phien: &'a str,
        moi: bool,
    }
    day_len(g).await?;
    let (db, ma) = (g.id()?, g.ma()?);
    let t = g.than()?;
    let manifest = dict_tuy(&t, "manifest")?;
    let tong_ket = dict_tuy(&t, "tong_ket")?;
    t.xong()?;
    dia_ban(g, db).await?;
    let loi_ma = loi::chu::loi_ma_phien(ma);
    if !loi_ma.is_empty() || ma.chars().count() > 120 {
        let cau = if loi_ma.is_empty() {
            "Mã phiên dài quá 120 ký tự."
        } else {
            &loi_ma
        };
        return Err(sai(cau, "ma_phien"));
    }
    let ma = loi::chu::nfc(ma);
    // chữ JSONB tính trước khi thêm phiên: không ghi được thì nhường khi chưa ghi gì
    let manifest = manifest.map(|x| sach_sau(&x)).map(|x| jsonb(&x).map(|s| (x, s))).transpose()?;
    let tong_ket = tong_ket.map(|x| sach_sau(&x)).map(|x| jsonb(&x).map(|s| (x, s))).transpose()?;
    let co =
        sqlx::query("SELECT id, manifest::text AS manifest, tong_ket::text AS tong_ket FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2")
            .bind(db)
            .bind(&ma)
            .fetch_optional(&mut *g.kn)
            .await?;
    let moi = co.is_none();
    let (id, hien) = match co {
        Some(r) => (r.try_get::<i64, _>("id")?, [cot_j(&r, "manifest")?, cot_j(&r, "tong_ket")?]),
        None => {
            let id = sqlx::query_scalar("INSERT INTO phien_ocr (dia_ban_id, ma) VALUES ($1, $2) RETURNING id")
                .bind(db)
                .bind(&ma)
                .fetch_one(&mut *g.kn)
                .await?;
            (id, [None, None])
        }
    };
    let mut doi = false;
    for ((noi_dung, cu), cau) in [manifest, tong_ket].iter().zip(&hien).zip([
        "UPDATE phien_ocr SET manifest = $2::jsonb WHERE id = $1",
        "UPDATE phien_ocr SET tong_ket = $2::jsonb WHERE id = $1",
    ]) {
        let Some((nd, chu)) = noi_dung else { continue };
        let giong = match cu {
            Some(c) => bang(c, nd)?,
            None => false,
        };
        if !giong {
            sqlx::query(cau).bind(id).bind(chu).execute(&mut *g.kn).await?;
            doi = true;
        }
    }
    if moi || doi {
        ghi_day_len(g, "phien_ocr", db, &Sau { phien: &ma, moi }).await?;
    }
    tra(StatusCode::OK, &Ra { id, ma: &ma })
}

async fn phien_ocr_404(g: &mut Ghi<'_>, id: i64) -> Kq<(String, i64)> {
    let r = sqlx::query("SELECT ma, dia_ban_id FROM phien_ocr WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    Ok((r.try_get("ma")?, r.try_get("dia_ban_id")?))
}

struct TepHoSo {
    ten: String,
    sha: String,
    so_trang: i64,
}

struct HoSoVao {
    ma: String,
    ket_qua: J,
    tep: Vec<TepHoSo>,
}

fn doc_lo_ho_so(t: &mut Than) -> Kq<Vec<HoSoVao>> {
    let ds = t.ds_con("ho_so");
    let ds = t.bat_buoc("ho_so", ds);
    t.kiem_dai("ho_so", &ds, 1, 200);
    let mut ra = Vec::with_capacity(ds.len());
    for mut c in ds {
        let ma = c.chu("ma", &chu(1, 250));
        let ma = c.bat_buoc("ma", ma);
        let ket_qua = J::Tu(dict_buoc(&mut c, "ket_qua")?);
        let cac = c.ds_con("tep");
        let cac = c.mac_dinh("tep", cac, Vec::new());
        let mut tep = Vec::with_capacity(cac.len());
        for mut x in cac {
            let ten = x.chu("ten", &chu(1, 300));
            let ten = x.bat_buoc("ten", ten);
            let sha = x.chu("sha256", &chu_mau(&SHA));
            let sha = x.bat_buoc("sha256", sha);
            let so = x.so("so_trang", 0, i64::from(i32::MAX));
            let so_trang = x.mac_dinh("so_trang", so, 0);
            if tep.iter().any(|t: &TepHoSo| t.ten == ten) {
                // bản Python thêm ho_so_tep thứ hai cùng tên → vấp ràng buộc duy nhất (500): nhường trước khi ghi gì
                return Err(Loi::Nhuong("hai tệp cùng tên trong một hồ sơ"));
            }
            tep.push(TepHoSo { ten, sha, so_trang });
            c.nhan_con(x);
        }
        t.nhan_con(c);
        ra.push(HoSoVao { ma, ket_qua, tep });
    }
    Ok(ra)
}

/// PUT /api/v1/nhap/phien-ocr/{id}/ho-so {ho_so: [{ma, ket_qua, tep: [{ten, sha256, so_trang}]}]} → {them, sua, khong_doi}
/// (HS.ap_ho_so từng hồ sơ, HS.ghi_tom_tat).
pub async fn ho_so(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct TomTat<'a> {
        phien_ocr_id: i64,
        phien: &'a str,
        them: i64,
        sua: i64,
        khong_doi: i64,
        so_loi: i64,
    }
    #[derive(Serialize)]
    struct Sau<'a> {
        phien: &'a str,
        #[serde(flatten)]
        kq: &'a Dem3,
    }
    day_len(g).await?;
    let po = g.id()?;
    let mut t = g.than()?;
    let lo = doc_lo_ho_so(&mut t)?;
    t.xong()?;
    let goc = kho(g)?;
    let (ma_phien, db) = phien_ocr_404(g, po).await?;
    let cac: Vec<&str> = lo.iter().flat_map(|h| h.tep.iter().map(|x| x.sha.as_str())).collect();
    let thieu = thieu(g, &goc, &cac);
    if !thieu.is_empty() {
        let cau = format!("{} tệp của lô hồ sơ này chưa có trong kho tệp — tải tệp lên trước.", thieu.len());
        return Err(loi_thieu(&cau, thieu));
    }
    let mut co_san: HashMap<String, (i64, Option<J>, i32)> = HashMap::new();
    for r in sqlx::query("SELECT id, ma, ket_qua::text AS ket_qua, phien_ban FROM ho_so WHERE phien_ocr_id = $1 AND ma = ANY($2)")
        .bind(po)
        .bind(lo.iter().map(|h| h.ma.as_str()).collect::<Vec<_>>())
        .fetch_all(&mut *g.kn)
        .await?
    {
        co_san.insert(r.try_get("ma")?, (r.try_get("id")?, cot_j(&r, "ket_qua")?, r.try_get("phien_ban")?));
    }
    let mut kq = Dem3 {
        them: 0,
        sua: 0,
        khong_doi: 0,
    };
    // chỗ phải nhường (tệp chỉ còn trên Drive, JSON có NUL) xét hết trước lần ghi đầu: nhường giữa lô thì các hồ sơ trước đã tốn số id
    let mut co_byte: HashMap<&str, i64> = HashMap::new();
    for h in &lo {
        jsonb(&sach_sau(&h.ket_qua))?;
        for x in &h.tep {
            if !co_byte.contains_key(x.sha.as_str()) {
                co_byte.insert(x.sha.as_str(), kho_co_byte(&goc, &x.sha)?);
            }
        }
    }
    let mut da_gap = HashSet::new();
    for h in &lo {
        if !da_gap.insert(h.ma.as_str()) {
            return Err(sai(&format!("Mã hồ sơ {} có hai lần trong một lô.", h.ma), "ho_so"));
        }
        let mut cac_tep = Vec::with_capacity(h.tep.len());
        for x in &h.tep {
            let co = co_byte.get(x.sha.as_str()).copied().ok_or(Loi::Nhuong("thiếu cỡ tệp"))?;
            cac_tep.push((x.ten.as_str(), x.sha.as_str(), co, x.so_trang));
        }
        let r = ap_ho_so(g, po, co_san.get(&h.ma), &h.ma, &h.ket_qua, &cac_tep).await?;
        kq.tang(r);
    }
    if kq.them > 0 || kq.sua > 0 {
        // HS.ghi_tom_tat: nhật ký không người (nhat_ky.ghi(phien, None, …)) + sự kiện
        let tom_tat = TomTat {
            phien_ocr_id: po,
            phien: &ma_phien,
            them: kq.them,
            sua: kq.sua,
            khong_doi: kq.khong_doi,
            so_loi: 0,
        };
        let sau = serde_json::to_string(&tom_tat).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES (NULL, NULL, $1, 'nhap', 'ho_so_phien', $2, 'null'::jsonb, $3::jsonb)",
        )
        .bind(db)
        .bind(po.to_string())
        .bind(&sau)
        .execute(&mut *g.kn)
        .await?;
        g.phat_v("nhap", "ho_so_phien", &po.to_string(), db, sau).await?;
        ghi_day_len(g, "ho_so_phien", db, &Sau { phien: &ma_phien, kq: &kq }).await?;
    }
    tra(StatusCode::OK, &kq)
}

/// HS.ap_ho_so → 'them' | 'sua' | 'khong_doi'. `hs` = (id, ket_qua, phien_ban) đang có.
pub(super) async fn ap_ho_so(
    g: &mut Ghi<'_>,
    po: i64,
    hs: Option<&(i64, Option<J>, i32)>,
    ma: &str,
    ket_qua: &J,
    cac_tep: &[(&str, &str, i64, i64)],
) -> Kq<&'static str> {
    let ket_qua = sach_sau(ket_qua);
    let mut doi = false;
    let mut cu: HashMap<String, (i64, i64)> = HashMap::new();
    let id = match hs {
        None => {
            sqlx::query_scalar("INSERT INTO ho_so (phien_ocr_id, ma, ket_qua) VALUES ($1, $2, $3::jsonb) RETURNING id")
                .bind(po)
                .bind(ma)
                .bind(jsonb(&ket_qua)?)
                .fetch_one(&mut *g.kn)
                .await?
        }
        Some((id, hien, _)) => {
            let giong = match hien {
                Some(h) => bang(h, &ket_qua)?,
                None => false,
            };
            if !giong {
                sqlx::query("UPDATE ho_so SET ket_qua = $2::jsonb WHERE id = $1")
                    .bind(id)
                    .bind(jsonb(&ket_qua)?)
                    .execute(&mut *g.kn)
                    .await?;
                doi = true;
            }
            for r in sqlx::query("SELECT id, ten, tep_id FROM ho_so_tep WHERE ho_so_id = $1")
                .bind(id)
                .fetch_all(&mut *g.kn)
                .await?
            {
                cu.insert(r.try_get("ten")?, (r.try_get("id")?, r.try_get("tep_id")?));
            }
            *id
        }
    };
    for (ten, sha, co, so_trang) in cac_tep {
        let tid = tep_id(g, sha, *co).await?;
        match cu.remove(*ten) {
            None => {
                sqlx::query("INSERT INTO ho_so_tep (ho_so_id, ten, tep_id, so_trang) VALUES ($1, $2, $3, $4)")
                    .bind(id)
                    .bind(ten)
                    .bind(tid)
                    .bind(i32::try_from(*so_trang).map_err(|_| Loi::Nhuong("số trang quá lớn"))?)
                    .execute(&mut *g.kn)
                    .await?;
                doi = true;
            }
            Some((ht, cu_tep)) if cu_tep != tid => {
                sqlx::query("UPDATE ho_so_tep SET tep_id = $2, so_trang = $3 WHERE id = $1")
                    .bind(ht)
                    .bind(tid)
                    .bind(i32::try_from(*so_trang).map_err(|_| Loi::Nhuong("số trang quá lớn"))?)
                    .execute(&mut *g.kn)
                    .await?;
                doi = true;
            }
            Some(_) => {}
        }
    }
    if !cu.is_empty() {
        sqlx::query("DELETE FROM ho_so_tep WHERE id = ANY($1)")
            .bind(cu.values().map(|x| x.0).collect::<Vec<_>>())
            .execute(&mut *g.kn)
            .await?;
        doi = true;
    }
    match hs {
        None => Ok("them"),
        Some((_, _, phien_ban)) if doi => {
            sqlx::query("UPDATE ho_so SET phien_ban = $2, sua_luc = now() WHERE id = $1")
                .bind(id)
                .bind(phien_ban + 1)
                .execute(&mut *g.kn)
                .await?;
            Ok("sua")
        }
        Some(_) => Ok("khong_doi"),
    }
}

// ------------------------------------------------------------------------------------------------------------ trang Tiến độ: mốc
/// PUT /api/v1/nhap/dia-ban/{id}/tien-do-moc {moc: {ngày: nội dung}} → {them, giu}: chỉ thêm ngày máy chủ chưa có mốc.
pub async fn tien_do_moc(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        them: i64,
        giu: i64,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let moc = dict_buoc(&mut t, "moc")?;
    if moc.iter().any(|(_, d)| !matches!(d, J::Tu(_))) {
        return Err(Loi::Nhuong("mốc không phải dict: lỗi lồng của pydantic"));
    }
    if moc.len() > 5000 {
        t.sai("moc");
    }
    t.xong()?;
    dia_ban(g, db).await?;
    let mut dong = Vec::with_capacity(moc.len());
    for (ngay, d) in &moc {
        if crate::json_py::ngay_thuong(ngay).is_none() {
            return Err(Loi::Nhuong("ngày mốc viết khác yyyy-mm-dd (date.fromisoformat)"));
        }
        if !matches!(d.lay("tong"), Some(J::Tu(_))) {
            return Err(sai(&format!("Mốc ngày {ngay} thiếu phần \"tong\"."), "moc"));
        }
        dong.push((ngay.to_string(), jsonb(d)?));
    }
    let mut them = 0i64;
    for (ngay, du_lieu) in &dong {
        let r: Option<String> = sqlx::query_scalar(
            "INSERT INTO tien_do_moc (dia_ban_id, ngay, du_lieu) VALUES ($1, $2::date, $3::jsonb)
             ON CONFLICT (dia_ban_id, ngay) DO NOTHING RETURNING ngay::text",
        )
        .bind(db)
        .bind(ngay)
        .bind(du_lieu)
        .fetch_optional(&mut *g.kn)
        .await?;
        them += i64::from(r.is_some());
    }
    let ra = Ra {
        them,
        giu: i64::try_from(dong.len()).unwrap_or(i64::MAX) - them,
    };
    if them > 0 {
        ghi_day_len(g, "tien_do_moc", db, &ra).await?;
    }
    tra(StatusCode::OK, &ra)
}

// ------------------------------------------------------------------------------------------------------------ bản đồ
/// `dict[str, dict[str, str]]` (theo_bo) / `dict[str, str]`: giá trị không phải chữ → lỗi lồng (nhường).
fn chu_cua(v: &J) -> Kq<&str> {
    v.chu().ok_or(Loi::Nhuong("giá trị không phải chữ: lỗi lồng của pydantic"))
}

/// POST /api/v1/nhap/dia-ban/{id}/ban-do/to-khac {theo_bo: {mã bộ: {tờ: sha256}}} → {khac: {mã bộ: [tờ]}} (BDT.to_khac).
pub async fn to_khac(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let db = g.id()?;
    let mut t = g.than()?;
    let theo_bo = dict_buoc(&mut t, "theo_bo")?;
    let mut hoi: Vec<(&str, Vec<(&str, &str)>)> = Vec::with_capacity(theo_bo.len());
    for (ma, ds) in &theo_bo {
        let J::Tu(ds) = ds else {
            return Err(Loi::Nhuong("tờ của bộ không phải dict: lỗi lồng của pydantic"));
        };
        let ds = ds
            .iter()
            .map(|(to, sha)| Ok((to.as_ref(), chu_cua(sha)?)))
            .collect::<Kq<Vec<_>>>()?;
        hoi.push((ma.as_ref(), ds));
    }
    t.xong()?;
    dia_ban(g, db).await?;
    let mut co: HashMap<(String, String), String> = HashMap::new();
    for r in sqlx::query(
        "SELECT b.ma, t.so_to, t.sha256 FROM bo_ban_do b JOIN to_ban_do t ON t.bo_id = b.id WHERE b.dia_ban_id = $1 AND b.bo_luc IS NULL",
    )
    .bind(db)
    .fetch_all(&mut *g.kn)
    .await?
    {
        co.insert((r.try_get("ma")?, r.try_get("so_to")?), r.try_get("sha256")?);
    }
    let dung: HashSet<String> = sqlx::query_scalar("SELECT ma FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?
        .into_iter()
        .collect();
    let mut khac = Vec::new();
    for (ma, ds) in hoi.into_iter().filter(|(ma, _)| dung.contains(*ma)) {
        let ma = crate::csdl::khoa_py(ma)?;
        let to: Vec<V> = ds
            .into_iter()
            .filter(|(to, sha)| co.get(&(ma.to_string(), (*to).to_string())).map(String::as_str) != Some(*sha))
            .map(|(to, _)| V::from(to))
            .collect();
        khac.push((ma.to_string(), V::Ds(to)));
    }
    let mut ra = loi::gia::Tu::default();
    ra.dat("khac", tu(khac));
    let than = in_ra(&V::Tu(ra))?;
    Ok(TraLoi {
        status: StatusCode::OK,
        than: than.into_bytes(),
        phat_lai: false,
        huy: false,
        sau: None,
    })
}

struct ToVao {
    bo: String,
    so_to: String,
    sha: String,
    noi_dung: String,
    goc: Option<Vec<(String, String)>>,
}

fn doc_lo_to(t: &mut Than) -> Kq<Vec<ToVao>> {
    let ds = t.ds_con("to");
    let ds = t.bat_buoc("to", ds);
    t.kiem_dai("to", &ds, 1, NHIEU_TO_TOI_DA);
    let mut ra = Vec::with_capacity(ds.len());
    for mut c in ds {
        let bo = c.chu("bo", &chu(1, 60));
        let bo = c.bat_buoc("bo", bo);
        let so_to = c.chu("so_to", &chu(1, 30));
        let so_to = c.bat_buoc("so_to", so_to);
        let sha = c.chu("sha256", &chu_mau(&SHA));
        let sha = c.bat_buoc("sha256", sha);
        let noi_dung = c.chu("noi_dung", &chu(0, usize::MAX));
        let noi_dung = c.bat_buoc("noi_dung", noi_dung);
        let goc = match dict_tuy(&c, "goc")? {
            Some(J::Tu(cap)) => Some(
                cap.iter()
                    .map(|(k, v)| Ok((k.to_string(), chu_cua(v)?.to_string())))
                    .collect::<Kq<Vec<_>>>()?,
            ),
            _ => None,
        };
        t.nhan_con(c);
        ra.push(ToVao {
            bo,
            so_to,
            sha,
            noi_dung,
            goc,
        });
    }
    Ok(ra)
}

/// `ban_do.mo_goi_to`: gzip → (sha256 của JSON đã giải nén, số thửa). Không giải nén / đọc được → nhường; đọc được mà không phải dict có
/// danh sách 'thua' → câu của bản Python.
fn mo_goi_to(noi_dung: &[u8]) -> Kq<Result<(String, usize), &'static str>> {
    let mut b = Vec::new();
    flate2::read::MultiGzDecoder::new(noi_dung)
        .read_to_end(&mut b)
        .map_err(|_| Loi::Nhuong("tờ không giải nén được"))?;
    let tj = bj::doc(&b)?;
    Ok(match tj.lay("thua") {
        Some(J::Ds(thua)) if matches!(tj, J::Tu(_)) => Ok((crate::ban_web::bam_hex(&b), thua.len())),
        _ => Err("JSON tờ thiếu danh sách thửa"),
    })
}

/// PUT /api/v1/nhap/dia-ban/{id}/ban-do/to {to: [{bo, so_to, sha256, noi_dung (base64 gzip), goc?}]} →
/// {them, sua, khong_doi, canh_bao_nham_so_thua} (BDT.ap_to từng tờ, hậu kiểm #1115 trên tờ vừa đẩy, BDT.bao_doi).
pub async fn ban_do_to(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct TomTat<'a> {
        to: &'a Dem3,
        #[serde(skip_serializing_if = "Option::is_none")]
        canh_bao_nham_so_thua: Option<&'a super::nhap_hau_kiem::CanhBao>,
    }
    #[derive(Serialize)]
    struct SuKien<'a> {
        hanh_dong: &'static str,
        to: &'a Dem3,
        #[serde(skip_serializing_if = "Option::is_none")]
        canh_bao_nham_so_thua: Option<&'a super::nhap_hau_kiem::CanhBao>,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        them: i64,
        sua: i64,
        khong_doi: i64,
        canh_bao_nham_so_thua: &'a super::nhap_hau_kiem::CanhBao,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let lo = doc_lo_to(&mut t)?;
    t.xong()?;
    dia_ban(g, db).await?;
    let mut kq = Dem3 {
        them: 0,
        sua: 0,
        khong_doi: 0,
    };
    // chỗ phải nhường (base64 lạ, tờ không giải nén / đọc được, nguồn có NUL) xét hết trước lần ghi đầu: nhường giữa lô thì các tờ trước
    // đã tốn số id
    let mut doc = Vec::with_capacity(lo.len());
    for x in &lo {
        let noi_dung = base64::engine::general_purpose::STANDARD
            .decode(x.noi_dung.as_bytes())
            .map_err(|_| Loi::Nhuong("nội dung tờ không phải base64 thường"))?;
        let goi = mo_goi_to(&noi_dung)?;
        let goc_j = x.goc.as_ref().map(|cap| {
            J::Tu(
                ["nguon", "xuat_luc", "sha_nguon", "loi"]
                    .into_iter()
                    .map(|k| {
                        let v = cap.iter().find(|(kk, _)| kk == k).map_or("", |(_, v)| v.as_str());
                        (Box::<str>::from(k), J::Chu(v.chars().take(300).collect::<String>().into()))
                    })
                    .collect(),
            )
        });
        let goc_chu = goc_j.as_ref().map(jsonb).transpose()?;
        doc.push((noi_dung, goi, goc_j.zip(goc_chu)));
    }
    for (x, (noi_dung, goi, goc)) in lo.iter().zip(&doc) {
        kq.tang(ap_to(g, db, &x.bo, &x.so_to, &x.sha, noi_dung, goi, goc.as_ref()).await?);
    }
    let cac_to: Vec<(String, String)> = lo.iter().map(|x| (x.bo.clone(), x.so_to.clone())).collect();
    let canh_bao = super::nhap_hau_kiem::canh_bao_nham_so_thua(g, db, Some(&cac_to)).await?;
    let cb = (canh_bao.so > 0).then_some(&canh_bao);
    if kq.them > 0 || kq.sua > 0 {
        ghi_ban_do(
            g,
            db,
            &TomTat {
                to: &kq,
                canh_bao_nham_so_thua: cb,
            },
            &SuKien {
                hanh_dong: "day_len",
                to: &kq,
                canh_bao_nham_so_thua: cb,
            },
        )
        .await?;
    }
    tra(
        StatusCode::OK,
        &Ra {
            them: kq.them,
            sua: kq.sua,
            khong_doi: kq.khong_doi,
            canh_bao_nham_so_thua: &canh_bao,
        },
    )
}

/// BDT.bao_doi(phien, ai, db, 'day_len', tom_tat): nhật ký + sự kiện 'ban_do'.
async fn ghi_ban_do<T: Serialize + Sync, S: Serialize + Sync>(g: &mut Ghi<'_>, db: i64, tom_tat: &T, su_kien: &S) -> Kq<()> {
    ghi_day_len(g, "ban_do", db, tom_tat).await?;
    phat(g, "sua", "ban_do", db, db, su_kien).await
}

/// BDT.ap_to → 'them' | 'sua' | 'khong_doi'.
/// `goi` = mo_goi_to(noi_dung); `goc` = (goc_to, chữ JSONB của nó) — tính sẵn trước lần ghi đầu của lô. Dùng chung với
/// tho_tep_xong.rs (`ap_to_ban_do` của máy thợ đọc bản đồ).
#[allow(clippy::too_many_arguments)]
pub(super) async fn ap_to(
    g: &mut Ghi<'_>,
    db: i64,
    ma_bo: &str,
    so_to: &str,
    sha_vao: &str,
    noi_dung: &[u8],
    goi: &Result<(String, usize), &'static str>,
    goc: Option<&(J, String)>,
) -> Kq<&'static str> {
    let bo: Option<i64> = sqlx::query_scalar("SELECT id FROM bo_ban_do WHERE dia_ban_id = $1 AND ma = $2 AND bo_luc IS NULL")
        .bind(db)
        .bind(ma_bo)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(bo) = bo else {
        let cau = format!("Chưa có bộ \"{ma_bo}\" trên máy chủ — đẩy danh sách bộ trước.");
        return Err(khong_co(&cau));
    };
    let (sha, so_thua) = match goi {
        Ok(x) => x.clone(),
        Err(e) => return Err(sai(&format!("Tờ {so_to}: {e}."), "noi_dung")),
    };
    if sha != sha_vao {
        let cau = format!("Tờ {so_to}: nội dung không khớp sha256 — đẩy lại.");
        return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "sai_sha256", &cau, None));
    }
    let so_thua = i32::try_from(so_thua).map_err(|_| Loi::Nhuong("quá nhiều thửa"))?;
    let goc_j = goc.map(|(j, _)| j);
    let goc_chu = goc.map(|(_, s)| s.as_str());
    let hien = sqlx::query("SELECT id, sha256, goc::text AS goc FROM to_ban_do WHERE bo_id = $1 AND so_to = $2")
        .bind(bo)
        .bind(so_to)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(hien) = hien else {
        sqlx::query("INSERT INTO to_ban_do (bo_id, so_to, sha256, noi_dung, so_thua, goc) VALUES ($1, $2, $3, $4, $5, $6::jsonb)")
            .bind(bo)
            .bind(so_to)
            .bind(&sha)
            .bind(noi_dung)
            .bind(so_thua)
            .bind(goc_chu.unwrap_or("null")) // ToBanDo(goc=None) của bản Python: JSON null, không phải NULL
            .execute(&mut *g.kn)
            .await?;
        return Ok("them");
    };
    let id: i64 = hien.try_get("id")?;
    let doi_goc = match (&goc_j, cot_j(&hien, "goc")?) {
        (Some(moi), Some(cu)) => !bang(&cu, moi)?,
        (Some(_), None) => true,
        (None, _) => false,
    };
    if hien.try_get::<String, _>("sha256")? == sha {
        if doi_goc {
            sqlx::query("UPDATE to_ban_do SET goc = $2::jsonb WHERE id = $1")
                .bind(id)
                .bind(goc_chu)
                .execute(&mut *g.kn)
                .await?;
        }
        return Ok("khong_doi");
    }
    sqlx::query(
        "UPDATE to_ban_do SET sha256 = $2, noi_dung = $3, so_thua = $4, sua_luc = now(), goc = CASE WHEN $5 THEN $6::jsonb ELSE goc END
          WHERE id = $1",
    )
    .bind(id)
    .bind(&sha)
    .bind(noi_dung)
    .bind(so_thua)
    .bind(goc_chu.is_some())
    .bind(goc_chu)
    .execute(&mut *g.kn)
    .await?;
    Ok("sua")
}

struct BoVao {
    ma: String,
    ten: String,
    mau: String,
    xa_cu: Option<String>,
    to: Vec<String>,
}

/// Bộ đang dùng (bo_luc NULL) của địa bàn.
struct Bo {
    id: i64,
    ma: String,
    ten: String,
    mau: String,
    xa_cu: Option<String>,
    thu_tu: i32,
    chinh: bool,
    /// sua_web_luc có giá trị: bộ làm trên trang Quản trị của bản web.
    web: bool,
}

#[derive(Serialize)]
struct GiuBo {
    ma: String,
    ten: String,
    ly_do: &'static str,
}

#[derive(Serialize, Default)]
struct KqBo {
    them: Vec<String>,
    sua: Vec<String>,
    xoa: Vec<String>,
    xoa_to: i64,
    giu_may_chu: Vec<GiuBo>,
}

impl KqBo {
    fn giu(&mut self, ma: &str, ten: &str, ly_do: &'static str) {
        self.giu_may_chu.push(GiuBo {
            ma: ma.to_string(),
            ten: ten.to_string(),
            ly_do,
        });
    }
}

/// PUT /api/v1/nhap/dia-ban/{id}/ban-do/bo {chinh, bo: [{ma, ten, mau, xa_cu?, to}], ghi_de?} → {them, sua, xoa, xoa_to, giu_may_chu}
/// (BDT.ap_bo, BDT.bao_doi).
pub async fn ban_do_bo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct TomTat<'a> {
        bo: &'a KqBo,
    }
    #[derive(Serialize)]
    struct SuKien<'a> {
        hanh_dong: &'static str,
        bo: &'a KqBo,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let chinh = t.chu("chinh", &chu(0, usize::MAX));
    let chinh = Than::hay_rong(chinh).flatten();
    let ds = t.ds_con("bo");
    let ds = t.bat_buoc("bo", ds);
    t.kiem_dai("bo", &ds, 0, 100);
    let mut bo = Vec::with_capacity(ds.len());
    for mut c in ds {
        let ma = c.chu(
            "ma",
            &Chu {
                it: 0,
                nhieu: 60,
                mau: Some(&MAU_BO),
            },
        );
        let ma = c.bat_buoc("ma", ma);
        let ten = c.chu("ten", &chu(1, 200));
        let ten = c.bat_buoc("ten", ten);
        let mau = c.chu("mau", &chu(1, 20));
        let mau = c.bat_buoc("mau", mau);
        let xa_cu = c.chu("xa_cu", &chu(0, 200));
        let xa_cu = Than::hay_rong(xa_cu).flatten();
        let to = c.ds_chu("to");
        let to = c.mac_dinh("to", to, Vec::new());
        c.kiem_dai("to", &to, 0, 5000);
        t.nhan_con(c);
        bo.push(BoVao { ma, ten, mau, xa_cu, to });
    }
    let ghi_de = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", ghi_de, false);
    t.xong()?;
    dia_ban(g, db).await?;
    let ma: Vec<&str> = bo.iter().map(|b| b.ma.as_str()).collect();
    if ma.iter().collect::<HashSet<_>>().len() != ma.len() {
        return Err(sai("Danh sách bộ có mã trùng.", "bo"));
    }
    if chinh.as_deref().is_some_and(|c| !ma.contains(&c)) {
        return Err(sai("Bộ chính không có trong danh sách bộ.", "chinh"));
    }
    let kq = ap_bo(g, db, chinh, &bo, ghi_de).await?;
    if !kq.them.is_empty() || !kq.sua.is_empty() || !kq.xoa.is_empty() || kq.xoa_to > 0 {
        ghi_ban_do(
            g,
            db,
            &TomTat { bo: &kq },
            &SuKien {
                hanh_dong: "day_len",
                bo: &kq,
            },
        )
        .await?;
    }
    tra(StatusCode::OK, &kq)
}

/// Các bộ đang dùng theo id như bản Python (ban_do.ap_bo): thứ tự bộ bị xóa / giữ.
async fn bo_dang_dung(g: &mut Ghi<'_>, db: i64) -> Kq<Vec<Bo>> {
    sqlx::query(
        "SELECT id, ma, ten, mau, xa_cu, thu_tu, chinh, sua_web_luc IS NOT NULL AS web FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY id",
    )
    .bind(db)
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Bo {
            id: r.try_get("id")?,
            ma: r.try_get("ma")?,
            ten: r.try_get("ten")?,
            mau: r.try_get("mau")?,
            xa_cu: r.try_get("xa_cu")?,
            thu_tu: r.try_get("thu_tu")?,
            chinh: r.try_get("chinh")?,
            web: r.try_get("web")?,
        })
    })
    .collect()
}

/// BDT.ap_bo: thay danh sách bộ đang dùng; bộ làm trên bản web (sua_web_luc) giữ bản máy chủ trừ khi ghi_de.
async fn ap_bo(g: &mut Ghi<'_>, db: i64, chinh: Option<String>, ds: &[BoVao], ghi_de: bool) -> Kq<KqBo> {
    let co_san = bo_dang_dung(g, db).await?;
    let mut bo_web: Vec<(String, String)> = Vec::new();
    for r in
        sqlx::query("SELECT ma, ten FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NOT NULL AND sua_web_luc IS NOT NULL ORDER BY id")
            .bind(db)
            .fetch_all(&mut *g.kn)
            .await?
    {
        let (ma, ten): (String, String) = (r.try_get("ma")?, r.try_get("ten")?);
        if co_san.iter().any(|b| b.ma == ma) {
            continue;
        }
        match bo_web.iter_mut().find(|x| x.0 == ma) {
            Some(x) => x.1 = ten,
            None => bo_web.push((ma, ten)),
        }
    }
    let giu_web = |b: &Bo| b.web && !ghi_de;
    let mut kq = KqBo::default();
    let moi: HashSet<&str> = ds.iter().map(|d| d.ma.as_str()).collect();
    for b in &co_san {
        if moi.contains(b.ma.as_str()) {
            continue;
        }
        if giu_web(b) {
            kq.giu(&b.ma, &b.ten, "them");
            continue;
        }
        sqlx::query("DELETE FROM bo_ban_do WHERE id = $1")
            .bind(b.id)
            .execute(&mut *g.kn)
            .await?;
        kq.xoa.push(b.ma.clone());
    }
    let mut chinh = chinh;
    if let Some(sv) = co_san.iter().find(|b| b.chinh && !kq.xoa.contains(&b.ma))
        && giu_web(sv)
        && chinh.as_deref() != Some(sv.ma.as_str())
    {
        if moi.contains(sv.ma.as_str()) {
            kq.giu(&sv.ma, &sv.ten, "chinh");
        }
        chinh = Some(sv.ma.clone());
    }
    for (i, d) in ds.iter().enumerate() {
        let thu_tu = i32::try_from(i).map_err(|_| Loi::Nhuong("quá nhiều bộ"))?;
        let la_chinh = chinh.as_deref() == Some(d.ma.as_str());
        let Some(b) = co_san.iter().find(|b| b.ma == d.ma) else {
            if !ghi_de && let Some((ma, ten)) = bo_web.iter().find(|x| x.0 == d.ma) {
                kq.giu(ma, ten, "bo");
                continue;
            }
            sqlx::query("INSERT INTO bo_ban_do (dia_ban_id, ma, ten, mau, xa_cu, thu_tu, chinh) VALUES ($1, $2, $3, $4, $5, $6, $7)")
                .bind(db)
                .bind(&d.ma)
                .bind(&d.ten)
                .bind(&d.mau)
                .bind(&d.xa_cu)
                .bind(thu_tu)
                .bind(la_chinh)
                .execute(&mut *g.kn)
                .await?;
            kq.them.push(d.ma.clone());
            continue;
        };
        if giu_web(b) {
            if b.ten != d.ten || b.mau != d.mau || b.xa_cu != d.xa_cu {
                kq.giu(&b.ma, &b.ten, "sua");
            }
            if b.chinh != la_chinh {
                sqlx::query("UPDATE bo_ban_do SET chinh = $2 WHERE id = $1")
                    .bind(b.id)
                    .bind(la_chinh)
                    .execute(&mut *g.kn)
                    .await?;
                kq.sua.push(b.ma.clone());
            }
            continue; // tên / màu / xã cũ / thứ tự và tờ (máy thợ đọc) giữ bản máy chủ
        }
        if ghi_de && b.web {
            sqlx::query("UPDATE bo_ban_do SET sua_web_luc = NULL WHERE id = $1")
                .bind(b.id)
                .execute(&mut *g.kn)
                .await?;
        }
        if b.ten != d.ten || b.mau != d.mau || b.xa_cu != d.xa_cu || b.thu_tu != thu_tu || b.chinh != la_chinh {
            sqlx::query("UPDATE bo_ban_do SET ten = $2, mau = $3, xa_cu = $4, thu_tu = $5, chinh = $6, sua_luc = now() WHERE id = $1")
                .bind(b.id)
                .bind(&d.ten)
                .bind(&d.mau)
                .bind(&d.xa_cu)
                .bind(thu_tu)
                .bind(la_chinh)
                .execute(&mut *g.kn)
                .await?;
            kq.sua.push(d.ma.clone());
        }
        let r = sqlx::query("DELETE FROM to_ban_do WHERE bo_id = $1 AND so_to <> ALL($2)")
            .bind(b.id)
            .bind(&d.to)
            .execute(&mut *g.kn)
            .await?;
        kq.xoa_to += i64::try_from(r.rows_affected()).unwrap_or(i64::MAX);
    }
    Ok(kq)
}

// ------------------------------------------------------------------------------------------------------------ hồ sơ quét, cây tệp
struct TepQuet {
    duong: String,
    sha: String,
}

/// list[TepQuet] (duong 1..600 ký tự, sha256): lỗi bên trong → nhường.
fn doc_tep_quet(t: &mut Than, it: usize, nhieu: usize) -> Vec<TepQuet> {
    let ds = t.ds_con("tep");
    let ds = t.bat_buoc("tep", ds);
    t.kiem_dai("tep", &ds, it, nhieu);
    let mut ra = Vec::with_capacity(ds.len());
    for mut c in ds {
        let duong = c.chu("duong", &chu(1, 600));
        let duong = c.bat_buoc("duong", duong);
        let sha = c.chu("sha256", &chu_mau(&SHA));
        let sha = c.bat_buoc("sha256", sha);
        t.nhan_con(c);
        ra.push(TepQuet { duong, sha });
    }
    ra
}

/// Kết quả của `ho_so_quet.ghi`.
#[derive(Serialize)]
pub(super) struct Kq4 {
    pub them: i64,
    pub thay: i64,
    pub giu: i64,
    pub bo: i64,
}

/// `ho_so_quet.ghi(phien, db, loai, don_vi, cac_tep, nguoi, bo_khac)`: cac_tep [(đường dẫn đã chuẩn hóa, sha256, số byte)] — tệp đã trong kho.
pub(super) async fn ghi_ho_so_quet(
    g: &mut Ghi<'_>,
    db: i64,
    loai: &str,
    ten_dv: &str,
    cac_tep: &[(String, &str, i64)],
    bo_khac: bool,
) -> Kq<Kq4> {
    let mut co: HashMap<String, (i64, i64)> = HashMap::new();
    for r in sqlx::query("SELECT id, duong, tep_id FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3")
        .bind(db)
        .bind(loai)
        .bind(ten_dv)
        .fetch_all(&mut *g.kn)
        .await?
    {
        co.insert(r.try_get("duong")?, (r.try_get("id")?, r.try_get("tep_id")?));
    }
    let mut kq = Kq4 {
        them: 0,
        thay: 0,
        giu: 0,
        bo: 0,
    };
    let mut da = HashSet::new();
    for (duong, sha, so_byte) in cac_tep {
        if !da.insert(duong.clone()) {
            continue;
        }
        let tid = tep_id(g, sha, *so_byte).await?;
        match co.get(duong) {
            None => {
                sqlx::query(
                    "INSERT INTO ho_so_quet (dia_ban_id, loai, don_vi, duong, tep_id, nguoi_tao_id) VALUES ($1, $2, $3, $4, $5, $6)",
                )
                .bind(db)
                .bind(loai)
                .bind(ten_dv)
                .bind(duong)
                .bind(tid)
                .bind(g.ai.nguoi_id)
                .execute(&mut *g.kn)
                .await?;
                kq.them += 1;
            }
            Some((id, cu)) if *cu != tid => {
                sqlx::query("UPDATE ho_so_quet SET tep_id = $2 WHERE id = $1")
                    .bind(id)
                    .bind(tid)
                    .execute(&mut *g.kn)
                    .await?;
                kq.thay += 1;
            }
            Some(_) => kq.giu += 1,
        }
    }
    if bo_khac {
        let bo: Vec<i64> = co.iter().filter(|(d, _)| !da.contains(*d)).map(|(_, (id, _))| *id).collect();
        if !bo.is_empty() {
            sqlx::query("DELETE FROM ho_so_quet WHERE id = ANY($1)")
                .bind(&bo)
                .execute(&mut *g.kn)
                .await?;
            kq.bo = i64::try_from(bo.len()).unwrap_or(i64::MAX);
        }
    }
    Ok(kq)
}

/// PUT /api/v1/nhap/dia-ban/{id}/ho-so-quet {loai, don_vi, tep: [{duong, sha256}], bo_khac?} → {them, thay, giu, bo} (ho_so_quet.ghi).
pub async fn ho_so_quet(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        loai: &'a str,
        don_vi: &'a str,
        #[serde(flatten)]
        kq: &'a Kq4,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let loai = t.chon("loai", &["gcn", "ddk"]);
    let loai = t.mac_dinh("loai", loai, "gcn");
    let don_vi = t.chu("don_vi", &chu(1, 200));
    let don_vi = t.bat_buoc("don_vi", don_vi);
    let tep = doc_tep_quet(&mut t, 0, 20000);
    let bo_khac = t.co_khong("bo_khac");
    let bo_khac = t.mac_dinh("bo_khac", bo_khac, false);
    t.xong()?;
    let goc = kho(g)?;
    dia_ban(g, db).await?;
    let loi_dv = loi::chu::loi_don_vi(&don_vi);
    if !loi_dv.is_empty() {
        return Err(sai(&loi_dv, "don_vi"));
    }
    let cac: Vec<&str> = tep.iter().map(|x| x.sha.as_str()).collect();
    let thieu = thieu(g, &goc, &cac);
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let mut cac_tep = Vec::with_capacity(tep.len());
    for x in &tep {
        cac_tep.push((x.duong.as_str(), x.sha.as_str(), kho_co_byte(&goc, &x.sha)?));
    }
    // ho_so_quet.ghi: mọi đường dẫn chuẩn hóa được thì mới ghi (ValueError giữa chừng của bản Python → 422 kèm repr: nhường)
    let cac_tep = cac_tep
        .into_iter()
        .map(|(d, s, c)| Ok((chuan_duong(d)?, s, c)))
        .collect::<Kq<Vec<_>>>()?;
    let ten_dv = loi::chu::ten_don_vi(&don_vi);
    let kq = ghi_ho_so_quet(g, db, loai, &ten_dv, &cac_tep, bo_khac).await?;
    if kq.them > 0 || kq.thay > 0 || kq.bo > 0 {
        let sau = Sau {
            loai,
            don_vi: &don_vi,
            kq: &kq,
        };
        ghi_day_len(g, "ho_so_quet", db, &sau).await?;
        phat(g, "sua", "ho_so_quet", db, db, &sau).await?;
    }
    tra(StatusCode::OK, &kq)
}

/// Kết quả của `tep_dia_ban.ghi`.
#[derive(Serialize)]
pub(super) struct Kq3 {
    pub them: i64,
    pub thay: i64,
    pub giu: i64,
}

/// `tep_dia_ban.ghi(phien, db, cac_tep, nguoi)`: cac_tep [(đường dẫn đã chuẩn hóa, sha256, số byte)] — tệp đã trong kho; người sửa là người gọi.
pub(super) async fn ghi_cay(g: &mut Ghi<'_>, db: i64, cac_tep: &[(&str, &str, i64)], viec: Option<i64>) -> Kq<Kq3> {
    let mut kq = Kq3 { them: 0, thay: 0, giu: 0 };
    for (duong, sha, co) in cac_tep {
        let tid = tep_id(g, sha, *co).await?;
        let bg = sqlx::query("SELECT id, tep_id, phien_ban FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = $2 FOR UPDATE")
            .bind(db)
            .bind(duong)
            .fetch_optional(&mut *g.kn)
            .await?;
        match bg {
            None => {
                sqlx::query("INSERT INTO tep_dia_ban (dia_ban_id, duong, tep_id, nguoi_sua_id, viec_id) VALUES ($1, $2, $3, $4, $5)")
                    .bind(db)
                    .bind(duong)
                    .bind(tid)
                    .bind(g.ai.nguoi_id)
                    .bind(viec)
                    .execute(&mut *g.kn)
                    .await?;
                kq.them += 1;
            }
            Some(r) if r.try_get::<i64, _>("tep_id")? != tid => {
                sqlx::query(
                    "UPDATE tep_dia_ban SET tep_id = $2, phien_ban = $3, nguoi_sua_id = $4, viec_id = $5, sua_luc = now() WHERE id = $1",
                )
                .bind(r.try_get::<i64, _>("id")?)
                .bind(tid)
                .bind(r.try_get::<i32, _>("phien_ban")? + 1)
                .bind(g.ai.nguoi_id)
                .bind(viec)
                .execute(&mut *g.kn)
                .await?;
                kq.thay += 1;
            }
            Some(_) => kq.giu += 1,
        }
    }
    Ok(kq)
}

/// PUT /api/v1/nhap/dia-ban/{id}/tep {tep: [{duong, sha256}], ghi_de_bao_cao_ngay?} → {them, thay, giu} (tep_dia_ban.ghi). File
/// bao_cao_ngay/ (so với bản sửa ở tab Báo cáo ngày, hẹn đồng bộ Google Sheet nền) → nhường.
pub async fn tep_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        #[serde(flatten)]
        kq: &'a Kq3,
        tep: Vec<&'a str>,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let tep = doc_tep_quet(&mut t, 1, 5000);
    let ghi_de = t.co_khong("ghi_de_bao_cao_ngay");
    let _ = t.mac_dinh("ghi_de_bao_cao_ngay", ghi_de, false);
    t.xong()?;
    let goc = kho(g)?;
    dia_ban(g, db).await?;
    let cac: Vec<&str> = tep.iter().map(|x| x.sha.as_str()).collect();
    let thieu = thieu(g, &goc, &cac);
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let tep = tep
        .iter()
        .map(|x| Ok((chuan_duong(&x.duong)?, x.sha.as_str())))
        .collect::<Kq<Vec<_>>>()?;
    if tep.iter().any(|(d, _)| d.starts_with(THU_MUC_BAO_CAO_NGAY)) {
        return Err(Loi::Nhuong("có file bao_cao_ngay/ (giữ bản web, hẹn đồng bộ Google Sheet nền)"));
    }
    let mut cac_tep = Vec::with_capacity(tep.len());
    for (d, s) in &tep {
        cac_tep.push((d.as_str(), *s, kho_co_byte(&goc, s)?));
    }
    let kq = ghi_cay(g, db, &cac_tep, None).await?;
    if kq.them > 0 || kq.thay > 0 {
        let sau = Sau {
            kq: &kq,
            tep: tep.iter().take(50).map(|(d, _)| d.as_str()).collect(),
        };
        ghi_day_len(g, "tep_dia_ban", db, &sau).await?;
        phat(g, "sua", "tep_dia_ban", db, db, &kq).await?;
    }
    tra(StatusCode::OK, &kq)
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        bj::doc(s.as_bytes()).unwrap()
    }

    #[test]
    fn so_nhu_python() {
        assert!(bang(&j(r#"{"a": 1, "b": [true, 2.0]}"#), &j(r#"{"b": [1, 2], "a": 1.0}"#)).unwrap());
        assert!(!bang(&j(r#"{"a": 1}"#), &j(r#"{"a": 1, "b": null}"#)).unwrap());
        assert!(!bang(&j(r#"[1, 2]"#), &j(r#"[2, 1]"#)).unwrap());
        assert!(!bang(&j(r#"{"a": "1"}"#), &j(r#"{"a": 1}"#)).unwrap());
        assert!(!bang(&j(r#"{"a": []}"#), &j(r#"{"a": {}}"#)).unwrap());
    }

    #[test]
    fn sach_sau_bo_ky_tu_dieu_khien() {
        let v = sach_sau(&j(r#"{"a\u0001": ["x\u0001y\ty", {"b": "\u001f\u000b"}], "n": 1}"#));
        assert_eq!(in_ra(&v.v()).unwrap(), r#"{"a\u0001":["xy\ty",{"b":""}],"n":1}"#);
    }

    #[test]
    fn chuan_duong_nhu_python() {
        assert_eq!(chuan_duong(" /a\\b//./c.pdf/ ").unwrap(), "a/b/c.pdf");
        for d in ["", " / ", "a/../b", "C:/x", "./."] {
            assert!(chuan_duong(d).is_err(), "{d:?}");
        }
    }

    #[test]
    fn goi_to() {
        use std::io::Write;
        let mut e = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::default());
        e.write_all(br#"{"thua": [1, 2]}"#).unwrap();
        let (sha, n) = mo_goi_to(&e.finish().unwrap()).unwrap().unwrap();
        assert_eq!((sha.len(), n), (64, 2));
        let mut e = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::default());
        e.write_all(br#"{"thua": {}}"#).unwrap();
        assert!(mo_goi_to(&e.finish().unwrap()).unwrap().is_err());
        assert!(mo_goi_to(b"khong").is_err());
    }
}
