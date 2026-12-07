//! routers/quan_tri_xoa.py — trang Quản trị → Hạn lưu (BM-13; quy tắc ở trung_tam/xoa_ho_so.py), chỉ quản trị viên:
//! - `POST /api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao {thu=true}`: hồ sơ bàn giao xong quá 12 tháng — xem trước (mã + số tệp, lý do bỏ
//!   qua) và xóa thật (tệp vào kho trước lần bàn giao, đã có dấu lên Drive; hàng giữ; tệp bỏ khỏi đĩa SAU commit dưới khóa theo sha256 như
//!   Dọn ảnh cũ — `tiep_nhan_anh::xoa_tep_neu_bo`).
//! - `POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so {ma, ly_do, thu=true}`: phần xem trước (chỉ đếm, kể cả số dòng nhật ký / lịch sử sẽ bỏ
//!   nội dung), mã khóa rỗng 422, việc OCR mở 409.
//!
//! Ở lại Python (nhường trước mọi lệnh ghi): phần XÓA THẬT của Xóa theo hồ sơ (`thu: false`) — lệnh hiếm dùng, ẩn danh sáu bảng qua cờ
//! `banin.an_danh` của trigger chỉ-thêm, trả ô Thông tin chủ đơn đã tự điền (chu_don.dien_chu), tính lại khóa tìm của sổ, phát sự kiện
//! kèm dòng rà soát / sổ dựng lại; chuyển không đáng rủi ro lệch dữ liệu không khôi phục được. Cũng nhường: `TRUNG_TAM_NEN_HANG_VIEC=1`
//! khi xóa ảnh thật (bản Python xếp việc `xoa_anh`), kho tệp là đường dẫn tương đối, JSON cũ dạng lạ (chuyen / anh / tham_so / sổ không
//! phải dạng thường), mã không có khúc chữ-số ASCII (bản Python bỏ lọc thô, có thể lỗi).

use std::collections::{BTreeSet, HashSet};
use std::path::PathBuf;

use hyper::StatusCode;
use loi::ma::khoa_ma_ho_so;
use loi::py::cat;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{CHU_TU_DO, Chu};
use super::tiep_nhan::{loi_422, sua_va_phat};
use super::tiep_nhan_anh::{luc_vn, xoa_tep_neu_bo};
use super::viec::chuan;
use super::{Ghi, NhatKy, TraLoi, tra, xung_dot};
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio;
use crate::tuyen::viec::{chon, ra_viec};

/// xoa_ho_so.THANG_BAN_GIAO
const THANG_BAN_GIAO: i64 = 12;
/// xoa_ho_so.CAU_DRIVE
const CAU_DRIVE: &str = "Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.";
/// xoa_ho_so.COT_SO_MA
const COT_SO_MA: [&str; 2] = ["Hồ sơ GCN/GT", "Đơn ĐKĐĐ"];
/// xoa_ho_so.BANG_LICH_SU
const BANG_LICH_SU: [&str; 3] = ["ra_soat_dong", "don_dkdd", "theo_doi_thua"];
const COT_TEP_DON: [&str; 6] = [
    "tep_don_id",
    "tep_cccd_id",
    "tep_chu_ky_id",
    "tep_truoc_id",
    "tep_sau_id",
    "chu_ky_cho_tep_id",
];

fn khoa(s: &str) -> String {
    khoa_ma_ho_so(s)
}

/// xoa_ho_so._loc: mẫu ILIKE của khúc chữ-số dài nhất (khúc đầu khi bằng nhau — max của Python). Không có khúc: bản Python bỏ lọc thô,
/// gặp dòng mã NULL thì lỗi — nhường.
fn mau_loc(k: &str) -> Kq<String> {
    // các khúc [0-9a-z]+ (re.findall của bản Python)
    let mut tot = "";
    for khuc in k.split(|c: char| !(c.is_ascii_digit() || c.is_ascii_lowercase())) {
        if khuc.len() > tot.len() {
            tot = khuc;
        }
    }
    if tot.is_empty() {
        return Err(Loi::Nhuong("mã không có khúc chữ-số ASCII: bản Python không lọc thô"));
    }
    Ok(format!("%{tot}%"))
}

/// `re.match(r'^(.+?) - (?:GCN|GT)\b', khuc).group(1)`: phần trước lần " - GCN" / " - GT" đầu tiên (ít nhất một ký tự) mà ngay sau là
/// ranh giới từ (hết chuỗi, hay ký tự không phải chữ / số / gạch dưới).
fn ma_truoc_tep(khuc: &str) -> Option<&str> {
    let tu = |c: Option<char>| c.is_some_and(|c| c.is_alphanumeric() || c == '_');
    for (i, _) in khuc.char_indices().skip(1) {
        for duoi in [" - GCN", " - GT"] {
            if let Some(con) = khuc[i..].strip_prefix(duoi)
                && !tu(con.chars().next())
            {
                return Some(&khuc[..i]);
            }
        }
    }
    None
}

/// xoa_ho_so._khop_duong
fn khop_duong(duong: &str, k: &str) -> bool {
    duong
        .split('/')
        .any(|khuc| khoa(khuc) == k || ma_truoc_tep(khuc).is_some_and(|m| khoa(m) == k))
}

/// xoa_ho_so._cac_ma: `str(o or '')` tách theo , ; xuống dòng — ô không phải chữ (số…): nhường.
fn cac_ma(o: &J) -> Kq<Vec<String>> {
    let s = match o {
        J::Chu(s) => s.as_str(),
        x if !x.dung() => "",
        _ => return Err(Loi::Nhuong("ô mã của sổ không phải chữ")),
    };
    Ok(s.split([',', ';', '\n'])
        .map(|x| cat(x).to_string())
        .filter(|x| !x.is_empty())
        .collect())
}

