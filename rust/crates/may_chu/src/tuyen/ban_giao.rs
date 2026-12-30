//! routers/bao_cao.py, ba tuyến đọc của Bước 5 trên máy chủ: GET /phien-ocr/{id}/ban-giao (hồ sơ của bảng rà soát đối chiếu sổ bàn giao),
//! GET /dia-ban/{id}/bao-cao-gom (thẻ "(cả xã)": từng thôn với phiên OCR / đơn ĐKĐĐ đã xong + báo cáo gom đã xuất), GET
//! /dia-ban/{id}/ban-giao-drive (báo cáo của địa bàn đã lên Drive tới đâu — chỉ đọc `kiem.drive`, không gọi Drive).
//!
//! Dòng bảng như Bước 5 đọc (bo_chay.dong_nhu_buoc_5): bản ghi `ra_soat_dong` theo id → dòng bảng (`ra_soat_dong::dong`), mỗi ô dữ liệu qua
//! đúng đường ghi rồi đọc lại của bảng xlsx (`so_sach::ra_soat::gia_tri_ghi` + `xlsx::sach` + `gia_tri_doc` — `review._cell_value`, `sach`,
//! `_norm_read`); dấu nội dung hồ sơ bằng `buoc_5::loc::dau_ho_so` (`ban_giao.content_fingerprints`); tệp GCN / GT của gói hồ sơ chọn theo manifest
//! bằng `buoc_5::ho_so::tep_ho_so` (bo_chay.pdf_ho_so).
//!
//! Nhường Python: bảng có dòng thiếu cột (`may._khong_cot` — bảng cũ, ô lấy giá trị máy đọc trong JSON hồ sơ), dòng / ô dạng lạ, hồ sơ không
//! mã mà sổ có dấu (bản Python lỗi), manifest không phải dict hay đường dẫn tệp dạng lạ (tuyệt đối, có `:` / `\`), `kiem.drive` dạng lạ,
//! tên thôn mà quy tắc mã phiên báo lỗi khác ValueError.

use std::collections::{HashMap, HashSet};
use std::path::{Component, Path};

use buoc_5::ho_so::{TepHoSo, tep_ho_so};
use cau_hinh::phien::{phien_ddk_cua, phien_ocr_cua};
use loi::chu::nfc;
use loi::gia::{Tu, V};
use loi::ma::{khoa_ma_ho_so, ten_thu_muc_ho_so};
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ra_soat_dong::{self as rsd, BANG_MAC_DINH, BanGhi, PhienOcr, cau_ep_chay_lai, ep_chay_lai, phien_ocr};
use super::so_sach::{BAO_CAO_GOM, DaGiao, Dong, cac_bao_cao, cac_bao_cao_ra, doc_so};
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::{dia_ban_duoc_xem, kiem_quyen};

/// routers/bao_cao.MAX_EDITED_CODES
const SO_MA_SUA: usize = 50;
/// review.STATUS_DONE, STATUS_LOAI
const DA: &str = "Đã kiểm";
const LOAI: &str = "Loại bỏ";
/// ban_giao_drive.CHO, XONG, url
const DRIVE_CHO: &str = "cho";
const DRIVE_XONG: &str = "xong";
const DRIVE_URL: &str = "https://drive.google.com/drive/folders/";

fn nhuong<T>(vi: &'static str) -> Kq<T> {
    Err(Loi::Nhuong(vi))
}

// ------------------------------------------------------------------------------------------------------------ dòng bảng như Bước 5
/// bo_chay.dong_nhu_buoc_5: dòng của bảng như Bước 5 đọc từ file xlsx của vùng tạm (thứ tự id bản ghi).
fn dong_nhu_buoc_5(mut ban_ghi: Vec<BanGhi>) -> Kq<Vec<Tu>> {
    ban_ghi.sort_by_key(|b| b.id);
    let mut ra = Vec::with_capacity(ban_ghi.len());
    for b in &ban_ghi {
        if !b.khong_cot()?.is_empty() {
            return nhuong("bảng cũ thiếu cột (ô lấy giá trị máy đọc trong JSON hồ sơ)");
        }
        let mut d = rsd::dong(b)?;
        for (c, _) in so_sach::ra_soat::COT {
            let Some(v) = d.lay(c) else { continue };
            let g = match so_sach::ra_soat::gia_tri_ghi(c, v).map_err(|_| Loi::Nhuong("ô bảng dạng lạ"))? {
                xlsx::GiaTri::Chu(s) => xlsx::GiaTri::Chu(xlsx::sach(&s)),
                g => g,
            };
            let doc = so_sach::ra_soat::gia_tri_doc(c, &g).map_err(|_| Loi::Nhuong("ô bảng dạng lạ"))?;
            d.dat(c, doc);
        }
        ra.push(d);
    }
    Ok(ra)
}

