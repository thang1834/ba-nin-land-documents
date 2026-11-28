//! routers/so_theo_doi.py phần đọc, theo trung_tam/theo_doi.py, theo_doi_thon.py và ui/core/tracker_io.py.

use std::cmp::Ordering;
use std::collections::HashMap;

use loi::chu::{khong_dau, nfc};
use loi::ma::khoa_ma_ho_so;
use loi::py::{casefold, cat};
use loi::thon::{self, Nhom, ThonCu};
use loi::to::{KhoaSap, chuan_to, khoa_sap};
use serde::Serialize;
use serde::ser::SerializeMap;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Postgres, QueryBuilder, Row};

use super::YeuCau;
use super::chung::{Cap, su_kien_hom_nay, tra, vua_dai};
use crate::bang_py::{SO_AN_SAN, SO_CHUA_GAN, SO_COT, SO_COT_KIEM_TRA, SO_COT_MO, SO_COT_VANG, SO_LOC_NOP, SO_LUA_CHON, SO_TAB};
use crate::csdl::json;
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::xac_thuc::{Ai, dia_ban_duoc_xem, kiem_quyen};

const STT: &str = "STT";
/// 2_gcn_tracker.CHECK_COLUMN
const KIEM_TRA: &str = "Kiểm tra";
/// theo_doi_thon.COT_TO, COT_TO3
const COT_TO: &str = "Số tờ bản đồ";
const COT_TO3: &str = "Số tờ bản đồ (3 cấp)";

// ------------------------------------------------------------------------------------------------------------ một dòng
/// tracker_io._s của một ô.
fn o(v: &J) -> Kq<String> {
    v.chu_hay_rong().map(nfc)
}

/// tracker_io.check_rules; `lay`: giá trị một cột.
fn kiem_tra(lay: impl Fn(&str) -> Kq<String>) -> Kq<&'static str> {
    if lay("Tình trạng cấp GCN")? == "Chưa cấp" && lay("Đã thu GCN")? != "Không áp dụng" {
        return Ok("Chưa cấp GCN → Đã thu GCN phải là Không áp dụng");
    }
    if lay("Tình trạng giấy")? == "Báo mất" && lay("Lý do chưa thu")?.is_empty() {
        return Ok("Báo mất: ghi lý do chưa thu, không đánh Không áp dụng");
    }
    if lay("Xác minh chủ")? == "Đã xác minh" && lay("Chủ sử dụng xác minh")?.is_empty() {
        return Ok("Đã xác minh nhưng trống chủ sử dụng");
    }
    Ok("")
}

struct Dong {
    id: i64,
    tab: String,
    phien_ban: i32,
    thu_tu: i32,
    gia_tri: J,
    kiem_tra: &'static str,
    mo: Option<Mo>,
}

#[derive(Serialize)]
struct Mo {
    ma: String,
    phien: String,
    co: bool,
}

/// theo_doi.ra_dong rồi gan_mo.
impl Serialize for Dong {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let mut m = s.serialize_map(None)?;
        for c in SO_COT.iter().filter(|c| **c != STT && **c != KIEM_TRA) {
            if self.gia_tri.co(c) {
                m.serialize_entry(c, self.gia_tri.lay(c))?;
            } else {
                m.serialize_entry(c, "")?;
            }
        }
        m.serialize_entry(STT, &(i64::from(self.thu_tu) + 1).to_string())?;
        m.serialize_entry(KIEM_TRA, self.kiem_tra)?;
        m.serialize_entry("id", &self.id)?;
        m.serialize_entry("tab", &self.tab)?;
        m.serialize_entry("phien_ban", &self.phien_ban)?;
        m.serialize_entry("_mo", &self.mo)?;
        m.end()
    }
}

const COT_DONG: &str = "SELECT id, tab, phien_ban, thu_tu, gia_tri FROM theo_doi_thua WHERE ";

fn ra_dong(r: &PgRow) -> Kq<Dong> {
    let gia_tri = J::cot(json(r, "gia_tri")?)?;
    gia_tri.dict_hay_trong()?;
    let kiem_tra = kiem_tra(|c| o(gia_tri.lay(c)))?;
    Ok(Dong {
        id: r.try_get("id")?,
        tab: r.try_get("tab")?,
        phien_ban: r.try_get("phien_ban")?,
        thu_tu: r.try_get("thu_tu")?,
        gia_tri,
        kiem_tra,
        mo: None,
    })
}

