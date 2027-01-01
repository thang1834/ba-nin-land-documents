//! GET /api/v1/tai-zip-chia/{vé} (routers/ra_soat_chia_gop.tai_zip_bang_ve): ZIP của một phần Chia phiên — không đăng nhập, vé là quyền
//! (quyền SỬA + cờ khóa kiểm lại mỗi lần dùng). Gói đã dựng một lần lúc cấp vé (bảng xlsx bản Python dựng, giữ trong vé dạng base64)
//! nên bản Rust phát lại đúng từng byte mà không dựng xlsx; phần của lần chia đọc lại như `_phan_cua_lan_chia` (chia.json trong cây tệp
//! của địa bàn). Cấp vé / dựng gói (`…/chia-gop/{mã}/ve-tai`, `…/zip`) vẫn ở Python.
//!
//! Thêm A3 (nhóm A): GET /api/v1/phien-ocr/{id}/chia-gop/{ma_chia}/zip?phan= (`tai_zip`, quyền SỬA — ZIP mang cả PDF hồ sơ ra
//! ngoài). Dựng lại gói mỗi lần gọi bằng `so_sach::chia::ke_hoach_zip` + [`GoiZip`] nên KHÔNG nhận Range (khác tuyến vé): luôn 200 cả
//! gói, `Accept-Ranges: none`, không ETag. Ghi 1 dòng nhật ký `tai_zip` cho MỖI lượt tải (ai, IP, phần, số tệp, tệp thiếu) rồi commit
//! trước khi phát, như bản Python (`_ghi_tai`).
//!
//! Gói dùng chung cho A3 + A4 ([`goi_chia`]): đọc lần chia (`tim_lan_chia`), `goc.xlsx`, manifest / tổng kết, hồ sơ + tệp trong kho,
//! rồi dựng kế hoạch bằng `ke_hoach_zip`. Tệp chỉ còn trên Drive (có dấu `.drive/`, không còn trên đĩa) → NHƯỜNG Python (bản Python
//! tải về từ Drive); tệp thiếu thật (không dấu `.drive/`) → BỎ khỏi gói và ghi vào `thieu_tep` của nhật ký / vé, như bản Python
//! (`ke_hoach_zip` trả `thieu`).
//!
//! Nhường Python: chưa đặt kho tệp, chia.json không có trên đĩa (Drive), vượt trần đọc JSON kho (#1029) hay JSON / vé dạng lạ, tệp của gói không có trên đĩa,
//! `ke_hoach_zip` lỗi, tệp chỉ còn trên Drive.
//!
//! Phụ thuộc (người gộp thêm — xem `parts/a3a4/GHI-CHU.md`): `so_sach::chia::{doc_json, thu_muc_phien}` (cầu nối vì mod `cau_hinh`
//! cục bộ của `may_chu` che mất crate `cau_hinh` ngoài) và `tep/mod.rs`: `mod chia` → `pub(crate) mod chia` (để A4 dùng `goi_chia`).

use std::collections::HashMap;
use std::path::Path;

use hyper::StatusCode;
use hyper::header::{self, HeaderValue};
use sha2::{Digest, Sha256};
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::bao_cao::{commit, giao_dich};
use super::goi_zip::{GoiZip, Nguon};
use super::ho_so::{NhatKyTai, ip_that, tra_goi};
use super::kho::{TRAN_JSON_KHO, doc_co_tran, goc, mo};
use super::{Than, TraTep, YeuCau, dau_ten_file, gt};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::xac_thuc::kiem_quyen;

/// routers/ra_soat_chia_gop.TICKET_KIND
pub(crate) const LOAI_VE: &str = "zip_chia";
const CAU_VE_HET_HAN: &str = "Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang, bấm Tải ZIP để lấy liên kết mới.";
const CAU_VE_TU_CHOI: &str = "Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền sửa) — bấm Tải ZIP lại.";
/// ui/core/chia_gop_ra_soat.SPLIT_DIR / BASE_FILE / SPLIT_FILE
const THU_MUC: &str = "chia";
const TEP_GOC: &str = "goc.xlsx";
const TEP_CHIA: &str = "chia.json";
const LA: Loi = Loi::Nhuong("lần chia / vé dạng lạ");