/// `str(x or '')` rồi `isdigit()` và `len <= 18` (xoa_ho_so._don_mo_cua): chữ / số nguyên giữ nguyên chữ, loại khác không bao giờ toàn
/// chữ số. Chữ số ngoài ASCII (isdigit của Python nhận '²'…): nhường.
fn chu_so_id(v: &J) -> Kq<Option<i64>> {
    let s = match v {
        J::Chu(s) => s.as_str(),
        J::So(s) if v.dung() => s.as_str(), // số 0: `x or ''` → ''
        _ => return Ok(None),
    };
    if s.is_empty() {
        return Ok(None);
    }
    if !s.is_ascii() {
        return Err(Loi::Nhuong("mã đơn đang mở có chữ ngoài ASCII: isdigit của Python"));
    }
    if s.len() <= 18 && s.bytes().all(|b| b.is_ascii_digit()) {
        return Ok(Some(s.parse().map_err(|_| Loi::Nhuong("mã đơn đang mở"))?));
    }
    Ok(None)
}

fn doc_j(r: &PgRow, cot: &str) -> Kq<J> {
    J::cot(json(r, cot)?)
}

fn lay<'a>(ds: &'a [(String, J)], khoa: &str) -> &'a J {
    ds.iter().find(|(k, _)| k == khoa).map_or(&J::Trong, |(_, v)| v)
}

fn so(n: usize) -> J {
    J::So(n.to_string())
}

// ------------------------------------------------------------------------------------------------------------ tìm mọi thứ của một mã
struct Don {
    id: i64,
    ho_ten: String,
    dien_chu: J,
    tep: [Option<i64>; 6],
}

/// xoa_ho_so.tim (phần bản Rust cần).
struct Tim {
    db: i64,
    k: String,
    /// (id, chuyen) theo đúng câu SELECT của bản Python (không ORDER BY).
    tn: Vec<(i64, J)>,
    ho_so: Vec<i64>,
    dong: Vec<i64>,
    quet: Vec<i64>,
    cay: Vec<i64>,
    don: Vec<Don>,
    /// (id, anh)
    don_mo: Vec<(i64, J)>,
    so: Vec<i64>,
    so_chung: Vec<i64>,
    da_lam: Vec<i64>,
}

/// Câu `SELECT id, <mã / đường> … ILIKE $2` (lọc thô) rồi so đủ khóa ở đây.
async fn loc_ma(g: &mut Ghi<'_>, sql: &'static str, db: i64, mau: &str, k: &str, la_duong: bool) -> Kq<Vec<i64>> {
    let mut ra = Vec::new();
    for r in sqlx::query(sql).bind(db).bind(mau).fetch_all(&mut *g.kn).await? {
        let m: Option<String> = r.try_get(1)?;
        let m = m.unwrap_or_default();
        if if la_duong { khop_duong(&m, k) } else { khoa(&m) == k } {
            ra.push(r.try_get(0)?);
        }
    }
    Ok(ra)
}

async fn tim(g: &mut Ghi<'_>, db: i64, ma: &str) -> Kq<Tim> {
    let k = khoa(ma);
    let mau = mau_loc(&k)?;
    let mut tn = Vec::new();
    for r in sqlx::query("SELECT id, chuyen FROM tn_ho_so WHERE dia_ban_id = $1 AND khoa_ma = $2")
        .bind(db)
        .bind(&k)
        .fetch_all(&mut *g.kn)
        .await?
    {
        tn.push((r.try_get("id")?, doc_j(&r, "chuyen")?));
    }
    let ho_so = loc_ma(
        g,
        "SELECT id, ma FROM ho_so WHERE phien_ocr_id IN (SELECT id FROM phien_ocr WHERE dia_ban_id = $1) AND ma ILIKE $2",
        db,
        &mau,
        &k,
        false,
    )
    .await?;
    let dong = loc_ma(
        g,
        "SELECT id, ma_ho_so FROM ra_soat_dong WHERE phien_ocr_id IN (SELECT id FROM phien_ocr WHERE dia_ban_id = $1) AND ma_ho_so ILIKE $2",
        db,
        &mau,
        &k,
        false,
    )
    .await?;
    let quet = loc_ma(
        g,
        "SELECT id, duong FROM ho_so_quet WHERE dia_ban_id = $1 AND duong ILIKE $2",
        db,
        &mau,
        &k,
        true,
    )
    .await?;
    let cay = loc_ma(
        g,
        "SELECT id, duong FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong ILIKE $2",
        db,
        &mau,
        &k,
        true,
    )
    .await?;
    let mut don = Vec::new();
    let mut mo_ids = BTreeSet::new();
    for r in sqlx::query(
        "SELECT id, ma_khach, form, dien_chu, ho_ten, tep_don_id, tep_cccd_id, tep_chu_ky_id, tep_truoc_id, tep_sau_id, chu_ky_cho_tep_id
           FROM don_dkdd WHERE dia_ban_id = $1 AND khoa_ma = $2",
    )
    .bind(db)
    .bind(&k)
    .fetch_all(&mut *g.kn)
    .await?
    {
        // xoa_ho_so._don_mo_cua: form.than.don_id, mã khách "web-<id>"
        let form = doc_j(&r, "form")?;
        let than = lay(form.dict_hay_trong()?, "than");
        if than.la_dict() {
            mo_ids.extend(chu_so_id(than.lay("don_id"))?);
        }
        let ma_khach: String = r.try_get("ma_khach")?;
        if let Some(s) = ma_khach.strip_prefix("web-") {
            mo_ids.extend(chu_so_id(&J::Chu(s.to_string()))?);
        }
        let mut tep = [None; 6];
        for (o, c) in tep.iter_mut().zip(COT_TEP_DON) {
            *o = r.try_get(c)?;
        }
        don.push(Don {
            id: r.try_get("id")?,
            ho_ten: r.try_get("ho_ten")?,
            dien_chu: doc_j(&r, "dien_chu")?,
            tep,
        });
    }
    let mut don_mo = Vec::new();
    if !mo_ids.is_empty() {
        for r in sqlx::query("SELECT id, anh FROM don_mo WHERE dia_ban_id = $1 AND id = ANY($2)")
            .bind(db)
            .bind(mo_ids.iter().copied().collect::<Vec<_>>())
            .fetch_all(&mut *g.kn)
            .await?
        {
            don_mo.push((r.try_get("id")?, doc_j(&r, "anh")?));
        }
    }
    // dòng sổ chỉ ghi mã này → ẩn danh cả dòng; dòng ghi thêm mã hồ sơ khác → chỉ bỏ mã này (so_chung)
    let (mut so, mut so_chung) = (Vec::new(), Vec::new());
    for r in sqlx::query(
        "SELECT id, gia_tri FROM theo_doi_thua WHERE dia_ban_id = $1 AND khoa_tim ILIKE $2
            AND (gia_tri ? 'Hồ sơ GCN/GT' OR gia_tri ? 'Đơn ĐKĐĐ')",
    )
    .bind(db)
    .bind(&mau)
    .fetch_all(&mut *g.kn)
    .await?
    {
        let gt = doc_j(&r, "gia_tri")?;
        let mut cac = Vec::new();
        for c in COT_SO_MA {
            cac.extend(cac_ma(gt.lay(c))?.iter().map(|x| khoa(x)));
        }
        if cac.contains(&k) {
            if cac.iter().all(|x| *x == k) { &mut so } else { &mut so_chung }.push(r.try_get("id")?);
        }
    }
    let da_lam = sqlx::query_scalar("SELECT id FROM da_lam_dong WHERE dia_ban_id = $1 AND khoa_ma = $2")
        .bind(db)
        .bind(&k)
        .fetch_all(&mut *g.kn)
        .await?;
    Ok(Tim {
        db,
        k,
        tn,
        ho_so,
        dong,
        quet,
        cay,
        don,
        don_mo,
        so,
        so_chung,
        da_lam,
    })
}

