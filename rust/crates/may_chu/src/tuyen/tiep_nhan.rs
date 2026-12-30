//! routers/tiep_nhan.py phần đọc, theo trung_tam/tiep_nhan.py và scripts/may_chu/{kiem_lo,kho_tam,nan}.py. Cùng địa bàn xem hồ sơ của nhau
//! (24/11/2026).

use std::collections::HashMap;

use loi::ma::khoa_ma_ho_so;
use loi::py::{cac_tu, la_d, lam_tron, noi_tu};
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::chung::{NguoiLam, ngay, su_kien_hom_nay, ten_cac_nguoi, ten_cua, ten_nguoi, ten_thon, tra, vua_dai, xep_nguoi_lam};
use crate::bang_py::{TN_TEN_LY_DO, TN_TEN_TRANG_THAI};
use crate::csdl::{gio, json};
use crate::json_py::{J, la_thuc, thuc};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::{Ai, dia_ban_duoc_xem, kiem_quyen};
use crate::{sql_gio, sql_gio_vn};

const KHONG_CO: &str = "Không có hồ sơ tiếp nhận này (có thể đã bị xóa).";
/// tiep_nhan.CHO: đã Hoàn tất, chưa chuyển.
const CHO: [&str; 3] = ["cho_chuyen", "trung", "loi_chuyen"];

// ------------------------------------------------------------------------------------------------------------ hồ sơ, trang
pub(crate) struct HoSo {
    pub(crate) id: i64,
    pub(crate) dia_ban_id: i64,
    pub(crate) ngay: String,
    pub(crate) thon: String,
    pub(crate) ma: Option<String>,
    pub(crate) ma_goi_y: Option<String>,
    pub(crate) ma_ung_vien: Box<RawValue>,
    pub(crate) bia_rev: i32,
    pub(crate) can_kiem: bool,
    pub(crate) ly_do_kiem: String,
    pub(crate) ma_nguon: String,
    pub(crate) trang_thai: String,
    pub(crate) phien_ban: i32,
    pub(crate) mo_lai: bool,
    pub(crate) gt_chep_tu: Option<i64>,
    pub(crate) ten_thiet_bi: String,
    pub(crate) gio: String,
    pub(crate) tao_luc: String,
    pub(crate) chuyen: Option<Box<RawValue>>,
    pub(crate) nguoi_dung_id: Option<i64>,
    pub(crate) thiet_bi_id: Option<i64>,
    /// tiep_nhan.dang_nhan: đang chụp, vừa nhận trang (hay vừa tạo) trong YEN_GIAY = 120 giây.
    pub(crate) dang_nhan: bool,
    pub(crate) trang: Vec<Trang>,
}

#[derive(Serialize)]
pub(crate) struct Trang {
    pub(crate) id: i64,
    pub(crate) loai: String,
    pub(crate) stt: i32,
    pub(crate) rong: i32,
    pub(crate) cao: i32,
    pub(crate) xoay: i32,
    pub(crate) goc: Option<Box<RawValue>>,
    pub(crate) goc_hien: Option<J>,
    pub(crate) canh_bao: Vec<String>,
}

impl HoSo {
    fn chua_chuyen(&self) -> bool {
        self.trang_thai == "dang_chup" || CHO.contains(&self.trang_thai.as_str())
    }

    fn so_trang(&self, loai: &str) -> usize {
        self.trang.iter().filter(|t| t.loai == loai).count()
    }

    /// tiep_nhan.thay_duoc: mọi hồ sơ của địa bàn, hoặc của người `nguoi` khi lọc.
    /// (Nhánh phiên điện thoại của `thay_duoc` nằm ở tuyến gọi — xem `tuyen_ghi::tiep_nhan_chuyen`.)
    pub(crate) fn thay_duoc(&self, nguoi: Option<i64>) -> bool {
        nguoi.is_none() || self.nguoi_dung_id == nguoi
    }

    /// kho_tam.thieu
    fn thieu(&self) -> String {
        let (gcn, gt) = (self.so_trang("GCN"), self.so_trang("GT"));
        let a = match gcn {
            0 => "thiếu GCN",
            1 => "GCN mới 1 trang",
            _ => "",
        };
        let b = match gt {
            0 => "thiếu GT",
            n if n % 2 == 1 => "GT lẻ mặt",
            _ => "",
        };
        [a, b].into_iter().filter(|c| !c.is_empty()).collect::<Vec<_>>().join(" · ")
    }
}

