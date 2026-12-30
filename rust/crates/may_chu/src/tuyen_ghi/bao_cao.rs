//! routers/bao_cao.py — xếp việc xuất báo cáo Bước 5: POST /phien-ocr/{id}/bao-cao (một phiên) và POST /dia-ban/{id}/bao-cao-gom (gom
//! nhiều phiên "(cả xã)"). Việc `bao_cao` ghi vào hàng đợi y như `viec.tao` (SAVEPOINT; trùng khóa đang mở → 409 `da_co` kèm việc đó),
//! sự kiện `viec` rồi một dòng nhật ký `them viec` (sau: loai, phien, tham_so) — máy làm việc `lam_viec` (Python) vẫn chạy Bước 5.
//!
//! Chưa đặt kho tệp (bản Python 503) → nhường. Nhường thêm: ngày `tb_ngay` khác `yyyy-mm-dd`, số / có-không pydantic tự đổi kiểu, phần
//! tử của `thon` không phải chữ, có trường `ban_giao` (Đánh dấu đã bàn giao khi xuất xong — CN-4, 29/11/2026, chưa có bản Rust).

use hyper::StatusCode;
use serde::Serialize;
use serde_json::value::RawValue;
use serde_json::{Map, Value};
use sqlx::Row;

use super::ban_giao::ngay_than;
use super::than::{Chu, Than};
use super::viec::{doc_viec, phat_viec, so_khoang};
use super::{Ghi, NhatKy, Rong, TraLoi, vi_pham_rang_buoc, xung_dot};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ra_soat_dong::{cac_bang, phien_ocr};

/// bo_chay.LOAI_VIEC
const LOAI_VIEC: &str = "bao_cao";
/// bo_chay.BANG_MAC_DINH
const BANG_MAC_DINH: &str = "ra_soat.xlsx";
/// routers/bao_cao.COMBINED_JOB_KEY
const KHOA_GOM: &str = "bao_cao:gom";
const PHAM_VI: [&str; 3] = ["chua-ban-giao", "tat-ca", "sua-sau-ban-giao"];
const XUAT_HO_SO: [&str; 3] = ["khong", "theo-ho-so", "chung"];
const CHU_BANG: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};

/// routers/bao_cao._ExportOptions (đọc các trường theo thứ tự khai của mô hình).
struct CheDo {
    tach_chua_dat: bool,
    pham_vi: &'static str,
    xuat_ho_so: &'static str,
    thong_bao: bool,
    tb_so_dau: Option<i64>,
    tb_ngay: Option<String>,
}

impl CheDo {
    fn doc(t: &mut Than) -> Kq<Self> {
        let tach_chua_dat = t.co_khong("tach_chua_dat");
        let tach_chua_dat = t.mac_dinh("tach_chua_dat", tach_chua_dat, false);
        let pham_vi = t.chon("pham_vi", &PHAM_VI);
        let pham_vi = t.mac_dinh("pham_vi", pham_vi, PHAM_VI[0]);
        let xuat_ho_so = t.chon("xuat_ho_so", &XUAT_HO_SO);
        let xuat_ho_so = t.mac_dinh("xuat_ho_so", xuat_ho_so, XUAT_HO_SO[0]);
        let thong_bao = t.co_khong("thong_bao");
        let thong_bao = t.mac_dinh("thong_bao", thong_bao, false);
        let tb_so_dau = so_khoang(t, "tb_so_dau", 1, 999_999);
        let tb_so_dau = Than::hay_rong(tb_so_dau).flatten();
        let tb_ngay = ngay_than(t, "tb_ngay")?;
        if t.tho_gt("ban_giao").is_some() {
            t.nhuong_vi("ban_giao (đánh dấu bàn giao khi xuất xong) chưa có bản Rust");
        }
        Ok(Self {
            tach_chua_dat,
            pham_vi,
            xuat_ho_so,
            thong_bao,
            tb_so_dau,
            tb_ngay,
        })
    }