/// xoa_ho_so._tep_cua → id tệp (BTreeSet: xóa theo `sorted(ids)`). `truoc`: chỉ tệp vào kho từ lúc đó trở về trước (chữ timestamptz của
/// CSDL).
async fn tep_cua(g: &mut Ghi<'_>, t: &Tim, truoc: Option<&str>) -> Kq<BTreeSet<i64>> {
    let tn_ids: Vec<i64> = t.tn.iter().map(|x| x.0).collect();
    let mut ids: BTreeSet<i64> = sqlx::query_scalar::<_, i64>("SELECT tep_id FROM tn_trang WHERE ho_so_id = ANY($1)")
        .bind(&tn_ids)
        .fetch_all(&mut *g.kn)
        .await?
        .into_iter()
        .collect();
    // (h.chuyen or {}).get('tep') or [] → sha256 của các dict
    let mut sha = Vec::new();
    for (_, chuyen) in &t.tn {
        match lay(chuyen.dict_hay_trong()?, "tep") {
            J::Ds(ds) => {
                for x in ds.iter().filter(|x| x.la_dict()) {
                    match x.lay("sha256") {
                        J::Chu(s) if !s.is_empty() => sha.push(s.clone()),
                        v if !v.dung() => {}
                        _ => return Err(Loi::Nhuong("sha256 trong chuyen.tep không phải chữ")),
                    }
                }
            }
            J::Dict(_) | J::Chu(_) => {} // lặp khóa / ký tự: không có dict nào
            v if !v.dung() => {}
            _ => return Err(Loi::Nhuong("chuyen.tep không lặp được")),
        }
    }
    if !sha.is_empty() {
        ids.extend(
            sqlx::query_scalar::<_, i64>("SELECT id FROM tep WHERE sha256 = ANY($1)")
                .bind(&sha)
                .fetch_all(&mut *g.kn)
                .await?,
        );
    }
    for (sql, ds) in [
        ("SELECT tep_id FROM ho_so_tep WHERE ho_so_id = ANY($1)", &t.ho_so),
        ("SELECT tep_id FROM ho_so_quet WHERE id = ANY($1)", &t.quet),
        ("SELECT tep_id FROM tep_dia_ban WHERE id = ANY($1)", &t.cay),
    ] {
        ids.extend(sqlx::query_scalar::<_, i64>(sql).bind(ds).fetch_all(&mut *g.kn).await?);
    }
    for d in &t.don {
        ids.extend(d.tep.iter().flatten());
    }
    for (_, anh) in &t.don_mo {
        for (_, v) in anh.dict_hay_trong()? {
            if v.la_dict() {
                match v.lay("tep_id") {
                    x @ J::So(s) if x.dung() => {
                        ids.insert(s.parse().map_err(|_| Loi::Nhuong("tep_id của đơn đang mở không phải số nguyên"))?);
                    }
                    x if !x.dung() => {}
                    _ => return Err(Loi::Nhuong("tep_id của đơn đang mở không phải số")),
                }
            }
        }
    }
    if let Some(truoc) = truoc
        && !ids.is_empty()
    {
        ids = sqlx::query_scalar::<_, i64>("SELECT id FROM tep WHERE id = ANY($1) AND tao_luc <= $2::text::timestamptz")
            .bind(ids.iter().copied().collect::<Vec<_>>())
            .bind(truoc)
            .fetch_all(&mut *g.kn)
            .await?
            .into_iter()
            .collect();
    }
    Ok(ids)
}