/// Cột của một hồ sơ (bảng `tn_ho_so h`); nơi gọi nối phần WHERE.
macro_rules! chon {
    ($dieu_kien:literal) => {
        concat!(
            "SELECT h.id, h.dia_ban_id, to_char(h.ngay, 'YYYY-MM-DD') AS ngay, h.thon, h.ma, h.ma_goi_y, h.ma_ung_vien, h.bia_rev, h.can_kiem,
               h.ly_do_kiem, h.ma_nguon, h.trang_thai, h.phien_ban, h.mo_lai, h.gt_chep_tu, h.ten_thiet_bi, ",
            sql_gio_vn!("h.tao_luc", "HH24:MI"),
            " AS gio, ",
            sql_gio!("h.tao_luc"),
            " AS tao_luc, h.chuyen, h.nguoi_dung_id, h.thiet_bi_id,
               h.trang_thai = 'dang_chup' AND clock_timestamp() - greatest(h.tao_luc, (SELECT max(t.tao_luc) FROM tn_trang t WHERE t.ho_so_id = h.id))
                 < interval '120 seconds' AS dang_nhan
          FROM tn_ho_so h WHERE ",
            $dieu_kien
        )
    };
}

fn ra_ho_so(r: &PgRow) -> Kq<HoSo> {
    let ma_ung_vien = json(r, "ma_ung_vien")?
        .filter(|v| v.get().starts_with('['))
        .ok_or(Loi::Nhuong("mã ứng viên dạng lạ"))?;
    Ok(HoSo {
        id: r.try_get("id")?,
        dia_ban_id: r.try_get("dia_ban_id")?,
        ngay: r.try_get("ngay")?,
        thon: r.try_get("thon")?,
        ma: r.try_get("ma")?,
        ma_goi_y: r.try_get("ma_goi_y")?,
        ma_ung_vien,
        bia_rev: r.try_get("bia_rev")?,
        can_kiem: r.try_get("can_kiem")?,
        ly_do_kiem: r.try_get("ly_do_kiem")?,
        ma_nguon: r.try_get("ma_nguon")?,
        trang_thai: r.try_get("trang_thai")?,
        phien_ban: r.try_get("phien_ban")?,
        mo_lai: r.try_get("mo_lai")?,
        gt_chep_tu: r.try_get("gt_chep_tu")?,
        ten_thiet_bi: r.try_get("ten_thiet_bi")?,
        gio: r.try_get("gio")?,
        tao_luc: gio(r, "tao_luc")?,
        chuyen: json(r, "chuyen")?,
        nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        thiet_bi_id: r.try_get("thiet_bi_id")?,
        dang_nhan: r.try_get("dang_nhan")?,
        trang: Vec::new(),
    })
}

/// Dòng hồ sơ kèm các trang (GCN trước, theo stt).
async fn kem_trang(kn: &mut PgConnection, hang: &[PgRow]) -> Kq<Vec<HoSo>> {
    let mut cac = hang.iter().map(ra_ho_so).collect::<Kq<Vec<_>>>()?;
    let o_dau: HashMap<i64, usize> = cac.iter().enumerate().map(|(i, h)| (h.id, i)).collect();
    for r in sqlx::query(
        "SELECT id, ho_so_id, loai, stt, rong, cao, xoay, goc, canh_bao FROM tn_trang WHERE ho_so_id = ANY($1) ORDER BY ho_so_id, loai, stt",
    )
    .bind(cac.iter().map(|h| h.id).collect::<Vec<_>>())
    .fetch_all(kn)
    .await?
    {
        let trang = trang_cua_hang(&r)?;
        if let Some(h) = o_dau.get(&r.try_get("ho_so_id")?).and_then(|i| cac.get_mut(*i)) {
            h.trang.push(trang);
        }
    }
    Ok(cac)
}

/// Dòng có các cột id, loai, stt, rong, cao, xoay, goc, canh_bao của tn_trang → trang như TN.ra_trang.
fn trang_cua_hang(r: &PgRow) -> Kq<Trang> {
    let xoay: i32 = r.try_get("xoay")?;
    let goc = json(r, "goc")?;
    Ok(Trang {
        id: r.try_get("id")?,
        loai: r.try_get("loai")?,
        stt: r.try_get("stt")?,
        rong: r.try_get("rong")?,
        cao: r.try_get("cao")?,
        xoay,
        goc_hien: goc_hien(goc.as_deref(), xoay)?,
        goc,
        canh_bao: match J::cot(json(r, "canh_bao")?)? {
            J::Trong => Vec::new(),
            J::Ds(ds) => ds
                .iter()
                .map(|c| c.chu().map(String::from).ok_or(Loi::Nhuong("lời nhắc ảnh dạng lạ")))
                .collect::<Kq<_>>()?,
            _ => return Err(Loi::Nhuong("lời nhắc ảnh dạng lạ")),
        },
    })
}