// ------------------------------------------------------------------------------------------------------------ hồ sơ của dòng
/// Hồ sơ của địa bàn theo khóa mã: [(mã phiên, id hồ sơ)] xếp theo tên phiên (theo_doi.ho_so_dia_ban).
type HoSoTheoMa = HashMap<String, Vec<(String, i64)>>;
/// Khóa mã trong sổ → [(mã phiên, mã hồ sơ)] (theo_doi.ho_so_theo_c).
type HoSoTheoC = HashMap<String, Vec<(String, String)>>;

/// tracker_io.ma_mo_ho_so rồi _s: (mã, phiên).
fn ma_mo(gia_tri: &J) -> Kq<Option<(String, String)>> {
    for cap in SO_COT_MO.chunks(2) {
        let &[cot_ma, cot_phien] = cap else { continue };
        let ma = cat(gia_tri.lay(cot_ma).chu_hay_rong()?);
        if !ma.is_empty() {
            return Ok(Some((nfc(ma), nfc(gia_tri.lay(cot_phien).chu_hay_rong()?))));
        }
    }
    Ok(None)
}

fn theo_ten(a: &str, b: &str) -> Ordering {
    (casefold(a), a).cmp(&(casefold(b), b))
}

async fn ho_so_dia_ban(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<HoSoTheoMa> {
    let mut ra = HoSoTheoMa::new();
    for r in
        sqlx::query("SELECT h.id, h.ma, p.ma AS ma_phien FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id WHERE p.dia_ban_id = $1")
            .bind(dia_ban_id)
            .fetch_all(kn)
            .await?
    {
        ra.entry(khoa_ma_ho_so(r.try_get("ma")?))
            .or_default()
            .push((r.try_get("ma_phien")?, r.try_get("id")?));
    }
    for ds in ra.values_mut() {
        ds.sort_by(|a, b| theo_ten(&a.0, &b.0));
    }
    Ok(ra)
}

/// Dòng mà không hồ sơ nào mang đúng mã trong sổ (thửa phụ của đơn nhiều thửa): dòng rà soát của địa bàn có ô C = mã ấy.
async fn ho_so_theo_c(kn: &mut PgConnection, dia_ban_id: i64, theo_ma: &HoSoTheoMa, cac: &[Option<(String, String)>]) -> Kq<HoSoTheoC> {
    let mut thieu: Vec<String> = cac
        .iter()
        .flatten()
        .filter(|m| !theo_ma.contains_key(&khoa_ma_ho_so(&m.0)))
        .map(|m| m.0.to_uppercase())
        .collect();
    thieu.sort();
    thieu.dedup();
    let mut ra = HoSoTheoC::new();
    if thieu.is_empty() {
        return Ok(ra);
    }
    for r in sqlx::query(
        "SELECT d.gia_tri ->> 'C' AS c, d.ma_ho_so, p.ma AS ma_phien FROM ra_soat_dong d JOIN phien_ocr p ON p.id = d.phien_ocr_id
          WHERE p.dia_ban_id = $1 AND upper(trim(d.gia_tri ->> 'C')) = ANY($2)",
    )
    .bind(dia_ban_id)
    .bind(thieu)
    .fetch_all(kn)
    .await?
    {
        let c: String = r.try_get("c")?;
        let cap = (r.try_get("ma_phien")?, r.try_get("ma_ho_so")?);
        let ds = ra.entry(khoa_ma_ho_so(&nfc(&c))).or_default();
        if !ds.contains(&cap) {
            ds.push(cap);
        }
    }
    for ds in ra.values_mut() {
        ds.sort_by(|a, b| theo_ten(&a.0, &b.0).then_with(|| a.1.cmp(&b.1)));
    }
    Ok(ra)
}

/// theo_doi.tim_ho_so → (mã, phiên, id hồ sơ).
fn tim_ho_so(theo_ma: &HoSoTheoMa, theo_c: &HoSoTheoC, ma: &str, phien: &str) -> (String, String, Option<i64>) {
    let khong = (ma.to_string(), phien.to_string(), None);
    if ma.contains(['/', '\\', ':']) {
        return khong;
    }
    let la_phien = |p: &str| casefold(p) == casefold(phien);
    let rong = Vec::new();
    let ds = theo_ma.get(&khoa_ma_ho_so(ma)).unwrap_or(&rong);
    if let Some((p, id)) = ds.iter().find(|x| la_phien(&x.0)).or(ds.first()) {
        return (ma.to_string(), p.clone(), Some(*id));
    }
    let mut co = Vec::new();
    for (p, hs) in theo_c.get(&khoa_ma_ho_so(ma)).into_iter().flatten() {
        for (p2, id) in theo_ma.get(&khoa_ma_ho_so(hs)).into_iter().flatten() {
            if p2 == p {
                co.push((p, hs, *id));
            }
        }
    }
    match co.iter().find(|x| la_phien(x.0)).or(co.first()) {
        Some((p, hs, id)) => ((*hs).clone(), (*p).clone(), Some(*id)),
        None => khong,
    }
}

/// theo_doi.gan_mo
async fn gan_mo(kn: &mut PgConnection, dia_ban_id: i64, dong: &mut [Dong]) -> Kq<()> {
    let cac = dong.iter().map(|d| ma_mo(&d.gia_tri)).collect::<Kq<Vec<_>>>()?;
    if cac.iter().all(Option::is_none) {
        return Ok(());
    }
    let theo_ma = ho_so_dia_ban(kn, dia_ban_id).await?;
    let theo_c = if theo_ma.is_empty() {
        HoSoTheoC::new()
    } else {
        ho_so_theo_c(kn, dia_ban_id, &theo_ma, &cac).await?
    };
    for (d, m) in dong.iter_mut().zip(&cac) {
        d.mo = m.as_ref().map(|(ma, phien)| {
            let (ma, phien, id) = tim_ho_so(&theo_ma, &theo_c, ma, phien);
            Mo {
                ma,
                phien,
                co: id.is_some(),
            }
        });
    }
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ xem theo thôn
#[derive(Serialize)]
struct NhomThon {
    ten: String,
    tong: i64,
    gcn: i64,
    don: i64,
    thieu: i64,
}

/// theo_doi_thon.PhanThon
struct PhanThon {
    to_thon: Nhom,
    thon_cu: ThonCu,
    cua: HashMap<String, Vec<String>>,
    noi: Nhom,
    nho: HashMap<(String, String), Vec<String>>,
}

/// Số tờ trong thon.json: chữ hay số.
fn cac_to(v: &J) -> Kq<Vec<String>> {
    let ds: &[J] = match v {
        J::Ds(ds) => ds,
        v if !v.dung() => &[],
        _ => return Err(Loi::Nhuong("tờ của thôn dạng lạ")),
    };
    let mut ra = Vec::new();
    for x in ds {
        let t = match x {
            J::Trong => String::new(),
            J::Chu(s) => chuan_to(s),
            J::So(s) => chuan_to(&chu_so(s)?),
            _ => return Err(Loi::Nhuong("tờ của thôn dạng lạ")),
        };
        if !t.is_empty() {
            ra.push(t);
        }
    }
    Ok(ra)
}

impl PhanThon {
    async fn doc(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Self> {
        let (mut to_thon, mut thon_cu) = (Nhom::new(), ThonCu::new());
        for r in sqlx::query("SELECT ten, to_ban_do, thon_cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
            .bind(dia_ban_id)
            .fetch_all(kn)
            .await?
        {
            let ten: String = r.try_get("ten")?;
            let mut to: Vec<String> = Vec::new();
            for t in cac_to(&J::cot(json(&r, "to_ban_do")?)?)? {
                if !to.contains(&t) {
                    to.push(t);
                }
            }
            if !to.is_empty() {
                to_thon.push((ten.clone(), to));
            }
            let cu = cac_thon_cu(&J::cot(json(&r, "thon_cu")?)?)?;
            if !cu.is_empty() {
                thon_cu.push((ten, cu));
            }
        }
        let co_to: Vec<String> = to_thon.iter().map(|x| x.0.clone()).collect();
        Ok(Self {
            cua: thon::thon_theo_to(&to_thon).into_iter().collect(),
            noi: thon::thon_cu_theo_thon_moi(&co_to, &thon_cu),
            to_thon,
            thon_cu,
            nho: HashMap::new(),
        })
    }

    fn co(&self, theo_cu: bool) -> bool {
        if theo_cu { !self.noi.is_empty() } else { !self.to_thon.is_empty() }
    }

    /// Tên các nhóm theo thứ tự (thôn: thứ tự bảng thon; thôn cũ: theo thôn mới rồi thứ tự khai).
    fn ten_nhom(&self, theo_cu: bool) -> Vec<String> {
        if !theo_cu {
            return self.to_thon.iter().map(|x| x.0.clone()).collect();
        }
        let mut ra: Vec<String> = Vec::new();
        for (th, _) in &self.to_thon {
            for (c, _) in self.thon_cu.iter().filter(|x| x.0 == *th).flat_map(|x| &x.1) {
                if !ra.contains(c) {
                    ra.push(c.clone());
                }
            }
        }
        ra
    }

    /// Các nhóm của một thửa.
    fn nhom(&mut self, to: &str, to3: &str, theo_cu: bool) -> Kq<&[String]> {
        let k = (to.to_string(), to3.to_string());
        if !self.nho.contains_key(&k) {
            let cac = self.cua.get(&chuan_to(to)).cloned().unwrap_or_default();
            let nhom = thon::thon_cua_thua(&cac, &chuan_to(to3), &self.thon_cu, &self.noi, theo_cu)?;
            let mut ten: Vec<String> = nhom.into_iter().map(|x| x.0).collect();
            if ten.is_empty() {
                ten.push(chua_gan(theo_cu).into());
            }
            self.nho.insert(k.clone(), ten);
        }
        Ok(self.nho.get(&k).map(Vec::as_slice).unwrap_or_default())
    }

    /// Số thửa / đã nộp GCN / đã nộp đơn / còn thiếu của từng nhóm trên cả sheet.
    async fn tong_hop(&mut self, kn: &mut PgConnection, dia_ban_id: i64, tab: &str, theo_cu: bool) -> Kq<Vec<NhomThon>> {
        let moi = |ten: String| NhomThon {
            ten,
            tong: 0,
            gcn: 0,
            don: 0,
            thieu: 0,
        };
        let mut ds: Vec<NhomThon> = self.ten_nhom(theo_cu).into_iter().map(moi).collect();
        for r in sqlx::query(
            "SELECT coalesce(gia_tri ->> $3, '') AS to2, coalesce(gia_tri ->> $4, '') AS to3, count(*) AS n, count(*) FILTER (WHERE da_nop_gcn) AS gcn,
                    count(*) FILTER (WHERE da_nop_don) AS don, count(*) FILTER (WHERE NOT da_nop_gcn AND NOT da_nop_don) AS thieu
               FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2 GROUP BY 1, 2",
        )
        .bind(dia_ban_id)
        .bind(tab)
        .bind(COT_TO)
        .bind(COT_TO3)
        .fetch_all(kn)
        .await?
        {
            for ten in self.nhom(r.try_get("to2")?, r.try_get("to3")?, theo_cu)? {
                let i = ds.iter().position(|x| x.ten == *ten).unwrap_or_else(|| {
                    ds.push(moi(ten.clone()));
                    ds.len() - 1
                });
                ds[i].tong += r.try_get::<i64, _>("n")?;
                ds[i].gcn += r.try_get::<i64, _>("gcn")?;
                ds[i].don += r.try_get::<i64, _>("don")?;
                ds[i].thieu += r.try_get::<i64, _>("thieu")?;
            }
        }
        let cuoi = chua_gan(theo_cu);
        ds.sort_by_key(|x| x.ten == cuoi); // nhóm chưa gán cuối cùng
        Ok(ds)
    }
}

fn chua_gan(theo_cu: bool) -> &'static str {
    tra(SO_CHUA_GAN, if theo_cu { "thon_cu" } else { "thon" }).unwrap_or_default()
}

/// Cột thon.thon_cu (mo_hinh.ThonCuGiuThuTu) → [(thôn cũ, [tờ])].
fn cac_thon_cu(v: &J) -> Kq<Nhom> {
    let mut ra = Nhom::new();
    let mut dat = |ten: String, to: Vec<String>| match ra.iter_mut().find(|x| x.0 == ten) {
        Some(x) => x.1 = to,
        None => ra.push((ten, to)),
    };
    match v {
        J::Trong => {}
        J::Dict(ds) => {
            for (k, to) in ds {
                dat(k.clone(), cac_to(to)?);
            }
        }
        J::Ds(ds) => {
            for x in ds {
                let ten = x.lay("ten").chu().ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?;
                dat(ten.into(), cac_to(x.lay("to"))?);
            }
        }
        _ => return Err(Loi::Nhuong("thôn cũ dạng lạ")),
    }
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ danh sách
#[derive(Serialize)]
struct Tab {
    ten: &'static str,
    nhan: &'static str,
    tong: i64,
}

#[derive(Serialize)]
struct Ra {
    cot: &'static [&'static str],
    cot_vang: &'static [&'static str],
    lua_chon: Cap<'static, &'static [&'static str]>,
    an_san: &'static [&'static str],
    loc: &'static [&'static str],
    cot_mo: &'static [&'static str],
    cac_tab: Vec<Tab>,
    su_kien_id: i64,
    sap: String,
    giam: bool,
    theo: String,
    thon: String,
    nhom_thon: Option<Vec<NhomThon>>,
    co_thon: bool,
    co_thon_cu: bool,
    google_sheet: bool,
    duoc_sua: bool,
    tab: String,
    tong: usize,
    dong: Vec<Dong>,
}

