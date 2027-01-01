//! `NguonCsdl` của routers/tien_do_bao_cao_ngay.py: nguồn số liệu của báo cáo ngày đọc từ CSDL, cho phần tính ở crate `bao_cao_ngay`
//! (trait [`Nguon`]). Đọc bằng chính `tien_do::doc` của trang Tiến độ (thôn, quy đổi tờ, sổ theo dõi, quy chủ đã ghép, phan_loai_thua,
//! phiên OCR, sổ bàn giao — bản Python cũng dùng các hàm đọc của routers/tien_do.py) cộng dòng bảng ra_soat.xlsx; phần ghép chạy đồng bộ
//! trong [`NguonCsdl::dung`] (V không qua điểm chờ), trait chỉ trả lại kết quả đã ghép.

use std::collections::HashSet;

use bao_cao_ngay::bang::GiaTri;
use bao_cao_ngay::khop_sheet_tdp;
use bao_cao_ngay::so_lieu::{DongRaSoat, HoSo, Nguon, PhienB1, ThuaB1, gop_ho_so};
use loi::chu::nfc;
use loi::gia::{Tu, V};
use loi::ma::khoa_ma_ho_so;
use loi::py;
use loi::thon::{Nhom, ThonCu};
use loi::ui_core::o::{self, Dict};
use loi::ui_core::tien_do as td;
use sqlx::{PgConnection, Row};

use super::super::ban_do::json::{self, J};
use super::super::tien_do::{self, Tho, tu_hoac};
use crate::loi_api::{Kq, Loi};

/// COT_HO_SO[2:] của scripts/bao_cao_ngay.py
const COT_HO_SO: [&str; 6] = ["C", "T", "U", "V", "W", "Z"];
const BANG_RA_SOAT: &str = "ra_soat.xlsx";

fn nhuong<T>(vi: &'static str) -> Kq<T> {
    Err(Loi::Nhuong(vi))
}

/// Lỗi của lõi `loi` (dạng lạ): Python trả lời.
fn n<T>(r: loi::Kq<T>) -> Kq<T> {
    r.map_err(|_| Loi::Nhuong("lõi báo cáo ngày nhường"))
}

/// Dữ liệu thô đọc từ CSDL (gửi được qua điểm chờ).
pub struct ThoNguon {
    t: Tho,
    /// ra_soat_dong của bảng ra_soat.xlsx mọi phiên OCR: (id phiên, mã hồ sơ, trạng thái, cột COT_HO_SO) theo id
    ra_soat: Vec<(i64, String, String, Vec<Option<String>>)>,
}

pub async fn doc(kn: &mut PgConnection, id: i64) -> Kq<ThoNguon> {
    let t = tien_do::doc(&mut *kn, id).await?;
    let ids: Vec<i64> = t.phien_ocr.iter().map(|p| p.0).collect();
    let mut ra_soat = Vec::new();
    if !ids.is_empty() {
        let mut q = sqlx::query(
            "SELECT phien_ocr_id, ma_ho_so, trang_thai, gia_tri ->> $3, gia_tri ->> $4, gia_tri ->> $5, gia_tri ->> $6, gia_tri ->> $7,
                    gia_tri ->> $8
               FROM ra_soat_dong WHERE phien_ocr_id = ANY($1) AND bang = $2 ORDER BY id",
        )
        .bind(&ids)
        .bind(BANG_RA_SOAT);
        for c in COT_HO_SO {
            q = q.bind(c);
        }
        for r in q.fetch_all(&mut *kn).await? {
            let cot = (3..3 + COT_HO_SO.len())
                .map(|i| r.try_get::<Option<String>, _>(i))
                .collect::<Result<Vec<_>, _>>()?;
            ra_soat.push((r.try_get(0)?, r.try_get(1)?, r.try_get(2)?, cot));
        }
    }
    Ok(ThoNguon { t, ra_soat })
}

/// Nguồn đã ghép, dùng trong phần tính đồng bộ.
pub struct NguonCsdl {
    thon: Vec<String>,
    to_thon: Nhom,
    thon_cu: ThonCu,
    quy_doi: Option<V>,
    so_ban_giao: Option<HashSet<String>>,
    thua_b1: Vec<PhienB1>,
    ho_so: Vec<HoSo>,
}

/// Danh sách tờ (chữ) của cột JSON; dạng khác → nhường.
fn ds_to(v: &J) -> Kq<Vec<String>> {
    match v {
        J::Ds(d) => d
            .iter()
            .map(|x| match x {
                J::Chu(s) => Ok(s.to_string()),
                _ => nhuong("tờ không phải chữ"),
            })
            .collect(),
        _ => nhuong("tờ không phải danh sách"),
    }
}

/// `bool(v)` của một giá trị JSON.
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

fn dat<T>(ds: &mut Vec<(String, T)>, k: &str, v: T) {
    match ds.iter_mut().find(|x| x.0 == k) {
        Some(x) => x.1 = v,
        None => ds.push((k.to_string(), v)),
    }
}