/// TN.ra_trang cho tuyến ghi (gửi trang — tuyen_ghi/tiep_nhan_trang.rs): dòng có các cột như [`kem_trang`] đọc → JSON một trang.
pub(crate) fn json_trang(r: &PgRow) -> Kq<Box<RawValue>> {
    let than = serde_json::to_string(&trang_cua_hang(r)?).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    RawValue::from_string(than).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// nan.doi_khung(goc, xoay, ve_goc=False): góc theo ảnh đang hiện. Số nguyên giữ là số nguyên như bản Python.
fn goc_hien(goc: Option<&RawValue>, xoay: i32) -> Kq<Option<J>> {
    const LA: Loi = Loi::Nhuong("góc nắn dạng lạ");
    let Some(goc) = goc else { return Ok(None) };
    let cac = match J::doc(goc.get())? {
        v if !v.dung() => return Ok(None),
        J::Ds(ds) if ds.len() == 4 => ds,
        _ => return Err(LA),
    };
    let k = usize::try_from(xoay.rem_euclid(360) / 90).map_err(|_| LA)?;
    // số làm tròn 4 chữ số; `tru`: 1 - số
    let so = |v: &J, tru: bool| {
        let J::So(s) = v else { return Err(LA) };
        if la_thuc(s) {
            let x = thuc(s)?;
            let x = lam_tron(if tru { 1.0 - x } else { x }, 4);
            return Ok(J::So(loi::py::repr(x)));
        }
        let x: i64 = s.parse().map_err(|_| LA)?;
        Ok(J::So(if tru { 1 - x } else { x }.to_string()))
    };
    let doi = cac
        .iter()
        .map(|p| {
            let J::Ds(p) = p else { return Err(LA) };
            let [x, y] = p.as_slice() else { return Err(LA) };
            Ok(J::Ds(match k {
                1 => vec![so(y, true)?, so(x, false)?],
                2 => vec![so(x, true)?, so(y, true)?],
                3 => vec![so(y, false)?, so(x, true)?],
                _ => vec![so(x, false)?, so(y, false)?],
            }))
        })
        .collect::<Kq<Vec<_>>>()?;
    Ok(Some(J::Ds((0..4).map(|i| doi[(i + 4 - k) % 4].clone()).collect())))
}

// ------------------------------------------------------------------------------------------------------------ kiểm lô
#[derive(Serialize, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
#[serde(rename_all = "snake_case")]
pub(crate) enum Muc {
    Loi,
    Kiem,
    CanhBao,
}

#[derive(Serialize, Clone)]
pub(crate) struct Nhac {
    pub(crate) muc: Muc,
    pub(crate) cau: String,
}

pub(crate) type Kiem = HashMap<i64, Vec<Nhac>>;

fn muc(ds: &[Nhac]) -> Option<Muc> {
    ds.iter().map(|x| x.muc).min()
}

pub(crate) fn chuyen_duoc(ds: &[Nhac], ca_chua_kiem: bool) -> bool {
    let m = muc(ds);
    m != Some(Muc::Loi) && (ca_chua_kiem || m != Some(Muc::Kiem))
}

/// kiem_lo._co_ma_that
fn ma_that(h: &HoSo) -> Option<&str> {
    h.ma.as_deref().filter(|m| !m.is_empty() && !m.starts_with("CHUARO"))
}

/// kiem_lo.dung_dang: một hai chữ cái A–Z rồi 6 hay 8 chữ số, giữa có thể một dấu cách.
fn dung_dang(ma: &str) -> bool {
    let t = noi_tu(&ma.to_uppercase());
    let chu = t.bytes().take_while(u8::is_ascii_uppercase).count();
    let so = t.get(chu..).unwrap_or_default();
    let so = so.strip_prefix(' ').unwrap_or(so);
    (1..=2).contains(&chu) && [6, 8].contains(&so.chars().count()) && so.chars().all(la_d)
}

/// kiem_lo.kiem_ho_so; `trang_thai` / `can_kiem` đã đổi như tiep_nhan.kiem_ngay.
fn kiem_ho_so(h: &HoSo, trang_thai: &str, can_kiem: bool, trung: Option<String>) -> Kq<Vec<Nhac>> {
    let mut ra: Vec<Nhac> = Vec::new();
    let mut them = |muc, cau: String| ra.push(Nhac { muc, cau });
    let (gcn, gt) = (h.so_trang("GCN"), h.so_trang("GT"));
    if gcn == 0 {
        them(Muc::Loi, "Chưa có trang GCN".into());
    }
    let co_trung = trung.is_some();
    if let Some(t) = trung {
        them(Muc::Loi, t);
    }
    if trang_thai == "trung" || trang_thai == "loi_chuyen" {
        let chuyen = h.chuyen.as_ref().map_or(Ok(J::Trong), |c| J::doc(c.get()))?;
        chuyen.dict_hay_trong()?;
        let ly = chuyen.lay("ly_do").chu_hay_rong()?.trim_end_matches('.');
        let ten = tra(TN_TEN_TRANG_THAI, trang_thai).unwrap_or_default();
        let ly = if ly.is_empty() { String::new() } else { format!(": {ly}") };
        them(Muc::Loi, format!("{ten}{ly} — sửa mã hoặc thôn rồi chuyển lại"));
    }
    if can_kiem && !(co_trung && h.ly_do_kiem == "trung_ngay") {
        // lỗi trùng đã nói rõ hơn — không nhắc hai lần
        let ly = match tra(TN_TEN_LY_DO, &h.ly_do_kiem).unwrap_or_default() {
            "" if ma_that(h).is_some() => "Mã máy đọc chưa chắc",
            "" => "Chưa có mã — gõ mã từ ảnh bìa",
            ly => ly,
        };
        them(Muc::Kiem, ly.into());
    }
    if ma_that(h).is_some_and(|m| !dung_dang(m)) {
        them(
            Muc::CanhBao,
            "Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)".into(),
        );
    }
    if gcn > 0 && gcn != 2 {
        them(Muc::CanhBao, format!("GCN có {gcn} trang (thường 2: mặt ngoài và mặt trong)"));
    }
    if gt == 0 {
        them(Muc::CanhBao, "Chưa có GT".into());
    } else if gt % 2 == 1 {
        them(Muc::CanhBao, format!("GT có {gt} trang (thường chẵn: hai mặt mỗi thẻ)"));
    }
    for loai in ["GCN", "GT"] {
        for t in h.trang.iter().filter(|t| t.loai == loai && !t.canh_bao.is_empty()) {
            them(Muc::CanhBao, format!("{loai} {}: {}", t.stt, t.canh_bao.join(", ")));
        }
    }
    ra.sort_by_key(|x| x.muc);
    Ok(ra)
}

/// tiep_nhan.kiem_ngay: mọi hồ sơ chưa chuyển của MỘT ngày (đang chụp kiểm như đã Hoàn tất).
pub(crate) fn kiem_ngay(cac: &[HoSo]) -> Kq<Kiem> {
    let trang_thai = |h: &HoSo| {
        if h.trang_thai == "dang_chup" {
            "cho_chuyen".to_string()
        } else {
            h.trang_thai.clone()
        }
    };
    let mut theo_ma: HashMap<String, Vec<&HoSo>> = HashMap::new();
    for h in cac {
        let tt = trang_thai(h);
        if let Some(ma) = ma_that(h).filter(|_| CHO.contains(&tt.as_str()) || tt == "da_chuyen") {
            theo_ma.entry(khoa_ma_ho_so(ma)).or_default().push(h);
        }
    }
    let mut ra = Kiem::new();
    for h in cac.iter().filter(|h| h.chua_chuyen()) {
        let khac = ma_that(h).and_then(|ma| theo_ma.get(&khoa_ma_ho_so(ma)).and_then(|ds| ds.iter().find(|x| x.id != h.id)));
        let trung = khac.map(|x| {
            let ten = trang_thai(x);
            let ten = tra(TN_TEN_TRANG_THAI, &ten).unwrap_or_default();
            format!(
                "Trùng mã với hồ sơ chụp lúc {} ({}, {ten}) — kiểm lại mã hoặc xóa hồ sơ chụp trùng",
                x.gio, x.thon
            )
        });
        let can_kiem = h.can_kiem || h.trang_thai == "dang_chup" && h.ma.as_deref().unwrap_or_default().is_empty();
        ra.insert(h.id, kiem_ho_so(h, &trang_thai(h), can_kiem, trung)?);
    }
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ JSON
#[derive(Serialize)]
struct SoTrang {
    #[serde(rename = "GCN")]
    gcn: usize,
    #[serde(rename = "GT")]
    gt: usize,
}

#[derive(Serialize)]
struct ThietBi<'a> {
    ten: &'a str,
}

#[derive(Serialize)]
struct Ra<'a> {
    id: i64,
    dia_ban_id: i64,
    ngay: &'a str,
    thon: &'a str,
    ma: Option<&'a str>,
    ma_goi_y: Option<&'a str>,
    ma_ung_vien: &'a RawValue,
    bia_rev: i32,
    can_kiem: bool,
    ly_do_kiem: &'a str,
    ma_nguon: &'a str,
    trang_thai: &'a str,
    ten_trang_thai: &'a str,
    rev: i32,
    phien_ban: i32,
    mo_lai: bool,
    thieu: String,
    so_trang: SoTrang,
    gt_chep_tu: Option<i64>,
    trang: &'a [Trang],
    thiet_bi: ThietBi<'a>,
    gio: &'a str,
    tao_luc: &'a str,
    chuyen: Option<&'a RawValue>,
    cua_toi: bool,
    xoa_duoc: bool,
    #[serde(flatten, skip_serializing_if = "Option::is_none")]
    kiem: Option<RaKiem<'a>>,
    dang_nhan: bool,
    nguoi_lam: String,
}

