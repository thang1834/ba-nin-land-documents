//! routers/lich_su.py — khôi phục từ lịch sử của trang Rà soát OCR: đặt ô về trước một lần sửa (POST /ra-soat-dong/{id}/khoi-phuc), thêm lại
//! dòng đã xóa (POST /phien-ocr/{id}/khoi-phuc-dong). Đi đúng đường lưu thường (`ra_soat.rs`: khóa lạc quan, nhật ký, sự kiện, hẹn ghi sổ
//! nền, 423 khi Ép chạy lại); lần khôi phục vào lịch sử với nguồn `khoi_phuc`. Cả một lượt (POST /phien-ocr/{id}/khoi-phuc-luot): gom các lần
//! ghi của lượt theo dòng như bản Python (thứ tự gặp), dòng lượt đó xóa thì thêm lại, ô đã sửa tiếp thì bỏ qua và đếm.

use std::borrow::Cow;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::quy_tac::la_dong_ddk;
use loi::ui_core::ra_soat as rs;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;

use super::ra_soat::{
    GhiDong, SuKien, TraLuu, chan_ep_chay_lai, dong_duoc_sua, ghi_thay_doi, hen_va_cau, hien, ke_hoach_ghi, ma_xa, ra_dong_va_don, tra_tho,
};
use super::than::Than;
use super::{Ghi, NhatKy, Rong, TraLoi};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ra_soat_dong::{self as rd, BanGhi, DOI_TUONG, J, KHONG_COT, PhienOcr, STATUS_CHUA, tho};

const NHUONG: Loi = Loi::Nhuong("lịch sử dạng lạ");
/// lich_su_doc.TEN_RA_SOAT (khóa)
const TEN_RA_SOAT: [&str; 2] = ["trang_thai", "ghi_chu"];
/// lich_su_doc.AN['ra_soat_dong']
const AN: [&str; 4] = ["bang", "ma_dong", "ma_ho_so", "phien_ocr_id"];
/// routers/lich_su.MAX_RESTORE_ROWS: số dòng của một lượt khôi phục được một lần
const LUOT_TOI_DA: i64 = 500;
const CHU_LUOT: super::than::Chu = super::than::Chu {
    it: 1,
    nhieu: 60,
    mau: None,
};

/// Một dòng `lich_su`.
struct LanSua {
    bang: String,
    viec: String,
    ban_ghi_id: Option<i64>,
    phien_ocr_id: Option<i64>,
    nhom: Option<String>,
    ma: Option<String>,
    ma_ho_so: Option<String>,
    truoc: J,
    sau: J,
}

async fn lan_sua(g: &mut Ghi<'_>, id: i64) -> Kq<Option<LanSua>> {
    let r = sqlx::query(
        "SELECT id, bang, viec, ban_ghi_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc::text AS truoc, sau::text AS sau FROM lich_su WHERE id = $1",
    )
    .bind(id)
    .fetch_optional(&mut *g.kn)
    .await?;
    r.as_ref().map(doc_lan_sua).transpose()
}

fn doc_lan_sua(r: &sqlx::postgres::PgRow) -> Kq<LanSua> {
    let jsonb = |cot: &str| -> Kq<J> {
        let s: Option<String> = r.try_get(cot)?;
        Ok(match s {
            None => J::Rong,
            Some(s) => rd::doc_json(&s)?,
        })
    };
    Ok(LanSua {
        bang: r.try_get("bang")?,
        viec: r.try_get("viec")?,
        ban_ghi_id: r.try_get("ban_ghi_id")?,
        phien_ocr_id: r.try_get("phien_ocr_id")?,
        nhom: r.try_get("nhom")?,
        ma: r.try_get("ma")?,
        ma_ho_so: r.try_get("ma_ho_so")?,
        truoc: jsonb("truoc")?,
        sau: jsonb("sau")?,
    })
}

/// `ls.truoc or {}`: dict; giá trị sai (None, rỗng) → {}; đúng mà không phải dict → nhường.
fn dict(v: &J) -> Kq<&[(Box<str>, J)]> {
    match v {
        J::Tu(t) => Ok(t),
        J::Rong => Ok(&[]),
        J::Dung(false) | J::So(0) => Ok(&[]),
        J::Chu(s) if s.is_empty() => Ok(&[]),
        J::Ds(d) if d.is_empty() => Ok(&[]),
        _ => Err(NHUONG),
    }
}