/// Một hồ sơ của bảng đối chiếu sổ bàn giao (routers/bao_cao._table_records).
#[derive(Serialize)]
struct HoSo {
    ma: String,
    so_dong: i64,
    da_kiem: i64,
    loai_bo: i64,
    chua_kiem: i64,
    tinh_trang: &'static str,
    bao_cao: String,
    ngay: String,
    ghi_chu: String,
}

/// `PurePosixPath(p).name`
fn ten_posix(p: &str) -> String {
    p.split('/').rfind(|x| !x.is_empty() && *x != ".").unwrap_or_default().to_string()
}

/// Sổ bàn giao theo khóa mã (ban_giao.latest_by_record — dòng sổ đã theo thứ tự Ghi lúc, lần sau thắng).
fn theo_ma(dong: &[Dong]) -> HashMap<String, &Dong> {
    dong.iter().map(|d| (khoa_ma_ho_so(&d.ma), d)).collect()
}

/// routers/bao_cao._table_records
fn ho_so_cua_bang(ban_ghi: Vec<BanGhi>, so: &HashMap<String, &Dong>) -> Kq<Vec<HoSo>> {
    let dong = dong_nhu_buoc_5(ban_ghi)?;
    let dau = buoc_5::loc::dau_ho_so(&dong).map_err(|_| Loi::Nhuong("dấu nội dung hồ sơ dạng lạ"))?;
    let mut thu_tu: Vec<String> = Vec::new();
    let mut dem: HashMap<String, (i64, i64, i64)> = HashMap::new();
    for d in &dong {
        let (Some(V::Chu(ma)), Some(V::Chu(tt))) = (d.lay("_ma_ho_so"), d.lay("_trang_thai")) else {
            return nhuong("dòng bảng dạng lạ");
        };
        let x = dem.entry(ma.clone()).or_insert_with(|| {
            thu_tu.push(ma.clone());
            (0, 0, 0)
        });
        x.0 += 1;
        x.1 += i64::from(tt == DA);
        x.2 += i64::from(tt == LOAI);
    }
    let mut ra = Vec::with_capacity(thu_tu.len());
    for ma in thu_tu {
        let (so_dong, da_kiem, loai_bo) = dem[&ma];
        let chua_kiem = so_dong - da_kiem - loai_bo;
        let s = so.get(&khoa_ma_ho_so(&ma)).copied();
        let tinh_trang = match s {
            Some(s) if !s.dau.is_empty() => match dau.lay(&ma) {
                Some(d) if *d == s.dau => "da_ban_giao",
                Some(_) => "sua_sau_ban_giao",
                None => return nhuong("hồ sơ không mã mà sổ có dấu (bản Python lỗi)"),
            },
            Some(_) => "da_ban_giao",
            None if da_kiem > 0 => "cho_ban_giao",
            None if chua_kiem != 0 => "chua_kiem",
            None => "loai_bo",
        };
        ra.push(HoSo {
            ma,
            so_dong,
            da_kiem,
            loai_bo,
            chua_kiem,
            tinh_trang,
            bao_cao: s.map(|s| ten_posix(&s.bao_cao)).unwrap_or_default(),
            ngay: s.map(|s| s.ngay.clone()).unwrap_or_default(),
            ghi_chu: s.map(|s| s.ghi_chu.clone()).unwrap_or_default(),
        });
    }
    Ok(ra)
}

#[derive(Serialize)]
struct TongBanGiao {
    ho_so: usize,
    ho_so_chua_kiem_het: usize,
    da_ban_giao: usize,
    cho_ban_giao: usize,
    sua_sau_ban_giao: usize,
    ma_sua: Vec<String>,
}

