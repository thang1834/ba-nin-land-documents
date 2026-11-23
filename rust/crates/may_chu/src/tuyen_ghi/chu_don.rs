//! Thông tin chủ theo đơn đã lưu (trung_tam/chu_don.py): tự điền khi lưu / hủy đơn (`dien_chu`), bảng Đối chiếu chủ (`bang`, dùng cả ở
//! GET …/nhap-don/doi-chieu-chu) và hai tuyến ghi của bảng (routers/doi_chieu_chu.py). Quy tắc là `loi::ui_core::chu_don` (bản Rust của
//! ui/core/don_chu.py, doi_chieu_chu.py); mọi lần ghi ô Thông tin chủ đi qua [`ghi_quy_chu_sua`] như bản Python.

use std::borrow::Cow;
use std::collections::HashSet;
use std::sync::Arc;

use hyper::StatusCode;
use loi::chu::chu_chuan;
use loi::gia::{Tu, V};
use loi::py::noi_tu;
use loi::ui_core::ban_do as bd;
use loi::ui_core::chu_don as dc;
use loi::ui_core::nhap_don::sach;
use sha2::{Digest, Sha256};
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::quy_chu::{ghi_quy_chu_sua, khoa_thua};
use super::than::Than;
use super::tra_v;
use super::{Ghi, TraLoi};
use crate::csdl::json as cot_json;
use crate::json_py::{J as Jp, chu_so};
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::ban_do::du_lieu::DuLieu;
use crate::tuyen::ban_do::ghi as bdg;
use crate::tuyen::ban_do::json::{self, J};
use crate::xac_thuc::Ai;

const COT: &str = "Thông tin chủ";
const CAU_CHUA_CO_BUOC1: &str = "Địa bàn chưa có danh sách phân loại Bước 1 trên máy chủ trung tâm — chưa có gì để đối chiếu.";
/// doi_chieu_chu.KIEU
pub(crate) const KIEU: [(&str, &str); 4] = [
    ("khac_cach_viet", "Khác cách viết"),
    ("chua_nhau", "Tên này chứa tên kia"),
    ("khac_nguoi", "Khác người"),
    ("nhieu_don", "Nhiều đơn cùng thửa"),
];
const ID_TOI_DA: usize = 5000;
const ID_DAI: usize = 200;

/// Cột của đơn cho quy tắc Thông tin chủ (bảng `don_dkdd`).
macro_rules! cot_don {
    () => {
        "id, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay, ho_ten, ma, thon, mau, form #> '{than,du_lieu}' AS tdl, form -> 'form' AS fdt,
         dien_chu::text AS dc"
    };
}

/// Một đơn: thửa (tờ, số thửa) đã gọn như chu_don.thua_cua.
pub(crate) struct DonChu {
    id: i64,
    ngay: String,
    ho_ten: String,
    ma: String,
    thon: String,
    thua: Vec<(String, String)>,
    dien_chu: Option<J>,
}

/// chu_don._gon
fn gon(v: &Jp) -> Kq<String> {
    Ok(match v {
        Jp::Trong => String::new(),
        Jp::Chu(s) => noi_tu(s),
        Jp::So(s) => chu_so(s)?,
        _ => return Err(Loi::Nhuong("tờ / thửa trên đơn dạng lạ")),
    })
}