fn lay<'a>(d: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    d.iter().find(|(x, _)| x.as_ref() == k).map(|(_, v)| v)
}

/// `a == b` của Python trên giá trị JSON (1 == 1.0 == True, dict không kể thứ tự).
fn bang(a: &J, b: &J) -> bool {
    #[allow(clippy::cast_precision_loss)]
    let so = |v: &J| match v {
        J::Dung(x) => Some(f64::from(u8::from(*x))),
        J::So(n) => Some(*n as f64),
        J::Thuc(x) => Some(*x),
        _ => None,
    };
    match (a, b) {
        (J::So(x), J::So(y)) => x == y,
        (J::Rong, J::Rong) => true,
        (J::Chu(x), J::Chu(y)) => x == y,
        (J::Ds(x), J::Ds(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| bang(p, q)),
        (J::Tu(x), J::Tu(y)) => x.len() == y.len() && x.iter().all(|(k, v)| lay(y, k).is_some_and(|w| bang(v, w))),
        _ => matches!((so(a), so(b)), (Some(x), Some(y)) if x == y),
    }
}

/// lich_su_doc.bang_nhau: bằng nhau, hoặc cùng là trống (None / '').
fn bang_nhau(a: Option<&J>, b: Option<&J>) -> bool {
    let (a, b) = (a.unwrap_or(&J::Rong), b.unwrap_or(&J::Rong));
    let trong = |v: &J| matches!(v, J::Rong) || matches!(v, J::Chu(s) if s.is_empty());
    bang(a, b) || (trong(a) && trong(b))
}

/// lich_su_doc.gia_tri_tho: ô người sửa được của một dòng, dạng như truoc / sau của lich_su.
fn gia_tri_tho(bg: &BanGhi) -> Kq<Vec<(Box<str>, J)>> {
    let J::Tu(t) = &bg.gia_tri else { return Err(NHUONG) };
    let mut ra = t.clone();
    for (k, v) in [("trang_thai", &bg.trang_thai), ("ghi_chu", &bg.ghi_chu)] {
        let v = J::Chu(v.as_str().into());
        match ra.iter_mut().find(|(x, _)| x.as_ref() == k) {
            Some(x) => x.1 = v,
            None => ra.push((k.into(), v)),
        }
    }
    Ok(ra)
}

/// routers/lich_su._restorable_columns: cột của lần sửa đặt lại được trên dòng (C của dòng đơn luôn tự tính nên bỏ).
fn cot_khoi_phuc(bg: &BanGhi, ls: &LanSua) -> Kq<Vec<&'static str>> {
    let don = la_dong_ddk(&rd::dong(bg)?)?;
    let (truoc, sau) = (dict(&ls.truoc)?, dict(&ls.sau)?);
    Ok(rd::cot_ra_soat()
        .into_iter()
        .map(|x| x.0)
        .filter(|c| lay(truoc, c).is_some() || lay(sau, c).is_some())
        .filter(|c| !(don && *c == "C"))
        .collect())
}