#[derive(Serialize)]
struct RaKiem<'a> {
    kiem: &'a [Nhac],
    /// '' khi đạt.
    muc: MucHayDat,
}

struct MucHayDat(Option<Muc>);

impl Serialize for MucHayDat {
    fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self.0 {
            Some(m) => m.serialize(s),
            None => s.serialize_str(""),
        }
    }
}

/// tiep_nhan.ra_ho_so + routers/tiep_nhan._record_payload
fn ra<'a>(h: &'a HoSo, ai: &Ai, kiem: Option<&'a [Nhac]>, ten: &[(i64, String)]) -> Ra<'a> {
    Ra {
        id: h.id,
        dia_ban_id: h.dia_ban_id,
        ngay: &h.ngay,
        thon: &h.thon,
        ma: h.ma.as_deref(),
        ma_goi_y: h.ma_goi_y.as_deref(),
        ma_ung_vien: &h.ma_ung_vien,
        bia_rev: h.bia_rev,
        can_kiem: h.can_kiem,
        ly_do_kiem: &h.ly_do_kiem,
        ma_nguon: &h.ma_nguon,
        trang_thai: &h.trang_thai,
        ten_trang_thai: tra(TN_TEN_TRANG_THAI, &h.trang_thai).unwrap_or(&h.trang_thai),
        rev: h.phien_ban,
        phien_ban: h.phien_ban,
        mo_lai: h.mo_lai,
        thieu: h.thieu(),
        so_trang: SoTrang {
            gcn: h.so_trang("GCN"),
            gt: h.so_trang("GT"),
        },
        gt_chep_tu: h.gt_chep_tu,
        trang: &h.trang,
        thiet_bi: ThietBi { ten: &h.ten_thiet_bi },
        gio: &h.gio,
        tao_luc: &h.tao_luc,
        chuyen: h.chuyen.as_deref(),
        cua_toi: h.nguoi_dung_id == Some(ai.nguoi_id),
        xoa_duoc: ai.la_admin() || h.nguoi_dung_id == Some(ai.nguoi_id),
        kiem: kiem.map(|kiem| RaKiem {
            kiem,
            muc: MucHayDat(muc(kiem)),
        }),
        dang_nhan: h.dang_nhan,
        nguoi_lam: ten_cua(ten, h.nguoi_dung_id),
    }
}

