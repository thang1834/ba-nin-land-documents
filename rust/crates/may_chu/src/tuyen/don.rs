//! routers/don_dkdd.py (danh sách theo ngày, tìm, một đơn, đơn chưa ký) và routers/don_mo.py (đơn đang mở). Đơn của ai người đó thấy.

use loi::py::noi_tu;
use loi::to::make_key;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::chung::{NguoiLam, ngay, su_kien_hom_nay, ten_cac_nguoi, ten_cua, ten_nguoi, ten_thon, vua_dai, xep_nguoi_lam};
use crate::csdl::{gio, gio_hay_trong, json};
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::{Ai, dia_ban_duoc_sua, dia_ban_duoc_xem, kiem_quyen};
use crate::{sql_gio, sql_gio_vn};

/// don_dkdd.MA_KHACH_MAY, TEN_MAY_QUAN_TRI, ID_MAY_QUAN_TRI
const MA_KHACH_MAY: &str = "may_quan_tri:";
const TEN_MAY_QUAN_TRI: &str = "Máy quản trị";
const ID_MAY_QUAN_TRI: i64 = 0;

/// Cột của một đơn (bảng `don_dkdd d`); nơi gọi nối phần WHERE.
macro_rules! chon {
    ($form:literal, $dieu_kien:expr) => {
        concat!(
            "SELECT d.id, d.dia_ban_id, d.ma_khach, d.ma, d.thon, d.ho_ten, d.mau, d.so_thua, to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay_luu, ",
            sql_gio!("d.ky_bu_luc"),
            " AS ky_bu_luc, d.trang_thai, d.nguon, d.phien_ban,
               CASE WHEN d.form #> '{may_quan_tri,gio_ro}' = 'false' THEN '' ELSE ",
            sql_gio_vn!("d.tao_luc", "HH24:MI"),
            " END AS gio, ",
            sql_gio!("d.tao_luc"),
            " AS tao_luc, d.chuyen, d.tep_chu_ky_id IS NOT NULL AS co_chu_ky, d.tep_cccd_id IS NOT NULL OR d.tep_truoc_id IS NOT NULL AS co_gt,
               (SELECT sha256 FROM tep WHERE id = d.tep_don_id) AS sha_don, (SELECT sha256 FROM tep WHERE id = d.tep_cccd_id) AS sha_cccd,
               (SELECT sha256 FROM tep WHERE id = d.tep_chu_ky_id) AS sha_chu_ky, (SELECT sha256 FROM tep WHERE id = d.tep_truoc_id) AS sha_truoc,
               (SELECT sha256 FROM tep WHERE id = d.tep_sau_id) AS sha_sau,
               d.chu_ky_cho_tep_id IS NOT NULL AS chu_ky_cho, d.chu_ky_cho_boi, ",
            sql_gio!("d.chu_ky_cho_luc"),
            " AS chu_ky_cho_luc, d.nguoi_dung_id, d.form #> '{than,du_lieu}' AS than_du_lieu, d.form -> 'form' AS form_dt, ",
            $form,
            " AS form FROM don_dkdd d WHERE ",
            $dieu_kien
        )
    };
}

/// don_dkdd.loc_nguoi: $2 quản trị viên, $3 người gọi, $4 người chọn ở ô Người làm (chỉ quản trị viên; 0 = đơn máy quản trị đẩy lên).
macro_rules! cua_nguoi {
    () => {
        "CASE WHEN NOT $2 THEN d.nguoi_dung_id = $3 WHEN $4::bigint IS NULL THEN true
              WHEN $4 = 0 THEN d.nguoi_dung_id IS NULL AND d.ma_khach LIKE 'may_quan_tri:%' ELSE d.nguoi_dung_id = $4 END"
    };
}

#[derive(Serialize)]
struct Tep {
    don: Option<String>,
    cccd: Option<String>,
    chu_ky: Option<String>,
    truoc: Option<String>,
    sau: Option<String>,
}

#[derive(Serialize)]
struct Don {
    id: i64,
    dia_ban_id: i64,
    ma_khach: String,
    ma: String,
    thon: String,
    ho_ten: String,
    mau: String,
    so_thua: i32,
    ngay_luu: String,
    ky_bu_luc: Option<String>,
    trang_thai: String,
    nguon: String,
    phien_ban: i32,
    gio: String,
    tao_luc: String,
    chuyen: Option<Box<RawValue>>,
    co_chu_ky: bool,
    co_gt: bool,
    tep: Tep,
    chu_ky_cho: bool,
    chu_ky_cho_boi: String,
    chu_ky_cho_luc: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    form: Option<Box<RawValue>>,
    /// Quản trị viên xem danh sách: người đã lưu đơn.
    #[serde(flatten, skip_serializing_if = "Option::is_none")]
    nguoi: Option<NguoiCuaDon>,
}