/// Cột thon_cu (ThonCuGiuThuTu: [{"ten", "to"}] → {thôn cũ: [tờ]}; dạng dict cũ giữ nguyên).
fn thon_cu_cot(v: &J) -> Kq<Nhom> {
    let mut ra = Nhom::new();
    match v {
        J::Ds(ds) => {
            for x in ds {
                let (Some(J::Chu(ten)), Some(to)) = (x.lay("ten"), x.lay("to")) else {
                    return nhuong("thôn cũ dạng lạ");
                };
                dat(&mut ra, ten, ds_to(to)?);
            }
        }
        J::Tu(t) => {
            for (k, to) in t {
                dat(&mut ra, k, ds_to(to)?);
            }
        }
        x if !co(x) => {}
        _ => return nhuong("thôn cũ dạng lạ"),
    }
    Ok(ra)
}

impl NguonCsdl {
    pub fn dung(tho: &ThoNguon) -> Kq<NguonCsdl> {
        let t = &tho.t;
        let (mut to_thon, mut thon_cu) = (Nhom::new(), ThonCu::new());
        for (ten, to, cu) in &t.thon {
            if co(to) {
                dat(&mut to_thon, ten, ds_to(to)?);
            }
            if co(cu) {
                dat(&mut thon_cu, ten, thon_cu_cot(cu)?);
            }
        }
        let quy_doi = match &t.quy_doi {
            J::Rong => None,
            j @ J::Tu(_) => Some(j.v()),
            _ => return nhuong("bảng quy đổi tờ không phải dict"),
        };
        let so_ban_giao = (!t.so_bg.is_empty()).then(|| t.so_bg.iter().map(|(ma, _, _)| khoa_ma_ho_so(ma)).collect());
        Ok(NguonCsdl {
            thon: t.thon.iter().map(|x| x.0.clone()).collect(),
            to_thon,
            thon_cu,
            quy_doi,
            so_ban_giao,
            thua_b1: thua_buoc1(t)?,
            ho_so: ho_so_ra_soat(tho)?,
        })
    }

    /// Nguồn nhìn theo file báo cáo đang có: `danh_sach_thon` chưa khai thôn thì lấy tên các sheet của file.
    pub(crate) fn theo_file<'a>(&'a self, cac_sheet: &'a [String]) -> NguonTheoFile<'a> {
        NguonTheoFile { ng: self, cac_sheet }
    }
}

/// [`NguonCsdl`] kèm tên sheet của file báo cáo đang có, cho một lượt tính theo file đó.
pub struct NguonTheoFile<'a> {
    ng: &'a NguonCsdl,
    cac_sheet: &'a [String],
}

/// (TDP, mã phiên Bước 1)
type TdpPhien<'a> = (&'a str, &'a str);

/// `NguonCsdl.thua_buoc1`: mỗi (TDP, phiên) của phan_loai_thua → thửa như `dem_phan_loai_dong(…, thua)`; tờ 3 cấp trống thì theo dòng
/// cùng Mã tờ-thửa của sổ theo dõi.
fn thua_buoc1(t: &Tho) -> Kq<Vec<PhienB1>> {
    let (_, thua_so) = tien_do::so_theo_doi(t)?;
    let thua_so = o::muc_luc(&thua_so);
    let mut nhom: Vec<(TdpPhien, Dict<Vec<V>>)> = Vec::new();
    for (tdp, ma_phien, ma, cot) in &t.b1 {
        let o_v = |i: usize| cot.get(i).cloned().flatten().map_or(V::Rong, V::Chu);
        let ma_n = nfc(ma);
        let nk = match t.moi.lay(&ma_n) {
            Some(x) => Tu(vec![(std::borrow::Cow::Owned(ma_n), x.v())]),
            None => Tu::default(),
        };
        let mut d = n(td::dong_phan_loai(&V::Chu(ma.clone()), &o_v(1), &o_v(2), &o_v(3), &o_v(4), &nk))?;
        if let V::Bo(p) = &mut d
            && let [m, _, xa3, to3] = p.as_mut_slice()
            && !to3.co()
            && let Some(s) = m.chu().and_then(|m| thua_so.get(m)).filter(|s| s.co())
        {
            *xa3 = n(s.o("xa3"))?.clone();
            *to3 = n(s.o("to3"))?.clone();
        }
        let k = (tdp.as_str(), ma_phien.as_str());
        let i = match nhom.iter().position(|x| x.0 == k) {
            Some(i) => i,
            None => {
                nhom.push((k, Dict::default()));
                nhom.len() - 1
            }
        };
        let sheet = cot.first().cloned().flatten().unwrap_or_default();
        if let Some(x) = nhom.get_mut(i) {
            x.1.mac_dinh(&sheet, Vec::new).push(d);
        }
    }
    let mut ra = Vec::with_capacity(nhom.len());
    for ((tdp, _), theo_sheet) in nhom {
        let theo_sheet = Tu(theo_sheet
            .ds
            .into_iter()
            .map(|(k, v)| (std::borrow::Cow::Owned(k), V::Ds(v)))
            .collect());
        let (_, thua) = n(td::dem_phan_loai_dong(&theo_sheet))?;
        let V::Tu(thua) = thua else {
            return nhuong("thửa Bước 1 không phải dict");
        };
        let mut ds = Vec::with_capacity(thua.0.len());
        for (ma, x) in thua.0 {
            let V::Tu(x) = x else {
                return nhuong("thửa Bước 1 dạng lạ");
            };
            let chu = |k: &str| match x.lay(k) {
                Some(V::Chu(s)) => Ok(s.clone()),
                _ => nhuong("thửa Bước 1 dạng lạ"),
            };
            ds.push((
                ma.to_string(),
                ThuaB1 {
                    nhom: Some(chu("nhom")?),
                    can: x.lay("can").is_some_and(V::co),
                    quy: x.lay("quy").is_some_and(V::co),
                    to3: chu("to3")?,
                },
            ));
        }
        ra.push((tdp.to_string(), ds));
    }
    Ok(ra)
}