/// Tên người đã gửi các hồ sơ (mỗi hồ sơ kèm `nguoi_lam`).
async fn ten_cac(kn: &mut PgConnection, cac: &[&HoSo]) -> Kq<Vec<(i64, String)>> {
    let mut ids: Vec<i64> = cac.iter().filter_map(|h| h.nguoi_dung_id).collect();
    ids.sort_unstable();
    ids.dedup();
    ten_cac_nguoi(kn, &ids).await
}

// ------------------------------------------------------------------------------------------------------------ danh sách theo ngày
#[derive(Serialize)]
struct Ngay {
    ngay: String,
    so: i64,
}

#[derive(Serialize, Default)]
struct TongKiem {
    dat: usize,
    kiem: usize,
    canh_bao: usize,
    loi: usize,
}

#[derive(Serialize)]
struct Tong {
    ho_so: usize,
    trang: usize,
    dang_chup: usize,
}

#[derive(Serialize)]
struct DanhSach<'a> {
    hom_nay: String,
    ngay: String,
    cac_ngay: Vec<Ngay>,
    ho_so: Vec<Ra<'a>>,
    xem_tat_ca: bool,
    nguoi_lam: Vec<NguoiLam>,
    kiem: TongKiem,
    chuyen_ngay: usize,
    chuyen_khi_tich: usize,
    tong: Tong,
    thon: Vec<String>,
    su_kien_id: i64,
}

async fn ho_so_ngay(kn: &mut PgConnection, dia_ban_id: i64, ngay: &str) -> Kq<Vec<HoSo>> {
    let hang = sqlx::query(chon!("h.dia_ban_id = $1 AND h.ngay = $2::text::date ORDER BY h.id"))
        .bind(dia_ban_id)
        .bind(ngay)
        .fetch_all(&mut *kn)
        .await?;
    kem_trang(kn, &hang).await
}