/// routers/bao_cao._handover_totals
fn tong_ban_giao(ho_so: &[HoSo]) -> TongBanGiao {
    let dem = |f: &dyn Fn(&HoSo) -> bool| ho_so.iter().filter(|h| f(h)).count();
    let mut sua: Vec<String> = ho_so
        .iter()
        .filter(|h| h.tinh_trang == "sua_sau_ban_giao")
        .map(|h| h.ma.clone())
        .collect();
    sua.sort();
    let sua_sau_ban_giao = sua.len();
    sua.truncate(SO_MA_SUA);
    TongBanGiao {
        ho_so: ho_so.len(),
        ho_so_chua_kiem_het: dem(&|h| h.chua_kiem != 0),
        da_ban_giao: dem(&|h| matches!(h.tinh_trang, "da_ban_giao" | "sua_sau_ban_giao")),
        cho_ban_giao: dem(&|h| h.tinh_trang == "cho_ban_giao"),
        sua_sau_ban_giao,
        ma_sua: sua,
    }
}

#[derive(Serialize, Default, Clone, Copy)]
struct CoGoi {
    so_tep: i64,
    co: i64,
}

#[derive(Serialize)]
struct HoSoKem {
    #[serde(rename = "chua-ban-giao")]
    chua_ban_giao: CoGoi,
    #[serde(rename = "tat-ca")]
    tat_ca: CoGoi,
    #[serde(rename = "sua-sau-ban-giao")]
    sua_sau_ban_giao: CoGoi,
}

/// bo_chay.pdf_ho_so gộp theo mã: {mã: (số tệp, số byte)} của tệp GCN / GT mà Bước 5 sẽ kéo vào gói cho các hồ sơ `cac_ma`.
async fn pdf_ho_so(kn: &mut PgConnection, po_id: i64, cac_ma: &[String]) -> Kq<HashMap<String, CoGoi>> {
    let mf: Option<String> = sqlx::query_scalar("SELECT manifest::text FROM phien_ocr WHERE id = $1")
        .bind(po_id)
        .fetch_one(&mut *kn)
        .await?;
    let mut dang_giu: HashMap<(String, String), i64> = HashMap::new();
    for r in sqlx::query(
        "SELECT h.ma, ht.ten, t.co FROM ho_so h JOIN ho_so_tep ht ON ht.ho_so_id = h.id JOIN tep t ON t.id = ht.tep_id WHERE h.phien_ocr_id = $1",
    )
    .bind(po_id)
    .fetch_all(&mut *kn)
    .await?
    {
        let (ma, ten): (String, String) = (r.try_get("ma")?, r.try_get("ten")?);
        dang_giu.insert((nfc(&ten_thu_muc_ho_so(&ma)), nfc(&ten)), r.try_get("co")?);
    }
    tep_dang_giu(mf.as_deref(), cac_ma, &dang_giu)
}

/// Phần tính của [`pdf_ho_so`] (giá trị `V` không qua điểm chờ): manifest dạng chữ JSON, tệp máy chủ đang giữ theo (thư mục, tên).
fn tep_dang_giu(mf: Option<&str>, cac_ma: &[String], dang_giu: &HashMap<(String, String), i64>) -> Kq<HashMap<String, CoGoi>> {
    let mf = match mf {
        Some(s) => rsd::doc_json(s)?.v(),
        None => V::Rong,
    };
    // `po.manifest or {}`: dict thì dùng, giá trị "rỗng" thành {}; loại khác (bản Python lỗi .get) → nhường
    let mf = match mf {
        V::Tu(_) => mf,
        v if !v.co() => V::Tu(Tu::default()),
        _ => return nhuong("manifest không phải dict"),
    };
    let mut tep = TepHoSo::default();
    tep_ho_so(&mf, Path::new(""), cac_ma, &mut tep).map_err(|_| Loi::Nhuong("manifest dạng lạ"))?;
    let mut ra: HashMap<String, CoGoi> = HashMap::new();
    for (ma, ds) in tep.cac() {
        for duong in ds {
            let mut phan = Vec::new();
            for c in duong.components() {
                match c {
                    Component::Normal(x) => {
                        let x = x.to_str().ok_or(Loi::Nhuong("đường dẫn tệp không phải UTF-8"))?;
                        if x.contains([':', '\\']) {
                            return nhuong("đường dẫn tệp có : hay \\");
                        }
                        phan.push(Some(x));
                    }
                    Component::ParentDir => phan.push(None),
                    _ => return nhuong("đường dẫn tệp dạng lạ"),
                }
            }
            // Bước 4 luôn ghi <thư mục hồ sơ>/<tên file>; dạng khác không bao giờ thành đích trong vùng tạm
            let [Some(thu_muc), Some(ten)] = phan[..] else { continue };
            if let Some(co) = dang_giu.get(&(nfc(thu_muc), nfc(ten))) {
                let x = ra.entry(ma.clone()).or_default();
                x.so_tep += 1;
                x.co += co;
            }
        }
    }
    Ok(ra)
}