/// chia_gop.cac_lan_chia + routers/ra_soat_chia_gop._phan_cua_lan_chia → (nội dung lần chia, chữ JSON gốc của `chia.json`,
/// sha256 của `goc.xlsx` | None). Lần chia không có → 404 (phần không còn — chia lại).
async fn tim_lan_chia(
    kn: &mut PgConnection,
    kho: &std::path::Path,
    dia_ban_id: i64,
    ma_po: &str,
    ma_chia: &str,
) -> Kq<(J, String, Option<String>)> {
    let tien_to = format!("dot/{ma_po}/{THU_MUC}/");
    let ds = sqlx::query(
        "SELECT d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id
          WHERE d.dia_ban_id = $1 AND left(d.duong, char_length($2)) = $2",
    )
    .bind(dia_ban_id)
    .bind(&tien_to)
    .fetch_all(&mut *kn)
    .await?;
    let mut tep: Vec<(String, String)> = ds
        .iter()
        .map(|r| Ok((r.try_get("duong")?, r.try_get("sha256")?)))
        .collect::<Kq<_>>()?;
    tep.sort_by(|a, b| b.0.cmp(&a.0));
    let mut lan: Vec<(J, String, Option<String>)> = Vec::new();
    for (duong, sha) in &tep {
        let Some(thu_muc) = duong.strip_suffix(TEP_CHIA).filter(|t| t.ends_with('/')) else {
            continue;
        };
        let mut f = mo(kho, sha)?; // không có trên đĩa: Python tải về từ Drive → nhường
        // #1029: đọc có trần — chia.json hỏng/phình quá TRAN_JSON_KHO thì nhường Python, không nạp trọn vào RAM.
        let b = doc_co_tran(&mut f, TRAN_JSON_KHO, "không đọc được chia.json", "chia.json vượt trần đọc")?;
        let Ok(chu) = String::from_utf8(b) else { continue }; // bản Python bỏ lần chia đọc không được
        let c = J::doc(&chu)?;
        if !c.la_dict() {
            return Err(LA);
        }
        let goc_sha = tep
            .iter()
            .find(|(d, _)| d == &format!("{thu_muc}{TEP_GOC}"))
            .map(|(_, s)| s.clone());
        lan.push((c, chu, goc_sha));
    }
    for (c, _, _) in &lan {
        if !c.co("id") {
            return Err(LA); // c['id']: KeyError ở bản Python
        }
    }
    let Some((c, chu, goc_sha)) = lan.into_iter().find(|(c, _, _)| c.lay("id").chu() == Some(ma_chia)) else {
        return Err(khong_co("Phần này của lần chia không còn — chia lại."));
    };
    Ok((c, chu, goc_sha))
}

/// Phần `phan` trong nội dung một lần chia → (dòng phần đó, tên phần đã chuẩn hóa, tên file ZIP).
/// Không còn → 404 (phần này của lần chia không còn — chia lại).
fn phan_cua_lan<'a>(c: &'a J, ma_po: &str, phan: &str) -> Kq<(&'a J, String, String)> {
    let phan = loi::py::cat(&loi::py::nfc(phan)).to_string();
    let khong_con = || khong_co("Phần này của lần chia không còn — chia lại.");
    let nguoi = match c.lay("nguoi") {
        J::Ds(ds) => ds.as_slice(),
        _ if !c.co("nguoi") => &[],
        _ => return Err(LA),
    };
    let mut ng = None;
    for n in nguoi {
        if !n.la_dict() {
            return Err(LA);
        }
        if n.lay("ten").chu() == Some(phan.as_str()) {
            ng = Some(n);
            break;
        }
    }
    let Some(ng) = ng else { return Err(khong_con()) };
    let zip = match ng.lay("zip") {
        v if !v.dung() => format!("{ma_po}.zip"),
        J::Chu(s) => s.clone(),
        _ => return Err(LA),
    };
    Ok((ng, phan, zip))
}

/// Một hồ sơ trong lần chia: (chỉ số hồ sơ, tên tệp, kho chứa tệp — `None` là chưa có trên kho).
type TepChia = (usize, String, Option<(String, u64)>);

/// chia_gop.cac_lan_chia + routers/ra_soat_chia_gop._phan_cua_lan_chia → (mã lần chia, tên phần, tên file ZIP của phần).
async fn phan_cua_lan_chia(
    kn: &mut PgConnection,
    kho: &std::path::Path,
    dia_ban_id: i64,
    ma_po: &str,
    ma_chia: &str,
    phan: &str,
) -> Kq<(String, String, String)> {
    let (c, _, goc_sha) = tim_lan_chia(kn, kho, dia_ban_id, ma_po, ma_chia).await?;
    let (_, ten_phan, zip) = phan_cua_lan(&c, ma_po, phan)?;
    if goc_sha.is_none() {
        return Err(khong_co("Phần này của lần chia không còn — chia lại."));
    }
    Ok((ma_chia.to_string(), ten_phan, zip))
}