/// Như [`ho_so_ngay`] nhưng khóa hàng mọi hồ sơ của ngày (`FOR UPDATE`) — tuyến Chuyển giữ khóa để hai người
/// bấm Chuyển cùng lúc không chuyển một hồ sơ hai lần (tiep_nhan.chuyen).
pub(crate) async fn ho_so_ngay_khoa(kn: &mut PgConnection, dia_ban_id: i64, ngay: &str) -> Kq<Vec<HoSo>> {
    let hang = sqlx::query(chon!("h.dia_ban_id = $1 AND h.ngay = $2::text::date ORDER BY h.id FOR UPDATE"))
        .bind(dia_ban_id)
        .bind(ngay)
        .fetch_all(&mut *kn)
        .await?;
    kem_trang(kn, &hang).await
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chon_ngay = match tv.chu("ngay")? {
        None | Some("hom-nay") => None,
        Some(n) => Some(ngay(n)?),
    };
    let (cua_toi, nguoi) = (tv.co_khong("cua_toi")?, tv.so("nguoi")?);
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let (su_kien_id, hom_nay) = su_kien_hom_nay(&mut kn).await?;
    let ngay = chon_ngay.unwrap_or_else(|| hom_nay.clone());
    let cac = ho_so_ngay(&mut kn, id, &ngay).await?;
    let kiem = kiem_ngay(&cac)?;
    let thay: Vec<&HoSo> = cac
        .iter()
        .filter(|h| h.thay_duoc(nguoi) && (!cua_toi || h.nguoi_dung_id == Some(ai.nguoi_id)))
        .collect();
    let ten = ten_cac(&mut kn, &thay).await?;
    let mut cac_ngay = cac_ngay_co(&mut kn, id, nguoi).await?;
    if cac_ngay.iter().all(|n| n.ngay != hom_nay) {
        let moi = Ngay {
            ngay: hom_nay.clone(),
            so: 0,
        };
        cac_ngay.insert(0, moi);
    }
    let nguoi_lam = cac_nguoi_lam(&mut kn, id, &cac).await?;
    let thon = ten_thon(&mut kn, id).await?;

    let cua = |h: &HoSo| kiem.get(&h.id).map(Vec::as_slice).unwrap_or_default();
    let cho: Vec<&[Nhac]> = thay
        .iter()
        .filter(|h| CHO.contains(&h.trang_thai.as_str()) || h.trang_thai == "dang_chup" && !h.dang_nhan)
        .map(|h| cua(h))
        .collect();
    let mut tong_kiem = TongKiem::default();
    for h in thay.iter().filter(|h| h.chua_chuyen()) {
        *match muc(cua(h)) {
            None => &mut tong_kiem.dat,
            Some(Muc::Kiem) => &mut tong_kiem.kiem,
            Some(Muc::CanhBao) => &mut tong_kiem.canh_bao,
            Some(Muc::Loi) => &mut tong_kiem.loi,
        } += 1;
    }
    let con: Vec<&&HoSo> = thay.iter().filter(|h| h.trang_thai != "huy").collect();
    let tong = Tong {
        ho_so: con.len(),
        trang: con.iter().map(|h| h.trang.len()).sum(),
        dang_chup: thay.iter().filter(|h| h.dang_nhan).count(),
    };
    let mut ho_so: Vec<Ra> = thay.iter().map(|h| ra(h, &ai, h.chua_chuyen().then(|| cua(h)), &ten)).collect();
    ho_so.sort_by_key(thu_tu);
    let ra = DanhSach {
        hom_nay,
        ngay,
        cac_ngay,
        ho_so,
        xem_tat_ca: true,
        nguoi_lam,
        kiem: tong_kiem,
        chuyen_ngay: cho.iter().filter(|k| chuyen_duoc(k, false)).count(),
        chuyen_khi_tich: cho.iter().filter(|k| chuyen_duoc(k, true)).count(),
        tong,
        thon,
        su_kien_id,
    };
    kn.tra(&ra).await
}

/// tiep_nhan.sap_xep: chờ chuyển (cần kiểm / lỗi trước), đang chụp, đã chuyển, hủy; cùng nhóm thì mới trước.
fn thu_tu(x: &Ra) -> (u8, u8, i64) {
    let tt = match x.trang_thai {
        t if CHO.contains(&t) => 0,
        "dang_chup" => 1,
        "da_chuyen" => 2,
        "huy" => 3,
        _ => 9,
    };
    let muc = match x.kiem.as_ref().and_then(|k| k.muc.0) {
        Some(Muc::Loi) => 0,
        Some(Muc::Kiem) => 1,
        Some(Muc::CanhBao) => 2,
        None => 3,
    };
    (tt, muc, -x.id)
}

async fn cac_ngay_co(kn: &mut PgConnection, dia_ban_id: i64, nguoi: Option<i64>) -> Kq<Vec<Ngay>> {
    sqlx::query(
        "SELECT to_char(ngay, 'YYYY-MM-DD') AS ngay_chu, count(*) AS so FROM tn_ho_so WHERE dia_ban_id = $1 AND trang_thai <> 'huy'
            AND ($2::bigint IS NULL OR nguoi_dung_id = $2)
          GROUP BY ngay ORDER BY ngay DESC",
    )
    .bind(dia_ban_id)
    .bind(nguoi)
    .fetch_all(kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Ngay {
            ngay: r.try_get("ngay_chu")?,
            so: r.try_get("so")?,
        })
    })
    .collect()
}