fn doc_don(r: &PgRow) -> Kq<DonChu> {
    let mau: String = r.try_get("mau")?;
    let tdl = Jp::cot(cot_json(r, "tdl")?)?;
    let fdt = Jp::cot(cot_json(r, "fdt")?)?;
    let ds_cua = |v: &Jp| match v {
        Jp::Ds(ds) => Ok(ds.clone()),
        v if !v.dung() => Ok(Vec::new()),
        _ => Err(Loi::Nhuong("danh sách thửa của đơn dạng lạ")),
    };
    let (cac, k_to, k_thua) = if tdl.la_dict() {
        (
            if mau == "nnN" {
                ds_cua(tdl.lay("cac_thua"))?
            } else {
                vec![tdl.clone()]
            },
            "to",
            "thua",
        )
    } else {
        let cac = if mau == "nnN" {
            ds_cua(fdt.lay("parcels"))?
        } else {
            vec![fdt.lay("parcel").clone()]
        };
        (cac, "sheet", "number")
    };
    let mut thua = Vec::new();
    for t in cac.iter().filter(|t| t.la_dict()) {
        let (to, so) = (gon(t.lay(k_to))?, gon(t.lay(k_thua))?);
        if !to.is_empty() || !so.is_empty() {
            thua.push((to, so));
        }
    }
    Ok(DonChu {
        id: r.try_get("id")?,
        ngay: r.try_get("ngay")?,
        ho_ten: r.try_get("ho_ten")?,
        ma: r.try_get("ma")?,
        thon: r.try_get("thon")?,
        thua,
        dien_chu: tra_v::cot_j(r, "dc")?,
    })
}

/// chu_don._ma_cua
fn ma_cua(to: &str, thua: &str) -> Kq<String> {
    if to.is_empty() || thua.is_empty() {
        return Ok(String::new());
    }
    bd::ma_to_thua(&V::from(sach(to)), &V::from(sach(thua))).map_err(|_| Loi::Nhuong("mã tờ-thửa"))
}