/// xoa_ho_so.viec_ocr_mo → việc đầu tiên (theo id) có thể ghi lại dữ liệu của khóa `k`.
async fn viec_ocr_mo(g: &mut Ghi<'_>, db: i64, k: &str) -> Kq<Option<PgRow>> {
    for r in sqlx::query(chon!(
        "ket_qua",
        "dia_ban_id = $1 AND loai = 'ocr' AND trang_thai IN ('cho', 'dang_lam') ORDER BY id"
    ))
    .bind(db)
    .fetch_all(&mut *g.kn)
    .await?
    {
        let ts = doc_j(&r, "tham_so")?;
        let ts = ts.dict_hay_trong()?;
        let co = if let J::Ds(hs) = lay(ts, "ho_so") {
            let mut co = false;
            for h in hs.iter().filter(|h| h.la_dict()) {
                let ma = match h.lay("ma") {
                    J::Chu(s) => s.as_str(),
                    v if !v.dung() => "",
                    _ => return Err(Loi::Nhuong("mã trong tham_so.ho_so không phải chữ")),
                };
                co |= khoa(ma) == k;
            }
            co
        } else if let J::Ds(nhom) = lay(ts, "nhom") {
            nhom.iter().any(|x| matches!(x, J::Chu(s) if s == k))
        } else {
            true
        };
        if co {
            return Ok(Some(r));
        }
    }
    Ok(None)
}

async fn dia_ban(g: &mut Ghi<'_>, id: i64) -> Kq<()> {
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    co.map(|_| ()).ok_or_else(|| khong_co("Không có địa bàn này."))
}

// ------------------------------------------------------------------------------------------------------------ Xóa theo hồ sơ (xem trước)
/// `str(v or '').strip()` của họ tên — loại khác chữ: nhường.
fn chu_cat(v: &J) -> Kq<String> {
    match v {
        J::Chu(s) => Ok(cat(s).to_string()),
        x if !x.dung() => Ok(String::new()),
        _ => Err(Loi::Nhuong("họ tên không phải chữ")),
    }
}

/// xoa_ho_so.dau_vet → (thửa, họ tên, lượt).
async fn dau_vet(g: &mut Ghi<'_>, t: &Tim) -> Kq<(Vec<String>, Vec<String>, Vec<String>)> {
    let (mut thua, mut ten, mut luot) = (BTreeSet::new(), BTreeSet::new(), BTreeSet::new());
    for d in &t.don {
        let dc = d.dien_chu.dict_hay_trong()?;
        match lay(dc, "thua") {
            J::Dict(ds) => thua.extend(ds.iter().map(|(k, _)| k.clone())),
            v if !v.dung() => {}
            _ => return Err(Loi::Nhuong("dien_chu.thua không phải dict")),
        }
        ten.extend(
            [chu_cat(lay(dc, "ten"))?, cat(&d.ho_ten).to_string()]
                .into_iter()
                .filter(|x| !x.is_empty()),
        );
    }
    if !t.don.is_empty() {
        for r in sqlx::query("SELECT luot, truoc, sau FROM lich_su WHERE bang = 'don_dkdd' AND ban_ghi_id = ANY($1)")
            .bind(t.don.iter().map(|d| d.id).collect::<Vec<_>>())
            .fetch_all(&mut *g.kn)
            .await?
        {
            luot.insert(r.try_get::<String, _>("luot")?);
            for c in ["truoc", "sau"] {
                let v = doc_j(&r, c)?;
                if v.la_dict() {
                    let s = chu_cat(v.lay("ho_ten"))?;
                    if !s.is_empty() {
                        ten.insert(s);
                    }
                }
            }
        }
    }
    Ok((thua.into_iter().collect(), ten.into_iter().collect(), luot.into_iter().collect()))
}