/// `NguonCsdl.ho_so_ra_soat`: dòng bảng ra_soat.xlsx của mọi phiên OCR (theo tên phiên casefold, rồi thứ tự dòng) qua `gop_ho_so`.
fn ho_so_ra_soat(tho: &ThoNguon) -> Kq<Vec<HoSo>> {
    let mut ds: Vec<&(i64, String, J, J, String)> = tho.t.phien_ocr.iter().collect();
    ds.sort_by_cached_key(|p| py::casefold(&p.1)); // sorted ổn định như bản Python
    let mut dong: Vec<DongRaSoat> = Vec::new();
    for (pid, ma, tk, mf, _) in ds {
        let thon = n(td::don_vi_cua_phien(ma, &json::tu_v(tu_hoac(tk)?), &json::tu_v(tu_hoac(mf)?)))?;
        for (_, ma_ho_so, tt, cot) in tho.ra_soat.iter().filter(|r| r.0 == *pid) {
            let mut o = vec![
                ("ma".to_string(), GiaTri::Chu(ma_ho_so.clone())),
                ("tt".to_string(), GiaTri::Chu(tt.clone())),
            ];
            for (k, v) in COT_HO_SO.iter().zip(cot) {
                o.push(((*k).to_string(), v.clone().map_or(GiaTri::Rong, GiaTri::Chu)));
            }
            dong.push((ma.clone(), thon.clone(), o));
        }
    }
    n(gop_ho_so(&dong))
}

impl Nguon for NguonCsdl {
    type NhatKy = ();

    fn to_thon(&self) -> loi::Kq<Nhom> {
        Ok(self.to_thon.clone())
    }

    fn thon_cu(&self) -> loi::Kq<ThonCu> {
        Ok(self.thon_cu.clone())
    }

    fn quy_doi_to(&self) -> loi::Kq<Option<V>> {
        Ok(self.quy_doi.clone())
    }

    fn so_ban_giao(&self) -> loi::Kq<Option<HashSet<String>>> {
        Ok(self.so_ban_giao.clone())
    }

    fn doc_nhat_ky(&self) -> loi::Kq<()> {
        Ok(())
    }

    fn thua_buoc1(&self, _: &()) -> loi::Kq<Vec<PhienB1>> {
        Ok(self.thua_b1.clone())
    }

    fn ho_so_ra_soat(&self) -> loi::Kq<Vec<HoSo>> {
        Ok(self.ho_so.clone())
    }

    /// Thôn / TDP đã khai của địa bàn.
    fn danh_sach_thon(&self) -> loi::Kq<Vec<String>> {
        Ok(self.thon.clone())
    }
}

impl Nguon for NguonTheoFile<'_> {
    type NhatKy = ();

    fn to_thon(&self) -> loi::Kq<Nhom> {
        self.ng.to_thon()
    }

    fn thon_cu(&self) -> loi::Kq<ThonCu> {
        self.ng.thon_cu()
    }

    fn quy_doi_to(&self) -> loi::Kq<Option<V>> {
        self.ng.quy_doi_to()
    }

    fn so_ban_giao(&self) -> loi::Kq<Option<HashSet<String>>> {
        self.ng.so_ban_giao()
    }

    fn doc_nhat_ky(&self) -> loi::Kq<()> {
        self.ng.doc_nhat_ky()
    }

    fn thua_buoc1(&self, nhat_ky: &()) -> loi::Kq<Vec<PhienB1>> {
        self.ng.thua_buoc1(nhat_ky)
    }

    fn ho_so_ra_soat(&self) -> loi::Kq<Vec<HoSo>> {
        self.ng.ho_so_ra_soat()
    }

    /// Thôn / TDP của địa bàn; chưa khai thì tên các sheet của file báo cáo đã có.
    fn danh_sach_thon(&self) -> loi::Kq<Vec<String>> {
        if self.ng.thon.is_empty() {
            Ok(khop_sheet_tdp(self.cac_sheet)?.0.into_iter().map(|(_, t)| t).collect())
        } else {
            Ok(self.ng.thon.clone())
        }
    }
}