fn bam(khoa: &str) -> String {
    Sha256::digest(khoa.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

// ------------------------------------------------------------------------------------------------------------ lưu / hủy đơn
pub(super) struct DemChu {
    pub dien: i64,
    pub tra: i64,
    pub lech: i64,
}

/// Một dòng nhật ký quy chủ cần ghi: (mã, TDP, Phiên, Sheet, Cũ, Mới).
type DongGhi = (String, J, J, J, J, J);

fn dong_ghi(dong: &[V]) -> Kq<Vec<DongGhi>> {
    dong.iter()
        .map(|d| {
            let V::Tu(t) = d else {
                return Err(Loi::Nhuong("dòng nhật ký quy chủ"));
            };
            let lay = |k: &str| t.lay(k).map_or(Ok(J::Rong), J::tu_v);
            let ma = t.lay("Mã tờ-thửa").and_then(V::chu).ok_or(Loi::Nhuong("mã thửa"))?.to_string();
            Ok((ma, lay("TDP")?, lay("Phiên")?, lay("Sheet")?, lay("Cũ")?, lay("Mới")?))
        })
        .collect()
}

/// chu_don._ghi
async fn ghi_dong(g: &mut Ghi<'_>, db: i64, dong: Vec<DongGhi>) -> Kq<()> {
    for (ma, tdp, phien, sheet, cu, moi) in dong {
        ghi_quy_chu_sua(
            g,
            db,
            &ma,
            [("TDP", tdp), ("Phiên", phien), ("Sheet", sheet)],
            &[(COT.to_string(), cu)],
            &[(COT.to_string(), moi)],
        )
        .await?;
    }
    Ok(())
}

/// chu_don.dien_chu(phien, ai, don, xoa): đơn `don_id` vừa lưu (đã ghi trong giao dịch) hay vừa hủy.
pub(super) async fn dien_chu(g: &mut Ghi<'_>, db: i64, don_id: i64, xoa: bool) -> Kq<DemChu> {
    let r = sqlx::query(concat!("SELECT ", cot_don!(), " FROM don_dkdd WHERE id = $1"))
        .bind(don_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let d = doc_don(&r)?;
    let mut khong = DemChu { dien: 0, tra: 0, lech: 0 };
    let thua: Vec<String> = if xoa {
        Vec::new()
    } else {
        d.thua
            .iter()
            .map(|(a, b)| ma_cua(a, b))
            .filter(|m| !matches!(m, Ok(s) if s.is_empty()))
            .collect::<Kq<_>>()?
    };
    // cu: {'ten', 'thua': {mã: giá trị trước}} hay None
    let cu = d.dien_chu.clone().filter(|v| !matches!(v, J::Rong));
    let thua_cu: Vec<String> = match &cu {
        None => Vec::new(),
        Some(J::Tu(_)) => match cu.as_ref().and_then(|c| c.lay("thua")) {
            None | Some(J::Rong) => Vec::new(),
            Some(J::Tu(t)) => t.iter().map(|(k, _)| k.to_string()).collect(),
            Some(_) => return Err(Loi::Nhuong("dien_chu.thua dạng lạ")),
        },
        Some(_) => return Err(Loi::Nhuong("dien_chu dạng lạ")),
    };
    if thua.is_empty() && !cu.as_ref().is_some_and(co) {
        return Ok(khong);
    }
    let mut khoa: Vec<&String> = thua.iter().chain(thua_cu.iter()).collect();
    khoa.sort_unstable();
    khoa.dedup();
    for ma in khoa {
        khoa_thua(g, db, ma).await?;
    }
    let dl = bdg::du_lieu_doc(&mut *g.kn, db, "").await?;
    if dl.dot.is_empty() {
        return Ok(khong);
    }
    let ten = if xoa { String::new() } else { d.ho_ten.clone() };
    let (moi_dc, dong, dien, tra, lech) = tinh_dien(&dl, cu.as_ref(), &thua, &thua_cu, &ten)?;
    ghi_dong(g, db, dong).await?;
    // don.dien_chu = tinh['dien_chu']: ORM chỉ ghi khi khác giá trị đã đọc (None ↔ SQL NULL / JSON null coi như nhau)
    let cu_rong = cu.is_none();
    match moi_dc {
        None if cu_rong => {}
        None => {
            sqlx::query("UPDATE don_dkdd SET dien_chu = 'null'::jsonb WHERE id = $1")
                .bind(don_id)
                .execute(&mut *g.kn)
                .await?;
        }
        Some(v) => {
            sqlx::query("UPDATE don_dkdd SET dien_chu = $2::jsonb WHERE id = $1 AND dien_chu IS DISTINCT FROM $2::jsonb")
                .bind(don_id)
                .bind(v)
                .execute(&mut *g.kn)
                .await?;
        }
    }
    khong.dien = dien;
    khong.tra = tra;
    khong.lech = lech;
    Ok(khong)
}

/// `bool(v)` của dict / giá trị JSON.
fn co(v: &J) -> bool {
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

type KetQuaDien = (Option<String>, Vec<DongGhi>, i64, i64, i64);

/// Phần tính đồng bộ của dien_chu: DCH.tinh rồi dem_lech trên giá trị mới.
fn tinh_dien(dl: &DuLieu, cu: Option<&J>, thua: &[String], thua_cu: &[String], ten: &str) -> Kq<KetQuaDien> {
    let gd1 = dl.gd1.con(thua.iter().chain(thua_cu.iter()).map(String::as_str));
    let dot = bdg::dot_tu(dl);
    let cu_tu = match cu.map(J::v) {
        Some(V::Tu(t)) => t,
        _ => Tu::default(),
    };
    let thua_ref: Vec<&str> = thua.iter().map(String::as_str).collect();
    let ten_v = V::from(ten);
    let (kq, dong) = dc::tinh_dien_chu(&gd1, &dot, &cu_tu, &thua_ref, &ten_v)?;
    let dem = |k: &str| match kq.lay(k) {
        Some(V::Ds(d)) => i64::try_from(d.len()).map_err(|_| Loi::Nhuong("số")),
        _ => Err(Loi::Nhuong("kết quả tính chủ")),
    };
    let (dien, tra) = (dem("dien")?, dem("tra")?);
    let moi_dc = match kq.lay("dien_chu") {
        None | Some(V::Rong) => None,
        Some(v) => Some(tra_v::in_ra(v)?),
    };
    // moi = {mã: {**gd1[mã], COT: Mới}}; xem = {m: moi.get(m) or gd1[m] for m in thua if m in gd1}
    let mut xem = Tu::default();
    for m in thua {
        if !dl.gd1.co(m) {
            continue;
        }
        let goc = gd1.lay(m).cloned().unwrap_or(V::Rong);
        let ghi = dong.iter().rev().find_map(|d| match d {
            V::Tu(t) if t.lay("Mã tờ-thửa").and_then(V::chu) == Some(m.as_str()) => t.lay("Mới").cloned(),
            _ => None,
        });
        let v = match (ghi, &goc) {
            (Some(moi), V::Tu(g)) => {
                let mut g = g.clone();
                tra_v::dat(&mut g, COT, moi);
                V::Tu(g)
            }
            (Some(_), _) => return Err(Loi::Nhuong("dòng Bước 1 không phải dict")),
            (None, _) => goc,
        };
        tra_v::dat(&mut xem, m, v);
    }
    let lech = dc::dem_lech(&thua_ref, &ten_v, &xem)?;
    Ok((moi_dc, dong_ghi(&dong)?, dien, tra, lech))
}

// ------------------------------------------------------------------------------------------------------------ bảng Đối chiếu chủ
/// chu_don.bang → (dòng lệch dạng J, số dòng Giữ nguyên bị ẩn, dữ liệu ghép).
pub(crate) async fn bang(kn: &mut PgConnection, db: i64, ai: &Ai) -> Kq<(Vec<J>, i64, Arc<DuLieu>)> {
    bang_cua(kn, db, ai.la_admin(), ai.nguoi_id).await
}

async fn bang_cua(kn: &mut PgConnection, db: i64, admin: bool, nguoi_id: i64) -> Kq<(Vec<J>, i64, Arc<DuLieu>)> {
    let dl = bdg::du_lieu_doc(&mut *kn, db, "").await?;
    if dl.dot.is_empty() {
        return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "chua_co_buoc_1", CAU_CHUA_CO_BUOC1, None));
    }
    let hang = sqlx::query(concat!(
        "SELECT ",
        cot_don!(),
        " FROM don_dkdd WHERE dia_ban_id = $1 AND trang_thai <> 'huy' AND ($2 OR nguoi_dung_id = $3) ORDER BY id"
    ))
    .bind(db)
    .bind(admin)
    .bind(nguoi_id)
    .fetch_all(&mut *kn)
    .await?;
    let don = hang.iter().map(doc_don).collect::<Kq<Vec<_>>>()?;
    let da_giu: HashSet<String> = sqlx::query_scalar("SELECT bam FROM doi_chieu_giu WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *kn)
        .await?
        .into_iter()
        .collect();
    let (dong, an) = lap_bang(&don, &dl, &da_giu)?;
    Ok((dong, an, dl))
}

fn lap_bang(don: &[DonChu], dl: &DuLieu, da_giu: &HashSet<String>) -> Kq<(Vec<J>, i64)> {
    let mut ma_can = Vec::new();
    let don_ds: Vec<V> = don
        .iter()
        .map(|d| {
            let mut r = Tu::default();
            r.dat("id", d.id.to_string());
            r.dat("ho_ten", d.ho_ten.as_str());
            let thua = d
                .thua
                .iter()
                .map(|(a, b)| {
                    ma_can.push(ma_cua(a, b));
                    let mut t = Tu::default();
                    t.dat("to", a.as_str());
                    t.dat("thua", b.as_str());
                    V::Tu(t)
                })
                .collect::<Vec<_>>();
            r.dat("thua", thua);
            r.dat("ma", d.ma.as_str());
            r.dat("thon", d.thon.as_str());
            V::Ds(vec![V::from(d.ngay.as_str()), V::Tu(r)])
        })
        .collect();
    let ma_can = ma_can.into_iter().collect::<Kq<Vec<_>>>()?;
    let gd1 = dl.gd1.con(ma_can.iter().map(String::as_str));
    let mc = |a: &str, b: &str| -> loi::Kq<String> { ma_cua(a, b).map_err(|_| loi::Loi::KhongChac("mã tờ-thửa")) };
    // lượt một không có Giữ nguyên: mọi dòng ứng viên → khóa của các dòng đã giữ (bảng chỉ giữ băm của khóa)
    let (tat_ca, _) = dc::lap_bang(&don_ds, &gd1, &mc, &Tu::default())?;
    let mut giu = Tu::default();
    for d in &tat_ca {
        let V::Tu(t) = d else { continue };
        let chu = |k: &str| t.lay(k).and_then(V::chu).unwrap_or_default();
        let k = dc::khoa_giu(chu("ma_thua"), chu("ten_don"), chu("chu_hien"));
        if da_giu.contains(&bam(&k)) {
            giu.0.push((Cow::Owned(k), V::Dung(true)));
        }
    }
    let (dong, an) = if giu.0.is_empty() {
        (tat_ca, 0)
    } else {
        dc::lap_bang(&don_ds, &gd1, &mc, &giu)?
    };
    Ok((dong.iter().map(J::tu_v).collect::<Kq<_>>()?, an))
}

/// GET …/nhap-don/doi-chieu-chu: {dong, dem, da_giu, kieu}.
pub(crate) fn ra_bang(dong: &[J], an: i64) -> Kq<Vec<u8>> {
    let mut dem = Tu::default();
    for (k, _) in KIEU {
        let n = dong.iter().filter(|d| d.lay("kieu").and_then(J::chu) == Some(k)).count();
        dem.dat(k, i64::try_from(n).map_err(|_| Loi::Nhuong("số"))?);
    }
    let mut kieu = Tu::default();
    for (k, n) in KIEU {
        kieu.dat(k, n);
    }
    let mut t = Tu::default();
    t.dat("dong", V::Ds(dong.iter().map(J::v).collect()));
    t.dat("dem", V::Tu(dem));
    t.dat("da_giu", an);
    t.dat("kieu", V::Tu(kieu));
    json::in_ra(&V::Tu(t))
}

/// Thân CacDong: ids list[str ≤ 200], 1–5000 phần tử.
fn doc_ids(t: &mut Than) -> Vec<String> {
    let ids = t.ds_chu("ids");
    let ids = t.bat_buoc("ids", ids);
    if ids.is_empty() || ids.len() > ID_TOI_DA {
        t.sai("ids");
    }
    ids
}

/// Dòng của bảng có id trong ids.
fn chon<'a>(dong: &'a [J], ids: &[String]) -> Vec<&'a J> {
    let co: HashSet<&str> = ids.iter().map(String::as_str).collect();
    dong.iter()
        .filter(|d| d.lay("id").and_then(J::chu).is_some_and(|i| co.contains(i)))
        .collect()
}

fn so_bo_qua(ids: &[String], chon: usize) -> Kq<i64> {
    let khac = ids.iter().collect::<HashSet<_>>().len();
    let so = |n: usize| i64::try_from(n).map_err(|_| Loi::Nhuong("số"));
    Ok(so(khac)? - so(chon)?)
}

async fn dau(g: &mut Ghi<'_>) -> Kq<(i64, super::Lap, Vec<String>)> {
    let db = g.id()?;
    let lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ids = doc_ids(&mut t);
    if ids.iter().any(|i| i.chars().count() > ID_DAI) {
        return Err(Loi::Nhuong("id dòng quá dài: lỗi lồng của pydantic"));
    }
    t.xong()?;
    g.dia_ban(db, true).await?;
    Ok((db, lap, ids))
}

/// POST …/doi-chieu-chu/dung-ten-don — {ids} → {so_thua, bo_qua}.
pub async fn dung_ten_don(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (db, mut lap, ids) = dau(g).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ai = (g.ai.la_admin(), g.ai.nguoi_id);
    let (dong, _, _) = bang_cua(&mut *g.kn, db, ai.0, ai.1).await?;
    let mut ten_thua: Vec<(String, Vec<String>)> = Vec::new();
    for d in chon(&dong, &ids) {
        let ma = d.lay("ma_thua").and_then(J::chu).unwrap_or_default().to_string();
        let ten = chu_chuan(d.lay("ten_don").and_then(J::chu).unwrap_or_default());
        match ten_thua.iter_mut().find(|x| x.0 == ma) {
            Some(x) if !x.1.contains(&ten) => x.1.push(ten),
            Some(_) => {}
            None => ten_thua.push((ma, vec![ten])),
        }
    }
    let mut trung: Vec<&str> = ten_thua.iter().filter(|x| x.1.len() > 1).map(|x| x.0.as_str()).collect();
    trung.sort_unstable();
    if !trung.is_empty() {
        let cau = format!(
            "Thửa {} có nhiều đơn khác tên đang được chọn cùng lúc — chọn một tên cho mỗi thửa.",
            trung.iter().take(5).copied().collect::<Vec<_>>().join(", ")
        );
        return tra_v::loi(StatusCode::UNPROCESSABLE_ENTITY, "nhieu_ten", &cau, Vec::new());
    }
    let mut khoa: Vec<String> = ten_thua.into_iter().map(|x| x.0).collect();
    khoa.sort_unstable();
    for ma in &khoa {
        khoa_thua(g, db, ma).await?;
    }
    let (dong, _, dl) = bang_cua(&mut *g.kn, db, ai.0, ai.1).await?;
    let chon_lai = chon(&dong, &ids);
    let ghi = {
        let dot = bdg::dot_tu(&dl);
        let ds: Vec<V> = chon_lai.iter().map(|d| d.v()).collect();
        dong_ghi(&dc::dong_ghi(&dot, &ds)?)?
    };
    let (so_thua, bo_qua) = (
        i64::try_from(ghi.len()).map_err(|_| Loi::Nhuong("số"))?,
        so_bo_qua(&ids, chon_lai.len())?,
    );
    ghi_dong(g, db, ghi).await?;
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("so_thua", so_thua);
        t.dat("bo_qua", bo_qua);
        V::Tu(t)
    })?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}