/// Ô lọc Đã nộp / Chưa nộp.
fn loc_nop(v: &str) -> Kq<Option<bool>> {
    match SO_LOC_NOP.iter().position(|x| *x == v) {
        _ if v.is_empty() => Ok(None),
        Some(0) => Ok(None),
        Some(i) => Ok(Some(i == 1)),
        None => Err(Loi::Nhuong("ô lọc lạ")),
    }
}

/// Điều kiện đọc một sheet (trung_tam/theo_doi.doc).
struct Doc {
    dia_ban_id: i64,
    tab: String,
    tim: String,
    gcn: Option<bool>,
    don: Option<bool>,
    hoac: bool,
    sap: String,
    giam: bool,
    canh_bao: bool,
    bo_qua: usize,
    gioi_han: usize,
}

impl Doc {
    fn dieu_kien(&self, cau: &mut QueryBuilder<Postgres>) {
        cau.push(" WHERE dia_ban_id = ")
            .push_bind(self.dia_ban_id)
            .push(" AND tab = ")
            .push_bind(self.tab.clone());
        if !self.tim.is_empty() {
            cau.push(" AND strpos(khoa_tim, ").push_bind(self.tim.clone()).push(") > 0");
        }
        let la = |v: bool| if v { " IS true" } else { " IS false" };
        match (self.gcn, self.don) {
            (Some(a), Some(b)) if self.hoac => {
                cau.push(" AND (da_nop_gcn")
                    .push(la(a))
                    .push(" OR da_nop_don")
                    .push(la(b))
                    .push(")");
            }
            (a, b) => {
                for (cot, v) in [(" AND da_nop_gcn", a), (" AND da_nop_don", b)] {
                    if let Some(v) = v {
                        cau.push(cot).push(la(v));
                    }
                }
            }
        }
    }

