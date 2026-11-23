//! routers/lich_su.py (phần xem) và trung_tam/lich_su_doc.py: lịch sử từng ô của một phiên OCR, một thửa, một đơn.

use std::collections::HashMap;
use std::collections::hash_map::Entry;

use loi::py::la_d;
use serde::Serialize;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Postgres, QueryBuilder, Row};

use super::YeuCau;
use super::chung::{ten_nguoi, tra, vua_dai};
use super::don;
use crate::bang_py::{CHU_DON, COT_NGAY, COT_RA_SOAT, COT_SO, LICH_SU_AN, TEN_DON, TEN_KHOA_DON, TEN_RA_SOAT};
use crate::csdl::{json, khoa_py};
use crate::json_py::{J, chu_so, g10, ngay_thuong, thuc};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio_vn;
use crate::xac_thuc::{Ai, dia_ban_duoc_xem, kiem_quyen};

/// lich_su_doc: số dòng lich_su mỗi trang, số chữ hiện của một ô, số dòng đã xóa tối đa.
const SO_DONG_TRANG: usize = 100;
const CHU_TOI_DA: usize = 300;
const DONG_DA_XOA_TOI_DA: i64 = 500;
const NHUONG_O: Loi = Loi::Nhuong("giá trị ô dạng lạ");

#[derive(Serialize)]
struct O {
    cot: String,
    ten: String,
    cu: String,
    moi: String,
}

// ------------------------------------------------------------------------------------------------------------ giá trị → chữ
/// lich_su_doc._chu
fn chu(v: &J) -> Kq<String> {
    if let Some(n) = v.ngay() {
        let (y, m, d) = n.chu().and_then(ngay_thuong).ok_or(NHUONG_O)?;
        return Ok(format!("{d}/{m}/{y}"));
    }
    Ok(match v {
        J::Trong => String::new(),
        J::Dung(b) => if *b { "Có" } else { "Không" }.into(),
        J::So(s) => g10(thuc(s)?),
        J::Chu(s) => rut(s),
        J::Ds(ds) => rut(&noi(ds.iter())?),
        J::Dict(ds) => rut(&noi(ds.iter().map(|x| &x.1))?),
    })
}

fn noi<'a>(cac: impl Iterator<Item = &'a J>) -> Kq<String> {
    let cac = cac.map(chu).collect::<Kq<Vec<_>>>()?;
    Ok(cac.into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(", "))
}

fn rut(s: &str) -> String {
    match s.char_indices().nth(CHU_TOI_DA) {
        Some((i, _)) => format!("{}…", &s[..i]),
        None => s.into(),
    }
}

/// lich_su_doc.hien_o: ô rà soát như trên form (ui/core/ra_soat.gia_tri_widget với ngày và số; dạng khác nhường).
pub(super) fn hien_o(cot: &str, v: &J) -> Kq<String> {
    if let J::Chu(s) = v {
        return Ok(s.clone());
    }
    if tra(TEN_RA_SOAT, cot).is_some() || *v == J::Trong {
        return chu(v);
    }
    match v {
        J::Dict(_) => {
            let n = v.ngay().and_then(J::chu).ok_or(NHUONG_O)?;
            let (y, m, d) = ngay_thuong(n).ok_or(NHUONG_O)?;
            Ok(if COT_NGAY.contains(&cot) {
                format!("{d}/{m}/{y}")
            } else {
                n.into()
            })
        }
        J::So(s) if COT_NGAY.contains(&cot) || thuc(s)? == 0.0 && !COT_SO.contains(&cot) => Err(NHUONG_O),
        J::So(s) if COT_SO.contains(&cot) => Ok(g10(thuc(s)?)),
        J::So(s) => chu_so(s),
        _ => Err(NHUONG_O),
    }
}

/// Mẫu `\d{4}-\d\d-\d\d` ở đầu chuỗi → phần còn lại.
fn sau_ngay(s: &str) -> Option<&str> {
    let mut c = s.char_indices();
    for mau in "0000-00-00".chars() {
        let (_, x) = c.next()?;
        if if mau == '0' { !la_d(x) } else { x != mau } {
            return None;
        }
    }
    Some(c.as_str())
}