/// POST …/doi-chieu-chu/giu-nguyen — {ids} → {so_dong, bo_qua}.
pub async fn giu_nguyen(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (db, mut lap, ids) = dau(g).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ai = (g.ai.la_admin(), g.ai.nguoi_id);
    let (dong, _, _) = bang_cua(&mut *g.kn, db, ai.0, ai.1).await?;
    let chon = chon(&dong, &ids);
    let bo_qua = so_bo_qua(&ids, chon.len())?;
    // {bam: mã} giữ thứ tự lần đầu gặp, giá trị của lần sau
    let mut cac: Vec<(String, String)> = Vec::new();
    let mut thua: Vec<String> = Vec::new();
    for d in &chon {
        let lay = |k: &str| d.lay(k).and_then(J::chu).unwrap_or_default();
        let b = bam(&dc::khoa_giu(lay("ma_thua"), lay("ten_don"), lay("chu_hien")));
        match cac.iter_mut().find(|x| x.0 == b) {
            Some(x) => x.1 = lay("ma_thua").to_string(),
            None => cac.push((b, lay("ma_thua").to_string())),
        }
        thua.push(lay("ma_thua").to_string());
    }
    let mut n: i64 = 0;
    for (b, ma) in &cac {
        let id: Option<i64> = sqlx::query_scalar(
            "INSERT INTO doi_chieu_giu (dia_ban_id, bam, ma_to_thua, nguoi_dung_id) VALUES ($1, $2, $3, $4)
             ON CONFLICT (dia_ban_id, bam) DO NOTHING RETURNING id",
        )
        .bind(db)
        .bind(b)
        .bind(ma)
        .bind(ai.1)
        .fetch_optional(&mut *g.kn)
        .await?;
        n += i64::from(id.is_some());
    }
    if n > 0 {
        thua.sort_unstable();
        thua.dedup();
        thua.truncate(50);
        let sau = tra_v::in_ra(&{
            let mut t = Tu::default();
            t.dat("so_dong", n);
            t.dat("thua", thua);
            V::Tu(t)
        })?;
        g.nhat_ky_v("giu_nguyen", "doi_chieu_chu", None, None, Some(sau), Some(db)).await?;
    }
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("so_dong", n);
        t.dat("bo_qua", bo_qua);
        V::Tu(t)
    })?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}