/// xoa_ho_so._dem_vet: số dòng lich_su / nhat_ky gắn với hồ sơ còn nội dung (điều kiện _dk_vet + _cau_vet).
async fn dem_vet(g: &mut Ghi<'_>, t: &Tim) -> Kq<i64> {
    let (thua, ten, luot) = dau_vet(g, t).await?;
    // _ban_ghi: (bảng, id bản ghi) gắn với hồ sơ
    let ban_ghi: [(&str, Vec<i64>); 6] = [
        ("ra_soat_dong", t.dong.clone()),
        ("don_dkdd", t.don.iter().map(|d| d.id).collect()),
        ("theo_doi_thua", t.so.clone()),
        ("tn_ho_so", t.tn.iter().map(|x| x.0).collect()),
        ("ho_so", t.ho_so.clone()),
        ("don_mo", t.don_mo.iter().map(|x| x.0).collect()),
    ];
    let (mut bang, mut ban_ghi_id): (Vec<&str>, Vec<i64>) = (Vec::new(), Vec::new());
    for (b, ids) in &ban_ghi {
        for i in ids {
            bang.push(b);
            ban_ghi_id.push(*i);
        }
    }
    let mau = mau_loc(&t.k)?;
    let ls = loc_ma(
        g,
        "SELECT id, ma_ho_so FROM lich_su WHERE dia_ban_id = $1 AND ma_ho_so ILIKE $2",
        t.db,
        &mau,
        &t.k,
        false,
    )
    .await?;
    let nk = loc_ma(
        g,
        "SELECT id, ma FROM nhat_ky WHERE dia_ban_id = $1 AND ma ILIKE $2",
        t.db,
        &mau,
        &t.k,
        false,
    )
    .await?;
    let quy_chu = !ten.is_empty() && !(thua.is_empty() && luot.is_empty());
    let co_ls = ban_ghi.iter().any(|(b, ids)| BANG_LICH_SU.contains(b) && !ids.is_empty()) || !ls.is_empty() || quy_chu;
    let co_nk = !ban_ghi_id.is_empty() || !nk.is_empty() || quy_chu;
    let mut n = 0;
    if co_ls {
        n += sqlx::query_scalar::<_, i64>(
            "SELECT count(*) FROM lich_su WHERE dia_ban_id = $1 AND (
                 (bang, ban_ghi_id) IN (SELECT b, i FROM unnest($2::text[], $3::bigint[]) AS u(b, i) WHERE b = ANY($4::text[]))
                 OR id = ANY($5)
                 OR ($6 AND bang = 'quy_chu_sua' AND (ma = ANY($7) OR luot = ANY($8))
                     AND (truoc ->> 'Thông tin chủ' = ANY($9) OR sau ->> 'Thông tin chủ' = ANY($9))))
               AND (truoc IS NOT NULL OR sau IS NOT NULL)",
        )
        .bind(t.db)
        .bind(&bang)
        .bind(&ban_ghi_id)
        .bind(BANG_LICH_SU.as_slice())
        .bind(&ls)
        .bind(quy_chu)
        .bind(&thua)
        .bind(&luot)
        .bind(&ten)
        .fetch_one(&mut *g.kn)
        .await?;
    }
    if co_nk {
        n += sqlx::query_scalar::<_, i64>(
            "SELECT count(*) FROM nhat_ky WHERE (dia_ban_id = $1 OR dia_ban_id IS NULL)
               AND hanh_dong NOT IN ('xoa_theo_yeu_cau', 'xoa_anh_ban_giao') AND (
                 (doi_tuong, doi_tuong_id) IN (SELECT b, i::text FROM unnest($2::text[], $3::bigint[]) AS u(b, i))
                 OR id = ANY($4)
                 OR ($5 AND doi_tuong = 'quy_chu' AND (doi_tuong_id = ANY($6) OR luot = ANY($7))
                     AND (truoc ->> 'Thông tin chủ' = ANY($8) OR sau ->> 'Thông tin chủ' = ANY($8))))
               AND (truoc IS NOT NULL OR sau IS NOT NULL)",
        )
        .bind(t.db)
        .bind(&bang)
        .bind(&ban_ghi_id)
        .bind(&nk)
        .bind(quy_chu)
        .bind(&thua)
        .bind(&luot)
        .bind(&ten)
        .fetch_one(&mut *g.kn)
        .await?;
    }
    Ok(n)
}

/// POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so {ma, ly_do, thu=true} — xem trước; `thu: false` nhường Python.
pub async fn xoa_ho_so(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let ma = t.chu(
        "ma",
        &Chu {
            it: 1,
            nhieu: 250,
            ..CHU_TU_DO
        },
    );
    let ma = t.bat_buoc("ma", ma);
    let ly_do = t.chu(
        "ly_do",
        &Chu {
            it: 3,
            nhieu: 500,
            ..CHU_TU_DO
        },
    );
    let _ = t.bat_buoc("ly_do", ly_do);
    let thu = t.co_khong("thu");
    let thu = t.mac_dinh("thu", thu, true);
    t.xong()?;
    if !thu {
        return Err(Loi::Nhuong("xóa thật của Xóa theo hồ sơ ở lại Python"));
    }
    let id = g.id()?;
    dia_ban(g, id).await?;
    let ma = cat(&ma).to_string();
    let k = khoa(&ma);
    if k.is_empty() {
        let cau = format!("Mã hồ sơ \"{ma}\" không có chữ / số nào — gõ đúng mã.");
        return Err(loi_422("du_lieu_sai", &cau, Some("ma")));
    }
    if let Some(r) = viec_ocr_mo(g, id, &k).await? {
        let cau = format!("Địa bàn đang có việc OCR chờ / đang chạy có thể ghi lại hồ sơ \"{ma}\" — chờ xong (hoặc hủy) rồi xóa.");
        return xung_dot("da_co", &cau, &chuan(ra_viec(&r)?)?);
    }
    let t = tim(g, id, &ma).await?;
    let tn_ids: Vec<i64> = t.tn.iter().map(|x| x.0).collect();
    let trang: i64 = sqlx::query_scalar("SELECT count(*) FROM tn_trang WHERE ho_so_id = ANY($1)")
        .bind(&tn_ids)
        .fetch_one(&mut *g.kn)
        .await?;
    let tep = tep_cua(g, &t, None).await?.len();
    let vet = dem_vet(g, &t).await?;
    let dem = J::Dict(vec![
        ("ho_so_tiep_nhan".into(), so(t.tn.len())),
        ("trang_tiep_nhan".into(), J::So(trang.to_string())),
        ("ho_so_ocr".into(), so(t.ho_so.len())),
        ("ban_quet".into(), so(t.quet.len())),
        ("tep_cay".into(), so(t.cay.len())),
        ("don".into(), so(t.don.len())),
        ("don_mo".into(), so(t.don_mo.len())),
        ("dong_ra_soat".into(), so(t.dong.len())),
        ("dong_so_theo_doi".into(), so(t.so.len())),
        ("dong_so_chung".into(), so(t.so_chung.len())),
        ("dong_da_lam".into(), so(t.da_lam.len())),
        ("tep".into(), so(tep)),
        ("dong_nhat_ky".into(), J::So(vet.to_string())),
    ]);
    tra(StatusCode::OK, &J::Dict(vec![("ma".into(), J::Chu(ma)), ("dem".into(), dem)]))
}