/// routers/bao_cao._estimate_attached_records
async fn uoc_ho_so_kem(kn: &mut PgConnection, po_id: i64, ho_so: &[HoSo]) -> Kq<HoSoKem> {
    let cac_ma: Vec<String> = ho_so.iter().filter(|h| h.da_kiem > 0).map(|h| h.ma.clone()).collect();
    let theo = pdf_ho_so(kn, po_id, &cac_ma).await?;
    let tong = |chon: &dyn Fn(&HoSo) -> bool| {
        let mut t = CoGoi::default();
        for x in ho_so.iter().filter(|h| chon(h)).filter_map(|h| theo.get(&h.ma)) {
            t.so_tep += x.so_tep;
            t.co += x.co;
        }
        t
    };
    Ok(HoSoKem {
        chua_ban_giao: tong(&|h| h.tinh_trang == "cho_ban_giao"),
        tat_ca: tong(&|_| true),
        sua_sau_ban_giao: tong(&|h| h.tinh_trang == "sua_sau_ban_giao"),
    })
}

// ------------------------------------------------------------------------------------------------------------ GET /phien-ocr/{id}/ban-giao
pub async fn cua_phien(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        bang: String,
        ho_so: Vec<HoSo>,
        tong: TongBanGiao,
        ho_so_kem: HoSoKem,
    }
    let id = yc.id()?;
    let bang = yc.truy_van().chu("bang")?.unwrap_or_default().to_string();
    if bang.contains('\0') {
        return nhuong("tên bảng có NUL");
    }
    let (mut kn, ai) = yc.vao().await?;
    let po = phien_ocr(&mut kn, id).await?.ok_or_else(|| khong_co("Không có phiên OCR này."))?;
    kiem_quyen(&mut kn, &ai, po.dia_ban_id, false).await?;
    let cac_bang = rsd::cac_bang(&mut kn, po.id).await?;
    let ten = if !bang.is_empty() {
        bang
    } else if cac_bang.iter().any(|b| b == BANG_MAC_DINH) {
        BANG_MAC_DINH.to_string()
    } else {
        cac_bang.first().cloned().unwrap_or_default()
    };
    if !cac_bang.contains(&ten) {
        return Err(khong_co("Phiên này không có bảng rà soát đó trên máy chủ."));
    }
    let dong_so = doc_so(&mut kn, po.dia_ban_id, None).await?;
    let so = theo_ma(&dong_so);
    let ho_so = ho_so_cua_bang(rsd::doc_bang(&mut kn, po.id, &ten).await?, &so)?;
    let ho_so_kem = uoc_ho_so_kem(&mut kn, po.id, &ho_so).await?;
    let tong = tong_ban_giao(&ho_so);
    kn.tra(&Ra {
        bang: ten,
        ho_so,
        tong,
        ho_so_kem,
    })
    .await
}

// ------------------------------------------------------------------------------------------------------------ GET /dia-ban/{id}/bao-cao-gom
/// Một phiên của thôn trong thẻ "(cả xã)".
#[derive(Serialize)]
struct PhienThon {
    id: i64,
    ma: String,
    loi: String,
    canh_bao: String,
    #[serde(flatten)]
    so: Option<SoPhien>,
}

#[derive(Serialize)]
struct SoPhien {
    tong: i64,
    da_kiem: i64,
    chua_kiem: i64,
    loai_bo: i64,
    #[serde(flatten)]
    ban_giao: TongBanGiao,
    ho_so_kem: HoSoKem,
}

#[derive(Serialize)]
struct Thon {
    ten: String,
    ocr: Option<PhienThon>,
    ddk: Option<PhienThon>,
}