/// Ô Người làm: mọi người có hồ sơ (chưa hủy) ở địa bàn, kèm số hồ sơ của ngày đang xem.
async fn cac_nguoi_lam(kn: &mut PgConnection, dia_ban_id: i64, cac: &[HoSo]) -> Kq<Vec<NguoiLam>> {
    let mut so_ngay: HashMap<i64, i64> = HashMap::new();
    for n in cac.iter().filter(|h| h.trang_thai != "huy").filter_map(|h| h.nguoi_dung_id) {
        *so_ngay.entry(n).or_default() += 1;
    }
    let mut ds = sqlx::query(
        "SELECT id, ho_ten, email FROM nguoi_dung WHERE id IN (SELECT nguoi_dung_id FROM tn_ho_so WHERE dia_ban_id = $1 AND trang_thai <> 'huy')",
    )
    .bind(dia_ban_id)
    .fetch_all(kn)
    .await?
    .iter()
    .map(|r| {
        let id = r.try_get("id")?;
        Ok(NguoiLam {
            id,
            ten: ten_nguoi(r.try_get("ho_ten")?, r.try_get("email")?),
            so: so_ngay.get(&id).copied().unwrap_or_default(),
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    xep_nguoi_lam(&mut ds);
    Ok(ds)
}

// ------------------------------------------------------------------------------------------------------------ tìm, một hồ sơ
#[derive(Serialize)]
struct HoSoRa<T> {
    ho_so: Vec<T>,
}

pub async fn tim(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let chu = cac_tu(vua_dai(tv.chu("tu")?.unwrap_or_default(), 1, 60)?)
        .collect::<String>()
        .to_uppercase();
    let nguoi = tv.so("nguoi")?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let hang = sqlx::query(chon!(
        "h.dia_ban_id = $1 AND h.ma IS NOT NULL AND upper(replace(h.ma, ' ', '')) LIKE '%' || $3 || '%'
            AND ($2::bigint IS NULL OR h.nguoi_dung_id = $2)
          ORDER BY h.ngay DESC, h.id DESC LIMIT 100"
    ))
    .bind(id)
    .bind(nguoi)
    .bind(chu)
    .fetch_all(&mut *kn)
    .await?;
    let cac = kem_trang(&mut kn, &hang).await?;
    let ten = ten_cac(&mut kn, &cac.iter().collect::<Vec<_>>()).await?;
    let ho_so = cac.iter().map(|h| ra(h, &ai, None, &ten)).collect();
    kn.tra(&HoSoRa { ho_so }).await
}

/// routers/tiep_nhan._require_record(…, 'xem'): hồ sơ có không, được xem địa bàn không (cùng địa bàn xem hồ sơ của nhau — 24/11/2026).
async fn mot_ho_so(kn: &mut PgConnection, ai: &Ai, id: i64) -> Kq<HoSo> {
    let hang = sqlx::query(chon!("h.id = $1")).bind(id).fetch_all(&mut *kn).await?;
    let Some(h) = kem_trang(kn, &hang).await?.pop() else {
        return Err(khong_co(KHONG_CO));
    };
    kiem_quyen(kn, ai, h.dia_ban_id, false).await?;
    Ok(h)
}

pub async fn mot(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let h = mot_ho_so(&mut kn, &ai, id).await?;
    let kiem = if h.chua_chuyen() {
        kiem_ngay(&ho_so_ngay(&mut kn, h.dia_ban_id, &h.ngay).await?)?
    } else {
        Kiem::new()
    };
    let ten = ten_cac(&mut kn, &[&h]).await?;
    let cua = h.chua_chuyen().then(|| kiem.get(&id).map(Vec::as_slice).unwrap_or_default());
    kn.tra(&ra(&h, &ai, cua, &ten)).await
}

/// tiep_nhan.ra_khac
#[derive(Serialize)]
struct Khac {
    id: i64,
    ma: Option<String>,
    thon: String,
    tao_luc: String,
    so_gt: usize,
    so_trang: SoTrang,
    thiet_bi: String,
    cua_toi: bool,
    thieu: String,
    trang_thai: String,
    gio: String,
}

fn ra_khac(h: HoSo, ai: &Ai) -> Khac {
    let (gcn, gt) = (h.so_trang("GCN"), h.so_trang("GT"));
    Khac {
        id: h.id,
        so_gt: gt,
        so_trang: SoTrang { gcn, gt },
        cua_toi: h.thiet_bi_id == Some(ai.thiet_bi_id),
        thieu: h.thieu(),
        ma: h.ma,
        thon: h.thon,
        tao_luc: h.tao_luc,
        thiet_bi: h.ten_thiet_bi,
        trang_thai: h.trang_thai,
        gio: h.gio,
    }
}

pub async fn bo_sung(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct RaBoSung {
        ngay: String,
        ho_so: Vec<Khac>,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let (_, ngay) = su_kien_hom_nay(&mut kn).await?;
    let hang = sqlx::query(chon!(
        "h.dia_ban_id = $1 AND h.ngay = $2::text::date AND h.trang_thai IN ('dang_chup', 'cho_chuyen', 'trung', 'loi_chuyen')
          ORDER BY h.tao_luc DESC, h.id DESC"
    ))
    .bind(id)
    .bind(&ngay)
    .fetch_all(&mut *kn)
    .await?;
    let cac = kem_trang(&mut kn, &hang).await?;
    let mut ho_so: Vec<Khac> = cac.into_iter().map(|h| ra_khac(h, &ai)).collect();
    ho_so.sort_by_key(|x| x.thieu.is_empty());
    kn.tra(&RaBoSung { ngay, ho_so }).await
}

pub async fn nguon_gt(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let h = mot_ho_so(&mut kn, &ai, id).await?;
    let hang = sqlx::query(chon!(
        "h.dia_ban_id = $1 AND h.ngay = $2::text::date AND h.id <> $3 AND h.trang_thai <> 'huy' ORDER BY h.tao_luc DESC, h.id DESC"
    ))
    .bind(h.dia_ban_id)
    .bind(&h.ngay)
    .bind(id)
    .fetch_all(&mut *kn)
    .await?;
    let cac = kem_trang(&mut kn, &hang).await?;
    let ho_so = cac.into_iter().filter(|x| x.so_trang("GT") > 0).map(|x| ra_khac(x, &ai)).collect();
    kn.tra(&HoSoRa { ho_so }).await
}

/// routers/tiep_nhan._record_json cho tuyến ghi (tuyen_ghi/tiep_nhan.rs), trong giao dịch của tuyến: một hồ sơ như trang hiện; `kiem`: kèm kiểm lô
/// khi hồ sơ chưa chuyển. Các hồ sơ cùng ngày theo id ([`ho_so_ngay`], như bản Python — thứ tự quyết định hồ sơ trùng mã nào được nêu).
pub(crate) async fn json_mot(kn: &mut PgConnection, ai: &Ai, id: i64, kiem: bool) -> Kq<Box<RawValue>> {
    let hang = sqlx::query(chon!("h.id = $1")).bind(id).fetch_all(&mut *kn).await?;
    let Some(h) = kem_trang(kn, &hang).await?.pop() else {
        return Err(Loi::Nhuong("hồ sơ vừa ghi không còn"));
    };
    let kiem = kiem && h.chua_chuyen();
    let cac = if kiem {
        kiem_ngay(&ho_so_ngay(kn, h.dia_ban_id, &h.ngay).await?)?
    } else {
        Kiem::new()
    };
    let ten = ten_cac(kn, &[&h]).await?;
    let cua = kiem.then(|| cac.get(&id).map(Vec::as_slice).unwrap_or_default());
    let than = serde_json::to_string(&ra(&h, ai, cua, &ten)).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    RawValue::from_string(than).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn dang_ma() {
        for ma in ["AA 00305474", " b 123456 ", "AB123456", "S\u{a0}086448"] {
            assert!(dung_dang(ma), "{ma}");
        }
        for ma in ["", "AB 1234567", "ABC 123456", "1 123456", "AB  12 3456", "Đ 123456", "AB 123456 x"] {
            assert!(!dung_dang(ma), "{ma}");
        }
    }

    #[test]
    fn goc_theo_anh_hien() {
        let ra = |goc: &str, xoay| {
            let goc = RawValue::from_string(goc.into()).unwrap();
            goc_hien(Some(&goc), xoay).map(|v| v.map(|v| v.dumps().unwrap()))
        };
        let g = "[[0, 0.1], [1, 0.05], [0.98765, 1], [0.0, 1.0]]";
        assert_eq!(ra(g, 0).unwrap().unwrap(), "[[0, 0.1], [1, 0.05], [0.9877, 1], [0.0, 1.0]]");
        assert_eq!(ra(g, 90).unwrap().unwrap(), "[[0.0, 0.0], [0.9, 0], [0.95, 1], [0, 0.9877]]");
        assert_eq!(ra(g, 180).unwrap().unwrap(), "[[0.0123, 0], [1.0, 0.0], [1, 0.9], [0, 0.95]]");
        assert_eq!(ra(g, 270).unwrap().unwrap(), "[[0.05, 0], [1, 0.0123], [1.0, 1.0], [0.1, 1]]");
        assert_eq!(ra("null", 90).unwrap(), None);
        assert_eq!(ra("[]", 90).unwrap(), None);
        assert!(ra("[[0, 1]]", 0).is_err() && ra(r#"{"a": 1}"#, 0).is_err());
    }
}