/// Chữ dạng giờ (lich_su_doc.GIO_RE).
fn la_gio(s: &str) -> bool {
    let Some(con) = sau_ngay(s) else { return false };
    let c: Vec<char> = con.chars().collect();
    matches!(c.as_slice(), [t, a, b, ':', d, e, sau @ ..]
        if matches!(t, 'T' | ' ') && [a, b, d, e].into_iter().all(|x| la_d(*x)) && !sau.contains(&'\n'))
}

/// `datetime.fromisoformat(s)` có múi giờ → giờ Việt Nam 'dd/mm/yyyy HH:MM'. Chỉ nhận dạng PostgreSQL / isoformat ghi ra; dạng khác nhường.
fn gio_vn(s: &str) -> Kq<String> {
    const LA: Loi = Loi::Nhuong("giờ viết lạ");
    let so = |t: Option<&str>| {
        t.filter(|t| t.bytes().all(|c| c.is_ascii_digit()))
            .and_then(|t| t.parse::<i64>().ok())
            .ok_or(LA)
    };
    if !s.is_ascii() || s.len() < 22 {
        return Err(LA);
    }
    ngay_thuong(&s[..10]).ok_or(LA)?;
    let (y, mo, d) = (so(s.get(..4))?, so(s.get(5..7))?, so(s.get(8..10))?);
    let (h, mi) = (so(s.get(11..13))?, so(s.get(14..16))?);
    let (giay, mui) = s[16..].split_at(s.len() - 16 - 6);
    let giay_dung = match giay.as_bytes() {
        [b':', a, b] | [b':', a, b, b'.', _, ..] => {
            a.is_ascii_digit() && b.is_ascii_digit() && *a < b'6' && giay[3..].bytes().skip(1).all(|c| c.is_ascii_digit())
        }
        _ => false,
    };
    let dau = match mui.as_bytes() {
        [b'+', _, _, b':', _, _] => 1,
        [b'-', _, _, b':', _, _] => -1,
        _ => return Err(LA),
    };
    let lech = dau * (so(mui.get(1..3))? * 60 + so(mui.get(4..6))?);
    if !giay_dung || h > 23 || mi > 59 || lech.abs() >= 24 * 60 {
        return Err(LA);
    }
    let phut = so_ngay(y, mo, d) * 1440 + h * 60 + mi - lech + 7 * 60;
    let (y, mo, d) = ngay_tu_so(phut.div_euclid(1440));
    let phut = phut.rem_euclid(1440);
    Ok(format!("{d:02}/{mo:02}/{y:04} {:02}:{:02}", phut / 60, phut % 60))
}

/// Số ngày từ 1970-01-01 (lịch Gregory).
fn so_ngay(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let ky = y.div_euclid(400);
    let nam = y - ky * 400;
    let trong_nam = (153 * ((m + 9) % 12) + 2) / 5 + d - 1;
    ky * 146_097 + nam * 365 + nam / 4 - nam / 100 + trong_nam - 719_468
}

fn ngay_tu_so(so: i64) -> (i64, i64, i64) {
    let z = so + 719_468;
    let ky = z.div_euclid(146_097);
    let doe = z - ky * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + ky * 400 + i64::from(m <= 2), m, doy - (153 * mp + 2) / 5 + 1)
}

/// lich_su_doc._chu_don
fn chu_don(cot: &str, v: &J) -> Kq<String> {
    if *v == J::Trong {
        return Ok(String::new());
    }
    if cot.starts_with("tep_") {
        return Ok("Có".into()); // không đưa khóa tệp ra ngoài
    }
    if let (Some(x), J::Chu(s)) = (CHU_DON.iter().find(|x| x.0 == cot), v) {
        return Ok(tra(x.1, s).unwrap_or(s).into());
    }
    let s = chu(v)?;
    if la_gio(&s) {
        return gio_vn(&s);
    }
    Ok(match sau_ngay(&s) {
        Some("") => {
            let p: Vec<&str> = s.split('-').collect();
            format!("{}/{}/{}", p[2], p[1], p[0])
        }
        _ => s,
    })
}