/// routers/lich_su._raw_changes: giá trị thô của các ô sẽ đặt → thay đổi (dòng đơn: C theo V / W như lưu thường) → lệnh ghi.
fn ke_hoach_tho(bg: &BanGhi, ma_xa: &str, dat: &[(&str, J)], vang_lai: &[String]) -> Kq<Option<GhiDong>> {
    tokio::task::block_in_place(|| {
        let goc = rd::dong(bg)?;
        let mut vals = Tu::default();
        for (c, v) in dat.iter().filter(|x| !TEN_RA_SOAT.contains(&x.0)) {
            vals.0.push((Cow::Owned((*c).to_string()), rd::giai_ma(Some(v))?));
        }
        if la_dong_ddk(&goc)? {
            vals.0.retain(|(k, _)| k != "C");
            let c = rs::c_dong_don(&vals, &goc, ma_xa)?;
            vals.0.push(("C".into(), V::Chu(c)));
        }
        let lay_dat = |k: &str| dat.iter().find(|x| x.0 == k).map(|x| &x.1);
        let trang_thai = match lay_dat("trang_thai") {
            Some(J::Chu(s)) if !s.is_empty() => s.to_string(),
            Some(J::Chu(_) | J::Rong) | None => bg.trang_thai.clone(),
            Some(_) => return Err(NHUONG),
        };
        let ghi_chu = match lay_dat("ghi_chu") {
            None => bg.ghi_chu.clone(),
            Some(J::Chu(s)) => s.to_string(),
            Some(J::Rong) => String::new(),
            Some(_) => return Err(NHUONG),
        };
        let doi = rs::tinh_thay_doi(&goc, &vals, &V::Chu(trang_thai), &V::Chu(ghi_chu))?;
        if doi.0.is_empty() {
            return Ok(None);
        }
        Ok(Some(ke_hoach_ghi(bg, &doi, vang_lai)?))
    })
}