/// GET /api/v1/tai-zip-chia/{vé}
pub async fn tai_bang_ve(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let ve = yc.phan(0)?;
    let bam: String = Sha256::digest(ve.as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    let mut gd = yc.app.be.begin().await?;
    let v: Option<String> =
        sqlx::query_scalar("SELECT du_lieu::text FROM ve_tai WHERE bam = $1 AND loai = $2 AND het_han_luc >= clock_timestamp()")
            .bind(&bam)
            .bind(LOAI_VE)
            .fetch_optional(&mut *gd)
            .await?;
    let Some(v) = v else { return Err(khong_co(CAU_VE_HET_HAN)) };
    let v = J::doc(&v)?;
    let so = |k: &str| match v.lay(k) {
        J::So(s) => s.parse::<i64>().map_err(|_| LA),
        _ => Err(LA),
    };
    let (po_id, nguoi_id) = (so("phien_ocr_id")?, so("nguoi_id")?);
    let po = sqlx::query("SELECT dia_ban_id, ma FROM phien_ocr WHERE id = $1")
        .bind(po_id)
        .fetch_optional(&mut *gd)
        .await?;
    let nd = sqlx::query("SELECT vai, khoa FROM nguoi_dung WHERE id = $1")
        .bind(nguoi_id)
        .fetch_optional(&mut *gd)
        .await?;
    let tu_choi = || khong_co(CAU_VE_TU_CHOI);
    let (Some(po), Some(nd)) = (po, nd) else { return Err(tu_choi()) };
    let (dia_ban_id, ma_po): (i64, String) = (po.try_get("dia_ban_id")?, po.try_get("ma")?);
    if nd.try_get::<bool, _>("khoa")? {
        return Err(tu_choi());
    }
    // _con_quyen_sua
    if nd.try_get::<String, _>("vai")? != "admin" {
        let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
            .bind(nguoi_id)
            .bind(dia_ban_id)
            .fetch_optional(&mut *gd)
            .await?;
        if vai.as_deref() != Some("sua") {
            return Err(tu_choi());
        }
    }
    let kho = goc(yc)?;
    let (J::Chu(ma_chia), J::Chu(phan)) = (v.lay("ma_chia"), v.lay("phan")) else {
        return Err(LA);
    };
    let (lan_id, ten_phan, zip) = phan_cua_lan_chia(&mut gd, &kho, dia_ban_id, &ma_po, ma_chia, phan).await?;
    let goi = GoiZip::tu_json(v.lay("goi"))?;
    // v.get('thieu') or [] — danh sách, lấy 50 mục đầu
    let thieu: Vec<serde_json::Value> = match v.lay("thieu") {
        x if !x.dung() => Vec::new(),
        J::Ds(ds) => ds
            .iter()
            .take(50)
            .map(|x| serde_json::from_str(&x.dumps()?).map_err(|_| LA))
            .collect::<Kq<_>>()?,
        _ => return Err(LA),
    };
    let mut sau = serde_json::Map::new();
    sau.insert("phien".into(), ma_po.into());
    sau.insert("lan_chia".into(), lan_id.clone().into());
    sau.insert("phan".into(), ten_phan.clone().into());
    sau.insert("so_tep".into(), goi.so_tep().into());
    sau.insert("thieu_tep".into(), thieu.into());
    let nk = NhatKyTai {
        dia_ban_id,
        doi_tuong: "ra_soat_bang",
        doi_tuong_id: po_id.to_string(),
        nguoi_id,
        khop: Some((lan_id, ten_phan)),
        sau,
    };
    tra_goi(yc, gd, nk, &zip, goi).await
}

// ------------------------------------------------------------------------------------------------------------ A3 + A4

/// Phiên OCR đủ cho A3/A4: địa bàn, mã, manifest / tổng kết (chữ JSONB; `None` = cột NULL hay JSON null).
pub(crate) struct PhienChia {
    pub id: i64,
    pub dia_ban_id: i64,
    pub ma: String,
    pub manifest: Option<String>,
    pub tong_ket: Option<String>,
}

/// `phien_ocr` theo id → None khi không có phiên.
pub(crate) async fn doc_phien_chia(kn: &mut PgConnection, id: i64) -> Kq<Option<PhienChia>> {
    let r = sqlx::query("SELECT id, dia_ban_id, ma, manifest::text AS manifest, tong_ket::text AS tong_ket FROM phien_ocr WHERE id = $1")
        .bind(id)
        .fetch_optional(kn)
        .await?;
    r.map(|r| {
        let manifest: Option<String> = r.try_get("manifest")?;
        let tong_ket: Option<String> = r.try_get("tong_ket")?;
        Ok(PhienChia {
            id: r.try_get("id")?,
            dia_ban_id: r.try_get("dia_ban_id")?,
            ma: r.try_get("ma")?,
            manifest: manifest.filter(|s| s != "null"),
            tong_ket: tong_ket.filter(|s| s != "null"),
        })
    })
    .transpose()
}

/// Gói ZIP của một phần đã dựng xong (A3 dựng lại mỗi lần gọi, A4 dựng một lần lúc cấp vé).
pub(crate) struct GoiChia {
    pub lan_id: String,
    pub ten_phan: String,
    pub ten_zip: String,
    pub goi: GoiZip,
    /// `mã hồ sơ/tên tệp` thiếu thật trong kho (không có trên đĩa, không có dấu `.drive/`) — gói đã bỏ tệp này, nhật ký / vé ghi lại.
    pub thieu: Vec<String>,
}

/// Lỗi của `so_sach::chia` → nhường Python (bản Python gặp cùng dữ liệu sẽ trả đúng lỗi / mã của nó).
fn nhuong_so_sach(e: so_sach::Loi) -> Loi {
    Loi::Nhuong(match e {
        so_sach::Loi::Py(_) => "ke_hoach_zip lỗi Python",
        so_sach::Loi::KhongChac(_) => "ke_hoach_zip không chắc",
    })
}

/// Tệp kho có trên đĩa không (`KhoTep.co` — chỉ kiểm có file, không kiểm số byte; số byte `du_tep` kiểm sau).
fn tren_dia(kho: &Path, sha: &str) -> bool {
    sha.len() == 64 && kho.join(&sha[..2]).join(&sha[2..4]).join(sha).is_file()
}

/// Dấu `.drive/` của tệp đã rời bộ đệm (như `tep/ho_so.rs::goi_ho_so`): chỉ còn trên Drive.
fn tren_drive(kho: &Path, sha: &str) -> bool {
    sha.len() == 64 && kho.join(".drive").join(&sha[..2]).join(&sha[2..4]).join(sha).is_file()
}

/// `chia_gop.ke_hoach_zip` + `GoiZip::moi` cho một phần của một lần chia — dùng chung cho A3 (dựng lại mỗi lần gọi)
/// và A4 (dựng một lần lúc cấp vé). Tệp chỉ còn trên Drive → nhường Python; tệp thiếu thật → bỏ khỏi gói, ghi vào `thieu`.
/// Phần / bảng gốc không còn → 404 như `_phan_cua_lan_chia`; mọi lỗi khác của kế hoạch → nhường Python.
pub(crate) async fn goi_chia(kn: &mut PgConnection, kho: &Path, po: &PhienChia, ma_chia: &str, phan: &str) -> Kq<GoiChia> {
    let (lan, lan_chu, goc_sha) = tim_lan_chia(kn, kho, po.dia_ban_id, &po.ma, ma_chia).await?;
    let (ng, ten_phan, ten_zip) = phan_cua_lan(&lan, &po.ma, phan)?;
    let Some(goc_sha) = goc_sha else {
        return Err(khong_co("Phần này của lần chia không còn — chia lại."));
    };
    // goc.xlsx: bản gốc lúc chia (không có trên đĩa → nhường, Python tải về từ Drive).
    let mut f = mo(kho, &goc_sha)?;
    let mut goc_bytes = Vec::new();
    std::io::Read::read_to_end(&mut f, &mut goc_bytes).map_err(|_| Loi::Nhuong("không đọc được goc.xlsx"))?;
    // mã hồ sơ của phần (ng['ma']) — thiếu / dạng lạ thì nhường (chia.json hỏng).
    let ma: Vec<String> = match ng.lay("ma") {
        J::Ds(ds) => ds.iter().map(|m| m.chu().map(str::to_string).ok_or(LA)).collect::<Kq<_>>()?,
        _ => return Err(LA),
    };
    // địa bàn: mã dùng làm tiền tố đường dẫn trong gói (`data/<địa bàn>/dot/<phiên>`).
    let ma_dia_ban: Option<String> = sqlx::query_scalar("SELECT ma FROM dia_ban WHERE id = $1")
        .bind(po.dia_ban_id)
        .fetch_optional(&mut *kn)
        .await?;
    let Some(ma_dia_ban) = ma_dia_ban else {
        return Err(Loi::Nhuong("địa bàn của phiên không có"));
    };
    // Hồ sơ của phần + tệp của từng hồ sơ (như `ke_hoach_zip` của Python: HoSo theo mã, HoSoTep theo tên;
    // HoSoTep không còn dòng trong bảng tep thì bỏ — join trong của Python cũng bỏ).
    let dong = sqlx::query(
        "SELECT h.ma, h.ket_qua::text AS ket_qua, t.ten AS ten, tp.sha256 AS sha256, tp.co AS co
           FROM ho_so h LEFT JOIN ho_so_tep t ON t.ho_so_id = h.id LEFT JOIN tep tp ON tp.id = t.tep_id
          WHERE h.phien_ocr_id = $1 AND h.ma = ANY($2) ORDER BY h.ma, t.ten",
    )
    .bind(po.id)
    .bind(&ma)
    .fetch_all(&mut *kn)
    .await?;
    let mut mas: Vec<String> = Vec::new();
    let mut kqs: Vec<_> = Vec::new(); // ket_qua đã parse (kiểu J của so_sach, suy ra từ doc_json), cùng thứ tự với mas
    let mut tep_ds: Vec<TepChia> = Vec::new(); // (chỉ số hồ sơ, tên tệp, kho)
    let mut sha_theo_tep: HashMap<(String, String), String> = HashMap::new(); // (mã, tên) -> sha256 (để kiểm dấu .drive)
    for r in &dong {
        let ma_hs: String = r.try_get("ma")?;
        let i = match mas.iter().position(|m| m == &ma_hs) {
            Some(i) => i,
            None => {
                mas.push(ma_hs.clone());
                let chu_kq: Option<String> = r.try_get("ket_qua")?;
                kqs.push(so_sach::chia::doc_json(chu_kq.as_deref().unwrap_or("null")).map_err(nhuong_so_sach)?);
                mas.len() - 1
            }
        };
        let ten: Option<String> = r.try_get("ten")?;
        let Some(ten) = ten else { continue }; // hồ sơ không có tệp nào
        let sha: Option<String> = r.try_get("sha256")?;
        let co: Option<i64> = r.try_get("co")?;
        let Some((sha, co)) = sha.zip(co) else { continue };
        let co = u64::try_from(co).map_err(|_| Loi::Nhuong("số byte của tệp lạ"))?;
        sha_theo_tep.insert((ma_hs, ten.clone()), sha.clone());
        tep_ds.push((i, ten, tren_dia(kho, &sha).then_some((sha, co))));
    }
    let mut ho_so: Vec<so_sach::chia::HoSoZip<'_>> = Vec::new();
    for (i, ma_hs) in mas.iter().enumerate() {
        let tep: Vec<so_sach::chia::TepHoSo<'_>> = tep_ds
            .iter()
            .filter(|(j, _, _)| *j == i)
            .map(|(_, ten, kho)| so_sach::chia::TepHoSo {
                ten: ten.as_str(),
                kho: kho.clone(),
            })
            .collect();
        ho_so.push(so_sach::chia::HoSoZip {
            ma: ma_hs,
            ket_qua: &kqs[i],
            tep,
        });
    }
    let td = so_sach::chia::thu_muc_phien(&po.ma).map_err(nhuong_so_sach)?;
    let lan_j = so_sach::chia::doc_json(&lan_chu).map_err(nhuong_so_sach)?;
    let manifest_j = match &po.manifest {
        Some(s) => Some(so_sach::chia::doc_json(s).map_err(nhuong_so_sach)?),
        None => None,
    };
    let tong_ket_j = match &po.tong_ket {
        Some(s) => Some(so_sach::chia::doc_json(s).map_err(nhuong_so_sach)?),
        None => None,
    };
    let tien_to = format!("data/{ma_dia_ban}/dot/{}", po.ma);
    let kh = so_sach::chia::ke_hoach_zip(
        &td,
        &lan_j,
        &ten_phan,
        &po.ma,
        &tien_to,
        Some(goc_bytes.as_slice()),
        manifest_j.as_ref(),
        tong_ket_j.as_ref(),
        &ho_so,
    )
    .map_err(nhuong_so_sach)?;
    // `chi_tren_drive`: có dấu `.drive/` → tệp chỉ còn trên Drive → nhường Python (nó tải về);
    // không dấu → tệp thiếu thật → gói đã bỏ nó, ghi vào `thieu` (như bản Python).
    let mut thieu = Vec::new();
    for muc in &kh.chi_tren_drive {
        let sha = muc
            .split_once('/')
            .and_then(|(ma_hs, ten)| sha_theo_tep.get(&(ma_hs.to_string(), ten.to_string())));
        if sha.is_some_and(|s| tren_drive(kho, s)) {
            return Err(Loi::Nhuong("tệp của gói chỉ còn trên Drive"));
        }
        thieu.push(muc.clone());
    }
    let luc = so_sach::chia::bay_gio().format("%Y-%m-%dT%H:%M:%S").to_string();
    let muc: Vec<(String, Nguon)> = kh
        .muc
        .into_iter()
        .map(|m| {
            let nguon = match m.nguon {
                so_sach::chia::NguonMuc::Kho { sha256, co } => Nguon::Kho(sha256, co),
                so_sach::chia::NguonMuc::Bytes(b) => Nguon::Byte(b),
            };
            (m.duong, nguon)
        })
        .collect();
    let goi = GoiZip::moi(muc, Some(luc))?;
    if !goi.du_tep(kho) {
        return Err(Loi::Nhuong("tệp của gói không có trên đĩa"));
    }
    Ok(GoiChia {
        lan_id: ma_chia.to_string(),
        ten_phan,
        ten_zip,
        goi,
        thieu,
    })
}

/// GET /api/v1/phien-ocr/{id}/chia-gop/{ma_chia}/zip?phan= — quyền `sửa` (ZIP mang cả PDF hồ sơ ra ngoài).
/// Dựng lại gói mỗi lần gọi → không nhận Range: luôn 200 cả gói, `Accept-Ranges: none`, không ETag.
/// Ghi 1 dòng nhật ký `tai_zip` cho mỗi lượt tải rồi commit trước khi phát (như bản Python `_ghi_tai`).
pub async fn tai_zip(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let ma_chia = yc.phan(1)?.to_string();
    let phan = yc.tham_so("phan")?.ok_or(Loi::Nhuong("thiếu tham số phan"))?;
    let (mut gd, ai) = giao_dich(yc).await?;
    let Some(po) = doc_phien_chia(&mut gd, id).await? else {
        return Err(khong_co("Không có phiên OCR này."));
    };
    kiem_quyen(&mut gd, &ai, po.dia_ban_id, true).await?;
    let kho = goc(yc)?;
    let gc = goi_chia(&mut gd, &kho, &po, &ma_chia, &phan).await?;
    let ip = ip_that(yc)?;
    let sau = serde_json::json!({
        "phien": po.ma,
        "lan_chia": gc.lan_id,
        "phan": gc.ten_phan,
        "so_tep": gc.goi.so_tep(),
        "thieu_tep": gc.thieu.iter().take(50).collect::<Vec<_>>(),
        "tu_byte": 0,
        "ip": ip,
    });
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, sau)
         VALUES ($1, $2, 'tai_zip', $3, $4, $5)",
    )
    .bind(ai.nguoi_id)
    .bind(po.dia_ban_id)
    .bind("ra_soat_bang")
    .bind(po.id.to_string())
    .bind(Json(&sau))
    .execute(&mut *gd)
    .await?;
    let co = gc.goi.co;
    let mut tl = TraTep::byte(StatusCode::OK, Vec::new())
        .dau(
            header::CONTENT_DISPOSITION,
            gt(&dau_ten_file(&gc.ten_zip, "attachment"))?, // filename ASCII + filename* UTF-8 (#1041)
        )
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store, no-transform"))
        .dau(header::ACCEPT_RANGES, HeaderValue::from_static("none"))
        .dau(header::CONTENT_LENGTH, HeaderValue::from(co))
        .dau(header::CONTENT_TYPE, HeaderValue::from_static("application/zip"));
    tl.than = Than::Goi(gc.goi.phat(kho, 0, co.saturating_sub(1)));
    commit(gd, tl)
}