// ------------------------------------------------------------------------------------------------------------ các ô của một lần sửa
#[derive(Clone, PartialEq)]
enum Khuc {
    Chu(String),
    So(usize),
}

/// lich_su_doc._la
fn la(v: &J, duong: &[Khuc], ra: &mut Vec<(Vec<Khuc>, J)>) -> Kq<()> {
    let them = |k| duong.iter().cloned().chain([k]).collect::<Vec<_>>();
    match v {
        J::Dict(ds) => {
            for (k, x) in ds {
                la(x, &them(Khuc::Chu(k.clone())), ra)?;
            }
        }
        J::Ds(ds) if ds.iter().any(|x| matches!(x, J::Dict(_) | J::Ds(_))) => {
            for (i, x) in ds.iter().enumerate() {
                la(x, &them(Khuc::So(i + 1)), ra)?;
            }
        }
        v if chu(v)?.is_empty() => {}
        v => ra.push((duong.to_vec(), v.clone())),
    }
    Ok(())
}

/// lich_su_doc._ten_don
fn ten_don(duong: &[Khuc]) -> String {
    let mut phan: Vec<String> = Vec::new();
    for p in duong {
        match p {
            Khuc::So(n) => {
                let truoc = phan.pop().unwrap_or_else(|| "Mục".into());
                phan.push(format!("{truoc} {n}"));
            }
            Khuc::Chu(s) if s != "du_lieu" => {
                let t = tra(TEN_KHOA_DON, s).unwrap_or(s);
                if !t.is_empty() {
                    phan.push(t.into());
                }
            }
            Khuc::Chu(_) => {}
        }
    }
    phan.join(" · ")
}

/// Ô lá của một đơn: (khóa gốc, đường dẫn trong form), tên, chữ.
type La = ((String, Vec<Khuc>), String, String);

/// lich_su_doc._la_don
fn la_don(gt: &J) -> Kq<Vec<La>> {
    let mut ra = Vec::new();
    for (k, v) in gt.dict() {
        if let Some(ten) = tra(TEN_DON, k) {
            ra.push(((k.clone(), Vec::new()), ten.to_string(), chu_don(k, v)?));
            continue;
        }
        // lich_su_doc.FORM_HIEN
        let loc;
        let v = match (k.as_str(), v) {
            ("form.than", J::Dict(ds)) => {
                loc = J::Dict(ds.iter().filter(|x| x.0 == "du_lieu").cloned().collect());
                &loc
            }
            ("form.than" | "form.form" | "form.cccd" | "form.ngay_don", v) => v,
            _ => continue,
        };
        let goc = k.strip_prefix("form.").unwrap_or_default();
        let mut cac = Vec::new();
        la(v, &[], &mut cac)?;
        for (d, x) in cac {
            let ten = if d.is_empty() {
                ten_don(&[Khuc::Chu(goc.into())])
            } else {
                ten_don(&d)
            };
            let cot = match d.last() {
                Some(Khuc::Chu(s)) => s,
                _ => goc,
            };
            let chu = chu_don(cot, &x)?;
            let ten = if goc == "cccd" { format!("Thẻ CCCD · {ten}") } else { ten };
            ra.push(((k.clone(), d), ten, chu));
        }
    }
    Ok(ra)
}

/// lich_su_doc._o_don
fn o_don(truoc: &J, sau: &J) -> Kq<Vec<O>> {
    let (cu, moi) = (la_don(truoc)?, la_don(sau)?);
    let tim = |ds: &[La], k: &(String, Vec<Khuc>)| ds.iter().find(|x| x.0 == *k).map_or_else(String::new, |x| x.2.clone());
    let mut ra = Vec::new();
    for (k, ten, _) in cu.iter().chain(moi.iter().filter(|x| cu.iter().all(|y| y.0 != x.0))) {
        let (a, b) = (tim(&cu, k), tim(&moi, k));
        let thay = a == b && !a.is_empty() && k.0.starts_with("tep_"); // cùng là 'Có': file khác
        if a != b || thay {
            let mut cot = k.0.clone();
            for p in &k.1 {
                match p {
                    Khuc::Chu(s) => cot += &format!(".{s}"),
                    Khuc::So(n) => cot += &format!(".{n}"),
                }
            }
            ra.push(O {
                cot,
                ten: ten.clone(),
                cu: a,
                moi: if thay { "Đã thay".into() } else { b },
            });
        }
    }
    Ok(ra)
}