    /// Thứ tự như trong sổ, lọc và cắt trang ngay trong CSDL.
    async fn thuong(&self, kn: &mut PgConnection) -> Kq<(usize, Vec<Dong>)> {
        let mut dem = QueryBuilder::new("SELECT count(*) FROM theo_doi_thua");
        self.dieu_kien(&mut dem);
        let tong: i64 = dem.build_query_scalar().fetch_one(&mut *kn).await?;
        let mut cau = QueryBuilder::new("SELECT id, tab, phien_ban, thu_tu, gia_tri FROM theo_doi_thua");
        self.dieu_kien(&mut cau);
        cau.push(" ORDER BY thu_tu, id OFFSET ")
            .push_bind(so_lon(self.bo_qua)?)
            .push(" LIMIT ")
            .push_bind(so_lon(self.gioi_han)?);
        let ds = cau.build().fetch_all(kn).await?.iter().map(ra_dong).collect::<Kq<Vec<_>>>()?;
        Ok((usize::try_from(tong).map_err(|_| Loi::Nhuong("tổng âm"))?, ds))
    }

    /// theo_doi._doc_sap: sắp / chỉ dòng có cảnh báo / lọc thôn trên mọi dòng khớp, rồi mới đọc đủ cột của trang.
    async fn sap(&self, kn: &mut PgConnection, mut thon: Option<(&mut PhanThon, bool, &str)>) -> Kq<(usize, Vec<Dong>)> {
        let can_kiem = self.canh_bao || self.sap == KIEM_TRA;
        let mut lay: Vec<&str> = if can_kiem { SO_COT_KIEM_TRA.to_vec() } else { Vec::new() };
        let theo_cot = !self.sap.is_empty() && self.sap != STT && self.sap != KIEM_TRA;
        for c in theo_cot
            .then_some(self.sap.as_str())
            .into_iter()
            .chain(thon.iter().flat_map(|_| [COT_TO, COT_TO3]))
        {
            if !lay.contains(&c) {
                lay.push(c);
            }
        }
        let mut cau = QueryBuilder::new("SELECT id, thu_tu, ARRAY[");
        for (i, c) in lay.iter().enumerate() {
            cau.push(if i > 0 { ", gia_tri ->> " } else { "gia_tri ->> " })
                .push_bind((*c).to_string());
        }
        cau.push("]::text[] AS o FROM theo_doi_thua");
        self.dieu_kien(&mut cau);
        cau.push(" ORDER BY thu_tu, id");
        let cot = |ten: &str| lay.iter().position(|c| *c == ten);
        let mut ds: Vec<(Option<KhoaSap>, i64)> = Vec::new();
        for r in cau.build().fetch_all(&mut *kn).await? {
            let o: Vec<Option<String>> = r.try_get("o")?;
            let gia = |ten: &str| cot(ten).and_then(|i| o.get(i)).and_then(Option::as_deref).unwrap_or_default();
            let kt = if can_kiem { kiem_tra(|c| Ok(nfc(gia(c))))? } else { "" };
            if self.canh_bao && kt.is_empty() {
                continue;
            }
            if let Some((pt, theo_cu, ten)) = &mut thon
                && !pt.nhom(gia(COT_TO), gia(COT_TO3), *theo_cu)?.iter().any(|t| t == ten)
            {
                continue;
            }
            let khoa = match self.sap.as_str() {
                "" => None,
                STT => khoa_sap(&(i64::from(r.try_get::<i32, _>("thu_tu")?) + 1).to_string())?,
                KIEM_TRA => khoa_sap(kt)?,
                c => khoa_sap(gia(c))?,
            };
            ds.push((khoa, r.try_get("id")?));
        }
        if !self.sap.is_empty() {
            // ổn định; ô trống luôn cuối, kể cả khi giảm dần
            ds.sort_by(|a, b| match (&a.0, &b.0) {
                (Some(x), Some(y)) if self.giam => so_khoa(y, x),
                (Some(x), Some(y)) => so_khoa(x, y),
                (a, b) => a.is_none().cmp(&b.is_none()),
            });
        }
        let ids: Vec<i64> = ds.iter().skip(self.bo_qua).take(self.gioi_han).map(|x| x.1).collect();
        let mut theo_id: HashMap<i64, Dong> = HashMap::new();
        if !ids.is_empty() {
            let mut cau = QueryBuilder::new(COT_DONG);
            cau.push("id = ANY(").push_bind(ids.clone()).push(")");
            for r in cau.build().fetch_all(kn).await? {
                let d = ra_dong(&r)?;
                theo_id.insert(d.id, d);
            }
        }
        Ok((ds.len(), ids.iter().filter_map(|i| theo_id.remove(i)).collect()))
    }
}