#[derive(Serialize)]
struct NguoiCuaDon {
    nguoi_dung_id: Option<i64>,
    nguoi_lam: String,
}

/// don_dkdd.ra_don
fn ra_don(r: &PgRow) -> Kq<Don> {
    Ok(Don {
        id: r.try_get("id")?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        ma_khach: r.try_get("ma_khach")?,
        ma: r.try_get("ma")?,
        thon: r.try_get("thon")?,
        ho_ten: r.try_get("ho_ten")?,
        mau: r.try_get("mau")?,
        so_thua: r.try_get("so_thua")?,
        ngay_luu: r.try_get("ngay_luu")?,
        ky_bu_luc: gio_hay_trong(r, "ky_bu_luc")?,
        trang_thai: r.try_get("trang_thai")?,
        nguon: r.try_get("nguon")?,
        phien_ban: r.try_get("phien_ban")?,
        gio: r.try_get("gio")?,
        tao_luc: gio(r, "tao_luc")?,
        chuyen: json(r, "chuyen")?,
        co_chu_ky: r.try_get("co_chu_ky")?,
        co_gt: r.try_get("co_gt")?,
        tep: Tep {
            don: r.try_get("sha_don")?,
            cccd: r.try_get("sha_cccd")?,
            chu_ky: r.try_get("sha_chu_ky")?,
            truoc: r.try_get("sha_truoc")?,
            sau: r.try_get("sha_sau")?,
        },
        chu_ky_cho: r.try_get("chu_ky_cho")?,
        chu_ky_cho_boi: r.try_get("chu_ky_cho_boi")?,
        chu_ky_cho_luc: gio_hay_trong(r, "chu_ky_cho_luc")?,
        form: None,
        nguoi: None,
    })
}

/// Danh sách đơn; quản trị viên xem thì kèm người đã lưu từng đơn (don_dkdd._nguoi_lam, la_don_may).
async fn ra_ds(kn: &mut PgConnection, ai: &Ai, hang: &[PgRow]) -> Kq<Vec<Don>> {
    let mut ds = hang.iter().map(ra_don).collect::<Kq<Vec<_>>>()?;
    if ai.la_admin() {
        let cua = hang
            .iter()
            .map(|r| Ok(r.try_get("nguoi_dung_id")?))
            .collect::<Kq<Vec<Option<i64>>>>()?;
        let mut ids: Vec<i64> = cua.iter().flatten().copied().collect();
        ids.sort_unstable();
        ids.dedup();
        let ten = ten_cac_nguoi(kn, &ids).await?;
        for (d, nguoi_dung_id) in ds.iter_mut().zip(cua) {
            let nguoi_lam = if nguoi_dung_id.is_none() && d.ma_khach.starts_with(MA_KHACH_MAY) {
                TEN_MAY_QUAN_TRI.into()
            } else {
                ten_cua(&ten, nguoi_dung_id)
            };
            d.nguoi = Some(NguoiCuaDon { nguoi_dung_id, nguoi_lam });
        }
    }
    Ok(ds)
}

// ------------------------------------------------------------------------------------------------------------ thửa trên đơn
/// chu_don._gon
fn gon(v: &J) -> Kq<String> {
    Ok(match v {
        J::Trong => String::new(),
        J::Chu(s) => noi_tu(s),
        J::So(s) => chu_so(s)?,
        _ => return Err(Loi::Nhuong("tờ / thửa trên đơn dạng lạ")),
    })
}

/// nhap_don_form.sach: ký tự XML không nhận thành dấu cách.
fn sach(s: &str) -> String {
    let hong = |c: char| matches!(c, '\0'..='\u{8}' | '\u{b}'..='\u{1f}' | '\u{7f}' | '\u{fffe}' | '\u{ffff}');
    s.chars().map(|c| if hong(c) { ' ' } else { c }).collect()
}