// ------------------------------------------------------------------------------------------------------------ Xóa ảnh đã bàn giao
/// Một hồ sơ sẽ xóa ảnh: (mã, kết quả tim, id tệp).
type HoSoXoa = (String, Tim, BTreeSet<i64>);

/// xoa_ho_so._ban_giao → (hồ sơ sẽ xóa, [(lý do bỏ qua, số hồ sơ)] theo thứ tự gặp). `kho`: None khi không có Drive giữ bản gốc.
async fn ban_giao(g: &mut Ghi<'_>, db: i64, kho: Option<&PathBuf>) -> Kq<(Vec<HoSoXoa>, Vec<(String, i64)>)> {
    // ma_ban_giao_qua_han: cùng câu với bản Python (thứ tự theo min(ma_ho_so))
    let qua_han: Vec<(String, String)> = sqlx::query(
        "SELECT min(ma_ho_so) AS ma, max(tao_luc)::text AS luc FROM ban_giao WHERE dia_ban_id = $1 GROUP BY khoa_ma
          HAVING max(tao_luc) < now() - interval '12 months' ORDER BY min(ma_ho_so)",
    )
    .bind(db)
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(|r| Ok((r.try_get::<String, _>("ma")?, r.try_get::<String, _>("luc")?)))
    .collect::<Kq<_>>()?;
    let Some(kho) = kho else {
        let bo = if qua_han.is_empty() {
            Vec::new()
        } else {
            vec![("khong_drive".to_string(), qua_han.len() as i64)]
        };
        return Ok((Vec::new(), bo));
    };
    let (mut ra, mut bo): (Vec<HoSoXoa>, Vec<(String, i64)>) = (Vec::new(), Vec::new());
    for (ma, luc) in qua_han {
        let t = tim(g, db, &ma).await?;
        let ids = tep_cua(g, &t, Some(&luc)).await?;
        if ids.is_empty() {
            continue;
        }
        let ly_do = if viec_ocr_mo(g, db, &t.k).await?.is_some() {
            Some("dang_ocr")
        } else {
            let sha: Vec<String> = sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = ANY($1)")
                .bind(ids.iter().copied().collect::<Vec<_>>())
                .fetch_all(&mut *g.kn)
                .await?;
            let kho = kho.clone();
            // KhoTep.dau: <gốc>/.drive/<2>/<2>/<sha256>
            let du = tokio::task::spawn_blocking(move || {
                sha.iter()
                    .all(|s| s.len() >= 4 && kho.join(".drive").join(&s[..2]).join(&s[2..4]).join(s).is_file())
            })
            .await
            .map_err(|_| Loi::Nhuong("không xét được dấu Drive"))?;
            (!du).then_some("chua_len_drive")
        };
        match ly_do {
            Some(l) => match bo.iter_mut().find(|(x, _)| x == l) {
                Some((_, n)) => *n += 1,
                None => bo.push((l.to_string(), 1)),
            },
            None => ra.push((ma, t, ids)),
        }
    }
    Ok((ra, bo))
}

fn dict_bo(bo: &[(String, i64)]) -> J {
    J::Dict(bo.iter().map(|(k, n)| (k.clone(), J::So(n.to_string()))).collect())
}

/// Trước lệnh ghi đầu tiên: những gì bản Python sẽ lỗi lúc ghi (`{**(h.chuyen or {}), …}`, `(dm.anh or {}).items()`) → nhường.
fn kiem_truoc_khi_ghi(ds: &[HoSoXoa]) -> Kq<()> {
    for (_, t, _) in ds {
        for (_, c) in &t.tn {
            c.dict_hay_trong()?;
        }
        for (_, a) in &t.don_mo {
            a.dict_hay_trong()?;
        }
    }
    Ok(())
}