    /// _ExportOptions.tham_so (thứ tự khóa không quan trọng: JSONB).
    fn tham_so(&self, ts: &mut Map<String, Value>) {
        ts.insert("tach_chua_dat".into(), self.tach_chua_dat.into());
        ts.insert("pham_vi".into(), self.pham_vi.into());
        if self.xuat_ho_so != "khong" {
            ts.insert("xuat_ho_so".into(), self.xuat_ho_so.into());
        }
        if self.thong_bao {
            ts.insert("thong_bao".into(), true.into());
            ts.insert("tb_so_dau".into(), self.tb_so_dau.into());
            ts.insert("tb_ngay".into(), self.tb_ngay.clone().into());
        }
    }
}

/// Chưa đặt kho tệp: bản Python 503 (`_kho`) — để nó trả lời.
fn co_kho(g: &Ghi<'_>) -> Kq<()> {
    match g.app.cau_hinh.kho_tep {
        Some(_) => Ok(()),
        None => Err(Loi::Nhuong("chưa đặt kho tệp (Python trả 503)")),
    }
}

/// viec.tao(…, 'bao_cao', tham_so, phien_ocr_id, khoa_trung) → id việc mới; trùng khóa đang mở → Err(409 kèm việc đó, rollback).
async fn tao_viec(
    g: &mut Ghi<'_>,
    dia_ban_id: i64,
    tham_so: &Map<String, Value>,
    phien_ocr_id: Option<i64>,
    khoa_trung: &str,
) -> Kq<Result<i64, TraLoi>> {
    sqlx::query("SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
    let them = sqlx::query_scalar::<_, i64>(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, phien_ocr_id, khoa_trung, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3, $4, $5, $6, NULL) RETURNING id",
    )
    .bind(dia_ban_id)
    .bind(LOAI_VIEC)
    .bind(sqlx::types::Json(tham_so))
    .bind(phien_ocr_id)
    .bind(khoa_trung)
    .bind(g.ai.nguoi_id)
    .fetch_one(&mut *g.kn)
    .await;
    match them {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
            Ok(Ok(id))
        }
        Err(e) if vi_pham_rang_buoc(&e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
            let cu: Option<i64> =
                sqlx::query_scalar("SELECT id FROM viec WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam')")
                    .bind(dia_ban_id)
                    .bind(khoa_trung)
                    .fetch_optional(&mut *g.kn)
                    .await?;
            let Some(cu) = cu else { return Err(e.into()) };
            let v = doc_viec(g, cu).await?;
            let cau = "Việc này đang chờ hoặc đang chạy rồi — chờ nó xong (hoặc hủy nó) rồi tạo lại.";
            Ok(Err(xung_dot("da_co", cau, &v)?))
        }
        Err(e) => Err(e.into()),
    }
}

/// Xếp việc rồi ghi nhật ký `them viec` (sau: loai, phien, tham_so) → 201 việc.
async fn xep(
    g: &mut Ghi<'_>,
    lap: &super::Lap,
    dia_ban_id: i64,
    tham_so: &Map<String, Value>,
    phien_ocr_id: Option<i64>,
    khoa_trung: &str,
    phien: &str,
) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        loai: &'a str,
        phien: &'a str,
        tham_so: Option<&'a RawValue>,
    }
    let id = match tao_viec(g, dia_ban_id, tham_so, phien_ocr_id, khoa_trung).await? {
        Ok(id) => id,
        Err(tl) => return Ok(tl),
    };
    let v = phat_viec(g, id, "them").await?;
    let sau = Sau {
        loai: &v.loai,
        phien,
        tham_so: v.tham_so.as_deref(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "them",
        doi_tuong: "viec",
        doi_tuong_id: Some(v.id.to_string()),
        truoc: None::<Rong>,
        sau: Some(sau),
        dia_ban_id: Some(dia_ban_id),
    })
    .await?;
    g.tra_lap(lap, StatusCode::CREATED, &v).await
}