/// bo_chay.phien_cua_thon: (tên thôn, id phiên ocr_<thôn>, id phiên ddk_<thôn>) — chỉ phiên Bước 4 đã xong (có manifest + tổng kết).
async fn phien_cua_thon(kn: &mut PgConnection, db: i64) -> Kq<Vec<(String, Option<i64>, Option<i64>)>> {
    let co: HashMap<String, i64> = sqlx::query(
        "SELECT ma, id FROM phien_ocr WHERE dia_ban_id = $1
            AND coalesce(jsonb_typeof(manifest) <> 'null' AND jsonb_typeof(tong_ket) <> 'null', false)",
    )
    .bind(db)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| Ok((r.try_get("ma")?, r.try_get("id")?)))
    .collect::<Kq<_>>()?;
    let thon: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db)
        .fetch_all(&mut *kn)
        .await?;
    let ma = |r: cau_hinh::Kq<String>| match r {
        Ok(m) => Ok(Some(m)),
        Err(cau_hinh::Loi::GiaTri(_)) => Ok(None),
        Err(_) => nhuong("mã phiên của thôn báo lỗi lạ"),
    };
    let mut ra = Vec::with_capacity(thon.len());
    for ten in thon {
        // tên thôn không đặt được mã phiên (ValueError): không có phiên nào của nó
        let (a, b) = match (ma(phien_ocr_cua(&ten))?, ma(phien_ddk_cua(&ten))?) {
            (Some(a), Some(b)) => (co.get(&a).copied(), co.get(&b).copied()),
            _ => (None, None),
        };
        ra.push((ten, a, b));
    }
    Ok(ra)
}

pub async fn bao_cao_gom(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        thon: Vec<Thon>,
        bao_cao: Vec<super::so_sach::BaoCao>,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let dong_so = doc_so(&mut kn, id, None).await?;
    let so = theo_ma(&dong_so);
    let da_giao: HashMap<String, DaGiao> = cac_bao_cao(&dong_so).into_iter().collect();
    let cac = phien_cua_thon(&mut kn, id).await?;
    let ids: Vec<i64> = cac.iter().flat_map(|(_, a, b)| [*a, *b]).flatten().collect();
    let co_bang: HashSet<i64> =
        sqlx::query_scalar("SELECT DISTINCT phien_ocr_id FROM ra_soat_dong WHERE phien_ocr_id = ANY($1) AND bang = $2")
            .bind(&ids)
            .bind(BANG_MAC_DINH)
            .fetch_all(&mut *kn)
            .await?
            .into_iter()
            .collect();
    let mut thon = Vec::with_capacity(cac.len());
    for (ten, a, b) in cac {
        let mut ra = [None, None];
        for (o, po_id) in ra.iter_mut().zip([a, b]) {
            let Some(po_id) = po_id else { continue };
            let po: PhienOcr = phien_ocr(&mut kn, po_id).await?.ok_or(Loi::Nhuong("phiên vừa bị xóa"))?;
            let mut x = PhienThon {
                id: po.id,
                ma: po.ma.clone(),
                loi: String::new(),
                canh_bao: String::new(),
                so: None,
            };
            if !co_bang.contains(&po.id) {
                x.loi = format!("chưa có bảng {BANG_MAC_DINH} trên máy chủ");
                *o = Some(x);
                continue;
            }
            if let Some(v) = ep_chay_lai(&mut kn, &po, "").await? {
                x.canh_bao = cau_ep_chay_lai(v.dang_lam);
            }
            let ho_so = ho_so_cua_bang(rsd::doc_bang(&mut kn, po.id, BANG_MAC_DINH).await?, &so)?;
            let tong = |f: fn(&HoSo) -> i64| ho_so.iter().map(f).sum::<i64>();
            let ho_so_kem = uoc_ho_so_kem(&mut kn, po.id, &ho_so).await?;
            x.so = Some(SoPhien {
                tong: tong(|h| h.so_dong),
                da_kiem: tong(|h| h.da_kiem),
                chua_kiem: tong(|h| h.chua_kiem),
                loai_bo: tong(|h| h.loai_bo),
                ban_giao: tong_ban_giao(&ho_so),
                ho_so_kem,
            });
            *o = Some(x);
        }
        let [ocr, ddk] = ra;
        thon.push(Thon { ten, ocr, ddk });
    }
    let bao_cao = cac_bao_cao_ra(&mut kn, BAO_CAO_GOM, id, &da_giao).await?;
    kn.tra(&Ra { thon, bao_cao }).await
}