/// lich_su.dat(phien, nguon='khoi_phuc'): lần khôi phục vào lịch sử với nguồn riêng (cùng lượt, cùng người).
async fn nguon_khoi_phuc(g: &mut Ghi<'_>) -> Kq<()> {
    sqlx::query("SELECT set_config('banin.nguon', 'khoi_phuc', true)")
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// Một ô đã sửa tiếp sau lần đó (409 o_da_sua_tiep).
#[derive(Serialize)]
struct Lech {
    cot: &'static str,
    ten: &'static str,
    hien_tai: String,
    sau: String,
}

/// POST /api/v1/ra-soat-dong/{id}/khoi-phuc
pub async fn khoi_phuc_o(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let pb = t.so("phien_ban", i64::MIN, i64::MAX);
    let phien_ban = t.bat_buoc("phien_ban", pb);
    let ls_id = t.so("lich_su_id", i64::MIN, i64::MAX);
    let ls_id = t.bat_buoc("lich_su_id", ls_id);
    let o = match Than::hay_rong(t.ds_chu("o")).flatten() {
        Some(ds) if ds.len() > 100 => {
            t.sai("o");
            None
        }
        x => x,
    };
    let dy = t.co_khong("dong_y");
    let dong_y = t.mac_dinh("dong_y", dy, false);
    t.xong()?;
    let (bg, po) = match dong_duoc_sua(g, id).await? {
        Ok(x) => x,
        Err(tl) => return Ok(tl),
    };
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ls = lan_sua(g, ls_id).await?.filter(|ls| {
        ls.bang == DOI_TUONG
            && ls.viec == "sua"
            && ls.phien_ocr_id == Some(po.id)
            && (ls.ban_ghi_id == Some(bg.id) || (ls.ma.as_deref() == Some(&bg.ma_dong) && ls.nhom.as_deref() == Some(&bg.bang)))
    });
    let Some(ls) = ls else {
        return Err(khong_co("Không có lần sửa này của dòng — đọc lại lịch sử."));
    };
    let duoc = tokio::task::block_in_place(|| cot_khoi_phuc(&bg, &ls))?;
    if duoc.is_empty() || o.iter().flatten().any(|c| !duoc.contains(&c.as_str())) {
        let cau = if duoc.is_empty() {
            "Lần sửa đó không có ô nào khôi phục được."
        } else {
            "Có ô không thuộc lần sửa đó."
        };
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            cau,
            Some(("truong", "o".into())),
        ));
    }
    let cot: Vec<&'static str> = match &o {
        None => duoc,
        Some(o) => duoc.into_iter().filter(|c| o.iter().any(|x| x == c)).collect(),
    };
    let (truoc, sau, hien_tho) = (dict(&ls.truoc)?, dict(&ls.sau)?, gia_tri_tho(&bg)?);
    let ten = rd::cot_ra_soat();
    let mut lech = Vec::new();
    for c in &cot {
        let h = lay(&hien_tho, c);
        if !bang_nhau(h, lay(sau, c)) && !bang_nhau(h, lay(truoc, c)) {
            lech.push(Lech {
                cot: c,
                ten: ten.iter().find(|x| x.0 == *c).map_or("", |x| x.1),
                hien_tai: rd::hien_o(c, h.unwrap_or(&J::Rong))?,
                sau: rd::hien_o(c, lay(sau, c).unwrap_or(&J::Rong))?,
            });
        }
    }
    if !lech.is_empty() && !dong_y && phien_ban == i64::from(bg.phien_ban) {
        #[derive(Serialize)]
        struct Than409<'a> {
            loi: String,
            ma: &'a str,
            o: &'a [Lech],
        }
        let ten_lech: Vec<&str> = lech.iter().map(|x| x.ten).collect();
        let loi = format!(
            "{} ô đã được sửa tiếp sau lần đó ({}) — khôi phục sẽ bỏ giá trị đang có.",
            lech.len(),
            ten_lech.join(", ")
        );
        let than = serde_json::to_vec(&Than409 {
            loi,
            ma: "o_da_sua_tiep",
            o: &lech,
        })
        .map_err(|_| NHUONG)?;
        return Ok(tra_tho(StatusCode::CONFLICT, than, true));
    }
    nguon_khoi_phuc(g).await?;
    let dat: Vec<(&str, J)> = cot.iter().map(|c| (*c, lay(truoc, c).cloned().unwrap_or(J::Rong))).collect();
    // routers/lich_su._absent_columns: cột đặt về trống mà trước lần sửa bảng không có
    let vang: Vec<&str> = match lay(truoc, KHONG_COT) {
        None => Vec::new(),
        Some(J::Ds(d)) => d.iter().filter_map(J::chu).collect(),
        Some(_) => return Err(NHUONG),
    };
    let vang_lai: Vec<String> = dat
        .iter()
        .filter(|(c, v)| matches!(v, J::Rong) && vang.contains(c))
        .map(|(c, _)| (*c).to_string())
        .collect();
    let ma_xa = ma_xa(g, po.dia_ban_id).await?;
    let Some(kh) = ke_hoach_tho(&bg, &ma_xa, &dat, &vang_lai)? else {
        let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
        let (dong, _) = ra_dong_va_don(hien(&bg, &cung), &cung)?;
        let so_nen = rd::cau_so_nen(&mut *g.kn, &po, &bg.bang).await?;
        let than = TraLuu {
            khong_doi: true,
            thong_bao: "Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.",
            dong: &dong,
            so_nen,
            da_hen_so_nen: false,
        };
        return g.tra_lap(&lap, StatusCode::OK, &than).await;
    };
    let bg = match ghi_thay_doi(g, &bg, &po, phien_ban, kh).await? {
        Ok(b) => b,
        Err(tl) => return Ok(tl),
    };
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
    let bg = hien(&bg, &cung).clone();
    let (dong, _) = ra_dong_va_don(&bg, &cung)?;
    g.phat("sua", DOI_TUONG, bg.id, po.dia_ban_id, &SuKien::moi(&bg, Some(&dong)))
        .await?;
    let (da_hen, so_nen) = hen_va_cau(g, &po, &bg.bang, &bg.trang_thai).await?;
    let tb = format!("Đã khôi phục {} ô của {}", cot.len(), bg.ma_dong);
    let than = TraLuu {
        khong_doi: false,
        thong_bao: &tb,
        dong: &dong,
        so_nen,
        da_hen_so_nen: da_hen,
    };
    g.tra_lap(&lap, StatusCode::OK, &than).await
}