/// routers/bao_cao._queue_session_export
async fn xep_mot_phien(g: &mut Ghi<'_>, lap: &super::Lap, po: (i64, i64, &str), bang: &str, che_do: &CheDo) -> Kq<TraLoi> {
    let (po_id, dia_ban_id, ma) = po;
    let mut ts = Map::new();
    ts.insert("bang".into(), bang.into());
    che_do.tham_so(&mut ts);
    xep(g, lap, dia_ban_id, &ts, Some(po_id), &format!("{LOAI_VIEC}:{po_id}"), ma).await
}

fn loi_422(cau: &str, truong: Option<&str>) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        truong.map(|t| ("truong", t.into())),
    )
}

/// POST /api/v1/phien-ocr/{id}/bao-cao {bang?, tach_chua_dat?, pham_vi?, xuat_ho_so?, thong_bao?, tb_so_dau?, tb_ngay?} — quyền sửa; 201.
pub async fn xuat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let che_do = CheDo::doc(&mut t)?;
    let bang = t.chu("bang", &CHU_BANG);
    let bang = t.mac_dinh("bang", bang, String::new());
    t.xong()?;
    let Some(po) = phien_ocr(&mut *g.kn, id).await? else {
        return Err(khong_co("Không có phiên OCR này."));
    };
    g.kiem_quyen(po.dia_ban_id, true).await?;
    co_kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let cac = cac_bang(&mut *g.kn, po.id).await?;
    let bang = if bang.is_empty() { BANG_MAC_DINH.to_string() } else { bang };
    if !cac.contains(&bang) {
        return Err(loi_422("Phiên này không có bảng rà soát đó trên máy chủ.", Some("bang")));
    }
    xep_mot_phien(g, &lap, (po.id, po.dia_ban_id, &po.ma), &bang, &che_do).await
}

/// Một phiên OCR đã xong Bước 4 của địa bàn (bo_chay.phien_cua_thon).
struct PhienXong {
    id: i64,
    ma: String,
}

/// bo_chay.phien_cua_thon: mỗi thôn (thứ tự bảng thon) phiên ocr_<thôn> và ddk_<thôn> đã có manifest + tổng kết.
async fn phien_cua_thon(g: &mut Ghi<'_>, dia_ban_id: i64) -> Kq<Vec<(String, Option<PhienXong>, Option<PhienXong>)>> {
    let co = sqlx::query(
        "SELECT id, ma FROM phien_ocr WHERE dia_ban_id = $1
            AND coalesce(jsonb_typeof(manifest) <> 'null' AND jsonb_typeof(tong_ket) <> 'null', false)",
    )
    .bind(dia_ban_id)
    .fetch_all(&mut *g.kn)
    .await?;
    let mut theo_ma: Vec<(String, i64)> = Vec::with_capacity(co.len());
    for r in &co {
        let ma: String = r.try_get("ma")?;
        let id: i64 = r.try_get("id")?;
        match theo_ma.iter_mut().find(|x| x.0 == ma) {
            Some(x) => x.1 = id, // dict: giá trị sau thắng
            None => theo_ma.push((ma, id)),
        }
    }
    let lay = |ma: Option<String>| {
        let ma = ma?;
        theo_ma.iter().find(|x| x.0 == ma).map(|x| PhienXong { id: x.1, ma })
    };
    let thon: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(dia_ban_id)
        .fetch_all(&mut *g.kn)
        .await?;
    Ok(thon
        .into_iter()
        .map(|ten| {
            match (cau_hinh::phien::phien_ocr_cua(&ten), cau_hinh::phien::phien_ddk_cua(&ten)) {
                (Ok(a), Ok(b)) => {
                    let (a, b) = (lay(Some(a)), lay(Some(b)));
                    (ten, a, b)
                }
                _ => (ten, None, None), // tên thôn không đặt được mã phiên
            }
        })
        .collect())
}

/// Các phiên có bảng ra_soat.xlsx (routers/bao_cao._sessions_with_default_table).
async fn co_bang_mac_dinh(g: &mut Ghi<'_>, cac_id: &[i64]) -> Kq<Vec<i64>> {
    Ok(
        sqlx::query_scalar("SELECT DISTINCT phien_ocr_id FROM ra_soat_dong WHERE phien_ocr_id = ANY($1) AND bang = $2")
            .bind(cac_id)
            .bind(BANG_MAC_DINH)
            .fetch_all(&mut *g.kn)
            .await?,
    )
}