/// chu_don.thua_cua rồi _ma_cua: Mã tờ-thửa của từng thửa trên đơn ('' khi thiếu tờ hay số thửa).
fn thua_cua(mau: &str, than_du_lieu: &J, form_dt: &J) -> Kq<Vec<String>> {
    let ds_cua = |v: &J| match v {
        J::Ds(ds) => Ok(ds.clone()),
        v if !v.dung() => Ok(Vec::new()),
        _ => Err(Loi::Nhuong("danh sách thửa của đơn dạng lạ")),
    };
    let (cac, k_to, k_thua) = if than_du_lieu.la_dict() {
        let cac = if mau == "nnN" {
            ds_cua(than_du_lieu.lay("cac_thua"))?
        } else {
            vec![than_du_lieu.clone()]
        };
        (cac, "to", "thua")
    } else {
        let cac = if mau == "nnN" {
            ds_cua(form_dt.lay("parcels"))?
        } else {
            vec![form_dt.lay("parcel").clone()]
        };
        (cac, "sheet", "number")
    };
    let mut ra = Vec::new();
    for t in cac.iter().filter(|t| t.la_dict()) {
        let (to, thua) = (gon(t.lay(k_to))?, gon(t.lay(k_thua))?);
        if !to.is_empty() && !thua.is_empty() {
            ra.push(make_key(&sach(&to), &sach(&thua)));
        } else if !to.is_empty() || !thua.is_empty() {
            ra.push(String::new());
        }
    }
    Ok(ra)
}

/// chu_don.dem_ngoai_ds
async fn dem_ngoai_ds(kn: &mut PgConnection, dia_ban_id: i64, hang: &[PgRow]) -> Kq<Option<usize>> {
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM phan_loai_thua WHERE dia_ban_id = $1)")
        .bind(dia_ban_id)
        .fetch_one(&mut *kn)
        .await?;
    if !co {
        return Ok(None);
    }
    let mut thua = Vec::new();
    for r in hang {
        thua.extend(thua_cua(
            r.try_get("mau")?,
            &J::cot(json(r, "than_du_lieu")?)?,
            &J::cot(json(r, "form_dt")?)?,
        )?);
    }
    let trong: Vec<String> =
        sqlx::query_scalar("SELECT DISTINCT ma_to_thua FROM phan_loai_thua WHERE dia_ban_id = $1 AND ma_to_thua = ANY($2)")
            .bind(dia_ban_id)
            .bind(thua.iter().filter(|t| !t.is_empty()).collect::<Vec<_>>())
            .fetch_all(kn)
            .await?;
    Ok(Some(thua.iter().filter(|t| t.is_empty() || !trong.contains(t)).count()))
}

// ------------------------------------------------------------------------------------------------------------ danh sách theo ngày
#[derive(Serialize)]
struct Ngay {
    ngay: String,
    so: i64,
}

#[derive(Serialize)]
struct Tong {
    don: usize,
    thua: i64,
    thieu_cccd: usize,
    thieu_chu_ky: usize,
    chua_chuyen: usize,
    ngoai_ds: Option<usize>,
}