/// lich_su_doc.phan_dong: truoc của lần xóa → (gia_tri, may, trang_thai, ghi_chu) để thêm lại đúng như lúc xóa.
fn phan_dong(ls: &LanSua) -> Kq<(String, String, String, String)> {
    let t = dict(&ls.truoc)?;
    let chu = |k: &str, mac: &str| -> Kq<String> {
        Ok(match lay(t, k) {
            Some(J::Chu(s)) if !s.is_empty() => s.to_string(),
            Some(J::Chu(_) | J::Rong) | None => mac.to_string(),
            Some(_) => return Err(NHUONG),
        })
    };
    let (trang_thai, ghi_chu) = (chu("trang_thai", STATUS_CHUA)?, chu("ghi_chu", "")?);
    let (mut gia_tri, mut may) = (Tu::default(), Tu::default());
    for (k, v) in t
        .iter()
        .filter(|(k, _)| !TEN_RA_SOAT.contains(&k.as_ref()) && !AN.contains(&k.as_ref()))
    {
        let dich = if rs::DATA_COLUMNS.iter().any(|x| x.0 == k.as_ref()) {
            &mut gia_tri
        } else {
            &mut may
        };
        dich.0.push((Cow::Owned(k.to_string()), v.v()));
    }
    Ok((rd::chu_json(&V::Tu(gia_tri))?, rd::chu_json(&V::Tu(may))?, trang_thai, ghi_chu))
}

/// POST /api/v1/phien-ocr/{id}/khoi-phuc-dong
pub async fn khoi_phuc_dong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra<'a> {
        thong_bao: String,
        dong: &'a RawValue,
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ls_id = t.so("lich_su_id", i64::MIN, i64::MAX);
    let ls_id = t.bat_buoc("lich_su_id", ls_id);
    t.xong()?;
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let ls = lan_sua(g, ls_id)
        .await?
        .filter(|ls| ls.bang == DOI_TUONG && ls.viec == "xoa" && ls.phien_ocr_id == Some(po.id));
    let Some(ls) = ls else {
        return Err(khong_co("Không có dòng đã xóa này ở phiên — đọc lại lịch sử."));
    };
    if let Some(tl) = chan_ep_chay_lai(g, &po, ls.nhom.as_deref().unwrap_or_default()).await? {
        return Ok(tl);
    }
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    nguon_khoi_phuc(g).await?;
    let Some(bg) = them_lai(g, &po, &ls).await? else {
        let cau = format!("Dòng {} đang có trong bảng — không thêm lại.", ls.ma.as_deref().unwrap_or_default());
        return Err(api(StatusCode::CONFLICT, "da_co", &cau, None));
    };
    xong(g, &po, &[("them", bg.clone())]).await?;
    let cung = rd::cung_ho_so(&mut *g.kn, &bg, false).await?;
    let (dong, _) = ra_dong_va_don(hien(&bg, &cung), &cung)?;
    let than = Ra {
        thong_bao: format!("Đã thêm lại dòng {}", bg.ma_dong),
        dong: &dong,
    };
    g.tra_lap(&lap, StatusCode::CREATED, &than).await
}

/// routers/lich_su._restore_deleted_row: thêm lại dòng đã xóa đúng như lúc xóa → bản ghi; None khi mã dòng đã có trong bảng.
async fn them_lai(g: &mut Ghi<'_>, po: &PhienOcr, ls: &LanSua) -> Kq<Option<BanGhi>> {
    let (Some(bang), Some(ma_dong), Some(ma_ho_so)) = (&ls.nhom, &ls.ma, &ls.ma_ho_so) else {
        return Err(NHUONG);
    };
    let (gia_tri, may, trang_thai, ghi_chu) = phan_dong(ls)?;
    let moi: Option<i64> = sqlx::query_scalar(
        "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, gia_tri, may, trang_thai, ghi_chu)
         VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb, $7, $8) ON CONFLICT (phien_ocr_id, bang, ma_dong) DO NOTHING RETURNING id",
    )
    .bind(po.id)
    .bind(bang)
    .bind(ma_dong)
    .bind(ma_ho_so)
    .bind(&gia_tri)
    .bind(&may)
    .bind(&trang_thai)
    .bind(&ghi_chu)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(moi) = moi else { return Ok(None) };
    let bg = rd::mot(&mut *g.kn, moi).await?.ok_or(NHUONG)?;
    let anh = tho(rd::chu_json(&bg.anh())?)?;
    g.nhat_ky(NhatKy::<Rong, _> {
        hanh_dong: "them",
        doi_tuong: DOI_TUONG,
        doi_tuong_id: Some(bg.id.to_string()),
        truoc: None,
        sau: Some(anh),
        dia_ban_id: Some(po.dia_ban_id),
    })
    .await?;
    Ok(Some(bg))
}