/// POST /api/v1/dia-ban/{id}/bao-cao-gom {thon?, kem_ddk?, …chế độ xuất} — quyền sửa; 201.
pub async fn xuat_gom(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let che_do = CheDo::doc(&mut t)?;
    let thon = t.ds_chu("thon");
    let thon = Than::hay_rong(thon).flatten();
    if let Some(ds) = &thon {
        t.kiem_dai("thon", ds, 0, 500);
    }
    let kem_ddk = t.co_khong("kem_ddk");
    let kem_ddk = t.mac_dinh("kem_ddk", kem_ddk, false);
    t.xong()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await?;
    co_kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let mut xong: Vec<(String, PhienXong, Option<PhienXong>)> = Vec::new();
    for (ten, a, b) in phien_cua_thon(g, id).await? {
        let Some(a) = a else { continue };
        match xong.iter_mut().find(|x| x.0 == ten) {
            Some(x) => (x.1, x.2) = (a, b),
            None => xong.push((ten, a, b)),
        }
    }
    // phường: TDP (28/11/2026)
    let t = loi::thon::chu_thon(crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, id).await?.2);
    if xong.is_empty() {
        let cau = format!("Chưa {t} nào OCR xong trên máy chủ — chạy Bước 4 cho ít nhất một {t} trước.");
        return Err(loi_422(&cau, None));
    }
    let chon: Vec<String> = match thon {
        None => xong.iter().map(|x| x.0.clone()).collect(),
        Some(ds) => {
            let mut ra: Vec<String> = Vec::with_capacity(ds.len());
            for t in ds {
                if !ra.contains(&t) {
                    ra.push(t);
                }
            }
            ra
        }
    };
    if chon.is_empty() {
        let cau = format!("Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một {t}");
        return Err(loi_422(&cau, Some("thon")));
    }
    let tim = |t: &str| xong.iter().find(|x| x.0 == t);
    let la: Vec<&str> = chon.iter().filter(|t| tim(t).is_none()).map(String::as_str).collect();
    if !la.is_empty() {
        let cau = format!(
            "{} chưa OCR xong (hoặc không có trong danh sách {t}) — bỏ khỏi báo cáo gom.",
            la.join(", ")
        );
        return Err(loi_422(&cau, Some("thon")));
    }
    let mut cac_po: Vec<&PhienXong> = chon.iter().filter_map(|t| tim(t)).map(|x| &x.1).collect();
    if kem_ddk {
        cac_po.extend(chon.iter().filter_map(|t| tim(t)?.2.as_ref()));
    }
    let cac_id: Vec<i64> = cac_po.iter().map(|p| p.id).collect();
    let co_bang = co_bang_mac_dinh(g, &cac_id).await?;
    let thieu: Vec<&str> = cac_po.iter().filter(|p| !co_bang.contains(&p.id)).map(|p| p.ma.as_str()).collect();
    if !thieu.is_empty() {
        let cau = format!(
            "Phiên {} chưa có bảng rà soát trên máy chủ — bỏ {t} đó khỏi báo cáo gom.",
            thieu.join(", ")
        );
        return Err(loi_422(&cau, Some("thon")));
    }
    if let [po] = cac_po.as_slice() {
        // một thôn, không kèm đơn: báo cáo của riêng phiên đó
        let (po_id, ma) = (po.id, po.ma.clone());
        return xep_mot_phien(g, &lap, (po_id, id, &ma), BANG_MAC_DINH, &che_do).await;
    }
    let cac_phien: Vec<String> = cac_po.iter().map(|p| p.ma.clone()).collect();
    let mut ts = Map::new();
    che_do.tham_so(&mut ts);
    ts.insert("cac_phien".into(), cac_phien.clone().into());
    ts.insert("kem_ddk".into(), kem_ddk.into());
    xep(g, &lap, id, &ts, None, KHOA_GOM, &cac_phien.join(", ")).await
}