/// Thứ tự hai khóa sắp như tuple của Python: số trước chữ.
fn so_khoa(a: &KhoaSap, b: &KhoaSap) -> Ordering {
    match (a, b) {
        (KhoaSap::So(x), KhoaSap::So(y)) => x.partial_cmp(y).unwrap_or(Ordering::Equal),
        (KhoaSap::So(_), KhoaSap::Chu(_)) => Ordering::Less,
        (KhoaSap::Chu(_), KhoaSap::So(_)) => Ordering::Greater,
        (KhoaSap::Chu(x), KhoaSap::Chu(y)) => x.cmp(y),
    }
}

fn so_lon(n: usize) -> Kq<i64> {
    i64::try_from(n).map_err(|_| Loi::Nhuong("số quá lớn"))
}

fn so_nho(n: i64) -> Kq<usize> {
    usize::try_from(n).map_err(|_| Loi::Nhuong("số quá lớn"))
}

/// theo_doi.cac_tab
async fn cac_tab(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Vec<Tab>> {
    let mut dem: HashMap<String, i64> = HashMap::new();
    for r in sqlx::query("SELECT tab, count(*) AS n FROM theo_doi_thua WHERE dia_ban_id = $1 GROUP BY tab")
        .bind(dia_ban_id)
        .fetch_all(kn)
        .await?
    {
        dem.insert(r.try_get("tab")?, r.try_get("n")?);
    }
    Ok(SO_TAB
        .iter()
        .filter_map(|(ten, nhan)| {
            let tong = *dem.get(*ten)?;
            Some(Tab { ten, nhan, tong })
        })
        .collect())
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chu = |ten| tv.chu(ten).map(Option::unwrap_or_default);
    let sap = nfc(vua_dai(chu("sap")?, 0, 200)?);
    if !sap.is_empty() && !SO_COT.contains(&sap.as_str()) {
        return Err(Loi::Nhuong("cột sắp lạ"));
    }
    let (theo, thon) = (chu("theo")?, vua_dai(chu("thon")?, 0, 200)?);
    if !["", "thon", "thon_cu"].contains(&theo) || !thon.is_empty() && theo.is_empty() {
        return Err(Loi::Nhuong("cách xem theo thôn lạ"));
    }
    let theo_cu = theo == "thon_cu";
    let gioi_han = tv.so("gioi_han")?.unwrap_or(100);
    if !(1..=500).contains(&gioi_han) {
        return Err(Loi::Nhuong("gioi_han ngoài 1–500"));
    }
    let giam = tv.co_khong("giam")?;
    let mut doc = Doc {
        dia_ban_id: id,
        tab: chu("tab")?.to_string(),
        tim: cat(&khong_dau(vua_dai(chu("tim")?, 0, 200)?)).to_string(),
        gcn: loc_nop(chu("gcn")?)?,
        don: loc_nop(chu("don")?)?,
        hoac: tv.co_khong("hoac")?,
        giam,
        sap,
        canh_bao: tv.co_khong("canh_bao")?,
        bo_qua: so_nho(tv.so("bo_qua")?.unwrap_or(0))?,
        gioi_han: so_nho(gioi_han)?,
    };
    let (mut kn, ai) = yc.vao().await?;
    let duoc_sua = dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let mut pt = PhanThon::doc(&mut kn, id).await?;
    if !theo.is_empty() && !pt.co(theo_cu) {
        return Err(Loi::Nhuong("địa bàn chưa khai thôn để xem theo"));
    }
    // nhóm "Chưa gán thôn" của phường là "Chưa gán TDP" (theo_doi_thon.chua_gan, 28/11/2026): bản Python trả lời
    if theo == "thon" && loi::thon::chu_thon(super::bao_cao_ngay::cap_xa(&mut kn, id).await?.2) != "thôn" {
        return Err(Loi::Nhuong("xem theo TDP của phường"));
    }
    let (su_kien_id, _) = su_kien_hom_nay(&mut kn).await?; // đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    let cac_tab = cac_tab(&mut kn, id).await?;
    let mut ra = Ra {
        cot: SO_COT,
        cot_vang: SO_COT_VANG,
        lua_chon: Cap(SO_LUA_CHON),
        an_san: SO_AN_SAN,
        loc: SO_LOC_NOP,
        cot_mo: SO_COT_MO,
        su_kien_id,
        sap: doc.sap.clone(),
        giam: giam && !doc.sap.is_empty(),
        theo: theo.into(),
        thon: thon.into(),
        nhom_thon: None,
        co_thon: pt.co(false),
        co_thon_cu: pt.co(true),
        google_sheet: yc.app.cau_hinh.co_drive,
        duoc_sua,
        tab: String::new(),
        tong: 0,
        dong: Vec::new(),
        cac_tab,
    };
    let Some(dau) = ra.cac_tab.first() else {
        return kn.tra(&ra).await;
    };
    if doc.tab.is_empty() {
        doc.tab = dau.ten.into();
    }
    if ra.cac_tab.iter().all(|t| t.ten != doc.tab) {
        return Err(Loi::Nhuong("sổ không có sheet đó"));
    }
    if !theo.is_empty() {
        let nhom = pt.tong_hop(&mut kn, id, &doc.tab, theo_cu).await?;
        if !thon.is_empty() && nhom.iter().all(|n| n.ten != thon) {
            return Err(Loi::Nhuong("thôn không có trong danh sách"));
        }
        ra.nhom_thon = Some(nhom);
    }
    let (tong, mut dong) = if doc.sap.is_empty() && !doc.canh_bao && thon.is_empty() {
        doc.thuong(&mut kn).await?
    } else {
        let loc = (!thon.is_empty()).then_some((&mut pt, theo_cu, thon));
        doc.sap(&mut kn, loc).await?
    };
    gan_mo(&mut kn, id, &mut dong).await?;
    (ra.tab, ra.tong, ra.dong) = (doc.tab, tong, dong);
    kn.tra(&ra).await
}

// ------------------------------------------------------------------------------------------------------------ hồ sơ của một dòng
/// routers/so_theo_doi._ho_so_cua_dong: dòng `id` (quyền xem địa bàn của dòng) → (mã hồ sơ, mã phiên, id hồ sơ); không có thì 404.
pub(crate) async fn ho_so_cua_dong(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<(String, String, i64)> {
    let Some(r) = sqlx::query("SELECT dia_ban_id, gia_tri FROM theo_doi_thua WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có dòng này trong sổ theo dõi."));
    };
    let db = r.try_get("dia_ban_id")?;
    kiem_quyen(&mut *kn, ai, db, false).await?;
    let cac = [ma_mo(&J::cot(json(&r, "gia_tri")?)?)?];
    let [Some((ma, phien))] = &cac else {
        return Err(khong_co("Dòng này chưa ghi mã hồ sơ ở cột Hồ sơ GCN/GT hay Đơn ĐKĐĐ."));
    };
    let theo_ma = ho_so_dia_ban(&mut *kn, db).await?;
    let theo_c = ho_so_theo_c(&mut *kn, db, &theo_ma, &cac).await?;
    let (ma, phien, ho_so_id) = tim_ho_so(&theo_ma, &theo_c, ma, phien);
    let Some(ho_so_id) = ho_so_id else {
        let cau = format!("Chưa có hồ sơ {ma} trên máy chủ (chưa OCR, hoặc mã trong sổ sai) — kiểm lại mã ở cột Hồ sơ GCN/GT / Đơn ĐKĐĐ.");
        return Err(api(hyper::StatusCode::NOT_FOUND, "chua_co_ho_so", &cau, None));
    };
    Ok((ma, phien, ho_so_id))
}