#[derive(Serialize)]
struct DanhSach {
    hom_nay: String,
    ngay: String,
    cac_ngay: Vec<Ngay>,
    ds: Vec<Don>,
    xem_tat_ca: bool,
    nguoi_lam: Vec<NguoiLam>,
    tong: Tong,
    thon: Vec<String>,
    su_kien_id: i64,
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chon_ngay = tv.chu("ngay")?.filter(|n| !n.is_empty()).map(ngay).transpose()?;
    let nguoi = tv.so("nguoi")?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let (su_kien_id, hom_nay) = su_kien_hom_nay(&mut kn).await?;
    let ngay = chon_ngay.unwrap_or_else(|| hom_nay.clone());
    let mut cac_ngay = sqlx::query(concat!(
        "SELECT to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay, count(*) AS so FROM don_dkdd d WHERE d.dia_ban_id = $1 AND d.trang_thai <> 'huy' AND ",
        cua_nguoi!(),
        " GROUP BY d.ngay_luu"
    ))
    .bind(id)
    .bind(ai.la_admin())
    .bind(ai.nguoi_id)
    .bind(nguoi)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Ngay {
            ngay: r.try_get("ngay")?,
            so: r.try_get("so")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    if cac_ngay.iter().all(|n| n.ngay != hom_nay) {
        cac_ngay.push(Ngay {
            ngay: hom_nay.clone(),
            so: 0,
        });
    }
    cac_ngay.sort_by(|a, b| b.ngay.cmp(&a.ngay));
    let hang = sqlx::query(chon!(
        "NULL::jsonb",
        concat!(
            "d.dia_ban_id = $1 AND ",
            cua_nguoi!(),
            " AND d.ngay_luu = $5::text::date AND d.trang_thai <> 'huy' ORDER BY d.id DESC"
        )
    ))
    .bind(id)
    .bind(ai.la_admin())
    .bind(ai.nguoi_id)
    .bind(nguoi)
    .bind(&ngay)
    .fetch_all(&mut *kn)
    .await?;
    let nguoi_lam = if ai.la_admin() {
        cac_nguoi_lam(&mut kn, id, &ngay).await?
    } else {
        Vec::new()
    };
    let ds = ra_ds(&mut kn, &ai, &hang).await?;
    let dem = |loc: fn(&Don) -> bool| ds.iter().filter(|d| loc(d)).count();
    let tong = Tong {
        don: ds.len(),
        thua: ds.iter().map(|d| i64::from(d.so_thua)).sum(),
        thieu_cccd: dem(|d| !d.co_gt),
        thieu_chu_ky: dem(|d| !d.co_chu_ky),
        chua_chuyen: dem(|d| d.trang_thai == "da_luu" && d.tep.don.as_ref().is_some_and(|s| !s.is_empty())),
        ngoai_ds: dem_ngoai_ds(&mut kn, id, &hang).await?,
    };
    let ra = DanhSach {
        hom_nay,
        ngay,
        cac_ngay,
        ds,
        xem_tat_ca: ai.la_admin(),
        nguoi_lam,
        tong,
        thon: ten_thon(&mut kn, id).await?,
        su_kien_id,
    };
    kn.tra(&ra).await
}

/// Ô Người làm của quản trị viên: mọi người có đơn (chưa hủy) ở địa bàn kèm số đơn của ngày đang xem; đơn máy quản trị đẩy lên là dòng cuối.
async fn cac_nguoi_lam(kn: &mut PgConnection, dia_ban_id: i64, ngay: &str) -> Kq<Vec<NguoiLam>> {
    let mut ds = sqlx::query(
        "SELECT n.id, n.ho_ten, n.email, (SELECT count(*) FROM don_dkdd d WHERE d.dia_ban_id = $1 AND d.ngay_luu = $2::text::date
                                             AND d.trang_thai <> 'huy' AND d.nguoi_dung_id = n.id) AS so
           FROM nguoi_dung n WHERE n.id IN (SELECT nguoi_dung_id FROM don_dkdd WHERE dia_ban_id = $1 AND trang_thai <> 'huy')",
    )
    .bind(dia_ban_id)
    .bind(ngay)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(NguoiLam {
            id: r.try_get("id")?,
            ten: ten_nguoi(r.try_get("ho_ten")?, r.try_get("email")?),
            so: r.try_get("so")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    xep_nguoi_lam(&mut ds);
    let may = sqlx::query(
        "SELECT count(*) AS tong, count(*) FILTER (WHERE ngay_luu = $2::text::date) AS so FROM don_dkdd
          WHERE dia_ban_id = $1 AND trang_thai <> 'huy' AND nguoi_dung_id IS NULL AND ma_khach LIKE 'may_quan_tri:%'",
    )
    .bind(dia_ban_id)
    .bind(ngay)
    .fetch_one(kn)
    .await?;
    if may.try_get::<i64, _>("tong")? > 0 {
        ds.push(NguoiLam {
            id: ID_MAY_QUAN_TRI,
            ten: TEN_MAY_QUAN_TRI.into(),
            so: may.try_get("so")?,
        });
    }
    Ok(ds)
}

#[derive(Serialize)]
struct Ds<T> {
    ds: Vec<T>,
}

pub async fn tim(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chu = noi_tu(vua_dai(tv.chu("tu")?.unwrap_or_default(), 1, 60)?);
    let nguoi = tv.so("nguoi")?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let hang = sqlx::query(chon!(
        "NULL::jsonb",
        concat!(
            "d.dia_ban_id = $1 AND ",
            cua_nguoi!(),
            " AND d.trang_thai <> 'huy' AND (d.ma ILIKE $5 OR d.ho_ten ILIKE $5) ORDER BY d.ngay_luu DESC, d.id DESC LIMIT 100"
        )
    ))
    .bind(id)
    .bind(ai.la_admin())
    .bind(ai.nguoi_id)
    .bind(nguoi)
    .bind(format!("%{chu}%"))
    .fetch_all(&mut *kn)
    .await?;
    let ds = ra_ds(&mut kn, &ai, &hang).await?;
    kn.tra(&Ds { ds }).await
}

/// don_dkdd._don(…, 'xem'): đơn có không, được xem địa bàn không, đơn của mình không.
pub async fn duoc_xem(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<()> {
    const KHONG_CO: &str = "Không có đơn này (có thể đã bị xóa).";
    let Some(r) = sqlx::query("SELECT dia_ban_id, nguoi_dung_id FROM don_dkdd WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co(KHONG_CO));
    };
    kiem_quyen(kn, ai, r.try_get("dia_ban_id")?, false).await?;
    if ai.la_admin() || r.try_get::<Option<i64>, _>("nguoi_dung_id")? == Some(ai.nguoi_id) {
        Ok(())
    } else {
        Err(khong_co(KHONG_CO)) // đơn của người khác: như không có
    }
}

pub async fn mot(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    duoc_xem(&mut kn, &ai, id).await?;
    let Some(r) = sqlx::query(chon!("d.form", "d.id = $1")).bind(id).fetch_optional(&mut *kn).await? else {
        return Err(Loi::Nhuong("đơn vừa bị xóa"));
    };
    let d = Don {
        form: json(&r, "form")?,
        ..ra_don(&r)?
    };
    kn.tra(&d).await
}

pub async fn chua_ky(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Dong {
        id: i64,
        ho_ten: String,
        ma: String,
        thon: String,
        so_thua: i32,
        ngay: String,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ds = sqlx::query(
        "SELECT id, ho_ten, ma, thon, so_thua, to_char(ngay_luu, 'DD/MM/YYYY') AS ngay FROM don_dkdd
          WHERE dia_ban_id = $1 AND ($2 OR nguoi_dung_id = $3) AND trang_thai <> 'huy' AND nguon = 'may_tinh' AND tep_chu_ky_id IS NULL
            AND chu_ky_cho_tep_id IS NULL ORDER BY ngay_luu DESC, id DESC LIMIT 500",
    )
    .bind(id)
    .bind(ai.la_admin())
    .bind(ai.nguoi_id)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Dong {
            id: r.try_get("id")?,
            ho_ten: r.try_get("ho_ten")?,
            ma: r.try_get("ma")?,
            thon: r.try_get("thon")?,
            so_thua: r.try_get("so_thua")?,
            ngay: r.try_get("ngay")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&Ds { ds }).await
}

// ------------------------------------------------------------------------------------------------------------ đơn đang mở
#[derive(Serialize)]
struct AnhGon {
    cat: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    canh_bao: Option<J>,
}

#[derive(Serialize)]
struct AnhGoc {
    sha256: J,
    luc: J,
}

#[derive(Serialize)]
struct The {
    so: J,
    ho_ten: J,
    nguon: J,
}

#[derive(Serialize)]
struct Gon {
    id: i64,
    rev: i32,
    anh: Theo<AnhGon>,
    cccd: The,
}

/// Dict JSON giữ thứ tự.
struct Theo<T>(Vec<(String, T)>);

impl<T: Serialize> Serialize for Theo<T> {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        s.collect_map(self.0.iter().map(|x| (&x.0, &x.1)))
    }
}

macro_rules! chon_mo {
    ($dieu_kien:literal) => {
        concat!(
            "SELECT id, dia_ban_id, nguoi_dung_id, phien_ban, dong_luc IS NOT NULL AS dong, anh, ket_qua FROM don_mo WHERE ",
            $dieu_kien
        )
    };
}

const MO_LA: Loi = Loi::Nhuong("đơn đang mở dạng lạ");

/// `v or {}` rồi dùng như dict: loại khác thì bản Python lỗi.
fn dict_hay_rong(v: &J) -> Kq<&J> {
    if v.la_dict() || !v.dung() { Ok(v) } else { Err(MO_LA) }
}

/// don_mo.gon
fn don_gon(r: &PgRow, goc: &J) -> Kq<Gon> {
    let kq = J::cot(json(r, "ket_qua")?)?;
    let cac = dict_hay_rong(dict_hay_rong(&kq)?.lay("anh"))?;
    let mut anh = Vec::new();
    for (loai, g) in dict_hay_rong(goc)?.dict() {
        if !g.la_dict() {
            return Err(MO_LA);
        }
        let x = dict_hay_rong(cac.lay(loai))?;
        let x = Some(x).filter(|x| x.dung() && x.lay("sha256") == g.lay("sha256"));
        anh.push((
            loai.clone(),
            AnhGon {
                cat: x.is_some_and(|x| x.lay("cat").dung()),
                canh_bao: x.map(|x| x.lay("canh_bao")).filter(|c| c.dung()).cloned(),
            },
        ));
    }
    let c = dict_hay_rong(dict_hay_rong(&kq)?.lay("cccd"))?;
    let lay = |k| if c.co(k) { c.lay(k).clone() } else { J::Chu(String::new()) };
    Ok(Gon {
        id: r.try_get("id")?,
        rev: r.try_get("phien_ban")?,
        anh: Theo(anh),
        cccd: The {
            so: lay("so"),
            ho_ten: lay("ho_ten"),
            nguon: lay("nguon"),
        },
    })
}

pub async fn dang_mo(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct KhongCo {
        id: Option<i64>,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_sua(&mut kn, &ai, id).await?;
    let r = sqlx::query(chon_mo!(
        "dia_ban_id = $1 AND nguoi_dung_id = $2 AND dong_luc IS NULL AND sua_luc > now() - interval '24 hours'
         ORDER BY mo_luc DESC, id DESC LIMIT 1"
    ))
    .bind(id)
    .bind(ai.nguoi_id)
    .fetch_optional(&mut *kn)
    .await?;
    match r {
        None => kn.tra(&KhongCo { id: None }).await,
        Some(r) => {
            let d = don_gon(&r, &J::cot(json(&r, "anh")?)?)?;
            kn.tra(&d).await
        }
    }
}

#[derive(Serialize)]
struct DayDu {
    #[serde(flatten)]
    gon: Gon,
    dia_ban_id: i64,
    dong: bool,
    anh_goc: Theo<AnhGoc>,
}

/// don_mo.day_du
fn day_du(r: &PgRow, goc: &J) -> Kq<DayDu> {
    Ok(DayDu {
        gon: don_gon(r, goc)?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        dong: r.try_get("dong")?,
        anh_goc: Theo(
            goc.dict()
                .iter()
                .map(|(k, v)| {
                    let (sha256, luc) = (v.lay("sha256").clone(), v.lay("luc").clone());
                    (k.clone(), AnhGoc { sha256, luc })
                })
                .collect(),
        ),
    })
}

/// Một đơn đang mở cho tuyến ghi (tuyen_ghi/don_mo.rs), đọc trong giao dịch của tuyến.
pub(crate) const CHON_MO_ID: &str = chon_mo!("id = $1");

/// don_mo.gon / day_du cho tuyến ghi: dòng đọc bằng [`CHON_MO_ID`], `goc` = cột `anh` theo thứ tự khóa của bản Python (ảnh vừa nhận nằm
/// cuối dict nếu loại đó chưa có).
pub(crate) fn json_mo(r: &PgRow, goc: &J, du: bool) -> Kq<Vec<u8>> {
    let than = if du {
        serde_json::to_vec(&day_du(r, goc)?)
    } else {
        serde_json::to_vec(&don_gon(r, goc)?)
    };
    than.map_err(|_| Loi::Nhuong("không viết được JSON"))
}

pub async fn xem_mo(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let r = sqlx::query(chon_mo!("id = $1")).bind(id).fetch_optional(&mut *kn).await?;
    // đơn của người khác: như không có (không lộ có hay không)
    let Some(r) = r.filter(|r| r.try_get("nguoi_dung_id").ok() == Some(ai.nguoi_id)) else {
        return Err(khong_co("Không có đơn đang mở này."));
    };
    let dia_ban_id = r.try_get("dia_ban_id")?;
    kiem_quyen(&mut kn, &ai, dia_ban_id, true).await?;
    let goc = J::cot(json(&r, "anh")?)?;
    kn.tra(&day_du(&r, &goc)?).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn thua_tren_don() {
        let j = |s: &str| J::doc(s).unwrap();
        let than = j(r#"{"to": " 012 ", "thua": 5, "cac_thua": [{"to": "1", "thua": "2.0"}, {"to": "", "thua": "3"}, {}, "x"]}"#);
        assert_eq!(thua_cua("dat_o", &than, &J::Trong).unwrap(), ["12_5"]);
        assert_eq!(thua_cua("nnN", &than, &J::Trong).unwrap(), ["1_2", ""]);
        let dt = j(r#"{"parcel": {"sheet": "7", "number": "8"}, "parcels": null}"#);
        assert_eq!(thua_cua("nn1", &j("[]"), &dt).unwrap(), ["7_8"]);
        assert!(thua_cua("nnN", &J::Trong, &dt).unwrap().is_empty());
        assert!(thua_cua("nnN", &j(r#"{"cac_thua": 5}"#), &dt).is_err());
        assert_eq!(sach("1\u{7f}"), "1 ");
    }
}