/// routers/lich_su._publish_restore: sự kiện cho các dòng vừa đổi [(loại, bản ghi)] theo từng bảng (tên bảng tăng dần), rồi hẹn ghi sổ nền các bảng đó với
/// mỗi trạng thái khác Chưa kiểm (thứ tự các trạng thái không đổi kết quả: lần đầu tạo việc, lần sau dời giờ cùng một mốc).
async fn xong(g: &mut Ghi<'_>, po: &PhienOcr, doi: &[(&str, BanGhi)]) -> Kq<()> {
    let mut cac_bang: Vec<&str> = doi.iter().map(|(_, b)| b.bang.as_str()).collect();
    cac_bang.sort_unstable();
    cac_bang.dedup();
    for bang in cac_bang {
        let cua: Vec<&(&str, BanGhi)> = doi.iter().filter(|(_, b)| b.bang == bang).collect();
        for (loai, bg) in &cua {
            let cung = rd::cung_ho_so(&mut *g.kn, bg, false).await?;
            let (dong, _) = ra_dong_va_don(hien(bg, &cung), &cung)?;
            g.phat(loai, DOI_TUONG, bg.id, po.dia_ban_id, &SuKien::moi(bg, Some(&dong))).await?;
        }
        let mut tt: Vec<&str> = cua
            .iter()
            .map(|(_, b)| b.trang_thai.as_str())
            .filter(|t| *t != STATUS_CHUA)
            .collect();
        tt.sort_unstable();
        tt.dedup();
        for t in tt {
            hen_va_cau(g, po, bang, t).await?;
        }
    }
    Ok(())
}