// ------------------------------------------------------------------------------------------------------------ GET /dia-ban/{id}/ban-giao-drive
/// Số trong `kiem.drive` (so_tep, tong) như json.loads rồi json.dumps; danh sách / dict → nhường.
fn so_py(v: &J) -> Kq<J> {
    match v {
        J::So(s) => Ok(J::So(chu_so(s)?)),
        J::Ds(_) | J::Dict(_) => nhuong("kiem.drive dạng lạ"),
        v => Ok(v.clone()),
    }
}

#[derive(Serialize)]
struct Drive {
    trang_thai: &'static str,
    url: Option<String>,
    so_tep: J,
    tong: J,
    so_thieu: usize,
    loi: String,
}

/// ban_giao_drive.ra: kiem["drive"] → phần trả cho trang, hay None (báo cáo không đưa lên Drive).
fn ra_drive(d: &J) -> Kq<Option<Drive>> {
    if !d.la_dict() {
        return Ok(None);
    }
    let trang_thai = match d.lay("trang_thai") {
        J::Chu(s) if s == DRIVE_CHO => DRIVE_CHO,
        J::Chu(s) if s == DRIVE_XONG => DRIVE_XONG,
        _ => return Ok(None),
    };
    let url = match d.lay("id") {
        v if !v.dung() => None,
        J::Chu(s) => Some(format!("{DRIVE_URL}{s}")),
        _ => return nhuong("kiem.drive id không phải chữ"),
    };
    let so_thieu = match d.lay("thieu") {
        v if !v.dung() => 0,
        J::Ds(ds) => ds.len(),
        _ => return nhuong("kiem.drive thieu không phải danh sách"),
    };
    let loi = match d.lay("loi") {
        v if !v.dung() => String::new(),
        J::Chu(s) => s.clone(),
        _ => return nhuong("kiem.drive loi không phải chữ"),
    };
    Ok(Some(Drive {
        trang_thai,
        url,
        so_tep: so_py(d.lay("so_tep"))?,
        tong: so_py(d.lay("tong"))?,
        so_thieu,
        loi,
    }))
}

pub async fn ban_giao_drive(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        bat: bool,
        bao_cao: J,
    }
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let mut bao_cao = Vec::new();
    for r in sqlx::query("SELECT id, kiem -> 'drive' AS drive FROM bao_cao WHERE dia_ban_id = $1 AND kiem ? 'drive'")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
    {
        let bc_id: i64 = r.try_get("id")?;
        let d: Option<sqlx::types::Json<Box<RawValue>>> = r.try_get("drive")?;
        if let Some(x) = ra_drive(&J::cot(d.map(|j| j.0))?)? {
            let x = serde_json::to_string(&x).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
            bao_cao.push((bc_id.to_string(), J::doc(&x)?));
        }
    }
    kn.tra(&Ra {
        bat: yc.app.cau_hinh.co_drive,
        bao_cao: J::Dict(bao_cao),
    })
    .await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ten_posix_nhu_purepath() {
        assert_eq!(ten_posix("bao_cao/a.xlsx"), "a.xlsx");
        assert_eq!(ten_posix("a/b/"), "b");
        assert_eq!(ten_posix("a/."), "a");
        assert_eq!(ten_posix("."), "");
        assert_eq!(ten_posix("x/.."), "..");
        assert_eq!(ten_posix(""), "");
    }

    #[test]
    fn drive_nhu_python() {
        let ra = |s: &str| match ra_drive(&J::doc(s).unwrap()) {
            Ok(v) => serde_json::to_string(&v).unwrap(),
            Err(_) => "nhuong".into(),
        };
        assert_eq!(ra("null"), "null");
        assert_eq!(ra(r#"{"trang_thai": "loi"}"#), "null");
        assert_eq!(
            ra(r#"{"trang_thai": "xong", "id": "abc", "so_tep": 3, "tong": 3.50, "thieu": ["x"], "loi": null}"#),
            r#"{"trang_thai":"xong","url":"https://drive.google.com/drive/folders/abc","so_tep":3,"tong":3.5,"so_thieu":1,"loi":""}"#
        );
        assert_eq!(
            ra(r#"{"trang_thai": "cho"}"#),
            r#"{"trang_thai":"cho","url":null,"so_tep":null,"tong":null,"so_thieu":0,"loi":""}"#
        );
        assert_eq!(ra(r#"{"trang_thai": "cho", "thieu": "ab"}"#), "nhuong");
        assert_eq!(ra(r#"{"trang_thai": "cho", "id": 5}"#), "nhuong");
    }
}