/// Một file PDF của hồ sơ (theo_doi.tep_ho_so).
#[derive(Serialize)]
pub(crate) struct TepHoSo {
    pub id: i64,
    pub ten: String,
    pub so_trang: i32,
    pub co: i64,
    #[serde(skip)]
    pub sha256: String,
}

/// theo_doi.tep_ho_so: file PDF của hồ sơ, theo tên ("<Mã> - GCN.pdf" trước "<Mã> - GT.pdf").
pub(crate) async fn tep_ho_so(kn: &mut PgConnection, ho_so_id: i64) -> Kq<Vec<TepHoSo>> {
    let mut tep =
        sqlx::query("SELECT t.id, t.ten, t.so_trang, k.co, k.sha256 FROM ho_so_tep t JOIN tep k ON k.id = t.tep_id WHERE t.ho_so_id = $1")
            .bind(ho_so_id)
            .fetch_all(kn)
            .await?
            .iter()
            .map(|r| {
                Ok(TepHoSo {
                    id: r.try_get("id")?,
                    ten: r.try_get("ten")?,
                    so_trang: r.try_get("so_trang")?,
                    co: r.try_get("co")?,
                    sha256: r.try_get("sha256")?,
                })
            })
            .collect::<Kq<Vec<_>>>()?;
    tep.retain(|t| t.ten.to_lowercase().ends_with(".pdf"));
    tep.sort_by_cached_key(|t| (casefold(&t.ten), t.id));
    Ok(tep)
}