/// xoa_ho_so._bo_tep: bỏ mọi chỗ hồ sơ trỏ tới các tệp `ids` rồi xóa tệp không còn ai dùng (dòng tep_tai_len của địa bàn đi cùng tệp,
/// trong savepoint — vướng khóa ngoại thì giữ) → [sha256 đã xóa khỏi CSDL].
async fn bo_tep(g: &mut Ghi<'_>, t: &Tim, ids: &BTreeSet<i64>) -> Kq<Vec<String>> {
    if ids.is_empty() {
        return Ok(Vec::new());
    }
    let ids_v: Vec<i64> = ids.iter().copied().collect();
    let tn_ids: Vec<i64> = t.tn.iter().map(|x| x.0).collect();
    let bo_trang: HashSet<i64> =
        sqlx::query_scalar::<_, i64>("SELECT ho_so_id FROM tn_trang WHERE ho_so_id = ANY($1) AND tep_id = ANY($2)")
            .bind(&tn_ids)
            .bind(&ids_v)
            .fetch_all(&mut *g.kn)
            .await?
            .into_iter()
            .collect();
    sqlx::query("DELETE FROM tn_trang WHERE ho_so_id = ANY($1) AND tep_id = ANY($2)")
        .bind(&tn_ids)
        .bind(&ids_v)
        .execute(&mut *g.kn)
        .await?;
    let luc = luc_vn(g).await?;
    for (hs, _) in &t.tn {
        if bo_trang.contains(hs) {
            // như Dọn ảnh cũ: không thu hồi được nữa
            sqlx::query(
                "UPDATE tn_ho_so SET chuyen = CASE WHEN jsonb_typeof(chuyen) = 'object' THEN chuyen ELSE '{}'::jsonb END
                                           || jsonb_build_object('don_anh', $2::text)
                  WHERE id = $1",
            )
            .bind(hs)
            .bind(&luc)
            .execute(&mut *g.kn)
            .await?;
            sua_va_phat(g, *hs, "sua").await?;
        }
    }
    for (sql, ds) in [
        ("DELETE FROM ho_so_tep WHERE ho_so_id = ANY($1) AND tep_id = ANY($2)", &t.ho_so),
        ("DELETE FROM ho_so_quet WHERE id = ANY($1) AND tep_id = ANY($2)", &t.quet),
        ("DELETE FROM tep_dia_ban WHERE id = ANY($1) AND tep_id = ANY($2)", &t.cay),
    ] {
        sqlx::query(sql).bind(ds).bind(&ids_v).execute(&mut *g.kn).await?;
    }
    // đơn có cột trỏ tới tệp bỏ: lần flush của bản Python ghi theo thứ tự khóa chính
    let mut don: Vec<&Don> = t.don.iter().filter(|d| d.tep.iter().flatten().any(|x| ids.contains(x))).collect();
    don.sort_by_key(|d| d.id);
    for d in don {
        sqlx::query(
            "UPDATE don_dkdd SET tep_don_id = CASE WHEN tep_don_id = ANY($2) THEN NULL ELSE tep_don_id END,
                    tep_cccd_id = CASE WHEN tep_cccd_id = ANY($2) THEN NULL ELSE tep_cccd_id END,
                    tep_chu_ky_id = CASE WHEN tep_chu_ky_id = ANY($2) THEN NULL ELSE tep_chu_ky_id END,
                    tep_truoc_id = CASE WHEN tep_truoc_id = ANY($2) THEN NULL ELSE tep_truoc_id END,
                    tep_sau_id = CASE WHEN tep_sau_id = ANY($2) THEN NULL ELSE tep_sau_id END,
                    chu_ky_cho_tep_id = CASE WHEN chu_ky_cho_tep_id = ANY($2) THEN NULL ELSE chu_ky_cho_tep_id END
              WHERE id = $1",
        )
        .bind(d.id)
        .bind(&ids_v)
        .execute(&mut *g.kn)
        .await?;
    }
    let mut don_mo: Vec<&(i64, J)> = t.don_mo.iter().collect();
    don_mo.sort_by_key(|x| x.0);
    for (id, anh) in don_mo {
        let bo: Vec<&str> = anh
            .dict()
            .iter()
            .filter(|(_, v)| matches!(v.lay("tep_id"), J::So(s) if s.parse::<i64>().is_ok_and(|x| ids.contains(&x))))
            .map(|(k, _)| k.as_str())
            .collect();
        if !bo.is_empty() {
            sqlx::query("UPDATE don_mo SET anh = anh - $2::text[] WHERE id = $1")
                .bind(id)
                .bind(&bo)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    let mut xoa = Vec::new();
    for &tid in ids {
        sqlx::query("SAVEPOINT banin_xoa_anh").execute(&mut *g.kn).await?;
        let mut kq = sqlx::query("DELETE FROM tep_tai_len WHERE dia_ban_id = $1 AND tep_id = $2")
            .bind(t.db)
            .bind(tid)
            .execute(&mut *g.kn)
            .await
            .map(|_| None);
        if kq.is_ok() {
            kq = sqlx::query_scalar::<_, String>("DELETE FROM tep WHERE id = $1 RETURNING sha256")
                .bind(tid)
                .fetch_optional(&mut *g.kn)
                .await;
        }
        match kq {
            Ok(sha) => {
                sqlx::query("RELEASE SAVEPOINT banin_xoa_anh").execute(&mut *g.kn).await?;
                xoa.extend(sha);
            }
            // `except Exception: lop.rollback()` của bản Python: còn chỗ khác dùng (khóa ngoại RESTRICT) — giữ, đi tiếp
            Err(_) => {
                sqlx::query("ROLLBACK TO SAVEPOINT banin_xoa_anh").execute(&mut *g.kn).await?;
            }
        }
    }
    Ok(xoa)
}

/// POST /api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao {thu=true}
pub async fn xoa_anh_ban_giao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut t = g.than()?;
    let thu = t.co_khong("thu");
    let thu = t.mac_dinh("thu", thu, true);
    t.xong()?;
    let id = g.id()?;
    dia_ban(g, id).await?;
    if !thu && std::env::var("TRUNG_TAM_NEN_HANG_VIEC").is_ok_and(|v| v.trim() == "1") {
        return Err(Loi::Nhuong("TRUNG_TAM_NEN_HANG_VIEC=1: bản Python xếp việc xóa ảnh"));
    }
    // han_luu.co_drive: kho tệp + Drive giữ bản gốc (TRUNG_TAM_KHO_DRIVE_TOKEN)
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if g.app.cau_hinh.co_drive => {
            if p.is_relative() {
                return Err(Loi::Nhuong("kho tệp là đường dẫn tương đối"));
            }
            Some(p.clone())
        }
        _ => None,
    };
    if !thu {
        // lich_su.dat(nguon='tay') rồi khoa_ocr: khóa xếp OCR (`ocr:<địa bàn>:<mã phiên>`) của mọi phiên của địa bàn tới hết giao dịch
        sqlx::query("SELECT set_config('banin.nguon', 'tay', true)")
            .execute(&mut *g.kn)
            .await?;
        let mut phien: Vec<String> = sqlx::query_scalar("SELECT ma FROM phien_ocr WHERE dia_ban_id = $1")
            .bind(id)
            .fetch_all(&mut *g.kn)
            .await?;
        phien.sort(); // sorted() của Python: theo mã ký tự, như so chuỗi của Rust
        for ma in phien {
            sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
                .bind(format!("ocr:{id}:{ma}"))
                .execute(&mut *g.kn)
                .await?;
        }
    }
    let (ds, bo) = ban_giao(g, id, kho.as_ref()).await?;
    if thu {
        let ho_so = J::Ds(
            ds.iter()
                .map(|(ma, _, ids)| J::Dict(vec![("ma".into(), J::Chu(ma.clone())), ("tep".into(), so(ids.len()))]))
                .collect(),
        );
        let than = J::Dict(vec![
            ("thang".into(), J::So(THANG_BAN_GIAO.to_string())),
            ("ho_so".into(), ho_so),
            ("bo_qua".into(), dict_bo(&bo)),
        ]);
        return tra(StatusCode::OK, &than);
    }
    kiem_truoc_khi_ghi(&ds)?;
    let (mut xoa, mut ma) = (Vec::new(), Vec::new());
    for (m, t, ids) in &ds {
        // tệp dùng chung còn giữ thì hồ sơ vẫn mất liên kết — vẫn ghi mã
        xoa.extend(bo_tep(g, t, ids).await?);
        ma.push(J::Chu(m.clone()));
    }
    let tom = vec![
        ("ho_so".to_string(), so(ma.len())),
        ("tep_xoa".to_string(), so(xoa.len())),
        ("bo_qua".to_string(), dict_bo(&bo)),
    ];
    if !ma.is_empty() {
        let mut sau = tom.clone();
        sau.push(("thang".into(), J::So(THANG_BAN_GIAO.to_string())));
        sau.push(("ma".into(), J::Ds(ma.clone())));
        g.nhat_ky(NhatKy {
            hanh_dong: "xoa_anh_ban_giao",
            doi_tuong: "dia_ban",
            doi_tuong_id: Some(id.to_string()),
            truoc: None::<super::Rong>,
            sau: Some(&J::Dict(sau)),
            dia_ban_id: Some(id),
        })
        .await?;
    }
    let cau = format!("Đã xóa {} tệp của {} hồ sơ trên máy chủ. {CAU_DRIVE}", xoa.len(), ma.len());
    let mut than = tom;
    than.push(("cau".into(), J::Chu(cau)));
    let mut tl = tra(StatusCode::OK, &J::Dict(than))?;
    if let (false, Some(kho)) = (xoa.is_empty(), kho) {
        // bản Python bỏ tệp khỏi đĩa sau khi trả lời (BackgroundTasks, TN.xoa_tep_neu_bo); ở đây sau commit, trước khi trả lời — chạy hết dù
        // khách đã ngắt; mỗi tệp dưới khóa theo sha256 (còn dòng `tep` — tệp vừa gửi lại cùng nội dung — thì giữ)
        let (status, than) = (tl.status, std::mem::take(&mut tl.than));
        let (be, ma_yc) = (g.app.be.clone(), crate::ma_yeu_cau::hien_tai());
        tl.sau = Some(Box::pin(async move {
            let viec = tokio::spawn(crate::ma_yeu_cau::trong(ma_yc, async move {
                for sha in &xoa {
                    if let Err(e) = xoa_tep_neu_bo(&be, &kho, sha).await {
                        crate::ghi!(
                            "xóa ảnh đã bàn giao: bỏ qua một tệp, lỗi CSDL lúc xét / xóa ({})",
                            crate::loi_api::loai_csdl(&e)
                        );
                    }
                }
            }));
            let _ = viec.await;
            Ok((status, than))
        }));
    }
    Ok(tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn loc_va_khop_nhu_python() {
        assert_eq!(mau_loc("ab 10000001").unwrap(), "%10000001%");
        assert_eq!(mau_loc("cv 30 ab").unwrap(), "%cv%"); // khúc dài nhất, khúc đầu khi bằng nhau
        assert!(mau_loc("đ").is_err());
        let k = khoa("AB 123");
        assert!(khop_duong("Thôn Một/AB 123/AB 123 - GCN.pdf", &k));
        assert!(khop_duong("x/AB 123 - GT.pdf", &k));
        assert!(!khop_duong("x/AB 123 - GTX.pdf", &k));
        assert!(!khop_duong("x/AB 1234 - GCN.pdf", &k));
        assert_eq!(ma_truoc_tep("AB 1 - GCN - GT.pdf"), Some("AB 1"));
        assert_eq!(ma_truoc_tep("AB 1 - GCNX - GT"), Some("AB 1 - GCNX"));
        assert_eq!(ma_truoc_tep(" - GT.pdf"), None);
    }

    #[test]
    fn cac_ma_va_id_nhu_python() {
        assert_eq!(cac_ma(&J::Chu("AB 1; ab 2\n, ".into())).unwrap(), ["AB 1", "ab 2"]);
        assert!(cac_ma(&J::Trong).unwrap().is_empty());
        assert!(cac_ma(&J::So("5".into())).is_err());
        assert_eq!(chu_so_id(&J::Chu("12".into())).unwrap(), Some(12));
        assert_eq!(chu_so_id(&J::So("7".into())).unwrap(), Some(7));
        assert_eq!(chu_so_id(&J::So("0".into())).unwrap(), None);
        assert_eq!(chu_so_id(&J::Chu("0".into())).unwrap(), Some(0));
        assert_eq!(chu_so_id(&J::Chu("x1".into())).unwrap(), None);
        assert_eq!(chu_so_id(&J::Dung(true)).unwrap(), None);
        assert!(chu_so_id(&J::Chu("²".into())).is_err());
    }
}