/// Ô rà soát người sửa được (lich_su_doc.cot_ra_soat): (cột, tên).
pub(super) fn cot_ra_soat() -> impl Iterator<Item = (&'static str, &'static str)> {
    let cot = COT_RA_SOAT.iter().filter(|x| !x.0.starts_with('_'));
    cot.chain(TEN_RA_SOAT).copied()
}

/// lich_su_doc.cac_o
fn cac_o(bang: &str, truoc: &J, sau: &J) -> Kq<Vec<O>> {
    truoc.dict_hay_trong()?;
    sau.dict_hay_trong()?;
    if bang == "don_dkdd" {
        return o_don(truoc, sau);
    }
    let mut ra = Vec::new();
    let mut them = |cot: &str, ten: &str, cu: String, moi: String| {
        if cu != moi {
            ra.push(O {
                cot: cot.into(),
                ten: ten.into(),
                cu,
                moi,
            });
        }
    };
    if bang == "ra_soat_dong" {
        for (c, t) in cot_ra_soat().filter(|x| truoc.co(x.0) || sau.co(x.0)) {
            them(c, t, hien_o(c, truoc.lay(c))?, hien_o(c, sau.lay(c))?);
        }
    } else {
        let an = LICH_SU_AN.iter().find(|x| x.0 == bang).ok_or(Loi::Nhuong("bảng lịch sử lạ"))?.1;
        let cac = truoc.dict().iter().chain(sau.dict().iter().filter(|x| !truoc.co(&x.0)));
        for (c, _) in cac.filter(|x| !an.contains(&x.0.as_str()) && !x.0.starts_with('_')) {
            them(c, c, chu(truoc.lay(c))?, chu(sau.lay(c))?);
        }
    }
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ lượt
#[derive(Serialize)]
struct DongLuot {
    lich_su_id: i64,
    viec: String,
    ma_dong: String,
    ma_ho_so: String,
    ban_ghi_id: Option<i64>,
    nhom: String,
    phien_ocr_id: Option<i64>,
    o: Vec<O>,
}

#[derive(Serialize)]
struct Luot {
    luot: String,
    luc: String,
    email: String,
    ten: String,
    nguon: String,
    thiet_bi: String,
    cac_dong: Vec<DongLuot>,
}

#[derive(Serialize)]
struct CacLuot {
    luot: Vec<Luot>,
    truoc_id: Option<i64>,
    duoc_sua: bool,
}

fn hay_rong(r: &PgRow, cot: &str) -> Kq<String> {
    Ok(r.try_get::<Option<String>, _>(cot)?.unwrap_or_default())
}

fn ten_cua_dong(r: &PgRow) -> Kq<String> {
    Ok(ten_nguoi(&hay_rong(r, "ho_ten")?, &hay_rong(r, "email")?))
}

/// Câu lịch sử, đã có WHERE: nơi gọi thêm điều kiện trên `lich_su`.
fn cau_luot() -> QueryBuilder<Postgres> {
    let an: Vec<String> = LICH_SU_AN.iter().flat_map(|x| x.1.iter().map(|s| (*s).to_string())).collect();
    let mut cau = QueryBuilder::new(concat!(
        "SELECT lich_su.id, ",
        sql_gio_vn!("lich_su.luc"),
        " AS luc, lich_su.bang, lich_su.viec, lich_su.ban_ghi_id, lich_su.phien_ocr_id, lich_su.nhom, lich_su.ma, lich_su.ma_ho_so,
               lich_su.truoc, lich_su.sau, lich_su.email, lich_su.nguon, lich_su.luot, n.ho_ten, t.ten AS thiet_bi
          FROM lich_su LEFT JOIN nguoi_dung n ON n.id = lich_su.nguoi_dung_id LEFT JOIN thiet_bi t ON t.id = lich_su.thiet_bi_id
         WHERE (lich_su.viec <> 'sua' OR EXISTS (SELECT 1 FROM jsonb_object_keys(coalesce(lich_su.truoc, '{}') || coalesce(lich_su.sau, '{}')) AS k(cot)
                                                  WHERE left(k.cot, 1) <> '_' AND k.cot <> ALL ("
    ));
    cau.push_bind(an).push(")))");
    cau
}

/// lich_su_doc.cac_luot
async fn cac_luot(kn: &mut PgConnection, mut cau: QueryBuilder<Postgres>, truoc_id: Option<i64>, duoc_sua: bool) -> Kq<CacLuot> {
    if let Some(id) = truoc_id {
        cau.push(" AND lich_su.id < ").push_bind(id);
    }
    let gioi_han = i64::try_from(SO_DONG_TRANG + 1).map_err(|_| Loi::Nhuong("trang quá dài"))?;
    cau.push(" ORDER BY lich_su.id DESC LIMIT ").push_bind(gioi_han);
    let hang = cau.build().fetch_all(kn).await?;
    let (mut luot, mut o_dau): (Vec<Luot>, HashMap<String, usize>) = (Vec::new(), HashMap::new());
    let mut cuoi = None;
    for r in hang.iter().take(SO_DONG_TRANG) {
        cuoi = Some(r.try_get::<i64, _>("id")?);
        let (viec, ma_luot): (String, String) = (r.try_get("viec")?, r.try_get("luot")?);
        let bang: String = r.try_get("bang")?;
        let o = cac_o(&bang, &J::cot(json(r, "truoc")?)?, &J::cot(json(r, "sau")?)?)?;
        if viec == "sua" && o.is_empty() {
            continue;
        }
        let i = match o_dau.entry(ma_luot) {
            Entry::Occupied(x) => *x.get(),
            Entry::Vacant(x) => {
                luot.push(Luot {
                    luot: x.key().clone(),
                    luc: r.try_get("luc")?,
                    email: hay_rong(r, "email")?,
                    ten: ten_cua_dong(r)?,
                    nguon: r.try_get("nguon")?,
                    thiet_bi: hay_rong(r, "thiet_bi")?,
                    cac_dong: Vec::new(),
                });
                *x.insert(luot.len() - 1)
            }
        };
        luot[i].cac_dong.push(DongLuot {
            lich_su_id: r.try_get("id")?,
            viec,
            ma_dong: hay_rong(r, "ma")?,
            ma_ho_so: hay_rong(r, "ma_ho_so")?,
            ban_ghi_id: r.try_get("ban_ghi_id")?,
            nhom: hay_rong(r, "nhom")?,
            phien_ocr_id: r.try_get("phien_ocr_id")?,
            o,
        });
    }
    Ok(CacLuot {
        luot,
        truoc_id: cuoi.filter(|_| hang.len() > SO_DONG_TRANG),
        duoc_sua,
    })
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// Phiên OCR được xem → (địa bàn, được sửa).
async fn phien_ocr(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<(i64, bool)> {
    let Some(db): Option<i64> = sqlx::query_scalar("SELECT dia_ban_id FROM phien_ocr WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có phiên OCR này."));
    };
    let sua = kiem_quyen(kn, ai, db, false).await?;
    Ok((db, sua))
}

pub async fn cua_phien(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chu = |ten| Ok::<_, Loi>(tv.chu(ten)?.unwrap_or_default().to_string());
    let (bang, ma_ho_so, ma_dong) = (chu("bang")?, chu("ma_ho_so")?, chu("ma_dong")?);
    let truoc_id = tv.so("truoc_id")?;
    let (mut kn, ai) = yc.vao().await?;
    let (db, sua) = phien_ocr(&mut kn, &ai, id).await?;
    // lich_su_doc.dieu_kien_ra_soat
    let mut cau = cau_luot();
    cau.push(" AND lich_su.bang = 'ra_soat_dong' AND ((lich_su.phien_ocr_id = ")
        .push_bind(id);
    if !bang.is_empty() {
        cau.push(" AND coalesce((SELECT x.bang FROM ra_soat_dong x WHERE x.id = lich_su.ban_ghi_id), lich_su.nhom) = ")
            .push_bind(bang);
    }
    cau.push(")");
    if !ma_ho_so.is_empty() || !ma_dong.is_empty() {
        // lần sửa cũ không rõ phiên: cùng địa bàn, cùng hồ sơ / dòng
        cau.push(" OR (lich_su.phien_ocr_id IS NULL AND lich_su.dia_ban_id = ")
            .push_bind(db)
            .push(")");
    }
    cau.push(")");
    for (dieu_kien, v) in [(" AND lich_su.ma_ho_so = ", ma_ho_so), (" AND lich_su.ma = ", ma_dong)] {
        if !v.is_empty() {
            cau.push(dieu_kien).push_bind(v);
        }
    }
    let ra = cac_luot(&mut kn, cau, truoc_id, sua).await?;
    kn.tra(&ra).await
}

/// Tham số `bang` bắt buộc, không rỗng.
fn bang_bat_buoc(tv: &super::TruyVan) -> Kq<&str> {
    tv.chu("bang")?.filter(|b| !b.is_empty()).ok_or(Loi::Nhuong("thiếu tên bảng"))
}

pub async fn o_da_sua(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Sua {
        luc: String,
        ai: String,
        nguon: String,
        cu: String,
    }
    let id = yc.id()?;
    let tv = yc.truy_van();
    let bang = bang_bat_buoc(&tv)?;
    let (mut kn, ai) = yc.vao().await?;
    phien_ocr(&mut kn, &ai, id).await?;
    let cot: Vec<&str> = cot_ra_soat().map(|x| x.0).collect();
    // lich_su_doc.O_DA_SUA
    let hang = sqlx::query(concat!(
        "SELECT DISTINCT ON (d.ma_dong, k.cot) d.ma_dong, k.cot, ",
        sql_gio_vn!("l.luc"),
        " AS luc, l.nguon, l.email, n.ho_ten, l.truoc -> k.cot AS cu
           FROM lich_su l JOIN ra_soat_dong d ON d.phien_ocr_id = l.phien_ocr_id AND d.ma_dong = l.ma
           LEFT JOIN ra_soat_dong x ON x.id = l.ban_ghi_id
           LEFT JOIN nguoi_dung n ON n.id = l.nguoi_dung_id
           CROSS JOIN LATERAL jsonb_object_keys(coalesce(l.truoc, '{}') || coalesce(l.sau, '{}')) AS k(cot)
          WHERE l.phien_ocr_id = $1 AND l.bang = 'ra_soat_dong' AND l.viec = 'sua' AND l.nguon <> 'ocr' AND d.phien_ocr_id = $1 AND d.bang = $2
            AND (x.id = d.id OR (x.id IS NULL AND l.nhom = d.bang)) AND k.cot = ANY ($3)
          ORDER BY d.ma_dong, k.cot, l.id DESC"
    ))
    .bind(id)
    .bind(bang)
    .bind(cot)
    .fetch_all(&mut *kn)
    .await?;
    let mut ra: Vec<(String, Vec<(String, Sua)>)> = Vec::new();
    for r in &hang {
        let (ma, cot): (String, String) = (r.try_get("ma_dong")?, r.try_get("cot")?);
        khoa_py(&ma)?;
        let sua = Sua {
            luc: r.try_get("luc")?,
            ai: ten_cua_dong(r)?,
            nguon: r.try_get("nguon")?,
            cu: hien_o(&cot, &J::cot(json(r, "cu")?)?)?,
        };
        match ra.last_mut() {
            Some(x) if x.0 == ma => x.1.push((cot, sua)), // câu truy vấn xếp theo mã dòng
            _ => ra.push((ma, vec![(cot, sua)])),
        }
    }
    kn.tra(&CapChu(&ra.iter().map(|(ma, ds)| (ma.as_str(), CapChu(ds))).collect::<Vec<_>>()))
        .await
}

/// Danh sách cặp → dict JSON, giữ thứ tự.
struct CapChu<'a, K, V>(&'a [(K, V)]);

impl<K: Serialize, V: Serialize> Serialize for CapChu<'_, K, V> {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        s.collect_map(self.0.iter().map(|x| (&x.0, &x.1)))
    }
}

pub async fn dong_da_xoa(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Dong {
        lich_su_id: i64,
        luc: String,
        email: String,
        ten: String,
        nguon: String,
        ma_dong: String,
        ma_ho_so: String,
        ho_ten: String,
        o: Vec<O>,
    }
    #[derive(Serialize)]
    struct Ra {
        dong: Vec<Dong>,
        duoc_sua: bool,
    }
    let id = yc.id()?;
    let tv = yc.truy_van();
    let bang = bang_bat_buoc(&tv)?;
    let (mut kn, ai) = yc.vao().await?;
    let (_, duoc_sua) = phien_ocr(&mut kn, &ai, id).await?;
    let dong = sqlx::query(concat!(
        "SELECT l.id, ",
        sql_gio_vn!("l.luc"),
        " AS luc, l.email, l.nguon, l.ma, l.ma_ho_so, l.truoc, n.ho_ten FROM lich_su l LEFT JOIN nguoi_dung n ON n.id = l.nguoi_dung_id
          WHERE l.id IN (SELECT max(y.id) FROM lich_su y
                          WHERE y.phien_ocr_id = $1 AND y.bang = 'ra_soat_dong' AND y.viec = 'xoa' AND y.nhom = $2
                            AND NOT EXISTS (SELECT 1 FROM ra_soat_dong d WHERE d.phien_ocr_id = $1 AND d.bang = $2 AND d.ma_dong = y.ma)
                          GROUP BY y.ma)
          ORDER BY l.id DESC LIMIT $3"
    ))
    .bind(id)
    .bind(bang)
    .bind(DONG_DA_XOA_TOI_DA)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        let truoc = J::cot(json(r, "truoc")?)?;
        Ok(Dong {
            lich_su_id: r.try_get("id")?,
            luc: r.try_get("luc")?,
            email: hay_rong(r, "email")?,
            ten: ten_cua_dong(r)?,
            nguon: r.try_get("nguon")?,
            ma_dong: hay_rong(r, "ma")?,
            ma_ho_so: hay_rong(r, "ma_ho_so")?,
            ho_ten: chu(truoc.lay("H"))?,
            o: cac_o("ra_soat_dong", &truoc, &J::Trong)?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&Ra { dong, duoc_sua }).await
}

pub async fn cua_dia_ban(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    // lich_su_doc.BANG_CUA
    let bang = match tv.chu("loai")? {
        Some("theo_doi") => "theo_doi_thua",
        Some("quy_chu") => "quy_chu_sua",
        Some("don") => "don_dkdd",
        _ => return Err(Loi::Nhuong("loai lạ")),
    };
    let ma = vua_dai(tv.chu("ma")?.unwrap_or_default(), 1, 300)?.to_string();
    let tab = tv.chu("tab")?.unwrap_or_default().to_string();
    let (don_id, truoc_id) = (tv.so("don_id")?, tv.so("truoc_id")?);
    let (mut kn, ai) = yc.vao().await?;
    let sua = dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let mut cau = cau_luot();
    cau.push(" AND lich_su.bang = ")
        .push_bind(bang)
        .push(" AND lich_su.dia_ban_id = ")
        .push_bind(id);
    if bang != "don_dkdd" {
        cau.push(" AND lich_su.ma = ").push_bind(ma);
        if !tab.is_empty() {
            cau.push(" AND (lich_su.nhom = ").push_bind(tab).push(" OR lich_su.nhom IS NULL)");
        }
    } else if let Some(d) = don_id {
        don::duoc_xem(&mut kn, &ai, d).await?;
        cau.push(" AND lich_su.ban_ghi_id = ").push_bind(d);
    } else {
        // đơn của ai người đó thấy (routers/don_dkdd.py)
        cau.push(" AND lich_su.ban_ghi_id IN (SELECT d.id FROM don_dkdd d WHERE d.dia_ban_id = ")
            .push_bind(id)
            .push(" AND d.ma = ")
            .push_bind(ma);
        if !ai.la_admin() {
            cau.push(" AND d.nguoi_dung_id = ").push_bind(ai.nguoi_id);
        }
        cau.push(")");
    }
    let ra = cac_luot(&mut kn, cau, truoc_id, sua).await?;
    kn.tra(&ra).await
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        J::doc(s).unwrap()
    }

    fn o(bang: &str, a: &str, b: &str) -> Vec<String> {
        cac_o(bang, &j(a), &j(b))
            .unwrap()
            .into_iter()
            .map(|o| [o.cot, o.ten, o.cu, o.moi].join("|"))
            .collect()
    }

    #[test]
    fn gio_viet_nam() {
        assert_eq!(gio_vn("2026-11-23T23:30:10.12+00:00").unwrap(), "24/11/2026 06:30");
        assert_eq!(gio_vn("2026-12-31 18:00:00-05:30").unwrap(), "01/01/2027 06:30");
        assert_eq!(gio_vn("2028-03-01T00:00:00+07:00").unwrap(), "01/03/2028 00:00");
        assert_eq!(gio_vn("2028-03-01T00:00:00+08:00").unwrap(), "29/02/2028 23:00");
        for s in [
            "2026-11-23T08:09",
            "2026-11-23T08:09:10Z",
            "2026-11-23T25:09:10+07:00",
            "2026-11-23T08:09:60+07:00",
            "2026-11-23T08:09:1x+07:00",
        ] {
            assert!(gio_vn(s).is_err(), "{s}");
        }
        assert!(la_gio("2026-11-23T08:09 gì đó") && !la_gio("2026-11-23T8:09") && !la_gio("2026-11-23T08:09\nx"));
    }

    #[test]
    fn o_ra_soat() {
        assert_eq!(
            o(
                "ra_soat_dong",
                r#"{"AA": 95.0, "D": {"ngay": "2026-11-03"}, "ghi_chu": null, "_issues": "x", "T": 12}"#,
                r#"{"AA": 3.7606, "H": "Ấ", "trang_thai": "Đã kiểm", "T": "12"}"#
            ),
            [
                "D|Ngày cấp GCN|03/11/2026|",
                "H|Họ và tên||Ấ",
                "AA|Diện tích 1|95|3.7606",
                "trang_thai|Trạng thái||Đã kiểm"
            ]
        );
        for a in [r#"{"D": 1965}"#, r#"{"H": true}"#, r#"{"H": {"a": 1}}"#, r#"{"T": 0}"#, "[]"] {
            assert!(cac_o("ra_soat_dong", &j(a), &J::Trong).is_err(), "{a}");
        }
    }

    #[test]
    fn o_so_va_don() {
        assert_eq!(
            o(
                "theo_doi_thua",
                r#"{"tab": "x", "A": "1", "_b": 2}"#,
                r#"{"A": "2", "C": [1, true, ""]}"#
            ),
            ["A|A|1|2", "C|C||1, Có"]
        );
        assert_eq!(
            o(
                "don_dkdd",
                r#"{"tep_don_id": 1, "ngay_luu": "2026-11-03", "form.than": {"mau": "x", "du_lieu": {"cac_thua": [{"to": "1"}, {"to": "2"}]}}}"#,
                r#"{"tep_don_id": 2, "trang_thai": "huy", "form.cccd": {"so": "0"}, "form.o_nhap": 1, "form.than": {"du_lieu": {"cac_thua": [{"to": "1"}]}}, "form.form": [[1]]}"#
            ),
            [
                "tep_don_id|File đơn|Có|Đã thay",
                "ngay_luu|Ngày lưu|03/11/2026|",
                "form.than.du_lieu.cac_thua.2.to|Dòng thửa 2 · Tờ|2|",
                "trang_thai|Trạng thái||Đã hủy",
                "form.cccd.so|Thẻ CCCD · Số định danh||0",
                "form.form.1|Mục 1||1"
            ]
        );
        assert_eq!(rut(&"ấ".repeat(301)), format!("{}…", "ấ".repeat(300)));
    }
}