/// Ô của một dòng trong lượt: (cột, trước lượt, sau lượt).
type OLuot = Vec<(&'static str, J, J)>;

/// Ô sẽ đặt của một dòng: (cột, giá trị thô).
type Dat = Vec<(&'static str, J)>;

/// Phần tính (đồng bộ) của một dòng trong lượt: các ô (trước / sau cả lượt) → (ô sẽ đặt, cột về vắng, số ô đã sửa tiếp).
fn tinh_dong_luot(bg: &BanGhi, lan: &[&LanSua]) -> Kq<(Dat, Vec<String>, usize)> {
    tokio::task::block_in_place(|| {
        let mut o: OLuot = Vec::new();
        for ls in lan.iter().filter(|ls| ls.viec == "sua") {
            let (truoc, sau) = (dict(&ls.truoc)?, dict(&ls.sau)?);
            for c in cot_khoi_phuc(bg, ls)? {
                let moi = lay(sau, c).cloned().unwrap_or(J::Rong);
                match o.iter_mut().find(|x| x.0 == c) {
                    Some(x) => x.2 = moi,
                    None => o.push((c, lay(truoc, c).cloned().unwrap_or(J::Rong), moi)),
                }
            }
        }
        let hien_tho = gia_tri_tho(bg)?;
        let mut dat = Vec::new();
        let mut bo_qua = 0;
        for (c, cu, sau) in o {
            let h = lay(&hien_tho, c);
            if !bang_nhau(h, Some(&cu)) && !bang_nhau(h, Some(&sau)) {
                bo_qua += 1;
            }
            if bang_nhau(h, Some(&sau)) && !bang_nhau(Some(&cu), Some(&sau)) {
                dat.push((c, cu));
            }
        }
        // routers/lich_su._absent_columns(dat, lan)
        let mut vang: Vec<&str> = Vec::new();
        for ls in lan {
            match lay(dict(&ls.truoc)?, KHONG_COT) {
                None => {}
                Some(J::Ds(d)) => vang.extend(d.iter().filter_map(J::chu)),
                Some(_) => return Err(NHUONG),
            }
        }
        let vang_lai = dat
            .iter()
            .filter(|(c, v)| matches!(v, J::Rong) && vang.contains(c))
            .map(|(c, _)| (*c).to_string())
            .collect();
        Ok((dat, vang_lai, bo_qua))
    })
}

/// POST /api/v1/phien-ocr/{id}/khoi-phuc-luot
pub async fn khoi_phuc_luot(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        thong_bao: String,
        so_o: usize,
        so_dong: usize,
        them_lai: usize,
        bo_qua_o: usize,
        bo_qua_dong: usize,
        dong_giu: usize,
    }
    /// Khóa gom của một lần ghi: `ls.ban_ghi_id or (ls.nhom, ls.ma)`.
    #[derive(PartialEq)]
    enum Khoa<'a> {
        Id(i64),
        Ma(Option<&'a str>, Option<&'a str>),
    }
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let luot = t.chu("luot", &CHU_LUOT);
    let luot = t.bat_buoc("luot", luot);
    t.xong()?;
    let po = rd::phien_ocr(&mut *g.kn, id)
        .await?
        .ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    g.kiem_quyen(po.dia_ban_id, true).await?;
    let n: i64 = sqlx::query_scalar("SELECT count(*) FROM lich_su WHERE luot = $1 AND bang = $2 AND phien_ocr_id = $3")
        .bind(&luot)
        .bind(DOI_TUONG)
        .bind(po.id)
        .fetch_one(&mut *g.kn)
        .await?;
    if n == 0 {
        return Err(khong_co("Không có lượt này ở phiên — đọc lại lịch sử."));
    }
    if n > LUOT_TOI_DA {
        let cau = format!("Lượt này đổi {n} dòng (tối đa {LUOT_TOI_DA} dòng một lần) — khôi phục từng dòng.");
        return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "luot_qua_lon", &cau, None));
    }
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let ds = sqlx::query(
        "SELECT id, bang, viec, ban_ghi_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc::text AS truoc, sau::text AS sau FROM lich_su
          WHERE luot = $1 AND bang = $2 AND phien_ocr_id = $3 ORDER BY id",
    )
    .bind(&luot)
    .bind(DOI_TUONG)
    .bind(po.id)
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(doc_lan_sua)
    .collect::<Kq<Vec<_>>>()?;
    let ids: Vec<i64> = ds.iter().filter_map(|x| x.ban_ghi_id).collect();
    let ma: Vec<&str> = ds.iter().filter_map(|x| x.ma.as_deref()).collect();
    let mut ban_ghi: Vec<BanGhi> = sqlx::query(concat!(
        "SELECT ",
        rd::cot_ban_ghi!(),
        " FROM ra_soat_dong WHERE phien_ocr_id = $1 AND (id = ANY($2) OR ma_dong = ANY($3)) ORDER BY id FOR UPDATE"
    ))
    .bind(po.id)
    .bind(&ids)
    .bind(&ma)
    .fetch_all(&mut *g.kn)
    .await?
    .iter()
    .map(BanGhi::doc)
    .collect::<Kq<_>>()?;
    let mut bang_chan: Vec<&str> = ban_ghi.iter().map(|d| d.bang.as_str()).collect();
    bang_chan.extend(ds.iter().filter(|x| x.viec == "xoa").map(|x| x.nhom.as_deref().unwrap_or_default()));
    for bang in bang_chan {
        if let Some(tl) = chan_ep_chay_lai(g, &po, bang).await? {
            return Ok(tl);
        }
    }
    nguon_khoi_phuc(g).await?;
    // các lần ghi của lượt trên từng dòng, theo thứ tự ghi
    let mut theo_dong: Vec<(Khoa, Vec<&LanSua>)> = Vec::new();
    for ls in &ds {
        let k = match ls.ban_ghi_id {
            Some(i) if i != 0 => Khoa::Id(i),
            _ => Khoa::Ma(ls.nhom.as_deref(), ls.ma.as_deref()),
        };
        match theo_dong.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1.push(ls),
            None => theo_dong.push((k, vec![ls])),
        }
    }
    let ma_dong_co = |ban_ghi: &[BanGhi], nhom: Option<&str>, ma: Option<&str>| {
        ban_ghi
            .iter()
            .rposition(|d| Some(d.bang.as_str()) == nhom && Some(d.ma_dong.as_str()) == ma)
    };
    let (mut so_o, mut bo_qua_o, mut bo_qua_dong, mut dong_giu) = (0, 0, 0, 0);
    let mut tho_dong: Vec<(i64, Dat, Vec<String>)> = Vec::new();
    let mut them_ids: Vec<i64> = Vec::new();
    for (_, lan) in &theo_dong {
        let (Some(dau), Some(cuoi)) = (lan.first(), lan.last()) else {
            continue;
        };
        let mut vt = cuoi
            .ban_ghi_id
            .and_then(|i| ban_ghi.iter().position(|d| d.id == i))
            .or_else(|| ma_dong_co(&ban_ghi, cuoi.nhom.as_deref(), cuoi.ma.as_deref()));
        if dau.viec == "them" {
            // trước lượt chưa có dòng này: giữ nguyên (lượt thêm rồi xóa luôn: không thêm lại)
            dong_giu += usize::from(vt.is_some() && cuoi.viec != "xoa");
            continue;
        }
        if cuoi.viec == "xoa" {
            vt = None;
            if ma_dong_co(&ban_ghi, cuoi.nhom.as_deref(), cuoi.ma.as_deref()).is_none()
                && let Some(bg) = them_lai(g, &po, cuoi).await?
            {
                them_ids.push(bg.id);
                ban_ghi.push(bg);
                vt = Some(ban_ghi.len() - 1);
            }
        }
        let Some(bg) = vt.and_then(|i| ban_ghi.get(i)) else {
            bo_qua_dong += 1;
            continue;
        };
        let (dat, vang_lai, bo_qua) = tinh_dong_luot(bg, lan)?;
        bo_qua_o += bo_qua;
        so_o += dat.len();
        match tho_dong.iter_mut().find(|x| x.0 == bg.id) {
            Some(x) => (x.1, x.2) = (dat, vang_lai),
            None => tho_dong.push((bg.id, dat, vang_lai)),
        }
    }
    let ma_xa = ma_xa(g, po.dia_ban_id).await?;
    ban_ghi.sort_by_key(|b| b.id);
    ban_ghi.dedup_by_key(|b| b.id);
    let mut doi: Vec<(&str, BanGhi)> = Vec::new();
    for bg in ban_ghi {
        let mut co_doi = false;
        let mut bg = bg;
        if let Some((_, dat, vang_lai)) = tho_dong.iter().find(|x| x.0 == bg.id).filter(|x| !x.1.is_empty())
            && let Some(kh) = ke_hoach_tho(&bg, &ma_xa, dat, vang_lai)?
        {
            bg = match ghi_thay_doi(g, &bg, &po, i64::from(bg.phien_ban), kh).await? {
                Ok(b) => b,
                Err(tl) => return Ok(tl),
            };
            co_doi = true;
        }
        let them = them_ids.contains(&bg.id);
        if co_doi || them {
            doi.push((if them { "them" } else { "sua" }, bg));
        }
    }
    xong(g, &po, &doi).await?;
    let so_dong = doi.iter().filter(|x| x.0 == "sua").count();
    let mut phan = Vec::new();
    if so_dong > 0 {
        phan.push(format!("khôi phục {so_o} ô của {so_dong} dòng"));
    }
    if !them_ids.is_empty() {
        phan.push(format!("thêm lại {} dòng", them_ids.len()));
    }
    let mut con = Vec::new();
    if bo_qua_o > 0 {
        con.push(format!("{bo_qua_o} ô đã được sửa tiếp, giữ nguyên"));
    }
    if bo_qua_dong > 0 {
        con.push(format!("{bo_qua_dong} dòng bỏ qua (dòng không còn, hoặc mã dòng đã có)"));
    }
    if dong_giu > 0 {
        con.push(format!("{dong_giu} dòng lượt đó thêm vẫn để lại"));
    }
    let mut tb = if phan.is_empty() {
        "Không có ô nào để khôi phục".to_string()
    } else {
        format!("Đã {}", phan.join(", "))
    };
    if !con.is_empty() {
        tb.push_str(&format!("; {}", con.join("; ")));
    }
    tb.push('.');
    let than = Ra {
        thong_bao: tb,
        so_o,
        so_dong,
        them_lai: them_ids.len(),
        bo_qua_o,
        bo_qua_dong,
        dong_giu,
    };
    g.tra_lap(&lap, StatusCode::OK, &than).await
}