pub async fn ho_so(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct RaHoSo {
        ma: String,
        phien: String,
        tep: Vec<TepHoSo>,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let (ma, phien, ho_so_id) = ho_so_cua_dong(&mut kn, &ai, id).await?;
    let tep = tep_ho_so(&mut kn, ho_so_id).await?;
    kn.tra(&RaHoSo { ma, phien, tep }).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn o_kiem_tra() {
        let kt = |s: &str| {
            let j = J::doc(s).unwrap();
            kiem_tra(|c| o(j.lay(c)))
        };
        assert!(
            kt(r#"{"Tình trạng cấp GCN": " Chưa cấp ", "Đã thu GCN": "Chưa"}"#)
                .unwrap()
                .starts_with("Chưa cấp GCN")
        );
        assert_eq!(
            kt(r#"{"Tình trạng cấp GCN": "Chưa cấp", "Đã thu GCN": "Không áp dụng"}"#).unwrap(),
            ""
        );
        assert!(kt(r#"{"Tình trạng giấy": "Báo mất"}"#).unwrap().starts_with("Báo mất"));
        assert!(kt(r#"{"Xác minh chủ": "Đã xác minh"}"#).unwrap().starts_with("Đã xác minh"));
        assert!(kt(r#"{"Tình trạng cấp GCN": 5}"#).is_err());
    }

    #[test]
    fn thon_cu_va_to() {
        let j = |s: &str| J::doc(s).unwrap();
        assert_eq!(
            cac_thon_cu(&j(r#"[{"ten": "A", "to": ["01", 2, ""]}, {"ten": "B", "to": null}]"#)).unwrap(),
            [("A".to_string(), vec!["1".to_string(), "2".to_string()]), ("B".to_string(), vec![])]
        );
        assert!(cac_thon_cu(&j(r#"[{"to": []}]"#)).is_err() && cac_to(&j("[[]]")).is_err());
    }

    #[test]
    fn tim_ho_so_theo_phien() {
        let theo_ma: HoSoTheoMa = [(khoa_ma_ho_so("AB 1"), vec![("ocr_a".to_string(), 1), ("ocr_b".to_string(), 2)])].into();
        let theo_c: HoSoTheoC = [(khoa_ma_ho_so("C_2"), vec![("ocr_b".to_string(), "ab 1".to_string())])].into();
        let tim = |ma, p| tim_ho_so(&theo_ma, &theo_c, ma, p).2;
        assert_eq!(tim("ab 1", "OCR_B"), Some(2));
        assert_eq!(tim("AB 1", "khác"), Some(1));
        assert_eq!(tim("c_2", ""), Some(2));
        assert_eq!(tim("a/b", ""), None);
    }
}
